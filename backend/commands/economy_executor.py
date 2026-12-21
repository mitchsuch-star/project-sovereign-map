"""
Economy Executor — Economy, recruitment, garrison, building, and repair commands (R13A)

Extracted from executor.py: _execute_economy, _execute_recruit, _execute_garrison,
_execute_build, _execute_build_watchtower, _execute_repair.
Also includes _calculate_recruit_cost, _extract_building_type, and garrison constants.
"""
import re
from typing import Dict, List, Optional, Tuple
from backend.models.world_state import (
    WorldState, RECRUIT_ARMS, recruit_arm_of,
    INFANTRY_RECRUIT_AMOUNT, CAVALRY_RECRUIT_AMOUNT, ARTILLERY_RECRUIT_AMOUNT,
    INFANTRY_RECRUIT_GOLD_COST_BASE, CAVALRY_RECRUIT_GOLD_COST_BASE, ARTILLERY_RECRUIT_GOLD_COST_BASE,
    INFANTRY_BASE_REGEN,
    LEVY_SUBSTITUTE_MULT, LEVY_SCARCITY_FLOOR, LEVY_SCARCITY_MULT,
    LEVY_MORALE_BASE, LEVY_MORALE_PREMIUM, LEVY_MAX_BATCH, severe_band_threshold,
)
from backend.display_names import marshal_title, plural  # SF5-X3: the ONE style for a marshal in prose
from backend.ai.clause_guards import HONORIFIC as _HONORIFIC  # T0-C: the one spelling of the honorific
from backend.errors import report


# ── CO-4 (Combat Overhaul Phase 2): cap the per-corps regeneration ──────────
# The Field Review saw a besieged corps (Mack in Swabia) reinforce +10,000 in
# a single turn while the best assault removed ~5,000 — frontal attrition was
# literally unwinnable (spec §0.1, metric M3). A corps recruiting AWAY from a
# friendly supply depot or capital cannot raise a full batch: the reinforcement
# is capped to AI_CORPS_REGEN_CAP men. Sweep-tuned (spec §2.1); start 3,000.
#
# GR5: the cap is a property of the SHARED recruit executor, keyed on the
# recruiting corps' supply context — the enemy AI recruit rung supplies the
# cap when its corps is in the field (the input value that differs), and the
# same helper is available to any caller. Per spec §4 Phase 2, the player's
# own base recruit at a capital/depot is untouched (it satisfies the exemption)
# and retreat-recovery is a separate path the cap never sees.
AI_CORPS_REGEN_CAP = 3000


def region_has_friendly_supply(region) -> bool:
    """CO-4: a corps recruiting here can draw a full reinforcement batch —
    the region is a capital or hosts a supply depot. Everywhere else is 'the
    field' and reinforcement is capped to AI_CORPS_REGEN_CAP."""
    if region is None:
        return False
    if getattr(region, "region_type", None) == "capital":
        return True
    try:
        return bool(region.has_building("supply_depot"))
    except Exception as exc:
        report(exc, "economy_executor.region_has_friendly_supply: bool / region.has_building")
        return False


# IQ-2 (Sept 14, 2026): `get_levy_status` called the levy OPEN without asking
# the two location gates `_execute_recruit` asks at the depot — who holds it,
# and will its people answer. `get_nation_capital` returns the AUTHORED
# capital whoever holds it, so with Austria in Paris the dispatch headline,
# the ledger's "The depots are open" line and the region panel advertised
# "10,000 foot cost 450 gold at Paris" while the executor answered "We do not
# control Paris, Your Majesty. Recruitment is impossible there." One predicate
# now, read by both: the levy reads the depot gate (and the status carries
# `capital_held` / `closed_reason`).

# IQ-2 review round (economy lens — pre-existing, found beside the fix): the
# status prices an INFANTRY levy ("10,000 foot for 450g") but `_execute_recruit`
# levies the RECIPIENT's own arm — whichever strong corps stands nearest the
# depot. With Murat nearest Paris and the cavalry pool empty the status read
# OPEN while the executor refused ("our cavalry reserves are insufficient");
# with the pool full it would have raised 5,000 horse at the cavalry price.
# The status is open only when the levy it describes is the one the executor
# would make: the levy names its recipient's arm.

RECRUIT_GATE_NOT_CONTROLLED = "not_controlled"
RECRUIT_GATE_UNREST = "unrest"


def recruit_location_gate(region, acting_nation: str) -> Optional[str]:
    """The recruit executor's LOCATION gates, in its own order — None when
    the depot will levy, else `not_controlled` / `unrest`. The single source
    `_execute_recruit` refuses on and `get_levy_status` opens on."""
    if region.controller != acting_nation:
        return RECRUIT_GATE_NOT_CONTROLLED
    # Stability gate: block entire Unrest tier (stability <= 50).
    if region.stability <= 50:
        return RECRUIT_GATE_UNREST
    return None


def depot_closed_reason(world, region_name: str, region, gate: Optional[str]) -> str:
    """Display: why the depot at `region_name` will not levy ('' when it
    will). One phrasing for the levy status and the ledger's MANPOWER tab."""
    if gate == RECRUIT_GATE_NOT_CONTROLLED:
        holder = (getattr(region, "controller", "") or "") if region is not None else ""
        if holder:
            from backend.game_logic.formations import formed_display_name
            return (f"The depot at {region_name} is closed — {region_name} is in "
                    f"{formed_display_name(world, holder)}'s hands.")
        return f"The depot at {region_name} is closed — {region_name} is lost to us."
    if gate == RECRUIT_GATE_UNREST:
        return (f"The depot at {region_name} is closed — {region_name} is in "
                f"{region.get_stability_label()} (stability {int(region.stability)}/100); "
                f"the populace will not answer the call until stability exceeds 50.")
    return ""


# ── IQ-1 SW-1 "The Substitute Market" ───────────────────────────────────
# The market is open: the verb buys, and the AI rung buys too.

# SR-5a (September 28, 2026): `buy substitutes in <province>` means the
# infantry marshal of ours standing there, and a refusal is a sentence —
# never the fuzzy matcher's error dict stuffed into `message`.


# ═══════════════════════════════════════════════════════════════════════
# IQ-1 IQ1-3 "The Granary and the Alarm"
# ═══════════════════════════════════════════════════════════════════════

# IQ1-3A: substitutes are received on soil that FEEDS us, not only on soil
# we own — the levy feeds on ally soil (the bare
# `region.controller != acting_nation` test was the gate at both seams).
#
# WHY: `_execute_purchase_levy` refused on ownership while
# `world_state._supply_multiplier` — the engine's own supply DECISION, landed
# as PC15-D2 "The Ally's Table" — already feeds a guest army on
# ALLIANCE / DEFENSIVE_ALLIANCE / VASSAL soil at HOME_SUPPLY_MULTIPLIER, and
# `dispatch.py`'s depot-remedy arm says so out loud on the very same fact
# ("the host's magazines already feed us as our own"). Two seams, one fact,
# opposite answers.
#
# MEASURED on the archived spender arm (`commanded_spender40.json`, seed
# historical, --diplomacy accept, 40 turns), reading RECEIPTS at the executor
# and never a difference between two boards: all SIX own-soil refusals
# (Munich ×1, Piedmont ×4, Franconia ×1) were on soil PC15-D2 feeds at 1.5×.
# Opening the gate takes receipts 18,852 → 65,916 gold (3.50×) in 12 of 13
# orders, and the board ends BETTER — 26 provinces against 24, army 161,830
# against 118,735.
#
# NON_AGGRESSION and OPEN_BORDERS hosts still refuse, for free and by
# construction: neither state is in ALLY_SUPPLY_STATES. That is the Ansbach
# line PC15-D2's own comment draws.

# IQ1-3A2: a host's magazines feed your battalion; its TREASURY does not
# subsidise your recruiting: the levy pays the host's price, never the
# foreign capital discount.
#
# `_calculate_recruit_cost` never read `region.controller`, so its 25%
# `region_type == "capital"` discount became newly REACHABLE on an ally's
# capital the moment IQ1-3A opened the gate. Measured at Munich: a full
# batch for 4,959 gold = 165 g per 1,000 men, against the same arm's dearest
# at 1,074. Suppressing it moved receipts 65,916 → 67,572 for identical men.

# AAR-30 (Score Mandate Chunk 2 reserve, Sept 26 2026): the capital
# discount is OURS only. `region_type == "capital"` is true of every
# court's seat whoever holds it, so a levy raised at an occupied enemy
# capital was priced "(capital discount)" — "Lannes recruits 10,000
# infantry for Vienna — 450 gold (capital discount)". The discount now
# needs the province to be the recruiting nation's OWN authored capital
# (`get_nation_capital`), for the AI through the same pricer (GR5).
# `nation=None` (the legacy direct-call sites) keeps the region-type
# rule.


def capital_is_the_nations_own(region, world, nation) -> bool:
    """AAR-30: is this capital-type province `nation`'s own seat?"""
    if not nation:
        return True
    getter = getattr(world, "get_nation_capital", None)
    own = getter(nation) if callable(getter) else None
    return bool(own) and own == getattr(region, "name", None)

# IQ1-3B: bought men are not punished twice — the arrival morale mirrors
# the draft's rung at the premium, and the receipt warns at the rout line.
#
# The DESIGNED premium is `LEVY_MORALE_PREMIUM` — 15 points below a draft.
# But the purchase path wrote a FLAT LEVY_MORALE_BASE while the draft path
# reads `training_ground` (an absolute 70) and Moore's Shorncliffe System (a
# floor of 60), so the real gap was 45 and 35 at those rungs: the one
# counterweight a player can already BUY was silently void for substitutes.
# The rungs are mirrored at the premium, never at an absolute — see
# `substitute_arrival_morale`.

# IQ1-3C: the alarm prices the levy — §0.2's own words, "priced by the threat
# the player's own success creates".
#
# ⚠ RULED — FOR USER CONFIRMATION: a new multiplier on a blessed price.
# Boot-DORMANT by construction on every seed, not by one measurement: the
# authored `threat_level_band` is [65, 75] and the anchor is 75, so the
# multiplier is exactly ×1.00 at every seeded boot. Across the disease arm
# (threat 76 → 90 → 77) it runs ×1.01–×1.15 and moves absorption
# 67,572 → 75,486 (+11.7%) for identical men, provinces and army.
#
# It prices SUBSTITUTES only. `levy_substitute_price` has two callers; the
# term is deliberately NOT in `_calculate_recruit_cost`, which would move
# every recruit price in the game and red blessed pins. So a France that
# ignores the substitute market pays no alarm — deliberate for this slice,
# and an honest question left on the row for the econ owner.

# The threat at which the alarm begins. The authored band's own ceiling, so
# a seeded boot is always exactly ×1.00.
LEVY_ALARM_ANCHOR = 75

# IQ1-3D rider 1: the levy states its terms on every surface that reads it.


def region_feeds_nation(world, nation: str, region) -> bool:
    """Does `region` FEED an army of `nation` — its own soil, or a host's?

    THE SINGLE SOURCE for a question three places were answering
    separately. Extracted verbatim from the `is_fed` computation inside
    `world_state._supply_multiplier`, which is the engine's own supply
    DECISION (PC15-D2 "The Ally's Table"): own soil, or a host at
    ALLIANCE / DEFENSIVE_ALLIANCE / VASSAL.

    NON_AGGRESSION and OPEN_BORDERS are deliberately NOT fed — the Ansbach
    line. A passage right is not a granary.
    """
    if region is None:
        return False
    if region.controller == nation:
        return True
    if not region.controller:
        return False
    return (world.get_diplomatic_state(nation, region.controller)
            in world.ALLY_SUPPLY_STATES)


def _levy_arm_of(marshal, base_cost) -> Optional[str]:
    """The arm a draft levy is of, when the caller did not say: the
    recruiting marshal's own arm (the ONE rule `_execute_recruit` levies
    by), else the arm whose base price it was asked at, else None (then only
    a law on every arm applies)."""
    if marshal is not None:
        from backend.models.world_state import recruit_arm_of
        return recruit_arm_of(marshal)
    return {INFANTRY_RECRUIT_GOLD_COST_BASE: "infantry",
            CAVALRY_RECRUIT_GOLD_COST_BASE: "cavalry",
            ARTILLERY_RECRUIT_GOLD_COST_BASE: "artillery"}.get(int(base_cost or 0))


def substitute_arrival_morale(executor, region, marshal) -> int:
    """The morale bought men arrive at — the DRAFT's rung, less the premium.

    IQ1-3B. The premium is the design (`LEVY_MORALE_PREMIUM`); the RUNG is
    whatever the province and the marshal earn. So:

        bare province          40 − 15 = 25   (byte-identical to pre-IQ1-3)
        training_ground        70 − 15 = 55
        Moore's Shorncliffe    60 − 15 = 45

    ⚠ NOT a shared ABSOLUTE arrival function, which two candidate designs
    prescribed and which would return 70 or 60 for a substitute — BETTER
    than a bare draft's 40 — destroying the premium this exists to protect.
    The mirror is of the rung, at the premium.
    """
    rung = int(executor.RECRUIT_MORALE_BASE)
    if region is not None and region.has_building("training_ground"):
        rung = int(executor.RECRUIT_MORALE_TRAINED)
    if (marshal is not None and hasattr(marshal, "ability")
            and (marshal.ability or {}).get("name") == "Shorncliffe System"
            and rung < 60):
        rung = 60
    return max(0, rung - int(LEVY_MORALE_PREMIUM))


def levy_substitute_price(world, nation: str) -> int:
    """The BASE cost of one substitute batch, before composition.

    A flat `LEVY_SUBSTITUTE_MULT` premium over the drafted price, rising
    with how empty the conscription class is:

        base x MULT x (1 + SCARCITY_MULT x scarcity)
        scarcity = 1 - min(1, pool / LEVY_SCARCITY_FLOOR)

    so a full class sells substitutes at 4x the drafted price and an empty
    one at 16x. The return value is handed to
    `_calculate_recruit_cost` as its `base_cost`, so the capital discount,
    the settling premium, the W6-11 war x3, the ES-3 over-limit ladder and
    MC-2b's Intendance all compose on top exactly as they do for a draft —
    for the player and for the AI, through the one shared helper (GR5), and
    shown = applied by construction.

    Reads two dict lookups and nothing else (GR8).
    """
    pool = int((world.manpower_pools.get(nation) or {}).get("infantry", 0))
    floor = max(1, int(LEVY_SCARCITY_FLOOR))
    scarcity = 1.0 - min(1.0, pool / floor)
    return int(INFANTRY_RECRUIT_GOLD_COST_BASE * LEVY_SUBSTITUTE_MULT
               * (1.0 + LEVY_SCARCITY_MULT * scarcity)
               * levy_alarm_multiplier(world, nation))


def levy_alarm_multiplier(world, nation: str) -> float:
    """IQ1-3C: what the rest of Europe's alarm adds to the price of a man.

    `1 + max(0, threat − LEVY_ALARM_ANCHOR) / 100`. A frightened continent
    does not sell its sons cheaply to the power frightening it — §0.2's
    "priced by the threat the player's own success creates", read off the
    measure the engine already keeps per target.

    Boot-dormant on EVERY seed by construction: the authored
    `threat_level_band` is [65, 75] and the anchor is 75, so `max(0, …)` is
    0 at every seeded boot. `max(0, …)` also means an absent slot is ×1.00
    and never a DISCOUNT.

    Reads one dict slot (GR8).
    """
    threat = int((getattr(world, "threat_by_target", None) or {}).get(nation, 0))
    return 1.0 + max(0, threat - int(LEVY_ALARM_ANCHOR)) / 100.0


def levy_purchase_ceiling(world, nation: str) -> int:
    """The establishment past which substitutes may not be bought.

    `FORCE_LIMIT_SEVERE_BAND` x the force limit — the SAME line above which
    the ES-3 upkeep ladder stops charging half the rate and starts charging
    all of it. You may buy up to the point where keeping the men becomes
    punitive, and not one man past it. 0 means "no limit" (the legacy
    fixture world), the sentinel the levy status already uses.
    """
    return severe_band_threshold(world.get_force_limit(nation) or 0)


def _recruit_block_reason(world) -> str:
    """Why no marshal could take the recruits — CA8-11.

    Position 3.5's levy headline advertises `10,000 foot cost 450 gold at
    Paris`, and `recruit 10000 infantry at Paris` answered *"No marshal is
    available to receive reinforcements at Paris, Sire."* with no reason
    given, in the state a Napoleonic campaign is normally in: every marshal
    in Germany or Italy, and infantry carrying `movement_range` 1. The
    affordance built to give the treasury a use was unusable at the place
    its own headline names.

    `find_nearest_marshal_to_region` already computed the per-marshal
    reasons and discarded them. This states them, and names the rule.
    """
    return _recruit_block_reason_from(
        list(getattr(world, "_last_nearest_marshal_block", None) or []),
        remedy=recruit_remedy(world))


def _recruit_block_reason_from(blocked: List[str], remedy: str = "") -> str:
    """The sentence `_recruit_block_reason` states, from an explicit list —
    CN-1's quote reads the pure selector and has no stash to read.

    PB-2 (the release build, Sept 25 2026): the remedy is DERIVED
    (`recruit_remedy`) — an order the board takes today, or the price gap
    said plainly — never the old hard-coded "recruit 10000 infantry with
    Ney", which the treasury refused in the next breath on turn 1 of the
    shipped campaign (1,003 gold against 800)."""
    if not blocked:
        return ""
    shown = "; ".join(blocked[:3])
    more = f" (and {len(blocked) - 3} others)" if len(blocked) > 3 else ""
    tail = remedy or "March a corps within range, or name one directly."
    return (f" Recruits join a marshal who can reach the depot: {shown}"
            f"{more}. {tail}")


# ═══════════════════════════════════════════════════════════════════════
# CN "The Chip Names the Man" (the Command-Road Queue, slice 3)
# ═══════════════════════════════════════════════════════════════════════
# Build contract: docs/audits/RECRUIT_ARM_UX_2026_09_20.md (R1 ≡ CN-1, R2 ≡
# CN-2). Measured on the 1805 boot through POST /command before a line was
# written: of 90 recruit chips the region panel renders, 69 refused and 14
# of the 21 that acted delivered an arm the label did not name — the arm
# word was read ONCE, to build a footnote, after the gold was spent.
# `recruit cavalry in Rhineland` raised 3,000 INFANTRY via Davout for 741g;
# `recruit infantry in Franche-Comte` raised 3,000 CAVALRY via Murat for
# 1,504g while Lannes, infantry, stood in the same province at 872g.
#
# ⚖ THE DISTINCTION, argued at the seam so the next reader does not revert
# it. The requested arm is ILLEGITIMATE as an override on a NAMED marshal —
# a marshal IS his corps and its arm is fixed, so `Murat, recruit infantry`
# raises horse and says so (PF-7's "surface or reject — never honour an
# arbitrary arm", pinned in test_pf7_recruit_arm_amount_bombard.py and left
# untouched). It is entirely LEGITIMATE as a SELECTION KEY where the game
# is choosing the man freely: `recruit cavalry in Rhineland` names no
# marshal, and the old choice was an arbitrary `(distance, -strength)`
# tiebreak the player never made. Keying it takes nothing from anyone.
# The rule: the arm chooses the man.

# CRT-2 / CQ-29 (Score Mandate Chunk 3, SR-3b, September 26, 2026): A NAMED
# PROVINCE IS NEVER REPLACED. A recruit / build / repair whose named province
# does not resolve exactly is read through the executor's REGION MATCHER
# (`CommandExecutor._fuzzy_match_region`, the march road's own): a typed
# mistake is read as the province it meant and the reading is SAID on every
# answer that comes back; a nation is answered with its provinces; a place
# the map does not hold is refused free. A recruit is never raised at the
# capital in its stead. Measured before: `recruit infantry in Swabbia` and
# `in Atlantis` raised 10,000 men at Paris for 654 gold; `build … in
# Brittanny` answered "Specify a region". An exact name (every AI order)
# never reaches the matcher.
# SF7-X11 (Score Finish Step 7 slice 5b): a named marshal still levies where he
# stands (PF-7), but a different province named beside him is refused free
# rather than silently replaced. False restores the levy at his province.
A_NAMED_LEVY_GROUND_IS_HONOURED = True

_ARM_NOUN = {"infantry": "foot", "cavalry": "horse", "artillery": "guns"}


def _levy_arm_constants(arm: str):
    """(batch, base gold) for an arm — the executor's own table."""
    if arm == "artillery":
        return ARTILLERY_RECRUIT_AMOUNT, ARTILLERY_RECRUIT_GOLD_COST_BASE
    if arm == "cavalry":
        return CAVALRY_RECRUIT_AMOUNT, CAVALRY_RECRUIT_GOLD_COST_BASE
    return INFANTRY_RECRUIT_AMOUNT, INFANTRY_RECRUIT_GOLD_COST_BASE


def _msg_no_recipient(location: Optional[str], blocked: List[str],
                      remedy: str = "") -> str:
    where = f" at {location}" if location else ""
    return (f"Berthier scans the dispatches. 'No marshal is available to "
            f"receive reinforcements{where}, Sire.'"
            f"{_recruit_block_reason_from(blocked, remedy)}")


def _msg_not_controlled(location: str, marshal: Optional[str] = None) -> str:
    # DD-0 S4 (SFR-H7): a levy refused on foreign ground names the MAN who
    # stands there, not the ground alone — "raise more infantry for Davout's
    # corps" was answered "We do not control Swabia" with Davout unnamed.
    if marshal:
        return (f"Berthier frowns. 'We do not control {location}, Your Majesty — "
                f"{marshal} stands there on foreign ground. Recruitment is impossible there.'")
    return (f"Berthier frowns. 'We do not control {location}, Your Majesty. "
            f"Recruitment is impossible there.'")


def _msg_unrest(location: str, region) -> str:
    return (f"Berthier advises caution. '{location} is in "
            f"{region.get_stability_label()} (stability {region.stability}/100). "
            f"The populace will not answer our call until stability exceeds 50.'")


def _msg_pool_short(world, nation: str, arm: str, available: int,
                    need: int, who: str = "") -> str:
    if arm == "artillery":
        regen_rate = world.get_artillery_regen_rate(nation)
    elif arm == "cavalry":
        regen_rate = world.get_cavalry_regen_rate(nation)
    else:
        regen_rate = world.get_manpower_regen_rates(nation)["infantry"]
    turns_until = max(1, (need - available + regen_rate - 1) // regen_rate)
    plural = "s" if turns_until > 1 else ""
    head = ""
    if who:
        from backend.display_names import humanize_entity_name
        head = f"{humanize_entity_name(who)}'s {arm} levy: "
    return (f"{head}Berthier consults his ledgers. 'Sire, our {arm} reserves are "
            f"insufficient. Pool: {available:,}, need: {need:,}. "
            f"Recovering +{regen_rate:,}/turn — available in ~{turns_until} "
            f"turn{plural}.'")


def _msg_treasury(cost: int, have: int, who: str = "", arm: str = "",
                  owed: str = "") -> str:
    """SF-CMD-1 W9 / CRT-9 (Oct 3, 2026): the refusal names the man and the
    order it refused — "Murat's cavalry levy: … Need 1,504 gold, have 800."
    A board refusal that names neither reads as the parser's (the HOLD
    rule), and the player cannot tell which order was priced.
    `owed` (S14E-X196 / S14E-D19): `instruments.FREE_OF_OBLIGATIONS` where
    `have` is the player's CHEST, below the coffers - "have 400 gold free of
    its obligations"; '' (every AI court, and nothing owed) is the old text."""
    head = ""
    if who:
        from backend.display_names import humanize_entity_name
        head = f"{humanize_entity_name(who)}'s {arm + ' ' if arm else ''}levy: "
    held = f"{int(have):,} gold{owed}" if owed else f"{int(have):,}"
    return (f"{head}Berthier shakes his head. 'The treasury cannot support this, "
            f"Sire. Need {int(cost):,} gold, have {held}.'")


def _msg_subs_wrong_arm(marshal) -> str:
    arm = "cavalry" if getattr(marshal, "cavalry", False) else "artillery"
    return (f"There is no market in {arm}, Sire — a substitute may carry "
            f"a musket, not ride a trooper's horse nor serve a gun. "
            f"{marshal.name} commands {arm}; the class must be called.")


def _msg_subs_not_fed(region, marshal: Optional[str] = None) -> str:
    held_by = region.controller or "no one"
    # DD-0 S4 (SFR-H7's third line, the HOLD arm): the man who stands there
    # is named when the player named him.
    stands = f" — {marshal} stands there" if marshal else ""
    return (f"We do not hold {region.name}, Sire{stands}, and {held_by} does not "
            f"feed our battalions. Substitutes are received on ground we "
            f"hold or a host's whose magazines are open to us.")


def _msg_subs_no_room(standing: int, ceiling: int, room: int,
                      per_batch_men: int) -> str:
    short = per_batch_men - max(0, room)
    return (f"Berthier closes the ledger. 'The establishment stands "
            f"at {standing:,} against a ceiling of {ceiling:,}, Sire. "
            f"A battalion bought above that line is paid for twice "
            f"over. We should need {short:,} fewer men under arms "
            f"before the depots could take another {per_batch_men:,}.'")


def _msg_subs_treasury(per_batch: int, gold_cost: int, batches: int,
                       treasury: int, owed: str = "") -> str:
    """`treasury` is the purse the order was gated against - the player's
    CHEST (S14E-X196 / S14E-D19); `owed` = `FREE_OF_OBLIGATIONS` where the
    coffers hold more, '' otherwise (every AI court, nothing owed)."""
    afford = treasury // per_batch if per_batch else 0
    tail = (f" We could stand {afford:,} batch"
            f"{'es' if afford != 1 else ''} at that price."
            if afford else "")
    held = f"{treasury:,} gold{owed}" if owed else f"{treasury:,}"
    return (f"Berthier shakes his head. 'Substitutes are {per_batch:,} "
            f"gold the battalion, Sire — {gold_cost:,} for "
            f"{batches}. The treasury holds {held}.{tail}'")


def substitute_quote(world, region_name: str,
                     nation: Optional[str] = None) -> Dict:
    """CN-4: what the region panel's Substitutes chip — `buy substitutes for
    <recipient>`, one batch — would do, or the refusal in the executor's own
    sentence. The recipient is chosen HERE and named on the chip (the first
    infantryman of ours standing in the province: the market sells muskets,
    not horses or guns), and the gates run in `_execute_purchase_levy`'s
    order through the same message builders. Measured before: the chip
    quoted the NATIONAL batch ("4,012g per 10,000") while every field
    purchase delivers 3,000, it was gated on a national room flag while the
    executor gates per batch size, and at Franche-Comte it named Murat — a
    cavalryman the executor always refuses. PURE.

    Returns `{}` where no marshal of ours stands (the row does not render:
    there is nobody to name)."""
    nation = nation or world.player_nation
    region = world.get_region(region_name)
    if region is None:
        return {}
    from backend.game_logic.contingent import levy_passes_over
    ours = [m for m in world.get_marshals_in_region(region_name)
            if m.nation == nation and m.strength > 0
            and not getattr(m, "captured_by", "")
            # SF5-RV1: the market never names a serving contingent.
            and not levy_passes_over(world, m)]
    if not ours:
        return {}
    infantry = [m for m in ours if recruit_arm_of(m) == "infantry"]
    marshal = infantry[0] if infantry else ours[0]
    quote = {"ok": False, "kind": "", "reason": "", "short": "", "terms": "",
             "recipient": marshal.name, "men": 0, "price": 0,
             "field_capped": False, "room": 0}

    def refuse(kind, reason, short):
        quote.update(kind=kind, reason=reason, short=short)
        return quote

    # The routing layer refuses an order of state first — in its own words,
    # the man it names included (SF7-X42: the chip quotes what the gate says).
    if int(getattr(world, "admin_actions_remaining", 0) or 0) < 1:
        from backend.commands.executor import spent_day_sentence
        waits = spent_day_sentence(
            world, {"marshal": marshal.name, "action": "purchase_levy"}, {})
        return refuse("no_admin_ap", (
            f"No administrative actions remaining this turn. (Military "
            f"commands: {int(world.actions_remaining)} remaining)"
            + (f" {waits}" if waits else "")),
            "no administrative action left this turn")
    if recruit_arm_of(marshal) != "infantry":
        arm = recruit_arm_of(marshal)
        return refuse("wrong_arm", _msg_subs_wrong_arm(marshal),
                      f"{marshal.name} commands {arm} — the market sells "
                      f"muskets, not horses or guns")
    if not region_feeds_nation(world, nation, region):
        return refuse("not_fed", _msg_subs_not_fed(region, marshal.name),
                      "this ground does not feed our battalions")
    in_the_field = not region_has_friendly_supply(region)
    per_batch_men = (AI_CORPS_REGEN_CAP if in_the_field
                     else INFANTRY_RECRUIT_AMOUNT)
    quote.update(men=int(per_batch_men), field_capped=bool(in_the_field))
    ceiling = levy_purchase_ceiling(world, nation)
    if ceiling:
        standing = int(world.calculate_turn_upkeep(nation)["total_strength"])
        room = ceiling - standing
        quote["room"] = int(max(0, room))
        if room < per_batch_men:
            return refuse("no_room", _msg_subs_no_room(
                standing, ceiling, room, per_batch_men),
                "no room under the establishment — the market buys back "
                "only what you have lost")
    base = levy_substitute_price(world, nation)
    per_batch = int(_levy_pricer()._calculate_recruit_cost(
        region, world, base_cost=base, nation=nation, marshal=marshal,
        foreign_soil=(region.controller != nation), draft=False))
    quote["price"] = per_batch
    # S14E-X196 / S14E-D19: the player's purse is the ONE chest (`purse_of`)
    from backend.game_logic.instruments import owed_suffix, purse_of
    coffers, treasury = purse_of(world, nation)
    if treasury < per_batch:
        owed = owed_suffix(coffers, treasury)
        return refuse("treasury", _msg_subs_treasury(
            per_batch, per_batch, 1, treasury, owed=owed),
            f"{per_batch:,}g — the treasury holds {treasury:,}g{owed}")
    terms = f"{marshal.name} · {per_batch_men:,} men · {per_batch:,}g"
    if in_the_field:
        terms += " · field levy"
    quote.update(ok=True, kind="ok", terms=terms)
    return quote


def recruit_ground_refusal(world, location: str, nation: str) -> Tuple[str, str]:
    """CN-3: the GROUND's own refusal where the game chooses the man —
    `(kind, sentence)`, or `("", "")` when the ground will levy.

    It is asked BEFORE the man is chosen, because no marshal can remedy it.
    Measured with the man first (CN-2 as landed): `recruit artillery in
    Milan` — Kingdom of Italy's soil, where no French levy is raised
    (ruling D5) — answered 'No marshal of artillery can reach Milan …
    commission Marmont (4500g)', a 4,500-gold remedy for a refusal no
    commission lifts, while the infantry chip beside it said the truth; and
    `recruit in Vienna` told the player to march a corps within range of
    Austria's capital. The NAMED road keeps its own order — there the ground
    is the named man's own ground, and the gate below the selection reads
    it."""
    region = world.get_region(location)
    if region is None:
        return "unknown_region", f"Unknown region: {location}"
    gate = recruit_location_gate(region, nation)
    if gate == RECRUIT_GATE_NOT_CONTROLLED:
        return "not_controlled", _msg_not_controlled(location)
    if gate == RECRUIT_GATE_UNREST:
        return "unrest", _msg_unrest(location, region)
    return "", ""


def recruit_remedy(world, nation: Optional[str] = None) -> str:
    """PB-2 (the release build, Sept 25 2026): what a player refused for want
    of a receiver can type INSTEAD — derived from the board (CQ-19's rule: a
    remedy names an order the game takes). The cheapest levy a standing corps
    of ours can raise today, as the order that raises it and what it costs;
    failing that, the price gap — the treasury against the cheapest levy —
    said plainly, so turn 1's `recruit` refusal (800 gold against 872) no
    longer hands out an order the treasury refuses in the next breath.

    Memoised per board state (turn, chest, the roster's positions and
    strengths): the map summary quotes every province each response, and on
    the boot most of them have no receiver."""
    nation = nation or world.player_nation
    roster = tuple(sorted(
        (m.name, str(m.location), int(m.strength))
        for m in world.marshals.values()
        if m.nation == nation and m.strength >= 1000
        and not getattr(m, "captured_by", "")))
    from backend.game_logic.reforms import laws_signature
    # S14E-X196 / S14E-D19: the remedy names the CHEST (`purse_of`), so the
    # memo keys on it too - a settlement payment ratified mid-turn moves the
    # chest while the coffers hold the same gold
    from backend.game_logic.instruments import purse_of
    coffers, chest = purse_of(world, nation)
    key = (nation, int(getattr(world, "current_turn", 0) or 0),
           int(coffers), roster,
           laws_signature(world, nation)) + ((int(chest),) if chest != coffers else ())
    cached = getattr(world, "_recruit_remedy_cache", None)
    if cached and cached[0] == key:
        return cached[1]
    affordable = []
    priced = []
    seen = set()
    for name, location, _strength in roster:
        if location in seen or location not in world.regions:
            continue
        seen.add(location)
        q = _recruit_quote_core(world, location, None, nation, with_remedy=False)
        if q.get("ok"):
            affordable.append((int(q["price"]), int(q["amount"]),
                               str(q["arm"]), str(q["recipient"])))
        elif q.get("kind") == "treasury":
            priced.append((int(q["price"]), int(q["amount"]), str(q["arm"]),
                           str(q["recipient"]), int(q.get("have") or 0),
                           str(q.get("owed") or "")))
    if affordable:
        price, amount, arm, name = min(affordable)
        noun = _ARM_NOUN.get(arm, arm)
        text = (f"March a corps within range, or raise them where one stands: "
                f"\"{name}, recruit {arm}\" — {amount:,} {noun} for {price:,} gold.")
    elif priced:
        price, amount, arm, name, have, owed = min(priced)
        noun = _ARM_NOUN.get(arm, arm)
        text = (f"March a corps within range. The treasury holds {have:,} gold{owed}; "
                f"the cheapest levy, {amount:,} {noun} with {name} "
                f"(\"{name}, recruit {arm}\"), costs {price:,}.")
    else:
        text = "March a corps within range, or name one directly."
    try:
        world._recruit_remedy_cache = (key, text)
    except Exception as exc:  # a frozen/proxy world object — the cache is optional
        report(exc, "economy_executor.recruit_remedy: world._recruit_remedy_cache")
    return text


def _arm_men(world, nation: str, arm: str) -> Tuple[List, List]:
    """S14G-18 (Pre-Deploy S14h part 2, October 26, 2026): `(own, client)` —
    the living, free marshals of `nation` who command `arm`, split by the ONE
    predicate the levy selector already uses (`contingent.levy_passes_over`,
    SF5-RV1): `own` are corps the lord's levy can fill, `client` are a
    serving contingent's men (the satellite raises and pays them). Measured
    before: `recruit_arm_remedy` and `named_arm_refusal` built their list
    straight from `world.marshals`, so a refusal named Holland's Dumonceau —
    'march him within reach, or give him the order yourself' — and the named
    order then ran into `contingent.lord_fill_refusal`."""
    from backend.game_logic.contingent import levy_passes_over
    from backend.models.world_state import gun_park_is_full
    own, client = [], []
    for m in world.marshals.values():
        if (m.nation == nation and m.strength > 0
                and not getattr(m, "captured_by", "")
                and recruit_arm_of(m) == arm):
            if gun_park_is_full(m):
                continue                # FUN-B5 PARK: a full gun park is no road to the guns (`_full_parks`)
            (client if levy_passes_over(world, m) else own).append(m)
    return own, client


def _full_parks(world, nation: str, arm: str) -> str:
    """FUN-B5 PARK: "Marmont's gun park is full (60 guns)" for each gun corps
    of `nation` that takes no levy — the reason the two remedy sentences do
    not send the player to him ('' for another arm, or where none is full)."""
    if arm != "artillery":
        return ""
    from backend.game_logic.battle_field import MEN_A_GUN
    from backend.models.world_state import gun_park_is_full
    full = sorted((m for m in world.marshals.values()
                   if m.nation == nation and m.strength > 0
                   and not getattr(m, "captured_by", "") and gun_park_is_full(m)),
                  key=lambda m: m.name)
    return "; ".join(f"{m.name}'s gun park is full ({int(m.strength) // MEN_A_GUN} guns)" for m in full)


def _in_levy_reach(world, marshal, region_name: Optional[str]) -> bool:
    """S14G-18: the selector's own reach test (`ready_marshals_near`: a corps
    of 1,000 or more within its movement range of the province)."""
    if not region_name or marshal.strength < 1000:
        return False
    try:
        d = world.get_distance(marshal.location, region_name)
    except Exception as exc:
        report(exc, "economy_executor._in_levy_reach: world.get_distance")
        return False
    return d is not None and 0 <= d <= marshal.movement_range


def _client_court(world, marshal) -> str:
    """S14G-18: the court that pays a contingent's men, as the prose names it
    ("Holland"); '' where the marshal commands no serving contingent."""
    from backend.display_names import display_nation, with_definite_article
    from backend.game_logic.contingent import contingent_of
    vassal = contingent_of(world, marshal)
    return with_definite_article(display_nation(vassal)) if vassal else ""


def contingent_arm_clause(world, nation: str, arm: str,
                          region_name: Optional[str], *,
                          own_corps: bool) -> str:
    """S14G-18: the blocked reason, in one sentence, when the man of `arm`
    who stands within reach of `region_name` is a serving contingent's —
    "Dumonceau commands our foot here, but Holland pays its men — recruit
    into one of our own corps." ('' when no such man is in reach). Built ONCE
    here; the refusal ("No marshal of infantry can reach …"), the quote's
    `remedy` (the region chip's words) and the desk's levy answers all read
    it through `recruit_arm_remedy`. `own_corps` False (no corps of ours
    commands the arm) drops the tail: the commission road follows instead."""
    noun = _ARM_NOUN.get(arm, arm)
    men = sorted((m for m in _arm_men(world, nation, arm)[1]
                  if _in_levy_reach(world, m, region_name)),
                 key=lambda m: m.name)
    if not men:
        return ""
    parts = []
    for m in men:
        where = "here" if m.location == region_name else f"at {m.location}"
        parts.append(f"{m.name} commands our {noun} {where}, but "
                     f"{_client_court(world, m)} pays its men")
    tail = " — recruit into one of our own corps" if own_corps else ""
    return "; ".join(parts) + tail + "."


def recruit_arm_remedy(world, nation: str, arm: str,
                       region_name: Optional[str] = None) -> str:
    """CN-2: the way to an arm nobody in range commands — DERIVED from the
    board, never written in (the memo's R2 item 9). The NEAREST commander of
    that arm who serves is named with the order that reaches him; failing
    that, the cheapest candidate of that arm on the commission bench, with
    his price; failing that, the plain fact.

    S14G-18 (Pre-Deploy S14h part 2, October 26, 2026): a serving
    contingent's man is NOT a commander the lord's levy can reach (the
    selector passes over him - `levy_passes_over`) - he is dropped from the
    nearest-commander list and, where he stands within reach of the
    province, named with why (`contingent_arm_clause`) ahead of the way on;
    a corps of ours already AT the province is not told to be marched
    'within reach'."""
    noun = _ARM_NOUN.get(arm, arm)
    serving, _client = _arm_men(world, nation, arm)
    blocked = contingent_arm_clause(world, nation, arm, region_name,
                                    own_corps=bool(serving))
    lead = f"{blocked} " if blocked else ""
    of_ours = " of our own" if blocked and not serving else ""
    _parks = _full_parks(world, nation, arm)
    if _parks:
        lead = f"{_parks}. " + lead                 # FUN-B5 PARK: why he is not the road
    if serving:
        def _near(m):
            try:
                d = (world.get_distance(m.location, region_name)
                     if region_name else 0)
            except Exception as exc:
                report(exc, "economy_executor.recruit_arm_remedy._near: world.get_distance")
                d = 0
            return (d if d is not None and d >= 0 else 999,
                    -int(m.strength), m.name)
        serving.sort(key=_near)
        man = serving[0]
        # CN-3: the named order levies on HIS ground, so it is offered only
        # where that ground would levy. Measured with it unconditional: Paris
        # at boot told the player "give him the order yourself: 'Massena,
        # recruit infantry'" — Massena stands on Milan, Kingdom of Italy's
        # soil, and that order is refused ("We do not control Milan").
        his_ground = world.get_region(man.location)
        levies_there = (his_ground is not None
                        and recruit_location_gate(his_ground, nation) is None)
        if region_name and man.location == region_name:
            # S14G-18: he stands AT the province already (too weak for the
            # selector, or the arm's pick passed over him) - 'march him
            # within reach' meant nothing; only his own order remains.
            named = (f" — give him the order yourself: "
                     f"'{man.name}, recruit {arm}'" if levies_there else "")
            return lead + f"{man.name} commands our {noun} here{named}."
        order = ""
        if levies_there:
            order = (f", or give him the order yourself: "
                     f"'{man.name}, recruit {arm}'")
        return lead + (f"{man.name} commands our {noun} at {man.location} — "
                       f"march him within reach{order}.")
    from backend.game_logic.recruitment import candidate_arm, get_marshal_pool
    bench = [c for c in get_marshal_pool(world, nation)
             if candidate_arm(c) == arm and c.get("name")
             and c.get("name") not in world.marshals]
    if bench:
        bench.sort(key=lambda c: (int(c.get("cost", 0) or 0),
                                  str(c.get("name"))))
        cand = bench[0]
        if _parks:
            return lead + (f"Commission {cand['name']} ({int(cand.get('cost', 0) or 0)}g) "
                           f"and he raises another corps of {noun}.")
        return lead + (f"No commander of {noun}{of_ours} serves us — commission "
                       f"{cand['name']} ({int(cand.get('cost', 0) or 0)}g) and he "
                       f"raises a corps of {noun}.")
    if _parks:
        return lead + f"No other commander of {noun} serves us, and none waits on the bench."
    return lead + (f"No commander of {noun}{of_ours} serves us, and none "
                   f"waits on the bench.")


_LEVY_RECIPIENT_RE = re.compile(
    r"\b(?:for|to)\s+(?:" + _HONORIFIC + r")?(?P<name>[A-Za-z][A-Za-z'’-]+)")
_LEVY_NOT_A_RECIPIENT = frozenset({
    "infantry", "cavalry", "artillery", "guns", "horse", "foot", "men", "troops",
    "recruits", "conscripts", "levy", "levies", "reinforcements", "strength",
    "full", "war", "battle", "campaign", "front", "army", "corps", "guard",
})


def unbound_levy_recipient(world, raw_text: str) -> Optional[Dict]:
    """T0-C (CMDFEEL-10, GR-29): the recipient a levy NAMES that the roster
    cannot bind — "recruit for Marmont" with Marmont on the bench, "recruit
    for Zorblax" with no such man. ``{"name", "on_the_bench"}`` or None: a
    roster name (the parser bound him), a province, a court, an arm word or a
    closed-class word is never read as one; a name the bench holds is read
    whatever its case, any other only when the player capitalised it (so
    "recruit for the campaign" falls through untouched)."""
    if world is None or not raw_text:
        return None
    from backend.ai import clause_guards as _cg
    from backend.ai.llm_client import name_match_patterns
    from backend.ai.nation_names import resolve_typed_nation
    from backend.game_logic.recruitment import find_candidate
    roster_forms = set()
    for name in (getattr(world, "marshals", None) or {}):
        roster_forms.add(str(name).lower())
        roster_forms.update(p.lower() for p in name_match_patterns(str(name)))
    for m in _LEVY_RECIPIENT_RE.finditer(raw_text):
        # "for Davout's corps" names Davout — the possessive is not the name
        token = re.sub(r"['’]s$", "", m.group("name"))
        low = token.lower()
        if low in _LEVY_NOT_A_RECIPIENT or low in _cg._NOT_A_NAME or low in roster_forms:
            continue
        if world.get_region(token) is not None or resolve_typed_nation(token, world):
            continue
        candidate = find_candidate(world, world.player_nation, token)
        if candidate:
            return {"name": str(candidate.get("name") or token), "on_the_bench": True}
        if token[:1].isupper():
            return {"name": token, "on_the_bench": False}
    return None


def named_arm_refusal(world, marshal, arm: str) -> str:
    """DDB-R5 (Pre-Deploy S13b part 3; `DESIGN_REFINEMENT.md` DDB-D5 — REFUSE
    AT NO COST, NAMING BOTH ROADS, CN-2's own pre-stated branch): a named
    marshal asked for an arm he does not command is refused before anything
    is spent — "recruit artillery for Augereau" raised 10,000 foot for 518g
    and the last admin action, noted after. Both roads are named: his own
    order, and the nearest commander of the asked arm who serves (his order
    where his ground levies) or the cheapest such candidate on the
    commission bench. Player orders only (no AI recruit passes an arm)."""
    his = recruit_arm_of(marshal)
    his_noun, noun = _ARM_NOUN.get(his, his), _ARM_NOUN.get(arm, arm)
    article = "an" if arm[:1] in "aeiou" else "a"
    # S14G-18 (Pre-Deploy S14h part 2, October 26, 2026): a serving
    # contingent's man is no road to the arm - his satellite raises and pays
    # his men (`levy_passes_over`, the selector's own predicate) - so he is
    # never the corps this refusal sends the player to.
    serving, client = _arm_men(world, marshal.nation, arm)
    if serving:
        def _near(m):
            try:
                d = world.get_distance(marshal.location, m.location)
            except Exception as exc:
                report(exc, "economy_executor.named_arm_refusal._near: world.get_distance")
                d = None
            return (d if d is not None and d >= 0 else 999, -int(m.strength), m.name)
        man = min(serving, key=_near)
        ground = world.get_region(man.location)
        if ground is not None and recruit_location_gate(ground, marshal.nation) is None:
            road = f"'{man.name}, recruit' raises them at {man.location}"
        else:
            road = (f"{man.name} commands ours at {man.location}, ground that "
                    f"takes no levy — march him onto our own soil first")
    else:
        from backend.game_logic.recruitment import candidate_arm, get_marshal_pool
        bench = sorted((c for c in get_marshal_pool(world, marshal.nation)
                        if candidate_arm(c) == arm and c.get("name")
                        and c.get("name") not in world.marshals),
                       key=lambda c: (int(c.get("cost", 0) or 0), str(c.get("name"))))
        road = (f"commission {bench[0]['name']} "
                f"({int(bench[0].get('cost', 0) or 0):,}g)" if bench else
                "none serves us, and none waits on the bench")
        _parks = _full_parks(world, marshal.nation, arm)
        if _parks:                                  # FUN-B5 PARK: why he is not the road
            road = _parks + " — " + (road if bench else "no other serves us, and none waits on the bench")
        if client:
            # S14G-18: say why the man who commands the arm is not the road.
            lent = min(client, key=lambda m: m.name)
            road = (f"{lent.name} commands ours at {lent.location}, but "
                    f"{_client_court(world, lent)} pays his men — " + road)
    return (f"{marshal.name} commands {his} — '{marshal.name}, recruit' raises "
            f"{his_noun} for him; {noun} are raised by {article} {arm} corps — "
            f"{road}. Nothing was spent.")


def _msg_no_arm_in_range(world, nation: str, arm: str,
                         location: Optional[str], ready) -> str:
    """CN-2: the requested arm has no recipient in range — say who IS in
    range and what he commands, name the remedy, and spend nothing. Never a
    silent substitution."""
    where = f" {location}" if location else " the depot"
    # S14G-18 (Pre-Deploy S14h part 2, October 26, 2026): where the only man
    # of this arm within reach is a serving contingent's, 'none of ours
    # stands within reach' was followed by 'Dumonceau commands our foot at
    # Normandy' - the remedy (`recruit_arm_remedy`) now says why he is not
    # the recipient, and this clause says 'none of our own corps'.
    nobody = ("none of our own corps stands within reach"
              if contingent_arm_clause(world, nation, arm, location,
                                       own_corps=True)
              else "none of ours stands within reach")
    shown = (", ".join(f"{m.name} commands {recruit_arm_of(m)}"
                       for m, _d in ready[:3])
             or nobody)
    return (f"Berthier checks the order of battle. 'No marshal of {arm} can "
            f"reach{where}, Sire — {shown}.' "
            f"{recruit_arm_remedy(world, nation, arm, location)}"
            f" Nothing was spent.")


def repair_work(region, building_type: str, raw: str) -> str:
    """The work a repair order mends: the one named, else — for the explicit
    plural ("repair buildings in Paris", the region panel's chip, WO slice 8
    [V-2]) — the first damaged work in build order, then the watchtower; ""
    for war damage."""
    if building_type:
        return building_type
    raw = str(raw or "").lower()
    if "building" in raw or "works" in raw:
        damaged = next((b["type"] for b in region.buildings if b.get("damaged", False)), None)
        if damaged:
            return damaged
        if getattr(region, "watchtower", "none") == "damaged":
            return "watchtower"
    return ""


def repair_refusal(world, region, nation: str, building_type: str) -> str:
    """Why a repair would be refused — "" when it would be made: our soil,
    the gold, then something damaged to mend, in `_execute_repair`'s order
    and its words (row FUN, FUN-6: one source for the executor and the line
    under the command box)."""
    name = region.name
    if region.controller != nation:
        return f"Cannot repair in {name} — not controlled by {nation}"
    from backend.game_logic.instruments import owed_suffix, purse_of
    coffers, purse = purse_of(world, nation)
    cost = EconomyExecutor.REPAIR_COST
    if purse < cost:
        return (f"Insufficient gold! Need {cost}, have {purse}"
                f"{' gold' + owed_suffix(coffers, purse) if purse < coffers else ''}")
    if building_type == "watchtower":
        return "" if getattr(region, "watchtower", "none") == "damaged" else (
            f"No damaged watchtower in {name}")
    if building_type:
        if any(b["type"] == building_type and b.get("damaged", False) for b in region.buildings):
            return ""
        return f"No damaged {building_type.replace('_', ' ')} in {name}"
    if region.war_damage <= 0:
        return f"No war damage to repair in {name}"
    return ""


def watchtower_refusal(world, region, nation: str) -> str:
    """Why `build watchtower in <region>` would be refused — "" when it would
    be raised. The executor's own gates, in its order and its words: our
    soil, not one there or rising, stability above 50, the gold (the player
    is gated against the ONE chest, `purse_of`; S14E-X196 / S14E-D19).
    Row FUN, FUN-6 (S16-18): one source for `_execute_build_watchtower` and
    the line under the command box."""
    name = region.name
    if region.controller != nation:
        return f"Cannot build in {name} — not controlled by {nation}"
    if region.watchtower in ("active", "damaged"):
        status = "an active" if region.watchtower == "active" else "a damaged"
        return f"{name} already has {status} watchtower"
    if region.watchtower == "under_construction":
        return f"Already constructing a watchtower in {name}"
    if region.stability <= 50:
        return (f"Cannot build in {name} — region stability too low "
                f"({region.stability}/100). Need 51+.")
    from backend.game_logic.instruments import owed_suffix, purse_of
    coffers, purse = purse_of(world, nation)
    cost = EconomyExecutor.WATCHTOWER_GOLD_COST
    if purse < cost:
        return (f"Insufficient gold! Need {cost}, have {purse}"
                f"{' gold' + owed_suffix(coffers, purse) if purse < coffers else ''}")
    return ""


def recruit_quote(world, region_name: str, arm: Optional[str] = None,
                  nation: Optional[str] = None) -> Dict:
    """CN-1: what `recruit [<arm>] in <region>` would do — the recipient,
    the arm he raises, the gold he will be charged, the men who will
    actually arrive after the CO-4 field cap — or the refusal, in the very
    sentence the executor would print. Built from the executor's OWN
    selector (`ready_marshals_near`, the pure core of
    `find_nearest_marshal_to_region`), gates, field cap, pool check and
    pricer, in the executor's order; `_execute_recruit` refuses through the
    same message builders. PURE: it reads the board and changes nothing.

    The drift pin in tests/test_cn_the_chip_names_the_man.py drives the real
    `POST /command` on every province and asserts recipient, price and
    amount equal what the executor actually does — so a check added to one
    and not the other cannot ship green.
    """
    quote = _recruit_quote_core(world, region_name, arm, nation)
    quote["short"], quote["terms"] = _recruit_quote_display(quote, arm)
    return quote


def _recruit_quote_display(quote: Dict, arm: Optional[str]):
    """CN-3: the chip's own words — `terms` for a levy that will be made
    (the man, the men, the gold, the pool it draws on), `short` for one that
    will not (the reason in a few words, the remedy when there is one). The
    long `reason` is the executor's sentence; the chip reads these so the
    client re-derives nothing (the memo's R3)."""
    kind = quote.get("kind")
    noun = _ARM_NOUN.get(quote.get("arm") or arm or "", "men")
    if quote.get("ok"):
        terms = (f"{quote['recipient']} · {int(quote['amount']):,} {noun} · "
                 f"{int(quote['price']):,}g")
        if quote.get("field_capped"):
            terms += " · field levy"
        if quote.get("pool") is not None:
            terms += f" (pool {int(quote['pool']):,})"
        return "", terms
    short = {
        "no_admin_ap": "no administrative action left this turn",
        "unknown_region": "no such province",
        "no_recipient": "no marshal of ours stands within reach",
        "not_controlled": ("not our soil — our levies are raised on our own "
                           "ground"),
    }.get(kind, "")
    if kind == "no_arm_in_range":
        short = quote.get("remedy", "")
    elif kind == "unrest":
        short = quote.get("unrest_label", "the populace will not answer")
    elif kind == "pool_short":
        short = (f"the {quote.get('arm')} pool holds "
                 f"{int(quote.get('pool') or 0):,} of the "
                 f"{int(quote.get('amount') or 0):,} needed")
    elif kind == "treasury":
        short = (f"{int(quote.get('price') or 0):,}g — the treasury holds "
                 f"{int(quote.get('have') or 0):,}g{quote.get('owed') or ''}")
    return short, ""


def _recruit_quote_core(world, region_name: str, arm: Optional[str],
                        nation: Optional[str], with_remedy: bool = True) -> Dict:
    nation = nation or world.player_nation
    quote = {"ok": False, "kind": "", "reason": "", "arm_requested": arm,
             "recipient": None, "arm": None, "distance": None,
             "price": 0, "amount": 0, "field_capped": False, "pool": None}
    # The executor's routing layer refuses an order of state before the
    # executor runs when the Emperor has no administrative action left.
    if int(getattr(world, "admin_actions_remaining", 0) or 0) < 1:
        quote.update(kind="no_admin_ap", reason=(
            f"No administrative actions remaining this turn. (Military "
            f"commands: {int(world.actions_remaining)} remaining)"))
        return quote
    # CN-3: the ground's own gates speak before the man is chosen — no
    # marshal can remedy them (`recruit_ground_refusal`, which the executor's
    # two no-marshal branches call too).
    region = world.get_region(region_name)
    kind, sentence = recruit_ground_refusal(world, region_name, nation)
    if kind:
        quote.update(kind=kind, reason=sentence)
        if kind == "unrest":
            quote["unrest_label"] = (f"{region.get_stability_label()} — "
                                     f"stability {int(region.stability)}/100")
        return quote
    ready, blocked = world.ready_marshals_near(region_name, for_levy=True)
    if arm is not None:
        of_arm = [(m, d) for m, d in ready if recruit_arm_of(m) == arm]
        if not of_arm:
            quote.update(kind="no_arm_in_range", reason=_msg_no_arm_in_range(
                world, nation, arm, region_name, ready),
                remedy=recruit_arm_remedy(world, nation, arm, region_name))
            return quote
        ready = of_arm
    if not ready:
        # PB-2: the remedy is derived from the board (`recruit_remedy`,
        # which quotes each corps's own ground with `with_remedy=False` so
        # it cannot recurse into itself).
        quote.update(kind="no_recipient",
                     reason=_msg_no_recipient(
                         region_name, blocked,
                         remedy=recruit_remedy(world, nation) if with_remedy else ""))
        return quote
    marshal, distance = ready[0]
    levy_arm = recruit_arm_of(marshal)
    amount, cost_base = _levy_arm_constants(levy_arm)
    if (not region_has_friendly_supply(region)
            and 0 < AI_CORPS_REGEN_CAP < amount):
        amount = int(AI_CORPS_REGEN_CAP)
        quote["field_capped"] = True
    quote.update(recipient=marshal.name, arm=levy_arm, distance=int(distance),
                 amount=int(amount))
    available = int(world.manpower_pools.get(marshal.nation, {}).get(
        levy_arm, 0))
    quote["pool"] = available
    if available < amount:
        quote.update(kind="pool_short", reason=_msg_pool_short(
            world, marshal.nation, levy_arm, available, amount, who=marshal.name))
        return quote
    price, price_terms = _levy_pricer()._recruit_cost_terms(
        region, world, base_cost=cost_base, nation=marshal.nation,
        marshal=marshal, arm=levy_arm)
    price = int(price)
    quote["price"] = price
    # SR-5r RF-2 (T8): the terms that made the price ride the quote, so a
    # chip can name a law beside the figure it moved.
    quote["price_terms"] = list(price_terms)
    # S14E-X196 / S14E-D19: the player's levy is gated against the ONE chest
    # (`purse_of`: the treasury less the recurring settlement payments still
    # owed); an AI court's is its raw treasury, so its figure never moves.
    from backend.game_logic.instruments import owed_suffix, purse_of
    coffers, have = purse_of(world, marshal.nation)
    if have < price:
        owed = owed_suffix(coffers, have)
        quote.update(kind="treasury",
                     reason=_msg_treasury(price, have, who=marshal.name,
                                          arm=levy_arm, owed=owed),
                     have=have, owed=owed)
        return quote
    quote.update(ok=True, kind="ok")
    return quote


def _decree_preamble(world, acting_nation: str) -> str:
    """Who is issuing this reward, and in what register.

    CA8-21 (creative audit, Aug 4 2026): the reward decrees were one
    f-string with no actor branch, while `acting_nation` sat in scope four
    lines above and was ignored — so Bavaria, an electorate, issued an
    *Imperial* decree, and the Austrian court addressed Napoleon as "Sire".
    Latent until now only because the client does not render the enemy
    phase's `message` field (CA8-6); it goes live the moment that is fixed,
    which is why the two land together.

    France's own council keeps its exact wording, byte-for-byte.
    """
    player = getattr(world, "player_nation", "France")
    if acting_nation == player:
        return "By Imperial decree"
    from backend.display_names import humanize_entity_name
    return f"By decree of the court of {humanize_entity_name(acting_nation)}"



def example_region(world) -> str:
    """First contact (Sept 23, 2026): the province an EXAMPLE order names.
    Two refusals said "Example: 'build supply depot at Lyon'" — Lyon is not
    on the 1805 map, so the game's own remedy could not be typed. The
    player's capital is on every board and is always their own soil."""
    try:
        capital = world.get_nation_capital(world.player_nation)
    except Exception as exc:
        report(exc, "economy_executor.example_region: world.get_nation_capital")
        capital = None
    return str(capital or "Paris")


class EconomyExecutor:
    """Handles economy, recruitment, garrison, building, and repair commands."""

    # Garrison constants (Phase 6.2)
    GARRISON_DETACHMENT_SIZE = 3000
    GARRISON_MIN_MARSHAL_STRENGTH = 8000
    GARRISON_MAX_PER_NATION = 3  # Cap includes capital garrisons

    # Watchtower cost constants (Phase 6 Fog - Session 35)
    WATCHTOWER_GOLD_COST = 250
    WATCHTOWER_BUILD_TIME = 2

    # WO slice 8: promoted from function-locals so the region panel's
    # build chips can quote the SAME numbers the executors apply
    # (`_execute_recruit` / `_execute_repair` read these — no copies).
    RECRUIT_MORALE_BASE = 40      # Green conscripts base morale
    RECRUIT_MORALE_TRAINED = 70   # with a training_ground in the province
    REPAIR_COST = 150
    # WO slice 8 in-game pass: how much war damage one repair clears.
    # Promoted so the war-damage repair chip can quote what this executor
    # actually applies (the chip is new — before it, war damage had no
    # button at all and the only route was knowing to type `repair <region>`).
    WAR_DAMAGE_REPAIR_FRACTION = 0.15

    def __init__(self, parent_executor):
        self._executor = parent_executor

    def _execute_economy(self, command: Dict, game_state: Dict) -> Dict:
        """Display economy summary: treasury, income, upkeep, net.

        Free action (0 AP). Shows same data as end-of-turn financial report.
        Aliases: economy, treasury, finances.
        """
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state"}

        nation = world.player_nation
        income_data = world.calculate_turn_income(nation)
        upkeep_data = world.calculate_turn_upkeep(nation)
        admin_bonus = world.admin_actions_remaining * 25  # Potential bonus if saved

        # ES-2 (S6): occupation cost is a separate Net component (income is gross)
        occupation = int(income_data.get("occupation", 0))
        # EC-W1: income suspended by hostile armies — separate Net component
        contributions = int(income_data.get("contributions", 0))
        # EB-5a: requisitions from disrupted enemy provinces (positive)
        requisitions = int(income_data.get("requisitions", 0))
        # EB-2: the overseas/colonial pool (positive)
        overseas = int(income_data.get("overseas", 0))
        # EB-1: the Charges of Empire (absorbs EC-W2's War Effort)
        state_charges = int(income_data.get("state_charges", 0))
        # ES-7 (S7): estate redirect is a separate Net component too
        dotation_skim = int(income_data.get("dotation_skim", 0))
        # ES-7 second pass (§0.6.8): the rente bill
        rente_cost = int(income_data.get("rente_cost", 0))
        # SR-5r RF-1: the upkeep of the laws in force ("Laws")
        laws = int(income_data.get("laws", 0))
        # EC-W5b: infrastructure maintenance was MISSING from this report's
        # net (the applied net in process_income_phase subtracts it), so the
        # projection lied whenever structures existed.
        infrastructure = int(income_data.get("infrastructure", 0))
        # ════════════════════════════════════════════════════════════════
        # CA8-10 (creative audit, Aug 4 2026): the two screens that report
        # France's income disagreed by 124% — on turn 1 the treasury report
        # projected `+926g` while the end-turn line for the same turn read
        # `Net: +2073g`, with a different upkeep, a different surcharge, a
        # Grande Armée line the report did not carry and an `Other: +1320g`
        # it had never heard of. A new player literally cannot answer "how
        # much money do I make."
        #
        # Cause: this net was hand-assembled from a subset of the streams.
        # It omitted `admiralty` — which sits in the SAME `income_data`
        # dict it was already reading and IS subtracted by the applied net —
        # and omitted blockade, trade income, treaty gold and vassal
        # tribute entirely. EC-W5b had fixed exactly this defect for
        # infrastructure three lines above, one stream at a time.
        #
        # The fix is to stop hand-assembling. `ledger._build_economy` is the
        # surface whose Net is pinned to equal the signed sum of its
        # declared components (`NET_GOLD_COMPONENTS`, the reconciliation
        # guard), so this report now reads its figures from there. Adding a
        # future gold stream can no longer desynchronise the two screens,
        # because there is only one place left that knows the answer.
        # ════════════════════════════════════════════════════════════════
        from backend.game_logic.ledger import _build_economy
        econ = _build_economy(world, nation)
        net = int(econ["net"])
        trade_income = int(econ.get("trade_income", 0))
        blockade = int(econ.get("blockade", 0))
        recognition = int(econ.get("recognition", 0))   # DY-7
        admiralty = int(econ.get("admiralty", 0))
        vassal_tribute = int(econ.get("vassal_tribute", 0))
        treaty_gold = int(econ.get("treaty_gold", 0))
        treasury = world.nation_gold.get(nation, 0)

        # Build detailed report
        lines = []
        lines.append("═══════════════════════════════════")
        lines.append(f"  {nation.upper()} TREASURY REPORT")
        lines.append("═══════════════════════════════════")

        # Income breakdown
        region_details = income_data["breakdown"]["region_details"]
        lines.append(f"  Income:  {income_data['income']}g  ({len(region_details)} regions)")
        for rd in region_details:
            effective = rd["effective_income"]
            base = rd["base_income"]
            modifiers = []
            if rd.get("stability_label") and rd["stability_label"] != "Stable":
                modifiers.append(rd["stability_label"].lower())
            if rd.get("war_damage", 0) > 0:
                modifiers.append(f"{rd['war_damage']}% damaged")
            mod_str = f" ({', '.join(modifiers)})" if modifiers else ""
            if effective != base:
                lines.append(f"    {rd['region']}: {effective}g / {base}g base{mod_str}")
            else:
                lines.append(f"    {rd['region']}: {effective}g")

        # ES-2 (S6): occupation cost on non-homeland provinces
        if occupation > 0:
            occupied = [rd for rd in region_details if rd.get("occupation_cost", 0) > 0]
            lines.append(f"\n  Occupation: -{occupation}g  ({len(occupied)} non-homeland regions)")
            if income_data.get("occupation_halved"):
                lines.append("    (HALVED - bankruptcy mercy)")
            for rd in occupied:
                lines.append(
                    f"    {rd['region']}: -{rd['occupation_cost']}g "
                    f"({rd['stability_label'].lower()})"
                )

        # EC-W1: hostile armies standing on our provinces — revenues eaten
        # in place, named by province
        if contributions > 0:
            disrupted_rows = [rd for rd in region_details if rd.get("disrupted")]
            lines.append(f"\n  Contributions: -{contributions}g  "
                         f"({len(disrupted_rows)} provinces under enemy occupation)")
            for rd in disrupted_rows:
                lines.append(
                    f"    {rd['region']}: -{rd['contributions_cost']}g "
                    f"(enemy army on our soil)"
                )

        # EB-5a: what our own armies requisition from provinces they disrupt
        if requisitions > 0:
            lines.append(f"\n  Requisitions: +{requisitions}g  "
                         f"(our armies live off the enemy's provinces)")

        # CA8-10: trade, and the blockade eating it. Both were absent, and
        # trade is one of the largest single streams a naval power moves.
        if trade_income:
            lines.append(f"\n  Trade: +{trade_income}g  (treaty trade income)")
        if blockade:
            lines.append(f"  Blockade: -{blockade}g  "
                         f"(enemy fleets close our ports)")
        if recognition:
            # DY-7: the crown's price in trade, beside the blockade's.
            lines.append(f"  Recognition: -{recognition}g  "
                         f"(the courts that withhold our crown trade at half)")
        # EB-2: the overseas/colonial pool, sea-power-modulated
        if overseas > 0:
            lines.append(f"\n  Overseas trade: +{overseas}g  "
                         f"(the colonies and the sea lanes)")
        if vassal_tribute:
            lines.append(f"\n  Vassal tribute: +{vassal_tribute}g")
        if treaty_gold:
            sign = "+" if treaty_gold >= 0 else ""
            lines.append(f"\n  Treaty gold: {sign}{treaty_gold}g/turn")
        # EA-1 (the economy audit, October 5, 2026): the recurring transfers
        # between courts, signed — the sponsor chip's 200 a turn left the
        # chest and no line here said so.
        subsidies = int(econ.get("subsidies", 0))
        streams = econ.get("subsidy_streams") or []
        if subsidies or streams:
            sign = "+" if subsidies > 0 else ""
            lines.append(f"\n  Subsidies: {sign}{subsidies}g/turn")
            from backend.display_names import display_nation
            for st in streams:
                incoming = st.get("direction") == "incoming"
                who = display_nation(str(st.get("counterparty", "")))
                amount = int(st.get("amount", 0))
                owed = int(st.get("owed", amount))
                tail = (f" ({owed}g owed — the chest pays {amount}g)"
                        if owed > amount else "")
                if st.get("kind") == "bond":
                    # PC-R7 (ii) part 3: the stream is the league's bond
                    tail += " — the bond: no separate peace"
                lines.append(f"    {'from' if incoming else 'to'} {who}: "
                             f"{'+' if incoming else '-'}{amount}g{tail}")

        # EB-1: the Charges of Empire — condition-priced draw on the chest
        # (absorbs EC-W2's War Effort; the WE term rides inside the rate).
        #
        # CA8-10's rule carries over: a zero is not a reason to withhold the
        # mechanic; it is the cheapest moment to teach it. The named terms
        # explain the rate the charge applies (shown = applied).
        charges_rate = world.get_state_charges_rate(nation)
        rate_terms = charges_rate.get("terms", [])
        term_str = "; ".join(f"{t['label']} +{t['amount']}" for t in rate_terms)
        if state_charges > 0:
            lines.append(f"\n  Charges of Empire: -{state_charges}g  "
                         f"(rate {charges_rate['rate']}: {term_str})")
        elif rate_terms:
            lines.append(f"\n  Charges of Empire: -0g  (the chest sits at its "
                         f"working floor; above it the rate is "
                         f"{charges_rate['rate']}: {term_str})")

        # CA8-10: the fleet's own bill, which sits in the same income dict
        # this report was already reading and was simply never subtracted.
        if admiralty:
            lines.append(f"\n  Admiralty: -{admiralty}g  (fleet upkeep)")

        # ES-7 (S7): estate endowments — full income redirected to marshals
        if dotation_skim > 0:
            estates = [rd for rd in region_details if rd.get("estate_of")]
            lines.append(f"\n  Dotations: -{dotation_skim}g  ({len(estates)} endowed estates)")
            for rd in estates:
                lines.append(
                    f"    {rd['region']}: -{rd['dotation_cost']}g "
                    f"(estate of {marshal_title(world, rd['estate_of'])})"
                )

        # ES-7 second pass (§0.6.8): rentes — treasury pensions at premium
        if rente_cost > 0:
            from backend.game_logic.dotation import (
                get_rente_cost, peace_dividend_note,
            )
            pensioned = [
                m for m in world.marshals.values()
                if m.nation == nation and int(getattr(m, "pension", 0)) > 0
                and not getattr(m, "captured_by", "")
            ]
            # GE-3: each line prices with the Congress's peace dividend —
            # the SAME per-man figure the income phase sums into the total.
            lines.append(f"\n  Rentes: -{rente_cost}g  "
                         f"({len(pensioned)} pensioned marshals)"
                         f"{peace_dividend_note(world, nation)}")
            for m in pensioned:
                lines.append(
                    f"    {marshal_title(world, m.name, start=True)}: {int(m.pension)}g/turn face "
                    f"-> -{get_rente_cost(int(m.pension), world, nation)}g with fees"
                )

        # SR-5r RF-1 (REFORMS_SPEC §2.2): the laws in force, each by name.
        if laws > 0:
            from backend.game_logic.reforms import display_name, laws_in_force
            in_force = laws_in_force(world, nation)
            lines.append(f"\n  Laws: -{laws}g  ({len(in_force)} in force)")
            for row in in_force:
                lines.append(f"    {display_name(row)}: "
                             f"-{int(row.get('upkeep', 0) or 0)}g/turn")

        # EC-W5b: infrastructure maintenance line (was missing entirely —
        # the cost applied every turn but the report never named it)
        if infrastructure > 0:
            lines.append(f"\n  Infrastructure: -{infrastructure}g  "
                         f"(structure maintenance)")

        # Upkeep breakdown
        upkeep_breakdown = upkeep_data["breakdown"]
        lines.append(f"\n  Upkeep: -{upkeep_data['total']}g  ({len(upkeep_breakdown)} marshals)")
        if upkeep_data.get("halved"):
            lines.append("    (HALVED - bankruptcy mercy)")
        for ub in upkeep_breakdown:
            lines.append(f"    {ub['marshal']} ({ub['strength']:,} troops): -{ub['upkeep']}g")
        # ES-3 (S5): over-limit surcharge line — the army exceeds the
        # nation's force limit, so the excess pays super-linear upkeep
        # EAD-1 (the economy gate): the surcharge carries the Grande Armée
        # premium and campaign pay too — each named on its own line, so the
        # over-limit line is the over-limit band alone.
        grande_val = int(upkeep_data.get("grande_armee", 0) or 0)
        campaign_val = int(upkeep_data.get("campaign_pay", 0) or 0)
        over_val = int(upkeep_data.get("surcharge", 0) or 0) - grande_val - campaign_val
        if over_val > 0:
            lines.append(
                f"    Over force limit "
                f"({upkeep_data['total_strength']:,} / {upkeep_data['force_limit']:,}): "
                f"-{over_val}g surcharge"
            )
        if grande_val > 0:
            lines.append(f"    Grande Armée premium: -{grande_val}g")
        if campaign_val > 0:
            from backend.display_names import humanize_entity_name
            fed = ", ".join(
                f"{humanize_entity_name(str(g.get('marshal', '')))} at {g.get('region')}"
                for g in (upkeep_data.get("campaign_ground") or []))
            lines.append(f"    Campaign pay (fed by contract on allied or neutral "
                         f"soil: {fed}): -{campaign_val}g")

        # Admin bonus
        if admin_bonus > 0:
            lines.append(f"\n  Admin bonus: +{admin_bonus}g  ({plural(world.admin_actions_remaining, 'unused admin action')} x 25)")
        else:
            lines.append("\n  Admin bonus: 0g  (all admin actions used)")

        # Spending this turn
        spent = world.gold_spent_this_turn.get(nation, 0)
        if spent > 0:
            lines.append(f"\n  Spent this turn: -{spent}g")

        # Net and treasury
        net_sign = "+" if net >= 0 else ""
        lines.append(f"\n  Projected net: {net_sign}{net}g")
        lines.append(f"  Treasury: {treasury:,}g")

        # Bankruptcy warning
        bankruptcy = world.nation_bankruptcy_turns.get(nation, 0)
        if bankruptcy > 0:
            lines.append(f"\n  WARNING: Bankrupt for {bankruptcy} turn{'s' if bankruptcy > 1 else ''}!")
            if bankruptcy >= 3:
                lines.append("  Desertion active: -5% strength per marshal per turn!")

        # Manpower pools (Phase 6)
        pool = world.manpower_pools.get(nation, {})
        inf_pool = pool.get("infantry", 0)
        cav_pool = pool.get("cavalry", 0)
        art_pool = pool.get("artillery", 0)
        cav_regen = world.get_cavalry_regen_rate(nation)
        art_regen = world.get_artillery_regen_rate(nation)

        lines.append("\n  ═══════ MANPOWER ═══════")
        # SR-5r RF-2: the APPLIED rate (war exhaustion and the laws in it),
        # and the law that moves it, named.
        inf_regen = int(world.get_manpower_regen_rates(nation).get(
            "infantry", INFANTRY_BASE_REGEN))
        from backend.game_logic.reforms import manpower_regen_terms
        inf_laws = "".join(f" — +{pct}% by {name}" for name, pct
                           in manpower_regen_terms(world, nation, "infantry"))
        lines.append(f"  Infantry Pool:  {inf_pool:,} (+{inf_regen:,}/turn{inf_laws})")
        lines.append(f"  Cavalry Pool:   {cav_pool:,} (+{cav_regen:,}/turn)")
        lines.append(f"  Artillery Pool: {art_pool:,} (+{art_regen:,}/turn)")
        if cav_pool < CAVALRY_RECRUIT_AMOUNT:
            lines.append(f"  Berthier warns: 'Cavalry reserves dangerously low, Sire.' (need {CAVALRY_RECRUIT_AMOUNT:,} to recruit)")
        if art_pool < ARTILLERY_RECRUIT_AMOUNT:
            lines.append(f"  Berthier warns: 'Artillery reserves dangerously low, Sire.' (need {ARTILLERY_RECRUIT_AMOUNT:,} to recruit)")

        lines.append("═══════════════════════════════════")

        message = "\n".join(lines)

        return {
            "success": True,
            "message": message,
            "events": [{
                "type": "economy_report",
                "income": int(income_data["income"]),
                "occupation": int(occupation),
                "contributions": int(contributions),
                "requisitions": int(requisitions),
                "overseas": int(overseas),
                "state_charges": int(state_charges),
                "dotation_skim": int(dotation_skim),
                "rente_cost": int(rente_cost),
                "laws": int(laws),
                "infrastructure": int(infrastructure),
                "upkeep": int(upkeep_data["total"]),
                "admin_bonus": int(admin_bonus),
                "net": int(net),
                "treasury": int(treasury),
                "bankruptcy_turns": int(bankruptcy),
            }],
            "new_state": game_state
        }

    # W6-11 (E-CA-3) blessed defaults: recruiting mid-war costs 3x (band
    # 2-4x), and recruiting above the ES-3 force limit costs a further
    # (1 + overage ratio) — rebuilding a mauled army mid-war becomes a
    # treasury event instead of a rounding error; peacetime rebuilding
    # stays cheap. Europe-scoped (N1: the legacy fixture world BOOTS at
    # war with Britain/Prussia — its economy pins must not move).
    WAR_RECRUIT_COST_MULT = 3

    def _calculate_recruit_cost(self, region, world, base_cost: int = 200,
                                nation: str = None, marshal=None,
                                foreign_soil: bool = False,
                                arm: Optional[str] = None,
                                draft: bool = True) -> int:
        """The levy's price — `_recruit_cost_terms` without the terms."""
        return self._recruit_cost_terms(
            region, world, base_cost=base_cost, nation=nation,
            marshal=marshal, foreign_soil=foreign_soil, arm=arm,
            draft=draft)[0]

    def _recruit_cost_terms(self, region, world, base_cost: int = 200,
                            nation: str = None, marshal=None,
                            foreign_soil: bool = False,
                            arm: Optional[str] = None,
                            draft: bool = True):
        """`(cost, terms)` — the recruitment gold cost and the named terms
        that made it, in the order they compose. ONE source for the price and
        for the recruit result's note (CN-3 rider 5: the note named the
        capital discount and the Intendance and never the ×3 war or the
        ordinance terms — together 4.36× of a 741-gold charge at boot).
        The Intendance is named by the result itself, which names the man.

        Calculate recruitment gold cost based on region properties.

        Priority: Capital discount wins over settling premium.
        Parameterized base_cost: 200 for infantry, 300 for cavalry.

        W6-11: pass `nation` to price the recruit for that nation's
        situation — x3 at war, x(1 + overage) above the force limit
        (Europe-scoped; both multipliers compose on the regional price).
        The AI pays the same price through this same helper (GR5).

        MC-2b: pass `marshal` (the recruiting marshal) to apply The
        Intendance — administration >= 8 prices the levy 15% under, <= 3
        prices it 15% over (marshal.get_recruit_cost_modifier, single
        source). Composes LAST, on the full nation-priced cost; scoped
        inside the same Europe block for the same N1 reason.
        """
        # IQ1-3A2: a host's magazines feed your battalion; its TREASURY does
        # not subsidise your recruiting. This function never read
        # `region.controller`, so the capital discount became newly REACHABLE
        # on an ALLY's capital the moment IQ1-3A opened the levy's gate —
        # measured at Munich, a full batch for 4,959 gold = 165 g per 1,000
        # men against the same arm's dearest at 1,074. `foreign_soil` defaults
        # False, so all nine existing call sites are byte-identical by
        # construction; only the levy's ally-soil arm passes True.
        _capital_discount = (region.region_type == "capital"
                             and not (foreign_soil)
                             and capital_is_the_nations_own(region, world, nation))
        terms: List[str] = []
        # Capital discount: 25% off (checked first — always wins)
        if _capital_discount:
            cost = int(base_cost * 0.75)
            terms.append("capital discount")
        # Settling stability premium: 50% more (stability 51-75)
        elif 51 <= region.stability <= 75:
            cost = int(base_cost * 1.50)
            terms.append("unstable region premium")
        else:
            cost = int(base_cost)

        if (nation
                and getattr(world, "sovereign_map", "legacy") == "europe"):
            if world.get_nations_at_war_with(nation):
                cost = int(cost * self.WAR_RECRUIT_COST_MULT)
                terms.append(f"×{self.WAR_RECRUIT_COST_MULT} at war")
            force_limit = world.get_force_limit(nation)
            if force_limit:
                total_strength = int(
                    world.calculate_turn_upkeep(nation)["total_strength"])
                if total_strength > force_limit:
                    overage = (total_strength - force_limit) / force_limit
                    cost = int(cost * (1.0 + overage))
                    terms.append(f"×{1.0 + overage:.2f} over the ordinance")
            # SR-5r RF-2 (REFORMS_SPEC §4 `recruit_price`): a law prices the
            # DRAFT of its arm — never the substitute market, which calls this
            # same pricer with `draft=False` (the RV-17 rule, DOCTRINES_SPEC
            # §0.2: "the recruit clauses price the draft, not substitutes").
            # Named on the terms list (T8), before the Intendance (applied
            # last, MC-2b).
            if draft:
                # SR-7d DC-1 (DOCTRINES_SPEC §3, RV-17): the court's recruit
                # clause — the Hereditary Lands ×0.85, Irreplaceable ×1.25 —
                # ONE named term on the DRAFT, before the laws and the
                # Intendance; the substitute market never reads it.
                from backend.game_logic.doctrines import recruit_price_term
                _dterm = recruit_price_term(world, nation)
                if _dterm:
                    cost = int(round(cost * _dterm[1]))
                    terms.append(f"×{_dterm[1]:g} {_dterm[0]}")
                # DY-5 (DYNAMISM_SPEC.md §5, the liberation levée): a court
                # at war on its contested home soil, its people awakened,
                # prices the DRAFT ×0.75 (×0.5 with the National Guard) —
                # ONE named term after the doctrine's, before the laws; the
                # AI's P1 rung reads this same pricer (GR5), the substitute
                # market never does.
                from backend.game_logic.awakening import levee_terms as _levee_terms
                _lterm = _levee_terms(world, nation)
                if _lterm[1] != 1.0:
                    cost = int(round(cost * _lterm[1]))
                    terms.append(f"×{_lterm[1]:g} {_lterm[2]}")
                from backend.game_logic.reforms import recruit_price_terms
                for law_name, mult in recruit_price_terms(
                        world, nation, arm or _levy_arm_of(marshal, base_cost)):
                    cost = int(round(cost * mult))
                    terms.append(f"×{mult:g} by {law_name}")
            if marshal is not None:
                # round(), not int(): 200 * 1.15 is 229.999... in floats, and
                # truncation would break shown-=-applied by a gold.
                cost = int(round(cost * marshal.get_recruit_cost_modifier()))
        return int(cost), terms

    @staticmethod
    def _no_recruit_recipient(world, location: str, arm: Optional[str],
                              *, say_where: bool) -> str:
        """The refusal when the selector found nobody: CN-2's arm-keyed
        refusal when an arm was asked for (it names who IS in range and the
        remedy derived from the board), else the old sentence,
        byte-for-byte."""
        if arm is not None:
            ready, _blocked = world.ready_marshals_near(location, for_levy=True)
            return _msg_no_arm_in_range(world, world.player_nation, arm,
                                        location, ready)
        return _msg_no_recipient(location if say_where else None,
                                 list(getattr(world, "_last_nearest_marshal_block",
                                              None) or []),
                                 remedy=recruit_remedy(world, world.player_nation))

    def _reread_named_province(self, command: Dict, world, typed: str,
                               raw_text: str, rerun) -> Dict:
        """CRT-2 / CQ-29: the answer for a named province that did not
        resolve exactly. The region matcher's refusal is returned as it
        stands (free); a province it reads is handed back to the verb by
        `rerun(command_with_the_read_name)`, and the reading is disclosed on
        WHATEVER that answer is (FA-54's grounding note, the march road's
        own words) — so no exit of the verb can act on a province the player
        did not type without saying which one it read."""
        from backend.commands.movement_executor import (
            destination_grounding_note)
        region, error = self._executor._fuzzy_match_region(typed, world)
        if error or region is None:
            refused = dict(error or {})
            refused["success"] = False
            refused.setdefault("message", f"Unknown region: {typed}")
            return refused
        resolved = dict(command)
        resolved["target"] = region.name
        result = rerun(resolved)
        note = destination_grounding_note(raw_text, region.name)
        if note and isinstance(result, dict) and result.get("message"):
            result = dict(result)
            result["message"] = str(result["message"]) + note
        return result

    def _execute_recruit(self, command: Dict, game_state: Dict,
                         raw_text: str = "") -> Dict:
        """Recruit new troops with manpower pools, morale dilution, stability gates, and cost modifiers.

        Phase 6: Manpower Pools — recruit type auto-determined from marshal.cavalry.
        - Infantry marshals: 10,000 troops from infantry pool at 200g base
        - Cavalry marshals: 5,000 troops from cavalry pool at 300g base
        - Green conscripts have 40% base morale (dilutes veteran armies)
        - Stability gates: blocked in Hostile/Unrest regions (stability <= 50)
        - Capital discount: 25% off at capital
        - Settling premium: 50% more at stability 51-75
        - Admin AP cost handled by executor routing layer (not here)
        """
        # Base recruit morale — upgraded by Training Ground (Phase 6.2.E)
        # WO slice 8: the digits live on the class so the build chips
        # quote what this function applies.
        RECRUIT_MORALE = self.RECRUIT_MORALE_BASE

        marshal_specified = command.get("marshal")
        location_specified = command.get("target")
        requested_type = command.get("requested_type")  # Optional: for soft correction

        world: WorldState = game_state.get("world")

        if not world:
            return {
                "success": False,
                "message": "Error: No world state available"
            }

        # CN-2: where the game chooses the man (no marshal named), the arm the
        # player asked for is the SELECTION KEY — never an override on a man
        # the player named (see "the arm chooses the man", CN-2, above).
        choose_arm = (requested_type
                      if (not marshal_specified and requested_type in RECRUIT_ARMS)
                      else None)

        # CRT-2 / CQ-29: a named province that does not resolve is read by
        # the region matcher, never replaced by the capital (see
        # "a named province is never replaced", above). A named MARSHAL keeps PF-7's
        # road: he levies where he stands.
        if (not marshal_specified and location_specified and world.get_region(location_specified) is None):
            return self._reread_named_province(
                command, world, location_specified, raw_text,
                lambda cmd: self._execute_recruit(
                    cmd, game_state, raw_text=raw_text))

        # T0-C (CMDFEEL-10, GR-29): "recruit for Marmont" — a recipient the
        # roster cannot bind was dropped in silence and the reply blamed range
        # ("No marshal is available to receive reinforcements … Ney (out of
        # range …)"), six times in one campaign. The name typed is answered:
        # a man on the bench by the commission he needs (CX-R1's voice), an
        # unknown name by the roster's own question. Nothing spent.
        if not marshal_specified and world.player_nation and raw_text:
            _named = unbound_levy_recipient(world, raw_text)
            if _named is not None:
                from backend.ai import parse_trace as _ptrace
                _ptrace.decide("executor", "levy_recipient_unbound", _named)
                if _named["on_the_bench"]:
                    return {
                        "success": False,
                        "message": (
                            f"{_named['name']} is not in your order of battle, Sire — "
                            f"he waits on the bench. Commission him first "
                            f"('commission {_named['name']}'), and the levy can go to "
                            f"him. Nothing spent."),
                        "remedy_command": f"commission {_named['name']}",
                        "variable_action_cost": 0,
                    }
                return {
                    "success": False,
                    "message": (f"There is no '{_named['name']}' in the order of battle, "
                                f"Sire. Whom did you intend?"),
                    "kind": "marshal_not_found",
                    "variable_action_cost": 0,
                }

        # Determine which marshal gets the troops and where recruitment happens
        if marshal_specified:
            # Use fuzzy matching for marshal lookup
            marshal, error = self._executor._fuzzy_match_marshal(marshal_specified, world)
            if error:
                return error
            # SF5-RV1 (the Step 5 quick check): a serving contingent's men are
            # its satellite's — the lord does not fill its ranks. Refused free.
            from backend.game_logic.contingent import lord_fill_refusal
            _client_refusal = lord_fill_refusal(world, marshal)
            if _client_refusal:
                return {"success": False, "message": _client_refusal}

            # SF7-X11 (Score Finish Step 7 slice 5b): PF-7's road stands — a
            # named marshal levies where he stands — but a DIFFERENT province
            # named beside him is never silently replaced: "Davout, recruit
            # infantry in Rhineland" with Davout at Lorraine raised 3,000 at
            # Lorraine for 741 gold. Refused free, naming both roads.
            # Player orders only (the AI names the marshal's own province).
            if (A_NAMED_LEVY_GROUND_IS_HONOURED and location_specified
                    and marshal.nation == world.player_nation):
                _named_region, _err = self._executor._fuzzy_match_region(
                    location_specified, world)
                _named = getattr(_named_region, "name", None) if _named_region else None
                if _named and _named != marshal.location:
                    return {
                        "success": False,
                        "message": (
                            f"{marshal.name} stands at {marshal.location}, Sire — "
                            f"a corps raises its levy where it stands, not at "
                            f"{_named}."),
                        "suggestion": (
                            f"Order '{marshal.name}, recruit' to raise them at "
                            f"{marshal.location}, or 'recruit in {_named}' to "
                            f"raise them there."),
                        "variable_action_cost": 0,
                    }

            # DDB-R5: an arm he does not command is refused before anything
            # is spent (the square unbroken, the gold and the admin action
            # kept), naming both roads.
            if (requested_type in RECRUIT_ARMS
                    and marshal.nation == world.player_nation
                    and requested_type != recruit_arm_of(marshal)):
                from backend.ai import parse_trace as _ptrace
                _ptrace.note("executor", "recruit_arm_refused", requested_type,
                             recruit_arm_of(marshal), marshal=marshal.name)
                return {
                    "success": False,
                    "message": named_arm_refusal(world, marshal, requested_type),
                    "variable_action_cost": 0,
                }

            recipient = marshal.name
            recruitment_location = marshal.location

        elif location_specified:
            # CN-3: the ground refuses before a man is chosen — no marshal
            # can remedy it (see `recruit_ground_refusal`).
            _kind, _refusal = recruit_ground_refusal(
                world, location_specified, world.player_nation)
            if _kind:
                return {"success": False, "message": _refusal}
            result = world.find_nearest_marshal_to_region(
                location_specified, arm=choose_arm, for_levy=True)

            if not result:
                return {
                    "success": False,
                    "message": self._no_recruit_recipient(
                        world, location_specified, choose_arm,
                        say_where=True),
                }

            marshal, distance = result
            recipient = marshal.name
            recruitment_location = location_specified

        else:
            from backend.models.region import NATION_CAPITALS
            capital = world.player_capital or NATION_CAPITALS.get(world.player_nation, "Paris")
            _kind, _refusal = recruit_ground_refusal(
                world, capital, world.player_nation)
            if _kind:
                return {"success": False, "message": _refusal}
            result = world.find_nearest_marshal_to_region(capital,
                                                          arm=choose_arm,
                                                          for_levy=True)

            if not result:
                return {
                    "success": False,
                    "message": self._no_recruit_recipient(
                        world, capital, choose_arm, say_where=False),
                }

            marshal, distance = result
            recipient = marshal.name
            recruitment_location = capital

        # --- Determine recruit type from marshal ---
        recruit_marshal = world.get_marshal(recipient)
        # FUN-B5 PARK: a gun park has a ceiling — refused before anything is
        # spent or changed (the square unbroken, the gold and the action kept).
        from backend.models.world_state import gun_park_refusal
        _park_full = gun_park_refusal(recruit_marshal) if recruit_marshal else ""
        if _park_full:
            return {"success": False, "message": _park_full, "variable_action_cost": 0}
        # Auto-break square formation (Session 67)
        if recruit_marshal:
            self._executor._auto_break_square(recruit_marshal, "recruit")
        recruit_type = recruit_arm_of(recruit_marshal)   # CN: the one rule

        # Set batch size and cost based on type
        if recruit_type == "artillery":
            NEW_TROOPS = ARTILLERY_RECRUIT_AMOUNT     # 3,000
        elif recruit_type == "cavalry":
            NEW_TROOPS = CAVALRY_RECRUIT_AMOUNT       # 5,000
        else:
            NEW_TROOPS = INFANTRY_RECRUIT_AMOUNT      # 10,000

        # S5-5: the TRUE fixed corps size, captured before the CO-4 field cap
        # may lower NEW_TROOPS. The PF-7 "drafted in fixed corps of N" note must
        # cite the batch, not the capped delivery (else a field-capped levy
        # misreports the corps size as, e.g., 3,000 when infantry corps are
        # 10,000).
        full_corps_size = NEW_TROOPS

        # CO-4 (Combat Overhaul Phase 2): the SYMMETRIC field-regen cap. A corps
        # reinforcing in the field — away from a friendly supply depot or
        # capital — cannot raise a full batch; the levy is capped to
        # AI_CORPS_REGEN_CAP men. This is ONE rule keyed on the recruit
        # region's supply, identical for player and enemy (GR5 — "same executor,
        # the supply context is the differing input"): it makes a besieged
        # corps net-lose ground under sustained superior assault (metric M3) and
        # stops EITHER side out-regenerating an assault by rebuilding a forward
        # corps. Recruiting at a depot or capital is uncapped, so the strategic
        # loop is "reinforce at your bases, then march to the front" (build a
        # forward supply_depot to levy there). Artillery's 3,000 batch is
        # already at the floor. Manpower drawn and morale dilution follow the
        # capped figure; gold stays the batch price (a pure throughput cap, not
        # a price penalty — keeps the ledger simple). An explicit
        # command["reinforcement_cap"] may only lower it further, never raise.
        _recruit_region = world.get_region(recruitment_location)
        field_cap = (None if region_has_friendly_supply(_recruit_region)
                     else AI_CORPS_REGEN_CAP)
        _override = command.get("reinforcement_cap")
        if _override is not None and _override > 0:
            field_cap = _override if field_cap is None else min(field_cap, _override)
        field_regen_capped = False
        if field_cap is not None and 0 < field_cap < NEW_TROOPS:
            NEW_TROOPS = int(field_cap)
            field_regen_capped = True

        # Build base_message with correct type and amount
        type_label = recruit_type
        if marshal_specified:
            base_message = f"{recruit_marshal.name} recruits {NEW_TROOPS:,} {type_label} at {recruit_marshal.location}"
        elif location_specified:
            base_message = f"{recruit_marshal.name} recruits {NEW_TROOPS:,} {type_label} for {location_specified} ({plural(distance, 'region')} away)"
        else:
            base_message = f"{recruit_marshal.name} recruits {NEW_TROOPS:,} {type_label} (nearest to capital)"

        # CO-4: name the field-levy cap so a capped reinforcement is legible.
        if field_regen_capped:
            base_message += f" (field levy — no depot; capped at {NEW_TROOPS:,})"

        # PF-7: acknowledge a requested troop COUNT. Recruitment is drafted in
        # fixed per-arm corps (the batch size is deliberate — honoring an
        # arbitrary number is an escalated balance change, homed in
        # DESIGN_REFINEMENT), so a requested amount is NOTED rather than
        # silently dropped. AI recruits pass no raw_command, so this is
        # player-facing only.
        import re as _re
        _raw_recruit = (command.get("raw_command") or "").lower()
        # S14E-X141: "recruit TWO infantry" names a COUNT of levies, not an
        # amount of men -- the small figure before a unit noun is said not to
        # be read (below), never noted as "your 2" by PF-7.
        from backend.commands.naval_executor import recruit_count_in
        _counted = self._typed_count(command, raw_text, recruit_count_in)
        _amt = _re.search(r'(\d[\d,]*)\s*(k|thousand)?', _raw_recruit)
        if _amt:
            _req = int(_amt.group(1).replace(",", ""))
            if _amt.group(2):
                _req *= 1000
            if _req > 0 and _req != full_corps_size and _req != _counted:
                base_message += (f" (recruitment is drafted in fixed corps of "
                                 f"{full_corps_size:,}, Sire — your {_req:,} is noted)")
        base_message += self._unread_count_clause(
            command, raw_text, "levy per order", reader=recruit_count_in)

        # Soft correction: player asked for wrong type
        soft_correction = ""
        if requested_type and requested_type != recruit_type:
            soft_correction = f"Berthier notes: '{marshal_title(world, recruit_marshal.name, start=True)} commands {recruit_type}, Sire.' "
            from backend.ai import parse_trace as _ptrace
            _ptrace.note("executor", "recruit_arm_substituted", requested_type, recruit_type,
                         marshal=recruit_marshal.name)

        # --- Location validation (Phase 6.2.D) ---
        region = world.get_region(recruitment_location)
        if not region:
            return {"success": False, "message": f"Unknown region: {recruitment_location}"}

        # Must be controlled by acting nation (player or AI)
        acting_nation = world.player_nation
        if recruit_marshal:
            acting_nation = recruit_marshal.nation
        # IQ-2: the location gates live in `recruit_location_gate` so the levy
        # status cannot advertise a depot this refuses (messages unchanged).
        location_gate = recruit_location_gate(region, acting_nation)
        if location_gate == RECRUIT_GATE_NOT_CONTROLLED:
            return {
                "success": False,
                "message": _msg_not_controlled(
                    recruitment_location,
                    getattr(recruit_marshal, "name", None) if command.get("marshal") else None),
            }

        # Stability gate: block entire Unrest tier (stability <= 50).
        if location_gate == RECRUIT_GATE_UNREST:
            return {
                "success": False,
                "message": _msg_unrest(recruitment_location, region),
            }

        # --- Manpower pool check (BEFORE gold check) ---
        pool = world.manpower_pools.get(acting_nation, {})
        available = pool.get(recruit_type, 0)
        if available < NEW_TROOPS:
            return {
                "success": False,
                "message": _msg_pool_short(world, acting_nation, recruit_type,
                                           available, NEW_TROOPS,
                                           who=getattr(recruit_marshal, "name", "")),
            }

        # --- Gold cost calculation ---
        if recruit_type == "artillery":
            cost_base = ARTILLERY_RECRUIT_GOLD_COST_BASE
        elif recruit_type == "cavalry":
            cost_base = CAVALRY_RECRUIT_GOLD_COST_BASE
        else:
            cost_base = INFANTRY_RECRUIT_GOLD_COST_BASE
        gold_cost, price_terms = self._recruit_cost_terms(
            region, world, base_cost=cost_base, nation=acting_nation,
            marshal=recruit_marshal, arm=recruit_type)

        nation_treasury = world.nation_gold.get(acting_nation, 0)
        # S14E-X196 / S14E-D19: gated against the player's ONE chest
        # (`purse_of`) - the figure the quote and the chip name; an AI court
        # keeps its raw treasury. The CHARGE below still leaves the coffers.
        from backend.game_logic.instruments import owed_suffix, purse_of
        coffers, purse = purse_of(world, acting_nation)
        if purse < gold_cost:
            return {
                "success": False,
                "message": _msg_treasury(gold_cost, purse,
                                         who=getattr(recruit_marshal, "name", ""),
                                         arm=recruit_type,
                                         owed=owed_suffix(coffers, purse)),
            }

        # SR-5r RF-2 (REFORMS_SPEC §4 `recruit_morale`): a law's term sits on
        # the green conscripts' BASE — before the training ground's rung and
        # Moore's floor, which replace it (so it is void where they apply).
        # The draft only: the substitute market mirrors the unreformed rung.
        from backend.game_logic.reforms import note_law_used, recruit_morale_terms
        morale_laws = recruit_morale_terms(world, acting_nation, recruit_type)
        if morale_laws:
            RECRUIT_MORALE = max(0, min(100, RECRUIT_MORALE
                                        + sum(v for _n, v in morale_laws)))
        law_morale = RECRUIT_MORALE

        # Phase 6.2 Audit Fix #6: Training Ground morale bonus buffed from +15% to +30%
        if region.has_building("training_ground"):
            RECRUIT_MORALE = self.RECRUIT_MORALE_TRAINED

        # MC-1: Moore's "Shorncliffe System" — his recruits arrive drilled,
        # morale floor 60. max() keeps the Training Ground's 70 strictly
        # better. One name-check covers the AI recruit path too (GR5).
        shorncliffe_note = ""
        if (recruit_marshal and hasattr(recruit_marshal, 'ability')
                and recruit_marshal.ability.get("name") == "Shorncliffe System"
                and RECRUIT_MORALE < 60):
            RECRUIT_MORALE = 60
            shorncliffe_note = (
                f" The recruits arrive drilled — {recruit_marshal.name}'s "
                f"Shorncliffe System (morale {RECRUIT_MORALE}, not "
                f"{self.RECRUIT_MORALE_BASE})."
            )

        # T8: the law is named when its term is what the recruits carry.
        morale_law_note = ""
        if morale_laws and RECRUIT_MORALE == law_morale:
            _names = " and ".join(n for n, _v in morale_laws)
            morale_law_note = (
                f" {_names[0].upper() + _names[1:]}: {recruit_type} recruits "
                f"muster at {RECRUIT_MORALE}, not {self.RECRUIT_MORALE_BASE}.")

        # --- Draw from manpower pool ---
        world.manpower_pools[acting_nation][recruit_type] -= NEW_TROOPS
        note_law_used(world, acting_nation, "recruit", recruit_type, not (region.has_building("training_ground") or shorncliffe_note))
        pool_after = world.manpower_pools[acting_nation][recruit_type]

        # Trigger 6: Manpower pool depleted notification
        if pool_after == 0 and acting_nation == getattr(world, 'player_nation', 'France'):
            from backend.notifications import (
                create_notification, NotificationPriority, MANPOWER_DEPLETED,
            )
            world.notifications.add(create_notification(
                notification_type=MANPOWER_DEPLETED,
                priority=NotificationPriority.HIGH,
                title=f"{recruit_type.title()} pool exhausted",
                message=f"Our {recruit_type} manpower reserves are completely spent. Recruitment will be unavailable until reserves regenerate.",
                turn_created=int(world.current_turn),
                details={"pool_type": recruit_type, "nation": acting_nation},
            ))

        # --- Morale dilution ---
        marshal = world.get_marshal(recipient)
        old_strength = marshal.strength
        old_morale = marshal.morale

        # Weighted average: existing troops at current morale + new troops at RECRUIT_MORALE
        new_morale = int(
            (old_strength * old_morale + NEW_TROOPS * RECRUIT_MORALE)
            / (old_strength + NEW_TROOPS)
        )

        # Set morale BEFORE add_troops (add_troops only modifies strength)
        marshal.morale = new_morale
        marshal.add_troops(NEW_TROOPS)
        world.nation_gold[acting_nation] = int(nation_treasury - gold_cost)
        world.record_gold_spent(acting_nation, gold_cost)

        # --- Build result message ---
        # AAR-30: the event's flags are the terms the pricer APPLIED
        # (shown = applied) — a capital-type province the levy was not
        # discounted at no longer flags the discount.
        is_capital_discount = "capital discount" in price_terms
        is_stability_premium = "unstable region premium" in price_terms

        # CN-3 rider 5: the note names every term the pricer applied — the
        # SAME list `_recruit_cost_terms` priced with — so the ×3 war and the
        # ordinance ride beside the capital discount instead of vanishing into
        # the figure (the two words it already said are unchanged).
        cost_note = "".join(f" ({term})" for term in price_terms)

        # MC-2b: The Intendance — the note appears exactly when the modifier
        # priced this levy (shown = applied; Europe-scoped like the seam).
        intendance_pct = 0
        if (recruit_marshal is not None
                and getattr(world, "sovereign_map", "legacy") == "europe"):
            mod = recruit_marshal.get_recruit_cost_modifier()
            intendance_pct = int(round((mod - 1.0) * 100))
        if intendance_pct != 0:
            sign = "+" if intendance_pct > 0 else ""
            cost_note += (
                f" ({recruit_marshal.name}'s intendance: "
                f"{sign}{intendance_pct}%)"
            )

        # Pool status line
        pool_line = f"\n{recruit_type.title()} pool: {available:,} -> {pool_after:,}"

        # --- Morale warning (Session 31) ---
        # S14E-7: "low" is the dispatch's "failing" — one threshold.
        from backend.game_logic.dispatch import MORALE_FAILING_BELOW
        morale_warning = ""
        if new_morale < 25:
            morale_warning = f" Warning: morale is critically low at {new_morale}% — the men may break in battle!"
        elif new_morale < MORALE_FAILING_BELOW:
            # DDB-39 (Pre-Deploy S13b part 2): "dropped" only when it fell —
            # "Morale dropped to 26%" followed "Morale: 21% -> 26%".
            # S14G-X142 (Pre-Deploy S14h part 2, October 26, 2026): and the
            # advice is gated on the verb's own predicate - "consider drilling
            # before battle" was said to a corps that cannot drill (an enemy
            # one province off, fortified, in retreat recovery).
            _advice = drill_advice_or_reason(world, marshal, "consider drilling before battle.")
            if new_morale < old_morale:
                morale_warning = f" Warning: morale dropped to {new_morale}% — {_advice}"
            else:
                morale_warning = f" Warning: morale is still low at {new_morale}% — {_advice}"

        # Log recruitment event
        world.log_event({
            "type": "recruitment",
            "marshal": recipient,
            "nation": acting_nation,
            "amount": int(NEW_TROOPS),
            "recruit_type": recruit_type,
            "location": recruitment_location,
        })

        # SR-7d DC-3b (DOCTRINES_SPEC §4): the enemy-phase recruit line
        # carries ONLY the doctrine's own term (the CA8-6 structured-field
        # idiom) — the full list's "over the ordinance" would reveal the
        # enemy's army against its force limit.
        from backend.game_logic.doctrines import recruit_price_term as _dc_recruit
        _dnote = _dc_recruit(world, acting_nation)
        return {
            "success": True,
            "doctrine_note": f"{_dnote[0]}, ×{_dnote[1]:g}" if _dnote else "",
            "message": f"{soft_correction}{base_message} - Cost: {gold_cost} gold{cost_note}. Morale: {old_morale}% -> {new_morale}%{shorncliffe_note}{morale_law_note}{pool_line}{morale_warning}",
            "events": [{
                "type": "recruit",
                "marshal": recipient,
                "location": recruitment_location,
                "recruit_type": recruit_type,
                "troops_added": int(NEW_TROOPS),
                "gold_cost": int(gold_cost),
                "morale_before": int(old_morale),
                "morale_after": int(new_morale),
                "new_strength": int(marshal.strength),
                "stability_premium": is_stability_premium,
                "capital_discount": is_capital_discount,
                "intendance_pct": int(intendance_pct),
                "pool_before": int(available),
                "pool_after": int(pool_after),
            }],
            "new_state": game_state
        }

    # ========================================
    # MARSHAL RECRUITMENT — "The Marshalate" (Jealousy v3.2 final phase)
    # docs/MARSHAL_RECRUITMENT_SPEC.md — player and AI share this path (GR5).
    # ========================================

    # ══════════════════════════════════════════════════════════════════
    # FA-S9-D1 / FA-71 (slice 14, ruling 3) — "recall <marshal>"
    # ══════════════════════════════════════════════════════════════════
    RECALL_FROM_THE_DESK_ACTIVE = True

    def _execute_recall_marshal(self, command: Dict, game_state) -> Dict:
        """Bring a marshal back from administrative duty to field command.

        The `administrative_role` redemption answer freezes a man's corps,
        zeroes his strength and location, buys +1 action, and tells the
        player *"their N troops await future assignment"* — a promise no
        production verb could keep. The only restore was the debug cheat
        `/debug admin <name>`, which is why FA-71 called it an unowned GR9
        deferral inside player-facing copy.

        Shape (gate ruling FA-S9-D1): 1 ADMIN action point, restores
        `administrative_strength` at the capital or the richest still-held
        homeland province, hands back the bonus action, and leaves the
        redemption cooldown to gate how soon he may be asked again.

        **The name rides `command["target"]`, not `command["marshal"]`** —
        the `recruit_marshal` precedent. An administrative man has
        `strength = 0` and `location = None`, which are degenerate for
        every marshal pre-gate in `CommandExecutor.execute` and for the
        objection battery; carrying him as a target keeps him out of all
        of them.

        **Location: the gate's wording, not FA-71's.** The row's own
        `fix_shape` says "at `administrative_location`/capital", and that
        is the measured hazard — his old province may be in enemy hands,
        and restoring him there teleports 22,000 men into it with no
        battle. `recruitment.find_spawn_region` is the only helper that
        respects the controller, and the debug arm's `or 'Paris'` fallback
        is deliberately NOT copied: a France that holds no soil refuses
        honestly instead of mustering an army in a lost capital.
        """
        world = game_state["world"] if isinstance(game_state, dict) else game_state
        name = (command.get("target") or command.get("marshal") or "").strip()

        admin_marshals = world.get_admin_marshals()
        if not name:
            if not admin_marshals:
                return {
                    "success": False,
                    "message": ("No marshal is at the desk, Sire. "
                                "Everyone who can hold a command holds one."),
                }
            listed = ", ".join(m.name for m in admin_marshals)
            return {
                "success": False,
                "message": f"Recall whom, Sire? At the desk: {listed}.",
            }

        marshal = world.get_marshal(name)
        if marshal is None:
            listed = (", ".join(m.name for m in admin_marshals)
                      if admin_marshals else "nobody")
            return {
                "success": False,
                "message": (f"There is no Marshal {name} on our rolls, Sire. "
                            f"At the desk: {listed}."),
            }

        if marshal.nation != world.player_nation:
            return {
                "success": False,
                "message": f"{marshal.name} is not a {world.player_nation} marshal.",
            }

        if getattr(marshal, "captured_by", ""):
            return {
                "success": False,
                "message": (f"{marshal.name} is a prisoner of "
                            f"{marshal.captured_by}, Sire. He must be "
                            f"exchanged before he can be recalled."),
            }

        if not getattr(marshal, "administrative", False):
            return {
                "success": False,
                "message": (f"{marshal.name} is already in field command, "
                            f"Sire."),
            }

        frozen = int(getattr(marshal, "administrative_strength", 0) or 0)
        if frozen <= 0:
            # A campaign saved before FA-S9-D1 serialized these fields has
            # the flag but not the men. Refuse rather than silently restore
            # an empty corps and charge for it.
            return {
                "success": False,
                "message": (f"{marshal.name}'s corps was dispersed, Sire — "
                            f"there are no men left under his old colours to "
                            f"call back. He must be given a fresh command."),
            }

        from backend.game_logic.recruitment import find_spawn_region
        destination = find_spawn_region(world, marshal.nation)
        if not destination:
            return {
                "success": False,
                "message": (f"There is no soil left to muster {marshal.name} "
                            f"on, Sire. Take or retake a province first."),
            }

        marshal.administrative = False
        marshal.strength = frozen
        marshal.location = destination
        marshal.administrative_strength = 0
        marshal.administrative_location = None
        marshal.clear_iron_resolve()   # MC-1c: back on the map, no coil
        world.bonus_actions = max(0, int(getattr(world, "bonus_actions", 0)) - 1)
        if hasattr(world, "refresh_marshal_indexes"):
            world.refresh_marshal_indexes()

        return {
            "success": True,
            "message": (
                f"{marshal.name} returns to field command at {destination} "
                f"with {frozen:,} men. Maximum actions: "
                f"{world.calculate_max_actions()}."),
        }

    def _execute_purchase_levy(self, command: Dict, game_state: Dict) -> Dict:
        """IQ-1 SW-1 — buy substitutes. Gold, not manpower.

        The one purchase in the game bounded by the purse alone: it draws
        NOTHING from `manpower_pools`, so a rich nation with an empty class
        may still put men in the line — at a price that rises as the class
        empties. Bought men arrive at `LEVY_MORALE_BASE`, below the staff's
        own DANGER line, through the existing weighted-average dilution.

        The ceiling is `FORCE_LIMIT_SEVERE_BAND` x the force limit, so the
        market buys REPLACEMENTS, not expansion: at the 1805 boot France's
        189,000 stands against a 195,000 ceiling and the first batch is
        refused until she has lost men.

        Infantry only. Cavalry and artillery stay pool-bound, which keeps
        E2's blessed scarcity intact — Napoleon could not buy horses after
        Russia.

        Shared executor, so the AI buys at the identical price for the
        identical board (GR5). Admin AP is charged by the routing layer.
        """
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state available"}


        marshal_name = command.get("marshal") or command.get("target")
        if not marshal_name:
            return {"success": False, "message": (
                "Name the marshal who is to receive them, Sire. "
                "(\"buy substitutes for Ney\")")}

        # SR-5a (found reproducing AAR-6, September 28, 2026): `buy
        # substitutes in Paris` names GROUND, not a man. The fuzzy marshal
        # match then answered with its whole error DICT stuffed into the
        # message ("{'success': False, 'message': \"Marshal 'Paris' not
        # found…\"}") — the only one of eighteen callers that wrapped it.
        # A named province now means the marshal of ours who stands there
        # (the delivery is at his location anyway); none there is refused
        # in a sentence that keeps the name (CRT-2).
        if (world.get_marshal(marshal_name) is None):
            ground = world.get_region(marshal_name)
            if ground is not None:
                acting = command.get("_acting_nation") or world.player_nation
                from backend.game_logic.contingent import levy_passes_over
                standing = [m for m in world.marshals.values()
                            if m.nation == acting and m.strength > 0
                            and m.location == ground.name
                            and not getattr(m, "cavalry", False)
                            and not getattr(m, "artillery", False)
                            # SF5-RV1: never into a serving contingent.
                            and not levy_passes_over(world, m)]
                if not standing:
                    return {"success": False, "message": (
                        f"No infantry marshal of ours stands at {ground.name} "
                        f"to receive them, Sire. Name the marshal "
                        f"(\"buy substitutes for Ney\").")}
                marshal_name = max(standing, key=lambda m: m.strength).name

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        acting_nation = command.get("_acting_nation") or marshal.nation
        if marshal.nation != acting_nation:
            return {"success": False, "message": (
                f"{marshal.name} does not serve us, Sire.")}
        # SF5-RV1: a serving contingent's men are its satellite's.
        from backend.game_logic.contingent import lord_fill_refusal
        _client_refusal = lord_fill_refusal(world, marshal)
        if _client_refusal:
            return {"success": False, "message": _client_refusal}

        # Infantry only — the E2 scarcity blessing is about horses and guns.
        if getattr(marshal, "cavalry", False) or getattr(marshal, "artillery", False):
            return {"success": False, "message": _msg_subs_wrong_arm(marshal)}

        region = world.get_region(marshal.location)
        if region is None:
            return {"success": False, "message": (
                f"Unknown region: {marshal.location}")}
        # IQ1-3A: the gate is the engine's own SUPPLY decision, not ownership.
        # Every one of the six refusals this used to produce on the archived
        # arm was on soil PC15-D2 feeds at HOME_SUPPLY_MULTIPLIER.
        if not region_feeds_nation(world, acting_nation, region):
            return {"success": False, "message": _msg_subs_not_fed(region, marshal.name)}

        # CO-4's rule, applied IDENTICALLY to a draft rather than
        # reinterpreted: a corps away from a capital or supply depot cannot
        # take a full batch — the delivery is capped at AI_CORPS_REGEN_CAP
        # and the gold stays the batch price, which is exactly what
        # `_execute_recruit` already does ("field levy — no depot; capped
        # at 3,000").
        #
        # The first cut of this slice REFUSED in the field instead, and the
        # measurement killed it: on the commanded board France's marshals
        # stand at Tyrol, Lorraine, Franche-Comte and Piedmont, so 13 of 13
        # scripted purchases were refused and the treasury went UP. A
        # replacement market a bled corps at the front cannot reach is not
        # a market. CO-4's point is that a besieged corps must not
        # out-regenerate an assault, and a 3,000-man cap makes that point
        # without making the mechanic unreachable.
        in_the_field = not region_has_friendly_supply(region)

        batches = command.get("batches")
        if batches is None:
            # A typed order may name a COUNT, and without this
            # `LEVY_MAX_BATCH` is unreachable from English — measured: the
            # spender arm could only ever buy one batch at a time, so a
            # France with 88,556 gold absorbed 11,439 of it in forty turns.
            # Read men ("buy 30,000 substitutes") or batches ("buy 3
            # battalions of substitutes"); the PF-7 idiom, one verb over.
            import re as _re
            _raw = (command.get("raw_command") or "").lower()
            _m = _re.search(r"(\d[\d,]*)\s*(k\b|thousand)?", _raw)
            if _m:
                _n = int(_m.group(1).replace(",", ""))
                if _m.group(2):
                    _n *= 1000
                if _n >= INFANTRY_RECRUIT_AMOUNT:
                    batches = -(-_n // INFANTRY_RECRUIT_AMOUNT)  # ceil
                elif 0 < _n <= int(LEVY_MAX_BATCH):
                    batches = _n
        try:
            batches = int(batches) if batches is not None else 1
        except (TypeError, ValueError):
            batches = 1
        batches = max(1, min(int(LEVY_MAX_BATCH), batches))

        per_batch_men = (AI_CORPS_REGEN_CAP if in_the_field
                         else INFANTRY_RECRUIT_AMOUNT)
        men = batches * per_batch_men
        ceiling = levy_purchase_ceiling(world, acting_nation)
        if ceiling:
            standing = int(world.calculate_turn_upkeep(acting_nation)
                           ["total_strength"])
            room = ceiling - standing
            if room < per_batch_men:
                return {"success": False, "message": _msg_subs_no_room(
                    standing, ceiling, room, per_batch_men)}
            if men > room:
                batches = max(1, room // per_batch_men)
                men = batches * per_batch_men

        base = levy_substitute_price(world, acting_nation)
        # IQ1-3A2: on a HOST's soil the capital discount is suppressed — the
        # granary is open, the treasury is not.
        per_batch = self._calculate_recruit_cost(
            region, world, base_cost=base, nation=acting_nation,
            marshal=marshal,
            foreign_soil=(region.controller != acting_nation), draft=False)
        gold_cost = int(per_batch * batches)

        treasury = int(world.nation_gold.get(acting_nation, 0))
        # S14E-X196 / S14E-D19: gated against the player's ONE chest
        # (`purse_of`); the CHARGE below still leaves the coffers (`treasury`)
        from backend.game_logic.instruments import owed_suffix, purse_of
        _coffers, purse = purse_of(world, acting_nation)
        if purse < gold_cost:
            return {"success": False, "message": _msg_subs_treasury(
                per_batch, gold_cost, batches, purse,
                owed=owed_suffix(_coffers, purse))}

        pool_before = int((world.manpower_pools.get(acting_nation) or {})
                          .get("infantry", 0))
        # Priced BEFORE the men join. `_calculate_recruit_cost` reads the
        # nation's live strength for the ES-3 over-limit multiplier, so
        # asking it after `add_troops` prices the draft against an army the
        # purchase has already grown — it quoted 13.9x where the player
        # faced 16.0x. Shown = applied means shown at the moment of the
        # decision.
        drafted = self._calculate_recruit_cost(
            region, world, base_cost=INFANTRY_RECRUIT_GOLD_COST_BASE,
            nation=acting_nation, marshal=marshal, arm="infantry")

        old_strength = int(marshal.strength)
        old_morale = int(marshal.morale)
        arrival_morale = substitute_arrival_morale(self, region, marshal)
        new_morale = int((old_strength * old_morale + men * arrival_morale)
                         / (old_strength + men)) if (old_strength + men) else old_morale
        marshal.morale = new_morale
        marshal.add_troops(men)
        world.nation_gold[acting_nation] = int(treasury - gold_cost)
        world.record_gold_spent(acting_nation, gold_cost)

        scarcity_note = ""
        if drafted > 0:
            premium = per_batch / drafted
            scarcity_note = (f" The going rate is {premium:.1f} times what "
                             f"the class costs to call")
            if pool_before < LEVY_SCARCITY_FLOOR:
                scarcity_note += (f" — the depots hold {pool_before:,} men "
                                  f"against a full class of "
                                  f"{int(LEVY_SCARCITY_FLOOR):,}")
            scarcity_note += "."

        field_note = ""
        if in_the_field:
            field_note = (f" They come up in drafts of {AI_CORPS_REGEN_CAP:,} "
                          f"— there is no depot at {region.name} to muster a "
                          f"full battalion.")

        # IQ1-3B: the staff SAYS when a purchase has walked the corps onto its
        # own rout line. LEVY_MORALE_BASE, FORCED_RETREAT_THRESHOLD and the
        # global rout threshold are all 25, so a big enough batch into a
        # tired corps can leave it one lost battle from breaking — and the
        # receipt said nothing about it. `get_rout_threshold` is the single
        # source both forced-retreat copies decide through (Charles sits at 15,
        # so the warning is per-marshal, not a global constant).
        rout_note = ""
        from backend.game_logic.combat import FORCED_RETREAT_THRESHOLD
        rout_line = int(marshal.get_rout_threshold(FORCED_RETREAT_THRESHOLD))
        if new_morale <= rout_line:
            # S14G-X143: the same gate - "Drill them before you march" is
            # said only where the drill would begin.
            _drill_words = drill_advice_or_reason(world, marshal, "Drill them before you march.")
            rout_note = (
                f" ⚠ Berthier: \"At {new_morale}% he stands ON his own "
                f"breaking line ({rout_line}%), Sire — one reverse and the "
                f"corps routs. {_drill_words[0].upper() + _drill_words[1:]}\"")
        world.log_event({
            "type": "substitutes_purchased",
            "turn": int(world.current_turn),
            "nation": acting_nation,
            # IQ1-3D rider 2: the log row is fog-filtered by REGION, and
            # without one every non-player court's purchase was dropped.
            "region": region.name,
            "marshal": marshal.name,
            "men": int(men),
            "gold": int(gold_cost),
        })

        return {
            "success": True,
            "message": (
                f"{marshal.name} takes {men:,} substitutes into the line at "
                f"{region.name} — {gold_cost:,} gold, and not a man off the "
                f"rolls. Morale {old_morale}% -> {new_morale}% (bought men "
                f"muster at {int(arrival_morale)}%)."
                f"{field_note}{scarcity_note}{rout_note}"),
            "events": [{
                "type": "substitutes_purchased",
                "marshal": marshal.name,
                "men": int(men),
                "gold_cost": int(gold_cost),
                "price_per_batch": int(per_batch),
                "morale": int(new_morale),
            }],
            "new_state": game_state,
        }

    def _execute_recruit_marshal(self, command: Dict, game_state) -> Dict:
        """Commission a new marshal from the nation's authored candidate
        pool: authored gold price + an initial corps drawn from the
        infantry manpower pool; arrives at the capital (or the richest
        held homeland province). AI commissions through the same gate
        via `_acting_nation` (GR5)."""
        from backend.game_logic.recruitment import (
            check_commission, commission_marshal, find_candidate,
            get_marshal_pool,
        )
        world = game_state["world"]
        acting_nation = command.get("_acting_nation") or world.player_nation

        pool = get_marshal_pool(world, acting_nation)
        if not pool:
            return {
                "success": False,
                "message": ("No candidates await a commission — the "
                            "marshalate's bench is empty."),
            }

        wanted = (command.get("target") or command.get("marshal") or "").strip()
        if not wanted:
            names = ", ".join(c.get("name", "?") for c in pool)
            return {
                "success": False,
                "message": (f"Whom shall we raise to the marshalate, Sire? "
                            f"Candidates: {names}."),
            }
        candidate = find_candidate(world, acting_nation, wanted)
        if candidate is None:
            names = ", ".join(c.get("name", "?") for c in pool)
            return {
                "success": False,
                "message": (f"No candidate named '{wanted}' awaits a "
                            f"commission. Candidates: {names}."),
            }

        refusal = check_commission(world, acting_nation, candidate)
        if refusal is not None:
            return {"success": False, "message": refusal}

        summary = commission_marshal(world, acting_nation, candidate)
        seeds = summary.get("seeds", {})
        seed_note = ""
        if seeds and acting_nation == world.player_nation:
            from backend.models.marshal import Marshal
            parts = [f"{name} ({Marshal.get_relationship_label(value)})"
                     for name, value in sorted(seeds.items())]
            seed_note = " He arrives with a history: " + ", ".join(parts) + "."

        return {
            "success": True,
            "message": (f"{marshal_title(world, summary['marshal'], start=True)} accepts his "
                        f"commission and raises a corps of "
                        f"{summary['corps']:,} at {summary['location']} — "
                        f"{summary['cost']}g.{seed_note}"),
            "events": [{
                "type": "marshal_commissioned",
                "marshal": summary["marshal"],
                "location": summary["location"],
                "gold_cost": int(summary["cost"]),
                "corps": int(summary["corps"]),
            }],
            "new_state": game_state,
        }

    # ========================================
    # BUILDING SYSTEM (Phase 6.2.E)
    # ========================================

    def _extract_building_type(self, command: Dict) -> str:
        """Extract building type from command text or target field.

        Simple keyword matching — full parser rework in 6.2.G.
        """
        raw = (command.get("raw_command") or command.get("target") or "").lower()
        # Also check the original raw_input if available
        if not raw:
            raw = ""
        # SR-5b / NV-D9: the yard reads first — "naval yard", "dockyard",
        # "shipyard" (none of the words below appear in it, but a sentence
        # such as "a naval yard by the fort" must not become a fortification).
        # Row FUN, S16: and the words a player has for it — "a navy yard",
        # "a naval base", "a harbour", "a port" (with its article: "a depot
        # at the port of Brest" stays a depot).
        if re.search(r"\b(?:nav(?:al|y)\s+(?:yards?|base)|dock\s*yards?|ship\s*yards?|harbou?rs?"
                     r"|(?:a|an|new|another|second)\s+(?:sea\s*)?port)\b", raw):
            return "naval_yard"
        if "supply" in raw or "depot" in raw:
            return "supply_depot"
        elif "fort" in raw or "wall" in raw or "defense" in raw:
            return "fortification"
        elif "train" in raw:
            return "training_ground"
        elif "market" in raw or "trade" in raw:
            return "market"
        elif "stable" in raw or "horse" in raw:
            return "stables"
        elif "watch" in raw or "tower" in raw:
            return "watchtower"
        # Try building_type field directly (set by tests)
        bt = command.get("building_type")
        if bt:
            return bt
        return ""

    # ════════════════════════════════════════════════════════════════════════════
    # GARRISON COMMAND (Session 31): Detach troops to defend a region
    # ════════════════════════════════════════════════════════════════════════════

    @classmethod
    def garrison_refusal(cls, world, marshal) -> Tuple[str, str]:
        """CX-R2: the garrison gates as `(sentence, short)`, or `("", "")`
        when the detachment would be made. The sentence is the executor's;
        `short` rides the payload (`tactical_state.garrison_refusal`) so the
        completer offers `<marshal>, garrison <his province>` only where the
        detachment will be left (measured before: 40 garrison lines offered
        on the 1805 boot, 40 refused — three garrisons already kept, or
        foreign soil). `garrison_refusal_probe` is this function's sentence
        for its readers. PURE; every fact it reads is the player's own or
        stands in his own province, so the short form carries no fog."""
        marshal_name = marshal.name
        region_name = marshal.location
        region = world.regions.get(region_name)
        if not region:
            return (f"{marshal_name} is in an unknown region, Your Majesty.",
                    "unknown region")
        if region.controller != marshal.nation:
            return (f"We do not control {region_name}, Your Majesty. "
                    f"We cannot garrison enemy territory.",
                    "not our soil")
        enemies_present = [
            m for m in world.marshals.values()
            if m.location == region_name and m.nation != marshal.nation
            and m.strength > 0 and world.is_at_war(marshal.nation, m.nation)]
        if enemies_present:
            return (f"Enemy forces contest {region_name}. We cannot "
                    f"garrison while under threat, Your Majesty.",
                    "enemy forces contest the province")
        if region.garrison_strength > 0:
            return (f"A garrison already holds {region_name}, Your Majesty.",
                    "already garrisoned")
        # Golden Rule 8: count over the cached region index.
        nation_garrisons = sum(
            1 for r_name in world.get_nation_regions(marshal.nation)
            if world.regions[r_name].garrison_strength > 0)
        if nation_garrisons >= cls.GARRISON_MAX_PER_NATION:
            return (f"Berthier shakes his head. 'We already maintain "
                    f"{nation_garrisons} garrisons, Your Majesty. Our supply "
                    f"lines cannot support another. Maximum "
                    f"{cls.GARRISON_MAX_PER_NATION} garrisons per nation.'",
                    f"{nation_garrisons} of {cls.GARRISON_MAX_PER_NATION} "
                    f"garrisons kept")
        if marshal.strength < cls.GARRISON_MIN_MARSHAL_STRENGTH:
            return (f"{marshal_name}'s forces are too depleted to spare a "
                    f"garrison, Your Majesty. We need at least "
                    f"{cls.GARRISON_MIN_MARSHAL_STRENGTH:,} men to leave "
                    f"troops behind.",
                    "too depleted")
        return "", ""

    @classmethod
    def garrison_refusal_probe(cls, world, marshal):
        """The garrison gates as a PURE read — the reason a garrison would
        be refused HERE, right now, or None if it would be allowed.

        WO slice 6 review round, the PF-4 `move_refusal_probe` pattern.
        `naval.over_lift_refusal` advises detaching a garrison to bring an
        over-lift corps under the transports' cap, and its first cut read
        the nation-wide count ALONE — so it promised the remedy on soil we
        do not control (the §4.3 beachhead, the one place an over-lift
        refusal is reachable from foreign ground) and on a province that
        already holds a garrison. Measured: Bernadotte at Flanders was told
        a detachment "would bring him under the lift" and the executor
        answered "A garrison already holds Flanders".

        Advisory copy must consult the gate, never a copy of it — that is
        the CA9 through-line this project keeps paying for. Extracted
        verbatim from `_execute_garrison`'s prologue, which now calls it.
        CX-R2: the gates themselves moved one level down, into
        `garrison_refusal`, so the payload can carry their short form; this
        is that function's sentence, or None.
        """
        sentence, _short = cls.garrison_refusal(world, marshal)
        return sentence or None

    def _execute_garrison(self, command: Dict, game_state: Dict) -> Dict:
        """Detach troops to garrison the marshal's current region.

        Session 31: Detachment garrisons use the same garrison_strength field as
        capital garrisons, but with garrison_detachment=True. Detachment garrisons
        don't regen and fight to destruction (no 5k collapse threshold).

        Used by both player and AI (Building Blocks principle). AI heuristic in
        enemy_ai.py P6.75: garrison behind front lines with excess strength.
        """
        world: WorldState = game_state.get("world")
        marshal_name = (command.get("marshal") or "").strip()

        if not marshal_name:
            return {
                "success": False,
                "message": "Berthier clears his throat. 'Which marshal should garrison, Your Majesty?'"
            }

        marshal = world.marshals.get(marshal_name)
        if not marshal:
            return {
                "success": False,
                "message": f"Berthier frowns. 'I know no marshal named {marshal_name}, Your Majesty.'"
            }

        # Auto-break square formation (Session 67)
        self._executor._auto_break_square(marshal, "garrison")

        region_name = marshal.location
        region = world.regions.get(region_name)

        # CX-R2: a detachment is left where the corps STANDS. A sentence that
        # named another province used to be obeyed at his feet instead —
        # `Ney, garrison Bohemia` detached 3,000 men at Rhineland (latent on
        # the 1805 boot only because the cap of three refused first, and live
        # the moment a garrison fell). The completer offered exactly that
        # sentence. A named province that is not his is refused with the road
        # to it; a name that resolves to nothing gets the region matcher's
        # own answer (a nation named is told its provinces). The AI never
        # names a province, so its road is unchanged.
        named = (command.get("target") or "").strip()
        if named:
            named_region, named_error = self._executor._fuzzy_match_region(
                named, world, near=region_name)
            if named_error is not None:
                # UI6-X20's sweep: a COMMANDER's name is no misspelt province
                # ("Davout, garrison Kutuzov" → "Region 'Kutuzov' not
                # found…") — named, never placed (the move / scout / hold
                # roads' own answer, in the garrison's terms).
                _man = world.get_marshal(named) if hasattr(world, "get_marshal") else None
                if (_man is not None and _man.nation != marshal.nation
                        and not getattr(_man, "captured_by", "")
                        and _man.name not in world.regions):
                    from backend.display_names import humanize_entity_name
                    _shown = humanize_entity_name(marshal_name)
                    return {
                        "success": False,
                        "message": (f"{humanize_entity_name(_man.name)} is a commander, "
                                    f"Your Majesty, not a province — a garrison is left "
                                    f"where the corps stands: '{_shown}, garrison'."),
                        "variable_action_cost": 0,
                    }
                return named_error
            if named_region is not None and named_region.name != region_name:
                from backend.display_names import humanize_entity_name
                shown = humanize_entity_name(marshal_name)
                return {
                    "success": False,
                    "message": (
                        f"{shown} stands at {region_name}, Your Majesty — a "
                        f"garrison is left where the corps stands, not sent "
                        f"ahead of it. March him to {named_region.name} first."),
                    "suggestion": f"Try: '{shown}, march to {named_region.name}'",
                }

        refusal = self.garrison_refusal_probe(world, marshal)
        if refusal is not None:
            return {"success": False, "message": refusal}

        # Execute: detach troops
        marshal.strength -= self.GARRISON_DETACHMENT_SIZE
        region.garrison_strength = self.GARRISON_DETACHMENT_SIZE
        region.garrison_detachment = True

        # Event log
        world.log_event({
            "type": "garrison_placed",
            "marshal": marshal_name,
            "region": region_name,
            "troops": int(self.GARRISON_DETACHMENT_SIZE),
            "marshal_remaining": int(marshal.strength),
        })

        # ACH-1: no `action_info` here — the garrison is charged AFTER this
        # returns, and both callers (the executor, the post-objection road)
        # stamp the reply from that charge; this one read the pool before it.
        return {
            "success": True,
            "message": (f"{marshal_name} detaches {self.GARRISON_DETACHMENT_SIZE:,} troops to garrison {region_name}. "
                       f"Army strength: {marshal.strength:,}."),
        }

    # ════════════════════════════════════════════════════════════════════════════
    # ES-7 ESTATE ENDOWMENT (Economy Revisit S7): grant_dotation
    # ════════════════════════════════════════════════════════════════════════════

    def _execute_grant_dotation(self, command: Dict, game_state: Dict,
                                raw_text: str = "") -> Dict:
        """Endow a marshal with an estate in a conquered province (ES-7).

        Player-facing surface: "Endow {marshal} with the Duchy of {province}".
        Internal action id stays grant_dotation. The province's FULL effective
        income is redirected to the marshal's household each turn (§0.6.7
        amendment 1) and it is exempt from the ES-2 occupation cost
        (amendment 4). Eligibility (amendment 4): player-held, non-capital,
        non-vassal, un-dotated, NON-HOMELAND provinces only.

        Costs 1 ADMIN AP (routing layer) + the investiture fee deducted HERE
        in-executor (GR5 — the AI grants through this same method and its
        admin phase applies leftover-AP gold directly, so a bonus-path fee
        would double-count). NO trust bump on grant — the endowment is a
        promise, not a purchase (the reframe's falsifiable core).

        Used by both player and AI (Building Blocks): the AI rung lives in
        enemy_ai._pick_admin_action.
        """
        from backend.game_logic.dotation import (
            check_estate_eligibility, compute_investiture_fee, derive_title,
            dismiss_reward_notices, estate_yield, get_expectation,
            restate_reward_notice,
            get_satisfaction, get_shortfall, is_dotation_world,
            list_eligible_estates, strip_dead_estate_claims,
        )

        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state available"}

        if not is_dotation_world(world):
            return {
                "success": False,
                "message": "Estate endowments are not available in this campaign."
            }

        marshal_name = (command.get("marshal") or "").strip()
        if not marshal_name:
            return {
                "success": False,
                "message": "Berthier raises an eyebrow. 'Which marshal shall "
                           "the Emperor honor, Sire? Example: endow Ney with "
                           "a conquered province.'"
            }

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # NP-0: the sovereign is never endowed — he grants, he does not
        # receive (NAPOLEON_SPEC §6.1, in-character refusal).
        if getattr(marshal, "is_sovereign", False):
            return {
                "success": False,
                "message": f"{marshal.name} needs no estate, Sire — "
                           f"the Empire is his estate."
            }

        acting_nation = command.get("_acting_nation") or marshal.nation
        if marshal.nation != acting_nation:
            return {
                "success": False,
                "message": f"{marshal_title(world, marshal.name, start=True)} serves {marshal.nation} — "
                           f"we cannot endow another crown's marshal."
            }

        region_name = command.get("target")
        # W6-1 (BUG-CA-3): a target the player never NAMED is a parser guess
        # (live audit: "Endow Ney with an estate" arrived with the first
        # region of the world dict as target and refused with "We do not
        # hold White Russia"). When the raw text is available and does not
        # mention the region (raw or humanized form), treat the target as
        # missing — ask with the eligible list, never default-scan.
        if region_name and raw_text:
            from backend.display_names import humanize_entity_name
            raw_lower = raw_text.lower()
            if (str(region_name).lower() not in raw_lower
                    and humanize_entity_name(str(region_name)).lower()
                    not in raw_lower):
                region_name = None
        if not region_name:
            eligible = list_eligible_estates(world, acting_nation)
            if eligible:
                sample = ", ".join(eligible[:4])
                return {
                    "success": False,
                    "message": f"Which province, Sire? Eligible estates: {sample}. "
                               f"Example: 'endow {marshal.name} with {eligible[0]}'."
                }
            return {
                "success": False,
                "message": "We hold no eligible province, Sire. An estate must "
                           "stand on conquered soil — non-capital, outside the "
                           "homeland, and not already endowed."
            }

        eligible_ok, reason = check_estate_eligibility(world, acting_nation,
                                                       region_name)
        if not eligible_ok:
            return {"success": False, "message": reason}

        region = world.regions[region_name]

        # Investiture fee — deducted IN-executor (see docstring). Creating
        # the title (first estate) costs the fee; adding land to an
        # existing title is 1 AP only.
        fee = compute_investiture_fee(marshal)
        treasury = world.nation_gold.get(acting_nation, 0)
        # S14E-X238 / S14E-D19: a lump gold verb - the player's investiture is
        # gated against the ONE chest (`purse_of`); the fee below still leaves
        # the coffers, and an AI court keeps its raw treasury.
        from backend.game_logic.instruments import owed_suffix, purse_of
        coffers, purse = purse_of(world, acting_nation)
        if purse < fee:
            return {
                "success": False,
                "message": f"The treasury cannot fund the investiture, Sire. "
                           f"Need {fee} gold, have {purse}"
                           f"{' gold' + owed_suffix(coffers, purse) if purse < coffers else ''}."
            }
        if fee > 0:
            world.nation_gold[acting_nation] = int(treasury - fee)
            world.record_gold_spent(acting_nation, fee)

        # §0.6.8 item 5: a DEAD foreign claim (province gained by treaty,
        # still on an enemy marshal's rolls until the next prune) no longer
        # blocks eligibility — strip it NOW so the one-estate-per-region
        # invariant holds through the grant.
        strip_dead_estate_claims(world, region_name)

        # The endowment itself. NO trust change — paying stops the bleed,
        # never buys trust (named negative-assertion test).
        marshal.dotation_regions.append(region_name)
        title = derive_title(region_name)
        # CA8 sweep 4 review: this figure went into the confirmation
        # sentence AND both `dotation_granted` payloads while omitting the
        # disruption term, so the message contradicted itself in one
        # paragraph — "its revenues (200g/turn) now sustain his household"
        # beside "now holds 0g/turn".
        estate_income = estate_yield(world, region_name)
        expectation = get_expectation(marshal)
        satisfaction = get_satisfaction(marshal, world)

        world.log_event({
            "type": "dotation_granted",
            "marshal": marshal.name,
            "nation": acting_nation,
            "region": region_name,
            "title": title,
            "estate_income": estate_income,
            "fee": int(fee),
        })

        # Aug 23, 2026 (user: "when you pay them it doesn't dismiss their
        # popup of wanting"): the reward rail was reconciled ONLY by the
        # once-per-turn `process_dotation_state`, so this very response
        # shipped "his expectation is met" alongside a standing tray row
        # reading "holds 0g". Retire it here. Deliberately dismiss-only, not
        # re-post: `create_notification` mints a fresh uuid every time and
        # the client's chime dedupes on that id, so re-stating a still-short
        # row would ring the grievance bell AT THE MOMENT OF PAYMENT. If a
        # shortfall remains, the next turn's pass re-posts it honestly.
        # Gated on the debt actually being SETTLED (review round, 4b09e59):
        # the first cut dismissed on any success, so endowing a 0g war-torn
        # province — or REVOKING a rente — retired a HIGH "his loyalty is
        # fraying" row that was still true, and trust went on falling 3/turn
        # with nothing on screen. Paying in part leaves the row standing; its
        # figures are refreshed in place, keeping the row's id so the desk
        # bell does not ring at the moment of payment (UX23-R2, LANDED —
        # `restate_reward_notice` is the superset of the old
        # dismiss-if-settled call: it retires on the same `shortfall <= 0`
        # gate, and otherwise re-quotes the live price the rail's own button
        # now spends an administrative action on).
        restate_reward_notice(world, marshal)

        fee_note = f" Investiture: {fee} gold." if fee > 0 else ""
        decree = _decree_preamble(world, acting_nation)
        if satisfaction >= expectation:
            standing = "His expectation is met — his loyalty will bleed no further."
        else:
            standing = (f"He expects {expectation}g/turn of estates and now "
                        f"holds {satisfaction}g/turn — the endowment falls short.")
        # XR-4 (Econ Balance gate EB-3, + review [4]): a 0g estate is a
        # legal and honest grant, but the copy must name the TRUE recovery
        # mechanism — a DISRUPTED estate pays nothing until the hostile
        # army is driven off (its stability is falling under it), while a
        # war-torn one recovers as the province's stability does.
        recovery_note = ""
        if estate_income <= 0:
            if region_name in world.get_disrupted_regions():
                recovery_note = (" The estate lies under enemy occupation "
                                 "and yields nothing — its revenues return "
                                 "when the invader is driven off.")
            else:
                recovery_note = (" The estate lies war-torn and yields nothing "
                                 "today — its revenues will recover as the "
                                 "province's stability does.")
        return {
            "success": True,
            "message": (f"{decree}, {marshal_title(world, marshal.name)} is endowed "
                        f"with {region_name} and styled {title}. Its revenues "
                        f"({estate_income}g/turn) now sustain his household, "
                        f"not the treasury.{fee_note}{recovery_note} {standing}"),
            "events": [{
                "type": "dotation_granted",
                "marshal": marshal.name,
                "region": region_name,
                "title": title,
                "estate_income": int(estate_income),
                "fee": int(fee),
                "expectation": int(expectation),
                "satisfaction": int(satisfaction),
            }],
            "new_state": game_state
        }

    # ════════════════════════════════════════════════════════════════════════════
    # ES-7 SECOND PASS (§0.6.8): grant_pension / revoke_pension — THE RENTE
    # ════════════════════════════════════════════════════════════════════════════

    def _execute_grant_pension(self, command: Dict, game_state: Dict) -> Dict:
        """Grant (or re-size) a marshal's rente — the treasury alternative
        to land.

        Face = expectation − estate income at grant time (one rente per
        marshal; granting again after new victories re-sizes it — the
        top-up verb). Face counts fully toward satisfaction; the treasury
        pays ceil(RENTE_PREMIUM × face) EVERY turn through the income
        phase — the recurring premium is the whole cost, so there is no
        fee here and no title ever. NO trust bump (same rule as the
        estate: a promise, not a purchase). GR5: the AI pensions through
        this same method (enemy_ai rente rung).
        """
        from backend.game_logic.dotation import (
            build_rente_offer, dismiss_reward_notices, get_shortfall,
            restate_reward_notice,
            is_dotation_world, rente_would_change,
        )

        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state available"}

        if not is_dotation_world(world):
            return {
                "success": False,
                "message": "Rentes are not available in this campaign."
            }

        marshal_name = (command.get("marshal") or "").strip()
        if not marshal_name:
            return {
                "success": False,
                "message": "Berthier dips his pen. 'Whose household shall the "
                           "treasury sustain, Sire? Example: grant Ney a rente.'"
            }

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # NP-0: the sovereign draws no rente — the treasury is already his
        # (NAPOLEON_SPEC §6.1, in-character refusal).
        if getattr(marshal, "is_sovereign", False):
            return {
                "success": False,
                "message": f"{marshal.name} draws no rente, Sire — "
                           f"the treasury is already his."
            }

        acting_nation = command.get("_acting_nation") or marshal.nation
        if marshal.nation != acting_nation:
            return {
                "success": False,
                "message": f"{marshal_title(world, marshal.name, start=True)} serves {marshal.nation} — "
                           f"we cannot pension another crown's marshal."
            }

        if getattr(marshal, "captured_by", ""):
            return {
                "success": False,
                "message": f"{marshal_title(world, marshal.name, start=True)} sits in a foreign capital — "
                           f"his household must wait upon his release, Sire."
            }

        offer = build_rente_offer(marshal, world)
        face, cost = int(offer["face"]), int(offer["cost"])
        held = int(getattr(marshal, "pension", 0))
        shortfall = get_shortfall(marshal, world)
        # Aug 23, 2026 — the no-op re-size. `compute_rente_face` is
        # `expectation − ESTATE income` and deliberately ignores the rente
        # already held, so a marshal who is fully paid BY HIS RENTE still
        # reports a positive face. This guard only ever asked `face <= 0`, so
        # Ney at expectation 80 / pension 80 / estates 0 reached the success
        # path, re-wrote `pension = 80`, announced "his previous rente is
        # folded in", and spent 1 of the turn's 2 admin actions achieving
        # exactly nothing. Measured live on the user's turn-3 board.
        #
        # `rente_would_change` is the ONE predicate (GR1) — the first cut here
        # was `face <= held`, which the review round showed refuses a marshal
        # whose estate has been disrupted out from under him, and blocks a
        # legitimate re-size DOWN. The card and the AI rung read the same
        # function, so the button can no longer offer what the executor
        # refuses.
        if not rente_would_change(marshal, world):
            # UX23-A review round: the "already met" sentence was the ONLY
            # refusal here, and it is a lie in the disrupted-estate case — he
            # is emphatically not met, the treasury simply cannot help him by
            # re-writing paper downward. Name the real obstacle.
            from backend.game_logic.dotation import (
                get_estate_income, rente_grant_would_not_help,
            )
            if rente_grant_would_not_help(marshal, world) and shortfall > 0:
                occupied = [r for r in getattr(marshal, "dotation_regions", [])
                            if r in world.get_disrupted_regions()]
                if occupied:
                    from backend.display_names import humanize_entity_name
                    where = humanize_entity_name(occupied[0])
                    return {
                        "success": False,
                        "message": (
                            f"A rente cannot mend this, Sire. "
                            f"{marshal_title(world, marshal.name, start=True)} is short {shortfall}g/turn only "
                            f"because an enemy army stands on {where} and his "
                            f"estate pays nothing — the treasury would be "
                            f"writing down the paper he already holds. Drive "
                            f"them off, or endow him elsewhere."),
                    }
                return {
                    "success": False,
                    "message": (
                        f"There is nothing to grant, Sire. "
                        f"{marshal_title(world, marshal.name, start=True)}'s estates are entered against his "
                        f"expectation in full; what he lacks, gold cannot "
                        f"supply."),
                }
            if held > 0:
                return {
                    "success": False,
                    "message": (f"{marshal_title(world, marshal.name, start=True)}'s expectation is "
                                f"already met — his rente of {held}g/turn "
                                f"stands unchanged."),
                }
            return {
                "success": False,
                "message": (f"{marshal_title(world, marshal.name, start=True)}'s expectation is already "
                            f"met — no rente is needed, Sire."),
            }

        previous = held      # read above, before anything mutated it
        marshal.pension = int(face)

        world.log_event({
            "type": "rente_granted",
            "marshal": marshal.name,
            "nation": acting_nation,
            "face": int(face),
            "cost": int(cost),
            "previous": int(previous),
        })

        # Aug 23, 2026: the tray must not go on asking for what was just
        # paid — same seam and same dismiss-only reasoning as grant_dotation.
        # Gated on the debt actually being SETTLED (review round, 4b09e59):
        # the first cut dismissed on any success, so endowing a 0g war-torn
        # province — or REVOKING a rente — retired a HIGH "his loyalty is
        # fraying" row that was still true, and trust went on falling 3/turn
        # with nothing on screen. Paying in part leaves the row standing; its
        # figures are refreshed in place, keeping the row's id so the desk
        # bell does not ring at the moment of payment (UX23-R2, LANDED —
        # `restate_reward_notice` is the superset of the old
        # dismiss-if-settled call: it retires on the same `shortfall <= 0`
        # gate, and otherwise re-quotes the live price the rail's own button
        # now spends an administrative action on).
        restate_reward_notice(world, marshal)

        resize_note = (f" (his previous rente of {previous}g/turn is folded in)"
                       if previous > 0 else "")
        decree = _decree_preamble(world, acting_nation)
        # CA8-21: Talleyrand's aphorism, and the address to the Emperor, are
        # France's own council speaking. A foreign court gets the same facts
        # without either.
        if acting_nation == getattr(world, "player_nation", "France"):
            # GE-3: `cost` carries the Congress's peace dividend (from
            # `build_rente_offer`); the decree says so while it is in force.
            from backend.game_logic.dotation import peace_dividend_note
            gloss = (f"{cost}g/turn{peace_dividend_note(world, acting_nation)}"
                     f" — paper is dearer than land, Sire, and "
                     f"it buys no title. It holds his loyalty for exactly "
                     f"as long as it is paid.")
        else:
            gloss = f"{cost}g/turn. It buys no title, and it holds only while paid."
        return {
            "success": True,
            "message": (f"{decree}, {marshal_title(world, marshal.name)} is granted "
                        f"a rente of {face}g/turn upon the treasury{resize_note}. "
                        f"With fees and arrears it will cost the crown "
                        f"{gloss}"),
            "events": [{
                "type": "rente_granted",
                "marshal": marshal.name,
                "face": int(face),
                "cost": int(cost),
                "previous": int(previous),
            }],
            "new_state": game_state
        }

    def _execute_revoke_pension(self, command: Dict, game_state: Dict) -> Dict:
        """Withdraw a marshal's rente.

        The shortfall machinery reopens on the next reconciliation (grace
        window, then erosion) — withdrawing favor has the same teeth as
        losing an estate; no extra penalty is stacked here.
        """
        from backend.game_logic.dotation import (
            dismiss_reward_notices, get_rente_cost, is_dotation_world,
            restate_reward_notice,
        )

        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state available"}

        if not is_dotation_world(world):
            return {
                "success": False,
                "message": "Rentes are not available in this campaign."
            }

        marshal_name = (command.get("marshal") or "").strip()
        if not marshal_name:
            return {
                "success": False,
                "message": "Berthier hesitates. 'Whose rente shall the "
                           "treasury withdraw, Sire?'"
            }

        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        acting_nation = command.get("_acting_nation") or marshal.nation
        if marshal.nation != acting_nation:
            return {
                "success": False,
                "message": f"{marshal_title(world, marshal.name, start=True)} serves {marshal.nation} — "
                           f"his rente is not ours to withdraw."
            }

        previous = int(getattr(marshal, "pension", 0))
        if previous <= 0:
            return {
                "success": False,
                "message": f"{marshal_title(world, marshal.name, start=True)} holds no rente, Sire."
            }

        # GE-3: what the treasury stops paying — the peace dividend included
        # while the Congress sits (the bill it no longer charges).
        saved = get_rente_cost(previous, world, marshal.nation)
        marshal.pension = 0

        world.log_event({
            "type": "rente_revoked",
            "marshal": marshal.name,
            "nation": acting_nation,
            "face": int(previous),
        })

        # Honest copy (review fix): after estate appreciation the estates
        # alone may cover his full expectation — revoking the now-redundant
        # rente reopens nothing, and the message must not threaten erosion
        # that cannot happen.
        from backend.game_logic.dotation import get_expectation, get_satisfaction
        # Aug 23, 2026: a revoke changes his satisfaction too, so the standing
        # rows are stale either way — whether the estates now cover him (both
        # rows are simply false) or a shortfall has just reopened (the numbers
        # are last turn's). Retire them; the next turn's pass re-posts the
        # honest row with a fresh grace clock if one is owed.
        if get_satisfaction(marshal, world) >= get_expectation(marshal):
            # Only when the estates genuinely cover him without the paper.
            # Revoking into an OPEN shortfall must not silence the warning
            # the same sentence is about to give (review round, 4b09e59).
            dismiss_reward_notices(world, marshal)
            consequence = ("His estates sustain his expectation without it — "
                           "the paper was redundant, Sire.")
        else:
            # UX23-A: the shortfall this re-opens is one the standing row is
            # already describing — re-quote it rather than leave the button
            # offering the pre-revocation price.
            restate_reward_notice(world, marshal)
            # WO slice 14 review round: WO-18 freezes the grace clock while a
            # load-bearing rente covers a marshal who was ALREADY owed, so
            # revoking then resumes erosion AT ONCE — the "after its grace
            # expires" line over-promised a fresh window it no longer gets.
            # A −1 clock (the rente met him from a clean slate) does open a
            # grace window; a frozen-open clock does not. Say which.
            if int(getattr(marshal, "expectation_grace_turn", -1)) >= 0:
                consequence = ("He will remember who stopped paying, Sire — "
                               "the debt the rente only masked frays his "
                               "loyalty at once.")
            else:
                consequence = ("He will remember who stopped paying, Sire: "
                               "unmet expectation frays loyalty after its "
                               "grace expires.")

        return {
            "success": True,
            "message": (f"{marshal_title(world, marshal.name, start=True)}'s rente of {previous}g/turn "
                        f"is withdrawn — the treasury keeps its {saved}g/turn. "
                        f"{consequence}"),
            "events": [{
                "type": "rente_revoked",
                "marshal": marshal.name,
                "face": int(previous),
            }],
            "new_state": game_state
        }

    @staticmethod
    def _typed_count(command: Dict, raw_text: str, reader=None) -> Optional[int]:
        """S14E-X141: the count the PLAYER's typed line names, read by `reader`
        (default: the buildings' reader) -- None for the AI's command (it
        carries `_acting_nation` and no typed text) and when none is named."""
        if (command or {}).get("_acting_nation"):
            return None
        from backend.commands.naval_executor import building_count_in
        typed = (raw_text or (command or {}).get("raw_command")
                 or (command or {}).get("raw_input") or "")
        return (reader or building_count_in)(typed)

    @staticmethod
    def _unread_count_clause(command: Dict, raw_text: str, what: str,
                             reader=None) -> str:
        """S14E-X71 (the class of S14E-33): "build TWO depots in Paris" raises
        ONE and the reply was silent about the other. The player's own typed
        line (never the AI's: its command carries `_acting_nation` and no
        typed text) is read with the ships' count reader, and a count above one
        is said not to be read -- "; one building at a time per province -- the
        two is not read". "" when no count above one is named. PURE.
        S14E-X141: `reader` picks the noun set (the levy's, for "recruit two
        infantry"); the buildings' is the default."""
        named = EconomyExecutor._typed_count(command, raw_text, reader)
        if not named or named < 2:
            return ""
        word = str(named) if named > 10 else ["", "one", "two", "three", "four", "five",
                                              "six", "seven", "eight", "nine", "ten"][named]
        return f"; one {what} — the {word} is not read"

    def _execute_build(self, command: Dict, game_state: Dict,
                       raw_text: str = "") -> Dict:
        """Build a building at a region. Costs admin AP + gold.

        Phase 6.2.E: supply_depot (300g/2t), fortification (400g/3t), training_ground (250g/2t).
        Phase 6 Fog: watchtower (250g/2t) — dedicated field, bypasses slot system.
        """
        from backend.models.region import BUILDING_TYPES, unknown_work_line

        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state available"}

        region_name = command.get("target")
        building_type = command.get("building_type") or self._extract_building_type(command)

        if not region_name:
            return {"success": False,
                    "message": ("Specify a region. Example: 'build supply "
                                f"depot at {example_region(world)}'")}

        # CRT-2 / CQ-29: read before the watchtower branch, which is handed
        # the name as typed (see "a named province is never replaced").
        if (world.get_region(region_name) is None):
            return self._reread_named_province(
                command, world, region_name, raw_text,
                lambda cmd: self._execute_build(
                    cmd, game_state, raw_text=raw_text))

        # ════════════════════════════════════════════════════════════
        # WATCHTOWER: Dedicated field, bypasses slot system (Phase 6 Fog - Session 35)
        # Every region type can have exactly one watchtower.
        # ════════════════════════════════════════════════════════════
        if building_type == "watchtower":
            built = self._execute_build_watchtower(command, game_state, region_name)
            if built.get("success"):
                # S14E-X71: "build two watchtowers" raises one.
                built["message"] += self._unread_count_clause(
                    command, raw_text, "watchtower to a province")
            return built

        if not building_type or building_type not in BUILDING_TYPES:
            return {
                "success": False,
                # Row FUN, S16: it listed the machine's names
                # ("supply_depot, …, naval_yard"); the works, in words.
                "message": unknown_work_line(),
            }

        region = world.get_region(region_name)
        if not region:
            return {"success": False, "message": f"Unknown region: {region_name}"}

        # Determine acting nation: from _acting_nation (AI), marshal, or player default
        build_acting_nation = command.get("_acting_nation") or world.player_nation
        if not command.get("_acting_nation"):
            build_marshal_name = command.get("marshal")
            if build_marshal_name:
                build_marshal_obj = world.get_marshal(build_marshal_name)
                if build_marshal_obj:
                    build_acting_nation = build_marshal_obj.nation
        # CA9-F10: the eight preconditions live in ONE predicate
        # (`region.can_build`) so the `supply_strain` briefing can consult
        # the same gate instead of modelling two of them. Every refusal
        # string below is produced there, verbatim.
        from backend.models.region import can_build
        ok, refusal, _remedy = can_build(
            world, region, building_type, build_acting_nation)
        if not ok:
            return {"success": False, "message": refusal}

        btype_info = BUILDING_TYPES[building_type]
        gold_cost = btype_info["gold_cost"]
        build_treasury = world.nation_gold.get(build_acting_nation, 0)

        # Start construction
        region.building_under_construction = {
            "type": building_type,
            "turns_remaining": btype_info["build_time"]
        }
        world.nation_gold[build_acting_nation] = int(build_treasury - gold_cost)
        world.record_gold_spent(build_acting_nation, gold_cost)

        display_name = building_type.replace('_', ' ').title()

        # Log building_started event
        world.log_event({
            "type": "building_started",
            "region": region_name,
            "building": building_type,
            "nation": build_acting_nation,
        })

        return {
            "success": True,
            "message": (f"Construction started: {display_name} in {region_name} ({btype_info['build_time']} turns, {gold_cost} gold)"
                        # S14E-X71: a count above one in the typed line is not read.
                        + self._unread_count_clause(
                            command, raw_text, "building at a time per province")),
            "events": [{
                "type": "build_started",
                "region": region_name,
                "building": building_type,
                "gold_cost": int(gold_cost),
                "turns": btype_info["build_time"],
            }],
            "new_state": game_state
        }

    def _execute_build_watchtower(self, command: Dict, game_state: Dict, region_name: str) -> Dict:
        """Build a watchtower at a region. Dedicated field, bypasses slot system.

        Phase 6 Fog of War - Session 35:
        - Cost: 250 gold, 2 turns construction
        - No slot required — every region type can have one
        - Provides PARTIAL visibility on all adjacent regions when active
        """
        world: WorldState = game_state.get("world")

        region = world.get_region(region_name)
        if not region:
            return {"success": False, "message": f"Unknown region: {region_name}"}

        # Determine acting nation
        build_acting_nation = command.get("_acting_nation") or world.player_nation
        if not command.get("_acting_nation"):
            build_marshal_name = command.get("marshal")
            if build_marshal_name:
                build_marshal_obj = world.get_marshal(build_marshal_name)
                if build_marshal_obj:
                    build_acting_nation = build_marshal_obj.nation

        # Row FUN, FUN-6 (S16-18): the gates are ONE function, which the line
        # under the command box reads too (`watchtower_refusal`).
        refusal = watchtower_refusal(world, region, build_acting_nation)
        if refusal:
            return {"success": False, "message": refusal}
        build_treasury = world.nation_gold.get(build_acting_nation, 0)

        # Start construction
        region.watchtower = "under_construction"
        region.watchtower_turns_remaining = self.WATCHTOWER_BUILD_TIME
        world.nation_gold[build_acting_nation] = int(build_treasury - self.WATCHTOWER_GOLD_COST)
        world.record_gold_spent(build_acting_nation, self.WATCHTOWER_GOLD_COST)

        # Log event
        world.log_event({
            "type": "building_started",
            "region": region_name,
            "building": "watchtower",
            "nation": build_acting_nation,
        })

        return {
            "success": True,
            "message": f"Construction started: Watchtower in {region_name} ({self.WATCHTOWER_BUILD_TIME} turns, {self.WATCHTOWER_GOLD_COST} gold)",
            "events": [{
                "type": "build_started",
                "region": region_name,
                "building": "watchtower",
                "gold_cost": int(self.WATCHTOWER_GOLD_COST),
                "turns": self.WATCHTOWER_BUILD_TIME,
            }],
            "new_state": game_state
        }

    def _execute_repair(self, command: Dict, game_state: Dict,
                        raw_text: str = "") -> Dict:
        """Repair war damage or a damaged building. Costs admin AP + 150 gold.

        Phase 6.2.E: 1 admin AP + 150 gold.
        - No building_type: repair war damage (-0.15)
        - With building_type: repair that building (damaged -> functional)
        """
        # WO slice 8: promoted to the class so the repair chip quotes it.
        REPAIR_COST = self.REPAIR_COST

        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state available"}

        region_name = command.get("target")
        if not region_name:
            return {"success": False,
                    "message": ("Specify a region. Example: "
                                f"'repair {example_region(world)}'")}

        # CRT-2 / CQ-29 (see "a named province is never replaced").
        if (world.get_region(region_name) is None):
            return self._reread_named_province(
                command, world, region_name, raw_text,
                lambda cmd: self._execute_repair(
                    cmd, game_state, raw_text=raw_text))

        region = world.get_region(region_name)
        if not region:
            return {"success": False, "message": f"Unknown region: {region_name}"}

        # Determine acting nation: from _acting_nation (AI), marshal, or player default
        repair_acting_nation = command.get("_acting_nation") or world.player_nation
        if not command.get("_acting_nation"):
            repair_marshal_name = command.get("marshal")
            if repair_marshal_name:
                repair_marshal_obj = world.get_marshal(repair_marshal_name)
                if repair_marshal_obj:
                    repair_acting_nation = repair_marshal_obj.nation

        repair_treasury = world.nation_gold.get(repair_acting_nation, 0)

        # Check if repairing a building or war damage
        building_type = command.get("building_type") or self._extract_building_type(command)

        # ══════════════════════════════════════════════════════════════
        # WO slice 8 in-game pass [V-2]: the region panel's Repair chip
        # sends "repair buildings in <region>" — the U6 stem — and NO
        # keyword in `_extract_building_type` matches the bare plural, so
        # the order fell straight through to the WAR-DAMAGE arm below.
        # The chip renders when a BUILDING (or the watchtower) is
        # damaged, so the ordinary case is a province with a ruined work
        # and no war damage at all: the player pressed a chip reading
        # "restore damaged works" and was answered "No war damage to
        # repair in Paris". Slice 8 made that promise louder (it added
        # the price and "— and their upkeep"), so it is this slice's to
        # close.
        #
        # Scoped to the EXPLICIT plural: a bare "repair Lyon" keeps its
        # war-damage meaning exactly as before. First damaged work in
        # build order, then the watchtower — the same order the panel
        # lists them in.
        # ══════════════════════════════════════════════════════════════
        building_type = repair_work(region, building_type, command.get("raw_command") or "")

        # Row FUN, FUN-6 (S16-18's sweep): every gate is ONE function — our
        # soil, the gold (against the ONE chest, S14E-X196 / S14E-D19), then
        # something damaged to mend — which the line under the command box
        # reads too. The refusals below it are kept as the work's own record.
        refusal = repair_refusal(world, region, repair_acting_nation, building_type)
        if refusal:
            return {"success": False, "message": refusal}

        if building_type:
            # Watchtower repair (Phase 6 Fog - Session 35): dedicated field, not in buildings list
            if building_type == "watchtower":
                wt = getattr(region, 'watchtower', 'none')
                if wt != "damaged":
                    return {"success": False, "message": f"No damaged watchtower in {region_name}"}
                region.watchtower = "under_construction"
                region.watchtower_turns_remaining = 2  # Same as build time
                world.nation_gold[repair_acting_nation] = int(repair_treasury - REPAIR_COST)
                world.record_gold_spent(repair_acting_nation, REPAIR_COST)
                return {
                    "success": True,
                    "message": (f"Watchtower repair started in {region_name} (2 turns, {REPAIR_COST} gold)"
                                # S14E-X183: "repair two forts" repairs one.
                                + self._unread_count_clause(command, raw_text, "repair per order")),
                    "events": [{"type": "repair_building", "region": region_name, "building": "watchtower"}],
                    "new_state": game_state
                }

            # Find the damaged building
            for b in region.buildings:
                if b["type"] == building_type and b.get("damaged", False):
                    b["damaged"] = False
                    world.nation_gold[repair_acting_nation] = int(repair_treasury - REPAIR_COST)
                    world.record_gold_spent(repair_acting_nation, REPAIR_COST)
                    return {
                        "success": True,
                        "message": (f"Repaired {building_type.replace('_', ' ').title()} in {region_name} ({REPAIR_COST} gold)"
                                    + self._unread_count_clause(command, raw_text, "repair per order")),
                        "events": [{"type": "repair_building", "region": region_name, "building": building_type}],
                        "new_state": game_state
                    }
            return {"success": False, "message": f"No damaged {building_type.replace('_', ' ')} in {region_name}"}

        # Repair war damage
        if region.war_damage <= 0:
            return {"success": False, "message": f"No war damage to repair in {region_name}"}

        region.recover_war_damage(self.WAR_DAMAGE_REPAIR_FRACTION)
        world.nation_gold[repair_acting_nation] = int(repair_treasury - REPAIR_COST)
        world.record_gold_spent(repair_acting_nation, REPAIR_COST)
        return {
            "success": True,
            "message": (f"War damage repaired in {region_name} ({REPAIR_COST} gold). War damage: {region.war_damage:.0%}"
                        + self._unread_count_clause(command, raw_text, "repair per order")),
            "events": [{"type": "repair_war_damage", "region": region_name, "remaining_damage": int(region.war_damage * 100)}],
            "new_state": game_state
        }


# ════════════════════════════════════════════════════════════════════
# "THE LEVY IS OPEN" — the establishment as a first-class number
# (econ spec review, `docs/audits/ECON_SPEC_REVIEW_2026_08_04.md` §6)
# ════════════════════════════════════════════════════════════════════
# The played campaign's central finding: ⊕ France boots **+59,000 over**
# its own force limit, so the first ten turns teach that recruitment is
# forbidden; by turn 12 it was UNDER the limit with a full pool, and
# nothing ever said the gate had re-opened. The engine computed every
# figure and told the player none of them — the ledger rendered the force
# limit ONLY inside `if over_limit_surcharge > 0`, i.e. exactly when the
# gate was shut, and hid it the moment it opened.
#
# This is the single source every surface reads. No new serialized field:
# all of it is derived from figures that already existed.

# The pricing vehicle. `_calculate_recruit_cost` touches no instance state
# beyond class constants, so one throwaway sub-executor prices the levy
# without standing up a whole CommandExecutor (which prints, and which
# world_state cannot import at module scope anyway).
_LEVY_PRICER: Optional['EconomyExecutor'] = None


def _levy_pricer() -> 'EconomyExecutor':
    global _LEVY_PRICER
    if _LEVY_PRICER is None:
        _LEVY_PRICER = EconomyExecutor(None)
    return _LEVY_PRICER


def drill_advice_or_reason(world, marshal, open_words: str) -> str:
    """S14G-X142 / X30.3 (Pre-Deploy S14h part 2, October 26, 2026): the
    receipt's "consider drilling before battle" / "Drill them before you
    march" were built without `tactical_executor.drill_refusal` - a corps one
    province from the enemy, fortified or in retreat recovery was told to
    drill. Reads the predicate as `dispatch._drill_advice_tail` does (its
    `_drill_closed_reason`: the stance/fortify/enemy gates, a broken or
    recovering corps) and returns `open_words` only where the drill would
    begin; else the reason, in the dawn line's voice with its first letter
    lowered to follow the dash ("drill is closed: Mack stands here."), or
    "he is drilling already." for a corps at it."""
    if marshal is None:
        return open_words
    if getattr(marshal, "drilling", False) or getattr(marshal, "drilling_locked", False):
        return "he is drilling already."
    try:
        from backend.game_logic.dispatch import _drill_closed_reason
        closed = _drill_closed_reason(world, marshal)
    except Exception as exc:
        report(exc, "economy_executor.drill_advice_or_reason: dispatch._drill_closed_reason")
        return open_words
    if not closed:
        return open_words
    return closed[0].lower() + closed[1:]


def _levy_capital_quote(world, nation: str, capital, recipient) -> dict:
    """S14G-M4: the capital's infantry levy as `recruit_quote` reads it - ints
    and the recipient's name only (this rides the ledger payload to Godot).
    `{}` when there is no recipient in reach or the quote cannot be read;
    `ok` False (with the reason's kind) when the order would be refused - the
    headline then falls back to the ordinance's own figures."""
    if not capital or not recipient or nation != world.player_nation:
        return {}
    try:
        quote = recruit_quote(world, capital, "infantry", nation)
    except Exception as exc:
        report(exc, "economy_executor._levy_capital_quote: recruit_quote")
        return {}
    return {"ok": bool(quote.get("ok")), "kind": str(quote.get("kind") or ""),
            "amount": int(quote.get("amount") or 0),
            "price": int(quote.get("price") or 0),
            "recipient": str(quote.get("recipient") or ""),
            "distance": int(quote.get("distance") or 0),
            "field_capped": bool(quote.get("field_capped"))}


def get_levy_status(world, nation: str = None) -> dict:
    """Establishment headroom, the live infantry price, and the pool.

    Returns int-only fields (GR2). `force_limit` 0 means "no limit" — the
    legacy world — and every consumer must treat that as "do not render",
    exactly as the existing ledger sentinel does.
    """
    nation = nation or world.player_nation
    limit = world.get_force_limit(nation) or 0
    upkeep = world.calculate_turn_upkeep(nation)
    total = int(upkeep.get("total_strength", 0))
    pool = int(world.manpower_pools.get(nation, {}).get("infantry", 0))

    price = 0
    capital = world.get_nation_capital(nation)
    region = world.get_region(capital) if capital else None
    if region is not None:
        price = int(_levy_pricer()._calculate_recruit_cost(
            region, world, base_cost=INFANTRY_RECRUIT_GOLD_COST_BASE,
            nation=nation, arm="infantry"))

    headroom = max(0, limit - total) if limit else 0
    # ══════════════════════════════════════════════════════════════════
    # PT-H4: the gate must include the executor's DECISIVE gate.
    #
    # `open` checked headroom and pool and never asked the question
    # `_execute_recruit` asks FIRST: is there a marshal who can reach the
    # depot? `find_nearest_marshal_to_region` filters on strength >= 1000
    # AND `distance > movement_range` — infantry range is 1 — so in the
    # state a Napoleonic campaign is normally in, every marshal in Germany
    # or Italy, the answer is no.
    #
    # This is CA8-11's own measured failure: the headline advertised
    # "10,000 foot cost 450 gold at Paris" and `recruit 10000 infantry at
    # Paris` answered "No marshal is available…". The base template was
    # fixed to name the condition; the PREDICATE never was, so the
    # headline still fired.
    # ══════════════════════════════════════════════════════════════════
    # `find_nearest_marshal_to_region` takes the REGION only and is
    # player-scoped, so the recipient term applies to the player's own
    # levy — which is the only levy this status renders.
    recipient = None
    if capital and nation == world.player_nation:
        recipient = world.find_nearest_marshal_to_region(capital, for_levy=True)
    is_open = bool(limit and headroom >= INFANTRY_RECRUIT_AMOUNT
                   and pool >= INFANTRY_RECRUIT_AMOUNT
                   and recipient)
    status = {
        "recipient_in_range": bool(recipient),
        # S14G-M4 (Pre-Deploy S14h part 2, October 26, 2026): WHO would raise
        # the capital's levy and how far he stands from it - "24,382 men
        # waiting at Paris - nobody has gone to collect them" named the
        # headroom as men and said nobody had come while `open` already
        # required a recipient. "" / 0 with none in reach.
        "recipient_name": str(recipient[0].name) if recipient else "",
        "recipient_distance": int(recipient[1]) if recipient else 0,
        "force_limit": int(limit),
        "army_strength": int(total),
        # Positive only on ONE side each — the two are never both non-zero,
        # so a renderer can branch on whichever it finds.
        "headroom": int(headroom),
        "over_by": int(max(0, total - limit)) if limit else 0,
        # CN-3 rider 4: the price multiplier the ordinance lays on every
        # levy — the same (1 + overage) `_calculate_recruit_cost` applies —
        # so the panel can SAY it instead of a warning with no verb.
        "ordinance_mult_pct": (int(round((1.0 + (total - limit) / limit) * 100))
                               if limit and total > limit else 100),
        "infantry_price": int(price),
        "infantry_amount": int(INFANTRY_RECRUIT_AMOUNT),
        "infantry_pool": int(pool),
        # The gate is OPEN when there is room under the ordinance AND the
        # depots can actually fill it. Both halves matter: the played
        # campaign had headroom from turn 12 and a full pool, and was told
        # about neither.
        "open": is_open,
        # ══════════════════════════════════════════════════════════════════
        # IQ-1 IQ1-3D rider 1: THE SUBSTITUTE MARKET STATES ITS TERMS.
        #
        # §0.5-7's lesson, applied to the verb that lesson was about. Until
        # IQ1-2 `purchase_levy` had ZERO mentions on any unprompted surface;
        # the help text closed that, and this closes the rest — the ledger,
        # the map summary and the region panel all read THIS dict, so one
        # sub-dict reaches every one of them from a single source rather than
        # three renderers each deciding what the market costs.
        #
        # `ceiling` is the establishment past which no substitute may be
        # bought; `room` is what is left under it, which is what makes this a
        # REPLACEMENT market. `price` is the batch price AT THE CAPITAL, the
        # same convention `infantry_price` already uses on the row above, and
        # `alarm` states the IQ1-3C multiplier so a player can see WHY the
        # price moved without reading the threat number.
        # ══════════════════════════════════════════════════════════════════
        "substitutes": ({
            "price": int(_levy_pricer()._calculate_recruit_cost(
                region, world, base_cost=levy_substitute_price(world, nation),
                nation=nation, draft=False)) if region is not None else 0,
            "amount": int(INFANTRY_RECRUIT_AMOUNT),
            "max_batches": int(LEVY_MAX_BATCH),
            "ceiling": int(levy_purchase_ceiling(world, nation)),
            "room": int(max(0, levy_purchase_ceiling(world, nation) - total)),
            # GR2: ints to Godot — the existing `test_no_floats_in_ledger`
            # caught the first cut publishing the raw multiplier as a float.
            # The premium in PERCENTAGE POINTS is the same fact, is exactly
            # `max(0, threat - anchor)` by construction, and reads better in
            # copy ("+15% while Europe is alarmed") than a bare ×1.15.
            "alarm_premium_pct": int(round(
                (levy_alarm_multiplier(world, nation) - 1.0) * 100)),
            "arrival_morale": int(LEVY_MORALE_BASE),
            "open": bool(levy_purchase_ceiling(world, nation) - total
                         >= AI_CORPS_REGEN_CAP),
        }),
    }
    # IQ-2: the depot's own gates (the levy reads the depot gate). Europe
    # only — `force_limit` 0 is the legacy "do not render" sentinel, and its
    # dict stays byte-identical.
    if limit:
        gate = (recruit_location_gate(region, nation) if region is not None
                else RECRUIT_GATE_NOT_CONTROLLED)
        status["open"] = bool(is_open and gate is None)
        status["capital_held"] = bool(region is not None and region.controller == nation)
        # S14G-M4: and the order the headline names, as the executor would
        # take it - the capital's own quote (`recruit_quote`, the figures the
        # reply charges: the men after the field cap, the gold), so the
        # briefing quotes the levy it advertises and not the ordinance's
        # 10,000 at the base price. Player only (the recipient search is).
        status["capital_quote"] = _levy_capital_quote(world, nation, capital, recipient)
        # S14G-X163: and the figures every surface that reads this status
        # prints as the levy - the Strategic Ledger's "The depots are open: N
        # foot for Pg" (strategic_ledger.gd), the dispatch, the counsel - are
        # the order's own where the executor would take it. The ordinance's
        # headline price (`_calculate_recruit_cost` with no corps) omitted the
        # war term the order charges: the ledger advertised 450g beside the
        # 518g the same "recruit infantry in Paris" cost. Unchanged (the
        # headline's own figures) where the order would be refused.
        _cq = status["capital_quote"]
        if _cq.get("ok"):
            status["infantry_price"] = int(_cq["price"])
            status["infantry_amount"] = int(_cq["amount"])
        reason = ""
        if gate is not None:
            reason = depot_closed_reason(world, capital or "the capital", region, gate)
        elif not status["open"] and not recipient:
            # IQ-2 review round: ONLY the gates the executor enforces on the
            # default capital path are named — the depot (above) and a
            # missing recipient. The pool / ordinance / headroom terms are the
            # headline's own "worth announcing" bar, not refusals: measured,
            # "The infantry pool holds 0" beside a CAVALRY levy the executor
            # granted, and "59,000 over the ordinance" beside a levy it priced
            # and granted (the force limit prices the overage, it never
            # refuses). The Establishment line already shows over/under.
            reason = (f"No corps stands within reach of the depot at "
                      f"{capital} to receive the recruits.")
        status["closed_reason"] = reason
    # The levy names its recipient's arm: the recipient decides the arm the executor
    # levies (`_execute_recruit`'s own artillery → cavalry → infantry order),
    # and this status describes foot. A cavalry or artillery recipient is not
    # the levy on offer, so the status does not call it open.
    if limit and recipient:
        _rm = recipient[0]
        _arm_word = (("artillery", "guns") if getattr(_rm, "artillery", False)
                     else ("cavalry", "horse") if getattr(_rm, "cavalry", False)
                     else None)
        if _arm_word is not None:
            status["open"] = False
            if "closed_reason" in status and not status["closed_reason"]:
                from backend.display_names import humanize_entity_name
                status["closed_reason"] = (
                    f"The corps nearest the depot at {capital} is "
                    f"{humanize_entity_name(_rm.name)}'s {_arm_word[0]} — a levy "
                    f"there raises {_arm_word[1]}, not foot.")
    return status
