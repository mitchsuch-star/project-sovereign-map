# SETTLEMENT_UI_CLEANUP_SPEC v0.28 G2-Slice-W1 Godot Parse Harness.
#
# Invoke headless:
#   Godot_v4.4.1-stable_win64.exe --headless --quit --path godot-client/project-sovereign --script ../../tools/godot_parse_check.gd
#
# The harness parses + loads every settlement-critical Godot script and
# writes a JSON report to tools/godot_parse_report.json. Exit code is
# non-zero on any parse/load failure so CI machines with Godot on PATH
# can fail builds. CI machines without Godot consume the committed
# report and rely on the pytest stale-report guard.
#
# Report shape:
#   {
#     "timestamp": "<ISO8601 UTC>",
#     "godot_version": "<engine version string>",
#     "scripts": [
#       {"path": "...", "parse_ok": bool, "load_ok": bool, "errors": [...]},
#       ...
#     ]
#   }
extends SceneTree


const SETTLEMENT_CRITICAL_SCRIPTS = [
	"res://scripts/utils.gd",
	"res://scripts/dialog_manager.gd",
	"res://scripts/main.gd",
	# CODE-6 (December 18, 2026): main.gd extends this chain; each layer is a
	# script of its own to the engine, so each is parsed and loaded here
	"res://scripts/main_state.gd",
	"res://scripts/main_window.gd",
	"res://scripts/main_render.gd",
	"res://scripts/main_road.gd",
	"res://scripts/main_orders.gd",
	"res://scripts/main_return.gd",
	"res://scripts/main_desk.gd",
	"res://scripts/main_screens.gd",
	"res://scripts/diplomacy_wizard.gd",
	"res://scripts/proposal_confirm_popup.gd",
	# G4F-17: renders the armistice mechanics block on incoming offers
	# (and is the counter-offer popup surface) — settlement-adjacent.
	"res://scripts/incoming_proposal_popup.gd",
	"res://scripts/war_detail_popup.gd",
	"res://scripts/war_status_panel.gd",
	"res://scripts/diplomatic_ledger.gd",
	"res://scripts/top_bar.gd",
	"res://scripts/notification_bar.gd",
	"res://scripts/mailbox_panel.gd",
	# IGR-E: the plunder/secure modal. It is instantiated at RUNTIME by
	# dialog_manager.register, not embedded in main.tscn, so it was covered
	# by neither the script list nor SCENE_INSTANTIATION_CHECKS — a parse
	# error in it passed this harness EXIT=0 and surfaced only in a live
	# boot. It renders a gold figure the player decides on; guard it.
	"res://scripts/capture_choice_dialog.gd",
	# BD (Battle Diorama): the tableau + its locket are runtime-registered
	# (same IGR-E gap class); the enemy-phase dialog gained the view-field
	# links; pause_menu/ui_settings gained the battle-sfx toggle.
	"res://scripts/battle_diorama.gd",
	"res://scripts/portrait_locket.gd",
	"res://scripts/enemy_phase_dialog.gd",
	"res://scripts/pause_menu.gd",
	"res://scripts/ui_settings.gd",
	# DEF-5 naval (NV surfaces): the Admiralty ledger block + the dockyard
	# chip touched these; the XR-1 rule adds every touched script.
	"res://scripts/strategic_ledger.gd",
	"res://scripts/region_panel.gd",
	# Music & Sound Core (wiring half): the autoload + every script the cue
	# map touched (XR-1 — every touched script parses in the harness).
	"res://scripts/audio_manager.gd",
	"res://scripts/popup_base.gd",
	"res://scripts/campaign_log.gd",
	"res://scripts/dispatch_view.gd",
	"res://scripts/marshal_management.gd",
	"res://scripts/proclamation_popup.gd",
	"res://scripts/marshal_petition_dialog.gd",
	"res://scripts/objection_dialog.gd",
	"res://scripts/interrupt_popup.gd",
	"res://scripts/glorious_charge_dialog.gd",
	"res://scripts/clarification_popup.gd",
	"res://scripts/vassal_rebellion_popup.gd",
	"res://scripts/reward_dialog.gd",
	# UXR-3 fixes (Pre-Deploy S12): three popups the slice rewrote to fill
	# their label through `text` (never `append_text`) — loaded here because
	# no IQ-10 shot reaches two of them.
	"res://scripts/commitment_paradox_popup.gd",
	"res://scripts/sabotage_discovery_popup.gd",
	"res://scripts/talleyrand_objection_popup.gd",
	# Main Menu pass (position 6): the front door + the shared Settings
	# surface + the scene hand-off statics (XR-1 — every touched script
	# parses in the harness).
	"res://scripts/main_menu.gd",
	"res://scripts/settings_panel.gd",
	"res://scripts/menu_boot.gd",
	# DD-C (Pre-Deploy S7b): the Load menu lists the saves it cannot read.
	"res://scripts/load_dialog.gd",
	# POSITION 7: the School of War tutor card — runtime-registered via
	# dialog_manager (the IGR-E gap class: covered by neither main.tscn nor
	# the script list unless named here).
	"res://scripts/tutorial_overlay.gd",
	# S14d part 2: the Table lesson's cards (preloaded by the overlay).
	"res://scripts/tutorial_table_steps.gd",
	# UXR-1 (October 9, 2026): the first-run sizing card.
	"res://scripts/scale_card.gd",
	# HC-G: Le Moniteur — the Gazette archive screen (XR-1: every touched
	# script parses in the harness).
	"res://scripts/gazette_view.gd",
	# Row EP GE-2 "the client": the end screen (runtime-registered — the
	# IGR-E gap class) and the API client it fetches the record through.
	"res://scripts/campaign_end.gd",
	"res://scripts/api_client.gd",
	# UXR-2 (Pre-Deploy S9): the one shared resize grip (class_name — run a
	# `--headless --import` pass first after a fresh clone).
	"res://scripts/resize_grip.gd",
	# Row CC, CC-3 "Select, click, Enter": a map gesture's confirm card —
	# runtime-registered by dialog_manager (the IGR-E gap class).
	"res://scripts/order_confirm_card.gd",
	# Session UI-5 (November 12, 2026): the shared kit — the key bindings, the
	# toasts, the busy chip, the picture catalogue — and the two new books.
	"res://scripts/keys.gd",
	"res://scripts/toast_layer.gd",
	"res://scripts/busy_chip.gd",
	"res://scripts/illustrations.gd",
	"res://scripts/codex_view.gd",
	"res://scripts/codex_terms.gd",
	"res://scripts/save_dialog.gd",
	# Session UI-6 (November 13, 2026): the one reading of a marshal, the
	# command desk's marshal row, the Generals' roster row and the war room's
	# selection card (XR-1 — every touched script parses in the harness).
	"res://scripts/marshal_state.gd",
	"res://scripts/marshal_chip_row.gd",
	"res://scripts/marshal_roster_row.gd",
	"res://scripts/selection_card.gd",
	# Row BA, BA-1 (November 14, 2026) "the battle in acts": the tableau's
	# sequencer and the corps plinth (both class_name — run a `--headless
	# --import` pass first after a fresh clone).
	"res://scripts/battle_acts.gd",
	"res://scripts/diorama_plinth.gd",
	# Row FUN, FUN-B1: the field (the battlefield the hours play on) and the
	# battle window that lays it over the table.
	"res://scripts/battle_field.gd",
	"res://scripts/battle_field_host.gd",
	# Row FUN, FUN-B2: the card and the stops under the field (the order of
	# battle and the hand; the field loads it by path).
	"res://scripts/battle_hand.gd",
	# Row IC, the desk (November 19, 2026): THE PEACE / THE WAR / TO DECIDE at
	# the head of the command desk, the list as the turn ends, and the map's
	# key (its 13th entry — the danger mark; main.gd loads all three by path).
	"res://scripts/desk_lines.gd",
	"res://scripts/turn_end_list.gd",
	"res://scripts/map_key.gd",
	# Row IC, Session 2 (November 20, 2026): the ONE table of the simple orders
	# that had no button (IC-V4), and the word table's generated lists for the
	# typed line (both loaded by path).
	"res://scripts/simple_orders.gd",
	"res://scripts/task_words.gd",
	# Row FUN, FUN-4 (December 8, 2026): the strip of what is coming, beside the
	# desk card (main.gd preloads it).
	"res://scripts/coming_strip.gd",
]

# Map Slices 6-7: the map renderer scripts live under scenes/, not
# scripts/ — kept in their own list because the pytest staleness guard for
# SETTLEMENT_CRITICAL_SCRIPTS resolves names against scripts/ only; the
# scenes-dir coverage + staleness checks are owned by
# tests/test_map_owner_fill.py.
const MAP_CRITICAL_SCRIPTS = [
	"res://scenes/map_renderer_base.gd",
	"res://scenes/europe_map.gd",
	"res://scenes/europe_map_smoke.gd",
	"res://scenes/map.gd",
	"res://scenes/map_label_layer.gd",
	# BD: the shared piece art (public accessors added) + the diorama's
	# falling figure — both live under scenes/.
	"res://scenes/war_table_piece.gd",
	"res://scenes/diorama_figure.gd",
	# DEF-5 naval: verdict tints + port glyphs on the connection layer.
	"res://scenes/map_connection_layer.gd",
	# Row CC, CC-3: the selected corps' ring and the ghost road.
	"res://scenes/map_order_layer.gd",
]

# Map Slice 7: headless scene-instantiation checks. instantiate() attaches
# scripts and loads every ext_resource WITHOUT entering the tree (_ready never
# runs, no backend needed). main.tscn additionally verifies the MapArea node is
# scripted by the Europe game map (scenes/map.gd).
const SCENE_INSTANTIATION_CHECKS = [
	"res://scenes/main.tscn",
	"res://scenes/europe_map_smoke.tscn",
	"res://scenes/battle_diorama.tscn",  # BD: runtime-registered modal
	"res://scenes/battle_field.tscn",    # FUN-B1: the window the game registers (table + field)
	# Main Menu pass (position 6): the project's NEW main scene + the shared
	# Settings component it instantiates at runtime (IGR-E gap class).
	"res://scenes/main_menu.tscn",
	"res://scenes/settings_panel.tscn",
	# POSITION 7: the School of War tutor card (runtime-registered).
	"res://scenes/tutorial_overlay.tscn",
	# HC-G: the Gazette screen (top_bar-registered at runtime).
	"res://scenes/gazette_view.tscn",
	# Row EP GE-2: the end screen (dialog_manager-registered at runtime).
	"res://scenes/campaign_end.tscn",
	# Row EP GE-3: the Diplomatic Ledger gained its CONGRESS tab node
	# (top_bar-registered at runtime).
	"res://scenes/diplomatic_ledger.tscn",
	# UXR-2 (Pre-Deploy S9): the gripped screens and the HUD the layout law
	# touched — every one registered at runtime, so a broken grip or fit in
	# them would surface only at a live boot (the IGR-E gap class).
	"res://scenes/strategic_ledger.tscn",
	"res://scenes/marshal_management.tscn",
	"res://scenes/dispatch_view.tscn",
	"res://scenes/campaign_log.tscn",
	"res://scenes/war_status_panel.tscn",
	"res://scenes/war_detail_popup.tscn",
	"res://scenes/region_panel.tscn",
	# Row CC, CC-3: the confirm card (dialog_manager-registered at runtime).
	"res://scenes/order_confirm_card.tscn",
]
const MAIN_SCENE_PATH = "res://scenes/main.tscn"
const MAP_AREA_EXPECTED_SCRIPT = "res://scenes/map.gd"

# IQ-10 "The Client Pass": the capture harnesses are GDScript too, and they
# live OUTSIDE res:// (tools/ at the repo root), so `ResourceLoader` — which
# resolves inside the project — never saw one. A parse error in a harness
# surfaced only when somebody tried to shoot a frame. They are compiled from
# SOURCE here (`_check_tool_script`), with the project's global classes
# (Utils / UiSettings / AudioManager) in scope because `--path` loaded them.
# Every tools/iq10_*.gd must be named in this list (pinned by
# tests/test_iq10_client_pass.py), and so must every harness a pytest DRIVES
# (CN-3: tools/cn3_region_panel_harness.gd, pinned by
# tests/test_cn3_the_chip_tells_the_truth.py; CX-7's
# tools/cx7_predictor_harness.gd, driven by tests/test_cx7_predictor_driven.py)
# — a driven pin whose harness does not parse fails with no output rather than
# naming the line.
const TOOL_SCRIPTS = [
	"res://../../tools/iq10_surface_screenshot.gd",
	# UXR-1 (October 9, 2026): the derivation twins probe, driven by
	# tests/test_uxr1_scale_fix.py.
	"res://../../tools/uxr1_derive_probe.gd",
	"res://../../tools/cn3_region_panel_harness.gd",
	"res://../../tools/cx7_predictor_harness.gd",
	"res://../../tools/cx_r2_completer_harness.gd",
	# Session UI-6: the readback row and the history's fog filter, driven
	# (tests/test_cx_readback_history_fog.py)
	"res://../../tools/readback_harness.gd",
	# Session UI-6: UI6-X22, the scroll that flipped forever (tests/test_ui6_scroll_gutter.py)
	"res://../../tools/ui6_scroll_flip_probe.gd",
	# Session UI-6: the Mode C walk (tools/ui6_mode_c_walk.py)
	"res://../../tools/ui6_mode_c_walk.gd",
	# NUI "The Admiralty on the Map" (tests/test_nui_the_admiralty_on_the_map.py)
	"res://../../tools/nui_top_bar_harness.gd",
	"res://../../tools/nui_map_capture.gd",
	# The School of War, driven (tests/test_tutorial_unbreakable_2026_09_23.py)
	"res://../../tools/tutorial_overlay_harness.gd",
	# Row EP F1 "The first ten minutes", driven (tests/test_ep_f1_the_first_ten_minutes.py)
	"res://../../tools/ep_f1_first_ten_minutes_harness.gd",
	# NUI-2 "The Fleet Rides at Anchor", driven (tests/test_nui2_the_fleet_rides_at_anchor.py)
	"res://../../tools/nui2_admiralty_harness.gd",
	# Row EP F3 "The client layout pass", driven (tests/test_ep_f3_the_client_layout_pass.py)
	"res://../../tools/ep_f3_client_layout_harness.gd",
	# Row EP F2 "The display-name pass", driven (tests/test_ep_f2_the_display_name_pass.py)
	"res://../../tools/ep_f2_display_name_harness.gd",
	# Row EP GE-2 "the client", driven (tests/test_ge2_the_client.py)
	"res://../../tools/ge2_campaign_end_harness.gd",
	# Row EP GE-3 "The Congress of Paris" — the client surfaces, driven
	"res://../../tools/ge3_congress_harness.gd",
	# PC15-10 B4b "The one tail" — the stash-and-raise, driven (tests/test_b4b_the_one_tail.py)
	"res://../../tools/b4b_one_tail_harness.gd",
	# Row CC "Click & Command" — CC-0 + CC-1, driven (tests/test_cc_click_and_command.py;
	# CC-2 tests/test_cc2_march_here.py; CC-3 tests/test_cc3_select_click_enter.py)
	"res://../../tools/cc_client_harness.gd",
	# CC-3's Mode C walk (the real client against a sandboxed backend; frames
	# under docs/audits/cc3_client/) — not driven by a pytest, parsed here
	"res://../../tools/cc3_mode_c_walk.gd",
	# CC-5's Mode C walk (the arrows, `.`, a group order; frames under
	# docs/audits/cc5_client/) — not driven by a pytest, parsed here
	"res://../../tools/cc5_mode_c_walk.gd",
	# CC-4's Mode C walk (the arrival verb, the contradiction asked first, the
	# standing contingency firing; frames under docs/audits/cc4_client/) —
	# not driven by a pytest, parsed here
	"res://../../tools/cc4_mode_c_walk.gd",
	# CX3-R9 (Score Finish Step 7 slice 8): the completer's screenshot tool —
	# not driven by a pytest, parsed here because the slice changed it
	"res://../../tools/cx3_completer_screenshot.gd",
	# The economy gate (Oct 5, 2026): the driven client session — UI/UX C6's
	# delegate evidence, run by the reading's client arm
	"res://../../tools/mode_c_driven_session.gd",
	# UXR-2 (Pre-Deploy S9): the six screens' grips, driven
	# (tests/test_uxr2_grips_driven.py)
	"res://../../tools/uxr2_grip_harness.gd",
	# UXR-3 (Pre-Deploy S11): the action probe, R5 / R6's driven record
	# (tools/uxr3_action_probe.py; its record is read by tests/test_uxr3_the_review.py)
	"res://../../tools/uxr3_action_probe.gd",
	# Row BA, BA-1: the camera for the battle's acts (tools/ba1_acts_walk.py;
	# its record is read by tests/test_ba1_the_battle_in_acts.py)
	"res://../../tools/ba1_acts_walk.gd",
	# Row BA, BA-2: the plan's loop pressed in the real client
	# (tools/ba2_mode_c_walk.py; its record is read by
	# tests/test_ba2_the_walls_and_the_guns.py)
	"res://../../tools/ba2_mode_c_walk.gd",
	# Row BA, BA-3 and BA-4: the day of battle and the roads, pressed in the
	# real client (tools/ba3_mode_c_walk.py, tools/ba4_mode_c_walk.py; BA-4's
	# record is read by tests/test_ba4_the_roads_and_the_fog.py). BA-3's walk
	# was not named here until BA-4 named both (November 16, 2026).
	"res://../../tools/ba3_mode_c_walk.gd",
	"res://../../tools/ba4_mode_c_walk.gd",
	# Row FUN, FUN-5 (December 12, 2026): the log's probe (FUN4-59, driven by
	# tests/test_fun5_the_log_never_starts_mid_sentence.py) and the sea map's
	# (driven by tests/test_fun5_the_sea_map.py).
	"res://../../tools/fun5_log_probe.gd",
	"res://../../tools/fun5_sea_probe.gd",
]

const REPORT_PATH = "res://../../tools/godot_parse_report.json"


func _init():
	var report = {
		"timestamp": Time.get_datetime_string_from_system(true, false) + "Z",
		"godot_version": Engine.get_version_info().get("string", ""),
		"harness": "tools/godot_parse_check.gd",
		"note": "Map Slice 7 refresh: map.gd is the Europe game map (extends europe_map.gd); europe_map_smoke.gd carries the smoke-only demo; scene-instantiation checks added. Invoke from repo root with --path godot-client/project-sovereign --script ../../tools/godot_parse_check.gd after a headless editor/import pass if the class-name cache is missing.",
		"scripts": [],
		"scenes": [],
	}
	var any_failed = false
	for script_path in SETTLEMENT_CRITICAL_SCRIPTS + MAP_CRITICAL_SCRIPTS:
		var entry = _check_script(script_path)
		report["scripts"].append(entry)
		if not entry["parse_ok"] or not entry["load_ok"]:
			any_failed = true
			push_error("[godot_parse_check] %s failed: %s" % [script_path, entry["errors"]])
	for tool_path in TOOL_SCRIPTS:
		var tool_entry = _check_tool_script(tool_path)
		report["scripts"].append(tool_entry)
		if not tool_entry["parse_ok"] or not tool_entry["load_ok"]:
			any_failed = true
			push_error("[godot_parse_check] %s failed: %s" % [tool_path, tool_entry["errors"]])
	for scene_path in SCENE_INSTANTIATION_CHECKS:
		var scene_entry = _check_scene(scene_path)
		report["scenes"].append(scene_entry)
		if not scene_entry["load_ok"] or not scene_entry["instantiate_ok"]:
			any_failed = true
			push_error("[godot_parse_check] %s failed: %s" % [scene_path, scene_entry["errors"]])
	var report_text = JSON.stringify(report, "  ")
	var f = FileAccess.open(REPORT_PATH, FileAccess.WRITE)
	if f == null:
		push_error("[godot_parse_check] Cannot open report file %s" % REPORT_PATH)
		quit(2)
		return
	f.store_string(report_text)
	f.close()
	if any_failed:
		quit(1)
	else:
		quit(0)


func _check_script(path: String) -> Dictionary:
	var entry = {
		"path": path,
		"parse_ok": false,
		"load_ok": false,
		"errors": [],
	}
	if not ResourceLoader.exists(path):
		entry["errors"].append("script_not_found")
		return entry
	# ResourceLoader.load() returns null on parse failure; an actual GDScript
	# resource indicates the file parsed. `reload()` then runs the validator.
	var script = ResourceLoader.load(path)
	if script == null:
		entry["errors"].append("resource_load_returned_null")
		return entry
	entry["parse_ok"] = true
	if not (script is GDScript):
		entry["errors"].append("resource_not_gdscript")
		return entry
	var reload_err = script.reload()
	if reload_err != OK:
		entry["errors"].append("reload_error_%d" % reload_err)
		return entry
	entry["load_ok"] = true
	return entry


func _check_tool_script(path: String) -> Dictionary:
	# A tools/*.gd harness lives outside the project, so it is compiled from
	# its SOURCE: `GDScript.reload()` runs the parser + analyzer + compiler and
	# returns non-OK on any failure. It is never instantiated (a harness
	# `extends SceneTree`), so nothing here opens a window.
	var entry = {
		"path": path,
		"parse_ok": false,
		"load_ok": false,
		"errors": [],
	}
	var f = FileAccess.open(path, FileAccess.READ)
	if f == null:
		entry["errors"].append("script_not_found")
		return entry
	var source = f.get_as_text()
	f.close()
	if source.strip_edges() == "":
		entry["errors"].append("script_empty")
		return entry
	var script = GDScript.new()
	script.source_code = source
	var reload_err = script.reload()
	if reload_err != OK:
		entry["errors"].append("reload_error_%d" % reload_err)
		return entry
	entry["parse_ok"] = true
	entry["load_ok"] = true
	return entry


func _check_scene(path: String) -> Dictionary:
	# instantiate() never adds the node to the tree, so _ready()/@onready never
	# run — this validates the scene's resource graph + attached scripts, not
	# runtime behavior (the live smoke owns that).
	var entry = {
		"path": path,
		"load_ok": false,
		"instantiate_ok": false,
		"errors": [],
	}
	if not ResourceLoader.exists(path):
		entry["errors"].append("scene_not_found")
		return entry
	var packed = ResourceLoader.load(path)
	if packed == null or not (packed is PackedScene):
		entry["errors"].append("scene_load_failed")
		return entry
	entry["load_ok"] = true
	var root = packed.instantiate()
	if root == null:
		entry["errors"].append("instantiate_returned_null")
		return entry
	if path == MAIN_SCENE_PATH:
		var map_area = root.get_node_or_null("MapArea")
		var map_script = map_area.get_script() if map_area != null else null
		var script_path = map_script.resource_path if map_script != null else ""
		entry["map_area_script"] = script_path
		if script_path != MAP_AREA_EXPECTED_SCRIPT:
			entry["errors"].append("map_area_script_mismatch:%s" % script_path)
			root.free()
			return entry
	entry["instantiate_ok"] = true
	root.free()
	return entry
