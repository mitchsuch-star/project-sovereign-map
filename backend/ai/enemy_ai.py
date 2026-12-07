"""
Enemy AI System for Project Sovereign

Provides decision-making for enemy nations during their turn phase.
Uses the SAME executor as player commands - enemies are real generals
with the same combat modifiers, same abilities, same rules.

The only difference: enemies don't use the disobedience system
(they're AI, they do what they decide).

Design principles:
- Priority-based decision tree
- Personality-driven behavior (aggressive vs cautious)
- Same building blocks as player (attack, move, fortify, drill, etc.)
- No special enemy combat logic - same executor handles everything

FUTURE IMPROVEMENTS (tied to ROADMAP.md):
- Alliance Coordination: Britain/Prussia share intel and coordinate
  → Phase 8 (Diplomacy: Alliances, Coalition Trigger)
  Partial: P4.75/P4.77 cross-nation support already works (Session 63)
- Strategic Objectives: AI picks high-level goals ("Capture Belgium", "Defend Capital")
  → Phase 8.5 (National Goals) + 1805 (AI Enhancements for Scale)
- Nation-Level Strategy Layer: Allocate resources between defense and offense
  → 1805 (AP Scaling, Tiered Nation AI)
- Flanking Coordination: Multiple marshals deliberately attack same target
  → Post-EA (Advanced AI). Partial: P4.6 coordinated attack setup (Session 63)
- Round-Robin Action Distribution: Spread actions among marshals
  → 1805 (AP Scaling section: "tiered actions for idle marshals")
  Partial: _marshals_done_this_turn prevents monopolization
- Retreat Awareness: AI uses retreat strategically to reposition
  → Post-EA (Advanced AI)

IMPLEMENTED:
- P0 Engagement Check: When engaged with enemy in same region, AI MUST:
  - ATTACK if ratio >= threshold (good odds)
  - RETREAT if ratio < threshold (bad odds, has escape route)
  - WAIT if no retreat possible (stuck)
  - UNFORTIFY if fortified (can't attack while fortified)
  - Never fortify/drill/stance-change while engaged!
- Drill Safety: Can't drill with enemy in same region OR adjacent
- Cautious Fallback Movement: When threatened, cautious marshals move toward
  friendly territory or allies for mutual support
- Smart Retreat: Retreat destination prefers region closer to capital
- Controlled Randomness: Personality-weighted mood variance on attack thresholds
  - Aggressive: ±15% variance (Blucher might be cautious OR reckless)
  - Cautious: ±10% variance (Wellington usually careful, occasionally bold)
  - Others: ±12% variance
  - Tests use seeded random for determinism
"""

import contextlib
import random
from contextvars import ContextVar
from typing import Dict, List, Optional, Tuple
from backend.models.world_state import (
    WorldState,
    INFANTRY_RECRUIT_AMOUNT, CAVALRY_RECRUIT_AMOUNT, ARTILLERY_RECRUIT_AMOUNT,
    INFANTRY_RECRUIT_GOLD_COST_BASE, CAVALRY_RECRUIT_GOLD_COST_BASE, ARTILLERY_RECRUIT_GOLD_COST_BASE,
    MAX_CAVALRY_POOL,
    gun_park_is_full,
)
from backend.models.marshal import Marshal, Stance
from backend.game_logic import withdrawal

# Bug fix history archived to docs/archive/ENEMY_AI_BUG_HISTORY.md (Session 11)

# Debug flag - enable with AI_DEBUG=1 env var for detailed AI decision logging
import os as _os  # noqa: E402
from backend.errors import report


def _fires_from_a_sanctuary(world, marshal, target_nation) -> str:
    """Session G4: the executor's own predicate (lazy — the executor imports
    this module's siblings)."""
    from backend.commands.combat_executor import fires_from_a_sanctuary
    return fires_from_a_sanctuary(world, marshal, target_nation)
AI_DEBUG = _os.environ.get("AI_DEBUG", "").lower() in ("1", "true", "yes")

# AI strategic scoring (Phase 5): every successful action of the AI's own
# deciding is scored (`calculate_ai_strategic_score`) and its bonuses applied.

# HC-4b "The Admiralty's bill" (gate §5b): naval_expedition /
# naval_diversion bill at the `world._action_costs` table price (2 / 1)
# against the AI's 2-AP admin budget, and the expedition rung is
# affordability-gated at that price — the parity the dead table entry
# always intended (the player's expedition costs 2 MILITARY AP; the flat
# 1-AP admin billing was the prior rule).

# WIN-D2 "The Spoils of War" (gate record: docs/audits/
# PLAYTEST_WIN_CAMPAIGN_2026_08_16.md §5.2 + the ruling in
# DESIGN_REFINEMENT.md §Win-Attempt Campaign): an AI defers an undefended
# prize to a better-placed co-belligerent (before: any co-belligerent
# could walk into any undefended province first).
#
# Measured cause: France annihilated Austria's field army and gained ONE
# province while allied Bavaria walked into Vienna, Bohemia, Moravia and
# Hungary, going 3 -> 9. The captures were legal — a single Bavarian
# corps marching into provinces French victories had emptied — and the
# player had no lever of any kind against it.
#
# The rule: an AI will not take an undefended enemy province out from
# under a co-belligerent who is BETTER PLACED to take it. Only strictly
# greater adjacent strength defers, so the best-placed partner always
# acts and the rung can never deadlock. Symmetric by construction: it
# reads co-belligerents, not "the player", so AI-AI coalitions obey it
# too, and an ally who is not adjacent never blocks anything.

# FA-N72 + FA-35 (slice 2, Sept 4 2026): the P0 engagement rung and P8's
# two engaged arms read the brakes P4 carries (pair / stub latch /
# futility). Before the slice they read neither, so a co-located corps
# attacked the same defender twice in one turn, and every corps of the
# nation queued on a sub-1,000 stub.
# FA slice 4 "The AI Reads the Board" (Sept 4 2026) — FA-8: a garrisoned
# province with a field army is P4's business; P7.5 prices the field too.
# FA-D29 (slice 17, Phase 2): the four field-price rungs add the defender's
# VISIBLE muster forecast (the preview's own term) to the field standing in
# the province (the prior price was the field alone).
# FA-S2-D1 (slice 17, Phase 2): a player marshal whose last-stand question
# the AI raised THIS turn is a non-target for the rest of the enemy phase
# (every court's), so the W6-7 choice reaches the player; an ask still
# standing at the next phase is resolved by FA-1's rule as before.
# ═══════ the AI's purse (the economy audit, October 5, 2026 —
# `docs/audits/ECONOMY_AUDIT_2026_10_05.md` §7) ═══════
# EA-10 "No tower for a court without fog": a watchtower lifts the PLAYER's
# fog (`calculate_visibility` reads the player's provinces only) and the AI
# plays without fog, so every AI watchtower was 250 gold plus its tier upkeep
# for nothing — 80 of them in forty turns of the commanded arm, the largest
# single line of AI building. The AI builds and repairs none.
THE_AI_BUILDS_NO_WATCHTOWERS = True
# EA-11 "The court arms with its purse": the AI's recruit rungs stopped at
# each corps' 1805 boot strength (`AI_RECRUITMENT_REBUILD_CAP` 1.0) — the one
# limit the executor itself does not have and the player never meets — so a
# court at war with a full chest, full pools and room under its force limit
# raised nobody (Sweden at war with Britain and Russia from turn ~17, 14,000
# gold and 61,000 men in its pool, raised none). When nothing else on the
# admin chain is worth buying, a court at war (or preparing one) recruits
# past its boot strength up to the severe band of its force limit, at peace
# up to 1.25× its boot strength at a supply base — behind the laws rung's own
# purse test (a reserve, five turns of the new bill, a Net that carries it).
# Measured as the AI economy probe's arm v6 on three seeds: the great powers
# field +60k–115k men by turn 40, the late wars are bloodier on 2 of 3 seeds,
# and the commanded France holds every province it held.
THE_COURT_ARMS_WITH_ITS_PURSE = True
# EAD-7 "The march finds its road" (the economy gate, October 5, 2026 —
# `docs/SCORE_FINISH_SPEC.md` §6.8; `docs/DESIGN_REFINEMENT.md` EAD-7). The
# march step aimed at the nearest province of ANY court the AI was at war
# with — a fellow member of its own league included (the pre-audit board:
# 32 league corps-turns aimed at a fellow member, Paget at Livonia at
# Stralsund) — and took one hop that shortened the STRAIGHT distance, so a
# corps whose straight road crossed a closed neutral stood still forever
# while a lawful 7–9-province road existed (Russia: Estonia → … → Vienna →
# Bohemia). Two levers:
#   * the league aims at its enemy — never at a fellow member's corps or
#     provinces (P7 and the P7.5 stagnation breaker alike);
#   * the march reads the LAWFUL road — each hop must shorten the distance
#     along a road the court may walk (the same passability `find_path`
#     reads, the naval crossing gate the first hop already reads), whenever
#     such a road to the target exists; a target with no lawful road keeps
#     the straight reading. One reverse BFS per decision (GR8: 126 nodes).
THE_LEAGUE_AIMS_AT_ITS_ENEMY = True
THE_MARCH_READS_THE_LAWFUL_ROAD = True


# SFR-D35 (SF-RR4, October 21, 2026): "Paget drives a forced march —
# Piedmont → Lyonnais → Piedmont → Lyonnais". The oscillation guard
# (`_marshal_visited_locations`) was read by the advancing rungs but never by
# the retreat or the supply-pressure move, and it recorded a province only
# after a move — so an ally-support advance was undone by the P8 retreat the
# same phase, and an attack's advance never counted. Measured on a 25-turn
# fuzz of three seeds: 2–3 bounces a run, each spending two or three of the
# court's four orders. The urgent rungs — engagement, recovery, survival and
# the threat response (below P4) — may still fall back to where he stood.
AI_BACKTRACK_EXEMPT_BELOW = 4


def ai_hop_backtracks(visited, action: Dict, action_priority) -> bool:
    """SFR-D35: a march or retreat back onto a province this corps already
    stood on this phase, at a non-urgent rung — vetoed."""
    if (action or {}).get("action") not in ("move", "retreat"):
        return False
    if action_priority is not None and action_priority < AI_BACKTRACK_EXEMPT_BELOW:
        return False
    return (action or {}).get("target") in (visited or set())


def ai_records_the_visit(action: Dict) -> bool:
    """SFR-D35: which successful orders mark the province he then stands on
    as visited — every one (an attack that advanced into the beaten
    province counts), not the march and the retreat alone."""
    return bool((action or {}).get("action"))
# EA-7's recovery path (the economy gate): a court left with no marshal runs
# the Marshalate's commission rung alone (`execute_commission_only`).
A_COURT_WITHOUT_A_GENERAL_MAY_COMMISSION = True
COURT_ARMS_RESERVE = 1000          # gold kept after the levy (the laws rung's floor)
GUNS_ALONE_BESIDE_THE_ENEMY = 60   # FUN-B5 KEEP: a gun post's score lost where it would stand alone beside an enemy corps
GUNS_MARCH_REACH = 6               # FUN-B5 KEEP: provinces a gun corps marches to stand with an army of its line
GUNS_MARCH_ROADS = 3               # ... and the armies it tries a road to, nearest first (the search's bound)
COURT_ARMS_UPKEEP_TURNS = 5        # turns of the new bill the chest must hold
COURT_ARMS_PEACE_FACTOR = 1.25     # at peace: up to this × the boot establishment
# FA-9 (slice 17, Sept 11 2026): a corps in the RETREAT-RECOVERY window takes
# no ground — the P-1 capture-current rung and a stored capture intent are
# refused for the whole window, not only the turn it routed. The player's own
# retreat block already refuses him `attack` while recovering (executor.py's
# `allowed_during_retreat`); this is the AI side of the same rule. The flight
# itself (P1 `_get_recovery_action`) stays legal — the limiter arm is NOT
# widened, so a beaten corps may still walk to safety. Measured on the School
# of War board: Kienmayer, 1,218 men, `retreating=True, retreat_recovery=1`,
# fled into ungarrisoned Lorraine and the walk-in seam annexed it; with a
# garrison under him the P-1 rung would have done the same one step earlier.
# ── FA slice 4 REVIEW ROUND "The Board Reads Back" (September 4, 2026) ─────
# Three lenses at 85130a6f attacked slice 4's fixes and found the board
# reading back wrong at eight more seams (REVIEW_slice4_R1_ai_decisions.md);
# the R1-n rules are stated at the rungs that read them.
# SF7-X34 (Score Finish Step 7 slice 10, Oct 5 2026): the stagnation
# tracker read only `battle` events for an attack's achievement, so an
# attack that TOOK a province — a garrison's collapse (`garrison_destroyed`
# + `conquest` / `occupation_started`) or an unopposed capture
# (`conquest`) — left the marshal idle: the live session's log printed
# "ArchdukeJohn attacked but achieved nothing" twice on the turn he took
# Milan. ONE predicate, `attack_achieved_something`. False = battles only.
THE_STAGNATION_COUNTS_A_CAPTURE = True
CAPTURE_EVENT_TYPES = ("conquest", "occupation_started", "garrison_destroyed")


def ai_retreat_soil_is_friendly(world, nation, controller) -> bool:
    """DDB-X3 (Pre-Deploy S13b part 3): the AI retreat finder's first tier
    reads the player's friendly set (`WorldState.retreat_soil_is_friendly`).
    The seam the BASELINE_SERIES attribution holds down (down -> own soil
    only, the shipped read)."""
    return world.retreat_soil_is_friendly(nation, controller)


# F5 "Bohemia is not empty" (row EP, Sept 25 2026 — LV-D2 / FA-D13 option (a)):
# P4.5 hands a corps at most `movement_range` walk-ins a turn, and a literal
# corps runs the cautious 1.5x counter-attack check before a walk-in.
# ── The AI drill fix (user-directed, Sept 27, 2026: "we don't want them
# drilling when they can get attacked") ─────────────────────────────────────
# P4.9 "drill to heal": a debased corps drills to restore its morale, where
# no corps at war with its court can reach it before the drill ends. The
# census (tools/_ai_drill_census.py) found the AI almost never drilled — P6
# asks only aggressive marshals, for the shock bonus alone — and a corps sat a
# campaign below 70 morale (Mack 27 turns, down to 0).
HEAL_MORALE_BELOW = 70                   # band 60-75
# AAR-D8 (Score Finish Step 3 / SR-7a, October 2, 2026): the cautious kit's
# odds gate on the AI's P4 attack rung — the muster band the player's
# confirm arms on (`objection_v2.muster_gate_arms`), read through the same
# `jealousy.glory_attack_odds` the glory hunt obeys (VP-R1 c). A cautious
# marshal held at `unfavorable` makes no attack from P4 this phase. Down:
# the personality ratio threshold alone (Archduke John's two captures).
AI_ATTACKS_OBEY_THE_MUSTER_GATE = True
# AAR-D8's dithering half (SR-7a): measured on the commanded arm the moment
# the gate landed — a cautious corps HELD by the odds read as idle to the
# stagnation breaker, which force-unfortified it after two quiet turns, and
# P2's threat-response fortify (the one fortify site that never read the
# re-fortify cooldown) put it back behind its works the next turn:
# fortify → unfortify → fortify within three turns, 2 dithers on CMD-H
# where the baseline had none. Two rules, one lever: a corps held by the
# odds has DECIDED (it is not idle), and every fortify site respects the
# re-fortify cooldown the stagnation breaker writes.
A_HELD_CORPS_IS_NOT_IDLE = True
# Every drill the AI orders (the heal and P6's shock drill) first asks the ONE
# reach predicate, `drill_reach_threat` (P6 keeps its fog-adjacent check too).
# A corps that began a drill has done the day's work: marked done for the
# phase, so P2's "defend" cannot cancel it the same phase and P8 cannot order
# a stance change the executor refuses (a 2-turn cooldown write).
# MC-V-2 (the user's July 11 ruling): an enemy literal takes NO drill
# initiative. AIDR-D1 DECIDED September 28, 2026 (the user delegated it:
# "make a decision — remember Mack sucked"): HELD OUT. A literal's rot in
# place is the character the MC-V-2 ruling authored — Mack sat at Ulm while
# his army wasted, and a general who drills to heal is showing the initiative
# the literal lacks. Measured arm kept (lever up: Mack's 40 debased turns
# fall to 19). Re-open condition: a played campaign where a literal-led court
# can field no fighting corps at all because its armies never recover.
LITERALS_DRILL_TO_HEAL = False
# R1-5 guarded a drilling corps in P8's CAUTIOUS default only; the aggressive
# default still ordered it a stance change, which the executor refuses (a
# failed-action write). Every default branch leaves the drill be.
# A drill ordered on turn N stands through the enemy phases of N and N+1
# (Soult's Drillmaster: N alone). In a phase a corps can march its range and
# strike from its range (move + attack, 2 actions), so the reach over the
# exposure is (phases + 1) x range: 3 regions for infantry, 6 for cavalry.
DRILL_EXPOSED_PHASES = 2

# Below this, a hostile corps is a remnant one corps finishes while the rest
# of the nation's actions go somewhere useful (P4.5 / P7). The same 1,000-man
# floor the war ledger uses for an "army".
STUB_STRENGTH_FLOOR = 1000


def priced_defender(world, target):
    """S14E-X216 / S14E-D12 (S14f p3) - THE SEAM of the AI's muster price: the
    man the price reads the friends OF. The player's muster prices the man who
    will stand in the battle (`answering_defender`, SFR-D6: a target that
    retreated this turn is covered by the strongest healthy man of his nation
    still in his province, and the battle is fought against HIM); the AI's
    `_muster_price` priced the named target, so a friend who would march for
    the target and refuses the man who covers him (a hostile pair, a
    grievance) was priced into a field that would never be mustered. Golden
    Rule 5: the same man. Down value: `lambda world, target: target` - the
    named target, byte for byte (called through the module, so a test or an
    arm swaps `enemy_ai.priced_defender`)."""
    from backend.commands.combat_executor import answering_defender
    return answering_defender(world, target)


def ai_debug(msg: str):
    """Print debug message if AI_DEBUG is enabled."""
    if AI_DEBUG:
        try:
            print(f"[AI DEBUG] {msg}")
        except UnicodeEncodeError:
            print(f"[AI DEBUG] {msg.encode('ascii', 'replace').decode('ascii')}")


# ══════════════════════════════════════════════════════════════════════════
# NP-2 THE FEAR (NAPOLEON_SPEC §5.2, N3): the enemy's appetite to attack a
# stack the Emperor stands in is scaled by his aura (the factor below).
# ══════════════════════════════════════════════════════════════════════════

# N3 (in-band tunable): the enemy needs ~1.33x its normal appetite to
# attack the Emperor's army at full aura — a cautious court wants ~1.73x.
SOVEREIGN_FEAR_FACTOR = 0.75
# The aura of invincibility is EARNED state (user direction, Aug 15 2026:
# "his losses have weight"): fear reads the sovereign nation's imperial
# grip — full at >= FEAR_GRIP_FULL, fading linearly to NONE at
# <= FEAR_GRIP_BROKEN. Grip already encodes the collapse signals (emperor-
# led defeats via authority, capital lost, losing war score, capture -40),
# per-nation and GR5-symmetric (models/authority.py get_imperial_grip).
# NP-V: the grip window MOVED to authority.AURA_GRIP_FULL/BROKEN — one
# curve for the fear and the aura alike (they are two readings of the
# same myth). Kept here as the historical record of the values this row
# shipped with, and deliberately NOT read: a second copy is how the two
# halves drifted apart in the first place.
_RETIRED_SOVEREIGN_FEAR_GRIP_FULL = 70
_RETIRED_SOVEREIGN_FEAR_GRIP_BROKEN = 30


def sovereign_fear_factor(world: Optional["WorldState"], nation: str) -> float:
    """The ratio multiplier an AI applies against a sovereign's stack.

    1.0 = no fear (the aura is broken); SOVEREIGN_FEAR_FACTOR = full fear.
    Pure derived read — no serialized field, no RNG.

    NP-V: the curve is now the SINGLE SOURCE shared with the combat aura
    (`authority.sovereign_aura_strength`). Before, the fear faded with
    grip while the aura did not, so a defeat under the Emperor's own hand
    changed one half of his myth and not the other — and the ramp began
    so late that six such defeats moved nothing at all.
    """
    if world is None:
        return SOVEREIGN_FEAR_FACTOR
    from backend.models.authority import sovereign_aura_strength
    strength = sovereign_aura_strength(world, nation)
    return 1.0 - (1.0 - SOVEREIGN_FEAR_FACTOR) * strength


def get_effective_ai_personality(marshal: "Marshal", world: Optional["WorldState"]) -> str:
    """
    Personality for AI decision-making — the single source (MC-V-2 fix,
    MC exit review July 11, 2026).

    Enemy-nation literal marshals play their authored character (MC-4:
    personality = character, zero exceptions — both sides). Their profile is
    the authored table rows: attacks at even odds (1.0), low mood variance
    (±8%), and NONE of the cautious reflexes — no fall-back when threatened,
    no fortify/defensive-stance initiative, no drill. In P7 they hold their
    standing disposition until the stagnation breaker represents new orders
    arriving (Mack sits at Ulm; Buxhowden is always late).

    Row IC, Session 2b (November 20, 2026): the literal→cautious alias is
    GONE. It survived only for the player's own literal marshals handed to
    this logic by the trust crisis's "Grant Autonomy" — and no marshal of the
    player's nation is ever moved by this logic any more
    (`decide_single_action` refuses one; INDEPENDENT_COMMAND_SPEC §6.11).
    A literal man plays his authored character on every board.
    """
    personality = getattr(marshal, 'personality', 'balanced')
    # NP-0 (NAPOLEON_SPEC §3.1/§10): a sovereign under AI control plays
    # AGGRESSIVE — the honest read of a monarch who forces battle over his
    # own generals' advice (Alexander at Austerlitz). Content-inert while
    # the sovereign's nation is the player (the AI never drives him — he
    # is never jealous, never on a task); ships for GR5 symmetry.
    if personality == "sovereign":
        return "aggressive"
    return personality


def cooldown_by_target() -> bool:
    """OCT27-D13(a) seam (ruled as recommended, S14i): a refused order cools
    ITSELF — the failed-order cooldown and the turn's failed set are keyed by
    (action, target), so one bad `attack Vienna` no longer hides every attack
    the marshal could make for two turns. A targetless order (fortify, drill)
    keys as before. Down (False): keyed by the action type."""
    return True


def reevaluates_blocked_rung() -> bool:
    """OCT27-D13(a) seam (ruled as recommended, S14i): when the decision
    tree's pick is refused (failed this turn, or on its cooldown) the tree is
    asked again without that order — at most three times — so a lower rung's
    order can stand (every rung from P3 down reads `_admits`; the recovery,
    the survival rungs and the capital's recapture do not). Down (False): the
    marshal was skipped."""
    return True


def order_signature(action: Optional[Dict]) -> Tuple[str, str]:
    """OCT27-D13(a): an order's (action, target) — targetless orders read ''."""
    action = action or {}
    return (str(action.get("action") or ""), str(action.get("target") or ""))


def failed_order_key(action_type: str, target=None) -> str:
    """OCT27-D13(a): the failed-order cooldown's key — `attack|Vienna` for a
    targeted order, `fortify` for a targetless one (and every order with the
    seam down — the action type, as before)."""
    if target and cooldown_by_target():
        return f"{action_type}|{target}"
    return str(action_type)


def a_corps_raised_mid_phase_takes_its_turn() -> bool:
    """BA2-X2 (row BA, BA-4) seam: the phase's fairness tally takes a corps
    that was not on its OPENING roster — one beaten to nothing and raised
    again while its court's phase runs. The roster is re-read at every action
    (`world.get_marshals_by_nation` lists a corps with men), so such a corps is
    chosen like any other; the tally was built once, from the opening roster,
    had no key for him, and its `+= 1` lost the court's whole turn to a
    `KeyError` (seed jena, Prussia, Yorck: "Prussia did not complete its
    turn"). Down (False): the tally as it was — the court's turn is lost."""
    return True


def front_means_hostile() -> bool:
    """OCT27-D13(b) seam (ruled as recommended, S14i): a neighbour is the
    FRONT when its controller is at war with the court or is the target of
    the court's own hostile design (its intent's `against` at coerce or
    fight) — not any foreign flag. On a mostly peaceful map every border had
    counted: forts, depots, watchtowers and the guns' positions were laid
    against friends. Down (False): any foreign controller."""
    return True


_A_STREAM_OF_ITS_OWN: ContextVar = ContextVar("ai_rng_of_its_own", default=None)


@contextlib.contextmanager
def a_stream_of_its_own(world, nation: str, *identity):
    """BA3-X14 (row BA, BA-4): while the block runs, `ai_rng` answers with ONE
    private stream — (campaign seed, turn, nation, *identity), by `ai_rng`'s
    own seed rule — instead of the court's stream of the phase. For an order
    a court runs OUTSIDE its phase (a word of a day of battle, given in the
    player's turn or at nightfall): what scoring it draws must not shift what
    the phase then draws. Derived from saved state alone, so a save and a
    load draw the same."""
    from backend.game_logic.campaign_variance import HISTORICAL_SEED, is_historical
    seed = str(getattr(world, "campaign_seed", HISTORICAL_SEED) or HISTORICAL_SEED)
    if is_historical(seed):
        seed = HISTORICAL_SEED
    turn = int(getattr(world, "current_turn", 0) or 0)
    parts = "|".join(str(part) for part in identity)
    token = _A_STREAM_OF_ITS_OWN.set(random.Random(f"{seed}|{turn}|{nation}|{parts}"))
    try:
        yield
    finally:
        _A_STREAM_OF_ITS_OWN.reset(token)


def each_man_has_his_own_mood() -> bool:
    """Row IC, Session 4 (IC-14; INDEPENDENT_COMMAND_SPEC §10.6 — "different
    men on the other side too"): SHIPS DOWN. Today an enemy marshal's mood is
    drawn from his NATION's one stream, at every decision, in call order — so
    it is noise, not character, and it shifts with how many corps were weighed
    before him. Up: his mood for the day is his own — the campaign's seed, the
    turn and HIS NAME (`campaign_variance._unit`, a hash with no stream),
    inside his nature's own band; the nation's stream is still drawn and the
    draw set aside, so nothing else that reads the stream moves. It changes
    the old game, so it is an ARM of the session's measure
    (`tests/_ic4_seams.py`, row MOOD) and is adopted only with the user's
    word. One line to reverse: return True."""
    return False


def the_enemy_hunts_a_lone_corps() -> bool:
    """Row IC, Session 4 (IC-15; INDEPENDENT_COMMAND_SPEC §10.5 — "the hunt, a
    measured option, not a promise"): SHIPS DOWN. Up: ONE new term in the
    enemy's choice of whom to march on — a corps of the player's nation that it
    can see, with no friend of his within one march, counts as nearer
    (`EnemyAI._hunt_credit`: two marches nearer at good odds, one at even, none
    against the odds). Adopted only by R-HUNT (§13) and the user's word; the
    table is reported either way (`tests/_ic4_seams.py`, row HUNT). One line
    to reverse: return True."""
    return False


HUNT_CREDIT_GOOD_ODDS = 2     # marches nearer, when he outnumbers the lone corps 3 to 2 or better
HUNT_CREDIT_EVEN_ODDS = 1     # ... at even odds or better
HUNT_GOOD_ODDS = 1.5


def ai_rng(world, nation: str):
    """OCT27-D13(c) (ruled as recommended, S14i): the generals' draws — the
    strategic score's variance, the mood, the stagnation fallback — come from
    a stream of their own: one `random.Random` per (campaign seed, turn,
    nation), seeded from a string (stable across processes), cached on the
    world for the turn and never serialized. A save and a load draw the same
    moods; one court's draws never shift another's. The seed reaches the
    stream through the variance layer's own gate (`campaign_variance.
    is_historical`): every effect of a seed flows through that layer (IQ-7's
    control — a seed with variance off plays as historical). Down: the
    module-global `random` every caller shared.

    BA3-X14: inside `a_stream_of_its_own` the answer is that stream."""
    own = _A_STREAM_OF_ITS_OWN.get()
    if own is not None:
        return own
    if world is None:
        return random
    turn = int(getattr(world, "current_turn", 0) or 0)
    cache = getattr(world, "_ai_rng_cache", None)
    if not isinstance(cache, dict) or cache.get("__turn__") != turn:
        cache = {"__turn__": turn}
        world._ai_rng_cache = cache
    rng = cache.get(nation)
    if rng is None:
        from backend.game_logic.campaign_variance import HISTORICAL_SEED, is_historical
        seed = str(getattr(world, "campaign_seed", HISTORICAL_SEED) or HISTORICAL_SEED)
        if is_historical(seed):
            seed = HISTORICAL_SEED
        rng = random.Random(f"{seed}|{turn}|{nation}")
        cache[nation] = rng
    return rng


def calculate_ai_strategic_score(marshal: "Marshal", action: str, target: Optional["Marshal"], world: Optional["WorldState"] = None) -> int:
    """
    Calculate AI strategic score (parallel to player LLM scoring).

    Returns score 0-100 based on personality and situation.
    This enables AI marshals to get the same morale/trust/combat bonuses
    as player marshals, ensuring fairness.

    Args:
        marshal: The AI marshal executing the action
        action: The action being taken (e.g., "attack", "defend")
        target: The target marshal (if applicable)
        world: Current world state (optional; read for the personality the AI plays)

    Returns:
        Strategic score 0-100
    """
    personality = get_effective_ai_personality(marshal, world)

    # Base score by personality (MC-V-3: dead balanced/loyal rows removed
    # post-MC-4 — the .get() default is the save-compat floor)
    BASE_SCORES = {
        "aggressive": 55,  # Blücher's "Vorwärts!" energy
        "cautious": 40,    # Professional, measured
        "literal": 30,     # By-the-book, uninspiring
    }
    score = BASE_SCORES.get(personality, 40)

    # Simple situation modifiers for combat actions only
    if action in ["attack", "charge"] and target:
        ratio = marshal.strength / max(target.strength, 1)

        # Glory opportunity: clear advantage
        if ratio > 1.5:
            score += 10

        # Opportunistic: vulnerable target
        if getattr(target, 'drilling', False) or getattr(target, 'drilling_locked', False):
            score += 10

        # Blücher moment: aggressive attacking against odds
        if ratio < 0.8 and personality == "aggressive":
            score += 15

    # Random variance ±10 (OCT27-D13(c): the court's own stream)
    score += ai_rng(world, str(getattr(marshal, "nation", "") or "")).randint(-10, 10)

    # Clamp to 0-100
    return max(0, min(100, score))


# ════════════════════════════════════════════════════════════════════════════════
# MARSHAL PRIORITY SYSTEM
# Determines turn order within a nation. Lower priority = acts first.
# ════════════════════════════════════════════════════════════════════════════════

def has_enemy_in_same_region(marshal: Marshal, world: WorldState) -> bool:
    """
    Check if any enemy marshal is in the same region as this marshal.

    Args:
        marshal: The marshal to check
        world: Current world state

    Returns:
        True if at least one enemy is in the same region
    """
    world.refresh_marshal_indexes()
    return bool(world.get_hostile_marshals_in_region_indexed(marshal.location, marshal.nation))


def has_adjacent_enemies(marshal: Marshal, world: WorldState) -> bool:
    """
    Check if any enemy marshal (at war) is in an adjacent region.

    Args:
        marshal: The marshal to check
        world: Current world state

    Returns:
        True if at least one enemy at war is adjacent
    """
    current_region = world.get_region(marshal.location)
    if not current_region:
        return False

    world.refresh_marshal_indexes()
    return any(
        world.get_hostile_marshals_in_region_indexed(adj_name, marshal.nation)
        for adj_name in current_region.adjacent_regions
    )


def can_crush_adjacent_enemy(marshal: Marshal, world: WorldState) -> bool:
    """
    Check if marshal can easily defeat an adjacent enemy at war (2:1+ ratio).

    Args:
        marshal: The marshal to check
        world: Current world state

    Returns:
        True if strength ratio > 2:1 against any adjacent enemy at war
    """
    current_region = world.get_region(marshal.location)
    if not current_region:
        return False

    world.refresh_marshal_indexes()
    return any(
        marshal.strength / other.strength >= 2.0
        for adj_name in current_region.adjacent_regions
        for other in world.get_hostile_marshals_in_region_indexed(adj_name, marshal.nation)
    )


def get_marshal_priority(marshal: Marshal, world: WorldState) -> int:
    """
    Calculate priority for marshal turn order within their nation.
    LOWER priority number = acts FIRST.

    Priority modifiers:
    - Base: 100
    - In combat (enemy same region): -50
    - Escape needed (morale <30 + adjacent enemies): -40
    - Crush opportunity (2:1+ vs adjacent): -30
    - Aggressive personality: -10

    Tiebreaker: alphabetical by name (handled in sort key)

    Args:
        marshal: The marshal to evaluate
        world: Current world state

    Returns:
        Priority integer (lower = acts first)
    """
    priority = 100  # Base

    # --- CRITICAL SITUATIONS (act first) ---

    # In combat (enemy in same region) - MUST act
    if has_enemy_in_same_region(marshal, world):
        priority -= 50

    # Needs to escape (low morale AND enemies adjacent)
    if marshal.morale < 30 and has_adjacent_enemies(marshal, world):
        priority -= 40

    # Can crush weak adjacent enemy (2:1+ ratio)
    if can_crush_adjacent_enemy(marshal, world):
        priority -= 30

    # --- PERSONALITY (minor factor) ---

    # Aggressive marshals are eager to act (single-source effective
    # personality — MC-V-2)
    personality = get_effective_ai_personality(marshal, world)
    if personality == "aggressive":
        priority -= 10

    return priority


def is_critical_situation(marshal: Marshal, world: WorldState) -> bool:
    """
    Check if marshal is in a critical situation that overrides round-robin fairness.

    Critical = priority <= 60 (in combat or needs to escape)

    Args:
        marshal: The marshal to check
        world: Current world state

    Returns:
        True if marshal should override round-robin and act immediately
    """
    return get_marshal_priority(marshal, world) <= 60



def _fortified_corps_never_marches() -> bool:
    """R1-8: a fortified corps never marches — the movement seam's rule."""
    from backend.commands import movement_executor as _mv
    return bool(True)


def _cavalry_under_the_limit(marshal) -> bool:
    """R1-7: a cavalry corps the turn-start limit has ALREADY forced out of
    DEFENSIVE (three turns parked -> AGGRESSIVE, -3 trust, a -10% defence
    flip). The tell is the stance: a cautious corps is never AGGRESSIVE by
    its own choice, so AGGRESSIVE horse under the limit means the limit
    spoke, and the rungs that bought DEFENSIVE straight back (measured on
    Paget, twice in seven turns) stand down. A corps that has never parked
    may still park once — the player may, and the trust hit is the
    deterrent; an outright ban was measured to move the passive board
    from France 2 to France 19 provinces and was NOT taken."""
    import backend.models.world_state as _ws
    return bool(getattr(marshal, "cavalry", False)
                and True
                and getattr(marshal, "stance", None) == Stance.AGGRESSIVE)


def drill_reach_threat(world, marshal) -> "Optional[Marshal]":
    """The first corps AT WAR with `marshal`'s court that could reach and
    strike him before a drill ends — or None. ONE predicate for every drill
    the AI orders (the P4.9 heal and P6's shock drill). Reach per hostile
    corps = (the drill's exposed enemy phases + 1) x its range: it marches
    its range each phase and strikes from its range. Omniscient by design,
    like `_evaluate_capture_safety`: the AI's fog view missed 4 of 4 corps
    two hops from Vienna at turn 4. A court at peace is not a threat (it
    must declare first); a prisoner is not."""
    ability = getattr(marshal, "ability", None) or {}
    phases = (1 if ability.get("name") == "Drillmaster of Boulogne"
              else DRILL_EXPOSED_PHASES)
    for other in world.marshals.values():
        if other.nation == marshal.nation or int(other.strength or 0) <= 0:
            continue
        if getattr(other, "captured_by", ""):
            continue
        if not world.is_at_war(marshal.nation, other.nation):
            continue
        reach = (phases + 1) * max(1, int(getattr(other, "movement_range", 1) or 1))
        if world.get_distance(marshal.location, other.location) <= reach:
            return other
    return None


def _corps_is_drilling(marshal) -> bool:
    return bool(getattr(marshal, "drilling", False)
                or getattr(marshal, "drilling_locked", False))


def attack_achieved_something(events, marshal_name: str) -> bool:
    """SF7-X34: did this attack achieve anything the stagnation tracker
    should count? A battle the marshal won, a province it conquered or a
    corps it destroyed (the original rule) — and, with the lever up, a
    province taken without a battle: a garrison's collapse or an
    unopposed capture. A garrison that HELD is not an achievement (the
    attacker did not win), and neither is a battle lost."""
    for e in events or []:
        if not isinstance(e, dict):
            continue
        if e.get("type") == "battle" and (
                e.get("region_conquered") or e.get("enemy_destroyed")
                or e.get("victor") == marshal_name):
            return True
        if THE_STAGNATION_COUNTS_A_CAPTURE and e.get("type") in CAPTURE_EVENT_TYPES:
            return True
    return False


def engagement_fellows(world, nation: str) -> frozenset:
    """OCT27-43: the league fellows the ENGAGEMENT rungs (P0 / P8, P3.25, P7.5's
    surrounded arm, P3.9) never strike - `league_fellows`, read behind its own
    seam so a recorded board can be reproduced with it down (frozenset())."""
    return league_fellows(world, nation)


def league_fellows(world, nation: str) -> frozenset:
    """EAD-7: the courts that share the standing league with `nation` — empty
    when it is not a member (or the lever is down). A march never aims at
    them, whatever their own wars with it."""
    if not THE_LEAGUE_AIMS_AT_ITS_ENEMY:
        return frozenset()
    coalition = getattr(world, "active_coalition", None) or {}
    members = set(coalition.get("members") or [])
    if nation not in members:
        return frozenset()
    return frozenset(members - {nation})


def lawful_distances_to(world, nation: str, target: str,
                        origin: str) -> Dict[str, int]:
    """EAD-7: the hops from every province to `target` along a road `nation`
    may walk — a reverse BFS over the same passability the pathfinder's
    `passable_for` reads (each province entered on the way must be one the
    court may enter, judged from the mover's standing `origin`, the WO-17
    corridor term), and a sea link counts only where the naval crossing gate
    lets the court cross it. The target itself is never filtered, as the
    pathfinder leaves it. {} when the lever is down or the target is unknown.
    (Worded without a call shape: `test_wo_slice13_corridor_direction`'s
    census reads every pathfinder call that names `passable_for`.)"""
    if not THE_MARCH_READS_THE_LAWFUL_ROAD or not target or target not in world.regions:
        return {}
    from collections import deque
    fleets = bool(getattr(world, "fleets", None))
    crossing_allowed = None
    if fleets:
        from backend.game_logic.naval import crossing_allowed
    dist: Dict[str, int] = {target: 0}
    queue = deque([target])
    while queue:
        here = queue.popleft()
        region = world.regions.get(here)
        if region is None:
            continue
        for prev in region.adjacent_regions:
            if prev in dist or prev not in world.regions:
                continue
            # the step is prev -> here: `here` must be enterable (unless it
            # is the target), and a covered strait must be crossable
            if here != target and not world._region_passable_for(
                    here, nation, mover_location=origin):
                continue
            if crossing_allowed is not None and not crossing_allowed(
                    world, nation, prev, here):
                continue
            dist[prev] = dist[here] + 1
            queue.append(prev)
    return dist


def orders_carry_their_purse() -> bool:
    """Arm AUD (AU-20, BUG_FIXES.md §AU — found at the courts' flip, November
    6, 2026): an admin rung's `currency` rides its order into the executor's
    command, so a court's Decree at its floors (AU-3a, `affairs.find_ai_edict`)
    is paid in authority; down, the key is dropped as it was before the fix —
    the executor decreed in gold under the rung's reserve bar (the records
    AU-4 part 1's review measured with the courts up)."""
    return True


def a_cheap_rung_keeps_a_turn_of_upkeep() -> bool:
    """Row OC, OC-1 — GRD-21 (ruled November 17, 2026, BA-6; built November
    18): the admin chain's cheap rungs (the urgent and rebuild recruits, the
    market, the depot, the fortification, the stables, the repairs, the
    watchtower) and their siblings (the substitute levy, the vassal's
    investment, the dotation, the pension) tested the chest against the price
    alone, while the laws, edicts, arms, fleet and commission keep reserves:
    passive courts ended at a few gold (Hanover 10-60, Bavaria 18), deepened
    their own deficits and cycled through bankruptcy. Every price-only
    purchase rung now keeps ONE TURN OF UPKEEP in hand after the price
    (`keeps_a_turn`, `ledger.one_turn_of_upkeep`). Down: the price alone."""
    return True


def a_saving_court_holds_its_gold() -> bool:
    """Row OC, OC-1 — the save's reach (rule 10's sibling of T0-G's GR-15,
    found by the slice's own trace, November 18, 2026): the save-for-the-Staff
    predicate (`reforms.ai_is_saving_for_the_staff`) bound only the laws rung
    and the gold edicts, so a court that began to save spent its chest
    elsewhere — Russia at war, its Staff reachable at the new bar, saving from
    turn 4, commissioned Bennigsen (3,500) on turn 6, then built markets and
    depots and paid a rebuild recruit every turn, and never stood at 10,000.
    While a court saves for its Staff AND the Staff is within the purse's own
    horizon — its chest would stand at the bar within AI_PURSE_UPKEEP_TURNS
    turns at this turn's forecast Net (the session's review: a ceiling just
    above the bar is approached only geometrically, and an unbounded hold
    would stall the very markets that raise it) — it holds its DISCRETIONARY
    gold: the dotation and the pension, the commission, the fleet and the
    yard, the buildings and repairs, the rebuild recruit and the arms. The
    urgent recruit and the substitutes (men for a corps genuinely weak at
    war) still buy, and so does the vassal shore-up (a lord's duty to a
    spiralling client, latent on the 1805 board). Down: the save binds the
    laws and the edicts alone."""
    return True


def holds_for_the_staff(world, nation: str, treasury: int) -> bool:
    """OC-1 (the save's reach): does `nation` hold its discretionary gold for
    its Staff? The laws rung's own saving predicate, AND the bar within the
    purse's horizon: `bar − chest ≤ AI_PURSE_UPKEEP_TURNS × forecast Net`
    with the Net positive (the ledger's own projection, the Charges in it —
    first order, and it shrinks as the chest nears its ceiling, so a court
    crawling toward a ceiling just above the bar does not hold)."""
    if not a_saving_court_holds_its_gold():
        return False
    from backend.game_logic import reforms as RF
    staff = RF.ai_is_saving_for_the_staff(world, nation, int(treasury))
    if staff is None:
        return False
    from backend.game_logic.ledger import _build_economy
    net = int(_build_economy(world, nation, rows=False).get("net", 0) or 0)
    gap = int(RF._purse_bar(world, nation, staff)) - int(treasury)
    return net > 0 and gap <= int(RF.AI_PURSE_UPKEEP_TURNS) * net


def keeps_a_turn(world, nation: str, treasury: int, price: int,
                 memo: Optional[list] = None) -> bool:
    """OC-1 (GRD-21): may a court pay `price` from `treasury`? The price
    alone with the seam down; up, the chest must still hold one turn of its
    upkeep afterwards (`ledger.one_turn_of_upkeep` — read once per admin pick
    through `memo`, only when a priced rung is reached)."""
    if int(treasury) < int(price):
        return False
    if not a_cheap_rung_keeps_a_turn_of_upkeep():
        return True
    if memo:
        kept = memo[0]
    else:
        from backend.game_logic.ledger import one_turn_of_upkeep
        kept = one_turn_of_upkeep(world, nation)
        if memo is not None:
            memo.append(kept)
    return int(treasury) - int(price) >= int(kept)


def p39_reads_the_brakes() -> bool:
    """T0-E (GR-35, the November 6, 2026 review; FA-N72's sibling): the P3.9
    jealousy glory hunt routes its one candidate through
    `_engageable_enemies` — the pair brake, the stub latch and the futility
    counter, as P0 reads them. Down (False): the hunt reads only the
    crossing and the odds, the pre-fix cadence (one corps on the same man
    twice a phase, every phase)."""
    return True


def storms_read_the_pair() -> bool:
    """T0-E (GR-36): P4.25 reads the pair stamp for its garrison target —
    one storm per (marshal, garrison) a phase. The stamp has been written
    for garrison targets since FA-N72 (`_attacked_targets_this_turn` keys
    the order's `target` string, a region name here); this is its reader.
    The futility counter never keys a garrison — an escalade emits no
    "battle" event (CA8-19's separate resolver), so the pair brake is the
    live half. Down (False): the same garrison stormed 2-3 times a phase,
    re-priced fresh each time."""
    return True


def desperation_reads_the_brakes() -> bool:
    """T0-E (GR-1, and its in-arm sibling): the stagnation breaker's two
    attack arms — 'surrounded, attack weakest adjacent (desperate)' and the
    turn-3+ lowered threshold — route their candidates through
    `_engageable_enemies` before picking, as P0 does. Down (False): Deroy
    repeats the same assault three times in a phase (austerlitz T33),
    futility unread."""
    return True


class EnemyAI:
    """
    AI decision-making for enemy nations.

    Each nation gets N actions per turn (configurable).
    AI evaluates all marshals and picks best action each time.
    """

    # Attack thresholds by personality (normal attacks).
    # MC-V-3: dead balanced/loyal rows removed post-MC-4; the .get(_, 1.0)
    # default is the save-compat floor. The literal row went LIVE at the
    # MC exit review (MC-V-2): enemy literals attack at even odds.
    ATTACK_THRESHOLDS = {
        "aggressive": 0.7,   # Attacks even slightly outnumbered
        "cautious": 1.3,     # Needs clear advantage
        "literal": 1.0,      # Even odds — by the book
    }

    # DEPRECATED: No longer used to prevent oscillation
    # Thresholds to ABANDON FORTIFICATION for attack opportunity were causing
    # Wellington to oscillate: fortify → unfortify → no attack → fortify
    # Attack opportunities are now handled by normal attack priority (P4) only
    # FORTIFICATION_ABANDON_THRESHOLD = {
    #     "aggressive": 1.0,   # Even odds (but aggressive rarely fortify anyway)
    #     "cautious": 2.0,     # Need 2:1 advantage to abandon fortification
    #     "literal": 1.5,      # Need clear advantage
    #     "balanced": 1.5,     # Need clear advantage
    #     "loyal": 1.5,        # Need clear advantage
    # }

    # Maximum adjacent enemies tolerated when capturing a region
    # More enemies = higher risk of being counter-attacked or encircled
    # Bug #4 Fix: Increased cautious tolerance from 1 to 2, with strength-ratio override
    ENCIRCLEMENT_TOLERANCE = {
        "aggressive": 99,    # Only avoids COMPLETE encirclement (checked separately)
        "cautious": 2,       # Won't capture if 3+ enemies adjacent (was 1, too restrictive)
        "literal": 2,        # Won't capture if 3+ enemies adjacent
    }

    # AI garrison: minimum marshal strength to detach troops (keeps 17k after 3k detachment)
    # Tunable: 20k for Waterloo (4-marshal AI), 15k for 1805 (larger armies)
    AI_GARRISON_MIN_STRENGTH = 20000

    # Survival threshold (% of starting strength)
    # Tuned: below 25% triggers desperate flee/defend behavior
    SURVIVAL_THRESHOLD = 0.25

    # Low strength threshold for defensive behavior
    # Tuned: below 50% triggers cautious defensive posture
    LOW_STRENGTH_THRESHOLD = 0.50

    # Mood variance by personality (controlled randomness)
    # Higher variance = more unpredictable behavior
    MOOD_VARIANCE = {
        "aggressive": 0.15,  # ±15% (threshold 0.7 becomes 0.595-0.805)
        "cautious": 0.10,    # ±10% (threshold 1.3 becomes 1.17-1.43)
        "literal": 0.08,     # ±8% (more predictable, follows orders)
    }

    def __init__(self, executor):
        """
        Initialize enemy AI with reference to command executor.

        Args:
            executor: CommandExecutor instance for executing actions
        """
        self.executor = executor
        # AI Garrison: 1 per nation per turn cap (reset in process_nation_turn)
        self._garrison_placed_this_turn: bool = False
        # Intent tracking: stores pending intents for marshals (Bug #1 fix)
        # Format: {marshal_name: {"intent": str, "target": str}}
        # Used when a multi-step action is split (e.g., unfortify then capture)
        self._pending_intents: Dict[str, Dict[str, str]] = {}
        self._enemy_query_cache: Dict[Tuple[str, bool], Tuple[Marshal, ...]] = {}
        self._enemy_query_world_id: Optional[int] = None
        self._enemy_query_turn: Optional[int] = None
        self._indexed_scope_world_id: Optional[int] = None
        self._indexed_scope_turn: Optional[int] = None
        self._indexed_scope_active: bool = False

        # ═══════════════════════════════════════════════════════════════════
        # FAILED ACTION COOLDOWN SYSTEM
        # ═══════════════════════════════════════════════════════════════════
        # Prevents AI from retrying failed actions immediately.
        # Example: Attack fails due to path blocked → 2 turn cooldown on attack
        # This avoids repetitive failed attempts and encourages varied behavior.
        # Cooldown of 2 turns chosen to allow situation to change before retry.
        # Stored on WorldState (world.ai_failed_action_cooldowns) so it persists
        # across turns. EnemyAI is recreated each turn but reads/writes
        # cooldowns from WorldState (same pattern as ai_stagnation_turns).
        # ═══════════════════════════════════════════════════════════════════

        # ═══════════════════════════════════════════════════════════════════
        # GRADUATED STAGNATION COUNTER (Fix #1)
        # ═══════════════════════════════════════════════════════════════════
        # Stored on WorldState (world.ai_stagnation_turns) so it persists
        # across turns. EnemyAI is recreated each turn but reads/writes
        # the counter from WorldState.
        # Graduated escalation:
        #   Turn 2: Unfortify + move toward nearest enemy regardless of risk
        #   Turn 3+: Lower attack threshold by 20% + 10% per additional turn (floor 0.3)
        # Resets on any meaningful action.
        # ═══════════════════════════════════════════════════════════════════

    def _get_effective_personality(self, marshal: Marshal, world: WorldState) -> str:
        """
        Get personality for AI decision-making.

        MC-V-2 (MC exit review, July 11, 2026): enemy-nation literals play
        LITERAL — their authored rows (threshold 1.0, variance ±8%) are live
        and they inherit none of the cautious reflexes. (Row IC, Session 2b:
        the one exception — the player's own literal marshal handed to this
        logic by "Grant Autonomy" — went with that grant.)
        Single source: module-level get_effective_ai_personality.
        """
        return get_effective_ai_personality(marshal, world)

    def the_days_word(self, marshal: Marshal, foe: Marshal, world: WorldState, *,
                      purse: int, opened: bool, behind: bool, rng=None,
                      strike_price: int = 1) -> Dict:
        """Row BA (BA-3): a commander's word in a day of battle that hangs
        (`battle_day._speak`) — the user's "all that you can", spent by the
        rule this AI already follows when it is engaged (P0, with P3's stand
        and P4's bar): no new number.

        * He STRIKES when his odds meet his temper's bar — the whole field he
          commands against the field he would meet and what its friends will
          commit (`_get_combined_strength_in_region`, `_defending_strength_
          in_region`, `_muster_price`), against `ATTACK_THRESHOLDS` moved by
          `MOOD_VARIANCE`. The mood is drawn from the DAY's own stream
          (`rng`; None is the module `random`) — never `ai_rng`, whose stream
          is the phase's.
        * Short of his bar, a corps beside him that would lift him over it is
          BROUGHT UP first.
        * Else, the day he OPENED he breaks off; the day he did not, he DRAWS
          OFF when the last clash went against him and a road is open to
          his rear (`_find_retreat_destination(desperate=False)`: friendly
          or passable neutral soil, never the country he is at war with),
          DIGS IN when he must stand and is not yet dug in, and otherwise
          STANDS.

        `purse` is what he has left (a strike, a corps brought up and digging
        in ask one point; to stand and to leave ask none). `strike_price` is
        what HIS strike asks — two for a sovereign, whose renewed assault is
        the Guard. `opened`: he made the day's opening attack. `behind`: the
        last clash went against him on points. Returns {kind, action | None,
        to?}."""
        # Row BA, BA-5: the rule in three parts — his temper, the terms he weighs
        # and the decision at a bar — so that Berthier's reading of him
        # (`the_days_reading`) IS this rule, read at the two ends of his mood.
        # The one roll is drawn exactly where it always was: after the temper,
        # before anything of the field is read.
        base, spread = self._the_days_temper(marshal, world)
        bar = base * (rng if rng is not None else random).uniform(1.0 - spread, 1.0 + spread)
        terms = self._the_days_terms(marshal, foe, world, purse=purse, opened=opened,
                                     behind=behind, strike_price=strike_price)
        return self._the_days_decision(terms, bar)

    def _the_days_temper(self, marshal: Marshal, world: WorldState):
        """(base, spread): his temper's bar and how far his mood moves it."""
        personality = self._get_effective_personality(marshal, world)
        return (self.ATTACK_THRESHOLDS.get(personality, 1.0),
                self.MOOD_VARIANCE.get(personality, 0.10))

    def _the_days_terms(self, marshal: Marshal, foe: Marshal, world: WorldState, *,
                        purse: int, opened: bool, behind: bool, strike_price: int = 1) -> Dict:
        """What `the_days_word` weighs, read from the field — no dice, nothing
        written. `ratio` is the whole field he commands against the field he
        would meet and what its friends will commit."""
        nation = marshal.nation
        field = [m for m in world.marshals.values()
                 if m.location == foe.location and m.nation == foe.nation]
        defenders = self._defending_strength_in_region(field) or int(foe.strength)
        defenders += self._muster_price(foe, nation, world)
        combined = self._get_combined_strength_in_region(marshal, nation, world)
        ratio = combined / defenders if defenders > 0 else 999.0

        from backend.game_logic.fortunes_of_war import is_wounded as _is_wounded
        fit = not (_is_wounded(marshal, world) or getattr(marshal, 'retreat_recovery', 0) > 0
                   or _corps_is_drilling(marshal) or getattr(marshal, 'drilling_locked', False)
                   or getattr(marshal, 'fortified', False))
        return {"marshal": marshal, "foe": foe, "world": world, "nation": nation,
                "purse": int(purse), "opened": bool(opened), "behind": bool(behind),
                "strike_price": int(strike_price), "defenders": defenders,
                "combined": combined, "ratio": ratio, "fit": fit}

    def the_days_reading(self, marshal: Marshal, foe: Marshal, world: WorldState, *,
                         purse: int, opened: bool, behind: bool, strike_price: int = 1) -> Dict:
        """Row BA, BA-5 — what his next word would be at the two ends of his
        mood: {"low": the word at his boldest, "high": at his most wary,
        "strike": "will" | "may" | "will_not", "ratio", "bar_low", "bar_high"}.
        The decision falls from a strike to a corps brought up to the rest as
        the bar rises, so the two ends bound every roll he could make: "will"
        when even his wariest mood strikes, "will_not" when even his boldest
        does not. PURE — no dice are drawn and nothing is written; what may be
        SHOWN of it is the table's to decide (`battle_day.reading_of`: only
        what the player can see)."""
        base, spread = self._the_days_temper(marshal, world)
        low, high = base * (1.0 - spread), base * (1.0 + spread)
        terms = self._the_days_terms(marshal, foe, world, purse=purse, opened=opened,
                                     behind=behind, strike_price=strike_price)
        at_low = self._the_days_decision(terms, low)
        at_high = self._the_days_decision(terms, high)
        strike = ("will" if at_high.get("kind") == "strike"
                  else "may" if at_low.get("kind") == "strike" else "will_not")
        return {"low": at_low, "high": at_high, "strike": strike,
                "ratio": float(terms["ratio"]), "bar_low": low, "bar_high": high,
                "defenders": float(terms["defenders"]), "combined": float(terms["combined"]),
                "fit": bool(terms["fit"]), "base": base, "spread": spread}

    def _the_days_decision(self, terms: Dict, bar: float) -> Dict:
        """The word at a given bar (the body of `the_days_word`, unchanged)."""
        marshal, foe, world = terms["marshal"], terms["foe"], terms["world"]
        nation, purse, opened, behind = terms["nation"], terms["purse"], terms["opened"], terms["behind"]
        strike_price, defenders = terms["strike_price"], terms["defenders"]
        combined, ratio, fit = terms["combined"], terms["ratio"], terms["fit"]
        if purse >= strike_price and fit and ratio >= bar:
            return {"kind": "strike",
                    "action": {"marshal": marshal.name, "action": "attack", "target": foe.name}}
        if purse >= 1 and fit:
            # A corps beside him that would lift him over his bar comes up first.
            region = world.get_region(marshal.location)
            beside = set(getattr(region, "adjacent_regions", None) or [])
            for other in sorted(world.marshals.values(), key=lambda m: (-int(m.strength), m.name)):
                if (other.nation != nation or other.name == marshal.name
                        or other.location not in beside or other.location == foe.location
                        or int(other.strength) <= 0 or getattr(other, 'broken', False)
                        or getattr(other, 'retreating', False)
                        or getattr(other, 'retreated_this_turn', False)
                        or getattr(other, 'fortified', False) or _corps_is_drilling(other)
                        # Row IC, Session 2b: a man on his task to prove
                        # himself keeps to it — a lead left to his own
                        # judgement brings up another corps, never him.
                        or isinstance(getattr(other, 'trial', None), dict)):
                    continue
                if (combined + int(other.strength)) / max(1, defenders) >= bar:
                    return {"kind": "bring_up", "who": other.name,
                            "action": {"marshal": other.name, "action": "move",
                                       "target": marshal.location}}
                break                                   # the strongest would not do it: none will
        if opened:
            return {"kind": "break_off", "action": None}
        if behind:
            # A road to the REAR — his own soil, an ally's or a neutral's that
            # lets him pass. Never the country he is at war with: with only
            # that left he is surrounded, and he stands (Mack at Ulm).
            road = self._find_retreat_destination(marshal, nation, world, desperate=False)
            if road:
                return {"kind": "draw_off", "to": road,
                        "action": {"marshal": marshal.name, "action": "retreat", "target": road}}
        if (purse >= 1 and not getattr(marshal, 'fortified', False)
                and getattr(marshal, 'stance', None) != Stance.DEFENSIVE
                and not _corps_is_drilling(marshal)):
            return {"kind": "dig_in",
                    "action": {"marshal": marshal.name, "action": "stance_change",
                               "target": "defensive"}}
        return {"kind": "stand", "action": None}

    def _get_mood_adjusted_threshold(self, marshal: Marshal, world: WorldState) -> float:
        """
        Get attack threshold with personality-based mood variance.

        This creates controlled unpredictability — marshals are generally
        consistent with their personality but occasionally surprise you.

        INTENTIONAL CROSSOVER: An aggressive marshal (base 0.7) with max
        negative variance (0.85 * 0.7 = 0.60) attacks recklessly, while
        max positive variance (1.15 * 0.7 = 0.81) makes them cautious-ish.
        A cautious marshal (base 1.3) with positive variance can reach 1.5+.
        This is by design — "bad days" and "feeling bold" moments.

        Args:
            marshal: The marshal making the decision
            world: Current world state (for personality conversion)

        Returns:
            Mood-adjusted attack threshold (lower = more aggressive)
        """
        personality = self._get_effective_personality(marshal, world)
        base_threshold = self.ATTACK_THRESHOLDS.get(personality, 1.0)
        variance = self.MOOD_VARIANCE.get(personality, 0.10)

        # Apply random variance: threshold * (1 ± variance)
        mood_modifier = ai_rng(world, str(getattr(marshal, "nation", "") or "")).uniform(
            1.0 - variance, 1.0 + variance)   # OCT27-D13(c)
        if each_man_has_his_own_mood():
            # Row IC, Session 4 (§10.6, the MOOD arm): the day's mood is the
            # MAN's — seed, turn, his name — inside the same band; the stream's
            # draw above is taken and set aside so no other reader shifts.
            from backend.game_logic import campaign_variance as _cv
            unit = _cv._unit(
                str(getattr(world, "campaign_seed", "") or _cv.HISTORICAL_SEED),
                f"mood::{marshal.name}::{int(getattr(world, 'current_turn', 0) or 0)}")
            mood_modifier = (1.0 - variance) + 2.0 * variance * unit
        adjusted = base_threshold * mood_modifier

        # Log if significantly different from base
        if abs(mood_modifier - 1.0) > 0.05:
            mood_desc = "bold" if mood_modifier < 1.0 else "cautious"
            ai_debug(f"    {marshal.name} feeling {mood_desc} today (threshold {base_threshold:.2f} -> {adjusted:.2f})")

        return adjusted

    def _reset_enemy_query_cache(self, world: Optional[WorldState] = None) -> None:
        """Reset cached enemy-contact lookups for a new evaluation scope."""
        self._enemy_query_cache = {}
        self._enemy_query_world_id = id(world) if world is not None else None
        self._enemy_query_turn = getattr(world, "current_turn", None) if world is not None else None
        # Slice 8: the coarse strategic-target memo shares this evaluation
        # scope — reset together so a reused EnemyAI instance can never leak
        # another world's region list (same-turn key collisions across worlds).
        self._strategic_enemy_regions_cache = None

    def _enter_indexed_evaluation_scope(self, world: WorldState) -> None:
        """Mark marshal indexes as fresh for a tight evaluation loop."""
        world.refresh_marshal_indexes()
        self._indexed_scope_active = True
        self._indexed_scope_world_id = id(world)
        self._indexed_scope_turn = getattr(world, "current_turn", None)

    def _exit_indexed_evaluation_scope(self) -> None:
        """Clear the active indexed-evaluation scope marker."""
        self._indexed_scope_active = False
        self._indexed_scope_world_id = None
        self._indexed_scope_turn = None

    def _ensure_marshal_indexes(self, world: WorldState) -> None:
        """Refresh marshal indexes unless the caller already entered a fresh scope."""
        if (
            self._indexed_scope_active
            and self._indexed_scope_world_id == id(world)
            and self._indexed_scope_turn == getattr(world, "current_turn", None)
        ):
            return
        world.refresh_marshal_indexes()

    def _get_hostile_marshals_in_same_region(self, marshal: Marshal, world: WorldState) -> List[Marshal]:
        """AI-only same-region hostile lookup backed by the marshal index."""
        self._ensure_marshal_indexes(world)
        return [m for m in world.get_hostile_marshals_in_region_indexed(marshal.location, marshal.nation)
                if not self._freshly_asked(m, world)]  # FA-S2-D1

    def _get_marshals_in_region(self, region_name: str, world: WorldState) -> List[Marshal]:
        """AI-only region lookup backed by the marshal index."""
        self._ensure_marshal_indexes(world)
        return world.get_marshals_in_region_indexed(region_name)

    def _get_hostile_marshals_in_region(self, region_name: str, nation: str, world: WorldState) -> List[Marshal]:
        """AI-only hostile region lookup backed by the marshal index.

        An OCCUPANCY read, deliberately NOT under the FA-S2-D1 wait: P4.5
        asks it whether a province is undefended, P4.25 whether a field
        army holds the garrison's province, the path scan whether a corps
        blocks the road. A freshly-asked corps still STANDS there — hiding
        him here read his province as empty and invited the very capture
        attack the wait exists to hold back. The wait is applied where a
        target is CHOSEN (`_get_enemy_contacts`,
        `_get_hostile_marshals_in_same_region`, `_engageable_enemies`).
        """
        self._ensure_marshal_indexes(world)
        return world.get_hostile_marshals_in_region_indexed(region_name, nation)

    def _get_friendly_marshals_in_region(
        self,
        region_name: str,
        nation: str,
        world: WorldState,
        exclude_name: Optional[str] = None,
    ) -> List[Marshal]:
        """AI-only friendly region lookup backed by the marshal index."""
        self._ensure_marshal_indexes(world)
        return world.get_friendly_marshals_in_region_indexed(
            region_name,
            nation,
            exclude_name=exclude_name,
        )

    def _get_hostile_marshals_in_adjacent_regions(self, marshal: Marshal, world: WorldState) -> List[Marshal]:
        """AI-only adjacent hostile lookup backed by indexed region helpers."""
        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return []

        return [
            enemy
            for adj_name in marshal_region.adjacent_regions
            for enemy in self._get_hostile_marshals_in_region(adj_name, marshal.nation, world)
        ]

    def _get_marshal_priority_for_turn_order(self, marshal: Marshal, world: WorldState) -> int:
        """Indexed marshal-priority variant for AI turn-order hot paths."""
        priority = 100

        enemies_in_region = self._get_hostile_marshals_in_same_region(marshal, world)
        if enemies_in_region:
            priority -= 50

        adjacent_enemies = self._get_hostile_marshals_in_adjacent_regions(marshal, world)
        if marshal.morale < 30 and adjacent_enemies:
            priority -= 40

        if any(marshal.strength / enemy.strength >= 2.0 for enemy in adjacent_enemies):
            priority -= 30

        personality = get_effective_ai_personality(marshal, world)
        if personality == "aggressive":
            priority -= 10

        return priority

    def _should_use_fog_aware_enemy_query(
        self,
        nation: str,
        world: WorldState,
        marshal: Optional[Marshal] = None,
    ) -> bool:
        """
        Decide whether a nation-wide AI query should use fog-filtered contacts.

        An AI-run player nation (the harness) keeps the player-facing RegionIntel view.
        Enemy nations use the live nation-perspective visibility seam so they stop
        reaching through fog on scale-sensitive contact queries.
        """
        del marshal
        return bool(nation)

    @staticmethod
    def _freshly_asked(marshal, world) -> bool:
        """FA-S2-D1: is this marshal's last-stand question one the AI raised
        THIS turn? Then the enemy waits — the province is denied for one
        turn and the player chooses; at the next phase the question is
        resolved by the marshal's own character (FA-1).

        Read where a TARGET is chosen (contacts, the same-region engagement
        list, the P0 brake site) and never where OCCUPANCY is read: the
        asked corps still stands on his province, so it is not undefended,
        not a free road, and not a garrison without a field army."""
        ask = getattr(marshal, "pending_interrupt", None)
        return (isinstance(ask, dict)
                and ask.get("interrupt_type") == "last_stand"
                and bool(ask.get("raised_by_ai"))
                and int(ask.get("raised_turn", -1)) == int(getattr(world, "current_turn", -2)))

    def _get_enemy_contacts(
        self,
        nation: str,
        world: WorldState,
        marshal: Optional[Marshal] = None,
    ) -> List[Marshal]:
        """Get cached enemy contacts for a nation, using fog when that view exists."""
        cache_world_id = getattr(self, "_enemy_query_world_id", None)
        cache_turn = getattr(self, "_enemy_query_turn", None)
        if cache_world_id != id(world) or cache_turn != getattr(world, "current_turn", None):
            self._reset_enemy_query_cache(world)

        fog_aware = self._should_use_fog_aware_enemy_query(nation, world, marshal=marshal)
        cache_key = (nation, fog_aware)
        if cache_key not in self._enemy_query_cache:
            if fog_aware:
                if nation == world.player_nation:
                    self._enemy_query_cache[cache_key] = tuple(world.get_visible_enemies(nation))
                else:
                    self._enemy_query_cache[cache_key] = tuple(world.get_live_visible_enemies(nation))
            else:
                self._enemy_query_cache[cache_key] = tuple(world.get_enemies_of_nation(nation))

        # FA-S2-D1: a freshly-asked player marshal is not a contact this phase.
        return [m for m in self._enemy_query_cache[cache_key]
                if not self._freshly_asked(m, world)]

    def _get_strategic_enemy_regions(self, nation: str, world: WorldState) -> List[str]:
        """Return hostile-controlled regions as coarse targets when no enemies are visible.

        Golden Rule 8: fires per AI action with no visible contacts (common in
        the 1805 opening's isolated fronts) — memoized per (nation, turn) and
        built from the cached active-nation/region indexes, never a raw O(R)
        scan (Slice 8 audit). Controller changes bump the per-turn caches via
        invalidate_active_nations_cache(), but within one nation-turn the
        coarse target list staying momentarily stale is acceptable (same
        contract as the per-turn region index itself).
        """
        cache = getattr(self, '_strategic_enemy_regions_cache', None)
        key = (nation, world.current_turn)
        if cache is not None and cache.get("key") == key:
            return list(cache["regions"])

        regions = []
        for controller in world.get_active_nations():
            if controller in (nation, "Neutral"):
                continue
            if not world.is_at_war(nation, controller):
                continue
            regions.extend(world.get_nation_regions(controller))
        # NA-3 §5.6: agenda target regions first — min-by-distance callers
        # resolve ties to first-seen, so the court's design wins equal-hop
        # picks (deckless worlds: covets empty, order byte-identical).
        covets = self._agenda_covet_set(nation, world)
        if covets:
            regions.sort(key=lambda region_name: region_name not in covets)
        self._strategic_enemy_regions_cache = {"key": key, "regions": regions}
        return list(regions)

    def _agenda_covet_set(self, nation: str, world: WorldState) -> frozenset:
        """NA-3 §5.6 — the nation's active design's MILITARY targets
        (agendas.get_agenda_military_targets: acquire-type unmet targets
        ONLY — §3.1 pins deny to "never self-conquest", so a deny court's
        listed regions never bias its own corps). Empty on deckless/legacy
        worlds and for posture/deny agendas — every bias below degrades
        to a no-op.

        Memoized per (nation, turn) on the _strategic_enemy_regions_cache
        idiom (GR8): the P4/P7 pick keys consult this per candidate.
        Same staleness contract as the region index — within one
        nation-turn a momentarily stale covet list is acceptable."""
        cache = getattr(self, '_agenda_covet_cache', None)
        key = (nation, world.current_turn)
        if cache is not None and cache.get("key") == key:
            return cache["covets"]
        # T3-3 (the Tier-3 gate record §13.2 R4 — the leash): the pull
        # widens at war to the court's WAR AIMS (the objective record's
        # targets and the recapture of its own lost soil join the
        # design's unmet targets); `war_council.aim_pull_set` is the ONE
        # predicate, this memo its per-(nation, turn) cache, and the
        # four ranged pick surfaces read exactly what they always read.
        from backend.game_logic.war_council import aim_pull_set
        covets = aim_pull_set(world, nation)
        self._agenda_covet_cache = {"key": key, "covets": covets}
        return covets

    def _plan_favour_set(self, nation: str, world: WorldState) -> frozenset:
        """Row IC, Session 4 (IC-14; INDEPENDENT_COMMAND_SPEC §10.1): the
        province the court's WAR PLAN favours — always one of its OWN aims
        (`war_plans.favoured`), so it is a priority among what the covet set
        already holds and never new ground: the design's own line put it in
        `aim_pull_set`, which `war_council.annexation_permitted` also reads
        as what a court may KEEP, and the first measure of a wider reading
        (any province the court might take) kept two provinces outside any
        aim. Memoized per (nation, turn) like the covet set (GR8); empty with
        no plan written, or the seam down."""
        cache = getattr(self, '_plan_favour_cache', None)
        key = (nation, world.current_turn)
        if cache is not None and cache.get("key") == key:
            return cache["favour"]
        from backend.game_logic import war_plans as _war_plans
        favour = _war_plans.favoured(world, nation)
        self._plan_favour_cache = {"key": key, "favour": favour}
        return favour

    def _hunt_credit(self, marshal, enemy, nation: str, world) -> int:
        """Row IC, Session 4 (§10.5, the HUNT arm — 0 while its seam is down):
        how many marches NEARER a corps counts in the choice of whom to march
        on, because it stands alone — a corps of the player's nation, seen
        (the caller's list is the court's own sight), with no friend of his
        in his province or the ones next to it; weighted by the odds
        (`HUNT_CREDIT_*`). The hop gate still reads the real distance: the
        credit never fakes a step."""
        if not the_enemy_hunts_a_lone_corps():
            return 0
        if getattr(enemy, "nation", None) != getattr(world, "player_nation", None):
            return 0
        here = world.get_region(str(getattr(enemy, "location", "") or ""))
        if here is None:
            return 0
        ring = [here.name] + list(getattr(here, "adjacent_regions", None) or [])
        for name in ring:
            for other in world.get_marshals_in_region_indexed(name):
                if other is enemy or int(getattr(other, "strength", 0) or 0) <= 0:
                    continue
                if other.nation == enemy.nation:
                    return 0              # a friend of his within one march: he is not alone
        his = max(1, int(getattr(enemy, "strength", 0) or 0))
        odds = float(int(getattr(marshal, "strength", 0) or 0)) / float(his)
        if odds >= HUNT_GOOD_ODDS:
            return HUNT_CREDIT_GOOD_ODDS
        if odds >= 1.0:
            return HUNT_CREDIT_EVEN_ODDS
        return 0

    def _agenda_biased_distance(self, from_region: str, to_region: str,
                                nation: str, world: WorldState) -> int:
        """NA-3 §5.6 — hop distance minus AGENDA_TARGET_DISTANCE_BONUS when
        the destination is an agenda covet. Used ONLY inside target-CHOICE
        keys; the P7 hop loop's must-reduce-distance gate keeps reading the
        real distance to the chosen target (credit never fakes a hop)."""
        from backend.game_logic.agendas import AGENDA_TARGET_DISTANCE_BONUS
        distance = world.get_distance(from_region, to_region)
        if to_region in self._agenda_covet_set(nation, world):
            # Row IC, Session 4: the aim the court's war plan favours counts
            # nearer still (`_plan_favour_set` — a priority among its aims).
            if to_region in self._plan_favour_set(nation, world):
                from backend.game_logic.war_plans import PLAN_FAVOUR_EXTRA
                return distance - AGENDA_TARGET_DISTANCE_BONUS - PLAN_FAVOUR_EXTRA
            return distance - AGENDA_TARGET_DISTANCE_BONUS
        return distance

    # ═══════════════════════════════════════════════════════════════════
    # FAILED ACTION COOLDOWN HELPERS
    # ═══════════════════════════════════════════════════════════════════

    def _is_action_on_cooldown(self, marshal_name: str, action_type: str,
                               target=None) -> bool:
        """Check if a marshal's action is on cooldown from a previous failure.
        Reads from WorldState.ai_failed_action_cooldowns (persists across turns).
        OCT27-D13(a): the order's own key (`failed_order_key`); a bare
        action-type key (a save from before, or a targetless order) still
        cools every order of that type."""
        marshal_cooldowns = self._current_world.ai_failed_action_cooldowns.get(marshal_name, {})
        remaining = max(int(marshal_cooldowns.get(action_type, 0) or 0),
                        int(marshal_cooldowns.get(failed_order_key(action_type, target), 0) or 0))
        if remaining > 0:
            ai_debug(f"    [COOLDOWN] {marshal_name} '{action_type}' on cooldown ({remaining} turns)")
            return True
        return False

    def _record_failed_action(self, marshal_name: str, action_type: str, cooldown: int = 2,
                              target=None):
        """Record a failed action with cooldown turns before retry.
        Writes to WorldState.ai_failed_action_cooldowns (persists across turns).

        Args:
            marshal_name: The marshal whose action failed
            action_type: The action that failed (e.g., "attack", "move")
            cooldown: Turns before this action can be retried (default 2)
        """
        cooldowns = self._current_world.ai_failed_action_cooldowns
        if marshal_name not in cooldowns:
            cooldowns[marshal_name] = {}
        cooldowns[marshal_name][failed_order_key(action_type, target)] = cooldown   # OCT27-D13(a)
        ai_debug(f"    [COOLDOWN SET] {marshal_name} '{action_type}' cooled down for {cooldown} turns")

    def _fail_key(self, marshal_name: str, action: Optional[Dict]) -> Tuple:
        """OCT27-D13(a): the turn's failed-set entry — (marshal, action,
        target) with the seam up, (marshal, action) as before."""
        kind, target = order_signature(action)
        if target and cooldown_by_target():
            return (marshal_name, kind, target)
        return (marshal_name, kind)

    def _order_refused(self, marshal_name: str, action: Optional[Dict], failed_actions) -> bool:
        """OCT27-D13(a): the pick is refused — failed this turn or cooling."""
        kind, target = order_signature(action)
        return (self._fail_key(marshal_name, action) in failed_actions
                or self._is_action_on_cooldown(marshal_name, kind, target or None))

    def _admits(self, action: Optional[Dict]) -> bool:
        """OCT27-D13(a): a rung's order stands unless the re-asked tree has
        excluded it (`_excluded_orders`, empty outside a re-ask — so the first
        reading of the tree is unchanged)."""
        excluded = getattr(self, "_excluded_orders", None)
        return not excluded or order_signature(action) not in excluded

    def _is_front(self, world, nation: str, controller, *, legacy: bool) -> bool:
        """OCT27-D13(b): is a neighbour held by `controller` the court's front?
        At war with it, or its hostile design's target (`front_means_hostile`);
        with the seam down, the site's own old predicate (`legacy`)."""
        if not front_means_hostile():
            return bool(legacy)
        if not controller or controller == nation:
            return False
        return controller in self._front_nations(world, nation)

    def _front_nations(self, world, nation: str) -> frozenset:
        """OCT27-D13(b): the courts at war with `nation` plus its hostile
        design's target — read fresh (a war declared mid-phase counts at once;
        the active courts only, never the regions)."""
        hostile = {other for other in world.get_active_nations()
                   if other != nation and world.is_at_war(nation, other)}
        try:
            from backend.game_logic.intent import get_nation_intent
            view = get_nation_intent(nation, world)
            if view.against and view.price in ("coerce", "fight"):
                hostile.add(view.against)
        except Exception as exc:
            report(exc, "enemy_ai._front_nations: intent")
        return frozenset(hostile)

    def decrement_all_cooldowns(self, world: WorldState):
        """Decrement ALL cooldowns once per turn (V2-20/21 fix).

        Must be called ONCE in turn_manager before the per-nation loop,
        NOT inside process_nation_turn (which runs per-nation → 4x tick bug).
        """
        self._decrement_cooldowns(world)

        # Decrement re-fortify cooldowns (also once per turn)
        expired = []
        for m_name, turns in world.ai_refortify_cooldown.items():
            world.ai_refortify_cooldown[m_name] = turns - 1
            if world.ai_refortify_cooldown[m_name] <= 0:
                expired.append(m_name)
        for m_name in expired:
            del world.ai_refortify_cooldown[m_name]
            ai_debug(f"    [REFORTIFY COOLDOWN EXPIRED] {m_name} can fortify again")

    def _decrement_cooldowns(self, world: WorldState):
        """Decrement failed-action cooldowns by 1 turn (internal helper).
        Operates on WorldState.ai_failed_action_cooldowns (persists across turns)."""
        cooldowns = world.ai_failed_action_cooldowns
        expired_marshals = []
        for marshal_name, marshal_cooldowns in cooldowns.items():
            expired_actions = []
            for action_type, remaining in marshal_cooldowns.items():
                marshal_cooldowns[action_type] = remaining - 1
                if marshal_cooldowns[action_type] <= 0:
                    expired_actions.append(action_type)
            for action_type in expired_actions:
                del marshal_cooldowns[action_type]
                ai_debug(f"    [COOLDOWN EXPIRED] {marshal_name} '{action_type}' available again")
            if not marshal_cooldowns:
                expired_marshals.append(marshal_name)
        for marshal_name in expired_marshals:
            del cooldowns[marshal_name]

    def decide_single_action(
        self,
        marshal: Marshal,
        nation: str,
        world: WorldState,
        game_state: Dict
    ) -> Optional[Dict]:
        """
        Decide and execute a single action for one marshal — the decision
        tree for ONE corps, outside a nation's whole turn (probes, tests).

        ⚠ Row IC, Session 2b (November 20, 2026): NO MARSHAL OF THE PLAYER'S
        NATION IS EVER MOVED BY THIS LOGIC. Its one human road was the trust
        crisis's "Grant Autonomy" — three turns of a French marshal on the
        enemy's moods and dice, after the enemy had moved, never shown
        beforehand — and it is removed (INDEPENDENT_COMMAND_SPEC §6.11: the
        task to prove himself runs under exact orders instead,
        `backend/game_logic/trial.py`). A marshal of the player's nation is
        REFUSED here before anything is evaluated: no draw is taken, nothing
        is written, None is returned.

        Args:
            marshal: The marshal to decide for
            nation: The nation alignment (determines who are enemies)
            world: Current world state
            game_state: Game state dict for executor

        Returns:
            Result dict with action taken and outcome, or None if no action
            (always None for a marshal of the player's nation)
        """
        if (world is not None and getattr(marshal, "nation", None)
                == getattr(world, "player_nation", None)):
            ai_debug(f"=== REFUSED: {marshal.name} is the player's own marshal — "
                     f"the enemy's logic never moves him ===")
            return None

        ai_debug(f"=== SINGLE ACTION: {marshal.name} ({nation}) ===")

        # Ensure tracking sets exist (normally initialized by process_nation_turn,
        # but decide_single_action can be called standalone — Bug 4E-1)
        if not hasattr(self, '_stance_changed_this_turn'):
            self._stance_changed_this_turn = set()
        if not hasattr(self, '_pending_intents'):
            self._pending_intents = {}
        if not hasattr(self, '_marshal_visited_locations'):
            self._marshal_visited_locations = {}
        if not hasattr(self, '_consecutive_waits'):
            self._consecutive_waits = {}
        if not hasattr(self, '_marshals_done_this_turn'):
            self._marshals_done_this_turn = set()
        if not hasattr(self, '_advanced_this_turn'):
            self._advanced_this_turn = set()
        if not hasattr(self, '_attacked_targets_this_turn'):
            self._attacked_targets_this_turn = set()
        if not hasattr(self, '_unfortified_this_turn'):
            self._unfortified_this_turn = set()
        if not hasattr(self, '_acted_this_phase'):
            self._acted_this_phase = set()
        if not hasattr(self, '_garrison_placed_this_turn'):
            self._garrison_placed_this_turn = False
        if not hasattr(self, '_recapture_targets_claimed'):
            self._recapture_targets_claimed = set()
        if not hasattr(self, '_recapture_marshal_assignments'):
            self._recapture_marshal_assignments = {}
        if not hasattr(self, '_threat_responder_assigned'):
            self._threat_responder_assigned = set()
        if not hasattr(self, '_current_world'):
            self._current_world = world
        else:
            self._current_world = world

        # Record starting location if not already tracked
        if marshal.name not in self._marshal_visited_locations:
            self._marshal_visited_locations[marshal.name] = {marshal.location}

        # Use the same evaluation logic as enemy AI
        self._enter_indexed_evaluation_scope(world)
        self._reset_enemy_query_cache(world)
        try:
            action, priority = self._evaluate_marshal(marshal, nation, world)
        finally:
            self._exit_indexed_evaluation_scope()

        if not action:
            ai_debug(f"  No action available for {marshal.name}")
            return {
                "marshal": marshal.name,
                "action": "wait",
                "target": None,
                "result": {"success": True, "message": f"{marshal.name} holds position."},
                "priority": 999
            }

        ai_debug(f"  Decided: {action.get('action')} (priority {priority})")

        # Execute through the same executor (Building Blocks principle).
        # _autonomous_execution marks the AI-execution context: the marshal
        # is acting on the AI's decision, so the executor skips objections
        # and the player AP charge (July 2026 AI audit).
        command = {
            "command": {
                "type": "specific",
                "marshal": action.get("marshal"),
                "action": action.get("action"),
                "target": action.get("target"),
                "_autonomous_execution": True,
            }
        }

        # WS-R4: an attack is judged before it runs; its bonus rides it.
        judged = self._judge_the_attack_first(action, world)
        result = self.executor.execute(command, game_state)

        # ════════════════════════════════════════════════════════════
        # AI STRATEGIC SCORING (Phase 5): apply the AI's own bonuses
        # ════════════════════════════════════════════════════════════
        ai_score = None
        if result.get("success", False) and judged is not None:
            # WS-R4: the attack carried its own bonus; its morale and trust
            # follow the act, read from the same judgement.
            ai_score = judged
            if world.get_marshal(action.get("marshal") or "") is marshal:
                from backend.ai.feedback import apply_strategic_bonuses
                apply_strategic_bonuses(marshal, ai_score, is_combat_action=False)
            ai_debug(f"  Strategic Score: {ai_score} (judged before the attack)")
        elif result.get("success", False):
            # Get target marshal if exists
            target_marshal = None
            if action.get("target"):
                target_marshal = world.get_marshal(action.get("target"))

            # Calculate score
            ai_score = calculate_ai_strategic_score(
                marshal=marshal,
                action=action.get("action"),
                target=target_marshal,
                world=world
            )

            # Apply bonuses using same function as player
            from backend.ai.feedback import apply_strategic_bonuses
            is_combat = action.get("action") in ["attack", "charge"]
            apply_strategic_bonuses(marshal, ai_score, is_combat_action=is_combat)

            ai_debug(f"  Strategic Score: {ai_score} (combat={is_combat})")

        return {
            "marshal": marshal.name,
            "action": action.get("action"),
            "target": action.get("target"),
            "result": result,
            "priority": priority,
            "strategic_score": ai_score,
        }

    def process_nation_turn(self, nation: str, world: WorldState, game_state: Dict) -> List[Dict]:
        """The AI phase for one nation. Marks the world with the acting
        court for its duration (`world._ai_phase_nation`, a transient read
        by `_check_marshal_fate`'s FA-S2-D1 stamp: a last-stand question
        raised while this court acts is one the player could not yet
        answer, and the enemy waits a phase for it). Both callers — the
        turn manager's enemy phase and `/debug ai_turn` — inherit it."""
        previous = getattr(world, "_ai_phase_nation", "")
        world._ai_phase_nation = nation
        try:
            return self._process_nation_turn_marked(nation, world, game_state)
        finally:
            world._ai_phase_nation = previous

    def _process_nation_turn_marked(self, nation: str, world: WorldState, game_state: Dict) -> List[Dict]:
        """
        Process a single nation's turn with round-robin action distribution.

        Uses priority-based marshal ordering with round-robin fairness:
        - Marshals in critical situations (combat, need to escape) act first
        - Otherwise, actions are distributed fairly among marshals
        - Marshals with nothing useful to do are skipped

        Args:
            nation: Nation name (e.g., "Britain", "Prussia")
            world: Current world state
            game_state: Game state dict for executor

        Returns:
            List of action results for this nation
        """
        results = []
        # OCT27-D13(d): the list the turn manager keeps if this phase crashes
        # (the same object — every completed action is on it).
        self._partial_results = results

        # Store world reference for helper methods (cooldowns, etc.)
        self._current_world = world
        world.refresh_marshal_indexes()
        self._reset_enemy_query_cache(world)

        # Get actions for this nation
        actions_remaining = world.nation_actions.get(nation, 4)

        # Track marshals who have already changed stance this turn (prevent spam)
        self._stance_changed_this_turn: set = set()

        # PT-F6: a marshal forms square at most ONCE per phase. His own next
        # action (attack/move/stance change) breaks it silently via
        # _auto_break_square, which sets no ai_square_cooldown — without this
        # latch P2.5 re-forms it and the phase reads form/break/re-form farce.
        self._squares_formed_this_turn: set = set()
        # R1-4 (slice-4 review round): who has acted meaningfully WITHIN
        # this phase — the stagnation counter is only written at phase end.
        self._acted_this_phase: set = set()

        # NOTE: Cooldown decrements moved to decrement_all_cooldowns() — called once
        # per turn in turn_manager.py, NOT per-nation (V2-20/21 fix).

        # Clear pending intents at start of each nation's turn (safety)
        self._pending_intents = {}

        # Bug Fix: Track ALL locations visited this turn per marshal (prevents oscillation)
        # Using sets to track everywhere a marshal has been, not just start location
        self._marshal_visited_locations: Dict[str, set] = {}

        # Bug Fix: Track consecutive waits per marshal (prevents wait spam)
        self._consecutive_waits: Dict[str, int] = {}

        # Bug Fix: Track marshals who are "done" for this turn (waited twice, nothing else to do)
        self._marshals_done_this_turn: set = set()

        # F5 (row EP): successful walk-ins per corps this phase, read by P4.5
        # against the corps' `movement_range` (one for infantry).
        self._walk_ins_this_turn: Dict[str, int] = {}

        # Fix #2: Track marshals who advanced toward enemy via P7 this turn
        # Prevents P8 from immediately retreating them back (advance→retreat oscillation)
        self._advanced_this_turn: set = set()

        # Fix: Track (attacker, target) pairs attacked this turn to prevent repetitive attacks
        self._attacked_targets_this_turn: set = set()
        # Row BA (BA-3): a day of battle that night closed — he played what he
        # had left against our silence, and does not strike that corps again
        # in the phase that follows (`battle_day.night_falls`).
        from backend.game_logic import battle_day as _battle_day
        self._attacked_targets_this_turn |= _battle_day.bars(world)

        # Fix: Track marshals force-unfortified by stagnation this turn (prevent immediate re-fortify)
        self._unfortified_this_turn: set = set()
        # SR-7a: the corps the muster gate held this phase (not idle)
        self._held_by_the_odds_this_phase: set = set()

        # AI Garrison: 1 per nation per turn cap (prevents AP waste)
        self._garrison_placed_this_turn: bool = False

        # Homeland defense: track regions claimed for recapture this turn (prevent duplication)
        self._recapture_targets_claimed: set = set()

        # Homeland defense: track marshal→target assignments (prevents deathball)
        self._recapture_marshal_assignments: Dict[str, str] = {}

        # Threat response: limit to 1 marshal per nation when 2+ regions lost
        self._threat_responder_assigned: set = set()

        # Get this nation's marshals
        marshals = world.get_marshals_by_nation(nation)

        if not marshals:
            print(f"\n{'='*60}")
            print(f"=== {nation} TURN: No marshals remaining ===")
            print(f"{'='*60}")
            return results

        # Record starting locations for all marshals (oscillation fix)
        for m in marshals:
            self._marshal_visited_locations[m.name] = {m.location}

        # Sort marshals by priority for logging
        self._enter_indexed_evaluation_scope(world)
        try:
            marshal_names = sorted(
                [m.name for m in marshals],
                key=lambda name: (
                    self._get_marshal_priority_for_turn_order(world.get_marshal(name), world),
                    name,
                )
            )
        finally:
            self._exit_indexed_evaluation_scope()

        print(f"\n{'='*60}")
        print(f"=== {nation} TURN: {actions_remaining} actions, {len(marshals)} marshals {marshal_names} ===")
        print(f"{'='*60}")

        # Track actions used per marshal this turn (for round-robin fairness)
        actions_used = {m.name: 0 for m in marshals}

        # Track failed marshal+action combinations to avoid retrying
        failed_actions: set = set()  # Set of (marshal_name, action) tuples

        # Safeguards
        action_count = 0
        paid_action_budget = actions_remaining  # 4 paid actions max
        max_total_actions = paid_action_budget + 2  # 4 paid + 2 free = 6 max total
        free_action_count = 0
        max_free_actions = 2  # Safety: prevents infinite wait/retreat loops per turn
        consecutive_skips = 0  # Track consecutive skips to detect "nothing to do"
        max_consecutive_skips = len(marshals) + 1  # If we skip everyone, stop

        while actions_remaining > 0:
            # GE-1 review round: the Emperor killed by this court's own
            # attack ends the war at once — no further corps of it marches
            # on a fallen Empire (the per-nation check alone let the rest
            # of the killer's turn run on).
            if getattr(world, "game_over", False):
                break
            self._enter_indexed_evaluation_scope(world)
            self._reset_enemy_query_cache(world)
            try:
                # Refresh marshals list (in case one was destroyed)
                marshals = world.get_marshals_by_nation(nation)
                if not marshals:
                    print(f"  All marshals destroyed for {nation}")
                    break

                # Select next marshal using priority + fairness (excluding failed actions)
                selected_marshal, selected_action, action_priority = self._select_next_marshal_action(
                    marshals, nation, world, actions_used, failed_actions
                )
            finally:
                self._exit_indexed_evaluation_scope()

            if not selected_marshal or not selected_action:
                print(f"  No valid actions remaining for {nation}")
                break

            # V2-22: Skip aggressive stance change on last AP — without follow-up
            # budget, the stance change is wasted (aggressive only helps attacks).
            # Defensive stance changes are fine — they provide immediate combat value.
            if (actions_remaining == 1
                    and selected_action.get("action") == "stance_change"
                    and selected_action.get("target") == "aggressive"):
                ai_debug(f"  [SKIP] {selected_marshal.name} - aggressive stance on last AP (no follow-up budget)")
                failed_actions.add(self._fail_key(selected_marshal.name, selected_action))
                consecutive_skips += 1
                if consecutive_skips >= max_consecutive_skips:
                    print("  Stance budget skip + all skipped - ending turn")
                    break
                continue

            # Skip marshals with "nothing to do" (priority >= 900)
            if action_priority >= 900:
                consecutive_skips += 1
                ai_debug(f"  Skipping {selected_marshal.name} - nothing useful to do (priority {action_priority})")
                if consecutive_skips >= max_consecutive_skips:
                    print("  All marshals idle - ending turn early")
                    break
                continue

            # V2-81: Skip free-type actions when cap reached (only paid proceed)
            if free_action_count >= max_free_actions:
                is_candidate_free = not self._action_costs_point(selected_action["action"])
                if is_candidate_free:
                    failed_actions.add(self._fail_key(selected_marshal.name, selected_action))
                    consecutive_skips += 1
                    if consecutive_skips >= max_consecutive_skips:
                        print("  Free cap + all skipped - ending turn")
                        break
                    continue

            # Reset skip counter - we found something to do
            consecutive_skips = 0

            # Building Blocks (the October 27, 2026 sweep): the AI pays what
            # the player pays - an order costing more than the budget left is
            # not placed (the executor refused it, "Need 2, have 1", and the
            # refusal cooled the action type for two turns).
            if not self._order_affordable(world, selected_action["action"], actions_remaining):
                ai_debug(f"  [SKIP] {selected_marshal.name} - {selected_action['action']} "
                         f"costs more than the {actions_remaining} left")
                failed_actions.add(self._fail_key(selected_marshal.name, selected_action))
                consecutive_skips += 1
                if consecutive_skips >= max_consecutive_skips:
                    print("  Budget skip + all skipped - ending turn")
                    break
                continue

            # Execute the action
            marshal_priority = self._get_marshal_priority_for_turn_order(selected_marshal, world)
            print(f"\n  [?/{actions_remaining}] {selected_marshal.name} (priority {marshal_priority}): {selected_action['action']} -> {selected_action.get('target', 'N/A')}")

            result = self._execute_action(selected_action, game_state)

            # Only track SUCCESSFUL actions
            if not result.get("success", False):
                print(f"    [FAILED] {result.get('message', 'Unknown error')[:60]}...")
                # Mark this marshal+action combo as failed so we don't retry it this turn
                failed_actions.add(self._fail_key(selected_marshal.name, selected_action))
                # Record cross-turn cooldown (2 turns before retrying the same
                # order — OCT27-D13(a): keyed by its target)
                self._record_failed_action(selected_marshal.name, selected_action["action"],
                                           target=selected_action.get("target"))
                # Clear any pending intent — the multi-step plan failed
                self._pending_intents.pop(selected_marshal.name, None)
                consecutive_skips += 1
                if consecutive_skips >= max_consecutive_skips:
                    print("  Too many failed actions - ending turn")
                    break
                continue

            # Reset skip counter on success
            consecutive_skips = 0

            action_count += 1
            result["nation"] = nation
            result["action_number"] = action_count
            result["marshal_priority"] = marshal_priority
            results.append(result)

            # R1-4 (slice-4 review round): remember, WITHIN the phase, who
            # has acted — the counter the stagnation rung reads is last
            # phase's, so a corps that drilled a moment ago read as idle
            # and was force-marched out of the drill it had paid for.
            if selected_action["action"] in (
                    "move", "drill", "recruit", "unfortify", "retreat",
                    "form_square", "fortify"):
                self._acted_this_phase.add(selected_action["marshal"])

            # The AI drill fix: a corps that began a drill has done the day's
            # work — P2 cannot cancel it and P8 cannot order it a stance the
            # executor refuses, later in the same phase.
            if (selected_action["action"] == "drill" and result.get("success")):
                self._marshals_done_this_turn.add(selected_action["marshal"])

            # Track successful stance changes to prevent spam
            if selected_action["action"] == "stance_change":
                self._stance_changed_this_turn.add(selected_action["marshal"])

            # PT-F6: latch on the EXECUTED formation (never during evaluation —
            # the ai_square_cooldown stamp inside _evaluate_marshal is the
            # documented anti-pattern this deliberately avoids).
            if selected_action["action"] == "form_square":
                self._squares_formed_this_turn.add(selected_action["marshal"])
                # FA-27 (slice 4): he stands in square — the phase's next
                # evaluation would otherwise find the strike it did not
                # find a moment ago (another corps moved) and break the
                # square it just paid for.
                self._marshals_done_this_turn.add(selected_action["marshal"])

            # Track successful attacks to prevent same attacker→target repetition
            if selected_action["action"] == "attack" and selected_action.get("target"):
                self._attacked_targets_this_turn.add(
                    (selected_action["marshal"], selected_action["target"])
                )
            # F5 (row EP): a SUCCESSFUL walk-in counts against the corps'
            # per-turn share (`movement_range`), read by
            # `_find_undefended_capture` before it offers another.
            if selected_action.get("walk_in"):
                if not hasattr(self, "_walk_ins_this_turn"):
                    self._walk_ins_this_turn = {}
                self._walk_ins_this_turn[selected_action["marshal"]] = (
                    self._walk_ins_this_turn.get(selected_action["marshal"], 0) + 1)

            # Track successful garrison placement (1 per nation per turn cap)
            if selected_action["action"] == "garrison":
                self._garrison_placed_this_turn = True

            # Track locations visited after successful moves (oscillation fix;
            # SFR-D35: after any successful order — `ai_records_the_visit`)
            if ai_records_the_visit(selected_action) and result.get("success"):
                marshal_name = selected_action["marshal"]
                new_loc = world.get_marshal(marshal_name)
                if new_loc:
                    if marshal_name not in self._marshal_visited_locations:
                        self._marshal_visited_locations[marshal_name] = set()
                    self._marshal_visited_locations[marshal_name].add(new_loc.location)

            # Fix #2: Track P7 advances (suppress P8 retreat for this marshal)
            if selected_action["action"] == "move" and action_priority == 7 and result.get("success"):
                self._advanced_this_turn.add(selected_action["marshal"])

            # Track consecutive waits per marshal (wait spam fix)
            if selected_action["action"] == "wait":
                self._consecutive_waits[selected_marshal.name] = self._consecutive_waits.get(selected_marshal.name, 0) + 1
                if self._consecutive_waits[selected_marshal.name] >= 2:  # Design: 2 waits = "nothing useful to do"
                    self._marshals_done_this_turn.add(selected_marshal.name)
                    print(f"    [DONE] {selected_marshal.name} waited twice - skipping for rest of turn")
            else:
                self._consecutive_waits[selected_marshal.name] = 0

            # Determine action cost
            is_free_action_type = not self._action_costs_point(selected_action["action"])
            is_free_action_result = result.get("free_action", False)

            variable_cost = result.get("variable_action_cost")
            if variable_cost is not None:
                actual_cost = variable_cost
                is_free_action = (actual_cost == 0)
            else:
                # July 2026 AI audit (Golden Rule 5): read the SAME cost
                # table the player pays through — the flat literal 1 gave
                # the AI garrison at half the player's 2-AP price and would
                # silently diverge on any future retuning
                if is_free_action_type or is_free_action_result:
                    actual_cost = 0
                else:
                    actual_cost = world.get_action_cost(selected_action["action"])
                is_free_action = is_free_action_type or is_free_action_result

            # Track actions used by this marshal (for fairness - only successful
            # actions). BA2-X2: a corps raised again mid-phase is not on the
            # opening roster the tally was built from — it starts at nothing.
            _tallied = selected_marshal.name
            if a_corps_raised_mid_phase_takes_its_turn():
                actions_used[_tallied] = actions_used.get(_tallied, 0) + 1
            else:
                actions_used[_tallied] = actions_used[_tallied] + 1

            if is_free_action:
                free_action_count += 1
                if is_free_action_result:
                    print("    [FREE] Counter-punch or similar")
                # V2-81: Cap free actions to prevent infinite wait/retreat loops
                if free_action_count >= max_free_actions:
                    print(f"    [FREE CAP] {nation} hit free action limit ({max_free_actions})")
                    # Don't break — only skip further free actions, paid actions still proceed

            # Consume action(s) based on actual cost
            if actual_cost > 0:
                actions_remaining -= actual_cost
                if actual_cost > 1:
                    print(f"    [MULTI-ACTION] Cost {actual_cost} actions")

            # Safeguard: prevent runaway execution
            if action_count >= max_total_actions:
                print(f"  Maximum total actions reached for {nation}")
                break

        # Update attack futility tracker: increment for failed attacks on fortified,
        # reset on success. Prevents endlessly attacking impregnable positions.
        for r in results:
            ai_action = r.get("ai_action", {})
            action = ai_action.get("action", "") if ai_action else r.get("action", "")
            m_name = ai_action.get("marshal", "") if ai_action else r.get("marshal", "")
            if action == "attack" and m_name:
                events = r.get("events", [])
                for e in events:
                    if e.get("type") == "battle":
                        defender_name = e.get("defender", {}).get("name", "")
                        key = f"{m_name}:{defender_name}"
                        if e.get("victor") == m_name or e.get("region_conquered") or e.get("enemy_destroyed"):
                            # Success — reset futility
                            world.ai_attack_futility.pop(key, None)
                        else:
                            # Failed attack — increment futility counter
                            world.ai_attack_futility[key] = world.ai_attack_futility.get(key, 0) + 1
                            count = world.ai_attack_futility[key]
                            if count >= 3:
                                print(f"  [FUTILITY] {m_name} has failed {count}x against {defender_name} -- will avoid if fortified")

        # Fix #1: Update stagnation counters per marshal
        # A marshal is "idle" if they only waited, defended-while-fortified, or changed stance
        # Attacks that achieve nothing (no conquest, no kill) also count as idle
        meaningful_actions = set()  # marshals who took meaningful action
        for r in results:
            ai_action = r.get("ai_action", {})
            action = ai_action.get("action", "") if ai_action else r.get("action", "")
            m_name = ai_action.get("marshal", "") if ai_action else r.get("marshal", "")
            if action == "attack":
                # Only count attack as meaningful if the attacker won, conquered, or destroyed
                events = r.get("events", [])
                achieved_something = attack_achieved_something(events, m_name)
                if achieved_something:
                    meaningful_actions.add(m_name)
                else:
                    print(f"  [STAGNATION] {m_name} attacked but achieved nothing - not counted as meaningful")
            elif action in ("move", "drill", "recruit", "unfortify", "retreat") or (
                    action == "form_square"):
                # R1-4: a square is a decision, not idleness — the tracker
                # marched squared corps out from under the cavalry.
                meaningful_actions.add(m_name)
            elif action == "fortify":
                # Balance patch: fortify is only meaningful if an enemy is
                # within 2 regions — fortifying with no nearby threat is
                # stalling, not defending. (July 2026 AI audit: the old
                # guard also required the marshal to NOT be fortified AFTER
                # a successful fortify — impossible — so this branch was
                # dead code and defensive AI lines self-dismantled through
                # stagnation-forced unfortify on a ~3-turn cycle.)
                marshal_obj = next((m for m in world.get_marshals_by_nation(nation) if m.name == m_name), None)
                if marshal_obj and world.is_enemy_nearby(marshal_obj.location, nation, max_distance=2):
                    meaningful_actions.add(m_name)  # Fortify near enemy is meaningful
                else:
                    print(f"  [STAGNATION] {m_name} fortified but no enemy within 2 regions - not meaningful")

        # Track which marshals appeared in results at all (even non-meaningful)
        marshals_who_acted = set()
        for r in results:
            ai_action = r.get("ai_action", {})
            m_name = ai_action.get("marshal", "") if ai_action else r.get("marshal", "")
            if m_name:
                marshals_who_acted.add(m_name)

        stagnation_forced = getattr(self, '_unfortified_this_turn', set())
        from backend.game_logic import war_plans as _stagnation_war_plans
        for m in world.get_marshals_by_nation(nation):
            if m.name in meaningful_actions:
                if m.name in stagnation_forced:
                    # Stagnation-forced actions only decrement, don't fully reset
                    old = world.ai_stagnation_turns.get(m.name, 0)
                    world.ai_stagnation_turns[m.name] = max(0, old - 1)
                    print(f"  [STAGNATION DECREMENT] {m.name} stagnation-forced action: {old} -> {world.ai_stagnation_turns[m.name]}")
                else:
                    if world.ai_stagnation_turns.get(m.name, 0) > 0:
                        print(f"  [STAGNATION RESET] {m.name} took meaningful action - counter reset")
                    world.ai_stagnation_turns[m.name] = 0
            elif _stagnation_war_plans.planned(world, m):
                # Row IC, Session 4 (IC-14): a man under his court's written
                # orders is not idle — "the stagnation breaker yields to the
                # plan". The counter stays at nothing, so he does not lurch
                # the night his plan ends.
                world.ai_stagnation_turns[m.name] = 0
            elif m.name not in marshals_who_acted:
                # Marshal was SKIPPED entirely (priority 999) — still counts as idle
                old = world.ai_stagnation_turns.get(m.name, 0)
                world.ai_stagnation_turns[m.name] = old + 1
                if world.ai_stagnation_turns[m.name] >= 2:
                    print(f"  [STAGNATION] {m.name} SKIPPED (no action) for {world.ai_stagnation_turns[m.name]} turns")
            else:
                # Took action but not meaningful
                old = world.ai_stagnation_turns.get(m.name, 0)
                world.ai_stagnation_turns[m.name] = old + 1
                if world.ai_stagnation_turns[m.name] >= 2:
                    print(f"  [STAGNATION] {m.name} idle for {world.ai_stagnation_turns[m.name]} turns")

        # Summary logging
        actions_summary = ", ".join([f"{name}: {count}" for name, count in actions_used.items() if count > 0])
        print(f"\n=== {nation} COMPLETE: {action_count} actions taken {{{actions_summary}}} ===")
        return results

    def _select_next_marshal_action(
        self,
        marshals: List[Marshal],
        nation: str,
        world: WorldState,
        actions_used: Dict[str, int],
        failed_actions: set = None
    ) -> Tuple[Optional[Marshal], Optional[Dict], int]:
        """
        Select the next marshal to act using round-robin fairness + turn order.

        Selection logic (AUD-e canonized — this is the SHIPPED sort, held Enemy
        AI at 8.0 across five sweeps; the sort key is ``sort_key`` below):
        1. PAID actions (attack/move/fortify/…) sort before FREE ones
           (wait/status/help) — a marshal who can make progress beats a waiter.
        2. Within a tier: round-robin fairness — fewer actions-used first.
        3. Then marshal_priority (lower = more urgent — "great powers move
           first" + survival situations, from _get_marshal_priority_for_turn_order).
        4. Tiebreaker: alphabetical by name.

        NOTE: ``action_priority`` (the second element _evaluate_marshal returns)
        is passed back to the caller for its own gating/logging, but is
        deliberately NOT a sort key — the paid/free tier + round-robin +
        marshal_priority ordering is authoritative. A marshal is skipped for
        the rest of the turn only after it waits twice or takes the survival
        defend-once fallback (see _marshals_done_this_turn).

        Args:
            marshals: List of this nation's marshals
            nation: Nation name
            world: Current world state
            actions_used: Dict tracking actions used per marshal this turn
            failed_actions: Set of (marshal_name, action[, target]) tuples that have
                already failed (OCT27-D13(a): the target rides with the seam up)

        Returns:
            Tuple of (selected_marshal, action_dict, action_priority)
            Returns (None, None, 999) if no marshal can act
        """
        if failed_actions is None:
            failed_actions = set()

        # Build list of (marshal, action, action_priority, marshal_priority, actions_used)
        candidates = []

        # Get done marshals set (wait spam prevention)
        done_marshals = getattr(self, '_marshals_done_this_turn', set())

        for marshal in marshals:
            # Skip dead marshals (0 or negative strength after heavy losses)
            if marshal.strength <= 0:
                continue

            # Skip debug-frozen marshals (for manual testing)
            if getattr(marshal, '_debug_frozen', False):
                continue

            # Skip marshals who are done for this turn (waited twice)
            if marshal.name in done_marshals:
                continue

            action, action_priority = self._evaluate_marshal(marshal, nation, world)
            # OCT27-D13(a): a refused pick hides only itself — the tree is
            # asked again without it (at most three times); an order a rung
            # that reads no `_admits` gives again ends the re-ask.
            if action and reevaluates_blocked_rung():
                excluded = set()
                while (action and len(excluded) < 3
                       and (self._order_refused(marshal.name, action, failed_actions)
                            or self._guns_would_leave_their_line(marshal, action, action_priority, world)
                            or self._line_would_leave_its_guns(marshal, action, action_priority, world))):
                    signature = order_signature(action)
                    if signature in excluded:
                        break
                    excluded.add(signature)
                    self._excluded_orders = frozenset(excluded)
                    try:
                        action, action_priority = self._evaluate_marshal(marshal, nation, world)
                    finally:
                        self._excluded_orders = frozenset()
            if action:
                # Skip actions that have already failed this turn
                if self._fail_key(marshal.name, action) in failed_actions:
                    continue

                # Skip actions on cross-turn cooldown (failed recently)
                if self._is_action_on_cooldown(marshal.name, action.get("action", ""),
                                               action.get("target")):
                    continue

                # FUN-B5 KEEP: a gun corps that stands with its line gives
                # no march of its own (asked again above; still a march: none)
                if self._guns_would_leave_their_line(marshal, action, action_priority, world):
                    ai_debug(f"  [SKIP] {marshal.name}'s guns stay with their line (no march to {action.get('target')})")
                    continue
                # ... and the last corps of a line does not march off from its
                # guns with the enemy beside them (December 6)
                if self._line_would_leave_its_guns(marshal, action, action_priority, world):
                    ai_debug(f"  [SKIP] {marshal.name} stays with his guns (no march to {action.get('target')})")
                    continue

                # SFR-D35: no hop back onto ground he stood on this phase
                if ai_hop_backtracks(
                        getattr(self, '_marshal_visited_locations', {}).get(marshal.name),
                        action, action_priority):
                    ai_debug(f"  [SKIP] {marshal.name} would backtrack to {action.get('target')}")
                    continue

                # Skip stance changes for marshals who already changed this turn
                if action.get("action") == "stance_change":
                    if self._should_skip_stance_change(action.get("marshal")):
                        continue
                    # `Marshal.can_use_stance` (the sweep): reckless cavalry
                    # whose blood is up refuses the defensive stance at the
                    # executor - Paget was refused twelve times in one run.
                    _allowed, _why = self._stance_allowed(marshal, action.get("target"))
                    if not _allowed:
                        ai_debug(f"  [SKIP] {marshal.name} - {_why}")
                        continue
                    # PT-F6: a marshal standing in square holds his posture —
                    # a stance change would break the formation he just paid
                    # for (the S5-1 fortify guards' missing sibling). P2.5's
                    # break rung owns the deliberate exit; attack/move breaks
                    # stay legal (abandoning the square for a blow is a
                    # choice, fidgeting out of it is farce).
                    if getattr(marshal, 'square_formation', False):
                        ai_debug(f"  [SKIP] {marshal.name} in square — stance change would break it")
                        continue

                marshal_priority = self._get_marshal_priority_for_turn_order(marshal, world)
                used = actions_used.get(marshal.name, 0)
                candidates.append((marshal, action, action_priority, marshal_priority, used))

        if not candidates:
            return None, None, 999

        # Sort candidates:
        # 1. Prioritize PAID actions over FREE actions (attack > wait)
        # 2. Within same action type, use round-robin (fewer actions first)
        # 3. Then by marshal_priority (lower = more urgent)
        # 4. Then alphabetically by name
        #
        # This ensures marshals who want to ATTACK get priority over marshals
        # who can only WAIT, even if the waiter has lower priority number.

        # Identify free actions (don't make progress)
        free_action_types = {"wait", "status", "help"}

        def sort_key(candidate):
            marshal, action, action_priority, marshal_priority, used = candidate
            action_type = action.get("action", "unknown")
            is_free_action = action_type in free_action_types

            # Paid actions (0) sort before free actions (1)
            action_tier = 1 if is_free_action else 0

            # Within same tier, use round-robin fairness
            return (action_tier, used, marshal_priority, marshal.name)

        candidates.sort(key=sort_key)

        # Return the best candidate
        best = candidates[0]
        return best[0], best[1], best[2]  # marshal, action, action_priority

    def _should_skip_stance_change(self, marshal_name: str) -> bool:
        """Check if a stance change should be skipped for this marshal."""
        # _stance_changed_this_turn is initialized per-turn in process_nation_turn()
        stance_set = getattr(self, '_stance_changed_this_turn', set())
        if marshal_name in stance_set:
            ai_debug(f"  [SKIP] {marshal_name} already changed stance this turn")
            return True
        return False

    def _evaluate_marshal(self, marshal: Marshal, nation: str, world: WorldState) -> Tuple[Optional[Dict], int]:
        """
        Evaluate best action for a single marshal.

        Returns:
            Tuple of (action_dict, priority) or (None, 999)
        """
        self._ensure_marshal_indexes(world)
        # ═══════════════════════════════════════════════════════════════════
        # DECISION FLOW (called from _select_next_marshal_action)
        # ═══════════════════════════════════════════════════════════════════
        # process_nation_turn()
        #   └── _select_next_marshal_action() [picks WHO acts]
        #       └── _evaluate_marshal() [picks WHAT they do] ← YOU ARE HERE
        #           └── Returns (action_dict, priority) tuple
        #               └── Executed via command_executor (same as player!)
        #
        # Priority evaluation order (first valid action wins):
        #   INTENT  → Pending multi-step action (e.g., unfortify→capture)
        #   P-1     → Capture current region (standing on undefended enemy territory)
        #   P0      → Engagement (enemy in same region: attack/retreat/wait)
        #   P1      → Retreat recovery (limited actions while recovering)
        #   P2      → Critical survival (<25% strength: flee or defend)
        #   P3      → Threat response (stronger enemy adjacent)
        #   P3.25   → Counter-punch (free attack after defending, cautious only)
        #   P3.5    → Fortification opportunity (unfortify for high-value target)
        #   P4      → Attack opportunity (ratio >= personality threshold)
        #   P4.5    → Capture undefended enemy region (adjacent)
        #   P4.75   → Ally support (move toward outnumbered ally)
        #   P4.9    → Drill to heal (morale < 70, nothing can reach him)
        #   P5      → Fortify (cautious personality only)
        #   P6      → Drill for shock bonus (aggressive personality only)
        #   P7      → Strategic movement (advance or fall back)
        #   P8      → Default (stance adjustment or wait)
        # ═══════════════════════════════════════════════════════════════════
        personality = self._get_effective_personality(marshal, world)

        # Debug: Log marshal state at start of evaluation
        ai_debug(f"Evaluating {marshal.name} ({personality}, {nation})")
        ai_debug(f"  Location: {marshal.location}, Strength: {marshal.strength:,}")
        ai_debug(f"  Stance: {getattr(marshal, 'stance', 'unknown')}")
        ai_debug(f"  Drilling: {getattr(marshal, 'drilling', False)}, Fortified: {getattr(marshal, 'fortified', False)}")

        # ─── OCCUPATION CHECK (Phase 6.2.F) ─────────────────────────────
        # Marshal occupying a fortified region should not act — let occupation tick handle
        if getattr(marshal, 'occupation_region', None):
            ai_debug(f"  {marshal.name}: OCCUPYING {marshal.occupation_region} — skipping evaluation")
            return None, 999

        # ─── INTENT + P-1: IMMEDIATE OBLIGATIONS ─────────────────────────────

        # ════════════════════════════════════════════════════════════
        # INTENT CHECK (Bug #1 Fix): Execute pending intent from previous action
        # If we unfortified to capture a region, now CAPTURE it!
        # ════════════════════════════════════════════════════════════
        # FA-N6 (slice 4): a broken corps executes no stored intent either
        # — the block precedes the limiter, and jumped it.
        # FA-9 (slice 17): nor does a corps still in the recovery window.
        if (marshal.name in self._pending_intents
                and not self._corps_takes_no_ground(marshal)):
            intent = self._pending_intents.pop(marshal.name)
            intent_type = intent.get("intent")
            intent_target = intent.get("target")

            if intent_type == "capture" and intent_target:
                # July 2026 AI audit: a still-FORTIFIED marshal cannot
                # execute the capture (the executor rejects attack-while-
                # fortified, which then banned the marshal from attacking
                # for 2 turns via _record_failed_action). Unfortify first
                # and re-store the intent for the follow-through.
                if getattr(marshal, 'fortified', False):
                    self._pending_intents[marshal.name] = intent
                    ai_debug(f"  INTENT: {marshal.name} still fortified - unfortifying before capture of {intent_target}")
                    return ({
                        "marshal": marshal.name,
                        "action": "unfortify"
                    }, 1)
                # Validate intent is still valid (region still undefended and enemy-controlled)
                region = world.get_region(intent_target)
                from backend.commands.movement_executor import raiding_party_holds_no_ground
                from backend.game_logic.garrison_report import garrison_fights as _intent_garrison_fights
                if (region and region.controller != nation
                        and world.is_at_war(nation, region.controller)
                        # July 2026 AI audit: garrisoned regions need P4.25's
                        # ratio-gated assault, never a blind intent attack.
                        # AAR-D8 (SR-7a): the ONE predicate — a surrendering
                        # detachment is open ground.
                        and not _intent_garrison_fights(region)
                        # VP-R1 (b): a raiding party takes no homeland
                        and not raiding_party_holds_no_ground(marshal, region, world)):
                    defenders = world.get_live_visible_enemies_in_region(intent_target, nation)
                    if not defenders:
                        # Still undefended - execute the capture!
                        print(f"  [INTENT EXECUTED] {marshal.name} capturing {intent_target} (pending from unfortify)")
                        ai_debug(f"  INTENT: Executing pending capture of {intent_target}")
                        return ({
                            "marshal": marshal.name,
                            "action": "attack",
                            "target": intent_target
                        }, 1)  # Priority 1 - high priority for follow-through
                    else:
                        print(f"  [INTENT CANCELLED] {intent_target} now defended by {[d.name for d in defenders]}")
                else:
                    print(f"  [INTENT CANCELLED] {intent_target} no longer valid target")

        # ════════════════════════════════════════════════════════════
        # PRIORITY -1: CAPTURE CURRENT REGION
        # If standing on enemy territory with no enemy marshal present,
        # capture it immediately! (e.g., Prussia starts at British Netherlands)
        #
        # CA8-14 (creative audit, Aug 4 2026): ...but NOT with an army that
        # routed this turn. This rung sat ABOVE the `retreated_this_turn`
        # limiter below and jumped it, so the played campaign produced:
        #   "Deroy retreats from Hungary to Bohemia. No friendly ground lies
        #    open, Sire — Deroy falls back on Bohemia through hostile
        #    country. (44 lost to march) Army begins recovery (currently at
        #    -35% effectiveness)"
        #   "Deroy marches from Bohemia into Bohemia unopposed! Captured:
        #    Austria -> Bavaria"
        # — one line apart, in the same phase. The player's own equivalent
        # guard ("is recovering from retreat and cannot attack") is nested
        # inside a player-nation branch in executor.py and is doubly
        # unreachable for an AI marshal, so this is the seam where the two
        # sides come back into line (GR5). Gating here rather than
        # reordering the block keeps the limiter's own returns — the
        # stance_change/wait pair whose appearance in the transcript proved
        # it was live — exactly as they were.
        # ════════════════════════════════════════════════════════════
        current_region = world.get_region(marshal.location)
        # FA-9 (slice 17): `_corps_takes_no_ground` — the limiter's cases plus
        # the whole recovery window; a fleeing remnant annexes nothing.
        if (current_region and current_region.controller != nation
                and current_region.controller != "Neutral"
                and not self._corps_takes_no_ground(marshal)
                and world.is_at_war(nation, current_region.controller)):
            enemies_here = world.get_live_visible_enemies_in_region(marshal.location, marshal.nation)
            # Region with a garrison that FIGHTS is NOT undefended — requires
            # assault via P4. AAR-D8 (SR-7a): the ONE predicate (a surrendering
            # detachment is open ground; a fighting one is not).
            from backend.game_logic.garrison_report import garrison_fights as _own_garrison_fights
            has_garrison = _own_garrison_fights(current_region)
            from backend.commands.movement_executor import raiding_party_holds_no_ground
            if (not enemies_here and not has_garrison
                    # VP-R1 (b): a raiding party takes no homeland
                    and not raiding_party_holds_no_ground(marshal, current_region, world)):
                # Standing on undefended enemy territory - capture it!
                # Must unfortify first if fortified
                if getattr(marshal, 'fortified', False):
                    ai_debug(f"  P-1: Standing on enemy territory {marshal.location} - unfortifying to capture")
                    self._pending_intents[marshal.name] = {
                        "intent": "capture",
                        "target": marshal.location
                    }
                    return ({
                        "marshal": marshal.name,
                        "action": "unfortify"
                    }, 0)
                if not (getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False)):
                    ai_debug(f"  P-1: Standing on enemy territory {marshal.location} - capturing!")
                    print(f"  [CAPTURE CURRENT] {marshal.name} capturing {marshal.location} (standing on enemy territory)")
                    return ({
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": marshal.location
                    }, 0)

        # ════════════════════════════════════════════════════════════
        # CHECK: Already retreated this turn - limited options
        # Cannot retreat again, but can wait or change to defensive stance
        # ════════════════════════════════════════════════════════════
        if self._corps_is_limited(marshal):
            ai_debug("  Already retreated this turn / broken - limited options")
            print(f"  [RETREATED THIS TURN] {marshal.name} - can only wait/stance change")
            # Switch to defensive if not already
            if getattr(marshal, 'stance', None) != Stance.DEFENSIVE:
                return ({
                    "marshal": marshal.name,
                    "action": "stance_change",
                    "target": "defensive"
                }, 5)  # Low priority since they already retreated
            # Already defensive - just wait
            return ({"marshal": marshal.name, "action": "wait"}, 5)

        # ─── P0-P2: SURVIVAL PRIORITIES ──────────────────────────────────────

        # ════════════════════════════════════════════════════════════
        # PRIORITY 0: ENGAGEMENT CHECK (HIGHEST PRIORITY!)
        # When engaged with enemy in same region, MUST fight or flee.
        # Cannot fortify, drill, change stance, or do anything else!
        # ════════════════════════════════════════════════════════════
        field_in_region = world.get_live_visible_enemies_in_region(marshal.location, marshal.nation)
        # FA-N72 + FA-35: the brakes P4 carries (pair / stub latch / futility).
        enemies_in_region = self._engageable_enemies(
            marshal, field_in_region, nation, world)

        print(f"  [P0 ENGAGEMENT] {marshal.name} at {marshal.location}: enemies = {[e.name for e in enemies_in_region]}")

        if field_in_region and not enemies_in_region:
            # Review round (R1-F1). Slice 2 let an emptied list fall THROUGH
            # P0 on the theory that P4.5 / P7 would give the corps a useful
            # order. They cannot: the executor's engaged rule refuses every
            # attack-elsewhere and every advance while ANY at-war corps
            # shares the province — remnant included — and the refusal
            # wrote a two-turn `attack` cooldown keyed on the ACTION, so the
            # next turn he could not attack the man he was standing on
            # either. Measured on the ambient board: Charles at Milan
            # attacked Ney, fell through to `attack -> Piedmont`, was
            # refused, and took NO action for two of the next three turns.
            # He is engaged and his blow is spent: he holds, and the
            # nation's remaining actions go to corps that can use them.
            print(f"  [P0 ENGAGEMENT] {marshal.name} is engaged and his blow is spent — HOLDS")
            if not hasattr(self, '_marshals_done_this_turn'):
                self._marshals_done_this_turn = set()
            self._marshals_done_this_turn.add(marshal.name)
            return None, 999

        from backend.game_logic import war_plans as _plan_night
        if (enemies_in_region and _plan_night.planned(world, marshal)
                and _plan_night.acted_tonight(world, marshal)):
            # Row IC, Session 4 (IC-14; §2 "one thing a turn"): his written
            # orders moved him tonight (`war_plans.the_pass`) — a line fired, a
            # march walked. The engagement rung does not give him a second
            # blow the same night; survival (below) is still his.
            ai_debug(f"  P0: {marshal.name} acted on his written orders tonight - no second blow")
            enemies_in_region = []
        if enemies_in_region and self._engaged_guns_wait_on_their_line(marshal, world):
            # FUN-B5 KEEP: guns do not lead the blow. The rung below prices
            # every corps of the court in the province and then sends THIS
            # corps in by itself - a gun corps of 1,813 men, its heart at 15,
            # led an attack on 12,177 while the two beaten corps it had
            # counted stood by, and not a man of it was left (the trials'
            # campaigns, Wagram, turn 7). Its line strikes or goes by its own
            # rung; the guns fire in the line's battle, and go when it goes.
            ai_debug(f"  P0: {marshal.name}'s guns leave the blow to their line")
            return None, 999
        if enemies_in_region:
            ai_debug(f"  P0: ENGAGED with {[e.name for e in enemies_in_region]}!")

            # Find weakest enemy (best attack target)
            weakest_enemy = min(enemies_in_region, key=lambda e: e.strength)
            # Use combined allied strength for decision (allies in same region will follow up)
            combined_strength = self._get_combined_strength_in_region(marshal, nation, world)
            # ── CA9-N6: divide by the FIELD, not by one man ─────────────
            # This summed the AI's whole army and divided it by the
            # WEAKEST enemy corps present — so three enemy corps in one
            # province read as a 7:1 walkover, and the AI charged into
            # the other two. Measured across the campaign: twelve failed
            # assaults for a 4.7:1 exchange against ITSELF, which is why
            # Europe reads as busy rather than dangerous.
            #
            # This is the same defender-invisibility defect as CA9-F1 on
            # the other side of the board: the player's muster preview
            # modelled the enemy as one man too. Both now price the
            # committed field. Target choice is unchanged — the weakest
            # is still the sensible man to hit; what changes is what the
            # decision COSTS.
            # Review round (R1-F2): TARGET from the braked list, PRICE over
            # the whole field — a pair-braked corps is still standing there
            # and still reinforces the man being attacked. Filtering it out
            # of the pool priced a 20,700 field as 8,000 (3.5x wrong) and
            # charged it.
            defenders = self._defending_strength_in_region(
                field_in_region)
            # FA-D29: plus what his friends next door will commit.
            defenders += self._muster_price(weakest_enemy, nation, world)
            ratio = combined_strength / defenders if defenders > 0 else 999
            threshold = self._get_mood_adjusted_threshold(marshal, world)

            print(f"  [P0 ENGAGEMENT] {marshal.name} vs {weakest_enemy.name}: ratio={ratio:.2f}, threshold={threshold:.2f}")
            print(f"  [P0 ENGAGEMENT] {marshal.name} fortified={getattr(marshal, 'fortified', False)}, drilling={getattr(marshal, 'drilling', False)}")

            # VP-M1 (GE-D1, Sept 25, 2026): a WOUNDED commander cannot lead
            # an attack — the executor would refuse it (GR5: the same field
            # the player's marshals carry), so the rung stands down instead
            # of spending the court's action on a refusal.
            from backend.game_logic.fortunes_of_war import is_wounded as _is_wounded
            if _is_wounded(marshal, world):
                ai_debug(f"  P0: {marshal.name} is wounded - cannot lead an attack")
                print(f"  [P0 ENGAGEMENT] {marshal.name} WOUNDED - the corps holds under its colonels")
                if getattr(marshal, 'stance', None) != Stance.DEFENSIVE:
                    return ({
                        "marshal": marshal.name,
                        "action": "stance_change",
                        "target": "defensive"
                    }, 0)
                return ({
                    "marshal": marshal.name,
                    "action": "wait"
                }, 0)

            # Check if in retreat recovery (cannot attack while recovering)
            retreat_recovery = getattr(marshal, 'retreat_recovery', 0)
            if retreat_recovery > 0:
                ai_debug(f"  P0: In retreat recovery ({retreat_recovery} turns) - cannot attack!")
                print(f"  [P0 ENGAGEMENT] {marshal.name} in RETREAT RECOVERY - must flee or wait")
                # Try to flee
                retreat_dest = self._find_retreat_destination(marshal, nation, world)
                if retreat_dest:
                    ai_debug(f"  -> P0: Retreat to {retreat_dest} (in recovery)")
                    return ({
                        "marshal": marshal.name,
                        "action": "retreat",
                        "target": retreat_dest
                    }, 0)
                else:
                    # Can't flee - switch to defensive stance and wait
                    if getattr(marshal, 'stance', None) != Stance.DEFENSIVE:
                        ai_debug("  -> P0: Switch to defensive stance (in recovery, can't flee)")
                        return ({
                            "marshal": marshal.name,
                            "action": "stance_change",
                            "target": "defensive"
                        }, 0)
                    ai_debug("  -> P0: Wait (in recovery, can't flee)")
                    return ({
                        "marshal": marshal.name,
                        "action": "wait"
                    }, 0)

            # Check if can attack (not drilling/fortified)
            can_attack = not (getattr(marshal, 'drilling', False) or
                            getattr(marshal, 'drilling_locked', False) or
                            getattr(marshal, 'fortified', False))

            if can_attack and ratio >= threshold:
                # Good odds - ATTACK!
                ai_debug(f"  -> P0: Attack {weakest_enemy.name} (ratio {ratio:.2f} >= threshold {threshold:.2f})")
                print(f"  [P0 ENGAGEMENT] -> ATTACK {weakest_enemy.name}")
                return ({
                    "marshal": marshal.name,
                    "action": "attack",
                    "target": weakest_enemy.name
                }, 0)

            elif can_attack and ratio < threshold:
                # Bad odds but engaged - must retreat or wait
                # Try to find retreat destination
                retreat_dest = self._find_retreat_destination(marshal, nation, world)
                if retreat_dest:
                    ai_debug(f"  -> P0: Retreat to {retreat_dest} (bad odds: {ratio:.2f} < {threshold:.2f})")
                    print(f"  [P0 ENGAGEMENT] -> RETREAT to {retreat_dest}")
                    return ({
                        "marshal": marshal.name,
                        "action": "retreat",
                        "target": retreat_dest
                    }, 0)
                else:
                    # No retreat possible - wait (stuck)
                    ai_debug("  -> P0: Wait (no retreat possible, bad odds)")
                    print("  [P0 ENGAGEMENT] -> WAIT (no retreat)")
                    return ({
                        "marshal": marshal.name,
                        "action": "wait"
                    }, 0)

            else:
                # Cannot attack (fortified/drilling) - must unfortify or wait
                if getattr(marshal, 'fortified', False):
                    ai_debug("  -> P0: Unfortify (engaged but fortified)")
                    print("  [P0 ENGAGEMENT] -> UNFORTIFY")
                    return ({
                        "marshal": marshal.name,
                        "action": "unfortify"
                    }, 0)
                else:
                    # Drilling - wait for it to complete
                    ai_debug("  -> P0: Wait (drilling, cannot attack)")
                    print("  [P0 ENGAGEMENT] -> WAIT (drilling)")
                    return ({
                        "marshal": marshal.name,
                        "action": "wait"
                    }, 0)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 1: RETREAT RECOVERY CHECK
        # ════════════════════════════════════════════════════════════
        retreat_recovery = getattr(marshal, 'retreat_recovery', 0)
        if retreat_recovery > 0:
            ai_debug(f"  P1: In retreat recovery ({retreat_recovery} turns)")
            # Limited actions during recovery
            # Can: move, wait, defend, defensive stance
            # Cannot: attack, fortify, drill, aggressive stance
            action = self._get_recovery_action(marshal, world, nation)
            # FUN-B5 KEEP (December 6): a gun corps rallies WITH its army.
            action = self._guns_rally_with_their_army(marshal, nation, world, action)
            if action:
                ai_debug(f"  -> Recovery action: {action}")
                return (action, 1)
            return (None, 999)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 1.2: THE ROAD HOME (WIN-D3, WAR_WITHDRAWAL_SPEC §4.2)
        # A war this nation was in has ended and this corps is on the wrong
        # side of the new frontier. It walks home, one province a turn,
        # under the corridor the peace granted.
        #
        # This rung exists because GR5 would otherwise be a fiction: the
        # free march order is a `strategic_order`, and `enemy_ai` has never
        # read that field for anything. The AI would be handed a road it
        # could not see and then interned for failing to walk it — measured
        # at three AI corps lost in a 40-turn ambient run, one of them a
        # single march from its own border. Sited just below retreat
        # recovery (a broken corps reforms first) and above everything
        # else, because a treaty's clock outranks opportunism.
        # ════════════════════════════════════════════════════════════
        # SR-2e AAR-10 (GR5): a corps that answered a battle's guns this
        # turn has moved this turn — the road home resumes next turn.
        # VD-C (GR5): a satellite's contingent on the road home walks it the
        # same way — its own road (toward the satellite), not the treaty's.
        from backend.game_logic import contingent as _contingent
        _order_now = getattr(marshal, "strategic_order", None)
        _contingent_home = _contingent.is_contingent_home_order(_order_now)
        if ((withdrawal.is_road_home_order(_order_now) or _contingent_home)
                and not getattr(marshal, "reinforced_this_turn", False)):
            step = (_contingent.contingent_next_step(world, marshal)
                    if _contingent_home else withdrawal.next_step_home(world, marshal))
            if step:
                if _fortified_corps_never_marches() and getattr(marshal, 'fortified', False):
                    # R1-8: a fortified corps is refused the march now; the
                    # treaty's clock outranks the works — leave them first.
                    ai_debug(f"  P1.2: ROAD HOME — {marshal.name} leaves his works to walk")
                    self._unfortified_this_turn.add(marshal.name)
                    return ({
                        "marshal": marshal.name,
                        "action": "unfortify"
                    }, 1)
                ai_debug(f"  P1.2: ROAD HOME — {marshal.name} -> {step}")
                return ({
                    "marshal": marshal.name,
                    "action": "move",
                    "target": step
                }, 1)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 2 (ARTILLERY): SCREEN CHECK
        # Artillery exposed to enemy cavalry without infantry screen
        # must retreat toward nearest friendly infantry for protection.
        # ════════════════════════════════════════════════════════════
        if getattr(marshal, 'artillery', False):
            _exposed = (not self._artillery_has_screen(marshal, nation, world)
                        and self._enemy_cavalry_within_range(marshal, nation, world, max_range=2))
            if not _exposed:
                # FUN-B5 KEEP: the old screen counted foot a province away and
                # feared horse alone — a gun corps stood by itself beside an
                # enemy ARMY and was fallen on (43 such battles in the trials'
                # campaigns, the guns never once the attacker).
                _exposed = self._guns_stand_alone_beside_the_enemy(marshal, nation, world)
            if _exposed:
                retreat_dest = self._find_nearest_friendly_infantry(marshal, nation, world)
                if retreat_dest and retreat_dest != marshal.location:
                    if self._screen_retreat_unfortifies(marshal):
                        # The works come down first (a fortified corps
                        # cannot march - the sweep); the retreat next.
                        ai_debug(f"  P2: ARTILLERY SCREEN — {marshal.name} exposed, unfortifying to reach the screen at {retreat_dest}")
                        return ({"marshal": marshal.name, "action": "unfortify"}, 2)
                    ai_debug(f"  P2: ARTILLERY SCREEN — {marshal.name} exposed, retreating to screen at {retreat_dest}")
                    return ({
                        "marshal": marshal.name,
                        "action": "move",
                        "target": retreat_dest
                    }, 2)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 2: CRITICAL SURVIVAL
        # ════════════════════════════════════════════════════════════
        starting_strength = getattr(marshal, 'starting_strength', marshal.strength)
        if starting_strength > 0:
            strength_ratio = marshal.strength / starting_strength
            if strength_ratio < self.SURVIVAL_THRESHOLD:
                action = self._get_survival_action(marshal, nation, world)
                if action:
                    return (action, 2)

        # ════════════════════════════════════════════════════════════
        # THE WAR PLAN'S GATE (row IC, Session 4 — IC-14; INDEPENDENT_
        # COMMAND_SPEC §10.1): "a literal marshal under a plan is moved by
        # his written orders and by nothing else — except to save his corps,
        # as any corps does, and to fight a battle he is already in. His
        # court's decision logic skips him." Everything ABOVE this line
        # still moves him: the occupation tick, a stored intent, the ground
        # he stands on (P-1), the limited-corps rule, a battle he is in
        # (P0), retreat recovery (P1), the road home (P1.2), the gunner's
        # screen and critical survival (P2). Everything below is his
        # court's judgement, and his orders stand in its place
        # (`war_plans.the_pass`, before this phase). A court whose capital
        # has fallen inside this very phase has no plan from that moment.
        # ════════════════════════════════════════════════════════════
        from backend.game_logic import war_plans as _war_plans
        if (_war_plans.planned(world, marshal)
                and not self._is_capital_lost(nation, world)):
            if (_war_plans.a_planned_man_still_strikes_at_good_odds()
                    and not _war_plans.acted_tonight(world, marshal)):
                # Row FIGHT (an arm, ships down): he keeps today's fighting
                # sense — the P4 rung alone, and one thing a turn.
                strike = self._find_attack_opportunity(marshal, nation, world)
                if strike and self._admits(strike):
                    ai_debug(f"  PLAN: {marshal.name} strikes at good odds: {strike}")
                    return (strike, 4)
            ai_debug(f"  PLAN: {marshal.name} is under his court's written orders - skipped")
            return None, 999

        # ════════════════════════════════════════════════════════════
        # THE GUNS MARCH WITH THEIR ARMY (FUN-B5 KEEP, December 6, 2026 —
        # the gunner's own rung, the first of his court's judgement). The
        # trials' campaigns: Prussia's gun corps sat in Berlin to the end
        # while Brunswick's 57,916 men stood two provinces off; Britain's
        # left its foot in London for Cornwall. A gun corps that stands
        # with no army of its line takes the road to the nearest one.
        # ════════════════════════════════════════════════════════════
        if getattr(marshal, 'artillery', False):
            _to_the_army = self._guns_march_to_their_army(marshal, nation, world)
            if _to_the_army:
                if self._screen_retreat_unfortifies(marshal):
                    # The works come down first (a fortified corps cannot
                    # march - the sweep); the march next.
                    ai_debug(f"  KEEP: {marshal.name}'s guns leave their works to march to their army")
                    return ({"marshal": marshal.name, "action": "unfortify"}, 2)
                ai_debug(f"  KEEP: {marshal.name}'s guns march to their army -> {_to_the_army}")
                return ({"marshal": marshal.name, "action": "move", "target": _to_the_army}, 2)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 2.5: SQUARE FORMATION (Session 67)
        # Infantry-only (not cavalry, not artillery).
        # Form square when cavalry adjacent and no artillery adjacent.
        # Break square when no cavalry adjacent.
        # Anti-oscillation: ai_square_cooldown blocks re-forming for 2 turns.
        # ════════════════════════════════════════════════════════════
        is_infantry = (not getattr(marshal, 'cavalry', False)
                       and not getattr(marshal, 'artillery', False))
        square_wanted = False  # FA-27: remembered here, returned after the strike rungs
        if is_infantry:
            in_square = getattr(marshal, 'square_formation', False)

            # Check for adjacent cavalry and artillery threats
            adj_cavalry = False
            adj_artillery = False
            region_obj = world.get_region(marshal.location)
            if region_obj:
                check_regions = list(region_obj.adjacent_regions) + [marshal.location]
                for check_name in check_regions:
                    for m in world.get_enemies_in_region(check_name, nation):
                        if getattr(m, 'cavalry', False) and m.strength > 0:
                            adj_cavalry = True
                        if getattr(m, 'artillery', False) and m.strength > 0:
                            adj_artillery = True

            if in_square:
                # BREAK square if no cavalry threat
                if not adj_cavalry:
                    ai_debug("  P2.5: No cavalry threat — breaking square")
                    marshal.ai_square_cooldown = 2  # Anti-oscillation cooldown
                    return ({
                        "marshal": marshal.name,
                        "action": "break_square",
                    }, 2)
            else:
                # FORM square if cavalry adjacent, no artillery, and not on cooldown.
                # PT-F6: and never twice in one phase — if this marshal already
                # formed square this phase, his own later action broke it
                # (attack/move/stance change through _auto_break_square), and
                # re-forming is the square-thrash the transcript reads as farce.
                cooldown = getattr(marshal, 'ai_square_cooldown', 0)
                formed_this_phase = marshal.name in getattr(
                    self, '_squares_formed_this_turn', set())
                if (adj_cavalry and not adj_artillery and cooldown <= 0
                        and not formed_this_phase):
                    # FA-27 / FA-N38 (slice 4, Sept 4 2026): THE SQUARE IS THE
                    # LAST WORD OF A PHASE, NOT THE FIRST. Sited here, above
                    # every strike rung, the square was formed and then
                    # broken one action later by the corps' own attack —
                    # measured: [form_square, attack Deroy]; the counter-
                    # punch shape [form_square, attack Murat, fortify,
                    # unfortify, attack Berry, attack Gascony]. Six attack
                    # producers sit below this rung. The want is REMEMBERED
                    # and returned only after every one of them declined
                    # (below P4.5) — no strike computation is duplicated
                    # and the RNG stream is untouched. A fortified or
                    # drilling corps facing cavalry is already protected and
                    # is not asked to trade its works for a square.
                    square_wanted = True

        # ─── P3-P4: DEFENSIVE & TACTICAL PRIORITIES ──────────────────────────

        # ════════════════════════════════════════════════════════════
        # CAPITAL RECAPTURE (elevated P3.7 → priority 2)
        # When the nation has lost its capital, homeland defense fires
        # BEFORE P3 threat response to ensure capital recapture is
        # never blocked by cautious marshals fortifying.
        # ════════════════════════════════════════════════════════════
        capital_lost = self._is_capital_lost(nation, world)
        regions_lost = self._count_lost_regions(nation, world)

        if capital_lost:
            homeland_action = self._find_homeland_defense(marshal, nation, world)
            if homeland_action:
                ai_debug(f"  -> P3.7 CAPITAL RECAPTURE (elevated): {homeland_action}")
                return (homeland_action, 2)  # Priority 2 = survival-level

        # ════════════════════════════════════════════════════════════
        # PRIORITY 3: THREAT RESPONSE
        # When 2+ regions lost, only 1 marshal per nation stays on P3
        # defense — the rest fall through to P3.7 homeland defense.
        # ════════════════════════════════════════════════════════════
        threat_action = self._check_threats(marshal, nation, world)
        # FA-27 (slice 4): while a square is WANTED, P3's fortify / defensive
        # stance change yield to it — the square IS the anti-cavalry
        # posture, and a fortification taken here would forbid it one rung
        # later (measured: `stance_change, fortify` and no square at all).
        # A retreat or any other threat response still passes.
        if (threat_action and square_wanted
                and threat_action.get("action") in ("fortify", "stance_change")):
            ai_debug("  P3: threat response yields to the wanted square")
            threat_action = None
        if threat_action and self._admits(threat_action):
            if regions_lost >= 2 and self._nation_has_threat_responder(nation):
                # Already have a threat responder — this marshal should recapture instead
                ai_debug("  P3: Threat detected but nation already has responder — falling through to P3.7")
            else:
                if regions_lost >= 2:
                    self._threat_responder_assigned.add(nation)
                return (threat_action, 3)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 3.25: COUNTER-PUNCH (FREE ATTACK AFTER DEFENDING)
        # Cautious marshals (Wellington, Davout) get a free attack after
        # successfully defending. This expires at turn end, so use it!
        # ════════════════════════════════════════════════════════════
        # GR1: the shared predicate. This inlined it against the EFFECTIVE
        # personality while every grant site and the helper read the raw
        # one — latent today (no alias can hold the flag) but a split
        # waiting to happen, and it falsified the "one predicate" claim.
        if marshal.has_counter_punch():
            counter_punch_action = self._get_counter_punch_action(marshal, nation, world)
            if counter_punch_action and self._admits(counter_punch_action):
                ai_debug("  P3.25: COUNTER-PUNCH available!")
                ai_debug(f"  -> Counter-punch attack: {counter_punch_action}")
                return (counter_punch_action, 3)  # High priority - FREE and expires
            else:
                ai_debug("  P3.25: Counter-punch available but no adjacent targets")

        # ════════════════════════════════════════════════════════════
        # PRIORITY 3.5: FORTIFICATION OPPORTUNITY CHECK
        # If fortified, check if there's a high-value opportunity worth
        # abandoning fortification for (undefended region, overwhelming odds)
        # RESOLVED: 2-turn refortify cooldown (ai_refortify_cooldown) now set
        # on every unfortify path (CHECK 0/1/2/3 + stagnation). Prevents
        # next-turn re-fortify oscillation. Stagnation counter is the backstop.
        # ════════════════════════════════════════════════════════════
        fortification_opportunity = self._check_fortification_opportunity(marshal, nation, world)
        if fortification_opportunity and self._admits(fortification_opportunity):
            self._unfortified_this_turn.add(marshal.name)
            return (fortification_opportunity, 3)  # High priority - unlocks attack/capture

        # ════════════════════════════════════════════════════════════
        # PRIORITY 3.7: HOMELAND DEFENSE (Balance Patch)
        # Recapture lost territory the nation started with.
        # Higher priority than opportunistic attacks (P4) but lower
        # than immediate threats (P3) and fortification opportunities (P3.5).
        # Now reachable for cautious marshals when 2+ regions lost
        # (P3 only claims 1 threat responder per nation).
        # ════════════════════════════════════════════════════════════
        homeland_action = self._find_homeland_defense(marshal, nation, world)
        if homeland_action and self._admits(homeland_action):
            ai_debug(f"  -> P3.7 Homeland Defense: {homeland_action}")
            return (homeland_action, 3)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 3.8: LIBERATION PRIORITY (WPS-D §13.5)
        # Coalition members with liberation objectives prioritize
        # attacking vassal capitals held by the target nation.
        # ════════════════════════════════════════════════════════════
        liberation_action = self._find_liberation_target(marshal, nation, world)
        if liberation_action and self._admits(liberation_action):
            ai_debug(f"  -> P3.8 Liberation Priority: {liberation_action}")
            return (liberation_action, 3)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 3.9: JEALOUSY GLORY ATTACK (v3.2, spec §9b + EC-N re-pin)
        # A jealous AGGRESSIVE enemy marshal attacks the WEAKEST adjacent
        # at-war enemy — glory-seeking, not strategic (survival priorities
        # P1-P3 already ran above; spec §0.2 item 8). Same +15% solo buff
        # applies through get_attack_modifier (GR5). No advance warning
        # (the warning is a player-facing courtesy).
        # ════════════════════════════════════════════════════════════
        if (getattr(marshal, 'jealous_of', None)
                and marshal.personality == "aggressive"
                and not getattr(marshal, 'fortified', False)
                and not getattr(marshal, 'drilling', False)
                and not getattr(marshal, 'drilling_locked', False)):
            from backend.game_logic.jealousy import find_autonomous_attack_target
            glory_target = find_autonomous_attack_target(world, marshal)
            if glory_target is not None:
                glory_enemy, _glory_region = glory_target
                # DEF-5 §4.1 — Aug 30, 2026 review. NV-5 threaded the crossing
                # gate through P4 / P4.25 / P4.5 and left this rung out, so a
                # jealous marshal ordered an attack across water his own navy
                # does not command. The executor refuses it, and that refusal
                # is not free: the AI's own no-target bookkeeping bans EVERY
                # attack by that marshal for two turns, so one impossible
                # glory-hunt sidelined a corps that had legal targets inland.
                # Same predicate, same origin-awareness (the host rule), GR5.
                if getattr(world, "fleets", None):
                    from backend.game_logic.naval import crossing_allowed
                    if not crossing_allowed(world, nation, marshal.location,
                                            glory_enemy.location):
                        ai_debug("  -> P3.9 skipped: the crossing is barred")
                        glory_target = None
            if glory_target is not None:
                # VP-R1 (c): the same odds gate the player's man obeys —
                # ONE predicate (`jealousy.glory_attack_held_by_the_odds`),
                # the muster's own band. GR5: an AI glory hunt at
                # `unfavorable` odds is held exactly as a French one is.
                from backend.game_logic.jealousy import glory_attack_held_by_the_odds
                if glory_attack_held_by_the_odds(world, self.executor, marshal,
                                                 glory_enemy) is not None:
                    ai_debug("  -> P3.9 held by the odds")
                    glory_target = None
            if (glory_target is not None and p39_reads_the_brakes()
                    and not self._engageable_enemies(
                        marshal, [glory_target[0]], nation, world)):
                # T0-E (GR-35): FA-N72's sibling swept — the glory hunt
                # reads the pair brake, the stub latch and the futility
                # counter through the ONE filter P0 reads (Rule 10). The
                # finder returns a single man, so a braked target drops
                # the rung; the next phase re-reads the board.
                ai_debug("  -> P3.9 held by the brakes (pair / stub / futility)")
                glory_target = None
            if glory_target is not None and self._admits({"action": "attack", "target": glory_target[0].name}):
                ai_debug(f"  -> P3.9 Jealousy Glory Attack: {marshal.name} "
                         f"-> {glory_enemy.name} (weakest adjacent)")
                return ({
                    "marshal": marshal.name,
                    "action": "attack",
                    "target": glory_enemy.name,
                }, 4)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4: ATTACK OPPORTUNITY
        # ════════════════════════════════════════════════════════════
        ai_debug("  P4: Checking attack opportunities...")
        attack_action = self._find_attack_opportunity(marshal, nation, world)
        if attack_action and self._admits(attack_action):
            ai_debug(f"  -> P4 Attack: {attack_action}")
            return (attack_action, 4)
        ai_debug("  P4: No attack opportunity found")

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4.25: GARRISON ASSAULT
        # Attack a capital garrison if adjacent and strength ratio is favorable.
        # Uses attack command — executor handles garrison combat.
        # ════════════════════════════════════════════════════════════
        if not getattr(marshal, 'fortified', False) and not (
            getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False)
        ):
            garrison_action = self._find_garrison_attack(marshal, nation, world)
            if garrison_action and self._admits(garrison_action):
                ai_debug(f"  -> P4.25 Garrison Assault: {garrison_action}")
                return (garrison_action, 4)

        # ─── P4.5-P5: OPPORTUNISTIC PRIORITIES ────────────────────────────────

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4.5: CAPTURE UNDEFENDED ENEMY REGION
        # ════════════════════════════════════════════════════════════
        ai_debug("  P4.5: Checking undefended captures...")
        capture_action = self._find_undefended_capture(marshal, nation, world)
        if capture_action and self._admits(capture_action):
            ai_debug(f"  -> P4.5 Capture: {capture_action}")
            return (capture_action, 4)  # Same priority as attack
        ai_debug("  P4.5: No capture opportunity found")

        # FA-27 (slice 4): the deferred square — every strike rung above
        # declined, the cavalry is still there. Returned at P2.5's own
        # priority; `process_nation_turn` ends the corps' phase on a
        # successful formation (he stands in square).
        if (square_wanted and self._admits({"action": "form_square"})
                and not getattr(marshal, 'fortified', False)
                and not (getattr(marshal, 'drilling', False)
                         or getattr(marshal, 'drilling_locked', False))):
            ai_debug("  P2.5 (deferred): no strike to make — forming square")
            return ({
                "marshal": marshal.name,
                "action": "form_square",
            }, 2)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4.6: COORDINATED ATTACK SETUP
        # Move to stage coordinated attack when solo can't but combined could
        # ════════════════════════════════════════════════════════════
        ai_debug("  P4.6: Checking coordinated attack opportunities...")
        coord_action = self._find_coordinated_attack(marshal, nation, world)
        if coord_action and self._admits(coord_action):
            ai_debug(f"  -> P4.6 Coordinated Attack: {coord_action}")
            return (coord_action, 4)
        ai_debug("  P4.6: No coordination opportunity found")

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4.75: ALLY SUPPORT
        # If an ally is in combat or outnumbered, move to support them
        # This is higher priority than fortifying/drilling
        # ════════════════════════════════════════════════════════════
        ai_debug("  P4.75: Checking ally support opportunities...")
        support_action = self._find_ally_support_opportunity(marshal, nation, world)
        if support_action and self._admits(support_action):
            ai_debug(f"  -> P4.75 Ally Support: {support_action}")
            return (support_action, 4)  # Same priority as attack - helping ally is important
        ai_debug("  P4.75: No ally needs support")

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4.8: CONSOLIDATE WITH ALLIES (weak marshals)
        # If too weak to attack alone, move toward strongest ally
        # ════════════════════════════════════════════════════════════
        consolidate_action = self._consider_consolidation(marshal, nation, world)
        if consolidate_action and self._admits(consolidate_action):
            ai_debug(f"  -> P4.8 Consolidate: {consolidate_action}")
            return (consolidate_action, 5)
        ai_debug("  P4.8: No consolidation needed")

        # ════════════════════════════════════════════════════════════
        # PRIORITY 4.9: DRILL TO HEAL (the AI drill fix, Sept 27, 2026)
        # A debased corps restores its morale where nothing can reach it
        # before the drill ends. Above P5, whose works would lock it out of
        # the drill (FA-R2); below every threat, attack, capital, support
        # and road-home rung.
        # ════════════════════════════════════════════════════════════
        heal_action = self._consider_heal_drill(marshal, nation, world, personality,
                                                current_region)
        if heal_action and self._admits(heal_action):
            ai_debug(f"  -> P4.9 Heal: {heal_action}")
            return (heal_action, 5)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 5: FORTIFICATION (cautious marshals, or any marshal
        # when coalition is active with defensive/cautious posture — R122)
        # ════════════════════════════════════════════════════════════
        from backend.game_logic.coalition import is_coalition_member, is_coalition_active
        coalition_defensive = (
            is_coalition_active(world)
            and is_coalition_member(nation, world)
            and world.active_coalition.get("strategic_posture", "defensive") in ("defensive", "cautious")
        )
        if personality == "cautious" or coalition_defensive:
            # Don't re-fortify if stagnation system just forced unfortify this turn
            # or if re-fortify cooldown is active (prevents fortify→unfortify oscillation)
            refortify_blocked = (
                marshal.name in getattr(self, '_unfortified_this_turn', set())
                or world.ai_refortify_cooldown.get(marshal.name, 0) > 0
            )
            if not refortify_blocked:
                fortify_action = self._consider_fortify(marshal, world)
                if fortify_action and self._admits(fortify_action):
                    return (fortify_action, 5)

        # ─── P6-P7: OFFENSIVE & POSITIONING PRIORITIES ─────────────────────────

        # ════════════════════════════════════════════════════════════
        # PRIORITY 6: DRILLING (aggressive marshals, or any marshal
        # when coalition is active with aggressive posture — R122)
        # ════════════════════════════════════════════════════════════
        coalition_aggressive = (
            is_coalition_active(world)
            and is_coalition_member(nation, world)
            and world.active_coalition.get("strategic_posture", "defensive") == "aggressive"
        )
        if personality == "aggressive" or coalition_aggressive:
            ai_debug("  P6: Checking drill (aggressive marshal or coalition aggressive posture)...")
            drill_action = self._consider_drill(marshal, world)
            if drill_action and self._admits(drill_action):
                ai_debug(f"  -> P6 Drill: {drill_action}")
                return (drill_action, 6)
            ai_debug("  P6: Drill not available")

        # ════════════════════════════════════════════════════════════
        # PRIORITY 6.5: SUPPLY AWARENESS (mild — relocate if over-supplied)
        # Not a panic reaction. AI attacks, retreats, and responds to threats
        # first. If nothing else to do, consider moving to a better-supplied
        # region. If attrition weakens the marshal enough, they'll recruit
        # back to full through the normal admin phase.
        # ════════════════════════════════════════════════════════════
        if current_region:
            supply_move = self._supply_pressure_move(marshal, nation, world, current_region)
            if supply_move and self._admits(supply_move):
                return (supply_move, 6)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 6.75: AI GARRISON PLACEMENT
        # Defensive luxury — garrison vulnerable border regions with
        # excess strength. Max 1 per nation per turn (AP conservation).
        # ════════════════════════════════════════════════════════════
        if not self._garrison_placed_this_turn:
            garrison_action = self._consider_garrison(marshal, nation, world)
            if garrison_action and self._admits(garrison_action):
                ai_debug(f"  -> P6.75 Garrison: {garrison_action}")
                return (garrison_action, 7)  # Score 7 (between drill/supply and strategic move)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 7: STRATEGIC MOVEMENT
        # ════════════════════════════════════════════════════════════
        move_action = self._consider_strategic_move(marshal, nation, world)
        if move_action and self._admits(move_action):
            return (move_action, 7)

        # ════════════════════════════════════════════════════════════
        # PRIORITY 7.4: DEFENSIVE REINFORCEMENT POSITIONING
        # Move adjacent to threatened ally for reinforcement readiness.
        # AI-1: this rung was historically labelled "P4.78" but has always been
        # EVALUATED here — after P7 strategic movement, before P7.5 stagnation —
        # so the 4.78 label misrepresented the decision order (the tier was
        # "decoupled from evaluation order"). Relabelled to P7.4 to match its
        # true position; the returned score stays 7 (load-bearing: the caller's
        # P8-retreat suppression keys off `action_priority == 7`), and the code
        # position is unchanged, so this is a behavior-preserving relabel only.
        # ════════════════════════════════════════════════════════════
        reinforce_action = self._find_defensive_reinforcement_position(marshal, nation, world)
        if reinforce_action and self._admits(reinforce_action):
            ai_debug(f"  -> P7.4 Defensive Reinforcement: {reinforce_action}")
            return (reinforce_action, 7)

        # ─── P7.5: STAGNATION ESCALATION ──────────────────────────────────────

        # ════════════════════════════════════════════════════════════
        # PRIORITY 7.5: STAGNATION BREAKER (Fix #1)
        # If marshal has been idle for multiple turns, escalate behavior
        # ════════════════════════════════════════════════════════════
        stagnation = world.ai_stagnation_turns.get(marshal.name, 0)
        if stagnation >= 2:
            stagnation_action = self._get_stagnation_action(marshal, nation, world, stagnation, personality)
            if stagnation_action and self._admits(stagnation_action):
                ai_debug(f"  -> P7.5 STAGNATION (turn {stagnation}): {stagnation_action}")
                return (stagnation_action, 7)

        # ─── P8: FALLBACK ────────────────────────────────────────────────────

        # ════════════════════════════════════════════════════════════
        # PRIORITY 8: DEFAULT (stance adjustment or wait)
        # Returns None if marshal is already in optimal state - ends turn early
        # ════════════════════════════════════════════════════════════
        default_action = self._get_default_action(marshal, world)
        if default_action and self._admits(default_action):
            return (default_action, 8)

        # No useful action found - marshal is in optimal state
        return (None, 999)

    def _get_recovery_action(self, marshal: Marshal, world: WorldState, nation: str) -> Optional[Dict]:
        """Get action for marshal in retreat recovery (limited options).

        During recovery: can move, wait, defend, defensive stance
        Cannot: attack, fortify, drill, aggressive stance

        Priority:
        1. If recovery destination is locked, move toward it (or wait if arrived)
        2. If no locked destination and enemies threatening, lock destination and move
        3. Switch to defensive stance if not already
        4. Wait

        Bug #2 Fix: Lock recovery destination on first calculation to prevent oscillation.
        """
        # ════════════════════════════════════════════════════════════
        # BUG #2 FIX: Check for locked recovery destination
        # ════════════════════════════════════════════════════════════
        recovery_dest = getattr(marshal, '_recovery_destination', None)

        # A fortified corps cannot march (the movement seam refuses it) and
        # is already in the safest posture recovery can buy - it waits
        # behind its works (the October 27, 2026 sweep: Wellesley's and
        # John's refused "move" cooled the action type for two turns).
        if self._recovery_holds_fortified(marshal):
            return {"marshal": marshal.name, "action": "wait"}

        # If destination is locked, use it
        if recovery_dest:
            # Check if we've arrived at destination
            if marshal.location == recovery_dest:
                ai_debug(f"  P1 Recovery: {marshal.name} arrived at locked destination {recovery_dest}")
                # Arrived - switch to defensive and wait
                current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)
                if current_stance != Stance.DEFENSIVE:
                    return {
                        "marshal": marshal.name,
                        "action": "stance_change",
                        "target": "defensive"
                    }
                return {
                    "marshal": marshal.name,
                    "action": "wait"
                }
            else:
                # Not yet arrived - continue moving toward locked destination
                # DLF-12: Check diplomatic permission — armistice may have been declared
                if (not self._can_ai_move_to(world, marshal.nation, recovery_dest, origin=marshal.location)
                        or self._recovery_dest_blocked(world, nation, recovery_dest)):
                    # Diplomatically barred, or an enemy has since occupied it
                    # ("Cannot move into Orleanais - enemy forces present",
                    # the sweep) - the lock clears and the rung re-picks.
                    ai_debug(f"  P1 Recovery: {marshal.name} locked dest {recovery_dest} now blocked — clearing lock")
                    # IGR-X1 (P1): `del` REMOVED the attribute, and
                    # `Marshal.to_dict` reads `self._recovery_destination`
                    # directly — so the next save or autosave died with
                    # AttributeError. Clear by assignment, the form
                    # `world_state.py` already uses at its own clear site.
                    marshal._recovery_destination = None
                else:
                    ai_debug(f"  P1 Recovery: {marshal.name} moving to locked destination {recovery_dest}")
                    print(f"  [RECOVERY LOCKED] {marshal.name} moving to {recovery_dest} (locked)")
                    return {
                        "marshal": marshal.name,
                        "action": "move",
                        "target": recovery_dest
                    }

        # ════════════════════════════════════════════════════════════
        # No locked destination - check if enemies threatening
        # ════════════════════════════════════════════════════════════
        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        enemies_threatening = False

        marshal_region = world.get_region(marshal.location)
        if marshal_region:
            for enemy in enemies:
                if enemy.strength <= 0:
                    continue
                # Enemy in same region or adjacent = threatening
                if enemy.location == marshal.location or enemy.location in marshal_region.adjacent_regions:
                    enemies_threatening = True
                    break

        # Priority 1: If enemies threatening, calculate and LOCK destination
        if enemies_threatening:
            safe_dest = self._find_retreat_destination(marshal, nation, world)
            if safe_dest and safe_dest != marshal.location:
                # Lock the destination for future evaluations (Bug #2 fix)
                marshal._recovery_destination = safe_dest
                ai_debug(f"  P1 Recovery: {marshal.name} locking destination to {safe_dest}")
                print(f"  [RECOVERY LOCKED] {marshal.name} destination locked to {safe_dest}")
                return {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": safe_dest
                }

        # Priority 2: Switch to defensive if not already
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)
        if current_stance != Stance.DEFENSIVE:
            return {
                "marshal": marshal.name,
                "action": "stance_change",
                "target": "defensive"
            }

        # Priority 3: Wait (already defensive and safe, or can't find destination)
        return {
            "marshal": marshal.name,
            "action": "wait"
        }

    def _get_survival_action(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """Get action for critically wounded marshal (survival mode).

        Bug fix: Previously always returned 'defend' when no adjacent enemy,
        which blocked P3.5 fortification opportunity check and caused
        action monopolization (defend costs 1 AP each time).

        Now checks for fortification opportunities before defaulting to defend,
        and marks marshal as done after one defend to prevent monopolization.
        """
        # Check if enemy adjacent - if so, retreat
        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        enemy_adjacent = False

        marshal_region = world.get_region(marshal.location)
        if marshal_region:
            for enemy in enemies:
                if enemy.location in marshal_region.adjacent_regions:
                    enemy_adjacent = True
                    break

        if enemy_adjacent:
            # Retreat to safety
            retreat_dest = self._find_retreat_destination(marshal, nation, world)
            if retreat_dest:
                return {
                    "marshal": marshal.name,
                    "action": "retreat",
                    "target": retreat_dest
                }

        # No immediate threat - check if fortified with opportunity to capture
        if getattr(marshal, 'fortified', False):
            fortification_opportunity = self._check_fortification_opportunity(marshal, nation, world)
            if fortification_opportunity:
                ai_debug("  P2+P3.5: Survival mode but found fortification opportunity - unfortifying")
                return fortification_opportunity

        # No immediate threat, no opportunity - defend (once, then done)
        # Mark marshal as done to prevent action monopolization
        if not hasattr(self, '_marshals_done_this_turn'):
            self._marshals_done_this_turn = set()
        self._marshals_done_this_turn.add(marshal.name)
        # The ONE defend predicate (the sweep): a corps already DEFENSIVE
        # behind its works has nothing to defend harder - the executor
        # refused "defend" about forty times in the ambient runs.
        if self._survival_defend_refused(marshal):
            return {"marshal": marshal.name, "action": "wait"}
        return {
            "marshal": marshal.name,
            "action": "defend"
        }

    def _evaluate_target_ratio(self, base_ratio: float, target: Marshal, world: WorldState = None) -> float:
        """
        Evaluate effective attack ratio considering target's tactical state.

        Factors in:
        - Drilling targets: +25% (they have -25% defense penalty)
        - Fortified targets: penalty equal to fortify bonus
        - Low morale targets: up to +50% bonus (scales with how low)
        - Exposed retreating targets: +30% (just retreated, no ally to cover)

        Args:
            base_ratio: Raw strength ratio (attacker / defender)
            target: Target marshal to evaluate
            world: World state for checking covering allies

        Returns:
            Effective ratio for decision making
        """
        effective_ratio = base_ratio
        bonuses_applied = []

        if world:
            self._ensure_marshal_indexes(world)

        # Drilling targets are vulnerable (-25% defense penalty)
        is_drilling = getattr(target, 'drilling', False) or getattr(target, 'drilling_locked', False)
        if is_drilling:
            effective_ratio *= 1.25  # +25% effective advantage
            bonuses_applied.append("DRILLING +25%")

        # Fortified targets are harder to attack
        # Balance: cap at 20% to prevent distorted ratios (max_fortify_bonus is 15-20%)
        fortify_bonus = min(getattr(target, 'defense_bonus', 0), 0.20)
        if fortify_bonus > 0:
            # Reduce effective ratio by fortify bonus (e.g., 15% fortify = 0.85 multiplier)
            effective_ratio *= (1.0 - fortify_bonus)
            bonuses_applied.append(f"FORTIFIED -{int(fortify_bonus * 100)}%")

        # Low morale targets are easier (scale up to +50% for 0 morale)
        target_morale = getattr(target, 'morale', 100)
        if target_morale < 50:
            morale_bonus = (50 - target_morale) / 100.0  # 0.0 to 0.5
            effective_ratio *= (1.0 + morale_bonus)
            bonuses_applied.append(f"LOW_MORALE +{int(morale_bonus * 100)}%")

        # EXPOSED RETREATING TARGET: Just retreated and no ally to cover (+30%)
        if getattr(target, 'retreated_this_turn', False) and world:
            # FUNB6-24 (row FUN, FUN-B6, the review, December 7, 2026): with SCREEN
            # up the court reckons the cover as the battle fights it — the ONE
            # rule (`combat_executor.covering_ally`): only a corps of the line
            # covers a retreat. This list was a copy of the old rule: a gun corps
            # or a remnant beside a beaten man left him covered here while the
            # battle found him exposed. Down: the old list, as before.
            from backend.models.world_state import only_a_corps_covers_a_retreat
            if only_a_corps_covers_a_retreat():
                from backend.commands.combat_executor import covering_ally
                covering_candidates = [c for c in (covering_ally(world, target),) if c is not None]
            else:
                # Check if there's a covering ally in the same region
                covering_candidates = [
                    m
                    for m in world.get_friendly_marshals_in_region_indexed(
                        target.location,
                        target.nation,
                        exclude_name=target.name,
                    )
                    if m.strength > 0
                    and not getattr(m, 'retreated_this_turn', False)
                ]
            if not covering_candidates:
                # EXPOSED - no ally to cover!
                effective_ratio *= 1.30  # +30% bonus for vulnerable target
                bonuses_applied.append("EXPOSED_RETREATING +30%")

        # OVERWATCH (Session 68): Enemy artillery in target's region penalizes attacker
        # -3% per non-broken, non-moved artillery (capped at 3 = -9%)
        if world:
            enemy_art_in_target = sum(
                1
                for m in world.get_friendly_marshals_in_region_indexed(target.location, target.nation)
                if getattr(m, 'artillery', False)
                and m.strength > 0
                and not getattr(m, 'broken', False)
                and not getattr(m, 'retreated_this_turn', False)
                and getattr(m, 'retreat_recovery', 0) == 0
                and not getattr(m, 'moved_this_turn', False)
            )
            capped_art = min(enemy_art_in_target, 3)
            if capped_art > 0:
                effective_ratio *= (1.0 - capped_art * 0.03)
                bonuses_applied.append(f"OVERWATCH -{capped_art * 3}%")

        # NP-2 THE FEAR (NAPOLEON_SPEC §5.2 — the Trachenberg Plan,
        # seventeen years early): the AI avoids battle where a sovereign
        # stands. Property-keyed (GR5 — a French AI corps fears an enemy
        # sovereign identically); covers every rung that prices a defended
        # stack through this evaluator (P4 engaged+ranged, P3.25). P0
        # (already-engaged) deliberately untouched — a battle already
        # joined is not re-litigated by fear. The factor READS the
        # sovereign's imperial grip: full fear while the throne stands,
        # fading to nothing as his authority collapses — the aura of
        # invincibility is EARNED state, and losses erode it (user
        # direction, Aug 15 2026: "his losses have weight").
        if world:
            sovereign_in_stack = None
            for m in world.get_friendly_marshals_in_region_indexed(
                    target.location, target.nation):
                # NP-V (adversarial review, confirmed): this predicate must
                # match the AURA's audience (combat_executor's `eligible`
                # set) — the fear is the enemy's response to the aura, so
                # a routed Emperor who grants NO +10% must not still
                # frighten them off. The overwatch scan a few lines above
                # already uses exactly this filter; the omission here was
                # oversight, not design, and it shielded the NP-4 Peril
                # arc at the one moment the enemy should pounce.
                if (getattr(m, 'is_sovereign', False) and m.strength > 0
                        and not getattr(m, 'broken', False)
                        and not getattr(m, 'retreated_this_turn', False)
                        and getattr(m, 'retreat_recovery', 0) == 0):
                    sovereign_in_stack = m
                    break
            if sovereign_in_stack is not None:
                fear = sovereign_fear_factor(world, sovereign_in_stack.nation)
                if fear < 1.0:
                    effective_ratio *= fear
                    bonuses_applied.append(
                        f"EMPEROR_PRESENT -{round((1.0 - fear) * 100)}%")
                else:
                    bonuses_applied.append("EMPEROR_AURA_BROKEN +0%")

        # Floor at 0 (shouldn't happen, but be safe)
        effective_ratio = max(0.0, effective_ratio)

        if bonuses_applied:
            ai_debug(f"      Target evaluation: {target.name} - {', '.join(bonuses_applied)}")
            ai_debug(f"        Base ratio: {base_ratio:.2f} -> Effective: {effective_ratio:.2f}")

        return effective_ratio

    def _check_threats(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """Check for threats and respond appropriately."""
        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        marshal_region = world.get_region(marshal.location)

        if not marshal_region:
            return None

        # Find adjacent enemies
        adjacent_enemies = []
        for enemy in enemies:
            if enemy.location in marshal_region.adjacent_regions:
                adjacent_enemies.append(enemy)
            elif enemy.location == marshal.location:
                # Enemy in same region! Must respond
                adjacent_enemies.append(enemy)

        if not adjacent_enemies:
            return None

        if _corps_is_drilling(marshal):
            # R1-5: the executor refuses a drilling corps every stance
            # change and fortify (a 2-turn cooldown each — six of the
            # shipped board's seven remaining refusals); leave him to it.
            return None

        # Check if any enemy is stronger
        strongest_enemy = max(adjacent_enemies, key=lambda e: e.strength)

        personality = self._get_effective_personality(marshal, world)
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)

        if strongest_enemy.strength > marshal.strength:
            # Stronger enemy adjacent
            # R122: Coalition defensive/cautious posture allows any personality to fortify
            from backend.game_logic.coalition import is_coalition_member, is_coalition_active
            coalition_defensive = (
                is_coalition_active(world)
                and is_coalition_member(nation, world)
                and world.active_coalition.get("strategic_posture", "defensive") in ("defensive", "cautious")
            )
            if personality == "cautious" or coalition_defensive:
                if _cavalry_under_the_limit(marshal):
                    # R1-7: the limit forced this horse OUT of DEFENSIVE at
                    # turn start (-3 trust, -10% defence on the flip) and this
                    # rung bought it straight back for 2 AP — measured on
                    # Paget, twice in seven turns. Cavalry is not parked.
                    return None
                # Switch to defensive
                if current_stance != Stance.DEFENSIVE:
                    return {
                        "marshal": marshal.name,
                        "action": "stance_change",
                        "target": "defensive"
                    }
                # Already defensive - fortify if not already
                # Respect stagnation anti-oscillation guards
                refortify_blocked = (
                    marshal.name in getattr(self, '_unfortified_this_turn', set())
                    or world.ai_refortify_cooldown.get(marshal.name, 0) > 0
                )
                if not refortify_blocked:
                    # Artillery should bombard, not fortify — let P4 handle
                    if getattr(marshal, 'artillery', False):
                        return None
                    # PC-3 balance half (quiet-France played campaign, Aug 3
                    # 2026): don't fortify with an enemy standing in the same
                    # region. This rung folds same-region enemies into its
                    # "adjacent" list (see above) and so was the ONE fortify
                    # site in this file without the engaged guard that P5
                    # (:3703) and both P8 arms (:4174, :4274) already carry.
                    # P0 unfortifies an engaged fortified marshal
                    # UNCONDITIONALLY, so the pair was self-cancelling by
                    # construction: fortify, then unfortify, 2 of 4 AP spent
                    # for no state change — 41 occurrences in 42 turns.
                    #
                    # This is not the reverted latch. That one blocked the
                    # UNFORTIFY, taking away the AI's escape from a fortified
                    # position and collapsing the AI-V §4.7 variance
                    # signature. This blocks a fortify that P0 was always
                    # going to undo, so no reachable state is removed — only
                    # the round trip to it. Exactly the S5-1 argument one
                    # line below, applied to the same rung.
                    if self._get_hostile_marshals_in_same_region(marshal, world):
                        return None
                    # SR-7a: the one fortify site that never read the
                    # re-fortify cooldown — the dither's return road.
                    if A_HELD_CORPS_IS_NOT_IDLE and (
                            marshal.name in getattr(self, '_unfortified_this_turn', set())
                            or world.ai_refortify_cooldown.get(marshal.name, 0) > 0):
                        ai_debug(f"  P2: {marshal.name} on re-fortify cooldown — no fortify")
                        return None
                    # S5-1: never fortify while holding square — breaking a valid
                    # square to fortify (then re-forming next turn) is a
                    # self-cancelling loop that burns nation-turns.
                    if (not getattr(marshal, 'fortified', False)
                            and not getattr(marshal, 'square_formation', False)):
                        return {
                            "marshal": marshal.name,
                            "action": "fortify"
                        }
                # If blocked from fortifying, fall through to let P4+ handle it
            # Aggressive marshals might still attack (handled in attack priority)

        return None

    @staticmethod
    def _corps_is_limited(marshal: Marshal) -> bool:
        """FA-N6 (slice 4, Sept 4 2026): the limiter's predicate — a corps
        that ROUTED this turn, or is BROKEN.

        `_evaluate_marshal` never read the acting marshal's own `broken`:
        measured on the legacy fixture, a broken 1,000-man corps went P-1
        `attack Lyon` and took the province; on the 1805 board a broken
        20,000-man Mack DRILLED. The player's broken marshal is refused
        everything but recruitment (executor.py's player-only branch) — the
        stagnation / liberation / consolidation rungs already refuse a
        broken corps, the attack and capture rungs did not. The AI's
        limiter still hands him the defensive stance change / wait pair
        (an action the player cannot take; recorded, accepted).
        """
        if getattr(marshal, "retreated_this_turn", False):
            return True
        return bool(getattr(marshal, "broken", False))

    @staticmethod
    def _corps_takes_no_ground(marshal: Marshal) -> bool:
        """FA-9 (slice 17): the predicate the two CAPTURE rungs read — the
        limiter's own cases PLUS the whole retreat-recovery window.

        Deliberately not folded into `_corps_is_limited`: that predicate also
        gates the limiter arm (stance/wait), and widening it would stop the
        P1 recovery flight for every beaten AI corps — a balance change this
        row does not own. Here only the ANNEXATION is refused; the corps may
        still walk to safety, and what it walks onto, it does not take
        (the shared `movement_executor` seam reads the same
        `Marshal.in_retreat_recovery`)."""
        if EnemyAI._corps_is_limited(marshal):
            return True
        in_recovery = getattr(marshal, "in_retreat_recovery", None)
        return bool(in_recovery()) if callable(in_recovery) else False

    def _stagnation_can_strike(self, world: WorldState, nation: str,
                               origin: str, dest: str) -> bool:
        """FA-N80 (slice 4): the stagnation breaker reads the crossing gate
        every other attack rung reads. Measured: Castanos boxed at Normandy
        ordered `attack Moore` at London, refused ("the Royal Navy commands
        the water"), and wrote himself a two-turn attack cooldown."""
        if not getattr(world, "fleets", None):
            return True
        from backend.game_logic.naval import crossing_allowed
        return bool(crossing_allowed(world, nation, origin, dest))

    def _lead_barred_from_field(self, marshal: Marshal, enemy: Marshal,
                                world: WorldState) -> bool:
        """T0-D (GR-7): the PLAYER's rule for the player's own lead —
        DDB-14's neutral arm, `combat_executor.field_on_peace_soil`: no corps
        of the player's nation takes the field on soil the player is at peace
        with. Inert for every court (the predicate answers None for a
        non-player marshal — the AI keeps PT-F1), so it bites only where the
        courts' tree drives the player's nation: the review's AI-France
        harness (`tools/ai_france_sweep.py`, about 27 refused attacks a
        campaign in its steward arm). (`decide_single_action` refuses a
        marshal of the player's nation — row IC, Session 2b.) Read by P4, the counter-punch, the ally
        support strike and the surrounded strike — the rungs that pick a
        field away from the corps' own province."""
        if marshal.nation != getattr(world, "player_nation", None):
            return False
        from backend.commands.combat_executor import field_on_peace_soil
        return field_on_peace_soil(None, marshal, enemy.location, world,
                                   enemy.nation) is not None

    def _engageable_enemies(self, marshal: Marshal, enemies, nation: str,
                            world: WorldState) -> List[Marshal]:
        """FA-N72 + FA-35: the co-located enemies this corps may still
        engage THIS turn.

        Two brakes, the first of which P4 has carried since CA9-N7 and the
        engagement rungs never read:

        * the PAIR brake — this marshal has already attacked that enemy this
          turn (the `_attacked_targets_this_turn` set P4 reads at its own
          filter). Measured: with the pair stamped and futility at 9, P4
          returned None while P0 still returned `attack`;
        * the STUB latch — a hostile corps under `STUB_STRENGTH_FLOOR` that
          ANY corps of this nation has already attacked this turn is one
          corps' business. Measured on the 1805 board: three Austrian corps
          co-located with a 500-man Massena spent FOUR of the nation's six
          actions on him (500 -> 232 -> 134 -> 73 -> 0) while an empty
          French province stood adjacent; the remaining corps now fall to
          P4.5 / P7 and go somewhere useful.

        The futility counter (the third brake, review round Sept 4 2026 —
        FA-N72's "forever across turns" half): a defender this corps has
        failed against ATTACK_FUTILITY_LIMIT times is dropped here as P4
        drops him. It is inert against a STUB by construction (reset on
        every victory and whenever the target falls below half strength),
        which is why slice 2 left it out; it is the non-stub grind it
        exists for. Nation-scoped so an AI-run player nation (the harness
        reuses the tree) never reads another court's pairs.

        Readers (T0-E, the November 6, 2026 review — FA-N72's sibling
        sweep): P0, P4's engaged arm, `_get_default_action`, and now P3.9's
        glory hunt (GR-35, seam `p39_reads_the_brakes`) and the stagnation
        breaker's two attack arms (GR-1, seam `desperation_reads_the_brakes`).
        P4.25's garrison storm reads the pair stamp directly — its target
        is a region name, not a Marshal (GR-36, seam `storms_read_the_pair`).
        """
        from backend.commands.strategic import ATTACK_FUTILITY_LIMIT
        # FA-S2-D1: P0 reads the WORLD's occupancy lookup and hands it
        # here, so this is where the wait meets the co-located corps —
        # measured: with the filter on the three lookups alone, Charles's
        # attack raised the question and Mack's and John's answered it in
        # the same phase (3,000 -> 1,075 -> captured).
        enemies = [e for e in enemies if not self._freshly_asked(e, world)]
        # EAD-7 / EC-9 (the October 27, 2026 sweep): a fellow of the standing
        # league is never engaged, whatever their own wars - the executor
        # refused the strike and P4 already skipped it; P0 and P8 did not.
        fellows = engagement_fellows(world, nation)
        if fellows:
            enemies = [e for e in enemies if e.nation not in fellows]
        attacked = getattr(self, '_attacked_targets_this_turn', None) or set()
        futility = (getattr(world, "ai_attack_futility", None) or {})
        if not attacked and not futility:
            return enemies
        out: List[Marshal] = []
        for enemy in enemies:
            if (marshal.name, enemy.name) in attacked:
                ai_debug(f"    brakes: {marshal.name} already attacked {enemy.name} this turn")
                continue
            if enemy.strength < STUB_STRENGTH_FLOOR and any(
                    target == enemy.name
                    and getattr(world.marshals.get(attacker), "nation", None) == nation
                    for attacker, target in attacked):
                ai_debug(f"    brakes: {enemy.name} is a remnant already engaged by {nation} this turn")
                continue
            if futility.get(f"{marshal.name}:{enemy.name}", 0) >= ATTACK_FUTILITY_LIMIT:
                ai_debug(f"    brakes: {marshal.name} has failed {ATTACK_FUTILITY_LIMIT}+ times against {enemy.name}")
                continue
            out.append(enemy)
        return out

    def _get_counter_punch_action(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Get counter-punch attack action for cautious marshals.

        Counter-punch is a FREE attack after successfully defending.
        Can only target adjacent enemies.
        """
        # Check if marshal can actually attack (not drilling, fortified, etc.)
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            ai_debug(f"    {marshal.name} cannot counter-punch - drilling")
            return None

        if getattr(marshal, 'fortified', False):
            ai_debug(f"    {marshal.name} cannot counter-punch - fortified (must unfortify first)")
            return None

        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        # EAD-7 / EC-9: never a league fellow (the sweep).
        fellows = engagement_fellows(world, nation)
        if fellows:
            enemies = [e for e in enemies if e.nation not in fellows]
        ai_debug(f"    🎯 Valid targets for {nation}: {[e.name for e in enemies]}")
        marshal_region = world.get_region(marshal.location)

        if not marshal_region:
            return None

        # Find adjacent enemies only (counter-punch is immediate retaliation)
        adjacent_enemies = []
        for enemy in enemies:
            if enemy.strength > 0 and enemy.location in marshal_region.adjacent_regions:
                # NV-4 review: `adjacent_regions` includes sea links, so a
                # cautious marshal in London kept offering a counter-punch
                # across the Channel — refused at the executor every time
                # (the square-thrash log's own failure shape). The crossing
                # gate reads the host rule too, so the retaliation stays a
                # LAND reflex unless the water is genuinely open.
                if getattr(world, "fleets", None):
                    from backend.game_logic.naval import crossing_allowed
                    if not crossing_allowed(world, nation, marshal.location,
                                            enemy.location):
                        ai_debug(f"    P3.25: {enemy.name} is across barred water")
                        continue
                if self._lead_barred_from_field(marshal, enemy, world):
                    continue  # T0-D (GR-7)
                adjacent_enemies.append(enemy)

        if not adjacent_enemies:
            ai_debug(f"    {marshal.name} has counter-punch but no adjacent enemies (checked {len(enemies)} total enemies)")
            return None

        # Select best target using smarter evaluation
        best_target = None
        best_effective_ratio = 0

        # FA-N7 (slice 4, Sept 4 2026): the free blow had no odds floor and
        # was priced against ONE man. Measured: a cautious John (20k)
        # counter-punched a 60,000-man Massena at ratio 0.33 — 20,000 ->
        # 11,443, retreating — and with two 15k corps in the province he
        # picked the one-man 1.33 while P4 priced the 30k field at 0.67 and
        # declined. The field is priced as P0/P4 price it, and the mood
        # threshold is the floor — drawn only when a target exists, so the
        # RNG stream moves only where a decision is actually made.
        floor = (self._get_mood_adjusted_threshold(marshal, world))
        for enemy in adjacent_enemies:
            field = self._defending_strength_in_region(
                self._get_hostile_marshals_in_region(enemy.location, nation, world)
            ) or enemy.strength
            # R1-1: the helper excludes broken and retreated corps —
            # when the TARGET is the retreated one, the price was
            # whoever else stood there (a 5k friend for a 30k Ney,
            # ratio 4.0 where the board said 0.57). P4's own guard.
            field = max(field, int(enemy.strength))
            # FA-D29: plus what his friends next door will commit.
            field += self._muster_price(enemy, nation, world)
            base_ratio = marshal.strength / field if field > 0 else 999
            effective_ratio = self._evaluate_target_ratio(base_ratio, enemy, world)
            ai_debug(f"    Counter-punch target: {enemy.name} (base={base_ratio:.2f}, effective={effective_ratio:.2f})")

            if effective_ratio > best_effective_ratio:
                best_effective_ratio = effective_ratio
                best_target = enemy

        if best_target is not None and best_effective_ratio < floor:
            ai_debug(f"    Counter-punch declined: best {best_effective_ratio:.2f} under floor {floor:.2f}")
            print(f"  [COUNTER-PUNCH] {marshal.name} keeps his blow — the field at "
                  f"{best_target.location} is {best_effective_ratio:.2f} against a floor of {floor:.2f}")
            return None

        if best_target:
            ai_debug(f"    Counter-punch selected: {best_target.name} (effective ratio: {best_effective_ratio:.2f})")
            # Note: The attack will be marked as counter-punch in executor and won't consume action
            return {
                "marshal": marshal.name,
                "action": "attack",
                "target": best_target.name
            }

        return None

    def _get_combined_strength_in_region(self, marshal: Marshal, nation: str, world: WorldState) -> int:
        """Get total strength of all friendly marshals in marshal's region.

        Used for attack DECISION-MAKING only — the actual attack is still
        single marshal. This prevents AI from thinking it's too weak when
        it has allies ready to follow up.
        """
        self._ensure_marshal_indexes(world)
        return marshal.strength + sum(
            other.strength
            for other in world.get_friendly_marshals_in_region_indexed(
                marshal.location,
                nation,
                exclude_name=marshal.name,
            )
            if not getattr(other, 'broken', False)
            and not getattr(other, 'retreated_this_turn', False)
        )

    def _muster_price(self, target, nation: str, world) -> int:
        """FA-D29 (slice 17, Phase 2): what the target's FRIENDS will commit
        when he is attacked — the defender's muster forecast, read off the
        executor's own preview summer (`_defender_muster` /
        `_committed_reinforcement_strength(expected_at=...)`, never a copy),
        read as GROUND TRUTH — the player's own odds band reads the enemy
        muster the same way (CA9-F1: a safety gate, not intel surfaced), so
        GR5 gives the AI the same gate. Measured on the row's own geometry: a 100,000-man
        Moore priced a 500-man Ney at Paris as 200:1 while Davout's 48,000
        stood one province over and arrived — the honest price is 2.9:1."""
        combat = getattr(self.executor, "_combat", None)
        if combat is None or target is None:
            return 0
        # S14E-X216: the man who will stand, as the player's muster reads him.
        target = priced_defender(world, target)
        try:
            # S14E-D12 / S14E-X76 (S14f p3): the corps already standing in
            # the target's province are in the field sum the caller prices,
            # so the term counts the MARCHERS only (`marchers_only`) - on the
            # exact per-outcome mean where the defender's outcome set exists
            # (`_defender_mean_exact`: each arrival outcome under its own
            # coordination, which the one-stamp price below never carried on
            # the AI's side), else the one-stamp mean, byte for byte.
            joining, committed = combat._defender_muster(
                target, world, marchers_only=True)
        except Exception as exc:
            report(exc, "enemy_ai.EnemyAI._muster_price: combat._defender_muster")
            return 0
        # Only the friends who would MARCH: a corps already standing in the
        # target's province is in the field sum the caller prices (the
        # CA9-N6 rung reads every visible enemy there), so counting it here
        # again would price the same men twice — measured on the artillery
        # pin: a 25,000 cavalry corps declined a 30,000 field read as 39,000.
        joining = [m for m in joining
                   if getattr(m, "location", None) != getattr(target, "location", None)]
        if not joining:
            return 0
        # Ground truth, not the acting court's intel: the player's own odds
        # band reads the defender's muster the same way (the CA9-F1 call
        # site: "a safety gate on the player's own marshal, not enemy intel
        # surfaced ... under-protecting in fog is the wrong failure
        # direction"), and GR5 gives the AI the same gate. Printed figures
        # elsewhere stay fog-legal; this is a decision, not a display.
        return int(committed)

    @staticmethod
    def _defending_strength_in_region(defenders) -> int:
        """CA9-N6: the field the attacker would actually meet.

        The mirror of `_get_combined_strength_in_region`, and the AI's half
        of the same defender-invisibility defect CA9-F1 fixed on the
        player's muster preview: both rungs summed the acting nation's
        WHOLE army and divided it by ONE enemy marshal — P4 by the named
        target, P0 by the WEAKEST corps present. Three enemy corps in a
        province therefore read as a walkover, and the AI charged into the
        other two: twelve failed assaults over the played campaign, for a
        4.7:1 exchange against itself.

        Same exclusions as the friendly sum, so the two sides are counted
        by the same rule: a broken corps and one that has already
        retreated this turn are not part of the field.
        """
        return sum(
            int(getattr(d, "strength", 0) or 0)
            for d in (defenders or [])
            if int(getattr(d, "strength", 0) or 0) > 0
            and not getattr(d, "broken", False)
            and not getattr(d, "retreated_this_turn", False)
        )

    def _find_attack_opportunity(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """Find a valid attack target based on personality."""
        # Check if already drilling (cannot attack)
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            ai_debug(f"    {marshal.name} cannot attack - drilling")
            return None

        # Check if fortified (must unfortify before attacking)
        if getattr(marshal, 'fortified', False):
            ai_debug(f"    {marshal.name} cannot attack - fortified")
            return None

        # Artillery can't attack after moving (guns not set up)
        if getattr(marshal, 'artillery', False) and getattr(marshal, 'moved_this_turn', False):
            ai_debug(f"    {marshal.name} cannot attack - artillery moved this turn")
            return None

        # Artillery: check bombardment limit before attempting ranged attack
        # P0 handles same-region engagement; at P4, all artillery targets are ranged
        if getattr(marshal, 'artillery', False):
            if getattr(marshal, 'bombardments_this_turn', 0) >= 2:
                ai_debug(f"    P4: {marshal.name} at bombardment limit — skipping ranged attack")
                return None  # Fall through to P5+ (positioning)

        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        ai_debug(f"    🎯 All enemies of {nation}: {[(e.name, e.location, e.strength) for e in enemies]}")
        marshal_region = world.get_region(marshal.location)
        self._ensure_marshal_indexes(world)

        if not marshal_region:
            return None

        # EC-9: Filter out coalition allies from targets (COALITION_SPEC §11.9)
        from backend.game_logic.coalition import is_coalition_member, is_coalition_active
        _coalition_active = is_coalition_active(world)
        _is_member = _coalition_active and is_coalition_member(nation, world)

        # Pre-compute co-located allies for coordination estimate (+8% per ally)
        # Includes cross-nation coalition allies (friction applied later)
        co_located_allies = [
            a for a in world.get_marshals_in_region_indexed(marshal.location)
            if a.name != marshal.name
            and a.strength > 0
            and not getattr(a, 'broken', False)
            and (a.nation == nation
                 or (_is_member and is_coalition_member(a.nation, world)))
        ]

        # Find attackable targets with smart evaluation
        valid_targets = []

        for enemy in enemies:
            # EC-9: Skip coalition allies during coalition war
            if _is_member and is_coalition_member(enemy.nation, world):
                ai_debug(f"    P4: Skipping coalition ally {enemy.name} ({enemy.nation})")
                continue

            # FINAL-20: Skip nations in armistice
            if world.get_diplomatic_state(nation, enemy.nation) == "ARMISTICE":
                ai_debug(f"    P4: Skipping {enemy.name} ({enemy.nation}) — armistice")
                continue

            # T0-D (GR-7): the player's lead keeps the player's rule.
            if self._lead_barred_from_field(marshal, enemy, world):
                ai_debug(f"    P4: {enemy.name} stands on soil we are at peace with")
                continue

            # Check if in range
            distance = world.get_distance(marshal.location, enemy.location)
            movement_range = getattr(marshal, 'movement_range', 1)

            if distance <= movement_range and enemy.strength > 0:
                # ════════════════════════════════════════════════════════════
                # ARTILLERY: Skip broken/retreating targets (waste of ammo)
                # ════════════════════════════════════════════════════════════
                if getattr(marshal, 'artillery', False) and distance > 0:
                    if getattr(enemy, 'broken', False) or getattr(enemy, 'retreating', False):
                        ai_debug(f"    P4: Skipping broken/retreating target {enemy.name} for bombardment")
                        continue
                    # NV-4 review: guns do not carry across a strait —
                    # even UNCONTESTED water (where the crossing gate below
                    # passes, the ferry rule). The executor's bombardment
                    # seam refuses this physically; skipping here keeps the
                    # council from scoring an order it cannot give.
                    if getattr(world, "fleets", None):
                        from backend.game_logic.naval import is_sea_link
                        if is_sea_link(world, marshal.location, enemy.location):
                            ai_debug(f"    P4: {enemy.name} is across open water — no bombardment")
                            continue
                    # Session G4: no guns from a sanctuary (the executor's
                    # own refusal — never score an order it cannot give).
                    if _fires_from_a_sanctuary(world, marshal, enemy.nation):
                        ai_debug(f"    P4: {marshal.name} stands on neutral ground — no bombardment")
                        continue

                # ════════════════════════════════════════════════════════════
                # BUG #3 FIX: Validate path for distance > 1 attacks
                # Cavalry charges can be blocked by intermediate enemies
                # ════════════════════════════════════════════════════════════
                if distance > 1:
                    path = self._get_path_to_target(marshal.location, enemy.location, world)
                    is_blocked, blocker = self._path_is_blocked(path, nation, world)
                    if is_blocked:
                        print(f"  [P4 SKIP] {enemy.name} - path blocked by {blocker}")
                        ai_debug(f"    SKIPPING {enemy.name} - path blocked by {blocker}")
                        continue

                # DEF-5 naval §4.1 — the crossing gate. The THIRD rung NV-2's
                # candidate threading missed (after P4.5 capture and P4.25
                # garrison assault, both fixed at NV-5): an amphibious assault
                # on a marshal across a sea link was scored, ordered, refused
                # by combat_executor's own gate and logged as a turn-back.
                # Measured: the last 2 turn-backs of a 24-turn ambient run
                # were Moore and Shrapnel ordered onto Castanos across the
                # Channel. Origin-aware, so it reads the host rule too.
                if getattr(world, "fleets", None):
                    # NV-9: the REACH form — a cavalry candidate at range 2
                    # may put the water on its middle leg, which the direct
                    # pair cannot see.
                    from backend.game_logic.naval import crossing_check_reach
                    if not crossing_check_reach(world, nation, marshal.location,
                                                enemy.location)["allowed"]:
                        ai_debug(f"    P4: {enemy.name} is across barred water")
                        continue

                # Calculate base strength ratio using combined allied strength for decision
                combined_strength = self._get_combined_strength_in_region(marshal, nation, world)
                # CA9-N6: against the FIELD standing with him, not against
                # him alone — see the P0 rung for the measurement.
                _defenders = self._defending_strength_in_region(
                    world.get_live_visible_enemies_in_region(
                        enemy.location, nation))
                _defenders = max(_defenders, int(enemy.strength))
                # FA-D29: plus what his friends next door will commit.
                _defenders += self._muster_price(enemy, nation, world)
                base_ratio = combined_strength / _defenders
                # Calculate effective ratio considering target's tactical state
                effective_ratio = self._evaluate_target_ratio(base_ratio, enemy, world)

                # +8% coordination estimate per co-located ally (inflate perceived ratio)
                # Cross-nation coalition allies modulated by friction (§5c)
                if co_located_allies:
                    from backend.game_logic.coalition import get_coalition_friction
                    coord_bonus = 0.0
                    for ally in co_located_allies:
                        if ally.nation != nation:
                            friction = get_coalition_friction(ally.nation, nation, world)
                            coord_bonus += 0.08 * friction
                        else:
                            coord_bonus += 0.08
                    effective_ratio += coord_bonus
                    ai_debug(f"      Coordination estimate: +{coord_bonus * 100:.0f}% ({len(co_located_allies)} allies)")

                ai_debug(f"    Target in range: {enemy.name} at {enemy.location} (dist={distance})")
                if combined_strength > marshal.strength:
                    ai_debug(f"      Base: {combined_strength:,} (combined) / {enemy.strength:,} = {base_ratio:.2f}")
                else:
                    ai_debug(f"      Base: {marshal.strength:,} / {enemy.strength:,} = {base_ratio:.2f}")
                ai_debug(f"      Effective ratio: {effective_ratio:.2f}")
                valid_targets.append((enemy, base_ratio, effective_ratio, distance))

        if not valid_targets:
            ai_debug("    No enemies in range")
            return None

        # Filter out targets already attacked by this marshal this turn
        already_attacked = getattr(self, '_attacked_targets_this_turn', set())
        filtered_targets = [
            (e, br, er, d) for e, br, er, d in valid_targets
            if (marshal.name, e.name) not in already_attacked
        ]
        if filtered_targets != valid_targets:
            skipped = len(valid_targets) - len(filtered_targets)
            ai_debug(f"    Filtered {skipped} already-attacked targets this turn")
            valid_targets = filtered_targets
            if not valid_targets:
                ai_debug("    No new targets available (all already attacked this turn)")
                return None

        # Filter out fortified targets that have been attacked 3+ times without success
        # Prevents endlessly throwing troops at an impregnable position
        from backend.commands.strategic import ATTACK_FUTILITY_LIMIT
        futility = world.ai_attack_futility
        futile_targets = []
        non_futile = []
        for entry in valid_targets:
            e, br, er, d = entry
            key = f"{marshal.name}:{e.name}"
            # CA9-N7: the brake was gated on `fortified`, and the shape
            # that actually happens is an UNFORTIFIED stack that simply
            # outnumbers the attacker — so the brake could not fire on the
            # twelve assaults it exists to stop. Three failures against the
            # same man is the evidence, whatever he is standing behind.
            if futility.get(key, 0) >= ATTACK_FUTILITY_LIMIT:
                futile_targets.append(e.name)
            else:
                non_futile.append(entry)
        if futile_targets:
            ai_debug(f"    Filtered {len(futile_targets)} futile targets (3+ failed attacks on fortified): {futile_targets}")
            print(f"  [FUTILITY] {marshal.name} giving up on fortified targets: {futile_targets}")
            valid_targets = non_futile
            if not valid_targets:
                ai_debug("    No targets remaining after futility filter")
                return None

        # Get attack threshold with mood variance (controlled randomness)
        personality = self._get_effective_personality(marshal, world)
        threshold = self._get_mood_adjusted_threshold(marshal, world)

        # Coalition posture bonus: Aggressive lowers threshold (more attacks),
        # Defensive raises it (fewer risky attacks). COALITION_SPEC §4c.
        from backend.game_logic.coalition import is_coalition_member, is_coalition_active
        if is_coalition_active(world) and is_coalition_member(nation, world):
            posture = world.active_coalition.get("strategic_posture", "defensive")
            if posture == "aggressive":
                threshold = max(0.5, threshold - 0.15)  # More aggressive
            elif posture == "cautious":
                threshold = min(2.0, threshold + 0.15)  # More cautious

        ai_debug(f"    Attack threshold for {personality}: {threshold:.2f} (mood-adjusted)")

        # ════════════════════════════════════════════════════════════
        # ENGAGEMENT RULE: Must attack enemies in same region first!
        # Cannot attack elsewhere while engaged with enemy forces.
        # ════════════════════════════════════════════════════════════
        # Separate targets in same region (engaged) from those at range
        engaged_targets = [(e, br, er, d) for e, br, er, d in valid_targets if d == 0]
        # FA-N72 + FA-35: the pair brake already ran above; the stub latch
        # is the same predicate the P0/P8 engaged arms read.
        _engageable = {e.name for e in self._engageable_enemies(
            marshal, [t[0] for t in engaged_targets], nation, world)}
        engaged_targets = [t for t in engaged_targets if t[0].name in _engageable]
        ai_debug(f"    P4: {len(valid_targets)} valid targets, {len(engaged_targets)} engaged, threshold={threshold:.2f}")
        if engaged_targets:
            ai_debug("    ENGAGED: Must attack enemy in same region first!")
            # Filter engaged targets by threshold
            attackable_engaged = [(e, br, er, d) for e, br, er, d in engaged_targets if er >= threshold]
            if attackable_engaged:
                # Attack the best engaged target
                target = max(attackable_engaged, key=lambda x: x[2])[0]
                ai_debug(f"    -> Attacking engaged enemy: {target.name}")
            else:
                # No engaged target meets threshold - but we're stuck here
                # Must still attack the engaged enemy (even at bad odds) or wait
                ai_debug("    No engaged target meets threshold - cannot attack elsewhere")
                return None
        else:
            # No enemies in same region - can attack elsewhere
            # ════════════════════════════════════════════════════════════
            # ARTILLERY RATIO BYPASS: Ranged bombardment costs only 1.5%
            # of own strength — always worth it regardless of ratio.
            # Same-region combat (handled by P0) still uses normal thresholds.
            # ════════════════════════════════════════════════════════════
            if getattr(marshal, 'artillery', False):
                attackable = valid_targets  # Bypass threshold for ranged artillery
                ai_debug(f"    P4: Artillery ratio bypass — bombardment is low-risk ({len(attackable)} targets)")
            else:
                # Filter by EFFECTIVE ratio against threshold (smarter decision)
                attackable = [(e, br, er, d) for e, br, er, d in valid_targets if er >= threshold]

            if not attackable:
                ai_debug(f"    No targets meet threshold (need effective ratio >= {threshold})")
                return None

            # ════════════════════════════════════════════════════════════
            # CAVALRY PREFERENCE: Prefer exposed artillery targets (+30% counter)
            # ════════════════════════════════════════════════════════════
            if getattr(marshal, 'cavalry', False):
                for enemy, br, er, d in attackable:
                    if getattr(enemy, 'artillery', False):
                        # Check if artillery target has infantry screen
                        if not self._artillery_has_screen(enemy, enemy.nation, world):
                            ai_debug(f"    P4: Cavalry {marshal.name} targeting exposed artillery {enemy.name}")
                            target = enemy
                            break
                else:
                    target = None  # No exposed artillery found, fall through to normal selection

                if target is None:
                    # Normal cavalry target selection (NA-3: agenda-biased)
                    target = self._pick_personality_target(
                        attackable, personality, nation, world)

            # ════════════════════════════════════════════════════════════
            # ARTILLERY SORT: Prefer fortified > dense > open-terrain targets
            # Fort value (crack forts), force density (collateral opportunity),
            # terrain bombardment modifier (open ground = more damage)
            # ════════════════════════════════════════════════════════════
            elif getattr(marshal, 'artillery', False):
                from backend.models.region import TERRAIN_BOMBARDMENT_MODIFIER

                def _art_sort_key(item):
                    enemy, br, er, d = item
                    has_fortify = getattr(enemy, 'defense_bonus', 0) > 0
                    target_reg = world.get_region(enemy.location)
                    has_fort_building = target_reg.has_building("fortification") if target_reg and hasattr(target_reg, 'has_building') else False
                    # Lower tier = higher priority: 0=fort+fortify, 1=fortify, 2=unfortified
                    if has_fort_building and has_fortify:
                        tier = 0
                    elif has_fortify:
                        tier = 1
                    else:
                        tier = 2
                    # Force density: other enemies in region (collateral opportunity)
                    forces_in_region = len([
                        m for m in self._get_hostile_marshals_in_region(enemy.location, nation, world)
                        if m.name != enemy.name
                    ])
                    # Terrain: higher modifier = more effective bombardment
                    terrain_mod = TERRAIN_BOMBARDMENT_MODIFIER.get(
                        target_reg.terrain, 1.0) if target_reg else 1.0
                    # Sort: fort tier (asc), density (desc), distance (asc), terrain (desc)
                    return (tier, -forces_in_region, d, -terrain_mod)

                attackable.sort(key=_art_sort_key)
                target = attackable[0][0]
                ai_debug(f"    P4: Artillery {marshal.name} selected bombardment target {target.name}")
            else:
                # Select target based on personality (NA-3: agenda-biased)
                target = self._pick_personality_target(
                    attackable, personality, nation, world)

        # AAR-D8 (SR-7a): the cautious kit's own odds gate on the AI's attack
        # rung — the SAME reading the player's muster confirm arms on
        # (`objection_v2.muster_gate_arms`: the band, the personality), the
        # same band the glory attack obeys (VP-R1 c). Archduke John attacked
        # Deroy twice at "unfavorable odds" with a cautious penalty and was
        # captured; a cautious French marshal would have been stopped by the
        # confirm. Held = no attack from this rung this phase.
        if AI_ATTACKS_OBEY_THE_MUSTER_GATE and not getattr(marshal, 'artillery', False):
            from backend.commands.objection_v2 import (
                MUSTER_GATE_BAND, MUSTER_GATE_PERSONALITIES)
            if self._get_effective_personality(marshal, world) in MUSTER_GATE_PERSONALITIES:
                from backend.game_logic.jealousy import glory_attack_odds
                _odds = glory_attack_odds(world, self.executor, marshal, target)
                if _odds.get("band") == MUSTER_GATE_BAND:
                    ai_debug(f"    P4: {marshal.name} held by the odds — "
                             f"{_odds.get('band')} against {target.name}")
                    if A_HELD_CORPS_IS_NOT_IDLE:
                        if not hasattr(self, '_held_by_the_odds_this_phase'):
                            self._held_by_the_odds_this_phase = set()
                        self._held_by_the_odds_this_phase.add(marshal.name)
                    return None

        # Check if should switch to aggressive stance first
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)
        shock_bonus = getattr(marshal, 'shock_bonus', 0)

        # If has drill bonus, definitely attack
        if shock_bonus > 0:
            return {
                "marshal": marshal.name,
                "action": "attack",
                "target": target.name
            }

        # If not in aggressive stance and personality is aggressive, switch first
        if personality == "aggressive" and current_stance != Stance.AGGRESSIVE:
            return {
                "marshal": marshal.name,
                "action": "stance_change",
                "target": "aggressive"
            }

        return {
            "marshal": marshal.name,
            "action": "attack",
            "target": target.name
        }

    def _pick_personality_target(self, attackable, personality: str,
                                 nation: str, world: WorldState):
        """P4 personality pick over threshold-cleared candidates, with the
        NA-3 §5.6 agenda target bias. The ratio/threshold gates already ran
        — this only orders VALID targets, never admits an invalid one:

        - aggressive: highest effective ratio; an agenda-target location
          breaks exact-ratio ties (pure tiebreak).
        - otherwise: nearest, with AGENDA_TARGET_DISTANCE_BONUS hops of
          distance-equivalent credit for an enemy standing on a region the
          court's design wants — Austria's corps drift toward Milan.
        """
        from backend.game_logic.agendas import AGENDA_TARGET_DISTANCE_BONUS
        covets = self._agenda_covet_set(nation, world)
        if personality == "aggressive":
            return max(
                attackable,
                key=lambda x: (x[2], x[0].location in covets),
            )[0]
        return min(
            attackable,
            key=lambda x: x[3] - (AGENDA_TARGET_DISTANCE_BONUS
                                  if x[0].location in covets else 0),
        )[0]

    # ═══════════════════════════════════════════════════════════════════
    # P3.7: HOMELAND DEFENSE (Balance Patch)
    # When a nation has lost regions it originally controlled, redirect
    # the nearest available marshal to recapture them.
    # ═══════════════════════════════════════════════════════════════════

    def _is_capital_lost(self, nation: str, world: WorldState) -> bool:
        """Check if this nation has lost its capital region (`capital_is_lost`
        — ONE predicate; the war plans read the same)."""
        return capital_is_lost(world, nation)

    def _count_lost_regions(self, nation: str, world: WorldState) -> int:
        """Count how many starting regions this nation has lost."""
        starting = world.nation_starting_regions.get(nation, [])
        return sum(1 for r in starting if world.get_region(r) and world.get_region(r).controller != nation)

    def _nation_has_threat_responder(self, nation: str) -> bool:
        """Check if a marshal from this nation has already been assigned as threat responder this turn."""
        return nation in self._threat_responder_assigned

    def _find_homeland_defense(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Check if this marshal should recapture lost homeland territory.

        Only fires if:
        - The nation has lost territory it started with
        - This marshal is the nearest to a lost region (within range: 6 for normal, unlimited for capital)
        - The lost region hasn't been claimed by another marshal this turn
        - The marshal isn't engaged/broken/retreating/fortified/drilling
        """
        # Cannot respond if locked into current activity
        if getattr(marshal, 'fortified', False):
            return None
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None

        # Get starting regions for this nation
        starting_regions = world.nation_starting_regions.get(nation, [])
        if not starting_regions:
            return None

        # Find lost regions (started as ours, now controlled by someone else)
        # PC15-D4 piece 2: P3.7 was the ONLY attack rung with no
        # diplomatic filter — its three siblings (P4 / P4.25 / P4.5) all
        # gate on being AT WAR with the holder, so homeland defense
        # marched through a fresh white peace and re-declared via the
        # combat-seam auto-declaration the same turn it was signed
        # (Austria→Bavaria over Moravia, the measured weightless-congress
        # case). Recovering peace-held homeland belongs to the war
        # council / settlement machinery, never to a pursuit rung — the
        # §4.3a-4 doctrine ("a refused declaration is a fail-safe, not
        # the normal path").
        lost_regions = []
        for region_name in starting_regions:
            region = world.get_region(region_name)
            if region and region.controller != nation:
                if (region.controller
                        and not world.is_at_war(nation, region.controller)):
                    continue
                lost_regions.append(region_name)

        if not lost_regions:
            return None

        # Filter out regions already claimed by another marshal this turn.
        # July 2026 AI audit: a marshal's OWN claim must not lock him out —
        # candidate evaluation runs for every marshal each selection
        # iteration, so the claimant's re-evaluation previously returned
        # None and the nation's recapture never executed that turn.
        claimed = getattr(self, '_recapture_targets_claimed', set())
        own_claim = getattr(self, '_recapture_marshal_assignments', {}).get(marshal.name)
        unclaimed_lost = [r for r in lost_regions
                          if r not in claimed or r == own_claim]
        if not unclaimed_lost:
            return None

        # Find the nearest lost region this marshal can reach
        # Range: 6 for normal regions, unlimited for capitals
        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        best_target = None
        best_dist = 999
        best_value = 0

        for lost_name in unclaimed_lost:
            lost_region = world.get_region(lost_name)
            is_capital = lost_region and lost_region.is_capital
            max_range = 999 if is_capital else 6  # Was: 3 for all
            dist = world.get_distance(marshal.location, lost_name)
            if dist > max_range:
                continue
            value = (lost_region.income_value if lost_region else 0) + (100 if is_capital else 0)
            # Prefer closer, higher-value targets
            if dist < best_dist or (dist == best_dist and value > best_value):
                best_target = lost_name
                best_dist = dist
                best_value = value

        if not best_target:
            return None

        # Check if another AVAILABLE marshal from this nation is strictly closer
        # and hasn't already claimed a different target (prevents deathball)
        nation_marshals = world.get_marshals_by_nation(nation)
        my_dist = best_dist
        someone_closer = False
        for other in nation_marshals:
            if other.name == marshal.name:
                continue
            if other.strength <= 0:
                continue
            # Skip unavailable marshals — they can't actually recapture
            if getattr(other, 'fortified', False):
                continue
            if getattr(other, 'drilling', False) or getattr(other, 'drilling_locked', False):
                continue
            if getattr(other, 'broken', False) or getattr(other, 'retreat_recovery', 0) > 0:
                continue
            # Only skip if other is STRICTLY closer AND hasn't claimed a different target
            other_dist = world.get_distance(other.location, best_target)
            assignments = getattr(self, '_recapture_marshal_assignments', {})
            if other_dist < my_dist and other.name not in assignments:
                someone_closer = True
                break
        if someone_closer:
            return None

        # Record this marshal's target assignment (prevents deathball)
        self._recapture_marshal_assignments[marshal.name] = best_target

        # Determine action: move toward or attack/capture if adjacent
        if best_dist == 0:
            # Standing on a lost region that we don't control — shouldn't happen
            # (region controller would have changed on capture), but safety fallback
            return None

        lost_region = world.get_region(best_target)

        if best_dist == 1:
            # The crossing gate (the sweep): Armfelt at Norrland was ordered
            # on Russian Stralsund across barred water, refused every time.
            if not self._crossing_ok(world, nation, marshal.location, best_target):
                return None
            # Adjacent — check if defended
            defenders = self._get_hostile_marshals_in_region(best_target, nation, world)

            if not defenders:
                # Check garrison
                garrison = getattr(lost_region, 'garrison_strength', 0) or 0
                detachment = getattr(lost_region, 'garrison_detachment', False)
                # AAR-D8 (SR-7a): the ONE predicate — a surrendering
                # detachment is open ground, a fighting one needs the assault.
                from backend.game_logic.garrison_report import garrison_fights as _home_garrison_fights
                if _home_garrison_fights(world.get_region(best_target)):
                    # Garrisoned — only attack if strong enough
                    if marshal.strength >= garrison * 1.5:
                        print(f"  [HOMELAND DEFENSE] {marshal.name} assaulting garrison at {best_target} ({garrison:,} troops)")
                        self._recapture_targets_claimed.add(best_target)
                        return {"marshal": marshal.name, "action": "attack", "target": best_target}
                    return None
                # Undefended — capture it
                print(f"  [HOMELAND DEFENSE] {marshal.name} recapturing undefended {best_target}")
                self._recapture_targets_claimed.add(best_target)
                return {"marshal": marshal.name, "action": "attack", "target": best_target}
            else:
                # Defended — evaluate attack if ratio favorable
                total_enemy = sum(d.strength for d in defenders)
                # July 2026 AI audit: Marshal stores `personality` (a plain
                # string) — `personality_type` never existed, so every
                # marshal read 'balanced' and aggressive marshals never got
                # their 0.8 recapture threshold
                personality_name = getattr(marshal, 'personality', None) or 'balanced'
                threshold = 0.8 if personality_name == 'aggressive' else 1.2
                ratio = marshal.strength / total_enemy if total_enemy > 0 else 999
                if ratio >= threshold:
                    print(f"  [HOMELAND DEFENSE] {marshal.name} attacking {best_target} (ratio {ratio:.1f} vs threshold {threshold})")
                    self._recapture_targets_claimed.add(best_target)
                    return {"marshal": marshal.name, "action": "attack", "target": best_target}
                return None
        else:
            # 2+ hops away — move toward it
            # Find best adjacent region that reduces distance
            best_step = None
            best_step_score = -999
            visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())

            # For capital recapture, allow moving through enemy-occupied regions
            # if marshal is strong enough to fight through (P0 engagement handles the fight)
            target_region = world.get_region(best_target)
            is_capital_target = target_region and target_region.is_capital

            for adj_name in marshal_region.adjacent_regions:
                if adj_name in visited:
                    continue
                # DLF-12: diplomatic permission (skip for capital recapture — sovereign right)
                if not is_capital_target and not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                    continue
                # The sovereign right crosses no barred water (the sweep).
                if is_capital_target and not self._crossing_ok(world, nation, marshal.location, adj_name):
                    continue
                # Check for enemy-occupied region
                enemies_there = [
                    m for m in self._get_marshals_in_region(adj_name, world)
                    if m.strength > 0 and m.nation != nation
                ]
                if enemies_there:
                    if not is_capital_target:
                        continue  # Normal: skip enemy-occupied
                    total_enemy = sum(e.strength for e in enemies_there)
                    if marshal.strength < total_enemy * 0.5:
                        continue  # Too weak even for desperate march
                    # Otherwise allow — P0 will handle the fight when we arrive
                adj_dist = world.get_distance(adj_name, best_target)
                if adj_dist >= best_dist:
                    continue  # Must reduce distance
                score = (best_dist - adj_dist) * 1000
                # Prefer friendly territory
                adj_region = world.get_region(adj_name)
                if adj_region and adj_region.controller == nation:
                    score += 10
                # Penalize enemy-occupied routes (prefer safe routes if available)
                if enemies_there:
                    score -= 500
                if score > best_step_score:
                    best_step_score = score
                    best_step = adj_name

            if best_step:
                print(f"  [HOMELAND DEFENSE] {marshal.name} moving toward lost {best_target} via {best_step} (dist {best_dist}->{best_dist-1})")
                self._recapture_targets_claimed.add(best_target)
                return {"marshal": marshal.name, "action": "move", "target": best_step}

        return None

    def _find_liberation_target(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """WPS-D §13.5: Coalition members with liberation objectives prioritize vassal capitals."""
        if getattr(marshal, 'fortified', False):
            return None
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None
        if getattr(marshal, 'broken', False) or getattr(marshal, 'retreat_recovery', 0) > 0:
            return None

        war_objectives = getattr(world, 'war_objectives', {})
        liberation_targets = []
        for diplo_key, nation_objs in war_objectives.items():
            obj = nation_objs.get(nation)
            if not obj or obj.get("type") != "liberation":
                continue
            if obj.get("concluded_turn") is not None:
                continue
            for region_name in obj.get("target_regions", []):
                target_nation = obj.get("target_nation", "")
                if region_name in world.regions:
                    ctrl = world.regions[region_name].controller
                    # The objective outlives a truce (`cleanup_war_end`
                    # keeps it through an ARMISTICE) - the rung attacks
                    # only a holder it is AT WAR with (the October 27, 2026
                    # sweep: Mack's "attack Munich" under a truce ran
                    # `declare_war` and broke it).
                    if not self._liberation_holder_ok(world, nation, ctrl):
                        continue
                    if ctrl == target_nation or ctrl in [
                        v_nation for v_nation, v_data in getattr(world, 'vassals', {}).items()
                        if v_data.get("lord") == target_nation
                    ]:
                        liberation_targets.append(region_name)

        if not liberation_targets:
            return None

        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        best_target = None
        best_dist = 999
        for target_name in liberation_targets:
            dist = world.get_distance(marshal.location, target_name)
            if dist < best_dist:
                best_dist = dist
                best_target = target_name

        if not best_target or best_dist > 8:
            return None

        if best_dist == 1:
            if not self._crossing_ok(world, nation, marshal.location, best_target):
                return None
            defenders = self._get_hostile_marshals_in_region(best_target, nation, world)
            if not defenders:
                target_region = world.get_region(best_target)
                garrison = getattr(target_region, 'garrison_strength', 0) or 0
                if garrison > 0 and marshal.strength < garrison * 1.5:
                    return None
                ai_debug(f"  [LIBERATION] {marshal.name} attacking vassal capital {best_target}")
                return {"marshal": marshal.name, "action": "attack", "target": best_target}
            total_enemy = sum(d.strength for d in defenders)
            if marshal.strength >= total_enemy * 1.0:
                ai_debug(f"  [LIBERATION] {marshal.name} attacking defended {best_target}")
                return {"marshal": marshal.name, "action": "attack", "target": best_target}
            return None

        if best_dist >= 2:
            for adj_name in marshal_region.adjacent_regions:
                if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                    continue
                adj_dist = world.get_distance(adj_name, best_target)
                if adj_dist < best_dist:
                    enemies_there = [
                        m for m in self._get_marshals_in_region(adj_name, world)
                        if m.strength > 0 and m.nation != nation
                    ]
                    if enemies_there:
                        continue
                    ai_debug(f"  [LIBERATION] {marshal.name} moving toward {best_target} via {adj_name}")
                    return {"marshal": marshal.name, "action": "move", "target": adj_name}

        return None

    def _defers_spoils_to_ally(self, marshal: Marshal, target_region: str,
                               nation: str, world: WorldState) -> bool:
        """WIN-D2 — is a co-belligerent better placed to take this province?

        True when some nation ALLIED with `nation`, and itself at war with
        the province's controller, has strictly MORE strength adjacent to
        `target_region` than `nation` does. Strictly greater, so the
        best-placed partner never defers and the rung cannot deadlock;
        adjacency-scoped, so a distant ally never blocks a capture.

        Scale (GR8): walks the target's own adjacency list (<= 8) and the
        marshal roster per region — never `world.regions.values()`.
        """

        region = world.get_region(target_region)
        if not region:
            return False
        owner = region.controller

        # Strength adjacent to the prize, per nation.
        adjacent_strength: Dict[str, float] = {}
        for neighbour in list(region.adjacent_regions) + [target_region]:
            for other in world.get_marshals_in_region(neighbour):
                if other.strength <= 0:
                    continue
                adjacent_strength[other.nation] = (
                    adjacent_strength.get(other.nation, 0.0) + other.strength)

        mine = adjacent_strength.get(nation, 0.0)
        for other_nation, strength in adjacent_strength.items():
            if other_nation == nation or strength <= mine:
                continue
            # Only a co-belligerent defers us: an ally of ours who is also
            # fighting this province's owner. A neutral or an enemy massing
            # next door is emphatically not a reason to hold back.
            state = world.get_diplomatic_state(nation, other_nation)
            if state not in ("ALLIANCE", "DEFENSIVE_ALLIANCE", "VASSAL"):
                continue
            if not world.is_at_war(other_nation, owner):
                continue
            return True
        return False

    def _find_undefended_capture(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Find an undefended enemy region to capture.

        Includes safety evaluation - won't capture if it would leave
        marshal in a dangerous position (too many adjacent enemies).
        """
        # Cannot capture if drilling or fortified
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            ai_debug(f"    {marshal.name} cannot capture - drilling")
            return None
        if getattr(marshal, 'fortified', False):
            ai_debug(f"    {marshal.name} cannot capture - fortified")
            return None
        # An artillery corps that marched this turn is still setting up -
        # the executor refuses its attack (the sweep: Shrapnel, four times).
        if self._artillery_setting_up(marshal):
            ai_debug(f"    {marshal.name} cannot capture - artillery still setting up")
            return None

        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        # F5 "Bohemia is not empty" (row EP, LV-D2 / FA-D13 option (a),
        # Sept 25 2026): one walk-in per corps per turn — `movement_range`
        # of them (one for infantry, two for cavalry). The round-robin
        # loop had no cap, so Bavaria's single corps took Bohemia and
        # Carniola on turn 1 of the historical seed (three provinces on the
        # commanded board) and promoted Austria's Revanche against Bavaria
        # the same turn. The counter is per-phase state (reset with the
        # other per-turn sets); a corps that already took its share this
        # turn finds no capture here and falls through to the rungs below.
        _taken = int(getattr(self, "_walk_ins_this_turn", {}).get(marshal.name, 0))
        if _taken >= max(1, int(getattr(marshal, "movement_range", 1) or 1)):
            ai_debug(f"    {marshal.name} has taken his walk-in this turn ({_taken})")
            return None

        ai_debug(f"    Checking adjacent regions: {marshal_region.adjacent_regions}")

        # Track best capture opportunity (prioritize capitals and high-value)
        capture_candidates = []

        # Check adjacent regions for undefended enemy territory
        for adj_name in marshal_region.adjacent_regions:
            adj_region = world.get_region(adj_name)
            if not adj_region:
                ai_debug(f"      {adj_name}: region not found")
                continue

            ai_debug(f"      {adj_name}: controller={adj_region.controller}")

            # Skip if already controlled by this nation
            if adj_region.controller == nation:
                ai_debug(f"        -> Skip: owned by {nation}")
                continue

            # Skip neutral regions (only capture enemy regions)
            if adj_region.controller == "Neutral":
                ai_debug("        -> Skip: Neutral")
                continue

            # Skip regions controlled by nations we're not at war with
            if not world.is_at_war(nation, adj_region.controller):
                ai_debug(f"        -> Skip: not at war with {adj_region.controller}")
                continue

            # T3-3 (§13.2 R4, the conduct rule): an at-war court ANNEXES
            # only its aim — off-pull soil is not grabbed in passing
            # (`war_council.annexation_permitted`; the recapture of own
            # lost soil rides the pull, so the road home stays open).
            from backend.game_logic.war_council import annexation_permitted
            if not annexation_permitted(world, nation, adj_name, marshal=marshal):
                ai_debug(f"        -> Skip: {adj_name} is outside the aim")
                continue

            # DEF-5 naval §4.1 — the crossing gate. This rung was MISSED by
            # NV-2's 18 threaded candidate sites: an undefended enemy
            # province across a sea link was offered as an ordinary capture
            # with no naval check at all, so the order was issued, refused
            # at the executor, and logged as a turn-back. Measured on the
            # NV-4 probe: Britain re-ordered Moore across the Channel every
            # other turn for sixteen turns. Origin-aware, so it reads the
            # host rule too (GR5 — the same predicate the player meets).
            if getattr(world, "fleets", None):
                from backend.game_logic.naval import crossing_allowed
                if not crossing_allowed(world, nation, marshal.location,
                                        adj_name):
                    ai_debug("        -> Skip: the crossing is barred")
                    continue

            # Check if undefended (no enemy marshals present AND no garrison)
            defenders = self._get_hostile_marshals_in_region(adj_name, nation, world)

            if defenders:
                ai_debug(f"        -> Skip: defended by {[d.name for d in defenders]}")
                continue

            # Skip garrisoned regions (handled by P4.25 garrison assault)
            # Capital garrisons >= 5k and detachment garrisons that FIGHT both
            # require assault. AAR-D8 (SR-7a): ONE predicate — a detachment
            # under the surrender floor gives way, so the province is open.
            from backend.game_logic.garrison_report import garrison_fights as _garrison_fights
            if _garrison_fights(adj_region):
                ai_debug(f"        -> Skip: garrison defense ({adj_region.garrison_strength:,} troops)")
                continue

            # VP-R1 (b): a raiding party takes no homeland — the executor
            # would refuse the capture, and a refused attack is a two-turn
            # ban in `_record_failed_action`; read the rule here instead.
            from backend.commands.movement_executor import raiding_party_holds_no_ground
            if raiding_party_holds_no_ground(marshal, adj_region, world):
                ai_debug(f"        -> Skip: {marshal.strength:,} men are a raiding party on homeland")
                continue

            ai_debug("        -> UNDEFENDED enemy territory!")

            # WIN-D2 "The Spoils of War" — do not take a province out from
            # under a co-belligerent who is better placed to take it.
            if self._defers_spoils_to_ally(marshal, adj_name, nation, world):
                ai_debug("        -> Skip: a co-belligerent stands stronger "
                         "beside it — the spoils are theirs to take")
                continue

            # Evaluate safety before adding to candidates
            is_safe, reason = self._evaluate_capture_safety(marshal, adj_name, nation, world)

            if is_safe:
                # Calculate value (capitals worth more)
                is_capital = self._is_enemy_capital(adj_name, nation, world)
                # July 2026 AI audit: the Region attribute is income_value —
                # `income` never existed, so every non-capital collapsed to
                # the flat fallback 10 and income prioritization was dead
                # (the exact attribute trap CLAUDE.md's troubleshooting
                # table warns about)
                value = 100 if is_capital else getattr(adj_region, 'income_value', 10)
                ai_debug(f"        -> Safe to capture (value={value}): {reason}")
                capture_candidates.append((adj_name, value, reason))
            else:
                ai_debug(f"        -> UNSAFE: {reason}")
                print(f"  [CAPTURE SAFETY] {marshal.name} skipping {adj_name}: {reason}")

        if not capture_candidates:
            return None

        # Sort by value (highest first) and take best
        capture_candidates.sort(key=lambda x: x[1], reverse=True)
        best_target, value, reason = capture_candidates[0]

        print(f"  [CAPTURE] {marshal.name} targeting {best_target} (value: {value}, {reason})")

        # Undefended enemy region - attack to capture!
        return {
            "marshal": marshal.name,
            "action": "attack",
            "target": best_target,
            # F5: the loop counts a SUCCESSFUL walk-in against the corps'
            # per-turn share (`_execute_action` reads marshal/action/target
            # only, so the tag never reaches the executor).
            "walk_in": True,
        }

    def _find_garrison_attack(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Find an adjacent garrison to assault.

        Evaluates garrison strength against marshal's attack threshold.
        Handles both capital garrisons (>= 5k) and detachment garrisons (any size).
        Uses the attack command — executor handles garrison combat resolution.
        """
        # Artillery cannot bombard garrisons — garrison combat requires same-region presence
        if getattr(marshal, 'artillery', False):
            ai_debug(f"    P4.25: {marshal.name} is artillery — cannot assault garrisons from range")
            return None

        from backend.models.region import TERRAIN_DEFENSE_BONUS
        threshold = self._get_mood_adjusted_threshold(marshal, world)
        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        from backend.commands.movement_executor import MARCH_HALTS_AT_GARRISON
        from backend.game_logic.garrison_report import garrison_fights as _garrison_fights
        for adj_name in marshal_region.adjacent_regions:
            adj_region = world.get_region(adj_name)
            if not adj_region or adj_region.garrison_strength <= 0:
                continue
            # Skip garrisons below the march floor UNLESS they are detachment
            # garrisons that fight. AAR-D8 (SR-7a): the ONE predicate — a
            # detachment under the surrender floor gives way to the first
            # corps beside it, so it is P4.5's walk-in, never an escalade.
            if not _garrison_fights(adj_region):
                continue
            if adj_region.controller == nation:
                continue
            # Skip garrisons of nations we're not at war with
            if adj_region.controller and not world.is_at_war(nation, adj_region.controller):
                continue

            # T3-3 (§13.2 R4, the conduct rule): a storm is a deliberate
            # annexation — an at-war court takes only its aim
            # (`war_council.annexation_permitted`).
            from backend.game_logic.war_council import annexation_permitted
            if not annexation_permitted(world, nation, adj_name, marshal=marshal):
                ai_debug(f"    P4.25: {adj_name} is outside the aim — no storm")
                continue

            # T0-E (GR-36): one storm per (marshal, garrison) a phase — the
            # pair stamp P4 reads, written for a garrison order's region
            # target since FA-N72 but never read here. (The futility
            # counter never keys a garrison: an escalade emits no "battle"
            # event — CA8-19's separate resolver — so the pair is the live
            # brake.)
            if (storms_read_the_pair()
                    and (marshal.name, adj_name) in (
                        getattr(self, '_attacked_targets_this_turn', None) or set())):
                ai_debug(f"    P4.25: {marshal.name} already stormed {adj_name} this phase")
                continue

            # FA-8 (slice 4, Sept 4 2026): a garrisoned province with a FIELD
            # ARMY standing in it is P4's business. This rung priced the
            # garrison ALONE: measured, Charles (29k) read Munich's 10,000
            # garrison as a 2.32 walkover while 101,000 Frenchmen stood in
            # the province, ordered the assault, and the shared executor
            # fought the FIELD battle the order actually is (29,000 ->
            # 19,667; the garrison untouched) — twice in one phase, with a
            # futility counter written that only P4 reads. Four of the
            # ambient run's garrison orders were this; two resolved as
            # garrison combat. Fog-aware like P-1/P0 (adjacency grants
            # visibility, so the rung never reads through fog).
            if (world.get_live_visible_enemies_in_region(adj_name, marshal.nation)):
                ai_debug(f"    P4.25: {adj_name} is held by a field army — P4 prices that")
                continue

            # DEF-5 naval §4.1 — the crossing gate. The SECOND rung NV-2's
            # candidate threading missed: an amphibious assault on a
            # garrison across a sea link was offered, ordered, refused at
            # the executor and logged as a turn-back. Measured on the NV-4
            # probe: Moore was re-ordered London→Normandy every other turn
            # for twenty turns. Origin-aware (reads the host rule too).
            if getattr(world, "fleets", None):
                from backend.game_logic.naval import crossing_allowed
                if not crossing_allowed(world, nation, marshal.location,
                                        adj_name):
                    ai_debug(f"    P4.25: {adj_name} is across barred water")
                    continue

            # Calculate garrison effective defense for AI decision.
            # Slice-8 review [B-F4]: the AI estimates with the SAME named
            # constant the resolver applies (GR5 — one retune moves both).
            from backend.commands.objection_v2 import (
                REGION_FORTIFICATION_DEFENSE_BONUS,
            )
            terrain_bonus = TERRAIN_DEFENSE_BONUS.get(adj_region.terrain, 0.0)
            fort_bonus = (REGION_FORTIFICATION_DEFENSE_BONUS
                          if adj_region.has_building("fortification") else 0.0)
            garrison_effective = adj_region.garrison_strength * (1.0 + terrain_bonus) * (1.0 + fort_bonus)

            ratio = marshal.strength / garrison_effective if garrison_effective > 0 else 999
            ai_debug(f"    P4.25: Garrison at {adj_name}: {adj_region.garrison_strength:,} "
                     f"(effective {garrison_effective:,.0f}), ratio={ratio:.2f}, threshold={threshold:.2f}")

            if ratio >= threshold:
                print(f"  [GARRISON ASSAULT] {marshal.name} attacking garrison at {adj_name} "
                      f"(ratio {ratio:.2f} >= {threshold:.2f})")
                return {
                    "marshal": marshal.name,
                    "action": "attack",
                    "target": adj_name
                }

        return None

    def _ally_strike_is_worth_it(self, marshal, nation, world, weakest,
                                 enemies_at_dest, ally) -> bool:
        """R1-2 (slice-4 review round): the "must attack to join" arm was the
        ONLY unpriced attack in the tree, and by rung order it fired only
        after P4 had DECLINED the very same target — a cautious Wellington
        at 30k struck a 40k Davout "to join Uxbridge" at his own unfavorable
        odds, -2,358 men. Priced as P4 prices: the field standing with the
        ally's blocker (never one man), the mood threshold as the floor
        (drawn only here, where a target exists), the futility brake and the
        crossing gate the other attack rungs read."""
        if not self._stagnation_can_strike(world, nation, marshal.location, ally.location):
            return False
        from backend.commands.strategic import ATTACK_FUTILITY_LIMIT
        futility = getattr(world, "ai_attack_futility", None) or {}
        if futility.get(f"{marshal.name}:{weakest.name}", 0) >= ATTACK_FUTILITY_LIMIT:
            return False
        combined = self._get_combined_strength_in_region(marshal, nation, world)
        field = max(self._defending_strength_in_region(list(enemies_at_dest)),
                    int(weakest.strength))
        # FA-D29: plus what his friends next door will commit.
        field += self._muster_price(weakest, nation, world)
        base_ratio = combined / field if field > 0 else 999
        effective = self._evaluate_target_ratio(base_ratio, weakest, world)
        threshold = self._get_mood_adjusted_threshold(marshal, world)
        ai_debug(f"    [ALLY SUPPORT] priced: {marshal.name} vs the field at "
                 f"{ally.location} {effective:.2f} against a floor of {threshold:.2f}")
        return effective >= threshold

    def _find_ally_support_opportunity(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Find opportunity to support an ally who is:
        - In combat (enemy in same region)
        - Outnumbered
        - In danger

        Returns a move action to get adjacent to ally, or None.
        """
        # Cannot support if drilling or fortified
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            ai_debug(f"    {marshal.name} cannot support ally - drilling")
            return None
        if getattr(marshal, 'fortified', False):
            ai_debug(f"    {marshal.name} cannot support ally - fortified")
            return None

        self._ensure_marshal_indexes(world)

        # Get all allies from same nation (excluding self)
        # P4.75 relationship filter: exclude Hostile (-2), prioritize by relationship
        allies = [
            m for m in world.get_marshals_by_nation(nation)
            if m.name != marshal.name
            and marshal.get_relationship(m.name) >= -1  # Hostile excluded
        ]

        if not allies:
            return None

        # Sort by relationship descending: Devoted first, then Friendly, Professional, Rival
        allies.sort(key=lambda a: marshal.get_relationship(a.name), reverse=True)

        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        # Check each ally for support needs
        for ally in allies:
            # Skip if already in same region as ally (already supporting)
            if ally.location == marshal.location:
                continue

            ally_region = world.get_region(ally.location)
            if not ally_region:
                continue

            present_non_friendlies = [
                m
                for m in world.get_marshals_in_region_indexed(ally.location)
                if m.nation != nation and m.strength > 0
            ]

            # Check if ally is engaged in combat (enemy in same region)
            # Fix 3: Only count nations actually at war, not allies/neutrals
            enemies_at_ally = [
                m for m in present_non_friendlies
                if world.is_at_war(nation, m.nation)
            ]

            # Also check if ally is threatened (enemy adjacent)
            enemies_adjacent_to_ally = [
                enemy
                for adj_name in ally_region.adjacent_regions
                for enemy in world.get_hostile_marshals_in_region_indexed(adj_name, nation)
            ]

            # Determine if ally needs support
            ally_needs_support = False
            support_reason = ""

            if enemies_at_ally:
                # Ally is in active combat!
                total_enemy_strength = sum(e.strength for e in enemies_at_ally)
                if ally.strength < total_enemy_strength:
                    ally_needs_support = True
                    support_reason = f"in combat and outnumbered at {ally.location}"
                elif ally.strength < total_enemy_strength * 1.5:
                    # Even if not outnumbered, joining helps
                    ally_needs_support = True
                    support_reason = f"in combat at {ally.location}"

            elif enemies_adjacent_to_ally:
                # Ally is threatened
                total_adjacent_threat = sum(e.strength for e in enemies_adjacent_to_ally)
                if ally.strength < total_adjacent_threat:
                    ally_needs_support = True
                    support_reason = f"threatened by {len(enemies_adjacent_to_ally)} enemy(ies)"

            if not ally_needs_support:
                continue

            ai_debug(f"    {ally.name} needs support: {support_reason}")
            print(f"    [ALLY SUPPORT] {ally.name} needs support: {support_reason}")

            # Oscillation fix: don't move to a location we've already visited this turn
            my_visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())
            if ally.location in my_visited:
                ai_debug(f"    [OSCILLATION BLOCKED] Already visited {ally.location} this turn")
                print(f"    [OSCILLATION BLOCKED] {marshal.name} won't return to {ally.location} - already visited this turn")
                continue

            # If ally was at our current location and left, don't chase them
            # (they left here for a reason - prevents A→B, B→A swap)
            ally_visited = getattr(self, '_marshal_visited_locations', {}).get(ally.name, set())
            if marshal.location in ally_visited:
                ai_debug(f"    [OSCILLATION BLOCKED] {ally.name} was at {marshal.location} and left - not chasing")
                print(f"    [OSCILLATION BLOCKED] {marshal.name} won't follow {ally.name} - they left {marshal.location}")
                continue

            # Can we reach ally? Check if ally's location is adjacent to us
            if ally.location in marshal_region.adjacent_regions:
                # Check if there are enemies blocking the path.
                # FA-R1 (slice 4, Sept 4 2026): this read `present_non_
                # friendlies` — EVERY foreign corps in the ally's province —
                # and attacked the weakest "to join", so a coalition
                # partner standing WITH the ally was the target: measured,
                # Buxhowden ordered `attack ArchdukeCharles` with
                # Austria|Russia at ALLIANCE, refused as a coalition ally,
                # cooldown written. The at-war list two lines up is the one
                # that means "blocking".
                enemies_at_dest = (enemies_at_ally)
                if enemies_at_dest:
                    # Must attack to join ally
                    weakest = min(enemies_at_dest, key=lambda e: e.strength)
                    if self._lead_barred_from_field(marshal, weakest, world):
                        continue  # T0-D (GR-7)
                    if not self._ally_strike_is_worth_it(
                            marshal, nation, world, weakest, enemies_at_dest, ally):
                        continue
                    ai_debug(f"    -> Moving to support {ally.name} (attacking {weakest.name} to join)")
                    print(f"    [ALLY SUPPORT] {marshal.name} attacking {weakest.name} to support {ally.name}")
                    return {
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": weakest.name
                    }
                else:
                    # DLF-12: diplomatic permission check
                    if not self._can_ai_move_to(world, nation, ally.location, origin=marshal.location):
                        continue
                    # Can move directly to ally
                    ai_debug(f"    -> Moving to support {ally.name} at {ally.location}")
                    print(f"    [ALLY SUPPORT] {marshal.name} moving to {ally.location} to support {ally.name}")
                    return {
                        "marshal": marshal.name,
                        "action": "move",
                        "target": ally.location
                    }

            # Can we get closer to ally? Find path
            best_move = None
            best_distance = world.get_distance(marshal.location, ally.location)

            for adj_name in marshal_region.adjacent_regions:
                # Skip visited locations to prevent oscillation (A→B then B→A).
                # Each action is one hop, so revisiting a location = backtracking.
                if adj_name in my_visited:
                    continue
                # Skip if enemies present (would need to attack, handled above)
                enemies_there = [
                    m
                    for m in world.get_marshals_in_region_indexed(adj_name)
                    if m.nation != nation and m.strength > 0
                ]
                if enemies_there:
                    continue
                if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                    continue  # DLF-12

                dist = world.get_distance(adj_name, ally.location)
                if dist < best_distance:
                    best_move = adj_name
                    best_distance = dist

            if best_move:
                ai_debug(f"    -> Moving toward {ally.name} via {best_move}")
                print(f"    [ALLY SUPPORT] {marshal.name} moving toward {ally.name} via {best_move}")
                return {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": best_move
                }

        return None

    def _get_stagnation_action(self, marshal: Marshal, nation: str, world: WorldState,
                               stagnation: int, personality: str) -> Optional[Dict]:
        """
        Fix #1: Graduated stagnation breaker.

        Escalation levels:
        - Turn 2: Force unfortify + move toward nearest enemy
        - Turn 3+: Lower attack threshold and try attacking

        Returns action dict or None if no stagnation action available.
        """
        print(f"  [STAGNATION ESCALATION] {marshal.name}: idle {stagnation} turns, personality={personality}")
        self._ensure_marshal_indexes(world)

        # Can't act if broken or in retreat recovery
        if getattr(marshal, 'broken', False) or getattr(marshal, 'retreat_recovery', 0) > 0:
            return None
        if (
                _corps_is_drilling(marshal)
                or marshal.name in getattr(self, '_acted_this_phase', set())):
            # R1-4: a corps that drills, or has already acted this phase,
            # is not idle — the counter it is judged by is last phase's.
            return None
        if (A_HELD_CORPS_IS_NOT_IDLE
                and marshal.name in getattr(self, '_held_by_the_odds_this_phase', set())):
            # SR-7a: a corps the odds gate held has decided — holding its
            # ground at bad odds is the cautious kit's whole point, not
            # idleness to be broken by a forced unfortify.
            print(f"  [STAGNATION] {marshal.name}: held by the odds this phase — not idle")
            return None

        # ── TURN 2+: Force unfortify to reposition ──
        if stagnation >= 2:
            if (A_HELD_CORPS_IS_NOT_IDLE and getattr(marshal, 'fortified', False)
                    and not self._get_enemy_contacts(nation, world, marshal=marshal)
                    and not self._get_strategic_enemy_regions(nation, world)):
                # SR-7a: the breaker unfortifies a corps to MARCH it toward
                # an enemy; a court with no enemy to march toward (at peace
                # with every court it could reach) left its works for
                # nothing and re-dug them two turns later — the fortify /
                # unfortify / fortify churn the commanded arm measured on
                # Brunswick at Berlin. A corps at peace holds its works.
                print(f"  [STAGNATION] {marshal.name}: fortified at peace — nothing to march toward, holding the works")
                return None
            if getattr(marshal, 'fortified', False):
                print(f"  [STAGNATION] {marshal.name}: Force unfortify after {stagnation} idle turns")
                self._unfortified_this_turn.add(marshal.name)
                # Set 2-turn re-fortify cooldown to prevent immediate re-fortification
                world.ai_refortify_cooldown[marshal.name] = 2
                return {
                    "marshal": marshal.name,
                    "action": "unfortify"
                }

            # Force move toward nearest enemy (ignore risk assessment)
            enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
            # EAD-7: never toward a fellow member of its own league.
            fellows = league_fellows(world, nation)
            if fellows:
                enemies = [e for e in enemies if e.nation not in fellows]
            target_region = None
            target_label = None
            if enemies:
                nearest = min(enemies, key=lambda e: world.get_distance(marshal.location, e.location))
                target_region = nearest.location
                target_label = nearest.name
            else:
                strategic_targets = self._get_strategic_enemy_regions(nation, world)
                if fellows:
                    strategic_targets = [
                        r for r in strategic_targets
                        if getattr(world.get_region(r), "controller", None) not in fellows]
                if strategic_targets:
                    target_region = min(
                        strategic_targets,
                        key=lambda region_name: world.get_distance(marshal.location, region_name),
                    )
                    target_label = target_region
            if target_region:
                marshal_region = world.get_region(marshal.location)
                if marshal_region:
                    visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())

                    best_dest = None
                    # EAD-7: the straight reading first, then the lawful road
                    # (`_march_plan` — one metric per pass).
                    for road in self._march_plan(world, nation, marshal, target_region):
                        best_dist = road(marshal.location)
                        if best_dist is None:
                            continue
                        for adj_name in marshal_region.adjacent_regions:
                            if adj_name in visited:
                                continue
                            enemies_there = world.get_hostile_marshals_in_region_indexed(adj_name, nation)
                            if enemies_there:
                                continue  # Still don't walk into enemy-occupied regions
                            if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                                continue  # DLF-12
                            dist = road(adj_name)
                            if dist is not None and dist < best_dist:
                                best_dest = adj_name
                                best_dist = dist
                        if best_dest:
                            break

                    if best_dest:
                        print(
                            f"  [STAGNATION] {marshal.name}: Force move toward "
                            f"{target_label} via {best_dest} (stagnation override)"
                        )
                        return {
                            "marshal": marshal.name,
                            "action": "move",
                            "target": best_dest
                        }

                    # Fallback: no distance-reducing move, pick ANY unvisited safe region
                    fallback_dests = [
                        adj_name for adj_name in marshal_region.adjacent_regions
                        if adj_name not in visited
                        and not world.get_hostile_marshals_in_region_indexed(adj_name, nation)
                        and self._can_ai_move_to(world, nation, adj_name, origin=marshal.location)  # DLF-12
                    ]
                    # OCT27-51: a lateral step along the front, never a step
                    # away from the enemy the breaker marches toward.
                    fallback_dests = self._stagnation_fallback_dests(
                        world, marshal.location, target_region, fallback_dests)
                    if fallback_dests:
                        fallback = ai_rng(world, nation).choice(fallback_dests)   # OCT27-D13(c)
                        print(f"  [STAGNATION] {marshal.name}: Force move to {fallback} (no better option, just reposition)")
                        return {
                            "marshal": marshal.name,
                            "action": "move",
                            "target": fallback
                        }

                    # Can't move anywhere (surrounded) — try attacking weakest adjacent enemy
                    if stagnation >= 3:
                        weakest_adjacent = None
                        weakest_strength = float('inf')
                        _fellows = engagement_fellows(world, nation)
                        for adj_name in marshal_region.adjacent_regions:
                            if not self._stagnation_can_strike(world, nation, marshal.location, adj_name):
                                continue
                            _hostiles = world.get_hostile_marshals_in_region_indexed(adj_name, nation)
                            if desperation_reads_the_brakes():
                                # T0-E (GR-1): FA-N72's brakes — the pair,
                                # the stub, the futility — read where P0
                                # reads them, before the weakest is picked.
                                _hostiles = self._engageable_enemies(
                                    marshal, _hostiles, nation, world)
                            for enemy in _hostiles:
                                if enemy.nation in _fellows:
                                    continue  # EAD-7 / EC-9 (the sweep)
                                if self._lead_barred_from_field(marshal, enemy, world):
                                    continue  # T0-D (GR-7)
                                if enemy.strength < weakest_strength:
                                    weakest_adjacent = enemy
                                    weakest_strength = enemy.strength
                        if weakest_adjacent:
                            print(f"  [STAGNATION] {marshal.name}: Surrounded, attacking {weakest_adjacent.name} (desperate)")
                            return {
                                "marshal": marshal.name,
                                "action": "attack",
                                "target": weakest_adjacent.name
                            }

        # ── TURN 3+: Lower attack threshold and try attacking ──
        if stagnation >= 3:
            enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
            if enemies and desperation_reads_the_brakes():
                # T0-E (GR-1's in-arm sibling, Rule 10): the lowered-threshold
                # strike carried the same bare class — no pair, no stub, no
                # futility — one function above the surrounded arm.
                enemies = self._engageable_enemies(marshal, enemies, nation, world)
            if enemies:
                marshal_region = world.get_region(marshal.location)
                if marshal_region and not getattr(marshal, 'fortified', False):
                    # Reduce threshold: base - 0.2 - 0.1*(stagnation-3), floor 0.3
                    base_threshold = self.ATTACK_THRESHOLDS.get(personality, 1.0)
                    reduction = 0.2 + 0.1 * (stagnation - 3)
                    reduced_threshold = max(0.3, base_threshold - reduction)

                    for enemy in enemies:
                        dist = world.get_distance(marshal.location, enemy.location)
                        if dist > getattr(marshal, 'movement_range', 1):
                            continue
                        if enemy.strength <= 0:
                            continue
                        if not self._stagnation_can_strike(world, nation, marshal.location, enemy.location):
                            continue
                        # FA-8's rider (slice 4): the range arm priced ONE man
                        # while P0/P4 price the field the attack meets.
                        field = self._defending_strength_in_region(
                            self._get_hostile_marshals_in_region(enemy.location, nation, world)
                        ) or enemy.strength
                        # R1-1: never below the target himself.
                        field = max(field, int(enemy.strength))
                        ratio = marshal.strength / field
                        if ratio >= reduced_threshold:
                            print(f"  [STAGNATION] {marshal.name}: Attacking {enemy.name} with lowered threshold {reduced_threshold:.2f} (was {base_threshold:.2f}, ratio {ratio:.2f})")
                            return {
                                "marshal": marshal.name,
                                "action": "attack",
                                "target": enemy.name
                            }

        # Stagnation breaker exhausted all options — return wait so the marshal
        # is visible to the stagnation tracker (None causes it to be skipped)
        return {"marshal": marshal.name, "action": "wait"}

    def _consider_consolidation(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Fix #4: Weak marshals consolidate with strongest ally instead of ping-ponging.

        Triggers when:
        - Marshal is too weak to attack any nearby enemy (ratio < 0.5)
        - There's an ally in a different region within 3 distance
        - Moving toward ally reduces distance

        Returns move action toward strongest ally, or None.
        """
        # Don't consolidate if unable to move
        if getattr(marshal, 'fortified', False):
            return None
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None
        if getattr(marshal, 'broken', False):
            return None
        if getattr(marshal, 'retreat_recovery', 0) > 0:
            return None

        # Check if we're too weak to fight
        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        if not enemies:
            return None

        nearest_enemy = min(enemies, key=lambda e: world.get_distance(marshal.location, e.location))
        nearest_dist = world.get_distance(marshal.location, nearest_enemy.location)

        # Only consolidate if enemy is within threatening range (≤3)
        if nearest_dist > 3:
            return None

        # Check strength ratio against nearest enemy
        ratio = marshal.strength / nearest_enemy.strength if nearest_enemy.strength > 0 else 999
        if ratio >= 0.5:
            return None  # Strong enough to operate independently

        # Find strongest ally in a different region
        allies = [
            m for m in world.get_marshals_by_nation(nation)
            if m.nation == nation and m.name != marshal.name
            and m.strength > 0 and m.location != marshal.location
        ]

        if not allies:
            return None

        # Pick strongest ally within 3 distance
        reachable_allies = [
            a for a in allies
            if world.get_distance(marshal.location, a.location) <= 3
        ]
        if not reachable_allies:
            return None

        target_ally = max(reachable_allies, key=lambda a: a.strength)

        # Already adjacent to ally? Don't move (P4.75 handles joining)
        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None
        if target_ally.location == marshal.location:
            return None

        # Find adjacent region that reduces distance to ally
        visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())
        current_dist = world.get_distance(marshal.location, target_ally.location)
        best_dest = None
        best_dist = current_dist

        for adj_name in marshal_region.adjacent_regions:
            if adj_name in visited:
                continue
            # Don't walk into war enemies
            enemies_there = self._get_hostile_marshals_in_region(adj_name, nation, world)
            if enemies_there:
                continue
            if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                continue  # DLF-12

            dist = world.get_distance(adj_name, target_ally.location)
            if dist < best_dist:
                best_dest = adj_name
                best_dist = dist

        if best_dest:
            ai_debug(f"    P4.8: {marshal.name} consolidating toward {target_ally.name} via {best_dest} (ratio {ratio:.2f})")
            print(f"    [CONSOLIDATE] {marshal.name} ({marshal.strength:,}) moving toward {target_ally.name} ({target_ally.strength:,}) via {best_dest}")
            return {
                "marshal": marshal.name,
                "action": "move",
                "target": best_dest
            }

        return None

    def _consider_fortify(self, marshal: Marshal, world: WorldState) -> Optional[Dict]:
        """Consider fortifying (cautious marshals prefer this)."""
        # S5-1: a marshal already in square formation must NOT fortify. The two
        # are mutually-exclusive defensive postures (TACTICAL_TRIANGLE_SPEC
        # §239-240); fortifying auto-breaks the square, and P2.5 re-forms it the
        # next turn vs the same cavalry — a self-cancelling loop (Moore, live).
        # Hold the square that P2.5 already chose.
        if getattr(marshal, 'square_formation', False):
            return None
        # Don't fortify if already fortified
        if getattr(marshal, 'fortified', False):
            from backend.models.personality_modifiers import get_max_fortify_bonus
            personality = self._get_effective_personality(marshal, world)
            max_bonus = get_max_fortify_bonus(personality)
            current_bonus = getattr(marshal, 'defense_bonus', 0)

            # ════════════════════════════════════════════════════════════
            # DECAY CHECK (Phase 3): Don't stay fortified if decaying to nothing
            # If already fortified and decaying with low bonus, unfortify instead
            # ════════════════════════════════════════════════════════════
            turns_fortified = getattr(marshal, 'turns_fortified', 0)
            is_cavalry = getattr(marshal, 'cavalry', False)

            # Decay thresholds by personality (same as world_state.py)
            decay_config = {
                "aggressive": {"start": 4, "floor": 0.0},
                "balanced": {"start": 6, "floor": 0.0},
                "cautious": {"start": 8, "floor": 0.05},
                "literal": {"start": 8, "floor": 0.05},
            }
            default_decay = {"start": 6, "floor": 0.0}
            decay_settings = decay_config.get(personality, default_decay)

            is_decaying = not is_cavalry and turns_fortified >= decay_settings["start"]
            floor = decay_settings["floor"]

            # If decaying and bonus is low (< 3% above floor), don't stay fortified
            # This prevents wasting turns maintaining crumbling fortifications
            if is_decaying and current_bonus < floor + 0.03:
                ai_debug(f"    {marshal.name}: fortifications decaying to nothing, should unfortify")
                return None  # Will trigger unfortify via other logic or let it collapse

            if current_bonus >= max_bonus:
                return None  # Already at max
            return None  # Already fortifying, will grow automatically

        # Don't fortify if drilling
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None

        if _cavalry_under_the_limit(marshal):
            # R1-7 (slice-4 review round): the third producer of the parked
            # horse — the frontier-fortify rung buys DEFENSIVE then a fort,
            # and the cavalry limit forces both out at three turns (-3 trust
            # each). Cavalry is not parked here either.
            return None

        # ════════════════════════════════════════════════════════════
        # DON'T fortify if engaged with enemy in same region!
        # Must fight them first, not hide behind walls.
        # ════════════════════════════════════════════════════════════
        enemies_in_region = self._get_hostile_marshals_in_same_region(marshal, world)
        if enemies_in_region:
            ai_debug(f"    P5: Can't fortify - engaged with {[e.name for e in enemies_in_region]}")
            return None

        # Switch to defensive stance first if not already
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)
        if current_stance != Stance.DEFENSIVE:
            return {
                "marshal": marshal.name,
                "action": "stance_change",
                "target": "defensive"
            }

        return {
            "marshal": marshal.name,
            "action": "fortify"
        }

    def _consider_heal_drill(self, marshal: Marshal, nation: str, world: WorldState,
                             personality: str, current_region) -> Optional[Dict]:
        """P4.9 "drill to heal" (the AI drill fix, user-directed Sept 27,
        2026). A corps below HEAL_MORALE_BELOW drills to restore its morale
        (+10 a drill, +15 on a training ground, + its court's drill law) —
        every personality but the literal (MC-V-2, LITERALS_DRILL_TO_HEAL),
        when:
          * it is a real corps (STUB_STRENGTH_FLOOR), neither broken nor
            recovering, and the executor would take the order (its own
            `drill_refusal`);
          * no corps at war with its court could reach it before the drill
            ends (`drill_reach_threat`);
          * no more pressing duty of a lower rung applies — P6.5's supply
            move, the AI-3c war-intent frontier, P7.4's reinforcement of a
            threatened ally.
        It ignores P6's shock-bonus gate (a bonus only an attack clears: a
        corps at peace would heal once)."""
        if personality == "literal" and not LITERALS_DRILL_TO_HEAL:
            return None
        if int(getattr(marshal, "morale", 100) or 0) >= HEAL_MORALE_BELOW:
            return None
        if int(marshal.strength or 0) < STUB_STRENGTH_FLOOR:
            return None
        if self._corps_takes_no_ground(marshal):
            return None
        from backend.commands.tactical_executor import (
            ONE_STANCE_RULE_FOR_DRILL, drill_refusal)
        # CQ-22 (SR-7a): the rung asks the executor's own gate, stance included.
        refused, _short = drill_refusal(world, marshal,
                                        stance_gate=ONE_STANCE_RULE_FOR_DRILL)
        if refused:
            return None
        threat = drill_reach_threat(world, marshal)
        if threat is not None:
            ai_debug(f"    P4.9: {marshal.name} will not drill — {threat.name} "
                     f"({threat.nation}) at {threat.location} could reach him")
            return None
        if current_region and self._supply_pressure_move(marshal, nation, world, current_region):
            return None
        from backend.game_logic.war_council import get_intent_frontier
        if get_intent_frontier(world, nation):
            return None
        if self._find_defensive_reinforcement_position(marshal, nation, world):
            return None
        return {
            "marshal": marshal.name,
            "action": "drill"
        }

    def _consider_drill(self, marshal: Marshal, world: WorldState) -> Optional[Dict]:
        """Consider drilling (aggressive marshals like this when no threat)."""
        # Don't drill if already drilling or have bonus
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None
        if getattr(marshal, 'shock_bonus', 0) > 0:
            return None  # Already have bonus
        # FA-R2 (slice 4, Sept 4 2026): the executor refuses a FORTIFIED
        # corps ("Abandon fortification first") — fourteen of the ambient
        # board's twenty-three cooldown writes were this order.
        if getattr(marshal, 'fortified', False):
            ai_debug(f"    P6: Can't drill - {marshal.name} is fortified")
            return None

        # Don't drill if enemy in SAME region or adjacent (vulnerable during drill)
        nation = marshal.nation
        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        marshal_region = world.get_region(marshal.location)

        if marshal_region:
            for enemy in enemies:
                # Check same region (engaged!)
                if enemy.location == marshal.location:
                    ai_debug(f"    P6: Can't drill - engaged with {enemy.name}")
                    return None
                # Check adjacent
                if enemy.location in marshal_region.adjacent_regions:
                    ai_debug(f"    P6: Can't drill - {enemy.name} adjacent")
                    return None

        # The AI drill fix: no drill where a corps at war could reach him
        # before it ends (the ONE reach predicate, shared with P4.9).
        threat = drill_reach_threat(world, marshal)
        if threat is not None:
            ai_debug(f"    P6: Can't drill - {threat.name} could reach him")
            return None

        # CQ-22 (SR-7a): the rung asks the executor's STANCE gate — the one
        # rule the player's road always had — so no drill the executor now
        # refuses for the stance is ever ordered. (The rung keeps its own
        # fog-adjacent and reach checks above; the executor's other gates
        # are its own.)
        from backend.commands.tactical_executor import (
            ONE_STANCE_RULE_FOR_DRILL, _aggressive_stance_refusal)
        if ONE_STANCE_RULE_FOR_DRILL and _aggressive_stance_refusal(marshal, "drill"):
            ai_debug(f"    P6: Can't drill - {marshal.name} is in AGGRESSIVE stance")
            return None

        return {
            "marshal": marshal.name,
            "action": "drill"
        }

    def _supply_pressure_move(self, marshal: Marshal, nation: str, world: WorldState,
                              current_region) -> Optional[Dict]:
        """P6.5's decision, ONE source (extracted by the AI drill fix, Sept 27,
        2026 — the P4.9 heal rung yields to it): the relocation a corps over
        its province's supply by half makes, or None. Byte-identical to the
        rung it was lifted from."""
        # PC15-D2 rider: the SAME effective cap the attrition applies
        # (home/ally 1.5×, naval shore verdict) — the rung read raw
        # `supply_capacity`, a pre-existing shown≠applied gap that
        # made the AI flee provinces that actually fed it.
        supply_cap = world.get_effective_supply_cap(
            nation, current_region)
        total_troops_here = sum(
            m.strength for m in world.get_marshals_in_region_indexed(marshal.location)
            if m.strength > 0
        )
        supply_excess_ratio = (total_troops_here - supply_cap) / supply_cap if supply_cap > 0 else 0

        _rung_blind = (
            _corps_is_drilling(marshal)
            or (_fortified_corps_never_marches()
                and getattr(marshal, 'fortified', False)))
        # R1-5 / R1-8: a drilling corps cannot march and a fortified one
        # is refused at the movement seam now — the rung stops ordering
        # what the executor will refuse (P7.5 unfortifies a truly idle one).
        if supply_excess_ratio > 0.50 and not _rung_blind:  # 5% attrition tier
            ai_debug(f"  P6.5: Supply pressure at {marshal.location} "
                     f"({total_troops_here:,} troops, {supply_cap:,} capacity, "
                     f"{supply_excess_ratio:.0%} over)")

            best_supply_region = None
            best_supply_margin = -999999

            for adj_name in current_region.adjacent_regions:
                adj_region = world.get_region(adj_name)
                if not adj_region:
                    continue
                if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                    continue  # DLF-12: diplomatic permission check
                if self._supply_dest_held(world, nation, adj_name):
                    continue  # a march, not an attack (the sweep)

                # PC15-D2 rider: effective cap here too (see above).
                adj_cap = world.get_effective_supply_cap(
                    nation, adj_region)
                troops_at_dest = sum(
                    m.strength for m in world.get_marshals_in_region_indexed(adj_name)
                    if m.strength > 0
                )
                supply_margin = adj_cap - troops_at_dest - marshal.strength
                if supply_margin > best_supply_margin:
                    best_supply_margin = supply_margin
                    best_supply_region = adj_name

            if best_supply_region and best_supply_margin > -marshal.strength:
                ai_debug(f"  -> P6.5: Relocating to {best_supply_region} "
                         f"(supply margin: {best_supply_margin:,})")
                return {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": best_supply_region
                }
            else:
                ai_debug("  P6.5: No better supply region adjacent — staying")
        return None

    def _consider_garrison(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """
        Consider garrisoning the marshal's current region (P6.75).

        Defensive luxury — garrison vulnerable border regions with excess strength.
        Uses same _execute_garrison as the player (Building Blocks principle).

        Conditions:
        - Marshal strength >= AI_GARRISON_MIN_STRENGTH (20k)
        - Current region controlled by marshal's nation
        - No existing garrison in region
        - Region is adjacent to at least 1 non-friendly region (vulnerable border)
        - No enemy marshal in current region or adjacent (safe to split)
        - No other friendly marshal in current region (they can defend instead)
        - 1 per nation per turn cap (checked before calling this method)

        TODO (1805): Check HOLD orders — "no other friendly marshal" should
        ideally be "no other friendly marshal with HOLD order" to avoid
        garrisoning when all friendlies are passing through.
        """
        self._ensure_marshal_indexes(world)

        # Can't garrison if drilling or fortified (executor would reject, but skip early)
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            ai_debug(f"    P6.75: {marshal.name} cannot garrison - drilling")
            return None
        if getattr(marshal, 'fortified', False):
            ai_debug(f"    P6.75: {marshal.name} cannot garrison - fortified")
            return None

        # Nation garrison cap check (same cap as player — Building Blocks).
        # Golden Rule 8: count over the cached region index (Slice 8 audit).
        from backend.commands.executor import CommandExecutor
        nation_garrisons = sum(
            1 for r_name in world.get_nation_regions(nation)
            if world.regions[r_name].garrison_strength > 0
        )
        if nation_garrisons >= CommandExecutor.GARRISON_MAX_PER_NATION:
            ai_debug(f"    P6.75: {nation} at garrison cap ({nation_garrisons}/{CommandExecutor.GARRISON_MAX_PER_NATION})")
            return None

        # Strength check — need excess troops to detach
        if marshal.strength < self.AI_GARRISON_MIN_STRENGTH:
            ai_debug(f"    P6.75: {marshal.name} too weak to garrison "
                     f"({marshal.strength:,} < {self.AI_GARRISON_MIN_STRENGTH:,})")
            return None

        current_region = world.get_region(marshal.location)
        if not current_region:
            return None

        # Must control this region
        if current_region.controller != nation:
            ai_debug(f"    P6.75: {marshal.name} not in own territory ({current_region.controller})")
            return None

        # No existing garrison
        if current_region.garrison_strength > 0:
            ai_debug(f"    P6.75: {current_region.name} already garrisoned ({current_region.garrison_strength:,})")
            return None

        # Check for enemy marshals in current or adjacent regions (not safe to split)
        for enemy in world.get_live_visible_enemies_in_region(marshal.location, nation):
            ai_debug(f"    P6.75: Enemy {enemy.name} in region - unsafe to garrison")
            return None
        for adj_name in current_region.adjacent_regions:
            enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
            if enemies_there:
                ai_debug(f"    P6.75: Enemy {enemies_there[0].name} adjacent ({adj_name}) - unsafe to garrison")
                return None

        # Check for other friendly marshals in region (they can defend instead)
        friendly_here = world.get_friendly_marshals_in_region_indexed(
            marshal.location,
            nation,
            exclude_name=marshal.name,
        )
        if friendly_here:
            ai_debug(f"    P6.75: {friendly_here[0].name} already in region - no garrison needed")
            return None

        # Must be adjacent to at least 1 non-friendly region (vulnerable border)
        has_vulnerable_border = False
        for adj_name in current_region.adjacent_regions:
            adj_region = world.get_region(adj_name)
            if adj_region and adj_region.controller != nation:
                has_vulnerable_border = True
                break

        if not has_vulnerable_border:
            ai_debug(f"    P6.75: {current_region.name} fully surrounded by friendly territory")
            return None

        # All conditions met — garrison this region
        print(f"  [AI GARRISON] {marshal.name} garrisoning {current_region.name} "
              f"(strength {marshal.strength:,}, border region)")
        return {
            "marshal": marshal.name,
            "action": "garrison"
        }

    def _march_plan(self, world, nation: str, marshal, target_region: str):
        """EAD-7: the metrics a march hop is tried against, in order — the
        first pass that finds a hop wins. The straight distance first (the
        shipped reading, so every march that already found its hop finds the
        same one); then, when no straight hop is open and a lawful road leads
        from where the marshal stands, the distance along that road
        (`lawful_distances_to`) — the corps that stood still at a closed
        neutral now walks around it. Lever down, or no lawful road: the
        straight distance alone. Measured beside two stronger forms (the
        straight hop forbidden to step back along the road; the lawful road
        alone): the same France at turn 40 on every seed measured, so the
        smallest change ships (`docs/audits/ECONOMY_GATE_2026_10_05.md` §7)."""
        def straight(region):
            return world.get_distance(region, target_region)

        if not THE_MARCH_READS_THE_LAWFUL_ROAD:
            return [straight]
        lawful = lawful_distances_to(world, nation, target_region, marshal.location)
        if not lawful or lawful.get(marshal.location) is None:
            return [straight]
        return [straight, lawful.get]

    def _consider_strategic_move(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """Consider moving strategically."""
        self._ensure_marshal_indexes(world)

        personality = self._get_effective_personality(marshal, world)

        # Don't move if fortified (lose bonus)
        if getattr(marshal, 'fortified', False):
            return None

        # Don't move if drilling
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None

        # ════════════════════════════════════════════════════════════
        # ARTILLERY ANTI-OSCILLATION: If artillery has adjacent targets
        # and hasn't moved this turn, DO NOT move — stay and bombard.
        # ════════════════════════════════════════════════════════════
        if getattr(marshal, 'artillery', False) and not getattr(marshal, 'moved_this_turn', False):
            marshal_region = world.get_region(marshal.location)
            if marshal_region:
                adj_enemies = self._get_hostile_marshals_in_adjacent_regions(marshal, world)
                # Session G4: a battery on neutral ground has no target to
                # stay for — it may not fire from there.
                adj_enemies = [e for e in adj_enemies
                               if not _fires_from_a_sanctuary(world, marshal, e.nation)]
                if adj_enemies:
                    ai_debug(f"  P7: Artillery {marshal.name} has adjacent targets — staying to bombard")
                    return None  # Skip P7, let P4 handle attack

        enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
        # EAD-7: the league aims at its enemy, never at a fellow member.
        fellows = league_fellows(world, nation)
        if fellows:
            enemies = [e for e in enemies if e.nation not in fellows]
        strategic_targets = []
        if not enemies:
            strategic_targets = self._get_strategic_enemy_regions(nation, world)
            if fellows:
                strategic_targets = [
                    r for r in strategic_targets
                    if getattr(world.get_region(r), "controller", None) not in fellows]

        # AI-3c (§13.1 — "the army agrees with the ledger"): a court whose
        # war council holds a live crisis masses on its design's frontier
        # BEFORE the declaration — the fore-warned war visible on the map.
        # The bias rides the SAME movement scoring every marshal uses (GR5)
        # and releases the turn the crisis cools (the store empties — no
        # latch). Deckless worlds: war_intents is empty, byte-identical.
        # A court fighting a real war ignores it (enemies win the rung).
        if not enemies and not strategic_targets:
            from backend.game_logic.war_council import get_intent_frontier
            frontier = get_intent_frontier(world, nation)
            if frontier:
                strategic_targets = list(frontier)
        if not enemies and not strategic_targets:
            return None

        # Get visited locations to prevent oscillation
        visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())

        # ════════════════════════════════════════════════════════════
        # P4.76: CO-LOCATION PERSISTENCE GUARD
        # Don't move away from co-located ally when threat is nearby
        # ════════════════════════════════════════════════════════════
        if self._should_maintain_co_location(marshal, nation, world):
            ai_debug(f"  P4.76: {marshal.name} maintaining co-location with ally — skipping P7 movement")
            return None

        # ════════════════════════════════════════════════════════════
        # ARTILLERY P7: Use position scoring for destination selection
        # ════════════════════════════════════════════════════════════
        if getattr(marshal, 'artillery', False):
            marshal_region = world.get_region(marshal.location)
            if not marshal_region:
                return None

            # FUN-B5 KEEP (December 6, 2026): a gun corps that stands with a
            # corps of its own line does not walk off to a "better post" by
            # itself (Britain's left Moore in London for Cornwall on turn 3,
            # by this score, and sat there) - it moves when its line moves
            # (`_guns_march_to_their_army`).
            if self._guns_keep_to_their_line(marshal, world):
                ai_debug(f"    P7: Artillery {marshal.name} stays with its line")
                return None

            current_score = self._score_artillery_position(marshal.location, marshal, nation, world)
            best_dest = None
            best_score = current_score

            for adj_name in marshal_region.adjacent_regions:
                if adj_name in visited:
                    continue
                enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
                if enemies_there:
                    continue
                if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                    continue  # DLF-12
                score = self._score_artillery_position(adj_name, marshal, nation, world)
                if score > best_score:
                    best_score = score
                    best_dest = adj_name

            if best_dest:
                ai_debug(f"    P7: Artillery {marshal.name} repositioning to {best_dest} (score {best_score} vs current {current_score})")
                return {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": best_dest
                }
            return None

        if personality == "aggressive":
            # Move toward nearest enemy contact or hostile-controlled region
            # (NA-3 §5.6: agenda targets get distance-equivalent credit).
            if enemies:
                target_region = min(
                    enemies,
                    key=lambda e: self._agenda_biased_distance(
                        marshal.location, e.location, nation, world)
                    - self._hunt_credit(marshal, e, nation, world),
                ).location
            else:
                target_region = min(
                    strategic_targets,
                    key=lambda region_name: self._agenda_biased_distance(
                        marshal.location, region_name, nation, world),
                )

            # Find adjacent region closest to enemy, with P4.77 + combined arms tiebreakers
            marshal_region = world.get_region(marshal.location)
            if not marshal_region:
                return None

            best_dest = None
            best_score = -999
            # EAD-7: the straight reading first, then the lawful road
            # (`_march_plan` — one metric per pass).
            for road in self._march_plan(world, nation, marshal, target_region):
                current_distance = road(marshal.location)
                if current_distance is None:
                    continue
                for adj_name in marshal_region.adjacent_regions:
                    # Skip visited locations — one hop per action, revisiting = backtracking
                    if adj_name in visited:
                        ai_debug(f"    P7: Skipping {adj_name} - already visited this turn")
                        continue
                    # Cannot MOVE into enemy-occupied region - must ATTACK
                    marshals_there = world.get_marshals_in_region_indexed(adj_name)
                    enemies_there = [m for m in marshals_there if m.nation != nation and m.strength > 0
                                    and world.is_at_war(nation, m.nation)]
                    if enemies_there:
                        ai_debug(f"    P7: Skipping {adj_name} - enemies present (must attack)")
                        continue
                    if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                        continue  # DLF-12

                    dist = road(adj_name)
                    if dist is None or dist >= current_distance:
                        continue  # Must reduce distance to enemy (EAD-7: on a road)

                    # Scoring: distance reduction (primary), ally adjacency + combined arms (tiebreakers)
                    score = (current_distance - dist) * 1000
                    score += self._get_ally_adjacency_bonus(adj_name, marshal, nation, world)
                    score += self._get_combined_arms_bonus(adj_name, marshal, nation, world)
                    # Coalition convergence bias (§5b)
                    score += self._get_convergence_bias_score(adj_name, nation, world)

                    if score > best_score:
                        best_score = score
                        best_dest = adj_name
                if best_dest:
                    break

            if best_dest:
                return {
                    "marshal": marshal.name,
                    "action": "move",
                    "target": best_dest
                }
        elif personality == "cautious":
            marshal_region = world.get_region(marshal.location)
            if not marshal_region:
                return None

            # Check if threatened (enemy adjacent)
            enemy_adjacent = False
            for enemy in enemies:
                if enemy.location in marshal_region.adjacent_regions:
                    enemy_adjacent = True
                    break

            if enemy_adjacent:
                # Cautious fallback: move toward friendly territory if threatened
                best_dest = None
                best_score = -999

                for adj_name in marshal_region.adjacent_regions:
                    # Skip visited locations — one hop per action, revisiting = backtracking
                    if adj_name in visited:
                        continue
                    adj_region = world.get_region(adj_name)
                    if not adj_region:
                        continue

                    # Skip enemy-occupied regions (war enemies only)
                    enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
                    if enemies_there:
                        continue
                    if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                        continue  # DLF-12

                    score = 0
                    # Prefer friendly controlled regions
                    if adj_region.controller == nation:
                        score += 10
                    # Prefer regions with allies (mutual support)
                    allies_there = world.get_friendly_marshals_in_region_indexed(
                        adj_name,
                        nation,
                        exclude_name=marshal.name,
                    )
                    if allies_there:
                        score += 5
                    # P4.77: Ally adjacency bonus (relationship-weighted)
                    score += self._get_ally_adjacency_bonus(adj_name, marshal, nation, world)
                    # Combined arms awareness
                    score += self._get_combined_arms_bonus(adj_name, marshal, nation, world)

                    if score > best_score:
                        best_score = score
                        best_dest = adj_name

                if best_dest:
                    ai_debug(f"    P7: Cautious fallback to {best_dest} (score={best_score})")
                    return {
                        "marshal": marshal.name,
                        "action": "move",
                        "target": best_dest
                    }
            else:
                # ═══════════════════════════════════════════════════════════
                # CAUTIOUS ADVANCE: When not threatened and not fortified,
                # advance toward nearest enemy at a measured pace.
                # This prevents cautious AI from sitting in place forever.
                # Only advances when stagnation >= 1 (gave the AI one turn to
                # fortify/drill first, then it starts moving).
                # ═══════════════════════════════════════════════════════════
                stagnation = world.ai_stagnation_turns.get(marshal.name, 0)
                is_fortified = getattr(marshal, 'fortified', False)

                if not is_fortified and stagnation >= 1:
                    # NA-3 §5.6: the same agenda distance credit as the
                    # aggressive arm — a cautious court still advances on
                    # its design when hops are otherwise comparable.
                    if enemies:
                        target_region = min(
                            enemies,
                            key=lambda e: self._agenda_biased_distance(
                                marshal.location, e.location, nation, world)
                            - self._hunt_credit(marshal, e, nation, world),
                        ).location
                    else:
                        target_region = min(
                            strategic_targets,
                            key=lambda region_name: self._agenda_biased_distance(
                                marshal.location, region_name, nation, world),
                        )
                    best_dest = None
                    best_score = -999
                    # EAD-7: the straight reading first, then the lawful road
                    # (`_march_plan` — one metric per pass).
                    for road in self._march_plan(world, nation, marshal, target_region):
                        current_dist = road(marshal.location)
                        if current_dist is None:
                            continue
                        for adj_name in marshal_region.adjacent_regions:
                            if adj_name in visited:
                                continue
                            # Cannot MOVE into enemy-occupied region (war enemies only)
                            enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
                            if enemies_there:
                                continue
                            if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                                continue  # DLF-12
                            dist = road(adj_name)
                            if dist is None or dist >= current_dist:
                                continue  # Must reduce distance (EAD-7: on a road)

                            # Scoring: distance reduction (primary), ally adjacency + combined arms (tiebreakers)
                            score = (current_dist - dist) * 1000
                            score += self._get_ally_adjacency_bonus(adj_name, marshal, nation, world)
                            score += self._get_combined_arms_bonus(adj_name, marshal, nation, world)
                            # Coalition convergence bias (§5b)
                            score += self._get_convergence_bias_score(adj_name, nation, world)

                            if score > best_score:
                                best_score = score
                                best_dest = adj_name
                        if best_dest:
                            break

                    if best_dest:
                        ai_debug(
                            f"    P7: Cautious advance toward {target_region} "
                            f"via {best_dest} (stagnation={stagnation})"
                        )
                        return {
                            "marshal": marshal.name,
                            "action": "move",
                            "target": best_dest
                        }

                    # Balance patch: Fallback when no distance-reducing move exists.
                    # Pick any safe adjacent region to avoid dead-end stagnation.
                    # At stagnation >= 3, allow ANY safe region (not just friendly).
                    # OCT27-51's sibling: a lateral first step, never a step
                    # away from the enemy the advance marches toward (the
                    # same contact-keeping helper as the breaker's fallback).
                    if stagnation >= 2:
                        candidates = []
                        for adj_name in marshal_region.adjacent_regions:
                            if adj_name in visited:
                                continue
                            enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
                            if enemies_there:
                                continue
                            if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                                continue  # DLF-12
                            adj_region = world.get_region(adj_name)
                            if not adj_region:
                                continue
                            # At stagnation >= 3, any safe region is acceptable
                            if adj_region.controller == nation or stagnation >= 3:
                                candidates.append(adj_name)
                        candidates = self._stagnation_fallback_dests(
                            world, marshal.location, target_region, candidates)
                        if candidates:
                            adj_name = candidates[0]
                            friendly = getattr(world.get_region(adj_name), "controller", None) == nation
                            ai_debug(f"    P7: Cautious fallback to {adj_name} (stagnation={stagnation}, friendly={friendly})")
                            return {
                                "marshal": marshal.name,
                                "action": "move",
                                "target": adj_name
                            }

        return None

    def _get_default_action(self, marshal: Marshal, world: WorldState) -> Optional[Dict]:
        """
        Get default action when no other priority applies.

        Returns None if marshal is already in optimal state (ends turn early).
        This prevents pointless actions like defending when already fortified.
        """
        personality = self._get_effective_personality(marshal, world)
        current_stance = getattr(marshal, 'stance', Stance.NEUTRAL)

        ai_debug(f"  P8: Default action check - {personality}, stance={current_stance}")

        # ════════════════════════════════════════════════════════════
        # SAFETY NET: Universal engagement check
        # NOTE: P0 now handles engagement at start of _evaluate_marshal
        # This is redundant but kept as a safety net in case P0 is bypassed
        # ════════════════════════════════════════════════════════════
        enemies_in_region = self._engageable_enemies(
            marshal, self._get_hostile_marshals_in_same_region(marshal, world),
            marshal.nation, world)  # FA-N72 + FA-35: same brakes as P0
        print(f"  [P8 UNIVERSAL] {marshal.name} at {marshal.location}: enemies_in_region = {[e.name for e in enemies_in_region]}")

        if enemies_in_region:
            # ENGAGED! Must deal with enemy - attack if possible, else wait
            weakest = min(enemies_in_region, key=lambda e: e.strength)
            ratio = marshal.strength / weakest.strength if weakest.strength > 0 else 999
            threshold = self._get_mood_adjusted_threshold(marshal, world)
            print(f"  [P8 UNIVERSAL] {marshal.name} vs {weakest.name}: ratio={ratio:.2f}, threshold={threshold:.2f}")

            if ratio >= threshold:
                ai_debug(f"  -> P8: ENGAGED - attacking {weakest.name} (ratio {ratio:.2f} >= {threshold:.2f})")
                return {
                    "marshal": marshal.name,
                    "action": "attack",
                    "target": weakest.name
                }
            else:
                # Can't win but still engaged - wait (don't try to fortify!)
                ai_debug(f"  -> P8: ENGAGED but can't win - waiting (ratio {ratio:.2f} < {threshold:.2f})")
                return {
                    "marshal": marshal.name,
                    "action": "wait"
                }

        # ════════════════════════════════════════════════════════════
        # RETREAT RECOVERY CHECK: Block certain actions during recovery
        # ════════════════════════════════════════════════════════════
        retreat_recovery = getattr(marshal, 'retreat_recovery', 0)
        if retreat_recovery > 0:
            ai_debug(f"  P8: In retreat recovery ({retreat_recovery} turns) - limited options")
            # During retreat recovery, can only: wait, move, recruit, defensive_stance
            # Cannot: attack, fortify, drill, aggressive_stance
            if current_stance != Stance.DEFENSIVE:
                ai_debug("  -> P8: Recovery mode - switching to defensive stance")
                return {
                    "marshal": marshal.name,
                    "action": "stance_change",
                    "target": "defensive"
                }
            # Already defensive - just wait
            ai_debug("  -> P8: Recovery mode - waiting")
            return {
                "marshal": marshal.name,
                "action": "wait"
            }

        # Not engaged - continue with personality-based defaults
        # The AI drill fix: R1-5's guard, for EVERY branch below (it sat in
        # the cautious branch alone; Paget, drilling at London, was ordered
        # an aggressive stance on the commanded arm's turn 17).
        if _corps_is_drilling(marshal):
            return {"marshal": marshal.name, "action": "wait"}
        if personality == "aggressive":
            # Prefer aggressive stance
            if current_stance != Stance.AGGRESSIVE:
                ai_debug("  -> P8: Change to aggressive stance")
                return {
                    "marshal": marshal.name,
                    "action": "stance_change",
                    "target": "aggressive"
                }

            # Already aggressive - check if we should retreat (badly outnumbered)
            # Fix #2: Don't retreat if we just advanced toward enemy via P7
            advanced = getattr(self, '_advanced_this_turn', set())
            enemies = self._get_enemy_contacts(marshal.nation, world, marshal=marshal)
            adjacent_enemies = [
                e for e in enemies
                if world.get_distance(marshal.location, e.location) <= 1 and e.strength > 0
            ]
            if marshal.name not in advanced:
                if adjacent_enemies:
                    strongest_enemy = max(adjacent_enemies, key=lambda e: e.strength)
                    ratio = marshal.strength / strongest_enemy.strength if strongest_enemy.strength > 0 else 999

                    # If badly outnumbered (ratio < 0.5), consider tactical retreat
                    if ratio < 0.5:
                        retreat_dest = self._find_retreat_destination(marshal, marshal.nation, world)
                        if retreat_dest:
                            ai_debug(f"  -> P8: Tactical retreat to {retreat_dest} (outnumbered {ratio:.2f})")
                            return {
                                "marshal": marshal.name,
                                "action": "move",
                                "target": retreat_dest
                            }
            else:
                ai_debug(f"  -> P8: Suppressing retreat - {marshal.name} advanced via P7 this turn")

            # Already aggressive with no retreat needed and no adjacent enemies.
            # If no adjacent enemies at all, marshal is in optimal aggressive state —
            # return None to signal "nothing useful" and end turn early (like cautious P8).
            if not adjacent_enemies:
                ai_debug("  -> P8: Already aggressive, no adjacent enemies, nothing to do")
                print(f"  [P8 OPTIMAL] {marshal.name} is aggressive with nothing to do - ending turn")
                return None
            # Adjacent enemies exist but not badly outnumbered — wait for next evaluation
            ai_debug("  -> P8: Already aggressive, waiting (enemies nearby)")
            return {
                "marshal": marshal.name,
                "action": "wait"
            }

        elif personality == "cautious":
            # Check if engaged with enemy - must deal with them, not fortify!
            enemies_in_region = self._engageable_enemies(
                marshal, self._get_hostile_marshals_in_same_region(marshal, world),
                marshal.nation, world)  # FA-N72 + FA-35: same brakes as P0
            ai_debug(f"  P8: {marshal.name} at {marshal.location}, enemies_in_region={[e.name for e in enemies_in_region]}")
            if enemies_in_region:
                # Engaged! Attack the weakest enemy we can beat
                weakest = min(enemies_in_region, key=lambda e: e.strength)
                ratio = marshal.strength / weakest.strength if weakest.strength > 0 else 999
                threshold = self._get_mood_adjusted_threshold(marshal, world)
                if ratio >= threshold:
                    ai_debug(f"  -> P8: Cautious but engaged - attacking {weakest.name}")
                    return {
                        "marshal": marshal.name,
                        "action": "attack",
                        "target": weakest.name
                    }
                else:
                    # Can't win - just wait
                    ai_debug(f"  -> P8: Engaged but can't win (ratio {ratio:.2f} < {threshold:.2f}), waiting")
                    return {
                        "marshal": marshal.name,
                        "action": "wait"
                    }

            # Not engaged - normal cautious behavior
            if _corps_is_drilling(marshal):
                # R1-5: a drilling corps is refused both arms below.
                return {"marshal": marshal.name, "action": "wait"}
            if _cavalry_under_the_limit(marshal):
                # R1-7: cavalry is never parked in DEFENSIVE or a fort by the
                # cautious default — the limit forces it out at three turns.
                return {"marshal": marshal.name, "action": "wait"}
            # Prefer defensive stance
            if current_stance != Stance.DEFENSIVE:
                ai_debug("  -> P8: Change to defensive stance")
                return {
                    "marshal": marshal.name,
                    "action": "stance_change",
                    "target": "defensive"
                }
            # Already defensive - fortify if not already (and not on re-fortify cooldown)
            refortify_blocked = (
                marshal.name in getattr(self, '_unfortified_this_turn', set())
                or world.ai_refortify_cooldown.get(marshal.name, 0) > 0
            )
            if (not getattr(marshal, 'fortified', False)
                    and not refortify_blocked
                    and not getattr(marshal, 'square_formation', False)):
                # S5-1: hold the square rather than churn into fortification.
                ai_debug("  -> P8: Fortify (defensive, not fortified)")
                return {
                    "marshal": marshal.name,
                    "action": "fortify"
                }
            # Can't fortify (cooldown/unfortified this turn) — wait instead of ending turn
            if not getattr(marshal, 'fortified', False) and refortify_blocked:
                ai_debug("  -> P8: Can't fortify (cooldown), waiting")
                return {
                    "marshal": marshal.name,
                    "action": "wait"
                }
            # Already defensive AND fortified - check if there's ANYTHING useful
            # If fortification opportunity check (P3.5) already decided to stay
            # fortified, then there's truly nothing to do. Return None to end turn.
            ai_debug("  -> P8: Already defensive+fortified, nothing to do")
            print(f"  [P8 OPTIMAL] {marshal.name} is defensive+fortified with nothing to do - ending turn")
            return None  # Signal "nothing useful" to trigger early turn termination

        else:
            # Balanced/other personalities - wait as default
            ai_debug("  -> P8: Balanced personality, waiting")
            return {
                "marshal": marshal.name,
                "action": "wait"
            }

    # ── The October 27, 2026 sweep's seams (OCT27-39 … 50). Each is a
    # function a series arm can hold down (`--seam MODULE:NAME=EXPR`), so a
    # recorded board is reproducible with the sweep's logic off; the
    # attribution record is `tools/_oct27_series_arms.py`.
    def _capture_intent_allowed(self, world, nation: str, marshal: Marshal, adj_name: str) -> bool:
        """OCT27-40: may a fortified corps come down for `adj_name`? P4.5's own
        gates - the crossing and WIN-D2's spoils rule. Down: True."""
        return (self._can_ai_move_to(world, nation, adj_name, origin=marshal.location)
                and not self._defers_spoils_to_ally(marshal, adj_name, nation, world))

    def _liberation_holder_ok(self, world, nation: str, ctrl) -> bool:
        """OCT27-39: a liberation target's holder must be AT WAR with the
        court (the objective outlives a truce). Down: True."""
        return bool(ctrl) and bool(world.is_at_war(nation, ctrl))

    def _order_affordable(self, world, action: str, remaining: int) -> bool:
        """OCT27-42: a paid order's cost against the actions left. Down: True."""
        if not self._action_costs_point(action):
            return True
        return int(world.get_action_cost(action)) <= int(remaining)

    def _recovery_holds_fortified(self, marshal: Marshal) -> bool:
        """OCT27-45: a fortified recovering corps waits behind its works. Down: False."""
        return bool(getattr(marshal, 'fortified', False))

    def _recovery_dest_blocked(self, world, nation: str, dest: str) -> bool:
        """OCT27-45: a locked recovery destination an enemy now holds. Down: False."""
        return bool(self._get_hostile_marshals_in_region(dest, nation, world))

    def _supply_dest_held(self, world, nation: str, adj_name: str) -> bool:
        """OCT27-46: a supply move never walks into a held province. Down: False."""
        return bool(world.get_hostile_marshals_in_region_indexed(adj_name, nation))

    def _screen_retreat_unfortifies(self, marshal: Marshal) -> bool:
        """OCT27-48: a fortified artillery corps unfortifies before its screen retreat. Down: False."""
        return bool(getattr(marshal, 'fortified', False))

    def _artillery_setting_up(self, marshal: Marshal) -> bool:
        """OCT27-48: artillery that marched this turn takes no walk-in. Down: False."""
        return bool(getattr(marshal, 'artillery', False) and getattr(marshal, 'moved_this_turn', False))

    def _stance_allowed(self, marshal: Marshal, target: str) -> tuple:
        """OCT27-49: `Marshal.can_use_stance` before a stance order. Down: (True, "")."""
        return marshal.can_use_stance(str(target or ""))

    def _survival_defend_refused(self, marshal: Marshal) -> bool:
        """OCT27-50: the one defend predicate. Down: False."""
        from backend.commands.tactical_executor import defend_refusal
        return bool(defend_refusal(marshal)[0])

    def _stagnation_fallback_dests(self, world, origin: str, target_region: str,
                                   dests: list) -> list:
        """OCT27-51: the stagnation breaker marches a corps TOWARD its
        nearest enemy; when no neighbour is nearer (the corps already stands
        beside him and the odds keep it from attacking), its reposition keeps
        the target no farther - a lateral step along the front - or there is
        none and the breaker falls through to its lowered-threshold attack
        and its wait. The random walk it replaced sent Deroy out of Munich,
        with 52,000 Austrians next door in Tyrol, into France's Franche-Comte.
        The cautious advance's stagnation fallback (P7) reads it too: its
        first safe neighbour may be a lateral first step, never a step back.
        Down: every safe neighbour (`list(a[4])`), in the caller's order."""
        here = world.get_distance(origin, target_region)
        return [d for d in dests if world.get_distance(d, target_region) <= here]

    def _staging_order(self, regions: list) -> list:
        """OCT27-47: P4.6's two-hop frontier in walk order. Down: the old
        set's iteration order (`list(set(a[0]))`)."""
        return list(regions)

    def _staging_candidates(self, allies: list, dist_of) -> list:
        """OCT27-47: the allies to try, nearest first with ties by name; the
        next tried when the nearest has no legal hop. Down: `[min(a[0], key=a[1])]`."""
        return sorted(allies, key=lambda a: (dist_of(a), a.name))

    # ── The October 27, 2026 sweep's seams (OCT27-39 … 50). Each is a
    # function a series arm can hold down (`--seam MODULE:NAME=EXPR`), so a
    # recorded board is reproducible with the sweep's logic off; the
    # attribution record is `tools/_oct27_series_arms.py`.
    def _crossing_ok(self, world, nation: str, origin: str, dest: str) -> bool:
        """DEF-5 §4.1 at an ATTACK seam (the October 27, 2026 sweep): the
        naval crossing gate alone - no diplomatic read, so a capital's
        recapture keeps its sovereign-right bypass while a strike across
        barred water is never ordered (the executor refused it: "the
        Russian fleet commands the water", and the refusal cooled the
        whole action type for two turns)."""
        if origin is None or not getattr(world, "fleets", None):
            return True
        from backend.game_logic.naval import crossing_allowed
        return bool(crossing_allowed(world, nation, origin, dest))

    def _can_ai_move_to(self, world, nation: str, region_name: str,
                        origin: str = None) -> bool:
        """Check if nation has diplomatic permission to enter a region (DLF-12).

        Wraps diplomacy.can_enter_territory with region lookup.
        Returns True for own/unclaimed territory, WAR, or OPEN_MOVEMENT_STATES.

        DEF-5 naval §4.1 (the AI-3c pattern): when `origin` is given and the
        hop is a covered sea link, the candidate is filtered OUT here so the
        AI never selects a crossing the shared movement gate would refuse —
        no AP burned on a doomed order, no thrash. Every call site passes
        its deciding marshal's location.
        """
        region = world.get_region(region_name)
        if not region:
            return False
        if (origin is not None and getattr(world, "fleets", None)):
            from backend.game_logic.naval import crossing_allowed
            if not crossing_allowed(world, nation, origin, region_name):
                return False
        controller = getattr(region, 'controller', None)
        if not controller or controller == nation:
            return True
        from backend.game_logic.diplomacy import can_enter_territory
        # WO-17: `origin` doubles as the mover's standing location for the
        # evacuation corridor's direction term — an AI corps at home is
        # refused a truce partner's soil exactly as the player is (GR5);
        # the P1.2 road-home walker is stranded by construction and passes.
        return can_enter_territory(world, nation, controller,
                                   mover_location=origin)

    def _find_retreat_destination(self, marshal: Marshal, nation: str, world: WorldState,
                                  desperate: bool = True) -> Optional[str]:
        """
        Find safe retreat destination using same logic as player retreat.

        Priority:
        1. Friendly region without enemies — the retreat's ONE friendly set
           (`retreat_soil_is_friendly`: our own soil, or an ally's or a
           vassal's that feeds a guest army — AAR-D4; DDB-X3, Golden Rule 5)
        2. Nearest such region

        `desperate=False` (row BA, BA-3 — a day of battle's "is a road open
        behind him?"): the last tier, the flight onto the soil of a court he
        is AT WAR with, is no road. A corps with only that left is surrounded
        (Mack at Ulm), and in a day of battle it stands. The phase's own
        callers keep the default.
        """
        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        # Find safe adjacent regions
        safe_regions = []
        for adj_name in marshal_region.adjacent_regions:
            adj_region = world.get_region(adj_name)
            if not adj_region:
                continue

            # DEF-5 naval §4.1: a retreat prefers land routes — a covered
            # strait is skipped here; the executor's Corunna clause still
            # exists for the player path, and an AI corps with only water
            # left falls through to the desperation walk below (which the
            # threaded _can_ai_move_to now also gates — it breaks in place
            # rather than swimming, the honest outcome for a trapped army).
            if getattr(world, "fleets", None):
                from backend.game_logic.naval import crossing_allowed
                if not crossing_allowed(world, nation,
                                        marshal.location, adj_name):
                    continue

            # DDB-X3 (Pre-Deploy S13b part 3): the player's retreat scan's
            # friendly set (AAR-D4 / SR-7c) — own soil read alone here was a
            # Golden Rule 5 drift.
            if ai_retreat_soil_is_friendly(world, nation, adj_region.controller):
                # Check if enemies present
                enemies_there = self._get_hostile_marshals_in_region(adj_name, nation, world)
                if not enemies_there:
                    safe_regions.append(adj_name)

        if safe_regions:
            # Prefer region closest to capital (homeland) via terrain-aware distance
            # Weighted distance makes AI avoid retreating through mountains
            capital = self._get_nation_capital(nation, world)
            if capital and len(safe_regions) > 1:
                safe_regions.sort(key=lambda r: world.get_weighted_distance(r, capital))
            return safe_regions[0]

        # No safe friendly region - try any adjacent region without enemies.
        # W6-1 retreat doctrine (GR5 mirror of get_safe_retreat_destination's
        # tier 5): soil of a nation we are AT WAR with is desperation-only —
        # chosen when the alternative is encirclement, never over a neutral
        # option (the live audit's Bernadotte chain marched hop after hop
        # deeper into at-war territory).
        desperation_at_war = None
        for adj_name in marshal_region.adjacent_regions:
            enemies_there = self._get_hostile_marshals_in_region(adj_name, nation, world)
            if enemies_there:
                continue
            if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                continue  # DLF-12
            adj_region = world.get_region(adj_name)
            controller = getattr(adj_region, "controller", None) if adj_region else None
            if (controller and controller != nation
                    and world.is_at_war(nation, controller)):
                if desperation_at_war is None:
                    desperation_at_war = adj_name
                continue
            return adj_name

        if desperation_at_war and desperate:
            return desperation_at_war

        # Surrounded - no retreat possible
        # TODO-1805: Handle encirclement (surrender/last stand). Not needed for 13-region map.
        return None

    def _get_nation_capital(self, nation: str, world: WorldState) -> Optional[str]:
        """Get the capital/home region for a nation. Delegates to WorldState."""
        return world.get_nation_capital(nation)

    def _get_path_to_target(
        self,
        start: str,
        end: str,
        world: WorldState
    ) -> List[str]:
        """
        Get shortest path from start to end region using BFS.

        Bug #3 Fix: Used to validate that cavalry charges have clear paths.

        Args:
            start: Starting region name
            end: Destination region name
            world: Current world state

        Returns:
            List of region names forming the path (including start and end),
            or empty list if no path exists.
        """
        if start == end:
            return [start]

        from collections import deque
        queue = deque([(start, [start])])
        visited = {start}

        while queue:
            current, path = queue.popleft()
            current_region = world.get_region(current)
            if not current_region:
                continue

            for neighbor in current_region.adjacent_regions:
                if neighbor == end:
                    return path + [neighbor]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))

        return []  # No path found

    def _path_is_blocked(
        self,
        path: List[str],
        nation: str,
        world: WorldState
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if any intermediate region in path has enemy marshals blocking passage.

        Bug #3 Fix: Validates cavalry charge paths before committing to attack.

        Args:
            path: List of region names from start to end
            nation: The nation attempting to traverse the path
            world: Current world state

        Returns:
            Tuple of (is_blocked, blocker_name) where blocker_name is the marshal
            blocking the path, or None if not blocked.
        """
        if len(path) < 3:
            return (False, None)  # Adjacent or same region - no intermediate to block

        # Check intermediate regions (not start, not destination)
        for region_name in path[1:-1]:
            blockers = self._get_hostile_marshals_in_region(region_name, nation, world)
            if blockers:
                ai_debug(f"    [PATH BLOCKED] {blockers[0].name} in {region_name} blocks path")
                return (True, blockers[0].name)

        return (False, None)

    def _evaluate_capture_safety(
        self,
        marshal: Marshal,
        target_region: str,
        nation: str,
        world: WorldState
    ) -> Tuple[bool, str]:
        """
        Evaluate if capturing a region is safe based on personality.

        Considers:
        - Number of enemy marshals that would be adjacent after capture
        - Friendly support nearby
        - Complete encirclement risk
        - Region value (capitals always worth more risk)

        Args:
            marshal: The marshal considering the capture
            target_region: Region to potentially capture
            nation: Marshal's nation
            world: Current world state

        Returns:
            Tuple of (is_safe, reason)
        """
        personality = self._get_effective_personality(marshal, world)
        target = world.get_region(target_region)

        if not target:
            return (False, "Invalid region")

        # Count war enemies that would be adjacent AFTER we move to target
        adjacent_enemies = 0
        adjacent_enemy_strength = 0
        for adj_name in target.adjacent_regions:
            for m in self._get_hostile_marshals_in_region(adj_name, nation, world):
                adjacent_enemies += 1
                adjacent_enemy_strength += m.strength

        # Count friendly support (friendly marshals adjacent to target or in target)
        friendly_support = 0
        friendly_strength = 0
        for adj_name in list(target.adjacent_regions) + [target_region]:
            for m in self._get_friendly_marshals_in_region(adj_name, nation, world, exclude_name=marshal.name):
                friendly_support += 1
                friendly_strength += m.strength

        # Check for complete encirclement (aggressive only avoids this)
        total_adjacent = len(target.adjacent_regions)
        enemies_on_all_sides = adjacent_enemies >= total_adjacent

        if enemies_on_all_sides and personality == "aggressive":
            return (False, "Complete encirclement - even aggressive won't suicide")

        # Check encirclement tolerance by personality
        tolerance = self.ENCIRCLEMENT_TOLERANCE.get(personality, 2)

        # Friendly support reduces effective enemy count
        effective_enemies = max(0, adjacent_enemies - friendly_support)

        # Capital exception for aggressive - always capture enemy capital
        is_enemy_capital = self._is_enemy_capital(target_region, nation, world)
        if is_enemy_capital and personality == "aggressive":
            if not enemies_on_all_sides:  # But still avoid complete encirclement
                return (True, "Enemy capital - aggressive always captures")

        # Bug #4 Fix: Strength-ratio override for cautious marshals
        # If marshal has overwhelming strength (3:1+ vs total adjacent enemies),
        # they can capture even with more enemies than tolerance
        if adjacent_enemy_strength > 0:
            strength_ratio = marshal.strength / adjacent_enemy_strength
            if strength_ratio >= 3.0:
                # Overwhelming advantage - capture is safe regardless of enemy count
                return (True, f"Overwhelming strength ({strength_ratio:.1f}:1 vs {adjacent_enemies} enemies)")
            elif personality == "aggressive" and strength_ratio >= 2.0:
                # Aggressive marshals more willing to take risks with 2:1 advantage
                return (True, f"Aggressive with strong advantage ({strength_ratio:.1f}:1)")

        # Standard tolerance check
        if effective_enemies > tolerance:
            return (False, f"Too risky: {adjacent_enemies} enemies adjacent, {friendly_support} friendly support")

        # Additional check for cautious: evaluate strength ratio even with tolerance met
        # BUT: relax threshold if marshal has been fortified and idle too long
        # F5 "Bohemia is not empty" (row EP, LV-D2 / FA-D13 option (a)): a
        # LITERAL marshal takes the same strength check before walking into
        # a province beside a stronger enemy — Deroy (literal, 22,000)
        # marched into Bohemia with Archduke Charles's 54,000 next door and
        # was destroyed for it two turns later. The cautious arm's stale-
        # fortification relaxation applies to him too (a literal corps sat
        # fortified reads the same clock).
        _takes_strength_check = personality in ("cautious", "literal")
        if _takes_strength_check and adjacent_enemy_strength > 0:
            # Stale fortification relaxation: after N turns fortified, accept more risk
            # Stale fortification: idle too long → accept more risk to break deadlock
            # Floor at 0.9 — cautious marshals never ignore a near-equal threat
            turns_fortified = getattr(marshal, 'turns_fortified', 0)
            # Tuned: base 1.5x, decay 0.15/turn after 3 turns, floor 0.9
            # Turn 4: 1.35, Turn 5: 1.20, Turn 6: 1.05, Turn 7+: 0.9 (floor)
            stale_reduction = max(0, (turns_fortified - 3) * 0.15) if turns_fortified > 3 else 0
            counter_attack_threshold = max(0.9, 1.5 - stale_reduction)

            if adjacent_enemy_strength > marshal.strength * counter_attack_threshold:
                return (False, f"{str(personality).title()}: enemy counter-attack strength too high ({adjacent_enemy_strength} vs {marshal.strength})")
            elif stale_reduction > 0:
                ai_debug(f"    Stale fortification relaxation: threshold reduced to {counter_attack_threshold:.1f}x (fortified {turns_fortified} turns)")

        return (True, f"Safe: {effective_enemies} effective enemies (tolerance: {tolerance})")

    def _is_enemy_capital(self, region_name: str, nation: str, world: WorldState) -> bool:
        """Check if a region is an enemy capital. Delegates to WorldState."""
        region = world.get_region(region_name)
        if not region:
            return False
        if region.controller == nation:
            return False  # Already ours, not enemy capital
        # Check if this is the capital of the controlling nation
        return world.get_nation_capital(region.controller) == region_name

    def _check_fortification_opportunity(
        self,
        marshal: Marshal,
        nation: str,
        world: WorldState
    ) -> Optional[Dict]:
        """
        Check if a fortified marshal should unfortify for a high-value opportunity.

        Priority 3.5: Called BEFORE attack/capture checks.
        Returns "unfortify" action if opportunity warrants abandoning fortification.

        Opportunities checked:
        1. Undefended enemy region nearby (always worth it - no risk)

        NOTE: Does NOT check for attack opportunities to prevent oscillation.
        Attack opportunities are handled by normal attack priority (P4) only.

        Args:
            marshal: The marshal to evaluate
            nation: Marshal's nation
            world: Current world state

        Returns:
            Unfortify action dict, or None if should stay fortified
        """
        self._ensure_marshal_indexes(world)

        # Only applies to fortified marshals
        if not getattr(marshal, 'fortified', False):
            return None

        # Can't unfortify if drilling
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None

        marshal_region = world.get_region(marshal.location)

        if not marshal_region:
            return None

        # ════════════════════════════════════════════════════════════
        # CHECK 0: ENGAGED with enemy in same region (must unfortify!)
        # If enemy is in our region, we MUST fight them.
        # ════════════════════════════════════════════════════════════
        enemies_in_region = world.get_hostile_marshals_in_region_indexed(marshal.location, nation)
        if enemies_in_region:
            ai_debug(f"    P3.5: ENGAGED while fortified! Enemies in region: {[e.name for e in enemies_in_region]}")
            # Check if we have good odds to attack
            weakest_enemy = min(enemies_in_region, key=lambda e: e.strength)
            ratio = marshal.strength / weakest_enemy.strength if weakest_enemy.strength > 0 else 999
            threshold = self._get_mood_adjusted_threshold(marshal, world)

            if ratio >= threshold * 0.8:  # Slightly lower threshold when engaged
                ai_debug(f"    -> Unfortifying to attack engaged enemy (ratio {ratio:.2f} vs threshold {threshold:.2f})")
                # Set 2-turn refortify cooldown to prevent fortify-unfortify oscillation
                world.ai_refortify_cooldown[marshal.name] = 2
                return {
                    "marshal": marshal.name,
                    "action": "unfortify"
                }
            else:
                ai_debug(f"    -> Staying fortified (ratio {ratio:.2f} < threshold {threshold * 0.8:.2f})")

        # ════════════════════════════════════════════════════════════
        # CHECK 1: Undefended enemy region nearby (always capture)
        # ════════════════════════════════════════════════════════════
        safe_capture_candidates = []
        # World-scoped starting map (1805 pre-slice item 7 family) — Europe
        # province names always miss the legacy 19-region dict.
        from backend.models.region import get_starting_controllers
        starting_controllers = (
            getattr(world, "_starting_controllers", None) or get_starting_controllers()
        )

        for adj_name in marshal_region.adjacent_regions:
            adj_region = world.get_region(adj_name)
            if not adj_region:
                continue

            # Skip if already ours or neutral
            if adj_region.controller == nation or adj_region.controller == "Neutral":
                continue

            # July 2026 AI audit: mirror P4.5's filters. On the 20-nation
            # 1805 map most neighbors are AT PEACE — without this check the
            # AI perpetually unfortified to "capture" peaceful regions
            # (phantom intents, wasted AP, permanent fortify/unfortify
            # oscillation on peace-heavy fronts).
            if not world.is_at_war(nation, adj_region.controller):
                continue
            # The crossing gate and WIN-D2's spoils rule, as P4.5's own
            # capture reads them (the October 27, 2026 sweep): Moore at
            # London unfortified for Normandy across the barred Channel,
            # the intent attack was refused and he lost his works and his
            # attacks for two turns - a fortify/unfortify churn every two.
            if not self._capture_intent_allowed(world, nation, marshal, adj_name):
                continue

            # Garrisoned regions are P4.25's job (personality ratio gate) —
            # the intent path has no ratio check, so never target them here
            from backend.commands.movement_executor import (
                MARCH_HALTS_AT_GARRISON, raiding_party_holds_no_ground)
            if (getattr(adj_region, 'garrison_strength', 0) >= MARCH_HALTS_AT_GARRISON
                    or getattr(adj_region, 'garrison_detachment', None)):
                continue
            # VP-R1 (b): a raiding party takes no homeland
            if raiding_party_holds_no_ground(marshal, adj_region, world):
                continue

            # Check if undefended
            defenders = world.get_hostile_marshals_in_region_indexed(adj_name, nation)

            if not defenders:
                # Undefended enemy region! Check safety before unfortifying
                is_safe, reason = self._evaluate_capture_safety(marshal, adj_name, nation, world)

                if is_safe:
                    starting_controller = starting_controllers.get(adj_name)
                    displaced_controller_bonus = 1000 if (
                        starting_controller
                        and starting_controller != adj_region.controller
                    ) else 0
                    safe_capture_candidates.append(
                        (
                            displaced_controller_bonus + getattr(adj_region, 'income_value', 0),
                            adj_name,
                        )
                    )
                else:
                    print(f"  [FORTIFICATION CHECK] {marshal.name}: {adj_name} undefended but unsafe - {reason}")

        if safe_capture_candidates:
            _, capture_target = max(safe_capture_candidates)
            print(f"  [FORTIFICATION OPPORTUNITY] {marshal.name}: Undefended region {capture_target} - unfortifying to capture")
            self._pending_intents[marshal.name] = {
                "intent": "capture",
                "target": capture_target
            }
            ai_debug(f"    [INTENT STORED] {marshal.name} will capture {capture_target} after unfortify")
            world.ai_refortify_cooldown[marshal.name] = 2
            return {
                "marshal": marshal.name,
                "action": "unfortify"
            }

        # ════════════════════════════════════════════════════════════
        # CHECK 2: "Defending nothing" - no enemies adjacent
        # ════════════════════════════════════════════════════════════
        # If no enemy marshals are adjacent, MAYBE unfortify to reposition.
        # BUT: Only unfortify if there's actually somewhere useful to go!
        # Otherwise we get an infinite loop: unfortify → nowhere to go → fortify
        adjacent_enemies = []
        for adj_name in marshal_region.adjacent_regions:
            enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
            adjacent_enemies.extend(enemies_there)

        if not adjacent_enemies:
            # Check if there's actually somewhere useful to move
            # Look for: friendly regions to reinforce, undefended enemy regions, etc.
            has_valid_destination = False
            capture_target = None  # Track the capture target for intent (Bug #1 fix)
            for adj_name in marshal_region.adjacent_regions:
                adj_region = world.get_region(adj_name)
                if not adj_region:
                    continue

                # Check if we can safely move there
                enemies_at_dest = world.get_live_visible_enemies_in_region(adj_name, nation)

                if not enemies_at_dest:
                    # No enemies at destination - might be worth moving there
                    # But check if it's a useful destination (not just wandering)
                    if (adj_region.controller != nation and adj_region.controller != "Neutral"
                            and world.is_at_war(nation, adj_region.controller)):
                        # Could capture this region - across open water and
                        # not an ally's spoils (CHECK 1's gates, the sweep)
                        if not self._capture_intent_allowed(world, nation, marshal, adj_name):
                            continue
                        is_safe, _ = self._evaluate_capture_safety(marshal, adj_name, nation, world)
                        if is_safe:
                            has_valid_destination = True
                            capture_target = adj_name  # Remember the capture target (Bug #1 fix)
                            print(f"  [FORTIFICATION CHECK] {marshal.name}: Found valid capture target {adj_name}")
                            break
                    else:
                        # Could reinforce friendly region
                        # Check if there are allies there who might need help
                        allies_there = world.get_friendly_marshals_in_region_indexed(
                            adj_name,
                            nation,
                            exclude_name=marshal.name,
                        )
                        if allies_there:
                            has_valid_destination = True
                            print(f"  [FORTIFICATION CHECK] {marshal.name}: Found ally to reinforce at {adj_name}")
                            break

            # Fix #3: If no capture/ally target, check if repositioning toward
            # enemies would be useful (prevents dead-end stagnation)
            if not has_valid_destination:
                all_enemies = self._get_enemy_contacts(nation, world, marshal=marshal)
                if all_enemies:
                    nearest_enemy = min(all_enemies, key=lambda e: world.get_distance(marshal.location, e.location))
                    current_dist = world.get_distance(marshal.location, nearest_enemy.location)
                    # Only reposition if enemies are far enough that moving helps
                    if current_dist >= 2:
                        for adj_name in marshal_region.adjacent_regions:
                            enemies_at_dest = world.get_live_visible_enemies_in_region(adj_name, nation)
                            if not enemies_at_dest:
                                adj_dist = world.get_distance(adj_name, nearest_enemy.location)
                                if adj_dist < current_dist:
                                    has_valid_destination = True
                                    print(f"  [FORTIFICATION CHECK] {marshal.name}: Repositioning toward {nearest_enemy.name} via {adj_name} (dist {current_dist}->{adj_dist})")
                                    break

            if has_valid_destination:
                print(f"  [FORTIFICATION OPPORTUNITY] {marshal.name}: No enemies adjacent, valid destination found - unfortifying to reposition")
                # Store capture intent if we found a capture target (Bug #1 fix)
                if capture_target:
                    self._pending_intents[marshal.name] = {
                        "intent": "capture",
                        "target": capture_target
                    }
                    ai_debug(f"    [INTENT STORED] {marshal.name} will capture {capture_target} after unfortify")
                # Set 2-turn refortify cooldown to prevent fortify-unfortify oscillation
                world.ai_refortify_cooldown[marshal.name] = 2
                return {
                    "marshal": marshal.name,
                    "action": "unfortify"
                }
            else:
                print(f"  [FORTIFICATION CHECK] {marshal.name}: No enemies adjacent BUT no valid destination - staying fortified")

        # ════════════════════════════════════════════════════════════
        # CHECK 3: ALLY NEEDS HELP (unfortify to support)
        # If no enemies adjacent AND ally is in combat/threatened, unfortify.
        # IMPORTANT: Only if WE are safe (no adjacent enemies) - don't abandon
        # defensive position to help ally.
        # ════════════════════════════════════════════════════════════
        if not adjacent_enemies:
            allies = [
                m for m in world.get_marshals_by_nation(nation)
                if m.name != marshal.name
            ]

            for ally in allies:
                ally_region = world.get_region(ally.location)
                if not ally_region:
                    continue

                # Check if ally is in combat (war enemy in same region)
                enemies_at_ally = world.get_hostile_marshals_in_region_indexed(ally.location, nation)

                # Check if ally is threatened (war enemy adjacent and ally outnumbered)
                enemies_adjacent_to_ally = [
                    enemy
                    for adj_name in ally_region.adjacent_regions
                    for enemy in world.get_hostile_marshals_in_region_indexed(adj_name, nation)
                ]

                ally_needs_help = False
                help_reason = ""

                if enemies_at_ally:
                    # Ally is in active combat
                    total_enemy_strength = sum(e.strength for e in enemies_at_ally)
                    if ally.strength < total_enemy_strength * 1.5:
                        ally_needs_help = True
                        help_reason = f"in combat at {ally.location}"
                elif enemies_adjacent_to_ally:
                    # Ally is threatened and outnumbered
                    total_threat = sum(e.strength for e in enemies_adjacent_to_ally)
                    if ally.strength < total_threat:
                        ally_needs_help = True
                        help_reason = f"threatened by {len(enemies_adjacent_to_ally)} enemies"

                if ally_needs_help:
                    # Check if we can reach ally (adjacent or path exists)
                    distance = world.get_distance(marshal.location, ally.location)
                    if distance <= 3:  # Within reachable distance
                        print(f"  [FORTIFICATION CHECK] {marshal.name}: Ally {ally.name} needs help ({help_reason}) - unfortifying to support")
                        # Set 2-turn refortify cooldown to prevent fortify-unfortify oscillation
                        world.ai_refortify_cooldown[marshal.name] = 2
                        return {
                            "marshal": marshal.name,
                            "action": "unfortify"
                        }

        # ════════════════════════════════════════════════════════════
        # NOTE: We do NOT check for attack opportunities here!
        # ════════════════════════════════════════════════════════════
        # Reason: Attack opportunities are speculative. Even with overwhelming
        # odds, the AI might not attack due to stance changes, priorities, or
        # other factors. This causes oscillation: unfortify → no attack → fortify.
        #
        # Undefended captures are different - they're always executed immediately
        # with no combat risk. Attack opportunities should be handled by the
        # normal attack priority (P4) instead.
        # ════════════════════════════════════════════════════════════

        # Enemies are adjacent - stay fortified for defense
        return None


    # ═══════════════════════════════════════════════════════════════════
    # AI ADMIN PHASE (Phase 6.2.G)
    # After military actions, AI uses admin AP for economic decisions.
    # Same executor as player (building blocks principle).
    # ═══════════════════════════════════════════════════════════════════

    def execute_admin_phase(self, nation: str, world, game_state: Dict) -> List[Dict]:
        """Execute admin actions (recruit, build, repair) for one enemy nation.

        AI gets 2 admin AP per turn (same as player). Priority order:
        1. Recruit for weakest marshal (below 40% starting strength)
        2. Build fortification at unfortified border region
        3. Repair damaged building in high-income region
        4. Repair war damage in high-income region
        5. Save AP for income bonus

        Returns list of admin action results.
        """
        from backend.utils.debug import debug_print
        debug_print(f"\n[AI ADMIN] {nation} admin phase begins")
        debug_print(f"  Treasury: {world.nation_gold.get(nation, 0)}")

        admin_ap = 2  # AI gets 2 admin AP per turn
        results = []
        actions_taken = 0
        skip_actions = set()  # Track failed action types to avoid infinite retry

        while admin_ap > 0:
            action = self._pick_admin_action(nation, world, admin_ap, skip_actions)
            if action is None:
                break  # Save remaining AP for income bonus

            # Build command dict in same format as player commands
            # Include _acting_nation for executor to check control correctly
            command = {
                "command": {
                    "marshal": action.get("marshal"),
                    "action": action["action"],
                    "target": action.get("target"),
                    "building_type": action.get("building_type"),
                    "_acting_nation": nation,
                    "type": "specific"
                }
            }
            # VP-D6: the vassal shore-up arms carry structured fields the
            # shared executor reads (the VS-3 grant's region pick, the
            # autonomy arm's explicit level) — never re-derived from text.
            # NV-5 adds `confirmed`: the expedition's quote-then-confirm
            # channel is a PLAYER affordance (the odds are shown before the
            # corps sails). The council has already read the same odds
            # through the same function, so it commits in one step rather
            # than opening a clarification dialogue no one is there to
            # answer.
            # IQ-1 SW-1: `batches` joins the whitelist. The rung passes 1
            # today, which is also the executor's default, so omitting it
            # would be harmless AND silent — and a silently dropped
            # structured field is the exact class of defect this project
            # keeps finding (IGR-E's dead AI plunder branch).
            # AU-20 (AUTHORITY_CURRENCY_SPEC.md §6.8): `currency` joins it —
            # the courts' Decree at their floors (AU-3a) rides the rung's
            # order as `currency: "authority"`; dropped here, the executor
            # decreed in GOLD under the rung's own reserve bar (latent until
            # the courts' flip opened the authority road).
            for extra_key in ("region", "new_level", "confirmed", "batches", "currency"):
                if extra_key == "currency" and not orders_carry_their_purse():
                    continue
                if extra_key in action:
                    command["command"][extra_key] = action[extra_key]

            debug_print(f"  [AI ADMIN] Attempting: {action['action']} "
                        f"(marshal={action.get('marshal')}, target={action.get('target')})")

            result = self.executor.execute(command, game_state)
            result["ai_action"] = action

            if result.get("success"):
                # HC-4b "The Admiralty's bill" (gate §5b): the two naval
                # verbs bill at the `_action_costs` TABLE price (2 / 1)
                # against the admin budget — a descent consumes the whole
                # admin phase, mirroring the player's half-military-turn.
                # Scoped to these two verbs ONLY (re-pricing the whole
                # admin chain would reopen the admin-economy design);
                # every other action keeps the flat 1.
                if (action["action"] in ("naval_expedition",
                                                 "naval_diversion")):
                    admin_ap -= int(world._action_costs.get(
                        action["action"], 1))
                else:
                    admin_ap -= 1
                actions_taken += 1
                result["nation"] = nation
                result["action_number"] = actions_taken
                results.append(result)
                debug_print(f"  [AI ADMIN] Success: {result.get('message', '')[:80]}")
            else:
                debug_print(f"  [AI ADMIN] Failed: {result.get('message', '')[:80]}")
                skip_actions.add(action["action"])  # Skip this action type on retry

        # Track unused AP for income bonus
        unused_ap = admin_ap
        if unused_ap > 0:
            bonus = unused_ap * 25  # V2-96: Aligned with player rate (was 75)
            world.nation_gold[nation] = world.nation_gold.get(nation, 0) + bonus
            debug_print(f"  [AI ADMIN] {nation} saved {unused_ap} admin AP -> +{bonus} gold bonus")

        debug_print(f"[AI ADMIN] {nation} admin phase complete: {actions_taken} actions, "
                    f"{unused_ap} AP saved, treasury: {world.nation_gold.get(nation, 0)}")

        return results

    def execute_commission_only(self, nation: str, world, game_state: Dict) -> List[Dict]:
        """EA-7's recovery path (the economy gate, October 5, 2026 —
        `docs/BUG_FIXES.md` EA-7; `docs/SCORE_FINISH_SPEC.md` §6.8). A court
        left with NO marshal is skipped by the enemy turn whole — no military
        phase and no admin phase — so the Marshalate's own recovery road (the
        P1.75 commission rung) never ran for it: a court whose last general
        fell could never field another, the one-way door the Marshalate
        exists to close for both sides (GR5). This runs that ONE rung — the
        same `find_ai_commission`, the same verb, the same executor — and
        nothing else of the admin chain: the marshal-less courts measured
        idle (Portugal, Saxony, …) have no bench, so they stay as inert as
        before. Returns the executor's results ([] when nothing is bought)."""
        if not A_COURT_WITHOUT_A_GENERAL_MAY_COMMISSION:
            return []
        from backend.game_logic.recruitment import find_ai_commission
        treasury = int(world.nation_gold.get(nation, 0) or 0)
        action = find_ai_commission(world, nation, treasury)
        if not action:
            return []
        command = {"command": {"marshal": None, "action": action["action"],
                               "target": action.get("target"),
                               "_acting_nation": nation, "type": "specific"}}
        result = self.executor.execute(command, game_state)
        result["ai_action"] = action
        if not result.get("success"):
            return []
        result["nation"] = nation
        result["action_number"] = 1
        return [result]

    def _find_substitute_purchase(self, nation: str, world, treasury: int):
        """IQ-1 SW-1's AI rung — the P1.25 substitute buy.

        Returns a `purchase_levy` command or None. Every gate below is a
        reason NOT to pay four times the drafted price:

        * the substitute market is open (the executor's market, so both
          sides buy at the one price);
        * the nation must be AT WAR — nobody buys replacements in peacetime;
        * a marshal must be genuinely weak (the same weakest-marshal helper
          the urgent draft uses, so the two rungs agree about who needs men);
        * the infantry class must be too thin to cover a batch, or the draft
          would be the cheaper answer and P1 would already have taken it;
        * he must stand at a capital or depot, which is where the executor
          receives substitutes;
        * and the treasury must hold 3x the price.

        Prices through the executor's own helpers, never an inline copy —
        W6-11's rule, for W6-11's reason: a local estimate goes optimistic
        the moment the real price moves and the AI attempts-and-fails.
        """
        from backend.commands.economy_executor import (
            levy_substitute_price,
            levy_purchase_ceiling, region_has_friendly_supply,
        )
        from backend.models.world_state import INFANTRY_RECRUIT_AMOUNT

        if not world.get_nations_at_war_with(nation):
            return None

        pool = int((world.manpower_pools.get(nation) or {}).get("infantry", 0))
        if pool >= INFANTRY_RECRUIT_AMOUNT:
            return None

        ceiling = levy_purchase_ceiling(world, nation)
        if ceiling:
            standing = int(world.calculate_turn_upkeep(nation)["total_strength"])
            if ceiling - standing < INFANTRY_RECRUIT_AMOUNT:
                return None

        weakest = self._find_weakest_marshal_for_admin(nation, world,
                                                       ignore_pool=True)
        if weakest is None:
            return None
        if getattr(weakest, "cavalry", False) or getattr(weakest, "artillery", False):
            return None

        region = world.get_region(weakest.location)
        # IQ1-3A (GR5): the decision layer reads the SAME predicate as the
        # executor, or the AI is refused on soil the player is granted.
        from backend.commands.economy_executor import region_feeds_nation
        if region is None or not region_feeds_nation(world, nation, region):
            return None
        if not region_has_friendly_supply(region):
            return None

        price = self.executor._calculate_recruit_cost(
            region, world, base_cost=levy_substitute_price(world, nation),
            nation=nation, marshal=weakest, draft=False)
        if price <= 0 or treasury < price * 3:
            return None
        if not keeps_a_turn(world, nation, treasury, price):   # OC-1 (GRD-21)
            return None
        return {"action": "purchase_levy", "marshal": weakest.name,
                "target": weakest.name, "batches": 1}

    def _pick_admin_action(self, nation: str, world, admin_ap: int, skip_actions: set = None) -> Optional[Dict]:
        """Pick the best admin action for the AI nation.

        Priority:
        1. Urgent recruit (marshal below 50% starting strength)
        2. Build market at highest-income region (treasury > 350)
        3. Build supply depot at capital/major_city (treasury > 300)
        4. Build fortification at border region (treasury > 400)
        5. Repair damaged building in high-income region (treasury > 150)
        6. Repair war damage in high-income region (treasury > 150)
        6.5. Build watchtower at border region (treasury > 250) [Phase 6 Fog]
        7. Low-priority rebuild recruit (marshal 50%-100% strength)
        8. None (save AP for income bonus)

        Two-tier recruitment: urgent (P1) gets troops back fast when critically weak.
        Rebuild (P7) lets enemies eventually reach 100% when nothing better to do.

        skip_actions: set of action types that failed and should be skipped.
        """
        skip_actions = skip_actions or set()
        treasury = world.nation_gold.get(nation, 0)
        _kept: list = []    # OC-1 (GRD-21): one turn of upkeep, read once, lazily

        # Priority 0.5: SAVE THE SLATE (SFR-B14, GR5). A law that would lapse
        # at this turn's end: repeal the one the player's own lever names
        # ("Repeal X instead"), and spend no gold on anything else while the
        # lapse looms (RR4-X9) — the unspent orders earn their gold as ever.
        from backend.game_logic.reforms import ai_holds_the_purse, ai_repeal_before_lapse
        if ai_holds_the_purse(world, nation):
            if "repeal_law" not in skip_actions:
                repeal = ai_repeal_before_lapse(world, nation, admin_ap)
                if repeal:
                    return repeal
            return None

        # Priority 1: Recruit for weakest marshal
        if "recruit" not in skip_actions:
            weakest = self._find_weakest_marshal_for_admin(nation, world)
        else:
            weakest = None
        if weakest:
            # Calculate recruit cost based on marshal type and region
            is_artillery = getattr(weakest, 'artillery', False)
            is_cavalry = getattr(weakest, 'cavalry', False)
            if is_artillery:
                base_cost = ARTILLERY_RECRUIT_GOLD_COST_BASE
            elif is_cavalry:
                base_cost = CAVALRY_RECRUIT_GOLD_COST_BASE
            else:
                base_cost = INFANTRY_RECRUIT_GOLD_COST_BASE

            region = world.get_region(weakest.location)
            # W6-11: price through the SAME executor helper the recruit
            # will actually pay (war x3 + over-limit multipliers included)
            # — an inline copy here goes optimistic the moment the real
            # price moves, making the AI attempt-and-fail. MC-2b: including
            # the marshal's Intendance modifier, for the same reason.
            recruit_cost = (
                self.executor._calculate_recruit_cost(
                    region, world, base_cost=base_cost, nation=nation,
                    marshal=weakest)
                if region else base_cost)

            if keeps_a_turn(world, nation, treasury, recruit_cost, _kept) and region and getattr(region, 'stability', 100) > 50:
                # CO-4: the field-regen cap is applied symmetrically in the
                # shared recruit executor keyed on the recruit region's supply
                # (GR5) — the enemy rung needs no special wiring; a forward
                # corps is capped for both sides alike.
                return {
                    "action": "recruit",
                    "marshal": weakest.name,
                    "target": weakest.location
                }

        # Priority 1.25: BUY SUBSTITUTES (IQ-1 SW-1, GR5). Sited BELOW the
        # urgent draft — a nation with men in the depots calls them, it does
        # not pay four times over for them — and ABOVE the endowment, because
        # putting men in the line outranks rewarding a marshal.
        #
        # Fires when the ordinary draft cannot: at war, a marshal genuinely
        # weak, and an infantry class too thin to cover a batch. Requires
        # 3x the price so a purchase never empties the chest, which is what
        # keeps the rung from firing every turn on a rich nation.
        #
        # Without this the slice's GR5 compliance would be formal rather
        # than real. "The AI can reach it" and "the AI reaches it" are
        # different claims, and this project has shipped the first while
        # believing the second (IGR-E: the AI could never plunder, on any
        # board, ever, because two sites read an attribute Marshal has not).
        if "purchase_levy" not in skip_actions:
            substitutes = self._find_substitute_purchase(nation, world,
                                                          treasury)
            if substitutes:
                return substitutes

        # OC-1 (the save's reach): below the urgent rungs, a court saving for
        # its Staff holds its discretionary gold (`holds_for_the_staff`) —
        # read once, lazily, at the first discretionary rung reached.
        _held: list = []

        def _saving_now() -> bool:
            if not _held:
                _held.append(holds_for_the_staff(world, nation, treasury))
            return _held[0]

        # Priority 1.5: ES-7 estate endowment / rente (Economy Revisit S7 +
        # §0.6.8 second pass, GR5) — below urgent recruit, above generic
        # build. Endow the nation's most-shortfalling marshal with a spare
        # conquered province before his loyalty erodes further; when no
        # province is eligible, pension him instead if the treasury can
        # carry the premium. Fees are deducted in the executor (never here —
        # the leftover-AP gold bonus is applied directly in
        # execute_admin_phase, so a fee modeled as a negative bonus would
        # double-count).
        if not _saving_now() and ("grant_dotation" not in skip_actions
                                or "grant_pension" not in skip_actions):
            grant = self._find_dotation_grant(nation, world, treasury,
                                              skip_actions)
            if grant:
                return grant

        # Priority 1.6: VASSAL SHORE-UP (VP-D6, July 16, 2026 — GR5). A
        # spiralling AI lord steadies its own satellites before they are
        # courted or bribed away (VS-6): invest → cede a province (VS-3's
        # helper) → grant autonomy, in escalating desperation. Same
        # executor, same DP/gold prices as the player (Slice-0 nation-
        # neutral substrate); fees are deducted in the domain functions,
        # never here (the leftover-AP bonus double-count warning above).
        # Latent at the 1805 boot (no enemy lord holds a satellite) — live
        # the moment one acquires a vassal by settlement or conquest.
        if getattr(world, 'vassals', None) and not {
                "invest_vassal", "grant_region_to_vassal",
                "change_autonomy"} <= skip_actions:
            shore_up = self._find_vassal_shore_up(
                nation, world, treasury, skip_actions)
            if shore_up:
                return shore_up

        # Priority 1.75: COMMISSION A MARSHAL (Jealousy v3.2 final phase,
        # GR5). An at-war, under-officered, solvent nation reaches for its
        # authored candidate pool — Austria replaces a lost Mack with
        # Schwarzenberg; Russia calls up Bagration. Same executor, same
        # gold price, same manpower draw as the player.
        if not _saving_now() and "recruit_marshal" not in skip_actions:
            from backend.game_logic.recruitment import find_ai_commission
            commission = find_ai_commission(world, nation, treasury)
            if commission:
                return commission

        # Priority 1.78: ENACT A LAW (SR-5r RF-3, REFORMS_SPEC §7 — GR5).
        # The court's own authored deck, in deck order, at the player's
        # prices, through the same verb and executor; one enactment every
        # three turns; a purse test (the chest's bar, the forecast Net, the
        # authority floor and the diplomatic-point floor) the player meets
        # as the ledger's forecast. It repeals only before a lapse — the
        # Priority 0.5 rung above (`reforms.ai_repeal_before_lapse`, SFR-B14),
        # and `ai_holds_the_purse` keeps a court on the edge from spending
        # (T0-D GR-48: this comment said "the AI never repeals").
        if "enact_law" not in skip_actions:
            from backend.game_logic.reforms import find_ai_enactment
            enactment = find_ai_enactment(world, nation, treasury, admin_ap)
            if enactment:
                return enactment

        # Priority 1.79: DECREE AN EDICT (RE-6, RECURRING_EVENTS_SPEC.md §0 Q2
        # / §16 "RE-6" — GR5). The Edicts at the player's prices, for the
        # courts that keep a laws deck: the first offer whose premise holds
        # this morning and whose purse clears the laws rung's bar; one decree
        # every three turns; the same gate and writer as the letter's Accept
        # (`affairs.edict_refusal` / `grant_edict`) through the `decree_edict`
        # verb — never a typed order, the player's road is the letter.
        if "decree_edict" not in skip_actions:
            from backend.game_logic.affairs import find_ai_edict
            decree = find_ai_edict(world, nation, treasury, admin_ap)
            if decree:
                return decree

        # Priority 1.8: LAY DOWN A SHIP (DEF-5 naval §6, the P1.75 idiom).
        # At war + treasury > 2× cost + a live naval want (blockaded, or its
        # own blockade outmatched) — the SAME priced verb the player types;
        # the gate is naval.check_build_fleet, shown = applied.
        if not _saving_now() and "build_fleet" not in skip_actions and getattr(world, "fleets", None):
            from backend.game_logic.naval import find_ai_build_fleet
            fleet_order = find_ai_build_fleet(world, nation, treasury)
            if fleet_order:
                return fleet_order

        # Priority 1.81: RAISE A YARD (SR-5b / NV-D9, GR5). A court that keeps
        # a navy but has lost every yard it could lay a keel in raises one at
        # its best lawful site — the player's verb, price and gate
        # (`region.can_build` via `naval.naval_yard_sites`). Dormant while a
        # court holds any yard, so the shipped boot never reaches it.
        if not _saving_now() and "build" not in skip_actions and getattr(world, "fleets", None):
            from backend.game_logic.naval import find_ai_naval_yard
            yard_order = find_ai_naval_yard(world, nation, treasury)
            if yard_order:
                return yard_order

        # Priority 1.85: THE EXPEDITION (NV-5, promoting the naval §10 NV-D8
        # arm). How a sea power's army reaches a war it cannot march to —
        # the door NV-4's host rule left open. Britain embarks for a shore
        # that will RECEIVE it (Portugal 1808) rather than storming the
        # Norman coast. Same verb, same odds, same executor as the player.
        # HC-4b: the rung is affordability-gated at the TABLE price — a
        # 2-AP descent is never picked with 1 AP left (the bill must be
        # payable, not overdrawn into a hidden discount).
        if ("naval_expedition" not in skip_actions
                and getattr(world, "fleets", None)
                and (admin_ap >= int(world._action_costs.get(
                         "naval_expedition", 1)))):
            from backend.game_logic.naval import find_ai_expedition
            expedition = find_ai_expedition(world, nation)
            if expedition:
                return expedition

        # Priority 1.9: THE GRAND DIVERSION (NV-5). A court whose invasion
        # army is staged and whose ports are shut has one card to play.
        # Dormant on the shipped board — France is the player — and live the
        # moment anyone else wears that shoe (GR5).
        if ("naval_diversion" not in skip_actions
                and getattr(world, "fleets", None)):
            from backend.game_logic.naval import find_ai_diversion
            diversion = find_ai_diversion(world, nation)
            if diversion:
                return diversion

        # Priority 2: Build market at highest-income region (Phase 6.2 Audit Fix #8)
        if not _saving_now() and "build" not in skip_actions and keeps_a_turn(world, nation, treasury, 350, _kept):
            best_market = self._find_best_market_region(nation, world)
            if best_market:
                return {
                    "action": "build",
                    "target": best_market,
                    "building_type": "market"
                }

        # Priority 3: Build supply depot at capital/major_city (Phase 6.2 Audit Fix #8)
        if not _saving_now() and "build" not in skip_actions and keeps_a_turn(world, nation, treasury, 300, _kept):
            best_depot = self._find_best_depot_region(nation, world)
            if best_depot:
                return {
                    "action": "build",
                    "target": best_depot,
                    "building_type": "supply_depot"
                }

        # Priority 4: Build fortification at border region
        if not _saving_now() and "build" not in skip_actions:
            border_region = self._find_unfortified_border_region(nation, world)
            if border_region and keeps_a_turn(world, nation, treasury, 400, _kept):
                region = world.get_region(border_region)
                if region and getattr(region, 'stability', 100) > 50:
                    return {
                        "action": "build",
                        "target": border_region,
                        "building_type": "fortification"
                    }

        # Priority 4.5: Build stables if cavalry pool low and nation has cavalry marshals
        if not _saving_now() and "build" not in skip_actions and keeps_a_turn(world, nation, treasury, 300, _kept):
            if self._should_build_stables(nation, world):
                stables_region = self._find_best_stables_region(nation, world)
                if stables_region:
                    return {"action": "build", "target": stables_region, "building_type": "stables"}

        # Priority 5: Repair damaged building
        if not _saving_now() and "repair" not in skip_actions:
            damaged_building = self._find_damaged_building_region(nation, world)
            if damaged_building and keeps_a_turn(world, nation, treasury, 150, _kept):
                return {
                    "action": "repair",
                    "target": damaged_building["region"],
                    "building_type": damaged_building["building_type"]
                }

        # Priority 6: Repair war damage in high-income region
        if not _saving_now() and "repair" not in skip_actions:
            damaged_region = self._find_war_damaged_region(nation, world)
            if damaged_region and keeps_a_turn(world, nation, treasury, 150, _kept):
                return {
                    "action": "repair",
                    "target": damaged_region
            }

        # Priority 6.5: Build watchtower at border region (Phase 6 Fog - Session 35)
        # Below repair priorities — fix infrastructure before building new watchtowers
        if (not _saving_now() and "build" not in skip_actions
                and keeps_a_turn(world, nation, treasury, 250, _kept)
                and not THE_AI_BUILDS_NO_WATCHTOWERS):
            watchtower_region = self._find_best_watchtower_region(nation, world)
            if watchtower_region:
                return {
                    "action": "build",
                    "target": watchtower_region,
                    "building_type": "watchtower"
                }

        # Priority 7: Low-priority rebuild recruit (50%-100% strength)
        # Enemies can eventually rebuild to full strength if left alone.
        # This fires after all building/repair priorities, so AI invests
        # in infrastructure first, then tops off troops when idle.
        if not _saving_now() and "recruit" not in skip_actions:
            rebuild_target = self._find_weakest_marshal_for_admin(
                nation, world, threshold=self.AI_RECRUITMENT_REBUILD_CAP
            )
        else:
            rebuild_target = None
        if rebuild_target:
            # Fix 10: 3-way cost check matching P1 pattern (artillery/cavalry/infantry)
            is_artillery = getattr(rebuild_target, 'artillery', False)
            is_cavalry = getattr(rebuild_target, 'cavalry', False)
            if is_artillery:
                base_cost = ARTILLERY_RECRUIT_GOLD_COST_BASE
            elif is_cavalry:
                base_cost = CAVALRY_RECRUIT_GOLD_COST_BASE
            else:
                base_cost = INFANTRY_RECRUIT_GOLD_COST_BASE

            region = world.get_region(rebuild_target.location)
            # W6-11: same-helper pricing (see the P1 urgent-recruit note);
            # MC-2b: marshal included so the Intendance price matches too.
            recruit_cost = (
                self.executor._calculate_recruit_cost(
                    region, world, base_cost=base_cost, nation=nation,
                    marshal=rebuild_target)
                if region else base_cost)
            if keeps_a_turn(world, nation, treasury, recruit_cost, _kept) and region and getattr(region, 'stability', 100) > 50:
                # CO-4: the field-regen cap is applied symmetrically in the
                # shared recruit executor (see the P1 urgent-recruit rung).
                return {
                    "action": "recruit",
                    "marshal": rebuild_target.name,
                    "target": rebuild_target.location
                }

        # Priority 7.5 (EA-11): the court arms with its purse.
        if not _saving_now() and THE_COURT_ARMS_WITH_ITS_PURSE and "recruit" not in skip_actions:
            arming = self._court_arms_with_its_purse(nation, world)
            if arming is not None:
                return arming

        # Priority 8: Save AP for income bonus
        return None

    def _court_arms_with_its_purse(self, nation: str, world) -> Optional[Dict]:
        """EA-11 (the economy audit, October 5, 2026): recruit past the boot
        establishment when nothing else on the admin chain is worth buying.

        At war (or preparing a war: intent price at `coerce` or above) the
        ceiling is the severe band of the force limit (the substitute
        market's own ceiling, `severe_band_threshold`); at peace it is the
        lesser of the force limit and 1.25× the boot establishment, and only
        at a supply base. A levy away from a base delivers the field cap
        (`AI_CORPS_REGEN_CAP`, the shared executor's rule). The purse test is
        the laws rung's: the chest keeps `COURT_ARMS_RESERVE` plus
        `COURT_ARMS_UPKEEP_TURNS` turns of the bill after the levy, and the
        ledger's forecast Net carries the added upkeep. Base first, then the
        weakest corps. Through the shared executor (GR5) — the player has
        always been free to raise past 1805."""
        from backend.models.world_state import severe_band_threshold
        from backend.commands.economy_executor import (
            AI_CORPS_REGEN_CAP, region_has_friendly_supply)
        from backend.game_logic.contingent import levy_passes_over
        at_war = bool(world.get_nations_at_war_with(nation))
        if not at_war:
            try:
                from backend.game_logic.intent import get_nation_intent, rung_index
                at_war = (rung_index(get_nation_intent(nation, world).price)
                          >= rung_index("coerce"))
            except Exception as exc:
                report(exc, "enemy_ai.EnemyAI._court_arms_with_its_purse: import backend.game_logic.intent")
                at_war = False
        force_limit = world.get_force_limit(nation)
        if not force_limit:
            return None
        if at_war:
            ceiling = severe_band_threshold(force_limit)
        else:
            boot = sum(int(getattr(m, "starting_strength", 0) or 0)
                       for m in world.get_marshals_by_nation(nation)
                       if m.nation == nation and m.strength > 0)
            ceiling = min(force_limit, int(boot * COURT_ARMS_PEACE_FACTOR))
        upkeep = world.calculate_turn_upkeep(nation)
        standing = int(upkeep["total_strength"])
        treasury = int(world.nation_gold.get(nation, 0))
        pool = world.manpower_pools.get(nation, {}) or {}
        candidates = []
        for m in world.get_marshals_by_nation(nation):
            if m.nation != nation or m.strength <= 0 or getattr(m, "captured_by", ""):
                continue
            if levy_passes_over(world, m) or getattr(m, "square_formation", False):
                continue
            if gun_park_is_full(m):
                # FUN-B5 PARK: "the weakest corps first" gave every levy to
                # the 3,000-man gun corps (corps of 150 to 290 guns in the
                # trials' campaigns) — a full gun park is passed over.
                continue
            region = world.get_region(m.location)
            if (region is None or region.controller != nation
                    or getattr(region, "stability", 100) <= 50):
                continue
            if getattr(m, "artillery", False):
                arm, amount, base = ("artillery", ARTILLERY_RECRUIT_AMOUNT,
                                     ARTILLERY_RECRUIT_GOLD_COST_BASE)
            elif getattr(m, "cavalry", False):
                arm, amount, base = ("cavalry", CAVALRY_RECRUIT_AMOUNT,
                                     CAVALRY_RECRUIT_GOLD_COST_BASE)
            else:
                arm, amount, base = ("infantry", INFANTRY_RECRUIT_AMOUNT,
                                     INFANTRY_RECRUIT_GOLD_COST_BASE)
            at_base = region_has_friendly_supply(region)
            if not at_war and not at_base:
                continue
            delivered = amount if at_base else min(amount, AI_CORPS_REGEN_CAP)
            if int(pool.get(arm, 0)) < delivered:
                continue
            if standing + delivered > ceiling:
                continue
            price = self.executor._calculate_recruit_cost(
                region, world, base_cost=base, nation=nation, marshal=m)
            # The bill after the levy, priced by the bill's own arithmetic
            # (the over-limit and Grande Armée bands included).
            m.strength += delivered
            try:
                upkeep_after = int(world.calculate_turn_upkeep(nation)["total"])
            finally:
                m.strength -= delivered
            if treasury < price + COURT_ARMS_RESERVE + COURT_ARMS_UPKEEP_TURNS * upkeep_after:
                continue
            added = upkeep_after - int(upkeep["total"])
            candidates.append((0 if at_base else 1, m.strength, m.name, m, added))
        if not candidates:
            return None
        candidates.sort(key=lambda c: (c[0], c[1], c[2]))
        from backend.game_logic.ledger import _build_economy
        from backend.game_logic.reforms import ai_reads_net_before_charges
        econ = _build_economy(world, nation, rows=False)   # T0-D (GR-33): the purse read
        net = int(econ.get("net", 0) or 0)
        if ai_reads_net_before_charges():
            # S14j: the Charges fall with the chest, so a rich court's
            # added upkeep is carried by its Net before them (the laws
            # rung's read, `reforms.ai_reads_net_before_charges`).
            net += int(econ.get("state_charges", 0) or 0)
        for _base, _strength, _name, m, added in candidates:
            if net - added >= 0:
                return {"action": "recruit", "marshal": m.name, "target": m.location}
        return None

    def _find_vassal_shore_up(self, nation: str, world, treasury: int,
                              skip_actions: Optional[set] = None) -> Optional[Dict]:
        """VP-D6 (July 16, 2026): keep the AI lord's satellite web from
        unravelling. Triggers when its weakest satellite slips under 40
        loyalty OR its own imperial grip spirals (<30 — reachable for an
        enemy lord mainly via capital loss). Arms in escalating
        desperation, all through the shared executor at player prices:

        1. INVEST (loyalty < 40): the cheap steady lever — 1 nation-DP +
           200g for +10 (grip-blunted like the player's).
        2. CEDE A PROVINCE (loyalty < 30): the VS-3 land grant via the same
           lord-neutral helper — the one lever the spiral never blunts.
        3. GRANT AUTONOMY (loyalty < 25): last resort — a permanent tribute
           cut to flip the drift positive.

        "Subsidize" is deliberately NOT an arm — it is not an action (the
        recovery hint stopped naming it for the same reason, playtest F1).
        Fees are charged in the domain functions (double-count warning).
        """
        skip_actions = skip_actions or set()
        vassals = getattr(world, 'vassals', {}) or {}
        own = [(v, s) for v, s in vassals.items()
               if s.get("lord") == nation]
        if not own:
            return None

        from backend.models.authority import (
            AUTHORITY_ACCELERATE_BELOW,
            get_imperial_grip,
        )
        vassal_name, state = min(own, key=lambda kv: kv[1].get("loyalty", 100))
        loyalty = int(state.get("loyalty", 100))
        grip = get_imperial_grip(world, nation)
        if loyalty >= 40 and grip >= AUTHORITY_ACCELERATE_BELOW:
            return None

        from backend.game_logic.vassal import (
            AUTONOMY_AUTONOMOUS,
            INVEST_GOLD_COST,
            list_grantable_regions,
        )
        nation_dp = getattr(world, 'nation_dp', {}).get(nation, 0)
        if nation_dp < 1:
            return None

        invest_cd = getattr(world, 'vassal_investment_cooldowns', {}).get(
            vassal_name, 0)
        if ("invest_vassal" not in skip_actions and invest_cd <= 0
                and keeps_a_turn(world, nation, treasury, INVEST_GOLD_COST)):
            return {"action": "invest_vassal", "target": vassal_name}

        if ("grant_region_to_vassal" not in skip_actions and loyalty < 30
                and int(state.get("grant_cooldown", 0) or 0) <= 0):
            eligible = list_grantable_regions(world, vassal_name, actor=nation)
            if eligible:
                return {
                    "action": "grant_region_to_vassal",
                    "target": vassal_name,
                    "region": eligible[0]["region"],
                }

        if ("change_autonomy" not in skip_actions and loyalty < 25
                and int(state.get("autonomy", 1)) < AUTONOMY_AUTONOMOUS):
            return {
                "action": "change_autonomy",
                "target": vassal_name,
                "new_level": int(state.get("autonomy", 1)) + 1,
            }
        return None

    def _find_dotation_grant(self, nation: str, world, treasury: int,
                             skip_actions: Optional[set] = None) -> Optional[Dict]:
        """ES-7 (S7) + §0.6.8: reward the nation's most-shortfalling marshal (GR5).

        Land first — an eligible conquered province at the richest slot
        (better rate, and it appreciates under the Steward). When NO
        province is eligible (post-peace, defensive war), fall back to the
        rente IF the treasury can carry the premium bill
        (RENTE_AI_TREASURY_MULT × per-turn cost, floor
        RENTE_AI_TREASURY_FLOOR) — the same portfolio the player faces.
        Both arms run through the shared executor.
        """
        from backend.game_logic.dotation import (
            AI_GRANT_SHORTFALL_THRESHOLD, RENTE_AI_TREASURY_FLOOR,
            RENTE_AI_TREASURY_MULT, compute_investiture_fee,
            compute_rente_face, get_rente_cost, get_shortfall,
            rente_would_change,
            is_dotation_world, list_paying_estates,
        )
        if not is_dotation_world(world):
            return None
        skip_actions = skip_actions or set()

        neediest = None
        worst_shortfall = 0
        for marshal in world.marshals.values():
            if marshal.nation != nation or marshal.strength <= 0:
                continue
            # W6-7: a captured marshal's expectations are frozen — never
            # spend on a household that cannot receive (the pension
            # executor refuses captured marshals outright).
            if getattr(marshal, "captured_by", ""):
                continue
            shortfall = get_shortfall(marshal, world)
            if shortfall >= AI_GRANT_SHORTFALL_THRESHOLD and shortfall > worst_shortfall:
                neediest = marshal
                worst_shortfall = shortfall
        if neediest is None:
            return None

        # Arm 1 — land (better rate; appreciates).
        if ("grant_dotation" not in skip_actions
                and keeps_a_turn(world, nation, treasury, compute_investiture_fee(neediest))):
            # CA8-20: filter, do not re-sort. The list is ALREADY sorted
            # descending on effective income; on fresh conquest every
            # candidate is 0, so no ordering of [0,0,0,0] picks a payer.
            # Measured on the ambient 40-turn board: 6 of 9 AI grants alienated
            # a province for 0g of the marshal's gap, and because arm 1 returns
            # unconditionally on a NON-EMPTY list, the rente below was
            # unreachable while any worthless province remained — Austria ended
            # 1,761g/turn in household bills with one marshal endowed to
            # 1,137g against a 300 expectation cap. Filtered here rather than
            # in `list_eligible_estates`: that list is three player surfaces
            # too, and the player may legitimately endow a fresh conquest and
            # wait for it to appreciate.
            eligible = list_paying_estates(world, nation)
            if eligible:
                return {
                    "action": "grant_dotation",
                    "marshal": neediest.name,
                    "target": eligible[0],   # richest first — closes the gap fastest
                }

        # Arm 2 — the rente (§0.6.8): premium-priced, so only when the
        # treasury can carry the recurring bill.
        if "grant_pension" not in skip_actions:
            face = compute_rente_face(neediest, world)
            cost = get_rente_cost(face)
            # GR1 (Aug 23, 2026): `face > 0` is not "he needs one" — the face
            # ignores the rente he already holds, so this rung issued
            # `grant_pension` for a fully-paid marshal and the shared executor
            # refused it, burning the AI's admin slot. One predicate now.
            if (rente_would_change(neediest, world)
                    and face > 0
                    and treasury >= max(RENTE_AI_TREASURY_FLOOR,
                                        RENTE_AI_TREASURY_MULT * cost)
                    and keeps_a_turn(world, nation, treasury, cost)):
                return {
                    "action": "grant_pension",
                    "marshal": neediest.name,
                }
        return None

    # AI Recruitment Thresholds (Phase 6.2 Audit)
    #
    # Two-tier system: urgency controls priority, not whether recruitment happens.
    # Below URGENT → Priority 1 (recruit before buildings)
    # Between URGENT and 1.0 → Priority 7 (rebuild when nothing better to do)
    # At or above 1.0 → Don't recruit
    #
    # This means enemies CAN rebuild to 100% if left alone, but prioritize
    # urgent recruitment when critically weak. Victories still matter for
    # several turns while the AI slowly rebuilds through low-priority actions.
    AI_RECRUITMENT_THRESHOLD = 0.50       # Below this: urgent (Priority 1)
    AI_RECRUITMENT_REBUILD_CAP = 1.0      # Above this: stop recruiting

    def _find_weakest_marshal_for_admin(self, nation: str, world, threshold: float = None,
                                        ignore_pool: bool = False) -> Optional['Marshal']:
        """Find the weakest marshal below recruitment threshold for recruitment.

        Skips marshals whose manpower pool can't support a recruit.

        Args:
            threshold: Override threshold. Defaults to AI_RECRUITMENT_THRESHOLD (urgent).
                       Pass AI_RECRUITMENT_REBUILD_CAP (1.0) for low-priority rebuild.
            ignore_pool: IQ-1 SW-1. The substitute market exists precisely
                       BECAUSE the class is empty, so the pool gate below —
                       correct for a draft — makes this helper answer None on
                       the only board the substitute rung is for. One source,
                       the differing input value, rather than a second scan
                       that would drift. Found by a mutation sweep: the rung's
                       first pin was INERT because it asserted None on a board
                       where the answer was None for the WRONG reason.
        """
        if threshold is None:
            threshold = self.AI_RECRUITMENT_THRESHOLD
        weakest = None
        lowest_ratio = threshold

        from backend.game_logic.contingent import levy_passes_over
        for marshal in world.get_marshals_by_nation(nation):
            if marshal.nation != nation or marshal.strength <= 0:
                continue
            if levy_passes_over(world, marshal):
                # SF5-RV1 (the Step 5 quick check, GR5): an AI lord never
                # fills a serving contingent's ranks either — its satellite
                # raises and pays its men (`contingent.lord_fill_refusal`).
                continue
            if gun_park_is_full(marshal):
                continue                     # FUN-B5 PARK: a full gun park takes no levy
            if getattr(marshal, 'square_formation', False):
                # R1-3: the admin phase runs AFTER the corps squared against
                # the cavalry beside it; recruiting into him broke the square
                # and (through _auto_break_square) forbade re-forming it for
                # two turns. Measured on the shipped board: Mack, twice.
                continue
            starting = getattr(marshal, 'starting_strength', marshal.strength)
            if starting <= 0:
                continue
            ratio = marshal.strength / starting
            if ratio < threshold and ratio < lowest_ratio:
                # Check pool availability
                if getattr(marshal, 'artillery', False):
                    recruit_type = "artillery"
                    needed = ARTILLERY_RECRUIT_AMOUNT
                elif getattr(marshal, 'cavalry', False):
                    recruit_type = "cavalry"
                    needed = CAVALRY_RECRUIT_AMOUNT
                else:
                    recruit_type = "infantry"
                    needed = INFANTRY_RECRUIT_AMOUNT
                pool = world.manpower_pools.get(nation, {})
                if not ignore_pool and pool.get(recruit_type, 0) < needed:
                    continue  # Pool can't support this marshal's recruit type

                # Check if marshal's location is suitable for recruiting
                region = world.get_region(marshal.location)
                if region and region.controller == nation:
                    lowest_ratio = ratio
                    weakest = marshal

        return weakest

    def _find_unfortified_border_region(self, nation: str, world) -> Optional[str]:
        """Find an unfortified border region (adjacent to enemy) suitable for building.

        Only considers regions where buildings can be placed (capital, major_city, city).
        """

        nation_regions = world.get_nation_regions(nation)

        for region_name in nation_regions:
            region = world.get_region(region_name)
            if not region:
                continue

            # Check if building is possible (needs slots and no existing fortification)
            buildable_types = {"capital", "major_city", "city"}
            if getattr(region, 'region_type', 'town') not in buildable_types:
                continue

            # Already has fortification?
            has_fort = any(b.get("type") == "fortification" for b in getattr(region, 'buildings', []))
            if has_fort:
                continue

            # Already building something?
            if getattr(region, 'building_under_construction', None):
                continue

            # Check available slots
            used_slots = len(getattr(region, 'buildings', []))
            if getattr(region, 'building_under_construction', None):
                used_slots += 1
            max_slots = 2 if getattr(region, 'region_type', 'town') == 'capital' else 1
            if used_slots >= max_slots:
                continue

            # Stability must be > 50
            if getattr(region, 'stability', 100) <= 50:
                continue

            # Is it a border region? (adjacent to enemy-controlled region —
            # OCT27-D13(b): an enemy's, not any foreign flag)
            is_border = False
            for adj_name in region.adjacent_regions:
                adj = world.get_region(adj_name)
                if adj and self._is_front(world, nation, adj.controller,
                                          legacy=adj.controller != nation):
                    is_border = True
                    break

            if is_border:
                return region_name

        return None

    def _find_best_market_region(self, nation: str, world) -> Optional[str]:
        """Find the best region for a market (highest base income, no market, has slots).

        Phase 6.2 Audit Fix #8: AI builds markets for income boost.
        """
        best_region = None
        best_income = 0

        for region_name in world.get_nation_regions(nation):
            region = world.get_region(region_name)
            if not region:
                continue

            # Market only allowed in capital, major_city, city
            if getattr(region, 'region_type', 'town') not in {"capital", "major_city", "city"}:
                continue

            # Already has market?
            if region.has_building("market", functional_only=False):
                continue

            # Already building something?
            if getattr(region, 'building_under_construction', None):
                continue

            # Check available slots
            if region.available_building_slots() <= 0:
                continue

            # Stability must be > 50
            if getattr(region, 'stability', 100) <= 50:
                continue

            # Pick highest income region (market gives % bonus, so higher base = more value)
            income = getattr(region, 'income_value', 0)
            if income > best_income:
                best_income = income
                best_region = region_name

        return best_region

    def _find_best_depot_region(self, nation: str, world) -> Optional[str]:
        """Find the best region for a supply depot (capital first, then major_city).

        Phase 6.2 Audit Fix #8: AI builds supply depots for income + capacity.
        Phase 6.2.H: Prefer regions adjacent to enemy territory (forward logistics value).
        """
        # Prioritize capital, then major_city, then city
        priority_order = ["capital", "major_city", "city"]

        for target_type in priority_order:
            # Collect valid candidates for this tier
            candidates = []
            for region_name in world.get_nation_regions(nation):
                region = world.get_region(region_name)
                if not region:
                    continue

                if getattr(region, 'region_type', 'town') != target_type:
                    continue

                # Already has depot?
                if region.has_building("supply_depot", functional_only=False):
                    continue

                # Already building something?
                if getattr(region, 'building_under_construction', None):
                    continue

                # Check available slots
                if region.available_building_slots() <= 0:
                    continue

                # Stability must be > 50
                if getattr(region, 'stability', 100) <= 50:
                    continue

                candidates.append(region_name)

            if not candidates:
                continue

            # Within this tier, prefer regions bordering enemy territory
            for region_name in candidates:
                region = world.get_region(region_name)
                if self._borders_enemy(region, nation, world):
                    return region_name

            # No border candidate — fall back to first valid in this tier
            return candidates[0]

        return None

    def _borders_enemy(self, region, nation: str, world) -> bool:
        """Check if a region has any adjacent enemy-controlled region
        (OCT27-D13(b): at war or the design's target, `_is_front`)."""
        for adj_name in region.adjacent_regions:
            adj = world.get_region(adj_name)
            if adj and self._is_front(world, nation, adj.controller,
                                      legacy=bool(adj.controller and adj.controller != nation)):
                return True
        return False

    def _find_best_watchtower_region(self, nation: str, world) -> Optional[str]:
        """Find the best border region for a watchtower (Phase 6 Fog - Session 35).

        Watchtowers don't use building slots — every region type can have one.
        Prefer border regions (adjacent to enemy territory) for maximum strategic value.
        """
        best_region = None
        best_score = -1

        for region_name in world.get_nation_regions(nation):
            region = world.get_region(region_name)
            if not region:
                continue

            # Already has watchtower (any state)?
            wt = getattr(region, 'watchtower', 'none')
            if wt != "none":
                continue

            # Stability must be > 50
            if getattr(region, 'stability', 100) <= 50:
                continue

            # Score by border adjacency (heavy bonus) + income value
            score = 0
            front_neighbours = 0
            for adj_name in region.adjacent_regions:
                adj = world.get_region(adj_name)
                if adj and self._is_front(world, nation, adj.controller,
                                          legacy=bool(adj.controller and adj.controller != nation)):
                    front_neighbours += 1
                    score += 100  # Border bonus per enemy-adjacent region (OCT27-D13(b))
            score += getattr(region, 'income_value', 0)

            # Only consider border regions (must have at least one enemy
            # neighbor) — S14I-2: COUNTED, never read off the score, which a
            # province's income alone carried past 100 (an interior province
            # took the tower); the seam down keeps the old test.
            on_front = front_neighbours > 0 if front_means_hostile() else score >= 100
            if score > best_score and on_front:
                best_score = score
                best_region = region_name

        return best_region

    def _should_build_stables(self, nation: str, world) -> bool:
        """Check if nation should invest in stables."""
        has_cavalry_marshal = any(
            getattr(m, 'cavalry', False)
            for m in world.get_marshals_by_nation(nation)
        )
        if not has_cavalry_marshal:
            return False
        pool = world.manpower_pools.get(nation, {})
        return pool.get("cavalry", 0) < MAX_CAVALRY_POOL * 0.6

    # ═══════════════════════════════════════════════════════════════════
    # ARTILLERY AI HELPERS (Session 2)
    # ═══════════════════════════════════════════════════════════════════

    def _artillery_has_screen(self, marshal: Marshal, nation: str, world: WorldState) -> bool:
        """Check if artillery has friendly non-cavalry, non-artillery marshal in same or adjacent region."""
        region = world.get_region(marshal.location)
        if not region:
            return False
        self._ensure_marshal_indexes(world)

        same_region = world.get_friendly_marshals_in_region_indexed(
            marshal.location,
            nation,
            exclude_name=marshal.name,
        )
        if any(
            not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False)
            for m in same_region
        ):
            return True

        for adj_name in region.adjacent_regions:
            adjacent_friendlies = world.get_friendly_marshals_in_region_indexed(
                adj_name,
                nation,
                exclude_name=marshal.name,
            )
            if any(
                not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False)
                for m in adjacent_friendlies
            ):
                return True
        return False

    def _guns_stand_alone_beside_the_enemy(self, marshal: Marshal, nation: str, world: WorldState) -> bool:
        """FUN-B5 KEEP: a gun corps with no corps of its own nation's line in
        its province (any corps that is no gun corps - the cover rule's own
        notion, `combat_executor.line_beside_the_guns`) and an enemy corps in
        its province or the next. False with the seam down."""
        from backend.models.world_state import the_courts_keep_their_guns_with_the_line
        if not the_courts_keep_their_guns_with_the_line():
            return False
        region = world.get_region(marshal.location)
        if not region:
            return False
        self._ensure_marshal_indexes(world)
        here = world.get_friendly_marshals_in_region_indexed(
            marshal.location, nation, exclude_name=marshal.name)
        if any(not getattr(m, 'artillery', False) and not getattr(m, 'broken', False) for m in here):
            return False
        return any(world.get_hostile_marshals_in_region_indexed(name, nation)
                   for name in [marshal.location] + list(region.adjacent_regions))

    @staticmethod
    def _engaged_guns_wait_on_their_line(marshal: Marshal, world: WorldState) -> bool:
        """FUN-B5 KEEP: a gun corps that shares its province with an enemy AND
        with a corps of its own nation's line (`combat_executor.
        line_beside_the_guns` - the cover rule's own notion) gives no order of
        its own: the line strikes, stands or goes by its own rung, an attack
        on the guns falls on that line, and the guns fire in its battle. With
        no line beside it the engagement rung is its own, as before (it flees
        bad odds on its own strength). False with the seam down."""
        if not getattr(marshal, 'artillery', False):
            return False
        from backend.models.world_state import the_courts_keep_their_guns_with_the_line
        if not the_courts_keep_their_guns_with_the_line():
            return False
        from backend.commands.combat_executor import line_beside_the_guns
        return bool(line_beside_the_guns(world, marshal))

    def _guns_rally_with_their_army(self, marshal: Marshal, nation: str, world: WorldState,
                                    action: Optional[Dict]) -> Optional[Dict]:
        """FUN-B5 KEEP (December 6, 2026 - the fresh campaigns): a gun corps
        driven back with its army rallies WITH it. The recovery rung sent it
        to a refuge of its own or held it where it stood while its army
        marched on, and it was fallen on alone (Smola at Tyrol, turn 5: the
        Archdukes gone, 1,970 men against Deroy's 11,412).

          * its army stands elsewhere and a road leads there
            (`_guns_march_to_their_army`): it marches to it - recovery allows
            a march - and its own refuge is forgotten;
          * it stands with a corps of its line and the recovery rung would
            march it to a province where none stands: it waits behind that
            line instead.

        `action` (the recovery rung's own answer) is returned untouched for
        every other corps, for guns behind their works, and with the seam
        down."""
        if not getattr(marshal, 'artillery', False):
            return action
        from backend.models.world_state import the_courts_keep_their_guns_with_the_line
        if not the_courts_keep_their_guns_with_the_line():
            return action
        if self._recovery_holds_fortified(marshal):
            return action
        step = self._guns_march_to_their_army(marshal, nation, world)
        if step:
            marshal._recovery_destination = None      # (assigned, never deleted: `Marshal.to_dict` reads it)
            ai_debug(f"  KEEP: {marshal.name}'s guns rally with their army -> {step}")
            return {"marshal": marshal.name, "action": "move", "target": step}
        if (action and action.get("action") == "move"
                and self._guns_keep_to_their_line(marshal, world)
                and not self._armies_of_the_line(marshal, nation, world).get(action.get("target"))):
            marshal._recovery_destination = None
            ai_debug(f"  KEEP: {marshal.name}'s guns rally behind their line (no march to {action.get('target')})")
            return {"marshal": marshal.name, "action": "wait"}
        return action

    @staticmethod
    def _guns_keep_to_their_line(marshal: Marshal, world: WorldState) -> bool:
        """FUN-B5 KEEP: True for a gun corps with a corps of its own nation's
        line in its province - the engagement gate's own test
        (`_engaged_guns_wait_on_their_line`), read where the P7 position
        score would move it from there. False with the seam down."""
        return EnemyAI._engaged_guns_wait_on_their_line(marshal, world)

    def _guns_would_leave_their_line(self, marshal: Marshal, action: Optional[Dict], action_priority: int,
                                     world: WorldState) -> bool:
        """FUN-B5 KEEP (December 6, 2026): a gun corps that stands with a corps
        of its own line gives no MARCH by its court's judgement - the rungs
        below the gunner's own (priority 3 and on): supply, a better post, a
        walk-in, a threatened ally and the stagnation breaker each walked it
        off alone (Prussia's, turn 15 of the trials' campaign: into Hanover by
        itself, its army a province behind). It fires, digs in and waits where
        its line stands; when the line marches it follows
        (`_guns_march_to_their_army`). A march to a province where a corps of
        that line stands is no leaving; a retreat, the road home and the
        gunner's own rungs (priority 0 to 2) are never held. False with the
        seam down."""
        if not action or action.get("action") != "move" or action_priority < 3:
            return False
        if not self._guns_keep_to_their_line(marshal, world):
            return False
        return not self._armies_of_the_line(marshal, marshal.nation, world).get(action.get("target"))

    def _line_would_leave_its_guns(self, marshal: Marshal, action: Optional[Dict], action_priority: int,
                                   world: WorldState) -> bool:
        """FUN-B5 KEEP (December 6, 2026 - the fresh campaigns): is this a
        march that would leave the nation's gun corps ALONE beside the enemy?

        Tyrol, turn 5: Smola's guns fired on Davout from beside the Archduke
        John; John then marched to Carniola, the court's actions were spent,
        and Bavaria's Deroy fell on the guns alone (2,572 men against 11,412)
        - nine such battles in fourteen campaigns. A corps that is the LAST
        of its line beside its nation's gun corps does not march off from
        them while an enemy corps stands in their province or in one beside
        it: it fights, digs in or stands where it is (the tree is asked
        again). Where no enemy is near it marches as it did, and the guns
        follow (`_guns_march_to_their_army`).

        Never a gun corps' own march (`_guns_would_leave_their_line`), never
        an order that is no march, never the rungs that save a corps or walk
        it home (priority under 3). False with the seam down."""
        if not action or action.get("action") != "move" or action_priority < 3:
            return False
        if getattr(marshal, 'artillery', False) or action.get("target") == marshal.location:
            return False
        from backend.models.world_state import the_courts_keep_their_guns_with_the_line
        if not the_courts_keep_their_guns_with_the_line():
            return False
        from backend.commands.combat_executor import line_beside_the_guns
        for gun in world.get_marshals_by_nation(marshal.nation):
            if (not getattr(gun, 'artillery', False) or gun.location != marshal.location
                    or gun.strength <= 0 or getattr(gun, 'captured_by', '')):
                continue
            line = line_beside_the_guns(world, gun)
            if len(line) != 1 or line[0].name != marshal.name:
                continue                   # he is no line of theirs, or another corps stays beside them
            self._ensure_marshal_indexes(world)
            if (self._get_hostile_marshals_in_region(gun.location, gun.nation, world)
                    or self._get_hostile_marshals_in_adjacent_regions(gun, world)):
                return True
        return False

    @staticmethod
    def _armies_of_the_line(marshal: Marshal, nation: str, world: WorldState) -> Dict[str, int]:
        """FUN-B5 KEEP: where the corps of a gun corps' own nation's LINE stand
        (no gun corps, none broken, taken or destroyed - `combat_executor.
        line_beside_the_guns`' own notion) - {province: their men}. Reads the
        court's own marshals alone (golden rule 8: no region is scanned)."""
        armies: Dict[str, int] = {}
        for m in world.get_marshals_by_nation(nation):
            if (m.name == marshal.name or m.strength <= 0 or getattr(m, 'artillery', False)
                    or getattr(m, 'broken', False) or getattr(m, 'captured_by', '')):
                continue
            armies[m.location] = armies.get(m.location, 0) + int(m.strength)
        return armies

    def _guns_stand_with_their_army(self, marshal: Marshal, nation: str, world: WorldState) -> bool:
        """FUN-B5 KEEP: a gun corps stands with its army where the corps of its
        line in its own province are at least half the largest body of them
        within `GUNS_MARCH_REACH` provinces - with an army, not with a
        remnant on the road. False with the seam down, and for any corps that
        is no gun corps."""
        if not getattr(marshal, 'artillery', False):
            return False
        from backend.models.world_state import the_courts_keep_their_guns_with_the_line
        if not the_courts_keep_their_guns_with_the_line():
            return False
        armies = self._armies_of_the_line(marshal, nation, world)
        here = armies.get(marshal.location, 0)
        if here <= 0:
            return False
        in_reach = [men for place, men in armies.items()
                    if world.get_distance(marshal.location, place) <= GUNS_MARCH_REACH]
        return here * 2 >= max(in_reach)

    def _guns_march_to_their_army(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[str]:
        """FUN-B5 KEEP (December 6, 2026) - the guns march with their army:
        the next province on a gun corps' road to an army of its own line, or
        None where it has no march to make.

        It marches when no army of its line stands with it
        (`_guns_stand_with_their_army`) and one stands within
        `GUNS_MARCH_REACH` provinces. Of the bodies of the line in reach it
        keeps those at least half the largest (an army, not a remnant) and
        tries the nearest first, then the largest, then by name - at most
        `GUNS_MARCH_ROADS` roads, so a turn costs a handful of searches for
        the one gun corps a court has. A road is taken only by land (a court
        never ships its gun corps - KEEP's first clause), only through ground
        the corps may enter, and never into a province where the enemy
        stands (the movement law). It does not step where it would stand
        alone beside an enemy corps - unless that step is its army's province
        or the one beside it, where it is covered, or fires in from next
        door, on the next turn. Existing verbs only: the march is a `move`.
        None with the seam down."""
        if not getattr(marshal, 'artillery', False):
            return None
        from backend.models.world_state import the_courts_keep_their_guns_with_the_line
        if not the_courts_keep_their_guns_with_the_line():
            return None
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None                      # a corps at drill does not march (P7's own guard)
        here = marshal.location
        armies = self._armies_of_the_line(marshal, nation, world)
        in_reach = {place: (men, world.get_distance(here, place)) for place, men in armies.items()}
        in_reach = {place: row for place, row in in_reach.items() if row[1] <= GUNS_MARCH_REACH}
        if not in_reach:
            return None
        largest = max(men for men, _far in in_reach.values())
        if here in in_reach and in_reach[here][0] * 2 >= largest:
            return None                      # it stands with its army
        self._ensure_marshal_indexes(world)
        if here in in_reach and self._get_hostile_marshals_in_adjacent_regions(marshal, world):
            return None                      # a corps of its line beside it and the enemy next door: its work is here
        wanted = sorted(((far, -men, place) for place, (men, far) in in_reach.items()
                         if place != here and men * 2 >= largest))
        from backend.game_logic.naval import is_sea_link
        for _far, _men, place in wanted[:GUNS_MARCH_ROADS]:
            path = world.find_path(marshal.location, place, passable_for=nation)   # WO-17: the start is the mover
            if not path or len(path) < 2 or len(path) - 1 > GUNS_MARCH_REACH:
                continue
            if any(is_sea_link(world, a, b) for a, b in zip(path, path[1:])):
                continue
            step = path[1]
            if world.get_live_visible_enemies_in_region(step, nation):
                continue
            if not self._can_ai_move_to(world, nation, step, origin=here):
                continue
            if step != place and armies.get(step, 0) <= 0:
                step_region = world.get_region(step)
                near_its_army = bool(step_region) and place in step_region.adjacent_regions
                if not near_its_army and step_region and any(
                        world.get_hostile_marshals_in_region_indexed(name, nation)
                        for name in [step] + list(step_region.adjacent_regions)):
                    continue                 # alone beside the enemy, its army still a march away
            return step
        return None

    def _enemy_cavalry_within_range(self, marshal: Marshal, nation: str, world: WorldState, max_range: int = 2) -> bool:
        """Check if enemy cavalry is within max_range regions (BFS)."""
        region = world.get_region(marshal.location)
        if not region:
            return False
        self._ensure_marshal_indexes(world)
        checked = {marshal.location}
        frontier = set(region.adjacent_regions)
        for depth in range(1, max_range + 1):
            for rname in frontier:
                enemies_there = world.get_hostile_marshals_in_region_indexed(rname, nation)
                if any(getattr(m, 'cavalry', False) for m in enemies_there):
                    return True
                checked.add(rname)
            if depth < max_range:
                next_frontier = set()
                for rname in frontier:
                    r = world.get_region(rname)
                    if r:
                        next_frontier.update(n for n in r.adjacent_regions if n not in checked)
                frontier = next_frontier
        return False

    def _score_artillery_position(self, region_name: str, marshal: Marshal, nation: str, world: WorldState) -> int:
        """Score a candidate position for AI artillery. Higher = better.

        Artillery prefers rear positions behind infantry screens over
        front-line co-location.  Front-line = any adjacent region is
        enemy-controlled.
        """
        region = world.get_region(region_name)
        if not region:
            return -1000
        self._ensure_marshal_indexes(world)

        score = 0
        adjacent_hostiles = {
            adj_name: world.get_hostile_marshals_in_region_indexed(adj_name, nation)
            for adj_name in region.adjacent_regions
        }

        # Prefer hills terrain (+30)
        terrain = getattr(region, 'terrain', 'plains')
        if terrain == 'hills':
            score += 30
        elif terrain == 'mountains':
            score += 15
        elif terrain == 'urban':
            score += 20

        # Prefer positions adjacent to enemy positions (+15, +25 if fortified)
        is_frontline = False
        front = None if not front_means_hostile() else self._front_nations(world, nation)
        for adj_name in region.adjacent_regions:
            adj_region = world.get_region(adj_name)
            # OCT27-D13(b): the front is an enemy's ground, not any foreign flag
            if adj_region and adj_region.controller and adj_region.controller != nation and (
                    front is None or adj_region.controller in front):
                is_frontline = True
                score += 15
                score += sum(
                    25 for m in adjacent_hostiles[adj_name]
                    if getattr(m, 'defense_bonus', 0) > 0
                )

        # Prefer positions with friendly infantry screen (+20 same, +10 adjacent)
        has_screen = False
        has_local_infantry = False
        same_region_friendlies = world.get_friendly_marshals_in_region_indexed(
            region_name,
            nation,
            exclude_name=marshal.name,
        )
        for m in same_region_friendlies:
            if not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False):
                score += 20
                has_screen = True
                has_local_infantry = True

        for adj_name in region.adjacent_regions:
            adjacent_friendlies = world.get_friendly_marshals_in_region_indexed(
                adj_name,
                nation,
                exclude_name=marshal.name,
            )
            for m in adjacent_friendlies:
                if not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False):
                    score += 10
                    has_screen = True

        # Avoid positions near enemy cavalry without screen (-30)
        if not has_screen:
            for adj_name in region.adjacent_regions:
                score -= 30 * sum(
                    1 for m in adjacent_hostiles[adj_name]
                    if getattr(m, 'cavalry', False)
                )

        # Own territory preferred (+10)
        if region.controller == nation:
            score += 10

        # FUN-B5 KEEP: no foot of its own in the province and an enemy corps
        # in the next one is where a gun corps is fallen on alone — the rear
        # post is "one behind the foot", never "alone beside the enemy".
        if not has_local_infantry and any(adjacent_hostiles.values()):
            # (read through its module at the call, as every seam is: a tool's
            # `--seam` and a test's patch reach it there)
            from backend.models.world_state import the_courts_keep_their_guns_with_the_line
            if the_courts_keep_their_guns_with_the_line():
                score -= GUNS_ALONE_BESIDE_THE_ENEMY

        # ── Frontline avoidance ──────────────────────────────────
        # Artillery should NOT advance onto the front line.  It is
        # safer and tactically superior one region behind, where it
        # can still provide adjacent support fire (+2% per S60) and
        # bombard via the screen.
        # Stagnation override: when idle 3+ turns, reduce penalty
        # (reluctant but willing to advance to break paralysis).
        stagnation = world.ai_stagnation_turns.get(marshal.name, 0)
        if is_frontline:
            if stagnation >= 3:
                # Stagnation override — reduced penalty
                if has_local_infantry:
                    score -= 10  # Reduced from -30
                else:
                    score -= 20  # Reduced from -50
                ai_debug(f"    Artillery stagnation override: reduced frontline penalty (stagnation={stagnation})")
            else:
                if has_local_infantry:
                    # Infantry screens this position — mild penalty
                    score -= 30
                else:
                    # No infantry screen on the enemy border — very exposed
                    score -= 50

        # ── Behind-screen bonus ──────────────────────────────────
        # If friendly infantry holds an adjacent front-line region,
        # this position is safely behind the screen — ideal for
        # artillery bombardment support.
        if not is_frontline:
            for adj_name in region.adjacent_regions:
                adjacent_friendlies = world.get_friendly_marshals_in_region_indexed(
                    adj_name,
                    nation,
                    exclude_name=marshal.name,
                )
                infantry_screen = next(
                    (
                        m for m in adjacent_friendlies
                        if not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False)
                    ),
                    None,
                )
                if infantry_screen is None:
                    continue
                inf_region = world.get_region(infantry_screen.location)
                if inf_region:
                    _front = (None if not front_means_hostile()
                              else self._front_nations(world, nation))   # OCT27-D13(b)
                    inf_on_front = any(
                        world.get_region(a) and world.get_region(a).controller
                        and world.get_region(a).controller != nation
                        and (_front is None or world.get_region(a).controller in _front)
                        for a in inf_region.adjacent_regions
                    )
                    if inf_on_front:
                        score += 15  # Behind an infantry screen on the front
                        break  # Count once

        return score

    def _find_nearest_friendly_infantry(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[str]:
        """Find region of nearest friendly non-cavalry, non-artillery marshal for screen retreat."""
        best_dest = None
        best_dist = 999
        for m in world.get_marshals_by_nation(nation):
            if m.name != marshal.name:
                if not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False):
                    dist = world.get_distance(marshal.location, m.location)
                    if dist < best_dist:
                        best_dist = dist
                        best_dest = m.location
        if not best_dest or best_dest == marshal.location:
            return None
        # Return adjacent region closest to the infantry
        region = world.get_region(marshal.location)
        if not region:
            return None
        best_step = None
        best_step_dist = best_dist
        for adj_name in region.adjacent_regions:
            # Skip war-enemy-occupied regions
            enemies_there = world.get_live_visible_enemies_in_region(adj_name, nation)
            if enemies_there:
                continue
            if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                continue  # DLF-12
            d = world.get_distance(adj_name, best_dest)
            if d < best_step_dist:
                best_step_dist = d
                best_step = adj_name
        return best_step

    def _find_best_stables_region(self, nation: str, world) -> Optional[str]:
        """Find region to build stables. Prefer plains (thematic), then highest-income.

        Golden Rule 8: iterates the cached region index (Slice 8 audit)."""
        candidates = []
        for name in world.get_nation_regions(nation):
            region = world.regions[name]
            if region.region_type not in ("capital", "major_city", "city"):
                continue
            if region.has_building("stables", functional_only=False):
                continue
            if getattr(region, 'building_under_construction', None):
                continue
            if region.available_building_slots() <= 0:
                continue
            score = region.income_value
            if region.terrain == "plains":
                score += 500  # Strong preference for thematic placement
            candidates.append((score, name))
        if not candidates:
            return None
        candidates.sort(reverse=True)
        return candidates[0][1]

    # ════════════════════════════════════════════════════════════════════
    # SESSION 63: AI COORDINATION ENHANCEMENTS
    # ════════════════════════════════════════════════════════════════════

    def _should_maintain_co_location(self, marshal: Marshal, nation: str, world: WorldState) -> bool:
        """P4.76: Should marshal stay co-located with ally near a threat?

        Returns True if marshal should NOT move away from current position
        because they are co-located with an ally near an enemy threat and
        have been settled here (not just arrived).
        """
        # Must not have moved this turn (settled here, not just arrived)
        if getattr(marshal, 'moved_this_turn', False):
            return False
        self._ensure_marshal_indexes(world)

        # Check for co-located same-nation allies
        co_located_allies = [
            m for m in world.get_friendly_marshals_in_region_indexed(
                marshal.location,
                nation,
                exclude_name=marshal.name,
            )
            if not getattr(m, 'broken', False)
        ]
        if not co_located_allies:
            return False

        # Check if current or adjacent region has enemy threat
        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return False

        # War enemy in same region
        enemies_here = world.get_hostile_marshals_in_region_indexed(marshal.location, nation)
        if enemies_here:
            return True

        # War enemy in adjacent region
        for adj_name in marshal_region.adjacent_regions:
            if world.get_hostile_marshals_in_region_indexed(adj_name, nation):
                ai_debug(f"    P4.76: {marshal.name} maintaining co-location — threat at {adj_name}")
                return True

        return False

    def _find_coordinated_attack(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """P4.6: Move to stage coordinated attack when solo can't but combined could.

        Fires when:
        - Adjacent enemy exists
        - Solo ratio < 1.5x (can't comfortably attack alone)
        - Nearby allies (within 2 distance, relationship >= Rival) would push combined > 1.5x
        - Returns MOVE toward allies to co-locate for next turn's attack
        """
        if getattr(marshal, 'fortified', False):
            return None
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None
        self._ensure_marshal_indexes(world)

        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        # For each adjacent enemy-held region with defenders
        for adj_name in marshal_region.adjacent_regions:
            enemies_there = world.get_hostile_marshals_in_region_indexed(adj_name, nation)
            if not enemies_there:
                continue  # Skip undefended — P4.5 handles

            enemy_strength = sum(e.strength for e in enemies_there)
            if enemy_strength == 0:
                continue

            solo_ratio = marshal.strength / enemy_strength
            if solo_ratio >= 1.5:
                continue  # Can handle solo, no coordination needed

            # Find co-located allies with relationship >= Rival for combined estimate
            co_located_allies = [
                m for m in world.get_friendly_marshals_in_region_indexed(
                    marshal.location,
                    nation,
                    exclude_name=marshal.name,
                )
                if not getattr(m, 'broken', False)
                and not getattr(m, 'retreated_this_turn', False)
                and marshal.get_relationship(m.name) >= -1  # >= Rival
            ]

            # Coordination uses a topological 2-hop radius, not weighted path cost.
            # If strategic pathfinding becomes terrain/ZOC-aware later, keep this
            # helper on "can stage together soon" semantics unless the design changes.
            # Find nearby allies (within 2 distance, not co-located) with relationship >= Rival
            # Ordered (the October 27, 2026 sweep): a set here made the
            # staging ally - and so the march - depend on PYTHONHASHSEED.
            # `_staging_order` is the seam (down: the old set's order).
            nearby_regions = []
            frontier = [marshal.location]
            checked_regions = {marshal.location}
            for _ in range(2):
                next_frontier = []
                for region_name in frontier:
                    region = world.get_region(region_name)
                    if not region:
                        continue
                    for candidate in region.adjacent_regions:
                        if candidate in checked_regions:
                            continue
                        checked_regions.add(candidate)
                        nearby_regions.append(candidate)
                        next_frontier.append(candidate)
                frontier = next_frontier
            nearby_regions = self._staging_order(nearby_regions)

            nearby_allies = [
                m
                for region_name in nearby_regions
                for m in world.get_friendly_marshals_in_region_indexed(
                    region_name,
                    nation,
                    exclude_name=marshal.name,
                )
                if not getattr(m, 'broken', False)
                and not getattr(m, 'retreated_this_turn', False)
                and marshal.get_relationship(m.name) >= -1  # >= Rival
            ]

            if not nearby_allies and not co_located_allies:
                continue

            # Check if combined strength would exceed 1.5x
            combined = marshal.strength
            combined += sum(a.strength for a in co_located_allies)
            combined += sum(a.strength for a in nearby_allies)
            combined_ratio = combined / enemy_strength

            if combined_ratio < 1.5:
                continue  # Even combined, not enough

            # Need to bring in nearby allies — move toward the nearest one
            # (ties by name, deterministic); an ally with no legal hop toward
            # him yields to the next (the sweep: the rung gave up when the
            # nearest ally could not be approached).
            if nearby_allies:
                visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())
                best_ally = None
                best_move = None
                for ally in self._staging_candidates(
                        nearby_allies, lambda a: world.get_distance(marshal.location, a.location)):
                    best_score = -999
                    current_dist = world.get_distance(marshal.location, ally.location)
                    for move_adj in marshal_region.adjacent_regions:
                        if move_adj in visited:
                            continue
                        # Don't move into war enemies
                        enemies_blocking = world.get_hostile_marshals_in_region_indexed(move_adj, nation)
                        if enemies_blocking:
                            continue
                        if not self._can_ai_move_to(world, nation, move_adj, origin=marshal.location):
                            continue  # DLF-12
                        dist = world.get_distance(move_adj, ally.location)
                        if dist < current_dist:
                            score = (current_dist - dist) * 100
                            if score > best_score:
                                best_score = score
                                best_move = move_adj
                    if best_move:
                        best_ally = ally
                        break

                if best_move:
                    ai_debug(f"    P4.6: {marshal.name} staging coordinated attack — moving toward {best_ally.name} at {best_ally.location}")
                    return {
                        "marshal": marshal.name,
                        "action": "move",
                        "target": best_move
                    }

        return None

    def _find_defensive_reinforcement_position(self, marshal: Marshal, nation: str, world: WorldState) -> Optional[Dict]:
        """P7.4 (historically P4.78): Move adjacent to threatened ally for reinforcement readiness.

        Fires when:
        - Ally with relationship >= Rival is threatened (enemy adjacent)
        - Marshal is NOT already adjacent to that ally
        - Can reach a position adjacent to the threatened ally
        """
        if getattr(marshal, 'fortified', False):
            return None
        if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
            return None
        self._ensure_marshal_indexes(world)

        marshal_region = world.get_region(marshal.location)
        if not marshal_region:
            return None

        # Find allies with relationship >= Rival
        allies = [
            m for m in world.get_marshals_by_nation(nation)
            if m.name != marshal.name
            and not getattr(m, 'broken', False)
            and marshal.get_relationship(m.name) >= -1  # >= Rival
        ]

        if not allies:
            return None

        # Find threatened allies (enemy in or adjacent to their region)
        threatened_allies = []
        for ally in allies:
            ally_region = world.get_region(ally.location)
            if not ally_region:
                continue

            is_threatened = False
            # War enemies in same region as ally
            if world.get_hostile_marshals_in_region_indexed(ally.location, nation):
                is_threatened = True
            # War enemies adjacent to ally
            if not is_threatened:
                for adj_name in ally_region.adjacent_regions:
                    if world.get_hostile_marshals_in_region_indexed(adj_name, nation):
                        is_threatened = True
                        break
                    if is_threatened:
                        break

            if is_threatened:
                threatened_allies.append(ally)

        if not threatened_allies:
            return None

        # Check if already adjacent to or co-located with any threatened ally
        for ally in threatened_allies:
            if ally.location == marshal.location:
                return None  # Already co-located
            if ally.location in marshal_region.adjacent_regions:
                return None  # Already adjacent

        # Find best move toward a threatened ally
        visited = getattr(self, '_marshal_visited_locations', {}).get(marshal.name, set())
        best_move = None
        best_score = -999

        for ally in threatened_allies:
            ally_region = world.get_region(ally.location)
            if not ally_region:
                continue

            for adj_name in marshal_region.adjacent_regions:
                if adj_name in visited:
                    continue
                adj_region = world.get_region(adj_name)
                if not adj_region:
                    continue

                # Position must be near ally (co-located or adjacent to ally)
                is_near_ally = (adj_name == ally.location or adj_name in ally_region.adjacent_regions)
                if not is_near_ally:
                    continue

                # Don't move into war-enemy-occupied regions
                enemies_there = world.get_hostile_marshals_in_region_indexed(adj_name, nation)
                if enemies_there:
                    continue
                if not self._can_ai_move_to(world, nation, adj_name, origin=marshal.location):
                    continue  # DLF-12

                score = 10  # Base score for being near ally
                # Prefer positions also adjacent to war enemy (enables own attacks)
                for adj2 in adj_region.adjacent_regions:
                    if world.get_hostile_marshals_in_region_indexed(adj2, nation):
                        score += 5
                        break
                    if score > 10:
                        break  # Found enemy adjacency, don't double-count

                if score > best_score:
                    best_score = score
                    best_move = adj_name

        if best_move:
            ai_debug(f"    P7.4: {marshal.name} moving to {best_move} for defensive reinforcement")
            return {
                "marshal": marshal.name,
                "action": "move",
                "target": best_move
            }

        return None

    def _get_ally_adjacency_bonus(self, region_name: str, marshal: Marshal, nation: str, world: WorldState) -> int:
        """P4.77: Score bonus for being adjacent to allied marshals, weighted by relationship.

        Devoted (+2): +10, Professional/Friendly (0/+1): +5, Rival/Hostile: 0.
        Applies to same-nation AND coalition allies (not player nation).
        """
        bonus = 0
        region = world.get_region(region_name)
        if not region:
            return 0
        self._ensure_marshal_indexes(world)

        check_locations = {region_name} | set(region.adjacent_regions)

        from backend.game_logic.coalition import get_coalition_friction, is_coalition_member

        for location_name in check_locations:
            for m in world.get_marshals_in_region_indexed(location_name):
                if m.name == marshal.name or m.strength <= 0:
                    continue

                # Ally check: same nation OR both coalition members (Session 7)
                is_ally = (m.nation == nation)
                if not is_ally and is_coalition_member(m.nation, world) and is_coalition_member(nation, world):
                    is_ally = True
                if not is_ally:
                    continue

                rel = marshal.get_relationship(m.name)
                raw_bonus = 0
                if rel >= 2:  # Devoted
                    raw_bonus = 10
                elif rel >= 0:  # Professional or Friendly
                    raw_bonus = 5
                # Rival (-1) or Hostile (-2): no bonus

                # Apply coalition friction for cross-nation allies (§5c)
                if m.nation != nation:
                    friction = get_coalition_friction(m.nation, nation, world)
                    bonus += int(raw_bonus * friction)
                else:
                    bonus += raw_bonus

        return bonus

    def _get_convergence_bias_score(self, region_name: str, nation: str, world: WorldState) -> int:
        """Coalition convergence bias for P7 movement (COALITION_SPEC §5b).

        Returns score bonus for regions adjacent to the coalition TARGET's
        territory. §4.4b (Stage D review fix [r6]): the target is read from
        the coalition record — an eclipse coalition's members converge on
        the eclipsed power's borders, not France's (legacy records default
        to the player, byte-identical).
        """
        from backend.game_logic.coalition import is_coalition_member, is_coalition_active, get_convergence_bias
        if not is_coalition_active(world) or not is_coalition_member(nation, world):
            return 0

        posture = world.active_coalition.get("strategic_posture", "defensive")
        bias = get_convergence_bias(posture)
        if bias <= 0:
            return 0

        france = (world.active_coalition.get("target_nation")
                  or world.player_nation)
        region = world.get_region(region_name)
        if not region:
            return 0

        # Check if any adjacent region is target-controlled
        for adj_name in region.adjacent_regions:
            adj = world.get_region(adj_name)
            if adj and adj.controller == france:
                return int(bias)

        return 0

    def _get_combined_arms_bonus(self, region_name: str, marshal: Marshal, nation: str, world: WorldState) -> int:
        """Score bonus for positions that complete the infantry/cavalry/artillery triangle.

        If two of three unit types are already co-located at a position and
        this marshal would be the third type, returns +20.
        """
        self._ensure_marshal_indexes(world)
        units_there = world.get_friendly_marshals_in_region_indexed(
            region_name,
            nation,
            exclude_name=marshal.name,
        )
        if not units_there:
            return 0

        has_infantry = any(not getattr(m, 'cavalry', False) and not getattr(m, 'artillery', False) for m in units_there)
        has_cavalry = any(getattr(m, 'cavalry', False) for m in units_there)
        has_artillery = any(getattr(m, 'artillery', False) for m in units_there)

        # What type is this marshal?
        is_cavalry = getattr(marshal, 'cavalry', False)
        is_artillery = getattr(marshal, 'artillery', False)
        is_infantry = not is_cavalry and not is_artillery

        # Check if marshal would add the missing type to complete the triangle
        existing_types = sum([has_infantry, has_cavalry, has_artillery])
        would_add_new = (
            (is_infantry and not has_infantry) or
            (is_cavalry and not has_cavalry) or
            (is_artillery and not has_artillery)
        )

        if would_add_new and existing_types == 2:
            return 20  # Completing the full triangle

        return 0

    def _find_damaged_building_region(self, nation: str, world) -> Optional[Dict]:
        """Find a region with a damaged building, prioritizing high-income regions.

        Also checks for damaged watchtowers (Phase 6 Fog - Session 35).
        """
        best = None
        best_income = -1

        nation_regions = world.get_nation_regions(nation)
        for region_name in nation_regions:
            region = world.get_region(region_name)
            if not region:
                continue
            for building in getattr(region, 'buildings', []):
                if building.get("damaged", False):
                    income = getattr(region, 'income_value', 0)
                    if income > best_income:
                        best_income = income
                        best = {
                            "region": region_name,
                            "building_type": building["type"]
                        }
            # Check damaged watchtower (Phase 6 Fog - Session 35)
            # EA-10: a tower is the player's eyes; the AI repairs none.
            if (getattr(region, 'watchtower', 'none') == "damaged"
                    and not THE_AI_BUILDS_NO_WATCHTOWERS):
                income = getattr(region, 'income_value', 0)
                if income > best_income:
                    best_income = income
                    best = {
                        "region": region_name,
                        "building_type": "watchtower"
                    }

        return best

    def _find_war_damaged_region(self, nation: str, world) -> Optional[str]:
        """Find a war-damaged region with highest income potential."""
        best_region = None
        best_income = -1

        nation_regions = world.get_nation_regions(nation)
        for region_name in nation_regions:
            region = world.get_region(region_name)
            if not region:
                continue
            damage = getattr(region, 'war_damage', 0.0)
            if damage > 0.05:  # Only repair if meaningful damage
                income = getattr(region, 'income_value', 0)
                if income > best_income:
                    best_income = income
                    best_region = region_name

        return best_region


    def _judge_the_attack_first(self, action: Dict, world) -> Optional[int]:
        """WS-R4 (row FR, Session FR-2): a court's ATTACK or CHARGE is scored
        before it runs and its combat bonus set (`feedback.set_combat_bonus`),
        so the attack it judged spends it in `get_attack_modifier` — never the
        marshal's next attack, turns later. Returns the score, or None when
        the seam is down, the order is no attack, or the man is unknown (the
        caller then scores after the act, as before)."""
        from backend.ai.feedback import a_courts_bonus_rides_its_own_act, set_combat_bonus
        if world is None or not a_courts_bonus_rides_its_own_act():
            return None
        if action.get("action") not in ("attack", "charge"):
            return None
        marshal = world.get_marshal(action.get("marshal") or "")
        if marshal is None:
            return None
        target = world.get_marshal(action.get("target")) if action.get("target") else None
        score = calculate_ai_strategic_score(marshal=marshal, action=action.get("action"),
                                             target=target, world=world)
        set_combat_bonus(marshal, score)
        return score

    def _execute_action(self, action: Dict, game_state: Dict) -> Dict:
        """
        Execute an action through the standard executor.

        Builds command dict in same format as player commands.
        Also applies strategic bonuses to AI marshals (Phase 5).
        """
        command = {
            "command": {
                "marshal": action["marshal"],
                "action": action["action"],
                "target": action.get("target"),
                "type": "specific"
            }
        }

        # WS-R4: an attack is judged before it runs; its bonus rides it.
        judged = self._judge_the_attack_first(action, game_state.get("world"))
        result = self.executor.execute(command, game_state)
        result["ai_action"] = action

        # DEF-5 naval §9: a notable AI turn-back at a covered strait renders
        # as an ordinary campaign-log line, never a popup. The candidate
        # filters make this rare — it fires only when the world changed
        # between decision and execution (a posture flip mid-phase).
        if (not result.get("success") and result.get("blocked_naval")):
            world = game_state.get("world")
            if world is not None:
                marshal_obj = world.get_marshal(action.get("marshal") or "")
                # NV-4 review: an ATTACK's target is a MARSHAL name, and
                # the raw value produced log lines like "the London–Castanos
                # crossing" (measured on the 24-turn probe). Resolve to the
                # target's REGION so the line names a real stretch of water.
                far_end = str(action.get("target") or "")
                target_marshal = world.get_marshal(far_end) if far_end else None
                if target_marshal is not None:
                    far_end = str(target_marshal.location or "")
                world.log_event({
                    "type": "naval_turnback",
                    "turn": int(world.current_turn),
                    "marshal": str(action.get("marshal") or ""),
                    "nation": str(getattr(marshal_obj, "nation", "") or ""),
                    "link_a": str(getattr(marshal_obj, "location", "") or ""),
                    "link_b": far_end,
                    "coverer": str(result.get("blocked_naval") or ""),
                })

        # ════════════════════════════════════════════════════════════
        # AI STRATEGIC SCORING (Phase 5): Apply bonuses to AI marshals
        # Same system as player commands for fairness
        # ════════════════════════════════════════════════════════════
        ai_score = None
        if result.get("success", False) and judged is not None:
            # WS-R4: the attack carried its own bonus; its morale and trust
            # follow the act, read from the same judgement.
            world = game_state.get("world")
            marshal = world.get_marshal(action["marshal"]) if world else None
            ai_score = judged
            if marshal:
                from backend.ai.feedback import apply_strategic_bonuses
                apply_strategic_bonuses(marshal, ai_score, is_combat_action=False)
            ai_debug(f"  AI Strategic Score: {ai_score} (judged before the attack)")
        elif result.get("success", False):
            world = game_state.get("world")
            if world:
                marshal = world.get_marshal(action["marshal"])
                if marshal:
                    # Get target marshal if exists
                    target_marshal = None
                    if action.get("target"):
                        target_marshal = world.get_marshal(action.get("target"))

                    # Calculate score
                    ai_score = calculate_ai_strategic_score(
                        marshal=marshal,
                        action=action.get("action"),
                        target=target_marshal,
                        world=world
                    )

                    # Apply bonuses using same function as player
                    from backend.ai.feedback import apply_strategic_bonuses
                    is_combat = action.get("action") in ["attack", "charge"]
                    apply_strategic_bonuses(marshal, ai_score, is_combat_action=is_combat)

                    ai_debug(f"  AI Strategic Score: {ai_score} (combat={is_combat})")

        # Add strategic score to result for debug visibility
        result["strategic_score"] = ai_score

        # DEBUG: Check if events are present
        if "events" in result:
            print(f"[AI_EXECUTE_DEBUG] Action {action['action']} returned {len(result.get('events', []))} events")
            for evt in result.get("events", []):
                print(f"  - Event type: {evt.get('type')}")
        else:
            print(f"[AI_EXECUTE_DEBUG] Action {action['action']} has NO events! Keys: {list(result.keys())}")
            print(f"  success: {result.get('success')}, message: {result.get('message', '')[:100]}...")

        return result

    def _action_costs_point(self, action: str) -> bool:
        """Check if an action costs an action point."""
        free_actions = ["status", "help", "end_turn", "unknown", "retreat", "debug", "wait"]
        return action not in free_actions


def capital_is_lost(world, nation: str) -> bool:
    """Has this court lost its capital?

    T4-2b: the capital is the court's SEAT — a court that signed its
    capital away and removed has not "lost its capital" while its seat
    stands (the flag scan below read the old capital's flag for ever).
    Seam down: the flag scan, as before. (Row IC, Session 4: a module
    function so `war_plans` — a plan is torn up while the capital is lost —
    reads the court's own rule without an `EnemyAI` in hand.)"""
    from backend.game_logic.game_end import a_court_removes_its_seat
    if a_court_removes_its_seat():
        seat = world.get_region(world.get_nation_capital(nation) or "")
        return bool(seat and seat.controller != nation)
    starting = world.nation_starting_regions.get(nation, [])
    for region_name in starting:
        region = world.get_region(region_name)
        if region and region.is_capital and region.controller != nation:
            return True
    return False


def get_casualty_description(casualties: int, starting_strength: int) -> str:
    """
    Get descriptive text for casualties based on percentage.

    Args:
        casualties: Number of troops lost
        starting_strength: Starting strength before battle

    Returns:
        Descriptive string like "Light skirmish" or "Devastating losses"
    """
    if starting_strength <= 0:
        return "Unknown losses"

    percent = (casualties / starting_strength) * 100

    if percent < 5:
        return "Light skirmish"
    elif percent < 15:
        return "Moderate losses"
    elif percent < 30:
        return "Heavy casualties"
    elif percent < 50:
        return "Devastating losses"
    else:
        return "Catastrophic - army shattered"


def get_victory_description(attacker_casualties: int, defender_casualties: int) -> str:
    """
    Get descriptive text for victory type.

    Args:
        attacker_casualties: Attacker's losses
        defender_casualties: Defender's losses

    Returns:
        Descriptive string like "Decisive victory" or "Pyrrhic victory"
    """
    if defender_casualties <= 0:
        return "Unopposed advance"

    ratio = attacker_casualties / defender_casualties if defender_casualties > 0 else 0

    if ratio < 0.33:
        return "Decisive victory"
    elif ratio < 0.67:
        return "Clear victory"
    elif ratio < 1.5:
        return "Narrow victory"
    else:
        return "Pyrrhic victory"


def get_morale_flavor(marshal: Marshal) -> str:
    """
    Get personality-colored morale description.

    Args:
        marshal: The marshal

    Returns:
        Flavor text for morale state
    """
    morale = marshal.morale
    personality = getattr(marshal, 'personality', 'balanced')

    if morale >= 70:
        if personality == "aggressive":
            return "troops thirst for glory"
        else:
            return "troops stand ready and confident"
    elif morale >= 40:
        if personality == "aggressive":
            return "troops grow restless"
        else:
            return "troops remain steady"
    elif morale >= 25:
        if personality == "aggressive":
            return "troops' spirit wavers"
        else:
            return "troops show signs of strain"
    else:
        return "troops break and flee"
