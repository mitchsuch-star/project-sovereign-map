"""
Meta Executor — Meta-game, debug, cheat, and objection handling (R13B)

Extracted from executor.py: _execute_end_turn, _apply_grouchy_ambiguity_buff,
_execute_status, _execute_help, _execute_debug, _execute_cheat,
handle_objection_response, _execute_post_objection.

Also includes _filter_tactical_events_by_fog (module-level, used by end_turn;
DDB-R4 retired the auto-end-turn block in executor.py that read it too).
"""
import random
import re
from typing import Dict, Optional
from backend.models.world_state import WorldState
from backend.commands.objection_v2 import ConcernLevel

# Player-readable display names — single source in display_names.py (R7)
from backend.display_names import action_display_name as _action_display_name
from backend.display_names import proposal_display_name as _proposal_display_name
from backend.display_names import plural as _plural  # LV-9 (row EP F2)
from backend.game_logic.siege_diorama import with_bombardment_tableau as _with_bombardment_tableau  # BA-2

# Actions that consume Admin AP instead of CP (Phase 6.2.B)
# Single source of truth — imported by executor.py (P3-1 consolidation)
# grant_dotation: ES-7 estate endowment (Economy Revisit S7) — 1 admin AP,
# investiture fee deducted in the executor.
# grant_pension / revoke_pension: ES-7 second pass (§0.6.8) rente — 1 admin
# AP each, no fee (the recurring premium is the cost).
# recruit_marshal: Marshal Recruitment (Jealousy v3.2 final phase) — an
# administrative act like recruit/build; the AI admin phase shares it (GR5).
# build_fleet: DEF-5 naval (NAVAL_SPEC N2) — laying down a ship is an
# administrative act (1 admin AP + 400g in-executor); the AI rung shares it.
ADMIN_ACTIONS = {"recruit", "build", "repair", "grant_dotation",
                 "grant_pension", "revoke_pension", "recruit_marshal",
                 # FA-S9-D1 (slice 14): recalling a man from the desk
                 # is an administrative act, like commissioning one.
                 "recall_marshal",
                 # IQ-1 SW-1: buying substitutes is an administrative act.
                 "purchase_levy",
                 "build_fleet",
                 # GE-3: the summons of the Congress of Paris.
                 "summon_congress",
                 # SR-5r RF-1 (REFORMS_SPEC §2): a law is enacted or
                 # repealed for one admin action (Q2 / R4).
                 "enact_law", "repeal_law",
                 # VP-1 (S14b part 2): a road of the Empire is proclaimed for
                 # one admin action (+ 2 DP). Not in `objection_actions`: a
                 # decree, not an order (the `purchase_levy` judgement).
                 "proclaim_design",
                 # VP-1 (S14b part 3): an Act of the Empire — one admin action
                 # (+ its gold). Not in `objection_actions`: a purchase.
                 "decree_act"}


def collapse_turn_end_fields(world) -> Dict:
    """IQ-2: the collapse keys the end turn stamps on the `turn_end` event
    — one helper (DDB-R4 retired the executor.py auto-advance twin that read
    it too). `collapse_line` is the one source's
    summary ("" while the realm stands); `provinces_held` is the realm's
    count. Sandbox worlds only, so the legacy event dict stays
    byte-identical."""
    from backend.game_logic import collapse
    if not getattr(world, "sandbox_mode", False):
        return {}
    state = collapse.get_collapse_state(world)
    return {
        "collapse_line": collapse.summary_line(world, state) if state else "",
        "provinces_held": int(len(world.get_nation_regions(world.player_nation) or [])),
    }


def trust_arm_pays_the_fortify() -> bool:
    """Arm S15H-4 (S15's head, November 6, 2026 — found by ACH-F3's pin once
    S15H-3 gave a cautious marshal's fallback popup its "Fortify"): the Trust
    arm of a strategic objection is priced at 1 on its button and charged 1
    by its caller (WO-37, `charge_ap=False`), so the preferred action it
    carries out asks the pool for nothing more — a fortify from a neutral
    stance no longer refuses at one action "requires 2 actions" against a
    button that said 1 (the carve-out a standing order's fortify already had,
    `_strategic_execution`). Down: the action's own pre-check as before."""
    return True


def _filter_tactical_events_by_fog(events: list, world) -> list:
    """Filter tactical events by fog of war (P3-2 consolidated).

    Single source of truth — used by end_turn and the /command response.

    Keep events where:
    - The marshal belongs to the player nation, OR
    - The event type is player-relevant (auto_charge, reckless_cavalry, intel, target), OR
    - The event's region has PARTIAL+ visibility
    """
    if not events:
        return events

    from backend.models.intel import FULL, PARTIAL
    filtered = []
    player_nation = getattr(world, 'player_nation', 'France')

    for event in events:
        if not isinstance(event, dict):
            filtered.append(event)
            continue

        # ── Player-side detection ──
        is_player_event = False

        # Direct nation match
        event_nation = event.get("nation", "") or event.get("attacker_nation", "")
        if event_nation == player_nation:
            is_player_event = True

        # Defender nation (player defending)
        if event.get("defender_nation", "") == player_nation:
            is_player_event = True

        # Marshal lookup for ownership
        event_marshal = event.get("marshal", "")
        if not is_player_event and event_marshal:
            pm = world.get_marshal(event_marshal)
            if pm and pm.nation == player_nation:
                is_player_event = True

        # Auto-charge/reckless events always involve player
        event_type = event.get("type", "")
        if event_type in ("auto_charge", "reckless_cavalry"):
            is_player_event = True

        # Fog system events always shown to player
        if event_type in ("intel_updated", "intel_decayed", "target_not_found"):
            is_player_event = True

        if is_player_event:
            filtered.append(event)
            continue

        # ── Enemy event — check region visibility ──
        location = (event.get("location") or event.get("region")
                    or event.get("from", ""))
        if not location:
            # No location info. A genuine player-neutral system event (no owning
            # marshal, no foreign nation) is shown. But a location-less event
            # owned by a non-player marshal/nation — enemy fortify_strengthened /
            # drill_complete / retreat_recovery — is fogged tactical state: keeping
            # it leaked exact enemy defense bonuses and drill status for provinces
            # the player never scouted (R5 fog leak). Drop those.
            if event_marshal or event_nation:
                continue
            filtered.append(event)
            continue

        intel = world.get_region_intel(location)
        # PT-E6: PARTIAL is the right threshold for MARSHAL-state events —
        # that is what this arm was written for. It is the wrong one for a
        # foreign power's construction: `FOG_OF_WAR_SPEC.md:327` classes
        # buildings FULL-only on foreign soil, and 7 of 11 leaked.
        if event_type == "construction_complete":
            if intel.visibility == FULL:
                filtered.append(event)
            continue
        if intel.visibility in (FULL, PARTIAL):
            filtered.append(event)

    return filtered


def _resolve_cheat_name(raw_name: str, valid_names) -> str | None:
    """Resolve a debug command name case-insensitively."""
    raw_name = (raw_name or "").strip()
    if not raw_name:
        return None
    for name in valid_names:
        if raw_name.casefold() == str(name).casefold():
            return str(name)
    return None


# ── IQ-4 "The Cabinet Is Visible" — the help names the missions ──
# The entry teaches the DOOR (F1, a court, its mission row) and never a typed
# mission verb: `main.gd` `_redirect_diplomatic_command` sends those to the
# Cabinet, so teaching them would teach a dead route. Every figure is read
# at call time from the tick's own helpers (`mission_effect_text`,
# `MISSION_DP_COSTS`), so a skill-5 diplomat reads +4 where Talleyrand's 10
# reads +8.
# Row FUN, FUN-5 (FUN5-44): the war panel's button by its own face (row PW
# renamed it from "Request Terms"), in quotes, never in brackets.
_MISSIONS_HELP_ANCHOR = "“Ask what they want” to make the enemy name a price.\n"

# DDB-48 (Pre-Deploy S13b part 4): the reference had no word on ports, the
# Continental System, the fleet's postures or readiness (the sea #1 / #9).
# The section is spliced after THE ADMIRALTY, its figures read from the
# constants the resolvers read (shown = applied).
_PORTS_HELP_ANCHOR = "    AMBER: that shore is taken by expedition, never by marching.\n\n"


# S14E-14 (Pre-Deploy S14f part 1): the help's Grand Diversion entry priced
# the window and the wait but not the fleet a failure loses. The rule's figures
# are the action's own constants and the live sentence is the card's
# (`naval.diversion_failure_clause`), spliced after the entry.
_DIVERSION_HELP_ANCHOR = "               and she may try it again 4 turns after the last.\n"

# Row FUN, FUN-5 (FUN5-59): the seven straits, crossed like rivers. Spliced
# after the Grand Diversion's entry and its price in ships (FUN5-77: inside
# the help body it took `_execute_help` over the ratchet's 500 lines).
_STRAITS_HELP = (
    "  - THE STRAITS (the Bosphorus, the Dardanelles, Messina,\n"
    "    Gibraltar, Bonifacio, the Sound and the Belt) are crossed like\n"
    "    rivers: a corps marches over while no enemy fleet holds the\n"
    "    strait's sea, and an attack across one is like any other. A\n"
    "    strait's mark shows its road whole while it is open, cut while\n"
    "    it is closed. Ships count only in the seas of their court's\n"
    "    own dockyards and stations - the Sea map view shows who holds\n"
    "    each sea against us.\n"
    # Row FUN, S16 (FUN5-81, December 14, 2026 - the user's play: "how do
    # you move navy to strait"; that question opens this section).
    "  - A FLEET IS NEVER MOVED: it sails every sea where its country\n"
    "    holds a dockyard, in full in each of them at once - its piece\n"
    "    on the map only marks its first dockyard. A ship built at any\n"
    "    of our dockyards joins the one fleet. A closed strait opens by\n"
    "    peace with the court whose fleet holds its sea, by more ships\n"
    "    (its hover on the map says how many), by a dockyard raised or\n"
    "    taken on that sea, or by an ally whose fleet sails it.\n"
)


def _yard_help_block(world) -> str:
    """Row FUN, S16 (December 16, 2026 — the user: "assure ships have ui for
    all actions"): the reference named every order of THE ADMIRALTY but the
    naval yard, the one way short of conquest to put the fleet on a new sea.
    Its figures are the building's own (shown = applied). An entry of two
    lines, spliced after the Grand Diversion's: `_execute_help` stands at the
    ratchet's 500 lines, and "how do I build ships" is answered with this
    whole section, which an older pin keeps under 4,500 characters
    (`test_s14f_the_remeasure_rows.py`, S14E-X142)."""
    from backend.game_logic import naval as N
    from backend.models.region import BUILDING_TYPES
    spec = BUILDING_TYPES[N.NAVAL_YARD_BUILDING]
    price = N.ap_price_words(world, "build") if world is not None else "1 admin action"
    return (
        f"  naval yard - Raise a naval yard ({price} + {int(spec['gold_cost']):,}g, "
        f"{int(spec['build_time'])} turns;\n"
        f"               {int(N.NAVAL_YARD_MAX_PER_NATION)} a court at most): "
        f"our fleet sails that sea too.\n")


def _diversion_help_block(world) -> str:
    """What a caught diversion costs — the rule from the resolver's
    constants, and (with a board) the card's own sentence for it."""
    import textwrap
    from backend.game_logic import naval as N
    indent = " " * 15
    body = (f"Caught, she fights the action at her readiness less "
            f"{int(N.EXPEDITION_TURNBACK_READINESS)}: {N.fleet_action_rule_phrase()}. "
            f"THE ADMIRALTY's card works it out for the board as it stands.")
    live = N.diversion_failure_clause(world, world.player_nation) if world is not None else ""
    if live:
        body += " " + live
    return textwrap.fill(body, width=66, initial_indent=indent,
                         subsequent_indent=indent) + "\n"


def _ports_help_block() -> str:
    """The PORTS AND THE CONTINENTAL SYSTEM section (DDB-48)."""
    from backend.ai.counsel import key_hint
    from backend.game_logic import naval as N
    notches = sorted(N.CS_WE_TIERS)
    first = notches[0]
    rest = "; ".join(f"{int(round(pct * 100))}% +{we}" for pct, we in notches[1:])
    return (
        "PORTS AND THE CONTINENTAL SYSTEM (the Admiralty's System line -\n"
        # S14G-16: the screen key through `counsel.key_hint`, Alt form and all.
        f"press {key_hint('T', then='7')}):\n"
        "  shut       - a court's ports are SHUT to the sea power (Britain)\n"
        "               while it is at war with her, keeps the System as a\n"
        "               member, is a satellite of a lord at war with her\n"
        "               (every client, under the Berlin Decree), or has its\n"
        "               capital held by a power at war with her. Every other\n"
        "               court's ports are OPEN - the Admiralty names them,\n"
        "               court by court, with their ports.\n"
        f"  notches    - shut {int(round(first[0] * 100))}% of the Continent's ports and she\n"
        f"               wears +{first[1]} war-weariness a turn; {rest}.\n"
        "  postures   - the fleet keeps ONE of two, each an order of 1 action:\n"
        "               guard home waters - she covers every crossing that\n"
        "               touches our own coast; blockade the enemy - she\n"
        "               closes an at-war court's ports where our ships\n"
        f"               outmatch hers {N.BLOCKADE_RATIO:g} to 1, and our own coast goes\n"
        "               unguarded.\n"
        "  readiness  - a fleet's fighting strength is ships x readiness.\n"
        f"               On blockade at war she rises +{N.READINESS_TICK} a turn to "
        f"{N.READINESS_MAX};\n"
        f"               blockaded by the enemy she ROTS -{N.READINESS_TICK} a turn to "
        f"{N.READINESS_BLOCKADE_FLOOR},\n"
        "               until that blockade lifts; otherwise she rises\n"
        f"               +{N.READINESS_TICK} a turn to {N.NAVY_DRILL_CEILING} while a "
        "stronger enemy fleet is\n"
        f"               at sea ({N.READINESS_MAX} if none). A new keel comes aboard green\n"
        f"               ({N.NEW_SHIP_READINESS}) and pulls the fleet's readiness down.\n"
        "\n")


def _congress_help_figures(help_text: str, world) -> str:
    """DDB-49: the CONGRESS block's figures, read where the Congress reads
    them (`congress.hold_titled` and its siblings — the scenario's
    `campaign_end` block, else the module's numbers)."""
    from backend.game_logic import congress as C
    from backend.game_logic import game_end as GE
    if world is not None:
        hold, turns = C.hold_titled(world), C.congress_turns(world)
        cooldown = C.cooldown_turns(world)
        quiet = int(GE.cfg(world, "title_turns", GE.TITLE_TURNS_DEFAULT))
        sweet = C._int(world, "sweetener_per_1000", C.SWEETENER_PER_1000)
        cap = C._int(world, "sweetener_cap", C.SWEETENER_CAP)
    else:
        hold, turns, cooldown = C.HOLD_TITLED, C.CONGRESS_TURNS, C.CONGRESS_COOLDOWN
        quiet, sweet, cap = GE.TITLE_TURNS_DEFAULT, C.SWEETENER_PER_1000, C.SWEETENER_CAP
    for token, value in (("⟨HOLD⟩", hold), ("⟨TURNS⟩", turns),
                         ("⟨COOLDOWN⟩", cooldown), ("⟨QUIET⟩", quiet),
                         ("⟨SWEET⟩", sweet), ("⟨SWEET_CAP⟩", cap),
                         ("⟨SUMMON_DP⟩", C.SUMMON_DP_COST),
                         ("⟨SWEET_DP⟩", C.SWEETENER_DP_COST)):
        help_text = help_text.replace(token, str(int(value)))
    return help_text


_KEY_HINT_TOKEN = re.compile(r"⟨KEY_([A-Z])(?:_(\d))?⟩")


def _key_hint_figures(help_text: str) -> str:
    """S14G-16 (Pre-Deploy S14h part 2, October 26, 2026): the reference's screen
    keys, said ONCE. The manual printed "press G" / "press T, then 8" / "(D)" as
    bare keys — but the command line keeps the caret after nearly every reply, so
    a bare letter types into it; only Alt+<letter> works while typing
    (`main.gd::_SCREEN_HOTKEYS`). Each key in the reference's source is a token,
    `⟨KEY_T⟩` or `⟨KEY_T_8⟩` (the ledger's eighth book), swapped here for
    `counsel.key_hint` — the one sentence every backend pointer shares.

    S14G-13 (same day): `⟨WAR_BANNER⟩` is the war panel's place, `counsel.WAR_BANNER`
    ("open the war banner on the left" — the panel is at the lower RIGHT)."""
    from backend.ai.counsel import WAR_BANNER, key_hint
    help_text = _KEY_HINT_TOKEN.sub(
        lambda m: key_hint(m.group(1), then=m.group(2) or ""), help_text)
    return help_text.replace("⟨WAR_BANNER⟩", WAR_BANNER)


# PB-2 (the release build, Sept 23 2026): spliced into `help` only when debug
# mode is on, so a player's reference never lists orders that answer "not
# available in this build".
DEBUG_HELP_BLOCK = """DEBUG COMMANDS (for testing):
  /debug counter_punch <marshal> - Enable free attack
  /debug restless <marshal>      - Trigger restlessness
  /debug cavalry <marshal>       - Toggle 2-tile attacks
  /debug hold <marshal>          - Enable Immovable

"""
_MISSIONS_HELP_ORDER = ("IMPROVE_RELATIONS", "COURT_NATION", "REASSURE_ALLY",
                        "UNDERMINE_ALLIANCE", "GATHER_INTEL")


def _missions_help_block(world) -> str:
    """The `missions` entry of the help's Cabinet block (IQ-4 §3.3)."""
    from backend.ai.counsel import key_hint
    from backend.display_names import MISSION_ROW_DISPLAY
    from backend.game_logic.diplomatic_dialogue import (
        MISSION_DP_COSTS, mission_effect_text,
    )
    lines = [
        "  missions   - F1, a court, then its mission row. Talleyrand goes in",
        "               person and works every turn you can pay him; one",
        "               mission at a time.",
    ]
    for mission_type in _MISSIONS_HELP_ORDER:
        name = MISSION_ROW_DISPLAY.get(mission_type, mission_type)
        dp = int(MISSION_DP_COSTS.get(mission_type, 1))
        qualifier = ""
        if mission_type == "REASSURE_ALLY":
            qualifier = " (a full alliance only)"
        lines.append(f"                 {name} - {dp} DP a turn{qualifier}")
        lines.append(f"                   {mission_effect_text(world, mission_type, short=True)}")
    lines += [
        "               Relations drift 1 a turn toward the calm band (a truce",
        "               thaws faster); the court he courts does not cool while",
        "               he is there. Sending a proposal takes him away: the",
        "               mission costs nothing and earns nothing until he",
        "               returns. Watch it in the Strategic Ledger's Orders tab",
        # S14G-16: "(T)" was a bare key (and the wrong one — the tab is the
        # ledger's sixth book); the key through `counsel.key_hint`.
        f"               (press {key_hint('T', then='6')}) or on its",
        "               notice; recall him from either, free.",
    ]
    return "\n".join(lines) + "\n"


# RS-13 (Score Finish Step 2 reserve, Oct 2 2026): an attack pressed through
# an objection prints its muster. False = it opens straight onto the combat
# lines with no odds text, as shipped.
THE_PRESSED_ATTACK_PRINTS_ITS_MUSTER = True


# DDB-41: the words that withdraw an objected order at no cost.
OBJECTION_CANCEL_WORDS = frozenset({"cancel", "withdraw"})


def the_literal_buff_expires_with_the_turn() -> bool:
    """GRD-33 (ruled November 17, 2026 under the user's delegation — "it
    expires at the turn's end (Iron Resolve's no-banking)"; built in row IC's
    IC-8 with WS-12, the same code): the literal marshal's ambiguity buff
    (`strategic_combat_bonus` / `strategic_defense_bonus`, +5 to +15%) is
    cleared as the turn advances. Before, a literal man ordered "fortify"
    crisply kept +15% attack until his next attack, however many turns later,
    and kept it through a rout. One line to reverse: return False."""
    return True


def _the_turn_waits_for_the_hand(execute_end_turn):
    """Row FUN, FUN-B4 ("the hand on the defence"): End Turn first fights the
    whole turn AHEAD on a copy of the board; where it comes to a key battle the
    player's marshal leads — as attacker or as defender — the battle waits for
    his card and nothing of the turn has happened (`battle_hand.through_the_
    turn`). A decorator around the WHOLE body, so the body's head (its gates,
    the materiel window, the "before" of the turn) runs on the copy first and
    on the real board once, and the body stays a driver (CODE-2a). With the
    seam down — or outside a played campaign whose field fights — it is the
    body, byte for byte."""
    import functools

    @functools.wraps(execute_end_turn)
    def wrapper(self, command, game_state):
        from backend.game_logic import battle_hand as _battle_hand
        return _battle_hand.through_the_turn(execute_end_turn, self, command, game_state)
    return wrapper


class MetaExecutor:
    """Handles meta-game actions: end_turn, status, help, debug, cheat, objection responses."""

    def __init__(self, parent_executor):
        self._executor = parent_executor

    @_the_turn_waits_for_the_hand            # FUN-B4: a key battle of his in the turn waits for his card
    def _execute_end_turn(self, command: Dict, game_state: Dict) -> Dict:
        """
        End turn early, skipping remaining actions.

        Uses TurnManager to:
        1. Process ENEMY AI TURNS (all enemy nations take actions)
        2. Carry out the player's standing orders, and count the men on a
           task to prove themselves
        3. Process tactical states (drill, fortify, retreat)
        4. Advance turn
        """
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state"}

        # Only hard-stop dialogues (commitment_paradox, alias: alliance_paradox, force_declare_war) block end-turn.
        # Current-turn offers use a client-side confirmation gate instead.
        if world.dialogue_manager.is_hard_stop():
            dialogue = world.pending_diplomatic_dialogue
            option_labels = [f"[{i+1}] {o['label']}" for i, o in enumerate(dialogue.get("options", []))]
            options_text = "  ".join(option_labels)
            return {
                "success": False,
                "message": f"You must respond to the diplomatic matter before ending the turn. {options_text}",
                "awaiting_diplomatic_response": True,
                "diplomatic_dialogue": dialogue,
            }

        # Row FUN, FUN-B2 (the belt; the executor's gate comes first): a battle
        # that waits for the player's word is not ended over.
        from backend.game_logic import battle_hand as _battle_hand
        if _battle_hand.waits(world):
            return {"success": False, "message": _battle_hand.waits_line(world), "battle_waits": True}

        # PT-6: Warn about unused AP (informational — turn still ends)
        ap_warning = ""
        if world.actions_remaining > 0:
            ap_warning = f" (Warning: {_plural(int(world.actions_remaining), 'action')} unused)"

        # V2a: Capture mild concerns BEFORE end_turn clears them
        # (advance_turn resets mild_concerns_this_turn at start)
        saved_mild_concerns = [c.copy() for c in world.mild_concerns_this_turn]

        # Capture gold spending BEFORE advance_turn clears it
        saved_gold_spent = world.gold_spent_this_turn.copy()

        # F6 fix: snapshot the treasury BEFORE turn processing so the turn-end
        # "Net" is the TRUE change (region income - upkeep + admin bonus + trade +
        # vassal tribute + treaty/settlement clauses), not just income - upkeep.
        # Previously three surfaces each showed a different partial net and none
        # reconciled to the actual 800 -> 4,252 style jump.
        treasury_before_turn = world.nation_gold.get(world.player_nation, 0)
        # PT-C4: open the materiel window at exactly the same instant. The
        # EC-W3 Butcher's Bill mutates the treasury directly and declares no
        # component, so the enemy phase's copy landed inside this window and
        # vanished into the `Other` residual — the one term that keeps the
        # banner arithmetically true while explaining nothing. Reset HERE,
        # not in `advance_turn`: the enemy phase runs BEFORE it
        # (`turn_manager.end_turn` :222 vs :292), so resetting there would
        # wipe the very charges this window is meant to name.
        # TURN-2 (T0-B's residue fix; the review's F2): on the RESUMED call the
        # world stands as it did before the failed advance — AFTER the enemy
        # phase — so the turn's "before" figures must be the FIRST attempt's,
        # kept on the world in `_end_turn_window` when the close raised, and
        # the materiel window, already holding the enemy phase's charges, is
        # not emptied again. Private transients; cleared on a successful close.
        _window = (getattr(world, "_end_turn_window", None)
                   if getattr(world, "_advance_failed", False) else None)
        if isinstance(_window, dict):
            saved_mild_concerns = _window["mild_concerns"]
            saved_gold_spent = _window["gold_spent"]
            treasury_before_turn = _window["treasury_before"]
        else:
            world.materiel_spent_this_turn = {}

        # Use TurnManager to process everything including ENEMY AI
        from backend.game_logic.turn_manager import TurnManager
        turn_manager = TurnManager(world, executor=self._executor)
        # Row PW "Plain Words": the board as End Turn is pressed (who holds
        # what, who stands where) — the "before" of what changed for the
        # player while the turn turned. A resumed close has no honest one.
        from backend.game_logic import while_you_waited as _while_you_waited
        _before_the_turn = _while_you_waited.before(
            world, bool(getattr(world, "_advance_failed", False)))
        # Row FUN, FUN-4: the report's head compares with the courts as End
        # Turn is pressed (at war with him, in the league, an ultimatum
        # waiting). A resumed close has no honest "before" either.
        from backend.game_logic import turn_head as _turn_head
        _turn_head_before = (None if getattr(world, "_advance_failed", False)
                             else _turn_head.before(world))
        try:
            turn_result = turn_manager.end_turn(game_state)  # Pass game_state for enemy AI
        except Exception:
            # TURN-2: the close raised (the world already restored inside
            # `advance_turn`) — keep this attempt's window for the resumed call.
            world._end_turn_window = {
                "mild_concerns": saved_mild_concerns,
                "gold_spent": saved_gold_spent,
                "treasury_before": treasury_before_turn,
            }
            raise
        world._end_turn_window = None
        # Row PW: ... and what changed (`while_you_waited.digest`: the
        # provinces lost and won with their causes, his battles, the enemies
        # now beside him). A reading; nothing is written to the world.
        _while_you_waited.attach(turn_result, world, _before_the_turn,
                                 turn_result.get("enemy_phase"), turn_result.get("tactical_events"))

        # RR6-X3: the store learns what the enemy-phase dialog SHOWS — before
        # the morning dispatch and the autosave read it. The dialog's own fog
        # predicate, so the store and the dialog cannot disagree.
        if turn_result.get("enemy_phase"):
            from backend.game_logic.enemy_phase_fog import shown_enemy_phase
            from backend.game_logic.intel_surfaces import record_shown_sightings
            record_shown_sightings(
                world, shown_enemy_phase(turn_result["enemy_phase"], world))

        # C3: If turn was already ended by auto-advance, turn_ended == next_turn.
        # Show the current turn info instead of a confusing "Turn N ended. Turn N begins!"
        if turn_result["turn_ended"] == turn_result["next_turn"]:
            return {
                "success": True,
                "message": f"Turn {world.current_turn} is already underway!",
                "events": [],
                "action_summary": world.get_action_summary(),
                "game_state": world.get_filtered_game_state_summary(),
            }

        # Build message — enemy phase text and turn events removed from terminal
        # (enemy phase shown in popup dialog, turn events absorbed into Morning Dispatch)
        message = f"Turn {turn_result['turn_ended']} ended.{ap_warning} Turn {turn_result['next_turn']} begins!"
        if turn_result.get("resumed"):
            # TURN-2 (T0-A, November 6, 2026): the close had failed after Europe
            # moved; this End Turn finished it without replaying the enemy phase.
            message += (" (The turn's close had failed last time; it has been"
                        " finished now — Europe's moves were kept, not replayed.)")

        enemy_phase = turn_result.get("enemy_phase")
        tactical_events = turn_result.get("tactical_events", [])

        # FINAL-7: Filter tactical events by fog — only show events the player can see
        tactical_events = _filter_tactical_events_by_fog(tactical_events, world)

        # (Row IC, Session 2b: the block added to the message here — what a
        # French marshal did on the enemy's decision logic — went with that
        # engine. A man on his task to prove himself reports in the standing
        # orders' rows and the turn's events.)

        # ════════════════════════════════════════════════════════════
        # FINANCIAL SUMMARY (Phase 6.2.G)
        # Show income/upkeep/net after turn processing
        # ════════════════════════════════════════════════════════════
        nation = world.player_nation
        # EB review [1]: prefer the APPLIED income-phase result the turn
        # just ran (stored transiently by _advance_turn_internal) — a
        # recompute here reads the POST-income treasury, so every
        # treasury-fraction figure (Charges of Empire) showed a number
        # that was never charged. Fallback recompute covers loaded saves
        # and any path that did not run the phase.
        income_data = (getattr(world, "_income_phase_results", None) or {}).get(nation) \
            or world.calculate_turn_income(nation)
        # Prefer the APPLIED upkeep breakdown too (rides the phase result as
        # "upkeep_data") — a recompute reads nation_bankruptcy_turns AFTER
        # _update_bankruptcy mutated it, so a bankruptcy-flip turn showed an
        # upkeep that was never charged (Aug 2026 health-check audit).
        upkeep_data = income_data.get("upkeep_data") \
            or world.calculate_turn_upkeep(nation)
        # Admin bonus was already applied during process_income_phase in advance_turn
        # Use 0 here since AP was already consumed/saved
        treasury = world.nation_gold.get(nation, 0)

        # Add financial report to message
        income_val = income_data["income"]
        upkeep_val = upkeep_data["total"]
        # ES-2 (S6): occupation is its own Net component (income is gross)
        occupation_val = int(income_data.get("occupation", 0))
        # EC-W1: hostile-presence suspension is its own Net component
        contributions_val = int(income_data.get("contributions", 0))
        # EB-5a: requisitions from disrupted enemy provinces (positive)
        requisitions_val = int(income_data.get("requisitions", 0))
        # EB-2: the overseas/colonial pool (positive)
        overseas_val = int(income_data.get("overseas", 0))
        # EB-1: the Charges of Empire (absorbs EC-W2's War Effort)
        state_charges_val = int(income_data.get("state_charges", 0))
        # ES-7 (S7): estate redirect is its own Net component too
        dotation_val = int(income_data.get("dotation_skim", 0))
        # ES-7 second pass (§0.6.8): the rente bill is its own Net component
        rente_val = int(income_data.get("rente_cost", 0))
        # SR-5r RF-1: the upkeep of the laws in force ("Laws")
        laws_val = int(income_data.get("laws", 0))
        # EC-U2: infrastructure maintenance is its own Net component too
        infrastructure_val = int(income_data.get("infrastructure", 0))
        # DEF-5 naval: the Admiralty (war ship upkeep) + the blockade's
        # trade suspension are their own Net components too
        admiralty_val = int(income_data.get("admiralty", 0))
        blockade_val = 0
        if getattr(world, "fleets", None):
            from backend.game_logic.naval import blockade_trade_loss
            blockade_val = int(blockade_trade_loss(world).get(nation, 0))
        spent_val = saved_gold_spent.get(nation, 0)
        # EA-1 (October 5, 2026): the recurring transfers — sponsorships, the
        # paymaster's subsidy, London's Congress subsidy — as the engines
        # moved them this advance. Named, and taken out of `Other`.
        from backend.game_logic.instruments import subsidies_for
        subsidies_val = int(subsidies_for(world, nation, applied=True)["net"])
        # EA-4: the Continental System's debit on our trade, named.
        cs_val = int(((getattr(world, "_applied_income_transfers", None) or {})
                      .get("continental_system") or {}).get(nation, 0))
        # F6 fix: Net is the ACTUAL treasury change from turn processing (income
        # phase already applied all sources). "Other" surfaces the reconciling
        # remainder — vassal tribute, trade income, admin bonus, treaty clauses —
        # so Income - Occupation - Contributions - War Effort - Dotations -
        # Rentes - Infrastructure - Upkeep + Other == Net == the real delta.
        net_val = treasury - treasury_before_turn
        # PT-C4: the Butcher's Bill charged during turn processing is INSIDE
        # this window, so it is named here and removed from the residual.
        materiel_val = int(getattr(world, "materiel_spent_this_turn", {})
                           .get(nation, 0))
        other_val = net_val - (income_val + requisitions_val + overseas_val
                               + subsidies_val - cs_val
                               - occupation_val - contributions_val
                               - state_charges_val - dotation_val
                               - rente_val - laws_val - infrastructure_val
                               - admiralty_val - blockade_val - upkeep_val
                               - materiel_val)
        net_sign = "+" if net_val >= 0 else ""
        spent_str = f" | Spent: {spent_val}g" if spent_val > 0 else ""
        other_str = ""
        if other_val != 0:
            other_str = f" | Other: {'+' if other_val >= 0 else ''}{other_val}g"
        occupation_str = f" | Occupation: -{occupation_val}g" if occupation_val > 0 else ""
        contributions_str = f" | Contributions: -{contributions_val}g" if contributions_val > 0 else ""
        requisitions_str = f" | Requisitions: +{requisitions_val}g" if requisitions_val > 0 else ""
        overseas_str = f" | Overseas: +{overseas_val}g" if overseas_val > 0 else ""
        subsidies_str = (f" | Subsidies: {'+' if subsidies_val > 0 else ''}{subsidies_val}g"
                         if subsidies_val != 0 else "")
        if cs_val > 0:
            subsidies_str += f" | Continental System: -{cs_val}g"
        state_charges_str = f" | Charges of Empire: -{state_charges_val}g" if state_charges_val > 0 else ""
        dotation_str = f" | Dotations: -{dotation_val}g" if dotation_val > 0 else ""
        rente_str = f" | Rentes: -{rente_val}g" if rente_val > 0 else ""
        laws_str = f" | Laws: -{laws_val}g" if laws_val > 0 else ""
        infrastructure_str = f" | Infrastructure: -{infrastructure_val}g" if infrastructure_val > 0 else ""
        admiralty_str = f" | Admiralty: -{admiralty_val}g" if admiralty_val > 0 else ""
        blockade_str = f" | Blockade: -{blockade_val}g" if blockade_val > 0 else ""
        materiel_str = f" | Materiel: -{materiel_val}g" if materiel_val > 0 else ""
        # ES-3 (S5): surface the over-limit surcharge inside the upkeep figure.
        # EC-U3: the Grande Armée premium is part of that surcharge — name it
        # separately so a France paying a big army-size premium sees why.
        surcharge_val = int(upkeep_data.get("surcharge", 0))
        grande_val = int(upkeep_data.get("grande_armee", 0))
        # EAD-1: campaign pay is part of the surcharge — named, like the
        # Grande Armée premium.
        campaign_val = int(upkeep_data.get("campaign_pay", 0) or 0)
        over_limit_val = surcharge_val - grande_val - campaign_val
        if grande_val > 0 or campaign_val > 0:
            parts = []
            if over_limit_val > 0:
                parts.append(f"{over_limit_val}g over-limit")
            if grande_val > 0:
                parts.append(f"{grande_val}g Grande Armée")
            if campaign_val > 0:
                parts.append(f"{campaign_val}g campaign pay")
            surcharge_str = f" (incl. {', '.join(parts)})"
        elif surcharge_val > 0:
            surcharge_str = f" (incl. {surcharge_val}g over-limit)"
        else:
            surcharge_str = ""
        # PT-C3: Upkeep was the ONE subtractive term printed bare, sitting
        # mid-line between nine explicitly-negative siblings — so it read as
        # an addition. (`Income:` is unsigned too and stays that way: it is
        # the positive base the line opens on, not a term in a signed run.)
        message += f"\n\nIncome: {income_val}g{requisitions_str}{overseas_str}{subsidies_str}{occupation_str}{contributions_str}{state_charges_str}{dotation_str}{rente_str}{laws_str}{infrastructure_str}{admiralty_str}{blockade_str}{materiel_str} | Upkeep: -{upkeep_val}g{surcharge_str}{other_str} | Net: {net_sign}{net_val}g{spent_str} | Treasury: {treasury:,}g"

        if world.nation_bankruptcy_turns.get(nation, 0) > 0:
            bk_turns = world.nation_bankruptcy_turns[nation]
            message += f"\nWARNING: Bankrupt for {bk_turns} turn{'s' if bk_turns > 1 else ''}!"

        # SR-5r RF-4b (REFORMS_SPEC §8 "The forecast"): the lapse the
        # ledger's own projection foresees for THIS new turn's end — the one
        # source the LAWS tab and the dispatch read too.
        from backend.game_logic.reforms import lapse_forecast
        law_forecast = lapse_forecast(world, nation)
        if law_forecast:
            message += f"\nTHE LAWS: {law_forecast['line']}"

        # Build turn_end event for Godot's _display_turn_change
        bk_turns = int(world.nation_bankruptcy_turns.get(nation, 0))
        turn_end_event = {
            "type": "turn_end",
            "old_turn": int(turn_result.get("turn_ended", world.current_turn - 1)),
            "new_turn": int(turn_result.get("next_turn", world.current_turn)),
            "income": int(income_data.get("income", 0)),
            "occupation": int(occupation_val),
            "contributions": int(contributions_val),
            "requisitions": int(requisitions_val),
            "overseas": int(overseas_val),
            "subsidies": int(subsidies_val),
            "continental_system": int(cs_val),
            "state_charges": int(state_charges_val),
            "dotation_skim": int(dotation_val),
            "rente_cost": int(rente_val),
            "laws": int(laws_val),
            "law_forecast": law_forecast,
            "admiralty": int(admiralty_val),
            "blockade": int(blockade_val),
            # PT-C4 / EC-U2 mirror (Aug 2026 health-check audit): both were
            # named in the text banner and subtracted from `other`, but never
            # keyed on the event — so main.gd's line sum could not reconcile
            # to Net.
            "materiel": int(materiel_val),
            "infrastructure": int(infrastructure_val),
            "upkeep": int(upkeep_val),
            "other": int(other_val),
            "spent": int(spent_val),
            "net": int(net_val),
            "treasury": int(treasury),
            "bankruptcy_turns": bk_turns,
        }
        # IQ-2: a collapsed realm gets ONE line under the finances, and the
        # event carries the same fact for the client (shared with auto-advance).
        collapse_fields = collapse_turn_end_fields(world)
        turn_end_event.update(collapse_fields)
        if collapse_fields.get("collapse_line"):
            message += f"\n{collapse_fields['collapse_line']}"
        # Fog-filter the response `events` array too — it was rebuilt from the RAW
        # turn result, so it shipped enemy fortify/drill/retreat state for fogged
        # provinces even though the sibling `tactical_events` key was filtered.
        # The filter keeps player events, player-neutral alerts (capital proximity),
        # and player-marshal strategic/cannon entries, dropping only fogged enemy
        # tactical state. (R5 — same single-source filter used at line 182.)
        events = [turn_end_event] + _filter_tactical_events_by_fog(
            turn_result.get("events", []), world)

        # Hoist battle_report from tactical events (e.g. auto-charge) to result level
        # so Godot's _display_berthier_report() can find it at response.battle_report
        tactical_battle_report = None
        for te in tactical_events:
            if te.get("battle_report") and not tactical_battle_report:
                # Use first battle report found (auto-charge is typically the only one)
                tactical_battle_report = te["battle_report"]
        # WO-41: ONE hoist rule shared with the auto-advance path
        # (`executor.py`), which used to hoist battle_report only.
        from backend.commands.disobedience import hoist_tactical_redemption
        tactical_redemption = hoist_tactical_redemption(tactical_events, world)

        # Build result with all data for frontend
        result = {
            "success": True,
            "message": message,
            "events": events,
            "tactical_events": tactical_events,  # Full event objects, not just messages
            "enemy_phase": enemy_phase,
            # Aug 30, 2026 review: the PT-F1 seam documented thirty lines
            # below, one key short. `TurnManager.end_turn` returns
            # `turn_ended` (the turn the enemy phase ran IN) and this fresh
            # dict hand-copied a fixed key set that omitted it — so no
            # executor has ever produced it, and the client's enemy-phase
            # dialog fell back to the already-incremented `current_turn`,
            # titling last turn's report with next turn's number.
            "turn_ended": turn_result.get("turn_ended"),
            "new_state": game_state
        }
        if tactical_battle_report:
            result["battle_report"] = tactical_battle_report
        if tactical_redemption:
            result["redemption_event"] = tactical_redemption

        # 4C-5: Include game_over/victory keys from victory_check (non-auto-advance path)
        if turn_result.get("victory_check", {}).get("game_over"):
            result["game_over"] = True
            result["victory"] = turn_result["victory_check"].get("result")
        # GE-1: the endings stamped this turn ride the result (the Fall,
        # the Verdict, a Humbled Peace ratified in transit), and the
        # message names them — the reason text was otherwise lost here.
        if turn_result.get("ending"):
            result["ending"] = turn_result["ending"]
            result["endings_recorded"] = list(
                turn_result.get("endings_recorded") or [])
            for _ending in result["endings_recorded"]:
                _line = f"{_ending.get('title')}: {_ending.get('cause_line')}"
                if _ending.get("tier_title"):
                    _line += f" — {_ending.get('tier_title')}"
                result["message"] = f"{result.get('message') or ''}\n{_line}".strip()

        # Add Strategic Order Reports (Phase 5.2-C)
        strategic_reports = turn_result.get("strategic_reports", [])
        if strategic_reports:
            result["strategic_reports"] = strategic_reports

        # ══════════════════════════════════════════════════════════════
        # PT-F1, THE SEAM. `_execute_end_turn` does not forward
        # `turn_result` — it builds a FRESH dict above and hand-copies a
        # fixed key set, of which this was not one. So the payload
        # `TurnManager.end_turn` stamps was produced and then destroyed
        # one frame later, and `main.py`'s forward could never fire.
        #
        # Found by the review fleet, and it is this row's own lesson
        # again: PT-F1's five pins asserted the producer, the forwarder
        # and the renderer as SOURCE TEXT, in three separate files, and
        # nothing exercised the joint between them. `TestF1ReachesTheClient`
        # now drives a real end turn.
        # ══════════════════════════════════════════════════════════════
        if turn_result.get("jealousy_attacks"):
            result["jealousy_attacks"] = turn_result["jealousy_attacks"]

        # Row PW: what changed for the player while the turn turned
        # (`while_you_waited.digest` — the report's first word).
        if turn_result.get("while_you_waited"):
            result["while_you_waited"] = turn_result["while_you_waited"]

        # Row FUN, FUN-4 "the turn diet": the report's head — five lines at
        # most, the rest folded beneath them (`turn_head.build`). Both End
        # Turn roads carry it (`main._apply_command_result_layers`).
        _head = _turn_head.build(world, turn_result, _turn_head_before)
        # Row FUN, FUN-4: a system that first touched France while the turn
        # turned wakes (`wake.tick` latches it) and says so in one line of
        # the report's head; with no head, the line rides as `woke`.
        from backend.game_logic import wake as _wake
        _woke = _wake.tick(world, int(turn_result.get("turn_ended", world.current_turn) or 0))
        if _woke and _head:
            _head = _turn_head.with_woke(_head, _woke)
        elif _woke:
            result["woke"] = [w["text"] for w in _woke]
        if _head:
            result["turn_head"] = _head
        # Row FUN, FUN-4: the turn told on the map — the report's own rows,
        # each at its province, kept until the next End Turn (`turn_marks`).
        from backend.game_logic import turn_marks as _turn_marks
        _own = _while_you_waited.own_battles(turn_result)
        _turn_marks.stamp(world, turn_result.get("while_you_waited"), _head,
                          turn_result.get("enemy_phase"), _own["first"] + _own["after"])

        # V2a: Include saved mild concerns (captured before advance_turn cleared them)
        if saved_mild_concerns:
            result["mild_concerns"] = saved_mild_concerns

        # Phase 6.2.F: Occupation may complete during turn resolution, triggering capture choice
        if world.pending_capture_choice:
            result["pending_capture_choice"] = True
            result["capture_data"] = world.pending_capture_choice

        # Morning Dispatch — Berthier's turn-start briefing (Phase 6.5)
        # Tactical events absorbed into dispatch's TURN EVENTS section
        from backend.game_logic.dispatch import build_morning_dispatch
        lapsed_offers = turn_result.get("lapsed_offers", [])
        result["morning_dispatch"] = build_morning_dispatch(
            world, tactical_events, lapsed_offers=lapsed_offers
        )
        if lapsed_offers:
            result["lapsed_offers"] = lapsed_offers

        # Autosave at start of new turn (non-blocking — don't fail if autosave fails)
        from backend.save_manager import autosave
        _saved = autosave(world)
        # UI-5: the receipt rides the end-turn result (a lesson's skipped
        # slot and a failed write both read False).
        result["autosaved"] = bool(
            isinstance(_saved, dict) and _saved.get("success")
            and not _saved.get("skipped"))
        result["autosave_label"] = (str(world.get_calendar_label() or "")
                                    or f"Turn {int(world.current_turn)}")
        # ⚠ FA-S15-2: the `print("Autosave warning: ...")` that stood here
        # is DELETED, not moved beside a third copy. The failure is now
        # announced inside `save_manager.autosave` itself, so this call site
        # and every future one inherit the rail notice for free.

        return result

    def _apply_grouchy_ambiguity_buff(self, marshal, ambiguity: int, strategic_score: int, action: str):
        """
        Apply combat buff to literal marshals based on order clarity.
        Phase 5.2: Ambiguity thresholds → combat bonus on attack AND defense.
        Also triggers Precision Execution if conditions met.

        WS-12: `ambiguity` and `strategic_score` are the FAST parser's own
        (the caller's rule) — never a number a model wrote. GRD-33: the buff
        is for the turn it is given in (`the_literal_buff_expires_with_the_
        turn`; `WorldState._process_tactical_states` clears it).
        """
        COMBAT_ACTIONS = ["attack", "charge", "defend", "fortify"]

        # Ambiguity-scaled combat buff (attack + defense)
        if ambiguity <= 20:
            bonus = 15
        elif ambiguity <= 40:
            bonus = 10
        elif ambiguity <= 60:
            bonus = 5
        else:
            bonus = 0

        if bonus > 0 and action in COMBAT_ACTIONS:
            marshal.strategic_combat_bonus = bonus
            marshal.strategic_defense_bonus = bonus

        # Precision Execution: ambiguity <= 20 AND strategic_score > 60
        if ambiguity <= 20 and strategic_score > 60:
            marshal.precision_execution_active = True
            marshal.precision_execution_turns = 3

    def _execute_status(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute status command — returns Berthier's Intelligence Report (Session 34A).

        Reads the intel store and produces a fog-filtered status view.
        Free action (0 AP cost).
        """
        from backend.intel_report import generate_intel_report
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No world state"}

        # FA slice 7 (FA-D25): a classified FACT question is answered in one
        # line by the question desk, fog-honestly; anything it cannot answer
        # falls through to the full report.
        question = command.get("question")
        if question and str(question.get("kind") or "") == "compound":
            # DDB-45: "how strong is Mack and where is Vienna" — each part
            # answered on its own line, in the order asked.
            lines = [self._answer_one_question(part, game_state, world)
                     for part in (question.get("parts") or [])]
            return {"success": True, "free_action": True,
                    "message": "\n".join(line for line in lines if line),
                    "question_answered": True}
        if question:
            from backend.ai.question_desk import (answer_board_question,
                                                  answer_question)
            answer = answer_question(world, question)
            if not answer:
                # CX-2: the board kinds — the treasury, the war score, a
                # court's design, a march's reach, an attack's muster, what
                # may be built and what it costs. `answer_question` owns the
                # five FACT kinds and returns None for these, so the order is
                # a fall-through rather than a branch and the older five can
                # never be shadowed.
                answer = answer_board_question(world, question)
            if not answer and str(question.get("kind") or "") == "unknown_name":
                # SF-CMD-1 W1: the state desk stood aside (the world knows
                # the name) — the router answers, as before the slice.
                routed = self._route_unanswered_question(
                    str(question.get("asked") or ""), game_state)
                if routed:
                    return {"success": True, "free_action": True,
                            "message": routed, "question_answered": True}
            if not answer:
                # Review round (R2-14): the report is not the answer to a
                # question the desk classified and could not resolve.
                answer = (f"I cannot say, Sire — our maps hold no entry for "
                          f"{question.get('subject') or 'that name'}.")
            out = {
                "success": True,
                "free_action": True,
                "message": answer,
                "question_answered": True,
            }
            # SF-CMD-1 W3: the Reward desk opens the man's Reward dialog.
            if str(question.get("kind") or "") == "reward" and question.get("subject"):
                out["open_reward_for"] = str(question.get("subject"))
            return out
        report = generate_intel_report(world)
        return {
            "success": True,
            "free_action": True,
            "message": report["report_text"],
            "intel_report": report,
        }

    def _answer_one_question(self, question: Dict, game_state: Dict,
                             world) -> str:
        """DDB-45: one part of a compound question, answered by the desk that
        owns its kind (the five facts, then the board); a part neither desk
        takes is said so in one line, naming where its answer lies."""
        from backend.ai.question_desk import (answer_board_question,
                                              answer_question)
        if str(question.get("kind") or "") != "unanswered":
            answer = (answer_question(world, question)
                      or answer_board_question(world, question))
            if answer:
                return answer
        asked = str(question.get("asked") or question.get("subject") or "").strip()
        from backend.ai.counsel import surface_pointer
        topic = self.question_topic(asked) if asked else None
        pointer = surface_pointer(topic) if topic else None
        return (f"As to “{asked.rstrip('?').strip()}”, I cannot answer that from the "
                f"dispatches, Sire" + (f" — it is in {pointer}." if pointer else "."))


    # ── CX-2: the router ──────────────────────────────────────────────────
    # Which screen holds the answer to which kind of question. Deliberately
    # a SMALL table of subject words rather than a classifier: a wrong
    # pointer is worse than none, and the tail below is honest when no word
    # matches.
    # CRT-7 / DESK-8 (SR-3a part (ii), Sept 26 2026): matched as WHOLE
    # WORDS. As substrings, "effort" contained "fort" and `how is the war
    # effort` was pointed at the Economy tab; `who are my allies` at nothing
    # (its screen is the Diplomatic Ledger, not the Cabinet). The rows
    # below name the screen that HOLDS the answer; the war's own questions
    # go to the banner, the courts' to the ledger, the acts of state to the
    # Cabinet. Lever `THE_ROUTER_READS_WHOLE_WORDS` (False = the substring
    # scan over the pre-slice table).
    _QUESTION_TOPICS = (
        (("gold", "money", "treasury", "income", "revenue", "cost", "afford",
          "upkeep", "charge", "charges", "pay", "budget", "finance",
          "finances", "rich", "poor", "bankrupt"), "economy"),
        (("build", "depot", "fort", "forts", "fortification", "market",
          "stable", "stables", "training", "watchtower", "repair", "damage"),
         "economy"),
        (("marshal", "marshals", "general", "generals", "trust", "loyal",
          "loyalty", "glory", "grievance", "grievances", "jealous",
          "jealousy", "rival", "rivals", "estate", "estates", "rente",
          "rentes", "reward", "rewards", "commission", "promote"),
         "marshals"),
        (("effort", "exhaustion", "weariness", "weary", "exhausted",
          "ally", "allies", "alliance", "alliances", "treaty", "treaties",
          "relations", "relation", "design", "designs", "agenda", "agendas",
          "court", "courts", "coalition"), "courts"),
        (("war", "wars", "enemy", "enemies", "fighting", "score", "winning",
          "losing", "armistice", "truce"), "war"),
        (("peace", "envoy", "envoys", "diplomat", "diplomats", "talleyrand",
          "vassal", "vassals", "tribute", "autonomy", "propose", "proposal",
          "offer", "negotiate"), "diplomacy"),
        (("fleet", "fleets", "ship", "ships", "navy", "naval", "blockade",
          "sail", "admiral", "admiralty", "crossing", "crossings", "strait",
          "landing", "expedition"), "admiralty"),
        # SR-5r RF-4b: the laws of state — the Strategic Ledger's Laws tab.
        (("law", "laws", "reform", "reforms", "enact", "repeal", "staff",
          "decree", "decrees"), "laws"),
        # SR-7d: the doctrines live on the Generals screen with the marshals.
        (("doctrine", "doctrines"), "marshals"),
        (("order", "orders", "standing", "march", "pursue", "cancel",
          "halt"), "orders"),
        (("supply", "supplies", "manpower", "recruit", "recruits", "levy",
          "pool", "conscript", "conscripts", "reinforce", "reinforcements"),
         "forces"),
        (("happened", "last turn", "yesterday", "history", "chronicle",
          "gazette", "moniteur", "news"), "gazette"),
        (("fail", "failed", "refuse", "refused", "rejected", "why"), "log"),
    )
    _QUESTION_TOPICS_LEGACY = (
        (("gold", "money", "treasury", "income", "revenue", "cost", "afford",
          "upkeep", "charge", "pay", "budget", "finance", "rich", "poor",
          "bankrupt"), "economy"),
        (("build", "depot", "fort", "market", "stable", "training",
          "watchtower", "repair", "damage"), "economy"),
        (("marshal", "general", "trust", "loyal", "glory", "grievance",
          "jealous", "rival", "estate", "rente", "reward", "commission",
          "promote"), "marshals"),
        (("war", "peace", "treaty", "ally", "alliance", "coalition",
          "enemy", "envoy", "court", "diplomat", "talleyrand", "vassal",
          "tribute", "autonomy", "design", "agenda"), "diplomacy"),
        (("fleet", "ship", "navy", "naval", "blockade", "sail", "admiral",
          "crossing", "strait", "landing", "expedition"), "admiralty"),
        (("order", "standing", "march", "pursue", "cancel", "halt"),
         "orders"),
        (("supply", "manpower", "recruit", "levy", "pool", "conscript",
          "reinforce"), "forces"),
        (("happened", "last turn", "yesterday", "history", "chronicle",
          "gazette", "moniteur", "news"), "gazette"),
        (("fail", "failed", "refuse", "refused", "rejected", "why"), "log"),
    )
    THE_ROUTER_READS_WHOLE_WORDS = True

    @classmethod
    def question_topic(cls, asked: str) -> Optional[str]:
        """The router's ONE read: the first topic whose word appears in
        `asked` as a whole word (a multi-word entry as a phrase). None when
        no row claims the question."""
        import re as _re
        lowered = (asked or "").lower()
        if not cls.THE_ROUTER_READS_WHOLE_WORDS:
            for words, topic in cls._QUESTION_TOPICS_LEGACY:
                if any(word in lowered for word in words):
                    return topic
            return None
        for words, topic in cls._QUESTION_TOPICS:
            for word in words:
                if _re.search(r"(?<![a-z])" + _re.escape(word) + r"(?![a-z])", lowered):
                    return topic
        return None

    def _route_unanswered_question(self, asked: str, game_state: Dict):
        """Berthier's honest answer to a question the desk cannot take.

        Three parts, and the second is the one that matters: *what he CAN
        tell you*. The counsel is the same `ai/counsel.what_can_i_do` the
        board desk's `options` kind and Berthier's own shrug read, so the
        three surfaces can never propose an order one of them would refuse.
        """
        from backend.ai.counsel import (CABINET_LINE,
                                        surface_pointer, what_can_i_do)
        world = (game_state or {}).get("world")
        if world is None:
            return None
        # SR-5r RF-4b: a question that NAMES one of the court's laws is
        # answered with it ("what does the Staff cost?") — the laws answer
        # reads the executor's own predicate and price (shown = applied).
        from backend.game_logic.reforms import law_named_in
        if law_named_in(world, getattr(world, "player_nation", ""), asked):
            from backend.ai.first_contact import answer_first_contact
            answered = answer_first_contact("laws", asked, world)
            if answered:
                return answered
        topic = self.question_topic(asked)
        pointer = surface_pointer(topic) if topic else None
        lines = ["Berthier sets down his pen. \"I cannot answer that from the "
                 "dispatches, Sire.\""]
        if pointer:
            lines.append(f"What you want is in {pointer}.")
        orders = what_can_i_do(world, getattr(world, "player_nation", None),
                               limit=4)
        if orders:
            lines.append("")
            lines.append("What I CAN do today:")
            lines.extend(f"  {order}" for order in orders)
            # S14E-X80: an attack in the list is taught with its free preview.
            from backend.game_logic.dispatch import attack_preview_hint
            hint = attack_preview_hint(orders)
            if hint:
                lines.append(hint)
        lines.append("")
        lines.append(CABINET_LINE)
        lines.append("Type 'help' for the full command reference.")
        return "\n".join(lines)

    def _execute_help(self, command: Dict, game_state: Dict) -> Dict:
        """
        Display help text with available commands and examples.

        MAINTENANCE NOTE: When adding new actions to parser.py valid_actions,
        update this help text to document them! Keep help in sync with:
        - parser.py: valid_actions list
        - executor.py: _execute_* methods
        - personality.py: PERSONALITY_TRIGGERS (for objection info)
        """
        # CX-2: a QUESTION the desk could not answer is answered in a sentence
        # and pointed at the surface that holds it, not handed the manual.
        # Ten of the twelve questions a player actually asks used to end here,
        # and the manual answers none of them — measured, it contains the
        # words `status`, `where is`, `who holds` and `how many men` zero
        # times. `help` typed on purpose still prints the reference.
        asked = (command or {}).get("question") or {}
        # Row IC, Session 3 (§8.6): a question to a marshal — "what will you
        # do?", "what do you see?", "can you take X?", "why did you…?" —
        # answered FREE in his own voice from the one pure reading
        # (`own_order.answer`); asking changes nothing in the game.
        if str(asked.get("kind") or "").startswith("own_"):
            _world = (game_state or {}).get("world")
            _man = _world.get_marshal(str(asked.get("subject") or "")) if _world is not None else None
            if _man is not None:
                from backend.game_logic import own_order as _own
                said = _own.answer(_world, _man, str(asked["kind"])[4:], str(asked.get("place") or ""))
                from backend.display_names import humanize_entity_name as _hn
                return {"success": True, "free_action": True, "question_answered": True,
                        "message": f"{_hn(_man.name)}: \"{said.get('says') or ''}\"",
                        "own_answer": said, "marshal": _man.name}
        if str(asked.get("kind") or "") == "unanswered":
            routed = self._route_unanswered_question(
                str(asked.get("asked") or ""), game_state)
            if routed:
                return {"success": True, "free_action": True,
                        "message": routed, "question_answered": True}
        # First contact (September 23, 2026): a greeting, a word for the
        # pause menu, an undo, the goal of the game — answered in a
        # sentence from the ONE source the parser routed on
        # (`ai/first_contact.py`), never with the manual.
        from backend.ai.first_contact import (FIRST_CONTACT_HELP_KINDS,
                                              answer_first_contact)
        if str(asked.get("kind") or "") in FIRST_CONTACT_HELP_KINDS:
            answered = answer_first_contact(
                str(asked.get("kind")), str(asked.get("asked") or ""),
                (game_state or {}).get("world"))
            if answered:
                return {"success": True, "free_action": True,
                        "message": answered, "question_answered": True}
        help_text = """═══════════════════════════════════════
           COMMAND REFERENCE
═══════════════════════════════════════

MILITARY COMMANDS:
  attack     - Engage enemy forces or capture region
               "Ney, attack Mack" / "attack" (nearest)
               "what if Ney attacks Mack" - the MUSTER before you commit:
               who will march, who will not and why, and the odds band.
               It costs nothing. An attack at unfavourable odds pauses
               on its muster - Commit, or Cancel at no cost. A foe out
               of reach is asked about first: pursue him (a standing
               order, 2 actions), or cancel.

  defend     - Take defensive position (+30% bonus)
               "Davout, defend" / "hold" (alias)

  move       - Move to adjacent region
               "Lannes, move to Munich"

  retreat    - Fall back toward friendly territory (FREE)
               "Ney, retreat" - Bold marshals may object!

  recruit    - Raise troops (1 admin action + gold)
               "recruit for Davout" - his corps, where he stands
               "recruit at Paris" / "recruit" - at the depot, or the
               nearest corps: a marshal must stand within reach of it
               Infantry 10k / Cavalry 5k / Artillery 3k, from the
               manpower pools. PRICING: base 200-400g, capital -25%,
               x3 AT WAR, dearer above the FORCE LIMIT, and the
               marshal's administration prices the levy (Davout -15%,
               Murat +15% - his card explains: press ⟨KEY_G⟩).
  substitutes - "buy substitutes for Ney" (1 admin action + gold)
               "purchase a levy for Ney" / "hire replacements for Ney"
               The remplacant: under the
               conscription law a called-up man could pay another
               to serve in his place. Draws NO men from the pools -
               gold alone - so it is the one purchase your TREASURY
               limits rather than your class. It is dear, and it
               grows dearer as the class empties. Two limits Berthier
               will name for you: substitutes are received only on
               ground WE hold, and a marshal in the field takes them
               in a smaller draft than one at a depot. You may buy up
               to the point where keeping the men turns punitive, and
               not a man past it. Replacements, never expansion -
               and green men dilute a veteran corps' morale.

  bombardment - Artillery fires on adjacent region (max 2/turn)
               "bombard Swabia" - Cannot fire after moving.

  garrison   - Leave detachment to defend a region (2 actions)
               Max 3 garrisons per nation. A detachment must be
               stormed: it lays down its arms below 500, and
               capitulates whole to an assault at 4:1 odds.

  enact      - Enact a law of state (1 admin action + its price)
               "enact the Staff" - the Council of State quotes the
               terms first; answer yes to enact. A law costs gold (or
               authority) once and gold every turn; a law the chest
               cannot pay lapses. The Laws tab: press ⟨KEY_T_8⟩.
  repeal     - "repeal the Code Abroad" (1 admin action, nothing refunded)
  doctrine   - "what is our doctrine?" / "what is Austria's doctrine?"
               Each great power's army has a strength and a flaw (ours:
               the corps system, and living off the land beyond the
               frontier). A reform law cures the flaw while the Staff
               stands. Ours: the Generals screen (press ⟨KEY_G⟩);
               every court's: the Nations tab (press ⟨KEY_D⟩).

TACTICAL COMMANDS:
  fortify    - Dig in for growing defense; cannot move/attack
               "Davout, fortify" (his Iron Resolve coils +8%/turn here)
  unfortify  - Abandon fortifications (immediate)
  drill      - Train for +20% attack, one charge (2 turns; Soult's
               Drillmaster finishes in 1) - "Soult, drill"
  scout      - Reconnaissance: "scout Tyrol" / "Davout, scout"
  form square - Anti-cavalry square: cavalry -40% damage, but
               artillery +50%. Breaks on any other order.
  break square - Return to line (FREE)

STANCE COMMANDS:
  aggressive - +15% attack, -10% defense ("Ney, go aggressive")
  defensive  - -10% attack, +15% defense
  neutral    - Balanced (default, FREE to return)

STRATEGIC COMMANDS (multi-turn; 2 actions, support 1 action):
  march      - "Ney, march to Vienna" - travels over several turns
  pursue     - "Murat, pursue Kutuzov" - chase across the map
  support    - "Lannes, support Ney" - march to an ally's battles (1 action)
  follow     - "Soult, follow Ney" - march with him, turn after turn, and
               to his guns; stands until cancelled (1 action)
  everyone   - "everyone fortify", "all marshals march to Swabia" - the
               order goes to every corps that can take it, in turn, each
               at its own price; a marshal who objects asks you himself
  several    - "Ney, Lannes and Murat, march to Swabia" - the same, to the men
               you name. Any order to several first shows ONE list: each
               man's order, its price, who will not go and why. Untick a
               man to leave him out; Give sends it, Esc spends nothing, and
               Take back undoes the whole order at once.
  armies     - "form the Army of Italy with Massena and Ney" - a name for a
               group of corps (free); "add Lannes to the Army of Italy",
               "remove Ney from the Army of Italy",
               "disband the Army of Italy". Then "Army of Italy,
               hold" - or press its chip beside your marshals to select them.
  war goal   - "the war goal is Vienna" / "make Mack the war goal" /
               "clear the war goal" (free): the place or the army a war
               aims at. The desk names it, the map rings it in gold, and
               the desk offers the march on it as one list.
  the army   - with the Grand Quartier General in force: "the army
               marches on Swabia", "everyone follow Napoleon" - ONE order,
               2 actions, every corps within two provinces of the Emperor, while
               your authority holds (70 and above carries the army; below 50
               the marshals march only on your own word, one by one)
  hold       - "Davout, hold Swabia" - hold ground (artillery auto-fires)
  cancel     - "cancel Ney" / "halt Ney" (1 action)
  muster     - an attack brings every corps of ours in reach to the
               field beside its lead - ask "what if Ney attacks Mack"
               first: who marches, who will not and why. It is free.

TWO ORDERS IN ONE LINE:
  then attack - "Ney, march to Swabia then attack Mack" - he marches,
               and engages the named man (or whoever holds the
               ground) on arrival. Paid once, at 2 actions.
  then fortify - "Ney, march to Lorraine then fortify" - a march
               carries ONE thing to do when he arrives: fortify,
               hold, drill or defend - done there at no further
               cost. 'move to' with such a tail is the march too.
  , then ...  - "Ney, scout Swabia, then fortify" - any other pair
               is TWO orders: the first goes out, the second is
               handed back to your command line for your seal (it
               pays its own actions when you send it). A pair whose
               second order would UNDO the first - 'fortify then
               attack Mack' - sends NOTHING: you are asked, free,
               and the order that gives both ('attack Mack then
               fortify') is offered beside your line. A march not
               yet done is named, not filled: give it when you
               mean it.
  until ...   - "Davout, hold Lorraine until Ney arrives" - a hold
               that ends when a named marshal of ours reaches him;
               also 'until relieved', 'until the battle is won',
               'for 3 turns'. 'when / once / as soon as Ney
               arrives, hold Lorraine' is read the same way and
               says so. A hold that waits for a man not on the
               board, for no turns, or for a turn behind us is
               refused, free.
  or / and    - "Davout, hold Lorraine until Ney arrives or the battle
               is won" ends on whichever comes first; 'and' means
               BOTH must land, and the Ledger ticks each off as it
               does. 'for 2 turns' counts the turn you give it.
  if ...      - "Ney, if Mack advances, fall back to Lorraine" - a
               hold where he stands that WATCHES his province and
               its neighbours: when the man you name (or 'the
               enemy') comes within reach where we can see him, he
               falls back there - or attacks, 'if the enemy comes
               within reach, attack' - at no further cost, at the
               turn's end. A fortified man leaves his works to do
               it. 'when' and 'once' are still refused.
  NOTE: orders are never held for a later turn - there is no queue.
        'hold until ...' and 'if ... fall back' are the standing
        orders; everything else you give on the morning you want it
        carried.

ECONOMY (admin actions - the new imperial economy):
  economy    - Treasury report: income, upkeep, occupation costs,
               dotations, manpower pools ("economy" / "treasury")
  build      - "build market at Paris" (1 action) - also fortification,
               stables, training ground, supply depot, watchtower
  repair     - "repair Lorraine" (1 action, 150g)
  endow      - "Endow Ney with the Duchy of Swabia" (1 action)
               Grants a CONQUERED province to a marshal as his
               ESTATE: its full income becomes his, permanently.
               First estate = 200g investiture; more are fee-free.
               Victories raise a marshal's EXPECTATION of reward -
               leave it unmet and his loyalty erodes each turn.
               Estates never pay occupation costs, and they GROW:
               an able administrator's estates (admin 8+) stabilize
               faster; a wasteful lord's (3-) decay.
  rente      - "Grant Ney a rente" (1 action) / "Revoke Ney's rente"
               The treasury alternative to land: a pension sized to
               his current shortfall. Safe from war and instantly
               available anywhere - but it costs the crown HALF
               AGAIN its face each turn, never grows, and buys no
               title. Re-grant after new victories to top it up.
               (On the Generals screen - press ⟨KEY_G⟩ - each
               marshal's card shows his reward state; its button
               “Reward — estate or rente…” lights once he has EARNED
               an unmet expectation.)

  THE IMPERIAL BOOKS (the full ledger: press ⟨KEY_T⟩):
  - Upkeep: 8g per 1,000 troops. Armies over your FORCE LIMIT pay
    up to double on the excess; the limit grows with territory.
  - Occupation: conquered provinces bleed gold by stability tier -
    secure and stabilize them to cut the bill. Homeland is free.
  - Capturing a province holding an enemy marshal's estate offers
    CONFISCATE (gold windfall + his lasting grudge) or RESPECT.

THE ADMIRALTY (the wooden wall - every order below is a button there,
with its terms, so none of it need be typed; press ⟨KEY_T_7⟩):
  build ships - Lay down ships, on THE ADMIRALTY or a yard's map
               chip (1 admin action + 400g). 2 keels/turn at most - 1 under blockade.
               New crews come aboard GREEN; only sea-time drills
               a navy. Ships are laid down in a yard we control.
  blockade   - Blockade the enemy (1 action) - the fleet closes an
               at-war enemy's ports where our ships outmatch
               hers (1.25x her fighting strength): her trade
               halves and her crews rot at anchor. A court we
               cannot outmatch is not closed, and a fleet that is
               itself blockaded does not drill. The Admiralty
               board names both, court by court.
  guard      - Recall to home waters (1 action) - cover every crossing
               that touches our own coast.
  land       - a coastal province's landing chip on the map, or
               THE ADMIRALTY's landings (2 actions) - a small
               expedition (15,000 men or fewer, embarking at one of
               our yards, or from any shore abroad or of ours across
               the water - an Irish beachhead) slips past the
               patrols at QUOTED odds; Ireland is reachable, an
               army is not. At the 1805 opening only the Guard is
               under the lift, and the Emperor does not sail - a
               newly commissioned marshal's 5,000 is the road;
               THE ADMIRALTY names him and his price.
               A neutral shore must RECEIVE us (a friend, ally or
               vassal); an enemy's needs no leave. Click a coastal
               province on the map for the landing chip.
  NOTE: an army never MARCHES over a sea crossing onto a defended enemy
        coast - while a hostile fleet that sails that sea watches the
        water, a hostile shore is taken by expedition or not at all.
        Sink the covering fleet and the crossing becomes an open ferry.
  diversion  - The Grand Diversion (1 action) - the fleet draws the
               enemy off station: succeed and the crossings she covered
               lie open two turns; fail and be brought to battle coming home.
               The odds are the fleet's readiness less 25 (45 at 70),
               and she may try it again 4 turns after the last.
  - An army cannot walk a sea crossing an enemy fleet holds - the
    map draws a closed crossing RED, an open window GOLD, and a
    DEFENDED SHORE (the water is ours, the far coast is not)
    AMBER: that shore is taken by expedition, never by marching.

DIPLOMACY - THE CABINET IS THE DOOR (press F1):
  Matters of state are conducted at the table, not by dispatch.
  Press F1 (or click “⚖ The Cabinet”) for the Cabinet: pick a
  court, and every treaty, war, mission, vassal matter and design
  lies there with its price and its odds stated.
  assess     - "Talleyrand, assess our situation" stays spoken
               (the war room - fronts, threats, counsel; free);
               "Talleyrand, assess Austria" for one nation.
  vassals    - the VASSALS tab of the Diplomatic Ledger (press
               ⟨KEY_D_6⟩)
               carries invest / autonomy / release chips per
               satellite; ceding conquered land, an autonomy jump of
               two and Subjugate (a beaten court, at war) are in the
               Cabinet's court page.
  war terms  - open ⟨WAR_BANNER⟩ and press
               “Ask what they want” to make the enemy name a price.
  THE COMPACTS - three instruments, each a row of the Cabinet
               (F1 -> the court):
  buy off    - F1 -> Prussia -> Buy Off Their Design - a court aims
               a grievance at us; gold buys its SLEEP for a term.
               The price is stated before you offer (D4 - diplomacy
               has no fog), and it is read off how badly they want
               the thing.
  sponsor    - F1 -> Prussia -> Sponsor Their Design - arm somebody
               else's grievance, per turn, for a term; the license
               (no gold) sells permission instead: the same bond, a
               cheaper coin. Talleyrand refuses to aim a design at
               ourselves.
  guarantee  - F1 -> Saxony -> Guarantee Their Borders - pledge to
               defend a border. Coveters read the pledge and want it
               less; abandon it and the grievance is ours to answer
               for.
  bid        - F1 -> the court -> Bid for Their Allegiance -
               choose 100, 250, 500 or 1,000 gold on the row, while
               a court's allegiance is in play.
  amends     - F1 -> the court -> Make Amends (a strike) or Make
               Amends for the Abandoned Alliance (a grievance),
               priced on the row; Repudiate the Bargain sits on an
               ally's page while a war bargain stands.
  NOTE: a standing compact runs its TERM. There is no cancelling
        it - war on the court, or a pledge that contradicts it,
        is a RENEGE, and Europe remembers who broke a word.

  The Diplomatic Ledger - all twenty nations of Europe, treaties,
  wars, and the Balance of Europe: press ⟨KEY_D⟩.

THE CONGRESS OF PARIS (how the reign is WON - the table of the
great powers is the Diplomatic Ledger's Congress tab; press ⟨KEY_D_7⟩):
  summon     - the Congress of Paris row atop the Cabinet (F1)
               (1 admin action + ⟨SUMMON_DP⟩ DP). It needs
               ⟨HOLD⟩ TITLED provinces - homeland, ceded by treaty, a
               client's soil, or held ⟨QUIET⟩ quiet turns - with Paris
               held, the Emperor free and no satellite on the brink.
               It cannot be undone. For ⟨TURNS⟩ turns every great power
               answers - RECOGNIZES, REFUSES, SUES, SHUT OUT or GONE -
               with its reason and its PRICE. Keep the ⟨HOLD⟩, Paris and
               the Emperor's freedom, and declare no war: on the
               last turn, with every great power won over, shut out
               or gone, the Imperial Peace is signed. Otherwise the
               Congress dissolves, and may be summoned again after
               ⟨COOLDOWN⟩ turns.
  sweetener  - F1 -> the court -> Offer Gold for Recognition -
               choose the sum on the row, at the table while the
               Congress sits (⟨SWEET_DP⟩ DP): +⟨SWEET⟩ for every 1,000
               gold, at most +⟨SWEET_CAP⟩ a court. Gold past that is not taken.
  Ask before you act - "can we summon the congress?" names every
  term still unmet, and nothing is spent.

THE EMPEROR'S DESIGNS (what the Empire is FOR - the road page atop
the Cabinet, F1 -> The Emperor's Designs):
  Three roads - the Protector of the Rhine, the Crowns of Italy, the
  Continental System - each a construction, then a seal. One
  proclamation chooses (1 admin action + 2 DP; Europe's alarm and the
  courts' relations move), and it cannot be undone: the other roads
  are forsworn. Ask "what are our designs?" - each design is named
  with what it still asks.

SCREENS & HOTKEYS:
  F1 diplomacy wizard | T strategic ledger | G marshals
  D diplomatic ledger | L campaign log | R morning dispatch
  E end turn | Tab terminal | . next marshal with nothing to do
  N Le Moniteur (the gazette)
  The letter keys act when the command line is empty and you are
  not typing; while you type, hold Alt: Alt+T, Alt+G, Alt+D,
  Alt+L, Alt+N, Alt+R (or Alt+B). Esc closes the open screen.
  On the map, every standing order is an arrow - click it to
  cancel or change the order. Ctrl-click marshals, then a
  province, to march them together on one card.

YOUR MARSHALS (press ⟨KEY_G⟩ - each card shows skills, trust, ability):
  Ney "Bravest of the Brave" - devastating assaults
  Davout "Iron Resolve" - fortified patience becomes a hammer-blow
  Soult "Drillmaster of Boulogne" - sharpens his corps in a day
  Lannes "Roland of the Army" - marches to the sound of the guns
  Murat "First Horseman of Europe" - turns routs into annihilation
  Bernadotte "Eyes on a Crown" - may not march for you at all
  Massena "Child of Victory" - hardest to kill when outnumbered
  Enemy generals carry famed abilities too - intel will name them.

GLORY AND GRIEVANCE (the ladder on the Generals screen):
  Victories earn GLORY, counted over the last 8 turns. A marshal who
  falls behind a peer starts to ENVY him - and once he does, that man
  stays his rival for as long as he is above.
  ESTATES AND RENTES CANNOT TOUCH THIS. Gold answers a marshal's
  LOYALTY; only glory answers his envy. Rewarding a jealous marshal
  is not wrong - it is simply a different quarrel.
  A grievance costs you a corps: he will not coordinate with the man
  he resents, and at the worst he will not march beside him at all.
  Watch the muster preview - it names the quarrel when it bites.
  What ENDS it is the field. An aggressive marshal needs a win against
  a real foe; a cautious one a victory won shoulder to shoulder; a
  literal one only meaningful contact with the enemy. A hard defeat
  costs glory - unless he was outnumbered, which carries no shame -
  and out-bleeding the enemy 2-to-1 earns glory even when the field is
  left undecided.
  While he is aggrieved he attacks at +15% with no marshal of yours
  counted on the field beside him. Send him alone and he fights like
  a man with something to prove.

FREE ACTIONS: help, end turn, wait, retreat, economy

RETREAT RECOVERY (2-4 turns - command skill drives The Rally):
  After retreating, marshals are demoralized.
  BLOCKED: attack, fortify, drill, scout
  ALLOWED: move, recruit, defend, wait, change stance

═══════════════════════════════════════"""
        # PB-2 (the release build): the debug commands are listed only where
        # they work — a player's `help` never teaches an order that answers
        # "disabled".
        # (`game_state` is a dict on every production road; the legacy help
        # pins hand this method the WorldState itself — read it defensively,
        # never `.get` on whatever arrived.)
        _debug_help = (bool(game_state.get("debug_mode"))
                       if isinstance(game_state, dict) else False)
        if _debug_help:
            help_text = help_text.replace(
                "RETREAT RECOVERY", DEBUG_HELP_BLOCK + "RETREAT RECOVERY", 1)

        # IQ-4 S3g: the missions, spliced after the `war terms` entry of the
        # Cabinet block — every figure the tick's own, read at call time.
        _world = game_state.get("world") if isinstance(game_state, dict) else None
        if _world is not None:
            help_text = help_text.replace(
                _MISSIONS_HELP_ANCHOR,
                _MISSIONS_HELP_ANCHOR + _missions_help_block(_world), 1)
        # DDB-49: the Congress's figures are the Congress's own (the body
        # printed "50 TITLED" while the hold reads 45), and DDB-48: the
        # ports and the System have a section, its numbers the Admiralty's.
        help_text = _congress_help_figures(help_text, _world)
        # S14G-16: the screen keys, Alt form and all, from the one helper.
        help_text = _key_hint_figures(help_text)
        help_text = help_text.replace(
            _PORTS_HELP_ANCHOR, _PORTS_HELP_ANCHOR + _ports_help_block(), 1)
        # S14E-14: the Grand Diversion's price in ships.
        help_text = help_text.replace(
            _DIVERSION_HELP_ANCHOR,
            _DIVERSION_HELP_ANCHOR + _diversion_help_block(_world) + _yard_help_block(_world) + _STRAITS_HELP, 1)

        # DDB-48: "how do I build ships?" / "help navy" — the ONE section the
        # line names. S14E-D17 / S14E-X142 (S14f p3): a "how do I …" line that
        # names NONE is answered with the SECTION INDEX (`section_index`: one
        # `help <topic>` line per section, ~700 characters), not the 22,573-
        # character manual -- the manual stays one bare `help` away. A
        # `help <topic>` the reference has no section on gets the index too
        # (S14E-X231), its head line saying so; "how does <noun> work" is the
        # same arm (S14E-X232); "what are the commands" / "list commands"
        # asks for the list itself and a bare `help` is the manual, both
        # unchanged (S14E-X233 routes the list's other nouns to this method).
        from backend.ai.help_topics import (asks_for_the_whole_reference,
                                            help_request_section,
                                            help_topic_asked,
                                            reference_section, section_for,
                                            section_index)
        _typed = str((command or {}).get("raw_command")
                     or (command or {}).get("_raw_input") or "")
        _heading = help_request_section(_typed)
        _nameless_question = False
        if _heading is None and _typed:
            from backend.ai.llm_client import _SYNTAX_QUESTION_RE
            if _SYNTAX_QUESTION_RE.match(_typed.strip()):
                _heading = section_for(_typed)
                _nameless_question = (
                    _heading is None
                    and not asks_for_the_whole_reference(_typed))
        _section = reference_section(help_text, _heading) if _heading else None
        if _section:
            return {"success": True, "free_action": True,
                    "message": (_section + "\n\nThat is the reference's "
                                "section on it, Sire - type 'help' for the "
                                "whole of it."),
                    "help_section": _heading,
                    "events": [{"type": "help", "command": "help"}]}
        _unknown_topic = (help_topic_asked(_typed)
                          if _heading is None and _typed else None)
        if _nameless_question or _unknown_topic or _heading:
            # (`_heading` with no `_section`: a topic the table names whose
            # section this build's reference does not print -- the index,
            # never the manual, for a line that asked for one thing.)
            return {"success": True, "free_action": True,
                    "message": section_index(help_text, _unknown_topic),
                    "help_section": "index",
                    "events": [{"type": "help", "command": "help"}]}

        return {
            "success": True,
            "message": help_text,
            "events": [{
                "type": "help",
                "command": "help"
            }],
            "new_state": game_state
        }

    def _execute_debug(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute debug commands for testing personality abilities and AI.

        Supported debug commands:
        - /debug counter_punch <marshal>: Set counter_punch_available = True
        - /debug restless <marshal>: Set turns_in_defensive_stance to trigger restlessness
        - /debug cavalry <marshal>: Toggle cavalry status
        - /debug hold <marshal>: Set holding_position = True
        - /debug ai_turn <nation>: Force AI turn for nation (Britain/Prussia/Austria/Saxony)
        - /debug ai_state <marshal>: Show AI evaluation for marshal
        - /debug set_retreat <marshal>: Set retreated_this_turn = True
        - /debug set_recovery <marshal> <turns>: Set retreat_recovery (0-3)
        - /debug set_strength <marshal> <amount>: Set marshal strength
        - /debug set_morale <marshal> <amount>: Set marshal morale (0-100)
        - /debug set_trust <marshal> <0-100>: Set marshal trust (for testing objections)
        - /debug set_relationship <marshal> <target> <-2 to 2>: Set relationship (-2=hostile to 2=devoted)
        - /debug set_fortified <marshal>: Toggle fortified status
        - /debug set_manpower <nation> <infantry|cavalry> <amount>: Set manpower pool

        Usage: /debug <command> <args>
        """
        # Check if debug mode is enabled
        debug_mode = game_state.get("debug_mode", False)
        if not debug_mode:
            return {
                "success": False,
                "message": "Debug commands are not available in this build."
            }

        target = command.get("target", "")
        world: WorldState = game_state.get("world")

        if not world:
            return {"success": False, "message": "Error: No world state available"}

        # Parse debug command: "counter_punch Davout" -> ability="counter_punch", marshal="Davout"
        parts = target.split() if target else []
        if len(parts) < 1:
            return {
                "success": False,
                "message": "Debug command format: /debug <command> <args>\n"
                          "\n== Personality Testing ==\n"
                          "  • counter_punch <marshal> - Set counter-punch (free attack)\n"
                          "  • restless <marshal> - Set turns_in_defensive_stance=5 (restlessness)\n"
                          "  • cavalry <marshal> - Toggle cavalry status\n"
                          "  • hold <marshal> - Set holding_position (Immovable)\n"
                          "\n== Cavalry Recklessness (Phase 3) ==\n"
                          "  • set_recklessness <marshal> <0-4> - Set recklessness level\n"
                          "    (3 = popup, 4 = auto-charge)\n"
                          "\n== Pressure System (Phase 3) ==\n"
                          "  • set_exhaustion <marshal> <0-4> - Set attacks this turn\n"
                          "  • set_fortify_turns <marshal> <turns> - Set turns fortified\n"
                          "    (decay starts at turn 4-8 depending on personality)\n"
                          "\n== AI Testing ==\n"
                          "  • freeze_enemies - Toggle freeze ALL enemies (AI skips them)\n"
                          "  • ai_turn <nation> - Force AI turn (Britain/Prussia/Austria/Saxony)\n"
                          "  • ai_state <marshal> - Show AI evaluation\n"
                          "\n== State Manipulation ==\n"
                          "  • set_location <marshal> <region> - Teleport ANY marshal\n"
                          "  • set_retreat <marshal> - Set retreated_this_turn=True\n"
                          "  • set_recovery <marshal> <0-3> - Set retreat_recovery\n"
                          "  • set_strength <marshal> <amount> - Set troop strength\n"
                          "  • set_morale <marshal> <0-100> - Set morale\n"
                          "  • set_fortified <marshal> - Toggle fortified\n"
                          "  • freeze <marshal> - Toggle AI freeze (marshal won't act)\n"
                          "  • audience <marshal> - Open his audience now (trust set to 15)\n"
                          "  • set_trust <marshal> <0-100> - Set trust level\n"
                          "  • set_vindication <marshal> <-5 to 5> - Set vindication score\n"
                          "  • set_relationship <marshal> <target> <-2 to 2> - Set relationship\n"
                          "  • set_authority <0-100> - Set player authority level\n"
                          "\n== Redemption Testing (Phase 3) ==\n"
                          "  • dismiss <marshal> - Directly dismiss (bypass disobedience)\n"
                          "  • admin <marshal> - Toggle administrative role\n"
                          "\n== Economy Testing (Phase 6.2) ==\n"
                          "  • damage_building <region> - Damage first building in region\n"
                          "  • set_stability <region> <0-100> - Set region stability\n"
                          "  • set_gold <amount> - Set player gold\n"
                          "  • set_manpower <nation> <infantry|cavalry> <amount> - Set manpower pool\n"
                          "  • set_controller <region> <nation> - Set region controller\n"
                          "  • add_building <region> <type> - Add building (supply_depot/fortification/training_ground/market/watchtower/stables)\n"
                          "\n== Info ==\n"
                          "  • list_marshals - Show all marshals and locations\n"
                          "  • list_regions - Show all regions and who's there\n"
                          "  • errors - Every exception reported this session (CODE-3)"
            }

        ability = parts[0].lower()

        # === CODE-3: the process's reported exceptions (backend/errors.py) ===
        # The tally every `report` counts into: display-only, never
        # serialized, most frequent first, with the first exception each
        # site saw.
        if ability == "errors":
            from backend.errors import tally
            rows = tally()
            if not rows:
                return {"success": True,
                        "message": "No exception has been reported this session."}
            shown = rows[:40]
            lines = [f"  {row['count']:>5}×  {row['site']}  —  {row['first']}"
                     for row in shown]
            more = (f"\n  … and {len(rows) - len(shown)} more sites"
                    if len(rows) > len(shown) else "")
            return {"success": True,
                    "message": (f"Reported exceptions this session ({len(rows)} "
                                "sites, most frequent first):\n"
                                + "\n".join(lines) + more)}

        # === AI TESTING COMMANDS (don't require marshal) ===

        if ability == "freeze_enemies":
            # Toggle freeze on ALL enemy marshals at once
            player_nation = getattr(world, 'player_nation', 'France')
            enemy_marshals = [m for m in world.marshals.values() if m.nation != player_nation]

            if not enemy_marshals:
                return {"success": False, "message": "No enemy marshals found."}

            # Check current state - if any are unfrozen, freeze all; else unfreeze all
            any_unfrozen = any(not getattr(m, '_debug_frozen', False) for m in enemy_marshals)
            new_state = any_unfrozen  # If any unfrozen, freeze all; else unfreeze all

            frozen_names = []
            for m in enemy_marshals:
                m._debug_frozen = new_state
                frozen_names.append(f"{m.name} ({m.nation})")

            action = "FROZEN" if new_state else "UNFROZEN"
            return {
                "success": True,
                "message": f"🧊 DEBUG: All enemies {action}\n"
                          f"Affected: {', '.join(frozen_names)}\n"
                          f"Enemy AI will {'skip these marshals' if new_state else 'act normally'}."
            }

        elif ability == "ai_turn":
            if len(parts) < 2:
                return {"success": False, "message": "Usage: /debug ai_turn <nation>\nNations: Britain, Prussia, Austria, Saxony"}
            nation = parts[1].capitalize()
            if nation not in world.enemy_nations:
                return {"success": False, "message": f"Unknown nation: {nation}\nAvailable: {', '.join(world.enemy_nations)}"}

            # Import and run AI
            from backend.ai.enemy_ai import EnemyAI
            ai = EnemyAI(self._executor)
            results = ai.process_nation_turn(nation, world, game_state)

            # Format results
            action_summary = []
            for r in results:
                ai_action = r.get("ai_action", {})
                action_summary.append(f"  {ai_action.get('marshal', '?')}: {ai_action.get('action', '?')} -> {ai_action.get('target', '')}")

            return {
                "success": True,
                "message": f"🤖 DEBUG: Forced {nation} AI turn\n"
                          f"Actions taken: {len(results)}\n" +
                          "\n".join(action_summary) if action_summary else "No actions taken",
                "ai_results": results
            }

        elif ability == "ai_state":
            if len(parts) < 2:
                return {"success": False, "message": "Usage: /debug ai_state <marshal>"}
            marshal_name = parts[1]
            marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
            if error:
                return error

            # Gather state info
            from backend.models.marshal import Stance as _Stance
            stance = getattr(marshal, 'stance', _Stance.NEUTRAL)
            state_info = [
                f"=== AI State: {marshal.name} ({marshal.nation}) ===",
                f"Location: {marshal.location}",
                f"Strength: {marshal.strength:,} / {marshal.starting_strength:,} ({marshal.strength/marshal.starting_strength*100:.0f}%)",
                f"Morale: {marshal.morale}%",
                f"Personality: {marshal.personality}",
                f"Stance: {stance.value}",
                "",
                "== Tactical State ==",
                f"Fortified: {getattr(marshal, 'fortified', False)} (bonus: {getattr(marshal, 'defense_bonus', 0)*100:.0f}%)",
                f"Drilling: {getattr(marshal, 'drilling', False)} / Locked: {getattr(marshal, 'drilling_locked', False)}",
                f"Shock bonus: {getattr(marshal, 'shock_bonus', 0)}",
                f"Retreat recovery: {getattr(marshal, 'retreat_recovery', 0)}",
                f"Retreated this turn: {getattr(marshal, 'retreated_this_turn', False)}",
                f"Counter-punch: {getattr(marshal, 'counter_punch_available', False)}",
                "",
                "== Attack Thresholds ==",
            ]

            # Show attack threshold
            from backend.ai.enemy_ai import EnemyAI
            threshold = EnemyAI.ATTACK_THRESHOLDS.get(marshal.personality, 1.0)
            state_info.append(f"Attack threshold: {threshold} (needs {threshold}x enemy strength to attack)")

            # Find nearby enemies
            enemies = world.get_enemies_of_nation(marshal.nation)
            if enemies:
                state_info.append("")
                state_info.append("== Nearby Enemies ==")
                for enemy in enemies:
                    dist = world.get_distance(marshal.location, enemy.location)
                    ratio = marshal.strength / enemy.strength if enemy.strength > 0 else 999
                    would_attack = "YES" if ratio >= threshold else "NO"
                    state_info.append(f"  {enemy.name}: {enemy.strength:,} at {enemy.location} (dist={dist}, ratio={ratio:.2f}, attack={would_attack})")

            return {
                "success": True,
                "message": "\n".join(state_info)
            }

        # === INFO COMMANDS (no marshal needed) ===

        elif ability == "list_marshals" or ability == "marshals":
            lines = ["=== All Marshals ==="]
            for name, m in world.marshals.items():
                status = "DEAD" if m.strength <= 0 else f"{m.strength:,} troops"
                retreated = " — fell back this turn" if getattr(m, 'retreated_this_turn', False) else ""
                lines.append(f"  {name} ({m.nation}): {m.location} - {status}{retreated}")
            return {
                "success": True,
                "message": "\n".join(lines)
            }

        elif ability == "list_regions" or ability == "regions":
            lines = ["=== All Regions ==="]
            for name, r in world.regions.items():
                marshals_here = [m.name for m in world.marshals.values() if m.location == name and m.strength > 0]
                marshal_str = f" <- {', '.join(marshals_here)}" if marshals_here else ""
                lines.append(f"  {name} ({r.controller}){marshal_str}")
            return {
                "success": True,
                "message": "\n".join(lines)
            }

        # === ECONOMY TESTING (Phase 6.2) — region-based, no marshal needed ===

        elif ability == "damage_building":
            if len(parts) < 2:
                return {"success": False, "message": "Usage: /debug damage_building <region>"}
            region_name = " ".join(parts[1:])
            region = world.get_region(region_name)
            if not region:
                for rn in world.regions:
                    if region_name.lower() in rn.lower():
                        region = world.regions[rn]
                        region_name = rn
                        break
            if not region:
                return {"success": False, "message": f"Region '{region_name}' not found."}
            if not region.buildings:
                return {"success": False, "message": f"{region_name} has no buildings."}
            for b in region.buildings:
                if not b.get("damaged"):
                    b["damaged"] = True
                    return {"success": True, "message": f"DEBUG: Damaged {b['type']} in {region_name}."}
            return {"success": True, "message": f"DEBUG: All buildings in {region_name} already damaged."}

        elif ability == "set_stability":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_stability <region> <0-100>"}
            try:
                value = int(parts[-1])
            except ValueError:
                return {"success": False, "message": "Stability must be a number 0-100."}
            region_name = " ".join(parts[1:-1])
            region = world.get_region(region_name)
            if not region:
                for rn in world.regions:
                    if region_name.lower() in rn.lower():
                        region = world.regions[rn]
                        region_name = rn
                        break
            if not region:
                return {"success": False, "message": f"Region '{region_name}' not found."}
            old = region.stability
            region.stability = max(0, min(100, value))
            return {"success": True, "message": f"DEBUG: {region_name} stability: {old} -> {region.stability}"}

        elif ability == "set_gold":
            if len(parts) < 2:
                return {"success": False, "message": "Usage: /debug set_gold <amount>"}
            try:
                value = int(parts[1])
            except ValueError:
                return {"success": False, "message": "Gold must be a number."}
            old = world.gold
            world.gold = value
            return {"success": True, "message": f"DEBUG: Gold: {old} -> {world.gold}"}

        elif ability == "set_manpower":
            if len(parts) < 4:
                return {"success": False, "message": "Usage: /debug set_manpower <nation> <infantry|cavalry> <amount>"}
            nation = parts[1].capitalize()
            pool_type = parts[2].lower()
            if pool_type not in ("infantry", "cavalry"):
                return {"success": False, "message": "Pool type must be 'infantry' or 'cavalry'."}
            try:
                value = int(parts[3])
            except ValueError:
                return {"success": False, "message": "Amount must be a number."}
            if nation not in world.manpower_pools:
                return {"success": False, "message": f"Unknown nation: {nation}. Available: {list(world.manpower_pools.keys())}"}
            old = world.manpower_pools[nation][pool_type]
            world.manpower_pools[nation][pool_type] = max(0, value)
            return {"success": True, "message": f"DEBUG: {nation} {pool_type}: {old:,} -> {world.manpower_pools[nation][pool_type]:,}"}

        elif ability == "set_authority":
            if len(parts) < 2:
                return {"success": False, "message": "Usage: /debug set_authority <0-100>"}
            try:
                value = int(parts[1])
                value = max(0, min(100, value))
            except ValueError:
                return {"success": False, "message": "Authority must be a number 0-100"}
            old = int(world.authority_tracker.authority)
            from backend.game_logic import standing as _standing
            _standing.move(world, world.player_nation, value - old, "debug_set")
            label = world.authority_tracker.get_authority_label()
            return {"success": True, "message": f"DEBUG: Authority: {old} -> {value} ({label})"}

        elif ability == "set_controller":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_controller <region> <nation>\nNations: France, Britain, Prussia, Austria, Saxony (or 'none')"}
            nation = parts[-1]
            region_name = " ".join(parts[1:-1])
            region = world.get_region(region_name)
            if not region:
                for rn in world.regions:
                    if region_name.lower() in rn.lower():
                        region = world.regions[rn]
                        region_name = rn
                        break
            if not region:
                return {"success": False, "message": f"Region '{region_name}' not found."}
            old_ctrl = region.controller or "none"
            if nation.lower() == "none":
                region.controller = None
            else:
                region.controller = nation.capitalize()
            world.invalidate_active_nations_cache()
            new_ctrl = region.controller or "none"
            return {"success": True, "message": f"DEBUG: {region_name} controller: {old_ctrl} -> {new_ctrl}"}

        elif ability == "add_building":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug add_building <region> <type>\nTypes: supply_depot, fortification, training_ground, market, watchtower"}
            building_type = parts[-1].lower()
            valid_types = {"supply_depot", "fortification", "training_ground", "market", "watchtower"}
            if building_type not in valid_types:
                return {"success": False, "message": f"Invalid building type '{building_type}'.\nValid: {', '.join(sorted(valid_types))}"}
            region_name = " ".join(parts[1:-1])
            region = world.get_region(region_name)
            if not region:
                for rn in world.regions:
                    if region_name.lower() in rn.lower():
                        region = world.regions[rn]
                        region_name = rn
                        break
            if not region:
                return {"success": False, "message": f"Region '{region_name}' not found."}
            if building_type == "watchtower":
                region.watchtower = "active"
                region.watchtower_turns_remaining = 0
                return {"success": True, "message": f"DEBUG: Added watchtower to {region_name}. Watchtower: active"}
            region.buildings.append({"type": building_type, "damaged": False})
            return {"success": True, "message": f"DEBUG: Added {building_type} to {region_name}. Buildings: {len(region.buildings)}"}

        # === COMMANDS THAT NEED MARSHAL ===

        if len(parts) < 2:
            return {
                "success": False,
                "message": f"Command '{ability}' requires a marshal name.\n"
                          f"Usage: /debug {ability} <marshal>"
            }

        ability = parts[0].lower()
        marshal_name = parts[1]

        # Find marshal
        marshal, error = self._executor._fuzzy_match_marshal(marshal_name, world)
        if error:
            return error

        # Handle different debug abilities
        if ability == "counter_punch":
            if marshal.personality != 'cautious':
                return {
                    "success": False,
                    "message": f"Counter-Punch is only available for careful marshals (Davout, Wellington). "
                              f"{marshal.name} is {marshal.personality}."
                }
            marshal.counter_punch_available = True
            marshal.counter_punch_turns = 2
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s counter_punch_available = True\n"
                          f"Next attack by {marshal.name} will be FREE!\n"
                          f"(Note: In normal play, this triggers when any careful marshal successfully defends)"
            }

        elif ability == "restless":
            if marshal.personality != 'aggressive':
                return {
                    "success": False,
                    "message": f"Restlessness is only available for bold marshals (Ney). "
                              f"{marshal.name} is {marshal.personality}."
                }
            marshal.turns_in_defensive_stance = 5
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s turns_in_defensive_stance = 5\n"
                          f"Will trigger restlessness check at turn start with high probability."
            }

        elif ability == "set_exhaustion":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_exhaustion <marshal> <count>"}
            try:
                count = int(parts[2])
            except ValueError:
                return {"success": False, "message": "Count must be a number (0-4)"}
            marshal.attacks_this_turn = max(0, min(4, count))
            penalty = marshal._get_exhaustion_penalty() * 100
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s attacks_this_turn = {marshal.attacks_this_turn}\n"
                          f"Next attack will have {penalty:.0f}% exhaustion penalty."
            }

        elif ability == "set_fortify_turns":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_fortify_turns <marshal> <turns>"}
            try:
                turns = int(parts[2])
            except ValueError:
                return {"success": False, "message": "Turns must be a number"}
            marshal.turns_fortified = max(0, turns)
            if not marshal.fortified:
                marshal.fortified = True
                marshal.defense_bonus = 0.10
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s turns_fortified = {marshal.turns_fortified}\n"
                          f"fortified = {marshal.fortified}, defense_bonus = {marshal.defense_bonus*100:.0f}%\n"
                          f"End turn to see decay effect."
            }

        elif ability == "cavalry":
            current = getattr(marshal, 'cavalry', False)
            marshal.cavalry = not current
            marshal.movement_range = 2 if marshal.cavalry else 1
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s cavalry = {marshal.cavalry}\n"
                          f"Movement range: {marshal.movement_range} (can attack {_plural(int(marshal.movement_range), 'region')} away)"
            }

        elif ability == "hold":
            if marshal.personality != 'literal':
                return {
                    "success": False,
                    "message": f"Immovable (hold) is only available for marshals who go to the letter (Grouchy). "
                              f"{marshal.name} is {marshal.personality}."
                }
            marshal.holding_position = True
            marshal.hold_region = marshal.location
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s holding_position = True (at {marshal.location})\n"
                          f"Will receive +15% defense bonus while defending here (Immovable ability)."
            }

        elif ability == "set_retreat":
            marshal.retreated_this_turn = True
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s retreated_this_turn = True\n"
                          f"Ally cover system will now protect this marshal if attacked with ally present."
            }

        elif ability == "set_recovery":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_recovery <marshal> <turns>\nTurns: 0-3 (0=max penalty, 3=recovered)"}
            try:
                turns = int(parts[2])
                turns = max(0, min(3, turns))
            except ValueError:
                return {"success": False, "message": "Turns must be a number 0-3"}

            marshal.retreat_recovery = turns
            marshal.retreating = turns > 0
            penalties = {0: "-45%", 1: "-30%", 2: "-15%", 3: "0% (recovered)"}
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s retreat_recovery = {turns}\n"
                          f"Combat effectiveness penalty: {penalties.get(turns, '?')}\n"
                          f"Blocked actions: attack, fortify, drill, aggressive stance"
            }

        elif ability == "set_strength":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_strength <marshal> <amount>"}
            try:
                amount = int(parts[2])
                amount = max(0, amount)
            except ValueError:
                return {"success": False, "message": "Amount must be a number"}

            old_strength = marshal.strength
            marshal.strength = amount
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s strength: {old_strength:,} -> {amount:,}"
            }

        elif ability == "set_morale":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_morale <marshal> <0-100>"}
            try:
                amount = int(parts[2])
                amount = max(0, min(100, amount))
            except ValueError:
                return {"success": False, "message": "Morale must be a number 0-100"}

            old_morale = marshal.morale
            marshal.morale = amount
            forced_retreat = amount <= 25
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s morale: {old_morale} -> {amount}\n"
                          f"{'Broken: he will be forced to retreat in battle.' if forced_retreat else ''}"
            }

        elif ability == "set_trust":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_trust <marshal> <0-100>"}
            try:
                amount = int(parts[2])
                amount = max(0, min(100, amount))
            except ValueError:
                return {"success": False, "message": "Trust must be a number 0-100"}

            old_trust = marshal.trust.value if hasattr(marshal.trust, 'value') else marshal.trust

            if hasattr(marshal.trust, 'set'):
                marshal.trust.set(amount)
            else:
                marshal.trust = amount

            trust_status = ""
            if amount <= 20:
                trust_status = " — at 20 or below he may seek to win back your trust"
            elif amount <= 40:
                trust_status = " — low: he will object often"
            return {
                "success": True,
                "message": f"DEBUG: {marshal.name}'s trust: {old_trust} -> {amount}{trust_status}"
            }

        elif ability == "set_vindication":
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_vindication <marshal> <-5 to 5>"}
            try:
                amount = int(parts[2])
                amount = max(-5, min(5, amount))
            except ValueError:
                return {"success": False, "message": "Vindication must be a number -5 to 5"}

            old_vind = getattr(marshal, 'vindication_score', 0)
            marshal.vindication_score = amount
            effect = ""
            if amount > 0:
                effect = " — his objections rise a level and he defies more often"
            elif amount < 0:
                effect = " — his objections fall a level and he defies less often"
            return {
                "success": True,
                "message": f"DEBUG: {marshal.name}'s vindication: {old_vind} -> {amount}{effect}"
            }

        elif ability == "set_relationship":
            if len(parts) < 4:
                return {"success": False, "message": "Usage: /debug set_relationship <marshal> <target_marshal> <-2 to 2>"}
            target_name = parts[2]
            target_marshal, t_error = self._executor._fuzzy_match_marshal(target_name, world)
            if t_error:
                return t_error
            if target_marshal.name == marshal.name:
                return {"success": False, "message": "A marshal cannot have a relationship with themselves."}
            try:
                value = int(parts[3])
                value = max(-2, min(2, value))
            except ValueError:
                return {"success": False, "message": "Relationship must be a number -2 to 2"}

            old_rel = marshal.get_relationship(target_marshal.name)
            marshal.set_relationship(target_marshal.name, value)
            label = marshal.get_relationship_label(value)
            return {
                "success": True,
                "message": f"DEBUG: {marshal.name}'s relationship with {target_marshal.name}: {old_rel} -> {value} ({label})"
            }

        elif ability == "set_fortified":
            current = getattr(marshal, 'fortified', False)
            marshal.fortified = not current
            if marshal.fortified:
                marshal.defense_bonus = 0.05
            else:
                marshal.defense_bonus = 0
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name}'s fortified = {marshal.fortified}\n"
                          f"Defense bonus: {marshal.defense_bonus * 100:.0f}%"
            }

        elif ability == "set_recklessness":
            if not marshal.is_reckless_cavalry:
                return {
                    "success": False,
                    "message": f"Recklessness is only for reckless cavalry (aggressive + cavalry).\n"
                              f"{marshal.name}: cavalry={getattr(marshal, 'cavalry', False)}, "
                              f"personality={marshal.personality}"
                }
            if len(parts) < 3:
                return {"success": False, "message": "Usage: /debug set_recklessness <marshal> <0-4>"}
            try:
                level = int(parts[2])
                level = max(0, min(4, level))
            except ValueError:
                return {"success": False, "message": "Recklessness must be a number 0-4"}

            old_reck = getattr(marshal, 'recklessness', 0)
            marshal.recklessness = level

            effects = {
                0: "No bonus/penalty",
                1: "+5% attack, -5% defense",
                2: "+10% attack, -5% defense, cannot go defensive",
                3: "+15% attack, -10% defense, POPUP before attack (Glorious Charge choice)",
                4: "+20% attack, -15% defense, AUTO-CHARGE (no popup)"
            }
            return {
                "success": True,
                "message": f"DEBUG: {marshal.name}'s recklessness: {old_reck} -> {level}\n"
                          f"Effect: {effects.get(level, '?')}\n"
                          f"Now try: '{marshal.name}, attack Wellington' to trigger the popup!"
            }

        elif ability == "audience":
            # Row IC, Session 2b — it stands where `set_autonomy` stood (that
            # arm set a French marshal on the ENEMY's decision logic; the
            # state is gone). This one opens the marshal's AUDIENCE now:
            # trust set to 15 and the REAL question staged through the one
            # seam (`stage_redemption`), so this reply carries it and the
            # window opens at once — for staging the task to prove himself
            # in a walk or a probe. Nothing is given here: the answer is the
            # audience's own.
            if marshal.nation != world.player_nation:
                return {
                    "success": False,
                    "message": f"{marshal.name} is not a {world.player_nation} marshal. "
                              f"Only the player's marshals ask an audience."
                }
            if getattr(marshal, "is_sovereign", False):
                # NP promise audit (Aug 15, 2026): §6.1 row 9 — the Emperor's
                # trust is frozen and he is never put out of the player's
                # hands. The guard the old arm carried, kept on this one.
                return {
                    "success": False,
                    "message": f"{marshal.name} asks no audience of himself — "
                               f"he is the hand that gives the orders."
                }
            from backend.commands.disobedience import stage_redemption
            marshal.trust.set(15)
            marshal.redemption_pending = False
            marshal.redemption_cooldown_until = 0
            reply = {"success": True,
                     "message": f"🔧 DEBUG: {marshal.name}'s trust set to 15 — he asks an audience."}
            if stage_redemption(world, marshal, result=reply) is None:
                reply["message"] = (
                    f"🔧 DEBUG: {marshal.name}'s trust set to 15, but no audience was opened: "
                    f"another question stands, or he is on a task or at the desk.")
            return reply

        elif ability == "set_location" or ability == "move":
            if len(parts) < 3:
                regions = list(world.regions.keys()) if world.regions else []
                return {
                    "success": False,
                    "message": f"Usage: /debug set_location <marshal> <region>\n"
                              f"Regions: {', '.join(regions)}"
                }
            region_name = parts[2]

            matched_region = None
            for r in world.regions.keys():
                if r.lower() == region_name.lower():
                    matched_region = r
                    break
            if not matched_region:
                for r in world.regions.keys():
                    if region_name.lower() in r.lower():
                        matched_region = r
                        break

            if not matched_region:
                regions = list(world.regions.keys())
                return {
                    "success": False,
                    "message": f"Unknown region: {region_name}\n"
                              f"Available: {', '.join(regions)}"
                }

            old_location = marshal.location
            marshal.location = matched_region
            marshal.clear_iron_resolve()  # MC-1c: a teleport is still a move
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name} teleported: {old_location} -> {matched_region}"
            }

        elif ability == "freeze":
            frozen = getattr(marshal, '_debug_frozen', False)
            marshal._debug_frozen = not frozen
            state = "FROZEN (AI will skip)" if marshal._debug_frozen else "UNFROZEN (AI acts normally)"
            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name} is now {state}"
            }

        elif ability == "list_marshals" or ability == "marshals":
            lines = ["=== All Marshals ==="]
            for name, m in world.marshals.items():
                status = "DEAD" if m.strength <= 0 else f"{m.strength:,} troops"
                admin_status = " — on the staff" if getattr(m, 'administrative', False) else ""
                _task = getattr(m, "trial", None)
                task_status = (f" — on a task, {_plural(int(_task.get('turns_left', 0) or 0), 'turn')} left"
                               if isinstance(_task, dict) else "")
                lines.append(f"  {name} ({m.nation}): {m.location} - {status}{admin_status}{task_status}")
            return {
                "success": True,
                "message": "\n".join(lines)
            }

        elif ability == "dismiss":
            if marshal.nation != world.player_nation:
                return {
                    "success": False,
                    "message": f"{marshal.name} is not a {world.player_nation} marshal."
                }

            # NP-0 never-do pin: the sovereign cannot be dismissed — he IS
            # the player (the redemption-arc dismissal is unreachable for
            # him by the trust freeze; this closes the debug arm too).
            if getattr(marshal, "is_sovereign", False):
                return {
                    "success": False,
                    "message": f"{marshal.name} cannot be dismissed — "
                               f"the Empire does not dismiss its Emperor."
                }

            field_marshals = world.get_field_marshals()
            if len(field_marshals) <= 1:
                return {
                    "success": False,
                    "message": f"Cannot dismiss {marshal.name} - last field marshal!"
                }

            troop_count = marshal.strength
            result = world.find_nearest_marshal_within_range(
                from_location=marshal.location,
                nation=marshal.nation,
                max_distance=3,
                exclude_marshal=marshal.name
            )

            if result:
                nearest, distance = result
                nearest.add_troops(troop_count)
                transfer_msg = f"{troop_count:,} troops transferred to {nearest.name}."
            else:
                transfer_msg = f"{troop_count:,} troops dispersed (no ally within 3 regions)."

            # PC15-1: tombstone (log=False — the dismissal announces
            # itself) so a later addressed order refuses by name.
            world.destroy_marshal(marshal, cause="dismissed", log=False)

            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name} DISMISSED. {transfer_msg}"
            }

        elif ability == "admin" or ability == "administrative":
            if marshal.nation != world.player_nation:
                return {
                    "success": False,
                    "message": f"{marshal.name} is not a {world.player_nation} marshal."
                }

            if getattr(marshal, 'administrative', False):
                # FA-S9-D1 (slice 14): the RESTORE direction delegates to the
                # production verb so the cheat and `recall <marshal>` cannot
                # drift. It also fixes the cheat's own hazard, which the row
                # named as its fix shape and the reproduction measured: the
                # old arm restored at `administrative_location` with a bare
                # `or 'Paris'` fallback, so 22,000 men could reappear inside
                # a province the enemy now holds, with no battle. The verb
                # uses `recruitment.find_spawn_region`, the only helper that
                # respects the controller, and refuses honestly when the
                # nation holds no soil.
                strength = getattr(marshal, 'administrative_strength', 0)
                result = self._executor._economy._execute_recall_marshal(
                    {"target": marshal.name}, game_state)
                if not result.get("success"):
                    return result
                return {
                    "success": True,
                    "message": (f"🔧 DEBUG: {marshal.name} restored from admin. "
                                f"{strength:,} troops at {marshal.location}. "
                                f"Max actions now: {world.calculate_max_actions()}")
                }

            field_marshals = world.get_field_marshals()
            if len(field_marshals) <= 1:
                return {
                    "success": False,
                    "message": f"Cannot put {marshal.name} in admin - last field marshal!"
                }

            admin_marshals = world.get_admin_marshals()
            if len(admin_marshals) >= 1:
                return {
                    "success": False,
                    "message": f"Already have admin: {admin_marshals[0].name}. Max 1 admin allowed."
                }

            marshal.administrative = True
            marshal.administrative_strength = marshal.strength
            marshal.administrative_location = marshal.location
            marshal.strength = 0
            marshal.location = None
            marshal.clear_iron_resolve()  # MC-1c: leaving the field
            world.bonus_actions = getattr(world, 'bonus_actions', 0) + 1

            return {
                "success": True,
                "message": f"🔧 DEBUG: {marshal.name} -> ADMIN ROLE. "
                          f"{marshal.administrative_strength:,} troops frozen. "
                          f"Max actions now: {world.calculate_max_actions()}"
            }

        elif ability == "list_regions" or ability == "regions":
            lines = ["=== All Regions ==="]
            for name, r in world.regions.items():
                marshals_here = [m.name for m in world.marshals.values() if m.location == name and m.strength > 0]
                marshal_str = f" <- {', '.join(marshals_here)}" if marshals_here else ""
                lines.append(f"  {name} ({r.controller}){marshal_str}")
            return {
                "success": True,
                "message": "\n".join(lines)
            }

        else:
            return {
                "success": False,
                "message": f"Unknown debug command: {ability}\n"
                          "Use /debug without args to see all commands."
            }

    def handle_objection_response(self, choice: str, game_state: Dict) -> Dict:
        """
        Handle player's response to a marshal objection.

        Args:
            choice: 'trust', 'insist', or 'compromise'
            game_state: Current game state dict with 'world' key

        Returns:
            Result dict with execution outcome or error
        """
        world: WorldState = game_state.get("world")

        if not world:
            return {
                "success": False,
                "message": "Error: No world state available"
            }

        # ════════════════════════════════════════════════════════════
        # CHECK FOR STRATEGIC OBJECTION (Phase M)
        # Strategic objections are stored in pending_strategic_objection.
        #
        # WO-38: the TACTICAL slot wins when both are pending. A strategic
        # objection blocks nothing (executor.py reads only pending_objection)
        # and nothing used to clear it, so a stale one sat in this slot and
        # captured the answer to a LATER genuine tactical objection —
        # measured: with Ney's tactical objection on screen, "trust" gave
        # Davout +8 trust and fortified Davout while Ney's question stood.
        # The tactical objection is the one blocking commands, so it is the
        # one the player is being told to answer; the strategic slot is
        # consulted only when no tactical question stands.
        # ════════════════════════════════════════════════════════════
        if (world.pending_objection is None
                and getattr(world, 'pending_strategic_objection', None) is not None):
            return self._executor._strategic._handle_strategic_objection_from_endpoint(choice, game_state)

        # DDB-41 (Pre-Deploy S13b part 2): a plain Cancel — the order is
        # withdrawn at no cost: no trust, no action, no authority (every
        # other answer spends trust or an order).
        if choice in OBJECTION_CANCEL_WORDS and world.pending_objection is not None:
            _who = (world.pending_objection or {}).get("marshal", "")
            _order = (world.pending_objection or {}).get("original_order") or {}
            world.pending_objection = None
            world.log_event({
                "type": "objection", "marshal": _who,
                "action": _order.get("action", ""), "target": _order.get("target", ""),
                "resolution": "withdrawn",
            })
            return {"success": True, "objection_withdrawn": True,
                    "no_action_cost": True,
                    "message": (f"The order to {_who} is withdrawn, Sire — "
                                f"nothing is spent.")}

        # Check if there's a pending tactical objection
        if world.pending_objection is None:
            return {
                "success": False,
                "message": "No objection pending. Issue a command first."
            }

        objection = world.pending_objection
        marshal_name = objection.get("marshal")

        # Get alternative (disobedience.py uses 'suggested_alternative')
        alternative = objection.get("suggested_alternative") or objection.get("alternative")
        compromise = objection.get("compromise")

        # Validate choice — ACH-X9: 'compromise' only when the objection
        # carries one (it read "an alternative or a compromise", so a typed
        # 'compromise' to an objection with none ran the order as given with
        # no trust cost); the one list the block and the reply read.
        from backend.commands.dialogue_routing import tactical_objection_answers
        valid_choices = tactical_objection_answers(objection)
        valid_choices.append("cancel")  # DDB-41: handled above
        if choice == "word" and choice not in valid_choices:
            # AU-3a: a Word the floor closed is refused with its reason, the objection kept
            _closed = self._unpayable_tactical_answer(world, objection, choice)
            if _closed is not None:
                return _closed

        if choice not in valid_choices:
            # CA9-N5: one helper for every surface that names the words
            # clearing a block, so the refusal and the block agree.
            from backend.commands.dialogue_routing import format_answer_words
            return {
                "success": False,
                "message": (
                    f"{marshal_name} awaits your answer, Sire — "
                    f"'{choice}' is not one of the roads open. Reply "
                    f"{format_answer_words(valid_choices)}."),
                "choices": list(valid_choices),
            }

        # ACH-X10 (ACH-F3's ruling on the tactical road): an answer the pool
        # cannot pay is refused BEFORE it is recorded — the trust, the
        # authority, the question — in the typed road's words, and the
        # objection stands. The post-objection gates refused it only after
        # `handle_response` had paid or penalised him and cleared the
        # question: `Ney, defend` from the aggressive stance at one action
        # lost 13 trust and did nothing; a compromise priced at two paid +3
        # for nothing.
        _unpayable = self._unpayable_tactical_answer(world, objection, choice)
        if _unpayable is not None:
            return _unpayable

        # Process the choice through disobedience system
        response_result = world.disobedience_system.handle_response(
            objection=objection,
            choice=choice,
            game_state=world,
            vindication_tracker=world.vindication_tracker
        )

        # Clear the pending objection
        world.pending_objection = None

        # Note: record_response() called inside disobedience_system.handle_response()
        authority_event = response_result.get("authority_event")

        # Log objection event (MODERATE+ only)
        world.log_event({
            "type": "objection",
            "marshal": marshal_name,
            "concern_level": objection.get("concern_level", ""),
            "action": (objection.get("original_order") or {}).get("action", ""),
            "target": (objection.get("original_order") or {}).get("target", ""),
            "resolution": choice,
        })

        # ════════════════════════════════════════════════════════════
        # V2b DEFIANCE CHECK (Step 17 in bypass hierarchy)
        # After "insist" + MODERATE+: defiance roll
        # ════════════════════════════════════════════════════════════
        concern_level_str = objection.get("concern_level", "NONE")
        concern_level_val = ConcernLevel[concern_level_str] if concern_level_str in ConcernLevel.__members__ else ConcernLevel.NONE
        marshal = world.get_marshal(marshal_name)

        if choice == "insist" and marshal and concern_level_val >= ConcernLevel.MODERATE:
            from backend.commands.defiance import (
                calculate_defiance_chance, get_defiant_action,
                defiance_succeeded, apply_defiance_outcome
            )
            from backend.notifications import (
                create_notification, NotificationPriority, MARSHAL_DEFIED_ORDER
            )

            # WS-16: the chance's variance and the roll are the campaign's where
            # a campaign is played — the same insisted order from the same save
            # draws the same defiance. None: the module `random`, as before.
            from backend.game_logic import campaign_variance as _cv
            _ws16_order = objection.get("original_order") or {}
            _ws16_who = (marshal_name, _ws16_order.get("action"), _ws16_order.get("target"), *_cv.order_mark(_ws16_order))
            _chance_rng = _cv.temper_rng(world, "defiance_chance", *_ws16_who)
            _roll_rng = _cv.temper_rng(world, "defiance_roll", *_ws16_who)

            # N7 fix: No defiance if marshal is broken/retreating (stale objection via save/load)
            if getattr(marshal, 'broken', False) or getattr(marshal, 'retreating', False):
                defiance_chance = 0.0
            else:
                defiance_chance = calculate_defiance_chance(
                    marshal, concern_level_val, world,
                    **({"rng": _chance_rng} if _chance_rng is not None else {}))
            defiance_roll = (_roll_rng if _roll_rng is not None else random).random()

            if defiance_roll < defiance_chance:
                # ═══ DEFIANCE FIRES ═══
                print(f"  [DEFIANCE] {marshal_name} defies order! (roll={defiance_roll:.2f} < chance={defiance_chance:.2f})")
                # SR-2e AAR-11: the insisted order never runs — the defiance
                # replaces it, with its own consequences — so no battle can
                # judge the insistence.
                from backend.commands import vindication as _vind
                world.vindication_tracker.clear_pending(marshal_name)

                original_action = (objection.get("original_order") or {}).get("action", "")
                defiant_action = get_defiant_action(marshal, original_action)

                if defiant_action is None:
                    defiant_action = "wait"

                # N3 fix: AP follows action taken
                defiance_free_actions = ["retreat", "break_square"]
                _defiance_spent = (world.spend_actions(defiant_action)["action_cost"]
                                   if defiant_action not in defiance_free_actions else 0)

                # Execute defiant action
                pre_battle_strength = marshal.strength

                if defiant_action == "bombardment":
                    nearest = world.find_nearest_enemy(marshal.location)
                    if nearest and nearest[1] <= 2:
                        defiant_execution = _with_bombardment_tableau(world, self._executor._combat._execute_bombardment(
                            marshal, nearest[0], world, game_state
                        ), marshal, nearest[0])  # BA-2: a standalone bombardment carries its tableau
                    else:
                        defiant_action = "wait"
                        defiant_execution = self._executor._tactical._execute_wait(marshal, world, game_state)
                elif defiant_action == "attack":
                    nearest = world.find_nearest_enemy(marshal.location)
                    if nearest:
                        # WO slice 17 review round: a defiance is an attack
                        # the player did not order — stamped so it never
                        # arms a charge popup nor stages a war decision.
                        defiant_execution = self._executor._combat._execute_attack(
                            marshal, nearest[0].name, world, game_state,
                            command={"_defiance": True})
                    else:
                        defiant_action = "wait"
                        defiant_execution = self._executor._tactical._execute_wait(marshal, world, game_state)
                    if not defiant_execution.get("success"):
                        defiant_action = "wait"
                        defiant_execution = self._executor._tactical._execute_wait(marshal, world, game_state)
                elif defiant_action == "fortify":
                    defiant_execution = self._executor._tactical._execute_fortify(
                        {"marshal": marshal_name}, game_state
                    )
                    if not defiant_execution.get("success"):
                        defiant_action = "wait"
                        defiant_execution = self._executor._tactical._execute_wait(marshal, world, game_state)
                else:  # wait / sulk
                    defiant_execution = self._executor._tactical._execute_wait(marshal, world, game_state)

                # Evaluate outcome
                battle_result = defiant_execution.get("battle_result") or defiant_execution.get("bombardment_result")
                outcome = defiance_succeeded(marshal, defiant_action, battle_result, pre_battle_strength)

                outcome_result = apply_defiance_outcome(marshal, outcome, world)

                # Redemption check
                _redemption_event = response_result.get("redemption_event")
                if not _redemption_event:
                    _redemption_event = world.disobedience_system.check_redemption_threshold(marshal, world)

                # M3 fix: register defensive vindication for deferred evaluation
                if defiant_action == "fortify" and defiant_execution.get("success"):
                    world.vindication_tracker.pending_defensive_vindication[marshal_name] = {
                        "turn": world.current_turn,
                        "source": "defiance",
                    }

                # Fire notification
                world.notifications.add(create_notification(
                    MARSHAL_DEFIED_ORDER,
                    NotificationPriority.HIGH,
                    f"{marshal_name} refused your order!",
                    f"{marshal_name} refused your order to {_action_display_name(original_action)} "
                    f"and chose to {_action_display_name(defiant_action)} instead.",
                    world.current_turn,
                ))

                # Log campaign event
                world.log_event({
                    "type": "defiance",
                    "marshal": marshal_name,
                    "original_action": original_action,
                    "defiance_action": defiant_action,
                    "outcome": outcome_result["outcome_type"],
                    "turn": world.current_turn,
                })

                # Build response
                action_desc = _action_display_name(defiant_action)
                defiance_message = (
                    f"Despite your insistence, {marshal_name} {action_desc} instead!\n\n"
                    f"{outcome_result['berthier_text']}"
                )
                if defiant_execution.get("message"):
                    defiance_message += f"\n\n{defiant_execution['message']}"

                result = {
                    "success": True,
                    "message": defiance_message,
                    "objection_resolved": True,
                    "choice": choice,
                    "disobeyed": False,
                    "defiance": True,
                    "defiance_action": defiant_action,
                    "defiance_outcome": outcome_result["outcome_type"],
                    "trust_change": response_result.get("trust_change", 0) + outcome_result["trust_change"],
                    "authority_change": response_result.get("authority_change", 0) + outcome_result["authority_change"],
                    "berthier_text": outcome_result["berthier_text"],
                    "events": defiant_execution.get("events", []),
                    # ACH-1: the action the defiance took, said — the
                    # sub-executor's reply carries no `action_info`, so the
                    # fallback shipped `remaining` with no `cost` at all.
                    "action_info": world.get_action_info(_defiance_spent),
                    "action_summary": world.get_action_summary(),
                    "new_state": game_state,
                }
                # Verify-fleet correction (Aug 2026): the defiance arm is a
                # THIRD seam of the CA8-25 class — a defiant attack that
                # conquers set pending_capture_choice/battle_diorama and this
                # hand-built dict dropped both. Same carry as the two arms
                # fixed below.
                from backend.commands.strategic import _carry_combat_fields
                _carry_combat_fields(result, defiant_execution)
                if authority_event:
                    result["authority_event"] = authority_event
                if _redemption_event:
                    result["redemption_event"] = _redemption_event
                    result["state"] = "awaiting_redemption_choice"
                return result

            else:
                # ═══ DEFIANCE ROLL FAILS — marshal obeys reluctantly ═══
                print(f"  [DEFIANCE] Roll failed for {marshal_name} (roll={defiance_roll:.2f} >= chance={defiance_chance:.2f})")
                from backend.commands.defiance import (
                    apply_defiance_outcome,
                    describe_reluctant_obedience_cost,
                )
                outcome_result = apply_defiance_outcome(marshal, "failed_roll", world)
                # R3-1(a) (slice-9 review): this -3 is written AFTER
                # handle_response's own checker ran — the one tactical trust
                # write with no checker on its path (the ~95% insist path).
                # Staged on the objection response /respond_to_objection
                # forwards; a question the earlier checker already minted is
                # never overwritten.
                from backend.commands.disobedience import stage_redemption
                stage_redemption(world, marshal, result=response_result)

                response_result["trust_change"] = response_result.get("trust_change", 0) + outcome_result["trust_change"]
                # PT-C1: say the number. The client renders `trust_change`
                # in exactly one place — inside `_display_defiance_result`,
                # gated on a `"defiance": True` key this branch never sets —
                # so the surcharge for obeying resentfully was charged in
                # silence on the 95% path. Disclosed in the message, which
                # `_display_result` always renders, rather than by faking
                # the defiance key: defiance did not fire, and routing it
                # there would narrate an act of insubordination that did
                # not happen.
                response_result["message"] = (
                    response_result.get("message", "") + "\n\n"
                    + outcome_result["berthier_text"] + " "
                    + describe_reluctant_obedience_cost(
                        response_result.get("trust_change", 0))
                )

        # ════════════════════════════════════════════════════════════
        # BUG FIX #1: Check for DISOBEY - execute ALTERNATIVE instead
        # ════════════════════════════════════════════════════════════
        if response_result.get("disobeyed"):
            print("  [DISOBEY] Marshal executes their alternative instead!")

            disobey_order = alternative if alternative else None

            if disobey_order:
                # RS-13: the disobey arm is the one pressed attack that prints
                # no muster — the player did not order it.
                disobey_order = dict(disobey_order, _disobedience=True)
                parsed_command = {
                    "success": True,
                    "command": disobey_order
                }
                execution_result = self._execute_post_objection(parsed_command, game_state, marshal_name)

                disobey_msg = response_result["message"]
                action_desc = f"{disobey_order.get('action', 'act')} {disobey_order.get('target', '')}"
                final_message = f"{disobey_msg}\n\n{marshal_name} instead chooses to {action_desc}."

                if execution_result.get("success"):
                    final_message += f"\n\n{execution_result.get('message', '')}"

                result = {
                    "success": True,
                    "message": final_message,
                    "objection_resolved": True,
                    "choice": choice,
                    "disobeyed": True,
                    "executed_alternative": True,
                    "trust_change": response_result.get("trust_change", 0),
                    "authority_change": response_result.get("authority_change", 0),
                    "events": execution_result.get("events", []),
                    "action_info": execution_result.get("action_info", {"remaining": world.actions_remaining}),
                    "action_summary": world.get_action_summary(),
                    "new_state": game_state
                }
                # CA8-25 sibling (Aug 2026 health-check audit): carry the
                # full combat allowlist — the hand-built dict above dropped
                # battle_diorama / pending_capture_choice / capture_data on
                # the disobey-alternative arm.
                from backend.commands.strategic import _carry_combat_fields
                _carry_combat_fields(result, execution_result)
            else:
                print("  [WARN] No alternative available - marshal refuses entirely")
                result = {
                    "success": True,
                    "message": response_result["message"] + f"\n\n{marshal_name} stands firm and takes no action.",
                    "objection_resolved": True,
                    "choice": choice,
                    "disobeyed": True,
                    "executed_alternative": False,
                    "trust_change": response_result.get("trust_change", 0),
                    "authority_change": response_result.get("authority_change", 0),
                    "events": [],
                    "action_info": {"remaining": world.actions_remaining},
                    "action_summary": world.get_action_summary(),
                    "new_state": game_state
                }

            if response_result.get("redemption_event"):
                result["redemption_event"] = response_result["redemption_event"]
                result["state"] = "awaiting_redemption_choice"
                print("  [ALERT] REDEMPTION EVENT attached to disobey response")
            if authority_event:
                result["authority_event"] = authority_event

            return result

        # ════════════════════════════════════════════════════════════
        # V2b: DEFENSIVE VINDICATION CREATION
        # ════════════════════════════════════════════════════════════
        if choice == "trust" and alternative:
            alt_action = alternative.get("action", "")
            if alt_action in ("defend", "fortify", "hold") and marshal:
                world.vindication_tracker.pending_defensive_vindication[marshal_name] = {
                    "turn": world.current_turn
                }

        # ════════════════════════════════════════════════════════════
        # BUG FIX #2: Check for REDEMPTION EVENT - return with event
        # ════════════════════════════════════════════════════════════
        if response_result.get("redemption_event"):
            print("  [ALERT] REDEMPTION EVENT - returning before order execution")

        # Get the order to execute (original or alternative)
        if choice == "trust" and alternative:
            order_to_execute = alternative
            if "marshal" not in order_to_execute or not order_to_execute["marshal"]:
                order_to_execute["marshal"] = marshal_name
            execute_msg = f"{marshal_name} executes their alternative plan."
        elif choice == "compromise" and compromise:
            order_to_execute = compromise
            if "marshal" not in order_to_execute or not order_to_execute["marshal"]:
                order_to_execute["marshal"] = marshal_name
            execute_msg = f"{marshal_name} executes the compromise plan."
        else:
            order_to_execute = objection["original_order"]
            execute_msg = f"{marshal_name} follows your orders."

        result_message = f"{response_result['message']}\n\n{execute_msg}"

        parsed_command = {
            "success": True,
            "command": order_to_execute
        }

        execution_result = self._execute_post_objection(parsed_command, game_state, marshal_name)

        # PT-F5, the third arm. The stand-down hook lives inside
        # `CommandExecutor.execute`, and this path never re-enters it —
        # `_execute_post_objection` calls the sub-executors directly. So the
        # player could answer a marshal's objection, watch the order go out,
        # and still lose him to his own attack on the same turn. The §6
        # petition command arm already calls this explicitly for the
        # identical reason and says so in its own docstring; the objection
        # path simply never got the same treatment.
        if execution_result.get("success") and marshal_name:
            _warned = world.get_marshal(marshal_name)
            if _warned is not None:
                from backend.game_logic.jealousy import (
                    cancel_autonomous_warning_on_order,
                )
                _stand_down = cancel_autonomous_warning_on_order(world, _warned)
                if _stand_down:
                    execution_result["message"] = (
                        execution_result.get("message", "") + "\n"
                        + _stand_down)

        if execution_result.get("success"):
            final_message = f"{result_message}\n\n{execution_result.get('message', '')}"
        else:
            final_message = f"{result_message}\n\nExecution failed: {execution_result.get('message', 'Unknown error')}"

        result = {
            "success": execution_result.get("success", False),
            "message": final_message,
            "objection_resolved": True,
            "choice": choice,
            "disobeyed": False,
            "trust_change": response_result.get("trust_change", 0),
            "authority_change": response_result.get("authority_change", 0),
            "events": execution_result.get("events", []),
            "action_info": execution_result.get("action_info", {}),
            "action_summary": world.get_action_summary(),
            "new_state": game_state
        }
        # CA8-25 sibling (Aug 2026 health-check audit): carry the full
        # combat allowlist — insisting on an objected attack built and then
        # discarded the diorama, and dropped the capture-choice keys.
        from backend.commands.strategic import _carry_combat_fields
        _carry_combat_fields(result, execution_result)

        if response_result.get("redemption_event"):
            result["redemption_event"] = response_result["redemption_event"]
            result["state"] = "awaiting_redemption_choice"
            print("  [ALERT] REDEMPTION EVENT attached to response")
        if authority_event:
            result["authority_event"] = authority_event

        return result

    @staticmethod
    def _unpayable_tactical_answer(world, objection: Dict, choice: str) -> Optional[Dict]:
        """ACH-X10: the refusal of a tactical objection's answer the pool
        cannot pay, or None. Each answer's order is priced as its executor
        charges it (`tactical_executor.order_price`) against its own pool —
        Trust his alternative, Insist the order given, Compromise the
        compromise — and the refusal names the roads still open."""
        from backend.commands.dialogue_routing import (
            tactical_objection_answers, unpayable_answer_refusal)
        from backend.commands.tactical_executor import order_price
        marshal_name = objection.get("marshal")
        marshal = world.get_marshal(marshal_name) if marshal_name else None
        if marshal is None:
            return None
        orders = {"trust": (objection.get("suggested_alternative")
                            or objection.get("alternative")),
                  "insist": objection.get("original_order"),
                  "compromise": objection.get("compromise"),
                  "word": objection.get("original_order")}    # AU-3a: the Word runs the order given

        def _cost(answer):
            order = orders.get(answer) or {}
            pool = (world.admin_actions_remaining
                    if str(order.get("action") or "").lower() in ADMIN_ACTIONS
                    else world.actions_remaining)
            return int(order_price(world, marshal, order)), int(pool)

        price, have = _cost(choice)
        if price <= have:
            if choice == "word":
                # AU-3a: the Word is priced in authority too — re-quoted at the
                # answer and refused under the purchases' floor, the objection kept
                from backend.commands.dialogue_routing import word_answer_refusal
                from backend.game_logic import standing
                offer = standing.word_offer(world, marshal)
                if not offer or offer.get("refusal"):
                    open_answers = [a for a in tactical_objection_answers(objection)
                                    if a != "word" and _cost(a)[0] <= _cost(a)[1]]
                    return word_answer_refusal(world, marshal_name,
                                               str(offer.get("refusal") or "the word is not offered"),
                                               open_answers, pending_objection=True)
            return None
        open_answers = [a for a in tactical_objection_answers(objection)
                        if _cost(a)[0] <= _cost(a)[1]]
        order = dict(orders.get(choice) or {})
        order.setdefault("marshal", marshal_name)
        return unpayable_answer_refusal(world, marshal_name, price, have, order, {},
                                        open_answers, pending_objection=True)

    def _execute_post_objection(self, parsed_command: Dict, game_state: Dict,
                                marshal_name: str, charge_ap: bool = True) -> Dict:
        """
        Execute a command after objection has been resolved.
        Bypasses the objection check since we just handled it.

        charge_ap (WO-37): the STRATEGIC objection's trust arm prices itself
        at 1 AP on the button, and its caller charges that 1 AP at the tail
        of `_handle_strategic_objection_from_endpoint`. This method charging
        the action's own cost as well is a double charge — measured, a
        preferred `drill` took 2 AP against a button quoting 1, and a
        preferred `fortify` that auto-shifts stance took 3. That tail's
        guard reads `_ap_consumed_by_execute`, a flag nothing in the
        codebase ever set. Pass False and the outer layer charges once,
        which is also what stamps the honest `action_info`. The tactical
        objection's two callers charge nothing themselves and keep True.
        """
        world: WorldState = game_state.get("world")
        command = parsed_command.get("command", {})
        action = command.get("action", "unknown")
        # Row IC, Session 2b (the review, IC2B-V5): this road sits BELOW the
        # executor's refusal, and an objection can outlive the order it was
        # about — a man since given his task to prove himself takes no orders,
        # so the answer to his old objection carries nothing out for him.
        from backend.game_logic import trial as _trial
        _on_task = _trial.order_refusal(
            world, {**(command if isinstance(command, dict) else {}),
                    "marshal": (command.get("marshal") if isinstance(command, dict) else None)
                    or marshal_name}, action)
        if _on_task is not None:
            return _on_task
        if not charge_ap and trust_arm_pays_the_fortify():
            # S15H-4: the arm's 1 is what the pool must cover — the preferred
            # action's own pre-check (fortify's 2 from neutral) is not asked
            command["_arm_paid"] = True

        # Check action economy
        free_actions = ["status", "help", "end_turn", "unknown", "retreat", "wait", "debug", "cheat", "economy", "treasury", "finances", "break_square", "diplomatic_proposal", "diplomatic_mission", "diplomatic_feasibility", "diplomatic_advisory", "diplomatic_error", "diplomatic_break", "diplomatic_downgrade", "diplomatic_declare_war", "diplomatic_ultimatum", "diplomatic_ask_return", "diplomatic_bid", "invest_vassal", "change_autonomy", "make_vassal", "release_vassal", "grant_region_to_vassal", "make_amends", "propose_common_peace", "propose_white_peace", "request_terms", "sponsor_design", "buy_off_design", "guarantee_nation", "bind_to_war", "recognition_sweetener", "army", "set_war_goal"]
        action_costs_point = action not in free_actions

        # THE THIRD AP GATE — and the one a cautious marshal's counter-punch
        # is most likely to meet, because a cautious marshal is exactly who
        # objects. Aug 23, 2026 (review round): without the waiver here, a
        # player at 0 AP who insisted past the objection paid -8 trust to be
        # told "he follows your orders" and was THEN refused for want of an
        # action, with the free strike still unspent. Same predicate and the
        # same two exclusions as the pre-gates in `executor.execute`.
        _cp_holder = world.get_marshal(marshal_name) if marshal_name else None
        counter_punch_waiver = bool(
            action == "attack"
            and _cp_holder is not None
            and _cp_holder.nation == world.player_nation
            and _cp_holder.has_counter_punch()
            and not command.get("is_strategic")
            and not self._executor._attack_target_beyond_range(
                _cp_holder, command.get("target"), world))

        if action_costs_point and not counter_punch_waiver:
            is_admin = action in ADMIN_ACTIONS
            if is_admin:
                if world.admin_actions_remaining <= 0:
                    return {
                        "success": False,
                        "message": "No administrative actions remaining this turn!"
                    }
            elif world.actions_remaining <= 0:
                return {
                    "success": False,
                    "message": "No actions remaining this turn!"
                }

        # Strategic commands route through strategic executor
        if command.get("is_strategic") and command.get("strategic_type"):
            parsed_command["is_strategic"] = True
            parsed_command["strategic_type"] = command["strategic_type"]
            parsed_command["marshal"] = marshal_name
            strategic_result = self._executor._strategic._execute_strategic_command(parsed_command, command, game_state)
            if strategic_result is not None:
                result = strategic_result
                action_result = {"turn_advanced": False, "new_turn": None, "action_cost": 0}
                if result.get("success", False) and action_costs_point and not result.get("pending_objection"):
                    variable_cost = result.get("variable_action_cost", 1)
                    action_result = world.spend_actions(action, variable_cost)
                # ACH-1: the reply says what the charge took — it echoed
                # `variable_action_cost` (the price ASKED), which a free base
                # verb or a short pool never charged. A pending objection
                # charged nothing, so it reads 0 by the same rule.
                result["action_info"] = world.get_action_info(
                    action_result.get("action_cost", 0))
                return result

        if action == "attack":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                # RS-13 (Score Finish Step 2 reserve, Oct 2 2026): an attack
                # pressed through an objection (trust / insist / compromise)
                # prints its muster like any ordered attack — the confirm
                # popup stays off (`_muster_confirmed`), so the one-popup pin
                # holds. The disobey arm keeps none: nobody ordered it.
                # Row FUN, FUN-B2: a KEY battle pressed through an objection
                # waits for the player's card like any he orders (`battle_hand`)
                # — marked `_pressed`: the marshal's trust is already spent, so
                # that card cannot be called off. The strategic objection's
                # trust arm (`charge_ap=False`: its caller prices it) opts out
                # (`_hand_off`): a waiting battle there would be charged twice.
                _pressed = ({"_muster_confirmed": True, "_pressed": True,
                             **({} if charge_ap else {"_hand_off": True})}
                            if (THE_PRESSED_ATTACK_PRINTS_ITS_MUSTER
                                and not command.get("_disobedience"))
                            else None)
                result = self._executor._combat._execute_attack(
                    marshal, command.get("target"), world, game_state,
                    command=_pressed)
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "defend":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                result = self._executor._tactical._execute_defend(marshal, world, game_state)
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "move":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                result = self._executor._movement._execute_move(marshal, command.get("target"), world, game_state)
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "scout":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                result = self._executor._movement._execute_scout(marshal, command.get("target"), world, game_state)
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "recruit":
            result = self._executor._economy._execute_recruit(command, game_state)
        elif action == "build":
            result = self._executor._economy._execute_build(command, game_state)
        elif action == "repair":
            result = self._executor._economy._execute_repair(command, game_state)
        elif action == "fortify":
            result = self._executor._tactical._execute_fortify(command, game_state)
        elif action == "drill":
            result = self._executor._tactical._execute_drill(command, game_state)
        elif action == "unfortify":
            result = self._executor._tactical._execute_unfortify(command, game_state)
        elif action == "form_square":
            result = self._executor._combat._execute_form_square(command, game_state)
        elif action == "break_square":
            result = self._executor._combat._execute_break_square(command, game_state)
        elif action == "retreat":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                # W6-1 (BUG-CA-2): the stated destination survives the
                # objection round-trip.
                result = self._executor._movement._execute_retreat_action(
                    marshal, world, game_state, target=command.get("target"))
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "stance_change":
            result = self._executor._tactical._execute_stance_change(command, game_state)
        elif action == "hold":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                result = self._executor._tactical._execute_defend(marshal, world, game_state)
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "wait":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                # Row IC, Session 2 (IC-7): "Stay put" that he first objected
                # to and was then told to do — the player's own word still.
                if marshal.nation == getattr(world, "player_nation", None):
                    marshal.stay_put_turn = int(world.current_turn)
                result = self._executor._tactical._execute_wait(marshal, world, game_state)
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "bombardment":
            marshal = world.get_marshal(marshal_name)
            if marshal:
                nearest = world.find_nearest_enemy(marshal.location)
                if nearest and nearest[1] <= 2:
                    result = _with_bombardment_tableau(world, self._executor._combat._execute_bombardment(marshal, nearest[0], world, game_state), marshal, nearest[0])  # BA-2
                else:
                    result = {"success": False, "message": f"{marshal_name} has no valid bombardment target in range."}
            else:
                result = {"success": False, "message": f"Marshal {marshal_name} not found"}
        elif action == "garrison":
            result = self._executor._economy._execute_garrison(command, game_state)
        else:
            result = {"success": False, "message": f"Unknown action: {action}"}

        # Consume action if successful
        is_admin = action in {"recruit", "build", "repair"}
        action_result = {"turn_advanced": False, "new_turn": None, "action_cost": 0}
        # Aug 30, 2026 review: the WAIVER above exempts only the GATE, and this
        # charge never read the flags the combat executor stamps on a free
        # strike. So insisting past an objection on a counter-punch attack
        # printed "This attack costs NO actions." in the battle report and took
        # 1 AP anyway — the free strike sold twice. Same predicate as
        # `executor.execute`'s `is_free_action`, which is where the honest
        # `action_info` comes from on the ordinary (non-objection) route.
        _is_free_result = bool(result.get("free_action")
                               or result.get("no_action_cost"))
        if (result.get("success", False) and action_costs_point and charge_ap
                and not _is_free_result):
            if is_admin:
                action_result = {"turn_advanced": False, "new_turn": None,
                                 "action_cost": 1 if world.use_admin_action(1) else 0}
            else:
                variable_cost = result.get("variable_action_cost")
                if variable_cost is not None:
                    if variable_cost > 0:
                        if world.actions_remaining < variable_cost:
                            return {
                                "success": False,
                                "message": f"Not enough actions! Need {variable_cost}, have {world.actions_remaining}.",
                                "actions_remaining": int(world.actions_remaining),
                            }
                        # ACH-1: the same one charge as the executor's —
                        # an insisted fortify that shifts stance first
                        # reported 1 for its 2.
                        action_result = world.spend_actions(action, variable_cost)
                    else:
                        action_result = {"turn_advanced": False, "new_turn": None, "action_cost": 0}
                else:
                    action_result = world.spend_actions(action)

        result["action_info"] = {
            "cost": action_result.get("action_cost", 0),
            "remaining": world.actions_remaining,
            "turn_advanced": action_result.get("turn_advanced", False),
            "new_turn": action_result.get("new_turn")
        }

        if action_result.get("turn_advanced", False):
            tactical_events = world.get_last_tactical_events()
            if tactical_events:
                tactical_messages = []
                for event in tactical_events:
                    event_msg = event.get("message", "")
                    if event_msg:
                        tactical_messages.append(event_msg)

                if tactical_messages:
                    result["message"] = result.get("message", "") + "\n\n--- TURN EVENTS ---\n" + "\n".join(tactical_messages)
                    result["tactical_events"] = tactical_events

        # Row IC, Session 2 (the review, S3): an order carried out AFTER his
        # objection is an order given by hand too — his if-thens sleep this turn.
        from backend.commands import if_thens as _if_thens
        _if_thens.ordered_by_hand(world, marshal_name, action, command, result)
        return result

    def _execute_cheat(self, command: Dict, game_state: Dict) -> Dict:
        """
        Execute cheat commands for diplomatic system testing.

        Gated behind mock/debug mode.

        Supported: set_threat, set_relation, give_dp, give_region,
        trigger_coalition, set_war_exhaustion, set_diplo_state, create_vassal,
        set_vassal_loyalty, queue_ai_proposal, seed_hard_reject,
        trigger_commitment_paradox, clear_dialogue
        """
        import os
        world: WorldState = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}

        # Guard: cheats require an EXPLICIT debug opt-in (Aug 2026 health-check
        # shippable-build P0). The old CR-3(d) gate armed cheats whenever no
        # live LLM key was in play (key_source == "none" / LLM_MODE == mock) —
        # which is exactly the keyless-mock configuration a shipped build
        # runs, so every tester had the whole cheat surface. Debug is now an
        # affirmative switch, never a default: game_state["debug_mode"]
        # (main.py wires it from DEBUG_MODE, tests set it directly) or
        # DEBUG_MODE=true in the environment for hand-built game_states.
        # key_source and LLM_MODE are irrelevant to the gate — a mock player
        # is not a debugger any more than a BYOK player is.
        debug_mode = game_state.get("debug_mode", False) or (
            os.getenv("DEBUG_MODE", "false").lower() == "true"
        )
        if not debug_mode:
            return {
                "success": False,
                "message": "Cheat commands are disabled outside debug mode.",
            }

        cheat_type = (command.get("cheat_type") or command.get("target") or "").strip()
        cheat_args = command.get("cheat_args", [])

        if not cheat_type:
            return {"success": False, "message": "Usage: cheat <type> <args>"}

        if cheat_type == "set_threat":
            if not cheat_args:
                return {"success": False, "message": "Usage: cheat set_threat <value>"}
            value = max(0, min(100, int(cheat_args[0])))
            old = world.threat_level
            world.threat_level = value
            return {"success": True, "message": f"Threat level: {old} → {value}"}

        if cheat_type == "set_relation":
            if len(cheat_args) < 2:
                return {"success": False, "message": "Usage: cheat set_relation <nation> <value>"}
            nation = cheat_args[0]
            value = max(-100, min(100, int(cheat_args[1])))
            player = world.player_nation
            key = world._make_diplo_key(player, nation)
            old = world.nation_relations.get(key, 0)
            world.nation_relations[key] = value
            return {"success": True, "message": f"Relation France↔{nation}: {old} → {value}"}

        if cheat_type == "give_dp":
            if not cheat_args:
                return {"success": False, "message": "Usage: cheat give_dp <amount>"}
            amount = int(cheat_args[0])
            old = getattr(world, 'diplomatic_points', 0)
            world.diplomatic_points = old + amount
            return {"success": True, "message": f"DP: {old} → {world.diplomatic_points}"}

        if cheat_type == "give_region":
            if len(cheat_args) < 2:
                return {
                    "success": False,
                    "message": "Usage: cheat give_region <region> <nation>",
                }
            region_name = _resolve_cheat_name(cheat_args[0], world.regions.keys())
            if not region_name:
                return {
                    "success": False,
                    "message": f"Unknown region: {cheat_args[0]}",
                }

            known_nations = [
                world.player_nation,
                *list(getattr(world, "enemy_nations", [])),
                *list(getattr(world, "vassals", {}).keys()),
                *[r.controller for r in world.regions.values() if r.controller],
            ]
            nation = _resolve_cheat_name(cheat_args[1], known_nations)
            if not nation:
                return {
                    "success": False,
                    "message": f"Unknown nation: {cheat_args[1]}",
                }

            region = world.regions[region_name]
            old_controller = region.controller or "None"
            region.controller = nation
            world.invalidate_active_nations_cache()
            return {
                "success": True,
                "message": f"Region {region_name}: {old_controller} -> {nation}",
            }

        if cheat_type == "trigger_coalition":
            from backend.game_logic.coalition import get_qualifying_nations, form_coalition
            qualifying = get_qualifying_nations(world)
            if not qualifying:
                return {"success": False, "message": "No qualifying nations for coalition."}
            result = form_coalition(qualifying, world)
            return result

        if cheat_type == "trigger_commitment_paradox":
            if world.pending_diplomatic_dialogue is not None:
                return {
                    "success": False,
                    "message": (
                        "A diplomatic dialogue is already open. Resolve it or run "
                        "`cheat clear_dialogue`, then retry."
                    ),
                }
            attacker = cheat_args[0] if len(cheat_args) >= 1 else "Prussia"
            defender = cheat_args[1] if len(cheat_args) >= 2 else "Austria"
            player = world.player_nation
            if attacker == defender or player in (attacker, defender):
                return {
                    "success": False,
                    "message": (
                        "Usage: cheat trigger_commitment_paradox "
                        "[ai_attacker] [ai_defender]"
                    ),
                }

            from backend.game_logic.diplomacy import declare_war, set_diplomatic_state
            set_diplomatic_state(world, player, attacker, "ALLIANCE", "cheat_command")
            set_diplomatic_state(world, player, defender, "ALLIANCE", "cheat_command")
            set_diplomatic_state(world, attacker, defender, "PEACE", "cheat_command")
            result = declare_war(world, attacker, defender)

            if result.get("success") and world.commitment_paradox_popup is not None:
                return {
                    "success": True,
                    "message": (
                        f"Commitment paradox triggered: {attacker} declared war "
                        f"on {defender} while both are allied with {player}."
                    ),
                    "commitment_paradox_popup": world.commitment_paradox_popup,
                    "diplomatic_dialogue": world.pending_diplomatic_dialogue,
                    "awaiting_diplomatic_response": True,
                }

            return {
                "success": False,
                "message": result.get(
                    "message",
                    "War fired, but no commitment paradox popup was produced.",
                ),
            }

        if cheat_type == "set_war_exhaustion":
            if len(cheat_args) < 2:
                return {"success": False, "message": "Usage: cheat set_war_exhaustion <nation> <value>"}
            nation = cheat_args[0]
            value = max(0, min(200, int(cheat_args[1])))
            old = world.war_exhaustion.get(nation, 0)
            world.war_exhaustion[nation] = value
            return {"success": True, "message": f"War exhaustion {nation}: {old} → {value}"}

        if cheat_type == "set_diplo_state":
            if len(cheat_args) < 2:
                return {"success": False, "message": "Usage: cheat set_diplo_state <nation> <state>"}
            nation = cheat_args[0]
            state = cheat_args[1].upper()
            player = world.player_nation
            from backend.game_logic.diplomacy import (
                cleanup_war_end,
                set_diplomatic_state,
            )
            if state == "WAR" and not world.is_at_war(player, nation):
                from backend.game_logic.settlement_helpers import ensure_war_instance_for_pair
                war_instance_result = ensure_war_instance_for_pair(
                    world,
                    player,
                    nation,
                    entry_path="scripted_or_debug_war_entry",
                    reason="cheat set_diplo_state WAR",
                )
                if not war_instance_result.get("ok"):
                    return {
                        "success": False,
                        "message": (
                            f"Debug WAR blocked: {war_instance_result.get('error')} "
                            f"({war_instance_result.get('details', {}).get('reason', '')})"
                        ),
                        "error": war_instance_result.get("error"),
                        "error_details": war_instance_result.get("details", {}),
                    }
            old = set_diplomatic_state(world, player, nation, state, "cheat_command")
            if old in ("WAR", "ARMISTICE") and state != "WAR":
                diplo_key = world._make_diplo_key(player, nation)
                # DD1-5 (DD-1 S7): the one exit (`cleanup_war_end`) restamps
                # the instance from the state just written — the cheat's own
                # `mark_pair_armistice` call was the only one in production.
                cleanup_war_end(
                    world,
                    diplo_key,
                    conclude_objectives=(state != "ARMISTICE"),
                )
            return {"success": True, "message": f"Diplomatic state {player}↔{nation}: {old} → {state}"}

        if cheat_type == "create_vassal":
            if not cheat_args:
                return {"success": False, "message": "Usage: cheat create_vassal <nation> [lord]"}
            nation = cheat_args[0]
            # VS-5 staging: a second (debug-only) arg overrides the lord so an
            # ENEMY-held vassal can be staged — 1805 boots zero enemy vassals, so
            # the settlement `vassal_transfer` ratification path had no way to be
            # driven live. Default lord stays France. The treaty still requires
            # OPEN_BORDERS+ between lord and vassal (set it up first).
            lord = cheat_args[1] if len(cheat_args) >= 2 else "France"
            from backend.game_logic.vassal import create_vassal_treaty
            result = create_vassal_treaty(world, lord, nation, 0)
            return result

        if cheat_type == "set_vassal_loyalty":
            if len(cheat_args) < 2:
                return {"success": False, "message": "Usage: cheat set_vassal_loyalty <nation> <value>"}
            nation = cheat_args[0]
            if nation not in world.vassals:
                return {"success": False, "message": f"{nation} is not a vassal."}
            value = max(0, min(100, int(cheat_args[1])))
            old = world.vassals[nation]["loyalty"]
            world.vassals[nation]["loyalty"] = value
            return {"success": True, "message": f"Vassal loyalty {nation}: {old} → {value}"}

        if cheat_type == "queue_ai_proposal":
            if len(cheat_args) < 2:
                return {"success": False, "message": "Usage: cheat queue_ai_proposal <nation> <type>"}
            nation = cheat_args[0]
            proposal_type = cheat_args[1]
            player = world.player_nation
            proposal = {
                "source": nation,
                "proposal_type": proposal_type,
                "priority": 1,
                "terms": {
                    "type": proposal_type,
                    "proposer_nation": nation,
                    "target_nation": player,
                    "sweeteners": [],
                    "demands": [],
                    "clauses": [],
                },
                "talleyrand_assessment": f"A {proposal_type} proposal from {nation} (debug-generated).",
                "turn_generated": int(world.current_turn),
            }
            from backend.game_logic.ai_diplomacy import deliver_ai_proposal
            deliver_ai_proposal(proposal, world)
            return {
                "success": True,
                "message": f"Queued {_proposal_display_name(proposal_type)} proposal from {nation} to France.",
            }

        if cheat_type == "seed_hard_reject":
            if not cheat_args:
                return {
                    "success": False,
                    "message": "Usage: cheat seed_hard_reject <nation> [active_strikes]",
                }
            nation = cheat_args[0]
            strike_count = 3
            if len(cheat_args) >= 2:
                strike_count = max(0, int(cheat_args[1]))
            player = world.player_nation
            pair_key = f"{player}|{nation}"
            current_turn = int(getattr(world, "current_turn", 0))
            history = dict(getattr(world, "betrayal_history", {}) or {})

            if strike_count == 0:
                history.pop(pair_key, None)
                world.betrayal_history = history
                return {
                    "success": True,
                    "message": f"Cleared remembered betrayal strikes for {player} -> {nation}.",
                }

            strikes = []
            for index in range(strike_count):
                strikes.append({
                    "severity": "medium",
                    "turn": max(1, current_turn - (strike_count - index - 1)),
                    "episode_id": f"debug_betrayal_{nation.lower()}_{index + 1}",
                    "decays_on_turn": current_turn + 20 + index,
                })

            history[pair_key] = {
                "strikes": strikes,
                "categories": ["treaty_breach"],
                "last_turn": current_turn,
            }
            world.betrayal_history = history

            from backend.game_logic.diplomacy import has_hard_reject_posture

            if has_hard_reject_posture(world, player, nation):
                posture_text = f"{nation} will hard-reject deep treaties."
            else:
                posture_text = f"{nation} has remembered betrayal strikes, but hard reject is not yet armed."

            return {
                "success": True,
                "message": (
                    f"Seeded {_plural(int(strike_count), 'active betrayal strike')} for {player} -> {nation}. "
                    f"{posture_text}"
                ),
            }

        if cheat_type == "clear_dialogue":
            had_dialogue = world.pending_diplomatic_dialogue is not None
            world.dialogue_manager.pop()
            world.incoming_proposal_popup = None
            if had_dialogue:
                return {"success": True, "message": "Cleared stuck diplomatic dialogue."}
            return {"success": True, "message": "No dialogue was pending."}

        return {"success": False, "message": f"Unknown cheat type: {cheat_type}"}
