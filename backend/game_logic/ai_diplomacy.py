"""
AI Diplomatic Proposal System — Phase 8 Session 4

Generates, queues, and delivers AI-initiated diplomatic proposals to the player.
All functions are pure/deterministic — no LLM calls.

Entry points:
  - process_diplomatic_phase(nation, world) → Optional[Dict]
      Evaluates whether an AI nation should propose a treaty to France.
      Runs ONCE per AI nation per turn, BEFORE the Morning Dispatch.

  - deliver_ai_proposal(proposal, world) → Dict
      Sets up world.pending_diplomatic_dialogue for an incoming AI proposal.

  - generate_counter_offer(proposal, world) → Optional[Dict]
      M3 counter-offer algorithm (§9b): deterministic clause adjustment.

  - check_alliance_conflict(nation, new_state, world) → Optional[Dict]
      §5b.3 conflicting alliance check.

Design principles:
  - Uses calculate_acceptance() from diplomacy.py — NEVER re-implements the formula.
  - All numeric values int()-wrapped for Godot.
  - Anti-spam: cooldowns, queue limits, max 1 proposal delivered per turn.
  - Deferred triggers (P3, P5, P6) return None — wired in future sessions.
"""

import copy
from typing import Dict, List, Optional

from backend.game_logic.diplomacy import (
    calculate_acceptance,
    determine_ai_offer_decision_reason,
    get_war_score_for,
    sum_stored_side_score,
)
from backend.game_logic.diplomatic_dialogue import get_game_bucket
from backend.game_logic.mailbox_payloads import build_pending_envoy_popup_from_terms
from backend.errors import report


# ═══════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════

# Anti-spam cooldown durations (turns)
NATION_REJECTION_COOLDOWN = 3   # After rejection, nation can't propose for N turns
# W6-10 anti-monotony (blessed 6, band 4-10): after a proposal of type T
# from nation N lapses OR is rejected, N may not re-propose T for N turns
# (live audit: five identical open-borders proposals in five turns).
TYPE_REJECTION_COOLDOWN = 6     # After rejection of type X, same type can't be proposed for N turns
# The repeat-ask governor (October 27, 2026 sweep): a court refused the SAME
# peacetime ask within the refusal record's memory waits longer before it
# brings it again - the type cooldown times (1 + prior refused episodes),
# capped here. The first refusal is byte-identical; a court at war with the
# recipient is never slowed (a beaten court's peace must keep coming). A
# 30-turn probe read Hesse's non-aggression pact five times in thirty turns,
# refused each time, at the bare cadence.
REPEATED_ASK_COOLDOWN_CAP = 3
TYPE_LAPSE_COOLDOWN = 6         # After type X lapses unanswered, same block applies
NATION_ACCEPTANCE_COOLDOWN = 2  # After acceptance, nation can't propose for N turns
QUEUE_MAX_SIZE = 3              # Maximum queued proposals
QUEUE_EXPIRY_TURNS = 3          # Queued proposals expire after N turns

# R126: Urgent re-proposal when situation changes drastically
URGENT_REPROPO_DELTA = 20       # War score drop of 20+ bypasses nation cooldown

# NA-5 §8 (R162): the AI ultimatum rung — "satisfy their design or fight".
# Fires between P7 opportunism and P8 for a court whose active ACQUIRE
# design targets player-bloc soil while its army towers over the player's.
# Balance numbers in-band tunable; structure escalates to a gate.
AI_ULTIMATUM_STRENGTH_RATIO = 1.25   # fog-free national strength gate (ledger basis)
AI_ULTIMATUM_COOLDOWN_TURNS = 15     # per-nation re-issue cooldown (set at ISSUE)

# AUD-b (8.EVAL Batch Q, July 16 2026): the P2 "stalemate" armistice used to
# fire purely on turns-since-war-start with NO combat requirement, so an entire
# coalition would sue for peace by turn ~5-7 having never fought a battle. The
# stalemate exit now requires the pair to have actually FOUGHT (>=1 war-score
# battle recorded in world.battle_records for the pair, or — S14E-D20 — a
# DRAWN battle on the pair's campaign ledger: `diplomacy.pair_has_fought`). A genuinely contactless
# war (declared, never engaged) still gets an eventual exit — but only after a
# much longer patience window, so it never pre-empts real combat. Balance number
# (escalates to the gate): 15 turns before a never-fought war may sue.
P2_NO_CONTACT_ESCAPE_TURNS = 15

# ═══════ AI-2 (AI_INTENT_SPEC §4.2) — the intent-driven rungs ═══════
# Blessed numbers, in-band tunable; structure escalates.
#
# §4.2c THE DELIVERY BUDGET: intent asks carry their OWN world-wide
# per-turn budget, sized so the §4.2b marquee case — BOTH belligerents
# of a third-party war courting France in the same turn — can never be
# starved by an unrelated bandwagon flood (turn_manager's
# MAX_BANDWAGON_PER_TURN never counts an intent ask, and vice versa).
# The §4.2c carve on `_has_pending_proposal_from`, decided in writing:
# the one-live-proposal-per-SOURCE gate STANDS — a court with mail in
# transit does not double-court; the budget sizing (2 = two courts per
# turn) is what protects the marquee case, which is two DIFFERENT
# sources by construction.
INTENT_ASK_BUDGET_PER_TURN = 2
DESIGN_PURCHASE_BASE = 400        # gold offered for a coveted province...
DESIGN_PURCHASE_PER_WEIGHT = 8    # ...plus per point of design weight
DESIGN_PURCHASE_TREASURY_FRACTION = 0.5   # never offer more than half the chest
SELL_NEUTRALITY_BASE = 250        # lump floor for buying France's neutrality
SELL_NEUTRALITY_TREASURY_FRACTION = 0.25
AI_SPONSOR_MIN_TREASURY = 1500    # a sponsor-first court needs a real purse
AI_SPONSORSHIPS_PER_TURN = 1      # narration budget: one new patron per turn

# §12.6 — THE ALLEGIANCE AUCTION (AI-2d's Stage C half): when a minor's
# bandwagon readiness crests, the flip is announced as IN PLAY and both
# sides may bid through the same D5 instruments before it resolves by
# lean + the standing offers. Bavaria, September 1805 — courted by both
# empires, signed at Bogenhausen. Blessed numbers, in-band tunable.
ALLEGIANCE_AUCTION_WINDOW = 3     # turns between the announcement and the flip
# A closed auction rests this long before the court is in play again (the
# October 27, 2026 sweep; twice the window).
ALLEGIANCE_AUCTION_COOLDOWN_TURNS = 2 * ALLEGIANCE_AUCTION_WINDOW
AUCTION_SPONSORSHIP_LEAN_DIVISOR = 10  # 10g/turn of standing patronage = 1 lean point
# DD-1 S8 Step 3 (SFR-D40, October 12, 2026): the bid — a lump of gold laid
# before the court while its allegiance is in play, weighed at the resolution
# through the SAME divisor as standing patronage (100 gold = 10 lean points =
# ten turns of a 10g/turn subsidy). The typed verb's default sum when none is
# named; the chip's too.
DEFAULT_ALLEGIANCE_BID = 100

# ═══════ AI-5 (Stage E, AI_INTENT_SPEC §4.5 + §3.6 + §12.5) ═══════
# Blessed numbers, in-band tunable; structure escalates.
#
# The vassalage on-ramp: a bandwagoning minor whose upgrade ladder is
# EXHAUSTED (already at ALLIANCE with the hegemon) offers its crown —
# the Confederation of the Rhine, 1806, chosen rather than imposed.
VASSAL_ONRAMP_RELATION = 40       # a crown is not surrendered at relation 5
OFFER_VASSALAGE_COOLDOWN_TURNS = 12   # per-nation, set at ISSUE (lapse-safe)
# The volte-face courier (AI-5b(ii)): the beaten-then-courted great power
# proposes the reversal itself, naming the design it would advance to.
VOLTE_FACE_OFFER_COOLDOWN_TURNS = 12  # per-nation, set at ISSUE
# IQ-6 V2 (September 14, 2026): the courier skips the NATION-level ask
# cooldown (`{nation}|nation`) — measured, France accepting the court's
# own routine open-borders ask during turn 20 set it, and it ate the only
# receptive turn at window 17 and two of four at window 20. The rarest
# beat in the phase is not a routine ask. It KEEPS the `alliance` type
# cooldown, its own 12-turn `{nation}|volte_face` cooldown and the
# pending-proposal dedupe. (The nation key is shared by the acceptance
# AND rejection cooldowns, so a rejected ROUTINE ask no longer holds the
# courier either; a rejected alliance still does, through its type key.)
# The courier's rung passes `skip_nation_cooldown=True`.
# The Arbiter's Offer (AI-5c, §12.5): armed mediation of a French war by
# a non-belligerent contain/arbiter court, above an exhaustion floor.
MEDIATION_WE_FLOOR = 60           # either belligerent this weary invites offices
MEDIATION_COOLDOWN_TURNS = 10     # per-mediator, set at ISSUE
MEDIATION_CREDIT_RELATIONS = 8    # accepting the offices warms France<->mediator
MEDIATION_REFUSED_RELATIONS = -8  # scorning them cools the pair (the record
                                  # itself feeds the intent weight surge)

# Per-nation desire table for counter-offers (§9b)
# Ordered by preference (most desired first).
#
# DESIGN NOTE: Despite the name, this table describes what each nation is
# willing to OFFER as additional sweeteners to France in a counter-offer
# scenario. When France counter-offers, _try_add_desired_clauses picks from
# this table and adds items as sweeteners (proposer → target = AI → France),
# which increases France's acceptance score toward the ≥50 threshold.
# This is intentional — the M3 algorithm optimizes for France's acceptance.
## NA-2 (§5.2): the dead "territory" rows are DELETED — unreachable since the
## July-2026 AI audit removed the territory branch from _try_add_desired_clauses
## (see the design note there); live territorial desire now flows from the
## agenda substrate (agendas.get_agenda_covets), with these profiles as the
## non-territorial counter-offer vocabulary.
NATION_DESIRES = {
    "Prussia": [
        {"type": "gold_lump", "value": 500,
         "description": "Gold lump sum"},
    ],
    "Austria": [
        {"type": "open_borders", "value": 1, "clause": "open_borders",
         "description": "Open borders"},
        {"type": "protection", "value": 1, "clause": "protection_promised",
         "description": "Protection guarantee"},
        {"type": "gold_per_turn", "value": 100,
         "description": "Gold per turn"},
    ],
    "Britain": [
        {"type": "gold_lump", "value": 800,
         "description": "Gold lump sum (Continental System lifted)"},
        {"type": "gold_lump", "value": 500,
         "description": "Gold lump sum"},
    ],
    "Saxony": [
        {"type": "protection", "value": 1, "clause": "protection_promised",
         "description": "Protection guarantee"},
        {"type": "gold_per_turn", "value": 50,
         "description": "Gold per turn"},
    ],
}

# R115: Personality-driven AI proposal modifiers
# hawk: demands more gold, stricter peace threshold (won't sue for peace easily)
# schemer: patient (waits longer before stalemate proposals)
# dove: demands less gold, sues for peace earlier
# loyalist: baseline behavior (no modifiers)
PERSONALITY_PROPOSAL_MODIFIERS = {
    "hawk":     {"gold_demand_mult": 1.5, "peace_threshold_delta": -20, "patience_bonus": 0},
    "schemer":  {"gold_demand_mult": 1.0, "peace_threshold_delta": 0,   "patience_bonus": 2},
    "dove":     {"gold_demand_mult": 0.75, "peace_threshold_delta": 20, "patience_bonus": 0},
    "loyalist": {"gold_demand_mult": 1.0, "peace_threshold_delta": 0,   "patience_bonus": 0},
}


def _get_personality_modifiers(nation: str, world) -> Dict:
    """R115: Get proposal modifiers based on diplomat personality."""
    diplomats = getattr(world, 'diplomats', {})
    diplomat = diplomats.get(nation)
    personality = getattr(diplomat, 'personality', 'loyalist') if diplomat else 'loyalist'
    return PERSONALITY_PROPOSAL_MODIFIERS.get(personality, PERSONALITY_PROPOSAL_MODIFIERS["loyalist"])


# R125: Personality-driven counter-offer acceptance/rejection thresholds
# hawk: harder to please (accept at 60, reject below 35)
# dove: easier to please (accept at 40, reject below 25)
# schemer/loyalist: baseline (accept at 50, reject below 30)
PERSONALITY_COUNTER_THRESHOLDS = {
    "hawk":     {"accept": 60, "floor": 35},
    "dove":     {"accept": 40, "floor": 25},
    "schemer":  {"accept": 50, "floor": 30},
    "loyalist": {"accept": 50, "floor": 30},
}


# Talleyrand's assessment strings keyed by (proposal_type_category, game_bucket_category)
TALLEYRAND_ASSESSMENTS = {
    ("armistice", "losing"):
        "They are desperate, Sire. We could demand far more.",
    ("armistice", "stalemate"):
        "Neither side gains from continued bloodshed. A pragmatic choice.",
    # OC-3 (BRIT-1): the stalemate letter of a court the System strangles
    ("armistice", "strangled"):
        "The System is strangling her trade, Sire. Britain asks for a truce "
        "before her credit fails.",
    ("peace", "winning"):
        "They sue for peace from a position of weakness. We hold the cards.",
    ("peace", "losing"):
        "They offer peace while we struggle. Perhaps wisdom lies in accepting.",
    ("peace", "stalemate"):
        "A measured end to an inconclusive war. The terms will tell the tale.",
    ("upgrade", "friendly"):
        "A natural progression. This arrangement serves our interests.",
    ("upgrade", "neutral"):
        "An unexpected overture. There may be hidden motives worth examining.",
    ("opportunistic", "any"):
        "They sense our distraction and seek to capitalize. Tread carefully.",
    # AI-2 (Stage C): the intent-driven asks — the assessment names the
    # instrument so the decision surface is honest (pin 23 family).
    ("design_purchase", "any"):
        "They offer gold for the province their court has coveted all "
        "along, Sire. Sell it and their design is satisfied; refuse and "
        "the refusal goes on their ledger.",
    ("sell_neutrality", "any"):
        "They are buying our neutrality in their war, Sire. Take the "
        "gold and we are BOUND — entering that war against them later "
        "would be reneging, the gravest mark a court can earn.",
}


def _get_talleyrand_assessment(proposal_type: str, game_bucket: str) -> str:
    """Look up Talleyrand's assessment for a proposal type and game situation."""
    # Map proposal types to categories
    if proposal_type in ("armistice", "armistice_losing", "armistice_winning"):
        type_cat = "armistice"
    elif proposal_type == "peace":
        type_cat = "peace"
    elif proposal_type in ("non_aggression", "open_borders",
                           "defensive_alliance", "alliance"):
        type_cat = "upgrade"
    else:
        type_cat = proposal_type

    # Map game buckets to categories
    if game_bucket in ("losing_slightly", "losing_badly"):
        bucket_cat = "losing"
    elif game_bucket in ("winning_slightly", "winning_comfortably"):
        bucket_cat = "winning"
    elif game_bucket == "stalemate":
        bucket_cat = "stalemate"
    elif game_bucket == "friendly":
        bucket_cat = "friendly"
    elif game_bucket == "neutral":
        bucket_cat = "neutral"
    else:
        bucket_cat = "any"

    # Try exact match first, then with "any" bucket
    text = TALLEYRAND_ASSESSMENTS.get((type_cat, bucket_cat))
    if text is None:
        text = TALLEYRAND_ASSESSMENTS.get((type_cat, "any"))
    if text is None:
        text = "An interesting proposal. I shall study the terms closely."

    return text


# ═══════════════════════════════════════════════════════════════
# ANTI-SPAM HELPERS
# ═══════════════════════════════════════════════════════════════

def _get_cooldowns(world) -> Dict[str, int]:
    """Safely get ai_proposal_cooldowns from world."""
    return getattr(world, 'ai_proposal_cooldowns', {})


def _set_cooldowns(world, cooldowns: Dict[str, int]) -> None:
    """Safely set ai_proposal_cooldowns on world."""
    world.ai_proposal_cooldowns = cooldowns


def _get_queue(world) -> List[Dict]:
    """DEPRECATED: diplomatic_queue eliminated. Returns empty list for compat."""
    return []


def _set_queue(world, queue: List[Dict]) -> None:
    """DEPRECATED: diplomatic_queue eliminated. No-op."""
    pass


def _is_situation_urgent(nation: str, war_score: int, world) -> bool:
    """R126: Check if war situation has changed drastically since last proposal.

    Returns True if war_score has dropped by URGENT_REPROPO_DELTA or more
    since the nation's last proposal.
    """
    metadata = getattr(world, 'ai_proposal_metadata', {})
    prev = metadata.get(nation)
    if not prev:
        return False
    prev_war_score = prev.get("war_score_at_proposal", 0)
    return (prev_war_score - war_score) >= URGENT_REPROPO_DELTA


def _cooldown_keys(nation: str, proposal_type: str, world,
                   recipient: str = None) -> tuple:
    """(nation_key, type_key) for the ask cooldown store.

    AI-2a (§4.2 seam 4): cooldowns are keyed to an ORDERED
    (proposer, recipient) pair — never `_make_diplo_key`, which sorts and
    would collapse "Prussia asks Austria" with "Austria asks Prussia".
    The migration is built into the key semantics: the legacy
    `{nation}|...` format IS the recipient=player arm (byte-identical for
    every existing save and test), and only a non-player recipient uses
    the explicit `{proposer}>{recipient}|...` form. (The R43
    `ai_ai|{sorted pair}` RATIFY cooldown stays symmetric by decision — a
    fresh treaty blocks rapid re-upgrade in either direction.)
    """
    player = getattr(world, 'player_nation', 'France')
    if recipient is None or recipient == player:
        return f"{nation}|nation", f"{nation}|{proposal_type}"
    return (f"{nation}>{recipient}|nation",
            f"{nation}>{recipient}|{proposal_type}")


def _is_on_cooldown(nation: str, proposal_type: str, world,
                    war_score: int = 0, recipient: str = None,
                    skip_nation_cooldown: bool = False) -> bool:
    """Check if a nation or proposal type is on cooldown.

    R126: If war_score is provided and situation is urgent (war score dropped
    by 20+ since last proposal), bypass the nation cooldown. Type cooldown
    still applies.

    IQ-6 V2: `skip_nation_cooldown` reads the TYPE half only (the volte-face
    courier's gate); the default is the pre-IQ-6 check byte-for-byte.
    """
    cooldowns = _get_cooldowns(world)
    nation_key, type_key = _cooldown_keys(nation, proposal_type, world,
                                          recipient)

    if not skip_nation_cooldown and cooldowns.get(nation_key, 0) > 0:
        # R126: Bypass nation cooldown if situation is urgent
        # AI-2 §4.2c: the OPPORTUNISM valve — §3.2's marquee promise is
        # that willingness rises precisely when the design's obstacle is
        # committed elsewhere; a nation cooldown must not eat that
        # moment. A design-family intent ask while the obstacle fights
        # on two fronts bypasses the NATION cooldown exactly as a
        # war-score collapse does (the URGENT_REPROPO idiom). The TYPE
        # cooldown still applies — the anti-monotony governor stands.
        opportune = False
        # design_purchase ONLY (review fix: sell_neutrality's urgency is
        # the court's OWN war, not the design obstacle's — the valve
        # would have keyed on the wrong belligerent).
        if proposal_type == "design_purchase":
            from backend.game_logic.intent import get_nation_intent
            view = get_nation_intent(nation, world)
            if (view.against
                    and len(world.get_nations_at_war_with(view.against))
                    >= 2):
                opportune = True
        if not opportune and not _is_situation_urgent(nation, war_score,
                                                      world):
            return True
    type_remaining = int(cooldowns.get(type_key, 0))
    if type_remaining > 0:
        # NA-2 §5.3 hawk persistence: a HAWK court re-asks an agenda-
        # advancing type sooner — the last |AGENDA_PERSISTENCE_COOLDOWN_
        # DELTA| turns of the TYPE cooldown don't block it (derived at
        # check time, so it covers rejection AND lapse cooldowns without
        # touching the stored counter). Nation cooldown is untouched;
        # doves/loyalists keep the full wait — personality stays the
        # governor (hawk persists, dove asks once).
        reduction = 0
        diplomat = getattr(world, 'diplomats', {}).get(nation)
        if getattr(diplomat, 'personality', '') == "hawk":
            from backend.game_logic.agendas import (
                AGENDA_PERSISTENCE_COOLDOWN_DELTA, ask_advances_agenda,
            )
            if ask_advances_agenda(nation, proposal_type, world):
                reduction = -int(AGENDA_PERSISTENCE_COOLDOWN_DELTA)
        if type_remaining > reduction:
            return True
    return False


def apply_rejection_cooldowns(nation: str, proposal_type: str, world, *,
                              deferred: bool = False,
                              recipient: str = None,
                              escalate: bool = True) -> None:
    """Apply cooldowns after a proposal is rejected.

    Called from executor when player rejects an AI proposal. AI-2a:
    `recipient` scopes the cooldown to the ordered (proposer, recipient)
    pair; None keeps the legacy player-addressed keys byte-identically.
    Args:
        deferred: True when called from _process_proposal_in_transit inside
                  advance_turn — adds +1 to compensate for decrement_all running
                  in the same advance_turn call.
        escalate: the repeat-ask governor (`repeated_ask_factor`) - True
                  where the court's OWN ask was refused; the callers that
                  cool a court after it refused FRANCE's proposal pass
                  False (that record runs the other way).

    Never SHORTER than a cooldown already standing (the October 27, 2026
    sweep): the vassalage on-ramp stamps `{n}|offer_vassalage` at 12 when
    it issues, and the refusal overwrote it to 6.
    """
    offset = 1 if deferred else 0
    cooldowns = _get_cooldowns(world)
    nation_key, type_key = _cooldown_keys(nation, proposal_type, world,
                                          recipient)
    factor = (repeated_ask_factor(world, nation, proposal_type, recipient=recipient)
              if escalate else 1)
    cooldowns[nation_key] = never_shorter(cooldowns.get(nation_key, 0),
                                          int(NATION_REJECTION_COOLDOWN) + offset)
    cooldowns[type_key] = never_shorter(cooldowns.get(type_key, 0),
                                        int(TYPE_REJECTION_COOLDOWN) * factor + offset)
    _set_cooldowns(world, cooldowns)


def never_shorter(existing: int, new: int) -> int:
    """OCT27-27: a cooldown write never shortens one already standing. Down
    (`int(a[1])`): the pre-sweep overwrite."""
    return max(int(existing or 0), int(new))


def signing_cools(treaty_event) -> bool:
    """OCT27-23: the acceptance cooldown follows a SIGNED treaty only. Down
    (True): the cooldown on a failed ratification too."""
    return not (isinstance(treaty_event, dict) and treaty_event.get("type") == "diplomatic_treaty_failed")


def proposer_meant_it(acceptance_a: int) -> bool:
    """OCT27-12: an AI-AI refusal is recorded only when the proposer itself
    would have signed. Down (True): a both-sides balk recorded as the
    recipient's refusal."""
    return int(acceptance_a) >= 50


def rest_refused_pair(initiator: str, ptype: str, world, target: str) -> None:
    """OCT27-13: a recipient's refusal rests the ordered pair. Down (None): no stamp."""
    apply_rejection_cooldowns(initiator, ptype, world, recipient=target)


def a_court_at_fight_still_asks() -> bool:
    """G2-ASK (the played campaign, November 11, 2026; `DYNAMISM_SPEC.md`
    §7b): a court whose intent stands at `fight` with its ladder unclimbed
    still sends the design ask — SF-LB-2's "a court asks before it demands"
    carried one rung up, so the boldest court is not the one court that can
    never open its crisis. Down (False): the ask is sent at the asking rungs
    and at `coerce` only (session G's tree) — a court that reaches `fight`
    first never asks and never moves."""
    return True


def a_refused_ask_rests() -> bool:
    """T0-F (GR-41, the November 6, 2026 review — OCT27-13's missing reader
    on the AI-AI road): the `design_ask` refusal branch returns before the
    generic path's `rest_refused_pair`, so the ordered-pair cooldown was
    never stamped there, and trigger 0a never read it — the only governor
    was the 6-turn dedupe window, a fixed cadence of identical rebuffs for
    the whole game. Up (True): the refusal stamps the pair
    (`TYPE_REJECTION_COOLDOWN` × `repeated_ask_factor` — 6, then 12, then
    18 turns as refusals accrue inside `REFUSAL_MEMORY_TURNS`) and 0a
    honors it through `_is_on_cooldown(..., recipient=target)`, so a
    refused ask gets RARER, as AI-2a seam 4 specified. The +6 intent
    hardening per refusal (capped at 12) is untouched — the ask's
    consequence was never the dispute. Down (False): neither the stamp nor
    the read — the pre-fix cadence."""
    return True


def flush_intent_on_refusal(world) -> None:
    """OCT27-18: a refusal hardens the asker this turn. Down (None): the
    turn-late read."""
    world._intent_cache = None


def slot_claim_allowed(world, nation: str, proposal_type: str, player: str) -> bool:
    """OCT27-24 / 25: a rung claims the turn's slot only with a treaty the
    table would sign. Down (True): the pre-sweep claim-and-drop."""
    return not treaty_offer_refusal(world, nation, proposal_type, player)


def auction_rests(world, nation: str) -> bool:
    """OCT27-7: a closed auction rests before the court is in play again.
    Down (False): the re-open the tick after every close."""
    return int(_get_cooldowns(world).get(_auction_rest_key(nation), 0) or 0) > 0


def alignment_ask_recent(world, proposer: str, target: str) -> bool:
    """OCT27-9: a refused alignment ask inside the dedupe window yields to
    the pair's other triggers. Down (False): the shadow."""
    return any(
        e.get("type") == "defensive_alliance"
        and int(world.current_turn) - int(e.get("turn", 0)) < REFUSAL_DEDUPE_TURNS
        for e in get_refused_asks(world, proposer, target))


def province_return_skips(ally: str, player: str) -> bool:
    """OCT27-6: the ask-back tick never moves the PLAYER's province. Down
    (False): the formula as France's consent."""
    return ally == player


def prior_refusals_of(world, nation: str, recipient: str,
                      proposal_type: str) -> int:
    """How many refused episodes of `proposal_type` the ordered pair
    `nation>recipient` holds inside the refusal record's memory window
    (`REFUSAL_MEMORY_TURNS`); 0 on a world without the record."""
    store = getattr(world, 'diplomatic_refusals', None)
    if not isinstance(store, dict) or not store:
        return 0
    turn = int(getattr(world, 'current_turn', 0))
    # PRIOR: earlier turns' episodes only - the refusal being answered
    # this turn is not its own precedent, whichever order the caller
    # records and cools in.
    return sum(1 for e in get_refused_asks(world, nation, recipient)
               if e.get("type") == proposal_type and int(e.get("turn", 0)) < turn)


def repeated_ask_factor(world, nation: str, proposal_type: str, *,
                        recipient: str = None) -> int:
    """The type cooldown's multiplier for a repeated ask: 1 + the prior
    refused episodes of the same type (peacetime pairs only), capped at
    `REPEATED_ASK_COOLDOWN_CAP`. 1 whenever the pair is at war or the
    record is empty - the pre-governor number."""
    player = getattr(world, 'player_nation', 'France')
    whom = recipient or player
    is_at_war = getattr(world, "is_at_war", None)
    if not callable(is_at_war) or is_at_war(nation, whom):
        return 1
    prior = prior_refusals_of(world, nation, whom, proposal_type)
    return max(1, min(1 + int(prior), int(REPEATED_ASK_COOLDOWN_CAP)))


def repeated_ask_aside(world, nation: str, prior: int) -> str:
    """Talleyrand's note on an ask France has refused before: "Prussia has
    brought this same ask twice in the last 12 turns and been refused each
    time; her envoy comes regardless." '' when `prior` is 0."""
    prior = int(prior or 0)
    if prior <= 0:
        return ""
    from backend.display_names import display_nation, with_definite_article
    shown = with_definite_article(display_nation(nation), capitalize=True)
    times = {1: "once", 2: "twice"}.get(prior, f"{prior} times")
    return (f" {shown} has brought this same ask {times} in the last "
            f"{int(REFUSAL_MEMORY_TURNS)} turns and been refused each time; "
            f"her envoy comes regardless.")


def apply_lapse_type_cooldown(nation: str, proposal_type: str, world,
                              recipient: str = None) -> None:
    """W6-10 anti-monotony: an offer that LAPSES unanswered blocks the same
    type from the same nation for TYPE_LAPSE_COOLDOWN turns — before this,
    only the 2-turn nation cooldown applied on lapse, so an ignored
    open-borders ask came back near-identically within two turns (live
    audit: five in five turns). Key rule: `proposal_type` must be the
    STABLE P-rule label from the dialogue context, never the rewritten
    terms["type"] (the documented trap)."""
    if not nation or proposal_type in ("", "unknown", None):
        return
    cooldowns = _get_cooldowns(world)
    _nation_key, type_key = _cooldown_keys(nation, proposal_type, world,
                                           recipient)
    cooldowns[type_key] = max(
        int(cooldowns.get(type_key, 0)), int(TYPE_LAPSE_COOLDOWN))
    _set_cooldowns(world, cooldowns)


def apply_acceptance_cooldown(nation: str, world, *, deferred: bool = False,
                              recipient: str = None) -> None:
    """Apply a short cooldown after a proposal is accepted.

    Prevents the same nation from immediately proposing the next upgrade
    on the very next turn (spam prevention).
    Args:
        deferred: True when called from _process_proposal_in_transit inside
                  advance_turn — adds +1 to compensate for decrement_all running
                  in the same advance_turn call.
    """
    offset = 1 if deferred else 0
    cooldowns = _get_cooldowns(world)
    nation_key, _type_key = _cooldown_keys(nation, "nation", world,
                                           recipient)
    cooldowns[nation_key] = max(
        int(cooldowns.get(nation_key, 0)),
        int(NATION_ACCEPTANCE_COOLDOWN) + offset,
    )
    _set_cooldowns(world, cooldowns)


# ═══════════════════════════════════════════════════════════════
# AI-2a — the refusal record (§4.2 seam 5, §5 pin 8's substrate)
# ═══════════════════════════════════════════════════════════════

# Dedupe window: the same (proposer>recipient, type) refusal is recorded
# once per this many turns — the AI-AI trigger poll re-fires every turn
# and must not spam the record or the campaign log. Blessed, in-band.
REFUSAL_DEDUPE_TURNS = 6
# SF-LB-1 "Europe's own quarrels" (Score Finish Step 3, October 2, 2026):
# A DESIGN IS ASKED BEFORE IT IS FOUGHT. Measured at the boot: Prussia's
# `hanoverian_prize` stands at `align` (59) over Hanover, and the design ask
# fired only at `ask`/`buy` (25-54) -- so an acquire design, whose base
# weight is 55, NEVER asked, never collected the two refusals AI-3's ladder
# gate wants, and never opened a war: AI-3r's "0 council wars on every
# seed with the predicate written" was this gap, not Europe's temper. The
# ask now fires at every rung below `coerce` (ask / buy / align /
# bandwagon) -- a court still prepared to bargain asks before it marches.
# AI-vs-AI only by construction (trigger 0a). False = ask/buy alone.
A_DESIGN_IS_ASKED_BEFORE_IT_IS_FOUGHT = True
DESIGN_ASK_RUNGS = ("ask", "buy", "align", "bandwagon")
# SF-LB-2 "The Defenceless Prize" (SCORE_FINISH_SPEC.md §6.4, October 3,
# 2026): A COURT ASKS BEFORE IT DEMANDS. The ladder is climbed only by
# asks, and the ask arm stopped at `bandwagon` — so a court that the
# holder-outmatched term lifts STRAIGHT to `coerce` (measured: Prussia on
# the eylau seed, at coerce from turn 2 with one refusal on record) could
# neither ask again nor demand (the coercive demand is the OPEN crisis's
# beat, and a crisis opens only on a climbed ladder). The dead end was
# AI-3's own for a court at `fight` with no refusals; the +10 made it
# ordinary. With this lever the AI-AI design ask also fires at `coerce`
# while the ladder is NOT climbed — the demand still waits on two
# refusals, exactly as pin 8 requires. The player-targeted road (NA-5)
# is untouched. False = the four rungs above, byte for byte.
A_COURT_ASKS_BEFORE_IT_DEMANDS = True
# SF-LB-2c "The patient ask" (SCORE_FINISH_SPEC.md §6 row 15, RULED
# October 3, 2026 under the user's delegation): A COURT IS PATIENT BEFORE
# IT ASKS. Measured by SF-LB-2b: the court-to-court design ask fired the
# first turn the court stood at its rung, and the refusal cooldowns are
# unseeded, so Prussia's ladder was climbed on the same turn on six of seven
# seeds and the war council opened on the same turn everywhere — the one
# cadence AI-0b's §3.8 contract ("cooldowns and dwell are the seed's own
# terms") missed. The first ask now waits a seeded dwell of 0..4 turns after
# the court first stands at its rung against that holder; the historical
# seed collapses it to 0 (byte-identical), and the dwell only ever delays
# the FIRST ask of a pair — once a design ask is on the record, the court
# asks on its old cadence. AI-vs-AI only (trigger 0a); the player-targeted
# design purchase is untouched. False = no dwell, byte for byte.
A_COURT_IS_PATIENT_BEFORE_IT_ASKS = True
DESIGN_ASK_PATIENCE_MAX = 4   # turns; the ruling's band [0, 4]
# Retention: refusals older than this are pruned at write time. AI-3's
# ladder gate ("cheaper instruments tried and refused") reads inside this
# window; matching the agenda-grudge horizon keeps one memory scale.
REFUSAL_MEMORY_TURNS = 12

# G2-LADDER (the played campaign, November 11, 2026; `DYNAMISM_SPEC.md`
# §7b): the LADDER'S own memory. T0-F made a refused ask rarer — the pair
# rests 6, then 12, then 18 turns as refusals stand inside the 12-turn
# memory — and the two windows fought: asks land at T, T+6, T+18, T+24 …,
# so "two refusals on the record" held for six turns in every eighteen and
# the ladder un-climbed itself in between. A court that reached its acting
# rung in a gap (a design a backer's gold had just raised, turns 20–30 of
# the played campaign) could not open its crisis however often it had been
# refused. The gate reads this longer window — the longest rest and one
# dedupe window, so a court that keeps asking stays climbed; the weight's
# hardening and every other reader keep the 12.
LADDER_MEMORY_TURNS = 24


def the_ladder_outlasts_the_rest() -> bool:
    """G2-LADDER seam: the war council's ladder gate counts the refusals of
    the last `LADDER_MEMORY_TURNS` (and the write keeps them that long).
    Down (False): the gate reads the 12-turn memory every other reader
    does — climbed six turns in eighteen (session G's tree)."""
    return True


def _refusal_retention() -> int:
    return (max(REFUSAL_MEMORY_TURNS, LADDER_MEMORY_TURNS)
            if the_ladder_outlasts_the_rest() else REFUSAL_MEMORY_TURNS)


def record_diplomatic_refusal(world, proposer: str, recipient: str,
                              proposal_type: str) -> bool:
    """Put a refused ask on the SERIALIZED record (§5 pin 8: refused asks
    must survive a save — if they were re-derived, "no cold-open wars"
    becomes a lie the moment a player loads). Ordered key
    `{proposer}>{recipient}`; entries `{"type", "turn"}`.

    Returns True when a new entry was recorded, False when deduped.
    Works on every path: player refuses an AI court, an AI court refuses
    the player, and court-to-court (the moment that did not exist before
    AI-2a).
    """
    if not proposer or not recipient or proposer == recipient:
        return False
    store = getattr(world, 'diplomatic_refusals', None)
    if store is None:
        store = {}
        world.diplomatic_refusals = store
    key = f"{proposer}>{recipient}"
    turn = int(getattr(world, 'current_turn', 0))
    entries = [e for e in (store.get(key) or [])
               if turn - int(e.get("turn", 0)) < _refusal_retention()]
    for entry in entries:
        if (entry.get("type") == proposal_type
                and turn - int(entry.get("turn", 0)) < REFUSAL_DEDUPE_TURNS):
            store[key] = entries
            return False
    entries.append({"type": str(proposal_type), "turn": turn})
    store[key] = entries
    # The refusal hardens the asker THIS turn (`intent.A_REFUSAL_HARDENS_
    # THE_ASKER` reads the record through the per-turn intent cache, filled
    # before the AI-AI phase's refusals land) - the `congress._invalidate_
    # intent` idiom; without it the council read a stale weight for the
    # turn (the October 27, 2026 sweep).
    flush_intent_on_refusal(world)
    return True


def get_refused_asks(world, proposer: str, recipient: str) -> List[Dict]:
    """The live refusal record for an ordered pair, pruned to the memory
    window — the read AI-3's ladder gate consumes."""
    store = getattr(world, 'diplomatic_refusals', {}) or {}
    turn = int(getattr(world, 'current_turn', 0))
    return [e for e in (store.get(f"{proposer}>{recipient}") or [])
            if turn - int(e.get("turn", 0)) < REFUSAL_MEMORY_TURNS]


def get_ladder_refusals(world, proposer: str, recipient: str) -> List[Dict]:
    """G2-LADDER: the refusals the war council's ladder gate counts — the
    ordered pair's record inside the ladder's own memory (the 12-turn
    record with the seam down)."""
    store = getattr(world, 'diplomatic_refusals', {}) or {}
    turn = int(getattr(world, 'current_turn', 0))
    window = _refusal_retention()
    return [e for e in (store.get(f"{proposer}>{recipient}") or [])
            if turn - int(e.get("turn", 0)) < window]


def design_ask_patience(world, asker: str, holder: str) -> int:
    """SF-LB-2c: the seeded dwell (turns) before a court's FIRST design ask
    of `holder`. 0 on the historical seed (the caller's collapse contract,
    `campaign_variance.seeded_int` is raw) and with the lever down."""
    from backend.game_logic.campaign_variance import is_historical, seeded_int
    seed = getattr(world, "campaign_seed", None)
    if not A_COURT_IS_PATIENT_BEFORE_IT_ASKS or is_historical(seed):
        return 0
    return seeded_int(str(seed), f"design_ask_patience::{asker}::{holder}",
                      0, DESIGN_ASK_PATIENCE_MAX)


def design_ask_patience_holds(world, asker: str, holder: str) -> bool:
    """SF-LB-2c: True while the court must still WAIT before its first
    design ask of `holder`. Called only when the court stands at its ask
    rung against the holder (trigger 0a), so the first call that finds no
    anchor IS the turn it first stood there — it writes the anchor. A pair
    that already has a design ask on the record never waits again (the
    dwell delays the first ask only), and a zero dwell writes nothing, so
    the historical seed's save is byte-identical too."""
    patience = design_ask_patience(world, asker, holder)
    if patience <= 0:
        return False
    if any(e.get("type") == "design_ask"
           for e in get_refused_asks(world, asker, holder)):
        return False
    store = getattr(world, "design_ask_first_stood", None)
    if store is None:
        store = {}
        world.design_ask_first_stood = store
    key = f"{asker}>{holder}"
    turn = int(getattr(world, "current_turn", 0))
    first = store.setdefault(key, turn)
    return turn - int(first) < patience


def effective_peace_threshold(nation: str, opponent: str, world) -> int:
    """The ONE peace-readiness seam (AI_INTENT_SPEC §3.1a(c), pin 19b):
    a nation sues for peace when its war score against `opponent` falls
    below this. P1 (the anti-player arm) and AI-4b's third-party arm both
    read it — a court whose exhaustion crosses the threshold sues on the
    AI-vs-AI path exactly as it would against France.

    -40 base + the diplomat's peace_threshold_delta + we // 20, plus the
    ticking-pressure and agenda-resolve terms while the pair is at war
    (WPS-D §13.2, NA-3 §5.5) — the formula P1 carried inline, verbatim.
    """
    mods = _get_personality_modifiers(nation, world)
    we = world.war_exhaustion.get(nation, 0)
    threshold = -40 + mods["peace_threshold_delta"] + we // 20
    if world.is_at_war(nation, opponent):
        diplo_key = world._make_diplo_key(nation, opponent)
        threshold += _calculate_ticking_pressure(nation, opponent, diplo_key, world)
        # NA-3 §5.5: agenda resolve — a war that advances the court's
        # design hardens resolve (-8, fights longer); a satisfied design
        # or the survival override sues sooner (+10); an irrelevant war
        # deliberately changes nothing (AUD-b/P2 armistice tuning holds).
        from backend.game_logic.agendas import get_agenda_resolve_delta
        threshold += get_agenda_resolve_delta(nation, opponent, world)
    return int(threshold)


def _has_pending_proposal_from(nation: str, world) -> bool:
    """Check if there's already a pending proposal from this nation.

    Prevents duplicate proposals from the same nation piling up in the
    dialogue_manager queue or active slot.
    """
    dm = world.dialogue_manager

    # Check active dialogue
    current = dm.peek()
    if current:
        ctx = current.get("context", {})
        if ctx.get("source_nation") == nation:
            return True
        if current.get("target_nation") == nation and current.get("type", "") in dm.SOFT_STOP_MAILBOX_TYPES:
            return True

    # PL-5B: Check proposal_in_transit — player already has a proposal targeting this nation
    pit = getattr(world, 'proposal_in_transit', None)
    if pit and pit.get("target") == nation:
        return True

    # Check dialogue_manager queue for proposals from this nation
    for item in dm._queue:
        dtype = item.get("type", "")
        if dtype in dm.SOFT_STOP_MAILBOX_TYPES:
            ctx = item.get("context", {})
            if ctx.get("source_nation") == nation:
                return True
            if item.get("target_nation") == nation:
                return True

    return False


def _expire_queue(world) -> None:
    """DEPRECATED: diplomatic_queue eliminated. No-op for compat."""
    pass


def _enqueue_proposal(proposal: Dict, world) -> bool:
    """DEPRECATED: diplomatic_queue eliminated. All proposals now go
    through deliver_ai_proposal → dialogue_manager.push()."""
    return False


def _dequeue_best(world) -> Optional[Dict]:
    """DEPRECATED: diplomatic_queue eliminated."""
    return None


# ═══════════════════════════════════════════════════════════════
# WAR SCORE FROM AI PERSPECTIVE
# ═══════════════════════════════════════════════════════════════

def _get_war_score_for_nation(nation: str, opponent: str, world) -> int:
    """Get war score from a specific nation's perspective.

    DEPRECATED: Use get_war_score_for(world, nation, opponent) from diplomacy.py.
    Kept as thin wrapper for backward compatibility with existing callers.
    """
    return get_war_score_for(world, nation, opponent)


def _calculate_ticking_pressure(nation: str, opponent: str,
                                diplo_key: str, world) -> int:
    """WPS-D §13.2: Ticking pressure modifier for AI peace timing.

    Returns a value clamped to ±10 that shifts the AI's P1 peace threshold.
    Positive = more willing to seek peace (opponent ticking high).
    """
    war_obj_data = getattr(world, 'war_objectives', {}).get(diplo_key, {})
    opponent_obj = war_obj_data.get(opponent, {})
    own_obj = war_obj_data.get(nation, {})

    opponent_ticking = 0
    if opponent_obj and opponent_obj.get("concluded_turn") is None:
        opponent_ticking = int(opponent_obj.get("accumulated_ticking", 0))

    own_ticking = 0
    if own_obj and own_obj.get("concluded_turn") is None:
        own_ticking = int(own_obj.get("accumulated_ticking", 0))

    return max(-10, min(10, (opponent_ticking - own_ticking) // 5))


def ai_check_vassalage_power_cap(nation: str, target: str, world) -> bool:
    """WPS-D §13.3: AI hard pre-check before proposing vassalage.

    Returns True if vassalage is allowed (target under 50% of proposer's power).
    """
    from backend.game_logic.diplomacy import check_vassalage_power_cap
    result = check_vassalage_power_cap(world, nation, target)
    return result.get("allowed", False)


def ai_should_accept_liberation_peace(nation: str, opponent: str,
                                      terms: Dict, world) -> bool:
    """WPS-D §13.5: AI coalition members accept peace terms that include liberation.

    Returns True if the terms include liberation of vassals this nation's
    objective targets, False if terms leave vassals in place when the AI's
    liberation objective is active and war score supports liberation.
    """
    diplo_key = world._make_diplo_key(nation, opponent)
    war_obj_data = getattr(world, 'war_objectives', {}).get(diplo_key, {})
    obj = war_obj_data.get(nation, {})
    if not obj or obj.get("type") != "liberation":
        return True
    if obj.get("concluded_turn") is not None:
        return True

    vassal_nations_targeted = set(obj.get("vassal_nations", []))
    if not vassal_nations_targeted:
        return True

    clauses = list(terms.get("clauses", [])) + list(terms.get("demands", []))
    liberated_nations = set()
    for clause in clauses:
        if (
            isinstance(clause, dict)
            and (clause.get("clause_type") or clause.get("type")) == "liberation"
        ):
            liberated_nations.add(clause.get("vassal_nation", ""))

    war_score = get_war_score_for(world, nation, opponent)
    if war_score >= 40 and vassal_nations_targeted - liberated_nations:
        return False

    return True


# ═══════════════════════════════════════════════════════════════
# STALEMATE TRACKING
# ═══════════════════════════════════════════════════════════════

def stalemate_counter_key(nation: str, opponent: str, world) -> str:
    """DP-1: the stalemate counter is a property of a WAR, not of a court.

    It was keyed by NATION, which broke it two ways at once — see
    `_update_stalemate_counter`. This is the one key both the writer and
    every reader use; it is the canonical unordered pair key, so a saved
    counter survives whichever side is asked about it."""
    make_key = getattr(world, "_make_diplo_key", None)
    if callable(make_key):
        return make_key(nation, opponent)
    return "|".join(sorted([nation, opponent]))


def _update_stalemate_counter(nation: str, opponent: str, war_score: int,
                              world) -> int:
    """Update and return the stalemate counter for THIS WAR.

    Increments if war_score is between -10 and +10, resets otherwise.

    DP-1 (Aug 3, 2026) — KEYED BY PAIR, not by nation. Measured defect:
    Britain, deadlocked with France for 30 turns under the Continental
    System, never once sued for peace. The P2 stalemate rung needs 15
    consecutive deadlocked turns for a pair that has never fought
    (P2_NO_CONTACT_ESCAPE_TURNS) — and Britain reached 14 twice and was
    reset to 0 both times, because `cleanup_war_end` (diplomacy.py, R110)
    pops the counter for BOTH nations of ANY war that ends, and Britain
    was simultaneously at war with Spain and Holland. One court's peace
    with Spain wiped its deadlock clock against France.

    That is the whole reason a strangled but unbeaten power could never
    come to the table: not the peace threshold, but a clock that could
    never finish. Keyed by pair, an unrelated peace no longer touches it.
    """
    counters = getattr(world, 'ai_stalemate_counters', {})
    key = stalemate_counter_key(nation, opponent, world)
    if -10 <= war_score <= 10:
        counters[key] = counters.get(key, 0) + 1
    else:
        counters[key] = 0
    world.ai_stalemate_counters = counters
    return counters[key]


# ═══════════════════════════════════════════════════════════════
# PROPOSAL TERM GENERATION
# ═══════════════════════════════════════════════════════════════

def sweetener_multiplier(gold_mult: float) -> float:
    """OCT27-D11(a) (ruled as recommended, S14i): `gold_mult` is the
    diplomat's DEMAND multiplier — a hawk demands more — but it scaled what
    the court PAYS too (the armistice and peace offers, the gift, the design
    purchase, the neutrality price), so hawks paid the most and doves the
    least. What a court pays scales by its inverse. Down (`float(a[0])`)."""
    return 1.0 / float(gold_mult) if float(gold_mult or 0) > 0 else 1.0


def compact_aim_for(world, nation: str, wars: List[str]) -> str:
    """OCT27-D11(b) (ruled as recommended, S14i): the neutrality compact's
    aim is the court's own design target when it is at war with it, else the
    first of its wars — it was `wars[0]` alphabetically. Down (`a[2][0] if
    a[2] else ''`)."""
    if not wars:
        return ""
    from backend.game_logic.intent import get_nation_intent
    against = get_nation_intent(nation, world).against
    return str(against) if against in wars else str(wars[0])


def _build_proposal_terms(
    nation: str,
    proposal_type: str,
    war_score: int,
    world,
    gold_mult: float = 1.0,
    recipient: str = None,
) -> Dict:
    """Build proposal terms dict from AI nation's perspective.

    AI-2a (docs/AI_INTENT_SPEC.md §4.2 seam 1): the envelope is
    recipient-explicit. `recipient=None` keeps the historical default —
    the AI proposes TO France — byte-identically; passing another nation
    addresses the same envelope court-to-court. Nothing passes a
    non-player recipient until AI-2 wires the intent-driven rungs.

    - proposer_nation = AI nation
    - target_nation = recipient (default: the player)
    - sweeteners = things the proposer offers the recipient
    - demands = things the proposer wants from the recipient

    R115: gold_mult scales gold amounts by diplomat personality.
    """
    player = getattr(world, 'player_nation', 'France')
    recipient = recipient or player
    # OCT27-D11(a): what the court PAYS scales by the inverse — a hawk pays
    # the least, a dove the most; what it demands keeps `gold_mult`.
    pay_mult = sweetener_multiplier(gold_mult)

    terms = {
        "type": proposal_type,
        "proposer_nation": nation,
        "target_nation": recipient,
        "sweeteners": [],
        "demands": [],
        "clauses": [],
    }

    if proposal_type in ("armistice_losing", "armistice"):
        # AI is losing: offer gold to stop the bleeding
        nation_gold = world.nation_gold.get(nation, 0)
        if nation_gold > 200:
            offer_amount = min(300, int(nation_gold * 0.15 * pay_mult))
            # R113: Cap gold_per_turn at 50% of region income
            # Fix 8: Skip income cap when income is 0 (nation may have gold reserves)
            income_data = world.calculate_turn_income(nation)
            if income_data["income"] > 0:
                max_per_turn = income_data["income"] // 2
                offer_amount = min(offer_amount, max_per_turn)
            if offer_amount > 0:
                terms["sweeteners"].append(
                    {"type": "gold_per_turn", "value": int(offer_amount)}
                )
        terms["type"] = "armistice_losing"

    elif proposal_type == "armistice_stalemate":
        # Stalemate: minimal terms, just stop fighting
        terms["type"] = "armistice_losing"  # Map to known acceptance type

    elif proposal_type == "peace":
        # AI suing for peace (they're losing)
        if war_score < -30:
            # Very desperate: offer gold + open borders
            nation_gold = world.nation_gold.get(nation, 0)
            offer_amount = min(200, int(nation_gold * 0.10 * pay_mult))
            # R113: Cap gold_per_turn at 50% of region income
            # Fix 8: Skip income cap when income is 0 (nation may have gold reserves)
            income_data = world.calculate_turn_income(nation)
            if income_data["income"] > 0:
                max_per_turn = income_data["income"] // 2
                offer_amount = min(offer_amount, max_per_turn)
            if offer_amount > 0:
                terms["sweeteners"].append(
                    {"type": "gold_per_turn", "value": int(offer_amount)}
                )
            terms["clauses"].append("open_borders")

    elif proposal_type in ("non_aggression", "open_borders",
                           "defensive_alliance", "alliance"):
        # Upgrade proposals at peace — minimal terms
        if proposal_type == "non_aggression":
            terms["type"] = "non_aggression"
        elif proposal_type == "open_borders":
            terms["type"] = "open_borders"
            terms["clauses"].append("open_borders")
        elif proposal_type == "defensive_alliance":
            terms["type"] = "defensive_alliance"
            terms["clauses"].append("open_borders")
        elif proposal_type == "alliance":
            terms["type"] = "alliance"
            terms["clauses"].append("open_borders")

        # Saxony always offers protection clause
        if nation == "Saxony":
            terms["clauses"].append("protection_promised")

    elif proposal_type == "friendly_gift":
        # W6-10: a one-time gift softening a low-tier ask — the cool court
        # that would rather pay than fight. The stable P-rule label stays
        # "friendly_gift" (the cooldown key, opportunistic precedent);
        # terms["type"] maps to the highest LEGAL low-tier acceptance type
        # for the current relation (NON_AGGRESSION needs relation >= 0).
        diplo_key = world._make_diplo_key(nation, recipient)
        relation = world.nation_relations.get(diplo_key, 0)
        if relation >= 0:
            terms["type"] = "non_aggression"
        else:
            terms["type"] = "open_borders"
            terms["clauses"].append("open_borders")
        nation_gold = world.nation_gold.get(nation, 0)
        gift = min(150, int(nation_gold * 0.10 * pay_mult))
        if gift >= 25:
            terms["sweeteners"].append(
                {"type": "gold_lump", "value": int(gift)})

    elif proposal_type == "opportunistic":
        # Favorable terms for the AI: demand concessions
        terms["type"] = "non_aggression"  # Map to acceptance type
        terms["demands"].append({"type": "gold_per_turn", "value": int(100 * gold_mult)})

    elif proposal_type == "design_purchase":
        # AI-2 (§4.2): the court asks for its DESIGN — the coveted
        # province France holds — and pays for it at the `buy` rung
        # ("Berlin offers 2,400 gold for Hanover"). The stable P-rule
        # label stays "design_purchase" (cooldown key + register);
        # terms["type"] maps to the next legal upgrade so acceptance
        # ratifies through the ordinary treaty machinery: the demand
        # cedes the province, the sweetener pays the price, both on
        # arms _ratify_treaty already owns.
        from backend.game_logic.intent import get_nation_intent
        view = get_nation_intent(nation, world)
        regions = _ultimatum_demandable_regions(nation, world)
        upgrade = _determine_upgrade_type(nation, world)
        if regions and upgrade:
            terms["type"] = upgrade
            if upgrade in ("open_borders", "defensive_alliance", "alliance"):
                terms["clauses"].append("open_borders")
            terms["demands"].append({
                "type": "territory_cede", "value": 1,
                "regions": [regions[0]],
            })
            if view.price == "buy":
                treasury = int(world.nation_gold.get(nation, 0))
                offer = min(
                    int(treasury * DESIGN_PURCHASE_TREASURY_FRACTION),
                    int((DESIGN_PURCHASE_BASE
                         + DESIGN_PURCHASE_PER_WEIGHT * view.weight)
                        * pay_mult))
                if offer > 0:
                    terms["sweeteners"].append(
                        {"type": "gold_lump", "value": int(offer)})

    elif proposal_type == "sell_neutrality":
        # AI-2d (§4.2b): a belligerent in a war France is NOT in pays
        # France to stay out — Prussia's entire 1795-1806, played from
        # the other side. The lump rides ratification; acceptance mints
        # the §3.3 neutrality compact (the `compact` marker below), so
        # France entering that war later is RENEGING, the strongest
        # casus belli in the game. Without the bond, "refuse everyone"
        # would strictly dominate.
        # Review fix: the terms type must be RATIFIABLE or the accept
        # click pays nothing (NON_AGGRESSION requires relation >= 0 —
        # the friendly_gift mapping, W6-10).
        wars = sorted(world.get_nations_at_war_with(nation))
        diplo_key = world._make_diplo_key(nation, recipient)
        relation = world.nation_relations.get(diplo_key, 0)
        if relation >= 0:
            terms["type"] = "non_aggression"
        else:
            terms["type"] = "open_borders"
            terms["clauses"].append("open_borders")
        treasury = int(world.nation_gold.get(nation, 0))
        offer = max(SELL_NEUTRALITY_BASE,
                    int(treasury * SELL_NEUTRALITY_TREASURY_FRACTION
                        * pay_mult))
        offer = min(offer, treasury)
        # T0-D (GR-42): a real offer, not a token — `friendly_gift` had its
        # minimum (`gift >= 25`) and this arm had none, so a court holding 7
        # gold offered all 7 for a compact that binds France (a renege is the
        # strongest casus belli). A chest under the floor sells nothing; the
        # arm's gate (`terms["sweeteners"]`) then sends no letter.
        if offer >= SELL_NEUTRALITY_BASE:
            terms["sweeteners"].append(
                {"type": "gold_lump", "value": int(offer)})
        terms["compact"] = "sell_neutrality"
        terms["compact_aim"] = compact_aim_for(world, nation, wars)   # OCT27-D11(b)
        # Review fix (the invisible bond): the compact is DISCLOSED at
        # decision time as a rendered clause (pin 23 — a licence is a
        # bond the player must see before signing).
        terms["clauses"].append("neutrality_compact")

    elif proposal_type == "harsh_peace":
        # R116: AI is winning badly — demand harsh terms.
        # PC-R3 (ruling I, S13e part 2, October 16, 2026): the letter is
        # DICTATED — the player's clause types by tier (`dictated_tier`:
        # the capital held or the score past the step, plus the ratchet of
        # refused letters), the indemnity priced to the WAR (a lump and a
        # stream with sureties; `war_priced_indemnity`), and never a gold
        # lump alone once the court holds the line. FA-21's purse floor
        # survives in the tier-0 reducer only (`_reduce_p8_demands`).
        terms["type"] = "peace"  # Map to peace for acceptance formula
        _tier = dictated_tier(world, nation, recipient, int(war_score))
        terms["demands"].extend(dictated_demands(
            world, nation, recipient, int(_tier["tier"]), int(war_score), gold_mult))
        terms["dictated_tier"] = int(_tier["tier"])
        terms["dictated_label"] = str(_tier["label"])
        terms["dictated_ratchet"] = int(_tier["ratchet"])
        terms["dictated_capital_held"] = bool(_tier["capital_held"])
        diplo_key = world._make_diplo_key(nation, recipient)
        obj = getattr(world, 'war_objectives', {}).get(diplo_key, {}).get(nation, {})
        if obj and obj.get("type") == "liberation" and obj.get("concluded_turn") is None:
            for vassal_nation in obj.get("vassal_nations", []):
                terms["demands"].append({
                    "type": "liberation",
                    "value": 1,
                    "vassal_nation": vassal_nation,
                    "lord_nation": recipient,
                    "liberator": nation,
                })

    return terms



# ═══════════════════════════════════════════════════════════════════════════
# PC-R3 — ruling I, WHAT THE AI MAY DICTATE (the 1814 mirror; the peace
# report §46, October 16, 2026; `docs/COALITION_SPEC.md` §6a.3 is the rule's
# home). Golden Rule 5 is the whole ruling: the AI's harsh peace (P8, the
# captor, the Congress rung) and its settlement letter may demand what the
# PLAYER may — a province, a client state, a forced alliance, the System
# where the court is its lord — priced by the player's own scorers
# (`calculate_acceptance` on the bilateral, the per-court table on the
# settlement). Measured before: eighteen harsh letters on three seeds, all
# one gold lump, falling as France fell (2,543 → 363) because both channels
# priced to the payer's PURSE.
#   * the TIER: the letter's shape is a ladder — Reichenbach (an indemnity),
#     Frankfurt (a province), Châtillon (a province and a client), the 1792
#     frontiers (provinces, a client, a forced alliance) — read from the
#     court's leverage (the recipient's capital held, or the score past
#     `DICTATED_SCORE_STEP`) plus the RATCHET: every refused or lapsed
#     dictated letter raises the next by a tier (an offer history on the war
#     instance — `instance["offer_history"]`, serialized with it).
#   * the INDEMNITY is priced to the WAR, never the purse
#     (`war_priced_indemnity`): a lump plus a stream, with provinces held
#     until paid (Tilsit's fortresses) — the stream's `surety_regions` return
#     to the ceder when the last payment lands.
#   * REFUSAL COSTS FRANCE: the Charges of Empire name the refused peace,
#     the marshals' petitions carry it, the war panel shows the next tier.
#   * the REGIME ARM: a Fall ends in a peace the successor government signs
#     — recognition of the successor the term that buys one tier's leniency.
# Seams the series holds down: `dictated_tier` (→ tier 0, the old one-lump
# letter), `war_priced_indemnity` (→ the purse-scaled lump, no stream).
# ═══════════════════════════════════════════════════════════════════════════
P8_DOMINANCE_SCORE = 40        # P8's own gate (`war_score > 40` in the ladder)
DICTATED_SCORE_STEP = 70       # without the capital, a score at or past this is Frankfurt's tier
DICTATED_RATCHET_CAP = 2
DICTATED_TIER_CAP = 3
DICTATED_STREAM_TURNS = 10
DICTATED_STREAM_DIVISOR = 10   # the stream pays a tenth of the lump a turn for ten turns
DICTATED_SURETY_MAX = 3
REFUSED_PEACE_MEMORY_TURNS = 10
DICTATED_TIER_LABELS = {0: "Reichenbach", 1: "Frankfurt", 2: "Châtillon", 3: "the 1792 frontiers"}
DICTATED_TIER_ASKS = {
    0: "an indemnity priced to the war",
    1: "a province, and an indemnity with a stream",
    2: "a province and a client state, with the indemnity",
    3: "provinces, a client state and a forced alliance, with the indemnity",
}


def war_priced_indemnity(world, payer: str, payee: str, war_score: int,
                         war_age_turns: int, gold_mult: float = 1.0) -> Dict:
    """Ruling I item 3: the indemnity priced to the WAR — base + the war's
    age + the score — never to the payer's chest (no treasury term, no
    purse cap): {lump, stream, turns}. The stream is a tenth of the lump a
    turn for `DICTATED_STREAM_TURNS` turns. ONE source for both channels
    (the bilateral harsh arm and the settlement letter), as FA-21 asked.
    The series holds it down to the purse-scaled lump."""
    duration_bonus = max(0, int(war_age_turns)) * SETTLEMENT_OFFER_PER_DURATION_BONUS
    lump = int((SETTLEMENT_OFFER_BASE_GOLD_AMOUNT + duration_bonus
                + abs(int(war_score)) * SETTLEMENT_OFFER_PER_WAR_SCORE) * float(gold_mult))
    lump = max(0, lump)
    return {"lump": lump, "stream": max(0, lump // DICTATED_STREAM_DIVISOR),
            "turns": int(DICTATED_STREAM_TURNS)}


def dictating_side(world, nation: str, recipient: str) -> set:
    """The dictating court and every court on its side of the live instance
    against `recipient` (the bloc that HOLDS the line)."""
    side = {nation}
    instance = _find_war_instance_for_pair(world, nation, recipient)
    if instance is not None:
        s = (instance.get("side_by_nation") or {}).get(nation)
        side.update(str(n) for n in (instance.get(s) or []) if n)
    return side


def capital_held_by_dictator(world, nation: str, recipient: str) -> bool:
    capital = world.get_nation_capital(recipient)
    region = world.regions.get(capital) if capital else None
    if region is None:
        return False
    return str(getattr(region, "controller", "") or "") in dictating_side(world, nation, recipient)


def dictated_offer_history(world, nation: str, recipient: str) -> List[Dict]:
    """The offer history on the live instance for the ordered pair."""
    instance = _find_war_instance_for_pair(world, nation, recipient)
    if instance is None:
        return []
    return [dict(e) for e in (instance.get("offer_history") or [])
            if isinstance(e, dict) and e.get("proposer") == nation and e.get("recipient") == recipient]


def dictated_ratchet(world, nation: str, recipient: str) -> int:
    """Ruling I item 2: refused (or lapsed) dictated letters by `nation` to
    `recipient` on the live instance, capped — Reichenbach → Frankfurt →
    Châtillon. Before: a refusal bought a 3-turn silence and the next letter
    was identical."""
    refused = [e for e in dictated_offer_history(world, nation, recipient)
               if e.get("outcome") in ("refused", "lapsed")]
    return min(int(DICTATED_RATCHET_CAP), len(refused))


def dictated_tier(world, nation: str, recipient: str, war_score: int) -> Dict:
    """The letter's tier: the base from the court's leverage (the recipient's
    capital held by the dictating side, or the score at or past
    `DICTATED_SCORE_STEP`) plus the ratchet. {tier, base, ratchet,
    capital_held, label, asks, next_tier, next_label}. The series holds it
    down to tier 0 (the shipped one-lump letter)."""
    capital_held = capital_held_by_dictator(world, nation, recipient)
    base = 1 if (capital_held or int(war_score) >= DICTATED_SCORE_STEP) else 0
    ratchet = dictated_ratchet(world, nation, recipient)
    tier = min(int(DICTATED_TIER_CAP), base + ratchet)
    nxt = min(int(DICTATED_TIER_CAP), tier + 1)
    return {"tier": tier, "base": base, "ratchet": ratchet, "capital_held": capital_held,
            "label": DICTATED_TIER_LABELS[tier], "asks": DICTATED_TIER_ASKS[tier],
            "next_tier": nxt, "next_label": DICTATED_TIER_LABELS[nxt],
            "next_asks": DICTATED_TIER_ASKS[nxt]}


def _income_of(world, region_name: str) -> int:
    region = world.regions.get(region_name)
    return int(getattr(region, "income_value", 100) or 100) if region is not None else 0


def dictated_province(world, nation: str, recipient: str,
                      exclude: Optional[List[str]] = None) -> str:
    """The province a dictated letter asks `recipient` to CEDE — one it
    still holds (a cession the ratifier can carry; what the dictating side
    already holds is the status quo the signature titles, and the stream's
    surety): the dictating court's design target the recipient holds first;
    else the recipient's homeland province adjacent to the dictating side's
    holdings with the highest income; else its richest homeland province.
    Never the capital. '' when nothing is cedeable."""
    player = getattr(world, "player_nation", "France")
    capital = world.get_nation_capital(recipient)
    skip = set(exclude or []) | {capital}
    held = [r for r in (world.get_nation_regions(recipient) or []) if r not in skip]
    if not held:
        return ""
    # PC-X40 (S14 part 2, GR5): the article the court declared at the war
    # leads its ask, as the player's table opens on France's.
    from backend.game_logic.declared_goals import declared_province_ask
    _declared = declared_province_ask(world, nation, recipient, held)
    if _declared:
        return _declared
    if recipient == player:
        for r in _ultimatum_demandable_regions(nation, world):
            if r in held:
                return str(r)
    homeland = set(world.nation_starting_regions.get(recipient, []) or [])
    side = dictating_side(world, nation, recipient)
    side_holdings = set()
    for member in side:
        side_holdings.update(world.get_nation_regions(member) or [])
    frontier = []
    for r in held:
        if r not in homeland:
            continue
        region = world.regions.get(r)
        adjacent = getattr(region, "adjacent_regions", None) or [] if region is not None else []
        if any(a in side_holdings for a in adjacent):
            frontier.append(r)
    pool = frontier or [r for r in held if r in homeland] or held
    pool.sort(key=lambda r: (-_income_of(world, r), r))
    return str(pool[0])


def held_sureties(world, nation: str, recipient: str,
                  exclude: Optional[List[str]] = None) -> List[str]:
    """The recipient's homeland provinces the dictating side HOLDS — the
    line the signature titles and the stream's sureties (held until paid),
    richest first."""
    skip = set(exclude or [])
    side = dictating_side(world, nation, recipient)
    out = []
    for r in sorted(world.nation_starting_regions.get(recipient, []) or []):
        if r in skip:
            continue
        region = world.regions.get(r)
        if region is not None and str(getattr(region, "controller", "") or "") in side:
            out.append(r)
    out.sort(key=lambda r: (-_income_of(world, r), r))
    return out


def dictated_demands(world, nation: str, recipient: str, tier: int, war_score: int,
                     gold_mult: float = 1.0, war_age: Optional[int] = None) -> List[Dict]:
    """The dictated letter's DEMANDS in the bilateral dialect, by tier — the
    player's clause types, priced by `calculate_acceptance` (the player's
    scorer) when the letter is read. Never every clause stacked (F13's AI
    half): tier 0 one lump; 1 + a province and the stream (with sureties);
    2 + a client (or a second province); 3 + a forced alliance (and the
    System where the court is its lord)."""
    from backend.game_logic.diplomacy import continental_system_lord
    player = getattr(world, "player_nation", "France")
    age = int(war_age) if war_age is not None else pair_war_age(world, nation, recipient)
    price = war_priced_indemnity(world, recipient, nation, war_score, age, gold_mult)
    demands: List[Dict] = [{"type": "gold_lump", "value": int(price["lump"])}]
    first = ""
    if tier >= 1:
        first = dictated_province(world, nation, recipient)
        if first:
            demands.append({"type": "territory_cede", "value": 1, "regions": [first]})
        if int(price["stream"]) > 0 and int(price["turns"]) > 0:
            sureties = held_sureties(world, nation, recipient, exclude=[first])[:DICTATED_SURETY_MAX]
            demands.append({"type": "gold_per_turn", "value": int(price["stream"]),
                            "turns": int(price["turns"]), "surety_regions": sureties})
    if tier >= 2:
        carve = (_settlement_offer_carve_clause(world, player=recipient, proposer_nation=nation)
                 if recipient == player else None)
        if carve is not None:
            provinces = [str(p) for p in (carve.get("provinces") or []) if p]
            demands.append({"type": "create_client", "value": max(1, len(provinces)),
                            "tag": str(carve.get("tag") or ""), "provinces": provinces,
                            "client_display_name": str(carve.get("client_display_name") or "")})
        else:
            second = dictated_province(world, nation, recipient, exclude=[first])
            if second:
                demands.append({"type": "territory_cede", "value": 1, "regions": [second]})
    if tier >= 3:
        demands.append({"type": "forced_alliance", "value": 1,
                        "from_nation": recipient, "to_nation": nation})
        if continental_system_lord(world) == nation:
            demands.append({"type": "continental_system_join", "value": 1})
    # FUN-2b (WHOLE, "both sides"): never a letter that takes every province
    # a court of France's house holds — the rule would refuse it.
    from backend.game_logic.land_price import trim_whole_demands
    return trim_whole_demands(world, recipient, demands, nation)


def dictated_settlement_clauses(world, nation: str, recipient: str, tier: int,
                                war_score: int, war_age: Optional[int] = None) -> List[Dict]:
    """The same letter in the TABLE's dialect (from / to / amount / region),
    for the settlement channel — one producer, two dialects. Every clause is
    stamped `authored_by` the dictating court: the player's solvency rule
    does not refuse a court's own ask (the transfer clamps to the purse)."""
    out: List[Dict] = []
    for d in dictated_demands(world, nation, recipient, tier, war_score, war_age=war_age):
        t = str(d.get("type") or "")
        if t == "gold_lump":
            out.append({"type": "gold_indemnity", "from": recipient, "to": nation,
                        "amount": int(d.get("value", 0) or 0)})
        elif t == "gold_per_turn":
            out.append({"type": "gold_per_turn", "from": recipient, "to": nation,
                        "amount": int(d.get("value", 0) or 0), "turns": int(d.get("turns", 0) or 0),
                        "surety_regions": list(d.get("surety_regions") or [])})
        elif t == "territory_cede":
            for r in d.get("regions") or []:
                out.append({"type": "territory_cede", "from": recipient, "to": nation, "region": str(r)})
        elif t == "create_client":
            out.append({"type": "create_client", "from": recipient, "to": nation,
                        "tag": d.get("tag"), "provinces": list(d.get("provinces") or []),
                        "client_display_name": d.get("client_display_name")})
        elif t == "forced_alliance":
            out.append({"type": "forced_alliance", "from": recipient, "to": nation})
        elif t == "continental_system_join":
            out.append({"type": "continental_system_join", "from": recipient, "to": nation})
    for clause in out:
        clause["authored_by"] = nation
    return out


def dictated_letter_words(world, demands: List[Dict]) -> str:
    """The letter's substance in one clause for the rail, the panel and the
    petitions: 'Flanders ceded; 1,620 gold and 162 a turn for 10 turns
    (Artois and Picardy held until paid); the Duchy of Normandy erected'."""
    from backend.game_logic.formations import formed_display_name as _fdn
    bits: List[str] = []
    lump = sum(int(d.get("value", 0) or 0) for d in demands if d.get("type") == "gold_lump")
    stream = next((d for d in demands if d.get("type") == "gold_per_turn"), None)
    ceded = [r for d in demands if d.get("type") == "territory_cede" for r in (d.get("regions") or [])]
    if ceded:
        bits.append(f"{', '.join(ceded)} ceded")
    if lump or stream:
        money = f"{lump:,} gold" if lump else ""
        if stream:
            s = (f"{int(stream.get('value', 0) or 0):,} a turn for {int(stream.get('turns', 0) or 0)} turns")
            money = f"{money} and {s}" if money else s
            held = list(stream.get("surety_regions") or [])
            if held:
                money += f" ({', '.join(held)} held until paid)"
        bits.append(money)
    for d in demands:
        if d.get("type") == "create_client":
            bits.append(f"{d.get('client_display_name') or d.get('tag')} erected")
    for d in demands:
        if d.get("type") == "forced_alliance":
            bits.append(f"an alliance imposed by {_fdn(world, str(d.get('to_nation') or ''))}")
        elif d.get("type") == "continental_system_join":
            bits.append("the Continental System kept")
        elif d.get("type") == "territory_compensate":
            # PC-R7 (ii)
            from backend.game_logic.compensation import compensation_words
            bits.append(compensation_words(d))
    return "; ".join(bits)


def settlement_terms_words(world, terms: List[Dict]) -> str:
    """`dictated_letter_words` for the table's dialect."""
    demands: List[Dict] = []
    for t in terms or []:
        tt = str(t.get("type") or "")
        if tt == "gold_indemnity":
            demands.append({"type": "gold_lump", "value": int(t.get("amount", 0) or 0)})
        elif tt == "gold_per_turn":
            demands.append({"type": "gold_per_turn", "value": int(t.get("amount", 0) or 0),
                            "turns": int(t.get("turns", 0) or 0),
                            "surety_regions": list(t.get("surety_regions") or [])})
        elif tt == "territory_cede":
            regions = list(t.get("regions") or ([t.get("region")] if t.get("region") else []))
            demands.append({"type": "territory_cede", "value": len(regions), "regions": regions})
        elif tt == "create_client":
            demands.append(dict(t))
        elif tt == "forced_alliance":
            demands.append({"type": "forced_alliance", "value": 1, "to_nation": str(t.get("to") or "")})
        elif tt == "continental_system_join":
            demands.append({"type": "continental_system_join", "value": 1})
        elif tt == "territory_compensate":
            demands.append(dict(t))
    return dictated_letter_words(world, demands)


def record_dictated_offer(world, nation: str, recipient: str, *, channel: str,
                          tier: int, summary: str, ask_gold: int) -> Optional[Dict]:
    """Ruling I item 2: the offer history on the war instance — one entry
    per dictated letter sent ({turn, proposer, recipient, channel, tier,
    label, summary, ask_gold, outcome}); `note_dictated_refusal` closes it."""
    instance = _find_war_instance_for_pair(world, nation, recipient)
    if instance is None:
        return None
    entry = {"turn": int(getattr(world, "current_turn", 0) or 0), "proposer": nation,
             "recipient": recipient, "channel": str(channel), "tier": int(tier),
             "label": DICTATED_TIER_LABELS.get(int(tier), ""), "summary": str(summary or ""),
             "ask_gold": int(ask_gold), "outcome": "sent"}
    history = instance.setdefault("offer_history", [])
    history.append(entry)
    if len(history) > OFFER_HISTORY_CAP:
        instance["offer_history"] = trim_offer_history(history)
    return entry


# T0-D (GR-61): the per-war history was an unbounded append — one entry a turn
# for every live dictated-peace war (89 entries, 23 KB in a 120-turn run),
# rewritten into every autosave. It is capped as `event_log` and
# `command_history` are; the trim keeps every entry the three readers need.
OFFER_HISTORY_CAP = 24


def trim_offer_history(history: List[Dict]) -> List[Dict]:
    """The last `OFFER_HISTORY_CAP` entries, plus — wherever older — each
    ordered pair's latest `DICTATED_RATCHET_CAP` refused/lapsed letters (the
    ratchet counts them up to its cap; `refused_peace_standing` reads the
    latest) and each (pair, channel)'s latest unanswered letter
    (`note_dictated_refusal` closes it). Order kept; pure."""
    keep = set(range(max(0, len(history) - OFFER_HISTORY_CAP), len(history)))
    refused_seen: Dict[tuple, int] = {}
    latest_answer: Dict[tuple, tuple] = {}
    sent_seen: set = set()
    for i in range(len(history) - 1, -1, -1):
        e = history[i]
        if not isinstance(e, dict):
            continue
        pair = (e.get("proposer"), e.get("recipient"))
        if e.get("outcome") in ("refused", "lapsed"):
            if refused_seen.get(pair, 0) < int(DICTATED_RATCHET_CAP):
                refused_seen[pair] = refused_seen.get(pair, 0) + 1
                keep.add(i)
            # and the pair's latest ANSWER by turn (two channels may answer
            # out of their sending order) — the standing refusal's read
            when = int(e.get("answered_turn", e.get("turn", 0)) or 0)
            if pair not in latest_answer or when > latest_answer[pair][0]:
                latest_answer[pair] = (when, i)
        elif e.get("outcome") == "sent":
            key = pair + (e.get("channel"),)
            if key not in sent_seen:
                sent_seen.add(key)
                keep.add(i)
    keep.update(i for _when, i in latest_answer.values())
    return [history[i] for i in sorted(keep)]


def note_dictated_refusal(world, nation: str, recipient: str, *, channel: str,
                          outcome: str = "refused") -> Optional[Dict]:
    """The latest dictated letter `nation` sent `recipient` on `channel` is
    REFUSED (or LAPSED unanswered) — the ratchet reads the count."""
    instance = _find_war_instance_for_pair(world, nation, recipient)
    if instance is None:
        return None
    for entry in reversed(instance.get("offer_history") or []):
        if (isinstance(entry, dict) and entry.get("proposer") == nation
                and entry.get("recipient") == recipient and entry.get("channel") == channel
                and entry.get("outcome") == "sent"):
            entry["outcome"] = str(outcome)
            entry["answered_turn"] = int(getattr(world, "current_turn", 0) or 0)
            return entry
    return None


def refused_peace_standing(world, recipient: str) -> Optional[Dict]:
    """Ruling I item 4: the refused dictated peace that STANDS against
    `recipient` — the latest refused / lapsed entry on a live instance within
    `REFUSED_PEACE_MEMORY_TURNS`, with the tier the next letter will carry.
    None when nothing stands. Read by the Charges of Empire, the marshals'
    petitions and the war panel."""
    turn = int(getattr(world, "current_turn", 0) or 0)
    best = None
    for instance in (getattr(world, "war_instances", {}) or {}).values():
        if not isinstance(instance, dict) or instance.get("ended_turn") is not None:
            continue
        for entry in instance.get("offer_history") or []:
            if not isinstance(entry, dict) or entry.get("recipient") != recipient:
                continue
            if entry.get("outcome") not in ("refused", "lapsed"):
                continue
            when = int(entry.get("answered_turn", entry.get("turn", 0)) or 0)
            if turn - when >= int(REFUSED_PEACE_MEMORY_TURNS):
                continue
            if not world.is_at_war(str(entry.get("proposer") or ""), recipient):
                continue
            if best is None or when > int(best.get("answered_turn", best.get("turn", 0)) or 0):
                best = dict(entry)
    if best is None:
        return None
    tier = int(best.get("tier", 0) or 0)
    nxt = min(int(DICTATED_TIER_CAP), tier + 1)
    best["next_tier"] = nxt
    best["next_label"] = DICTATED_TIER_LABELS[nxt]
    best["next_asks"] = DICTATED_TIER_ASKS[nxt]
    return best


def refused_peace_clause(world, recipient: str) -> str:
    """One sentence the petitions and the panel carry: Britain's terms -
    Flanders ceded; 1,620 gold (Frankfurt) - were refused at turn 19; her
    next letter will ask Châtillon's: a province and a client state."""
    standing = refused_peace_standing(world, recipient)
    if not standing:
        return ""
    from backend.game_logic.formations import formed_display_name as _fdn
    court = _fdn(world, str(standing.get("proposer") or ""))
    when = int(standing.get("answered_turn", standing.get("turn", 0)) or 0)
    verb = "lapsed unanswered" if standing.get("outcome") == "lapsed" else "were refused"
    summary = str(standing.get("summary") or "")
    return (f"{court}'s terms — {summary} ({standing.get('label')}) — {verb} at turn {when}; "
            f"her next letter will ask {standing['next_label']}'s: {standing['next_asks']}.")


def next_dictated_letter(world, nation: str, recipient: str) -> Optional[Dict]:
    """The war panel's read: what `nation`'s next letter would dictate to
    `recipient` — None unless the court is winning past P8's gate."""
    if not world.is_at_war(nation, recipient):
        return None
    score = int(get_war_score_for(world, nation, recipient))
    if score <= int(P8_DOMINANCE_SCORE):
        return None
    tier = dictated_tier(world, nation, recipient, score)
    # the figure the letter will carry: the court's diplomat's own multiplier
    gold_mult = float(_get_personality_modifiers(nation, world)["gold_demand_mult"])
    demands = dictated_demands(world, nation, recipient, tier["tier"], score, gold_mult)
    from backend.game_logic.formations import formed_display_name as _fdn
    from backend.display_names import possessive
    words = dictated_letter_words(world, demands)
    return {"tier": int(tier["tier"]), "label": tier["label"], "asks": tier["asks"],
            "ratchet": int(tier["ratchet"]), "capital_held": bool(tier["capital_held"]),
            "words": words,
            "display": (f"{possessive(_fdn(world, nation))} next letter would dictate "
                        f"{possessive(tier['label'])} terms: {words}.")}


def successor_peace(world, player: str) -> Optional[Dict]:
    """Ruling I item 5 — the regime arm (GE-2's owner): a Fall ends in a
    peace the SUCCESSOR government signs with the court that holds the
    line — recognition of the successor the term that buys one tier's
    leniency (Paris 1814: Talleyrand for Louis XVIII after the Senate's
    déchéance). {court, tier, label, terms, words, line} or None."""
    from backend.game_logic.formations import formed_display_name as _fdn
    best, best_score = "", None
    capital = world.get_nation_capital(player)
    holder = str(getattr(world.regions.get(capital), "controller", "") or "") if capital else ""
    for court in sorted(world.get_nations_at_war_with(player)):
        score = int(get_war_score_for(world, court, player))
        if court == holder:
            score += 1000
        if best_score is None or score > best_score:
            best, best_score = court, score
    if not best:
        return None
    score = int(get_war_score_for(world, best, player))
    full = dictated_tier(world, best, player, max(score, int(DICTATED_SCORE_STEP)))
    tier = max(0, int(full["tier"]) - 1)
    gold_mult = float(_get_personality_modifiers(best, world)["gold_demand_mult"])
    demands = dictated_demands(world, best, player, tier,
                               max(score, int(P8_DOMINANCE_SCORE) + 1), gold_mult)
    words = dictated_letter_words(world, demands)
    court = _fdn(world, best)
    # T0-D (GR-19): "the 1792 frontiers's terms" — the plural takes the
    # bare apostrophe (`display_names.possessive`, SRX-22's one rule).
    from backend.display_names import possessive
    line = (f"The successor government signs the peace with {court} at "
            f"{possessive(DICTATED_TIER_LABELS[tier])} terms — {words} — recognition of the new "
            f"government the term that bought the leniency ({possessive(full['label'])} terms were "
            f"the Emperor's to refuse).")
    return {"court": best, "tier": tier, "label": DICTATED_TIER_LABELS[tier],
            "refused_label": full["label"], "terms": demands, "words": words,
            "recognition": True, "line": line}

# ═══════════════════════════════════════════════════════════════════════════
# T3-4 — P8-AIM, THE AIM'S TERMS (the Tier-3 gate record §13.2 R5, November
# 9, 2026). A court at war with France that HOLDS the object of its war
# (`war_council.aim_sue_due` — ONE predicate with the AI–AI roads in
# `settlement_third_party`) offers peace on exactly that: its delivered
# provinces ceded, nothing more asked. The census found P8 already built
# (R116's Aggressive Dominance — the harsh peace past 40, PC-R3's dictated
# tiers), so R5's "new P8" lands as P8's first arm, sited above it at R5's
# 25: the aim's terms first; refused, the dictated ladder. The stable label
# is its own (`AIM_PEACE_TYPE`, so a refusal cools this letter and never
# P1's peace); the terms' type is "peace", the harsh peace's own pattern.
# ═══════════════════════════════════════════════════════════════════════════
AIM_PEACE_TYPE = "aim_peace"


def a_held_aim_offers_terms() -> bool:
    """T3-4's AI–player half: P8-Aim — a court holding its war's aim
    against France writes the aim's terms (`_aim_peace_letter`). Down:
    the pre-T3-4 ladder — the court writes only P8's dictated letter past
    40, or nothing."""
    return True


def aim_peace_assessment(world, nation: str, regions: List[str]) -> str:
    """Talleyrand's reading of the aim's letter, the provinces named."""
    from backend.game_logic.formations import formed_display_name
    from backend.game_logic.war_council import held_aim_clause
    court = formed_display_name(world, nation)
    clause = held_aim_clause(regions)
    verb = "is" if len(regions) == 1 else "are"
    return (f"Sire — {court} holds {clause}, the object she went to war for, "
            f"and offers peace if {'it' if len(regions) == 1 else 'they'} {verb} "
            f"ceded; the articles ask nothing more. Sign, and that front closes on her "
            f"terms; refuse, and she fights on.")


def _aim_peace_letter(nation: str, player: str, war_score: int, world,
                      gold_mult: float) -> Optional[Dict]:
    """The P8-Aim letter, or None: the aim held against France
    (`aim_sue_due`) and a province to cede (`aim_cessions` — the bilateral
    ratifier carries any held cession, so the client's soil the court took
    is named too). Built through the AI-2a envelope (`_build_proposal_terms`
    — at a winning score the peace arm adds nothing), one cession demand
    per province (the dictated letter's dialect), forced past the send
    filter (a statement of terms the payer may refuse — the captor's and
    the dictated letter's idiom)."""
    from backend.game_logic.war_council import aim_cessions, aim_sue_due
    if not aim_sue_due(world, nation, player):
        return None
    cessions = aim_cessions(world, nation, player, homeland_only=False)
    if not cessions:
        return None
    terms = _build_proposal_terms(nation, "peace", int(war_score), world,
                                  gold_mult=gold_mult)
    terms["demands"].extend({"type": "territory_cede", "value": 1,
                             "regions": [str(r)]} for r in cessions)
    proposal = _make_proposal(nation, AIM_PEACE_TYPE, 8, terms, world)
    proposal["_force_send"] = True
    proposal["decision_reason"] = "aim_held"
    proposal["aim_regions"] = list(cessions)
    proposal["talleyrand_assessment"] = aim_peace_assessment(world, nation, cessions)
    return proposal


def _p8_purse_floor(proposal: Dict, world) -> int:
    """The smallest indemnity a P8 peace will settle for, in the payer's coin.

    Reads `terms["target_nation"]` rather than `world.player_nation`. They are
    the same nation today by construction — an AST census finds exactly one
    call site that can pass `"harsh_peace"` (`:1552`), and it passes no
    `recipient`, which `_build_proposal_terms` normalises to the player — but
    reading the term keeps the seam nation-pair-general for free, which is the
    direction every other producer in this file has already moved.
    """
    payer = ((proposal.get("terms") or {}).get("target_nation")
             or getattr(world, "player_nation", "France"))
    treasury = int(getattr(world, "nation_gold", {}).get(payer, 0) or 0)
    return max(200, int(treasury * SETTLEMENT_OFFER_TREASURY_FRACTION))


def _reduce_p8_demands(proposal: Dict, nation: str, war_score: int, world) -> Dict:
    """A1: Iteratively reduce P8 harsh peace demands until proposal is viable.

    Steps:
    1. If acceptance score >= 20, return unchanged.
    2. Retry 1: Halve gold_lump demand, re-check.
    3. Retry 2: Drop weakest non-gold demand, re-check.
    4. Fallback: Replace all terms with minimal peace + the purse token,
       set _force_send.

    FA-21: steps 2 and 4 used to collapse to a FLAT 200 whatever the payer
    held — identically at a 200-gold chest and a 900,000-gold one — so the
    builder-side purse pricing could never reach the player. Both floors now
    read the payer's treasury.

    Two properties this must keep, and both are enforced by an explicit
    clamp rather than by the arithmetic happening to work out:

    * **A reduction never raises the demand.** An unclamped purse floor
      turned a built 532 into a delivered 997 — measured on the ambient
      board — which is a reduction function that increases the ask.
    * **A broke payer still sees the flat 200.** `max(200, …)` at the top
      and `min(…, built)` at the bottom mean the floor exceeds 200 only
      above a treasury of 1,333, so every legacy fixture (`make_world()`
      gives France 800) is byte-identical. ⚠ That is also why any test of
      this floor written on `make_world()` is VACUOUS — use a rich world.
    """
    import copy

    terms = proposal["terms"]
    acceptance = calculate_acceptance(terms, world)
    if acceptance["score"] >= 20:
        return proposal

    purse_floor = _p8_purse_floor(proposal, world)
    original_lump = max(
        (int(d.get("value", 0)) for d in terms.get("demands", [])
         if d.get("type") == "gold_lump"), default=0)

    # Retry 1: Halve gold_lump demands
    modified = copy.deepcopy(proposal)
    for d in modified["terms"].get("demands", []):
        if d.get("type") == "gold_lump":
            halved = max(purse_floor, int(d["value"]) // 2)
            d["value"] = max(200, min(int(d["value"]), halved))
    acceptance = calculate_acceptance(modified["terms"], world)
    if acceptance["score"] >= 20:
        return modified

    # Retry 2: Drop weakest non-gold demand (lowest value)
    non_gold = [d for d in modified["terms"].get("demands", []) if d.get("type") != "gold_lump"]
    if non_gold:
        weakest = min(non_gold, key=lambda d: d.get("value", 0))
        modified["terms"]["demands"].remove(weakest)
        acceptance = calculate_acceptance(modified["terms"], world)
        if acceptance["score"] >= 20:
            return modified

    # Fallback: minimal peace + the purse token.
    #
    # FA-21: this is where the row's defect actually lands, and it is worth
    # naming what the token IS. Once the acceptance model has refused every
    # reduction the demand has stopped being a negotiation — it is a
    # statement of terms the payer may refuse — so its size is the payer's
    # purse and nothing else. War score, war age, the EC-W4 cap and the
    # diplomat's hawk/dove multiplier are all ERASED from the delivered
    # figure by construction; that flatness is the design, not a leak.
    player = getattr(world, 'player_nation', 'France')
    fallback_terms = {
        "type": "peace",
        "proposer_nation": nation,
        "target_nation": player,
        "sweeteners": [],
        "demands": [{"type": "gold_lump",
                     "value": max(200, min(purse_floor, original_lump)
                                  if original_lump else 200)}],
        "clauses": [],
    }
    modified["terms"] = fallback_terms
    modified["_force_send"] = True
    return modified


def _determine_upgrade_type(nation: str, world) -> Optional[str]:
    """Determine what upgrade the AI should propose based on current state.

    Returns the next valid upgrade type or None if already at max or
    relations are insufficient for the target state.
    """
    from backend.game_logic.diplomacy import STATE_RELATION_REQUIREMENTS
    player = getattr(world, 'player_nation', 'France')
    current_state = world.get_diplomatic_state(player, nation)

    # Map current state to next upgrade in the path
    upgrade_map = {
        "PEACE": ("open_borders", "OPEN_BORDERS"),
        "OPEN_BORDERS": ("non_aggression", "NON_AGGRESSION"),
        "NON_AGGRESSION": ("defensive_alliance", "DEFENSIVE_ALLIANCE"),
        "DEFENSIVE_ALLIANCE": ("alliance", "ALLIANCE"),
    }

    entry = upgrade_map.get(current_state)
    if entry is None:
        return None

    proposal_type, target_state = entry

    # Check relation requirement — don't propose if relations are too low
    diplo_key = world._make_diplo_key(player, nation)
    relation = world.nation_relations.get(diplo_key, 0)
    req = STATE_RELATION_REQUIREMENTS.get(target_state)
    if req is not None and relation < req:
        return None

    return proposal_type


# W6-10: map a low-tier ask type to its target state for legality checks.
_ASK_TARGET_STATE = {
    "open_borders": "OPEN_BORDERS",
    "non_aggression": "NON_AGGRESSION",
    "defensive_alliance": "DEFENSIVE_ALLIANCE",
    "alliance": "ALLIANCE",
}


def _hegemony_ask_candidates(nation: str, diplo_state: str, relation: int,
                             world) -> List[str]:
    """W6-10 anti-monotony: the P3 hegemony-pressure ask varies by relation
    band instead of always leading with open_borders (live audit: five
    identical open-borders proposals in five turns). Candidates are tried
    in order and the per-type cooldown skips a recently rejected/lapsed
    ask, so consecutive approaches differ. Every candidate is a legal
    upward transition whose relation requirement is met — the same rules
    _determine_upgrade_type enforces (R98 jumps allowed). Strictly UPWARD:
    validate_transition also allows adjacent downgrades, which a
    shelter-seeking ask must never propose."""
    from backend.game_logic.diplomacy import (
        STATE_RELATION_REQUIREMENTS, _UPGRADE_ORDER,
    )
    ladder = _determine_upgrade_type(nation, world)
    if relation > 30:
        ordered = ([ladder] if ladder else []) + [
            "non_aggression", "open_borders"]
    elif relation >= 0:
        # The ladder rides LAST as the escalation fallback — a court already
        # at NON_AGGRESSION has no lower-tier ask left, but can still seek
        # the next rung (pre-W6-10 behavior preserved for deep states).
        ordered = ["non_aggression", "friendly_gift", "open_borders"] + (
            [ladder] if ladder else [])
    else:
        ordered = ["friendly_gift", "open_borders"] + (
            [ladder] if ladder else [])

    result: List[str] = []
    for ptype in ordered:
        base = ptype
        if ptype == "friendly_gift":
            # The gift softens the highest LEGAL low-tier ask (see
            # _build_proposal_terms).
            base = "non_aggression" if relation >= 0 else "open_borders"
        target_state = _ASK_TARGET_STATE.get(base)
        if target_state is None:
            continue
        if (diplo_state not in _UPGRADE_ORDER
                or target_state not in _UPGRADE_ORDER
                or _UPGRADE_ORDER.index(target_state)
                <= _UPGRADE_ORDER.index(diplo_state)):
            continue
        req = STATE_RELATION_REQUIREMENTS.get(target_state)
        if req is not None and relation < req:
            continue
        if ptype not in result:
            result.append(ptype)

    # AI-2c (§3.4): the power's statecraft reorders the surviving
    # candidates so its preferred instrument family leads — Prussia
    # reaches for gold before pacts, Austria for pacts before gold.
    # A stable partition, order only; runs BEFORE the NA-2 front-move
    # so the design still outranks the style.
    from backend.game_logic.statecraft import order_asks_by_statecraft
    result = order_asks_by_statecraft(nation, result, world)

    # NA-2 §5.3: an ask that ADVANCES the court's active design leads the
    # list — a guard_neutrality court asks first for the pact its agenda
    # IS (Prussia's armed neutrality seeks the non-aggression guarantee).
    # Legality/relation gates above are unchanged; this is order only.
    from backend.game_logic.agendas import ask_advances_agenda
    for ptype in list(result):
        if ask_advances_agenda(nation, ptype, world):
            result.remove(ptype)
            result.insert(0, ptype)
            break
    return result


def _generate_intent_ask(nation: str, world, diplo_state: str,
                         relation: int, gold_mult: float) -> Optional[Dict]:
    """AI-2 (AI_INTENT_SPEC §4.2) — P-Intent, the peacetime pursuit rung.

    The court's derived intent picks the ask, not the France-relative
    scalars: what it wants, who stands in the way, and what rung of the
    ladder it is prepared to pay. Three arms, first match wins:

    1. THE DESIGN PURCHASE — the obstacle is France and the court is at
       `ask`/`buy`: it asks for the coveted province (paying at `buy`).
       Accept cedes it and the design satisfies (§3.1a a — descent live);
       Reject writes the §5 pin 8 refusal record AI-3 escalates from.
    2. SELL-NEUTRALITY (AI-2d) — the court is fighting a war France is
       not in, and France looms (hostile relation, or the §3.5 mirror
       reads the court as Napoleon's next target): it pays France to
       stay out. Acceptance mints the §3.3 compact.
    3. THE ALIGNMENT ASK — the obstacle is a third court France is also
       hostile to, and this court is at `align`+: it seeks the pact
       ("the enemy of my obstacle").

    Deckless/vassal/survival courts return None (pin 18 — the rung
    falls through to today's behaviour byte-identically). Every
    envelope is tagged `intent_ask` for the §4.2c budget.
    """
    from backend.game_logic.intent import get_nation_intent
    player = getattr(world, "player_nation", "France")
    view = get_nation_intent(nation, world)
    if view.want_id is None or view.survival:
        return None

    proposal = None

    # ── Arm 1: the design purchase / polite request ──
    if (proposal is None and view.against == player
            and view.price in ("ask", "buy")):
        ptype = "design_purchase"
        if not _is_on_cooldown(nation, ptype, world, 0):
            terms = _build_proposal_terms(nation, ptype, 0, world,
                                          gold_mult=gold_mult)
            if terms.get("demands"):  # a demandable region + legal upgrade
                proposal = _make_proposal(nation, ptype, 5, terms, world)

    # ── Arm 2: sell-neutrality (AI-2d's Stage C half) ──
    # Two honesty gates: a court at `coerce`/`fight` does not PAY for
    # peace — it demands (the NA-5 ultimatum rung owns that); and a
    # court whose design obstacle IS France does not buy French
    # neutrality in a side war while coveting French soil — its
    # France-directed instruments are the design purchase above and
    # the ultimatum ladder (so an ultimatum-ready court still reaches
    # NA-5 untouched).
    if (proposal is None
            and view.price in ("ask", "buy", "align", "bandwagon")
            and view.against != player):
        wars = world.get_nations_at_war_with(nation)
        # Review fix (the lump farm): a court that has ALREADY bought
        # France's neutrality does not re-offer while the compact
        # stands — one lump per term.
        already_bought = any(
            r.get("kind") == "neutrality" and r.get("payer") == nation
            and r.get("recipient") == player
            for r in getattr(world, "directed_sponsorships", []) or [])
        if wars and player not in wars and not already_bought:
            from backend.game_logic.intent import get_france_perceived_intent
            _price, _weight, perceived_target = (
                get_france_perceived_intent(world))
            looming = relation < 0 or perceived_target == nation
            # NON_AGGRESSION must be a strictly upward step from here.
            legal = diplo_state in ("PEACE", "OPEN_BORDERS")
            if looming and legal:
                ptype = "sell_neutrality"
                if not _is_on_cooldown(nation, ptype, world, 0):
                    terms = _build_proposal_terms(nation, ptype, 0, world,
                                                  gold_mult=gold_mult)
                    # A real offer, not a token - and one the table would
                    # sign (`deliver_ai_proposal` withholds a refused
                    # treaty; the ask then burned an intent slot and
                    # silenced the court's lower rungs every turn - the
                    # October 27, 2026 sweep).
                    if (terms.get("sweeteners")
                            and slot_claim_allowed(
                                world, nation, str(terms.get("type") or ""), player)):
                        proposal = _make_proposal(nation, ptype, 5, terms,
                                                  world)

    # ── Arm 3: the alignment ask ──
    if (proposal is None and view.against
            and view.against != player
            and view.price in ("align", "bandwagon")):
        obstacle_key = world._make_diplo_key(player, view.against)
        player_hostile = (world.is_at_war(player, view.against)
                          or int(world.nation_relations.get(
                              obstacle_key, 0) or 0) < 0)
        if player_hostile:
            upgrade = _determine_upgrade_type(nation, world)
            if upgrade and not _is_on_cooldown(nation, upgrade, world, 0):
                terms = _build_proposal_terms(nation, upgrade, 0, world,
                                              gold_mult=gold_mult)
                proposal = _make_proposal(nation, upgrade, 5, terms, world)

    if proposal is not None:
        proposal["intent_ask"] = True  # §4.2c: its own delivery budget
    return proposal


# ═══════════════════════════════════════════════════════════════
# P7: OPPORTUNISM CHECK
# ═══════════════════════════════════════════════════════════════

def _national_strength(nation: str, world) -> int:
    """Fog-free national strength on the diplomatic-ledger basis (sum of
    standing marshal strengths — diplomatic_ledger.py's army_strength sum).
    The ledger fogs only the DISPLAY formatting; this is the raw number."""
    return int(sum(m.strength for m in world.marshals.values()
                   if m.nation == nation and m.strength > 0))


def _has_live_ultimatum(world) -> bool:
    """NA-5 §8: max ONE live ultimatum world-wide — scan the active slot
    and the mailbox queue for an undecided incoming_ultimatum dialogue."""
    dm = world.dialogue_manager
    current = dm.peek()
    if current and current.get("type", "") == "incoming_ultimatum":
        return True
    return any(item.get("type", "") == "incoming_ultimatum"
               for item in dm._queue)


def _ultimatum_demandable_regions(nation: str, world) -> List[str]:
    """Unmet ACQUIRE-design targets the player DIRECTLY controls, minus the
    player's capital. The demand must be cedeable by the player's own hand —
    a target held by a player vassal concerns the bloc but cannot ride a
    cession clause the player can sign, and the capital is never demandable
    (conscious tightening of §8's "player-bloc" wording, pinned in tests)."""
    from backend.game_logic.agendas import get_active_agenda
    view = get_active_agenda(nation, world)
    if view is None or view.survival or view.type != "acquire_regions":
        return []
    player = getattr(world, "player_nation", "France")
    player_capital = world.get_nation_capital(player)
    demandable = []
    for region_name in view.regions:
        if region_name == player_capital:
            continue
        region = world.regions.get(region_name)
        if region is not None and getattr(region, "controller", None) == player:
            demandable.append(region_name)
    return demandable


def _generate_agenda_ultimatum(nation: str, world) -> Optional[Dict]:
    """NA-5 §8 (R162): the ultimatum rung body — the caller has already
    established at-peace and relation < 0. The remaining gates (each one
    falsified in test_nation_agendas_ultimatums.py): the court stands at
    `coerce` on ITS OWN ladder with the player as the obstacle (AI-5 §4.5 —
    the ultimatum is the coerce RUNG, not a terminal gesture: a court that
    is not prepared to pay coercion's price does not bluff it), per-nation
    15-turn cooldown clear, no live ultimatum anywhere, outside the
    player's bloc, an active acquire design with a player-held unmet
    target, and fog-free national strength >= AI_ULTIMATUM_STRENGTH_RATIO
    x the player's.

    Building Blocks: terms via the player's own generate_ultimatum_terms
    with the direction inverted (issuer=the AI court, target=the player)
    and the design target as the territory demand. `_force_send` bypasses
    the player-side acceptance filter — ultimatum demands score terribly
    by construction; the send is the point. The cooldown starts at ISSUE,
    so an ignored (lapsed) ultimatum does not return next turn.
    """
    from backend.game_logic.diplomatic_templates import generate_ultimatum_terms

    player = getattr(world, "player_nation", "France")

    # AI-5 (§4.5): NA-5 re-homed as the ladder's coerce rung. The court
    # must have CLIMBED to coerce — weight >= the coerce floor, against
    # the player — before an ultimatum leaves the chancery. Yielding then
    # satisfies the design and the rung falls (§3.1a descent, derived);
    # historically exact: Potsdam's ultimatum came when France was
    # stretched across two fronts, not on a quiet morning.
    from backend.game_logic.intent import get_nation_intent, rung_index
    intent_view = get_nation_intent(nation, world)
    if (intent_view.against != player
            or rung_index(intent_view.price) < rung_index("coerce")):
        return None

    cooldowns = _get_cooldowns(world)
    if cooldowns.get(f"{nation}|ultimatum", 0) > 0:
        return None
    if _has_live_ultimatum(world):
        return None
    if nation in set(world.get_bloc_members(player)):
        return None
    demandable = _ultimatum_demandable_regions(nation, world)
    if not demandable:
        return None
    own_strength = _national_strength(nation, world)
    if own_strength <= 0:
        return None  # a court with no army in the field cannot menace
    if own_strength < _national_strength(player, world) * AI_ULTIMATUM_STRENGTH_RATIO:
        return None

    terms = generate_ultimatum_terms(
        player, world, issuer=nation, demand_regions=demandable)
    if not any(d.get("type") == "territory_cede"
               for d in terms.get("demands", [])):
        return None  # the design target must actually ride the demand

    proposal = _make_proposal(nation, "ultimatum", 7, terms, world)
    proposal["_force_send"] = True
    cooldowns[f"{nation}|ultimatum"] = int(AI_ULTIMATUM_COOLDOWN_TURNS)
    _set_cooldowns(world, cooldowns)
    return proposal


def apply_ultimatum_rejection_cooldowns(nation: str, world) -> None:
    """NA-5: rejection re-arms the nation cooldown and FLOORS the ultimatum
    type key at the full AI_ULTIMATUM_COOLDOWN_TURNS. Ultimatums get their
    own applier because apply_rejection_cooldowns OVERWRITES the type key
    with TYPE_REJECTION_COOLDOWN — which would shorten the issue-time 15
    down to 6 (the documented cooldown-overwrite trap, inverted)."""
    cooldowns = _get_cooldowns(world)
    cooldowns[f"{nation}|nation"] = max(
        int(cooldowns.get(f"{nation}|nation", 0)),
        int(NATION_REJECTION_COOLDOWN))
    cooldowns[f"{nation}|ultimatum"] = max(
        int(cooldowns.get(f"{nation}|ultimatum", 0)),
        int(AI_ULTIMATUM_COOLDOWN_TURNS))
    _set_cooldowns(world, cooldowns)


def _count_nations_at_war_with_france(world) -> int:
    """Count how many nations France is currently at war with."""
    player = getattr(world, 'player_nation', 'France')
    count = 0
    for nation in getattr(world, 'enemy_nations', []):
        if world.is_at_war(player, nation):
            count += 1
    return count


# ═══════════════════════════════════════════════════════════════
# MAIN ENTRY POINT: process_diplomatic_phase
# ═══════════════════════════════════════════════════════════════

# GE-1 R1: the captor's terms (see the rung in `process_diplomatic_phase`) —
# a guaranteed captor offer on the captivity clock's cadence, where the
# pre-GE-1 roads guaranteed none.
CAPTOR_OFFER_INTERVAL = 3


def _captor_offer_due(nation: str, player: str, world) -> bool:
    """True on the captivity clock's offer turns when `nation` holds the
    player's sovereign (armed worlds only)."""
    from backend.game_logic import fall, game_end
    if not game_end.endings_armed(world):
        return False
    sov = fall.sovereign_of(world, player)
    if sov is None or getattr(sov, "captured_by", "") != nation:
        return False
    clock = (getattr(world, "fall_clock", {}) or {}).get(fall.ARM_CHAINS) or {}
    if clock.get("captor") != nation:
        return False
    turns = int(clock.get("turns", 0) or 0)
    return turns >= 1 and (turns - 1) % CAPTOR_OFFER_INTERVAL == 0


# ═══════════════════════════════════════════════════════════════════
# SR-1d — PR-D1b "The League Treats When Spent" (Score Mandate Chunk 1,
# September 26, 2026; ruled September 23 under the delegated grant).
#
# The AI's multi-party settlement OFFER to the player was gated only
# structurally (the war live, multi-party, the player in it, a known leader,
# ≥ 2 turns old, off cooldown) — it read no exhaustion, no war score and no
# wants-peace term, so every coalition war against the player ended 3–4
# turns after it started (the commanded arm's turn-4 "Settlement Ratified:
# France vs Austria + Britain + Russia (7 pairs resolved)", the league then
# spent for half of France's alarm). The gate is P1's OWN coalition
# break-ranks clause — NOT `effective_peace_threshold` (that was
# transcription drift; simulated literally it kept the league at war until
# turns 26–36 and France collapsed to 9–11 provinces) — extracted here as
# ONE helper so P1 behaves exactly as before, and applied to the OFFERING
# LEADER of the active coalition's war against the player only: in the
# producer loop and at the two `request_terms` checkpoints, never in
# `_settlement_offer_eligible_for_war` (mediation shares it and stays
# ungated by construction). The player's own peace PROPOSAL stays open.
# Measured (the ruling's simulation): the league's first offer t3 → t10,
# the war's end t4 → t11 on 3 seeds; on this board the gate behaves as a
# ~10-turn floor because Britain's exhaustion arm (WE ≥ 80 by t10) fires
# first. Flip lever, not a config surface.
# ═══════════════════════════════════════════════════════════════════

THE_LEAGUE_TREATS_WHEN_SPENT = True

# P1's four arms, named. The literals were unnamed in the clause; they are
# the SAME numbers, read from here by both the clause and the offer gate.
BREAK_RANKS_WAR_SCORE = -50           # war score < -50
BREAK_RANKS_EXHAUSTION = 80           # war exhaustion > 80
BREAK_RANKS_LONG_WAR_TURNS = 8        # 8+ turns at war …
BREAK_RANKS_LONG_WAR_SCORE = -60      # … at war score < -60
WAR_EXHAUSTION_PER_TURN_AT_WAR = 8    # coalition.py's own tick (+8 a turn at war)


def break_ranks_lines(world, nation: str, *, depth: Optional[Dict] = None) -> Dict:
    """P1's four lines for `nation`, as the clause reads them TODAY: `score`
    (< -50), `exhaustion` (> 80), `long_war_score` (< -60 after 8 turns),
    `pressburg` (< -30, a satisfied design) — each read DEEPER while the
    league's bond binds her (PC-R7 (ii) part 3, Chaumont: `bond.
    break_ranks_depth` — the score lines by the bond's points at the
    bilateral's score rate, the exhaustion line by §6a's ease rate). `depth`
    overrides the read (the paymaster's would-be bond). `bond` names the
    payer, "" without one. ONE read for the clause, the league gate's clock,
    the war popup's "she tires at" and the truce's spent line."""
    from backend.game_logic.agendas import AGENDA_SEPARATE_PEACE_SCORE
    if depth is None:
        from backend.game_logic.bond import break_ranks_depth
        from backend.game_logic.coalition import league_target
        # OCT27-D2 (S14i): the bond against the LEAGUE's target binds her
        # (an eclipse league's bond had no depth: the read was France's).
        depth = break_ranks_depth(world, nation, league_target(world))
    d_score = int((depth or {}).get("score", 0) or 0)
    d_we = int((depth or {}).get("exhaustion", 0) or 0)
    return {
        "score": BREAK_RANKS_WAR_SCORE - d_score,
        "exhaustion": BREAK_RANKS_EXHAUSTION + d_we,
        "long_war_score": BREAK_RANKS_LONG_WAR_SCORE - d_score,
        "pressburg": AGENDA_SEPARATE_PEACE_SCORE - d_score,
        "bond": str((depth or {}).get("payer") or ""),
        "depth": {"score": d_score, "exhaustion": d_we},
    }


def coalition_break_ranks_reason(world, nation: str, *, war_score: int,
                                 diplo_key: str, depth: Optional[Dict] = None) -> Optional[str]:
    """Why a coalition member may sue on its own — P1's break-ranks clause
    as ONE predicate: `score` (war score < -50), `exhaustion` (WE > 80),
    `long_war` (8+ turns at war and score < -60), `pressburg` (NA-2 §5.4: a
    court whose design is satisfied, at score < -30). None = it stays
    loyal. `diplo_key` is the member's pair with the player (the war
    duration is pair-keyed, as P1 reads it). PC-R7 (ii) part 3: the lines
    are `break_ranks_lines` — deeper while the league's bond binds her
    (`depth` overrides the bond's read: the paymaster's would-be bond).

    Kept exactly as P1 wrote it, including a limb that cannot fire: a score
    under -60 is under -50, so the `long_war` arm is subsumed by `score`
    and has been dead since it was written (found while extracting; kept
    so P1 behaves byte-identically, recorded here rather than repaired —
    changing the clause is a balance question, not this row's)."""
    from backend.game_logic.agendas import agenda_separate_peace_ready
    lines = break_ranks_lines(world, nation, depth=depth)
    war_duration = int(world.current_turn) - int(
        world.war_start_turns.get(diplo_key, world.current_turn))
    nation_we = int(world.war_exhaustion.get(nation, 0) or 0)
    if war_score < lines["score"]:
        return "score"
    if nation_we > lines["exhaustion"]:
        return "exhaustion"
    if war_duration >= BREAK_RANKS_LONG_WAR_TURNS and war_score < lines["long_war_score"]:
        return "long_war"
    if war_score < lines["pressburg"] and agenda_separate_peace_ready(nation, world):
        return "pressburg"
    return None


# PC-R1 (iii) — ruling C item 2 (the peace report §46, October 16, 2026):
# ONE consent read. Whether a court will LEAVE the league for a peace with
# France is judged by the court's OWN readiness — P1's break-ranks clause
# and its own peace threshold, read for the recipient of France's letter —
# never by the side mean (the table's old read) nor by the bare bilateral
# arithmetic. The same predicate the AI uses to decide whether to sue, so
# the wizard, the chip, the war card, the counsel and the bilateral
# formula's league term (`calculate_acceptance`'s `coalition_loyalty`,
# COALITION_SPEC §6a — finally built) all describe the same court.
P1_PEACE_SPLIT = -70   # P1 sends a PEACE below this, a truce above it (the split stays, §46 D)
COALITION_LOYALTY_EASE_PER = 10       # … easing one point per this much war exhaustion (§6a's `we // 10`)


def _coalition_loyalty_base() -> int:
    """PC-F20 (S13e part 3): the §6a number has ONE home — `coalition.py`'s
    COALITION_LOYALTY_BASE (the formula's own module) — read here, never retyped."""
    from backend.game_logic.coalition import COALITION_LOYALTY_BASE
    return int(COALITION_LOYALTY_BASE)


def honest_peace_never_silent(proposal: Dict) -> None:
    """PC-F9 (the peace report Part II §10, §46 D): the silent band. A court
    beaten past the split in a young war chose a PEACE whose honest letter
    (no demands) fell under the send filter — the war-age penalty on the
    player's reading — and no letter went at all: on the user's board
    Austria at -73 sent nothing until war age 8. The honest peace is
    FORCE-SENT (the captor's and the Congress's idiom): the beaten court
    sues, the player reads the letter at its honest score and decides; the
    court stays COVERED by the next settlement (a truce fallback would have
    truced her out of coverage, F32). A seam the series attribution holds
    down (`--seam backend.game_logic.ai_diplomacy:honest_peace_never_silent=lambda p: None`)."""
    proposal["_force_send"] = True
    proposal["honest_peace_fallback"] = True


def a_strangled_britain_writes_without_contact() -> bool:
    """Row OC, OC-3 — BRIT-1 (ruled November 17, 2026, BA-6; built November
    18): the Strangulation arc's whole design is Britain brought to the table
    without a soldier crossing water (NAVAL_SPEC §5.1), yet P2's no-contact
    window (`P2_NO_CONTACT_ESCAPE_TURNS`, fifteen deadlocked turns) held a
    Britain whose ports the System had closed and whose exhaustion had passed
    the break-ranks line: on the benchmark's shut-out arm (SHUT-H) she sat
    strangled, untouched and past 80 for six turns and could not write.
    History agrees with the rule: Britain opened talks uninvaded — Malmesbury
    1796, Lille 1797, the London preliminaries 1801 / Amiens 1802 — never after
    a lost land battle, and France could refuse. Down: the window binds her."""
    return True


def strangled_without_contact(world, nation: str) -> bool:
    """OC-3 (BRIT-1): True while `nation` is the trade power
    (`naval.trade_dominance_nation` — data, never a literal), the
    Continental System closes at least its first tier of her ports
    (`naval.CS_WE_TIERS`' lowest step, 0.40 — the tier at which the System
    starts to raise her exhaustion), and her war exhaustion is past her
    break-ranks line (`break_ranks_lines` — 80, the same line that frees a
    league member to treat on its own account). P2 then reads the ordinary
    stalemate window, as if she had fought: a strangled court may ASK for an
    armistice; France decides. Closure alone is not enough — it never
    brought Britain to the table in 1808 or 1810–12 (the System leaked)."""
    if not a_strangled_britain_writes_without_contact():
        return False
    from backend.game_logic import naval
    if naval.trade_dominance_nation(world) != nation:
        return False
    if naval.closure_against(world, nation) < naval.CS_WE_TIERS[-1][0]:
        return False
    we = int((getattr(world, "war_exhaustion", {}) or {}).get(nation, 0) or 0)
    return we > int(break_ranks_lines(world, nation)["exhaustion"])


def p2_league_gate(world, nation: str, *, war_score: int, diplo_key: str) -> bool:
    """PC-F20 (S13e part 3): P1's coalition gate, read by P2 — True while the
    court is a league member with NO reason of its own to break ranks
    (`coalition_break_ranks_reason` is None): it does not truce out of a
    stalemate on its own account; the league treats when spent. The series
    attribution holds it down (`--seam backend.game_logic.ai_diplomacy:
    p2_league_gate=lambda *a, **k: False`)."""
    from backend.game_logic.coalition import is_coalition_member, league_target
    if not is_coalition_member(nation, world):
        return False
    # OCT27-D2 (S14i): the league gates the war it was formed for — a court in
    # a league against Austria truces with France on its own account.
    if league_target(world) not in str(diplo_key).split("|"):
        return False
    return coalition_break_ranks_reason(
        world, nation, war_score=war_score, diplo_key=diplo_key) is None


def _one_envoy_for_this_war(world, nation: str, player: str) -> bool:
    """FA-S17-15's rule as ONE read (PC-F20 extends it to P2 and P8): True
    while a settlement letter for the court's war with the player is on the
    desk or promoted — the letter carries the peace; no twin envoy."""
    _war = _find_war_instance_for_pair(world, nation, player)
    _war_id = str((_war or {}).get("war_id") or "")
    if not _war_id:
        return False
    _pending = getattr(world, "pending_settlement_dialogues", None) or []
    return bool(_settlement_offer_already_pending(_pending, war_id=_war_id)
                or _settlement_offer_already_promoted(world, war_id=_war_id))


def coalition_loyalty_penalty(world, court: str, opponent: str) -> int:
    """COALITION_SPEC §6a's coalition-loyalty penalty on a separate peace
    with `court` (PC-R1 iii): `min(-15 + we // 10, 0)` while the court is
    a league member with NO reason of its own to break ranks
    (`court_own_readiness` — P1's own clause); 0 once it would sue on its
    own account, and 0 outside a league. The ONE source the bilateral
    formula (`calculate_acceptance`) reads; the table's per-court scorer
    reads the court's own consent in PC-R4 (S13e part 3)."""
    ready = court_own_readiness(world, court, opponent)
    if not ready["loyal"]:
        return 0
    return int(min(_coalition_loyalty_base()
                   + int(ready["exhaustion"]) // COALITION_LOYALTY_EASE_PER, 0))


def _hope_alive(world, court: str, opponent: str) -> bool:
    """`diplomacy.truce_hope_alive(...)["alive"]`, read only where the
    readiness needs it (the court sues above the split)."""
    from backend.game_logic.diplomacy import truce_hope_alive
    return bool((truce_hope_alive(world, court, opponent) or {}).get("alive"))


def court_own_readiness(world, court: str, opponent: str) -> Dict:
    """What `court` itself would do about its war with `opponent`, as its own
    AI reads it: `score` (the pair war score from the court's side), its
    `threshold` (`effective_peace_threshold`), `sues` (score under the
    threshold), `in_league` (a member of the active coalition against the
    opponent), `break_ranks` (P1's reason — 'score' / 'exhaustion' /
    'long_war' / 'pressburg' — or None while it stays loyal), `loyal` (in
    the league and no reason to break ranks: the §6a penalty applies),
    `letter` ('peace' below the P1 split, 'truce' while it sues above it, ''
    otherwise) and `exhaustion`. Pure read; every field an int/bool/str."""
    from backend.game_logic.coalition import is_coalition_member, league_target
    key = world._make_diplo_key(court, opponent)
    at_war = bool(world.is_at_war(court, opponent))
    score = int(get_war_score_for(world, court, opponent)) if at_war else 0
    threshold = int(effective_peace_threshold(court, opponent, world))
    # OCT27-D2 (S14i): in the league against THIS opponent — an eclipse
    # league's member is loyal against Austria, and owes France nothing.
    in_league = bool(opponent == league_target(world) and is_coalition_member(court, world))
    reason = (coalition_break_ranks_reason(world, court, war_score=score, diplo_key=key)
              if at_war and in_league else None)
    sues = bool(at_war and score < threshold)
    exhaustion = int(world.war_exhaustion.get(court, 0) or 0)
    # PC-R7 (ii) part 3: the league's bond on her (the payer's name, "" without)
    from backend.game_logic.bond import bond_on
    _bond = bond_on(world, court, opponent) if (at_war and in_league) else None
    return {
        "court": court, "opponent": opponent, "at_war": at_war,
        "score": int(score), "threshold": int(threshold), "sues": sues,
        "in_league": in_league, "break_ranks": reason or "",
        "loyal": bool(in_league and at_war and reason is None),
        # P1's own choice (the October 27, 2026 sweep): a peace below the
        # split, and ABOVE it a truce only while the court's hope is alive
        # (`truce_hope_alive`, the same read P1 makes) - the panel said
        # "her letter asks a truce" where the letter that came was a peace.
        "letter": ("peace" if (sues and (score < P1_PEACE_SPLIT
                                         or not _hope_alive(world, court, opponent)))
                   else "truce" if sues else ""),
        "exhaustion": exhaustion,
        "bond": str((_bond or {}).get("payer") or ""),
    }


# PR-D1d (SR-2c, September 26, 2026): "a new war is not a spent league". The
# SR-1d gate was scoped to the active league's war, so a war France RE-
# DECLARES after the league's peace drew an offer at war-age 2 (measured on
# the ruling's simulation: Austria asking 4,263g at turn 13). Three rules
# were MEASURED on the same commanded arm before the choice
# (`docs/SCORE_MANDATE_PLAN.md` §2 Chunk 2, SR-2c's landing record); the
# rule is (c): a war the PLAYER declared (any of the player's live pairs in
# it carries PR-D1c's `declared_by` stamp) is gated on its LEADER's
# break-ranks clause — the row's own completion test. (a) every multi-party
# war gated, and (b) the war-age floor read from the pair's own reopening,
# were measured and not chosen (their levers retired with CODE-1 batch 5).


def player_declared_this_war(war: Dict, player: str) -> bool:
    """True when ANY live pair of the player's in this war carries the
    player's own declaration stamp (PR-D1c's `declared_by`). The leader may
    be a court the cascade brought in (measured: a French declaration on
    Austria brings Britain and Russia back to Austria's side), and the war is
    still the one the player started."""
    meta = (war.get("diplo_key_meta") or {}) if isinstance(war, dict) else {}
    for pair, entry in meta.items():
        if not isinstance(entry, dict) or str(player) not in str(pair).split("|"):
            continue
        if str(entry.get("pair_status") or "") != "war":
            continue
        if str(entry.get("declared_by") or "") == str(player):
            return True
    return False


def settlement_war_age_start(war: Dict, *, player: str) -> int:
    """The turn the producer's war-age floor counts from: the instance's
    `created_turn`. (PR-D1d's option (b) — the later of that and the
    player's pair's own reopening — was measured and not chosen; its lever
    was retired with CODE-1 batch 5, October 12, 2026.)"""
    return int(war.get("created_turn") or 0)


def league_offer_gate(world, war: Dict, *, player: str) -> Optional[Dict]:
    """The offer gate for ONE war. None = ungated (the war is not the active
    coalition's war against the player — nor, under PR-D1d's rule (c), a
    war the player declared — or the leader may break ranks). Otherwise a
    dict naming the gate: `{"reason": "league_not_spent"
    | "war_not_spent", "leader", "war_score", "exhaustion", "turns_at_most"}`
    — the honest clock is the exhaustion arm's: at +8 a turn at war the
    leader passes 80 in at most ⌈(81 − N) / 8⌉ turns (the other arms may
    open it sooner)."""
    if not THE_LEAGUE_TREATS_WHEN_SPENT or not isinstance(war, dict):
        return None
    side_by_nation = war.get("side_by_nation") or {}
    player_side = side_by_nation.get(player)
    if not player_side:
        return None
    leader = _settlement_offer_opposing_side_leader(war, player_side=player_side)
    if not leader:
        return None
    coalition = getattr(world, "active_coalition", None)
    leagues_war = bool(
        coalition and coalition.get("target_nation") == player
        and leader in (coalition.get("members") or [])
    )
    # PC-F58 (S13e part 3): where the war is the LEAGUE's, the gate reads
    # the COALITION's leader, not the instance's — a coalition's declarations
    # welded into an AI design war's instance (austerlitz t24: the Fourth
    # Coalition's pairs on Austria's war_3) read Austria's exhaustion and
    # score for Britain's league. The coalition leader must sit on the
    # opposing side and be at war with the player, else the instance leader.
    if leagues_war:
        _cl = str(coalition.get("leader") or "")
        if (_cl and _cl != leader and side_by_nation.get(_cl)
                and side_by_nation.get(_cl) != player_side
                and world.is_at_war(_cl, player)):
            leader = _cl
    declared_war = bool(
        player_declared_this_war(war, player)
    )
    if not (leagues_war or declared_war):
        return None
    from backend.game_logic.diplomacy import get_war_score_for
    war_score = int(get_war_score_for(world, leader, player))
    diplo_key = world._make_diplo_key(leader, player)
    reason = coalition_break_ranks_reason(world, leader, war_score=war_score,
                                         diplo_key=diplo_key)
    if reason is not None:
        return None
    exhaustion = int(world.war_exhaustion.get(leader, 0) or 0)
    # PC-R5 (ruling H): the clock reads the LIVE rate — +8 plus occupation,
    # subsidy and finance (`coalition.war_exhaustion_rate`) — not the +8
    # constant; a paymaster at +10 passes 80 sooner than the constant said.
    from backend.game_logic.coalition import war_exhaustion_rate
    rate = max(1, int(war_exhaustion_rate(world, leader)))
    # PC-R7 (ii) part 3 (PC-X52): the clock runs to the leader's OWN line — a
    # bonded leader tires at the bond's deeper line, never at the stock 80.
    lines = break_ranks_lines(world, leader)
    turns = max(1, -(-(int(lines["exhaustion"]) + 1 - exhaustion) // rate))
    return {"reason": "league_not_spent" if leagues_war else "war_not_spent",
            "leader": leader, "war_score": war_score,
            "exhaustion": exhaustion, "rate": int(rate), "turns_at_most": int(turns),
            "line": int(lines["exhaustion"]), "bond": str(lines["bond"])}


def league_offer_gate_display(world, gate: Dict) -> str:
    """The clock the disabled Request Terms button carries."""
    from backend.game_logic.formations import formed_display_name
    leader = formed_display_name(world, str(gate.get("leader") or ""))
    turns = int(gate.get("turns_at_most") or 1)
    # PC-R5: the rate said, so the clock can be checked ("+10 a turn").
    rate = int(gate.get("rate") or WAR_EXHAUSTION_PER_TURN_AT_WAR)
    line = int(gate.get("line") or BREAK_RANKS_EXHAUSTION)
    bound = (f" — {formed_display_name(world, str(gate['bond']))}'s bond holds her past "
             f"{BREAK_RANKS_EXHAUSTION}" if gate.get("bond") else "")
    if str(gate.get("reason") or "") == "war_not_spent":
        # PR-D1d: a war the player declared — the leader has not broken ranks.
        return (f"{leader} has not broken ranks on the war we declared, Sire — it "
                f"names no terms while it can still fight (exhaustion "
                f"{int(gate.get('exhaustion') or 0)} of {line}{bound}, "
                f"wearing at +{rate} a turn; at "
                f"most {turns} turn{'s' if turns != 1 else ''}, sooner if the war "
                f"turns against it).")
    return (f"{leader} leads a league that is not yet spent, Sire — it names no terms "
            f"while it can still fight (exhaustion {int(gate.get('exhaustion') or 0)} of "
            f"{line}{bound}, wearing at +{rate} a turn; at most {turns} "
            f"turn{'s' if turns != 1 else ''}, "
            f"sooner if the war turns against it).")


def _covered_members_envoy_pending(world, war: Dict, *, player: str) -> bool:
    """The rider: a covered member's own bilateral envoy for THIS war is on
    the desk (or queued) — the producer waits a turn, so the player is not
    handed a member's armistice and the league's table in one breath (the
    "another matter has arrived since" / "would be a downgrade" collision the
    ruling measured on 2 of 3 seeds)."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return False
    side_by_nation = war.get("side_by_nation") or {}
    player_side = side_by_nation.get(player)
    theirs = {n for n, s in side_by_nation.items() if s and s != player_side}
    if not theirs:
        return False
    queued = []
    head = dm.peek()
    if head:
        queued.append(head)
    try:
        queued.extend(dm.iter_queue())
    except Exception as exc:
        report(exc, "ai_diplomacy._covered_members_envoy_pending: queued.extend / dm.iter_queue")
    for dlg in queued:
        if not isinstance(dlg, dict) or dlg.get("type") != "incoming_proposal":
            continue
        source = str((dlg.get("context") or {}).get("source_nation") or dlg.get("target_nation") or "")
        if source in theirs:
            return True
    return False


def _hegemony_reading(world, nation: str):
    """AIDIP-6 (T0-A, November 6, 2026; GR-44): what P-Bandwagon and the vassal
    on-ramp read before they decide — the hegemon and its bloc share
    (`coalition`), the court's tier, whether it already stands in the hegemon's
    bloc, and whether a rival major's alliance locks it. Returns (hegemon,
    share, is_minor_or_secondary, already_in_hegemon_bloc, locked_in_rival_bloc);
    the statements are the ones the old one-guard block ran, in their order."""
    from backend.game_logic.coalition import _identify_max_bloc_share
    from backend.nation_config import _POWER_TIER_DEFAULT
    hegemon, share = _identify_max_bloc_share(world)
    # In v0.1, AI proposals flow to the player. Bandwagon only fires
    # when the PLAYER is the hegemon AND share >= 50% AND this
    # nation is a non-bloc minor/secondary AND not hostile AND not
    # already allied with a non-hegemon major.
    self_tier = world.get_power_tier(nation) or _POWER_TIER_DEFAULT
    is_minor_or_secondary = self_tier in ("minor", "secondary")
    bloc_members = world.get_bloc_members(hegemon) if hegemon else []
    already_in_hegemon_bloc = nation in bloc_members
    # Already in rival deep bloc? Any non-hegemon major we have
    # ALLIANCE/DEFENSIVE_ALLIANCE with counts as a "rival deep bloc".
    locked_in_rival_bloc = False
    if hegemon:
        for other in world.get_active_nations():
            if other == nation or other == hegemon:
                continue
            other_tier = world.get_power_tier(other) or _POWER_TIER_DEFAULT
            if other_tier != "major":
                continue
            if world.get_diplomatic_state(nation, other) in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
                locked_in_rival_bloc = True
                break
    return hegemon, share, is_minor_or_secondary, already_in_hegemon_bloc, locked_in_rival_bloc


def process_diplomatic_phase(nation: str, world) -> Optional[Dict]:
    """Evaluate whether an AI nation should make a diplomatic proposal to France.

    Runs ONCE per AI nation per turn, BEFORE the Morning Dispatch.
    Returns a proposal dict if one should be generated, None otherwise.

    Priority table (§9a):
        P1: war_score < -40 (losing badly) → armistice/peace
        P2: war_score between -10..+10 for 5+ turns → armistice
        P3: Threat > 60 AND not allied → [deferred]
        P4: Relation > +30 AND at peace → propose upgrade
        P5: Gold < 200 and declining → [deferred]
        P6: [deferred to Session 5 - vassal courting]
        P7: France at war with 2+ nations AND this nation at peace → favorable terms

    Anti-spam:
        - Per-nation cooldown: 3 turns after rejection
        - Per-type cooldown: 5 turns after same type rejected
        - If pending_diplomatic_dialogue is blocking, queue instead
        - Max 1 AI proposal delivered per turn
        - Queue max 3 items, lowest priority dropped, 3-turn expiry
    """
    player = getattr(world, 'player_nation', 'France')
    if nation == player:
        return None

    # R81: Skip eliminated nations (0 regions + 0 marshals)
    from backend.game_logic.diplomacy import _is_nation_eliminated
    if _is_nation_eliminated(world, nation):
        return None

    # ── Deduplication: skip if this nation already has a pending proposal ──
    if _has_pending_proposal_from(nation, world):
        return None

    # ── Get diplomatic context ──
    diplo_state = world.get_diplomatic_state(player, nation)
    is_at_war = diplo_state == "WAR"
    diplo_key = world._make_diplo_key(player, nation)
    relation = world.nation_relations.get(diplo_key, 0)
    war_score = _get_war_score_for_nation(nation, player, world) if is_at_war else 0

    # R115: Get personality modifiers for this nation's diplomat
    mods = _get_personality_modifiers(nation, world)
    gold_mult = mods["gold_demand_mult"]
    we = world.war_exhaustion.get(nation, 0)
    # AI-4b (pin 19b): P1 and the third-party arm sue through the SAME
    # seam — the formula lives in effective_peace_threshold, verbatim.
    effective_p1_threshold = effective_peace_threshold(nation, player, world)

    effective_stalemate_turns = max(2, 5 + mods["patience_bonus"] - we // 30)

    # Update stalemate counter
    if is_at_war:
        stalemate_turns = _update_stalemate_counter(
            nation, player, war_score, world)
    else:
        stalemate_turns = 0

    proposal = None

    # R5b: Block proposals for pairs still on armistice cooldown
    armistice_cooldowns = getattr(world, 'armistice_cooldowns', {})
    if armistice_cooldowns.get(diplo_key, 0) > 0:
        return None

    # ── GE-1 R1 "The Captor Names His Price" — FIRST of the rungs (a P1
    # armistice would PAUSE the clock, never free him) — the captivity exit's
    # reachability proof. "The Eagle in Chains" deposes an Emperor held ten
    # turns; R1 requires an exit legal even at an empty treasury, and none
    # of the existing roads was GUARANTEED to arrive inside the clock (P8
    # needs the pair score above 40, P1 is coalition-gated, the multilateral
    # producer needs three courts and a five-turn cooldown, and a refused
    # `request_terms` silences it for five turns). A court holding the
    # player's sovereign now OFFERS its terms on the captivity clock's own
    # cadence (clock turns 1, 4, 7 — three offers before the tenth), priced
    # to the purse by the one EC-W4 source (`_build_proposal_terms`'
    # harsh-peace arm), bypassing the P8 gate and the type cooldowns, and
    # never dropped by the acceptance filter (the P8 reducer, which every
    # harsh peace passes, forces an unwelcome one through — `_force_send`
    # in `_reduce_p8_demands`' fallback). Any peace with
    # the captor frees him (`set_diplomatic_state` releases mutual
    # prisoners); accepting at 0 gold is legal (the transfer clamps to what
    # the payer holds — measured). Armed worlds only (the clock exists
    # nowhere else); GR5 by construction — the only captive sovereign the
    # clock counts is the player's.
    if (proposal is None and is_at_war and _captor_offer_due(nation, player, world)):
        ptype = "harsh_peace"
        terms = _build_proposal_terms(nation, ptype, max(0, int(war_score)),
                                      world, gold_mult=gold_mult)
        proposal = _make_proposal(nation, ptype, 8, terms, world)
        proposal["captor_terms"] = True

    # ── GE-3: THE CONGRESS OF PARIS — a beaten great power sues (§2.4) ──
    # While the Congress sits, a great power at war with the summoner whose
    # pair war score has fallen to `sue_score` (−40), or whose capital the
    # summoner's bloc holds, SUES — its peace carries the recognition clause,
    # and ratifying ANY war-ending treaty with it latches the recognition
    # (`congress.note_ratification`). Sited above P1 so the coalition-loyalty
    # hold (a member keeps fighting at −45) cannot make §2.4's −40 false; a
    # PEACE (never an armistice — a truce ends no war); `_force_send` past
    # the acceptance filter (the captor-rung idiom). One offer per
    # `congress.SUE_CADENCE` turns. Dormant: `court_must_sue` is False at
    # once when no Congress sits.
    if proposal is None and is_at_war:
        from backend.game_logic import congress as _congress
        _one_envoy_blocked = False
        if _congress.court_must_sue(world, nation):
            # GE-3 review #21: FA-S17-15's one-envoy rule binds this rung
            # too — a settlement offer already on the desk for this war
            # carries the peace (its ratification latches through
            # `note_ratification` all the same).
            _war = _find_war_instance_for_pair(world, nation, world.player_nation)
            _war_id = str((_war or {}).get("war_id") or "")
            if _war_id:
                _pending = getattr(world, "pending_settlement_dialogues", None) or []
                _one_envoy_blocked = bool(
                    _settlement_offer_already_pending(_pending, war_id=_war_id)
                    or _settlement_offer_already_promoted(world, war_id=_war_id))
        if (not _one_envoy_blocked
                and _congress.court_must_sue(world, nation)
                and _congress.sue_due(world, nation)):
            terms = _build_proposal_terms(nation, "peace", int(war_score),
                                          world, gold_mult=gold_mult)
            terms.setdefault("clauses", []).append("congress_recognition")
            terms["congress_recognition"] = True
            proposal = _make_proposal(nation, "peace", 8, terms, world)
            proposal["_force_send"] = True
            proposal["congress_recognition"] = True
            _congress.note_sued(world, nation)

    # ── P1: Losing badly (war_score < effective threshold) ──
    # GE-1 review round: `proposal is None` — the one rung of the wartime
    # ladder that lacked it, so a LOSING captor's P1 armistice (which only
    # pauses the chains clock) or peace (dropped by the acceptance filter)
    # overwrote the captor's terms: the Emperor was deposed with no offer
    # ever sent. Every other rung already defers to an earlier proposal.
    if proposal is None and is_at_war and war_score < effective_p1_threshold:
        # A2: Coalition loyalty — members stay loyal unless desperate
        # (OCT27-D2: in the league against the player; an eclipse league's
        # member sues France on its own account).
        from backend.game_logic.coalition import is_coalition_member, league_target
        coalition_blocked = False
        if is_coalition_member(nation, world) and league_target(world) == player:
            # SR-1d: the four arms live in ONE helper (score / exhaustion /
            # long war / the NA-2 §5.4 Pressburg arm — a member whose design
            # is SATISFIED breaks ranks at -30 instead of -50), read by this
            # clause and by the league's settlement-offer gate alike.
            if coalition_break_ranks_reason(world, nation, war_score=war_score,
                                            diplo_key=diplo_key) is None:
                coalition_blocked = True

        # FA-S17-15 (slice 17, Phase 4): the same court sent a bilateral
        # Peace Treaty envoy AND a coalition settlement offer for the SAME
        # war in one turn (tyrant-accept/austerlitz T18: "ENVOYS WAITING 2 ·
        # Austria peace · Austria settlement offer"); answering the
        # settlement left the twin refusing with "We already have PEACE with
        # France. A PEACE treaty would be a downgrade." FA-D7 made the
        # PLAYER's peace verb read the desk before drafting; this is the
        # AI's side of the same rule, through the same predicates.
        if not coalition_blocked:
            _war = _find_war_instance_for_pair(world, nation, world.player_nation)
            _war_id = str((_war or {}).get("war_id") or "")
            if _war_id:
                _pending = getattr(world, "pending_settlement_dialogues", None) or []
                if (_settlement_offer_already_pending(_pending, war_id=_war_id)
                        or _settlement_offer_already_promoted(world, war_id=_war_id)):
                    coalition_blocked = True

        if not coalition_blocked:
            # Decide: peace below the split (−70); between the threshold and
            # the split a TRUCE only while the court's HOPE is alive (PC-R2,
            # ruling D: another league member unspent, a subsidy flowing,
            # the victor's exhaustion past its own — `truce_hope_alive`, the
            # same function the truce's expiry reads), otherwise the peace
            # letter. The split itself does not move (§46 D).
            if war_score < P1_PEACE_SPLIT:
                ptype = "peace"
            else:
                from backend.game_logic.diplomacy import truce_hope_alive
                hope = truce_hope_alive(world, nation, player)
                ptype = "armistice_losing" if hope.get("alive") else "peace"

            if not _is_on_cooldown(nation, ptype, world, war_score):
                terms = _build_proposal_terms(nation, ptype, war_score, world, gold_mult=gold_mult)
                proposal = _make_proposal(nation, ptype, 1, terms, world)
                if ptype == "peace":
                    honest_peace_never_silent(proposal)

    # ── P2: Stalemate (war_score -10..+10 for N+ turns, R149: fire when not clearly winning) ──
    # AUD-b: gate the stalemate exit on ACTUAL combat. A pair that has recorded
    # >=1 war-score battle uses the normal patience window; a pair that has never
    # fought must wait the much longer no-contact escape so a coalition can't sue
    # for peace by turn ~5-7 without a shot fired. `battle_records[diplo_key]` is
    # non-empty iff a >=1000-casualty battle (the war-score contact threshold)
    # was WON on the pair, and the ledger's `drawn` holds the winnerless ones
    # (S14E-D20) — so uninvolved coalition members correctly hold.
    if proposal is None and is_at_war and war_score <= 10:
        # S14E-D20 / S14E-X210: a DRAWN battle is contact too - the court's
        # officers came home from it (`battle_records` is winner-only, the
        # pair's ledger holds the stalemate). ONE seam, read at call time so
        # the series arm can hold it down to the records alone.
        from backend.game_logic import diplomacy as _dip
        has_fought = _dip.pair_has_fought(world, diplo_key)
        p2_threshold = (
            effective_stalemate_turns
            if has_fought or strangled_without_contact(world, nation)   # OC-3, BRIT-1
            else max(effective_stalemate_turns, P2_NO_CONTACT_ESCAPE_TURNS)
        )
        # PC-F20 (S13e part 3): P1's gates ride P2 too — a league member with
        # no reason of its own to break ranks does not truce out of a
        # stalemate alone (`p2_league_gate`; the league treats when spent),
        # and the one-envoy rule holds while a settlement letter for this
        # war is on the desk.
        p2_blocked = p2_league_gate(world, nation, war_score=war_score, diplo_key=diplo_key)
        if not p2_blocked:
            p2_blocked = _one_envoy_for_this_war(world, nation, player)
        if stalemate_turns >= p2_threshold and not p2_blocked:
            ptype = "armistice_stalemate"
            if not _is_on_cooldown(nation, "armistice", world, war_score):
                terms = _build_proposal_terms(nation, ptype, war_score, world, gold_mult=gold_mult)
                proposal = _make_proposal(nation, "armistice", 2, terms, world)

    # ── P-VolteFace (AI-5b(ii), §3.6-4): the beaten-then-courted great
    # power proposes the reversal ITSELF — St. Petersburg's envoy, beaten
    # at Austerlitz and courted since, proposes partnership and asks what
    # France would say to a Russian design on Finland. Sited ABOVE
    # P-Intent and P3 for the same reason P-Intent outranks P3: at the
    # standing boot threat (85) a shelter-ask-first ordering would
    # silence the phase's rarest beat forever. The offer is a plain
    # `alliance` proposal (the existing accept path mints it and the
    # ratify relation gate can never refuse it — eligibility requires
    # the same floor), so beat 5 fires at the ratify chokepoint. ──
    if proposal is None and not is_at_war:
        from backend.game_logic.emergent_designs import (
            _next_design_after_contain,
            volte_face_receptive,
        )
        cooldowns = _get_cooldowns(world)
        # Review fixes: (a) DECK-gated — a deckless court (the whole
        # legacy fixture world, pin 18/N1) keeps its pre-Stage-E rung
        # behaviour byte-identically; the volte-face is a deck-world
        # mechanic whose payoff IS the deck advance. (b) A court ALREADY
        # at full alliance never re-proposes — the same-state ratify
        # would refuse an offer the AI itself forced.
        if ((getattr(world, "agendas", {}) or {}).get(nation)
                and world.get_diplomatic_state(nation, player) != "ALLIANCE"
                and cooldowns.get(f"{nation}|volte_face", 0) <= 0
                and volte_face_receptive(world, nation, player)
                and not _is_on_cooldown(
                    nation, "alliance", world, war_score,
                    skip_nation_cooldown=True)):
            terms = _build_proposal_terms(nation, "alliance", 0, world,
                                          gold_mult=gold_mult)
            proposal = _make_proposal(nation, "alliance", 8, terms, world)
            if proposal is not None:
                # The reversal is the point; the stock acceptance model
                # cannot price an astonishment. Refusal stays a real
                # choice — force only the SEND.
                proposal["_force_send"] = True
                proposal["decision_reason"] = "volte_face"
                next_design = _next_design_after_contain(world, nation)
                next_title = str((next_design or {}).get("title") or "")
                from backend.display_names import humanize_entity_name
                nation_display = humanize_entity_name(nation)
                assessment = (
                    f"Sire — {nation_display} was beaten, and we courted "
                    f"her rather than broke her. This is the return on "
                    f"that generosity: the reversal of a great power in "
                    f"one signing.")
                if next_title:
                    assessment += (
                        f" Her court asks what France would say to "
                        f"{next_title} — aimed away from us.")
                proposal["talleyrand_assessment"] = assessment
                cooldowns[f"{nation}|volte_face"] = int(
                    VOLTE_FACE_OFFER_COOLDOWN_TURNS)
                _set_cooldowns(world, cooldowns)

    # ── P-Intent (AI-2, §4.2): the peacetime pursuit rung — BEFORE P3,
    # because §4.2's core claim is that a court with a live design fires
    # on WHAT IT IS TRYING TO ACHIEVE, not on the France-threat scalar
    # (at the 1805 boot threat stands at 85, so a P3-first ordering
    # would shelter-ask every design ask into silence). Courts with no
    # design-driven ask fall through to P3 byte-identically (pin 18).
    if proposal is None and not is_at_war:
        proposal = _generate_intent_ask(nation, world, diplo_state,
                                        relation, gold_mult)

    # ── P3: Threat > 60 AND not allied → seek shelter (R106, DLF-9) ──
    # W6-10 anti-monotony: the hegemony-pressure ask varies by relation
    # band {ladder upgrade / non_aggression / open_borders / friendly_gift}
    # instead of always leading with open_borders; per-type cooldowns skip
    # a recently rejected or lapsed ask, so consecutive approaches differ.
    if proposal is None and not is_at_war:
        threat = menace_for(world, nation)   # OCT27-D3: the court's own hegemon
        if threat > 60:
            if diplo_state not in ("DEFENSIVE_ALLIANCE", "ALLIANCE"):
                for ask_type in _hegemony_ask_candidates(
                        nation, diplo_state, relation, world):
                    if _is_on_cooldown(nation, ask_type, world, war_score):
                        continue
                    terms = _build_proposal_terms(nation, ask_type, 0, world, gold_mult=gold_mult)
                    proposal = _make_proposal(nation, ask_type, 3, terms, world)
                    break

    # ── P4: Relation > +30 AND at peace → propose upgrade ──
    if proposal is None and not is_at_war and relation > 30:
        upgrade_type = _determine_upgrade_type(nation, world)
        if upgrade_type and not _is_on_cooldown(nation, upgrade_type, world, war_score):
            terms = _build_proposal_terms(nation, upgrade_type, 0, world, gold_mult=gold_mult)
            proposal = _make_proposal(nation, upgrade_type, 4, terms, world)

    # ── P5: Gold < 200 and declining [DEFERRED] ──
    # (P-Intent, formerly staged in this slot, moved ABOVE P3 — §4.2's
    # design-outranks-threat-shelter ordering.)

    # ── P6: Vassal courting [DEFERRED to Session 5] ──

    # ── P7: Opportunism — France at war with 2+ AND this nation at peace ──
    # Only fires if current state is below NON_AGGRESSION (the proposed type)
    if proposal is None and not is_at_war:
        wars_against_france = _count_nations_at_war_with_france(world)
        # The letter is a non-aggression pact: a court the table would
        # refuse (relations under the floor) never claims the turn's slot
        # with it (the October 27, 2026 sweep: at the 1805 boot's three
        # wars every hostile court drafted an "opportunistic" the send
        # filter dropped, and the NA-5 ultimatum and the bandwagon rungs
        # below - all guarded by `proposal is None` - never ran for it).
        if (wars_against_france >= 2 and diplo_state in ("PEACE", "OPEN_BORDERS")
                and slot_claim_allowed(world, nation, "non_aggression", player)):
            ptype = "opportunistic"
            if not _is_on_cooldown(nation, ptype, world, war_score):
                terms = _build_proposal_terms(nation, ptype, 0, world, gold_mult=gold_mult)
                proposal = _make_proposal(nation, ptype, 7, terms, world)

    # ── NA-5 §8 (R162): The Ultimatum — between P7 and P8 ──
    # A court whose active ACQUIRE design targets player-held soil, at peace,
    # hostile (relation < 0), outside the player's bloc, with an army >=1.25x
    # the player's, demands the design target instead of declaring a war it
    # cannot yet have (no unilateral AI declare-war path in NA-5 — the
    # coalition system remains the war-maker; rejection feeds it via the
    # coalition.py pressure marker).
    if proposal is None and not is_at_war and relation < 0:
        proposal = _generate_agenda_ultimatum(nation, world)

    # ── P8-Aim (T3-4, §13.2 R5): THE AIM'S TERMS — a court holding the
    # object of its war offers peace on exactly that, P8's own gates (the
    # one-envoy rule, the bond's letter — PC-F20 / PC-X65 below — and the
    # cooldown) at R5's 25. Above P8: the aim's terms first; refused, the
    # dictated ladder past 40. ──
    from backend.game_logic.bond import holds_her_letter
    from backend.game_logic.war_council import AIM_SUE_SCORE
    if (proposal is None and is_at_war and a_held_aim_offers_terms()
            and war_score >= AIM_SUE_SCORE
            and not _one_envoy_for_this_war(world, nation, player)
            and not holds_her_letter(world, nation, player)
            and not _is_on_cooldown(nation, AIM_PEACE_TYPE, world, war_score)):
        proposal = _aim_peace_letter(nation, player, war_score, world, gold_mult)

    # ── P8: Aggressive Dominance — AI winning badly (war_score > 40) ──
    # R116: When AI is dominating, demand harsh peace terms
    # PC-F20: the one-envoy rule rides P8 too (a settlement letter on the
    # desk for this war carries the peace). P1's COALITION gate does NOT —
    # a winning member's dictated letter is the league's own instrument
    # (ruling I; the ulm pin: Britain leads the league and dictates), not a
    # desertion; the judgement is recorded on the row.
    # PC-X65 (S14 part 3): a member the league's bond binds writes no separate
    # dictated letter of her own — the league's letter is her road
    # (`bond.holds_her_letter`; her paymaster's own letter is untouched).
    from backend.game_logic.bond import holds_her_letter
    if (proposal is None and is_at_war and war_score > 40
            and not _one_envoy_for_this_war(world, nation, player)
            and not holds_her_letter(world, nation, player)):
        ptype = "harsh_peace"
        if not _is_on_cooldown(nation, ptype, world, war_score):
            terms = _build_proposal_terms(nation, ptype, war_score, world, gold_mult=gold_mult)
            proposal = _make_proposal(nation, ptype, 8, terms, world)

    # ── P-Bandwagon: non-bloc minor / exposed secondary seeks shelter ──
    # B-Hegemony §7.3 + RELIABILITY_IMPLEMENTATION_PLAN AI escape-valve.
    # Triggers when (a) current hegemon's bloc share >= 50% (the
    # proper-noun reveal threshold, aligned with the player's first visible
    # name-of-the-thing moment — bandwagoning before the player can see
    # "the French System" by name would read as AI cheating), (b) the
    # proposer is not already locked into a rival deep bloc, (c) relations
    # are not hostile. This is the canonical escape valve that keeps
    # hegemony from reading as a hard ban on growth.
    # AIDIP-6 (T0-A, November 6, 2026; GR-44): the reading and the decision are
    # two guards with honest labels — the one try that closed both (180 lines)
    # was labelled "import backend.game_logic.coalition", so a failure anywhere
    # in the four rungs below was reported as an import, once.
    _hegemony = None
    if proposal is None and not is_at_war:
        try:
            _hegemony = _hegemony_reading(world, nation)
        except Exception as exc:
            report(exc, "ai_diplomacy.process_diplomatic_phase: the hegemony reading")
    if proposal is None and not is_at_war and _hegemony is not None:
        try:
            from backend.game_logic.coalition import _hegemony_signal_band
            (hegemon, share, is_minor_or_secondary,
             already_in_hegemon_bloc, locked_in_rival_bloc) = _hegemony
            if (
                hegemon == player
                and _hegemony_signal_band(share) >= 2
                and is_minor_or_secondary
                and not already_in_hegemon_bloc
                and relation >= 0  # not hostile
                and not locked_in_rival_bloc
            ):
                # Proposer bandwagons: offer alliance / defensive alliance to hegemon
                ptype = _determine_upgrade_type(nation, world)
                if ptype and not _is_on_cooldown(nation, ptype, world, war_score):
                    terms = _build_proposal_terms(nation, ptype, 0, world, gold_mult=gold_mult)
                    proposal = _make_proposal(nation, ptype, 9, terms, world)
            elif (
                # AI-5 (§4.5): THE VASSALAGE ON-RAMP. `already_in_hegemon
                # _bloc` above means allied — the upgrade ladder is
                # exhausted, and a minor whose OWN ladder reads
                # `bandwagon` takes the last step and offers its crown.
                # The Confederation of the Rhine, chosen not imposed.
                # Arrives as a refusable OFFER (the auction rule);
                # honest-availability: never offered when the power cap
                # or the release cooldown would refuse the acceptance.
                # The >=2 band floor mirrors the AI-hegemon arm exactly
                # (GR5, review fix): no crown moves below the reveal
                # threshold on either side of the board.
                hegemon == player
                and _hegemony_signal_band(share) >= 2
                and already_in_hegemon_bloc
                and world.get_diplomatic_state(nation, player) == "ALLIANCE"
                and is_minor_or_secondary
                and nation not in (getattr(world, "vassals", {}) or {})
                and relation >= VASSAL_ONRAMP_RELATION
            ):
                from backend.game_logic.intent import get_nation_intent
                cooldowns = _get_cooldowns(world)
                release_cooldowns = getattr(
                    world, "vassal_release_cooldowns", {}) or {}
                if (get_nation_intent(nation, world).price == "bandwagon"
                        and int(release_cooldowns.get(nation, 0) or 0) <= 0
                        and cooldowns.get(
                            f"{nation}|offer_vassalage", 0) <= 0):
                    from backend.game_logic.diplomacy import (
                        check_vassalage_power_cap,
                    )
                    if check_vassalage_power_cap(
                            world, player, nation)["allowed"]:
                        terms = {
                            "type": "offer_vassalage",
                            "proposer_nation": nation,
                            "target_nation": player,
                            "demands": [],
                            "sweeteners": [],
                        }
                        proposal = _make_proposal(
                            nation, "offer_vassalage", 9, terms, world)
                        if proposal is not None:
                            proposal["_force_send"] = True
                            proposal["decision_reason"] = "bandwagon_submission"
                            cooldowns[f"{nation}|offer_vassalage"] = int(
                                OFFER_VASSALAGE_COOLDOWN_TURNS)
                            _set_cooldowns(world, cooldowns)
            elif (
                # AI-2 (§3.1): the rung widened to ANY hegemon and driven
                # from INTENT — a court whose own ladder reads `bandwagon`
                # serves the strong for payment. The recipient-addressed
                # envelope rides the converged AI-2a transport (it never
                # touches the player's mailbox). Player-hegemon behaviour
                # above is byte-identical; this arm is boot-dormant on
                # 1805 (France leads at 0.396, below the 50% band).
                hegemon is not None
                and hegemon != player
                and hegemon != nation
                and _hegemony_signal_band(share) >= 2
                and not already_in_hegemon_bloc
                and not locked_in_rival_bloc
                and not world.is_at_war(nation, hegemon)
            ):
                from backend.game_logic.intent import get_nation_intent
                if get_nation_intent(nation, world).price == "bandwagon":
                    state_h = world.get_diplomatic_state(nation, hegemon)
                    from backend.game_logic.diplomacy import _UPGRADE_ORDER
                    ptype = None
                    if state_h in _UPGRADE_ORDER:
                        if (_UPGRADE_ORDER.index(state_h)
                                < _UPGRADE_ORDER.index("DEFENSIVE_ALLIANCE")):
                            ptype = "defensive_alliance"
                        elif state_h == "DEFENSIVE_ALLIANCE":
                            ptype = "alliance"
                    if ptype and not _is_on_cooldown(
                            nation, ptype, world, war_score,
                            recipient=hegemon):
                        terms = _build_proposal_terms(
                            nation, ptype, 0, world, gold_mult=gold_mult,
                            recipient=hegemon)
                        proposal = _make_proposal(nation, ptype, 9, terms,
                                                  world, recipient=hegemon)
            elif (
                # AI-5 (§4.5): the on-ramp's AI-AI mirror — a minor
                # ALREADY ALLIED to an AI hegemon (so the arm above,
                # which serves the un-allied, never sees it) whose own
                # ladder reads `bandwagon` submits directly (the
                # auction's AI-win idiom: ratified in place, announced
                # by the vassal machinery's own always-visible
                # dispatch). Same floors as the player-facing arm.
                hegemon is not None
                and hegemon != player
                and hegemon != nation
                and _hegemony_signal_band(share) >= 2
                and already_in_hegemon_bloc
                and world.get_diplomatic_state(nation, hegemon) == "ALLIANCE"
                and is_minor_or_secondary
                and nation not in (getattr(world, "vassals", {}) or {})
                and not world.is_at_war(nation, hegemon)
            ):
                from backend.game_logic.intent import get_nation_intent
                relation_h = int(world.nation_relations.get(
                    world._make_diplo_key(nation, hegemon), 0) or 0)
                cooldowns = _get_cooldowns(world)
                release_cooldowns = getattr(
                    world, "vassal_release_cooldowns", {}) or {}
                if (get_nation_intent(nation, world).price == "bandwagon"
                        and relation_h >= VASSAL_ONRAMP_RELATION
                        and int(release_cooldowns.get(nation, 0) or 0) <= 0
                        and cooldowns.get(
                            f"{nation}|offer_vassalage", 0) <= 0):
                    # The same WPS-B pre-check the player-facing arm
                    # runs: a cap-blocked submission is skipped WITHOUT
                    # burning the cooldown (armies shift; the crown may
                    # be acceptable next season).
                    from backend.game_logic.diplomacy import (
                        check_vassalage_power_cap,
                    )
                    if check_vassalage_power_cap(
                            world, hegemon, nation)["allowed"]:
                        from backend.game_logic.vassal import (
                            create_vassal_treaty,
                        )
                        outcome = create_vassal_treaty(
                            world, hegemon, nation, generosity_bonus=2)
                        # Review fix: the cooldown is the price of a
                        # SEALED submission, never of a refusal — a
                        # create blocked by a gate the pre-checks cannot
                        # see retries next season at trivial cost.
                        if outcome.get("success"):
                            cooldowns[f"{nation}|offer_vassalage"] = int(
                                OFFER_VASSALAGE_COOLDOWN_TURNS)
                            _set_cooldowns(world, cooldowns)
                            # OCT27-D12(c): the on-ramp assimilates.
                            from backend.game_logic.vassal import (
                                assimilate_vassal_marshals, onramp_assimilates,
                            )
                            if onramp_assimilates():
                                assimilate_vassal_marshals(world, nation)
        except Exception as exc:
            report(exc, "ai_diplomacy.process_diplomatic_phase: P-Bandwagon and the vassal on-ramp")
            from backend.utils.debug import debug_print
            debug_print(
                f"[HEGEMONY] bandwagon evaluation failed for {nation} on "
                f"turn {int(getattr(world, 'current_turn', 1) or 1)}: {exc}"
            )
            # Defensive: bandwagon path never blocks existing P-rules.
            pass

    if proposal is None:
        return None

    # A1: Iterative demand reduction for P8 harsh peace proposals — the
    # tier-0 letter only. PC-R3: a DICTATED letter (tier 1+: the capital
    # held, the score past the step, or a refused letter behind it) is a
    # statement of terms the payer may refuse (the captor's idiom) — never
    # reduced to the purse, never dropped by the send filter.
    if proposal.get("proposal_type") == "harsh_peace":
        if int((proposal.get("terms") or {}).get("dictated_tier", 0) or 0) >= 1:
            proposal["_force_send"] = True
        else:
            proposal = _reduce_p8_demands(proposal, nation, war_score, world)

    # ── Verify proposal is reasonable via calculate_acceptance ──
    acceptance = calculate_acceptance(proposal["terms"], world)
    score = acceptance["score"]

    # AI won't propose something that would be auto-rejected (score < 20)
    # A1: _force_send bypasses this filter for fallback proposals
    if (score < _send_floor(proposal, world, nation)
            and not proposal.get("_force_send")):
        return None

    # Fix 11 / R126: Record metadata AFTER acceptance check passes
    # (previously in _make_proposal, which recorded even for rejected proposals)
    metadata = getattr(world, 'ai_proposal_metadata', {})
    metadata[nation] = {
        "war_score_at_proposal": int(get_war_score_for(world, nation, player)) if is_at_war else 0,
        "turn": int(world.current_turn),
    }
    world.ai_proposal_metadata = metadata
    # PC-R3: the dictated letter goes on the instance's offer history (the
    # ratchet reads its refusal).
    if proposal.get("proposal_type") == "harsh_peace":
        _dt = proposal.get("terms") or {}
        record_dictated_offer(
            world, nation, player, channel="bilateral",
            tier=int(_dt.get("dictated_tier", 0) or 0),
            summary=dictated_letter_words(world, list(_dt.get("demands") or [])),
            ask_gold=sum(int(d.get("value", 0) or 0) for d in (_dt.get("demands") or [])
                         if d.get("type") == "gold_lump"))

    # The repeat-ask governor's other half: Talleyrand says how often the
    # court has asked this already (the refusal record, `prior_refusals_of`)
    # - a player who reads the same envoy's letter a third time is told it
    # is the third. Player-addressed, peacetime envelopes only.
    if (proposal.get("recipient") in (None, player) and not is_at_war
            and isinstance(proposal.get("talleyrand_assessment"), str)):
        _prior = prior_refusals_of(world, nation, player,
                                   str(proposal.get("proposal_type") or ""))
        if _prior:
            proposal["talleyrand_assessment"] = (
                proposal["talleyrand_assessment"]
                + repeated_ask_aside(world, nation, _prior))
            proposal["repeated_ask_count"] = int(_prior)

    # Session 2 follow-up: All proposals delivered immediately through
    # dialogue_manager.push() — no separate queue needed. The dialogue
    # manager handles queuing internally when another dialogue is active.
    return proposal


AI_SEND_FLOOR = 20                    # "never sent to be refused"
AI_SEND_FLOOR_CALIBRATION_WEIGHT = 0.3  # the bilateral war credit it was set at
_HONEST_LETTER_TYPES = frozenset({
    "peace", "armistice", "armistice_losing", "armistice_stalemate"})


def _send_floor(proposal: Dict, world, nation: str) -> float:
    """DDB-X11 (Pre-Deploy S13b part 2): the AI's send filter, re-read at the
    shipped weight. The floor (20) was set when the bilateral credited war
    dominance at x0.3; DW-2 (DDB-X5) raised that credit to the table's x0.65,
    so the WINNER now reads a beaten court's letter steeper by
    (w - 0.3) x |war score| — and a beaten court's honest truce or peace
    (one that asks the winner for nothing) fell under the filter on the board
    where it had always been sent. For that letter the floor falls by exactly
    the extra steepness; the player still reads the letter at its honest
    x0.65 score. A letter that demands anything clears the plain floor."""
    terms = proposal.get("terms") or {}
    ptype = str(proposal.get("proposal_type") or terms.get("type") or "")
    player = getattr(world, "player_nation", "France")
    if (ptype not in _HONEST_LETTER_TYPES
            or str(terms.get("target_nation") or player) != player
            or terms.get("demands")):
        return float(AI_SEND_FLOOR)
    from backend.game_logic.diplomacy import bilateral_war_score_weight
    losing_by = max(0, -int(get_war_score_for(world, nation, player) or 0))
    extra = max(0.0, bilateral_war_score_weight() - AI_SEND_FLOOR_CALIBRATION_WEIGHT)
    # Rounded as the score is, so a letter at the old floor stays sent.
    return float(AI_SEND_FLOOR - int(round(extra * losing_by)))


def _make_proposal(
    nation: str,
    proposal_type: str,
    priority: int,
    terms: Dict,
    world,
    recipient: str = None,
) -> Dict:
    """Construct the standard proposal dict.

    AI-2a (§4.2 seam 1): the envelope carries an explicit `recipient`
    (default: the player — byte-identical to the historical shape). The
    Talleyrand assessment and game bucket are FRANCE'S reading of the
    proposer and only exist on player-addressed envelopes; a court-to-
    court proposal carries None there (Talleyrand does not annotate other
    people's mail).
    """
    player = getattr(world, 'player_nation', 'France')
    recipient = recipient or player

    if recipient == player:
        # Get game bucket from France's perspective (Talleyrand's assessment)
        game_bucket = get_game_bucket(nation, world)
        assessment = _get_talleyrand_assessment(proposal_type, game_bucket)
        if (str(proposal_type) == "armistice" and game_bucket == "stalemate"
                and strangled_without_contact(world, nation)):
            assessment = TALLEYRAND_ASSESSMENTS[("armistice", "strangled")]   # OC-3
        decision_reason = determine_ai_offer_decision_reason(
            nation, proposal_type, world)
    else:
        assessment = None
        # The player-relative reason ladder does not apply court-to-court;
        # AI-2 refines this when intent drives the rungs. ask_advances is
        # nation-generic, so the one honest label survives.
        from backend.game_logic.agendas import ask_advances_agenda
        decision_reason = ("agenda_pursuit"
                           if ask_advances_agenda(nation, proposal_type,
                                                  world)
                           else "unknown_baseline")

    # Fix 11: Metadata moved to generate_ai_proposal after acceptance check
    # (was here before, but recorded even for rejected proposals)
    return {
        "source": nation,
        "recipient": recipient,
        "proposal_type": proposal_type,
        "priority": int(priority),
        "terms": terms,
        "talleyrand_assessment": assessment,
        "decision_reason": decision_reason,
        "turn_generated": int(world.current_turn),
    }


# ═══════════════════════════════════════════════════════════════
# DELIVERY: deliver_ai_proposal
# ═══════════════════════════════════════════════════════════════

def _build_ai_ultimatum_dialogue(proposal: Dict, world) -> Dict:
    """NA-5 §8: the incoming-ultimatum dialogue — same mailbox transport as
    incoming_proposal but its OWN dtype (the popup renders the ultimatum
    register: struck header, no bargaining), and Yield/Defy only — an
    ultimatum is not a negotiation, so there is no counter-offer arm."""
    nation = proposal["source"]
    terms = proposal["terms"]
    decision_reason = proposal.get("decision_reason", "")

    diplomats = getattr(world, 'diplomats', {})
    diplomat = diplomats.get(nation)
    diplomat_name = diplomat.name if diplomat else _ambassador_of(nation)

    proposal_summary = _format_proposal_summary(terms)
    assessment = (
        "Talleyrand: \"They believe their army makes the argument, Sire. "
        "Yield, and the design is theirs without a shot; defy them, and "
        "their court will press the next coalition the harder.\""
    )
    popup_payload = build_pending_envoy_popup_from_terms(
        world,
        nation=nation,
        terms=terms,
        assessment=assessment,
        decision_reason=decision_reason,
    )
    popup_payload["is_ultimatum"] = True

    # R7: the court's printed form, formation-aware ("the United
    # Netherlands", never the tag "Holland" - the October 27, 2026 sweep).
    from backend.display_names import with_definite_article as _the
    from backend.game_logic.formations import formed_display_name as _fdn
    shown = _the(_fdn(world, nation))
    return {
        "type": "incoming_ultimatum",
        "target_nation": nation,
        "talleyrand_text": (
            f"Sire, {diplomat_name} delivers an ULTIMATUM from {shown}:"
            f"\n\n  {proposal_summary}"
            f"\n\n{assessment}"
        ),
        "options": [
            {
                "label": "Yield",
                "description": f"Concede {shown}'s demands in full.",
                "action": "accept_ai_ultimatum",
            },
            {
                "label": "Defy",
                "description": f"Refuse the demands. {shown}'s court will not forget.",
                "action": "reject_ai_ultimatum",
            },
        ],
        "context": {
            "proposal": terms,
            "source_nation": nation,
            "acceptance_score": 0,
            "decision_reason": decision_reason,
            # Stable P-rule label (the documented cooldown-key rule).
            "proposal_type": "ultimatum",
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
        "popup_payload": popup_payload,
    }


def _stamp_client_grant(option: Dict, enabled: bool, reason: str) -> Dict:
    """DD-1 Slice B: a client petition's Grant stamped through the ONE
    `stamp_option` from `petition_grant_availability`'s (enabled, reason) —
    `enabled` + `reason`, `available` + `disabled_reason_display`; the
    closed marker never written (`closes=False`)."""
    from backend.game_logic.treaty import Verdict, stamp_option
    return stamp_option(option, Verdict(bool(enabled), clause="" if enabled else "stands",
                                        message=str(reason or ""), closes=False))


def _build_client_petition_dialogue(proposal: Dict, world) -> Dict:
    """IQ-7 "The Client's Petition": a loyal satellite's ask, on the
    incoming-proposal transport (dtype `incoming_proposal`, so every mailbox,
    popup, lapse and driver seam already carries it) with its own register.

    Exactly two options, Grant / Refuse — a petition is answered, never
    bargained (the counter handler refuses free). The labels are multi-word
    and neither is a prefix of any verb phrase: a bare "Grant" would be
    label-matched by a typed `grant Ney a rente` (the FA-N37 / UX23-B
    lesson). Every price the options describe comes from
    `vassal.petition_terms`, the single source the executor applies from,
    so shown = applied; every nation name is a display name (R7).
    """
    from backend.game_logic.formations import formed_display_name
    from backend.game_logic.mailbox_payloads import (
        client_petition_assessment, client_petition_clauses,
    )
    from backend.game_logic.vassal import CLIENT_PETITION_TYPE

    from backend.display_names import with_definite_article

    nation = proposal["source"]
    terms = proposal["terms"]
    petition = terms.get("petition") if isinstance(terms.get("petition"), dict) else {}
    decision_reason = proposal.get("decision_reason", "")
    # IQ-7 review [23]/[31] (R10): the court reads with its article where
    # English wants one — "from the Kingdom of Italy", "The Kingdom of
    # Italy petitions…"; "Switzerland" takes none.
    court = with_definite_article(formed_display_name(world, nation))
    court_cap = with_definite_article(formed_display_name(world, nation),
                                      capitalize=True)

    diplomats = getattr(world, 'diplomats', {})
    diplomat = diplomats.get(nation)
    diplomat_name = diplomat.name if diplomat else f"the envoy of {court}"

    popup_payload = build_pending_envoy_popup_from_terms(
        world,
        nation=nation,
        terms=terms,
        assessment="",          # the payload arm supplies Talleyrand's line
        decision_reason=decision_reason,
    )
    lines = client_petition_clauses(terms)
    body = "\n".join(f"  {line}" for line in lines)
    assessment = client_petition_assessment(terms)
    subject = str(petition.get("subject") or "")
    if subject == "province":
        ask = f"{court_cap} petitions the Emperor for a province."
    elif subject == "relief":
        ask = f"{court_cap} petitions the Emperor for relief from its tribute."
    else:
        ask = f"{court_cap} petitions the Emperor."

    # IQ-7 review R2: the Grant option carries honest availability from
    # the ONE availability function, derived at delivery — and re-derived
    # at every later read (`mailbox_payloads.refresh_client_petition_
    # dialogue`), never trusted as baked: the petition is issued right
    # after `_process_dp_regen`, so a flag stamped here always reads
    # available (the IGR-2 pattern) until a read re-derives it.
    grant_enabled = bool(popup_payload.get("grant_enabled", True))
    grant_reason = str(popup_payload.get("grant_reason") or "")

    return {
        "type": "incoming_proposal",
        "target_nation": nation,
        "talleyrand_text": (
            f"Sire, {diplomat_name} brings a petition from {court}. {ask}"
            f"\n\n{body}"
            f"\n\n{assessment}"
        ),
        "options": [
            # DD-1 Slice B: the Grant carries every availability key the
            # readers use (`stamp_option`), from the same verdict the grant
            # applies; never closed by marker — a standing Grant must stay
            # pressable so the handler's own `stands` road runs (IQ7-RV2).
            _stamp_client_grant({
                "label": "Grant the petition",
                "description": (str(petition.get("grant_line") or "")
                                or f"Grant what {court} asks."),
                "action": "accept_ai_proposal",
            }, grant_enabled, grant_reason),
            {
                "label": "Refuse the petition",
                "description": (str(petition.get("refuse_line") or "")
                                or f"Refuse {court}. It will remember."),
                "action": "reject_ai_proposal",
                "enabled": True,
                "reason": "",
            },
        ],
        "context": {
            "proposal": terms,
            "source_nation": nation,
            "acceptance_score": 0,
            "decision_reason": decision_reason,
            # Stable P-rule label — what `vassal.is_client_petition` reads.
            "proposal_type": CLIENT_PETITION_TYPE,
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
        "popup_payload": popup_payload,
    }


def build_ai_proposal_dialogue(proposal: Dict, world) -> Dict:
    """Build a mailbox-aware incoming proposal dialogue without side effects."""
    # NA-5 §8: ultimatums ride the same transport under their own dtype.
    if proposal.get("proposal_type") == "ultimatum":
        return _build_ai_ultimatum_dialogue(proposal, world)
    # IQ-7: a client's petition rides the incoming-proposal dtype with its
    # own register (two options, no counter, no acceptance formula).
    from backend.game_logic.vassal import CLIENT_PETITION_TYPE
    if proposal.get("proposal_type") == CLIENT_PETITION_TYPE:
        return _build_client_petition_dialogue(proposal, world)
    # DDB-2: an ally's call to arms — Join / Refuse, its price on the letter.
    from backend.game_logic.call_to_arms import CALL_TO_ARMS_TYPE, build_call_dialogue
    if proposal.get("proposal_type") == CALL_TO_ARMS_TYPE:
        return build_call_dialogue(proposal, world)
    # OCT27-D9: an ally's province letter — Return / Keep.
    if proposal.get("proposal_type") == PROVINCE_RETURN_TYPE:
        return _build_province_return_dialogue(proposal, world)
    nation = proposal["source"]
    terms = proposal["terms"]
    assessment = proposal.get("talleyrand_assessment", "")
    decision_reason = proposal.get("decision_reason", "")

    diplomats = getattr(world, 'diplomats', {})
    diplomat = diplomats.get(nation)
    diplomat_name = diplomat.name if diplomat else _ambassador_of(nation)

    proposal_summary = _format_proposal_summary(terms)
    acceptance = calculate_acceptance(terms, world)
    popup_payload = build_pending_envoy_popup_from_terms(
        world,
        nation=nation,
        terms=terms,
        assessment=assessment,
        acceptance=acceptance,
        decision_reason=decision_reason,
        # PC-F76: the envelope's stable label — a harsh peace is labelled as one
        label_type=str(proposal.get("proposal_type") or ""),
    )

    # W6-10 (E-CA-6): the diplomat's own spoken line rides both surfaces —
    # the popup carries it as `diplomat_line` (built in the payload
    # builder), the typed terminal weaves it into the arrival text.
    # DDB-2 (DDB-D8): an alliance offer states the call to arms among its
    # terms and the offering court's live design.
    if str(terms.get("type") or "") == "alliance":
        from backend.game_logic.call_to_arms import alliance_binding_lines
        popup_payload["clauses"] = (list(popup_payload.get("clauses") or [])
                                    + alliance_binding_lines(world, nation))
    diplomat_line = popup_payload.get("diplomat_line", "")
    spoken = f"\n\n  {diplomat_line}" if diplomat_line else ""

    # GE-1 review round: the one envoy that stops the chains clock names
    # the prisoner — it had arrived as a generic "Peace Treaty" among the
    # routine mail, and `captor_terms` was written and read by nothing.
    release = ""
    if proposal.get("captor_terms"):
        from backend.game_logic.formations import formed_display_name
        _captor = formed_display_name(world, nation)
        release = (f"\n\n  These are the terms of the Emperor's release: "
                   f"any peace with {_captor} returns him to France.")
        popup_payload = dict(popup_payload)
        popup_payload["clauses"] = list(popup_payload.get("clauses") or []) + [
            f"His Majesty is returned to France — any peace with {_captor} "
            f"frees the Emperor"]
        popup_payload["captor_terms"] = True

    # PC-X69 (S14 part 4): a peace letter from a court the league's bond
    # binds is her separate peace — the Congress's forced suit among them;
    # the letter says what she breaks to send it.
    bond_note = ""
    if str(terms.get("type") or "") == "peace":
        from backend.game_logic.bond import letter_line as _bond_letter_line
        _broken = _bond_letter_line(world, nation, getattr(world, "player_nation", "France"))
        if _broken:
            bond_note = f"\n\n  {_broken}."
            popup_payload = dict(popup_payload)
            popup_payload["clauses"] = list(popup_payload.get("clauses") or []) + [_broken]

    # R7: the court's printed form, formation-aware (the sweep).
    from backend.display_names import with_definite_article as _the
    from backend.game_logic.formations import formed_display_name as _fdn
    shown = _the(_fdn(world, nation))
    dialogue = {
        "type": "incoming_proposal",
        "target_nation": nation,
        "talleyrand_text": (
            f"Sire, {diplomat_name} has arrived with a proposal from {shown}:"
            f"{spoken}"
            f"\n\n  {proposal_summary}"
            f"{release}"
            f"{bond_note}"
            f"\n\n{assessment}"
        ),
        "options": [
            {
                "label": "Accept",
                "description": f"Accept {shown}'s proposal as offered.",
                "action": "accept_ai_proposal",
            },
            {
                "label": "Reject",
                "description": f"Decline {shown}'s proposal outright.",
                "action": "reject_ai_proposal",
            },
            {
                "label": "Let Talleyrand haggle (1 DP)",
                "description": "He sends a counter of his own choosing; if he finds none, nothing is spent and the offer stands",
                "action": "counter_ai_proposal",
            },
        ],
        "context": {
            "proposal": terms,
            "source_nation": nation,
            "acceptance_score": int(acceptance["score"]),
            "decision_reason": decision_reason,
            # Stable P-rule label ("harsh_peace", "armistice", "peace", ...). The
            # rejection cooldown MUST key on this, not terms["type"] — the latter is
            # rewritten by _build_proposal_terms (harsh_peace -> "peace"), so keying
            # on it set a cooldown the P8/P2 checks never read, letting an urgent
            # re-proposal bypass anti-spam.
            "proposal_type": proposal.get("proposal_type", ""),
            "captor_terms": bool(proposal.get("captor_terms")),
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
        "popup_payload": popup_payload,
    }
    # DD-1 Slice B: the Accept is stamped from the ONE verdict at build
    # (and re-stamped at every read seam) — the letter never shows a button
    # the ratifier would refuse.
    from backend.game_logic.treaty import refresh_letter_verdict
    refresh_letter_verdict(world, dialogue)
    return dialogue


# SF-V1 (Score Finish Step 1, September 29, 2026): an AI court never offers
# a treaty its own ratification would refuse. Measured on five of the
# retest's driver arms: Sweden offered France a defensive alliance from the
# allegiance auction at relations below the floor, the driver accepted it
# every time, and `_ratify_treaty` refused it 14 times — "Relations with
# France are insufficient for DEFENSIVE_ALLIANCE" — because IGR-X3 kept the
# floors on the rows above peace and the producer never read them. ONE
# predicate (`treaty_offer_refusal`) reads the ratifier's two guards — the
# no-downgrade rule and `check_relation_requirement` — and the transport
# withholds an offer they would refuse; the auction offers the best pact the
# relation permits instead.

_TREATY_TYPE_TO_STATE = {
    "alliance": "ALLIANCE",
    "defensive_alliance": "DEFENSIVE_ALLIANCE",
    "non_aggression": "NON_AGGRESSION",
    "open_borders": "OPEN_BORDERS",
}
_TREATY_LADDER = ("alliance", "defensive_alliance", "non_aggression", "open_borders")


def treaty_offer_refusal(world, nation: str, proposal_type: str,
                         recipient: Optional[str] = None) -> str:
    """Why `_ratify_treaty` would refuse `nation`'s `proposal_type` treaty
    with `recipient` (the player by default) — '' when it would sign. Reads
    the ratifier's OWN guards: the no-downgrade rule (`_UPGRADE_ORDER`) and
    the relation floor (`check_relation_requirement`,
    `STATE_RELATION_REQUIREMENTS`). Only the four state treaties are
    governed; a peace, a truce, a gift, a petition or an ultimatum is not."""
    state = _TREATY_TYPE_TO_STATE.get(str(proposal_type or ""))
    if not state:
        return ""
    from backend.game_logic.diplomacy import STATE_RELATION_REQUIREMENTS
    recipient = recipient or getattr(world, "player_nation", "France")
    # DD-1 Slice B: the ONE verdict (`treaty.can_sign`) — the ratifier's
    # whole guard sequence, not a hand copy of its first two. The ladder
    # and floor clauses keep their legacy debug strings (the log reads
    # them); every other clause speaks the verdict's own words.
    from backend.game_logic.treaty import can_sign
    verdict = can_sign(world, {
        "type": str(proposal_type), "proposer_nation": nation,
        "target_nation": recipient, "sweeteners": [], "demands": [], "clauses": [],
    })
    if verdict.ok:
        return ""
    current = str(world.get_diplomatic_state(nation, recipient) or "PEACE")
    if verdict.clause == "no_downgrade":
        return f"already at {current} — {state} would be no upgrade"
    if verdict.clause == "relation_floor":
        relation = int(world.nation_relations.get(
            world._make_diplo_key(nation, recipient), 0) or 0)
        need = STATE_RELATION_REQUIREMENTS.get(state)
        return f"relations {relation} are below the {need} a {state} needs"
    return verdict.message or verdict.clause or "the table refuses it"


def best_ratifiable_treaty(world, nation: str, wanted: str,
                           recipient: Optional[str] = None) -> Optional[str]:
    """The highest treaty at or below `wanted` the table would sign today,
    walking the ladder down (alliance → defensive alliance → non-aggression
    → open borders); None when none is. A type outside the ladder is
    returned as it is (the floor does not govern it)."""
    if wanted not in _TREATY_LADDER:
        return wanted
    for ptype in _TREATY_LADDER[_TREATY_LADDER.index(wanted):]:
        if not treaty_offer_refusal(world, nation, ptype, recipient):
            return ptype
    return None



def an_envoy_names_his_letter() -> bool:
    """GRD-5 (the user's ruling "name the letter"; built November 17, 2026,
    session BA-6): a letter with no rail line of its own names its kind
    ("Envoy from Prussia: Defensive Alliance"). Down (False): "An envoy from
    Prussia has arrived with a proposal.", as before."""
    return True


def _the_letters_name(proposal) -> str:
    """The letter's kind in the player's words (`PROPOSAL_TYPE_DISPLAY`), the
    terms' own type where the proposal's is a P-rule label; "" when unknown."""
    from backend.display_names import PROPOSAL_TYPE_DISPLAY
    ptype = str((proposal or {}).get("proposal_type") or "")
    terms_type = str(((proposal or {}).get("terms") or {}).get("type") or "")
    return str(PROPOSAL_TYPE_DISPLAY.get(ptype) or PROPOSAL_TYPE_DISPLAY.get(terms_type) or "")


def _a_free_letter_waits(dialogue, world) -> bool:
    """Row FUN, FUN-4: this letter waits in the Envoys list (`envoys.waits`)."""
    try:
        from backend.game_logic import envoys as _envoys
        return bool(_envoys.waits(dialogue, world))
    except Exception as exc:
        report(exc, "ai_diplomacy._a_free_letter_waits: envoys.waits")
        return False


def deliver_ai_proposal(proposal: Dict, world) -> Dict:
    """Take a proposal dict and set up world.pending_diplomatic_dialogue.

    Creates an incoming_proposal dialogue with Accept/Reject/Counter options.
    Sets blocking=True so no other proposals overwrite it.

    AI-2a (§4.2 seam 2): the transport is recipient-aware. A proposal whose
    `recipient` is another AI court never touches the player's mailbox,
    notifications or popups — it routes to the court-to-court resolution
    (`_resolve_ai_ai_proposal`: accept both sides → ratify; else the
    refusal record + its public event). The player-addressed path below is
    byte-identical to the pre-AI-2a transport.

    Returns the dialogue dict (also stored on world), or the resolution
    event dict (possibly empty) for a court-to-court envelope.
    """
    nation = proposal["source"]
    player = getattr(world, 'player_nation', 'France')
    recipient = proposal.get("recipient") or player
    if recipient != player:
        return _resolve_ai_ai_proposal(proposal, world) or {}

    # SF-V1: the letter the table would refuse is never sent. The
    # ratifier reads the TERMS' type (an opportunistic ask ratifies as a
    # non-aggression pact; a design purchase as its upgrade).
    _terms = proposal.get("terms") or {}
    _ptype = str(_terms.get("type") or proposal.get("proposal_type") or "")
    _why = treaty_offer_refusal(world, nation, _ptype, player)
    if _why:
        from backend.utils.debug import debug_print
        debug_print(f"[DIPLOMACY] {nation}'s {_ptype} offer withheld — {_why}")
        return None

    dialogue = build_ai_proposal_dialogue(proposal, world)

    # V2-89 → R12C: push() auto-queues if another dialogue is active
    world.dialogue_manager.push(dialogue)

    # PL-27: Log arrival event for campaign log visibility
    world.log_event({
        "type": "proposal_arrived",
        "source": nation,
        "proposal_type": proposal.get("proposal_type", ""),
        # v2.4.3 emits `hegemony_pressure` / `unknown_baseline`; legacy saves
        # may still carry `rival_pressure` until the next turn flush rewrites them.
        "decision_reason": proposal.get("decision_reason", ""),
        "turn": int(world.current_turn),
    })

    # Dispatch event (Session 8D)
    # IQ-7 review [14] (R10): the template arm reads `proposal_type`, so a
    # petition's dispatch line says "petition", not "proposal" — same event
    # type, same priority row, no new census entry.
    from backend.game_logic.dispatch import queue_dispatch_event
    queue_dispatch_event(world, "diplomatic_ai_proposal",
                        {"nation": nation,
                         "proposal_type": str(proposal.get("proposal_type") or "")},
                        "always")

    # Notification: AI proposal arrived (Session 8C)
    from backend.notifications import (
        create_notification, NotificationPriority, DIPLOMATIC_PROPOSAL,
    )
    # §11.8 stage 3 — compose on the CURRENT name. The client cannot repair a
    # single-token formable tag here: humanize_nation_keys_in_text skips any
    # key failing _is_prose_safe_nation_key, which names "Holland" outright.
    from backend.game_logic.formations import formed_display_name
    sender = formed_display_name(world, nation)
    from backend.game_logic.vassal import CLIENT_PETITION_TYPE
    if proposal.get("proposal_type") == "ultimatum":
        # NA-5 §8: an ultimatum announces itself as one.
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            f"Ultimatum from {sender}",
            f"An envoy from {sender} has arrived with an ultimatum. "
            f"Yield, or defy them.",
            int(world.current_turn),
        ))
    elif proposal.get("proposal_type") == CLIENT_PETITION_TYPE:
        # IQ-7: a client's petition announces itself as one — it is an ask
        # from a court that answers to Paris, not an envoy bearing terms.
        #
        # IQ-7 review R8(a): the rail is the ONE surface every player sees
        # on arrival (on the shipped board the petition queues behind the
        # settlement offer and never mounts on its own), so it states the
        # rule and the price the lapse applies — from the petition's own
        # terms (the SAME figures `refuse_petition` charges), gated on the
        # lever so the lever-down copy stays honest ("costs nothing").
        _petition = (proposal.get("terms") or {}).get("petition")
        _petition = _petition if isinstance(_petition, dict) else {}
        # IQ-7 review pass 3 (R3-8): the rail / mailbox TITLE is a sentence
        # fragment, so the court takes its article as the body always has —
        # "Petition from the Kingdom of Italy". (The mailbox HEADING form,
        # "Kingdom of Italy — Client's Petition", is a label and stays bare.)
        # GE-3 review #37: title and body from ONE builder, which the
        # Congress re-states when it doubles (or lifts) the stakes.
        from backend.game_logic.vassal import client_petition_notice
        _title, _body = client_petition_notice(sender, _petition)
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            _title,
            _body,
            int(world.current_turn),
        ))
    elif proposal.get("proposal_type") == "call_to_arms":
        # DDB-2: the call announces itself, its price and its deadline.
        from backend.game_logic.call_to_arms import letter_lines
        _call_enemy = str((proposal.get("terms") or {}).get("enemy") or "")
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            f"Call to Arms from {sender}",
            letter_lines(world, proposal.get("terms") or {})[0],
            int(world.current_turn),
            # S14C-X14: the key the dismissal spares while the call stands.
            details={"call_ally": nation, "call_enemy": _call_enemy, "counterpart": _call_enemy},
        ))
    elif proposal.get("proposal_type") == PROVINCE_RETURN_TYPE:
        # OCT27-D9 (S14i): the court's request names its province and the
        # refusal's price on the rail, as the letter does.
        from backend.display_names import with_definite_article
        _region = _province_return_region(proposal.get("terms") or {})
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            f"Request from {with_definite_article(sender)}",
            f"{with_definite_article(sender, capitalize=True)} asks for {_region} back — a home "
            f"province of its crown that we hold. Return it, or keep it (relations fall "
            f"{abs(int(PROVINCE_RETURN_REFUSAL_RELATION))}).",
            int(world.current_turn),
        ))
    elif proposal.get("proposal_type") == AIM_PEACE_TYPE:
        # T3-4: the aim's terms name their provinces on the rail (the PC-F65
        # idiom — never "has arrived with a proposal").
        from backend.game_logic.war_council import held_aim_clause
        _aim = list(proposal.get("aim_regions") or [])
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            f"{sender} offers peace on her war's object",
            f"An envoy from {sender} has arrived: she holds "
            f"{held_aim_clause(_aim)}, the object of her war, and offers peace "
            f"if {'it is' if len(_aim) == 1 else 'they are'} ceded.",
            int(world.current_turn),
        ))
    elif proposal.get("proposal_type") == "harsh_peace":
        # PC-R3 / PC-F65: a dictated letter announces its tier and its
        # substance on the rail (it read "has arrived with a proposal").
        _dt = proposal.get("terms") or {}
        _words = dictated_letter_words(world, list(_dt.get("demands") or []))
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            f"{sender} dictates terms ({_dt.get('dictated_label') or 'Reichenbach'})",
            f"An envoy from {sender} has arrived with dictated terms "
            f"({_dt.get('dictated_label') or 'Reichenbach'}): {_words}.",
            int(world.current_turn),
        ))
    elif _a_free_letter_waits(dialogue, world):
        # Row FUN, Session FUN-4 ("envoys folded into one list"): a FREE
        # letter (open borders, a pact, a gift, an alliance — `envoys.waits`)
        # writes no rail row; the Envoys count, the desk's Envoys line and the
        # envoy's mark at his court's capital say it is there.
        pass
    else:
        # GRD-5 (the user's ruling "name the letter"; built November 17, 2026,
        # session BA-6): every other letter names what it proposes on the
        # rail - eight identical "has arrived with a proposal" rows a run
        # told the player nothing (`an_envoy_names_his_letter`).
        _kind = _the_letters_name(proposal) if an_envoy_names_his_letter() else ""
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            f"Envoy from {sender}" + (f": {_kind}" if _kind else ""),
            (f"An envoy from {sender} has arrived with a letter: {_kind}." if _kind
             else f"An envoy from {sender} has arrived with a proposal."),
            int(world.current_turn),
        ))

    # Keep the current active popup available for Godot. Queued mailbox items
    # carry their own popup payload on the dialogue itself.
    #
    # IGR-F: the write is now conditional on this dialogue actually BEING the
    # active one. The unconditional write was last-write-wins, so on a turn
    # carrying two or more proposals the client rendered the LAST arrival
    # while `push` had made the FIRST one current — and the client's
    # id-bound answer then hit the W6-0 stale guard. Reproduced: three
    # letters delivered, the response carried PapalStates (dialogue_id 3),
    # the active dialogue was Bavaria (dialogue_id 1), and Accept came back
    # "another matter has arrived since". The multi-court surface this slice
    # exists to fix was already unanswerable.
    #
    # And a routine small-court letter never claims the blocking-modal slot
    # at all — the letter-book owns it.
    if world.dialogue_manager.peek() is dialogue:
        from backend.game_logic import envoys as _envoys
        from backend.game_logic.envoy_digest import is_routine_small_court

        # Row FUN, FUN-4: nor does any court's FREE letter (open borders, a
        # pact, a gift, an alliance) — it waits in the Envoys list.
        if is_routine_small_court(dialogue, world) or _envoys.waits(dialogue, world):
            world.incoming_proposal_popup = None
        else:
            world.incoming_proposal_popup = copy.deepcopy(
                dialogue["popup_payload"])

    return dialogue


def _format_proposal_summary(terms: Dict) -> str:
    """Create a human-readable summary of proposal terms."""
    from backend.display_names import format_proposal_summary

    return format_proposal_summary(terms)


# ═══════════════════════════════════════════════════════════════
# DEQUEUE: try_deliver_queued_proposal
# ═══════════════════════════════════════════════════════════════

def try_deliver_queued_proposal(world) -> Optional[Dict]:
    """DEPRECATED: diplomatic_queue eliminated. All proposals go through
    dialogue_manager.push() at generation time. Retained as no-op stub
    for callers that haven't been updated yet."""
    return None


# ═══════════════════════════════════════════════════════════════
# M3 COUNTER-OFFER ALGORITHM (§9b)
# ═══════════════════════════════════════════════════════════════

def generate_counter_offer(
    proposal: Dict, world, *, counter_author: str = "", dry_run: bool = False,
    payer_gold: Optional[int] = None,
) -> Optional[Dict]:
    """Generate a deterministic counter-offer to a proposal.

    Algorithm (§9b):
        Step 1: Calculate per-clause acceptance impact using SWEETENER/DEMAND values.
        Step 2: Identify the single clause with the largest NEGATIVE impact on
                 AI acceptance (i.e., the thing the AI hates most about France's
                 modification).
        Step 3: Remove that clause.
        Step 4: Recalculate. If still 30-49, add cheapest desired clause from
                 per-nation desire table.
        Step 5: If score >= 50: present as counter. If < 30: REJECT.

    G4F-13: the counter is authored by the court that RECEIVED the proposal.
    The M3 path (player counters an AI proposal) keeps proposer_nation as the
    author; for a PLAYER-SENT proposal the author is target_nation — its desire
    table, its diplomat, its DP. Sweeteners are always paid by the PROPOSING
    side, so affordability checks run against the proposer's treasury in both
    directions. For player-sent proposals the bar is the plain sign threshold
    (50) — personality already shapes the score itself, and the counter is the
    AI naming the price at which it WOULD sign.

    Args:
        proposal: The proposal terms dict being countered.
        world: WorldState
        counter_author: Explicit countering nation; derived when empty.
        dry_run: Constructibility check only — no DP charge or world mutation.

    Returns:
        Modified terms dict if counter succeeds, or None if no counter can
        be constructed (the caller degrades to a rejection).
    """
    import copy
    terms = copy.deepcopy(proposal)
    source_nation = terms.get("proposer_nation", "")
    player_nation = getattr(world, 'player_nation', 'France')
    player_sent = bool(source_nation) and source_nation == player_nation
    author = counter_author or (
        terms.get("target_nation", "") if player_sent else source_nation
    )

    # R138: Counter-offers cost 1 DP for AI nations (the AUTHOR pays).
    # DDB-4 (S13b): the dry run reads the same purse — a court that cannot
    # pay for its counter has none to offer (nothing is charged in a dry run).
    if author and author != player_nation:
        nation_dp = getattr(world, 'nation_dp', {})
        current_dp = nation_dp.get(author, 0)
        if dry_run and author not in (nation_dp or {}):
            # VP1-X12 (Pre-Deploy S14b part 1): a court whose purse is not
            # written yet (a world built outside `from_scenario`, which seeds
            # every purse since VP1-X13) read as penniless — turn 1's preview
            # said "REJECT likely — no workable counter" for Bavaria's
            # vassalage, which the advance then countered at 50 ACCEPT. The
            # dry run projects the DP the court will hold when the proposal
            # resolves (the regen, its seat). Display only.
            from backend.game_logic.diplomacy import regen_dp_for, sovereign_seat_bonus
            current_dp = int(regen_dp_for(world, author)) + int(sovereign_seat_bonus(world, author))
        if current_dp < 1:
            return None  # AI can't afford counter-offer — reject instead
        if not dry_run:
            nation_dp[author] = current_dp - 1
            world.nation_dp = nation_dp

    # G4F-13: never author a counter the ratify gate would veto. A counter at
    # relations below the STATE_RELATION_REQUIREMENTS threshold would "bind"
    # at >= 50 on the formula and then fail _ratify_treaty — the player
    # accepts and nothing happens. Unratifiable type → no counter (the
    # resolution degrades to an honest rejection instead).
    #
    # IGR-X3: kept, and deliberately NOT narrowed. Its peace arm is now inert
    # (PEACE has no requirement), but the guard is generic and still earns its
    # place for the friendship ladder — a `non_aggression` counter at -40 is
    # exactly the case it was written for. Deleting it because one of its arms
    # went quiet would re-open the swallowed-acceptance class this same slice
    # is closing at the other end.
    _counter_target = terms.get("target_nation", "")
    if _counter_target:
        from backend.game_logic.diplomacy import (
            check_relation_requirement,
        )
        _state_for_type = {
            "peace": "PEACE", "armistice": "ARMISTICE",
            "armistice_losing": "ARMISTICE", "armistice_winning": "ARMISTICE",
            "alliance": "ALLIANCE", "defensive_alliance": "DEFENSIVE_ALLIANCE",
            "open_borders": "OPEN_BORDERS", "non_aggression": "NON_AGGRESSION",
        }
        _target_state = _state_for_type.get(str(terms.get("type", "")))
        if _target_state:
            # T0-D (GR-38): the player in hand, never the literal "France".
            _pair_key = world._make_diplo_key(
                terms.get("proposer_nation", "") or player_nation, _counter_target
            )
            _relation = getattr(world, 'nation_relations', {}).get(_pair_key, 0)
            _current = world.diplomatic_states.get(_pair_key, "PEACE")
            if not check_relation_requirement(_current, _target_state, _relation):
                return None

    # R125: personality thresholds (the AUTHOR's diplomat) govern the M3
    # path. Player-sent proposals use the formula's own bands (G4F-13).
    if player_sent:
        accept_threshold = 50
        floor_threshold = 30
    else:
        diplomats = getattr(world, 'diplomats', {})
        diplomat = diplomats.get(author)
        diplomat_personality = getattr(diplomat, 'personality', 'loyalist') if diplomat else 'loyalist'
        thresholds = PERSONALITY_COUNTER_THRESHOLDS.get(diplomat_personality, PERSONALITY_COUNTER_THRESHOLDS["loyalist"])
        accept_threshold = thresholds["accept"]
        floor_threshold = thresholds["floor"]

    # ── Step 1: Calculate per-clause impact ──
    # We test removing each sweetener/demand/clause individually to see
    # what impact it has on the acceptance score
    baseline = calculate_acceptance(terms, world)
    baseline_score = baseline["score"]

    # If already acceptable, no need to counter
    if baseline_score >= accept_threshold:
        return terms

    # Track impact of each removable element
    clause_impacts = []

    # Test removing each sweetener (these help France, removing hurts France)
    for i, s in enumerate(terms.get("sweeteners", [])):
        test_terms = copy.deepcopy(terms)
        test_terms["sweeteners"].pop(i)
        test_result = calculate_acceptance(test_terms, world)
        impact = test_result["score"] - baseline_score
        clause_impacts.append({
            "category": "sweetener",
            "index": i,
            "item": s,
            "impact": impact,
            "description": f"sweetener:{s.get('type', '')}={s.get('value', 0)}",
        })

    # Test removing each demand (these hurt France, removing helps France)
    for i, d in enumerate(terms.get("demands", [])):
        if d.get("type") == "create_client":
            # NA-6c / IGR-D: never counter by deleting the client state.
            # A carve is by construction the most expensive single line in
            # any package (measured +35 removal impact against +12 for a
            # 300g demand), so "strike whichever clause the AI hates most"
            # amputated it EVERY time — and the counter's summary never
            # said so. The player would accept a peace they believed
            # erected the Duchy of Warsaw and get a gold treaty: exactly
            # the silent-drop defect this slice exists to kill, one layer
            # below the carry-over. A court that will not stomach
            # dismemberment must REFUSE, not quietly re-draft it away.
            continue
        if d.get("type") == "continental_system_join":
            # The Tilsit clause (Score Finish Step 7 slice 4): the same rule.
            # It is the clause the peace was asked FOR; a court that will not
            # keep the System refuses, and the player sees the refusal
            # instead of a gold treaty they did not ask for.
            continue
        test_terms = copy.deepcopy(terms)
        test_terms["demands"].pop(i)
        test_result = calculate_acceptance(test_terms, world)
        impact = test_result["score"] - baseline_score
        clause_impacts.append({
            "category": "demand",
            "index": i,
            "item": d,
            "impact": impact,
            "description": f"demand:{d.get('type', '')}={d.get('value', 0)}",
        })

    # Test removing each special clause
    for i, c in enumerate(terms.get("clauses", [])):
        test_terms = copy.deepcopy(terms)
        test_terms["clauses"].pop(i)
        test_result = calculate_acceptance(test_terms, world)
        impact = test_result["score"] - baseline_score
        clause_impacts.append({
            "category": "clause",
            "index": i,
            "item": c,
            "impact": impact,
            "description": f"clause:{c}",
        })

    def _bridge(candidate: Dict) -> Optional[Dict]:
        """Desire-table walk, then the universal gold bridge (G4F-13).

        Player-sent counters restrict the desire walk to gold types: the
        table's territory/clause entries describe things the AI cedes from
        its OWN holdings (M3 semantics) and would ratify as nonsense when
        France is the payer.
        """
        # S14D-X39 (October 23, 2026): the purse the bridge walks is the
        # caller's — the envoy passes the purse STAMPED AT SEND
        # (`payer_gold_at_send`), so the preview's dry run and the resolution
        # read the same gold whatever the enemy phase's bill or the player's
        # spending did between them (probed: 300 g at send said "COUNTER
        # expected", 2 g after the Butcher's Bill answered REJECT).
        improved = _try_add_desired_clauses(
            candidate, author, world,
            accept_threshold=accept_threshold, payer_nation=source_nation,
            gold_only=player_sent, payer_gold=payer_gold,
        )
        if improved is not None:
            return improved
        return _gold_bridge_counter(
            candidate, world,
            accept_threshold=accept_threshold, payer_nation=source_nation,
            payer_gold=payer_gold,
        )

    # ── Step 2: Find clause with largest NEGATIVE impact on acceptance ──
    # (The clause that, when present, hurts acceptance the most =
    #  removing it would INCREASE acceptance the most =
    #  highest positive impact value)
    if not clause_impacts:
        # Nothing to remove — try adding desired clauses directly
        return _bridge(terms)

    # Sort by impact descending (removing the one with highest positive impact
    # improves the score the most — that's the one the AI hates most)
    clause_impacts.sort(key=lambda x: x["impact"], reverse=True)
    worst_clause = clause_impacts[0]

    # Only remove if it actually improves the score
    if worst_clause["impact"] <= 0:
        # No single removal helps — try adding desired clauses
        return _bridge(terms)

    # ── Step 3: Remove that clause ──
    category = worst_clause["category"]
    idx = worst_clause["index"]
    if category == "sweetener":
        terms["sweeteners"].pop(idx)
    elif category == "demand":
        terms["demands"].pop(idx)
    elif category == "clause":
        terms["clauses"].pop(idx)

    # ── Step 4: Recalculate ──
    new_result = calculate_acceptance(terms, world)
    new_score = new_result["score"]

    if new_score >= accept_threshold:
        return terms

    if floor_threshold <= new_score < accept_threshold:
        # Try adding cheapest desired clause from nation's desire table
        improved = _bridge(terms)
        if improved is not None:
            return improved

    # ── Step 5: If below floor, REJECT ──
    if new_score < floor_threshold:
        return None

    # Between floor and accept but couldn't bridge the gap: the M3 path
    # still returns the trimmed package as a counter (legacy behavior).
    # A player-sent counter is the AI naming the price it WOULD sign at,
    # so an under-bar package degrades to an honest rejection instead.
    if player_sent:
        return None
    return terms


def committed_gold_lump(terms) -> int:
    """The gold_lump a draft already carries - the sum a bridge or a desire
    walk must leave in the payer's purse before it raises the line."""
    return sum(int(s.get("value", 0) or 0)
               for s in ((terms or {}).get("sweeteners") or [])
               if isinstance(s, dict) and s.get("type") == "gold_lump")


def _gold_line_shape(term) -> Optional[tuple]:
    """S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the identity two
    gold sweeteners must share to be ONE line - the type and the turns a
    stream runs (a sweetener is always what the proposer pays the target, so
    the pair is the same by construction). None for a term that is not a
    plain gold line (any other key, a non-numeric value): it is its own."""
    if not isinstance(term, dict):
        return None
    ttype = str(term.get("type") or "").strip().lower()
    if ttype not in ("gold_lump", "gold_per_turn"):
        return None
    if set(term) - {"type", "value", "turns"}:
        return None
    try:
        int(term.get("value"))
        turns = int(term.get("turns") or 0)
    except (TypeError, ValueError):
        return None
    return (ttype, turns)


def merged_gold_sweeteners(sweeteners) -> list:
    """S14G-23: a sweetener list with every same-shape gold line folded into
    the first of its shape (`gold_lump`s into one sum; `gold_per_turn`s that
    run the same turns into one stream) - the order of the rest kept, the
    input untouched. PURE: the counter's reader (`display_names
    .counter_offer_clause_lines`) and the builders' seam share it, and the
    acceptance scorer (linear in gold) and the ratifier (one gold_lump clause
    per line, paid in turn from one purse) read the sum exactly as they read
    the lines."""
    merged: list = []
    at: dict = {}
    for term in sweeteners or []:
        shape = _gold_line_shape(term)
        if shape is None:
            merged.append(term)
        elif shape in at:
            line = merged[at[shape]]
            line["value"] = int(line["value"]) + int(term["value"])
        else:
            at[shape] = len(merged)
            merged.append(dict(term))
    return merged


def add_counter_gold_sweetener(terms: Dict, sweetener: Dict) -> Dict:
    """S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): add the court's
    gold sweetener to a counter - THE SEAM (Golden Rule 5; the series arm
    holds it down). A counter used to APPEND a second gold line beside the
    draft's own ("You pay 142; You pay 100"); now the line of the same shape
    (a lump into the lump, a stream into the stream of the same turns) is
    RAISED, so one line carries the sum, and a sweetener of no shape the draft
    holds is appended as before. Mutates and returns `terms`.

    "Down" restores the pre-S14G-23 body byte for byte:
        terms.setdefault("sweeteners", []).append(sweetener)"""
    sweeteners = terms.setdefault("sweeteners", [])
    shape = _gold_line_shape(sweetener)
    if shape is not None:
        for line in sweeteners:
            if _gold_line_shape(line) == shape:
                line["value"] = int(line["value"]) + int(sweetener["value"])
                return terms
    sweeteners.append(sweetener)
    return terms


def _payer_gold(world, payer_nation: str) -> int:
    """Treasury of the side that pays counter sweeteners (proposer side).

    `world.gold` is a property over nation_gold[player_nation], so the
    nation_gold lookup is payer-correct for player and AI alike.
    """
    try:
        return int(getattr(world, 'nation_gold', {}).get(payer_nation, 0))
    except Exception as exc:
        report(exc, "ai_diplomacy._payer_gold: int / getattr")
        return 0


def _gold_bridge_counter(
    terms: Dict, world, *, accept_threshold: int, payer_nation: str,
    payer_gold: Optional[int] = None,
) -> Optional[Dict]:
    """G4F-13 universal fallback: bridge the acceptance gap with gold.

    Courts without a NATION_DESIRES entry (and desire walks that fall
    short) still get a constructible counter: the smallest 100-gold step
    the payer can afford that lifts the package to the accept bar. Walks
    the live formula, so no pricing-rate assumption is baked in.
    """
    import copy

    if not payer_nation:
        return None
    # S14D-X39: the purse stamped at send where the caller has one.
    treasury = int(payer_gold) if payer_gold is not None else _payer_gold(world, payer_nation)
    # S14G-23 merges the bridge into the draft's own gold line, so the
    # purse is measured against the LINE's total, not the increment (the
    # October 27, 2026 sweep: a 2,000-gold purse behind a 1,800 draft
    # quoted a 3,300 lump the ratify clip then paid at 2,000).
    committed = committed_gold_lump(terms)
    if treasury - committed < 100:
        return None
    max_amount = min(treasury - committed, 3000)
    amount = 100
    while amount <= max_amount:
        test_terms = copy.deepcopy(terms)
        # S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the bridge
        # RAISES the draft's own gold line through the one seam rather than
        # appending a second ("You pay 142; You pay 100").
        add_counter_gold_sweetener(
            test_terms, {"type": "gold_lump", "value": int(amount)}
        )
        result = calculate_acceptance(test_terms, world)
        if result["score"] >= accept_threshold:
            return test_terms
        amount += 100
    return None


def _try_add_desired_clauses(
    terms: Dict, source_nation: str, world, accept_threshold: int = 50,
    payer_nation: str = "", gold_only: bool = False,
    payer_gold: Optional[int] = None,
) -> Optional[Dict]:
    """Try adding the cheapest desired clause from the nation's desire table.

    The countering nation picks from ITS desire table; the sweetener is paid
    by the proposing side (`payer_nation`, defaulting to source_nation for
    the M3 direction where author and payer coincide). See NATION_DESIRES
    design note above.

    R125: accept_threshold is personality-driven (hawk=60, dove=40, default=50).

    Returns modified terms if score reaches >= accept_threshold, otherwise None.
    """
    import copy

    payer = payer_nation or source_nation
    desires = NATION_DESIRES.get(source_nation, [])
    if not desires:
        return None

    # Try each desire in order (cheapest/most preferred first)
    for desire in desires:
        test_terms = copy.deepcopy(terms)
        dtype = desire.get("type", "")

        # G4F-13: player-sent counters only walk gold desires — the
        # territory/clause entries carry M3 (author-cedes) semantics.
        if gold_only and dtype not in ("gold_lump", "gold_per_turn"):
            continue

        # Add as a sweetener from the AI nation to France.
        # July 2026 AI audit: "territory" REMOVED from the offerable set —
        # it carried only a numeric value (no region identity), scored +8
        # acceptance, and was inert at ratification: the player accepted a
        # promise that never executed. Re-adding it requires real region
        # selection + ratification wiring (routed to the 8.EVAL diplomacy
        # triage in ROADMAP.md).
        if dtype in ("gold_lump", "gold_per_turn"):
            sweetener_value = max(5, int(desire.get("value", 0)))
            # R113: Validate gold sweetener against the PAYER's treasury
            # (prevent negative gold)
            if dtype == "gold_lump":
                # S14D-X39: the purse stamped at send where the caller has one.
                nation_gold = (int(payer_gold) if payer_gold is not None
                               else world.nation_gold.get(payer, 0))
                # Against the line's total, as the bridge (the sweep).
                if nation_gold - committed_gold_lump(test_terms) < sweetener_value:
                    continue  # Can't afford this sweetener
            # R113: Validate gold_per_turn against the PAYER's income
            # (prevent unsustainable offers)
            if dtype == "gold_per_turn":
                income_data = world.calculate_turn_income(payer)
                max_per_turn = income_data["income"] // 2  # 50% of region income
                if max_per_turn <= 0:
                    continue
                sweetener_value = min(sweetener_value, max_per_turn)
            # S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the court's
            # sweetener RAISES the draft's own gold line of that shape through
            # the one seam (`add_counter_gold_sweetener`) - a second same-shape
            # line read as "You pay 142; You pay 100" with nothing marked new.
            add_counter_gold_sweetener(test_terms, {
                "type": dtype,
                "value": sweetener_value,
            })
        elif dtype in ("open_borders", "protection"):
            clause_key = desire.get("clause", dtype)
            if clause_key not in test_terms.get("clauses", []):
                # Session G4 (found in passing, November 11, 2026): a draft
                # with no `clauses` list raised KeyError here — reported as
                # "treaty.counter_verdict: the dry run" on the unattended
                # board, the Counter button's verdict lost to it.
                test_terms.setdefault("clauses", []).append(clause_key)
            else:
                continue  # Already present, skip

        result = calculate_acceptance(test_terms, world)
        if result["score"] >= accept_threshold:
            return test_terms

    return None


# ═══════════════════════════════════════════════════════════════
# CONFLICTING ALLIANCE CHECK (§5b.3)
# ═══════════════════════════════════════════════════════════════

def check_alliance_conflict(
    nation: str, new_state: str, world
) -> Optional[Dict]:
    """Check if accepting an alliance with a nation would create a conflict.

    §5b.3: When accepting would create ALLIANCE or DEFENSIVE_ALLIANCE with
    a nation, check if France is at WAR with any of that nation's existing
    ALLIANCE/DEFENSIVE_ALLIANCE partners.

    Args:
        nation: The nation France would form an alliance with.
        new_state: The proposed new diplomatic state (e.g. "ALLIANCE").
        world: WorldState

    Returns:
        Conflict info dict if conflict exists:
            {
                "conflicting_nations": [list of nations],
                "alliance_nation": str,
                "new_state": str,
                "message": str,
            }
        None if no conflict.
    """
    # Only relevant for alliance-type states
    if new_state not in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
        return None

    player = getattr(world, 'player_nation', 'France')
    all_nations = [player] + list(getattr(world, 'enemy_nations', []))

    conflicting = []

    for other_nation in all_nations:
        if other_nation == player or other_nation == nation:
            continue

        # Direction 1: Check if 'nation' has an alliance with 'other_nation' who France is at WAR with
        state_with_other = world.get_diplomatic_state(nation, other_nation)
        if state_with_other in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
            if world.is_at_war(player, other_nation):
                if other_nation not in conflicting:
                    conflicting.append(other_nation)

        # R114: Direction 2: Check if France's allies are at WAR with proposed nation
        france_state = world.get_diplomatic_state(player, other_nation)
        if france_state in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
            if world.is_at_war(other_nation, nation):
                if other_nation not in conflicting:
                    conflicting.append(other_nation)

    if not conflicting:
        return None

    conflict_names = ", ".join(conflicting)
    return {
        "conflicting_nations": conflicting,
        "alliance_nation": nation,
        "new_state": new_state,
        "message": (
            f"Warning: Accepting {new_state.replace('_', ' ').title()} with "
            f"{nation} would conflict with our war against {conflict_names}. "
            f"{nation} has existing alliance obligations to "
            f"{conflict_names}."
        ),
    }


# ═══════════════════════════════════════════════════════════════
# AI-AI DIPLOMACY (§9c) — Session 8D
# ═══════════════════════════════════════════════════════════════

def _ai_ai_downgrade(world, stronger: str, weaker: str, state: str,
                     new_state: str) -> Dict:
    """S14E-D13 / S14E-X120 (S14f p3, October 25, 2026): the AI court's
    opportunistic downgrade of a treaty, through the ONE `execute_downgrade`
    the player's verb walks - so the AI pays what the player pays: the pair's
    `relation_target` (booked, ("downgrade", stronger, weaker)), the table's
    `relation_all` with every other court (France's included: -5 on the two
    treaty steps), the actor's alarm slot (`threat`), the treaty's removal,
    the bargain-breach check and the logged `diplomatic_downgrade` event. No
    DP is deducted: the AI has never paid it.

    THE SEAM (Golden Rule 5 - the series arms measure the parity): this
    function is the one site the AI's downgrade reaches the executor. Its
    "down" value restores the pre-D13 body, which did exactly three things
    and nothing else:

        set_diplomatic_state(world, stronger, weaker, new_state, "ai_ai_downgrade")
        rel_hit = DOWNGRADE_PENALTIES.get((state, new_state), {}).get("relation_target", -10)
        modify_relation_booked(world, stronger, weaker, rel_hit, "downgrade", stronger, weaker)
        return {"success": True, "new_state": new_state, "relation_cost": 0}

    (the state write with the reason "ai_ai_downgrade", the pair's relation
    through `modify_relation_booked` - the actor `stronger`, the object
    `weaker`; no relation_all, no threat, the treaty left standing, no breach
    check, no log event).

    Returns `execute_downgrade`'s dict: `success`, `new_state`,
    `relation_cost` (what France's relations take, 0 when the figure is the
    pair's alone)."""
    from backend.game_logic.diplomacy import execute_downgrade
    return execute_downgrade(world, stronger, weaker, reason="ai_ai_downgrade")


def _process_ai_ai_rivalry(world) -> List[Dict]:
    """R15: AI-AI diplomacy degradation.

    Trigger 1 — Adjacency Rivalry: AI nations controlling adjacent regions AND relation > 0 → -3 rel/turn.
    Trigger 2 — Opportunistic Downgrade: AI nation with troops > 2x another AND relation < +30 → one-step downgrade.

    Returns events list for campaign log.
    """
    player = getattr(world, 'player_nation', 'France')
    enemy_nations = list(getattr(world, 'enemy_nations', []))
    events = []

    # Build territory map: nation → set of regions (Golden Rule 8: the
    # per-turn cache, never a raw region scan in the tick)
    nation_regions: Dict[str, set] = {}
    for ctrl in world.get_active_nations():
        if ctrl == player:
            continue
        held = world.get_nation_regions(ctrl)
        if held:
            nation_regions[ctrl] = set(held)

    # Build troop counts per nation
    nation_troops: Dict[str, int] = {}
    for marshal in world.marshals.values():
        if marshal.nation != player:
            nation_troops[marshal.nation] = nation_troops.get(marshal.nation, 0) + getattr(marshal, 'strength', 0)

    downgraded_this_turn: set = set()  # Track pairs already downgraded

    # Build set of nations currently at war with the player
    nations_at_war_with_player = set()
    for diplo_key_check, state_check in world.diplomatic_states.items():
        if state_check == "WAR" and player in diplo_key_check:
            parts = diplo_key_check.split("|")
            for p in parts:
                if p != player:
                    nations_at_war_with_player.add(p)

    for i, nation_a in enumerate(enemy_nations):
        for nation_b in enemy_nations[i + 1:]:
            diplo_key = world._make_diplo_key(nation_a, nation_b)
            relation = world.nation_relations.get(diplo_key, 0)
            state = world.diplomatic_states.get(diplo_key, "PEACE")

            # Skip rivalry when both nations share a common enemy (player)
            both_at_war = (nation_a in nations_at_war_with_player and
                           nation_b in nations_at_war_with_player)

            # Trigger 1: Adjacency Rivalry — skip if fighting common enemy
            if relation > 0 and not both_at_war:
                regions_a = nation_regions.get(nation_a, set())
                regions_b = nation_regions.get(nation_b, set())
                adjacent = False
                for rname in regions_a:
                    region_obj = world.regions.get(rname)
                    if region_obj:
                        for adj in getattr(region_obj, 'adjacent_regions', []):
                            if adj in regions_b:
                                adjacent = True
                                break
                    if adjacent:
                        break
                if adjacent:
                    old_relation = relation
                    # S14E-X112: an Undermine's target pair feels the rivalry
                    # too; the mission's books name it (the AI's write is the same).
                    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
                    modify_relation_booked(world, nation_a, nation_b, -3,
                                           "ai_rivalry", nation_a, nation_b)
                    new_relation = world.nation_relations.get(diplo_key, 0)
                    # Only emit event when crossing a threshold (every 10 points)
                    # to reduce spam — the relation change always happens silently
                    old_bracket = old_relation // 10
                    new_bracket = new_relation // 10
                    if old_bracket != new_bracket:
                        from backend.display_names import display_nation as _display_nation
                        events.append({
                            "type": "ai_ai_rivalry",
                            "nations": [nation_a, nation_b],
                            # S14E-X219: the courts by their names ("Kingdom of
                            # Italy", "Papal States"), never their tags.
                            "message": (f"Territorial rivalry between {_display_nation(nation_a)} "
                                        f"and {_display_nation(nation_b)} grows."),
                        })

            # Trigger 2: Opportunistic Downgrade — skip if fighting common enemy
            if not both_at_war and relation < 30 and state != "PEACE" and state != "WAR" and state != "ARMISTICE" and state != "VASSAL":
                pair_key = f"{nation_a}|{nation_b}"
                # OCT27-D5 (S14i): one step, then the pair's AI-AI cooldown.
                if (pair_key not in downgraded_this_turn
                        and rivalry_step_allowed(world, nation_a, nation_b)):
                    troops_a = nation_troops.get(nation_a, 0)
                    troops_b = nation_troops.get(nation_b, 0)
                    stronger, weaker = (nation_a, nation_b) if troops_a > troops_b else (nation_b, nation_a)
                    stronger_troops = max(troops_a, troops_b)
                    weaker_troops = min(troops_a, troops_b)
                    if weaker_troops > 0 and stronger_troops > 2 * weaker_troops:
                        from backend.game_logic.diplomacy import _DOWNGRADE_ORDER
                        if state in _DOWNGRADE_ORDER:
                            idx = _DOWNGRADE_ORDER.index(state)
                            if idx < len(_DOWNGRADE_ORDER) - 1:
                                new_state = _DOWNGRADE_ORDER[idx + 1]
                                # S14E-X120 / S14E-D13: the stronger court's downgrade
                                # through the ONE executor (the pair's relation booked
                                # there as ("downgrade", stronger, weaker)) - the seam
                                # `_ai_ai_downgrade` carries the old pair-only body.
                                result = _ai_ai_downgrade(world, stronger, weaker, state, new_state)
                                if not result.get("success"):
                                    continue
                                downgraded_this_turn.add(pair_key)
                                note_rivalry_step(world, nation_a, nation_b)
                                from backend.display_names import STATE_DISPLAY as _STATE_DISPLAY
                                from backend.display_names import display_nation as _dn
                                # S14E-X120: X38's clause on the line when the downgrade
                                # takes something off France - "... - relations with
                                # every court, France's included, fall 5." (the two
                                # lower steps cost France nothing: no clause).
                                from backend.game_logic.diplomacy import declaration_cost_clause
                                # S14G-X46 (Pre-Deploy S14h part 1, October 26, 2026):
                                # the clause had no subject; the downgrading court is named
                                # - "Austria's relations with every court, France's included,
                                # fall 5" (S14G-10's form, the declaration beat's).
                                _clause = declaration_cost_clause(
                                    int(result.get("relation_cost", 0) or 0), player,
                                    aggressor=stronger)
                                events.append({
                                    "type": "ai_ai_downgrade",
                                    "nations": [nation_a, nation_b],
                                    "from_state": state,
                                    "to_state": new_state,
                                    "relation_cost": int(result.get("relation_cost", 0) or 0),
                                    # S14E-9's sweep: the states by their display names, never the raw keys
                                    "message": (f"{_dn(stronger)} has downgraded relations with {_dn(weaker)}: "
                                                f"{_STATE_DISPLAY.get(state, state)} → "
                                                f"{_STATE_DISPLAY.get(new_state, new_state)}"
                                                f"{' — ' + _clause if _clause else ''}."),
                                })

    return events


_AI_AI_MAX_TREATIES_PER_TURN = 2


def _process_ai_sponsorships(world) -> List[Dict]:
    """AI-2c/§3.1 — the SPONSOR branch, AI-side (GR5's other direction):
    a sponsor-first court (Russia, Britain — the §3.4 statecraft table)
    with a real purse funds another court's live design against the
    same obstacle. 'Britain's gold appearing in a war it never joined'
    — §3.4's witnessed politics. At most AI_SPONSORSHIPS_PER_TURN new
    patronages per turn (the narration budget); the record is the same
    AI-2b directed sponsorship the player mints, bond included.
    Deckless worlds: every court is indifferent → no-op (pin 18)."""
    from backend.game_logic.instruments import (
        grant_directed_sponsorship,
        standing_sponsorship_amount,
    )
    from backend.game_logic.intent import get_nation_intent

    player = getattr(world, "player_nation", "France")
    events: List[Dict] = []
    from backend.game_logic.diplomacy import _is_nation_eliminated
    active = [n for n in getattr(world, "enemy_nations", [])
              if n in set(world.get_active_nations())
              and not _is_nation_eliminated(world, n)]
    for payer in active:
        if len(events) >= AI_SPONSORSHIPS_PER_TURN:
            break
        statecraft = world.get_statecraft(payer)
        if "sponsor" not in (statecraft.get("reaches_first") or ()):
            continue
        treasury = int(world.nation_gold.get(payer, 0))
        if treasury < AI_SPONSOR_MIN_TREASURY:
            continue
        payer_view = get_nation_intent(payer, world)
        aim = payer_view.against
        if not aim or payer_view.want_id is None:
            continue
        from backend.game_logic.agendas import get_paymaster_subsidy_amount
        amount = int(get_paymaster_subsidy_amount(world, payer))
        if treasury < amount * 4:  # must be able to sustain the term
            continue
        for recipient in active:
            if recipient in (payer, aim) or recipient == player:
                continue
            # Review fix (GR5 with the player mint gates): no patronage
            # of a court the payer is fighting, none against a court the
            # payer guarantees — both would self-renege on the next pass.
            if world.is_at_war(payer, recipient):
                continue
            from backend.game_logic.instruments import guarantors_of
            if payer in guarantors_of(world, aim):
                continue
            view = get_nation_intent(recipient, world)
            if (view.want_id is None or view.survival
                    or view.against != aim):
                continue
            # OCT27-D5 (S14i): never a second purse for the same aim, nor a
            # round trip between patrons.
            from backend.game_logic.instruments import sponsorship_redundant
            if sponsorship_redundant(world, payer, recipient, aim):
                continue
            # EA-12: patronage pays a court that fields an army.
            from backend.game_logic.coalition import (
                A_SUBSIDY_PAYS_A_COURT_THAT_FIGHTS, fields_an_army)
            if A_SUBSIDY_PAYS_A_COURT_THAT_FIGHTS and not fields_an_army(world, recipient):
                continue
            result = grant_directed_sponsorship(
                world, payer=payer, recipient=recipient, aim=aim,
                amount_per_turn=amount)
            if not result.get("success"):
                continue
            # Review fix (GR5 pricing, best-effort): the player pays
            # 1 DP per instrument; the AI patron pays from its own pool
            # WHEN it holds any (an empty pool — a world built outside
            # `from_scenario`, which seeds every court's purse since VP1-X13
            # — must not silence the sponsor branch the boot vignette
            # depends on).
            nation_dp = getattr(world, "nation_dp", {})
            if int(nation_dp.get(payer, 0) or 0) >= 1:
                nation_dp[payer] = int(nation_dp.get(payer, 0)) - 1
                world.nation_dp = nation_dp
            events.append(result["event"])
            break
    return events


def process_allegiance_auctions(world) -> List[Dict]:
    """§12.6 — the allegiance auction: a minor whose intent crests at
    `bandwagon` has its flip ANNOUNCED as in play (the Courier beat),
    stays biddable for ALLEGIANCE_AUCTION_WINDOW turns (the D5
    instruments are the bids — sponsor the minor, court its relations),
    then resolves to the best-standing suitor: lean (relations) plus
    standing patronage. A player-won auction arrives as a mailbox offer
    the player may still refuse; an AI winner ratifies the pact
    directly (the auction WAS the consent). A crest that passes before
    resolution lapses the auction — §3.1a: a reading, never a latch.

    Boot-dormant on 1805 (no minor crests at bandwagon at boot, pinned)
    and deckless-silent (pin 18: indifferent courts never crest)."""
    from backend.game_logic.instruments import standing_sponsorship_amount
    from backend.game_logic.intent import get_nation_intent
    from backend.nation_config import _POWER_TIER_DEFAULT

    events: List[Dict] = []
    player = getattr(world, "player_nation", "France")
    turn = int(world.current_turn)
    auctions = getattr(world, "allegiance_auctions", {})
    active = set(world.get_active_nations())

    # ── Open new auctions (announce the flip) ──
    # A closed auction (any outcome) rests `ALLEGIANCE_AUCTION_COOLDOWN_TURNS`
    # before the same court's allegiance is in play again (the October 27,
    # 2026 sweep): a minor cresting at `bandwagon` re-opened the tick after
    # every close - opened t1, resolved t4, opened t5 … - and each close
    # announced a flip to a court whose pact she already held (SFR-B4's
    # unfixed half; SF-RR3 added the close line only).
    for nation in getattr(world, "enemy_nations", []):
        if nation in auctions or nation not in active:
            continue
        if auction_rests(world, nation):
            continue
        tier = world.get_power_tier(nation) or _POWER_TIER_DEFAULT
        if tier not in ("minor", "secondary"):
            continue
        view = get_nation_intent(nation, world)
        if view.price != "bandwagon" or view.survival:
            continue
        auctions[nation] = {
            "opened_turn": turn,
            "resolves_turn": turn + int(ALLEGIANCE_AUCTION_WINDOW),
        }
        event = {
            "type": "allegiance_auction_opened",
            "nation": nation,
            "resolves_turn": turn + int(ALLEGIANCE_AUCTION_WINDOW),
            "turn": turn,
        }
        world.log_event(event)
        events.append(event)
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(world, "allegiance_in_play",
                             {"nation": nation}, "always")
        from backend.notifications import (
            DIPLOMATIC_PROPOSAL,
            NotificationPriority,
            create_notification,
        )
        # DD-1 S8 Step 3 (SFR-D40): the notice carries the verb — the
        # chip on the auction's own announcement (`action_command` rides
        # the ordinary typed pipeline, the dotation / recall idiom).
        _shown = _court_display(world, nation)
        world.notifications.add(create_notification(
            DIPLOMATIC_PROPOSAL,
            NotificationPriority.HIGH,
            _allegiance_notice_title(world, nation),
            (f"The court of {_shown} weighs its allegiance — the flip "
             f"resolves within {int(ALLEGIANCE_AUCTION_WINDOW)} turns. "
             f"Sponsorship, standing and a bid of gold win it."),
            turn,
            details={
                # S14C-X23: the key the envoy dismissal spares while the
                # auction stands its window (its close dismisses it by title).
                "auction_court": nation,
                "action_command": f"bid for {nation}, {int(DEFAULT_ALLEGIANCE_BID)} gold",
                "action_label": f"Bid for {_shown} ({int(DEFAULT_ALLEGIANCE_BID)}g, 1 DP)",
                "action_detail": (f"Lay {int(DEFAULT_ALLEGIANCE_BID)} gold before the court "
                                  f"of {_shown}; relations and standing patronage weigh "
                                  f"beside it when the flip resolves. Larger sums are "
                                  f"chosen on the Cabinet row (F1 → {_shown} → Bid "
                                  f"for Their Allegiance)."),
            },
        ))

    # ── Resolve or lapse due auctions ──
    for nation, record in list(auctions.items()):
        if nation not in active:
            # The court fell mid-auction: its open notice and chip close
            # with it (they stood until an unrelated letter cleared them).
            del auctions[nation]
            event = {
                "type": "allegiance_auction_resolved",
                "nation": nation, "winner": None,
                "outcome": "fallen", "turn": turn,
            }
            world.log_event(event)
            events.append(event)
            _announce_allegiance_close(world, nation, "fallen", None)
            continue
        view = get_nation_intent(nation, world)
        if view.price != "bandwagon":
            del auctions[nation]
            event = {
                "type": "allegiance_auction_resolved",
                "nation": nation, "winner": None,
                "outcome": "lapsed", "turn": turn,
            }
            world.log_event(event)
            events.append(event)
            _announce_allegiance_close(world, nation, "lapsed", None)
            continue
        if turn < int(record.get("resolves_turn", turn)):
            continue

        # Suitors: the raw hegemon, the player, and the next-ranked bloc
        # leader — nobody at war with the minor bids.
        from backend.game_logic.agendas import _hegemon
        from backend.game_logic.coalition import identify_ranked_bloc_shares
        suitors: List[str] = []
        hegemon, _share = _hegemon(world)
        for leader, _s in (identify_ranked_bloc_shares(world) or [])[:2]:
            if leader:
                suitors.append(leader)
        if hegemon:
            suitors.append(hegemon)
        suitors.append(player)
        # DD-1 S8 Step 3 (SFR-D40): a court that laid gold before the
        # minor is a suitor by that act.
        bids = dict(record.get("bids") or {})
        suitors.extend(sorted(bids.keys()))
        seen = []
        for suitor in suitors:
            if (suitor and suitor != nation and suitor not in seen
                    and suitor in active
                    and not world.is_at_war(nation, suitor)):
                seen.append(suitor)
        best, best_score = None, None
        for suitor in seen:
            relation = int(world.nation_relations.get(
                world._make_diplo_key(nation, suitor), 0) or 0)
            patronage = (standing_sponsorship_amount(world, suitor, nation)
                         // int(AUCTION_SPONSORSHIP_LEAN_DIVISOR))
            bid_lean = int(bids.get(suitor, 0) or 0) // int(AUCTION_SPONSORSHIP_LEAN_DIVISOR)
            score = relation + patronage + bid_lean
            if best_score is None or (score, suitor) > (best_score, best):
                best, best_score = suitor, score
        del auctions[nation]

        if best is None:
            event = {
                "type": "allegiance_auction_resolved",
                "nation": nation, "winner": None,
                "outcome": "no_suitor", "turn": turn,
            }
            world.log_event(event)
            events.append(event)
            _announce_allegiance_close(world, nation, "no_suitor", None)
            continue

        if best == player:
            # The player wins the bidding — the pact still arrives as an
            # OFFER (never an imposed ally): the minor proposes. SF-V1: the
            # pact is the best one the relation lets the table sign (the
            # defensive alliance needs 20; a minor won at 12 offers a
            # non-aggression pact instead of a letter France cannot accept).
            ptype = (best_ratifiable_treaty(world, nation, "defensive_alliance", player))
            if ptype:
                terms = _build_proposal_terms(nation, ptype, 0, world)
                proposal = _make_proposal(nation, ptype, 9, terms, world)
                deliver_ai_proposal(proposal, world)
                outcome = "player_offer"
            else:
                outcome = "player_won_no_pact"
        else:
            state = world.get_diplomatic_state(nation, best)
            if state in ("DEFENSIVE_ALLIANCE", "ALLIANCE"):
                # No flip to announce: she stays where she stands.
                outcome = "already_allied"
            elif state == "WAR":
                best, outcome = None, "no_suitor"
            else:
                outcome = "flipped"
                treaty = world._ratify_treaty({
                    "type": "defensive_alliance",
                    "proposer_nation": nation,
                    "target_nation": best,
                    "sweeteners": [], "demands": [], "clauses": [],
                })
                # Review fix: never announce a flip the table refused.
                if (not isinstance(treaty, dict)
                        or treaty.get("type") == "diplomatic_treaty_failed"):
                    best, outcome = None, "no_suitor"
        event = {
            "type": "allegiance_auction_resolved",
            "nation": nation, "winner": best,
            "outcome": outcome, "turn": turn,
        }
        world.log_event(event)
        events.append(event)
        _announce_allegiance_close(world, nation, outcome, best)

    world.allegiance_auctions = auctions
    return events


def _court_display(world, nation: str, *, start: bool = False) -> str:
    from backend.display_names import with_definite_article
    from backend.game_logic.formations import formed_display_name
    return with_definite_article(formed_display_name(world, nation), capitalize=start)


def _allegiance_notice_title(world, nation: str) -> str:
    """The open auction's notice title — the ONE spelling the close retires
    ("Sardinia's allegiance is in play", "The Papal States' allegiance …")."""
    shown = _court_display(world, nation, start=True)
    owner = shown + ("'" if shown.endswith("s") else "'s")
    return f"{owner} allegiance is in play"


def _announce_allegiance_close(world, nation: str, outcome: str, winner) -> None:
    """The auction's close, on the page that announced it.

    SFR-B4 (SF-RR3, October 21, 2026): "The allegiance of Sardinia is in
    play" opened on the dispatch and the notice rail (CMD-A eight times in
    forty turns) and its close was logged to the campaign log alone — no
    page said who won the bidding or that it had closed, and the open
    notice stood pending past its close. The close is a dispatch row in
    the courts' family, and the open notice is retired."""
    from backend.game_logic.dispatch import queue_dispatch_event
    from backend.notifications import DIPLOMATIC_PROPOSAL
    shown = _court_display(world, nation)
    player = getattr(world, "player_nation", "France")
    if outcome == "flipped" and winner:
        line = (f"The bidding for {shown} is closed: she signs a defensive "
                f"alliance with {_court_display(world, winner)}.")
    elif outcome == "already_allied" and winner:
        line = (f"The bidding for {shown} is closed: she stays with "
                f"{_court_display(world, winner)}, whose pact she already holds.")
    elif outcome == "fallen":
        line = f"The bidding for {shown} is closed: her court is no more."
    elif outcome == "player_offer":
        line = (f"The bidding for {shown} is closed in our favour: her envoy "
                f"carries a pact to {_court_display(world, player)} — it waits "
                f"in the mailbox.")
    elif outcome == "player_won_no_pact":
        line = (f"The bidding for {shown} is closed in our favour, but our "
                f"relations are too cool for any pact the table can sign.")
    elif outcome == "no_suitor":
        line = (f"The bidding for {shown} is closed with no court to take "
                f"her; she keeps her own counsel.")
    else:
        line = (f"The moment passes: {shown} no longer weighs the flip, and "
                f"the bidding is closed.")
    queue_dispatch_event(world, "allegiance_settled",
                         {"nation": nation, "line": line}, "always")
    title = _allegiance_notice_title(world, nation)
    world.notifications.dismiss_by_type(
        DIPLOMATIC_PROPOSAL,
        filter_fn=lambda n: (n.get("base_title") or n.get("title")) == title)
    # Every close rests the court's auction (the open loop reads it).
    _rest = _get_cooldowns(world)
    _rest[_auction_rest_key(nation)] = int(ALLEGIANCE_AUCTION_COOLDOWN_TURNS)
    _set_cooldowns(world, _rest)


def _auction_rest_key(nation: str) -> str:
    """The `ai_proposal_cooldowns` key under which a closed auction rests
    (decremented by the one cooldown tick, dropped at 0)."""
    return f"{nation}|allegiance_auction"


# ═══════════════════════════════════════════════════════════════════════
# DD-1 S8 Step 3 — THE VERBS (October 12, 2026; PRE_DEPLOY_PLAN.md §3.1)
# ═══════════════════════════════════════════════════════════════════════

def open_allegiance_auctions(world) -> List[str]:
    """The courts whose allegiance is in play today, sorted."""
    return sorted((getattr(world, "allegiance_auctions", {}) or {}).keys())


def allegiance_bid_refusal(world, suitor: str, nation: str, gold: int) -> str:
    """SFR-D40: why `suitor` cannot lay `gold` before `nation` today — in
    words, or "" when the bid can be placed. The ONE gate the chip, the
    typed verb and any AI bidder read: no auction open for that court (the
    open ones named), at war with it, no sum, the chest, the DP (the
    player's; an AI court's `nation_dp` is the act's business)."""
    from backend.display_names import display_nation as _dn
    record = (getattr(world, "allegiance_auctions", {}) or {}).get(nation)
    if not record:
        others = [c for c in open_allegiance_auctions(world) if c != nation]
        tail = (f" {', '.join(_dn(c) for c in others)}"
                f"{' is' if len(others) == 1 else ' are'} in play today."
                if others else " No court's allegiance is in play today.")
        return (f"No auction is open for {_dn(nation)}'s allegiance, Sire — a court's "
                f"flip is announced in the dispatch when it is in play.{tail}")
    if world.is_at_war(suitor, nation):
        return (f"We are at war with {_dn(nation)}, Sire — one does not bid for the "
                f"allegiance of a court one is fighting.")
    gold = int(gold or 0)
    if gold < 1:
        return ("Name a sum, Sire — the Cabinet row offers them "
                "(F1 → the court → Bid for Their Allegiance).")
    chest = int((getattr(world, "nation_gold", {}) or {}).get(suitor, 0) or 0)
    owed = ""
    if suitor == getattr(world, "player_nation", "France"):
        # S14E-X185: the PLAYER's bid is gated against the CHEST its quote
        # prints (`instruments.chest_of` = the treasury less the recurring
        # settlement payments still owed - the figure the Congress sweetener,
        # the buy-off and the lever text already name). An AI suitor (no AI
        # court bids in v1) reads the raw coffers, as ever (GR5).
        from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
        treasury, chest = chest_of(world, suitor)
        owed = f" gold{FREE_OF_OBLIGATIONS}" if chest < treasury else ""
    if chest < gold:
        return (f"The chest holds {chest}{owed or ' gold'}, Sire — not the {gold} the bid names.")
    if suitor == getattr(world, "player_nation", "France"):
        from backend.game_logic.instruments import INSTRUMENT_DP_COST
        if int(getattr(world, "diplomatic_points", 0) or 0) < INSTRUMENT_DP_COST:
            return (f"Talleyrand has no diplomatic points left this season, Sire — "
                    f"the bid for {_dn(nation)} waits for the next.")
    return ""


def place_allegiance_bid(world, suitor: str, nation: str, gold: int) -> Dict:
    """SFR-D40: `suitor` lays `gold` before the court of `nation` while its
    allegiance is in play. ONE road for the typed verb, the chip and any AI
    bidder (GR5; no AI court bids in v1 — its standing patronage is its
    bid, §12.6). The gold moves to the minor's chest at once (a gift, not a
    bond), the bid is recorded on the auction (`bids[suitor]`, cumulative)
    and weighed at the resolution through AUCTION_SPONSORSHIP_LEAN_DIVISOR.
    The DP is the caller's to spend (the player's executor; an AI's pool)."""
    from backend.display_names import display_nation as _dn
    why = allegiance_bid_refusal(world, suitor, nation, gold)
    if why:
        return {"success": False, "message": why, "target_nation": nation}
    gold = int(gold)
    record = world.allegiance_auctions[nation]
    nation_gold = getattr(world, "nation_gold", {}) or {}
    nation_gold[suitor] = int(nation_gold.get(suitor, 0) or 0) - gold
    nation_gold[nation] = int(nation_gold.get(nation, 0) or 0) + gold
    world.nation_gold = nation_gold
    world.record_gold_spent(suitor, gold)     # IQ-1: every purchase on the chest's record
    bids = record.setdefault("bids", {})
    bids[suitor] = int(bids.get(suitor, 0) or 0) + gold
    turn = int(getattr(world, "current_turn", 0) or 0)
    event = {
        "type": "allegiance_bid",
        "nation": suitor, "target_nation": nation,
        "gold": gold, "total": int(bids[suitor]),
        "resolves_turn": int(record.get("resolves_turn", turn) or turn),
        "turn": turn,
    }
    world.log_event(event)
    lean = int(bids[suitor]) // int(AUCTION_SPONSORSHIP_LEAN_DIVISOR)
    message = (f"{gold} gold laid before the court of {_dn(nation)}, Sire — our bid "
               f"stands at {int(bids[suitor])} (worth {lean} of standing when the "
               f"flip resolves on turn {event['resolves_turn']}); relations and "
               f"standing patronage weigh beside it.")
    return {"success": True, "message": message, "event": event,
            "target_nation": nation, "gold": gold, "total": int(bids[suitor])}


def allegiance_bid_quote(world, suitor: str, nation: str, gold: int) -> str:
    """S14E-X104 (the S14E-26 sweep): the bid's QUOTE, free, before the gold
    leaves — the sum, that the court keeps it whoever wins, what the standing
    bid becomes and what it is worth when the flip resolves (the figures
    `place_allegiance_bid` applies and prints), the point and the chest after.
    The player's verb only: the AI's patronage is its bid (§12.6)."""
    from backend.display_names import display_nation as _dn, plural
    from backend.game_logic.instruments import INSTRUMENT_DP_COST
    gold = int(gold)
    record = (getattr(world, "allegiance_auctions", {}) or {}).get(nation) or {}
    total = int((record.get("bids") or {}).get(suitor, 0) or 0) + gold
    lean = total // int(AUCTION_SPONSORSHIP_LEAN_DIVISOR)
    # S14E-X185: the chest after is the CHEST's (`instruments.chest_of`), the
    # figure `allegiance_bid_refusal` gates on and the price's levers quote
    from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
    treasury, chest = chest_of(world, suitor)
    owed = FREE_OF_OBLIGATIONS if chest < treasury else ""
    return (f"Lay {gold:,} gold before the court of {_dn(nation)}: our bid would stand at "
            f"{total:,}, worth {lean} of standing when the flip resolves on turn "
            f"{int(record.get('resolves_turn', 0) or 0)} — relations and standing patronage "
            f"weigh beside it. It costs {plural(INSTRUMENT_DP_COST, 'diplomatic point')}; the "
            f"treasury holds {chest:,} gold{owed} and would hold {chest - gold:,} after, and the "
            f"court keeps the gold whoever wins. Lay it? (yes / no)")


PROVINCE_RETURN_TYPE = "province_return_ask"
PROVINCE_RETURN_ASK_COOLDOWN = 8          # turns before the court asks France again
PROVINCE_RETURN_REFUSAL_RELATION = -5     # "a small relation hit" (the ruling's words)


def province_letter_to_player(world, court: str) -> Optional[Dict]:
    """OCT27-D9 (ruled as recommended, S14i): an allied court whose home
    province France holds asks for it back — as a letter on the incoming-
    proposal transport, answered with Return or Keep. At most one letter per
    court every PROVINCE_RETURN_ASK_COOLDOWN turns; a delivered ask costs the
    court the ask's 1 DP when it holds any (the AI road's own rule). Returns
    the delivered dialogue or None. Down (None): the court asks nothing — the
    sweep's skip."""
    from backend.game_logic.treaty import (
        ASK_RETURN_DP_COST, can_ask_return, home_provinces_held_by,
    )
    player = getattr(world, "player_nation", "France")
    cooldowns = _get_cooldowns(world)
    key = f"{court}|{PROVINCE_RETURN_TYPE}"
    if int(cooldowns.get(key, 0) or 0) > 0:
        return None
    for region in home_provinces_held_by(world, court, player):
        if not can_ask_return(world, court, player, region, charge=False).ok:
            continue
        terms = {
            "type": PROVINCE_RETURN_TYPE,
            "proposer_nation": court,
            "target_nation": player,
            "sweeteners": [],
            "demands": [{"type": "territory_cede", "value": 1, "regions": [region]}],
            "clauses": [],
            "region": region,
        }
        proposal = _make_proposal(court, PROVINCE_RETURN_TYPE, 5, terms, world)
        dialogue = deliver_ai_proposal(proposal, world)
        if not dialogue:
            return None
        cooldowns[key] = PROVINCE_RETURN_ASK_COOLDOWN
        _set_cooldowns(world, cooldowns)
        nation_dp = getattr(world, "nation_dp", {}) or {}
        if int(nation_dp.get(court, 0) or 0) >= ASK_RETURN_DP_COST:
            nation_dp[court] = int(nation_dp.get(court, 0)) - ASK_RETURN_DP_COST
            world.nation_dp = nation_dp
        return dialogue
    return None


def is_province_return_ask(dialogue: Dict) -> bool:
    """OCT27-D9: the court's province letter (its stable P-rule label)."""
    return str(((dialogue or {}).get("context") or {}).get("proposal_type") or "") == PROVINCE_RETURN_TYPE


def _province_return_region(terms: Dict) -> str:
    region = str((terms or {}).get("region") or "")
    if region:
        return region
    for demand in (terms or {}).get("demands") or []:
        for name in demand.get("regions") or []:
            return str(name)
    return ""


def _build_province_return_dialogue(proposal: Dict, world) -> Dict:
    """OCT27-D9: the court's letter — two answers, never bargained (the
    Counter option rides hidden, the popup's own rule), every name a display
    name, the refusal's price on its button."""
    from backend.display_names import with_definite_article
    from backend.game_logic.formations import formed_display_name
    nation = proposal["source"]
    terms = proposal["terms"]
    region = _province_return_region(terms)
    court = with_definite_article(formed_display_name(world, nation))
    court_cap = with_definite_article(formed_display_name(world, nation), capitalize=True)
    diplomats = getattr(world, "diplomats", {}) or {}
    diplomat = diplomats.get(nation)
    diplomat_name = diplomat.name if diplomat else f"the envoy of {court}"
    popup_payload = build_pending_envoy_popup_from_terms(
        world, nation=nation, terms=terms, assessment="",
        decision_reason=proposal.get("decision_reason", ""),
        label_type=PROVINCE_RETURN_TYPE,
    )
    refusal = abs(int(PROVINCE_RETURN_REFUSAL_RELATION))
    keep_line = (f"{region} stays with us; {court} takes it hard — relations fall "
                 f"{refusal}, and it will not ask again for {PROVINCE_RETURN_ASK_COOLDOWN} turns.")
    # FUN-2b (row FUN, "peace terms priced" — the review's sibling sweep): what
    # handing it back does to the court's fear of France, said before the click
    # as every road that moves land says it ('' when taking it frightened her
    # not at all).
    from backend.game_logic import fear as _fear
    player = str(getattr(world, "player_nation", "France") or "France")
    return_line = _fear.table_line(world, [{"type": "territory_cede", "from": player,
                                            "to": nation, "region": region}]) if region else ""
    # The popup's own register: Return / Keep, the refusal's price on Keep.
    popup_payload["is_province_letter"] = True
    popup_payload["keep_line"] = keep_line
    if return_line:
        popup_payload["return_line"] = return_line
        popup_payload["clauses"] = list(popup_payload.get("clauses") or []) + [return_line]
    return {
        "type": "incoming_proposal",
        "target_nation": nation,
        "talleyrand_text": (
            f"Sire, {diplomat_name} brings a request from {court}: {region}, a home "
            f"province of its crown that we hold, handed back to an ally."
            f"\n\n  Return it: {region} passes to {court}, by treaty."
            f"\n  Keep it: {keep_line}"
            f"\n\n{court_cap} asks; the choice is yours alone."
        ),
        "options": [
            {"label": "Return the province",
             "description": f"Hand {region} back to {court}.",
             "action": "accept_ai_proposal", "enabled": True, "reason": ""},
            {"label": "Keep the province",
             "description": keep_line,
             "action": "reject_ai_proposal", "enabled": True, "reason": ""},
            {"label": "Counter",
             "description": "A province's return is answered, not bargained.",
             "action": "counter_ai_proposal", "enabled": False, "hidden": True,
             "reason": "A province's return is answered, not bargained."},
        ],
        "context": {
            "proposal": terms,
            "source_nation": nation,
            "acceptance_score": 0,
            "decision_reason": proposal.get("decision_reason", ""),
            "proposal_type": PROVINCE_RETURN_TYPE,
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
        "popup_payload": popup_payload,
    }


def answer_province_return(world, court: str, region: str, *, give: bool) -> Dict:
    """OCT27-D9: the player's answer to the court's letter. Re-validated
    at the answer (`treaty.can_ask_return`): a request that no longer stands
    is WITHDRAWN — nothing changes hands, nothing is charged. Return: the
    province moves through `diplomacy.hand_back_province`. Keep: relations
    fall PROVINCE_RETURN_REFUSAL_RELATION and the refusal goes on the record
    (`record_diplomatic_refusal`) — the consequence is the step and the
    record; no further grievance is built (the ruling's open question,
    closed here). One `province_returned` event either way, as the AI road
    logs it."""
    from backend.display_names import with_definite_article
    from backend.game_logic.formations import formed_display_name
    from backend.game_logic.treaty import can_ask_return
    player = getattr(world, "player_nation", "France")
    court_name = with_definite_article(formed_display_name(world, court))
    court_cap = with_definite_article(formed_display_name(world, court), capitalize=True)
    if not region or not can_ask_return(world, court, player, region, charge=False).ok:
        return {"verdict": "withdrawn", "popup": "WITHDRAWN", "success": False,
                "message": (f"{court_cap}'s request for {region or 'its province'} no longer "
                            f"stands, Sire — nothing changes hands.")}
    turn = int(getattr(world, "current_turn", 0) or 0)
    if give:
        from backend.game_logic.diplomacy import hand_back_province
        from backend.game_logic.dispatch import queue_dispatch_event
        hand_back_province(world, court, player, region)
        world.log_event({"type": "province_returned", "nation": court, "target_nation": player,
                         "region": region, "outcome": "returned", "score": 0, "shortfall": 0,
                         "turn": turn})
        queue_dispatch_event(world, "province_returned", {
            "nation": court, "target_nation": player, "region": region,
            "asker_display": formed_display_name(world, court),
            "holder_display": formed_display_name(world, player),
            "outcome": "returned",
        }, "always")
        return {"verdict": "granted", "popup": "ACCEPT", "success": True,
                "message": f"{region} is handed back to {court_name}, Sire."}
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    modify_relation_booked(world, court, player, int(PROVINCE_RETURN_REFUSAL_RELATION),
                           "province_return_refused", player, court)
    record_diplomatic_refusal(world, court, player, PROVINCE_RETURN_TYPE)
    world.log_event({"type": "province_returned", "nation": court, "target_nation": player,
                     "region": region, "outcome": "refused", "score": 0, "shortfall": 0,
                     "kept": True, "relation": int(PROVINCE_RETURN_REFUSAL_RELATION),
                     "turn": turn})
    return {"verdict": "refused", "popup": "REJECT", "success": True,
            "message": (f"{region} stays with us, Sire. {court_cap} takes it hard — relations "
                        f"fall {abs(int(PROVINCE_RETURN_REFUSAL_RELATION))}.")}


def process_province_returns(world) -> List[Dict]:
    """SFR-D42's GR5 half: an AI court whose home province is held by its
    own ally asks for it back through the SAME road the player's verb takes
    (`diplomacy.ask_return_province`) — only when the formula says the ally
    would grant it (a court does not spend its standing on a refusal it can
    read). Boot-dormant on 1805 (no home province is ally-held at boot,
    pinned); the series moves only where the situation arises.

    Never with the PLAYER as the holder (the October 27, 2026 sweep): the
    tick read the formula's `accepts` as France's consent and moved a
    province France held to her ally with no letter and no choice - a
    court's ask of France is a letter the player answers, or nothing."""
    from backend.game_logic.diplomacy import ask_return_province
    from backend.game_logic.treaty import (
        ask_return_score, can_ask_return, home_provinces_held_by,
    )
    events: List[Dict] = []
    player = getattr(world, "player_nation", "France")
    active = set(world.get_active_nations())
    for court in sorted(getattr(world, "enemy_nations", []) or []):
        if court == player or court not in active:
            continue
        for ally in sorted(active):
            if (ally == court
                    or world.get_diplomatic_state(court, ally) not in ("ALLIANCE", "DEFENSIVE_ALLIANCE")):
                continue
            if province_return_skips(ally, player):
                # OCT27-D9 (S14i): the court's ask of France is a LETTER the
                # player answers (`province_letter_to_player`).
                if ally == player:
                    province_letter_to_player(world, court)
                continue
            for region in home_provinces_held_by(world, court, ally):
                if not can_ask_return(world, court, ally, region, charge=False).ok:
                    continue
                if not ask_return_score(world, court, ally, region).get("accepts"):
                    continue
                result = ask_return_province(world, court, ally, region)
                if result.get("event"):
                    events.append(result["event"])
    return events


def process_ai_ai_diplomatic_phase(world) -> List[Dict]:
    """Process diplomatic proposals between AI nations (excluding France).

    Called from advance_turn() after the existing AI proposal phase.
    Anti-spam: max 2 AI-AI treaties per turn total.

    Returns list of treaty event dicts (for campaign log wiring).
    """
    # R15: Process AI-AI rivalry degradation first
    rivalry_events = _process_ai_ai_rivalry(world)

    # AI-2c: the sponsor branch — patronage before proposals, so a
    # freshly funded court still evaluates its own asks this turn.
    sponsorship_events = _process_ai_sponsorships(world)
    rivalry_events = rivalry_events + sponsorship_events

    # DY-1 (DYNAMISM_SPEC.md §3, the Tier-4 gate §3c G2): the Alarm's
    # guarantee rung — a court alarmed by a conqueror gives its word for the
    # likely next victim (the existing D5 guarantee; one AI guarantee a turn
    # world-wide, the stamp shared with the crisis producer). Before the war
    # council, so the deterrent lands before the crisis poll; before the
    # instruments tick, so an honour marches the same turn.
    from backend.game_logic.alarm import process_alarm_guarantees
    rivalry_events = rivalry_events + process_alarm_guarantees(world)

    # §12.6: the allegiance auction — announce/resolve minors' flips.
    rivalry_events = rivalry_events + process_allegiance_auctions(world)

    # DD-1 S8 Step 3 (SFR-D42, GR5): a court asks its ally for its own
    # home province back through the player's road.
    rivalry_events = rivalry_events + process_province_returns(world)

    enemy_nations = list(getattr(world, 'enemy_nations', []))
    treaties_this_turn = 0
    events = []

    # R81: Filter out eliminated nations (0 regions + 0 marshals)
    from backend.game_logic.diplomacy import _is_nation_eliminated
    active_nations = [n for n in enemy_nations if not _is_nation_eliminated(world, n)]

    for i, initiator in enumerate(active_nations):
        if treaties_this_turn >= _AI_AI_MAX_TREATIES_PER_TURN:
            break

        for target in active_nations[i + 1:]:
            if treaties_this_turn >= _AI_AI_MAX_TREATIES_PER_TURN:
                break

            proposal = _evaluate_ai_ai_proposal(initiator, target, world)
            if not proposal:
                continue

            # AI-2a (§4.2 seam 3): resolution converged into ONE arm both
            # the trigger loop above and a recipient-addressed
            # deliver_ai_proposal reach. Ratify outcomes are byte-identical
            # to the pre-AI-2a inline block; the refusal moment is NEW —
            # it did not exist on this path at all (§5 pin 8's substrate).
            event = _resolve_ai_ai_proposal(proposal, world)
            if event and event.get("type") != "ai_ai_proposal_refused":
                events.append(event)
                treaties_this_turn += 1

    return rivalry_events + events


def _resolve_ai_ai_proposal(proposal: Dict, world) -> Optional[Dict]:
    """Resolve a court-to-court proposal: acceptance both sides → ratify,
    else record the refusal (serialized) and emit its public event.

    AI-2a decision, AMENDED by AI-2c as promised (§4.2 seam 3 — the
    counter-offer arm): the statecraft weighting now exists, so a
    HAGGLING recipient (Metternich, Hardenberg, Castlereagh — never
    Alexander) whose refusal fell in the near-miss band
    [HAGGLE_BAND_FLOOR, 50) answers with the one counter a court can
    make without a table: the same ask one rung down the upgrade
    ladder. Both sides re-score the downgraded type; dual consent
    ratifies it (the event carries `countered: True`), anything else
    falls through to the refusal record exactly as before. Courts that
    do not haggle keep the AI-2a accept-or-refuse arm byte-identically.
    """
    # Two envelope shapes reach this arm: the trigger loop's minimal
    # {"type", "proposer", "target"} and _make_proposal's full
    # {"proposal_type", "source", "recipient", "terms"} — normalise both.
    terms = proposal.get("terms") or {}
    initiator = (proposal.get("proposer") or proposal.get("source")
                 or terms.get("proposer_nation"))
    target = (proposal.get("target") or proposal.get("recipient")
              or terms.get("target_nation"))
    ptype = (proposal.get("type") or terms.get("type")
             or proposal.get("proposal_type"))
    if not initiator or not target or not ptype:
        return None

    # AI-2 (§4.2 trigger 0a): a bare court-to-court DESIGN ASK is never
    # satisfiable by agreement in Stage C — territorial AI-AI transfer
    # lands with AI-4's third-party settlements. A court does not hand
    # over provinces for a polite request; the ask exists to be refused,
    # and the refusal IS the deliverable (§5 pin 8's record + the
    # fog-visible event AI-3's ladder gate escalates from).
    if ptype == "design_ask":
        if record_diplomatic_refusal(world, initiator, target, ptype):
            if a_refused_ask_rests():
                # T0-F (GR-41): OCT27-13's stamp on the AI-AI road — the
                # generic path below writes it; this early return never did.
                rest_refused_pair(initiator, ptype, world, target)
            event = {
                "type": "ai_ai_proposal_refused",
                "proposer": initiator,
                "recipient": target,
                "refused_by": target,
                "proposal_type": ptype,
                "turn": int(world.current_turn),
            }
            world.log_event(event)
            return event
        return None

    # Session G: a court swears no alliance with the court it covets — the
    # recipient-addressed road's guard (the poll is gated at the evaluation).
    # The coveted court declines a coveter's hand; a covetous court will not
    # swear to defend what it means to take. One refusal event, no cooldown.
    if ptype in _PACT_TYPES:
        covetous = pact_with_the_coveted(world, initiator, target)
        if covetous:
            event = {
                "type": "ai_ai_proposal_refused",
                "proposer": initiator,
                "recipient": target,
                "refused_by": target,
                "proposal_type": ptype,
                "reason": "covets",
                "covetous": covetous,
                "turn": int(world.current_turn),
            }
            world.log_event(event)
            return event
        # Session G3: a client swears no pact of its own — the same road's
        # guard (the poll is gated at the evaluation). The refusal names
        # the client; the court that refuses is the one asked.
        client = client_in_the_pair(world, initiator, target)
        if client:
            event = {
                "type": "ai_ai_proposal_refused",
                "proposer": initiator,
                "recipient": target,
                "refused_by": target,
                "proposal_type": ptype,
                "reason": "client",
                "client": client,
                "turn": int(world.current_turn),
            }
            world.log_event(event)
            return event

    scored = {"type": ptype, "proposer": initiator, "target": target}

    acceptance_a = _ai_ai_acceptance(scored, initiator, target, world)
    acceptance_b = _ai_ai_acceptance(scored, target, initiator, world)

    if acceptance_a >= 50 and acceptance_b >= 50:
        # Ratify immediately via unified path (no transit delay for AI-AI)
        normalized = {
            "type": ptype,
            "proposer_nation": initiator,
            "target_nation": target,
            "sweeteners": [],
            "demands": [],
            "clauses": [],
        }
        return world._ratify_treaty(normalized)

    # AI-2c: the haggle arm — a near-miss refusal from a court that
    # bargains resolves as one step down the ladder when both sides
    # would sign THAT. Upgrade-family types only; everything else keeps
    # the accept-or-refuse shape.
    from backend.game_logic.statecraft import HAGGLE_BAND_FLOOR, haggles
    if (acceptance_a >= 50 and HAGGLE_BAND_FLOOR <= acceptance_b < 50
            and haggles(world, target)):
        from backend.game_logic.diplomacy import _UPGRADE_ORDER
        asked_state = ptype.upper()
        # Never counter below OPEN_BORDERS — "one step down" from there
        # is the war/peace family, which is not a haggle.
        if (asked_state in _UPGRADE_ORDER
                and _UPGRADE_ORDER.index(asked_state)
                > _UPGRADE_ORDER.index("OPEN_BORDERS")):
            lower = _UPGRADE_ORDER[
                _UPGRADE_ORDER.index(asked_state) - 1].lower()
            scored_lower = {"type": lower, "proposer": initiator,
                            "target": target}
            if (_ai_ai_acceptance(scored_lower, initiator, target,
                                  world) >= 50
                    and _ai_ai_acceptance(scored_lower, target,
                                          initiator, world) >= 50):
                normalized = {
                    "type": lower,
                    "proposer_nation": initiator,
                    "target_nation": target,
                    "sweeteners": [],
                    "demands": [],
                    "clauses": [],
                }
                event = world._ratify_treaty(normalized)
                # Review fix: a failed downgrade ratify (same-state,
                # relation gate) is NOT a counter — fall through to the
                # refusal record below, never swallow the pin-8 moment.
                if (isinstance(event, dict) and event.get("type")
                        not in (None, "diplomatic_treaty_failed")):
                    event["countered"] = True
                    event["asked_type"] = ptype
                    return event

    # The refusal moment (AI-2a seam 5): the ask happened and was rebuffed
    # — put it on the serialized record and in the campaign log, ONCE per
    # (pair, type) per dedupe window, so the every-turn trigger re-poll
    # does not spam either. AI-3's ladder gate reads this record.
    # Review fix [7]/[15]: ONLY a recipient-side refusal is a refusal.
    # When the proposer's OWN acceptance balks (a < 50), the ask never
    # truly happened — recording it would write a false "the recipient
    # said no" onto the record AI-3 escalates from, and the one-liner
    # would read "{X} rebuffs {X}". Pre-refactor this dual-consent
    # failure was silent; it stays silent. (The October 27, 2026 sweep:
    # the guard read `b >= 50` alone, so a < 50 AND b < 50 - the common
    # case for two cold minors - was recorded as the recipient's refusal:
    # a 40-turn run logged 122 refusals and no treaty, and
    # `war_council._ladder_climbed` counted them.)
    if not proposer_meant_it(acceptance_a) or acceptance_b >= 50:
        return None
    if record_diplomatic_refusal(world, initiator, target, ptype):
        # The ordered-pair cooldown (`_cooldown_keys`' `{p}>{r}|…` arm) had
        # a reader and no writer (the October 27, 2026 sweep): the refused
        # court re-asked the same pact fourteen turns of fourteen.
        rest_refused_pair(initiator, ptype, world, target)
        event = {
            "type": "ai_ai_proposal_refused",
            "proposer": initiator,
            "recipient": target,
            "refused_by": target,
            "proposal_type": ptype,
            "turn": int(world.current_turn),
        }
        world.log_event(event)
        return event
    return None


_PACT_TYPES = ("defensive_alliance", "alliance")


def no_pact_with_the_coveted() -> bool:
    """Session G — the gate earned (DYNAMISM_SPEC.md §7a, November 11, 2026):
    a court swears no DEFENSIVE ALLIANCE or ALLIANCE with the court whose
    province its live acquire design covets, in either direction. Measured
    on the shipped tree before the rule: the cast Naples signed a defensive
    alliance with the Pope at turn 3 on both of her seeds (jena, wagram) and
    Hanover signed one with Hesse at turn 16 on marengo, one turn after
    Hesse's final demand — the ally clause then read the coveted province
    as not coveted, the design read SATISFIED and the crisis passed with the
    words "the want is won" (false). A NAP is untouched (the breach machinery
    prices it). Down: today's tree — the pact signs and the ambition sleeps."""
    return True


def pact_with_the_coveted(world, a: str, b: str) -> str:
    """The court among `a` and `b` whose LIVE acquire design covets a
    province of the other's house (`agendas.get_agenda_covets` — the active
    design's unmet targets; the holder's top overlord), or '' — the one
    read of the poll's gate and the road's guard. Two deck reads, a
    handful of provinces; '' with the seam down."""
    if not no_pact_with_the_coveted() or not a or not b or a == b:
        return ""
    from backend.game_logic.agendas import get_agenda_covets
    regions = getattr(world, "regions", {}) or {}
    for court, other in ((str(a), str(b)), (str(b), str(a))):
        for region_name in get_agenda_covets(court, world):
            region = regions.get(region_name)
            holder = str(getattr(region, "controller", "") or "") if region is not None else ""
            if holder and other in (holder, str(world._top_overlord(holder) or holder)):
                return court    # the holder itself, or the house it serves
    return ""


def a_client_swears_no_pact_of_its_own() -> bool:
    """Session G3 (DYNAMISM_SPEC.md §7c, November 11, 2026 — the user's
    "Rule on clients first", then "make best cal for game"): a client's
    foreign policy is its lord's. A client state signs no DEFENSIVE ALLIANCE
    and no ALLIANCE of its own — it goes to war when its lord does, and not
    otherwise. Measured before the rule, with France AI-run and with France
    played: the Kingdom of Italy signed a defensive alliance with the Pope
    through the court-to-court poll, the cast Naples marched on Rome, the
    pact pulled the Emperor's client into a war the Emperor was not in, and
    Naples stormed Milan and erased the kingdom — a treaty its lord never
    saw. Every court alike: an AI lord's clients are bound the same way. A
    non-aggression pact and open borders are untouched (no war follows
    them); the player's own proposals never pass here; a pact standing when
    a court becomes a client stands. Down: session G2's tree — a client
    signs what it likes and is dragged where its signature leads."""
    return True


def client_in_the_pair(world, a: str, b: str) -> str:
    """The court among `a` and `b` that answers to a lord (its row in
    `world.vassals` carries one), or '' — and '' where the two are of ONE
    house (a lord and its client, two clients of one lord: their bond is
    the vassalage itself, never a pact). The one read of the poll's gate
    and the road's guard; '' with the seam down."""
    if not a_client_swears_no_pact_of_its_own() or not a or not b or a == b:
        return ""
    vassals = getattr(world, "vassals", {}) or {}
    house_a = str(world._top_overlord(a) or a)
    house_b = str(world._top_overlord(b) or b)
    if house_a == house_b:
        return ""
    for court in (str(a), str(b)):
        row = vassals.get(court)
        if isinstance(row, dict) and str(row.get("lord") or ""):
            return court
    return ""


def _evaluate_ai_ai_proposal(nation_a: str, nation_b: str, world) -> Optional[Dict]:
    """The pair's proposal this turn, or None: the triggers below
    (`_evaluate_ai_ai_triggers`), then session G's gate — a pact (a
    defensive alliance or an alliance) is never proposed between a coveter
    and the coveted (`pact_with_the_coveted`); every other outcome passes
    through untouched."""
    proposal = _evaluate_ai_ai_triggers(nation_a, nation_b, world)
    if (proposal and str(proposal.get("type") or "") in _PACT_TYPES
            and pact_with_the_coveted(world, nation_a, nation_b)):
        return None
    # Session G3: and never to or from a client — its foreign policy is its
    # lord's (`client_in_the_pair`).
    if (proposal and str(proposal.get("type") or "") in _PACT_TYPES
            and client_in_the_pair(world, nation_a, nation_b)):
        return None
    return proposal


def _evaluate_ai_ai_triggers(nation_a: str, nation_b: str, world) -> Optional[Dict]:
    """Evaluate if two AI nations should propose to each other.

    Trigger conditions (per the spec):
    1. Both at WAR with France AND relation > -20 → DEFENSIVE_ALLIANCE
    2. One losing badly (war_score < -40) AND other at peace → NON_AGGRESSION
    3. Both at PEACE with France AND relation > +40 → upgrade treaty one step
    4. One gold < 200 AND other gold > 400 → trade deal (open_borders)
    """
    # R43: Per-pair cooldown for AI-AI proposals
    diplo_key = world._make_diplo_key(nation_a, nation_b)
    cooldowns = _get_cooldowns(world)
    if cooldowns.get(f"ai_ai|{diplo_key}", 0) > 0:
        return None

    player = getattr(world, 'player_nation', 'France')

    state_a_france = world.get_diplomatic_state(nation_a, player)
    state_b_france = world.get_diplomatic_state(nation_b, player)
    state_ab = world.get_diplomatic_state(nation_a, nation_b)

    diplo_key_ab = world._make_diplo_key(nation_a, nation_b)
    relation_ab = world.nation_relations.get(diplo_key_ab, 0)

    # ── Trigger 0 (AI-2, §4.2): intent-driven court-to-court asks ──
    # Deckless worlds skip both arms byte-identically (pin 18: every
    # court reads `indifferent`).
    from backend.game_logic.intent import get_nation_intent
    for proposer, target in ((nation_a, nation_b), (nation_b, nation_a)):
        view = get_nation_intent(proposer, world)
        if view.want_id is None or view.survival:
            continue
        # 0a — THE DESIGN ASK: the obstacle is the other court, and the
        # proposer stands at ask/buy. Court-to-court territorial
        # transfer by agreement lands with AI-4's settlements; in
        # Stage C the ask exists to be REFUSED — the §5 pin 8 record
        # and the fog-visible refusal event are the ladder's substrate.
        # Review fix: inside the refusal-dedupe window the ask would
        # resolve to nothing — skip it so the pair's OTHER triggers
        # (both-at-war-with-France alliance etc.) are not shadowed for
        # six turns per ask.
        _ask_rungs = (DESIGN_ASK_RUNGS if A_DESIGN_IS_ASKED_BEFORE_IT_IS_FOUGHT
                      else ("ask", "buy"))
        if (A_COURT_ASKS_BEFORE_IT_DEMANDS and view.price == "coerce"
                and view.against == target):
            # SF-LB-2: at `coerce` the court may only DEMAND once it has
            # asked and been refused twice — until then it still asks.
            from backend.game_logic.war_council import _ladder_climbed
            if not _ladder_climbed(world, proposer, target):
                _ask_rungs = tuple(_ask_rungs) + ("coerce",)
        if (a_court_at_fight_still_asks() and view.price == "fight"
                and view.against == target):
            # G2-ASK: the same law one rung higher. A court whose weight
            # carries it to `fight` before two refusals stand on the record
            # never passed through an asking rung — it sent no ask, its
            # ladder never climbed, and the council (which opens a crisis
            # only on a climbed ladder) left it "prepared to go as far as
            # war" for ever: the cast Naples before Rome, turn 2 to turn 37
            # of the played campaign. Until the ladder is climbed it asks.
            from backend.game_logic.war_council import _ladder_climbed
            if not _ladder_climbed(world, proposer, target):
                _ask_rungs = tuple(_ask_rungs) + ("fight",)
        if (view.against == target and view.price in _ask_rungs
                and not world.is_at_war(proposer, target)):
            recent = [e for e in get_refused_asks(world, proposer, target)
                      if e.get("type") == "design_ask"
                      and int(world.current_turn) - int(e.get("turn", 0))
                      < REFUSAL_DEDUPE_TURNS]
            # SF-LB-2c: the court still waits out its seeded dwell before
            # its FIRST ask — skipped like the dedupe window, so the pair's
            # other triggers are not shadowed while it waits.
            # T0-F (GR-41): the ordered pair's rest has a reader now — the
            # escalating type cooldown the refusal stamps (6/12/18) governs
            # beside the dedupe window, so a refused ask gets rarer. A
            # resting pair falls through to the pair's OTHER triggers, as
            # the dedupe window's skip does.
            if (not recent
                    and not design_ask_patience_holds(world, proposer, target)
                    and not (a_refused_ask_rests()
                             and _is_on_cooldown(proposer, "design_ask",
                                                 world, 0, recipient=target))):
                return {"type": "design_ask", "proposer": proposer,
                        "target": target}
        # 0b — THE ALIGNMENT ASK: a court at `align` courts the enemies
        # of its obstacle ("Vienna seeks a Russian guarantee"). The
        # target must itself be cold toward the obstacle, and the pact
        # must be new ground for the pair.
        if (view.price in ("align", "bandwagon") and view.against
                and view.against not in (target, player)
                and state_ab not in ("DEFENSIVE_ALLIANCE", "ALLIANCE")
                and relation_ab > -10):
            obstacle_key = world._make_diplo_key(target, view.against)
            target_cold = (world.is_at_war(target, view.against)
                           or int(world.nation_relations.get(
                               obstacle_key, 0) or 0) < 0)
            if target_cold:
                # The 0a dedupe skip, for its sibling (the October 27, 2026
                # sweep): a refused alignment ask inside the dedupe window
                # shadowed the pair's triggers 1-5 every turn thereafter -
                # the poll returned the same `defensive_alliance` and
                # resolved to nothing.
                if not alignment_ask_recent(world, proposer, target):
                    return {"type": "defensive_alliance", "proposer": proposer,
                            "target": target}

    # Trigger 1: Both at war with France, relation > -20 → DEFENSIVE_ALLIANCE
    if (state_a_france == "WAR" and state_b_france == "WAR"
            and relation_ab > -20
            and state_ab not in ("DEFENSIVE_ALLIANCE", "ALLIANCE")):
        return {"type": "defensive_alliance", "proposer": nation_a, "target": nation_b}

    # Trigger 2: One losing badly, other at peace → NON_AGGRESSION
    if state_a_france == "WAR" and state_b_france != "WAR":
        ws = _get_war_score_for_nation(nation_a, player, world)
        if ws < -40 and state_ab not in ("NON_AGGRESSION", "DEFENSIVE_ALLIANCE", "ALLIANCE"):
            return {"type": "non_aggression", "proposer": nation_a, "target": nation_b}
    if state_b_france == "WAR" and state_a_france != "WAR":
        ws = _get_war_score_for_nation(nation_b, player, world)
        if ws < -40 and state_ab not in ("NON_AGGRESSION", "DEFENSIVE_ALLIANCE", "ALLIANCE"):
            return {"type": "non_aggression", "proposer": nation_b, "target": nation_a}

    # Trigger 3: Both at peace, relation > +40 → upgrade one step
    if (state_a_france != "WAR" and state_b_france != "WAR"
            and relation_ab > 40):
        from backend.game_logic.diplomacy import _UPGRADE_ORDER
        if state_ab in _UPGRADE_ORDER:
            idx = _UPGRADE_ORDER.index(state_ab)
            if idx < len(_UPGRADE_ORDER) - 1:
                next_state = _UPGRADE_ORDER[idx + 1]
                return {"type": next_state.lower(), "proposer": nation_a, "target": nation_b}

    # Trigger 4: One gold < 200, other gold > 400 → open_borders
    gold_a = world.nation_gold.get(nation_a, 0)
    gold_b = world.nation_gold.get(nation_b, 0)
    if state_ab in ("PEACE", "WAR", "ARMISTICE"):
        if gold_a < 200 and gold_b > 400 and state_ab == "PEACE":
            return {"type": "open_borders", "proposer": nation_a, "target": nation_b}
        if gold_b < 200 and gold_a > 400 and state_ab == "PEACE":
            return {"type": "open_borders", "proposer": nation_b, "target": nation_a}

    # Trigger 5: Preemptive alliance — both threatened by France (N1)
    threat = int(getattr(world, 'threat_level', 0))
    if threat > 40:
        if (state_a_france != "WAR" and state_b_france != "WAR"
                and state_ab not in ("DEFENSIVE_ALLIANCE", "ALLIANCE")):
            # Both must have negative relation with France and not be friendly
            rel_a_france = world.nation_relations.get(
                world._make_diplo_key(nation_a, player), 0)
            rel_b_france = world.nation_relations.get(
                world._make_diplo_key(nation_b, player), 0)
            # Neither has NON_AGGRESSION+ with France
            has_pact_a = state_a_france in ("NON_AGGRESSION", "DEFENSIVE_ALLIANCE", "ALLIANCE")
            has_pact_b = state_b_france in ("NON_AGGRESSION", "DEFENSIVE_ALLIANCE", "ALLIANCE")
            if (rel_a_france < 0 and rel_b_france < 0
                    and not has_pact_a and not has_pact_b
                    and relation_ab > -10):
                return {"type": "defensive_alliance", "proposer": nation_a, "target": nation_b}
    # OCT27-D3 (S14i): the same pre-emptive alliance against an ECLIPSE
    # hegemon — two courts both cold to Austria find each other too.
    if (state_ab not in ("DEFENSIVE_ALLIANCE", "ALLIANCE") and relation_ab > -10
            and eclipse_menace_shared(world, nation_a, nation_b) is not None):
        return {"type": "defensive_alliance", "proposer": nation_a, "target": nation_b}

    return None


_PACT_STATES = ("NON_AGGRESSION", "DEFENSIVE_ALLIANCE", "ALLIANCE")


def menace_for(world, nation: str) -> int:
    """OCT27-D3 (ruled as recommended, S14i): the hegemony a court
    shelters from — the largest threat slot among the courts it holds
    negative relations with, France's slot always counted
    (`threat_by_target`). The 1805 boot is byte-identical (France leads every
    slot); in an Austria-eclipse world a court cold to Austria reads
    Austria's alarm. Read by P3's shelter rung. Down
    (`int(getattr(a[0], 'threat_level', 0))`): France's scalar alone."""
    slots = getattr(world, "threat_by_target", {}) or {}
    player = getattr(world, "player_nation", "France")
    best = int(slots.get(player, 0) or 0)
    for target, value in slots.items():
        if target in (nation, player):
            continue
        if int(world.nation_relations.get(world._make_diplo_key(nation, target), 0) or 0) < 0:
            best = max(best, int(value or 0))
    return best


def _shared_dislikes(world, a: str, b: str) -> List[str]:
    """The courts both `a` and `b` hold negative relations with (France
    first when it qualifies), each with a threat slot."""
    slots = getattr(world, "threat_by_target", {}) or {}
    player = getattr(world, "player_nation", "France")
    order = [player] + sorted(t for t in slots if t != player)
    out = []
    for target in order:
        if target in (a, b) or int(slots.get(target, 0) or 0) <= 0:
            continue
        if all(int(world.nation_relations.get(world._make_diplo_key(n, target), 0) or 0) < 0
               for n in (a, b)):
            out.append(target)
    return out


def eclipse_menace_shared(world, a: str, b: str) -> Optional[str]:
    """OCT27-D3 (S14i): AI-AI trigger 5's pre-emptive alliance against a
    hegemon OTHER than the player — the court with the largest slot over 40
    that both `a` and `b` hold negative relations with, neither is at war
    with and neither holds a pact with. France's own case stays the trigger's
    first branch, unchanged. Down (None): trigger 5 read France alone."""
    slots = getattr(world, "threat_by_target", {}) or {}
    player = getattr(world, "player_nation", "France")
    best, best_slot = None, 40
    for hegemon in _shared_dislikes(world, a, b):
        if hegemon == player:
            continue
        slot = int(slots.get(hegemon, 0) or 0)
        if slot <= best_slot:
            continue
        if any(world.get_diplomatic_state(n, hegemon) == "WAR"
               or world.get_diplomatic_state(n, hegemon) in _PACT_STATES for n in (a, b)):
            continue
        best, best_slot = hegemon, slot
    return best


def shared_menace_bonus(world, evaluator: str, other: str, ptype: str) -> int:
    """OCT27-D4 (ruled as recommended, S14i): two courts both cold to the
    hegemon find each other — a defensive alliance or non-aggression pact
    between them reads `+min(25, slot - 40)`, the slot being the largest
    threat slot among the courts BOTH hold negative relations with (France's
    when both are cold to France). The size is the recommendation's own.
    Down (0): the silent table — base 25 plus relation, a forty-turn run
    formed no court-to-court treaty.

    Read between NEIGHBOURS (`get_neighbouring_nations`) — the
    recommendation's own example, Sweden and Denmark, and the measured
    ruling under the delegation: unscoped, the term formed eleven defensive
    alliances in five turns with the Ottoman Empire as their hub (Sweden,
    Portugal, Saxony, Hanover, the Papal States), and Prussia's border war on
    Hanover became a war on Naples, the Ottomans and Portugal."""
    if ptype not in ("defensive_alliance", "non_aggression"):
        return 0
    if other not in (world.get_neighbouring_nations(evaluator) or ()):
        return 0
    slots = getattr(world, "threat_by_target", {}) or {}
    top = max((int(slots.get(t, 0) or 0) for t in _shared_dislikes(world, evaluator, other)),
              default=0)
    return int(max(0, min(25, top - 40)))


RIVALRY_STEP_COOLDOWN = 5   # the ratify cooldown's own five turns (world_state)


def rivalry_step_allowed(world, a: str, b: str) -> bool:
    """OCT27-D5 (ruled as recommended, S14i): trigger 2's opportunistic
    downgrade waits on the pair's existing `ai_ai|pair` cooldown — an allied
    pair walked ALLIANCE -> PEACE in four turns. Down (True): every turn."""
    key = f"ai_ai|{world._make_diplo_key(a, b)}"
    return int(_get_cooldowns(world).get(key, 0) or 0) <= 0


def note_rivalry_step(world, a: str, b: str) -> None:
    """OCT27-D5: after each downgrade step the pair rests the ratify
    cooldown's five turns. Down (None): no rest written."""
    cooldowns = _get_cooldowns(world)
    cooldowns[f"ai_ai|{world._make_diplo_key(a, b)}"] = RIVALRY_STEP_COOLDOWN
    _set_cooldowns(world, cooldowns)


def _ai_ai_acceptance(proposal: Dict, evaluator: str, other: str, world) -> int:
    """Simplified acceptance check for AI-AI proposals.

    Uses the same calculate_acceptance formula but with AI nations.
    """
    # Build a proposal dict compatible with calculate_acceptance.
    # July 2026 AI audit: the proposer must be the COUNTERPARTY from the
    # evaluator's perspective. The old proposal.get("proposer", other)
    # made the initiator-side check evaluate a SELF-PAIR (initiator vs
    # itself), which never scored >= 50 — the entire AI-AI treaty phase
    # was dead (zero AI-AI treaties ever ratified).
    acceptance_proposal = {
        "type": proposal["type"],
        "proposer_nation": other,
        "target_nation": evaluator,
        "sweeteners": [],
        "demands": [],
        "clauses": [],
    }
    result = calculate_acceptance(acceptance_proposal, world)
    # OCT27-D4 (S14i): the shared menace.
    return int(result["score"]) + int(
        shared_menace_bonus(world, evaluator, other, str(proposal.get("type") or "")))


    # _ratify_ai_ai_treaty removed (R107/R108) — unified into WorldState._ratify_treaty()


# ═══════════════════════════════════════════════════════════════
# SETTLEMENT OFFER PRODUCER (SC-5 reversal / Slice G1 commit 1)
# ═══════════════════════════════════════════════════════════════
#
# `process_settlement_offer_phase(world)` is the gameplay-natural
# producer that replaces the previous SC-5 defer-and-hide stance.
#
# Scope (this commit):
#   - Backend production only. Produced offers live in
#     `world.pending_settlement_dialogues`. No mailbox, notification,
#     dispatch, popup-queue, or Godot surface is touched in this
#     commit; commit 2 wires the UI promotion layer.
#   - Triggers for active multi-party (3+ participant) war_instances
#     where the player is a participant on one side and the opposing
#     side leader is an AI nation.
#   - Cooldown: `SETTLEMENT_OFFER_COOLDOWN_TURNS` turns per `war_id`
#     after the most recent offer, tracked in
#     `world.ai_settlement_cooldowns[war_id]` as the next-allowed turn.
#   - One-active-offer guard: skip if `pending_settlement_dialogues`
#     already carries an `incoming_settlement_offer` entry for the
#     same `war_id`.
#   - Stable offer identity: `offer_id="settlement_offer:{war_id}:
#     {turn}:{seq}"` where `seq` is a per-(war_id, turn) monotonic
#     counter derived from existing offers.
#   - Terms: `[{"type": "peace"}, {"type": "gold_indemnity", ...}]`
#     with a deterministic amount based on the war's age. Other clause
#     types (territory_cede, forced_alliance, dependency) are reserved
#     for SC-32 / Slice G2 follow-through where the producer can
#     reason about side_pressure_score and beneficial direction.
#
# Out of scope (commit 2 or later):
#   - Promotion into `dialogue_manager`, mailbox payloads, notifications,
#     dispatch events, popup-queue entries, Godot popup routing, Voice
#     Bible §16.1 incoming-offer voice families, `Request Revision`
#     counter/edit route, request-terms lifecycle.

SETTLEMENT_OFFER_COOLDOWN_TURNS = 5
SETTLEMENT_OFFER_MIN_WAR_DURATION_TURNS = 2
SETTLEMENT_OFFER_MULTI_PARTY_MIN_PARTICIPANTS = 3
SETTLEMENT_OFFER_BASE_GOLD_AMOUNT = 500
SETTLEMENT_OFFER_PER_DURATION_BONUS = 50
SETTLEMENT_OFFER_MAX_GOLD_AMOUNT = 2000
# EC-W4 "Peace with Teeth" (memo ECON_WAR_COUPLING_RESEARCH_2026_07_17 §3):
# indemnities price to the LOSER'S PURSE — Pressburg/Tilsit-style terms
# measured against the treasury, not a flat cap. The July-17 playtest saw
# Britain (+24 war score) demand 600g of a 61,000g French hoard (~1%).
# demand = min(base + duration + |war_score|×PER_SCORE + treasury×FRACTION,
#              treasury × MAX_FRACTION)
# The old flat SETTLEMENT_OFFER_MAX_GOLD_AMOUNT cap survives only as the
# fallback when the payer's treasury is unreadable. Sweep-tunable.
SETTLEMENT_OFFER_TREASURY_FRACTION = 0.15
SETTLEMENT_OFFER_MAX_TREASURY_FRACTION = 0.40
SETTLEMENT_OFFER_PER_WAR_SCORE = 40
# AUD-c (8.EVAL Batch Q, July 16 2026): the incoming multi-party settlement
# offer used to hard-code the indemnity direction (player ALWAYS pays), so a
# player who was clearly WINNING still got dunned for reparations. The offer is
# now war-score-aware. When the player leads the opposing leader by at least this
# band the losing AI offers CONCESSIONS (it pays the player); when the player
# trails by the band the player pays reparations (the historical framing); a war
# inside the band settles as a white peace (peace clause, no indemnity). Balance
# number (escalates to the gate).
SETTLEMENT_OFFER_DECISIVE_WAR_SCORE = 20

# ── FA-21 (FA slice 14 part 2b) — the bilateral channel reads the purse ──
#
# EC-W4 "Peace with Teeth" re-priced the MULTILATERAL settlement offer only.
# The bilateral P8 "Aggressive Dominance" arm kept `max(200, war_score * 5)`,
# which reads no treasury at all: measured on `fixture_t20_ambient.json`,
# Britain at +54 war score demanded 405 gold of a 17,487-gold France — 2.3%
# of the purse, against EC-W4's 6,233 on the identical state.
#
# TWO rules, and they MUST ship together: the builder's purse-scaled demand
# (`purse_scaled_indemnity`, read by `_build_proposal_terms`) and the
# reducer's purse floor (`_p8_purse_floor`). The first alone is a REGRESSION
# by construction, not by luck: `_reduce_p8_demands` halves exactly once and
# then falls to a flat token, so any built figure above twice the largest
# acceptable lump collapses to that token. Measured over the 40-turn ambient
# board (P8 fires 5 times, t15/17/24/31/38), the builder alone delivers 200
# on 5 of 5 where HEAD delivered 220/352/266/277/243 — strictly worse than
# the defect. Both together deliver exactly 15% of the payer's purse.


def purse_scaled_indemnity(world, payer: str, war_score: int,
                           war_age_turns: int, gold_mult: float = 1.0) -> int:
    """The EC-W4 amount, as ONE source both channels read.

    Extracted verbatim from `_settlement_offer_build_terms` so the bilateral
    P8 arm and the multilateral settlement offer cannot price the same peace
    two different ways.  At `gold_mult == 1.0` it is byte-identical to the
    body it replaces (verified over a 1,305-cell sweep of treasury × war
    score × age × payer direction, 0 mismatches).

    `gold_mult` (R115 hawk/dove) multiplies the FINAL `min(scaled, cap)`, and
    that placement is measured rather than chosen.  Multiplying `scaled`
    alone leaves the cap unmultiplied, so hawk and neutral collapse onto the
    same number wherever the cap binds — which is every poor payer and every
    rich one above war score ~60 — and the personality signal disappears in
    exactly the states this row is about.  Multiplying both terms is the
    SAME function as multiplying the result (`min(int(a·g), int(b·g)) ==
    int(min(a,b)·g)` for `g > 0`, `int` monotone), so there are only two
    candidates and one of them is wrong.

    ⚠ Recorded consequence: the effective ceiling becomes
    `treasury × MAX_TREASURY_FRACTION × gold_mult`, so a hawk may BUILD a
    demand of 60% of the purse, above EC-W4's own 0.40 cap.  It is a
    conscious widening of that cap on the bilateral channel only, and it
    never reaches the player — `_reduce_p8_demands` re-floors the delivered
    figure at `treasury × TREASURY_FRACTION` (15%) before the proposal is
    sent.  The widening is visible only to a direct unit call.
    """
    duration_bonus = max(0, int(war_age_turns)) * SETTLEMENT_OFFER_PER_DURATION_BONUS
    base_amount = SETTLEMENT_OFFER_BASE_GOLD_AMOUNT + duration_bonus
    if world is None:
        return int(min(SETTLEMENT_OFFER_MAX_GOLD_AMOUNT, base_amount) * gold_mult)
    payer_treasury = int(getattr(world, "nation_gold", {}).get(payer, 0) or 0)
    scaled = (base_amount
              + abs(int(war_score)) * SETTLEMENT_OFFER_PER_WAR_SCORE
              + int(payer_treasury * SETTLEMENT_OFFER_TREASURY_FRACTION))
    cap = int(payer_treasury * SETTLEMENT_OFFER_MAX_TREASURY_FRACTION)
    return max(0, int(min(scaled, cap) * gold_mult))


def pair_war_age(world, nation_a: str, nation_b: str) -> int:
    """How long THIS pair's war has run, in turns.

    `world.war_instances` is keyed by `war_id`, never by a diplo key — a
    lookup by `_make_diplo_key` returns nothing and silently prices every
    peace at age 0.  Resolution follows `diplomacy.get_side_war_score_for`:
    find the live instances both courts participate in on OPPOSITE sides,
    and take the OLDEST (a court in two live wars with the same enemy is
    priced on the older grievance — stated, because it is a choice).

    One coalition instance covers France against Austria AND Britain, so on
    the shipped board every court in `war_1` prices the same age.  Measured
    on the ambient board: 14 / 16 / 23 / 30 / 37 at the five P8 firings.
    """
    instances = getattr(world, "war_instances", None) or {}
    if not instances:
        return 0
    turn = int(getattr(world, "current_turn", 0) or 0)
    getter = getattr(world, "get_war_instances_by_participant", None)
    if callable(getter):
        b_ids = set(getter(nation_b) or [])
        candidates = [w for w in (getter(nation_a) or []) if w in b_ids]
    else:
        candidates = list(instances.keys())
    best = 0
    for wid in candidates:
        inst = instances.get(wid)
        if not isinstance(inst, dict) or inst.get("ended_turn") is not None:
            continue
        sides = inst.get("side_by_nation") or {}
        side_a, side_b = sides.get(nation_a), sides.get(nation_b)
        if not side_a or not side_b or side_a == side_b:
            continue
        best = max(best, turn - int(inst.get("created_turn") or turn))
    return max(0, best)


# SC-30 / Slice G1 — the Request Terms lifecycle. A player request is
# answered on the next AI diplomatic phase: GRANTED (the answering leader
# authors a real incoming offer through the normal producer path) unless
# the answering side is decisively winning, in which case the court
# REFUSES with voice and the request enters its own cooldown.
REQUEST_TERMS_COOLDOWN_TURNS = 5
REQUEST_TERMS_REFUSAL_WAR_SCORE = 30


def _settlement_offer_next_seq(
    pending: List[Dict],
    *,
    war_id: str,
    current_turn: int,
) -> int:
    """Per-(war_id, turn) monotonic counter for offer_id stability.

    The one-active-offer guard normally caps existing offers per war
    at 1, so `seq` is `1` in normal flow. The counter remains for
    audit-trail clarity and future producers (e.g. SC-32) that may
    legitimately re-author within the same turn after explicit
    cleanup.
    """
    seq = 1
    prefix = f"settlement_offer:{war_id}:{current_turn}:"
    for entry in pending:
        if not isinstance(entry, dict):
            continue
        if entry.get("type") != "incoming_settlement_offer":
            continue
        if str(entry.get("offer_id") or "").startswith(prefix):
            seq += 1
    return seq


# FA-S17-15 (slice 17, Phase 4): a court with a settlement offer already on
# the player's desk for a war does not also send a bilateral peace envoy for
# that same war (both envoys had come, as measured).

# SF-V5 (Score Finish Step 1, September 29, 2026): an AI court never sends a
# whole-war letter its own ratification refuses. Measured on the OP arm:
# Britain's letter covered Russia and Austria while each was in a TRUCE with
# every court on France's side, so the staged review hard-stopped on
# `no_direct_war_score_for_covered_enemy` and printed "Vilna is unbeaten" of
# a court that had signed a truce; three letters in six turns, each part of
# a 4–5-modal stack. Two rules at the ONE emitter: the letter covers only
# the opposing courts with a live WAR pair against the player's side (a
# truce is not a war to settle), and it is dry-run through the per-court
# scorer with the offering courts' consent (SR-2a's trio) — a package that
# would not carry is not sent.


def _settlement_offer_already_pending(
    pending: List[Dict],
    *,
    war_id: str,
) -> bool:
    """One-active-offer-per-war guard for unpromoted producer storage."""
    for entry in pending:
        if not isinstance(entry, dict):
            continue
        if entry.get("type") != "incoming_settlement_offer":
            continue
        if str(entry.get("war_id") or "") == war_id:
            return True
    return False


def _settlement_offer_already_promoted(world, *, war_id: str) -> bool:
    """One-active-offer-per-war guard for promoted mailbox entries."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return False
    candidates = []
    current = getattr(dm, "_current", None)
    if isinstance(current, dict):
        candidates.append(current)
    candidates.extend(
        item for item in (getattr(dm, "_queue", None) or [])
        if isinstance(item, dict)
    )
    for entry in candidates:
        if entry.get("type") != "incoming_settlement_offer":
            continue
        if str(entry.get("war_id") or "") == war_id:
            return True
    return False


def _settlement_offer_opposing_side_leader(
    war: Dict,
    *,
    player_side: str,
) -> Optional[str]:
    """Return the leader of the side NOT containing the player."""
    opposing_side = "defenders" if player_side == "attackers" else "attackers"
    leader_key = (
        "defender_leader" if opposing_side == "defenders" else "attacker_leader"
    )
    leader = war.get(leader_key)
    if not leader:
        return None
    return str(leader)


def _settlement_offer_build_terms(
    *,
    accepter: str,
    proposer_nation: str,
    war_age_turns: int,
    accepter_war_score: int = 0,
    world=None,
) -> List[Dict]:
    """Deterministic peace + (war-score-directed) gold_indemnity package.

    AI-4b (AI_INTENT_SPEC §4.4): the `player` parameter is renamed
    `accepter` — the offer's RECIPIENT, which on the classic incoming-offer
    path is the player and on the third-party path is the winning AI
    court. Nation-pair-general by construction.

    AUD-c: the indemnity DIRECTION follows the war score from the
    accepter's perspective against the opposing leader (`proposer_nation`):
    - accepter winning by >= the decisive band → the losing proposer pays
      the accepter (concession); the player finally sees a favourable offer.
    - accepter losing by >= the band → the accepter pays reparations (the
      historical "settle now, pay to end it" framing; unchanged).
    - inside the band → a white peace: the `peace` clause with no indemnity.
    The player can still reject or counter through the editor.

    PC-R3 (ruling I item 3) supersedes EC-W4's purse pricing: the AMOUNT is
    priced to the WAR (`war_priced_indemnity` — base + war-age +
    |war_score|×PER_SCORE, no treasury term, no purse cap), so a bankrupt
    payer is quoted the war's price, not a white peace. The ratifier moves
    `min(amount, chest)` at signing, and the letter says so wherever the
    chest is short (`settlement_offers.indemnity_chest_note`, T0-D GR-40).
    Without `world` (legacy direct calls) the purse-scaled sizing stands.
    """
    if accepter_war_score >= SETTLEMENT_OFFER_DECISIVE_WAR_SCORE:
        payer, payee = proposer_nation, accepter
    elif accepter_war_score <= -SETTLEMENT_OFFER_DECISIVE_WAR_SCORE:
        payer, payee = accepter, proposer_nation
    else:
        # An even war settles as a clean white peace (no indemnity clause).
        return [{"type": "peace"}]

    # PC-R3 (ruling I item 3): the indemnity is priced to the WAR, not the
    # purse — one source with the bilateral harsh arm (`war_priced_indemnity`;
    # FA-21's two-channel rule kept). Measured before: the ask on the rail
    # fell 2,543 → 363 as France fell 26 → 1 provinces.
    amount = int(war_priced_indemnity(
        world, payer, payee, accepter_war_score, war_age_turns)["lump"]) if world is not None \
        else int(purse_scaled_indemnity(world, payer, accepter_war_score, war_age_turns))

    terms: List[Dict] = [{"type": "peace"}]
    # PC-R3 (ruling I items 1–2): when the AI DICTATES (the player pays), the
    # letter carries the player's clause types by tier — the same producer
    # as the bilateral letter, in the table's dialect — priced by the
    # per-court scorer the player's drafts go through.
    if (world is not None and payer == accepter
            and accepter == getattr(world, "player_nation", None)):
        _score = -int(accepter_war_score)
        _tier = dictated_tier(world, proposer_nation, accepter, _score)
        # (the dictated clauses carry the lump, at this channel's war age)
        terms.extend(dictated_settlement_clauses(
            world, proposer_nation, accepter, int(_tier["tier"]), _score,
            war_age=int(war_age_turns)))
        # NA-6c §11.6-6 (the Normandy mirror) stands at EVERY tier of the
        # settlement letter: the decisive victor may erect a client out of
        # the player's soil (the tier adds the province and the stream
        # beside it; at Châtillon the carve is the tier's own).
        if not any(t.get("type") == "create_client" for t in terms):
            carve = _settlement_offer_carve_clause(
                world, player=accepter, proposer_nation=proposer_nation)
            if carve is not None:
                terms.append(carve)
        # FUN-2b (WHOLE, "both sides"): never a letter that takes every
        # province France holds — the rule would refuse it at the table.
        from backend.game_logic.land_price import trim_whole_terms
        return trim_whole_terms(world, accepter, terms)
    # The indemnity is the war's price whatever the payer's chest (PC-R3; the
    # EC-W4 rule that dropped it for an empty chest is retired — T0-D GR-40
    # corrected this comment, and the letter now names a short chest). The
    # history below is why control falls through to the carve gate rather
    # than returning. Returning here coupled a TERRITORIAL
    # clause to the payer's coin balance: the most decisively beaten France,
    # exactly the state §11.4 models with the Duchy of Normandy, was the one
    # state immune to being carved, and was offered gentler terms than a
    # solvent loser.
    if amount > 0 and not any(t.get("type") == "gold_indemnity" for t in terms):
        terms.append({
            "type": "gold_indemnity",
            "from": payer,
            "to": payee,
            "amount": int(amount),
        })

    # PC-R7 (ii) — GR5: the beaten court's letter TO THE PLAYER asks for the
    # compensation the player's own table may write — its design pointed
    # elsewhere, where its desire profile prizes territory (Austria's Eastern
    # Question; Russia's Gulf and Straits — Tilsit's free hand). The player
    # answers it as any clause (accept, revise, strike). The AI-to-AI suit
    # does not carry it: there the winner signs any suit past P1 unpriced, so
    # an ask would be granted free (`compensation.letter_compensation_ask`
    # is the seam the series attribution holds down).
    if (world is not None and payer == proposer_nation
            and accepter == getattr(world, "player_nation", None)):
        from backend.game_logic.compensation import letter_compensation_ask
        ask = letter_compensation_ask(world, writer=proposer_nation, payer=accepter)
        if ask is not None:
            terms.append(ask)

    # NA-6c §11.6-6 (the Normandy mirror): when the AI is the DECISIVE
    # victor, it may also erect a client state out of the player's soil —
    # the same clause, the same executor, the same UX the player uses to
    # erect the Duchy of Warsaw. GR5 is the whole point of this arm: a
    # carve must be something the player can SUFFER, not only inflict.
    #
    # Gated on the AI winning decisively (payer == accepter) so a carve
    # never rides an even peace, and on the shared eligibility predicate so
    # the AI can never propose soil it does not hold. The carve stays a
    # PLAYER-victim arm (the Normandy mirror): AI-AI carves are deferred
    # with their owner (§16.1-2 — the sealed-article partition texture).
    if (world is not None and payer == accepter
            and accepter == getattr(world, "player_nation", None)):
        carve = _settlement_offer_carve_clause(
            world, player=accepter, proposer_nation=proposer_nation)
        if carve is not None:
            terms.append(carve)
    return terms


def _settlement_offer_carve_clause(world, *, player: str,
                                   proposer_nation: str) -> Optional[Dict]:
    """The first client state ``proposer_nation`` may erect out of the
    PLAYER's soil, as a ready `create_client` clause — or None.

    Routes through the identical `evaluate_create_client_eligibility` the
    player's own authoring seam uses, so the two directions can never drift
    apart (GR5). Stamps the same denormalized display/pricing fields the
    player's add-verb stamps, so the incoming-offer surfaces render a real
    sentence rather than a bare template id.
    """
    catalogue = getattr(world, "formable_nations", None) or {}
    if not catalogue:
        return None
    from backend.game_logic.settlement_validation import (
        evaluate_create_client_eligibility,
    )
    from backend.game_logic.formations import (
        get_template, get_template_identity, template_provinces,
    )
    war_instance = _find_war_instance_for_pair(world, proposer_nation, player)
    if war_instance is None:
        return None
    for template_id in catalogue:
        eligibility = evaluate_create_client_eligibility(
            world, war_instance=war_instance, template_id=template_id,
            from_court=player, carver=proposer_nation,
        )
        if not eligibility.get("eligible"):
            continue
        template = get_template(world, template_id)
        identity = get_template_identity(template) or {}
        return {
            "type": "create_client",
            "from": player,
            "to": proposer_nation,
            "tag": template_id,
            "provinces": list(template_provinces(template)),
            "client_display_name": str(
                identity.get("display_name") or template_id),
        }
    return None


def _find_war_instance_for_pair(world, nation_a: str, nation_b: str) -> Optional[Dict]:
    """The live war instance placing ``nation_a`` and ``nation_b`` on
    opposite sides, or None."""
    for instance in (getattr(world, "war_instances", {}) or {}).values():
        if not isinstance(instance, dict):
            continue
        attackers = set(instance.get("attackers") or [])
        defenders = set(instance.get("defenders") or [])
        if ((nation_a in attackers and nation_b in defenders)
                or (nation_a in defenders and nation_b in attackers)):
            return instance
    return None


def _settlement_offer_eligible_for_war(
    world,
    war: Dict,
    *,
    player: str,
    current_turn: int,
) -> Optional[str]:
    """Return `None` when the war is eligible to produce an offer this
    turn, otherwise the refusal code (for telemetry / future
    instrumentation).
    """
    if war.get("ended_turn") is not None:
        return "war_archived"
    participants = list(war.get("active_participants") or [])
    if len(participants) < SETTLEMENT_OFFER_MULTI_PARTY_MIN_PARTICIPANTS:
        return "war_not_multi_party"
    if player not in participants:
        return "player_not_participant"
    side_by_nation = war.get("side_by_nation") or {}
    player_side = side_by_nation.get(player)
    if player_side not in ("attackers", "defenders"):
        return "player_side_unknown"
    opposing_side = "defenders" if player_side == "attackers" else "attackers"
    leader = _settlement_offer_opposing_side_leader(war, player_side=player_side)
    if not leader or leader == player:
        return "opposing_leader_unknown"
    if side_by_nation.get(leader) != opposing_side:
        return "opposing_leader_side_mismatch"
    covered_enemies = [
        nation
        for nation, side in side_by_nation.items()
        if side == opposing_side and nation != player
    ]
    if not covered_enemies:
        return "no_covered_enemy"
    if not _covered_at_war(
            world, war, player=player):
        return "no_covered_enemy_at_war"
    created_turn = int(war.get("created_turn") or current_turn)
    # The war-age floor's one reader (`settlement_war_age_start`; PR-D1d's
    # option (b), the pair's own reopening, was measured and not chosen).
    created_turn = max(created_turn, settlement_war_age_start(war, player=player))
    if current_turn - created_turn < SETTLEMENT_OFFER_MIN_WAR_DURATION_TURNS:
        return "war_too_young"
    cooldowns = getattr(world, "ai_settlement_cooldowns", None) or {}
    next_allowed = int(cooldowns.get(str(war.get("war_id") or "")) or 0)
    if current_turn < next_allowed:
        return "cooldown_active"
    pending = getattr(world, "pending_settlement_dialogues", None) or []
    if _settlement_offer_already_pending(pending, war_id=str(war.get("war_id") or "")):
        return "offer_already_pending"
    if _settlement_offer_already_promoted(world, war_id=str(war.get("war_id") or "")):
        return "offer_already_promoted"
    return None


def _covered_at_war(world, war: Dict, *, player: str) -> List[str]:
    """SF-V5: the opposing courts with at least one live WAR pair against a
    court on the player's side — ONE reader, `settlement_staging.
    covered_courts_at_war`, shared with the accept seam."""
    from backend.game_logic.settlement_staging import covered_courts_at_war
    return covered_courts_at_war(world, war, player=player)


def letter_consenting_courts(world, player: str, covered: List[str],
                             writer: str = "") -> List[str]:
    """PC-R4 — ruling E item 5 (the peace report §46, October 16, 2026): the
    AI's settlement letter is dry-run AS THE PLAYER'S is. Before, every
    covered court consented by fiat (`consenting_courts=covered`), so a
    letter carried whatever the table would have said; the player's own
    table is judged court by court. The courts that CONSENT to the letter
    are the writer (its own terms, FA-3), every covered court whose own AI
    would sue on its own account (`court_own_readiness(...)["sues"]`), and
    every court with NO STAKE in the war — under the stake floor or on a side
    whose ledger is empty (`settlement_baseline.stake_floor_consults`): the
    leader stipulates for the courts that did not fight (ruling C's mirror;
    HOI4's 5 %, Vic3's "no stake, no say"). A court with a stake that is
    neither suing nor the writer is scored on its row like the player's
    table scores it; where it refuses, the emitter leaves it its war
    (`courts_the_letter_carries`, PC-F50's idiom) rather than silencing the
    letter. The series attribution holds it down (`--seam backend.game_logic.
    ai_diplomacy:letter_consenting_courts=lambda w, p, c, writer="": list(c)`)."""
    out: List[str] = []
    if writer and writer in covered:
        out.append(str(writer))
    war = _find_war_instance_for_pair(world, str(covered[0]), player) if covered else None
    side_by_nation = (war or {}).get("side_by_nation") or {}
    for court in covered:
        if court in out:
            continue
        try:
            # PC-X66 (S14 part 3): her own readiness is no consent to a letter
            # that leaves her paymaster at war — the bond prices her row.
            from backend.game_logic.bond import consent_held
            if (court_own_readiness(world, str(court), player).get("sues")
                    and not consent_held(world, str(court), covered, player)):
                out.append(str(court))
                continue
        except Exception as exc:
            report(exc, "ai_diplomacy.letter_consenting_courts: court_own_readiness")
        if war is not None:
            try:
                from backend.game_logic.settlement_baseline import stake_floor_consults
                floor = stake_floor_consults(
                    world, war_id=str(war.get("war_id") or ""), war_instance=war,
                    accepting_side=str(side_by_nation.get(court) or ""), court=str(court),
                    settlement_terms=[])
                if floor.get("reason") in ("under_floor", "no_ledger"):
                    out.append(str(court))
            except Exception as exc:
                report(exc, "ai_diplomacy.letter_consenting_courts: stake_floor_consults")
    return out


def courts_the_letter_carries(world, war_id: str, war: Dict, *, player: str,
                              covered: List[str], terms: List[Dict], writer: str) -> List[str]:
    """PC-R4 (E item 5): the covered courts the letter can carry, read by the
    player's own per-court table — the consenting courts (`letter_consenting_
    courts`) and every other court whose row reaches the threshold. A court
    with a stake that refuses is LEFT ITS WAR, as a winning court is (PC-F50);
    the letter is never silenced by it. The writer always stays."""
    side_by_nation = war.get("side_by_nation") or {}
    player_side = side_by_nation.get(player)
    opposing_side = "defenders" if player_side == "attackers" else "attackers"
    consenting = letter_consenting_courts(world, player, list(covered), writer)
    try:
        from backend.game_logic.settlement_baseline import compute_per_court_acceptance
        view = compute_per_court_acceptance(
            world, war_id=str(war_id), war_instance=war, proposer_side=player_side,
            accepting_side=opposing_side, proposer_side_leader=player,
            covered_enemy_participants=list(covered), settlement_terms=list(terms),
            consenting_courts=list(consenting))
    except Exception as exc:
        report(exc, "ai_diplomacy.courts_the_letter_carries: compute_per_court_acceptance")
        return list(covered)
    holdouts = set(str(n) for n in (view.get("overall_acceptance") or {}).get("holdout_courts") or [])
    kept = [c for c in covered if c == writer or c in consenting or c not in holdouts]
    return kept


def letter_writer_and_score(world, war: Dict, *, player: str, covered: List[str],
                            leader: Optional[str]) -> tuple:
    """PC-R4 (E item 5) + PC-F63 (S13e part 3): WHO writes the side's
    settlement letter, and the war score its direction and price read.
    The writer is re-seated by CONTRIBUTION when the letter is written —
    the covered court with the largest material share of the side's war
    (`war_contribution.material_contribution_share`; ties keep the side's
    leader, then the coverage order) — Austria at 99 % of the Third
    Coalition's war writes it, not Britain at 1 %. The direction reads the
    WRITER's OWN pair with the player (F63: the letter read the stored side
    SUM, 47 ≥ 20, and made Britain pay 2,819 gold for Austria's defeat while
    the table read the mean, 17): the court that fought the war pays or is
    paid on its own account — the same per-court reading the table uses
    (E item 2). Returns `(writer, score_from_the_player's_chair)`. The
    series attribution holds it down (`--seam …:letter_writer_and_score=
    <the leader-or-coverage-leader and the side sum>`)."""
    from backend.game_logic.diplomacy import get_war_score_for
    from backend.game_logic.war_contribution import material_contribution_share
    covered = [str(n) for n in covered if n]
    if not covered:
        return (str(leader or ""), 0)
    side_by_nation = war.get("side_by_nation") or {}
    side = side_by_nation.get(covered[0]) or (
        "defenders" if side_by_nation.get(player) == "attackers" else "attackers")
    war_id = str(war.get("war_id") or "")
    shares = {}
    for court in covered:
        try:
            shares[court] = float(material_contribution_share(world, war_id, court, side))
        except Exception as exc:
            report(exc, "ai_diplomacy.letter_writer_and_score: material_contribution_share")
            shares[court] = 0.0
    best = max(shares.values()) if shares else 0.0
    top = [c for c in covered if shares.get(c, 0.0) >= best]
    if leader and leader in top:
        writer = str(leader)
    else:
        writer = top[0]
    return (writer, int(get_war_score_for(world, player, writer)))


def _letter_would_carry(world, war_id: str, war: Dict, *, player: str,
                        covered: List[str], terms: List[Dict],
                        writer: str = "") -> bool:
    """SF-V5: the ratifier's own reading of the letter before it is sent —
    the per-court table with the offering courts' consent (SR-2a's trio).
    True when the package carries (no hard stop, every court consenting or
    at the threshold); an unreadable table (a fixture without a scoreable
    war) is treated as carrying so no producer is silenced by a harness.
    PC-R4: the consent read is `letter_consenting_courts` — the player's
    own dry-run, not consent by fiat."""
    side_by_nation = war.get("side_by_nation") or {}
    player_side = side_by_nation.get(player)
    opposing_side = "defenders" if player_side == "attackers" else "attackers"
    try:
        from backend.game_logic.settlement_baseline import compute_per_court_acceptance
        view = compute_per_court_acceptance(
            world,
            war_id=str(war_id),
            war_instance=war,
            proposer_side=player_side,
            accepting_side=opposing_side,
            proposer_side_leader=player,
            covered_enemy_participants=list(covered),
            settlement_terms=list(terms),
            consenting_courts=letter_consenting_courts(world, player, list(covered), writer),
        )
    except Exception as exc:
        report(exc, "ai_diplomacy._letter_would_carry: import backend.game_logic.settlement_baseline")
        return True
    return bool((view.get("overall_acceptance") or {}).get("carries"))


def leave_a_winning_court_its_war(world, player: str, covered: List[str]) -> List[str]:
    """PC-F50 (the peace report Part V, M6; §46 E's coverage half): the
    league leader's letter never signs away a court that is WINNING its own
    pair with the player — Britain's letter covered a Prussia at +37 and
    ended her war for gold paid to Britain. A court at or past the decisive
    band from its own side keeps its war and is not on the letter — UNLESS
    the side as a whole dictates (the player decisively losing to the side,
    `sum_stored_side_score` at or past the band against him): a dictated
    peace is the winners' instrument (ruling I) and every court at war is
    on it. Pure read."""
    from backend.game_logic.diplomacy import get_war_score_for, sum_stored_side_score
    covered = [str(n) for n in covered if n]
    if len(covered) < 2:
        return covered
    side = int(sum_stored_side_score(world, player, covered))
    if side <= -SETTLEMENT_OFFER_DECISIVE_WAR_SCORE:
        return covered
    # PC-X66 (S14 part 3): the payer of a bond binding a covered court treats
    # with her — never left its war while she signs (Chaumont).
    from backend.game_logic.bond import letter_keeps_payers
    payers = set(letter_keeps_payers(world, covered, player))
    return [
        n for n in covered
        if n in payers
        or int(get_war_score_for(world, n, player) or 0) < SETTLEMENT_OFFER_DECISIVE_WAR_SCORE
    ]


def _emit_settlement_offer_for_war(
    world,
    war_id: str,
    war: Dict,
    *,
    player: str,
    current_turn: int,
    pending: List[Dict],
    cooldowns: Dict[str, int],
    requested_by_player: bool = False,
    mediator: str = "",
) -> Optional[Dict]:
    """Author one incoming settlement offer for an already-vetted war.

    Shared by the periodic producer scan, the SC-30 request-terms grant
    path, and the AI-5c mediation producer (Building Blocks: a granted
    request — or an arbiter's brokered terms — produces its offer
    through the SAME emission, tagged with provenance)."""
    side_by_nation = war.get("side_by_nation") or {}
    player_side = side_by_nation.get(player)
    opposing_side = "defenders" if player_side == "attackers" else "attackers"
    proposer_nation = _settlement_offer_opposing_side_leader(
        war, player_side=player_side,
    )
    covered_enemies = [
        nation
        for nation, side in side_by_nation.items()
        if side == opposing_side and nation != player
    ]
    # SF-V5: a truce is not a war to settle — the letter covers the
    # courts still at war with our side, and the senior covered court
    # writes it when the leader itself stands in a truce.
    at_war = set(_covered_at_war(world, war, player=player))
    covered_enemies = [n for n in covered_enemies if n in at_war]
    covered_enemies = leave_a_winning_court_its_war(world, player, covered_enemies)
    if not covered_enemies:
        return None
    _covered_before_the_table = list(covered_enemies)
    if proposer_nation not in covered_enemies:
        from backend.game_logic.settlement_staging import (
            accepting_leader_for_coverage,
        )
        proposer_nation = (accepting_leader_for_coverage(
            war, opposing_side, covered_enemies) or covered_enemies[0])
    war_age_turns = current_turn - int(war.get("created_turn") or current_turn)

    # PC-R4 (E item 5) + PC-F63: the WRITER is re-seated by contribution
    # when the letter is written, and the letter's direction and price read
    # the writer's OWN pair with the player — the per-court reading the
    # table itself uses — never the side's stored SUM (CA8-D2's read, which
    # made an unfought Britain pay for Austria's defeat).
    try:
        proposer_nation, player_war_score = letter_writer_and_score(
            world, war, player=player, covered=covered_enemies, leader=proposer_nation)
        player_war_score = int(player_war_score)
    except Exception as exc:
        report(exc, "ai_diplomacy._emit_settlement_offer_for_war: letter_writer_and_score")
        player_war_score = 0

    terms = _settlement_offer_build_terms(
        accepter=player,
        proposer_nation=proposer_nation,
        war_age_turns=war_age_turns,
        accepter_war_score=player_war_score,
        world=world,
    )
    # PC-R4 (E item 5): the letter covers the courts the player's own table
    # says would sign it; a court with a stake that refuses keeps its war.
    covered_enemies = courts_the_letter_carries(
        world, str(war_id), war, player=player, covered=covered_enemies,
        terms=list(terms), writer=str(proposer_nation))
    left_at_war = [n for n in _covered_before_the_table if n not in covered_enemies]
    if not covered_enemies:
        return None
    # SF-V5 / DD-1 Slice B: the letter is read by the ONE verdict before
    # it is sent — the settlement road's own eligibility gate for the
    # player's side FIRST (DD1-3 the one-on-one war, SFR-B1 the war
    # France does not lead: a letter France can neither accept nor
    # revise), then the per-court carry (`_letter_would_carry`). A
    # letter the table would refuse is never sent (no cooldown is
    # spent — the war is read again next turn); the refusal is named
    # in the telemetry line.
    from backend.game_logic.treaty import can_sign
    verdict = can_sign(world, {
        "type": "incoming_settlement_offer",
        "war_id": str(war_id),
        "proposer_nation": proposer_nation,
        "proposer_side": opposing_side,
        "accepting_side": player_side,
        "accepting_leader": player,
        "covered_enemy_participants": list(covered_enemies),
        "settlement_terms": terms,
    })
    if not verdict.ok:
        from backend.utils.debug import debug_print
        debug_print(f"[SETTLEMENT OFFER] {proposer_nation}'s letter on {war_id} "
                    f"withheld — {verdict.clause}: {verdict.message}")
        return None
    # PC-R4 (E item 5): the letter is dry-run as the player's table is — the
    # consent of the writer and of the courts that would sue on their own;
    # the rest on their rows; the stake floor covers the unfought.
    if not _letter_would_carry(world, str(war_id), war, player=player,
                               covered=list(covered_enemies), terms=list(terms),
                               writer=str(proposer_nation)):
        from backend.utils.debug import debug_print
        debug_print(f"[SETTLEMENT OFFER] {proposer_nation}'s letter on {war_id} "
                    f"withheld — the per-court table refuses it")
        return None
    seq = _settlement_offer_next_seq(
        pending, war_id=str(war_id), current_turn=current_turn,
    )
    offer_id = f"settlement_offer:{war_id}:{current_turn}:{seq}"

    offer = {
        "type": "incoming_settlement_offer",
        "dialogue_type": "incoming_settlement_offer",
        "offer_id": offer_id,
        "war_id": str(war_id),
        "proposer_nation": proposer_nation,
        "proposer_side": opposing_side,
        "accepting_side": player_side,
        "accepting_leader": player,
        "covered_enemy_participants": list(covered_enemies),
        "settlement_terms": terms,
        "turn_created": current_turn,
        # PC-R4: the courts the letter left their war (they would not sign).
        "left_at_war": list(left_at_war),
    }
    # PC-R3: a letter that dictates (the player pays) rides the instance's
    # offer history with its tier; its refusal ratchets the next.
    if player_war_score <= -SETTLEMENT_OFFER_DECISIVE_WAR_SCORE:
        _tier = dictated_tier(world, proposer_nation, player, -int(player_war_score))
        offer["dictated_tier"] = int(_tier["tier"])
        offer["dictated_label"] = str(_tier["label"])
        _bits = [t for t in terms if t.get("type") != "peace"]
        record_dictated_offer(
            world, proposer_nation, player, channel="settlement",
            tier=int(_tier["tier"]), summary=settlement_terms_words(world, _bits),
            ask_gold=sum(int(t.get("amount", 0) or 0) for t in terms
                         if t.get("type") == "gold_indemnity" and t.get("from") == player))
    if requested_by_player:
        offer["requested_by_player"] = True
    if mediator:
        # AI-5c (§12.5): the Arbiter's Offer — the terms arrive under a
        # third court's good offices, its interest NAMED (the Courier
        # contract). Display-only provenance; accept/decline/revise run
        # the identical machinery.
        offer["mediator"] = str(mediator)
        from backend.game_logic.agendas import get_active_agenda
        view = get_active_agenda(mediator, world)
        offer["mediator_interest"] = str(
            getattr(view, "title", "") or "the balance of Europe")
    pending.append(offer)
    cooldowns[str(war_id)] = current_turn + SETTLEMENT_OFFER_COOLDOWN_TURNS
    return offer


def _resolve_settlement_terms_requests(
    world,
    *,
    player: str,
    current_turn: int,
    pending: List[Dict],
    cooldowns: Dict[str, int],
) -> List[Dict]:
    """SC-30 / Slice G1 — answer open player terms requests.

    Runs BEFORE the periodic producer scan so a granted request cannot be
    swallowed by that scan's cooldown gate (the request has its own
    cooldown; the grant still writes the producer cooldown as usual).
    Every open request resolves OBSERVABLY this phase:

    - GRANT: the answering side is not decisively winning
      (`get_war_score_for(leader, player) < REQUEST_TERMS_REFUSAL_WAR_SCORE`)
      → a real incoming offer via `_emit_settlement_offer_for_war` with
      `requested_by_player` provenance; state -> "granted".
    - REFUSE: the winning court declines with voice (named diplomat /
      chancery — never anonymous) + a notification + a campaign-log
      event; state -> "refused" with `REQUEST_TERMS_COOLDOWN_TURNS`.
    - LAPSE: the war archived / lost its multi-party shape since the ask
      → state -> "refused" with reason "war_changed", a Talleyrand lapse
      notice, and NO cooldown (the war itself moved on).

    Returns the granted offers (already appended to `pending`).
    """
    requests = getattr(world, "settlement_terms_requests", None)
    if not isinstance(requests, dict) or not requests:
        return []
    from backend.game_logic.diplomacy import get_war_score_for
    from backend.game_logic.diplomatic_templates import (
        resolve_named_diplomat,
        resolve_settlement_voice_line,
    )
    from backend.notifications import (
        NotificationPriority,
        SETTLEMENT_TERMS_REQUEST_RESULT,
        create_notification,
    )

    war_instances = getattr(world, "war_instances", None) or {}
    granted: List[Dict] = []
    for war_id in sorted(requests.keys()):
        entry = requests.get(war_id)
        if not isinstance(entry, dict) or entry.get("status") != "requested":
            continue
        war = war_instances.get(war_id)
        structural = (
            _settlement_offer_eligible_for_war(
                world, war, player=player, current_turn=current_turn,
            )
            if isinstance(war, dict)
            else "war_archived"
        )
        war_label = _settlement_request_war_label(war, war_id, player=player, world=world)
        leader = str(entry.get("answering_leader") or "")
        if structural in (None, "cooldown_active", "war_too_young") and (
            _settlement_offer_already_pending(pending, war_id=str(war_id))
            or _settlement_offer_already_promoted(world, war_id=str(war_id))
        ):
            # An offer surfaced between the ask and the answer (the
            # eligibility function's first-refusal-wins ordering can mask
            # this behind `cooldown_active`) — never double-produce.
            structural = "offer_already_pending"
        # SR-1d: re-checked at answer time — a league that was spent when
        # the player asked and is not now (the board moved) declines, with
        # the same clock the button showed, and the request cools down.
        _gate = (league_offer_gate(world, war, player=player)
                 if structural in (None, "cooldown_active", "war_too_young")
                 and isinstance(war, dict) else None)
        if _gate is not None:
            entry["status"] = "refused"
            entry["resolved_turn"] = int(current_turn)
            entry["resolve_reason"] = str(_gate.get("reason") or "league_not_spent")
            entry["cooldown_until_turn"] = int(
                current_turn + REQUEST_TERMS_COOLDOWN_TURNS
            )
            world.notifications.add(create_notification(
                notification_type=SETTLEMENT_TERMS_REQUEST_RESULT,
                priority=NotificationPriority.NORMAL,
                title=f"Terms refused by {_gate['leader']}",
                message=league_offer_gate_display(world, _gate),
                turn_created=int(current_turn),
                details={
                    "war_id": str(war_id),
                    "result": "refused",
                    "resolve_reason": str(_gate.get("reason") or "league_not_spent"),
                },
            ))
            if hasattr(world, "log_event"):
                world.log_event({
                    "type": "settlement_terms_request_refused",
                    "nation": player,
                    "war_id": str(war_id),
                    "war_label": war_label,
                    "answering_leader": str(_gate["leader"]),
                    "turn": int(current_turn),
                })
            continue
        if structural in (None, "cooldown_active", "war_too_young"):
            # Structurally answerable. `cooldown_active` is the producer's
            # periodic clock — a direct request bypasses it by design; the
            # request's own cooldown gated the click. `war_too_young` was
            # already gated at click time and only shrinks.
            # Close-out review [A-F4]: this refusal read the LEADER PAIR
            # while the periodic producer on the same war prices the whole
            # side — so Britain could refuse "the winning court declines"
            # while the producer's next offer paid France an indemnity.
            # One mouth: the refusal reads the same war-level stored sum,
            # oriented from the OPPOSING side's perspective.
            score = 0
            if leader and isinstance(war, dict):
                side_by_nation = war.get("side_by_nation") or {}
                player_side = side_by_nation.get(player)
                their_members = [
                    n for n, s in side_by_nation.items()
                    if s and player_side and s != player_side and n != player
                ]
                if len(their_members) > 1:
                    score = int(sum_stored_side_score(
                        world, leader,
                        [n for n in side_by_nation
                         if side_by_nation.get(n) == player_side]))
                else:
                    score = int(get_war_score_for(world, leader, player))
            elif leader:
                score = int(get_war_score_for(world, leader, player))
            if score >= REQUEST_TERMS_REFUSAL_WAR_SCORE:
                entry["status"] = "refused"
                entry["resolved_turn"] = int(current_turn)
                entry["resolve_reason"] = "winning_side_refuses"
                entry["cooldown_until_turn"] = int(
                    current_turn + REQUEST_TERMS_COOLDOWN_TURNS
                )
                # A court that refuses to name terms does not spontaneously
                # offer them the same phase — the refusal quiets the
                # periodic producer for the same window.
                cooldowns[str(war_id)] = int(
                    current_turn + SETTLEMENT_OFFER_COOLDOWN_TURNS
                )
                speaker = resolve_named_diplomat("envoy", leader, world)
                line = resolve_settlement_voice_line(
                    "settlement_request_terms_refused_court",
                    speaker=speaker, court=leader,
                )
                world.notifications.add(create_notification(
                    notification_type=SETTLEMENT_TERMS_REQUEST_RESULT,
                    priority=NotificationPriority.NORMAL,
                    title=f"Terms refused by {leader}",
                    message=line,
                    turn_created=int(current_turn),
                    details={
                        "war_id": str(war_id),
                        "result": "refused",
                        "resolve_reason": "winning_side_refuses",
                    },
                ))
                if hasattr(world, "log_event"):
                    world.log_event({
                        "type": "settlement_terms_request_refused",
                        "nation": player,
                        "war_id": str(war_id),
                        "war_label": war_label,
                        "answering_leader": leader,
                        "turn": int(current_turn),
                    })
                continue
            offer = _emit_settlement_offer_for_war(
                world, str(war_id), war,
                player=player, current_turn=current_turn,
                pending=pending, cooldowns=cooldowns,
                requested_by_player=True,
            )
            if offer is None:
                # SF-V5: no letter the table would carry can be written —
                # the request lapses with its reason rather than "granting"
                # terms that never arrive, and the player is TOLD (a lapse
                # nobody announces is the silent loss the row was filed for).
                entry["status"] = "refused"
                entry["resolved_turn"] = int(current_turn)
                entry["resolve_reason"] = "no_ratifiable_terms"
                entry["cooldown_until_turn"] = int(
                    current_turn + REQUEST_TERMS_COOLDOWN_TURNS
                )
                who = leader or "the enemy court"
                world.notifications.add(create_notification(
                    notification_type=SETTLEMENT_TERMS_REQUEST_RESULT,
                    priority=NotificationPriority.NORMAL,
                    title=f"No terms from {who}",
                    message=(f"{who}'s envoy can write no terms its own court "
                             f"would sign this turn — the request lapses. Ask "
                             f"again when the field has moved."),
                    turn_created=int(current_turn),
                    details={
                        "war_id": str(war_id),
                        "result": "refused",
                        "resolve_reason": "no_ratifiable_terms",
                    },
                ))
                if hasattr(world, "log_event"):
                    world.log_event({
                        "type": "settlement_terms_request_refused",
                        "nation": player,
                        "war_id": str(war_id),
                        "war_label": war_label,
                        "answering_leader": who,
                        "resolve_reason": "no_ratifiable_terms",
                        "turn": int(current_turn),
                    })
                continue
            entry["status"] = "granted"
            entry["resolved_turn"] = int(current_turn)
            entry["resolve_reason"] = "terms_granted"
            entry["cooldown_until_turn"] = int(
                current_turn + REQUEST_TERMS_COOLDOWN_TURNS
            )
            granted.append(offer)
            if hasattr(world, "log_event"):
                world.log_event({
                    "type": "settlement_terms_request_granted",
                    "nation": player,
                    "war_id": str(war_id),
                    "war_label": war_label,
                    "answering_leader": leader,
                    "turn": int(current_turn),
                })
        elif structural in ("offer_already_pending", "offer_already_promoted"):
            # An offer surfaced between the ask and the answer — the
            # request is trivially satisfied; the player reviews THAT.
            entry["status"] = "granted"
            entry["resolved_turn"] = int(current_turn)
            entry["resolve_reason"] = "offer_already_available"
            entry["cooldown_until_turn"] = int(
                current_turn + REQUEST_TERMS_COOLDOWN_TURNS
            )
        else:
            # The war archived or lost its answerable shape since the ask.
            entry["status"] = "refused"
            entry["resolved_turn"] = int(current_turn)
            entry["resolve_reason"] = "war_changed"
            entry["cooldown_until_turn"] = int(current_turn)
            lapse = resolve_settlement_voice_line(
                "settlement_request_terms_lapsed_talleyrand",
                war_label=war_label,
            )
            world.notifications.add(create_notification(
                notification_type=SETTLEMENT_TERMS_REQUEST_RESULT,
                priority=NotificationPriority.NORMAL,
                title="Request for terms lapsed",
                message=lapse,
                turn_created=int(current_turn),
                details={
                    "war_id": str(war_id),
                    "result": "refused",
                    "resolve_reason": "war_changed",
                },
            ))
    return granted


def _settlement_request_war_label(war, war_id: str, *, player: str = None,
                                  world=None) -> str:
    # PC-R7 (i) — ruling J (S13e part 4): with a `world` the label leads with
    # the war's STAKE ("the War for Bohemia — France + Bavaria against
    # Britain + Austria + Russia"); the sides follow as WHO. Never the pair
    # as the name.
    if world is not None and isinstance(war, dict) and war_id:
        from backend.game_logic.war_title import war_title
        rec = war_title(world, war_id, chair=player or getattr(world, "player_nation", "France"))
        sides = _settlement_request_war_label(war, war_id, player=player)
        if rec.get("title") and sides and " vs " in sides:
            ours, theirs = sides.split(" vs ", 1)
            return f"the {rec['title']} — {ours} against {theirs}"
        if rec.get("title"):
            return f"the {rec['title']}"
    # PR-2: this label reaches the settlement rail verbatim — measured,
    # "Settlement of France + Spain + Holland + Bavaria + KingdomOfItaly
    # vs Britain + Austria + Russia".
    #
    # SR-2a (AAR-27, September 26, 2026): with `player` given, the label
    # names the courts still AT WAR — a court that signed a peace or holds a
    # truce with the player has left the table (measured: the Request Terms
    # message named Austria four turns after its peace and Russia while it
    # stood in armistice). The player's side is the player plus every ally
    # still holding a `war` pair with a court that is still at war with the
    # player; the other side is every court whose pair with the player is
    # `war`. A bare roster dict (no pair record, no player) keeps the full
    # join, player side first.
    from backend.display_names import display_nation
    if isinstance(war, dict):
        attackers_raw = [str(n) for n in (war.get("attackers") or [])]
        defenders_raw = [str(n) for n in (war.get("defenders") or [])]
        side_by_nation = war.get("side_by_nation") or {}
        meta = war.get("diplo_key_meta") or {}
        player = str(player or "")
        our_side = side_by_nation.get(player) if player else None
        if our_side in ("attackers", "defenders") and meta:
            ours_raw = attackers_raw if our_side == "attackers" else defenders_raw
            theirs_raw = defenders_raw if our_side == "attackers" else attackers_raw

            def _pair_is_war(a: str, b: str) -> bool:
                key = "|".join(sorted((a, b)))
                return str((meta.get(key) or {}).get("pair_status") or "") == "war"

            theirs = [n for n in theirs_raw if _pair_is_war(player, n)]
            ours = [player] + [
                n for n in ours_raw
                if n != player and any(_pair_is_war(n, t) for t in theirs)
            ]
            if ours and theirs:
                return (
                    f"{' + '.join(display_nation(n) for n in ours)} vs "
                    f"{' + '.join(display_nation(n) for n in theirs)}"
                )
        attackers = [display_nation(n) for n in attackers_raw]
        defenders = [display_nation(n) for n in defenders_raw]
        if attackers and defenders:
            return f"{' + '.join(attackers)} vs {' + '.join(defenders)}"
    return str(war_id) or "the war"


def process_settlement_offer_phase(world) -> List[Dict]:
    """Produce AI-originated incoming settlement offers for the player.

    Runs once per turn from the AI diplomatic phase. Returns the list
    of offers appended to `world.pending_settlement_dialogues` this
    tick (may be empty). The handler
    `handle_incoming_settlement_offer_action(...)` in
    `settlement_preview.py` is the package-preserving consumer; the
    UI promotion layer that surfaces these offers in
    `dialogue_manager` lands in commit 2 of the SC-5 reversal.
    SC-30 / Slice G1: open player terms requests are answered FIRST
    (grant / refuse / lapse — see `_resolve_settlement_terms_requests`).
    """
    player = getattr(world, "player_nation", "France")
    current_turn = int(getattr(world, "current_turn", 0))
    war_instances = getattr(world, "war_instances", None) or {}

    # Defensive: ensure the storage attributes exist on legacy saves.
    pending = getattr(world, "pending_settlement_dialogues", None)
    if pending is None:
        pending = []
        world.pending_settlement_dialogues = pending
    cooldowns = getattr(world, "ai_settlement_cooldowns", None)
    if cooldowns is None:
        cooldowns = {}
        world.ai_settlement_cooldowns = cooldowns

    produced: List[Dict] = []
    produced.extend(_resolve_settlement_terms_requests(
        world,
        player=player,
        current_turn=current_turn,
        pending=pending,
        cooldowns=cooldowns,
    ))
    if not war_instances:
        return produced

    # Deterministic iteration order so tests can pin offer_id sequence.
    for war_id in sorted(war_instances.keys()):
        war = war_instances[war_id]
        if not isinstance(war, dict):
            continue

        refusal = _settlement_offer_eligible_for_war(
            world, war, player=player, current_turn=current_turn,
        )
        if refusal is not None:
            continue
        # SR-1d: the league treats when spent — its leader names terms only
        # once it could break ranks by P1's own clause; and never in the
        # same breath as a covered member's own envoy for this war.
        if league_offer_gate(world, war, player=player) is not None:
            continue
        if THE_LEAGUE_TREATS_WHEN_SPENT and _covered_members_envoy_pending(
                world, war, player=player):
            continue

        offer = _emit_settlement_offer_for_war(
            world, str(war_id), war,
            player=player, current_turn=current_turn,
            pending=pending, cooldowns=cooldowns,
        )
        if offer is not None:
            produced.append(offer)

    return produced


# ═══════════════════════════════════════════════════════════════
# AI-5c — THE ARBITER'S OFFER (AI_INTENT_SPEC §12.5, Stage E)
# ═══════════════════════════════════════════════════════════════

def _find_mediator(world, war: Dict, player: str) -> str:
    """A non-belligerent MAJOR with a live contain/arbiter design, outside
    the war, not a vassal, its mediation cooldown clear. Deterministic:
    first eligible in name order. Empty string when nobody qualifies —
    which is every ambient 1805 boot state, since all three contain-class
    courts open the campaign as belligerents.

    LIVE participants only: a court that separate-peaced OUT of this war
    (exited_turn stamped) is precisely the historical mediator — Tilsit
    Russia offering its offices over the residual war. Its general
    non-belligerency is still enforced below."""
    from backend.game_logic.agendas import _has_belligerency, get_active_agenda
    meta_map = war.get("participant_meta") or {}
    exited = {n for n, meta in meta_map.items()
              if isinstance(meta, dict) and meta.get("exited_turn")}
    participants = set((war.get("side_by_nation") or {}).keys())
    for nation, meta in meta_map.items():
        if isinstance(meta, dict) and meta.get("side"):
            participants.add(nation)
    participants -= exited
    vassals = getattr(world, "vassals", {}) or {}
    cooldowns = _get_cooldowns(world)
    for nation in sorted(world.get_active_nations()):
        if nation == player or nation in participants or nation in vassals:
            continue
        if world.get_power_tier(nation) != "major":
            continue
        view = get_active_agenda(nation, world)
        if view is None or view.survival or view.type != "contain_hegemon":
            continue
        if _has_belligerency(world, nation):
            continue  # an armistice is a paused war, not neutrality
        if cooldowns.get(f"{nation}|mediation", 0) > 0:
            continue
        return nation
    return ""


def process_mediation_offers(world) -> List[Dict]:
    """AI-5c §12.5 — armed mediation: a non-belligerent contain/arbiter
    major offers to mediate a FRENCH war above the exhaustion floor. The
    brokered terms ride the EXISTING incoming-settlement machinery
    (`_emit_settlement_offer_for_war` with mediator provenance) — accept
    opens the same settlement review, credited; refusal writes the pin-8
    refusal record the mediator's own intent weight then reads (derived
    consequence only: no new threat namespace, no auto-join). Russia's
    1806 feelers; Metternich's armed mediation of 1813.

    ELIGIBILITY (review fix — the P1 that made the first cut dead code):
    the standard producer runs FIRST each turn and emits for every fully
    eligible war, stamping the per-war clock — so a gate requiring full
    standard eligibility could never fire in production, and would have
    aimed the arbiter at exactly the wars the belligerents were about to
    settle THEMSELVES. Mediation is for the wars they won't: the
    structural arms of `_settlement_offer_eligible_for_war` must hold
    (live, multi-party, player participant, leaders known — the accept
    path's own preconditions), but the per-war producer CLOCK is
    transparent to the arbiter (`cooldown_active` passes; a pending or
    promoted offer still blocks — one live offer per war, re-checked
    explicitly because the eligibility's first-refusal-wins ordering
    masks pending behind the clock, the SC-30 idiom). In play: the
    belligerent's own courier is spent, the war grinds on, the arbiter
    steps in — Prague 1813. Bilateral French wars stay unmediatable in
    v1 (the multi-party arm is a real bound, recorded in §18 — they
    settle on the treaty layer, which the mediated review cannot stage);
    that bound joins AI-vs-AI mediation at the exit review.

    At most ONE mediation world-wide per turn; the mediator's cooldown is
    set at ISSUE (lapse-safe, the NA-5 idiom).
    """
    player = getattr(world, "player_nation", "France")
    current_turn = int(getattr(world, "current_turn", 0))
    war_instances = getattr(world, "war_instances", None) or {}
    if not war_instances:
        return []
    if not (getattr(world, "agendas", {}) or {}):
        return []  # deckless worlds have no arbiters (pin 18)
    pending = getattr(world, "pending_settlement_dialogues", None)
    if pending is None:
        pending = []
        world.pending_settlement_dialogues = pending
    cooldowns = getattr(world, "ai_settlement_cooldowns", None)
    if cooldowns is None:
        cooldowns = {}
        world.ai_settlement_cooldowns = cooldowns

    exhaustion = getattr(world, "war_exhaustion", {}) or {}
    produced: List[Dict] = []
    for war_id in sorted(war_instances.keys()):
        war = war_instances[war_id]
        if not isinstance(war, dict):
            continue
        refusal = _settlement_offer_eligible_for_war(
            world, war, player=player, current_turn=current_turn,
        )
        if refusal not in (None, "cooldown_active"):
            continue  # a structural refusal binds the arbiter too
        if (_settlement_offer_already_pending(pending, war_id=str(war_id))
                or _settlement_offer_already_promoted(
                    world, war_id=str(war_id))):
            continue  # one live offer per war, whoever carried it
        side_by_nation = war.get("side_by_nation") or {}
        leader = _settlement_offer_opposing_side_leader(
            war, player_side=side_by_nation.get(player))
        weariest = max(int(exhaustion.get(player, 0) or 0),
                       int(exhaustion.get(leader, 0) or 0) if leader else 0)
        if weariest < MEDIATION_WE_FLOOR:
            continue  # nobody is bleeding enough to want offices
        mediator = _find_mediator(world, war, player)
        if not mediator:
            continue
        proposal_cooldowns = _get_cooldowns(world)
        proposal_cooldowns[f"{mediator}|mediation"] = int(
            MEDIATION_COOLDOWN_TURNS)
        _set_cooldowns(world, proposal_cooldowns)
        offer = _emit_settlement_offer_for_war(
            world, str(war_id), war,
            player=player, current_turn=current_turn,
            pending=pending, cooldowns=cooldowns,
            mediator=mediator,
        )
        if offer is not None:
            produced.append(offer)
        break  # one arbiter speaks at a time, world-wide
    return produced


def _ambassador_of(nation: str) -> str:
    """RR3-X3 (SFR-D14 (v)'s sibling): an envoy with no name is "the Italian
    ambassador", never the tag spliced in ("the KingdomOfItaly ambassador")."""
    from backend.display_names import nation_office
    return nation_office(nation, "ambassador")
