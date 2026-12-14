"""
Vassal System — Phase 8 Session 5

Single source of truth for vassal mechanics:
  - Vassalage creation (treaty/conquest paths)
  - Loyalty processing (drift, garrison, shared enemy, battles, relations)
  - Rebellion (loyalty=0 → WAR + marshal transfer + cascade)
  - Defection cascade (war_score < -30 + loyalty < 50)
  - Tribute collection (gold per tribute_rate)
  - Investment (1 DP + 200g → +10 loyalty)
  - Autonomy changes (puppet/satellite/autonomous)
  - Marshal assimilation (vassal marshals → player pool)
  - Continental System enforcement
"""

import random
from typing import Dict, List, Optional
from backend.display_names import display_nation, with_definite_article
from backend.display_names import actions_words as _actions  # row PW, PW2-D1: a price in plain words
from backend.models.trust import Trust
# VS-R (docs/VASSAL_DEEPENING_SPEC.md §2): imperial-grip -> vassal-loyalty
# coupling. authority.py is the leaf "one grip = one module" home, so this is a
# clean downward import (no circular risk).
from backend.models.authority import (
    AUTHORITY_ACCELERATE_BELOW,
    authority_vassal_drift,
    courting_effectiveness_scale,
    courting_unlock_bonus,
    get_authority_lever_multiplier,
    get_imperial_grip,
)
from backend.display_names import marshal_title  # SF5-X3: the ONE style for a marshal in prose
from backend.errors import report

# ═══════ AUTONOMY LEVELS ═══════
AUTONOMY_PUPPET = 0       # -4 drift/turn
AUTONOMY_SATELLITE = 1    # -2 drift/turn
AUTONOMY_AUTONOMOUS = 2   # +1 drift/turn

AUTONOMY_DRIFT = {0: -4, 1: -2, 2: 1}

AUTONOMY_NAMES = {0: "Puppet", 1: "Satellite", 2: "Autonomous"}

# ═══════ TRIBUTE RATES ═══════
TRIBUTE_RATES = {0: 1.0, 1: 0.75, 2: 0.5}  # % of vassal income

# ═══════ INVESTMENT COSTS ═══════
INVEST_DP_COST = 1
INVEST_GOLD_COST = 200
INVEST_LOYALTY_GAIN = 10
INVEST_COOLDOWN = 3

# ═══════ GARRISON LEVER (VP-D1, wired July 16, 2026) ═══════
# Flat, presence-based. Deliberately NOT the old authored +5..+8 ladder: at a
# -2 satellite drift that ladder made every other loyalty lever decorative
# (a standing +8/turn dwarfs invest's +10 one-shot on a 3-turn cooldown).
# A garrison is a deed priced in upkeep + front-line opportunity cost, so it
# keeps FULL value in the VS-R spiral band (it is not a cheap one-shot).
GARRISON_LOYALTY_BONUS = 2

# ═══════ THE DEFECTION (VS-6, July 16, 2026 — VASSAL_DEEPENING_SPEC §7) ═══════
# A coalition-flip is a BRIBE: a nation at war with the lord must OFFER the
# wavering vassal a concession it values (the Treaty-of-Ried dynamic). No
# willing, able briber → the vassal stays (or collapses via the ordinary
# rebellion path). Two outcomes when the bribe lands:
#   transfer — the briber takes responsibility (pays more, passes the WPS-B
#              power cap) and becomes the new lord (reuses VS-5 transfer_vassal);
#   free+WAR — the cheaper "liberation" purse: the vassal becomes independent
#              and GUARANTEED HOSTILE to its former lord (deliberate contrast
#              to the F8b graceful-PEACE fallback).
# All numbers in-band tunable.
BRIBE_TRANSFER_COST = 600      # gold: taking a vassal under your crown
BRIBE_FREE_COST = 300          # gold: merely funding its "independence"
# Deliberately equals CONTRIBUTION_DISAFFECTED_BELOW (VS-4): "first they stop
# fighting for you, then they flip" — the bribe threshold IS the disaffected
# line (pinned in test_vassal_defection.py).
BRIBE_ELIGIBLE_LOYALTY = 35
BRIBE_SPIRAL_LOYALTY = 50      # reachable when the lord's grip spirals (<30)
BRIBE_CHANCE_PIVOT = 40        # chance = (PIVOT - loyalty) / 100, grip-scaled
BRIBE_COOLDOWN = 5             # turns, per briber-vassal pair
BRIBE_VASSAL_PAUSE = 1         # per-vassal latch: one bribe attempt per turn

# ═══════ CALL-TO-ARMS (VS-4, July 16, 2026 — VASSAL_DEEPENING_SPEC §5) ═══════
# Loyalty has military teeth. Tier thresholds (in-band tunable):
#   loyal        (>= 60): full contribution, as today.
#   wavering     (35-59): the nation still answers the call, but its
#                assimilated ex-marshals drag their feet — withheld from
#                auto-reinforce/muster unless under an explicit SUPPORT
#                order (the A-D4 hostile pattern; direct orders stay obeyed).
#   disaffected  (< 35): refuses NEW calls-to-arms outright (war-cascade
#                auto-join declined). Gates only NEW wars — no retroactive
#                mid-war exit (a call-to-arms, not a desertion mechanic).
CONTRIBUTION_LOYAL_MIN = 60
CONTRIBUTION_DISAFFECTED_BELOW = 35

# IQ7-X1 (VD-C's rider, Step 5): `attempt_vassal_courting` and
# `check_defection_cascade` walk EVERY lord's satellites (GR5) — an AI lord's
# client is courted and cascades exactly as the player's. False = the
# player's satellites only, byte for byte.
THREATS_WALK_EVERY_LORD = True

# SR-5a (September 28, 2026; found re-seating the IQ-7 R7 card pin on the
# ruled balance board): the producer asks AFTER the turn's loyalty tick
# (`diplomacy` steps 5-7), so the Vassals card, forecasting the NEXT advance,
# must read the standing the client will HAVE then. It read today's: at
# loyalty 62 with a -5 forecast the card said "may petition" and the advance
# took the client to 57, under the loyal line, before the gate ran — the
# promise R7 says the card may never make. The projected gate (a) now adds
# the knowable steady-state delta (`forecast_vassal_loyalty`, the tick term
# for term but for the battle term, which no forecast can know — a stated
# limit). The producer's own read is unchanged.

# The blessed numbers. Every constant not marked "reused" is ⚠ FOR USER
# CONFIRMATION (in-band tunable; the contract's §1.1 table).
PETITION_LOYAL_MIN = CONTRIBUTION_LOYAL_MIN   # reused — the VS-4 loyal tier
PETITION_GRACE_TURNS = 5        # ⚠ FOR USER CONFIRMATION: turns since created_turn
PETITION_INTERVAL_TURNS = 8     # ⚠ FOR USER CONFIRMATION: per-vassal cadence, stamped at ISSUE whatever the answer
REMISSION_COLLECTIONS = 8       # ⚠ FOR USER CONFIRMATION: tribute collections forgone per relief grant
PETITION_RELIEF_LOYALTY = 10    # ⚠ FOR USER CONFIRMATION: x get_authority_lever_multiplier — blunted exactly as invest is
PETITION_REFUSAL_LOYALTY = 10   # ⚠ FOR USER CONFIRMATION: never blunted (VS-R Q3 — priced like autonomy-down)
PETITION_RELATION_STEP = 20     # ⚠ FOR USER CONFIRMATION: ±; `relation // 20` turns each step into ±1 loyalty/turn
PETITION_BOND_CAP = 40          # ⚠ FOR USER CONFIRMATION: a grant lifts the relation only up to 40 (two grants cancel satellite drift)
PETITION_DP_COST = 1            # reused price (grant_region_to_vassal charges its own GRANT_DP_COST)
# NOT "petition": `--petition` and "marshal petition" are the Jealousy channel.
CLIENT_PETITION_TYPE = "client_petition"

# FA-S17-D8 (slice 17, Phase 4): the band where the mechanic BITES says so,
# once per band per vassal.
#
# The row filed this as "the rebellion warning arrives one tick before the
# rebellion" and its own reproduction narrows it: the blocking modal fires at
# loyalty <= 10 and the rebellion at <= 0, so at the ordinary -2 drift there
# are five turns of warning, and the passive `diplomatic_vassal_unrest` beat
# already covers 11-39. What is genuinely silent is the CROSSING. VS-4 gives
# loyalty military teeth at exactly 59 (a wavering satellite withholds its
# assimilated ex-marshals from auto-reinforce and from the muster preview) and
# at 34 (a disaffected one refuses NEW calls to arms outright) — and nothing
# on any surface that comes to the player says either boundary was passed.
# The per-tick line prints the NUMBER ("Bavaria loyalty 58 (-2): satellite
# drift"), which is shown-but-not-applied: the number moved by two and the
# contract underneath it changed.
#
# So the beat is the tier change, not the tick. The FIRST cut latched it in
# a `tiers_seen` list on the vassal row, and VS-R's own guardrail caught that
# immediately and was right to: the loyalty pass stamps no new key on that
# row (memo Q6). It does not need one — a crossing is a single-tick event, so
# reading THIS tick's own old and new loyalty fires each boundary exactly once
# by construction, with no store, no new field and no latch to go stale. A
# satellite that recovers and falls again is announced again, which is
# correct: it is news the second time.

# IQ7-X3 (VD-C's rider, Step 5, October 3, 2026): the recovery hint rides the
# CROSSING ticks and the first falling tick after one that did not fall —
# never every falling tick. Measured first on the shipped tree's commanded
# arm: 15 / 12 / 17 hinted lines of 18 / 14 / 22 loyalty events across three
# seeds, in runs of consecutive falls (Switzerland t3..t9 on historical).
# The memory is one WorldState list, `vassal_hint_spent` (the satellites whose
# hint is spent; absent = owed) — never a vassal-row key (VS-R Q6) — re-armed
# by any tick that does not fall. False = every falling tick, byte for byte.
THE_HINT_RIDES_THE_TURN = True
# SF5-RV11 (the Step 5 quick check): False = the spent marks outlive the row
# (a re-vassalized court's first fall rides silent), byte for byte.
THE_HINT_MEMORY_FOLLOWS_THE_ROW = True
# SF5-RV12 (the Step 5 quick check): False = the defection-cascade event
# carries no fog key and prints raw tags, byte for byte.
THE_CASCADE_LINE_KEEPS_THE_FOG = True

# VD-C (Step 5): a satellite's own men under its lord's flag — its contingent
# or an assimilated corps of its colours — standing in their own capital are
# not the LORD's garrison (VP-D1's +2). False = they count, byte for byte.
A_CLIENTS_OWN_MEN_ARE_NOT_THE_LORDS_GARRISON = True

# What each crossing COSTS, in the words of the mechanic that charges it.
_TIER_CROSSING_LINES = {
    "wavering": ("{vassal} is no longer a willing ally, Sire — its own "
                 "regiments will hold back from our musters and our "
                 "reinforcements until its loyalty is mended."),
    "disaffected": ("{vassal} is disaffected, Sire — it will refuse the next "
                    "call to arms outright, and a rival court may now bid "
                    "for it."),
}

# IQ-7 R1 — the wavering line tells the truth. The old sentence promised
# regiments that do not exist: VS-4 Rule 1b withholds a wavering satellite's
# ASSIMILATED ex-marshals, and on the shipped 1805 board no satellite has ever
# fielded one (measured across nine arms — the set was empty on every one).
# What the 60 boundary costs NOW is the standing to petition (IQ-7). The
# regiments clause is appended only when the lord actually fields a corps of
# the vassal's own colours, i.e. when Rule 1b is real.
#
# IQ-7 review [22] (September 18, 2026): the line names the COST only. Its
# first cut closed with "only coin, a garrison or a province will mend it
# now" — false (autonomy measurably mends it, +10), and printed beside the
# grip-aware `recovery_hint` that names the real levers on the same event.
# The remedy is that hint's to give; the crossing appends it itself only
# when the event carries none (a fall that lands below the hint's own >= 40
# gate).
_WAVERING_HONEST_LINE = (
    "{vassal} is no longer a willing ally, Sire — it has lost the standing "
    "to petition you until its loyalty is mended.")
_WAVERING_REGIMENTS_CLAUSE = (
    " Its own regiments will hold back from our musters and our "
    "reinforcements until its loyalty is mended.")


def _set_nation(world, marshal, nation: str) -> None:
    """SR-7d RV-6: every change of a marshal's court goes through the ONE
    setter so his standing doctrine term follows the flag he fights under."""
    from backend.game_logic.doctrines import set_marshal_nation
    set_marshal_nation(world, marshal, nation)


def lord_fields_the_vassals_regiments(world, lord: Optional[str],
                                      vassal_name: str) -> bool:
    """IQ-7 R1: does the lord field a marshal of the vassal's own colours
    (`original_nation == vassal`) — the only case VS-4 Rule 1b can bite."""
    if world is None:
        return False
    if not lord:
        row = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
        lord = str(row.get("lord") or "")
    for marshal in getattr(world, "marshals", {}).values():
        if (getattr(marshal, "original_nation", None) == vassal_name
                and getattr(marshal, "nation", "") == lord):
            return True
    return False


def tier_crossing_line(vassal_name: str, old_loyalty: int,
                       new_loyalty: int, world=None, lord=None,
                       remedy_present: bool = True) -> str:
    """FA-S17-D8: the sentence for a vassal that has just FALLEN through a VS-4
    contribution boundary on THIS tick, or ''.

    Pure and stateless: the boundaries are the VS-4 constants, so the copy
    cannot drift from the mechanic that charges it, and "once per crossing"
    is a property of the arithmetic rather than of a latch. A drop that clears
    BOTH boundaries in one tick (a −10 cascade) names the worse one, which is
    the one that now binds.

    IQ-7 R1: with a `world` (and optionally the `lord`), the wavering line
    names what the boundary costs NOW and adds the regiments clause only when
    it is true. With no world the two-arg behaviour holds, so no call site
    breaks. The name is rendered through the R7 table. IQ-7 review [22]:
    `remedy_present=False` says the event carries no `recovery_hint` of its
    own, and the grip-aware hint is appended here so the player is never
    told a cost with no lever beside it.
    """
    old_v, new_v = int(old_loyalty), int(new_loyalty)
    # No separate "is this a fall" guard: each clause below is of the form
    # `old >= BOUND > new`, which already entails `new < old`. The first cut
    # had one and the Phase-4 sweep reported it INERT — correctly, because it
    # was unreachable, not because the pin was weak.
    tier = ""
    if old_v >= CONTRIBUTION_DISAFFECTED_BELOW > new_v:
        tier = "disaffected"
    elif old_v >= CONTRIBUTION_LOYAL_MIN > new_v:
        tier = "wavering"
    if not tier:
        return ""
    shown_name = display_nation(vassal_name)
    if tier == "wavering" and world is not None:
        line = _WAVERING_HONEST_LINE.format(vassal=shown_name)
        if lord_fields_the_vassals_regiments(world, lord, vassal_name):
            line += _WAVERING_REGIMENTS_CLAUSE
        if not remedy_present:
            lord_name = lord
            if not lord_name:
                row = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
                lord_name = str(row.get("lord") or "")
            if lord_name:
                line += " " + recovery_hint_for_grip(get_imperial_grip(world, lord_name))
        return line
    return _TIER_CROSSING_LINES.get(tier, "").format(vassal=shown_name)

# ═══════ LAND GRANTS (VS-3, July 16, 2026 — VASSAL_DEEPENING_SPEC §1) ═══════
# "Reward Bavaria for its service — cede it the province it bled for."
# Worth-scaled: bonus = min(CAP, BASE + income_value // DIVISOR), so a rich
# gift binds harder than a worthless moor. NEVER blunted by the VS-R spiral
# multiplier (spec §2.4-Q3: the land grant is the premier arresting lever).
# Cost: the land IS the cost — 1 DP, no AP (vassal-family free_actions
# convention), no gold. In-band tunable.
GRANT_LOYALTY_BASE = 10
GRANT_LOYALTY_CAP = 25
GRANT_INCOME_DIVISOR = 200
GRANT_DP_COST = 1
GRANT_COOLDOWN = 3  # turns, per-vassal (mirrors invest); anti land-shuffle

# ═══════ LOYALTY BOUNDS ═══════
LOYALTY_MIN = 0
LOYALTY_MAX = 100

# ═══════ WO-8 — THE COURTING CAP (row WO slice 9) ═══════
# Every throttle on enemy vassal courting was keyed per-COURTIER (the
# `court|{nation}|{vassal}` cooldown; the per-call `break`), never
# per-TARGET, so on the ambient 1805 board all nineteen enemy nations
# spent their first court on the same satellite in a single tick —
# Switzerland, loyalty 47 -> 0, ten of the nineteen moving it from 0 to 0
# while still charging 2 DP and raising a notification apiece. Two of the
# courtiers were France's OTHER satellites and the last was Switzerland
# courting itself, both reachable because the three French client states
# are full roster nations: they sit in world.enemy_nations AND in
# world.vassals at once.
# Landing record: docs/WEIRD_OUTCOMES_SPEC.md §3 slice 9.


# ═══════ WO-8 rider — THE DESIGN STAKE OUTRANKS THE ROSTER ═══════
# The cap hands the one slot to whoever comes FIRST in enemy-nation order,
# which is EUROPE_ROSTER order — Britain before Austria, always. That
# silently overruled NA-2 §5.4's courting bias on exactly the case it was
# written for: the bias sorts a COURTIER's candidate vassals, never
# courtiers per target, so a Britain court with no design stake consumed
# the slot an Austria that covets Milan should have had. A courtier with
# no stake now stands aside for one that has, when that one can still act
# this turn.


def courtier_yields_to_a_design_stake(world, nation: str, vassal_name: str,
                                      state: dict) -> bool:
    """True when `nation` should stand aside on this target.

    Only ever asked of a courtier that holds NO stake itself, and only
    yields to a rival that (a) holds one, (b) is not kin to the target,
    (c) can pay the 2 DP, and (d) is not on its own per-pair cooldown —
    i.e. a rival that will actually be able to take the slot. Yielding to
    a courtier that cannot act would just waste the turn's court.

    Deliberately NOT a guarantee: the stakeholder's own candidate sort may
    still send it elsewhere (it breaks after one success), in which case
    the target simply goes uncourted this turn. Courting was never
    guaranteed, and the alternative — reserving the slot — would need
    cross-courtier state the cap deliberately does not keep.
    """
    from backend.game_logic.agendas import vassal_holds_agenda_target
    if vassal_holds_agenda_target(nation, vassal_name, world):
        return False
    dp_nations = getattr(world, "nation_dp", {})
    cooldowns = getattr(world, "ai_proposal_cooldowns", {})
    for rival in getattr(world, "enemy_nations", []):
        if rival == nation:
            continue
        if dp_nations.get(rival, 0) < 2:
            continue
        if cooldowns.get("court|%s|%s" % (rival, vassal_name), 0) > 0:
            continue
        if courtier_is_of_the_same_house(world, rival, vassal_name, state):
            continue
        # IQ-7 R2, for consistency with the guard in attempt_vassal_courting:
        # a rival that is the lord's ally will stand aside itself, so it
        # cannot be the stakeholder this courtier yields the slot to.
        if (courtier_is_the_lords_ally(world, rival, state)):
            continue
        if vassal_holds_agenda_target(rival, vassal_name, world):
            return True
    return False


def courtier_is_the_lords_ally(world, nation: str, state: dict) -> bool:
    """IQ-7 R2 "Courting spares the lord's allies": True when `nation` stands
    in ALLIANCE or DEFENSIVE_ALLIANCE with the target vassal's lord.

    Measured (marengo, turn 29): Spain, France's ALLY on that board, courted
    France's own satellite Switzerland — `courtier_is_of_the_same_house`
    excludes only fellow vassals, never the lord's allies. Pure predicate,
    keyed on the row's `lord` (GR5: an AI lord's allies are spared the same
    way). Checked ABOVE every side effect, so a court that stands aside
    spends nothing.
    """
    lord = str((state or {}).get("lord") or "")
    if not lord or nation == lord:
        return False
    if world.get_diplomatic_state(nation, lord) in (
            "ALLIANCE", "DEFENSIVE_ALLIANCE"):
        return True
    # SF5-RV10 (the Step 5 quick check): a satellite courts as its LORD would.
    # Once IQ7-X1 walked every lord, France's own satellites began courting
    # the clients of France's allies (measured: Holland courted Portugal,
    # Spain's satellite, for −5 — both in France's bloc) — the guard read
    # only the courtier's own treaties.
    # (The same-house case — a satellite courting a fellow client of its own
    # lord, or itself — is the courting cap's guard, `courtier_is_of_the_same
    # _house`, under its own lever; this arm covers only the lord's ALLIES.)
    if A_SATELLITE_COURTS_AS_ITS_LORD:
        courtier_lord = str((world.vassals.get(nation) or {}).get("lord") or "")
        if (courtier_lord and courtier_lord not in (nation, lord)
                and world.get_diplomatic_state(courtier_lord, lord) in (
                    "ALLIANCE", "DEFENSIVE_ALLIANCE")):
            return True
    return False


# SF5-RV10: False = a satellite's courting reads only its own treaties (the
# IQ7-X1 first cut), byte for byte.
A_SATELLITE_COURTS_AS_ITS_LORD = True


def courtier_is_of_the_same_house(world, nation: str, vassal_name: str,
                                  state: dict) -> bool:
    """True when `nation` may not court `vassal_name` on kinship grounds.

    Two arms: a nation never courts ITSELF, and never courts a FELLOW
    satellite of its own lord ("fellow" means another one, hence the
    identity check — written without it the second arm silently subsumes
    the first, since a row trivially shares a lord with itself).

    Extracted as a pure predicate on purpose. Inside the loop the guard
    is unfalsifiable: `attempt_vassal_courting` skips any vassal whose
    lord is not the player, so `courtier_row["lord"] == state["lord"]`
    and `== player` are equivalent at every reachable point and no test
    through that path can tell the two formulations apart. The generality
    is real intent for the day the loop widens past player-held vassals —
    a carved client (formations.py stamps the carver) or a defected
    satellite (VS-6 transfers one to the briber) has a non-player lord —
    so it is pinned HERE, where a non-player lord is reachable.
    """
    if nation == vassal_name:
        return True
    courtier_row = world.vassals.get(nation)
    return (courtier_row is not None
            and courtier_row is not state
            and courtier_row.get("lord") == state["lord"])

# ═══════ MARSHAL ASSIMILATION ═══════
ASSIMILATION_TRUST = 40  # Starting trust for assimilated marshals


# ═══════════════════════════════════════════════════════
# VASSAL CREATION
# ═══════════════════════════════════════════════════════

def vassal_treaty_refusal(world, lord: str, vassal: str, terms: list = None) -> str:
    """DD-1 Slice B: why `create_vassal_treaty` would refuse to make `vassal`
    a client of `lord` by treaty — '' when it would not. The creator's own
    pre-checks, in its own order and its own words (the diplomatic state,
    already a vassal, the R14 release cooldown, the WPS-B power cap
    projected on `terms`), lifted out so the ratifier's verdict
    (`treaty.can_sign`) and the creator read ONE predicate."""
    vd = _court_name(world, vassal, article=True)
    vd_cap = _court_name(world, vassal, article=True, capitalize=True)
    current_state = world.get_diplomatic_state(lord, vassal)
    from backend.game_logic.diplomacy import VASSAL_MIN_STATES
    if current_state not in VASSAL_MIN_STATES:
        return (f"Cannot create vassal via treaty: requires WAR or OPEN_BORDERS+ "
                f"(current: {current_state}).")
    if vassal in world.vassals:
        return (f"{vd_cap} is already a vassal of "
                f"{_court_name(world, world.vassals[vassal]['lord'], article=True)}.")
    cooldowns = getattr(world, 'vassal_release_cooldowns', {})
    if cooldowns.get(vassal, 0) > 0:
        return (f"Cannot vassalize {vd}: recently released "
                f"({cooldowns[vassal]} turns remaining).")
    from backend.game_logic.diplomacy import check_vassalage_power_cap
    cap = check_vassalage_power_cap(world, lord, vassal, terms=terms)
    if not cap["allowed"]:
        return f"Cannot vassalize {vd}: {cap['reason']}."
    return ""


def create_vassal_treaty(
    world, lord: str, vassal: str, generosity_bonus: int = 0,
    terms: list = None, *, skip_pairs=None,
) -> dict:
    """
    Create a vassal via treaty path.

    Requires OPEN_BORDERS+ diplomatic state.
    Loyalty = 60 + (generosity_bonus * 10), capped at 100.
    Threat += 5.

    Returns result dict with success/message.
    """
    # IQ-7 review pass 4 (R4-5, R7, September 18, 2026): every sentence
    # RETURNED to the typed road names the courts by display name, with
    # their articles — never the raw tag.
    vd_cap = _court_name(world, vassal, article=True, capitalize=True)
    ld = _court_name(world, lord, article=True)
    # DD-1 Slice B: the creator's pre-checks are ONE predicate, read here
    # and by `treaty.can_sign` (the ratifier's verdict) — the table and the
    # treaty agree by construction.
    refusal = vassal_treaty_refusal(world, lord, vassal, terms=terms)
    if refusal:
        return {"success": False, "message": refusal}

    # Calculate loyalty
    loyalty = min(LOYALTY_MAX, 60 + (generosity_bonus * 10))

    # Create vassal state
    world.vassals[vassal] = {
        "lord": lord,
        "loyalty": int(loyalty),
        "autonomy": AUTONOMY_SATELLITE,  # Treaty defaults to SATELLITE
        "path": "treaty",
        "created_turn": int(world.current_turn),
        "tribute_rate": TRIBUTE_RATES[AUTONOMY_SATELLITE],
        "carved_from": None,
        "regions": None,
    }
    # Vassalage changes both bloc geometry and the active-nation roster
    # (vassals remain active even at 0 regions).
    world.invalidate_active_nations_cache()

    # Set diplomatic state to VASSAL (R2: centralized setter)
    from backend.game_logic.diplomacy import set_diplomatic_state
    set_diplomatic_state(world, lord, vassal, "VASSAL", "treaty_vassalization")

    # Coalition threat: +5 for treaty vassalization (§2a). AI-4a step 5:
    # per-target keying dissolves the old Slice-0 asymmetry — an AI lord's
    # vassalization feeds the AI's OWN slot, never the anti-player pool.
    if lord:
        from backend.game_logic.coalition import add_threat
        add_threat(world, TREATY_VASSAL_THREAT, "treaty_vassalization", target=lord)

    # R48: Reconcile diplomatic conflicts (+ DD1-8: the client's wars follow the lord's)
    _reconcile_vassal_diplomacy(world, lord, vassal, skip_pairs=skip_pairs)

    # Dispatch event (Session 8D)
    from backend.game_logic.dispatch import queue_dispatch_event
    queue_dispatch_event(world, "diplomatic_carved_vassal_created",
                        {"carved_name": vassal, "protector": lord}, "always")

    return {
        "success": True,
        "message": f"{vd_cap} has become a {AUTONOMY_NAMES[AUTONOMY_SATELLITE]} vassal of {ld} (loyalty: {int(loyalty)}).",
        "vassal_state": world.vassals[vassal].copy(),
    }


# GE-V (September 25, 2026): a court is SUBJUGATED by fiat only once it is
# BEATEN. The played campaign's first probe typed `vassalize Austria` on
# turn 1 with no battle fought and a great power at war — 126,000 men
# under three archdukes — became a French puppet for a turn (Mack, Charles
# and John assimilated, Austria out of the coalition), because the typed
# road's only gates were WAR and the power cap. The peace table needs the
# court's SIGNATURE (the settlement's `subjugation` clause is scored by the
# court that signs it); the unilateral verb needs the war to have decided
# it. One of three proofs, single source `subjugation_refusal`: the lord's
# bloc holds the court's capital; the court's war score against the lord is
# at or below SUBJUGATION_WAR_SCORE (the Congress's own `sue_score`, the
# point at which a court sues); or the court has no corps left standing.
# The ratify seam passes `by_treaty=True` (the court signed).
SUBJUGATION_WAR_SCORE = -40


def subjugation_refusal(world, lord: str, vassal: str) -> str:
    """The reason a unilateral subjugation of `vassal` by `lord` is refused
    today, or "" when the court is beaten. Never raises."""
    try:
        top = getattr(world, "_top_overlord", None)
        lord_top = top(lord) if callable(top) else lord
        capital = world.get_nation_capital(vassal)
        region = getattr(world, "regions", {}).get(capital) if capital else None
        holder = str(getattr(region, "controller", "") or "") if region is not None else ""
        if holder and (holder == lord
                       or (callable(top) and top(holder) == lord_top)):
            return ""
        from backend.game_logic.diplomacy import get_war_score_for
        if get_war_score_for(world, vassal, lord) <= SUBJUGATION_WAR_SCORE:
            return ""
        standing = [
            m for m in getattr(world, "marshals", {}).values()
            if getattr(m, "nation", "") == vassal
            and int(getattr(m, "strength", 0) or 0) > 0
            and not getattr(m, "captured_by", "")
        ]
        if not standing:
            return ""
        vd_cap = _court_name(world, vassal, article=True, capitalize=True)
        cap_text = f"{capital} is its own" if capital else "its capital is its own"
        score = get_war_score_for(world, vassal, lord)
        return (f"{vd_cap} still stands — {cap_text} and "
                f"{len(standing)} of its corps are in the field (its war score "
                f"{score:+d}; it submits at {SUBJUGATION_WAR_SCORE:+d}). Take the "
                f"capital, beat it in the field, or demand vassalage at the "
                f"peace table.")
    except Exception as exc:
        report(exc, "vassal.subjugation_refusal: getattr")
        return ""


# S14E-D15 / S14E-X108 / S14E-X195 (S14f p3, October 25, 2026): SUBJUGATION
# quotes first, as every priced instrument does (S14E-26). The Cabinet's
# Subjugate chip and the typed `vassalize` were one click on an irreversible
# act - a Puppet vassal at loyalty 20, Europe's alarm up 25, the war ended,
# the court's marshals under the lord's flag - with no price on the chip
# (0 DP, 0 gold: the price pattern did not apply). The figures below are the
# conquest's own, read by `create_vassal_conquest` and by `subjugation_plan`
# alike, so the quote's numbers are the ones the conquest applies.
CONQUEST_BASE_LOYALTY = 20
CONQUEST_GARRISON_STEP = 5000       # men of garrison per point of extra loyalty
CONQUEST_THREAT = 25                # the lord's slot of Europe's alarm
TREATY_VASSAL_THREAT = 5            # the same slot, for a vassalage by treaty (§2a)


def conquest_loyalty(garrison_size: int = 0) -> int:
    """The loyalty a conquered court starts at: 20 + one per 5,000 men of
    garrison, capped at 100 (the typed road passes no garrison: 20)."""
    return int(min(LOYALTY_MAX,
                   CONQUEST_BASE_LOYALTY + (int(garrison_size or 0) // CONQUEST_GARRISON_STEP)))


def conquest_refusal(world, lord: str, vassal: str, *, by_treaty: bool = False) -> str:
    """S14E-D15: the reason `create_vassal_conquest` refuses `lord` -> `vassal`
    today, in its own words and its own order (already a vassal, a release
    cooldown, not at WAR, the power cap, then GE-V's beaten-court gate unless
    the court signed it), or "" when the conquest would go through. Pure; the
    quote asks it so no quote is offered for a click that would refuse."""
    vd = _court_name(world, vassal, article=True)
    vd_cap = _court_name(world, vassal, article=True, capitalize=True)
    ld = _court_name(world, lord, article=True)
    if vassal in world.vassals:
        return (f"{vd_cap} is already a vassal of "
                f"{_court_name(world, world.vassals[vassal]['lord'], article=True)}.")

    # Check release cooldown (blocks re-vassalization exploit)
    cooldowns = getattr(world, 'vassal_release_cooldowns', {})
    if cooldowns.get(vassal, 0) > 0:
        return f"Cannot vassalize {vd}: recently released ({cooldowns[vassal]} turns remaining)."

    # Require WAR state for conquest vassalization
    current_state = world.get_diplomatic_state(lord, vassal)
    if current_state != "WAR":
        return f"Cannot conquer {vd}: must be at WAR (current: {current_state})."

    # WPS-B: Power cap gate
    from backend.game_logic.diplomacy import check_vassalage_power_cap
    cap = check_vassalage_power_cap(world, lord, vassal)
    if not cap["allowed"]:
        return (f"{vd_cap} submits, but {ld} cannot impose vassalage on so large "
                f"a nation. Demand terms at the peace table instead.")

    # GE-V: the unilateral road needs the court BEATEN (see
    # `subjugation_refusal`); a signed clause arrives with `by_treaty`.
    if not by_treaty:
        return subjugation_refusal(world, lord, vassal)
    return ""


def _disrupted_after_conquest(world, vassal: str, ends: set) -> set:
    """The provinces of `vassal` a hostile army would still stand on once the
    wars against the nations in `ends` are over: `get_disrupted_regions`' own
    test (strength, not captured, the controller at war with the army's
    nation) over the vassal's soil, with the ending wars read as ended."""
    if getattr(world, "sovereign_map", "legacy") != "europe":
        return set()
    from backend.models.world_state import DISRUPTION_MIN_STRENGTH
    out = set()
    for marshal in world.marshals.values():
        if marshal.strength < DISRUPTION_MIN_STRENGTH or getattr(marshal, "captured_by", ""):
            continue
        if marshal.nation in ends:
            continue
        region = world.regions.get(marshal.location)
        if region is None or region.controller != vassal:
            continue
        if world.is_at_war(vassal, marshal.nation):
            out.add(region.name)
    return out


def subjugation_plan(world, lord: str, vassal: str, *, garrison_size: int = 0) -> dict:
    """S14E-D15 / S14E-X108 / S14E-X195: the ONE plan of a conquest-vassalage -
    what `create_vassal_conquest` and the executor's assimilation will apply,
    read by the player's quote before the click (`subjugation_quote`) and by
    the Cabinet chip. Pure: nothing is charged or written.

    {"court", "lord", "refusal" ("" when the conquest would go through),
     "loyalty", "autonomy" (0, Puppet), "autonomy_name", "tribute_pct",
     "tribute" (gold a turn at the next collection), "threat_before",
     "threat_after", "followers" (the lord's clients whose war or truce with
     the court ends with it), "entry" ([{"court", "kind": "war"|"alliance",
     "to"}] - the court's own wars the lord is not fighting, and its alliances
     with the lord's enemies), "closes" ([{"pair", "from", "to"}] every pair
     the conquest moves), "marshals" (the court's, who take the lord's
     service), "dp_cost", "gold_cost", "release_dp", "release_cooldown"}."""
    from backend.game_logic.diplomacy import _CLIENT_FOLLOWS_FROM, _clients_of
    refusal = conquest_refusal(world, lord, vassal)
    threat_before = int((getattr(world, "threat_by_target", {}) or {}).get(lord, 0) or 0)
    threat_after = int(min(100, max(0, threat_before + CONQUEST_THREAT)))

    # `follow_the_lord(lord, vassal, "PEACE")` after the setter: every client
    # of the lord - the court's own clients pass to him with it - whose pair
    # with the court stands in WAR or ARMISTICE.
    clients = sorted((set(_clients_of(world, lord)) | set(_clients_of(world, vassal)))
                     - {lord, vassal})
    followers = [c for c in clients
                 if world.get_diplomatic_state(c, vassal) in _CLIENT_FOLLOWS_FROM]

    entry = []
    for other in sorted(world.get_active_nations()):
        if other in (lord, vassal) or other in followers:
            continue
        decision = _vassalage_entry_decision(world, lord, vassal, other)
        if decision is not None:
            entry.append({"court": other, "kind": decision[0], "to": decision[1]})

    closes = [{"pair": [lord, vassal], "from": world.get_diplomatic_state(lord, vassal),
               "to": "VASSAL"}]
    closes += [{"pair": [c, vassal], "from": world.get_diplomatic_state(c, vassal),
                "to": "PEACE"} for c in followers]
    closes += [{"pair": [vassal, row["court"]],
                "from": world.get_diplomatic_state(vassal, row["court"]),
                "to": row["to"]} for row in entry]

    ends = ({lord, vassal} | set(clients)
            | {row["court"] for row in entry if row["kind"] == "war"})
    income = _vassal_tributable_income(
        world, vassal, disrupted=_disrupted_after_conquest(world, vassal, ends))
    return {
        "court": vassal, "lord": lord, "refusal": refusal,
        "loyalty": conquest_loyalty(garrison_size),
        "autonomy": AUTONOMY_PUPPET, "autonomy_name": AUTONOMY_NAMES[AUTONOMY_PUPPET],
        "tribute_pct": int(round(TRIBUTE_RATES[AUTONOMY_PUPPET] * 100)),
        "tribute": int(income * TRIBUTE_RATES[AUTONOMY_PUPPET]),
        "threat_before": threat_before, "threat_after": threat_after,
        "followers": followers, "entry": entry, "closes": closes,
        "marshals": [m.name for m in world.marshals.values()
                     if getattr(m, "nation", "") == vassal],
        "dp_cost": 0, "gold_cost": 0,
        "release_dp": RELEASE_DP_COST, "release_cooldown": RELEASE_COOLDOWN_TURNS,
    }


def _named_list(world, courts) -> str:
    """"Bavaria", "Britain and Russia", "A, B and C" - the courts by display
    name, articles composed."""
    names = [_court_name(world, c, article=True) for c in courts]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def subjugation_quote(world, lord: str, vassal: str, plan: Optional[dict] = None) -> str:
    """S14E-D15 / S14E-X108: the conquest's QUOTE - the loyalty, the alarm,
    the tribute, the war's end and the pairs that go with it, the marshals,
    the way back: every figure `subjugation_plan` hands the conquest, in the
    future tense, before it is done. Free; nothing is charged or written."""
    from backend.display_names import humanize_entity_name, nation_adjective, plural
    plan = plan or subjugation_plan(world, lord, vassal)
    court = _court_name(world, vassal, article=True)
    lord_name = _court_name(world, lord, article=True)
    parts = [f"Subjugate {court}: it becomes {lord_name}'s {plan['autonomy_name']} vassal "
             f"at loyalty {int(plan['loyalty'])}, for no point and no gold."]
    added = int(plan["threat_after"]) - int(plan["threat_before"])
    if added > 0:
        parts.append(f"Europe's alarm at {lord_name} rises by {added} "
                     f"({int(plan['threat_before'])} → {int(plan['threat_after'])}).")
    else:
        parts.append(f"Europe's alarm at {lord_name} already stands at "
                     f"{int(plan['threat_before'])}.")
    if int(plan["tribute"]) > 0:
        parts.append(f"Their tribute is {int(plan['tribute_pct'])}% of their income — "
                     f"{int(plan['tribute']):,} gold a turn.")
    else:
        parts.append("No province of theirs yields tribute yet.")
    ended = f"The war with {court} ends."
    if plan["followers"]:
        ended += (f" {lord_name}'s clients follow out of it: "
                  f"{_named_list(world, plan['followers'])}.")
    parts.append(ended)
    truce = [r["court"] for r in plan["entry"] if r["kind"] == "war" and r["to"] == "ARMISTICE"]
    peace = [r["court"] for r in plan["entry"] if r["kind"] == "war" and r["to"] != "ARMISTICE"]
    if truce or peace:
        clauses = []
        if truce:
            clauses.append(f"their war with {_named_list(world, truce)} becomes a truce")
        if peace:
            clauses.append(f"their war with {_named_list(world, peace)} ends in peace")
        parts.append(f"As {lord_name}'s client they fight only {lord_name}'s wars: "
                     + ", ".join(clauses) + ".")
    lapsed = [r["court"] for r in plan["entry"] if r["kind"] == "pact"]
    if lapsed:
        one = len(lapsed) == 1
        parts.append(f"Their {'alliance' if one else 'alliances'} with "
                     f"{_named_list(world, lapsed)} {'lapses' if one else 'lapse'} to a "
                     f"non-aggression pact — a client signs no alliance of its own.")
    broken = [r["court"] for r in plan["entry"] if r["kind"] == "alliance"]
    if broken:
        one = len(broken) == 1
        parts.append(f"Their {'alliance' if one else 'alliances'} with "
                     f"{_named_list(world, broken)} {'is' if one else 'are'} broken — "
                     f"{'it is' if one else 'they are'} at war with {lord_name}.")
    if plan["marshals"]:
        parts.append(f"Their marshals take {nation_adjective(lord)} service: "
                     f"{', '.join(humanize_entity_name(n) for n in plan['marshals'])}.")
    parts.append(f"It is undone only by release — {plural(plan['release_dp'], 'diplomatic point')}, "
                 f"and the court cannot be brought under the yoke again for "
                 f"{plural(plan['release_cooldown'], 'turn')}. Subjugate {court}? (yes / no)")
    return " ".join(parts)


def subjugation_effect_line(world, lord: str, vassal: str, plan: Optional[dict] = None) -> str:
    """S14E-D15: the Cabinet chip's one line - the plan in brief, so the click
    that opens the quote is no surprise: "Puppet at loyalty 20, +25 alarm, the
    war ends, 3 marshals join us - quoted first"."""
    plan = plan or subjugation_plan(world, lord, vassal)
    added = int(plan["threat_after"]) - int(plan["threat_before"])
    bits = [f"{plan['autonomy_name']} at loyalty {int(plan['loyalty'])}",
            f"+{added} alarm" if added > 0 else "alarm already at its height",
            "the war ends"]
    if plan["marshals"]:
        n = len(plan["marshals"])
        bits.append("1 marshal takes our service" if n == 1
                    else f"{n} marshals take our service")
    return ", ".join(bits) + " — quoted first"


def create_vassal_conquest(world, lord: str, vassal: str, garrison_size: int = 0,
                           *, by_treaty: bool = False, skip_pairs=None) -> dict:
    """
    Create a vassal via conquest path.

    Loyalty = 20 + (garrison_size // 5000), capped at 100.
    Threat += 25.
    Autonomy defaults to PUPPET.

    `by_treaty` (GE-V): the court SIGNED a subjugation clause at the peace
    table — the beaten gate is the ratifier's, not this function's. The
    unilateral typed road passes nothing and must find the court beaten
    (`subjugation_refusal`).

    Returns result dict with success/message.
    """
    # IQ-7 review pass 4 (R4-5, R7, September 18, 2026): every sentence
    # RETURNED to the typed road names the courts by display name, with
    # their articles — never the raw tag.
    vd_cap = _court_name(world, vassal, article=True, capitalize=True)
    ld = _court_name(world, lord, article=True)
    # S14E-D15: the gate chain is `conquest_refusal` - the ONE reading the
    # player's quote (`subjugation_plan`) also asks, so the quote is never
    # offered for a conquest the click would refuse (shown == applied).
    gate = conquest_refusal(world, lord, vassal, by_treaty=by_treaty)
    if gate:
        return {"success": False, "message": gate}

    loyalty = conquest_loyalty(garrison_size)

    world.vassals[vassal] = {
        "lord": lord,
        "loyalty": int(loyalty),
        "autonomy": AUTONOMY_PUPPET,
        "path": "conquest",
        "created_turn": int(world.current_turn),
        "tribute_rate": TRIBUTE_RATES[AUTONOMY_PUPPET],
        "carved_from": None,
        "regions": None,
    }
    # Vassalage changes both bloc geometry and the active-nation roster
    # (vassals remain active even at 0 regions).
    world.invalidate_active_nations_cache()

    # Set diplomatic state to VASSAL (R2: centralized setter)
    from backend.game_logic.diplomacy import set_diplomatic_state
    old_state = set_diplomatic_state(world, lord, vassal, "VASSAL", "conquest_vassalization")

    # DD1-5 (DD-1 S7, October 11, 2026): the typed conquest is an EXIT from
    # the war, through the one seam every exit uses — the instance restamped
    # (`cleanup_war_end`), the client pairs that follow the lord's peace
    # moved with it (`follow_the_lord`). This road never reached either: the
    # fuzzer read the instance claiming a subjugated pair "at war" for
    # hundreds of steps. The settlement's ratifier (`by_treaty`) runs both
    # itself once its whole plan has moved, under its own reason.
    if not by_treaty and old_state in ("WAR", "ARMISTICE"):
        from backend.game_logic.diplomacy import cleanup_war_end, follow_the_lord
        cleanup_war_end(world, world._make_diplo_key(lord, vassal), conclude_objectives=True)
        follow_the_lord(world, lord, vassal, "PEACE", "conquest_vassalization")

    # Coalition threat: +25 for conquest vassalization (§2a). AI-4a step 5:
    # the conquering lord's own slot, whoever wears the crown.
    if lord:
        from backend.game_logic.coalition import add_threat
        add_threat(world, CONQUEST_THREAT, "conquest_vassalization", target=lord)

    # R48: Reconcile diplomatic conflicts (+ DD1-8: the client's wars follow the lord's)
    _reconcile_vassal_diplomacy(world, lord, vassal, skip_pairs=skip_pairs)

    # Dispatch event (Session 8D)
    from backend.game_logic.dispatch import queue_dispatch_event
    queue_dispatch_event(world, "diplomatic_carved_vassal_created",
                        {"carved_name": vassal, "protector": lord}, "always")

    return {
        "success": True,
        "message": f"{vd_cap} has been subjugated as a {AUTONOMY_NAMES[AUTONOMY_PUPPET]} vassal of {ld} (loyalty: {int(loyalty)}).",
        "vassal_state": world.vassals[vassal].copy(),
    }


def client_leads_its_own_war(vassal: str, other: str, instance) -> bool:
    """PC-F30 (S13e part 4, October 17, 2026): the ONE reading of "the
    client's own war" for the entry / transfer reconcile (DD1-8) and the
    fuzzer's I2 — the client LEADS a side of the instance. The old exemption
    also spared a pair whose OTHER court led the instance, and the 1805 boot
    makes Britain the leader of France's war: Holland, gone over to Russia
    at turn 32, was still at war with Britain — Russia's ally — at turn 38,
    losing Brabant and Flanders, because every pair against the league's
    leader read as "the client's own". A court led AGAINST is the instance's
    defender leader itself, so that case is kept by the same test."""
    leaders = {str((instance or {}).get("attacker_leader") or ""),
               str((instance or {}).get("defender_leader") or "")}
    return str(vassal) in leaders


def _reconcile_vassal_diplomacy(world, lord: str, vassal: str, *,
                                skip_pairs=None) -> None:
    """R48: Reconcile diplomatic conflicts after vassalization.

    - If vassal is at WAR with lord's allies → auto-armistice
    - If vassal is allied with lord's enemies → auto-break to PEACE
    - DD1-8 (DD-1 S7, October 11, 2026): §70.2's rule read on ENTRY — a
      client's war is the lord's war. A court taken as a client keeps the
      wars its lord fights and FOLLOWS him out of the ones he does not: a
      WAR pair against a court the lord is not at war with goes to the
      lord's own footing (a truce where the lord stands in one or is that
      court's ally — the R48 arm above — else peace) through the one exit,
      unless the client or that court LEADS the instance, which is the
      client's own war (the fuzzer's I2 reads the same exemption). The
      rule used to be read only at the lord's treaty roads, so a client
      taken by an AI lord kept wars the lord never fought. `skip_pairs` are
      the settlement's own plan rows, which it resolves under its reason.
    """
    from backend.game_logic.diplomacy import cleanup_war_end, set_diplomatic_state
    skip = set(skip_pairs or ())
    all_nations = world.get_active_nations()  # DLF-11

    for other in all_nations:
        if other == lord or other == vassal:
            continue

        # S14E-D15: the per-court decision is `_vassalage_entry_decision` -
        # the ONE reading the conquest's quote (`subjugation_plan`) also asks.
        decision = _vassalage_entry_decision(world, lord, vassal, other, skip=skip)
        if decision is None:
            continue
        kind, followed = decision
        key = world._make_diplo_key(vassal, other)
        if kind == "war":
            set_diplomatic_state(world, vassal, other, followed, "vassalage_entry")
            if followed == "ARMISTICE":
                world.armistice_cooldowns[key] = 5
            cleanup_war_end(world, key, conclude_objectives=(followed != "ARMISTICE"))
        elif kind == "pact":
            # Session G4: a pact brought into the vassalage lapses to the
            # rung below it — no breach, the court had no choice in it.
            set_diplomatic_state(world, vassal, other, followed, "vassalage_pact_lapse")
        else:
            # Vassal allied with lord's enemy → break to PEACE
            set_diplomatic_state(world, vassal, other, "PEACE", "vassal_reconcile")


def client_follows_lord_footing(lord_state: str) -> str:
    """OCT27-D12(d) (ruled as recommended, S14i): the footing a client's
    war ends on when its lord is not at war with that court — a TRUCE only
    where the lord stands in one; PEACE where the lord is that court's ally
    (an armistice there could expire into war against the lord's own ally
    and be settled the same tick) or at peace with it. Down: a truce for an
    ally too (`'ARMISTICE' if a[0] in ('ARMISTICE', 'DEFENSIVE_ALLIANCE',
    'ALLIANCE') else 'PEACE'`)."""
    return "ARMISTICE" if lord_state == "ARMISTICE" else "PEACE"


def _vassalage_entry_decision(world, lord: str, vassal: str, other: str, *,
                              skip=()):
    """S14E-D15: what vassalage does to the pair (`vassal`, `other`) - the
    body of `_reconcile_vassal_diplomacy`'s per-court test, read-only, so the
    conquest's quote and the conquest itself ask the same question.

    ("war", "PEACE" | "ARMISTICE") - the client's war with `other` ends where
    the lord is not at war with `other` (a truce where the lord stands in one;
    OCT27-D12(d): peace where it is `other`'s ally,
    `client_follows_lord_footing`), unless the client LEADS the instance (its
    own war);
    ("alliance", "PEACE") - the client's alliance with a court the lord is at
    war with is broken;
    ("pact", "NON_AGGRESSION") - session G4: any other defensive alliance or
    alliance the court holds outside its new lord's house lapses to a
    non-aggression pact (`a_pact_lapses_at_the_vassalage`);
    None - nothing moves."""
    from backend.game_logic.settlement_helpers import _find_active_war_instance_for_pair
    lord_state = world.get_diplomatic_state(lord, other)
    vassal_state = world.get_diplomatic_state(vassal, other)
    key = world._make_diplo_key(vassal, other)
    if vassal_state == "WAR" and lord_state != "WAR" and key not in skip:
        instances = getattr(world, "war_instances", {}) or {}
        war_id = _find_active_war_instance_for_pair(world, key)
        instance = instances.get(war_id) if war_id else None
        if client_leads_its_own_war(vassal, other, instance):
            return None  # the client's own war — it leads it
        followed = client_follows_lord_footing(lord_state)   # OCT27-D12(d)
        return ("war", followed)
    if vassal_state in ("DEFENSIVE_ALLIANCE", "ALLIANCE") and lord_state == "WAR":
        return ("alliance", "PEACE")
    if (vassal_state in ("DEFENSIVE_ALLIANCE", "ALLIANCE")
            and a_pact_lapses_at_the_vassalage()
            and world._top_overlord(other) != world._top_overlord(lord)):
        return ("pact", PACT_LAPSES_TO)
    return None


PACT_LAPSES_TO = "NON_AGGRESSION"


def a_pact_lapses_at_the_vassalage() -> bool:
    """Session G4 (DYNAMISM_SPEC.md §7d, November 11, 2026 — the user's
    "decide and do these"): a defensive alliance or an alliance a court
    holds outside its new lord's house LAPSES to a non-aggression pact the
    day it becomes a client or changes lords (the three roads all pass
    `_reconcile_vassal_diplomacy`: the treaty, the conquest, the transfer).
    Session G3 forbade a client to SIGN a pact of its own and left one it
    brought with it standing — the same drag into a war its lord is not in,
    by the back door. No breach is recorded: the court had no choice in it.
    A pact inside the lord's own house is the vassalage itself and stands.
    Down: session G3's tree — only an alliance with the lord's ENEMY breaks."""
    return True


# ═══════════════════════════════════════════════════════
# LOYALTY PROCESSING (advance_turn Step 6)
# ═══════════════════════════════════════════════════════

def recovery_hint_for_grip(grip: int) -> str:
    """VS-1/VS-R one-line reminder of the levers that actually ARREST a
    satellite's drift, grip-aware. Single source for every recovery surface
    (the per-event dispatch line AND Talleyrand's <35 advisory).

    Names ONLY working levers (playtest F1/F1c): the old copy recommended the
    autonomy lever that VS-R itself blunts in the spiral band and a nonexistent
    "large subsidy" action. The garrison lever was dropped by F1c while dead
    code, and RE-ADVERTISED when VP-D1 wired it (July 16, 2026). The land
    grant joined both copies when VS-3 landed (July 16, 2026) — it is the one
    lever the spiral never blunts (spec §2.4-Q3).
      grip >= 30 (healthy): invest and autonomy-up both pay full loyalty; a
        garrison in their capital adds a standing +2; a ceded province binds
        by its worth.
      grip <  30 (spiral):  coin (invest) and concessions (autonomy-up) are
        blunted to 40%; the garrison keeps full value but +2 cannot outrun
        the spiral alone — only CEDING LAND, winning a decisive battle
        (which restores grip), or releasing the vassal actually holds.
    """
    if grip < AUTHORITY_ACCELERATE_BELOW:
        return ("The Emperor's grip is slipping - coin and concessions no "
                "longer hold them. Cede them a province, win a decisive "
                "battle to restore your grip, or release them before they "
                "break away.")
    return ("Invest in them, grant them autonomy, garrison their capital, "
            "or cede them a province to steady them.")


def lord_garrison_present(world, lord: str, capital_name: str) -> bool:
    """VP-D1: is the lord physically garrisoning this vassal capital?

    True when a lord-nation marshal with strength stands in the capital
    (the primary lever — march a corps in and keep it there), OR when the
    lord controls the region and it holds a real garrison
    (`garrison_strength` > 0 — the detachment corner, e.g. a carved vassal
    whose capital the lord retained). The vassal's OWN capital garrison
    never counts: its controller is the vassal, not the lord.

    Single source for process_vassal_loyalty AND the /debug/vassal_loyalty
    breakdown (the F7 desync lesson — the two copies must never diverge).
    """
    region = world.regions.get(capital_name)
    if region is None:
        return False
    for marshal in world.get_marshals_in_region(capital_name):
        if (getattr(marshal, 'nation', '') == lord
                and getattr(marshal, 'strength', 0) > 0
                and not getattr(marshal, 'captured_by', '')):
            # VD-C: the satellite's OWN men under the lord's flag (its
            # contingent, or an assimilated corps of its colours) standing
            # in their own capital are not the lord's garrison — measured,
            # the boot raise mustered Dumonceau at Amsterdam and the +2
            # garrison term lit for a corps Holland itself sent.
            if (A_CLIENTS_OWN_MEN_ARE_NOT_THE_LORDS_GARRISON
                    and getattr(marshal, 'original_nation', None)
                    and getattr(marshal, 'original_nation', None)
                    == getattr(region, 'controller', None)):
                continue
            return True
    if (getattr(region, 'controller', '') == lord
            and getattr(region, 'garrison_strength', 0) > 0):
        return True
    return False


def autonomy_drift(world, vassal_name: str, autonomy: int) -> int:
    """The per-turn autonomy drift — the ONE reading the tick and the
    forecast share. VP-1 (S14b, docs/VP1_DESIGNS_SPEC.md §2.1, A3): a
    Confederation member's DOWNWARD drift is suspended while the Rhine
    construction holds (the Protector's shield)."""
    drift = int(AUTONOMY_DRIFT.get(autonomy, 0))
    if drift < 0:
        from backend.game_logic.imperial_designs import drift_suspended
        if drift_suspended(world, vassal_name):
            return 0
    return drift


def forecast_vassal_loyalty(world, lord: str, vassal_name: str) -> dict:
    """Knowable steady-state next-turn loyalty delta for ONE vassal.

    Mirrors process_vassal_loyalty term for term EXCEPT the battle term
    (step 5), which is transient and unknowable before the turn resolves.
    Single source for the ledger Vassals tab AND the wizard preview trend
    (the F7 lesson: display forecasts that hand-copy the pipeline drift
    apart silently — the old preview trend read autonomy drift alone and
    could show "falling" for a garrisoned, subsidized satellite that was
    actually climbing).
    """
    state = (getattr(world, 'vassals', {}) or {}).get(vassal_name) or {}
    autonomy = state.get("autonomy", AUTONOMY_SATELLITE)
    drift = autonomy_drift(world, vassal_name, autonomy)

    # Step 1b (DY-5): the client dial — the SAME read the tick applies.
    from backend.game_logic.awakening import client_dial as _client_dial
    dial_label, dial_value = _client_dial(world, vassal_name, autonomy)

    # Step 2: the lord's garrison (VP-D1 single-source predicate).
    garrison_present = False
    garrison_bonus = 0
    capital = world.get_nation_capital(vassal_name)
    if capital and lord_garrison_present(world, lord, capital):
        garrison_present = True
        garrison_bonus = GARRISON_LOYALTY_BONUS

    # Step 2b (SR-5r RF-2): the lord's laws — the SAME term the tick applies.
    from backend.game_logic.reforms import satellite_loyalty_terms
    law_terms = satellite_loyalty_terms(world, lord)
    law_bonus = int(sum(v for _n, v in law_terms))

    # Step 3: standing gold-subsidy treaty clauses (+1 per 100g/turn).
    subsidy_bonus = 0
    for treaty in getattr(world, 'active_treaties', {}).values():
        for clause in treaty.get("clauses", []):
            if (clause.get("type") == "gold_per_turn"
                    and clause.get("from") == lord
                    and clause.get("to") == vassal_name):
                subsidy_bonus += int(clause.get("amount", 0)) // 100

    # Step 4: shared enemies.
    shared_enemy_bonus = 0
    for other in world.get_active_nations():
        if other == lord or other == vassal_name:
            continue
        if (world.get_diplomatic_state(lord, other) == "WAR"
                and world.get_diplomatic_state(vassal_name, other) == "WAR"):
            shared_enemy_bonus += 2

    # Step 6: relations with the lord.
    relation = int(world.nation_relations.get(
        world._make_diplo_key(vassal_name, lord), 0) or 0)
    relation_modifier = relation // 20

    # Step 7: the lord's imperial grip (VS-R).
    grip = get_imperial_grip(world, lord)
    grip_drift = authority_vassal_drift(grip)

    forecast = (drift + dial_value + garrison_bonus + law_bonus + subsidy_bonus
                + shared_enemy_bonus + relation_modifier + grip_drift)
    if forecast > 0:
        trend = "rising"
    elif forecast < 0:
        trend = "falling"
    else:
        trend = "stable"

    return {
        "forecast": int(forecast),
        "trend": trend,
        "drift": int(drift),
        # DY-5: the client dial, named — "" / 0 for a quiet people.
        "awakening_label": dial_label,
        "awakening_drift": int(dial_value),
        "garrison_present": garrison_present,
        "garrison_bonus": int(garrison_bonus),
        # SR-5r RF-2 (T8): the lord's laws, each named — [law, +loyalty].
        "law_bonus": int(law_bonus),
        "law_terms": [[n, int(v)] for n, v in law_terms],
        "subsidy_bonus": int(subsidy_bonus),
        "shared_enemy_bonus": int(shared_enemy_bonus),
        "relation_modifier": int(relation_modifier),
        "grip": int(grip),
        "grip_drift": int(grip_drift),
        "capital": str(capital or ""),
    }


def process_vassal_loyalty(world) -> List[dict]:
    """
    Process all vassal loyalty modifiers per turn.

    Modifiers:
    - Autonomy drift: PUPPET -4, SATELLITE -2, AUTONOMOUS +1
    - Lord's garrison in the vassal capital: flat +2, presence-based
      (VP-D1 wired July 16, 2026 — see lord_garrison_present)
    - Gold investment treaty: +1 per 100g/turn from active treaty clause
    - Shared enemy: +2 per shared war (lord and vassal both at WAR with same)
    - Lord winning battles: +1 per battle won this turn (max +3)
    - Lord losing battles: -2 per battle lost this turn (max -6)
    - Relation modifier: nation_relation(vassal, lord) // 20
    - (VS-R) Emperor's faltering grip: -2 when the lord's imperial grip < 30

    Returns list of event dicts for dispatch.
    """
    events = []
    # VS-R: imperial grip is per-LORD; memoize so multiple satellites of the
    # same lord don't recompute it (GR8 — no repeated per-region scans).
    grip_by_lord: dict = {}
    # SR-5r RF-2: the lord's `satellite_loyalty` laws, per lord, the SAME
    # reader the forecast quotes.
    from backend.game_logic.reforms import satellite_loyalty_terms
    laws_by_lord: dict = {}
    # SF5-RV11 (the Step 5 quick check): the IQ7-X3 memory follows the ROW.
    # A court that is no satellite has no downturn to remember — released,
    # rebelled, broken or conquered, its spent mark is dropped here, so a
    # court re-vassalized later has its first fall announced (measured: the
    # mark survived a release and re-vassalization, and the 70 -> 68 fall
    # rode silent). A transfer re-arms it at `transfer_vassal`.
    if THE_HINT_MEMORY_FOLLOWS_THE_ROW:
        _spent_marks = getattr(world, "vassal_hint_spent", None)
        if _spent_marks:
            world.vassal_hint_spent = [
                v for v in _spent_marks if v in (world.vassals or {})]

    for vassal_name, state in list(world.vassals.items()):
        lord = state["lord"]
        old_loyalty = state["loyalty"]
        delta = 0
        # W6-3 §5.4 (R132's 80/20): track each modifier's contribution so
        # the event can NAME its dominant causes ("puppet resentment, the
        # lord's defeats") instead of a bare delta.
        contributions: dict = {}

        def _contribute(label: str, value: int):
            nonlocal delta
            if value:
                delta += value
                contributions[label] = contributions.get(label, 0) + value

        # 1. Autonomy drift
        autonomy = state.get("autonomy", AUTONOMY_SATELLITE)
        drift = autonomy_drift(world, vassal_name, autonomy)
        drift_label = ("puppet resentment" if autonomy == AUTONOMY_PUPPET
                       else "satellite drift" if autonomy == AUTONOMY_SATELLITE
                       else "autonomous confidence")
        _contribute(drift_label, drift)

        # 1b. (DY-5, DYNAMISM_SPEC.md §5 — the client dial, the tiger ridden)
        # A client whose people are awakened: −2 a turn at autonomy ≤ 1, +1
        # at autonomy ≥ 2 — the ONE read the forecast and the debug
        # breakdown share (`awakening.client_dial`); 0 for a quiet people,
        # so a satellite whose people sleep ticks byte-identically.
        from backend.game_logic.awakening import client_dial as _client_dial
        _dial_label, _dial_value = _client_dial(world, vassal_name, autonomy)
        if _dial_label:
            _contribute(_dial_label, _dial_value)

        # 2. The lord's garrison in the vassal capital (VP-D1 — WIRED July 16,
        # 2026; replaces the dead `garrison_troops` formula that nothing in
        # production ever assigned). Presence-based: a lord-nation corps
        # standing in the capital, or a lord-controlled capital holding a real
        # garrison. Flat +2 — full value even in the VS-R spiral band (a deed,
        # not a cheap one-shot; see GARRISON_LOYALTY_BONUS).
        vassal_capital = world.get_nation_capital(vassal_name)
        if vassal_capital and lord_garrison_present(world, lord, vassal_capital):
            _contribute("the garrison's presence", GARRISON_LOYALTY_BONUS)

        # 2b. (SR-5r RF-2) The lord's laws — every client of the lord, at full
        # value (a standing act of state, like the garrison: not reduced by
        # the grip). Named by the law, so the event names its cause (T8).
        if lord not in laws_by_lord:
            laws_by_lord[lord] = satellite_loyalty_terms(world, lord)
        for law_name, law_value in laws_by_lord[lord]:
            _contribute(law_name, law_value)

        # 3. Gold investment from treaty clauses
        for pair_key, treaty in getattr(world, 'active_treaties', {}).items():
            for clause in treaty.get("clauses", []):
                if (clause.get("type") == "gold_per_turn"
                        and clause.get("from") == lord
                        and clause.get("to") == vassal_name):
                    gold_amount = clause.get("amount", 0)
                    _contribute("subsidies", int(gold_amount) // 100)

        # 4. Shared enemy bonus
        all_nations = world.get_active_nations()  # DLF-11
        shared_wars = 0
        for other_nation in all_nations:
            if other_nation == lord or other_nation == vassal_name:
                continue
            lord_state = world.get_diplomatic_state(lord, other_nation)
            vassal_state_diplo = world.get_diplomatic_state(vassal_name, other_nation)
            if lord_state == "WAR" and vassal_state_diplo == "WAR":
                shared_wars += 1
        _contribute("a common enemy", shared_wars * 2)

        # 5. Lord winning/losing battles this turn
        battles = getattr(world, 'battles_this_turn', [])
        wins = 0
        losses = 0
        for battle in battles:
            attacker_name = battle.get("attacker", "")
            defender_name = battle.get("defender", "")
            result = battle.get("result", "")
            attacker_marshal = world.get_marshal(attacker_name)
            defender_marshal = world.get_marshal(defender_name)
            atk_nation = getattr(attacker_marshal, 'nation', '') if attacker_marshal else ''
            def_nation = getattr(defender_marshal, 'nation', '') if defender_marshal else ''
            # Lord involved?
            if atk_nation != lord and def_nation != lord:
                continue
            # Lord won?
            if "attacker" in result.lower() and "victory" in result.lower():
                winner_nation = atk_nation
            elif "defender" in result.lower() and "victory" in result.lower():
                winner_nation = def_nation
            else:
                continue
            if winner_nation == lord:
                wins += 1
            else:
                losses += 1
        # Row FUN, FUN-5 (FUN5-33): plain words — the line is the lord's own
        # (its dispatch is the only one that keeps it: `nation` = the lord).
        _contribute("our victories", min(wins, 3))       # +1 per win, max +3
        _contribute("our defeats", -min(losses, 3) * 2)  # -2 per loss, max -6

        # 5b. (VD-C, VASSAL_DEEPENING_SPEC.md §9.1 R5/R6) The satellite's
        # contingent: one point per 500 of its dead since the last tick
        # (capped), and two a turn while its lord holds it from the road
        # home. Both 0 with no contingent serving — `_contribute` skips a 0,
        # so a satellite with no contingent ticks byte-identically.
        from backend.game_logic import contingent as _contingent
        _dead = _contingent.contingent_dead_tick(world, vassal_name)
        _contribute("the contingent's dead", -min(
            _contingent.CONTINGENT_DEAD_LOYALTY_CAP,
            _dead // _contingent.CONTINGENT_DEAD_PER_LOYALTY))
        if _contingent.contingent_kept_from_home(world, vassal_name):
            _contribute("its men kept from home",
                        -_contingent.CONTINGENT_KEPT_LOYALTY)

        # 6. Relation modifier
        diplo_key = world._make_diplo_key(vassal_name, lord)
        relation = world.nation_relations.get(diplo_key, 0)
        # FUN5-33: the same words as the petition's bond line ("its bond
        # with us 0 → −20"), so a reader can join the two lines.
        _contribute("its bond with us", relation // 20)

        # 7. (VS-R) The Emperor's imperial grip. When the lord's grip spirals
        # (< 30), the whole satellite web loosens and only major concessions —
        # or winning battles — arrest it. Boot-dormant: grip >= 30 contributes
        # 0 (byte-identical — _contribute skips zero). Keys off the LORD's grip,
        # not the vassal's loyalty, so it fires symmetrically for enemy lords
        # (GR5). Read-only on authority (one-way coupling; memo Q4).
        if lord not in grip_by_lord:
            grip_by_lord[lord] = get_imperial_grip(world, lord)
        lord_grip = grip_by_lord[lord]
        _contribute("the Emperor's faltering grip", authority_vassal_drift(lord_grip))

        # (VS-2, Combat Overhaul Phase 5) The old "war weariness" offset read
        # get_coalition_loyalty_penalty(vassal_name) — but a lord's own satellite
        # is never a member of a coalition AGAINST that lord, so the term was
        # always 0 (dead code). Deleted: coalition membership is a
        # diplomatic-acceptance concept, not a loyalty-drift one.

        # Apply delta
        new_loyalty = max(LOYALTY_MIN, min(LOYALTY_MAX, old_loyalty + delta))
        state["loyalty"] = int(new_loyalty)
        # N31 (CA9): the loyalty MECHANIC already took the clamped value on
        # the line above — but the event gate, the sign and the printed
        # figure all read the RAW delta, so a vassal already at the 100
        # ceiling reported "loyalty 100 (+2)" every turn. All three French
        # vassals boot at 100, so it fired from turn 1 and four times in
        # the played campaign. `applied_delta` is what actually happened.
        applied_delta = int(new_loyalty) - int(old_loyalty)

        # Generate event if significant change.
        # VS-1 (Combat Overhaul Phase 5): the gate was abs(delta) >= 3, which
        # HID the steady satellite bleed (-2/turn) until it crossed 20 — the
        # player never saw a healthy-band vassal slipping, nor learned the
        # levers to arrest it. Lowered to >= 2 so a bare satellite's drift
        # surfaces every turn, and a recovery hint teaches the fix.
        if abs(applied_delta) >= 2 or new_loyalty <= 20:
            # W6-3 §5.4: name the top same-sign contributors (max 2) so the
            # dispatch/log line reads "Switzerland 84 (−8): puppet
            # resentment, the lord's defeats".
            sign = 1 if applied_delta >= 0 else -1
            dominant = sorted(
                ((label, value) for label, value in contributions.items()
                 if value * sign > 0),
                key=lambda kv: abs(kv[1]), reverse=True,
            )[:2]
            reason = ", ".join(label for label, _ in dominant)
            causes = [[label, int(value)] for label, value in dominant]
            delta_str = (f"+{applied_delta}" if applied_delta >= 0
                         else str(applied_delta))

            # VS-1 "teach it": a vassal slipping while still in the healthy
            # band (>= 40) gets a one-line reminder of the arresting levers, so
            # the recovery loop is discoverable BEFORE the crisis popup at <=
            # 10. Grip-aware via the single-source helper (playtest F1: the old
            # copy named a blunted lever + a nonexistent "subsidy" + the dead
            # "garrison their capital"). VP-D1 re-wired the garrison and VS-3
            # added the land grant (both July 16, 2026).
            recovery_hint = ""
            if delta < 0 and new_loyalty >= 40:
                if THE_HINT_RIDES_THE_TURN:
                    # IQ7-X3: once per downturn, not once per tick — the
                    # first emitted fall after a tick that did not fall
                    # (`world.vassal_hint_spent`, re-armed below), and every
                    # FA-S17-D8 crossing tick (the 60 line; the 35 line
                    # lands under the hint's own >= 40 gate).
                    _crossing_now = (int(old_loyalty) >= CONTRIBUTION_LOYAL_MIN
                                     > int(new_loyalty))
                    _spent = getattr(world, "vassal_hint_spent", None)
                    if _spent is None:
                        _spent = []
                        world.vassal_hint_spent = _spent
                    if vassal_name not in _spent or _crossing_now:
                        recovery_hint = recovery_hint_for_grip(lord_grip)
                        if vassal_name not in _spent:
                            _spent.append(vassal_name)
                else:
                    recovery_hint = recovery_hint_for_grip(lord_grip)

            # FA-S17-D8 (Phase 4): the CROSSING, once per band. Derived from
            # the VS-4 single source, so shown is exactly what is applied.
            crossing = tier_crossing_line(vassal_name, int(old_loyalty),
                                          int(new_loyalty), world=world,
                                          lord=lord,
                                          remedy_present=bool(recovery_hint))

            events.append({
                "type": "vassal_loyalty",
                "vassal": vassal_name,
                "lord": lord,
                # `nation` keys the dispatch relevance filter: the LORD's
                # dispatch is the one that cares about this vassal's drift.
                "nation": lord,
                "old_loyalty": int(old_loyalty),
                "new_loyalty": int(new_loyalty),
                "delta": int(applied_delta),
                "reason": reason,
                # FUN5-33: each named cause and its size (display-only)
                "causes": causes,
                "recovery_hint": recovery_hint,
                # FA-S17-D8: display-only; the tier itself is derived.
                "tier_crossing": crossing,
                "contribution_tier": vassal_military_contribution(
                    world, vassal_name),          # VS-4 single source
                "message": (
                    f"{vassal_name} loyalty {int(new_loyalty)} ({delta_str})"
                    + (f": {loyalty_causes_words(causes, applied_delta)}" if reason else "")
                    + (f" — {recovery_hint}" if recovery_hint else "")
                    + (f" {crossing}" if crossing else "")
                ),
            })

        # IQ7-X3: a tick that did not fall re-arms the hint for the next
        # downturn (a rise or a standstill — the ceiling's 0 included, so
        # the first fall from 100 is announced). The memory lives OFF the
        # row (`world.vassal_hint_spent`): VS-R's Q6 guardrail — the loyalty
        # pass stamps no key on a vassal row — is pinned twice.
        if THE_HINT_RIDES_THE_TURN and applied_delta >= 0:
            _spent_now = getattr(world, "vassal_hint_spent", None) or []
            if vassal_name in _spent_now:
                _spent_now.remove(vassal_name)

        # Dispatch events for vassal unrest (Session 8D)
        if lord == getattr(world, 'player_nation', 'France'):
            from backend.game_logic.dispatch import queue_dispatch_event
            if new_loyalty < 40 and new_loyalty > 10:
                # FA-65: the remedy, on the beat that already fires in
                # this band.
                #
                # The per-tick `recovery_hint` is gated `>= 40`, so both
                # PASSIVE surfaces go silent between 11 and 39 —
                # measured, "Switzerland loyalty 39 (-2): satellite
                # drift" with no remedy, while the AI bribe window opens
                # at 35. ⚠ The row says 35-39 is a full dead zone and
                # that is REFUTED: a THIRD producer, the diplomatic
                # ledger, carries the hint with the INVERSE gate
                # (`< 40`). So the remedy exists — on a tab the player
                # must open — and what is missing is any word of it on
                # the surface that comes to him.
                #
                # ⚠ The gate is NOT touched. Dropping the `>= 40` clause,
                # as filed, fires the hint at ANY loyalty — including 8,
                # the same turn the CRITICAL rebellion notification
                # fires — duplicates the ledger sentence verbatim, and
                # reds a standing pin that asserts silence at 30. The two
                # bands already partition cleanly; this fills the lower
                # one on its own beat.
                queue_dispatch_event(
                    world, "diplomatic_vassal_unrest",
                    {"nation": vassal_name,
                     "loyalty": int(new_loyalty),
                     "recovery_hint": recovery_hint_for_grip(
                         get_imperial_grip(world, lord))},
                    "player_vassal")

        # Notification + popup: rebellion imminent (Session 8C)
        if new_loyalty <= 10 and lord == getattr(world, 'player_nation', 'France'):
            from backend.notifications import (
                create_notification, NotificationPriority, VASSAL_REBELLION_IMMINENT,
            )
            # IQ-7 R7 fix in passing: the tray named the raw tag.
            world.notifications.add(create_notification(
                VASSAL_REBELLION_IMMINENT,
                NotificationPriority.HIGH,
                f"{display_nation(vassal_name)} Critical!",
                f"{display_nation(vassal_name)} loyalty critical "
                f"({int(new_loyalty)}) — rebellion imminent.",
                int(world.current_turn),
                # WO-32 (SR-2c): the row names its vassal, so a decision
                # about ONE satellite dismisses ONE row.
                details={"vassal": vassal_name},
            ))
            # V2-90: Append to popup list instead of overwriting (multiple vassals)
            #
            # FA-N5 / FA-N37: the popup and the dialogue that answers it are
            # two separate dicts, and only the dialogue was ever given an
            # identity — `DialogueManager.push` stamps `dialogue_id`, the
            # hand-built popup got nothing. So the client rendered a modal it
            # could not name, answered with a bare verb, and the W6-0 guard
            # (which is gated on `dialogue_id is not None`) had nothing to
            # bind. Measured on the shipped 1805 boot: with Prussia's letter
            # holding the dialogue slot, clicking **Accept Risk** on the
            # *Holland* rebellion modal signed **PEACE -> NON_AGGRESSION with
            # Prussia** — `accept_vassal_rebellion` reaches the resolver's
            # label-containment arm, where the option label "Accept" is a
            # substring of it.
            #
            # The dialogue is therefore pushed FIRST and its identity copied
            # onto the popup, so the two travel together from here on.
            # IQ-7 R3: the Garrison option says what its handler DOES —
            # `garrison_vassal_rebellion` charges 2 AP and adds +10 loyalty
            # once, and no corps moves. The standing +2/turn (VP-D1) comes
            # only from a corps actually standing in the capital, which the
            # old copy let the player mistake this button for. Copy only:
            # labels and action ids are unchanged (FA-N5 / FA-N37 routing).
            # Review [21]: ONE writer (`garrison_option_copy`) that branches
            # on whether a corps ALREADY stands in the capital — "station
            # one" was false in Milan, where Massena stands at boot. The
            # handler's result and its refusal read the same voice
            # (`garrison_result_line` / `garrison_refusal_line`).
            _garrison_copy = garrison_option_copy(world, vassal_name, lord)
            # WO-32 (SR-2c): ONE builder — the handler re-seats the same
            # modal, rebuilt from the dialogue, when an arm is refused.
            rebellion_popup = build_rebellion_popup(
                world, vassal_name, int(new_loyalty), lord=lord,
                garrison_copy=_garrison_copy)
            # V2-89 → R12C: push() auto-queues if another dialogue is active
            rebellion_dialogue = {
                "type": "vassal_rebellion_imminent",
                "target_nation": vassal_name,
                "talleyrand_text": (
                    f"Sire, {vassal_name} teeters on the brink of rebellion! "
                    f"Their loyalty stands at {int(new_loyalty)} — action is required."
                ),
                "options": [
                    {
                        "label": "Invest",
                        "description": "1 DP + 200g → Loyalty +10.",
                        "action": "invest_vassal_rebellion",
                    },
                    {
                        "label": "Garrison",
                        "description": _garrison_copy,
                        "action": "garrison_vassal_rebellion",
                    },
                    {
                        "label": "Accept Risk",
                        "description": "Let events unfold. Rebellion if loyalty reaches 0.",
                        "action": "accept_vassal_rebellion",
                    },
                ],
                "context": {"vassal_name": vassal_name, "loyalty": int(new_loyalty)},
                "turn_created": int(world.current_turn),
                "blocking": True,
            }
            world.dialogue_manager.push(rebellion_dialogue)
            # FA-N5: the popup now carries the identity of the dialogue that
            # answers it, so the client can name what it is answering and the
            # W6-0 stale-dialogue guard can refuse an answer aimed elsewhere.
            rebellion_popup["dialogue_id"] = rebellion_dialogue.get("dialogue_id")
            world.vassal_rebellion_imminent_popups.append(rebellion_popup)
            # Dispatch event (Session 8D)
            from backend.game_logic.dispatch import queue_dispatch_event as _qde_vassal
            _qde_vassal(world, "diplomatic_vassal_rebellion_imminent",
                        {"nation": vassal_name}, "player_vassal")

    # Notification: defection cascade — multiple vassals low (Session 8C)
    low_vassals = [
        v for v, s in world.vassals.items()
        if s.get("loyalty", 100) < 25
        and s.get("lord") == getattr(world, 'player_nation', 'France')
    ]
    if len(low_vassals) >= 2:
        from backend.notifications import (
            create_notification, NotificationPriority, DEFECTION_CASCADE,
        )
        world.notifications.add(create_notification(
            DEFECTION_CASCADE,
            NotificationPriority.HIGH,
            "Empire Trembles",
            "Multiple vassals are wavering — the empire trembles.",
            int(world.current_turn),
        ))
        # Dispatch event (Session 8D)
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(world, "diplomatic_defection_cascade", {}, "always")

    return events


# ═══════════════════════════════════════════════════════
# REBELLION CHECK (advance_turn Step 7)
# ═══════════════════════════════════════════════════════

# FA slice 11: every break is briefed truthfully (the pre-slice briefing
# said "ceased to exist" on every break, wrote no log row, had no per-exit
# copy).

# The three ways a satellite stops being one, and what the player is told.
_VASSAL_BREAK_TEMPLATE = {
    "vassal_rebellion": "diplomatic_vassal_rebellion",
    "vassal_rebellion_armistice": "diplomatic_vassal_broke_free_armistice",
    "vassal_rebellion_independent": "diplomatic_vassal_broke_free_peace",
}

# FA-N73 (slice 12): a quiet break still rings the bell (before, the war
# exit alone raised an alert and the two soft exits raised none).

# The two exits that are NOT a declaration of war, and the sentence each is
# owed.  Neither may say "War declared." — the armistice exit's rail line one
# row below says the opposite, and the graceful exit's state is PEACE.
_SOFT_BREAK_BODY = {
    "vassal_rebellion_independent": (
        "{vassal} is no longer our satellite. She stands alone — an "
        "independent power, and no war is declared."),
    "vassal_rebellion_armistice": (
        "{vassal} is no longer our satellite. The armistice holds — no war "
        "is declared."),
}


def record_vassal_break(
    world,
    *,
    vassal: str,
    lord: str,
    exit_path: str,
    cause: str = "",
) -> None:
    """Brief and LOG a satellite breaking free (FA-2 / FA-N74 / FA-38).

    Three defects met at these three exits.

    FA-2: the dispatch's DIPLOMATIC EVENTS rail said *"Switzerland has ceased
    to exist."* while Switzerland stood at Bern at war with France. The false
    line was queued with fog rule `always`; the TRUE line was queued
    `player_vassal`, and `_is_dispatch_event_visible` reads `world.vassals` at
    RENDER time — by which point the row has been deleted. So the truth was
    dropped whichever side of the `del` it sat on: the row's "queued after the
    delete" framing is an ordering bug and it is not one. Visibility is decided
    HERE, at queue time, and it is lord-aware (GR5): the player's own satellite
    is `always`, a foreign lord's is `partial_on_nation`.

    FA-N74: none of the three exits ever wrote to `world.event_log`, so the
    campaign log, `_build_headline`'s window and Le Moniteur could not see a
    rebellion at all. `vassal_broke_free` is one type carrying its `exit`.

    FA-38: with the row logged, `_build_headline` can finally lead with it.

    The graceful-independence exit (`vassal_rebellion_independent`) is the one
    that matters most and the one the filed fix would have missed: it
    `continue`s before the notification the fix named, and on the shipped 1805
    board it is the exit BOTH big satellites take, because they cascade-joined
    France's war and hit the war-instance side conflict.
    """
    # GE-3 §2.5: a satellite breaking free during the Congress breaks the
    # hold — latched here, ahead of the briefing, so every exit counts
    # whatever the rail says (dormant when no Congress sits).
    from backend.game_logic.congress import note_rebellion as _congress_rebellion
    _congress_rebellion(world, vassal, lord)
    from backend.game_logic.dispatch import queue_dispatch_event

    player = str(getattr(world, "player_nation", "") or "")
    template = _VASSAL_BREAK_TEMPLATE.get(exit_path)
    if template:
        queue_dispatch_event(
            world,
            template,
            # DY-5: the cause rides the line (the formatter appends the
            # people's sentence when it is the Awakening's)
            {"nation": vassal, "lord": lord, "cause": str(cause or "")},
            "always" if lord == player else "partial_on_nation",
        )
    row = {
        "type": "vassal_broke_free",
        "vassal": vassal,
        "lord": lord,
        "exit": exit_path,
        "turn": int(getattr(world, "current_turn", 0)),
    }
    if cause:
        row["cause"] = str(cause)   # DY-5: an awakened client's break names it
    world.log_event(row)

    # FA-N73 (slice 12): the last of the row's five.  The slice-11 review
    # round gave all three exits the mechanical tail and the dispatch rail
    # line; what the two SOFT exits still had was no persistent tray alert,
    # while the war exit raised a CRITICAL one — so the exit BOTH big French
    # satellites take on the 1805 board left an empire smaller by a nation
    # with nothing standing on the rail afterwards.
    #
    # Deliberately not a bare fall-through to the war exit's notification,
    # which the row asked for: its body is "…has rebelled against France!
    # War declared.", and measured on both soft exits the state is
    # VASSAL→PEACE or ARMISTICE→ARMISTICE.  That copy would re-open the
    # contradiction slice 11 closed — a CRITICAL banner announcing a war one
    # row above a rail line saying no war was declared.  HIGH, not CRITICAL:
    # a satellite walking out is grave, and it is not a crisis.
    if exit_path not in _SOFT_BREAK_BODY or lord != player:
        # Lord-gated exactly like the war exit's own notification — the
        # slice-11 round closed a rail banner about somebody else's
        # satellite, and a foreign lord's break still reaches the player
        # through the dispatch line above, which IS fog-gated.
        return
    from backend.notifications import (
        create_notification as _cr_notif,
        NotificationPriority as _NP,
        VASSAL_REBELLION as _VR_CONST,
    )
    # PC-9: the collector dedupes on (type, headline, SUBJECT), and
    # `_SUBJECT_KEYS` reads `details`. Without it the subject is empty,
    # so two satellites breaking free in one turn collapse into one row
    # and no consumer can read which court it is about. Slice-12 review.
    # IQ-7 R7 fix in passing: the prose names the court, `details` keeps the
    # raw keys the PC-9 dedupe reads.
    world.notifications.add(_cr_notif(
        _VR_CONST,
        _NP.HIGH,
        f"{display_nation(vassal)} breaks free",
        _SOFT_BREAK_BODY[exit_path].format(vassal=display_nation(vassal),
                                           lord=display_nation(lord)),
        int(getattr(world, "current_turn", 0)),
        details={"vassal": vassal, "lord": lord,
                 "exit": exit_path},
    ))


# Slice-11 review round: every break completes itself (the round's pre-review
# behaviour — the armistice exit's bare `continue`, and the graceful exit's
# long-standing one — dropped the mechanical tail).


# FA-S17-6 (slice 17, Phase 3, September 11 2026): every exit a
# rebellion takes retires the "rebellion imminent" question. Only
# `transfer_vassal` and `release_vassal` purged it; the WAR, independent and
# armistice exits of `check_vassal_rebellion` left it standing — delivered
# the turn AFTER "Switzerland has rebelled", answering "rebellion will
# follow", and, as the current dialogue, refusing the letter-book and a
# settlement offer for 2-5 turns ("A satellite on the edge of revolt still
# awaits your word"). Measured on 9 of 17 ambient/tyrant/emperor boards.


def _retire_rebellion_question(world, vassal_name: str) -> None:
    """Purge the standing `vassal_rebellion_imminent` popup(s) and dialogue
    for `vassal_name` — the one purge `transfer_vassal` always did."""
    if getattr(world, 'vassal_rebellion_imminent_popup', None):
        if world.vassal_rebellion_imminent_popup.get("nation", "") == vassal_name:
            world.vassal_rebellion_imminent_popup = None
    if hasattr(world, 'vassal_rebellion_imminent_popups'):
        world.vassal_rebellion_imminent_popups = [
            p for p in world.vassal_rebellion_imminent_popups
            if p.get("nation") != vassal_name
        ]
    world.dialogue_manager.remove_matching(
        lambda d: (d.get("type") == "vassal_rebellion_imminent"
                   and d.get("context", {}).get("vassal_name") == vassal_name)
    )


def complete_vassal_break(world, vassal_name: str, lord: str) -> None:
    """The four things that are TRUE of a satellite leaving, however it left.

    Slice-11 review round. FA-2 gave the armistice exit an early `continue` so
    it would stop falling through to the war tail's "War declared." copy — and
    took four MECHANICAL effects with it, which the comment did not name and
    the record did not disclose. Three review lenses found it independently.
    Measured on the shipped board, armistice exit, lever on vs off:

        marshal returned to the freed nation   False  /  True
        a sibling satellite's loyalty          100    /  90
        relation with the freed court            0    /  -50
        the lord's coalition threat              70   /  60

    The GRACEFUL-INDEPENDENCE exit has had the same gap since long before this
    slice — its own `continue` predates it, and the slice did not touch that
    branch — which matters, because that is the exit BOTH big satellites take
    on the 1805 board. Measured there too: the marshal is not returned, the
    siblings do not notice, the relation does not move. So all three exits
    call this now.

    What is NOT here, deliberately: the CRITICAL "War declared." notification
    and the `vassal_rebellion` event (both false outside the war exit), and
    the VS-3 granted-province reclaim (documented WAR-only — flipping
    provinces back during a respected armistice would itself be a violation).
    """
    # VD-C: a serving contingent walks out of its lord's lines with its men
    # (the record is read off its own store — the row is already gone on
    # the rebellion exit); the loop below hands the marshal to his flag.
    from backend.game_logic.contingent import on_break as _contingent_break
    _contingent_break(world, vassal_name, lord)
    # The freed nation's own corps come home.
    for marshal in list(world.marshals.values()):
        if (getattr(marshal, 'original_nation', None) == vassal_name
                and getattr(marshal, 'nation', '') == lord):
            _set_nation(world, marshal, vassal_name)
            marshal.original_nation = None
            marshal.trust = Trust()
            if hasattr(marshal, 'relationship_with_lord'):
                delattr(marshal, 'relationship_with_lord')

    # The other satellites are watching.
    for other_vassal, other_state in world.vassals.items():
        if other_state["lord"] == lord:
            other_state["loyalty"] = max(
                LOYALTY_MIN, other_state["loyalty"] - 10)

    # AI-4a step 5: a shrinking empire scares Europe less.
    if lord:
        from backend.game_logic.coalition import reduce_threat
        reduce_threat(world, 10, "vassal_rebellion", target=lord)

    # S14E-X37: -50 with the freed court drags a live mission's pair; booked.
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    modify_relation_booked(world, lord, vassal_name, -50,
                           "vassal_rebellion", lord, vassal_name)


def check_vassal_rebellion(world) -> List[dict]:
    """
    Check for vassal rebellions. Loyalty=0 triggers rebellion.

    Effects:
    - Set diplomatic state to WAR
    - Transfer vassal marshals back to vassal nation
    - Cascade: all other vassals -10 loyalty
    - Threat -10, relation -50

    Returns list of event dicts.
    """
    events = []
    rebellions = []

    for vassal_name, state in list(world.vassals.items()):
        if state["loyalty"] <= 0:
            rebellions.append(vassal_name)

    for vassal_name in rebellions:
        lord = world.vassals[vassal_name]["lord"]
        # VS-3 reclaim: read the granted-province provenance BEFORE deleting
        # the vassal row (Golden Rule 4 — get the value, use it, THEN clear).
        # Applied only on the WAR branch below: an armistice-respected or
        # graceful-independence break KEEPS the land (flipping provinces back
        # during a respected armistice would itself be a treaty violation).
        granted_regions = list(
            world.vassals[vassal_name].get("granted_regions") or [])
        # DY-5 (DYNAMISM_SPEC.md §5): the rebellion's cause, read before the
        # row goes — an awakened client's break NAMES the Awakening on every
        # exit (the log row, the dispatch line, the one-liner).
        from backend.game_logic.awakening import rebellion_cause as _rebellion_cause
        break_cause = _rebellion_cause(world, vassal_name)
        # Session G4: the cause decides a marshal king's fate — driven out
        # by his people he comes home; else he keeps his crown (every exit).
        from backend.game_logic.crowns import king_at_the_rebellion as _king_at_the_rebellion
        _king_at_the_rebellion(world, vassal_name, lord, break_cause)

        # FA-2 (slice 11): the "{carved_name} has ceased to exist." line that
        # stood here was FALSE on every exit — the satellite is breaking free,
        # not being dissolved — and it was the only dispatch trace the player
        # got, because the true line was dropped at render time. Each exit now
        # briefs itself through `record_vassal_break`.

        # Remove vassal state
        del world.vassals[vassal_name]
        world.invalidate_active_nations_cache()

        # Set diplomatic state to WAR (FINAL-2: respect armistice — skip if in ceasefire)
        diplo_key = world._make_diplo_key(lord, vassal_name)
        current_state = world.diplomatic_states.get(diplo_key, "PEACE")
        if current_state == "ARMISTICE":
            # Vassal becomes independent but armistice is respected — no war declaration
            events.append({
                "type": "vassal_rebellion_armistice",
                "vassal": vassal_name,
                "lord": lord,
                "message": f"{vassal_name} breaks free but the armistice holds — no war declared."
            })
            record_vassal_break(
                world, vassal=vassal_name, lord=lord,
                exit_path="vassal_rebellion_armistice", cause=break_cause)
            # FA-2 rider (cross-row 2 of the reproduction): this exit used to
            # fall THROUGH to the shared tail, which appended the WAR copy
            # ("War declared.") and raised the CRITICAL "has rebelled against
            # France! War declared." notification — while the state stayed
            # ARMISTICE. The armistice exit ends here, like its two siblings.
            # The four mechanical effects belong INSIDE this
            # gate: the war tail below applies them itself, and a
            # call out here would double them (measured: sibling
            # loyalty -20, relation -100).
            complete_vassal_break(world, vassal_name, lord)
            _retire_rebellion_question(world, vassal_name)  # FA-S17-6
            continue
        else:
            from backend.game_logic.diplomacy import (
                _process_war_cascade,
                set_diplomatic_state,
            )
            from backend.game_logic.settlement_helpers import (
                CascadeContext,
                ensure_war_instance_for_pair,
            )

            # Slice A2 §7.2 "Direct WAR-entry rule": the vassal-rebellion
            # seam must allocate / reuse a war_instance BEFORE mutating
            # diplomatic_states, then thread the allocated war_id through
            # the cascade so allied joins attach to the same political
            # conflict as the rebellion.
            war_instance_result = ensure_war_instance_for_pair(
                world,
                vassal_name,
                lord,
                entry_path="vassal_rebellion",
                reason="check_vassal_rebellion",
            )
            if war_instance_result.get("ok"):
                set_diplomatic_state(world, vassal_name, lord, "WAR", "vassal_rebellion")

                cascade_ctx = CascadeContext(
                    war_id=war_instance_result["war_id"],
                    root_aggressor=vassal_name,
                    war_entry_entries=[],
                )
                # S14E-X112: the cascade's -20s drag a mission's pair too; the
                # books name the rebellion that set the allies marching.
                from backend.game_logic.diplomatic_dialogue import (
                    mission_pair_snapshot, note_mission_shock)
                _mission_pair_before = mission_pair_snapshot(world)
                cascade_events = _process_war_cascade(
                    world,
                    vassal_name,
                    lord,
                    ctx=cascade_ctx,
                )
                note_mission_shock(world, _mission_pair_before, "vassal_rebellion",
                                   lord, vassal_name)
                events.extend(cascade_events)

                # VS-3 reclaim-on-rebellion: granted provinces are the first
                # to flip back when the vassal turns on its lord (WAR branch
                # only — see the provenance read above).
                reclaimed = []
                for granted_name in granted_regions:
                    granted_region = world.regions.get(granted_name)
                    if (granted_region is not None
                            and getattr(granted_region, 'controller', '') == vassal_name):
                        granted_region.controller = lord
                        reclaimed.append(granted_name)
                if reclaimed:
                    world.invalidate_active_nations_cache()
                    events.append({
                        "type": "vassal_grant_reclaimed",
                        "vassal": vassal_name,
                        "lord": lord,
                        "regions": reclaimed,
                        "message": (
                            f"{lord} reclaims the granted province"
                            f"{'s' if len(reclaimed) > 1 else ''} "
                            f"{', '.join(reclaimed)} from the rebel {vassal_name}."
                        ),
                    })
            else:
                # F8b (playtest): the vassal was already removed from
                # world.vassals (above), so simply `continue`-ing here left the
                # France|vassal diplomatic_state stuck at VASSAL — a permanent
                # orphan (unattackable, never at war, never loyalty-processed).
                # Reproduced live: a co-belligerent satellite (KoI, sharing
                # France's war vs Austria) hit a war-instance side-conflict and
                # orphaned while still holding all its territory. Resolve it as
                # GRACEFUL INDEPENDENCE — the satellite breaks free as a neutral
                # rather than declaring war (the "switch sides / join the
                # coalition" outcome is the deferred GR9 slice). Clearing the
                # VASSAL relation to PEACE removes the desync AND sidesteps the
                # war-instance conflict entirely (no new war pair needed).
                set_diplomatic_state(
                    world, vassal_name, lord, "PEACE",
                    "vassal_rebellion_independent",
                )
                events.append({
                    "type": "vassal_rebellion_independent",
                    "vassal": vassal_name,
                    "lord": lord,
                    "detail": war_instance_result.get("error"),
                    "message": (
                        f"{vassal_name} breaks free of {lord} and stands alone "
                        f"- an independent power, though no war is declared."
                    ),
                })
                record_vassal_break(
                    world, vassal=vassal_name, lord=lord,
                    exit_path="vassal_rebellion_independent", cause=break_cause)
                # PRE-EXISTING (this `continue` predates slice 11 and the
                # lever does not reach it): this exit dropped the same four
                # mechanical effects, and it is the exit BOTH big satellites
                # take on the 1805 board.
                complete_vassal_break(world, vassal_name, lord)
                _retire_rebellion_question(world, vassal_name)  # FA-S17-6
                continue

        # The four mechanical effects, shared with the other two exits.
        complete_vassal_break(world, vassal_name, lord)
        _retire_rebellion_question(world, vassal_name)  # FA-S17-6

        # Notification: vassal rebellion (Session 8C).
        #
        # Slice-11 review round: gated on the lord being the PLAYER. This was
        # the one surface in the break family left lord-blind, and once the
        # dispatch line and the campaign-log row became lord-aware it
        # CONTRADICTED them: measured, an Austria-lorded Bavaria rebelling
        # raised a CRITICAL alert on France's own rail reading "Bavaria has
        # rebelled against Austria! War declared." — a crisis banner about
        # somebody else's satellite, with no fog gate at all. A foreign
        # lord's rebellion still reaches the player through the dispatch
        # line, which IS fog-gated.
        if (lord == str(getattr(world, "player_nation", "") or "")):
            from backend.notifications import (
                create_notification as _cr_notif, NotificationPriority as _NP,
            )
            from backend.notifications import VASSAL_REBELLION as _VR_CONST
            from backend.game_logic.crowns import rebel_king_words as _rebel_king_words
            # IQ-7 R7 fix in passing: "KingdomOfItaly REBELLED!" named the
            # raw tag while the dispatch line beside it said "Kingdom of
            # Italy". The R7 table, at the producer.
            world.notifications.add(_cr_notif(
                _VR_CONST,
                _NP.HIGH,  # DDB-46: an event
                f"{display_nation(vassal_name)} REBELLED!",
                f"{display_nation(vassal_name)} has rebelled against "
                f"{display_nation(lord)}! War declared."
                + _rebel_king_words(world, vassal_name),
                int(world.current_turn),
            ))

        events.append({
            "type": "vassal_rebellion",
            "vassal": vassal_name,
            "lord": lord,
            "message": f"{vassal_name} has REBELLED! All vassal marshals have returned to {vassal_name}. War declared.",
        })
        record_vassal_break(
            world, vassal=vassal_name, lord=lord,
            exit_path="vassal_rebellion", cause=break_cause)

    return events


# ═══════════════════════════════════════════════════════
# DEFECTION CASCADE (advance_turn Step 5)
# ═══════════════════════════════════════════════════════

def check_defection_cascade(world) -> List[dict]:
    """
    Check for defection cascade: war_score < -30 + loyalty < 50.

    Random roll: random() < (50 - loyalty) / 100
    Fires AT MOST once per war (tracked in world.cascade_triggered).

    Returns list of event dicts.
    """
    events = []
    player = getattr(world, 'player_nation', 'France')
    cascade_triggered = getattr(world, 'cascade_triggered', set())

    for vassal_name, state in list(world.vassals.items()):
        # IQ7-X1 (GR5, VD-C's rider): every lord's satellite answers to its
        # lord's war, not the player's alone. Lever down = the player's.
        lord = state["lord"]
        if not THREATS_WALK_EVERY_LORD and lord != player:
            continue

        loyalty = state["loyalty"]
        if loyalty >= 50:
            continue

        # Check if lord is in a war with war_score < -30
        all_nations = world.get_active_nations()  # DLF-11
        for enemy_nation in all_nations:
            if enemy_nation == lord or enemy_nation == vassal_name:
                continue

            war_state = world.get_diplomatic_state(lord, enemy_nation)
            if war_state != "WAR":
                continue

            from backend.game_logic.diplomacy import get_war_score_for
            war_score = get_war_score_for(world, lord, enemy_nation)

            if war_score >= -30:
                continue

            # Check if cascade already triggered for this war
            diplo_key = world._make_diplo_key(lord, enemy_nation)
            cascade_key = f"{vassal_name}|{diplo_key}"
            if cascade_key in cascade_triggered:
                continue

            # Roll for defection (WS-16: the turn's own draw where a campaign
            # is played; None is the module `random`, as before)
            roll_chance = (50 - loyalty) / 100
            from backend.game_logic import campaign_variance as _cv
            _defect = _cv.temper_rng(world, "defection_cascade", vassal_name, lord,
                                     enemy_nation, saved=False)
            if (_defect if _defect is not None else random).random() < roll_chance:
                cascade_triggered.add(cascade_key)

                # Vassal defects — immediate rebellion (set to 0, triggers rebellion check)
                state["loyalty"] = LOYALTY_MIN

                _cascade = {
                    "type": "vassal_defection_cascade",
                    "vassal": vassal_name,
                    "lord": lord,
                    "war_against": enemy_nation,
                    "loyalty_before": int(loyalty),
                    "loyalty_after": int(state["loyalty"]),
                    "message": f"{vassal_name} is wavering! The war against {enemy_nation} shakes their loyalty.",
                }
                if THE_CASCADE_LINE_KEEPS_THE_FOG:
                    # SF5-RV12 (the Step 5 quick check): once IQ7-X1 walked
                    # every lord, a rival lord's satellite wavering reached
                    # the player's terminal — the event carried no fog key,
                    # so the end-turn filter kept it as a neutral alert.
                    # Stamped with the LORD (the player's own web always
                    # shows) and the satellite's capital (another lord's only
                    # where the player sees it), and the prose speaks names,
                    # not tags.
                    from backend.display_names import display_nation
                    _cascade["nation"] = lord
                    _cascade["location"] = str(
                        world.get_nation_capital(vassal_name) or "")
                    _cascade["message"] = (
                        f"{display_nation(vassal_name)} is wavering! The war "
                        f"against {display_nation(enemy_nation)} shakes their "
                        f"loyalty.")
                events.append(_cascade)

    world.cascade_triggered = cascade_triggered
    # Dispatch: defection cascade summary if any events fired (Session 8D) —
    # the player's own web only (its template names no court: "the empire
    # trembles" read of a rival lord's satellite would be the player's).
    if any(e.get("lord") == player for e in events):
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(world, "diplomatic_defection_cascade", {}, "always")
    return events


# ═══════════════════════════════════════════════════════
# TRIBUTE PROCESSING
# ═══════════════════════════════════════════════════════

def vassal_tribute_owed(world, vassal_name: str) -> int:
    """IQ-7: THE single source for the tribute a vassal owes this turn.

    `tribute_rate` x the vassal's effective regional income, skipping any
    province a hostile army stands on (EC-W1: the lord cannot tithe revenues
    the invader is eating) — and **0 while a relief remission stands**
    (`remission_left > 0`). Four hand-copies of this arithmetic existed
    (process_vassal_tribute, ledger._build_economy, diplomatic_ledger.
    _build_vassals and the diplomacy.py wizard mirror); every one now calls
    here, so shown = applied by construction. Keyed on the row's DATA: a
    remission stored in a save is honoured as stored. Golden Rule 8: rides
    the cached region index.
    """
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    if not row:
        return 0
    if int(row.get("remission_left", 0) or 0) > 0:
        return 0
    tribute_rate = float(row.get("tribute_rate", 0.5))
    # The sum is `_vassal_tributable_income` (IQ-7 review R5 factored it out
    # so the province price's with/without reads the collection's own sum).
    return int(_vassal_tributable_income(world, vassal_name) * tribute_rate)


def process_vassal_tribute(world) -> dict:
    """
    Process vassal tribute payments during income phase.

    Each vassal pays tribute_rate * their regional income to their lord —
    the figure `vassal_tribute_owed` derives (IQ-7: the one source). A vassal
    under a relief remission (`remission_left > 0`) pays nothing this turn;
    the counter is consumed HERE, by the collection it remits, so "N
    collections" is exact whatever the turn ordering, and an applied 0 is
    recorded so the ledger's shown figure is the applied one.
    """
    tribute_events = {}

    for vassal_name, state in world.vassals.items():
        lord = state["lord"]
        applied = getattr(world, "_applied_income_transfers", None)

        # IQ-7 THE RELIEF: a remitted collection moves no gold and counts
        # itself down. Keyed on the row's data.
        remission_left = int(state.get("remission_left", 0) or 0)
        if remission_left > 0:
            state["remission_left"] = int(remission_left - 1)
            if applied is not None:
                bucket = applied.setdefault("vassal_tribute", {})
                bucket[lord] = int(bucket.get(lord, 0))
            continue

        tribute_amount = vassal_tribute_owed(world, vassal_name)
        if tribute_amount <= 0:
            continue

        # Transfer gold
        vassal_gold = world.nation_gold.get(vassal_name, 0)
        actual_tribute = min(tribute_amount, max(0, vassal_gold))
        if actual_tribute > 0:
            # IQ1-2 (3): NOT in `Spent` — this debits the VASSAL's chest, and
            # `Spent` is the player's own purchases. The lord's side is income.
            world.nation_gold[vassal_name] = int(vassal_gold - actual_tribute)
            lord_gold = world.nation_gold.get(lord, 0)
            world.nation_gold[lord] = int(lord_gold + actual_tribute)

            tribute_events[vassal_name] = {
                "amount": int(actual_tribute),
                "lord": lord,
            }

        # Record the APPLIED tribute for the ledger mirror (verify-fleet
        # correction, Aug 2026 health check — a view-time balance re-read
        # is post-debit and understates).
        if applied is not None:
            bucket = applied.setdefault("vassal_tribute", {})
            bucket[lord] = bucket.get(lord, 0) + int(actual_tribute)
            # EA-5 (the economy audit, October 5, 2026 — N2): the vassal's
            # own ledger reads what it PAID (signed −), the lord's what it
            # received — one transfer, both books.
            bucket[vassal_name] = int(bucket.get(vassal_name, 0)) - int(actual_tribute)

    return tribute_events


# ═══════════════════════════════════════════════════════
# INVESTMENT
# ═══════════════════════════════════════════════════════

def _charge_dp(world, nation: str, amount: int) -> dict:
    """Slice-0 (Vassal Depth): charge diplomatic points nation-neutrally.

    The player's DP live on `world.diplomatic_points`; every AI nation's on
    `world.nation_dp[nation]` (the diplomacy.py break-treaty split). Returns
    {"ok": bool, "available": int}; deducts only when affordable.
    """
    player = getattr(world, 'player_nation', 'France')
    if nation == player:
        dp = getattr(world, 'diplomatic_points', 0)
        if dp < amount:
            return {"ok": False, "available": int(dp)}
        world.diplomatic_points = int(dp - amount)
        return {"ok": True, "available": int(dp)}
    nation_dp = getattr(world, 'nation_dp', {})
    dp = nation_dp.get(nation, 0)
    if dp < amount:
        return {"ok": False, "available": int(dp)}
    nation_dp[nation] = int(dp - amount)
    world.nation_dp = nation_dp
    return {"ok": True, "available": int(dp)}


def _dp_held(world, nation: str) -> int:
    """The diplomatic points `nation` holds - `_charge_dp`'s own read, without
    the charge (S14E-X107's quote)."""
    if nation == getattr(world, 'player_nation', 'France'):
        return int(getattr(world, 'diplomatic_points', 0) or 0)
    return int((getattr(world, 'nation_dp', {}) or {}).get(nation, 0) or 0)


def invest_quote_words(world, plan: dict) -> str:
    """S14E-X107: the investment's QUOTE - the price, the diplomatic point, what
    it does to her loyalty, the cooldown and the chest after, every figure the
    charge in `invest_in_vassal` applies (it fills `plan`)."""
    from backend.display_names import plural
    court = _court_name(world, plan["court"], article=True)
    blunted = (" — the Emperor's faltering grip blunts the gesture" if plan["blunted"] else "")
    # S14E-X187: the chest (`instruments.chest_of`) is the figure the gate
    # refuses against; where it is below the coffers the sentence says so
    chest = int(plan['chest'])
    owed = ""
    if chest < int(plan.get('treasury', chest)):
        from backend.game_logic.instruments import FREE_OF_OBLIGATIONS
        owed = FREE_OF_OBLIGATIONS
    return (
        f"Invest in {court}: {int(plan['gold']):,} gold and {plural(plan['dp'], 'diplomatic point')}. "
        f"Her loyalty rises +{int(plan['new']) - int(plan['old'])} ({int(plan['old'])} → {int(plan['new'])}){blunted}, and "
        f"{court} cannot be invested in again for {plural(plan['cooldown'], 'turn')}. "
        f"The treasury holds {chest:,} gold{owed} and would hold "
        f"{chest - int(plan['gold']):,} after. Invest? (yes / no)")


def invest_in_vassal(world, vassal_name: str, actor: str = None, *, quote_only: bool = False) -> dict:
    """
    Invest in vassal: 1 DP + 200g → +10 loyalty.

    Requires:
    - Vassal exists
    - The acting nation IS the vassal's lord (Slice 0: nation-neutral — an
      AI lord invests through this same function, spending its own
      nation_dp/nation_gold; GR5)
    - Lord has DP available
    - Lord has 200+ gold
    - Not on cooldown (3 turns)

    Returns result dict.
    """
    # IQ-7 review pass 4 (R4-5, R7, September 18, 2026): every sentence this
    # verb writes names the court by its DISPLAY name, with its article —
    # measured on the typed `invest in kingdom of italy`: "Invested in
    # KingdomOfItaly: +10 loyalty…", "Investment in KingdomOfItaly on
    # cooldown…". The same `_court_name` idiom `grant_region_to_vassal` took
    # in pass 3.
    client = _court_name(world, vassal_name, article=True)
    client_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    if vassal_name not in world.vassals:
        return {"success": False, "message": f"{client_cap} is not a vassal."}

    state = world.vassals[vassal_name]
    lord = state["lord"]

    # Validate caller is the lord (defaults to the player for the typed path)
    if actor is None:
        actor = getattr(world, 'player_nation', 'France')
    if lord != actor:
        return {"success": False, "message": f"Cannot invest in {client}: not your vassal."}

    # WO-D2/G1 contract 6: at full loyalty the verb refuses and charges
    # NOTHING. It used to charge 1 DP + 200g, clamp the gain to zero, and
    # report "+10 (100 → 100)" — a paid no-op on the DEFAULT interaction
    # (two of three boot vassals sit at 100). GR5: the AI invests through
    # this same function and is spared the same waste.
    if int(state.get("loyalty", 0) or 0) >= LOYALTY_MAX:
        return {
            "success": False,
            "message": (
                f"{client_cap}'s loyalty is already full "
                f"({LOYALTY_MAX}/{LOYALTY_MAX}) — the investment would buy "
                f"nothing, so nothing is charged."),
        }

    # Check cooldown
    cooldowns = getattr(world, 'vassal_investment_cooldowns', {})
    if cooldowns.get(vassal_name, 0) > 0:
        remaining = cooldowns[vassal_name]
        return {
            "success": False,
            "message": f"Investment in {client} on cooldown ({remaining} turns remaining)."
        }

    # Check gold BEFORE charging DP (no partial spend on a two-resource cost)
    gold = world.nation_gold.get(lord, 0)
    # S14E-X187: the PLAYER's investment is gated and quoted against the CHEST
    # (`instruments.chest_of`: the treasury less the recurring settlement
    # payments still owed - the figure the sweetener, the buy-off and the lever
    # text name). An AI lord (GR5: the same verb) reads its raw coffers.
    chest, owed_words = int(gold), ""
    if lord == getattr(world, 'player_nation', 'France'):
        from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
        _treasury, chest = chest_of(world, lord)
        if chest < _treasury:
            owed_words = f" — the treasury holds {chest} gold{FREE_OF_OBLIGATIONS}"
    if chest < INVEST_GOLD_COST:
        return {
            "success": False,
            "message": f"Insufficient gold ({chest}/{INVEST_GOLD_COST} required){owed_words}."
        }

    if quote_only:
        # S14E-X107: the player's quote - every refusal above has been run, the
        # point is checked but NOT charged, and the plan is what the charge
        # below applies (nothing is written here).
        held = _dp_held(world, lord)
        if held < INVEST_DP_COST:
            return {
                "success": False,
                "message": (f"Insufficient diplomatic points "
                            f"({held}/{INVEST_DP_COST} required)."),
            }
        gain = int(INVEST_LOYALTY_GAIN * get_authority_lever_multiplier(world, lord))
        old = int(state["loyalty"])
        return {"success": True, "quote": {
            "court": vassal_name, "gold": INVEST_GOLD_COST, "dp": INVEST_DP_COST,
            "gain": gain, "old": old, "new": int(min(LOYALTY_MAX, old + gain)),
            "blunted": gain < INVEST_LOYALTY_GAIN, "cooldown": INVEST_COOLDOWN,
            "chest": int(chest), "treasury": int(gold)}}

    # Charge DP nation-neutrally (player pool vs nation_dp)
    dp_charge = _charge_dp(world, lord, INVEST_DP_COST)
    if not dp_charge["ok"]:
        return {
            "success": False,
            "message": (f"Insufficient diplomatic points "
                        f"({dp_charge['available']}/{INVEST_DP_COST} required)."),
        }

    # Apply investment. VS-R "no cheap recovery": in the spiral band (lord grip
    # < 30) the +10 loyalty is BLUNTED — you still pay full cost, which is the
    # point (a token gesture no longer holds a wavering satellite). At healthy
    # grip the multiplier is exactly 1.0, so the gain and message are byte-
    # identical to pre-VS-R.
    mult = get_authority_lever_multiplier(world, lord)
    gain = int(INVEST_LOYALTY_GAIN * mult)
    world.nation_gold[lord] = int(gold - INVEST_GOLD_COST)
    # IQ1-2 (3): investing in a satellite is a player purchase.
    world.record_gold_spent(lord, int(INVEST_GOLD_COST))
    old_loyalty = state["loyalty"]
    state["loyalty"] = int(min(LOYALTY_MAX, old_loyalty + gain))
    cooldowns[vassal_name] = INVEST_COOLDOWN
    world.vassal_investment_cooldowns = cooldowns

    blunted = "" if gain >= INVEST_LOYALTY_GAIN else (
        " — the Emperor's faltering grip blunts the gesture"
    )
    return {
        "success": True,
        "message": (
            f"Invested in {client}: +{int(state['loyalty']) - int(old_loyalty)} loyalty "
            f"({old_loyalty} → {state['loyalty']}){blunted}. "
            f"Cost: {INVEST_DP_COST} DP + {INVEST_GOLD_COST}g. "
            f"Cooldown: {INVEST_COOLDOWN} turns."
        ),
    }


# ═══════════════════════════════════════════════════════
# AUTONOMY CHANGES
# ═══════════════════════════════════════════════════════

def adjust_loyalty(world, court: str, delta: int, *, lord: Optional[str] = None) -> Optional[dict]:
    """S14c (`docs/EVENTS_SPEC.md` §3.2): move ONE vassal row's loyalty by
    `delta`, clamped to LOYALTY_MIN … LOYALTY_MAX — the moments' `loyalty` op
    (the 17 raw writes elsewhere stay as they are). With `lord`, only that
    lord's vassal moves. Returns {"before", "after", "delivered"}, or None when
    `court` is no such vassal (nothing written)."""
    state = (getattr(world, "vassals", {}) or {}).get(court)
    if not isinstance(state, dict):
        return None
    if lord is not None and state.get("lord") != lord:
        return None
    before = int(state.get("loyalty", 0) or 0)
    after = int(max(LOYALTY_MIN, min(LOYALTY_MAX, before + int(delta))))
    state["loyalty"] = after
    return {"before": before, "after": after, "delivered": after - before}


def autonomy_change_plan(world, vassal_name: str, new_level: int,
                         actor: str = None) -> dict:
    """S14C-X10 (S14c part 1): the ONE plan of an autonomy change — read by
    `change_vassal_autonomy` (which applies exactly it) and by the moments'
    `autonomy` op, so shown = applied. Pure: nothing is charged or written.

    {"ok", "message" (the refusal, in the executor's own words), "lord",
     "old_level", "new_level", "dp_cost", "loyalty_before", "loyalty_after",
     "gain" (signed), "blunted", "tribute_before", "tribute_after" (percent),
     "drift_before", "drift_after"}."""
    # R4-5 (R7, September 18, 2026): the court by its display name, with its
    # article — measured: "KingdomOfItaly autonomy changed: Satellite →
    # Autonomous…" on all three arms.
    client = _court_name(world, vassal_name, article=True)
    client_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    plan = {"ok": False, "message": "", "lord": "", "old_level": 0,
            "new_level": int(new_level) if isinstance(new_level, int) else 0,
            "dp_cost": 1, "loyalty_before": 0, "loyalty_after": 0,
            "gain": 0, "blunted": False, "tribute_before": 0, "tribute_after": 0,
            "drift_before": 0, "drift_after": 0}
    if vassal_name not in world.vassals:
        plan["message"] = f"{client_cap} is not a vassal."
        return plan

    if new_level not in AUTONOMY_NAMES:
        plan["message"] = (f"Invalid autonomy level: {new_level}. Use 0 (Puppet), "
                           f"1 (Satellite), or 2 (Autonomous).")
        return plan

    state = world.vassals[vassal_name]
    lord = state.get("lord", getattr(world, 'player_nation', 'France'))
    old_level = state.get("autonomy", AUTONOMY_SATELLITE)
    plan.update(lord=lord, old_level=int(old_level))

    # Validate caller is the lord (defaults to the player for the typed path)
    if actor is None:
        actor = getattr(world, 'player_nation', 'France')
    if lord != actor:
        plan["message"] = f"Cannot change {client}'s autonomy: not your vassal."
        return plan

    if old_level == new_level:
        plan["message"] = f"{client_cap} is already {AUTONOMY_NAMES[new_level]}."
        return plan

    # 1 DP, nation-neutrally (player pool vs nation_dp) — `_charge_dp`'s test.
    if lord == getattr(world, 'player_nation', 'France'):
        available = int(getattr(world, 'diplomatic_points', 0) or 0)
    else:
        available = int((getattr(world, 'nation_dp', {}) or {}).get(lord, 0) or 0)
    if available < 1:
        plan["message"] = f"Insufficient diplomatic points ({available}/1 required)."
        return plan

    before = int(state.get("loyalty", 0) or 0)
    if new_level > old_level:
        # More autonomy = vassal is happier. VS-R: the +10 is a CHEAP one-shot,
        # blunted in the lord's spiral band (byte-identical at healthy grip).
        mult = get_authority_lever_multiplier(world, lord)
        gain = int(10 * mult)
        after = int(min(LOYALTY_MAX, before + gain))
        plan["blunted"] = gain < 10
    else:
        # Less autonomy = vassal is unhappy. NEVER softened — low grip must not
        # cushion a downgrade (VS-R Q3).
        gain = -15
        after = int(max(LOYALTY_MIN, before - 15))
    plan.update(ok=True, loyalty_before=before, loyalty_after=after, gain=int(gain),
                tribute_before=int(round(TRIBUTE_RATES[old_level] * 100)),
                tribute_after=int(round(TRIBUTE_RATES[new_level] * 100)),
                drift_before=int(autonomy_drift(world, vassal_name, old_level)),
                drift_after=int(autonomy_drift(world, vassal_name, new_level)))
    plan.update(_autonomy_consequence(world, vassal_name, lord, int(new_level), plan))
    return plan


def _autonomy_consequence(world, vassal_name: str, lord: str, new_level: int,
                          plan: dict) -> dict:
    """S14C-X10: what an autonomy change does beyond the loyalty — the gold
    the tribute rate moves and the ports that leave (or join) the count
    against the trade-dominant power, each read off the real function
    (`vassal_tribute_owed`'s income, `naval.closed_ports_against` as if the
    court stood at the new level). Pure. The `line` is what the wizard's
    row, the ledger's chip and a moment letter all print."""
    from backend.game_logic import naval
    income = _vassal_tributable_income(world, vassal_name)
    remitted = int(((getattr(world, "vassals", {}) or {}).get(vassal_name) or {}).get(
        "remission_left", 0) or 0) > 0
    gold_before = 0 if remitted else int(income * TRIBUTE_RATES[plan["old_level"]])
    gold_after = 0 if remitted else int(income * TRIBUTE_RATES[new_level])
    target = naval.trade_dominance_nation(world) or ""
    ports_before = ports_after = ports_total = 0
    closure = ""
    if target and target != vassal_name:
        ports_before = int(naval.closed_ports_against(world, target))
        ports_after = int(naval.closed_ports_against(world, target,
                                                     autonomy_as={vassal_name: new_level}))
        ports_total = int(naval.continental_ports_total(world))
        shown = _court_name(world, target, article=True)
        court = _court_name(world, vassal_name, article=True, capitalize=True)
        if ports_after < ports_before:
            closure = (f"its ports leave the count against {shown}: {ports_before} → "
                       f"{ports_after} of {ports_total}")
        elif ports_after > ports_before:
            closure = (f"its ports join the count against {shown}: {ports_before} → "
                       f"{ports_after} of {ports_total}")
        elif world.is_at_war(vassal_name, target):
            closure = f"its ports stay counted — {court} is herself at war with {shown}"
        elif naval._decree_counts(world, lord):
            closure = "its ports stay counted — the Berlin Decree shuts every client's"
        else:
            closure = f"the ports shut against {shown} stay {ports_before} of {ports_total}"
    delta = gold_after - gold_before
    tribute = f"tribute {plan['tribute_before']}% → {plan['tribute_after']}%"
    if delta:
        tribute += f" ({delta:+,} gold a turn)"
    if plan["loyalty_after"] == plan["loyalty_before"]:
        loyalty = f"loyalty stays {plan['loyalty_before']}"
    else:
        loyalty = f"loyalty {plan['loyalty_before']} → {plan['loyalty_after']}"
    line = (f"{loyalty}; its autonomy drift {plan['drift_before']:+d} → {plan['drift_after']:+d} "
            f"a turn; {tribute}" + (f"; {closure}" if closure else ""))
    return {"tribute_gold_before": gold_before, "tribute_gold_after": gold_after,
            "closure_target": target, "ports_before": ports_before, "ports_after": ports_after,
            "ports_total": ports_total, "closure_line": closure, "line": line}


def change_vassal_autonomy(world, vassal_name: str, new_level: int,
                           actor: str = None) -> dict:
    """
    Change vassal autonomy level. Costs 1 DP.

    Upgrading (more autonomy): +10 loyalty
    Downgrading (less autonomy): -15 loyalty

    Slice 0 (Vassal Depth): nation-neutral. Pre-fix this had NO lord gate and
    charged `world.diplomatic_points` unconditionally — any AI path calling it
    would have drained the PLAYER's DP for its own vassal. The actor must now
    be the vassal's lord and pays from its own pool (GR5).

    S14C-X10 (S14c part 1): the figures are `autonomy_change_plan`'s — the
    executor applies exactly the plan the moments' `autonomy` op quotes.

    Returns result dict.
    """
    plan = autonomy_change_plan(world, vassal_name, new_level, actor)
    if not plan["ok"]:
        return {"success": False, "message": plan["message"]}
    client_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    state = world.vassals[vassal_name]
    lord = plan["lord"]
    old_level = plan["old_level"]

    # Charge 1 DP nation-neutrally (player pool vs nation_dp)
    dp_charge = _charge_dp(world, lord, plan["dp_cost"])
    if not dp_charge["ok"]:
        return {"success": False, "message": f"Insufficient diplomatic points ({dp_charge['available']}/1 required)."}

    # Apply change
    state["autonomy"] = int(new_level)
    state["tribute_rate"] = TRIBUTE_RATES[new_level]
    state["loyalty"] = int(plan["loyalty_after"])
    # DY-4 (DYNAMISM_SPEC.md §5): the client squeezed — autonomy lowered,
    # the tribute rising with it — stirs its people (+5); autonomy raised is
    # home rule restored (−10). The ONE autonomy writer, every lord alike.
    from backend.game_logic import awakening as _awakening
    if int(new_level) < int(old_level):
        _awakening.note_client_squeezed(world, vassal_name)
    elif int(new_level) > int(old_level):
        _awakening.home_rule_restored(world, vassal_name, "autonomy_raised")

    # Loyalty adjustment, in words — T0-D (GR-20, ACH-1's class): the APPLIED
    # change (`loyalty_after - loyalty_before`, clamped at 0 and 100), never
    # the nominal +10 / -15; at full loyalty the grant buys none, and the
    # reply says so beside what it does buy (the drift) and what it costs.
    before, after = int(plan["loyalty_before"]), int(plan["loyalty_after"])
    applied = after - before
    if new_level > old_level:
        # C2 (playtest): name the cause when the gesture is blunted, matching
        # invest_in_vassal — otherwise the player who followed the "grant
        # autonomy" hint hits an unexplained reduced value.
        blunted = " - the Emperor's faltering grip blunts the gesture" if plan["blunted"] else ""
        if applied <= 0:
            loyalty_msg = (f"Loyalty stays {after} (already full - the grant buys no "
                           f"loyalty; its drift {plan['drift_before']:+d} → "
                           f"{plan['drift_after']:+d} a turn)")
        else:
            loyalty_msg = (f"+{applied} loyalty ({before} → {after}, increased "
                           f"autonomy){blunted}")
    elif applied == 0:
        loyalty_msg = f"Loyalty stays {after} (already at the floor)"
    else:
        loyalty_msg = f"{applied:+d} loyalty ({before} → {after}, decreased autonomy)"

    # VP-D5 (Sweep 4): surface the tribute TRADE-OFF, not just the new rate.
    # Granting autonomy is a PERMANENT income cut (Satellite 75% -> Autonomous
    # 50%); a player following the "grant autonomy" recovery hint was buying a
    # one-shot loyalty bump without being told the recurring cost. Show the
    # delta directionally so the cost/benefit is explicit at the decision point.
    old_tribute = TRIBUTE_RATES[old_level] * 100
    new_tribute = TRIBUTE_RATES[new_level] * 100
    if new_tribute < old_tribute:
        tribute_msg = (f"Tribute rate: {old_tribute:.0f}% → {new_tribute:.0f}% "
                       f"(a permanent income cut)")
    elif new_tribute > old_tribute:
        tribute_msg = (f"Tribute rate: {old_tribute:.0f}% → {new_tribute:.0f}% "
                       f"(you collect more of their income)")
    else:
        tribute_msg = f"Tribute rate: {new_tribute:.0f}%"

    return {
        "success": True,
        "message": (
            f"{client_cap} autonomy changed: "
            f"{AUTONOMY_NAMES[old_level]} → {AUTONOMY_NAMES[new_level]}. "
            f"{loyalty_msg}. {tribute_msg}."
        ),
    }


# ═══════════════════════════════════════════════════════
# CALL-TO-ARMS (VS-4)
# ═══════════════════════════════════════════════════════

def vassal_military_contribution(world, vassal_name: str) -> str:
    """VS-4 single source: how much military weight a vassal throws behind
    its lord — "loyal" / "wavering" / "disaffected" (see the tier constants).
    Consumed at four seams: the war-cascade auto-join (both arms), the
    reinforcement eligibility rule, the muster preview, and the dispatch
    copy — so shown always equals applied (W6-4).

    A non-vassal returns "loyal" (the gate simply doesn't apply).
    GR5: keys off the vassal row alone, so enemy lords' satellites tier
    identically.
    """
    state = getattr(world, 'vassals', {}).get(vassal_name)
    if not state:
        return "loyal"
    loyalty = int(state.get("loyalty", LOYALTY_MAX))
    if loyalty >= CONTRIBUTION_LOYAL_MIN:
        return "loyal"
    if loyalty >= CONTRIBUTION_DISAFFECTED_BELOW:
        return "wavering"
    return "disaffected"


# ═══════════════════════════════════════════════════════
# LAND GRANTS (VS-3)
# ═══════════════════════════════════════════════════════

def grant_loyalty_bonus(income_value: int) -> int:
    """VS-3 worth-scaled loyalty for ceding a province (see constants)."""
    return min(GRANT_LOYALTY_CAP,
               GRANT_LOYALTY_BASE + int(income_value) // GRANT_INCOME_DIVISOR)


# IQ-7 review pass 2 (P3-1, September 18, 2026): WHO made the province
# ungrantable. `_grant_region_refusal` names each refusal with a machine key;
# the keys below are the ones that can only come about by the LORD'S OWN ACT
# after a petition was issued (he endowed a marshal with the province). Every
# other key is a change in the world, not the lord's doing — above all
# `contiguity`, which breaks when the CLIENT loses its adjoining province to
# an enemy — and a petition it voids is WITHDRAWN free, never left standing
# to lapse into a priced refusal. (Ceding the province to another client and
# the grant cooldown are the lord's doing too; both are read before this
# classifier — by the controller arm and the cooldown arm of `_grant_verdict`.)
_GRANT_REFUSAL_LORDS_DOING = frozenset({"estate"})


def _grant_region_refusal(world, vassal_name: str, region_name: str,
                          lord: str) -> tuple:
    """One region's eligibility for a VS-3 grant, CLASSIFIED: `(key, reason)`
    — `("", "")` if grantable, else a machine key in {"unknown", "not_held",
    "homeland", "capital", "estate", "contiguity"} and the human-readable
    refusal reason. Rules (single source — the executor, the wizard list, the
    AI rung and the petition's re-validation all route here):

    - the lord controls it (you can only give what you hold);
    - CONQUERED land only — never the lord's own homeland (matches the ES-7
      endow triangle and the historical fantasy: Napoleon gave Bavaria
      Austrian Tyrol, not French soil);
    - no capital of any nation (capital garrisons/capture-threat mechanics
      must not change hands outside war/settlement — mirrors the estate rule);
    - not a marshal's LIVE estate (ES-7 `dotation_regions`: granting away an
      estate would silently stop paying his household — excluded, not warned);
    - contiguous to the vassal's territory, waived when the vassal holds no
      regions (carved vassals must not be permanently ineligible) or when the
      province is the vassal's OWN lost homeland (returning their soil is
      always sensible — the Ried dynamic).
    """
    region = world.regions.get(region_name)
    if region is None:
        return ("unknown", f"{region_name} is not a known province.")
    if getattr(region, 'controller', '') != lord:
        return ("not_held", f"You do not control {region_name}.")
    homeland = set(getattr(world, 'nation_starting_regions', {}).get(lord, []))
    if region_name in homeland:
        return ("homeland", f"{region_name} is {lord}'s own homeland — "
                            f"only conquered land may be ceded.")
    if getattr(region, 'is_capital', False) or getattr(region, 'region_type', '') == "capital":
        return ("capital", f"{region_name} is a capital — it cannot be given away.")
    # ES-7 estate exclusion (live claims only — mirrors dotation.py)
    from backend.game_logic.dotation import (
        capture_choice_pending,
        is_estate_respected,
    )
    for marshal in world.marshals.values():
        if region_name in (getattr(marshal, 'dotation_regions', []) or []):
            claim_region = world.regions.get(region_name)
            if claim_region is not None and (
                    claim_region.controller == marshal.nation
                    or is_estate_respected(world, marshal.name, region_name)
                    or capture_choice_pending(world, region_name)):
                return ("estate",
                        f"{region_name} is {marshal_title(world, marshal.name)}'s estate — "
                        f"his title cannot be given away.")
    # Contiguity (waived for landless vassals and homeland returns)
    vassal_regions = set(world.get_nation_regions(vassal_name))
    if vassal_regions:
        from backend.models.region import get_starting_controllers
        starting_controllers = (
            getattr(world, '_starting_controllers', None)
            or get_starting_controllers()
        )
        is_homeland_return = starting_controllers.get(region_name) == vassal_name
        adjacent = set(getattr(region, 'adjacent_regions', []) or [])
        if not is_homeland_return and not (adjacent & vassal_regions):
            # R7 (P3-1): the client by its display name, with its article —
            # "the Kingdom of Italy's territory", never the raw tag (this
            # sentence reaches the petition popup's Grant reason).
            court = _court_name(world, vassal_name, article=True)
            return ("contiguity",
                    f"{region_name} does not adjoin {court}'s territory.")
    return ("", "")


def _grant_region_eligibility(world, vassal_name: str, region_name: str,
                              lord: str) -> str:
    """One region's eligibility for a VS-3 grant. Returns "" if grantable,
    else the human-readable refusal reason — `_grant_region_refusal`'s own
    sentence (the ONE rule set; this is its unclassified read for the
    executor, the wizard list and the AI rung)."""
    return _grant_region_refusal(world, vassal_name, region_name, lord)[1]


def list_grantable_regions(world, vassal_name: str, actor: str = None) -> List[dict]:
    """VS-3: the provinces the acting lord may cede to this vassal, sorted
    richest-first. Each entry states its terms (the wizard's "every option
    states its terms" rule): worth-scaled loyalty gain + the income handoff.

    NOT a hot path (a UI/action seam, called on wizard open / typed grant) —
    but still rides the cached get_nation_regions index (GR8).
    """
    if vassal_name not in getattr(world, 'vassals', {}):
        return []
    state = world.vassals[vassal_name]
    lord = actor or getattr(world, 'player_nation', 'France')
    if state.get("lord") != lord:
        return []
    out = []
    for region_name in world.get_nation_regions(lord):
        if _grant_region_eligibility(world, vassal_name, region_name, lord):
            continue
        region = world.regions[region_name]
        income = int(getattr(region, 'income_value', 0) or 0)
        out.append({
            "region": region_name,
            "income": int(region.get_effective_income()),
            "loyalty_gain": int(grant_loyalty_bonus(income)),
            "tribute_pct": int(state.get("tribute_rate", 0.75) * 100),
        })
    out.sort(key=lambda e: e["income"], reverse=True)
    return out


def grant_region_to_vassal(world, vassal_name: str, region_name: str,
                           actor: str = None) -> dict:
    """VS-3: cede a controlled province to a vassal.

    Effect: controller flips to the vassal (NO stability reset — this is a
    gift of a functioning province, not a sacking); vassal loyalty rises by
    the worth-scaled bonus (never spiral-blunted); the lord forfeits the
    region's income and the vassal now tributes it at its autonomy rate;
    provenance recorded in the vassal row's `granted_regions` so a WAR-path
    rebellion reclaims the gift. Cost: 1 DP (nation-neutral), 3-turn
    per-vassal cooldown. GR5: AI lords grant through this same function.
    """
    # IQ-7 review pass 3 (R3-8, R7): every sentence this verb writes names
    # the court by its DISPLAY name, with its article — measured on the typed
    # `cede tyrol to the kingdom of italy`: "Tyrol is ceded to
    # KingdomOfItaly… KingdomOfItaly now remits 75%…", and the cooldown
    # refusal "A grant to KingdomOfItaly is still being settled".
    client = _court_name(world, vassal_name, article=True)
    client_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    if vassal_name not in getattr(world, 'vassals', {}):
        return {"success": False, "message": f"{client_cap} is not a vassal."}

    state = world.vassals[vassal_name]
    lord = state["lord"]
    if actor is None:
        actor = getattr(world, 'player_nation', 'France')
    if lord != actor:
        return {"success": False,
                "message": f"Cannot cede territory to {client}: not your vassal."}

    if state.get("grant_cooldown", 0) > 0:
        return {
            "success": False,
            "message": (f"A grant to {client} is still being settled "
                        f"({state['grant_cooldown']} turns remaining)."),
        }

    reason = _grant_region_eligibility(world, vassal_name, region_name, lord)
    if reason:
        return {"success": False, "message": f"Cannot cede {region_name}: {reason}"}

    dp_charge = _charge_dp(world, lord, GRANT_DP_COST)
    if not dp_charge["ok"]:
        return {
            "success": False,
            "message": (f"Insufficient diplomatic points "
                        f"({dp_charge['available']}/{GRANT_DP_COST} required)."),
        }

    region = world.regions[region_name]
    income_value = int(getattr(region, 'income_value', 0) or 0)
    effective_income = int(region.get_effective_income())

    # Transfer control. Deliberately NOT the settlement_ratify hostile-cession
    # idiom: no stability=50 reset (you are gifting a functioning province —
    # resetting stability would cut the very tribute this grant advertises).
    region.controller = vassal_name
    world.invalidate_active_nations_cache()

    # Worth-scaled loyalty — never blunted (spec §2.4-Q3: the premier
    # arresting lever keeps full value in the spiral band).
    bonus = grant_loyalty_bonus(income_value)
    old_loyalty = int(state["loyalty"])
    state["loyalty"] = int(min(LOYALTY_MAX, old_loyalty + bonus))

    # Provenance + cooldown (both ride the vassal row → serialize for free)
    granted = list(state.get("granted_regions") or [])
    granted.append(region_name)
    state["granted_regions"] = granted
    state["grant_cooldown"] = GRANT_COOLDOWN

    tribute_pct = int(state.get("tribute_rate", 0.75) * 100)
    return {
        "success": True,
        "message": (
            f"{region_name} is ceded to {client}. "
            f"Loyalty +{bonus} ({old_loyalty} → {state['loyalty']}). "
            f"You forfeit {effective_income}g/turn of income; "
            f"{client} now remits {tribute_pct}% of it as tribute. "
            f"Cost: {GRANT_DP_COST} DP. Cooldown: {GRANT_COOLDOWN} turns."
        ),
        "region": region_name,
        "loyalty_gain": int(bonus),
    }


# ═══════════════════════════════════════════════════════
# THE CLIENT'S PETITION (IQ-7 — levers and constants at the top of the file)
# ═══════════════════════════════════════════════════════
#
# The one non-rebellion decision the web asks. A LOYAL client petitions its
# lord — for a province the lord holds and could cede (THE PROVINCE: the VS-3
# grant, re-used whole), or, when its loyalty is forecast to fall, for relief
# from tribute (THE RELIEF: REMISSION_COLLECTIONS collections forgone).
# Granting BONDS the client — the step-6 relation term, +1 loyalty/turn per
# PETITION_RELATION_STEP, capped at PETITION_BOND_CAP; refusing, or letting
# the petition lapse, spends its standing. For the player the petition rides
# the ordinary incoming-proposal transport (deliver_ai_proposal; Builder B's
# dialogue, popup, executor arms and lapse hook branch on
# `is_client_petition`); an AI lord answers in place (GR5).
#
# State: TWO row keys on the vassal row — the WO-8 `courted_turn` / VS-3
# `grant_cooldown` idiom, serialized by the row copy, read with .get(…, 0):
#   petitioned_turn — the turn stamp written at ISSUE, whatever the answer;
#   remission_left  — collections still remitted; process_vassal_tribute
#                     consumes it, so "8 collections" is exact.
# process_vassal_loyalty writes neither (memo Q6's pin stands).

# The step-6 term in process_vassal_loyalty is `relation // 20`; the
# petition's copy derives its "loyalty a turn" figures from the same
# arithmetic so shown = applied.
_RELATION_LOYALTY_DIVISOR = 20


def is_client_petition(dialogue) -> bool:
    """True for a dialogue built from a client's petition — the key the
    transport, the executor's three answer arms and the lapse hook branch
    on (`context.proposal_type` or `context.proposal.type`)."""
    context = (dialogue or {}).get("context") or {}
    if context.get("proposal_type") == CLIENT_PETITION_TYPE:
        return True
    proposal = context.get("proposal") or {}
    return (isinstance(proposal, dict)
            and proposal.get("type") == CLIENT_PETITION_TYPE)


def petitions_live(world) -> bool:
    """IQ-7 review round [36] (September 18, 2026): ONE predicate for "may a
    petition be ISSUED on this world" — the School of War's
    dormancy (the `jealousy_dormant` / `dotation_dormant` doctrine: an
    untaught modal does not intrude on the lesson, and the tutorial world
    seeds the three satellites at loyalty 100, so without this gate it
    issued three petitions on turns 6, 7 and 8 and lapsed each as a refusal).

    Read by the producer AND by the Vassals card's petition keys, so the two
    cannot drift — a gate on the producer alone left the card forecasting
    "may petition now" for a petition that could never come (the [36] hazard,
    measured). The DATA-keyed branches — a stored remission, a petition
    pending across a save/load — never read this.
    """
    from backend.game_logic.tutorial_state import is_school_world
    return not is_school_world(world)


def _dp_available(world, nation: str) -> int:
    """The lord's spendable DP, read the way `_charge_dp` reads it (player
    pool vs `nation_dp`), without charging."""
    player = getattr(world, 'player_nation', 'France')
    if nation == player:
        return int(getattr(world, 'diplomatic_points', 0) or 0)
    return int((getattr(world, 'nation_dp', {}) or {}).get(nation, 0) or 0)


def _lord_relation(world, vassal_name: str, lord: str) -> int:
    return int(world.nation_relations.get(
        world._make_diplo_key(vassal_name, lord), 0) or 0)


def loyalty_causes_words(causes, total: int) -> str:
    """A loyalty tick's named causes, in words: "satellite drift −2, its
    bond with us −1" when the named causes make the whole move and there is
    more than one of them; the bare names otherwise ("satellite drift" for a
    move of −2 says its size already; a split that did not add up to the
    total would mislead).

    Row FUN, FUN-5 (FUN5-33): M4's readers saw "−10 (100 → 90)" on the
    petition's line and "87 (−13): refused petition, satellite drift,
    relations with the lord" under it, and all three asked where the other
    3 went."""
    rows = [(str(label), int(value)) for label, value in (causes or []) if label]
    if len(rows) > 1 and sum(value for _, value in rows) == int(total):
        return ", ".join(f"{label} {'+' if value >= 0 else '\u2212'}{abs(value)}"
                         for label, value in rows)
    return ", ".join(label for label, _ in rows)


def _standing(relation: int) -> int:
    """The loyalty a turn the relation is worth — step 6's own arithmetic."""
    return int(relation) // _RELATION_LOYALTY_DIVISOR


def _bond_step(relation: int) -> int:
    """The relation step a grant actually applies: PETITION_RELATION_STEP,
    never past PETITION_BOND_CAP, never negative."""
    return max(0, min(PETITION_RELATION_STEP, PETITION_BOND_CAP - int(relation)))


# ─── GE-3 §2.5: the Congress doubles a client petition's loyalty stakes ────
#
# While the Congress of Paris sits for the lord (`congress.petition_stakes`,
# ×2 for the summoner, ×1 everywhere else and whenever no Congress sits) a
# client's petition carries DOUBLE LOYALTY STAKES both ways: a refusal (or a
# lapse, which is a refusal) costs twice the loyalty, and a granted RELIEF
# gains twice the loyalty. Read LIVE at every site that prices or charges
# (the subject builder, `_price_petition`, `grant_petition`,
# `refuse_petition`, `lapse_forecast`), so quote == applied. Deliberately
# NOT multiplied: the bond (relation) step — the stakes are the client's
# LOYALTY — and a PROVINCE grant's gain, which is VS-3's own worth-scaled
# figure applied by `grant_region_to_vassal` for every road that cedes land
# (the typed `cede`, the F1 wizard), not a petition price. Dormant: ×1.

def _petition_stakes(world, lord: Optional[str]) -> int:
    from backend.game_logic import congress
    return max(1, int(congress.petition_stakes(world, lord)))


def _refusal_loyalty(world, lord: Optional[str]) -> int:
    """The loyalty a refused or lapsed petition costs, before the floor
    clamp: PETITION_REFUSAL_LOYALTY × the Congress's stakes."""
    return int(PETITION_REFUSAL_LOYALTY) * _petition_stakes(world, lord)


def _relief_gain_raw(world, lord: Optional[str]) -> int:
    """The loyalty a granted relief is worth, before the ceiling clamp:
    PETITION_RELIEF_LOYALTY blunted by the lord's grip (exactly as invest
    is), × the Congress's stakes."""
    return (int(PETITION_RELIEF_LOYALTY * get_authority_lever_multiplier(world, lord))
            * _petition_stakes(world, lord))


def _stakes_clause(world, lord: Optional[str]) -> str:
    """' (×2 while the Congress of Paris sits)' while the stakes are raised,
    else '' (dormant copy byte-identical)."""
    stakes = _petition_stakes(world, lord)
    if stakes <= 1:
        return ""
    return f" (×{stakes} while the Congress of Paris sits)"


# `modify_nation_relation` clamps every relation to this band; the refusal's
# quoted step and after-figure are computed through the same clamp so a
# client at −90 is quoted the −10 it will actually lose, not −20.
_RELATION_FLOOR = -100
_RELATION_CEILING = 100


def _court_name(world, nation: str, *, article: bool = False,
                capitalize: bool = False) -> str:
    """R7: the court's CURRENT display name (formed name if it has one).

    IQ-7 review R10: `article=True` composes `with_definite_article` on it —
    "the Kingdom of Italy's tribute", while "Switzerland" stays bare — and
    `capitalize=True` is the sentence-initial form ("The Kingdom of Italy
    is no longer a vassal"). The stored `vassal_display` / `lord_display`
    term keys keep the BARE form on purpose: readers compose their own
    sentences around them (the "the the" hazard), so the article is applied
    where the sentence is written, never baked into the key.
    """
    from backend.game_logic.formations import formed_display_name
    name = formed_display_name(world, nation)
    if not article:
        return name
    return with_definite_article(name, capitalize=capitalize)


def _deck_acquire_entries(world, nation: str) -> List[dict]:
    """The nation's RAW authored acquire designs. NA-6a's raw-deck scan: the
    deck is dormant while vassalized, so `get_active_agenda` cannot see it —
    and a dormant dream is exactly what a client petitions for."""
    deck = (getattr(world, "agendas", {}) or {}).get(nation) or []
    return [entry for entry in deck
            if isinstance(entry, dict) and entry.get("type") == "acquire_regions"]


def petition_subject(world, vassal_name: str) -> Optional[dict]:
    """The ladder: THE PROVINCE, else THE RELIEF, else None.

    THE PROVINCE — the lord holds a province it could cede (VS-3's own
    eligibility, `list_grantable_regions`) and no grant is settling. A
    province in the client's own authored acquire deck outranks a richer one
    outside it; otherwise the list's own order (richest first).
    THE RELIEF — the client's steady-state loyalty forecast is falling and
    it pays a tribute there is something to remit.

    The ladder DECIDES the subject; it does not price it — `_price_petition`
    does, from live state, so the quote at issue and every later re-quote
    (`reprice_petition`) come from one arithmetic. `loyalty_gain` here is
    the RAW worth of the ask (the ladder's own figure); the priced terms
    carry the clamped one.
    """
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    if not row:
        return None
    lord = str(row.get("lord") or "")
    if not lord:
        return None

    if int(row.get("grant_cooldown", 0) or 0) <= 0:
        grantable = list_grantable_regions(world, vassal_name, actor=lord)
        # DD1-2 (DD-1 Slice B): a province ANOTHER client's standing
        # petition already names is not asked for twice — the two producers
        # (the end turn's one-per-lord and the Congress's summons, which
        # waives it) each read the lord's own list, so Hesse and Holland
        # both asked for Brunswick and granting one voided the other's
        # Grant while its letter still read enabled.
        spoken_for = regions_under_petition(world, lord, except_vassal=vassal_name)
        if spoken_for:
            grantable = [e for e in grantable if e["region"] not in spoken_for]
        if grantable:
            design_regions = set()
            for entry in _deck_acquire_entries(world, vassal_name):
                design_regions.update(str(r) for r in (entry.get("regions") or []))
            ranked = sorted(
                grantable,
                key=lambda e: (e["region"] not in design_regions,
                               -int(e["income"]), str(e["region"])))
            top = ranked[0]
            return {
                "subject": "province",
                "region": str(top["region"]),
                "in_design": bool(top["region"] in design_regions),
                "loyalty_gain": int(top["loyalty_gain"]),
                "income": int(top["income"]),
            }

    forecast = forecast_vassal_loyalty(world, lord, vassal_name)
    if int(forecast.get("forecast", 0)) < 0:
        tribute = int(vassal_tribute_owed(world, vassal_name))
        # A client paying nothing has nothing to be relieved of (a landless
        # or wholly-disrupted client): the ladder ends here for it.
        if tribute > 0:
            return {
                "subject": "relief",
                "tribute_per_turn": int(tribute),
                "collections": int(REMISSION_COLLECTIONS),
                "price": int(tribute * REMISSION_COLLECTIONS),
                # GE-3: × the Congress's stakes (`_relief_gain_raw`).
                "loyalty_gain": int(_relief_gain_raw(world, lord)),
                "forecast": int(forecast.get("forecast", 0)),
            }
    return None


def _number_word(n: int) -> str:
    return {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}.get(
        int(n), str(int(n)))


# ─── R5: the province's price, in the ledger's own terms ──────────────────

def _vassal_tributable_income(world, vassal_name: str, disrupted=None) -> int:
    """The effective income the tribute rate is applied to: the vassal's
    provinces, skipping any a hostile army stands on (EC-W1). Factored out
    of `vassal_tribute_owed` so R5's with/without arithmetic reads the same
    sum the collection does — byte-identical for the collection itself.
    `disrupted` (S14E-D15) names the provinces to skip instead of the board's
    own `get_disrupted_regions()`: the conquest's quote asks the sum as it
    will stand once the war with the lord is over."""
    if disrupted is None:
        disrupted = world.get_disrupted_regions()
    regions = getattr(world, "regions", {}) or {}
    total = 0
    for region_name in world.get_nation_regions(vassal_name):
        if region_name in disrupted:
            continue
        region = regions.get(region_name)
        if region is None:
            continue
        total += int(region.get_effective_income())
    return int(total)


def _upkeep_surcharge(total_strength: int, force_limit: int, rate: int,
                      europe: bool) -> int:
    """A pure mirror of `calculate_turn_upkeep`'s surcharge for a GIVEN
    force limit (the ES-3 bands + the EC-U3 Grande Armée premium), so the
    counterfactual "one province fewer" can be priced without moving a
    region. Drift-pinned against the ledger's applied net."""
    from backend.models.world_state import (
        GRANDE_ARMEE_RATE, GRANDE_ARMEE_THRESHOLD, severe_band_threshold,
    )
    surcharge = 0
    if force_limit is not None and total_strength > force_limit:
        severe_threshold = severe_band_threshold(force_limit)
        band_over = min(total_strength, severe_threshold) - force_limit
        band_severe = max(0, total_strength - severe_threshold)
        surcharge = (band_over // 1000) * (rate // 2) + (band_severe // 1000) * rate
    if europe and total_strength > GRANDE_ARMEE_THRESHOLD:
        surcharge += ((total_strength - GRANDE_ARMEE_THRESHOLD) // 1000) * GRANDE_ARMEE_RATE
    return int(surcharge)


def province_grant_price(world, lord: str, vassal_name: str,
                         region_name: str) -> dict:
    """IQ-7 review R5 ([17]/[26]): what the ledger's Net actually MOVES when
    `lord` cedes `region_name` to `vassal_name`, as a PURE with/without over
    the ledger's own terms — no controller flip, no cache invalidation, so
    it is safe in a display path (GR6/GR8).

    The four parts the copy names, each the figure the engine applies:
      income_forfeited        the province's effective income (the ledger's
                              `income` falls by it; if a hostile army stands
                              on it the `contributions` line falls by the
                              same figure, so the net of the two is 0);
      occupation_relieved     ES-2's `income_value × occupation fraction`
                              (only conquered soil is grantable, so it is
                              always present; a bankrupt lord's mercy halves
                              the TOTAL, so the delta is taken on the total);
      infrastructure_relieved EC-U2's bill on the province's works, likewise;
      garrison_relieved       S14j's pay of the province's DETACHED garrison,
                              which passes with the province (halved under
                              the lord's mercy, like the base it rides in);
      tribute_gained          `vassal_tribute_owed` WITH the province minus
                              WITHOUT it — the floor-of-sum arithmetic the
                              collection uses, never per-province × rate
                              (0 while a remission stands: nothing is
                              collected until it ends);
      surcharge_rise          the ES-3 over-limit surcharge on the lower
                              force limit (`FORCE_LIMIT_PER_REGION` fewer).
    `net_delta` is their signed sum: +63 on a fresh conquest at stability
    25 (holding it costs more in occupation than it yields), −35 on stable
    soil — measured against `build_strategic_ledger`'s applied net at every
    stability tier (the drift pin), which is why the copy prints it WITH
    ITS SIGN and never calls a gain a cost.
    """
    region = (getattr(world, "regions", {}) or {}).get(region_name)
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
    parts = {
        "region": str(region_name),
        "income_forfeited": 0, "contributions_relief": 0,
        "occupation_relieved": 0, "infrastructure_relieved": 0,
        "garrison_relieved": 0,
        "tribute_gained": 0, "tribute_pct": int(float(row.get("tribute_rate", 0.75)) * 100),
        "remission_standing": bool(int(row.get("remission_left", 0) or 0) > 0),
        "surcharge_rise": 0, "force_limit_fall": 0, "net_delta": 0,
    }
    if region is None:
        return parts
    europe = getattr(world, "sovereign_map", "legacy") == "europe"
    effective = int(region.get_effective_income())
    disrupted = world.get_disrupted_regions() if europe else set()
    is_disrupted = region_name in disrupted
    parts["income_forfeited"] = effective
    parts["contributions_relief"] = effective if is_disrupted else 0

    bankrupt = int((getattr(world, "nation_bankruptcy_turns", {}) or {})
                   .get(lord, 0) or 0) >= 1
    occ_region = occ_total = infra_region = infra_total = 0
    if europe:
        from backend.game_logic.dotation import get_nation_dotation_map
        from backend.models.world_state import infrastructure_upkeep_rate
        homeland = set((getattr(world, "nation_starting_regions", {}) or {}).get(lord, []))
        estates = get_nation_dotation_map(world, lord)
        for name in world.get_nation_regions(lord):
            r = world.regions.get(name)
            if r is None:
                continue
            occ = 0
            if name not in estates and name not in homeland:
                occ = int(r.income_value * r.get_occupation_fraction())
            structures = sum(1 for b in r.buildings if not b.get("damaged", False))
            if getattr(r, "watchtower", None) == "active":
                structures += 1
            infra = structures * infrastructure_upkeep_rate(r)
            occ_total += occ
            infra_total += infra
            if name == region_name:
                occ_region, infra_region = occ, infra
    if bankrupt:
        parts["occupation_relieved"] = occ_total // 2 - (occ_total - occ_region) // 2
        parts["infrastructure_relieved"] = infra_total // 2 - (infra_total - infra_region) // 2
    else:
        parts["occupation_relieved"] = occ_region
        parts["infrastructure_relieved"] = infra_region
    if europe:
        from backend.models.world_state import (
            EUROPE_UPKEEP_RATE, garrison_pay_of, garrisons_draw_pay,
        )
        if garrisons_draw_pay(world):
            # Every bill term is a multiple of the even rate, so the mercy's
            # halving of the whole base takes exactly half of this one.
            pay = garrison_pay_of(region, EUROPE_UPKEEP_RATE)
            parts["garrison_relieved"] = pay // 2 if bankrupt else pay

    if not parts["remission_standing"]:
        rate = float(row.get("tribute_rate", 0.5))
        base = _vassal_tributable_income(world, vassal_name)
        added = 0 if is_disrupted else effective
        parts["tribute_gained"] = int((base + added) * rate) - int(base * rate)

    force_limit = world.get_force_limit(lord)
    if force_limit is not None:
        from backend.models.world_state import (
            EUROPE_UPKEEP_RATE, FORCE_LIMIT_PER_REGION,
        )
        upkeep = world.calculate_turn_upkeep(lord)
        total_strength = int(upkeep.get("total_strength", 0) or 0)
        before = _upkeep_surcharge(total_strength, force_limit, EUROPE_UPKEEP_RATE, europe)
        after = _upkeep_surcharge(total_strength, force_limit - FORCE_LIMIT_PER_REGION,
                                  EUROPE_UPKEEP_RATE, europe)
        if bankrupt:
            before, after = before // 2, after // 2
        parts["surcharge_rise"] = int(after - before)
        parts["force_limit_fall"] = int(FORCE_LIMIT_PER_REGION)

    parts["net_delta"] = int(
        -parts["income_forfeited"] + parts["contributions_relief"]
        + parts["occupation_relieved"] + parts["infrastructure_relieved"]
        + parts["garrison_relieved"]
        + parts["tribute_gained"] - parts["surcharge_rise"])
    return parts


def province_price_line(parts: dict, vassal_the: str = "the client") -> str:
    """The R5 sentence: the net WITH ITS SIGN, then the parts. One writer,
    read by the grant line, the result message and the lapse forecast."""
    net = int(parts.get("net_delta", 0) or 0)
    if net > 0:
        head = f"Our net rises by {net}g a turn"
    elif net < 0:
        head = f"Our net falls by {-net}g a turn"
    else:
        head = "Our net is unchanged"
    bits = [f"{int(parts.get('income_forfeited', 0))}g of income forfeited"]
    if int(parts.get("contributions_relief", 0) or 0):
        bits.append(f"{int(parts['contributions_relief'])}g of it already suspended "
                    f"by the enemy on it")
    bits.append(f"{int(parts.get('occupation_relieved', 0))}g of occupation relieved")
    if int(parts.get("infrastructure_relieved", 0) or 0):
        bits.append(f"{int(parts['infrastructure_relieved'])}g of upkeep on its works "
                    f"relieved")
    if int(parts.get("garrison_relieved", 0) or 0):
        bits.append(f"{int(parts['garrison_relieved'])}g of its garrison's pay relieved")
    if parts.get("remission_standing"):
        bits.append(f"no tribute returned while {vassal_the}'s remission stands")
    else:
        bits.append(f"{int(parts.get('tribute_gained', 0))}g returned as tribute at "
                    f"today's {int(parts.get('tribute_pct', 0))}% rate")
    rise = int(parts.get("surcharge_rise", 0) or 0)
    fall = int(parts.get("force_limit_fall", 0) or 0)
    if rise:
        bits.append(f"the force limit falls {fall:,} (+{rise}g surcharge)")
    elif fall:
        bits.append(f"the force limit falls {fall:,} at no cost today")
    return f"{head} — {', '.join(bits)}."


# ─── the ONE pricing function (issue-time and every re-quote) ─────────────

def _design_note(world, vassal_name: str, region: str, vassal_display: str) -> tuple:
    design_regions = set()
    title = forms = ""
    for entry in _deck_acquire_entries(world, vassal_name):
        regions = [str(r) for r in (entry.get("regions") or [])]
        design_regions.update(regions)
        if region in regions and not title and not forms:
            title = str(entry.get("title") or "")
            forms = str(((entry.get("forms") or {}).get("display_name")) or "")
    in_design = region in design_regions
    if not in_design:
        return False, ""
    note = f"{region} belongs to {vassal_display}'s own design"
    if title:
        note += f" — {title}"
    if forms:
        note += f", the dream of {forms}"
    return True, note + "."


def _price_petition(world, lord: str, vassal_name: str, subject: dict, *,
                    fulfilled: bool = False) -> dict:
    """Price a FIXED subject from live state — the single arithmetic behind
    `petition_terms` (at issue) and `reprice_petition` (every later read and
    the answer itself), so quote == applied by construction.

    Figures, each the one the engine applies:
    - `loyalty_gain` — the raw worth (`loyalty_gain_raw`) CLAMPED to
      `LOYALTY_MAX − loyalty` ([04]/[26]: a client at 96 gains +4 and is
      told +4; at 100 the copy says its loyalty is already full);
    - the bond step and the after-figures, the refusal's step and loss
      through the same ±100 / LOYALTY_MIN clamps the writes apply ([05]);
    - a province's R5 parts (`province_grant_price`);
    - the lines. Vocabulary (R6/R7): the relation term is the client's
      BOND with us, never its "drift" (the −2 autonomy term) and never its
      "standing" (the standing to petition, loyalty ≥ 60).
    """
    row = world.vassals[vassal_name]
    relation = _lord_relation(world, vassal_name, lord)
    step = _bond_step(relation)
    loyalty = int(row.get("loyalty", 0) or 0)
    standing_now = _standing(relation)
    relation_after_grant = min(_RELATION_CEILING, relation + step)
    standing_after_grant = _standing(relation_after_grant)
    relation_after_refusal = max(_RELATION_FLOOR, relation - PETITION_RELATION_STEP)
    refusal_step_applied = relation - relation_after_refusal
    standing_after_refusal = _standing(relation_after_refusal)
    # GE-3 §2.5: the Congress's stakes (×2 while it sits for the lord) —
    # the same `_refusal_loyalty` `refuse_petition` charges and
    # `lapse_forecast` forecasts, so the quote is the charge.
    stakes = _petition_stakes(world, lord)
    stakes_clause = _stakes_clause(world, lord)
    refusal_loyalty = _refusal_loyalty(world, lord)
    refusal_loyalty_applied = loyalty - max(LOYALTY_MIN, loyalty - refusal_loyalty)
    vassal_display = _court_name(world, vassal_name)
    lord_display = _court_name(world, lord)
    vassal_the = _court_name(world, vassal_name, article=True)
    vassal_the_cap = _court_name(world, vassal_name, article=True, capitalize=True)

    terms = dict(subject)
    kind = str(terms.get("subject") or "")
    if kind == "province":
        region_name = str(terms.get("region") or "")
        region = world.regions[region_name]
        terms["income"] = int(region.get_effective_income())
        gain_raw = int(grant_loyalty_bonus(int(getattr(region, "income_value", 0) or 0)))
        in_design, design_note = _design_note(world, vassal_name, region_name, vassal_display)
        terms["in_design"] = bool(in_design)
        terms["price_parts"] = province_grant_price(world, lord, vassal_name, region_name)
    else:
        tribute = int(vassal_tribute_owed(world, vassal_name))
        terms["tribute_per_turn"] = tribute
        terms["collections"] = int(REMISSION_COLLECTIONS)
        terms["price"] = int(tribute * REMISSION_COLLECTIONS)
        # GE-3: × the Congress's stakes — `grant_petition` applies the same.
        gain_raw = int(_relief_gain_raw(world, lord))
        terms["forecast"] = int(forecast_vassal_loyalty(world, lord, vassal_name)
                                .get("forecast", 0))
        design_note = ""
    gain = max(0, min(gain_raw, LOYALTY_MAX - loyalty))

    terms.update({
        "vassal": vassal_name,
        "lord": lord,
        "vassal_display": vassal_display,
        "lord_display": lord_display,
        "vassal_display_the": vassal_the,
        "lord_display_the": _court_name(world, lord, article=True),
        "loyalty": loyalty,
        "loyalty_gain": int(gain),
        "loyalty_gain_raw": int(gain_raw),
        "loyalty_full": bool(gain_raw > 0 and gain <= 0 and loyalty >= LOYALTY_MAX),
        "refusal_loyalty": int(refusal_loyalty),
        "refusal_loyalty_applied": int(refusal_loyalty_applied),
        "loyalty_stakes": int(stakes),
        "relation_now": int(relation),
        "relation_step": int(step),
        "relation_after_grant": int(relation_after_grant),
        "relation_refusal_step": int(PETITION_RELATION_STEP),
        "relation_refusal_step_applied": int(refusal_step_applied),
        "relation_after_refusal": int(relation_after_refusal),
        "bond_cap": int(PETITION_BOND_CAP),
        "dp_cost": int(PETITION_DP_COST),
        "standing_now": int(standing_now),
        "standing_after_grant": int(standing_after_grant),
        "standing_after_refusal": int(standing_after_refusal),
        "lapse_counts_as_refusal": True,
        "design_note": design_note,
        "fulfilled": bool(fulfilled),
    })

    bond_grant = (f"its bond with us rises {relation} → {relation_after_grant} "
                  f"(worth {standing_after_grant:+d} a turn in loyalty, now "
                  f"{standing_now:+d})")
    if step <= 0:
        bond_grant = (f"its bond with us is already at the {PETITION_BOND_CAP} "
                      f"ceiling (worth {standing_now:+d} a turn in loyalty)")
    loyalty_clause = f"loyalty +{gain}"
    if terms["loyalty_full"]:
        loyalty_clause = "loyalty +0 (its loyalty is already full)"
    elif gain < gain_raw:
        loyalty_clause = f"loyalty +{gain} (to the 100 ceiling)"
    elif kind != "province":
        # GE-3: a relief's gain carries the Congress's stakes — say so.
        loyalty_clause += stakes_clause
    bond_refuse = (f"its bond with us falls {refusal_step_applied} "
                   f"({relation} → {relation_after_refusal}: worth "
                   f"{standing_after_refusal:+d} a turn in loyalty, now "
                   f"{standing_now:+d})")

    if fulfilled:
        region_name = str(terms.get("region") or "")
        terms["grant_line"] = (
            f"{region_name} has already passed to {vassal_the} by our own hand — "
            f"granting it honours the petition: {bond_grant}; no diplomatic "
            f"point is charged.")
        terms["refuse_line"] = (
            f"{region_name} is already ceded — the deed honours the petition; "
            f"there is nothing left to refuse and nothing is charged.")
        terms["lapse_line"] = (
            "Left unanswered at the turn's end, the petition closes as "
            "honoured — the deed was done.")
        terms["lapse_price_line"] = terms["lapse_line"]
    elif kind == "province":
        terms["grant_line"] = (
            f"Grant it, and {terms['region']} passes to {vassal_the}: "
            f"{loyalty_clause}, {bond_grant}, for {terms['dp_cost']} DP. "
            f"{province_price_line(terms['price_parts'], vassal_the)}")
    else:
        terms["grant_line"] = (
            f"Grant it, and {vassal_the}'s tribute of "
            f"{terms['tribute_per_turn']}g a turn is remitted for "
            f"{terms['collections']} collections ({terms['price']}g forgone): "
            f"{loyalty_clause}, {bond_grant}, for {terms['dp_cost']} DP.")
    if not fulfilled:
        terms["refuse_line"] = (
            f"Refuse it, and {vassal_the} loses {refusal_loyalty_applied} loyalty"
            f"{stakes_clause} and {bond_refuse}; nothing is charged.")
        terms["lapse_line"] = (
            "Left unanswered at the turn's end, the petition lapses — and a "
            "lapse is a refusal.")
        terms["lapse_price_line"] = (
            f"A lapse costs {vassal_the} {refusal_loyalty_applied} loyalty"
            f"{stakes_clause} and "
            f"{refusal_step_applied} bond — the same as a refusal.")
    # Session UI-3 (November 12, 2026): the lines' FIGURES as short display
    # strings, in each line's own order, from the very numbers the lines
    # above state (one source) — the popup's face prints these as badges and
    # keeps the sentences for the buttons' hover. Display only.
    if step <= 0:
        bond_fig = f"bond at the {PETITION_BOND_CAP} ceiling"
    else:
        bond_fig = f"bond {relation} → {relation_after_grant}"
    loyalty_fig = f"loyalty +{gain}"
    if fulfilled:
        terms["grant_figures"] = [bond_fig, "no DP charged"]
        terms["refuse_figures"] = ["already ceded", "nothing charged"]
    else:
        if kind == "province":
            net = int(terms["price_parts"].get("net_delta", 0) or 0)
            grant_fig = [f"{terms['region']} passes", loyalty_fig, bond_fig,
                         f"{terms['dp_cost']} DP",
                         f"net {net:+,}g a turn" if net else "net unchanged"]
        else:
            grant_fig = [f"−{terms['tribute_per_turn']:,}g × {terms['collections']} "
                         f"({terms['price']:,}g)", loyalty_fig, bond_fig,
                         f"{terms['dp_cost']} DP"]
        terms["grant_figures"] = grant_fig
        terms["refuse_figures"] = [
            f"loyalty −{refusal_loyalty_applied}",
            f"bond {relation} → {relation_after_refusal}",
            "nothing charged"]
    terms["vassal_display_the_cap"] = vassal_the_cap
    return terms


def petition_terms(world, vassal_name: str) -> Optional[dict]:
    """The single source for everything the popup, the ledger card and the
    executor show or apply AT ISSUE: `petition_subject` (the ladder) priced
    by `_price_petition` (the arithmetic every later read shares through
    `reprice_petition`). Every nation name goes through the R7 table
    (`formed_display_name`); no raw tag reaches a string.
    """
    subject = petition_subject(world, vassal_name)
    if subject is None:
        return None
    row = world.vassals[vassal_name]
    lord = str(row.get("lord") or "")
    return _price_petition(world, lord, vassal_name, subject)


# ─── R1: the deed fulfils the petition ────────────────────────────────────

def petition_is_fulfilled(world, vassal_tag: str, lord: str, petition: dict) -> bool:
    """IQ-7 review R1 ([01]): True when the petitioned province has ALREADY
    been ceded to the petitioner by the lord's own VS-3 verb — the typed
    `cede`, the F1 wizard, or `grant_region_to_vassal` by any road: subject
    `province`, the region in the row's `granted_regions` (VS-3's own
    provenance record — a province the client got some other way is not a
    gift the lord made, so it earns no bond) AND the client controls it, row
    present, lord unchanged. Pure. Consulted FIRST in both answers, before
    any cooldown or DP check (a typed cede stamps the grant cooldown, which
    the old order read as "withdrawn" — so pressing Grant paid 0 while
    ignoring the petition paid +20)."""
    petition = petition or {}
    row = (getattr(world, "vassals", {}) or {}).get(vassal_tag)
    if not row or str(row.get("lord") or "") != lord:
        return False
    if str(petition.get("subject") or "") != "province":
        return False
    region = str(petition.get("region") or "")
    if not region or region not in (row.get("granted_regions") or []):
        return False
    region_obj = (getattr(world, "regions", {}) or {}).get(region)
    return region_obj is not None and getattr(region_obj, "controller", "") == vassal_tag


def _province_lost_outside_the_lords_hands(world, lord: str, vassal_name: str,
                                           region: str) -> bool:
    """R1's waiver test for the refuse/lapse arm: the petitioned province is
    no longer the lord's AND not by the lord's own doing — it fell in war.
    False when the lord still holds it (an estate, a cooldown: his choice),
    when he ceded it to ANOTHER of his clients, or when it is a live estate
    of one of his marshals (respected abroad)."""
    region_obj = (getattr(world, "regions", {}) or {}).get(region)
    if region_obj is None:
        return False
    controller = str(getattr(region_obj, "controller", "") or "")
    if controller == lord or controller == vassal_name:
        return False
    other = (getattr(world, "vassals", {}) or {}).get(controller) or {}
    if other and str(other.get("lord") or "") == lord:
        return False
    for marshal in getattr(world, "marshals", {}).values():
        if (getattr(marshal, "nation", "") == lord
                and region in (getattr(marshal, "dotation_regions", []) or [])):
            return False
    return True


def _world_void_cause(world, vassal_name: str, region: str, key: str,
                      reason: str) -> str:
    """The cause clause for an eligibility refusal that is a change in the
    WORLD, not the lord's act (P3-1) — no trailing period, the client named
    through `_court_name` (R7). Contiguity gets its own sentence ("no longer
    adjoins": it did at issue, or the ladder would not have asked for it)."""
    vd = _court_name(world, vassal_name, article=True)
    if key == "contiguity":
        return (f"{region} no longer adjoins {vd}'s territory and cannot be "
                f"ceded to it")
    return f"{region} can no longer be ceded to {vd} ({str(reason).rstrip('.')})"


def _province_voided_by_the_world(world, lord: str, vassal_name: str,
                                  region: str) -> str:
    """IQ-7 review pass 2 (P3-1): the cause clause when the lord still HOLDS
    the petitioned province but the WORLD — not he — made it ungrantable:
    above all a contiguity break (the client lost its adjoining province to
    an enemy). "" when the province is grantable, is no longer the lord's
    (the controller arms own that), or is ungrantable by the lord's own act
    (`_GRANT_REFUSAL_LORDS_DOING`: an estate he endowed — his answer, priced
    as a refusal). The refuse arm and the lapse forecast mirror
    `_grant_verdict` through this, so Grant, Refuse and the lapse agree: a
    petition the world voided is withdrawn free on all three. Pure."""
    region_obj = (getattr(world, "regions", {}) or {}).get(region)
    if region_obj is None or str(getattr(region_obj, "controller", "") or "") != lord:
        return ""
    key, reason = _grant_region_refusal(world, vassal_name, region, lord)
    if not key or key in _GRANT_REFUSAL_LORDS_DOING:
        return ""
    return _world_void_cause(world, vassal_name, region, key, reason)


def _withdrawn(message: str) -> dict:
    """A petition whose re-validation failed at answer time for a cause
    outside the lord's hands: nothing is charged and no refusal penalty
    applies — the petition is withdrawn."""
    return {"success": False, "withdrawn": True, "outcome": "withdrawn",
            "message": message}


def _stands(message: str) -> dict:
    """IQ-7 review R2 ([03]/[35]): a Grant the lord cannot make GOOD ON —
    he cannot pay, or he gave the province elsewhere by his own hand — has
    not answered the petition. Nothing is charged and nothing is consumed:
    the petition STANDS until the turn ends, when only a refusal or the
    lapse can end it at the quoted price. (The old rule withdrew it free —
    a player who spent his DP on ordinary verbs and pressed Grant escaped
    the −10 / −20 that Refuse and the lapse charge.)"""
    return {"success": False, "stands": True, "outcome": "stands",
            "message": message}


def _grant_verdict(world, lord: str, vassal_name: str, petition: dict) -> tuple:
    """The ONE re-validation every Grant surface reads — `grant_petition`
    (the authority), `petition_grant_availability` (the button's honest
    state) and `reprice_petition` (the quote) — in this order: the row, the
    lord, THE DEED (R1, before any cooldown or DP check), the fixed subject,
    the DP. Returns `(kind, message)` with kind in
    {"ok", "fulfilled", "withdrawn", "stands"}. Pure.

    Pass 2 (P3-1): `stands` is for the LORD'S OWN doing only — he cannot pay,
    he gave the province elsewhere, he endowed it as an estate, a grant of
    his is still settling. An eligibility refusal that is a change in the
    world (`_grant_region_refusal`'s keys outside `_GRANT_REFUSAL_LORDS_
    DOING` — contiguity: the client lost its adjoining province) is
    `withdrawn`, free. (The 7d10e20c arms, which withdrew every
    ungrantable province, were retired by IQ-7 review R1.)"""
    petition = petition or {}
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    vd_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    vd = _court_name(world, vassal_name, article=True)
    ld_cap = _court_name(world, lord, article=True, capitalize=True)
    ld = _court_name(world, lord, article=True)
    if not row:
        return ("withdrawn", f"{vd_cap} is no longer a vassal — the petition is withdrawn.")
    if str(row.get("lord") or "") != lord:
        return ("withdrawn", f"{vd_cap} no longer answers to {ld} — the petition is withdrawn.")
    subject = str(petition.get("subject") or "")
    region = str(petition.get("region") or "")
    if subject == "province":
        if petition_is_fulfilled(world, vassal_name, lord, petition):
            return ("fulfilled",
                    f"{region} has already passed to {vd} by our own hand — "
                    f"granting it honours the petition.")
        cooldown = int(row.get("grant_cooldown", 0) or 0)
        region_obj = (getattr(world, "regions", {}) or {}).get(region)
        controller = str(getattr(region_obj, "controller", "") or "") if region_obj else ""
        if region_obj is None:
            return ("withdrawn", f"{region} is not a known province — the petition is withdrawn.")
        if controller == vassal_name:
            return ("withdrawn", f"{vd_cap} already holds {region} — the petition is withdrawn.")
        if controller != lord:
            if _province_lost_outside_the_lords_hands(world, lord, vassal_name, region):
                return ("withdrawn",
                        f"{region} can no longer be ceded to {vd} — it fell to "
                        f"another power; the petition is withdrawn.")
            return ("stands",
                    f"{region} was given elsewhere by our own hand — it cannot be "
                    f"ceded to {vd}. The petition stands until the turn ends, and "
                    f"a lapse is a refusal.")
        # P3-1 (pass 2): the eligibility refusals are CLASSIFIED. Only
        # the lord's own act (an estate he endowed) leaves the petition
        # standing at the refusal's price; a change in the world — the
        # CLIENT lost the province that adjoined this one — withdraws it
        # free, exactly as a province lost in war does.
        key, reason = _grant_region_refusal(world, vassal_name, region, lord)
        if key and key not in _GRANT_REFUSAL_LORDS_DOING:
            cause = _world_void_cause(world, vassal_name, region, key, reason)
            return ("withdrawn", f"{cause} — the petition is withdrawn.")
        if key:
            return ("stands",
                    f"{region} cannot be ceded to {vd} now ({reason.rstrip('.')}) — "
                    f"the petition stands until the turn ends, and a lapse is a "
                    f"refusal.")
        if cooldown > 0:
            return ("stands",
                    f"A grant to {vd} is still being settled ({cooldown} "
                    f"turn{'s' if cooldown != 1 else ''} remaining) — the petition "
                    f"stands until the turn ends, and a lapse is a refusal.")
    elif subject == "relief":
        if int(vassal_tribute_owed(world, vassal_name)) <= 0:
            return ("withdrawn", f"{vd_cap} pays no tribute now — there is nothing to "
                                 f"remit; the petition is withdrawn.")
    else:
        return ("withdrawn", "The petition names nothing that can be granted — "
                             "it is withdrawn.")
    if _dp_available(world, lord) < PETITION_DP_COST:
        return ("stands",
                f"{ld_cap} cannot spare the diplomatic point — the petition "
                f"stands until the turn ends; keep {PETITION_DP_COST} DP to grant "
                f"it, or refuse it.")
        return ("withdrawn", f"{ld_cap} cannot spare the diplomatic point — the "
                             f"petition is withdrawn.")
    return ("ok", "")


def petition_grant_verdict(world, lord: str, vassal_tag: str,
                           petition: dict) -> tuple:
    """The four-way re-validation, public: `(kind, message)` with kind in
    {"ok", "fulfilled", "withdrawn", "stands"} — what `grant_petition` will
    do if pressed now. The executor branches on it: only "stands" leaves
    the petition pending; every other kind is answered and retired."""
    return _grant_verdict(world, lord, vassal_tag, petition)


def petition_grant_availability(world, lord: str, vassal_tag: str,
                                petition: dict) -> tuple:
    """IQ-7 review R2: the Grant option's HONEST availability, `(enabled,
    reason)`, derived at every read from the same verdict the grant applies
    — never baked at issue (a petition is issued right after the lord's DP
    regenerates, so a flag stamped then would always read enabled: the IGR-2
    trap).

    `enabled` means "pressing Grant ENDS the petition": True for an
    ordinary grant, a fulfilled one (the press honours the deed) and a moot
    one (the press retires it, withdrawn free — the reason says so); False
    ONLY for the `stands` verdict — the lord cannot pay, or gave the
    province elsewhere by his own hand — where the press would bounce and
    the petition stays until the turn ends ([12]: only the DP arm may stay
    pending; a moot petition must still retire). `reason` carries the
    verdict's own sentence for every non-ordinary kind."""
    kind, message = _grant_verdict(world, lord, vassal_tag, petition)
    if kind == "ok":
        return (True, "")
    return (kind != "stands", message)


def reprice_petition(world, lord: str, vassal_tag: str, petition: dict) -> Optional[dict]:
    """IQ-7 review R4 ([11]/[34]/[16]/[04]): re-price the STORED subject from
    live state. Never re-runs the ladder (the ladder can change the SUBJECT
    mid-turn — a province captured this turn outranks relief — and the
    stored petition is what the answer applies; re-deciding would show one
    ask and grant another, or open a free exit from the refusal price).

    Returns the re-priced petition dict — the `petition_terms` keys, plus
    `clauses`, `grant_line` / `refuse_line` / `lapse_line`,
    `talleyrand_assessment`, `talleyrand_text`, `option_descriptions` and
    `availability` — for the transport to write back into
    `context.proposal.petition`, `popup_payload.clauses`, the option
    descriptions and `talleyrand_text` on every read, and for the answer
    handler to run immediately before `grant_petition` so quote == applied.

    None = withdraw, ONLY for: the row gone, the lord changed, the fixed
    province no longer grantable outside the lord's hands (R1: it fell in
    war; pass 2 P3-1: he holds it but the world voided it — the client lost
    its adjoining province), or a relief whose live tribute is 0. A petition the lord cannot make good on by his
    OWN doing (no DP, the province given elsewhere) is returned with its
    Grant disabled and the reason — it stands until the turn ends.
    """
    petition = petition or {}
    kind, message = _grant_verdict(world, lord, vassal_tag, petition)
    if kind == "withdrawn":
        return None
    subject = {k: petition.get(k) for k in ("subject", "region", "in_design",
                                            "loyalty_gain", "income",
                                            "tribute_per_turn", "collections",
                                            "price", "forecast")
               if k in petition}
    terms = _price_petition(world, lord, vassal_tag, subject,
                            fulfilled=(kind == "fulfilled"))
    enabled, reason = petition_grant_availability(world, lord, vassal_tag, petition)
    terms["availability"] = {"enabled": bool(enabled), "reason": str(reason)}
    clauses = [terms.get("design_note"), terms.get("grant_line"),
               terms.get("refuse_line"), terms.get("lapse_line")]
    terms["clauses"] = [str(c).strip() for c in clauses if c and str(c).strip()]
    terms["talleyrand_assessment"] = f"{terms['grant_line']} {terms['refuse_line']}"
    terms["option_descriptions"] = [terms["grant_line"], terms["refuse_line"]]
    terms["talleyrand_text"] = _petition_dialogue_text(world, vassal_tag, terms)
    return terms


def _petition_dialogue_text(world, vassal_name: str, terms: dict) -> str:
    """The dialogue body exactly as `ai_diplomacy._build_client_petition_
    dialogue` composes it, from the re-priced terms — so a re-quote can
    rewrite `talleyrand_text` byte-for-byte in the builder's shape.

    Pass 2 (P3-2): the court carries its ARTICLE exactly as the builder's
    head does — "a petition from the Kingdom of Italy. The Kingdom of Italy
    petitions…" (R10). This writer composed the bare name, and the refresh
    seam writes its output over `talleyrand_text` at every read, so the
    delivered article was undone by the first `status`."""
    from backend.game_logic.mailbox_payloads import client_petition_assessment
    court = _court_name(world, vassal_name, article=True)
    court_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    diplomats = getattr(world, "diplomats", {}) or {}
    diplomat = diplomats.get(vassal_name)
    diplomat_name = diplomat.name if diplomat else f"the envoy of {court}"
    subject = str(terms.get("subject") or "")
    if subject == "province":
        ask = f"{court_cap} petitions the Emperor for a province."
    elif subject == "relief":
        ask = f"{court_cap} petitions the Emperor for relief from its tribute."
    else:
        ask = f"{court_cap} petitions the Emperor."
    body = "\n".join(f"  {line}" for line in terms.get("clauses") or [])
    assessment = client_petition_assessment({"petition": terms})
    return (f"Sire, {diplomat_name} brings a petition from {court}. {ask}"
            f"\n\n{body}\n\n{assessment}")


# ─── R7: ONE gate for the producer and the card ───────────────────────────

_GATE_COPY = {
    # P4-2 (pass 2): not a gate — the card's arm while the ask is unanswered.
    "pending": "petition on the desk",
    "eligible": "may petition",
    "loyalty": "no standing to petition",
    "grace": "{n} turn{s} until it may ask",
    "cadence": "{n} turn{s} until it may ask",
    "disrupted": "a province is disrupted",
    "dp": "the court cannot spare the diplomatic point",
    "remission": "relief running, {r} collection{rs}",
    "bonded": "bonded — nothing to ask",
    "no_subject": "nothing to ask for",
    "dormant": "no petitions on this board",
    "no_row": "not a client",
}


def _petition_gate(world, lord: str, vassal_name: str, *, turn: int,
                   projected: bool, disrupted=None,
                   waive_timing: bool = False) -> tuple:
    """Gates (a)–(g) in the producer's own order. Returns
    `(reason_key, turns_until, terms)`: `reason_key` is the FIRST failing
    gate ("eligible" when none fails), `turns_until` the number of END TURNS
    until every TIMED gate clears (0 when they have), `terms` the priced ask
    when gate (g) was reached and found one, else None.

    `projected=False` is the producer's read at ITS turn (after the advance
    increments it; DP read live; a remission blocks while `remission_left`
    > 0). `projected=True` is the Vassals card's read at the CURRENT turn,
    forecasting the NEXT advance: the grace and cadence clear at the run
    into `turn + k`, a remission of r blocks the next r advances (the
    collection that consumes its last count runs AFTER the producer, so the
    ask comes at the (r+1)th end turn — the [20] off-by-one), and gate (e)
    is skipped because DP regenerates BEFORE the producer runs (a card that
    read today's spent DP would forecast a block the advance never sees).

    GE-3 `waive_timing=True` (`present_pending_asks`, the summons of the
    Congress of Paris): the TIMED gates (b) grace and (c) cadence are waived
    — a satellite with a pending ask presents it at the summons whatever
    its clock. Every other gate holds except (e), which the summons also
    waives (see `present_pending_asks` for why); (f) a standing remission
    is DATA, not a clock, and still blocks.
    """
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    if not row or str(row.get("lord") or "") != lord:
        return ("no_row", 0, None)
    threshold = 1 if projected else 0
    # (a) standing — the card reads tomorrow's (SR-5a, see the note above).
    standing = int(row.get("loyalty", 0) or 0)
    if projected:
        standing += int(forecast_vassal_loyalty(world, lord, vassal_name)
                        .get("forecast", 0) or 0)
    if standing < PETITION_LOYAL_MIN:
        return ("loyalty", 0, None)
    # (b) grace / (c) cadence / (f) remission — the timed gates, each as the
    # number of end turns until it clears.
    created = int(row.get("created_turn", 0) or 0)
    grace_n = created + PETITION_GRACE_TURNS - int(turn)
    stamped = row.get("petitioned_turn")
    cadence_n = 0 if stamped is None else int(stamped) + PETITION_INTERVAL_TURNS - int(turn)
    remission = int(row.get("remission_left", 0) or 0)
    remission_n = 0 if remission <= 0 else (remission + 1 if projected else remission)
    timed = max(0, grace_n, cadence_n, remission_n)
    if grace_n > threshold and not waive_timing:
        return ("grace", timed, None)
    if cadence_n > threshold and not waive_timing:
        return ("cadence", timed, None)
    # (d) no disrupted province
    if disrupted is None:
        disrupted = world.get_disrupted_regions()
    if any(r in disrupted for r in world.get_nation_regions(vassal_name)):
        return ("disrupted", timed, None)
    # (e) the lord can pay — the producer's live read; skipped by the card
    # and at the Congress's summons (`waive_timing`, see present_pending_asks)
    if (not projected and not waive_timing
            and _dp_available(world, lord) < PETITION_DP_COST):
        return ("dp", timed, None)
    # (f) no remission standing
    if remission_n > threshold:
        return ("remission", timed, None)
    # (g) a subject
    terms = petition_terms(world, vassal_name)
    if terms is None:
        relation = _lord_relation(world, vassal_name, lord)
        return ("bonded" if relation >= PETITION_BOND_CAP else "no_subject", timed, None)
    return ("eligible", timed, terms)


def petition_gate_verdict(world, lord: str, vassal_tag: str, *,
                          turn: Optional[int] = None,
                          projected: bool = True) -> tuple:
    """IQ-7 review R7 ([08]/[20]): `(eligible, reason_key, turns_until)` —
    the ONE gate predicate the producer (`process_vassal_petitions`, via the
    same `_petition_gate`) and the Vassals card (`petition_standing_keys`)
    share, so the card can never promise a petition the producer will not
    issue. Defaults to the card's projection of the NEXT advance from the
    current turn; the producer passes its own turn with `projected=False`.
    The per-lord cap (one petition per lord per turn) is known only at
    issue and is not a per-client gate — an eligible client "may petition"
    at the turn's end."""
    if not petitions_live(world):
        return (False, "dormant", 0)
    if turn is None:
        turn = int(getattr(world, "current_turn", 0) or 0)
    key, turns, _terms = _petition_gate(world, lord, vassal_tag, turn=int(turn),
                                        projected=bool(projected))
    return (key == "eligible", key, int(turns))


def _gate_copy(key: str, turns: int, remission: int) -> str:
    # NOT named `template`: the FA-N30 producer census is scope-blind and
    # resolves every `template = ...` in this module against the vassal-break
    # `queue_dispatch_event(world, template, ...)` call (it read these ten
    # standing strings as unrenderable dispatch types).
    gate_line = _GATE_COPY.get(key, key)
    n = int(turns)
    r = int(remission)
    return gate_line.format(n=n, s="" if n == 1 else "s",
                           r=r, rs="" if r == 1 else "s")


def _petition_dialogue_parties(world, dialogue: dict) -> tuple:
    """`(vassal, lord)` of a client-petition dialogue — the ONE read of who
    asked whom (the terms' own `proposer_nation` / `target_nation`, then the
    context's `source_nation`, then the dialogue's `target_nation`; the lord
    defaults to the player, the only lord whose petitions ride a dialogue).
    Shared by `lapsing_petitions` and `petition_on_the_desk`."""
    ctx = (dialogue or {}).get("context") or {}
    terms = ctx.get("proposal") or {}
    if not isinstance(terms, dict):
        terms = {}
    vassal = str(terms.get("proposer_nation") or ctx.get("source_nation")
                 or (dialogue or {}).get("target_nation") or "")
    lord = str(terms.get("target_nation")
               or getattr(world, "player_nation", "France"))
    return (vassal, lord)


def petition_on_the_desk(world, vassal_name: str, lord: Optional[str] = None) -> bool:
    """IQ-7 review pass 2 (P4-2): True while a client petition FROM this
    vassal is on the dialogue manager — current or queued — i.e. asked and
    not yet answered. `lord`, when given, must be the petition's lord too.
    Pure; reads the manager, never the row (the `petitioned_turn` stamp
    outlives the answer)."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return False
    on_the_desk = [dm.peek(), *dm.iter_queue()]   # the current one AND the queue
    for dialogue in on_the_desk:
        if not (isinstance(dialogue, dict) and is_client_petition(dialogue)):
            continue
        vassal, petition_lord = _petition_dialogue_parties(world, dialogue)
        if vassal == vassal_name and (lord is None or petition_lord == lord):
            return True
    return False


def regions_under_petition(world, lord: str, *, except_vassal: str = "") -> set:
    """DD1-2: the provinces named by the client petitions standing on the
    desk (current or queued) that ask `lord` — the ladder skips them for the
    next client, so one province is never promised to two. Pure."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return set()
    out = set()
    for dialogue in [dm.peek(), *dm.iter_queue()]:
        if not (isinstance(dialogue, dict) and is_client_petition(dialogue)):
            continue
        vassal, petition_lord = _petition_dialogue_parties(world, dialogue)
        if petition_lord != lord or vassal == except_vassal:
            continue
        terms = ((dialogue.get("context") or {}).get("proposal") or {})
        petition = terms.get("petition") if isinstance(terms, dict) else None
        if not isinstance(petition, dict) or str(petition.get("subject") or "") != "province":
            continue
        region = str(petition.get("region") or "")
        if region:
            out.add(region)
    return out


def petition_standing_keys(world, vassal_name: str) -> dict:
    """Display-only keys for the Vassals tab (GR6 — nothing reads them
    back): the remission, the standing to petition, the turns until the next
    petition may be asked, and the bond the relation term is worth. The
    relation term was shown nowhere before IQ-7.

    IQ-7 review R7: `standing` reads "may petition" ONLY when every gate
    (a)–(g) passes at the next advance — otherwise the blocking reason, in
    `_GATE_COPY`'s vocabulary, with `standing_key` as the machine key the
    renderer branches on; `next_petition_in` counts END TURNS through the
    same gate (a relief remission of r is r+1, never r). "Standing" means
    ONE thing on the card — the standing to petition (loyalty ≥ 60); the
    relation term is the BOND. Empty on a world where petitions are not
    live (the School of War) — the card then carries no
    petition keys at all, so it cannot forecast what the producer will
    never issue ([36]).

    Pass 2 (P4-2): while this client's petition is ON THE DESK (current or
    queued on the dialogue manager, `petition_on_the_desk`) `standing` reads
    "petition on the desk" with `standing_key: "pending"` — the cadence it
    stamped at issue is true of the NEXT ask and read, beside an unanswered
    one in Envoys, as "8 turns until it may ask". `next_petition_in` keeps
    the gate's count (the next ask); the renderer draws every non-"may
    petition" standing amber, so the client needs no change."""
    if not petitions_live(world):
        return {}
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
    lord = str(row.get("lord") or "")
    turn = int(getattr(world, "current_turn", 0) or 0)
    relation = _lord_relation(world, vassal_name, lord) if lord else 0
    modifier = _standing(relation)
    remission = int(row.get("remission_left", 0) or 0)
    key, turns, _terms = _petition_gate(world, lord, vassal_name, turn=turn,
                                        projected=True)
    if lord and petition_on_the_desk(world, vassal_name, lord):
        key = "pending"
    if modifier > 0:
        honoured = relation // PETITION_RELATION_STEP
        bond = (f"{modifier:+d}/turn — a bond worth {_number_word(honoured)} "
                f"honoured petition{'s' if honoured != 1 else ''} "
                f"(bond {relation})")
    elif modifier < 0:
        bond = f"{modifier:+d}/turn — bond spent ({relation})"
    else:
        bond = "no bond yet — each petition honoured is worth +1/turn"
    return {
        "remission_left": int(remission),
        "standing": _gate_copy(key, turns, remission),
        "standing_key": str(key),
        "next_petition_in": int(turns),
        "bond": bond,
        "relation": int(relation),
        "relation_modifier": int(modifier),
    }


def _log_petition_answer(world, *, vassal_name: str, lord: str, subject: str,
                         region: str, outcome: str, penalty: bool,
                         loyalty_before: int, loyalty_after: int,
                         relation_before: int, relation_after: int) -> None:
    if not hasattr(world, "log_event"):
        return
    world.log_event({
        "type": "client_petition_answered",
        "vassal": vassal_name,
        "lord": lord,
        "subject": subject,
        "region": region or None,
        "outcome": outcome,
        "penalty": bool(penalty),
        "loyalty_before": int(loyalty_before),
        "loyalty_after": int(loyalty_after),
        "relation_before": int(relation_before),
        "relation_after": int(relation_after),
    })


def _bond_line(relation_before: int, relation_after: int, owner: str = "") -> str:
    # Row FUN, FUN-5 (Dec 12, 2026) — FUN4-59's sibling: the figure names
    # whose bond it is; a bare "bond 0 → −20" was read as a marshal's.
    # FUN5-33: "(−1 a turn)" read as the bond itself moving a point a turn;
    # it is what the bond is worth in loyalty, each turn. FUN5-63: where no
    # court stands just before it to be "its", the court is named (`owner`).
    whose = f"{owner}'s" if owner else "its"
    return (f"{whose} bond with us {relation_before} → {relation_after} "
            f"({_standing(relation_after):+d} loyalty a turn)")


def _honour_fulfilled(world, vassal_name: str, lord: str, petition: dict,
                      how: str) -> dict:
    """R1's outcome `fulfilled`, applied ONCE whichever answer reaches it
    (Grant, Refuse or the lapse — each consumes the dialogue): the capped
    bond step, no DP (the cede paid its own), no second loyalty gain (the
    cede paid that too), logged once with its own one-liner arm — never a
    refusal."""
    petition = petition or {}
    row = world.vassals[vassal_name]
    region = str(petition.get("region") or "")
    relation_before = _lord_relation(world, vassal_name, lord)
    step = _bond_step(relation_before)
    loyalty = int(row.get("loyalty", 0) or 0)
    if step > 0:
        from backend.game_logic.diplomatic_dialogue import modify_relation_booked
        modify_relation_booked(world, vassal_name, lord, step,
                               "vassal_petition", vassal_name, lord)
    relation_after = _lord_relation(world, vassal_name, lord)
    vd = _court_name(world, vassal_name, article=True)
    message = (f"{region} has already passed to {vd} by our own hand — the "
               f"petition is honoured: {_bond_line(relation_before, relation_after, owner=vd)}. "
               f"Nothing more is charged.")
    _log_petition_answer(
        world, vassal_name=vassal_name, lord=lord, subject="province",
        region=region, outcome="fulfilled", penalty=False,
        loyalty_before=loyalty, loyalty_after=loyalty,
        relation_before=relation_before, relation_after=relation_after)
    return {
        "success": True,
        "outcome": "fulfilled",
        "fulfilled": True,
        "penalty": False,
        "how": how,
        "subject": "province",
        "region": region or None,
        "loyalty_gain": 0,
        "loyalty_before": int(loyalty),
        "loyalty_after": int(loyalty),
        "relation_before": int(relation_before),
        "relation_after": int(relation_after),
        "relation_step": int(step),
        "dp_charged": 0,
        "remission_left": int(row.get("remission_left", 0) or 0),
        "remitted_price": 0,
        "message": message,
    }


def grant_petition(world, vassal_name: str, lord: str, petition: dict) -> dict:
    """Honour a client's petition. Re-validates at ANSWER time through
    `_grant_verdict` — the row still exists, it still answers to `lord`,
    THE DEED first (R1: a province already ceded by the lord's own verb
    FULFILS the petition — the capped bond step, no DP, no second gain),
    the fixed subject, the lord can pay. Outcomes: `granted`, `fulfilled`,
    `withdrawn` (a cause outside the lord's hands — nothing charged, no
    penalty) or `stands` (R2: the lord cannot pay, or gave the province
    elsewhere himself — nothing charged, nothing consumed; the petition
    stands until the turn ends and lapses at the quoted price).

    THE PROVINCE: `grant_region_to_vassal`, unchanged — it charges its own
    DP, applies its own worth-scaled gain and records `granted_regions` (a
    WAR rebellion reclaims it). THE RELIEF: 1 DP, loyalty +PETITION_RELIEF_
    LOYALTY blunted like invest, `remission_left = REMISSION_COLLECTIONS`.
    Both: the relation rises by the capped bond step. The result's
    `loyalty_gain` and message carry the REALISED delta (`after − before`,
    R4 — never the raw constant), and a province's message names the R5
    parts from the same dict the quote was built from. GR5: keyed on the
    row's lord, so an AI lord grants through this same function.
    """
    petition = petition or {}
    kind, verdict_message = _grant_verdict(world, lord, vassal_name, petition)
    if kind == "withdrawn":
        return _withdrawn(verdict_message)
    if kind == "stands":
        return _stands(verdict_message)
    if kind == "fulfilled":
        return _honour_fulfilled(world, vassal_name, lord, petition, how="granted")

    row = world.vassals[vassal_name]
    subject = str(petition.get("subject") or "")
    region = str(petition.get("region") or "")
    vd = _court_name(world, vassal_name, article=True)
    vd_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    priced = _price_petition(world, lord, vassal_name,
                             {"subject": subject, "region": region})
    relation_before = _lord_relation(world, vassal_name, lord)
    step = _bond_step(relation_before)
    loyalty_before = int(row.get("loyalty", 0) or 0)
    remitted_price = 0
    if subject == "province":
        result = grant_region_to_vassal(world, vassal_name, region, actor=lord)
        if not result.get("success"):
            message = str(result.get("message")
                          or "The province could not be ceded")
            return _stands(f"{message.rstrip('.')} — the petition stands until "
                           f"the turn ends, and a lapse is a refusal.")
            return _withdrawn(f"{message.rstrip('.')} — the petition is withdrawn.")
        dp_charged = int(GRANT_DP_COST)
    else:
        tribute_now = int(vassal_tribute_owed(world, vassal_name))
        charge = _charge_dp(world, lord, PETITION_DP_COST)
        if not charge["ok"]:
            ld_cap = _court_name(world, lord, article=True, capitalize=True)
            return _stands(f"{ld_cap} cannot spare the diplomatic point — the "
                           f"petition stands until the turn ends; keep "
                           f"{PETITION_DP_COST} DP to grant it, or refuse it.")
            return _withdrawn(f"{ld_cap} cannot spare the diplomatic point — the "
                              f"petition is withdrawn.")
        # GE-3: × the Congress's stakes — the figure `_price_petition` quoted.
        gain_raw = int(_relief_gain_raw(world, lord))
        row["loyalty"] = int(min(LOYALTY_MAX, loyalty_before + gain_raw))
        row["remission_left"] = int(REMISSION_COLLECTIONS)
        remitted_price = int(tribute_now * REMISSION_COLLECTIONS)
        dp_charged = int(PETITION_DP_COST)
    if step > 0:
        from backend.game_logic.diplomatic_dialogue import modify_relation_booked
        modify_relation_booked(world, vassal_name, lord, step,
                               "vassal_petition", vassal_name, lord)
    relation_after = _lord_relation(world, vassal_name, lord)
    loyalty_after = int(row.get("loyalty", 0) or 0)
    gain = int(loyalty_after - loyalty_before)
    bond_line = _bond_line(relation_before, relation_after)
    loyalty_line = f"{vd_cap}'s loyalty +{gain} ({loyalty_before} → {loyalty_after})"
    if gain <= 0 and loyalty_before >= LOYALTY_MAX:
        loyalty_line = (f"{vd_cap}'s loyalty +0 ({loyalty_before} → {loyalty_after}, "
                        f"already full)")
    if subject == "province":
        message = (f"{region} is ceded to {vd}. {loyalty_line}; {bond_line}. "
                   f"Cost: {dp_charged} DP. "
                   f"{province_price_line(priced['price_parts'], vd)}")
    else:
        message = (f"{vd_cap}'s tribute is remitted for "
                   f"{REMISSION_COLLECTIONS} collections ({remitted_price}g "
                   f"forgone). {loyalty_line}; {bond_line}. Cost: {dp_charged} DP.")
    _log_petition_answer(
        world, vassal_name=vassal_name, lord=lord, subject=subject,
        region=region, outcome="granted", penalty=False,
        loyalty_before=loyalty_before, loyalty_after=loyalty_after,
        relation_before=relation_before, relation_after=relation_after)
    return {
        "success": True,
        "outcome": "granted",
        "fulfilled": False,
        "subject": subject,
        "region": region or None,
        "loyalty_gain": int(gain),
        "loyalty_before": int(loyalty_before),
        "loyalty_after": int(loyalty_after),
        "relation_before": int(relation_before),
        "relation_after": int(relation_after),
        "relation_step": int(step),
        "dp_charged": int(dp_charged),
        "remission_left": int(row.get("remission_left", 0) or 0),
        "remitted_price": int(remitted_price),
        "price_parts": priced.get("price_parts"),
        "message": message,
    }


def refuse_petition(world, vassal_name: str, lord: str, petition: dict,
                    how: str) -> dict:
    """Refuse a client's petition — `how` is "refused" (the lord said no) or
    "unanswered" (it lapsed). Loyalty −PETITION_REFUSAL_LOYALTY (never
    blunted) and the relation −PETITION_RELATION_STEP; a lapse is charged
    like a refusal (IQ-7: an unanswered petition is refused).

    IQ-7 review R1: consults `petition_is_fulfilled` FIRST — a province the
    lord already ceded by his own verb is honoured (outcome `fulfilled`),
    never refused; and the price is waived (`withdrawn`) ONLY when the
    petitioned province became ungrantable outside the lord's hands — it fell
    in war, or (pass 2, P3-1) he still holds it but the WORLD voided the ask:
    the client lost the province that adjoined it (`_province_voided_by_the_
    world`, the same classification `_grant_verdict` applies to a Grant).
    A province he endowed on a marshal or gave to another client STAYS a
    refusal — that was his answer. The DP and the grant cooldown are never
    read here: a lord who spent his points has not been excused.

    NEVER touches `record_diplomatic_refusal`, `apply_rejection_cooldowns`
    or `record_schemer_peace_rejection`: a client's refused petition is not
    an AI-3 ladder refusal. A row that is gone, or answers to another lord
    now, is not penalised — the petition is moot.
    """
    if how not in ("refused", "unanswered"):
        raise ValueError(f"refuse_petition: how must be 'refused' or "
                         f"'unanswered', not {how!r}")
    petition = petition or {}
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    vd = _court_name(world, vassal_name, article=True)
    vd_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    if not row or str(row.get("lord") or "") != lord:
        return _withdrawn(f"{vd_cap}'s petition is moot — it no longer answers "
                          f"to {_court_name(world, lord, article=True)}.")
    if petition_is_fulfilled(world, vassal_name, lord, petition):
        return _honour_fulfilled(world, vassal_name, lord, petition, how=how)
    subject = str(petition.get("subject") or "")
    region = str(petition.get("region") or "")
    if subject == "province" and region:
        region_obj = (getattr(world, "regions", {}) or {}).get(region)
        controller = str(getattr(region_obj, "controller", "") or "") if region_obj else ""
        if region_obj is not None and controller == vassal_name:
            return _withdrawn(f"{vd_cap} already holds {region} — the petition is "
                              f"withdrawn; nothing is charged.")
        if region_obj is not None and controller != lord and \
                _province_lost_outside_the_lords_hands(world, lord, vassal_name, region):
            return _withdrawn(f"{region} can no longer be ceded to {vd} — it fell to "
                              f"another power; the petition is withdrawn and nothing "
                              f"is charged.")
        # P3-1 (pass 2): the lord still holds it, but the WORLD made it
        # ungrantable (the client lost the province that adjoined it) —
        # `_grant_verdict`'s own classification, mirrored: withdrawn free. An
        # estate the lord endowed stays a refusal — that was his answer.
        voided = _province_voided_by_the_world(world, lord, vassal_name, region)
        if voided:
            return _withdrawn(f"{voided} — the petition is withdrawn and nothing "
                              f"is charged.")
    penalty = True
    loyalty_before = int(row.get("loyalty", 0) or 0)
    relation_before = _lord_relation(world, vassal_name, lord)
    if penalty:
        # GE-3: × the Congress's stakes — the figure `_price_petition` and
        # `lapse_forecast` quoted (`_refusal_loyalty`, read live).
        row["loyalty"] = int(max(LOYALTY_MIN,
                                 loyalty_before - _refusal_loyalty(world, lord)))
        from backend.game_logic.diplomatic_dialogue import modify_relation_booked
        modify_relation_booked(world, vassal_name, lord, -PETITION_RELATION_STEP,
                               "vassal_petition", vassal_name, lord)
    loyalty_after = int(row.get("loyalty", 0) or 0)
    relation_after = _lord_relation(world, vassal_name, lord)
    ask = f"for {region}" if subject == "province" and region else "for relief"
    if not penalty:
        message = (f"{vd_cap}'s petition {ask} went unanswered and "
                   f"lapses; it costs nothing.")
    else:
        verb = ("went unanswered and lapses as a refusal"
                if how == "unanswered" else "is refused")
        message = (f"{vd_cap}'s petition {ask} {verb}: {vd}'s loyalty "
                   f"−{loyalty_before - loyalty_after} ({loyalty_before} → "
                   f"{loyalty_after}); {_bond_line(relation_before, relation_after)}. "
                   f"Nothing is charged.")
    _log_petition_answer(
        world, vassal_name=vassal_name, lord=lord, subject=subject,
        region=region, outcome=how, penalty=penalty,
        loyalty_before=loyalty_before, loyalty_after=loyalty_after,
        relation_before=relation_before, relation_after=relation_after)
    return {
        "success": True,
        "outcome": how,
        "fulfilled": False,
        "penalty": bool(penalty),
        "subject": subject,
        "region": region or None,
        "loyalty_before": int(loyalty_before),
        "loyalty_after": int(loyalty_after),
        "relation_before": int(relation_before),
        "relation_after": int(relation_after),
        "dp_charged": 0,
        "message": message,
    }


def lapse_forecast(world, vassal_name: str, lord: str, petition: dict) -> dict:
    """What `refuse_petition(how="unanswered")` WOULD do to this petition at
    the turn's end, without doing it — the priced line the end-turn gate,
    the rail notice and the lapse briefing quote (R8: a lapse is priced
    aloud). Keys: `outcome` in {"fulfilled", "withdrawn", "refused",
    "free"}, `penalised`, `loyalty_loss`, `bond_loss`, `price_line`."""
    petition = petition or {}
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    vd_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    region = str(petition.get("region") or "")
    base = {"vassal": vassal_name, "court": _court_name(world, vassal_name),
            "court_the": _court_name(world, vassal_name, article=True),
            "loyalty_loss": 0, "bond_loss": 0, "penalised": False}
    if not row or str(row.get("lord") or "") != lord:
        return {**base, "outcome": "withdrawn",
                "price_line": f"{vd_cap}'s petition is moot — a lapse costs nothing."}
    if petition_is_fulfilled(world, vassal_name, lord, petition):
        return {**base, "outcome": "fulfilled",
                "price_line": f"{region} is already ceded — the lapse closes the "
                              f"petition as honoured; nothing is charged."}
    subject = str(petition.get("subject") or "")
    if subject == "province" and region:
        region_obj = (getattr(world, "regions", {}) or {}).get(region)
        controller = str(getattr(region_obj, "controller", "") or "") if region_obj else ""
        if region_obj is not None and (
                controller == vassal_name
                or (controller != lord
                    and _province_lost_outside_the_lords_hands(world, lord, vassal_name, region))):
            return {**base, "outcome": "withdrawn",
                    "price_line": f"{region} is no longer ours to cede — a lapse "
                                  f"withdraws the petition; nothing is charged."}
        # P3-1 (pass 2): still ours, but voided by the world (contiguity) —
        # the same read `refuse_petition` makes, so forecast == applied.
        voided = _province_voided_by_the_world(world, lord, vassal_name, region)
        if voided:
            return {**base, "outcome": "withdrawn",
                    "price_line": f"{voided} — a lapse withdraws the petition; "
                                  f"nothing is charged."}
    loyalty = int(row.get("loyalty", 0) or 0)
    relation = _lord_relation(world, vassal_name, lord)
    # GE-3: × the Congress's stakes — the same `_refusal_loyalty` the lapse
    # charges through `refuse_petition` (forecast == applied).
    loyalty_loss = loyalty - max(LOYALTY_MIN, loyalty - _refusal_loyalty(world, lord))
    bond_loss = relation - max(_RELATION_FLOOR, relation - PETITION_RELATION_STEP)
    stakes = _petition_stakes(world, lord)
    raised = (f"; the loyalty stakes are ×{stakes} while the Congress of "
              f"Paris sits" if stakes > 1 else "")
    return {**base, "outcome": "refused", "penalised": True,
            "loyalty_loss": int(loyalty_loss), "bond_loss": int(bond_loss),
            "price_line": (f"{vd_cap} — −{loyalty_loss} loyalty / −{bond_loss} bond "
                           f"(a lapse is a refusal{raised})")}


def client_petition_notice(sender: str, petition: dict) -> tuple:
    """The rail row a client petition raises on arrival — (title, body).
    IQ-7 review R8(a): the rail is the ONE surface every player sees on
    arrival, so it states the rule and the price the lapse applies, from the
    petition's own terms (the SAME figures `refuse_petition` charges), read
    off the row's own `lapse_counts_as_refusal` so the copy stays honest."""
    from backend.display_names import with_definite_article
    petition = petition if isinstance(petition, dict) else {}
    dp = int(petition.get("dp_cost", 1) or 1)
    if bool(petition.get("lapse_counts_as_refusal", True)):
        loy = int(petition.get("refusal_loyalty", 10) or 10)
        rel = int(petition.get("relation_refusal_step", 20) or 20)
        stakes = int(petition.get("loyalty_stakes", 1) or 1)
        raised = (f" (×{stakes} while the Congress of Paris sits)" if stakes > 1 else "")
        lapse = (f"Left unanswered it counts as a refusal: −{loy} "
                 f"loyalty{raised}, −{rel} bond.")
    else:
        lapse = (str(petition.get("lapse_line") or "").strip()
                 or "Left unanswered it lapses at the end of the turn.")
    who = with_definite_article(sender)
    return (f"Petition from {who}",
            f"An envoy from {who} has arrived with a petition. Grant it (keep "
            f"{dp} DP in hand), or refuse it — it lapses at the end of the "
            f"turn. {lapse}")


def restate_petition_notices(world, lord: str) -> int:
    """GE-3 review #37: re-state every desk petition's rail row at its LIVE
    stakes — the summons doubles the lapse's loyalty cost and the
    dissolution halves it, and the row had kept the figure it was issued
    with (the end-turn gate, reading `lapse_forecast`, contradicted it).
    Mutates the standing row in place (its id, so no second bell). Returns
    the rows re-stated."""
    dm = getattr(world, "dialogue_manager", None)
    collector = getattr(world, "notifications", None)
    if dm is None or collector is None:
        return 0
    from backend.game_logic.formations import formed_display_name
    restated = 0
    for d in [dm.peek()] + list(dm.iter_queue()):
        if not isinstance(d, dict) or not is_client_petition(d):
            continue
        vassal, petition_lord = _petition_dialogue_parties(world, d)
        if not vassal or petition_lord != lord:
            continue
        terms = (d.get("context") or {}).get("proposal") or {}
        petition = terms.get("petition") if isinstance(terms, dict) else None
        if not isinstance(petition, dict):
            continue
        live = dict(petition)
        live["refusal_loyalty"] = int(_refusal_loyalty(world, lord))
        live["loyalty_stakes"] = int(_petition_stakes(world, lord))
        title, body = client_petition_notice(formed_display_name(world, vassal), live)
        for row in collector.get_pending():
            if row.get("type") == "diplomatic_proposal" and (
                    row.get("base_title") or row.get("title")) == title:
                row["message"] = body
                restated += 1
    return restated


def lapsing_petitions(world, lord: str) -> List[dict]:
    """Every pending petition to `lord` — current or queued on the dialogue
    manager — that would lapse at this turn's end, each with its priced
    line (`lapse_forecast`): `{vassal, court, court_the, price_line,
    outcome, penalised, loyalty_loss, bond_loss, dialogue_id}`. Read by the
    end-turn gate so it can name them ("1 petition will be REFUSED if you
    end the turn: Switzerland, −10 loyalty / −20 bond"). Pure."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return []
    out: List[dict] = []
    for d in [dm.peek()] + list(dm.iter_queue()):
        if not isinstance(d, dict) or not is_client_petition(d):
            continue
        vassal, petition_lord = _petition_dialogue_parties(world, d)
        if not vassal or petition_lord != lord:
            continue
        terms = (d.get("context") or {}).get("proposal") or {}
        if not isinstance(terms, dict):
            terms = {}
        petition = terms.get("petition") if isinstance(terms.get("petition"), dict) else {}
        entry = lapse_forecast(world, vassal, lord, petition)
        entry["dialogue_id"] = d.get("dialogue_id")
        out.append(entry)
    return out


def process_vassal_petitions(world) -> List[dict]:
    """The producer — runs once per turn between process_vassal_loyalty and
    check_vassal_rebellion. Walks `sorted(world.vassals)`, whatever the lord,
    and issues at most ONE petition per lord per turn.

    Eligibility (all must hold — `_petition_gate`, the ONE gate the Vassals
    card also reads): (a) loyal (>= PETITION_LOYAL_MIN); (b) past the grace
    since `created_turn`; (c) past the per-vassal cadence since
    `petitioned_turn`; (d) no province of the client's disrupted; (e) the
    lord can pay PETITION_DP_COST, read without charging; (f) no remission
    standing; (g) the ladder finds a subject. Then the cadence is stamped —
    whatever the answer — and the petition goes out: through the incoming-
    proposal transport for the player lord, resolved in place for an AI lord
    (GR5 — grant when payable, unless the province lies in the lord's OWN
    active acquire design; otherwise refuse, at the same prices). Returns
    `client_petition_answered` event dicts for the AI resolutions; the
    player's answers log from the executor. Dormant on the School of War
    (`petitions_live`, [36]).
    """
    if not petitions_live(world):
        return []
    vassals = getattr(world, "vassals", None) or {}
    if not vassals:
        return []
    events: List[dict] = []
    turn = int(getattr(world, "current_turn", 0) or 0)
    disrupted = world.get_disrupted_regions()
    asked_lords: set = set()

    for vassal_name in sorted(vassals):
        row = vassals.get(vassal_name)
        if not row:
            continue
        lord = str(row.get("lord") or "")
        if not lord or lord in asked_lords:
            continue
        key, _turns, terms = _petition_gate(world, lord, vassal_name, turn=turn,
                                            projected=False, disrupted=disrupted)
        if key != "eligible" or terms is None:
            continue

        asked_lords.add(lord)
        event = _issue_petition(world, vassal_name, lord, terms)
        if event is not None:
            events.append(event)
    return events


def _issue_petition(world, vassal_name: str, lord: str, terms: dict) -> Optional[dict]:
    """The producer's issuing block — ONE road for a petition to go out,
    shared by `process_vassal_petitions` (the end turn) and
    `present_pending_asks` (the Congress's summons, GE-3). The cadence is
    stamped whatever the answer; the player lord receives it through the
    incoming-proposal transport (returns None — the executor logs the
    answer); an AI lord answers in place (GR5 — grant when payable, unless
    the province lies in the lord's OWN active acquire design; otherwise
    refuse, at the same prices) and the `client_petition_answered` event
    dict is returned."""
    row = world.vassals[vassal_name]
    turn = int(getattr(world, "current_turn", 0) or 0)
    player = getattr(world, 'player_nation', 'France')
    row["petitioned_turn"] = int(turn)

    if lord == player:
        from backend.game_logic.ai_diplomacy import deliver_ai_proposal
        deliver_ai_proposal({
            "source": vassal_name,
            "recipient": lord,
            "proposal_type": CLIENT_PETITION_TYPE,
            "terms": {
                "type": CLIENT_PETITION_TYPE,
                "proposer_nation": vassal_name,
                "target_nation": lord,
                "demands": [],
                "sweeteners": [],
                "petition": terms,
            },
            "talleyrand_assessment": (
                f"{terms['grant_line']} {terms['refuse_line']}"),
            "decision_reason": "client_petition",
            "_force_send": True,
        }, world)
        return None

    # GR5 — an AI lord answers in place: no dialogue, notification or
    # mailbox. It grants what it can pay for, unless the province lies
    # in its own active acquire design.
    grant = True
    if terms["subject"] == "province":
        from backend.game_logic.agendas import get_active_agenda
        view = get_active_agenda(lord, world)
        if (view is not None and not view.survival
                and view.type == "acquire_regions"
                and terms["region"] in set(view.regions)):
            grant = False
    if grant:
        result = grant_petition(world, vassal_name, lord, terms)
        # An AI lord has no turn to let a petition STAND through (R2's
        # outcome for a lord who cannot make good on a Grant); GR5
        # maps it to the refusal at the same price the player would pay.
        if str(result.get("outcome") or "") == "stands":
            result = refuse_petition(world, vassal_name, lord, terms,
                                     how="refused")
    else:
        result = refuse_petition(world, vassal_name, lord, terms,
                                 how="refused")
    return {
        "type": "client_petition_answered",
        "vassal": vassal_name,
        "lord": lord,
        # `nation` keys the dispatch relevance filter — the lord's.
        "nation": lord,
        "subject": terms["subject"],
        "region": terms.get("region"),
        "outcome": str(result.get("outcome") or ""),
        "message": str(result.get("message") or ""),
    }


def present_pending_asks(world, lord: str) -> List[str]:
    """GE-3 §2.3 — "every satellite with a pending ask presents it" at the
    summons of the Congress of Paris. Returns the vassals that presented a
    petition NOW (sorted), for the summons' own report.

    For every satellite of `lord`, in `sorted(world.vassals)` order: the
    IQ-7 gate (`_petition_gate`) with `waive_timing=True`, and each eligible
    ask goes out through the producer's own issuing block
    (`_issue_petition`), which stamps `petitioned_turn` — so the end-turn
    producer skips these clients by cadence and nobody is asked twice.

    Deliberate waivers, recorded:
    - the TIMED gates (b) grace and (c) cadence: the summons is the moment
      the bills come due, whatever each client's clock says;
    - the producer's ONE-PETITION-PER-LORD rule: at the summons every
      client with an ask presents it at once — that is the bill, and it is
      the player's own act that calls them in;
    - gate (e), the lord can pay the DP. `congress.summon` presents the
      bills BEFORE the executor charges the summons' 2 DP, so the live read
      would be of a purse the summons is about to spend; and with the
      one-per-lord rule waived a per-client read of one purse proves
      nothing (N asks, one DP). IQ-7 review R2 already makes a
      DP-short Grant STAND (nothing charged, nothing consumed) rather than
      withdraw, and a refusal costs no DP — so every ask presented has an
      answer with a stated price. The summons is the Emperor's choice of
      moment; keeping DP in hand for the bills is part of the preparation.
    A client whose petition is already ON THE DESK (issued at the last end
    turn, unanswered) is not asked again. (f) a standing remission, (a) the
    standing to petition, (d) a disrupted province and (g) a subject all
    hold. Dormant where petitions are not live (the School).
    """
    if not petitions_live(world):
        return []
    vassals = getattr(world, "vassals", None) or {}
    if not vassals or not lord:
        return []
    turn = int(getattr(world, "current_turn", 0) or 0)
    disrupted = world.get_disrupted_regions()
    presented: List[str] = []
    for vassal_name in sorted(vassals):
        row = vassals.get(vassal_name)
        if not row or str(row.get("lord") or "") != lord:
            continue
        if petition_on_the_desk(world, vassal_name, lord):
            continue
        key, _turns, terms = _petition_gate(world, lord, vassal_name, turn=turn,
                                            projected=False, disrupted=disrupted,
                                            waive_timing=True)
        if key != "eligible" or terms is None:
            continue
        _issue_petition(world, vassal_name, lord, terms)
        presented.append(vassal_name)
    return presented


# ─── IQ-7 R3: the Garrison option, in one voice ────────────────────────────

_GARRISON_AP_COST = 2
_GARRISON_LOYALTY = 10


# WO-32 (SR-2c, Score Mandate Chunk 2, September 26, 2026). Measured on the
# filed row: the rebellion modal's handlers popped the dialogue
# UNCONDITIONALLY and dismissed EVERY rebellion row, then ran an arm with
# reachable refusals (Invest: a 3-turn cooldown, gold, DP; Garrison: 2 AP) —
# so on a refused turn the player was told "no", charged nothing, and lost
# Garrison and Accept Risk too, on a vassal one tick from rebellion. PT-A1's
# rule, ported from the marshal-petition channel: the arm runs FIRST; the
# decision is retired by SUCCESS; a refusal re-seats the modal. False
# restores the pop-first handlers.


def build_rebellion_popup(world, vassal_name: str, loyalty: int, *,
                          lord: Optional[str] = None,
                          garrison_copy: Optional[str] = None,
                          dialogue_id=None,
                          refusal: str = "") -> Dict:
    """The rebellion-imminent modal's payload — ONE builder for the producer
    (`process_vassal_loyalty`) and the handler's re-seat after a refused arm.
    `refusal` rides the re-seated modal so the client can print why the arm
    did nothing (the terminal prints it from `message` regardless)."""
    lord = lord or getattr(world, "player_nation", "France")
    copy_line = (garrison_copy if garrison_copy is not None
                 else garrison_option_copy(world, vassal_name, lord))
    popup = {
        "nation": vassal_name,
        "loyalty": int(loyalty),
        "loyalty_max": int(100),
        "invest_cost_dp": int(1),
        "garrison_ap_cost": int(2),
        "invest_effect": "Loyalty +10",
        "garrison_effect": copy_line,
        "accept_effect": "Rebellion proceeds next turn if loyalty reaches 0",
    }
    if dialogue_id is not None:
        popup["dialogue_id"] = dialogue_id
    if refusal:
        popup["refusal"] = str(refusal)
    return popup


def rebellion_popup_for_dialogue(world, dialogue, *, refusal: str = "") -> Dict:
    """Rebuild the modal for a `vassal_rebellion_imminent` dialogue the
    manager still holds (WO-32's re-seat)."""
    context = (dialogue or {}).get("context") or {}
    vassal_name = str(context.get("vassal_name") or dialogue.get("target_nation") or "")
    state = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
    loyalty = int(state.get("loyalty", context.get("loyalty", 0)) or 0)
    return build_rebellion_popup(
        world, vassal_name, loyalty, lord=state.get("lord"),
        dialogue_id=dialogue.get("dialogue_id"), refusal=refusal)


def dismiss_rebellion_row(world, vassal_name: str) -> int:
    """Dismiss THIS vassal's rebellion-imminent rail row (rows without a
    `details.vassal` — pre-WO-32 saves — are dismissed as before)."""
    from backend.notifications import VASSAL_REBELLION_IMMINENT
    notifications = getattr(world, "notifications", None)
    if notifications is None or not hasattr(notifications, "dismiss_by_type"):
        return 0
    return int(notifications.dismiss_by_type(
        VASSAL_REBELLION_IMMINENT,
        lambda n: str(((n.get("details") or {}).get("vassal")) or vassal_name)
        == str(vassal_name),
    ) or 0)


def garrison_option_copy(world, vassal_name: str, lord: Optional[str] = None) -> str:
    """IQ-7 R3 (+ review [21]): what `garrison_vassal_rebellion` DOES — 2 AP,
    +10 loyalty once, NO corps moves. The standing +2/turn (VP-D1) comes only
    from a corps actually standing in the capital, so the sentence branches
    on whether one already does (Massena stands in Milan at boot — "station
    one" would be false there). The no-corps arm is the T17-pinned string."""
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
    lord = lord or str(row.get("lord") or "")
    capital = world.get_nation_capital(vassal_name) or "their capital"
    if capital != "their capital" and lord and lord_garrison_present(world, lord, capital):
        return (f"{_actions(_GARRISON_AP_COST)} → Loyalty +{_GARRISON_LOYALTY} now. No corps "
                f"moves: our corps already standing in {capital} adds "
                f"+{GARRISON_LOYALTY_BONUS} every turn.")
    return (f"{_actions(_GARRISON_AP_COST)} → Loyalty +{_GARRISON_LOYALTY} now. No corps moves: "
            f"a corps standing in {capital} adds +{GARRISON_LOYALTY_BONUS} every turn.")


def garrison_result_line(world, vassal_name: str, loyalty_before: int,
                         loyalty_after: int, ap_spent: int = _GARRISON_AP_COST,
                         lord: Optional[str] = None) -> str:
    """The handler's sentence after the press, built from the REAL charge
    and the REAL loyalty change, naming what did and did not happen — the
    old "Imperial garrison deployed to X" promised a corps that never moved
    ([21]). Branches on `lord_garrison_present` like the option copy."""
    row = (getattr(world, "vassals", {}) or {}).get(vassal_name) or {}
    lord = lord or str(row.get("lord") or "")
    vd_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    capital = world.get_nation_capital(vassal_name) or "their capital"
    head = (f"{vd_cap} is shown the flag: its loyalty {int(loyalty_before)} → "
            f"{int(loyalty_after)} ({_actions(ap_spent)} spent).")
    if capital != "their capital" and lord and lord_garrison_present(world, lord, capital):
        return (f"{head} No corps moves — our corps already standing in {capital} "
                f"adds +{GARRISON_LOYALTY_BONUS} a turn.")
    return (f"{head} No corps moves — station one in {capital} for "
            f"+{GARRISON_LOYALTY_BONUS} a turn.")


def garrison_refusal_line(world, vassal_name: str, ap_available: int,
                          ap_cost: int = _GARRISON_AP_COST) -> str:
    """The <2 AP refusal, in the same voice as the option it refuses."""
    vd = _court_name(world, vassal_name, article=True)
    return (f"Showing the flag in {vd} costs {_actions(ap_cost)} — you have "
            f"{int(ap_available)}. No corps moves either way.")


# ═══════════════════════════════════════════════════════
# VASSAL TRANSFER (VS-5)
# ═══════════════════════════════════════════════════════

# VS-5 (VASSAL_DEEPENING_SPEC §6): a transferred vassal is not instantly
# loyal to its new master — reset between conquest (20) and treaty (60).
TRANSFER_LOYALTY_RESET = 30


def transfer_vassal(world, vassal_name: str, to_lord: str,
                    reason: str = "vassal_transfer") -> dict:
    """VS-5: change a vassal's LORD (peace-table re-homing; also VS-6's
    "become someone else's vassal" outcome). Unlike create/release this
    mutates the existing row directly — the vassal never passes through
    independence (no release cooldown, no rebellion path).

    Bookkeeping:
    - lord re-key + UNCONDITIONAL loyalty reset to TRANSFER_LOYALTY_RESET
      (a loyalty-0 vassal must not instantly rebel against a lord who never
      wronged it; a loyalty-90 one is not instantly devoted either);
    - assimilated marshals re-keyed to the new lord (original_nation kept so
      a future rebellion still returns them to the vassal);
    - VS-3 granted_regions CLEARED (the new lord never granted them — stale
      provenance would let a Franco-granted province "reclaim" to Britain);
    - old pair VASSAL→PEACE, new pair →VASSAL, then the R48 reconcile runs
      for the new lord; rebellion popups/dialogues for this vassal cleared;
    - Continental System membership dropped when leaving the player's web;
    - autonomy level and tribute_rate carry over unchanged.

    Callers must settle any WAR between vassal and to_lord FIRST (the
    settlement_ratify handler closes the pair via cleanup_war_end before
    calling). GR5 lord-neutral by construction.
    """
    # R4-5 (R7, September 18, 2026): display names with their articles in
    # every sentence this function returns.
    client_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    if vassal_name not in getattr(world, 'vassals', {}):
        return {"success": False, "message": f"{client_cap} is not a vassal."}
    state = world.vassals[vassal_name]
    from_lord = state.get("lord", "")
    if not to_lord or to_lord == vassal_name:
        return {"success": False, "message": "Invalid receiving lord."}
    if to_lord == from_lord:
        return {"success": False,
                "message": (f"{client_cap} already serves "
                            f"{_court_name(world, to_lord, article=True)}.")}

    # VD-C: the men were lent to the OLD lord — recalled, they stand down
    # before the re-key below (which would otherwise hand them to the new).
    from backend.game_logic.contingent import on_transfer as _contingent_transfer
    _contingent_transfer(world, vassal_name)
    # SF5-RV11: a new lord, a new account — the recovery hint is owed again.
    if THE_HINT_MEMORY_FOLLOWS_THE_ROW:
        _spent_marks = getattr(world, "vassal_hint_spent", None)
        if _spent_marks and vassal_name in _spent_marks:
            _spent_marks.remove(vassal_name)

    # Re-key the assimilated contingent to the new lord (VS-4's gates and
    # the rebellion transfer-back both key off original_nation, which stays).
    rekeyed = []
    for marshal in list(world.marshals.values()):
        if (getattr(marshal, 'original_nation', None) == vassal_name
                and getattr(marshal, 'nation', '') == from_lord):
            _set_nation(world, marshal, to_lord)
            if hasattr(marshal, 'trust') and hasattr(marshal.trust, 'value'):
                marshal.trust.modify(ASSIMILATION_TRUST - marshal.trust.value)
            marshal.relationship_with_lord = "Professional"
            rekeyed.append(marshal.name)

    old_loyalty = int(state.get("loyalty", 0))
    state["lord"] = to_lord
    state["loyalty"] = int(TRANSFER_LOYALTY_RESET)
    state.pop("granted_regions", None)   # VS-3 interlock
    state.pop("grant_cooldown", None)
    # IQ-7 review R3 ([02]/[27]/[32]): a relief remission is the OLD
    # lord's purchase (its loyalty and bond went to him; the transfer
    # resets the one and leaves the other on the old pair) — the new lord
    # never granted it and collects in full from his next collection.
    # The cadence stamp is the old court's too. The collection itself
    # stays keyed on the row's data (a stored remission is still honoured);
    # only the POP moves here.
    state.pop("remission_left", None)
    state.pop("petitioned_turn", None)
    world.invalidate_active_nations_cache()

    # Diplomatic states: old pair loses VASSAL; new pair gains it.
    from backend.game_logic.diplomacy import set_diplomatic_state
    if from_lord:
        set_diplomatic_state(world, from_lord, vassal_name, "PEACE", reason)
    set_diplomatic_state(world, to_lord, vassal_name, "VASSAL", reason)
    _reconcile_vassal_diplomacy(world, to_lord, vassal_name)

    # Clear stale rebellion popups/dialogues (mirrors release_vassal) —
    # FA-S17-6: one helper, shared with every rebellion exit.
    _retire_rebellion_question(world, vassal_name)

    # R50 mirror: leaving the player's web leaves the Continental System.
    if from_lord == getattr(world, 'player_nation', 'France'):
        cs_members = getattr(world, 'continental_system_members', [])
        if isinstance(cs_members, set):
            cs_members.discard(vassal_name)
        elif isinstance(cs_members, list) and vassal_name in cs_members:
            cs_members.remove(vassal_name)

    if hasattr(world, "log_event"):
        world.log_event({
            "type": "vassal_transferred",
            "vassal": vassal_name,
            "from_lord": from_lord,
            "to_lord": to_lord,
            "loyalty_before": old_loyalty,
            "loyalty_after": int(TRANSFER_LOYALTY_RESET),
        })
    from backend.game_logic.dispatch import queue_dispatch_event
    queue_dispatch_event(
        world, "diplomatic_vassal_transferred",
        {"vassal": vassal_name, "from_lord": from_lord, "to_lord": to_lord,
         "nation": from_lord},
        "always",
    )

    return {
        "success": True,
        "message": (
            f"{client_cap} passes from "
            f"{_court_name(world, from_lord, article=True)}'s suzerainty to "
            f"{_court_name(world, to_lord, article=True)}'s "
            f"(loyalty resets to {TRANSFER_LOYALTY_RESET})."
        ),
        "from_lord": from_lord,
        "to_lord": to_lord,
        "rekeyed_marshals": rekeyed,
        "loyalty_after": int(TRANSFER_LOYALTY_RESET),
    }


# ═══════════════════════════════════════════════════════
# MARSHAL ASSIMILATION (EC-K.1)
# ═══════════════════════════════════════════════════════

def onramp_assimilates() -> bool:
    """OCT27-D12(c) seam (ruled as recommended, S14i): the vassalage
    on-ramps — the player accepting a minor's offered crown and an AI
    hegemon's bandwagon submission — assimilate the client's marshals as
    every other road to a vassal does (`make_vassal`, the settlement's
    vassalage, the treaty ratifier). Down (False): the client kept them."""
    return True


def assimilate_vassal_marshals(world, vassal_name: str) -> List[str]:
    """
    Add vassal nation's marshals to the lord's control.

    PUPPET/SATELLITE: marshals become lord-controlled with trust=40.
    AUTONOMOUS: marshals stay AI-controlled (no assimilation).

    Sets marshal.original_nation for rebellion transfer-back.

    Returns list of assimilated marshal names.
    """
    if vassal_name not in world.vassals:
        return []

    state = world.vassals[vassal_name]
    lord = state["lord"]
    autonomy = state.get("autonomy", AUTONOMY_SATELLITE)

    # AUTONOMOUS vassals keep their own marshals
    if autonomy == AUTONOMY_AUTONOMOUS:
        return []

    assimilated = []
    for marshal in list(world.marshals.values()):
        if getattr(marshal, 'nation', '') == vassal_name:
            # Record original nation for rebellion transfer-back
            marshal.original_nation = vassal_name
            # Transfer to lord
            _set_nation(world, marshal, lord)
            # Set trust to assimilation level
            if hasattr(marshal, 'trust') and hasattr(marshal.trust, 'value'):
                marshal.trust.modify(ASSIMILATION_TRUST - marshal.trust.value)
            # Set Professional relationship baseline
            marshal.relationship_with_lord = "Professional"
            assimilated.append(marshal.name)

    return assimilated


# ═══════════════════════════════════════════════════════
# RELEASE VASSAL
# ═══════════════════════════════════════════════════════

# R14: turns a released vassal cannot be re-vassalized (treaty or conquest).
RELEASE_COOLDOWN_TURNS = 5
# S14E-D15: the diplomatic points a voluntary release costs
# (`_execute_release_vassal` charges them); the conquest's quote names it.
RELEASE_DP_COST = 1
# COALITION_SPEC §2b: the alarm a voluntary release relieves (`reduce_threat`).
RELEASE_THREAT_RELIEF = 8


def _release_tribute_snapshot(world, vassal_name: str, state: dict) -> int:
    """Gross tribute per turn the lord is about to stop collecting.

    Mirrors the STRATEGIC LEDGER's derivation (`ledger.py` vassal_tribute):
    cached region index, effective income, EC-W1 disruption skip. Deliberately
    NOT `process_vassal_tribute`'s figure, which additionally caps by the
    vassal's own purse — a gold-poor turn would understate what the player is
    giving up permanently.
    """
    try:
        rate = float(state.get("tribute_rate", 0.5))
        disrupted = world.get_disrupted_regions()
        income = sum(
            world.regions[name].get_effective_income()
            for name in world.get_nation_regions(vassal_name)
            if name not in disrupted
        )
        return int(income * rate)
    except Exception as exc:
        report(exc, "vassal._release_tribute_snapshot: float / state.get")
        return 0


def _recalled_commander(world, vassal_name: str) -> str:
    """S14E-X160: the name of the contingent commander a voluntary release
    stands down (`contingent.on_release` -> `stand_down` ->
    `WorldState.stand_down_marshal`), '' when none leaves the board. The same
    guards: a record, a marshal still on the board, neither captured nor the
    sovereign. He flies the lord's flag with `original_nation` set to the
    satellite (`contingent.py`), so the hand-back loop below would count him
    among the marshals who "return to their own colours" if he stayed."""
    from backend.game_logic.contingent import contingent_record
    record = contingent_record(world, vassal_name)
    if not record:
        return ""
    marshal = world.marshals.get(record.get("marshal") or "")
    if marshal is None or getattr(marshal, "captured_by", "") \
            or getattr(marshal, "is_sovereign", False):
        return ""
    return str(marshal.name)


def release_plan(world, vassal_name: str) -> Optional[dict]:
    """S14E-X160: the ONE plan of a voluntary release - read by the player's
    quote (`release_quote_words`) before the click and mirrored term for term
    by `release_vassal`'s own snapshot (the tribute through the same
    `_release_tribute_snapshot`, the marshals handed back, the Continental
    System, the alarm relieved by `RELEASE_THREAT_RELIEF`). Pure: nothing is
    charged or written. None when `vassal_name` is no vassal.

    {"court", "lord", "lost_tribute", "marshals" (sorted names handed back),
     "contingent" ({"marshal", "men"} or None), "continental" (bool),
     "threat_before", "threat_after", "cooldown"}."""
    state = (getattr(world, "vassals", {}) or {}).get(vassal_name)
    if not isinstance(state, dict):
        return None
    lord = state.get("lord")
    commander = _recalled_commander(world, vassal_name)
    contingent = None
    if commander:
        men = int(getattr(world.marshals.get(commander), "strength", 0) or 0)
        contingent = {"marshal": commander, "men": men}
    marshals = sorted(
        m.name for m in world.marshals.values()
        if getattr(m, "original_nation", None) == vassal_name and m.name != commander)
    threat_before = int((getattr(world, "threat_by_target", {}) or {}).get(lord, 0)) if lord else 0
    # `coalition.reduce_threat`'s own arithmetic: relieved, clamped to 0..100
    threat_after = (int(min(100, max(0, threat_before - RELEASE_THREAT_RELIEF)))
                    if lord else threat_before)
    return {
        "court": vassal_name, "lord": lord,
        "lost_tribute": _release_tribute_snapshot(world, vassal_name, state),
        "marshals": marshals, "contingent": contingent,
        "continental": vassal_name in (getattr(world, "continental_system_members", None) or []),
        "threat_before": threat_before, "threat_after": threat_after,
        "cooldown": RELEASE_COOLDOWN_TURNS,
    }


def release_quote_words(world, plan: dict, dp_held: int) -> str:
    """S14E-X160: the release's QUOTE - the point, what the crown stops
    collecting, who goes home, the call to arms, the alarm, the cooldown: the
    clauses `_build_release_report` prints once it is done, in the future
    tense, every figure `release_plan` hands the release. `dp_held` is the
    player's points before the charge."""
    from backend.display_names import humanize_entity_name, plural
    court = _court_name(world, plan["court"], article=True)
    lord = plan.get("lord") or ""
    lord_name = _court_name(world, lord, article=True) if lord else ""
    parts = [f"Release {court} from vassalage: {plural(1, 'diplomatic point')} "
             f"({int(dp_held)} held, {int(dp_held) - 1} after). "
             f"It stands a free court again."]
    if int(plan["lost_tribute"]) > 0:
        parts.append(f"Their tribute of {int(plan['lost_tribute']):,} gold a turn ends.")
    if plan.get("contingent"):
        c = plan["contingent"]
        # S14E-X227: the names the player knows ("Archduke Charles"), never
        # the roster key ("ArchdukeCharles") - the conquest's quote prints
        # the same names when these men come over.
        parts.append(f"Their contingent under {humanize_entity_name(c['marshal'])} "
                     f"({int(c['men']):,} men) is recalled and leaves our lines.")
    if plan["marshals"]:
        parts.append(f"Their marshals return to their own colours: "
                     f"{', '.join(humanize_entity_name(n) for n in plan['marshals'])}.")
    if plan.get("continental"):
        parts.append("They are no longer bound to the Continental System.")
    parts.append(f"They will no longer answer {lord_name}'s call to arms."
                 if lord else "They will no longer answer our call to arms.")
    if int(plan["threat_after"]) < int(plan["threat_before"]):
        parts.append(f"Europe's alarm at {lord_name} eases "
                     f"({int(plan['threat_before'])} → {int(plan['threat_after'])}).")
    parts.append(f"They cannot be brought back under the yoke for "
                 f"{plural(plan['cooldown'], 'turn')}. Release? (yes / no)")
    return " ".join(parts)


def _build_release_report(
    world,
    vassal_name: str,
    lord: str,
    *,
    lost_tribute: int,
    released_marshals: list,
    was_continental_member: bool,
    threat_before: int,
    threat_after: int,
) -> str:
    """IGR-A4: what a voluntary release actually costs and buys.

    Before this the whole consequence chain was reported as
    "<X> has been released from vassalage." — including the fact that
    releasing Kingdom of Italy is exactly what un-blocks the `forms: Italy`
    watcher, i.e. the game performed its own most interesting causal link in
    silence. Every clause is CONDITIONAL: three of the shipped vassals field
    no marshals, the Continental System is empty at boot, and Switzerland has
    no agenda deck at all.
    """
    # R4-5 (R7, September 18, 2026): the court and its lord carry their
    # articles — measured on the typed `release kingdom of italy`: "Kingdom
    # of Italy is released from vassalage…".
    name = _court_name(world, vassal_name, article=True, capitalize=True)
    lord_name = _court_name(world, lord, article=True) if lord else ""
    parts = [f"{name} is released from vassalage and stands a free court again."]

    if lost_tribute > 0:
        parts.append(f"Their tribute of {lost_tribute} gold a turn ends.")
    if released_marshals:
        # S14E-X227: display names, as the quote prints them.
        from backend.display_names import humanize_entity_name
        parts.append(
            f"Their marshals return to their own colours: "
            f"{', '.join(humanize_entity_name(n) for n in released_marshals)}."
        )
    if was_continental_member:
        parts.append("They are no longer bound to the Continental System.")

    # Forward-looking, and precisely true: release does NOT end their other
    # wars — it only ends the lord-vassal pair. What is lost is the call.
    parts.append(
        f"They will no longer answer {lord_name}'s call to arms."
        if lord else "They will no longer answer our call to arms."
    )

    if threat_after < threat_before:
        parts.append(
            f"Europe's alarm at {lord_name} eases "
            f"({threat_before} → {threat_after})."
        )

    parts.append(
        f"They cannot be brought back under the yoke for "
        f"{RELEASE_COOLDOWN_TURNS} turns."
    )

    # The woken deck — read AFTER the release, since get_active_agenda is
    # per-turn cached and short-circuits on vassalage. This is the line that
    # makes the "→ forms:" watcher legible.
    try:
        from backend.game_logic.agendas import get_active_agenda
        from backend.game_logic.formations import get_formation_watch
        agenda = get_active_agenda(vassal_name, world)
        if agenda is not None:
            parts.append(f"Freed, they take up a design of their own: {agenda.title}.")
            watch = get_formation_watch(world, vassal_name)
            if watch and not watch.get("blocked_by_vassalage"):
                parts.append(
                    f"Should they see it through they would proclaim "
                    f"{watch.get('forms')} — {watch.get('progress')}."
                )
    except Exception as exc:
        report(exc, "vassal._build_release_report: import backend.game_logic.agendas")

    return " ".join(parts)


def release_vassal(
    world,
    vassal_name: str,
    rebellion: bool = False,
    reduce_threat_on_release: bool = True,
) -> dict:
    """
    Release a vassal. Restores their marshals.

    If rebellion=True, this is a forced release from rebellion check.
    Otherwise it's a voluntary release.
    """
    # R4-5 (R7, September 18, 2026): measured on a SECOND typed `release
    # kingdom of italy` — "KingdomOfItaly is not a vassal."
    client_cap = _court_name(world, vassal_name, article=True, capitalize=True)
    if vassal_name not in world.vassals:
        return {"success": False, "message": f"{client_cap} is not a vassal."}

    state = world.vassals[vassal_name]
    lord = state["lord"]

    # VD-C: a voluntary release recalls the contingent (it stands down at
    # once); a rebellion release walks it out with its men. Read BEFORE the
    # hand-back loop and the row deletion below.
    from backend.game_logic.contingent import on_release as _contingent_release
    _contingent_release(world, vassal_name, rebellion=rebellion)

    # IGR-A4: snapshot BEFORE the mutations below destroy the evidence.
    # `original_nation` is the only marker of an assimilated contingent and is
    # cleared to None four lines down (it used to be `delattr`'d — FA-S15-1,
    # which broke every save for the rest of the campaign, because `to_dict`
    # reads it bare); `world.vassals[...]` is deleted outright; and
    # Continental-System membership is discarded further on. The whole report
    # is assembled at the tail from these locals.
    released_marshals = sorted(
        m.name for m in world.marshals.values()
        if getattr(m, 'original_nation', None) == vassal_name
    )
    lost_tribute = _release_tribute_snapshot(world, vassal_name, state)
    was_continental_member = vassal_name in (
        getattr(world, 'continental_system_members', None) or [])
    threat_before = int(getattr(world, 'threat_by_target', {}).get(lord, 0)) if lord else 0

    # Restore marshals to vassal nation
    for marshal in list(world.marshals.values()):
        if getattr(marshal, 'original_nation', None) == vassal_name:
            _set_nation(world, marshal, vassal_name)
            # ⛔ FA-S15-1 (P1, found while building slice 15). This was
            # `delattr(marshal, 'original_nation')`, and `Marshal.to_dict`
            # reads `self.original_nation` BARE — so releasing a vassal that
            # had an assimilated contingent broke EVERY save and EVERY
            # autosave for the rest of the campaign, with the AttributeError
            # swallowed into a `success: False` nobody reads.
            #
            # It is IGR-X1's pattern exactly (`del marshal._recovery_destination`
            # in `enemy_ai.py`, fixed the same way), and the two sibling
            # restore loops in this very file already write `= None`. This one
            # site was missed. A `delattr` of a SERIALIZED field is never
            # safe; `test_serialization_enforcement.py` now forbids the shape.
            marshal.original_nation = None
            if hasattr(marshal, 'relationship_with_lord'):
                delattr(marshal, 'relationship_with_lord')

    # Remove vassal state
    del world.vassals[vassal_name]
    world.invalidate_active_nations_cache()
    # DY-4 (DYNAMISM_SPEC.md §5): home rule restored — every road to a
    # release (the liberation term on both ratify roads, the voluntary
    # release, the rebellion) passes here, so the lump is written once.
    from backend.game_logic import awakening as _awakening
    _awakening.home_rule_restored(world, vassal_name, "rebellion" if rebellion else "released")

    # Clear stale popup/dialogue referencing this vassal
    if getattr(world, 'vassal_rebellion_imminent_popup', None):
        popup_vassal = world.vassal_rebellion_imminent_popup.get("nation", "")
        if popup_vassal == vassal_name:
            world.vassal_rebellion_imminent_popup = None
    # V2-90: Also clear from popups list
    if hasattr(world, 'vassal_rebellion_imminent_popups'):
        world.vassal_rebellion_imminent_popups = [
            p for p in world.vassal_rebellion_imminent_popups
            if p.get("nation") != vassal_name
        ]
    # R12C: Clear vassal rebellion dialogues for this vassal from current + queue
    world.dialogue_manager.remove_matching(
        lambda d: (d.get("type") == "vassal_rebellion_imminent"
                   and d.get("context", {}).get("vassal_name") == vassal_name)
    )

    # R14: Set release cooldown (blocks re-vassalization — by treaty AND by
    # conquest, see create_vassal_treaty / create_vassal_conquest — for 5 turns)
    if not hasattr(world, 'vassal_release_cooldowns'):
        world.vassal_release_cooldowns = {}
    world.vassal_release_cooldowns[vassal_name] = RELEASE_COOLDOWN_TURNS

    # R50: Remove from Continental System on release
    cs_members = getattr(world, 'continental_system_members', [])
    if isinstance(cs_members, set):
        cs_members.discard(vassal_name)
    elif isinstance(cs_members, list) and vassal_name in cs_members:
        cs_members.remove(vassal_name)

    # Set diplomatic state to PEACE (or WAR if rebellion) — R2: centralized setter
    from backend.game_logic.diplomacy import set_diplomatic_state
    if rebellion:
        # Slice A2 §7.2 "Direct WAR-entry rule": vassal-release rebellion
        # must allocate / reuse a war_instance before the WAR transition.
        from backend.game_logic.settlement_helpers import (
            ensure_war_instance_for_pair,
        )
        war_instance_result = ensure_war_instance_for_pair(
            world,
            lord,
            vassal_name,
            entry_path="vassal_release_rebellion",
            reason="release_vassal rebellion",
        )
        if not war_instance_result.get("ok"):
            return {
                "success": False,
                "message": (
                    f"Vassal release rebellion blocked: "
                    f"{war_instance_result.get('error')} "
                    f"({war_instance_result.get('details', {}).get('reason', '')})"
                ),
                "error": war_instance_result.get("error"),
                "error_details": war_instance_result.get("details", {}),
            }
        set_diplomatic_state(world, lord, vassal_name, "WAR", "vassal_release_rebellion")
    else:
        set_diplomatic_state(world, lord, vassal_name, "PEACE", "vassal_release")
        # Coalition threat reduction: voluntary vassal release (COALITION_SPEC §2b)
        threat_after = threat_before
        if reduce_threat_on_release and lord:
            from backend.game_logic.coalition import reduce_threat
            # Use the RETURN value, not the constant — reduce_threat clamps at
            # 0, so "-8" is a lie whenever the slot is already below 8.
            threat_after = reduce_threat(
                world, RELEASE_THREAT_RELIEF, "voluntary_vassal_release", target=lord)

    if rebellion:
        # The pair went to WAR, not PEACE, and no threat was relieved — none
        # of the voluntary-concession copy below is true on this arm.
        return {
            "success": True,
            "message": f"{client_cap} has been released from vassalage.",
        }

    return {
        "success": True,
        "message": _build_release_report(
            world,
            vassal_name,
            lord,
            lost_tribute=lost_tribute,
            released_marshals=released_marshals,
            was_continental_member=was_continental_member,
            threat_before=threat_before,
            threat_after=threat_after,
        ),
    }


# ═══════════════════════════════════════════════════════
# COOLDOWN MANAGEMENT
# ═══════════════════════════════════════════════════════

def decrement_vassal_cooldowns(world) -> None:
    """Decrement vassal investment and release cooldowns by 1. Remove expired."""
    cooldowns = getattr(world, 'vassal_investment_cooldowns', {})
    expired = []
    for vassal_name in cooldowns:
        cooldowns[vassal_name] -= 1
        if cooldowns[vassal_name] <= 0:
            expired.append(vassal_name)
    for vassal_name in expired:
        del cooldowns[vassal_name]
    world.vassal_investment_cooldowns = cooldowns

    # R14: Release cooldowns
    release_cds = getattr(world, 'vassal_release_cooldowns', {})
    for n in list(release_cds):
        release_cds[n] -= 1
    expired_r = [n for n in release_cds if release_cds[n] <= 0]
    for n in expired_r:
        del release_cds[n]
    world.vassal_release_cooldowns = release_cds

    # VS-3: per-vassal grant cooldowns ride the vassal row itself
    # (serialize for free with the vassals dict).
    for state in getattr(world, 'vassals', {}).values():
        if state.get("grant_cooldown", 0) > 0:
            state["grant_cooldown"] = int(state["grant_cooldown"]) - 1
            if state["grant_cooldown"] <= 0:
                state.pop("grant_cooldown", None)


# ═══════════════════════════════════════════════════════
# ENEMY VASSAL COURTING
# ═══════════════════════════════════════════════════════

def attempt_vassal_courting(world, nation: str) -> List[dict]:
    """
    Enemy AI attempts to court player's vassals.

    Conditions:
    - Nation has 2+ DP
    - Player has vassals with loyalty < 50
    Cost: 2 DP
    Success: loyalty -15 (positive relation) or -5 (negative relation)
    Anti-spam: 3-turn cooldown per nation per vassal

    Returns list of event dicts.
    """
    events = []
    player = getattr(world, 'player_nation', 'France')

    dp = getattr(world, 'nation_dp', {}).get(nation, 0)
    if dp < 2:
        return events

    # VS-R: the Allies peel satellites precisely when Napoleon looks weak. As the
    # player's imperial grip falls the courting unlock reaches DEEPER (threshold
    # 50 -> 50 + bonus) and each success bites HARDER (loyalty_reduction x1.0 ->
    # x1.5). Both are 0 / x1.0 at healthy grip, so boot behaviour is byte-
    # identical. Bounded by the existing 3-turn cooldown + one-vassal-per-turn cap.
    # IQ7-X1 (GR5): the grip read is the satellite's OWN lord's, memoized
    # per lord (the player's alone with the lever down).
    grip_by_lord: dict = {}

    def _lord_terms(lord_name: str):
        if lord_name not in grip_by_lord:
            grip = get_imperial_grip(world, lord_name)
            grip_by_lord[lord_name] = (courting_unlock_bonus(grip),
                                       courting_effectiveness_scale(grip))
        return grip_by_lord[lord_name]

    # NA-2 §5.4 courting bias: a court whose acquire/deny design lies in a
    # player-vassal's territory courts THAT vassal first (Austria courts
    # the Kingdom of Italy that holds Milan). Bias only — eligibility,
    # cost, cooldowns, and the one-per-turn cap below are unchanged;
    # sorted() is stable, so non-target vassals keep their original order.
    from backend.game_logic.agendas import vassal_holds_agenda_target
    courting_candidates = sorted(
        world.vassals.items(),
        key=lambda kv: 0 if vassal_holds_agenda_target(nation, kv[0], world) else 1,
    )

    for vassal_name, state in courting_candidates:
        lord = state["lord"]
        if THREATS_WALK_EVERY_LORD:
            # IQ7-X1 (GR5): every lord's satellite may be courted — never by
            # its own lord (the same-house guard below covers his satellites).
            if lord == nation:
                continue
        elif lord != player:
            continue
        unlock_bonus, eff_scale = _lord_terms(lord)
        if state["loyalty"] >= 50 + unlock_bonus:
            continue

        # Anti-spam cooldown
        cooldown_key = f"court|{nation}|{vassal_name}"
        cooldown = getattr(world, 'ai_proposal_cooldowns', {}).get(cooldown_key, 0)
        if cooldown > 0:
            continue

        # WO-8 (a)(b)(c). Sited BELOW the per-courtier cooldown read — which
        # keeps that older pin live — and ABOVE every side effect this body
        # has: the DP debit, the loyalty write, the cooldown set, the
        # notification, the event, and the 60% dispatch roll. A courtier the
        # cap turns away therefore spends nothing.
        # (b) + (c) — no self-court, no courting a fellow satellite of
        # one's own lord. Both live in the pure predicate above, where
        # a non-player lord is reachable and the rule is falsifiable.
        if courtier_is_of_the_same_house(world, nation, vassal_name, state):
            continue
        # The design stake outranks the roster (rider above). Sited
        # with the other guards, above every side effect, so a
        # courtier that stands aside spends nothing doing it.
        if courtier_yields_to_a_design_stake(world, nation, vassal_name,
                                             state):
            continue
        # (a) one successful court per TARGET per turn, world-wide. The
        # first courtier in enemy-nation order wins; that order is a
        # list all the way down (EUROPE_ROSTER -> enemy_nations ->
        # turn_manager's filtering comprehension), so it is deterministic
        # without a sort.
        #
        # Two consequences, recorded rather than fixed (WO slice 9):
        # the winner is whoever comes FIRST, not whoever bites hardest,
        # so a Britain court worth -5 can consume the slot and block a
        # Prussia court worth -15; and the NA-2 courting bias above
        # sorts a courtier's candidate VASSALS, never courtiers per
        # target, so it is overruled by roster order on exactly the
        # contested case. A strongest-bite tiebreak would be a new
        # mechanic and would re-open the determinism this cap was
        # asked for. Note this is a `continue`, not a `break`: a
        # courtier the cap turns away still courts a DIFFERENT
        # eligible satellite this turn, so the cap redistributes
        # courting rather than destroying it.
        if state.get("courted_turn") == int(world.current_turn):
            continue

        # IQ-7 R2: the lord's own allies do not court its satellites. Sited
        # with the WO-8 guards — below the per-courtier cooldown read, above
        # the DP debit and every other side effect — so an ally that stands
        # aside spends nothing and sets no cooldown.
        if courtier_is_the_lords_ally(world, nation, state):
            continue

        # Cost 2 DP
        dp_nations = getattr(world, 'nation_dp', {})
        if dp_nations.get(nation, 0) < 2:
            continue

        dp_nations[nation] = dp_nations.get(nation, 0) - 2

        # Calculate loyalty reduction (VS-R: scaled by the player's grip)
        diplo_key = world._make_diplo_key(vassal_name, nation)
        relation = world.nation_relations.get(diplo_key, 0)
        base_reduction = 15 if relation > 0 else 5
        loyalty_reduction = int(round(base_reduction * eff_scale))

        state["loyalty"] = max(LOYALTY_MIN, state["loyalty"] - loyalty_reduction)

        # Set cooldown
        cooldowns_dict = getattr(world, 'ai_proposal_cooldowns', {})
        cooldowns_dict[cooldown_key] = 3
        world.ai_proposal_cooldowns = cooldowns_dict

        # WO-8 (a): stamp the TARGET. A turn-stamp rather than a countdown
        # needs no tick-down maintenance and cannot expire wrongly, and it
        # rides the vassal row, so it serializes for free with the vassals
        # dict — zero new serialized fields (the VS-3 `grant_cooldown`
        # precedent above).
        state["courted_turn"] = int(world.current_turn)

        # Notification: courting detected (Session 8C) — of the player's own
        # satellites (IQ7-X1: a rival lord's client is not his tray's news).
        if lord == player:
            from backend.notifications import (
                create_notification, NotificationPriority, VASSAL_COURTING_DETECTED,
            )
            world.notifications.add(create_notification(
                VASSAL_COURTING_DETECTED,
                NotificationPriority.NORMAL,
                f"{display_nation(nation)} Courts {display_nation(vassal_name)}",
                f"Enemy agents from {display_nation(nation)} detected courting "
                f"{display_nation(vassal_name)}.",
                int(world.current_turn),
            ))

        events.append({
            "type": "vassal_courting",
            "nation": nation,
            "vassal": vassal_name,
            "lord": lord,
            "loyalty_reduction": int(loyalty_reduction),
            "new_loyalty": int(state["loyalty"]),
            "message": f"{nation} is courting {vassal_name}! Loyalty dropped by {loyalty_reduction}.",
        })

        # Dispatch event — 60% detection at queue time (Session 8D). The
        # roll is drawn for the player's own satellites only, so a rival
        # lord's courting consumes no module-RNG draw (IQ7-X1).
        import random as _rng
        # WS-16: the detection is the turn's own draw where a campaign is
        # played; built for the player's satellites alone, as the roll is.
        _heard = None
        if lord == player:
            from backend.game_logic import campaign_variance as _cv
            _heard = _cv.temper_rng(world, "courting_heard", nation, vassal_name, saved=False)
        if lord == player and (_heard if _heard is not None else _rng).random() < 0.60:
            from backend.game_logic.dispatch import queue_dispatch_event
            vassal_capital = world.get_nation_capital(vassal_name) or vassal_name
            queue_dispatch_event(world, "diplomatic_vassal_courting",
                                {"enemy": nation, "vassal_capital": vassal_capital},
                                "detection_60pct")

        # Only court one vassal per nation per turn
        break

    return events


# ═══════════════════════════════════════════════════════
# THE DEFECTION (VS-6)
# ═══════════════════════════════════════════════════════

def _defect_vassal_free_and_hostile(world, vassal_name: str, briber: str) -> dict:
    """VS-6 outcome 1: the bribed vassal becomes FREE — and GUARANTEED at
    WAR with its former lord (the deliberate contrast to F8b's graceful
    PEACE break: the briber 'liberated' them; they are now an enemy
    belligerent). Mirrors the rebellion WAR block incl. the VS-3 reclaim;
    keeps the armistice + war-instance-failure fallbacks.
    """
    state = world.vassals[vassal_name]
    lord = state["lord"]
    granted_regions = list(state.get("granted_regions") or [])

    # FA-N19 (slice 11): this arm queued "{carved_name} has ceased to
    # exist." beside the caller's own "THE DEFECTION: Britain's gold turns
    # Switzerland against France." — of a court that keeps Bern and takes
    # the field. Measured on seeds 1/3/4/7/8. `attempt_vassal_bribe` briefs
    # every landed outcome already, and the TRANSFER outcome never queued
    # this line at all, so the two arms now agree.

    del world.vassals[vassal_name]
    world.invalidate_active_nations_cache()

    # Post-build review C7: clear any queued rebellion-imminent UI for the
    # departing vassal (mirrors transfer_vassal/release_vassal — a loyalty-8
    # vassal can queue the popup in the same end_turn's advance_turn, then
    # the AI-phase bribe deletes the row → stale modal).
    if getattr(world, 'vassal_rebellion_imminent_popup', None):
        if world.vassal_rebellion_imminent_popup.get("nation", "") == vassal_name:
            world.vassal_rebellion_imminent_popup = None
    if hasattr(world, 'vassal_rebellion_imminent_popups'):
        world.vassal_rebellion_imminent_popups = [
            p for p in world.vassal_rebellion_imminent_popups
            if p.get("nation") != vassal_name
        ]
    world.dialogue_manager.remove_matching(
        lambda d: (d.get("type") == "vassal_rebellion_imminent"
                   and d.get("context", {}).get("vassal_name") == vassal_name)
    )

    diplo_key = world._make_diplo_key(lord, vassal_name)
    current_state = world.diplomatic_states.get(diplo_key, "PEACE")
    outcome = "free_hostile"
    if current_state == "ARMISTICE":
        # A respected armistice is a treaty — the break is not hostile.
        outcome = "free_armistice"
    elif _client_takes_the_field(world, vassal_name, lord, briber,
                                 granted_regions) != "war":
        outcome = "free_peace_fallback"

    _defection_aftermath(world, vassal_name, lord, briber)
    return {"outcome": outcome, "lord": lord}


def bribed_client_marches() -> bool:
    """OCT27-D12(a) seam (ruled as recommended, S14i): a client bribed
    away by a court at WAR with its old lord takes the field against him
    under its new lord (VASSAL_DEEPENING §2.1: "the army joins the enemy
    order of battle") — the free-and-hostile branch's own war block
    (`_client_takes_the_field`). Down (False): the transfer left the client
    at PEACE with its new lord's enemy (4 of 6 organic seeds)."""
    return True


# The standard a client marches under, in the defection's line — an eagle
# where the court's arms are one, its colours otherwise (OCT27-D12(a)).
_EAGLE_COURTS = frozenset({"Russia", "Austria", "Prussia", "France"})


def marches_under_line(world, vassal: str, new_lord: str, old_lord: str) -> str:
    """OCT27-D12(a): "Switzerland marches under Russia's eagle against France." """
    standard = "eagle" if new_lord in _EAGLE_COURTS else "colours"
    return (f"{display_nation(vassal)} marches under {display_nation(new_lord)}'s "
            f"{standard} against {display_nation(old_lord)}.")


def _client_takes_the_field(world, vassal_name: str, lord: str, briber: str,
                            granted_regions, *, exit_old_wars: bool = True,
                            fallback_peace: bool = True) -> str:
    """The bribed client's WAR on its former lord — VS-6's block, lifted
    unchanged out of `_defect_vassal_free_and_hostile` so the transfer road
    (OCT27-D12(a)) writes the same war: the C2 exit from the old wars (the
    free road only — a transfer has already followed its new lord out of
    them, `_reconcile_vassal_diplomacy`), the war instance, the cascade, a
    live mission's books, the VS-3 reclaim. Returns "war", or
    "peace_fallback" when the instance refuses the pair (F8b: plain PEACE,
    written only where `fallback_peace`)."""
    from backend.game_logic.diplomacy import (
        _process_war_cascade,
        cleanup_war_end,
        set_diplomatic_state,
    )
    from backend.game_logic.settlement_helpers import (
        CascadeContext,
        ensure_war_instance_for_pair,
    )
    if exit_old_wars:
        # Post-build review C2 (HIGH, reproduced live): a cascaded-in
        # satellite is an active SAME-SIDE participant of its lord's war
        # instance(s) — ensure_war_instance_for_pair(vassal, lord) would
        # hard-fail on the side conflict and silently take the PEACE
        # fallback, inverting the guaranteed-WAR contract AND leaving the
        # "freed" nation still at war with its paid liberator. Exit the
        # vassal from its old wars FIRST: peace out every WAR pair it holds
        # (they were all fought FOR the lord) so resolve_pair_to_resolved
        # retires it from the shared instances; the freed nation then opens
        # its own war against the former lord cleanly — the historically
        # faithful side-switch.
        for other in list(world.get_active_nations()):
            if other in (vassal_name, lord):
                continue
            if world.get_diplomatic_state(vassal_name, other) == "WAR":
                set_diplomatic_state(
                    world, vassal_name, other, "PEACE",
                    "coalition_defection_realignment",
                )
                cleanup_war_end(
                    world,
                    world._make_diplo_key(vassal_name, other),
                    conclude_objectives=True,
                )
    war_instance_result = ensure_war_instance_for_pair(
        world, vassal_name, lord,
        entry_path="coalition_defection",
        reason="attempt_vassal_bribe",
    )
    if war_instance_result.get("ok"):
        set_diplomatic_state(world, vassal_name, lord, "WAR",
                             "coalition_defection")
        cascade_ctx = CascadeContext(
            war_id=war_instance_result["war_id"],
            root_aggressor=vassal_name,
            war_entry_entries=[],
        )
        # S14E-X112: the cascade's -20s keep a live mission's books
        from backend.game_logic.diplomatic_dialogue import (
            mission_pair_snapshot, note_mission_shock)
        _mission_pair_before = mission_pair_snapshot(world)
        _process_war_cascade(world, vassal_name, lord, ctx=cascade_ctx)
        note_mission_shock(world, _mission_pair_before, "vassal_defection",
                           briber, vassal_name)
        # VS-3 reclaim: the gift flips back when the vassal turns hostile
        reclaimed = []
        for granted_name in granted_regions:
            granted_region = world.regions.get(granted_name)
            if (granted_region is not None
                    and getattr(granted_region, 'controller', '') == vassal_name):
                granted_region.controller = lord
                reclaimed.append(granted_name)
        if reclaimed:
            world.invalidate_active_nations_cache()
        return "war"
    # F8b fallback: war-instance conflict → plain independence.
    # PINNED: the graceful fallback keeps the VS-3 granted land
    # (consistent with the rebellion path's armistice/graceful arms
    # — reclaiming during a peaceful break would itself be hostile).
    if fallback_peace:
        set_diplomatic_state(world, vassal_name, lord, "PEACE",
                             "coalition_defection_independent")
    return "peace_fallback"


def _defection_aftermath(world, vassal_name: str, lord: str, briber: str) -> None:
    """The free road's aftermath, unchanged: the marshals home, the sibling
    shock, the two relation writes, the threat relief."""
    # Marshals return to the freed nation (mirror the rebellion block)
    for marshal in list(world.marshals.values()):
        if (getattr(marshal, 'original_nation', None) == vassal_name
                and getattr(marshal, 'nation', '') == lord):
            _set_nation(world, marshal, vassal_name)
            marshal.original_nation = None
            marshal.trust = Trust()
            if hasattr(marshal, 'relationship_with_lord'):
                delattr(marshal, 'relationship_with_lord')

    # Sibling shock + relations (mirror the rebellion block)
    for other_vassal, other_state in world.vassals.items():
        if other_state["lord"] == lord:
            other_state["loyalty"] = max(LOYALTY_MIN, other_state["loyalty"] - 10)
    # S14E-X37: the bribe's two writes keep a live mission's books.
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    modify_relation_booked(world, lord, vassal_name, -50,
                           "vassal_defection", briber, vassal_name)
    modify_relation_booked(world, vassal_name, briber, 30,
                           "vassal_defection", briber, vassal_name)
    if lord:
        from backend.game_logic.coalition import reduce_threat
        reduce_threat(world, 10, "vassal_defection", target=lord)


def attempt_vassal_bribe(world, nation: str) -> List[dict]:
    """VS-6: a nation at WAR with a lord tries to BRIBE one of that lord's
    wavering satellites into defecting. Runs in the AI diplomatic phase
    immediately after courting and RESOLVES IMMEDIATELY (the bribed vassal
    is transferred/freed before advance_turn's cascade/rebellion chain ever
    sees it — kills the double-fire risk structurally, zero new serialized
    fields).

    Gates (all required):
    - briber at WAR with the lord and able to pay (BRIBE_FREE_COST minimum);
    - vassal courtable: loyalty < 35 (the VS-4 disaffected line), or < 50
      while the lord's grip spirals (< 30) — the Ried window;
    - per-pair 5-turn cooldown + a per-vassal 1-turn latch (N coalition
      members cannot pile on one vassal in a single turn);
    - the flip is PROBABILISTIC: chance = (40 − loyalty)/100, scaled by
      courting_effectiveness_scale(lord grip). A failed bribe still burns
      the briber's gold half-stake and warns the lord.

    Outcome when it lands: the briber becomes the NEW LORD (transfer, VS-5
    machinery) when it passes the WPS-B power cap AND pays BRIBE_TRANSFER_COST;
    otherwise it pays BRIBE_FREE_COST and the vassal goes FREE + HOSTILE to
    the old lord. GR5 lord-neutral: any lord's satellites can be bribed —
    the PLAYER-side verb is a deferred owner row (structurally latent until
    an enemy lord holds a satellite).
    """
    events = []
    treasury = world.nation_gold.get(nation, 0)
    if treasury < BRIBE_FREE_COST:
        return events

    cooldowns_dict = getattr(world, 'ai_proposal_cooldowns', {})

    for vassal_name, state in list(world.vassals.items()):
        lord = state["lord"]
        if lord == nation or vassal_name == nation:
            continue
        if not world.is_at_war(nation, lord):
            continue

        # Per-pair cooldown + per-vassal latch
        pair_key = f"defect|{nation}|{vassal_name}"
        latch_key = f"defect_pause|{vassal_name}"
        if cooldowns_dict.get(pair_key, 0) > 0 or cooldowns_dict.get(latch_key, 0) > 0:
            continue

        # Courtable window (VS-4/VS-R interlock)
        loyalty = int(state.get("loyalty", 100))
        lord_grip = get_imperial_grip(world, lord)
        in_spiral = lord_grip < AUTHORITY_ACCELERATE_BELOW
        if loyalty >= BRIBE_ELIGIBLE_LOYALTY and not (
                in_spiral and loyalty < BRIBE_SPIRAL_LOYALTY):
            continue

        # The offer is on the table — latch + cooldown regardless of outcome
        cooldowns_dict[pair_key] = BRIBE_COOLDOWN
        cooldowns_dict[latch_key] = BRIBE_VASSAL_PAUSE
        world.ai_proposal_cooldowns = cooldowns_dict

        # The chance pivot widens with the lord's collapse (the Ried
        # dynamic): healthy grip flips only the disaffected (<40 pivot);
        # a spiral makes even the merely-wavering biddable (<50 pivot).
        pivot = BRIBE_SPIRAL_LOYALTY if in_spiral else BRIBE_CHANCE_PIVOT
        chance = max(0.0, (pivot - loyalty) / 100.0)
        chance *= courting_effectiveness_scale(lord_grip)
        # WS-16: the bribe's roll is the turn's own draw where a campaign is
        # played. None: the module `random`, as before.
        from backend.game_logic import campaign_variance as _cv
        _bribe = _cv.temper_rng(world, "vassal_bribe", nation, vassal_name, saved=False)
        landed = (_bribe if _bribe is not None else random).random() < chance

        if not landed:
            # The approach costs half the purse and the lord's court hears
            world.nation_gold[nation] = int(
                world.nation_gold.get(nation, 0) - BRIBE_FREE_COST // 2)
            # IQ1-2 (3): a failed approach is still money spent.
            world.record_gold_spent(nation, int(BRIBE_FREE_COST // 2))
            if lord == getattr(world, 'player_nation', 'France'):
                from backend.notifications import (
                    NotificationPriority,
                    VASSAL_COURTING_DETECTED,
                    create_notification,
                )
                world.notifications.add(create_notification(
                    VASSAL_COURTING_DETECTED,
                    NotificationPriority.HIGH,
                    f"{display_nation(nation)} Tempts {display_nation(vassal_name)}",
                    (f"{display_nation(nation)}'s agents offered "
                     f"{display_nation(vassal_name)} terms to change sides. "
                     f"The offer was refused — this time."),
                    int(world.current_turn),
                ))
            events.append({
                "type": "vassal_bribe_refused",
                "nation": nation,
                "vassal": vassal_name,
                "lord": lord,
                "message": (f"{nation}'s bribe is refused — {vassal_name} "
                            f"stays with {lord}, for now."),
            })
            break  # one bribe per nation per turn

        # The bribe lands — pick the outcome by what the briber can carry
        from backend.game_logic.diplomacy import check_vassalage_power_cap
        cap = check_vassalage_power_cap(world, nation, vassal_name)
        can_transfer = (cap.get("allowed")
                        and world.nation_gold.get(nation, 0) >= BRIBE_TRANSFER_COST)
        if can_transfer:
            world.nation_gold[nation] = int(
                world.nation_gold.get(nation, 0) - BRIBE_TRANSFER_COST)
            # IQ1-2 (3): the bribe is a purchase — of a satellite.
            world.record_gold_spent(nation, int(BRIBE_TRANSFER_COST))
            # Post-build review C1 (HIGH, reproduced live): the briber and
            # the vassal are usually at WAR (the vassal cascade-joined its
            # lord's war), and transfer_vassal requires that pair settled
            # FIRST — force-flipping WAR→VASSAL would strand the pair in the
            # war instance forever (all_pairs_resolved unreachable, prisoners
            # never released). Mirror the settlement_ratify arm: PEACE +
            # cleanup_war_end so resolve_pair_to_resolved exits the pair and
            # the vassal participant cleanly.
            if world.get_diplomatic_state(nation, vassal_name) in ("WAR", "ARMISTICE"):
                from backend.game_logic.diplomacy import (
                    cleanup_war_end,
                    set_diplomatic_state,
                )
                set_diplomatic_state(world, nation, vassal_name, "PEACE",
                                     "coalition_defection")
                cleanup_war_end(
                    world,
                    world._make_diplo_key(nation, vassal_name),
                    conclude_objectives=True,
                )
            # OCT27-D12(a): the old lord's gifts, read before the transfer
            # clears them (`transfer_vassal` pops `granted_regions`).
            granted_before = list(state.get("granted_regions") or [])
            transfer_result = transfer_vassal(
                world, vassal_name, nation, reason="coalition_defection")
            # OCT27-D12(a): bought by a court at war with its old lord, the
            # client takes the field against him under its new lord.
            marches = bool(
                transfer_result.get("success")
                and bribed_client_marches()
                and world.is_at_war(nation, lord)
                and _client_takes_the_field(
                    world, vassal_name, lord, nation, granted_before,
                    exit_old_wars=False, fallback_peace=False) == "war")
            # Post-build review C8: losing a satellite relieves the anti-
            # player threat on every other loss path (rebellion −10, release
            # −8, defection-free −10) — the transfer outcome is the same
            # player loss and gets the same relief.
            if lord:
                from backend.game_logic.coalition import reduce_threat
                reduce_threat(world, 10, "vassal_defection", target=lord)
            outcome = "transfer"
            # IQ-7 R7 fix in passing: the DEFECTION copy is player prose on
            # the tray and the turn report — the R7 table, at the producer.
            message = (
                f"THE DEFECTION: {display_nation(vassal_name)} changes masters "
                f"— bribed away from {display_nation(lord)}, it now serves "
                f"{display_nation(nation)}."
            )
            if marches:
                message += " " + marches_under_line(world, vassal_name, nation, lord)
        else:
            marches = False
            world.nation_gold[nation] = int(
                world.nation_gold.get(nation, 0) - BRIBE_FREE_COST)
            # IQ1-2 (3): the cheaper outcome, same purchase.
            world.record_gold_spent(nation, int(BRIBE_FREE_COST))
            free_result = _defect_vassal_free_and_hostile(
                world, vassal_name, nation)
            outcome = free_result["outcome"]
            message = (
                f"THE DEFECTION: {display_nation(nation)}'s gold buys "
                f"{display_nation(vassal_name)}'s 'independence' — it breaks "
                f"with {display_nation(lord)} and takes the field against its "
                f"former master."
            ) if outcome == "free_hostile" else (
                f"{display_nation(vassal_name)} breaks with "
                f"{display_nation(lord)}, bought free by {display_nation(nation)}."
            )

        if hasattr(world, "log_event"):
            world.log_event({
                "type": "vassal_defected",
                "vassal": vassal_name,
                "lord": lord,
                "briber": nation,
                "outcome": outcome,
                "marches": bool(marches),   # OCT27-D12(a)
            })
        # GE-3: a satellite bought away during the Congress breaks the hold
        # (both outcomes — the transfer never passes `record_vassal_break`).
        from backend.game_logic.congress import note_rebellion as _congress_lost
        _congress_lost(world, vassal_name, lord, defected_to=nation)
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(
            world, "diplomatic_vassal_defected",
            {"vassal": vassal_name, "lord": lord, "briber": nation,
             "nation": lord},
            "always",
        )
        if lord == getattr(world, 'player_nation', 'France'):
            from backend.notifications import (
                NotificationPriority,
                VASSAL_REBELLION,
                create_notification,
            )
            world.notifications.add(create_notification(
                VASSAL_REBELLION,
                NotificationPriority.HIGH,  # DDB-46: an event
                f"{display_nation(vassal_name)} DEFECTS!",
                message,
                int(world.current_turn),
            ))

        events.append({
            "type": "vassal_defected",
            "nation": nation,
            "vassal": vassal_name,
            "lord": lord,
            "outcome": outcome,
            "message": message,
        })
        break  # one bribe per nation per turn

    return events
