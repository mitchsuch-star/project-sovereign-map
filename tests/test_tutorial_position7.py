"""POSITION 7 — the /new_game scenario handshake + WorldState.scenario_name
+ the School of War client structural pins.

Backend half (T-A*): the allowlisted scenario request, the display-only
scenario identity field, and their serialization.
Structural half (T-G*, T-B1): added in slice S2 alongside the overlay.
"""

import json
import re
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.models.world_state import WorldState
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def handshake_client(monkeypatch):
    """TestClient with an isolated save dir and a fresh default world.

    Modeled on tests/test_restart_flow.py (the TestClient world-swap trap:
    /new_game rebinds BOTH module globals; assert against main_module.world).
    Runs on the conftest default (SOVEREIGN_SCENARIO=none → bare Europe flag
    world) so the DEFAULT arm is the suite's own baseline boot.
    """
    save_dir = Path("saves") / "__tutorial_handshake_tmp__"
    if save_dir.exists():
        shutil.rmtree(save_dir)
    save_dir.mkdir(parents=True)
    with patch("backend.save_manager.SAVE_DIR", save_dir):
        import backend.main as main_module

        main_module._reset_world_state()
        with TestClient(main_module.app) as client:
            yield client, main_module
        main_module._reset_world_state()
    if save_dir.exists():
        shutil.rmtree(save_dir)


class TestNewGameScenarioParam:
    def test_default_new_game_unchanged(self, handshake_client):
        """T-A1: {} body and NO body both take today's path — a bare/default
        world with scenario_name ''."""
        client, main_module = handshake_client
        for body in ({}, None):
            response = client.post("/new_game", json=body) if body is not None \
                else client.post("/new_game")
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["new_game"] is True
            assert data["game_state"]["scenario_name"] == ""
            assert main_module.world.scenario_name == ""

    def test_tutorial_boot_and_revert(self, handshake_client):
        """T-A2: the named scenario boots The Danube Lesson; a following
        default new_game reverts — no latch leak."""
        client, main_module = handshake_client
        response = client.post("/new_game", json={"scenario": "tutorial"})
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["game_state"]["scenario_name"] == "tutorial"
        assert main_module.world.scenario_name == "tutorial"
        assert main_module.world.get_marshal("Senarmont") is not None
        assert main_module.world.is_at_war("France", "Austria")
        assert main_module.game_state["world"] is main_module.world

        response = client.post("/new_game", json={})
        assert response.json()["game_state"]["scenario_name"] == ""
        assert main_module.world.get_marshal("Senarmont") is None

    def test_unknown_and_hostile_names_refused_world_not_swapped(self, handshake_client):
        """T-A3: unknown names fail loudly naming the allowlist; a raw path
        is never resolved; the running world is untouched."""
        client, main_module = handshake_client
        main_module.world.current_turn = 7
        world_before = main_module.world
        for name in ("europe_1805", "../../saves/x.json", "none",
                     "TUTORIAL", "tutorial "):
            response = client.post("/new_game", json={"scenario": name})
            assert response.status_code == 200
            data = response.json()
            if name.strip() == "tutorial":
                continue  # "tutorial " strips to a valid name — not this arm
            assert data["success"] is False, name
            assert "tutorial" in data["message"], name
            assert main_module.world is world_before, name
            assert main_module.world.current_turn == 7, name

    def test_trailing_space_strips_to_valid(self, handshake_client):
        """The one whitespace nicety: 'tutorial ' strips to the allowlist
        name rather than failing."""
        client, main_module = handshake_client
        response = client.post("/new_game", json={"scenario": "tutorial "})
        assert response.json()["success"] is True
        assert main_module.world.scenario_name == "tutorial"

    def test_allowlist_file_contract(self):
        """T-A4: the allowlist path exists on disk and carries the client
        contract id."""
        import backend.main as main_module
        path = main_module.SCENARIO_ALLOWLIST["tutorial"]
        assert Path(path).exists()
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        assert data["scenario_name"] == "tutorial"

    def test_never_combine_with_smoke_preset(self, handshake_client, monkeypatch):
        """T-A5: an explicit scenario + a smoke preset stays the documented
        never-combine pair — loud failure, world preserved."""
        client, main_module = handshake_client
        monkeypatch.setenv("SOVEREIGN_SMOKE_START", "settlement_losing")
        world_before = main_module.world
        response = client.post("/new_game", json={"scenario": "tutorial"})
        data = response.json()
        assert data["success"] is False
        assert "never combine" in data["message"]
        assert main_module.world is world_before


class TestScenarioNameSerialization:
    def test_default_and_roundtrip(self):
        """T-A6: '' by default; survives to_dict/from_dict; a pre-field save
        (popped key) reads ''."""
        w = WorldState(player_nation="France")
        assert w.scenario_name == ""
        w.scenario_name = "tutorial"
        data = w.to_dict()
        assert data["scenario_name"] == "tutorial"
        restored = WorldState.from_dict(data)
        assert restored.scenario_name == "tutorial"
        data.pop("scenario_name")
        assert WorldState.from_dict(data).scenario_name == ""

    def test_none_value_reads_empty(self):
        w = WorldState(player_nation="France")
        data = w.to_dict()
        data["scenario_name"] = None
        assert WorldState.from_dict(data).scenario_name == ""

    def test_game_state_summaries_carry_it(self):
        """T-A7: both summary variants surface the field — it rides every
        response via build_base_response and the /test payload."""
        w = WorldState(player_nation="France")
        w.scenario_name = "tutorial"
        assert w.get_game_state_summary()["scenario_name"] == "tutorial"
        assert w.get_filtered_game_state_summary()["scenario_name"] == "tutorial"

    def test_test_endpoint_carries_it(self, handshake_client):
        client, main_module = handshake_client
        client.post("/new_game", json={"scenario": "tutorial"})
        response = client.get("/test")
        assert response.json()["game_state"]["scenario_name"] == "tutorial"


# ═══════════════════════════════════════════════════════════════════════════
# The School of War — client structural pins (T-G*) + the suggest-command
# guarantee (T-B1). The .gd files are asserted as text, mirroring
# tests/test_main_menu_and_ux_pass.py.
# ═══════════════════════════════════════════════════════════════════════════

GODOT = REPO / "godot-client" / "project-sovereign"


def _read(rel: str) -> str:
    return read_gd(GODOT / rel, encoding="utf-8")


def _func_body(source: str, func_name: str) -> str:
    """Slice one function's body out of a .gd file (to the next top-level
    func) — the _on_continue_saves_listed slicing idiom."""
    start = source.index(f"func {func_name}")
    end = source.find("\nfunc ", start + 1)
    return source[start:end] if end != -1 else source[start:]


class TestClientStructuralPins:
    def test_g1_consume_arms_old_and_new(self):
        """T-G1: the NEW tutorial arm exists AND the new_game arm keeps the
        one pause flow. Tier 1 (November 8 2026) re-seated the new_game
        literal: the arm carries the menu's seed through
        MenuBoot.take_seed() — same one-flow contract, new argument."""
        gd = _read("scripts/main.gd")
        assert "_on_pause_new_game_requested(MenuBoot.take_seed())" in gd
        assert '"tutorial":\n\t\t\t_on_tutorial_boot_requested()' in gd

    def test_g2_nonmodal_registration_and_observe_only(self):
        """T-G2: registered NON-modal (load-bearing — modal would block
        ESC/hotkeys/war HUD); observed on BOTH response paths; NEVER a
        response-routes entry (the documented end-turn-tail soft-lock)."""
        gd = _read("scripts/main.gd")
        assert 'tutorial_overlay = dialog_manager.register("tutorial_overlay", ' \
               '"res://scenes/tutorial_overlay.tscn", false)' in gd
        # FA-N78: the raw count is kept only as a floor — it is satisfied by
        # 2 and by 8 alike, and it was green for a month while two of the
        # lesson's own beats were blind. The pin that BINDS is the call-only
        # census in TestTheSchoolSeesEveryAnswer below.
        assert gd.count("tutorial_overlay.observe(") >= 2
        routes = _func_body(gd, "_configure_response_routes")
        assert "tutorial" not in routes

    def test_g3_observe_before_routing(self):
        """T-G3: inside _on_command_result the observe sits AHEAD of
        _route_response_ui so early-returning routes still reach the tutor."""
        body = _func_body(_read("scripts/main.gd"), "_on_command_result")
        assert body.index("tutorial_overlay.observe(") \
            < body.index("_route_response_ui(")

    def test_g4_menu_pins(self):
        menu = _read("scripts/main_menu.gd")
        assert '_add_menu_button("tutorial"' in menu
        assert '_launch("tutorial")' in menu
        # S14d part 2 (October 24, 2026): the enabling arm names both School
        # rows — flipped consciously from '"begin", "return", "tutorial":'.
        assert '"begin", "return", "tutorial", "tutorial_table":' in menu
        assert '"tutorial"' in _read("scripts/menu_boot.gd")

    def test_g5_api_client_signature(self):
        # Tier 1 (November 8 2026): the signature gained a trailing
        # `seed: String = ""` — defaulted, so every existing call site is
        # untouched; the wire body carries "seed" only when non-empty.
        api = _read("scripts/api_client.gd")
        assert ('func new_game(callback: Callable, scenario: String = "", '
                'seed: String = "")') in api
        assert '"scenario"' in api

    def test_g6_overlay_hygiene(self):
        """T-G6: no timers of any kind; the overlay can never SEND a command
        (fills only, via the suggest signal); layer 90 under the modal band;
        hidden until armed; the layer index + the UiSettings latch exist."""
        overlay = _read("scripts/tutorial_overlay.gd")
        assert "get_tree().create_timer" not in overlay
        assert "send_command" not in overlay
        assert "suggest:" in overlay
        assert "signal suggest_command" in overlay
        scene = _read("scenes/tutorial_overlay.tscn")
        assert "layer = 90" in scene
        assert "visible = false" in scene
        assert "90: tutorial_overlay" in _read("scripts/dialog_manager.gd")
        settings = _read("scripts/ui_settings.gd")
        assert "static func get_tutorial_done" in settings
        assert "static func set_tutorial_done" in settings

    def test_g7_r159_screen_teaching_lines(self):
        """T-G7 (R159): each core screen names the mechanic it displays —
        one distinctive substring per surface."""
        ledger = _read("scripts/strategic_ledger.gd")
        for fragment in (
            "The muster of your corps",
            "The provinces of the Empire",
            "The treasury's books",
            "What the fog concedes",
            "The levy pools your recruits draw on",
            "Orders that march without you",
            # S14D-X2 (October 23, 2026): the Admiralty's subtitle was unpinned
            # and the LAWS book had none — the eighth book's line, and the
            # seventh's, pinned with the other six.
            "The fleet, the blockades, the crossings",
            "The laws of the Empire",
            # S14D-X28 (October 23, 2026): the Economy pointer carries the Alt rule.
            "press 7 (Alt+7 while you type)",
        ):
            assert fragment in ledger, fragment
        # CONSCIOUS FLIP, A11 (CA9 row 3), Aug 9 2026. The R159 sentence
        # for this screen used to be "reward them before they ask", which
        # the grievance audit measured as false in both halves: no reward,
        # expectation, estate or pension term appears anywhere in
        # `jealousy._threshold_for`, and the [ Reward… ] chip is gated
        # shut until the marshal HAS asked. R159 asks each screen to name
        # the mechanic it displays — naming it wrongly is worse than not
        # naming it, so the sentence changed and this pin moved with it.
        assert "only glory answers envy" in _read("scripts/marshal_management.gd")
        assert "Every court of Europe" in _read("scripts/diplomatic_ledger.gd")
        assert "tooltip_text" in _read("scripts/war_status_panel.gd")
        assert "the price of peace" in _read("scripts/war_detail_popup.gd")
        # S14D-X35 (October 23, 2026): the door line names the table it opens,
        # and the coalition label the whole-war road.
        assert "Negotiate opens the table, where every court signs for itself" in _read("scripts/war_detail_popup.gd")
        assert "each with its own table" in _read("scripts/war_detail_popup.gd")
        assert "One province — who holds it" in _read("scripts/region_panel.gd")
        assert "it lapses" in _read("scripts/mailbox_panel.gd")
        assert "before you spend a single order" in _read("scripts/dispatch_view.gd")


# ═══════════════════════════════════════════════════════════════════════════
# Aug 8 live-report fixes (user drove the lesson): the end-turn int(null)
# crash + the tutorial eating the campaign's autosave.
# ═══════════════════════════════════════════════════════════════════════════


class TestOverlayPayloadIntSafety:
    """The end-turn step crashed live: main.py stamps `turn_ended: null` on
    every non-end-turn response, Dictionary.get()'s default does NOT apply to
    a present-but-null key (the CLAUDE.md `.get('key', 0)` trap), and
    GDScript int(null) is a script error ("Nonexistent 'int' constructor").
    Every int read off a PAYLOAD must route through the null-safe _as_int;
    authored STEPS constants may keep bare int()."""

    def test_as_int_helper_exists(self):
        overlay = _read("scripts/tutorial_overlay.gd")
        assert "static func _as_int(" in overlay

    def test_no_bare_int_over_payload_reads(self):
        import re

        overlay = _read("scripts/tutorial_overlay.gd")
        # A BARE int( — not the tail of _as_int( — over any .get() payload
        # read. (The naive substring check matched inside _as_int itself.)
        bare = re.findall(
            r"(?<![\w])int\((?:response|gs)[^\n]*\.get\(", overlay
        )
        assert not bare, f"payload int() regressed: {bare}"
        # The helper definition + the four payload sites (turn ×2, pool,
        # turn_ended).
        assert overlay.count("_as_int(") >= 5


class TestOverlayPayloadBoolSafety:
    """TUT-F3 (Aug 8 live report, second family — 'Invalid call. Nonexistent
    'bool' constructor' after trust + end turn): GDScript's bool() constructor
    accepts ONLY bool/int/float, so bool(null) AND bool(Dictionary) are both
    hard script errors — and the backend's popup passthroughs stamp
    `pending_objection: null` / `pending_capture_choice: null` on every
    response (present-but-null survives .get()'s default, the same trap
    TUT-F1 closed for ints; a LIVE objection is a Dictionary, which bool()
    rejects just as hard). Every bool read off a PAYLOAD routes through the
    null-safe _truthy, which uses Variant truthiness instead of the
    constructor."""

    def test_truthy_helper_exists(self):
        overlay = _read("scripts/tutorial_overlay.gd")
        assert "static func _truthy(" in overlay
        # The helper itself must not call the constructor it exists to avoid
        # (its COMMENT names bool(null) — check code lines only).
        helper = overlay.split("static func _truthy(")[1].split("\n\n")[0]
        code_lines = [ln for ln in helper.splitlines()
                      if not ln.strip().startswith("#")]
        assert "bool(" not in "\n".join(code_lines).replace("-> bool", "")

    def test_no_bare_bool_over_payload_reads(self):
        import re

        overlay = _read("scripts/tutorial_overlay.gd")
        bare = re.findall(
            r"(?<![\w])bool\((?:response|gs)[^\n]*\.get\(", overlay
        )
        assert not bare, f"payload bool() regressed: {bare}"
        # The helper definition + the five payload sites (success ×3,
        # pending_objection, pending_capture_choice).
        assert overlay.count("_truthy(") >= 6


class TestTutorialSaveIsolation:
    """The lesson must never eat the campaign's saves: /new_game autosaves on
    boot and every end-turn autosaves again — both were overwriting
    autosave.json, and the menu's Continue reads the NEWEST save, so one
    tutorial session destroyed the campaign autosave AND hijacked Continue.
    The guard lives in save_manager.autosave() (single source — every call
    site inherits); manual player-named tutorial saves stay allowed."""

    def test_autosave_skips_tutorial_world(self, tmp_path):
        from backend import save_manager

        world = WorldState()
        world.scenario_name = "tutorial"
        with patch("backend.save_manager.SAVE_DIR", tmp_path):
            result = save_manager.autosave(world)
        assert result["success"] is True
        assert result.get("skipped") == "tutorial"
        assert not (tmp_path / save_manager.AUTOSAVE_FILENAME).exists()

    def test_autosave_still_writes_campaign_world(self, tmp_path):
        from backend import save_manager

        world = WorldState()
        assert world.scenario_name == ""
        with patch("backend.save_manager.SAVE_DIR", tmp_path):
            result = save_manager.autosave(world)
        assert result["success"] is True
        assert result.get("skipped") is None
        assert (tmp_path / save_manager.AUTOSAVE_FILENAME).exists()

    def test_new_game_tutorial_leaves_existing_autosave_untouched(
        self, handshake_client
    ):
        client, main_module = handshake_client
        from backend import save_manager

        # A campaign autosave exists first (default boot refreshes it).
        response = client.post("/new_game")
        assert response.json()["autosave_success"] is True
        autosave_path = Path("saves") / "__tutorial_handshake_tmp__" \
            / save_manager.AUTOSAVE_FILENAME
        assert autosave_path.exists()
        before = autosave_path.read_bytes()

        # Booting the LESSON leaves it byte-identical and says so.
        response = client.post("/new_game", json={"scenario": "tutorial"})
        data = response.json()
        assert data["success"] is True
        assert data["autosave_success"] is True
        assert "campaign autosave is untouched" in data["message"]
        assert autosave_path.read_bytes() == before

    def test_tutorial_end_turn_does_not_write_autosave(self, handshake_client):
        client, main_module = handshake_client
        from backend import save_manager

        client.post("/new_game", json={"scenario": "tutorial"})
        autosave_path = Path("saves") / "__tutorial_handshake_tmp__" \
            / save_manager.AUTOSAVE_FILENAME
        assert not autosave_path.exists()
        response = client.post("/command", json={"command": "end turn"})
        assert response.json()["success"] is True
        assert main_module.world.current_turn == 2
        assert not autosave_path.exists(), (
            "the end-turn autosave wrote the campaign slot from the tutorial"
        )

    def test_g8_parse_harness_covers_the_new_files(self):
        harness = (REPO / "tools" / "godot_parse_check.gd").read_text(encoding="utf-8")
        assert "res://scripts/tutorial_overlay.gd" in harness
        assert "res://scenes/tutorial_overlay.tscn" in harness


class TestSuggestCommandsParse:
    def test_b1_every_suggest_mock_parses_to_its_action(self):
        """T-B1: every chip the tutor offers is guaranteed to parse — each
        (suggest, suggest_action) pair from the step table is mock-parsed
        against the tutorial world's own roster. Edit the two fields
        together; an unparseable chip is a dead button."""
        import re

        from backend.commands.parser import CommandParser

        overlay = _read("scripts/tutorial_overlay.gd")
        suggests = re.findall(r'"suggest":\s*"([^"]*)"', overlay)
        actions = re.findall(r'"suggest_action":\s*"([^"]*)"', overlay)
        assert len(suggests) == len(actions)
        assert len(suggests) >= 10, "the step table lost its suggests"
        pairs = [(s, a) for s, a in zip(suggests, actions) if s != ""]
        assert pairs, "no non-empty suggests found"

        world = WorldState.from_scenario(
            str((REPO / "godot-client" / "project-sovereign" / "assets"
                 / "maps" / "tutorial_1805.json")))
        parser = CommandParser(use_real_llm=False)
        for suggest, expected_action in pairs:
            assert expected_action != "", suggest
            result = parser.parse(suggest, world=world)
            assert result.get("success"), (suggest, result.get("error"))
            got = result["command"]["action"]
            assert got == expected_action, (suggest, got, expected_action)


class TestTheDiplomacyRowsTeachTheCabinetNotATypedVerb:
    """⟨SF step=pre-deploy S14d · S14D-X17 · pillar=first_contact⟩ The script's
    "Diplomacy (SHIPPED)" inventory table is what the tutorial author teaches
    FROM. Ruling G1 redirects a typed diplomatic verb to the Cabinet, and
    diplomacy is never typed — every act is a Cabinet row or a card button —
    so the table may not teach "Type proposals naturally: 'offer Austria
    peace'", nor claim a wizard line (R159) that the wizard never carried."""

    SCRIPT = REPO / "docs" / "TUTORIAL_SCRIPT.md"
    HEADING = "### Diplomacy (SHIPPED)"
    # A quoted example opening on a diplomatic verb: "offer Austria peace",
    # 'propose an alliance', “negotiate with Russia”.
    TYPED_EXAMPLE = re.compile(
        r"""(?:^|[\s(:])["'\u201c\u2018](?:offer|propose|negotiate)\b""",
        re.IGNORECASE)

    @classmethod
    def _table(cls) -> list:
        text = cls.SCRIPT.read_text(encoding="utf-8")
        assert cls.HEADING in text, "the Diplomacy (SHIPPED) heading moved"
        section = text.split(cls.HEADING, 1)[1]
        section = re.split(r"^#{2,3} ", section, maxsplit=1, flags=re.MULTILINE)[0]
        rows = [ln.strip() for ln in section.splitlines() if ln.strip().startswith("|")]
        return rows

    def test_the_table_teaches_no_typed_diplomatic_example(self):
        rows = self._table()
        assert len(rows) >= 6, rows  # header, rule, and the concept rows
        body = rows[2:]
        for row in rows:
            assert "Type proposals" not in row, row
            assert "R159 lines name both" not in row, row
            assert not self.TYPED_EXAMPLE.search(row), row
        assert all(row.count("|") == 4 for row in rows), "the table lost a column"
        joined = "\n".join(body)
        assert "Cabinet" in joined, "the table no longer names the Cabinet door"

    def test_the_detector_is_not_vacuous(self):
        """Two-directional: the retired row WOULD have tripped the census."""
        retired = ('| Type proposals naturally | Example: "offer Austria peace" '
                   "\u2014 or use the wizard's guided terms | Must-know |")
        assert self.TYPED_EXAMPLE.search(retired)
        assert self.TYPED_EXAMPLE.search("say 'propose an alliance'")
        assert not self.TYPED_EXAMPLE.search("the Cabinet's rows, Send as suggested")
