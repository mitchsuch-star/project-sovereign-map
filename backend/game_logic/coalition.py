"""
Coalition System — Phase 8 Session 7 (COALITION_SPEC v1.1)

The coalition system creates the core Napoleonic strategic puzzle: the better
you play, the harder Europe pushes back. Threat accumulates from aggressive
actions, triggers brewing warnings, and eventually causes multi-nation
coalition wars.

All coalition logic lives in this file. Functions are called from:
  - executor.py (after battles, captures, vassalization → add_threat)
  - world_state.py advance_turn (process_coalition_turn)
  - diplomacy.py (acceptance formula → get_coalition_loyalty_penalty)
  - enemy_ai.py (convergence bias, friction, is_coalition_member)
"""

import contextlib
from typing import Any, Dict, List, Optional, Tuple

from backend.display_names import plural as _plural  # LV-9 (row EP F2)

from backend.notifications import (
    create_notification, NotificationPriority,
    COALITION_THREAT_TENSION, COALITION_MURMURS, COALITION_BREWING,
    COALITION_DECLARED, COALITION_MEMBER_PEACED, COALITION_DISSOLVED,
    COALITION_COOLDOWN_ENDED, BALANCE_OF_EUROPE_SHIFTED,
)
from backend.game_logic.commitments_routing import (
    commitments_label,
    commitments_notice_details,
    format_commitments_notice,
)
from backend.errors import report

# ════════════════════════════════════════════════════════════════
# CONSTANTS
# ════════════════════════════════════════════════════════════════

PEACEFUL_STATES = ("PEACE", "NON_AGGRESSION", "OPEN_BORDERS",
                   "DEFENSIVE_ALLIANCE", "ALLIANCE")

# Threat thresholds (§3a)
THREAT_CALM_MAX = 29
THREAT_TENSION_MIN = 30
THREAT_MURMURS_MIN = 40
THREAT_BREWING_MIN = 60
THREAT_INSTANT_MIN = 80
THREAT_OVERRIDE_COOLDOWN_MIN = 90

# The alarm a province annexed at a treaty adds to the annexing court's slot
# (§2a) — ONE rate: both ratifiers and the paid compensation charge it, and
# PC-R7 (ii) part 2 prices a declared article in it (`declared_goals`).
TREATY_ANNEX_ALARM_PER_PROVINCE = 8

# Brewing cancellation floor (§3c momentum rule)
BREWING_CANCEL_THRESHOLD = 40

# Coalition dissolution threat floor (§7a)
DISSOLUTION_THREAT_THRESHOLD = 20

# Post-dissolution cooldown (§7c)
COALITION_COOLDOWN_TURNS = 5

# IQ-3 "The League Is Spent" (Sept 14, 2026). Measured on commanded_full40
# --diplomacy accept: a coalition dissolved for insufficient_members at
# France alarm 90-94, its 5-turn cooldown was CANCELLED by the >=90
# override, and the minor courts formed the next league on the very next
# tick — six to eight coalitions in forty turns, a major/minor alternation
# every four. The alarm never fell because a peace that breaks a league
# changed no threat.
# Now it does: a TREATY that dissolves the league spends Europe's alarm, so
# the next coalition must be earned by a fresh act of the target's (a
# declaration, a conquest) that carries the alarm back to the 60 gate.
# Derived — it reads and writes only the existing `threat_by_target` slot
# through `reduce_threat`; no timer, no new serialized field.
# ⚠ FOR USER CONFIRMATION (in-band). Structural invariant, pinned:
# 100 // LEAGUE_SPENT_DIVISOR < THREAT_BREWING_MIN, so the tick after a
# spend can neither brew nor fire the >=90 cooldown override on its own.
LEAGUE_SPENT_DIVISOR = 2
# The treaty's own alarm is never forgiven by the peace that carries it:
# a settlement adds its annexation / vassalization alarm BEFORE its pair
# transitions eject the members, so without this exemption a dissolving
# peace would make conquest-by-treaty half free.
LEAGUE_SPEND_EXEMPT_SOURCES = (
    "treaty_annex", "treaty_vassalization", "conquest_vassalization",
    "forced_alliance",
    "continental_system",  # the Tilsit clause: kept whole, like the forced alliance
)
# IQ-3 rider: Talleyrand's declare-war objection read only `threat > 50`,
# so after a spend (alarm 41-48) he fell silent exactly when a declaration
# would bring on the next coalition. He now reads the projection too
# (`declaration_would_gather_a_league`).

# ── SR-G7 / PB-D1 "THE ARMED PEACE" (Score Finish Step 3, October 2, 2026;
# gate record SCORE_FINISH_SPEC.md §6.2, RULED September 28, 2026) ──
# The long peace ended by machinery. Measured on the three commanded arms:
# the general peace spends the league (95→47 …), after which only hegemony
# (+1) and the agenda grudge run against decay (−3) and the alarm falls to 0
# by turns 36–38 while Britain, Russia and Austria all QUALIFY for a league
# from turns 15–20 on — the league is loaded, only the alarm is missing, and
# no AI road reaches a quiet France. The drafted "≥ 40% of the map" never
# fires (France holds 21–25%). The ruling: a WATCH line below the brewing
# gate, and a visible armed-peace FUSE.
#   The predicate (all four): the hegemon leads the largest bloc at ≥ 1/3 of
#   Europe's power (the band the code already names "anti-decay"); no
#   league is active or brewing against it; some court is left to alarm;
#   the Congress is not sitting (the player's hegemony only).
#   Quiet turns: the current turn minus the court's last battle
#   (`last_battle_turn_of`: the world's `last_battle_turn_by_nation` store and
#   its standing marshals' stamps, S14E-35) — any battle by the hegemon
#   restarts the count, and no marshal's leaving takes it back.
#   The watch (45, in-band 40–50): while the predicate holds, decay stops at
#   45; below 45 decay does not run at all, so hegemony lifts a spent alarm
#   back up. The fuse (16 quiet turns, in-band 12–20, never shorter than the
#   12-turn title clock): after it, the alarm rises +3 a turn (source
#   `armed_peace`) until it reaches the brewing gate, where it holds; the
#   existing brewing countdown and `qualifies_for_coalition` do the rest.
# Written on THE HEGEMON (D3's frame, GR5): a non-player hegemon's slot is
# watched the same way. Zero new serialized fields; one roster pass (GR8).
# ONE reading (`armed_peace_reading`) feeds the tick, the RS-16 forecast, the
# Balance-of-Europe rows, the war room and the dispatch beat. False = the
# alarm decays to 0 at a long peace, byte for byte (the flip arm of
# tools/_step3_series_arms.py).
THE_ARMED_PEACE = True
ARMED_PEACE_WATCH = 45
ARMED_PEACE_FUSE_TURNS = 20
ARMED_PEACE_RISE = 3
ARMED_PEACE_SHARE_FLOOR = 0.33
# SF7-X45 (Score Finish Step 7b, found building the league's forecast): the
# alarm forecast reads the clock the tick runs on — one turn ahead. False =
# the pre-fix forecast byte for byte. Display only: no AI reads it.
THE_FORECAST_READS_THE_TICKS_CLOCK = True

# Brewing countdown (§3c)
BREWING_COUNTDOWN = 3


def brewing_notice_title(turns: int, waits_on_paris: bool = False) -> str:
    """The brewing card's title — SF-RR7: a league the Congress holds says so
    instead of counting down to a declaration it cannot make."""
    if waits_on_paris:
        return "Coalition Brewing — it waits on Paris"
    return f"Coalition Brewing — {_plural(int(turns), 'turn')}"


def brewing_notice_body(qualifying: List[str], turns: int,
                        waits_on_paris: bool = False) -> str:
    """The brewing card's body (the countdown, or SF-RR7's hold named)."""
    head = f"Nations consulting: {', '.join(qualifying)}. "
    if waits_on_paris:
        return (head + "They wait on Paris: no league declares while the Congress "
                "sits — a signed peace dismisses them; a Congress that fails lets "
                "them declare the turn after.")
    return head + f"{int(turns)} turns until declaration."


# Decay cap (§2b)
DECAY_CAP = 3

# War exhaustion caps
WAR_EXHAUSTION_MAX = 200
WAR_EXHAUSTION_BATTLE_CAP = 20

# Coalition loyalty penalty base (§6a)
COALITION_LOYALTY_BASE = -15

# Coalition ordinal names. PR-2: the map stopped at seven, and a board that
# churns coalitions reaches eight — measured, "The 8th Austria Coalition".
_ORDINALS = {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth",
             6: "Sixth", 7: "Seventh", 8: "Eighth", 9: "Ninth", 10: "Tenth",
             11: "Eleventh", 12: "Twelfth"}

def coalition_ordinal(count: int) -> str:
    """The word, or a correctly-suffixed numeral past the authored map.

    PR-2d (review round, September 12 2026): the fallback was a bare
    `f"{n}th"`, which gives "21th", "22th", "23th". A numeral beyond the
    authored words is acceptable; a WRONG numeral is not.
    """
    n = int(count or 0)
    word = _ORDINALS.get(n)
    if word:
        return word
    if 11 <= (n % 100) <= 13:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }".replace(" ", "")


# PR-2 (playtest re-score, September 12 2026). COALITION_SPEC §3f
# authors "The Coalition of [Leader Nation]" rendered as the ADJECTIVE —
# "The British Coalition", "The Second Austrian Coalition" — and the code
# interpolated the raw tag instead: measured across nine 40-turn boards,
# "The Fourth Russia Coalition", "The Seventh Austria Coalition". The name
# now takes the adjective (`form_coalition`, step 5).

# ── PR-1 "The Peace That Never Was" (playtest re-score, September 12 2026) ──
# `qualifies_for_coalition` asked three questions — relation < -10, not a
# vassal, not already at war — and none of them was "did this court sign a
# peace with the target yesterday". Measured on the COMMANDED arm
# (`commanded_full40.json`, seed historical, `--diplomacy accept`): on turn 4
# France ratifies Britain's settlement, seven pairs go WAR -> PEACE and
# Britain pays a 1,358-gold indemnity; in that same `end turn`
# `process_coalition_turn` -> `form_coalition` re-enrols all eight courts —
# Britain, Austria and Russia among them — and `declare_war`s for every one.
# The peace France signed lasted zero turns, and the cycle repeated until the
# board reached a SEVENTH coalition in forty turns.
#
# The world already knows: at the moment `form_coalition` runs, the war
# instance carries `ended_turn = 4` and `participant_meta[nation]["side"]`,
# so the gate is DERIVED — no new serialized field, no new write. A court
# whose war with the target ended inside the floor is not enrolled as a NEW
# belligerent; it may still be counted by the `already_at_war` arm, the
# coalition still forms around whoever IS free to fight, threat keeps
# accruing, and the court joins the next one once the floor lapses. That is
# Pressburg: a peace buys time, not immunity.

# SFR-DR1 "The league marches on what it declared" (ruled October 5, 2026 by
# the user's delegate — `docs/SCORE_FINISH_SPEC.md` §6.7; probe memo
# `docs/audits/ECONOMY_AUDIT_2026_10_05.md` §9). The league declared and
# rarely struck because its first declarer's OFFENSIVE cascade swept the other
# members into the war against France alone, leaving them at peace with
# France's allies behind closed frontiers. Each member now declares in its own
# right (the player's own road, GR5). The rider: a court whose declaration
# fails is not listed as a member. False = the shipped cascade / membership.
THE_LEAGUE_DECLARES_IN_ITS_OWN_RIGHT = True
A_FAILED_DECLARATION_IS_NOT_A_MEMBER = True

# EA-19 "A truce binds the league" (the economy gate, October 5, 2026 —
# `docs/SCORE_FINISH_SPEC.md` §6.8; `docs/BUG_FIXES.md` EA-19). The coalition
# gate asked only whether a court was at WAR with the target, while the
# declaration it would make refuses a pair the truce cooldown binds (R99) —
# so the forecast, the morning's beat and THE NEXT LEAGUE named a court in a
# truce with us as free to join (measured: CMD-M turn 12, "Austria and
# Prussia would now join a league against us"). A court the declaration
# would refuse no longer qualifies; the forecast gives it its own `truce`
# status. Riders found tracing it: a standing league enrols nobody new, so a
# newly free court's line no longer promises "She will march" into it; and a
# league whose declarations failed down to one court is no league.
# False = the shipped gate / copy / formation.
A_TRUCE_BINDS_THE_LEAGUE = True
A_STANDING_LEAGUE_IS_NOT_REOPENED = True
A_LEAGUE_NEEDS_TWO_MEMBERS = True

# ⚠ FOR USER CONFIRMATION — a balance-relevant number with no prior blessing.
# 5 is the CONSERVATIVE choice: it matches `armistice_cooldowns`'s own 5
# (`world_state.py`, R5b) and is the smallest value that removes the
# same-turn annulment. The natural larger candidate is the 8 that
# `settlement_third_party.PAIR_EXIT_TRUCE_FLOOR_TURNS` already gives an
# AI-vs-AI pair exit — a peace the PLAYER negotiates is arguably owed at
# least as much. In-band tunable.
FRESH_PEACE_FLOOR_TURNS = 5


# ════════════════════════════════════════════════════════════════
# HELPER: Get all nations from world
# ════════════════════════════════════════════════════════════════

def _get_all_nations(world) -> List[str]:
    """Return all active (non-eliminated) nations. DLF-11."""
    return world.get_active_nations()


def _get_diplo_key(a: str, b: str) -> str:
    """Alphabetically sorted nation pair key."""
    return "|".join(sorted([a, b]))


def _get_relation(world, a: str, b: str) -> int:
    """Get relation between two nations."""
    return world.nation_relations.get(_get_diplo_key(a, b), 0) or 0


def next_war_exhaustion(world, nation: str) -> int:
    """SR-5a (IQ1-5-1): THE per-turn war-exhaustion tick for one nation — the
    value `process_coalition_turn` step 3 will write this advance. Single
    source for the tick itself AND for every forecast that prices the
    Charges of Empire at the rate they will be LEVIED at (the tick runs
    before the income phase inside the advance, so a forecast that read
    today's figure quoted a charge one tick stale — 121 gold a turn at a
    40,000 chest, 277 at 88,556).

    +8 at war (capped at WAR_EXHAUSTION_MAX), −5 at peace (floored at 0).
    The player's row ticks on Europe worlds only (the legacy fixture boots
    at war and its economy is pinned — EC-W2 review finding #1); an AI
    row keys on being at war with ANYONE on Europe, with the player on the
    legacy world (AI-4c, pin 17c).

    PC-R5 — ruling H (the peace report §46, October 16, 2026): the WAR arm
    is +8 plus the clock's NAMED terms (`war_exhaustion_terms`): occupation
    +1 a turn per own home province the enemy holds, subsidy −2 to the
    recipient / +2 to the paymaster while it flows, finance +2 while the
    chest is under one turn of upkeep. The truce arm HOLDS (part 2); the
    peace arm rests −5."""
    current = int((getattr(world, "war_exhaustion", {}) or {}).get(nation, 0) or 0)
    terms = war_exhaustion_terms(world, nation)
    if not terms["ticks"]:
        return current
    if terms["at_war"]:
        return min(current + int(terms["total"]), WAR_EXHAUSTION_MAX)
    if terms["in_truce"] and truce_holds_exhaustion(world, nation):
        return current
    return max(current - 5, 0)


WAR_EXHAUSTION_BASE_AT_WAR = 8        # the +8 clock, kept (ruling H)
WAR_EXHAUSTION_OCCUPATION_PER_PROVINCE = 1
WAR_EXHAUSTION_SUBSIDY_RECIPIENT = -2
WAR_EXHAUSTION_SUBSIDY_PAYMASTER = 2
WAR_EXHAUSTION_FINANCE_SHORT = 2


def _exhaustion_posture(world, nation: str) -> tuple:
    """(ticks, at_war, in_truce) — the arm the court's row is on this
    advance, by the AI-4c / EC-W2 rules `next_war_exhaustion` always read."""
    player = world.player_nation
    europe = getattr(world, "sovereign_map", "legacy") == "europe"
    if nation == player:
        if not europe:
            return (False, False, False)
        return (True, bool(world.get_nations_at_war_with(player)),
                bool(nations_in_truce_with(world, player)))
    if europe:
        return (True, bool(world.get_nations_at_war_with(nation)),
                bool(nations_in_truce_with(world, nation)))
    _state = _get_diplo_state(world, player, nation)
    return (True, _state == "WAR", _state == "ARMISTICE")


def exhaustion_clock_terms(world, nation: str) -> Dict:
    """PC-R5 — ruling H's three named terms for a court AT WAR, as ONE seam
    (the series attribution holds it down: `--seam backend.game_logic.
    coalition:exhaustion_clock_terms=lambda w, n: {"occupation": 0,
    "subsidy": 0, "finance": 0, "held": [], "subsidy_role": ""}`):

      occupation  +1 a turn per own HOME province (`nation_starting_regions`)
                  a court at war with `nation` holds — the defender's ticking
                  already counts them (an invaded Austria wears faster than
                  an untouched Russia);
      subsidy     −2 a turn to the recipient of the paymaster's gold and +2
                  to the paymaster while it flows (`projected_paymaster_subsidy`,
                  the plan `_process_british_subsidy` pays this advance);
      finance     +2 a turn while the chest is under ONE turn of upkeep
                  (`calculate_turn_upkeep`'s total).

    Pure read; every value an int."""
    occupation = 0
    held: List[str] = []
    regions = getattr(world, "regions", {}) or {}
    for region_name in (getattr(world, "nation_starting_regions", {}) or {}).get(nation, []) or []:
        region = regions.get(region_name)
        holder = getattr(region, "controller", None) if region is not None else None
        if holder and holder != nation and world.is_at_war(nation, holder):
            occupation += WAR_EXHAUSTION_OCCUPATION_PER_PROVINCE
            held.append(str(region_name))
    subsidy = 0
    role = ""
    plan = projected_paymaster_subsidy(world)
    if plan is not None:
        if plan.get("recipient") == nation:
            subsidy, role = WAR_EXHAUSTION_SUBSIDY_RECIPIENT, "recipient"
        elif plan.get("payer") == nation:
            subsidy, role = WAR_EXHAUSTION_SUBSIDY_PAYMASTER, "paymaster"
    finance = 0
    try:
        upkeep = int((world.calculate_turn_upkeep(nation) or {}).get("total", 0) or 0)
    except Exception as exc:
        report(exc, "coalition.exhaustion_clock_terms: calculate_turn_upkeep")
        upkeep = 0
    chest = int((getattr(world, "nation_gold", {}) or {}).get(nation, 0) or 0)
    if upkeep > 0 and chest < upkeep:
        finance = WAR_EXHAUSTION_FINANCE_SHORT
    return {"occupation": int(occupation), "subsidy": int(subsidy), "finance": int(finance),
            "held": held, "subsidy_role": role, "upkeep": int(upkeep), "chest": int(chest)}


def war_exhaustion_terms(world, nation: str) -> Dict:
    """PC-R5 — what the clock is made of for `nation` this advance: `base`
    (+8 at war), the three named terms (`exhaustion_clock_terms`), `total`
    (the tick the WAR arm applies; the truce holds, the peace rests −5),
    `at_war` / `in_truce` / `ticks`, the current value and the forecast
    turn the court passes the league's 80 (`forecast_turns`, None when it
    is not wearing). ONE read for the tick, the league gate's clock, the war
    popup and the Request-Terms tooltip (F42: diplomacy carries no fog)."""
    ticks, at_war, in_truce = _exhaustion_posture(world, nation)
    current = int((getattr(world, "war_exhaustion", {}) or {}).get(nation, 0) or 0)
    out: Dict = {"nation": nation, "current": current, "ticks": bool(ticks),
                 "at_war": bool(at_war), "in_truce": bool(in_truce),
                 "base": 0, "occupation": 0, "subsidy": 0, "finance": 0, "total": 0,
                 "held": [], "subsidy_role": "", "forecast_turns": None}
    if not ticks:
        return out
    if at_war:
        extra = exhaustion_clock_terms(world, nation)
        out.update({"base": WAR_EXHAUSTION_BASE_AT_WAR,
                    "occupation": int(extra.get("occupation", 0) or 0),
                    "subsidy": int(extra.get("subsidy", 0) or 0),
                    "finance": int(extra.get("finance", 0) or 0),
                    "held": list(extra.get("held") or []),
                    "subsidy_role": str(extra.get("subsidy_role") or "")})
        out["total"] = int(out["base"] + out["occupation"] + out["subsidy"] + out["finance"])
        # PC-R7 (ii) part 3 (PC-X52): she tires at her OWN line — the league's
        # bond reads it deeper (`ai_diplomacy.break_ranks_lines`).
        from backend.game_logic.ai_diplomacy import break_ranks_lines
        _lines = break_ranks_lines(world, nation)
        line = int(_lines["exhaustion"])
        out["line"], out["bond"] = line, str(_lines["bond"])
        if out["total"] > 0 and current <= line:
            out["forecast_turns"] = int(-(-(line + 1 - current) // out["total"]))
        elif current > line:
            out["forecast_turns"] = 0
    elif in_truce and truce_holds_exhaustion(world, nation):
        out["total"] = 0
    else:
        out["total"] = -5
    return out


def war_exhaustion_rate(world, nation: str) -> int:
    """The live tick a court at war wears at this advance (ruling H) — the
    league gate's clock reads it in place of the +8 constant."""
    terms = war_exhaustion_terms(world, nation)
    return int(terms["total"]) if terms["at_war"] else 0


def war_exhaustion_lines(world, nation: str) -> List[str]:
    """The clock's components in words, for the war popup and the HUD —
    "Britain's exhaustion 45 — wearing +10 a turn: +8 at war, +0 occupation,
    +2 as paymaster; she tires at 80 in about 4 turns." """
    from backend.game_logic.ai_diplomacy import BREAK_RANKS_EXHAUSTION
    from backend.game_logic.formations import formed_display_name
    t = war_exhaustion_terms(world, nation)
    name = formed_display_name(world, nation)
    cur = int(t["current"])
    if not t["ticks"]:
        return [f"{name}'s exhaustion {cur}."]
    if t["in_truce"] and not t["at_war"]:
        return [f"{name}'s exhaustion {cur} — held by the truce (neither wearing nor resting)."]
    if not t["at_war"]:
        return [f"{name}'s exhaustion {cur} — resting −5 a turn at peace."]
    parts = [f"+{t['base']} at war"]
    held = t["held"]
    if t["occupation"]:
        parts.append(f"+{t['occupation']} occupation ({len(held)} home province"
                     f"{'s' if len(held) != 1 else ''} the enemy holds)")
    else:
        parts.append("+0 occupation (no home province held)")
    if t["subsidy_role"] == "recipient":
        parts.append(f"{t['subsidy']:+d} subsidised")
    elif t["subsidy_role"] == "paymaster":
        parts.append(f"+{t['subsidy']} as paymaster")
    if t["finance"]:
        parts.append(f"+{t['finance']} finance (the chest under a turn's upkeep)")
    line = (f"{name}'s exhaustion {cur} — wearing {t['total']:+d} a turn: "
            + ", ".join(parts) + ".")
    fc = t["forecast_turns"]
    # PC-X52: a bonded court tires at the bond's line, and the line says why.
    tires = int(t.get("line") or BREAK_RANKS_EXHAUSTION)
    bound = (f" ({formed_display_name(world, str(t['bond']))}'s bond holds her past "
             f"{BREAK_RANKS_EXHAUSTION})" if t.get("bond") else "")
    if cur > tires:
        line += f" Spent: past {tires}, it treats."
    elif fc is not None:
        line += (f" It tires at {tires}{bound} in about {fc} turn"
                 f"{'s' if fc != 1 else ''}.")
    return [line]


def nations_in_truce_with(world, nation: str) -> list:
    """Every court `nation` stands in ARMISTICE with (the WAR mirror is
    `WorldState.get_nations_at_war_with`)."""
    out = []
    for key, state in (getattr(world, "diplomatic_states", {}) or {}).items():
        if state != "ARMISTICE":
            continue
        parts = str(key).split("|")
        if len(parts) == 2 and nation in parts:
            out.append(parts[1] if parts[0] == nation else parts[0])
    return out


def truce_holds_exhaustion(world, nation: str) -> bool:
    """PC-R2 — ruling D with ruling H's clause "never reset it by a truce"
    (the peace report §46, October 16, 2026): a court whose only wars are
    TRUCES holds its war exhaustion flat — the truce neither wears it (+8:
    nobody is fighting) nor rests it (−5: the war is not over; its clocks
    stand). Measured before: Austria 54 → 16 across one truce on
    austerlitz (M3), so every truce bought the loser a fresh league. The
    exhaustion POP at the truce (`cleanup_war_end`'s R49 arm) is held by
    `diplomacy.truce_keeps_the_ledger`; this seam holds the TICK. The
    series attribution holds it down
    (`--seam backend.game_logic.coalition:truce_holds_exhaustion=lambda *a: False`)."""
    return True


def _get_diplo_state(world, a: str, b: str) -> str:
    """Get diplomatic state between two nations."""
    return world.diplomatic_states.get(_get_diplo_key(a, b), "PEACE")


# ════════════════════════════════════════════════════════════════
# B-HEGEMONY: Balance-of-power engine (v2.4.3 §7.2-§7.3)
# ════════════════════════════════════════════════════════════════
#
# RELIABILITY_COMMITMENTS_SPEC §7.1-§7.3 + COMMITMENTS_PRESENTATION_SPEC
# §8.1a bloc-naming contract. Reads bloc geometry + authored power_tier
# scenario data; adds passive threat against the current hegemon via
# the existing `add_threat()` API; emits `balance_of_europe_shifted`
# beats at `33 / 50 / 60` band crossings.

# Tier weights live here (not in nation_config) because they are the
# engine's tunable authoring knob. Tier assignments themselves are
# authored per-nation in `nation_config.NATION_POWER_TIERS`.
_POWER_TIER_WEIGHT = {"major": 3, "secondary": 2, "minor": 1}

# Canonical 5-major safe-list for the defensive fallback when no
# authored `major` nations exist in the active roster (per §7.3
# defensive-fallback bullet). Keeps v0.1 calc correct under minimal
# scenario data.
_CANONICAL_MAJORS = ("France", "Britain", "Russia", "Austria", "Prussia")

# Proper-noun bloc-name taxonomy per
# COMMITMENTS_PRESENTATION_SPEC §8.1a.3. Unlocks at 50%+ share; below
# 50% consumers fall through to the `descriptive_label` field.
_BLOC_PROPER_NAMES = {
    "France": "French System",
    "Britain": "British Interest",
    "Russia": "Russian Sphere",
    "Austria": "Vienna System",
    "Prussia": "Berlin Alignment",
}

# Adjective stems paired to the proper-noun taxonomy (used to compose
# `descriptive_label` as "{adjective}-led alignment"). Fallback for
# unknown hegemons is `{hegemon}-led` by string, handled in helper.
_BLOC_ADJECTIVES = {
    "France": "French",
    "Britain": "British",
    "Russia": "Russian",
    "Austria": "Austrian",
    "Prussia": "Prussian",
    "Spain": "Spanish",
    "Ottoman": "Ottoman",
    "Sweden": "Swedish",
    "Naples": "Neapolitan",
    "Bavaria": "Bavarian",
    "Saxony": "Saxon",
    "Portugal": "Portuguese",
    "Denmark-Norway": "Danish",
}


def power_score(nation: str, world) -> int:
    """Return authored power score for a nation.

    Formula: `region_count * tier_weight` where tier_weight is
    `{major: 3, secondary: 2, minor: 1}` looked up from authored
    `power_tier` (with `_POWER_TIER_DEFAULT = "secondary"` fallback).

    Reads `world.get_nation_regions(nation)` — per-turn cached via
    `invalidate_active_nations_cache()` seam (CLAUDE.md golden rule 8 —
    NO per-region scans in hot paths).
    """
    from backend.nation_config import _POWER_TIER_DEFAULT
    region_count = len(world.get_nation_regions(nation))
    tier = world.get_power_tier(nation) or _POWER_TIER_DEFAULT
    tier_weight = _POWER_TIER_WEIGHT.get(
        tier, _POWER_TIER_WEIGHT[_POWER_TIER_DEFAULT]
    )
    return int(region_count * tier_weight)


def bloc_power(leader: str, world) -> int:
    """Sum of `power_score` across `get_bloc_members(leader)`."""
    return int(sum(power_score(n, world) for n in world.get_bloc_members(leader)))


def _hegemony_signal_band(share: float) -> int:
    """Pure current-share reader. Returns 0/1/2/3 per §7.3 thresholds.

    NOTE: distinct from `_hegemony_pressure_for_share` — the signal band
    surfaces three player-facing bands (1 noticed, 2 alarming, 3 crisis)
    but the pressure ladder has four values (1/3/5/8). Do not conflate.

    Used for label selection and band comparisons; do NOT conflate with
    `world.hegemony_signal_high_water` which is stored public-memory /
    dedupe state.
    """
    if share < 0.33:
        return 0
    if share < 0.50:
        return 1
    if share < 0.60:
        return 2
    return 3


def _hegemony_pressure_for_share(share: float) -> int:
    """Threat increment per turn based on bloc share. Authored ladder.

    Gates align to the 33 / 50 / 60 naming beats so every new public
    band crossing has a same-turn `balance_of_europe_shifted` scene.
    The 33-49% band is warning/tutorial territory. The 70%+ step is a
    scalar-only crisis intensifier — no new naming tier.
    """
    if share < 0.33:
        return 0       # safe (no beat, no pressure)
    if share < 0.50:
        return 1       # noticed — warning / anti-decay band
    if share < 0.60:
        return 3       # alarming — paired with 50% beat
    if share < 0.70:
        return 5       # crisis — paired with 60% beat
    return 8           # near-complete hegemony (>=70%) — no new beat


def _identify_max_bloc_share(world):
    """Shared hegemon-identity helper. Returns `(leader, share)` of the
    largest bloc regardless of threshold. Returns `(None, 0.0)` when no
    active nations or when `european_power == 0`.

    Both `_calculate_hegemony_pressure` (which gates passive threat
    accrual at 33%+) and `hegemony_target_mod` in `diplomacy.py` (which
    applies a per-pair acceptance penalty starting at the 30% boundary)
    read from this helper. Decoupling "who is the prospective hegemon"
    from "is threat accruing yet" lets the 30% / 33% split be real
    rather than decorative.

    Tie-break: highest share, then highest absolute bloc_power, then
    alphabetical nation name. Deterministic under 13+ nations where
    two blocs may tie exactly.
    """
    return identify_ranked_bloc_shares(world)[0]


def identify_ranked_bloc_shares(world) -> List[Tuple[str, float]]:
    """Every major's bloc share, highest first — the ranked form of
    `_identify_max_bloc_share`, which is now its `[0]`.

    Extracted for NA-6's court-relative hegemon resolution: an
    anti-hegemon design must be able to ask "the largest bloc I am NOT
    in", which the max-only form cannot answer. Same basis, same
    deterministic tie-break — the max-only caller is byte-identical.

    G4-2 (October 18, 2026; BUG_FIXES §G4-1): per-turn cached on the world,
    the `_agenda_cache` idiom (GR8). The table reads the active roster,
    region control (`power_score` over the cached region index), vassalage
    and alliance geometry (`get_bloc_members`) — the families whose
    chokepoint, `invalidate_bloc_members_cache`, flushes this cache (the
    active-nations invalidation chains into it; `set_diplomatic_state`
    calls it). Recomputed per call, every court's acceptance and agenda
    read re-derived the whole table: 24 times a bare-Europe turn, 146
    times an 1805 campaign turn (a fifth of its time). Callers get a
    fresh list.
    """
    cache = getattr(world, "_bloc_shares_cache", None)
    if cache is not None and getattr(
            world, "_bloc_shares_cache_turn", -1) == world.current_turn:
        return list(cache)
    ranked = _rank_bloc_shares(world)
    world._bloc_shares_cache = ranked
    world._bloc_shares_cache_turn = world.current_turn
    return list(ranked)


def _rank_bloc_shares(world) -> List[Tuple[str, float]]:
    """The uncached table behind `identify_ranked_bloc_shares` (G4-2)."""
    active = world.get_active_nations()
    if not active:
        return [(None, 0.0)]
    european_power = sum(power_score(n, world) for n in active)
    if european_power == 0:
        return [(None, 0.0)]
    majors = [n for n in active if world.get_power_tier(n) == "major"]
    if not majors:
        majors = [n for n in _CANONICAL_MAJORS if n in active]
        if not majors:
            majors = list(active)
    bloc_shares = {
        leader: bloc_power(leader, world) / european_power
        for leader in majors
    }
    # Deterministic ordering: highest share, then highest bloc_power, then alpha
    ordered = sorted(
        bloc_shares.items(),
        key=lambda kv: (-kv[1], -bloc_power(kv[0], world), kv[0]),
    )
    return [(leader, float(share)) for leader, share in ordered]


def _calculate_hegemony_pressure(world) -> Dict[str, int]:
    """Per-turn passive threat from bloc-share dominance.

    Gates at 33%+ share. Below 33%, returns `{}` — no passive threat,
    no beat fires. The 30-33% per-pair friction zone is owned by
    `hegemony_target_mod` in `diplomacy.py`.

    Returns `{hegemon_nation: threat_increment}` or `{}`.
    """
    hegemon, share = _identify_max_bloc_share(world)
    if hegemon is None or share < 0.33:
        return {}
    return {hegemon: _hegemony_pressure_for_share(share)}


def _eclipse_candidate(world):
    """D3's eclipse gate (AI-4a step 6): the highest-threat NON-player slot
    whose bloc share exceeds France's own, or None.

    Returns (target_nation, threat_value). The share condition is D3's own
    sentence — a coalition forms against a non-player hegemon only when
    that power's hegemony share exceeds France's, so the anti-France
    pressure can never be diluted by the generalisation.
    """
    france = world.player_nation
    slots = getattr(world, "threat_by_target", {}) or {}
    if not slots:
        return None
    total = sum(power_score(n, world) for n in world.get_active_nations())
    if total <= 0:
        return None
    france_share = bloc_power(france, world) / total
    vassals = set(getattr(world, 'vassals', {}).keys())
    active = set(world.get_active_nations())
    candidates = []
    for tgt, value in slots.items():
        if tgt == france or tgt in vassals or tgt not in active:
            continue
        if int(value) < THREAT_BREWING_MIN:
            continue
        if bloc_power(tgt, world) / total <= france_share:
            continue
        candidates.append((int(value), tgt))
    if not candidates:
        return None
    value, tgt = max(candidates)
    return tgt, value


def _pick_counterplay_hint(world, hegemon: str, share: float, band: int) -> str:
    """Capability-aware counter-play hint per §7.3.

    Only returns a named-contributor hint when the player is the hegemon
    AND a non-hegemon bloc member exists that is plausibly actionable
    through a current legal lever (vassal release, alliance lapse).
    Otherwise returns the always-valid restraint floor.

    When player is NOT hegemon, returns empty string (no-hint descriptive
    variant) per §7.3 forward-compat rule.
    """
    player = getattr(world, "player_nation", "France")
    if hegemon != player:
        return ""
    # Tutorial floor at 33% noticed band
    members = world.get_bloc_members(hegemon)
    non_hegemon = [m for m in members if m != hegemon]
    if not non_hegemon:
        if band == 1:
            return ("Another major alliance would push Europe past fifty percent "
                    "and harden the courts into camp.")
        return ("Hold the bloc where it stands; another major ally would harden "
                "Europe further.")
    # Causally specific contributor: pick the highest power_score contributor
    # among non-hegemon members. This is the "decisive slice" of the bloc.
    sorted_contrib = sorted(
        non_hegemon,
        key=lambda n: (-power_score(n, world), n),
    )
    top = sorted_contrib[0]
    # Is the contributor actionable through a shipped legal lever?
    # v0.1: vassal release is the core lever; alliance lapse is adjacent.
    is_vassal = top in getattr(world, "vassals", {}) and (
        world.vassals[top].get("lord") == hegemon
    )
    is_ally = world.get_diplomatic_state(hegemon, top) in ("ALLIANCE", "DEFENSIVE_ALLIANCE")
    # Gate-4 1805 smoke (E-6): player-facing copy — keep the display-form
    # nation name, never a lowercased internal key ("non-france").
    from backend.display_names import display_nation

    hegemon_display = display_nation(hegemon)
    top_display = display_nation(top)
    if is_vassal:
        return (f"{top_display} is the decisive non-{hegemon_display} slice of the bloc; "
                f"releasing it shrinks the share immediately.")
    if is_ally:
        return (f"{top_display} is the decisive non-{hegemon_display} slice of the bloc; "
                f"letting the alliance lapse would ease Europe's pressure.")
    # Fallback to restraint floor (no shipped lever)
    if band == 1:
        return ("Another major alliance would push Europe past fifty percent "
                "and harden the courts into camp.")
    return ("Hold the bloc where it stands; another major ally would harden "
            "Europe further.")


def _pick_speaker_nation(world, hegemon: str) -> str:
    """Deterministic speaker-nation pick per §7.3.

    Highest-weight non-bloc major court. If no non-bloc majors exist,
    fall back to France (Talleyrand advisory register) per the
    "fallback to Talleyrand, not generic chancery" rule. Full voice
    routing + named envoy resolution is Slice C-lite scope; this
    function hands the C-lite layer a `speaker_nation` value that is
    never None.
    """
    from backend.nation_config import _POWER_TIER_DEFAULT
    france_default = getattr(world, "player_nation", "France") or "France"
    bloc = set(world.get_bloc_members(hegemon))
    active = world.get_active_nations()
    # Non-bloc majors only
    candidates = []
    for n in active:
        if n in bloc:
            continue
        tier = world.get_power_tier(n) or _POWER_TIER_DEFAULT
        if tier == "major":
            candidates.append(n)
    if not candidates:
        # No non-bloc majors — fall straight to Talleyrand / France
        return france_default
    # Highest power_score, then alphabetical
    sorted_cand = sorted(
        candidates,
        key=lambda n: (-power_score(n, world), n),
    )
    return sorted_cand[0]


def _check_hegemony_band_crossing(world, caller: str) -> bool:
    """Same-turn band-crossing detector + beat emitter (§7.3).

    Fires a `BALANCE_OF_EUROPE_SHIFTED` notification when the current
    hegemon's bloc crosses a new band (upward from stored high-water),
    OR when the hegemon identity changes within an already-surfaced band.

    Called from multiple ratification seams:
    - `set_diplomatic_state` (covers treaty ratification, war declaration,
      peace ratification, vassal creation/release, cascade, armistice)
    - End of `process_coalition_turn` (catches end-of-turn share changes
      that didn't pass through a ratification seam)

    On a same-turn multi-band jump (28% → 51%), emits ONLY the highest
    newly reached band and writes high_water to that highest value.

    Returns True if a beat was emitted, False otherwise.
    """
    try:
        hegemon, share = _identify_max_bloc_share(world)
    except Exception as exc:
        report(exc, "coalition._check_hegemony_band_crossing: _identify_max_bloc_share")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] band-crossing identify failed ({caller}): {exc}"
        )
        return False
    if hegemon is None:
        return False

    current_band = _hegemony_signal_band(share)
    stored_band = int(getattr(world, "hegemony_signal_high_water", 0) or 0)
    stored_hegemon = getattr(world, "hegemony_signal_hegemon", None)

    # Hegemon change within already-surfaced band (>=1) is a fresh beat.
    hegemon_swap_in_band = (
        current_band >= 1
        and stored_band >= 1
        and hegemon != stored_hegemon
        and current_band == stored_band
    )

    # Upward crossing (new higher band reached)
    upward_crossing = current_band > stored_band

    if not (upward_crossing or hegemon_swap_in_band):
        return False

    # Cooldown-aware wording only at band 3 (crisis)
    cooldown_active = bool(int(getattr(world, "coalition_cooldown", 0) or 0) > 0)
    bloc_info = describe_hegemon_bloc(world, hegemon, share)
    counterplay_hint = _pick_counterplay_hint(world, hegemon, share, current_band)
    speaker_nation = _pick_speaker_nation(world, hegemon)

    # Priority: band 1 = NORMAL; bands 2+3 = CRITICAL
    if current_band >= 2:
        priority = NotificationPriority.CRITICAL
    else:
        priority = NotificationPriority.NORMAL

    # Functional fallback copy is still built here for traceability; the final
    # rail payload below is routed through the shared commitments table.
    label_for_title = bloc_info.get("bloc_label") or bloc_info.get("descriptive_label") or hegemon
    share_pct = int(share * 100)
    active_nations = world.get_active_nations()
    total_power = int(sum(power_score(n, world) for n in active_nations))
    hegemon_power = int(bloc_power(hegemon, world))
    bloc_members = list(world.get_bloc_members(hegemon))
    if current_band == 3:
        title = "Balance of Europe — Crisis"
        if cooldown_active:
            message = (
                f"{label_for_title} leads the largest alignment at {share_pct}% "
                f"of active European bloc power; "
                f"hostile courts harden into camp, though the last coalition's "
                f"cooldown still binds them for {_plural(int(world.coalition_cooldown), 'turn')}."
            )
        else:
            message = (
                f"{label_for_title} leads the largest alignment at {share_pct}% "
                f"of active European bloc power; "
                f"hostile courts are hardening into camp against it."
            )
    elif current_band == 2:
        title = "Balance of Europe — Alarming"
        message = (
            f"{label_for_title} leads the largest alignment at {share_pct}% "
            f"of active European bloc power."
        )
    else:  # band 1
        title = "Balance of Europe — Noticed"
        message = f"Europe takes note of a widening {label_for_title} ({share_pct}%)."

    details = {
        "band": int(current_band),
        "hegemon": hegemon,
        "share": round(float(share), 2),
        "share_pct": share_pct,
        "hegemon_power": hegemon_power,
        "total_power": total_power,
        "bloc_members": bloc_members,
        "power_basis": (
            "Bloc share is a weighted score: the leader plus direct allies "
            "and vassal-bloc members, divided by all active European courts. "
            "It is not a partition; alliance networks can overlap."
        ),
        "label": label_for_title,
        "bloc_label": bloc_info.get("bloc_label"),
        "descriptive_label": bloc_info.get("descriptive_label"),
        "counterplay_hint": counterplay_hint,
        "speaker_nation": speaker_nation,
        "caller_seam": caller,
        "cooldown_turns_remaining": int(world.coalition_cooldown)
        if cooldown_active and current_band == 3 else None,
    }
    title = commitments_label(BALANCE_OF_EUROPE_SHIFTED)
    message = format_commitments_notice(BALANCE_OF_EUROPE_SHIFTED, details)

    try:
        world.notifications.add(create_notification(
            BALANCE_OF_EUROPE_SHIFTED,
            priority,
            title,
            message,
            int(getattr(world, "current_turn", 1)),
            details=commitments_notice_details(
                BALANCE_OF_EUROPE_SHIFTED,
                details,
            ),
        ))
        event_payload = dict(details)
        event_payload["type"] = BALANCE_OF_EUROPE_SHIFTED
        event_payload["priority"] = int(priority)
        event_payload["turn"] = int(getattr(world, "current_turn", 1))
        event_payload["speaker_attribution"] = "envoy"
        world.log_event(event_payload)
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(
            world,
            BALANCE_OF_EUROPE_SHIFTED,
            {
                **details,
                "priority": int(priority),
                "speaker_attribution": "envoy",
            },
            "always",
        )
        # B-Hegemony: retire the legacy anonymous clue family for any
        # share-driven crossing. `COALITION_THREAT_TENSION` /
        # `COALITION_MURMURS` emit sites in `_check_threat_notifications()`
        # remain wired for pure event-threat accrual (battles, captures),
        # but the named `balance_of_europe_shifted` beat MUST NOT co-exist
        # with the anonymous tier line on the same turn per §7.3 bullet
        # "Legacy anonymous hegemony clue retirement".
        world.notifications.dismiss_by_type(COALITION_THREAT_TENSION)
        world.notifications.dismiss_by_type(COALITION_MURMURS)
    except Exception as exc:
        report(exc, "coalition._check_hegemony_band_crossing: world.notifications.add / create_notification")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] failed to emit balance_of_europe_shifted "
            f"({caller}) for {hegemon} at {round(float(share), 2)}: {exc}"
        )
        # Defensive: never block the ratification seam on a notify failure.
        return False

    # Update stored memory AFTER emission
    world.hegemony_signal_high_water = int(current_band)
    # Clear relaxation-aside dedupe on hegemon change
    if stored_hegemon != hegemon:
        world.hegemony_relaxation_bands_fired = set()
    world.hegemony_signal_hegemon = hegemon
    return True


def _emit_relaxation_aside(world) -> bool:
    """Downward-crossing relaxation-aside evaluator (§7.3 relaxation contract).

    Fires at most ONE quiet dispatch aside per turn when end-of-turn share
    is in a strictly lower band than stored high_water for the same
    hegemon, that lower band has not yet been recorded in
    `hegemony_relaxation_bands_fired`, and share is still >= 33%.

    On multi-band downward collapse (65% → 48%), emits the aside for
    the current (post-drop) label and records ALL crossed-out surfaced
    bands in the dedupe set so oscillation cannot re-fire.

    Returns True if an aside was emitted, False otherwise.

    Called ONCE per turn at end of `process_coalition_turn`, NOT on
    mid-turn crossings. Mid-turn oscillation (52 → 49 → 51 within the
    same turn) that ends in the starting band MUST NOT fire the aside
    or poison the dedupe set.

    Future presentation pass: build a formatted Talleyrand dispatch-aside
    copy path. The substrate queues a typed dispatch event here so the footer
    text slot is reserved.
    """
    try:
        hegemon, share = _identify_max_bloc_share(world)
    except Exception as exc:
        report(exc, "coalition._emit_relaxation_aside: _identify_max_bloc_share")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] relaxation identify failed on turn "
            f"{int(getattr(world, 'current_turn', 1) or 1)}: {exc}"
        )
        return False
    if hegemon is None or share < 0.33:
        return False
    stored_band = int(getattr(world, "hegemony_signal_high_water", 0) or 0)
    stored_hegemon = getattr(world, "hegemony_signal_hegemon", None)
    if stored_hegemon != hegemon:
        return False
    current_band = _hegemony_signal_band(share)
    if current_band >= stored_band:
        return False
    fired = set(getattr(world, "hegemony_relaxation_bands_fired", set()) or set())
    if current_band in fired:
        return False
    updated_fired = set(fired)
    # Record ALL crossed-out surfaced bands (current_band + 1 ... stored_band)
    # for the multi-band downward rule per §7.3.
    for b in range(current_band, stored_band):
        updated_fired.add(int(b))

    bloc_info = describe_hegemon_bloc(world, hegemon, share)
    label = bloc_info.get("bloc_label") or bloc_info.get("descriptive_label") or hegemon

    # Queue a dispatch event (footer aside, not rail notice, not popup).
    # A later presentation pass can add a hegemony_beat_relaxation_* template
    # family; for now the dispatch builder receives a typed event.
    try:
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(
            world,
            "hegemony_relaxation_aside",
            {
                "hegemon": hegemon,
                "share": round(float(share), 2),
                "band": int(current_band),
                "label": label,
            },
            "always",
        )
    except Exception as exc:
        report(exc, "coalition._emit_relaxation_aside: import backend.game_logic.dispatch")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] failed to queue relaxation aside for "
            f"{hegemon} at {round(float(share), 2)}: {exc}"
        )
        return False
    world.hegemony_relaxation_bands_fired = updated_fired
    return True


def describe_hegemon_bloc(world, hegemon: Optional[str], share: float) -> Dict:
    """Derived presentation helper. Returns `{bloc_label, descriptive_label,
    adjective, is_proper_bloc_name}` per COMMITMENTS_PRESENTATION_SPEC
    §8.1a.6.

    Presence contract:
    - `bloc_label` is non-empty (str from authored taxonomy) ONLY when
      `is_proper_bloc_name is True`, which requires `share >= 0.50`.
    - At `0.33 <= share < 0.50`, returns `bloc_label = None`,
      `is_proper_bloc_name = False`; `descriptive_label` is populated.
    - Below 33% the helper return is unspecified per §8.1a.6; surfaces
      should not call it.

    Consumers rendering headline or warning copy at the noticed band
    must fall through `bloc_label` (None) to `descriptive_label`; bare
    hegemon name is a last-resort fallback for unauthored hegemons only.
    """
    if hegemon is None:
        # Defensive: undefined per §8.1a.6 but keep structure consistent.
        return {
            "bloc_label": None,
            "descriptive_label": None,
            "adjective": None,
            "is_proper_bloc_name": False,
        }
    adjective = _BLOC_ADJECTIVES.get(hegemon, f"{hegemon}-led")
    descriptive_label = f"{adjective}-led alignment"
    if share >= 0.50:
        bloc_label = _BLOC_PROPER_NAMES.get(hegemon, f"{hegemon} Bloc")
        return {
            "bloc_label": bloc_label,
            "descriptive_label": descriptive_label,
            "adjective": adjective,
            "is_proper_bloc_name": True,
        }
    return {
        "bloc_label": None,
        "descriptive_label": descriptive_label,
        "adjective": adjective,
        "is_proper_bloc_name": False,
    }


# ════════════════════════════════════════════════════════════════
# §2a. THREAT ACCUMULATION
# ════════════════════════════════════════════════════════════════

# Econ spec review Q2 (`docs/audits/ECON_SPEC_REVIEW_2026_08_04.md` §4):
# share of Europe's standing men above which a power's ARMY, not its map,
# alarms the other courts. Blessed defaults, in-band tunable.
#   ⊕ Boot shares measured Aug 4, 2026 on the shipped 1805 board:
#     France 31.5% · Austria 21.0% · Prussia 13.0% · Russia 11.7% · rest <6%.
#   The 0.40 gate therefore accrues NOTHING at boot for anyone — a pin.
ESTABLISHMENT_THREAT_SHARE = 0.40      # band 0.35-0.50
ESTABLISHMENT_THREAT_SHARE_HIGH = 0.55  # band 0.50-0.65
ESTABLISHMENT_MIN_EUROPE_STRENGTH = 100_000  # below this the ratio is noise
# EAD-4 "A third of Europe's men" (the economy gate, October 5, 2026 — ruled
# under the user's delegation, `docs/SCORE_FINISH_SPEC.md` §6.8). The army
# line sits at one third of Europe's standing men — the Armed Peace's own
# fraction (ARMED_PEACE_SHARE_FLOOR, which reads the bloc's POWER) — kept a
# MEN measure of its own: the bloc share already drives the hegemony term and
# the fuse, and reading it here would double the hegemony increment at boot
# (measured). Re-blessed below the 0.35–0.50 band. Measured: on the boot board
# France stands at 31.5% (no court accrues); the commanded arms add +3 / 0 /
# +4 alarm in the Ulm opening only; `BASELINE_SERIES` byte-identical. The
# symptom EAD-4 named (the alarm falling to 0 under a 213,000-man army) is
# answered elsewhere: the Armed Peace holds the alarm at its watch line, and
# Europe re-arms in peace (EA-11), so France's share falls to 18–29% there.
# False = the 0.40 line.
THE_ARMY_LINE_IS_A_THIRD = True
ESTABLISHMENT_THREAT_SHARE_THIRD = 1.0 / 3.0


def establishment_line() -> float:
    """EAD-4: the share of Europe's standing men above which a court's ARMY
    alarms Europe — one third with the lever up, else the blessed 0.40. The
    tick and the RS-16 forecast both read it (shown = applied)."""
    return (ESTABLISHMENT_THREAT_SHARE_THIRD if THE_ARMY_LINE_IS_A_THIRD
            else ESTABLISHMENT_THREAT_SHARE)


def _standing_strength_by_nation(world) -> Dict[str, int]:
    """Live fielded strength per nation — one pass over the marshal roster.

    Deliberately NOT a region scan (GR8), and deliberately the LIVE figure
    rather than a force limit: this is what a foreign court could count.
    Captured marshals sit at the captor's capital at strength 0 and so drop
    out for free.
    """
    totals: Dict[str, int] = {}
    for m in world.marshals.values():
        s = int(getattr(m, "strength", 0) or 0)
        if s <= 0:
            continue
        totals[m.nation] = totals.get(m.nation, 0) + s
    return totals


def _establishment_threat(world, france: str) -> None:
    """Passive threat from the size of a nation's ARMY (econ review Q2).

    Symmetric across every active non-vassal court — a vassal's corps are
    its lord's sphere, the same carve-out the territorial arm above makes,
    and a vassal's threat slot could never form a coalition anyway.

    Europe-scoped (N1), like every other economy constant in this project.
    The 19-region legacy fixture is four French corps against seven enemy
    ones, so a SHARE gate trips there immediately and would perturb pins
    that have nothing to do with this mechanic — the first run of it turned
    `test_audit_part2::test_r1_base_decay_of_1` red by exactly cancelling
    that test's −1 decay. The measurement this is derived from is the 1805
    board's, and so is the mechanic.
    """
    if getattr(world, "sovereign_map", "legacy") != "europe":
        return
    totals = _standing_strength_by_nation(world)
    europe = sum(totals.values())
    if europe < ESTABLISHMENT_MIN_EUROPE_STRENGTH:
        return
    vassal_set = set(getattr(world, "vassals", {}).keys())
    for nation, strength in totals.items():
        if nation in vassal_set:
            continue
        share = strength / europe
        if share > ESTABLISHMENT_THREAT_SHARE_HIGH:
            amount = 2
        elif share > establishment_line():
            amount = 1
        else:
            continue
        if nation == france:
            add_threat(world, amount, "military_establishment")
        else:
            add_threat(world, amount, "military_establishment", target=nation)


def add_threat(world, amount: int, source_key: str, target: str = None) -> int:
    """Add threat from an aggressive action (§2a).

    AI-4a step 1 (AI_INTENT_SPEC §4.4a): `target` names the actor whose
    slot in `threat_by_target` rises — NEVER the victim. Defaulting to
    the player keeps every existing call site byte-identical; no
    production caller passes a non-player target until Stage D lands
    steps 5-6 (the producer migration).

    Args:
        world: WorldState
        amount: Positive int to add
        source_key: e.g. "battle_win", "capital_capture", "war_declaration",
                    "hegemony_passive"
        target: the ACTOR nation accruing threat (default: the player)

    Returns:
        New threat level for the target's slot (clamped 0-100)
    """
    tgt = target or world.player_nation
    if amount <= 0:
        return int(world.threat_by_target.get(tgt, 0))
    _prev = int(world.threat_by_target.get(tgt, 0) or 0)
    world.threat_by_target[tgt] = int(min(100, max(0, _prev + amount)))
    _row = {
        "source": source_key,
        "amount": int(amount),
        "target": tgt,
    }
    # IQ-3 review: when the 100 cap clips an add, the row also records what
    # actually reached the slot, so the league spend can recover the alarm
    # that stood before a treaty's own add and halve THAT — the same result
    # in every pair order. Only written when it differs (row shape otherwise
    # unchanged, and the displayed `amount` stays the act's own figure).
    _applied = int(world.threat_by_target[tgt]) - _prev
    if _applied != int(amount):
        _row["applied"] = _applied
    world.threat_sources_this_turn.append(_row)
    # B-Hegemony: transient per-turn flag backing the
    # `residual_pressure_active` anti-spam gate. Set True on any positive
    # threat increment; cleared at end-of-turn / ledger evaluation.
    # Player-slot only — the gate it backs is a France-threat surface.
    if tgt == world.player_nation:
        setattr(world, "positive_threat_delta_this_turn", True)
    return int(world.threat_by_target[tgt])


def reduce_threat(world, amount: int, source_key: str, target: str = None) -> int:
    """Reduce threat from voluntary concessions (§2b voluntary).

    For things like releasing vassals or returning territory — NOT per-turn decay.
    AI-4a step 1: optional `target` per `add_threat`'s contract.

    Returns:
        New threat level for the target's slot (clamped 0-100)
    """
    tgt = target or world.player_nation
    if amount <= 0:
        return int(world.threat_by_target.get(tgt, 0))
    world.threat_by_target[tgt] = int(
        min(100, max(0, world.threat_by_target.get(tgt, 0) - amount)))
    world.threat_sources_this_turn.append({
        "source": source_key,
        "amount": int(-amount),
        "target": tgt,
    })
    return int(world.threat_by_target[tgt])


# ════════════════════════════════════════════════════════════════
# DD8 — Metternich's Armed Mediation (DWL-DIP-METTERNICH)
# ════════════════════════════════════════════════════════════════
#
# The never-built §5c "+5 coalition bonus" concept is re-specced (8.EVAL Batch Q,
# July 16 2026) onto the existing expiring-threat substrate: rejecting a
# Schemer-authored PEACE-family proposal (armistice / peace only — never a
# subsidy/trade/alliance ask) plants a once-per-rejection, N-turn war-pressure
# marker for that nation on the coalition-threat scalar. This closes the
# consequence-free-rejection gap — a scorned Schemer (Metternich at Dresden)
# turns a failed peace overture into a casus belli. AI-only, anti-stacking
# (one active marker per nation; a repeat rejection refreshes, never stacks).
# Balance numbers escalate to the gate.
SCHEMER_PEACE_REJECTION_PRESSURE_TURNS = 5    # marker lifetime
SCHEMER_PEACE_REJECTION_PRESSURE_AMOUNT = 2   # per-turn threat while a marker is active
SCHEMER_PEACE_REJECTION_PRESSURE_CAP = 4      # total cap across all active markers

PEACE_FAMILY_PROPOSAL_TYPES = frozenset({
    "peace", "harsh_peace", "aim_peace",
    "armistice", "armistice_losing", "armistice_winning", "armistice_stalemate",
})


def record_schemer_peace_rejection(world, nation: str, proposal_type: str) -> bool:
    """DD8: plant a war-pressure marker when the player rejects a Schemer-authored
    peace/armistice overture. Returns True iff a marker was planted/refreshed.

    Guards (all must hold): the proposal is peace-family (never a subsidy/trade
    ask), the proposing `nation` is a non-player nation, and its diplomat is a
    Schemer. Anti-stacking: the marker dict is keyed by nation, so a repeat
    rejection merely refreshes the single active marker's expiry.
    """
    if not nation or nation == getattr(world, "player_nation", "France"):
        return False
    if proposal_type not in PEACE_FAMILY_PROPOSAL_TYPES:
        return False
    diplomat = (getattr(world, "diplomats", None) or {}).get(nation)
    if diplomat is None or getattr(diplomat, "personality", "") != "schemer":
        return False
    current_turn = int(getattr(world, "current_turn", 0))
    markers = getattr(world, "schemer_rejection_pressure", None)
    if not isinstance(markers, dict):
        markers = {}
        world.schemer_rejection_pressure = markers
    markers[nation] = current_turn + SCHEMER_PEACE_REJECTION_PRESSURE_TURNS
    return True


def _calculate_schemer_peace_rejection_threat(world) -> int:
    """Standing DD8 threat from active Schemer-rejection markers. Prunes expired
    markers in place; contribution is capped so repeated rejections can't runaway."""
    current_turn = int(getattr(world, "current_turn", 0))
    markers = getattr(world, "schemer_rejection_pressure", None)
    if not isinstance(markers, dict) or not markers:
        return 0
    expired = [n for n, exp in markers.items() if int(exp) <= current_turn]
    for n in expired:
        markers.pop(n, None)
    active = len(markers)
    return int(min(
        SCHEMER_PEACE_REJECTION_PRESSURE_CAP,
        active * SCHEMER_PEACE_REJECTION_PRESSURE_AMOUNT,
    ))


# ════════════════════════════════════════════════════════════════
# NA-5 §8 — Ultimatum defiance pressure (R162)
# ════════════════════════════════════════════════════════════════
#
# Rejecting an AI ultimatum plants a bounded, expiring war-pressure marker
# on the DD8 substrate — the aggrieved court pushes the next coalition
# harder. Deliberately NOT a unilateral declare-war path (ROADMAP 8c owns
# that); the coalition system remains the war-maker. Issuing an ultimatum
# never reduces the player's threat (an AI demand is not exculpatory —
# pinned). Anti-stacking: one marker per nation, repeats refresh.
# Balance numbers in-band tunable (a defied ultimatum outlasts a scorned
# Schemer peace overture: 8 turns vs DD8's 5).
ULTIMATUM_REJECTION_PRESSURE_TURNS = 8    # marker lifetime
ULTIMATUM_REJECTION_PRESSURE_AMOUNT = 2   # per-turn threat while active
ULTIMATUM_REJECTION_PRESSURE_CAP = 4      # total cap across all markers


def record_ultimatum_rejection(world, nation: str) -> bool:
    """NA-5: plant the defiance marker when the player rejects `nation`'s
    ultimatum. Returns True iff a marker was planted/refreshed. Unlike the
    DD8 recorder there is no diplomat-personality gate — any court that
    issues an ultimatum is invested enough to resent its defiance."""
    if not nation or nation == getattr(world, "player_nation", "France"):
        return False
    current_turn = int(getattr(world, "current_turn", 0))
    markers = getattr(world, "ultimatum_rejection_pressure", None)
    if not isinstance(markers, dict):
        markers = {}
        world.ultimatum_rejection_pressure = markers
    markers[nation] = current_turn + ULTIMATUM_REJECTION_PRESSURE_TURNS
    return True


def _calculate_ultimatum_rejection_threat(world) -> int:
    """Standing NA-5 threat from active defied-ultimatum markers. Prunes
    expired markers in place; contribution capped so serial defiance can't
    runaway (the DD8 shape)."""
    current_turn = int(getattr(world, "current_turn", 0))
    markers = getattr(world, "ultimatum_rejection_pressure", None)
    if not isinstance(markers, dict) or not markers:
        return 0
    expired = [n for n, exp in markers.items() if int(exp) <= current_turn]
    for n in expired:
        markers.pop(n, None)
    active = len(markers)
    return int(min(
        ULTIMATUM_REJECTION_PRESSURE_CAP,
        active * ULTIMATUM_REJECTION_PRESSURE_AMOUNT,
    ))


def _calculate_agenda_grudge_threat(world, turn: Optional[int] = None) -> int:
    """NA-3 §5.8 — the post-peace grudge. Nations at peace with the player
    whose active acquire/deny design stays denied by the player's bloc,
    and whose war with the player ended within AGENDA_GRUDGE_TURNS, feed
    +1/turn each into coalition threat, capped at AGENDA_GRUDGE_CAP total.

    Fully derived (agendas.get_agenda_grudge_nations reads war_instances
    `ended_turn` + live agenda state — zero new fields). This is 1809 in
    machinery: the peace that denies the design feeds the next coalition.
    """
    from backend.game_logic.agendas import (
        AGENDA_GRUDGE_CAP, get_agenda_grudge_nations,
    )
    grudged = get_agenda_grudge_nations(world, turn=turn)
    return int(min(AGENDA_GRUDGE_CAP, len(grudged)))


def _calculate_defensive_refusal_memory_threat(world, turn: Optional[int] = None) -> int:
    """Standing DG-4 threat from active defensive-refusal episodes.

    The current coalition scalar is France-targeted, so only refusals by the
    player nation feed it here. D2 can generalize this to per-target threat.
    SF7-X45: `turn` is the clock the expiry is read on (None = today).
    """
    france = world.player_nation
    current_turn = int(getattr(world, "current_turn", 0)) if turn is None else int(turn)
    amount = 0
    for event in getattr(world, "event_log", []) or []:
        if event.get("type") != "call_to_arms_refused_defensive":
            continue
        if event.get("breaker") != france:
            continue
        expires = int(event.get("coalition_threat_expires_on_turn", 0) or 0)
        if expires and expires <= current_turn:
            continue
        treaty_partners = list(
            event.get("coalition_threat_partners_at_refusal", []) or []
        )
        if treaty_partners:
            amount += 1
    return int(min(3, amount))


# ════════════════════════════════════════════════════════════════
# §2b. THREAT DECAY
# ════════════════════════════════════════════════════════════════

def forecast_alarm_tick(world) -> Dict[str, Any]:
    """RS-16 (Score Finish Step 1, September 29, 2026): ONE forecast of the
    next coalition tick on the PLAYER's slot — the gains the tick's producers
    would add, in the tick's own order and with the store's 100 cap, and the
    decay it subtracts. Pure: it reads the same helpers the tick calls and
    writes nothing (the two marker producers prune expired markers in place,
    so the forecast counts the unexpired ones itself). The Congress's alarm
    line reads it (`congress.alarm_road`); before it, the line quoted the
    gross decay alone and promised a fall on a board that rose.

    Returns {now, gains: [(label, amount)], decay, next, net, capped}.

    SF7-X45 (Score Finish Step 7b): the tick runs AFTER `advance_turn`
    moves the turn on (world_state's increment precedes the coalition
    tick), so every producer that reads the clock — the Armed Peace's
    quiet count, the two expiring markers, the DG-4 memory, the agenda and
    Congress grudges — is read one turn ahead. Measured before the fix: at
    19 quiet turns the forecast promised 45 and `advance_turn` gave 49
    (the fuse lit a turn before the forecast said it would), and a marker
    on its last turn was counted live by the forecast and dead by the
    tick. The RS-16 pin ticked without advancing the turn, so it could not
    see either."""
    france = world.player_nation
    now = int(world.threat_by_target.get(france, 0) or 0)
    _ahead = 1 if THE_FORECAST_READS_THE_TICKS_CLOCK else 0
    gains: List[tuple] = []
    nobody_left = no_court_left_to_alarm(world, france)
    total_regions = len(world.regions)
    if not nobody_left and total_regions > 0:
        _europe = getattr(world, "sovereign_map", "legacy") == "europe"
        _gates = ((0.50, 3), (0.40, 2), (0.30, 1)) if _europe else \
                 ((0.80, 3), (0.70, 2), (0.60, 1))
        control_pct = len(world.get_nation_regions(france)) / total_regions
        for _threshold, _amount in _gates:
            if control_pct > _threshold:
                gains.append(("our share of Europe", int(_amount)))
                break
    hegemony = _calculate_hegemony_pressure(world)
    if hegemony and not nobody_left:
        hegemon, increment = next(iter(hegemony.items()))
        if hegemon == france and int(increment) > 0:
            gains.append(("our bloc's weight in Europe", int(increment)))
    if not nobody_left and getattr(world, "sovereign_map", "legacy") == "europe":
        totals = _standing_strength_by_nation(world)
        europe = sum(totals.values())
        if europe >= ESTABLISHMENT_MIN_EUROPE_STRENGTH and france not in set(
                getattr(world, "vassals", {}).keys()):
            share = totals.get(france, 0) / europe
            amount = 2 if share > ESTABLISHMENT_THREAT_SHARE_HIGH else (
                1 if share > establishment_line() else 0)
            if amount:
                gains.append(("the size of our army", amount))
    turn = int(getattr(world, "current_turn", 0) or 0)
    _tick_turn = turn + _ahead
    refusal = (_calculate_defensive_refusal_memory_threat(world, turn=_tick_turn)
               if _ahead else _calculate_defensive_refusal_memory_threat(world))
    if refusal > 0:
        gains.append(("our refused calls to arms", int(refusal)))
    schemer = getattr(world, "schemer_rejection_pressure", None)
    if isinstance(schemer, dict) and schemer:
        live = sum(1 for exp in schemer.values() if int(exp) > _tick_turn)
        amount = int(min(SCHEMER_PEACE_REJECTION_PRESSURE_CAP,
                         live * SCHEMER_PEACE_REJECTION_PRESSURE_AMOUNT))
        if amount > 0:
            gains.append(("the peace overtures we spurned", amount))
    agenda = (_calculate_agenda_grudge_threat(world, turn=_tick_turn)
              if _ahead else _calculate_agenda_grudge_threat(world))
    if agenda > 0:
        gains.append(("the designs we deny", int(agenda)))
    from backend.game_logic.agendas import AGENDA_GRUDGE_CAP as _GRUDGE_CAP
    from backend.game_logic.formations import get_formation_grudge_contributions
    spent = int(agenda)
    for contribution in get_formation_grudge_contributions(
            world, budget=_GRUDGE_CAP - agenda):
        amount = int(contribution.get("amount", 0))
        if amount > 0:
            gains.append((str(contribution.get("label") or "a formation's grudge"), amount))
            spent += amount
    from backend.game_logic.congress import grudge_contributions
    for contribution in (grudge_contributions(world, budget=_GRUDGE_CAP - spent,
                                              turn=_tick_turn)
                         if _ahead else
                         grudge_contributions(world, budget=_GRUDGE_CAP - spent)):
        amount = int(contribution.get("amount", 0))
        if amount > 0:
            gains.append(("the refusers' grudge", amount))
    defied = getattr(world, "ultimatum_rejection_pressure", None)
    if isinstance(defied, dict) and defied:
        live = sum(1 for exp in defied.values() if int(exp) > _tick_turn)
        amount = int(min(ULTIMATUM_REJECTION_PRESSURE_CAP,
                         live * ULTIMATUM_REJECTION_PRESSURE_AMOUNT))
        if amount > 0:
            gains.append(("the ultimatums we defied", amount))
    raised = now
    capped = False
    for _label, amount in gains:
        before = raised
        raised = int(min(100, max(0, raised + int(amount))))
        if raised - before < int(amount):
            capped = True
    decay = int(_calculate_threat_decay(world))
    # SR-G7 / PB-D1: the Armed Peace's clamp and rise are the tick's own
    # (one reading, one arithmetic) — the forecast cannot promise a fall the
    # watch withholds, nor miss the rise the fuse adds.
    _armed = armed_peace_reading(world, ahead=_ahead)
    applied = armed_peace_decay(_armed, france, int(raised), decay)
    after = int(max(0, raised - applied)) if applied > 0 else raised
    held = int(decay - applied) if (decay > applied and _armed.get("holds")
                                    and _armed.get("hegemon") == france) else 0
    rise = armed_peace_rise(_armed, france, int(after))
    if rise > 0:
        gains.append(("the armed peace — the courts re-arm", int(rise)))
        after = int(min(100, after + rise))
    return {"now": now, "gains": gains, "decay": decay, "next": after,
            "net": after - now, "capped": capped,
            "decay_applied": int(applied), "decay_held": held,
            "armed_peace": _armed}


def _calculate_threat_decay(world, target: Optional[str] = None) -> int:
    """Calculate per-turn threat decay (§2b; AI-4a step 6 per-target).

    Formula: 1 base + 1 per peaceful non-vassal nation (cap 3) + CS bonus.
    The Continental System +1 is a France-only instrument and applies to the
    player slot only (AI_INTENT_SPEC §4.4a step 6, stated explicitly).
    """
    tgt = target or world.player_nation
    vassals = set(getattr(world, 'vassals', {}).keys())

    peace_nations = []
    for n in _get_all_nations(world):
        if n == tgt:
            continue  # Self-exclusion (§2b IMPORTANT note)
        if n in vassals:
            continue
        state = _get_diplo_state(world, tgt, n)
        if state in PEACEFUL_STATES:
            peace_nations.append(n)

    raw_decay = 1 + len(peace_nations)
    decay = min(raw_decay, DECAY_CAP)

    # Continental System bonus — separate, not subject to cap (§2b);
    # player slot only (the CS is France's own instrument).
    if tgt == world.player_nation:
        cs_members = getattr(world, 'continental_system_members', [])
        if len(cs_members) >= 2:
            decay += 1

    # VP-1 (S14b, docs/VP1_DESIGNS_SPEC.md §2.5): the Continent's order —
    # the Blockade's live reward, outside the cap, on the designs' owner.
    from backend.game_logic.imperial_designs import order_decay
    decay += order_decay(world, tgt)

    return int(decay)


# ════════════════════════════════════════════════════════════════
# SR-G7 / PB-D1 — THE ARMED PEACE (one reading, five readers)
# ════════════════════════════════════════════════════════════════

def roster_last_battle_turn(world, hegemon: str) -> int:
    """The latest `last_battle_turn` among the hegemon's standing marshals
    (strength above 0) — the clock's OLD reading, kept whole: a stand-down,
    a destroyed corps or a strength of 0 erases the stamp it carried."""
    latest = 0
    for m in world.marshals.values():
        if m.nation != hegemon or getattr(m, "strength", 0) <= 0:
            continue
        latest = max(latest, int(getattr(m, "last_battle_turn", -1) or -1))
    return latest


def last_battle_turn_of(world, hegemon: str) -> int:
    """S14E-35 — THE SEAM of the armed peace's clock: the turn of the court's
    last battle, the max of the world's own record
    (`world.last_battle_turn_by_nation`, written at the stamp sites by
    `stamp_battle_turn`) and the standing roster's stamps. A marshal who
    stood down or fell no longer takes the court's battle history with him
    (sea #13: the count jumped 6 -> 16 in one turn). The series arm swaps
    this one function for `roster_last_battle_turn` — the old behaviour; an
    old save without the store reads exactly as it did."""
    stored = int(((getattr(world, "last_battle_turn_by_nation", None) or {})
                  .get(hegemon, 0)) or 0)
    return max(stored, roster_last_battle_turn(world, hegemon))


def hegemon_quiet_turns(world, hegemon: str, ahead: int = 0) -> int:
    """Turns since the hegemon's last battle — the court's latest battle
    (`last_battle_turn_of`; both sides of a battle stamp it, so a defence
    restarts the count too). A court that never fought counts from the
    boot. `ahead` reads the count as it will stand that many turns on, with
    no battle in between (SF7-X45: the tick reads it one turn on)."""
    turn = int(getattr(world, "current_turn", 0) or 0) + int(ahead)
    return max(0, turn - last_battle_turn_of(world, hegemon))


def armed_peace_reading(world, ahead: int = 0) -> Dict[str, Any]:
    """The ONE reading of the Armed Peace (SR-G7 / PB-D1, gate §6.2):

        holds       the four-part predicate
        reason      why not, when it does not ("lever" / "no_hegemon" /
                    "league" / "nobody_left" / "congress")
        hegemon     the court watched (the largest bloc's leader)
        share       its bloc's share of Europe's power
        quiet_turns turns since its last battle
        fuse_turns_left   turns until the rise begins (0 once it has)
        rise        the alarm added this tick by the fuse (0 before it)
        watch       the floor the alarm holds at
        gate        the brewing gate the rise climbs to
        courts      the courts that would consult (qualify for a league)

    Pure: writes nothing. The tick, the RS-16 forecast, the ledger rows,
    the war room and the dispatch beat all read this and nothing else.
    `ahead` (SF7-X45): the reading as the board will stand that many turns
    on with no battle — the forecast reads the next tick's (1); every
    other reader reads today's (0)."""
    out: Dict[str, Any] = {
        "holds": False, "reason": "lever", "hegemon": None, "share": 0.0,
        "quiet_turns": 0, "fuse_turns_left": int(ARMED_PEACE_FUSE_TURNS),
        "rise": 0, "watch": int(ARMED_PEACE_WATCH), "gate": int(THREAT_BREWING_MIN),
        "courts": [],
    }
    if not THE_ARMED_PEACE:
        return out
    hegemon, share = _identify_max_bloc_share(world)
    out["hegemon"] = hegemon
    out["share"] = float(share or 0.0)
    if hegemon is None or float(share) < ARMED_PEACE_SHARE_FLOOR:
        out["reason"] = "no_hegemon"
        return out
    player = getattr(world, "player_nation", "France")
    coalition = getattr(world, "active_coalition", None)
    if coalition and (coalition.get("target_nation") or player) == hegemon:
        out["reason"] = "league"
        return out
    brewing = getattr(world, "coalition_brewing", None)
    if brewing and (brewing.get("target_nation") or player) == hegemon:
        out["reason"] = "league"
        return out
    if no_court_left_to_alarm(world, hegemon):
        out["reason"] = "nobody_left"
        return out
    if hegemon == player:
        from backend.game_logic import congress as _congress
        if _congress.sitting(world):
            out["reason"] = "congress"
            return out
    out["holds"] = True
    out["reason"] = ""
    gate = int(brewing_gate(world, hegemon))
    out["gate"] = gate
    quiet = hegemon_quiet_turns(world, hegemon, ahead=ahead)
    out["quiet_turns"] = int(quiet)
    out["fuse_turns_left"] = int(max(0, ARMED_PEACE_FUSE_TURNS - quiet))
    out["rise"] = int(ARMED_PEACE_RISE) if quiet >= ARMED_PEACE_FUSE_TURNS else 0
    out["courts"] = list(get_qualifying_nations(world, target=hegemon))
    return out


def armed_peace_watch_label(world, reading: Dict[str, Any]) -> str:
    """The watch row's label: 'Europe watches — the French bloc leads 40%
    of Europe's power (the alarm holds at 45)'."""
    from backend.display_names import nation_adjective
    hegemon = str(reading.get("hegemon") or "")
    try:
        adjective = nation_adjective(hegemon) if hegemon else "the hegemon's"
    except Exception as exc:
        report(exc, "coalition.armed_peace_watch_label: nation_adjective")
        adjective = hegemon
    pct = int(round(float(reading.get("share", 0.0)) * 100))
    return (f"Europe watches — the {adjective} bloc leads {pct}% of Europe's "
            f"power (the alarm holds at {int(reading.get('watch', ARMED_PEACE_WATCH))})")


def armed_peace_decay(reading: Dict[str, Any], target: str, level: int,
                      decay: int) -> int:
    """The decay the tick actually applies to `target`'s slot under the
    reading: the gross decay, clamped so the slot never falls below the
    watch while the Armed Peace holds for that court (and none at all
    once it stands at or under the watch). The tick and the RS-16
    forecast both call this, so they cannot disagree."""
    decay = int(max(0, decay))
    if decay <= 0:
        return 0
    if not reading.get("holds") or reading.get("hegemon") != target:
        return int(min(decay, max(0, int(level))))
    if int(reading.get("rise", 0)) > 0:
        # THE FUSE HAS LAPSED: the courts re-arm and the alarm only climbs —
        # no decay on the hegemon's slot below the brewing gate, and the
        # gate itself is the floor above it ("… until it reaches the
        # brewing gate, where it holds"). Measured on the first cut: a +3
        # ADDED above a fixed floor was undone by the next tick's decay back
        # to 45 (CMD-A oscillated 48 / 50 / 47) and the gate was never
        # reached.
        gate = int(reading.get("gate", THREAT_BREWING_MIN))
        if int(level) <= gate:
            return 0
        return int(min(decay, int(level) - gate))
    watch = int(reading.get("watch", ARMED_PEACE_WATCH))
    if int(level) <= watch:
        return 0
    return int(min(decay, int(level) - watch))


def armed_peace_rise(reading: Dict[str, Any], target: str, level: int) -> int:
    """The fuse's rise this tick for `target`: +ARMED_PEACE_RISE once the
    fuse has lapsed, never past the brewing gate."""
    if not reading.get("holds") or reading.get("hegemon") != target:
        return 0
    rise = int(reading.get("rise", 0))
    if rise <= 0:
        return 0
    gate = int(reading.get("gate", THREAT_BREWING_MIN))
    return int(max(0, min(rise, gate - int(level))))


# ════════════════════════════════════════════════════════════════
# §3b. QUALIFYING NATIONS
# ════════════════════════════════════════════════════════════════

def peace_with_target_is_fresh(nation: str, world, target: str) -> bool:
    """Did `nation` conclude a war against `target` inside the floor?

    PR-1. Derived, never stored: a war instance keeps `ended_turn` and a
    durable `participant_meta[n]["side"]`, and a court that left early keeps
    its own `exited_turn` — which is the pair's real peace date whenever it
    is present. Opposite sides are REQUIRED, so two co-belligerents who were
    never at war with each other are not exempted from a coalition against
    one of them.

    The PAIR is asked first and the war second. PR-1b (review round,
    September 12 2026): the first cut read only `exited_turn` / `ended_turn`,
    and `resolve_pair_to_resolved` stamps those only when a court — or the
    whole war — has NO remaining active pair. The shipped 1805 board is ONE
    merged instance carrying seven pairs into which France's satellites
    cascade, so an ordinary BILATERAL France-X peace always leaves X
    attached and the exemption never fired: measured, France signs with
    Britain and `qualifies_for_coalition('Britain')` is still True on the
    same turn. `diplo_key_meta[pair]["resolved_turn"]` is the per-pair fact
    that route DOES stamp, and it is read first.

    Only LIVE `war_instances` are scanned. The archive is unreachable by
    construction — a war is archived at `turn - ended_turn >=
    ARCHIVE_RETENTION_TURNS` (10), which is already outside any floor worth
    setting — so scanning it was a growing, append-only walk that could
    never return True. Measured before removal: 0 archived instances at
    turn 40 on the ambient board, and the branch False on every probe.
    """
    return fresh_peace_turns_left(nation, world, target) > 0


def fresh_peace_turns_left(nation: str, world, target: str) -> int:
    """The turns left on PR-1's fresh-peace floor between `nation` and
    `target` — 0 when no peace between them is fresh. The ONE rule: the
    coalition gate (`peace_with_target_is_fresh`) is this > 0, and SF-LB-3's
    league rows quote it ("bound by her peace with us N more turns"). The
    pair is asked first and the war second, as the gate always did."""
    turn = int(getattr(world, "current_turn", 0) or 0)

    def _left(value) -> int:
        if value is None:
            return 0
        elapsed = turn - int(value)
        return (FRESH_PEACE_FLOOR_TURNS - elapsed
                if 0 <= elapsed < FRESH_PEACE_FLOOR_TURNS else 0)

    best = 0
    pair_key = world._make_diplo_key(str(nation), str(target))
    for inst in (getattr(world, "war_instances", {}) or {}).values():
        pair_meta = ((inst.get("diplo_key_meta") or {}).get(pair_key) or {})
        if pair_meta.get("pair_status") == "resolved":
            best = max(best, _left(pair_meta.get("resolved_turn")))
        meta = inst.get("participant_meta") or {}
        mine, theirs = meta.get(str(nation)), meta.get(str(target))
        if not mine or not theirs:
            continue
        if mine.get("side") and mine.get("side") == theirs.get("side"):
            continue
        if mine.get("exited_turn") is not None:
            best = max(best, _left(mine.get("exited_turn")))
        else:
            best = max(best, _left(inst.get("ended_turn")))
    return int(best)


def pair_war_quiet_turns(nation: str, world, target: str) -> Optional[int]:
    """Turns since the last war between `nation` and `target` ended —
    None when no ended war between them is on record. The quiet-window
    clock (T2-4, `DYNAMISM_SPEC.md` §2 Tier 2): the same per-pair end
    reads as `fresh_peace_turns_left` above (the pair's resolved record
    first, then the per-nation exit or the instance end on opposite-side
    rows), but over BOTH stores — `war_instances` AND
    `archived_war_instances`. The archive matters HERE and deliberately
    not there: retention (10) exceeds the fresh-peace floor (5), so that
    scan's archive arm was measured dead and removed — while the quiet
    window needs the WITNESS that a war ever ended to outlive retention,
    or a sleep begun at age 8 would flap awake at age 10 for want of
    evidence (the archive deep-copies the whole instance,
    `settlement_helpers.archive_terminal_war_instances`)."""
    turn = int(getattr(world, "current_turn", 0) or 0)
    pair_key = world._make_diplo_key(str(nation), str(target))
    latest: Optional[int] = None

    def _note(value) -> None:
        nonlocal latest
        if value is None:
            return
        end = int(value)
        if latest is None or end > latest:
            latest = end

    live = (getattr(world, "war_instances", {}) or {}).values()
    archived = getattr(world, "archived_war_instances", None) or []
    for inst in list(live) + list(archived):
        if not isinstance(inst, dict):
            continue
        pair_meta = ((inst.get("diplo_key_meta") or {}).get(pair_key) or {})
        if pair_meta.get("pair_status") == "resolved":
            _note(pair_meta.get("resolved_turn"))
        meta = inst.get("participant_meta") or {}
        mine, theirs = meta.get(str(nation)), meta.get(str(target))
        if not mine or not theirs:
            continue
        if mine.get("side") and mine.get("side") == theirs.get("side"):
            continue
        if mine.get("exited_turn") is not None:
            _note(mine.get("exited_turn"))
        else:
            _note(inst.get("ended_turn"))
    if latest is None:
        return None
    return int(turn - latest)


def qualifies_for_coalition(nation: str, world, target: Optional[str] = None,
                            relation_shift: int = 0) -> bool:
    """Check if a nation qualifies for coalition membership (§3b).

    FUN-2: against the player in an armed world the choice is FEAR (past 50,
    a border with France's house or a stake, never France's ally —
    `fear.qualifies_by_fear`), not relations. Otherwise:
    Qualifies if: relation < -10, not vassal, not already at war with the
    coalition's target (default: the player — §4.4b anchor work), and — PR-1
    — has not just concluded a peace with that target.

    IQ-3 review: ``relation_shift`` asks "would it qualify after this much
    relation moved" — the projection of a declaration, which itself costs the
    declarer relation with every court. 0 = the live question, byte-identical.
    """
    tgt = target or world.player_nation
    if nation == tgt:
        return False
    relation = _get_relation(world, tgt, nation) + int(relation_shift)
    if _league_bars(nation, world, tgt):
        return False
    # FUN-2 (row FUN, "conquest with a cost"; SYSTEMS_REFERENCE §240): in a
    # world whose scenario arms the fear rules, the PLAYER's league is
    # chosen by fear — past the line, a border with France's house or a
    # stake in land it holds, never France's ally (`fear.qualifies_by_fear`)
    # — not by relations; `relation_shift` (a declaration's projection) has
    # nothing to move here. The Congress's refusers still qualify whatever
    # their fear (GE-3 §2.5). Other targets keep relations below -10.
    from backend.game_logic import fear as _fear
    if tgt == world.player_nation and _fear.chooses(world):
        if not _fear.qualifies_by_fear(world, nation):
            from backend.game_logic.congress import refuser_qualifies
            if not refuser_qualifies(world, nation, tgt):
                return False
        return not peace_with_target_is_fresh(nation, world, tgt)
    if relation >= -10:
        # GE-3 §2.5: a great power refusing the Congress of Paris qualifies
        # whatever its relation — a court refusing out of fear alone would
        # otherwise never march (False at once when no Congress sits).
        from backend.game_logic.congress import refuser_qualifies
        if not refuser_qualifies(world, nation, tgt):
            return False
    # PR-1: a court that signed yesterday is not marched back out today.
    return not peace_with_target_is_fresh(nation, world, tgt)


def _league_bars(nation: str, world, tgt: str) -> bool:
    """The exclusions `qualifies_for_coalition` reads before relations or
    fear: a vassal, a court already at war with the target, a truce's
    cooldown (EA-19), a court the sitting Congress spares (GE-3)."""
    is_vassal = nation in getattr(world, 'vassals', {})
    already_at_war = _get_diplo_state(world, tgt, nation) == "WAR"
    if is_vassal or already_at_war:
        return True
    # EA-19: a court whose declaration on the target R99 would refuse (the
    # pair cooldown a truce, a settlement or the exhausted-pair exit writes)
    # is not counted for a league it could not declare in.
    if A_TRUCE_BINDS_THE_LEAGUE:
        from backend.game_logic.diplomacy import declaration_cooldown_left
        if declaration_cooldown_left(world, nation, tgt) > 0:
            return True
    # GE-3 review #10/#19/#41: while the Congress sits, a great power that
    # answers it (recognizing, shut out) or holds a truce with the Emperor is
    # never marched into a NEW coalition ('' — dormant — when none sits).
    from backend.game_logic.congress import spared_from_coalition
    if spared_from_coalition(world, nation, tgt):
        return True
    return False


def league_excluded(nation: str, world, target: Optional[str] = None) -> bool:
    """FUN-2: every clause of `qualifies_for_coalition` EXCEPT the choice
    (relations, or fear) — the order card's "would she join once this
    capture lands?" reads the rest as it stands."""
    tgt = target or world.player_nation
    if nation == tgt:
        return True
    if _league_bars(nation, world, tgt):
        return True
    return bool(peace_with_target_is_fresh(nation, world, tgt))


def get_qualifying_nations(world, target: Optional[str] = None,
                           relation_shift: int = 0) -> List[str]:
    """Get all nations that qualify for coalition membership."""
    return [n for n in _get_all_nations(world)
            if qualifies_for_coalition(n, world, target=target,
                                       relation_shift=relation_shift)]


def get_nations_at_war_with_target(world, target: str) -> List[str]:
    """All non-vassal nations currently at war with `target` (§4.4b)."""
    vassals = set(getattr(world, 'vassals', {}).keys())
    result = []
    for n in _get_all_nations(world):
        if n == target or n in vassals:
            continue
        if _get_diplo_state(world, target, n) == "WAR":
            result.append(n)
    return result


def get_nations_at_war_with_france(world) -> List[str]:
    """Get all non-vassal nations currently at war with France."""
    return get_nations_at_war_with_target(world, world.player_nation)


# ════════════════════════════════════════════════════════════════
# §4a. LEADER SELECTION
# ════════════════════════════════════════════════════════════════

def coalition_leadership_score(nation: str, world, european_power: Optional[int] = None,
                               target: Optional[str] = None) -> int:
    """Calculate leadership score for a nation (§4a + §7.4).

    Base: `military//1000 + hostility + authority`. B-Hegemony adds a
    `bloc_share_against` term — the fraction of Continental power this
    nation's bloc commands, weighted ×50. Naturally surfaces the largest
    non-hegemon power as coalition leader.

    §4.4b (AI-4b, Stage D): the hostility anchor is re-keyed to the
    coalition's TARGET — the one binding the spec flags as a semantics
    change rather than a default. `target=None` reads the player, so every
    existing anti-France call is byte-identical.

    Args:
        nation: the candidate nation
        world: WorldState
        european_power: optional precomputed total power. Computed once per
            scoring pass at the caller level (see `select_coalition_leader`)
            to avoid re-computing per candidate.
        target: the nation the coalition is against (default: the player).
    """
    tgt = target or world.player_nation
    military = sum(m.strength for m in world.marshals.values()
                   if m.nation == nation and m.strength > 0) // 1000
    hostility = abs(_get_relation(world, tgt, nation))
    authority = getattr(world, 'nation_authority', {}).get(nation, 60)
    score = int(military + hostility + authority)

    # B-Hegemony §7.4: bloc_share_against additive term
    if european_power is None:
        european_power = sum(power_score(n, world) for n in world.get_active_nations())
    if european_power > 0:
        bloc_share = bloc_power(nation, world) / european_power
        score += int(bloc_share * 50)

    return int(score)


def select_coalition_leader(members: List[str], world,
                            target: Optional[str] = None) -> str:
    """Select coalition leader from members (§4a).

    Highest leadership score. Tiebreak: most marshals, then alphabetical.
    """
    if not members:
        return ""

    # Compute european_power ONCE per scoring pass (§7.4 caller-level helper)
    european_power = sum(power_score(n, world) for n in world.get_active_nations())

    def _sort_key(nation):
        score = coalition_leadership_score(nation, world, european_power=european_power,
                                           target=target)
        marshal_count = sum(1 for m in world.marshals.values()
                           if m.nation == nation and m.strength > 0)
        # Negative for descending sort, nation for ascending alpha tiebreak
        return (-score, -marshal_count, nation)

    return sorted(members, key=_sort_key)[0]


# ════════════════════════════════════════════════════════════════
# §4c. STRATEGIC POSTURE
# ════════════════════════════════════════════════════════════════

def calculate_coalition_war_score(world) -> int:
    """Calculate weighted-average coalition war score (§4c).

    Weighted by each member's current army size.
    """
    coalition = world.active_coalition
    if not coalition:
        return 0

    # §4.4b: the war score is measured against the coalition's own target
    # (the stored `target_nation` key — France on every legacy record).
    france = coalition.get("target_nation") or world.player_nation
    members = coalition.get("members", [])
    total_weight = 0
    weighted_sum = 0

    for member in members:
        army_size = sum(m.strength for m in world.marshals.values()
                        if m.nation == member and m.strength > 0)
        from backend.game_logic.diplomacy import get_war_score_for
        france_ws = get_war_score_for(world, france, member)
        # Coalition wants NEGATIVE France scores (positive = coalition winning)
        weighted_sum += (-france_ws) * army_size
        total_weight += army_size

    if total_weight == 0:
        return 0

    return int(weighted_sum // total_weight)


def get_coalition_posture(world) -> str:
    """Determine coalition strategic posture (§4c).

    Returns: "aggressive", "defensive", or "cautious"
    """
    coalition = world.active_coalition
    if not coalition:
        return "defensive"

    coalition_ws = calculate_coalition_war_score(world)
    leader = coalition.get("leader", "")

    # Get leader personality from their diplomat
    leader_personality = _get_leader_personality(leader, world)

    # Leader personality overrides (§4c)
    if leader_personality in ("aggressive", "reckless"):
        # Aggressive leader: stays aggressive until war score < -20
        if coalition_ws >= -20:
            return "aggressive"
        else:
            return "cautious"
    elif leader_personality in ("cautious", "professional"):
        # Cautious leader: needs war score > +30 for aggressive
        if coalition_ws > 30:
            return "aggressive"
        elif coalition_ws >= -10:
            return "defensive"
        else:
            return "cautious"

    # Default thresholds
    if coalition_ws > 10:
        return "aggressive"
    elif coalition_ws >= -10:
        return "defensive"
    else:
        return "cautious"


def _get_leader_personality(nation: str, world) -> str:
    """Get the diplomatic personality of a nation's representative."""
    diplomats = getattr(world, 'diplomats', {})
    diplomat = diplomats.get(nation)
    if diplomat:
        return getattr(diplomat, 'personality', 'loyalist')
    return "loyalist"


# ════════════════════════════════════════════════════════════════
# §4e. COALITION SUBSIDY (the paymaster — NA-3 §5.7 generalization)
# ════════════════════════════════════════════════════════════════

def get_british_subsidy_recipient(world) -> Optional[str]:
    """Find the coalition partner to receive the paymaster's subsidy (§4e).

    NA-3 §5.7: the payer is resolved via `agendas.get_paymaster_nation` —
    any coalition member with a live authored `paymaster` posture (GR5;
    deckless legacy worlds keep the historical Britain literal + 500-gold
    gate byte-identically). Recipient = the member with the lowest relation
    to the payer, minimum > -20. Function name kept for its import surface.
    """
    coalition = world.active_coalition
    if not coalition:
        return None

    from backend.game_logic.agendas import get_paymaster_nation
    payer = get_paymaster_nation(world)
    if payer is None:
        return None

    members = coalition.get("members", [])
    target = coalition.get("target_nation") or getattr(
        world, "player_nation", "France")

    # Find partner with lowest relation to the payer (min > -20)
    best = None
    best_relation = 200  # Higher than any possible relation

    from backend.game_logic.instruments import standing_sponsorship_amount
    from backend.game_logic.agendas import get_paymaster_subsidy_amount
    subsidy = int(get_paymaster_subsidy_amount(world, payer))

    for member in members:
        if member == payer:
            continue
        # AI-2e (§3.7): the paymaster duel. A member the coalition's
        # TARGET has bought is not worth funding — outbid when the
        # rival's standing directed sponsorship matches the subsidy
        # (the D5 record is the bid), or bought off outright when a
        # live compensation bargain stands. Boot byte-identical: both
        # stores are empty until an instrument is granted.
        if standing_sponsorship_amount(world, target, member) >= subsidy:
            continue
        if any(r.get("payer") == target and r.get("recipient") == member
               for r in getattr(world, "compensation_bargains", []) or []):
            continue
        # EA-12 (the economy audit, October 5, 2026): the war subsidy pays a
        # court that FIGHTS — never one with no army in the field.
        if A_SUBSIDY_PAYS_A_COURT_THAT_FIGHTS and not fields_an_army(world, member):
            continue
        rel = _get_relation(world, payer, member)
        if rel > -20 and rel < best_relation:
            best = member
            best_relation = rel

    return best


# EA-12 "A subsidy pays a court that fights" (the economy audit, October 5,
# 2026): on the commanded arm Britain's purse paid Sardinia 13,000 gold over
# forty turns — a court with no army in the field — while its fighting allies
# went short. The paymaster's war subsidy and the AI's sponsor branch pay only
# a court that fields a corps. The player may still sponsor whom he likes.
A_SUBSIDY_PAYS_A_COURT_THAT_FIGHTS = True


def fields_an_army(world, nation: str) -> bool:
    """EA-12: does `nation` field a corps of its own (free, with men)?"""
    return any(m.nation == nation and m.strength > 0
               and not getattr(m, "captured_by", "")
               for m in world.marshals.values())


def projected_paymaster_subsidy(world) -> Optional[Dict]:
    """EA-1: the paymaster's war subsidy the next advance would pay —
    `{"payer", "recipient", "amount", "kind": "paymaster"}` — or None. The
    ONE planner: `_process_british_subsidy` pays exactly this, and the
    ledger's projection quotes it. Pure read."""
    from backend.game_logic.agendas import (
        get_paymaster_nation, get_paymaster_subsidy_amount,
    )
    payer = get_paymaster_nation(world)
    if payer is None:
        return None
    recipient = get_british_subsidy_recipient(world)
    if not recipient:
        return None
    subsidy = int(get_paymaster_subsidy_amount(world, payer))
    if int(world.nation_gold.get(payer, 0)) < subsidy:
        return None
    return {"payer": payer, "recipient": recipient, "amount": subsidy,
            "owed": subsidy, "kind": "paymaster", "turns_remaining": 0}


def _process_british_subsidy(world) -> List[Dict]:
    """Process the paymaster subsidy (§4e / NA-3 §5.7): base 200g/turn to
    the lowest-relation partner, treasury-escalated on deck worlds
    (300 above 4,000 / 400 above 8,000, cap 400 — Pitt's hoard finds its
    historical outlet; EC-W2 makes sitting on it expensive).

    Imperial Settlement B2: emits one `war_support_delivered` event per
    qualifying transfer with `source="coalition_subsidy"`, attributed to a
    deterministic war_id via `resolve_british_subsidy_war_id` (impl plan B2
    §British subsidy bullets / spec §9.2 line 676). When no eligible war can
    be resolved, the support event is logged unattributed (no contribution
    accrual). The event `type` stays "british_subsidy" for wire-compat; the
    payer rides the new `payer` field and the message copy.
    """
    events = []
    plan = projected_paymaster_subsidy(world)
    if plan is None:
        return events
    payer, recipient, subsidy = plan["payer"], plan["recipient"], int(plan["amount"])
    payer_gold = world.nation_gold.get(payer, 0)

    # IQ1-2 (3): NOT in `Spent` — a per-turn obligation, not a purchase.
    # EA-1 (October 5, 2026): on the signed "Subsidies" Net line, both sides.
    world.nation_gold[payer] = int(payer_gold - subsidy)
    recipient_gold = world.nation_gold.get(recipient, 0)
    world.nation_gold[recipient] = int(recipient_gold + subsidy)
    from backend.game_logic.instruments import record_subsidy_transfer
    record_subsidy_transfer(world, payer, recipient, subsidy, "paymaster")

    # +5 relation between payer and recipient
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    modify_relation_booked(world, payer, recipient, 5, "paymaster_subsidy")

    from backend.game_logic.war_contribution import (
        accrue_support_event,
        resolve_british_subsidy_war_id,
    )
    war_id, source_detail = resolve_british_subsidy_war_id(
        world, recipient=recipient, supporter=payer,
    )
    accrue_support_event(
        world,
        war_id=war_id,
        supporter=payer,
        recipient=recipient,
        support_kind="subsidy",
        value=int(subsidy),
        source="coalition_subsidy",
        source_detail=source_detail,
        turn=int(getattr(world, "current_turn", 0) or 0),
    )

    events.append({
        "type": "british_subsidy",
        "recipient": recipient,
        "payer": payer,
        "amount": int(subsidy),
        "war_id": war_id,
        "subsidy_source_detail": source_detail,
        "message": f"{payer} subsidizes {recipient} with {subsidy} gold.",
    })
    # AI-2e (§3.7): the subsidy is VISIBLE — "today the most
    # consequential fact about why Austria will not settle is
    # invisible." Campaign log + dispatch, beside the terminal line.
    world.log_event({
        "type": "british_subsidy",
        "payer": payer,
        "recipient": recipient,
        "amount": int(subsidy),
        "turn": int(getattr(world, "current_turn", 0) or 0),
    })
    from backend.game_logic.dispatch import queue_dispatch_event
    queue_dispatch_event(world, "paymaster_subsidy",
                         {"nation": recipient, "payer": payer,
                          "amount": int(subsidy)}, "always")
    return events


# ════════════════════════════════════════════════════════════════
# §5b. CONVERGENCE BIAS
# ════════════════════════════════════════════════════════════════

def get_convergence_bias(posture: str) -> int:
    """Get convergence bias for P7 movement scoring (§5b).

    Returns score bonus for regions adjacent to French territory.
    """
    if posture == "aggressive":
        return 12
    elif posture == "defensive":
        return 4
    elif posture == "cautious":
        return 0
    return 8  # Default


# ════════════════════════════════════════════════════════════════
# §5c. HISTORICAL FRICTION
# ════════════════════════════════════════════════════════════════

def get_coalition_friction(nation_a: str, nation_b: str, world) -> float:
    """Get friction multiplier between coalition members (§5c).

    Returns 1.0 (full coordination) to 0.25 (near-hostile allies).
    Caller must int() the final result per Golden Rule #2.
    """
    if nation_a == nation_b:
        return 1.0

    mutual_relation = _get_relation(world, nation_a, nation_b)
    if mutual_relation >= 30:
        return 1.0
    elif mutual_relation >= 0:
        return 0.75
    elif mutual_relation >= -20:
        return 0.5
    else:
        return 0.25


# ════════════════════════════════════════════════════════════════
# §6a. COALITION LOYALTY PENALTY
# ════════════════════════════════════════════════════════════════

def get_coalition_loyalty_penalty(nation: str, world) -> int:
    """The §6a coalition-loyalty FORMULA — `min(-15 + war_exhaustion // 10, 0)`
    for a league member, halved under the §6c wedge (the member dislikes the
    leader).

    PC-F20 (S13e part 3, October 16, 2026): this module is the formula's
    HOME and the ONE source of its numbers (`COALITION_LOYALTY_BASE`); the
    LIVE wire the bilateral formula reads is `ai_diplomacy.coalition_loyalty_
    penalty` (S13e part 1), which reads the constant from here and gates the
    charge on the member's OWN readiness (0 once it would sue on its own
    account — P1's break-ranks clause), so a member's acceptance obeys the
    same loyalty its offers obey. The §6c wedge stays here, recorded and not
    adopted by the live wire (adopting it would halve Russia's charge on the
    Vienna-held board, re-opening part 1's pin). This function is read by the
    C1 pins and by nothing live.

    Returns negative int (0 or less).
    """
    coalition = world.active_coalition
    if not coalition:
        return 0

    if nation not in coalition.get("members", []):
        return 0

    we = world.war_exhaustion.get(nation, 0)
    penalty = min(COALITION_LOYALTY_BASE + we // 10, 0)

    # §6c: Diplomatic wedge — halve penalty if target dislikes leader
    leader = coalition.get("leader", "")
    if leader and leader != nation:
        leader_relation = _get_relation(world, nation, leader)
        if leader_relation < 10:
            penalty = penalty // 2  # Halve (rounds toward zero)

    return int(penalty)


# ════════════════════════════════════════════════════════════════
# §6b. WAR EXHAUSTION FROM BATTLE
# ════════════════════════════════════════════════════════════════

def add_war_exhaustion_from_battle(nation: str, casualties: int, world) -> int:
    """Add war exhaustion from battle casualties (§10a).

    +casualties // 1000, capped at +20 per battle.
    Returns new war exhaustion for the nation.
    """
    we_gain = min(casualties // 1000, WAR_EXHAUSTION_BATTLE_CAP)
    if we_gain <= 0:
        return world.war_exhaustion.get(nation, 0)

    current = world.war_exhaustion.get(nation, 0)
    new_val = min(current + we_gain, WAR_EXHAUSTION_MAX)
    world.war_exhaustion[nation] = int(new_val)

    # S4: Dispatch when WE crosses thresholds
    _WE_THRESHOLDS = [20, 40, 60, 80]
    dispatched = world.we_dispatched_thresholds
    last_threshold = dispatched.get(nation, 0)
    # The high-water re-arms once exhaustion has ebbed back under it (the
    # October 27, 2026 sweep): before, a nation whose weariness fell at a
    # peace and climbed again in a new war never crossed "20" a second
    # time on the dispatch - the memory was cleared only when a league
    # dissolved.
    # A full band (20) of hysteresis: a weariness hovering about a mark
    # (25, 15, 25 …) is not told "nears breaking point" at every crossing.
    last_threshold = rearm_exhaustion_mark(current, last_threshold, _WE_THRESHOLDS)
    dispatched[nation] = last_threshold
    for threshold in _WE_THRESHOLDS:
        if new_val >= threshold > current and threshold > last_threshold:
            from backend.game_logic.dispatch import queue_dispatch_event
            queue_dispatch_event(world, "diplomatic_we_threshold",
                                {"nation": nation, "we": int(new_val), "threshold": threshold},
                                "always")
            dispatched[nation] = threshold
            break

    return int(new_val)


def add_war_exhaustion_from_draw(world, attacker_nation: str, defender_nation: str,
                                 attacker_dead: int, defender_dead: int) -> Dict[str, int]:
    """S14E-X245 / S14E-D22 (S14f p3, October 25, 2026): THE SEAM of a DRAWN
    battle's weariness - each side accrues war exhaustion on its OWN dead.

    The won/lost arms (`_post_combat_pipeline` step 13 and the auto-charge's
    mirror) are keyed on who won, and only the LOSER pays its dead: a
    stalemate - the Great Battle of Tyrol, 7,673 French and 6,020 Austrian
    dead, 8,796 on the day's ledger - left both courts' war exhaustion at 0 / 0
    while a lost battle of a tenth the blood would have moved one. A drawn
    battle counts as a battle wherever one is counted (S14E-D20's line); a
    stalemate has no loser to pay, so it has two: each side bears its own dead
    through `add_war_exhaustion_from_battle` (ONE formula - `casualties //
    1000`, capped at +20 a battle, the threshold dispatches included - never a
    copy).

    The gate mirrors the won arms'. Europe (the running game): both sides pay,
    France's included (the EC-W2 / AI-4c third-party arms). The legacy board
    (N1: its combat pins stand): only where France fought, and France only as
    the ATTACKER - the won arms' own reach there (the France-as-defender arm
    is Europe-scoped). Returns {nation: new war exhaustion} for the sides that
    paid. The series arm holds it DOWN with
    `backend.game_logic.coalition:add_war_exhaustion_from_draw=
    lambda *a, **k: {}` - today's behaviour (a draw accrues nothing)."""
    france = getattr(world, "player_nation", None)
    europe = getattr(world, "sovereign_map", "legacy") == "europe"
    paid: Dict[str, int] = {}
    for nation, dead in ((attacker_nation, attacker_dead),
                         (defender_nation, defender_dead)):
        if not nation:
            continue
        if not europe:
            if france not in (attacker_nation, defender_nation):
                continue
            if nation == france and nation != attacker_nation:
                continue
        paid[nation] = add_war_exhaustion_from_battle(
            nation, int(max(0, int(dead or 0))), world)
    return paid


def add_coalition_shock(defeated_nation: str, world) -> None:
    """Add +5 WE to other coalition members when one is defeated (§6b)."""
    coalition = world.active_coalition
    if not coalition:
        return

    if defeated_nation not in coalition.get("members", []):
        return

    for member in coalition["members"]:
        if member == defeated_nation:
            continue
        current = world.war_exhaustion.get(member, 0)
        world.war_exhaustion[member] = int(min(current + 5, WAR_EXHAUSTION_MAX))


# ════════════════════════════════════════════════════════════════
# §3e. COALITION FORMATION
# ════════════════════════════════════════════════════════════════

def brew_follows_formation() -> bool:
    """T0-F (GR-4 / GR-39, the November 6, 2026 review): the brew reads the
    league's own formation gate — no brew a formation cannot follow. Up
    (True): a brew starts only when the set `form_coalition` would count
    (`a_league_the_brew_could_form`) reaches two members, and a formation
    that fails at the countdown's expiry rests the chanceries
    (`COALITION_COOLDOWN_TURNS` on the one cooldown — §7c's threat-90
    override still clears it for a France emergency) and says the effort
    collapsed. Down (False): a one-court brew against a hegemon is
    announced, cannot form, cancels without a cooldown and is re-announced
    every `BREWING_COUNTDOWN` turns forever (friedland T18/21/24/27/30,
    jena T22/28/31/34/37 — the November 6 review's evidence)."""
    return True


def a_league_the_brew_could_form(world, qualifying: List[str],
                                 target: str) -> bool:
    """T0-F (GR-4 / GR-39): the formation's own member rule read at the
    BREW — the qualifying courts plus the non-vassal courts already at war
    with the target (the player removed on a non-player target, §16.1-8),
    two or more, exactly as `form_coalition` counts `all_members` before
    it declares anything. A brew below that bar is a CRITICAL-looking
    notice the player reads three turns running for a league that can
    never exist."""
    if not qualifying:
        return False
    already_at_war = _league_at_war_members(world, target)
    if target != world.player_nation:
        already_at_war = [n for n in already_at_war
                          if n != world.player_nation]
        qualifying = [n for n in qualifying if n != world.player_nation]
    from backend.game_logic import fear as _fear
    return len(set(already_at_war + qualifying)) >= _fear.league_min(world, target)


def _league_at_war_members(world, target: str) -> List[str]:
    """The courts already at war with `target` that a forming league takes
    in. FUN-2: against France in an armed world, only those with a border
    with France's house or a stake in land it holds — no member without
    one (the brief's measure (a))."""
    already_at_war = get_nations_at_war_with_target(world, target)
    from backend.game_logic import fear as _fear
    if target == world.player_nation and _fear.chooses(world):
        already_at_war = [n for n in already_at_war if _fear.border_or_stake(world, n)]
    return already_at_war


def form_coalition(qualifying_nations: List[str], world,
                   target: Optional[str] = None) -> Dict:
    """Form a coalition against France (§3e).

    qualifying_nations: Nations that meet §3b criteria (will declare war).
    Nations already at war join automatically.

    Returns dict with coalition info and events.
    """
    france = target or world.player_nation

    # 1. Identify all members
    already_at_war = _league_at_war_members(world, france)
    from backend.game_logic import fear as _fear
    _need = _fear.league_min(world, france)
    if france != world.player_nation:
        # §16.1-8: the PLAYER is never enrolled in an eclipse coalition —
        # not even via the already-at-war arm. France fights its own wars
        # by the player's hand; the coalition machinery is a court of AIs.
        already_at_war = [n for n in already_at_war
                          if n != world.player_nation]
        qualifying_nations = [n for n in qualifying_nations
                              if n != world.player_nation]
    new_belligerents = [n for n in qualifying_nations if n not in already_at_war]
    all_members = list(set(already_at_war + qualifying_nations))
    # FUN-2: who declares BY FEAR, read before any declaration moves a relation
    # (a Congress refuser marches for the Congress, never "by fear")
    _afraid_at_formation = ({n for n in new_belligerents if _fear.qualifies_by_fear(world, n)}
                            if france == world.player_nation and _fear.chooses(world) else set())

    # Must have at least 1 qualifying nation (not already at war)
    # AND at least 2 total members (FUN-2: three against France in an armed
    # world — `fear.league_min`)
    if not qualifying_nations or len(all_members) < _need:
        return {"success": False, "message": "Insufficient nations for coalition."}

    # 2. Apply war declarations for new belligerents (lazy import to avoid circular)
    from backend.game_logic.diplomacy import declare_war
    war_events = []
    # PC-F66 (S13e part 3): the league's own declarations fold into ONE war
    # — `newcomer_joins_the_war` reads the forming membership here, since
    # `active_coalition` is set only at step 6.
    world._league_forming = set(all_members)
    for nation in new_belligerents:
        # SFR-DR1 (October 5, 2026, the delegate's ruling): every member
        # declares IN ITS OWN RIGHT, as the player's own declaration does
        # (`diplomatic_executor`, `suppress_unresolved_offensive_cascade`).
        # Before, the first declarer's offensive cascade swept its allies in
        # against France ALONE — measured on CMD-A: Britain declared first,
        # Austria joined only France's war, stayed at PEACE with Bavaria and
        # Saxony, and their closed frontiers walled Vienna in (1 attack in 10
        # turns of war). Declaring in its own right, each member draws
        # France's defensive allies on itself — the target's own
        # call-to-arms, not the transitive spread DG-4 forbids.
        result = declare_war(
            world, nation, france,
            suppress_unresolved_offensive_cascade=THE_LEAGUE_DECLARES_IN_ITS_OWN_RIGHT)
        if result.get("success"):
            war_events.append(result)
            # OCT27-D7 (S14i): the target's guarantors answer the league too.
            from backend.game_logic.instruments import honour_on_road
            honour_on_road(world, nation, france)
    world._league_forming = set()
    if A_FAILED_DECLARATION_IS_NOT_A_MEMBER and new_belligerents:
        # SFR-DR1 rider: a court whose declaration FAILED is not at war with
        # the target and is not a member (measured: Sweden's own declaration
        # refused as `war_instance_side_conflict`, yet it was listed in the
        # league it never joined).
        at_war_now = set(get_nations_at_war_with_target(world, france))
        all_members = [n for n in all_members
                       if n in at_war_now or n not in new_belligerents]
        if A_LEAGUE_NEEDS_TWO_MEMBERS and len(all_members) < _need:
            # EA-19's rider: the gate above was "at least 2 members" BEFORE
            # the failed declarations were dropped; a league they leave with
            # one court (or none) is no league. A declaration that carried
            # stands as that court's own war — nothing is undone; no league
            # is named, counted or announced.
            return {"success": False,
                    "message": "Insufficient nations for coalition — the declarations failed."}

    # AI-4a step 5: declare_war now credits the AGGRESSOR's own threat slot
    # (a coalition member declaring on the target accrues a transient +20 in
    # its own slot, which decays; the TARGET's slot is untouched by these).

    # EC-2: Void any in-transit proposal to a nation joining the coalition
    pit = getattr(world, 'proposal_in_transit', None)
    voided_proposal_nation = None
    if pit:
        pit_target = pit.get("target", "")
        if pit_target in all_members:
            voided_proposal_nation = pit_target
            world.proposal_in_transit = None
            # Restore Talleyrand if he was carrying this proposal
            if getattr(world, 'talleyrand_state', '') == "IN_TRANSIT":
                mission = getattr(world, 'active_diplomatic_mission', None)
                if mission and not mission.get("completed"):
                    world.talleyrand_state = "ON_MISSION"
                    mission["paused"] = False
                else:
                    world.talleyrand_state = "IDLE"
            # FINAL-1: Refund DP spent on the voided proposal (dp_cost stored at top level)
            from backend.game_logic.diplomacy import refund_envoy_dp
            refund_envoy_dp(world, pit)

    # 3. United cause: +10 relation between all coalition members
    # (S14E-X37: booked on a live mission's pair — an UNDERMINE on two
    # members is the case — the writes themselves unchanged)
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    for i, m1 in enumerate(all_members):
        for m2 in all_members[i + 1:]:
            modify_relation_booked(world, m1, m2, 10, "coalition_cause")

    # 4. Select leader and determine posture
    leader = select_coalition_leader(all_members, world, target=france)
    world.coalition_count += 1

    # 5. Build coalition name (§3f)
    ordinal = coalition_ordinal(world.coalition_count)
    from backend.display_names import nation_adjective
    leader_label = nation_adjective(leader)
    if world.coalition_count == 1:
        name = f"The {leader_label} Coalition"
    else:
        name = f"The {ordinal} {leader_label} Coalition"

    # GE-1: the campaign's own record — a league against the PLAYER (never
    # an eclipse league aimed at another court). Display only (GR6).
    if france == getattr(world, "player_nation", None):
        from backend.game_logic.game_end import count_coalition
        count_coalition(world, name)

    # 6. Set active coalition
    world.active_coalition = {
        "id": f"coalition_{world.current_turn}",
        "name": name,
        "target_nation": france,
        "leader": leader,
        "members": sorted(all_members),
        "formed_turn": int(world.current_turn),
        "strategic_posture": "defensive",  # Will be updated immediately
        "posture_last_updated": int(world.current_turn),
    }
    # FUN-2: the members that declared BY FEAR (the new belligerents of a
    # league against France in an armed world) — the ones whose fear can
    # fade them home (`fear.faded_home`). A court already at war marched
    # for its own reasons and keeps its own war.
    if france == world.player_nation and _fear.chooses(world):
        world.active_coalition["by_fear"] = sorted(
            n for n in new_belligerents
            if n in all_members and n in _afraid_at_formation)

    # WPS-A: Coalition members get a collective purpose once coalition context exists.
    from backend.game_logic.diplomacy import assign_coalition_war_objective
    for member in all_members:
        assign_coalition_war_objective(world, member, france)

    # Clear brewing state
    world.coalition_brewing = None

    # R51 + R12C: Void pending/queued dialogues targeting coalition members
    world.dialogue_manager.remove_matching(
        lambda d: d.get("target_nation", "") in all_members
    )

    # Update posture based on current war scores
    posture = get_coalition_posture(world)
    world.active_coalition["strategic_posture"] = posture
    world.active_coalition["posture_last_updated"] = int(world.current_turn)

    # 7. Calculate combined strength for popup
    combined_strength = sum(
        m.strength for m in world.marshals.values()
        if m.nation in all_members and m.strength > 0
    )

    # R84: Dismiss superseded TENSION/MURMURS notifications on coalition formation
    world.notifications.dismiss_by_type(COALITION_THREAT_TENSION)
    world.notifications.dismiss_by_type(COALITION_MURMURS)
    # DDB-46 (Pre-Deploy S13b part 4): and the brewing card — its state
    # ended here ("Coalition Brewing — 1 turn" stood beside the declaration
    # it had counted down to, conquest #9).
    world.notifications.dismiss_by_type(COALITION_BREWING)

    # 8. Notification. Stage D review fix [r6]: an ECLIPSE coalition names
    # its target and drops to NORMAL priority — the copy must never imply
    # the player is under declaration.
    from backend.display_names import humanize_entity_name as _hum
    if france == world.player_nation:
        _decl_body = (f"{name} has declared war. Leader: {leader}. "
                      f"Members: {', '.join(sorted(all_members))}. "
                      f"Combined strength: {int(combined_strength):,}.")
        _decl_priority = NotificationPriority.CRITICAL
    else:
        _decl_body = (f"{name} has declared war on {_hum(france)}. "
                      f"Leader: {leader}. "
                      f"Members: {', '.join(sorted(all_members))}. "
                      f"Combined strength: {int(combined_strength):,}.")
        _decl_priority = NotificationPriority.NORMAL
    world.notifications.add(create_notification(
        COALITION_DECLARED,
        _decl_priority,
        f"{name} Declared!",
        _decl_body,
        int(world.current_turn),
        details={
            "coalition_name": name,
            "leader": leader,
            "members": sorted(all_members),
            "posture": posture,
            "combined_strength": int(combined_strength),
            "target_nation": france,
        },
    ))

    # 9. Log event
    world.log_event({
        "type": "coalition_declared",
        "coalition_name": name,
        "leader": leader,
        "members": sorted(all_members),
        "posture": posture,
        "threat_level": int(world.threat_by_target.get(france, 0)),
        "target_nation": france,
    })

    # R83: Dispatch event for coalition formation (target-aware — the
    # anti-France template keeps its exact legacy copy).
    from backend.game_logic.dispatch import queue_dispatch_event
    if france == world.player_nation:
        queue_dispatch_event(world, "diplomatic_coalition_formed", {
            "member_list": ", ".join(sorted(all_members)),
        }, "always")
    else:
        queue_dispatch_event(world, "diplomatic_coalition_formed_other", {
            "member_list": ", ".join(sorted(all_members)),
            "target": _hum(france),
        }, "always")

    # EC-2: Log voided proposal
    if voided_proposal_nation:
        world.log_event({
            "type": "proposal_voided_by_coalition",
            "target": voided_proposal_nation,
            "message": f"Envoy to {voided_proposal_nation} recalled — they joined the coalition.",
        })

    # 10. Build legacy coalition popup payload for result consumers only.
    # The live UI now uses the persistent notification rail instead of the
    # popup queue, so do not occupy a popup slot with this informational event.
    member_details = []
    for m in sorted(all_members):
        m_strength = sum(
            marshal.strength for marshal in world.marshals.values()
            if marshal.nation == m and marshal.strength > 0
        )
        m_we = int(world.war_exhaustion.get(m, 0))
        member_details.append({
            "nation": m,
            "strength_display": f"{int(m_strength):,}",
            "war_exhaustion": int(m_we),
        })
    coalition_popup = {
        "coalition_name": name,
        "leader": leader,
        "posture": posture,
        "members": member_details,
        "combined_strength_display": f"{int(combined_strength):,}",
        "threat_level": int(world.threat_level),
    }

    result = {
        "success": True,
        "coalition_name": name,
        "leader": leader,
        "members": sorted(all_members),
        "posture": posture,
        "combined_strength": int(combined_strength),
        "new_belligerents": new_belligerents,
        "war_events": war_events,
        "coalition_popup": coalition_popup,
    }
    if voided_proposal_nation:
        result["voided_proposal"] = voided_proposal_nation
    return result


def join_coalition(world, nation: str) -> Dict:
    """A court joins the STANDING coalition against its target — declares
    war on the target, takes the united cause (+10 relation with every
    member) and the coalition's war objective. Generic (GR5); its one caller
    is the Congress of Paris's "War of the Congress" (a refuser at peace,
    refusing while a coalition already stands — §16.2: player-targeted war
    is the coalition's, never a unilateral design war)."""
    coalition = getattr(world, "active_coalition", None)
    if not coalition:
        return {"success": False, "message": "No coalition stands."}
    target = coalition.get("target_nation") or world.player_nation
    members = list(coalition.get("members") or [])
    if nation in members or nation == target:
        return {"success": False, "message": f"{nation} is already in it."}
    if nation in getattr(world, "vassals", {}):
        return {"success": False, "message": f"{nation} is a vassal."}
    from backend.game_logic.diplomacy import (
        assign_coalition_war_objective,
        declare_war,
    )
    result = declare_war(world, nation, target)
    if not result.get("success"):
        return {"success": False, "message": result.get("message", "")}
    # OCT27-D7 (S14i): the target's guarantors answer the joiner too.
    from backend.game_logic.instruments import honour_on_road
    honour_on_road(world, nation, target)
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    for member in members:
        modify_relation_booked(world, nation, member, 10, "coalition_join", nation, member)
    coalition["members"] = sorted(set(members + [nation]))
    assign_coalition_war_objective(world, nation, target)
    # GE-3 review #26: the enrolment housekeeping `form_coalition` does for
    # its members — a joiner's letters leave the desk (R51/R12C), and an
    # envoy on the road to it is recalled with his DP refunded (EC-2).
    voided = _void_for_joiner(world, nation)
    out = {"success": True, "coalition": coalition.get("name", ""),
           "war_event": result}
    if voided:
        out["voided_proposal"] = voided
    return out


def _void_for_joiner(world, nation: str) -> Optional[str]:
    """The joiner's half of `form_coalition`'s steps 2b + R51 (kept as its
    own copy so the formation path stays byte-identical)."""
    voided = None
    pit = getattr(world, 'proposal_in_transit', None)
    if pit and pit.get("target", "") == nation:
        voided = nation
        world.proposal_in_transit = None
        if getattr(world, 'talleyrand_state', '') == "IN_TRANSIT":
            mission = getattr(world, 'active_diplomatic_mission', None)
            if mission and not mission.get("completed"):
                world.talleyrand_state = "ON_MISSION"
                mission["paused"] = False
            else:
                world.talleyrand_state = "IDLE"
        from backend.game_logic.diplomacy import refund_envoy_dp
        refund_envoy_dp(world, pit)   # FINAL-1's refund, the one door
    dm = getattr(world, "dialogue_manager", None)
    if dm is not None:
        dm.remove_matching(lambda d: d.get("target_nation", "") == nation)
    return voided


# ════════════════════════════════════════════════════════════════
# §7. DISSOLUTION
# ════════════════════════════════════════════════════════════════

def check_dissolution(world) -> Optional[str]:
    """Check if active coalition should dissolve (§7a).

    Returns dissolution reason string, or None if coalition persists.
    """
    coalition = world.active_coalition
    if not coalition:
        return None

    # §4.4b: dissolution is judged against the coalition's own target —
    # France on every legacy record (key default), so anti-France byte-identical.
    france = coalition.get("target_nation") or world.player_nation
    members = coalition.get("members", [])

    # Check: < 2 members. PT-J1 "The Truce Holds": an ARMISTICE pair
    # counts as a STANDING member — the truce pauses the coalition war
    # (same war_id on collapse), it does not leave it. Counting WAR alone
    # here would have dissolved the coalition on the truce and
    # resurrected the measured cheese one seam over: membership survived
    # the truce only for insufficient_members to erase the coalition
    # anyway. A member leaves via formal PEACE (the set_diplomatic_state
    # chokepoint ejects it from `members`), so the Pläswitz case — the
    # WHOLE war truced — holds the coalition standing.
    active_members = [
        m for m in members
        if _get_diplo_state(world, france, m) in ("WAR", "ARMISTICE")
    ]
    if len(active_members) < 2:
        return "insufficient_members"

    # PC-F77 (S13e part 3): a league whose members HOLD the target's capital
    # is not a spent alarm, whatever the threat scalar reads — "the Third
    # Coalition has dissolved" while Britain sat in Paris (ulm t24, threat
    # 15). The low-threat arm waits until the capital is the target's again.
    capital = world.get_nation_capital(france)
    region = (getattr(world, "regions", {}) or {}).get(capital) if capital else None
    holder = getattr(region, "controller", None) if region is not None else None
    if holder and holder != france and holder in active_members:
        return None

    # Check: threat below 20 (the target's own slot)
    if world.threat_by_target.get(france, 0) < DISSOLUTION_THREAT_THRESHOLD:
        return "low_threat"

    return None


# IQ-2 (Sept 14, 2026) — COPY ONLY, the dissolution mechanics
# are untouched. Measured on the collapsed campaign: the league dissolved on
# low threat (France held one province, so nobody feared her) while Austria,
# Britain and Russia stayed at war with her, and the rail read "The Third
# Coalition has dissolved. Low Threat." — a raw reason key title-cased, in
# the register of relief, on a day that ended no war. The notification and
# the tactical event now state the true cause and name the courts still at
# war; the log event carries `courts_at_war` beside its unchanged TYPE (the
# campaign-log type count is pinned in 12 files).

# The two reasons `check_dissolution` can return, in words. Anything else
# (fixtures pass free strings) keeps the old humanised fallback.
_DISSOLUTION_REASON_DISPLAY = {
    "low_threat": "Europe's alarm has fallen below {threshold}",
    "insufficient_members": "Too few of its members remain at war",
    # The §4.4b pivot (the October 27, 2026 sweep): the rail read "The
    # Fourth Prussian Coalition has dissolved. The greater danger." - the
    # raw key, naming nobody.
    "the_greater_danger": "Europe turns on {player}, the greater danger",
}


def _dissolution_reason_display(reason: str, player: str = "France") -> str:
    template = _DISSOLUTION_REASON_DISPLAY.get(reason)
    if template is None:
        return reason.replace('_', ' ').capitalize()
    from backend.display_names import humanize_entity_name
    return template.format(threshold=int(DISSOLUTION_THREAT_THRESHOLD),
                           player=humanize_entity_name(player))


@contextlib.contextmanager
def treaty_in_flight(world, courts=()):
    """IQ-3 review: mark a ratification in progress and name the courts
    SIGNING in it. A league the treaty dissolves reports the courts still at
    war with its target, and a settlement ejects its members one pair at a
    time, so without this the report named courts about to sign in the same
    action. Transient (never serialized), nests, and always restores."""
    prev = world.__dict__.get("_treaty_courts_in_flight")
    merged = set(prev or ()) | {str(c) for c in courts if c}
    world._treaty_courts_in_flight = merged
    try:
        yield merged
    finally:
        if prev is None:
            world.__dict__.pop("_treaty_courts_in_flight", None)
        else:
            world._treaty_courts_in_flight = prev


def courts_in_flight(world) -> set:
    """The courts signing in the ratification now running (empty outside one)."""
    return set(getattr(world, "_treaty_courts_in_flight", None) or ())


# PR-D1c (SR-2c, September 26, 2026): "The spend is the war's own." The
# league's peace halved EVERY non-treaty increment in the target's slot,
# whatever war had earned it — so declarations stacked on courts OUTSIDE the
# league before signing were halved with it (measured: 70 → 100 declaring on
# Prussia and Denmark → peace → ~48, and those wars brought on no coalition;
# the same acts after the peace reached 75 and a 14-court league). The alarm
# of every LIVE war the target DECLARED on a court outside the dissolving
# league — the declaration's own stamp on its pair — is kept whole, capped
# by the slot as it stood. Derived from the war store; no new field.


def declared_alarm_outside_the_league(world, target: str,
                                      league_members=None) -> int:
    """The standing declaration alarm of the target's live wars against
    courts NOT in the league — the wars the treaty does not end."""
    if league_members is None:
        coalition = getattr(world, "active_coalition", None) or {}
        league_members = list(coalition.get("members") or []) if (
            coalition.get("target_nation") == target) else []
    members = {str(n) for n in (league_members or [])}
    total = 0
    for instance in (getattr(world, "war_instances", {}) or {}).values():
        if not isinstance(instance, dict) or instance.get("ended_turn") is not None:
            continue
        for pair, meta in (instance.get("diplo_key_meta") or {}).items():
            if not isinstance(meta, dict):
                continue
            if str(meta.get("declared_by") or "") != str(target):
                continue
            if str(meta.get("pair_status") or "") != "war":
                continue
            other = [n for n in str(pair).split("|") if n != target]
            if not other or other[0] in members:
                continue
            total += int(meta.get("declaration_alarm", 0) or 0)
    return int(total)


def league_spent_alarm(world, target: str, *,
                       league_members=None) -> Dict[str, int]:
    """IQ-3: the alarm a treaty-dissolved league leaves behind its target.

    Returns ``{"from": before, "to": after}``. The treaty's own alarm this
    turn (``LEAGUE_SPEND_EXEMPT_SOURCES`` rows on `add_threat`'s mechanical
    record, cleared per turn) is kept whole; the rest is divided by
    ``LEAGUE_SPENT_DIVISOR``. PR-D1c: the standing alarm of the target's
    live wars against courts OUTSIDE the league (`league_members`, read
    from the dissolving league by the caller) is kept whole too, capped by
    the slot as it stood. Pure — the caller applies the difference.
    """
    before = int(world.threat_by_target.get(target, 0) or 0)
    outside = declared_alarm_outside_the_league(world, target, league_members)
    requested = 0
    applied = 0
    for row in getattr(world, "threat_sources_this_turn", None) or []:
        if (row.get("target") or world.player_nation) != target:
            continue
        if row.get("source") not in LEAGUE_SPEND_EXEMPT_SOURCES:
            continue
        amount = int(row.get("amount", 0) or 0)
        if amount > 0:
            requested += amount
            applied += int(row.get("applied", amount) or 0)
    # The alarm that stood before the treaty's own adds is halved, and those
    # adds land whole on top — exactly what the spend-then-add order gives.
    # Without the cap `applied == requested` and this is (before-t)//D + t;
    # with it (the review round's vassalization-at-90 case) the clipped add
    # no longer makes the result depend on which pair the plan resolved
    # first. Never raises the slot.
    pre_treaty = max(0, before - applied)
    after = min(before, pre_treaty // LEAGUE_SPENT_DIVISOR + requested + outside)
    return {"from": int(before), "to": int(after)}


def league_spent_clause(world, target: str, spent: Dict[str, int]) -> str:
    """The one sentence every surface uses for a spent league."""
    frm, to = int(spent.get("from", 0)), int(spent.get("to", 0))
    if target == world.player_nation:
        whose = "Europe's alarm"
    else:
        from backend.display_names import humanize_entity_name
        whose = f"Europe's alarm against {humanize_entity_name(target)}"
    moved = f"{whose} falls from {frm} to {to}" if frm > to else f"{whose} stands at {to}"
    # GE-3 review #22: the gate the mechanic reads (the Congress lowers it).
    gate = brewing_gate(world, target)
    if to < gate:
        return (f"The league is spent — {moved}; no new coalition gathers "
                f"below {gate}.")
    return (f"The league is spent — {moved}, but the peace's own terms keep "
            f"it at the {gate} at which a coalition gathers.")


def declaration_would_gather_a_league(world, aggressor: str,
                                      casus_belli: bool = False,
                                      target: Optional[str] = None,
                                      extra_alarm: int = 0) -> Optional[Dict]:
    """IQ-3 rider: the projection Talleyrand reads before a declaration.

    Returns ``{"from", "to", "courts", "cooldown"}`` when no league against
    the aggressor stands or brews, the alarm is below the 60 gate, the
    declaration's own alarm (the single source `diplomacy.declaration_alarm`,
    the figure `declare_war` applies) would carry it to 60 or more, and some
    court other than the declaration's ``target`` would join. Otherwise None.

    The courts are counted AFTER the declaration's own relation cost
    (`diplomacy.declaration_relation_penalties`): the review round measured a
    board where no court qualified before the declaration and the declaration
    itself carried them past −10 — he stayed silent while it gathered a league.
    """
    standing = getattr(world, "active_coalition", None)
    if standing and (standing.get("target_nation") or world.player_nation) == aggressor:
        return None
    brewing = getattr(world, "coalition_brewing", None)
    if brewing and (brewing.get("target_nation") or world.player_nation) == aggressor:
        # A league is already gathering; its own notice counts the turns.
        return None
    from backend.game_logic.diplomacy import (
        declaration_alarm, declaration_relation_penalties,
    )
    before = int(world.threat_by_target.get(aggressor, 0) or 0)
    # PC-X33 (S14 part 2): the declaration's ARTICLES are heard with it
    # (`declared_goals`) — the projection adds their alarm.
    after = int(min(100, before + declaration_alarm(casus_belli) + max(0, int(extra_alarm))))
    if before >= THREAT_BREWING_MIN or after < THREAT_BREWING_MIN:
        return None
    _direct, indirect = declaration_relation_penalties(casus_belli)
    courts = [c for c in get_qualifying_nations(world, target=aggressor,
                                                relation_shift=indirect)
              if c != target]
    if not courts:
        return None
    # FUN-2: where fear chooses the league (the shift above moves nothing
    # there), the courts must still make a league of three.
    from backend.game_logic import fear as _fear
    if aggressor == world.player_nation and _fear.chooses(world):
        _with_target = list(courts) + ([target] if target and _fear.border_or_stake(world, target) else [])
        if not a_league_the_brew_could_form(world, _with_target, aggressor):
            return None
    # The post-dissolution cooldown still running: no league gathers until it
    # lapses (a sub-60 alarm plus one declaration cannot reach the >=90
    # override), so the objection must say "if it still stands at 60 then".
    cooldown = int(getattr(world, "coalition_cooldown", 0) or 0)
    return {"from": before, "to": after, "courts": list(courts),
            "cooldown": cooldown}


def dissolve_coalition(world, reason: str,
                       spent_by_treaty: bool = False) -> List[Dict]:
    """Dissolve the active coalition (§7b).

    IQ-3: ``spent_by_treaty`` marks a dissolution a peace treaty caused
    (the `set_diplomatic_state` ejection arm, through
    `remove_coalition_member`). Such a dissolution spends the target's
    alarm (`league_spent_alarm`). The low-threat tick, the greater-danger
    pivot and elimination never pass it.

    Returns list of tactical events.
    """
    events = []
    coalition = world.active_coalition
    if not coalition:
        return events

    name = coalition.get("name", "The Coalition")
    # §4.4b: dissolution copy names a NON-player target (legacy records
    # default to the player, byte-identical copy).
    _dissolve_target = coalition.get("target_nation") or world.player_nation
    # PR-D1c: the league's members, read BEFORE the league is cleared — the
    # spend keeps whole the alarm of the target's wars against courts
    # outside them.
    _dissolve_members = list(coalition.get("members") or [])

    # Clear coalition state
    world.active_coalition = None
    world.we_dispatched_thresholds = {}

    # R84: Dismiss superseded COALITION_DECLARED notification on dissolution
    world.notifications.dismiss_by_type(COALITION_DECLARED)

    # Start cooldown (§7c) — the player's league's alone (OCT27-D2)
    world.coalition_cooldown = dissolution_cooldown_turns(world, _dissolve_target)

    # IQ-3 "The League Is Spent": a treaty that breaks the league spends
    # Europe's alarm against its target (read above, before the league was
    # cleared). `reduce_threat` is the only write, so the ledger's source
    # list and Talleyrand's "what stirred Europe" name it.
    alarm_spent: Optional[Dict[str, int]] = None
    if spent_by_treaty:
        alarm_spent = league_spent_alarm(
            world, _dissolve_target, league_members=_dissolve_members)
        if alarm_spent["from"] > alarm_spent["to"]:
            reduce_threat(world, alarm_spent["from"] - alarm_spent["to"],
                          "league_spent", target=_dissolve_target)

    # IQ-2: the wars the league leaves behind. Read AFTER the league is
    # cleared (it changes no war) and only for a player-targeted league —
    # an eclipse coalition's copy is Europe's business, not ours.
    courts_at_war: List[str] = []
    event_message = f"{name} has dissolved."
    notice = (f"{name} has dissolved. "
              f"{_dissolution_reason_display(reason, player=world.player_nation)}.")
    if _dissolve_target == world.player_nation:
        from backend.game_logic.diplomatic_ledger import (
            courts_at_war_with, remain_at_war_clause,
        )
        from backend.game_logic.formations import formed_display_name
        courts_at_war = courts_at_war_with(world, _dissolve_target)
        if reason == "low_threat" and courts_at_war:
            realm = formed_display_name(world, _dissolve_target)
            clause = remain_at_war_clause(world, courts_at_war)
            notice = (f"{name} has dissolved as a league: Europe's alarm "
                      f"has fallen below {int(DISSOLUTION_THREAT_THRESHOLD)} "
                      f"and no court fears {realm} enough to hold it "
                      f"together. {clause[0].upper()}{clause[1:]} all the "
                      f"same.")
            event_message = notice

    if alarm_spent is not None:
        # The spend arm's copy. The IQ-2 read above runs MID-ratification:
        # a settlement ejects its members one pair at a time, so the courts
        # it named were about to sign in this same action (measured: Russia
        # at t4, Sardinia at t8/16/28/36, Austria at t12/20 — all at PEACE
        # once the action completed). The ratifier names the courts signing
        # (`treaty_in_flight`) and they are left out; a court genuinely still
        # fighting — the separate-peace road, where Russia stays at war after
        # Britain and Austria sign — is still named (IQ-3 review round).
        courts_at_war = []
        if (_dissolve_target == world.player_nation):
            from backend.game_logic.diplomatic_ledger import (
                courts_at_war_with, remain_at_war_clause,
            )
            _signing = courts_in_flight(world)
            courts_at_war = [c for c in courts_at_war_with(world, _dissolve_target)
                             if c not in _signing]
        notice = (f"{name} has dissolved — the peace has taken too many of "
                  f"its courts out of the war. "
                  f"{league_spent_clause(world, _dissolve_target, alarm_spent)}")
        if courts_at_war:
            _clause = remain_at_war_clause(world, courts_at_war)
            notice += f" {_clause[0].upper()}{_clause[1:]} all the same."
        event_message = notice

    # Notification
    world.notifications.add(create_notification(
        COALITION_DISSOLVED,
        NotificationPriority.NORMAL,
        "Coalition Dissolved",
        notice,
        int(world.current_turn),
    ))

    # Log event
    log_entry = {
        "type": "coalition_dissolved",
        "coalition_name": name,
        "reason": reason,
        "target_nation": _dissolve_target,
    }
    log_entry["courts_at_war"] = list(courts_at_war)
    if alarm_spent is not None:
        log_entry["alarm_spent"] = dict(alarm_spent)
    world.log_event(log_entry)

    event = {
        "type": "coalition_dissolved",
        "message": event_message,
        "reason": reason,
        "target_nation": _dissolve_target,
    }
    event["courts_at_war"] = list(courts_at_war)
    if alarm_spent is not None:
        event["alarm_spent"] = dict(alarm_spent)
    events.append(event)

    # R83: Dispatch event for coalition dissolution (target-aware — the
    # anti-France template keeps its exact legacy copy).
    from backend.game_logic.dispatch import queue_dispatch_event
    if _dissolve_target == world.player_nation:
        queue_dispatch_event(world, "diplomatic_coalition_dissolved", {}, "always")
    else:
        from backend.display_names import humanize_entity_name
        queue_dispatch_event(world, "diplomatic_coalition_dissolved_other", {
            "target": humanize_entity_name(_dissolve_target),
        }, "always")

    return events


def remove_coalition_member(nation: str, world,
                            by_treaty: bool = False, reason: str = "") -> List[Dict]:
    """Remove a nation from the active coalition (e.g., separate peace).

    FUN-2: ``reason="fear_faded"`` — a member that joined out of fear and
    whose fear fell under the leave line (`fear.faded_home`): the notice says
    so (no peace was signed) and the log row carries ``by``.

    Handles leader transition (§4b) and dissolution check. IQ-3:
    ``by_treaty`` is passed ONLY by the `set_diplomatic_state` ejection arm
    (a formal PEACE or VASSAL ending a war or truce); a dissolution it
    causes for ``insufficient_members`` spends the league's alarm.
    Returns list of tactical events.
    """
    events = []
    coalition = world.active_coalition
    if not coalition:
        return events

    members = coalition.get("members", [])
    if nation not in members:
        return events

    # Remove member
    members.remove(nation)
    coalition["members"] = members

    # Notification
    if reason == "fear_faded":
        # FUN-2: no peace was signed — her fear of France faded.
        world.notifications.add(create_notification(
            COALITION_MEMBER_PEACED,
            NotificationPriority.NORMAL,
            f"{_left_name(world, nation)} Left the Coalition",
            f"{_left_name(world, nation)} has left {coalition.get('name', 'the coalition')}: "
            f"its fear of France has faded. It would take our peace now.",
            int(world.current_turn),
        ))
    else:
        world.notifications.add(create_notification(
            COALITION_MEMBER_PEACED,
            NotificationPriority.NORMAL,
            f"{nation} Left Coalition",
            f"{nation} has signed a separate peace and left {coalition.get('name', 'the coalition')}.",
            int(world.current_turn),
        ))

    # §4b: -15 relation with remaining members ("betrayal") — FUN-2: not for a
    # member whose fear faded (it signed no separate peace)
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    if reason != "fear_faded":
        for member in members:
            modify_relation_booked(world, nation, member, -15, "coalition_leave", nation, member)

    # Log event
    world.log_event({
        "type": "coalition_member_left",
        "nation": nation,
        "coalition_name": coalition.get("name", ""),
        **({"by": str(reason)} if reason else {}),   # FUN-2
    })

    events.append({
        "type": "coalition_member_left",
        # RR3-X4: the court by name, never its tag ("Ottoman has left").
        "message": f"{_left_name(world, nation)} has left the coalition.",
        "nation": nation,
    })

    # §4b: Leader transition
    if nation == coalition.get("leader") and members:
        # §4.4b: the successor is scored against the league's OWN target
        # (a legacy record without the key reads the player, byte-identically).
        new_leader = select_coalition_leader(
            members, world, target=successor_target(coalition))
        coalition["leader"] = new_leader
        # New leader sets posture
        posture = get_coalition_posture(world)
        coalition["strategic_posture"] = posture
        coalition["posture_last_updated"] = int(world.current_turn)
        # -5 relation between remaining members ("alliance frays")
        for i, m1 in enumerate(members):
            for m2 in members[i + 1:]:
                modify_relation_booked(world, m1, m2, -5, "coalition_leader")
        events.append({
            "type": "coalition_leader_changed",
            "message": f"{new_leader} now leads the coalition.",
            "new_leader": new_leader,
        })

    # Check dissolution
    reason = check_dissolution(world)
    if reason:
        events.extend(dissolve_coalition(
            world, reason,
            spent_by_treaty=bool(by_treaty and reason == "insufficient_members")))

    return events


# ════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════

def coalition_friction_floor(world, a: str, b: str) -> Optional[int]:
    """OCT27-D1 (ruled as recommended, S14i, October 27, 2026): friction
    frays every member pair by 2 a turn, but never takes it below
    `STATE_RELATION_THRESHOLDS[state] - AUTO_DOWNGRADE_GAP + 1` — the last
    relation the five-turn downgrade run does not count. Two members fighting
    one war fray to the edge; only a real wound (a refusal, a reneged bargain,
    a separate peace) pushes the pair over. None for a state with no
    threshold (friction runs free there, as before). Down (None): the old
    clockwork — Austria and Russia slid ALLIANCE -> DEFENSIVE_ALLIANCE ->
    NON_AGGRESSION mid-war with no quarrel between them."""
    from backend.game_logic.diplomacy import AUTO_DOWNGRADE_GAP, STATE_RELATION_THRESHOLDS
    threshold = STATE_RELATION_THRESHOLDS.get(world.get_diplomatic_state(a, b))
    if threshold is None:
        return None
    return int(threshold) - int(AUTO_DOWNGRADE_GAP) + 1


def apply_coalition_friction(world) -> None:
    """§3b (R11): every member pair of the active league frays by 2 a turn
    — OCT27-D1 (S14i): to the edge of the auto-downgrade, never over it by
    clockwork (`coalition_friction_floor`)."""
    if not world.active_coalition:
        return
    members = world.active_coalition.get("members", [])
    from backend.game_logic.diplomatic_dialogue import modify_relation_booked
    # DY-5 (DYNAMISM_SPEC.md §5, the interplay named at the gate): while the
    # league's target holds an awakened people's soil, the liberators have a
    # cause and fray 1 a turn, not 2 (`awakening.coalition_friction_step`;
    # the seam down reads 2 — §3b's clockwork as authored).
    from backend.game_logic.awakening import coalition_friction_step
    step = int(coalition_friction_step(world, league_target(world)))
    for i, member_a in enumerate(members):
        for member_b in members[i + 1:]:
            delta = -step
            floor = coalition_friction_floor(world, member_a, member_b)
            if floor is not None:
                current = int(world.nation_relations.get(
                    world._make_diplo_key(member_a, member_b), 0) or 0)
                delta = max(delta, min(0, int(floor) - current))
            if delta:
                modify_relation_booked(world, member_a, member_b, delta, "coalition_friction")


def league_target(world) -> str:
    """OCT27-D2 (S14i): the court the active league stands against —
    the player with no league and on every legacy record, an eclipse hegemon
    when the league formed against one. ONE read for the league's statecraft
    (the loyalty clause in `court_own_readiness`, P1's and P2's gates, the
    bond's depth in `break_ranks_lines`): the same statecraft for every
    league. Down (`a[0].player_nation`): every league read as France's."""
    coalition = getattr(world, "active_coalition", None) or {}
    return str(coalition.get("target_nation") or getattr(world, "player_nation", "France"))


def dissolution_cooldown_turns(world, target: str) -> int:
    """OCT27-D2 (S14i): §7c's cooldown belongs to the player's league — an
    eclipse league's dissolution leaves none on France's own brew. Down
    (`COALITION_COOLDOWN_TURNS`): every dissolution started it."""
    if str(target) != str(getattr(world, "player_nation", "France")):
        return 0
    return int(COALITION_COOLDOWN_TURNS)


def is_coalition_member(nation: str, world) -> bool:
    """Check if a nation is in the active coalition."""
    coalition = world.active_coalition
    if not coalition:
        return False
    return nation in coalition.get("members", [])


def is_coalition_active(world) -> bool:
    """Check if any coalition is currently active."""
    return world.active_coalition is not None


def brew_cancel_floor(world, target: Optional[str] = None) -> int:
    """OCT27-3: the momentum rule's floor sits the stock distance (60 - 40)
    under the gate the brew started at - 40 at the stock gate, 20 under the
    Congress's lowered gate. Down (40): the fixed floor that cancelled the
    Congress's brew on its first decaying tick."""
    return min(int(BREWING_CANCEL_THRESHOLD),
               int(brewing_gate(world, target)) - (int(THREAT_BREWING_MIN) - int(BREWING_CANCEL_THRESHOLD)))


def rearm_exhaustion_mark(current: int, last_threshold: int, thresholds) -> int:
    """OCT27-2: the dispatched high-water re-arms once weariness has ebbed a
    full band (20) under it. Down (`int(a[1])`): the mark that never re-armed."""
    if int(current) <= int(last_threshold) - 20:
        return max([t for t in thresholds if t <= int(current)], default=0)
    return int(last_threshold)


def successor_target(coalition) -> Optional[str]:
    """OCT27-4: a league's successor is scored against ITS target. Down
    (None): the France anchor."""
    return (coalition or {}).get("target_nation")


def brewing_gate(world, target: Optional[str] = None) -> int:
    """The alarm at which a coalition starts to brew against `target` — the
    ONE source every mechanical and displayed reader asks (GE-3 §2.5: while
    the Congress of Paris sits and two great powers refuse it, the gate
    drops from THREAT_BREWING_MIN to the Congress's `congress_alarm_gate`).
    THREAT_BREWING_MIN whenever no Congress sits."""
    from backend.game_logic.congress import coalition_gate
    lowered = coalition_gate(world, target)
    return int(lowered) if lowered is not None else THREAT_BREWING_MIN


def get_threat_tier(threat_level: int, coalition_formed: bool = False,
                    brewing_at: int = THREAT_BREWING_MIN) -> str:
    """Get the threat tier name for a given threat level.

    CA8-18 (creative audit, Aug 4 2026): there was no FORMED arm, so the
    Third Coalition — formed on turn 1 and carrying `coalition_brewing:
    false` in the very same payload — was labelled "Brewing" on all twelve
    dispatches of the played campaign. The one gauge the player steers by
    told him for the whole game that the thing which had already happened
    was about to.

    `coalition_formed` defaults False so every existing caller is
    byte-identical; the two dispatch/advisory readers pass the live state.
    """
    if coalition_formed:
        return "Formed"
    if threat_level >= brewing_at:
        return "Brewing"
    elif threat_level >= THREAT_MURMURS_MIN:
        return "Murmurs"
    elif threat_level >= THREAT_TENSION_MIN:
        return "Tension"
    else:
        return "Calm"


def threat_tier_name(world, level: int) -> str:
    """SF7-X48: the alarm's ONE name — what the dispatch's coalition section,
    the desk and the advisory call a level: `get_threat_tier` with the
    player's OWN formed league (CA8-18's scope — an eclipse coalition aimed
    at another power does not relabel ours) and the brewing gate the Congress
    may lower. The Balance of Europe tab printed its severity band instead
    ("45 / 100 [MODERATE]" beside a dispatch reading "45/100 [Murmurs]")."""
    player = getattr(world, "player_nation", "France")
    formed = bool(is_coalition_active(world)
                  and (world.active_coalition.get("target_nation") or player) == player)
    return get_threat_tier(int(level), coalition_formed=formed,
                           brewing_at=brewing_gate(world))


# ════════════════════════════════════════════════════════════════
# MASTER PER-TURN FUNCTION
# ════════════════════════════════════════════════════════════════

# GE-1 E2 (ENDGAME_PLAN §5 / GAME_END_SPEC §7.5): "nobody left to be
# alarmed". Measured on the global-elimination probe: with every rival court
# torn down the alarm climbed to 99 "Brewing" (+8 hegemony, +3 half the map,
# +2 the largest army, every turn) while nobody existed who could fear it.
# The passive producers early-return while the predicate below holds.


def no_court_left_to_alarm(world, target: Optional[str] = None) -> bool:
    """GE-1 E2: True when no court other than `target` stands outside every
    vassalage — so no court could ever qualify to stand against it. STRUCTURAL,
    never `get_qualifying_nations() == []` (that is also true in a live war, a
    fresh peace or a warm relation). Re-derived on every call and never
    latched: a satellite that breaks free re-opens the alarm."""
    target = target or getattr(world, "player_nation", None)
    vassals = getattr(world, "vassals", {}) or {}
    for nation in world.get_active_nations():
        if nation == target or nation in vassals:
            continue
        return False
    return True


NO_EUROPE_LEFT_LINE = ("There is no Europe left to alarm — no court stands "
                       "that could raise a coalition against us.")


def displayed_threat(world) -> int:
    """The alarm every SURFACE shows (GE-1 E2, review round): 0 when no court
    is left to be alarmed. The scalar itself only decays by 1 a turn, so the
    ledger's gauge and the top bar read "99 CRITICAL — forms at once (now)"
    for decades of turns after the last court fell, contradicting the war
    room's "There is no Europe left to alarm". Display only (GR6): the
    stored scalar is untouched, and a satellite that breaks free re-opens
    the alarm where it stood."""
    level = int(getattr(world, "threat_level", 0) or 0)
    if no_court_left_to_alarm(world):
        return 0
    return level


def process_coalition_turn(world) -> List[Dict]:
    """Master per-turn coalition processing (§3c processing order).

    Called from WorldState.advance_turn() after vassal processing,
    before income phase.

    Processing order:
    1. Passive threat from region control
    2. Threat decay
    3. War exhaustion per-turn changes
    4. British subsidy
    5. Cooldown decrement
    6. If brewing: decrement countdown, check cancel/expiry/instant
    7. If not brewing: check threshold (≥60 → brew, ≥80 → instant, ≥90 → override cooldown)
    8. Update posture if coalition active
    9. Dissolution check

    Returns list of tactical events.
    """
    events = []
    france = world.player_nation

    # B-Hegemony (§7.3): reset the per-turn positive-threat-delta flag at
    # the START of the coalition turn. Sources that follow may set it True.
    world.positive_threat_delta_this_turn = False

    # GE-1 E2: with no court left to be alarmed, the player's passive
    # producers (1, 1b, 1c) are silent. The decay below still runs.
    _nobody_left = no_court_left_to_alarm(world, france)

    # ────────── 0. FUN-2: every court's fear of France fades (2 a turn) ──────────
    # Before any reading this turn, so the brew, the threshold, the standing
    # league and the surfaces all read the faded value. Unarmed: nothing.
    from backend.game_logic import fear as _fear
    _fear.fade(world)

    # ────────── 1. Passive threat from region control (§2a) ──────────
    france_regions = len(world.get_nation_regions(france))
    total_regions = len(world.regions)

    # EB-4 (Econ Balance gate Aug 7 2026, §3 EB-4/B13): the old 60/70/80%
    # gates were DEAD on the 126-province map — 60% is 76 provinces, and
    # France (28 = 22%) could conquer half of Europe without the passive
    # territorial term ever firing, which is half of why the bar sat where
    # it was authored. Recentered to 30/40/50% (38/51/63 provinces) so a
    # conquering France stays high HONESTLY. Source keys renamed with the
    # thresholds (the ledger names each source; a key that lies about its
    # own number would be a shown≠applied defect). Ordering structural,
    # digits in-band (±5pp). EUROPE-SCOPED (N1): the legacy 19-region
    # fixture keeps its 60/70/80 gates byte-identically — France holds
    # ~30% of the legacy map at boot, so the recentered gate would have
    # switched a standing +1/turn ON for every legacy coalition test.
    _europe = getattr(world, "sovereign_map", "legacy") == "europe"
    _gates = ((0.50, 3, "region_control_50"), (0.40, 2, "region_control_40"),
              (0.30, 1, "region_control_30")) if _europe else \
             ((0.80, 3, "region_control_80"), (0.70, 2, "region_control_70"),
              (0.60, 1, "region_control_60"))
    if total_regions > 0:
        control_pct = france_regions / total_regions
        for _threshold, _amount, _key in _gates:
            if control_pct > _threshold:
                if not _nobody_left:
                    add_threat(world, _amount, _key)
                break

        # AI-4a step 5: the same passive read, per non-player nation — a
        # conqueror is a conqueror whoever wears the crown. Boot-zero for
        # every 1805 court (nobody holds 30% of 126 provinces); the fuel
        # pin 16(d)'s eclipse fixture burns. Vassals never accrue (their
        # soil is their lord's sphere and their slot could never form).
        vassal_set = set(getattr(world, 'vassals', {}).keys())
        for _n in world.get_active_nations():
            if _n == france or _n in vassal_set:
                continue
            _pct = len(world.get_nation_regions(_n)) / total_regions
            for _threshold, _amount, _key in _gates:
                if _pct > _threshold:
                    add_threat(world, _amount, _key, target=_n)
                    break

    # ────────── 1b. B-Hegemony passive pressure (§7.3) ──────────
    # Per-turn passive contribution from bloc-share dominance. Gates at
    # 33%+; returns `{hegemon: increment}` or `{}`. AI-4a step 5 (Stage D):
    # a non-player hegemon now accrues into its OWN slot — the previously
    # computed-and-discarded increment is exactly the fuel D3's eclipse
    # clause needs. The player arm is byte-identical.
    hegemony_pressure = _calculate_hegemony_pressure(world)
    if hegemony_pressure:
        hegemon, increment = next(iter(hegemony_pressure.items()))
        if hegemon == france:
            if not _nobody_left:
                add_threat(world, int(increment), "hegemony_passive")
        else:
            add_threat(world, int(increment), "hegemony_passive", target=hegemon)

    # ────────── 1c. The military establishment (econ spec review, Q2) ──────
    # Every passive threat contributor above reads TERRITORY. Measured at the
    # August-4 econ spec review: a power that grows stronger without growing
    # bigger was invisible to Europe — which made "stop conquering, re-arm,
    # let threat decay, strike a Europe that stopped watching" a dominant
    # strategy, and it becomes reachable the moment "The Levy is Open" tells
    # the player the gate has re-opened. Armies are the one thing every court
    # in 1805 could actually count.
    #
    # Boot-zero by construction and symmetric (GR5): France stands at 31.5%
    # of Europe's 600,000 standing men, so nobody accrues at boot. GR8-safe —
    # one pass over `world.marshals` (~21 entries), never over regions. No new
    # serialized field: `add_threat` keys by source string and `threat_by_target`
    # has per-nation slots since AI-4a step 5.
    if not _nobody_left:
        _establishment_threat(world, france)

    # ────────── 2. Threat decay (§2b) ──────────
    # AI-4a step 5, the four standing contributors — the written decisions
    # the migration contract demands (silence is how the gap recurs):
    #   defensive_refusal_memory — STAYS FRANCE-ONLY: the DG-4 call-to-arms
    #     episode substrate exists only for the player; no AI court can
    #     refuse a defensive call on the record today.
    #   schemer_peace_rejection — STAYS FRANCE-ONLY: Talleyrand is France's
    #     own minister; the sabotage system is player-scoped by design.
    #   agenda_grudge / formation_grudge — STAYS FRANCE-ONLY in Stage D:
    #     an AI court's denied design already pressures its DENIER through
    #     the intent layer's weight (WEIGHT_RENEGED_BARGAIN, relations);
    #     threat is Europe's fear of a conqueror, and the AI-AI grievance
    #     channel is the ladder, not the coalition alarm. Re-open at the
    #     exit review if the eclipse fixture wants more fuel.
    #   ultimatum_defied — STAYS FRANCE-ONLY: only the player can defy an
    #     NA-5 ultimatum (AI-AI ultimatums do not exist; the AI-AI coerce
    #     step is the war council's coercive demand, which feeds the
    #     refusal record instead).
    refusal_memory_threat = _calculate_defensive_refusal_memory_threat(world)
    if refusal_memory_threat > 0:
        add_threat(world, refusal_memory_threat, "defensive_refusal_memory")

    # DD8: standing war-pressure from rejected Schemer peace overtures (prunes
    # expired markers as a side effect).
    schemer_rejection_threat = _calculate_schemer_peace_rejection_threat(world)
    if schemer_rejection_threat > 0:
        add_threat(world, schemer_rejection_threat, "schemer_peace_rejection")

    # NA-3 §5.8: the post-peace grudge — denied designs feed the next
    # coalition (the fourth standing contributor beside hegemony pressure,
    # defensive-refusal memory, and the DD8 markers).
    agenda_grudge_threat = _calculate_agenda_grudge_threat(world)
    if agenda_grudge_threat > 0:
        add_threat(world, agenda_grudge_threat, "agenda_grudge")

    # NA-6 §11.9: the standing formation wound — aggrieved courts nursing
    # a proclamation the player sponsored. §11.10 decision 8 pins that the
    # two grudge families never stack past AGENDA_GRUDGE_CAP; implemented
    # as a deterministic split (agenda first, formation takes the
    # remainder) so BOTH keep their own source key and the threat panel
    # can still NAME each grievance. NA-6d: each formation emits under its
    # OWN source key (`formation_grudge:<tag>`) so the panel can name
    # "The Polish Question" beside "The Roman Question" — the label arm
    # lives in diplomatic_ledger/_advisory via
    # formations.formation_grudge_source_label.
    from backend.game_logic.agendas import (
        AGENDA_GRUDGE_CAP as _GRUDGE_CAP,
    )
    from backend.game_logic.formations import (
        get_formation_grudge_contributions,
    )
    _grudge_spent = int(agenda_grudge_threat)
    for _contribution in get_formation_grudge_contributions(
            world, budget=_GRUDGE_CAP - agenda_grudge_threat):
        if int(_contribution.get("amount", 0)) > 0:
            add_threat(world, int(_contribution["amount"]),
                       str(_contribution["source"]))
            _grudge_spent += int(_contribution["amount"])
    # GE-3 §2.6: the courts that would not sign a dissolved Congress keep a
    # 10-turn grudge — the same budget split (this family takes what the
    # agenda and formation grudges leave), its own source key.
    from backend.game_logic.congress import grudge_contributions
    for _contribution in grudge_contributions(
            world, budget=_GRUDGE_CAP - _grudge_spent):
        if int(_contribution.get("amount", 0)) > 0:
            add_threat(world, int(_contribution["amount"]),
                       str(_contribution["source"]))

    # NA-5 §8: defied ultimatums — the fifth standing contributor (prunes
    # expired markers as a side effect, the DD8 shape).
    ultimatum_rejection_threat = _calculate_ultimatum_rejection_threat(world)
    if ultimatum_rejection_threat > 0:
        add_threat(world, ultimatum_rejection_threat, "ultimatum_defied")

    # SR-G7 / PB-D1 — THE ARMED PEACE: one reading for the tick (and the
    # RS-16 forecast reads the same one, so they agree to the point).
    _armed = armed_peace_reading(world)

    decay = _calculate_threat_decay(world)
    if decay > 0:
        old_threat = world.threat_level
        _applied = armed_peace_decay(_armed, france, int(old_threat), decay)
        world.threat_level = int(max(0, world.threat_level - _applied))
        actual_decay = old_threat - world.threat_level
        if actual_decay > 0:
            world.threat_sources_this_turn.append({
                "source": "decay",
                "amount": int(-actual_decay),
            })
        if _armed.get("holds") and _armed.get("hegemon") == france \
                and actual_decay < decay:
            # The watch, said on the Balance-of-Europe rows (amount 0: the
            # alarm HELD; the label carries the share and the floor).
            world.threat_sources_this_turn.append({
                "source": "armed_peace_watch",
                "amount": 0,
                "target": france,
                "label": armed_peace_watch_label(world, _armed),
                "held": int(decay - actual_decay),
            })

    # AI-4a step 6: every NON-player slot decays on the same schedule the
    # player's does (pin 16b — threat is not a one-way ratchet in either
    # direction). Routed through reduce_threat so the log entry carries a
    # target like every other; the player slot keeps the legacy direct
    # write above, byte-identically.
    for _tgt in list(world.threat_by_target.keys()):
        if _tgt == france:
            continue
        _slot = int(world.threat_by_target.get(_tgt, 0))
        if _slot <= 0:
            continue
        _tgt_decay = _calculate_threat_decay(world, target=_tgt)
        _tgt_decay = armed_peace_decay(_armed, _tgt, _slot, _tgt_decay)
        if _tgt_decay > 0:
            reduce_threat(world, min(_tgt_decay, _slot), "decay", target=_tgt)

    # The fuse: after the quiet turns, the courts re-arm — +3 a turn on the
    # hegemon's slot up to the brewing gate (the existing countdown and
    # `qualifies_for_coalition` do the rest). The beat fires on the tick the
    # fuse lapses; the ledger row names it every tick it rises.
    _hegemon = _armed.get("hegemon")
    if _armed.get("holds") and _hegemon:
        _level = int(world.threat_by_target.get(_hegemon, 0) or 0)
        _rise = armed_peace_rise(_armed, _hegemon, _level)
        if _rise > 0:
            add_threat(world, _rise, "armed_peace", target=_hegemon)
            if (_hegemon == france
                    and int(_armed.get("quiet_turns", 0)) == int(ARMED_PEACE_FUSE_TURNS)):
                from backend.game_logic.dispatch import queue_dispatch_event
                from backend.game_logic.diplomatic_ledger import courts_display
                queue_dispatch_event(world, "diplomatic_armed_peace_fuse", {
                    "quiet": int(_armed["quiet_turns"]),
                    "rise": int(ARMED_PEACE_RISE),
                    "gate": int(_armed.get("gate", THREAT_BREWING_MIN)),
                    "courts": (courts_display(world, list(_armed.get("courts") or []))
                               if _armed.get("courts") else "no court yet"),
                }, "always")

    # ────────── 3. War exhaustion per-turn (§10a) ──────────
    # EC-W2: France wearies of war like everyone else (GR5) — the same
    # +8/−5 constants, keyed on being at war with ANYONE; feeds
    # calculate_state_charges (memo ECON_WAR_COUPLING_RESEARCH_2026_07_17
    # §3). Europe-scoped for the player (N1: the legacy fixture world BOOTS
    # at war, so an ungated tick would drift its pinned economy — review
    # finding #1). AI-4c: on Europe an AI row keys on being at war with
    # ANYONE (pin 17a); the legacy world keeps the France-relative read
    # byte-identically (pin 17c). R11: +8 (was +5). SR-5a (IQ1-5-1): the
    # arithmetic lives in `next_war_exhaustion`, so the forecasts that price
    # the Charges of Empire read the SAME tick the advance applies.
    for nation in _get_all_nations(world):
        current_we = world.war_exhaustion.get(nation, 0)
        new_we = next_war_exhaustion(world, nation)
        if new_we != current_we:
            world.war_exhaustion[nation] = int(new_we)

    # ────────── 3b. Coalition member relation friction (R11) ──────────
    apply_coalition_friction(world)

    # ────────── 4. British subsidy (§4e) ──────────
    subsidy_events = _process_british_subsidy(world)
    events.extend(subsidy_events)

    # ────────── 4b. The paymaster's bond (PC-R7 (ii) part 3, Chaumont) ──────
    # After the exhaustion tick (3) and the subsidy (4): the paymaster binds
    # the member that would break ranks now and whom the bond would hold —
    # read by the next enemy phase's P1 (`bond.ai_paymaster_binds`).
    from backend.game_logic.bond import ai_paymaster_binds
    events.extend(ai_paymaster_binds(world))

    # ────────── 5. Cooldown decrement (§7c) ──────────
    if world.coalition_cooldown > 0:
        world.coalition_cooldown -= 1
        if world.coalition_cooldown == 0:
            _cooldown_copy = "A new coalition may form if threat remains high."
            # IQ-3: after a spent league the alarm sits below the gate, and
            # "if threat remains high" read as if a league were imminent.
            _alarm = int(world.threat_by_target.get(world.player_nation, 0) or 0)
            _gate = brewing_gate(world)
            if _alarm < _gate:
                _cooldown_copy = (
                    f"The courts' cooldown is over, but Europe's alarm stands "
                    f"at {_alarm}; a new coalition gathers only at "
                    f"{_gate}.")
            world.notifications.add(create_notification(
                COALITION_COOLDOWN_ENDED,
                NotificationPriority.NORMAL,
                "Coalition Cooldown Ended",
                _cooldown_copy,
                int(world.current_turn),
            ))

    # ────────── 6a. Anti-France precedence (AI_INTENT_SPEC §16.1-8) ──────────
    # The exclusive ruling: one coalition world-wide, and the anti-France
    # coalition always wins. If France's own alarm crosses the brewing line
    # while an eclipse coalition (non-player target) stands, the eclipse
    # coalition dissolves in its favour and the pivot pays no cooldown —
    # Europe remembers who the real danger is.
    # Review fix [r6 MEDIUM]: the pivot fires only when the anti-France
    # process can actually PROCEED (≥1 qualifying court) — otherwise 6a
    # dissolving + 7b re-brewing every cycle would oscillate forever and
    # starve the eclipse coalition of its war.
    _france_can_coalesce = (world.threat_level >= brewing_gate(world)
                            and bool(get_qualifying_nations(world)))
    if world.active_coalition and _france_can_coalesce:
        _active_target = world.active_coalition.get("target_nation") or france
        if _active_target != france:
            events.extend(dissolve_coalition(world, "the_greater_danger"))
            world.coalition_cooldown = 0
            world.log_event({
                "type": "coalition_dissolved_for_france",
                "previous_target": _active_target,
                "threat_level": int(world.threat_level),
            })
    # Review fix [S-D r1]: the precedence also covers an eclipse BREWING —
    # without this arm, section 7 (France's own brew/instant) is skipped by
    # the section-6 elif while an eclipse counts down, delaying the
    # anti-France process by up to the whole countdown.
    if world.coalition_brewing and _france_can_coalesce:
        _brew_target = world.coalition_brewing.get("target_nation") or france
        if _brew_target != france:
            world.coalition_brewing = None
            # The eclipse brew's card goes with its record (the section 6
            # cancel arm's own line; without it "Coalition Brewing Against
            # Austria" stood a tick beside France's own brew card).
            world.notifications.dismiss_by_type(COALITION_BREWING)
            world.log_event({
                "type": "coalition_brewing_cancelled",
                "target_nation": _brew_target,
                "reason": "the_greater_danger",
            })

    # SF-RR7 (SFR-B3, "Europe waits on Paris"): while the Congress sits and
    # fewer than two great powers refuse it, no new league declares against
    # France — the brew's countdown holds at its last turn (6) and the
    # instant bar brews instead (7). '' whenever no Congress sits.
    from backend.game_logic.congress import league_waits_on_paris
    _paris = league_waits_on_paris(world, france)

    # ────────── 6. Brewing check (§3c) ──────────
    if world.coalition_brewing and not world.active_coalition:
        brewing = world.coalition_brewing
        # §4.4b: a brewing record may carry its own target (non-player
        # eclipse coalitions); a legacy record without the key reads as
        # the player, byte-identically.
        brewing_target = brewing.get("target_nation") or france
        brewing_threat = int(world.threat_by_target.get(brewing_target, 0))
        qualifying = get_qualifying_nations(world, target=brewing_target)
        if brewing_target != france:
            # The player is never auto-conscripted into an eclipse
            # coalition — France joins wars by the player's own hand.
            qualifying = [n for n in qualifying if n != france]

        # Check cancellation (momentum rule §3c). The floor sits the stock
        # distance (60 - 40) under the gate the brew started at (the
        # October 27, 2026 sweep): with the Congress gate lowered to 40
        # (GE-3 §2.5) the fixed floor of 40 cancelled the brew on its
        # first decaying tick, every time - the CRITICAL card flicked on
        # and off and the league never declared. Stock gate: 40, as before.
        # FUN-2: against France in an armed world the brew holds only while
        # the league it would form still has its three (`fear.league_min`).
        from backend.game_logic import fear as _fear_brew
        _too_few = bool(brewing_target == france and _fear_brew.chooses(world)
                        and not a_league_the_brew_could_form(world, qualifying, france))
        if (brewing_threat < brew_cancel_floor(world, brewing_target) or len(qualifying) == 0
                or _too_few):
            world.coalition_brewing = None
            world.notifications.dismiss_by_type(COALITION_BREWING)
            events.append({
                "type": "coalition_brewing_cancelled",
                "message": "The coalition effort has collapsed.",
            })
            world.log_event({"type": "coalition_brewing_cancelled"})
        else:
            # Decrement countdown
            brewing["turns_remaining"] = brewing.get("turns_remaining", 1) - 1
            brewing["qualifying_nations"] = qualifying
            _held = bool(_paris and brewing_target == france)
            if _held:
                brewing["turns_remaining"] = max(1, int(brewing["turns_remaining"]))

            # Check instant override (§3d: threat ≥80 during brewing).
            # Pin 16(c): a NON-player target never instant-forms — the
            # countdown is the structural guarantee of ≥1 brewing turn.
            if brewing_threat >= THREAT_INSTANT_MIN and brewing_target == france and not _held:
                result = form_coalition(qualifying, world)
                if result.get("success"):
                    events.append({
                        "type": "coalition_declared",
                        "message": f"{result['coalition_name']} declared! (Instant — threat {world.threat_level})",
                        "coalition": result,
                    })
            elif brewing["turns_remaining"] <= 0:
                # Countdown expired — declare
                result = form_coalition(qualifying, world, target=brewing_target)
                if result.get("success"):
                    events.append({
                        "type": "coalition_declared",
                        "message": f"{result['coalition_name']} declared!",
                        "coalition": result,
                    })
                else:
                    # Not enough nations — cancel
                    world.coalition_brewing = None
                    world.notifications.dismiss_by_type(COALITION_BREWING)
                    if brew_follows_formation():
                        # T0-F (GR-39): the failed formation rests the
                        # chanceries and says so — without the cooldown,
                        # 7b re-brews the same impossible set on its next
                        # pass and the player reads a fresh "brewing"
                        # every three turns forever. §7c's threat-90
                        # override still clears it for a France emergency.
                        world.coalition_cooldown = max(
                            int(world.coalition_cooldown),
                            int(COALITION_COOLDOWN_TURNS))
                        events.append({
                            "type": "coalition_brewing_cancelled",
                            "message": "The coalition effort has collapsed.",
                        })
                        world.log_event(
                            {"type": "coalition_brewing_cancelled"})
            elif brewing_target == france:
                # Update notification with remaining turns. Review fix
                # [S-D r1]: the CRITICAL anti-France alarm copy must never
                # fire for an ECLIPSE brewing — that countdown stays on the
                # campaign log/ledger surfaces, matching the 7b block's
                # deliberate no-notification choice.
                world.notifications.dismiss_by_type(COALITION_BREWING)
                world.notifications.add(create_notification(
                    COALITION_BREWING,
                    NotificationPriority.CRITICAL,
                    brewing_notice_title(int(brewing["turns_remaining"]), _held),
                    brewing_notice_body(qualifying, int(brewing["turns_remaining"]), _held),
                    int(world.current_turn),
                    details={
                        "qualifying_nations": qualifying,
                        "turns_remaining": int(brewing["turns_remaining"]),
                        **({"waits_on_paris": True} if _held else {}),
                    },
                ))

    # ────────── 7. Threshold check (if not brewing, no active coalition) ──────────
    elif not world.active_coalition:
        threat = world.threat_level

        # §7c: Cooldown override at 90+
        if threat >= THREAT_OVERRIDE_COOLDOWN_MIN and world.coalition_cooldown > 0:
            world.coalition_cooldown = 0  # Override

        # Can only form if no cooldown
        if world.coalition_cooldown <= 0:
            qualifying = get_qualifying_nations(world)

            if threat >= THREAT_INSTANT_MIN and qualifying and not _paris:
                # §3d: Instant declaration at 80+ (SF-RR7: while the Congress
                # holds the league, the instant bar brews instead, below)
                result = form_coalition(qualifying, world)
                if result.get("success"):
                    events.append({
                        "type": "coalition_declared",
                        "message": f"{result['coalition_name']} declared! (Instant — threat {threat})",
                        "coalition": result,
                    })
            elif (threat >= brewing_gate(world) and qualifying
                  and (not brew_follows_formation()
                       or a_league_the_brew_could_form(
                           world, qualifying, france))):
                # §3c: Start brewing at 60+ (GE-3: 40 while the Congress sits
                # and two great powers refuse it). T0-F (GR-4's sibling,
                # Rule 10): the same formation-gate read as the eclipse
                # brew — one qualifying court with nobody at war with
                # France cannot form a league either.
                world.coalition_brewing = {
                    "qualifying_nations": qualifying,
                    "turns_remaining": BREWING_COUNTDOWN,
                    "started_turn": int(world.current_turn),
                    "threat_at_start": int(threat),
                }
                world.notifications.add(create_notification(
                    COALITION_BREWING,
                    NotificationPriority.CRITICAL,
                    brewing_notice_title(BREWING_COUNTDOWN, bool(_paris)),
                    "A coalition is brewing against France. "
                    + brewing_notice_body(qualifying, BREWING_COUNTDOWN, bool(_paris)),
                    int(world.current_turn),
                    details={
                        "qualifying_nations": qualifying,
                        "turns_remaining": BREWING_COUNTDOWN,
                        **({"waits_on_paris": True} if _paris else {}),
                    },
                ))
                world.log_event({
                    "type": "coalition_brewing_started",
                    "qualifying_nations": qualifying,
                    "threat_level": int(threat),
                })
                events.append({
                    "type": "coalition_brewing_started",
                    "message": f"A coalition is brewing! {', '.join(qualifying)} are consulting.",
                    "qualifying_nations": qualifying,
                    "turns_remaining": BREWING_COUNTDOWN,
                })

                # R83: Dispatch event for coalition brewing
                from backend.game_logic.dispatch import queue_dispatch_event
                queue_dispatch_event(world, "diplomatic_coalition_brewing", {}, "always")

        # Threat tier notifications (regardless of cooldown)
        _check_threat_notifications(world)

    # ────────── 7b. The eclipse pass (AI-4a step 6 + D3) ──────────
    # A coalition against a NON-player hegemon forms only when that power's
    # bloc share exceeds France's own AND no coalition (any target) is
    # active or brewing — the §16.1-8 exclusive ruling. It always brews
    # (never instant — pin 16c's structural ≥1-turn guarantee), and the
    # player is never auto-conscripted (France joins wars by the player's
    # own hand).
    if (not world.active_coalition and not world.coalition_brewing
            and world.coalition_cooldown <= 0):
        _eclipse = _eclipse_candidate(world)
        if _eclipse is not None:
            _tgt, _tgt_threat = _eclipse
            _eclipse_qualifying = [
                n for n in get_qualifying_nations(world, target=_tgt)
                if n != france
            ]
            # T0-F (GR-4 / GR-39): no brew a formation cannot follow.
            if _eclipse_qualifying and (
                    not brew_follows_formation()
                    or a_league_the_brew_could_form(
                        world, _eclipse_qualifying, _tgt)):
                world.coalition_brewing = {
                    "qualifying_nations": _eclipse_qualifying,
                    "turns_remaining": BREWING_COUNTDOWN,
                    "started_turn": int(world.current_turn),
                    "threat_at_start": int(_tgt_threat),
                    "target_nation": _tgt,
                }
                world.log_event({
                    "type": "coalition_brewing_started",
                    "qualifying_nations": _eclipse_qualifying,
                    "threat_level": int(_tgt_threat),
                    "target_nation": _tgt,
                })
                from backend.display_names import humanize_entity_name
                events.append({
                    "type": "coalition_brewing_started",
                    "message": (
                        f"A coalition is brewing against "
                        f"{humanize_entity_name(_tgt)}! "
                        f"{', '.join(humanize_entity_name(n) for n in _eclipse_qualifying)} "
                        f"are consulting."),
                    "qualifying_nations": _eclipse_qualifying,
                    "turns_remaining": BREWING_COUNTDOWN,
                    "target_nation": _tgt,
                })
                # Review fix [r6 LOW]: the eclipse brewing is VISIBLE from
                # turn 1 — a NORMAL-priority rail notice (it is Europe's
                # business, not France's crisis) + its own dispatch line.
                world.notifications.add(create_notification(
                    COALITION_BREWING,
                    NotificationPriority.NORMAL,
                    f"Coalition Brewing Against {humanize_entity_name(_tgt)}",
                    (f"{', '.join(humanize_entity_name(n) for n in _eclipse_qualifying)} "
                     f"are consulting against "
                     f"{humanize_entity_name(_tgt)}. "
                     f"{BREWING_COUNTDOWN} turns until declaration."),
                    int(world.current_turn),
                    details={
                        "qualifying_nations": _eclipse_qualifying,
                        "turns_remaining": BREWING_COUNTDOWN,
                        "target_nation": _tgt,
                    },
                ))
                from backend.game_logic.dispatch import queue_dispatch_event
                queue_dispatch_event(
                    world, "diplomatic_coalition_brewing_other",
                    {"target": humanize_entity_name(_tgt)}, "always")

    # ────────── 7c. FUN-2: the standing league and fear ──────────
    # A member that joined by fear and fell under the leave line goes home
    # first (it is free to take France's peace); then every court that now
    # qualifies joins the league that stands. Unarmed or no league: nothing.
    events.extend(_fear.faded_home(world))
    events.extend(_fear.standing_joins(world))

    # ────────── 8. Update posture if coalition active (§4c) ──────────
    if world.active_coalition:
        posture = get_coalition_posture(world)
        world.active_coalition["strategic_posture"] = posture
        world.active_coalition["posture_last_updated"] = int(world.current_turn)

    # ────────── 9. Dissolution check (§7a) ──────────
    if world.active_coalition:
        reason = check_dissolution(world)
        if reason:
            events.extend(dissolve_coalition(world, reason))

    # ────────── 10. B-Hegemony end-of-turn hooks (§7.3) ──────────
    # Run ONCE per turn, AFTER all state mutations, to catch end-of-turn
    # share changes that didn't pass through a ratification seam.
    try:
        _check_hegemony_band_crossing(world, caller="process_coalition_turn:end")
    except Exception as exc:
        report(exc, "coalition.process_coalition_turn: _check_hegemony_band_crossing")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] end-of-turn band-crossing check failed on "
            f"turn {int(getattr(world, 'current_turn', 1) or 1)}: {exc}"
        )
    # Relaxation aside — evaluates ONCE per turn per §7.3 contract.
    try:
        _emit_relaxation_aside(world)
    except Exception as exc:
        report(exc, "coalition.process_coalition_turn: _emit_relaxation_aside")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] end-of-turn relaxation check failed on "
            f"turn {int(getattr(world, 'current_turn', 1) or 1)}: {exc}"
        )
    # Reset memory on drop below 33%.
    try:
        hegemon, share = _identify_max_bloc_share(world)
        if hegemon is None or share < 0.33:
            world.hegemony_signal_high_water = 0
            world.hegemony_signal_hegemon = None
            world.hegemony_relaxation_bands_fired = set()
    except Exception as exc:
        report(exc, "coalition.process_coalition_turn: _identify_max_bloc_share")
        from backend.utils.debug import debug_print
        debug_print(
            f"[HEGEMONY] end-of-turn reset-below-33 check failed on "
            f"turn {int(getattr(world, 'current_turn', 1) or 1)}: {exc}"
        )

    return events


def _check_threat_notifications(world) -> None:
    """Emit threat tier notifications when thresholds are crossed.

    B-Hegemony: the legacy anonymous `"Diplomatic Tension"` /
    `"European Courts Concerned"` clues are retired for hegemony-driven
    share changes per §7.3 "Legacy anonymous hegemony clue retirement".
    We keep the tier emit sites for PURE event-threat accrual (battles,
    captures, vassalizations without hegemony crossings), but suppress
    the tier line on the same turn a `balance_of_europe_shifted` beat
    fired — those anonymous clues would be duplicate clues for the
    named-diplomat beat.
    """
    threat = world.threat_level

    # GE-1 E2: no murmurs from courts that no longer exist.
    if no_court_left_to_alarm(world):
        return

    # B-Hegemony: suppress the legacy tier line on the same turn a
    # named `balance_of_europe_shifted` beat fired. This is the cleanest
    # cut: the two notification families are still allowed to exist, but
    # one turn's share-crossing cannot produce both.
    current_turn = int(getattr(world, "current_turn", 0))
    balance_fired_this_turn = any(
        n.get("type") == BALANCE_OF_EUROPE_SHIFTED
        and int(n.get("turn_created", 0) or 0) == current_turn
        for n in world.notifications.get_pending()
    )

    if threat >= THREAT_MURMURS_MIN:
        # Dismiss tension, add murmurs (persistent until < 30)
        world.notifications.dismiss_by_type(COALITION_THREAT_TENSION)
        # Only add if not already present AND no balance beat this turn
        existing = [n for n in world.notifications.get_pending()
                    if n.get("type") == COALITION_MURMURS]
        if not existing and not balance_fired_this_turn:
            world.notifications.add(create_notification(
                COALITION_MURMURS,
                NotificationPriority.HIGH,
                "European Courts Concerned",
                f"Threat level: {int(threat)}. The courts of Europe grow restless.",
                int(world.current_turn),
            ))
    elif threat >= THREAT_TENSION_MIN:
        # Dismiss murmurs if threat dropped
        world.notifications.dismiss_by_type(COALITION_MURMURS)
        existing = [n for n in world.notifications.get_pending()
                    if n.get("type") == COALITION_THREAT_TENSION]
        if not existing and not balance_fired_this_turn:
            world.notifications.add(create_notification(
                COALITION_THREAT_TENSION,
                NotificationPriority.HIGH,
                "Diplomatic Tension",
                f"Threat level: {int(threat)}. The courts are uneasy.",
                int(world.current_turn),
            ))
    else:
        # Calm — dismiss all threat notifications
        world.notifications.dismiss_by_type(COALITION_THREAT_TENSION)
        world.notifications.dismiss_by_type(COALITION_MURMURS)


# ════════════════════════════════════════════════════════════════
# SF-LB-3 "Europe arms in plain sight" (Score Finish Step 7b)
# ════════════════════════════════════════════════════════════════
# The quiet middle of a winning campaign is not empty, it is untold: the
# Armed Peace (SR-G7) was admitted only because it is visible and can be
# played against, and the number that decides the next league — a court's
# relation against -10 — could already be bought (a design buy-off,
# Talleyrand's missions) with nothing telling the player. ONE pure reader,
# `league_forecast`, says per court whether it would join a league, what
# its war would reopen, who pays it, and the price to keep it out; the
# dispatch's rows and headlines, the Balance of Europe tab, the desk and the
# counsel all read it. Display only (GR6): no AI consumes it and no AI
# courting rung is built or promised (GR9). False = no reader: every surface
# reads as it did.
THE_LEAGUE_IS_SEEN = True
# `qualifies_for_coalition`'s own bar: a court BELOW it joins a league.
LEAGUE_KEEP_OUT_RELATION = -10
# How far the consultation is projected; past it "no league gathers at this
# pace".
LEAGUE_PROJECTION_LIMIT = 40
# The fuse is told at these turns left, never as a streak.
LEAGUE_FUSE_BEATS = (8, 4, 2)

LEAGUE_JOINS = "joins"          # qualifies now; a relation price keeps it out
LEAGUE_REFUSES = "refuses"      # a Congress refuser: joins whatever its relations
LEAGUE_BOUND = "bound"          # held out by a fresh peace with the target
LEAGUE_TRUCE = "truce"          # EA-19: a truce with the target binds her (R99)
LEAGUE_SPARED = "spared"        # answers the sitting Congress, or a truce with us
LEAGUE_OUT = "out"              # relations at or above the bar
LEAGUE_AT_WAR = "at_war"        # already at war with the target
_LEAGUE_ORDER = {LEAGUE_JOINS: 0, LEAGUE_REFUSES: 1, LEAGUE_BOUND: 2,
                 LEAGUE_TRUCE: 3, LEAGUE_SPARED: 4, LEAGUE_OUT: 5,
                 LEAGUE_AT_WAR: 6}


def league_clock(world, target: Optional[str] = None,
                 first_joiner: Optional[int] = 0,
                 _forecast: Optional[Dict[str, Any]] = None) -> Dict[str, Optional[int]]:
    """Ticks until the courts CONSULT against `target` (the alarm reaching
    the brewing gate with the cooldown spent and a court to consult) and
    until a league is DECLARED (the countdown's end, or at once at the
    instant bar) — {"consult": k, "declare": k} or None each when none
    gathers within LEAGUE_PROJECTION_LIMIT. 0 while a league brews or
    stands.

    Steps the coalition tick's own pieces with the board held still (no
    battle, no court changing its mind): the gains and decay of the RS-16
    forecast (SF7-X45: read on the tick's clock), the Armed Peace's clamp
    and rise with the fuse lit when the tick's quiet count reaches it, and
    step 7's cooldown — decremented before the threshold check, so the k-th
    tick may brew once k reaches it. A court's membership is re-read on
    every tick of the countdown, so the declaration is the deadline a
    keep-out price must beat. `first_joiner` is the first tick at which any
    court qualifies (0 = now; None = no court would). The player's slot
    only: any other target reads None."""
    out: Dict[str, Optional[int]] = {"consult": None, "declare": None}
    player = getattr(world, "player_nation", None)
    tgt = target or player
    coalition = getattr(world, "active_coalition", None)
    if coalition and (coalition.get("target_nation") or player) == tgt:
        return {"consult": 0, "declare": 0}
    # SF-RR7: while the Congress holds the league, no declaration falls
    # before the tick after the sitting's last (`congress.hold_lifts_in`) —
    # the deadline if the Congress fails; a signed one dismisses the brew.
    lift = 0
    if tgt == player:
        from backend.game_logic import congress as _congress
        if _congress.league_waits_on_paris(world, tgt):
            lift = int(_congress.hold_lifts_in(world))
    brewing = getattr(world, "coalition_brewing", None)
    if brewing and (brewing.get("target_nation") or player) == tgt:
        return {"consult": 0,
                "declare": int(max(1, int(brewing.get("turns_remaining", 1) or 1), lift))}
    if tgt != player or first_joiner is None:
        return out
    if no_court_left_to_alarm(world, tgt):
        return out
    fc = _forecast if _forecast is not None else forecast_alarm_tick(world)
    gate = int(brewing_gate(world, tgt))
    cooldown = int(getattr(world, "coalition_cooldown", 0) or 0)
    level = int(fc.get("now", 0))
    gains = sum(int(amount) for label, amount in (fc.get("gains") or [])
                if not str(label).startswith("the armed peace"))
    decay = int(fc.get("decay", 0))
    reading = dict(armed_peace_reading(world))
    quiet = int(reading.get("quiet_turns", 0))
    holds = bool(reading.get("holds") and reading.get("hegemon") == tgt)
    if not holds and gains - decay <= 0 and level < gate:
        return out
    for k in range(1, LEAGUE_PROJECTION_LIMIT + 1):
        r_k = dict(reading)
        if holds:
            r_k["rise"] = (int(ARMED_PEACE_RISE)
                           if quiet + k >= ARMED_PEACE_FUSE_TURNS else 0)
        raised = int(min(100, max(0, level + gains)))
        applied = armed_peace_decay(r_k, tgt, raised, decay)
        after = int(max(0, raised - applied)) if applied > 0 else raised
        after = int(min(100, after + armed_peace_rise(r_k, tgt, after)))
        may_brew = (k >= cooldown or after >= THREAT_OVERRIDE_COOLDOWN_MIN)
        if may_brew and k >= int(first_joiner):
            if after >= THREAT_INSTANT_MIN:
                return {"consult": k, "declare": max(k, lift)}
            if after >= gate:
                return {"consult": k, "declare": max(k + int(BREWING_COUNTDOWN), lift)}
        level = after
    return out


def _league_signature(world, tgt: str) -> tuple:
    """What can move inside one turn — the cache's key: the target's
    relations and states, the alarm and its clocks, the instruments, the
    Congress, the purse and the points, and the player's own army (a
    battle restarts the fuse; a conquest moves the alarm's gains)."""
    player = getattr(world, "player_nation", None)
    rel = tuple(sorted((k, int(v or 0)) for k, v in
                       (getattr(world, "nation_relations", {}) or {}).items()
                       if tgt in str(k).split("|")))
    states = tuple(sorted((k, str(v)) for k, v in
                          (getattr(world, "diplomatic_states", {}) or {}).items()
                          if tgt in str(k).split("|")))
    # EA-19: the pair cooldowns the declaration reads (R99) bind a court out
    # of the league — the rows read them, so the cache must.
    cooldowns = tuple(sorted((k, int(v or 0)) for k, v in
                             (getattr(world, "armistice_cooldowns", {}) or {}).items()
                             if tgt in str(k).split("|")))
    congress_state = getattr(world, "congress", None)
    mission = getattr(world, "active_diplomatic_mission", None)
    army = tuple(sorted((m.name, str(getattr(m, "location", "")),
                         int(getattr(m, "strength", 0) or 0),
                         int(getattr(m, "last_battle_turn", -1) or -1))
                        for m in getattr(world, "marshals", {}).values()
                        if getattr(m, "nation", None) == tgt))
    # S14E-35: the world's own record of the court's last battle moves the
    # fuse too (a stamp with no marshal change must not read a stale forecast).
    army += (("battle", int(((getattr(world, "last_battle_turn_by_nation", None)
                              or {}).get(tgt, 0)) or 0)),)
    return (int(getattr(world, "current_turn", 0) or 0), tgt,
            int((getattr(world, "threat_by_target", {}) or {}).get(tgt, 0) or 0),
            int(getattr(world, "coalition_cooldown", 0) or 0), rel, states,
            len(getattr(world, "directed_sponsorships", []) or []),
            len(getattr(world, "compensation_bargains", []) or []),
            tuple(sorted((getattr(world, "vassals", {}) or {}).keys())),
            str(congress_state.get("status", "")) if isinstance(congress_state, dict) else "",
            bool(getattr(world, "active_coalition", None)),
            bool(getattr(world, "coalition_brewing", None)),
            int((getattr(world, "nation_gold", {}) or {}).get(player, 0) or 0),
            int(getattr(world, "diplomatic_points", 0) or 0),
            str((mission or {}).get("target", "")) if isinstance(mission, dict) else "",
            len(world.get_nation_regions(tgt)) if hasattr(world, "get_nation_regions") else 0,
            army, cooldowns,
            # FUN-2: the fear the rows read (and the regions France's house
            # holds — a capture moves a border or a stake).
            tuple(sorted((getattr(world, "court_grudges", None) or {}).items())),
            bool(getattr(world, "fear_rules", None)))


def league_forecast(world, target: Optional[str] = None) -> Dict[str, Any]:
    """SF-LB-3: the ONE pure reader of the next league against `target` (the
    player when None). Per court (`courts`, joiners first, great powers
    first, the most hostile first):

        nation, display, major, relation, state, status (LEAGUE_*), reason
        need        the relation that lifts a joiner to the bar (confirmed:
                    `qualifies_for_coalition(relation_shift=need)` is False)
        road        (turns, dp) — Talleyrand's Improve Relations mission to
                    the bar (`diplomacy.courtship_road`, the helper RS-D1's
                    quote reads too); None when no road reaches it
        out_of_time the road is longer than the league's declaration
        buyoff / buyoff_refusal / buyoff_alone / road_with_buyoff — the
                    design's price (`compute_buyoff_price`), the verb's own
                    gate ('' = it would be carried out), whether its +5
                    alone lifts the court, the road from relation + 5
        sponsors    [{payer, amount}] live sponsorships of it against us
        titles      our treaty titles its war would reopen
                    (`game_end.treaty_titles_between`, the break rule's own);
                    `titles_contested` while the Congress sits (RS-2)
        bound_turns PR-1's fresh-peace floor left

    plus `consult_turns` / `consult_turn` / `declare_turns` /
    `declare_turn` (`league_clock`), `armed_peace`, `brewing`, `formed`,
    `joiners`. Writes nothing; cached for the turn on what an order can
    move (GR8)."""
    player = getattr(world, "player_nation", None)
    tgt = target or player
    out: Dict[str, Any] = {"target": tgt, "courts": [], "joiners": [],
                           "consult_turns": None, "consult_turn": None,
                           "declare_turns": None, "declare_turn": None,
                           "armed_peace": {}, "brewing": None, "formed": False,
                           "waits_on_paris": ""}
    if not THE_LEAGUE_IS_SEEN or world is None or not tgt:
        return out
    key = _league_signature(world, tgt)
    cache = getattr(world, "_league_forecast_cache", None)
    if isinstance(cache, dict) and cache.get("key") == key:
        return cache["value"]
    from backend.game_logic import congress as _congress
    from backend.game_logic.diplomacy import courtship_road
    from backend.game_logic.formations import formed_display_name
    from backend.game_logic.game_end import treaty_titles_between
    from backend.game_logic.instruments import (
        BUYOFF_RELATION_BONUS, buy_off_refusal, compute_buyoff_price,
        live_sponsorships_for)
    is_player = tgt == player
    sitting = bool(is_player and _congress.sitting(world))
    majors = set(_congress.great_powers(world))
    vassals = getattr(world, "vassals", {}) or {}
    # FUN-2: the player's league is chosen by fear in an armed world — the
    # rows say a court's fear and why it stays out, and carry no relation
    # price (relations no longer keep a court out of it).
    from backend.game_logic import fear as _fear
    fear_on = bool(is_player and _fear.chooses(world))
    rows: List[Dict[str, Any]] = []
    for nation in world.get_active_nations():
        if nation == tgt or nation in vassals:
            continue
        relation = int(_get_relation(world, tgt, nation))
        state = str(_get_diplo_state(world, tgt, nation))
        row: Dict[str, Any] = {
            "nation": nation, "display": formed_display_name(world, nation),
            "major": nation in majors, "relation": relation, "state": state,
            "status": "", "reason": "", "need": 0, "road": None,
            "out_of_time": False, "buyoff": None, "buyoff_refusal": "",
            "buyoff_alone": False, "road_with_buyoff": None, "sponsors": [],
            "titles": [], "titles_contested": False, "bound_turns": 0}
        row["sponsors"] = [
            {"payer": str(r.get("payer") or ""),
             "amount": int(r.get("amount_per_turn", 0) or 0)}
            for r in live_sponsorships_for(world, nation)
            if r.get("kind") == "sponsorship" and r.get("aim") == tgt]
        row["titles"] = treaty_titles_between(world, nation, tgt, house=tgt)
        row["titles_contested"] = bool(row["titles"] and sitting)
        if fear_on:
            row["fear"] = int(_fear.fear_of(world, nation))
            row["border"] = bool(_fear.borders_house(world, nation))
            row["stake"] = bool(_fear.holds_stake(world, nation))
            row["ally"] = bool(world.are_allies(tgt, nation))
            row["why"] = ""
        priced = False
        if state == "WAR":
            row["status"] = LEAGUE_AT_WAR
        elif fear_on:
            spared = _congress.spared_from_coalition(world, nation, tgt)
            afraid = _fear.qualifies_by_fear(world, nation)
            if spared:
                row["status"], row["reason"] = LEAGUE_SPARED, spared
            elif qualifies_for_coalition(nation, world, target=tgt):
                if afraid:
                    row["status"] = LEAGUE_JOINS
                else:
                    row["status"] = LEAGUE_REFUSES
                    row["reason"] = "she refuses the Congress"
            else:
                left = fresh_peace_turns_left(nation, world, tgt)
                held = (_truce_cooldown_left(world, nation, tgt)
                        if A_TRUCE_BINDS_THE_LEAGUE else 0)
                if held > 0 and state == "ARMISTICE" and afraid:
                    row["status"], row["bound_turns"] = LEAGUE_TRUCE, int(held)
                elif max(left, held) > 0 and afraid:
                    row["status"] = LEAGUE_BOUND
                    row["bound_turns"] = int(max(left, held))
                else:
                    row["status"] = LEAGUE_OUT
                    row["why"] = _fear.why_out(world, nation)
        else:
            spared = (_congress.spared_from_coalition(world, nation, tgt)
                      if is_player else "")
            if spared:
                row["status"], row["reason"] = LEAGUE_SPARED, spared
            elif qualifies_for_coalition(nation, world, target=tgt):
                need = LEAGUE_KEEP_OUT_RELATION - relation
                if need <= 0 or qualifies_for_coalition(
                        nation, world, target=tgt, relation_shift=need):
                    row["status"] = LEAGUE_REFUSES
                    row["reason"] = "she refuses the Congress"
                else:
                    row["status"], row["need"] = LEAGUE_JOINS, int(need)
                    priced = True
            else:
                left = fresh_peace_turns_left(nation, world, tgt)
                # EA-19: the pair cooldown the declaration reads (R99). A
                # TRUCE is its own status — she cannot declare while it
                # holds, and when it ends it ends in peace or war, not in a
                # league — so the morning's beat does not file her with the
                # courts a fresh peace binds (whose news is the peace's own,
                # the morning it is signed). A cooldown under a PEACE binds
                # her as the peace's floor does.
                held = (_truce_cooldown_left(world, nation, tgt)
                        if A_TRUCE_BINDS_THE_LEAGUE else 0)
                if (held > 0 and state == "ARMISTICE"
                        and relation < LEAGUE_KEEP_OUT_RELATION):
                    row["status"], row["bound_turns"] = LEAGUE_TRUCE, int(held)
                elif max(left, held) > 0 and relation < LEAGUE_KEEP_OUT_RELATION:
                    row["status"] = LEAGUE_BOUND
                    row["bound_turns"] = int(max(left, held))
                    row["need"] = int(LEAGUE_KEEP_OUT_RELATION - relation)
                    priced = True
                else:
                    row["status"] = LEAGUE_OUT
        if priced and is_player:
            row["road"] = courtship_road(world, nation, LEAGUE_KEEP_OUT_RELATION)
            price = compute_buyoff_price(world, nation)
            if price is not None:
                row["buyoff"] = int(price)
                row["buyoff_refusal"] = buy_off_refusal(world, tgt, nation)
                lifted = relation + int(BUYOFF_RELATION_BONUS) >= LEAGUE_KEEP_OUT_RELATION
                row["buyoff_alone"] = bool(lifted)
                if not lifted:
                    row["road_with_buyoff"] = courtship_road(
                        world, nation, LEAGUE_KEEP_OUT_RELATION,
                        start=relation + int(BUYOFF_RELATION_BONUS))
        rows.append(row)
    if fear_on:
        rows.sort(key=lambda r: (_LEAGUE_ORDER.get(r["status"], 9),
                                 0 if r["major"] else 1, -int(r.get("fear", 0)),
                                 r["nation"]))
    else:
        rows.sort(key=lambda r: (_LEAGUE_ORDER.get(r["status"], 9),
                                 0 if r["major"] else 1, r["relation"], r["nation"]))
    out["courts"] = rows
    out["joiners"] = [r["nation"] for r in rows
                      if r["status"] in (LEAGUE_JOINS, LEAGUE_REFUSES)]
    first_joiner: Optional[int] = 0 if out["joiners"] else None
    if fear_on and out["joiners"] and not a_league_the_brew_could_form(
            world, list(out["joiners"]), tgt):
        # FUN-2: a league needs three — joiners too few to make one gather none.
        first_joiner = None
        out["too_few"] = True
    bound = [int(r["bound_turns"]) for r in rows if r["status"] == LEAGUE_BOUND]
    if first_joiner is None and bound:
        first_joiner = min(bound)
    fc = forecast_alarm_tick(world) if is_player else None
    clock = league_clock(world, tgt, first_joiner=first_joiner, _forecast=fc)
    turn = int(getattr(world, "current_turn", 0) or 0)
    for name in ("consult", "declare"):
        value = clock.get(name)
        out[f"{name}_turns"] = value
        out[f"{name}_turn"] = turn + int(value) if value is not None else None
    out["armed_peace"] = dict(armed_peace_reading(world)) if is_player else {}
    # SF-RR7: the Congress's hold on the league, named (the clock reads it).
    out["waits_on_paris"] = _congress.league_waits_on_paris(world, tgt) if is_player else ""
    brewing = getattr(world, "coalition_brewing", None)
    if brewing and (brewing.get("target_nation") or player) == tgt:
        out["brewing"] = {"turns_remaining": int(brewing.get("turns_remaining", 0) or 0)}
    coalition = getattr(world, "active_coalition", None)
    out["formed"] = bool(coalition and (coalition.get("target_nation") or player) == tgt)
    declare = out["declare_turns"]
    for row in rows:
        if row["status"] not in (LEAGUE_JOINS, LEAGUE_BOUND) or not is_player:
            continue
        if declare is None:
            continue
        road = row["road"]
        quick = (row["buyoff"] is not None and row["buyoff_alone"]
                 and not row["buyoff_refusal"])
        row["out_of_time"] = bool(not quick and (road is None
                                                 or int(road[0]) > int(declare)))
    world._league_forecast_cache = {"key": key, "value": out}
    return out


def _truce_cooldown_left(world, nation: str, target: str) -> int:
    """EA-19: the declaration's own cooldown reading
    (`diplomacy.declaration_cooldown_left`), for the forecast's rows."""
    from backend.game_logic.diplomacy import declaration_cooldown_left
    return int(declaration_cooldown_left(world, nation, target))


def _minus(value: int) -> str:
    """A relation as the tables print it: −36, +12, 0."""
    value = int(value)
    if value < 0:
        return f"−{abs(value)}"
    return f"+{value}" if value > 0 else "0"


def league_price_clause(world, row: Dict[str, Any]) -> str:
    """The price to keep one court out, in the forecast's own figures:
    Talleyrand's road to the bar, then the buy-off beside it (alone, or the
    shorter road it leaves, or the gate that refuses it today). '' when
    there is no price to name."""
    from backend.display_names import plural
    parts: List[str] = []
    road = row.get("road")
    bar = _minus(LEAGUE_KEEP_OUT_RELATION)
    if road is not None:
        parts.append(f"Talleyrand brings her to {bar} in "
                     f"{plural(int(road[0]), 'turn')} ({int(road[1])} DP)")
    price = row.get("buyoff")
    if price is not None:
        # S14G-9 / S14G-D6: the buy-off's own words of what it does to her place
        # in a league - the +relations is the lever (the design's sleep is not),
        # from the ONE builder the quote and the footer call
        from backend.game_logic.instruments import buyoff_league_clause
        if row.get("buyoff_alone"):
            clause = (f"buying off her design ({int(price):,} gold) is enough "
                      f"alone ({buyoff_league_clause(int(row.get('relation', 0)))})")
        else:
            clause = f"buying off her design costs {int(price):,} gold"
            with_buy = row.get("road_with_buyoff")
            if (with_buy is not None and road is not None
                    and int(with_buy[0]) < int(road[0])):
                clause += (f" and shortens the road to "
                           f"{plural(int(with_buy[0]), 'turn')}")
            clause += f" ({buyoff_league_clause()})"
        if row.get("buyoff_refusal"):
            clause += f" (not today: {row['buyoff_refusal']})"
        parts.append(clause)
    return "; ".join(parts)


def league_row_text(world, row: Dict[str, Any], forecast: Dict[str, Any]) -> str:
    """One court's line in the league's table — the dispatch's coalition
    section, the Balance of Europe tab and the desk all print it. Formed
    names only (R7); the forecast's own figures (shown = applied)."""
    from backend.display_names import plural
    name = str(row.get("display") or row.get("nation") or "")
    status = row.get("status")
    rel = _minus(int(row.get("relation", 0)))
    if status == LEAGUE_AT_WAR:
        return f"{name} — at war with us."
    if "fear" in row:
        return _fear_row_text(world, row, forecast, name)
    if status == LEAGUE_SPARED:
        return (f"{name} — relations {rel}, but {row.get('reason') or 'spared'}: "
                f"she is not marched into a league while the Congress sits.")
    if status == LEAGUE_TRUCE:
        return (f"{name} — relations {rel}, but our truce binds her "
                f"{plural(int(row.get('bound_turns', 0)), 'more turn')}: she "
                f"cannot declare on us while it holds.")
    if status == LEAGUE_OUT:
        margin = int(row.get("relation", 0)) - LEAGUE_KEEP_OUT_RELATION + 1
        return (f"{name} — relations {rel}: she stays out of a league "
                f"(a fall of {margin} would bring her in)."
                f"{_league_design_sentence(world, row, forecast)}")
    if status == LEAGUE_BOUND:
        head = (f"{name} — relations {rel}, but her peace with us binds her "
                f"{plural(int(row.get('bound_turns', 0)), 'more turn')}; then she may join.")
    else:
        head = f"{name} — relations {rel}: she would join."
    detail = league_row_detail(world, row, forecast)
    return f"{head} {detail}".strip()


def _fear_row_text(world, row: Dict[str, Any], forecast: Dict[str, Any], name: str) -> str:
    """FUN-2: one court's line when the league is chosen by fear — its fear
    of France, then what it would do and why, in plain words."""
    from backend.display_names import plural
    from backend.game_logic import fear as _fear
    fear = int(row.get("fear", 0))
    line = _fear.rule(world, "join")
    status = row.get("status")
    head = f"{name} — fear of France {fear}"
    if status == LEAGUE_SPARED:
        return (f"{head}, but {row.get('reason') or 'spared'}: she is not marched "
                f"into a coalition while the Congress sits.")
    if status == LEAGUE_TRUCE:
        return (f"{head}, but our truce binds her "
                f"{plural(int(row.get('bound_turns', 0)), 'more turn')}: she cannot "
                f"declare on us while it holds.")
    if status == LEAGUE_BOUND:
        return (f"{head}, but her peace with us binds her "
                f"{plural(int(row.get('bound_turns', 0)), 'more turn')}; then she may "
                f"join.")
    if status == LEAGUE_OUT:
        why = str(row.get("why") or "")
        return f"{head}: she stays out of a coalition ({why})." if why else f"{head}: she stays out of a coalition."
    if status == LEAGUE_REFUSES:
        return f"{head}: {league_row_detail(world, row, forecast)}".strip()
    # LEAGUE_JOINS
    reason = "she borders us" if row.get("border") else "she lost or wants land we hold"
    text = f"{head} (past {line}) and {reason}: she would join."
    if forecast.get("too_few") and not forecast.get("formed"):
        text += (f" A coalition needs {_fear.league_min(world)} countries, so none gathers "
                 f"yet.")
    detail = league_row_detail(world, row, forecast)
    return f"{text} {detail}".strip()


def _league_design_sentence(world, row: Dict[str, Any], forecast: Dict[str, Any]) -> str:
    """S14G-9 / S14G-D6 (Pre-Deploy S14h part 1, October 26, 2026): the row's
    sentence about her DESIGN - " Design bought off, 9 turns left; her league
    place is her relations." (the bargain `instruments.bargain_turns_left`
    reads), or " No design to buy off; her league place is her relations." for
    a court the forecast priced and `compute_buyoff_price` could not (it
    returns None once no design is live, and the buy-off clause used to vanish
    with nothing said in its place). Was: a bought-off court sat in the table as
    "she would join" with nothing to say the design slept - or for how long -
    and the dispatch told the player a court bought off was a regiment the
    league never fields. A court that refuses the Congress has a different
    place (her recognition), so it is told nothing of her relations. '' when
    there is nothing to say. A leading space, to follow a sentence."""
    status = row.get("status")
    if status not in (LEAGUE_JOINS, LEAGUE_BOUND, LEAGUE_OUT):
        return ""
    if "fear" in row:
        # FUN-2: a design bought off moves relations, and relations no
        # longer keep a court out of the player's league — nothing to say.
        return ""
    target = forecast.get("target")
    from backend.game_logic.instruments import buyoff_row_clause
    no_design = bool(status in (LEAGUE_JOINS, LEAGUE_BOUND)
                     and target == getattr(world, "player_nation", None)
                     and row.get("buyoff") is None)
    sentence = buyoff_row_clause(world, str(target or ""), str(row.get("nation") or ""),
                                 no_design=no_design)
    return f" {sentence}" if sentence else ""


def league_row_detail(world, row: Dict[str, Any], forecast: Dict[str, Any]) -> str:
    """The sentences after a court's head line — what her war would reopen,
    who pays her, and the price to keep her out (or why there is none) —
    the row's text and the `league_joins` headline both read them."""
    from backend.display_names import plural
    from backend.game_logic.collapse import _join
    status = row.get("status")
    # S14G-9: her design - bought off for N more turns, or none to buy - first
    text = _league_design_sentence(world, row, forecast)
    titles = list(row.get("titles") or [])
    if titles:
        if row.get("titles_contested"):
            text += (f" Her war would contest the titles she ceded — "
                     f"{_join(titles)} — while the Congress sits.")
        else:
            text += f" Her war would reopen the titles she ceded: {_join(titles)}."
    sponsors = list(row.get("sponsors") or [])
    if sponsors:
        from backend.game_logic.formations import formed_display_name
        payers = _join([formed_display_name(world, s["payer"]) for s in sponsors])
        gold = sum(int(s.get("amount", 0) or 0) for s in sponsors)
        verb_s = "s" if len(sponsors) == 1 else ""
        text += (f" {payers} pay{verb_s} her {gold:,} gold a turn against us."
                 if gold else
                 f" {payers} license{verb_s} her design against us.")
    if status == LEAGUE_REFUSES:
        # S14G-X78: "(D, then 7)" named bare keys the command line swallows
        # (the sibling of "(D key)" in this file's league beat).
        from backend.ai.counsel import key_hint
        return (text + " She refuses the Congress, so no courtship keeps her "
                       "out while it sits — her price is her recognition, on "
                       f"the Congress tab (press {key_hint('D', then='7')}).").strip()
    if "fear" in row:
        # FUN-2: fear, not relations, keeps her out — the honest levers.
        from backend.game_logic import fear as _fear
        if status == LEAGUE_JOINS and forecast.get("formed") and _fear.the_afraid_join_a_standing_league():
            text += " She joins the league that stands at the end of this turn."
        if status in (LEAGUE_JOINS, LEAGUE_BOUND):
            text += (f" Her fear falls {_fear.rule(world, 'fade')} a turn while we take "
                     f"nothing; an alliance or a truce with her keeps her out.")
        return text.strip()
    declare = forecast.get("declare_turns")
    if (A_STANDING_LEAGUE_IS_NOT_REOPENED and forecast.get("formed")
            and status in (LEAGUE_JOINS, LEAGUE_BOUND)):
        # EA-19's rider: a league that stands enrols nobody new
        # (`join_coalition` is the War of the Congress's alone), so a court
        # newly free to join is the NEXT league's, and her price keeps her
        # out of that one — never "she will march" into this.
        price = league_price_clause(world, row)
        return (f"{text} A league stands declared without her; she would "
                f"march in the next"
                + (f" — the price to keep her out: {price}." if price else ".")).strip()
    if row.get("out_of_time") and declare is not None:
        road = row.get("road")
        need = (f"Courtship needs {plural(int(road[0]), 'turn')}"
                if road is not None else
                f"No courtship reaches {_minus(LEAGUE_KEEP_OUT_RELATION)}")
        when = ("a league stands declared" if int(declare) == 0
                else f"a league would be declared in {plural(int(declare), 'turn')}")
        return f"{text} {need}; {when}. She will march.".strip()
    price = league_price_clause(world, row)
    if price:
        text += f" The price to keep her out: {price}."
    return text.strip()


def league_rows(world, target: Optional[str] = None) -> List[Dict[str, Any]]:
    """The league's table as the surfaces print it — every court that would
    join, is bound or spared, and every great power that stays out (a lesser
    court comfortably out is not listed; a court at war is in the war, not
    the league). Ints only (GR2)."""
    forecast = league_forecast(world, target)
    out: List[Dict[str, Any]] = []
    for row in forecast.get("courts") or []:
        status = row.get("status")
        if status == LEAGUE_AT_WAR:
            continue
        if status == LEAGUE_OUT and not row.get("major"):
            continue
        entry = {"nation": row["nation"], "display": row["display"],
                 "status": status, "major": bool(row.get("major")),
                 "relation": int(row.get("relation", 0)),
                 "out_of_time": bool(row.get("out_of_time")),
                 "text": league_row_text(world, row, forecast)}
        if "fear" in row:
            entry["fear"] = int(row.get("fear", 0))   # FUN-2 (GR2: an int)
        out.append(entry)
    return out


def league_summary_line(world, target: Optional[str] = None,
                        watch: bool = True) -> str:
    """The league in one line (the dispatch's coalition section, the desk):
    who would march, and when the courts consult and declare at this pace.
    '' when no court would join one and none is bound to."""
    from backend.display_names import plural
    from backend.game_logic.collapse import _join
    forecast = league_forecast(world, target)
    courts = forecast.get("courts") or []
    joiners = [r for r in courts if r["status"] in (LEAGUE_JOINS, LEAGUE_REFUSES)]
    bound = [r for r in courts if r["status"] == LEAGUE_BOUND]
    truce = [r for r in courts if r["status"] == LEAGUE_TRUCE]
    if forecast.get("formed"):
        return ""
    truce_tail = (f" Held by our truce: {_join([r['display'] for r in truce])}."
                  if truce else "")
    if not joiners and not bound:
        return (("No court would join a league against us today." + truce_tail)
                if courts else "")
    majors = [r["display"] for r in joiners if r["major"]]
    lesser = len(joiners) - len(majors)
    who_parts = list(majors)
    if lesser:
        who_parts.append(plural(lesser, "lesser court"))
    who = _join(who_parts) if who_parts else "no court yet"
    reading = forecast.get("armed_peace") or {}
    lead = ""
    if (watch and reading.get("holds") and reading.get("hegemon") == forecast.get("target")
            and int(reading.get("quiet_turns", 0)) >= 2):
        lead = f"Europe has watched us {plural(int(reading.get('quiet_turns', 0)), 'quiet turn')}. "
    consult, declare = forecast.get("consult_turn"), forecast.get("declare_turn")
    tail = ""
    if bound:
        tail = (f" Bound for now by a fresh peace: "
                f"{_join([r['display'] for r in bound])}.")
    tail += truce_tail
    # SF-RR7: while the Congress holds the league, the declaration is the
    # deadline if the Congress fails — named as such.
    paris = bool(forecast.get("waits_on_paris"))
    if forecast.get("brewing"):
        if paris and declare is not None:
            when = (f"The courts consult now and wait on Paris — no league declares "
                    f"while the Congress sits; if it fails, they declare on turn {int(declare)}")
        else:
            when = (f"The courts consult now and declare on turn {int(declare)}"
                    if declare is not None else "The courts consult now")
        return f"{lead}{when}: {who} would march.{tail}"
    if consult is not None:
        if paris:
            return (f"{lead}At this pace the courts consult on turn {int(consult)} and "
                    f"wait on Paris — if the Congress fails, they declare on turn "
                    f"{int(declare)}: {who} would march.{tail}")
        return (f"{lead}At this pace the courts consult on turn {int(consult)} "
                f"and declare on turn {int(declare)}: {who} would march.{tail}")
    if joiners:
        return (f"{lead}{who[0].upper()}{who[1:]} would join a league, but at "
                f"this pace none gathers within "
                f"{plural(LEAGUE_PROJECTION_LIMIT, 'turn')}.{tail}")
    return f"{lead}No court would join a league against us today.{tail}"


def league_cheapest_keep_out(world, target: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The cheapest order that keeps one court that would join a league out
    of it today — the counsel's and the realm line's ONE pick: a buy-off
    enough alone that the verb would carry out (least gold) first, else
    Talleyrand's shortest road that beats the declaration (fewest turns,
    then DP); a great power before a lesser court at equal cost. None when
    no court can be kept out in time. {nation, display, command, text}."""
    forecast = league_forecast(world, target)
    best = None
    for row in forecast.get("courts") or []:
        if row.get("status") != LEAGUE_JOINS:
            continue
        options = []
        if (row.get("buyoff") is not None and row.get("buyoff_alone")
                and not row.get("buyoff_refusal")):
            # S14G-X42 (Pre-Deploy S14h part 1, October 26, 2026): the counsel's
            # "Buy Off Their Design - keeps X out of the next league: ... is enough
            # alone" said it was enough and not WHY (the design's sleep is not what
            # keeps her out - the +5 past the line is). Built from the ONE builder
            # `league_price_clause` calls, with her live relation.
            from backend.game_logic.instruments import buyoff_league_clause
            options.append(((0, int(row["buyoff"]), 0 if row["major"] else 1),
                            f"buy off {row['nation']}",
                            f"F1 → {row['display']} → Buy Off Their Design",
                            f"buying off her design ({int(row['buyoff']):,} gold) is "
                            f"enough alone "
                            f"({buyoff_league_clause(int(row.get('relation', 0)))})"))
        road = row.get("road")
        if road is not None and not row.get("out_of_time"):
            from backend.display_names import plural
            options.append(((1, int(road[0]) * 1000 + int(road[1]), 0 if row["major"] else 1),
                            f"improve relations with {row['nation']}",
                            f"F1 → {row['display']} → Improve Relations",
                            f"Talleyrand brings her to {_minus(LEAGUE_KEEP_OUT_RELATION)} in "
                            f"{plural(int(road[0]), 'turn')} ({int(road[1])} DP)"))
        for key, command, control, clause in options:
            if best is None or key < best[0]:
                best = (key, row, command, control, clause)
    if best is None:
        return None
    _key, row, command, control, clause = best
    price = league_price_clause(world, row) or clause
    # DDB-X8 (Pre-Deploy S13b, found by DDB-10's sweep): the keep-out is
    # NAMED by its Cabinet control — the counsel's own rule ("a diplomatic
    # verb is never offered as a sentence to type"); the typed line it used
    # to quote ('buy off Prussia') was refused at the Cabinet door.
    return {"nation": row["nation"], "display": row["display"], "command": command,
            "control": control,
            "clause": clause,
            "text": (f"The cheapest court to keep out of it is {row['display']}: "
                     f"{price}."),
            "order_text": (f"The cheapest court to keep out of a league is "
                           f"{row['display']}: {clause} — {control}.")}


# ════════════════════════════════════════════════════════════════
# EAD-8 "The league's silent courts" (the economy gate, October 5, 2026 —
# `docs/SCORE_FINISH_SPEC.md` §6.8; `docs/DESIGN_REFINEMENT.md` EAD-8)
# ════════════════════════════════════════════════════════════════
# Even with the league declaring in its own right (SFR-DR1), Britain cannot
# cross the Channel and Russia's armies stand far east, and the dispatch said
# nothing of why a declared league did not strike. The reading names, for
# every member that has not struck our side inside the window, the reason —
# read off PUBLIC facts only (the investigation measured that France never
# sees most league corps): who holds which province, the diplomatic states,
# the naval crossing verdicts, and the enemy corps France itself sees
# (FULL / PARTIAL sightings). Display only (GR6); False = the shipped silence.
THE_LEAGUE_SAYS_WHO_HAS_NOT_MARCHED = True
LEAGUE_MARCH_WINDOW = 5          # turns: a court that fought our side inside it has marched
_LEAGUE_STRIKE_TYPES = ("battle", "garrison_assault", "bombardment")


def _our_side(world, target: str) -> set:
    """The target and its clients — the side a league strikes."""
    side = {target}
    for vassal, row in (getattr(world, "vassals", {}) or {}).items():
        lord = row.get("lord") if isinstance(row, dict) else None
        if lord == target:
            side.add(vassal)
    return side


def _struck_our_side(world, member: str, side: set, since_turn: int) -> bool:
    """Has `member` fought `side` (or taken a province from it) since
    `since_turn`? Read newest-first off the event log; the window is short,
    so the log's rolling cap does not hide it."""
    for e in reversed(getattr(world, "event_log", []) or []):
        try:
            t = int(e.get("turn", -1))
        except (TypeError, ValueError):
            continue
        if t < since_turn:
            break
        kind = e.get("type")
        if kind in _LEAGUE_STRIKE_TYPES:
            a, d = e.get("attacker_nation"), e.get("defender_nation")
            if (a == member and d in side) or (d == member and a in side):
                return True
        elif kind == "region_captured":
            if e.get("captured_by") == member and e.get("captured_from") in side:
                return True
    return False


def _road_bfs(world, member: str, sources: set, goals: set, *,
              lawful: bool, naval: bool):
    """Multi-source BFS from `sources` to any province in `goals`.
    `lawful`: every province entered on the way (not a goal) must be one
    `member` may enter (`_region_passable_for`). `naval`: a sea link counts
    only where the crossing gate lets `member` cross it. Returns the path
    (a list, sources first) or None."""
    from collections import deque
    crossing = None
    if naval and getattr(world, "fleets", None):
        from backend.game_logic.naval import crossing_allowed as crossing
    prev: Dict[str, Optional[str]] = {s: None for s in sources}
    queue = deque(sorted(sources))
    while queue:
        here = queue.popleft()
        region = world.regions.get(here)
        if region is None:
            continue
        for nxt in region.adjacent_regions:
            if nxt in prev or nxt not in world.regions:
                continue
            if crossing is not None and not crossing(world, member, here, nxt):
                continue
            if nxt in goals:
                path = [nxt, here]
                while prev.get(path[-1]) is not None:
                    path.append(prev[path[-1]])
                return list(reversed(path))
            if lawful and not world._region_passable_for(nxt, member):
                continue
            prev[nxt] = here
            queue.append(nxt)
    return None


def _blocking_courts(world, member: str, path: List[str]) -> List[str]:
    """The courts whose closed soil lies on `path` (between its first and
    last province) — the neutrals a straight road would cross."""
    out: List[str] = []
    for name in path[1:-1]:
        region = world.regions.get(name)
        controller = getattr(region, "controller", None)
        if (controller and controller != member and controller not in out
                and not world._region_passable_for(name, member)):
            out.append(controller)
    return out


def _barred_crossing(world, member: str, path: List[str]):
    """(shore, verdict) of the first sea link on `path` the crossing gate
    refuses `member`, or None."""
    if not path or not getattr(world, "fleets", None):
        return None
    # Row FUN, FUN-5: the straits too (`is_gated_crossing`).
    from backend.game_logic.naval import crossing_check, is_gated_crossing
    for a, b in zip(path, path[1:]):
        if is_gated_crossing(world, a, b):
            # the verdict's name alone is read: no refusal words (FUN5-81)
            verdict = crossing_check(world, member, a, b, words=False)
            if not verdict.get("allowed", True):
                return b, str(verdict.get("verdict") or "shut")
    return None


def _neutrality(world, blockers: List[str], fellows: set) -> str:
    """The closed soil named: the neutrality of the courts outside the
    league, and a fellow member's — league membership grants no passage."""
    from backend.game_logic.collapse import _join
    from backend.game_logic.formations import formed_display_name
    neutral = [formed_display_name(world, b) for b in blockers if b not in fellows]
    allied = [formed_display_name(world, b) for b in blockers if b in fellows]
    parts = []
    if neutral:
        parts.append(f"the neutrality of {_join(neutral)} bars it")
    if allied:
        verb = "grants" if len(allied) == 1 else "grant"
        parts.append(f"{_join(allied)}, though in the league, {verb} her no passage")
    return ", and ".join(parts) if parts else "closed soil bars it"


def league_march_reading(world, target: Optional[str] = None) -> Dict[str, Any]:
    """EAD-8: the ONE reading of the standing league's silent courts.

        formed    a league against `target` (the player) stands
        silent    [{nation, display, reason, text, marches}] — every member
                  that has not struck our side inside LEAGUE_MARCH_WINDOW,
                  with why: `open` (a road it may walk, unused), `around`
                  (the straight road crosses closed soil; the lawful one is
                  longer), `landing` (only the sea, onto a defended shore —
                  an expedition of EXPEDITION_MAX_TROOPS at most), `sea_shut`
                  (only the sea, and the crossing is barred to her), `closed`
                  (no lawful road at all)
        marched   the members that struck us inside the window

    Pure: writes nothing. Public facts only — provinces, states, the
    crossing verdicts, and the corps France sees (FULL / PARTIAL)."""
    out: Dict[str, Any] = {"formed": False, "silent": [], "marched": []}
    player = getattr(world, "player_nation", None)
    tgt = target or player
    if not THE_LEAGUE_SAYS_WHO_HAS_NOT_MARCHED or world is None or not tgt:
        return out
    coalition = getattr(world, "active_coalition", None)
    if not coalition or (coalition.get("target_nation") or player) != tgt:
        return out
    out["formed"] = True
    from backend.game_logic.formations import formed_display_name
    from backend.game_logic.intel_surfaces import enemy_sightings
    from backend.models.intel import FULL, PARTIAL
    side = _our_side(world, tgt)
    goals = set(world.get_nation_regions(tgt))
    if not goals:
        return out
    turn = int(getattr(world, "current_turn", 0) or 0)
    since = max(int(coalition.get("formed_turn", turn) or turn),
                turn - LEAGUE_MARCH_WINDOW)
    seen: Dict[str, set] = {}
    if tgt == player:
        for s in enemy_sightings(world, tgt):
            if s.get("visibility") in (FULL, PARTIAL) and s.get("location"):
                seen.setdefault(str(s.get("nation")), set()).add(str(s["location"]))
    fellows = set(coalition.get("members") or [])
    for member in sorted(coalition.get("members") or []):
        if member in side or member not in (getattr(world, "nation_gold", {}) or {}):
            continue
        if _struck_our_side(world, member, side, since):
            out["marched"].append(member)
            continue
        sources = set(world.get_nation_regions(member)) | seen.get(member, set())
        if not sources:
            continue
        name = formed_display_name(world, member)
        free = _road_bfs(world, member, sources, goals, lawful=False, naval=False)
        road = _road_bfs(world, member, sources, goals, lawful=True, naval=True)
        row: Dict[str, Any] = {"nation": member, "display": name,
                               "reason": "", "text": "", "marches": None}
        if road is not None:
            marches = len(road) - 1
            row["marches"] = int(marches)
            blockers = _blocking_courts(world, member, free) if free else []
            if free is not None and len(free) < len(road) and blockers:
                row["reason"] = "around"
                row["text"] = (f"{name}'s straight road to us is closed — "
                               f"{_neutrality(world, blockers, fellows)}; the "
                               f"lawful road is {_plural(marches, 'march')}.")
            else:
                row["reason"] = "open"
                row["text"] = (f"{name} has an open road to us — "
                               f"{_plural(marches, 'march')} — and has not "
                               f"struck us.")
        else:
            by_sea = _road_bfs(world, member, sources, goals, lawful=True, naval=False)
            gate = _barred_crossing(world, member, by_sea) if by_sea else None
            if gate is not None:
                shore, verdict = gate
                if verdict == "landing":
                    from backend.game_logic.naval import EXPEDITION_MAX_TROOPS
                    row["reason"] = "landing"
                    row["text"] = (f"{name} has no road to us but the sea, and "
                                   f"{shore} is a defended shore: she can land "
                                   f"only by expedition, "
                                   f"{int(EXPEDITION_MAX_TROOPS):,} men at a time.")
                else:
                    row["reason"] = "sea_shut"
                    row["text"] = (f"{name} has no road to us but the sea, and "
                                   f"the crossing to {shore} is shut to her.")
            else:
                blockers = _blocking_courts(world, member, free) if free else []
                row["reason"] = "closed"
                row["text"] = (f"{name} has no lawful road to us"
                               + (f" — {_neutrality(world, blockers, fellows)}"
                                  if blockers else "") + ".")
        out["silent"].append(row)
    return out


def league_march_line(world, reading: Optional[Dict[str, Any]] = None,
                      limit: int = 2) -> str:
    """EAD-8: the beat's one line — the silent courts' first reasons, the
    rest pointed to the Dispatch's coalition rows."""
    reading = reading if reading is not None else league_march_reading(world)
    silent = list(reading.get("silent") or [])
    if not silent:
        return ""
    shown = [r["text"] for r in silent[:limit]]
    more = len(silent) - len(shown)
    tail = ""
    if more > 0:
        verb = "stands" if more == 1 else "stand"
        # S14G-X78 (Pre-Deploy S14h part 2, October 26, 2026): "the Dispatch
        # (R)" named a bare key the command line swallows; `counsel.key_hint`
        # is the one source of the key and its while-typing form.
        from backend.ai.counsel import key_hint
        tail = (f" {_plural(more, 'other member')} also {verb} off — the "
                f"Dispatch (press {key_hint('R')}) names why.")
    return "not every court of the league has struck us. " + " ".join(shown) + tail


def _left_name(world, nation: str) -> str:
    """RR3-X4: "The Ottoman Empire" at a sentence's head."""
    from backend.display_names import with_definite_article
    from backend.game_logic.formations import formed_display_name
    return with_definite_article(formed_display_name(world, nation), capitalize=True)
