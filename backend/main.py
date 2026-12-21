"""
FastAPI server for Project Sovereign
Connects Godot frontend to Python game logic
"""

import os
import re  # soft-stop option token matching (playthrough fix, Aug 1 2026)
import asyncio  # noqa: E402 - 3A-1: state_lock (async middleware)
import contextvars  # noqa: E402 - FA-39: per-request parse provenance
import weakref  # noqa: E402 - 3A-1: per-event-loop state locks
from pathlib import Path
import functools
from dataclasses import dataclass, field
from typing import Any, Optional

from dotenv import load_dotenv

# Load .env BEFORE any imports that might read env vars
load_dotenv()

# PB-4 (the release build, Sept 23 2026): an emoji must never crash a turn on
# a cp1252 console, and the shipped build tees everything it prints into
# %APPDATA%\InkAndIron\logs\server.log — the file a player can send. Off in the
# dev repo unless INK_IRON_LOG_DIR is set. Installed before the first print.
from backend import runtime_log  # noqa: E402
runtime_log.install()
from backend.build_info import build_version  # noqa: E402

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse  # WS-1: the foreign caller's 403
from pydantic import BaseModel, Field  # noqa: F401

from backend import errors as _errors  # CODE-3: `report` is a local name below
from backend.commands import take_back as _take_back  # row PW part 3: the last order, taken back
from backend.commands.parser import CommandParser
from backend.commands.executor import CommandExecutor
from backend.commands.dialogue_routing import (
    match_dialogue_answer,
    format_answer_words,
    tactical_objection_answers,  # ACH-X9: the one list of an objection's answers
)
from backend.models.world_state import WorldState
from backend.nation_config import DEFAULT_PLAYER_NATION, get_player_nation
from backend.models.intel import FULL  # noqa: E402, F811 — used by the forced-march origin (PT-D4)
from backend.commands.meta_executor import _filter_tactical_events_by_fog
import backend.save_manager as save_manager
from backend.save_manager import autosave, save_game, load_game, list_saves, delete_save, scan_saves
# Tier 1 (DYNAMISM_SPEC.md §2): the menu's seed roll (GET /test).
from backend.game_logic.campaign_variance import roll_campaign_seed as _roll_campaign_seed
from backend.display_names import marshal_title  # SF5-X3: the ONE style for a marshal in prose

# ════════════════════════════════════════════════════════════
# DEBUG MODE: Set to True to enable debug endpoints
# ════════════════════════════════════════════════════════════
DEBUG_MODE = os.getenv("DEBUG_MODE", "false").lower() == "true"

# ════════════════════════════════════════════════════════════
# STARTUP: Show LLM configuration
# ════════════════════════════════════════════════════════════
print("=" * 60)
print("PROJECT SOVEREIGN - Server Starting")
print("=" * 60)
llm_mode = os.getenv("LLM_MODE", "mock")
api_key = os.getenv("ANTHROPIC_API_KEY", "")
print(f"BUILD: {build_version()}")
print(f"LLM_MODE: {llm_mode}")
# PB-4: never print any part of the key — this line now reaches server.log,
# the file players are asked to send with a bug report.
print(f"ANTHROPIC_API_KEY: {'SET' if api_key else 'NOT SET'}")
print("=" * 60)

# Initialize game
app = FastAPI(title="Project Sovereign API")
parser = CommandParser()  # Uses LLM_MODE from environment
executor = CommandExecutor()
world = None
game_state = {"world": None, "debug_mode": DEBUG_MODE}
# 3A-1: Protects state-mutating endpoints. asyncio, NOT threading (July 18,
# 2026): the middleware that takes it is `async def`, so a threading.Lock held
# across `await call_next` blocks the whole event loop for the request's
# duration — see serialize_state_mutations. The handlers themselves are sync
# (`def`), so FastAPI runs them in a threadpool; the ONLY acquisition site is
# that one middleware, on the loop thread.
#
# PER-LOOP, not module-level. An asyncio.Lock binds to the first event loop
# that awaits it and raises "bound to a different event loop" on any other —
# and each `TestClient` spins up a fresh loop, so a single module-level lock
# broke 21 endpoint tests the moment a second client was constructed. The same
# hazard exists in production for any loop restart. Keyed by the running loop,
# which is exactly the scope over which mutual exclusion is meaningful: two
# different loops cannot be concurrently serving the same in-process world.
# Keyed by the loop OBJECT in a WeakKeyDictionary, not by id(loop). CPython
# reuses memory addresses, so an id-keyed map hands a brand-new loop the lock
# belonging to a collected one — which then raises the very
# "bound to a different event loop" error this indirection exists to prevent.
# The weak keys also mean entries retire with their loop instead of leaking.
_state_locks: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
# UI-6 the readback (`GET /parse_preview`): a counter that moves whenever the
# world may have — after every POST (`serialize_state_mutations`) and on every
# world swap (`_set_active_world`). The readback caches its parse state per
# epoch (Rule 8: `get_llm_game_state` scans every region).
_STATE_EPOCH = 0


def _bump_state_epoch() -> None:
    global _STATE_EPOCH
    _STATE_EPOCH += 1


def get_state_lock() -> asyncio.Lock:
    """The state lock for the CURRENT running event loop."""
    loop = asyncio.get_running_loop()
    lock = _state_locks.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _state_locks[loop] = lock
    return lock


def _resolve_sovereign_map() -> str:
    """Resolve the SOVEREIGN_MAP flag for the game bootstrap (Map Slice 5, G1).

    The game ships the 126-province Europe map: the default is "europe".
    Rollback is a flag flip, not a code change — set SOVEREIGN_MAP=legacy to
    restore the 19-region world. Read per-call (not cached at import) so a
    running process and the test suite can exercise both paths.
    """
    value = os.getenv("SOVEREIGN_MAP", "europe").strip().lower()
    if value not in ("europe", "legacy"):
        print(f"[WARN] Unknown SOVEREIGN_MAP={value!r} -- falling back to 'europe'")
        return "europe"
    return value


# Map Slice 7 default-boot flip: the shipped campaign IS the 1805 scenario.
# Absolute so the boot works regardless of CWD.
#
# PB-1 (Sept 23, 2026): the maps folder is derived from region.py's registry
# path, NEVER from this file's own __file__. This module is PyInstaller's ENTRY
# script, and an entry script's __file__ is <bundle>\_internal\main.py
# (measured with a 6.19 onedir probe build) — so the old parents[1] resolved to
# the bundle root, outside _internal, while ink_iron.spec ships the maps inside
# it, and the frozen server died at import. region.py is an IMPORTED module, so
# its __file__ mirrors the repo layout inside _internal in both worlds.
from backend.models.region import EUROPE_REGISTRY_PATH  # noqa: E402

MAPS_DIR = Path(EUROPE_REGISTRY_PATH).parent
_DEFAULT_SCENARIO_PATH = MAPS_DIR / "europe_1805.json"
# Explicit opt-out sentinel: with a scenario as the default, tests/devs need an
# env value that means "no scenario — boot the bare flag-resolved world".
SCENARIO_NONE_SENTINEL = "none"

# POSITION 7: named scenarios a client may request over HTTP (/new_game).
# Names map to repo-root-derived paths (the _DEFAULT_SCENARIO_PATH idiom) —
# a raw path is NEVER accepted over the wire.
# S14d part 2 (TABLE_LESSON_SPEC §4.4): the allowlist is DERIVED from the
# School's one tuple — a lesson added there is bootable here and nowhere
# else; the Danube's path keeps its name (the release pin reads it).
from backend.game_logic.tutorial_state import SCENARIO_FILES, SCHOOL_SCENARIOS  # noqa: E402
SCENARIO_ALLOWLIST = {name: MAPS_DIR / SCENARIO_FILES[name] for name in SCHOOL_SCENARIOS}
TUTORIAL_SCENARIO_PATH = SCENARIO_ALLOWLIST["tutorial"]  # PB-1: see MAPS_DIR


def _resolve_scenario_path() -> str:
    """Resolve the scenario for the game bootstrap (Slice 7 default-boot flip).

    Precedence (read per-call so tests can exercise every path):
    1. SOVEREIGN_SCENARIO=<path> — explicit scenario, fails loudly downstream.
    2. SOVEREIGN_SCENARIO=none — bare flag-resolved world (opt-out sentinel).
    3. SOVEREIGN_MAP=legacy — no scenario (the G1 rollback drill stays a pure
       flag flip: legacy world, legacy marshals, no code change).
    4. SOVEREIGN_SMOKE_START set — no scenario (presets seed their own wars in
       the WorldState constructor; combining them with a scenario is untested
       by design — the never-combine rule, STATUS §Diplomacy accommodations).
    5. Default: the authored 1805 opening (europe_1805.json).
    """
    explicit = os.getenv("SOVEREIGN_SCENARIO", "").strip()
    if explicit:
        if explicit.lower() == SCENARIO_NONE_SENTINEL:
            return ""
        return explicit
    if _resolve_sovereign_map() == "legacy":
        return ""
    if os.getenv("SOVEREIGN_SMOKE_START", "").strip():
        print("[WARN] SOVEREIGN_SMOKE_START set -- skipping the default 1805 scenario boot")
        return ""
    return str(_DEFAULT_SCENARIO_PATH)


def _build_new_world(
    player_nation: str = DEFAULT_PLAYER_NATION,
    scenario_override: str = "",
    seed: Optional[str] = None,
) -> WorldState:
    """Create a fresh campaign world with the default start-state.

    A configured SOVEREIGN_SCENARIO fails LOUDLY (missing file / invalid
    scenario raises) — silently falling back to the default world would run
    the wrong campaign and hide scenario-authoring errors.

    POSITION 7: `scenario_override` (an allowlist-resolved PATH, already
    validated by the caller) outranks the whole env precedence chain — an
    explicit player request beats process env, which is also what makes it
    reachable under the test suite's SOVEREIGN_SCENARIO=none pin. Empty
    override → byte-identical to the pre-override behavior.
    """
    scenario_path = str(scenario_override).strip() or _resolve_scenario_path()
    if scenario_path:
        if os.getenv("SOVEREIGN_SMOKE_START", "").strip():
            # An EXPLICIT scenario + a smoke preset is the documented
            # never-combine pair (the preset seeds wars in the constructor,
            # the scenario seeds its own) — fail loudly rather than boot an
            # untested hybrid. (The DEFAULT scenario already yields to the
            # preset in _resolve_scenario_path.)
            raise ValueError(
                "SOVEREIGN_SCENARIO and SOVEREIGN_SMOKE_START are both set — "
                "never combine them (unset one; see docs/STATUS.md "
                "'Diplomacy accommodations')."
            )
        print(f"SOVEREIGN_SCENARIO: loading scenario from {scenario_path!r}")
        # Tier 1: `seed=None` resolves inside from_scenario exactly as
        # before (env, else historical) — the process boot is byte-identical.
        return WorldState.from_scenario(scenario_path, seed=seed)
    legacy_world = WorldState(
        player_nation=player_nation, sovereign_map=_resolve_sovereign_map())
    if seed is not None and str(seed).strip():
        # The legacy fixture board authors no bands, so the seed is carried
        # for display and the in-campaign levers (jitter, tie-breaks) only.
        legacy_world.campaign_seed = str(seed).strip()
    return legacy_world


def _set_active_world(new_world: WorldState) -> WorldState:
    """Install a world instance as the active campaign state."""
    global world
    world = new_world
    game_state["world"] = new_world
    _bump_state_epoch()   # UI-6: the readback's cache never outlives a swap
    _take_back.new_board()   # row PW part 3: a swapped-in world has nothing to take back
    # WS-11: a campaign the server holds rolls its battles on its own seed.
    from backend.game_logic.campaign_variance import serve_campaign
    serve_campaign(new_world)
    return new_world


def _ensure_first_morning(target_world: WorldState) -> None:
    """LV-1 (row EP F1): every live campaign has a briefing the Dispatch
    screen (R) can find — before this, `build_morning_dispatch` ran only at
    end turn, so turn 1 had none and R said "No dispatch available yet".

    Builds the BOOT briefing (`build_morning_dispatch(..., boot=True)`: the
    pure halves, no consuming arm — see its docstring) when the world has no
    stored dispatch: a campaign just created, or a save written before its
    first end turn. A world that already carries one keeps it untouched."""
    from backend.game_logic import dispatch as _dispatch
    if (getattr(target_world, "last_morning_dispatch", None)):
        # EA-13 (the economy audit, October 5, 2026): a loaded campaign keeps
        # its accounts from the moment it is opened (the boot briefing below
        # keeps them itself), so the next morning's ledger can say what moved.
        from backend.game_logic.ledger import snapshot_morning_accounts
        snapshot_morning_accounts(target_world)
        return
    _dispatch.build_morning_dispatch(target_world, boot=True)


def _readable_dispatch(target_world: WorldState) -> dict:
    """The stored briefing as a reader receives it — `GET /dispatch`, and the
    `/new_game` and `/load` responses that render it (LV-1).

    UX23-R4: the stored dispatch is frozen at turn start, so "Unmet
    Marshals" went on naming a marshal the player had already paid — the
    same shown-not-applied class the reward rail fixed, one surface over.
    ONLY that block is re-derived, and onto a COPY. Rebuilding the whole
    dispatch is not an option: `build_morning_dispatch` consumes
    `pending_dispatch_events`, overwrites the PC-7 headline-lead memory,
    latches `last_expectation_seen`, re-adds notification families and rolls
    `check_sabotage_discovery` — pressing R would re-roll sabotage. A read
    must not mutate, and this one does not: `dict(...)` twice, then a pure
    builder.

    S14E-30 (S14f part 2): MARSHAL STATUS is re-derived on read the same way.
    The briefing is built inside the end turn, AFTER the advance has raised a
    marshal's first-step interrupt, so his stored row reads "HALTED at Tyrol —
    awaiting your word"; "Continue as Ordered" then marches him on, and the R
    re-read went on saying HALTED for the rest of the turn. The section is a
    pure read of the roster (`_build_marshal_status`: no consuming arm, the
    same builder the boot briefing runs), replaced in the COPY only.

    S14E-X122 (S14f part 2): the HEADLINE and Berthier's NOTE are the morning's
    too, and are NOT re-derived: the headline pick is not a pure read of the
    board (its exact-repeat demotion reads `last_morning_dispatch`, the
    streak / escalation ladder reads `headline_lead_memory`; on a re-read the
    stored headline would be its own "yesterday" and demote itself). Instead
    the COPY carries `stale_headline: True` when a corps' location or status
    differs from the stored row (`_dispatch_roster_moved`), and both dispatch
    screens caption the headline and note "as of this morning"."""
    dispatch = getattr(target_world, "last_morning_dispatch", None)
    if not dispatch:
        return {}
    from backend.game_logic.dispatch import _build_marshal_status
    from backend.game_logic.dotation import build_unmet_marshals
    from backend.nation_config import get_player_nation
    dispatch = dict(dispatch)
    situation = dict(dispatch.get("situation") or {})
    situation["unmet_marshals"] = build_unmet_marshals(
        target_world, target_world.player_nation)
    dispatch["situation"] = situation
    try:
        live_rows = _build_marshal_status(
            target_world, get_player_nation(target_world))
        # S14E-X122: the headline and Berthier's note stay the morning's (see
        # the docstring) - say so when the board they describe has moved.
        if _dispatch_roster_moved(dispatch.get("marshals"), live_rows):
            dispatch["stale_headline"] = True
        dispatch["marshals"] = live_rows
    except Exception as exc:
        # A read must never fail a /load or a /new_game over a section it can
        # still serve from the store: keep the morning's rows, and say so.
        _errors.report(exc, "main._readable_dispatch: dispatch._build_marshal_status")
    return dispatch


def _dispatch_roster_moved(stored_rows, live_rows) -> bool:
    """S14E-X122: has any corps' WHERE or WHAT changed since the stored
    briefing was written? The headline's subject is a corps and a place
    ("Massena and Teulie stand 31,319 men at Tyrol"), so a changed location or
    status row is the headline gone stale; a casualty or a trust point is not."""
    def _keyed(rows):
        return {str((r or {}).get("name") or ""): ((r or {}).get("location"), (r or {}).get("status"))
                for r in (rows or []) if isinstance(r, dict)}
    return _keyed(stored_rows) != _keyed(live_rows)


def _reset_world_state(
    player_nation: str = DEFAULT_PLAYER_NATION,
    scenario_override: str = "",
    seed: Optional[str] = None,
) -> WorldState:
    """Replace the active campaign with a fresh world.

    `seed=None` (the process boot) keeps today's resolution exactly
    (SOVEREIGN_SEED env, else historical); /new_game passes the effective
    seed it resolved (Tier 1)."""
    new_world = _build_new_world(
        player_nation=player_nation, scenario_override=scenario_override,
        seed=seed)
    # LV-1: the first morning has a briefing — every creation road (the
    # process boot, New Campaign, the School of War) passes here.
    _ensure_first_morning(new_world)
    return _set_active_world(new_world)


_reset_world_state()
print(f"SOVEREIGN_MAP: {world.sovereign_map} ({len(world.regions)} regions)")
# AI-0b boot banner: the seed is reported here but its default lives in
# WorldState.__init__ (SOVEREIGN_SEED env) — it is orthogonal to the
# scenario-path precedence chain above, not a rung in it (spec §3.8.1).
print(f"SOVEREIGN_SEED: campaign seed {world.campaign_seed!r}")


def get_llm_game_state() -> dict:
    """
    Build game state dict in the format expected by prompt_builder.

    The LLM prompt builder expects:
    - marshals: {name: {location, strength, morale}}
    - enemies: {name: {location, strength, nation}}
    - map_data: {region: {controller, marshals: [{name, personality}]}}

    This is separate from get_game_state_summary() which is for the frontend.
    """
    # Build marshals dict (player marshals)
    marshals = {}
    for m in world.get_player_marshals():
        if m.strength > 0:  # Only alive marshals
            marshals[m.name] = {
                "location": m.location,
                "strength": int(m.strength),
                "morale": int(m.morale),
            }

    # Build enemies dict — fog-filtered (V2-5)
    # Only include enemies in regions with PARTIAL+ visibility.
    # PARTIAL: show "unknown" strength. FULL: show exact.
    from backend.models.intel import FULL, PARTIAL, VISIBILITY_PRIORITY
    enemies = {}
    for m in world.get_enemy_marshals():
        if m.strength > 0:  # Only alive marshals
            region_intel = world.get_region_intel(m.location)
            vis = region_intel.visibility
            if VISIBILITY_PRIORITY.get(vis, 0) >= VISIBILITY_PRIORITY[PARTIAL]:
                enemies[m.name] = {
                    "location": m.location,
                    "strength": int(m.strength) if vis == FULL else "unknown",
                    "nation": m.nation,
                }

    # Build map_data dict — R5: fog-filter enemy marshals
    map_data = {}
    for region_name, region in world.regions.items():
        marshals_here = world.get_marshals_in_region(region_name)
        region_vis = world.get_region_intel(region_name).visibility_at_least(PARTIAL)
        visible_marshals = [
            {"name": m.name, "personality": getattr(m, 'personality', 'unknown')}
            for m in marshals_here
            if m.strength > 0
            and (m.nation == world.player_nation or region_vis)
        ]
        map_data[region_name] = {
            "controller": region.controller or "Neutral",
            "marshals": visible_marshals,
        }

    return {
        "turn": int(world.current_turn),
        "gold": int(world.gold),
        "marshals": marshals,
        "enemies": enemies,
        "map_data": map_data,
        # July 2026 AI audit: the live providers read game_state["world"]
        # for the command-history repetition guardrail (anti-spam on the
        # strategic-score bonuses) — without it they silently sent empty
        # history on every parse. Never serialized: this dict only feeds
        # prompt building.
        "world": world,
    }

def _player_coalition_brewing(w):
    """Stage D review fix [r1]: the top-bar alarm reads only a brewing that
    TARGETS the player — an eclipse brewing (target_nation != player) must
    not pulse France's coalition warning."""
    brewing = getattr(w, 'coalition_brewing', None)
    if not brewing:
        return None
    player = getattr(w, 'player_nation', 'France')
    if (brewing.get("target_nation") or player) != player:
        return None
    return brewing


def _dp_ceiling(w) -> int:
    """The DP denominator the top bar shows — the base clamp plus the Seat.

    NP promise audit: the Emperor holding court in his capital adds +1
    ABOVE `calculate_dp`'s 1-5 clamp (NP-5's deliberate choice), so the
    HUD read "DP: 6/5". Single source in `diplomacy.displayed_dp_ceiling`.
    """
    from backend.game_logic.diplomacy import displayed_dp_ceiling
    return int(displayed_dp_ceiling(w))


def _get_talleyrand_state_label(w) -> str:
    """Get Talleyrand state label for top bar (authority-based, PL-23)."""
    if not hasattr(w, 'authority_tracker'):
        return "UNKNOWN"
    return w.authority_tracker.get_authority_label()


# IQ-4 (R7): an alias of the ONE chokepoint in display_names — the name
# stays because tests read it. Same five keys it always held.
# MS-8: "CONTINENTAL_SYSTEM" removed — see MISSION_DP_COSTS.
from backend.display_names import MISSION_TYPE_DISPLAY as _MISSION_TYPE_DISPLAY  # noqa: E402


def _get_talleyrand_mission_summary(w) -> str:
    """Get Talleyrand mission summary for top bar."""
    from backend.game_logic.diplomatic_dialogue import mission_is_live
    mission = getattr(w, 'active_diplomatic_mission', None)
    if mission_is_live(w):
        raw_type = mission.get("type", "Unknown")
        m_type = _MISSION_TYPE_DISPLAY.get(raw_type, raw_type.replace("_", " ").title())
        m_target = mission.get("target", "Unknown")
        summary = f"{m_type} → {m_target}"
        # S14G-25 (Pre-Deploy S14h part 2, October 26, 2026): a mission paused
        # because Talleyrand carries a letter said "Improving Relations →
        # Prussia" as if he were at the court (`mission_status` knew:
        # pause_reason "transit"). The suffix is the one literal the rail's
        # chip prints too (`diplomacy.MISSION_PAUSED_SUFFIX`).
        from backend.game_logic.diplomacy import MISSION_PAUSED_SUFFIX, mission_paused_for_letter
        if mission_paused_for_letter(w):
            summary += f" ({MISSION_PAUSED_SUFFIX})"
        return summary
    return "None"


def _capture_popup_passthroughs(response: dict) -> dict:
    """Non-None PopupQueue keys already delivered into `response`.

    `_include_popup_passthroughs` POPS its winner off the queue and clears
    the world field, so a response that is later discarded takes the popup
    with it — irrecoverably, for any one-shot event.
    """
    from backend.models.cooldown_manager import PopupQueue
    return {
        key: response[key]
        for key in set(PopupQueue.RESPONSE_KEYS.values())
        if response.get(key) is not None
    }


def _restore_popup_passthroughs(response: dict, carried: dict) -> None:
    """Re-stamp carried popups onto a rebuilt response, never clobbering a
    popup the rebuild legitimately delivered."""
    for key, value in carried.items():
        if response.get(key) is None:
            response[key] = value


def _formations_history_names(world, text: str, event: dict) -> str:
    """Thin door onto formations.apply_formation_names_to_history."""
    from backend.game_logic.formations import apply_formation_names_to_history
    return apply_formation_names_to_history(world, text, event)


def _attach_nation_identity_overrides(response: dict, world) -> None:
    """NA-6 §11.10-3 — stamp the formed-nation display/flag overrides.

    Empty dicts at boot by construction (nothing can form at boot), so
    this is zero behavior change until the first proclamation.

    Deliberately applied to the hand-rolled GET payloads too, not just
    `build_base_response`: the ledgers, dispatch, campaign log, marshal
    overview and map topology all render nation names, and a player who
    LOADS a save with formations and opens a ledger before issuing any
    command would otherwise read the dead name (§11.8 stage 3: "no
    surface may show the dead name"). One helper, every door.
    """
    from backend.game_logic.formations import (
        build_nation_display_overrides, build_nation_flag_overrides,
    )
    response["nation_display_overrides"] = build_nation_display_overrides(world)
    response["nation_flag_overrides"] = build_nation_flag_overrides(world)


# ── FA slice 6 "The Popup Queue" (September 4, 2026) ─────────────────────
# `build_base_response` drains the PopupQueue by default and `pop_highest`
# REMOVES the entry — so every response whose client callback renders no
# popup key, or renders only ONE route of what it carries, destroyed
# whatever was queued (the one-shot Talleyrand sabotage card, a petition, a
# proposal). Measured on the shipped board by a read-only reproduction
# (docs/audits/fa_build_2026_09_04/REPRO_E_the_popup_queue.md): ten of the
# twelve /command question-bearing early returns, fifteen refusal arms in
# seven endpoints, the end-turn response that could never carry the petition
# (FA-5, P1), /load draining draft notices the world swap never renders, and
# a cancel button blocking on a SOFT stop the typed cancel walks through.
# ONE rule: a response may carry a popped popup only when the callback that
# consumes it runs the route table AND the response carries no question of
# its own.
# The parser refusals that reach the player VERBATIM (WO-1's arm): an
# enemy addressee (WO-1), and a reward whose object is one of our fallen
# (CRT-2 / CQ-17, SR-3b) — both carry candidates=[], so without this arm
# they fall through to the generic Berthier recovery.
VERBATIM_PARSE_REFUSAL_KINDS = frozenset({"task_line", "enemy_addressee", "fallen_recipient",
                                          "compound_pronoun", "arrival_charge",
                                          "two_orders",     # UI6-X43 / X56 / X65
                                          "if_then"})       # row IC (IC-9): a line not taken
THE_COLOURS_KNOW_OUR_FRIENDS = True      # SF7-X26: each enemy-phase battle names its sides' standing toward the player, so an ally's victory is not printed as a defeat

_QUESTION_STATES = frozenset({
    "awaiting_player_choice", "awaiting_clarification", "awaiting_redemption_choice",
})
_QUESTION_KEYS = (
    "pending_objection", "pending_strategic_objection", "pending_glorious_charge",
    "pending_interrupt", "pending_capture_choice", "diplomatic_dialogue",
    "awaiting_diplomatic_response", "marshal_petition", "redemption_event",
    # Row FUN, FUN-B2: a key battle that waits for the player's card and words
    "battle_hand",
)


def _result_carries_question(result) -> bool:
    """FA slice 6: does this executor result itself ask the player something?
    The client renders the FIRST matching route and returns — a second popup
    riding the same response is never rendered, and `pop_highest` has already
    destroyed it. Read by `_build_result_response` to decide the drain."""
    if not isinstance(result, dict):
        return False
    if result.get("state") in _QUESTION_STATES:
        return True
    return any(result.get(key) for key in _QUESTION_KEYS)


# FA-N44 (slice 10): a response that carries a question delivers the modal
# that BELONGS to that question (below). Before slice 10 a modal-backed HARD
# STOP could not reach the client while it held the slot (every command was
# refused, and a refusal never drains).


def _attach_modal_for_the_carried_question(response: dict, world) -> None:
    """Deliver the popup that BELONGS to the question this response carries.

    FA-N44. Slice 6's rule — a response that asks the player something never
    carries a POPPED popup — exists because the client renders the first
    matching route and returns, so a second, unrelated popup riding the same
    response died unread. A popup bound to the SAME dialogue is not a second
    question: it is how that question is meant to be drawn.

    Without this, mounting the commitment paradox over the mail (so it can no
    longer be mis-answered) would have made its dedicated modal
    undeliverable: the paradox is a hard stop, every command while it stands
    is refused, and a refusal does not drain. The player would meet a crisis
    that has a purpose-built surface as a line of terminal text.

    Narrow by construction — only a queued popup whose `dialogue_id` equals
    the carried dialogue's is delivered, and only that entry is cleared.
    """
    dialogue = response.get("diplomatic_dialogue")
    if not isinstance(dialogue, dict):
        return
    dialogue_id = dialogue.get("dialogue_id")
    if dialogue_id is None:
        return
    queue = getattr(world, "_popup_queue", None)
    if queue is None:
        return
    from backend.models.cooldown_manager import PopupQueue
    for attr, response_key in PopupQueue.RESPONSE_KEYS.items():
        if response.get(response_key):
            continue
        payload = queue.get(attr)
        if not isinstance(payload, dict):
            continue
        if payload.get("dialogue_id") != dialogue_id:
            continue
        response[response_key] = payload
        queue.clear_type(attr)
        setattr(world, attr, None)
        return


def _displayed_threat(world) -> int:
    """The top bar's alarm (GE-1 E2): `coalition.displayed_threat`, guarded
    for the stub worlds some endpoint tests hand the builder."""
    try:
        from backend.game_logic.coalition import displayed_threat
        return int(displayed_threat(world))
    except Exception as exc:
        _errors.report(exc, "main._displayed_threat: import backend.game_logic.coalition")
        return int(getattr(world, 'threat_level', 0) or 0)


def _attach_terminal_ending(response: dict, world, record: dict) -> None:
    """The war is over, on EVERY road (review round: the Emperor killed on
    an answered interrupt, a typed interrupt answer, an objection road or a
    charge popup ended the war silently — no `game_over`, no ending, and the
    Final save never written, because only the main `/command` builder read
    the terminal ending). `ending` is set with setdefault so the end-turn
    road's own stamped payload wins; the Final save is written once. (The
    questions nobody can answer were cleared from the WORLD by the close —
    `game_end.clear_unanswerable` — before the envelope read it.)"""
    from backend.game_logic import game_end as _game_end
    response["game_over"] = True
    response["victory"] = world.victory
    response.setdefault("ending", _game_end.screen_payload(record))
    # A redemption the result staged BEFORE the stamp — the same command's
    # trust dock, then the death — rode the envelope's `extra` past the
    # world's clearing (verification round). The endpoint refuses it now.
    response.pop("redemption_event", None)
    if response.get("state") == "awaiting_redemption_choice":
        response.pop("state", None)
    from backend.save_manager import write_final_save
    write_final_save(world)


def _refusal_response(world, message: str = "", **extra) -> dict:
    """FA slice 6 (FA-N67): a refusal on an endpoint whose client callback
    reads no popup key. Built WITHOUT draining — keys present, queue
    untouched — so the popup rides the player's next ordinary /command."""
    response = build_base_response(
        world, success=False, message=message,
        include_popup_passthroughs=False, **extra)
    _fill_popup_keys_without_draining(response)
    return response


def _cancel_blocked_message(world) -> str:
    """FA-N62: name the stop that blocks the cancel, in the dialogue's own
    words rather than a Talleyrand line that misdescribed a settlement."""
    dialogue = getattr(world, "pending_diplomatic_dialogue", None) or {}
    kind = str(dialogue.get("type") or "a diplomatic matter").replace("_", " ")
    return (f"A decision is before you, Sire — {kind} awaits your answer. "
            f"Settle it before recalling orders.")


def _pending_notifications(world) -> list:
    """The notice rail as it stands NOW — the ONE reader every response
    and `GET /notifications` ships.

    Chunk 9 (Score Finish Step 7 slice 8): the counter-punch row carries a
    button (`dispatch.counter_punch_notice`), so it is re-derived on every
    read — a strike spent, a foe gone from reach, a corps that fortified
    or marched mid-turn changes the row before the player can press a
    stale button that would price the attack. The turn tick's CA9-N17
    reconciliation reads only the flag, once a turn."""
    try:
        from backend.game_logic.dispatch import restate_counter_punch_notices
        restate_counter_punch_notices(world)
    except Exception as exc:  # pragma: no cover - the rail is display
        _errors.report(exc, "main._pending_notifications: import backend.game_logic.dispatch")
    return [_notification_for_wire(n) for n in world.notifications.get_pending()]


def _notification_for_wire(notification):
    """S14E-X170 (Golden Rule 2): a notice's `details` is metadata the rail
    reads by name (`action_command`, `review_target`, `icon` ...) - none a
    float - but a producer that merges its working data into it (the Balance
    of Europe beat's `share`, 0.37, beside the `share_pct` it already carries)
    put a float on the wire. The wire copy drops the floats; the stored notice
    keeps them (the campaign log and the dispatch read the same data)."""
    details = notification.get("details") if isinstance(notification, dict) else None
    if not isinstance(details, dict):
        return notification
    clean = _without_floats(details)
    if clean == details:
        return notification
    out = dict(notification)
    out["details"] = clean
    return out


def _gold_projected_net(world):
    """DDB-13: the player's projected net for the coming turn, or None."""
    try:
        from backend.game_logic.ledger import chest_forecast
        return int(chest_forecast(world, world.player_nation)["net"])
    except Exception as exc:
        _errors.report(exc, "main._gold_projected_net: chest_forecast")
        return None


def _end_turn_army_warning(world):
    """S14E-7: the end-turn gate's army line — spent corps with a known army
    beside them (`dispatch.end_turn_army_warning`), or None."""
    try:
        from backend.game_logic.dispatch import end_turn_army_warning
        return end_turn_army_warning(world, world.player_nation)
    except Exception as exc:
        _errors.report(exc, "main._end_turn_army_warning: dispatch.end_turn_army_warning")
        return None


def _desk(world, envelope=None):
    """Row IC: the desk's three lines — THE PEACE, THE WAR, TO DECIDE
    (`today.desk`), or None when it is not shown or cannot be built. `envelope`
    is the reply being built: the desk reads the wars and the treasury's
    forecast it already holds instead of working them out a second time."""
    try:
        from backend.game_logic import today as _today
        envelope = envelope if isinstance(envelope, dict) else {}
        have = ({"gold_projected_net": envelope["gold_projected_net"]}
                if "gold_projected_net" in envelope else None)
        return _today.desk(world, envelope.get("active_wars"), have)
    except Exception as exc:
        _errors.report(exc, "main._desk: today.desk")
        return None


def _include_turn_marks(response: dict, world) -> None:
    """Row FUN, Session FUN-4: the marks the map draws until the next End Turn
    (`turn_marks.marks` — the turn's battles, provinces and courts, and the
    envoys waiting). The key rides only while there is a mark (absent = none:
    a board with nothing to mark carries the envelope it always did); the
    client reads its absence beside `desk` as "no marks"."""
    try:
        from backend.game_logic import turn_marks as _turn_marks
        rows = _turn_marks.marks(world) if world is not None else []
    except Exception as exc:
        _errors.report(exc, "main._include_turn_marks: turn_marks.marks")
        rows = []
    if rows:
        response["turn_marks"] = rows


def _include_coming(response: dict, world) -> None:
    """Row FUN, Session FUN-4: the strip of what is coming (`coming.rows` —
    each clock read from the function the game ends it by, each row tagged
    with its system: the client hides a sleeping system's rows, `wake`). The
    key rides only while a clock runs (absent = none); the client reads its
    absence beside `desk` as "nothing coming"."""
    try:
        from backend.game_logic import coming as _coming
        rows = _coming.rows(world) if world is not None else []
    except Exception as exc:
        _errors.report(exc, "main._include_coming: coming.rows")
        rows = []
    if rows:
        response["coming"] = rows


def _include_wake(response: dict, world) -> None:
    """Row FUN, Session FUN-4: the systems that sleep, with the chips, rail
    notices and strip rows the client hides for them (`wake.payload`). Rides
    only while one with a surface sleeps (absent = nothing hidden)."""
    try:
        from backend.game_logic import wake as _wake
        value = _wake.payload(world) if world is not None else None
    except Exception as exc:
        _errors.report(exc, "main._include_wake: wake.payload")
        value = None
    if value:
        response["wake"] = value


def _settle_goals(world) -> list:
    """Row FUN, Session FUN-3: the goal ladder settled at the reply seam
    (`goal_ladder.settle`, where="reply") — the goals this order met, each a
    row of strings for the client's GOAL MET box. [] on a world with no
    ladder, or when nothing was met. Never raises into a reply."""
    try:
        from backend.game_logic import goal_ladder as _goal_ladder
        rows = _goal_ladder.settle(world, _goal_ladder.WHERE_REPLY) if world is not None else []
        for row in rows:
            row["line"] = _goal_ladder.met_line(row)
        return rows
    except Exception as exc:
        _errors.report(exc, "main._settle_goals: goal_ladder.settle")
        return []


def _learned_for_wire(world) -> dict:
    """Row IC, Session 4b: `learned.payload(world)` for the envelope, each
    marshal row carrying his nature (`display_names.nature_of`). {} when
    nothing was learned. Never raises into a reply."""
    try:
        from backend.game_logic import learned as _learned
        from backend.display_names import nature_of as _nature_of
        shown = _learned.payload(world)
        for name, row in (shown.get("marshals") or {}).items():
            row.update(_nature_of(world.get_marshal(name), world))
        return shown
    except Exception as exc:
        from backend.errors import report
        report(exc, "main._learned_for_wire")
        return {}


def _nature_beside_personality(world, response: dict) -> None:
    """Row IC, Session 4b (IC-15): an objection names its marshal's NATURE —
    the one table, `display_names.NATURE_WORDS` — beside the raw personality
    it carries (top level for a tactical objection, `objection` for a strategic
    one; every objection path reaches the wire through here). A copy is written
    only where a personality rides; nothing else changes."""
    try:
        from backend.display_names import nature_of as _nature_of
        for holder in (response, response.get("objection")):
            if not isinstance(holder, dict) or not holder.get("personality") or holder.get("nature"):
                continue
            name = holder.get("marshal") or response.get("marshal")
            marshal = world.get_marshal(str(name)) if isinstance(name, str) and name else None
            holder.update(_nature_of(marshal if marshal is not None
                                     else {"personality": holder.get("personality")}, world))
    except Exception as exc:
        from backend.errors import report
        report(exc, "main._nature_beside_personality")


def _named_armies(world):
    """Row IC, directives: the armies the player has named, as the client
    draws their chips (`armies.payload`) — [] when none (nothing is read on a
    board with no army)."""
    if not getattr(world, "armies", None):
        return []
    try:
        from backend.game_logic import armies as _armies_mod
        return _armies_mod.payload(world)
    except Exception as exc:
        _errors.report(exc, "main._named_armies: armies.payload")
        return []


def _end_turn_peril_warning(world):
    """S14E-X31: the end-turn gate's second clause - a corps sharing its
    province with an enemy force at `PERIL_RATIO` times its strength or more
    (`dispatch.end_turn_peril_warning`), or None."""
    try:
        from backend.game_logic.dispatch import end_turn_peril_warning
        return end_turn_peril_warning(world, world.player_nation)
    except Exception as exc:
        _errors.report(exc, "main._end_turn_peril_warning: dispatch.end_turn_peril_warning")
        return None


def build_base_response(world, success: bool = True, message: str = "",
                        events: list = None,
                        include_popup_passthroughs: bool = True,
                        queue_informational_notices: bool = True,
                        include_notifications: bool = True,
                        drain_draft_notices: bool = True,
                        **extra) -> dict:
    """Standard response builder. ALL POST endpoints must use this.

    Structurally guarantees:
    - Standard gameplay envelope (impossible to forget)
    - Diplomatic top-bar fields (always present, never stale)
    - War-status payload (`active_wars`) in every gameplay response
    - Game state summary (always present)
    - Optional popup passthroughs / notice queuing / notification draining
      for endpoints that need to defer those surfaces temporarily

    Endpoint-specific fields passed as **extra.
    """
    from backend.game_logic import standing as _standing
    from backend.game_logic.envoy_digest import build_envoy_digest
    from backend.game_logic.war_status import build_active_wars

    # GE-1 review round: the war is closed at ONE seam every POST passes
    # through — before the envelope reads the world, so the envelope sees
    # the closed campaign (summary finished, no question standing).
    from backend.game_logic import game_end as _ge_close
    _terminal_record = _ge_close.close_campaign(world)
    # Row FUN, Session FUN-3: the goal ladder settled at the same seam — a
    # goal the order just met is paid BEFORE the envelope reads the world (the
    # chest, the authority chip and the desk's NEXT GOAL all show it), and is
    # told in this reply (`goals_met`, rides only when one was met).
    _goals_met = _settle_goals(world)

    # S14E-5: a court the player's own capture just left without a province —
    # "Hanover has no province left — the war is over, Sire." — rides the
    # reply of the command that did it (read, then cleared: Golden Rule 4).
    _receipts = list(getattr(world, "_elimination_receipts", None) or [])
    if _receipts:
        world._elimination_receipts = []
        message = "\n".join([m for m in [str(message or "")] if m] + _receipts)

    response = {
        "success": success,
        "message": message,
        "events": events if events is not None else [],
        "game_state": world.get_filtered_game_state_summary(),
        "action_summary": world.get_action_summary(),
        "active_wars": build_active_wars(world),
        # AU-1 (AUTHORITY_CURRENCY_SPEC.md §5.6): the lord's authority — the
        # chip's ONE key: {value, label, grip, presence, moves[≤5]}, ints.
        "authority": _standing.payload(world, world.player_nation),
        # Row PW part 3: whether the last order can be taken back — on every
        # reply, so the button never offers an order that now stands.
        "undo": _take_back.offer(world),
        # Diplomatic top-bar fields — present in EVERY gameplay response
        "diplomatic_points": int(getattr(world, 'diplomatic_points', 0)),
        "max_diplomatic_points": _dp_ceiling(world),
        "talleyrand_state": _get_talleyrand_state_label(world),
        "talleyrand_mission_summary": _get_talleyrand_mission_summary(world),
        "threat_level": _displayed_threat(world),
        "coalition_brewing": _player_coalition_brewing(world) is not None,
        "coalition_brewing_turns": int(
            _player_coalition_brewing(world).get("turns_remaining", 0)
        ) if _player_coalition_brewing(world) else None,
        # Session 2 follow-up: Single source of truth for mailbox badge
        "pending_envoy_count": int(world.dialogue_manager.get_mailbox_count()),
        # S14E-18 (S14f part 2): the Cabinet's letter lock, said once — the
        # wizard refuses a new act while an offer stands (`dialogue_pending`'s
        # offers arm), and the Cabinet button says so before it is clicked.
        "cabinet_locked": bool(world.dialogue_manager.has_current_turn_offers()),
        # S14E-X92: the turn a standing call to arms keeps it shut to (0 = it
        # lifts when the turn ends) - the tooltip's sentence names it.
        "cabinet_locked_until": _cabinet_locked_until(world),
        # S14G-6 (Pre-Deploy S14h part 1): WHOSE letters shut it - the printed
        # court names, so the Cabinet button's face and tooltip, the Envoys
        # badge and the wizard's notice can say who stands in the way. Only a
        # great court's letter, an ultimatum or a war decision locks (S14G-D3).
        "cabinet_locked_by": _cabinet_locked_by(world),
        # Aug 30, 2026 review: the badge counts every letter in the book;
        # the end-turn LAPSE warning must count only the ones that lapse.
        # A persistent settlement offer survives the turn by design, so
        # including it made the warning claim a loss that could not happen
        # — and, when it was the only item, a warning nothing could clear.
        "pending_lapsing_count": int(world.dialogue_manager.get_lapsing_count(int(world.current_turn))),
        "pending_free_letter_count": _free_letter_count(world),   # FUN-4: the free ones among them
        # IQ-7 review R8(d): the priced petitions among them.
        "pending_lapsing_petitions": _pending_lapsing_petitions(world),
        "pending_lapsing_moments": _pending_lapsing_moments(world),   # S14C-X26
        "pending_marshal_decisions": _pending_marshal_decisions(world),
        "pending_battle_days": _pending_battle_days(world),   # BA-3: the end-turn gate's days
        "open_battle_days": _open_battle_days(world),         # BA3-X18: the days still open, by enemy
        # IGR-F: the letter-book. Derived fresh from the dialogue manager on
        # every response so it can never go stale against the queue it
        # describes; None when no small court is waiting. It rides the base
        # envelope (not the popup queue) deliberately — a queue slot would
        # cost the 11-key pin AND a new arbitration against
        # incoming_proposal / incoming_settlement_offer, which is the exact
        # "two things in one slot, one gets swallowed" shape this review has
        # already logged twice.
        "envoy_digest": build_envoy_digest(world),
        # PC15-10 B1: the antechamber — a marshal whose AUDIENCE-tier
        # petition waits (no modal); the client badges the Generals button.
        "marshal_audience": _marshal_audience(world),
        # DDB-13 (Pre-Deploy S13b part 2): the Gold counter carries next
        # turn's projected net ("432 (−486 next turn)") and the end-turn
        # gate warns when the treasury will go negative — the ledger's own
        # forecast (`ledger.chest_forecast`, the LAWS tab's and the banner's).
        "gold_projected_net": _gold_projected_net(world),
        # S14E-7: the same gate's army item — the spent corps and the known
        # army beside them, as ONE sentence (a string, or null), so the
        # client's one end-turn gate can ask it at the click.
        "end_turn_army_warning": _end_turn_army_warning(world),
        # S14E-X31: the same gate's second clause - IN PERIL at the click,
        # on the same once-per-End-Turn latch (a string, or null).
        "end_turn_peril_warning": _end_turn_peril_warning(world),
    }
    # Row IC (the desk, November 19, 2026): THE PEACE, THE WAR, TO DECIDE — one
    # key on every reply, built from the wars this envelope already holds (a
    # pure read; null with the seam down).
    response["desk"] = _desk(world, response)
    _include_turn_marks(response, world)   # row FUN, FUN-4: the turn told on the map
    _include_coming(response, world)       # row FUN, FUN-4: the strip of what is coming
    _include_wake(response, world)         # row FUN, FUN-4: what the client hides while it sleeps
    if _goals_met:
        response["goals_met"] = _goals_met
    # Row IC, directives: the player's named armies, for the chips beside the
    # marshals' — the key rides only while an army exists (absent = none), so
    # a board that never formed one carries the envelope it always did.
    _armies = _named_armies(world)
    if _armies:
        response["armies"] = _armies
    # Row IC, Session 4b (IC4-D2): what France has learned of the enemy's
    # written orders, each with its age and how it was learned — rides only
    # while something was learned (absent = nothing), so a board that never
    # sent a spy or took orders carries the envelope it always did.
    _learned_rows = _learned_for_wire(world)
    if _learned_rows:
        response["learned"] = _learned_rows
    response.update(extra)
    _nature_beside_personality(world, response)
    # AU-1 (AUTHORITY_CURRENCY_SPEC.md §5.6): a line of authority crossed by ANY
    # write since the last response rides this one (the tracker's queue, read
    # then cleared — Golden Rule 4); an executor result that carries its own
    # (the objection paths) is not overwritten.
    if "authority_event" not in response:
        _crossing = _standing.pop_event(world)
        if _crossing is not None:
            response["authority_event"] = _crossing
    # S14d (docs/TABLE_LESSON_SPEC.md §3): every dialogue-borne payload leaves
    # the envelope with its first-open line on a COPY — the one chokepoint for
    # the executor's forwarded results (`_build_result_response` forwards every
    # key); the stored dialogue never gains the key.
    _wire_result_dialogues(world, response)
    # S14E-X161 (Golden Rule 2): the objection payload, float-free, on a copy.
    _wire_objection(response)
    # S14E-X172: and the turn's events (the tactical events are cleaned where
    # they are attached, `_include_command_tactical_events`).
    if isinstance(response.get("events"), (list, tuple)):
        response["events"] = _events_for_wire(response["events"])
    if _terminal_record is not None:
        _attach_terminal_ending(response, world, _terminal_record)
    # FA-39: the player's parse provenance, display-only (GR6). Sited HERE
    # and not in `_build_result_response`, because `/command` has three
    # response roads and the two early ones (`status`, and the refusal arms)
    # build straight through this function — a stamp on the executor road
    # alone left the digest unable to say who parsed a `status`. Outside a
    # `/command` request the contextvar is unset and this is a no-op.
    # CONSUMED, not merely read: the stamp marks exactly one response and is
    # cleared as it is spent. Measured across five `/command` roads
    # (`status`, an order, `economy`, a scout, `end turn`), this function is
    # called exactly once per request, so consuming here cannot lose the
    # stamp — and it means a DIRECT in-process `execute_command` call, which
    # runs in the caller's own context rather than a fresh per-request one,
    # cannot leave the stamp behind to mark somebody else's response.
    _provenance = _PARSE_PROVENANCE.get()
    if _provenance:
        _PARSE_PROVENANCE.set(None)
        response.setdefault("parse_mode", _provenance[0])
        # S14E-X100 (Golden Rule 2): a whole percent (62), not the parser's
        # 0..1 float - the digest divides it back for its "0.62" mark.
        _conf = _provenance[1]
        response.setdefault("parse_confidence", (
            int(round(float(_conf) * 100))
            if isinstance(_conf, (int, float)) and not isinstance(_conf, bool) else None))
    # C1 (the release build): a live parse that FAILED is said once per
    # session, quietly — the offline parser read the order — and its kind
    # feeds the Settings status line ("Key rejected").
    _notice = _live_parser_outcome_notice()
    if _notice:
        response.setdefault("parser_notice", _notice)
    # FA-49: what each button on an interrupt popup COSTS. Stamped on a
    # SHALLOW COPY, not on `marshal.pending_interrupt` itself — the stored
    # dict is handed out by reference from a dozen sites and is serialized
    # into the save, and a display figure has no business in either. This
    # way there is no new save key, no migration, and a pre-fix save renders
    # with the costs the moment it is loaded, because they are derived.
    _interrupt = response.get("pending_interrupt")
    if isinstance(_interrupt, dict):
        from backend.commands.strategic import interrupt_option_costs
        # FA-S16-D1: `world` so a sovereign, who cannot be charged, is never
        # quoted a price.
        _costs = interrupt_option_costs(_interrupt, world)
        if _costs:
            response["pending_interrupt"] = dict(_interrupt,
                                                 option_costs=_costs)
    # NA-6 §11.10-3: the identity override map rides EVERY response so the
    # Godot R7 chokepoints can resolve a formed nation's new name and flag
    # without N payload builders each adopting a helper. Set AFTER
    # `update(extra)` — `_build_result_response` forwards every executor
    # result key into **extra and could otherwise clobber it.
    _attach_nation_identity_overrides(response, world)
    if include_popup_passthroughs:
        _include_popup_passthroughs(response, world)
    if queue_informational_notices:
        _queue_informational_diplomacy_notices(response, world)
    # FA slice 6 (FA-99): `/load` builds through here and the world-swap
    # handler never renders the notices — kept queued for the first command.
    notice_drain = getattr(world, "drain_settlement_draft_notices", None)
    if drain_draft_notices and callable(notice_drain):
        draft_notices = notice_drain()
        if draft_notices:
            response["settlement_draft_notices"] = draft_notices
    # Notifications — persistent alerts for Godot notification bar.
    # Aug 23, 2026: the `has_pending()` guard meant that when the LAST row
    # cleared, the key was omitted entirely — and `main.gd` renders on
    # `if response.has("notifications")`, so the rail was never told to empty
    # and kept a ghost row on screen. Retiring a notification has to be
    # something the client can be told about, so an empty rail ships `[]`.
    if include_notifications:
        response["notifications"] = _pending_notifications(world)
    # FA-89 (slice 17): the School's step, display-only and APPROXIMATE (a
    # floor on the overlay's own state), so an unattended run's digest can
    # say which beat the lesson had reached. None off the tutorial scenario,
    # and then the key is omitted rather than shipped as null.
    from backend.game_logic.tutorial_state import tutorial_step_for
    _school = tutorial_step_for(world)
    if _school:
        response["tutorial_step"] = _school
    # CR-7-9: a relayed tail this request let go is SAID, never dropped mute
    # (set at the /command pop or at the turn boundary; read once, here).
    _let_go = getattr(world, "_relay_let_go", None)
    if _let_go:
        world._relay_let_go = None
        from backend.commands import relay as _relay_mod
        _line = _relay_mod.let_go_line(_let_go)
        _msg = str(response.get("message") or "").rstrip()
        response["message"] = f"{_msg}\n\n{_line}" if _msg else _line
        response["relay_let_go"] = _let_go.get("tail")
    # DD-0 S3: the parse trace is closed on the ONE seam every /command
    # reply passes through (a no-op when no trace is open).
    _close_parse_trace(world, response)
    return response


# FA-39: display-only provenance for the PLAYER's own parse of this request.
#
# `ParseResult` has carried `mode` and `confidence` since CR-3 and `/command`
# surfaced neither, so no digest and no transcript could say whether the model
# was consulted. Nine archived runs used the live parser and issued 334
# commands between them; not one records how many the model actually parsed.
#
# A contextvar because `/command` has a dozen exit points and the value must
# reach all of them without threading a parameter through each. GR6: nothing
# mechanical reads these keys, they enter no save, and they carry no world
# state, so there is nothing for the fog filter to scope.
_PARSE_PROVENANCE = contextvars.ContextVar("parse_provenance", default=None)

# DD-0 S3 (October 10, 2026): the parse trace — the same contextvar shape,
# opened at `/command`'s door, consumed once here. `_close_parse_trace`
# appends the reply row (the ONE terminal row every road ends on), keeps
# the last trace on the world for the typed `why`, and puts the rows on
# the wire only when the request asked (`trace: true`) or the environment
# did (SOVEREIGN_PARSE_TRACE). GR6: display only.
from backend.ai import parse_trace as _ptrace  # noqa: E402

# The typed `why`: a bare ask for the last line's reading. Tight on purpose
# — "why is Prussia at war" and "why did the bills move" carry a subject
# and belong to the state desk.
_WHY_RX = re.compile(
    r"^\s*(?:why|why\?|why not\??|explain|explain that|explain yourself|"
    r"what did you (?:read|hear|understand)|how did you read that|"
    r"how was that read|what did that do)\s*[?.!]*\s*$", re.I)


def _close_parse_trace(world, response: dict) -> None:
    trace = _ptrace.close_trace()
    if trace is None:
        return
    _head = str(response.get("message") or "")
    _head = _head.strip().splitlines()[0][:120] if _head.strip() else ""
    _asked = bool(response.get("pending_objection") or response.get("clarification")
                  or response.get("pending_interrupt")
                  or response.get("type") in ("clarification", "objection")
                  or response.get("state") == "awaiting_clarification")
    _rule = ("asked" if _asked else "refused" if not response.get("success") else "done")
    _detail = {"message": _head}
    if response.get("refusal"):
        _detail["refusal"] = response.get("refusal")
    if response.get("kind"):
        _detail["kind"] = response.get("kind")
    trace.rows.append({"stage": "reply", "rule": _rule, "detail": _detail})
    if not trace.preserve_last:
        world._last_parse_trace = {"line": trace.line, "rows": list(trace.rows)}
        # SFR-H12 (SF-RR2): the last line's reply and the last ORDER's,
        # kept for "why did that fail" (the TYPED arm asked it of a
        # question's "the order would be refused"). Transient, display only,
        # never saved (the `_last_parse_trace` rule, GR6).
        # RR2-X2: "why did that fail" never records itself (asked twice, it
        # would explain its own answer).
        if trace.line and _ptrace.question_kind(trace.rows) != "why_failed":
            _full = str(response.get("message") or "").strip()
            _reply = {"line": trace.line.strip(), "rule": _rule,
                      "message": _full.split("\n\n")[0][:400],
                      "question": _ptrace.read_as_a_question(trace.rows),
                      "turn": int(getattr(world, "current_turn", 0) or 0)}
            world._last_reply = _reply
            if not _reply["question"]:
                world._last_order_reply = _reply
    if trace.wire:
        response["parse_trace"] = list(trace.rows)


def _build_result_response(result: dict, world, drain_popups: bool = True) -> dict:
    """Build a standard response from an executor result dict.

    Strips new_state (circular refs), adds base fields via build_base_response().
    Used for /command early returns and endpoints that forward executor results.

    drain_popups=False (IGR-X7): the capture-choice routes' client handler
    (main.gd's capture route) reads only the capture keys — a popup POPPED
    into this response dies unread, exactly the IGR-F letter-book shape.
    Keys stay present (filled without draining) so the response contract
    holds; the queued popup rides the player's next ordinary /command.
    """
    extra = {k: v for k, v in result.items() if k != "new_state"}
    # Sweep-5 P0 (live 500): an early-return result that already ran the enemy
    # phase (e.g. a capture choice raised DURING end-turn strategic processing)
    # carried `enemy_phase` RAW — its per-action `new_state` WorldStates hold
    # tuple-keyed caches that crash jsonable_encoder AFTER the turn advanced
    # (the player loses the whole turn's report to a naked 500), and the
    # unfiltered actions leak fog besides. Route it through the same cleaner
    # the main /command path uses.
    if "enemy_phase" in extra:
        cleaned_phase = _build_visible_enemy_phase(extra.pop("enemy_phase"), world)
        if cleaned_phase is not None:
            extra["enemy_phase"] = cleaned_phase
    # FA slice 6 (FA-30 / FA-N20): a result that asks the player something
    # is rendered by ONE route and the rest of the response is discarded —
    # a popped popup riding beside the question died unread (the one-shot
    # sabotage card, a petition, a proposal). The drain reads the question.
    if drain_popups and _result_carries_question(extra):
        drain_popups = False
    # PT-H1: the early-return paths reach the wire with `suggestion`
    # intact and no client reads it. Same seam, same treatment. Computed
    # BEFORE the pops, because it reads both keys.
    _message = _message_with_suggestion(extra)
    extra.pop("message", None)
    response = build_base_response(
        world,
        success=extra.pop("success", False),
        message=_message,
        events=extra.pop("events", []),
        include_popup_passthroughs=drain_popups,
        **extra
    )
    if not drain_popups:
        _fill_popup_keys_without_draining(response)
        # FA-N44: the drain was suppressed because this response asks the
        # player something — but a popup bound to THAT SAME dialogue is how
        # the question is drawn, not a rival for the slot.
        _attach_modal_for_the_carried_question(response, world)
    # R1-8 (slice-9 review): a redemption riding an early-return result
    # carries its state too, as the main /command path stamps it.
    if response.get("redemption_event"):
        _redemption_for_the_wire(world, response["redemption_event"])
        if not response.get("state"):
            response["state"] = "awaiting_redemption_choice"
    return response


def _build_command_response(result: dict, world, feedback: dict | None = None) -> dict:
    """Build the main /command response from the shared base contract.

    /command still has one legitimate divergence from the default builder:
    when enemy_phase is present, choice-requiring popups are deferred so Godot
    can show the end-turn report first. Start from build_base_response() and
    layer only that specialized post-processing afterward.
    """
    # IQ-7 review pass 3 (R3-7): PF-1 / D2, on the TYPED road. Settlement
    # failure arms speak through `talleyrand_text` (in character) and
    # `error_display` (the humanized reason) and may omit `message`; the
    # button route has passed them through since PF-1, this builder never
    # did. Measured: `grant the claim` typed at Spain's ally petition with
    # the settlement table not open in authoring came back success=False,
    # message="Command executed" — a refusal wearing the success voice, its
    # stated reason ("The settlement table for this war is not open in
    # authoring, Sire…") discarded.
    _stated = (_message_with_suggestion(result)
               or str(result.get("talleyrand_text") or "")
               or str(result.get("error_display") or ""))
    response = build_base_response(
        world,
        success=result.get("success", False),
        message=_stated or "Command executed",
        events=result.get("events", []),
        include_popup_passthroughs=False,
        queue_informational_notices=False,
        include_notifications=False,
        action_info=result.get("action_info", {}),
        # Turn the enemy phase actually happened on (before advance_turn increments).
        turn_ended=int(result["turn_ended"]) if "turn_ended" in result else None,
    )
    if feedback:
        response["feedback"] = feedback
    # GE-1: an ending stamped mid-command (the Emperor killed in the
    # player's own attack) closes the war on THIS response — carried by
    # `build_base_response`'s terminal attach, the one seam every POST
    # passes through (review round), which also writes the Final save.
    # CX-7. The executor stamps `kind` on the refusals that mean *I could not
    # read that sentence* and this builder, which composes from named fields,
    # dropped it — so the player got a bare sentence with no structured
    # handle and the client had no way to tell an unreadable command from an
    # ordinary refusal. Display-only (GR6): nothing mechanical reads it.
    if result.get("kind") is not None:
        response["kind"] = result["kind"]
    return response


def _message_with_suggestion(result: dict) -> str:
    """PT-H1 — the executor's recovery hint finally reaches the player.

    43 `"suggestion":` literals across nine backend files build a
    concrete next step — "Try 'move to Rhineland' to get closer first",
    "Targets in range: Mack, Charles" — and there is NO consumer, on
    either side. `main.py` contains the word exactly once, in a comment;
    `main.gd` contains it zero times. On the main path it does not even
    reach the wire: `_copy_truthy_result_fields` reads a fixed allowlist
    that omits it, so the key is discarded at the API boundary. One of
    108 responses in the campaign contained the word at all.

    Appended to the MESSAGE rather than wired as a new field, because
    that covers all 43 producers at one seam and needs no client change —
    and because PT-H1 is PT-H2's root cause: the refusal that told the
    player "Range: 1, Distance: 2" and nothing else was carrying the
    working synonym the whole time.
    """
    message = str(result.get("message", "") or "")
    suggestion = str(result.get("suggestion", "") or "").strip()
    if not suggestion or suggestion in message:
        return message
    return f"{message}\n{suggestion}" if message else suggestion


_COMMAND_RESULT_SIMPLE_FIELDS = (
    "show_load_dialog",
    # Row FUN, FUN-B2: the card of a key battle that waits for the player
    # (`battle_hand`), and the flag of an order refused because one waits.
    "battle_hand",
    "battle_waits",
    # Row FUN, FUN-B4: the battles of the turn he fought by hand (every one, so
    # none is shown twice) and the one his last word decided (played on to its
    # end in the open battle window before the turn's report)
    "hand_battles",
    "battle_hand_done",
    "hand_mismatch",
    # SF-CMD-1 W3 (Oct 3, 2026): "reward Lannes" — the client opens his
    # Reward dialog off this key.
    "open_reward_for",
    # CR-7-3: the relay keys ride the ordinary /command response (the early
    # returns carry them through `**extra`; this whitelist is the main path).
    # `relay_command` is absent — not null — on every kind but `ready`, which
    # is what makes the client's fill impossible on the other kinds.
    "dropped_sequel",
    "relay_kind",
    "relay_note",
    "relay_command",
    # CF-4 (Oct 17, 2026): a refusal's one-verb remedy, for the ↳ offer
    # slot (`backend/commands/remedy.py`). Absent — not null — on every
    # other reply.
    "remedy_command",
    # FA-9, slice 17 review round (L1-3): the walk-in-refused flag reaches the
    # wire, so the digest (and a pin) can tell "walked on and did not take".
    "capture_refused_recovering",
    # Row PW (November 18, 2026): a corps of ours that entered an enemy's
    # province and did not take it — why, and the order that would
    # (`backend/commands/ground.py`); the client offers it as a chip.
    "ground",
    "cavalry_terrain_message",
    "bombardment_advisory",
    "battle_report",
    # BD: the Battle Diorama tableau payload (display-only, fog-gated at
    # build time in battle_diorama.build_battle_diorama)
    "battle_diorama",
    # Row BA (BA-3): the day of battle as it stands after this order — the
    # purses, whose word it is, his reply, the chips (`battle_day.settle`).
    "battle_day",
    # NV-7: the same tableau for a §4.4 fleet action. Built at the
    # resolver, so a naval battle can never reach the player without its
    # picture (the BD §14.1 lesson).
    "naval_diorama",
    "reinforcement_messages",
    # SF-CL-1 "The forecast keeps its word" (October 3, 2026): the structured
    # muster block (W6-4 built it for the result; it never reached the wire —
    # the client renders the muster from `message`) and the resolver's massed
    # strength ride the response as display-only keys, so the playtest
    # driver's forecast ledger can set prediction beside commitment.
    "muster_preview",
    "massed_strength",
    "coordination_tutorial",
    "opening_attack_guidance",
    "mild_concerns",
    "morning_dispatch",
    # UI-5: the end turn's autosave receipt (the HUD's "saved" flash).
    "autosaved",
    "autosave_label",
    # G4F-21: failed mounts (e.g. opening a settlement on an archived war)
    # name their refusal code and recovery surface; the /command response
    # dropped them while /respond_to_diplomatic_dialogue passed them through.
    "error",
    "error_display",
    "recovery_route",
    # FA-16 review round: the free refusal's marker, so a headless driver
    # can tell "cornered — answer him" from any other refusal.
    "last_stand_pending",
    # GE-1: the end-turn road's ending keys (the early-return road forwards
    # every key already). `game_over`/`victory` were set by both end-turn
    # roads since 4C-5 and dropped HERE — so the playtest driver's own
    # game-over branch could never fire and a fall read as "blocked".
    "game_over",
    "victory",
    "ending",
    "endings_recorded",
    # Row IC, Session 4 (IC-13): the lines the marshals SAID in answer to this
    # order — `[{speaker, says}]` — drawn by the client with each man's
    # portrait and name (`voice_line.gd`). Display only.
    "voices",
    # Row IC, the directive: how an order to several corps went, row by row
    # (`group.rows`), so the client and a test can set what was shown beside
    # what was done.
    "group",
)


def _free_letter_count(world) -> int:
    """Row FUN, FUN-4: how many of `pending_lapsing_count`'s letters are FREE
    (open borders, a pact, a gift, an alliance — `envoys.lapsing_free_count`):
    the End Turn warning leaves them out. 0 with the seam down."""
    try:
        from backend.game_logic import envoys as _envoys
        return int(_envoys.lapsing_free_count(world))
    except Exception as exc:
        _errors.report(exc, "main._free_letter_count: envoys.lapsing_free_count")
        return 0


def _marshal_audience(world):
    """PC15-10 B1: who waits in the antechamber (an AUDIENCE-tier petition),
    for the top bar's badge — display only, None when nobody does."""
    try:
        from backend.game_logic.jealousy import audience_summary
        return audience_summary(world)
    except Exception as exc:
        _errors.report(exc, "main._marshal_audience: import backend.game_logic.jealousy")
        return None


def _open_battle_days(world) -> list:
    """Row BA (BA-3's review, BA3-X18): the enemy key of every day of battle
    still open and alive, on every response beside `pending_battle_days` —
    the client lets go of a day that is not in it (its chips in old log lines
    stayed lit after night fell unseen, and one pressed spent an action)."""
    from backend.game_logic import battle_day as _day
    try:
        return list(_day.living(world))
    except Exception as exc:
        _errors.report(exc, "main._open_battle_days: battle_day.living")
        return []


def _pending_battle_days(world) -> list:
    """Row BA (BA-3): the days of battle that await our word, beside
    `pending_marshal_decisions` on every response — ending the turn settles
    each by our silence (he spends what he has left; night falls), so the
    client's end-turn soft-stop names them as it names a last stand."""
    from backend.game_logic import battle_day as _day
    try:
        return list(_day.awaiting(world))
    except Exception as exc:
        _errors.report(exc, "main._pending_battle_days: battle_day.awaiting")
        return []


def _pending_marshal_decisions(world) -> list:
    """FA-16 review round (R1-F5): the cornered marshals whose last stand
    is unanswered, beside `pending_lapsing_count` on every response — the
    client's end-turn soft-stop reads it (FA-1 decides the question for
    him when the enemy phase begins)."""
    from backend.commands.strategic import pending_marshal_decisions
    try:
        return list(pending_marshal_decisions(world))
    except Exception as exc:
        _errors.report(exc, "main._pending_marshal_decisions: list / pending_marshal_decisions")
        return []


def _pending_lapsing_petitions(world) -> list:
    """IQ-7 review R8(d): the client PETITIONS that would lapse if the turn
    ended now, beside `pending_lapsing_count` on every response that
    carries it, each with its price — so the client's end-turn gate can name
    them ("1 petition will be REFUSED if you end the turn: Switzerland —
    −10 loyalty / −20 standing") instead of counting them among the free
    envoys. Derived from the live dialogue manager on every response, never
    cached (a value stamped at delivery goes stale after a mailbox answer,
    a save/load or the lapse itself). `refused` follows each row's own
    `penalised` verdict, so a free lapse says "lapse", never "REFUSED"."""
    from backend.game_logic import vassal as _vassal
    from backend.game_logic.mailbox_payloads import lapsing_petitions
    try:
        rows = lapsing_petitions(world, str(getattr(world, "player_nation", "France")))
    except Exception as exc:
        _errors.report(exc, "main._pending_lapsing_petitions: lapsing_petitions / str")
        return []
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        # `penalised` is the forecast's own verdict for THIS petition (a
        # moot or already-honoured one lapses free; an unanswered petition
        # is otherwise refused).
        refused = bool(row["penalised"]) if "penalised" in row else True
        out.append({
            "vassal": str(row.get("vassal") or ""),
            "court": str(row.get("court") or row.get("vassal") or ""),
            "price_line": str(row.get("price_line") or ""),
            "refused": refused,
        })
    return out


def _pending_lapsing_moments(world) -> list:
    """S14C-X26: the moment letters that would lapse if the turn ended now,
    beside `pending_lapsing_count`, each with what its lapse does (its
    decline, planned now) — the end-turn gate names them as it names a
    petition, never as a nameless envoy. Derived from the live dialogue
    manager on every response (`moments.lapse_gate_rows`)."""
    from backend.game_logic.moments import lapse_gate_rows
    try:
        return list(lapse_gate_rows(world))
    except Exception as exc:
        _errors.report(exc, "main._pending_lapsing_moments: lapse_gate_rows")
        return []


def _dialogue_pending_name(world) -> str:
    """S14E-X91: the dialogue that keeps the Cabinet shut, by its player-facing
    name (`display_names.dialogue_display_name`) - "the terms you are
    drafting", "a war purpose yet to be declared" - so the wizard's notice can
    say WHICH matter awaits an answer. "" when the lock is a letter (the
    offers arm is the envoy count's, which the notice names itself) or when
    nothing gates the wizard."""
    try:
        dm = world.dialogue_manager
        if not (dm.is_hard_stop() or dm.is_local_planning()):
            return ""
        from backend.display_names import dialogue_display_name
        return dialogue_display_name(str((dm.peek() or {}).get("type") or ""))
    except Exception as exc:
        _errors.report(exc, "main._dialogue_pending_name: dialogue_display_name")
        return ""


def _cabinet_locked_until(world) -> int:
    """S14E-X92: the turn the Cabinet's lock outlives "the turn ends".

    A routine letter lapses when the turn ends; an ally's call to arms stands
    to its answer-by turn (`call_to_arms.keeps_open`), so on its first turn the
    sentence "or the turn ends" is a turn early. Returns the latest answer-by
    turn of a standing call to arms while it is still ahead of the current turn,
    else 0 (the generic sentence is exact). Rides `cabinet_locked`."""
    try:
        dm = world.dialogue_manager
        if not dm.has_current_turn_offers():
            return 0
        from backend.game_logic import call_to_arms as _cta
        turn = int(getattr(world, "current_turn", 0) or 0)
        until = 0
        for item in [dm.peek()] + list(dm.iter_queue()):
            if (item and item.get("type", "") in dm.CURRENT_TURN_OFFER_TYPES
                    and _cta.is_call_to_arms(item)):
                until = max(until, int(_cta.answer_by_turn(_cta.call_terms_of(item))))
        return int(until) if until > turn else 0
    except Exception as exc:
        _errors.report(exc, "main._cabinet_locked_until: call_to_arms.answer_by_turn")
        return 0


def _cabinet_locked_by(world) -> list:
    """S14G-6 (Pre-Deploy S14h part 1, October 26, 2026): WHO shuts the
    Cabinet - the courts whose unanswered letters lock it
    (`DialogueManager.locking_letters`, the one predicate
    `letter_locks_cabinet`), by their printed form ("Austria", "the Ottoman
    Empire"; a formed nation by its current name), once each, active slot
    first. [] when nothing locks. Rides `cabinet_locked` beside
    `cabinet_locked_until`, so the Cabinet button, the Envoys badge and the
    wizard's notice can say whose letter stands in the way - the lock used to
    be said only as a sentence with no one in it."""
    # S14G-X26 (Pre-Deploy S14h part 1, October 26, 2026): the names are
    # `DialogueManager.locking_court_names` - the Vassals tab reads the same
    # method, so the wire and the ledger can never name different courts (this
    # body was its copy).
    try:
        return list(world.dialogue_manager.locking_court_names(world))
    except Exception as exc:
        _errors.report(exc, "main._cabinet_locked_by: locking_court_names")
        return []


def _copy_truthy_result_fields(
    response: dict, result: dict, field_names: tuple[str, ...]
) -> None:
    """Copy simple truthy executor fields into the API response."""
    for field_name in field_names:
        value = result.get(field_name)
        if value:
            response[field_name] = value


def _include_peace_ratification_summary(response: dict, result: dict) -> None:
    """Pass BPH-D ratification summaries through command response builders."""
    summary = result.get("peace_ratification_summary")
    proposal_result = response.get("proposal_result")
    if not summary and isinstance(proposal_result, dict):
        summary = proposal_result.get("peace_ratification_summary")
    if not summary:
        return

    response["peace_ratification_summary"] = summary
    if isinstance(proposal_result, dict):
        proposal_result["peace_ratification_summary"] = summary


def _include_command_bombardment_result(response: dict, result: dict) -> None:
    """Pass through bombardment payloads and keep the explicit action marker."""
    bombardment_result = result.get("bombardment_result")
    if bombardment_result:
        response["bombardment_result"] = bombardment_result
        response["action"] = "bombardment"


def _war_is_over(world) -> bool:
    """A TERMINAL ending is recorded (GE-1): no question can be answered."""
    from backend.game_logic.game_end import terminal_ending
    return world is not None and terminal_ending(world) is not None


def _redemption_for_the_wire(world, event):
    """Row IC, Session 2b: the audience's arm "a task to prove himself" carries
    HIS proposal, read from the board — so it is read AGAIN each time the
    question goes to the player (the rente arm is re-priced at its read the
    same way; `standing_redemption`). The event is changed in place: it IS
    the world's standing question, and the answer is checked against the
    proposal it last showed (`trial.give`: what the window showed is what is
    given). Returns the event."""
    try:
        from backend.game_logic import trial as _trial
        return _trial.refresh(world, event)
    except Exception as exc:
        _errors.report(exc, "main._redemption_for_the_wire: trial.refresh")
        return event


def _marshal_trial_state(marshal):
    """Row IC, Session 2b: the task to prove himself a marshal is on, as the
    client reads it (`trial.payload`), or None."""
    from backend.game_logic import trial as _trial
    return _trial.payload(marshal)


def _include_command_redemption_event(response: dict, result: dict, world) -> None:
    """Surface redemption choice state and persist it for the follow-up endpoint."""
    redemption_event = result.get("redemption_event")
    # GE-1 verification round: runs AFTER `build_base_response` closed a
    # fallen campaign, so it must not write the question back — the
    # redemption endpoint refuses once the war is over.
    if redemption_event and _war_is_over(world):
        return
    if redemption_event:
        # R1-9 (slice-9 review): the question is minted before the rest of
        # the tick runs (a later battle of the tick can dock the same man
        # again), so the figure is re-quoted from the live marshal at delivery
        # — and, row IC Session 2b, so is his proposal.
        _getter = getattr(world, "get_marshal", None)
        _live = _getter(redemption_event.get("marshal", "")) if callable(_getter) else None
        if _live is not None and hasattr(_live, "trust"):
            redemption_event["trust"] = int(_live.trust.value)
        _redemption_for_the_wire(world, redemption_event)
        response["state"] = "awaiting_redemption_choice"
        response["redemption_event"] = redemption_event
        world.pending_redemption = redemption_event
        print(f"[ALERT] REDEMPTION TRIGGERED for {redemption_event['marshal']}")


def _move_chain_event(action: dict) -> dict | None:
    """The move event a chain hop is stitched by — None if not a pure,
    successful move with a from/to record (anything else is a barrier)."""
    if not action.get("success"):
        return None
    ai_action = action.get("ai_action") or {}
    if ai_action.get("action") != "move":
        return None
    for evt in action.get("events") or []:
        if (isinstance(evt, dict) and evt.get("type") == "move"
                and evt.get("from") and evt.get("to")):
            return evt
    return None


def _forced_march_entry(chain: list[dict], world) -> dict:
    """One entry for a marshal's whole chain: hop DESTINATIONS named (the
    set today's separate bullets already disclose), attrition summed, all
    hop events preserved (a capture-on-move keeps its conquest event, so
    the fall of each province still renders under the one march line).
    The origin is named only when the player's own intel there is FULL —
    it is the one name the per-hop bullets never disclosed."""
    hops = [_move_chain_event(a) for a in chain]
    stages = [h["to"] for h in hops]
    origin = hops[0]["from"]
    losses = sum(int(h.get("march_losses", 0) or 0) for h in hops)
    marshal_name = (chain[0].get("ai_action") or {}).get("marshal", "")

    merged = {k: v for k, v in chain[-1].items() if k != "events"}
    events = []
    for a in chain:
        events.extend(a.get("events") or [])
    merged["events"] = events
    merged["ai_action"] = {
        "marshal": marshal_name,
        "action": "forced_march",
        "target": stages[-1],
    }
    forced = {
        "stages": stages,
        "to": stages[-1],
        "hops": len(stages),
        "march_losses": losses,
    }
    route = list(stages)
    try:
        if world.get_region_intel(origin).visibility == FULL:
            forced["from"] = origin
            route = [origin] + route
    except Exception as exc:
        _errors.report(exc, "main._forced_march_entry: world.get_region_intel")
    merged["forced_march"] = forced
    loss_note = f", {losses:,} lost on the march" if losses > 0 else ""
    merged["message"] = (
        f"{marshal_name} drives a forced march — "
        f"{' → '.join(route)} ({len(stages)} stages{loss_note})"
    )
    return merged


# ════════════════════════════════════════════════════════════════════════
# PC-0 (quiet-France played campaign, Aug 3 2026): the pending-interrupt
# router is a keyword matcher that runs ABOVE the parser and returns before
# it, so none of PARSE-NEG's clause guards were reaching it. Two defects,
# both reproduced live:
#
#   1. Raw `in` matching had no word boundaries, and "flee" is a substring
#      of "fleet" — so EVERY naval order in the game answered a cornered
#      marshal's last stand as "attempt breakout". Typing
#      "set the fleet to raid commerce" with Massena cornered rolled the
#      escape at -10% and lost him ("raise a fleet" is a golden-corpus row).
#   2. No negation guard: `"attack" in cmd_lower` fires on every negated
#      form, and the attack branch is tested BEFORE the hold branch. So
#      PARSE-NEG's own headline sentence — "hold your position, do not
#      attack" — resolves to HOLD at the parser and to ATTACK here.
#
# The corpus eval calls `CommandParser.parse` directly and never traverses
# this router, which is why 514 green rows could not see either one.
#
# Extracted to a pure function so the mapping is one testable source.
# ════════════════════════════════════════════════════════════════════════
# Score Finish Step 5 (October 3, 2026 — found in passing, BUG_FIXES §Score
# Finish Step 5 SF5-X1 / SF5-X2): the typed interrupt route's two guards.
# A_QUESTION_NEVER_ANSWERS_AN_INTERRUPT   False = a question-shaped line that
#     names an option word answers the interrupt (it FOUGHT on "should we
#     attack?"), byte for byte.
# A_HARD_STOP_OUTRANKS_AN_INTERRUPT        False = the route runs ahead of a
#     standing hard stop (a refused answer destroyed the interrupt and the
#     standing order), byte for byte.
A_QUESTION_NEVER_ANSWERS_AN_INTERRUPT = True
A_HARD_STOP_OUTRANKS_AN_INTERRUPT = True
# SF5-RV9 (the Step 5 quick check): the SF5-X1 re-prompt drains no popup,
# carries the interrupt's option costs and keeps a relayed tail waiting.
# False = the first cut (built outside the response contract), byte for byte.
A_QUESTION_REPROMPT_CONSUMES_NOTHING = True

# The interrupt popup's own button labels (`interrupt_popup.gd`
# OPTION_LABELS — drift-pinned), so a restated question names the answers
# the player can see.
_INTERRUPT_OPTION_LABELS = {
    "attack": "Attack!",
    "attack_anyway": "Commit the Attack",
    "go_around": "Go Around",
    "hold_position": "Hold Position",
    "cancel_order": "Cancel Order",
    "investigate": "March to the Guns",
    "continue_order": "Continue as Ordered",
    "attack_again": "Attack Again",
    "follow": "Follow Ally",
    "hold_current": "Hold Current Position",
    "cancel_support": "Cancel Support",
    "fight_to_the_last": "Fight to the Last",
    "attempt_breakout": "Attempt a Breakout",
}


def _interrupt_question_reprompt(marshal, pending: dict) -> str:
    """SF5-X1: the interrupt's question, restated for a player who asked a
    question instead of answering it — nothing ordered, the answers named."""
    from backend.display_names import humanize_entity_name
    name = humanize_entity_name(getattr(marshal, "name", "") or "")
    labels = [_INTERRUPT_OPTION_LABELS.get(o, str(o).replace("_", " ").capitalize())
              for o in (pending.get("options") or [])]
    if len(labels) > 1:
        answers = ", ".join(labels[:-1]) + " or " + labels[-1]
    else:
        answers = labels[0] if labels else "an order"
    asked = str(pending.get("message") or "").strip()
    asked = f" {asked}" if asked else ""
    return (f"A question is not an answer, Sire — nothing was ordered.{asked} "
            f"{name} awaits your word: {answers}.")

_INTERRUPT_KEYWORDS = (
    # (option that must be offered, keywords, resolved choice preference)
    ("fight_to_the_last", ("fight", "last stand", "to the last", "die"),
     ("fight_to_the_last",)),
    ("attempt_breakout", ("breakout", "break out", "escape", "cut out", "flee"),
     ("attempt_breakout",)),
    (None, ("investigate", "march to", "guns", "attack", "charge", "join",
            "commit", "proceed"),
     ("investigate", "attack", "attack_anyway")),
    (None, ("continue", "ignore", "keep going", "carry on", "press on",
            "push on", "push through"),
     ("continue_order", "attack_anyway")),
    (None, ("hold", "stay", "stop", "wait", "halt"), ("hold_position",)),
    (None, ("go around", "reroute", "avoid"), ("go_around",)),
    (None, ("cancel", "abort", "belay"), ("cancel_order",)),
)


def _mentions_whole(text: str, keyword: str) -> bool:
    """Whole-word (or whole-phrase) containment. `flee` must not match
    `fleet`; `cut` must not match `executed`."""
    return re.search(r"(?<![a-z])" + re.escape(keyword) + r"(?![a-z])",
                     text) is not None


def _interrupt_choice_from_text(cmd_lower: str, options) -> Optional[str]:
    """Map a typed reply to one of a pending interrupt's `options`.

    Returns None when nothing matches, which lets the command fall through
    to the normal parse pipeline — where PARSE-NEG's guards apply and a
    genuinely negated order is refused rather than executed affirmatively.
    """
    from backend.ai.clause_guards import mentions_stand_down, strip_negated_clauses

    options = options or []

    # PARSE-NEG: read what SURVIVES the negation, exactly as the parser does.
    # "hold your position, do not attack" -> "hold your position" -> hold.
    # "do not attack" -> nothing survives -> no route, parser refuses.
    effective, _negated = strip_negated_clauses(cmd_lower)
    effective = effective.lower()

    # "stop attacking" / "attack no more" is a STAND-DOWN, never an assault.
    # Without this the attack branch (tested first) wins on the bare verb.
    if mentions_stand_down(effective):
        for candidate in ("cancel_order", "hold_position"):
            if candidate in options:
                return candidate
        return None

    for required, keywords, preferences in _INTERRUPT_KEYWORDS:
        if required is not None and required not in options:
            continue
        # "avoid" is a PARSE-NEG negation marker ("avoid attacking") AND the
        # affirmative label of this very option ("avoid them" = go around).
        # Answering an offered option is not negating an order, and both
        # readings land on go_around here, so this one branch reads the raw
        # text — otherwise the guard blanks the answer to the game's own
        # question and the reply falls through to the parser unanswered.
        haystack = cmd_lower if "go_around" in preferences else effective
        if not any(_mentions_whole(haystack, kw) for kw in keywords):
            continue
        for candidate in preferences:
            if candidate in options:
                return candidate
        return None
    return None


def _interrupt_addressed_other(command_text: str, m, pending: dict, world) -> bool:
    """The interrupt stage's own test of whether a typed line is NOT an answer
    to `m`'s pending interrupt: it names another marshal of ours, its leading
    address is not `m` (PC15-2 — whether or not that name still lives), or it
    addresses `m` but names ground the interrupt is not about (PC15-2(b)).
    WS-14: one function for stage 3 and for the read-back
    (`_interrupt_reading`), so the row and Enter say the same thing."""
    cmd_lower = command_text.strip().lower()
    known_marshal_names = [
        pm.name.lower() for pm in world.get_player_marshals()
    ]
    addressed_other = any(
        name in cmd_lower
        for name in known_marshal_names
        if name != m.name.lower()
    )
    if not addressed_other:
        from backend.ai.validation import _marshal_mentioned
        from backend.commands.parser import (
            _leading_addressed_token,
        )
        _addr_token = _leading_addressed_token(command_text)
        if _addr_token and not _marshal_mentioned(
                _addr_token, m.name):
            addressed_other = True
    if not addressed_other and _addressed_fresh_order_elsewhere(
            command_text, cmd_lower, pending, world):
        addressed_other = True
    return addressed_other


def _interrupt_reading(world, command_text: str) -> Optional[str]:
    """WS-14 (row IC, IC-8): what stage 3 (`_command_interrupt_answer`) would
    do with a typed line while a marshal's question waits — DETECTED, never
    answered: the read-back's row, or None when the line goes on to the
    ordinary road (it names another marshal, it is a fresh order elsewhere, it
    is a conditional order, or it answers nothing the question offers). The
    read-back said "A question stands — answer it first" of EVERY line, while
    Enter let an order to another marshal through. A standing hard stop is
    the caller's row (it outranks the interrupt — SF5-X2)."""
    from backend.display_names import humanize_entity_name
    if (A_HARD_STOP_OUTRANKS_AN_INTERRUPT
            and world.dialogue_manager.is_hard_stop()):
        return None
    for m in world.get_player_marshals():
        pending = getattr(m, "pending_interrupt", None)
        if not pending:
            continue
        if _interrupt_addressed_other(command_text, m, pending, world):
            continue
        options = pending.get("options", [])
        choice = _interrupt_choice_from_text(command_text.strip().lower(), options)
        if not choice:
            continue
        shown = humanize_entity_name(m.name)
        if A_QUESTION_NEVER_ANSWERS_AN_INTERRUPT:
            from backend.commands.dialogue_routing import line_asks_a_question
            if line_asks_a_question(
                    command_text, [{"action": o, "label": o} for o in options]):
                return f"{shown}’s question stands — a question is not an answer"
        if _line_is_a_contingency(command_text, world):
            continue
        return f"{shown}’s question stands — this line answers it"
    return None


def _line_is_a_contingency(command_text: str, world) -> bool:
    """CC-X21: True when the line carries a condition the clause guard does
    not blank — one it refuses, CR-7-5's hand-off, or D8's standing
    contingency ("if Mack advances, fall back to Bohemia"). Such a line is a
    conditional ORDER; the interrupt route never reads it as an answer."""
    from backend.ai.clause_guards import strip_condition_clauses_with_handoff
    friendly = [pm.name for pm in world.get_player_marshals()]
    verdict = strip_condition_clauses_with_handoff(
        command_text, friendly_names=friendly,
        roster_names=list(getattr(world, "marshals", {}) or {}))
    if verdict.refuse or verdict.handoff:
        return True
    # Row IC (IC-9): an exact order — a line carrying if-thens ("Ney, if
    # attacked, attack") — is a conditional order too, though its one-word
    # condition slips under the guard's floor.
    from backend.commands import if_thens as _if_thens
    return _if_thens.read(
        command_text, friendly,
        [m.name for m in world.marshals.values() if m.nation != world.player_nation],
        list(getattr(world, "regions", {}) or {})) is not None


def _addressed_fresh_order_elsewhere(command_text: str, cmd_lower: str,
                                     pending: dict, world) -> bool:
    """PC15-2(b): the typed line explicitly addresses the interrupt's OWN
    marshal but names ground the interrupt is not about — a fresh ORDER,
    not an answer.

    Live case: 'Davout, march to London' while Davout held a cannon_fire
    interrupt resolved as "investigate" and the order to London was eaten.
    An explicitly-addressed command naming a region or enemy outside the
    interrupt's own context (its location / enemy / blocked destination)
    falls through to the parser; the executor's override-cancel then clears
    an order-bound interrupt with the order it replaces (TUT-F4a).

    Un-addressed answers ("press on", "hold", "investigate the guns") keep
    the current keyword behaviour by construction — no leading address
    token, no fresh-order reading.
    """
    from backend.ai.llm_client import name_match_patterns, unique_name_tokens
    from backend.commands.parser import _leading_addressed_token

    if not _leading_addressed_token(command_text):
        return False

    # ── The interrupt's OWN ground ────────────────────────────────────────
    # NPC-20: this was a hand-kept three-key literal (location / enemy /
    # destination) while each builder names its ground independently —
    # cannon_fire stores `battle_location`, muster_confirm stores `target`,
    # last_stand stores only `enemy`. So `own_ground` was EMPTY for every
    # cannon-fire interrupt, and the guard read the marshal's own battle as
    # "somewhere else". Derived from the payload's own string values now, so
    # a new interrupt type inherits the right behaviour without editing this
    # seam again. Non-strings (requires_input, muster_preview) drop out;
    # membership below is exact equality, so a stray value like
    # enemy_nation="Austria" is inert.
    # `battle_location` is deliberately NOT ground. Review round, August 16
    # 2026: including it silently un-did PC15-2(b) for cannon_fire — with the
    # battle province in the set, an addressed "Ney, march to Swabia" during
    # a "cannon fire at Swabia" interrupt stopped reading as the MARCH the
    # player typed and was consumed as `investigate`, which launches an
    # AP-free, objection-free ATTACK. Naming the guns is ambiguous between
    # "yes, go" and "march there", and a line that says march must not become
    # an assault. The other builders' ground keys are unambiguous and stay.
    _NON_GROUND_KEYS = {
        "marshal", "interrupt", "interrupt_type", "message", "options",
        "command", "order_status", "action_taken", "battle_location",
    }
    own_ground = set()
    for _k, _v in (pending or {}).items():
        if _k in _NON_GROUND_KEYS or not isinstance(_v, str) or not _v:
            continue
        # Both registers of the own-ground name, for the same reason the
        # needles below carry both — otherwise fixing NPC-1 INVERTS it: the
        # needle would be "archduke charles" while own_ground held only
        # "archdukecharles", so an answer naming the interrupt's own enemy
        # would newly read as a fresh order.
        own_ground.update(name_match_patterns(_v))
    own_ground.discard("")

    for region_name in world.regions.keys():
        rl = region_name.lower()
        if rl in own_ground:
            continue
        if _mentions_whole(cmd_lower, rl):
            return True

    # ── Enemies named in the line ─────────────────────────────────────────
    # NPC-1: this loop used to match `em.name.lower()` — the internal scenario
    # KEY ("archdukecharles") — against text the player writes in the register
    # the game PRINTS ("Archduke Charles", via display_names.humanize_entity_name).
    # For every enemy whose two registers differ the guard answered "nothing
    # foreign named", and its False branch does not merely fail to help: it
    # routes the line into the pending interrupt as an ANSWER. Measured, at
    # the 1805 boot with Ney holding a stale contact_bad_odds about Mack:
    # "Ney, attack Archduke Charles" -> "Ney attacks MACK and wins", 21,974
    # Austrian casualties, Charles untouched — while "Ney, attack
    # ArchdukeCharles" refused honestly. The player was punished for copying
    # the game's own spelling.
    # The roster the player can NAME is wider than the roster that is
    # standing. Review round, August 16 2026 — the first cut of this fix
    # corrected the register and left the MEMBERSHIP premise alone, so the
    # P1 survived one step over: `destroy_marshal` removes the fallen from
    # `world.marshals`, so a player who had just read "Marshal Kutuzov's
    # corps has been DESTROYED" in his own dispatch and typed "Ney, attack
    # Kutuzov" was still routed into the interrupt — measured, **Mack
    # 52,000 -> 0, Austria's army annihilated by an order naming a dead
    # Russian.** Bench names in the authored `marshal_pool` (Bagration,
    # Wellesley) were invisible the same way. Any name the game has shown
    # the player must be heard here; the parser's own tombstone refusal
    # (PC15-4) then answers honestly instead of a battle happening.
    player_nation = world.player_nation
    enemy_names = [em.name for em in world.marshals.values()
                   if em.nation != player_nation]
    enemy_names += [n for n, rec in getattr(world, "fallen_marshals", {}).items()
                    if (rec or {}).get("nation") != player_nation]
    for _nation, _pool in (getattr(world, "marshal_pool", {}) or {}).items():
        if _nation == player_nation:
            continue
        for _entry in (_pool or []):
            _n = _entry.get("name") if isinstance(_entry, dict) else _entry
            if _n:
                enemy_names.append(str(_n))
    for name in enemy_names:
        for needle in name_match_patterns(name):
            if needle in own_ground:
                continue
            if _mentions_whole(cmd_lower, needle):
                return True
    # ...and by surname, the way people actually address a general. The
    # uniqueness gate is computed over the whole candidate SET (never per
    # name), which is the entire safety argument: "charles" and "john" each
    # identify exactly one Archduke and are admitted; "archduke" belongs to
    # both and is dropped, so a shared token can never silently pick one of
    # two real armies. Single source with the parser — llm_client.unique_name_tokens.
    for token, owner in unique_name_tokens(enemy_names).items():
        if token in own_ground or owner.lower() in own_ground:
            continue
        if _mentions_whole(cmd_lower, token):
            return True
    return False


def _addressed_lost_marshal_refusal(command_text: str, world):
    """PC15-4: an order addressed to a FALLEN or CAPTURED marshal refuses
    by name — never roster-nearest substitution.

    Live case: 'Ney, attack Archduke Charles' with Ney destroyed → the LLM
    parse failed validation ("Unknown marshal: Ney"), fell back to the
    fast parser's bare `attack`, and Soult's muster/battle ran. The roster
    of the dead IS knowable (world.fallen_marshals, PC15-1) — the address
    seam now reads it. Never-existed names keep the CR-2 unknown-name
    clarify; living names keep the normal path.

    Returns the refusal sentence, or None to proceed.
    """
    from backend.ai.validation import _marshal_mentioned
    from backend.commands.parser import _leading_addressed_token
    from backend.game_logic.formations import formed_display_name

    token = _leading_addressed_token(command_text)
    if not token:
        return None
    # A living player marshal owns the normal path — unless he is a
    # PRISONER: captured marshals stay on the roster at strength 0 by
    # design (W6-7), so an addressed order used to bind to a 0-strength
    # corps in a foreign capital and fail with a generic strength message.
    for m in world.get_player_marshals():
        if _marshal_mentioned(token, m.name):
            captor = getattr(m, "captured_by", "")
            if captor:
                return (f"{marshal_title(world, m.name, start=True)} is a prisoner of "
                        f"{formed_display_name(world, captor)}, Sire — no "
                        f"order can reach him until his release.")
            return None
    fallen = getattr(world, "fallen_marshals", None) or {}
    for name, tomb in fallen.items():
        if (tomb or {}).get("nation") != world.player_nation:
            continue
        if _marshal_mentioned(token, name):
            location = (tomb or {}).get("location") or "the field"
            if ((tomb or {}).get("cause") == "dismissed"):
                # FA-47: the tombstone carries the cause; a marshal the
                # player DISMISSED was being mourned as destroyed.
                line = (f"{marshal_title(world, name, start=True)} was relieved of command by your own "
                        f"order on turn {int((tomb or {}).get('turn') or 0)}; "
                        f"his name cannot lead the army again.")
            else:
                line = (f"{marshal_title(world, name, start=True)} is lost to us, Sire — his corps was "
                        f"destroyed at {location}. His name cannot lead the "
                        f"army again.")
            # PT-J4 discipline: the recovery path is named only when the
            # executor's own commission gate would grant it RIGHT NOW.
            try:
                from backend.game_logic.recruitment import (
                    first_affordable_commission,
                )
                bench = first_affordable_commission(
                    world, world.player_nation)
            except Exception as exc:
                _errors.report(exc, "main._addressed_lost_marshal_refusal: import backend.game_logic.recruitment")
                bench = None
            if bench is not None:
                line += (f" The Marshalate holds men yet — "
                         f"{bench.get('name', '?')} awaits a commission "
                         f"at {int(bench.get('cost', 0)):,}g.")
            return line
    return None


def _collapse_enemy_phase_composition(cleaned_phase: dict) -> dict:
    """PC-3/PC-7 composition collapse, plus CA8-15's empty-nation prune.

    Extracted from `_collapse_enemy_move_chains` by CA8-15 (creative audit,
    Aug 4 2026) so the prune is directly testable — the defect it fixes is
    invisible from the endpoint unless a nation's whole visible phase
    happens to collapse to nothing.
    """
    for nation_data in cleaned_phase.get("nations", {}).values():
        actions = nation_data.get("actions", [])

        def _verb(entry):
            return (entry.get("ai_action") or {}).get("action")

        def _who(entry):
            return (entry.get("ai_action") or {}).get("marshal")

        def _undone_fortify(index, actions=actions) -> int:
            """Index of the unfortify that cancels actions[index], else -1.
            Only the marshal's OWN next action counts — other marshals'
            entries interleave freely and break nothing."""
            name = _who(actions[index])
            if not name:
                return -1
            for ahead in range(index + 1, len(actions)):
                if _who(actions[ahead]) != name:
                    continue
                return ahead if _verb(actions[ahead]) == "unfortify" else -1
            return -1

        dropped, seen_waits, kept = set(), set(), []
        for index, action in enumerate(actions):
            if index in dropped:
                continue
            if _verb(action) == "wait":
                key = (_who(action), (action.get("message") or "").strip())
                if key in seen_waits:
                    continue
                seen_waits.add(key)
            if _verb(action) == "fortify":
                cancels = _undone_fortify(index)
                if cancels != -1:
                    dropped.add(cancels)
                    continue
            kept.append(action)
        nation_data["actions"] = kept

    # ────────────────────────────────────────────────────────────────────
    # CA8-15: PRUNE A NATION THIS PASS EMPTIED.
    #
    # The fog filter is innocent — `_filter_enemy_phase_by_visibility`'s
    # `if filtered_actions:` already drops nations that filter to nothing.
    # The collapse above runs AFTER it and had no such guard, and PC-3's
    # fortify->unfortify arm removes BOTH entries, so a nation whose whole
    # visible phase was one cancelled fortify kept its heading and lost its
    # body. Godot prints the header before it touches the list
    # (enemy_phase_dialog.gd:75-89), so a great power was announced by name
    # in the enemy phase and then said nothing — on the one screen whose
    # entire job is to report what Europe did.
    #
    # Self-inflicted by the composition slice, and fixed at the same layer.
    # ────────────────────────────────────────────────────────────────────
    nations = cleaned_phase.get("nations", {})
    for nation in [n for n, d in nations.items() if not d.get("actions")]:
        del nations[nation]
    return cleaned_phase


def battle_standing(world, nation) -> str:
    """SF7-X26: a nation's standing toward the player, for colouring a
    battle line — "player", "friend" (allied or bound by vassalage, either
    direction), "foe" (at war) or "neutral". Diplomacy has no fog, so this
    leaks nothing; it never changes what is shown, only its colour."""
    nation = str(nation or "")
    if not nation:
        return ""
    player = str(getattr(world, "player_nation", "") or "France")
    if nation == player:
        return "player"
    state = world.get_diplomatic_state(player, nation)
    if state == "WAR":
        return "foe"
    if state in ("ALLIANCE", "DEFENSIVE_ALLIANCE", "VASSAL"):
        return "friend"
    return "neutral"


def _stamp_battle_standing(cleaned_phase: dict, world) -> dict:
    """SF7-X26 (Score Finish Step 7, the frames): the dialog coloured a
    battle by "did France win", so Bavaria beating Mack read as a defeat and
    every retreat was red whoever retreated. Each event that names its sides'
    nations gains `attacker_alignment` / `defender_alignment`.

    COPIES, never stamps in place: the event dicts are the producer's own
    objects (the cleaned action is a shallow copy), and a stamp written into
    them would ride into whatever else holds them — the IGR-B trap, where a
    view-layer field baked itself into every save."""
    for nation_data in (cleaned_phase.get("nations") or {}).values():
        stamped_actions = []
        for action in nation_data.get("actions") or []:
            events = action.get("events") if isinstance(action, dict) else None
            if not isinstance(events, list):
                stamped_actions.append(action)
                continue
            stamped_events = []
            for event in events:
                if isinstance(event, dict) and (event.get("attacker_nation")
                                                or event.get("defender_nation")
                                                or event.get("captured_from")):
                    event = dict(event)
                    for role in ("attacker", "defender"):
                        side = event.get(f"{role}_nation")
                        if side:
                            event[f"{role}_alignment"] = battle_standing(world, side)
                    # DDB-56 (Pre-Deploy S13b part 4): a capture says whose
                    # province it took, as a battle says its sides — an
                    # ally's province lost read in the good-news green.
                    if event.get("captured_from"):
                        event["captured_from_alignment"] = battle_standing(
                            world, event.get("captured_from"))
                stamped_events.append(event)
            action = dict(action)
            action["events"] = stamped_events
            stamped_actions.append(action)
        nation_data["actions"] = stamped_actions
    return cleaned_phase


def _collapse_enemy_move_chains(cleaned_phase: dict, world) -> dict:
    """PT-D4 (Aug-1 played-world re-measure): a corps legally chains 3-4
    moves per enemy phase (symmetric AP), but 3-4 separate "moves to X"
    bullets read as teleportation — the loudest contributor to the
    addendum's "enemy phase as theater: 5.5". Chains of 3+ hops render as
    ONE forced-march line. Presentation only: runs AFTER the fog filter,
    merges only entries that survived it, and never touches the moves
    themselves. A marshal's own non-move action (or a hop discontinuity)
    breaks his chain; other marshals' interleaved entries do not.
    """
    for nation, nation_data in cleaned_phase.get("nations", {}).items():
        actions = nation_data.get("actions", [])
        if len(actions) < 3:
            continue

        # Per-marshal open segments: name -> list of action indices.
        segments: dict[str, list[int]] = {}
        closed: list[list[int]] = []

        def _flush(name: str):
            seg = segments.pop(name, None)
            if seg and len(seg) >= 3:
                closed.append(seg)

        for idx, action in enumerate(actions):
            ai_action = action.get("ai_action") or {}
            name = ai_action.get("marshal", "")
            if not name:
                continue
            evt = _move_chain_event(action)
            if evt is None:
                _flush(name)
                continue
            seg = segments.get(name)
            if seg:
                prev_evt = _move_chain_event(actions[seg[-1]])
                if prev_evt and prev_evt.get("to") == evt.get("from"):
                    seg.append(idx)
                    continue
                _flush(name)
            segments[name] = [idx]
        for name in list(segments):
            _flush(name)

        if not closed:
            continue

        replace_at = {seg[-1]: seg for seg in closed}
        drop = {i for seg in closed for i in seg[:-1]}
        rebuilt = []
        for idx, action in enumerate(actions):
            if idx in drop:
                continue
            if idx in replace_at:
                chain = [actions[i] for i in replace_at[idx]]
                rebuilt.append(_forced_march_entry(chain, world))
            else:
                rebuilt.append(action)
        nation_data["actions"] = rebuilt
        nation_data["action_count"] = len(rebuilt)

    # Keep the fog filter's invariants: totals and summary reflect the
    # ── PC-2: drop a marshal's REPEATED no-op within one phase ──────────
    # `wait` costs 0 AP, so the AI loop re-selects the same marshal and
    # `_evaluate_marshal` — being stateless about "I already waited" —
    # returns the identical dict. The only brake is a `_consecutive_waits
    # >= 2` latch, whose own comment reads "2 waits = nothing useful to do":
    # the design REQUIRES a second wasted no-op to detect idleness, and that
    # second no-op is appended to the results and shipped. Measured: 30
    # verbatim duplicate lines across 41 phases, 23 of them one Bavarian
    # marshal holding position (he is authored `literal`, and P8's literal
    # arm is one of five `wait` producers with no `None` sibling).
    #
    # Fixed at the VIEW layer beside PT-D4's move-chain collapse, by the same
    # precedent and for the same reason: the producer's `action_count` and
    # `max_total_actions` break are computed before the append, so pruning
    # inside the loop would desynchronise the budget and reach BASELINE_SERIES.
    # Here nothing but the rendering changes, and it covers all five
    # producers rather than the one that happened to be loudest.
    #
    # ── PC-3: and drop a fortify he undoes in the same breath ───────────
    # P5 fortifies (the marshal is not yet dug in, so P3.5 declined and fell
    # through); the executor sets `fortified` at once; the next loop
    # iteration re-runs the ladder from the top, P3.5 now applies, and its
    # CHECK 2 unfortifies him. The existing guards are one-directional —
    # `_unfortified_this_turn` and `ai_refortify_cooldown` block
    # unfortify → re-fortify and nothing blocks fortify → unfortify — which
    # is why that is the only shape ever observed (41 thrash occurrences in
    # 41 phases; Brunswick on turns 14/16/18, the arithmetic of the 2-turn
    # cooldown). PT-F6 is square-scoped and does not reach it.
    #
    # Collapsed here rather than latched in the producer, DELIBERATELY: the
    # producer fix was built and measured, and it diverges BASELINE_SERIES
    # at index 2 AND collapses the AI-V §4.7 variance signature (two seeds
    # then agree on war count, war turns and fight-rung courts). Attribution
    # was verified by experiment — disabling the latch reproduces both pins
    # byte-identically. Weakening a behaviour guarantee to fix a narration
    # complaint is the wrong trade, so the 2 wasted AP and the defeated
    # stagnation counter stay OPEN as a balance row with the experiment
    # already done; what the player READS is fixed here, at the layer
    # PT-D4 established for exactly this.
    _collapse_enemy_phase_composition(cleaned_phase)

    # entries actually shown.
    total = 0
    rebuilt_summary = []
    for nation, nation_data in cleaned_phase.get("nations", {}).items():
        entries = nation_data.get("actions", [])
        total += len(entries)
        for action in entries:
            ai_action = action.get("ai_action") or {}
            if ai_action:
                entry = f"{ai_action.get('marshal', 'Unknown')}: {ai_action.get('action', 'unknown')}"
                if ai_action.get("target"):
                    entry += f" → {ai_action.get('target')}"
                rebuilt_summary.append(entry)
            elif str(action.get("action") or "") == "error":
                # T0-A TURN-1 (GR-51; the review of T0-B found this rebuild
                # overwrote the fog filter's line): the crash row's own line,
                # the court by its display name.
                from backend.game_logic.formations import formed_display_name
                rebuilt_summary.append(
                    f"{formed_display_name(world, nation)}: did not complete its turn"
                    " — an error was recorded")
    cleaned_phase["total_actions"] = total
    cleaned_phase["summary"] = rebuilt_summary
    return cleaned_phase


def _join_courts(names: list, capitalize: bool = False) -> str:
    """PT-E4: "A", "A and B", "A, B and C", "A, B and four others".

    Bounded like IGR-B's `COLLAPSE_NAMED_LIMIT`: a short list loses no
    names, a long one stops being a wall. The 1805 boot can hide nine
    courts at once.
    """
    _NAMED_LIMIT = 3
    names = [str(n) for n in names if str(n).strip()]
    if not names:
        return ""
    if len(names) > _NAMED_LIMIT:
        rest = len(names) - _NAMED_LIMIT
        head = ", ".join(names[:_NAMED_LIMIT])
        joined = f"{head} and {rest} other court{'s' if rest != 1 else ''}"
    elif len(names) == 1:
        joined = names[0]
    else:
        joined = ", ".join(names[:-1]) + " and " + names[-1]
    if capitalize and joined:
        joined = joined[0].upper() + joined[1:]
    return joined


def _court_at_war_or_truce(world, nation: str) -> bool:
    """S14G-27: `nation` is at war with the player's court, or in a truce
    (an armistice) with it - the two states in which its movements are the
    player's business even when the fog hides them."""
    player = getattr(world, "player_nation", "") or ""
    if not player or nation == player:
        return False
    return world.get_diplomatic_state(player, nation) in ("WAR", "ARMISTICE")


def _fog_courts_in_view(world, nations) -> list:
    """S14G-27: of the courts whose actions the fog hid, the ones the player
    may be told stirred - those at war or in a truce with the player's court
    (first) and those holding ground beside one of its provinces. Both are
    public facts (diplomacy has no fog; the map's borders are drawn), and
    `world.get_neighbouring_nations` is the per-turn cached helper (Golden
    Rule 8), so this adds no region scan to the turn. Turn order is kept
    inside each group."""
    nations = [str(n) for n in nations]
    player = getattr(world, "player_nation", "") or ""
    beside = set(world.get_neighbouring_nations(player)) if player else set()
    at_war = [n for n in nations if _court_at_war_or_truce(world, n)]
    near = [n for n in nations if n in beside and n not in at_war]
    return at_war + near


def _build_visible_enemy_phase(enemy_phase: dict, world) -> dict | None:
    """Serialize enemy-phase data and apply fog filtering for Godot."""
    from backend.display_names import with_definite_article
    from backend.game_logic.formations import formed_display_name

    cleaned_phase = {
        "nations": {},
        "total_actions": enemy_phase.get("total_actions", 0),
        "summary": [],
    }

    for nation, nation_data in enemy_phase.get("nations", {}).items():
        cleaned_actions = []
        for action in nation_data.get("actions", []):
            cleaned_action = {k: v for k, v in action.items() if k != "new_state"}
            if DEBUG_MODE:
                if "events" in cleaned_action:
                    print(
                        f"[ENEMY_PHASE_DEBUG] {nation} action has events: "
                        f"{len(cleaned_action.get('events', []))} events"
                    )
                    for evt in cleaned_action.get("events", []):
                        print(f"  - Event type: {evt.get('type')}, keys: {list(evt.keys())}")
                else:
                    print(
                        f"[ENEMY_PHASE_DEBUG] {nation} action has NO events! "
                        f"Keys: {list(cleaned_action.keys())}"
                    )
            cleaned_actions.append(cleaned_action)
        cleaned_phase["nations"][nation] = {
            "actions": cleaned_actions,
            "action_count": nation_data.get("action_count", 0),
        }

    if enemy_phase.get("enemy_victory"):
        cleaned_phase["enemy_victory"] = enemy_phase["enemy_victory"]

    raw_total = cleaned_phase.get("total_actions", 0)
    raw_nations = list(cleaned_phase.get("nations", {}).keys())
    cleaned_phase = _filter_enemy_phase_by_visibility(cleaned_phase, world)
    cleaned_phase = _collapse_enemy_move_chains(cleaned_phase, world)

    # ── CA9-N40: `action_count` is what the CLIENT prints, and it was the
    # PRODUCER's number. Three passes rewrite `actions` after it is
    # copied — the fog filter, the wait-spam collapse and the move-chain
    # collapse (which sets it, alone among the three) — so the header said
    # "4 actions" over two lines. Measured wrong on 8 nation-turns.
    # Recomputed once, at the END of the pipeline, so a fourth pass
    # inherits it. Must run BEFORE the F7 line below, which quotes it.
    for _nd in cleaned_phase.get("nations", {}).values():
        _nd["action_count"] = len(_nd.get("actions", []))

    if THE_COLOURS_KNOW_OUR_FRIENDS:
        cleaned_phase = _stamp_battle_standing(cleaned_phase, world)

    if cleaned_phase.get("total_actions", 0) > 0 or cleaned_phase.get("enemy_victory"):
        # ── CA9-F7 / CA8-15 §2a: the fog fallback was WHOLE-PHASE ────────
        # It fired only when EVERY court's actions were hidden — once in
        # fifteen phases, and it then named all nine courts at once. The
        # ordinary case is the one that went unreported: some courts
        # visible, others entirely fogged, and the fogged ones simply
        # vanished from the screen with no sign they had acted.
        #
        # Under a NEW key, deliberately. `enemy_phase_dialog.gd` branches
        # on `fog_hidden_summary` INSTEAD OF the nations loop, so reusing
        # it here would delete every visible action — which is the exact
        # shape of the defect it is meant to close.
        #
        # PT-E4: ONE sentence, naming the courts. The list comprehension
        # here emitted a full sentence per hidden court and
        # `enemy_phase_dialog.gd:96-100` printed every one with no cap, no
        # dedupe and no collapse — measured 7-10 near-identical lines on
        # 16 of 18 phases, all ending in the same seven words. It is the
        # single largest contributor to the ~149 fog sentences the
        # campaign produced against 63 real enemy actions, and it is why
        # narration is held under 7 by VOLUME rather than quality.
        #
        # Still a list, because that is the shape the client's loop
        # consumes — one entry, so no `.gd` change and no new key.
        _visible = set(cleaned_phase.get("nations", {}).keys())
        _hidden = [n for n in raw_nations if n not in _visible]
        if _hidden:
            _names = [with_definite_article(formed_display_name(world, n))
                      for n in _hidden]
            cleaned_phase["fog_hidden_nations"] = [
                f"{_join_courts(_names, capitalize=True)} stirred as well, "
                f"but their formations remain beyond our sight."
            ]
        return cleaned_phase
    if raw_total > 0:
        # N28 (CA9): the raw tag reached the player — "within Ottoman's
        # borders". `display_nation` is the chokepoint (Ottoman -> Ottoman
        # Empire); `humanize_entity_name` is a NO-OP on it, being the
        # camelCase MARSHAL repair. `formed_display_name` wraps
        # `display_nation` and adds the NA-6 dead-name repair for free.
        # `with_definite_article` also kills the unfiled sibling: the
        # possessive rendered "Papal States's borders", and PapalStates is
        # in the boot roster.
        #
        # S14G-27 (Pre-Deploy S14h part 2, October 26, 2026): this branch
        # nearly always fires (any AI recruit/build/wait counts as an action,
        # and `enemy_phase_fog` hides all of it that is not FULL-visible), and
        # `main.gd` raised the blocking ENEMY PHASE box on any `enemy_phase`
        # payload - so at peace the player clicked Continue through "Britain,
        # Russia, Austria and 6 other courts stirred ..." turn after turn
        # (DD-B third measure, diplomacy #15, turns 7 to 20). The courts
        # named are now the ones France can honestly speak of - at war with
        # her, in a truce with her, or holding ground beside a French
        # province (`_fog_courts_in_view`, public facts) - and the payload
        # says it is `fog_only`, with `fog_war_courts` naming the war/truce
        # courts among them: the client raises the modal only when that list
        # is not empty, and otherwise prints the ONE line to the terminal.
        _in_view = _fog_courts_in_view(world, raw_nations)
        _names = [with_definite_article(formed_display_name(world, nation))
                  for nation in _in_view]
        cleaned_phase["fog_only"] = True
        cleaned_phase["fog_war_courts"] = [
            n for n in _in_view if _court_at_war_or_truce(world, n)]
        if len(_names) > 1:
            # LV-13 (row EP F1): with NOTHING visible this branch printed
            # one sentence per court — nine identical lines on turns 4 and 5
            # of the live review, each ending in the same seven words. PT-E4
            # collapsed the visible-phase branch to one named sentence; this
            # branch now says the same thing the same way. One court keeps
            # its own sentence, which names it best.
            cleaned_phase["fog_hidden_summary"] = [
                f"{_join_courts(_names, capitalize=True)} stirred, "
                f"but their formations remain beyond our sight."
            ]
        else:
            cleaned_phase["fog_hidden_summary"] = [
                f"Our scouts report activity within the borders of {name}, "
                f"but their formations remain beyond our sight."
                for name in _names
            ]
        return cleaned_phase
    return None


def _include_command_enemy_phase(response: dict, result: dict, world) -> None:
    """Attach enemy-phase payloads without leaking hidden actions."""
    enemy_phase = result.get("enemy_phase")
    if not enemy_phase:
        return

    cleaned_phase = _build_visible_enemy_phase(enemy_phase, world)
    if cleaned_phase is not None:
        response["enemy_phase"] = cleaned_phase

    if DEBUG_MODE and cleaned_phase is not None:
        print("[ENEMY_PHASE_FINAL] Sending to Godot:")
        for nation, data in cleaned_phase.get("nations", {}).items():
            print(f"  {nation}: {len(data.get('actions', []))} actions")
            for i, act in enumerate(data.get("actions", [])):
                has_events = "events" in act and len(act.get("events", [])) > 0
                print(
                    f"    [{i}] {act.get('ai_action', {}).get('action', '?')} "
                    f"- has_events: {has_events}"
                )


def _include_command_strategic_reports(response: dict, result: dict) -> None:
    """Pass through strategic reports and preserve debug visibility."""
    strategic_reports = result.get("strategic_reports")
    if strategic_reports:
        response["strategic_reports"] = strategic_reports
        # NPC-16 / WIN-H1: an interrupt raised during END-TURN processing
        # rides ONLY strategic_reports[i].requires_input. The Godot client
        # derives it from that list (main.gd:4218), but every OTHER
        # consumer — the playtest driver, any headless or scripted client
        # — saw nothing to answer, so step 0a returned "awaiting_response"
        # forever and the marshal, then the turn loop, froze. Promote the
        # first report awaiting input to the key the synchronous interrupt
        # path already uses, so ONE contract serves both routes.
        #
        # This is only safe BECAUSE main.gd's `_response_has_interrupt_route`
        # now DEFERS whenever the response also carries a report awaiting
        # input. Without that guard the client's route table — consulted at
        # main.gd:1909, before the strategic-reports branch at :2000, in the
        # same function, and returning — would fire the interrupt popup and
        # skip the summary narrating the turn. The two changes are a PAIR;
        # neither ships alone, and a test pins the client half.
        #
        # Never overwrite a live pending_interrupt: that one is the
        # immediate, more specific surface.
        if not response.get("pending_interrupt"):
            awaiting = next((r for r in strategic_reports
                             if isinstance(r, dict) and r.get("requires_input")),
                            None)
            if awaiting:
                response["pending_interrupt"] = awaiting
                response["requires_input"] = True
        if DEBUG_MODE:
            print(f"[STRATEGIC_REPORTS] Sending {len(strategic_reports)} reports to Godot:")
            for i, sr in enumerate(strategic_reports):
                print(
                    f"  [{i}] {sr.get('marshal')}: {sr.get('command')} -> "
                    f"{sr.get('action', 'N/A')}, status={sr.get('order_status')}, "
                    f"has_battle={bool(sr.get('battle_details'))}"
                )
    elif DEBUG_MODE:
        print(f"[STRATEGIC_REPORTS] No strategic reports in result (keys: {[k for k in result.keys() if 'strat' in k.lower()]})")


def _include_command_tactical_events(response: dict, result: dict, world) -> None:
    """Pass through fog-filtered tactical events for the turn log."""
    tactical_events = result.get("tactical_events")
    if tactical_events:
        response["tactical_events"] = _events_for_wire(   # S14E-X172: float-free
            _filter_tactical_events_by_visibility(tactical_events, world)
        )


def _apply_command_popup_contract(response: dict, result: dict, world) -> None:
    """Apply the one /command-specific popup deferral rule after base response build."""
    if not response.get("enemy_phase"):
        if result.get("ai_proposal"):
            response["ai_proposal"] = result["ai_proposal"]
            if world.pending_diplomatic_dialogue:
                response["diplomatic_dialogue"] = _wire_dialogue(world, world.pending_diplomatic_dialogue)
        _include_popup_passthroughs(response, world)
        return

    # IGR-F: the letter-book is a CHOICE surface, so it follows the same
    # deferral as every other choice popup — the end-turn report is read
    # first. It is derived, not queued, so deferring is just blanking the
    # key: the next response rebuilds it from the same dialogues. This puts
    # the digest in exactly the slot the modal storm used to occupy (the
    # first response of the new turn), which is what "interrupts a command
    # in flight" described.
    response["envoy_digest"] = None

    # PL-5A + PL-30: proposal results are informational-only and safe to show
    # alongside enemy_phase; other choice popups stay deferred on world.
    proposal_result = world.proposal_result_popup
    if proposal_result is not None:
        from backend.display_names import diplomatic_decision_reason_display

        proposal_result = dict(proposal_result)
        if (
            proposal_result.get("decision_reason")
            and not proposal_result.get("decision_reason_display")
        ):
            proposal_result["decision_reason_display"] = diplomatic_decision_reason_display(
                str(proposal_result.get("decision_reason", ""))
            )
            world.proposal_result_popup = proposal_result
        response["proposal_result"] = proposal_result
        world.proposal_result_popup = None

    # NA-6 §11.8 stage 2 — the SAME carve-out, for the same reason. A
    # formation almost always fires during the turn tick, which is exactly
    # the response carrying `enemy_phase`; deferred, the Proclamation would
    # surface a full command later, long after the dispatch already
    # announced it. The card is choice-less and informational, so it is
    # safe beside enemy_phase on the PL-5A/PL-30 rationale.
    proclamation = world.nation_proclamation_popup
    if proclamation is not None:
        response["nation_proclamation"] = proclamation
        world.nation_proclamation_popup = None
        # Refill the slot from the overflow so a second formation on the
        # same tick is delivered on the very next response rather than
        # stranded behind an empty slot.
        if getattr(world, "nation_proclamation_popups", None):
            world.nation_proclamation_popup = world.nation_proclamation_popups.pop(0)

    # FA slice 3 review round (R2-F2): a HARD STOP staged by an END-TURN
    # battle (a standing order's first contact with a neutral court — the
    # war-purpose question) reached the wire only inside a report row's
    # `battle_details`, which no renderer reads; the player's next command
    # was then refused with "nothing was relayed" and the question arrived
    # without its battle. Choice popups stay deferred beside `enemy_phase`
    # by design (the route table would swallow the report), so the current
    # hard stop rides a key of its own that the client STASHES on arrival
    # and raises at control return, behind the report — the NA-6b
    # discipline, the same one the Proclamation and the letter-book use.
    try:
        _dm = world.dialogue_manager
        if _dm.is_hard_stop() and world.pending_diplomatic_dialogue:
            response["deferred_dialogue"] = world.pending_diplomatic_dialogue
    except Exception as exc:
        _errors.report(exc, "main._apply_command_popup_contract: world.dialogue_manager")
    # FA slice 6 (FA-5, P1): the end-turn response never carried the
    # marshal petition — the deferral above skipped `_include_popup_
    # passthroughs`, so an end-turn-only stretch never delivered the card,
    # and the undelivered card starved Fontainebleau and every later
    # petition (measured: a Lannes|Murat card standing from turn 4 with zero
    # delivery across thirteen end-turn-only turns). It rides a key of its
    # own that the client STASHES and raises at control return, behind the
    # report — the NA-6b discipline. The delivery entry is popped here as
    # the ordinary drain would pop it; the standing petition stays on the
    # world until ANSWERED and is re-pushed each turn (loss-safe).
    try:
        _petition = world._popup_queue.get("pending_marshal_petition")
        if _petition is not None and _popup_dialogue_is_current(world, _petition):
            from backend.game_logic.jealousy import (
                petition_is_still_live, petition_retirement_reason,
                refresh_petition_affordability, retire_petition,
            )
            # FA-S17-12 / FA-S17-D4: a card whose quarrel has already
            # cooled is retired here rather than handed over to be
            # pressed and refused ("The moment has passed").
            if petition_is_still_live(_petition, world):
                response["deferred_marshal_petition"] = refresh_petition_affordability(
                    dict(_petition), world)
            else:
                # B2 (F2): retired NOW, with its receipt — it had been
                # left in the slot for the next turn's re-push to retire.
                retire_petition(world, _petition,
                                petition_retirement_reason(_petition, world))
            world._popup_queue.clear_type("pending_marshal_petition")
    except Exception as exc:
        _errors.report(exc, "main._apply_command_popup_contract: world._popup_queue.get")


def _finalize_command_notifications(response: dict, world) -> None:
    """Drain informational notices into the persistent notification rail."""
    _queue_informational_diplomacy_notices(response, world)
    # Always emit the key — see the note in `build_base_response`. An omitted
    # key reads to the client as "no change", not "nothing left".
    response["notifications"] = _pending_notifications(world)


def _apply_command_result_layers(response: dict, result: dict, world) -> None:
    """Keep /command post-processing centralized instead of hand-layered inline."""
    _copy_truthy_result_fields(response, result, _COMMAND_RESULT_SIMPLE_FIELDS)
    if "autosaved" in result:       # UI-5: a False receipt is data, not absence
        response["autosaved"] = bool(result["autosaved"])
    _include_command_bombardment_result(response, result)
    _include_command_redemption_event(response, result, world)
    _include_command_enemy_phase(response, result, world)
    _include_command_strategic_reports(response, result)
    # PT-F1: the autonomous glory attacks, carried whole (minus
    # `new_state`, stripped at the producer) so the client's existing
    # battle renderers can show the battle the player was only TOLD
    # about.
    if result.get("jealousy_attacks"):
        response["jealousy_attacks"] = result["jealousy_attacks"]
    # Row PW "Plain Words": the turn's digest — what changed for the player
    # while Europe moved (`while_you_waited.digest`: plain dicts and ints, the
    # fog applied where it is built). The enemy-phase report opens on it.
    if result.get("while_you_waited"):
        response["while_you_waited"] = result["while_you_waited"]
    # Row FUN, FUN-4 "the turn diet": the report's head — five lines at most,
    # the rest folded beneath (`turn_head.build`). Both End Turn roads pass
    # here (`/command` and the battle hand's `_the_turn_goes_on`).
    if result.get("turn_head"):
        response["turn_head"] = result["turn_head"]
    if result.get("woke"):
        response["woke"] = result["woke"]
    _include_command_tactical_events(response, result, world)
    _apply_command_popup_contract(response, result, world)
    _include_peace_ratification_summary(response, result)
    _finalize_command_notifications(response, world)


# SR-6a RS-20: the PL-14 net's fallback outcome. False = REJECT.
THE_NET_FALLS_BACK_NEUTRAL = True


def _derive_proposal_result_outcome(result: dict) -> str:
    """Best-effort ACCEPT/REJECT normalization for fallback proposal popups."""
    raw_outcome = result.get("outcome", result.get("result", ""))
    if raw_outcome is not None:
        normalized = str(raw_outcome).strip().upper()
        # IQ-7 review [12]/[23] (R10): a WITHDRAWN answer (the petition
        # was moot — nothing charged, nothing granted) is neither accepted
        # nor rejected; the fallback titled it "Rejected".
        if "WITHDRAW" in normalized:
            return "WITHDRAWN"
        if "REJECT" in normalized or "DECLIN" in normalized or "COUNTER" in normalized:
            return "REJECT"
        if "ACCEPT" in normalized or "APPROV" in normalized or "SUCCESS" in normalized:
            return "ACCEPT"

    if "accepted" in result:
        return "ACCEPT" if bool(result.get("accepted")) else "REJECT"

    message = str(result.get("message", "")).lower()
    if "withdrawn" in message:
        return "WITHDRAWN"
    if ("reject" in message or "declin" in message or "empty-handed" in message
            or "not agree" in message or "unacceptable" in message):
        return "REJECT"
    if "accept" in message or "agreed" in message or "excellent news" in message:
        return "ACCEPT"
    # Gate-4 1805 smoke (E-4): a successful in-transit dispatch ("Talleyrand
    # departs for the Saxony court... Expect a response by next turn.") is
    # neither accepted nor rejected — the hard REJECT default titled every
    # such send "Diplomatic Action Rejected" on the notice rail.
    if ("departs for" in message or "expect a response" in message
            or "expect an answer" in message or "en route" in message):
        return "PENDING"

    # SR-6a RS-20 (Score Finish Step 2, Oct 2 2026): a result that names no
    # outcome and says none of the words is NEUTRAL — the hard REJECT
    # default titled the player's own declaration of war "Diplomatic Action
    # Rejected" (IQ7-X4 / SR-2-X3's family, closed here).
    if THE_NET_FALLS_BACK_NEUTRAL:
        return "RESOLVED"
    return "REJECT"


def _pending_proposal_type_display(result: dict, dialogue_before: dict) -> str:
    """S14D-X49 (October 24, 2026): the PL-14 safety net minted a dispatch's
    `proposal_result` as "Diplomatic Action" — the `execute_proposal` handler
    sets no popup for a send, so the notice read a generic type where the
    message named a Peace Treaty. The proposal's raw type is on the result,
    the dialogue's context, or the dialogue's own option terms; the display
    name is R7's (`proposal_display_name`). The generic label stays only when
    no road carries a type."""
    from backend.display_names import proposal_display_name
    before = dialogue_before if isinstance(dialogue_before, dict) else {}
    context = before.get("context") if isinstance(before.get("context"), dict) else {}
    candidates = [
        result.get("proposal_type"),
        (result.get("proposal") or {}).get("type") if isinstance(result.get("proposal"), dict) else None,
        before.get("_proposal_type"),
        context.get("proposal_type"),
        before.get("proposal_type"),
    ]
    for option in before.get("options") or []:
        if isinstance(option, dict) and isinstance(option.get("terms"), dict):
            terms = option["terms"]
            candidates.append(terms.get("proposal_type") or terms.get("type"))
    for raw in candidates:
        raw = str(raw or "").strip()
        if raw and raw != "Diplomatic Action":
            return proposal_display_name(raw)
    return "Diplomatic Action"


def _settlement_proposal_result_fields(result: dict) -> dict:
    """SR-2d (SR-2-X3): the proposal-result fields a RATIFIED settlement
    declares for itself, read off the ratifier's own feedback — or ``{}`` for
    any other result.

    `settlement_ratify` returns ``dialogue_type == "settlement_confirm"`` with a
    ``settlement_result_feedback`` block (title "Settlement Ratified", the
    war label, the resolved-pair count). Those are the facts; the PL-14 net's
    message scan is not. The rail title is the ratifier's own title, the
    outcome is ACCEPT (nothing was refused — the treaty applied), and the
    counterparty is the war's label, so the per-counterparty dedupe keys on
    the WAR rather than on an empty string.
    """
    if not isinstance(result, dict):
        return {}
    feedback = result.get("settlement_result_feedback")
    if (str(result.get("dialogue_type") or "") != "settlement_confirm"
            or not isinstance(feedback, dict) or not result.get("success")):
        return {}
    war_label = str(feedback.get("war_label") or result.get("war_id") or "")
    title = str(feedback.get("title") or "Settlement Ratified")
    return {
        "proposal_type": "Settlement",
        "outcome": "ACCEPT",
        "title": title,
        "target_nation": war_label,
        "resolved_pair_count": int(feedback.get("resolved_pair_count") or 0),
    }


def _queue_informational_diplomacy_notices(response: dict, world) -> None:
    """Mirror informational diplomacy outcomes into the persistent notice rail."""
    proposal_result = response.get("proposal_result")
    if not isinstance(proposal_result, dict) or not proposal_result:
        return

    from backend.notifications import (
        create_notification,
        DIPLOMATIC_PROPOSAL_RESULT,
        NotificationPriority,
    )

    outcome = _derive_proposal_result_outcome(proposal_result)
    target_nation = str(proposal_result.get("target_nation", "Unknown"))
    proposal_type = str(proposal_result.get("proposal_type", "Diplomatic Action"))
    message = str(proposal_result.get("message", "")).strip()
    feedback = str(proposal_result.get("feedback", "")).strip()

    outcome_word = {
        "ACCEPT": "Accepted",
        "PENDING": "Dispatched",
        # IQ-7 review [12]/[23] (R10): never "Rejected" for a withdrawal.
        "WITHDRAWN": "Withdrawn",
        # SR-6a RS-20: the neutral fallback — noted, not refused.
        "RESOLVED": "Noted",
    }.get(outcome, "Rejected")
    # PF-5: at most one proposal-result notice per counterparty on the rail —
    # each diplomatic command otherwise appended a fresh "Action Accepted/
    # Rejected/Dispatched" that re-rendered every turn (the main pile-up source).
    world.notifications.dismiss_by_type(
        DIPLOMATIC_PROPOSAL_RESULT,
        filter_fn=lambda n, t=target_nation: (
            n.get("details", {}).get("target_nation") == t))
    # SR-2d (SR-2-X3): a result that names its own title (the ratified
    # settlement's "Settlement Ratified") keeps it; the composed
    # "<type> <outcome>" is the fallback for results that do not.
    _title = str(proposal_result.get("title") or "").strip()
    world.notifications.add(create_notification(
        DIPLOMATIC_PROPOSAL_RESULT,
        NotificationPriority.NORMAL,
        _title or f"{proposal_type} {outcome_word}",
        message or f"{target_nation} has responded to our {proposal_type.lower()}.",
        int(world.current_turn),
        details={
            "target_nation": target_nation,
            "proposal_type": proposal_type,
            "outcome": outcome,
            "feedback": feedback,
        },
    ))


def _fill_popup_keys_without_draining(response: dict) -> None:
    """Present-but-None popup keys, WITHOUT popping the queue.

    IGR-F review [1]: `build_base_response` drains the PopupQueue by default,
    and `pop_highest` REMOVES the entry — so a response whose client handler
    ignores popups destroys whatever was queued. That is exactly the shape of
    `POST /mailbox/respond`: `_on_mailbox_row_action_result` reads only
    `success`, `message` and the top-bar fields, so the first Accept in the
    letter-book was eating a deferred `diplomatic_sabotage_popup` (one-shot,
    PERMANENTLY lost) or a Proclamation overflow card. It is reachable on the
    ordinary path — the enemy-phase response defers every choice popup, and
    the letter-book opens over them.

    Keys stay present so the Godot contract (`tests/test_response_pipeline.py`)
    still holds; the popup itself rides the player's next `/command`, which is
    what the client handler's own docstring already promises.
    """
    from backend.models.cooldown_manager import PopupQueue

    for response_key in PopupQueue.RESPONSE_KEYS.values():
        response.setdefault(response_key, None)


_CAPTURE_ANSWER_TOKENS = ("plunder", "secure", "confiscate", "respect")
_CAPTURE_ANSWER_FILLERS = ("the", "in", "at", "of", "province", "region")


def _typed_capture_answer(world, text: str):
    """WO-29 — a typed capture-pipeline answer, and the province it names.

    Returns None when `text` is not a capture answer at all (the command
    then falls through to the ordinary pipeline exactly as before this
    slice). Otherwise returns ``(token, named_region_or_None)``.

    The filed fix was to thread ``dialogue_id`` onto this route so the W6-0
    stale guard would stop being inert here. There is nothing to thread:
    ``CommandRequest`` has no such field, the terminal's request body is
    ``{"command": ...}``, and the client's only capture id is written when
    the MODAL renders — which disables the command line, so the two states
    are mutually exclusive. Server-side the sole candidate is the pending
    question's own id, which would make the guard compare a value with
    itself. So this route binds identity by CONTENT, the way the typed
    diplomatic route already binds by the court's name: name a province and
    the answer is bound to it; name the wrong one and it is refused with
    the real question restated, never applied to a different province.

    Only a REAL province name qualifies an answer. Trailing words that name
    no province ("plunder it") do not reach the handler at all — they fall
    through to the ordinary pipeline and are restated by the executor's
    pending-choice block, exactly as before this slice. The W6-0 router's
    exact-token contract is therefore widened by one shape and no keyword
    ownership moves.
    """
    pending = getattr(world, "pending_capture_choice", None)
    if not pending:
        return None
    parts = (text or "").strip().split()
    if not parts or parts[0] not in _CAPTURE_ANSWER_TOKENS:
        return None
    token = parts[0]
    rest = [w.strip(".,!'\"") for w in parts[1:]]
    while rest and rest[0].lower() in _CAPTURE_ANSWER_FILLERS:
        rest.pop(0)
    if not rest:
        return (token, None)
    named = " ".join(rest)
    for region_name in getattr(world, "regions", {}) or {}:
        if region_name.lower() == named.lower():
            return (token, region_name)
    return None


# FA-17 (slice 10): the popup safety valve re-derives an incoming-proposal
# popup from the CURRENT dialogue when the queue produced none — the path a
# letter takes when it is promoted turns after it arrived. `counter_offer`
# and `counter_offer_response` render through the very same popup (see
# `/pending_envoy`, which builds all four with
# `_build_pending_envoy_popup_from_dialogue`) and were the only members of
# that family left out, so the answer to France's own overture reached the
# player through the envoy button alone once it had been promoted.
SAFETY_VALVE_DIALOGUE_TYPES = (
    "incoming_proposal",
    "incoming_ultimatum",
    "counter_offer",
    "counter_offer_response",
)


def _digest_owns(dialogue, world) -> bool:
    """IGR-F: is this dialogue a routine small-court letter?

    The safety valve below re-derives a blocking modal from the ACTIVE
    dialogue on every single response cycle until it is answered — that
    valve, not the popup queue, is what turns a queue of small-court letters
    into N sequential modals. A letter the digest owns must never reach it.

    Row FUN, FUN-4 ("envoys folded into one list"): nor may a FREE letter
    from any court — open borders, a pact, a gift, an alliance
    (`envoys.waits`). It waits in the Envoys list and opens when the player
    opens it there (`/mailbox/activate` returns its letter whole).
    """
    from backend.game_logic import envoys
    from backend.game_logic.envoy_digest import is_routine_small_court

    return is_routine_small_court(dialogue, world) or envoys.waits(dialogue, world)


def _quiet_letter(dialogue) -> bool:
    """RE-2 (RECURRING_EVENTS_SPEC.md §12, Q8): an AFFAIR OF STATE arrives
    quietly — its rail card and its mailbox row open it, and the campaign's
    first one opens itself once at delivery. The valve below must never
    re-derive a modal from a standing affair, or every response cycle would
    re-mount a letter that was built to wait."""
    from backend.game_logic.moments import is_quiet_letter

    return is_quiet_letter(dialogue)


# ══════════════════════════════════════════════════════════════════════
# FA-N5 / FA-N37 — A BLOCKING MODAL MUST ANSWER ITS OWN DIALOGUE
#
# Three producers build a popup dict and push the dialogue that answers it
# as a SEPARATE dict (`vassal.py`'s rebellion, `diplomacy.py`'s commitment
# paradox, `dispatch.py`'s sabotage discovery). `DialogueManager.push` only
# makes a dialogue CURRENT when the slot is empty, but the popup queue had
# no such rule — so a modal about Holland was delivered while Prussia's
# letter held the slot, and the client's answer landed on the letter.
#
# Measured on the shipped 1805 boot: clicking **Accept Risk** on the Holland
# rebellion modal returned `PEACE -> NON_AGGRESSION with Prussia`. The
# commitment-paradox modal is worse — it answers by bare OPTION INDEX, so it
# needs no keyword collision at all to sign the wrong thing.
#
# The rule is the IGR-F rule ("deliver a queued item on the cycle where it
# is current"), applied to the popup queue. It is deliberately scoped to
# popups that CARRY a `dialogue_id`: everything that never had one behaves
# exactly as before, so this cannot silently change a surface it was not
# written for.
# ══════════════════════════════════════════════════════════════════════

def _live_dialogue_ids(world) -> set:
    """Every dialogue identity the manager can still present.

    FA-N5 / FA-N37, second round: `DialogueManager.clear_stale` silently
    drops a QUEUED blocking dialogue two turns after it was created and
    touches no popup (and, before S5-4, `push` stamped an id and then
    discarded an over-cap dialogue — it overflows into the mailbox now,
    lever `THE_QUEUE_OVERFLOWS_INTO_THE_MAILBOX`). Either leaves a popup
    naming a dialogue that no longer exists — and a gate that only asks "is
    it current?" would hold such a popup FOREVER, which turns this fix into
    a worse bug than the one it closes: the vassal-rebellion warning channel
    goes permanently silent, and the zombie is serialized into every save.

    A popup whose dialogue is gone is not waiting its turn; it is dead, and
    it is reaped. The producers re-raise a live pair on the next tick, so
    the channel heals itself.
    """
    manager = getattr(world, "dialogue_manager", None)
    if manager is None:
        return set()
    live = set()
    current = manager.peek()
    if isinstance(current, dict) and current.get("dialogue_id") is not None:
        live.add(int(current["dialogue_id"]))
    try:
        queued = list(manager.iter_queue())
    except (AttributeError, TypeError):
        queued = []
    for dialogue in queued:
        if isinstance(dialogue, dict) and dialogue.get("dialogue_id") is not None:
            live.add(int(dialogue["dialogue_id"]))
    return live


def _popup_dialogue_is_dead(world, popup) -> bool:
    """True when the popup names a dialogue the manager no longer holds."""
    if not isinstance(popup, dict):
        return False
    popup_id = popup.get("dialogue_id")
    if popup_id is None:
        return False
    try:
        popup_id = int(popup_id)
    except (TypeError, ValueError):
        return False
    return popup_id not in _live_dialogue_ids(world)


def _popup_dialogue_is_current(world, popup) -> bool:
    """True when this popup may be shown now.

    A popup with no `dialogue_id` is not bound to a dialogue and is always
    deliverable — that is every popup that behaved correctly before this
    guard existed. A popup that names a dialogue is deliverable only while
    that dialogue is the one the player would be answering.
    """
    if not isinstance(popup, dict):
        return True
    popup_id = popup.get("dialogue_id")
    if popup_id is None:
        return True
    current = getattr(world, "pending_diplomatic_dialogue", None)
    if not isinstance(current, dict):
        # IQ7-X5 (IQ-7 review [37], September 18, 2026): "no dialogue at
        # all" used to answer True — nothing can be mis-answered — and so a
        # dialogue-bound popup whose dialogue had already been ANSWERED won
        # `pop_highest` on the answer's own response: a typed `reject` of a
        # petition came back re-offering it ("Grant it … for 1 DP"), the
        # real result was pushed a response later, and the cache survived a
        # /load. With no dialogue pending, an id-bound popup is deliverable
        # only while its dialogue still EXISTS; a dead one is reaped by
        # `_pop_deliverable_popup`. Covers the typed route, `/load`,
        # `/mailbox/activate`, `/pending_envoy` and every id-bound producer.
        return not _popup_dialogue_is_dead(world, popup)
    current_id = current.get("dialogue_id")
    if current_id is None:
        return True
    try:
        return int(popup_id) == int(current_id)
    except (TypeError, ValueError):
        return True


def _pop_deliverable_popup(world):
    """`pop_highest`, skipping popups whose dialogue is not current.

    Skipped popups are pushed back onto the queue, so priority order and
    the one-popup-per-cycle contract both survive: the modal is delayed,
    never dropped. A lower-priority popup that IS answerable still gets
    delivered this cycle rather than being starved behind a blocked one.
    """
    held = []
    try:
        while True:
            winner_attr, winner_key, winner_value = world._popup_queue.pop_highest()
            if winner_attr is None:
                return None, None, None
            # PC15-10 B2 (F2): a marshal petition whose subject has died is
            # reaped here WITH its receipt, never shown — the ordinary drain
            # was the one delivery seam that never asked (the end-turn key
            # and the antechamber's GET did). The next deliverable popup
            # takes this cycle instead.
            if winner_attr == "pending_marshal_petition" and isinstance(winner_value, dict):
                from backend.game_logic.jealousy import (
                    petition_retirement_reason, retire_petition)
                _why = petition_retirement_reason(winner_value, world)
                if _why:
                    retire_petition(world, winner_value, _why)
                    continue
            if _popup_dialogue_is_current(world, winner_value):
                return winner_attr, winner_key, winner_value
            if _popup_dialogue_is_dead(world, winner_value):
                # Reaped, not held: its dialogue was swept and it can never
                # become answerable. Holding it would brick the slot and
                # serialize a zombie into every save.
                continue
            held.append((winner_attr, winner_value))
    finally:
        for attr, value in held:
            world._popup_queue.push(attr, value)


def _include_popup_passthroughs(response: dict, world) -> None:
    """Read the HIGHEST-PRIORITY popup from world, include in response, clear from world.

    R4: Called internally by build_base_response() — do NOT call directly.
    Use build_base_response() or _build_result_response() instead, which
    structurally guarantee popup inclusion. The only exception is the
    /command main response path (enemy_phase popup deferral).

    R6+R76: Uses PopupQueue for priority resolution. Only one popup per response
    cycle. Lower-priority popups remain queued for subsequent cycles.

    Keys are ALWAYS included (None if not set) so Godot can rely on their presence.
    """
    from backend.models.cooldown_manager import PopupQueue
    # V2-90: Auto-pop rebellion popup from list if single field is empty
    if (world.vassal_rebellion_imminent_popup is None
            and getattr(world, 'vassal_rebellion_imminent_popups', None)):
        # FA-N5 second round: REAP then SCAN, never peek at index 0.
        # `process_vassal_loyalty` appends a fresh entry every turn a vassal
        # sits at loyalty <= 10 with no once-per-vassal latch, so a single
        # blocked head would starve the whole list permanently rather than
        # transiently. And an entry whose dialogue was swept by `clear_stale`
        # can never become current, so it is dropped rather than held.
        world.vassal_rebellion_imminent_popups = [
            popup for popup in world.vassal_rebellion_imminent_popups
            if not _popup_dialogue_is_dead(world, popup)
        ]
    # FA-N37: this auto-pop used to promote a queued rebellion into the
    # delivery slot regardless of which dialogue was current, and
    # `vassal_rebellion_imminent_popup` outranks `incoming_proposal_popup` in
    # PRIORITY_ORDER, so it won `pop_highest` on the very next response — the
    # rebellion modal appeared over a letter it could not answer. It is now
    # the IGR-F rule the other producers follow: deliver a queued item on the
    # cycle where it is current. Nothing is lost; it is delayed.
    if (world.vassal_rebellion_imminent_popup is None
            and getattr(world, 'vassal_rebellion_imminent_popups', None)):
        _ready = next(
            (i for i, popup in enumerate(world.vassal_rebellion_imminent_popups)
             if _popup_dialogue_is_current(world, popup)), None)
        if _ready is not None:
            world.vassal_rebellion_imminent_popup = (
                world.vassal_rebellion_imminent_popups.pop(_ready))

    # NA-6: same auto-pop for the Proclamation overflow — two nations can
    # form on one tick and the queue slot holds one.
    if (world.nation_proclamation_popup is None
            and getattr(world, 'nation_proclamation_popups', None)):
        world.nation_proclamation_popup = world.nation_proclamation_popups.pop(0)

    # R6: Pop highest-priority popup from queue (clears from world automatically)
    # FA-N5: ...but never deliver a BLOCKING modal whose own dialogue is not
    # the one on top. See `_popup_dialogue_is_current`.
    winner_attr, winner_key, winner_value = _pop_deliverable_popup(world)

    # Include the winner in response. Golden Rule 4 (cleared by pop) holds
    # for the queue-backed property slots; NOT for marshal_petition, whose
    # durable state is the plain world field `pending_marshal_petition` —
    # the pop clears only the delivery entry, and the per-turn re-push
    # (jealousy.process_turn) re-queues it until it is ANSWERED
    # (PC15-10 B0, F5-S9 comment correction).
    if winner_key is not None:
        if winner_key == "incoming_proposal" and isinstance(winner_value, dict):
            from backend.display_names import (
                diplomatic_decision_reason_display,
                proposal_display_name,
            )

            popup = winner_value.copy()
            # IQ-7 review R4 / R2: the delivery-time cache of a client's
            # petition is re-derived at the moment it is handed over — the
            # same refresh every other read seam runs — so a same-turn
            # lever or a DP spent before the first response never serves a
            # stale price or a baked-available Grant. Bound to the CURRENT
            # dialogue (the gate above already guarantees it is).
            if popup.get("is_petition"):
                _current = getattr(world, "pending_diplomatic_dialogue", None)
                if (isinstance(_current, dict)
                        and _current.get("dialogue_id") is not None
                        and popup.get("dialogue_id") == _current.get("dialogue_id")):
                    from backend.game_logic.mailbox_payloads import (
                        refresh_client_petition_dialogue,
                    )
                    _fresh = refresh_client_petition_dialogue(world, _current)
                    if isinstance(_fresh, dict) and _fresh:
                        popup.update(_fresh)
            elif popup.get("is_moment"):
                # S14c (docs/EVENTS_SPEC.md §3.4 seam 4): a moment letter is
                # re-planned whole at the hand-over — its quotes, board and
                # stamps — bound to the CURRENT dialogue.
                _current = getattr(world, "pending_diplomatic_dialogue", None)
                if (isinstance(_current, dict)
                        and _current.get("dialogue_id") is not None
                        and popup.get("dialogue_id") == _current.get("dialogue_id")):
                    from backend.game_logic.moments import refresh_letter
                    _fresh = refresh_letter(world, _current)
                    if isinstance(_fresh, dict) and _fresh:
                        popup.update(_fresh)
            else:
                # DD-1 Slice B: a treaty letter's Accept is re-stamped from
                # the ONE verdict at this read too (the board may have moved
                # since the letter was built), bound to the CURRENT dialogue.
                _current = getattr(world, "pending_diplomatic_dialogue", None)
                if (isinstance(_current, dict)
                        and _current.get("dialogue_id") is not None
                        and popup.get("dialogue_id") == _current.get("dialogue_id")):
                    from backend.game_logic.treaty import refresh_letter_verdict
                    _fresh = refresh_letter_verdict(world, _current)
                    if isinstance(_fresh, dict):
                        # DDB-4: the re-read preview rides beside the options.
                        for _key in ("options", "war_context_snapshot", "annotated_terms",
                                     "fallout_warnings", "commitment_conflicts",
                                     "harshness", "harshness_label"):
                            if _key in _fresh:
                                popup[_key] = _fresh[_key]
            if "proposal_type" in popup and "proposal_type_display" not in popup:
                popup["proposal_type_display"] = proposal_display_name(popup.get("proposal_type"))
            if popup.get("decision_reason") and "decision_reason_display" not in popup:
                popup["decision_reason_display"] = diplomatic_decision_reason_display(
                    str(popup.get("decision_reason", ""))
                )
            response[winner_key] = _wire_dialogue(world, popup)
        elif winner_key == "proposal_result" and isinstance(winner_value, dict):
            from backend.display_names import diplomatic_decision_reason_display

            popup = winner_value.copy()
            if popup.get("decision_reason") and "decision_reason_display" not in popup:
                popup["decision_reason_display"] = diplomatic_decision_reason_display(
                    str(popup.get("decision_reason", ""))
                )
            response[winner_key] = _wire_dialogue(world, popup)
        elif winner_key == "marshal_petition" and isinstance(winner_value, dict):
            # In-game review July 25, 2026: petitions are built inside the turn
            # pass (before advance_turn refills AP), so their priced arms must
            # have affordability re-derived HERE, against the AP the player
            # actually holds when the dialog opens.
            from backend.game_logic.jealousy import refresh_petition_affordability

            response[winner_key] = refresh_petition_affordability(winner_value, world)
        else:
            response[winner_key] = winner_value

    # Set all non-winner response keys to None so Godot can rely on key presence
    for response_key in PopupQueue.RESPONSE_KEYS.values():
        if response_key not in response:
            # Special case: incoming_proposal safety valve from pending dialogue
            if (response_key == "incoming_proposal"
                    and world.pending_diplomatic_dialogue
                    and world.pending_diplomatic_dialogue.get("type")
                    in SAFETY_VALVE_DIALOGUE_TYPES
                    and winner_attr is not None):
                # A higher-priority popup won — don't derive incoming_proposal from dialogue
                response[response_key] = None
            elif (response_key == "incoming_proposal"
                    and winner_attr is None
                    and world.pending_diplomatic_dialogue
                    and world.pending_diplomatic_dialogue.get("type")
                    in SAFETY_VALVE_DIALOGUE_TYPES
                    and not _digest_owns(world.pending_diplomatic_dialogue,
                                         world)
                    and not _quiet_letter(world.pending_diplomatic_dialogue)):
                # BUGFIX: Safety valve — derive clauses from dialogue context
                # instead of hardcoding []. Empty clauses cause blank popup
                # in Godot. See BUGFIX_PLAN_PROPOSAL_FLOW.md.
                # W6-0 (BUG-CA-8): the old inline rebuild here was an
                # impoverished builder — a failed response re-mounted the
                # proposal as "Unknown diplomat" while the prose still named
                # Hardenberg. Route through the same recovery builder the
                # mailbox activation uses: it prefers the dialogue's own rich
                # popup_payload and falls back to the full envoy builder
                # (which resolves the diplomat from world.diplomats).
                dialogue = world.pending_diplomatic_dialogue
                response["incoming_proposal"] = _wire_dialogue(
                    world, _build_pending_envoy_popup_from_dialogue(world, dialogue))
            else:
                response[response_key] = None

    # V2-89 → R12C: Auto-promote from queue handled by dialogue_manager.pop() auto-promote.
    # Explicit promote_if_empty() covers the case where current is already None.
    world.dialogue_manager.promote_if_empty()

# RR6-X3 (Pre-Deploy S14b's head, October 21, 2026): the enemy-phase fog
# filter (FA-23, FA-N66, PT-E5, NV-9 and the region gate) lives in
# `backend/game_logic/enemy_phase_fog.py` — the end turn reads the same
# predicate to write what the dialog shows into the intel store. The old
# names stay, and `_build_visible_enemy_phase` calls them by name.
from backend.game_logic.enemy_phase_fog import (  # noqa: E402
    filter_enemy_phase_by_visibility as _filter_enemy_phase_by_visibility,
    own_soil_event_types as _own_soil_event_types,
)


_filter_tactical_events_by_visibility = _filter_tactical_events_by_fog  # P3-2: consolidated alias


# WS-1 (the weak-spot review, November 14, 2026): the door is this machine's.
# The client is a native Godot HTTPRequest — it sends no Origin header, and
# CORS never applied to it. A BROWSER page is what sends one, and under the
# wildcard this used to be, any page the player had open could POST /new_game,
# /delete_save or /load to 127.0.0.1 and read the answers. CORS is granted to
# pages served from this machine only, and `refuse_foreign_callers` (below, the
# outermost middleware) turns every other caller away before any route — or
# the state lock — sees it.
_LOCAL_ORIGIN_PATTERN = r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$"
_LOCAL_ORIGIN_RE = re.compile(_LOCAL_ORIGIN_PATTERN, re.I)
# `testserver` is Starlette's TestClient: a name no outside page can be served
# under and reach this machine.
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "::1", "testserver"})
FOREIGN_CALLER_MESSAGE = "This server answers only the game on this machine."

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=_LOCAL_ORIGIN_PATTERN,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _host_name(host: str) -> str:
    """`127.0.0.1:8005` -> `127.0.0.1`; `[::1]:8005` -> `[::1]`."""
    host = (host or "").strip().lower()
    if host.startswith("["):
        return host[:host.index("]") + 1] if "]" in host else host
    return host.rsplit(":", 1)[0] if ":" in host else host


def _foreign_caller(headers) -> bool:
    """WS-1: a request that did not come from this machine's own game — one
    carrying an `Origin` that is not a page served here (a browser on another
    site, a sandboxed frame's "null"), or one addressed to a `Host` that is
    not this machine (a DNS-rebinding page reaches 127.0.0.1 under its own
    name). A caller with no Origin at all — the Godot client, curl, the
    playtest driver — is the game."""
    origin = headers.get("origin")
    if origin is not None and not _LOCAL_ORIGIN_RE.match(origin.strip()):
        return True
    host = headers.get("host")
    return bool(host) and _host_name(host) not in _LOCAL_HOSTS


# WS-6 (the weak-spot review, November 14, 2026): the readings that STAMP the
# board and put it back — a quote prices the muster's coordination on the
# marshals themselves (`combat_executor._priced_coordination`) and rolls the
# mood on the game's own dice before restoring them
# (`order_quotes._without_spending_the_dice`). Read lock-free, a quote in
# flight when the order was sent ran beside the order's own thread: its restore
# could land over the battle's stamps, or wind the dice back over rolls the
# order had just made. They hold the lock a POST holds; every other GET stays
# lock-free.
# Row BA (BA-3): `/battle_day` joins them — its chips are quoted with the
# word's lend on the pool (`battle_day.lending`: stamped and put back), and
# it lets the enemy answer a day that awaits him. Unlocked, it could cross a
# command and leave the lend on the pool for good.
_LOCKED_READS = frozenset({"/parse_preview", "/march_quotes", "/battle_day",
                           # Row IC: the list of an order to several corps is read under
                           # the same lock (its readers are the read-back's and the quotes').
                           "/directive_quote"})
# The POSTs holding the state lock or waiting for it (`_posts_in_flight`).
_POSTS_IN_FLIGHT = 0


def _a_battle_waits_at_the_door(path: str):
    """Row FUN, FUN-B2 (the review, FUNB2-30): while a battle waits for the
    player's word NOTHING else moves the board. Each look fights on a fresh copy
    of the world as it stands, so a title conferred, a petition answered, a
    letter, a dialogue's answer, a plunder's choice or an order taken back
    between two looks would make the rounds already watched another battle's.
    Every POST but the few that pass (`battle_hand.OPEN_POSTS`) is answered
    here with the refusal and the card again — before its body is read, so a
    road added later is closed until it is opened by name. None: go on."""
    try:
        from backend.game_logic import battle_hand as _hand
        if path in _hand.OPEN_POSTS or not _hand.waits(game_state.get("world")):
            return None
        refusal = _a_battle_waits_refusal()
        if refusal is None:
            return None
        from fastapi.encoders import jsonable_encoder
        return JSONResponse(content=jsonable_encoder(refusal))
    except Exception as exc:
        _errors.report(exc, "main._a_battle_waits_at_the_door")
        return None


# 3A-1: Serialize state-mutating requests to prevent concurrent corruption
@app.middleware("http")
async def serialize_state_mutations(request: Request, call_next):
    """Serialize all POST requests (state-mutating) behind one lock.

    July 18, 2026 — this used a `threading.Lock` acquired with a plain `with`
    inside an `async def`. That blocks the EVENT LOOP, not just the request:
    the lock is taken on the loop thread and held across `await call_next`, so
    while one POST is in flight nothing else on the server can make progress —
    not another endpoint, not a health check, not the response of the request
    that already finished.

    Ordinarily that is invisible, because the handlers are fast and declared
    with plain `def` (so FastAPI runs them in a threadpool). It stops being
    invisible when a POST blocks on the live LLM parse: a stalled Anthropic
    call could freeze the entire server for the whole timeout, and the client
    double-send pattern the UI-6 chip latch exists to defend against is
    exactly the input that produces a second POST during that window.

    `asyncio.Lock` gives the same mutual exclusion — one POST mutates world
    state at a time — while yielding the loop to other tasks. The lock still
    wraps the whole request rather than a narrower critical section: the
    protection covers ~14 mutating endpoints, and narrowing it to the command
    path alone would leave the rest racing the world object.

    WS-6 (November 14, 2026): the two readings that stamp the board and put
    it back (`_LOCKED_READS`) take the same lock, and a POST is counted while
    it holds the lock or waits for it (`_posts_in_flight`).
    """
    global _POSTS_IN_FLIGHT
    if request.method == "POST":
        _POSTS_IN_FLIGHT += 1
        try:
            async with get_state_lock():
                _held = _a_battle_waits_at_the_door(request.url.path)
                if _held is not None:
                    return _held          # FUN-B2: a battle waits — nothing else is done, or forgotten
                if request.url.path not in _take_back.KEEPING_POSTS:
                    _take_back.forget()   # row PW part 3: anything else done closes the take-back
                try:
                    return await call_next(request)
                finally:
                    _bump_state_epoch()   # UI-6: the readback re-reads after any POST
        finally:
            _POSTS_IN_FLIGHT -= 1
    if request.method == "GET" and request.url.path in _LOCKED_READS:
        # a quote: it holds the lock and moves no clock
        async with get_state_lock():
            return await call_next(request)
    return await call_next(request)


@app.middleware("http")
async def refuse_foreign_callers(request: Request, call_next):
    """WS-1 (the weak-spot review, November 14, 2026): registered LAST, so it
    runs FIRST — a caller that is not this machine's own game is answered 403
    before the state lock is taken or any route runs (`_foreign_caller`)."""
    if _foreign_caller(request.headers):
        return JSONResponse(status_code=403, content={
            "success": False, "message": FOREIGN_CALLER_MESSAGE})
    return await call_next(request)


class CommandRequest(BaseModel):
    command: str = Field(max_length=500)
    # CR-7-3 / CR-7-8: the client sets this when the line it sends is the
    # relayed tail it filled, UNCHANGED. Recorded on the command history so
    # the queue's re-open trigger ("a relayed tail re-sent as-is on more than
    # one compound in ten") can be measured off a played campaign.
    relayed: bool = False
    # DD-0 S3: ask for the parse trace on this reply (debug / the driver /
    # the census); the typed `why` prints it without the flag.
    trace: bool = False
    action: str | None = None
    target_nation: str | None = None
    war_id: str | None = None
    # VS-3: the diplomacy wizard's land-grant sub-picker sends the chosen
    # province; without this field pydantic silently DROPS it (pre-build
    # seam verification, July 16, 2026).
    region: str | None = None
    # PC-R8 K item 6 (S13e part 1): the wizard's Open Settlement / white
    # peace row opens the table with the coverage the counsel priced (its own
    # name — the retired editor's `covered_enemy_participants` stays retired).
    counsel_coverage: list[str] | None = None
    # PC-R7 (ii) part 3: the Cabinet's "Outbid <payer>'s Bond" opens the table
    # with France's bid staged — the gold that pays the bond's table price.
    bond_bid: int | None = None
    # S14E-D7 / S14E-X34: the Cabinet's "Open Settlement with <court> alone"
    # (the counsel's lever) opens the table with the payment the counsel quoted
    # staged — the offer row opens at that sum, not at its default.
    gold_offer: int | None = None
    # Row IC, the directive (`backend/commands/directive.py`): an order to
    # SEVERAL marshals is shown as one list first. `list_first` — the client
    # asks: a line addressed to several is not carried out, the reply is the
    # list (`directive`). `members` — the give: the ticked men, in the order
    # the list showed them; `expect_ap` — the total the player saw (a list
    # that no longer holds is refused and re-drawn, nothing spent). `click` —
    # the group was sent by a click on the map (each man's own plain order).
    # Without them `/command` behaves as it did: tests and scripts are untouched.
    list_first: bool = False
    members: list[str] | None = None
    expect_ap: int | None = None
    click: bool = False
    # Row IC, Session 2 (IC-8; INDEPENDENT_COMMAND_SPEC §8.4): the line was
    # TYPED in the command window — set by the client's command line alone
    # (never a button, a chip, a card, a relayed tail; never a script, the
    # band or the series). A typed line whose order would go out without a
    # part that changes what he does ("retreat if outnumbered") is refused
    # free with the line as understood (`parse_preview.typed_gate`). Without
    # it `/command` behaves as it did.
    typed: bool = False
    # GT-Slice-4: the SC-5R editor's structured Submit-for-Review fields
    # (`settlement_terms` / `selected_target_nation` /
    # `covered_enemy_participants`) are removed with the freeform editor
    # after a verify-dead pass — no non-editor producer ever sent them.
    # `target_nation` + `war_id` predate them and stay: the War Detail
    # reopen (PF-2) and the diplomacy wizard both send them.


class ObjectionResponse(BaseModel):
    """Request model for responding to marshal objections."""
    choice: str  # 'trust', 'insist', or 'compromise'


class DiplomaticObjectionResponse(BaseModel):
    """Request model for typed Talleyrand objection popup responses."""
    choice: str  # 'proceed', 'modify', or 'cancel'
    action: str | None = None
    target_nation: str | None = None
    # DDB-1: the proposal the modal was raised on (its dialogue's id).
    dialogue_id: int | None = None


class RedemptionResponse(BaseModel):
    """Request model for responding to redemption events."""
    choice: str  # one the audience offered: 'trial', 'settle_account', 'administrative_role', 'dismiss'
    # Row IC, Session 2b (the review): the proposal the WINDOW displayed — the
    # task's own line — sent back with the answer, so "what was shown is what
    # is given" is checked against the screen, not against the server's own
    # last read of the board. None from a caller that showed nothing (a
    # script, the typed word): the standing question's line is used.
    shown: Optional[str] = None


class MarshalPetitionResponse(BaseModel):
    """Request model for the Jealousy v3.2 marshal-petition channel —
    jealousy confrontations, rivalry confrontations, the Fontainebleau
    petition, and war-weary counsel all answer through this one shape."""
    choice: str  # option id from the petition's options list


class GloriousChargeResponse(BaseModel):
    """Request model for responding to Glorious Charge popup."""
    choice: str  # 'charge' or 'restrain'


class CaptureChoiceResponse(BaseModel):
    """Request model for responding to plunder/secure choice (Phase 6.2.E).

    W6-8: also answers the estate stage ('confiscate'/'respect');
    dialogue_id is the optional W6-0 identity of the question the popup
    rendered — a mismatched id is refused instead of misapplied.
    """
    choice: str  # 'plunder' or 'secure' — or 'confiscate' or 'respect'
    dialogue_id: Optional[int] = None


class StrategicInterruptResponse(BaseModel):
    """Request model for responding to strategic command interrupts (Phase D)."""
    marshal_name: str
    response_type: str  # 'cannon_fire', 'blocked_path', 'ally_moving'
    choice: str  # varies by response_type


class LLMConfigRequest(BaseModel):
    api_key: str = ""


class SaveRequest(BaseModel):
    """Request model for saving game state."""
    save_name: str = "Quicksave"


class LoadRequest(BaseModel):
    """Request model for loading a saved game."""
    filename: str


class DeleteSaveRequest(BaseModel):
    """Request model for deleting a save file."""
    filename: str


class NewGameRequest(BaseModel):
    """Request model for /new_game (POSITION 7).

    `scenario` is an ALLOWLIST NAME (see SCENARIO_ALLOWLIST), never a path;
    empty/absent keeps today's boot byte-identical.

    `seed` (Tier 1, DYNAMISM_SPEC.md §2): the campaign seed the player
    typed or kept from the menu's roll. Precedence at the route: this
    field > the SOVEREIGN_SEED env > a fresh `roll_campaign_seed()` —
    so a test rig or harness arm with the env set never rolls, and a
    plain player New Game always gets a named campaign.
    """
    scenario: str = ""
    seed: str = ""


@app.get("/test")
def test_connection():
    """Test endpoint for Godot connection."""
    from backend.game_logic.war_status import build_active_wars
    response = {
        "success": True,
        "status": "ok",
        "message": "Backend is running",
        # PB-4: the build stamp — the main menu prints it and launch.bat
        # refuses to reuse a server whose stamp is not the zip's own.
        "version": build_version(),
        # Tier 1 (DYNAMISM_SPEC.md §2): a fresh roll for the menu's seed
        # box — the player keeps it or types their own; /new_game only
        # honors what the request carries.
        "suggested_seed": _roll_campaign_seed(),
        # C1 (the release build): whether hard phrasings go to the live
        # parser — the client's once-ever keyless hint reads it at boot.
        "smarter_parsing": bool(getattr(parser.llm, "use_real_api", False)),
        "turn": int(world.current_turn),
        "gold": int(world.gold),
        "manpower_pools": {
            "infantry": int(world.manpower_pools.get(world.player_nation, {}).get("infantry", 0)),
            "cavalry": int(world.manpower_pools.get(world.player_nation, {}).get("cavalry", 0)),
            "artillery": int(world.manpower_pools.get(world.player_nation, {}).get("artillery", 0)),
        },
        "action_summary": world.get_action_summary(),
        "game_state": world.get_filtered_game_state_summary(),
        # Diplomatic top-bar fields (Session 8A)
        "diplomatic_points": int(getattr(world, 'diplomatic_points', 0)),
        "max_diplomatic_points": _dp_ceiling(world),
        "talleyrand_state": _get_talleyrand_state_label(world),
        "talleyrand_mission_summary": _get_talleyrand_mission_summary(world),
        "threat_level": _displayed_threat(world),
        # Row PW part 3: the Take back chip's state at boot too (a HUD field,
        # never a modal carrier — a reconnect keeps the chip honest)
        "undo": _take_back.offer(world),
        # AU-1: the chip's key at boot too (the connection test feeds the top bar
        # before the first command; this GET does not pass build_base_response)
        "authority": __import__("backend.game_logic.standing", fromlist=["payload"]).payload(
            world, world.player_nation),
        "coalition_brewing": _player_coalition_brewing(world) is not None,
        "coalition_brewing_turns": int(_player_coalition_brewing(world).get("turns_remaining", 0)) if _player_coalition_brewing(world) else None,
        # Session 2 follow-up: Single source of truth for mailbox badge
        "pending_envoy_count": int(world.dialogue_manager.get_mailbox_count()),
        "cabinet_locked": bool(world.dialogue_manager.has_current_turn_offers()),   # S14E-18
        "cabinet_locked_until": _cabinet_locked_until(world),   # S14E-X92
        "cabinet_locked_by": _cabinet_locked_by(world),   # S14G-6
        "pending_lapsing_count": int(world.dialogue_manager.get_lapsing_count(int(world.current_turn))),
        "pending_free_letter_count": _free_letter_count(world),   # FUN-4: the free ones among them
        "pending_lapsing_petitions": _pending_lapsing_petitions(world),
        "pending_lapsing_moments": _pending_lapsing_moments(world),   # S14C-X26
        "pending_marshal_decisions": _pending_marshal_decisions(world),
        "pending_battle_days": _pending_battle_days(world),   # BA-3: a loaded save may hold an open day
        "open_battle_days": _open_battle_days(world),         # BA3-X18: the days still open, by enemy
        # PC15-10 B1: the antechamber's badge from the first frame.
        "marshal_audience": _marshal_audience(world),
        # S14E-X146: the boot header and the End Turn gate from the first
        # frame, not the first response - the same three builders every POST
        # envelope carries (`build_base_response`), so the two roads cannot
        # disagree ("432" here, "432 (-486 next turn)" one click later).
        "gold_projected_net": _gold_projected_net(world),
        "end_turn_army_warning": _end_turn_army_warning(world),
        "end_turn_peril_warning": _end_turn_peril_warning(world),
        # S14E-D18 / S14E-X155 (S14f p3, October 25, 2026): the notice rail
        # from the first frame, not the first response - the ONE reader every
        # POST envelope and `GET /notifications` ship (`_pending_notifications`,
        # float-free through `_notification_for_wire`), so a plain entry or a
        # Return to the War Room no longer shows an empty rail until the
        # first command. The client fills it SILENTLY
        # (`notification_bar.update_notifications(rows, true)`): a standing
        # row is not news, so the desk bell rings only for a row that
        # arrives on a later response.
        "notifications": _pending_notifications(world),
    }
    # War status panel data (N4f) — for HUD initialization on page load
    response["active_wars"] = build_active_wars(world)
    # Row IC: the desk's three lines from the first frame (a HUD field, never a
    # modal carrier — the same builder every POST envelope carries).
    response["desk"] = _desk(world, response)
    _include_turn_marks(response, world)   # row FUN, FUN-4: a loaded turn's marks, from the first frame
    _include_coming(response, world)       # row FUN, FUN-4: the strip of what is coming
    _include_wake(response, world)         # row FUN, FUN-4: what the client hides while it sleeps
    _armies = _named_armies(world)      # row IC: a loaded campaign's armies, from the first frame
    if _armies:
        response["armies"] = _armies
    # S14E-X154 (XP2's sweep): the formed-nation overrides ride this door too -
    # `api_client._adopt_formation_overrides` reads them off every 200 body,
    # and a plain entry to a campaign with a formed nation is the one road
    # whose first body had none (NA-6 §11.8 stage 3: no surface may show the
    # dead name).
    _attach_nation_identity_overrides(response, world)
    return response


@app.get("/map_topology")
def get_map_topology():
    """Static map topology (adjacency, terrain, grid) for frontend rendering.

    Source of truth for region adjacency shared between backend and Godot.
    Per-turn state (controller, marshals, fog) still lives in
    `game_state.map_data`; this endpoint exposes only authored scenario data.

    Map Slice 5: serves the ACTIVE world's map — the 126-province Europe
    graph on the default bootstrap, the 19-region set under
    SOVEREIGN_MAP=legacy — so backend and renderer can never drift.
    """
    from backend.models.region import get_starting_controllers

    starting_controllers = (
        getattr(world, "_starting_controllers", None) or get_starting_controllers()
    )
    regions = {}
    for name, region in world.regions.items():
        grid = region.grid_position or (0, 0)
        regions[name] = {
            "adjacent": list(region.adjacent_regions),
            "terrain": region.terrain,
            "region_type": region.region_type,
            "is_capital": bool(region.is_capital),
            "starting_controller": starting_controllers.get(name),
            "grid_position": [int(grid[0]), int(grid[1])],
        }
    payload = {
        "success": True,
        "regions": regions,
        "nation_capitals": dict(world.nation_capitals),
    }
    _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
    return payload


def _records_transcript(fn):
    """PB-4 (the release build): the one door every typed order walks through
    records it in the transcript — a no-op unless logging is on.

    A decorator, not a wrapper function around a renamed body: `execute_command`
    keeps its whole pipeline under its own name (since CODE-2b, October 2026,
    the driver of the `_command_*` stages, which `tests/_command_stages.py`
    reads as one; the suite's direct in-process calls go through it), and
    `functools.wraps` lets FastAPI read the original signature. The
    provenance key is read HERE, in main.py — the FA slice-15b census allows
    no other reader of it (GR6: display only)."""
    @functools.wraps(fn)
    def _recorded(request: CommandRequest):
        response = fn(request)
        runtime_log.append_transcript(
            world, getattr(request, "command", ""), response,
            parser=response.get("parse_mode") if isinstance(response, dict) else None)
        return response
    return _recorded


# CODE-2b (October 2026): what the stages of `execute_command`
# share. Built once at the driver's head, never on the wire. The parameters
# are init fields; every other field is set by the stage that first assigns
# it — `slots` with no default, so a read before any assignment raises as
# the local it replaced did.
_NEXT_STAGE = object()


@dataclass(slots=True, repr=False, eq=False)
class CommandContext:
    request: Any
    _carried_relay: Any = field(init=False)
    command_text: Any = field(init=False)
    result: Any = field(init=False)
    llm_game_state: Any = field(init=False)
    parsed: Any = field(init=False)
    _parsed_command: Any = field(init=False)
    _consumed_as_dialogue_answer: Any = field(init=False)
    _cautious_note: Any = field(init=False)
    _delegation_arm_ran: Any = field(init=False)
    _aggressive_flavor: Any = field(init=False)
    _cautious_flavor_prefix: Any = field(init=False)
    _dialogue_took_the_line: Any = field(init=False)
    _court: Any = field(init=False)
    _relay_question: Any = field(init=False)
    berthier_msg: Any = field(init=False)
    _relay_obj: Any = field(init=False)
    _stamp_relay: Any = field(init=False)
    # CF-4: the order a remedy answered (popped at the door), and the stamp.
    _carried_remedy: Any = field(init=False)
    _stamp_remedy: Any = field(init=False)
    # DDB-R1: an answered clarification's option flags, merged into the parse
    _reissue_flags: Any = field(init=False)
    # Row IC, the directive: a named army's address, read off the line before
    # the parse (`directive.address`); and the history entry held back while a
    # line may only be ASKING for its list (written if it is carried out).
    _army_address: Any = field(init=False)
    _held_history: Any = field(init=False)


def _keeps_the_take_back(fn):
    """Row PW part 3 (`backend/commands/take_back.py`): the board is marked
    before a command runs and the order judged after its reply is built — kept
    for a take-back, or left standing with the reason. A typed `undo` takes
    the last order back where one is kept (else it falls through to Berthier,
    who says why it stands). A decorator, as the transcript's is: the driver
    keeps its pipeline under its own name."""
    @functools.wraps(fn)
    def _kept(request: CommandRequest):
        typed = str(getattr(request, "command", "") or "")
        if _take_back.is_take_back_line(typed) and _take_back.offer(world)["available"]:
            # FUN-B2 (FUNB2-30): no order is taken back from under a battle that waits
            return _a_battle_waits_refusal() or _take_back_reply()
        before = _take_back.mark(world)
        response = fn(request)
        _take_back.settle(world, before, response, typed)
        if isinstance(response, dict):
            response["undo"] = _take_back.offer(world)
        return response
    return _kept


def _take_back_reply() -> dict:
    """The reply of a take-back (the button's `POST /undo` and the typed
    `undo`): the board as it stood before the last order."""
    result = _take_back.take_back(world)
    _bump_state_epoch()
    response = build_base_response(
        world, success=bool(result["ok"]), message=result["message"],
        include_popup_passthroughs=False,   # the board put back raises nothing; a waiting popup waits
        action_info={"cost": 0, "remaining": int(world.actions_remaining),
                     "turn_advanced": False, "new_turn": None})
    response["taken_back"] = bool(result["ok"])
    response["undo"] = _take_back.offer(world)
    return response


@app.post("/undo")
def undo_last_order():
    """Row PW part 3: take the last order back (the Take back button, Ctrl+Z)."""
    if world is None:
        return {"success": False, "message": "No campaign is running."}
    return _a_battle_waits_refusal() or _take_back_reply()      # FUN-B2 (FUNB2-30)


@app.post("/command")
@_records_transcript
@_keeps_the_take_back
def execute_command(request: CommandRequest):
    """Execute a game command and return result; every road returns a response dict.

    CODE-2b (October 2026): a driver of named stages behind one
    `CommandContext`. Stage 0 runs before the `try`, where the prelude always
    ran; inside it, a stage returns `_NEXT_STAGE` to continue or the
    response to stop, and the `except` is still the route's one error
    reply. Nothing on the context reaches the wire.

     0. `_command_open` — Run before the `try`, where the prelude always ran:
        the relay's one-command stash popped, the DD-0 trace opened, the CR-7-9
        let-go, `_relay_question` (CR-7-3 rule 5).
     1. `_command_guards` — The war is over, a blank line, the typed `why`
        (DD-0 S3).
     2. `_command_clarification_answer` — CR-2: a typed answer to the pending
        clarification resolves, or the question is let go.
     3. `_command_interrupt_answer` — Phase 5.2-D: a typed answer to a
        marshal's pending interrupt (SF5-X1/X2, PC15-2).
     4. `_command_pending_answers` — W6-0: the objection's words (CA9-N5), the
        capture answer, a dialogue's own option.
     5. `_command_carryover_and_lost_name` — CR-4 shorthand resolved against
        the history; PC15-4 the fallen or captured name refused.
     6. `_command_parse` — SF-CMD-1 W2 the premise, the parse, FA-39
        provenance, the request's own fields.
     7. `_command_history` — The command history (CR-4), never for a line a
        dialogue consumed.
     8. `_command_delegation` — CR-5: a delegation verb routed by the marshal's
        character — cautious, aggressive or ask.
     9. `_command_dialogue_routing` — A pending dialogue takes the line only
        when it claims it (CA9, PT-A3, WO-7, IQ-7).
    10. `_command_ordinary_road` — The ordinary road: dialogue-only words,
        WO-1, CR-2 did-you-mean, PARSE-NEG, Berthier's parse recovery, then the
        executor.
    11. `_command_riders` — What rides the result: parser warnings and the typo
        note, the CR-7-3 relay, CR-5's notes and first-use hint.
    12. `_command_executor_recovery` — No marshal named: the CR-4 focus
        reissue, CX3-X2, the CR-2 marshal choice, Berthier.
    13. `_command_question_returns` — A result carrying a question or a popup
        returns whole.
    14. `_command_respond` — Live-mode feedback (Phase 5) and the response.
    """
    ctx = CommandContext(
        request=request,
    )
    _command_open(ctx)
    try:
        for stage in (
                _command_guards,
                _command_clarification_answer,
                _command_interrupt_answer,
                _command_pending_answers,
                _command_carryover_and_lost_name,
                _command_parse,
                _command_history,
                _command_delegation,
                _command_dialogue_routing,
                _command_ordinary_road,
                _command_riders,
                _command_executor_recovery,
                _command_question_returns,
        ):
            result = stage(ctx)
            if result is not _NEXT_STAGE:
                return result
        return _command_respond(ctx)
    except Exception as e:
        _errors.report(e, "main.execute_command: the route", every=True)
        import traceback
        traceback.print_exc()
        return build_base_response(
            world, success=False, message=f"Error: {str(e)}",
            action_info={"remaining": int(world.actions_remaining)},
            **_errors.debug_fields(e, "main.execute_command: the route", DEBUG_MODE))


def _command_open(ctx: CommandContext):
    """Stage 0 of `execute_command`, the door: Run before the `try`, where the
    prelude always ran: the relay's one-command stash popped, the DD-0 trace
    opened, the CR-7-9 let-go, `_relay_question` (CR-7-3 rule 5)."""
    # print(f"\n{'=' * 60}")
    # print(f"📨 COMMAND RECEIVED: '{request.command}'")
    # print(f"   Current turn: {world.current_turn}")
    # print(f"   Actions before: {world.actions_remaining}/{world.max_actions_per_turn}")
    # print(f"{'=' * 60}")

    # CR-7-3 rule 5: a tail stashed behind a question lives for exactly ONE
    # command. It is popped here — the typed objection answer ("insist")
    # routes through this handler and hands it on; any other command
    # supersedes it.
    from backend.commands import relay as _relay
    # DD-0 S3: one request, one trace — opened at the door, closed by
    # `build_base_response` on whatever reply goes out.
    _ptrace.open_trace(str(getattr(ctx.request, "command", "") or ""),
                       wire=_ptrace.wanted(getattr(ctx.request, "trace", False)))
    ctx._carried_relay = _relay.pop(world)
    # CF-4: the order a remedy answered, kept for exactly one command's life
    # (`remedy.py`); re-offered below when THIS command is the remedy.
    from backend.commands import remedy as _remedy_mod
    ctx._carried_remedy = _remedy_mod.pop(world)
    # CR-7-9: a stash this command neither answers nor re-types is LET GO
    # with a word — the consuming routes below clear this, and
    # `build_base_response` speaks it on whatever reply goes out.
    if ctx._carried_relay:
        _tail_l = str(ctx._carried_relay.get("tail") or "").strip().lower()
        _typed_l = str(getattr(ctx.request, "command", "") or "").strip().lower()
        if _tail_l and _tail_l not in _typed_l:
            world._relay_let_go = ctx._carried_relay

    def _relay_question(question_dict, source_parsed):
        """CR-7-3 rule 5 for a question raised OUTSIDE the executor result —
        the CR-2 clarifications ("Which marshal, Sire?", the did-you-mean)
        are built as fresh dicts, so a relay stamped on `result` never
        reached them: the tail waited behind the question with no word said.
        The reissue re-derives the tail from the player's whole sentence, so
        the stash is superseded by the answer's own relay."""
        _tail = source_parsed.get("dropped_sequel") if isinstance(source_parsed, dict) else None
        if not _tail or not isinstance(question_dict, dict):
            return
        _cmd = source_parsed.get("command") or {}
        _q = _relay.build_relay(
            world, parser, get_llm_game_state(), tail=_tail,
            marshal_name=_cmd.get("marshal") or source_parsed.get("partial_marshal"),
            head_action=_cmd.get("action"), result=question_dict, question=True)
        _relay.attach(question_dict, _q)
        _relay.append_note(question_dict, _q, standalone=True)
        _relay.stash(world, _q, _cmd.get("marshal"), _cmd.get("action"))
    ctx._relay_question = _relay_question


def _command_guards(ctx: CommandContext):
    """Stage 1 of `execute_command`: The war is over, a blank line, the typed
    `why` (DD-0 S3)."""
    # ════════════════════════════════════════════════════════════
    # GAME-OVER GUARD — No actions after the war ends
    # ════════════════════════════════════════════════════════════
    if world.game_over:
        return build_base_response(
            world, success=False, message="The war is over.",
            game_over=True, victory=world.victory)

    # ════════════════════════════════════════════════════════════
    # EMPTY COMMAND CHECK — Reject blank input
    # ════════════════════════════════════════════════════════════
    if not ctx.request.command or not ctx.request.command.strip():
        return build_base_response(
            world, success=False, message="No command given, Sire.",
            action_info={"remaining": int(world.actions_remaining)})

    # ════════════════════════════════════════════════════════════
    # DD-0 S3: THE TYPED `why` — the last line's reading, printed.
    # Free, a question, no history entry; it reads the stored trace
    # and leaves it standing (so `why` twice prints the same order).
    # Sits before every pending router so it is never eaten as an
    # answer; a `why` WITH a subject is the state desk's and falls
    # through (`_WHY_RX` is the bare forms only).
    # ════════════════════════════════════════════════════════════
    if _WHY_RX.match(ctx.request.command):
        _t = _ptrace.current()
        if _t is not None:
            _t.preserve_last = True
        return build_base_response(
            world, success=True, message=_ptrace.why_text(world),
            parse_trace_explained=True,
            action_info={
                "cost": 0,
                "remaining": int(world.actions_remaining),
                "turn_advanced": False,
                "new_turn": None,
            })
    return _NEXT_STAGE


def _command_clarification_answer(ctx: CommandContext):
    """Stage 2 of `execute_command`: CR-2: a typed answer to the pending
    clarification resolves, or the question is let go."""
    # ════════════════════════════════════════════════════════════
    # CR-2: PENDING COMMAND CLARIFICATION — one question, one answer.
    # Typed answers ("Davout", "2", "yes", "cancel") resolve against
    # the stored options into a full deterministic reissue command;
    # anything else clears the question and parses normally
    # (LOCAL_PLANNING never blocks). Consumed either way — the player
    # gets exactly one question per command, never a dialogue loop.
    # Adversarial-review fix: this MUST run before the strategic
    # interrupt loop — the clarification is the most recent question
    # asked, and the interrupt keyword matcher would otherwise hijack
    # answers like "cancel" and leave the dialogue lingering.
    # ════════════════════════════════════════════════════════════
    from backend.commands.clarification import (
        CLARIFICATION_DIALOGUE_TYPE,
        build_marshal_choice_clarification,
        destination_refusal,
        build_unknown_name_clarification,
        interpret_clarification_answer,
        register_pending_clarification,
    )
    from backend.commands.delegation import (
        build_delegation_clarification,
        delegation_witness,
        describe_cautious_delegation,
        detect_delegation,
        maybe_delegation_hint,
        resolve_delegation_flavor,
        resolve_live_cautious_prefix,
        route_arm,
    )

    ctx.command_text = ctx.request.command
    ctx._reissue_flags = None
    pending_clarification = world.dialogue_manager.peek()
    if (pending_clarification is not None
            and pending_clarification.get("type") == CLARIFICATION_DIALOGUE_TYPE
            and not ctx.command_text.lower().strip().startswith("cheat ")):
        resolution = interpret_clarification_answer(
            pending_clarification, ctx.command_text)
        world.dialogue_manager.pop()
        _ptrace.decide("main", "clarification_answer",
                       {"kind": resolution["kind"],
                        "command": resolution.get("command")})
        if resolution["kind"] == "cancel":
            return build_base_response(
                world, success=True,
                message="Berthier nods. \"Very well, Sire — the order is withdrawn.\"",
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })
        if resolution["kind"] == "command":
            print(f"[CLARIFICATION] Resolved answer '{ctx.request.command}' "
                  f"-> '{resolution['command']}'")
            ctx.command_text = resolution["command"]
            ctx._reissue_flags = resolution.get("flags")
    return _NEXT_STAGE


def _command_interrupt_answer(ctx: CommandContext):
    """Stage 3 of `execute_command`: Phase 5.2-D: a typed answer to a marshal's
    pending interrupt (SF5-X1/X2, PC15-2)."""
    # ════════════════════════════════════════════════════════════
    # PENDING STRATEGIC INTERRUPT CHECK (Phase 5.2-D)
    # If a marshal has a pending interrupt (cannon fire, blocked path),
    # try to map the player's text input to a response choice.
    # This prevents the command from being parsed as a new order.
    #
    # SF5-X2 (Score Finish Step 5, October 3, 2026 — found in passing): a
    # standing HARD STOP outranks this route. It ran first, so a typed
    # answer reached the interrupt while the war's purpose waited: an
    # "attack anyway" was refused downstream by the hard stop's own
    # diplomacy gate, and the refusal DESTROYED the interrupt and the
    # standing order with nothing done (measured: Ney's pursuit of Mack,
    # interrupt and order both gone, the question still on the desk).
    # Now the line falls through to the hard-stop gate, which names the
    # question; the interrupt waits for its own answer after it.
    # ════════════════════════════════════════════════════════════
    # FUN-B2 (FUNB2-30): a battle that waits outranks it too. "attack anyway",
    # typed while another marshal's battle waited, was handed to this question;
    # the executor's gate then refused the attack it ordered, and the refusal
    # ended the standing order and the question with nothing done (SF5-X2's
    # shape, one gate over).
    _interrupt_route_open = not (
        A_HARD_STOP_OUTRANKS_AN_INTERRUPT
        and world.dialogue_manager.is_hard_stop()) and not _a_battle_waits()
    for m in (world.get_player_marshals() if _interrupt_route_open else []):
        pending = getattr(m, 'pending_interrupt', None)
        if pending:
            cmd_lower = ctx.command_text.strip().lower()

            # ── Guard: if command addresses a DIFFERENT marshal, skip ──
            # "grouchy march to brittany" should NOT be routed as
            # Davout's interrupt response just because "march to" matches.
            #
            # PC15-2: the check was ROSTER-BOUND, so a command
            # addressing a name no longer on the roster ('Murat, attack
            # Buxhowden' with Murat destroyed) read as un-addressed and
            # was consumed as Soult's destination_blocked answer. The
            # leading address token is now honoured whether or not the
            # name still lives — any explicit address that is not THIS
            # marshal falls through to the parser (where the CR-2 /
            # PC15-4 guards own the unknown/fallen-name reply).
            # PC15-2(b): the command explicitly addresses the
            # interrupt's OWN marshal but names ground the interrupt is
            # not about — a fresh ORDER, not an answer ('Davout, march
            # to London' was consumed as a cannon-fire "investigate").
            # Bare un-addressed answers ("press on") keep the current
            # behaviour. (WS-14: the test itself is `_interrupt_addressed_
            # other`, shared with the read-back so the two cannot drift.)
            addressed_other = _interrupt_addressed_other(
                ctx.command_text, m, pending, world)
            if addressed_other:
                # Command is for a different marshal — let it parse
                # normally. Clear a STALE informational interrupt, but
                # never silently discard a real pending DECISION the player
                # hasn't answered: a cornered marshal's last stand or an
                # unconfirmed muster. Dropping those would strand the
                # marshal (un-retreated forever / attack abandoned).
                #
                # Creative audit July 19 2026: the exemption list was an
                # allow-list of two, so EVERY contact/blocked-path decision
                # was silently discarded the moment the player addressed a
                # different marshal — ordering "Davout, support Ney" threw
                # away the question Ney had just asked. Those are decisions
                # by the comment's own definition. The rule is now derived
                # rather than a hand-kept name list (which is what drifted):
                # an interrupt that OFFERS THE PLAYER OPTIONS is a pending
                # decision and is preserved; one with no options is pure
                # information and may be dropped. New interrupt types get
                # the right behaviour without touching this seam.
                if not pending.get("options"):
                    m.pending_interrupt = None
                continue

            options = pending.get("options", [])
            interrupt_type = pending.get("interrupt_type", "")

            choice = _interrupt_choice_from_text(cmd_lower, options)

            # SF5-X1 (Score Finish Step 5, October 3, 2026 — found in
            # passing; CRT-3's "a question never orders", one road over):
            # a QUESTION never answers an interrupt. The keyword map read
            # "should we attack?" as `attack_anyway` and FOUGHT the battle
            # the player had only asked about (measured on the shipped
            # boot: Ney's bad-odds interrupt on Mack, four phrasings, four
            # battles). A question that names one of the interrupt's own
            # answers is ABOUT it: nothing is ordered, the interrupt's
            # question is restated with its answers and re-carried, so
            # the popup stands again. A question naming none of them was
            # never this route's (the desk answers it). An exact option
            # id still answers (`dialogue_routing`'s rule).
            if choice and A_QUESTION_NEVER_ANSWERS_AN_INTERRUPT:
                from backend.commands.dialogue_routing import (
                    line_asks_a_question,
                )
                if line_asks_a_question(
                        ctx.command_text,
                        [{"action": o, "label": o} for o in options]):
                    # SF5-RV9 (the Step 5 quick check): a restated question
                    # consumes nothing. It rides the NON-draining refusal
                    # builder (the interrupt route renders only its own
                    # table, so a popup drained onto it was lost), the
                    # interrupt goes in as an EXTRA so the builder stamps
                    # its FA-49 option costs, and a relayed tail waiting
                    # behind the interrupt waits on (CR-7-3 rule 5).
                    if A_QUESTION_REPROMPT_CONSUMES_NOTHING and ctx._carried_relay:
                        world._pending_relay = ctx._carried_relay
                        world._relay_let_go = None
                    _info = {
                        "cost": 0,
                        "remaining": int(world.actions_remaining),
                        "turn_advanced": False,
                        "new_turn": None,
                    }
                    if A_QUESTION_REPROMPT_CONSUMES_NOTHING:
                        return _refusal_response(
                            world,
                            message=_interrupt_question_reprompt(m, pending),
                            action_info=_info,
                            pending_interrupt=dict(pending))
                    _reprompt = build_base_response(
                        world, success=False,
                        message=_interrupt_question_reprompt(m, pending),
                        action_info=_info)
                    _reprompt["pending_interrupt"] = dict(pending)
                    return _reprompt

            # CC-X21 (CC-4's sweep): a CONTINGENCY is a fresh conditional
            # order, never an answer — `Ney, if the enemy comes within reach,
            # attack` was read as the contact question's "attack" and fought
            # at once. It goes on to the parser (D8 builds it; the guard names
            # a clause it cannot hold), and the question stands meanwhile.
            if choice and _line_is_a_contingency(ctx.command_text, world):
                continue

            if choice:
                print(f"[INTERRUPT ROUTE] Routing '{ctx.request.command}' -> "
                      f"{m.name} {interrupt_type} response: {choice}")
                _ptrace.decide("main", "interrupt_answer",
                               {"marshal": m.name, "interrupt": interrupt_type,
                                "choice": choice})
                from backend.commands.strategic import StrategicOrderProcessor
                strategic_exec = StrategicOrderProcessor(executor)
                ctx.result = _interrupt_through_the_day(
                    m.name, lambda: strategic_exec.handle_response(
                        m.name, interrupt_type, choice, world, game_state))
                # CR-7-9: the tail that waited behind THIS interrupt comes
                # back re-judged on the typed answer too — the popup route
                # always did; the typed road had let it go in silence.
                if getattr(world, "_relay_let_go", None) is ctx._carried_relay:
                    world._relay_let_go = None
                _resp = _build_result_response(ctx.result, world)
                _attach_answered_relay(_resp, ctx.result, ctx._carried_relay)
                return _resp
    return _NEXT_STAGE


def _command_pending_answers(ctx: CommandContext):
    """Stage 4 of `execute_command`: W6-0: the objection's words (CA9-N5), the
    capture answer, a dialogue's own option."""
    # ════════════════════════════════════════════════════════════
    # W6-0 (BUG-CA-1): PENDING-QUESTION ROUTER — when the game itself
    # just asked a question, the exact answer tokens IT offered must
    # resolve that question instead of falling into the parser (live
    # audit: with an objection pending, typed "trust" reached the LLM
    # parser bewildered and "insist" hit the diplomatic handler).
    # Deterministic (Golden Rule 6), exact-token only, and each token
    # reroutes ONLY while its matching state is pending — anything else
    # falls through to the normal pipeline untouched (no keyword
    # ownership changes; the fast-parser contract and golden corpus are
    # unaffected). Runs after the clarification/interrupt steps (the
    # most recent questions win) and before CR-4 carryover/parsing.
    # ════════════════════════════════════════════════════════════
    if _a_battle_waits():
        return _NEXT_STAGE      # FUN-B2 (FUNB2-30): no answer is taken under a battle that waits
    _pending_answer_token = ctx.command_text.strip().lower()
    _objection_pending = (
        world.pending_objection is not None
        or getattr(world, "pending_strategic_objection", None) is not None)
    if _pending_answer_token in ("trust", "insist", "compromise") \
            and _objection_pending:
        print(f"[PENDING-QUESTION] Routing '{_pending_answer_token}' "
              f"-> objection response")
        _ptrace.decide("main", "objection_answer", _pending_answer_token)
        return _respond_to_objection_sync(_pending_answer_token,
                                          carried_relay=ctx._carried_relay)
    # AU-3a: "By my word" answers by its own exact phrases — never inside the
    # plain-English match below, where "insist on my word" stays an Insist
    from backend.commands.dialogue_routing import WORD_TYPED_FORMS
    if _objection_pending and _pending_answer_token.rstrip(".!") in WORD_TYPED_FORMS:
        _ptrace.decide("main", "objection_answer", "word")
        return _respond_to_objection_sync("word", carried_relay=ctx._carried_relay)
    # CA9-N5: the exact-token gate above rejected plain English meaning
    # one of its own words — "I trust him", "insist on it", "trust
    # Davout" all fell through to the parser and then died on the
    # objection block, which (before this row) did not name the words
    # either. Nothing else can execute while an objection stands, so a
    # line naming exactly ONE answer word as a whole word is
    # unambiguous; two words is ambiguous and gets the question back.
    if _objection_pending and _pending_answer_token:
        # CA9 review round: this sits BEFORE the parser, which is where
        # PARSE-NEG's `strip_negated_clauses` lives — so "I don't trust
        # him", "do not insist" and "no compromise" each matched
        # exactly one word and executed its OPPOSITE. Blank the negated
        # clauses first, with the same guard the parser uses; if the
        # answer word only survives inside the negation, nothing routes
        # and the block re-prompts.
        from backend.ai.clause_guards import strip_negated_clauses
        _answer_text, _ = strip_negated_clauses(_pending_answer_token)
        # `strip_negated_clauses` owns "not"/"don't"/"never" and is the
        # single source for them. It does not treat a BARE "no" as a
        # marker — widening it would move the whole parser — so this
        # router adds the one shape it needs: a refusal immediately
        # before the answer word ("no compromise").
        _answer_text = re.sub(
            r"(?<![a-z])no\s+(trust|insist|compromise)(?![a-z])",
            " ", _answer_text)
        _spoken = [
            w for w in ("trust", "insist", "compromise")
            if re.search(rf"(?<![a-z]){w}(?![a-z])", _answer_text)
        ]
        # SR-2e part (ii) — CRT-5 (S4): the answer word must stand with
        # plain words only — `trust him tomorrow` and `insist once Mack
        # moves` carried out an order; now they claim nothing and the
        # objection block names the words.
        from backend.commands.dialogue_routing import (
            objection_answer_is_plain,
        )
        if len(_spoken) == 1 and objection_answer_is_plain(
                _answer_text, _spoken[0], _player_marshal_names(world)):
            print(f"[PENDING-QUESTION] Plain-English objection answer "
                  f"'{ctx.command_text}' -> {_spoken[0]}")
            _ptrace.decide("main", "objection_answer_plain", _spoken[0])
            return _respond_to_objection_sync(_spoken[0],
                                              carried_relay=ctx._carried_relay)
    _capture_answer = _typed_capture_answer(world, _pending_answer_token)
    if _capture_answer is not None:
        # W6-8: all four capture-pipeline tokens route here; the handler
        # itself is stage-aware (a wrong-stage token is refused with the
        # question restated, never misapplied).
        _cap_token, _cap_region = _capture_answer
        print(f"[PENDING-QUESTION] Routing '{_pending_answer_token}' "
              f"-> capture choice")
        _ptrace.decide("main", "capture_answer",
                       {"token": _cap_token, "region": _cap_region})
        ctx.result = executor.handle_capture_choice(
            _cap_token, game_state, region=_cap_region)
        # IGR-X7: the capture route must not eat a queued popup.
        return _build_result_response(ctx.result, world, drain_popups=False)
    if world.pending_diplomatic_dialogue is not None:
        _pending_dlg = world.pending_diplomatic_dialogue
        _dlg_options = _pending_dlg.get("options", []) or []
        if not _dlg_options and isinstance(
                _pending_dlg.get("popup_payload"), dict):
            _dlg_options = _pending_dlg["popup_payload"].get("options") or []
        _dlg_action_ids = {
            str(opt.get("action") or "").strip().lower()
            for opt in _dlg_options if opt.get("action")
        }
        _is_option_digit = (
            _pending_answer_token.isdecimal()   # WS-7: a superscript is a digit and no number
            and 1 <= int(_pending_answer_token) <= len(_dlg_options))
        if _is_option_digit or (
                _pending_answer_token
                and _pending_answer_token in _dlg_action_ids):
            _dlg_choice = (int(_pending_answer_token) if _is_option_digit
                           else _pending_answer_token)
            print(f"[PENDING-QUESTION] Routing '{_pending_answer_token}' "
                  f"-> diplomatic dialogue response")
            _ptrace.decide("main", "dialogue_answer", _dlg_choice)
            return _respond_to_dialogue_sync(_dlg_choice)
    return _NEXT_STAGE


def _command_carryover_and_lost_name(ctx: CommandContext):
    """Stage 5 of `execute_command`: CR-4 shorthand resolved against the
    history; PC15-4 the fallen or captured name refused."""
    # ════════════════════════════════════════════════════════════
    # CR-4: CONTEXT CARRYOVER — resolve shorthand references ("again",
    # "same target", "him"/"there", "not you, Davout") against the
    # command history BEFORE the parser sees them (Golden Rule 6: the
    # rewrite is fully deterministic). A reference with nothing to
    # resolve against gets a helpful in-character reply rather than a
    # confusing parse failure. Runs after the clarification-answer and
    # interrupt steps so those terse answers are never treated as
    # references.
    # ════════════════════════════════════════════════════════════
    from backend.commands.context_carryover import (
        resolve_context_references,
        try_focus_reissue,
    )
    # Safe during a pending diplomatic dialogue too: a terse decline
    # ("no"/"nope"/"not you") with no resolvable marshal falls through as
    # a pass, so it still reaches the dialogue routing; only an explicit
    # reference ("again", "not you, Davout") rewrites — and the resolved
    # military command is then blocked by any hard-stop just as the raw
    # input would be. (Objection answers use /respond_to_objection.)
    carryover = resolve_context_references(ctx.command_text, world)
    if carryover["kind"] == "error":
        _ptrace.decide("carryover", "unresolved_reference",
                       str(carryover.get("message") or "")[:120])
        return build_base_response(
            world, success=False, message=carryover["message"],
            action_info={
                "cost": 0,
                "remaining": int(world.actions_remaining),
                "turn_advanced": False,
                "new_turn": None,
            })
    if carryover["kind"] == "rewrite":
        print(f"[CARRYOVER] '{ctx.command_text}' -> '{carryover['command']}'")
        _ptrace.note("carryover", str(carryover.get("rule") or "rewrite"),
                     ctx.command_text, carryover["command"])
        ctx.command_text = carryover["command"]

    # ════════════════════════════════════════════════════════════
    # PC15-4: FALLEN/CAPTURED NAME GUARD — an order addressed to a
    # marshal who is dead or a prisoner refuses BY NAME before any
    # parser can substitute the nearest living man. Runs on the FINAL
    # command text (after carryover rewrites), before the parse.
    # ════════════════════════════════════════════════════════════
    _lost_refusal = _addressed_lost_marshal_refusal(ctx.command_text, world)
    if _lost_refusal:
        print(f"[LOST-MARSHAL GUARD] refused: {ctx.command_text!r}")
        _ptrace.decide("main", "lost_marshal_refusal", _lost_refusal[:120])
        return build_base_response(
            world, success=False, message=_lost_refusal,
            action_info={
                "cost": 0,
                "remaining": int(world.actions_remaining),
                "turn_advanced": False,
                "new_turn": None,
            })
    return _NEXT_STAGE


def _command_parse(ctx: CommandContext):
    """Stage 6 of `execute_command`: SF-CMD-1 W2 the premise, the parse, FA-39
    provenance, the request's own fields."""
    # Parse command
    # Build LLM-compatible game state for command parsing
    ctx.llm_game_state = get_llm_game_state()
    # SF-CMD-1 W2 (Oct 3, 2026): A PREMISE IS CHECKED AT ISSUANCE. "if Mack
    # is still in Swabia, attack him" is an order about the present board,
    # not a contingency: the premise is read off the sentence (pure), then
    # checked here against what the player can SEE — true, the rest runs
    # now; false or unseen, the order is refused free by name.
    _premise = None
    try:
        from backend.ai.condition_grammar import (A_PREMISE_IS_CHECKED_AT_ISSUANCE,
                                                  premise_refusal, split_premise)
        if A_PREMISE_IS_CHECKED_AT_ISSUANCE:
            _enemy_names = [m.name for m in world.marshals.values()
                            if m.nation != world.player_nation]
            _before_premise = ctx.command_text
            ctx.command_text, _premise = split_premise(
                ctx.command_text, _enemy_names, list(world.regions.keys()),
                [m.name for m in world.marshals.values()
                 if m.nation == world.player_nation])
            if _premise:
                _ptrace.note("premise", "split_premise", _before_premise,
                             ctx.command_text, premise=_premise)
                _premise_block = premise_refusal(world, _premise)
                if _premise_block:
                    _ptrace.decide("premise", "refused", _premise_block[:120])
                    return build_base_response(
                        world, success=False, message=_premise_block,
                        refusal="premise", free_action=True)
    except Exception as _exc:
        # TURN-4 (T0-A): the premise split must never cost the command — and a
        # recurring failure here was a stdout line nobody read.
        _errors.report(_exc, "main._command_parse: the premise split")
    # Row IC, the directive: a line that opens with the name of an army the
    # player has formed ("Army of Italy, hold") is read as addressed to its
    # men BEFORE the parse — the bare word "army" already means every corps,
    # and no other reader knows a saved name. The parse is then of the order
    # as its first man in the field reads it (the collective's own probe).
    # Nothing here runs on a board with no army.
    ctx._army_address = None
    _parse_text = ctx.command_text
    if getattr(world, "armies", None):
        from backend.commands import directive as _directive
        _addr = _directive.address(world, ctx.command_text)
        if _addr is not None and _addr.get("kind") == "army":
            ctx._army_address = _addr
            _in_field = {m.name for m in world.get_field_marshals()}
            _lead = next((n for n in _addr.get("names") or [] if n in _in_field), None)
            if _lead is None:
                return build_base_response(
                    world, success=False, free_action=True,
                    message=(f"The {_addr['army']} has no corps in the field to take an "
                             "order, Sire — nothing spent."),
                    action_info={"cost": 0, "remaining": int(world.actions_remaining),
                                 "turn_advanced": False, "new_turn": None})
            from backend.commands.group_orders import second_person as _second_person
            _parse_text = f"{_lead}, {_second_person(_addr['rest'])}"
            if _addr.get("task"):
                # Row IC, Session 3b: an army's TASK is read as its COMMANDER's
                # own line ("Massena, take Swabia on your own") — the man named,
                # else the senior of its men who may be set on his own.
                from backend.commands import army_task as _army_task
                _cmd = _army_task.commander(world, _addr["army"], _addr["task"]["kind"],
                                            _addr["task"].get("under") or "")
                _parse_text = _army_task.lead_line(_cmd["lead"] or _lead, _addr["task"]["rest"])
            _ptrace.note("directive", "army_address", ctx.command_text, _parse_text,
                         army=_addr["army"])
    ctx.parsed = parser.parse(_parse_text, ctx.llm_game_state, world=world)
    # FA-39: record the PLAYER's own parse. Deliberately NOT the CR-5
    # delegation re-issues further down — those re-parse a sentence the
    # ENGINE composed and clobber `parsed`, so stamping them would
    # attribute the engine's line to the player. Written down because it
    # is a choice, not an oversight.
    # ⚠ `confidence` lives on the nested `command`, not on the envelope —
    # the envelope carries `mode`, `strategic_score` and `ambiguity`. A
    # first cut read `parsed.get("confidence")` and stamped None on every
    # response, which is a stamp that says nothing.
    ctx._parsed_command = ctx.parsed.get("command")
    _PARSE_PROVENANCE.set((
        str(ctx.parsed.get("mode") or "mock"),
        (ctx._parsed_command or {}).get("confidence")
        if isinstance(ctx._parsed_command, dict) else None))
    _ptrace.decide("parse", "result", _ptrace.parse_summary(ctx.parsed))
    # ⚠ Under HTTP each request gets its own context and this is
    # discarded with it. A DIRECT in-process call to `execute_command`
    # (which the test suite and any future in-process tool make) runs in
    # the CALLER's context, so without a reset the stamp would outlive
    # the command and mark every later response in that context — a
    # `status` GET attributed to a parse that happened three calls ago.
    # `build_base_response` CONSUMES it, so it is spent by the response
    # it belongs to and never outlives it.
    if ctx.parsed.get("success") and isinstance(ctx.parsed.get("command"), dict):
        _before_fields = _ptrace.command_summary(ctx.parsed["command"])
        if ctx.request.action:
            ctx.parsed["command"]["action"] = ctx.request.action
        if ctx.request.target_nation:
            ctx.parsed["command"]["target_nation"] = ctx.request.target_nation
        if ctx.request.war_id:
            ctx.parsed["command"]["war_id"] = ctx.request.war_id
        if ctx.request.region:
            ctx.parsed["command"]["region"] = ctx.request.region
        if ctx.request.counsel_coverage:
            ctx.parsed["command"]["covered_enemy_participants"] = list(
                ctx.request.counsel_coverage)
        if ctx.request.bond_bid:
            ctx.parsed["command"]["bond_bid"] = int(ctx.request.bond_bid)
        if ctx.request.gold_offer:
            ctx.parsed["command"]["gold_offer"] = int(ctx.request.gold_offer)
        # DDB-R1: the answered ask's flags ride the re-parsed order (the
        # pursuit ask's answer is the attack, confirmed).
        for _flag, _value in (getattr(ctx, "_reissue_flags", None) or {}).items():
            ctx.parsed["command"][_flag] = _value
        _ptrace.note("main", "request_fields_override", _before_fields,
                     _ptrace.command_summary(ctx.parsed["command"]))
    print(f"[OK] Parsed: {ctx.parsed.get('command', {}).get('action', 'unknown')}")
    # Row IC, Session 2 (IC-8): "Send what I understood" — the server's side.
    # Before the history, a dialogue or the executor sees the line.
    if getattr(ctx.request, "typed", False) and ctx.parsed.get("success"):
        _held = _typed_line_gate(ctx)
        if _held is not None:
            return _held
    return _NEXT_STAGE


def _conditional_offer(ctx: CommandContext) -> str:
    """Row IC, Session 2 (IC-8): `parse_preview.conditional_offer` for the
    line `/command` is refusing as a contingency — the built-in parser's
    second read, never the model's. "" for none."""
    from backend.commands import parse_preview as _pp
    try:
        with _pp.reading():
            return _pp.conditional_offer(
                world, ctx.parsed, str(ctx.request.command or "").strip(),
                lambda line: _pp.mock_parse(world, line, get_llm_game_state, _STATE_EPOCH))
    except Exception as _exc:
        _errors.report(_exc, "main._conditional_offer")
        return ""


def _typed_line_gate(ctx: CommandContext):
    """Row IC, Session 2 (IC-8; §8.4): a line TYPED in the command window whose
    order would go out without a part that changes what he does — a one-word
    condition under the guard's floor ("retreat if outnumbered"), a time limit
    on an order that has none, a how-bold word — is not sent: the reply names
    the part, carries the line as understood (`understood`, which the client
    writes on the command line) and spends nothing. ONE reader with the
    read-back's rows (`parse_preview.typed_gate`); the second read is the
    built-in parser's, never the model's. None when nothing blocks."""
    from backend.commands import parse_preview as _pp
    try:
        _typed = str(ctx.request.command or "").strip()
        # a line that answers a standing question is that question's to read
        if _pp._pending_question(world, _typed, _interrupt_reading):
            return None
        with _pp.reading():
            verdict = _pp.typed_gate(
                world, ctx.parsed, _typed,
                lambda line: _pp.mock_parse(world, line, get_llm_game_state, _STATE_EPOCH))
    except Exception as _exc:
        _errors.report(_exc, "main._typed_line_gate")
        return None
    if verdict is None:
        return None
    _ptrace.decide("typed", "not_taken", verdict["understood"])
    reply = build_base_response(
        world, success=False, message=verdict["message"], refusal="not_taken",
        free_action=True,
        action_info={"cost": 0, "remaining": int(world.actions_remaining),
                     "turn_advanced": False, "new_turn": None})
    reply["understood"] = verdict["understood"]
    reply["not_taken"] = verdict["not_taken"]
    return reply


def _command_history(ctx: CommandContext):
    """Stage 7 of `execute_command`: The command history (CR-4), never for a
    line a dialogue consumed."""
    # ════════════════════════════════════════════════════════════
    # COMMAND HISTORY: Track parsed commands for LLM repetition detection
    # (live-mode prompt) AND CR-4 context carryover ("again"/"same
    # target"/"him"/"there"/"not you, X"). CR-4 decision: record in BOTH
    # mock and live modes — carryover must resolve with the fast/mock
    # parser too, and the live-only repetition prompt is unaffected.
    # ``target`` is recorded (CR-4) so "same target"/"him"/"there" and
    # "not you, X" reconstruction have an objective to reference. Recorded
    # only when the command will execute as a REAL field order — NOT when
    # it is consumed as a dialogue answer (a response that happens to
    # parse as a valid action must not be recorded as a phantom order).
    # A soft-stop mailbox dialogue (incoming proposal / settlement offer)
    # does not block ordinary orders, so an order typed while one is
    # pending still executes (soft-stop pass-through) and MUST be recorded;
    # only inputs matching the dialogue's own options are answers.
    # ════════════════════════════════════════════════════════════
    ctx._consumed_as_dialogue_answer = False
    if world.pending_diplomatic_dialogue is not None:
        if world.dialogue_manager.is_hard_stop():
            ctx._consumed_as_dialogue_answer = True
        else:
            # CA9: the third copy of the option-match rule, now the
            # same call the routing gate below makes.
            ctx._consumed_as_dialogue_answer = bool(match_dialogue_answer(
                world.pending_diplomatic_dialogue, ctx.command_text.lower(),
                _player_marshal_names(world),
                world_regions=list(world.regions.keys())))
            # IQ-7 review pass 3 (R3-2): a line the router will re-prompt
            # IN PLACE at the current client petition was aimed at the
            # petition, not at the field — never a phantom order in the
            # history, never a delegation.
            if not ctx._consumed_as_dialogue_answer:
                from backend.commands.dialogue_routing import (
                    petition_line_reprompt as _petition_line_reprompt,
                )
                ctx._consumed_as_dialogue_answer = _petition_line_reprompt(
                    world.pending_diplomatic_dialogue, ctx.command_text,
                    _player_marshal_names(world), world=world) is not None
    if ctx.parsed.get("success") and not ctx._consumed_as_dialogue_answer:
        ctx._parsed_command = ctx.parsed.get("command", {})
        _history_entry = {
            "raw_input": ctx.command_text,
            "marshal": ctx._parsed_command.get("marshal"),
            "action": ctx._parsed_command.get("action"),
            "target": ctx._parsed_command.get("target"),
            "turn": int(world.current_turn),
        }
        if getattr(ctx.request, "relayed", False):
            _history_entry["relayed"] = True  # CR-7-8 re-open instrument
        # Row IC, the directive: a line that may only be ASKING for its list
        # (`list_first`, no `members`, addressed to several) writes no history
        # until it is carried out — the entry is held and written by the road
        # that runs it (`_directive_road`), or dropped with the ask.
        ctx._held_history = None
        if _may_only_ask_for_its_list(ctx):
            ctx._held_history = _history_entry
        else:
            world.add_to_command_history(_history_entry)
    return _NEXT_STAGE


def _may_only_ask_for_its_list(ctx: CommandContext) -> bool:
    """Row IC: the request asks to see the list first and the line is addressed
    to several corps (pure — `directive.address` reads the words)."""
    if not getattr(ctx.request, "list_first", False) or getattr(ctx.request, "members", None) is not None:
        return False
    if getattr(ctx, "_army_address", None) is not None:
        return True
    try:
        from backend.commands import directive as _directive
        return _directive.address(world, ctx.command_text) is not None
    except Exception as exc:
        _errors.report(exc, "main._may_only_ask_for_its_list")
        return False


def _directive_readers() -> dict:
    """Row IC: the read-back's own readers, as the list of an order to several
    corps reads each man's line (`parse_preview.read_one`). Never the model:
    the lines are the staff's canonical ones."""
    return dict(llm_state=get_llm_game_state, epoch=_STATE_EPOCH,
                lost_marshal_refusal=_addressed_lost_marshal_refusal, why_rx=None,
                live_llm=None, unbound_addressee=executor._unbound_addressee,
                premise_reader=None, interrupt_reader=_interrupt_reading)


def _free_reply(message: str, success: bool = False, **extra) -> dict:
    """Row IC: a reply of the directive road that carried nothing out (the
    list asked for, a list that no longer held, a give that cannot be one).
    It drains nothing: a letter or a notice waiting in the queue rides the
    next real reply — asking for a list changes nothing."""
    return build_base_response(
        world, success=success, message=message,
        include_popup_passthroughs=False, queue_informational_notices=False,
        drain_draft_notices=False,
        action_info={"cost": 0, "remaining": int(world.actions_remaining),
                     "turn_advanced": False, "new_turn": None},
        **extra)


def _directive_road(ctx: CommandContext):
    """Row IC, the directive (`backend/commands/directive.py`) — an order to
    SEVERAL marshals. Called by `_command_ordinary_road` where the collective
    road stood. Returns a response dict (the list that was asked for; a list
    that no longer holds; a give that cannot be one), `_NEXT_STAGE` when
    `ctx.result` now holds the order as it was carried out, or None when the
    line is no such order (the ordinary road goes on).

    * no new field on the request: the collective words fan out as AO landed
      them, and — with `a_named_list_is_one_directive` up — so does a list of
      names or a named army;
    * `list_first`, no `members`: nothing is carried out — the reply is the
      list (`directive`), and the held history entry is dropped;
    * `members`: the list is drawn afresh and checked against what the player
      answered, then the ticked rows are carried out as one order. A request
      with `members` NEVER falls through to the ordinary executor."""
    from backend.commands import directive as _directive
    from backend.commands import group_orders as _group
    request = ctx.request
    members = getattr(request, "members", None)
    members = [str(m) for m in members] if members is not None else None
    asks = bool(getattr(request, "list_first", False)) and members is None

    def _keep_history():
        if getattr(ctx, "_held_history", None) is not None:
            world.add_to_command_history(ctx._held_history)
            ctx._held_history = None

    found = getattr(ctx, "_army_address", None) or _directive.address(world, ctx.command_text)
    built = None
    if found is not None:
        built = _group.build(world, parser, ctx.llm_game_state, ctx.command_text, ctx.parsed,
                             address=found, click=bool(getattr(request, "click", False)))
    if built is None:
        if members is not None:
            return _free_reply(
                "That order cannot be given to several corps as one list, Sire — nothing was "
                "sent. Give it to one marshal, or say it again.")
        _keep_history()
        return None
    if built[0] == "result":
        _keep_history()
        ctx.result = built[1]
        _ptrace.decide("executor", "collective", _ptrace.result_summary(ctx.result))
        return _NEXT_STAGE
    stash = built[1]
    # (Session 3b: an army's task and a changed war goal are ALWAYS shown as
    # their list first — for one man too: the list is where the price is said)
    several = (len(stash.get("addressed") or stash.get("members") or []) > 1
               or bool(stash.get("always_list")))
    if asks and several:
        listing = _directive.quote(world, stash, _directive_readers())
        _ptrace.decide("directive", "asked", {"rows": len(listing["rows"]), "total": listing["total"]})
        return _free_reply("", success=True, directive=listing, variable_action_cost=0)
    _keep_history()
    if members is not None:
        listing = _directive.quote(world, stash, _directive_readers())
        why = _directive.stale(listing, members, getattr(request, "expect_ap", None))
        if why:
            _ptrace.decide("directive", "stale", why[:120])
            return _free_reply(
                f"{why} Nothing was sent — here is the list as it stands now.",
                directive=listing, directive_stale=True, variable_action_cost=0)
        status, payload = _directive.give(world, game_state, parser, executor,
                                          ctx.llm_game_state, stash, listing, members)
        if status == "undone":
            _bump_state_epoch()
            fresh = _directive.quote(world, stash, _directive_readers())
            return _free_reply(
                "That order would have cost more than the list said, so nothing was done — "
                "the board stands as it did. Here is the list again.",
                directive=fresh, directive_stale=True, variable_action_cost=0)
        ctx.result = payload
    else:
        ctx.result = _group._carry_out(world, game_state, parser, executor,
                                       ctx.llm_game_state, stash)
    if stash.get("kind") == "list":
        _the_list_went_as_one(ctx, found)
    _ptrace.decide("executor", "collective", _ptrace.result_summary(ctx.result))
    return _NEXT_STAGE


def _the_list_went_as_one(ctx: CommandContext, found: dict) -> None:
    """Row IC: a list of names fanned out as ONE order — the parser's reading
    of it as "the first man, the rest handed back" is let go, so the relay
    (`_command_riders`) cannot also hand a man his order a second time and the
    parser's "X's own waits behind it" is not said of an order already given."""
    if not isinstance(ctx.parsed, dict):
        return
    for key in ("dropped_sequel", "dropped_sequel_kind", "second_marshal",
                "second_marshal_lead", "second_marshal_others", "second_marshal_supports"):
        ctx.parsed.pop(key, None)
    warning = str(ctx.parsed.get("warning") or "")
    if warning:
        try:
            from backend.commands.parser import second_name_note
            names = [str(n) for n in (found.get("names") or [])]
            said = second_name_note({"first": names[0], "second": names[1], "others": names[2:]}) \
                if len(names) >= 2 else ""
        except Exception as exc:
            _errors.report(exc, "main._the_list_went_as_one: the parser's note")
            said = ""
        if said and said in warning:
            warning = warning.replace(said, "").strip()
        ctx.parsed["warning"] = warning or None


def _command_delegation(ctx: CommandContext):
    """Stage 8 of `execute_command`: CR-5: a delegation verb routed by the
    marshal's character — cautious, aggressive or ask."""
    from backend.commands.clarification import register_pending_clarification
    from backend.commands.delegation import (
        build_delegation_clarification,
        delegation_is_unplaced,
        delegation_witness,
        describe_cautious_delegation,
        detect_delegation,
        maybe_delegation_hint,
        resolve_delegation_flavor,
        resolve_live_cautious_prefix,
        route_arm,
        unplaced_delegation_message,
    )
    # ════════════════════════════════════════════════════════════
    # CR-5: PERSONALITY-BIASED DISAMBIGUATION (COMMAND_ROBUSTNESS_SPEC §6).
    # A delegation verb ("Soult, deal with Mack") cedes the method to the
    # marshal; the concrete action is inferred from his CHARACTER, and the
    # routing here is DETERMINISTIC (Golden Rule 6 — the executor is never
    # LLM-driven):
    #   - literal / neutral / mock  -> ASK the Emperor (attack or observe?),
    #     overriding whatever the live LLM guessed for a literal marshal.
    #   - cautious                  -> observe first; a battle action the
    #     live LLM produced is CLAMPED to scout (he never assaults on a
    #     vague order, §6.3c) + a soft note that names his character.
    #   - aggressive                -> ENABLED (Phase 4). Re-issue a
    #     delegation-INFERRED strategic PURSUE; every auto-attack seam it can
    #     reach is covered by the Phase-3/4 fortification-aware bad-odds gate,
    #     so a dug-in superior force still routes through the one-modal
    #     confirm. Reached on a LIVE resolution or, since L-D, on a
    #     keyless DelegationMatch (`delegation_witness`); the incidental
    #     mock resolution still degrades to ASK (guardrail e).
    # Guarded by _consumed_as_dialogue_answer so a hard-stop dialogue answer
    # is never hijacked; runs AFTER CR-4 carryover + history recording.
    # ════════════════════════════════════════════════════════════
    ctx._cautious_note = None
    ctx._delegation_arm_ran = False
    # CR-5b Flavor Echoing (§6.4): the marshal's spoken reaction at the
    # RESPONSE seam. _aggressive_flavor rides the pursue-order response;
    # _cautious_flavor_prefix rides IN FRONT of the cautious deed-note.
    ctx._aggressive_flavor = None
    ctx._cautious_flavor_prefix = None
    if not ctx._consumed_as_dialogue_answer:
        _deleg = detect_delegation(world, ctx.command_text,
                                   ctx.parsed.get("command"))
        if _deleg is not None:
            # CR-5 audit fix (F2): in LIVE mode the delegation was already
            # recorded to command_history (main.py above) with the LLM's
            # DISTRUSTED target. The arms below re-parse against the
            # authoritative deterministic target, so after they run we
            # overwrite that history entry's marshal/target with the values
            # the marshal actually acted on — otherwise a later "same
            # target"/"him"/"again" carryover reissues against the wrong
            # place. No-op in mock mode (no entry was recorded there); the
            # raw_input guard prevents clobbering a prior command's entry.
            _orig_delegation_text = ctx.command_text
            # CR-5b: capture the LIVE flavor line NOW — both executed arms
            # re-parse the explicit reissue below, which returns flavor=null
            # and CLOBBERS `parsed`. Read it off the ORIGINAL delegation
            # parse (the only parse the player's raw words rode on).
            _delegation_flavor = (ctx.parsed.get("command") or {}).get("flavor")

            def _correct_delegation_carryover_target():
                hist = getattr(world, "command_history", None)
                if hist and hist[-1].get("raw_input") == _orig_delegation_text:
                    hist[-1]["marshal"] = _deleg.marshal
                    hist[-1]["target"] = _deleg.target

            # L-D (the boolean road): the witness is the deterministic
            # DelegationMatch, not the parse's mode — a keyless player's
            # delegation takes the marshal's own arm; the incidental
            # parse (`deal with the attack on Mack`) still asks.
            _arm = route_arm(_deleg.personality,
                             delegation_witness(ctx.parsed, _deleg))
            if _arm in ("cautious", "ask") and delegation_is_unplaced(world, _deleg):
                # UI6-X14 (Session UI-6, November 13, 2026): a foreign
                # commander no report of ours places — out of sight, never
                # sighted. The cautious arm re-issued a scout of his LIVE
                # province (read off the roster: "Bernadotte scouts Podolia …
                # Kutuzov (Russia): ~38,000 troops", an action spent; "Podolia
                # is too far to scout (distance: 4)") and the ASK offered
                # "scout Podolia". Neither arm has a province to name: refused
                # by name, free (the aggressive arm's pursuit refuses the same
                # case in its own words).
                _ptrace.decide("delegation", "unplaced", _deleg.target)
                return build_base_response(
                    world, success=False,
                    message=unplaced_delegation_message(_deleg),
                    action_info={
                        "cost": 0,
                        "remaining": int(world.actions_remaining),
                        "turn_advanced": False,
                        "new_turn": None,
                    })
            if _arm == "cautious":
                # Deterministic: a cautious marshal observes first (§6.2).
                # Re-issue an explicit scout at the OBSERVE target — where
                # the player PLACES the enemy (UI6-X14: in sight, his
                # province; out of sight, his last sighting) — a plain
                # re-parse, no LLM (Golden Rule 6). This also corrects the
                # live LLM's unreliable target resolution (playtest: "deal
                # with Kutuzov" mis-scouted Algarve); the detector's target
                # is authoritative.
                _reissue = f"{_deleg.marshal} scout {_deleg.scout_target}"
                _ptrace.note("delegation", "cautious_reissue", ctx.command_text, _reissue)
                ctx.parsed = parser.parse(_reissue, ctx.llm_game_state, world=world)
                ctx.command_text = _reissue
                ctx._cautious_note = describe_cautious_delegation(
                    _deleg, "scout")
                # CR-5b: a live-only, register-gated spoken PREFIX in front
                # of the note (None when the live line is absent/violating —
                # then only the shipped note shows, no double-narration).
                ctx._cautious_flavor_prefix = resolve_live_cautious_prefix(
                    _deleg, _delegation_flavor)
                ctx._delegation_arm_ran = True
                _correct_delegation_carryover_target()
                print(f"[CR-5] Delegation CAUTIOUS ({_deleg.marshal}) "
                      f"-> scout {_deleg.scout_target}")
            elif _arm == "aggressive":
                # Deterministic (Golden Rule 6 — the live LLM proved too
                # flaky for delegation, so mirror the cautious re-parse
                # pattern): an aggressive marshal gives battle. Re-issue a
                # strategic PURSUE ("pursue <enemy>" — the strategic parser
                # upgrades it to a tracking order that engages on contact)
                # and TAG it delegation_inferred so the Phase-3 fortification-
                # aware bad-odds gate fires at every auto-attack seam: the
                # marshal never NAMED the attack, his CHARACTER inferred it.
                # A bare one-shot "attack" would be ungated AND could not
                # march him to a non-adjacent enemy. The player's verbatim
                # words become the order record (rider d, §6.4). Reached
                # live or keyless (L-D, `delegation_witness`); the
                # incidental mock resolution degrades to ASK (guardrail e).
                _delegation_phrase = ctx.command_text
                _reissue = f"{_deleg.marshal} pursue {_deleg.target}"
                _ptrace.note("delegation", "aggressive_reissue", ctx.command_text, _reissue)
                ctx.parsed = parser.parse(_reissue, ctx.llm_game_state, world=world)
                ctx.parsed["delegation_inferred"] = True
                ctx.parsed["delegation_phrase"] = _delegation_phrase
                ctx.command_text = _reissue
                # CR-5b: the register-passing live line, else the
                # deterministic aggressive floor (attached only on the
                # non-modal success path in the attach block below).
                ctx._aggressive_flavor = resolve_delegation_flavor(
                    _deleg, "aggressive", _delegation_flavor)
                ctx._delegation_arm_ran = True
                _correct_delegation_carryover_target()
                print(f"[CR-5] Delegation AGGRESSIVE ({_deleg.marshal}) "
                      f"-> pursue {_deleg.target} (inferred, gated)")
            elif _arm == "ask":
                _ptrace.decide("delegation", "ask",
                               {"marshal": _deleg.marshal, "target": _deleg.target})
                _deleg_clar = build_delegation_clarification(
                    world, _deleg, ctx.command_text)
                # §6.7 first-use hint — the ASK always surfaces, so latch it
                # here (maybe_delegation_hint sets the flag only when it hands
                # back the copy, once per campaign).
                _ask_hint = maybe_delegation_hint(world)
                if _ask_hint:
                    _deleg_clar["message"] = (
                        f"{_deleg_clar['message']}\n\n{_ask_hint}")
                _deleg_clar["clarification_registered"] = (
                    register_pending_clarification(
                        world, _deleg_clar, ctx.command_text))
                print(f"[CR-5] Delegation ASK "
                      f"({_deleg.marshal}/{_deleg.personality or 'unset'}) "
                      f"-> frontend")
                return _build_result_response(_deleg_clar, world)
    return _NEXT_STAGE


def _command_dialogue_routing(ctx: CommandContext):
    """Stage 9 of `execute_command`: A pending dialogue takes the line only
    when it claims it (CA9, PT-A3, WO-7, IQ-7)."""
    # ════════════════════════════════════════════════════════════
    # DIPLOMATIC DIALOGUE RESPONSE ROUTING (Audit fix)
    # Must run BEFORE Berthier parse recovery — dialogue keywords
    # like "accept"/"reject" fail parsing and would trigger
    # Berthier recovery early return, preventing dialogue routing.
    # ════════════════════════════════════════════════════════════
    # Cheat commands bypass dialogue guard
    is_cheat = ctx.parsed.get("success") and ctx.parsed.get("command", {}).get("action") == "cheat"

    # WO-7 (row WO slice 11): a pending SOFT-STOP dialogue must not wall
    # off the ordinary road. The soft-stop pass-through used to call
    # `executor.execute(parsed, …)` directly — skipping every recovery
    # arm below (the enemy-addressee refusal, CR-2's did-you-mean,
    # PARSE-NEG's honest refusal, Berthier's recovery) AND the CR-2
    # marshal-choice question — so with an envoy's letter waiting, a
    # typed `Ney, never attack Blucher` got the executor's generic shrug
    # and a bare `move to Belgium` MARCHED DAVOUT without asking. The
    # dialogue takes the line only when it claims it (an answer to its
    # own options, or a hard stop); otherwise the sentence goes exactly
    # where it goes when nothing is pending.
    ctx._dialogue_took_the_line = False
    # (FUN-B2, FUNB2-30: nor does a letter's answer pass under a battle that waits)
    if world.pending_diplomatic_dialogue is not None and not is_cheat and not _a_battle_waits():
        raw_lower = ctx.command_text.lower()
        is_hard_stop = world.dialogue_manager.is_hard_stop()

        # CA9: ONE matcher for both stop kinds — only a dialogue's own
        # options may claim a typed line (`dialogue_routing`).
        #
        # The hard-stop arm used to scan a fixed keyword list for BARE
        # SUBSTRINGS, and that list held ordinary game words: "no",
        # "send", "garrison", "start", "more", "side", "continue". So
        # `Ney, move north` answered "no" (→ back_out / reconsider) and
        # `send Ney to Bavaria` answered "send" (→ send_override) on
        # whatever hard stop happened to be staged — and the answer was
        # applied to that dialogue regardless of what the sentence was
        # about. The list is gone; a verb now has to resolve onto an
        # action the live dialogue actually offers, as a whole word.
        matched_keyword = match_dialogue_answer(
            world.pending_diplomatic_dialogue, raw_lower,
            _player_marshal_names(world),
            world_regions=list(world.regions.keys()))

        if matched_keyword:
            print(f"[DIPLOMATIC] Routing dialogue response: {matched_keyword}")
            ctx._dialogue_took_the_line = True
            ctx.result = executor.handle_diplomatic_dialogue_response(
                matched_keyword, game_state, raw_text=ctx.command_text)
        elif is_hard_stop:
            ctx._dialogue_took_the_line = True
            # ══════════════════════════════════════════════════════
            # PT-A3 — A HARD STOP MUST NOT SWALLOW AN UNRELATED ORDER.
            #
            # This arm used to hand the player's WHOLE SENTENCE to the
            # choice resolver as if it were an answer. Measured live:
            # `Davout, march to Munich and relieve the Bavarians` came
            # back "I don't understand that choice, Sire." — the game
            # claiming it misunderstood a sentence that was never
            # about the dialogue, and never saying what was blocking.
            #
            # The escape hatch below it was DEAD. It gated on the
            # literal "Please choose an option", which
            # `_enumerated_choice_prompt` emits only for a non-str or
            # out-of-range-int choice; `main.py` always passes a `str`
            # here, and an unresolved `str` returns "I don't
            # understand that choice" instead. So no typed string
            # could ever reach `executor.execute`. CA9-N5 rewrote that
            # failure string and killed the fall-through with it.
            #
            # Answer the way the OBJECTION block answers (`executor.py
            # :531-562`): never feed the sentence to a resolver, name
            # the blocker, say nothing was relayed, and quote the exact
            # words that clear it — read off the live dialogue, so
            # shown == accepted.
            # ══════════════════════════════════════════════════════
            print(f"[DIPLOMATIC] Hard-stop refusal (unrelated): {raw_lower}")
            from backend.commands.dialogue_routing import (
                format_numbered_options, hard_stop_subject)
            _dlg = world.pending_diplomatic_dialogue
            _numbered = format_numbered_options(_dlg)
            _waiting = hard_stop_subject(_dlg)
            _msg = f"{_waiting} awaits your answer, Sire"
            if _numbered:
                _msg += (f" — nothing was relayed. Answer with one of: "
                         f"{_numbered}.")
            else:
                _msg += " — nothing was relayed."
            ctx.result = {
                "success": False,
                "message": _msg,
                "awaiting_response": True,
                "diplomatic_dialogue": _dlg,
            }
        else:
            # IQ-7 review R9 ([09]/[13]): the matter noun is an
            # addressee. A line that names a family noun ("the
            # petition", "grant it") the ACTIVE letter does not speak
            # of, while a dialogue of that family waits in the queue,
            # is refused here — naming the court and where it waits —
            # rather than falling to Berthier's shrug. The seam the
            # court guard sits at inside the handler is the sibling
            # for the lines the active letter DID claim.
            #
            # Pass 2 (P3-3): `answers_only` — at THIS seam no answer
            # keyword matched the letter on top, so what arrives is
            # either a stray answer or an ORDER that merely carries a
            # family noun. Measured: with a Prussian ultimatum queued,
            # `send ultimatum to Austria` was refused as "Prussia's
            # ultimatum waits in Envoys" and never reached the
            # executor's own ultimatum route. Only an ANSWER-SHAPED
            # line is refused here; an order takes the ordinary road.
            #
            # Pass 3, with a CLIENT petition current (it is answered by
            # the closed plain grammar, so far more lines arrive here):
            #   * R3-3 — the COURT guard speaks first. Measured:
            #     `accept portugal's offer` / `grant the kingdom of
            #     italy's petition` got Berthier's shrug, because the
            #     court guard sits at the handler seam and the plain
            #     router never hands such a line on;
            #   * R3-2 — a line that was TRYING to answer the petition
            #     (`accept, they have earned it`; `Talleyrand, grant the
            #     petition later`) is re-prompted IN PLACE. The ordinary
            #     road mounted a marshal-choice question or the diplomat
            #     route's nation picker OVER the petition, and the next
            #     plain answer was refused.
            from backend.commands.dialogue_routing import (
                court_mismatch_refusal_for_a_line,
                court_mismatch_refusal_for_a_petition,
                dialogue_line_reprompt,
                matter_mismatch_refusal,
                petition_line_reprompt,
            )
            _matter = matter_mismatch_refusal(
                world, world.pending_diplomatic_dialogue, ctx.command_text,
                answers_only=True)
            # (All three reads are pure; the court guard's refusal
            # OUTRANKS the matter guard's, which outranks the re-prompt.)
            ctx._court = court_mismatch_refusal_for_a_petition(
                world, world.pending_diplomatic_dialogue, ctx.command_text)
            if ctx._court is not None:
                _matter = ctx._court
            elif _matter is None:
                # Pass 4 (R4-4): `world` lets shape (c) tell the player's
                # own ORDER about another court from a stray answer.
                _matter = petition_line_reprompt(
                    world.pending_diplomatic_dialogue, ctx.command_text,
                    _player_marshal_names(world), world=world)
                # SR-2e part (ii) — CRT-5, for every other family, in the
                # petition's own order AFTER the matter guard: the court
                # guard; then, for a line that carries one of THIS
                # letter's answer words, the matter guard read whole (a
                # line aimed at a waiting matter gets its Envoys
                # pointer); then the in-place re-prompt — never an order
                # read over the letter.
                if _matter is None:
                    _matter = court_mismatch_refusal_for_a_line(
                        world, world.pending_diplomatic_dialogue,
                        ctx.command_text)
                if _matter is None:
                    from backend.commands.dialogue_routing import (
                        addresses_a_marshal as _addresses,
                        closed_line_tried_to_answer as _tried,
                    )
                    if (_tried(
                            world.pending_diplomatic_dialogue, ctx.command_text)
                            and not _addresses(
                                ctx.command_text.lower(),
                                _player_marshal_names(world))):
                        _matter = matter_mismatch_refusal(
                            world, world.pending_diplomatic_dialogue,
                            ctx.command_text)
                if _matter is None:
                    _matter = dialogue_line_reprompt(
                        world.pending_diplomatic_dialogue, ctx.command_text,
                        _player_marshal_names(world), world=world,
                        world_regions=list(world.regions.keys()))
            if _matter is not None:
                print(f"[DIPLOMATIC] Matter-noun refusal: {raw_lower}")
                ctx._dialogue_took_the_line = True
                ctx.result = _matter
            else:
                # PL-27: Soft-stop — no dialogue keyword match. WO-7:
                # the line falls through to the ORDINARY road below
                # (recovery arms, marshal-choice question, then the
                # executor) instead of a bare `executor.execute`.
                print(f"[DIPLOMATIC] Soft-stop pass-through: {raw_lower}")
    return _NEXT_STAGE


def _command_ordinary_road(ctx: CommandContext):
    """Stage 10 of `execute_command`: The ordinary road: dialogue-only words,
    WO-1, CR-2 did-you-mean, PARSE-NEG, Berthier's parse recovery, then the
    executor."""
    from backend.commands import relay as _relay
    from backend.commands.clarification import (
        build_unknown_name_clarification,
        register_pending_clarification,
    )
    if not ctx._dialogue_took_the_line:
        # m1: Dialogue keywords typed with no active dialogue — clear
        # message. WO-7: only when NO dialogue is pending — with a
        # soft-stop letter waiting, an unmatched dialogue word is not
        # "no pending diplomatic matter" and takes the recovery road.
        raw_lower_check = (ctx.command_text.lower().strip()
                           if world.pending_diplomatic_dialogue is None
                           else "")
        # Only keywords that are NEVER valid game commands.
        # Excludes: cancel (strategic order cancel), garrison, more, execute, start, yes, no
        _DIALOGUE_ONLY_KEYWORDS = [
            "accept", "reject", "decline", "counter",
            "proceed", "confront", "overlook",
            "apologize", "replace", "reconsider", "modify",
            "honor", "side", "dismiss",
            "harsh", "generous", "adjust",
            "nudge", "insist",  # PL-23: Drafting pushback
            "elaborate", "review", "consider",
            "begin",
            "agree", "never mind",
        ]
        if raw_lower_check in _DIALOGUE_ONLY_KEYWORDS:
            # Live playthrough: with Massena's tactical OBJECTION pending,
            # "proceed" fell through here and Berthier denied any pending
            # matter — while every real order stayed blocked on the
            # objection ("settle the objection before issuing new
            # orders"). A dialogue-ish word typed while an objection
            # waits must reprompt THAT objection's own choices, not
            # gaslight the player about the diplomatic channel.
            if world.pending_objection is not None:
                _objecting = world.pending_objection.get(
                    "marshal", "A marshal")
                # CA9 review round: same missing key as the
                # executor block — see `OBJECTION_FREE_READS`'s
                # neighbour there. ACH-X9: the validator's own list.
                _obj_choices = tactical_objection_answers(world.pending_objection)
                return build_base_response(
                    world, success=False,
                    message=(
                        f"{_objecting} awaits your answer, Sire — reply "
                        f"{format_answer_words(_obj_choices)}."),
                    objection=world.pending_objection,
                    choices=_obj_choices,
                    action_info={
                        "cost": 0,
                        "remaining": int(world.actions_remaining),
                        "turn_advanced": False,
                        "new_turn": None,
                    })
            return build_base_response(
                world, success=False,
                message="Berthier: \"There is no pending diplomatic matter to respond to, Sire.\"",
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })

        # ════════════════════════════════════════════════════════════
        # WO-1: THE ENEMY ADDRESSEE. The parser refused by name and in
        # voice ("Marshal Kutuzov commands for Russia, Sire — he does
        # not answer to us"); the refusal must reach the player
        # VERBATIM. Without this arm it carried candidates=[] so the
        # CR-2 clarification below skipped it and it fell through to
        # the generic Berthier recovery — the by-name refusal was
        # production-dead on the wire (review finding, Aug 21 2026).
        # ════════════════════════════════════════════════════════════
        if (not ctx.parsed.get("success")
                and ctx.parsed.get("kind") in VERBATIM_PARSE_REFUSAL_KINDS):
            refusal_message = ctx.parsed.get("error") or (
                "That commander serves the enemy, Sire — he does not "
                "answer to us.")
            if ctx.parsed.get("suggestion"):
                refusal_message += f" {ctx.parsed['suggestion']}"
            _verbatim = build_base_response(
                world, success=False, message=refusal_message,
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })
            # Row IC (IC-8): a line with a part that was not taken carries the
            # line AS UNDERSTOOD — the client writes it on the command line,
            # so the next Enter sends exactly what is shown.
            if ctx.parsed.get("understood"):
                _verbatim["understood"] = str(ctx.parsed["understood"])
                _verbatim["not_taken"] = list(ctx.parsed.get("not_taken") or [])
            # … and a line that asked for what no order can be (§8.3) carries
            # the nearest real sentences, for the client to offer.
            if ctx.parsed.get("offers"):
                _verbatim["offers"] = [str(o) for o in ctx.parsed["offers"] if o]
            return _verbatim

        # ════════════════════════════════════════════════════════════
        # CR-2: UNKNOWN-NAME CLARIFICATION — a parse failure that
        # carries structured candidates ("Murat, charge" on a world
        # without Murat; "Davut, attack") becomes a one-question
        # did-you-mean instead of a dead-end error. Before CR-2 these
        # errors fell through the executor into the generic Berthier
        # shrug and the computed suggestions were dropped entirely.
        # ════════════════════════════════════════════════════════════
        if not ctx.parsed.get("success") and ctx.parsed.get("candidates"):
            # Row FUN, FUN-6 (S16-5's sweep): "attack the Bosphorus" read the
            # strait as a marshal's name ("There is no Marshal 'Bosphorus'").
            from backend.ai.sea_desk import strait_is_no_province
            _strait = strait_is_no_province(world, None, str(ctx.parsed.get("unknown_name") or ""))
            if _strait:
                return _build_result_response(
                    {"success": False, "message": _strait, "variable_action_cost": 0}, world)
            name_clarification = build_unknown_name_clarification(
                world,
                ctx.parsed.get("unknown_name") or "",
                ctx.parsed["candidates"],
                ctx.command_text,
                ctx.parsed.get("kind") or "marshal_not_found",
                partial_action=ctx.parsed.get("partial_action"),
            )
            if name_clarification is not None:
                name_clarification["clarification_registered"] = (
                    register_pending_clarification(
                        world, name_clarification, ctx.command_text))
                print("[CLARIFICATION] Unknown-name question -> frontend")
                ctx._relay_question(name_clarification, ctx.parsed)  # CR-7-3
                return _build_result_response(name_clarification, world)

        # ════════════════════════════════════════════════════════════
        # PARSE-NEG: A DELIBERATE NO-ORDER. The parser understood the
        # sentence perfectly — "Ney, never attack Mack" is an instruction
        # NOT to act, and "if Mack advances, fall back" is a condition the
        # engine cannot hold open. Both used to execute the affirmative at
        # confidence 0.9+. Answering with the generic "I cannot interpret
        # that order" would be a second, smaller lie: Berthier says what he
        # read and what he did about it.
        # ════════════════════════════════════════════════════════════
        if not ctx.parsed.get("success") and ctx.parsed.get("refusal"):
            _detail = ctx.parsed.get("refusal_detail") or {}
            if ctx.parsed["refusal"] == "conditional":
                # CR-7-4 (CQ-6): the refusal is split by CAUSE. One
                # hardcoded string used to blame the enemy for every
                # refusing marker — including a sentence about one of
                # our own marshals arriving — and offered as its
                # paraphrase a form the engine honours.
                _clause = str(_detail.get("clause") or "").strip()
                _friend = _detail.get("friendly_arrival")
                _addressee = ctx.parsed.get("partial_marshal") or "the marshal"
                if _friend:
                    refusal_msg = (
                        f"Berthier sets down his pen. \"Sire, I cannot hold "
                        f"an order until {_friend} arrives — I keep no drawer "
                        f"for it, and nothing has been relayed. Give the "
                        f"order when he stands beside {_addressee}, or have "
                        f"{_addressee} hold the ground until then: 'hold "
                        f"until {_friend} arrives' is a standing order I "
                        f"can carry at once.\"")
                else:
                    _named = (f" until '{_clause}' comes to pass"
                              if _clause else " until the enemy moves")
                    # SF-CMD-1 W2 (Oct 3, 2026): a condition on the
                    # ENEMY's movement ("if he moves", "should Mack
                    # advance") is answered with the road that follows
                    # him — pursue — not with a hold on a friend's
                    # arrival.
                    _foe_named = ctx.parsed.get("partial_target") or ""
                    if not _foe_named:
                        # the enemy the sentence NAMES, by the printed form
                        from backend.ai.llm_client import name_match_patterns as _nmp
                        _low = (ctx.command_text or "").lower()
                        for _m in world.marshals.values():
                            if _m.nation == world.player_nation:
                                continue
                            if any(re.search(r"\b" + re.escape(p.lower()) + r"\b", _low)
                                   for p in _nmp(_m.name)):
                                from backend.display_names import humanize_entity_name as _hn
                                _foe_named = _hn(_m.name)
                                break
                    _enemy_moves = bool(re.search(
                        r"\b(?:he|she|they|it|the\s+enemy|[A-Z][\w'’-]+)\s+"
                        r"(?:moves?|advances?|marches|comes|turns|attacks?|"
                        r"retreats?|withdraws?|leaves?|stirs?|shifts?)\b",
                        _clause or ""))
                    _road = "'hold until Davout arrives'"
                    if _enemy_moves:
                        # CC-4 / D8: the enemy's approach IS a standing order
                        # now, in its one held form — offered first.
                        _road = (f"'if {_foe_named or 'the enemy'} advances, fall back to "
                                 f"<province>' (or '…, attack') — he keeps it where he "
                                 f"stands — or {_road}")
                        _road += (f"; the road that follows him is 'pursue {_foe_named}' — "
                                  f"the pursuit follows him wherever he goes and attacks on contact"
                                  if _foe_named else
                                  "; the road that follows an enemy is 'pursue <him>' — "
                                  "the pursuit attacks on contact wherever he goes")
                    refusal_msg = (
                        f"Berthier sets down his pen. \"Sire, that is a "
                        f"contingency, not an order — I have no way to hold a "
                        f"dispatch{_named}. Nothing has been "
                        f"relayed. Give me the order for THIS turn and I shall "
                        f"carry it at once; a standing order I can hold is "
                        f"{_road}.\"")
                    # Row IC, Session 2 (IC-8; §8.3): the exact order that
                    # condition MEANS, when the word table reads it — the
                    # read-back's fill-chip, said here in the same words.
                    _meant = _conditional_offer(ctx)
                    if _meant:
                        refusal_msg += f" Did you mean: '{_meant}'?"
            elif ctx.parsed["refusal"] == "condition":
                # CR-7-4: a condition the engine READ and cannot meet —
                # an unmet referent, a hold of no turns, a turn behind
                # us — refused by name at 0 AP, never minted.
                from backend.ai.condition_grammar import refusal_copy
                refusal_msg = refusal_copy(
                    _detail, ctx.parsed.get("partial_marshal"), world,
                    target=ctx.parsed.get("partial_target"))
            elif ctx.parsed["refusal"] == "reason":
                # CRT-1 (CQ-32): the sentence reported the enemy's
                # movements and gave no order of ours — "as they
                # attack", "the Austrians are storming the bridge". The
                # old answer was to read THEIR verb as OUR order and
                # fight; the honest one names what was heard and asks
                # for the order that was not.
                _clause = str(_detail.get("clause") or "").strip()
                _addressee = (ctx.parsed.get("partial_marshal")
                              or _addressed_marshal_of(world, ctx.command_text)
                              or "the marshal")
                _heard = f" — '{_clause}' —" if _clause else ""
                # UI6-X18 (Session UI-6, November 13, 2026): the line says
                # what is true of the clause's SUBJECT — "what the enemy is
                # about" was said of one of our own ("Davout is attacking"),
                # of a province and of a bridge.
                from backend.ai.llm_client import reason_clause_subject
                _kind, _subject = reason_clause_subject(_clause, world)
                _told = {
                    "enemy": "what the enemy is about",
                    "friend": f"what {_subject} is about",
                    "commander": f"what {_subject} is about",
                    "court": f"what {_subject} is about",
                    "province": f"what passes at {_subject}",
                }.get(_kind, "how matters stand")
                refusal_msg = (
                    f"Berthier waits, pen raised. \"You have told me "
                    f"{_told}, Sire{_heard} but not what "
                    f"{_addressee} is to do about it. Nothing has been "
                    f"relayed; give me his order and I shall carry it at "
                    f"once.\"")
            elif ctx.parsed["refusal"] == "fleet_is_no_corps":
                # DD0-19 (S4 part 4, October 11, 2026): "Send the fleet
                # to attack Swabia" — the fleet is the Admiralty's and
                # no corps; a province is attacked by a marshal.
                # S14E-X175: the corps quoted is a LIVE pair from the board
                # (the counsel's own first attack), taught with its free
                # preview; the static example stays when none is lawful today.
                from backend.ai.counsel import surface_pointer as _surface_pointer
                from backend.commands.movement_executor import (
                    attack_preview_hint_for as _preview_hint,
                    live_attack_example as _live_attack)
                _live = _live_attack(world)
                _quoted = (f"a foe is attacked by a marshal — '{_live[0]}, attack {_live[1]}'"
                           if _live else
                           "a province is attacked by a marshal — 'Ney, attack Swabia'")
                refusal_msg = (
                    "Berthier sets the dispatch aside. \"The fleet is not a "
                    "corps, Sire — it cannot attack a province, and I have "
                    "relayed nothing. A fleet takes a posture, lands men or "
                    "makes a diversion from the buttons of "
                    f"{_surface_pointer('admiralty')}; {_quoted}. "
                    + _preview_hint(*(_live or ("Ney", "Swabia"))) + "\"")
            elif ctx.parsed["refusal"] == "stand_down_is_no_order":
                # S14E-X177: "everyone stand down" / "everyone rest" - words
                # the game has no order for; the two it does have are named.
                _word = str(_detail.get("word") or "stand down")
                _who = str(_detail.get("marshal") or "Ney")
                refusal_msg = (
                    f"Berthier sets the dispatch aside. \"'{_word.capitalize()}' "
                    f"is no order I know, Sire, and I have relayed nothing. "
                    f"To halt a corps where it stands: '{_who}, hold'; to "
                    f"recall every standing order: 'everyone stop'.\"")
            elif ctx.parsed["refusal"] == "no_letter_asks_for_men":
                # DD0-20 (S5, October 11, 2026): "ask Bavaria for more
                # troops" — a court's men are not asked for by letter.
                from backend.display_names import humanize_entity_name as _hname
                ctx._court = _hname(str(_detail.get("court") or "the court"))
                refusal_msg = (
                    f"Berthier sets the dispatch aside. \"A court's regiments "
                    f"march under its own colours, Sire — a loyal satellite's "
                    f"contingent takes the field of its own accord in a war it "
                    f"shares with us, and no letter asks for men. I have "
                    f"relayed nothing. Shall I have Talleyrand court {ctx._court} "
                    f"to raise its loyalty instead?\"")
            elif ctx.parsed["refusal"] == "contradiction":
                # DD0-7 (October 10, 2026): the sentence ordered X and
                # forbade X — a question, never the order.
                _clause = str(_detail.get("clause") or "").strip()
                _heard = f" — '{_clause}' —" if _clause else ""
                refusal_msg = (
                    f"Berthier reads the dispatch twice. \"Sire, it orders "
                    f"the thing and forbids it in the same breath{_heard} "
                    f"so I have relayed nothing. Which is it to be?\"")
            elif ctx.parsed["refusal"] == "deferral":
                # FA-7. A DIFFERENT failure from a prohibition and it must
                # not wear the same words: the player did not forbid the
                # order, they named a turn the engine cannot hold a
                # dispatch until. Answering "then no order goes out" would
                # be true and useless; this says what to do instead, and
                # names the one thing the player might actually have meant
                # by "next turn".
                refusal_msg = (
                    "Berthier holds the dispatch unsealed. \"For a later "
                    "day, Sire — but I keep no drawer for tomorrow's "
                    "orders, so nothing has gone out and nothing is "
                    "owed. Give me the order on the morning you want it "
                    "carried, or 'end turn' and I shall bring it to you "
                    "again. If the marshal is to sit still meanwhile, "
                    "say 'hold'.\"")
            else:
                refusal_msg = (
                    "Berthier lowers the dispatch. \"Then no order goes "
                    "out, Sire — I have relayed nothing. If a standing "
                    "order is to be stood down, say 'cancel his order'; "
                    "otherwise tell me what the marshal IS to do.\"")
            # ══════════════════════════════════════════════════════
            # PT-H5: this path bypassed CA9-N5's option-naming helper.
            #
            # It returns BEFORE `executor.execute`, so the block at
            # `executor.py:531-562` — the one that names the objecting
            # marshal and quotes "'trust', 'insist' or 'compromise'" —
            # is never reached. With an objection pending, a
            # clause-guard-refused sentence got "Then no order goes
            # out, Sire…" while every real order stayed blocked, and
            # the words that clear the block were stated nowhere in
            # the response. Same shape as the bug the `:2175` comment
            # calls gaslighting, one branch over.
            # ══════════════════════════════════════════════════════
            _pending_obj = getattr(world, "pending_objection", None)
            if _pending_obj:
                # ALIASED deliberately: a bare local import here binds
                # the name for the WHOLE function, and the objection
                # re-prompt at `:2347` already uses the module-level
                # `format_answer_words` — which a local import turns
                # into an UnboundLocalError at a line that had not
                # changed.
                from backend.commands.dialogue_routing import (
                    format_answer_words as _answer_words,
                )
                _choices = tactical_objection_answers(_pending_obj)  # ACH-X9
                _objector = _pending_obj.get("marshal", "A marshal")
                refusal_msg += (
                    f"\n\n{_objector} still awaits your answer, Sire. "
                    f"Reply {_answer_words(_choices)}.")
            # CR-7-3 rule 4: a refused HEAD cancels the tail it carried,
            # and says so.
            _refused_relay = None
            if ctx.parsed.get("dropped_sequel"):
                _refused_relay = _relay.build_relay(
                    world, parser, ctx.llm_game_state,
                    tail=ctx.parsed["dropped_sequel"],
                    marshal_name=ctx.parsed.get("partial_marshal"),
                    head_action=None, result={"success": False},
                    question=False)
            _refusal_response_dict = build_base_response(
                world, success=False, message=refusal_msg,
                objection=_pending_obj if _pending_obj else None,
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })
            _relay.attach(_refusal_response_dict, _refused_relay)
            _relay.append_note(_refusal_response_dict, _refused_relay, standalone=True)
            return _refusal_response_dict

        # ════════════════════════════════════════════════════════════
        # BERTHIER PARSE RECOVERY: Replace generic "Unknown action"
        # with in-character Berthier clarification. Only fires for
        # type-1 parse failures; marshal typos & validation errors
        # pass through unchanged.
        # ════════════════════════════════════════════════════════════
        if not ctx.parsed.get("success") and (ctx.parsed.get("error") or "").startswith("Unknown action"):
            # FA-16 review round (R2-F7): "Massena, cut your way out" is
            # not an order Berthier can suggest alternatives FOR — the
            # addressed marshal owes an answer, and the recovery line
            # offered "scout" and "defend", both of which the gate then
            # refuses. Name the two words instead.
            from backend.commands.strategic import standing_last_stand_refusal
            _held = world.get_marshal(ctx.parsed.get("partial_marshal") or "")
            _held_refusal = (
                standing_last_stand_refusal(_held)
                if _held is not None and _held.nation == world.player_nation
                else None)
            if _held_refusal is not None:
                ctx.berthier_msg = _held_refusal["message"]
            else:
                ctx.berthier_msg = parser.llm.generate_berthier_recovery(
                    raw_command=ctx.command_text,
                    game_state=ctx.llm_game_state,
                    partial_parse={
                        "recognized_marshal": ctx.parsed.get("partial_marshal"),
                        "recognized_target": ctx.parsed.get("partial_target"),
                        "raw_input": ctx.parsed.get("raw_input", ctx.command_text),
                    },
                    # CR-3(c): the parse-stage LLM call already failed —
                    # don't stack a second blocking call on this request
                    skip_llm=bool(ctx.parsed.get("llm_error")),
                )
            return build_base_response(
                world, success=False, message=ctx.berthier_msg,
                last_stand_pending=bool(_held_refusal),
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })

        # AO (October 17, 2026): the collective address — "everyone fortify",
        # "all marshals march to Swabia", "the army marches on Swabia" — goes
        # to every corps that can take it, corps by corps or (with the Staff
        # in force) as ONE order. Each member line walks this same road.
        # Row IC, the directive (November 19, 2026): the same road now takes a
        # list of names and a named army, shows the list first when the client
        # asks (`list_first`), and carries out the ticked rows (`members`) as
        # ONE order. With none of the new request fields the collective words
        # go exactly as they did (`group_orders.build` + `_carry_out`).
        _several = _directive_road(ctx)
        if _several is not None:
            return _several
        # D6 (CC-4, the user's call of October 19, 2026): a head that would
        # leave the corps standing with a tail that attacks or marches is
        # ASKED FIRST, nothing spent — the line in the order that works is
        # offered beside the input, never sent (CR-7-8).
        _reorder = _relay.reorder_suggestion(world, parser, ctx.llm_game_state, ctx.parsed)
        if _reorder is not None:
            _ptrace.decide("relay", "reorder_asked_first", {"command": _reorder["command"]})
            return build_base_response(
                world, success=False, message=_reorder["message"],
                dropped_sequel=_reorder["tail"], relay_kind="contradiction",
                relay_note=_reorder["note"], remedy_command=_reorder["command"],
                remedy_reoffer=False, variable_action_cost=0,
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })
        # Execute command (row BA, BA-3: through the day's door — an order
        # that is a word of an open day of battle is lent its actions)
        ctx.result = _execute_through_the_day(ctx.parsed)
        _ptrace.decide("executor", "result", _ptrace.result_summary(ctx.result))
        # Row IC: an order to a named army that the fan-out does not take (an
        # attack is ONE battle) went to the army's first man in the field —
        # the reply says so, so the player is never left to guess who moved.
        _army = getattr(ctx, "_army_address", None)
        if _army is not None and isinstance(ctx.result, dict):
            _lead = str((ctx.parsed.get("command") or {}).get("marshal") or "")
            if _lead:
                from backend.display_names import humanize_entity_name as _shown_name
                # (the review: "… took it" was said of an order refused, or still
                # waiting on his question — said only of one carried out)
                _took = (ctx.result.get("success") is not False
                         and not _result_carries_question(ctx.result))
                _who = (f"{_shown_name(_lead)} took it." if _took
                        else f"it was for {_shown_name(_lead)} alone.")
                ctx.result["message"] = (
                    f"{(ctx.result.get('message') or '').strip()}\n\n"
                    f"(The {_army['army']}: this is one man's order, not one for each corps — "
                    f"{_who})").strip()
    return _NEXT_STAGE


def _command_riders(ctx: CommandContext):
    """Stage 11 of `execute_command`: What rides the result: parser warnings
    and the typo note, the CR-7-3 relay, CR-5's notes and first-use hint."""
    from backend.commands import relay as _relay
    from backend.commands.delegation import maybe_delegation_hint
    # ════════════════════════════════════════════════════════════
    # CR-2: parser warnings (sequential-order drop note, non-standard
    # marshal note) were computed and then never surfaced — append them
    # to the player-visible message ("every input gets a response").
    # Sits BEFORE the early-return checks so diplomatic dialogues and
    # popup paths carry the note too. (Until CR-7-3 this comment claimed
    # the sequel note "re-surfaces if the reissued/proceeded command
    # re-parses" — measured FALSE on all three objection answers; the
    # relay below stashes the tail and re-judges it when the answer lands.)
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("success") and ctx.parsed.get("warning"):
        ctx.result["message"] = (
            f"{ctx.result.get('message') or ''}\n\n"
            f"Berthier: \"{ctx.parsed['warning']}\""
        ).strip()

    # FA slice 7 review round (R1-10 / R3-6): a REFUSED repaired order
    # still says what was assumed — "Ney, atack Lorraine" was refused
    # about a word the player never typed. Question-bearing results
    # (objections, clarifications) keep their own voice.
    elif (not ctx.result.get("success") and ctx.parsed.get("typo_note")
            and not _result_carries_question(ctx.result)):
        ctx.result["message"] = (
            f"{ctx.result.get('message') or ''}\n\n"
            f"Berthier: \"{ctx.parsed['typo_note']}\""
        ).strip()

    # ════════════════════════════════════════════════════════════
    # CR-7-3 — THE RELAY (backend/commands/relay.py). A dropped tail
    # rides EVERY arm of this response as `dropped_sequel` +
    # `relay_kind` + `relay_note`, and is handed back for the player's
    # seal (`relay_command`) only when sending it now is coherent. On a
    # question arm (objection / clarification / interrupt) it is
    # stashed for exactly one command's life and re-judged against the
    # LIVE state when the answer lands — the production comment that
    # used to sit at the `warning` block above claimed the note
    # "re-surfaces if the reissued/proceeded command re-parses";
    # measured false on all three objection answers (`insist` /
    # `trust` / `compromise` is a different utterance and never
    # re-parses the compound). Computed here, and again after a CR-4
    # focus reissue below, because the reissue rebinds both `parsed`
    # and `result`.
    # ════════════════════════════════════════════════════════════
    ctx._relay_obj = None

    def _stamp_relay():
        _tail = ctx.parsed.get("dropped_sequel") if isinstance(ctx.parsed, dict) else None
        if not _tail:
            ctx._relay_obj = None
            return
        _cmd = ctx.parsed.get("command") or {}
        # CQ-8 / CQ-38 (Score Finish Step 7 slice 5a): THE SECOND NAME IS
        # HEARD. The parser's own sentence ends "<second>'s own waits behind
        # it."; what became of him is said in its place, so the player reads
        # ONE remark: a man the muster already counts as marching (or whose
        # rente would change nothing) is acknowledged in one clause and NOT
        # relayed (the rule BUG_FIXES CQ-8 decided); otherwise his own order
        # rides the relay below for the player's seal, priced.
        _second_man = (ctx.parsed.get("second_marshal")
                       if ctx.parsed.get("dropped_sequel_kind") == "second_name" else None)
        _second_lead = ctx.parsed.get("second_marshal_lead") or _cmd.get("marshal") or ""
        _others = _relay.second_name_others_clause(
            ctx.result, ctx.parsed.get("second_marshal_others") if _second_man else None)
        _relay_second, _chain_count, _spliced = _second_man, 1, True
        if _second_man:
            _tail_action = _relay._tail_reading(parser, _tail, ctx.llm_game_state)["action"]
            _unneeded = _relay.second_name_unneeded(
                world, _second_man, _tail_action, ctx.result, _second_lead)
            # CC-X17: every further name that needs his own order rides the
            # line in turn ("Davout and Soult, fortify" — each Enter gives the
            # first his order and hands the rest back); a man the muster
            # counts is still one clause, never on the line. Before this the
            # relay carried ONE tail and the third man was only named.
            _further = list(ctx.parsed.get("second_marshal_others") or [])
            _needing = [n for n in _further if not _relay.second_name_unneeded(
                world, n, _tail_action, ctx.result, _second_lead)]
            _names = ([] if _unneeded else [_second_man]) + _needing
            _chain = (_relay.second_name_chain(_tail, _second_man, _names)
                      if _names else None)
            if _chain is not None:
                _others = _relay.second_name_others_clause(
                    ctx.result, [n for n in _further if n not in _needing])
                if _unneeded:
                    # He marches already; the next name takes his place.
                    _relay.splice_second_name(ctx.result, _second_man, _unneeded + _others)
                    _others, _spliced = "", False
                _tail, _relay_second, _chain_count = _chain, _names[0], len(_names)
            elif _unneeded:
                _relay.splice_second_name(ctx.result, _second_man, _unneeded + _others)
                ctx._relay_obj = None
                return
        _question = (_result_carries_question(ctx.result)
                     or bool(ctx.result.get("pending_objection"))
                     or bool(ctx.result.get("pending_interrupt")))
        # A marshal-less head ("scout Swabia, then fortify") is executed
        # by whoever the executor chose; the relayed tail is re-addressed
        # to THAT man, never left bare for a second "which marshal?".
        _who = _cmd.get("marshal") or (ctx.result.get("marshal")
                                       if isinstance(ctx.result.get("marshal"), str)
                                       else None)
        if not _who:
            # An auto-assigned order carries the actor on its first event
            # (measured: a marshal-less `scout Swabia` returns no `marshal`
            # key and `events[0]["marshal"] == "Soult"`).
            _first = (ctx.result.get("events") or [None])[0]
            if isinstance(_first, dict) and isinstance(_first.get("marshal"), str):
                _who = _first["marshal"]
        _supports = bool(_second_man and ctx.parsed.get("second_marshal_supports"))
        ctx._relay_obj = _relay.build_relay(
            world, parser, ctx.llm_game_state, tail=_tail,
            marshal_name=_who, head_action=_cmd.get("action"),
            result=ctx.result, question=_question,
            # CQ-8 / CQ-38: the second man's own order (not his support of
            # the first) stands on its own — the first's refusal does not
            # cancel it.
            independent=bool(_second_man) and not _supports)
        # CQ-8: the second man's own order says what it is and its price.
        if _second_man and ctx._relay_obj.get("relay_kind") == "ready":
            ctx._relay_obj["relay_note"] = _relay.second_name_relay_note(
                world, _relay_second, ctx._relay_obj.get("relay_command") or _tail,
                spliced=bool(ctx.result.get("success")) and _spliced,
                count=_chain_count) + _others
        elif _second_man and ctx._relay_obj.get("relay_kind") == "refused_head":
            ctx._relay_obj["relay_note"] = ctx._relay_obj["relay_line"] = (
                _relay.second_name_refused_note(
                    _second_lead or (_who or "the first"), _second_man, _tail))
        elif _second_man and _others:
            ctx._relay_obj["relay_note"] = ctx._relay_obj["relay_note"] + _others
        _relay.attach(ctx.result, ctx._relay_obj)
        _relay.append_note(ctx.result, ctx._relay_obj, standalone=False)
        if ctx._relay_obj["relay_kind"] == "question":
            _relay.stash(world, ctx._relay_obj, _who, _cmd.get("action"))
    ctx._stamp_relay = _stamp_relay

    ctx._stamp_relay()

    # ════════════════════════════════════════════════════════════
    # CF-4 — THE REMEDY (backend/commands/remedy.py). A refusal whose
    # remedy is one known verb carries it as `remedy_command` (the
    # producer stamped it); the refused order is stashed for one
    # command's life. When THIS command is that remedy, sent unchanged,
    # and it went out, the order is re-offered once on the relay's own
    # keys — never beside a compound's relay, which keeps the line.
    # ════════════════════════════════════════════════════════════
    def _stamp_remedy():
        from backend.commands import remedy as _rem
        if not isinstance(ctx.result, dict):
            return
        typed = str(getattr(ctx.request, "command", "") or "")
        if ctx.result.get("remedy_command") and not ctx.result.get("success"):
            if ctx.result.pop("remedy_reoffer", True):
                _rem.stash(world, ctx.result["remedy_command"], typed)
            return
        carried = getattr(ctx, "_carried_remedy", None)
        if (carried and ctx.result.get("success") and ctx._relay_obj is None
                and _rem.is_the_remedy(carried, typed)):
            reoffer = _rem.reoffer_relay(carried)
            _relay.attach(ctx.result, reoffer)
            _relay.append_note(ctx.result, reoffer, standalone=True)
    ctx._stamp_remedy = _stamp_remedy

    ctx._stamp_remedy()

    # CR-5: a cautious delegation executed as an observe-first order —
    # append the character-naming soft note (§6.3c legibility) so the
    # player sees WHY the marshal scouted and can press the assault. Note
    # only on a SUCCESSFUL scout (a failed reissue makes "will reconnoiter"
    # false).
    if ctx._cautious_note and isinstance(ctx.result, dict) and ctx.result.get("success"):
        # CR-5b: a live-only, register-passed spoken flavor PREFIX leads the
        # deed-note ("the game heard me" -> then WHY he scouted). When the
        # prefix is None (mock / absent / register-dropped) only the shipped
        # note shows — no double-narration (delegation.resolve_live_cautious_
        # prefix owns that decision; there is no deterministic cautious floor).
        _cautious_tail = (
            f"{ctx._cautious_flavor_prefix}\n\n{ctx._cautious_note}"
            if ctx._cautious_flavor_prefix else ctx._cautious_note)
        ctx.result["message"] = (
            f"{(ctx.result.get('message') or '').strip()}\n\n{_cautious_tail}"
        ).strip()

    # CR-5b: the AGGRESSIVE arm's spoken flavor (register-passed live line
    # or the deterministic floor) rides the pursue-order response. Attach
    # ONLY on the non-modal success path: SKIP every modal shape the reissued
    # PURSUE can raise — the bad-odds confirm (requires_input /
    # pending_interrupt) AND a strategic/tactical objection (pending_objection
    # / awaiting_response, e.g. a fog-driven MILD->MODERATE on the PURSUE) —
    # so guardrail (c)'s ONE-modal legibility surface stays uncluttered
    # (§6.3), and skip failures. Purely cosmetic — never touches the resolved
    # order (Golden Rule 6).
    if (ctx._aggressive_flavor and isinstance(ctx.result, dict)
            and ctx.result.get("success")
            and not ctx.result.get("requires_input")
            and not ctx.result.get("pending_interrupt")
            and not ctx.result.get("pending_objection")
            and not ctx.result.get("awaiting_response")):
        ctx.result["message"] = (
            f"{(ctx.result.get('message') or '').strip()}\n\n{ctx._aggressive_flavor}"
        ).strip()

    # CR-5 §6.7 first-use hint — surfaced (and latched) at the point it
    # actually rides a response, for BOTH the cautious and aggressive arms,
    # on success OR failure. LATCH-ON-SURFACE (audit fix): maybe_delegation_
    # hint() sets the once-per-campaign flag only here where it hands back the
    # copy, so a first-ever delegation whose reissued order is REJECTED (not
    # at war / no AP / marshal broken) still teaches the affordance instead of
    # silently consuming the flag. The ASK arm surfaced its own hint and
    # returned early, so it never reaches here.
    if ctx._delegation_arm_ran and isinstance(ctx.result, dict):
        _tail_hint = maybe_delegation_hint(world)
        if _tail_hint:
            ctx.result["message"] = (
                f"{(ctx.result.get('message') or '').strip()}\n\n{_tail_hint}"
            ).strip()
    return _NEXT_STAGE


def _command_executor_recovery(ctx: CommandContext):
    """Stage 12 of `execute_command`: No marshal named: the CR-4 focus reissue,
    CX3-X2, the CR-2 marshal choice, Berthier."""
    from backend.commands import relay as _relay
    from backend.commands.clarification import (
        build_marshal_choice_clarification,
        destination_refusal,
        register_pending_clarification,
    )
    from backend.commands.context_carryover import try_focus_reissue
    # ════════════════════════════════════════════════════════════
    # BERTHIER EXECUTOR RECOVERY: Catch "Marshal 'None' not found"
    # This happens when a valid action is parsed but no marshal was
    # identified (e.g., "move to Belgium" without naming a marshal).
    # CR-2: upgraded to the one-question marshal-choice clarification
    # ("Which marshal shall march to Belgium, Sire?") with reissue
    # options; Berthier prose remains the no-candidate fallback.
    # ════════════════════════════════════════════════════════════
    if not ctx.result.get("success") and "Marshal 'None' not found" in (ctx.result.get("message") or ""):
        # CR-4: PERSISTENT COMMAND FOCUS — a bare specific order ("hold",
        # "move to Vienna") defaults to the marshal the player is already
        # commanding instead of re-asking. Only fires at this seam (the
        # missing-executor case), so it never overrides an explicitly-
        # addressed marshal or a general/auto-assign order; falls through
        # to the CR-2 clarification when no eligible focus exists.
        focus_handled = False
        if ctx.parsed.get("success"):
            focus_outcome = try_focus_reissue(
                world, parser, executor, ctx.parsed, ctx.command_text,
                game_state, ctx.llm_game_state)
            if focus_outcome is not None:
                _before_focus = ctx.command_text
                ctx.parsed, ctx.command_text, ctx.result = focus_outcome
                print(f"[FOCUS] Reissued bare order to "
                      f"{ctx.parsed.get('command', {}).get('marshal')}")
                _ptrace.note("carryover", "focus_reissue", _before_focus,
                             ctx.command_text,
                             marshal=ctx.parsed.get("command", {}).get("marshal"))
                _ptrace.decide("executor", "result", _ptrace.result_summary(ctx.result))
                focus_handled = True
                # CR-4 (audit): the parser-warning surfacing block ran
                # above on the OLD (failed) result, so the reissued
                # command's own warning (e.g. the sequential-clause drop
                # note) would be lost — re-surface it here so a focus
                # reissue matches an explicitly-addressed order.
                if ctx.result.get("success") and ctx.parsed.get("warning"):
                    ctx.result["message"] = (
                        f"{ctx.result.get('message') or ''}\n\n"
                        f"Berthier: \"{ctx.parsed['warning']}\""
                    ).strip()
                ctx._stamp_relay()  # CR-7-3: the reissue rebound parsed + result

        if not focus_handled:
            # CX3-X2: never ask "Which marshal?" about a place the map
            # lacks — the order's own refusal, free, no question staged.
            _no_such_place = (destination_refusal(world, ctx.parsed, executor)
                              if ctx.parsed.get("success") else None)
            if _no_such_place:
                _refused = build_base_response(
                    world, success=False, message=_no_such_place,
                    action_info={
                        "cost": 0,
                        "remaining": int(world.actions_remaining),
                        "turn_advanced": False,
                        "new_turn": None,
                    })
                _relay.attach(_refused, ctx._relay_obj)
                _relay.append_note(_refused, ctx._relay_obj, standalone=True)
                return _refused
            if ctx.parsed.get("success"):
                marshal_clarification = build_marshal_choice_clarification(
                    world, ctx.parsed, ctx.command_text)
                if marshal_clarification is not None:
                    marshal_clarification["clarification_registered"] = (
                        register_pending_clarification(
                            world, marshal_clarification, ctx.command_text))
                    print("[CLARIFICATION] Marshal-choice question -> frontend")
                    ctx._relay_question(marshal_clarification, ctx.parsed)  # CR-7-3
                    return _build_result_response(marshal_clarification, world)
            ctx.berthier_msg = parser.llm.generate_berthier_recovery(
                raw_command=ctx.command_text,
                game_state=ctx.llm_game_state,
                partial_parse={
                    "recognized_marshal": None,
                    "recognized_target": ctx.parsed.get("command", {}).get("target"),
                    "raw_input": ctx.command_text,
                },
                skip_llm=bool(ctx.parsed.get("llm_error")),  # CR-3(c)
            )
            _recovery = build_base_response(
                world, success=False, message=ctx.berthier_msg,
                action_info={
                    "cost": 0,
                    "remaining": int(world.actions_remaining),
                    "turn_advanced": False,
                    "new_turn": None,
                })
            # CR-7-3 rule 4: the head found no marshal — the tail it
            # carried is named as not relayed, never lost in silence.
            _relay.attach(_recovery, ctx._relay_obj)
            _relay.append_note(_recovery, ctx._relay_obj, standalone=True)
            return _recovery
    return _NEXT_STAGE


def _command_question_returns(ctx: CommandContext):
    """Stage 13 of `execute_command`: A result carrying a question or a popup
    returns whole."""
    from backend.commands.clarification import register_pending_clarification
    # ════════════════════════════════════════════════════════════
    # CHECK FOR OBJECTION: If awaiting player choice, return full result
    # Tactical objections: state == "awaiting_player_choice"
    # Strategic objections (Phase M): pending_objection == True
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("state") == "awaiting_player_choice":
        print("[OBJECTION] TACTICAL OBJECTION - Returning full result to frontend")
        return _build_result_response(ctx.result, world)

    if ctx.result.get("pending_objection"):
        print("[OBJECTION] STRATEGIC OBJECTION (Phase M) - Returning full result to frontend")
        return _build_result_response(ctx.result, world)

    # ════════════════════════════════════════════════════════════
    # CHECK FOR CLARIFICATION: If awaiting clarification, return full result
    # CR-2: also register the question on the DialogueManager so the
    # player's next typed input can answer it (player path only — AI
    # commands never flow through this endpoint).
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("state") == "awaiting_clarification":
        ctx.result["clarification_registered"] = (
            register_pending_clarification(world, ctx.result, ctx.command_text))
        print("[CLARIFICATION] Returning clarification popup to frontend")
        return _build_result_response(ctx.result, world)

    # ════════════════════════════════════════════════════════════
    # CHECK FOR GLORIOUS CHARGE: If pending, return full result for popup
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("pending_glorious_charge"):
        print("GLORIOUS CHARGE PENDING - Returning full result to frontend")
        return _build_result_response(ctx.result, world)

    # ════════════════════════════════════════════════════════════
    # CHECK FOR STRATEGIC INTERRUPT: Blocked path, cannon fire popup
    # (Session 39: was missing — pending_interrupt dropped at response build)
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("pending_interrupt"):
        print("[INTERRUPT] STRATEGIC INTERRUPT - Returning full result to frontend")
        return _build_result_response(ctx.result, world)

    # ════════════════════════════════════════════════════════════
    # CHECK FOR CAPTURE CHOICE (Phase 6.2.E): Plunder or Secure popup
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("pending_capture_choice"):
        print("[CAPTURE] PLUNDER/SECURE CHOICE PENDING - Returning full result to frontend")
        # IGR-X7: this early-return's client route reads only the capture
        # keys — popping a queued popup here would discard it.
        return _build_result_response(ctx.result, world, drain_popups=False)

    # ════════════════════════════════════════════════════════════
    # CHECK FOR DIPLOMATIC DIALOGUE (Phase 8 Session 3)
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("diplomatic_dialogue") or ctx.result.get("awaiting_diplomatic_response"):
        print("[DIPLOMATIC] Diplomatic dialogue - Returning full result to frontend")
        return _build_result_response(ctx.result, world)

    # ════════════════════════════════════════════════════════════
    # Row FUN, FUN-B2: A KEY BATTLE WAITS for the player's card and words
    # (`battle_hand`) — the card rides the whole result; nothing was fought.
    # Non-draining: the client opens the battle window and reads no popup.
    # ════════════════════════════════════════════════════════════
    if ctx.result.get("battle_hand"):
        return _build_result_response(ctx.result, world, drain_popups=False)
    return _NEXT_STAGE


def _command_respond(ctx: CommandContext):
    """Stage 14 of `execute_command`: Live-mode feedback (Phase 5) and the
    response."""
    # ════════════════════════════════════════════════════════════
    # FEEDBACK GENERATION (Phase 5): Generate immersive feedback
    # Only for non-mock mode, successful player commands
    #
    # REQUIRED FIELDS FROM parser.parse() - see parser.py docstring:
    #   - parsed["mode"]: "mock" or "live"
    #   - parsed["strategic_score"]: 0-100 (picks a line of feedback TEXT only —
    #     WS-12: the model's number moves no morale, trust or attack)
    #   - parsed["ambiguity"]: 0-100 (controls clarity feedback)
    #
    # If these are missing, check parser.py return dict construction!
    # ════════════════════════════════════════════════════════════
    feedback = {}
    mode = ctx.parsed.get("mode", "mock")

    if mode != "mock" and ctx.result.get("success", False):
        from backend.ai.feedback import get_strategic_feedback, get_ambiguity_feedback

        # Get scores from parsed command
        strategic_score = ctx.parsed.get("strategic_score", 0)
        ambiguity_score = ctx.parsed.get("ambiguity", 0)
        print(f"[FEEDBACK DEBUG] mode={mode}, strategic_score={strategic_score}, ambiguity={ambiguity_score}")

        # Get marshal info - try result first, then parsed command
        marshal_name = ctx.result.get("marshal") or ctx.parsed.get("command", {}).get("marshal")
        if marshal_name:
            marshal = world.get_marshal(marshal_name)
            if marshal and marshal.nation == world.player_nation:
                personality = getattr(marshal, 'personality', 'balanced')

                # Generate feedback strings
                strategic_text = get_strategic_feedback(strategic_score, marshal_name)
                ambiguity_text = get_ambiguity_feedback(ambiguity_score, marshal_name, personality)

                if strategic_text:
                    feedback["strategic"] = strategic_text
                if ambiguity_text:
                    feedback["ambiguity"] = ambiguity_text

    # AO: a collective order that waited behind a member's question goes on
    # once a typed answer settled it (the popup roads resume in their own
    # handlers; `resume` stands down while any question still waits).
    if getattr(world, "_pending_group", None) is not None and not _result_carries_question(ctx.result):
        from backend.commands import group_orders as _group
        _group.merge_into_result(ctx.result, _group.resume(
            world, game_state, parser, executor, ctx.llm_game_state), world)
    response = _build_command_response(ctx.result, world, feedback)
    _apply_command_result_layers(response, ctx.result, world)
    return response


@app.get("/status")
def get_status():
    """Get current game status — Berthier's Intelligence Report (Session 34A)."""
    from backend.intel_report import generate_intel_report
    from backend.game_logic.war_status import build_active_wars
    report = generate_intel_report(world)
    report["game_state"] = world.get_filtered_game_state_summary()
    report["active_wars"] = build_active_wars(world)
    _attach_nation_identity_overrides(report, world)   # NA-6 §11.8 stage 3
    return report


# ============================================================
# DISOBEDIENCE SYSTEM API ENDPOINTS (Phase 2)
# ============================================================

@app.get("/pending_objection")
def get_pending_objection():
    """
    Get the current pending objection if any.

    Returns objection details including:
    - marshal: Name of objecting marshal
    - message: The objection message
    - severity: How serious the objection is
    - choices: Available responses (trust, insist, compromise)
    - alternative: Marshal's suggested alternative (if any)
    """
    if world.pending_objection is None:
        return {
            "has_pending": False,
            "message": "No pending objection"
        }

    objection = world.pending_objection
    from backend.display_names import ACTION_DISPLAY
    trigger = objection.get("trigger")
    return {
        "has_pending": True,
        "marshal": objection.get("marshal"),
        "message": objection.get("message"),
        "severity": int(objection.get("severity", 0.5) * 100),  # int % for Godot — no raw floats
        "type": objection.get("type", "major"),
        "trigger": trigger,
        "trigger_display": ACTION_DISPLAY.get(trigger, (trigger or "").replace("_", " ")) if trigger else "",
        # ACH-X9: the one list. It read `alternative`, a key no producer
        # writes (CA9's missed copy), so it never named a real compromise.
        "choices": tactical_objection_answers(objection),
        "alternative": objection.get("suggested_alternative") or objection.get("alternative"),
        # S14E-X161: the parse echo, without the parser's 0..1 `confidence`.
        "original_order": _without_floats(objection.get("original_order"))
    }


@app.get("/marshal_petition")
def get_marshal_petition():
    """PC15-10 B1 "The Antechamber" (PETITION_POPUP_REVISIT_SPEC §4 F1 item 3):
    the standing marshal petition, served ON DEMAND — the rail row's button
    and the Generals card's chip open it into the same dialog, answered at
    the same `POST /marshal_petition_response`. Affordability is re-derived
    at the moment it is served (the IGR-1 rule); a card whose grievance has
    cooled is retired here and says so rather than being handed over."""
    from backend.display_names import humanize_entity_name
    from backend.game_logic.jealousy import (
        _petition_speaker, _retire_pending_petition, petition_is_still_live,
        petition_retirement_reason, refresh_petition_affordability,
        retire_petition)
    world = game_state["world"]
    petition = getattr(world, "pending_marshal_petition", None)
    if not isinstance(petition, dict):
        return {"success": True, "petition": None,
                "message": "No marshal waits upon you, Sire."}
    if not petition_is_still_live(petition, world):
        # B2 (F2): the one retirement, with its receipt — and the answer
        # names why, not only who.
        clause = retire_petition(
            world, petition, petition_retirement_reason(petition, world))
        return {"success": True, "petition": None,
                "message": f"The moment has passed — {clause}"}
        speaker = _petition_speaker(petition)
        _retire_pending_petition(world, petition)
        return {"success": True, "petition": None,
                "message": (f"The moment has passed — "
                            f"{humanize_entity_name(speaker)} no longer "
                            f"presses the matter.")}
    return {"success": True,
            "petition": refresh_petition_affordability(petition, world)}


class ConferTitleRequest(BaseModel):
    marshal: str


@app.post("/confer_title")
def confer_title(request: ConferTitleRequest):
    """Row MC: confer the title of victory standing in the Emperor's gift for
    a marshal (its price in authority at the buy's recency; the seniors it
    passes over remember it). The Generals card's chip sends it."""
    try:
        if world.game_over:
            return build_base_response(
                world, success=False, message="The war is over.",
                game_over=True, victory=world.victory)
        from backend.game_logic.precedence import confer_title as _confer_title
        result = _confer_title(world, str(request.marshal or ""))
        return _build_result_response(result, world)
    except Exception as e:
        _errors.report(e, "main.confer_title: the route", every=True)
        return build_base_response(
            world, success=False, message="The title could not be conferred.",
            **_errors.debug_fields(e, "main.confer_title: the route", DEBUG_MODE))


@app.post("/marshal_petition_response")
def marshal_petition_response(request: MarshalPetitionResponse):
    """Answer the pending marshal petition (Jealousy v3.2 §0.2 item 10).

    One endpoint for all four petition kinds: jealousy_confrontation,
    rivalry_confrontation, fontainebleau, war_weary. The petition's
    options list defines the valid choice ids; effects are applied by
    jealousy.handle_petition_response (war_weary may re-execute the
    stored declare-war command through the standard executor).
    """
    try:
        if world.game_over:
            return build_base_response(
                world, success=False, message="The war is over.",
                game_over=True, victory=world.victory)
        from backend.game_logic.jealousy import handle_petition_response
        result = handle_petition_response(
            world, request.choice, executor=executor, game_state=game_state)
        # Forward the WHOLE result: a war_weary "we march" re-runs declare-war
        # through the executor, which can raise a follow-on diplomatic_dialogue
        # / ally_entry_preview / awaiting_diplomatic_response. The old
        # hand-forward kept only battle_report + marshal_petition and dropped
        # those, stranding the ally-entry decision. build_base_response runs
        # popup passthroughs; marshal_petition + battle_report ride `extra`.
        # FA-N1: jealousy's petition docks (the confrontation rebuke, the
        # rivalry arms, the Fontainebleau refusal, the war-weary march —
        # the shadow promise RAISES trust) lower trust on the marshal the
        # petition names AND on the men beside him, and this endpoint never
        # asked. Every player marshal is put to the checker (idempotent —
        # the latch, the cooldown and one-live-question rule are its own);
        # the question rides the response the way /command's does.
        from backend.commands.disobedience import stage_redemption
        if isinstance(result, dict):
            for _petitioned in world.get_player_marshals():
                stage_redemption(world, _petitioned, result=result)
        # `_build_result_response` forwards `redemption_event` + `state` and
        # the checker wrote `world.pending_redemption` at generation, so no
        # separate include step is needed here (measured: a second call was
        # inert under mutation and is not made).
        response = _build_result_response(result, world)
        return response
    except Exception as e:
        _errors.report(e, "main.marshal_petition_response: the route", every=True)
        import traceback
        traceback.print_exc()
        return build_base_response(
            world, success=False, message=f"Error: {str(e)}",
            **_errors.debug_fields(e, "main.marshal_petition_response: the route", DEBUG_MODE))


def _execute_through_the_day(parsed):
    """Row BA (BA-3): the ONE door an order passes on its way to the executor.

    An order that is a word of an open day of battle
    (`battle_day.classify_word`: an attack on the day's enemy, the lead's
    defend, a corps ordered up, the lead's retreat on a defended day) is LENT
    the actions its gates ask for and every one is taken back — a word costs
    points, never an action. Any other order runs as it always did. Either
    way `battle_day.settle` lets the enemy answer where a day now awaits him
    and writes the day onto the result. Off the served road, and with the
    day's seam down, this is `executor.execute` and nothing else."""
    from backend.game_logic import battle_day as _day
    word = _day.classify_word(world, parsed)
    if word is None:
        result = executor.execute(parsed, game_state)
        _day.settle(world, game_state, executor, result)
        return result
    with _day.lending(world, word) as meter:
        result = executor.execute(parsed, game_state)
    _day.settle(world, game_state, executor, result, word=word, spent=int(meter["spent"]))
    return result


def _answer_through_the_day(choice: str):
    """Row BA (BA-3): an objection a day's word raised is answered on the
    day's account — the same lend, the same points."""
    from backend.game_logic import battle_day as _day
    # The parked word is the QUESTIONER's own (the tactical or the strategic
    # road's objection): another marshal's objection is no word of the day.
    asker = _day.questioner(world)
    # ...and only a word THIS objection parked (BA3-X6): one the muster's
    # question parked is not answered here, and what the chosen answer runs —
    # the order as given, his alternative, the middle ground — is what the
    # day then tells.
    word = _day.pending_word(world, marshal=asker, by="objection") if asker else None
    if word is None:
        result = executor.handle_objection_response(choice, game_state)
        if isinstance(result, dict):
            _day.settle(world, game_state, executor, result)
        return result
    word = _day.the_word_that_runs(world, word, _day.what_the_answer_runs(world, choice))
    with _day.lending(world, word) as meter:
        result = executor.handle_objection_response(choice, game_state)
    if isinstance(result, dict):
        _day.settle(world, game_state, executor, result, word=word,
                    spent=int(meter["spent"]), answered=True)
    return result


def _interrupt_through_the_day(marshal_name: str, respond):
    """Row BA (BA-3): a marshal's own question raised by a day's word (the
    muster's "Commit the Attack?") is answered on the day's account — the
    same lend, the same points. `respond` runs the interrupt's answer."""
    from backend.game_logic import battle_day as _day
    word = _day.pending_word(world, marshal=marshal_name, by="question")
    if word is None:
        result = respond()
        if isinstance(result, dict):
            _day.settle(world, game_state, executor, result)
        return result
    with _day.lending(world, word) as meter:
        result = respond()
    if isinstance(result, dict):
        _day.settle(world, game_state, executor, result, word=word,
                    spent=int(meter["spent"]), answered=True)
    return result


class BattleDayWord(BaseModel):
    """Request model for a day's word that is no order."""
    enemy: str
    word: str  # 'stand', 'break_off' or 'leave_it'


@app.get("/battle_day")
def get_battle_day():
    """Row BA (BA-3): every day of battle still open, as the table reads it —
    the purses, whose word it is, the chips, and the tableau of his last
    clash when the table has not shown it. A day that awaits HIM by a road
    that did not carry his answer is answered here first
    (`battle_day.caught_up`); otherwise it reads and changes nothing."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    try:
        from backend.game_logic import battle_day as _day
        owed = _day.awaits_him(world)
        days = _day.caught_up(world, game_state, executor)
        if owed:
            _bump_state_epoch()      # he has answered: the board changed under a GET
        return {"success": True, "days": days}
    except Exception as e:
        _errors.report(e, "main.get_battle_day", every=True)
        return {"success": False, "error": str(e),
                **_errors.debug_fields(e, "main.get_battle_day", DEBUG_MODE)}


@app.post("/battle_day/word")
def post_battle_day_word(request: BattleDayWord):
    """Row BA (BA-3): a word of an open day that is no order — to stand, to
    break off a day we opened, to leave the rest of it to the lead. The words
    that ARE orders go through `/command`, as every order does."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    try:
        from backend.game_logic import battle_day as _day
        _waits = _a_battle_waits_refusal()     # FUN-B2: a battle waits for the player's word
        if _waits is not None:
            return _waits
        out = _day.say(world, str(request.enemy or ""), str(request.word or "").lower(),
                       game_state, executor)
        extra = {k: out[k] for k in ("battle_day", "battle_diorama") if out.get(k)}
        # NON-draining (the PC15-10 census): the client routes this answer to
        # the table, not through the popup queue — a popup popped here would
        # die unread; it rides the next /command.
        response = build_base_response(
            world, success=bool(out.get("success")), message=str(out.get("message") or ""),
            action_info=world.get_action_info(0), include_popup_passthroughs=False, **extra)
        _fill_popup_keys_without_draining(response)
        if isinstance(out.get("_carry"), dict):
            # "Leave it to him": what the lead's own clash left to ask (a
            # captured town's choice, a charge, the report) rides this answer —
            # the allowlist the interrupt roads use; the day's own tableau wins.
            from backend.commands.strategic import _carry_combat_fields
            _carry_combat_fields(response, out["_carry"])
            response["events"] = _events_for_wire(response.get("events"))
            if extra.get("battle_diorama"):
                response["battle_diorama"] = extra["battle_diorama"]
        return response
    except Exception as e:
        _errors.report(e, "main.post_battle_day_word", every=True)
        return build_base_response(
            world, success=False, message=f"The word was not taken: {e}",
            **_errors.debug_fields(e, "main.post_battle_day_word", DEBUG_MODE))


class BattleHandAnswer(BaseModel):
    """Request model for the player's answer to a battle that waits for him
    (row FUN, Session FUN-B2)."""
    action: str                      # 'look', 'fight', 'word', 'leave' or 'cancel'
    card: Optional[dict] = None      # {seats: {corps: place}, weight, mode}
    word: Optional[dict] = None      # {word, part}
    battle_id: Optional[str] = None  # FUN-B4: the battle the answer is for (the block's own)


def _a_battle_waits() -> bool:
    from backend.game_logic import battle_hand as _hand
    return _hand.waits(world)


def _the_turn_goes_on(battle_id: str) -> dict:
    """Row FUN, FUN-B4 ("the hand on the defence"): after the last word of a
    battle that came in the turn, End Turn is pressed again — through the one
    door a typed End Turn takes (`_execute_through_the_day` → `executor.
    execute`: the same depth, the same gates; the turn is fought ahead again
    with every hand filed) — and its reply is built as /command builds an End
    Turn's: the next battle's card or a question the turn raised (stage 13,
    `_command_question_returns` itself), or the turn (`_command_respond`:
    `_build_command_response` and `_apply_command_result_layers` — the fog,
    the floats, the popups). The history line, the transcript and the
    take-back's mark were written once, at the first press."""
    from types import SimpleNamespace

    from backend.game_logic import battle_hand as _hand
    record = getattr(world, "_turn_hands", None)
    command = dict((record or {}).get("command") or {"action": "end_turn"})
    parsed = {"success": True, "command": command,
              "raw_input": str(command.get("raw_command") or "end turn")}
    result = _execute_through_the_day(parsed)
    if not isinstance(result, dict):
        result = {"success": False, "message": "The turn could not go on."}
    # Stage 13's own early returns, read off this End Turn's result: the next
    # battle's card — or a question the turn raised (a capture choice when an
    # occupation completes in the night, a blocked march, a dialogue), returned
    # whole as a typed End Turn returns it.
    question = _command_question_returns(
        SimpleNamespace(result=result, command_text=parsed["raw_input"]))
    if question is not _NEXT_STAGE:
        if not result.get("battle_hand"):                # the turn itself ran
            _take_back.forget("turn")
        # kept for a lost reply — the next battle's card too: it carries the end of
        # the battle just given (`battle_hand_done`), which would otherwise go unseen
        _hand.keep_reply(world, battle_id, question)
        return question
    _take_back.forget("turn")
    response = _build_command_response(result, world, {})
    _apply_command_result_layers(response, result, world)
    _hand.keep_reply(world, battle_id, response)
    return response


def _a_battle_waits_refusal():
    """Row FUN, FUN-B2: the refusal of every road that could fight, spend or
    save while a battle waits for the player's word — or None when none waits.
    It carries the card again, so a client that lost the window is shown it."""
    from backend.game_logic import battle_hand as _hand
    if not _hand.waits(world):
        return None
    refusal = _hand.refusal(world)
    return _refusal_response(world, message=str(refusal.pop("message", "")),
                             **{k: v for k, v in refusal.items() if k != "success"})


@app.post("/battle_hand")
def post_battle_hand(request: BattleHandAnswer):
    """Row FUN, FUN-B2 ("the order of battle and the hand"): the player's
    answer to the key battle that waits for him — the card re-laid (`look`),
    `fight`, a `word` at a stop, `leave` it to the lead, or `cancel` the
    attack while it is still a card.

    Nothing is applied until the day has been fought AHEAD to its end
    (`battle_hand`): then the real attack runs ONCE through the one executor
    with the whole hand, and its result is returned as the muster's "Commit the
    Attack" returns its battle (`/strategic_response`) — whole, non-draining,
    with the tail and the list that waited on it carried on."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    try:
        from backend.game_logic import battle_hand as _hand
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.", game_over=True, victory=world.victory)
        out = _hand.answer(world, game_state, executor._combat,
                           {"action": request.action, "card": request.card, "word": request.word,
                            "battle_id": request.battle_id})
        if "refused" in out:
            # FUN-B4: a last answer sent again after its turn was applied (the
            # reply was lost on the way) is given that turn's reply again
            _kept = _hand.kept_reply(world, request.battle_id)
            if _kept is not None:
                return _kept
            _block = _hand.current_block(world)
            return _refusal_response(world, message=str(out["refused"]),
                                     **({"battle_hand": _block} if _block else {}))
        if "turn" in out:
            # FUN-B4: the last word of a battle that came in the turn — the turn goes on
            return _the_turn_goes_on(str(out.get("battle_id") or ""))
        if "block" in out:
            response = build_base_response(
                world, success=True, message=str(out["block"].get("message") or ""),
                action_info=world.get_action_info(0), include_popup_passthroughs=False,
                battle_hand=out["block"])
            _fill_popup_keys_without_draining(response)
            return response
        if "cancelled" in out:
            result = {"success": True, "no_action_cost": True, "battle_called_off": True,
                      "message": str(out["cancelled"])}
        else:
            # the day is fought ahead to its end: the battle itself, applied — and
            # it closes the take-back (a card laid again or called off does not)
            _take_back.forget()
            result = _execute_through_the_day({"success": True, "command": out["run"]})
            if _hand.waits(world):
                # the order was refused before it reached the field (it cannot be,
                # with nothing else allowed to act meanwhile): the card is let go
                _hand.clear(world)
        response = _build_result_response(result, world, drain_popups=False)
        # the tail that waited behind the battle, and the list it stood in, go on
        from backend.commands import relay as _relay
        _attach_answered_relay(response, result, _relay.pop(world))
        from backend.commands import group_orders as _group
        _group.attach(response, _group.resume(
            world, game_state, parser, executor, get_llm_game_state()), world)
        response["events"] = _events_for_wire(response.get("events"))
        return response
    except Exception as e:
        # (FUNB2-34: the machine's own text stood on the battle's panel, and the
        # reply carried no card — the window closed on a battle that still waited)
        _errors.report(e, "main.post_battle_hand", every=True)
        from backend.game_logic import battle_hand as _hand
        _block = _hand.current_block(world)
        _resp = build_base_response(
            world, success=False, message="The game could not take that answer.",
            include_popup_passthroughs=False,
            **({"battle_hand": _block} if _block else {}),
            **_errors.debug_fields(e, "main.post_battle_hand", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.post("/respond_to_objection")
def respond_to_objection(request: ObjectionResponse):
    """
    Respond to a marshal's objection.

    Args:
        request: ObjectionResponse with 'choice' field
            - 'trust': Accept marshal's judgment/alternative
            - 'insist': Override marshal and execute original order
            - 'compromise': Find middle ground (if available)

    Returns execution result after choice is processed.
    """
    try:
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.",
                game_over=True, victory=world.victory)
        _waits = _a_battle_waits_refusal()     # FUN-B2: a battle waits for the player's word
        if _waits is not None:
            return _waits
        return _respond_to_objection_sync(request.choice)
    except Exception as e:
        _errors.report(e, "main.respond_to_objection: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.respond_to_objection: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


def _attach_answered_relay(response: dict, result: dict, pending: Optional[dict]) -> None:
    """CR-7-3 rule 5: the tail that waited behind a question, re-judged against
    the LIVE state now that the answer has landed, and named again. A new
    question re-stashes it; anything else settles it (ready / moment /
    contradiction / refused head)."""
    if not pending:
        return
    if getattr(world, "_relay_let_go", None) is pending:
        world._relay_let_go = None   # CR-7-9: answered, so never "let go"
    from backend.commands import relay as _relay
    _question = (_result_carries_question(result)
                 or bool((result or {}).get("pending_objection"))
                 or bool((result or {}).get("pending_interrupt")))
    # ACH-F3 / ACH-X10: an answer refused with the objection kept (the pool
    # could not pay it; RS-5's refused Trust) answered nothing — the tail
    # waits on behind the question, never "the first did not go out".
    _kept = bool((result or {}).get("objection_kept"))
    relay = _relay.build_relay(
        world, parser, get_llm_game_state(), tail=pending["tail"],
        marshal_name=pending.get("marshal"), head_action=pending.get("head_action"),
        result=result or {}, question=_question or _kept, answered=not _kept)
    _relay.attach(response, relay)
    _relay.append_note(response, relay, standalone=True)
    if relay["relay_kind"] == "question":
        _relay.stash(world, relay, pending.get("marshal"), pending.get("head_action"))


def _respond_to_objection_sync(choice: str, carried_relay: Optional[dict] = None):
    """Shared objection-response assembly for the endpoint AND the W6-0 typed
    pending-question router — a typed "trust" must behave byte-identically to
    the objection popup's Trust button."""
    from backend.commands import relay as _relay
    _pending_relay = carried_relay if carried_relay is not None else _relay.pop(world)
    if _pending_relay is not None and getattr(world, "_relay_let_go", None) is _pending_relay:
        world._relay_let_go = None   # CR-7-9: consumed here, not let go
    try:
        # Handle the objection response through executor (row BA, BA-3: an
        # objection a day's word raised is answered on the day's account)
        result = _answer_through_the_day(choice)

        # Non-draining (verify-fleet correction, Aug 2026): this response can
        # now carry pending_capture_choice via the combat allowlist below,
        # and the capture route pre-empts every popup route in
        # _route_response_ui — a drained one-shot popup riding the same
        # response would be destroyed unread. Same convention as the
        # /command capture early-return (drain_popups=False).
        response = build_base_response(
            world,
            success=result.get("success", False),
            message=result.get("message", "Response processed"),
            events=result.get("events", []),
            objection_resolved=result.get("objection_resolved", True),
            choice=result.get("choice"),
            trust_change=result.get("trust_change", 0),
            authority_change=result.get("authority_change", 0),
            disobeyed=result.get("disobeyed", False),
            # DDB-41: Cancel withdrew the order at no cost.
            objection_withdrawn=bool(result.get("objection_withdrawn", False)),
            action_info=result.get("action_info", {}),
            strategic_reports=result.get("strategic_reports", []),
            include_popup_passthroughs=False,
        )
        _fill_popup_keys_without_draining(response)
        if result.get("battle_report"):
            response["battle_report"] = result["battle_report"]
        # SF-CL-1: the muster and the massed strength ride this road too.
        _copy_truthy_result_fields(response, result, ("muster_preview", "massed_strength"))
        # RE3-8 (RE-H, November 1, 2026): an answer the pool cannot pay is
        # refused with the objection KEPT and the roads still open named
        # (ACH-X10, `unpayable_answer_refusal`) — the message said them, the
        # reply dropped the keys, so a reader could not tell the refusal from
        # any other failed answer. Shown = offered: the two keys ride the reply.
        _copy_truthy_result_fields(response, result, ("objection_kept", "choices"))
        # Row BA (BA-3): the day as the answer left it.
        _copy_truthy_result_fields(response, result, ("battle_day",))
        # Row IC, Session 4 (IC-13): what the marshals said once the answer
        # let the order go on (an order over his task, exact orders).
        _copy_truthy_result_fields(response, result, ("voices",))

        # CA8-25 sibling (Aug 2026 health-check audit): the insist path
        # re-enters _execute_attack, which can produce a diorama and a
        # capture choice — this second hand-enumerated allowlist dropped
        # both. Carry the same combat allowlist the interrupt route uses.
        from backend.commands.strategic import _carry_combat_fields
        _carry_combat_fields(response, result)
        # CR-7-3: the tail that waited behind the objection, re-judged.
        _attach_answered_relay(response, result, _pending_relay)
        # AO: the army's order goes on once its member's question is answered
        # (`resume` stands down while any question still waits).
        from backend.commands import group_orders as _group
        _group.attach(response, _group.resume(
            world, game_state, parser, executor, get_llm_game_state()), world)
        # S14E-X194 (Golden Rule 2): the resumed column's events join the reply
        # AFTER `build_base_response` scrubbed it — scrub the merged list too.
        response["events"] = _events_for_wire(response.get("events"))

        # V2b: Defiance passthrough
        if result.get("defiance"):
            response["defiance"] = True
            response["defiance_action"] = result.get("defiance_action")
            response["defiance_outcome"] = result.get("defiance_outcome")
            # R7: Display-friendly versions for UI
            from backend.display_names import DEFIANCE_DISPLAY, DEFIANCE_OUTCOME_DISPLAY
            da = result.get("defiance_action", "")
            response["defiance_action_display"] = DEFIANCE_DISPLAY.get(da, da.replace("_", " ")) if da else ""
            do = result.get("defiance_outcome", "")
            response["defiance_outcome_display"] = DEFIANCE_OUTCOME_DISPLAY.get(do, do.replace("_", " ").title()) if do else ""
            response["berthier_text"] = result.get("berthier_text", "")
        # V2b: Authority event passthrough
        if result.get("authority_event"):
            response["authority_event"] = result["authority_event"]

        # Strategic interrupt: post-objection command may hit blocked path
        if result.get("pending_interrupt"):
            response["pending_interrupt"] = result["pending_interrupt"]
            response["requires_input"] = True

        # Redemption event: trust dropped to critical level (never after
        # the Fall — GE-1 verification round)
        if result.get("redemption_event") and not _war_is_over(world):
            response["state"] = "awaiting_redemption_choice"
            response["redemption_event"] = _redemption_for_the_wire(
                world, result["redemption_event"])
            world.pending_redemption = result["redemption_event"]
            print(f"[ALERT] REDEMPTION TRIGGERED for {result['redemption_event']['marshal']}")

        return response
    except Exception as e:
        _errors.report(e, "main._respond_to_objection_sync: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main._respond_to_objection_sync: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.post("/respond_to_diplomatic_dialogue")
async def respond_to_diplomatic_dialogue(request: dict):
    """Respond to a diplomatic dialogue from Talleyrand (Phase 8 Session 3).

    Args:
        request: dict with 'choice' field (int 1-based index or str keyword),
            optional 'action_params' (settlement Tier-2 affordances) and
            optional 'dialogue_id' (W6-0: the identity of the dialogue the
            popup rendered — a mismatch with the current top is refused).
    """
    try:
        if world.game_over:
            return build_base_response(
                world, success=False, message="The war is over.",
                game_over=True, victory=world.victory)
        return _respond_to_dialogue_sync(
            request.get("choice"),
            action_params=request.get("action_params"),
            dialogue_id=request.get("dialogue_id"),
        )
    except Exception as e:
        _errors.report(e, "main.respond_to_diplomatic_dialogue: the route", every=True)
        import traceback
        traceback.print_exc()
        return build_base_response(
            world, success=False, message=f"Error: {str(e)}",
            **_errors.debug_fields(e, "main.respond_to_diplomatic_dialogue: the route", DEBUG_MODE))


def _respond_to_dialogue_sync(choice, action_params=None, dialogue_id=None,
                              suppress_result_popup=False):
    """Shared dialogue-response assembly for the endpoint AND the W6-0 typed
    pending-question router — a typed "2" must behave byte-identically to the
    popup's option-2 button.

    ``suppress_result_popup`` is IGR-F's only divergence and is set by exactly
    one caller, ``POST /mailbox/respond``. Answering three letters in the
    letter-book would otherwise raise three ``proposal_result`` modals — the
    same storm this slice exists to kill, moved one surface downstream. The
    outcome still reaches the player in full on ``message``, which the
    letter-book's client handler prints to the terminal transcript.

    It ALSO suppresses the popup-queue drain (review finding [1]): this
    response's client handler discards popups, so draining would destroy them.
    Anything queued rides the player's next ``/command`` instead.
    """
    try:
        dialogue_before = world.pending_diplomatic_dialogue or {}
        # Row FUN, FUN-4: a free letter the player answers is his open letter
        # from here — a failed answer shows it again (the letter-book's own
        # inline answer keeps its rule: it never raises a modal).
        if not suppress_result_popup and (
                dialogue_id is None or dialogue_id == dialogue_before.get("dialogue_id")):
            from backend.game_logic import envoys as _envoys
            _envoys.mark_opened(dialogue_before)
        # IQ-7 review pass 3 (R3-10): the button route reads the court. A
        # choice that is FREE TEXT — not a digit, not an exact option id, not
        # an exact label — names courts and matters as a typed line does, so
        # it rides on as `raw_text` and the handler seam's court guard and
        # matter guard read it. Measured: `accept Switzerland's petition`
        # sent here with Portugal's letter current SIGNED PORTUGAL'S TREATY.
        # (No shipped caller sends free text: the Godot client sends 1-based
        # indexes, exact action ids and the bare words accept / reject /
        # counter; the playtest driver sends exact action ids.)
        from backend.commands.dialogue_routing import free_text_of_choice
        _free_text = (free_text_of_choice(dialogue_before, choice)
                      if action_params is None else None)
        # A BUTTON's call is byte-identical to the pre-pass-3 one: the
        # keyword rides only when there is free text to read.
        _read_the_court = ({"raw_text": _free_text}
                           if _free_text is not None else {})
        # Re-front Slice 2: structured settlement Tier-2 affordances (dials /
        # coverage edits / focus) ride on per-court rows + rail buttons and
        # carry `scope` / `nation` params the keyword path cannot express.
        result = executor.handle_diplomatic_dialogue_response(
            choice, game_state, action_params=action_params,
            dialogue_id=dialogue_id, **_read_the_court,
        )

        # PF-1 / D2: pass the handler's own text through instead of swallowing
        # it behind a literal "Response processed". Settlement failure arms
        # speak through `talleyrand_text` (in character) and `error_display`
        # (humanized reason) and may omit `message`; the old `.get` default
        # printed "Response processed" in red with no explanation.
        response = build_base_response(
            world,
            success=result.get("success", False),
            message=(
                result.get("message")
                or result.get("talleyrand_text")
                or result.get("error_display")
                or "Response processed"
            ),
            # IGR-F review [1]: a letter-book row answer must not DRAIN the
            # popup queue — its client handler throws popups away.
            include_popup_passthroughs=not suppress_result_popup,
        )
        if suppress_result_popup:
            _fill_popup_keys_without_draining(response)
        # PF-1 / D3: surface the failure fields so the client can render the
        # reason on a re-mounted dialogue instead of a silent no-op.
        # W6-0: `stale_dialogue` rides along so the client knows its rendered
        # dialogue was superseded (the current one is re-attached below).
        # Pass 3 (R3-10): the court / matter guards now speak on this route
        # too, so their flags ride along exactly as `/command` carries them.
        for failure_key in ("error", "error_display", "validation_error",
                            "validation_detail", "validation_error_index",
                            "stale_dialogue", "court_mismatch",
                            "matter_mismatch", "matter_family"):
            if result.get(failure_key) is not None:
                response[failure_key] = result[failure_key]
        # RE-R (BUG_FIXES RER-1): the answer beat's trigger — `moments.answer`
        # writes `moment_answered` on success alone and the client's seal
        # reads it off this response; the key never left the backend before.
        _copy_truthy_result_fields(response, result, ("moment_answered",))

        # Pass through diplomatic dialogue if a new one was generated
        if result.get("diplomatic_dialogue"):
            response["diplomatic_dialogue"] = _wire_dialogue(world, result["diplomatic_dialogue"])
        elif (result.get("success")
              and world.proposal_result_popup is None
              # IQ-7 (Sept 16, 2026): the first build above already POPPED
              # the handler's own popup off the world and delivered it as
              # `proposal_result` — so "the world slot is empty" no longer
              # means "the handler forgot". Minting here then REPLACED a real
              # result with a fallback labelled "Diplomatic Action" whose
              # outcome was derived from the message (a GRANTED client
              # petition read as REJECT; `offer_vassalage` measured the same
              # on the wire). A delivered result is final.
              and response.get("proposal_result") is None
              and not result.get("suppress_proposal_result_popup")
              and not suppress_result_popup):
            # PL-14 safety net: If dialogue concluded (no new dialogue pushed)
            # and handler forgot to set proposal_result_popup, create one from
            # the result message so it shows as a Godot popup, not terminal text.
            msg = result.get("message", "")
            if msg and not result.get("awaiting_diplomatic_response"):
                proposal_result = {
                    "target_nation": result.get(
                        "target_nation", dialogue_before.get("target_nation", "")
                    ),
                    # S14D-X49: the dispatch names its proposal, not "Diplomatic Action"
                    "proposal_type": _pending_proposal_type_display(result, dialogue_before),
                    "outcome": _derive_proposal_result_outcome(result),
                    "message": msg,
                    "feedback": "",
                    "decision_reason": result.get("decision_reason", ""),
                }
                # SR-2d (SR-2-X3, Score Mandate Chunk 2 exit): a RATIFIED
                # settlement rode this net as `Diplomatic Action` / `REJECT`
                # — the ratifier's result carries no proposal fields and its
                # sentence ("Settlement Ratified: …") holds none of the
                # accept words the message scan looks for, so the rail read
                # "Diplomatic Action Rejected" over a peace France had just
                # signed (IQ7-X4's mislabel, one road over). The net now
                # names the settlement and reads the outcome off the
                # ratification's own feedback, never off absent fields.
                _settled = _settlement_proposal_result_fields(result)
                if _settled:
                    proposal_result.update(_settled)
                if result.get("peace_ratification_summary"):
                    proposal_result["peace_ratification_summary"] = result[
                        "peace_ratification_summary"
                    ]
                world.proposal_result_popup = proposal_result
                # Rebuild response to pick up the newly-set popup.
                # The first build already ran _include_popup_passthroughs,
                # which POPS the winning popup off the queue and clears it
                # from the world — so anything it delivered is destroyed by
                # a naive rebind. Carry those keys across.
                #
                # Found on the NA-6 settlement-ratify path, where it made
                # the Proclamation 100% undeliverable: the card was popped
                # into `response`, the response was thrown away, and the
                # formation latch guarantees it can never fire again. The
                # bug is not NA-6-specific — it hits every popup type — so
                # the carry is generic.
                carried = _capture_popup_passthroughs(response)
                response = build_base_response(
                    world,
                    success=result.get("success", False),
                    message=result.get("message", "Response processed"),
                    include_popup_passthroughs=not suppress_result_popup,
                )
                if suppress_result_popup:
                    _fill_popup_keys_without_draining(response)
                _restore_popup_passthroughs(response, carried)

        _include_peace_ratification_summary(response, result)
        if result.get("settlement_result_feedback"):
            response["settlement_result_feedback"] = result["settlement_result_feedback"]
        if result.get("reopen_target"):
            response["reopen_target"] = result["reopen_target"]
        if result.get("must_reopen"):
            response["must_reopen"] = result["must_reopen"]
        if result.get("recovery_route"):
            response["recovery_route"] = result["recovery_route"]
        if result.get("war_detail_actionability"):
            response["war_detail_actionability"] = result["war_detail_actionability"]
        if result.get("terminal_recovery_copy"):
            response["terminal_recovery_copy"] = result["terminal_recovery_copy"]
        if result.get("error_display"):
            response["error_display"] = result["error_display"]
        # ACH-1: an arm that spent actions says so on every road this
        # assembly serves — the typed "2" rides `/command`, and the client's
        # `_on_command_result` reads `action_info` for the actions line.
        if isinstance(result.get("action_info"), dict):
            response["action_info"] = result["action_info"]
        return response
    except Exception as e:
        _errors.report(e, "main._respond_to_dialogue_sync: the route", every=True)
        import traceback
        traceback.print_exc()
        return build_base_response(
            world, success=False, message=f"Error: {str(e)}",
            **_errors.debug_fields(e, "main._respond_to_dialogue_sync: the route", DEBUG_MODE))


@app.post("/respond_to_diplomatic_objection")
def respond_to_diplomatic_objection(request: DiplomaticObjectionResponse):
    """Respond to a Talleyrand objection popup without synthesizing a command string."""
    try:
        if world.game_over:
            return build_base_response(
                world, success=False, message="The war is over.",
                game_over=True, victory=world.victory)

        result = executor.handle_diplomatic_objection_response(
            request.choice,
            game_state,
            action=request.action,
            target_nation=request.target_nation,
            dialogue_id=request.dialogue_id,
        )

        response = build_base_response(
            world,
            success=result.get("success", False),
            message=result.get("message", "Response processed"),
            events=result.get("events", []),
        )
        if result.get("diplomatic_dialogue"):
            response["diplomatic_dialogue"] = _wire_dialogue(world, result["diplomatic_dialogue"])
        if result.get("awaiting_diplomatic_response"):
            response["awaiting_diplomatic_response"] = True
        return response
    except Exception as e:
        _errors.report(e, "main.respond_to_diplomatic_objection: the route", every=True)
        import traceback
        traceback.print_exc()
        return build_base_response(
            world, success=False, message=f"Error: {str(e)}",
            **_errors.debug_fields(e, "main.respond_to_diplomatic_objection: the route", DEBUG_MODE))


@app.post("/capture_choice")
def capture_choice(request: CaptureChoiceResponse):
    """Respond to the plunder/secure choice after capturing a region (Phase 6.2.E).

    Args:
        request: CaptureChoiceResponse with 'choice' field ('plunder' or 'secure')
    """
    try:
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.",
                game_over=True, victory=world.victory)
        result = executor.handle_capture_choice(
            request.choice, game_state, dialogue_id=request.dialogue_id)

        extra = {}
        # W6-8: the estate stage (or a refused answer) re-attaches the
        # pending question so Godot can chain the second popup.
        if result.get("pending_capture_choice"):
            extra["pending_capture_choice"] = True
            extra["capture_data"] = result.get("capture_data")
        if result.get("stale_dialogue"):
            extra["stale_dialogue"] = True
        # IGR-X7: the capture dialog's client handler reads only the capture
        # keys — draining the PopupQueue into this response destroys whatever
        # was queued (one-shot popups permanently). Fill without draining;
        # the popup rides the player's next /command.
        response = build_base_response(
            world,
            success=result.get("success", False),
            message=result.get("message", "Choice processed"),
            events=result.get("events", []),
            capture_choice=result.get("capture_choice"),
            include_popup_passthroughs=False,
            **extra,
        )
        _fill_popup_keys_without_draining(response)
        return response
    except Exception as e:
        _errors.report(e, "main.capture_choice: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.capture_choice: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.post("/respond_to_redemption")
def respond_to_redemption(request: RedemptionResponse):
    """
    Respond to a redemption event (trust at critical low).

    Args:
        request: RedemptionResponse with 'choice' field — one of the courses
            the audience offered:
            - 'trial': a task to prove himself (his own proposal; he then
              takes no orders until it ends — row IC, Session 2b)
            - 'settle_account': the rente that pays what he is owed
            - 'administrative_role': a post on the staff
            - 'dismiss': Remove marshal, transfer troops
            (an old client's 'grant_autonomy' is taken as 'trial')

    Returns result of the redemption choice. A task whose proposal changed
    under the standing question is refused free: `standing` is true and
    `redemption_event` carries the question again with his new proposal.
    """
    try:
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.",
                game_over=True, victory=world.victory)
        # Check for pending redemption — through the ONE liveness predicate
        # (slice-9 review R1-1): a question whose man has since fallen or
        # been taken is stale, is cleared on read, and is not answerable.
        from backend.commands.disobedience import standing_redemption
        redemption_event = standing_redemption(world)
        if redemption_event is None:
            return _refusal_response(
                world, message="No redemption event pending.")

        # FA-N76 (slice 14): validate against the courses THIS audience
        # offered, not a hardcoded list. The list was static, so Last Marshal
        # Protection and the one-admin rule — which live in the option
        # BUILDER — were presentation-only here. The authoritative check is
        # `handle_redemption_response`'s, so every caller inherits it; this
        # outer arm is kept only so the endpoint can refuse a malformed id
        # without entering the handler at all, and it now reads the same
        # source rather than a second copy that can drift.
        from backend.game_logic import trial as _trial
        # Row IC, Session 2b: the old arm's id — from a save or a client of
        # before the change — is the task, on both sides of the check.
        _choice = _trial.ARM if request.choice == _trial.LEGACY_ARM else request.choice
        valid_choices = [(_trial.ARM if o.get('id') == _trial.LEGACY_ARM else o.get('id'))
                         for o in (redemption_event.get('options') or [])
                         if isinstance(o, dict) and o.get('id')]
        if valid_choices and _choice not in valid_choices:
            # (row IC, Session 2b — the review: this arm answered the bare
            # keys, "Invalid choice: 'dismiss'. Valid: trial", ahead of the
            # handler's sentence; ONE sentence now, and the question rides
            # the reply again so the window comes back)
            from backend.commands.disobedience import not_an_answer_words
            _refused = _refusal_response(
                world, message=not_an_answer_words(redemption_event, valid_choices))
            _refused["standing"] = True
            _refused["redemption_event"] = _redemption_for_the_wire(world, redemption_event)
            _refused["state"] = "awaiting_redemption_choice"
            return _refused

        # Process the redemption response
        result = world.disobedience_system.handle_redemption_response(
            redemption_event=redemption_event,
            choice=_choice,
            game_state=game_state,
            shown=request.shown,
        )

        # Clear pending redemption — ONLY when it was actually resolved.
        # FA-N76 (slice 14): this ran unconditionally, so a refusal destroyed
        # the standing question while `marshal.redemption_pending` stayed
        # True — the man could never be asked again and the player could
        # never answer. That is the FA-N4 / slice-6 shape ("a response that
        # carries a question never carries a popped popup") one endpoint
        # over, and the new guard in `handle_redemption_response` is what
        # made it reachable, so it is closed in the same commit.
        if result.get("success", False):
            world.pending_redemption = None

        # Non-draining (Aug 2026 health-check audit): main.gd's
        # _on_redemption_response never routes popup keys, so a draining
        # build here destroyed any queued choice popup.
        response = build_base_response(
            world,
            success=result.get("success", False),
            message=result.get("message", "Redemption processed"),
            choice=_choice,
            # Row IC, Session 2b: the task he was given (its words, its
            # turns) — None for every other answer. (`autonomous` /
            # `autonomy_turns` left the reply with the old three turns.)
            trial=result.get("trial"),
            dismissed=result.get("dismissed", False),
            administrative=result.get("administrative", False),
            new_max_actions=result.get("new_max_actions", 0),
            troops_frozen=result.get("troops_frozen", 0),
            authority_bonus=result.get("authority_bonus", 0),
            include_popup_passthroughs=False,
        )
        _fill_popup_keys_without_draining(response)
        # Row IC, Session 4 (IC-13): what he SAID as he took the task (the
        # census: recorded by `trial.give`, then dropped here).
        _copy_truthy_result_fields(response, result, ("voices",))
        # A refused answer leaves the question STANDING, and the question
        # rides the reply again — read now — so the window comes back: with
        # what he proposes as the board stands (what the window showed is
        # what is given), or with the same answers after one that could not
        # be carried out (a rente the treasury cannot pay — the review: that
        # refusal closed the window with nothing to bring it back).
        if not result.get("success", False):
            _still = standing_redemption(world)
            if isinstance(_still, dict):
                response["standing"] = True
                response["redemption_event"] = _redemption_for_the_wire(world, _still)
                response["state"] = "awaiting_redemption_choice"
        return response
    except Exception as e:
        _errors.report(e, "main.respond_to_redemption: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.respond_to_redemption: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.get("/pending_redemption")
def get_pending_redemption():
    """
    Get the current pending redemption event if any.

    Returns redemption details including:
    - marshal: Name of marshal with broken trust
    - trust: Current trust level
    - options: Available choices
    """
    # WO-41: the ONE liveness predicate — a question whose marshal has
    # recovered, fallen or been taken is stale and is cleared on read.
    from backend.commands.disobedience import standing_redemption
    redemption = standing_redemption(world)
    if redemption is None:
        return {
            "has_pending": False,
            "message": "No pending redemption event"
        }
    _redemption_for_the_wire(world, redemption)   # row IC, Session 2b: his proposal, read now

    return {
        "has_pending": True,
        "marshal": redemption.get("marshal"),
        "trust": redemption.get("trust"),
        "message": redemption.get("message"),
        "options": redemption.get("options", [])
    }


@app.post("/respond_to_glorious_charge")
def respond_to_glorious_charge(request: GloriousChargeResponse):
    """
    Respond to a Glorious Charge popup (Phase 3 Cavalry Recklessness).

    Args:
        request: GloriousChargeResponse with 'choice' field
            - 'charge': Execute Glorious Charge (2x damage dealt AND taken)
            - 'restrain': Normal attack (recklessness continues to build)

    Returns result of the charge/restrain choice.
    """
    try:
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.",
                game_over=True, victory=world.victory)
        _waits = _a_battle_waits_refusal()     # FUN-B2: a battle waits for the player's word
        if _waits is not None:
            return _waits
        # Validate choice
        valid_choices = ['charge', 'restrain']
        if request.choice not in valid_choices:
            return _refusal_response(
                world, message=f"Invalid choice: '{request.choice}'. Valid: {', '.join(valid_choices)}")

        # ACH-F2 (the user's ruling, October 19, 2026): the button is the
        # attack's answer and pays the attack's price — R18's table prices
        # `charge` and `restrain` at 1, what the typed word already pays
        # through the executor's charge stage. The pending charge blocks
        # nothing, so the pool can fall while it waits: a press the pool
        # cannot pay is refused in the typed road's words and the charge
        # stays pending (it fought the battle for nothing).
        from backend.commands.combat_executor import pending_glorious_charge_marshal
        _price = int(world.get_action_cost(request.choice))
        if (pending_glorious_charge_marshal(world) is not None
                and world.actions_remaining < _price):
            return _refusal_response(
                world, message=(f"Not enough actions! Need {_price}, "
                                f"have {int(world.actions_remaining)}."),
                choice=request.choice, action_info=world.get_action_info(0))

        # Process the response through executor
        result = executor.respond_to_glorious_charge(request.choice, world)
        _spent = (world.spend_actions(request.choice)["action_cost"]
                  if result.get("success") else 0)

        # Non-draining (Aug 2026 health-check audit): main.gd's
        # _on_glorious_charge_response never routes popup keys, so a
        # draining build here destroyed any queued choice popup.
        response = build_base_response(
            world,
            success=result.get("success", False),
            message=result.get("message", "Charge processed"),
            events=result.get("events", []),
            choice=request.choice,
            action_info=world.get_action_info(_spent),
            include_popup_passthroughs=False,
        )
        _fill_popup_keys_without_draining(response)
        if result.get("battle_report"):
            response["battle_report"] = result["battle_report"]
        # SF-CL-1: the muster and the massed strength ride this road too.
        _copy_truthy_result_fields(response, result, ("muster_preview", "massed_strength"))
        # Verify-fleet correction (Aug 2026): BOTH charge arms can conquer —
        # the hand-enumerated build dropped pending_capture_choice /
        # capture_data (and the restrain arm's reinforcement messages), so a
        # conquering charge's capture question was invisible until the next
        # command was eaten by the executor's capture block.
        from backend.commands.strategic import _carry_combat_fields
        _carry_combat_fields(response, result)
        return response
    except Exception as e:
        _errors.report(e, "main.respond_to_glorious_charge: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.respond_to_glorious_charge: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.post("/strategic_response")
def handle_strategic_response(request: StrategicInterruptResponse):
    """
    Respond to a strategic command interrupt (Phase D).

    Called when a marshal's strategic order hits an interrupt that requires
    player input (cannon fire, blocked path, ally moving).

    Args:
        request: StrategicInterruptResponse with marshal_name, response_type, choice

    Returns execution result after choice is processed.
    """
    try:
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.",
                game_over=True, victory=world.victory)
        # Row FUN, FUN-B2: a battle waits for the player's word — an interrupt
        # answered meanwhile could fight another, and change the dice it was shown on.
        _waits = _a_battle_waits_refusal()
        if _waits is not None:
            return _waits
        # SF5-RV7 (the Step 5 quick check — SF5-X2's BUTTON half): a standing
        # HARD STOP outranks the interrupt on this road too. The popup's
        # answer ran under it, the hard stop's own diplomacy gate refused the
        # attack, and the refusal ended the order and cleared the interrupt
        # with nothing done (measured: declare war on Prussia staged, then
        # Attack Anyway — 0 battles, interrupt and order gone). Nothing is
        # relayed; the interrupt waits for its own answer after the dialogue.
        if (A_HARD_STOP_OUTRANKS_AN_INTERRUPT
                and world.dialogue_manager.is_hard_stop()
                and world.pending_diplomatic_dialogue is not None):
            from backend.commands.dialogue_routing import (
                format_numbered_options, hard_stop_subject)
            _dlg = world.pending_diplomatic_dialogue
            _numbered = format_numbered_options(_dlg)
            _msg = (f"{hard_stop_subject(_dlg)} awaits your answer, Sire — "
                    f"nothing was relayed to {request.marshal_name}; his "
                    f"question waits until it is answered.")
            if _numbered:
                _msg += f" Answer with one of: {_numbered}."
            return _refusal_response(
                world, message=_msg, awaiting_response=True,
                diplomatic_dialogue=_dlg)
        from backend.commands.strategic import StrategicOrderProcessor
        strategic_exec = StrategicOrderProcessor(executor)
        result = _interrupt_through_the_day(
            request.marshal_name, lambda: strategic_exec.handle_response(
                request.marshal_name, request.response_type,
                request.choice, world, game_state))

        # Forward the WHOLE executor result — same builder the typed interrupt
        # path uses (main.py /command interrupt route) — so a muster-confirmed
        # "Attack Anyway" that RESOLVES a battle surfaces its follow-on popups
        # (plunder/secure capture choice, glorious charge, battle report,
        # reinforcement narration) instead of dropping them and then blocking
        # the next command with "you must decide how to handle the captured
        # region first!".
        #
        # PC15-10 B0 (F7-2): NON-draining. Those follow-on surfaces all ride
        # the EXECUTOR RESULT's own keys (pending_capture_choice,
        # pending_glorious_charge, battle_report, …) through **extra — the
        # client's _post_hud_response_routes matchers read exactly those keys,
        # so they are untouched by the queue. What the default drain ALSO
        # popped was the highest-priority QUEUE popup — and the interrupt
        # route renders only its 12-family table, so a queued Proclamation
        # (formation-latched: it never re-fires) delivered here was lost
        # FOREVER. Held in the queue instead; it rides the next /command.
        response = _build_result_response(result, world, drain_popups=False)
        # DDB-16 (Pre-Deploy S13b part 2): a last stand's answer is its fate,
        # said in words — a battle surface PEEKED from the queue (the
        # earlier defeat's report or diorama, non-draining, still queued for
        # the next /command) is not this answer's, and replayed the defeat
        # in its place ("the battle diorama replayed the earlier defeat").
        if result.get("last_stand_fate"):
            for _stale in ("battle_report", "battle_diorama"):
                if _stale not in result:
                    response.pop(_stale, None)
            response["last_stand_fate"] = result["last_stand_fate"]
        # Redemption event from strategic trust penalty (never after the
        # Fall — GE-1 verification round)
        if result.get("redemption_event") and not _war_is_over(world):
            response["state"] = "awaiting_redemption_choice"
            response["redemption_event"] = _redemption_for_the_wire(
                world, result["redemption_event"])
            world.pending_redemption = result["redemption_event"]
            print(f"[ALERT] REDEMPTION TRIGGERED for {result['redemption_event']['marshal']}")
        # CR-7-3: the tail that waited behind the interrupt, re-judged.
        from backend.commands import relay as _relay
        _attach_answered_relay(response, result, _relay.pop(world))
        # AO: the army's order goes on once the interrupt is answered.
        from backend.commands import group_orders as _group
        _group.attach(response, _group.resume(
            world, game_state, parser, executor, get_llm_game_state()), world)
        # S14E-X194 (Golden Rule 2): the resumed column's events join the reply
        # AFTER `build_base_response` scrubbed it — scrub the merged list too.
        response["events"] = _events_for_wire(response.get("events"))
        return response
    except Exception as e:
        _errors.report(e, "main.handle_strategic_response: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.handle_strategic_response: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.get("/authority_status")
def get_authority_status():
    """
    Get the current authority tracker status.

    Returns:
    - authority: Current authority level (0-100)
    - label: Authority status label (e.g., "Divine Right", "Questionable")
    - trust_modifier: Modifier affecting trust gains
    - obedience_modifier: Modifier affecting marshal obedience
    - recent_responses: Last few player responses to objections
    """
    authority = world.authority_tracker
    return {
        "authority": int(authority.authority),
        "label": authority.get_authority_label(),
        "trust_modifier": int(authority.get_trust_gain_modifier() * 100),  # As percentage (e.g., 80 = 0.8x)
        "obedience_modifier": int(authority.get_obedience_modifier() * 100),  # As percentage
        "recent_responses": list(authority.recent_responses[-5:])  # Last 5 responses
    }


@app.get("/marshal_trust/{marshal_name}")
def get_marshal_trust(marshal_name: str):
    """
    Get trust and disobedience info for a specific marshal.

    Returns:
    - name: Marshal name
    - trust: Current trust value (0-100)
    - trust_label: Trust status label (e.g., "Loyal", "Strained")
    - vindication_score: How often marshal has been proven right (-5 to +5)
    - recent_battles: Last 3 battle results
    - recent_overrides: Recent times player overrode marshal
    """
    marshal = world.get_marshal(marshal_name)
    if not marshal:
        return {
            "success": False,
            "message": f"Marshal '{marshal_name}' not found"
        }

    # Fog guard: only return data for player marshals
    if marshal.nation != world.player_nation:
        return {
            "success": False,
            "message": f"No intelligence available on {marshal_name}"
        }

    return {
        "success": True,
        "name": marshal.name,
        "trust": int(marshal.trust.value) if hasattr(marshal, 'trust') else 70,
        "trust_label": marshal.trust.get_label() if hasattr(marshal, 'trust') else "Unknown",
        "vindication_score": int(getattr(marshal, 'vindication_score', 0)),
        "recent_battles": list(getattr(marshal, 'recent_battles', [])),
        "recent_overrides": list(getattr(marshal, 'recent_overrides', [])),
        "personality": marshal.personality
    }


@app.get("/debug_marshal/{marshal_name}")
def debug_marshal(marshal_name: str):
    """
    DEBUG ENDPOINT: Get comprehensive marshal data for debugging disobedience system.

    Returns:
    - All trust/vindication/authority data
    - Personality details
    - Recent decision history
    - Last objection severity
    """
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug endpoints disabled"}
    marshal = world.get_marshal(marshal_name)
    if not marshal:
        return {
            "success": False,
            "message": f"Marshal '{marshal_name}' not found",
            "available_marshals": [m.name for m in world.get_player_marshals()]
        }

    # Get vindication tracker data
    vindication_data = world.vindication_tracker.get_vindication_data(marshal_name)

    return {
        "success": True,
        "marshal": marshal.name,
        "personality": {
            "type": marshal.personality,
            "description": {
                "aggressive": "Favors bold attacks, objects to caution",
                "cautious": "Prefers defensive positions, objects to risky moves",
                "literal": "Follows orders precisely, objects to vague commands"
            }.get(marshal.personality, "Unknown")
        },
        "trust": {
            "value": int(marshal.trust.value) if hasattr(marshal, 'trust') else 70,
            "label": marshal.trust.get_label() if hasattr(marshal, 'trust') else "Unknown",
            "threshold_for_objection": "Trust affects objection likelihood"
        },
        "vindication": {
            "score": vindication_data.get("score", 0),
            "recent_overrides": vindication_data.get("recent_overrides", []),
            "recent_battles": vindication_data.get("recent_battles", []),
            "has_pending": world.vindication_tracker.has_pending(marshal_name)
        },
        "authority_context": {
            "player_authority": int(world.authority_tracker.authority),
            "authority_label": world.authority_tracker.get_authority_label(),
            "affects_trust_gains": int(world.authority_tracker.get_trust_gain_modifier() * 100)  # int % for Godot
        },
        "location": marshal.location,
        "strength": int(marshal.strength),
        "morale": int(marshal.morale)
    }


def _get_fortify_state_safe(marshal) -> dict:
    """Safe wrapper for _get_fortify_state with error handling."""
    try:
        return _get_fortify_state(marshal)
    except Exception as e:
        _errors.report(e, "main._get_fortify_state_safe: _get_fortify_state")  # TURN-4 (T0-A)
        return {
            "direction": "error",
            "floor": 0,
            "turns_until_decay": -1,
            "turns_fortified": 0,
            "error": str(e)
        }


def _get_fortify_state(marshal) -> dict:
    """
    Get fortification state for display (Phase 3 - Fortify Decay).

    Returns:
        Dict with direction, floor, turns_until_decay for frontend display.
    """
    if not getattr(marshal, 'fortified', False):
        return {
            "direction": "none",
            "floor": 0,
            "turns_until_decay": -1,
            "turns_fortified": 0
        }

    # DEBUG: Print fortify state calculation
    print(f"[FORTIFY_STATE_DEBUG] {marshal.name}: fortified=True, defense_bonus={getattr(marshal, 'defense_bonus', 0)}, turns_fortified={getattr(marshal, 'turns_fortified', 0)}")

    from backend.models.personality_modifiers import get_max_fortify_bonus

    personality = getattr(marshal, 'personality', 'unknown')
    is_cavalry = getattr(marshal, 'cavalry', False)
    current_bonus = getattr(marshal, 'defense_bonus', 0)
    turns_fortified = getattr(marshal, 'turns_fortified', 0)
    max_bonus = get_max_fortify_bonus(personality)

    # Decay configuration by personality
    decay_config = {
        "aggressive": {"start": 4, "rate": 0.02, "floor": 0.0},
        "balanced": {"start": 6, "rate": 0.01, "floor": 0.0},
        "cautious": {"start": 8, "rate": 0.01, "floor": 0.05},
        "literal": {"start": 8, "rate": 0.01, "floor": 0.05},
    }
    default_decay = {"start": 6, "rate": 0.01, "floor": 0.0}
    decay_settings = decay_config.get(personality, default_decay)

    floor_percent = int(decay_settings["floor"] * 100)

    # Cavalry uses different system (auto-unfortify at turn 3)
    if is_cavalry:
        turns_until_unfortify = max(0, 3 - turns_fortified)
        return {
            "direction": "cavalry_limit",
            "floor": 0,
            "turns_until_decay": turns_until_unfortify,
            "turns_fortified": turns_fortified
        }

    # Determine direction
    decay_starts = decay_settings["start"]
    turns_until_decay = max(0, decay_starts - turns_fortified)

    if turns_fortified >= decay_starts:
        if current_bonus <= decay_settings["floor"]:
            direction = "at_floor"
        else:
            direction = "decaying"
    elif current_bonus >= max_bonus:
        # At max, waiting for decay to start
        direction = "stable"
    else:
        direction = "growing"

    result = {
        "direction": direction,
        "floor": floor_percent,
        "turns_until_decay": turns_until_decay,
        "turns_fortified": turns_fortified
    }
    print(f"[FORTIFY_STATE_DEBUG]   -> direction={direction}, floor={floor_percent}%, turns_until_decay={turns_until_decay}")
    return result


# ════════════════════════════════════════════════════════════
# SAVE/LOAD ENDPOINTS (Phase 6: Save/Load System)
# ════════════════════════════════════════════════════════════

def _validate_save_filename(filename: str) -> bool:
    """Reject filenames with path traversal characters."""
    if ".." in filename or "/" in filename or "\\" in filename:
        return False
    # Verify resolved path stays within saves dir
    resolved = (save_manager.SAVE_DIR / filename).resolve()
    return str(resolved).startswith(str(save_manager.SAVE_DIR.resolve()))


@app.post("/save")
async def save_endpoint(request: SaveRequest):
    """Save current game state."""
    global world
    # 3D-2: Validate save filename before passing to save_game
    if request.save_name and not _validate_save_filename(request.save_name):
        return _refusal_response(world, message="Invalid save name")
    try:
        result = save_game(world, save_name=request.save_name)
        # Non-draining (Aug 2026 health-check audit): the pause-menu save
        # callback reads only success/message — a draining build here
        # destroyed any queued choice popup from the LIVE session (the save
        # file kept it; the running game lost it).
        response = build_base_response(
            world,
            include_popup_passthroughs=False,
            **{k: v for k, v in result.items() if k != "new_state"})
        _fill_popup_keys_without_draining(response)
        return response
    except Exception as e:
        _errors.report(e, "main.save_endpoint: the save route", every=True)
        # The stack stays on the console too: a route that fails is a crash,
        # and the score instrument's F2 reads "Traceback" in an arm's log.
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False,
            message=(f"Save failed — an unexpected error stopped it "
                     f"({type(e).__name__}). The server log has the details."),
            include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.save_endpoint: the save route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.post("/new_game")
async def new_game_endpoint(request: Optional[NewGameRequest] = None):
    """Start a fresh campaign without restarting the backend process.

    POSITION 7: an optional `scenario` allowlist NAME boots a named authored
    scenario ("tutorial" → The Danube Lesson). Unknown names fail loudly and
    the running world is NOT swapped. Absent/empty → today's default boot.
    """
    try:
        requested = (request.scenario or "").strip() if request else ""
        scenario_override = ""
        if requested:
            if requested not in SCENARIO_ALLOWLIST:
                return build_base_response(
                    world,
                    success=False,
                    message=(
                        f"Unknown scenario {requested!r}. "
                        f"Available: {sorted(SCENARIO_ALLOWLIST)}"
                    ),
                )
            scenario_override = str(SCENARIO_ALLOWLIST[requested])
        # Tier 1 (DYNAMISM_SPEC.md §2): the seed precedence at the route —
        # the player's own (typed or kept from the menu's roll) > the
        # SOVEREIGN_SEED env (test rigs and harness arms, which must never
        # roll — the suite's conftest pins it) > a fresh roll. A School
        # lesson (scenario override) never rolls: the lesson's beats stay
        # identical for every player unless a seed is asked for by name.
        from backend.game_logic.campaign_variance import (
            SEED_ENV, roll_campaign_seed)
        requested_seed = (request.seed or "").strip() if request else ""
        rolled = ""
        effective_seed: Optional[str] = requested_seed or None
        if (not requested_seed and not scenario_override
                and not os.environ.get(SEED_ENV, "").strip()):
            rolled = roll_campaign_seed()
            effective_seed = rolled
        player_nation = get_player_nation(world)
        new_world = _reset_world_state(
            player_nation=player_nation, scenario_override=scenario_override,
            seed=effective_seed,
        )
        autosave_result = autosave(new_world)
        autosave_ok = bool(autosave_result.get("success", False))
        message = "New campaign started."
        if requested_seed or rolled:
            # Named only when the player (or the roll) chose it — a rig's
            # env boot keeps the message byte-identical to every archive.
            message = ("New campaign started — the seed is "
                       f"'{new_world.campaign_seed}'.")
        if autosave_result.get("skipped") == "tutorial":
            # The lesson never writes the campaign's autosave slot — shown,
            # not silent, so nobody reads "refreshed" over a skip.
            message += " Your campaign autosave is untouched."
        elif autosave_ok:
            message += " Autosave refreshed."
        else:
            message += " Warning: autosave refresh failed."
        return build_base_response(
            new_world,
            message=message,
            new_game=True,
            # Tier 1: the campaign's seed, for the client to show.
            campaign_seed=str(getattr(new_world, "campaign_seed",
                                      "historical")),
            autosave_success=autosave_ok,
            autosave_message=autosave_result.get("message", ""),
            # LV-1 (row EP F1): the turn-1 briefing, rendered by the client's
            # world-swap handler (`_reset_world_state` built and stored it,
            # so the autosave above carries it too).
            morning_dispatch=_readable_dispatch(new_world),
        )
    except Exception as e:
        _errors.report(e, "main.new_game_endpoint: the route", every=True)
        import traceback
        traceback.print_exc()
        return build_base_response(world, success=False, message=f"New game failed: {str(e)}",
            **_errors.debug_fields(e, "main.new_game_endpoint: the route", DEBUG_MODE))


@app.post("/load")
async def load_endpoint(request: LoadRequest):
    """Load a saved game. Replaces current game state.

    PC15-10 B0 (F7-1): NON-draining. The client handler
    (`_apply_world_swap_response`) reads no popup keys, so the default
    drain destroyed the highest-priority popup `from_dict` had just
    RESTORED — one popup lost per load, silently. Keys stay present
    (filled without draining); the restored popup rides the player's
    first `/command`.
    """
    if not _validate_save_filename(request.filename):
        return {"success": False, "message": "Invalid save filename"}
    filepath = save_manager.SAVE_DIR / request.filename
    result = load_game(filepath)
    if result["success"]:
        # LV-1 (row EP F1): a save written before its first end turn carries
        # no briefing — it gets the boot one, so R never comes up empty.
        _ensure_first_morning(result["world"])
        _set_active_world(result["world"])
        response = build_base_response(world, message=result["message"],
                                       include_popup_passthroughs=False,
                                       drain_draft_notices=False,
                                       # LV-1 (c): the loaded turn's briefing,
                                       # re-rendered by the client under
                                       # "Loaded: …".
                                       morning_dispatch=_readable_dispatch(world))
    else:
        response = build_base_response(world, success=False,
                                       message=result["message"],
                                       include_popup_passthroughs=False,
                                       drain_draft_notices=False)
    _fill_popup_keys_without_draining(response)
    # (GE-1 review round: a FALLEN campaign's load raises the ending and
    # nothing else — `build_base_response` closed the campaign, whose
    # `clear_unanswerable` emptied every question below before this reads
    # the world, and attached the terminal ending.)
    # WO-30: `pending_capture_choice` is a plain world attribute, not a
    # PopupQueue member, so the fill above cannot deliver it — it only
    # setdefaults queue keys to None. A save carrying an unanswered
    # plunder/secure question therefore loaded with the question standing
    # in world state (it round-trips at world_state.py to_dict/from_dict)
    # and NOTHING on screen: the player's next order was refused by the
    # executor's pending-choice block, which is how they found out.
    # Two keys, the same shape `/capture_choice` returns, and the client's
    # world-swap handler raises the modal from them.
    if world.pending_capture_choice:
        response["pending_capture_choice"] = True
        response["capture_data"] = world.pending_capture_choice
    # WO-35 (the pending_interrupt half): a marshal-level interrupt
    # round-trips the save (marshal.py to_dict/from_dict) and used to raise
    # nothing at load. ORDER-BOUND interrupts self-heal at the next end turn
    # (strategic.py re-emits requires_input), but ORDER-FREE ones
    # (last_stand, muster_confirm — raised from tactical combat on marshals
    # with no strategic order) never re-surface, and worse: the typed
    # pending-question router CONSUMES the next matching unaddressed command
    # as the answer to a question the player was never shown. One key; the
    # client raises it through the same predicate/route pair the command
    # path uses (`_response_has_interrupt_route`). `/load` carries no
    # strategic_reports, so the WIN-H1 defer in that predicate is vacuously
    # satisfied. First marshal wins — only one interrupt popup can be up at
    # a time and there is no drain; a second marshal's interrupt surfaces
    # the way it always has (order-bound at end turn, order-free by typed
    # answer), which this attach makes strictly better, not worse.
    #
    # `pending_objection` is deliberately NOT attached here: the saved dict
    # records no tactical/strategic discriminator the modal needs, and the
    # strategic arm would render a modal with no buttons and no ESC exit
    # (a soft-lock). Its block names the answer words, so the state is
    # answerable. FA-101 (slice 17, Sept 11 2026): ACCEPTED-UNREACHABLE —
    # through the client the state cannot be standing at save time. The
    # objection modal's only exits answer it, the command line is disabled
    # and ESC / the gear refuse the pause menu under a modal, and the
    # executor's disobedience block refuses `end turn` and the typed save
    # alike for a standing TACTICAL objection (measured: the turn does not
    # advance, so the autosave never runs). A STRATEGIC objection is not
    # this block's: it lapses at the turn boundary by design (WO-38) and
    # is answered by its own modal — the review round measured `end turn`
    # advancing under it. Only a raw POST /save from outside the client
    # can write either, and the block's own typed words remain the
    # tactical answer.
    for _lm in world.get_player_marshals():
        # Hazard-4 idiom (PC15-4): a marshal who no longer STANDS —
        # captured (strength 0 at the captor's capital) or destroyed —
        # must not attach a question nobody can act on.
        if (_lm.strength > 0 and not getattr(_lm, "captured_by", "")
                and getattr(_lm, "pending_interrupt", None)):
            response["pending_interrupt"] = _lm.pending_interrupt
            break
    # WO-41: an unanswered redemption audience. `world.pending_redemption`
    # round-trips the save and — now that the checker writes it beside the
    # latch — the end-turn autosave finally carries it. Attached through the
    # same liveness predicate GET /pending_redemption answers from (a stale
    # question is cleared, not raised); the client's world-swap handler
    # STASHES it and raises it on control return (PT-B1's discipline),
    # never through the route, whose success arm re-renders the whole
    # payload. Precedence: the capture and interrupt arms above return
    # first in the client; the stash then raises at the next tail.
    from backend.commands.disobedience import standing_redemption
    _standing = standing_redemption(world)
    if _standing:
        response["redemption_event"] = _redemption_for_the_wire(world, _standing)
    # GE-1 R6: a defeated save loads onto the end screen, never onto a board
    # that silently refuses every order — the terminal ending rides the load
    # through `build_base_response`'s terminal attach (the one seam; GE-2
    # raises it; the compact list is on `game_state.endings` too).
    return response


@app.get("/campaign_end")
async def get_campaign_end():
    """GE-1 → GE-2: every ending stamped on this campaign, each with the
    summary its end screen renders (register, cause line, totals, the
    Verdict's tier and lines, the epilogue). Read-only; works after the war
    is over (R3: GET endpoints stay alive)."""
    from backend.game_logic import game_end as _game_end
    world = game_state["world"]
    return {
        "success": True,
        "armed": bool(_game_end.endings_armed(world)),
        "game_over": bool(world.game_over),
        "endings": [_game_end.screen_payload(r) for r in _game_end.endings(world)],
    }


@app.get("/saves")
async def list_saves_endpoint():
    """List all available save files — and, beside them (DD-C), the files
    that cannot be read, which the Load menu shows instead of dropping
    without a word. No `success` key: the clients gate on the shape."""
    saves, damaged = scan_saves()
    return {"saves": saves, "damaged": damaged}


# ════════════════════════════════════════════════════════════
# LLM CONFIG (Main Menu pass, position 6 — the in-client API key)
# ════════════════════════════════════════════════════════════

# C1 (the release build, Sept 23 2026): players connect their OWN Anthropic
# key, so the key is CHECKED when they connect it, and what the check — or a
# later live parse — found is said plainly in Settings. None = derive the
# state from the live client (an unchecked launcher key reads "configured").
KEY_STATUS_TEXT = {
    "not_connected": "Not connected — the offline parser reads your orders.",
    "configured": "A key is set in config.txt — it is checked on the first hard phrasing.",
    "connected": "Connected — hard phrasings go to Anthropic with your key.",
    "rejected": ("Key rejected by Anthropic — check it at console.anthropic.com. "
                 "The offline parser reads your orders."),
    "no_model": ("Your key works, but it cannot use the parser's model — "
                 "the offline parser reads your orders."),
    "unreachable": ("Anthropic could not be reached — the offline parser reads "
                    "your orders until it can."),
}
_key_status = {"state": None}
# The live-parse failure notice is spoken once per session (and once more
# after a new key is connected) — a quiet line, never a modal.
_parser_notice = {"spoken": False}
_LIVE_FAILURE_STATE = {
    "auth": "rejected", "permission": "rejected", "model": "no_model",
    "timeout": "unreachable", "network": "unreachable",
}
_LIVE_FAILURE_NOTICE = {
    "rejected": "Smarter Parsing: Anthropic rejected the key, so the offline parser read that order. Fix the key under Settings → Smarter Parsing. (Said once.)",
    "no_model": "Smarter Parsing: the key cannot use the parser's model, so the offline parser read that order. (Said once.)",
    "unreachable": "Smarter Parsing: Anthropic could not be reached, so the offline parser read that order. (Said once.)",
}
_LIVE_FAILURE_NOTICE_DEFAULT = ("Smarter Parsing could not answer just now, so the "
                                "offline parser read that order. (Said once.)")


def _llm_config_payload() -> dict:
    llm = parser.llm
    state = _key_status["state"]
    if state is None:
        state = ("configured" if llm.use_real_api and getattr(llm, "api_key", None)
                 else "not_connected")
    return {
        "success": True,
        "provider": llm.provider_name,
        "key_source": llm.key_source,
        "live": llm.use_real_api,
        "key_status": state,
        "key_status_text": KEY_STATUS_TEXT[state],
    }


def _check_anthropic_key(key: str) -> str:
    """One free, authenticated GET — the Models API — confirms the key AND its
    access to the parser's pinned model. Costs nothing, never raises, and never
    retries: a player waits on this click."""
    import anthropic
    from backend.ai.providers import ANTHROPIC_PARSE_MODEL
    try:
        client = anthropic.Anthropic(
            api_key=key, timeout=anthropic.Timeout(6.0, connect=3.0),
            max_retries=0)
        client.models.retrieve(ANTHROPIC_PARSE_MODEL)
        return "connected"
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return "rejected"
    except anthropic.NotFoundError:
        return "no_model"
    except anthropic.RateLimitError:
        return "connected"  # a 429 is an authenticated answer
    except anthropic.APIError:
        return "unreachable"  # connection, timeout, 5xx — could not confirm
    except Exception as e:  # the Settings click must never 500
        # TURN-4 (T0-A): counted in the tally — the class and the frames, never
        # the text: an error from a key check may quote the key (the review of
        # T0-B: a synthetic exception without the traceback logged no frames).
        _errors.report(RuntimeError(type(e).__name__).with_traceback(e.__traceback__),
                       "main._check_anthropic_key: the key check")
        return "unreachable"


def _live_parser_outcome_notice() -> Optional[str]:
    """Read the last live request's outcome (providers.py) into the key status,
    and return the once-per-session failure notice when one is due."""
    from backend.ai.providers import API_OUTCOME_OK, pop_last_api_outcome
    outcome = pop_last_api_outcome()
    if not outcome:
        return None
    if outcome == API_OUTCOME_OK:
        if _key_status["state"] in (None, "configured", "unreachable"):
            _key_status["state"] = "connected"
        return None
    state = _LIVE_FAILURE_STATE.get(outcome)
    if state:
        _key_status["state"] = state
    if _parser_notice["spoken"]:
        return None
    _parser_notice["spoken"] = True
    return _LIVE_FAILURE_NOTICE.get(state, _LIVE_FAILURE_NOTICE_DEFAULT)


@app.get("/config/llm")
async def get_llm_config():
    """Effective parser configuration — the Settings panel's honesty line."""
    return _llm_config_payload()


@app.post("/config/llm")
async def set_llm_config(request: LLMConfigRequest):
    """BYOK from the client Settings panel (Main Menu / pause).

    A non-empty key swaps the parser's LLM client to a BYOK Anthropic client
    (LLMClient.create forces live mode, so a key works even when .env says
    mock); an empty key reverts to the .env configuration. The key is held in
    MEMORY only — nothing server-side persists it (the client keeps its copy
    in user://ui_settings.cfg and re-pushes at each campaign start).
    """
    from backend.ai.llm_client import LLMClient
    key = (request.api_key or "").strip()
    # C1: a new key (or none) earns a fresh once-per-session notice.
    _parser_notice["spoken"] = False
    state = _check_anthropic_key(key) if key else None
    try:
        if state in ("rejected", "no_model"):
            # A key Anthropic refuses is never installed: every hard phrasing
            # would pay a failed round-trip before the offline parser answered.
            parser.llm = LLMClient.create(None)
            _key_status["state"] = state
            payload = _llm_config_payload()
            payload["success"] = False
            payload["message"] = KEY_STATUS_TEXT[state]
            return payload
        parser.llm = LLMClient.create(key if key else None)
        _key_status["state"] = state
        return _llm_config_payload()
    except Exception as e:  # a bad key string must never take the server down
        _errors.report(RuntimeError(type(e).__name__).with_traceback(e.__traceback__),
                       "main.set_llm_config: the parser's configuration")  # TURN-4 (T0-A): the class and the frames, never the text
        return {"success": False, "message": "Could not configure the parser."}


@app.post("/delete_save")
async def delete_save_endpoint(request: DeleteSaveRequest):
    """Delete a save file."""
    if not _validate_save_filename(request.filename):
        return {"success": False, "message": "Invalid save filename"}
    filepath = save_manager.SAVE_DIR / request.filename
    result = delete_save(filepath)
    return build_base_response(world, **{k: v for k, v in result.items() if k != "new_state"})


# ════════════════════════════════════════════════════════════
# CAMPAIGN LOG ENDPOINT (Phase 6.5)
# ════════════════════════════════════════════════════════════

@app.get("/campaign_log")
def get_campaign_log():
    """Get fog-filtered campaign event log grouped by turn (descending)."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    from backend.campaign_log import (filter_campaign_log, format_event_oneliner,
                                      CATEGORY_MAP, collapse_refusal_family,
                                      event_tier)

    # IGR-B: aggregate the O(n^2) court-to-court refusal bursts for DISPLAY
    # only — the producer's record is AI-3's ladder-gate substrate.
    filtered = collapse_refusal_family(filter_campaign_log(world.event_log, world))

    # Group by turn descending
    turns = {}
    for event in filtered:
        t = event.get("turn", 0)
        if t not in turns:
            turns[t] = []
        turns[t].append({
            # S14E-X173 (Golden Rule 2): a float at the top is cast, and a
            # float NESTED in a field (the settlement event's
            # `participant_reactions[].material_share`) is dropped - the log
            # screen reads the `display` line, never a nested figure.
            **{k: (int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else _without_floats(v))
               for k, v in event.items() if k != "battle_report"},
            # NA-6 §11.8 stage 3: the log re-derives names from the stored
            # raw tag via the STATIC display_nation, so a POST-formation
            # entry would read under the dead name. History before the
            # proclamation is left alone (see the helper's docstring).
            "display": _formations_history_names(
                world, format_event_oneliner(
                    event, player_nation=world.player_nation, world=world), event),
            "category": CATEGORY_MAP.get(event.get("type", ""), "unknown"),
            # EAS-2 (SR-6c): the importance tier, display only — the client
            # half (size by weight) is Step 7's.
            "tier": event_tier(event, world),
        })

    # Hide empty turns (0 visible events after fog filtering)
    sorted_turns = [{"turn": int(t), "events": evts}
                    for t, evts in sorted(turns.items(), reverse=True)
                    if evts]
    payload = {"success": True, "turns": sorted_turns,
               "current_turn": int(world.current_turn)}
    _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
    return payload


# ════════════════════════════════════════════════════════════
# DISPATCH RE-READ ENDPOINT (Session A)
# ════════════════════════════════════════════════════════════


def _player_marshal_names(world) -> list:
    """UX23-R5: the roster the dialogue matcher checks a typed line against.

    Commandable marshals only. A fallen name is gone from `world.marshals`
    already (PC15-1's `destroy_marshal`), but a CAPTURED one is not —
    `capture_marshal` leaves him in the roster at strength 0 under his own
    nation, so `get_player_marshals()` still returns him. Letting a prisoner's
    name veto a dialogue answer would be a second defect wearing the first
    one's coat, so he is filtered here. (Review round: the docstring claimed
    this before the code did.)"""
    try:
        return [mm.name for mm in world.get_player_marshals()
                if not getattr(mm, "captured_by", "")]
    except Exception as exc:
        _errors.report(exc, "main._player_marshal_names: world.get_player_marshals / getattr")
        return []


def _addressed_marshal_of(world, text: str) -> str:
    """UI6-X18's sibling: the marshal of OURS a line addresses ("Ney, …"),
    by his roster name, or "" — the reason refusal said "the marshal" of
    "Ney, Davout is attacking" (a refused parse carries no marshal)."""
    try:
        from backend.ai.llm_client import ADDRESS_TOKEN_RE
        m = ADDRESS_TOKEN_RE.match(text or "")
        if not m:
            return ""
        man = world.get_marshal(m.group(1))
        if man is not None and getattr(man, "nation", None) == world.player_nation:
            return man.name
    except Exception as exc:
        _errors.report(exc, "main._addressed_marshal_of: the address token")
    return ""


@app.get("/dispatch")
def get_dispatch():
    """Get the last morning dispatch for re-read screen."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    # UX23-R4 + LV-1: one reader for the stored briefing (see
    # `_readable_dispatch`) — the Dispatch screen and the world-swap
    # responses that render it must never show two different copies.
    payload = {"success": True, "dispatch": _readable_dispatch(world)}
    # RE-C (RECURRING_EVENTS_SPEC.md §12b.1): the Correspondence rides the same
    # GET — the page's rows rebuilt per call from the state rows, with its
    # first-open line on this fresh dict; absent on an unarmed world (the
    # client hides the button).
    from backend.game_logic import first_open, moments
    _correspondence = moments.correspondence(world)
    if _correspondence:
        first_open.attach(_correspondence, world, "correspondence")
        payload["correspondence"] = _correspondence
    _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
    return payload


@app.get("/gazette")
def get_gazette():
    """HC-G "Le Moniteur": the stored back-issue archive (newest last).
    Issues were composed fog-honest at publish time — this is a pure
    read of the serialized store, never a recomposition."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    payload = {
        "success": True,
        "issues": [dict(i) for i in getattr(world, "gazette_issues", [])],
        "calendar_label": world.get_calendar_label(),
    }
    _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
    return payload


# ════════════════════════════════════════════════════════════
# STRATEGIC LEDGER ENDPOINT (Session B)
# ════════════════════════════════════════════════════════════

@app.get("/ledger")
def get_ledger():
    """Get the strategic ledger for the ledger screen."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    from backend.game_logic.ledger import build_strategic_ledger
    ledger = build_strategic_ledger(world)
    # S14d (docs/TABLE_LESSON_SPEC.md §2 lines 5–6): the LAWS book's and the
    # camp's first-open lines, on this GET's own dict (rebuilt per call, never
    # stored); the builders keep their drift pins untouched.
    from backend.game_logic import first_open
    if isinstance(ledger.get("laws"), dict):
        first_open.attach(ledger["laws"], world, "laws")
    _adm = ledger.get("admiralty")
    if isinstance(_adm, dict) and (_adm.get("own_fleet") or {}).get("camp_provinces"):
        first_open.attach(_adm, world, "admiralty_camp")
    payload = {"success": True, "ledger": ledger}
    _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
    return payload


# ════════════════════════════════════════════════════════════
# PENDING ENVOY RECOVERY (PL-27 Session 2)
# ════════════════════════════════════════════════════════════

def _build_proposal_popup_clauses(terms, *, include_base=True):
    """Build incoming_proposal_popup.gd-compatible clause strings."""
    from backend.game_logic.mailbox_payloads import build_proposal_popup_clauses

    return build_proposal_popup_clauses(terms, include_base=include_base)


def _build_acceptance_hints(acceptance):
    """Translate acceptance components into Godot-friendly hint strings."""
    from backend.game_logic.mailbox_payloads import build_acceptance_hints

    return build_acceptance_hints(acceptance)


def _build_pending_envoy_popup_from_terms(
    world,
    *,
    nation,
    terms,
    assessment="",
    is_counter_offer=False,
    acceptance=None,
    acceptance_score=None,
    decision_reason="",
    original=None,
):
    """Build the popup payload shape incoming_proposal_popup.gd expects."""
    from backend.game_logic.mailbox_payloads import build_pending_envoy_popup_from_terms

    return build_pending_envoy_popup_from_terms(
        world,
        nation=nation,
        terms=terms,
        assessment=assessment,
        is_counter_offer=is_counter_offer,
        acceptance=acceptance,
        acceptance_score=acceptance_score,
        decision_reason=decision_reason,
        original=original,
    )


def _build_pending_envoy_popup_from_dialogue(world, dialogue):
    """Recover popup payload for an active soft-stop dialogue."""
    from backend.display_names import proposal_display_name

    def _stamp_dialogue_id(popup: dict) -> dict:
        # W6-0 (BUG-CA-7): every popup shape derived from a dialogue carries
        # the identity the client must answer with.
        if dialogue.get("dialogue_id") is not None:
            popup["dialogue_id"] = dialogue["dialogue_id"]
        return popup

    context = dialogue.get("context", {})
    terms = context.get("counter_terms") or context.get("proposal") or {}
    # IQ-7 review R4 / R2 ([11]/[34]/[16]/[12]): a client's petition is
    # RE-PRICED on every read — `/pending_envoy`, `/mailbox/activate`, the
    # PL-14 safety valve — from the ONE re-pricer on its STORED subject,
    # and the result is written back into the dialogue (its stored
    # petition, popup payload, option descriptions, Talleyrand text), so
    # the price on the button is the price `grant_petition` applies. The
    # Grant option's availability is derived here too, never served from
    # the payload cached at delivery (the IGR-2 baked-flag pattern).
    from backend.game_logic.mailbox_payloads import refresh_client_petition_dialogue
    refreshed = refresh_client_petition_dialogue(world, dialogue)
    if isinstance(refreshed, dict) and refreshed:
        refreshed["is_counter_offer"] = False
        if "proposal_type_display" not in refreshed:
            proposal_type = refreshed.get("proposal_type", terms.get("type"))
            if proposal_type is not None:
                refreshed["proposal_type_display"] = proposal_display_name(proposal_type)
        return _stamp_dialogue_id(refreshed)
    # S14c (docs/EVENTS_SPEC.md §3.4 seam 4): a moment letter is re-planned
    # and re-stamped at every read — never the court-indexed fallbacks below.
    from backend.game_logic.moments import refresh_letter as _refresh_moment
    _moment_popup = _refresh_moment(world, dialogue)
    if isinstance(_moment_popup, dict) and _moment_popup:
        _moment_popup = dict(_moment_popup)
        _moment_popup["is_counter_offer"] = False
        return _stamp_dialogue_id(_moment_popup)
    # DD-1 Slice B: a treaty letter (an incoming proposal, a counter) is
    # re-stamped from the ONE verdict on every read — the popup's `options`
    # mirror carries `enabled` / `reason` for its Accept.
    from backend.game_logic.treaty import refresh_letter_verdict
    refresh_letter_verdict(world, dialogue)
    popup_payload = dialogue.get("popup_payload") or context.get("popup_payload")
    if isinstance(popup_payload, dict) and popup_payload:
        popup = popup_payload.copy()
        popup["is_counter_offer"] = dialogue.get("type", "") in (
            "counter_offer", "counter_offer_response"
        )
        if "proposal_type_display" not in popup:
            proposal_type = popup.get("proposal_type", terms.get("type"))
            if proposal_type is not None:
                popup["proposal_type_display"] = proposal_display_name(proposal_type)
        return _stamp_dialogue_id(popup)

    existing_popup = getattr(world, "incoming_proposal_popup", None)
    expected_nation = dialogue.get("target_nation") or context.get("source_nation") or ""  # S14C-X9
    expected_type = terms.get("type")
    if isinstance(existing_popup, dict) and existing_popup:
        if (
            existing_popup.get("from_nation") == expected_nation
            and (not expected_type or existing_popup.get("proposal_type") == expected_type)
        ):
            popup = existing_popup.copy()
            popup["is_counter_offer"] = dialogue.get("type", "") in (
                "counter_offer", "counter_offer_response"
            )
            if "proposal_type_display" not in popup:
                proposal_type = popup.get("proposal_type", expected_type)
                if proposal_type is not None:
                    popup["proposal_type_display"] = proposal_display_name(proposal_type)
            return _stamp_dialogue_id(popup)

    return _stamp_dialogue_id(_build_pending_envoy_popup_from_terms(
        world,
        nation=expected_nation,
        terms=terms,
        assessment=dialogue.get("talleyrand_text", ""),
        is_counter_offer=dialogue.get("type", "") in ("counter_offer", "counter_offer_response"),
        acceptance_score=context.get("acceptance_score"),
        decision_reason=context.get("decision_reason", ""),
        original=context.get("original_proposal"),
    ))


@app.get("/pending_envoy")
def get_pending_envoy():
    """Return the current active mailbox item for envoy recovery.

    Session 2 follow-up: Active-item-only. If no active mailbox item
    (queued-only or non-mailbox active), returns has_pending=false with
    accurate count. GET /mailbox is the authoritative browse surface.

    SC-5 reversal commit 2 (Slice G1): incoming settlement offers are
    now first-class mailbox items. Save-loaded saves that carry
    pending settlement offers get promoted into the mailbox queue on
    every read so the badge / pending_envoy / mailbox surfaces stay
    consistent.
    """
    from backend.game_logic.settlement_offers import (
        build_ally_settlement_petition_popup,
        refresh_ally_petition_availability,
        build_incoming_settlement_offer_popup,
        promote_pending_settlement_offers,
    )

    world = game_state["world"]
    promote_pending_settlement_offers(world)
    dm = world.dialogue_manager

    result = {
        "success": True,
        "has_pending": False,
        "pending_envoy_count": int(dm.get_mailbox_count()),
        "pending_lapsing_count": int(dm.get_lapsing_count(int(world.current_turn))),
        "pending_free_letter_count": _free_letter_count(world),   # FUN-4: the free ones among them
        "pending_lapsing_petitions": _pending_lapsing_petitions(world),
        "pending_lapsing_moments": _pending_lapsing_moments(world),   # S14C-X26
        "pending_marshal_decisions": _pending_marshal_decisions(world),
    }

    current = dm.peek()
    if current and current.get("type", "") in dm.SOFT_STOP_MAILBOX_TYPES:
        dtype = current.get("type", "")
        if dtype == "incoming_settlement_offer":
            result["has_pending"] = True
            result["dialogue_type"] = dtype
            # REBUILD every read, exactly like /mailbox/activate's arm: the
            # offer's status-quo clause is DERIVED from current controllers,
            # so serving the payload cached at creation described the map of
            # the turn the offer was DRAFTED (live: a turn-3 offer read at
            # turn 7 still claimed Britain held Flanders and Orleanais —
            # Spain had retaken both).
            popup = build_incoming_settlement_offer_popup(world, current)
            current["popup_payload"] = popup
            # DD-1 Slice B: the offer's Review arm re-stamped from the ONE
            # verdict (the war France does not lead, the war gone one-on-one,
            # the package the courts would not sign) on every read.
            from backend.game_logic.treaty import refresh_letter_verdict
            refresh_letter_verdict(world, current)
            result["incoming_settlement_offer"] = popup
        elif dtype == "ally_settlement_petition":
            result["has_pending"] = True
            result["dialogue_type"] = dtype
            # SR-2a (AAR-26): the Grant / Honor arm is re-derived on every
            # read from the live table, never served from the cached payload.
            popup = refresh_ally_petition_availability(world, current)
            result["diplomatic_dialogue"] = popup
        elif dtype in ("incoming_proposal", "counter_offer",
                       "counter_offer_response", "incoming_ultimatum"):
            # NA-5: ultimatums recover through the same popup transport —
            # the payload carries is_ultimatum so the popup renders the
            # ultimatum register.
            # Row FUN, FUN-4: opened by the player — answered like any letter.
            from backend.game_logic import envoys as _envoys
            _envoys.mark_opened(current)
            result["has_pending"] = True
            result["dialogue_type"] = dtype
            result["incoming_proposal"] = _build_pending_envoy_popup_from_dialogue(
                world, current
            )

    # S14D-X48 (October 23, 2026, found by the letter's re-shot frame): this
    # road — the rail's "Read the letter", the recovery poll — returned the
    # popup WITHOUT the first-open chokepoint, so a moment letter opened from
    # the rail never carried its sixth part. The one helper, on a copy.
    return _wire_result_dialogues(world, result)


@app.get("/mailbox")
def get_mailbox():
    """Return ordered list of mailbox items for the inbox panel.

    Session 2 follow-up: Authoritative browse surface for pending diplomacy.

    SC-5 reversal commit 2 (Slice G1): incoming settlement offers are
    first-class mailbox rows. Save-loaded saves get promoted on first
    read so badge counts stay accurate across game sessions.
    """
    from backend.game_logic.envoy_digest import build_envoy_digest
    from backend.game_logic.settlement_offers import (
        promote_pending_settlement_offers,
    )

    world = game_state["world"]
    promote_pending_settlement_offers(world)
    dm = world.dialogue_manager

    # S14E-27: the world is the reader of a row's reason (the sender's tier).
    items = list(dm.get_mailbox_items(world))
    return {
        "success": True,
        "items": items,
        "count": len(items),
        # IGR-F: the letter-book rides the browse surface too, so the panel
        # gets rows AND their inline-answerable subset from one call. Same
        # derived builder as build_base_response — one source, no drift.
        "envoy_digest": build_envoy_digest(world),
    }


class MailboxActivateRequest(BaseModel):
    mailbox_id: int


@app.post("/mailbox/activate")
def activate_mailbox_item(request: MailboxActivateRequest):
    """Swap a queued mailbox item into the active slot.

    Session 2 follow-up: Returns the popup-safe payload for the newly
    active item. The previously active item returns to queue.

    SC-5 reversal commit 2 (Slice G1): incoming settlement offers
    activate into the popup the same way ordinary proposals do.
    Save-loaded saves get promoted into the mailbox queue first so the
    selected `mailbox_id` resolves to a real dialogue.
    """
    from backend.game_logic.settlement_offers import (
        build_ally_settlement_petition_popup,
        refresh_ally_petition_availability,
        build_incoming_settlement_offer_popup,
        promote_pending_settlement_offers,
    )

    world = game_state["world"]
    # GE-1 R6: the twelfth guard — the letter-book is not opened on a war
    # that is over (the eleven POST siblings refuse the same way). Before
    # the promotion below, which mutates.
    if world.game_over:
        # Review round: the bare dict carried no `count`, and the client
        # reads it before `success` — the badge was zeroed while letters
        # stood. Through the refusal builder, with the book's own count.
        _dm_over = world.dialogue_manager
        return _refusal_response(
            world, message="The war is over.", victory=world.victory,
            activation_blocked=True,
            items=list(_dm_over.get_mailbox_items()),
            count=int(_dm_over.get_mailbox_count()))
    promote_pending_settlement_offers(world)
    dm = world.dialogue_manager

    # Read the blocker BEFORE activating — a successful activation clears it.
    blocker = dm.active_blocker_type()
    dialogue = dm.activate_mailbox_item(request.mailbox_id)

    if dialogue is None:
        # Aug 23, 2026: this used to answer "Item not found or activation
        # blocked by current dialogue" — one string for two unrelated causes,
        # naming neither. This is also the route the mailbox panel's own row
        # click takes AFTER the panel has hidden itself, so the player is left
        # looking at an empty screen being told something they cannot see is
        # in the way. Two causes, two sentences, and the blocker by name.
        if blocker:
            from backend.display_names import dialogue_display_name
            named = dialogue_display_name(blocker)
            # Number-neutral — see the note at the sibling refusal.
            message = (f"{named[:1].upper()}{named[1:]} still stands before "
                       f"you, Sire — settle that first.")
        else:
            message = "That letter is no longer in the mailbox, Sire."
        return {
            "success": False,
            "message": message,
            # The client hides the panel on a BLOCKED refusal so the matter it
            # names is actually visible (the panel is CanvasLayer 119; the
            # dialogue modals it points at are 110).
            "activation_blocked": bool(blocker),
            "items": list(dm.get_mailbox_items()),
            "count": int(dm.get_mailbox_count()),
        }

    dtype = dialogue.get("type", "")
    result = {
        "success": True,
        "dialogue_type": dtype,
        "items": list(dm.get_mailbox_items()),
        "count": int(dm.get_mailbox_count()),
    }

    if dtype in ("incoming_proposal", "counter_offer",
                 "counter_offer_response", "incoming_ultimatum"):
        # Row FUN, FUN-4: a free letter the player opens is answered like
        # every other letter from here (`envoys.mark_opened`).
        from backend.game_logic import envoys as _envoys
        _envoys.mark_opened(dialogue)
        popup = _build_pending_envoy_popup_from_dialogue(world, dialogue)
        dialogue["popup_payload"] = popup.copy()
        # PC15-10 B0 (F7-3): return-only — the client shows THIS payload
        # immediately, so writing `world.incoming_proposal_popup` as well
        # queued a second copy that the next /command delivered AGAIN
        # (double-delivery of the same envoy). The PL-14 safety valve reads
        # `pending_diplomatic_dialogue`, not this field, so answerability
        # is untouched.
        result["incoming_proposal"] = popup
    elif dtype == "incoming_settlement_offer":
        # REBUILD every activation, exactly like the proposal arm above. The
        # offer's territorial clause is DERIVED from current controllers
        # (`_derive_status_quo_lines` — since DDB-X9 the ratifier's own
        # `status_quo_forecast_lines`, as the review reads them), so
        # re-showing a cached payload told
        # the player who held what on the turn the offer ARRIVED: a turn-3
        # offer re-opened on turn 8 still read "Austria retains Swabia"
        # after France had retaken it — false facts on the surface where
        # peace is accepted or refused.
        popup = build_incoming_settlement_offer_popup(world, dialogue)
        dialogue["popup_payload"] = popup
        # DD-1 Slice B: re-stamped from the ONE verdict on activation too.
        from backend.game_logic.treaty import refresh_letter_verdict
        refresh_letter_verdict(world, dialogue)
        result["incoming_settlement_offer"] = popup
    elif dtype == "ally_settlement_petition":
        # SR-2a (AAR-26): re-derived on activation as on the poll.
        popup = refresh_ally_petition_availability(world, dialogue)
        result["diplomatic_dialogue"] = popup

    # S14D-X48: the mailbox's activation road, wired like the poll above.
    return _wire_result_dialogues(world, result)


class MailboxRespondRequest(BaseModel):
    mailbox_id: int
    choice: str


@app.post("/mailbox/respond")
def respond_to_mailbox_item(request: MailboxRespondRequest):
    """IGR-F: answer ONE letter-book row without opening it as a modal.

    `handle_diplomatic_dialogue_response` reads only the ACTIVE dialogue and
    refuses a `dialogue_id` that is not the current top (the W6-0 identity
    binding, which exists because answering Britain's settlement offer once
    rejected Saxony's never-seen proposal). So a per-row answer is only legal
    as activate-then-respond, and doing that in two client calls would
    re-open exactly the race the binding forbids: the id can go stale between
    them. Resolving the id server-side from the `mailbox_id` the player
    actually clicked preserves the binding by construction.

    Scoped deliberately: only a row the letter-book OWNS may be answered
    here. Anything else — a great power's ask, an ultimatum, a settlement
    offer, a peace or an alliance from a minor — must be opened in full, so
    this endpoint can never become a way to accept a consequential treaty
    with one unconsidered click.
    """
    from backend.game_logic.envoy_digest import is_routine_small_court
    from backend.game_logic.settlement_offers import (
        promote_pending_settlement_offers,
    )

    world = game_state["world"]
    if world.game_over:
        return _refusal_response(
            world, message="The war is over.",
            game_over=True, victory=world.victory)

    promote_pending_settlement_offers(world)
    dm = world.dialogue_manager

    target = None
    for candidate in ([dm.peek()] if dm.peek() else []) + list(dm.iter_queue()):
        if int(candidate.get("mailbox_id", 0)) == int(request.mailbox_id):
            target = candidate
            break

    def _refuse(message: str) -> dict:
        # IGR-F review [1]: a refused click must not eat a queued popup either.
        response = build_base_response(
            world, success=False, message=message,
            include_popup_passthroughs=False,
            digest_row_failed=int(request.mailbox_id))
        _fill_popup_keys_without_draining(response)
        return response

    if target is None:
        return _refuse(
            "That letter is no longer among the pending envoys, Sire.")

    if not is_routine_small_court(target, world):
        return _refuse("That matter is too weighty to answer from the "
                       "letter-book, Sire. Open it in full.")

    # Read the blocker BEFORE activating — a successful activation clears it.
    blocker = dm.active_blocker_type()
    activated = dm.activate_mailbox_item(int(request.mailbox_id))
    if activated is None:
        # activate_mailbox_item refuses while a hard-stop / hybrid / STAGED
        # local-planning dialogue holds the active slot. Say so rather than
        # firing an answer that would land somewhere else — but NAME it.
        # The old copy ("Another matter holds your attention, Sire. Settle it
        # before answering the lesser courts.") was measured live against a
        # Talleyrand advisory the player had no way to see, making it an
        # instruction with no action behind it. Read-outs no longer reach here
        # at all (DialogueManager.DISPOSABLE_ACTIVE_TYPES); what does reach
        # here is real, staged, and has a surface the player can be sent to.
        if blocker:
            from backend.display_names import dialogue_display_name
            named = dialogue_display_name(blocker)
            response = _refuse(
                # Number-neutral: several display strings are plural noun
                # phrases ("the terms you are drafting"), and "…is still
                # before you" read as a grammar bug to the player.
                f"{named[:1].upper()}{named[1:]} still awaits your word, "
                f"Sire. Settle that before answering the lesser courts.")
            response["activation_blocked"] = True
            return response
        return _refuse("That letter cannot be answered from the letter-book "
                       "just now, Sire. Open it in full.")

    response = _respond_to_dialogue_sync(
        request.choice,
        dialogue_id=activated.get("dialogue_id"),
        suppress_result_popup=True,
    )
    response["digest_row_answered"] = int(request.mailbox_id)
    return response


# ════════════════════════════════════════════════════════════
# DIPLOMATIC LEDGER ENDPOINT (Session 8A)
# ════════════════════════════════════════════════════════════

def _quote_field_marshal(name: str):
    """CC-3: our corps in the field by its roster key (or a case variant) —
    the only marshal a map gesture can address — else None."""
    if not name:
        return None
    from backend.commands.order_quotes import _field_marshals
    m = world.get_marshal(name)
    return m if m is not None and m in _field_marshals(world) else None


@app.get("/march_quotes")
def get_march_quotes_endpoint(region: str = "", marshal: str = "", dest: str = "",
                              enemy: str = "", ally: str = "", marshals: str = "",
                              take: str = ""):
    """CC-2 "March here": every click order the province panel offers at
    `region`, quoted from the order's own pure readers
    (`backend/commands/order_quotes.py`). READ-ONLY — it runs no command,
    touches no popup queue and records nothing, so the panel may ask it
    whenever it opens.

    CC-3 "Select, click, Enter": with `marshal`, the ONE quote a map gesture
    opens its confirm card on — `dest` (a march), `enemy` (an attack on a
    corps we SEE and are at war with — an unseen one is refused without a
    word of where he is) or `ally` (a support) — as ``{"success", "quote"}``,
    the very dict the panel's rows carry.

    CC-5 group orders: with `marshals` (comma-separated roster keys) and
    `dest`, every member's march there, in the group's order —
    ``{"success", "dest", "ap_left", "quotes"}`` (`order_quotes.
    group_march_quotes`) — the one card a Ctrl-click group opens."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    if marshals:
        if not dest or world.get_region(dest) is None:
            return {"success": False, "message": f"Unknown province: {dest}"}
        try:
            from backend.commands.order_quotes import group_march_quotes
            names = [n.strip() for n in marshals.split(",") if n.strip()]
            return group_march_quotes(world, names, dest)
        except Exception as e:
            _errors.report(e, "main.get_march_quotes_endpoint: the group's quotes", every=True)
            return {"success": False, "error": str(e),
                    **_errors.debug_fields(e, "main.get_march_quotes_endpoint: the group's quotes", DEBUG_MODE)}
    if marshal:
        try:
            from backend.commands.order_quotes import attack_quote, march_quote, support_quote
            subject = _quote_field_marshal(marshal)
            if subject is None:
                return {"success": False, "message": f"No corps of ours in the field named {marshal}."}
            if take:
                # Row PW: the order that takes a province — the one he STANDS
                # in (`take=1`), or one within his reach, by name.
                from backend.commands.order_quotes import take_quote, with_fear
                named = "" if take in ("1", "here") else take
                if named and world.get_region(named) is None:
                    return {"success": False, "message": f"Unknown province: {named}"}
                # Row FUN, FUN-2: a capture that erases a court or carries a
                # court past the line of fear says so on the card.
                return {"success": True, "quote": with_fear(
                    world, subject, take_quote(world, subject, named),
                    named or str(subject.location or ""))}
            if dest:
                if world.get_region(dest) is None:
                    return {"success": False, "message": f"Unknown province: {dest}"}
                # (row PW: the click road — a province in reach is the move)
                _dest_quote = march_quote(world, subject, dest, click=True)
                # Row IC, Session 2 (IC-7): what he may do on arrival —
                # the march card's small "then …" pick.
                if _dest_quote.get("ok") and dest != subject.location:
                    from backend.commands.order_quotes import march_thens
                    _dest_quote["thens"] = _quote_alternatives(
                        lambda read: march_thens(world, subject, dest, read))
                # Row FUN, FUN-1 (November 25, 2026): a march refused at a sea
                # crossing offers the landing that crosses it, as a button on
                # the card (the refused card already draws `alts`).
                _crossing = _dest_quote.get("crossing") if not _dest_quote.get("ok") else None
                # Row FUN, FUN-5: a closed strait offers no landing — its
                # refusal names the ways through (`seas.strait_ways_through`).
                if (isinstance(_crossing, dict) and _crossing.get("to")
                        and _crossing.get("kind") != "strait"):
                    from backend.commands.order_quotes import landing_alts
                    _dest_quote["alts"] = _quote_alternatives(
                        lambda read: landing_alts(world, subject, str(_crossing["to"]), read))
                # Row FUN, FUN-2: a march that takes the province on arrival
                # says what the capture costs (the ground reading's `takes`).
                _dest_ground = _dest_quote.get("ground") or {}
                if _dest_ground.get("takes") is True:
                    from backend.commands.order_quotes import with_fear
                    _dest_quote = with_fear(world, subject, _dest_quote, dest)
                elif (str(_dest_ground.get("code") or "") in ("takes_if_open", "garrison_unsure")
                      or (str(_dest_ground.get("code") or "") == "enemy_corps"
                          and _dest_ground.get("takes") is False)):
                    # the province MAY fall to the march: said as a battle's ("if …").
                    # An enemy corps standing there (the real-client press, Nov 27):
                    # the card's "Attack him instead" chip sends the battle at once,
                    # with no card of its own, so its price is said here, first.
                    from backend.commands.order_quotes import with_fear
                    _dest_quote = with_fear(world, subject, _dest_quote, dest, attack=True)
                return {"success": True, "quote": _dest_quote}
            if enemy:
                foe = world.get_marshal(enemy)
                player = world.player_nation
                seen = foe is not None and int(getattr(foe, "strength", 0) or 0) > 0 and any(
                    (row.get("name") if isinstance(row, dict) else getattr(row, "name", "")) == foe.name
                    for row in world.get_visible_enemies_in_region(foe.location, player))
                if not seen or not world.is_at_war(player, foe.nation):
                    return {"success": False, "message": f"No enemy corps named {enemy} in sight."}
                _enemy_quote = attack_quote(world, subject, foe)
                # Row IC, Session 2 (IC-7): the other simple orders against
                # him — chase, bombard, charge, an attack held back — each
                # its own line read by the read-back's reader.
                from backend.commands.order_quotes import enemy_alts
                _enemy_quote["alts"] = _quote_alternatives(
                    lambda read: enemy_alts(world, subject, foe, read))
                # Row FUN, FUN-2: a battle that may take his province — the
                # capture's cost said on the card ("If this attack takes …").
                from backend.commands.order_quotes import with_fear
                _enemy_quote = with_fear(world, subject, _enemy_quote,
                                         str(foe.location or ""), attack=True)
                return {"success": True, "quote": _enemy_quote}
            if ally:
                friend = world.get_marshal(ally)
                if friend is None or friend.nation != world.player_nation:
                    return {"success": False, "message": f"No corps of ours named {ally}."}
                return {"success": True, "quote": support_quote(world, subject, friend)}
            return {"success": False, "message": "Name a dest, an enemy or an ally to quote."}
        except Exception as e:
            _errors.report(e, "main.get_march_quotes_endpoint: the exact quote", every=True)
            return {"success": False, "error": str(e),
                    **_errors.debug_fields(e, "main.get_march_quotes_endpoint: the exact quote", DEBUG_MODE)}
    if not region or world.get_region(region) is None:
        return {"success": False, "message": f"Unknown province: {region}", "region": region}
    try:
        from backend.commands.order_quotes import look_rows, march_quotes_for_region
        quoted = march_quotes_for_region(world, region)
        # Row IC, Session 2 (IC-7): "Look at it" — our corps that can scout
        # this province from where they stand.
        quoted["look"] = look_rows(world, region)
        # Row FUN, FUN-2 (the real-client press, Nov 27): the panel's march and
        # attack chips send at once, with no card — what the province falling
        # would cost rides the same GET, said above them with the peace button.
        try:
            from backend.game_logic import fear as _fear
            _erase = _fear.capture_warning(world, region, world.player_nation, attack=True)
        except Exception as _exc:
            _errors.report(_exc, "main.get_march_quotes_endpoint: fear.capture_warning")
            _erase = None
        if _erase:
            quoted["erase"] = _erase
        # Row BA (BA-3): a day of battle open on this field rides the panel's
        # one GET — the same block the table reads.
        from backend.game_logic import battle_day as _day
        for _block in _day.blocks(world):
            if _block.get("field") == region or _block.get("field_shown") == region:
                quoted["day"] = {k: v for k, v in _block.items() if k != "reply_diorama"}
                break
        return quoted
    except Exception as e:
        _errors.report(e, "main.get_march_quotes_endpoint: the quotes", every=True)
        return {"success": False, "region": region, "error": str(e),
                **_errors.debug_fields(e, "main.get_march_quotes_endpoint: the quotes", DEBUG_MODE)}


def _quote_alternatives(build) -> list:
    """Row IC, Session 2 (IC-7): the rows of a card's alternative orders —
    `build(read)` with the read-back's own reader (`parse_preview.read_one`,
    the built-in parser, never the model), under the read-back's lock. A
    failure costs the card its extra buttons, never the quote."""
    from backend.commands import parse_preview as _pp
    try:
        with _pp.reading():
            return list(build(lambda line: _pp.read_one(world, line, **_directive_readers())))
    except Exception as _exc:
        _errors.report(_exc, "main._quote_alternatives")
        return []


@app.get("/march_reach")
def get_march_reach_endpoint(marshal: str = ""):
    """CC-3 "Select, click, Enter": where a selected corps of ours can march
    and in how many turns — every province at once
    (`order_quotes.march_reach`, one pathfinding pass per rung — Rule 8), for
    the map's ETA tint and the ghost road under the cursor. READ-ONLY, like
    `/march_quotes`; asked once per selection, never per response."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    subject = _quote_field_marshal(marshal)
    if subject is None:
        return {"success": False, "message": f"No corps of ours in the field named {marshal}."}
    try:
        from backend.commands.order_quotes import march_reach
        return march_reach(world, subject)
    except Exception as e:
        _errors.report(e, "main.get_march_reach_endpoint: the reach", every=True)
        return {"success": False, "error": str(e),
                **_errors.debug_fields(e, "main.get_march_reach_endpoint: the reach", DEBUG_MODE)}


@app.get("/directive_quote")
def get_directive_quote_endpoint(line: str = "", click: str = ""):
    """Row IC, the directive: THE LIST of an order to several marshals — who it
    goes to, each man's order, its price, whether he may object, who will not
    go and why, and the total against the actions in hand
    (`backend/commands/directive.py::quote`). For the openers that are not a
    typed line: a group selected on the map and sent to a province (`click=1`:
    each man's own plain order, as his single click sends it), a selected
    group's Hold / Fortify / Drill, a TO DECIDE row. READ-ONLY — it carries
    out nothing, spends nothing, casts no die and never calls the model; a
    typed line gets the same list from `/command` with `list_first`."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    text = str(line or "")[:500]
    try:
        from backend.commands import directive as _directive
        from backend.commands import group_orders as _group
        from backend.commands import parse_preview as _pp
        readers = _directive_readers()
        with _pp.reading():
            found = _directive.address(world, text)
            if found is None:
                return {"success": False, "message": "That is an order for one marshal, not for several."}
            parse_text = text
            if found.get("kind") == "army":
                in_field = {m.name for m in world.get_field_marshals()}
                lead = next((n for n in found.get("names") or [] if n in in_field), None)
                if lead is None:
                    return {"success": False,
                            "message": f"The {found['army']} has no corps in the field to take an order."}
                parse_text = f"{lead}, {_group.second_person(found['rest'])}"
            parsed = _pp.mock_parse(world, parse_text, get_llm_game_state, _STATE_EPOCH)
            built = _group.build(world, _pp._preview_parser(),
                                 _pp._llm_state(world, get_llm_game_state, _STATE_EPOCH),
                                 text, parsed, address=found,
                                 click=str(click).strip().lower() in ("1", "true", "yes"))
            if built is None:
                return {"success": False,
                        "message": ("That order is not one several corps take together — "
                                    "give it to one marshal.")}
            if built[0] == "result":
                return {"success": False, "message": str(built[1].get("message") or "")}
            listing = _directive._quote_locked(world, built[1], readers)
        return {"success": True, "directive": listing}
    except Exception as e:
        _errors.report(e, "main.get_directive_quote_endpoint: the list", every=True)
        return {"success": False, "error": str(e),
                **_errors.debug_fields(e, "main.get_directive_quote_endpoint: the list", DEBUG_MODE)}


def _posts_in_flight() -> bool:
    """UI-6: whether a POST holds the state lock, or waits for it, right now
    (an end turn mutates for seconds; the readback answers "busy" rather than
    read a half-moved world). WS-6: COUNTED by `serialize_state_mutations`,
    not read off the lock — the readback itself now holds that lock while it
    reads (`_LOCKED_READS`), and its own hold is not a POST."""
    return _POSTS_IN_FLIGHT > 0


def _premise_reading(text: str, target_world) -> tuple:
    """UI-6 the readback's premise stage — `_command_parse`'s own (SF-CMD-1
    W2): the premise read off the sentence (pure) and checked against the
    board the player can see. Returns `(the rest of the line, refused)`;
    nothing is written."""
    from backend.ai.condition_grammar import (A_PREMISE_IS_CHECKED_AT_ISSUANCE,
                                              premise_refusal, split_premise)
    if not A_PREMISE_IS_CHECKED_AT_ISSUANCE:
        return text, False
    player = target_world.player_nation
    rest, premise = split_premise(
        text, [m.name for m in target_world.marshals.values() if m.nation != player],
        list(target_world.regions.keys()),
        [m.name for m in target_world.marshals.values() if m.nation == player])
    return rest, bool(premise and premise_refusal(target_world, premise))


@app.get("/parse_preview")
def get_parse_preview(line: str = ""):
    """UI-6 "The readback" (Session UI-6, November 13, 2026): how a typed
    line WOULD be read — marshal, verb, target, price, clock, objection, or
    the refusal — before Enter. NEVER executes, never spends an action, never
    calls the model, never writes history, a popup or a trace; a line the
    live model would read answers "secretary" and quotes nothing (GR6); a
    commander out of sight is read by name and side as `/command` reads him
    and nothing of where he stands or what he fields rides the reading (R5,
    the doctrine of `llm_client._askable_enemy_names`); every number an int
    (GR2). `backend/commands/parse_preview.py` is the reader; the
    main.py-local pieces ride in at call time (tests swap the world and the
    parser)."""
    clipped = str(line or "")[:500]
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    try:
        from backend.commands import parse_preview as _pp
        return _pp.preview(
            world, clipped,
            llm_state=get_llm_game_state, epoch=_STATE_EPOCH,
            lost_marshal_refusal=_addressed_lost_marshal_refusal,
            why_rx=_WHY_RX, live_llm=getattr(parser, "llm", None),
            posts_in_flight=_posts_in_flight,
            unbound_addressee=executor._unbound_addressee,
            premise_reader=_premise_reading,
            interrupt_reader=_interrupt_reading)
    except Exception as e:
        _errors.report(e, "main.get_parse_preview: the readback")
        return {"success": True, "kind": "none", "line": clipped, "parts": [],
                "candidates": [], "epoch": int(_STATE_EPOCH)}


def _army_task_preset(army: str) -> dict:
    """Row IC, Session 3b: "Give it a task…" on an army's card — ONE ready
    sentence for a named army (`army_task.proposal`: its commander's own idea,
    said to the army). Read-only; nothing is sent and nothing is spent."""
    from backend.commands import army_task as _army_task
    from backend.game_logic import armies as _armies_mod
    kept = _armies_mod.find(world, army)
    if kept is None:
        return {"success": False, "message": "There is no army of that name"}
    offered = _army_task.proposal(world, kept)
    if not offered.get("line"):
        return {"success": False, "army": kept,
                "message": str(offered.get("why") or "The staff has no ready task for it")}
    return {"success": True, "army": kept, "line": str(offered["line"]),
            "lead": str(offered.get("lead") or ""), "why": str(offered.get("why") or "")}


@app.get("/task_presets")
def get_task_presets(marshal: str = "", army: str = ""):
    """Row IC, Session 2 (IC-8; INDEPENDENT_COMMAND_SPEC §8.2) — "Give him a
    task…": ready sentences for one of the player's marshals, with real names
    in them (`backend/commands/task_presets.py`). The first fills the command
    line, the rest are chips; nothing is sent and nothing is spent. Every
    sentence is read through the read-back here, and one that would be
    refused, or would go out with a part not taken, is not offered. The
    first-open line for a task rides the payload (`first_open`, screen
    `task`). Player marshals only (the fog boundary)."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    if str(army or "").strip():
        try:
            return _army_task_preset(str(army).strip())
        except Exception as e:
            _errors.report(e, "main.get_task_presets: the army's task")
            return {"success": False, "message": "The staff has no ready task for it"}
    try:
        from backend.commands import parse_preview as _pp
        from backend.commands import if_thens as _if_thens
        from backend.commands import task_presets as _tp
        from backend.display_names import humanize_entity_name as _hn
        from backend.game_logic import first_open as _first_open
        wanted = str(marshal or "").strip().lower()
        man = next((m for m in world.get_player_marshals()
                    if wanted in (m.name.lower(), _hn(m.name).lower())), None)
        if man is None or int(getattr(man, "strength", 0) or 0) <= 0:
            return {"success": False, "message": "No such marshal of ours in the field"}
        rows = []
        with _pp.reading():
            for label, line in _tp.build(world, man):
                reading = _pp.read_one(world, line, **_directive_readers())
                if (reading.get("kind") != "order" or not reading.get("ok")
                        or reading.get("understood")):
                    continue
                price = next((str(p.get("text") or "") for p in reading.get("parts") or []
                              if p.get("role") == "cost"), "")
                rows.append({"label": label, "line": line, "price": price,
                             "ap": int(reading.get("ap", 0) or 0)})
        payload = {"success": True, "marshal": man.name, "shown": _hn(man.name),
                   "literal": getattr(man, "personality", "") == "literal",
                   "if_thens": int(_if_thens.capacity(man)), "presets": rows}
        # Row IC, Session 3: whether he may be set on his own, and why not.
        from backend.game_logic import own_order as _own
        if _own._nature(man) in ("bold", "careful"):
            payload["own"] = {"can": not _own.why_not(world, man) and not _own.on_his_own(man),
                              "on_his_own": _own.on_his_own(man),
                              "why": _own.why_not(world, man, replacing=_own.on_his_own(man)),
                              "count": _own.count_words(world)}
            if payload["own"]["can"]:
                # Row IC, Session 4 (IC-13): his own idea in HIS words — the
                # `proposal` line's reader (a PREVIEW: nothing is recorded).
                idea = _own.proposal(world, man)
                said = str(idea.get("says") or "")
                if said:
                    payload["own"].update(says=said, speaker=man.name)
                    for row in rows:      # … and on HIS row of the ready tasks
                        if row.get("line") == idea.get("line"):
                            row.update(says=said, speaker=man.name)
                            break
        _first_open.attach(payload, world, "task")
        return payload
    except Exception as e:
        _errors.report(e, "main.get_task_presets")
        return {"success": False, "message": "The staff has no ready orders for him"}


@app.get("/diplomatic_preview")
def get_diplomatic_preview_endpoint(
    nation: str = "",
    mode: str = "",
    war_id: str = "",
    proposer_side: str = "",
    density: str = "medium",
):
    """S14d (docs/TABLE_LESSON_SPEC.md §2 line 1): the Cabinet's first-open line
    rides the `nations` and `preview` modes (never the settlement mode) on the
    fresh dict the payload builder returns — a pure read; the client
    acknowledges it when it draws the row (`POST /first_open`)."""
    payload = _diplomatic_preview_payload(nation=nation, mode=mode, war_id=war_id,
                                          proposer_side=proposer_side, density=density)
    if (isinstance(payload, dict) and payload.get("success")
            and str(payload.get("mode") or "") != "settlement"
            and game_state.get("world") is not None):
        from backend.game_logic import first_open
        first_open.attach(payload, game_state["world"], "cabinet")
    return payload


# S14G-22 (Pre-Deploy S14h part 2, October 26, 2026): what a court's row in the
# Cabinet's "Your courts" group says is waiting on the player, beside the
# [MISSION] tag the button already carries.
YOUR_COURTS_LETTER_WHY = "letter awaiting your answer"


def _wizard_your_courts(world, entries: dict, mission_target) -> list:
    """S14G-22: the Cabinet's "Your courts" group - the courts with business
    waiting on the player, drawn in ONE place above the At War / Treaties /
    Vassals / Neutral groups. The court list regroups by live state (Britain
    drops to Neutral after peace) and runs in roster order, so a court the
    player was working with moved between visits and cost a scroll to find
    (DD-B diplomacy #5: "20 notches for the Neutral group").

    Built only from facts the world already records:

    1. the court of the LIVE diplomatic mission (`mission_target`: the
       Cabinet's own `mission_is_live` read), first;
    2. every court with an unanswered letter in the mailbox
       (`DialogueManager.get_mailbox_items` - a lesser court's courtesy that
       does not lock the Cabinet, a settlement offer, an ally's petition),
       the active slot first, each court once.

    The world does NOT record a "last court visited" (the Cabinet's court
    pages are a read, `GET /diplomatic_preview?nation=`; nothing is written),
    so the group is built from these two. `entries` is the nation list's own
    `{court: entry}` - a letter from The Cabinet itself (a moment letter) or
    from a court out of the list names nobody here. Each row is the court's
    group entry plus `why` ('' for a mission-only court: its [MISSION] tag
    says it). [] when no court has anything waiting."""
    order: list = []
    why: dict = {}
    if mission_target and mission_target in entries:
        order.append(mission_target)
    try:
        letters = world.dialogue_manager.get_mailbox_items(world)
    except Exception as exc:
        _errors.report(exc, "main._wizard_your_courts: get_mailbox_items")
        letters = []
    for row in letters:
        court = str((row or {}).get("source_nation") or "")
        if court in entries:
            if court not in order:
                order.append(court)
            why[court] = YOUR_COURTS_LETTER_WHY
    return [dict(entries[court], why=why.get(court, "")) for court in order]


def _diplomatic_preview_payload(
    nation: str = "",
    mode: str = "",
    war_id: str = "",
    proposer_side: str = "",
    density: str = "medium",
):
    """Get diplomatic preview for the diplomacy wizard (§3c).

    Without ?nation: returns categorized nation list for Step 1.
    With ?nation=X: returns full preview for Step 2.
    """
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    if mode == "settlement":
        try:
            from backend.game_logic.settlement_staging import build_settlement_preview
            return _settlement_response_for_wire(build_settlement_preview(
                world,
                war_id=war_id,
                proposer_side=proposer_side or None,
                settlement_terms=[],
                actor_nation=getattr(world, "player_nation", "France"),
                density=density,
            ))
        except Exception as e:
            _errors.report(e, "main.get_diplomatic_preview_endpoint: the route", every=True)
            return {"success": False, "error": str(e), "mode": "settlement", "war_id": war_id, **_errors.debug_fields(e, "main.get_diplomatic_preview_endpoint: the route", DEBUG_MODE)}
    if not nation or not nation.strip():
        # Step 1: Return categorized nation list for the wizard
        try:
            from backend.display_names import STATE_DISPLAY as _STATE_DISPLAY_NAMES
            player = world.player_nation
            enemy_nations = list(getattr(world, 'enemy_nations', []))
            vassals = getattr(world, 'vassals', {})
            dp = int(getattr(world, 'diplomatic_points', 0))
            dm = world.dialogue_manager
            dialogue_pending = dm.is_hard_stop() or dm.has_current_turn_offers() or dm.is_local_planning()
            # PL-30: Distinguish blocking dialogue from deferred proposal result
            has_deferred_result = world.proposal_result_popup is not None

            categories = {"at_war": [], "treaties": [], "vassals": [], "neutral": []}
            entries_by_court: dict = {}   # S14G-22: the "Your courts" group reads these
            treaty_states = {"ARMISTICE", "OPEN_BORDERS", "NON_AGGRESSION",
                             "DEFENSIVE_ALLIANCE", "ALLIANCE"}

            from backend.game_logic.diplomacy import get_relation_descriptor

            # W2: Check for active mission target
            from backend.game_logic.diplomatic_dialogue import mission_is_live
            active_mission = getattr(world, 'active_diplomatic_mission', None)
            mission_target = None
            if mission_is_live(world):
                mission_target = active_mission.get("target")

            for n in enemy_nations:
                # Skip eliminated nations (no marshals with strength, no regions)
                has_forces = any(
                    m.strength > 0 for m in world.marshals.values() if m.nation == n
                )
                has_regions = any(
                    r.controller == n for r in world.regions.values()
                )
                if not has_forces and not has_regions:
                    continue

                diplo_key = world._make_diplo_key(player, n)
                state = world.diplomatic_states.get(diplo_key, "PEACE")
                is_vassal = n in vassals

                # W1: Relation score and descriptor
                relation = int(world.nation_relations.get(diplo_key, 0) or 0)
                relation_desc = get_relation_descriptor(relation)

                entry = {
                    "name": n,
                    "state": state,
                    "state_display": _STATE_DISPLAY_NAMES.get(state, state),
                    "is_vassal": is_vassal,
                    "relation": relation,
                    "relation_descriptor": relation_desc,
                    "has_active_mission": (mission_target == n),
                }
                entries_by_court[n] = entry

                if is_vassal:
                    entry["state_display"] = "Vassal"
                    categories["vassals"].append(entry)
                elif state == "WAR":
                    categories["at_war"].append(entry)
                elif state in treaty_states:
                    categories["treaties"].append(entry)
                else:
                    categories["neutral"].append(entry)

            return {
                "success": True,
                "mode": "nations",
                "dp_available": int(dp),
                "dialogue_pending": dialogue_pending,
                # S14E-X91 / S14E-X92: WHICH dialogue gates the wizard, and the
                # turn a standing call to arms keeps the Cabinet shut to.
                "dialogue_pending_name": _dialogue_pending_name(world),
                "cabinet_locked_until": _cabinet_locked_until(world),
                # S14G-6: whether a LETTER is what shuts it, and whose - the
                # wizard's notice names the courts; a lesser court's routine
                # letter is no part of the lock (S14G-D3).
                "cabinet_locked": bool(dm.has_current_turn_offers()),
                "cabinet_locked_by": _cabinet_locked_by(world),
                "pending_envoy_count": int(dm.get_mailbox_count()),
                "pending_lapsing_count": int(dm.get_lapsing_count(int(world.current_turn))),
                "pending_free_letter_count": _free_letter_count(world),   # FUN-4: the free ones among them
                "pending_lapsing_petitions": _pending_lapsing_petitions(world),
                "pending_lapsing_moments": _pending_lapsing_moments(world),   # S14C-X26
                "pending_marshal_decisions": _pending_marshal_decisions(world),
                "has_deferred_result": has_deferred_result,
                "categories": categories,
                # S14G-22: the courts with a mission running or a letter
                # waiting, above the groups (each also stays in its group).
                "your_courts": _wizard_your_courts(world, entries_by_court, mission_target),
                # GE-3: the wizard's top row — "The Congress of Paris" with
                # its honest gate terms (the executor's own list, in its
                # order) or, while it sits, the table's clock. None on an
                # unarmed world (the row is omitted).
                "congress": _wizard_congress(world),
                # VP-1 (S14b part 2): the Emperor's Designs row (None unarmed).
                "designs": _wizard_designs(world),
            }
        except Exception as e:
            _errors.report(e, "main.get_diplomatic_preview_endpoint: the route #2", every=True)
            return {"success": False, "error": str(e), **_errors.debug_fields(e, "main.get_diplomatic_preview_endpoint: the route #2", DEBUG_MODE)}
    try:
        from backend.game_logic.diplomacy import get_diplomatic_preview
        nation = nation.strip()
        # Reject self-proposal
        if nation == world.player_nation:
            return {"success": False, "error": "We cannot conduct diplomacy with ourselves, Your Excellency."}
        # Reject eliminated nations
        if nation in list(getattr(world, 'enemy_nations', [])):
            has_forces = any(m.strength > 0 for m in world.marshals.values() if m.nation == nation)
            has_regions = any(r.controller == nation for r in world.regions.values())
            if not has_forces and not has_regions:
                from backend.display_names import display_nation as _dn_elim
                from backend.display_names import with_definite_article as _art_elim
                return {"success": False, "error": f"{_art_elim(_dn_elim(nation), capitalize=True)} has been eliminated from the war."}
        preview = get_diplomatic_preview(world, nation)
        return {
            "success": True,
            "dialogue_pending": (
                world.dialogue_manager.is_hard_stop()
                or world.dialogue_manager.has_current_turn_offers()
                or world.dialogue_manager.is_local_planning()
            ),
            "dialogue_pending_name": _dialogue_pending_name(world),   # S14E-X91
            "cabinet_locked_until": _cabinet_locked_until(world),   # S14E-X92
            "cabinet_locked": bool(world.dialogue_manager.has_current_turn_offers()),   # S14G-6
            "cabinet_locked_by": _cabinet_locked_by(world),   # S14G-6
            "pending_envoy_count": int(world.dialogue_manager.get_mailbox_count()),
            "pending_lapsing_count": int(world.dialogue_manager.get_lapsing_count(int(world.current_turn))),
            "pending_free_letter_count": _free_letter_count(world),   # FUN-4: the free ones among them
            "pending_lapsing_petitions": _pending_lapsing_petitions(world),
            "pending_lapsing_moments": _pending_lapsing_moments(world),   # S14C-X26
            "pending_marshal_decisions": _pending_marshal_decisions(world),
            **preview,
        }
    except Exception as e:
        _errors.report(e, "main.get_diplomatic_preview_endpoint: the route #3", every=True)
        return {"success": False, "error": str(e), **_errors.debug_fields(e, "main.get_diplomatic_preview_endpoint: the route #3", DEBUG_MODE)}


@app.post("/diplomatic_preview")
def post_diplomatic_preview_endpoint(request: dict):
    """Preview draft diplomatic payloads.

    Slice C2 currently supports `{"mode": "settlement"}` only. This endpoint
    is preview-only and must not stage settlement_confirm or mutate world state.
    """
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    if request.get("mode") != "settlement":
        return {"success": False, "error": "unsupported_preview_mode"}
    try:
        from backend.game_logic.settlement_staging import (
            build_settlement_preview,
        )
        from backend.game_logic.settlement_validation import (
            validate_settlement_terms,
        )
        actor = request.get("actor_nation") or getattr(world, "player_nation", "France")
        terms = request.get("settlement_terms", [])
        war_id_str = str(request.get("war_id") or "")
        # SC-1: validate authored terms before building preview.
        war_instance = (getattr(world, "war_instances", {}) or {}).get(war_id_str) or {}
        actor_side = None
        for side in ("attackers", "defenders"):
            if actor in (war_instance.get(side) or []):
                actor_side = side
                break
        validation = validate_settlement_terms(
            terms,
            actor_nation=actor,
            player_nation=getattr(world, "player_nation", "France"),
            proposer_side=request.get("proposer_side"),
            actor_side_in_war=actor_side,
            covered_enemy_participants=request.get("covered_enemy_participants"),
            world=world,
            war_instance=war_instance,
        )
        if not validation.get("valid"):
            return {
                "success": False,
                "mode": "settlement",
                "war_id": war_id_str,
                "error": validation.get("error"),
                "error_index": validation.get("error_index"),
                "disabled_reason_display": validation.get("disabled_reason_display"),
                "mutated": False,
            }
        return _settlement_response_for_wire(build_settlement_preview(
            world,
            war_id=war_id_str,
            proposer_side=request.get("proposer_side"),
            settlement_terms=terms,
            covered_enemy_participants=request.get("covered_enemy_participants"),
            actor_nation=actor,
            density=str(request.get("density") or "medium"),
        ))
    except Exception as e:
        _errors.report(e, "main.post_diplomatic_preview_endpoint: the route", every=True)
        return {
            "success": False,
            "error": str(e),
            "mode": "settlement",
            "war_id": request.get("war_id"),
         **_errors.debug_fields(e, "main.post_diplomatic_preview_endpoint: the route", DEBUG_MODE)}


@app.get("/diplomatic_ledger")
def get_diplomatic_ledger():
    """Get the diplomatic ledger for the diplomatic ledger screen."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    try:
        from backend.game_logic.diplomatic_ledger import build_diplomatic_ledger
        ledger = build_diplomatic_ledger(world)
        payload = {"success": True, "ledger": ledger}
        _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
        return payload
    except Exception as e:
        _errors.report(e, "main.get_diplomatic_ledger: the route", every=True)
        return {"success": False, "error": str(e), **_errors.debug_fields(e, "main.get_diplomatic_ledger: the route", DEBUG_MODE)}


@app.post("/cancel_order")
async def cancel_order(request: Request):
    """Cancel a marshal's strategic order from the Orders tab."""
    try:
        if world.game_over:
            return _refusal_response(
                world, message="The war is over.",
                game_over=True, victory=world.victory)
        data = await request.json()
        marshal_name = data.get("marshal")
        if not marshal_name:
            return _refusal_response(
                world, message="No marshal specified.")

        if not game_state.get("world"):
            return _refusal_response(
                world, message="No active game")

        _waits = _a_battle_waits_refusal()     # FUN-B2: a battle waits for the player's word
        if _waits is not None:
            return _waits

        # Row IC, Session 2b: a man on his task to prove himself takes no
        # orders — said in the trial's own words, before the actions check
        # (with no action left the reply used to be "No actions remaining").
        from backend.game_logic import trial as _trial
        _on_task = world.get_marshal(str(marshal_name))
        if (_on_task is not None and _trial.on_trial(_on_task)
                and _on_task.nation == world.player_nation):
            return _refusal_response(world, message=_trial.refusal_words(_on_task))
        # Row IC, Session 3: a man ON HIS OWN is stood down free — before the
        # actions check (it costs none) — on the typed road's own words.
        from backend.game_logic import own_order as _own_cancel
        if (_on_task is not None and _own_cancel.on_his_own(_on_task)
                and _on_task.nation == world.player_nation
                and not world.dialogue_manager.is_hard_stop()):
            result = _own_cancel.stand_down(world, _on_task)
            result["action_info"] = world.get_action_info(0)
            return _build_result_response(result, world, drain_popups=False)

        # AP pre-check (matches typed cancel command flow)
        if world.actions_remaining <= 0:
            return _refusal_response(
                world, message="No actions remaining this turn.")

        # 2A-4: Dialogue guard — block cancel during active diplomatic dialogue.
        # FA slice 6 (FA-N62): the typed `cancel` blocks only on a HARD stop
        # (executor.py's gate); this button blocked on ANY pending dialogue —
        # refused on 12 of 12 ambient turns behind a letter that lapses on its
        # own — and named Talleyrand for a settlement offer. Same predicate,
        # and the stop is named.
        _blocking = (world.dialogue_manager.is_hard_stop())
        if _blocking:
            return _refusal_response(world, message=_cancel_blocked_message(world))

        command = {"action": "cancel", "marshal": marshal_name}
        result = executor._execute_cancel(command, game_state)

        # Deduct 1 AP for successful cancels (matches typed "cancel" command flow)
        # ACH-1: and say so — since CC-X15 this reply is read by the client's
        # `_on_command_result`, and with no `action_info` the button's cancel
        # printed no actions line where the typed one did.
        _spent = (world.spend_actions("cancel")["action_cost"]
                  if result.get("success") and not result.get("no_action_cost") else 0)
        result["action_info"] = world.get_action_info(_spent)

        # Non-draining (Aug 2026 health-check audit): the ledger's cancel
        # callback ignores the response body and just refreshes the ledger,
        # so a draining build here destroyed any queued choice popup.
        return _build_result_response(result, world, drain_popups=False)
    except Exception as e:
        _errors.report(e, "main.cancel_order: the route", every=True)
        import traceback
        traceback.print_exc()
        _resp = build_base_response(
            world, success=False, message=f"Error: {str(e)}", include_popup_passthroughs=False,
            **_errors.debug_fields(e, "main.cancel_order: the route", DEBUG_MODE))
        _fill_popup_keys_without_draining(_resp)
        return _resp


@app.get("/marshal_overview")
def get_marshal_overview():
    """Get the marshal overview for the Marshal Management screen."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    from backend.game_logic.marshal_overview import build_marshal_overview
    from backend.game_logic.jealousy import (
        GLORY_WINDOW,
        build_glory_ladder_payload,
    )
    from backend.game_logic.recruitment import build_recruitment_payload
    overview = build_marshal_overview(world)
    payload = {
        "success": True,
        "marshals": overview,
        # Jealousy v3.2: the player's glory ladder (Generals screen header)
        "glory_ladder": build_glory_ladder_payload(world),
        # A11 (CA9 row 3): the ladder header states its own window, and the
        # client INTERPOLATES this rather than re-hardcoding a number. The
        # caption said "last 5 turns" against a live GLORY_WINDOW of 8 —
        # stale since DR-2 lengthened it, and the only sentence in the
        # product that states the causal rule at all.
        "glory_window": int(GLORY_WINDOW),
        # Marshal recruitment: the commissionable candidate pool
        "recruitment": build_recruitment_payload(world),
        # Row MC: the order of precedence (and by renown, and by the season's
        # laurels) with the court's live quarrels and bonds
        "order": __import__("backend.game_logic.precedence",
                            fromlist=["order_payload"]).order_payload(world, world.player_nation),
        # CRT-9 (Oct 3, 2026): the two pools, so the screen can state them.
        "action_pools": __import__("backend.commands.state_probe",
                                   fromlist=["action_pools"]).action_pools(world),
    }
    # SR-7d DC-3a (DOCTRINES_SPEC §4a): OUR DOCTRINE above the ladder — name,
    # says, strength and flaw with their numbers, the cure's status. None on
    # a world whose scenario authors none.
    from backend.game_logic.doctrines import doctrine_payload
    payload["doctrine"] = doctrine_payload(world, world.player_nation)
    # G2 (the played campaign): the kings the Emperor has made — a crowned
    # marshal left this screen without a word.
    from backend.game_logic.crowns import reigning_rows
    payload["reigning"] = reigning_rows(world, world.player_nation)
    _attach_nation_identity_overrides(payload, world)   # NA-6 §11.8 stage 3
    return payload


def _wizard_congress(world):
    """GE-3: the Diplomacy wizard's step-1 Congress row — a slice of the
    ONE payload (`congress.build_congress_payload`)."""
    from backend.game_logic import congress
    payload = congress.build_congress_payload(world)
    if not payload:
        return None
    return {key: payload.get(key) for key in (
        "phase", "sitting", "available", "unavailable_reason", "gate_terms",
        "cost_text", "command", "state_line", "severity", "titled",
        "titled_needed", "day", "turns", "cooldown_left", "titled_means")
        if key in payload}


@app.get("/congress")
def get_congress():
    """GE-3 (ENDGAME_PLAN §2.4/§4): the Congress of Paris's table — every
    great power's stance, reason and price; the gate before a summons; the
    sitting's clock and the hold while it sits. Read-only; `{"armed": false}`
    where the campaign authors no endings."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    from backend.game_logic import congress
    active_world = game_state["world"]
    payload = congress.build_congress_payload(active_world) or {"armed": False}
    payload["success"] = True
    _attach_nation_identity_overrides(payload, active_world)
    return payload


def _wizard_designs(world):
    """VP-1: the Cabinet step-1 row — one line off the designs' one payload."""
    from backend.game_logic import imperial_designs
    return imperial_designs.wizard_row(world)


@app.get("/imperial_designs")
def get_imperial_designs():
    """VP-1 (docs/VP1_DESIGNS_SPEC.md §6): the Cabinet's road page — the three
    roads, their designs, gates, teeth and the Proclaim buttons, read off
    `imperial_designs.build_designs_payload` (the one payload every surface
    reads). `armed: False` on a world whose scenario authors no designs."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    from backend.game_logic import imperial_designs
    active_world = game_state["world"]
    payload = imperial_designs.build_designs_payload(active_world)
    payload = dict(payload) if payload is not None else {"roads": []}
    payload["armed"] = imperial_designs.armed(active_world)
    payload["success"] = True
    _attach_nation_identity_overrides(payload, active_world)
    if payload["armed"]:
        # S14d (docs/TABLE_LESSON_SPEC.md §2 line 2): the road page's first-open
        # line, on the endpoint's own dict (the drift pin reads the builder).
        from backend.game_logic import first_open
        first_open.attach(payload, active_world, "designs")
    return payload


@app.get("/formables")
def get_formables():
    """NA-6d §11.6-8 — the Formables button payload: every Class C template
    and Class T watcher with honest gate terms (never hidden, never dead).
    Rendered by the F1 diplomacy wizard's "Formable Nations" entry."""
    if not game_state.get("world"):
        return {"success": False, "message": "No active game"}
    from backend.game_logic.formations import build_formables_payload
    active_world = game_state["world"]
    payload = build_formables_payload(active_world)
    payload["success"] = True
    _attach_nation_identity_overrides(payload, active_world)
    if payload.get("formables"):
        # S14d part 1, second landing (the class sweep, TABLE_LESSON_SPEC §0 Q3):
        # the page's first-open line on the endpoint's own dict — never on an
        # empty catalogue, which the client says in place and does not latch.
        from backend.game_logic import first_open
        first_open.attach(payload, active_world, "formables")
    return payload


# ════════════════════════════════════════════════════════════
# NOTIFICATION ENDPOINTS (Phase 6.5)
# ════════════════════════════════════════════════════════════

# S14E-X162 (Golden Rule 2): the scorer's own working — `component_debug` (the
# ceilings, scales and shares it computed, all 0..1 floats) and the package's
# `raw_total_harshness` — rides every staged settlement preview in-process
# (the tests, `tools/_table_board_probe.py` and the Cabinet's blocker sentence
# read it) but NO .gd reads either key, and Godot crashes on a float. The wire
# copy leaves without them; the stored dialogue keeps both.
_SETTLEMENT_WIRE_DROPS = ("component_debug", "raw_total_harshness")


def _settlement_preview_for_wire(preview):
    """A `settlement_preview` body on a COPY with the scorer's debug dropped
    from its `acceptance` block; the same object when there is nothing to drop
    (so the stored body is never mutated, and a clean one is not re-copied)."""
    if not isinstance(preview, dict):
        return preview
    acceptance = preview.get("acceptance")
    if not isinstance(acceptance, dict) or not any(k in acceptance for k in _SETTLEMENT_WIRE_DROPS):
        return preview
    out = dict(preview)
    out["acceptance"] = {k: v for k, v in acceptance.items() if k not in _SETTLEMENT_WIRE_DROPS}
    return out


def _settlement_response_for_wire(payload):
    """A `build_settlement_preview` result (the `/diplomatic_preview`
    settlement mode, GET and POST) on a COPY whose `settlement_preview` body
    has left without the scorer's debug."""
    if not isinstance(payload, dict) or not isinstance(payload.get("settlement_preview"), dict):
        return payload
    clean = _settlement_preview_for_wire(payload["settlement_preview"])
    if clean is payload["settlement_preview"]:
        return payload
    out = dict(payload)
    out["settlement_preview"] = clean
    return out


def _dialogue_settlement_for_wire(dialogue):
    """A dialogue carrying a staged `settlement_preview`, on a COPY whose
    preview has left without the scorer's debug (see `_SETTLEMENT_WIRE_DROPS`)."""
    if not isinstance(dialogue, dict) or not isinstance(dialogue.get("settlement_preview"), dict):
        return dialogue
    clean = _settlement_preview_for_wire(dialogue["settlement_preview"])
    if clean is dialogue["settlement_preview"]:
        return dialogue
    out = dict(dialogue)
    out["settlement_preview"] = clean
    return out


def _wire_dialogue(active_world, dialogue):
    """S14d (docs/TABLE_LESSON_SPEC.md §3): a dialogue-borne payload leaves with
    its first-open line on a COPY — the stored dialogue never gains the key,
    so a re-serve after the acknowledgement carries none. Everything that is
    not a dialogue of a lined screen passes through untouched. S14E-X162: and a
    staged settlement table leaves without the scorer's debug floats, also on
    a copy."""
    from backend.game_logic import first_open
    return _dialogue_cabinet_lock_for_wire(
        active_world,
        _dialogue_dial_next_for_wire(
            active_world,
            _dialogue_settlement_for_wire(first_open.with_line(active_world, dialogue))))


def _dialogue_dial_next_for_wire(active_world, dialogue):
    """Row PW (PW-X13): the player's peace table leaves with what the NEXT
    press of each dial would do (`dial_next`, the dial's own dry run —
    `settlement_actions.dial_previews`) on a COPY: read fresh from the terms
    that stand, never stored. Anything else passes through untouched."""
    if not isinstance(dialogue, dict) or dialogue.get("dialogue_mode") != "PROPOSE":
        return dialogue
    try:
        from backend.game_logic.settlement_actions import dial_previews
        nxt = dial_previews(active_world, dialogue)
    except Exception as exc:
        from backend.errors import report
        report(exc, "main._dialogue_dial_next_for_wire: dial_previews")
        return dialogue
    if not nxt:
        return dialogue
    out = dict(dialogue)
    out["dial_next"] = nxt
    return out


def _dialogue_cabinet_lock_for_wire(active_world, dialogue):
    """S14G-6 (Pre-Deploy S14h part 1, October 26, 2026): a letter leaves with
    the lock's verdict on a COPY - `locks_cabinet` (bool), from the ONE
    predicate (`DialogueManager.letter_locks_cabinet`) - so the popup can say,
    under its buttons and in its body, whether leaving it unanswered shuts the
    Cabinet (a great court's letter, an ultimatum or a war decision does; a
    lesser court's routine letter does not - S14G-D3). The stored dialogue
    never gains the key. The letter is the dialogue itself (a
    `diplomatic_dialogue` payload) or the popup payload derived from it, found
    by its `dialogue_id`; anything that is not a held current-turn offer
    passes through untouched."""
    if not isinstance(dialogue, dict):
        return dialogue
    dm = getattr(active_world, "dialogue_manager", None)
    if dm is None:
        return dialogue
    item = dialogue if str(dialogue.get("type") or "") in dm.CURRENT_TURN_OFFER_TYPES \
        else dm.find_letter(dialogue.get("dialogue_id"))
    if not isinstance(item, dict) or str(item.get("type") or "") not in dm.CURRENT_TURN_OFFER_TYPES:
        return dialogue
    out = dict(dialogue)
    out["locks_cabinet"] = bool(dm.item_locks_cabinet(item))
    return out


def _wire_result_dialogues(active_world, result: dict) -> dict:
    """The same, for a GET's result dict (`/pending_envoy`, `/mailbox/activate`)."""
    if isinstance(result, dict):
        for key in ("incoming_proposal", "diplomatic_dialogue", "incoming_settlement_offer"):
            if isinstance(result.get(key), dict):
                result[key] = _wire_dialogue(active_world, result[key])
        # S14E-X162: the staged table also rides the /command response as a
        # top-level `settlement_preview` (the same body the dialogue carries).
        if isinstance(result.get("settlement_preview"), dict):
            result["settlement_preview"] = _settlement_preview_for_wire(result["settlement_preview"])
    return result


# S14E-X161 (Golden Rule 2): the objection payload leaves with floats the
# executor's own mechanic needs and no .gd reads: `severity` (the legacy 0..1
# scale, `concern_level` carries the same meaning in words), and the parse
# echoes (`original_order` / `original_command` / `parsed_command`, whose
# `confidence` is the parser's 0..1). The ONE float the client reads is the
# anti-pushover damper `trust_gain_modifier` (objection_dialog.gd prints
# "trust rewards x0.50" under it) — it goes as a whole percent (100 = nothing
# damped), and the dialog divides. The executor's `objection` dict stays as it
# is (it is `world.pending_objection`, and the answer handlers read it back).
_OBJECTION_ECHO_KEYS = ("original_order", "original_command", "parsed_command")


def _without_floats(value):
    """`value` with every float-valued dict entry and list item dropped,
    recursively — for payloads (the parse echoes) nobody on the wire reads."""
    if isinstance(value, dict):
        return {k: _without_floats(v) for k, v in value.items() if not isinstance(v, float)}
    if isinstance(value, (list, tuple)):
        return [_without_floats(v) for v in value if not isinstance(v, float)]
    return value


def _events_for_wire(events):
    """S14E-X172 (Golden Rule 2): the turn's events (`events`,
    `tactical_events`) are the busiest channel of every End Turn, and an event
    producer's working figure (the held-by-the-odds glory beat's `ratio`,
    0.396) put a float on it that no `.gd` reads - the beat's sentence already
    says the odds in words. The wire copy drops a float-valued field of an
    event; the stored events (the pending turn events, the log) keep it."""
    if not isinstance(events, (list, tuple)):
        return events
    return [_without_floats(e) if isinstance(e, dict) else e for e in events]


def _objection_for_wire(objection):
    """An objection payload on a COPY, float-free: no legacy `severity`, the
    damper as a whole percent, the parse echoes without their floats."""
    if not isinstance(objection, dict):
        return objection
    out = dict(objection)
    if isinstance(out.get("severity"), float):
        del out["severity"]
    if isinstance(out.get("trust_gain_modifier"), float):
        out["trust_gain_modifier"] = int(round(out["trust_gain_modifier"] * 100))
    for key in _OBJECTION_ECHO_KEYS:
        if key in out:
            out[key] = _without_floats(out[key])
    return out


def _wire_objection(response: dict) -> dict:
    """The objection a response carries (`objection`, and the tactical
    objection's top-level `severity` mirror) leaves float-free, on a copy."""
    if isinstance(response, dict):
        if isinstance(response.get("objection"), dict):
            response["objection"] = _objection_for_wire(response["objection"])
        if isinstance(response.get("severity"), float):
            del response["severity"]
    return response


class FirstOpenRequest(BaseModel):
    screen: str = ""


@app.post("/first_open")
async def first_open_endpoint(request: FirstOpenRequest):
    """S14d (docs/TABLE_LESSON_SPEC.md §3): the client's acknowledgement that a
    screen's first-open line was drawn — stamps the first-open store.
    Returns a TINY dict, never `build_base_response`: the base envelope drains
    draft notices and the relay's let-go even with popup passthroughs off
    (the IGR-X7 family), and the first draw of the table is exactly where a
    draft notice is pending. No autosave is written (the latch persists at
    the next end turn's autosave or a manual save, like every engine hint)."""
    active_world = game_state.get("world")
    screen = str(request.screen or "")
    if active_world is None:
        return {"success": False, "screen": screen, "turn": 0}
    from backend.game_logic import first_open
    ok = first_open.mark_seen(active_world, screen)
    if ok and screen == "battle_day":
        # Row BA, BA-5: the first day's line stands on the table that showed
        # it, and not on the day's next (`battle_day.the_days_line_was_shown`).
        from backend.game_logic import battle_day as _battle_day
        _battle_day.the_days_line_was_shown(active_world)
    return {"success": bool(ok), "screen": screen,
            "turn": int(getattr(active_world, "current_turn", 0) or 0)}


@app.post("/first_open/reset")
async def first_open_reset_endpoint():
    """UI-5: Settings' "show the tips again" - clears the current world's
    first-open latch (`first_open.reset`) so the lines draw again. Tiny
    dict, like `/first_open` (no base envelope: it would drain popups)."""
    active_world = game_state.get("world")
    if active_world is None:
        return {"success": False, "message": "No campaign is running."}
    from backend.game_logic import first_open
    cleared = first_open.reset(active_world)
    return {"success": True, "cleared": int(cleared),
            "message": "The first-open lines will show again."}


@app.post("/notifications/dismiss")
async def dismiss_notification(request: Request):
    """Dismiss a notification by ID, or dismiss all if id='all'."""
    data = await request.json()
    notification_id = data.get("id")
    if not notification_id:
        return {"success": False, "message": "Missing notification id"}
    # Non-draining (Aug 2026 health-check audit — the IGR-X7 family): the
    # client's dismiss callback is a discard lambda, so a default
    # build_base_response here POPPED the queued choice popup and destroyed
    # it. Dismissing a notification must never consume an unrelated popup.
    if notification_id == "all":
        count = world.notifications.dismiss_all()
        response = build_base_response(
            world, dismissed=int(count), include_popup_passthroughs=False)
        _fill_popup_keys_without_draining(response)
        return response
    dismissed = world.notifications.dismiss(notification_id)
    response = build_base_response(
        world, success=dismissed, dismissed=1 if dismissed else 0,
        include_popup_passthroughs=False)
    _fill_popup_keys_without_draining(response)
    return response


@app.get("/notifications")
def get_notifications():
    """Get all pending notifications."""
    if not game_state.get("world"):
        return {"success": False, "notifications": []}
    return {"notifications": _pending_notifications(world)}


# ════════════════════════════════════════════════════════════
# DEBUG ENDPOINTS (Only available when DEBUG_MODE = True)
# ════════════════════════════════════════════════════════════

@app.post("/debug/set_trust")
async def debug_set_trust(request: Request):
    """
    DEBUG: Set marshal trust to specific value.

    Usage:
        POST /debug/set_trust
        Body: {"marshal": "Ney", "trust": 25}
    """
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    data = await request.json()
    marshal_name = data.get("marshal")
    trust_value = data.get("trust")

    if marshal_name is None or trust_value is None:
        return {"success": False, "message": "Required: marshal, trust"}

    marshal = world.get_marshal(marshal_name)
    if not marshal:
        return {"success": False, "message": f"Unknown marshal: {marshal_name}"}

    old_trust = int(marshal.trust.value)
    marshal.trust.set(int(trust_value))

    print(f"[DEBUG] Set {marshal_name} trust: {old_trust} -> {marshal.trust.value}")

    return build_base_response(world,
        marshal=marshal_name,
        old_trust=old_trust,
        new_trust=int(marshal.trust.value),
        trust_label=marshal.trust.get_label())


@app.get("/debug/marshal_status/{marshal_name}")
def debug_marshal_status(marshal_name: str):
    """
    DEBUG: Get full marshal status, including a task to prove himself.

    Usage:
        GET /debug/marshal_status/Ney
    """
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    marshal = world.get_marshal(marshal_name)
    if not marshal:
        available = [m.name for m in world.get_player_marshals()]
        return {
            "success": False,
            "message": f"Unknown marshal: {marshal_name}",
            "available_marshals": available
        }

    return {
        "success": True,
        "name": marshal.name,
        "nation": marshal.nation,
        "location": marshal.location,
        "strength": int(marshal.strength),
        "morale": int(marshal.morale),
        "trust": int(marshal.trust.value) if hasattr(marshal, 'trust') else 70,
        "trust_label": marshal.trust.get_label() if hasattr(marshal, 'trust') else "Unknown",
        "vindication": int(getattr(marshal, 'vindication_score', 0)),
        "trial": _marshal_trial_state(marshal),
        "personality": marshal.personality,
        "recent_overrides": list(getattr(marshal, 'recent_overrides', [])),
    }


@app.get("/debug/status")
def debug_status():
    """
    DEBUG: Get overall debug status and available commands.

    Usage:
        GET /debug/status
    """
    return {
        "debug_mode": DEBUG_MODE,
        "message": "Debug mode is " + ("ENABLED" if DEBUG_MODE else "DISABLED"),
        "available_endpoints": [
            "POST /debug/set_trust - Set marshal trust value",
            "GET /debug/marshal_status/{name} - Get full marshal status",
            "GET /debug/status - This endpoint",
            "GET /debug/trigger_redemption/{name} - Force redemption event",
            "POST /debug/set_authority - Set player authority level",
        ] if DEBUG_MODE else []
    }


@app.get("/debug/trigger_redemption/{marshal_name}")
def debug_trigger_redemption(marshal_name: str):
    """
    DEBUG: Force a redemption event by setting trust to critical.

    Usage:
        GET /debug/trigger_redemption/Ney
    """
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    marshal = world.get_marshal(marshal_name)
    if not marshal:
        return {"success": False, "message": f"Unknown marshal: {marshal_name}"}

    old_trust = int(marshal.trust.value)
    marshal.trust.set(15)  # Set to critical level

    # Create redemption event. WO-41: latch the marshal beside the question,
    # exactly as the checker does — the liveness predicate reads both.
    redemption_event = world.disobedience_system._create_redemption_event(marshal)
    # Row IC, Session 2b: the no-world event carries the task alone, read
    # with no board; read it now against the board, as every delivery does.
    _redemption_for_the_wire(world, redemption_event)
    marshal.redemption_pending = True
    world.pending_redemption = redemption_event

    print(f"[DEBUG] Triggered redemption for {marshal_name} (trust: {old_trust} -> 15)")

    return {
        "success": True,
        "marshal": marshal_name,
        "old_trust": old_trust,
        "new_trust": 15,
        "redemption_event": redemption_event,
        "message": f"Redemption event triggered for {marshal_name}. Use /respond_to_redemption to resolve."
    }


@app.post("/debug/set_authority")
async def debug_set_authority(request: Request):
    """
    DEBUG: Set player authority level.

    Usage:
        POST /debug/set_authority
        Body: {"authority": 50}
    """
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    data = await request.json()
    authority_value = data.get("authority")

    if authority_value is None:
        return {"success": False, "message": "Required: authority"}

    old_authority = int(world.authority_tracker.authority)
    from backend.game_logic import standing as _standing
    _standing.move(world, world.player_nation,
                   max(0, min(100, int(authority_value))) - old_authority, "debug_set")

    print(f"[DEBUG] Set authority: {old_authority} -> {world.authority_tracker.authority}")

    return build_base_response(world,
        old_authority=old_authority,
        new_authority=int(world.authority_tracker.authority),
        authority_label=world.authority_tracker.get_authority_label())


# ════════════════════════════════════════════════════════════
# DIPLOMATIC DEBUG ENDPOINTS (Session 8A)
# ════════════════════════════════════════════════════════════

@app.get("/debug/diplomatic_status")
def debug_diplomatic_status():
    """DEBUG: Full diplomatic snapshot — states, relations, treaties, vassals, DP, Talleyrand."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    # Serialize tuple-keyed dicts as "A_B" strings
    diplomatic_states = {k: v for k, v in world.diplomatic_states.items()}
    nation_relations = {k: int(v) for k, v in world.nation_relations.items()}
    active_treaties = {}
    for k, v in getattr(world, 'active_treaties', {}).items():
        active_treaties[k] = v.copy() if isinstance(v, dict) else v

    vassals = {}
    for k, v in getattr(world, 'vassals', {}).items():
        vassals[k] = v.copy() if isinstance(v, dict) else v

    diplomats_data = {}
    for k, v in getattr(world, 'diplomats', {}).items():
        diplomats_data[k] = v.to_dict() if hasattr(v, 'to_dict') else str(v)

    # R7: Add display-friendly state names
    from backend.display_names import STATE_DISPLAY
    diplomatic_states_display = {k: STATE_DISPLAY.get(v, v) for k, v in diplomatic_states.items()}

    return {
        "success": True,
        "diplomatic_states": diplomatic_states,
        "diplomatic_states_display": diplomatic_states_display,
        "nation_relations": nation_relations,
        "active_treaties": active_treaties,
        "vassals": vassals,
        "diplomatic_points": int(getattr(world, 'diplomatic_points', 0)),
        "max_diplomatic_points": _dp_ceiling(world),
        "talleyrand": diplomats_data.get(get_player_nation(world), {}),
    }


@app.get("/debug/war_scores")
def debug_war_scores():
    """DEBUG: Per nation-pair war score with component breakdown."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    from backend.game_logic.diplomacy import calculate_war_score
    scores = []
    for diplo_key, state in world.diplomatic_states.items():
        if state == "WAR":
            parts = diplo_key.split("|")
            if len(parts) == 2:
                components = calculate_war_score(parts[0], parts[1], world, return_components=True)
                scores.append({
                    "nation_a": parts[0],
                    "nation_b": parts[1],
                    "components": components,
                    "total": components["total"],
                })

    return {"success": True, "war_scores": scores}


@app.post("/debug/acceptance_preview")
async def debug_acceptance_preview(request: Request):
    """DEBUG: Run acceptance formula on a proposal body."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    data = await request.json()
    proposal = data.get("proposal", {})
    if not proposal:
        return {"success": False, "message": "No proposal provided."}

    from backend.game_logic.diplomacy import calculate_acceptance
    result = calculate_acceptance(proposal, world)
    return {"success": True, "acceptance": result}


@app.get("/debug/coalition_status")
def debug_coalition_status():
    """DEBUG: Coalition threat, brewing, active coalition snapshot."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    from backend.game_logic.coalition import get_qualifying_nations
    qualifying = get_qualifying_nations(world)

    threat = int(getattr(world, 'threat_level', 0))
    if threat >= 80:
        tier = "CRITICAL"
    elif threat >= 60:
        tier = "HIGH"
    elif threat >= 30:
        tier = "MODERATE"
    else:
        tier = "LOW"

    brewing = getattr(world, 'coalition_brewing', None)
    coalition = getattr(world, 'active_coalition', None)

    return {
        "success": True,
        "threat_level": threat,
        "threat_tier": tier,
        "brewing": brewing is not None,
        "brewing_turns": int(brewing.get("turns_remaining", 0)) if brewing else None,
        "qualifying_nations": qualifying,
        "active_coalition": coalition.copy() if coalition else None,
    }


@app.get("/debug/threat_sources")
def debug_threat_sources():
    """DEBUG: Threat sources this turn."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    return {
        "success": True,
        "threat_sources_this_turn": list(getattr(world, 'threat_sources_this_turn', [])),
    }


@app.get("/debug/proposal_cooldowns")
def debug_proposal_cooldowns():
    """DEBUG: AI and player proposal cooldowns."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    return {
        "success": True,
        "ai_proposal_cooldowns": dict(getattr(world, 'ai_proposal_cooldowns', {})),
        "player_proposal_cooldowns": dict(getattr(world, 'player_proposal_cooldowns', {})),
    }


@app.get("/debug/vassal_loyalty/{nation}")
def debug_vassal_loyalty(nation: str):
    """DEBUG: Vassal loyalty value + per-modifier breakdown."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    if nation not in getattr(world, 'vassals', {}):
        return {"success": False, "message": f"{nation} is not a vassal."}

    state = world.vassals[nation]
    lord = state["lord"]
    loyalty = int(state["loyalty"])

    # Compute modifiers to match vassal.py process_vassal_loyalty. F7
    # (playtest): the old breakdown reported only 4 of the ~7 contributors —
    # it dropped both the lord's battle-results term AND the VS-R imperial-grip
    # term, so the displayed mods never summed to the real per-turn delta.
    from backend.game_logic.vassal import AUTONOMY_DRIFT
    from backend.models.authority import get_imperial_grip, authority_vassal_drift

    autonomy = state.get("autonomy", 1)
    drift = AUTONOMY_DRIFT.get(autonomy, 0)

    # Garrison term (VP-D1 wired July 16, 2026): presence-based flat +2 via
    # the SAME single-source predicate the loyalty pipeline uses (F7 lesson).
    from backend.game_logic.vassal import GARRISON_LOYALTY_BONUS, lord_garrison_present
    garrison_bonus = 0
    vassal_capital = world.get_nation_capital(nation)
    if vassal_capital and lord_garrison_present(world, lord, vassal_capital):
        garrison_bonus = GARRISON_LOYALTY_BONUS

    shared_enemy_bonus = 0
    all_nations = set(getattr(world, "enemy_nations", []))
    all_nations.update(world.get_active_nations())
    all_nations.update({lord, nation})
    for other_nation in sorted(all_nations):
        if other_nation == lord or other_nation == nation:
            continue
        lord_state = world.get_diplomatic_state(lord, other_nation)
        vassal_state_diplo = world.get_diplomatic_state(nation, other_nation)
        if lord_state == "WAR" and vassal_state_diplo == "WAR":
            shared_enemy_bonus += 2

    # Lord's battle results this turn (process_vassal_loyalty step 5).
    wins = losses = 0
    for battle in getattr(world, 'battles_this_turn', []):
        result = (battle.get("result", "") or "").lower()
        atk = world.get_marshal(battle.get("attacker", ""))
        dfn = world.get_marshal(battle.get("defender", ""))
        atk_nation = getattr(atk, 'nation', '') if atk else ''
        def_nation = getattr(dfn, 'nation', '') if dfn else ''
        if atk_nation != lord and def_nation != lord:
            continue
        if "attacker" in result and "victory" in result:
            winner = atk_nation
        elif "defender" in result and "victory" in result:
            winner = def_nation
        else:
            continue
        if winner == lord:
            wins += 1
        else:
            losses += 1
    lord_battle_modifier = min(wins, 3) - min(losses, 3) * 2

    diplo_key = world._make_diplo_key(nation, lord)
    relation = world.nation_relations.get(diplo_key, 0)
    relation_modifier = relation // 20

    grip = get_imperial_grip(world, lord)
    grip_drift = authority_vassal_drift(grip)

    # DY-5: the client dial — the SAME read the tick and the forecast share.
    from backend.game_logic.awakening import client_dial as _client_dial
    awakening_label, awakening_drift = _client_dial(world, nation, autonomy)

    return {
        "success": True,
        "nation": nation,
        "loyalty": loyalty,
        "lord": lord,
        "imperial_grip": int(grip),
        # NOTE: excludes the rare gold-investment-treaty term (step 3), 0 unless
        # an active treaty clause funds the vassal.
        "modifiers": {
            "autonomy_drift": drift,
            "awakening_drift": int(awakening_drift),
            "awakening_label": awakening_label,
            "garrison_bonus": garrison_bonus,
            "shared_enemy_bonus": shared_enemy_bonus,
            "lord_battle_modifier": lord_battle_modifier,
            "relation_modifier": relation_modifier,
            "imperial_grip_drift": grip_drift,
        },
    }


@app.get("/debug/proposal_queue")
def debug_proposal_queue():
    """DEBUG: Mailbox items (replaces old diplomatic_queue debug)."""
    if not DEBUG_MODE:
        return {"success": False, "message": "Debug mode is disabled"}

    world = game_state["world"]
    dm = world.dialogue_manager
    return {
        "success": True,
        "mailbox_items": dm.get_mailbox_items(),
        "mailbox_count": int(dm.get_mailbox_count()),
        "dialogue_manager": dm.to_dict(),
    }


if __name__ == "__main__":
    import uvicorn

    # SOVEREIGN_PORT (Aug 2026 test-harness pass): lets a SECOND backend run
    # beside the player's live session on 8005 — the CA9 audit had to skip
    # its visual half because the client and the driver fought over one
    # port. Default stays 8005 (Golden Rule 7); the Godot side reads the
    # same env var through Utils.backend_url().
    _port = int(os.getenv("SOVEREIGN_PORT", "8005"))

    print("=" * 60)
    print("[*] GAME INITIALIZED")
    print(f"[*] DEBUG MODE: {'ENABLED' if DEBUG_MODE else 'DISABLED'}")
    print("=" * 60)
    print(f"Turn: {world.current_turn}")
    print(f"Actions: {world.actions_remaining}/{world.max_actions_per_turn}")
    print(f"Gold: {world.gold}")
    print(f"Regions: {len(world.get_player_regions())}")
    print("=" * 60)
    print(f"[*] Server: http://127.0.0.1:{_port}")
    print(f"[*] API Docs: http://127.0.0.1:{_port}/docs")
    print("=" * 60)

    uvicorn.run(app, host="127.0.0.1", port=_port)
