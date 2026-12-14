"""GE-3 "The Congress of Paris" — the victory arm (ENDGAME_PLAN §2, RULED).

Napoleon's problem was never conquest; it was that Europe would not
RECOGNIZE the conquest. The ending is that problem made playable:

1. **Title** (GE-1, `game_end.titled_provinces`): conquests count only when
   settled — homeland, ceded by a treaty the loser signed, held twelve quiet
   turns, or a client's soil.
2. **The summons** (`summon`): with `hold_titled` (45 — 50 until GE-V, see
   ENDGAME_PLAN 2.8) titled provinces the
   Emperor may summon the Congress — 2 diplomatic points and 1
   administrative action, and it cannot be undone.
3. **The table** (`answer`, `price`): every great power answers — RECOGNIZES
   / REFUSES / SUES / SHUT OUT / GONE — and keeps answering every turn, with
   its reason and its PRICE on a public table. The table is the live
   projection of the same function the tick applies, so what it shows is
   what the eighth turn will read (shown = applied).
4. **The sitting** (`process_end_of_turn`): eight turns. Refusal has teeth
   (the pressure readers below), recognition has a price, the marshals and
   the satellites present their bills, and the HOLD (`hold_conditions`) must
   stand at every end turn from the summons.
5. **The Imperial Peace**: on the eighth turn, hold intact, every great
   power recognizing, shut out or gone → `game_end.record_ending(world,
   "victory", CAUSE_IMPERIAL_PEACE)`. Otherwise the Congress dissolves —
   alarm, a cooldown, a grudge, the marshals' expectation — and can be
   summoned again. E1, the Universal Monarchy: with no great power left
   standing, the Imperial Peace needs no Congress.

ONE serialized field, `world.congress` (None until the first ratification
with a great power or the first summons). Every hook elsewhere is DORMANT
BY CONSTRUCTION when no Congress sits: the ambient board never reaches 50
titled provinces, never summons and never meets E1, so `BASELINE_SERIES`
and M1–M7 cannot move (the attribution is measured, not asserted —
`tools/_ge3_series_arms.py`).

GR5: the Congress is the player's verb (the `game_end` precedent) — the
answers, the hold and the ending are read for the player's bloc only. The
pressure it puts on AI courts rides the SHARED systems (intent, the
coalition, the treasury transfer) unchanged. STAYS PLAYER-ONLY, written:
the refusal term, the lowered gate, the London subsidy and the bills.
"""

from __future__ import annotations

import math
import re as _re
from typing import Any, Dict, Iterable, List, Optional
from backend.errors import report

# ════════════════════════════════════════════════════════════════════════
# Levers — module-level booleans, read at CALL time (the series-arm idiom:
# `tools/_ge3_series_arms.py` flips them in a child process, never by
# editing source).
# ════════════════════════════════════════════════════════════════════════

# ── Score Finish Step 1 "The peace holds" (September 29, 2026): the rules ──
# RS-D1 "Recognition by defeat" (SCORE_FINISH_SPEC §6.1, RULED Sept 28, 2026):
# a SIGNED peace that leaves a great power's capital held by France or her
# vassal chain latches its recognition (`kind: "capital"`); it breaks when the
# capital leaves the bloc. Measured: at −90 the table could not reach 50 in
# one sitting by any lever; the retest's two Austrian peaces ceded nothing by
# clause, so no latch was ever written while Vienna stood in French hands.
# RS-D1's second half: every courtship lever quotes its cost in TURNS beside
# its points ("court them to 40 — about 17 turns at +8 a turn; not within
# this sitting"), so the table never prints a price that cannot be paid in
# time without saying so.
#
# SF-LB-3 (Score Finish Step 7b): a quote that names its court reads the
# stepped road (`diplomacy.courtship_road` — the drift toward zero helps a
# cold court and slows a warm one), the ONE helper the league's keep-out
# prices read. False = the flat rate for every quote, byte for byte.
THE_COURTSHIP_IS_STEPPED = True
#
# ── Score Finish Step 1, the rules (continued) ──
# RS-10: before the summons, the gate line and the summons' own report say
# that summoning lowers the league's gate to `congress_alarm_gate` while two
# great powers refuse, and name the courts it would take to war; while it
# sits, the refuser rows read the BREWING league, not only a standing one.
# RS-16: the alarm line is ONE forecast of the coalition tick — its gains
# (`coalition.forecast_alarm_tick`) against its decay — never the gross decay
# alone ("it falls 3 a turn" on a board that rose 1 a turn for nine turns).

# ════════════════════════════════════════════════════════════════════════
# The numbers (ENDGAME_PLAN §2.7). Every one is read through
# `game_end.cfg(world, key, DEFAULT)` from the scenario's `campaign_end`
# block (a GE-1 save carries the old four-key block and falls back here).
# All in-band tunable; the SHAPE is the ruling.
# ════════════════════════════════════════════════════════════════════════

HOLD_TITLED = 45  # GE-V (Sept 25, 2026): 50 -> 45 by ENDGAME_PLAN 2.8's rule — the played reach measured 41 at best
CONGRESS_TURNS = 8
RECOGNITION_THRESHOLD = 50
REFUSER_WEIGHT_PER_TURN = 15
CONGRESS_ALARM_GATE = 40
HOLD_ALARM_CEILING = 80
# VP-R1 P2 (September 25, 2026, `docs/audits/VP_R1_PROBES_2026_09_25.md`):
# 60 was unreachable from play. The Continent has 26 authored ports and the
# Pressburg shape minus the fixture's gifts closes 11 (42%); every Congress
# signatory in the System would close 15 (58%), and 16 needs a war on the
# Pope or on Denmark. 50% = 13 is reachable from a beaten Austria's forced
# alliance plus one walk-in, or two signatories' ports. The scenario key
# `campaign_end.cs_shutout_pct` carries the same number (in-band tunable).
CS_SHUTOUT_PCT = 50
SUE_SCORE = -40
SWEETENER_PER_1000 = 10
SWEETENER_CAP = 20
DISSOLVE_ALARM = 15
CONGRESS_COOLDOWN = 10

# Constants the plan fixes in prose (not scenario keys).
SUMMON_DP_COST = 2
SWEETENER_DP_COST = 1                 # the instrument verbs' price (INSTRUMENT_DP_COST)
BEATEN_WINDOW = 15                    # "beaten by France within 15 turns"
WEARINESS_MARK = 60                   # "war weariness ≥ 60"
WEARINESS_BONUS = 10
BEATEN_BONUS = 10
DESIGN_TERM = 12                      # ±12 — the NA-2 AGENDA_ACCEPT_ADVANCE magnitude
RECOGNITION_JITTER = 3                # ±3 through the campaign-seed helpers
RECOGNITION_TREATY_BONUS = {
    "ALLIANCE": 20,
    "DEFENSIVE_ALLIANCE": 10,
    "NON_AGGRESSION": 5,
    "OPEN_BORDERS": 5,
}
# The hegemony-fear floor for a court whose active design is NOT a
# contain design (§2.4 "Russia's arbiter_of_europe bites here": the
# arbiter's authored floor, 0.33, bites early; every other court fears only
# a larger bloc). In-band tunable.
FEAR_FLOOR_DEFAULT = 0.45
# "a declaration follows within 3–4 turns unless it recognizes": a refuser
# at peace that has refused this many end turns while a coalition already
# stands against France JOINS it (the War of the Congress — the coalition
# route, §16.2: player-targeted designs fight through the coalition). With
# no coalition standing, the lowered gate brews one (BREWING_COUNTDOWN 3).
WAR_AFTER_REFUSALS = 3
REVANCHE_WEIGHT = 10                  # "Refusers' Revanche designs get +weight"
LONDON_SUBSIDY = 200                  # "+200g/turn" to every other refuser
PEACE_DIVIDEND = 1.5                  # the reward rail's rentes during the sitting
PETITION_STAKES = 2                   # a client petition's loyalty stakes
REBELLION_BRINK = 10                  # vassal.py's VASSAL_REBELLION_IMMINENT line
GRUDGE_TURNS = 10                     # a refuser's grudge after a dissolution
GRUDGE_PER_REFUSER = 1                # +1 threat a turn each, inside AGENDA_GRUDGE_CAP

# Stances.
RECOGNIZES = "RECOGNIZES"
REFUSES = "REFUSES"
SUES = "SUES"
SHUT_OUT = "SHUT OUT"
GONE = "GONE"
STANCES = (RECOGNIZES, REFUSES, SUES, SHUT_OUT, GONE)
SATISFIED = (RECOGNIZES, SHUT_OUT, GONE)
# The end screen's words for a court at the Imperial Peace (ENDGAME_PLAN §4).
END_SCREEN_STANCE = {RECOGNIZES: "SIGNED", SHUT_OUT: "SHUT OUT", GONE: "GONE"}

# Statuses of `world.congress["status"]`.
SITTING = "sitting"
DISSOLVED = "dissolved"
CONCLUDED = "concluded"
ENDED = "ended"          # a Fall ended the campaign while it sat (review #49)

# The courts' seats — the metonym the prose uses ("Vienna answers the
# Congress with cannon"). Display only; a court without one is named.
COURT_SEATS = {
    "Britain": "London",
    "Russia": "St Petersburg",
    "Austria": "Vienna",
    "Prussia": "Berlin",
}

CABINET_HINT = "summon from the Cabinet (F1)"
SUMMON_COMMAND = "summon the congress"
# VP1-X8 (Pre-Deploy S14b part 2): the Cabinet row every line names — the
# summons is a diplomatic act, so no copy quotes `SUMMON_COMMAND` (the
# button's payload) to the player (the user's rule, October 20, 2026).
SUMMON_CONTROL = "F1 → The Congress of Paris"


# ════════════════════════════════════════════════════════════════════════
# The record and the small reads.
# ════════════════════════════════════════════════════════════════════════

def _cfg(world, key: str, default):
    from backend.game_logic import game_end
    return game_end.cfg(world, key, default)


def _int(world, key: str, default: int) -> int:
    try:
        return int(_cfg(world, key, default))
    except (TypeError, ValueError):
        return int(default)


def hold_titled(world) -> int:
    return _int(world, "hold_titled", HOLD_TITLED)


def congress_turns(world) -> int:
    return max(1, _int(world, "congress_turns", CONGRESS_TURNS))


def recognition_threshold(world) -> int:
    return _int(world, "recognition_threshold", RECOGNITION_THRESHOLD)


def sue_score(world) -> int:
    return _int(world, "sue_score", SUE_SCORE)


def dissolve_alarm(world) -> int:
    return max(0, _int(world, "dissolve_alarm", DISSOLVE_ALARM))


def cooldown_turns(world) -> int:
    return max(0, _int(world, "congress_cooldown", CONGRESS_COOLDOWN))


def armed(world) -> bool:
    """The Congress exists only where the scenario armed the endings (R7):
    the tutorial and the bare flag world never see it."""
    if world is None:
        return False
    from backend.game_logic import game_end
    return game_end.endings_armed(world)


def record(world) -> Optional[Dict[str, Any]]:
    value = getattr(world, "congress", None)
    return value if isinstance(value, dict) else None


def _store(world) -> Dict[str, Any]:
    value = record(world)
    if value is None:
        value = {}
        world.congress = value
    return value


def sitting(world) -> bool:
    """The one guard every hook passes through (cheap: an attribute read
    and a key compare before anything else)."""
    value = getattr(world, "congress", None)
    if not isinstance(value, dict) or value.get("status") != SITTING:
        return False
    return armed(world)


def _player(world) -> str:
    return str(getattr(world, "player_nation", "") or "")


def _turn(world) -> int:
    return int(getattr(world, "current_turn", 0) or 0)


def day_of_sitting(world) -> int:
    """0 on the summons turn (the powers gather), 1..N on the sitting's
    turns — the end of turn `summoned + N` is the eighth answer."""
    c = record(world) or {}
    return max(0, _turn(world) - int(c.get("summoned_turn", _turn(world))))


def great_powers(world) -> List[str]:
    from backend.game_logic import game_end
    return list(game_end.great_powers(world))


def _display(nation: str) -> str:
    from backend.display_names import display_nation
    return display_nation(nation)


def seat(world, nation: str) -> str:
    return COURT_SEATS.get(nation) or _display(nation)


def court_gone(world, court: str) -> str:
    """'eliminated' / 'vassal' (of the player's chain) / '' — a great power
    that is gone is counted as recognizing by construction (§2.3)."""
    try:
        if not world.get_nation_regions(court):
            return "eliminated"
    except Exception as exc:
        report(exc, "congress.court_gone: world.get_nation_regions")
        return ""
    player = _player(world)
    if court != player and world._top_overlord(court) == player:
        return "vassal"
    return ""


def no_great_power_stands(world) -> bool:
    powers = great_powers(world)
    return bool(powers) and all(court_gone(world, p) for p in powers)


def titled(world) -> Dict[str, Any]:
    from backend.game_logic import game_end
    view = game_end.titled_provinces(world, _player(world))
    return {"titled": list(view.get("titled") or []),
            "held": list(view.get("held") or []),
            "count": len(view.get("titled") or []),
            "needed": hold_titled(world)}


def titled_tally(have: int, need: int) -> str:
    """UXR3-F11 (Pre-Deploy S14b's head, October 21, 2026): the held count
    against the bar, in words that cannot read as "more than all" — "43 of 45
    titled" short of it or on it, "50 titled, 45 needed" past it. The played
    Congress board holds 50 titled provinces and GE-V lowered the bar to 45, so
    "N of M" printed a numerator above its denominator on every Congress line,
    the end screen and the dispatch."""
    have, need = int(have), int(need)
    if have <= need:
        return f"{have} of {need} titled"
    return f"{have} titled, {need} needed"


def titled_held_clause(have: int, need: int) -> str:
    """The gate term's parenthesis: "(43 of 45)" short of the bar, "(50
    held)" past it — the bar itself leads the term ("45 titled provinces")."""
    have, need = int(have), int(need)
    return f"({have} of {need})" if have <= need else f"({have} held)"


def titled_summary_line(have: int, need: int) -> str:
    """The end screen's line (UXR3-F11): "50 titled provinces in the Empire and
    its satellites — 45 were needed." past the bar; the old "N of M" short of
    it or on it (a card stamped on the bar)."""
    have, need = int(have), int(need)
    if have <= need:
        return f"{have} of {need} titled provinces in the Empire and its satellites."
    return (f"{have} titled provinces in the Empire and its satellites — "
            f"{need} were needed.")


def _capital_held(world) -> bool:
    player = _player(world)
    capital = world.get_nation_capital(player) or ""
    region = getattr(world, "regions", {}).get(capital) if capital else None
    return bool(region is not None and region.controller == player)


def _emperor_free(world) -> bool:
    from backend.game_logic import fall
    sov = fall.sovereign_of(world, _player(world))
    return sov is None or not getattr(sov, "captured_by", "")


def _satellites_on_the_brink(world) -> List[str]:
    player = _player(world)
    out = []
    for name, row in sorted((getattr(world, "vassals", {}) or {}).items()):
        if not isinstance(row, dict) or row.get("lord") != player:
            continue
        if int(row.get("loyalty", 0) or 0) <= REBELLION_BRINK:
            out.append(name)
    return out


def _alarm(world) -> int:
    from backend.game_logic.coalition import displayed_threat
    return int(displayed_threat(world))


def alarm_road(world) -> str:
    """SR-1c: what moves Europe's alarm, and by how much. RS-16: ONE forecast
    of the coalition tick (`coalition.forecast_alarm_tick`) — the gains the
    tick's producers would add (our share of Europe, our bloc's weight, the
    standing grudges …) against the decay it subtracts (one, plus one for
    each court at peace with us, at most three, plus one under the
    Continental System), stated as the net the next tick applies; and the
    league-spent rule (a treaty that dissolves a league halves it). Before
    RS-16 the line read only the gross decay, and promised a fall of 3 on a
    board that rose 1 a turn for nine turns."""
    from backend.game_logic import coalition as _co
    decay = int(_co._calculate_threat_decay(world))
    cs = ""
    if len(getattr(world, "continental_system_members", []) or []) >= 2:
        cs = ", plus one for the Continental System"
    decay_clause = (f"{decay} of decay (one, plus one for each court at peace "
                    f"with us, at most three{cs})")
    fc = _co.forecast_alarm_tick(world)
    # DDB-52 (Pre-Deploy S13b part 4): the decay the Armed Peace holds back
    # is named, with why — the line read "holding … 3 of decay" and the
    # sum it printed fell (diplomacy-first #34). The forecast's own figures.
    held = int(fc.get("decay_held", 0) or 0)
    if held > 0:
        armed = fc.get("armed_peace") or {}
        lapsed = int(armed.get("rise", 0) or 0) > 0
        floor = int(armed.get("gate" if lapsed else "watch",
                              _co.THREAT_BREWING_MIN if lapsed else _co.ARMED_PEACE_WATCH))
        pct = int(round(float(armed.get("share", 0.0) or 0.0) * 100))
        applied = int(fc.get("decay_applied", 0) or 0)
        decay_clause += (
            f" — {'all of it' if applied <= 0 else f'{held} of it'} held: the Armed Peace "
            f"holds the alarm at {floor} while our bloc leads {pct}% of Europe's power"
            + (" and the courts re-arm" if lapsed else ""))
    net = int(fc.get("net", 0))
    gains = [f"{label} +{int(amount)}" for label, amount in fc.get("gains") or []
             if int(amount) > 0]
    if net > 0:
        head = f"rising {net} a turn"
    elif net < 0:
        head = f"falling {-net} a turn"
    else:
        head = "holding"
    if gains:
        body = f"{head}: {', '.join(gains)} against {decay_clause}"
    else:
        body = f"{head}: nothing adds to it; {decay_clause}"
    if fc.get("capped"):
        body += " — the alarm cannot rise past 100"
    parts = [body]
    parts.append("a treaty that dissolves a league halves it")
    return "; ".join(parts)


def league_warning(world, table: Optional[Dict[str, Dict[str, Any]]] = None) -> str:
    """RS-10: what the summons does to the league's gate — "the summons
    lowers the league's gate to 40 while two great powers refuse (Europe's
    alarm stands at 56): Russia and Austria would gather against us" — and,
    while a league already brews, when it declares. '' when the lowered
    gate is not authored, the count is not met, or fewer than two great
    powers would refuse. `table` = the answers already taken (the summons);
    else the projection `answer` reads before a summons."""
    if not armed(world):
        return ""
    player = _player(world)
    rows = table if table is not None else {c: answer(world, c) for c in great_powers(world)}
    refusers = sorted(c for c, row in rows.items() if row.get("stance") == REFUSES)
    if len(refusers) < 2:
        return ""
    gate = _int(world, "congress_alarm_gate", CONGRESS_ALARM_GATE)
    alarm = _alarm(world)
    from backend.campaign_log import and_join
    vassals = getattr(world, "vassals", {}) or {}
    marchers = [c for c in refusers
                if str(world.get_diplomatic_state(c, player) or "PEACE")
                in ("PEACE", "NON_AGGRESSION", "OPEN_BORDERS")
                and c not in vassals]
    who = (f"{and_join([_display(c) for c in marchers])} would gather against us"
           if marchers else "the refusers at war with us already march")
    text = (f"the summons lowers the league's gate to {gate} while two great "
            f"powers refuse (Europe's alarm stands at {alarm}): {who}")
    brewing = getattr(world, "coalition_brewing", None) or {}
    if brewing and (brewing.get("target_nation") or player) == player:
        from backend.display_names import plural
        text += (f" — a league already brews; it declares in "
                 f"{plural(int(brewing.get('turns_remaining', 0) or 0), 'turn')}")
    elif alarm >= gate:
        text += " — it would brew at once"
    else:
        text += f" — once the alarm reaches {gate}"
    return text


def cooldown_left(world) -> int:
    c = record(world) or {}
    if c.get("status") != DISSOLVED or c.get("dissolved_turn") is None:
        return 0
    return max(0, int(c["dissolved_turn"]) + cooldown_turns(world) - _turn(world))


def imperial_peace_signed(world) -> bool:
    from backend.game_logic import game_end
    return game_end.has_ending(world, game_end.CAUSE_IMPERIAL_PEACE)


def imperial_peace_route(world) -> str:
    """'congress' / 'universal_monarchy' — how the stamped Imperial Peace was
    won ('' before it). Review #46: every surface that says "Europe signed at
    Paris" branches on it."""
    from backend.game_logic import game_end
    for rec in game_end.endings(world):
        if rec.get("cause") == game_end.CAUSE_IMPERIAL_PEACE:
            return str((rec.get("detail") or {}).get("route") or "congress")
    return ""


# ════════════════════════════════════════════════════════════════════════
# The summons — the gate terms and the act (§2.3).
# ════════════════════════════════════════════════════════════════════════

def gate_terms(world) -> List[Dict[str, Any]]:
    """The summons' honest-availability terms, in the order the executor
    refuses them (the administrative action first — `executor.py`'s
    generic pre-check runs before the sub-executor — the diplomatic points
    last). Conditional terms (a Congress already sitting, the Imperial
    Peace already signed, no great power left) appear only when they bite.
    `summon_refusal` reads the SAME list (drift-pinned)."""
    if not armed(world):
        return []
    from backend.display_names import plural
    terms: List[Dict[str, Any]] = []
    from backend.game_logic import game_end as _ge
    if _ge.terminal_ending(world) is not None:
        terms.append({"key": "fallen", "met": False,
                      "text": "the campaign has ended",
                      "breach": "the campaign has ended",
                      "refusal": "The campaign has ended — no Congress will sit."})
    admin = int(getattr(world, "admin_actions_remaining", 0) or 0)
    terms.append({"key": "admin", "met": admin >= 1,
                  "text": f"1 administrative action (you have {admin})",
                  "refusal": "No administrative action remains this turn — "
                             "the summons is an act of state."})
    if imperial_peace_signed(world):
        terms.append({"key": "signed", "met": False,
                      "text": "the Imperial Peace is already signed",
                      "refusal": "The Imperial Peace is signed — there is "
                                 "no Congress left to summon."})
    c = record(world) or {}
    if c.get("status") == SITTING:
        day = day_of_sitting(world)
        terms.append({"key": "sitting", "met": False,
                      "text": "the Congress already sits",
                      "refusal": ("The Congress already sits — "
                                  + (f"turn {day} of {congress_turns(world)}."
                                     if day >= 1 else
                                     "the powers are gathering at Paris."))})
    if no_great_power_stands(world):
        terms.append({"key": "monarchy", "met": False,
                      "text": "no great power remains to answer",
                      "breach": ("no great power remains — the Universal "
                                 "Monarchy needs no Congress"),
                      "refusal": "No great power remains to answer — the "
                                 "Universal Monarchy needs no Congress; it is "
                                 "proclaimed at this end turn."})
    view = titled(world)
    need, have = view["needed"], view["count"]
    terms.append({"key": "titled", "met": have >= need,
                  "text": f"{need} titled provinces {titled_held_clause(have, need)}",
                  "refusal": (f"The Congress cannot be summoned on {have} "
                              f"titled provinces — {need} are needed "
                              f"({need - have} more to win and settle).")})
    player = _player(world)
    capital = world.get_nation_capital(player) or "the capital"
    terms.append({"key": "capital", "met": _capital_held(world),
                  "text": f"{capital} held",
                  "breach": f"{capital} is not ours",
                  "refusal": f"{capital} is not ours — no Congress sits in "
                             f"an occupied capital."})
    terms.append({"key": "emperor", "met": _emperor_free(world),
                  "text": "the Emperor free",
                  "breach": "the Emperor is a prisoner",
                  "refusal": "The Emperor is a prisoner — a captive cannot "
                             "summon Europe."})
    brink = _satellites_on_the_brink(world)
    terms.append({"key": "satellites", "met": not brink,
                  "text": "no satellite on the brink of rebellion",
                  "breach": ("a satellite on the brink of rebellion ("
                             + ", ".join(_display(v) for v in brink) + ")"),
                  "refusal": ("A satellite stands on the brink of rebellion ("
                              + ", ".join(_display(v) for v in brink)
                              + ") — settle it first.") if brink else ""})
    alarm = _alarm(world)
    ceiling = _int(world, "hold_alarm_ceiling", HOLD_ALARM_CEILING)
    # SR-1c: the term names what lowers the alarm and by how much.
    _road = alarm_road(world)
    terms.append({"key": "alarm", "met": alarm < ceiling,
                  "text": f"Europe's alarm below {ceiling} (now {alarm} — {_road})",
                  "road": _road,
                  "breach": (f"Europe's alarm too high ({alarm} — the Congress "
                             f"needs it below {ceiling})"),
                  "refusal": (f"Europe's alarm stands at {alarm} — the Congress "
                              f"would dissolve at its first end turn (the hold "
                              f"needs it below {ceiling}).")})
    left = cooldown_left(world)
    terms.append({"key": "cooldown", "met": left <= 0,
                  "text": (f"no Congress dissolved within "
                           f"{cooldown_turns(world)} turns"
                           + (f" ({plural(left, 'turn')} to wait)" if left > 0 else "")),
                  "refusal": (f"The last Congress dissolved on turn "
                              f"{c.get('dissolved_turn')} — the powers will not "
                              f"answer another summons for "
                              f"{plural(left, 'turn')}.") if left > 0 else ""})
    dp = int(getattr(world, "diplomatic_points", 0) or 0)
    terms.append({"key": "dp", "met": dp >= SUMMON_DP_COST,
                  "text": f"{SUMMON_DP_COST} diplomatic points (you have {dp})",
                  "refusal": (f"The summons costs {SUMMON_DP_COST} diplomatic "
                              f"points; {dp} remain.")})
    return terms


def summon_refusal(world, *, skip_admin: bool = True) -> Optional[str]:
    """The first unmet gate term's refusal, or None. `skip_admin`: the
    sub-executor is reached only after `executor.py` has already charged
    the administrative pre-check, so it does not ask again."""
    if not armed(world):
        return ("There is no Congress of Paris in this campaign — its rules "
                "are not authored here.")
    for term in gate_terms(world):
        if skip_admin and term["key"] == "admin":
            continue
        if not term["met"]:
            return term.get("refusal") or f"The summons needs {term['text']}."
    return None


def summon(world) -> Dict[str, Any]:
    """The act (the executor charges the DP and the administrative action
    after this returns success). Opens the sitting, takes the first
    answers, presents the bills, and logs beat 1."""
    refusal = summon_refusal(world)
    if refusal:
        return {"success": False, "message": refusal}
    c = _store(world)
    number = int(c.get("number", 0) or 0) + 1
    turn = _turn(world)
    c.update({
        "number": number,
        "status": SITTING,
        "summoned_turn": turn,
        # PC-F80: the league standing at the summons, so the hold can tell a
        # NEW league formed during the sitting from the one already at war.
        "league_at_summons": str((getattr(world, "active_coalition", None) or {}).get("id") or ""),
        "ends_turn": turn + congress_turns(world),
        "answers": {},
        "strip": [],
        "withdrawn": {},
        "sweeteners": {},
        "declared": [],
        "lost": [],
        "rebellions": [],
        "shut_out_broken": False,
        "subsidized": [],
        "warned": [],
        "warned_turn": {},
        "joined": {},
        "defections": {},
        "petition_owed": False,
        "sued": {},
        "signed_at_table": {},
        "dissolved_turn": None,
        "dissolve_reason": "",
        "refusers": [],
    })
    table = _take_answers(world, first=True)
    _invalidate_intent(world)
    world.log_event({
        "type": "congress",
        "phase": "summoned",
        "nation": _player(world),
        "number": number,
        "ends_turn": int(c["ends_turn"]),
        "stances": {k: v["stance"] for k, v in table.items()},
        "message": "The Emperor summons the powers to Paris.",
    })
    bills = present_the_bills(world)
    lines = []
    for court in great_powers(world):
        row = table.get(court) or {}
        stance = row.get("stance", "")
        reason = row.get("reason", "")
        lines.append(f"{_display(court)} {stance}" + (f" — {reason}" if reason
                                                      and stance in (REFUSES, SUES)
                                                      else ""))
    message = (
        f"The Emperor summons the powers of Europe to Paris. The Congress "
        f"sits for {congress_turns(world)} turns, to the end of turn "
        f"{c['ends_turn']}. " + "; ".join(lines) + ". "
        f"Hold {hold_titled(world)} titled provinces, "
        f"{world.get_nation_capital(_player(world)) or 'the capital'} and the "
        f"Emperor's freedom — and declare no war.")
    # RS-10: the summons names the league it makes possible.
    warning = league_warning(world, table)
    if warning:
        message += f" {warning[:1].upper()}{warning[1:]}."
    elif league_waits_on_paris(world):
        # SF-RR7: the hold the sitting buys, named at the summons.
        message += (" Europe waits on Paris: while the Congress sits and fewer than "
                    "two great powers refuse it, no new league declares against us.")
    if bills:
        message += " " + " ".join(bills)
    return {"success": True, "message": message, "congress": number,
            "stances": {k: v["stance"] for k, v in table.items()}}


def present_the_bills(world) -> List[str]:
    """§2.3/§2.5 — the marshals and the satellites present their bills at
    the summons. Returns the sentences for the summons' own report."""
    out: List[str] = []
    said = _collective_petition(world)
    if said:
        out.append(said)
    from backend.game_logic import vassal as _vassal
    presented = _vassal.present_pending_asks(world, _player(world))
    if presented:
        from backend.display_names import plural
        out.append(f"{plural(len(presented), 'satellite')} "
                   f"present{'s' if len(presented) == 1 else ''} "
                   f"{'its' if len(presented) == 1 else 'their'} asks: "
                   + ", ".join(_display(v) for v in presented) + ".")
    _restate_the_bills(world)
    return out


def _restate_the_bills(world) -> None:
    """Every standing quote the Congress re-prices — the summons (×1.5 rentes,
    ×2 stakes) and its end, a dissolution or the Imperial Peace (review
    #20/#35/#37/#62: the end turn that dissolved it had left the rail quoting
    ×1.5 for a Congress that no longer sat). The reward rail's rows and the
    satellites' desk petitions are re-stated in place (UX23-A's restate
    idiom, never opened); the collective petition and the redemption
    audience are priced at DELIVERY (`jealousy.refresh_petition_affordability`,
    `disobedience.standing_redemption`)."""
    player = _player(world)
    try:
        from backend.game_logic import dotation
        for marshal in (getattr(world, "marshals", {}) or {}).values():
            if getattr(marshal, "nation", None) == player:
                dotation.restate_reward_notice(world, marshal)
    except Exception as exc:
        report(exc, "congress._restate_the_bills: import backend.game_logic")
    try:
        from backend.game_logic import vassal as _vassal
        _vassal.restate_petition_notices(world, player)
    except Exception as exc:
        report(exc, "congress._restate_the_bills: import backend.game_logic #2")


def _eroding_marshals(world) -> List[Any]:
    from backend.game_logic import dotation
    if not dotation.is_dotation_world(world):
        return []
    return [m for m in (getattr(world, "marshals", {}) or {}).values()
            if m.nation == _player(world) and m.strength > 0
            and not getattr(m, "captured_by", "")
            and dotation.is_eroding(m, world)]


def _collective_petition(world) -> str:
    """The peace dividend: estates before the peace. The collective
    petition fires AT the summons if any marshal is eroding — bypassing the
    F4 fuse and the Fontainebleau count, never the one petition slot (a
    blocked slot owes the bill to the next end turn)."""
    eroding = _eroding_marshals(world)
    c = _store(world)
    if not eroding:
        c["petition_owed"] = False
        return ""
    from backend.game_logic import jealousy
    status = jealousy.queue_fontainebleau_petition(world, eroding,
                                                   reason="congress")
    if status == jealousy.PETITION_QUEUED:
        world.fontainebleau_last_turn = _turn(world)
        world.fontainebleau_armed = False
        c["petition_owed"] = False
        from backend.display_names import plural
        verb = "asks" if len(eroding) == 1 else "ask"
        return (f"The marshals present their bill: "
                f"{plural(len(eroding), 'unrewarded marshal')} {verb} for "
                f"estates before the peace.")
    c["petition_owed"] = True
    return ""


# ════════════════════════════════════════════════════════════════════════
# The table — how a court answers (§2.4).
# ════════════════════════════════════════════════════════════════════════

def _war_score(world, court: str, overrides: Optional[Dict] = None) -> int:
    if overrides and "war_score" in overrides:
        return int(overrides["war_score"])
    from backend.game_logic.diplomacy import get_war_score_for
    try:
        return int(get_war_score_for(world, court, _player(world)))
    except Exception as exc:
        report(exc, "congress._war_score: int / get_war_score_for")
        return 0


def _signed(value: int) -> str:
    return f"+{int(value)}" if int(value) > 0 else str(int(value))


def _our_score_text(world, court: str, court_score: int,
                    overrides: Optional[Dict] = None) -> str:
    """The war score as every other war surface prints it — FROM THE
    EMPEROR'S SIDE (review #8/#48/#51: the table printed the court's own
    reckoning, −30, beside the war banner's +30 for the same war). The
    predicate reads the score reckoned at the last end turn; when today's
    field already reads otherwise (a capture mid-turn), the clause says both,
    so the line never lies about which number decides."""
    ours = -int(court_score)
    text = f"our war score {_signed(ours)}"
    if overrides and "war_score" in overrides:
        return text
    try:
        from backend.game_logic.diplomacy import calculate_war_score
        live = int(calculate_war_score(_player(world), court, world))
    except Exception as exc:
        report(exc, "congress._our_score_text: import backend.game_logic.diplomacy")
        return text
    if live != ours:
        text += f"; {_signed(live)} by today's field, counted at the end turn"
    return text


def _historic(world, court: str) -> str:
    """RS-D1 reads the capital whose LOSS is the court's grievance — the
    AUTHORED one (`game_end.historic_capital`). T5-SEAT (session B): a court
    whose capital the Emperor holds by treaty removes its seat, so the seat
    is no longer the capital he holds; every recognition-by-defeat read
    here asks "did they lose the capital", never "where do they sit". The
    live seat for every court that has not removed — byte-identical."""
    from backend.game_logic.game_end import historic_capital
    return str(historic_capital(world, court) or "")


def _capital_taken(world, court: str, overrides: Optional[Dict] = None) -> bool:
    if overrides and "capital_taken" in overrides:
        return bool(overrides["capital_taken"])
    capital = _historic(world, court)
    region = getattr(world, "regions", {}).get(capital) if capital else None
    holder = getattr(region, "controller", None) if region is not None else None
    return bool(holder) and world._top_overlord(holder) == _player(world)


def _state(world, court: str, overrides: Optional[Dict] = None) -> str:
    if overrides and overrides.get("state"):
        return str(overrides["state"])
    return str(world.get_diplomatic_state(court, _player(world)) or "PEACE")


def sue_line(world, court: str) -> Dict[str, Any]:
    """PC-X69 (S14 part 4): the pair war score at which `court` sues the
    Congress — `sue_score` (−40), read deeper while the league's bond binds
    her against the summoner, by the bond's own break-ranks depth
    (`bond.break_ranks_depth`, the ONE read P1's lines take — GR5): under a
    400-gold bond she sues at −58. Her suit is then her PRICED separate
    peace — told on the table, the price and her letter, and reneged against
    her payer as any separate peace inside the term is. A capital held still
    forces it (a purse buys no capital back). `{"score", "base", "depth",
    "payer"}`. The series attribution holds it down (`--seam
    backend.game_logic.congress:sue_line={"score": -40, "base": -40,
    "depth": 0, "payer": ""}`; `tools/_ge3_series_arms.py` arm Y reads
    `sue_score` itself)."""
    base = int(sue_score(world))
    from backend.game_logic import bond as _bond
    depth = _bond.break_ranks_depth(world, court, _player(world))
    deeper = max(0, int(depth.get("score", 0) or 0))
    return {"score": base - deeper, "base": base, "depth": deeper,
            "payer": str(depth.get("payer") or "") if deeper else ""}


def _bond_held_clause(world, line: Dict[str, Any]) -> str:
    """"Britain's bond holds her 18 deeper" — "" with no bond."""
    if not int(line.get("depth", 0) or 0) or not line.get("payer"):
        return ""
    return f"{_display(str(line['payer']))}'s bond holds her {int(line['depth'])} deeper"


def court_must_sue(world, court: str, overrides: Optional[Dict] = None) -> bool:
    """A great power at WAR with France sues once its war score reaches
    `sue_score` (−40 — deeper under the league's bond, `sue_line`) or France
    holds its capital (§2.4) — the ONE predicate the P1 Congress rung and the
    SUES stance both read. The pair score it tests is the one the table
    prints (shown = applied)."""
    if not sitting(world) or court not in great_powers(world):
        return False
    if court_gone(world, court):
        return False
    if _state(world, court, overrides) != "WAR":
        return False
    return (_war_score(world, court, overrides) <= int(sue_line(world, court)["score"])
            or _capital_taken(world, court, overrides))


SUE_CADENCE = 3                       # a suing court sends its envoy every 3 turns


def sue_due(world, court: str) -> bool:
    c = record(world) or {}
    last = (c.get("sued") or {}).get(court)
    return last is None or _turn(world) - int(last) >= SUE_CADENCE


def note_sued(world, court: str) -> None:
    _store(world).setdefault("sued", {})[court] = _turn(world)


def _signed_record(world, court: str) -> Optional[Dict[str, Any]]:
    """The treaty latch (§2.4 "ratifying it flips the court to
    recognizes"): a court that signed a war-ending treaty with the Emperor
    has recognized the order it signed, until that is broken — a new war
    between them, or a French capture from its bloc or of its covets."""
    c = record(world) or {}
    rec = (c.get("signed") or {}).get(court)
    if not isinstance(rec, dict) or rec.get("broken"):
        return None
    # PC-F80 (S13e part 3): a court AT WAR with the summoner has broken its
    # latch NOW — derived live, as the capital rule below is. The tick's
    # `broken` stamp came a turn late: the coalition turn runs inside the
    # advance before the Congress tick, so a signed court that joined a new
    # league that very turn still read RECOGNIZES and the Imperial Peace was
    # proclaimed the end turn the league declared (ulm m7a4).
    if _state(world, court) == "WAR":
        return None
    # RS-D1: a recognition bought by the capital lasts while the capital
    # stays in our hands — handed back, retaken, taken by a third party, or
    # lost to its holder's rebellion, the latch is broken (derived here; the
    # tick stamps the break with its reason).
    if (rec.get("kind") == "capital" and not capital_in_our_hands(world, court)):
        return None
    return rec


def _shut_out_reading(world, court: str, overrides: Optional[Dict] = None) -> Dict[str, Any]:
    """Britain answers like the others and ADDITIONALLY reads SHUT OUT —
    not blocking — when the Continental System closes ≥ cs_shutout_pct of
    the Continent's ports and no corps of hers stands off her own soil, for
    every end turn of the sitting (§2.4, D5). GR5: the court is the
    authored trade-dominance holder, never the literal."""
    from backend.game_logic import naval
    out = {"applies": False, "holds": False, "closed": 0, "total": 0,
           "needed": 0, "corps_abroad": [], "broken": False}
    if naval.trade_dominance_nation(world) != court:
        return out
    out["applies"] = True
    total = int(naval.continental_ports_total(world))
    closure = (float(overrides["closure"]) if overrides and "closure" in overrides
               else float(naval.closure_against(world, court)))
    pct = _int(world, "cs_shutout_pct", CS_SHUTOUT_PCT) / 100.0
    out["total"] = total
    out["closed"] = int(round(closure * total))
    out["needed"] = int(math.ceil(pct * total - 1e-9))
    abroad = ([] if overrides and overrides.get("no_corps_abroad")
              else corps_on_the_continent(world, court))
    out["corps_abroad"] = abroad
    c = record(world) or {}
    out["broken"] = bool(sitting(world) and c.get("shut_out_broken"))
    out["holds"] = (total > 0 and closure + 1e-9 >= pct and not abroad
                    and not out["broken"])
    return out


def mainland(world) -> frozenset:
    """"The Continent" (§2.4, D5): every province the summoner's capital
    reaches by LAND — the walkable adjacency with the drawn sea links
    removed (`naval.is_sea_link`). On the 1805 map: 92 of 126 provinces;
    off it, the British Isles, Scandinavia (after DEF-14's renames
    "Schleswig"/"Jutland" are Norway, "Stralsund" and "Scania" Sweden),
    Zealand (Copenhagen), the islands and Asia Minor.

    Why not "off her own homeland" (the first cut): London broke the
    shut-out on every staged seed by putting 5,000 men ashore at Copenhagen
    on the sitting's last turn — an island France cannot reach while the
    Royal Navy holds the Sound (measured: "The crossing from Holstein to
    Copenhagen is barred"), so the table's own price, "drive her corps from
    the Continent", named a lever that did not exist. A corps France can
    march to is on the Continent; one across the water is not — as
    historically Britain held Sicily and fought beside Sweden throughout the
    Continental System. The adjacency is static, so the component is cached
    on the world per capital (GR8: one walk of 126 provinces, ever)."""
    capital = world.get_nation_capital(_player(world)) or "Paris"
    cache = getattr(world, "_congress_mainland_cache", None)
    if isinstance(cache, tuple) and cache and cache[0] == capital:
        return cache[1]
    from backend.game_logic import naval
    regions = getattr(world, "regions", {}) or {}
    seen = {capital} if capital in regions else set()
    stack = list(seen)
    while stack:
        here = stack.pop()
        for adj in getattr(regions.get(here), "adjacent_regions", []) or []:
            if adj in seen or adj not in regions:
                continue
            if naval.is_sea_link(world, here, adj):
                continue
            seen.add(adj)
            stack.append(adj)
    result = frozenset(seen)
    try:
        world._congress_mainland_cache = (capital, result)
    except Exception as exc:
        report(exc, "congress.mainland: world._congress_mainland_cache")
    return result


def corps_on_the_continent(world, court: str) -> List[str]:
    """The court's standing corps on the Continent — the summoner's
    mainland (`mainland`), a corps France can march to and drive off."""
    land = mainland(world)
    out = []
    for m in (getattr(world, "marshals", {}) or {}).values():
        if m.nation != court or int(getattr(m, "strength", 0) or 0) <= 0:
            continue
        if getattr(m, "captured_by", "") or getattr(m, "administrative", False):
            continue
        if m.location and m.location in land:
            out.append(m.name)
    return sorted(out)


# SR5B-D1 (RULED September 28, 2026, under the user's delegation: "keep the
# rule and name the army holding the Continent open"). The SHUT OUT reading
# is unchanged — the ports AND no corps of hers on the Continent (the
# Peninsular War was Britain's answer to the System, and a beachhead is that
# answer). What changes is the words: every surface that speaks of the
# reading names the corps that keep her on the Continent, and where — the
# Congress price, the lapse beat and THE ADMIRALTY's System line, all from
# `continent_holders`. The 240 played turns of SR-5b never once saw the
# reading hold, and no surface said which corps was the reason.
# Fog-honest (R5): the reading's TRUTH is omniscient (it decides a stance),
# its WORDS are not — a corps on a province the player sees at PARTIAL or
# better is named with its province; one out of sight is counted and never
# placed. The AI has no fog.


def _holder_in_view(world, location: str, viewer: Optional[str]) -> bool:
    """The captive rule (`prisoners.cell_in_view`), for a corps: the AI has
    no fog; the player knows a province only at PARTIAL or better."""
    player = _player(world)
    if viewer is None:
        viewer = player
    if viewer != player:
        return True
    try:
        from backend.models.intel import PARTIAL
        return bool(world.get_region_intel(location).visibility_at_least(PARTIAL))
    except Exception as exc:
        report(exc, "congress._holder_in_view: import backend.models.intel")
        return False


def continent_holders(world, court: str, viewer: Optional[str] = None) -> Dict[str, Any]:
    """The court's corps on the Continent as `viewer` may know them (default:
    the player): `named` = [{marshal, display, location}] for the corps in
    view, `unseen` = how many more stand where our scouts have not looked,
    `count` = both (the reading's own truth, `corps_on_the_continent`)."""
    from backend.display_names import humanize_entity_name
    named: List[Dict[str, str]] = []
    unseen = 0
    abroad = corps_on_the_continent(world, court)
    for name in abroad:
        m = (getattr(world, "marshals", {}) or {}).get(name)
        loc = str(getattr(m, "location", "") or "") if m is not None else ""
        if loc and _holder_in_view(world, loc, viewer):
            named.append({"marshal": name, "display": humanize_entity_name(name),
                          "location": loc})
        else:
            unseen += 1
    return {"court": court, "named": named, "unseen": unseen, "count": len(abroad)}


def _unseen_holders_phrase(court: str, n: int) -> str:
    from backend.display_names import nation_adjective
    lead = "a" if n == 1 else str(n)
    return f"{lead} {nation_adjective(court)} corps our scouts have not found"


def _holders_subject(holders: Dict[str, Any]) -> str:
    """"Wellesley at Lisbon" · "Wellesley at Lisbon and Moore at Galicia" ·
    "a British corps our scouts have not found"."""
    from backend.campaign_log import and_join
    parts = [f"{h['display']} at {h['location']}" for h in holders.get("named") or []]
    if holders.get("unseen"):
        parts.append(_unseen_holders_phrase(holders["court"], int(holders["unseen"])))
    return and_join(parts)


def continent_kept_open_clause(world, court: str, to_whom: str = "her",
                               viewer: Optional[str] = None) -> str:
    """"Wellesley at Lisbon keeps the Continent open to her" — or "" when no
    corps of hers stands on the Continent. The one clause the lapse beat and
    THE ADMIRALTY speak."""
    holders = continent_holders(world, court, viewer)
    if not holders["count"]:
        return ""
    verb = "keeps" if holders["count"] == 1 else "keep"
    return f"{_holders_subject(holders)} {verb} the Continent open to {to_whom}"


def _drive_phrase(holders: Dict[str, Any]) -> str:
    """The Congress price's verb: "drive Wellesley from Lisbon" · "drive
    Wellesley and Moore from Lisbon" · "drive a British corps our scouts have
    not found from the Continent" (grouped by province, in roster order)."""
    from backend.campaign_log import and_join
    by_loc: Dict[str, List[str]] = {}
    for h in holders.get("named") or []:
        by_loc.setdefault(h["location"], []).append(h["display"])
    parts = [f"{and_join(names)} from {loc}" for loc, names in by_loc.items()]
    if holders.get("unseen"):
        parts.append(f"{_unseen_holders_phrase(holders['court'], int(holders['unseen']))} "
                     f"from the Continent")
    return "drive " + and_join(parts)


def admiralty_shut_out_line(world) -> str:
    """THE ADMIRALTY's line under the Continental System: what shutting the
    trade-dominance court out of the Congress of Paris takes, and — the
    ruling — which of her corps keeps the Continent open today. "" where
    the Congress is not armed, or the court is the player's or gone."""
    if not armed(world):
        return ""
    from backend.display_names import nation_adjective
    from backend.game_logic import naval
    court = naval.trade_dominance_nation(world)
    if not court or court == _player(world) or court_gone(world, court):
        return ""
    reading = _shut_out_reading(world, court)
    total = int(reading.get("total", 0) or 0)
    if not reading.get("applies") or total <= 0:
        return ""
    name = _display(court)
    adj = nation_adjective(court)
    closed = int(reading.get("closed", 0) or 0)
    need = int(reading.get("needed", 0) or 0)
    if reading.get("holds"):
        return (f"{name} is shut out of the Congress of Paris — {closed} of {total} "
                f"ports closed to her and no {adj} corps on the Continent.")
    if reading.get("broken"):
        return (f"{name} can no longer be shut out at this sitting — on an end "
                f"turn the ports fell short of {need} of {total}.")
    clause = continent_kept_open_clause(world, court)
    if closed >= need and clause:
        count = int(continent_holders(world, court)["count"])
        return (f"{closed} of {total} ports are closed to {name}, but {clause}: "
                f"drive {'it' if count == 1 else 'them'} off and she is shut out "
                f"of the Congress of Paris.")
    head = (f"{name} would be shut out of the Congress of Paris at {need} of {total} "
            f"ports ({closed} now) with no {adj} corps on the Continent")
    if clause:
        return f"{head} — today {clause}."
    from backend.display_names import plural
    return f"{head} — {plural(max(0, need - closed), 'more port')} to close."


def _bloc(world) -> set:
    return set(world.get_bloc_members(_player(world)))


def _design_reading(world, court: str, skip=()) -> Dict[str, Any]:
    from backend.game_logic.agendas import recognition_design_reading
    return recognition_design_reading(world, court, _player(world),
                                      skip_design_ids=tuple(skip or ()))


def _bloc_share(world) -> float:
    from backend.game_logic.coalition import bloc_power, power_score
    active = list(world.get_active_nations())
    europe = sum(power_score(n, world) for n in active)
    if europe <= 0:
        return 0.0
    return bloc_power(_player(world), world) / float(europe)


def recognition_score(world, court: str,
                      overrides: Optional[Dict] = None) -> Dict[str, Any]:
    """The at-peace formula (§2.4), pure. `overrides` asks the counterfactual
    the price finder needs — never mutates the world:
      relation (delta), extra_gold, state, skip_designs, bought (bool —
      treat every design walked past as bought by France)."""
    ov = dict(overrides or {})
    player = _player(world)
    comps: List[Dict[str, Any]] = []

    def _add(key: str, label: str, value: int) -> None:
        comps.append({"key": key, "label": label, "value": int(value)})

    rel = int(world.nation_relations.get(world._make_diplo_key(court, player), 0) or 0)
    rel = max(-100, min(100, rel + int(ov.get("relation", 0) or 0)))
    _add("relation", "relations", rel)

    reading = _design_reading(world, court, ov.get("skip_designs") or ())
    bought_by_us = [d for d, payer in reading.get("bought", [])
                    if payer == player or d in (ov.get("skip_designs") or ())]
    if reading.get("survival"):
        design, dlabel = 0, "fights for its survival"
    elif reading.get("concerns"):
        design = -DESIGN_TERM
        dlabel = (f"its design {reading.get('active_title') or 'stands'} "
                  f"({', '.join(reading['concerns'][:3])})")
    elif bought_by_us:
        design, dlabel = DESIGN_TERM, "its design bought off"
    elif reading.get("satisfied_first"):
        design, dlabel = DESIGN_TERM, "its design satisfied"
    else:
        design, dlabel = 0, "its design"
    _add("design", dlabel, design)

    fear = 0
    # A court allied to us sits inside our bloc and does not fear it — the
    # alliance lever's counterfactual included (shown = applied).
    allied = str(ov.get("state") or "") in ("ALLIANCE", "DEFENSIVE_ALLIANCE")
    if court not in _bloc(world) and not allied:
        floor = (float(reading["contain_floor"])
                 if reading.get("contain_floor") is not None else FEAR_FLOOR_DEFAULT)
        excess = _bloc_share(world) - floor
        if excess > 0:
            fear = -int(excess * 100 + 1e-9)
    _add("fear", "fear of our bloc", fear)

    weary = int((getattr(world, "war_exhaustion", {}) or {}).get(court, 0) or 0)
    _add("weariness", "war weariness",
         WEARINESS_BONUS if weary >= WEARINESS_MARK else 0)

    _add("beaten", "beaten by us", BEATEN_BONUS if _beaten_recently(world, court) else 0)

    state = _state(world, court, ov)
    _add("treaty", "our treaty", RECOGNITION_TREATY_BONUS.get(state, 0))

    c = record(world) or {}
    paid = int((c.get("sweeteners") or {}).get(court, 0) or 0) if sitting(world) else 0
    paid += int(ov.get("extra_gold", 0) or 0)
    cap = _int(world, "sweetener_cap", SWEETENER_CAP)
    per = _int(world, "sweetener_per_1000", SWEETENER_PER_1000)
    _add("sweetener", "the sweetener", min(cap, paid * per // 1000))

    from backend.game_logic.campaign_variance import seeded_jitter
    number = int(c.get("number", 0) or 0)
    if c.get("status") != SITTING:
        # Before a summons the table projects the NEXT Congress (review #5:
        # the summons increments the number before its first answers, so the
        # projection read a Congress that never sits and re-rolled at once).
        number += 1
    jitter = seeded_jitter(str(getattr(world, "campaign_seed", "historical")),
                           f"congress::{number}::{court}", RECOGNITION_JITTER,
                           _turn(world))
    _add("jitter", "the mood of the court", jitter)

    score = sum(x["value"] for x in comps)
    return {"score": int(score), "threshold": recognition_threshold(world),
            "components": comps, "design": reading}


def _beaten_recently(world, court: str) -> bool:
    """"Beaten by France within 15 turns": a war with France ended inside the
    window AND some of the court's homeland stands in France's bloc (the
    volte-face V3 mark — no war instance records a winner)."""
    try:
        from backend.game_logic.emergent_designs import (
            _lost_homeland,
            _war_with_ended_recently,
        )
    except ImportError:
        return False
    player = _player(world)
    if not _war_with_ended_recently(world, court, player, BEATEN_WINDOW):
        return False
    bloc = _bloc(world)
    for region_name in _lost_homeland(world, court):
        region = getattr(world, "regions", {}).get(region_name)
        holder = getattr(region, "controller", None) if region else None
        if holder and (world._top_overlord(holder) or holder) in bloc:
            return True
    return False


def answer(world, court: str, overrides: Optional[Dict] = None) -> Dict[str, Any]:
    """How `court` answers the Congress NOW — the one derivation the table,
    the tick, the surfaces and the price finder all read."""
    ov = dict(overrides or {})
    row: Dict[str, Any] = {"court": court, "display": _display(court),
                           "seat": seat(world, court), "stance": REFUSES,
                           "by": "", "reason": "", "score": None,
                           "threshold": recognition_threshold(world)}
    gone = court_gone(world, court)
    if gone:
        row.update(stance=GONE, by=gone,
                   reason=("its crown is struck from the map" if gone == "eliminated"
                           else "it is our satellite"))
        return row
    signed = None if ov.get("ignore_treaty") else _signed_record(world, court)
    if signed is not None:
        if signed.get("kind") == "capital":
            # RS-D1: "it signed the peace that left Vienna in our hands (turn 16)".
            reason = (f"it signed the peace that left "
                      f"{signed.get('capital') or 'its capital'} in our hands "
                      f"(turn {int(signed.get('turn', 0))})")
        else:
            reason = f"it signed our peace on turn {int(signed.get('turn', 0))}"
        row.update(stance=RECOGNIZES, by="treaty", reason=reason)
        return row
    shut = _shut_out_reading(world, court, ov)
    if shut["holds"]:
        row.update(stance=SHUT_OUT, by="ports",
                   reason=(f"{shut['closed']} of {shut['total']} ports shut against "
                           f"her, no corps of hers on the Continent"))
        row["shut_out"] = shut
        return row
    if shut["applies"]:
        row["shut_out"] = shut
    state = _state(world, court, ov)
    if state == "WAR":
        score = _war_score(world, court, ov)
        row["war_score"] = int(score)
        ours = _our_score_text(world, court, score, ov)
        row["our_war_score"] = -int(score)
        line = sue_line(world, court)
        held = _bond_held_clause(world, line)
        row["sue_line"] = int(line["score"])
        projected = not sitting(world) and (
            score <= int(line["score"]) or _capital_taken(world, court, ov))
        if court_must_sue(world, court, ov) or projected:
            taken = _capital_taken(world, court, ov)
            reason = (f"we hold {_historic(world, court)}" if taken
                      else f"beaten in the field ({ours})")
            if projected:
                # Before a summons no envoy comes (the sue rung is the
                # Congress's; the coalition's loyalty holds a member to −50):
                # the table says what the summons WOULD read (review #9/#25).
                reason += " — it would sue once the Congress sits"
            if taken:
                # RS-D1: the SUES projection names the road the ruling opened.
                reason += (f"; a peace that leaves {_historic(world, court)} "
                           f"in our hands recognizes the order")
            if line.get("payer"):
                # PC-X69: her suit is her separate peace — the bond told.
                reason += (f"; she breaks {_display(str(line['payer']))}'s bond to sue "
                           f"— a broken bargain {_display(str(line['payer']))} will hold "
                           f"against her")
                row["bond_payer"] = str(line["payer"])
            row.update(stance=SUES, by="war", reason=reason, projected=bool(projected))
        else:
            row.update(stance=REFUSES, by="war",
                       reason=(f"at war with us ({ours} — it sues at "
                               f"+{-int(line['score'])}" + (f": {held}" if held else "") + ")"))
            if held:
                row["bond_payer"] = str(line["payer"])
        return row
    c = record(world) or {}
    withdrawn = (c.get("withdrawn") or {}).get(court) if sitting(world) else None
    scored = recognition_score(world, court, ov)
    row["score"] = scored["score"]
    row["components"] = scored["components"]
    if withdrawn:
        row.update(stance=REFUSES, by="withdrawn", reason=str(withdrawn))
        return row
    at_table = ((c.get("signed_at_table") or {}).get(court)
                if sitting(world) and not ov.get("ignore_table") else None)
    if at_table is not None:
        # A signature given at the table HOLDS for the sitting (§2.4: the
        # flip-back triggers — a French declaration, a capture by force from
        # its bloc, annexing what it covets — are the only way back; the
        # capture seam writes `withdrawn` above). Without the latch an exact
        # price paid at 50 fell to 49 by the advance's ordinary relation
        # drift and the Congress dissolved "Berlin had not signed".
        row.update(stance=RECOGNIZES, by="table",
                   reason=f"it signed at the table on turn {int(at_table)}")
        return row
    if scored["score"] >= scored["threshold"]:
        row.update(stance=RECOGNIZES, by="formula",
                   reason=_top_term(scored["components"], positive=True))
        return row
    row.update(stance=REFUSES, by="formula",
               reason=_top_term(scored["components"], positive=False))
    if state == "ARMISTICE":
        row["reason"] = "a truce is not a peace — " + row["reason"]
    return row


def _top_term(components: List[Dict[str, Any]], positive: bool) -> str:
    pool = [c for c in components if c["key"] != "jitter"
            and ((c["value"] > 0) if positive else (c["value"] < 0))]
    if not pool:
        return "" if positive else "it will not sign"
    pick = (max(pool, key=lambda c: c["value"]) if positive
            else min(pool, key=lambda c: c["value"]))
    value = pick["value"]
    sign = "+" if value > 0 else ""
    return f"{pick['label']} {sign}{value}"


# ════════════════════════════════════════════════════════════════════════
# The price — the cheapest levers that would flip a court (§2.4). Display
# only (the price is counsel, never a bargain the court is bound to), but
# TRUE: every lever's value is the score the formula moves by when it is
# applied, and the bundle, applied, flips the court (driven pins).
# ════════════════════════════════════════════════════════════════════════

def _buy_off_chain(world, court: str) -> List[Dict[str, Any]]:
    """The designs that must be bought off, in order, before the court's
    design term stops reading against us (buying one wakes the next — the
    Austria Italy→Germany chain). Empty when no chain turns the term."""
    chain: List[Dict[str, Any]] = []
    skip: List[str] = []
    for _ in range(6):
        reading = _design_reading(world, court, skip)
        if reading.get("survival") or not reading.get("active_id"):
            break
        # A design reads against the order when it wants what our bloc holds
        # OR when it is a contain design — the arbiter's authored floor
        # (0.33) makes the court fear a bloc the default floor (0.45) would
        # not. Review #6: walking concerns alone never priced Russia's
        # arbiter, whose purchase is worth +29 through the real verb.
        if not (reading.get("concerns")
                or reading.get("active_type") == "contain_hegemon"):
            break
        chain.append({"id": reading.get("active_id"),
                      "title": reading.get("active_title") or "its design"})
        skip.append(str(reading.get("active_id")))
    return chain if chain else []


# The treaty lever: the best treaty the court's CURRENT relation permits
# (`STATE_RELATION_REQUIREMENTS` — `_ratify_treaty` refuses the rest; review
# #1: the first cut always priced an alliance, which a court at relation 30
# can never ratify). Best first.
_TREATY_LEVERS = (
    ("ALLIANCE", "an alliance"),
    ("DEFENSIVE_ALLIANCE", "a defensive alliance"),
    ("NON_AGGRESSION", "a non-aggression pact"),
    ("OPEN_BORDERS", "open borders"),
)


_LEVER_PROPOSAL_TYPES = {
    "ALLIANCE": "alliance", "DEFENSIVE_ALLIANCE": "defensive_alliance",
    "NON_AGGRESSION": "non_aggression", "OPEN_BORDERS": "open_borders",
    "PEACE": "peace",
}


def _lever_verdict(world, court: str, target_state: str):
    """DD-1 Slice B: would the ratifier sign a treaty of `target_state`
    between the player and `court` today — the ONE verdict, read before a
    lever is priced (a priced row the ratifier refuses is the sweep's A).

    PC-F1 (the Peace Conundrum F1, October 15, 2026): a "sign a peace"
    lever is a peace the PLAYER sends, so it reads the send road's own
    paradox too (`at_send`) — it offered "sign a peace with Austria" while
    Bavaria's war made that peace a hard stop at the send; now it closes
    with the ally named and both ways out."""
    from backend.game_logic.treaty import can_sign
    return can_sign(world, {
        "type": _LEVER_PROPOSAL_TYPES.get(target_state, "peace"),
        "proposer_nation": _player(world), "target_nation": court,
        "sweeteners": [], "demands": [], "clauses": [],
    }, at_send=(target_state == "PEACE"))


def _treaty_lever(world, court: str, base: int) -> Optional[Dict[str, Any]]:
    from backend.game_logic.diplomacy import (
        STATE_RELATION_REQUIREMENTS,
        validate_transition,
    )
    state = _state(world, court)
    current = RECOGNITION_TREATY_BONUS.get(state, 0)
    rel = int(world.nation_relations.get(
        world._make_diplo_key(court, _player(world)), 0) or 0)
    for target, label in _TREATY_LEVERS:
        if RECOGNITION_TREATY_BONUS.get(target, 0) <= current:
            continue
        # The state machine and the relation floor, read as the ratifier
        # reads them — through the one verdict.
        if not _lever_verdict(world, court, target).ok:
            continue
        value = recognition_score(world, court, {"state": target})["score"] - base
        if value > 0:
            return {"key": "treaty", "value": value, "state": target,
                    "text": f"{label} with {_display(court)} (+{value})"}
    # None ratifiable today: name the alliance and the courtship it needs,
    # as one lever (its value counts the relations it takes).
    need = STATE_RELATION_REQUIREMENTS.get("ALLIANCE")
    if (need is not None and rel < int(need) and current < RECOGNITION_TREATY_BONUS["ALLIANCE"]
            and validate_transition(state, "ALLIANCE")):
        courted = int(need) - rel
        value = recognition_score(world, court, {"state": "ALLIANCE",
                                                  "relation": courted})["score"] - base
        if value > 0:
            return {"key": "treaty", "value": value, "state": "ALLIANCE",
                    "relation": courted,
                    "text": (f"court them to {int(need)} ({_signed(courted)} relations"
                             f"{courtship_clause(world, courted, court=court)}), "
                             f"then an alliance with {_display(court)} (+{value})")}
    return None


def courting_rate(world) -> int:
    """Relations a turn the IMPROVE mission earns — the applied figure the
    Cabinet quotes (skill included); 5 when the table cannot be read."""
    try:
        from backend.game_logic.diplomatic_dialogue import mission_effect_magnitude
        per = int(mission_effect_magnitude(world, "IMPROVE_RELATIONS", "relation_change"))
    except Exception as exc:
        report(exc, "congress.courting_rate: import backend.game_logic.diplomatic_dialogue")
        per = 0
    return per if per > 0 else 5


def courtship_clause(world, points: int, court: Optional[str] = None,
                     start: Optional[int] = None) -> str:
    """RS-D1: a courtship's cost in TURNS beside its points — " — about 17
    turns at +8 a turn — not within this sitting (7 turns remain)" — so the
    price never prints a road that cannot be walked in time without saying
    so. '' with nothing to court.

    SF-LB-3 (Score Finish Step 7b, §6.1 item 4): with the `court` named, the
    turns are the ONE stepped road every courtship price reads
    (`diplomacy.courtship_road` — the mission's skill-scaled effect, the
    clamp and the drift, in the tick's own order), from `start` (today's
    relation by default) to `start + points`; the flat rate remains for a
    quote with no court and for a road the forecast cannot walk (a war)."""
    if int(points) <= 0:
        return ""
    per = courting_rate(world)
    turns = int(math.ceil(int(points) / float(per)))
    if court and THE_COURTSHIP_IS_STEPPED:
        from backend.game_logic.diplomacy import courtship_road
        if start is None:
            start = int(world.nation_relations.get(
                world._make_diplo_key(_player(world), court), 0) or 0)
        road = courtship_road(world, court, int(start) + int(points),
                              start=int(start))
        if road is not None:
            turns = int(road[0])
    from backend.display_names import plural
    if sitting(world):
        left = max(0, congress_turns(world) - day_of_sitting(world))
        if turns > left:
            tail = f" — not within this sitting ({plural(left, 'turn')} remain{'s' if left == 1 else ''})"
        else:
            tail = f" ({plural(left, 'turn')} remain{'s' if left == 1 else ''} of this sitting)"
    else:
        total = congress_turns(world)
        tail = f"; the Congress sits {total}"
        if turns > total:
            tail += " — not within one sitting"
    return f" — about {plural(turns, 'turn')} at +{per} a turn{tail}"


def _sweetener_gold(paid: int, per: int, points: int) -> int:
    """The smallest gold that buys `points` MORE at the table given what is
    already laid down (review #7: the quote ignored the part-paid remainder
    while the charge clipped to it, so quote, charge and receipt disagreed)."""
    have = paid * per // 1000
    return max(0, int(math.ceil((have + points) * 1000 / per)) - paid)


def _sweetener_points(paid: int, charge: int, per: int, cap: int) -> int:
    """What `charge` more gold moves the score by — the applied increment."""
    return min(cap, (paid + charge) * per // 1000) - min(cap, paid * per // 1000)


def _chest_note(world, gold: int, memo: Optional[Dict[str, Any]] = None) -> str:
    """S14E-X148 — " (the treasury holds N)" where the chest cannot pay the
    gold a lever quotes, else "". The chest is `bond.bid_funds` (the
    settlement validator's budget, `cabinet_rows._lever_funds`) — the very
    figure the bond's price line (S14E-X127) and the counsel's lever (S14E-X126)
    quote beside their sums, in the same idiom, so the Congress's price, the
    bond's line and the lever agree on what France can pay. `memo` holds the
    chest for one `price` call (the budget sums the player's provinces, so the
    levers of one call read it once)."""
    memo = memo if memo is not None else {}
    if "funds" not in memo:
        try:
            from backend.game_logic import bond as _bond
            memo["funds"] = int(_bond.bid_funds(world, _player(world)))
        except Exception as exc:
            report(exc, "congress._chest_note: bond.bid_funds")
            memo["funds"] = None
    funds = memo["funds"]
    return f" (the treasury holds {funds:,})" if funds is not None and funds < int(gold) else ""


def price(world, court: str, row: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    row = row if row is not None else answer(world, court)
    stance = row.get("stance")
    out: Dict[str, Any] = {"text": "", "levers": [], "gap": 0}
    if stance == SHUT_OUT and _state(world, court) == "WAR":
        # PC-F79 (S13e part 3): a court SHUT OUT of the Continent and still
        # at war has a road the Congress must name — the Imperial Peace
        # proclaimed "Europe accepts the order" with Britain at war. The
        # working road is the war panel's: accept her letter when it comes,
        # or Request Terms (`request_terms_state` rides the war row).
        # Row FUN, FUN-5 (FUN5-44): the war panel's button by its own face.
        out["text"] = ("shut out and still at war — her peace comes by the war panel: "
                       "accept her letter when it comes, or press “Ask what they want” "
                       "there; the Congress prices no lever for a court the Continent is "
                       "closed to")
        out["levers"] = [{"key": "request_terms", "value": None,
                          "text": "Ask what they want (the war panel)", "command": ""}]
        return out
    if stance in SATISFIED:
        return out
    if stance == SUES:
        if row.get("projected"):
            # Review #9/#25: before a summons no envoy comes.
            out["text"] = ("summon the Congress — beaten as it is, it sues once "
                           "the Congress sits, and the peace it signs then "
                           "recognizes the order")
            out["levers"] = [{"key": "summon", "value": None,
                              "text": "summon the Congress", "command": SUMMON_COMMAND,
                              "control": SUMMON_CONTROL}]
        else:
            out["text"] = ("sign the peace it sues for — its envoy brings the terms "
                           "(a peace signed while the Congress sits recognizes the order)")
            out["levers"] = [{"key": "peace", "text": "sign its peace", "value": None}]
        return out
    state = _state(world, court)
    truce_peace = None
    # DD-1 Slice B: a "sign a peace" lever is priced only when the ratifier
    # would sign that peace today (the one verdict); else the lever names
    # the clause in words, under its own key, so no surface promises a
    # peace the treaty refuses.
    peace_verdict = _lever_verdict(world, court, "PEACE")

    def _peace_lever(text: str) -> Dict[str, Any]:
        if peace_verdict.ok:
            return {"key": "peace", "value": None, "text": text}
        if peace_verdict.clause == "paradox":
            # PC-X1: the paradox stops the peace France SENDS; a peace the
            # court offers is only a warning, and can still be signed.
            return {"key": "peace_closed", "value": None,
                    "text": (f"no peace France can propose today — {peace_verdict.message} "
                             f"A peace {_display(court)} offers can still be signed."),
                    "closed_clause": peace_verdict.clause}
        return {"key": "peace_closed", "value": None,
                "text": f"no peace can be signed today — {peace_verdict.message}",
                "closed_clause": peace_verdict.clause}

    if state == "ARMISTICE" and sitting(world):
        # Review #2/#14: in a truce the one lever the latch honours — a peace
        # signed at the table's own time — leads the price.
        truce_peace = _peace_lever(
            f"sign a peace with {_display(court)} — a peace "
            f"signed while the Congress sits recognizes the order")
    if row.get("by") == "withdrawn":
        if truce_peace is not None:
            out["levers"] = [truce_peace]
            out["text"] = truce_peace["text"]
            return out
        out["text"] = "none at this sitting — it withdrew; summon again after a dissolution"
        return out
    levers: List[Dict[str, Any]] = []
    if row.get("by") == "war":
        score = int(row.get("war_score", 0) or 0)
        capital = _historic(world, court)
        line = sue_line(world, court)
        held = _bond_held_clause(world, line)
        levers.append({"key": "war", "value": None,
                       "text": (f"win the war to {_signed(-int(line['score']))} "
                                f"(now {_signed(-score)})"
                                + (f" — {held}" if held else ""))})
        # GE-V §4 nits (SR quick win, September 26, 2026): the seat is
        # display and the capital is the map's, so the lever names it as
        # the capital ("its capital, Vilna" under a "(St Petersburg)" seat);
        # and for an island court the ports lever comes BEFORE the capital
        # — a Descent most campaigns cannot mount should not lead the line.
        capital_lever = {"key": "capital", "value": None,
                         "text": (f"take its capital, {capital}" if capital
                                  else "take its capital")}
        ports = _ports_lever(row, world)
        island = bool(capital) and capital not in mainland(world)
        if island and ports is not None:
            levers.append(ports)
        levers.append(capital_lever)
        # PC-X69: a peace with her alone is her separate peace — the bond's
        # price and France's bid named, with the Cabinet row that stages it.
        bond_words = ""
        if line.get("payer"):
            from backend.game_logic import bond as _bond
            bond_words = _bond.price_line(world, court, _player(world)).rstrip(".")
        levers.append(_peace_lever(
            f"sign a peace with {_display(court)}"
            + (f" — {bond_words} (F1 → {_display(court)} → Outbid "
               f"{_display(str(line['payer']))}'s Bond)" if bond_words else "")))
        if ports is not None and not island:
            levers.append(ports)
        out["levers"] = levers
        out["text"] = " · or ".join(lv["text"] for lv in levers)
        return out
    # The at-peace formula — each lever priced by the formula itself.
    base = int(row.get("score") or 0)
    threshold = int(row.get("threshold") or recognition_threshold(world))
    gap = max(0, threshold - base)
    out["gap"] = gap
    comps = {c["key"]: c["value"] for c in (row.get("components") or [])}
    player = _player(world)
    at_war = world.is_at_war(court, player)
    chest: Dict[str, Any] = {}      # S14E-X148: the chest, read once per call

    if truce_peace is not None:
        levers.append(truce_peace)
    # 1. The sweetener — gold at the table, capped (only while it sits).
    cap = _int(world, "sweetener_cap", SWEETENER_CAP)
    per = _int(world, "sweetener_per_1000", SWEETENER_PER_1000)
    room = max(0, cap - int(comps.get("sweetener", 0)))
    if room > 0 and per > 0:
        points = min(room, gap) if gap > 0 else room
        c = record(world) or {}
        paid = (int((c.get("sweeteners") or {}).get(court, 0) or 0)
                if sitting(world) else 0)
        gold = _sweetener_gold(paid, per, points)
        levers.append({"key": "sweetener", "value": points, "gold": gold,
                       # S14E-X148: a sum the chest cannot fund names the chest
                       "text": (f"a {gold:,}g sweetener at the table (+{points})"
                                f"{_chest_note(world, gold, chest)}"),
                       "command": f"offer {court} {gold} gold for recognition",
                       # PC-X51: the ledger names the row, never the typed line.
                       # S14E-X158: and never the bare sum - the price text
                       # beside it carries the figure AND the chest
                       "control": (f"F1 → {_display(court)} → Offer Gold for "
                                   f"Recognition")})
    # 2. The design — buy it off (the chain), where buying can turn it.
    if comps.get("design", 0) < DESIGN_TERM and not at_war:
        chain = _buy_off_chain(world, court)
        if chain:
            from backend.game_logic.instruments import (
                BUYOFF_RELATION_BONUS,
                compute_buyoff_price,
            )
            skip = [d["id"] for d in chain]
            # Shown = applied: a struck bargain ALSO warms the court toward
            # its payer (`create_compensation_bargain`, +BUYOFF_RELATION_BONUS
            # per design) — the lever's value is the whole of what buying moves.
            warmth = BUYOFF_RELATION_BONUS * len(chain)
            after = recognition_score(world, court, {"skip_designs": skip,
                                                     "relation": warmth})["score"]
            value = after - base
            if value > 0:
                first = compute_buyoff_price(world, court)
                names = " then ".join(d["title"] for d in chain)
                if len(chain) > 1:
                    # Review #57: one order buys ONE design; the next is
                    # priced when it wakes. The lever says so.
                    cost = (f" — one order each, {first:,}g the first"
                            if first else " — one order each")
                else:
                    cost = f" ({first:,}g)" if first else ""
                # S14E-X148: the first order's price is the sum the chest is
                # set against (a chain buys ONE design per order)
                text = f"buy off {names}{cost} (+{value}){_chest_note(world, first or 0, chest)}"
                # DDB-10 (S13b): the buy-off is the Cabinet's row, named as
                # such — the typed line this lever quoted was refused at the
                # Cabinet door (diplomacy-first #15 / #27).
                from backend.game_logic.formations import formed_display_name
                levers.append({"key": "design", "value": value, "gold": first or 0,
                               "chain": [d["id"] for d in chain], "warmth": warmth,
                               "orders": len(chain),
                               "text": text,
                               "control": (f"F1 → {formed_display_name(world, court)} "
                                           f"→ Buy Off Their Design")})
    # 3. A treaty — the best one the court's relation lets it ratify.
    if not at_war:
        treaty = _treaty_lever(world, court, base)
        if treaty is not None:
            levers.append(treaty)
    # 4. Relations — the universal lever, and the slowest (RS-D1: with its
    # cost in turns to the gap, not to +100).
    rel = int(comps.get("relation", 0))
    if rel < 100:
        levers.append({"key": "relation", "value": 100 - rel,
                       "text": ("better relations (court them"
                                + courtship_clause(world, min(gap, 100 - rel) if gap > 0 else 100 - rel,
                                                   court=court)
                                + ")")})
    # 5. The ports (the trade-dominance court): SHUT OUT satisfies the table
    # without the formula (review #6 — the at-peace arm never offered it).
    ports = _ports_lever(row, world)
    if ports is not None:
        levers.append(ports)
    out["levers"] = levers
    if gap <= 0:
        return out
    alternatives = [lv["text"] for lv in (truce_peace, ports) if lv is not None]
    # The bundle: gold first (immediate), then the treaty, then relations —
    # verified against the formula with every chosen lever applied at once.
    chosen: List[Dict[str, Any]] = []
    ov: Dict[str, Any] = {}
    for key in ("sweetener", "design", "treaty"):
        lever = next((lv for lv in levers if lv["key"] == key), None)
        if lever is None:
            continue
        chosen.append(lever)
        _apply_lever_override(ov, lever)
        if recognition_score(world, court, ov)["score"] >= threshold:
            break
    now = recognition_score(world, court, ov)["score"]
    if now < threshold:
        need = threshold - now
        courted = int(ov.get("relation", 0))
        if rel + courted + need <= 100:
            _clause = courtship_clause(world, need, court=court,
                                       start=rel + courted)
            rel_lever = {"key": "relation", "value": need,
                         "turns_clause": _clause,
                         "text": (f"{need} more relations (court them"
                                  f"{_clause})")}
            chosen.append(rel_lever)
            _apply_lever_override(ov, rel_lever)
            now = recognition_score(world, court, ov)["score"]
    if now < threshold:
        base_text = f"needs +{gap} — more than this table can buy"
        out["text"] = " · or ".join(alternatives + [base_text])
        out["bundle"] = []
        return out
    # Drop any chosen lever the bundle does not need (smallest first) — the
    # cheapest bundle that still flips it.
    for lever in sorted(list(chosen), key=lambda lv: lv.get("value") or 0):
        trial = [lv for lv in chosen if lv is not lever]
        trial_ov: Dict[str, Any] = {}
        for lv in trial:
            _apply_lever_override(trial_ov, lv)
        if trial and recognition_score(world, court, trial_ov)["score"] >= threshold:
            chosen = trial
    out["bundle"] = [dict(lv) for lv in chosen]
    parts = [_bundle_text(lv) for lv in chosen]
    # S14E-X156: two funded levers whose sum the chest cannot pay say so, once,
    # after the last of the gold levers.
    together = _bundle_chest_note(world, chosen, chest)
    if together:
        last = max(i for i, lv in enumerate(chosen) if lv.get("key") in _GOLD_LEVERS)
        parts[last] += together
    bundle = f"needs +{gap}: " + " + ".join(parts)
    out["text"] = " · or ".join(alternatives + [bundle])
    return out


_GOLD_LEVERS = ("sweetener", "design")


def _bundle_chest_note(world, chosen: List[Dict[str, Any]], memo: Dict[str, Any]) -> str:
    """S14E-X156 — " (together N g; the treasury holds M)" where the bundle
    asks two gold levers (the sweetener and the first buy-off) that the chest
    can each pay but not together. A lever the chest cannot pay alone already
    names the chest (`_chest_note`), so the combined note is for the bundle
    that no single lever's note would reveal."""
    sums = [int(lv.get("gold") or 0) for lv in chosen if lv.get("key") in _GOLD_LEVERS]
    sums = [g for g in sums if g > 0]
    if len(sums) < 2 or any(_chest_note(world, g, memo) for g in sums):
        return ""
    total = sum(sums)
    if not _chest_note(world, total, memo):
        return ""
    return f" (together {total:,}g; the treasury holds {int(memo['funds']):,})"


# SR-6b RS-25: False = the bare count through a truce.
THE_SYSTEM_NAMES_ITS_CONDITION = True


def _ports_lever(row: Dict[str, Any], world=None) -> Optional[Dict[str, Any]]:
    """Shut the ports (SHUT OUT). A shut-out spent this sitting is no lever
    (the ports must hold at EVERY end turn of it). SR5B-D1: the corps that
    keep her on the Continent are named where they stand (fog-honest), and
    when the ports are already shut the corps is the whole of the lever."""
    shut = row.get("shut_out") or {}
    if not shut.get("applies") or shut.get("broken"):
        return None
    if THE_SYSTEM_NAMES_ITS_CONDITION and world is not None and row.get("court"):
        # SR-6b RS-25 (Oct 2, 2026): "shut 13 of 26 ports (now 0)" through a
        # truce, with no word of why nothing could be shut. The System counts
        # only a court at war with Britain (`naval.closure_against`), so in a
        # truce or at peace no port is closed to her — said, not implied.
        state = str(_state(world, row["court"]) or "PEACE")
        if state != "WAR":
            standing = "in a truce" if state == "ARMISTICE" else "at peace"
            return {"key": "ports", "value": None,
                    "text": (f"the System shuts a port only against a court at "
                             f"war with it — {standing}, no port is closed to her")}
    need = int(shut.get("needed", 0))
    closed = int(shut.get("closed", 0) or 0)
    total = int(shut.get("total", 0) or 0)
    if (shut.get("corps_abroad") and world is not None and row.get("court")):
        drive = _drive_phrase(continent_holders(world, row["court"]))
        if closed >= need:
            text = f"{drive} — {closed} of {total} ports are already shut against her"
        else:
            text = f"shut {need} of {total} ports (now {closed}) and {drive}"
        return {"key": "ports", "value": None, "text": text}
    text = f"shut {need} of {shut.get('total', 0)} ports (now {shut.get('closed', 0)})"
    if shut.get("corps_abroad"):
        text += " and drive her corps from the Continent"
    return {"key": "ports", "value": None, "text": text}


def _apply_lever_override(ov: Dict[str, Any], lever: Dict[str, Any]) -> None:
    key = lever.get("key")
    if key == "sweetener":
        ov["extra_gold"] = int(ov.get("extra_gold", 0)) + int(lever.get("gold", 0))
    elif key == "design":
        ov["skip_designs"] = list(ov.get("skip_designs") or []) + list(lever.get("chain") or [])
        ov["relation"] = int(ov.get("relation", 0)) + int(lever.get("warmth", 0) or 0)
    elif key == "treaty":
        ov["state"] = lever.get("state") or "ALLIANCE"
        ov["relation"] = int(ov.get("relation", 0)) + int(lever.get("relation", 0) or 0)
    elif key == "relation":
        ov["relation"] = int(ov.get("relation", 0)) + int(lever.get("value") or 0)


def _bundle_text(lever: Dict[str, Any]) -> str:
    if lever.get("key") == "relation":
        return (f"{int(lever.get('value') or 0)} more relations (court them"
                f"{lever.get('turns_clause') or ''})")
    return str(lever.get("text") or "")


# ════════════════════════════════════════════════════════════════════════
# The hold (§2.5).
# ════════════════════════════════════════════════════════════════════════

def hold_conditions(world) -> List[Dict[str, Any]]:
    """The seven conditions, every end turn of the sitting. A failed one
    dissolves the Congress that turn."""
    c = record(world) or {}
    view = titled(world)
    player = _player(world)
    capital = world.get_nation_capital(player) or "the capital"
    lost = list(c.get("lost") or [])
    declared = list(c.get("declared") or [])
    joined = dict(c.get("joined") or {})
    rebels = list(c.get("rebellions") or [])
    alarm = _alarm(world)
    ceiling = _int(world, "hold_alarm_ceiling", HOLD_ALARM_CEILING)
    swords = [f"we declared on {', '.join(_display(d) for d in declared)}"] if declared else []
    swords += [f"we joined {_display(ally)}'s war on {_display(t)}"
               for t, ally in sorted(joined.items())]
    reopened = _reopened_by_war(world, view)
    titled_text = (f"{view['needed']} titled provinces "
                   f"{titled_held_clause(view['count'], view['needed'])}")
    causes: List[str] = []
    if view["count"] < view["needed"]:
        # The count fell short: name what took it — the provinces lost by
        # force (SF-END-1, Sept 29, 2026: the played sitting dissolved with
        # "Austria's war contests what it ceded — counted while the Congress
        # sits" as its reason, while four titled provinces had been TAKEN),
        # then a ceder's war that reopened its cessions.
        if lost:
            from backend.campaign_log import and_join
            causes.append(f"{and_join(lost[:4])}{' …' if len(lost) > 4 else ''} taken by force")
        if reopened:
            causes.append(reopened)
    else:
        # RS-2: the count stands — a ceder's war contests what it ceded,
        # counted while the Congress sits.
        contested = _contested_by_war(world)
        if contested:
            causes.append(contested)
    if causes:
        titled_text += " — " + "; ".join(causes)
    return [
        {"key": "titled", "met": view["count"] >= view["needed"],
         "text": titled_text},
        {"key": "capital", "met": _capital_held(world), "text": f"{capital} held"},
        {"key": "emperor", "met": _emperor_free(world), "text": "the Emperor free"},
        {"key": "satellites", "met": not rebels,
         "text": ("no satellite lost to rebellion or defection"
                  + (f" ({_lost_satellites_phrase(c, rebels)})" if rebels else ""))},
        {"key": "lost", "met": not lost,
         "text": ("no titled province lost"
                  + (f" ({', '.join(lost[:3])} taken)" if lost else ""))},
        {"key": "declared", "met": not swords,
         "text": ("no war declared or joined since the summons"
                  + (f" ({'; '.join(swords)})" if swords else ""))},
        {"key": "alarm", "met": alarm < ceiling,
         "text": f"Europe's alarm below {ceiling} (now {alarm})"},
    ]


def _league_since_summons(world) -> str:
    """PC-F80 (S13e part 3): the name of a league formed against the player
    SINCE the summons and still standing, else "" — read off
    `active_coalition` (`formed_turn`, `id` against the one recorded at the
    summons). The War of the Congress may brew one (GE-3 §2.8: the sitting
    survives it and may yet win it), so this is not a hold condition; it is
    the PROCLAMATION's guard: the Imperial Peace is never stamped while such
    a league stands — "Europe accepts the order" the end turn a new coalition
    declared war on us (ulm m7a4) was the lie."""
    c = record(world) or {}
    coalition = getattr(world, "active_coalition", None) or {}
    if not coalition:
        return ""
    player = _player(world)
    if (coalition.get("target_nation") or player) != player:
        return ""
    since = int(c.get("summoned_turn", _turn(world)) or 0)
    # The league standing at the summons is not new (its members answer the
    # table as REFUSES-by-war already); a league formed strictly after the
    # summons — the War of the Congress brewing a fresh one — is.
    if str(coalition.get("id") or "") and str(coalition.get("id") or "") == str(c.get("league_at_summons") or ""):
        return ""
    if int(coalition.get("formed_turn", -1)) <= since:
        return ""
    # The Congress asks the GREAT POWERS (§2.4): a league of minors formed
    # during the sitting (the pressburg arm's Fourth Swedish Coalition) does
    # not unsay their recognition; a great power in a new league at war with
    # us does — however its row reads (SHUT OUT Britain leading the Fourth
    # British Coalition, ulm m7a4).
    greats = set(great_powers(world))
    if not any(m in greats and _state(world, m) == "WAR" for m in (coalition.get("members") or [])):
        return ""
    return str(coalition.get("name") or "a league")


def _reopened_by_war(world, view: Dict[str, Any]) -> str:
    """Review #12: a court that CEDED provinces by treaty and then goes to
    war with the Emperor — whoever declared — reopens its cessions (GE-1's
    renewed-war rule, `game_end.break_signed_titles`). The titled count then
    falls with no French act, so the hold names the war that did it
    ("Hanover's war reopened what it ceded (Kalenberg, Luneburg)")."""
    c = record(world) or {}
    since = int(c.get("summoned_turn", _turn(world)) or 0)
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        return ""
    held = set(view.get("held") or [])
    by: Dict[str, List[str]] = {}
    for region_name, rec in store.items():
        if not isinstance(rec, dict) or not rec.get("reopened_by"):
            continue
        if int(rec.get("reopened_turn", -1)) < since or region_name not in held:
            continue
        by.setdefault(str(rec["reopened_by"]), []).append(region_name)
    if not by:
        return ""
    parts = [f"{_display(court)}'s war reopened what it ceded "
             f"({', '.join(sorted(names)[:3])}{' …' if len(names) > 3 else ''})"
             for court, names in sorted(by.items())]
    return "; ".join(parts)


def _contested_by_war(world) -> str:
    """RS-2: the titles a ceder's war CONTESTS while the Congress sits —
    counted still ("Austria's war contests what it ceded (Bohemia, Carniola,
    Dresden …) — counted while the Congress sits")."""
    from backend.game_logic import game_end as _ge
    by = _ge.contested_titles(world, _player(world))
    if not by:
        return ""
    parts = [f"{_display(court)}'s war contests what it ceded "
             f"({', '.join(names[:3])}{' …' if len(names) > 3 else ''})"
             for court, names in sorted(by.items())]
    return "; ".join(parts) + " — counted while the Congress sits"


def _lost_satellites_phrase(c: Dict[str, Any], rebels: List[str]) -> str:
    """"Saxony rose in rebellion" / "Saxony defected to Britain" — joined."""
    defections = c.get("defections") or {}
    parts = []
    for name in rebels:
        to = defections.get(name)
        parts.append(f"{_display(name)} defected to {_display(to)}" if to
                     else f"{_display(name)} rose in rebellion")
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


# ════════════════════════════════════════════════════════════════════════
# The per-turn tick (called from `game_end.process_end_of_turn`, after the
# fall clocks and before the Verdict).
# ════════════════════════════════════════════════════════════════════════

def unwarn_on_relent(c: Dict[str, Any], court: str) -> None:
    """OCT27-33: a court that relents is un-warned, so a relapse is fore-warned
    again before the war. Down (None): the latch cleared only at the summons."""
    if court in (c.get("warned") or []):
        c["warned"] = [w for w in c.get("warned") or [] if w != court]
        (c.get("warned_turn") or {}).pop(court, None)


def _take_answers(world, first: bool = False) -> Dict[str, Dict[str, Any]]:
    """Re-derive every court's answer and write the record the pressure
    readers use (`refusing_since` — the refusal count is a per-turn
    reading that resets the turn a court stops refusing). Logs beat 3 (a
    recognition won) and beat 2's fore-warning and war."""
    c = _store(world)
    prior = dict(c.get("answers") or {})
    table: Dict[str, Dict[str, Any]] = {}
    turn = _turn(world)
    # RS-D1: the capital latch's breaker, stamped with its reason once
    # the capital has left our hands (the read is derived; the record
    # keeps the why).
    for court, rec in list((c.get("signed") or {}).items()):
        if (isinstance(rec, dict) and not rec.get("broken")
                and rec.get("kind") == "capital"
                and not capital_in_our_hands(world, court)):
            rec["broken"] = {"turn": turn,
                             "reason": f"{rec.get('capital') or 'its capital'} "
                                       f"left our hands"}
    # The courts standing with the peace, updated in logging order so each
    # signature's beat counts only the signatures before it (review #50b).
    standing = {court: (prior.get(court) or {}).get("stance") in SATISFIED
                for court in great_powers(world)}
    for court in great_powers(world):
        row = answer(world, court)
        prev = prior.get(court) or {}
        stored = {"stance": row["stance"], "by": row.get("by", ""),
                  "reason": row.get("reason", ""), "score": row.get("score")}
        if row["stance"] == REFUSES:
            stored["refusing_since"] = (int(prev["refusing_since"])
                                        if prev.get("stance") == REFUSES
                                        and prev.get("refusing_since") is not None
                                        else turn)
        else:
            stored["refusing_since"] = None
            # A court that relents is un-warned (the October 27, 2026
            # sweep): the latch was cleared only at the summons, so a
            # relapse marched to war with no second fore-warning - the
            # beat the code promises "ALWAYS precedes the war".
            unwarn_on_relent(c, court)
        standing[court] = row["stance"] in SATISFIED
        if not first and prev:
            was, now = prev.get("stance"), row["stance"]
            if now in (RECOGNIZES, SHUT_OUT) and was not in (RECOGNIZES, SHUT_OUT, GONE):
                world.log_event({"type": "congress", "phase": "recognized",
                                 "nation": _player(world), "court": court,
                                 "by": row.get("by", ""), "stance": now,
                                 "standing": sum(1 for v in standing.values() if v),
                                 "message": f"{seat(world, court)} signs."})
            elif was == SHUT_OUT and now not in SATISFIED:
                # A court that was SHUT OUT never signed — it is no longer shut
                # out (a landing on the Continent, or the ports reopened), and
                # the line says which (measured: "London withdraws its
                # signature" after Paget landed at Lisbon).
                why = _shut_out_lapse_reason(world, court)
                world.log_event({"type": "congress", "phase": "withdrew",
                                 "was": SHUT_OUT,
                                 "nation": _player(world), "court": court,
                                 "reason": why,
                                 "message": (f"{seat(world, court)} is no longer "
                                             f"shut out — {why}.")})
            elif was == RECOGNIZES and now == REFUSES:
                world.log_event({"type": "congress", "phase": "withdrew",
                                 "was": RECOGNIZES,
                                 "nation": _player(world), "court": court,
                                 "reason": row.get("reason", ""),
                                 "message": f"{seat(world, court)} withdraws its signature."})
            if (was == REFUSES and prev.get("by") in ("formula", "withdrawn")
                    and row.get("by") == "war"
                    and court not in _france_drew_the_sword(c)):
                # Review #15/#44: a war the Emperor declared (or joined at an
                # ally's side) is his sword, not the court's cannon — the hold
                # says so ("we declared on Prussia"); the beat would blame Berlin.
                world.log_event({"type": "congress", "phase": "war",
                                 "nation": _player(world), "court": court,
                                 "message": f"{seat(world, court)} answers the "
                                            f"Congress with cannon."})
        c.setdefault("answers", {})[court] = stored
        table[court] = row
    return table


def _france_drew_the_sword(c: Dict[str, Any]) -> set:
    """The courts the Emperor went to war with during this sitting — the
    ones he declared on, and the ones he joined an ally's war against."""
    return set(c.get("declared") or []) | set((c.get("joined") or {}).keys())


def take_the_signatures(world) -> List[str]:
    """Latch every court whose live answer is a recognition AT THE TABLE
    (the formula) — called at the START of every end turn (TurnManager) and
    at the tick, so whatever the player won during the turn is signed before
    the advance moves relations. Deterministic: never on a read. Returns the
    courts newly latched."""
    if not sitting(world):
        return []
    c = _store(world)
    latched = c.setdefault("signed_at_table", {})
    new = []
    for court in great_powers(world):
        if court in latched:
            continue
        row = answer(world, court)
        if row["stance"] == RECOGNIZES and row.get("by") == "formula":
            latched[court] = _turn(world)
            new.append(court)
    return new


def _shut_out_lapse_reason(world, court: str) -> str:
    """Why the trade-dominance court is no longer shut out, in one clause."""
    reading = _shut_out_reading(world, court)
    abroad = list(reading.get("corps_abroad") or [])
    if abroad:
        # SR5B-D1: the one clause, fog-honest — the old words placed every
        # corps, seen or not ("… stand on the Continent at Lisbon").
        return continent_kept_open_clause(world, court)
    return (f"only {reading.get('closed', 0)} of {reading.get('total', 0)} ports "
            f"are shut against her ({reading.get('needed', 0)} needed)")


def refusal_turns(world, court: str) -> int:
    """How many end turns `court` has refused — the per-turn reading the
    intent term multiplies (§2.5 "+15 a turn")."""
    if not sitting(world):
        return 0
    row = ((record(world) or {}).get("answers") or {}).get(court) or {}
    if row.get("stance") != REFUSES or row.get("refusing_since") is None:
        return 0
    return max(0, _turn(world) - int(row["refusing_since"]))


def stored_refusers(world) -> List[str]:
    if not sitting(world):
        return []
    return sorted(court for court, row in
                  ((record(world) or {}).get("answers") or {}).items()
                  if (row or {}).get("stance") == REFUSES)


def process_end_of_turn(world, turn_ended: int) -> List[Dict[str, Any]]:
    """E1, then the sitting's tick: the answers, the London purse, the War
    of the Congress, the hold, and on the last turn the resolution. Returns
    the endings stamped (the Imperial Peace), for `_attach_endings`."""
    if not armed(world):
        return []
    stamped: List[Dict[str, Any]] = []
    # Review #17: E1 waits while another court holds the capital or the
    # Emperor — the order is not "uncontested" from a cell.
    if (not imperial_peace_signed(world) and no_great_power_stands(world) and _capital_held(world) and _emperor_free(world)):
        rec = _proclaim(world, turn_ended, route="universal_monarchy")
        if rec is not None:
            stamped.append(rec)
        return stamped
    c = record(world)
    if c is None or c.get("status") != SITTING:
        _lapse_grudges(world)
        return stamped
    take_the_signatures(world)
    # DY-3 (DYNAMISM_SPEC.md §4, Tier 5): the Congress rules the open
    # Questions of Europe — the present holder recognized, the latch
    # cleared, the unseated claimants aggrieved — before the answers.
    from backend.game_logic import questions as _questions
    _questions.congress_rules(world)
    # DY-7 (DYNAMISM_SPEC.md §6, Tier 8): the Congress grants the Emperor's
    # crowns the recognition of the courts that answer it, and on its last
    # tick records the refusals — the same instrument that rules a Question.
    from backend.game_logic import crowns as _crowns
    _crowns.congress_grants(
        world, final=int(turn_ended) >= int(c.get("ends_turn", turn_ended + 1)))
    table = _take_answers(world)
    _london_pays(world, table)
    _the_war_of_the_congress(world, table)
    table = {court: answer(world, court) for court in great_powers(world)}
    _latch_shut_out(world, table)
    day = int(turn_ended) - int(c.get("summoned_turn", turn_ended))
    conditions = hold_conditions(world)
    failed = [x for x in conditions if not x["met"]]
    view = titled(world)
    c.setdefault("strip", []).append({
        "turn": int(turn_ended), "day": int(day), "held": not failed,
        "titled": int(view["count"]),
        "stances": {k: v["stance"] for k, v in table.items()},
    })
    _invalidate_intent(world)
    if failed:
        _dissolve(world, turn_ended, table, reason=failed[0])
        return stamped
    if int(turn_ended) >= int(c.get("ends_turn", turn_ended + 1)):
        # PC-F80: no proclamation while a league formed since the summons stands.
        league = _league_since_summons(world)
        if all(row["stance"] in SATISFIED for row in table.values()) and not league:
            rec = _proclaim(world, turn_ended, route="congress", table=table)
            if rec is not None:
                stamped.append(rec)
        elif league:
            _dissolve(world, turn_ended, table, reason={
                "key": "league", "met": False,
                "text": f"{league} stands against us — formed since the summons; Europe does not accept the order"})
        else:
            _dissolve(world, turn_ended, table, reason={
                "key": "unsigned", "met": False,
                "text": _unsigned_reason(table)})
        return stamped
    # Review #36: an owed bill is presented only to a Congress still sitting
    # after this tick's resolution — never on the tick that ends it.
    if (c.get("petition_owed") and c.get("status") == SITTING):
        _collective_petition(world)
    # The stakes double from the sitting's first day (`petition_stakes`),
    # which begins at THIS tick — every standing quote is re-stated to it.
    if c.get("status") == SITTING:
        _restate_the_bills(world)
    return stamped


def _unsigned_reason(table: Dict[str, Dict[str, Any]]) -> str:
    """Review #9: a court still SUING at the eighth turn is not a court that
    "would not sign" — it asked for a peace the Emperor did not sign."""
    refusing = [k for k, v in table.items() if v["stance"] == REFUSES]
    suing = [k for k, v in table.items() if v["stance"] == SUES]
    parts = []
    if refusing:
        parts.append("the courts would not sign: "
                     + ", ".join(_display(k) for k in refusing))
    if suing:
        names = ", ".join(_display(k) for k in suing)
        parts.append(f"{names} sued, and the Emperor did not sign "
                     f"{'its' if len(suing) == 1 else 'their'} peace")
    return "; ".join(parts) or "the courts would not sign"


def _latch_shut_out(world, table: Dict[str, Dict[str, Any]]) -> None:
    """"The Continental System closure is ≥ cs_shutout_pct (50% since VP-R1
    P2, September 25, 2026 — 60% was unreachable from play) for EVERY turn
    of the sitting" (§2.4): the first end turn the PORTS fall short, SHUT OUT is
    spent for this Congress. The other half — "no British corps stands on
    the Continent" — is a LIVE reading, never latched: a landing is answered
    by driving it into the sea before the eighth turn (the price says so).
    Latching it too made a single enemy-phase landing permanent with no
    counterplay (measured: Paget ashore at Copenhagen on the sixth day ended
    the Pressburg arm's Congress though the ports never fell short)."""
    c = _store(world)
    if c.get("shut_out_broken"):
        return
    from backend.game_logic import naval
    court = naval.trade_dominance_nation(world)
    if not court or court_gone(world, court) or _signed_record(world, court):
        return
    reading = _shut_out_reading(world, court)
    if reading["applies"] and int(reading["closed"]) < int(reading["needed"]):
        c["shut_out_broken"] = True


def projected_london_subsidies(world) -> List[Dict[str, Any]]:
    """EA-1: London's Congress subsidies the next end turn is expected to
    pay — the courts it paid at the last one, while the Congress still sits
    and the paymaster's chest still clears its floor. A FORECAST (the
    answers the payment rides are taken at the end turn itself); the
    end-turn banner reads what was actually paid. Pure read."""
    c = record(world)
    if c is None or c.get("status") != SITTING:
        return []
    from backend.game_logic import naval
    payer = naval.trade_dominance_nation(world)
    if not payer:
        return []
    floor = _paymaster_floor(world, payer)
    chest = int((getattr(world, "nation_gold", {}) or {}).get(payer, 0) or 0)
    out = []
    for court in c.get("paid_this_turn") or []:
        if chest - LONDON_SUBSIDY < floor:
            break
        chest -= LONDON_SUBSIDY
        out.append({"payer": payer, "recipient": court,
                    "amount": LONDON_SUBSIDY, "owed": LONDON_SUBSIDY,
                    "kind": "london", "turns_remaining": 0})
    return out


def _london_pays(world, table: Dict[str, Dict[str, Any]]) -> None:
    """A refusing paymaster funds every other refuser (§2.5) — the AI-2e
    outbid honoured (France's own standing sponsorship of the court at ≥ the
    subsidy outbids London), the war subsidy's recipient not paid twice."""
    from backend.game_logic import naval
    payer = naval.trade_dominance_nation(world)
    if not payer or (table.get(payer) or {}).get("stance") != REFUSES:
        return
    try:
        from backend.game_logic.coalition import get_british_subsidy_recipient
        war_recipient = get_british_subsidy_recipient(world)
    except Exception as exc:
        report(exc, "congress._london_pays: import backend.game_logic.coalition")
        war_recipient = None
    from backend.game_logic.instruments import standing_sponsorship_amount
    from backend.game_logic.agendas import survival_override_active
    if survival_override_active(world, payer):
        return
    # Review #24: the paymaster's own rules, generalized — its authored
    # treasury floor (the paymaster deck entry's), no gold to a court it is
    # at war with, and none to a court France has bought off (AI-2e's second
    # arm: a live compensation bargain from the summoner).
    floor = _paymaster_floor(world, payer)
    player = _player(world)
    bought = {r.get("recipient") for r in getattr(world, "compensation_bargains", []) or []
              if r.get("payer") == player}
    c = _store(world)
    paid_to = []
    for court, row in sorted(table.items()):
        if court == payer or row.get("stance") != REFUSES or court == war_recipient:
            continue
        if world.is_at_war(payer, court) or court in bought:
            continue
        if standing_sponsorship_amount(world, player, court) >= LONDON_SUBSIDY:
            continue
        gold = world.nation_gold
        if int(gold.get(payer, 0) or 0) - LONDON_SUBSIDY < floor:
            break
        gold[payer] = int(gold.get(payer, 0)) - LONDON_SUBSIDY
        gold[court] = int(gold.get(court, 0) or 0) + LONDON_SUBSIDY
        # EA-1 (October 5, 2026): on the signed "Subsidies" Net line, both
        # sides (the applied-transfer record the ledger's banner reads).
        from backend.game_logic.instruments import record_subsidy_transfer
        record_subsidy_transfer(world, payer, court, LONDON_SUBSIDY, "london")
        paid_to.append(court)
        if court not in (c.get("subsidized") or []):
            c.setdefault("subsidized", []).append(court)
            world.log_event({"type": "congress", "phase": "subsidy",
                             "nation": _player(world), "court": court,
                             "payer": payer, "amount": LONDON_SUBSIDY,
                             "message": (f"{seat(world, payer)} pays "
                                         f"{seat(world, court)} {LONDON_SUBSIDY}g a "
                                         f"turn to refuse the Congress.")})
    c["paid_this_turn"] = paid_to


def march_blocker(world, court: str) -> str:
    """What stands between a refuser's patience and war — '' when the War of
    the Congress WOULD take it once its refusals come due. The ONE predicate
    the join, the fore-warning, the table's countdown and the ledger read
    (review #4/#23/#43/#54: the countdown and the beat-2 warning had been
    derived from the refusal count alone, so a court in a truce, one we are
    allied to, or one with no coalition to join was told it would march at
    this end turn, and never did)."""
    from backend.game_logic.coalition import peace_with_target_is_fresh
    player = _player(world)
    state = str(world.get_diplomatic_state(court, player) or "PEACE")
    if state == "ARMISTICE":
        return "a truce holds it"
    if state in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
        return "our alliance holds it"
    if court in (getattr(world, "vassals", {}) or {}):
        return "it is a vassal"
    coalition = getattr(world, "active_coalition", None) or {}
    if coalition.get("target_nation") != player:
        from backend.game_logic.coalition import brewing_gate
        brewing = getattr(world, "coalition_brewing", None) or {}
        if (brewing and (brewing.get("target_nation") or player) == player):
            # RS-10: a league already brews — the row says when it declares
            # instead of "no coalition stands" while one gathers.
            from backend.display_names import plural
            if league_waits_on_paris(world):
                # SF-RR7: the hold, named — it declares on no countdown.
                return ("no coalition stands against us yet — a league brews and "
                        "waits on Paris: no league declares while the Congress sits")
            return (f"no coalition stands against us yet — a league brews and "
                    f"declares in {plural(int(brewing.get('turns_remaining', 0) or 0), 'turn')} "
                    f"(alarm {_alarm(world)} against a gate of {brewing_gate(world)})")
        return (f"no coalition stands against us to join — a league gathers "
                f"only at alarm {brewing_gate(world)} (now {_alarm(world)})")
    if court in (coalition.get("members") or []):
        return "it is already in the coalition"
    if peace_with_target_is_fresh(court, world, player):
        return "its peace with us is too fresh to break"
    cooldown = int((getattr(world, "armistice_cooldowns", {}) or {}).get(
        world._make_diplo_key(court, player), 0) or 0)
    if cooldown > 0:
        # PC-F73: the store holds a fresh peace's floor as well as a truce's
        from backend.game_logic.diplomacy import pair_cooldown_words
        _kind = pair_cooldown_words(world, court, player)["kind"]
        return (f"its peace with us is fresh ({cooldown} more turns)" if _kind == "fresh_peace"
                else f"a truce's cooldown binds it ({cooldown} more turns)")
    if not refuser_qualifies(world, court, player):
        return "it does not refuse at peace"
    return ""


def _paymaster_floor(world, payer: str) -> int:
    """The payer's authored treasury floor (its `paymaster` deck entry) —
    0 when it has none (a deckless world keeps the bare solvency check)."""
    for entry in (getattr(world, "agendas", {}) or {}).get(payer) or []:
        if entry.get("type") == "paymaster":
            return int(entry.get("treasury_floor") or 0)
    return 0


def _the_war_of_the_congress(world, table: Dict[str, Dict[str, Any]]) -> None:
    """Refusal has teeth: a court refusing at peace for WAR_AFTER_REFUSALS
    end turns, while a coalition already stands against France, joins it
    (§16.2 — player-targeted war is the coalition's). One turn earlier the
    table and the dispatch fore-warn (beat 2). With no coalition standing
    the lowered gate brews one (`coalition_gate`)."""
    c = _store(world)
    coalition = getattr(world, "active_coalition", None) or {}
    player = _player(world)
    for court, row in sorted(table.items()):
        if row.get("stance") != REFUSES or row.get("by") not in ("formula", "withdrawn"):
            continue
        turns = refusal_turns(world, court)
        if march_blocker(world, court):
            continue
        if turns >= WAR_AFTER_REFUSALS - 1 and court not in (c.get("warned") or []):
            # The fore-warning ALWAYS precedes the war by one end turn: if
            # the blocker lifts late, the warning comes then, and the war the
            # turn after — never the two on one tick.
            c.setdefault("warned", []).append(court)
            c.setdefault("warned_turn", {})[court] = _turn(world)
            world.log_event({"type": "congress", "phase": "warning",
                             "nation": player, "court": court,
                             "message": (f"{seat(world, court)} warns: one more "
                                         f"turn of refusal, and it answers the "
                                         f"Congress with cannon.")})
            continue
        if turns < WAR_AFTER_REFUSALS:
            continue
        if int((c.get("warned_turn") or {}).get(court, -1)) >= _turn(world):
            continue
        from backend.game_logic.coalition import join_coalition
        result = join_coalition(world, court)
        if result.get("success"):
            world.log_event({"type": "congress", "phase": "war",
                             "nation": player, "court": court,
                             "coalition": str(coalition.get("name") or ""),
                             "message": (f"{seat(world, court)} answers the "
                                         f"Congress with cannon.")})
            # The stored answer moves with the court, so the next tick's
            # `_take_answers` does not log the same war a second time.
            c.setdefault("answers", {}).setdefault(court, {})["by"] = "war"


def _proclaim(world, turn_ended: int, *, route: str,
              table: Optional[Dict[str, Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """THE IMPERIAL PEACE — stamped once (record_ending refuses a second),
    marked, never terminal (D7): Continue the reign / Retire."""
    from backend.game_logic import game_end
    from backend.game_logic.calendar import calendar_label
    c = _store(world)
    table = table if table is not None else {court: answer(world, court)
                                             for court in great_powers(world)}
    view = titled(world)
    courts = [{"nation": court, "display": _display(court),
               "stance": END_SCREEN_STANCE.get(row["stance"], row["stance"]),
               "by": row.get("by", "")}
              for court, row in table.items()]
    date = calendar_label(getattr(world, "start_date", ""), int(turn_ended))
    if route == "universal_monarchy":
        moniteur = (f"LE MONITEUR — Paris, {date}: No crown in Europe stands "
                    f"against the Emperor. The Universal Monarchy is proclaimed.")
    else:
        moniteur = (f"LE MONITEUR — Paris, {date}: The powers of Europe have "
                    f"signed at Paris. The Imperial Peace is proclaimed.")
    # Review #56: E1 fires without a Congress — only a SITTING Congress's
    # strip rides the card (never a dissolved one's, ending in ✗).
    strip = ([dict(s) for s in (c.get("strip") or []) if int(s.get("day", 0)) >= 1]
             if (route == "congress" or c.get("status") == SITTING) else [])
    # SF-RR7: the signing spends Europe's alarm to the watch and dismisses
    # any brewing league — the Congress's route only (E1 is a conquest, not
    # a signature: no court signed, and its alarm stays as the conquest made it).
    spent: Dict[str, Any] = {}
    if route == "congress" and not imperial_peace_signed(world):
        spent = dict(the_signing_spends(world) or {})
    detail = {
        "route": route,
        "number": int(c.get("number", 0) or 0),
        "summoned_turn": c.get("summoned_turn"),
        "courts": courts,
        "titled": int(view["count"]),
        "hold_titled": int(view["needed"]),
        "sitting": strip,
        "moniteur_line": moniteur,
    }
    if route == "congress":
        detail["alarm_spent"] = spent
        detail["bought_line"] = bought_line(world, table, spent)
    rec = game_end.record_ending(world, "victory", game_end.CAUSE_IMPERIAL_PEACE,
                                 detail=detail, turn=int(turn_ended))
    if rec is None:
        return None
    if c.get("status") == SITTING:
        c["status"] = CONCLUDED
    c["concluded_turn"] = int(turn_ended)
    c["route"] = route
    c["petition_owed"] = False
    _restate_the_bills(world)
    return rec


def _dissolve(world, turn_ended: int, table: Dict[str, Dict[str, Any]],
              reason: Dict[str, Any]) -> None:
    """§2.6: alarm +15, a 10-turn cooldown, each refuser's 10-turn grudge,
    the marshals' expectation one rung up (they were promised the peace),
    and a beat naming the courts that would not sign. Not a defeat (D8)."""
    c = _store(world)
    # Review #9: the grudge is the REFUSERS' — a court still suing asked for
    # the peace, and is named apart.
    refusers = sorted(k for k, v in table.items() if v["stance"] == REFUSES)
    sued = sorted(k for k, v in table.items() if v["stance"] == SUES)
    c.update({"status": DISSOLVED, "dissolved_turn": int(turn_ended),
              "dissolve_reason": str(reason.get("text") or ""),
              "dissolve_key": str(reason.get("key") or ""),
              "refusers": refusers, "sued_at_the_end": sued,
              "petition_owed": False})
    from backend.game_logic.coalition import add_threat
    add_threat(world, dissolve_alarm(world), "congress_dissolved")
    raised = []
    from backend.game_logic import dotation
    for marshal in sorted((getattr(world, "marshals", {}) or {}).values(),
                          key=lambda m: m.name):
        if (marshal.nation != _player(world) or marshal.strength <= 0
                or getattr(marshal, "captured_by", "")
                or getattr(marshal, "is_sovereign", False)):
            continue
        if dotation.raise_expectation(marshal, world, "congress",
                                      ignore_cooldown=True):
            raised.append(marshal.name)
    c["expectation_raised"] = raised
    _restate_the_bills(world)
    world.log_event({"type": "congress", "phase": "dissolved",
                     "nation": _player(world), "refusers": refusers,
                     "sued": sued,
                     "reason": str(reason.get("text") or ""),
                     "key": str(reason.get("key") or ""),
                     "message": ("The Congress of Paris dissolves — "
                                 + str(reason.get("text") or "the hold broke") + ".")})


# ════════════════════════════════════════════════════════════════════════
# The latches — written by the seams elsewhere, read by the tick. Each
# returns at once when no Congress sits and no treaty latch exists.
# ════════════════════════════════════════════════════════════════════════

def capital_in_our_hands(world, court: str) -> bool:
    """RS-D1: `court`'s capital is held by the Emperor or his vassal chain
    (carved clients included; an ally is NOT the bloc) — the same test the
    sue rung, GEV-1 and the title rule already make."""
    return _capital_taken(world, court)


def note_ratification(world, parties: Iterable[str], war_ending: bool,
                      beaten: Iterable[str] = (),
                      capital_kept: Iterable[str] = ()) -> Dict[str, str]:
    """A war-ending treaty the player ratified with a great power latches
    its recognition (§2.4 — "the beaten court SUES; ratifying it flips the
    court to recognizes"). Called from `game_end.note_ratification` (both
    top-level ratifiers, and — VP1-X2 — the armistice's two signed exits,
    `game_end.note_armistice_exit`).

    Only a SIGNED peace latches, and only one of two kinds (review round,
    finding #0 — the first cut latched every war-ending peace at any time,
    so the commanded arm's turn-4 peace, or a peace in which France GAVE UP
    a province, settled three of the four answers years before the summons):

    * a peace ratified WHILE the Congress sits (the sue rung's peace, or any
      peace the Emperor signs at the table's own time), or
    * the peace of a BEATEN court — one that ceded provinces to the
      Emperor's bloc in this treaty (`beaten`, computed by the caller from
      the applied cessions: Pressburg, Tilsit).

    Any other peace feeds the at-peace formula like every court's. A truce
    that RUNS OUT into peace is SIGNED (PC-R2: the dictated peace on the held
    line, or the courted peace), so it latches by the same two kinds as a
    ratifier's (VP1-X2, Pre-Deploy S14b part 1 — it bypassed this hook, and a
    dictated peace that left Vienna titled to France latched nothing where
    the bilateral peace on the same board latched `capital`); a truce that
    COLLAPSES back into war signs nothing.

    RS-D1: a third kind — `capital_kept`, the great powers whose capital the
    signed peace leaves in the Emperor's bloc (the caller reads the map after
    the clauses apply). Its latch is `kind: "capital"` naming the capital,
    and it breaks when the capital leaves the bloc (`_signed_record`). A
    peace at the table still writes `table`; a cession peace still writes
    `beaten`. Returns {court: kind} for the latches written here."""
    if not war_ending or not armed(world):
        return {}
    powers = set(great_powers(world))
    beaten_set = set(beaten or ())
    kept_set = (set(capital_kept or ()))
    now_sitting = sitting(world)
    signers = [p for p in (parties or []) if p in powers
               and (now_sitting or p in beaten_set or p in kept_set)]
    if not signers:
        return {}
    c = _store(world)
    written: Dict[str, str] = {}
    for court in signers:
        kind = ("table" if now_sitting else
                "beaten" if court in beaten_set else "capital")
        rec: Dict[str, Any] = {"turn": _turn(world), "broken": None, "kind": kind}
        if kind == "capital":
            rec["capital"] = _historic(world, court)
        c.setdefault("signed", {})[court] = rec
        written[court] = kind
        if now_sitting:
            (c.get("withdrawn") or {}).pop(court, None)
    return written


def recognition_lines(world, latched: Dict[str, str]) -> List[str]:
    """RS-D1's wording for the settlement review and the ratification
    summary: "Recognition: Austria will recognize the order at the Congress
    — Vienna stays ours by this treaty." (one line per court latched by its
    capital; the table and beaten kinds keep their own surfaces)."""
    out: List[str] = []
    for court, kind in sorted((latched or {}).items()):
        if kind != "capital":
            continue
        capital = _historic(world, court) or "its capital"
        out.append(f"Recognition: {_display(court)} will recognize the order at "
                   f"the Congress — {capital} stays ours by this treaty.")
    return out


def recognition_by_capital_preview(world, courts: Iterable[str],
                                   terms: Iterable[Dict[str, Any]] = ()) -> List[str]:
    """RS-D1 on the settlement REVIEW, before the signature: the great powers
    among `courts` whose capital stands in our hands today and which no term
    of the package hands back — each would recognize the order at the
    Congress by signing. Pure read; no lines where the Congress is not armed."""
    if not armed(world):
        return []
    try:
        from backend.game_logic.settlement_validation import _territory_term_regions
    except Exception as exc:
        report(exc, "congress.recognition_by_capital_preview: import backend.game_logic.settlement_validation")
        return []
    returned = set()
    for term in terms or []:
        if isinstance(term, dict) and term.get("type") in (
                "territory_cede", "territory", "territory_return"):
            returned.update(_territory_term_regions(term))
    latched = {}
    powers = set(great_powers(world))
    for court in sorted({str(c) for c in courts if c}):
        if court not in powers or court_gone(world, court):
            continue
        capital = _historic(world, court)
        if capital and capital not in returned and capital_in_our_hands(world, court):
            latched[court] = "capital"
    return recognition_lines(world, latched)


def note_war_entry(world, nation_a: str, nation_b: str) -> None:
    """Every entry into WAR (the ONE diplomatic-state setter): a new war
    between France and a court breaks the court's treaty latch."""
    c = getattr(world, "congress", None)
    if not isinstance(c, dict) or not c.get("signed"):
        return
    player = _player(world)
    if player not in (nation_a, nation_b):
        return
    court = nation_b if nation_a == player else nation_a
    rec = (c.get("signed") or {}).get(court)
    if isinstance(rec, dict) and not rec.get("broken"):
        rec["broken"] = {"turn": _turn(world), "reason": "a new war"}


def note_declaration(world, aggressor: str, target: str) -> None:
    """France declares war during the sitting: "the Emperor who summons the
    Congress and then draws the sword has answered for Europe" (§2.5)."""
    if aggressor != _player(world) or not sitting(world):
        return
    c = _store(world)
    if target not in c.setdefault("declared", []):
        c["declared"].append(target)


def note_joined(world, joiner: str, target: str, ally: str) -> None:
    """The Emperor enters an ally's OFFENSIVE war during the sitting (the
    alliance cascade) — the hold reads it as drawing the sword (review #15:
    it had counted only his own declarations, so joining Spain's war on
    Prussia broke nothing and the chronicle blamed Berlin's cannon)."""
    if joiner != _player(world) or not sitting(world):
        return
    c = _store(world)
    c.setdefault("joined", {}).setdefault(target, ally)


def was_titled(world, region_name: str) -> bool:
    """Read BEFORE a capture changes the controller (the kind is written
    over by the capture itself)."""
    if not sitting(world):
        return False
    from backend.game_logic import game_end
    return game_end.province_title_kind(world, region_name, _player(world)) in (
        "homeland", "treaty", "conquest")


def note_capture(world, region_name: str, old_controller: str,
                 capturing_nation: str, was_titled: bool = False) -> None:
    """A capture by force (the two capture seams — `capture_region` and the
    auto-charge bypass). Non-force transfers (a treaty cession, a VS-3
    grant, a carve, an ultimatum yield) never come here.

    * A titled province of the player's bloc taken by anyone outside it
      breaks the hold (latched — "taken and retaken the same turn still
      breaks it").
    * France taking a province from a court's bloc or of its covets flips
      that court: a treaty latch is broken; a sitting recognizer withdraws.
    """
    c = getattr(world, "congress", None)
    if not isinstance(c, dict):
        return
    player = _player(world)
    capturer_top = world._top_overlord(capturing_nation) if capturing_nation else ""
    if sitting(world) and was_titled and capturer_top != player:
        if region_name not in c.setdefault("lost", []):
            c["lost"].append(region_name)
        # Review #63: a great power that seizes a titled province of our
        # bloc — at war with a satellite while at peace with us — does not
        # go on reading "it signed our peace". It withdraws, and the
        # dissolution counts it among the courts that would not sign.
        taker = capturer_top or capturing_nation
        if taker in great_powers(world) and not court_gone(world, taker):
            why = f"it took {region_name} from our bloc by force"
            rec = (c.get("signed") or {}).get(taker)
            if isinstance(rec, dict) and not rec.get("broken"):
                rec["broken"] = {"turn": _turn(world), "reason": why}
            c.setdefault("withdrawn", {})[taker] = f"it withdrew: {why}"
            (c.get("signed_at_table") or {}).pop(taker, None)
        return
    # Review #13: only the EMPEROR's own capture breaks a court's signature
    # or withdraws it — never a satellite's autonomous war (GE-1's ruling:
    # a satellite's own war does not unsign France's treaty).
    if capturing_nation != player:
        return
    if not (c.get("signed") or sitting(world)):
        return
    from backend.game_logic.agendas import get_agenda_covets
    for court in great_powers(world):
        if court_gone(world, court):
            continue
        from_bloc = bool(old_controller) and (
            old_controller == court
            or world._top_overlord(old_controller) == court
            or old_controller in set(world.get_bloc_members(court)))
        covets = region_name in set(get_agenda_covets(court, world) or [])
        if not (from_bloc or covets):
            continue
        why = (f"we took {region_name} from its bloc by force" if from_bloc
               else f"we took {region_name}, which it covets")
        rec = (c.get("signed") or {}).get(court)
        if isinstance(rec, dict) and not rec.get("broken"):
            rec["broken"] = {"turn": _turn(world), "reason": why}
        if sitting(world) and _was_signing(world, c, court):
            c.setdefault("withdrawn", {})[court] = f"it withdrew: {why}"
            (c.get("signed_at_table") or {}).pop(court, None)


def _was_signing(world, c: Dict[str, Any], court: str) -> bool:
    """Review #14: only a court that was RECOGNIZING (or shut out) withdraws
    — never one at war or in a truce with the Emperor (winning that war is
    the design's own counterplay), and never one that had not signed ("it
    withdraws its signature" of a court that never gave one)."""
    state = str(world.get_diplomatic_state(court, _player(world)) or "PEACE")
    if state in ("WAR", "ARMISTICE"):
        return False
    stored = ((c.get("answers") or {}).get(court) or {}).get("stance")
    if stored in (RECOGNIZES, SHUT_OUT) or court in (c.get("signed_at_table") or {}):
        return True
    # A recognition won mid-turn (bought at the table) is not yet stored.
    return answer(world, court, {"ignore_treaty": True}).get("stance") == RECOGNIZES


def note_rebellion(world, vassal_name: str, lord: str,
                   defected_to: str = "") -> None:
    """A satellite lost during the sitting breaks the hold — every rebellion
    exit (`vassal.record_vassal_break`) and a DEFECTION (VS-6: bought away by
    an enemy court, through `transfer_vassal` or into hostile independence —
    measured: Britain's gold took Saxony on the sitting's sixth day and the
    hold never heard of it)."""
    if lord != _player(world) or not sitting(world):
        return
    c = _store(world)
    if vassal_name not in c.setdefault("rebellions", []):
        c["rebellions"].append(vassal_name)
    if defected_to:
        c.setdefault("defections", {})[vassal_name] = defected_to


# ════════════════════════════════════════════════════════════════════════
# The pressure readers — read by the shared systems, 0/default when no
# Congress sits.
# ════════════════════════════════════════════════════════════════════════

def refusal_weight(world, nation: str, against: Optional[str]) -> int:
    """intent._derive_weight: a refuser's want against France rises
    `refuser_weight_per_turn` for every end turn it has refused."""
    if not against:
        return 0
    if against != _player(world) or not sitting(world):
        return 0
    return _int(world, "refuser_weight_per_turn", REFUSER_WEIGHT_PER_TURN) * refusal_turns(world, nation)


def revanche_weight(world, nation: str, agenda, against: Optional[str]) -> int:
    """A refuser's Revanche (an EMERGENT design) against France hardens."""
    if not against:
        return 0
    if against != _player(world) or not sitting(world):
        return 0
    params = getattr(agenda, "params", {}) or {}
    if not params.get("emergent"):
        return 0
    return REVANCHE_WEIGHT if nation in live_refusers(world) else 0


def live_refusers(world) -> List[str]:
    """The great powers REFUSING the Congress now — the LIVE answer (review
    #18: the pressure readers had read the answers stored at the last tick,
    so a court the player turned mid-turn — the receipt said "Prussia now
    RECOGNIZES the order" — was still enrolled by the coalition turn that
    runs inside the advance, BEFORE the tick). Empty when no Congress sits."""
    if not sitting(world):
        return []
    return sorted(court for court in great_powers(world)
                  if answer(world, court)["stance"] == REFUSES)


def spared_from_coalition(world, nation: str, target: Optional[str]) -> str:
    """While the Congress sits, the pressure it puts on Europe never marches
    a great power that ANSWERS it — recognizing or shut out — or one in a
    truce with the Emperor into a new coalition (review #10/#19/#41: the
    lowered gate, and even the stock gate at the eighth turn, enrolled
    Austria while it recognized by the peace it had signed; its war broke
    the latch, un-titled its cessions and dissolved the Congress with no
    French act). Returns the reason, or '' (dormant when no Congress sits)."""
    tgt = target or _player(world)
    if tgt != _player(world) or not sitting(world):
        return ""
    if nation not in great_powers(world) or court_gone(world, nation):
        return ""
    if str(world.get_diplomatic_state(nation, tgt) or "") == "ARMISTICE":
        return "in a truce with us"
    stance = answer(world, nation)["stance"]
    if stance == RECOGNIZES:
        return "it recognizes the Congress"
    if stance == SHUT_OUT:
        return "it is shut out of the Congress"
    return ""


def coalition_gate(world, target: Optional[str] = None) -> Optional[int]:
    """The coalition's brewing gate against `target` while the Congress sits
    and two great powers refuse — None when the stock gate stands."""
    tgt = target or _player(world)
    if tgt != _player(world) or not sitting(world):
        return None
    if len(live_refusers(world)) < 2:
        return None
    return _int(world, "congress_alarm_gate", CONGRESS_ALARM_GATE)


def league_waits_on_paris(world, target: Optional[str] = None) -> str:
    """SF-RR7 (SFR-B3, ruled October 14, 2026 — "Europe waits on Paris"):
    while the Congress sits and fewer than two great powers refuse it, no
    new league declares against the summoner — a brewing league's countdown
    holds at its last turn (`coalition.process_coalition_turn` step 6), and
    the instant bar brews instead of declaring (step 7). The two-refuser
    lowered gate (`coalition_gate`) is untouched: with two refusers the
    league declares as before. Returns the reason ('' when the hold is off
    — dormant whenever no Congress sits, so `BASELINE_SERIES` and M1–M7
    cannot move). The series attribution holds it down (`--seam
    backend.game_logic.congress:league_waits_on_paris=lambda *a, **k: ""`)."""
    tgt = target or _player(world)
    if tgt != _player(world) or not sitting(world):
        return ""
    if coalition_gate(world, tgt) is not None:
        return ""
    return "Europe waits on Paris — no league declares while the Congress sits"


def hold_lifts_in(world) -> int:
    """The first end-turn tick (1 = this turn's end) at which the hold can
    lift: the tick after the sitting's last — the coalition turn runs inside
    the advance, before the Congress's own tick, so the eighth day's tick is
    still held. A brew held at its last turn declares then if the Congress
    has dissolved; a signed one has dismissed it."""
    c = record(world) or {}
    ends = int(c.get("ends_turn", _turn(world)) or _turn(world))
    return max(1, ends - _turn(world) + 2)


def the_signing_spends(world) -> Dict[str, Any]:
    """SF-RR7: the Imperial Peace's signing (`_proclaim`, the Congress's
    route) spends Europe's alarm against the summoner to the Armed Peace's
    watch (`coalition.ARMED_PEACE_WATCH`, 45 — never raising it) and
    dismisses any league brewing against her. What the peace buys is the
    great powers' signatures, not the lesser courts' grievances: the
    dismissed courts are named on the page, and nothing binds them after.
    Returns `{"alarm_from", "alarm_to", "dismissed": [courts]}`. The series
    attribution holds it down (`--seam
    backend.game_logic.congress:the_signing_spends=lambda *a, **k: {}`)."""
    from backend.game_logic import coalition as _coalition
    player = _player(world)
    before = int((getattr(world, "threat_by_target", {}) or {}).get(player, 0) or 0)
    watch = int(_coalition.ARMED_PEACE_WATCH)
    if before > watch:
        _coalition.reduce_threat(world, before - watch, "imperial_peace")
    after = int((getattr(world, "threat_by_target", {}) or {}).get(player, 0) or 0)
    dismissed: List[str] = []
    brewing = getattr(world, "coalition_brewing", None) or {}
    if brewing and (brewing.get("target_nation") or player) == player:
        dismissed = sorted(str(n) for n in (brewing.get("qualifying_nations") or []) if n)
        world.coalition_brewing = None
        from backend.notifications import COALITION_BREWING
        world.notifications.dismiss_by_type(COALITION_BREWING)
        world.log_event({"type": "coalition_brewing_cancelled",
                         "reason": "the_imperial_peace",
                         "qualifying_nations": list(dismissed)})
    return {"alarm_from": before, "alarm_to": after, "dismissed": dismissed}


def bought_line(world, table: Dict[str, Dict[str, Any]],
                spent: Optional[Dict[str, Any]]) -> str:
    """The Imperial Peace's page names what the peace buys (SFR-B3): the
    great powers' signatures, not the lesser courts' grievances — "a peace
    buys time, not immunity". Composed once, at the stamp."""
    from backend.campaign_log import and_join
    signed = [_display(k) for k, v in table.items()
              if v.get("stance") in (RECOGNIZES, SHUT_OUT)]
    spent = spent or {}
    line = (f"A peace buys time, not immunity, Sire: it bought the signatures of "
            f"{and_join(signed) if signed else 'the great powers'}")
    if int(spent.get("alarm_from", 0) or 0) > int(spent.get("alarm_to", 0) or 0):
        line += (f", and Europe's alarm spent from {int(spent['alarm_from'])} to "
                 f"{int(spent['alarm_to'])} — the Armed Peace's watch")
    line += "."
    lesser = [_display(n) for n in (spent.get("dismissed") or [])]
    if lesser:
        line += (f" The league brewing among {and_join(lesser)} is dismissed, but the "
                 f"lesser courts signed nothing and keep their grievances.")
    else:
        line += " The lesser courts signed nothing and keep their grievances."
    return line


def stamped_bought_line(world) -> str:
    """The stamped Imperial Peace's `bought_line` — "" before the signing or
    for E1 (read from the ending, never re-derived from live state)."""
    from backend.game_logic import game_end
    rec = next((r for r in game_end.endings(world)
                if r.get("cause") == game_end.CAUSE_IMPERIAL_PEACE), None)
    return str(((rec or {}).get("detail") or {}).get("bought_line") or "")


def refuser_qualifies(world, nation: str, target: Optional[str]) -> bool:
    """The coalition's Congress arm: a great power REFUSING the Congress at
    peace with France qualifies whatever its relation (a court refusing
    out of fear alone would otherwise never march). Treaty partners above
    a pact are not marched out of their alliance."""
    c = getattr(world, "congress", None)
    if not isinstance(c, dict) or c.get("status") != SITTING:
        return False
    tgt = target or _player(world)
    if tgt != _player(world) or not sitting(world):
        return False
    if nation not in great_powers(world):
        return False
    if nation in (getattr(world, "vassals", {}) or {}):
        return False
    if world.get_diplomatic_state(nation, tgt) not in (
            "PEACE", "NON_AGGRESSION", "OPEN_BORDERS"):
        return False
    return answer(world, nation)["stance"] == REFUSES


def grudge_contributions(world, budget: int,
                         turn: Optional[int] = None) -> List[Dict[str, Any]]:
    """§2.6: each court that would not sign keeps a 10-turn grudge — +1
    threat a turn each, inside the shared AGENDA_GRUDGE_CAP (the NA-6d
    budget split: this family takes what the others leave). SF7-X45:
    `turn` is the clock the window is read on (None = today)."""
    c = getattr(world, "congress", None)
    if not isinstance(c, dict) or c.get("status") != DISSOLVED:
        return []
    if c.get("dissolved_turn") is None or budget <= 0:
        return []
    now = _turn(world) if turn is None else int(turn)
    if now - int(c["dissolved_turn"]) >= GRUDGE_TURNS:
        return []
    alive = [r for r in (c.get("refusers") or []) if not court_gone(world, r)]
    amount = min(int(budget), GRUDGE_PER_REFUSER * len(alive))
    if amount <= 0:
        return []
    return [{"amount": amount, "source": "congress_grudge", "courts": alive}]


def close_on_fall(world, turn: int) -> None:
    """A terminal ending closes a sitting Congress — no alarm, cooldown or
    grudge (the Fall is the whole of the consequence), and no surface left
    reading "turn 9 of 8" or promising the Imperial Peace to a fallen
    Emperor (review #49). Called from `game_end.record_ending`."""
    c = record(world)
    if not isinstance(c, dict) or c.get("status") != SITTING:
        return
    c["status"] = ENDED
    c["ended_turn"] = int(turn)
    c["petition_owed"] = False


def _lapse_grudges(world) -> None:
    """Nothing to write — the grudge is a derived window (kept as the
    tick's no-Congress branch so the order of the reads is stated)."""
    return None


def peace_dividend(world, nation: Optional[str]) -> float:
    """×1.5 on the reward rail's rentes while the Congress sits — the
    summoner's own bill (GR5: 1.0 for every other court)."""
    if nation != _player(world) or not sitting(world):
        return 1.0
    return PEACE_DIVIDEND


def petition_stakes(world, lord: Optional[str]) -> int:
    """×2 on a client petition's loyalty stakes DURING the sitting — from its
    first day (turn summoned+1), as §2.5 rules. The bills presented AT the
    summons carry ordinary stakes: measured on the staged Pressburg board,
    five satellite asks arriving at once at ×2 (with the DP to grant only one
    of them after the summons' own 2) lapsed a fresh satellite below loyalty
    40, un-titled its homeland and broke the hold before the sitting began —
    a summons that dissolved itself. Quote == applied either way: a summons-
    turn petition is quoted and lapses on day 0."""
    if lord != _player(world) or not sitting(world):
        return 1
    if day_of_sitting(world) < 1:
        return 1
    return PETITION_STAKES


def _invalidate_intent(world) -> None:
    """The intent cache is per-turn; a summons or a tick changes a court's
    refusal count inside the turn (the formations `_agenda_cache` idiom)."""
    try:
        world._intent_cache = None
    except Exception as exc:
        report(exc, "congress._invalidate_intent: world._intent_cache")


# ════════════════════════════════════════════════════════════════════════
# The sweetener (§2.4 — "a sweetener the player attaches").
# ════════════════════════════════════════════════════════════════════════

def sweetener_refusal(world, court: str, amount: int) -> Optional[str]:
    if not armed(world):
        return "There is no Congress of Paris in this campaign."
    if not sitting(world):
        return (f"A sweetener for {_display(court)} is paid at the table — summon "
                f"the Congress first ({CABINET_HINT}).")
    if court not in great_powers(world):
        return f"{_display(court)} is not a great power — it has no seat at the Congress."
    if court_gone(world, court):
        return f"{_display(court)} is gone — it answers by construction."
    if world.is_at_war(court, _player(world)):
        return (f"We are at war with {_display(court)} — gold does not buy a "
                f"recognition in the middle of a war; beat it until it sues, or "
                f"make peace.")
    if int(amount) <= 0:
        return "Name the gold: offer a court 1000 gold for recognition."
    # Review #3/#30: gold moves only a court the FORMULA answers for. A court
    # that withdrew, that signed (by treaty or at the table), or that is shut
    # out cannot be moved — the verb refuses free, as the table says.
    row = answer(world, court)
    by = row.get("by")
    if by == "withdrawn":
        return (f"{_display(court)} withdrew from this sitting ({row.get('reason')}) "
                f"— no sweetener moves it; summon again after a dissolution.")
    if by in ("treaty", "table"):
        return f"{_display(court)} has signed — it already recognizes the order."
    if row["stance"] == SHUT_OUT:
        return (f"{_display(court)} is shut out of the Congress — the table does "
                f"not need her signature while the ports stay closed.")
    if row["stance"] == RECOGNIZES:
        return (f"{_display(court)} already recognizes the order "
                f"({row.get('score')} of {row.get('threshold')}) — its signature "
                f"is taken at this end turn; no gold is needed.")
    c = record(world) or {}
    paid = int((c.get("sweeteners") or {}).get(court, 0) or 0)
    cap = _int(world, "sweetener_cap", SWEETENER_CAP)
    per = _int(world, "sweetener_per_1000", SWEETENER_PER_1000)
    if per <= 0 or paid * per // 1000 >= cap:
        return (f"{_display(court)} already carries the most gold can buy at "
                f"this table (+{cap}).")
    if _sweetener_points(paid, sweetener_charge(world, court, amount), per, cap) <= 0:
        need = _sweetener_gold(paid, per, 1)
        return (f"{int(amount):,}g buys nothing at this table — every "
                f"{int(math.ceil(1000 / per)):,}g is one point (the next point "
                f"costs {need:,}g).")
    dp = int(getattr(world, "diplomatic_points", 0) or 0)
    if dp < SWEETENER_DP_COST:
        return (f"The sweetener is carried by an envoy — "
                f"{SWEETENER_DP_COST} diplomatic point, and {dp} remain.")
    # S14E-X157: the gold is gated against the CHEST - the lever chest the
    # price's levers quote ("the treasury holds N", `instruments.chest_of` =
    # `bond.bid_funds`), the treasury less the recurring settlement payments
    # owed - so a sweetener the lever text calls short is refused with the
    # same figure and `pay_sweetener` cannot lay what this gate refuses.
    from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
    gold, chest = chest_of(world, _player(world))
    charge = sweetener_charge(world, court, amount)
    if chest < charge:
        if chest < gold:
            return (f"The treasury holds {chest:,} gold{FREE_OF_OBLIGATIONS} — "
                    f"the sweetener is {charge:,}, {charge - chest:,} short.")
        return f"The treasury holds {gold:,}g — the sweetener asks {charge:,}g."
    return None


# A figure the player attached to money: "1000 gold", "1,500 gold", "800g",
# "1 000 gold", "2,000 ducats". Review #29: the executor had charged the
# FIRST number in the raw line, so a negated figure, a turn count or a year
# ("the treaty of 1805") was paid as gold.
_GOLD_FIGURE_RE = _re.compile(
    r"(?<![\w.])(\d{1,3}(?:[, ]\d{3})+|\d+)\s*(?:gold\b|g\b|ducats?\b|francs?\b)")
_BARE_FIGURE_RE = _re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?![\w.])")
_NOT_GOLD_BEFORE_RE = _re.compile(r"(?:\bturns?|\bturn|\bin|\bof|\bon|\byear|\bday|\bdays)\s*$")


def sweetener_amount(text: str) -> tuple:
    """(amount, refusal) read off the GUARDED line — a negated clause and a
    deferred one are blanked first (`clause_guards`, PARSE-NEG's own
    guards), then the figure attached to gold is read. A bare figure counts
    only when it is the line's one number and is neither a year (1700–1899)
    nor a count of turns ("in 2 turns"). Two different gold figures refuse,
    naming both — the table never guesses which one the Emperor meant."""
    from backend.ai.clause_guards import strip_deferred_clauses, strip_negated_clauses
    guarded, _ = strip_negated_clauses(str(text or ""))
    guarded, _ = strip_deferred_clauses(guarded)
    lowered = guarded.lower()
    figures = [int(_re.sub(r"[, ]", "", m.group(1)))
               for m in _GOLD_FIGURE_RE.finditer(lowered)]
    distinct = sorted(set(figures))
    if len(distinct) > 1:
        shown = " and ".join(f"{g:,}g" for g in distinct[:2])
        return None, (f"The line names two sums ({shown}) — one, Sire: the "
                      f"Cabinet row offers them (F1 → the court → Offer Gold "
                      f"for Recognition).")
    if distinct:
        return distinct[0], None
    bare = []
    for m in _BARE_FIGURE_RE.finditer(lowered):
        value = int(m.group(1).replace(",", ""))
        before = lowered[:m.start()]
        if _NOT_GOLD_BEFORE_RE.search(before) or 1700 <= value <= 1899:
            continue
        bare.append(value)
    if len(set(bare)) == 1:
        return bare[0], None
    return None, None


def sweetener_charge(world, court: str, amount: int) -> int:
    """What the treasury actually pays: the offer, clipped to what the table
    still counts (gold past the cap buys nothing, and is not taken)."""
    c = record(world) or {}
    paid = int((c.get("sweeteners") or {}).get(court, 0) or 0)
    cap = _int(world, "sweetener_cap", SWEETENER_CAP)
    per = max(1, _int(world, "sweetener_per_1000", SWEETENER_PER_1000))
    room_gold = max(0, int(math.ceil(cap * 1000 / per)) - paid)
    return max(0, min(int(amount), room_gold))


def sweetener_quote(world, court: str, amount: int) -> str:
    """S14E-X103 (the S14E-26 sweep): the sweetener's QUOTE, free, before the
    gold leaves — what the table will count (the charge, clipped to the cap),
    the points it moves, the diplomatic point, the chest after. Every figure is
    the one `pay_sweetener` applies (`sweetener_charge`, `_sweetener_points`)."""
    from backend.display_names import plural
    charge = sweetener_charge(world, court, amount)
    c = record(world) or {}
    paid = int((c.get("sweeteners") or {}).get(court, 0) or 0)
    cap = _int(world, "sweetener_cap", SWEETENER_CAP)
    per = max(1, _int(world, "sweetener_per_1000", SWEETENER_PER_1000))
    moved = _sweetener_points(paid, charge, per, cap)
    # S14E-X157: the chest after is the CHEST's (`instruments.chest_of`), the
    # figure the gate refuses against and the price's levers quote
    from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
    treasury, chest = chest_of(world, _player(world))
    owed = FREE_OF_OBLIGATIONS if chest < treasury else ""
    clipped = (f" Only {charge:,}g of the {int(amount):,}g offered counts at this table."
               if charge < int(amount) else "")
    return (f"Lay {charge:,} gold before {seat(world, court)}: +{moved} at the table "
            f"(every {int(math.ceil(1000 / per)):,}g is a point, up to +{cap}) and "
            f"{plural(SWEETENER_DP_COST, 'diplomatic point')}.{clipped} The treasury holds "
            f"{chest:,} gold{owed} and would hold {chest - charge:,} after; the gold is kept "
            f"whatever the court answers. Lay it? (yes / no)")


def pay_sweetener(world, court: str, amount: int) -> Dict[str, Any]:
    refusal = sweetener_refusal(world, court, amount)
    if refusal:
        return {"success": False, "message": refusal}
    charge = sweetener_charge(world, court, amount)
    player = _player(world)
    before = answer(world, court)
    c0 = record(world) or {}
    paid_before = int((c0.get("sweeteners") or {}).get(court, 0) or 0)
    world.nation_gold[player] = int(world.nation_gold.get(player, 0)) - charge
    world.nation_gold[court] = int(world.nation_gold.get(court, 0) or 0) + charge
    try:
        world.record_gold_spent(player, charge)
    except Exception as exc:
        report(exc, "congress.pay_sweetener: world.record_gold_spent")
    c = _store(world)
    c.setdefault("sweeteners", {})[court] = int(
        (c.get("sweeteners") or {}).get(court, 0) or 0) + charge
    after = answer(world, court)
    per = _int(world, "sweetener_per_1000", SWEETENER_PER_1000)
    cap = _int(world, "sweetener_cap", SWEETENER_CAP)
    moved = _sweetener_points(paid_before, charge, per, cap)
    world.log_event({"type": "congress", "phase": "sweetener",
                     "nation": player, "court": court, "amount": int(charge),
                     "stance": after["stance"],
                     "message": (f"{charge:,}g laid before "
                                 f"{seat(world, court)} at the Congress.")})
    turned = before["stance"] != RECOGNIZES and after["stance"] == RECOGNIZES
    if turned:
        tail = f" {_display(court)} now RECOGNIZES the order."
    elif after.get("score") is not None and after.get("by") == "formula":
        tail = (f" {_display(court)} still {after['stance']} ({after.get('score')} of "
                f"{after.get('threshold')}).")
    else:
        tail = f" {_display(court)} still {after['stance']}."
    clipped = (f" (Only {charge:,}g of the {int(amount):,}g offered counts at "
               f"this table.)" if charge < int(amount) else "")
    return {"success": True, "charge": charge, "points": int(moved),
            "message": (f"{charge:,}g is laid before {seat(world, court)} "
                        f"(+{moved}).{clipped}{tail}"),
            "stance": after["stance"]}


# ════════════════════════════════════════════════════════════════════════
# The surfaces — ONE payload, ONE line.
# ════════════════════════════════════════════════════════════════════════

def phase(world) -> str:
    """'sitting' / 'cooldown' / 'concluded' / 'ended' / 'gate' ('' when
    unarmed). 'ended': a Fall closed the campaign — no surface says a
    Congress sits or may be summoned (review #49)."""
    if not armed(world):
        return ""
    if imperial_peace_signed(world):
        return "concluded"
    from backend.game_logic import game_end
    if game_end.terminal_ending(world) is not None:
        return "ended"
    c = record(world) or {}
    if c.get("status") == SITTING:
        return "sitting"
    if cooldown_left(world) > 0:
        return "cooldown"
    return "gate"


def _grouped_stances(world, table: Dict[str, Dict[str, Any]]) -> str:
    """"Austria REFUSES (Savoy) · Britain SHUT OUT · Prussia, Russia
    RECOGNIZE" — one group per stance, REFUSES/SUES named with their cause."""
    parts: List[str] = []
    order = [REFUSES, SUES, SHUT_OUT, RECOGNIZES, GONE]
    for stance in order:
        courts = [c for c in great_powers(world) if (table.get(c) or {}).get("stance") == stance]
        if not courts:
            continue
        if stance in (REFUSES, SUES):
            for court in courts:
                row = table[court]
                cause = _short_cause(row)
                parts.append(f"{_display(court)} {stance}" + (f" ({cause})" if cause else ""))
            continue
        names = ", ".join(_display(c) for c in courts)
        verb = stance
        if stance == RECOGNIZES and len(courts) > 1:
            verb = "RECOGNIZE"
        parts.append(f"{names} {verb}")
    return " · ".join(parts)


def _short_cause(row: Dict[str, Any]) -> str:
    if row.get("by") == "war":
        return "at war" if row.get("stance") == REFUSES else "beaten"
    if row.get("by") == "withdrawn":
        # Review #47: never a formula term for a court no lever can turn.
        m = _re.search(r"took (.+?)(?: from | which|,|$)", str(row.get("reason") or ""))
        return f"withdrew: {m.group(1)}" if m else "withdrew"
    for comp in sorted(row.get("components") or [], key=lambda c: c["value"]):
        if comp["key"] == "design" and comp["value"] < 0:
            design = (row.get("components") and comp.get("label")) or ""
            inside = design[design.find("(") + 1:design.rfind(")")] if "(" in design else ""
            return inside or "its design"
        if comp["value"] < 0 and comp["key"] != "jitter":
            return comp["label"]
    return ""


def held_labels(world, held) -> List[str]:
    """S14E-X63 / S14E-X119: each held, unsettled province as the clock names it
    — "Munster — on the road to Ireland" where a begun carve settles it, the
    bare name everywhere else (every board with no road begun reads as it
    did). ONE builder: the gate line and the payload's `held_unsettled` (the
    Territories tab's fallback list) both read it."""
    held = list(held or [])
    if not held:
        return []
    from backend.game_logic.formations import road_clause_for, road_notes
    roads = road_notes(world)
    out = []
    for name in held:
        clause = road_clause_for(world, name, roads)
        out.append(f"{name} — {clause}" if clause else name)
    return out


def state_line(world) -> Optional[str]:
    """The clock in ONE line — the war room, the Territories tab, the
    end-turn banner and the R screen read it (ENDGAME_PLAN §2.5/§4)."""
    ph = phase(world)
    if ph in ("", "concluded", "ended"):
        return None
    view = titled(world)
    have, need = view["count"], view["needed"]
    c = record(world) or {}
    if ph == "sitting":
        total = congress_turns(world)
        day = day_of_sitting(world)
        table = {court: answer(world, court) for court in great_powers(world)}
        head = (f"THE CONGRESS SITS — turn {day} of {total}" if day >= 1 else
                f"THE CONGRESS SITS — the powers gather; the sitting opens at "
                f"this end turn ({total} turns)")
        return f"{head} · {titled_tally(have, need)} · {_grouped_stances(world, table)}"
    if ph == "cooldown":
        from backend.display_names import plural
        left = cooldown_left(world)
        again = int(c.get("dissolved_turn", 0)) + cooldown_turns(world)
        # SF-END-1 (Sept 29, 2026): the cooldown line carries the cause for
        # the whole cooldown — a reader who missed the morning it fell still
        # learns why ("the titled provinces fell short (43 of 45) — Moravia,
        # Carniola, Bohemia and Vienna taken by force").
        from backend.campaign_log import congress_dissolve_reason
        cause = congress_dissolve_reason(str(c.get("dissolve_key") or ""),
                                         str(c.get("dissolve_reason") or ""))
        cause_clause = f" — {cause}" if c.get("dissolve_key") and cause else ""
        return (f"THE CONGRESS OF PARIS — dissolved on turn {c.get('dissolved_turn')}"
                f"{cause_clause}; "
                f"it may be summoned again on turn {again} ({plural(left, 'turn')} "
                f"{'remains' if left == 1 else 'remain'}) · {titled_tally(have, need)}")
    held = view["held"]
    if have < need:
        tail = ""
        if held:
            # S14E-X63: a held province on a begun carve says so — the clock
            # that names Munster unsettled now says the Ireland carve settles
            # it ("Munster — on the road to Ireland"). Nothing is added where
            # no road is begun (every other board's line is byte-identical).
            names = held_labels(world, held[:3])
            shown = ", ".join(names) + (" …" if len(held) > 3 else "")
            tail = f" ({len(held)} held, unsettled: {shown})"
        return f"THE CONGRESS OF PARIS — {titled_tally(have, need)}{tail} · {CABINET_HINT}"
    blocker = next((t for t in gate_terms(world)
                    if not t["met"] and t["key"] not in ("admin", "dp")), None)
    if blocker is not None:
        # Review #52: the BREACH, never the condition ("· the Emperor free"
        # had read as true while he sat in a cell).
        return (f"THE CONGRESS OF PARIS — {titled_tally(have, need)} · "
                f"{blocker.get('breach') or blocker['text']}")
    line = (f"THE CONGRESS OF PARIS — {titled_tally(have, need)} · the powers may be "
            f"summoned — {CABINET_HINT}")
    # RS-10: the gate line teaches what the summons does to the league.
    warning = league_warning(world)
    if warning:
        line += f" · {warning}"
    return line


def clock_severity(world) -> str:
    ph = phase(world)
    if ph == "sitting":
        total = congress_turns(world)
        left = total - day_of_sitting(world)
        table = {court: answer(world, court) for court in great_powers(world)}
        unsigned = any(row["stance"] not in SATISFIED for row in table.values())
        return "critical" if (unsigned and left <= 2) else "warning"
    if ph == "cooldown":
        return "paused"
    return "gate"


def clock_payload(world) -> Optional[Dict[str, Any]]:
    """{line, severity, phase} — the sibling of `fall.clock_lines` every
    clock surface reads. None where the rules are not armed or after the
    Imperial Peace."""
    line = state_line(world)
    if not line:
        return None
    payload = {"line": line, "severity": clock_severity(world), "phase": phase(world)}
    if payload["phase"] == "gate":
        # SR-1c: each held province's road to title, for the Territories tab.
        from backend.game_logic import game_end as _ge
        payload["held_roads"] = _ge.title_roads(world, _player(world))
    return payload


def _titled_means(world) -> str:
    """The desk's one sentence for what a titled province is (`today.titled_means`;
    imported here, since `today` reads this module)."""
    try:
        from backend.game_logic import today
        return today.titled_means(world)
    except Exception as exc:
        report(exc, "congress._titled_means: today.titled_means")
        return ""


def build_congress_payload(world) -> Optional[Dict[str, Any]]:
    """The table — the CONGRESS ledger tab, `GET /congress`, the wizard row,
    the war room and the Moniteur column all read THIS (ints only, GR2)."""
    if not armed(world):
        return None
    ph = phase(world)
    view = titled(world)
    c = record(world) or {}
    courts = []
    concluded = _concluded_courts(world) if ph == "concluded" else None
    for court in great_powers(world):
        if concluded is not None:
            # Review #55: after the Imperial Peace the table is the ENDING's
            # own — SIGNED / SHUT OUT / GONE as stamped — never a live
            # re-read (the sweetener counts only while it sits, so a court
            # that signed with gold read REFUSES again the moment it was
            # stamped, with a price no Congress can ever take).
            courts.append(concluded.get(court) or {
                "nation": court, "display": _display(court),
                "seat": seat(world, court), "stance": GONE, "by": "",
                "reason": "", "price": "", "levers": [], "score": None,
                "threshold": int(recognition_threshold(world))})
            continue
        row = answer(world, court)
        pr = price(world, court, row)
        entry = {
            "nation": court,
            "display": _display(court),
            "seat": seat(world, court),
            "stance": row["stance"],
            "by": row.get("by", ""),
            "reason": row.get("reason", ""),
            "price": pr.get("text", ""),
            "levers": [{k: (int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                        for k, v in lv.items() if k in ("key", "text", "value", "gold", "command")}
                       for lv in pr.get("levers") or []],
            # A withdrawn court's reckoning is no road back (review #30) —
            # only the formula's score is shown.
            "score": (int(row["score"]) if row.get("score") is not None
                      and row.get("by") == "formula" else None),
            "threshold": int(row.get("threshold") or recognition_threshold(world)),
        }
        if ph == "sitting" and row["stance"] == REFUSES and row.get("by") in ("formula", "withdrawn"):
            entry["refusing_turns"] = int(refusal_turns(world, court))
            blocker = march_blocker(world, court)
            if blocker:
                entry["march_blocker"] = blocker
            else:
                entry["war_in"] = int(war_in(world, court))
        courts.append(entry)
    terms = gate_terms(world)
    payload: Dict[str, Any] = {
        "armed": True,
        "phase": ph,
        "sitting": ph == "sitting",
        "number": int(c.get("number", 0) or 0),
        "titled": int(view["count"]),
        "titled_needed": int(view["needed"]),
        # S14E-X119: each name carries the carve that settles it ("Munster — on
        # the road to Ireland"); the ledger's fallback list prints them as is.
        "held_unsettled": held_labels(world, view["held"]),
        # SR-1c: the road each held province has to title, and the alarm's.
        "held_roads": [dict(r) for r in _title_roads(world)],
        "alarm_road": alarm_road(world),
        "state_line": state_line(world) or "",
        "severity": clock_severity(world),
        "courts": courts,
        "gate_terms": [{"text": t["text"], "met": bool(t["met"])} for t in terms],
        "available": all(t["met"] for t in terms),
        "unavailable_reason": _unavailable_reason(terms),
        "cost_text": summons_cost_text(world),
        "command": SUMMON_COMMAND,
        "cooldown_left": int(cooldown_left(world)),
        "turns": int(congress_turns(world)),
        # IC3-N1 (row FR, Session FR-1): what a titled province is, in the desk's
        # own sentence — the pages print it before they use the word.
        "titled_means": _titled_means(world),
    }
    if ph == "sitting":
        payload.update({
            "summoned_turn": int(c.get("summoned_turn", 0)),
            "ends_turn": int(c.get("ends_turn", 0)),
            "day": int(day_of_sitting(world)),
            "turns_left": int(max(0, congress_turns(world) - day_of_sitting(world))),
            "hold": [{"text": h["text"], "met": bool(h["met"])} for h in hold_conditions(world)],
            "strip": [dict(s) for s in (c.get("strip") or [])],
        })
    if ph == "cooldown":
        # Review #53: the tab says what BROKE (the chronicle's one sentence),
        # never the hold condition's own words ("Paris held").
        from backend.campaign_log import congress_dissolve_reason
        payload["dissolve_reason"] = congress_dissolve_reason(
            c.get("dissolve_key"), c.get("dissolve_reason"))
        payload["refusers"] = list(c.get("refusers") or [])
    return payload


def _title_roads(world) -> List[Dict[str, Any]]:
    from backend.game_logic import game_end as _ge
    return _ge.title_roads(world, _player(world))


def _concluded_courts(world) -> Dict[str, Dict[str, Any]]:
    from backend.game_logic import game_end
    rec = next((e for e in game_end.endings(world)
                if e.get("cause") == game_end.CAUSE_IMPERIAL_PEACE), None)
    detail = (rec or {}).get("detail") or {}
    stance_of = {v: k for k, v in END_SCREEN_STANCE.items()}
    out: Dict[str, Dict[str, Any]] = {}
    for x in detail.get("courts") or []:
        court = str(x.get("nation") or "")
        if not court:
            continue
        shown = str(x.get("stance") or "")
        out[court] = {"nation": court, "display": _display(court),
                      "seat": seat(world, court),
                      "stance": stance_of.get(shown, shown), "signed": shown,
                      "by": str(x.get("by") or ""),
                      "reason": ("it signed the Imperial Peace" if shown == "SIGNED"
                                 else "shut out of the Continent" if shown == "SHUT OUT"
                                 else "gone"),
                      "price": "", "levers": [], "score": None,
                      "threshold": int(recognition_threshold(world))}
    return out


def _unavailable_reason(terms: List[Dict[str, Any]]) -> str:
    """Review #60: a TERMINAL term (the Imperial Peace signed, a Congress
    already sitting, no great power left) outranks a missing administrative
    action — "no action remains this turn" implied a summons next turn that
    could never come."""
    for key in ("fallen", "signed", "sitting", "monarchy"):
        term = next((t for t in terms if t["key"] == key and not t["met"]), None)
        if term is not None:
            return str(term.get("refusal") or "")
    return next((str(t.get("refusal", "")) for t in terms if not t["met"]), "")


def war_in(world, court: str) -> int:
    """End turns until the War of the Congress takes `court` at the earliest
    (the warning always comes one end turn before the war). Read only when
    `march_blocker` is empty."""
    turns = refusal_turns(world, court)
    c = record(world) or {}
    if court in (c.get("warned") or []):
        return max(1, WAR_AFTER_REFUSALS - turns)
    return max(1, WAR_AFTER_REFUSALS - 1 - turns) + 1


def rente_surcharge(world) -> int:
    """What the peace dividend adds to the summoner's standing rente bill a
    turn (review #38: the summons was priced at 2 DP + 1 action while it also
    raised every rente on the books by half, from its own end turn)."""
    from backend.game_logic import dotation
    if not dotation.is_dotation_world(world):
        return 0
    player = _player(world)
    extra = 0
    for m in (getattr(world, "marshals", {}) or {}).values():
        if m.nation != player or getattr(m, "captured_by", ""):
            continue
        face = int(getattr(m, "pension", 0) or 0)
        if face <= 0:
            continue
        extra += (int(math.ceil(dotation.RENTE_PREMIUM * PEACE_DIVIDEND * face))
                  - int(math.ceil(dotation.RENTE_PREMIUM * face)))
    return int(extra)


def summons_cost_text(world) -> str:
    text = f"{SUMMON_DP_COST} diplomatic points + 1 administrative action"
    extra = rente_surcharge(world)
    if extra > 0:
        text += (f"; and while it sits, from this end turn, your rentes cost "
                 f"×{PEACE_DIVIDEND:g} (+{extra:,}g a turn)")
    return text


def gazette_rows(world) -> List[str]:
    """The Congress column's table: one line per court in the paper's voice."""
    if not sitting(world):
        return []
    lines: List[str] = []
    for court in great_powers(world):
        row = answer(world, court)
        s = row["stance"]
        where = seat(world, court)
        if s == RECOGNIZES:
            lines.append(f"{where} has signed.")
        elif s == SHUT_OUT:
            lines.append(f"{where} is shut out — the ports of the Continent are closed to her.")
        elif s == GONE:
            continue
        elif s == SUES:
            lines.append(f"{where} sues for peace.")
        else:
            lines.append(f"{where} refuses — {row.get('reason') or 'it will not sign'}.")
    return lines


def summary_block(detail: Dict[str, Any]) -> Dict[str, Any]:
    """The end screen's Congress block, built from the ending's own detail —
    never from live state (the summary is persisted at the stamp)."""
    detail = detail or {}
    return {
        "route": str(detail.get("route") or "congress"),
        "number": int(detail.get("number") or 0),
        "courts": [dict(x) for x in (detail.get("courts") or [])],
        "titled": int(detail.get("titled") or 0),
        "hold_titled": int(detail.get("hold_titled") or 0),
        # UXR3-F11: the end screen prints this line (never "50 of 45").
        "titled_line": (titled_summary_line(int(detail.get("titled") or 0),
                                            int(detail.get("hold_titled") or 0))
                        if int(detail.get("hold_titled") or 0) > 0 else ""),
        "sitting": [dict(x) for x in (detail.get("sitting") or [])],
        "moniteur_line": str(detail.get("moniteur_line") or ""),
        "bought_line": str(detail.get("bought_line") or ""),
    }


def counsel(world) -> Optional[Dict[str, Any]]:
    """Talleyrand's rung while the Congress sits: the biggest blocker and
    its price (the refuser with the largest gap; a war refuser outranks)."""
    if not sitting(world):
        return None
    worst = None
    for court in great_powers(world):
        row = answer(world, court)
        if row["stance"] in SATISFIED:
            continue
        pr = price(world, court, row)
        weight = (1000 if row.get("by") == "war" else 0) + int(pr.get("gap", 0) or 0)
        if worst is None or weight > worst[0]:
            worst = (weight, court, row, pr)
    if worst is None:
        return None
    _, court, row, pr = worst
    return {"court": court, "stance": row["stance"], "reason": row.get("reason", ""),
            "price": pr.get("text", "")}
