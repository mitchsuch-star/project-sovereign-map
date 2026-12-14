"""
Diplomatic Executor for Project Sovereign
Handles all diplomatic execution: proposals, dialogue, missions, trust reactions, AI proposals.

Extracted from executor.py in R11 (Architecture Refactoring Session 11).
"""
import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from backend.nation_config import get_player_diplomat, get_player_nation
from backend.notifications import dismiss_letter_notices  # S14C-X14
from backend.models.world_state import WorldState


from backend.display_names import proposal_display_name as _proposal_display_name
from backend.display_names import ally_entry_block_line
from backend.display_names import plural as _plural  # LV-9 (row EP F2)
from backend.display_names import (  # AAR-22 (SR Chunk 2 reserve)
    display_nation as _display_nation,
    nation_adjective as _nation_adjective,
)
from backend.errors import report


# Re-front Slice 2: settlement PROPOSE Tier-2 verbs that ride on per-court rows
# / rail buttons and carry structured params (`scope` / `nation`) rather than
# matching the keyword `options[]` surface. Routed through the structured
# `action_params` path in `handle_diplomatic_dialogue_response`.
# GT-Slice-1 (Guided Terms §7 wiring point 2): the three guided demand-mutation
# verbs ride the same structured transport (`nation` / `group` / `clause_type`
# / `clause_index` / magnitudes — never identities).
_SETTLEMENT_TIER2_ACTION_IDS = frozenset({
    "settlement_dial_harsher",
    "settlement_dial_generous",
    "settlement_cover_add",
    "settlement_cover_drop",
    "settlement_focus_court",
    "settlement_demand_add",
    "settlement_demand_remove",
    "settlement_demand_set_magnitude",
    # F5 (row EP, LV-14(a) / LV-D4): the per-court "Separate peace with
    # <court>" chip rides the row's structured-params transport (scope /
    # nation / selected_target_nation), so the pair-substitute verbs join
    # the set the structured path resolves directly.
    "seek_bilateral_peace",
    "seek_armistice_instead",
    # DDB-28 (Pre-Deploy S13b part 2): an ally's petition answered on the
    # review's own line (`nation` / `petition_key` / `answer`).
    "settlement_answer_petition",
})


# FA-N5: a machine action id — lowercase snake_case with at least one
# underscore and no whitespace. Everything a player or a keyword table can
# produce is either a single word or a phrase with spaces; only a button
# sends one of these.
_MACHINE_ACTION_ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$")


def override_asks_the_table(world, proposal):
    """OCT27-21 (the October 27, 2026 sweep): the override send asks the
    chancery verdict (`can_sign(at_send=True)`) like the confirm's send;
    returns the verdict. Down (None): the unvetted send that spent the DP."""
    from backend.game_logic.treaty import can_sign
    return can_sign(world, proposal, at_send=True)


def _court_named(world, nation: str, *, start: bool = False) -> str:
    """RR3-X4 (SFR-B13's sibling, SF-RR3): a court in the Chancery's replies
    by its current name and article — "There is no treaty with the Ottoman
    Empire to break", never the tag ("with Ottoman", "with PapalStates")."""
    from backend.display_names import display_nation, with_definite_article
    from backend.game_logic.formations import formed_display_name
    shown = (formed_display_name(world, nation) if world is not None
             else display_nation(nation))
    return with_definite_article(shown, capitalize=start)


def _nation_office(nation: str, office: str) -> str:
    """SFR-D14 (v): "the Austrian court" (`display_names.nation_office`)."""
    from backend.display_names import nation_office
    return nation_office(nation, office)


def _letter_pause_sentence(world, mission, paused_now: bool) -> str:
    """S14G-25 (Pre-Deploy S14h part 2, October 26, 2026): the send's reply says
    what the send did to the running mission - " Talleyrand carries this letter;
    his Improve Relations at Prussia pauses until he is home (about 1 turn)." -
    from the ONE builder the preview reads (`diplomacy.letter_pause_line`); ""
    when the send paused nothing (no live mission, or one already paused). The
    turns are the letter's own (`letter_home_turns`, a stalled envoy counted).
    Both send paths (the confirm's and the override's) call this."""
    from backend.game_logic.diplomatic_dialogue import mission_is_live
    if not paused_now or not mission or not mission_is_live(world):
        return ""     # a COMPLETED mission is a record: nothing of his pauses
    from backend.game_logic.diplomacy import letter_home_turns, letter_pause_line
    line = letter_pause_line(world, letter_home_turns(world), mission=mission)
    return f" {line}" if line else ""


def proposal_cooldown_refusal(world, target_nation, proposal_type=None) -> Optional[str]:
    """S14G-X35 (Pre-Deploy S14h part 1, October 26, 2026): the sentence that
    refuses a proposal to a court that refused us lately, or None when the
    court will hear it. The ONE predicate of `player_proposal_cooldowns` -
    lifted out of `_execute_diplomatic_proposal` (the typed entry), which was
    the only reader: a counsel or a menu road to a court that had refused us
    the turn before reached the confirm and its send (`_choice_proposal`)
    without it ever being asked, and the envoy departed (its DP spent) to a court that
    would not receive him. The typed entry and the confirm's send both read
    this; the two keys are the court's (any proposal) and the court's for this
    TYPE. `remaining` is turns UNTIL she may be asked again (FA-95). Pure read;
    player-only (the AI never walks a dialogue's send)."""
    cooldowns = getattr(world, 'player_proposal_cooldowns', None) or {}
    if not target_nation:
        return None
    from backend.game_logic.formations import formed_display_name
    remaining = int(cooldowns.get(target_nation, 0) or 0)
    if remaining > 0:
        # FA-95: printed as turns REMAINING, never as elapsed time.
        # (Do NOT sweep the Make Amends sibling that shares the "only N turns
        # ago" phrasing: it computes genuinely elapsed time.)
        return (f"Talleyrand advises patience, Sire. "
                f"{formed_display_name(world, target_nation)} refused us; "
                f"the court will not receive another envoy for "
                f"{remaining} more turn{'s' if remaining != 1 else ''}.")
    if proposal_type:
        remaining = int(cooldowns.get(f"{target_nation}_{proposal_type}", 0) or 0)
        if remaining > 0:
            return (f"Talleyrand advises patience, Sire. "
                    f"{formed_display_name(world, target_nation)} refused "
                    f"our {_proposal_display_name(proposal_type)} "
                    f"proposal; she will not hear it again for "
                    f"{remaining} more turn"
                    f"{'s' if remaining != 1 else ''}.")
    return None


def _war_purpose_prompt(world, target: str) -> str:
    """SFR-B13: the War Purpose card's question (`diplomacy.war_purpose_prompt`)."""
    from backend.game_logic import diplomacy as _diplomacy
    return _diplomacy.war_purpose_prompt(world, target)


def _court_is_gone(world, nation: str) -> bool:
    """True when `nation` holds no province and is not the player.

    Aug 30, 2026 review. A queued letter outlives its sender: nothing sweeps
    the dialogue queue when a state is eliminated, so an incoming proposal
    delivered at turn start stays answerable after the player takes its last
    province in that same turn. Elimination is derived from TERRITORY here for
    the same reason `_eliminated_teardown` is: the notified-set means
    "announced as marshal-less" and is pre-seeded at boot for army-less courts
    like the Papal States, so reading it would call a living court dead.
    """
    if not nation or nation == getattr(world, "player_nation", None):
        return False
    try:
        if world.get_nation_regions(nation):
            return False
        # ...and it must have HAD a country to lose. A court that never held
        # a province on this map was not eliminated — it is simply not
        # modelled here, which is the ordinary case for the minor courts on
        # the legacy 19-region board, where they are diplomatically real and
        # territorially absent. Without this half the guard refused every
        # answer to those courts. `starting_controller` is the map's own
        # record of whose home a province is.
        return any(getattr(r, "starting_controller", None) == nation
                   for r in world.regions.values())
    except Exception as exc:
        report(exc, "diplomatic_executor._court_is_gone: world.get_nation_regions")
        return False


def _specify_courts(world) -> str:
    """WO slice 12: the courts a target-less diplomatic order may name,
    read from the LIVE world. Six refusals carried a pre-cutover literal —
    "Britain, Prussia, Austria, or Saxony" — on a board of twenty courts
    where Saxony is a vassal and Russia was never mentioned.

    Slice-12 review round: the player's OWN vassals are excluded — the
    literal named Saxony (a vassal) as the very kind of unusable target the
    rewrite existed to stop, and `get_active_nations` returns vassals too.
    None of the six callers (break treaty / downgrade / amends / declare
    war / ultimatum) can sensibly aim at a court the player already owns."""
    from backend.display_names import display_nation
    player = getattr(world, "player_nation", "France")
    _vassals = {v for v, state in (getattr(world, "vassals", {}) or {}).items()
                if isinstance(state, dict) and state.get("lord") == player}
    try:
        courts = [n for n in world.get_active_nations()
                  if n != player and n not in _vassals]
    except Exception as exc:  # a bare test world without the cache seam
        report(exc, "diplomatic_executor._specify_courts: world.get_active_nations")
        courts = [n for n in world.get_known_nations()
                  if n != player and n not in _vassals]
    names = sorted(display_nation(n) for n in courts)
    if not names:
        return "a court"
    if len(names) > 8:
        return ", ".join(names[:8]) + f", or one of {len(names) - 8} others"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + f", or {names[-1]}"


# FA-N81 (slice 17, Sept 11 2026): the EC-Q transit gate in
# `_execute_diplomatic` refuses EVERY action it dispatches but
# `diplomatic_feasibility` while Talleyrand is IN_TRANSIT. The wizard's rows
# are built by `diplomacy.get_available_diplomatic_actions`, and only its
# MISSION rows ever read the state — the eleven proposal / war / treaty rows
# and the cancel row rendered enabled and were refused on the click. This is
# the set of wizard action ids whose typed echo (diplomacy_wizard.gd's
# `_action_to_command` table) parses into one of the gated executor actions;
# `TRANSIT_GATED_EXECUTOR_ACTIONS` is that dispatch set minus feasibility.
# Drift-pinned against the wizard's own echo table through the mock parser
# in tests/test_fa_slice17_g_the_client_tells_the_truth_2026_09_11.py — an
# id here that parses OUTSIDE the gate, or a wizard id outside this set
# that parses INTO it, reds the pin.
#
# NOT a `propose_*` prefix: `propose_white_peace` and `open_settlement`
# (`propose_common_peace`) dispatch to the settlement package and pass the
# gate; and `cancel_mission` — which the row never named — dispatches INTO
# it (a proposal in transit PAUSES the active mission, so the cancel row is
# on screen and refused).
TRANSIT_GATED_EXECUTOR_ACTIONS = frozenset({
    "diplomatic_proposal", "diplomatic_mission", "diplomatic_advisory",
    "diplomatic_error", "diplomatic_break", "diplomatic_downgrade",
    "diplomatic_ask_return", "diplomatic_bid",
    "diplomatic_declare_war", "diplomatic_ultimatum", "make_amends",
    "repudiate_bargain",
})
TRANSIT_GATED_WIZARD_ACTIONS = frozenset({
    "propose_armistice", "propose_peace", "propose_open_borders",
    "propose_non_aggression", "propose_defensive_alliance", "propose_alliance",
    "propose_vassal",
    "declare_war", "break_treaty", "downgrade", "send_ultimatum",
    "mission_improve_relations", "mission_court", "mission_gather_intel",
    "mission_undermine", "mission_reassure",
    "cancel_mission",
    # DD-1 S8 Step 3: the two verbs' chips dispatch through the gate too.
    "ask_return_province", "bid_for_allegiance",
    # PC-X43 / X44 (diplomacy is never typed): the reparations and the
    # repudiation rows dispatch through it as their typed verbs always did.
    "make_amends", "make_amends_grievance", "repudiate_bargain",
})
TRANSIT_DISABLED_REASON = "Talleyrand in transit"

# ── IQ-4 "The Cabinet Is Visible" — a mission's start is not a rejection,
#    and a mission's cancel reads the name. ──
# S3d: a mission's start (and the dialogue cancel) concluded a dialogue with
# no outcome word, so the PL-14 safety net in `_respond_to_dialogue_sync`
# built its popup from the message and `_derive_proposal_result_outcome` fell
# through to "REJECT" — every launch arrived titled "Diplomatic Action
# Rejected". The rail's `begun` / `recalled` beats say what happened instead.
# S3e: the typed recall. The CANCEL check sat BELOW the not-target
# short-circuit, so the bare "Talleyrand, cancel mission" (a golden-corpus
# row) fell into a Dismiss-only "where shall I direct my efforts?" dialogue;
# it "cancelled" a COMPLETED record successfully; and it cleared whatever
# mission was running whichever court the order named. A recall is free.
# (The EC-Q transit gate still refuses a typed recall while a proposal is
# away — FA-N81 pins that the executor refuses exactly what the wizard
# greys; `_recall_mission` keeps IN_TRANSIT intact for any other caller.)



# PC15-10 B3 — the hybrid's modal returns (spec §4 F6, W7): a stale answer
# aimed at a HYBRID that a new flow displaced into the queue re-issues the
# hybrid's consumed modal, so the crisis that survives in the queue is seen.


def _reissue_displaced_hybrid(world, requested_id) -> str:
    """Re-issue the modal of the QUEUED hybrid the stale answer was aimed at
    (the rebellion's `rebellion_popup_for_dialogue`, the sabotage's
    `build_sabotage_popup` — one builder each, shared with their producers).
    Returns the sentence the refusal adds ("" when nothing was re-issued).
    Never duplicates: a modal already waiting for that dialogue is left."""
    if requested_id is None:
        return ""
    manager = getattr(world, "dialogue_manager", None)
    if manager is None:
        return ""
    for queued in list(manager.iter_queue()):
        if not isinstance(queued, dict):
            continue
        try:
            qid = int(queued.get("dialogue_id"))
        except (TypeError, ValueError):
            continue
        if qid != int(requested_id):
            continue
        dtype = queued.get("type")
        if dtype == "vassal_rebellion_imminent":
            from backend.display_names import display_nation
            from backend.game_logic.vassal import rebellion_popup_for_dialogue
            popups = getattr(world, "vassal_rebellion_imminent_popups", None)
            if popups is None:
                popups = []
                world.vassal_rebellion_imminent_popups = popups
            slot = getattr(world, "vassal_rebellion_imminent_popup", None) or {}
            if (slot.get("dialogue_id") != qid
                    and not any(isinstance(p, dict) and p.get("dialogue_id") == qid
                                for p in popups)):
                popups.append(rebellion_popup_for_dialogue(world, queued))
            vassal = ((queued.get("context") or {}).get("vassal_name")
                      or queued.get("target_nation") or "")
            return (f"{display_nation(str(vassal))}'s crisis waits behind it "
                    f"and will return to you.")
        if dtype == "sabotage_confrontation":
            from backend.commands.diplomatic_defiance import build_sabotage_popup
            current = getattr(world, "diplomatic_sabotage_popup", None) or {}
            if current.get("dialogue_id") != qid:
                world.diplomatic_sabotage_popup = build_sabotage_popup(
                    queued.get("sabotage_record") or {}, qid)
            return ("Talleyrand's reckoning waits behind it and will return "
                    "to you.")
    return ""

# NPC-21 (Score Finish Step 2 reserve, Oct 2 2026): a typed answer that picks
# an option the dialogue marked closed is refused with that option's own
# reason. False = the option is processed and refused downstream, as shipped.
A_DISABLED_OPTION_REFUSES_WITH_ITS_REASON = True


# CODE-2c (October 2026): what the stages of `DiplomaticExecutor._process_dialogue_choice`
# share. Built once at the driver's head, never on the wire. The parameters
# are init fields; every other field is set by the stage that first assigns
# it — `slots` with no default, so a read before any assignment raises as
# the local it replaced did.
_NEXT_STAGE = object()


@dataclass(slots=True, repr=False, eq=False)
class DialogueChoiceContext:
    action: Any
    selected: Any
    dialogue: Any
    world: Any
    target_nation: Any = field(init=False)


# S14E-3 (S14f, October 24, 2026): a guided wizard always has a way out and,
# from its second step on, a way back. The wizards are the concessions wizard
# (`terms_guidance`) and the ultimatum demand wizard, whose last step is an
# `ultimatum_confirm`. Their answers are all FORWARD answers, and the popup's
# Esc and drawn X act only when some option's action is in the client's
# `_SAFE_EXIT_ACTIONS` (UXR3-F5) — so the first four steps of the concessions
# wizard were a corridor with no door. `_finish_wizard_step` (called by the
# driver on every answer's result) appends the door and the way back to the step
# the answer served; nothing the wizard has gathered lives outside the
# dialogue's own context, so closing it spends and stages nothing.
_WIZARD_DIALOGUE_TYPES = frozenset({"terms_guidance", "ultimatum_demand_wizard", "ultimatum_confirm"})
_WIZARD_BACK_ACTION = "step_back"      # deliberately NOT a client safe exit: a step, not a way out
_WIZARD_EXIT_ACTION = "reconsider"     # the client's `_SAFE_EXIT_ACTIONS` member the Esc and the X ride on
# the answers that begin a wizard afresh (the entry, and "Start over"): no way back
_WIZARD_RESET_ACTIONS = frozenset({"adjust_terms", "ultimatum_customize", "ultimatum_start_over"})
# the answers that re-serve the SAME step with a different figure ("Offer more"):
# Back from the re-served step leaves the step, not the previous figure
_WIZARD_SAME_STEP_ACTIONS = frozenset({
    "more_gold", "less_gold",
    "ultimatum_more_gold", "ultimatum_less_gold",
    "ultimatum_more_manpower", "ultimatum_less_manpower",
})
_WIZARD_EXIT_DESCRIPTIONS = {
    "terms_guidance": "Set the offer aside. Nothing is sent and nothing is spent.",
    "ultimatum_demand_wizard": "Set the demands aside. Nothing is delivered and nothing is spent.",
    "ultimatum_confirm": "Set the demands aside. Nothing is delivered and nothing is spent.",
}


class DiplomaticExecutor:
    """Diplomatic execution: proposals, dialogue, missions, trust reactions, AI proposals.

    Extracted from CommandExecutor (R11 — Session 11).
    Access non-diplomatic executor methods via self._executor.X
    """

    def __init__(self, parent_executor):
        """Initialize with reference to parent CommandExecutor for shared state access."""
        self._executor = parent_executor

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC ROUTING
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic(self, command: Dict, game_state: Dict) -> Dict:
        """Route diplomatic commands to the appropriate handler."""
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "Error: No world state"}

        diplomatic_data = command.get("diplomatic_data", {})
        action = diplomatic_data.get("action", command.get("action", ""))

        # Error case: military command to Talleyrand
        if action == "diplomatic_error":
            return {
                "success": False,
                "message": diplomatic_data.get("message",
                    "Sire, I am a diplomat, not a general. Perhaps you meant to address one of your marshals?"),
            }

        # Check Talleyrand state — can't negotiate while in transit (EC-Q)
        # FA-N81 (slice 17): the wizard rows this gate refuses are listed in
        # `TRANSIT_GATED_WIZARD_ACTIONS` beside this function, and
        # `diplomacy.get_available_diplomatic_actions` greys exactly those.
        talleyrand_state = getattr(world, 'talleyrand_state', 'IDLE')
        if talleyrand_state == "IN_TRANSIT" and action != "diplomatic_feasibility":
            return {
                "success": False,
                "message": "Talleyrand is currently en route to a foreign court. He cannot negotiate until he returns.",
            }

        # Unknown nation error (R93: include vassals)
        target_nation = diplomatic_data.get("target_nation")
        from backend.game_logic.diplomatic_dialogue import get_known_nations
        known = get_known_nations(world)
        if target_nation and target_nation not in known:
            nations_list = ", ".join(sorted(known))
            return {
                "success": False,
                "message": f"Sire, I am not aware of a nation called '{target_nation}'. "
                           f"Our diplomatic landscape includes {nations_list}.",
            }

        if action == "diplomatic_proposal":
            return self._execute_diplomatic_proposal(diplomatic_data, world)
        elif action == "diplomatic_mission":
            return self._execute_diplomatic_mission(diplomatic_data, world)
        elif action == "diplomatic_feasibility":
            return self._execute_diplomatic_feasibility(diplomatic_data, world)
        elif action == "diplomatic_advisory":
            return self._execute_diplomatic_advisory(diplomatic_data, world)
        elif action == "diplomatic_break":
            return self._execute_diplomatic_break(diplomatic_data, world)
        elif action == "diplomatic_downgrade":
            return self._execute_diplomatic_downgrade(diplomatic_data, world)
        elif action == "diplomatic_declare_war":
            return self._execute_diplomatic_declare_war(diplomatic_data, world)
        elif action == "diplomatic_ultimatum":
            return self._execute_diplomatic_ultimatum(diplomatic_data, world)
        elif action == "make_amends":
            return self._execute_make_amends(diplomatic_data, world)
        elif action == "repudiate_bargain":
            return self._execute_repudiate_bargain(diplomatic_data, world)
        # DD-1 S8 Step 3 — the verbs (October 12, 2026)
        elif action == "diplomatic_ask_return":
            return self._execute_diplomatic_ask_return(diplomatic_data, world)
        elif action == "diplomatic_bid":
            return self._execute_diplomatic_bid(diplomatic_data, world)
        else:
            return {"success": False, "message": f"Unknown diplomatic action: {action}"}

    # ════════════════════════════════════════════════════════════════
    # DD-1 S8 Step 3 — THE VERBS (PRE_DEPLOY_PLAN.md §3.1; SYSTEMS_REFERENCE
    # §109). Both ride the shared road (GR5): the executor resolves the
    # words and spends the DP; `diplomacy.ask_return_province` and
    # `ai_diplomacy.place_allegiance_bid` are the act, the AI's too.
    # ════════════════════════════════════════════════════════════════

    @staticmethod
    def _region_named_in(world, raw_text: str, *, not_nation: str = "") -> str:
        """The province the line names: the LONGEST region name in the text
        (the `_resolve_region_from_phrase` rule — 'Ile-de-France' beats
        'France'), never the court's own name."""
        lowered = (raw_text or "").lower()
        best = ""
        for name in world.regions:
            low = name.lower()
            if len(low) < 4 or low not in lowered:
                continue
            if not_nation and low == not_nation.lower():
                continue
            if len(name) > len(best):
                best = name
        return best

    def _execute_diplomatic_ask_return(self, diplomatic_data: Dict, world) -> Dict:
        """SFR-D42: 'ask Spain to return Provence' — a home province of ours
        an ally holds, asked back. The verdict and the answer are
        `treaty.can_ask_return` / `ask_return_score`; the act is
        `diplomacy.ask_return_province` (1 DP when the ask is delivered)."""
        from backend.game_logic.diplomacy import ask_return_province
        from backend.game_logic.treaty import home_provinces_held_by

        player = getattr(world, "player_nation", "France")
        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            held = []
            for court in sorted(world.get_active_nations()):
                if court != player:
                    for region in home_provinces_held_by(world, player, court):
                        held.append(f"{region} ({_display_nation(court)})")
            tail = (f" Our home soil in allied hands: {', '.join(held)}." if held
                    else " No ally holds a province of ours today.")
            return {
                "success": False,
                "message": (f"Which court shall I ask, Sire? Its page in the Cabinet (F1) "
                            f"carries an Ask Return row for each province.{tail}"),
            }
        raw_text = (diplomatic_data.get("raw_text") or diplomatic_data.get("raw_input")
                    or "")
        region = str(diplomatic_data.get("region") or "").strip()
        if not region:
            region = self._region_named_in(world, raw_text, not_nation=target_nation)
        result = ask_return_province(world, player, target_nation, region)
        if not result.get("asked"):
            return {"success": False, "message": result.get("message", ""),
                    "clause": result.get("clause", "")}
        return {
            "success": True,
            "message": f"Talleyrand: \"{result.get('message', '')}\"",
            "accepted": bool(result.get("accepted")),
            "region": result.get("region"),
            "target_nation": target_nation,
        }

    def _execute_diplomatic_bid(self, diplomatic_data: Dict, world) -> Dict:
        """SFR-D40: 'bid for Sardinia, 100 gold' — a lump of gold laid before
        a court whose allegiance is in play. The gate and the act are
        `ai_diplomacy.allegiance_bid_refusal` / `place_allegiance_bid`; the
        player pays 1 DP on a placed bid (the D5 instruments' price)."""
        import re as _re
        from backend.game_logic.ai_diplomacy import (
            DEFAULT_ALLEGIANCE_BID, open_allegiance_auctions, place_allegiance_bid,
        )
        from backend.game_logic.instruments import INSTRUMENT_DP_COST

        player = getattr(world, "player_nation", "France")
        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            open_now = open_allegiance_auctions(world)
            tail = (f" In play today: {', '.join(_display_nation(c) for c in open_now)}."
                    if open_now else " No court's allegiance is in play today.")
            return {
                "success": False,
                "message": (f"Which court's allegiance, Sire? Its page in the Cabinet (F1) "
                            f"carries Bid for Their Allegiance and its sums.{tail}"),
            }
        raw_text = (diplomatic_data.get("raw_text") or diplomatic_data.get("raw_input")
                    or "")
        gold = int(DEFAULT_ALLEGIANCE_BID)
        m = _re.search(r"(\d[\d,]*)\s*(?:gold|g\b|francs?|livres?)", raw_text.lower())
        if m is None:
            m = _re.search(r"\b(\d[\d,]*)\b", raw_text)
        if m:
            try:
                gold = int(m.group(1).replace(",", ""))
            except ValueError:
                gold = int(DEFAULT_ALLEGIANCE_BID)
        # S14E-X104 (the S14E-26 sweep): the sum is quoted before it is laid —
        # free, after the gate's own refusal; "Lay it" reissues it confirmed.
        from backend.commands.reforms_executor import _confirmed
        from backend.game_logic.ai_diplomacy import (
            allegiance_bid_quote, allegiance_bid_refusal)
        if not _confirmed({"raw_input": raw_text,
                           "confirmed": diplomatic_data.get("confirmed")}):
            why = allegiance_bid_refusal(world, player, target_nation, gold)
            if why:
                return {"success": False, "message": why}
            return self._quote_instrument(
                world, {"raw_command": diplomatic_data.get("raw_command", "")},
                message=allegiance_bid_quote(world, player, target_nation, gold),
                confirm_label="Lay the gold",
                confirm_line=f"bid for {target_nation}, {int(gold)} gold",
                aliases=("yes", "bid", "lay", "confirm"))
        result = place_allegiance_bid(world, player, target_nation, gold)
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "")}
        world.diplomatic_points = int(getattr(world, "diplomatic_points", 0) or 0) - INSTRUMENT_DP_COST
        return {
            "success": True,
            "message": f"Talleyrand: \"{result.get('message', '')}\"",
            "target_nation": target_nation,
            "gold": int(result.get("gold", gold)),
            "total_bid": int(result.get("total", gold)),
        }

    # ════════════════════════════════════════════════════════════════
    # AI-2b — THE D5 COUNTER-INSTRUMENTS (AI_INTENT_SPEC §6 D5)
    # Player verbs: 1 DP each (the request_terms idiom — charged here,
    # never AP). Every gate answers honestly, naming the price or the
    # missing precondition (the /formables honest-availability contract).
    # ════════════════════════════════════════════════════════════════

    _INSTRUMENT_ACTIONS = ("sponsor_design", "buy_off_design",
                           "guarantee_nation", "bind_to_war")

    def _instrument_preflight(self, command: Dict, game_state: Dict):
        """Shared gate: world, target nation resolved, 1 DP available.
        Returns (world, target, error_result_or_None)."""
        from backend.game_logic.instruments import INSTRUMENT_DP_COST
        world = game_state.get("world")
        if not world:
            return None, "", {"success": False, "message": "No active game."}
        target = (command.get("target") or command.get("target_nation")
                  or "").strip()
        if not target:
            return world, "", None  # caller answers with its own usage line
        from backend.game_logic.diplomatic_dialogue import get_known_nations
        known = get_known_nations(world)
        if target not in known:
            resolved = next((n for n in known
                             if n.lower() == target.lower()), None)
            if resolved is None:
                return world, "", {
                    "success": False,
                    "message": (f"Sire, I am not aware of a court called "
                                f"'{target}'."),
                }
            target = resolved
        player = getattr(world, "player_nation", "France")
        if target == player:
            return world, "", {
                "success": False,
                "message": "Sire, France cannot treat with itself.",
            }
        # The session exit of September 28, 2026 (its residue, SRX-17): the
        # three instruments share this gate, and it let an ELIMINATED court
        # through — measured, "guarantee Kingdom of Italy" a turn after the
        # kingdom fell charged 1 DP and pledged to defend soil it no longer
        # had, while "invest in" the same court refused. The invest verb's
        # own predicate and sentence (GE-V), one source; nothing is charged.
        from backend.commands.vassal_executor import VassalExecutor
        gone = VassalExecutor._eliminated_court_refusal(
            world, target, tail="No instrument can bind it.")
        if gone:
            return world, "", {"success": False, "message": gone}
        if int(getattr(world, "diplomatic_points", 0) or 0) < INSTRUMENT_DP_COST:
            return world, "", {
                "success": False,
                "message": (f"Insufficient Diplomatic Points. This "
                            f"instrument costs {INSTRUMENT_DP_COST} DP."),
            }
        return world, target, None

    @staticmethod
    def _scan_amount(text: str) -> Optional[int]:
        """First standalone number in the raw text (gold amounts)."""
        import re as _re
        match = _re.search(r'\b(\d[\d,]*)\b', text or "")
        if not match:
            return None
        return int(match.group(1).replace(",", ""))

    def _quote_instrument(self, world, command: Dict, *, message: str,
                          confirm_label: str, confirm_line: str,
                          aliases: tuple) -> Dict:
        """S14E-26: the priced instruments' confirm — the terms first, FREE, on
        the clarification channel `_quote_proclamation` uses (the Laws' and
        the Acts' quote-then-confirm). The option reissues the order
        `confirmed` (`reforms_executor._confirmed`); 'Not now' spends nothing.
        Called by the three D5 verbs AFTER every refusal and BEFORE the charge:
        a quote is never offered for an act the click would refuse. The
        player's road only — the AI's instruments mint through
        `ai_diplomacy` / `instruments` and never reach these verbs (GR5)."""
        return {
            "success": True,
            "free_action": True,
            "state": "awaiting_clarification",
            "type": "clarification",
            "instrument_confirm": True,
            "marshal": "The Cabinet",
            "original_command": command.get("raw_command", ""),
            "message": message,
            "options": [
                {"label": confirm_label,
                 "command": f"{confirm_line} confirmed",
                 "aliases": list(aliases)},
                {"label": "Not now", "command": "cancel",
                 "aliases": ["no", "not now", "stand down"]},
            ],
            "action_summary": world.get_action_summary(),
            "game_state": world.get_filtered_game_state_summary(),
        }

    def _execute_sponsor_design(self, command: Dict, game_state: Dict) -> Dict:
        """D5-2: directed sponsorship — 'sponsor Prussia against Austria,
        200 gold'. Amount 0 (or the licence verb) = the §12.3 licence:
        permission sold instead of gold, same bond (pin 23)."""
        from backend.game_logic.instruments import (
            INSTRUMENT_DP_COST,
            SPONSORSHIP_DEFAULT_TURNS,
            grant_directed_sponsorship,
        )
        from backend.game_logic.intent import get_nation_intent

        world, recipient, error = self._instrument_preflight(command, game_state)
        if error:
            return error
        if not recipient:
            return {
                "success": False,
                # CX-BEHAV-1 (Step 7 slice 5b): the example names the
                # design Prussia holds on the 1805 boot (Hanover) — the
                # Austria form is refused there ("aimed at Hanover").
                "message": ("Which court, Sire? Its page in the Cabinet (F1) carries "
                            "Sponsor Their Design — a subsidy, or a licence for no "
                            "gold."),
            }

        raw_text = (command.get("raw_input")
                    or command.get("original_command")
                    or command.get("raw_command") or "").lower()

        # The aim: the nation after "against" (the VS-3 clause-scan idiom).
        aim = ""
        if " against " in raw_text:
            tail = raw_text.split(" against ", 1)[1]
            from backend.game_logic.diplomatic_dialogue import (
                get_known_nations,
            )
            for nation in sorted(get_known_nations(world), key=len,
                                 reverse=True):
                if nation.lower() in tail:
                    aim = nation
                    break

        player = getattr(world, "player_nation", "France")
        # Review fix (the instant-self-renege trap): the renege pass
        # treats a standing war as reneging — so the mint must refuse
        # honestly, exactly as guarantee_nation already does.
        if world.is_at_war(player, recipient):
            return {
                "success": False,
                "message": (f"Talleyrand: \"We are at WAR with "
                            f"{recipient}, Sire — one does not bankroll "
                            f"the court one is fighting.\""),
            }
        view = get_nation_intent(recipient, world)
        if view.want_id is None or view.survival:
            return {
                "success": False,
                "message": (f"Talleyrand: \"{recipient} has no design to "
                            f"sponsor, Sire — gold cannot aim a court at "
                            f"nothing.\""),
            }
        if not aim:
            aim = view.against or ""
        if not aim:
            return {
                "success": False,
                "message": (f"Talleyrand: \"{recipient}'s design stands "
                            f"against no one at present. Name the target — "
                            f"'sponsor {recipient} against ...'\""),
            }
        if view.against and aim != view.against:
            return {
                "success": False,
                "message": (f"Talleyrand: \"{recipient}'s design is aimed "
                            f"at {view.against}, not {aim}. We can only "
                            f"arm the grievance they already hold.\""),
            }
        if aim == player:
            return {
                "success": False,
                "message": ("Talleyrand: \"Sponsor a design against "
                            "ourselves, Sire? I must decline.\""),
            }
        # Review fix: sponsoring a design against a court FRANCE
        # guarantees would self-renege on the next pass — refuse with
        # the reason named instead.
        from backend.game_logic.instruments import guarantors_of
        if player in guarantors_of(world, aim):
            return {
                "success": False,
                "message": (f"Talleyrand: \"France GUARANTEES {aim}, "
                            f"Sire. Arming a design against our own ward "
                            f"would be reneging on our word.\""),
            }

        from backend.game_logic.instruments import (
            DEFAULT_SPONSOR_AMOUNT, SPONSOR_SUSTAIN_MULT)
        amount = self._scan_amount(raw_text)
        is_licence_verb = any(v in raw_text for v in ("licence", "license"))
        if amount is None:
            amount = 0 if is_licence_verb else DEFAULT_SPONSOR_AMOUNT
        if amount > 0:
            # S14E-X188 / S14E-D19: the cover is the CHEST's (`chest_of` - the
            # treasury less the recurring settlement payments still owed), the
            # figure the quote below and the chip are gated against; with
            # nothing owed it is the raw treasury, word for word.
            from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
            treasury, chest = chest_of(world, player)
            # Review fix (the paper-bid hole): the AI branch requires a
            # sustainable purse (×4); the player's promise is held to
            # the same bar — a bid the treasury cannot carry is refused,
            # not weighed at face value.
            if chest < amount * SPONSOR_SUSTAIN_MULT:
                return {
                    "success": False,
                    "message": (f"The treasury holds {chest} gold"
                                f"{FREE_OF_OBLIGATIONS if chest < treasury else ''} — "
                                f"it cannot SUSTAIN {amount} per turn "
                                f"(Talleyrand demands four turns' cover "
                                f"before he signs a standing promise)."),
                }

        # S14E-26: a compact that already stands is refused BEFORE it is
        # quoted (the mint's own sentence); then the quote — the sum, the
        # term, the purse after, the bond — and only the confirmed order mints.
        from backend.commands.reforms_executor import _confirmed
        from backend.game_logic.instruments import (
            identical_compact, identical_compact_refusal, sponsorship_quote)
        if identical_compact(world, kind="sponsorship", payer=player,
                             recipient=recipient, aim=aim) is not None:
            return {"success": False,
                    "message": identical_compact_refusal(player, recipient)}
        if not _confirmed(command):
            licence = amount <= 0
            return self._quote_instrument(
                world, command,
                message=sponsorship_quote(world, player, recipient, aim, amount),
                confirm_label="Grant the licence" if licence else "Sponsor it",
                confirm_line=f"sponsor {recipient} against {aim}, {int(amount)} gold",
                aliases=(("yes", "license", "licence", "confirm") if licence
                         else ("yes", "sponsor", "confirm")))

        result = grant_directed_sponsorship(
            world, payer=player, recipient=recipient, aim=aim,
            amount_per_turn=amount, turns=SPONSORSHIP_DEFAULT_TURNS,
            kind="sponsorship")
        if not result.get("success"):
            return result  # duplicate compact — no DP charged
        world.diplomatic_points -= INSTRUMENT_DP_COST
        record = result["record"]
        if amount == 0:
            message = (
                f"The licence is granted: France blesses {recipient}'s "
                f"design against {aim} and pledges non-interference. "
                f"Talleyrand: \"Consent costs nothing today, Sire. "
                f"Tomorrow it is the most expensive thing we have sold — "
                f"entering that war against them would be reneging.\"")
        else:
            message = (
                f"France sponsors {recipient}'s design against {aim} — "
                f"{amount} gold per turn for "
                f"{int(record['expiry_turn']) - int(record['started_turn'])} "
                f"turns. Talleyrand: \"Their grievance now marches on our "
                f"coin. Turning on them before it lapses would be "
                f"reneging, Sire.\"")
        return {"success": True, "message": message,
                "sponsorship": dict(record), "new_state": game_state}

    def _execute_buy_off_design(self, command: Dict, game_state: Dict) -> Dict:
        """D5-1: compensation — buy off a design aimed at France('s
        sphere). The price is derived and NAMED (D4 — no fog); paying it
        suspends the design and mints the §3.3 standing expectation."""
        from backend.game_logic.instruments import (
            INSTRUMENT_DP_COST,
            compute_buyoff_price,
            create_compensation_bargain,
        )
        from backend.game_logic.intent import get_nation_intent

        world, target, error = self._instrument_preflight(command, game_state)
        if error:
            return error
        if not target:
            return {
                "success": False,
                "message": ("Which court, Sire? Its page in the Cabinet (F1) carries "
                            "Buy Off Their Design, with its price."),
            }
        # Review fix (the instant-self-renege trap): buying off a court
        # France is at war with would brand FRANCE the breaker on the
        # next pass — the mint refuses honestly instead.
        player = getattr(world, "player_nation", "France")
        if world.is_at_war(player, target):
            # PC-X29 (S14 part 1): the peace-table road named where it
            # exists — the promise had no table road behind it.
            from backend.game_logic.compensation import peace_table_road
            road = peace_table_road(world, payer=player, court=target)
            return {
                "success": False,
                "message": (f"Talleyrand: \"We are at WAR with {target}, "
                            f"Sire — not across a battlefield: "
                            f"{road}.\""),
            }

        view = get_nation_intent(target, world)
        if view.want_id is None:
            return {
                "success": False,
                "message": (f"Talleyrand: \"{target} wants nothing that "
                            f"gold can put to sleep, Sire.\""),
            }
        if view.survival:
            return {
                "success": False,
                "message": (f"Talleyrand: \"{target} fights for its "
                            f"existence — there is no price on that.\""),
            }
        price = compute_buyoff_price(world, target)
        player = getattr(world, "player_nation", "France")

        raw_text = (command.get("raw_input")
                    or command.get("original_command")
                    or command.get("raw_command") or "").lower()
        offered = self._scan_amount(raw_text)
        if offered is not None and offered < price:
            return {
                "success": False,
                "message": (f"Talleyrand: \"{offered} gold will not move "
                            f"them, Sire. Their price is {price} — the "
                            f"weight of the design sets it.\""),
            }
        amount = price if offered is None else offered

        # S14E-X157: gated against the CHEST (the treasury less the recurring
        # settlement payments owed - `instruments.chest_of`), the figure the
        # quote's "would hold N after" and the Congress's levers name; the
        # charge below still comes out of the coffers.
        from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
        treasury, chest = chest_of(world, player)
        if chest < amount:
            return {
                "success": False,
                "message": (f"Their price is {amount} gold; the treasury "
                            f"holds {chest}"
                            f"{' gold' + FREE_OF_OBLIGATIONS if chest < treasury else ''}. "
                            f"Talleyrand: \"We cannot "
                            f"afford their appetite today, Sire.\""),
            }

        # S14E-26: the price is quoted before it is paid — free, after every
        # refusal above; "Buy it off" reissues the order confirmed.
        from backend.commands.reforms_executor import _confirmed
        if not _confirmed(command):
            from backend.game_logic.instruments import buyoff_quote
            return self._quote_instrument(
                world, command,
                message=buyoff_quote(world, player, target,
                                     title=str(view.want_title or view.want_id),
                                     amount=amount),
                confirm_label="Buy it off",
                # the quoted figure rides the confirmed line: a price that
                # moved since the quote is refused ("will not move them"),
                # never charged at a number the player was not shown.
                confirm_line=f"buy off {target}, {int(amount)} gold",
                aliases=("yes", "buy", "buy off", "confirm"))

        world.diplomatic_points -= INSTRUMENT_DP_COST
        world.nation_gold[player] = treasury - amount
        world.nation_gold[target] = int(
            world.nation_gold.get(target, 0)) + amount
        # IQ1-2 (3): buying off a design is a player purchase. The RECIPIENT
        # side is a receipt, not a spend, so only the payer is recorded.
        world.record_gold_spent(player, int(amount))
        result = create_compensation_bargain(
            world, payer=player, recipient=target,
            design_id=view.want_id, granted={"gold": amount})
        message = (
            f"{target}'s design — {view.want_title} — is bought off for "
            f"{amount} gold. Talleyrand: \"The want sleeps, Sire; it does "
            f"not die. The bargain is a hostage we have given — renege on "
            f"it and it returns the heavier.\"")
        return {"success": True, "message": message,
                "bargain": dict(result["record"]), "new_state": game_state}

    # ════════════════════════════════════════════════════════════
    # GE-3 "THE CONGRESS OF PARIS" (docs/ENDGAME_PLAN.md §2)
    # ════════════════════════════════════════════════════════════

    def _execute_summon_congress(self, command: Dict, game_state: Dict) -> Dict:
        """The summons — 2 DP here (after `congress.summon` succeeds) and
        1 administrative action (charged by the executor's generic ADMIN
        arm, only on success). Refused with the first unmet gate term, at no
        cost. The player's verb only (GR5 — the AI never summons)."""
        from backend.game_logic import congress
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}
        acting = command.get("_acting_nation")
        if acting not in (None, "", getattr(world, "player_nation", None)):
            return {"success": False,
                    "message": "Only the Emperor summons the Congress of Paris."}
        result = congress.summon(world)
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "")}
        world.diplomatic_points = int(world.diplomatic_points) - congress.SUMMON_DP_COST
        result["new_state"] = game_state
        return result

    def _execute_proclaim_design(self, command: Dict, game_state: Dict) -> Dict:
        """VP-1 (docs/VP1_DESIGNS_SPEC.md §3): proclaim a road of the Empire —
        irreversible. The road page's button sends the line; the order QUOTES
        first, free (the Laws' quote-then-confirm on the clarification
        channel): the price, the teeth and that it cannot be undone; the
        option reissues it confirmed. 2 DP here, after `proclaim` succeeds;
        the administrative action by the executor's generic ADMIN arm, only
        on success. Refused with `price_refusal`'s sentence at no cost. The
        player's verb only (no AI code reads or writes the designs)."""
        from backend.game_logic import imperial_designs as ID
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}
        acting = command.get("_acting_nation")
        if acting not in (None, "", getattr(world, "player_nation", None)):
            return {"success": False,
                    "message": "Only the Emperor proclaims the designs of the Empire."}
        if not ID.armed(world):
            return {"success": False, "message": ID.proclaim_refusal(world, "")}
        words = str(command.get("target") or command.get("raw_input") or "")
        road_id = ID.resolve_road(world, words)
        if not road_id:
            listing = "; ".join(f"{r.get('title')} ({r.get('proclamation')})"
                                for r in ID.roads(world))
            return {"success": False, "message": (
                f"Which road, Sire? The Empire's roads are {listing} — the road "
                f"page in the Cabinet ({ID.DESIGNS_CONTROL}) proclaims one.")}
        refusal = ID.price_refusal(world, road_id)
        if refusal:
            return {"success": False, "message": refusal}
        row = ID.road(world, road_id) or {}
        from backend.commands.reforms_executor import _confirmed
        if not _confirmed(command):
            return self._quote_proclamation(world, row, command)
        result = ID.proclaim(world, road_id)
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "")}
        world.diplomatic_points = int(world.diplomatic_points) - ID.PROCLAIM_DP_COST
        teeth = ID.teeth_line(world, row.get("teeth_proclaim") or {})
        designs = " Then ".join(f"{d.get('title')}: {d.get('hint')}"
                                for d in ID.designs_of(row))
        result["message"] = (
            f"{row.get('proclamation')} is proclaimed — {row.get('title')} is the "
            f"Empire's road, and the others are forsworn. {teeth}. {designs} "
            f"The road page: {ID.DESIGNS_CONTROL}.")
        result["events"] = [{"type": "imperial_design", "phase": "proclaimed",
                             "nation": ID.owner(world), "road": road_id}]
        result["new_state"] = game_state
        return result

    def _quote_proclamation(self, world, row: Dict, command: Dict) -> Dict:
        """The proclamation's confirm: the terms first, free. The option
        reissues the order confirmed (`reforms_executor._confirmed`)."""
        from backend.game_logic import imperial_designs as ID
        from backend.display_names import plural
        teeth = ID.teeth_line(world, row.get("teeth_proclaim") or {})
        others = ", ".join(str(r.get("title")) for r in ID.roads(world)
                           if r.get("id") != row.get("id"))
        message = (
            f"{row.get('proclamation')}: {row.get('title')} becomes the Empire's road — "
            f"{plural(ID.PROCLAIM_DP_COST, 'diplomatic point')} and "
            f"{plural(ID.PROCLAIM_ADMIN_COST, 'administrative action')}; {teeth}. "
            f"{others} are forsworn, and this cannot be undone. Proclaim it? (yes / no)")
        command_line = ID.proclaim_command(row)
        return {
            "success": True,
            "free_action": True,
            "state": "awaiting_clarification",
            "type": "clarification",
            "design_confirm": True,
            "marshal": "The Cabinet",
            "original_command": command.get("raw_command", ""),
            "message": message,
            "options": [
                {"label": f"Proclaim {row.get('title')}",
                 "command": f"{command_line} confirmed",
                 "aliases": ["yes", "proclaim", "confirm"]},
                {"label": "Not now", "command": "cancel",
                 "aliases": ["no", "not now", "stand down"]},
            ],
            "action_summary": world.get_action_summary(),
            "game_state": world.get_filtered_game_state_summary(),
        }

    def _execute_decree_act(self, command: Dict, game_state: Dict) -> Dict:
        """VP-1 (S14b part 3, docs/VP1_DESIGNS_SPEC.md §5): decree an Act of the
        Empire — once, on the proclaimed road. The road page's Decree button
        sends the line; the order QUOTES first, free (the Laws' and the
        Proclamation's quote-then-confirm), and the option reissues it
        confirmed. The gold leaves the chest in `imperial_designs.decree`; the
        administrative action is charged by the executor's generic ADMIN arm,
        only on success. Refused with `act_refusal`'s sentence at no cost."""
        from backend.game_logic import imperial_designs as ID
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}
        acting = command.get("_acting_nation")
        if acting not in (None, "", getattr(world, "player_nation", None)):
            return {"success": False,
                    "message": "Only the Emperor decrees the Acts of the Empire."}
        if not ID.armed(world) or not ID.acts(world):
            return {"success": False,
                    "message": "There are no Acts of the Empire in this campaign, Sire."}
        words = str(command.get("target") or command.get("raw_input") or "")
        # AU-3b: "decree <act> by titles" — the Act's second purse, in authority
        words, by_titles = ID.split_titles(words)
        currency = "authority" if by_titles else "gold"
        act_id = ID.resolve_act(world, words)
        if not act_id:
            listing = "; ".join(str(a.get("title")) for a in ID.acts(world))
            return {"success": False, "message": (
                f"Which Act, Sire? The Acts of the Empire are {listing} — each on the "
                f"road page in the Cabinet ({ID.DESIGNS_CONTROL}).")}
        refusal = ID.act_refusal(world, act_id, currency=currency)
        if refusal:
            return {"success": False, "message": refusal}
        row = ID.act(world, act_id) or {}
        from backend.commands.reforms_executor import _confirmed
        if not _confirmed(command):
            return self._quote_act(world, row, command, currency=currency)
        outcome = ID.decree(world, act_id, currency=currency)
        if outcome.get("refusal"):
            return {"success": False, "message": outcome["refusal"]}
        effects = "; ".join(outcome["lines"])
        paid = (f"paid in titles, {outcome['authority']} authority" if currency == "authority"
                else f"{outcome['price']:,} gold paid")
        line = f" {outcome['line']}." if outcome.get("line") else ""
        result = {
            "success": True,
            "message": (f"{outcome['title']} is decreed — {paid}, "
                        f"once and never again{f': {effects}' if effects else ''}.{line} "
                        f"The road page: {ID.DESIGNS_CONTROL}."),
            "events": [{"type": "imperial_design", "phase": "decreed",
                        "nation": ID.owner(world), "act": act_id}],
        }
        result["new_state"] = game_state
        return result

    def _quote_act(self, world, row: Dict, command: Dict, currency: str = "gold") -> Dict:
        """The Act's confirm: the terms first, free — the price the charge takes
        (`act_price`), the effects the decree applies (`act_effect_lines`) and
        the Charges of Empire it lifts (`charges_relief`, the ONE source)."""
        from backend.game_logic import imperial_designs as ID
        price = ID.act_price(world, row)
        effects = "; ".join(ID.act_effect_lines(world, row))
        date = str(row.get("date") or "")
        says = str(row.get("says") or "")
        # S14E-X196 / S14E-D19: the treasury the quote names is the CHEST
        # (`chest_of`), the figure `act_refusal` gates the decree against
        from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
        treasury, chest = chest_of(world, ID.owner(world))
        owed = FREE_OF_OBLIGATIONS if chest < treasury else ""
        relief = (int(world.charges_relief(ID.owner(world), price))
                  if price > 0 and hasattr(world, "charges_relief") else 0)
        relief_note = (f"; the Charges of Empire fall by {relief:,}g a turn" if relief > 0 else "")
        message = (f"{row.get('title')}{f' ({date})' if date else ''}: {says} It costs "
                   f"{price:,} gold and {ID.ACT_ADMIN_COST} administrative action, once"
                   f"{f' — {effects}' if effects else ''}. The treasury holds {chest:,} gold"
                   f"{owed}{relief_note}. Decree it? (yes / no)")
        command_line = ID.decree_command(row)
        label = f"Decree {row.get('title')}"
        if currency == "authority":
            # AU-3b: the titles' quote — the price in authority at the recency
            # rise and the one quote's line; the chest untouched
            from backend.game_logic import standing
            titles = ID.act_titles(row)
            offer = standing.offer(world, ID.owner(world), int(titles.get("authority", 0) or 0))
            message = (f"{titles.get('name') or row.get('title')} — {row.get('title')}"
                       f"{f' ({date})' if date else ''}: {says} It costs {int(offer['price'])} authority and "
                       f"{ID.ACT_ADMIN_COST} administrative action, once"
                       f"{f' — {effects}' if effects else ''}. {offer['line']}. The chest is untouched. "
                       f"Decree it? (yes / no)")
            command_line = ID.titles_command(row)
            label = "Grant the titles"
        return {
            "success": True,
            "free_action": True,
            "state": "awaiting_clarification",
            "type": "clarification",
            "design_confirm": True,
            "marshal": "The Cabinet",
            "original_command": command.get("raw_command", ""),
            "message": message,
            "options": [
                {"label": label,
                 "command": f"{command_line} confirmed",
                 "aliases": ["yes", "decree", "confirm"]},
                {"label": "Not now", "command": "cancel",
                 "aliases": ["no", "not now", "stand down"]},
            ],
            "action_summary": world.get_action_summary(),
            "game_state": world.get_filtered_game_state_summary(),
        }

    def _execute_recognition_sweetener(self, command: Dict, game_state: Dict) -> Dict:
        """§2.4's sweetener — gold laid before a great power at the table:
        +10 per 1,000g, capped at +20, on the instrument verbs' transport
        (1 DP, the named court resolved like every instrument, the treasury
        transfer idiom). Gold past the cap is not taken."""
        from backend.game_logic import congress
        world, target, error = self._instrument_preflight(command, game_state)
        if error:
            return error
        if not target:
            return {"success": False,
                    "message": ("Which court, Sire? Its page in the Cabinet (F1) "
                                "carries Offer Gold for Recognition, with its sums.")}
        raw_text = (command.get("raw_input")
                    or command.get("original_command")
                    or command.get("raw_command") or "")
        # GE-3 review #29: the figure attached to gold in the GUARDED line
        # (`congress.sweetener_amount`), never the first number in the raw
        # text — a negated figure, a turn count or a year was paid as gold.
        amount, refusal = congress.sweetener_amount(raw_text)
        if refusal:
            return {"success": False, "message": refusal}
        if amount is None:
            amount = int(command.get("amount") or 0)
        # S14E-X103 (the S14E-26 sweep): the gold is quoted before it leaves —
        # free, after the table's own refusal; "Lay it" reissues it confirmed.
        from backend.commands.reforms_executor import _confirmed
        if not _confirmed(command):
            why = congress.sweetener_refusal(world, target, int(amount or 0))
            if why:
                return {"success": False, "message": why}
            return self._quote_instrument(
                world, command,
                message=congress.sweetener_quote(world, target, int(amount or 0)),
                confirm_label="Lay the gold",
                confirm_line=f"offer {target} {int(amount or 0)} gold for recognition",
                aliases=("yes", "offer", "lay", "confirm"))
        result = congress.pay_sweetener(world, target, int(amount or 0))
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "")}
        world.diplomatic_points = int(world.diplomatic_points) - congress.SWEETENER_DP_COST
        result["new_state"] = game_state
        return result

    def _execute_guarantee_nation(self, command: Dict, game_state: Dict) -> Dict:
        """D5-3: pledge to defend a court. Deters its coveters (their
        intent weight drops, shown in the ledger); stakes France's
        credibility — abandoning a tested guarantee is the
        guarantee_abandoned grievance."""
        from backend.game_logic.instruments import (
            GUARANTEE_WEIGHT_DETERRENT,
            INSTRUMENT_DP_COST,
            pledge_guarantee,
        )

        world, target, error = self._instrument_preflight(command, game_state)
        if error:
            return error
        if not target:
            return {
                "success": False,
                "message": ("Which court, Sire? Its page in the Cabinet (F1) carries "
                            "Guarantee Their Borders."),
            }
        player = getattr(world, "player_nation", "France")
        if world.is_at_war(player, target):
            return {
                "success": False,
                "message": (f"Talleyrand: \"We are at war with {target}, "
                            f"Sire. A guarantee of one's enemy is a "
                            f"surrender with extra steps.\""),
            }
        vassal_record = (getattr(world, "vassals", {}) or {}).get(target)
        if vassal_record and vassal_record.get("lord") == player:
            # AAR-22 (SR Chunk 2 reserve): the court's printed name,
            # never the raw tag ("KingdomOfItaly is already ...").
            return {
                "success": False,
                "message": (f"{_display_nation(target)} is already under "
                            f"{_nation_adjective(player)} protection "
                            f"as a vassal."),
            }

        # S14E-26: a pledge that already stands is refused BEFORE it is quoted
        # (the mint's own sentence); then the quote — the deterrent, the grace
        # and the wars it would put France on the clock for — and only the
        # confirmed order pledges.
        from backend.commands.reforms_executor import _confirmed
        from backend.game_logic.instruments import (
            already_guarantees, guarantee_quote, guarantors_of)
        if player in guarantors_of(world, target):
            return {"success": False, "message": already_guarantees(player, target)}
        if not _confirmed(command):
            return self._quote_instrument(
                world, command,
                message=guarantee_quote(world, player, target),
                confirm_label="Pledge the guarantee",
                confirm_line=f"guarantee {target}",
                aliases=("yes", "guarantee", "pledge", "confirm"))

        result = pledge_guarantee(world, guarantor=player, protected=target)
        if not result.get("success"):
            return result
        world.diplomatic_points -= INSTRUMENT_DP_COST
        # SRX-17: the court by its printed name, never the raw tag.
        message = (
            f"{_display_nation(player)} guarantees {_display_nation(target)}. "
            f"Every court that covets their "
            f"soil now weighs our army in the scale (their willingness "
            f"falls by {GUARANTEE_WEIGHT_DETERRENT}). Talleyrand: \"A "
            f"guarantee is credibility staked, Sire — if it is tested "
            f"and we do not march, all Europe will know what our word "
            f"weighs.\"")
        return {"success": True, "message": message,
                "guarantee": dict(result["record"]),
                "new_state": game_state}

    def _execute_bind_to_war(self, command: Dict, game_state: Dict) -> Dict:
        """PC-R7 (ii) part 3 — the no-separate-peace bond (Chaumont), France
        the payer: France pays a co-belligerent her own subsidy a turn for the
        term, and the court makes no separate peace with the common enemy
        while France fights on — a separate peace inside the term is a broken
        bargain. The ONE mint the league's paymaster calls (`bond.mint_bond`,
        GR5), refused in its gate's words; 1 DP. The Cabinet's "Bind <court>
        to the War" row carries it (one choice per common enemy)."""
        from backend.game_logic import bond as B
        from backend.game_logic.instruments import INSTRUMENT_DP_COST
        world, target, error = self._instrument_preflight(command, game_state)
        if error:
            return error
        if not target:
            return {"success": False,
                    "message": ("Which court, Sire? An ally's page in the Cabinet (F1) "
                                "carries Bind to the War, one choice for each enemy we share.")}
        player = getattr(world, "player_nation", "France")
        raw_text = (command.get("raw_input") or command.get("original_command")
                    or command.get("raw_command") or "").lower()
        enemy = str(command.get("enemy") or "")
        if not enemy and " against " in raw_text:
            from backend.game_logic.diplomatic_dialogue import get_known_nations
            tail = raw_text.split(" against ", 1)[1]
            enemy = next((n for n in sorted(get_known_nations(world), key=len, reverse=True)
                          if n.lower() in tail), "")
        if not enemy:
            shared = B.shared_enemies(world, player, target)
            if len(shared) == 1:
                enemy = shared[0]
            elif shared:
                return {"success": False,
                        "message": (f"Against which court, Sire — {', '.join(shared[:-1])} or "
                                    f"{shared[-1]}? {target}'s page in the Cabinet carries a "
                                    f"choice for each.")}
            else:
                return {"success": False,
                        "message": f"France and {target} share no war, Sire — there is nothing to bind her to."}
        # S14E-X102 (the S14E-26 sweep): the stream is quoted before it is
        # laid — free, after the gate's own refusal; "Bind" reissues it confirmed.
        from backend.commands.reforms_executor import _confirmed
        if not _confirmed(command):
            why = B.mint_refusal(world, player, target, enemy)
            if why:
                return {"success": False, "message": f"Talleyrand: \"{why}\""}
            return self._quote_instrument(
                world, command,
                message=B.quote_line(world, player, target, enemy),
                confirm_label="Bind them",
                confirm_line=f"bind {target} to the war against {enemy}",
                aliases=("yes", "bind", "confirm"))
        result = B.mint_bond(world, payer=player, member=target, enemy=enemy)
        if not result.get("success"):
            return {"success": False, "message": f"Talleyrand: \"{result.get('message', '')}\""}
        world.diplomatic_points = int(getattr(world, "diplomatic_points", 0) or 0) - INSTRUMENT_DP_COST
        return {"success": True,
                "message": (f"{result['message']} Talleyrand: \"Her word now has a price on it, "
                            f"Sire — and so does ours: the gold must keep coming.\""),
                "bond": dict(result["record"]), "new_state": game_state}

    def _is_pending_objection_dialogue(self, dialogue: Optional[Dict]) -> bool:
        """Return True when the active dialogue is the pre-send objection branch.

        DDB-1: the branch is the draft with its override send and the
        suggestion that APPLIES (`apply_suggestion`); a save from before
        carries the legacy three (`send_suggested`, which now applies too)."""
        if not dialogue:
            return False
        option_actions = {
            str(opt.get("action", "")).strip()
            for opt in dialogue.get("options", [])
        }
        return ({"send_override", "reconsider"}.issubset(option_actions)
                and bool({"apply_suggestion", "send_suggested"} & option_actions))

    @staticmethod
    def _clear_bound_objection(world, dialogue: Optional[Dict]) -> None:
        """DDB-1: a proposal that closes (sent, dropped, set aside) takes the
        objection modal bound to it along — "Not Now" never raises it."""
        popup = getattr(world, "diplomatic_objection_popup", None)
        if not isinstance(popup, dict) or not isinstance(dialogue, dict):
            return
        bound = popup.get("dialogue_id")
        if bound is not None and bound == dialogue.get("dialogue_id"):
            world.diplomatic_objection_popup = None

    def handle_diplomatic_objection_response(
        self,
        choice: str,
        game_state: Dict,
        action: Optional[str] = None,
        target_nation: Optional[str] = None,
        dialogue_id: Optional[int] = None,
    ) -> Dict:
        """Handle the typed Talleyrand objection popup response."""
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "Error: No world state"}

        normalized_choice = str(choice or "").strip().lower()
        if normalized_choice not in {"proceed", "modify", "cancel"}:
            return {
                "success": False,
                "message": "Invalid diplomatic objection choice. Use proceed, modify, or cancel.",
            }

        dialogue = world.pending_diplomatic_dialogue
        # DDB-1: the modal answers the proposal it was raised on. A stale
        # answer (that proposal is no longer the one before the player)
        # changes nothing and says so.
        if (dialogue_id is not None and isinstance(dialogue, dict)
                and self._is_pending_objection_dialogue(dialogue)
                and dialogue.get("dialogue_id") is not None
                and int(dialogue.get("dialogue_id")) != int(dialogue_id)):
            return {
                "success": False,
                "message": ("That proposal is no longer before you, Sire — "
                            "nothing was sent."),
                "diplomatic_dialogue": dialogue,
                "awaiting_diplomatic_response": True,
            }
        if self._is_pending_objection_dialogue(dialogue):
            self._clear_bound_objection(world, dialogue)
            if normalized_choice == "proceed":
                return self.handle_diplomatic_dialogue_response("send_override", game_state)
            if normalized_choice == "modify":
                # DDB-1: back to the draft — nothing sent, no DP spent,
                # nothing in transit; Harsher / More generous / Adjust and
                # Talleyrand's draft stand on it.
                return {
                    "success": True,
                    "message": "Very well, Sire. The draft is before you again — nothing has been sent.",
                    "diplomatic_dialogue": dialogue,
                    "awaiting_diplomatic_response": True,
                }

            world.dialogue_manager.pop()
            return {
                "success": True,
                "message": "Very well, Sire. The proposal is cancelled.",
                "suppress_proposal_result_popup": True,
            }

        popup_action = str(action or "").strip().lower()
        popup_target = str(
            target_nation or (dialogue or {}).get("target_nation", "")
        ).strip()

        if normalized_choice == "modify":
            return {
                "success": True,
                "message": "Very well, Sire. Reconsider the matter and issue your orders anew.",
            }

        if normalized_choice == "cancel":
            return {
                "success": True,
                "message": "Very well, Sire. The matter is set aside.",
                "suppress_proposal_result_popup": True,
            }

        if popup_action == "diplomatic_declare_war":
            if not popup_target:
                return {"success": False, "message": "No target nation specified."}
            # The popup itself has already been popped by the passthrough that
            # DELIVERED it, so read the transient context stashed when the
            # objection was raised (July 25, 2026 declare-war soft-lock).
            ctx = getattr(world, "_declare_war_objection_context", None) or {}
            if str(ctx.get("target_nation") or "") != popup_target:
                ctx = {}
            popup_war_obj = (
                ctx.get("war_objective")
                or (world.diplomatic_objection_popup or {}).get("war_objective")
            )
            popup_treaty_resolved = bool(
                ctx.get("_treaty_warning_resolved")
                or (world.diplomatic_objection_popup or {}).get("_treaty_warning_resolved")
            )
            world._declare_war_objection_context = None
            return self._execute_diplomatic_declare_war(
                {"target_nation": popup_target, "confirmed_objection": True,
                 "war_objective": popup_war_obj,
                 # PC-R7 (ii) part 2: the war's articles ride the context
                 "declared_terms": list(ctx.get("declared_terms") or []),
                 "_treaty_warning_resolved": popup_treaty_resolved},
                world,
            )

        if popup_action == "diplomatic_ultimatum":
            if not popup_target:
                return {"success": False, "message": "No target nation specified."}
            return self._execute_diplomatic_ultimatum(
                {"target_nation": popup_target, "confirmed_objection": True},
                world,
            )

        return {
            "success": False,
            "message": "No diplomatic objection is awaiting that response, Sire.",
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC PROPOSAL
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_proposal(self, diplomatic_data: Dict, world) -> Dict:
        """Handle a diplomatic proposal command. Generates dialogue for player choice."""
        from backend.game_logic.diplomatic_dialogue import (
            classify_diplomatic_intent, generate_dialogue, get_known_nations,
        )
        from backend.game_logic.diplomacy import get_dp_cost, get_transition_dp_cost

        target_nation = diplomatic_data.get("target_nation")

        if not target_nation:
            # No target — ask which nation
            from backend.display_names import display_nation
            # §11.8 stage 3 — a formed nation is addressed by its NEW name on
            # the very surface the player uses to talk to it.
            from backend.game_logic.formations import formed_display_name
            known_nations = sorted(get_known_nations(world))
            player_nation = get_player_nation(world)
            target_options = []
            for known_nation in known_nations:
                state_label = world.get_diplomatic_state(player_nation, known_nation).replace("_", " ").title()
                target_options.append({
                    "label": formed_display_name(world, known_nation),
                    "description": f"Current state: {state_label}.",
                    "action": "expand_options",
                    "terms": {"target_nation": known_nation},
                })

            world.dialogue_manager.open_flow({
                "type": "proposal_options",
                "target_nation": "",
                "talleyrand_text": (
                    "Sire, which nation shall I approach? Our diplomatic landscape includes "
                    + ", ".join(formed_display_name(world, n) for n in known_nations)
                    + "."
                ),
                "options": target_options,
                "context": {},
                "turn_created": int(world.current_turn),
                "blocking": False,
            })
            return {
                "success": True,
                "message": world.pending_diplomatic_dialogue["talleyrand_text"],
                "diplomatic_dialogue": world.pending_diplomatic_dialogue,
            }

        # §4a: Proposal for current or lower state pre-check
        from backend.game_logic.diplomacy import _UPGRADE_ORDER
        current_diplo_state = world.get_diplomatic_state(world.player_nation, target_nation) if target_nation else "PEACE"
        _state_map_4a = {"peace": "PEACE", "alliance": "ALLIANCE", "defensive_alliance": "DEFENSIVE_ALLIANCE",
                         "non_aggression": "NON_AGGRESSION", "open_borders": "OPEN_BORDERS",
                         "armistice": "ARMISTICE", "vassalage": "VASSAL"}
        proposal_type_raw = diplomatic_data.get("proposal_type")
        if proposal_type_raw:
            target_diplo_state = _state_map_4a.get(proposal_type_raw, "")
            if target_diplo_state in _UPGRADE_ORDER and current_diplo_state in _UPGRADE_ORDER:
                if _UPGRADE_ORDER.index(target_diplo_state) <= _UPGRADE_ORDER.index(current_diplo_state):
                    from backend.display_names import STATE_DISPLAY as _STATE_DISPLAY_NAMES
                    display = _STATE_DISPLAY_NAMES.get(current_diplo_state, current_diplo_state)
                    return {
                        "success": False,
                        "message": f"We already have {display} with {_court_named(world, target_nation)}. "
                                   f"Talleyrand sees no purpose in proposing what we already possess.",
                    }

        # Check proposal cooldown
        # FA-95: the no-target arm above imports this inside its own branch,
        # which does not reach here — and both refusals below printed the raw
        # machine key, so a formed nation was addressed by a name it no
        # longer has.
        # S14G-X35: the two cooldown refusals (FA-95's turns-remaining words
        # among them) are `proposal_cooldown_refusal`, the ONE predicate the
        # confirm's send reads too.
        proposal_type = diplomatic_data.get("proposal_type")
        _cooldown_refusal = proposal_cooldown_refusal(world, target_nation, proposal_type)
        if _cooldown_refusal:
            return {"success": False, "message": _cooldown_refusal}

        if proposal_type == "vassalage":
            # S14D-X12 (October 23, 2026): the typed ask meets the state gate
            # BEFORE the confirm — the Cabinet's row is disabled with this same
            # sentence (one source, `VASSAL_STATE_REASON`); it used to open a
            # 3-DP confirm that failed only at send.
            from backend.game_logic.diplomacy import VASSAL_MIN_STATES, VASSAL_STATE_REASON
            if current_diplo_state not in VASSAL_MIN_STATES:
                return {
                    "success": False,
                    "message": (f"Talleyrand will not carry it, Sire: vassalage for "
                                f"{_court_named(world, target_nation)} "
                                f"{VASSAL_STATE_REASON[0].lower() + VASSAL_STATE_REASON[1:]}."),
                    "diplomatic_dialogue": None,
                    "awaiting_diplomatic_response": False,
                }
            from backend.game_logic.diplomacy import check_vassalage_power_cap
            cap = check_vassalage_power_cap(world, world.player_nation, target_nation)
            if not cap["allowed"]:
                return {
                    "success": False,
                    "message": f"Cannot vassalize {_court_named(world, target_nation)}: {cap['reason']}.",
                    "diplomatic_dialogue": None,
                    "awaiting_diplomatic_response": False,
                }

        # Check DP (with jump cost for multi-step transitions)
        dp_action = f"propose_{proposal_type}" if proposal_type else "propose_peace"
        talleyrand = get_player_diplomat(world)
        skill = talleyrand.skill if talleyrand else 5
        # R98: Compute cumulative DP for jump transitions
        _state_map = {"peace": "PEACE", "alliance": "ALLIANCE", "defensive_alliance": "DEFENSIVE_ALLIANCE",
                      "non_aggression": "NON_AGGRESSION", "open_borders": "OPEN_BORDERS",
                      "armistice": "ARMISTICE", "vassalage": "VASSAL"}
        current_diplo = world.get_diplomatic_state(world.player_nation, target_nation) if target_nation else "PEACE"
        target_diplo = _state_map.get(proposal_type, "PEACE") if proposal_type else "PEACE"
        jump_cost = get_transition_dp_cost(current_diplo, target_diplo)
        cost = get_dp_cost(dp_action, skill, transition_base=jump_cost)
        if world.diplomatic_points < cost:
            # Notification: DP insufficient (Session 8C)
            from backend.notifications import (
                create_notification, NotificationPriority, DP_INSUFFICIENT,
            )
            world.notifications.add(create_notification(
                DP_INSUFFICIENT,
                NotificationPriority.NORMAL,
                "Insufficient DP",
                f"Insufficient diplomatic points. {int(cost)} DP required, {int(world.diplomatic_points)} available.",
                int(world.current_turn),
            ))
            return {
                "success": False,
                "message": f"Insufficient Diplomatic Points. This proposal costs {int(cost)} DP, but we only have {int(world.diplomatic_points)}.",
                "diplomatic_dialogue": None,
                "awaiting_diplomatic_response": False,
            }

        # Classify intent and generate dialogue
        intent = classify_diplomatic_intent(diplomatic_data, world)
        dialogue = generate_dialogue(intent, diplomatic_data, world)

        # Set pending dialogue
        world.dialogue_manager.open_flow(dialogue)

        return {
            "success": True,
            "message": dialogue.get("talleyrand_text", ""),
            "diplomatic_dialogue": dialogue,
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC MISSION
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_mission(self, diplomatic_data: Dict, world) -> Dict:
        """Handle a diplomatic mission command."""
        from backend.game_logic.diplomatic_dialogue import (
            generate_mission_dialogue, MISSION_DP_COSTS,
        )

        target_nation = diplomatic_data.get("target_nation")
        mission_type = diplomatic_data.get("mission_type")

        # IQ-4 S3e: the recall is read BEFORE the not-target short-circuit,
        # so a bare "Talleyrand, cancel mission" recalls the live mission.
        if mission_type == "CANCEL":
            return self._recall_mission(target_nation, world)

        if not target_nation or not mission_type:
            dialogue = generate_mission_dialogue(diplomatic_data, world)
            # Aug 23, 2026: `preempt`, not `replace` — a player-initiated
            # read-out must never DESTROY the dialogue it displaces. Same
            # defect fixed for the advisory; measured here too (one queued
            # Saxony letter, mailbox 1 -> 0). The wizard-step `replace(`
            # calls elsewhere in this file are correct: they replace the
            # wizard's OWN dialogue with its next step.
            world.dialogue_manager.preempt(dialogue)
            return {
                "success": True,
                "message": dialogue.get("talleyrand_text", ""),
                "diplomatic_dialogue": dialogue,
            }

        # SR-2b (AAR-21 / CRT-8's mission half, September 26, 2026): the
        # Cabinet's rules on the typed road — the ground before the price.
        # `mission_state_refusal` mirrors the wizard's per-state rows so a
        # mission is offered on both roads or neither; measured, this road
        # courted a court AT WAR ("Talleyrand begins efforts to improve
        # relations with Britain", the AAR turn 17).
        from backend.game_logic.diplomatic_dialogue import mission_state_refusal
        _state_refusal = mission_state_refusal(world, target_nation, mission_type)
        if _state_refusal:
            return {
                "success": False,
                "message": _state_refusal,
                "diplomatic_dialogue": None,
                "awaiting_diplomatic_response": False,
            }

        # Check DP
        cost = MISSION_DP_COSTS.get(mission_type, 1)
        if world.diplomatic_points < cost:
            # Notification: DP insufficient (Session 8C)
            from backend.notifications import (
                create_notification as _cn, NotificationPriority as _NP, DP_INSUFFICIENT as _DPI,
            )
            world.notifications.add(_cn(
                _DPI, _NP.NORMAL, "Insufficient DP",
                f"Insufficient diplomatic points. {int(cost)} DP required, {int(world.diplomatic_points)} available.",
                int(world.current_turn),
            ))
            return {
                "success": False,
                "message": f"Insufficient DP for this mission. Costs {int(cost)} DP per turn.",
                "diplomatic_dialogue": None,
                "awaiting_diplomatic_response": False,
            }

        # Generate mission confirmation dialogue
        dialogue = generate_mission_dialogue(diplomatic_data, world)
        # Aug 23, 2026: `preempt`, not `replace` — a player-initiated
        # read-out must never DESTROY the dialogue it displaces. Same
        # defect fixed for the advisory; measured here too (one queued
        # Saxony letter, mailbox 1 -> 0). The wizard-step `replace(`
        # calls elsewhere in this file are correct: they replace the
        # wizard's OWN dialogue with its next step.
        world.dialogue_manager.preempt(dialogue)
        return {
            "success": True,
            "message": dialogue.get("talleyrand_text", ""),
            "diplomatic_dialogue": dialogue,
        }

    def _recall_mission(self, target_nation: Optional[str], world) -> Dict:
        """IQ-4 S3e: recall Talleyrand — free, and honest about which court.

        A bare recall ends the live mission. A named court that is not the
        mission's own is refused, naming the real one (the old path cleared
        whatever ran). A completed mission is a RECORD (`mission_is_live`),
        not something to recall. In transit he keeps carrying the proposal:
        only the mission ends.
        """
        from backend.display_names import display_nation
        from backend.game_logic.diplomatic_dialogue import (
            mission_is_live, record_mission_end,
        )
        existing = getattr(world, 'active_diplomatic_mission', None)
        if not existing:
            return {"success": False,
                    "message": "There is no active diplomatic mission to cancel."}
        real = str(existing.get("target", "") or "")
        real_display = display_nation(real) if real else "an unknown court"
        if not mission_is_live(world):
            return {
                "success": False,
                "message": (f"Talleyrand has no mission running — his last, in "
                            f"{real_display}, is already done."),
            }
        if target_nation and target_nation != real:
            return {
                "success": False,
                "message": (f"Talleyrand is in {real_display}, not "
                            f"{display_nation(target_nation)}. Recall him from "
                            f"{real_display}, or leave him to his work."),
            }
        snapshot = dict(existing)
        world.active_diplomatic_mission = None
        if getattr(world, 'talleyrand_state', '') != "IN_TRANSIT":
            world.talleyrand_state = "IDLE"
        record_mission_end(world, snapshot, "recalled")
        return {
            "success": True,
            "message": f"Talleyrand's mission to {real_display} has been cancelled.",
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC FEASIBILITY
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_feasibility(self, diplomatic_data: Dict, world) -> Dict:
        """Handle a feasibility check (0 DP cost).

        R31: Enhanced with numerical component breakdown from calculate_acceptance().
        """
        from backend.game_logic.diplomatic_dialogue import generate_feasibility_dialogue
        from backend.game_logic.diplomacy import calculate_acceptance

        dialogue = generate_feasibility_dialogue(diplomatic_data, world)
        # Aug 23, 2026: `preempt`, not `replace` — a player-initiated
        # read-out must never DESTROY the dialogue it displaces. Same
        # defect fixed for the advisory; measured here too (one queued
        # Saxony letter, mailbox 1 -> 0). The wizard-step `replace(`
        # calls elsewhere in this file are correct: they replace the
        # wizard's OWN dialogue with its next step.
        world.dialogue_manager.preempt(dialogue)

        # R31: Run acceptance formula to get component breakdown
        target_nation = diplomatic_data.get("target_nation", "")
        proposal_type = diplomatic_data.get("proposal_type", "peace")
        acceptance_breakdown = None
        if target_nation:
            hypothetical = {
                "type": proposal_type,
                "proposer_nation": get_player_nation(world),
                "target_nation": target_nation,
                "sweeteners": [],
                "demands": [],
                "clauses": [],
            }
            acceptance_result = calculate_acceptance(hypothetical, world)
            acceptance_breakdown = {
                "score": int(acceptance_result.get("score", 0)),
                "outcome": acceptance_result.get("outcome", "REJECT"),
                "components": acceptance_result.get("components", {}),
            }

        # Dispatch event (Session 8D)
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(world, "diplomatic_feasibility_report",
                            {"difficulty_tier": dialogue.get("context", {}).get("difficulty_tier", "unknown"),
                             "hint": "", "nation": target_nation}, "always")

        result = {
            "success": True,
            "message": dialogue.get("talleyrand_text", ""),
            "diplomatic_dialogue": dialogue,
        }
        if acceptance_breakdown:
            result["acceptance_breakdown"] = acceptance_breakdown
        return result

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC ADVISORY
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_advisory(self, diplomatic_data: Dict, world) -> Dict:
        """Handle advisory questions via diplomatic_advisory.py."""
        from backend.game_logic.diplomatic_advisory import (
            detect_advisory_type, generate_advisory,
        )

        target_nation = diplomatic_data.get("target_nation", "")
        raw_text = diplomatic_data.get("raw_text", "")

        # Detect advisory subtype from player's question text
        advisory_type = detect_advisory_type(raw_text) if raw_text else None
        if not advisory_type:
            # Default based on whether a nation was mentioned
            advisory_type = "assess_nation" if target_nation else "compare_threats"

        dialogue = generate_advisory(target_nation or None, advisory_type, world)
        # Aug 23, 2026: `replace()` DESTROYED whatever held the active slot.
        # Reproduced at unit level: an envoy waiting in the slot, the player
        # asks Talleyrand to assess the situation, and the envoy is gone —
        # current=advisory, queue=0, mailbox=0. Asking your foreign minister a
        # question must never lose a letter. `preempt()` surfaces the counsel
        # immediately and returns the displaced dialogue through normal queue
        # promotion. Scoped to this call site deliberately: `replace()` has 37
        # callers and is also the enrichment and wizard-step seam, so a broad
        # swap needs its own census.
        world.dialogue_manager.preempt(dialogue)
        return {
            "success": True,
            "message": dialogue.get("talleyrand_text", ""),
            "diplomatic_dialogue": dialogue,
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC BREAK TREATY
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_break(self, diplomatic_data: Dict, world) -> Dict:
        """Handle break treaty command. Costs 1 DP.

        Commitment-bearing states (NON_AGGRESSION / DEFENSIVE_ALLIANCE /
        ALLIANCE / VASSAL / OPEN_BORDERS) show a reliability-preview
        confirmation dialogue before the break, matching the pre-choice
        legibility rule in RELIABILITY_COMMITMENTS_SPEC §9.10.
        """
        from backend.game_logic.diplomacy import (
            break_treaty,
            get_treaty_breach_preview,
            _build_breach_warnings,
            _allocate_episode_id,
            COMMITMENT_STATES,
        )

        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            return {
                "success": False,
                "message": f"Sire, which nation's treaty shall I break? Specify: {_specify_courts(world)}.",
            }

        player = world.player_nation
        pair_key = world._make_diplo_key(player, target_nation)

        # §4c: Pre-validate treaty exists with Talleyrand-voiced message
        active_treaties = getattr(world, 'active_treaties', {})
        if pair_key not in active_treaties:
            # CQ-36 / CRT-8 (Oct 3, 2026): a boot bond with no treaty record
            # is refused by its true name, and the lever that moves it is
            # named — the same sentence the Cabinet's dimmed row carries.
            from backend.game_logic.diplomacy import COMMITMENT_STATES as _CS
            _state = world.get_diplomatic_state(player, target_nation)
            if _state in _CS:
                _pretty = str(_state).replace("_", " ").lower()
                return {
                    "success": False,
                    "message": (f"Our {_pretty} with {_court_named(world, target_nation)} is a bond of 1805, "
                                f"not a treaty of ours, Your Excellency — there is nothing "
                                f"to break. The Cabinet's Downgrade (F1 → "
                                f"{_court_named(world, target_nation)} → Downgrade) loosens it."),
                }
            return {
                "success": False,
                "message": f"There is no treaty with {_court_named(world, target_nation)} to break, Your Excellency.",
            }

        confirmed = bool(diplomatic_data.get("confirmed_break"))
        current_state = world.get_diplomatic_state(player, target_nation)
        treaty = active_treaties.get(pair_key) or {}

        if not confirmed and current_state in COMMITMENT_STATES:
            preview_episode_id = _allocate_episode_id(world)
            breach_preview = get_treaty_breach_preview(
                world,
                player,
                target_nation,
                treaty=treaty,
                end_reason_action="manual_break",
                fault_nation=player,
                episode_id=preview_episode_id,
            )
            warnings = _build_breach_warnings(breach_preview)
            treaty_type_display = breach_preview["treaty_type_display"]
            confirm_text = (
                f"Sire, breaking the {treaty_type_display} with {_court_named(world, target_nation)} "
                f"without offering release will mark us as oath-breakers. "
                f"Shall I proceed?"
            )
            from backend.game_logic import standing as _standing   # AU-8: the word broken, priced here too
            confirm_text += _standing.breach_confirm_clause(world, player)
            # IGR-A2: `warnings` rides the dialogue and the popup renders it
            # under "Political Context:" — never inline it here as well.
            world.dialogue_manager.open_flow({
                "type": "force_break_treaty_confirmation",
                "target_nation": target_nation,
                "message": confirm_text,
                "talleyrand_text": confirm_text,
                "origin_episode_id": preview_episode_id,
                "breach_preview": breach_preview,
                "warnings": warnings,
                "options": [
                    {"label": "Proceed — break the treaty", "action": "force_break_treaty",
                     "target_nation": target_nation},
                    {"label": "Reconsider", "action": "reconsider"},
                ],
                "turn_created": int(world.current_turn),
                "blocking": True,
            })
            return {
                "success": True,
                "message": confirm_text,
                "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                "awaiting_diplomatic_response": True,
                "warnings": warnings,
            }

        result = break_treaty(
            pair_key,
            player,
            world,
            origin_episode_id=diplomatic_data.get("origin_episode_id"),
        )

        # R23: Marshal trust reactions for treaty broken
        if result.get("success"):
            self._apply_diplomatic_trust_reactions(world, "treaty_broken", target_nation)

        return result

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC DOWNGRADE
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_downgrade(self, diplomatic_data: Dict, world) -> Dict:
        """Handle voluntary downgrade command. Costs 1 DP per downgrade step."""
        from backend.game_logic.diplomacy import execute_downgrade

        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            return {
                "success": False,
                "message": f"Sire, which nation's relations shall I downgrade? Specify: {_specify_courts(world)}.",
            }

        player = world.player_nation

        # §4d: Pre-validate not already at minimum downgradable state
        from backend.game_logic.diplomacy import _DOWNGRADE_ORDER
        current_state = world.get_diplomatic_state(player, target_nation)
        if current_state not in _DOWNGRADE_ORDER:
            return {
                "success": False,
                "message": f"Our relations with {_court_named(world, target_nation)} are already at their most basic level.",
            }
        idx = _DOWNGRADE_ORDER.index(current_state)
        if idx >= len(_DOWNGRADE_ORDER) - 1:
            return {
                "success": False,
                "message": f"Our relations with {_court_named(world, target_nation)} are already at their most basic level.",
            }

        # Check DP before calling (execute_downgrade doesn't check DP itself)
        dp_cost = 1
        if world.diplomatic_points < dp_cost:
            return {
                "success": False,
                "message": f"Insufficient Diplomatic Points. Downgrade costs {dp_cost} DP, but we only have {int(world.diplomatic_points)}.",
                "diplomatic_dialogue": None,
                "awaiting_diplomatic_response": False,
            }

        result = execute_downgrade(world, player, target_nation)
        if result.get("success"):
            # Deduct DP (execute_downgrade returns dp_cost but doesn't deduct)
            world.diplomatic_points -= dp_cost
        return result

    # ════════════════════════════════════════════════════════════════════════════════
    # MAKE AMENDS (Memory and Pressure v2.4.3 — B-B7 standard + B-B4 grievance)
    # Standard variant: spec §8.6.1 (strike-clearing, 200g + 1 DP).
    # Grievance variant: spec §8.6.1a (grievance-flag-clearing, 400g + 2 DP).
    # Both variants share `reparations_cooldown` (one Make Amends per pair
    # per 10 turns regardless of variant) and the same three emit surfaces.
    # ════════════════════════════════════════════════════════════════════════════════

    # Cost contract is authored in spec §8.6.1 / §8.6.1a; duplicated here so
    # callers and tests read the same constants the executor enforces.
    _MAKE_AMENDS_GOLD_COST = 200
    _MAKE_AMENDS_DP_COST = 1
    _MAKE_AMENDS_COOLDOWN_TURNS = 10
    _MAKE_AMENDS_RELIABILITY_REWARD = 2
    _MAKE_AMENDS_RELATION_REWARD = 5
    # B-B4 grievance-variant costs and rewards (§8.6.1a).
    _MAKE_AMENDS_GRIEVANCE_GOLD_COST = 400
    _MAKE_AMENDS_GRIEVANCE_DP_COST = 2
    _MAKE_AMENDS_GRIEVANCE_RELIABILITY_REWARD = 3
    _MAKE_AMENDS_GRIEVANCE_RELATION_REWARD = 8
    # Severity ordering for the "lowest-severity active strike" fallback when
    # no matured strike is available. Lower ordinal = shorter decay interval =
    # the gentlest strike to consume first. Matches spec §8.6 decay buckets
    # (`low=6`, `medium=8`, `high=10` turns).
    _STRIKE_SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2}
    # Spec §8.6.1 design intent: "the target's named diplomat answers in the
    # result text". Voice Bible §Minimum cast coverage commits one
    # acknowledgment line per foreign court. Keys are the diplomat's name so
    # the lookup is stable even if scenario data later renames a diplomat.
    _AMENDS_ACKNOWLEDGMENT_LINES = {
        "Castlereagh": "The gesture is noted. Its execution will be observed.",
        "Hardenberg": "Prussia records the gesture. France will now prove that it meant it.",
        "Metternich": "Austria acknowledges the courtesy. One adjusts one's estimates accordingly.",
        "Einsiedel": (
            "Saxony is grateful for the gesture, and would be glad to believe "
            "such wounds may in fact be repaired."
        ),
    }

    def _amends_quote(self, diplomatic_data: Dict, world, target_nation: str, *,
                      grievance: bool):
        """S14E-X105 (the S14E-26 sweep): the reparations' QUOTE — None when the
        order is confirmed, else the free clarification (the instruments'
        envelope): the price as the executor charges it, what it clears, the
        rewards, the cooldown, the chest after. Every figure is the class
        constant the success path applies (`_amends_costs` reads the same)."""
        from backend.commands.reforms_executor import _confirmed
        from backend.display_names import plural
        raw = (diplomatic_data.get("raw_text") or diplomatic_data.get("raw_input") or "")
        if _confirmed({"raw_input": raw, "confirmed": diplomatic_data.get("confirmed")}):
            return None
        if grievance:
            gold, dp = self._MAKE_AMENDS_GRIEVANCE_GOLD_COST, self._MAKE_AMENDS_GRIEVANCE_DP_COST
            reliability = self._MAKE_AMENDS_GRIEVANCE_RELIABILITY_REWARD
            relation = self._MAKE_AMENDS_GRIEVANCE_RELATION_REWARD
            clears = f"{_display_nation(target_nation)}'s oldest grievance against us"
            line = f"make amends with {target_nation} for the abandoned alliance"
        else:
            gold, dp = self._MAKE_AMENDS_GOLD_COST, self._MAKE_AMENDS_DP_COST
            reliability = self._MAKE_AMENDS_RELIABILITY_REWARD
            relation = self._MAKE_AMENDS_RELATION_REWARD
            clears = f"one strike on {_display_nation(target_nation)}'s record against us"
            line = f"make amends with {target_nation}"
        # S14E-X186: the chest after is the CHEST's (`instruments.chest_of`), the
        # figure `amends_gold_refusal` gates on and the Cabinet row reads
        from backend.game_logic.instruments import FREE_OF_OBLIGATIONS, chest_of
        treasury, chest = chest_of(world, world.player_nation)
        owed = FREE_OF_OBLIGATIONS if chest < treasury else ""
        message = (
            f"Make amends with {_display_nation(target_nation)}"
            f"{' for the abandoned alliance' if grievance else ''}: {int(gold):,} gold and "
            f"{plural(dp, 'diplomatic point')}. It clears {clears}; our reliability "
            f"+{int(reliability)} and relations +{int(relation)}, and the pair cannot be mended "
            f"again for {plural(self._MAKE_AMENDS_COOLDOWN_TURNS, 'turn')}. The treasury holds "
            f"{chest:,} gold{owed} and would hold {chest - int(gold):,} after. Make amends? (yes / no)")
        return self._quote_instrument(
            world, {"raw_command": diplomatic_data.get("raw_command", "")},
            message=message, confirm_label="Make amends", confirm_line=line,
            aliases=("yes", "make amends", "confirm"))

    def _execute_make_amends(self, diplomatic_data: Dict, world) -> Dict:
        """Handle Make Amends command (B-B7 standard §8.6.1 / B-B4 grievance §8.6.1a).

        Standard variant spends 200g + 1 DP to remove one active victim-side
        strike against `target_nation` (reliability +2, relation +5).

        Grievance variant (parser phrase `for the abandoned alliance`)
        spends 400g + 2 DP to remove one active victim-side grievance flag
        (reliability +3, relation +8). The two variants are DISTINCT
        invocations — removing a grievance flag does NOT clear standalone
        strikes, and clearing a standalone strike does NOT clear a
        grievance flag (spec §8.6.1a "Standalone strikes coexisting with
        grievance flag" clause).

        Both variants share the 10-turn per-pair `reparations_cooldown`.

        Refusals are Talleyrand-voiced advisories per the four §8.6.1 /
        §8.6.1a conditions. Enemy AI does NOT invoke this action in v0.1
        (France-only actor).
        """
        amends_variant = str(
            diplomatic_data.get("amends_variant") or "standard"
        ).lower()
        if amends_variant == "grievance":
            return self._execute_make_amends_grievance_variant(
                diplomatic_data, world,
            )

        from backend.display_names import AMENDS_REFUSAL_DISPLAY
        from backend.game_logic.diplomacy import (
            _allocate_episode_id,
            _betrayal_key,
            _NON_WAR_TREATY_STATES,
        )
        from backend.game_logic.dispatch import queue_dispatch_event
        from backend.notifications import (
            AMENDS_OFFERED,
            NotificationPriority,
            create_notification,
        )

        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            return {
                "success": False,
                "message": (
                    "Sire, with which nation shall I arrange reparations? "
                    f"Specify: {_specify_courts(world)}."
                ),
            }

        player = world.player_nation
        if target_nation == player:
            # Spec §8.6.1 non-goal: "no self-directed use".
            return {
                "success": False,
                "message": (
                    "Sire, France cannot offer amends to herself — "
                    "a nation repairs what it owes, not what it holds."
                ),
            }

        current_turn = int(getattr(world, "current_turn", 0))

        # ── Refusal: WAR or ARMISTICE ──
        current_state = world.get_diplomatic_state(player, target_nation)
        if current_state not in _NON_WAR_TREATY_STATES:
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["war_or_armistice"].format(
                    nation=target_nation,
                ),
            }

        # ── Refusal: cooldown active ──
        diplo_key = world._make_diplo_key(player, target_nation)
        cooldown_expiry = int(
            getattr(world, "reparations_cooldown", {}).get(diplo_key, 0) or 0
        )
        if cooldown_expiry > current_turn:
            turns_since = max(
                0,
                self._MAKE_AMENDS_COOLDOWN_TURNS - (cooldown_expiry - current_turn),
            )
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["cooldown_active"].format(
                    nation=target_nation,
                    turns_since=turns_since,
                ),
            }

        # ── Refusal: insufficient resources ──
        # DP first so the shortfall message matches the existing downgrade /
        # ultimatum register. Then gold.
        available_dp = int(getattr(world, "diplomatic_points", 0) or 0)
        if available_dp < self._MAKE_AMENDS_DP_COST:
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["insufficient_dp"].format(
                    nation=target_nation,
                    required=self._MAKE_AMENDS_DP_COST,
                    available=available_dp,
                ),
            }
        available_gold = int(world.nation_gold.get(player, 0) or 0)
        # S14E-X186: gated against the CHEST (`instruments.chest_of`, the
        # treasury less the recurring settlement payments owed) - the figure
        # the quote's "would hold N after" and the Cabinet row name.
        from backend.game_logic.cabinet_rows import amends_gold_refusal
        short = amends_gold_refusal(world, player, target_nation,
                                    self._MAKE_AMENDS_GOLD_COST)
        if short:
            return {"success": False, "message": short}

        # ── Refusal: no active strikes ──
        # Spec §8.6.1 "active strike" = any strike still recorded on the pair
        # (matured but not yet passively decayed counts — passive decay runs
        # end-of-turn, and the §8.6.1 selection rule explicitly prefers
        # matured strikes when available). A record exists only while
        # `record["strikes"]` is non-empty; `_record_betrayal_strike` /
        # `_process_betrayal_decay` both prune empty records.
        history = getattr(world, "betrayal_history", {}) or {}
        key = _betrayal_key(player, target_nation)
        record = history.get(key) or {}
        candidate_strikes = list(record.get("strikes", []) or [])
        if not candidate_strikes:
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["no_active_strikes"].format(
                    nation=target_nation,
                ),
            }

        # S14E-X105 (the S14E-26 sweep): the reparations are quoted before the
        # gold leaves — free, after every refusal above.
        quote = self._amends_quote(diplomatic_data, world, target_nation,
                                   grievance=False)
        if quote is not None:
            return quote

        # ── Success: select strike per §8.6.1 rule ──
        # Oldest matured first (decay clock has run out); else the lowest-
        # severity strike in the record, ties broken by oldest creation turn.
        selected_strike = self._select_strike_for_amends(
            candidate_strikes, current_turn,
        )

        # ── Mutate state (strike removal) ──
        # We already resolved `history` / `key` / `record` above when
        # building the candidate list; mutate the same record in place.
        remaining_strikes = [
            strike for strike in candidate_strikes
            if not self._strikes_match(strike, selected_strike)
        ]
        if remaining_strikes:
            record["strikes"] = remaining_strikes
            history[key] = record
        else:
            # No strikes remain. B-B4 grievance flags are durable and must
            # survive standard Make Amends; prune only when both halves of
            # the pair record are empty.
            remaining_grievance_flags = list(
                record.get("grievance_flags", []) or []
            )
            if remaining_grievance_flags:
                record["strikes"] = []
                record["grievance_flags"] = remaining_grievance_flags
                categories = set(record.get("categories", []) or [])
                categories.discard("treaty_breach")
                categories.add("grievance")
                record["categories"] = sorted(categories)
                history[key] = record
            else:
                history.pop(key, None)
        world.betrayal_history = history

        # ── Deduct resources ──
        world.nation_gold[player] = available_gold - self._MAKE_AMENDS_GOLD_COST
        # IQ1-2 (3): reparations are bought with gold.
        world.record_gold_spent(player, int(self._MAKE_AMENDS_GOLD_COST))
        world.diplomatic_points = available_dp - self._MAKE_AMENDS_DP_COST

        # ── Apply reliability + relation rewards ──
        reliability = getattr(world, "diplomatic_reliability", {}) or {}
        reliability_before = int(reliability.get(player, 0) or 0)
        reliability_after = max(
            -100,
            min(100, reliability_before + self._MAKE_AMENDS_RELIABILITY_REWARD),
        )
        reliability[player] = reliability_after
        world.diplomatic_reliability = reliability
        from backend.game_logic.diplomatic_dialogue import modify_relation_booked
        modify_relation_booked(
            world, player, target_nation, self._MAKE_AMENDS_RELATION_REWARD,
            "make_amends", player, target_nation,
        )
        # AU-2a (AUTHORITY_CURRENCY_SPEC.md §5.4): Make Amends repays the breach's
        # dents owed to this court (+2, never beyond the debt)
        from backend.game_logic import standing as _standing
        _standing.amends(world, player, target_nation)

        # ── Set cooldown ──
        cooldown = dict(getattr(world, "reparations_cooldown", {}) or {})
        cooldown[diplo_key] = current_turn + self._MAKE_AMENDS_COOLDOWN_TURNS
        world.reparations_cooldown = cooldown

        # ── Emit `amends_offered` on all three surfaces (spec §8.6.1) ──
        event_episode_id = _allocate_episode_id(world)
        cleared_strike_episode = str(selected_strike.get("episode_id", "") or "")
        cleared_strike_severity = str(selected_strike.get("severity", "") or "")
        cleared_strike_turn = int(selected_strike.get("turn", 0) or 0)
        reliability_delta = int(reliability_after - reliability_before)
        relation_delta = int(self._MAKE_AMENDS_RELATION_REWARD)
        cooldown_turns = int(self._MAKE_AMENDS_COOLDOWN_TURNS)
        cooldown_expires_on_turn = int(
            current_turn + self._MAKE_AMENDS_COOLDOWN_TURNS,
        )
        target_diplomat = world.diplomats.get(target_nation) if getattr(
            world, "diplomats", None
        ) else None
        target_diplomat_name = (
            str(target_diplomat.name) if target_diplomat is not None else ""
        )

        event_payload = {
            "type": "amends_offered",
            "episode_id": event_episode_id,
            "actor_nation": player,
            "target_nation": target_nation,
            "target_diplomat": target_diplomat_name,
            "gold_spent": int(self._MAKE_AMENDS_GOLD_COST),
            "dp_spent": int(self._MAKE_AMENDS_DP_COST),
            "reliability_before": int(reliability_before),
            "reliability_after": int(reliability_after),
            "reliability_delta": reliability_delta,
            "relation_delta": relation_delta,
            "cleared_strike_episode_id": cleared_strike_episode,
            "cleared_strike_severity": cleared_strike_severity,
            "cleared_strike_turn": cleared_strike_turn,
            "cooldown_turns": cooldown_turns,
            "cooldown_expires_on_turn": cooldown_expires_on_turn,
            "turn": current_turn,
            # B-B4: stable variant flag for Slice C-lite template routing.
            # `"standard"` for this §8.6.1 strike-clearing variant;
            # `"grievance"` on the §8.6.1a grievance-clearing path.
            "amends_variant": "standard",
            "grievance_variant": False,
            # Slice C-lite resolves `speaker="envoy"` to the target court's
            # named diplomat per COMMITMENTS_PRESENTATION_SPEC §10.3.
            "speaker_attribution": "envoy",
        }
        world.log_event(event_payload)

        queue_dispatch_event(
            world,
            "amends_offered",
            {
                "episode_id": event_episode_id,
                "actor_nation": player,
                "target_nation": target_nation,
                "target_diplomat": target_diplomat_name,
                "gold_spent": int(self._MAKE_AMENDS_GOLD_COST),
                "dp_spent": int(self._MAKE_AMENDS_DP_COST),
                "reliability_before": int(reliability_before),
                "reliability_after": int(reliability_after),
                "reliability_delta": reliability_delta,
                "relation_delta": relation_delta,
                "cleared_strike_episode_id": cleared_strike_episode,
                "cleared_strike_severity": cleared_strike_severity,
                "cleared_strike_turn": cleared_strike_turn,
                "cooldown_turns": cooldown_turns,
                "cooldown_expires_on_turn": cooldown_expires_on_turn,
                "amends_variant": "standard",
                "grievance_variant": False,
                "speaker_attribution": "envoy",
                "turn": current_turn,
            },
            "partial_on_nation",
        )

        from backend.game_logic.commitments_routing import (
            commitments_label,
            commitments_notice_details,
            format_commitments_notice,
        )

        notice_payload = {
            "episode_id": event_episode_id,
            "actor_nation": player,
            "target_nation": target_nation,
            "target_diplomat": target_diplomat_name,
            "gold_spent": int(self._MAKE_AMENDS_GOLD_COST),
            "dp_spent": int(self._MAKE_AMENDS_DP_COST),
            "reliability_before": int(reliability_before),
            "reliability_after": int(reliability_after),
            "reliability_delta": reliability_delta,
            "relation_delta": relation_delta,
            "cleared_strike_episode_id": cleared_strike_episode,
            "cleared_strike_severity": cleared_strike_severity,
            "cleared_strike_turn": cleared_strike_turn,
            "cooldown_turns": cooldown_turns,
            "cooldown_expires_on_turn": cooldown_expires_on_turn,
            "amends_variant": "standard",
            "grievance_variant": False,
        }
        world.notifications.add(create_notification(
            AMENDS_OFFERED,
            NotificationPriority.NORMAL,
            commitments_label("amends_offered", notice_payload),
            format_commitments_notice("amends_offered", notice_payload),
            current_turn,
            details=commitments_notice_details("amends_offered", notice_payload),
        ))

        # ── Build result text: Talleyrand frame + target-court named ack ──
        talleyrand_line = (
            f"Talleyrand: \"The reparations have been delivered to "
            f"{_court_named(world, target_nation)}, Sire.\""
        )
        ack_line = self._format_amends_acknowledgment(
            target_diplomat_name, target_nation,
        )
        message = f"{talleyrand_line}\n{ack_line}"

        return {
            "success": True,
            "message": message,
            "action": "make_amends",
            "target_nation": target_nation,
            "gold_spent": int(self._MAKE_AMENDS_GOLD_COST),
            "dp_spent": int(self._MAKE_AMENDS_DP_COST),
            "reliability_before": int(reliability_before),
            "reliability_after": int(reliability_after),
            "target_diplomat": target_diplomat_name,
            "episode_id": event_episode_id,
            "cleared_strike_episode_id": cleared_strike_episode,
            "cleared_strike_severity": cleared_strike_severity,
            "cleared_strike_turn": cleared_strike_turn,
            "cooldown_turns": cooldown_turns,
            "amends_variant": "standard",
            "grievance_variant": False,
        }

    def _select_strike_for_amends(
        self, active_strikes: list, current_turn: int,
    ) -> Dict:
        """Select one strike per spec §8.6.1 / §8.6 passive-decay rule.

        - Matured strikes (`decays_on_turn <= current_turn`) are preferred;
          oldest `decays_on_turn` wins.
        - Otherwise the lowest-severity active strike, ties broken by oldest
          creation turn (`turn` field).
        """
        matured = [
            strike for strike in active_strikes
            if int(strike.get("decays_on_turn", current_turn + 1) or 0)
            <= current_turn
        ]
        if matured:
            return min(
                matured,
                key=lambda s: int(s.get("decays_on_turn", current_turn)),
            )
        return min(
            active_strikes,
            key=lambda s: (
                self._STRIKE_SEVERITY_ORDER.get(
                    str(s.get("severity", "medium")).lower(), 99,
                ),
                int(s.get("turn", 0) or 0),
            ),
        )

    @staticmethod
    def _strikes_match(candidate: Dict, selected: Dict) -> bool:
        """Identify the strike to remove by its deterministic fingerprint.

        Strikes carry `episode_id`, `turn`, `severity`, and `decays_on_turn`.
        Two records match only when all four agree — this prevents accidental
        removal of a same-episode second strike when the player has taken two
        hits from one breach.
        """
        return (
            str(candidate.get("episode_id", "")) == str(selected.get("episode_id", ""))
            and int(candidate.get("turn", 0) or 0) == int(selected.get("turn", 0) or 0)
            and str(candidate.get("severity", "")) == str(selected.get("severity", ""))
            and int(candidate.get("decays_on_turn", 0) or 0)
            == int(selected.get("decays_on_turn", 0) or 0)
        )

    def _format_amends_acknowledgment(
        self, diplomat_name: str, target_nation: str,
    ) -> str:
        """Render the target court's named-diplomat acknowledgment line.

        Voice Bible authors a committed line per cast diplomat. Non-cast
        nations fall back to a chancery-voice formulation per
        COMMITMENTS_PRESENTATION_SPEC §10.3 (no personality register when
        the cast cannot resolve a register).
        """
        line = self._AMENDS_ACKNOWLEDGMENT_LINES.get(diplomat_name)
        if line and diplomat_name:
            return f"{diplomat_name}: \"{line}\""
        # Non-cast fallback: "The Chancery of {nation}" voice with neutral
        # acknowledgment copy. Never emit the bare `foreign_office` string.
        return (
            f"The Chancery of {_court_named(None, target_nation)}: "
            f"\"The gesture from France is acknowledged.\""
        )

    # ════════════════════════════════════════════════════════════════════════════════
    # MAKE AMENDS — GRIEVANCE VARIANT (B-B4, spec §8.6.1a)
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_make_amends_grievance_variant(
        self, diplomatic_data: Dict, world,
    ) -> Dict:
        """Handle the grievance-clearing Make Amends variant (spec §8.6.1a).

        France spends 400g + 2 DP to remove one active durable grievance
        flag from `target_nation`'s record against France. Reliability
        +3, relation +8, shared 10-turn per-pair cooldown with the
        standard variant. Refusals are Talleyrand-voiced advisories.

        Strike-variant and grievance-variant are distinct invocations —
        removing a grievance flag does NOT clear standalone strikes, and
        clearing a standalone strike does NOT clear a grievance flag
        (spec §8.6.1a "Standalone strikes coexisting with grievance
        flag" clause). Each requires its own call and its own use of
        the shared cooldown.
        """
        from backend.display_names import AMENDS_REFUSAL_DISPLAY
        from backend.game_logic.diplomacy import (
            _allocate_episode_id,
            _NON_WAR_TREATY_STATES,
            _get_grievance_flags,
            _remove_oldest_grievance_flag,
        )
        from backend.game_logic.dispatch import queue_dispatch_event
        from backend.notifications import (
            AMENDS_OFFERED,
            NotificationPriority,
            create_notification,
        )

        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            return {
                "success": False,
                "message": (
                    "Sire, with which nation shall I arrange reparations? "
                    f"Specify: {_specify_courts(world)}."
                ),
            }

        player = world.player_nation
        if target_nation == player:
            # Spec §8.6.1 non-goal: "no self-directed use" — same rule
            # applies to the grievance variant.
            return {
                "success": False,
                "message": (
                    "Sire, France cannot offer amends to herself — "
                    "a nation repairs what it owes, not what it holds."
                ),
            }

        current_turn = int(getattr(world, "current_turn", 0))

        # ── Refusal: WAR or ARMISTICE ──
        current_state = world.get_diplomatic_state(player, target_nation)
        if current_state not in _NON_WAR_TREATY_STATES:
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["war_or_armistice"].format(
                    nation=target_nation,
                ),
            }

        # ── Refusal: cooldown active (shared with standard variant) ──
        diplo_key = world._make_diplo_key(player, target_nation)
        cooldown_expiry = int(
            getattr(world, "reparations_cooldown", {}).get(diplo_key, 0) or 0
        )
        if cooldown_expiry > current_turn:
            turns_since = max(
                0,
                self._MAKE_AMENDS_COOLDOWN_TURNS - (cooldown_expiry - current_turn),
            )
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["cooldown_active"].format(
                    nation=target_nation,
                    turns_since=turns_since,
                ),
            }

        # ── Refusal: insufficient resources (400g + 2 DP) ──
        available_dp = int(getattr(world, "diplomatic_points", 0) or 0)
        if available_dp < self._MAKE_AMENDS_GRIEVANCE_DP_COST:
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["insufficient_dp"].format(
                    nation=target_nation,
                    required=self._MAKE_AMENDS_GRIEVANCE_DP_COST,
                    available=available_dp,
                ),
            }
        available_gold = int(world.nation_gold.get(player, 0) or 0)
        # S14E-X186: the CHEST, as the standard variant (`amends_gold_refusal`)
        from backend.game_logic.cabinet_rows import amends_gold_refusal
        short = amends_gold_refusal(world, player, target_nation,
                                    self._MAKE_AMENDS_GRIEVANCE_GOLD_COST)
        if short:
            return {"success": False, "message": short}

        # ── Refusal: no active grievance (distinct from "no strikes") ──
        # §8.6.1a explicit: the grievance variant fails when the pair has
        # no active grievance flag, even if standalone strikes exist.
        grievance_flags = _get_grievance_flags(world, player, target_nation)
        if not grievance_flags:
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["no_active_grievance"].format(
                    nation=target_nation,
                ),
            }

        # S14E-X105 (the S14E-26 sweep): the reparations are quoted before the
        # gold leaves — free, after every refusal above.
        quote = self._amends_quote(diplomatic_data, world, target_nation,
                                   grievance=True)
        if quote is not None:
            return quote

        # ── Success: remove oldest grievance flag (FIFO by turn) ──
        removed_flag = _remove_oldest_grievance_flag(
            world, player, target_nation,
        )
        # `_remove_oldest_grievance_flag` cannot return None here because
        # `grievance_flags` was non-empty — the defensive guard keeps
        # type-checkers happy and surfaces the invariant if a future
        # refactor breaks it.
        if removed_flag is None:  # pragma: no cover - invariant
            return {
                "success": False,
                "message": AMENDS_REFUSAL_DISPLAY["no_active_grievance"].format(
                    nation=target_nation,
                ),
            }

        # ── Deduct resources ──
        world.nation_gold[player] = (
            available_gold - self._MAKE_AMENDS_GRIEVANCE_GOLD_COST
        )
        # IQ1-2 (3): the grievance variant is the same purchase.
        world.record_gold_spent(
            player, int(self._MAKE_AMENDS_GRIEVANCE_GOLD_COST))
        world.diplomatic_points = (
            available_dp - self._MAKE_AMENDS_GRIEVANCE_DP_COST
        )

        # ── Apply reliability + relation rewards ──
        reliability = getattr(world, "diplomatic_reliability", {}) or {}
        reliability_before = int(reliability.get(player, 0) or 0)
        reliability_after = max(
            -100,
            min(
                100,
                reliability_before
                + self._MAKE_AMENDS_GRIEVANCE_RELIABILITY_REWARD,
            ),
        )
        reliability[player] = reliability_after
        world.diplomatic_reliability = reliability
        from backend.game_logic.diplomatic_dialogue import modify_relation_booked
        modify_relation_booked(
            world, player, target_nation,
            self._MAKE_AMENDS_GRIEVANCE_RELATION_REWARD,
            "make_amends", player, target_nation,
        )
        # AU-2a: the same repayment on the grievance variant
        from backend.game_logic import standing as _standing
        _standing.amends(world, player, target_nation)

        # ── Set cooldown (shared field with standard variant) ──
        cooldown = dict(getattr(world, "reparations_cooldown", {}) or {})
        cooldown[diplo_key] = current_turn + self._MAKE_AMENDS_COOLDOWN_TURNS
        world.reparations_cooldown = cooldown

        # ── Emit `amends_offered` on all three surfaces ──
        event_episode_id = _allocate_episode_id(world)
        cleared_grievance_episode = str(removed_flag.get("episode_id", "") or "")
        cleared_grievance_turn = int(removed_flag.get("turn", 0) or 0)
        cleared_grievance_type = str(
            removed_flag.get("grievance_type", "") or ""
        )
        cleared_source_episode_type = str(
            removed_flag.get("source_episode_type", "") or ""
        )
        reliability_delta = int(reliability_after - reliability_before)
        relation_delta = int(self._MAKE_AMENDS_GRIEVANCE_RELATION_REWARD)
        cooldown_turns = int(self._MAKE_AMENDS_COOLDOWN_TURNS)
        cooldown_expires_on_turn = int(
            current_turn + self._MAKE_AMENDS_COOLDOWN_TURNS,
        )
        target_diplomat = world.diplomats.get(target_nation) if getattr(
            world, "diplomats", None,
        ) else None
        target_diplomat_name = (
            str(target_diplomat.name) if target_diplomat is not None else ""
        )

        event_payload = {
            "type": "amends_offered",
            "episode_id": event_episode_id,
            "actor_nation": player,
            "target_nation": target_nation,
            "target_diplomat": target_diplomat_name,
            "gold_spent": int(self._MAKE_AMENDS_GRIEVANCE_GOLD_COST),
            "dp_spent": int(self._MAKE_AMENDS_GRIEVANCE_DP_COST),
            "reliability_before": int(reliability_before),
            "reliability_after": int(reliability_after),
            "reliability_delta": reliability_delta,
            "relation_delta": relation_delta,
            # The grievance variant carries grievance-specific lineage.
            # Strike fields are intentionally empty so consumers can tell
            # the two variants apart by presence as well as by variant
            # flag (distinct from the standard path which fills
            # `cleared_strike_*` and leaves grievance fields empty).
            "cleared_strike_episode_id": "",
            "cleared_strike_severity": "",
            "cleared_strike_turn": 0,
            "cleared_grievance_episode_id": cleared_grievance_episode,
            "cleared_grievance_type": cleared_grievance_type,
            "cleared_grievance_turn": cleared_grievance_turn,
            "cleared_grievance_source_episode_type": cleared_source_episode_type,
            "cooldown_turns": cooldown_turns,
            "cooldown_expires_on_turn": cooldown_expires_on_turn,
            "turn": current_turn,
            "amends_variant": "grievance",
            "grievance_variant": True,
            "speaker_attribution": "envoy",
        }
        world.log_event(event_payload)

        queue_dispatch_event(
            world,
            "amends_offered",
            {
                "episode_id": event_episode_id,
                "actor_nation": player,
                "target_nation": target_nation,
                "target_diplomat": target_diplomat_name,
                "gold_spent": int(self._MAKE_AMENDS_GRIEVANCE_GOLD_COST),
                "dp_spent": int(self._MAKE_AMENDS_GRIEVANCE_DP_COST),
                "reliability_before": int(reliability_before),
                "reliability_after": int(reliability_after),
                "reliability_delta": reliability_delta,
                "relation_delta": relation_delta,
                "cleared_grievance_episode_id": cleared_grievance_episode,
                "cleared_grievance_type": cleared_grievance_type,
                "cleared_grievance_turn": cleared_grievance_turn,
                "cleared_grievance_source_episode_type": cleared_source_episode_type,
                "cooldown_turns": cooldown_turns,
                "cooldown_expires_on_turn": cooldown_expires_on_turn,
                "amends_variant": "grievance",
                "grievance_variant": True,
                "speaker_attribution": "envoy",
                "turn": current_turn,
            },
            "partial_on_nation",
        )

        from backend.game_logic.commitments_routing import (
            commitments_label,
            commitments_notice_details,
            format_commitments_notice,
        )

        notice_payload = {
            "episode_id": event_episode_id,
            "actor_nation": player,
            "target_nation": target_nation,
            "target_diplomat": target_diplomat_name,
            "gold_spent": int(self._MAKE_AMENDS_GRIEVANCE_GOLD_COST),
            "dp_spent": int(self._MAKE_AMENDS_GRIEVANCE_DP_COST),
            "reliability_before": int(reliability_before),
            "reliability_after": int(reliability_after),
            "reliability_delta": reliability_delta,
            "relation_delta": relation_delta,
            "cleared_grievance_episode_id": cleared_grievance_episode,
            "cleared_grievance_type": cleared_grievance_type,
            "cleared_grievance_turn": cleared_grievance_turn,
            "cleared_grievance_source_episode_type": cleared_source_episode_type,
            "cooldown_turns": cooldown_turns,
            "cooldown_expires_on_turn": cooldown_expires_on_turn,
            "amends_variant": "grievance",
            "grievance_variant": True,
        }
        world.notifications.add(create_notification(
            AMENDS_OFFERED,
            NotificationPriority.NORMAL,
            commitments_label("amends_offered", notice_payload),
            format_commitments_notice("amends_offered", notice_payload),
            current_turn,
            details=commitments_notice_details("amends_offered", notice_payload),
        ))

        # Result text: Talleyrand frame explicitly names the grievance
        # variant so the player sees the 400g / 2 DP spend did NOT clear
        # an ordinary strike. Target court acknowledgment reuses the
        # Voice Bible line (cast diplomats share one line per court for
        # both variants in v0.1 per spec §8.6.1a "same four refusal
        # conditions" clause — register is per-court, not per-variant).
        talleyrand_line = (
            f"Talleyrand: \"The reparations for the abandoned alliance "
            f"have been delivered to {_court_named(world, target_nation)}, Sire.\""
        )
        ack_line = self._format_amends_acknowledgment(
            target_diplomat_name, target_nation,
        )
        message = f"{talleyrand_line}\n{ack_line}"

        return {
            "success": True,
            "message": message,
            "action": "make_amends",
            "target_nation": target_nation,
            "gold_spent": int(self._MAKE_AMENDS_GRIEVANCE_GOLD_COST),
            "dp_spent": int(self._MAKE_AMENDS_GRIEVANCE_DP_COST),
            "reliability_before": int(reliability_before),
            "reliability_after": int(reliability_after),
            "target_diplomat": target_diplomat_name,
            "episode_id": event_episode_id,
            "cleared_grievance_episode_id": cleared_grievance_episode,
            "cleared_grievance_type": cleared_grievance_type,
            "cleared_grievance_turn": cleared_grievance_turn,
            "cleared_grievance_source_episode_type": cleared_source_episode_type,
            "cooldown_turns": cooldown_turns,
            "amends_variant": "grievance",
            "grievance_variant": True,
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC DECLARE WAR
    # ════════════════════════════════════════════════════════════════════════════════

    def _build_ally_entry_review_dialogue(
        self,
        world,
        target_nation: str,
        war_objective: str,
        origin_episode_id: str,
        opportunities: list,
        bargain_warnings: list,
        declared_terms: Optional[list] = None,
    ) -> Dict:
        """Build the WB-C blocking ally-entry review in the proposal_confirm shell."""
        from backend.game_logic.diplomacy import generate_counter_bargain

        summary = []
        warnings = []
        has_accept_path = False

        for opp in opportunities:
            beneficiary = opp.get("beneficiary", "")
            named_enemy = opp.get("named_enemy", target_nation)
            hard_blocks = opp.get("hard_blocks", []) or []
            score = opp.get("war_entry_score", {}) or {}
            band = score.get("band", "refuse")

            if hard_blocks:
                # IGR-A1: only hard_blocks[0] is ever shown, and it used to be
                # printed as the raw key ("...: no_participation_path."). The
                # key stays raw in the MACHINE fields below — the campaign-log
                # arm re-renders from it, including out of old saves.
                reason = str(hard_blocks[0])
                promiser = opp.get("promiser") or world.player_nation
                block_line = ally_entry_block_line(
                    reason, beneficiary, named_enemy, promiser, world=world)
                summary.append(block_line)
                warnings.append({
                    "severity": "high",
                    "text": block_line,
                    "hard_block_reason": reason,
                })
                # A1: this review is re-openable — a player who backs out and
                # weighs the same declaration again used to append an
                # identical event every time. That was invisible while the
                # campaign-log filter had no branch for it; now that the
                # surface is live, an unguarded write would be a NEW source of
                # exactly the log spam IGR-B exists to cure. One line per
                # (turn, ally, enemy, reason).
                _event = {
                    "type": "hard_block_surfaced",
                    "turn": int(world.current_turn),
                    "beneficiary": beneficiary,
                    "target_enemy": named_enemy,
                    "named_enemy": named_enemy,
                    "hard_block_reason": reason,
                    # A1: the coalition line names the power being refused;
                    # without this the log arm can only say "against us".
                    "promiser": promiser,
                    "origin_episode_id": origin_episode_id,
                }
                _already = any(
                    e.get("type") == "hard_block_surfaced"
                    and e.get("turn") == _event["turn"]
                    and e.get("beneficiary") == beneficiary
                    and (e.get("target_enemy") or e.get("named_enemy")) == named_enemy
                    and e.get("hard_block_reason") == reason
                    for e in (getattr(world, "event_log", None) or [])[-40:]
                )
                if not _already:
                    world.log_event(_event)
                continue

            if band == "join":
                has_accept_path = True
                summary.append(f"{beneficiary} will join against {named_enemy} without additional terms.")
                continue

            if band == "counter_bargain":
                counter = generate_counter_bargain(
                    world,
                    opp.get("promiser", world.player_nation),
                    beneficiary,
                    named_enemy,
                    reroll_key=opp.get("reroll_key", ""),
                )
                opp["counter_bargain"] = counter
                if counter:
                    has_accept_path = True
                    demanded = counter.get("demanded_region", "a claim region")
                    summary.append(f"{beneficiary} will join if France recognizes a claim on {demanded}.")
                else:
                    summary.append(f"{beneficiary} is open to terms, but no valid counter-bargain is available.")
                continue

            summary.append(f"{beneficiary} declines to join against {named_enemy} without terms.")

        for warning in bargain_warnings:
            beneficiary = warning.get("beneficiary", "")
            text = warning.get("warning") or f"Active bargain with {beneficiary} targets {_court_named(world, target_nation)}."
            warnings.append({"severity": "medium", "text": text})

        if not summary:
            summary.append(f"France is about to declare war on {_court_named(world, target_nation)}.")

        options = []
        if has_accept_path:
            options.append({
                "label": "Accept Ally Entry",
                "description": "Resolve willing joins and counter-bargains, then declare war.",
                "action": "ally_entry_accept_all",
            })
        options.append({
            "label": "Proceed Without Allies",
            "description": "Declare war without accepting any ally-entry terms.",
            "action": "ally_entry_proceed_without",
        })
        options.append({
            "label": "Back Out",
            "description": "Cancel the declaration.",
            "action": "ally_entry_back_out",
        })

        declaration_transaction_id = f"decl_{origin_episode_id or int(world.current_turn)}"
        return {
            "type": "proposal_confirm",
            "target_nation": target_nation,
            "proposal_type_display": "Ally Entry Review",
            "proposal_terms_summary": summary,
            "warnings": warnings,
            "talleyrand_text": "Review allied entry before we commit the declaration.",
            "options": options,
            "context": {
                "kind": "ally_entry_review",
                "origin_episode_id": origin_episode_id,
                "declaration_transaction_id": declaration_transaction_id,
                "join_opportunities": opportunities,
                "pending_declaration": {
                    "declaration_transaction_id": declaration_transaction_id,
                    "aggressor_nation": world.player_nation,
                    "target_nation": target_nation,
                    "pending_ally_invites": [o.get("id") for o in opportunities],
                    "staged_war_state_snapshot": world.get_diplomatic_state(world.player_nation, target_nation),
                    "turn_created": int(world.current_turn),
                    "war_objective": war_objective,
                    "declared_terms": list(declared_terms or []),
                },
            },
            "blocking": True,
            "turn_created": int(world.current_turn),
        }

    def _resolve_ally_entry_review_choice(self, action: str, dialogue: Dict, world) -> Dict:
        """Resolve WB-C ally-entry review, then resume the pending declaration."""
        from backend.game_logic.diplomacy import accept_counter_bargain

        context = dialogue.get("context", {}) or {}
        pending = context.get("pending_declaration", {}) or {}
        target_nation = pending.get("target_nation") or dialogue.get("target_nation", "")
        war_objective = pending.get("war_objective") or dialogue.get("war_objective")
        declared_terms = list(pending.get("declared_terms") or [])
        origin_episode_id = context.get("origin_episode_id", "")
        opportunities = context.get("join_opportunities", []) or []

        if action == "ally_entry_back_out":
            world.pending_ally_entry_opportunities = []
            world.dialogue_manager.pop()
            world.log_event({
                "type": "declaration_backed_out",
                "turn": int(world.current_turn),
                "promiser": world.player_nation,
                "target_enemy": target_nation,
                "named_enemy": target_nation,
            })
            return {
                "success": True,
                "message": f"Declaration against {_court_named(world, target_nation)} cancelled.",
                "suppress_proposal_result_popup": True,
            }

        decisions = {}
        accept_terms = action == "ally_entry_accept_all"
        for opp in opportunities:
            beneficiary = opp.get("beneficiary", "")
            if not beneficiary:
                continue
            named_enemy = opp.get("named_enemy", target_nation)
            hard_blocks = opp.get("hard_blocks", []) or []
            score = opp.get("war_entry_score", {}) or {}
            band = score.get("band", "refuse")

            if hard_blocks:
                decisions[beneficiary] = {
                    "resolution": "blocked",
                    "reason": str(hard_blocks[0]),
                }
                continue

            if accept_terms and band == "join":
                components = score.get("components", {}) or {}
                bargain_bonus = int(components.get("matching_bargain", 0) or 0)
                score_value = int(score.get("score", 0) or 0)
                decisions[beneficiary] = {
                    "resolution": "accept",
                    "reason": "accepted offensive ally-entry request",
                    "resolution_path": "offensive_bargain_helped" if bargain_bonus > 0 else "offensive_free_join",
                    "was_bargain_decisive": bargain_bonus > 0 and (score_value - bargain_bonus) < 50,
                }
                continue

            if accept_terms and band == "counter_bargain" and opp.get("counter_bargain"):
                counter_result = accept_counter_bargain(
                    world,
                    opp["counter_bargain"],
                    join_war=False,
                )
                bargain = counter_result.get("bargain", {})
                world.log_event({
                    "type": "counter_bargain_accepted",
                    "turn": int(world.current_turn),
                    "beneficiary": beneficiary,
                    "named_enemy": named_enemy,
                    "target_enemy": named_enemy,
                    "claim_region": bargain.get("claim_term", {}).get("claim_region", ""),
                    "demanded_region": opp["counter_bargain"].get("demanded_region", ""),
                    "bargain_id": bargain.get("id"),
                })
                decisions[beneficiary] = {
                    "resolution": "accept",
                    "reason": "accepted war-entry counter-bargain",
                    "resolution_path": "offensive_counter_bargain_accept",
                    "was_bargain_decisive": True,
                }
                continue

            decisions[beneficiary] = {
                "resolution": "reject",
                "reason": "ally declined or was not invited after review",
            }
            if band == "refuse":
                world.log_event({
                    "type": "ally_refused_free_join",
                    "turn": int(world.current_turn),
                    "beneficiary": beneficiary,
                    "named_enemy": named_enemy,
                    "target_enemy": named_enemy,
                    "war_entry_score": score.get("score", 0),
                    "decision_reason": "claim_obsolete",
                })

        world.pending_ally_entry_opportunities = []
        world.dialogue_manager.pop()
        return self._execute_diplomatic_declare_war(
            {
                "target_nation": target_nation,
                "war_objective": war_objective,
                "declared_terms": declared_terms,
                "origin_episode_id": origin_episode_id,
                "_treaty_warning_resolved": True,
                "_ally_entry_resolved": True,
                "confirmed_objection": True,
                "ally_entry_decisions": decisions,
            },
            world,
        )

    def _execute_diplomatic_declare_war(self, diplomatic_data: Dict, world) -> Dict:
        """Handle war declaration command (R10). Costs 1 DP.

        WPS-A: War Purpose popup fires before treaty check. Flow:
        1. Validation (target, not at war, no armistice)
        2. War Purpose popup (if no war_objective yet)
        3. Treaty warning (if treaty exists)
        4. DP check
        5. Talleyrand objection (if high threat)
        6. Execute declare_war() with chosen objective
        """
        from backend.game_logic.diplomacy import (
            declare_war,
            preview_war_declaration,
            get_available_war_objectives,
            _allocate_episode_id,
        )
        confirmed_objection = bool(diplomatic_data.get("confirmed_objection"))

        # Fix 3: Clear previous war declaration objection (it's been handled if we're here again)
        if (world.diplomatic_objection_popup
                and world.diplomatic_objection_popup.get("action") == "diplomatic_declare_war"):
            world.diplomatic_objection_popup = None

        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            return {
                "success": False,
                "message": f"Sire, against which nation shall we declare war? Specify: {_specify_courts(world)}.",
            }

        player = world.player_nation

        # GE-1 E3 (review round): a dead court is refused HERE, at the flow's
        # first step — the backstop inside `declare_war` came after the War
        # Purpose card, a STRONG objection and the ally review.
        from backend.game_logic.diplomacy import dead_court_refusal
        _dead = dead_court_refusal(world, target_nation)
        if _dead:
            return {"success": False, "message": _dead}

        # DD0-18 (b) (S4 part 4, October 11, 2026): "Declare war on Holland."
        # opened the war-purpose chooser against our OWN vassal (the fifth
        # blind set). The Cabinet refuses a war on a satellite of ours HERE,
        # before the chooser, in words — the same gate `declare_war` carries.
        from backend.game_logic.diplomacy import own_vassal_refusal
        _own = own_vassal_refusal(world, player, target_nation)
        if _own:
            return {"success": False, "message": _own}

        # Already at war?
        current_state = world.get_diplomatic_state(player, target_nation)
        if current_state == "WAR":
            return {
                "success": False,
                "message": f"We are already at war with {_court_named(world, target_nation)}, Sire.",
            }

        # §4e: Armistice cooldown — include remaining turns in message
        diplo_key_war = world._make_diplo_key(player, target_nation)
        arm_cd = getattr(world, 'armistice_cooldowns', {}).get(diplo_key_war, 0)
        if arm_cd > 0:
            # PC-F73 (S13e part 1): the one wording — a settlement's fresh
            # peace is said as a peace, a truce's cooldown as a truce.
            from backend.game_logic.diplomacy import pair_cooldown_words
            return {
                "success": False,
                "message": pair_cooldown_words(world, player, target_nation)["display"],
            }

        # WPS-A: War Purpose popup — must choose objective before proceeding
        war_objective = diplomatic_data.get("war_objective")
        if war_objective:
            # S14E-5: a purpose the card would not have offered is refused HERE,
            # at the flow's first step, in the card's own words — not after the
            # ally review, the treaty warning and the objection (`declare_war`
            # carries the same gate as the backstop).
            from backend.game_logic.diplomacy import (
                OFFENSIVE_OBJECTIVE_TYPES, no_war_purpose_reason,
            )
            if war_objective in OFFENSIVE_OBJECTIVE_TYPES:
                _no_purpose = no_war_purpose_reason(world, player, target_nation)
                if _no_purpose:
                    return {"success": False, "message": _no_purpose}
        if not war_objective:
            objectives = get_available_war_objectives(world, player, target_nation)
            options = []
            for obj in objectives:
                if obj["available"]:
                    options.append({
                        "label": obj["label"],
                        "action": "select_war_objective",
                        "objective_type": obj["type"],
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
            return {
                "success": True,
                "message": _war_purpose_prompt(world, target_nation),
                "war_purpose_popup": {
                    "target_nation": target_nation,
                    "objectives": objectives,
                },
                "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                "awaiting_diplomatic_response": True,
            }

        # Treaty warning — declaring war on an ally requires confirmation
        diplo_key_treaty = world._make_diplo_key(player, target_nation)
        existing_treaty = world.active_treaties.get(diplo_key_treaty)
        if (existing_treaty
                and not diplomatic_data.get("_treaty_warning_resolved")
                and not world.diplomatic_objection_popup):
            from backend.game_logic.diplomacy import _build_breach_warnings
            treaty_type = existing_treaty.get("type", "treaty")
            preview_episode_id = _allocate_episode_id(world)
            war_preview = preview_war_declaration(
                world,
                player,
                target_nation,
                casus_belli=world.casus_belli.get(diplo_key_treaty, False),
                episode_id=preview_episode_id,
            )
            breach_preview = war_preview.get("breach_preview", {})
            from backend.display_names import PROPOSAL_TYPE_DISPLAY

            def _display_proposal_type(pt):
                return PROPOSAL_TYPE_DISPLAY.get(pt, pt.replace("_", " ").title())

            treaty_display = _display_proposal_type(treaty_type)

            # Structured warnings[] per RELIABILITY_COMMITMENTS_SPEC §12.2.
            # IGR-A2: these are shipped as `warnings` and rendered by the popup
            # under "Political Context:". They are deliberately NOT also
            # appended to the prose — that printed every line twice and then
            # said "+2 more diplomatic concerns" about lines already on screen.
            warnings = _build_breach_warnings(breach_preview, war_preview)

            # Optional actor-personality colouring for future Voice Bible use.
            actor_personality = ""
            if breach_preview:
                actor_personality = breach_preview.get("actor_personality", "") or ""

            # ══════════════════════════════════════════════════════════
            # PT-G4: the highest-stakes sentence Talleyrand speaks, and
            # it broke four rules of his own Voice Bible at once.
            #
            # "Sire!" is the ONLY exclamation mark in the diplomatic
            # layer, and `DIPLOMAT_VOICE_BIBLE.md:36` lists exclamation
            # marks under "Never says". "shatter" is military vocabulary
            # as metaphor (`:38`). "mark us as oath-breakers" is a moral
            # absolute (`:39`) — he deals in consequences, not ethics.
            # And it carried no hedge, where the register calls for
            # "urbane, ironic, never flustered" (`:27`).
            #
            # He is not alarmed that we might break a treaty. He is
            # noting the price, and that Europe keeps accounts.
            # ══════════════════════════════════════════════════════════
            warning_text = (
                f"Sire, we have {'an' if treaty_display[0].lower() in 'aeiou' else 'a'} {treaty_display} with {_court_named(world, target_nation)}. "
                f"Setting a treaty aside is a matter of arithmetic, not of "
                f"honour; permit me only to observe that Europe keeps the "
                f"longer memory, and will price our next undertaking "
                f"accordingly. Shall I proceed regardless?"
            )
            from backend.game_logic import standing as _standing   # AU-2a: the word broken, priced on the confirm
            warning_text += _standing.breach_confirm_clause(world, player)
            world.dialogue_manager.open_flow({
                "type": "force_declare_war_confirmation",
                "target_nation": target_nation,
                "war_objective": war_objective,
                "declared_terms": list(diplomatic_data.get("declared_terms") or []),
                "message": warning_text,
                "talleyrand_text": warning_text,
                "origin_episode_id": preview_episode_id,
                "breach_preview": breach_preview,
                "war_preview": war_preview,
                "warnings": warnings,
                "actor_personality": actor_personality,
                "options": [
                    {"label": "Proceed — break the treaty", "action": "force_declare_war",
                     "target_nation": target_nation},
                    {"label": "Reconsider", "action": "reconsider"},
                ],
                "turn_created": int(world.current_turn),
                "blocking": True,
            })
            return {
                "success": True,
                "message": warning_text,
                "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                "awaiting_diplomatic_response": True,
                "warnings": warnings,
            }

        # DP check (1 DP)
        dp_cost = 1
        if world.diplomatic_points < dp_cost:
            # PC15-D1(c): this refusal can land AFTER the war-purpose /
            # objection / confirm modal chain (select_war_objective POPS
            # the dialogue before entering this funnel), where a bare
            # text return was invisible — the measured "three modals of
            # theater, no war, no receipt". The refusal now rides the
            # result popup so the chain always ENDS on screen, with
            # Talleyrand saying why.
            _dp_refusal = (
                f"Sire, the declaration cannot be sent — a declaration "
                f"of war costs {dp_cost} Diplomatic Point and the "
                f"chancery holds {int(world.diplomatic_points)}. The "
                f"province stands; nothing was relayed to "
                f"{_court_named(world, target_nation)}.")
            world.proposal_result_popup = {
                "type": "proposal_result",
                "result": "refused",
                "proposal_type": "declare_war",
                "target_nation": target_nation,
                "message": _dp_refusal,
            }
            return {
                "success": False,
                "message": _dp_refusal,
                "diplomatic_dialogue": None,
                "awaiting_diplomatic_response": False,
            }

        # Talleyrand STRONG objection if target is neutral and threat is high
        threat_level = getattr(world, 'threat_level', 0)
        _objects = current_state != "WAR" and threat_level > 50 and not confirmed_objection
        _objection_text = (f"Sire, I must strongly advise against declaring war on {_court_named(world, target_nation)}. "
                           f"Our threat level stands at {int(threat_level)} — the courts of Europe "
                           f"already whisper of coalition. Another war will only hasten their union against us.")
        # IQ-3 rider: after a spent league the alarm sits in the forties and
        # the >50 arm above falls silent exactly when this declaration would
        # carry it back through the 60 gate. He reads the projection — the
        # figure `declare_war` itself applies (diplomacy.declaration_alarm).
        if not _objects and current_state != "WAR" and not confirmed_objection:
            from backend.game_logic.coalition import (
                THREAT_BREWING_MIN, declaration_would_gather_a_league,
            )
            from backend.game_logic.declared_goals import articles_alarm
            _projection = declaration_would_gather_a_league(
                world, player,
                casus_belli=bool(world.casus_belli.get(
                    world._make_diplo_key(player, target_nation), False)),
                target=target_nation,
                extra_alarm=articles_alarm(world, player, target_nation,
                                           diplomatic_data.get("declared_terms")))
            if _projection:
                from backend.game_logic.formations import formed_display_name
                _names = [formed_display_name(world, c)
                          for c in _projection["courts"]]
                if len(_names) > 4:
                    _others = len(_names) - 3
                    _courts = f"{', '.join(_names[:3])} and {_others} other courts"
                elif len(_names) > 1:
                    _courts = f"{', '.join(_names[:-1])} and {_names[-1]}"
                else:
                    _courts = _names[0]
                _objects = True
                # Measured on the austerlitz commanded arm: a declaration the
                # turn after a spend reached 65 inside the courts' 5-turn
                # cooldown, decayed below 60 before it lapsed, and no league
                # gathered — "a coalition gathers" would have been a promise.
                _cooldown = int(_projection.get("cooldown", 0) or 0)
                if _cooldown > 0:
                    _gathers = (
                        f"past the {THREAT_BREWING_MIN} at which a coalition "
                        f"gathers. The courts are still recovering from the "
                        f"last league — {_cooldown} "
                        f"turn{'s' if _cooldown != 1 else ''} yet — but if the "
                        f"alarm still stands at {THREAT_BREWING_MIN} when they "
                        f"have, one gathers, and {_courts} would join it.")
                else:
                    _gathers = (
                        f"past the {THREAT_BREWING_MIN} at which a coalition "
                        f"gathers, and {_courts} would join it.")
                # IQ-3 review: no claim about the LAST league — the gate never
                # asks whether one was spent, and the alarm also falls by plain
                # decay. He says only what the projection measures.
                _objection_text = (
                    f"Sire, Europe's alarm stands at {_projection['from']} — "
                    f"low enough that no league stands against us. A "
                    f"declaration on {formed_display_name(world, target_nation)} "
                    f"would carry it to {_projection['to']}, {_gathers} "
                    f"Europe keeps the accounts; I should not care to hand it "
                    f"the next league.")
        # GE-3 (ENDGAME_PLAN §2.5): while the Congress of Paris sits, a new
        # war is the one act that dissolves it outright — the Emperor who
        # summons the Congress and then draws the sword has answered for
        # Europe. Talleyrand says so BEFORE the declaration, whatever else he
        # objects to (the hold's own words, the dissolution's own price).
        if current_state != "WAR" and not confirmed_objection:
            from backend.game_logic import congress as _congress
            if _congress.sitting(world):
                _congress_warning = (
                    f"Sire, the Congress of Paris is sitting. A declaration "
                    f"on {_court_named(world, target_nation)} now would answer for Europe: the "
                    f"hold breaks and the Congress dissolves at this end turn "
                    f"— Europe's alarm +{_congress.dissolve_alarm(world)}, and "
                    f"{_congress.cooldown_turns(world)} turns before the "
                    f"powers will answer another summons.")
                _objection_text = (_congress_warning if not _objects
                                   else f"{_congress_warning} {_objection_text}")
                _objects = True
        if _objects and current_state != "WAR":
            # S14E-5: a declaration on a rump is named for what it is — the
            # alarm it adds (the figure `declare_war` applies) buys the few
            # provinces the court has left.
            from backend.game_logic.declared_goals import articles_alarm as _articles_alarm
            from backend.game_logic.diplomacy import (
                declaration_alarm as _decl_alarm, rump_objection_clause,
            )
            _before_alarm = int((getattr(world, "threat_by_target", None) or {}).get(player, 0) or 0)
            _declared_alarm = int(_decl_alarm(bool(world.casus_belli.get(
                world._make_diplo_key(player, target_nation), False)))
                + _articles_alarm(world, player, target_nation,
                                  diplomatic_data.get("declared_terms")))
            _added_alarm = int(min(100, _before_alarm + _declared_alarm) - _before_alarm)
            _rump_clause = rump_objection_clause(world, target_nation, _added_alarm)
            if _rump_clause:
                _objection_text = f"{_objection_text} {_rump_clause}"
        if _objects:
            # Check if objection already pending (don't double-fire)
            if not world.diplomatic_objection_popup:
                world.diplomatic_objection_popup = {
                    "type": "talleyrand_objection",
                    "concern_level": "STRONG",
                    "objection_text": _objection_text,
                    "defiance_risk": "High",
                    "proposal_summary": f"Declare war on {_court_named(world, target_nation)}",
                    "action": "diplomatic_declare_war",
                    "target_nation": target_nation,
                    "war_objective": war_objective,
                    "_treaty_warning_resolved": bool(
                        diplomatic_data.get("_treaty_warning_resolved")
                    ),
                }
                # In-game review July 25, 2026 — the declare-war soft-lock.
                # `_include_popup_passthroughs` POPS the objection popup when
                # it delivers it, so by the time the player answers, the popup
                # is already gone and every field on it (war_objective, the
                # treaty resolution) is unreadable. That is why the objection's
                # "Proceed Anyway" re-entered with NEITHER the objective (so the
                # war-purpose question was asked again) NOR the treaty
                # resolution (so the treaty warning fired again), whose own
                # "Proceed" re-entered via force_declare_war WITHOUT
                # confirmed_objection — and the three modals chased each other
                # forever. War could never be declared on a treaty partner.
                # Stash the context on a transient attr (underscore = not
                # serialized, same convention as _popup_queue) that survives
                # the pop; the handler consumes and clears it.
                world._declare_war_objection_context = {
                    "target_nation": target_nation,
                    "war_objective": war_objective,
                    "declared_terms": list(diplomatic_data.get("declared_terms") or []),
                    "_treaty_warning_resolved": bool(
                        diplomatic_data.get("_treaty_warning_resolved")
                    ),
                }
                return {
                    "success": True,
                    "message": world.diplomatic_objection_popup["objection_text"],
                    "diplomatic_objection_popup": world.diplomatic_objection_popup,
                    # SR-6a RS-20: Talleyrand's objection is a question, not
                    # an outcome — the PL-14 net titled it "Diplomatic
                    # Action Rejected" on the rail.
                    "suppress_proposal_result_popup": True,
                }

        # ════════════════════════════════════════════════════════════
        # ESP-2 WAR-WEARY RICH MARSHALS (Jealousy v3.2 build, spec §0.3)
        # After Talleyrand, before the ally-entry review: a marshal whose
        # expectation is fully met AND large counsels against the NEW war
        # ("I have my duchy, Sire — why do we march again?"). Fires once
        # per (marshal, target) pair; never for AI declarations (this is
        # the player command path); never blocks — the petition holds the
        # assembled diplomatic_data and [We march] re-enters right here.
        # ════════════════════════════════════════════════════════════
        if not diplomatic_data.get("_war_weary_resolved") \
                and current_state != "WAR":
            from backend.game_logic import jealousy as _jealousy
            objector = _jealousy.find_war_weary_objector(world)
            if objector is not None:
                _ww_seen = set(getattr(world, "war_weary_petitions_seen", set()))
                _ww_key = f"{objector.name}|{target_nation}"
                # ════════════════════════════════════════════════════════
                # A4 (CA9 row 3) → PC15-10 B0 (F4 + F3). A4's two defects
                # (the missing pending guard; the stamp written before the
                # push) are now enforced by the CHANNEL's own contract:
                # `_push_petition` decides occupancy/dormancy and returns
                # the status, and the `_ww_seen` stamp burns ONLY on
                # QUEUED — so the dormancy belt can no longer eat the
                # once-per-(marshal, target) promise either (the S8
                # residue). On BLOCKED the war proceeds (control falls
                # through to the ally-entry preview) and the marshal keeps
                # his key for the next war — but the moment is no longer
                # SILENT: one dispatch line records that the counsel
                # existed (F3).
                # ════════════════════════════════════════════════════════
                if _ww_key not in _ww_seen:
                    resume_data = dict(diplomatic_data)
                    resume_data["_war_weary_resolved"] = True
                    _status = _jealousy.queue_war_weary_petition(
                        world, objector, target_nation,
                        original_command=resume_data)
                    if _status == _jealousy.PETITION_QUEUED:
                        petition = world.pending_marshal_petition
                        _ww_seen.add(_ww_key)
                        world.war_weary_petitions_seen = _ww_seen
                        return {
                            "success": True,
                            "message": petition["body"],
                            "marshal_petition": petition,
                            "awaiting_diplomatic_response": False,
                        }
                    if _status == _jealousy.PETITION_BLOCKED:
                        _jealousy._pending_events(world).append({
                            "type": "war_weary_blocked_note",
                            "message": (
                                f"{objector.name} bit back his counsel as "
                                f"the order went out — the war was declared "
                                f"with his objection unheard."),
                            "nation": world.player_nation,
                            "marshal": objector.name,
                        })

        # WB-C: Ally-entry preview with bargain warnings
        from backend.game_logic.diplomacy import (
            build_declaration_preview,
            _allocate_episode_id as _alloc_ep,
        )
        if not diplomatic_data.get("_ally_entry_resolved"):
            preview_ep = diplomatic_data.get("origin_episode_id") or _alloc_ep(world)
            decl_preview = build_declaration_preview(
                world, player, target_nation, episode_id=preview_ep,
            )
            opportunities = decl_preview.get("ally_entry_opportunities", [])
            bargain_warnings = decl_preview.get("bargain_warnings", [])
            if opportunities or bargain_warnings:
                world.pending_ally_entry_opportunities = opportunities
                dialogue = self._build_ally_entry_review_dialogue(
                    world,
                    target_nation,
                    war_objective,
                    preview_ep,
                    opportunities,
                    bargain_warnings,
                    declared_terms=diplomatic_data.get("declared_terms"),
                )
                world.dialogue_manager.open_flow(dialogue)
                return {
                    "success": True,
                    "message": "Review ally entry opportunities before proceeding.",
                    "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                    "ally_entry_preview": {
                        "target_nation": target_nation,
                        "war_objective": war_objective,
                        "opportunities": opportunities,
                        "bargain_warnings": bargain_warnings,
                        "origin_episode_id": preview_ep,
                    },
                    "awaiting_diplomatic_response": True,
                }

        # Execute war declaration
        result = declare_war(
            world,
            player,
            target_nation,
            casus_belli=world.casus_belli.get(world._make_diplo_key(player, target_nation), False),
            origin_episode_id=diplomatic_data.get("origin_episode_id"),
            war_objective=war_objective,
            ally_entry_decisions=diplomatic_data.get("ally_entry_decisions", {}),
            suppress_unresolved_offensive_cascade=True,
            declared_terms=list(diplomatic_data.get("declared_terms") or []),
        )

        if result.get("success"):
            world.diplomatic_points -= dp_cost
            # R23: Marshal trust reactions for war declaration
            self._apply_diplomatic_trust_reactions(world, "war_declaration", target_nation)
            # SR-6a RS-20: the declaration's own rail row ("War with
            # Hanover!") is written by `declare_war`; the PL-14 net had
            # titled the same act "Diplomatic Action Rejected" beside it.
            result["suppress_proposal_result_popup"] = True

        return result

    # ════════════════════════════════════════════════════════════════════════════════
    # SET WAR PURPOSE (WPS-A: defensive war objective)
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_set_war_purpose(self, command: Dict, game_state: Dict) -> Dict:
        """Set war objective for a defensive war. Entry point from executor dispatch."""
        world = game_state.get("world") if isinstance(game_state, dict) else game_state
        cmd = command.get("command", command) if isinstance(command.get("command"), dict) else command
        target_nation = (cmd.get("target_nation")
                         or (cmd.get("diplomatic_data") or {}).get("target_nation"))
        objective_type = (cmd.get("objective_type")
                          or (cmd.get("diplomatic_data") or {}).get("objective_type"))
        # PC-X41 (S14 part 2): a typed purpose that names its objective still
        # reaches the card's articles step, the objective already chosen.
        return self._set_war_purpose_inner(target_nation, objective_type, world,
                                           ask_articles=True)

    def _set_war_purpose_inner(self, target_nation: str, objective_type: str, world,
                               declared_terms: Optional[list] = None,
                               ask_articles: bool = False) -> Dict:
        """Core set_war_purpose logic. 0 AP. PC-R7 (ii) part 2: the purpose
        set mid-war declares its articles too (`declared_terms`)."""
        from backend.game_logic.diplomacy import (
            create_war_objective,
            get_available_war_objectives,
            OBJECTIVE_TYPES,
        )

        if not target_nation:
            return {"success": False, "message": "Sire, against which nation shall we set our purpose?"}

        player = world.player_nation
        current_state = world.get_diplomatic_state(player, target_nation)
        if current_state != "WAR":
            return {"success": False, "message": f"We are not at war with {_court_named(world, target_nation)}, Sire."}

        diplo_key = world._make_diplo_key(player, target_nation)
        existing = world.war_objectives.get(diplo_key, {}).get(player)
        if existing and existing.get("concluded_turn") is None:
            if existing.get("type") != "defense":
                return {
                    "success": False,
                    "message": f"Our war purpose against {_court_named(world, target_nation)} is already set to "
                               f"{existing.get('type', 'unknown').replace('_', ' ')}. "
                               f"It cannot be changed mid-war.",
                }

        if not objective_type:
            objectives = get_available_war_objectives(world, player, target_nation)
            options = []
            for obj in objectives:
                if obj["available"]:
                    options.append({
                        "label": obj["label"],
                        "action": "confirm_set_war_purpose",
                        "objective_type": obj["type"],
                        "target_nation": target_nation,
                    })
            options.append({"label": "Cancel", "action": "reconsider"})

            world.dialogue_manager.open_flow({
                "type": "war_purpose_selection",
                "target_nation": target_nation,
                "message": _war_purpose_prompt(world, target_nation),
                "objectives": objectives,
                "options": options,
                "is_defensive_set": True,
                "blocking": True,
                "turn_created": int(world.current_turn),
            })
            return {
                "success": True,
                "message": _war_purpose_prompt(world, target_nation),
                "war_purpose_popup": {
                    "target_nation": target_nation,
                    "objectives": objectives,
                },
                "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                "awaiting_diplomatic_response": True,
            }

        if objective_type not in OBJECTIVE_TYPES or objective_type in ("defense", "liberation"):
            return {"success": False, "message": f"Invalid war purpose: {objective_type}."}

        availability = {
            obj["type"]: obj
            for obj in get_available_war_objectives(world, player, target_nation)
        }.get(objective_type, {})
        if availability and not availability.get("available", False):
            return {
                "success": False,
                "message": availability.get("reason")
                or f"{objective_type.replace('_', ' ').title()} is not available.",
            }

        if ask_articles and declared_terms is None:
            return self._war_articles_stage(
                world, target_nation=target_nation, objective_type=objective_type,
                declared=[], is_defensive_set=True)

        # World-scoped (1805 pre-slice item 7 family — same defect as the
        # declare_war objective path): legacy global → empty target_regions
        # for Europe-only nations → objective ticking dead.
        target_capital = world.get_nation_capital(target_nation)
        target_regions = [target_capital] if target_capital else []

        if diplo_key not in world.war_objectives:
            world.war_objectives[diplo_key] = {}

        world.war_objectives[diplo_key][player] = create_war_objective(
            objective_type=objective_type,
            declaring_nation=player,
            target_nation=target_nation,
            target_regions=target_regions,
            current_turn=world.current_turn,
        )

        world.log_event({
            "type": "war_objective_declared",
            "declaring_nation": player,
            "target_nation": target_nation,
            "objective_type": objective_type,
            "target_regions": target_regions,
            "turn": int(world.current_turn),
        })

        from backend.game_logic.declared_goals import declare_articles
        _articles = declare_articles(world, player, target_nation, declared_terms or [])
        from backend.game_logic.diplomacy import OBJECTIVE_TYPE_DISPLAY
        display = OBJECTIVE_TYPE_DISPLAY.get(objective_type, objective_type)
        message = f"War purpose declared: {display} against {_court_named(world, target_nation)}."
        if _articles.get("display"):
            message = f"{message} {_articles['display']}"
        return {
            "success": True,
            "message": message,
            "declared_articles": list(_articles.get("articles") or []),
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # THE WAR'S ARTICLES (PC-R7 (ii) part 2 — ruling J's declared goals)
    # ════════════════════════════════════════════════════════════════════════════════

    def _war_articles_stage(self, world, *, target_nation: str, objective_type: str,
                            declared, is_defensive_set: bool) -> Dict:
        """Open the War Purpose card's second step: the objective chosen,
        name up to two articles (`declared_goals.articles_stage_dialogue`)."""
        from backend.game_logic.declared_goals import articles_stage_dialogue
        dialogue = articles_stage_dialogue(
            world, declarer=world.player_nation, target=target_nation,
            objective_type=objective_type, declared=list(declared or []),
            is_defensive_set=is_defensive_set)
        world.dialogue_manager.open_flow(dialogue)
        return {
            "success": True,
            "message": dialogue["message"],
            "war_purpose_popup": {
                "target_nation": target_nation,
                "objectives": dialogue["objectives"],
                "stage": "articles",
                "declared_terms": dialogue["declared_terms"],
            },
            "diplomatic_dialogue": world.pending_diplomatic_dialogue,
            "awaiting_diplomatic_response": True,
        }

    def _war_articles_choice(self, ctx) -> Dict:
        """The objective chosen opens the articles step; an article chosen
        re-opens it with the article declared (two at most); the first
        button declares the war — or sets the purpose — with what is chosen."""
        ctx.world.dialogue_manager.pop()
        objective_type = (ctx.selected.get("objective_type")
                          or ctx.dialogue.get("objective_type"))
        obj_target = ctx.selected.get("target_nation") or ctx.dialogue.get("target_nation")
        if not obj_target:
            return {"success": False, "message": "No target nation specified."}
        defensive = bool(ctx.dialogue.get("is_defensive_set")
                         or ctx.action == "confirm_set_war_purpose")
        declared = [dict(a) for a in (ctx.dialogue.get("declared_terms") or [])
                    if isinstance(a, dict)]
        if ctx.action == "declare_war_article":
            article = ctx.selected.get("article")
            if isinstance(article, dict):
                declared.append(dict(article))
        if ctx.action != "declare_war_articles_done":
            return self._war_articles_stage(
                ctx.world, target_nation=obj_target, objective_type=objective_type,
                declared=declared, is_defensive_set=defensive)
        if defensive:
            return self._set_war_purpose_inner(obj_target, objective_type, ctx.world,
                                               declared_terms=declared)
        return self._execute_diplomatic_declare_war(
            {"target_nation": obj_target, "war_objective": objective_type,
             "declared_terms": declared}, ctx.world)

    # ════════════════════════════════════════════════════════════════════════════════
    # IMPERIAL SETTLEMENT — COMMON PEACE PROPOSAL (Slice C2 / spec §11)
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_request_terms(self, command: Dict, game_state: Dict) -> Dict:
        """SC-30 / Slice G1 — ask the enemy war leader to name terms.

        Writes a `settlement_terms_requests[war_id]` entry with
        `status="requested"`; the AI answers on its next diplomatic phase
        (`ai_diplomacy._resolve_settlement_terms_requests`): a GRANT
        produces a real incoming settlement offer, a REFUSAL arrives with
        voice and a cooldown. Click-time re-runs the affordance
        (`evaluate_request_terms_affordance`) so a stale button can never
        author a request the lifecycle cannot advance. Costs 1 DP; no DP
        is consumed on any refusal path.
        """
        world = game_state.get("world") if isinstance(game_state, dict) else game_state
        cmd = command.get("command", command) if isinstance(command.get("command"), dict) else command
        target_nation = (
            cmd.get("target_nation")
            or (cmd.get("diplomatic_data") or {}).get("target_nation")
        )
        requested_war_id = str(
            cmd.get("war_id")
            or (cmd.get("diplomatic_data") or {}).get("war_id")
            or ""
        )
        player = world.player_nation
        if not requested_war_id:
            # Typed route: resolve the war from the named court (the same
            # resolver the settlement mount uses — multi-war ambiguity
            # refuses rather than picking a fallback war).
            if not target_nation:
                return {
                    "success": False,
                    "message": (
                        "Sire, whose terms shall I request? Name the court "
                        "or open the war detail."
                    ),
                }
            from backend.game_logic.settlement_helpers import (
                resolve_or_backfill_war_instance_for_settlement,
            )
            resolution = resolve_or_backfill_war_instance_for_settlement(
                world, player, str(target_nation),
            )
            if not resolution.get("ok"):
                from backend.display_names import (
                    settlement_disabled_reason_display,
                )
                err = str(resolution.get("error") or "request_terms_ineligible")
                return {
                    "success": False,
                    "error": err,
                    "error_display": settlement_disabled_reason_display(err),
                    "message": settlement_disabled_reason_display(err),
                }
            requested_war_id = str(resolution.get("war_id") or "")

        from backend.game_logic.settlement_routes import (
            evaluate_request_terms_affordance,
        )
        affordance = evaluate_request_terms_affordance(world, requested_war_id)
        state = str(affordance.get("state") or "absent")
        if state != "available":
            from backend.display_names import settlement_disabled_reason_display
            reason = str(affordance.get("reason") or "request_terms_ineligible")
            # PC15-11: the reason CODE now resolves to its own sentence
            # (war_not_multi_party, offer_already_pending, ...) — the old
            # fallback flattened every structural refusal to "not
            # available for this pair" with no reason and no remedy.
            display = (
                str(affordance.get("reason_display") or "")
                or settlement_disabled_reason_display(reason)
            )
            return {
                "success": False,
                "error": reason,
                "error_display": display,
                "message": display,
            }

        dp_cost = 1
        if int(getattr(world, "diplomatic_points", 0)) < dp_cost:
            return {
                "success": False,
                "message": (
                    f"Insufficient Diplomatic Points. Need {dp_cost}, "
                    f"have {int(world.diplomatic_points)}."
                ),
            }

        war = (getattr(world, "war_instances", {}) or {}).get(requested_war_id) or {}
        from backend.game_logic.ai_diplomacy import (
            _settlement_offer_opposing_side_leader,
            _settlement_request_war_label,
        )
        side_by_nation = war.get("side_by_nation") or {}
        player_side = side_by_nation.get(player)
        answering_leader = str(
            _settlement_offer_opposing_side_leader(war, player_side=player_side)
            or ""
        )
        war_label = _settlement_request_war_label(
            war, requested_war_id, player=player, world=world)

        world.diplomatic_points -= dp_cost
        requests = getattr(world, "settlement_terms_requests", None)
        if not isinstance(requests, dict):
            requests = {}
            world.settlement_terms_requests = requests
        requests[requested_war_id] = {
            "status": "requested",
            "requested_turn": int(getattr(world, "current_turn", 0) or 0),
            "resolved_turn": None,
            "resolve_reason": "",
            "cooldown_until_turn": 0,
            "answering_leader": answering_leader,
        }
        if hasattr(world, "log_event"):
            world.log_event({
                "type": "settlement_terms_requested",
                "nation": player,
                "war_id": requested_war_id,
                "war_label": war_label,
                "answering_leader": answering_leader,
                "turn": int(getattr(world, "current_turn", 0) or 0),
            })
        from backend.game_logic.diplomatic_templates import (
            resolve_settlement_voice_line,
        )
        # PC15-6: the player may have NAMED a covered court that is not
        # the coalition's leader ("request terms from Austria" in the
        # Britain-led war). Leader-authored terms are the design — but the
        # substitution must say itself, or it reads as a misroute.
        named_court = str(target_nation or "")
        if named_court and named_court != answering_leader:
            line = resolve_settlement_voice_line(
                "settlement_request_terms_sent_for_court_talleyrand",
                court=answering_leader, named_court=named_court,
                war_label=war_label,
            )
        else:
            line = resolve_settlement_voice_line(
                "settlement_request_terms_sent_talleyrand",
                court=answering_leader, war_label=war_label,
            )
        return {
            "success": True,
            "message": line,
            "war_id": requested_war_id,
            "request_terms_state": dict(requests[requested_war_id]),
            "suppress_proposal_result_popup": False,
        }

    def _execute_propose_common_peace(self, command: Dict, game_state: Dict) -> Dict:
        """Open the C2 settlement_confirm dialogue for a common peace.

        Spec §11 entry point. Resolves (or lazy-backfills) a war_instance
        for the (player, target_nation) pair, then stages the
        settlement_confirm dialogue via
        ``stage_settlement_confirm``. Returns the staged dialogue so the
        Godot review surface can render it. The actual ratification runs
        through the existing `confirm_settlement` /
        `revise_settlement_terms` / `back_out_settlement` dialogue
        actions handled in ``handle_settlement_dialogue_action``.
        """
        world = game_state.get("world") if isinstance(game_state, dict) else game_state
        cmd = command.get("command", command) if isinstance(command.get("command"), dict) else command
        target_nation = (
            cmd.get("target_nation")
            or (cmd.get("diplomatic_data") or {}).get("target_nation")
        )
        requested_war_id = (
            cmd.get("war_id")
            or (cmd.get("diplomatic_data") or {}).get("war_id")
            or ""
        )
        if not target_nation:
            return {
                "success": False,
                "message": "Sire, with which court shall we open the settlement?",
            }
        player = world.player_nation
        if target_nation == player:
            return {
                "success": False,
                "message": "We cannot open a settlement with ourselves, Sire.",
            }
        from backend.game_logic.settlement_helpers import (
            resolve_or_backfill_war_instance_for_settlement,
        )
        resolution = resolve_or_backfill_war_instance_for_settlement(
            world, player, target_nation, requested_war_id=str(requested_war_id or ""),
        )
        if not resolution.get("ok"):
            err = resolution.get("error", "")
            from backend.display_names import settlement_disabled_reason_display
            if err == "not_at_war":
                return {
                    "success": False,
                    "message": f"We are not at war with {_court_named(world, target_nation)}, Sire.",
                    "error": err,
                    "error_display": settlement_disabled_reason_display(err),
                }
            if err == "self_settlement":
                return {
                    "success": False,
                    "message": "We cannot open a settlement with ourselves, Sire.",
                    "error": err,
                    "error_display": settlement_disabled_reason_display(err),
                }
            display_reason = settlement_disabled_reason_display(err)
            refusal = {
                "success": False,
                "error": err,
                "error_display": display_reason,
                "message": (
                    f"Sire, the chancery cannot open a settlement with "
                    f"{_court_named(world, target_nation)}: {display_reason}"
                ),
            }
            # G4F-21: an archived war names its recovery surface so the
            # client can route to settlement history even on a cache miss.
            if resolution.get("recovery_route"):
                refusal["recovery_route"] = resolution["recovery_route"]
            return refusal
        war_id = resolution["war_id"]
        # GT-Slice-4: the editor's structured Submit-for-Review POST is
        # retired (verify-dead pass — no non-editor producer carried
        # `settlement_terms` / `selected_target_nation` /
        # `covered_enemy_participants` on /command, and the CommandRequest
        # fields are removed with it). Opening a settlement always lands the
        # guided PROPOSE surface; REVIEW is reached only through the
        # `submit_settlement_for_review` dialogue action.
        from backend.game_logic.settlement_staging import (
            stage_settlement_confirm,
            load_scoped_settlement_draft,
        )
        # SC-5R-2 draft round-trip: opening Settlement restores any scoped
        # draft the player previously authored for the same war (the PF-2
        # war-scoped fallback inside `load_scoped_settlement_draft`), so a
        # Back Out -> reopen resumes the in-progress settlement. Same-turn
        # only: end_turn cleanup clears `pending_settlement_drafts_by_key`.
        settlement_terms = None
        restored_draft_from_scope = False
        try:
            restored = load_scoped_settlement_draft(
                world,
                war_id=war_id,
                selected_target_nation=target_nation,
                covered_enemy_participants=[],
            )
        except Exception as exc:
            report(exc, "diplomatic_executor.DiplomaticExecutor._execute_propose_common_peace: load_scoped_settlement_draft")
            restored = None
        if restored:
            settlement_terms = [dict(t) for t in restored if isinstance(t, dict)]
            if settlement_terms:
                restored_draft_from_scope = True
        # Re-front Slice 1 §3a: the landing for opening a settlement is the
        # conversational PROPOSE surface (Talleyrand baseline + per-court
        # acceptance + dials + the guided demand rows).
        # K item 6 (PC-R8, §46): a table road the counsel named opens with
        # the coverage it priced ("Open Settlement with Austria alone") —
        # the wizard's structured field; absent, the whole table as before.
        _counsel_coverage = [
            str(n) for n in (cmd.get("covered_enemy_participants") or []) if n]
        # PC-R7 (ii) part 3: "Outbid <payer>'s Bond" opens the table with
        # France's bid staged on the draft it would open with (the declared
        # articles, else the bare peace) — `bond.bid_opening_terms`.
        if int(cmd.get("bond_bid") or 0) > 0 and not settlement_terms:
            from backend.game_logic.bond import bid_opening_terms
            settlement_terms = bid_opening_terms(
                world, war_id=war_id, payer=player, court=target_nation,
                amount=int(cmd.get("bond_bid") or 0),
                covered=_counsel_coverage or [target_nation])
        # S14E-D7 / S14E-X34: "Open Settlement with <court> alone" from the
        # counsel's lever opens the table with the payment the counsel quoted
        # staged — the offer row opens at that sum (the way the bid is staged),
        # on the court alone only (the quote is the alone table's) and funded
        # or not at all (`cabinet_rows.lever_offer_opening_terms`); a draft the
        # player holds for the war (a Back Out round trip restored it) keeps
        # its other lines and takes the payment as its one gold line to the
        # court. Any other open keeps its default.
        if (int(cmd.get("gold_offer") or 0) > 0 and not int(cmd.get("bond_bid") or 0)
                and _counsel_coverage == [str(target_nation)]):
            from backend.game_logic.cabinet_rows import lever_offer_opening_terms
            settlement_terms = lever_offer_opening_terms(
                world, war_id=war_id, payer=player, court=target_nation,
                amount=int(cmd.get("gold_offer") or 0), covered=_counsel_coverage,
                base_terms=settlement_terms) or settlement_terms
        result = stage_settlement_confirm(
            world,
            war_id=war_id,
            actor_nation=player,
            settlement_terms=settlement_terms,
            selected_target_nation=target_nation,
            covered_enemy_participants=_counsel_coverage or None,
            density="medium",
            caller_kind="player_editor",
            white_peace=False,
            dialogue_mode="PROPOSE",
        )
        if resolution.get("backfilled"):
            result["war_instance_backfilled"] = True
        if restored_draft_from_scope:
            result["draft_restored_from_scope"] = True
        if (
            result.get("success")
            and isinstance(result.get("diplomatic_dialogue"), dict)
            and str(result["diplomatic_dialogue"].get("dialogue_mode") or "").upper() == "PROPOSE"
        ):
            # Re-front Slice 1 §3a: initial Open Settlement / reopen lands the
            # conversational PROPOSE surface (Talleyrand baseline + per-court
            # acceptance), replacing the old blank-EDIT mount. Persist the
            # staged baseline (or restored) terms to the scoped store so a
            # same-turn Back Out (suspend_settlement_editor) or reopen restores
            # them; end-turn discard clears the scoped store per SC-5R-1.
            staged_dialogue = result["diplomatic_dialogue"]
            staged_terms = [
                dict(t) for t in (staged_dialogue.get("settlement_terms") or [])
                if isinstance(t, dict)
            ]
            if staged_terms:
                from backend.game_logic.settlement_staging import (
                    save_scoped_settlement_draft,
                )
                save_scoped_settlement_draft(
                    world,
                    war_id=war_id,
                    selected_target_nation=(
                        staged_dialogue.get("selected_target_nation") or target_nation
                    ),
                    covered_enemy_participants=(
                        staged_dialogue.get("covered_enemy_participants") or []
                    ),
                    settlement_terms=staged_terms,
                )
            result["propose_on_mount"] = True
        result.setdefault("awaiting_diplomatic_response", True)
        return result

    def _execute_propose_white_peace(self, command: Dict, game_state: Dict) -> Dict:
        """Open the labeled White Peace settlement_confirm dialogue.

        SETTLEMENT_UI_CLEANUP_SPEC v0.28 G2-Slice-W1 White Peace Affordance:
        stages the same `settlement_confirm` dialogue type as
        `propose_common_peace` but with `settlement_terms=[]` and
        `white_peace=True`, which bypasses the editor empty-Ratify gate
        and propagates the labeled outcome into `settlement_summary`.
        """
        world = game_state.get("world") if isinstance(game_state, dict) else game_state
        cmd = command.get("command", command) if isinstance(command.get("command"), dict) else command
        target_nation = (
            cmd.get("target_nation")
            or (cmd.get("diplomatic_data") or {}).get("target_nation")
        )
        requested_war_id = (
            cmd.get("war_id")
            or (cmd.get("diplomatic_data") or {}).get("war_id")
            or ""
        )
        if not target_nation:
            return {
                "success": False,
                "message": "Sire, which court shall we offer a white peace?",
            }
        player = world.player_nation
        if target_nation == player:
            return {
                "success": False,
                "message": "We cannot offer a white peace to ourselves, Sire.",
            }
        from backend.game_logic.settlement_helpers import (
            resolve_or_backfill_war_instance_for_settlement,
        )
        # DD1-4 (DD-1 Slice B): a white peace on a LIVE war the player
        # names reads the settlement road's own eligibility gate FIRST —
        # a war gone one-on-one refuses as `one_to_one_war` (the preview's
        # own clause), not as "changed while the review was open", which
        # the backfill resolver answered for a pair whose sides no longer
        # hold both courts.
        _requested = str(requested_war_id or "").strip()
        _live = (getattr(world, "war_instances", {}) or {}).get(_requested) if _requested else None
        if isinstance(_live, dict) and _live.get("ended_turn") is None:
            from backend.game_logic.settlement_validation import (
                evaluate_open_settlement_eligibility,
            )
            _elig = evaluate_open_settlement_eligibility(
                world, war_id=_requested, actor_nation=player,
                ignore_active_dialogue=True)
            if (not _elig.get("available")
                    and str(_elig.get("error") or "") == "one_to_one_war"):
                from backend.display_names import settlement_disabled_reason_display
                _display = settlement_disabled_reason_display("one_to_one_war")
                return {
                    "success": False,
                    "error": "one_to_one_war",
                    "error_display": _display,
                    "message": (
                        f"Sire, the chancery cannot offer a white peace to "
                        f"{_court_named(world, target_nation)}: {_display}"
                    ),
                }
        resolution = resolve_or_backfill_war_instance_for_settlement(
            world, player, target_nation, requested_war_id=str(requested_war_id or ""),
        )
        if not resolution.get("ok"):
            err = resolution.get("error", "")
            from backend.display_names import settlement_disabled_reason_display
            display_reason = settlement_disabled_reason_display(err)
            return {
                "success": False,
                "error": err,
                "error_display": display_reason,
                "message": (
                    f"Sire, the chancery cannot offer a white peace to "
                    f"{_court_named(world, target_nation)}: {display_reason}"
                ),
            }
        war_id = resolution["war_id"]
        from backend.game_logic.settlement_staging import stage_settlement_confirm
        selected_target = (
            cmd.get("selected_target_nation")
            or (cmd.get("diplomatic_data") or {}).get("selected_target_nation")
            or target_nation
        )
        covered_enemies = (
            cmd.get("covered_enemy_participants")
            or (cmd.get("diplomatic_data") or {}).get("covered_enemy_participants")
        )
        result = stage_settlement_confirm(
            world,
            war_id=war_id,
            actor_nation=player,
            settlement_terms=[],
            selected_target_nation=selected_target,
            covered_enemy_participants=covered_enemies,
            density="medium",
            caller_kind="player_editor",
            white_peace=True,
        )
        # DDB-24 (Pre-Deploy S13b part 2): a white peace asked of ONE court
        # stages the whole war on purpose — the review says so, beside the
        # per-court road (diplomacy-first #2 picked Austria and got Austria +
        # Britain + Russia, unannounced).
        _wp = result.get("diplomatic_dialogue") if isinstance(result, dict) else None
        if isinstance(_wp, dict):
            from backend.display_names import display_nation as _dn
            _courts = [str(c) for c in (_wp.get("covered_enemy_participants") or []) if c]
            if len(_courts) > 1 and target_nation in _courts:
                _names = ", ".join(_dn(c) for c in _courts[:-1]) + f" and {_dn(_courts[-1])}"
                # The per-court road by the label the review itself carries.
                _road = ""
                _labels = [str(o.get("label") or "") for o in (_wp.get("options") or [])
                           if isinstance(o, dict)]
                for _row in _wp.get("per_court_acceptance") or []:
                    if isinstance(_row, dict) and _row.get("nation") == target_nation:
                        _labels += [str(a.get("label") or "") for a in
                                    (_row.get("dial_actions") or [])
                                    if isinstance(a, dict)]
                for _label in _labels:
                    # S14D-X34 (October 23, 2026): the act has ONE name on every
                    # surface — the rejected popup's option now carries the chip's.
                    if (_dn(target_nation) in _label or target_nation in _label) and (
                            _label.startswith("Separate peace with")):
                        _road = _label
                        break
                _how = (f"choose '{_road}'" if _road
                        else "take the per-court road on its row")
                _note = (f"This white peace settles the whole war — with {_names}. "
                         f"To settle with {_dn(target_nation)} alone, {_how}.")
                _wp["scope_note"] = _note
                _wp["talleyrand_text"] = f"{_note} {_wp.get('talleyrand_text') or ''}".strip()
                result["message"] = _wp["talleyrand_text"]
        if resolution.get("backfilled"):
            result["war_instance_backfilled"] = True
        result.setdefault("awaiting_diplomatic_response", True)
        return result

    # ════════════════════════════════════════════════════════════════════════════════
    # REPUDIATE BARGAIN (WB-C §8.9.C)
    # ════════════════════════════════════════════════════════════════════════════════

    def _confirm_repudiate_bargain_from_dialogue(self, selected: Dict, dialogue: Dict, world) -> Dict:
        """Spend the AP and resolve a blocking repudiate confirmation."""
        from backend.game_logic.diplomacy import repudiate_bargain as _repudiate

        bargain_id = selected.get("bargain_id") or dialogue.get("context", {}).get("bargain_id")
        if not bargain_id:
            world.dialogue_manager.pop()
            return {"success": False, "message": "No bargain was selected for repudiation."}
        action_cost = int(world.get_action_cost("repudiate_bargain"))
        if world.actions_remaining < action_cost:
            return {
                "success": False,
                "message": f"Not enough actions! Need {action_cost}, have {world.actions_remaining}.",
            }

        world.dialogue_manager.pop()
        result = _repudiate(world, str(bargain_id))
        if result.get("success"):
            # ACH-1: the breach's price, charged once and said — a typed
            # answer rides `/command`, whose reply read no `cost` here. ONE
            # use at the verb's table price (the loop charged the price per
            # use, `action_cost` times: the same 1 today, its square later).
            result["action_info"] = world.get_action_info(
                world.spend_actions("repudiate_bargain")["action_cost"])
        return result

    def _execute_repudiate_bargain(self, diplomatic_data: Dict, world) -> Dict:
        """Handle explicit bargain repudiation. Routes into WB-B breach rules."""
        from backend.game_logic.diplomacy import (
            repudiate_bargain as _repudiate,
            _get_live_bargains,
        )

        bargain_id = diplomatic_data.get("bargain_id")
        target_nation = diplomatic_data.get("target_nation")

        if not bargain_id and target_nation:
            for b in _get_live_bargains(world):
                if b.get("beneficiary") == target_nation:
                    bargain_id = str(b.get("id"))
                    break
            if not bargain_id:
                # PC-X44: the court named, and no bargain with it — said so
                # (the Cabinet's row is offered only where one stands).
                return {"success": False,
                        "message": (f"We have struck no war bargain with {_court_named(world, target_nation)} "
                                    f"to repudiate, Sire.")}

        if not bargain_id:
            live = _get_live_bargains(world)
            if not live:
                return {"success": False, "message": "There are no active bargains to repudiate, Sire."}
            if len(live) == 1:
                bargain_id = str(live[0].get("id"))
            else:
                summaries = []
                for b in live:
                    summaries.append(
                        f"  #{b.get('id')}: {b.get('beneficiary')} — claim on {b.get('claim_term', {}).get('claim_region', '?')}"
                    )
                return {
                    "success": False,
                    "message": "Which bargain shall we repudiate?\n" + "\n".join(summaries),
                }

        if not diplomatic_data.get("confirmed_repudiation"):
            commitments = getattr(world, "diplomatic_commitments", {})
            bargain = commitments.get(str(bargain_id), {})
            beneficiary = bargain.get("beneficiary", "Unknown")
            claim_region = bargain.get("claim_term", {}).get("claim_region", "Unknown")
            dialogue = {
                "type": "proposal_confirm",
                "target_nation": beneficiary,
                "proposal_type_display": "Repudiate Bargain",
                "proposal_terms_summary": [
                    f"Break the bargain with {beneficiary} over {claim_region}.",
                    "France takes the breach penalties immediately.",
                ],
                "warnings": [{
                    "severity": "critical",
                    "text": "Repudiation marks France as the fault nation and records a betrayal strike.",
                }],
                "talleyrand_text": (
                    f"Sire, repudiating our bargain with {beneficiary} over {claim_region} "
                    f"will mark us as oath-breakers. Shall I proceed?"
                ),
                "context": {"bargain_id": str(bargain_id)},
                "options": [
                    {
                        "label": "Repudiate Bargain",
                        "description": "Break the bargain and accept the fallout.",
                        "action": "confirm_repudiate_bargain",
                        "bargain_id": str(bargain_id),
                    },
                    {"label": "Reconsider", "description": "Leave the bargain intact.", "action": "reconsider"},
                ],
                "blocking": True,
                "turn_created": int(world.current_turn),
            }
            world.dialogue_manager.open_flow(dialogue)
            return {
                "success": True,
                "message": dialogue["talleyrand_text"],
                "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                "awaiting_diplomatic_response": True,
                "no_action_cost": True,
            }

        result = _repudiate(world, bargain_id)
        return result

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC ULTIMATUM
    # ════════════════════════════════════════════════════════════════════════════════

    def _execute_diplomatic_ultimatum(self, diplomatic_data: Dict, world) -> Dict:
        """Handle ultimatum command (PL-14 rework). Pushes ultimatum_confirm dialogue.

        Costs 2 DP (deducted on delivery, not here). Pure coercive extortion:
        demands only, no state change, instant resolution.
        """
        from backend.game_logic.diplomatic_templates import generate_ultimatum_terms
        from backend.game_logic.diplomatic_dialogue import _enrich_ultimatum_dialogue
        confirmed_objection = bool(diplomatic_data.get("confirmed_objection"))

        target_nation = diplomatic_data.get("target_nation")
        if not target_nation:
            return {
                "success": False,
                "message": f"Sire, to which nation shall we deliver this ultimatum? Specify: {_specify_courts(world)}.",
            }

        player = world.player_nation
        current_state = world.get_diplomatic_state(player, target_nation)

        # Pre-validation: WAR blocked
        if current_state == "WAR":
            return {
                "success": False,
                "message": f"We are already at war with {_court_named(world, target_nation)}, Sire. Use a peace proposal with harsh demands instead.",
            }

        # Pre-validation: ARMISTICE blocked (AM-15.2)
        if current_state == "ARMISTICE":
            return {
                "success": False,
                "message": f"An armistice is in effect with {_court_named(world, target_nation)}, Sire. Honor the terms before making new demands.",
            }

        # Pre-validation: Vassal blocked
        vassals = getattr(world, 'vassals', {})
        if target_nation in vassals:
            return {
                "success": False,
                "message": f"{_court_named(world, target_nation, start=True)} is our vassal, Sire. Use investment or autonomy changes instead.",
            }

        # PL-14 §4: Global cooldown check (5-turn across ALL nations)
        ult_cd = getattr(world, 'ultimatum_global_cooldown', 0)
        if ult_cd > 0:
            return {
                "success": False,
                "message": f"Talleyrand advises patience, Sire. Our last ultimatum "
                           f"was too recent — we must wait {int(ult_cd)} more turns.",
            }

        # DP check (2 DP) — verify can afford before showing preview
        dp_cost = 2
        if world.diplomatic_points < dp_cost:
            return {
                "success": False,
                "message": f"Insufficient Diplomatic Points. Ultimatum costs {dp_cost} DP, but we have {int(world.diplomatic_points)}.",
                "diplomatic_dialogue": None,
                "awaiting_diplomatic_response": False,
            }

        # Talleyrand STRONG objection if threat is high
        threat_level = getattr(world, 'threat_level', 0)
        if threat_level > 50 and not confirmed_objection and not world.diplomatic_objection_popup:
            world.diplomatic_objection_popup = {
                "type": "talleyrand_objection",
                "severity": "STRONG",
                "message": (f"Sire, an ultimatum to {_court_named(world, target_nation)} while our threat level stands at "
                            f"{int(threat_level)} is most unwise. The other powers will see this as "
                            f"further aggression."),
                "action": "diplomatic_ultimatum",
                "target_nation": target_nation,
            }
            return {
                "success": True,
                "message": world.diplomatic_objection_popup["message"],
                "diplomatic_objection_popup": world.diplomatic_objection_popup,
            }

        # ── Build terms via generate_ultimatum_terms ──
        terms = generate_ultimatum_terms(target_nation, world)

        # ── Build splash damage preview (§3b) ──
        splash_preview = []
        _SPLASH_TIERS = {
            "ALLIANCE": 15,
            "DEFENSIVE_ALLIANCE": 12,
            "NON_AGGRESSION": 8,
            "OPEN_BORDERS": 5,
        }
        for nation in world.get_active_nations():
            if nation == player or nation == target_nation:
                continue
            nation_state_with_target = world.get_diplomatic_state(nation, target_nation)
            penalty = _SPLASH_TIERS.get(nation_state_with_target, 0)
            if penalty > 0:
                splash_preview.append({
                    "nation": nation,
                    "treaty_with_target": nation_state_with_target,
                    "relation_penalty": -penalty,
                })

        # ── Push ultimatum_confirm dialogue ──
        dialogue = {
            "type": "ultimatum_confirm",
            "target_nation": target_nation,
            "turn_created": int(world.current_turn),
            "prompt": (f"Talleyrand presents the ultimatum terms for {_court_named(world, target_nation)}. "
                       f"These demands are backed by military force — {_court_named(world, target_nation)} must comply or face consequences."),
            "options": [
                {"label": "Customize Demands", "action": "ultimatum_customize"},
                {"label": "Use Suggested", "action": "execute_ultimatum", "terms": terms},
                {"label": "Reconsider", "action": "reconsider"},
            ],
            "terms": terms,
            "splash_damage_preview": splash_preview,
            "threat_increase_preview": "+15 threat on delivery, +5 if accepted",
            "context": {"modify_count": 0},
        }

        # Enrich with acceptance estimate
        dialogue = _enrich_ultimatum_dialogue(dialogue, target_nation, world)

        world.dialogue_manager.push(dialogue)

        return {
            "success": True,
            "message": dialogue["prompt"],
            "diplomatic_dialogue": dialogue,
            "awaiting_diplomatic_response": True,
        }

    # ════════════════════════════════════════════════════════════════════════════════
    # ULTIMATUM DEMAND APPLICATION (PL-14 §7)
    # ════════════════════════════════════════════════════════════════════════════════

    def _apply_ultimatum_demands(self, demands: list, target_nation: str, world,
                                 beneficiary: str = None) -> list:
        """Apply ultimatum demands immediately. Returns list of transfer descriptions.

        NA-5 §8 (GR5): the SAME applier serves both directions. Default
        (beneficiary omitted) is the player-issued path, byte-identical.
        The AI-issued accept path calls it with target_nation=the player and
        beneficiary=the issuing court — gold/territory/manpower flow player
        to AI through the same arms. AI-4a step 5: the annexation threat is
        keyed to the BENEFICIARY's own slot, whoever annexes — the player
        path is byte-identical."""
        from backend.game_logic.coalition import add_threat

        player = beneficiary or world.player_nation
        beneficiary_is_player = player == world.player_nation
        descriptions = []

        for demand in demands:
            dtype = demand.get("type", "")
            value = demand.get("value", 0)

            if dtype == "gold_lump":
                available = world.nation_gold.get(target_nation, 0)
                transfer = min(int(value), max(0, available))
                if transfer > 0:
                    world.nation_gold[target_nation] = world.nation_gold.get(target_nation, 0) - transfer
                    world.nation_gold[player] = world.nation_gold.get(player, 0) + transfer
                    # IQ1-2 (3): the gold left the YIELDING court's chest at
                    # its own decision (Yield, not a tax) — recorded against
                    # the payer, never the beneficiary. GR5: `target_nation`
                    # is whoever yielded, player or AI.
                    world.record_gold_spent(target_nation, int(transfer))
                    descriptions.append(f"{transfer} gold seized")

            elif dtype == "gold_per_turn":
                diplo_key = world._make_diplo_key(player, target_nation)
                new_clause = {"type": "gold_per_turn", "from": target_nation, "to": player, "amount": int(value)}
                existing = world.active_treaties.get(diplo_key)
                if existing:
                    # AM-15.1: Merge into existing treaty instead of overwriting
                    existing.setdefault("clauses", []).append(new_clause)
                else:
                    world.active_treaties[diplo_key] = {
                        "nations": [player, target_nation],
                        "type": "ultimatum_tribute",
                        "is_ultimatum_tribute": True,
                        "clauses": [new_clause],
                        "turn_signed": int(world.current_turn),
                        "harshness": 1.0,
                    }
                descriptions.append(f"{int(value)} gold/turn tribute")

            elif dtype == "territory_cede":
                region_names = demand.get("regions", [])
                # AM-20.2: Hard guard — refuse transfer that would eliminate nation
                target_current = set(world.get_nation_regions(target_nation))
                if target_current and len(target_current - set(region_names)) == 0:
                    descriptions.append("(territory transfer refused — would eliminate nation)")
                    continue
                transferred = []
                for rname in region_names:
                    region = world.regions.get(rname)
                    if region and region.controller == target_nation:
                        region.controller = player
                        region.stability = 50
                        transferred.append(rname)
                        # GE-1: a province YIELDED to an ultimatum is signed
                        # away — titled at once, like any cession (§2.2).
                        from backend.game_logic import game_end as _ge
                        _ge.record_province_title(
                            world, rname, _ge.TITLE_TREATY,
                            target_nation, player)
                if transferred:
                    world.invalidate_active_nations_cache()
                    add_threat(world, 8 * len(transferred), "ultimatum_annex",
                               target=player)
                    descriptions.append(f"{', '.join(transferred)} annexed")

            elif dtype in ("manpower", "manpower_infantry", "manpower_cavalry", "manpower_artillery"):
                unit_type = dtype.replace("manpower_", "") if "_" in dtype else "infantry"
                from_pool = world.manpower_pools.get(target_nation, {})
                to_pool = world.manpower_pools.get(player, {})
                transfer = min(int(value), from_pool.get(unit_type, 0))
                # T0-D (GR-34): never debit for a pool that cannot receive.
                if player not in world.manpower_pools:
                    transfer = 0
                if transfer > 0 and target_nation in world.manpower_pools:
                    world.manpower_pools[target_nation][unit_type] = max(
                        0, from_pool.get(unit_type, 0) - transfer)
                if transfer > 0 and player in world.manpower_pools:
                    world.manpower_pools[player][unit_type] = (
                        to_pool.get(unit_type, 0) + transfer)
                if transfer > 0:
                    type_label = {"infantry": "infantry conscripts", "cavalry": "cavalry mounts",
                                  "artillery": "artillery batteries"}.get(unit_type, "conscripts")
                    descriptions.append(f"{transfer} {type_label}")

        return descriptions

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC TRUST REACTIONS
    # ════════════════════════════════════════════════════════════════════════════════

    def _apply_diplomatic_trust_reactions(self, world, event_type: str, target_nation: str = None):
        """Apply marshal trust reactions for diplomatic events (R23).

        Event types: war_declaration, treaty_signed, treaty_broken,
                     ultimatum_issued, vassal_created, alliance_formed
        """
        # Trust reaction table: event_type -> personality_string -> trust_delta
        _DIPLOMATIC_TRUST_REACTIONS = {
            "war_declaration": {
                "aggressive": 3, "cautious": -3, "literal": 0, "balanced": 0,
            },
            "treaty_signed": {
                "aggressive": -2, "cautious": 3, "literal": 1, "balanced": 1,
            },
            "treaty_broken": {
                "aggressive": 1, "cautious": -3, "literal": -2, "balanced": -1,
            },
            "ultimatum_issued": {
                "aggressive": 2, "cautious": -2, "literal": 0, "balanced": 0,
            },
            "vassal_created": {
                "aggressive": 2, "cautious": -1, "literal": 1, "balanced": 1,
            },
            "alliance_formed": {
                "aggressive": -1, "cautious": 2, "literal": 1, "balanced": 1,
            },
        }

        reactions = _DIPLOMATIC_TRUST_REACTIONS.get(event_type, {})
        if not reactions:
            return

        # V2-16: Track per-turn cap (+/-5) via world-level dict (survives save/load)
        trust_applied = world.diplomatic_trust_applied

        for m_name, m_obj in world.marshals.items():
            if m_obj.nation != world.player_nation:
                continue

            personality = getattr(m_obj, 'personality', None)
            if not personality:
                continue

            delta = reactions.get(personality, 0)
            if delta == 0:
                continue

            # Per-turn cap tracking
            applied = trust_applied.get(m_name, 0)
            remaining = 5 - abs(applied)
            if remaining <= 0:
                continue
            clamped_delta = max(-remaining, min(remaining, delta))

            m_obj.trust.modify(clamped_delta)
            trust_applied[m_name] = applied + clamped_delta

    # ════════════════════════════════════════════════════════════════════════════════
    # DIPLOMATIC DIALOGUE RESPONSE HANDLER
    # ════════════════════════════════════════════════════════════════════════════════

    def handle_diplomatic_dialogue_response(
        self, choice, game_state: Dict, action_params: Optional[Dict] = None,
        dialogue_id=None, raw_text: Optional[str] = None,
    ) -> Dict:
        """Handle player's response to a diplomatic dialogue.

        Args:
            choice: int (1-based option index) or str (keyword match)
            game_state: Current game state
            action_params: structured fields for an affordance that does not
                ride on the keyword-matched ``options[]`` surface (Re-front
                Slice 2 settlement Tier-2 dials / coverage edits / focus, which
                live on per-court rows and rail buttons and carry ``scope`` /
                ``nation``).
            dialogue_id: W6-0 (BUG-CA-7) — the identity of the dialogue the
                client actually RENDERED. When provided and it differs from
                the current top-of-stack dialogue's id, the choice is NOT
                applied (the stack shifted between presentation and answer);
                the current dialogue is re-attached instead. The typed
                terminal path omits it (it always answers the visible top).
            raw_text: CA9 — the player's line, VERBATIM, passed only by the
                typed terminal routes. A typed answer carries no
                ``dialogue_id``, so the W6-0 binding above cannot protect it;
                what it carries instead is the court's name, in the player's
                own words. Measured live: with Prussia's proposal active,
                ``accept Portugal's proposal`` signed a permanent treaty
                **with Prussia**. When this names a court that is not the
                one on the table, the answer is refused and the court that
                *is* on the table is named.

        Returns:
            Result dict with success, message, and any new state.
        """
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "Error: No world state"}

        if world.pending_diplomatic_dialogue is None:
            return {"success": False, "message": "No diplomatic matter awaits your attention, Sire."}

        dialogue = world.pending_diplomatic_dialogue

        # ── W6-0 (BUG-CA-7): bind the response to the PRESENTED dialogue ──
        # This check runs FIRST, before any choice parsing: an answer aimed at
        # a dialogue that is no longer on top must never land on whatever
        # replaced it (live audit: answering Britain's settlement offer
        # rejected Saxony's never-seen proposal).
        if dialogue_id is not None:
            try:
                requested_id = int(dialogue_id)
            except (TypeError, ValueError):
                requested_id = None
            current_id = dialogue.get("dialogue_id")
            if (requested_id is not None and requested_id >= 0
                    and current_id is not None
                    and requested_id != int(current_id)):
                from backend.display_names import humanize_entity_name
                concerns = (
                    dialogue.get("target_nation")
                    or dialogue.get("proposer_nation")
                    or dialogue.get("ally_nation")
                    or dialogue.get("context", {}).get("source_nation")
                    or ""
                )
                concerns_display = humanize_entity_name(str(concerns)) if concerns \
                    else "another court"
                # PC15-10 B3 (spec §4 F6, W7): the answer was aimed at a
                # HYBRID a new flow displaced into the queue. Its modal was
                # consumed at first delivery, so it is re-issued now; the
                # FA-N5 delivery gate holds it until the hybrid is current
                # again, and the refusal says the crisis will return.
                _returns = _reissue_displaced_hybrid(world, requested_id)
                return {
                    "success": False,
                    "stale_dialogue": True,
                    "message": (
                        f"Sire, another matter has arrived since — this "
                        f"concerns {concerns_display}. Your earlier answer was "
                        f"not delivered; the matter before you awaits your "
                        f"decision." + (f" {_returns}" if _returns else "")
                    ),
                    "diplomatic_dialogue": dialogue,
                }

        # ── CA9: bind a TYPED response to the court the player named ──
        # The sibling of the W6-0 check above, for the surface that has no
        # dialogue id. Runs before any choice parsing, for the same reason.
        if raw_text:
            from backend.commands.dialogue_routing import (
                court_mismatch_refusal, matter_mismatch_refusal,
            )
            _mismatch = court_mismatch_refusal(world, dialogue, raw_text)
            if _mismatch is not None:
                return _mismatch
            # IQ-7 review R9 ([09]): the matter noun is an addressee too —
            # `accept the petition` typed while Portugal's letter is on top
            # and the petition waits behind it signed Portugal's treaty.
            _mismatch = matter_mismatch_refusal(world, dialogue, raw_text)
            if _mismatch is not None:
                return _mismatch
        options = dialogue.get("options", [])
        if not options and isinstance(dialogue.get("popup_payload"), dict):
            # Gate-4 1805 smoke (E-3): dialogues promoted before the offer
            # promote-time fix (e.g. a pre-fix save) carry their actions only
            # inside `popup_payload` — fall back so the offer stays
            # answerable instead of every click dying in unknown-choice.
            options = dialogue["popup_payload"].get("options") or []

        # Re-front Slice 2: structured settlement Tier-2 affordances (dials,
        # coverage edits, focus) ride on per-court rows / rail buttons and carry
        # `scope` / `nation` params, so resolve them directly against the staged
        # settlement_confirm rather than through options[]/keyword matching (the
        # `suspend_settlement_editor` precedent below uses the same direct path).
        # GT-Slice-3 (the D4-lesson HTTP-boundary fix): the wire shape is
        # `{"choice": <action>, "action_params": <payload>}` — Godot's
        # `send_dialogue_response_with_params` carries the verb in `choice`,
        # and a GT-Slice-2 suggestion's `action_params` deliberately holds
        # ONLY the fields the verb accepts (no `action` echo). Key on the
        # embedded action when present (the dial-affordance shape), falling
        # back to the `choice` verb.
        structured_action = ""
        if isinstance(action_params, dict):
            structured_action = str(action_params.get("action") or "")
            if not structured_action and isinstance(choice, str):
                structured_action = choice.strip()
        if (
            isinstance(action_params, dict)
            and structured_action in _SETTLEMENT_TIER2_ACTION_IDS
            and str(dialogue.get("type") or dialogue.get("dialogue_type") or "")
            == "settlement_confirm"
        ):
            return self._process_dialogue_choice(
                structured_action, dict(action_params), dialogue, world,
            )

        # SC-5R-2 follow-up: the settlement editor's Back Out sends a safe
        # "suspend" close that pops the staged settlement_confirm hard-stop
        # while preserving the scoped draft. It is intentionally NOT part of
        # the REVIEW options[] surface (back_out_settlement owns the discard
        # path there), so resolve it directly against the staged dialogue
        # rather than through option/keyword matching.
        if (
            isinstance(choice, str)
            and choice.strip() == "suspend_settlement_editor"
            and str(dialogue.get("type") or dialogue.get("dialogue_type") or "")
            == "settlement_confirm"
        ):
            return self._process_dialogue_choice(
                "suspend_settlement_editor",
                {"action": "suspend_settlement_editor"},
                dialogue,
                world,
            )

        def _unresolved_choice_failure(message: str) -> Dict:
            """Gate-4 G4S-1 — an unresolvable choice on a STAGED settlement-family
            dialogue must honor the CH-5 response shape (re-attached dialogue +
            rendered ``error_display``), never a bare refusal. The Godot popup
            hides itself when it sends a response; a bare refusal leaves the
            player at an invisible hard stop (the staged dialogue still blocks
            commands, but nothing is on screen). Non-settlement dialogues keep
            the legacy terminal message unchanged.
            """
            result: Dict = {"success": False, "message": message}
            from backend.game_logic.settlement_routes import (
                SETTLEMENT_FAMILY_DIALOGUE_TYPES,
            )
            dtype = str(dialogue.get("type") or dialogue.get("dialogue_type") or "")
            if dtype in SETTLEMENT_FAMILY_DIALOGUE_TYPES:
                from backend.game_logic.settlement_actions import (
                    _enforce_settlement_response_shape,
                )
                result["error"] = "settlement_choice_not_recognized"
                result["error_display"] = (
                    "That order matched nothing on the settlement table, Sire — "
                    "the table stands as it was."
                )
                result["suppress_proposal_result_popup"] = True
                return _enforce_settlement_response_shape(result, dialogue)
            # CA9-F6 backstop: EVERY hard stop must re-attach itself on an
            # unresolvable answer, not just the settlement family. The Godot
            # popup hides itself the moment it sends a response, so a bare
            # refusal on any other hard-stop type leaves the player at an
            # invisible block — which is exactly how the unwired
            # `war_purpose_selection` swallowed four turns of commands. This
            # arm costs nothing when the dialogue was rendered normally and
            # saves the next dialogue type someone forgets to wire.
            from backend.models.dialogue_manager import DialogueManager
            if dtype in DialogueManager.HARD_STOP_TYPES:
                result["diplomatic_dialogue"] = dialogue
                result["awaiting_diplomatic_response"] = True
            return result

        def _enumerated_choice_prompt() -> str:
            """W6-0 (BUG-CA-10): the typed surface has no buttons — the
            re-prompt must carry the numbered option labels, not just the
            valid range."""
            lines = "\n".join(
                f"  {i + 1}. {opt.get('label', '?')}"
                for i, opt in enumerate(options)
            )
            return (
                f"Please choose an option (1-{len(options)}), Sire.\n{lines}"
            )

        # Resolve choice to option
        selected = None
        if isinstance(choice, int):
            if choice < 1 or choice > len(options):
                return _unresolved_choice_failure(_enumerated_choice_prompt())
            selected = options[choice - 1]
        elif isinstance(choice, str):
            # Try parsing as int
            try:
                idx = int(choice)
                if 1 <= idx <= len(options):
                    selected = options[idx - 1]
            except (ValueError, TypeError):
                pass
            # Gate-4 G4F-4: exact action-id match BEFORE any fuzzy keyword
            # matching. The popup buttons carry the option's action id; the
            # fuzzy matcher cannot see underscored ids ("submit_settlement_
            # for_review" matches no label), which is how per-id carve-outs
            # like `suspend_settlement_editor` accreted. Exact equality is
            # safe — it can never misroute the way substring keywords can
            # (the May-31 Belgium bug class).
            if not selected:
                choice_id = choice.strip()
                for opt in options:
                    if str(opt.get("action") or "") == choice_id:
                        selected = opt
                        break
            # ══════════════════════════════════════════════════════════
            # FA-N5 — A MACHINE TOKEN MATCHES EXACTLY OR NOT AT ALL.
            #
            # Below this point the resolver matches human words, and its
            # first arm is bare containment in BOTH directions
            # (`label_lower in choice_lower`). An action id is not a human
            # word: `accept_vassal_rebellion` contains the label `Accept`,
            # so a button on the vassal-rebellion modal resolved onto an
            # envoy's `accept_ai_proposal` and SIGNED A TREATY. Measured on
            # the 1805 boot: `PEACE -> NON_AGGRESSION with Prussia`, from a
            # modal about Holland.
            #
            # (The row credited the underscore hole in `whole_phrase_in` —
            # real, since `_` is not `[a-z]` — but the containment arm two
            # rungs above it fires first, so gating only the keyword arm
            # would have left the defect standing.)
            #
            # Identity binding (`dialogue_id`, stamped by the producers and
            # sent by the client) is the primary fix; this is the floor
            # under it, for an older save, a client that sends no id, or the
            # next producer that forgets. A snake_case id that matches no
            # option's action is not an answer to THIS dialogue, and the
            # honest reply is the numbered re-prompt below.
            # ══════════════════════════════════════════════════════════
            if not selected and _MACHINE_ACTION_ID_RE.match(choice.strip()):
                return _unresolved_choice_failure(_enumerated_choice_prompt())
            # ══════════════════════════════════════════════════════════
            # IQ-7 review pass 2 (P2-1) — THE THIRD COPY, for a CLIENT
            # petition. `POST /respond_to_diplomatic_dialogue` accepts free
            # text, and the arms below match a label by bare containment in
            # both directions — so `grant the petition later` GRANTED here
            # exactly as it did on the typed route (1 DP, the tribute
            # forgone), and `refuse the petition later` REFUSED at the
            # -10 / -20 price. One rule, one function: the free text must
            # be an answer `match_dialogue_answer` itself would claim — a
            # question, a deferral, a condition, a negation or a line that
            # names both answers claims nothing — and the token it returns
            # is what the arms below resolve. `/command` hands this
            # function that token already, so the typed route is unchanged.
            # ══════════════════════════════════════════════════════════
            if not selected:
                from backend.commands import dialogue_routing as _routing
                if (_routing._is_client_petition_dialogue(dialogue)):
                    _token = _routing.match_dialogue_answer(
                        dialogue, choice.lower())
                    if not _token:
                        # Pass 3: ONE sentence, shared with the `/command`
                        # router seam's in-place re-prompt (R3-2).
                        return _unresolved_choice_failure(
                            _routing.petition_reprompt_message(dialogue))
                    choice = str(_token)
                    for opt in options:
                        if str(opt.get("action") or "") == choice:
                            selected = opt
                            break
                elif (not (_routing.line_asks_a_question(choice, options))):
                    # SR-2e part (ii) — CRT-5: the button road's free text is
                    # read by the same closed grammar as the typed road (a
                    # button sends an id, a digit or an exact label — all
                    # resolved above or claimed whole here; a label's head
                    # word is admitted on THIS road only, `honor` / `break`).
                    # A question keeps its own copy, just below.
                    _token = _routing.closed_answer(
                        dialogue, choice.lower(), any_head_word=True)
                    if not _token:
                        if _routing.closed_line_tried_to_answer(dialogue, choice):
                            return _unresolved_choice_failure(
                                _routing.closed_reprompt_message(dialogue))
                        from backend.commands.dialogue_routing import (
                            format_numbered_options,
                        )
                        return _unresolved_choice_failure(
                            "I don't understand that choice, Sire. Options: "
                            f"{format_numbered_options(dialogue)}")
                    choice = str(_token)
                    for opt in options:
                        if str(opt.get("action") or "") == choice:
                            selected = opt
                            break
            # ══════════════════════════════════════════════════════════
            # IQ-7 review pass 3 (R3-9) — A QUESTION IS NEVER AN ANSWER,
            # the third copy. `should i accept?` sent here as free text
            # signed the treaty exactly as it did on the typed route: the
            # arms below read `accept` out of the question. An exact option
            # id, a digit and an exact label are exempt (a label that ends
            # in `?` still resolves — and they were resolved above anyway).
            # ══════════════════════════════════════════════════════════
            if not selected:
                from backend.commands import dialogue_routing as _routing
                if (_routing.line_asks_a_question(choice, options)):
                    return _unresolved_choice_failure(
                        "A question is not an answer, Sire — nothing was "
                        "relayed. Answer with one of: "
                        f"{_routing.format_numbered_options(dialogue)}.")
            # Keyword matching
            if not selected:
                # FA-N2: the THIRD copy of this scan. `POST
                # /respond_to_diplomatic_dialogue` accepts FREE TEXT, and the
                # arms below read it the same keyword-first way
                # `match_dialogue_answer` did — so `do not accept` signed the
                # treaty here too, on an endpoint the typed-route guard never
                # touches. Same rule, same function, one place: a negated
                # clause is blanked before any arm reads it, and a token that
                # is ITSELF a negation ("never mind") survives.
                from backend.commands.dialogue_routing import (
                    text_the_player_still_means,
                )
                choice_lower = text_the_player_still_means(
                    choice.lower(), options)
                for opt in options:
                    label_lower = opt.get("label", "").lower()
                    # SR-2b (AAR-20b): whole-word containment — "russia" is
                    # inside "prussia" as letters, not as a court (measured:
                    # the typed "Russia" selected Prussia, the alphabetical
                    # first).
                    if (_phrase_within(choice_lower, label_lower)
                            or _phrase_within(label_lower, choice_lower)):
                        selected = opt
                        break
                # Try matching keyword against option terms values
                # (e.g. "artillery" matches option with terms: {"unit_type": "artillery"})
                if not selected:
                    for opt in options:
                        opt_terms = opt.get("terms", {})
                        for tv in opt_terms.values():
                            if isinstance(tv, str) and tv.lower() in choice_lower:
                                selected = opt
                                break
                        if selected:
                            break
                # Try matching action keywords
                if not selected:
                    # Map keywords to action(s). List means try in order
                    # (e.g. "accept" tries AI proposal accept first, then player proposal send).
                    # CA9: the table moved to
                    # `backend/commands/dialogue_routing.py` so main.py's
                    # "is this an answer?" gate and this resolver cannot
                    # disagree about what a word means.
                    from backend.commands.dialogue_routing import (
                        DIALOGUE_ACTION_KEYWORDS as action_map,
                    )
                    from backend.commands.dialogue_routing import (
                        whole_phrase_in,
                    )
                    for keyword, action_matches in action_map.items():
                        # CA9 review round: this was `keyword in choice_lower`
                        # — a BARE SUBSTRING test, and it is the one the
                        # hard-stop fallback feeds with the player's whole
                        # sentence. Measured over the real endpoint with a
                        # war-purpose hard stop staged: `Ney, move north`
                        # answered "Back Out" and popped the dialogue,
                        # because "no" is inside "north" and maps to
                        # `reconsider`. On a `settlement_confirm` the same
                        # input discarded a drafted treaty. 3 of 12 ordinary
                        # orders consumed the hard stop.
                        #
                        # The router commit claimed this matcher was gone.
                        # It had only been removed from main.py's gate; the
                        # resolver kept its own copy. Same word-boundary
                        # rule as `match_dialogue_answer` now, from the same
                        # module, so the two cannot drift again.
                        if whole_phrase_in(keyword, choice_lower):
                            for action_match in action_matches:
                                for opt in options:
                                    if opt.get("action") == action_match:
                                        selected = opt
                                        break
                                if selected:
                                    break
                            if selected:
                                break
        else:
            return _unresolved_choice_failure(_enumerated_choice_prompt())

        if not selected:
            # CA9-N5: the numbered list comes from the one helper every
            # blocking surface uses, read off the LIVE dialogue.
            from backend.commands.dialogue_routing import (
                format_numbered_options,
            )
            numbered = format_numbered_options(dialogue)
            return _unresolved_choice_failure(
                f"I don't understand that choice, Sire. Options: {numbered}")

        # NPC-21 (Score Finish Step 2 reserve, Oct 2 2026): an option the
        # dialogue itself marked closed (honest availability — WIN-1's
        # "Send as suggested" under a commitment block) is refused by the
        # typed route with its own reason, and the dialogue stays on the
        # desk; it is never re-served as if nothing had been said.
        # Scoped to the row's seam: the petition families process a closed
        # arm on purpose (IQ7-RV2's "a DP-short Grant STANDS", the ally
        # petition's own refusal road) and keep their own words.
        # DD-1 Slice B: an option the ONE verdict CLOSED (`treaty.
        # stamp_option`'s `closed_clause` marker — a letter's accept the
        # ratifier would refuse, an ally's grant with no table) is refused
        # here with the verdict's own words, the letter left standing; by
        # MARKER, never widened by dialogue type: the client petition's
        # DP-short Grant stands through its handler (IQ7-RV2), the marshal
        # petition's AP read is stale by design, the minister arms carry
        # their own words, a `settlement_confirm` row speaks `available`.
        # SFR-B2 / SFR-B5 close here: the refusal names the floor, is not
        # logged as our rejection and costs no cooldown.
        from backend.game_logic.treaty import CLOSED_CLAUSE_KEY
        _dtype = str(dialogue.get("type") or dialogue.get("dialogue_type") or "")
        _closed = bool(selected.get(CLOSED_CLAUSE_KEY))
        if (A_DISABLED_OPTION_REFUSES_WITH_ITS_REASON
                and (_closed or (
                    _dtype == "proposal_confirm"
                    and (selected.get("enabled") is False
                         or selected.get("available") is False)))):
            _why = str(selected.get("disabled_reason_display")
                       or selected.get("reason")
                       or selected.get("unavailable_reason")
                       or selected.get("description") or "that arm is closed").strip()
            return _unresolved_choice_failure(
                f"'{selected.get('label', '?')}' is not open, Sire — {_why}")

        # Process the selected action
        action = selected.get("action", "dismiss")
        return self._process_dialogue_choice(action, selected, dialogue, world)

    # ════════════════════════════════════════════════════════════════════════════════
    # DIALOGUE CHOICE PROCESSOR
    # ════════════════════════════════════════════════════════════════════════════════

    def _process_dialogue_choice(self, action: str, selected: Dict,
                                  dialogue: Dict, world) -> Dict:
        """Process a player's dialogue choice.

        CODE-2c (October 2026): a driver of named stages behind one
        `DialogueChoiceContext`. Each stage is a run of the old `if action == …`
        chain's arms, tried in the old order: a stage none of whose tests
        holds returns `_NEXT_STAGE`, and a matched arm's return — or its
        `None`, falling off the stage as it fell off the chain — ends the
        call. The last stage keeps the chain's own `else`. Nothing on the
        context reaches the wire.

         1. `_choice_desk_settlement_and_war` — The letter set aside or
            reconsidered; the settlement's table, offers and petitions; the
            ally's entry; a war bargain repudiated; a war objective or purpose
            chosen; a war forced or a treaty broken.
         2. `_choice_proposal` — The proposal sent as drafted, or hardened
            (`modify_harsh`).
         3. `_choice_ultimatum` — The ultimatum delivered, and its wizard:
            gold, territory, manpower, start over.
         4. `_choice_generous_and_suggestions` — The proposal softened, the
            options expanded, a suggestion taken, the terms adjusted.
         5. `_choice_terms_wizard` — The terms wizard: provinces offered or
            skipped, gold, actions; Back (`step_back`, S14E-3).
         6. `_choice_missions_and_ai_letters` — A mission started or recalled;
            an AI court's proposal or ultimatum accepted, rejected or
            countered; a letter expanded to a proposal.
         7. `_choice_counsel` — Talleyrand's counsel: elaborate, review a
            counter, accept a conflict (GAP-1); sabotage confronted (R37); the
            drafting pushback (PL-23); the pre-proposal objection overridden
            (R42).
         8. `_choice_counters_and_rebellion` — A counter-offer accepted or
            rejected (R2); a vassal's rebellion answered with gold, a garrison,
            or acceptance (R74).
         9. `_choice_alliance_paradox` — The alliance paradox: honour the
            defender or break with him (R12); an unknown action is refused.
        """
        ctx = DialogueChoiceContext(
            action=action,
            selected=selected,
            dialogue=dialogue,
            world=world,
        )
        for stage in (
                self._choice_desk_settlement_and_war,
                self._choice_proposal,
                self._choice_ultimatum,
                self._choice_generous_and_suggestions,
                self._choice_terms_wizard,
                self._choice_missions_and_ai_letters,
                self._choice_counsel,
                self._choice_counters_and_rebellion,
        ):
            result = stage(ctx)
            if result is not _NEXT_STAGE:
                # S14E-3: a wizard step this answer served leaves with its
                # way out and its way back (`_finish_wizard_step`).
                return self._finish_wizard_step(ctx, result)
        return self._choice_alliance_paradox(ctx)

    def _choice_desk_settlement_and_war(self, ctx: DialogueChoiceContext):
        """Stage 1 of `_process_dialogue_choice`: The letter set aside or
        reconsidered; the settlement's table, offers and petitions; the ally's
        entry; a war bargain repudiated; a war objective or purpose chosen; a
        war forced or a treaty broken."""
        from backend.game_logic.diplomacy import (
            get_available_war_objectives,
            get_dp_cost,
            get_transition_dp_cost,
        )
        from backend.game_logic.diplomatic_dialogue import (
            MISSION_DP_COSTS, MISSION_DESCRIPTIONS, generate_dialogue,
        )
        from backend.game_logic.diplomatic_templates import generate_suggested_terms

        ctx.target_nation = ctx.dialogue.get("target_nation", "")

        if ctx.action == "dismiss":
            ctx.world.dialogue_manager.pop()
            return {
                "success": True,
                "message": "Very well, Sire.",
                "suppress_proposal_result_popup": True,
            }

        elif ctx.action == "ask_later":
            return {
                "success": True,
                "message": "Very well, Sire. The envoy will wait in the diplomatic mailbox.",
                "awaiting_diplomatic_response": True,
            }

        elif ctx.action == "reconsider":
            # DDB-1: "Not Now" closes the proposal without raising the
            # objection bound to it (diplomacy #32: the drain raised TALLEYRAND
            # OBJECTS on the click that dropped the proposal).
            self._clear_bound_objection(ctx.world, ctx.dialogue)
            ctx.world.dialogue_manager.pop()
            return {
                "success": True,
                "message": "Of course, Sire. Take your time.",
                "suppress_proposal_result_popup": True,
            }

        elif ctx.action in (
            "confirm_settlement",
            "revise_settlement_terms",
            "back_out_settlement",
            # SC-5R-2 follow-up: the non-destructive PROPOSE Back Out — pops
            # the settlement_confirm while preserving the scoped draft.
            "suspend_settlement_editor",
            # Re-front Slice 1 PROPOSE rail: Submit for Review re-stages the
            # conversational draft as the blocking REVIEW surface.
            # (GT-Slice-4: the settlement `adjust_terms` rail verb is retired
            # with the freeform editor; the bilateral terms-guidance flow
            # still owns the `adjust_terms` action id elsewhere in this
            # dispatcher. Holdout Ease/Drop affordances ride on each
            # per-court ROW.)
            "submit_settlement_for_review",
            # Re-front UX follow-up: REVIEW -> PROPOSE recovery from a blocked
            # review (re-stages the conversational authoring surface).
            "return_to_settlement_terms",
            # Re-front Slice 2 PROPOSE Tier-2 verbs (dials, coverage edits,
            # court focus). Each rides on a per-court row or rail button (not the
            # keyword-matched options[] surface) and carries structured params
            # (`scope` / `nation`) through `selected`, threaded into
            # `handle_settlement_dialogue_action(action_params=...)`.
            "settlement_dial_harsher",
            "settlement_dial_generous",
            "settlement_cover_add",
            "settlement_cover_drop",
            "settlement_focus_court",
            # GT-Slice-1 guided demand-mutation verbs (Guided Terms §7
            # wiring point 2) — same structured-params transport as the
            # dials; the options[]-matched fallback keeps fixture-staged
            # and save-loaded dialogues dispatchable.
            "settlement_demand_add",
            "settlement_demand_remove",
            # DDB-28: an ally's petition answered on the review's own line.
            "settlement_answer_petition",
            "settlement_demand_set_magnitude",
            "open_war_detail",
            # G2-Slice-W1 re-author with concessions handler.
            "re_author_with_concessions",
            "apply_concession_baseline_replacement",
            "keep_current_settlement_draft",
            # SC-29 / G2-Slice-7 pair-scoped peace substitute CTAs. These
            # arrive through `respond_to_diplomatic_dialogue` after the
            # player clicks the rejected-popup substitute action; the
            # dialogue-family handler re-runs the eligibility helper and
            # stages a `proposal_confirm` for propose_peace / propose_armistice
            # on success. Missing this dispatch arm makes the action fall
            # through to "Unknown dialogue action: ...".
            "seek_bilateral_peace",
            "seek_armistice_instead",
            # SC-31 / G2-Slice-8 surrender-preset action. Same dispatch
            # gap class as SC-29: the action ships in the popup options
            # and Godot whitelist, but without this arm the dialogue
            # endpoint reports "Unknown dialogue action: author_surrender_terms".
            "author_surrender_terms",
            "apply_surrender_preset_replacement",
            # SC-33 / G2-Slice-9 recurring-gold popup authoring. The
            # backend already validates / mutates `gold_per_turn`; this
            # arm keeps the player-facing settlement button from falling
            # through to the legacy "Unknown dialogue action" path.
            "author_recurring_gold_terms",
            "apply_recurring_gold_preset_replacement",
            # Empty first-open authoring controls for winning-side
            # settlement demands.
            "author_gold_indemnity_terms",
            "author_gold_per_turn_terms",
            # G2-Slice-G2e same-war different-scope settlement chooser.
            "replace_current_scope_draft",
            "keep_current_scope_draft",
            # G4F-8 pair-substitute confirm chooser (leave the joint
            # settlement?) — Proceed runs the handoff with terms carry-over;
            # Cancel restores the prior REVIEW exactly.
            "confirm_pair_substitute",
            "keep_joint_settlement",
        ):
            from backend.game_logic.settlement_actions import (
                handle_settlement_dialogue_action,
            )
            return handle_settlement_dialogue_action(
                ctx.world, action=ctx.action, dialogue=ctx.dialogue, action_params=ctx.selected,
            )

        elif ctx.action in (
            "accept_settlement_offer",
            "reject_settlement_offer",
            "request_settlement_revision",
        ):
            from backend.game_logic.settlement_offers import (
                handle_incoming_settlement_offer_action,
            )
            return handle_incoming_settlement_offer_action(
                ctx.world, action=ctx.action, dialogue=ctx.dialogue,
            )

        elif ctx.action in (
            "acknowledge_ally_settlement_petition",
            # Slice H (approved July 3, 2026) full-agency petition verbs:
            # Grant injects the carried clause through the demand-add /
            # restage seam; Decline records the light D-H2 memory; Honor
            # auto-adjusts the draft so a pledged war-bargain claim
            # survives ratification (D-H5).
            "grant_ally_petition_clause",
            "decline_ally_petition",
            "honor_bargain_in_settlement",
        ):
            from backend.game_logic.settlement_offers import (
                handle_ally_settlement_petition_action,
            )
            return handle_ally_settlement_petition_action(
                ctx.world, action=ctx.action, dialogue=ctx.dialogue,
            )

        elif ctx.action in ("ally_entry_accept_all", "ally_entry_proceed_without", "ally_entry_back_out"):
            return self._resolve_ally_entry_review_choice(ctx.action, ctx.dialogue, ctx.world)

        elif ctx.action == "confirm_repudiate_bargain":
            return self._confirm_repudiate_bargain_from_dialogue(ctx.selected, ctx.dialogue, ctx.world)

        elif ctx.action in ("select_war_objective", "confirm_set_war_purpose",
                            "declare_war_article", "declare_war_articles_done"):
            # WPS-A: the objective chosen — then PC-R7 (ii) part 2's second
            # step, the war's ARTICLES (`_war_articles_choice`).
            return self._war_articles_choice(ctx)

        elif ctx.action == "force_declare_war":
            # Player confirmed war declaration despite existing treaty
            ctx.world.dialogue_manager.pop()
            fw_target = ctx.selected.get("target_nation") or ctx.target_nation
            if not fw_target:
                return {"success": False, "message": "No target nation specified."}
            fw_objective = ctx.selected.get("war_objective") or ctx.dialogue.get("war_objective")
            if not fw_objective:
                available_objectives = [
                    obj for obj in get_available_war_objectives(ctx.world, ctx.world.player_nation, fw_target)
                    if obj.get("available")
                ]
                preferred = next(
                    (obj for obj in available_objectives if obj.get("type") == "conquest"),
                    available_objectives[0] if available_objectives else {},
                )
                fw_objective = preferred.get("type")
            return self._execute_diplomatic_declare_war(
                {
                    "target_nation": fw_target,
                    "war_objective": fw_objective,
                    "declared_terms": list(ctx.dialogue.get("declared_terms") or []),
                    "origin_episode_id": (
                        ctx.dialogue.get("origin_episode_id")
                        or (ctx.dialogue.get("breach_preview") or {}).get("episode_id")
                    ),
                    "_treaty_warning_resolved": True,
                    # Mirror of the popup fix: if Talleyrand's objection was
                    # already answered before the treaty warning appeared,
                    # do not raise it a second time.
                    "confirmed_objection": bool(
                        ctx.selected.get("confirmed_objection")
                        or ctx.dialogue.get("confirmed_objection")
                    ),
                },
                ctx.world,
            )

        elif ctx.action == "force_break_treaty":
            # Player confirmed manual treaty break after the reliability preview.
            ctx.world.dialogue_manager.pop()
            fb_target = ctx.selected.get("target_nation") or ctx.target_nation
            if not fb_target:
                return {"success": False, "message": "No target nation specified."}
            return self._execute_diplomatic_break(
                {
                    "target_nation": fb_target,
                    "confirmed_break": True,
                    "origin_episode_id": (
                        ctx.dialogue.get("origin_episode_id")
                        or (ctx.dialogue.get("breach_preview") or {}).get("episode_id")
                    ),
                },
                ctx.world,
            )
        else:
            return _NEXT_STAGE

    def _choice_proposal(self, ctx: DialogueChoiceContext):
        """Stage 2 of `_process_dialogue_choice`: The proposal sent as drafted,
        or hardened (`modify_harsh`)."""
        from backend.game_logic.diplomacy import (
            get_dp_cost,
            get_transition_dp_cost,
        )
        from backend.game_logic.diplomatic_templates import generate_suggested_terms
        if ctx.action in ("execute_proposal", "send"):
            # S14G-8 (Pre-Deploy S14h part 1, October 26, 2026): a generic
            # menu's option OPENS the confirm (terms, the court's reading, the
            # DP price) — it no longer departs from a card whose body said
            # nothing. `proposal_options` is the menu's own dialogue type;
            # every confirm, the objection's rebuilds and the pushback carry
            # their own types and send as before.
            if ctx.dialogue.get("type") == "proposal_options":
                return self._open_confirm_for_menu_option(ctx)
            terms = ctx.selected.get("terms", {})
            proposal_type = (terms.get("proposal_type") or terms.get("type")
                             or ctx.dialogue.get("context", {}).get("proposal_type")
                             or "peace")  # PL-13-B

            # S14G-X35 (Pre-Deploy S14h part 1, October 26, 2026): the court
            # that refused us lately does not hear this one - the typed entry's
            # own predicate and words (`proposal_cooldown_refusal`), read here
            # because a counsel or a menu road reaches the confirm without ever
            # passing the typed entry. Refused free: no DP, nothing in transit,
            # the confirm stays up (the verdict refusals below do the same).
            _cooldown_refusal = proposal_cooldown_refusal(
                ctx.world, ctx.target_nation, proposal_type)
            if _cooldown_refusal:
                return {
                    "success": False,
                    "message": _cooldown_refusal,
                    "diplomatic_dialogue": ctx.dialogue,
                }

            # Build proposal for acceptance formula
            proposal = {
                "type": proposal_type,
                "proposer_nation": get_player_nation(ctx.world),
                "target_nation": ctx.target_nation,
                "sweeteners": terms.get("sweeteners", []),
                "demands": terms.get("demands", []),
                "clauses": terms.get("clauses", []),
            }

            if proposal_type == "vassalage":
                from backend.game_logic.diplomacy import check_vassalage_power_cap
                cap = check_vassalage_power_cap(
                    ctx.world, get_player_nation(ctx.world), ctx.target_nation, terms=proposal
                )
                if not cap["allowed"]:
                    return {
                        "success": False,
                        "message": f"Cannot vassalize {_court_named(ctx.world, ctx.target_nation)}: {cap['reason']}.",
                        "diplomatic_dialogue": ctx.dialogue,
                    }

            # Slice G1 / D-G1-1 (user-approved July 2, 2026): the BPH-C
            # §10.1 alliance-paradox HARD_STOP applies to bilateral PEACE
            # only. An ARMISTICE is a truce, not a separate peace — on the
            # 1805 shared coalition war the paradox fired on the very
            # armistice ladder the game's own counsel recommends, leaving
            # ally-entangled courts bilaterally unreachable. The armistice's
            # auto-peace expiry still meets the peace gates naturally; the
            # reliability substrate prices the act rather than forbidding it.
            # DD-1 Slice B: the send road reads the ONE verdict at send —
            # the ratifier's whole guard sequence (the ladder, the floors,
            # the state machine, the bargains, the vassal gates) plus the
            # road's own paradox HARD_STOP on an outgoing PEACE (SFR-D34:
            # the counsel's "propose peace" was executed and then refused
            # for a paradox it never named — the clause now speaks the
            # same words on the chip, the counsel and here). A proposal the
            # table would refuse never departs; nothing goes stale in
            # transit for a reason known today (SFR-B5).
            from backend.game_logic.treaty import can_sign
            _verdict = can_sign(ctx.world, proposal, at_send=True)
            if not _verdict.ok:
                return {
                    "success": False,
                    "message": _verdict.message or "This proposal cannot be sent as it stands.",
                    "clause": _verdict.clause,
                    "diplomatic_dialogue": ctx.dialogue,
                }

            # Deduct DP (with jump cost for multi-step transitions)
            talleyrand = get_player_diplomat(ctx.world)
            skill = talleyrand.skill if talleyrand else 5
            dp_action = f"propose_{proposal_type}"
            # R98: Compute cumulative DP for jump transitions
            _state_map = {"peace": "PEACE", "alliance": "ALLIANCE", "defensive_alliance": "DEFENSIVE_ALLIANCE",
                          "non_aggression": "NON_AGGRESSION", "open_borders": "OPEN_BORDERS",
                          "armistice": "ARMISTICE", "vassalage": "VASSAL"}
            current_diplo = ctx.world.get_diplomatic_state(ctx.world.player_nation, ctx.target_nation) if ctx.target_nation else "PEACE"
            target_diplo = _state_map.get(proposal_type, "PEACE")
            jump_cost = get_transition_dp_cost(current_diplo, target_diplo)
            cost = get_dp_cost(dp_action, skill, transition_base=jump_cost)
            if ctx.world.diplomatic_points < cost:
                ctx.world.dialogue_manager.pop()
                return {
                    "success": False,
                    "message": f"Insufficient Diplomatic Points. Need {int(cost)}, have {int(ctx.world.diplomatic_points)}.",
                    "diplomatic_dialogue": None,
                    "awaiting_diplomatic_response": False,
                }
            ctx.world.diplomatic_points -= cost

            # Fix 6: Diplomatic defiance check — Talleyrand may sabotage delivery
            # PL-23: Skip defiance if pushback already fired during drafting (mutual exclusion)
            _pushback_fired = ctx.dialogue.get("context", {}).get("objection_resolved", False)
            talleyrand = ctx.world.diplomats.get(ctx.world.player_nation)
            if talleyrand and getattr(ctx.world, 'talleyrand_defiance_cooldown', 0) <= 0 and not _pushback_fired:
                from backend.commands.diplomatic_defiance import (
                    calculate_diplomatic_defiance_chance, apply_diplomatic_sabotage,
                )
                import random
                # WS-16: the chance's variance and the roll are the campaign's
                # where one is played — the same proposal sent from the same
                # save is carried faithfully, or is not, every time.
                from backend.game_logic import campaign_variance as _cv
                _t_rng = _cv.temper_rng(ctx.world, "talleyrand_defiance",
                                        proposal.get("type") or proposal_type, ctx.target_nation)
                defiance_chance = calculate_diplomatic_defiance_chance(
                    talleyrand, ctx.world, **({"rng": _t_rng} if _t_rng is not None else {}))
                if (_t_rng if _t_rng is not None else random).random() < defiance_chance:
                    sabotage_result = apply_diplomatic_sabotage(proposal, talleyrand, ctx.world)
                    ctx.world.pending_talleyrand_sabotage = sabotage_result
                    proposal = sabotage_result.get("modified_proposal", proposal)
                    ctx.world.talleyrand_defiance_cooldown = 3

            # Set Talleyrand in transit
            # Pause mission if active
            mission = getattr(ctx.world, 'active_diplomatic_mission', None)
            _mission_paused_now = False
            if mission and not mission.get("paused"):
                mission["paused"] = True
                _mission_paused_now = True

            ctx.world.talleyrand_state = "IN_TRANSIT"
            if _mission_paused_now:
                # IQ-4: the rail's `paused_transit` beat (after the state is
                # IN_TRANSIT — the status reads it to name the pause).
                from backend.game_logic.diplomatic_dialogue import (
                    mission_is_live as _live, restate_mission_notice as _restate,
                )
                if _live(ctx.world):
                    _restate(ctx.world, beat="paused_transit")
            turn_sent = int(ctx.world.current_turn)
            # Fix 13: "stalled" sabotage adds delivery delay
            sabotage = getattr(ctx.world, 'pending_talleyrand_sabotage', None)
            if sabotage and sabotage.get("defiance_type") == "stalled":
                turn_sent += 1

            # PL-9 Part B: Snapshot acceptance score at send time for tolerance band
            from backend.game_logic.diplomacy import calculate_acceptance as _calc_acceptance
            _snapshot_result = _calc_acceptance(proposal, ctx.world)
            _acceptance_snapshot = int(_snapshot_result.get("score", 0))

            ctx.world.proposal_in_transit = {
                "target": ctx.target_nation,
                "proposal": proposal,
                "turn_sent": turn_sent,
                "dp_cost": cost,  # FINAL-1: Store dp_cost for coalition refund
                "acceptance_snapshot": _acceptance_snapshot,  # PL-9: tolerance band
                # S14G-X172 (the re-play's find NF-1, Pre-Deploy S14h part 2,
                # October 26, 2026): the card's verdict and its terms, so the
                # reply can name what MOVED when the court's answer is not it.
                "outcome_at_send": str(_snapshot_result.get("outcome") or ""),
                "components_at_send": {
                    k: v for k, v in (_snapshot_result.get("components") or {}).items()
                    if isinstance(v, (int, float)) and not isinstance(v, bool)},
                "diplomatic_state_at_send": ctx.world.get_diplomatic_state(get_player_nation(ctx.world), ctx.target_nation),  # PL-13-A
                # S14D-X39: the purse the preview's dry run read — the envoy's
                # gold bridge walks this, not the purse after the turn's bills.
                "payer_gold_at_send": int((getattr(ctx.world, "nation_gold", {}) or {}).get(get_player_nation(ctx.world), 0) or 0),
            }

            # Log event
            ctx.world.log_event({
                "type": "diplomatic_proposal_sent",
                "target": ctx.target_nation,
                "proposal_type": proposal_type,
            })

            # R29: Log to diplomatic history
            diplomatic_history = getattr(ctx.world, 'diplomatic_history', [])
            diplomatic_history.append({
                "turn": int(ctx.world.current_turn),
                "type": "proposal_sent",
                "target": ctx.target_nation,
                "proposal_type": proposal_type,
            })
            if len(diplomatic_history) > 20:
                diplomatic_history[:] = diplomatic_history[-20:]
            ctx.world.diplomatic_history = diplomatic_history

            # Dispatch event (Session 8D)
            from backend.game_logic.dispatch import queue_dispatch_event
            queue_dispatch_event(ctx.world, "diplomatic_proposal_sent",
                                {"nation": ctx.target_nation}, "always")

            ctx.world.dialogue_manager.pop()
            return {
                "success": True,
                "message": (
                    f"Talleyrand departs for {_nation_office(ctx.target_nation, 'court')} with your {_proposal_display_name(proposal_type)} proposal. "
                    f"Expect a response by next turn. ({int(cost)} DP spent)"
                    # S14G-25: the send's consequence for the running mission, said at the send
                    f"{_letter_pause_sentence(ctx.world, mission, _mission_paused_now)}"
                ),
            }

        elif ctx.action == "modify_harsh":
            # Build on PREVIOUS terms (not fresh) so each iteration escalates.
            terms = ctx.selected.get("terms", {})
            proposal_type = (terms.get("proposal_type")
                             or ctx.dialogue.get("context", {}).get("proposal_type")
                             or ctx.dialogue.get("_proposal_type")
                             or "peace")

            import copy
            suggested = copy.deepcopy(terms) if terms.get("sweeteners") is not None or terms.get("demands") is not None else generate_suggested_terms(ctx.target_nation, proposal_type, ctx.world)
            # Ensure proposal metadata
            suggested["proposer_nation"] = suggested.get("proposer_nation", get_player_nation(ctx.world))
            suggested["target_nation"] = suggested.get("target_nation", ctx.target_nation)
            # Preserve war-score variant type (e.g. armistice_winning/armistice_losing)
            # from terms if available — overwriting with generic proposal_type
            # changes BASE_DISPOSITION and can invert acceptance odds.
            if not suggested.get("type"):
                suggested["type"] = proposal_type

            # SR-2a (AAR-7): ONE harsh transform — `harden_proposal_terms`
            # is the PL-6 escalation this block used to hold (×1.5 demands,
            # the gold demand, the friendship strip / round-2 cession, no
            # sweeteners, the "modified_harsh" commentary), moved to the
            # templates module so the "Harsh demands" MENU option applies
            # the same arithmetic instead of sending the generous package.
            from backend.game_logic.diplomatic_templates import (
                HARSH_FRIENDSHIP_TYPES, harden_proposal_terms,
            )
            suggested = harden_proposal_terms(
                suggested,
                proposal_type=proposal_type,
                round_num=int(dict(ctx.dialogue.get("context", {})).get("modify_count", 0) or 0) + 1,
                target_nation=ctx.target_nation,
            )
            # The cap arms below (friendship 1 / war 2 modifications) read
            # the same classification the transform used.
            _is_friendship = proposal_type in HARSH_FRIENDSHIP_TYPES

            # ── PL-23: Drafting pushback — roll BEFORE incrementing modify_count (AM-23.2) ──
            context = dict(ctx.dialogue.get("context", {}))
            from backend.commands.diplomatic_defiance import roll_drafting_pushback, apply_pen_nudge_personality
            if roll_drafting_pushback(suggested, context, ctx.world):
                nudged = apply_pen_nudge_personality(suggested, ctx.world)
                pushback_dialogue = {
                    "type": "pushback_confirm",
                    "target_nation": ctx.target_nation,
                    "talleyrand_text": (
                        "I have drafted the terms, Sire — though I took the liberty of "
                        "adjusting certain impractical demands. The essence of your "
                        "position is preserved."
                    ),
                    "options": [
                        {
                            "label": "Accept his version",
                            "description": "Send Talleyrand's softened terms.",
                            "action": "accept_nudge",
                            "terms": {**nudged, "proposal_type": proposal_type},
                        },
                        {
                            "label": "Insist on original",
                            "description": "Send your exact terms. Authority -3.",
                            "action": "insist_original",
                            "terms": {**suggested, "proposal_type": proposal_type},
                        },
                        {
                            "label": "Cancel",
                            "description": "Return to term modification.",
                            "action": "cancel_pushback",
                            "terms": terms,  # Preserve pre-escalation terms
                        },
                    ],
                    "context": {**context, "original_terms": suggested, "nudged_terms": nudged},
                    "turn_created": int(ctx.world.current_turn),
                    "blocking": False,
                }
                from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
                pushback_dialogue = _enrich_proposal_summary(pushback_dialogue, ctx.target_nation, proposal_type, ctx.world)
                ctx.world.dialogue_manager.replace(pushback_dialogue)
                return {
                    "success": True,
                    "message": pushback_dialogue["talleyrand_text"],
                    "diplomatic_dialogue": pushback_dialogue,
                }

            # BUGFIX (Bug 4C): §9b iteration cap — max 2 modifications.
            modify_count = context.get("modify_count", 0) + 1
            context["modify_count"] = modify_count

            options = [
                {
                    "label": "Send these terms",
                    "description": "Dispatch with these demands.",
                    "action": "execute_proposal",
                    "terms": {**suggested, "proposal_type": proposal_type},
                },
            ]
            # PL-6: Friendship types cap at 1 modification, war/coercive at 2
            harsh_cap = 1 if _is_friendship else 2
            if modify_count < harsh_cap:
                options.append({
                    "label": "Even harsher",
                    "description": "Push harder.",
                    "action": "modify_harsh",
                    "terms": {**suggested, "proposal_type": proposal_type},
                })
            # DDB-X13 (found by DDB-30, Pre-Deploy S13b part 2): a harsher
            # round steps back too — "Less harsh" restores exactly the
            # previous round (the shared `less_generous` restore). Its label
            # carries no "harsh": a typed "harsh" keeps meaning "harsher".
            import copy as _copy
            options.append({
                "label": "Milder terms",
                "description": "Step back to the previous terms.",
                "action": "less_generous",
            })
            context["previous_round"] = _copy.deepcopy(dict(ctx.dialogue))
            options.append({"label": "Reconsider", "description": "Let me think.", "action": "reconsider"})

            cap_msg = ""
            if modify_count >= harsh_cap:
                if _is_friendship:
                    cap_msg = f" A {proposal_type.replace('_', ' ')} cannot bear heavier demands, Sire."
                else:
                    cap_msg = " These are the harshest terms possible."

            new_dialogue = {
                "type": "proposal_confirm",
                "target_nation": ctx.target_nation,
                "talleyrand_text": (
                    f"As you wish, Sire. I have drafted harsher terms for {_court_named(ctx.world, ctx.target_nation)}.{cap_msg}"
                ),
                "options": options,
                "context": context,
                "turn_created": int(ctx.world.current_turn),
                "blocking": False,
            }
            from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
            new_dialogue = _enrich_proposal_summary(new_dialogue, ctx.target_nation, proposal_type, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue["talleyrand_text"],
                "diplomatic_dialogue": new_dialogue,
            }
        else:
            return _NEXT_STAGE

    def _open_confirm_for_menu_option(self, ctx: DialogueChoiceContext):
        """S14G-8 (Pre-Deploy S14h part 1, October 26, 2026): the generic
        menu's `execute_proposal` option, taken. It opens the `proposal_confirm`
        on the package the menu drafted for that option — terms, the court's
        acceptance band and the DP price shown — and spends nothing; the send
        is the confirm's own `execute_proposal` (`_choice_proposal`), with its
        refusal verdict and DP deduction. Player-only: no AI road reads the
        menu (Golden Rule 5 — the AI's proposals are built and sent by
        `ai_diplomacy`, never through a dialogue)."""
        from backend.game_logic.diplomatic_dialogue import menu_option_confirm_dialogue
        new_dialogue = menu_option_confirm_dialogue(ctx.world, ctx.dialogue, ctx.selected)
        ctx.world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue.get("talleyrand_text", ""),
            "diplomatic_dialogue": new_dialogue,
        }

    def _choice_ultimatum(self, ctx: DialogueChoiceContext):
        """Stage 3 of `_process_dialogue_choice`: The ultimatum delivered, and
        its wizard: gold, territory, manpower, start over."""
        if ctx.action == "execute_ultimatum":
            # PL-14 §6a: Deliver ultimatum — immediate resolution
            from backend.game_logic.diplomacy import calculate_acceptance
            from backend.game_logic.coalition import add_threat

            terms = ctx.selected.get("terms", ctx.dialogue.get("terms", {}))
            demands = terms.get("demands", [])

            # DP check (deducted now, at delivery time)
            dp_cost = 2
            if ctx.world.diplomatic_points < dp_cost:
                ctx.world.dialogue_manager.pop()
                return {
                    "success": False,
                    "message": f"Insufficient Diplomatic Points. Need {dp_cost}, have {int(ctx.world.diplomatic_points)}.",
                }
            ctx.world.diplomatic_points -= dp_cost

            import math
            from backend.game_logic.diplomacy import analyze_territory_demands, DEMAND_VALUES as _DV

            player = ctx.world.player_nation
            diplo_key = ctx.world._make_diplo_key(player, ctx.target_nation)

            # ── PL-19 §A: Compute dynamic relation penalty ──
            t_analysis = analyze_territory_demands(demands, ctx.target_nation, ctx.world)

            # Territory penalty: flat -5 × income_weight per region, capital ×2
            # (distinct from PL-20's escalating acceptance cost)
            territory_demand_penalty = 0.0
            for r in t_analysis["demanded_regions"]:
                weight = t_analysis["region_income_weights"].get(r, 1.0)
                region_cost = -5 * weight
                if r in t_analysis["capital_regions"]:
                    region_cost *= 2
                territory_demand_penalty += region_cost

            # PL-20 §C: Amplify territory penalty based on elimination risk
            if t_analysis["is_annex"]:
                territory_demand_penalty *= 2.5
            elif t_analysis["is_rump"]:
                territory_demand_penalty *= 2.0
            elif t_analysis["demanded_count"] >= 4:
                territory_demand_penalty *= 1.5
            elif t_analysis["demanded_count"] >= 2:
                territory_demand_penalty *= 1.2

            # Other demand penalties (gold, manpower, AP)
            other_demand_penalty = 0.0
            for d in demands:
                dtype = d.get("type", "")
                if dtype in ("territory_cede", "territory"):
                    continue
                dvalue = d.get("value", 0)
                rate = _DV.get(dtype, 0)
                if isinstance(rate, (int, float)) and abs(rate) < 1:
                    other_demand_penalty += (dvalue * rate) if dvalue is not None else 0
                else:
                    other_demand_penalty += rate * dvalue if dvalue is not None else rate

            demand_penalty = territory_demand_penalty + other_demand_penalty
            total_penalty = max(-60, math.floor(-10 + demand_penalty))
            # Ensure minimum -10 (base penalty for any ultimatum)
            total_penalty = min(total_penalty, -10)

            # AM-19.4: Calculate acceptance BEFORE applying relation penalty
            proposal = {
                "type": "ultimatum_demand",
                "proposer_nation": player,
                "target_nation": ctx.target_nation,
                "sweeteners": [],
                "demands": demands,
                "clauses": [],
            }
            try:
                acceptance_result = calculate_acceptance(proposal, ctx.world)
                score = int(acceptance_result.get("score", 0))
            except Exception as exc:
                report(exc, "diplomatic_executor.DiplomaticExecutor._process_dialogue_choice: calculate_acceptance")
                score = 20
            # AI-2c (§3.4): the statecraft coercion answer — Austria
            # HARDENS under an ultimatum, Prussia FOLDS then resents,
            # Russia escalates on honour, and Britain answers with the
            # subsidy wall DERIVED from hostile-army-on-home-soil (never
            # hard-coded — pin 10). Neutral courts read +0 byte-identically.
            from backend.game_logic.statecraft import (
                coercion_acceptance_delta,
            )
            score += coercion_acceptance_delta(ctx.world, ctx.target_nation)
            accepted = score >= 50

            # §3a: Dynamic relation penalty to target (PL-19)
            # S14E-X37: the three relation writes of an ultimatum (the penalty,
            # the bystanders' splash, the rejection) keep the live mission's
            # books when they move its pair — the writes themselves unchanged.
            from backend.game_logic.diplomatic_dialogue import modify_relation_booked as _booked
            _booked(ctx.world, player, ctx.target_nation, int(total_penalty),
                    "ultimatum", player, ctx.target_nation)

            # §3b: Splash damage to bystanders (PL-19 §C: severity multiplier)
            _SPLASH_TIERS = {
                "ALLIANCE": 15,
                "DEFENSIVE_ALLIANCE": 12,
                "NON_AGGRESSION": 8,
                "OPEN_BORDERS": 5,
            }
            splash_multiplier = max(1.0, min(2.5, abs(total_penalty) / 10))
            splash_applied = []
            for nation in ctx.world.get_active_nations():
                if nation == player or nation == ctx.target_nation:
                    continue
                nation_state_with_target = ctx.world.get_diplomatic_state(nation, ctx.target_nation)
                base_splash = _SPLASH_TIERS.get(nation_state_with_target, 0)
                if base_splash > 0:
                    scaled_splash = int(math.floor(-base_splash * splash_multiplier))
                    _booked(ctx.world, player, nation, scaled_splash,
                            "ultimatum", player, ctx.target_nation)
                    splash_applied.append((nation, scaled_splash))

            # §3c: Dynamic threat on delivery (PL-19 §E)
            delivery_threat = max(10, min(30, 15 + abs(int(demand_penalty)) // 3))
            add_threat(ctx.world, delivery_threat, "ultimatum_issued")

            # PL-20 §D: Territory threat amplifier
            if t_analysis["is_annex"]:
                add_threat(ctx.world, 25, "ultimatum_annex_attempt")
            elif t_analysis["is_rump"]:
                add_threat(ctx.world, 18, "ultimatum_rump_state")
            elif t_analysis["demanded_count"] >= 4:
                add_threat(ctx.world, 12, "ultimatum_major_territorial")
            elif t_analysis["demanded_count"] >= 2:
                add_threat(ctx.world, 5, "ultimatum_significant_territorial")

            if accepted:
                # §6: Apply demands, NO state change
                transfer_desc = self._apply_ultimatum_demands(demands, ctx.target_nation, ctx.world)
                add_threat(ctx.world, 5, "ultimatum_accepted")
                ctx.world.ultimatum_global_cooldown = 5
                desc_text = "; ".join(transfer_desc) if transfer_desc else "compliance"
                outcome_msg = (f"{_court_named(ctx.world, ctx.target_nation, start=True)} has bowed to our ultimatum! "
                               f"Concessions: {desc_text}. (+{delivery_threat + 5} threat)")
            else:
                # PL-19 §B: Rejection penalty scales with demand severity
                rejection_penalty = max(-15, min(-5, math.floor(-5 + demand_penalty * 0.3)))
                _booked(ctx.world, player, ctx.target_nation, int(rejection_penalty),
                        "ultimatum_rejection", player, ctx.target_nation)
                ctx.world.casus_belli[diplo_key] = True
                ctx.world.ultimatum_global_cooldown = 5
                outcome_msg = (f"{_court_named(ctx.world, ctx.target_nation, start=True)} has rejected our ultimatum! "
                               f"We now have casus belli — war declaration penalties will be halved. (+{delivery_threat} threat)")

            # Pop dialogue
            ctx.world.dialogue_manager.pop()

            # R23: Marshal trust reactions
            self._apply_diplomatic_trust_reactions(ctx.world, "ultimatum_issued", ctx.target_nation)

            # Log diplomatic history
            diplomatic_history = getattr(ctx.world, 'diplomatic_history', [])
            diplomatic_history.append({
                "turn": int(ctx.world.current_turn),
                "type": "ultimatum_issued",
                "target": ctx.target_nation,
                "accepted": accepted,
                "demands": len(demands),
            })
            if len(diplomatic_history) > 20:
                diplomatic_history[:] = diplomatic_history[-20:]
            ctx.world.diplomatic_history = diplomatic_history

            # Log campaign event
            event_type = "ultimatum_accepted" if accepted else "ultimatum_rejected"
            ctx.world.log_event({
                "type": event_type,
                "target": ctx.target_nation,
                "accepted": accepted,
            })

            # PL-14: Set proposal_result_popup so outcome shows as Godot popup,
            # not terminal text. Same pattern as proposal acceptance/rejection.
            ctx.world.proposal_result_popup = {
                "target_nation": ctx.target_nation,
                "proposal_type": "Ultimatum",
                "outcome": "ACCEPT" if accepted else "REJECT",
                "message": outcome_msg,
                "feedback": "",
            }

            return {
                "success": True,
                "message": outcome_msg,
                "accepted": accepted,
                "dp_cost": dp_cost,
            }

        elif ctx.action == "ultimatum_customize":
            # PL-15: Enter demand wizard — gold → territory → manpower → confirm
            return self._enter_ultimatum_wizard(ctx.dialogue, ctx.world)

        elif ctx.action == "ultimatum_demand_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            gold = int(context.get("gold_amount", 50))
            gold_mode = context.get("gold_mode", "per_turn")
            dtype = "gold_per_turn" if gold_mode == "per_turn" else "gold_lump"
            context["approved_demands"].append({"type": dtype, "value": int(gold)})
            return self._build_ultimatum_territory_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_more_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            gold_mode = context.get("gold_mode", "per_turn")
            cap = 300 if gold_mode == "per_turn" else 500
            context["gold_amount"] = min(cap, int(context.get("gold_amount", 50) * 1.5))
            return self._build_ultimatum_gold_step(context, ctx.world, ctx.dialogue, rebuild=True)

        elif ctx.action == "ultimatum_less_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            context["gold_amount"] = max(25, int(context.get("gold_amount", 50) * 0.7))
            return self._build_ultimatum_gold_step(context, ctx.world, ctx.dialogue, rebuild=True)

        elif ctx.action == "ultimatum_skip_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_territory_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_territory_yes":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_region_pick(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_skip_territory":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_manpower_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_demand_region":
            context = self._copy_guidance_context(ctx.dialogue)
            ranked = context.get("ranked_candidates", [])
            idx = context.get("candidate_index", 0)
            if idx < len(ranked):
                region_name = ranked[idx][0]
                context["approved_demands"].append(
                    {"type": "territory_cede", "value": 1, "regions": [region_name]})
                context["territory_demanded"] = context.get("territory_demanded", 0) + 1
                context["candidate_index"] = idx + 1
            max_t = context.get("max_territory", 1)
            if context.get("territory_demanded", 0) >= max_t or context.get("candidate_index", 0) >= len(ranked):
                return self._build_ultimatum_manpower_step(context, ctx.world, ctx.dialogue)
            return self._build_ultimatum_region_pick(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_skip_region":
            context = self._copy_guidance_context(ctx.dialogue)
            context["candidate_index"] = context.get("candidate_index", 0) + 1
            ranked = context.get("ranked_candidates", [])
            if context["candidate_index"] >= len(ranked):
                return self._build_ultimatum_manpower_step(context, ctx.world, ctx.dialogue)
            return self._build_ultimatum_region_pick(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_enough_territory":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_manpower_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_pick_manpower_type":
            context = self._copy_guidance_context(ctx.dialogue)
            unit_type = (ctx.selected.get("terms") or {}).get("unit_type", "infantry")
            context["current_manpower_type"] = unit_type
            return self._build_ultimatum_manpower_amount_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_demand_manpower":
            context = self._copy_guidance_context(ctx.dialogue)
            unit_type = context.get("current_manpower_type", "infantry")
            amount = int(context.get("manpower_amount", 500))
            context["approved_demands"].append(
                {"type": f"manpower_{unit_type}", "value": int(amount)})
            context.setdefault("demanded_manpower_types", []).append(unit_type)
            # Check if more types available
            return self._build_ultimatum_manpower_another(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_more_manpower":
            context = self._copy_guidance_context(ctx.dialogue)
            unit_type = context.get("current_manpower_type", "infantry")
            target_pool = ctx.world.manpower_pools.get(ctx.target_nation, {}).get(unit_type, 0)
            cap = min(5000, target_pool)
            context["manpower_amount"] = min(cap, int(context.get("manpower_amount", 500) * 1.5))
            return self._build_ultimatum_manpower_amount_step(context, ctx.world, ctx.dialogue, rebuild=True)

        elif ctx.action == "ultimatum_less_manpower":
            context = self._copy_guidance_context(ctx.dialogue)
            context["manpower_amount"] = max(300, int(context.get("manpower_amount", 500) * 0.7))
            return self._build_ultimatum_manpower_amount_step(context, ctx.world, ctx.dialogue, rebuild=True)

        elif ctx.action == "ultimatum_skip_manpower":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_confirm_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_another_type":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_manpower_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_done_manpower":
            context = self._copy_guidance_context(ctx.dialogue)
            return self._build_ultimatum_confirm_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "ultimatum_start_over":
            return self._enter_ultimatum_wizard(ctx.dialogue, ctx.world)
        else:
            return _NEXT_STAGE

    def _choice_generous_and_suggestions(self, ctx: DialogueChoiceContext):
        """Stage 4 of `_process_dialogue_choice`: The proposal softened, the
        options expanded, a suggestion taken, the terms adjusted."""
        from backend.game_logic.diplomatic_templates import generate_suggested_terms
        if ctx.action == "modify_generous":
            terms = ctx.selected.get("terms", {})
            proposal_type = (terms.get("proposal_type")
                             or ctx.dialogue.get("context", {}).get("proposal_type")
                             or ctx.dialogue.get("_proposal_type")
                             or "peace")

            # Build on PREVIOUS terms (not fresh) so each iteration escalates.
            # First click: terms come from the original suggested terms on the button.
            # Second click: terms come from round 1's modified terms on the button.
            import copy
            suggested = copy.deepcopy(terms) if terms.get("sweeteners") is not None or terms.get("demands") is not None else generate_suggested_terms(ctx.target_nation, proposal_type, ctx.world)
            # Ensure proposal metadata
            suggested["proposer_nation"] = suggested.get("proposer_nation", get_player_nation(ctx.world))
            suggested["target_nation"] = suggested.get("target_nation", ctx.target_nation)
            # Preserve war-score variant type from terms if available
            if not suggested.get("type"):
                suggested["type"] = proposal_type

            # Escalate existing sweeteners by 1.5x
            for s in suggested.get("sweeteners", []):
                if s.get("type") not in ("territory_cede", "ap_per_turn"):
                    s["value"] = int(s.get("value", 0) * 1.5)

            # Context-aware gold sweetener if none exist:
            # Peace/armistice -> gold_per_turn (ongoing commitment)
            # Alliance/NAP/other -> gold_lump (signing bonus)
            if not [s for s in suggested.get("sweeteners", []) if "gold" in s.get("type", "")]:
                player_gold = getattr(ctx.world, 'gold', 500)
                offer = max(100, min(500, int(player_gold * 0.1)))
                if proposal_type in ("peace", "armistice", "armistice_losing", "armistice_winning"):
                    suggested.setdefault("sweeteners", []).append({"type": "gold_per_turn", "value": int(offer)})
                else:
                    suggested.setdefault("sweeteners", []).append({"type": "gold_lump", "value": int(offer)})

            # Round 2 escalation: add AP if not already present (creative variety)
            context_pre = dict(ctx.dialogue.get("context", {}))
            round_num = context_pre.get("modify_count", 0) + 1
            if round_num >= 2:
                has_ap = any(s.get("type") == "ap_per_turn" for s in suggested.get("sweeteners", []))
                if not has_ap:
                    suggested.setdefault("sweeteners", []).append({"type": "ap_per_turn", "value": 1})

            # Remove demands (generous = no demands)
            # S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the click
            # cleared the draft's demands (a 154-gold-a-turn tribute) and said
            # nothing, so the player blamed the court's counter for the loss.
            # The reply names what was set aside (read BEFORE the clearing).
            from backend.display_names import dropped_demands_words
            dropped_words = dropped_demands_words(suggested.get("demands"))
            suggested["demands"] = []

            # Bug 5 fix: Use nation-specific smart commentary
            from backend.game_logic.diplomatic_templates import _get_smart_commentary
            suggested["talleyrand_commentary"] = _get_smart_commentary(ctx.target_nation, "modified_generous")

            # ── PL-23: Drafting pushback — roll BEFORE incrementing modify_count (AM-23.2) ──
            context = dict(ctx.dialogue.get("context", {}))
            from backend.commands.diplomatic_defiance import roll_drafting_pushback, apply_pen_nudge_personality
            if roll_drafting_pushback(suggested, context, ctx.world):
                nudged = apply_pen_nudge_personality(suggested, ctx.world)
                pushback_dialogue = {
                    "type": "pushback_confirm",
                    "target_nation": ctx.target_nation,
                    "talleyrand_text": (
                        "You wished for generosity? I have crafted terms that balance "
                        "dignity with pragmatism, Sire."
                        + (f" {dropped_words}" if dropped_words else "")
                    ),
                    "options": [
                        {
                            "label": "Accept his version",
                            "description": "Send Talleyrand's adjusted terms.",
                            "action": "accept_nudge",
                            "terms": {**nudged, "proposal_type": proposal_type},
                        },
                        {
                            "label": "Insist on original",
                            "description": "Send your exact terms. Authority -3.",
                            "action": "insist_original",
                            "terms": {**suggested, "proposal_type": proposal_type},
                        },
                        {
                            "label": "Cancel",
                            "description": "Return to term modification.",
                            "action": "cancel_pushback",
                            "terms": terms,  # Preserve pre-escalation terms
                        },
                    ],
                    "context": {**context, "original_terms": suggested, "nudged_terms": nudged},
                    "turn_created": int(ctx.world.current_turn),
                    "blocking": False,
                }
                from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
                pushback_dialogue = _enrich_proposal_summary(pushback_dialogue, ctx.target_nation, proposal_type, ctx.world)
                ctx.world.dialogue_manager.replace(pushback_dialogue)
                return {
                    "success": True,
                    "message": pushback_dialogue["talleyrand_text"],
                    "diplomatic_dialogue": pushback_dialogue,
                }

            # BUGFIX (Bug 4C): §9b iteration cap — max 2 modifications.
            modify_count = context.get("modify_count", 0) + 1
            context["modify_count"] = modify_count

            options = [
                {
                    "label": "Send these terms",
                    "description": "Dispatch with these generous terms.",
                    "action": "execute_proposal",
                    "terms": {**suggested, "proposal_type": proposal_type},
                },
            ]
            if modify_count < 2:
                options.append({
                    "label": "Even more generous",
                    "description": "Offer even more.",
                    "action": "modify_generous",
                    "terms": {**suggested, "proposal_type": proposal_type},
                })
            # DDB-30 (Pre-Deploy S13b part 2): a generous round can be stepped
            # back — "Less generous" restores exactly the previous round (the
            # dialogue this click replaced, its terms and its controls). The
            # drafted proposal itself is round 1 and has nothing to step to.
            options.append({
                "label": "Less generous",
                "description": "Step back to the previous terms.",
                "action": "less_generous",
            })
            context["previous_round"] = copy.deepcopy(dict(ctx.dialogue))
            options.append({"label": "Reconsider", "description": "Let me think.", "action": "reconsider"})

            cap_msg = ""
            if modify_count >= 2:
                cap_msg = (
                    " We are offering everything short of the crown itself. "
                    "Any more and we negotiate from our knees."
                )

            new_dialogue = {
                "type": "proposal_confirm",
                "target_nation": ctx.target_nation,
                "talleyrand_text": (
                    f"A magnanimous approach, Sire. More generous terms for {_court_named(ctx.world, ctx.target_nation)}."
                    + (f" {dropped_words}" if dropped_words else "") + cap_msg
                ),
                "options": options,
                "context": context,
                "turn_created": int(ctx.world.current_turn),
                "blocking": False,
            }
            from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
            new_dialogue = _enrich_proposal_summary(new_dialogue, ctx.target_nation, proposal_type, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue["talleyrand_text"],
                "diplomatic_dialogue": new_dialogue,
            }

        elif ctx.action == "less_generous":
            # DDB-30: the previous round, exactly as it stood.
            previous = (ctx.dialogue.get("context") or {}).get("previous_round")
            if not isinstance(previous, dict):
                return {"success": False,
                        "message": "These are the first terms drafted, Sire — there is nothing to step back to.",
                        "diplomatic_dialogue": ctx.dialogue,
                        "awaiting_diplomatic_response": True}
            import copy as _copy
            restored = _copy.deepcopy(previous)
            ctx.world.dialogue_manager.replace(restored)
            return {
                "success": True,
                "message": "Very well, Sire — the previous terms stand.",
                "diplomatic_dialogue": restored,
            }

        elif ctx.action == "expand_options":
            # Show available proposal types for a target nation
            terms = ctx.selected.get("terms", {})
            expand_target = terms.get("target_nation", ctx.target_nation)
            if not expand_target:
                ctx.world.dialogue_manager.pop()
                return {"success": True, "message": "Very well, Sire."}

            # S14G-8 (Pre-Deploy S14h part 1, October 26, 2026): Talleyrand's
            # "Satisfy their design" counsel carries the design, and taking it
            # opens the confirm pre-loaded with the peace and the cession of
            # the coveted province — never the vague standstill menu whose
            # "Propose peace" sent a plain 3-DP treaty with the design nowhere
            # in it. A counsel gone stale falls through to the menu below.
            if terms.get("design_id"):
                from backend.game_logic.diplomatic_dialogue import design_confirm_dialogue
                design_dialogue = design_confirm_dialogue(ctx.world, expand_target, terms)
                if design_dialogue is not None:
                    ctx.world.dialogue_manager.replace(design_dialogue)
                    return {
                        "success": True,
                        "message": design_dialogue.get("talleyrand_text", ""),
                        "diplomatic_dialogue": design_dialogue,
                    }

            # Re-route as a vague proposal with the target set
            diplomatic_data = {
                "action": "diplomatic_proposal",
                "diplomat": "Talleyrand",
                "target_nation": expand_target,
                "proposal_type": None,
                "clauses": [],
                "is_question": False,
                "has_diplomatic_keywords": True,
                "tone": "propose",
                "raw_text": f"propose to {expand_target}",
            }
            from backend.game_logic.diplomatic_dialogue import (
                classify_diplomatic_intent, generate_dialogue,
            )
            intent = classify_diplomatic_intent(diplomatic_data, ctx.world)
            new_dialogue = generate_dialogue(intent, diplomatic_data, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue.get("talleyrand_text", ""),
                "diplomatic_dialogue": new_dialogue,
            }

        elif ctx.action == "execute_suggestion":
            # W6-9: the war-room assessment's ONE recommendation ends in an
            # executable option (R117). The advisory arm composed the ready
            # suggestion — deterministic, same executors as the typed route
            # (GR5/GR6); each target executor charges its own costs exactly
            # as the typed command would.
            terms = ctx.selected.get("terms", {}) or {}
            suggestion = terms.get("suggestion") or {}
            kind = suggestion.get("kind", "")
            ctx.world.dialogue_manager.pop()

            # PT-J4: `recruit_marshal` is an ADMIN_ACTION — the typed
            # route charges 1 admin AP at executor.py's pre-flight, but
            # this arm calls the sub-executor DIRECTLY, so the war room's
            # button would ride CHEAPER than the same order typed (the
            # CA9 through-line: two implementations of one price, only
            # one maintained). The arm mirrors the pre-flight exactly:
            # check before, deduct on success, auto-end when both pools
            # exhaust. REVIEW-ROUND CORRECTION (August 14, 2026): the
            # first cut put `invest_vassal` behind the same mirror — but
            # invest is NOT an ADMIN_ACTION; it sits in `free_actions`
            # (R72: vassal commands cost DP/gold, never AP), so the
            # "mirror" INVERTED the divergence it claimed to close. Only
            # the commission kind is admin-priced. request_terms is
            # DP-priced in-executor and stays untouched.
            _ADMIN_AP_KINDS = ("commission_marshal",)
            if kind in _ADMIN_AP_KINDS:
                if ctx.world.admin_actions_remaining < 1:
                    return {
                        "success": False,
                        "message": ("No administrative actions remaining "
                                    "this turn — the counsel stands, but "
                                    "the chancellery's day is spent."),
                    }

            if kind == "request_terms":
                result = self._execute_request_terms(
                    {"target_nation": suggestion.get("target_nation", "")},
                    {"world": ctx.world})
                result.pop("new_state", None)  # circular refs (R4 warning)
                return result
            if kind == "bid_for_allegiance":
                # DDB-34: the advice's bid runs the typed verb's own gate and
                # price (`_execute_diplomatic_bid`, its default sum). S14E-X104:
                # the option is itself the priced choice ("Bid for their
                # allegiance (100g, 1 DP)" on the advice card) — chosen, it is
                # the confirmed order, so the verb's quote is not asked twice.
                result = self._execute_diplomatic_bid(
                    {"target_nation": suggestion.get("target_nation", ""),
                     "raw_text": "", "confirmed": True}, ctx.world)
                result.pop("new_state", None)
                return result
            if kind == "invest_vassal":
                # R72 parity: the typed invest route is a free action —
                # 1 DP + 200g in-executor, never AP. No mirror here.
                # S14E-X107: the advice card's option is itself the priced
                # choice (like the allegiance bid above) - chosen, it is the
                # confirmed order, so the verb's quote is not asked twice.
                result = self._executor._vassal._execute_invest_vassal(
                    {"target": suggestion.get("target", ""), "confirmed": True},
                    {"world": ctx.world})
                result.pop("new_state", None)
                return result
            if kind == "commission_marshal":
                # PT-J4: the war room's bench counsel executes through the
                # SAME gate as the typed "commission <name>" (GR5/GR6) —
                # the economy executor re-validates and charges its own
                # costs, so a stale recommendation refuses honestly.
                result = self._executor._economy._execute_recruit_marshal(
                    {"target": suggestion.get("target", "")},
                    {"world": ctx.world})
                if result.get("success"):
                    # ACH-1: the admin action charged, and said — the
                    # executor's own admin reading (1 when it was taken).
                    result["action_info"] = ctx.world.get_action_info(
                        1 if ctx.world.use_admin_action() else 0)
                    # DDB-R4 (Pre-Deploy S13b part 3): no order ends the
                    # turn by itself — the unread `should_end_turn` key is
                    # retired with the executor's auto-end mirror.
                result.pop("new_state", None)
                return result
            return {"success": False,
                    "message": "Sire, that recommendation has lapsed."}

        elif ctx.action == "adjust_terms":
            # Entry point for conversational terms guidance
            from backend.game_logic.diplomatic_templates import (
                adjust_terms_road, rank_cession_candidates,
            )
            from backend.game_logic.diplomacy import get_war_score_for

            context = dict(ctx.dialogue.get("context", {}))
            proposal_type = context.get("proposal_type") or ctx.dialogue.get("proposal_type", "")
            # Get proposal_type from selected option if available
            sel_terms = ctx.selected.get("terms", {})
            if sel_terms.get("proposal_type"):
                proposal_type = sel_terms["proposal_type"]
            # Scan sibling options as fallback (T6 "Send as suggested" carries terms)
            if not proposal_type:
                for opt in ctx.dialogue.get("options", []):
                    pt = (opt.get("terms") or {}).get("proposal_type")
                    if pt:
                        proposal_type = pt
                        break
            proposal_type = proposal_type or "peace"
            context["proposal_type"] = proposal_type
            context["target_nation"] = ctx.target_nation
            context["approved_regions"] = []
            context["approved_sweeteners"] = []
            context["candidate_index"] = 0
            context["gold_amount"] = 0

            war_score = get_war_score_for(ctx.world, ctx.world.player_nation, ctx.target_nation)

            # S14E-19: the direction is the WAR SCORE's alone (the old
            # `relation < -50` arm asked a France at +84 for its provinces);
            # a France that is not behind in a war is on the DEMANDS road.
            road = adjust_terms_road(
                ctx.world, ctx.world.player_nation, ctx.target_nation, proposal_type)
            if road["road"] == "demands":
                return self._adjust_terms_demands_road(ctx, road)
            needs_territory = road["road"] == "concessions"

            if needs_territory:
                ranked = rank_cession_candidates(ctx.world, ctx.world.player_nation, ctx.target_nation)
                context["ranked_candidates"] = ranked

                if not ranked:
                    # No non-capital regions to offer
                    context["guidance_state"] = "gold"
                    return self._build_gold_step(context, ctx.world, ctx.dialogue,
                                                 intro="We have nothing to offer but our capital, Sire. ")
                else:
                    max_cede = 1 if war_score >= -40 else 2
                    context["regions_needed"] = max_cede
                    context["guidance_state"] = "territory"
                    new_dialogue = {
                        "type": "terms_guidance",
                        "target_nation": ctx.target_nation,
                        "talleyrand_text": "Shall we discuss concessions, Sire?",
                        "options": [
                            {"label": "Yes, discuss territory", "description": "Let me suggest regions to offer.",
                             "action": "territory_yes"},
                            {"label": "No territory — offer gold", "description": "Skip territory, move to gold.",
                             "action": "territory_no_gold"},
                            {"label": "Offer actions", "description": "Skip to offering one of your actions each turn.",
                             "action": "territory_no_ap"},
                        ],
                        "context": context,
                        "turn_created": int(ctx.world.current_turn),
                        "blocking": False,
                    }
                    ctx.world.dialogue_manager.replace(new_dialogue)
                    return {
                        "success": True,
                        "message": new_dialogue["talleyrand_text"],
                        "diplomatic_dialogue": new_dialogue,
                    }
            else:
                # Winning — skip territory, go to gold
                context["ranked_candidates"] = []
                context["regions_needed"] = 0
                context["guidance_state"] = "gold"
                return self._build_gold_step(context, ctx.world, ctx.dialogue)
        else:
            return _NEXT_STAGE

    def _choice_terms_wizard(self, ctx: DialogueChoiceContext):
        """Stage 5 of `_process_dialogue_choice`: The terms wizard: provinces
        offered or skipped, gold, actions; Back (`step_back`, S14E-3)."""
        if ctx.action == "territory_yes":
            context = self._copy_guidance_context(ctx.dialogue)
            ranked = context.get("ranked_candidates", [])
            idx = context.get("candidate_index", 0)
            if idx < len(ranked):
                candidate_name, reason = ranked[idx]
                context["guidance_state"] = "region_pick"
                # ES-7 second pass (§0.6.8 item 3): Talleyrand flags a
                # marshal's estate BEFORE the player approves the cession.
                from backend.game_logic.dotation import estate_cession_warning
                _estate_text = estate_cession_warning(ctx.world, candidate_name)
                _suggest_line = f"I suggest {candidate_name} — {reason}"
                if _estate_text:
                    _suggest_line += f" A caution, Sire: {_estate_text}"
                new_dialogue = {
                    "type": "terms_guidance",
                    "target_nation": context.get("target_nation", ctx.target_nation),
                    "talleyrand_text": _suggest_line,
                    "options": [
                        {"label": "Offer this region", "description": f"Add {candidate_name} to the offer.",
                         "action": "offer_region"},
                        {"label": "Not this one", "description": "Show me the next candidate.",
                         "action": "skip_region"},
                        {"label": "That's enough territory", "description": "Move on to gold.",
                         "action": "enough_territory"},
                    ],
                    "context": context,
                    "turn_created": int(ctx.world.current_turn),
                    "blocking": False,
                }
                ctx.world.dialogue_manager.replace(new_dialogue)
                return {
                    "success": True,
                    "message": new_dialogue["talleyrand_text"],
                    "diplomatic_dialogue": new_dialogue,
                }
            else:
                # No candidates at all
                context["guidance_state"] = "gold"
                return self._build_gold_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "offer_region":
            context = self._copy_guidance_context(ctx.dialogue)
            ranked = context.get("ranked_candidates", [])
            idx = context.get("candidate_index", 0)
            if idx < len(ranked):
                region_name = ranked[idx][0]
                context["approved_regions"].append(region_name)
                context["approved_sweeteners"].append(
                    {"type": "territory_cede", "value": 1, "regions": [region_name]}
                )
                context["candidate_index"] = idx + 1

            regions_needed = context.get("regions_needed", 1)
            approved_count = len(context.get("approved_regions", []))
            next_idx = context.get("candidate_index", 0)

            # More regions needed and candidates available?
            if approved_count < regions_needed and next_idx < len(ranked):
                candidate_name, reason = ranked[next_idx]
                context["guidance_state"] = "region_pick"
                # §0.6.8 review fix: EVERY candidate prompt flags an estate,
                # not just the first (territory_yes) one.
                from backend.game_logic.dotation import estate_cession_warning
                _estate_text = estate_cession_warning(ctx.world, candidate_name)
                _next_line = f"Very good. I also suggest {candidate_name} — {reason}"
                if _estate_text:
                    _next_line += f" A caution, Sire: {_estate_text}"
                new_dialogue = {
                    "type": "terms_guidance",
                    "target_nation": context.get("target_nation", ctx.target_nation),
                    "talleyrand_text": _next_line,
                    "options": [
                        {"label": "Offer this region", "description": f"Add {candidate_name} to the offer.",
                         "action": "offer_region"},
                        {"label": "Not this one", "description": "Show me the next candidate.",
                         "action": "skip_region"},
                        {"label": "That's enough territory", "description": "Move on to gold.",
                         "action": "enough_territory"},
                    ],
                    "context": context,
                    "turn_created": int(ctx.world.current_turn),
                    "blocking": False,
                }
                ctx.world.dialogue_manager.replace(new_dialogue)
                return {
                    "success": True,
                    "message": new_dialogue["talleyrand_text"],
                    "diplomatic_dialogue": new_dialogue,
                }
            else:
                # Enough regions or no more candidates — move to gold
                context["guidance_state"] = "gold"
                return self._build_gold_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "skip_region":
            context = self._copy_guidance_context(ctx.dialogue)
            ranked = context.get("ranked_candidates", [])
            context["candidate_index"] = context.get("candidate_index", 0) + 1
            next_idx = context["candidate_index"]

            if next_idx < len(ranked):
                candidate_name, reason = ranked[next_idx]
                context["guidance_state"] = "region_pick"
                # §0.6.8 review fix: the skip path's next candidate is
                # flagged too.
                from backend.game_logic.dotation import estate_cession_warning
                _estate_text = estate_cession_warning(ctx.world, candidate_name)
                _skip_line = f"Very well. What about {candidate_name}? {reason}"
                if _estate_text:
                    _skip_line += f" A caution, Sire: {_estate_text}"
                new_dialogue = {
                    "type": "terms_guidance",
                    "target_nation": context.get("target_nation", ctx.target_nation),
                    "talleyrand_text": _skip_line,
                    "options": [
                        {"label": "Offer this region", "description": f"Add {candidate_name} to the offer.",
                         "action": "offer_region"},
                        {"label": "Not this one", "description": "Show me the next candidate.",
                         "action": "skip_region"},
                        {"label": "That's enough territory", "description": "Move on to gold.",
                         "action": "enough_territory"},
                    ],
                    "context": context,
                    "turn_created": int(ctx.world.current_turn),
                    "blocking": False,
                }
                ctx.world.dialogue_manager.replace(new_dialogue)
                return {
                    "success": True,
                    "message": new_dialogue["talleyrand_text"],
                    "diplomatic_dialogue": new_dialogue,
                }
            else:
                # All candidates exhausted
                context["guidance_state"] = "gold"
                new_dialogue = {
                    "type": "terms_guidance",
                    "target_nation": context.get("target_nation", ctx.target_nation),
                    "talleyrand_text": "There are no more suitable regions to offer, Sire.",
                    "options": [
                        {"label": "Offer gold", "description": "Move to gold terms.",
                         "action": "territory_no_gold"},
                        {"label": "Offer actions", "description": "Skip to offering one of your actions each turn.",
                         "action": "territory_no_ap"},
                        {"label": "Done", "description": "Proceed with what we have.",
                         "action": "skip_ap"},
                    ],
                    "context": context,
                    "turn_created": int(ctx.world.current_turn),
                    "blocking": False,
                }
                ctx.world.dialogue_manager.replace(new_dialogue)
                return {
                    "success": True,
                    "message": new_dialogue["talleyrand_text"],
                    "diplomatic_dialogue": new_dialogue,
                }

        elif ctx.action == "enough_territory":
            context = self._copy_guidance_context(ctx.dialogue)
            context["guidance_state"] = "gold"
            return self._build_gold_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "territory_no_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            context["guidance_state"] = "gold"
            return self._build_gold_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "territory_no_ap":
            context = self._copy_guidance_context(ctx.dialogue)
            context["guidance_state"] = "ap"
            return self._build_ap_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "offer_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            gold = int(context.get("gold_amount", 50))
            context["approved_sweeteners"].append({"type": "gold_per_turn", "value": int(gold)})
            context["guidance_state"] = "ap"
            return self._build_ap_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "more_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            gold = context.get("gold_amount", 50)
            context["gold_amount"] = int(min(500, gold * 1.5))
            context["guidance_state"] = "gold"
            return self._build_gold_step(context, ctx.world, ctx.dialogue, rebuild=True)

        elif ctx.action == "less_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            gold = context.get("gold_amount", 50)
            context["gold_amount"] = int(max(25, gold * 0.7))
            context["guidance_state"] = "gold"
            return self._build_gold_step(context, ctx.world, ctx.dialogue, rebuild=True)

        elif ctx.action == "skip_gold":
            context = self._copy_guidance_context(ctx.dialogue)
            context["guidance_state"] = "ap"
            return self._build_ap_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "offer_ap":
            context = self._copy_guidance_context(ctx.dialogue)
            context["approved_sweeteners"].append({"type": "ap_per_turn", "value": 1})
            context["guidance_state"] = "confirm"
            return self._build_confirm_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "skip_ap":
            context = self._copy_guidance_context(ctx.dialogue)
            context["guidance_state"] = "confirm"
            return self._build_confirm_step(context, ctx.world, ctx.dialogue)

        elif ctx.action == "step_back":
            # S14E-3: the earlier step, as it was served, with the answer
            # given there undone — the concessions and the ultimatum wizard
            # alike (`_WIZARD_BACK_ACTION`).
            return self._wizard_step_back(ctx)
        else:
            return _NEXT_STAGE

    def _choice_missions_and_ai_letters(self, ctx: DialogueChoiceContext):
        """Stage 6 of `_process_dialogue_choice`: A mission started or
        recalled; an AI court's proposal or ultimatum accepted, rejected or
        countered; a letter expanded to a proposal."""
        from backend.game_logic.diplomatic_dialogue import (
            MISSION_DP_COSTS,
            MISSION_DESCRIPTIONS,
        )
        if ctx.action == "start_mission":
            terms = ctx.selected.get("terms", {})
            mission_type = terms.get("mission_type", "IMPROVE_RELATIONS")
            mission_target = terms.get("target_nation", ctx.target_nation)

            if not mission_target:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "Which nation, Sire?"}

            # Check DP
            cost = MISSION_DP_COSTS.get(mission_type, 1)
            if ctx.world.diplomatic_points < cost:
                ctx.world.dialogue_manager.pop()
                return {
                    "success": False,
                    "message": f"Insufficient DP. Mission costs {int(cost)} DP per turn.",
                }

            # Cancel existing mission
            diplo_key = ctx.world._make_diplo_key(ctx.world.player_nation, mission_target)
            mission_dict = {
                "type": mission_type,
                "target": mission_target,
                "turns_active": 0,
                "paused": False,
                "paused_turns": 0,
                "started_turn": int(getattr(ctx.world, 'current_turn', 1)),
                "initial_relation": int(ctx.world.nation_relations.get(diplo_key, 0) or 0),
                # S14E-9: the mission's books, opened empty (an older save
                # without them reads as zero — `.get` at every reader).
                "earned": 0,
                "shocks": [],
                "paused_errand": 0,
                "paused_starved": 0,
            }
            # S14E-34: a mission begun at war or under a truce was sent to win
            # the peace; the tick that finds the peace ends it
            # (`diplomacy._complete_mission_at_peace`). Recorded ONLY for those
            # two states: every other mission's record is as it was, and an
            # older save without the key runs as it always did.
            _began_in = str(ctx.world.get_diplomatic_state(
                ctx.world.player_nation, mission_target) or "")
            if _began_in in ("WAR", "ARMISTICE"):
                mission_dict["started_state"] = _began_in
            # S14E-X110: a Reassure Ally mission begun in an ALLIANCE was sent
            # to hold it; the tick that finds the alliance gone ends it
            # (`diplomacy._complete_reassure_if_alliance_gone`). Begun at any
            # other state it records nothing and runs as it always did.
            elif mission_type == "REASSURE_ALLY" and _began_in == "ALLIANCE":
                mission_dict["started_state"] = _began_in
            # DLF-2: Store target_ally for UNDERMINE_ALLIANCE
            if mission_type == "UNDERMINE_ALLIANCE":
                target_ally = terms.get("target_ally", "")
                mission_dict["target_ally"] = target_ally
                # MS-7b (review round, September 12 2026): `initial_relation`
                # above is player<->target, which is NOT the pair this mission
                # moves. MS-7 re-pointed the ledger's CURRENT reading at
                # target<->ally and left the baseline alone, so the readout
                # became a cross-pair subtraction — measured, a successful
                # undermining of a HOSTILE court rendered as a green +55.
                # The baseline for the pair is recorded here, at the only
                # moment it is the baseline.
                if target_ally:
                    mission_dict["initial_pair_relation"] = int(
                        ctx.world.nation_relations.get(
                            ctx.world._make_diplo_key(mission_target, target_ally),
                            0) or 0)
            # IQ-4: a live mission replaced by this one ENDS here — it gets
            # its `diplomatic_mission_ended` row like every other end, before
            # the new one's `started` row (it used to vanish without one).
            from backend.game_logic.diplomatic_dialogue import (
                mission_is_live as _prior_live, record_mission_end as _prior_end,
            )
            _replaced = (dict(ctx.world.active_diplomatic_mission)
                         if _prior_live(ctx.world) else None)
            ctx.world.active_diplomatic_mission = mission_dict
            ctx.world.talleyrand_state = "ON_MISSION"

            description = MISSION_DESCRIPTIONS.get(mission_type, "conduct diplomacy with")
            if _replaced:
                _prior_end(ctx.world, _replaced, "replaced")

            ctx.world.log_event({
                "type": "diplomatic_mission_started",
                "mission_type": mission_type,
                "target": mission_target,
            })
            # IQ-4: the rail's `begun` beat — the mission's one row is born
            # (re-issued: a mission elsewhere is replaced, one bell).
            from backend.game_logic.diplomatic_dialogue import (
                restate_mission_notice as _restate_mission,
            )
            _restate_mission(ctx.world, beat="begun")

            ctx.world.dialogue_manager.pop()
            _start_result = {
                "success": True,
                "message": f"Talleyrand begins efforts to {description} {mission_target}. ({int(cost)} DP/turn)",
            }
            # IQ-4 S3d: never "Diplomatic Action Rejected" for a launch —
            # and the line names the court, never the tag (R7).
            from backend.display_names import display_nation as _dn
            _start_result["message"] = (
                f"Talleyrand begins efforts to {description} "
                f"{_dn(mission_target)}. ({int(cost)} DP/turn)")
            _start_result["suppress_proposal_result_popup"] = True
            return _start_result

        elif ctx.action == "cancel_mission":
            existing = getattr(ctx.world, 'active_diplomatic_mission', None)
            if not existing:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "No active mission to cancel."}
            from backend.game_logic.diplomatic_dialogue import (
                mission_is_live as _live, record_mission_end as _record_end,
            )
            _was_live = _live(ctx.world)
            if not _was_live:
                # IQ-4 §3.5: a completed mission is a record, not a recall.
                from backend.display_names import display_nation as _dn
                ctx.world.dialogue_manager.pop()
                return {
                    "success": False,
                    "message": (f"Talleyrand has no mission running — his last, "
                                f"in {_dn(existing.get('target', '') or '')}, is "
                                "already done."),
                }
            old_target = existing.get("target", "unknown")
            _snapshot = dict(existing)
            ctx.world.active_diplomatic_mission = None
            if not (getattr(ctx.world, 'talleyrand_state', '') == "IN_TRANSIT"):
                ctx.world.talleyrand_state = "IDLE"
            ctx.world.dialogue_manager.pop()
            if _was_live:   # IQ-4: the log's end row + the rail's recalled beat
                _record_end(ctx.world, _snapshot, "recalled")
            _cancel_result = {
                "success": True,
                "message": f"Talleyrand's mission to {old_target} has been cancelled.",
            }
            # IQ-4 S3d: a recall is not a rejected proposal either.
            _cancel_result["suppress_proposal_result_popup"] = True
            return _cancel_result

        elif ctx.action == "accept_ai_proposal":
            return self._handle_accept_ai_proposal(ctx.dialogue, ctx.world)

        elif ctx.action == "reject_ai_proposal":
            return self._handle_reject_ai_proposal(ctx.dialogue, ctx.world)

        elif ctx.action == "decree_ai_proposal":
            return self._handle_decree_ai_proposal(ctx.dialogue, ctx.world)

        elif ctx.action == "counter_ai_proposal":
            return self._handle_counter_ai_proposal(ctx.dialogue, ctx.world)

        elif ctx.action == "accept_ai_ultimatum":
            return self._handle_accept_ai_ultimatum(ctx.dialogue, ctx.world)

        elif ctx.action == "reject_ai_ultimatum":
            return self._handle_reject_ai_ultimatum(ctx.dialogue, ctx.world)

        elif ctx.action == "assess_terms":
            # DDB-25 (Pre-Deploy S13b part 2): "What terms would they
            # accept?" opens the feasibility card on the terms Talleyrand
            # would draft (the suggested terms at their centre) with their
            # acceptance — it landed on the standstill menu, naming none.
            from backend.game_logic.diplomatic_dialogue import generate_feasibility_dialogue
            assess_target = ctx.dialogue.get("target_nation", ctx.target_nation)
            sel_terms = ctx.selected.get("terms") or {}
            new_dialogue = generate_feasibility_dialogue({
                "target_nation": assess_target,
                "proposal_type": sel_terms.get("proposal_type") or "peace",
                "with_suggested_terms": True,
            }, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue.get("talleyrand_text", ""),
                "diplomatic_dialogue": new_dialogue,
            }
        elif ctx.action == "expand_to_proposal":
            # Advisory drill-down: re-route to proposal dialogue for a nation
            expand_target = ctx.dialogue.get("target_nation", ctx.target_nation)
            if not expand_target:
                ctx.world.dialogue_manager.pop()
                return {"success": True, "message": "Very well, Sire."}
            diplomatic_data = {
                "action": "diplomatic_proposal",
                "diplomat": "Talleyrand",
                "target_nation": expand_target,
                "proposal_type": None,
                "clauses": [],
                "is_question": False,
                "has_diplomatic_keywords": True,
                "tone": "propose",
                "raw_text": f"propose to {expand_target}",
            }
            from backend.game_logic.diplomatic_dialogue import (
                classify_diplomatic_intent, generate_dialogue as gen_dlg,
            )
            intent = classify_diplomatic_intent(diplomatic_data, ctx.world)
            new_dialogue = gen_dlg(intent, diplomatic_data, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue.get("talleyrand_text", ""),
                "diplomatic_dialogue": new_dialogue,
            }
        else:
            return _NEXT_STAGE

    def _choice_counsel(self, ctx: DialogueChoiceContext):
        """Stage 7 of `_process_dialogue_choice`: Talleyrand's counsel:
        elaborate, review a counter, accept a conflict (GAP-1); sabotage
        confronted (R37); the drafting pushback (PL-23); the pre-proposal
        objection overridden (R42)."""
        from backend.game_logic.diplomacy import (
            get_dp_cost,
            get_transition_dp_cost,
        )
        # ═══════════════════════════════════════════════════════
        # GAP-1: ELABORATE / REVIEW_COUNTER / ACCEPT_WITH_CONFLICT
        # ═══════════════════════════════════════════════════════
        if ctx.action == "elaborate":
            # Same behavior as expand_to_proposal — drill down to proposal for nation
            return self._process_dialogue_choice("expand_to_proposal", ctx.selected, ctx.dialogue, ctx.world)

        elif ctx.action == "review_counter":
            # Show counter-offer terms from context for player review
            context = ctx.dialogue.get("context", {})
            counter_terms = context.get("counter_terms", {})
            source_nation = context.get("source_nation", ctx.target_nation)
            if not counter_terms:
                ctx.world.dialogue_manager.pop()
                return {"success": True, "message": "No counter-offer terms to review, Sire."}
            # Build a new confirmation dialogue showing the counter terms
            proposal_type = (counter_terms.get("type") or counter_terms.get("proposal_type")
                             or context.get("proposal_type") or "peace")
            # S14G-X106 (Pre-Deploy S14h part 2, October 26, 2026): the review
            # showed the counter as a flat term list (`_format_terms_for_display`)
            # with nothing struck or added marked, where the popup and Talleyrand's
            # text beside it read the DIFF of the draft - the one reader,
            # `display_names._counter_offer_parts`, through `_counter_review_lines`.
            terms_display = _counter_review_lines(
                ctx.world, context, counter_terms, proposal_type, source_nation)
            new_dialogue = {
                "type": "proposal_confirm",
                "target_nation": source_nation,
                "talleyrand_text": f"Here are the counter-terms from {source_nation}, Sire.",
                "options": [
                    {
                        "label": "Accept counter-offer",
                        "description": f"Ratify {source_nation}'s proposed terms.",
                        "action": "accept_counter_offer",
                    },
                    {
                        "label": "Reject counter-offer",
                        "description": "Decline these terms.",
                        "action": "reject_counter_offer",
                    },
                    {"label": "Dismiss", "description": "Set this aside.", "action": "dismiss"},
                ],
                "context": context,
                "turn_created": int(ctx.world.current_turn),
                "blocking": False,
                "proposal_terms_summary": terms_display,
            }
            from backend.game_logic.diplomatic_dialogue import (
                _enrich_proposal_summary, _format_terms_for_display)
            # S14G-X112 (Pre-Deploy S14h part 2, October 26, 2026): the enrichment
            # is handed the COUNTER's own terms (a copy - it writes keys into what
            # it enriches). This dialogue has no `execute_proposal` option (accept /
            # reject / dismiss), so the enrichment drafted a FRESH suggestion the
            # court had never countered and computed the acceptance estimate, the
            # harshness, the annotated terms and the war snapshot from IT.
            new_dialogue = _enrich_proposal_summary(
                new_dialogue, source_nation, proposal_type, ctx.world,
                terms=copy.deepcopy(counter_terms))
            # S14G-X106: the flat head of the summary the enrichment writes (and
            # whatever it appends after it - the status-quo forecast, an alliance's
            # binding lines, an estate warning, now all about the counter) gives way
            # to the DIFF of the draft; the appended lines stay.
            _flat = _format_terms_for_display(counter_terms, proposal_type, source_nation)
            _written = list(new_dialogue.get("proposal_terms_summary") or [])
            _appended = _written[len(_flat):] if _written[:len(_flat)] == _flat else []
            new_dialogue["proposal_terms_summary"] = list(terms_display) + _appended
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue["talleyrand_text"],
                "diplomatic_dialogue": new_dialogue,
            }

        elif ctx.action == "accept_with_conflict":
            # Accept AI proposal despite alliance conflict warning
            return self._handle_accept_ai_proposal(ctx.dialogue, ctx.world)

        # ═══════════════════════════════════════════════════════
        # R37: SABOTAGE CONFRONTATION HANDLERS
        # ═══════════════════════════════════════════════════════
        elif ctx.action in ("confront_sabotage", "overlook_sabotage"):
            from backend.commands.diplomatic_defiance import resolve_confrontation
            talleyrand = get_player_diplomat(ctx.world)
            if not talleyrand:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "No diplomat available."}
            try:
                result = resolve_confrontation(ctx.action, talleyrand, ctx.world)
            except Exception as exc:
                report(exc, "diplomatic_executor._choice_counsel: resolve_confrontation")  # TURN-4 (T0-A)
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "An error occurred resolving the confrontation."}
            ctx.world.dialogue_manager.pop()
            ctx.world.diplomatic_sabotage = None
            # Dismiss stale sabotage notification
            from backend.notifications import SABOTAGE_DISCOVERED
            ctx.world.notifications.dismiss_by_type(SABOTAGE_DISCOVERED)
            return {
                "success": True,
                "message": result.get("message", "The matter has been resolved."),
            }

        # ═══════════════════════════════════════════════════════
        # PL-23: DRAFTING PUSHBACK HANDLERS
        # ═══════════════════════════════════════════════════════
        elif ctx.action == "accept_nudge":
            # Player accepts Talleyrand's softened terms
            context = dict(ctx.dialogue.get("context", {}))
            # AM-23.7: Increment modify_count (deferred from pushback intercept)
            context["modify_count"] = context.get("modify_count", 0) + 1
            context["objection_resolved"] = True  # One pushback per proposal
            context["pushback_accepted"] = True  # Mutual exclusion with §3a defiance

            nudged_terms = ctx.selected.get("terms", context.get("nudged_terms", {}))
            proposal_type = nudged_terms.get("proposal_type", context.get("proposal_type", "peace"))

            # Build normal confirm dialogue with nudged terms
            options = [
                {
                    "label": "Send these terms",
                    "description": "Dispatch with Talleyrand's terms.",
                    "action": "execute_proposal",
                    "terms": {**nudged_terms, "proposal_type": proposal_type},
                },
                {"label": "Reconsider", "description": "Let me think.", "action": "reconsider"},
            ]
            new_dialogue = {
                "type": "proposal_confirm",
                "target_nation": ctx.target_nation,
                "talleyrand_text": "Very well, Sire. I shall present my version of your terms.",
                "options": options,
                "context": context,
                "turn_created": int(ctx.world.current_turn),
                "blocking": False,
            }
            from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
            new_dialogue = _enrich_proposal_summary(new_dialogue, ctx.target_nation, proposal_type, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue["talleyrand_text"],
                "diplomatic_dialogue": new_dialogue,
            }

        elif ctx.action == "insist_original":
            # Player overrules Talleyrand — authority -3
            context = dict(ctx.dialogue.get("context", {}))
            context["modify_count"] = context.get("modify_count", 0) + 1
            context["objection_resolved"] = True
            context["pushback_accepted"] = False  # Player insisted, still skip §3a

            from backend.game_logic import standing as _standing
            _standing.move(ctx.world, ctx.world.player_nation, -3, "talleyrand_overruled", party="Talleyrand")

            original_terms = ctx.selected.get("terms", context.get("original_terms", {}))
            proposal_type = original_terms.get("proposal_type", context.get("proposal_type", "peace"))

            options = [
                {
                    "label": "Send these terms",
                    "description": "Dispatch with your original terms.",
                    "action": "execute_proposal",
                    "terms": {**original_terms, "proposal_type": proposal_type},
                },
                {"label": "Reconsider", "description": "Let me think.", "action": "reconsider"},
            ]
            new_dialogue = {
                "type": "proposal_confirm",
                "target_nation": ctx.target_nation,
                "talleyrand_text": "As you wish, Sire. Your terms shall be presented exactly as stated. [Authority -3]",
                "options": options,
                "context": context,
                "turn_created": int(ctx.world.current_turn),
                "blocking": False,
            }
            from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
            new_dialogue = _enrich_proposal_summary(new_dialogue, ctx.target_nation, proposal_type, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue["talleyrand_text"],
                "diplomatic_dialogue": new_dialogue,
            }

        elif ctx.action == "cancel_pushback":
            # Player cancels — return to pre-pushback state (AM-23.2: modify_count unchanged)
            context = dict(ctx.dialogue.get("context", {}))
            context["objection_resolved"] = True  # Don't re-roll

            pre_terms = ctx.selected.get("terms", {})
            proposal_type = pre_terms.get("proposal_type", context.get("proposal_type", "peace"))

            # Rebuild confirm dialogue with the pre-escalation terms
            from backend.game_logic.diplomatic_templates import _get_smart_commentary
            pre_terms["talleyrand_commentary"] = _get_smart_commentary(ctx.target_nation, "modified_harsh")

            modify_count = context.get("modify_count", 0)
            _FRIENDSHIP_TYPES = {"non_aggression", "open_borders", "defensive_alliance", "alliance"}
            _is_friendship = proposal_type in _FRIENDSHIP_TYPES
            harsh_cap = 1 if _is_friendship else 2

            options = [
                {
                    "label": "Send these terms",
                    "description": "Dispatch with these demands.",
                    "action": "execute_proposal",
                    "terms": {**pre_terms, "proposal_type": proposal_type},
                },
            ]
            if modify_count < harsh_cap:
                options.append({
                    "label": "Even harsher",
                    "description": "Push harder.",
                    "action": "modify_harsh",
                    "terms": {**pre_terms, "proposal_type": proposal_type},
                })
            options.append({"label": "Reconsider", "description": "Let me think.", "action": "reconsider"})

            new_dialogue = {
                "type": "proposal_confirm",
                "target_nation": ctx.target_nation,
                "talleyrand_text": "Very well. The terms remain as you last directed.",
                "options": options,
                "context": context,
                "turn_created": int(ctx.world.current_turn),
                "blocking": False,
            }
            from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
            new_dialogue = _enrich_proposal_summary(new_dialogue, ctx.target_nation, proposal_type, ctx.world)
            ctx.world.dialogue_manager.replace(new_dialogue)
            return {
                "success": True,
                "message": new_dialogue["talleyrand_text"],
                "diplomatic_dialogue": new_dialogue,
            }

        # ═══════════════════════════════════════════════════════
        # R42: PRE-PROPOSAL OBJECTION OVERRIDE HANDLERS
        # ═══════════════════════════════════════════════════════
        elif ctx.action in ("apply_suggestion", "send_suggested"):
            # DDB-1 (Pre-Deploy S13b, October 14, 2026): "Use Talleyrand's
            # suggestion" APPLIES his draft — the objected terms stepped down
            # until his objection no longer raises — and sends NOTHING. The
            # send stays the player's next click (no DP, nothing in transit,
            # no mission paused). A legacy `send_suggested` (a save from
            # before) is the same click.
            return self._apply_talleyrand_draft(ctx)
        elif ctx.action == "send_override":
            terms = ctx.selected.get("terms", {})
            # Use original terms from context
            terms = terms or ctx.dialogue.get("context", {}).get("original_proposal", {})

            proposal_type = (terms.get("proposal_type") or terms.get("type")
                             or ctx.dialogue.get("context", {}).get("proposal_type")
                             or "peace")  # PL-13-B

            # S14G-X38 (Pre-Deploy S14h part 1, October 26, 2026): the override
            # send is the confirm's send by another road (S14G-X35's sibling) -
            # it never asked the court's cooldown either. The one predicate and
            # its words; refused free, the objection stays up.
            _cooldown_refusal = proposal_cooldown_refusal(
                ctx.world, ctx.target_nation, proposal_type)
            if _cooldown_refusal:
                return {
                    "success": False,
                    "message": _cooldown_refusal,
                    "diplomatic_dialogue": ctx.dialogue,
                }

            # Build proposal and send (reuse execute_proposal path)
            proposal = {
                "type": proposal_type,
                "proposer_nation": get_player_nation(ctx.world),
                "target_nation": ctx.target_nation,
                "sweeteners": terms.get("sweeteners", []),
                "demands": terms.get("demands", []),
                "clauses": terms.get("clauses", []),
            }

            # DD-1 Slice B's rule on this road too (the October 27, 2026
            # sweep): a proposal the table would refuse never departs -
            # the override send spent the DP on an alliance the relation
            # gate refused on arrival. Refused free, the objection stays up.
            _verdict = override_asks_the_table(ctx.world, proposal)
            if _verdict is not None and not _verdict.ok:
                return {
                    "success": False,
                    "message": _verdict.message or "This proposal cannot be sent as it stands.",
                    "clause": _verdict.clause,
                    "diplomatic_dialogue": ctx.dialogue,
                }

            if proposal_type == "vassalage":
                from backend.game_logic.diplomacy import check_vassalage_power_cap
                cap = check_vassalage_power_cap(
                    ctx.world, get_player_nation(ctx.world), ctx.target_nation, terms=proposal
                )
                if not cap["allowed"]:
                    return {
                        "success": False,
                        "message": f"Cannot vassalize {_court_named(ctx.world, ctx.target_nation)}: {cap['reason']}.",
                        "diplomatic_dialogue": ctx.dialogue,
                    }

            # Deduct DP (with jump cost for multi-step transitions)
            talleyrand = get_player_diplomat(ctx.world)
            skill = talleyrand.skill if talleyrand else 5
            dp_action = f"propose_{proposal_type}"
            # R98: Compute cumulative DP for jump transitions
            _state_map = {"peace": "PEACE", "alliance": "ALLIANCE", "defensive_alliance": "DEFENSIVE_ALLIANCE",
                          "non_aggression": "NON_AGGRESSION", "open_borders": "OPEN_BORDERS",
                          "armistice": "ARMISTICE", "vassalage": "VASSAL"}
            current_diplo = ctx.world.get_diplomatic_state(ctx.world.player_nation, ctx.target_nation) if ctx.target_nation else "PEACE"
            target_diplo = _state_map.get(proposal_type, "PEACE")
            jump_cost = get_transition_dp_cost(current_diplo, target_diplo)
            cost = get_dp_cost(dp_action, skill, transition_base=jump_cost)
            if ctx.world.diplomatic_points < cost:
                ctx.world.dialogue_manager.pop()
                return {
                    "success": False,
                    "message": f"Insufficient Diplomatic Points. Need {int(cost)}, have {int(ctx.world.diplomatic_points)}.",
                    "diplomatic_dialogue": None,
                    "awaiting_diplomatic_response": False,
                }
            ctx.world.diplomatic_points -= cost

            # Set Talleyrand in transit
            mission = getattr(ctx.world, 'active_diplomatic_mission', None)
            _mission_paused_now = False
            if mission and not mission.get("paused"):
                mission["paused"] = True
                _mission_paused_now = True

            ctx.world.talleyrand_state = "IN_TRANSIT"
            if _mission_paused_now:
                # IQ-4: the rail's `paused_transit` beat (see the sibling site).
                from backend.game_logic.diplomatic_dialogue import (
                    mission_is_live as _live, restate_mission_notice as _restate,
                )
                if _live(ctx.world):
                    _restate(ctx.world, beat="paused_transit")
            turn_sent = int(ctx.world.current_turn)
            # Fix 13: "stalled" sabotage adds delivery delay
            sabotage = getattr(ctx.world, 'pending_talleyrand_sabotage', None)
            if sabotage and sabotage.get("defiance_type") == "stalled":
                turn_sent += 1

            # PL-9 Part B: Snapshot acceptance score at send time for tolerance band
            from backend.game_logic.diplomacy import calculate_acceptance as _calc_acceptance
            _snapshot_result = _calc_acceptance(proposal, ctx.world)
            _acceptance_snapshot = int(_snapshot_result.get("score", 0))

            ctx.world.proposal_in_transit = {
                "target": ctx.target_nation,
                "proposal": proposal,
                "turn_sent": turn_sent,
                "dp_cost": cost,  # FINAL-1: Store dp_cost for coalition refund
                "acceptance_snapshot": _acceptance_snapshot,  # PL-9: tolerance band
                # S14G-X172 (the re-play's find NF-1, Pre-Deploy S14h part 2,
                # October 26, 2026): the card's verdict and its terms, so the
                # reply can name what MOVED when the court's answer is not it.
                "outcome_at_send": str(_snapshot_result.get("outcome") or ""),
                "components_at_send": {
                    k: v for k, v in (_snapshot_result.get("components") or {}).items()
                    if isinstance(v, (int, float)) and not isinstance(v, bool)},
                "diplomatic_state_at_send": ctx.world.get_diplomatic_state(get_player_nation(ctx.world), ctx.target_nation),  # PL-13-A
                # S14D-X39: the purse the preview's dry run read — the envoy's
                # gold bridge walks this, not the purse after the turn's bills.
                "payer_gold_at_send": int((getattr(ctx.world, "nation_gold", {}) or {}).get(get_player_nation(ctx.world), 0) or 0),
            }

            # Record override if player overrode Talleyrand's objection.
            # FA-N64 (slice 17): "pending" — the VERDICT is stamped a turn
            # later by `world_state._process_proposal_in_transit`, which is the
            # only place the outcome is known. This used to write the literal
            # "override", which the only reader (`get_override_dispatch_note`)
            # matched against "good"/"bad" — so the payoff never fired.
            if ctx.action == "send_override":
                from backend.commands.diplomatic_defiance import record_override
                record_override(ctx.world, proposal_type, "pending")

            ctx.world.log_event({
                "type": "diplomatic_proposal_sent",
                "target": ctx.target_nation,
                "proposal_type": proposal_type,
            })

            from backend.game_logic.dispatch import queue_dispatch_event
            queue_dispatch_event(ctx.world, "diplomatic_proposal_sent",
                                {"nation": ctx.target_nation}, "always")

            self._clear_bound_objection(ctx.world, ctx.dialogue)
            ctx.world.dialogue_manager.pop()
            return {
                "success": True,
                "message": (
                    f"Talleyrand departs for {_nation_office(ctx.target_nation, 'court')} despite his objections. "
                    f"Expect a response by next turn. ({int(cost)} DP spent)"
                    # S14G-25: the send's consequence for the running mission, said at the send
                    f"{_letter_pause_sentence(ctx.world, mission, _mission_paused_now)}"
                ),
            }
        else:
            return _NEXT_STAGE

    def _apply_talleyrand_draft(self, ctx: DialogueChoiceContext) -> Dict:
        """DDB-1: redraft the proposal to the terms Talleyrand will carry.

        The draft (`draft_terms_talleyrand_supports`, stored on the dialogue
        when his objection was raised) becomes the proposal's terms; the
        controls of the draft stand (Harsher, More generous, Adjust, Not
        Now); Send is the player's next click. Nothing is charged, nothing
        departs, no mission is paused. The matter keeps its identity (its
        `dialogue_id`), so the client's answer still targets it."""
        from backend.commands.diplomatic_defiance import (
            draft_terms_talleyrand_supports, talleyrand_draft_line,
        )
        from backend.display_names import display_nation
        from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary
        context = dict(ctx.dialogue.get("context", {}) or {})
        draft = dict(ctx.selected.get("terms") or context.get("suggested_terms") or {})
        proposal_type = (draft.get("proposal_type") or draft.get("type")
                         or context.get("proposal_type") or "peace")
        if not draft.get("talleyrand_draft"):
            # A legacy dialogue's stored suggestion was a regeneration of the
            # objected terms (the very defect) — draft it now from them.
            base = context.get("original_proposal") or draft
            draft = draft_terms_talleyrand_supports(
                base, proposal_type=proposal_type,
                target_nation=ctx.target_nation, world=ctx.world)
        draft["proposal_type"] = proposal_type
        draft.setdefault("type", proposal_type)
        draft_line = talleyrand_draft_line(
            draft, proposal_type=proposal_type, target_nation=ctx.target_nation)
        for key in ("pre_proposal_objection", "suggested_terms"):
            context.pop(key, None)
        context["proposal_type"] = proposal_type
        context["talleyrand_draft_applied"] = True
        # He drafted these himself: the transit's defiance roll (which
        # softens terms he dislikes) has nothing to soften — the PL-23
        # mutual-exclusion flag the drafting pushback already sets.
        context["objection_resolved"] = True
        kept = [dict(o) for o in ctx.dialogue.get("options", [])
                if o.get("action") not in ("send_override", "apply_suggestion",
                                           "send_suggested", "execute_proposal")]
        options = [{
            "label": "Send these terms",
            "description": "Dispatch Talleyrand's draft.",
            "action": "execute_proposal",
            "terms": draft,
        }] + kept
        if not any(o.get("action") == "reconsider" for o in options):
            options.append({"label": "Reconsider", "description": "Let me think.",
                            "action": "reconsider"})
        new_dialogue = {
            "type": "proposal_confirm",
            "target_nation": ctx.target_nation,
            "talleyrand_text": (
                f"Here are terms I will carry to {display_nation(ctx.target_nation)}, "
                f"Sire — {draft_line}. Nothing has been sent; send them when "
                f"you are ready."),
            "options": options,
            "context": context,
            "turn_created": int(ctx.world.current_turn),
            "blocking": False,
        }
        if ctx.dialogue.get("dialogue_id") is not None:
            new_dialogue["dialogue_id"] = ctx.dialogue["dialogue_id"]
        new_dialogue = _enrich_proposal_summary(
            new_dialogue, ctx.target_nation, proposal_type, ctx.world)
        self._clear_bound_objection(ctx.world, ctx.dialogue)
        ctx.world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _choice_counters_and_rebellion(self, ctx: DialogueChoiceContext):
        """Stage 8 of `_process_dialogue_choice`: A counter-offer accepted or
        rejected (R2); a vassal's rebellion answered with gold, a garrison, or
        acceptance (R74)."""
        # ═══════════════════════════════════════════════════════
        # R2: COUNTER-OFFER RESPONSE HANDLERS
        # ═══════════════════════════════════════════════════════
        if ctx.action == "accept_counter_offer":
            context = ctx.dialogue.get("context", {})
            counter_terms = context.get("counter_terms", {})
            source_nation = context.get("source_nation", ctx.target_nation)
            if not source_nation or not counter_terms:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "Error: counter-offer data missing."}
            # Ratify treaty with counter terms (0 DP cost — already paid on original proposal)
            if "proposer_nation" not in counter_terms:
                counter_terms["proposer_nation"] = source_nation
            if "target_nation" not in counter_terms:
                counter_terms["target_nation"] = ctx.world.player_nation
            # S14D-X46 (October 23, 2026, X39's sibling): a counter's gold the
            # PLAYER pays is applied as `min(amount, available)` at ratification
            # — a purse spent since the letter arrived underpaid it in silence.
            # The chest is read at the click; a shortfall is refused aloud and
            # the letter waits.
            if str(counter_terms.get("proposer_nation") or "") == str(ctx.world.player_nation):
                _owed = sum(int(abs(int(s.get("value", s.get("amount", 0)) or 0)))
                            for s in (counter_terms.get("sweeteners") or [])
                            if isinstance(s, dict) and str(s.get("type") or "") == "gold_lump")
                _have = int((getattr(ctx.world, "nation_gold", {}) or {}).get(ctx.world.player_nation, 0) or 0)
                if _owed > _have:
                    return {
                        "success": False,
                        "message": (f"The chest cannot pay the {_owed:,} gold the counter asks, Sire — "
                                    f"{_have:,} in the treasury. The letter waits."),
                    }
            treaty_event = ctx.world._ratify_treaty(counter_terms)
            ctx.world.dialogue_manager.pop()
            ctx.world.incoming_proposal_popup = None
            # Dismiss stale proposal notification
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(ctx.world)
            # PL-7/PL-5C: Apply acceptance cooldown (same as _handle_accept_ai_proposal)
            # - for a SIGNED counter; a failed ratification starts none.
            from backend.game_logic.ai_diplomacy import apply_acceptance_cooldown, signing_cools
            if signing_cools(treaty_event):
                apply_acceptance_cooldown(source_nation, ctx.world)
            treaty_msg = treaty_event.get("message", "") if treaty_event else ""
            # G4F-13: a failed ratification must not read as "accepted".
            # The generator now refuses to author gate-vetoed counters, but
            # the world can drift between authoring and the click.
            if treaty_event and treaty_event.get("type") == "diplomatic_treaty_failed":
                ctx.world.log_event({
                    "type": "counter_offer_rejected",
                    "source": source_nation,
                    "proposal_type": counter_terms.get("type", "unknown"),
                    "decision_reason": "counterparty_reversal",
                })
                return {
                    "success": False,
                    "message": (
                        f"{source_nation}'s counter-terms could not be "
                        f"ratified: {treaty_msg}"
                    ),
                }
            ctx.world.log_event({
                "type": "counter_offer_accepted",
                "source": source_nation,
                "proposal_type": counter_terms.get("type", "unknown"),
                "decision_reason": context.get("decision_reason", ""),
            })
            # LV-3 (row EP F2): the court's printed form, with its article
            # ("the Ottoman Empire's counter-proposal"), never its tag.
            from backend.display_names import with_definite_article
            from backend.game_logic.formations import formed_display_name
            # S14E-28: the receipt of what the signing applied.
            from backend.display_names import treaty_receipt_text
            _receipt = treaty_receipt_text(treaty_event)
            result = {
                "success": True,
                "message": (
                    f"You have accepted "
                    f"{with_definite_article(formed_display_name(ctx.world, source_nation))}'s "
                    f"counter-proposal. {treaty_msg}"
                    + (f" {_receipt}" if _receipt else "")),
            }
            if treaty_event and treaty_event.get("peace_ratification_summary"):
                result["peace_ratification_summary"] = treaty_event[
                    "peace_ratification_summary"
                ]
            return result

        elif ctx.action == "reject_counter_offer":
            context = ctx.dialogue.get("context", {})
            source_nation = context.get("source_nation", ctx.target_nation)
            original = context.get("original_proposal", {})
            ptype = original.get("type", "unknown")
            # Apply rejection cooldowns and relation penalty
            if source_nation:
                from backend.game_logic.diplomatic_dialogue import modify_relation_booked
                modify_relation_booked(ctx.world, get_player_nation(ctx.world), source_nation, -5,
                                       "counter_rejection", get_player_nation(ctx.world), source_nation)
                ctx.world.player_proposal_cooldowns[source_nation] = 3
                if ptype:
                    ctx.world.player_proposal_cooldowns[f"{source_nation}_{ptype}"] = 5
            ctx.world.dialogue_manager.pop()
            ctx.world.incoming_proposal_popup = None
            # Dismiss stale proposal notification
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(ctx.world)
            # PL-7/PL-5C: Apply AI rejection cooldown (prevents immediate re-proposal)
            from backend.game_logic.ai_diplomacy import apply_rejection_cooldowns
            if source_nation and ptype:
                apply_rejection_cooldowns(source_nation, ptype, ctx.world)
            ctx.world.log_event({
                "type": "counter_offer_rejected",
                "source": source_nation,
                "proposal_type": ptype,
                "decision_reason": "counterparty_reversal",
            })
            from backend.display_names import with_definite_article
            from backend.game_logic.formations import formed_display_name
            return {
                "success": True,
                "message": (
                    f"You have rejected "
                    f"{with_definite_article(formed_display_name(ctx.world, source_nation))}'s "
                    f"counter-proposal. Relations cooled slightly."),
            }

        # ═══════════════════════════════════════════════════════
        # R74: VASSAL REBELLION IMMINENT HANDLERS
        # ═══════════════════════════════════════════════════════
        elif ctx.action == "invest_vassal_rebellion":
            context = ctx.dialogue.get("context", {})
            vassal_name = context.get("vassal_name", "")
            if not vassal_name:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "No vassal specified."}
            from backend.game_logic.vassal import (
                dismiss_rebellion_row,
                invest_in_vassal, rebellion_popup_for_dialogue,
            )
            result = invest_in_vassal(ctx.world, vassal_name)
            # WO-32 (SR-2c): the decision is retired by SUCCESS. A refused
            # Invest (cooldown / gold / DP) used to pop the dialogue and
            # dismiss every rebellion row anyway — Garrison and Accept Risk
            # gone for the turn on a vassal one tick from rebellion.
            if result.get("success"):
                ctx.world.dialogue_manager.pop()
                ctx.world.vassal_rebellion_imminent_popup = None
                dismiss_rebellion_row(ctx.world, vassal_name)
            else:
                result["vassal_rebellion_retained"] = True
                ctx.world.vassal_rebellion_imminent_popup = rebellion_popup_for_dialogue(
                    ctx.world, ctx.dialogue, refusal=str(result.get("message") or ""))
            return result

        elif ctx.action == "garrison_vassal_rebellion":
            context = ctx.dialogue.get("context", {})
            vassal_name = context.get("vassal_name", "")
            if not vassal_name:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "No vassal specified."}
            # Guard: vassal may have been removed between popup and response
            if vassal_name not in ctx.world.vassals:
                ctx.world.dialogue_manager.pop()
                ctx.world.vassal_rebellion_imminent_popup = None
                return {"success": False, "message": f"{vassal_name} is no longer a vassal."}
            # Show the flag: +10 loyalty, costs 2 AP — NO corps moves.
            # IQ-7 review [21] (R3's sibling): the option's copy said "No
            # corps moves" while the result said "Imperial garrison
            # deployed" — the handler says what happened, and names the
            # standing garrison lever only where it is still open.
            from backend.display_names import display_nation
            from backend.game_logic.vassal import lord_garrison_present
            _court = display_nation(vassal_name)
            if ctx.world.actions_remaining < 2:
                from backend.game_logic.vassal import (
                    rebellion_popup_for_dialogue,
                )
                _refusal = (f"Not enough actions. Showing the flag in {_court} "
                            f"costs 2 actions, you have {int(ctx.world.actions_remaining)}.")
                # WO-32 (SR-2c): the sibling arm — a refused Garrison kept
                # the popup slot and the rail row but popped the dialogue,
                # which is what kills the decision.
                ctx.world.vassal_rebellion_imminent_popup = rebellion_popup_for_dialogue(
                    ctx.world, ctx.dialogue, refusal=_refusal)
                return {"success": False, "message": _refusal,
                        "vassal_rebellion_retained": True}
            # ACH-1: the two actions through the one charge, so the reply
            # can say what they cost.
            _flag_spent = ctx.world.spend_actions("garrison_vassal_rebellion", 2)["action_cost"]
            vassal_state = ctx.world.vassals.get(vassal_name, {})
            old_loyalty = vassal_state.get("loyalty", 0)
            vassal_state["loyalty"] = min(100, old_loyalty + 10)
            ctx.world.dialogue_manager.pop()
            ctx.world.vassal_rebellion_imminent_popup = None
            from backend.game_logic.vassal import dismiss_rebellion_row
            dismiss_rebellion_row(ctx.world, vassal_name)
            _capital = str(ctx.world.get_nation_capital(vassal_name) or "their capital")
            if lord_garrison_present(ctx.world, ctx.world.player_nation, _capital):
                _tail = (f"No corps moves — ours already stands in {_capital}, "
                         f"worth +2 a turn.")
            else:
                _tail = (f"No corps moves — station one in {_capital} for a "
                         f"standing +2 a turn.")
            return {
                "success": True,
                "message": (
                    f"The flag is shown in {_court}: its loyalty "
                    f"{int(old_loyalty)} → {int(vassal_state['loyalty'])} "
                    f"(2 actions spent). {_tail}"
                ),
                "action_info": ctx.world.get_action_info(_flag_spent),
            }

        elif ctx.action == "accept_vassal_rebellion":
            ctx.world.dialogue_manager.pop()
            ctx.world.vassal_rebellion_imminent_popup = None
            context = ctx.dialogue.get("context", {})
            vassal_name = context.get("vassal_name", "")
            # WO-32 (SR-2c): this vassal's row, not every rebellion row.
            from backend.game_logic.vassal import dismiss_rebellion_row
            dismiss_rebellion_row(ctx.world, vassal_name)
            return {
                "success": True,
                "message": (
                    f"You accept the risk. If {vassal_name}'s loyalty reaches zero, "
                    f"rebellion will follow."
                ),
            }
        else:
            return _NEXT_STAGE

    def _choice_alliance_paradox(self, ctx: DialogueChoiceContext):
        """Stage 9 of `_process_dialogue_choice`: The alliance paradox: honour
        the defender or break with him (R12); an unknown action is refused."""
        # ═══════════════════════════════════════════════════════
        # R12: ALLIANCE PARADOX HANDLERS
        # ═══════════════════════════════════════════════════════
        if ctx.action == "honor_defender":
            terms = ctx.selected.get("terms", {})
            attacker_nation = terms.get("attacker", "")
            defender_nation = terms.get("defender", "")
            if not attacker_nation or not defender_nation:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "Error: paradox data missing."}
            from backend.game_logic.diplomacy import (
                declare_war as _paradox_declare_war,
                _allocate_episode_id as _paradox_episode_id,
            )
            paradox_episode = (
                ctx.dialogue.get("origin_episode_id")
                or (ctx.dialogue.get("honor_defender_preview") or {}).get("episode_id")
                or (ctx.dialogue.get("breach_preview") or {}).get("episode_id")
            )
            if not paradox_episode:
                paradox_episode = _paradox_episode_id(ctx.world)
            honor_preview = dict(ctx.dialogue.get("honor_defender_preview") or {})
            # Honor alliance with defender: declare war on attacker
            war_result = _paradox_declare_war(
                ctx.world,
                ctx.world.player_nation,
                attacker_nation,
                origin_episode_id=paradox_episode,
            )
            if war_result.get("success"):
                ctx.world.log_event({
                    "type": "commitment_paradox_resolved",
                    "episode_id": paradox_episode,
                    "chosen_nation": defender_nation,
                    "spurned_nation": attacker_nation,
                    "resolution_action": "honor_defender",
                    "paradox_attacker": attacker_nation,
                    "paradox_defender": defender_nation,
                    "fallout_preview": honor_preview,
                    "reliability_before": honor_preview.get("reliability_before"),
                    "reliability_after": honor_preview.get("reliability_after"),
                    "applied_reliability_delta": honor_preview.get("applied_reliability_delta", 0),
                })
            ctx.world.dialogue_manager.pop()
            ctx.world.commitment_paradox_popup = None
            # Dismiss stale alliance cascade notification
            from backend.notifications import ALLIANCE_CASCADE_WAR
            ctx.world.notifications.dismiss_by_type(ALLIANCE_CASCADE_WAR)
            msg = (
                f"{get_player_nation(ctx.world)} honors its alliance with {defender_nation} and declares war on {attacker_nation}!"
            )
            if war_result.get("message"):
                msg += f" {war_result['message']}"
            return {"success": True, "message": msg}

        elif ctx.action == "break_defender_alliance":
            terms = ctx.selected.get("terms", {})
            attacker_nation = terms.get("attacker", "")
            defender_nation = terms.get("defender", "")
            if not attacker_nation or not defender_nation:
                ctx.world.dialogue_manager.pop()
                return {"success": False, "message": "Error: paradox data missing."}
            from backend.game_logic.diplomacy import (
                execute_downgrade as _paradox_downgrade,
                get_treaty_breach_preview as _get_treaty_breach_preview,
                _record_treaty_breach as _record_treaty_breach,
                _allocate_episode_id as _paradox_episode_id,
            )
            # Break alliance with defender: downgrade step by step to PEACE
            player = ctx.world.player_nation
            diplo_key = ctx.world._make_diplo_key(player, defender_nation)
            treaty_snapshot = getattr(ctx.world, 'active_treaties', {}).get(diplo_key)
            paradox_episode = (
                ctx.dialogue.get("origin_episode_id")
                or (ctx.dialogue.get("break_defender_preview") or {}).get("episode_id")
                or (ctx.dialogue.get("breach_preview") or {}).get("episode_id")
            )
            if not paradox_episode:
                paradox_episode = _paradox_episode_id(ctx.world)
            breach_preview = dict(
                ctx.dialogue.get("break_defender_preview")
                or ctx.dialogue.get("breach_preview")
                or {}
            ) or None
            if treaty_snapshot or ctx.world.get_diplomatic_state(player, defender_nation) in (
                "ALLIANCE", "DEFENSIVE_ALLIANCE", "NON_AGGRESSION", "OPEN_BORDERS"
            ):
                if not breach_preview:
                    breach_preview = _get_treaty_breach_preview(
                        ctx.world,
                        player,
                        defender_nation,
                        treaty=treaty_snapshot,
                        end_reason_action="paradox_choice",
                        fault_nation=player,
                        episode_id=paradox_episode,
                    )
            current = ctx.world.diplomatic_states.get(diplo_key, "PEACE")
            while current in ("ALLIANCE", "DEFENSIVE_ALLIANCE", "NON_AGGRESSION", "OPEN_BORDERS"):
                dg_result = _paradox_downgrade(ctx.world, player, defender_nation)
                if not dg_result.get("success"):
                    break
                current = dg_result.get("new_state", "PEACE")
            # Also remove active treaty
            active_treaties = getattr(ctx.world, 'active_treaties', {})
            active_treaties.pop(diplo_key, None)
            # GE-1 verification round: the paradox's forced repudiation ends
            # what the pair signed, as a manual `break treaty` does.
            from backend.game_logic.game_end import break_signed_titles
            break_signed_titles(ctx.world, player, defender_nation)
            if breach_preview:
                _record_treaty_breach(
                    ctx.world,
                    breach_preview,
                    new_state=current,
                    trigger_context={
                        "paradox_attacker": attacker_nation,
                        "paradox_defender": defender_nation,
                        "player_choice": "break_defender_alliance",
                        "episode_id": paradox_episode,
                    },
                )
            ctx.world.log_event({
                "type": "commitment_paradox_resolved",
                "episode_id": paradox_episode,
                "chosen_nation": attacker_nation,
                "spurned_nation": defender_nation,
                "resolution_action": "break_defender_alliance",
                "paradox_attacker": attacker_nation,
                "paradox_defender": defender_nation,
                "fallout_preview": dict(breach_preview or {}),
                "reliability_before": (breach_preview or {}).get("reliability_before"),
                "reliability_after": (breach_preview or {}).get("reliability_after"),
                "applied_reliability_delta": (breach_preview or {}).get("applied_reliability_delta", 0),
            })
            ctx.world.dialogue_manager.pop()
            ctx.world.commitment_paradox_popup = None
            # Dismiss stale alliance cascade notification
            from backend.notifications import ALLIANCE_CASCADE_WAR
            ctx.world.notifications.dismiss_by_type(ALLIANCE_CASCADE_WAR)
            return {
                "success": True,
                "message": (
                    f"{get_player_nation(ctx.world)} abandons its alliance with {defender_nation}. "
                    f"We side with {attacker_nation} in this conflict."
                ),
            }

        else:
            ctx.world.dialogue_manager.pop()
            return {"success": False, "message": f"Unknown dialogue action: {ctx.action}"}

    # ═══════════════════════════════════════════════════════════
    # CONVERSATIONAL TERMS GUIDANCE HELPERS
    # ═══════════════════════════════════════════════════════════

    @staticmethod
    def _copy_guidance_context(dialogue: dict) -> dict:
        """Deep-copy guidance context so list mutations don't leak to old dialogues."""
        import copy
        ctx = dialogue.get("context", {})
        return copy.deepcopy(ctx)

    # ── S14E-19: "Adjust terms" for a France that is not behind ─────────

    def _adjust_terms_demands_road(self, ctx: DialogueChoiceContext, road: dict) -> dict:
        """S14E-19 (Pre-Deploy S14f part 2, October 25, 2026): a peace France is
        dictating is adjusted at the TABLE — the settlement's guided Add
        demand — over the court alone, as the counsel's own "Open Settlement
        with Austria alone" opens it. The ultimatum wizard is not the road
        (an ultimatum is refused in a war). The road is read again here, at
        the click: a stale or forged "Adjust terms" is refused with the
        button's own words and the peace preview stands. The preview the table
        replaces leaves the desk only once the table is open — a refused
        staging changes nothing."""
        if not road.get("available"):
            return {"success": False,
                    "message": ("'Adjust terms' is not open, Sire — "
                                f"{road.get('reason') or 'that road is closed'}")}
        world = ctx.world
        previous = ctx.dialogue if isinstance(ctx.dialogue, dict) else {}
        result = self._execute_propose_common_peace(
            {"target_nation": ctx.target_nation, "war_id": road.get("war_id") or "",
             "covered_enemy_participants": [ctx.target_nation]},
            {"world": world})
        if isinstance(result, dict) and result.get("success"):
            world.dialogue_manager.remove_matching(
                lambda d: d is previous or (
                    previous.get("dialogue_id") is not None
                    and d.get("type") == previous.get("type")
                    and d.get("dialogue_id") == previous.get("dialogue_id")))
        return result

    # ── S14E-3: the wizards' way out and way back ───────────────────────

    @staticmethod
    def _wizard_snapshot(step: dict) -> dict:
        """A served wizard step as it stood on the desk — text, options and
        the context it carried — kept so Back can put it there again. It
        keeps no identity of its own (the restored step is given a fresh
        one, like any step the wizard serves) and no stack (the stack is the
        list these snapshots are kept in; nesting them would grow without
        bound)."""
        snap = copy.deepcopy(step)
        snap.pop("dialogue_id", None)
        snap_context = snap.get("context")
        if isinstance(snap_context, dict):
            snap_context.pop("back_stack", None)
        return snap

    def _finish_wizard_step(self, ctx: DialogueChoiceContext, result):
        """S14E-3: every wizard step an answer serves leaves the executor with
        a way OUT ("Never mind", action `reconsider`, the member of the
        client's `_SAFE_EXIT_ACTIONS` that Esc and the drawn X ride on) and,
        from the second step on, a way BACK ("Back", action `step_back`).

        The way back is the stack of the steps already served, kept in the
        served step's own context as `back_stack` (oldest first). An answer
        pushes the step it was given on; a re-served step with a new figure
        ("Offer more") does not — Back leaves the step, not the figure; the
        entry and "Start over" clear the stack. Both options are APPENDED, so
        no answer's number moves. Nothing here reads or writes the world: the
        terms the wizard gathers live only in the dialogue's context, which is
        why `reconsider` (the dialogue popped) leaves nothing staged."""
        if not isinstance(result, dict) or ctx.action == _WIZARD_BACK_ACTION:
            return result            # a restored step is finished already
        step = result.get("diplomatic_dialogue")
        if not isinstance(step, dict) or step.get("type") not in _WIZARD_DIALOGUE_TYPES:
            return result
        answered = ctx.dialogue if isinstance(ctx.dialogue, dict) else {}
        if step is answered:
            return result            # nothing new was served
        context = step.get("context")
        if not isinstance(context, dict):
            context = {}
            step["context"] = context
        stack: list = []
        if (ctx.action not in _WIZARD_RESET_ACTIONS
                and answered.get("type") in _WIZARD_DIALOGUE_TYPES):
            answered_context = answered.get("context")
            answered_context = answered_context if isinstance(answered_context, dict) else {}
            stack = list(answered_context.get("back_stack") or [])
            if ctx.action not in _WIZARD_SAME_STEP_ACTIONS:
                stack.append(self._wizard_snapshot(answered))
        context["back_stack"] = stack
        options = step.get("options")
        if isinstance(options, list):
            offered = {o.get("action") for o in options if isinstance(o, dict)}
            if stack and _WIZARD_BACK_ACTION not in offered:
                options.append({
                    "label": "Back",
                    "description": "Return to the last step. The answer given there is undone.",
                    "action": _WIZARD_BACK_ACTION,
                })
            if _WIZARD_EXIT_ACTION not in offered:
                options.append({
                    "label": "Never mind",
                    "description": _WIZARD_EXIT_DESCRIPTIONS.get(
                        step.get("type"), _WIZARD_EXIT_DESCRIPTIONS["terms_guidance"]),
                    "action": _WIZARD_EXIT_ACTION,
                })
        return result

    def _wizard_step_back(self, ctx: DialogueChoiceContext) -> dict:
        """S14E-3: put the step the last answer was given on back on the desk,
        exactly as it was served, with the answer undone (the gathered terms
        are the snapshot's own). Nothing is charged: no wizard step ever
        charged anything. A Back asked of a step with no earlier one — only a
        forged answer can ask it — is refused and the step stands."""
        dialogue = ctx.dialogue if isinstance(ctx.dialogue, dict) else {}
        context = dialogue.get("context")
        context = context if isinstance(context, dict) else {}
        stack = list(context.get("back_stack") or [])
        if dialogue.get("type") not in _WIZARD_DIALOGUE_TYPES or not stack:
            return {"success": False,
                    "message": "There is no earlier step to return to, Sire."}
        earlier = copy.deepcopy(stack.pop())
        earlier_context = earlier.get("context")
        if not isinstance(earlier_context, dict):
            earlier_context = {}
            earlier["context"] = earlier_context
        earlier_context["back_stack"] = stack
        earlier.pop("dialogue_id", None)
        ctx.world.dialogue_manager.replace(earlier)
        return {
            "success": True,
            "message": str(earlier.get("talleyrand_text") or earlier.get("prompt") or ""),
            "diplomatic_dialogue": earlier,
        }

    def _build_gold_step(self, context: dict, world, dialogue: dict,
                         intro: str = "", rebuild: bool = False) -> dict:
        """Build the gold offering dialogue step."""
        from backend.game_logic.diplomacy import get_war_score_for

        target_nation = context.get("target_nation", "")
        if not rebuild:
            diplo_key = world._make_diplo_key(world.player_nation, target_nation)
            relation = world.nation_relations.get(diplo_key, 0)
            war_score = get_war_score_for(world, world.player_nation, target_nation)
            gold = int(max(25, min(200, max(abs(war_score) * 3, abs(relation)))))
            context["gold_amount"] = gold
        gold = int(context.get("gold_amount", 50))

        text = f"{intro}I suggest offering {int(gold)} gold per turn."
        new_dialogue = {
            "type": "terms_guidance",
            "target_nation": target_nation,
            "talleyrand_text": text,
            "options": [
                {"label": f"Offer {int(gold)} gold", "description": "Add this gold to the offer.",
                 "action": "offer_gold"},
                {"label": "Offer more", "description": "Increase the gold amount.",
                 "action": "more_gold"},
                {"label": "Offer less", "description": "Decrease the gold amount.",
                 "action": "less_gold"},
                {"label": "Skip gold", "description": "Move on without offering gold.",
                 "action": "skip_gold"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": False,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ap_step(self, context: dict, world, dialogue: dict) -> dict:
        """Build the AP offering dialogue step."""
        target_nation = context.get("target_nation", "")
        new_dialogue = {
            "type": "terms_guidance",
            "target_nation": target_nation,
            "talleyrand_text": (
                "Offering one of your actions is extraordinary — an entire extra action for them each turn. "
                "Worth 18 acceptance points, more than ceding a province."
            ),
            "options": [
                {"label": "Offer the action", "description": "Add 1 of your actions each turn to the offer.",
                 "action": "offer_ap"},
                {"label": "Too costly", "description": "Leave the action out and finish.",
                 "action": "skip_ap"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": False,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_confirm_step(self, context: dict, world, dialogue: dict) -> dict:
        """Assemble final terms and show confirmation."""
        from backend.game_logic.diplomatic_dialogue import _enrich_proposal_summary

        target_nation = context.get("target_nation", "")
        proposal_type = context.get("proposal_type", "peace")
        sweeteners = context.get("approved_sweeteners", [])

        # Build terms dict for acceptance calculation
        terms = {
            "type": proposal_type,
            "proposal_type": proposal_type,
            "proposer_nation": world.player_nation,
            "target_nation": target_nation,
            "sweeteners": sweeteners,
            "demands": [],
            "clauses": [],
        }
        # Include open borders for peace if relation allows
        diplo_key = world._make_diplo_key(world.player_nation, target_nation)
        relation = world.nation_relations.get(diplo_key, 0)
        if proposal_type == "peace" and relation > -20:
            terms["clauses"].append("open_borders")

        # Build summary text
        parts = []
        for s in sweeteners:
            stype = s.get("type", "")
            if stype == "territory_cede":
                regions = s.get("regions", [])
                parts.append(f"Cede {', '.join(regions)}")
            elif stype == "gold_per_turn":
                parts.append(f"Offer {int(s.get('value', 0))} gold/turn")
            elif stype == "ap_per_turn":
                parts.append(f"Offer {_plural(int(s.get('value', 0)), 'action')} a turn")
        summary = "; ".join(parts) if parts else "No concessions"

        new_dialogue = {
            "type": "terms_guidance",
            "target_nation": target_nation,
            "talleyrand_text": f"Here are the assembled terms: {summary}.",
            "options": [
                {"label": "Send", "description": "Dispatch this proposal.",
                 "action": "execute_proposal",
                 "terms": terms},
                {"label": "Start over", "description": "Rebuild the offer from scratch.",
                 "action": "adjust_terms"},
                {"label": "Reconsider", "description": "Dismiss and think it over.",
                 "action": "reconsider"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": False,
        }
        new_dialogue = _enrich_proposal_summary(new_dialogue, target_nation, proposal_type, world)
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    # ═══════════════════════════════════════════════════════════
    # ULTIMATUM DEMAND WIZARD (PL-15 + PL-18)
    # ═══════════════════════════════════════════════════════════

    def _enter_ultimatum_wizard(self, dialogue: dict, world) -> dict:
        """Entry point for ultimatum demand wizard. Computes context and starts gold step."""
        import copy
        context = copy.deepcopy(dialogue.get("context", {}))
        context["target_nation"] = dialogue.get("target_nation", "")
        context["approved_demands"] = []
        context["demanded_manpower_types"] = []
        context["territory_demanded"] = 0
        context["candidate_index"] = 0
        # Carry forward splash/threat previews
        context["splash_damage_preview"] = dialogue.get("splash_damage_preview", [])
        context["threat_increase_preview"] = dialogue.get("threat_increase_preview", "")

        target_nation = context["target_nation"]
        player = world.player_nation
        regions = getattr(world, 'regions', {})

        # Compute target income for gold step
        target_income = 0
        for rname in world.get_nation_regions(target_nation):
            region = regions.get(rname)
            if region:
                target_income += getattr(region, 'income_value', 0)
        target_gold = getattr(world, 'nation_gold', {}).get(target_nation, 0)

        # Compute military strengths for territory/manpower gating
        marshals = getattr(world, 'marshals', {})
        player_strength = sum(m.strength for m in marshals.values()
                              if m.nation == player and m.strength > 0)
        target_strength = sum(m.strength for m in marshals.values()
                              if m.nation == target_nation and m.strength > 0)
        context["player_strength"] = int(player_strength)
        context["target_strength"] = int(target_strength)

        if target_income > 0:
            context["gold_amount"] = min(300, max(50, int(target_income * 0.5)))
            context["gold_mode"] = "per_turn"
        elif target_gold > 0:
            context["gold_amount"] = min(500, max(50, int(target_gold * 0.3)))
            context["gold_mode"] = "lump"
        else:
            # No gold available — skip to territory
            context["gold_amount"] = 0
            context["gold_mode"] = "lump"
            return self._build_ultimatum_territory_step(context, world, dialogue)

        return self._build_ultimatum_gold_step(context, world, dialogue)

    def _build_ultimatum_gold_step(self, context: dict, world, dialogue: dict,
                                    rebuild: bool = False) -> dict:
        """Build the gold demand dialogue step."""
        target_nation = context.get("target_nation", "")
        gold = int(context.get("gold_amount", 50))
        gold_mode = context.get("gold_mode", "per_turn")
        label_suffix = "gold/turn" if gold_mode == "per_turn" else "gold (immediate)"

        text = f"How much gold shall we demand from {_court_named(world, target_nation)}, Sire? I suggest {int(gold)} {label_suffix}."
        context["guidance_state"] = "ultimatum_gold"

        new_dialogue = {
            "type": "ultimatum_demand_wizard",
            "target_nation": target_nation,
            "talleyrand_text": text,
            "options": [
                {"label": f"Demand {int(gold)} {label_suffix}", "description": "Accept this amount.",
                 "action": "ultimatum_demand_gold"},
                {"label": "Demand more", "description": "Increase the gold demand.",
                 "action": "ultimatum_more_gold"},
                {"label": "Demand less", "description": "Decrease the gold demand.",
                 "action": "ultimatum_less_gold"},
                {"label": "Skip gold", "description": "Move on without demanding gold.",
                 "action": "ultimatum_skip_gold"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": True,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ultimatum_territory_step(self, context: dict, world, dialogue: dict) -> dict:
        """Check military superiority and offer territory demands."""
        from backend.game_logic.diplomatic_templates import rank_ultimatum_territory_candidates

        target_nation = context.get("target_nation", "")
        player = world.player_nation
        player_strength = context.get("player_strength", 0)
        target_strength = context.get("target_strength", 0)

        if target_strength > 0 and player_strength <= target_strength * 1.2:
            # No military superiority — skip to manpower
            return self._build_ultimatum_manpower_step(context, world, dialogue)

        ranked = rank_ultimatum_territory_candidates(world, player, target_nation)
        if not ranked:
            return self._build_ultimatum_manpower_step(context, world, dialogue)

        context["ranked_candidates"] = ranked
        context["candidate_index"] = 0
        context["territory_demanded"] = 0
        # Max regions: 1 if <2.0x superiority, 2 if >=2.0x
        if target_strength > 0:
            context["max_territory"] = 2 if player_strength >= target_strength * 2.0 else 1
        else:
            context["max_territory"] = 2
        context["guidance_state"] = "ultimatum_territory"

        new_dialogue = {
            "type": "ultimatum_demand_wizard",
            "target_nation": target_nation,
            "talleyrand_text": (f"Our military superiority permits territorial demands, Sire. "
                                f"I have identified {_plural(len(ranked), 'region')} we could claim."),
            "options": [
                {"label": "Yes, demand territory", "description": "Let me show you the candidates.",
                 "action": "ultimatum_territory_yes"},
                {"label": "Skip territory", "description": "Move on to manpower demands.",
                 "action": "ultimatum_skip_territory"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": True,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ultimatum_region_pick(self, context: dict, world, dialogue: dict) -> dict:
        """Show one territory candidate for demand selection."""
        target_nation = context.get("target_nation", "")
        ranked = context.get("ranked_candidates", [])
        idx = context.get("candidate_index", 0)

        if idx >= len(ranked):
            return self._build_ultimatum_manpower_step(context, world, dialogue)

        region_name, reason = ranked[idx]
        context["guidance_state"] = "ultimatum_region_pick"

        new_dialogue = {
            "type": "ultimatum_demand_wizard",
            "target_nation": target_nation,
            "talleyrand_text": f"I suggest demanding {region_name} — {reason}",
            "options": [
                {"label": f"Demand {region_name}", "description": f"Add {region_name} to our demands.",
                 "action": "ultimatum_demand_region"},
                {"label": "Not this one", "description": "Show me the next candidate.",
                 "action": "ultimatum_skip_region"},
                {"label": "Enough territory", "description": "Move on to manpower demands.",
                 "action": "ultimatum_enough_territory"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": True,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ultimatum_manpower_step(self, context: dict, world, dialogue: dict) -> dict:
        """Check troop advantage and offer manpower type selection."""
        target_nation = context.get("target_nation", "")
        player_strength = context.get("player_strength", 0)
        target_strength = context.get("target_strength", 0)
        troop_advantage = player_strength - target_strength

        if troop_advantage <= 5000:
            return self._build_ultimatum_confirm_step(context, world, dialogue)

        # Find eligible manpower types
        target_pools = world.manpower_pools.get(target_nation, {})
        demanded = context.get("demanded_manpower_types", [])
        eligible = []
        for utype in ("infantry", "cavalry", "artillery"):
            if utype not in demanded and target_pools.get(utype, 0) >= 300:
                eligible.append((utype, target_pools.get(utype, 0)))

        if not eligible:
            return self._build_ultimatum_confirm_step(context, world, dialogue)

        context["guidance_state"] = "ultimatum_manpower_type"
        options = []
        for utype, pool in eligible:
            options.append({
                "label": f"Demand {utype} (pool: {int(pool)})",
                "description": f"Conscript {utype} from {_court_named(world, target_nation)}.",
                "action": "ultimatum_pick_manpower_type",
                "terms": {"unit_type": utype},
            })
        options.append({
            "label": "Skip manpower", "description": "Move on to confirm.",
            "action": "ultimatum_skip_manpower",
        })

        new_dialogue = {
            "type": "ultimatum_demand_wizard",
            "target_nation": target_nation,
            "talleyrand_text": "Our troop advantage warrants conscription demands, Sire. What type of manpower shall we demand?",
            "options": options,
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": True,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ultimatum_manpower_amount_step(self, context: dict, world, dialogue: dict,
                                               rebuild: bool = False) -> dict:
        """Build the manpower amount picker for the selected type."""
        target_nation = context.get("target_nation", "")
        unit_type = context.get("current_manpower_type", "infantry")
        target_pool = world.manpower_pools.get(target_nation, {}).get(unit_type, 0)

        if not rebuild:
            troop_advantage = context.get("player_strength", 0) - context.get("target_strength", 0)
            suggested = min(int(target_pool), min(5000, max(300, int(troop_advantage * 0.1))))
            context["manpower_amount"] = suggested

        amount = int(context.get("manpower_amount", 500))
        context["guidance_state"] = "ultimatum_manpower_amount"

        new_dialogue = {
            "type": "ultimatum_demand_wizard",
            "target_nation": target_nation,
            "talleyrand_text": f"How many {unit_type} shall we demand? I suggest {int(amount)} (pool: {int(target_pool)}).",
            "options": [
                {"label": f"Demand {int(amount)} {unit_type}", "description": "Accept this amount.",
                 "action": "ultimatum_demand_manpower"},
                {"label": "Demand more", "description": "Increase the amount.",
                 "action": "ultimatum_more_manpower"},
                {"label": "Demand less", "description": "Decrease the amount.",
                 "action": "ultimatum_less_manpower"},
                {"label": "Skip this type", "description": "Don't demand this type.",
                 "action": "ultimatum_skip_manpower"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": True,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ultimatum_manpower_another(self, context: dict, world, dialogue: dict) -> dict:
        """After demanding one type, check if more types are available."""
        target_nation = context.get("target_nation", "")
        target_pools = world.manpower_pools.get(target_nation, {})
        demanded = context.get("demanded_manpower_types", [])
        eligible = [utype for utype in ("infantry", "cavalry", "artillery")
                    if utype not in demanded and target_pools.get(utype, 0) >= 300]

        if not eligible:
            return self._build_ultimatum_confirm_step(context, world, dialogue)

        new_dialogue = {
            "type": "ultimatum_demand_wizard",
            "target_nation": target_nation,
            "talleyrand_text": f"Demand another type of manpower, Sire? ({', '.join(eligible)} available)",
            "options": [
                {"label": "Yes, demand more", "description": "Choose another manpower type.",
                 "action": "ultimatum_another_type"},
                {"label": "No, that's enough", "description": "Move on to confirm.",
                 "action": "ultimatum_done_manpower"},
            ],
            "context": context,
            "turn_created": int(world.current_turn),
            "blocking": True,
        }
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["talleyrand_text"],
            "diplomatic_dialogue": new_dialogue,
        }

    def _build_ultimatum_confirm_step(self, context: dict, world, dialogue: dict) -> dict:
        """Assemble final demands and show confirmation with acceptance estimate."""
        from backend.game_logic.diplomatic_dialogue import _enrich_ultimatum_dialogue

        target_nation = context.get("target_nation", "")
        demands = list(context.get("approved_demands", []))

        # Empty demands guard — inject floor demand
        if not demands:
            demands.append({"type": "gold_lump", "value": 100})

        terms = {
            "demands": demands,
            "sweeteners": [],
            "clauses": [],
            "type": "ultimatum_demand",
        }

        context["guidance_state"] = "ultimatum_confirm"

        new_dialogue = {
            "type": "ultimatum_confirm",
            "target_nation": target_nation,
            "turn_created": int(world.current_turn),
            "prompt": "Here are the assembled demands, Sire. Shall we deliver this ultimatum?",
            "options": [
                {"label": "Deliver Ultimatum", "action": "execute_ultimatum", "terms": terms},
                {"label": "Start Over", "action": "ultimatum_start_over"},
                {"label": "Reconsider", "action": "reconsider"},
            ],
            "terms": terms,
            "splash_damage_preview": context.get("splash_damage_preview", []),
            "threat_increase_preview": context.get("threat_increase_preview", ""),
            "context": context,
        }
        new_dialogue = _enrich_ultimatum_dialogue(new_dialogue, target_nation, world)
        world.dialogue_manager.replace(new_dialogue)
        return {
            "success": True,
            "message": new_dialogue["prompt"],
            "diplomatic_dialogue": new_dialogue,
        }

    # ═══════════════════════════════════════════════════════════
    # AI PROPOSAL RESPONSE HANDLERS (Phase 8 Session 4)
    # ═══════════════════════════════════════════════════════════

    def _petition_stands(self, dialogue: Dict, reason: str, world,
                         vassal: str, lord: str, petition: Dict) -> Dict:
        """IQ-7 review R2: a Grant the lord cannot pay for is REFUSED without
        consuming the petition. The dialogue is not popped, the rail notice
        is not dismissed, nothing is charged; the response re-carries the
        question (slice-6 rule: a response that carries a question never
        carries a popped popup) with the re-priced popup payload, so the
        client re-mounts it with Grant honestly disabled. Only Refuse or
        the lapse can end the petition now — the price quoted for both
        still applies."""
        from backend.game_logic.mailbox_payloads import (
            refresh_client_petition_dialogue,
        )
        from backend.game_logic.vassal import PETITION_DP_COST
        reason = str(reason or "").strip().rstrip(".")
        if "stands until" in reason:
            message = reason + "."
        else:
            from backend.display_names import with_definite_article
            from backend.game_logic.formations import formed_display_name
            lord_display = with_definite_article(
                formed_display_name(world, lord), capitalize=True)
            if not reason:
                reason = f"{lord_display} cannot spare the diplomatic point"
            message = (f"{reason} — the petition stands until the turn ends; "
                       f"keep {int(PETITION_DP_COST)} DP to grant it, or "
                       f"refuse it.")
        popup = refresh_client_petition_dialogue(world, dialogue)
        result = {
            "success": False,
            "message": message,
            "decision_reason": "stands",
            "petition_stands": True,
            "diplomatic_dialogue": dialogue,
            "awaiting_diplomatic_response": True,
        }
        if isinstance(popup, dict) and popup:
            result["incoming_proposal"] = popup
        return result

    def _answer_province_letter(self, dialogue: Dict, world, *, give: bool) -> Dict:
        """OCT27-D9 (S14i): the court's province letter answered — the
        outcome is `ai_diplomacy.answer_province_return`'s, its words on the
        result popup (the PL-14 rule)."""
        from backend.display_names import proposal_display_name
        from backend.game_logic.ai_diplomacy import (
            PROVINCE_RETURN_TYPE, _province_return_region, answer_province_return,
        )
        context = dialogue.get("context") or {}
        terms = context.get("proposal") or {}
        court = str(terms.get("proposer_nation") or context.get("source_nation") or "")
        outcome = answer_province_return(world, court, _province_return_region(terms), give=give)
        world.dialogue_manager.pop()
        dismiss_letter_notices(world)
        world.proposal_result_popup = {
            "target_nation": court,
            "proposal_type": proposal_display_name(PROVINCE_RETURN_TYPE),
            "outcome": outcome["popup"],
            "message": outcome["message"],
            "feedback": "",
        }
        return {"success": bool(outcome.get("success", True)),
                "message": outcome["message"],
                "decision_reason": outcome["verdict"],
                "suppress_proposal_result_popup": True}

    def _handle_accept_ai_proposal(self, dialogue: Dict, world) -> Dict:
        """Accept an incoming AI proposal. Executes the state transition."""
        # S14c (docs/EVENTS_SPEC.md §3.4 seam 3): a moment letter has no
        # court — answered on its own road, before the court guard below
        # would pop it as "proposal data missing".
        from backend.game_logic import moments
        if moments.is_moment_letter(dialogue):
            return moments.answer(world, dialogue, moments.ANSWER_ACCEPT)
        from backend.game_logic.ai_diplomacy import check_alliance_conflict

        context = dialogue.get("context", {})
        terms = context.get("proposal", {})
        source_nation = context.get("source_nation", "")

        if not source_nation or not terms:
            world.dialogue_manager.pop()
            return {"success": False, "message": "Error: proposal data missing."}

        # Aug 30, 2026 review: a queued letter outlives the court that sent
        # it. Nothing sweeps the dialogue when a nation is eliminated, so a
        # letter delivered at turn start could still be ACCEPTED after the
        # player stormed its last province in the same turn — ratifying a
        # permanent treaty with a state that no longer exists (and, for a
        # gift, paying its gold out of a dead treasury). The ledger then
        # carries a treaty nobody can ever break, honour or answer.
        dead = _court_is_gone(world, source_nation)
        if dead:
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            from backend.display_names import display_nation
            return {
                "success": False,
                "message": (
                    f"There is no longer a court at {display_nation(source_nation)} "
                    f"to receive that answer, Sire — the state has ceased to "
                    f"exist since the letter was written."
                ),
            }

        proposal_type = terms.get("type", "")

        # DDB-2: Join an ally's call to arms — the cascade's honored path,
        # France's own choice. No dialogue survives; the outcome is a result
        # popup (the PL-14 rule).
        from backend.game_logic.call_to_arms import CALL_TO_ARMS_TYPE, join_call
        if proposal_type == CALL_TO_ARMS_TYPE:
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            from backend.display_names import proposal_display_name
            outcome = join_call(world, terms)
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": proposal_display_name(CALL_TO_ARMS_TYPE),
                "outcome": "ACCEPT" if outcome.get("joined") else "WITHDRAWN",
                "message": outcome["message"],
                "feedback": "",
            }
            return {"success": True, "message": outcome["message"],
                    "decision_reason": outcome.get("status", ""),
                    "suppress_proposal_result_popup": True}

        # AI-4b (§4.2b, the broker row): accepting a BROKER ask convenes
        # the congress instead of ratifying a treaty — France ends someone
        # else's war, for standing with both courts. No dialogue survives;
        # the outcome arrives as a result popup (the PL-14 rule).
        if proposal_type == "broker_peace":
            world.dialogue_manager.pop()
            # Review fix [r3 LOW]: clear the envoy chip like the sibling
            # accept/reject handlers — else it lingers until clear_stale.
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            war_id = str(terms.get("war_id") or "")
            war = (getattr(world, "war_instances", {}) or {}).get(war_id)
            from backend.display_names import proposal_display_name
            if not isinstance(war, dict) or war.get("ended_turn") is not None:
                message = ("The war has already ended, Sire — there is "
                           "nothing left to broker.")
                world.proposal_result_popup = {
                    "target_nation": source_nation,
                    "proposal_type": proposal_display_name("broker_peace"),
                    "outcome": "REJECT",
                    "message": message,
                    "feedback": "The congress found the table empty.",
                }
                return {"success": True, "message": message}
            from backend.game_logic.settlement_third_party import (
                attempt_third_party_settlement,
            )
            event = attempt_third_party_settlement(
                world, war_id, war, force=True,
                broker=world.player_nation,
            )
            if event is None:
                message = ("The congress convenes under French auspices, "
                           "but the courts will not sign, Sire. Their war "
                           "goes on.")
                outcome = "REJECT"
                feedback = "Neither belligerent is ready to yield."
            else:
                message = str(event.get("message", "Peace is concluded."))
                outcome = "ACCEPT"
                feedback = str(event.get("consequence", ""))
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": proposal_display_name("broker_peace"),
                "outcome": outcome,
                "message": message,
                "feedback": feedback,
            }
            return {"success": True, "message": message}

        # AI-5 (§4.5, the vassalage on-ramp): accepting a minor's OFFERED
        # crown creates the vassal through the same treaty seam the
        # player's own `make_vassal` uses — voluntary submission seeds
        # loyalty 80 (60 + generosity 2×10; it CHOSE this). No dialogue
        # survives; the outcome is a result popup (the PL-14 rule).
        if proposal_type == "offer_vassalage":
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            from backend.display_names import proposal_display_name
            from backend.game_logic.vassal import create_vassal_treaty
            outcome = create_vassal_treaty(
                world, world.player_nation, source_nation,
                generosity_bonus=2)
            if outcome.get("success"):
                message = (f"{source_nation} kneels, Sire — its crown "
                           f"now answers to Paris.")
                result_outcome = "ACCEPT"
                feedback = str(outcome.get("message", ""))
                # OCT27-D12(c): the on-ramp assimilates as `make_vassal` does.
                from backend.game_logic.vassal import (
                    assimilate_vassal_marshals, onramp_assimilates,
                )
                if onramp_assimilates():
                    _assimilated = assimilate_vassal_marshals(world, source_nation)
                    if _assimilated:
                        from backend.display_names import humanize_entity_name
                        feedback = (f"{feedback} Marshals assimilated: "
                                    f"{', '.join(humanize_entity_name(n) for n in _assimilated)}."
                                    ).strip()
            else:
                message = (f"The submission could not be sealed, Sire. "
                           f"{outcome.get('message', '')}")
                result_outcome = "REJECT"
                feedback = str(outcome.get("message", ""))
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": proposal_display_name("offer_vassalage"),
                "outcome": result_outcome,
                "message": message,
                "feedback": feedback,
            }
            return {"success": True, "message": message}

        # IQ-7 "The Client's Petition": GRANTING a loyal satellite's ask. No
        # treaty is ratified and no acceptance cooldown applies — the grant
        # goes through `vassal.grant_petition`, which re-validates at answer
        # time (the row still exists and answers to this lord, the province
        # is still grantable, the DP is still there) and applies the same
        # prices the popup quoted (shown = applied). A failed re-validation
        # WITHDRAWS the petition: nothing is charged and no refusal penalty
        # falls. No dialogue survives; the outcome rides the result popup
        # (the PL-14 rule).
        from backend.game_logic.ai_diplomacy import is_province_return_ask
        if is_province_return_ask(dialogue):
            return self._answer_province_letter(dialogue, world, give=True)
        from backend.game_logic.vassal import is_client_petition
        if is_client_petition(dialogue):
            from backend.display_names import proposal_display_name
            from backend.game_logic.mailbox_payloads import (
                refresh_client_petition_dialogue,
            )
            from backend.game_logic.vassal import (
                CLIENT_PETITION_TYPE, grant_petition,
            )
            lord = str(terms.get("target_nation") or world.player_nation)
            vassal = str(terms.get("proposer_nation") or source_nation)
            # IQ-7 review R4: re-price the STORED subject from live state
            # immediately before the grant, written back into the
            # dialogue, so the typed route, the popup and the result
            # message all read ONE dict (quote == applied).
            refresh_client_petition_dialogue(world, dialogue)
            terms = context.get("proposal", {}) or terms
            petition = (terms.get("petition")
                        if isinstance(terms.get("petition"), dict) else {})
            # IQ-7 review R2 ([03]/[35]/[12]): the grant runs BEFORE the pop
            # and BEFORE the notification dismiss, and its RETURNED outcome
            # decides what is consumed. `stands` (the lord cannot pay, or
            # gave the province elsewhere by his own hand — vassal's one
            # verdict seam, `grant_petition`) is refused
            # WITHOUT consuming the petition: the response re-carries the
            # question (slice-6 rule) so the client re-mounts it, and only
            # Refuse or the lapse can end it now. (The 7d10e20c exit
            # answered `withdrawn` from the same seam; IQ-7 R2 retired it.)
            outcome = grant_petition(world, vassal, lord, petition)
            verdict = str(outcome.get("outcome") or "")
            if verdict == "stands":
                return self._petition_stands(
                    dialogue, str(outcome.get("message") or ""), world,
                    vassal, lord, petition)
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            # R1: `fulfilled` (the deed already ceded the province) is an
            # honoured petition; `granted` the ordinary one; anything else
            # the executor reports by its RETURNED outcome, never a
            # hard-coded REJECT.
            granted = bool(outcome.get("success")) or verdict in ("granted", "fulfilled")
            message = str(outcome.get("message") or "")
            if not message:
                from backend.game_logic.formations import formed_display_name
                court = formed_display_name(world, vassal)
                message = (f"{court}'s petition is granted, Sire." if granted
                           else f"{court}'s petition is withdrawn, Sire.")
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": proposal_display_name(CLIENT_PETITION_TYPE),
                "outcome": ("ACCEPT" if granted
                            else "WITHDRAWN" if verdict == "withdrawn"
                            else "REJECT"),
                "message": message,
                "feedback": str(outcome.get("feedback") or ""),
            }
            return {
                "success": granted,
                "message": message,
                # "granted" / "fulfilled" / "withdrawn" — the executor's
                # own word.
                "decision_reason": verdict,
                # The result popup above is THIS handler's. Without the flag
                # the PL-14 safety net in `_respond_to_dialogue_sync`, seeing
                # the popup already delivered, mints its generic fallback
                # ("Diplomatic Action", outcome derived from the message —
                # REJECT for a grant) and the rebuild keeps the fallback.
                "suppress_proposal_result_popup": True,
            }

        # Check for conflicting alliances (§5b.3) — only on first pass
        # (conflict_alert dialogue type means we already showed the warning)
        if (dialogue.get("type") != "conflict_alert"
                and proposal_type in ("alliance", "defensive_alliance",
                                       "ALLIANCE", "DEFENSIVE_ALLIANCE")):
            new_state = proposal_type.upper()
            conflict = check_alliance_conflict(source_nation, new_state, world)
            if conflict:
                world.dialogue_manager.replace({
                    "type": "conflict_alert",
                    "target_nation": source_nation,
                    "talleyrand_text": conflict["message"],
                    "options": [
                        {
                            "label": "Accept anyway",
                            "description": f"Accept alliance despite conflict with {', '.join(conflict['conflicting_nations'])}.",
                            "action": "accept_ai_proposal",
                        },
                        {
                            "label": "Reject",
                            "description": "Decline the proposal.",
                            "action": "reject_ai_proposal",
                        },
                        {
                            "label": "Dismiss",
                            "description": "Cancel this action.",
                            "action": "dismiss",
                        },
                    ],
                    "context": context,
                    "turn_created": int(world.current_turn),
                    "blocking": False,
                })
                return {
                    "success": True,
                    "message": conflict["message"],
                    "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                }

        # Execute acceptance via WorldState._ratify_treaty (same path as player proposals)
        if "proposer_nation" not in terms:
            terms["proposer_nation"] = source_nation
        if "target_nation" not in terms:
            terms["target_nation"] = world.player_nation
        treaty_event = world._ratify_treaty(terms)

        # IGR-X3: a REFUSED ratification used to be reported as an acceptance.
        # `_ratify_treaty` returns `diplomatic_treaty_failed` rather than
        # raising, and this handler ignored it — so the player clicked Accept
        # on a peace Britain had itself offered, read "You have accepted
        # Britain's proposal", watched the acceptance cooldown consume the
        # offer, and the war carried on. Measured verbatim on the boot board:
        # `success: true` with the message "You have accepted Britain's
        # proposal. Relations with France are insufficient for PEACE."
        #
        # The relation floor that caused that particular case is gone, but the
        # swallow is general — the no-downgrade guard and every future
        # ratification rule reach the same seam. Report the refusal honestly,
        # and do NOT apply the acceptance cooldown: nothing was accepted, so
        # the court must stay free to raise it again.
        if (isinstance(treaty_event, dict)
                and treaty_event.get("type") == "diplomatic_treaty_failed"):
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            # SFR-B2 (DD-1 Slice B): a refusal at ratification is NOT our
            # rejection — the campaign log read "We rejected Prussia's
            # alliance proposal" after the player pressed Accept. The letter
            # is stamped from the one verdict before it is shown, so this
            # road is reached only when the board moved after the last
            # read; the refusal rides the reply, and nothing is logged as
            # an answer of ours.
            reason = str(treaty_event.get("message", "")).strip()
            from backend.game_logic.formations import formed_display_name
            from backend.display_names import with_definite_article
            # LV-3 (row EP F2): sentence-initial, with its article ("The
            # Ottoman Empire's terms could not be ratified").
            court = with_definite_article(formed_display_name(world, source_nation),
                                          capitalize=True)
            # Same vocabulary as the sibling counter-offer guard above, which
            # has had this check since G4F-13 — one phrase for one outcome.
            return {
                "success": False,
                "message": (
                    f"{court}'s terms could not be ratified"
                    + (f": {reason}" if reason else ".")
                ),
                "decision_reason": treaty_event.get("decision_reason", ""),
            }

        # AI-2d (§4.2b): accepting a SELL-NEUTRALITY offer mints the
        # §3.3 compact — the payment France just took is a hostage
        # France has given. Entering that war against the payer later
        # is RENEGING, the strongest casus belli in the game; without
        # the bond, "take everyone's gold" would strictly dominate.
        # Review fix: minted ONLY on a successful ratification — a
        # failed treaty pays no lump, so it may bind nobody.
        if (terms.get("compact") == "sell_neutrality"
                and treaty_event
                and treaty_event.get("type") != "diplomatic_treaty_failed"):
            from backend.game_logic.instruments import (
                grant_directed_sponsorship,
            )
            grant_directed_sponsorship(
                world, payer=source_nation,
                recipient=world.player_nation,
                aim=terms.get("compact_aim") or "",
                amount_per_turn=0,  # the lump rode ratification
                kind="neutrality")

        world.dialogue_manager.pop()
        # Bug 2 fix: Dismiss stale DIPLOMATIC_PROPOSAL notification
        from backend.notifications import DIPLOMATIC_PROPOSAL
        dismiss_letter_notices(world)

        # Apply acceptance cooldown to prevent immediate follow-up proposals
        from backend.game_logic.ai_diplomacy import apply_acceptance_cooldown
        apply_acceptance_cooldown(source_nation, world)

        treaty_msg = ""
        if treaty_event:
            treaty_msg = treaty_event.get("message", "")

        world.log_event({
            "type": "ai_proposal_accepted",
            "source": source_nation,
            "proposal_type": proposal_type,
            "decision_reason": context.get("decision_reason", ""),
        })

        # LV-3 (row EP F2): "You have accepted Ottoman's proposal." — the
        # tag, which the client's prose repair deliberately skips. The
        # formed display name with its article is the one source (R7).
        from backend.display_names import treaty_receipt_text, with_definite_article
        from backend.game_logic.formations import formed_display_name
        # S14E-28: the receipt of what the signing applied ("Saxony paid 82
        # gold into the treasury.") rides the confirmation.
        _receipt = treaty_receipt_text(treaty_event)
        result = {
            "success": True,
            "message": (
                f"You have accepted "
                f"{with_definite_article(formed_display_name(world, source_nation))}'s "
                f"proposal. {treaty_msg}"
                + (f" {_receipt}" if _receipt else "")
            ),
        }
        if treaty_event and treaty_event.get("peace_ratification_summary"):
            result["peace_ratification_summary"] = treaty_event[
                "peace_ratification_summary"
            ]
        return result

    def _handle_decree_ai_proposal(self, dialogue: Dict, world) -> Dict:
        """AU-3a (AUTHORITY_CURRENCY_SPEC.md §5.3): "Decree it" — an Edict
        letter's third answer, the same edict paid in authority; a letter of
        state alone carries it (no treaty letter does)."""
        from backend.game_logic import moments
        if moments.is_moment_letter(dialogue):
            return moments.answer(world, dialogue, moments.ANSWER_DECREE)
        return {"success": False, "message": "This letter cannot be decreed, Sire."}

    def _handle_reject_ai_proposal(self, dialogue: Dict, world) -> Dict:
        """Reject an incoming AI proposal. Applies cooldowns."""
        from backend.game_logic import moments
        if moments.is_moment_letter(dialogue):
            return moments.answer(world, dialogue, moments.ANSWER_DECLINE)
        from backend.game_logic.ai_diplomacy import apply_rejection_cooldowns

        context = dialogue.get("context", {})
        # DDB-2: refusing an ally's call to arms is the existing offensive-
        # refusal episode at the price the letter quoted — not an AI-3
        # ladder refusal (no cooldowns, no diplomatic-refusal record).
        from backend.game_logic.call_to_arms import (
            CALL_TO_ARMS_TYPE, is_call_to_arms, refuse_call,
        )
        if is_call_to_arms(dialogue):
            terms = context.get("proposal", {}) or {}
            source_nation = context.get("source_nation", "")
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            from backend.display_names import proposal_display_name
            outcome = refuse_call(world, terms, how="refused")
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": proposal_display_name(CALL_TO_ARMS_TYPE),
                "outcome": "REJECT" if outcome.get("refused") else "WITHDRAWN",
                "message": outcome["message"],
                "feedback": "",
            }
            return {"success": True, "message": outcome["message"],
                    "decision_reason": outcome.get("status", ""),
                    "suppress_proposal_result_popup": True}
        # IQ-7 "The Client's Petition": REFUSING a loyal satellite's ask is
        # not an AI-3 ladder refusal — the client is a court that answers to
        # Paris, not a rival pressing a design. So this branch returns BEFORE
        # `apply_rejection_cooldowns`, `record_schemer_peace_rejection`,
        # `record_diplomatic_refusal` and the `ai_proposal_rejected` log
        # (pinned: `world.diplomatic_refusals` unchanged). The refusal's own
        # price (loyalty, the relation step) is `vassal.refuse_petition`'s,
        # the same figure the popup quoted; no DP is charged.
        from backend.game_logic.ai_diplomacy import is_province_return_ask
        if is_province_return_ask(dialogue):
            return self._answer_province_letter(dialogue, world, give=False)
        from backend.game_logic.vassal import is_client_petition
        if is_client_petition(dialogue):
            terms = context.get("proposal", {}) or {}
            source_nation = context.get("source_nation", "")
            from backend.display_names import proposal_display_name
            from backend.game_logic.mailbox_payloads import (
                refresh_client_petition_dialogue,
            )
            from backend.game_logic.vassal import (
                CLIENT_PETITION_TYPE, refuse_petition,
            )
            lord = str(terms.get("target_nation") or world.player_nation)
            vassal = str(terms.get("proposer_nation") or source_nation)
            # IQ-7 review R4: the refusal reads the same re-priced dict the
            # popup quoted (the standing/relation lines are live).
            refresh_client_petition_dialogue(world, dialogue)
            terms = context.get("proposal", {}) or terms
            petition = (terms.get("petition")
                        if isinstance(terms.get("petition"), dict) else {})
            outcome = refuse_petition(world, vassal, lord, petition, how="refused")
            verdict = str(outcome.get("outcome") or "")
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            message = str(outcome.get("message") or "")
            if not message:
                from backend.game_logic.formations import formed_display_name
                message = (f"{formed_display_name(world, vassal)}'s petition "
                           f"is refused, Sire. Its court will remember.")
            # R1 / R10: the popup reports the RETURNED outcome — `fulfilled`
            # (the deed already honoured it) is an acceptance, `withdrawn`
            # (moot) is neither, only a refusal is "Rejected".
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": proposal_display_name(CLIENT_PETITION_TYPE),
                "outcome": ("ACCEPT" if verdict == "fulfilled"
                            else "WITHDRAWN" if verdict == "withdrawn"
                            else "REJECT"),
                "message": message,
                "feedback": str(outcome.get("feedback") or ""),
            }
            # A moot petition (the row is gone, or answers to another lord
            # now) comes back `success False` — mirror it, never mint one.
            return {"success": bool(outcome.get("success", True)),
                    "message": message,
                    "decision_reason": verdict,
                    # This handler's own popup stands (see the grant arm).
                    "suppress_proposal_result_popup": True}

        terms = context.get("proposal", {})
        source_nation = context.get("source_nation", "")
        # Key the cooldown on the STABLE P-rule label (matches what the P8/P2
        # generate checks read), falling back to terms["type"] only for legacy
        # dialogues that predate the context field. terms["type"] alone set a
        # cooldown key the harsh_peace/armistice checks never read.
        proposal_type = context.get("proposal_type") or terms.get("type", "unknown")

        if source_nation:
            apply_rejection_cooldowns(source_nation, proposal_type, world)
            # PC-R3 (ruling I item 2): a refused dictated letter ratchets the
            # next (the offer history on the war instance).
            if proposal_type == "harsh_peace":
                from backend.game_logic.ai_diplomacy import note_dictated_refusal
                note_dictated_refusal(world, source_nation, world.player_nation,
                                      channel="bilateral")
            # DD8 (DWL-DIP-METTERNICH): a scorned Schemer turns a rejected peace
            # overture into war pressure — plant an expiring coalition-threat
            # marker (no-op unless the proposer is a Schemer and it was a
            # peace/armistice proposal). AI-only; anti-stacking in the recorder.
            from backend.game_logic.coalition import record_schemer_peace_rejection
            record_schemer_peace_rejection(world, source_nation, proposal_type)
            # AI-2a (§5 pin 8): the refused ask goes on the serialized
            # record — the court asked France and France said no.
            from backend.game_logic.ai_diplomacy import (
                record_diplomatic_refusal,
            )
            record_diplomatic_refusal(
                world, source_nation, world.player_nation, proposal_type)

        world.dialogue_manager.pop()
        # Bug 2 fix: Dismiss stale DIPLOMATIC_PROPOSAL notification
        from backend.notifications import DIPLOMATIC_PROPOSAL
        dismiss_letter_notices(world)

        world.log_event({
            "type": "ai_proposal_rejected",
            "source": source_nation,
            "proposal_type": proposal_type,
            # FA-S17-16: the type the LETTER carried — what the player read
            # on the row and answered. `proposal_type` above stays the
            # court's original intent (the collapse predicate keys on it),
            # and the two differ whenever a downstream rewrite fired (a
            # `friendly_gift` at relation < 0 becomes `open_borders`).
            "proposal_type_offered": str(terms.get("type") or "") or proposal_type,
            "decision_reason": "counterparty_reversal",
        })

        return {
            "success": True,
            "message": (
                f"You have rejected {source_nation}'s proposal. "
                f"Talleyrand will convey your decision."
            ),
        }

    def _ultimatum_void_reason(self, world, source_nation: str) -> str:
        """Why a live ultimatum no longer has anything to bargain over — or "".

        The ultimatum dialogue is non-blocking and lapses only at the START
        of the next end_turn, so it survives arbitrary state change across
        the whole of the player's turn. An ultimatum is a demand made under
        threat of war: once the war has come — or the issuer is gone — the
        bargain is void. Without this check, yielding still transferred the
        province, wrote a perpetual tribute treaty, marched off the
        conscripts and reported "The peace holds" while the two were at WAR,
        and yielding to an issuer eliminated during the turn RESURRECTED it.

        Reachable with zero player action: the issuer is dragged into an
        existing war by a third party's alliance cascade, between the AI
        diplomatic phase that issues and the player's answer.
        """
        if source_nation not in world.get_active_nations():
            return "gone"
        if world.is_at_war(world.player_nation, source_nation):
            return "war"
        return ""

    def _handle_accept_ai_ultimatum(self, dialogue: Dict, world) -> Dict:
        """NA-5 §8: the player YIELDS to an AI ultimatum. The demands
        transfer player→issuer through the shared _apply_ultimatum_demands
        arms (same clause machinery as the player-issued path, direction
        inverted — GR5). No diplomatic-state change: yielding preserves the
        peace; that is the point of yielding. The issuer's acquire design
        then derives as satisfied on its own (resolve/grudge follow)."""
        from backend.game_logic.ai_diplomacy import apply_acceptance_cooldown

        context = dialogue.get("context", {})
        terms = context.get("proposal", {})
        source_nation = context.get("source_nation", "")

        if not source_nation or not terms:
            world.dialogue_manager.pop()
            return {"success": False, "message": "Error: ultimatum data missing."}

        from backend.game_logic.formations import formed_display_name
        void = self._ultimatum_void_reason(world, source_nation)
        if void:
            issuer = formed_display_name(world, source_nation)
            world.dialogue_manager.pop()
            from backend.notifications import DIPLOMATIC_PROPOSAL
            dismiss_letter_notices(world)
            message = (
                f"There is nothing left to yield to, Sire — {issuer} is no "
                f"longer a power in Europe. The demand dies with their court."
                if void == "gone" else
                f"The demand is void, Sire. {issuer} chose the sword before "
                f"we could answer — one does not buy off a war already begun."
            )
            world.log_event({
                "type": "ai_ultimatum_void",
                "source": source_nation,
                "reason": void,
                "turn": int(world.current_turn),
            })
            world.proposal_result_popup = {
                "target_nation": source_nation,
                "proposal_type": "Ultimatum",
                "outcome": "rejected",
                "message": message,
                "feedback": "",
            }
            return {"success": True, "message": message}

        transfers = self._apply_ultimatum_demands(
            terms.get("demands", []), world.player_nation, world,
            beneficiary=source_nation)
        world.dialogue_manager.pop()
        from backend.notifications import DIPLOMATIC_PROPOSAL
        dismiss_letter_notices(world)
        apply_acceptance_cooldown(source_nation, world)

        transfer_text = "; ".join(transfers) if transfers else "no transferable demands"
        message = (
            f"You have yielded to {formed_display_name(world, source_nation)}'s "
            f"ultimatum. Conceded: {transfer_text}. The peace holds — at a price."
        )
        world.log_event({
            "type": "ai_ultimatum_accepted",
            "source": source_nation,
            "turn": int(world.current_turn),
        })
        world.proposal_result_popup = {
            "target_nation": source_nation,
            "proposal_type": "Ultimatum",
            "outcome": "accepted",
            "message": message,
            "feedback": "",
            "decision_reason": context.get("decision_reason", ""),
        }
        return {"success": True, "message": message}

    def _handle_reject_ai_ultimatum(self, dialogue: Dict, world) -> Dict:
        """NA-5 §8: the player DEFIES an AI ultimatum. No war fires here —
        there is no unilateral AI declare-war path in NA-5; the coalition
        system remains the war-maker. Defiance plants the bounded expiring
        pressure marker (coalition.record_ultimatum_rejection) and re-arms
        the issue cooldown, and the player's threat level is deliberately
        untouched (an AI demand is not exculpatory — pinned)."""
        from backend.game_logic.ai_diplomacy import (
            apply_ultimatum_rejection_cooldowns,
        )
        from backend.game_logic.coalition import record_ultimatum_rejection

        context = dialogue.get("context", {})
        source_nation = context.get("source_nation", "")

        from backend.game_logic.formations import formed_display_name
        world.dialogue_manager.pop()
        from backend.notifications import DIPLOMATIC_PROPOSAL
        dismiss_letter_notices(world)

        # A demand nobody is left to press is not defiance — it lapsed.
        # Planting the pressure marker here would let a dead or already-
        # warring court bank a grievance for a refusal that cost nothing.
        void = self._ultimatum_void_reason(world, source_nation) if source_nation else "gone"
        if source_nation and not void:
            apply_ultimatum_rejection_cooldowns(source_nation, world)
            record_ultimatum_rejection(world, source_nation)

        issuer = formed_display_name(world, source_nation) if source_nation else "their court"
        message = (
            f"You have defied {issuer}'s ultimatum. Their court will "
            f"not forget it — expect their weight behind the next coalition."
            if not void else
            f"The demand has lapsed of its own accord, Sire. "
            f"{issuer} is in no position to press it."
        )
        # The DURABLE record has to agree with the popup. Logging "we defied
        # them — their court will not forget" for a demand that lapsed would
        # assert in the campaign log exactly the coalition grievance the
        # branch above deliberately refused to bank.
        world.log_event({
            "type": "ai_ultimatum_void",
            "source": source_nation,
            "reason": void,
            "turn": int(world.current_turn),
        } if void else {
            "type": "ai_ultimatum_rejected",
            "source": source_nation,
            "turn": int(world.current_turn),
        })
        world.proposal_result_popup = {
            "target_nation": source_nation,
            "proposal_type": "Ultimatum",
            "outcome": "rejected",
            "message": message,
            "feedback": "",
            "decision_reason": context.get("decision_reason", ""),
        }
        return {"success": True, "message": message}

    def _the_offer_stands(self, dialogue: Dict, world, source_nation: str) -> Dict:
        """DDB-4: no counter the court could take — the offer stays, nothing
        is spent, and the letter is re-mounted (the response re-carries its
        question, the `_petition_stands` shape) with its war score re-read."""
        from backend.game_logic.formations import formed_display_name
        from backend.display_names import with_definite_article
        from backend.game_logic.treaty import refresh_letter_verdict
        court = with_definite_article(formed_display_name(world, source_nation))
        # S14E-20: the line says the point was kept (the click is honest about
        # its cost, the way the greyed button beside it is about its reason).
        message = (f"Talleyrand finds no counter {court} could take; the "
                   f"offer stands — no point spent.")
        popup = refresh_letter_verdict(world, dialogue)
        result = {
            "success": False,
            "message": message,
            "decision_reason": "offer_stands",
            "diplomatic_dialogue": dialogue,
            "awaiting_diplomatic_response": True,
        }
        if isinstance(popup, dict) and popup:
            result["incoming_proposal"] = popup
        return result

    def _handle_counter_ai_proposal(self, dialogue: Dict, world) -> Dict:
        """Generate and present a counter-offer to an AI proposal."""
        from backend.game_logic.ai_diplomacy import (
            generate_counter_offer, apply_rejection_cooldowns,
            _format_proposal_summary,
        )
        from backend.game_logic.diplomacy import calculate_acceptance
        from backend.game_logic.mailbox_payloads import build_pending_envoy_popup_from_terms

        # S14c (seam 3): a moment letter is answered, never bargained — the
        # Counter refuses and the letter stands (before the pop below).
        from backend.game_logic import moments
        if moments.is_moment_letter(dialogue):
            return moments.counter_refusal(dialogue)

        context = dialogue.get("context", {})
        terms = context.get("proposal", {})
        source_nation = context.get("source_nation", "")

        if not source_nation or not terms:
            world.dialogue_manager.pop()
            return {"success": False, "message": "Error: proposal data missing."}

        # IQ-7 "The Client's Petition": a petition is granted or refused,
        # never bargained. Refused BEFORE the DP charge, and the dialogue is
        # left pending — the popup hides its Counter button, so this is the
        # typed route's (and the driver's) honest answer.
        from backend.game_logic.ai_diplomacy import is_province_return_ask
        if is_province_return_ask(dialogue):
            return {"success": False,
                    "message": "A province's return is answered, Sire — not bargained."}
        from backend.game_logic.vassal import is_client_petition
        if is_client_petition(dialogue):
            return {
                "success": False,
                "message": ("A client's petition is granted or refused, Sire "
                            "— not bargained."),
            }
        # DDB-2: a call to arms is joined or refused — never bargained.
        from backend.game_logic.call_to_arms import is_call_to_arms
        if is_call_to_arms(dialogue):
            return {
                "success": False,
                "message": ("A call to arms is joined or refused, Sire — not "
                            "bargained."),
            }

        # Counter-offer costs 1 DP
        if world.diplomatic_points < 1:
            return {
                "success": False,
                "message": "Insufficient Diplomatic Points. Counter-offers cost 1 DP.",
            }
        # DDB-4 (Pre-Deploy S13b, October 14, 2026): a dry run decides BEFORE
        # anything is charged — when Talleyrand finds no counter the court
        # could take (none constructible, or the court cannot pay its own
        # DP for one), the offer stands and nothing is spent (conquest #10,
        # the sea #12: the click spent 1 DP and lost a generous offer).
        # S14E-X90 (S14f part 2): the question is the Counter option's own
        # stamp (`treaty.counter_is_constructible`) — a dry run that hands the
        # proposal back UNCHANGED (the court's reading already clears its bar)
        # is no counter either: the press would spend the point to re-present
        # the identical terms.
        from backend.game_logic.treaty import counter_is_constructible
        if not counter_is_constructible(terms, world):
            return self._the_offer_stands(dialogue, world, source_nation)
        world.diplomatic_points -= 1

        # Run M3 counter-offer algorithm
        counter_terms = generate_counter_offer(terms, world)

        if counter_terms is None:
            # DDB-4: the dry run above found a counter; should the real run
            # disagree, the point is returned and the offer stands — never
            # the old auto-rejection that spent a DP and lost the offer.
            world.diplomatic_points += 1
            return self._the_offer_stands(dialogue, world, source_nation)

        # Counter succeeded — present the modified terms
        # S14D-X13 (October 24, 2026): the summary and the letter name the
        # terms the court STRUCK from the proposal, not only the ones it kept.
        #
        # S14G-X108 (Pre-Deploy S14h part 2, October 26, 2026): the call gave
        # `counter_summary_with_struck` no reader, so Talleyrand's text on this
        # road got only the "Added: ..." fallback lines under the proposer-voiced
        # summary ("Prussia offers 90 gold") while the popup beside it read the
        # diff from the player's chair. It is handed the popup's own chair
        # (`build_pending_envoy_popup_from_terms`' reader: the player reads, the
        # court that wrote the letter proposes) and reads the same diff.
        from backend.display_names import counter_summary_with_struck
        from backend.game_logic.formations import formed_display_name
        counter_summary = counter_summary_with_struck(
            _format_proposal_summary(counter_terms), terms, counter_terms,
            viewer=str(world.player_nation or ""), proposer=str(source_nation or ""),
            target=str(world.player_nation or ""),
            name_of=lambda n, _w=world: formed_display_name(_w, n))

        # Dismiss stale proposal notification (counter replaces original)
        from backend.notifications import DIPLOMATIC_PROPOSAL
        dismiss_letter_notices(world)

        acceptance = calculate_acceptance(counter_terms, world)
        popup_payload = build_pending_envoy_popup_from_terms(
            world,
            nation=source_nation,
            terms=counter_terms,
            assessment=(f"Talleyrand has negotiated revised terms with "
                        f"{_court_named(world, source_nation)}."),
            is_counter_offer=True,
            acceptance=acceptance,
            decision_reason=context.get("decision_reason", ""),
            original=terms,
        )

        world.dialogue_manager.replace({
            "type": "counter_offer",
            "target_nation": source_nation,
            "talleyrand_text": (
                f"Sire, I have negotiated modified terms with {source_nation}:\n\n"
                f"  {counter_summary}\n\n"
                f"Shall we proceed with these terms?"
            ),
            "options": [
                {
                    "label": "Accept these terms",
                    "description": "Accept the counter-offer.",
                    "action": "accept_ai_proposal",
                },
                {
                    "label": "Reject",
                    "description": "Decline entirely.",
                    "action": "reject_ai_proposal",
                },
            ],
            "context": {
                "proposal": counter_terms,
                # S14D-X13: the draft this counter answers, so a popup rebuilt
                # from the dialogue (`/pending_envoy`'s fallback) names the
                # struck terms as the first showing did.
                "original_proposal": copy.deepcopy(terms),
                "source_nation": source_nation,
                "is_counter": True,
                "decision_reason": context.get("decision_reason", ""),
                # W6-10 review fix: carry the STABLE P-rule label into the
                # counter dialogue so a rejected/lapsed counter keys the
                # type cooldown on the label the P-rule checks read — the
                # rewritten counter_terms["type"] is the documented trap
                # (harsh_peace -> "peace") that made the anti-monotony
                # block silently no-op for counter-offer paths.
                "proposal_type": context.get("proposal_type", ""),
            },
            "turn_created": int(world.current_turn),
            # DD1-7 (DD-1 S7): a current-turn offer, non-blocking by type —
            # see the sibling producer in `WorldState._process_proposal_in_transit`.
            "blocking": False,
            "popup_payload": popup_payload,
        })
        world.incoming_proposal_popup = copy.deepcopy(popup_payload)

        return {
            "success": True,
            "message": world.pending_diplomatic_dialogue["talleyrand_text"],
            "diplomatic_dialogue": world.pending_diplomatic_dialogue,
        }



def _counter_review_lines(world, context: Dict, counter_terms: Dict, proposal_type: str,
                          source_nation: str) -> list:
    """S14G-X106 (Pre-Deploy S14h part 2, October 26, 2026): the lines of the
    "Consider counter" review - the proposal's own description line, then the
    counter READ AS A DIFF of the draft it answers (`context["original_proposal"]`):
    what the court struck, what it added or raised ("Added by Bavaria: you pay
    100 gold more (242 at the signing)"), then the terms she kept, from the
    player's chair - the lines the popup and Talleyrand's text print. The reader
    is `build_pending_envoy_popup_from_terms`' (the player reads, the court that
    wrote the letter proposes). A counter with no draft to diff (an older save's
    context) keeps the flat list `_format_terms_for_display` has always given."""
    from backend.game_logic.diplomatic_dialogue import _format_terms_for_display
    plain = _format_terms_for_display(counter_terms, proposal_type, source_nation)
    original = context.get("original_proposal")
    if not isinstance(original, dict) or not original:
        return plain
    from backend.display_names import _counter_offer_parts
    from backend.game_logic.formations import formed_display_name
    player = str(getattr(world, "player_nation", "") or "")
    _base, changes, kept = _counter_offer_parts(
        original, counter_terms, viewer=player, proposer=str(source_nation or ""),
        target=player, name_of=lambda n, _w=world: formed_display_name(_w, n))
    if not changes and not kept:
        return plain
    return plain[:1] + changes + kept


def _phrase_within(needle: str, hay: str) -> bool:
    """SR-2b (AAR-20b): `needle` occurs in `hay` as whole words — the resolver's
    containment arms used bare substrings, so "russia" selected Prussia."""
    import re as _re
    needle = str(needle or "").strip()
    hay = str(hay or "")
    if not needle or not hay:
        return False
    return _re.search(r"(?<![a-z])" + _re.escape(needle) + r"(?![a-z])", hay) is not None
