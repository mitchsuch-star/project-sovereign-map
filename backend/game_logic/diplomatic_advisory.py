"""
Diplomatic Advisory System — Phase 8 Session 4

Handles Talleyrand's strategic advisory conversations: threat assessment,
nation analysis, action recommendations, and diplomatic overview.

All functions are pure/deterministic — no LLM calls. Works identically
in mock mode. Advisory dialogues cost 0 DP and are non-blocking.

Entry points:
  - detect_advisory_type() → keyword match to advisory subtype
  - generate_advisory() → builds pending_diplomatic_dialogue dict (type="advisory")
"""

from typing import Dict, List, Optional

from backend.game_logic.diplomacy import get_war_score_for, live_war_score_for
from backend.game_logic.diplomatic_dialogue import (
    get_known_nations,
)
from backend.nation_config import get_player_nation

# ═══════ ADVISORY KEYWORD MAP ═══════
# Longest-first matching prevents "what" from shadowing "what about"

ADVISORY_KEYWORDS = {
    "what about": "assess_nation",
    "what should": "recommend_action",
    "who is": "compare_threats",
    "should i": "recommend_action",
    "what happens if": "predict_outcome",
    "what if": "predict_outcome",
    "bigger threat": "compare_threats",
    "focus on": "recommend_priority",
    "can we": "feasibility",
    "how do we": "recommend_action",
    # W6-9 (EXP-D1): the strategic assessment verb — the war room.
    # Longest-first sorting lets the specific phrases beat bare "assess";
    # "how do we stand" outranks "how do we" the same way.
    "what does europe intend": "assess_situation",
    "assess our situation": "assess_situation",
    "assess the situation": "assess_situation",
    "strategic assessment": "assess_situation",
    "where do we stand": "assess_situation",
    "how do we stand": "assess_situation",
    "situation report": "assess_situation",
    "state of europe": "assess_situation",
    "our situation": "assess_situation",
    "assess": "assess_situation",
}

# Sorted by key length descending so longer phrases match first
_SORTED_KEYWORDS = sorted(ADVISORY_KEYWORDS.items(), key=lambda kv: -len(kv[0]))

# Diplomat personality descriptors (for Talleyrand's commentary)
_DIPLOMAT_DESCRIPTORS = {
    "hawk": "bellicose",
    "schemer": "calculating",
    "dove": "conciliatory",
    "loyalist": "steadfast",
}

# State display names — single source in display_names.py (R7)
from backend.display_names import STATE_NARRATIVE_DISPLAY as _STATE_DISPLAY

# IQ-2 (Sept 14, 2026) flip levers — the GENERAL fixes this row found in the
# war room. The collapse arms need none of their own: they read
# `collapse.get_collapse_state`, which the collapse lever already gates.
#
# `_compare_threats` read the player's OWN army through `_get_fogged_strength`
# — a fog helper for foreign courts, which returns a 30,000-man "mid-range
# assumption" for a nation with no strength-positive marshal. Measured: a
# France with no corps standing was weighed as 30,000 men here while
# `_get_military_advantage`, on the same screen, read her true 0. Our own
# army is never fogged (R5 governs the enemy). False = the fogged read.
# Counsel rung 3 hard-coded "1 DP + 200 gold; +10 loyalty." while
# `invest_in_vassal` multiplies the gain by `get_authority_lever_multiplier`
# — measured +4 in a grip spiral, the exact case in which the counsel fires
# (a vassal drifting toward revolt). The description is now priced by
# `diplomatic_ledger.invest_terms`, the reader the Vassals tab's chips use.
# False = the hard-coded description.
# `_recommend_action`'s balanced-war arm counselled "the Tilsit model — win
# one more engagement, then propose generous peace" to a France with no army
# in the field (`war_council.get_free_strength` 0). A battle that cannot be
# fought is not counsel. False = the Tilsit counsel on every balanced war.


# ═══════════════════════════════════════════════════════
# PUBLIC API
# ═══════════════════════════════════════════════════════

def detect_advisory_type(text: str) -> Optional[str]:
    """Detect advisory subtype from player text via keyword matching.

    Returns one of: assess_nation, recommend_action, compare_threats,
    predict_outcome, recommend_priority, feasibility — or None if no match.
    """
    text_lower = text.lower().strip()
    for keyword, subtype in _SORTED_KEYWORDS:
        if keyword in text_lower:
            # "can we" / feasibility is handled by the feasibility system, not here
            if subtype == "feasibility":
                return None
            return subtype
    return None


def generate_advisory(
    target_nation: Optional[str],
    advisory_type: str,
    world,
) -> Dict:
    """Build an advisory dialogue dict for pending_diplomatic_dialogue.

    Args:
        target_nation: Specific nation being asked about, or None for overview.
        advisory_type: One of the subtypes from detect_advisory_type().
        world: WorldState instance.

    Returns:
        Dict suitable for world.pending_diplomatic_dialogue (type="advisory").
    """
    if advisory_type == "assess_situation":
        # W6-9: "assess Austria" is a nation question, not the war room —
        # a named target downgrades to the nation assessment.
        if target_nation:
            return _assess_nation(target_nation, world)
        return _assess_situation(world)
    elif advisory_type == "compare_threats":
        return _compare_threats(world)
    elif advisory_type == "assess_nation" and target_nation:
        return _assess_nation(target_nation, world)
    elif advisory_type == "recommend_action":
        if target_nation:
            return _recommend_action(target_nation, world)
        return _recommend_action_overview(world)
    elif advisory_type == "recommend_priority":
        return _compare_threats(world)
    elif advisory_type == "predict_outcome" and target_nation:
        return _assess_nation(target_nation, world)
    else:
        # Fallback: general overview
        return _diplomatic_overview(world)


# ═══════════════════════════════════════════════════════
# W6-9 (EXP-D1) — THE WAR ROOM: "assess our situation"
# ═══════════════════════════════════════════════════════

def _war_trajectory_phrase(score: int, trend: str) -> str:
    """Deterministic prose for a war score + trend (composition only)."""
    if score >= 20:
        base = "goes well"
    elif score >= 5:
        base = "favors us"
    elif score > -5:
        base = "hangs in the balance"
    elif score > -20:
        base = "turns against us"
    else:
        base = "goes badly"
    suffix = {"rising": ", and improving", "falling": ", and worsening"}
    return base + suffix.get(trend, "")


def _weakest_ally(world, player: str) -> Optional[str]:
    """The player's lowest-relation alliance partner (None if unallied)."""
    best = None
    for key, state in world.diplomatic_states.items():
        if state not in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
            continue
        a, b = key.split("|", 1)
        if player not in (a, b):
            continue
        other = b if a == player else a
        rel = int(world.nation_relations.get(key, 0))
        if best is None or rel < best[1]:
            best = (other, rel)
    return best[0] if best else None


def _shore_up_counsel(world, player: str, ally: str) -> Dict:
    """S14G-X34 (Pre-Deploy S14h part 1, October 26, 2026): the counsel to
    steady the weakest ally against a coalition bearing down, rung 2.

    Was: `kind: "open_proposal"` at the ally, "Shore up Spain" - which landed on
    the generic proposal menu for a court we ALREADY ALLY with, where "Propose
    alliance" and "Non-aggression pact" are shut ("We already have Alliance...")
    and only Vassalage stands open: a counsel that led to a menu of shut doors.
    The instrument that shores up an ally is the Cabinet's mission to her court -
    Reassure Ally in a full alliance, Improve Relations in a defensive one - and
    the counsel reads it from the ONE lever (`diplomacy.slide_lever`, the gates
    the Cabinet's mission rows read: transit, a live mission, DP):

    * the lever is OPEN: `kind: "start_mission"`, whose option is the
      mission-confirm's own `start_mission` action on the same stage (so it
      runs the Cabinet's executor, GR5), the tooltip naming its price - the
      relation it pays a turn and the DP a turn, against the DP held;
    * the lever is SHUT (Talleyrand is at another court or on the road, or the
      DP is short): `kind: "counsel_only"` - the sentence says what stands in
      the way and offers no door (the lever's shut reasons in one place). The
      rung still speaks: it is the coalition's warning.

    Player-only (the advisory is the player's read; no AI road walks it)."""
    from backend.game_logic.diplomacy import slide_lever
    from backend.game_logic.formations import formed_display_name
    name = formed_display_name(world, ally)
    lever = slide_lever(world, ally, str(world.get_diplomatic_state(player, ally) or ""))
    label, kind = lever["label"], lever["kind"]
    lead = (f"the coalition means to fight — steady {name}, our least certain "
            f"friend, before they test him.")
    dp_have = int(getattr(world, "diplomatic_points", 0) or 0)
    if kind == "open":
        price = (f"{int(lever['effect']):+d} relations a turn for "
                 f"{int(lever['cost'])} DP a turn")
        return {
            "kind": "start_mission",
            "mission_type": lever["mission"],
            "target_nation": ally,
            "label": f"{label} ({name})",
            "description": (f"Send Talleyrand to {name}: {price} "
                            f"(you have {dp_have} DP)."),
            "text": f"{lead} {label}: {price}.",
        }
    if kind == "here":
        shut = f"Talleyrand is already at {name}'s court — leave him there."
    elif kind == "transit":
        shut = f"{label} opens when Talleyrand is home from the proposal he carries."
    elif kind == "busy":
        shut = (f"{label} waits on his errand — recall Talleyrand from "
                f"{lever['away_name']} first (the Cabinet's Recall is free).")
        # S14G-X130 (Pre-Deploy S14h part 2, October 26, 2026): the war room's
        # sentence named the remedy and not the trade (S14G-28 priced it on the
        # Cabinet's counsel - `_slide_counsel` - and left this sibling bare):
        # "recalling forfeits Austria's remaining courtship (+8 a turn, 9
        # turns); left alone it slides 1 a turn and the alliance lapses in
        # about 31 turns". The lever carries the trade (`diplomacy.slot_trade`,
        # the one builder); the unnamed clock - the lead has said who.
        trade = ((lever.get("trade") or {}).get("line_short") or "")
        if trade:
            shut += f" {trade}"
    elif kind == "amends":
        shut = (f"{lever['amends_name']} is open in the Cabinet; {label} is shut "
                f"for now.")
    else:
        shut = f"{label} needs {int(lever['cost'])} DP, and you have {dp_have}."
    return {
        "kind": "counsel_only",
        "target_nation": ally,
        "label": "",
        "description": "",
        "text": f"{lead} {shut}",
    }


def _recent_vassal_reason(world, vassal_name: str) -> str:
    """The most recent vassal_loyalty event's cause line (W6-3 `reason`),
    from the bounded recent event-log window (GR8-safe, W6-3 precedent)."""
    window_start = world.current_turn - 5
    reason = ""
    for event in world.event_log:
        if event.get("turn", 0) < window_start:
            continue
        if (event.get("type") == "vassal_loyalty"
                and event.get("vassal") == vassal_name
                and event.get("reason")):
            reason = event["reason"]
    return reason


# WO slice 5 review (August 22, 2026). Flip to False to fall back on the
# pre-review proxy ordering — |pair score| ascending, "the deadest war
# first". It is a FLAG, not a restore: the candidate list itself is now
# per-court on both arms. Kept because the ranking rule is the one thing in
# this rung a reader might want to reverse in one line.

# The scorer's own verdict, said out loud. Keyed on `calculate_acceptance`'s
# OWN outcome string rather than a second copy of its 50/30 thresholds —
# this rung exists because a counsel and an executor kept two copies of one
# rule.
# Every clause names the PLAIN peace it was scored on, and the ACCEPT arm
# warns that the Cabinet's own draft is harsher. Measured, and the reason
# the scoping is not optional: a bare peace with Russia scored ACCEPT 54 on
# a board where `generate_suggested_terms` for the same court and type
# scored COUNTER_OFFER 48 (Talleyrand adds a ~120g/turn demand). A war room
# promising "they would sign" would be contradicted by the Cabinet on the
# next click — the CA9 shape this row exists to kill. Scoring the suggested
# package instead is not the fix either: that pipeline jitters gold ±20%
# PER CALL (`diplomacy.py:11406`), so it disagrees with itself.
_PEACE_PROSPECT_CLAUSE = {
    "ACCEPT": ("Their court would sign a plain peace today — Talleyrand's "
               "own draft will ask for more"),
    "COUNTER_OFFER": ("Their court would haggle over a plain peace rather "
                      "than refuse it"),
    "REJECT": ("Their court will not sign even a plain peace yet — but the "
               "table is the only ground left"),
}


def _peace_prospect(world, player: str, opponent: str) -> Dict:
    """What the game's own scorer says a bare peace with this court meets.

    Pure and cheap (~0.26 ms measured; the advisory's own
    `test_the_advisory_writes_nothing` pin covers this path end to end), and
    this is a player-command-only surface — see `generate_advisory`.
    """
    from backend.game_logic.diplomacy import calculate_acceptance
    return calculate_acceptance({
        "type": "peace",
        "proposer_nation": player,
        "target_nation": opponent,
        "sweeteners": [],
        "demands": [],
        "clauses": [],
    }, world) or {}


def _settlement_candidates(world, player: str,
                           war_rows: List[Dict]) -> List[Dict]:
    """Every court the player could seek terms with now — best first.

    WO slice 5 built this as `_mutually_exhausted_courts`, covering only the
    stalemate half, and rung 1's losing arm went on returning FIRST off the
    collapsed row. The review measured what that left standing: on 7 of 13
    snapshots across three seeds (17 of 41 in the review fleet's wider
    sweep) the war room named a court whose plain peace the game's own
    scorer REFUSED at 21–28, while a mutually exhausted court **inside the
    same collapsed row** would have signed at 64–69 and this helper already
    knew its name.

    Both kinds of candidate are now collected into ONE ranked list:

    * the LOSING row's leader — the pre-review qualification, deliberately
      unchanged, because widening it per court was measured to pre-empt the
      NA-1 design counsel over a trivial −5 pair;
    * every court whose pair `settlement_third_party.
      pair_is_mutually_exhausted` says has gone still (the AI's own
      predicate — never re-implemented here).

    Ranked: an open terms route first (the game's own honest-availability
    field says that door is already open), then what the scorer says a bare
    peace would meet, then losing before stuck (a war going badly is the
    more urgent ask), then |pair score|, then name for a total order.

    **This reverses slice 5's recorded "Losing still outranks stuck".** It
    is a conscious flip with the measurement above as its reason: urgency is
    worth nothing when the urgent court refuses. And ordering the stuck set
    by |pair score| was measured to agree with the scorer on all 12 boards
    it was tested on and to be reachably wrong off them (two stuck courts at
    ±7 decided by the alphabet), so the proxy is replaced by the quantity it
    was proxying for.

    Age comes from `world.war_start_turns` — the pair's own clock, which is
    also what `build_active_wars` measures a BILATERAL row's `duration`
    from (a collapsed row takes the max across fronts, so the two surfaces
    can legitimately print different numbers for one war). A pair with no
    recorded start is skipped rather than treated as ancient — which is also
    what keeps an armistice out of this list, since `set_diplomatic_state`
    pops the key on any WAR exit.
    """
    from backend.game_logic.diplomacy import get_war_score_for
    from backend.game_logic.settlement_third_party import (
        pair_is_mutually_exhausted,
    )
    starts = getattr(world, "war_start_turns", {}) or {}
    found: Dict[str, Dict] = {}

    def _add(row, opponent, *, row_losing=False, stuck=False):
        # Only the STUCK arm needs the pair's clock (the predicate's age gate
        # and the copy's "{age} turns of it"). The losing arm never had one
        # and must not acquire a new precondition: the
        # `settlement_multiwar_ambiguity` smoke preset seeds WAR without
        # stamping `war_start_turns`, and requiring it here made rung 1
        # silently dead on a documented debug board.
        key = world._make_diplo_key(player, opponent)
        entry = found.get(opponent)
        if entry is None:
            score = int(get_war_score_for(world, player, opponent))
            prospect = _peace_prospect(world, player, opponent)
            terms_state = (row.get("request_terms_state") or {}).get(
                "state", "")
            entry = found[opponent] = {
                "row": row,
                "opponent": opponent,
                "score": score,
                "age": (int(world.current_turn) - int(starts[key] or 0)
                        if key in starts else None),
                "stuck": False,
                "row_losing": False,
                "pair_losing": score < 0,
                "acceptance": int(prospect.get("score", 0) or 0),
                "outcome": str(prospect.get("outcome", "") or ""),
                # `request_terms` is war-scoped and belongs to the row's
                # leader (rung 1.5's rule, inherited rather than re-decided).
                "terms_open": (opponent == row.get("opponent")
                               and terms_state == "available"),
            }
        entry["row_losing"] = entry["row_losing"] or row_losing
        entry["stuck"] = entry["stuck"] or stuck

    for row in war_rows:
        if int(row.get("war_score", 0)) < 0 and row.get("opponent"):
            _add(row, str(row["opponent"]), row_losing=True)
        for opponent in [n for n in (row.get("opponents")
                                     or [row.get("opponent", "")]) if n]:
            key = world._make_diplo_key(player, opponent)
            if key not in starts:
                continue
            if pair_is_mutually_exhausted(world, player, opponent,
                                          int(starts[key] or 0)):
                _add(row, opponent, stuck=True)

    ranked = sorted(found.values(), key=lambda f: (
        0 if f["terms_open"] else 1,
        -f["acceptance"],
        0 if f["row_losing"] else 1,
        abs(f["score"]),
        f["opponent"],
    ))
    return ranked


def _build_situation_recommendation(world, player: str, war_rows: List[Dict],
                                    coalition_info: Optional[Dict],
                                    posture: str) -> Optional[Dict]:
    """The deterministic recommendation table (spec §11, priority order) —
    ONE suggestion, never a list. `kind` decides the executable option:
    open_proposal rides the existing expand_options arm; request_terms and
    invest_vassal ride the W6-9 execute_suggestion arm."""
    # 0. GE-3 (ENDGAME_PLAN §2.5): while the Congress of Paris sits,
    #    Talleyrand names the biggest blocker and its price — the court the
    #    Imperial Peace is waiting on. `open_proposal` rides the always-
    #    reachable expand_options arm (the price is counsel, never a bargain).
    from backend.game_logic import congress as _congress
    _blocker = _congress.counsel(world)
    if _blocker is not None:
        from backend.display_names import display_nation as _dn
        _who = _dn(_blocker["court"])
        # Review #50c: " — reason", never "(at war with us (war score 0))".
        _why = f" — {_blocker['reason']}" if _blocker.get("reason") else ""
        _price = (f" The price: {_blocker['price']}."
                  if _blocker.get("price") else "")
        return {
            "kind": "open_proposal",
            "target_nation": _blocker["court"],
            "label": f"Win over {_who}",
            "description": "The court the Imperial Peace is waiting on.",
            "text": (f"The Congress waits on {_who}, Sire — it "
                     f"{_blocker['stance'].lower()}{_why}.{_price}"),
        }

    # 1. A war the player should be seeking terms in — losing, or gone
    #    still — read PER COURT and ranked by what the game's own scorer
    #    says each court would meet. See `_settlement_candidates`, which
    #    carries the measurement that reversed slice 5's "losing outranks
    #    stuck" and the reason the losing arm is no longer read per row.
    #
    # N-7 (the post-G1 copy contract): every arm of this rung names a
    # SURFACE the player can press — the counsel's own option, the war
    # banner's Request Terms, the Cabinet — and never a sentence to type.
    # Slice 7 made typed diplomacy a redirect; counsel that says "ask,
    # Sire" and nothing else is now counsel to walk into a closed door.
    #
    # Every clause below is something the engine measured. The first cut
    # promised "a court this weary will hear an offer" from a predicate
    # that never consults the scorer — and crossing that predicate adds
    # EXACTLY ZERO to either acceptance formula (the bilateral scorer never
    # reads `war_exhaustion` at all; the common-peace one saturates at WE
    # 60, half the predicate's floor), so the t12→t16 coincidence was never
    # a mechanism. Measured: one grievance flag, or a France holding 63% of
    # Europe, flips a stuck court from ACCEPT to flat REJECT with the
    # sentence unchanged. The prospect clause states the verdict instead.
    from backend.game_logic.formations import formed_display_name
    for candidate in _settlement_candidates(world, player, war_rows):
        opponent = candidate["opponent"]
        row = candidate["row"]
        # NA-6 §11.8 stage 3: never name a FORMED nation by its dead name in
        # composed prose — and the option LABEL is not humanised client-side
        # (`proposal_confirm_popup.gd` sets `btn.text` raw), so the label
        # needs it more than the body does.
        display = formed_display_name(world, opponent)
        prospect = _PEACE_PROSPECT_CLAUSE.get(candidate["outcome"], "")
        if candidate["stuck"]:
            # Exactly what the predicate warrants: the pair's own age, a war
            # score inside the stagnation band, and both courts at or past
            # the exhaustion floor. NOT "the ground has not moved" (the
            # predicate is a level, not a trend — France can hold three of
            # this court's home provinces and sit at the top of the band)
            # and NOT "nothing more will be won here by fighting", which is
            # a claim about the future the engine never made.
            situation = (f"the war with {display} has gone still — "
                         f"{candidate['age']} turns of it, the ledger "
                         f"between us level, and both courts worn down by "
                         f"their wars")
        elif candidate["pair_losing"]:
            situation = f"the war with {display} turns against us"
        else:
            # The row is losing but this pair is not: a collapsed row's
            # `war_score` is the WAR-level side score, so "the war with
            # Britain turns against us" was measurably false while France
            # stood +40 against Britain. Name what the banner names.
            situation = (f"the war against "
                         f"{row.get('opponent_display') or display} "
                         f"goes badly")
        if candidate["terms_open"]:
            lead = (f"{situation}. {prospect}."
                    if candidate["stuck"] else
                    f"{situation} and their court would name terms. "
                    f"{prospect}. Ask while asking is still a choice,")
            # SR-1c: the counsel names the price of the road it recommends
            # beside what the player has (the request's own 1 DP).
            _dp_have = int(getattr(world, "diplomatic_points", 0) or 0)
            return {
                "kind": "request_terms",
                "target_nation": opponent,
                "label": f"Seek terms with {display}",
                "description": ("Ask their court to name settlement terms "
                                f"(1 DP; you have {_dp_have})."),
                # Row FUN, FUN-5 (FUN5-44): the button's own face.
                "text": (f"{lead} Sire — take the counsel below, or open "
                         f"the war banner and press “Ask what they want”."),
            }
        # The stuck arm is ungated: `expand_options` re-routes as a vague
        # proposal at the named court and is reachable for any nation, which
        # rungs 1.5/2/3/4 already rely on. A losing-ONLY candidate keeps the
        # pre-review `settlement_available` gate, so a board that offered no
        # counsel before still offers none.
        if not candidate["stuck"] and not row.get("settlement_available"):
            continue
        lead = (f"{situation}."
                if candidate["stuck"] else
                f"{situation} — open talks before the price of peace rises.")
        return {
            "kind": "open_proposal",
            "target_nation": opponent,
            "label": f"Open talks with {display}",
            "description": "Open a proposal toward a settlement.",
            # "(F1)" is inert while this modal is up — `_open_diplomacy_wizard`
            # returns early on `_is_modal_dialog_open()` — so the sentence
            # says when the key works.
            "text": (f"{lead} {prospect}. Open talks with {display} below, "
                     f"or take your seat in the Cabinet (F1) once this is "
                     f"closed."),
        }

    # 1.5 (NA-1): a belligerent's design could be satisfied at the table —
    # the Pressburg counsel. Cede what their court actually wants and their
    # reason to fight (or the coalition's cohesion) goes with it. A
    # coalition row carries every participant in `opponents`; satisfying a
    # NON-leader member is exactly how coalitions crack.
    from backend.display_names import display_nation
    from backend.game_logic.agendas import (
        agenda_satisfiable_by_player, build_agenda_payload,
    )
    # NA-6 §11.8 stage 3: a FORMED nation must never be named by its dead
    # name in composed prose (display_nation is static).
    from backend.game_logic.formations import formed_display_name
    for row in war_rows:
        participants = [n for n in (row.get("opponents")
                                    or [row.get("opponent", "")]) if n]
        for opponent in participants:
            if not agenda_satisfiable_by_player(opponent, world):
                continue
            payload = build_agenda_payload(opponent, world) or {}
            title = payload.get("title", "their design")
            display = formed_display_name(world, opponent)
            # AI-1: Talleyrand names the court's price beside its design.
            from backend.game_logic.intent import build_intent_payload
            intent_payload = build_intent_payload(opponent, world)
            price_clause = ""
            if intent_payload:
                # IQ-2: one composition of the price sentence (intent's own),
                # so the bottom rung never splices in as "as far as
                # indifferent".
                from backend.game_logic.intent import price_reach_phrase
                price_clause = (
                    f" Their court is "
                    f"{price_reach_phrase(intent_payload['price'])}.")
            terms_state = (row.get("request_terms_state") or {}).get("state", "")
            # The terms route belongs to the row's leader; other members
            # get the proposal menu (expand_options is always reachable).
            if opponent == row.get("opponent") and terms_state == "available":
                return {
                    "kind": "request_terms",
                    "target_nation": opponent,
                    "label": f"Satisfy their design ({display})",
                    "description": (f"Their court fights for '{title}' — "
                                    f"ask them to name terms (1 DP)."),
                    "text": (f"{display}'s war has a purpose we can "
                             f"price — '{title}'. We hold what their "
                             f"court wants; satisfy the design at the "
                             f"table and their reason to fight goes "
                             f"with it." + price_clause),
                }
            # S14G-8 (Pre-Deploy S14h part 1, October 26, 2026): the counsel
            # carries the design — its id and title and the province(s) France
            # holds that it names — so the action opens a confirm with the
            # cession beside the peace (`design_confirm_dialogue`). It used to
            # carry the target alone and land on the generic standstill menu,
            # whose "Propose peace" sent a plain 3-DP treaty with the design
            # nowhere in it. The description now says what the button does and
            # what it costs (quote first), in the one price the confirm shows.
            from backend.game_logic.agendas import get_agenda_covets
            from backend.game_logic.diplomatic_dialogue import proposal_dp_cost
            from backend.display_names import humanize_entity_name
            held = set(world.get_nation_regions(player))
            coveted = [r for r in get_agenda_covets(opponent, world) if r in held]
            named = ", ".join(humanize_entity_name(r) for r in coveted)
            wants = f" — {named}" if named else ""
            dp = proposal_dp_cost(world, opponent, "peace")
            return {
                "kind": "open_proposal",
                "target_nation": opponent,
                "label": f"Satisfy their design ({display})",
                "description": (f"Their court fights for '{title}'"
                                f"{wants}. Opens a peace draft with the "
                                f"cession beside it — the terms, their "
                                f"reading and the {dp} DP price are shown "
                                f"before anything is sent."),
                "text": (f"{display}'s war has a purpose we can price — "
                         f"'{title}'. We hold what their court wants"
                         f"{wants}; offer it at the table and their reason "
                         f"to fight goes with it." + price_clause),
                "design": {
                    "target_nation": opponent,
                    "design_id": str(payload.get("id") or ""),
                    "design_title": title,
                    "coveted": [str(r) for r in coveted],
                },
            }
    # 2. An aggressive coalition bearing down → shore the weakest friend.
    if posture == "aggressive" and int(getattr(world, "threat_level", 0)) > 60:
        ally = _weakest_ally(world, player)
        if ally:
            # S14G-X34: the Cabinet's mission to the ally's court (or the
            # sentence of what shuts it) - never the menu of shut doors.
            return _shore_up_counsel(world, player, ally)
        weak = (coalition_info or {}).get("weak_link")
        if weak:
            return {
                "kind": "open_proposal",
                "target_nation": weak,
                "label": f"Court {weak}",
                "description": "Open a proposal to the coalition's weak link.",
                "text": (f"the coalition means to fight — {weak} is its "
                         f"weakest link, and links can be… loosened."),
            }
    # 3. A vassal near revolt → invest.
    vassals = getattr(world, "vassals", {}) or {}
    for name, record in sorted(vassals.items(),
                               key=lambda kv: int(kv[1].get("loyalty", 100))):
        if record.get("lord") != player:
            continue
        if int(record.get("loyalty", 100)) < 40:
            description = "1 DP + 200 gold; +10 loyalty."
            # Shown = applied: the executor's own multiplier, through
            # the one reader the Vassals tab shares. The blunted clause
            # is the executor's own phrase (UI-6's pinned wording).
            from backend.game_logic.diplomatic_ledger import invest_terms
            terms = invest_terms(world, player)
            description = (f"{terms['dp_cost']} DP + {terms['gold_cost']} "
                           f"gold; +{terms['gain']} loyalty.")
            if terms["blunted"]:
                description += (" The Emperor's faltering grip blunts "
                                "the gesture.")
            return {
                "kind": "invest_vassal",
                "target": name,
                "label": f"Invest in {name}",
                "description": description,
                "text": (f"{name} drifts toward revolt — a little gold now "
                         f"is cheaper than a garrison later."),
            }
    # 3.5 (PT-J4 "The Bench Speaks"): the army lacks generals and the
    # chest covers one — the ONLY sink whose price matches a rich chest,
    # and the thing the measured campaign actually lacked ("commission"
    # appeared zero times in 108 responses while an army at 48% strength
    # sat on 24,415g). Availability is the executor's OWN gate
    # (first_affordable_commission wraps check_commission — never a
    # copy); need is thin-roster-or-under-strength. Below the crisis
    # rungs deliberately: a losing war, a crackable design, a bearing
    # coalition and a revolting vassal all outrank a hiring.
    from backend.game_logic.recruitment import (
        commission_counsel_need, first_affordable_commission,
    )
    bench = first_affordable_commission(world, player)
    if bench is not None and commission_counsel_need(world, player):
        bench_name = bench.get("name", "?")
        bench_cost = int(bench.get("cost", 0))
        return {
            "kind": "commission_marshal",
            "target": bench_name,
            "label": f"Commission {bench_name}",
            "description": (f"Raise {bench_name} to the marshalate "
                            f"({bench_cost:,}g + a corps from the pool)."),
            "text": (f"the army wants for commanders more than for "
                     f"anything gold can otherwise buy — the Marshalate's "
                     f"bench holds men yet, and {bench_name} would take "
                     f"the baton for {bench_cost:,}g."),
        }
    # 4. The highest-value diplomatic opening (relation −10..40, no war,
    #    open proposal cooldown).
    cooldowns = world.player_proposal_cooldowns
    best = None
    for nation in world.get_active_nations():
        if nation == player or nation in vassals:
            continue
        if world.is_at_war(player, nation):
            continue
        # S14G-X37 (Pre-Deploy S14h part 1, October 26, 2026): a court already in
        # a full ALLIANCE with us is no opening - the rung called Spain at +40
        # "neither friend nor enemy" and "Approach Spain" landed on the menu whose
        # alliance and pact rows are shut (S14G-X34's sibling, found by its
        # sweep). A defensive ally keeps its open door (the upgrade).
        if str(world.get_diplomatic_state(player, nation) or "") == "ALLIANCE":
            continue
        rel = int(world.nation_relations.get(
            world._make_diplo_key(player, nation), 0))
        if not (-10 <= rel <= 40):
            continue
        if int(cooldowns.get(nation, 0)) > 0:
            continue
        if best is None or rel > best[1]:
            best = (nation, rel)
    if best:
        text = (f"{best[0]} is neither friend nor enemy (relations "
                f"{best[1]:+d}) — the ripest court in Europe for an "
                f"approach.")
        # IQ-2: measured, the morning opened "Denmark may be ready to discuss
        # improved relations" to a France holding one province. The opening
        # may still be real — the scorer's band says so — but it is spoken
        # after the fact it sits beside, never instead of it.
        from backend.game_logic.collapse import (
            get_collapse_state, realm_sentence,
        )
        collapse = get_collapse_state(world, player)
        if collapse is not None:
            text = (f"mark it plainly — {realm_sentence(world, collapse)} "
                    f"Even so, {formed_display_name(world, best[0])} is "
                    f"neither friend nor enemy (relations {best[1]:+d}) — "
                    f"the ripest court in Europe for an approach.")
        return {
            "kind": "open_proposal",
            "target_nation": best[0],
            "label": f"Approach {best[0]}",
            "description": "Open a proposal — the ripest diplomatic opening.",
            "text": text,
        }
    return None


def _assess_situation(world) -> Dict:
    """The war room (W6-9 / EXP-D1): per-war trajectory in prose, the
    coalition's POSTURE (computed for the AI six times over, shown to the
    player for the first time here), this turn's itemized threat sources,
    vassal loyalty trend + cause, and ONE recommendation ending in an
    executable option (R117).

    Composition ONLY — every number comes from the same fog-safe builders
    the ledgers use (build_active_wars, threat_sources_this_turn, and since
    the August 22 review `diplomacy.calculate_acceptance`, the scorer the
    proposal path itself runs); no new formulas, no LLM (GR6). Diplomacy
    itself has no fog (project rule) — which is why the stalemate rung may
    say "both courts worn down" about a court at `unknown` visibility, the
    same licence under which this surface already prints every belligerent's
    design and its intent weight.
    """
    from backend.game_logic.coalition import (
        get_coalition_posture, get_threat_tier,
    )
    from backend.game_logic.diplomatic_ledger import _threat_source_label
    from backend.game_logic.war_status import build_active_wars

    player = get_player_nation(world)
    wars_data = build_active_wars(world)
    all_rows = wars_data.get("wars", []) or []
    war_rows = [w for w in all_rows if w.get("status") == "war"]
    armistice_rows = [w for w in all_rows if w.get("status") == "armistice"]
    coalition_info = wars_data.get("coalition")

    lines: List[str] = ["Sire — the state of Europe, plainly told.", ""]
    # IQ-2: the war room never mentioned France's OWN province count, capital
    # or captive Emperor — measured, a France at one province heard of
    # Denmark's openness before it heard of itself. Under the collapse our
    # own state leads, and the scope note is said once, out loud: the
    # collapse is legible, never terminal.
    from backend.game_logic.collapse import (
        get_collapse_state, summary_line,
    )
    from backend.game_logic.formations import formed_display_name as _realm_name
    collapse = get_collapse_state(world, player)
    # GE-1 R9: where the scenario authors the endings the scope note is the
    # CLOCK and its exits (`fall.scope_sentence`, the one source), and the
    # war room also opens on the two arms the collapse never covered (the
    # Emperor a prisoner; no corps and no commission).
    from backend.game_logic import fall as _fall
    _fall_state = _fall.get_fall_state(world, player)
    if collapse is not None:
        lines.append(f"  Our own state: {summary_line(world, collapse)}")
        # GE-2 (ENDGAME_PLAN §4): the clock LINE, one per held arm, the same
        # words the Territories tab and the end-turn banner print
        # (`fall.clock_line`, one source). The scope sentence below carried
        # the soonest arm alone, so a paused chains clock behind a ticking
        # soil clock was never named here.
        for _row in _fall.clock_lines(world, player):
            lines.append(f"  {_row['clock_line']}")
        lines.append(f"  {_fall.scope_sentence(world, player)}")
        lines.append("")
    elif _fall_state is not None:
        for _arm in _fall.ARMS:
            _view = _fall_state["arms"].get(_arm)
            if _view is None:
                continue
            lines.append(f"  Our own state: {_fall.arm_condition_sentence(world, _view)}")
            lines.append(f"  {_fall.clock_line(world, _view)}")
            lines.append(f"  {_fall.arm_clock_sentence(world, _view)}")
        lines.append("")

    # ── GE-3: THE CONGRESS OF PARIS — the gate, the sitting, the cooldown ──
    # The same one-source line the Territories tab and the end-turn banner
    # print (`congress.state_line`); while the Congress sits, one row per
    # court with its stance, its reason and its price (the CONGRESS tab's
    # rows). Armed worlds only; nothing after the Imperial Peace.
    from backend.game_logic import congress as _congress
    _congress_line = _congress.state_line(world)
    if _congress_line:
        lines.append(f"  {_congress_line}")
        if _congress.phase(world) == "gate":
            # SR-1c: every held province's road to title, the nearest first
            # (fewest turns), at most four here; the CONGRESS tab lists all.
            from backend.game_logic import game_end as _ge
            _roads = sorted(_ge.title_roads(world, player),
                            key=lambda r: (r["kind"] != "quiet", r["turns_left"], r["region"]))
            for _road in _roads[:4]:
                lines.append(f"    {_road['text']}")
            if len(_roads) > 4:
                lines.append(f"    … and {len(_roads) - 4} more on the Diplomatic "
                             f"Ledger's CONGRESS tab.")
        if _congress.sitting(world):
            _table = _congress.build_congress_payload(world) or {}
            for _row in _table.get("courts") or []:
                _tail = (f" Price: {_row['price']}." if _row.get("price") else "")
                _why = f" — {_row['reason']}" if _row.get("reason") else ""
                lines.append(f"    {_row['display']}: {_row['stance']}{_why}.{_tail}")
        lines.append("")

    # ── The wars ──
    wars_context: List[Dict] = []
    if war_rows:
        for row in war_rows:
            opponent = row.get("opponent_display") or row.get("opponent", "?")
            score = int(row.get("war_score", 0))
            trend = str(row.get("trend", "stable"))
            phrase = _war_trajectory_phrase(score, trend)
            battles = int(row.get("battles_fought", 0))
            duration = int(row.get("duration", 0))
            lines.append(
                f"  Against {opponent}: the war {phrase} ({score:+d}) — "
                f"{battles} battle{'s' if battles != 1 else ''} across "
                f"{duration} turn{'s' if duration != 1 else ''}.")
            # HC-2 "The Butcher's Ledger Speaks" (gate §3): the SAME
            # figures the war-detail popup renders — own recorded dead
            # + unique captures, stateless, [PTJ-D1]-safe (own dead
            # only, never the pooled allied figure). A collapsed
            # coalition row aggregates its pair ledgers; a fresh war
            # (empty ledger) says nothing.
            _foes = [n for n in (row.get("opponents")
                                 or [row.get("opponent", "")]) if n]
            _own_dead = 0
            _own_takes = 0
            for _foe in _foes:
                _ledger = getattr(world, "campaign_ledgers", {}).get(
                    world._make_diplo_key(player, _foe), {})
                _own_dead += int((_ledger.get("casualties") or {}).get(
                    player, 0))
                _own_takes += len((_ledger.get("captures") or {}).get(
                    player, []))
            if _own_dead > 0 or _own_takes > 0:
                lines.append(
                    f"    This war has taken {_own_dead:,} of our men "
                    f"and yielded {_own_takes} "
                    f"province{'s' if _own_takes != 1 else ''}, Sire.")
            # NA-1: name each belligerent's design so the war has a WHY —
            # a coalition row carries every participant in `opponents`.
            from backend.game_logic.agendas import build_agenda_payload
            # NA-6 §11.8 stage 3: never name a FORMED nation by its dead
            # name — display_nation is static.
            from backend.game_logic.formations import formed_display_name
            participants = [n for n in (row.get("opponents")
                                        or [row.get("opponent", "")]) if n]
            agenda_payloads = {}
            intent_payloads = {}
            for participant in participants:
                payload = build_agenda_payload(participant, world)
                if payload:
                    agenda_payloads[participant] = payload
                    design_line = (
                        f"    {formed_display_name(world, participant)}'s design: "
                        f"{payload['title']} — {payload['stance_line']}")
                    # NA-6d §11.6-5: the war room carries the "forms:"
                    # watcher with live progress — the dream is visible.
                    forms_marker = payload.get("forms")
                    if isinstance(forms_marker, dict) and forms_marker.get("display_name"):
                        design_line += (
                            f" (forms: {forms_marker['display_name']}"
                            + (f" — {forms_marker['progress']}"
                               if forms_marker.get("progress") else "")
                            + ")")
                    lines.append(design_line)
                # AI-1: the belligerent's PRICE beside its design — what
                # their court is currently prepared to pay (D4: the rung
                # is always readable; only timing is uncertain).
                from backend.game_logic.intent import build_intent_payload
                intent_payload = build_intent_payload(participant, world)
                if intent_payload:
                    intent_payloads[participant] = intent_payload
                    lines.append(
                        f"    Their price: {intent_payload['summary']}.")
            wars_context.append({"opponent": row.get("opponent", ""),
                                 "war_score": score, "trend": trend,
                                 "agendas": agenda_payloads,
                                 "intents": intent_payloads})
    elif collapse is not None:
        # IQ-2: "a rare and precious quiet" was the copy for a peace worth
        # having; after the collapse it is a quiet nobody won.
        lines.append(f"  {_realm_name(world, player)} wages no war now — "
                     f"but the quiet comes after the collapse of the realm, "
                     f"not after a victory.")
    else:
        from backend.game_logic import coalition as _c_e2
        if (_c_e2.no_court_left_to_alarm(world, player)):
            # GE-1 E2: the quiet of an empty continent is not a peace.
            lines.append(f"  {_realm_name(world, player)} wages no war — "
                         f"there is no court left to fight.")
        else:
            lines.append("  France wages no war — a rare and precious quiet.")
    for row in armistice_rows:
        opponent = row.get("opponent", "?")
        remaining = int(row.get("armistice_remaining", 0))
        projected = str(row.get("armistice_projected_outcome", "peace"))
        lines.append(
            f"  Armistice with {opponent}: {remaining} "
            f"turn{'s' if remaining != 1 else ''} remain — the truce "
            f"points toward {projected}.")

    # ── The coalition's intent (the posture, surfaced at last) ──
    threat = int(getattr(world, "threat_level", 0))
    active_coalition = getattr(world, "active_coalition", None)
    # CA8-18: Talleyrand does not call a standing coalition "Brewing".
    _player = getattr(world, "player_nation", "France")
    from backend.game_logic.coalition import brewing_gate as _brewing_gate
    tier = str(get_threat_tier(
        threat,
        coalition_formed=bool(
            active_coalition
            and (active_coalition.get("target_nation") or _player) == _player),
        brewing_at=_brewing_gate(world)))
    if active_coalition:
        posture = str(active_coalition.get("strategic_posture")
                      or get_coalition_posture(world))
        leader = active_coalition.get("leader", "")
        name = active_coalition.get("name", "the Coalition")
        lines.append("")
        lines.append(
            f"  {name} stands against us, led by {leader} — its posture "
            f"is {posture.upper()}. (Threat {threat}, {tier}.)")
    elif collapse is not None:
        # IQ-2: measured on the collapsed campaign — the league dissolved on
        # low threat and ended no war, and this line read "No coalition
        # stands against us. Europe's alarm reads 0 (Calm)." while three
        # courts were still at war with us. The alarm is low because no
        # court fears a France this size; the wars are what remain. The
        # 'Calm' label is never attached here.
        from backend.game_logic.diplomatic_ledger import (
            courts_at_war_with, remain_at_war_clause,
        )
        posture = str(get_coalition_posture(world))
        lines.append("")
        at_war = courts_at_war_with(world, player)
        calm = tier == "Calm"
        alarm = (f"Europe's alarm reads {threat}" if calm
                 else f"Europe's alarm reads {threat}, {tier}")
        if at_war:
            lead = ("The coalition has lapsed as a league"
                    if int(getattr(world, "coalition_cooldown", 0) or 0) > 0
                    else "No coalition stands against us")
            fear = (f" — no court fears {_realm_name(world, player)} now —"
                    if calm else ",")
            lines.append(f"  {lead}{fear} but "
                         f"{remain_at_war_clause(world, at_war)}. ({alarm}.)")
        else:
            lines.append(f"  No coalition stands against us, and no court is "
                         f"at war with us. {alarm}.")
    else:
        posture = str(get_coalition_posture(world))
        lines.append("")
        from backend.game_logic import coalition as _c_e2
        if (_c_e2.no_court_left_to_alarm(world, player)):
            # GE-1 E2: "Brewing" with nobody left to brew it was a lie.
            lines.append("  There is no Europe left to alarm — every court "
                         "that could have stood against us is gone, or ours.")
        else:
            lines.append(
                f"  No coalition stands against us. Europe's alarm reads "
                f"{threat} ({tier}).")
        # IQ-3: the 60 gate, named. After a spent league the alarm sits in
        # the forties and "No coalition stands against us" read as permanent
        # when one declaration would end it.
        from backend.game_logic import coalition as _coal
        # GE-3 review #22: the gate the MECHANIC reads (lowered to 40 while
        # the Congress sits and two courts refuse), never the literal 60.
        _gate = _coal.brewing_gate(world)
        if (threat < _gate and not getattr(world, "coalition_brewing", None)):
            from backend.game_logic.diplomacy import (
                declaration_alarm, declaration_relation_penalties,
            )
            # Counted AFTER a declaration's own relation cost (IQ-3 review) —
            # the courts a declaration of war would carry past −10.
            _courts = _coal.get_qualifying_nations(
                world, target=_player,
                relation_shift=declaration_relation_penalties()[1])
            if _courts:
                from backend.game_logic.diplomatic_ledger import courts_display
                _projection = int(min(100, threat + declaration_alarm()))
                lines.append(
                    f"  No league gathers below {_gate}; a "
                    f"declaration of war would carry the alarm to "
                    f"{_projection}, and {courts_display(world, _courts)} "
                    f"would stand ready to join one.")
        # SR-G7 / PB-D1 "The Armed Peace": the fuse's turns left, the courts
        # that would consult, and the levers — stated, so the quiet can be
        # played against (gate §6.2 item 6).
        lines.extend(armed_peace_war_room_lines(world))

    # ── What alarmed Europe this turn (top 3, already itemized) ──
    # Stage D review fix [r1]: this list explains FRANCE's alarm delta —
    # producers now log every actor's deeds, so only player-targeted
    # entries (or legacy target-less ones) belong here.
    _adv_player = getattr(world, "player_nation", "France")
    sources = sorted(
        (s for s in (getattr(world, "threat_sources_this_turn", []) or [])
         if isinstance(s, dict)
         and s.get("target", _adv_player) == _adv_player),
        key=lambda s: -abs(int(s.get("amount", 0))))[:3]
    sources_context: List[Dict] = []
    if sources:
        rendered = []
        for s in sources:
            key = str(s.get("source", ""))
            amount = int(s.get("amount", 0))
            label = _threat_source_label(world, key)
            sign = "+" if amount >= 0 else ""
            rendered.append(f"{label} ({sign}{amount})")
            sources_context.append(
                {"source": key, "label": label, "amount": amount})
        lines.append(f"  What stirred Europe this turn: "
                     f"{'; '.join(rendered)}.")

    # ── Designs held in check (AI-3r §2.5-4) ──
    # The exposure gate rendered as counsel: a court at the war rung (or
    # in an open crisis) whose frontier pins its army. Consumes the SAME
    # view the war council reads — no new evaluation.
    from backend.game_logic.formations import formed_display_name as _fdn
    from backend.game_logic.intent import get_nation_intent
    from backend.game_logic.war_council import (
        _restraint_block_reason,
        get_exposure_view,
        get_war_intent,
    )
    checked_designs: List[Dict] = []
    _adv_vassals = set((getattr(world, "vassals", {}) or {}).keys())
    for court in sorted(world.get_active_nations()):
        if court == player or court in _adv_vassals:
            continue
        court_view = get_nation_intent(court, world)
        if (court_view.want_id is None or court_view.survival
                or not court_view.against):
            continue
        if court_view.against == player or court_view.against in _adv_vassals:
            continue  # player-directed designs are the coalition's business
        if world.is_at_war(court, court_view.against):
            continue
        if court_view.price != "fight" and get_war_intent(world, court) is None:
            continue
        if _restraint_block_reason(world, court, court_view.against) != "exposed":
            continue
        # IQ-2 (found in passing): this loop used to assign `threat`, the
        # SAME name as the int alarm read above — so whenever a design was
        # in check the context's "threat_level" left for Godot as a nation
        # key or None (Golden Rule 2).
        worst_threat = get_exposure_view(world, court).get("worst_threat")
        checked_designs.append({
            "nation": court,
            "against": court_view.against,
            "threat": worst_threat,
            "want_title": court_view.want_title,
        })
    if checked_designs:
        lines.append("")
        for row in checked_designs[:2]:
            threat_display = (_fdn(world, row["threat"])
                              if row["threat"] else "a neighbour")
            lines.append(
                f"  {_fdn(world, row['nation'])} is not free to move, Sire "
                f"— while {threat_display} stands armed at their back, "
                f"{row['want_title'] or 'their design'} stays a grievance.")

    # ── The defenceless prize (SF-LB-2, SCORE_FINISH_SPEC §6.4) ──
    # A court whose acquire design aims at a holder that cannot defend
    # itself opens its crisis at an ultimatum, not at war — and the
    # player's guarantee of the holder is the counter (the guarantor's
    # whole army enters the holder's scale). Reads the SAME predicate the
    # war council opens on; one line per prize, honestly gated on the DP
    # the guarantee costs.
    from backend.game_logic.instruments import INSTRUMENT_DP_COST, guarantors_of
    from backend.game_logic.intent import rung_index as _rung_index
    from backend.game_logic.war_council import (
        defenceless_prize, defenceless_prize_line,
    )
    prize_rows: List[Dict] = []
    for court in sorted(world.get_active_nations()):
        if court == player or court in _adv_vassals:
            continue
        court_view = get_nation_intent(court, world)
        holder = defenceless_prize(world, court, court_view)
        if holder is None or world.is_at_war(court, holder):
            continue
        crisis_open = get_war_intent(world, court) is not None
        if (not crisis_open
                and _rung_index(court_view.price) < _rung_index("coerce")):
            continue  # the clause is read; the design has not climbed yet
        dp = int(getattr(world, "diplomatic_points", 0) or 0)
        if player in guarantors_of(world, holder):
            counter = (f"Our guarantee of {_fdn(world, holder)} already "
                       f"stands in their scale.")
        elif world.is_at_war(player, holder):
            counter = (f"We are at war with {_fdn(world, holder)} — no "
                       f"guarantee of ours can lift them out of reach.")
        elif dp >= INSTRUMENT_DP_COST:
            counter = (f"A guarantee of {_fdn(world, holder)} "
                       f"({INSTRUMENT_DP_COST} DP — {dp} in hand) puts our "
                       f"army in their scale.")
        else:
            counter = (f"A guarantee of {_fdn(world, holder)} would put our "
                       f"army in their scale — it needs "
                       f"{INSTRUMENT_DP_COST} DP, none in hand.")
        prize_rows.append({
            "nation": court,
            "holder": holder,
            "price": court_view.price,
            "crisis_open": bool(crisis_open),
            "guaranteed_by_player": player in guarantors_of(world, holder),
            "text": (f"  {defenceless_prize_line(world, court, holder)}"
                     f"{' — the crisis is open' if crisis_open else ''}, "
                     f"Sire. {counter}"),
        })
    if prize_rows:
        lines.append("")
        for row in prize_rows[:2]:
            lines.append(row["text"])

    # ── DY-1: the Alarm of Europe (DYNAMISM_SPEC.md §3, the gate §3c G4) ──
    # The courts whose appetite Europe has remarked, read in Talleyrand's
    # words and never as a figure (Q6). The ONE composer (`alarm.alarm_line`)
    # the Balance tab reads too; two lines at most, loudest first.
    from backend.game_logic.alarm import alarm_lines as _alarm_lines
    alarm_rows = _alarm_lines(world)[:2]
    if alarm_rows:
        lines.append("")
        for alarm_text in alarm_rows:
            lines.append(f"  {alarm_text}")

    # ── IQ-6 V4: the open door (a beaten great power we may yet court) ──
    # The volte-face window was on no surface a player reads (the AI-V
    # memo: a real player would need Talleyrand to find it). One sentence
    # per court whose every clause but COURTED holds — the same line the
    # per-court counsel prints (`emergent_designs.volte_face_counsel_line`,
    # the single source). Majors only: the tier clause fails first for
    # everyone else. Display only (GR6); ints in the context (GR2).
    from backend.game_logic.emergent_designs import (
        volte_face_counsel_line, volte_face_courtship,
    )
    volte_openings: List[Dict] = []
    for court in sorted(world.get_active_nations()):
        if court == player or world.get_power_tier(court) != "major":
            continue
        view = volte_face_courtship(world, court, player)
        if view is None:
            continue
        volte_openings.append({
            "nation": court,
            "relation": int(view["relation"]),
            "floor": int(view["floor"]),
            "turns_left": int(view["turns_left"]),
            "last_signing_turn": int(view["last_signing_turn"]),
            "text": volte_face_counsel_line(world, court, player),
        })
    if volte_openings:
        lines.append("")
        for opening in volte_openings:
            lines.append(f"  {opening['text']}")

    # ── The vassals (loyalty, drift, cause) ──
    vassal_context: List[Dict] = []
    own_vassals = sorted(
        ((n, v) for n, v in (getattr(world, "vassals", {}) or {}).items()
         if v.get("lord") == player),
        key=lambda kv: int(kv[1].get("loyalty", 100)))
    if own_vassals:
        lines.append("")
        # N32 (CA9): this derived the trend from AUTONOMY TIER ALONE —
        # one of six terms — and measured two of three wrong on the boot
        # board: "Holland: loyalty 100, falling" (really stable, shared
        # enemies cancel the drift) and "KingdomOfItaly: loyalty 100,
        # falling" (really rising, capital garrisoned). It now calls
        # `forecast_vassal_loyalty`, whose own docstring names this exact
        # failure as the reason it exists and which already serves the
        # ledger Vassals tab and the wizard preview. The advisory was the
        # copy nobody migrated.
        from backend.game_logic.vassal import (
            LOYALTY_MAX, LOYALTY_MIN, forecast_vassal_loyalty,
        )
        for name, record in own_vassals[:4]:
            loyalty = int(record.get("loyalty", 0))
            forecast = forecast_vassal_loyalty(world, player, name)
            drift = int(forecast.get("forecast", 0))
            # N31's lesson on the advisory side: a delta the clamp will
            # discard is not a trend. At the ceiling nothing rises; at the
            # floor nothing falls.
            if (loyalty >= LOYALTY_MAX and drift > 0) or (
                    loyalty <= LOYALTY_MIN and drift < 0):
                drift = 0
            trend = ("rising" if drift > 0
                     else "falling" if drift < 0 else "steady")
            reason = _recent_vassal_reason(world, name)
            line = f"  {name}: loyalty {loyalty}, {trend}"
            if reason:
                line += f" — {reason}"
            lines.append(line + ".")
            vassal_context.append({"vassal": name, "loyalty": loyalty,
                                   "trend": trend, "reason": reason})

    # ── The one recommendation ──
    recommendation = _build_situation_recommendation(
        world, player, war_rows, coalition_info, posture)
    options: List[Dict] = []
    if recommendation:
        lines.append("")
        lines.append(f"My counsel, Sire: {recommendation['text']}")
        if recommendation["kind"] == "open_proposal":
            # S14G-8: the design counsel's option carries the design (id,
            # title, coveted provinces) beside the target — the executor's
            # `expand_options` arm opens the pre-loaded confirm from it; every
            # other open_proposal counsel carries the target alone and lands
            # on the generic menu, whose sends open the confirm too.
            option_terms = {"target_nation": recommendation["target_nation"]}
            option_terms.update(recommendation.get("design") or {})
            options.append({
                "label": recommendation["label"],
                "description": recommendation["description"],
                "action": "expand_options",
                "terms": option_terms,
            })
        elif recommendation["kind"] == "start_mission":
            # S14G-X34: the Cabinet's mission to the ally's court, started by
            # the mission confirm's own action (`_choice_missions_and_ai_letters`
            # reads `mission_type` + `target_nation` from the option's terms).
            options.append({
                "label": recommendation["label"],
                "description": recommendation["description"],
                "action": "start_mission",
                "terms": {"mission_type": recommendation["mission_type"],
                          "target_nation": recommendation["target_nation"]},
            })
        elif recommendation["kind"] == "counsel_only":
            # S14G-X34: the sentence is the counsel - it names what is shut
            # and offers no door (only "Thank you" follows).
            pass
        else:
            options.append({
                "label": recommendation["label"],
                "description": recommendation["description"],
                "action": "execute_suggestion",
                "terms": {"suggestion": dict(recommendation)},
            })
    elif collapse is not None:
        # IQ-2: "hold our course" is counsel for a realm with a course. The
        # collapse fallback states what we still have and promises nothing —
        # least of all an end.
        from backend.game_logic.collapse import forces_clause, sovereign_clause
        lines.append("")
        lines.append(f"My counsel, Sire: Europe offers no opening today, and "
                     f"I will not dress one up. {forces_clause(world, collapse)}"
                     f"{sovereign_clause(world, collapse)} We work with what "
                     f"stands under arms and with what the table will hear.")
    else:
        lines.append("")
        lines.append("My counsel, Sire: hold our course — Europe offers "
                     "no opening worth the ink today.")
    options.append({"label": "Thank you", "description": "Dismiss.",
                    "action": "dismiss"})

    context_extra: Dict = {}
    if volte_openings:
        # IQ-6 V4: only when a door is open — with the lever down (or no
        # door) the payload is the pre-IQ-6 one key for key.
        context_extra["volte_openings"] = volte_openings
    if alarm_rows:
        # DY-1: only when Europe has taken notice of someone — otherwise the
        # payload is the pre-DY-1 one key for key (the IQ-6 idiom above).
        context_extra["alarm_lines"] = list(alarm_rows)
    return {
        "type": "advisory",
        "target_nation": "",
        "talleyrand_text": "\n".join(lines),
        "options": options,
        "context": {
            **context_extra,
            "advisory_type": "assess_situation",
            "situation_summary": "The war room assessment.",
            "wars": wars_context,
            "posture": posture,
            "threat_level": threat,
            "threat_tier": tier,
            "threat_sources": sources_context,
            # AI-3r §2.5-4: courts whose design the exposure gate pins.
            "designs_in_check": checked_designs,
            # SF-LB-2 (SCORE_FINISH_SPEC §6.4): the prizes that cannot
            # defend themselves, with the guarantee named as the counter.
            "defenceless_prizes": prize_rows,
            "vassals": vassal_context,
            "recommendation": (dict(recommendation)
                               if recommendation else None),
            "confidence_level": "high",
            "action_hints": ([recommendation["label"]]
                             if recommendation and recommendation.get("label")
                             else []),
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
    }


# ═══════════════════════════════════════════════════════
# NATION ASSESSMENT
# ═══════════════════════════════════════════════════════

def _assess_nation(nation: str, world) -> Dict:
    """Assess a specific nation — relations, military, diplomatic posture."""
    player_nation = get_player_nation(world)
    diplo_key = world._make_diplo_key(player_nation, nation)
    state = world.get_diplomatic_state(player_nation, nation)
    relation = int(world.nation_relations.get(diplo_key, 0))
    advantage = _get_military_advantage(nation, world)
    diplomat = world.diplomats.get(nation)
    diplomat_desc = ""
    if diplomat:
        personality_word = _DIPLOMAT_DESCRIPTORS.get(diplomat.personality, "unknown")
        diplomat_desc = (
            f"{diplomat.name} is {personality_word} — "
            f"skill {int(diplomat.skill)}. "
        )

    # DDB-27's sibling (S13b part 2): the score the advice quotes is read
    # live, as the war panel's — battles since the last end turn count.
    player_war_score = live_war_score_for(world, player_nation, nation)

    state_text = _STATE_DISPLAY.get(state, state.lower())
    summary = _get_nation_summary(nation, world)

    # R130: Confidence based on fog of war visibility of target nation's regions
    target_regions = [r for r in world.regions.values() if getattr(r, 'controller', '') == nation]
    if target_regions:
        visible_count = sum(
            1 for r in target_regions
            if world.get_region_intel(r.name).visibility in ("full", "partial")
        )
        total_count = len(target_regions)
        visibility_ratio = visible_count / total_count
        if visibility_ratio >= 0.7:
            confidence = "high"
        elif visibility_ratio >= 0.3:
            confidence = "medium"
        else:
            confidence = "low"
    else:
        confidence = "medium"

    CONFIDENCE_PREAMBLES = {
        "high": "I am confident in this assessment, Sire. My sources are reliable. ",
        "medium": "Our intelligence is adequate, though gaps remain. ",
        "low": "I must warn you — my information is incomplete. Proceed with caution. ",
    }
    confidence_preamble = CONFIDENCE_PREAMBLES.get(confidence, "")

    if state == "WAR":
        situation = (
            f"{confidence_preamble}"
            f"We are {state_text} with {nation}, Sire. "
            f"War score stands at {int(player_war_score)} from our perspective. "
            f"{strength_sentence(advantage)} "
            f"{diplomat_desc}"
            f"{summary}"
        )
        # PC-R8 (ruling K item 5, S13e part 1): "Talleyrand, what about
        # Austria" reads the ONE counsel — the reading over the roads that
        # carry, its figures said — never the three fixed strings this arm
        # printed (the Part IV M5 frame: "We hold the advantage. Press for
        # favorable terms or continue fighting."). A dry-run; the court's
        # line memory is the wizard's to write.
        from backend.game_logic.counsel import counsel_for_wizard
        _counsel = counsel_for_wizard(world, nation, remember=False)
        recommendation = str(_counsel.get("line") or "")
        hints = list(_counsel.get("roads_display") or [])
        if not recommendation:
            if player_war_score > 20:
                recommendation = "We hold the advantage. Press for favorable terms or continue fighting."
                hints = [f"Propose peace with {nation}", "Continue military pressure"]
            elif player_war_score < -20:
                recommendation = "The war goes poorly. Consider armistice before it worsens."
                hints = [f"Propose armistice with {nation}", "Reinforce the front"]
            else:
                recommendation = "The war is balanced. A decisive battle could tip the scales either way."
                hints = ["Seek a decisive engagement", "Propose peace on equal terms"]
    else:
        situation = (
            f"{confidence_preamble}"
            f"We are {state_text} with {nation}, Sire. "
            f"Relations stand at {relation}. "
            f"{strength_sentence(advantage)} "
            f"{diplomat_desc}"
            f"{summary}"
        )
        if relation > 30:
            recommendation = f"{nation} is well-disposed toward us. An alliance is within reach."
            hints = [f"Propose alliance with {nation}", "Strengthen relations further"]
        elif relation > 0:
            recommendation = f"{nation} is cautiously favorable. Patience will yield dividends."
            hints = [f"Improve relations with {nation}", "Propose non-aggression pact"]
        elif relation > -30:
            recommendation = f"{nation} is wary but not hostile. Courtship could sway them."
            hints = [f"Court {nation}", f"Improve relations with {nation}"]
        else:
            recommendation = f"{nation} harbors deep resentment. Diplomatic progress will be slow and costly."
            hints = [f"Improve relations with {nation}", "Consider whether confrontation is inevitable"]

    # DY-1 (DYNAMISM_SPEC.md §3c G4): a court Europe has taken notice of is
    # read with its alarm, in words — never a figure (Q6).
    from backend.game_logic.alarm import alarm_line as _alarm_line
    _alarm_text = _alarm_line(world, nation)
    if _alarm_text:
        situation = f"{situation} {_alarm_text}"
    # DY-7 (DYNAMISM_SPEC.md §6): a court that withholds recognition of a
    # crown of ours is read with its price — a reading, in his register.
    from backend.game_logic.crowns import counsel_line as _crown_counsel
    _crown_text = _crown_counsel(world, nation)
    if _crown_text:
        situation = f"{situation} {_crown_text}"

    # Build options
    options = []
    if state == "WAR":
        # DDB-25 (Pre-Deploy S13b part 2): the feasibility card on the terms
        # Talleyrand would draft, with their acceptance.
        options.append({
            "label": "What terms would they accept?",
            "description": f"The peace terms {nation} would weigh, and how they would read them.",
            "action": "assess_terms",
            "terms": {"proposal_type": "peace", "target_nation": nation},
        })
    else:
        options.append({
            "label": f"What should we do about {nation}?",
            "description": f"Get a recommendation for our next move with {nation}.",
            "action": "expand_to_proposal",
        })
    options.append({
        "label": "Thank you",
        "description": "Dismiss.",
        "action": "dismiss",
    })

    return {
        "type": "advisory",
        "target_nation": nation,
        "talleyrand_text": situation,
        "options": options,
        "context": {
            "situation_summary": summary,
            "recommendation": recommendation,
            "confidence_level": confidence,
            "action_hints": hints,
            "war_score": int(player_war_score) if state == "WAR" else 0,
            "relation": int(relation),
            "diplomatic_state": state,
            "military_advantage": advantage,
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
    }


# ═══════════════════════════════════════════════════════
# THREAT COMPARISON
# ═══════════════════════════════════════════════════════

def armed_peace_war_room_lines(world) -> List[str]:
    """SR-G7 / PB-D1 "The Armed Peace" (Score Finish Step 3, October 2,
    2026): the war room's reading of the quiet — the watch, the fuse's turns
    left (or the rise under way), the courts that would consult, and the
    four levers the ruling states. [] when the Armed Peace does not hold for
    the player's hegemony (the reading is the tick's own, so the figures
    here are the figures the tick applies)."""
    from backend.game_logic.coalition import (
        ARMED_PEACE_RISE, THE_ARMED_PEACE, armed_peace_reading)
    from backend.game_logic.diplomacy import declaration_alarm
    from backend.game_logic.diplomatic_ledger import courts_display
    from backend.game_logic.formations import formed_display_name as _realm_name
    from backend.display_names import plural
    if not THE_ARMED_PEACE:
        return []
    reading = armed_peace_reading(world)
    player = getattr(world, "player_nation", "France")
    if not reading.get("holds") or reading.get("hegemon") != player:
        return []
    pct = int(round(float(reading.get("share", 0.0)) * 100))
    watch = int(reading.get("watch", 0))
    gate = int(reading.get("gate", 0))
    quiet = int(reading.get("quiet_turns", 0))
    left = int(reading.get("fuse_turns_left", 0))
    courts = list(reading.get("courts") or [])
    who = (f"{courts_display(world, courts)} would consult"
           if courts else "no court yet qualifies to consult")
    lines = [
        "",
        f"  THE ARMED PEACE: {_realm_name(world, player)} leads {pct}% of "
        f"Europe's power, so the alarm holds at {watch} — Europe watches.",
    ]
    if left > 0:
        lines.append(
            f"  {plural(quiet, 'quiet turn')} without a French battle; in "
            f"{plural(left, 'turn')} the courts re-arm and the alarm rises "
            f"{ARMED_PEACE_RISE} a turn to the league gate at {gate} — {who}.")
    else:
        lines.append(
            f"  {plural(quiet, 'quiet turn')} without a French battle — the courts "
            f"re-arm: the alarm rises {ARMED_PEACE_RISE} a turn toward the league "
            f"gate at {gate} and no longer falls ({who}).")
    from backend.game_logic import fear as _fear_levers
    _keep_out = ("a court whose fear of France stays at 50 or under, or that neither "
                 "borders us nor lost or wants land we hold, will not join"
                 if _fear_levers.chooses(world) else "a court raised above -10 will not join")
    lines.append(
        f"  The levers: {_keep_out}; a bloc under a "
        f"third of Europe ends the watch; the Congress suspends it; a battle "
        f"restarts the count; a declaration of war takes the alarm from "
        f"{int(world.threat_level)} to "
        f"{int(min(100, int(world.threat_level) + declaration_alarm()))}.")
    return lines


def _compare_threats(world) -> Dict:
    """Compare all nations as threats to France. Deterministic ranking."""
    threat_entries: List[Dict] = []
    player_nation = get_player_nation(world)
    player_strength = (_get_nation_total_strength(player_nation, world))
    active = set(world.get_active_nations())  # DLF-11
    active.update(getattr(world, 'vassals', {}).keys())  # Vassals always visible
    for nation in sorted(get_known_nations(world)):
        if nation not in active:
            continue
        diplo_key = world._make_diplo_key(player_nation, nation)
        state = world.get_diplomatic_state(player_nation, nation)
        relation = int(world.nation_relations.get(diplo_key, 0))
        strength = _get_fogged_strength(nation, world)

        # Threat score: higher = more threatening
        # Hostile relations, large army, at war all increase threat
        threat_score = 0
        threat_score -= relation  # negative relation = more threatening
        if state == "WAR":
            threat_score += 40
        elif state == "ARMISTICE":
            threat_score += 15
        if strength > player_strength * 0.5:
            threat_score += 20
        elif strength > player_strength:
            threat_score += 20

        threat_entries.append({
            "nation": nation,
            "state": state,
            "relation": relation,
            "strength": strength,
            "threat_score": threat_score,
        })

    # Sort by threat score descending
    threat_entries.sort(key=lambda e: -e["threat_score"])

    if not threat_entries:
        return {
            "type": "advisory",
            "target_nation": "",
            "talleyrand_text": "No foreign nations detected, Sire.",
            "options": [{"label": "Thank you", "description": "Dismiss.", "action": "dismiss"}],
            "context": {
                "situation_summary": "No foreign nations detected.",
                "recommendation": "The situation is stable.",
                "confidence_level": "low",
                "action_hints": [],
                "threat_ranking": [],
            },
            "turn_created": int(world.current_turn),
            "blocking": False,
        }

    top_threat = threat_entries[0]
    second_threat = threat_entries[1] if len(threat_entries) > 1 else None

    # Build Talleyrand's assessment
    lines = ["An astute question, Sire. Let me assess our position.\n"]
    for entry in threat_entries:
        n = entry["nation"]
        state_text = _STATE_DISPLAY.get(entry["state"], entry["state"].lower())
        adv = _get_military_advantage(n, world)
        lines.append(
            f"  {n} — {state_text.capitalize()}, relations {entry['relation']}. "
            f"Military: {adv}."
        )

    lines.append("")
    lines.append(
        f"My assessment: {top_threat['nation']} is the most pressing concern."
    )
    if second_threat and second_threat["threat_score"] > 20:
        lines.append(
            f"{second_threat['nation']} should not be ignored either."
        )
    lines.append(
        f"Address {top_threat['nation']} first, Sire — "
        f"{'end the war' if top_threat['state'] == 'WAR' else 'prevent hostilities'} "
        f"before it spirals."
    )

    talleyrand_text = "\n".join(lines)

    # Recommendation
    if top_threat["state"] == "WAR":
        recommendation = f"Prioritize the war with {top_threat['nation']}."
        hints = [
            f"Propose peace with {top_threat['nation']}",
            f"Win a decisive battle against {top_threat['nation']}",
        ]
    else:
        recommendation = f"Secure {top_threat['nation']} diplomatically before conflict erupts."
        hints = [
            f"Court {top_threat['nation']}",
            f"Propose non-aggression with {top_threat['nation']}",
        ]

    confidence = "high" if top_threat["threat_score"] > 50 else "medium"

    # Build options
    options = [
        {
            "label": f"Tell me more about {top_threat['nation']}",
            "description": f"Detailed assessment of {top_threat['nation']}.",
            "action": "expand_to_proposal",
        },
        {
            "label": "Thank you",
            "description": "Dismiss.",
            "action": "dismiss",
        },
    ]

    return {
        "type": "advisory",
        "target_nation": top_threat["nation"],
        "talleyrand_text": talleyrand_text,
        "options": options,
        "context": {
            "situation_summary": f"{top_threat['nation']} is the primary threat.",
            "recommendation": recommendation,
            "confidence_level": confidence,
            "action_hints": hints,
            "threat_ranking": [
                {"nation": e["nation"], "threat_score": int(e["threat_score"])}
                for e in threat_entries
            ],
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
    }


# ═══════════════════════════════════════════════════════
# ACTION RECOMMENDATION
# ═══════════════════════════════════════════════════════

_HINT_TYPES = {
    "peace": "peace", "armistice": "armistice_winning", "alliance": "alliance",
    "defensive alliance": "defensive_alliance",
    "non-aggression pact": "non_aggression", "open borders": "open_borders",
}


def _treaty_hint(world, target_nation: str, *wanted: str) -> str:
    """DD-1 Slice B: the FIRST treaty of `wanted` (the counsel's own names)
    the ONE verdict says the ratifier would sign and the send road would
    let go today — '' when none would. The counsel offers an order the game
    takes (CN-4's rule; SFR-D34: "propose peace" executed and refused for a
    paradox the advisor never named; an alliance hinted at relation 31
    against a floor of 40)."""
    from backend.game_logic.treaty import can_sign
    player_nation = get_player_nation(world)
    for name in wanted:
        ptype = _HINT_TYPES.get(name, name)
        if ptype == "armistice_winning":
            from backend.game_logic.diplomacy import armistice_variant_for
            ptype = armistice_variant_for(world, player_nation, target_nation)
        verdict = can_sign(world, {
            "type": ptype, "proposer_nation": player_nation,
            "target_nation": target_nation, "sweeteners": [], "demands": [], "clauses": [],
        }, at_send=True)
        if verdict.ok:
            return f"Propose {name} with {target_nation}"
    return ""


def _recommend_action(target_nation: str, world) -> Dict:
    """Recommend a diplomatic action for a specific nation."""
    player_nation = get_player_nation(world)
    diplo_key = world._make_diplo_key(player_nation, target_nation)
    state = world.get_diplomatic_state(player_nation, target_nation)
    relation = int(world.nation_relations.get(diplo_key, 0))
    advantage = _get_military_advantage(target_nation, world)

    player_war_score = live_war_score_for(world, player_nation, target_nation)
    from backend.game_logic.collapse import get_collapse_state
    collapse = get_collapse_state(world, player_nation)

    if state == "WAR":
        if player_war_score > 20:
            text = (
                f"Sire, we hold the upper hand against {target_nation}. "
                f"War score: {int(player_war_score)}. I recommend pressing for peace "
                f"on favorable terms. {strength_sentence(advantage)} They "
                f"cannot sustain this war indefinitely.\n\n"
                f"Alternatively, continue fighting to improve terms further — "
                f"though I caution against overreach. Empires are lost to greed "
                f"as often as to defeat."
            )
            recommendation = "Propose peace with strong terms."
            hints = [_treaty_hint(world, target_nation, "peace", "armistice"),
                     "Continue fighting for better terms"]
            confidence = "high"
        elif player_war_score < -20:
            text = (
                f"Sire, I must speak plainly — the war with {target_nation} "
                f"does not favor us. War score: {int(player_war_score)}. "
                f"I strongly advise seeking an armistice before our position "
                f"deteriorates further.\n\n"
                f"Pride is a luxury we cannot afford when armies bleed."
            )
            recommendation = "Seek armistice immediately."
            hints = [_treaty_hint(world, target_nation, "armistice", "peace"),
                     "Reinforce the front lines"]
            confidence = "high"
        elif collapse is not None or _no_field_army(world, player_nation):
            # IQ-2: the Tilsit model needs the engagement it names. A France
            # at one province — or with no army free in the field — was told
            # to "win one more engagement"; the level score is a reason to
            # seek terms now, not a promise that a battle would improve them.
            no_army = _no_field_army(world, player_nation, force=True)
            if collapse is not None:
                # IQ-2 review round: this arm quoted the PAIR score — 0 for a
                # court that took nothing — and told a collapsed France "the
                # ledger stands level" while the war-level score the HUD and
                # the war room read was −60. The collapse is the fact; no
                # score is quoted here and no level ledger is claimed.
                from backend.game_logic.collapse import summary_line
                opening = f"Sire, {summary_line(world, collapse)}\n\n"
                closing = ("A battle we cannot fight will not improve the "
                           "terms; seek them now."
                           if no_army else
                           "One engagement will not restore that. Seek terms "
                           "now, and keep the corps we have in being.")
                recommendation = "Seek terms now."
            else:
                opening = (f"Sire, the war with {target_nation} hangs in the "
                           f"balance — war score {int(player_war_score)} — "
                           f"but we have no army in the field to win the "
                           f"engagement the Tilsit model needs.\n\n")
                closing = ("Seek terms while the score still stands level; a "
                           "battle we cannot fight will not improve them."
                           if no_army else
                           "One engagement will not restore that. Seek terms "
                           "while the score still stands level, and keep the "
                           "corps we have in being.")
                recommendation = "Seek terms while the score stands level."
            text = opening + closing
            hints = [
                _treaty_hint(world, target_nation, "peace"),
                _treaty_hint(world, target_nation, "armistice"),
            ]
            confidence = "medium"
        else:
            text = (
                f"Sire, the war with {target_nation} hangs in the balance. "
                f"War score: {int(player_war_score)}. Neither side commands a "
                f"decisive advantage.\n\n"
                f"I recommend the Tilsit model — win one more engagement, "
                f"then propose generous peace. Military pressure makes "
                f"diplomatic solutions cheaper."
            )
            recommendation = "Win a battle, then propose peace."
            hints = [
                f"Attack {target_nation}'s forces",
                _treaty_hint(world, target_nation, "peace", "armistice"),
            ]
            confidence = "medium"
        # PC-F1 made the counsel name the ally whose war stopped the peace;
        # PC-R1 (§46 B + C, October 16, 2026) retired the stop. The counsel
        # now says what the peace DOES to that ally — carried in by the
        # leader's instrument, or left fighting at a price — in the one
        # wording every surface reads, and keeps recommending the peace.
        from backend.game_logic.diplomacy import separate_peace_words
        _words = separate_peace_words(world, player_nation, target_nation)
        if _words:
            text += f"\n\nMark one thing, Sire: {_words['display']}"
        # PC-R8 (ruling K item 5, S13e part 1): the advisory card's
        # recommendation and its hints are the ONE counsel's — the reading
        # over the roads that carry — never the fixed strings above (the
        # Part IV M5 frame: "We hold the advantage. Press for favorable
        # terms or continue fighting."). A dry-run: the court's line memory
        # is the wizard's to write.
        # Under the collapse the collapse IS the reading (IQ-2: "Seek terms
        # now." — the fact stated, no score quoted); the counsel's roads
        # there read a court that took nothing, so the arm above stands.
        from backend.game_logic.counsel import counsel_for_wizard
        _counsel = (counsel_for_wizard(world, target_nation, remember=False)
                    if collapse is None else {})
        if _counsel.get("line"):
            recommendation = str(_counsel["line"])
            hints = list(_counsel.get("roads_display") or hints)
            confidence = "high" if _counsel.get("carrying") else "low"
    else:
        # At peace — recommend next diplomatic step
        if relation > 30 and state not in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
            text = (
                f"Sire, {target_nation} is well-disposed toward us — relations "
                f"stand at {relation}. The time is ripe to deepen our ties.\n\n"
                f"I recommend pursuing a formal alliance. The diplomatic cost "
                f"is modest and the strategic benefit immense."
            )
            if collapse is not None:
                # IQ-2: "the strategic benefit immense" — of an alliance
                # with a realm that holds one province. The goodwill is real;
                # what France brings to it is stated, not flattered.
                from backend.game_logic.collapse import realm_sentence
                text = (
                    f"Sire, {target_nation} is well-disposed toward us — "
                    f"relations stand at {relation}.\n\n"
                    f"An alliance is worth asking for — but mark it plainly: "
                    f"{realm_sentence(world, collapse)} Their court will weigh "
                    f"what we can still bring to the bargain."
                )
            recommendation = f"Pursue alliance with {target_nation}."
            # DD-1 Slice B: an alliance needs relations of 40; at 31–39 the
            # hint names the treaty the table would sign today instead.
            hints = [_treaty_hint(world, target_nation, "alliance", "defensive alliance",
                                  "non-aggression pact"),
                     "Improve relations further"]
            confidence = "high"
        elif relation > 0:
            text = (
                f"Sire, relations with {target_nation} are cautiously positive "
                f"at {relation}. We should nurture this goodwill.\n\n"
                f"I suggest improving relations through diplomatic missions. "
                f"A non-aggression pact would formalize our understanding."
            )
            recommendation = "Continue improving relations."
            hints = [f"Improve relations with {target_nation}",
                     _treaty_hint(world, target_nation, "non-aggression pact", "open borders")
                     or "Improve relations further"]
            confidence = "medium"
        elif relation > -40:
            text = (
                f"Sire, {target_nation} remains suspicious of our intentions — "
                f"relations at {relation}. Direct proposals would be rebuffed.\n\n"
                f"I recommend a patient courtship. Send diplomatic missions, "
                f"improve relations, and wait for the moment to present itself. "
                f"Diplomacy, like seduction, cannot be rushed."
            )
            recommendation = "Begin diplomatic courtship."
            hints = [f"Court {target_nation}", f"Improve relations with {target_nation}"]
            confidence = "medium"
        else:
            text = (
                f"Sire, {target_nation} harbors deep hostility — relations "
                f"at {relation}. Diplomacy will be a long and arduous road.\n\n"
                f"Frankly, Sire, some nations must be defeated before they "
                f"can be befriended. Consider whether military action might "
                f"achieve what words cannot."
            )
            recommendation = "Relations too hostile for diplomacy. Consider military options."
            hints = [f"Improve relations with {target_nation}", "Prepare for potential conflict"]
            confidence = "low"

    options = [
        {
            "label": "What should we do?",
            "description": f"Explore specific proposals for {target_nation}.",
            "action": "expand_to_proposal",
        },
        {
            "label": "Thank you",
            "description": "Dismiss.",
            "action": "dismiss",
        },
    ]

    return {
        "type": "advisory",
        "target_nation": target_nation,
        "talleyrand_text": text,
        "options": options,
        "context": {
            "situation_summary": _get_nation_summary(target_nation, world),
            "recommendation": recommendation,
            "confidence_level": confidence,
            "action_hints": hints,
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
    }


def _recommend_action_overview(world) -> Dict:
    """General recommendation when no target nation specified."""
    return _diplomatic_overview(world)


# ═══════════════════════════════════════════════════════
# DIPLOMATIC OVERVIEW
# ═══════════════════════════════════════════════════════

def _diplomatic_overview(world) -> Dict:
    """Generate a full diplomatic overview across all nations."""
    lines = ["An overview, Sire:\n"]
    # IQ-2: an overview of every court but our own read as an ordinary
    # campaign at one province. Our own state comes first.
    from backend.game_logic.collapse import get_collapse_state, summary_line
    _collapse = get_collapse_state(world, get_player_nation(world))
    if _collapse is not None:
        lines = [f"An overview, Sire — and first, our own state: "
                 f"{summary_line(world, _collapse)}\n"]
    most_urgent_nation = None
    most_urgent_score = -999
    player_nation = get_player_nation(world)

    active = set(world.get_active_nations())  # DLF-11
    active.update(getattr(world, 'vassals', {}).keys())  # Vassals always visible
    for nation in sorted(get_known_nations(world)):
        if nation not in active:
            continue
        diplo_key = world._make_diplo_key(player_nation, nation)
        state = world.get_diplomatic_state(player_nation, nation)
        relation = int(world.nation_relations.get(diplo_key, 0))
        state_text = _STATE_DISPLAY.get(state, state.lower())
        summary = _get_nation_summary(nation, world)
        advantage = _get_military_advantage(nation, world)

        # Priority scoring: higher = more urgent to address
        urgency = 0
        urgency -= relation  # hostile = urgent
        if state == "WAR":
            urgency += 40
        elif state == "ARMISTICE":
            urgency += 15

        if urgency > most_urgent_score:
            most_urgent_score = urgency
            most_urgent_nation = nation

        war_note = ""
        if state == "WAR":
            player_ws = live_war_score_for(world, player_nation, nation)
            war_note = f" War score: {int(player_ws)}."

        lines.append(
            f"  {nation} — {state_text.capitalize()}. Relations: {relation}. "
            f"{strength_sentence(advantage)}{war_note} {summary}"  # DDB-25
        )

    lines.append("")
    if most_urgent_nation:
        lines.append(
            f"My recommendation: address {most_urgent_nation} first, Sire. "
            f"Everything else can wait."
        )

    talleyrand_text = "\n".join(lines)

    recommendation = (
        f"Focus on {most_urgent_nation}."
        if most_urgent_nation
        else "The situation is stable."
    )
    hints = []
    if most_urgent_nation:
        state = world.get_diplomatic_state(player_nation, most_urgent_nation)
        if state == "WAR":
            hints = [f"Propose peace with {most_urgent_nation}", "Win a decisive battle"]
        else:
            hints = [f"Court {most_urgent_nation}", f"Improve relations with {most_urgent_nation}"]

    options = []
    if most_urgent_nation:
        options.append({
            "label": f"Tell me about {most_urgent_nation}",
            "description": f"Detailed assessment of {most_urgent_nation}.",
            "action": "expand_to_proposal",
        })
    options.append({
        "label": "Thank you",
        "description": "Dismiss.",
        "action": "dismiss",
    })

    return {
        "type": "advisory",
        "target_nation": most_urgent_nation or "",
        "talleyrand_text": talleyrand_text,
        "options": options,
        "context": {
            "situation_summary": "Overview of all diplomatic relations.",
            "recommendation": recommendation,
            "confidence_level": "medium",
            "action_hints": hints,
        },
        "turn_created": int(world.current_turn),
        "blocking": False,
    }


# ═══════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════

def _no_field_army(world, nation: str, force: bool = False) -> bool:
    """True when `nation` has no free field strength — the war council's own
    `get_free_strength` (standing minus the rear reserve), never a second
    copy of the exposure calculus. `force` reads it regardless of the
    THE_TILSIT_COUNSEL_NEEDS_AN_ARMY lever (the collapse arm's wording)."""
    from backend.game_logic.war_council import get_free_strength
    return get_free_strength(world, nation) <= 0


def _get_nation_total_strength(nation: str, world) -> int:
    """Sum total troop strength across all marshals of a nation."""
    total = 0
    for marshal in world.marshals.values():
        if marshal.nation == nation and marshal.strength > 0:
            total += marshal.strength
    return int(total)


def _get_nation_visibility(nation: str, world) -> str:
    """Get fog visibility tier for a nation's forces (R65 fog fix).

    Imports the canonical helper from diplomatic_ledger.
    """
    from backend.game_logic.diplomatic_ledger import _get_nation_visibility as _ledger_vis
    return _ledger_vis(nation, world)


def _get_fogged_strength(nation: str, world) -> int:
    """Get fog-filtered numeric strength estimate for threat scoring.

    FULL/PARTIAL: exact raw strength.
    STALE: mid-point of display band (rough estimate).
    UNKNOWN: default estimate of 30000 (mid-range assumption).

    This prevents fog-of-war leaks in threat scoring calculations.
    """
    raw = _get_nation_total_strength(nation, world)
    vis = _get_nation_visibility(nation, world)

    if vis in ("full", "partial"):
        return raw

    if vis == "stale":
        # Return band mid-points matching _format_army_strength bands
        if raw < 10000:
            return 5000
        elif raw < 30000:
            return 20000
        elif raw < 60000:
            return 45000
        elif raw < 100000:
            return 80000
        else:
            return 120000

    # UNKNOWN: use a default mid-range estimate
    return 30000


# DDB-25 (Pre-Deploy S13b part 2): the ladder word said which way it read
# only to a player who knew the ladder ("Their military strength is
# overmatched relative to ours" — whose?). One sentence per band, the
# direction in the words.
_STRENGTH_SENTENCES = {
    "overwhelming": "In the field they outmatch us decisively.",
    "superior": "In the field they outmatch us.",
    "comparable": "In the field we are evenly matched.",
    "inferior": "In the field we outmatch them.",
    "overmatched": "In the field we outmatch them decisively.",
    "considerable": "In the field they appear to outmatch us.",
    "modest": "In the field we appear to outmatch them.",
    "unknown": "Their strength in the field is unknown to us.",
}


def strength_sentence(advantage: str) -> str:
    """The `_get_military_advantage` band as a sentence that names its
    direction: "we outmatch them" / "they outmatch us"."""
    return _STRENGTH_SENTENCES.get(str(advantage or ""),
                                   "Their strength in the field is unknown to us.")


def _get_military_advantage(nation: str, world) -> str:
    """Compare a nation's total military strength to France's.

    Returns fog-filtered qualitative assessment. FULL visibility gives
    exact ratios; lower tiers give vaguer descriptions (R65 fog fix).
    """
    nation_strength = _get_nation_total_strength(nation, world)
    player_strength = _get_nation_total_strength(get_player_nation(world), world)
    vis = _get_nation_visibility(nation, world)

    # With unknown visibility, we can't assess military strength
    if vis == "unknown":
        return "unknown"

    if player_strength == 0:
        # AUD-g: "comparable" for the both-annihilated case (vocabulary parity
        # with the full bands; "even" was ungrammatical in the templates).
        return "overwhelming" if nation_strength > 0 else "comparable"

    ratio = nation_strength / player_strength

    # Stale visibility: only broad bands (collapse slight/even/disadvantage)
    if vis == "stale":
        if ratio > 1.3:
            return "considerable"
        elif ratio > 0.7:
            return "comparable"
        else:
            return "modest"

    # PARTIAL or FULL: full detail.
    # AUD-g: a symmetric ladder CENTRED on parity (ratio 1.0). The old bands
    # were shifted so "even" landed at ratio 0.5-0.75 (a real DISadvantage,
    # never true parity — the dead "even" tier), true parity was labelled
    # "slight", and "disadvantage" was ungrammatical in the sentence templates
    # ("their military strength is disadvantage relative to ours"). Every word
    # now reads correctly as "is {X} relative to ours" and "their {X} military
    # position". Thresholds are multiplicatively symmetric (0.87 ≈ 1/1.15,
    # 0.67 ≈ 1/1.5).
    if ratio > 1.5:
        return "overwhelming"
    elif ratio > 1.15:
        return "superior"
    elif ratio > 0.87:
        return "comparable"
    elif ratio > 0.67:
        return "inferior"
    else:
        return "overmatched"


def _get_nation_summary(nation: str, world) -> str:
    """One-liner summary for a nation's diplomatic posture."""
    player_nation = get_player_nation(world)
    diplo_key = world._make_diplo_key(player_nation, nation)
    state = world.get_diplomatic_state(player_nation, nation)
    relation = int(world.nation_relations.get(diplo_key, 0))
    diplomat = world.diplomats.get(nation)

    # Check for alliances with other nations (coalition risk)
    allied_with = []
    active = set(world.get_active_nations())  # DLF-11
    active.update(getattr(world, 'vassals', {}).keys())  # Vassals always visible
    for other in get_known_nations(world):
        if other not in active or other == nation:
            continue
        other_state = world.get_diplomatic_state(nation, other)
        if other_state in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
            allied_with.append(other)

    if state == "WAR":
        if allied_with:
            return f"Embattled, but allied with {', '.join(allied_with)}."
        return "At war with no allies to call upon." if relation < -40 else "Fighting, but not beyond reason."
    elif state in ("ALLIANCE", "DEFENSIVE_ALLIANCE"):
        return "A reliable partner — for now."
    elif state == "VASSAL":
        return "Subordinate to our will."
    elif relation > 20:
        if allied_with:
            return f"Friendly, but bound to {', '.join(allied_with)}."
        return "Amenable to deeper cooperation."
    elif relation > -20:
        if diplomat and diplomat.personality == "schemer":
            return "Watching, waiting, calculating."
        return "Neutral — could go either way."
    else:
        if allied_with:
            return f"Hostile, and allied with {', '.join(allied_with)}. A dangerous combination."
        return "Hostile. Tread carefully."
