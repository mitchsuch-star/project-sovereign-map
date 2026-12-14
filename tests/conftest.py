"""
Shared test factories and fixtures for Project Sovereign.

MIGRATION GUIDE
===============
Replace local _make_marshal / _make_world helpers with these factories:

  Old:  m = _make_marshal(name="Ney", location="Paris", strength=30000, ...)
  New:  m = MarshalFactory.infantry(name="Ney", location="Paris", strength=30000, ...)

  Old:  world = WorldState(); world.marshals.clear(); ...
  New:  world = WorldFactory.with_marshals([m1, m2])

  Old:  executor = CommandExecutor()
  New:  Use the `executor` fixture (or call CommandExecutor() directly)

  Old:  game_state = {"world": world}
  New:  Use the `game_state` fixture, or WorldFactory + dict literal

Fixtures inject ONLY when explicitly requested as function parameters.
Existing tests that don't use these parameter names are unaffected.
"""

import os

import pytest

# ════════════════════════════════════════════════════════════════════════════════
# T0 — THE KEYLESS PARSER GATE'S SUITE FLOOR (IQ-9, September 18, 2026)
# ════════════════════════════════════════════════════════════════════════════════
#
# The suite was keyless by per-test DISCIPLINE, not by construction: this file
# pinned five environment variables and not `LLM_MODE`, while
# `backend/ai/llm_client.py` and `backend/main.py` both call `load_dotenv()`
# at import. A census over the whole suite (recon of September 16, 2026;
# instrument = `tests/_escalation_census.py`) found three test ids in two
# files whose ENV-DERIVED client would escalate to the LIVE API — real Haiku,
# real tokens, nondeterministic, network-bound — on any checkout whose `.env`
# says `LLM_MODE=anthropic`. Measured again on September 18 before this pin
# landed: 3 of 3 escalated under `LLM_MODE=anthropic`; 0 of 3 after.
#
# Two mechanisms, both needed:
#
#   1. The MODULE-LEVEL assignment below. `backend.main` builds its parser
#      singleton (`parser = CommandParser()`) at IMPORT, during collection,
#      before any fixture runs — and `load_dotenv()` never overrides a
#      variable that is already present. A fixture alone would leave that
#      singleton live on an anthropic `.env`; the ca9 negation test drives
#      exactly that object.
#   2. The autouse fixture `_pin_llm_mode_mock`, so a test that writes
#      `os.environ["LLM_MODE"]` directly cannot leak into its neighbours.
#      Tests that set the mode themselves still win (their setenv runs after).
#
# And the NETWORK GUARD (`tests/_parser_replay.py`): every non-loopback
# connection — the two httpx transports the SDK sends through and
# `socket.socket.connect` under everything else — raises. Loopback stays
# open because asyncio's Windows self-pipe is a loopback socketpair that
# CONNECTS to 127.0.0.1, TestClient needs an event loop, and the IQ-8 driver
# pins bind a real server on loopback (a blanket ban breaks all three;
# measured). The guard is process-wide and idempotent; its sensitivity pins
# live in tests/test_iq9_keyless_parser_gate.py::TestT0SuiteFloor.
os.environ["LLM_MODE"] = "mock"

# ═══════════════════════════════════════════════════════════════════════
# THE FIELD IS DOWN (row FUN, Session FUN-B1, November 28, 2026)
# ═══════════════════════════════════════════════════════════════════════
# In a played 1805 campaign a field battle is fought on the field
# (`backend/game_logic/battle_field.py`): its losses come from eight hours on
# three parts of a battlefield, not from the one throw. Every served 1805
# board in this suite — the driver's forty-turn children, the staged battles
# of row BA, the row IC boards, the sandboxed backends — was recorded on the
# one throw, and its subject is something else (a beat, a letter, a chip, a
# screen). So the suite pins the field DOWN, as it pins the no-scenario
# sentinel and the historical seed: through the ENVIRONMENT, because that
# reaches what a patch cannot (a child process, a sandboxed backend). The one
# throw stays in the game — the bare world, the tutorials, a cavalry charge,
# any board with the seam held down — so these boards go on testing a live
# road. The field's own tests raise it (`monkeypatch.setenv("INK_IRON_FIELD",
# "1")`), whole campaigns included: tests/test_funb1_the_field_fights.py.
# Two layers, as for LLM_MODE: the assignment here (module- and class-scoped
# fixtures stage their boards before any function-scoped fixture runs) and
# the autouse fixture `_the_field_is_down`.
os.environ["INK_IRON_FIELD"] = "0"

# ═══════════════════════════════════════════════════════════════════════
# NO GUN CORPS AT THE START (row FUN, Session FUN-B5, December 5, 2026)
# ═══════════════════════════════════════════════════════════════════════
# A campaign of 1805 now begins with a gun corps on the map for each great
# power (`europe_1805.json`'s `gun_corps_start`; `world_state.
# stand_the_gun_corps`): five more marshals, five fewer men on the benches.
# Every served 1805 board in this suite was recorded on the start before it —
# the rosters, the benches, the order of the Marshalate, the forty-turn
# children, the staged battles — so the suite pins the start as it was, the
# way it pins the field down: through the ENVIRONMENT, because that reaches a
# child process and a sandboxed backend. The seam's own tests raise it
# (`monkeypatch.delenv("INK_IRON_GUN_CORPS")`): tests/test_funb5_the_guns.py.
# Two layers, as above: the assignment here and the autouse fixture
# `_no_gun_corps_at_the_start`.
os.environ["INK_IRON_GUN_CORPS"] = "0"

# ═══════════════════════════════════════════════════════════════════════
# ANY MAN COVERS A RETREAT (row FUN, Session FUN-B6, December 7, 2026)
# ═══════════════════════════════════════════════════════════════════════
# Only a corps of the line covers a beaten corps' retreat — never a gun corps,
# a remnant, a broken or taken corps (`world_state.only_a_corps_covers_a_
# retreat`, found in the sibling sweep of the session's retreat rule, kept when
# that rule was taken out). It moves who stands in a battle, and every served
# board in this suite was recorded without it, so the suite pins it down
# through the ENVIRONMENT, as the field and the gun corps' start are pinned.
# The session's own tests raise it (`monkeypatch.delenv(...)`):
# tests/test_funb6_the_cover_of_a_retreat.py. Two layers, as above: the
# assignment here and the autouse fixture `_any_man_covers_a_retreat`.
os.environ["INK_IRON_RETREAT_COVER"] = "0"

# ═══════════════════════════════════════════════════════════════════════
# THE SAVE FLOOR (IQ-7 review round, September 18, 2026)
# ═══════════════════════════════════════════════════════════════════════
# `_isolate_save_dir` below is FUNCTION-scoped, and pytest builds module- and
# session-scoped fixtures BEFORE function-scoped autouse ones — so a
# module-scoped fixture that plays real end turns (the IQ-7 turn-6 snapshot,
# the fixtures that play a dozen turns), and every CHILD PROCESS a test spawns,
# still autosaved into the developer's own `saves/autosave.json`. Measured
# September 18: one full-suite run replaced the slot the main menu's Continue
# reads with "Autosave - Turn 13" of a test campaign; both IQ-7 files rewrote
# it on every run. `save_manager.SAVE_DIR` is resolved ONCE, at import, from
# `INK_IRON_SAVE_DIR` — so the variable is set here, at conftest import, before
# any backend module loads (the same reason the LLM floor above is
# module-level), and a child process inherits it. Tests that set the variable
# or patch `SAVE_DIR` themselves still win. Pin: tests/test_suite_save_floor.py.
import tempfile  # noqa: E402

# Pre-Deploy S2 step 0 (October 9, 2026): the suite runs under pytest-xdist.
# Every worker is its own process and imports this file once, so `mkdtemp`
# already gives each worker its own sandbox; the worker's name rides the
# prefix so a stray directory can be read back to the worker that left it.
os.environ["INK_IRON_SAVE_DIR"] = tempfile.mkdtemp(
    prefix=f"ink_iron_suite_saves_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}_")

from tests._parser_replay import install_network_guard  # noqa: E402

# ═══════════════════════════════════════════════════════════════════════
# THE PARALLEL SUITE (Pre-Deploy S2 step 0, October 9, 2026)
# ═══════════════════════════════════════════════════════════════════════
# The pre-commit hook runs the suite under pytest-xdist (`--dist loadgroup`;
# the worker count is the hook's, `scripts/git-hooks/pre-commit`). Under
# `loadgroup` a test with an `xdist_group` mark is scheduled with its group on
# ONE worker, so every test is grouped by its MODULE by default — a file's
# tests stay together in order, exactly as the serial run had them
# (module-scoped fixtures build once, sibling-order assumptions hold).
# A serial run (`pytest tests/`) ignores the marks and is unchanged.
#
# THE ENGINE LANES (November 10, 2026 — the user's "the hook takes so long",
# then "Yes, split it"). Until then every module below shared ONE group,
# `engine`; the timed run at 62a3f241 read that one worker busy for 600.8 s of
# the suite's 648 s, the other seven idle at the end. What the survey found:
#   * the only things that cannot be shared are a WINDOW (four modules open a
#     real one, parked at 5200,20, on the GPU) and the SANDBOXED BACKEND's
#     port scan (`uxr3_action_probe.start_backend` probes upward from 8006,
#     then binds — two at once would race for the same port);
#   * a HEADLESS engine shares nothing: its spec, result and log are the
#     test's own temp files, the ports named for it (8999, 8997) are dead
#     ports nothing listens on, and eight modules outside this table have
#     always run headless engines beside the lane.
# So the lane is three:
#   `engine`         the window and the sandboxed backends — ONE at a time,
#                    always. A module that passes `--windowed`, calls
#                    `start_backend` or starts `tools/dd_b_play.py` MUST be
#                    here (pinned: tests/test_the_engine_lanes.py);
#   `engine_frames`  } the headless harnesses that shared the old lane, in two
#   `engine_panels`  } halves so neither is the suite's floor. A headless
#                    harness needs no lane; these two only bound how many
#                    engines are up at once. A module stays with the others
#                    that share its harness or its dead port.
# `tools/dd_b_play.py start` refuses while another engine runs; the suite
# passes `--beside-headless`, so it counts WINDOWS only (a headless engine in
# another lane no longer skips the client-hands pins — a skip is not a pass).
ENGINE_LANES = {
    "engine": frozenset({
        # a real window
        "test_dd_b_the_client_hands",          # + a sandboxed backend from 8006, twice
        "test_uxr2_grips_driven",
        "test_uxr2b_hud_band",
        "test_uxr_d4_the_side_desk",           # + a sandboxed backend from 8006
        "test_fun1_the_hands",                 # row FUN, FUN-1: + a sandboxed backend from 8006, twice
        # a fixed loopback port of its own
        "test_release_build_2026_09_25",       # the smoke on 8099
        # source pins that launch nothing (they rode the one lane; they stay
        # in one — about three seconds between them)
        "test_economy_gate_2026_10_05",
        "test_godot_parse_harness",
        "test_iq10_client_pass",
        "test_map_owner_fill",
        "test_score_finish_step8",
        "test_sf7_s9_the_frames",
        "test_ui_visual_foundation",
        "test_uxr0_readability",
    }),
    "engine_frames": frozenset({
        # the IQ-10 capture runner, headless, on the dead port 8999
        "test_sf_rr5_the_frames",
        "test_uxr4_s15_pc_layout",             # PC-F46/F47: the harness headless on pc_layout
        "test_ge3_the_client",                 # the dead port 8997
        # the real `main.tscn` behind an API stub, headless
        "test_b4b_the_one_tail",
        "test_ep_f1_the_first_ten_minutes",
        "test_ep_f3_the_client_layout_pass",
        "test_ge2_the_client",
        "test_s14h_p2_driven",                 # S14G-19: the label-click harness
        "test_tutorial_unbreakable_2026_09_23",
        # Row BA, BA-1: the real tableau playing the acts, headless, the scene
        # run eight times faster (tools/ba1_acts_walk.gd)
        "test_ba1_the_battle_in_acts",
        # Row BA, BA-2: the same harness on the walls, the guns and the board
        "test_ba2_the_walls_and_the_guns",
        # Row BA, BA-3: the day's panel, the same harness on the day scenes
        "test_ba3_the_days_panel",
        # Row FUN, FUN-B1: the battle window with the field laid over it, six
        # battles in sixteen shots, headless, one engine start
        # (tools/funb1_field_probe.gd)
        "test_funb1_the_field_on_screen",
        # Row FUN, FUN-B3: the battle window driven through three battles with
        # roads in them — the card, the corps coming on by their edges, a corps
        # behind the enemy's line — eight shots, headless, one engine start
        # (tools/funb3_roads_walk.py, FUN-B2's probe)
        "test_funb3_the_roads_on_screen",
        # Row FUN, FUN-B4: the battle window driven through a battle that came in
        # the turn and that the player DEFENDS — his line at the foot, his own
        # left and right — seven shots, headless, one engine start
        # (tools/funb4_defence_walk.py, FUN-B2's probe)
        "test_funb4_the_defence_on_screen",
    }),
    "engine_panels": frozenset({
        # the CN-3 region-panel harness and its kin (tests/_chip_census.render)
        "test_cn3_the_chip_tells_the_truth",
        "test_cn4_the_chip_honesty_census",
        "test_cx7_predictor_driven",
        # Session UI-6: the readback row and the history's fog filter — the
        # real `main.tscn` behind an API stub, headless (tools/readback_harness.gd)
        "test_cx_readback_history_fog",
        "test_nui2_the_fleet_rides_at_anchor",
        "test_nui_the_admiralty_on_the_map",
        "test_sf7_s8_the_screen_says",
        "test_uxr1_scale_fix",
        "test_uxr3_s12_fixes",
        # Session UI-5: the full measure's headless probe (tools/ui5_probe.gd)
        "test_ui5_full_measure",
        # Session UI-6: UI6-X22, the scroll that flipped forever, headless
        # (tools/ui6_scroll_flip_probe.gd)
        "test_ui6_scroll_gutter",
        # Row PW part 2: the played board that finishes itself, headless
        # (tools/pw2_played_board_probe.gd)
        "test_pw2_the_played_board",
        # Row FUN, FUN-B2: the battle window driven through a battle that waits
        # for the player — its card, its rounds, its stops — from real
        # conversations with the game, nine shots, headless, one engine start
        # (tools/funb2_hand_probe.gd)
        "test_funb2_the_hand_on_screen",
        # Row FUN, FUN-B5: the battle window driven through five battles with guns
        # in them — a gun corps next door, one brought up, a battery in the
        # province of a defence, guns ridden down — thirteen shots, headless, one
        # engine start (tools/funb5_guns_walk.py, FUN-B2's probe). Here, beside
        # FUN-B2's, so the other lane's three battle walks are not four.
        "test_funb5_the_guns_on_screen",
        # Row FUN, FUN-B6: the battle window driven through two battles from a
        # campaign of 1805 as it ships — the attack that falls on the line in
        # front of the guns, two gun corps next door — eight shots, headless, one
        # engine start (tools/funb6_card_walk.py, FUN-B2's probe). Here: three
        # battle walks a lane.
        "test_funb6_the_card_on_screen",
        # Row FUN, FUN-4: FUN4-51, the strip of what is coming fitted after every
        # sort of its chips — two short headless runs (tools/fun4_strip_probe.gd)
        "test_fun4_the_strip_settles",
        # Row FUN, FUN-5: FUN4-59, the log never starts mid-sentence — the real
        # `main.tscn` behind an API stub, four short headless runs
        # (tools/fun5_log_probe.gd)
        "test_fun5_the_log_never_starts_mid_sentence",
        # Row FUN, FUN-5: the sea map and the straits' marks — the real map
        # (`scenes/map.gd`) fed the boot board's own payloads, every mark and
        # plate hovered, a press, a world without the sea rows; two short
        # headless runs (tools/fun5_sea_probe.gd)
        "test_fun5_the_sea_map",
        # four 40-turn driver children at once and no engine: it rode the one
        # lane, and it stays in one so its load never lands on all three
        "test_sf_page_the_front_page_of_the_peace",
    }),
}
ENGINE_GROUP_MODULES = frozenset().union(*ENGINE_LANES.values())
_LANE_OF = {module: lane for lane, modules in ENGINE_LANES.items() for module in modules}

# THE HEAVIEST GO FIRST (November 10, 2026). xdist hands groups out
# largest-test-count first, so a group of few tests and many minutes starts
# late and the whole run waits on it (`test_cx_r2_the_offer_is_reachable`: 74
# tests, 4.8 minutes, 86th in the queue). Under a worker the groups named here
# — each a minute or more in the timed run at 62a3f241, heaviest first — move
# to the head of the collection, the rest follow largest-count first as xdist
# had them, and the scheduler is told to keep that order. A name that has gone
# stale costs time, never a test: re-read it off `--durations=0` when the
# suite's shape moves (tests/test_the_engine_lanes.py pins that each exists).
# `test_iq7_review_round` stood second at 302 s; its board is now restored
# once a module (233 s → 96 s alone), about 125 s here by its own ratio — an
# estimate until the next timed run reads it.
HEAVIEST_FIRST = (
    "test_cx_r2_the_offer_is_reachable",
    "engine",
    "engine_frames",
    "engine_panels",
    "test_s14f_the_remeasure_rows",
    "test_iq6_europe_speaks_its_mind",
    "test_iq7_review_round",
    "test_iq6_volte_face",
    "test_rs27_the_volte_face_fires_on_its_arm",
    "test_dd_c_nothing_fails_silently",
    "test_cc2_march_here",
    "test_dd1_answer_binding_shuffle",
    "test_dd0_metamorphic_corpus",
)


def _module_of(nodeid: str) -> str:
    module = nodeid.split("::", 1)[0].rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return module[:-3] if module.endswith(".py") else module


def _group_of(item) -> str:
    mark = item.get_closest_marker("xdist_group")
    if mark is None:
        return ""
    return str(mark.kwargs.get("name") or (mark.args[0] if mark.args else ""))


def heaviest_first(groups: list) -> list:
    """The order the scheduler is given, as indexes into `groups` (one group
    name per collected test): the HEAVIEST_FIRST groups in their listed order,
    then every other group largest-count first (xdist's own rule), a group's
    tests kept together and in the order they were collected."""
    rank = {name: i for i, name in enumerate(HEAVIEST_FIRST)}
    count: dict = {}
    first: dict = {}
    for index, group in enumerate(groups):
        count[group] = count.get(group, 0) + 1
        first.setdefault(group, index)
    return sorted(range(len(groups)), key=lambda i: (
        rank.get(groups[i], len(rank)), -count[groups[i]], first[groups[i]], i))


def pytest_configure(config):
    """The controller keeps the collection's order (see HEAVIEST_FIRST): the
    workers hand it one already sorted."""
    if getattr(config.option, "dist", "no") == "loadgroup":
        config.option.loadscopereorder = False


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    """tryfirst: xdist's worker plugin stamps the group onto the node id in
    ITS pytest_collection_modifyitems, and pluggy runs the plugin's hook
    before a conftest's — a mark added after it is never scheduled on
    (measured: the first trial spread one module over five workers)."""
    if not config.pluginmanager.hasplugin("xdist"):
        return
    for item in items:
        if item.get_closest_marker("xdist_group"):
            continue
        module = _module_of(item.nodeid)
        item.add_marker(pytest.mark.xdist_group(_LANE_OF.get(module, module)))
    # Only a worker reorders: a serial run keeps the order it always had.
    if hasattr(config, "workerinput"):
        order = heaviest_first([_group_of(item) for item in items])
        items[:] = [items[i] for i in order]


# A worker talks to the controller over its own stdin/stdout (execnet). A
# child process a test spawns without `stdin=` INHERITS that pipe, and a
# child that reads it eats the controller's next message: the worker then
# waits forever for an instruction that is gone. Measured twice (the first
# trial stalled at 99%, the second at 52%, both inside the driver tests
# that spawn child interpreters). Under a worker, a Popen that names no
# stdin gets DEVNULL; a serial run is untouched.
if os.environ.get("PYTEST_XDIST_WORKER"):
    import subprocess as _subprocess

    _popen_init = _subprocess.Popen.__init__

    def _popen_init_devnull_stdin(self, *args, **kwargs):
        if "stdin" not in kwargs and len(args) < 4:
            kwargs["stdin"] = _subprocess.DEVNULL
        return _popen_init(self, *args, **kwargs)

    _subprocess.Popen.__init__ = _popen_init_devnull_stdin  # type: ignore[method-assign]


install_network_guard()

from backend.models.marshal import Marshal  # noqa: E402
from backend.models.world_state import WorldState  # noqa: E402
from backend.commands.executor import CommandExecutor  # noqa: E402
from backend.game_logic.combat import CombatResolver  # noqa: E402


# ════════════════════════════════════════════════════════════════════════════════
# TEST ISOLATION FROM DEV-ENV SMOKE PRESETS
# ════════════════════════════════════════════════════════════════════════════════
#
# `WorldState.__init__` consults `SOVEREIGN_SMOKE_START` to seed manual
# Gate 4 smoke fixtures (Waterloo transfer, gold bump, war pressure, etc.).
# `LLMClient.__init__` loads `.env` via `dotenv`, which can inject a leftover
# preset (e.g. `SOVEREIGN_SMOKE_START=settlement_losing`) into `os.environ`
# the first time a test imports the client. From that point on, every
# `WorldState()` constructed in the same pytest process picks up the
# preset, transferring regions / bumping resources and poisoning ~150
# tests that expect the base 1805 scenario.
#
# This autouse fixture pops the var before each test runs, so a dev-env
# leak in `.env` (or a sibling test that imports LLMClient) cannot
# cross-contaminate. Manual smoke sessions still work — they export the
# var in the shell that runs the live server, not the pytest process.


@pytest.fixture(autouse=True)
def _isolate_sovereign_smoke_start(monkeypatch):
    """Ensure SOVEREIGN_SMOKE_START is unset for every test.

    Defense in depth: the canonical fix is to keep `.env` from carrying a
    stale smoke preset between sessions, but tests must not silently rely
    on developers remembering to unset it.
    """
    monkeypatch.delenv("SOVEREIGN_SMOKE_START", raising=False)


@pytest.fixture(autouse=True)
def _isolate_sovereign_map(monkeypatch):
    """Ensure SOVEREIGN_MAP is unset for every test (Map Slice 5, G1).

    The game bootstrap reads SOVEREIGN_MAP (default "europe"; "legacy" is the
    rollback flip). A developer's shell/.env value must not skew the suite:
    tests that exercise a specific map set the flag (or `sovereign_map=`)
    explicitly.
    """
    monkeypatch.delenv("SOVEREIGN_MAP", raising=False)


@pytest.fixture(autouse=True)
def _isolate_sovereign_scenario(monkeypatch):
    """Pin SOVEREIGN_SCENARIO to the no-scenario sentinel for every test.

    Map Slice 7 flipped the shipped default boot to the 1805 scenario
    (europe_1805.json). The suite pins the "none" sentinel so main-module
    tests keep the fast, army-less bare-Europe (or flag-pinned legacy) world
    they were written against — no per-reset scenario validation cost, no
    silent suite-wide re-baselining. Tests that exercise a scenario set the
    flag explicitly; tests that pin the SHIPPED default (the 1805 boot)
    delenv it explicitly (see tests/test_map_slice7_cutover.py).
    """
    monkeypatch.setenv("SOVEREIGN_SCENARIO", "none")


@pytest.fixture(autouse=True)
def _isolate_save_dir(monkeypatch, tmp_path_factory):
    """The suite must never write into the developer's own `saves/`.

    Aug 23, 2026, found while diagnosing the live UX report. `end turn`
    autosaves (`executor.py`, `meta_executor.py`), so ANY test that advances
    a turn through the executor without patching `SAVE_DIR` overwrites
    `saves/autosave.json` — and most of them build the legacy 19-region
    fixture world. Measured: a full-suite run replaced a real campaign's
    autosave with a 19-region test artifact, twice, and that is why the
    reported live turn-3 campaign had no recoverable save at all.

    Only `autosave.json` was ever at risk (named saves use their own
    filenames), but the autosave is exactly the one the main menu's
    "Continue" reaches for.

    Redirected per-session rather than per-test so tests that write and then
    read a save inside one module still see it. Tests that patch
    `backend.save_manager.SAVE_DIR` themselves still win — this only moves
    the default off the repo.
    """
    import backend.save_manager as save_manager

    monkeypatch.setattr(
        save_manager, "SAVE_DIR",
        tmp_path_factory.mktemp("suite_saves", numbered=False)
        if not hasattr(_isolate_save_dir, "_dir")
        else _isolate_save_dir._dir,
        raising=False)
    _isolate_save_dir._dir = save_manager.SAVE_DIR


@pytest.fixture(autouse=True)
def _pin_llm_mode_mock(monkeypatch):
    """Pin LLM_MODE=mock for every test (IQ-9 T0 — see the module header).

    The per-test half of the floor: pytest restores the value this fixture
    saw ("mock", from the module-level pin) at teardown, so a test that
    assigns `os.environ["LLM_MODE"]` directly cannot leak a live mode into
    the tests after it. A test that WANTS a live-mode client sets the
    variable itself (its own setenv runs after this one) and injects a fake
    SDK client through `AnthropicProvider.bind_sdk_client` — the network
    guard refuses anything else.
    """
    monkeypatch.setenv("LLM_MODE", "mock")


@pytest.fixture(autouse=True)
def _the_field_is_down(monkeypatch):
    """Pin INK_IRON_FIELD=0 for every test (row FUN, FUN-B1 — the block above):
    a battle of a served 1805 board is the one throw unless the test raises
    the field itself (its own setenv runs after this one)."""
    monkeypatch.setenv("INK_IRON_FIELD", "0")


@pytest.fixture(autouse=True)
def _any_man_covers_a_retreat(monkeypatch):
    """Pin INK_IRON_RETREAT_COVER=0 for every test (row FUN, FUN-B6 — the
    block above): any man of his nation beside a beaten corps covers his
    retreat, as before the session, unless the test raises the rule itself
    (its own `delenv` runs after this one)."""
    monkeypatch.setenv("INK_IRON_RETREAT_COVER", "0")


@pytest.fixture(autouse=True)
def _no_gun_corps_at_the_start(monkeypatch):
    """Pin INK_IRON_GUN_CORPS=0 for every test (row FUN, FUN-B5 — the block
    above): a served 1805 board begins as it did before the session, with every
    gun corps on its court's bench, unless the test raises the start itself
    (its own `delenv` runs after this one)."""
    monkeypatch.setenv("INK_IRON_GUN_CORPS", "0")


@pytest.fixture(autouse=True)
def _isolate_sovereign_seed(monkeypatch):
    """Pin SOVEREIGN_SEED to the historical seed for every test (AI-0b, D7).

    docs/AI_INTENT_SPEC.md §3.8.1: unset-or-"historical" reproduces today's
    boot byte-for-byte, so every existing byte-identical pin (the E1 band,
    M1-M7, the boot-actives pins) holds unedited. Defence in depth beside
    the in-model default — variance tests construct their worlds through
    `WorldState.from_scenario(path, seed=...)` directly, which overrides
    the environment (the 75-caller idiom).
    """
    monkeypatch.setenv("SOVEREIGN_SEED", "historical")


# ════════════════════════════════════════════════════════════════════════════════
# ROW PW "PLAIN WORDS" (November 18, 2026) — THE DAY'S ORIGINAL IDIOM
#
# The first playtest ("battles are opaque and its unclear what decisions mean")
# put the day of battle's chips, its headline and its lines into everyday words
# behind ONE seam, `battle_telling.the_day_speaks_plainly` (up: "Attack again",
# "he moves next", "Losses so far: you … · him …"; down: the chips and lines as
# row BA left them, byte for byte). Row BA's own pins quote that original idiom
# — "Massena presses", "he speaks next", "The day hangs" — and what they pin is
# the RULE behind each line (which chip is lit, what it costs, what told, what
# the fog hides), which the plain pass does not touch: it rewrites words over
# the chips as built. Those modules therefore run with the seam DOWN, reading
# the state they were written against; `tests/test_pw_plain_words.py` pins the
# plain words with the seam up, chip for chip against the same rule.
# ════════════════════════════════════════════════════════════════════════════════
_PW_THE_DAYS_OLD_IDIOM = (
    "test_ba1_", "test_ba2_", "test_ba3_", "test_ba4_", "test_ba5_", "test_ba6_",
    "test_battle_diorama", "test_battle_script", "test_battle_report",
)
# The same for the click road: rows CC-2 / CC-3 (and BA-4's quote pins) were
# written when a click on a province always quoted the standing MARCH. Row PW
# quotes a step within reach as the one-action MOVE behind
# `order_quotes.a_move_in_reach_is_a_move`; those modules pin the march's own
# rule (its road, its price, its first step, its refusals) with the seam down,
# and `tests/test_pw_plain_words.py` pins the move.
_PW_THE_MARCH_AS_IT_STOOD = (
    "test_cc2_march_here", "test_cc3_select_click_enter", "test_ba4_the_roads_and_the_fog",
)


@pytest.fixture(autouse=True, scope="module")
def _pw_the_rows_before_plain_words(request):
    """MODULE scope: the BA walks stage their boards in class- and module-
    scoped fixtures, built before any function-scoped patch could stand."""
    module = getattr(getattr(request, "module", None), "__name__", "") or ""
    name = module.rsplit(".", 1)[-1]
    patch = pytest.MonkeyPatch()
    if name.startswith(_PW_THE_DAYS_OLD_IDIOM):
        from backend.game_logic import battle_telling
        patch.setattr(battle_telling, "the_day_speaks_plainly", lambda: False)
    if name.startswith(_PW_THE_MARCH_AS_IT_STOOD):
        from backend.commands import order_quotes
        patch.setattr(order_quotes, "a_move_in_reach_is_a_move", lambda: False)
    yield
    patch.undo()


# ════════════════════════════════════════════════════════════════════════════════
# MARSHAL FACTORY
# ════════════════════════════════════════════════════════════════════════════════

class MarshalFactory:
    """Create test marshals with sensible defaults.

    Defaults match the most common test pattern (all skills=7,
    spawn_location=location, movement_range derives from cavalry flag).
    """

    @staticmethod
    def _create(name, location, strength, personality, nation,
                cavalry=False, artillery=False, movement_range=None, **overrides):
        """Internal helper — builds a Marshal with shared defaults."""
        if movement_range is None:
            movement_range = 2 if cavalry else 1
        kwargs = {
            "movement_range": movement_range,
            "tactical_skill": 7,
            "skills": {"tactical": 7, "shock": 7, "defense": 7,
                       "logistics": 7, "administration": 7, "command": 7},
            "cavalry": cavalry,
            "artillery": artillery,
            "spawn_location": location,
        }
        kwargs.update(overrides)
        return Marshal(name=name, location=location, strength=strength,
                       personality=personality, nation=nation, **kwargs)

    @staticmethod
    def infantry(name="TestInf", location="Paris", strength=30000,
                 nation="France", personality="cautious", **overrides):
        """Standard infantry marshal."""
        return MarshalFactory._create(
            name=name, location=location, strength=strength,
            personality=personality, nation=nation,
            cavalry=False, artillery=False, **overrides)

    @staticmethod
    def cavalry(name="TestCav", location="Paris", strength=8000,
                nation="France", personality="aggressive", **overrides):
        """Cavalry marshal (movement_range=2 by default)."""
        return MarshalFactory._create(
            name=name, location=location, strength=strength,
            personality=personality, nation=nation,
            cavalry=True, artillery=False, **overrides)

    @staticmethod
    def artillery(name="TestArt", location="Paris", strength=5000,
                  nation="France", personality="cautious", **overrides):
        """Artillery marshal."""
        return MarshalFactory._create(
            name=name, location=location, strength=strength,
            personality=personality, nation=nation,
            cavalry=False, artillery=True, **overrides)

    @staticmethod
    def enemy(name="TestEnemy", location="Berlin", strength=30000,
              nation="Prussia", personality="cautious", **overrides):
        """Enemy infantry marshal (Prussia by default)."""
        return MarshalFactory._create(
            name=name, location=location, strength=strength,
            personality=personality, nation=nation,
            cavalry=False, artillery=False, **overrides)


# ════════════════════════════════════════════════════════════════════════════════
# WORLD FACTORY
# ════════════════════════════════════════════════════════════════════════════════

class WorldFactory:
    """Create WorldState instances for tests."""

    @staticmethod
    def basic(player_nation="France", **overrides):
        """Full WorldState with default regions + marshals.

        Keyword overrides are applied via setattr.
        """
        world = WorldState(player_nation=player_nation)
        for k, v in overrides.items():
            setattr(world, k, v)
        return world

    @staticmethod
    def with_marshals(marshal_list, player_nation="France", current_turn=1, **overrides):
        """WorldState with ONLY the provided marshals (clears defaults).

        Args:
            marshal_list: List of Marshal objects to register.
            player_nation: Player nation (default France).
            current_turn: Starting turn number.
            **overrides: Additional attributes set via setattr.
        """
        world = WorldState(player_nation=player_nation)
        world.marshals.clear()
        for m in marshal_list:
            world.marshals[m.name] = m
        world.current_turn = current_turn
        for k, v in overrides.items():
            setattr(world, k, v)
        return world

    @staticmethod
    def with_war(nation_a="France", nation_b="Prussia",
                 player_nation="France", **overrides):
        """WorldState with an active war between two nations.

        Sets diplomatic_states and war_start_turns with correct key format.
        """
        world = WorldState(player_nation=player_nation)
        key = "|".join(sorted([nation_a, nation_b]))
        world.diplomatic_states[key] = "WAR"
        world.war_start_turns[key] = world.current_turn
        for k, v in overrides.items():
            setattr(world, k, v)
        return world

    @staticmethod
    def diplomatic(player_nation="France", **overrides):
        """WorldState suitable for diplomacy tests.

        Thin wrapper — WorldState already inits diplomacy subsystem.
        Exists for documentation and future extension.
        """
        return WorldFactory.basic(player_nation=player_nation, **overrides)


# ════════════════════════════════════════════════════════════════════════════════
# STANDARD FIXTURES
# ════════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def world():
    """A basic WorldState with default setup."""
    return WorldFactory.basic()


@pytest.fixture
def executor():
    """A fresh CommandExecutor."""
    return CommandExecutor()


@pytest.fixture
def game_state(world):
    """Standard game_state dict wrapping the world fixture."""
    return {"world": world}


@pytest.fixture
def combat_resolver():
    """A fresh CombatResolver."""
    return CombatResolver()


# ════════════════════════════════════════════════════════════════════════════════
# SUITE HYGIENE — no method shadows on the process-lifetime singletons (CR-7-6)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session", autouse=True)
def _the_singletons_carry_no_method_shadows():
    """`monkeypatch.setattr(<instance>, "<method>", ...)` on a process-lifetime
    singleton (`backend.main.executor`, its sub-executors, `backend.main.parser`)
    pollutes the whole session: pytest records `getattr(instance, name)` — the
    BOUND method — and its undo writes that bound method back as an INSTANCE
    attribute, so every later class-level patch of the same method is silently
    bypassed for the singleton. Measured September 22, 2026: three CR-7-6 spy
    pins went red in the full suite and green alone. The static census in
    `test_cr7_6_*` catches the direct forms; this runs once at session END so an
    offender patching through a local alias fails the run by NAME. The rule:
    patch `type(obj)` — for a `CommandExecutor.__getattr__`-delegated name
    (`_execute_cancel`, `handle_diplomatic_dialogue_response`), the SUB-
    executor's class. Measured at boot over all 16 singleton objects: none
    stores a bound method as an instance attribute, so any bound method found
    here was left by a test."""
    yield
    import inspect
    try:
        import backend.main as M
    except Exception:  # pragma: no cover - the suite cannot import main at all
        return
    roots = [getattr(M, "executor", None), getattr(M, "parser", None)]
    roots.append(getattr(getattr(M, "parser", None), "llm", None))
    targets = []
    for root in roots:
        if root is None:
            continue
        targets.append(root)
        targets.extend(v for v in vars(root).values()
                       if getattr(type(v), "__module__", "").startswith("backend"))
    shadows = []
    for obj in targets:
        cls = type(obj)
        for name, value in vars(obj).items():
            if inspect.ismethod(value) or (
                    callable(value) and name in vars(cls) and callable(vars(cls)[name])):
                shadows.append(f"{cls.__name__}.{name}")
    assert not shadows, (
        "a test monkeypatched a method on a singleton INSTANCE and left the bound "
        "method behind as an instance attribute, blinding every later class-level "
        f"patch of it: {sorted(set(shadows))} — patch type(obj) instead")
