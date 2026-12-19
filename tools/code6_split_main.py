"""CODE-6 (December 18, 2026): split the client's main.gd into a chain of scripts.

    python tools/code6_split_main.py <repo root>                 # plan only: prints, writes nothing
    python tools/code6_split_main.py <repo root> --apply         # writes the layer files and main.gd
    python tools/code6_split_main.py <repo root> --map=<out.json> # also writes function -> file

Nothing the player sees changes: every top-level declaration of main.gd is moved
WHOLE, byte for byte, with the blank lines and column-0 comments directly above
it. The chunks of all the files, put back in their original order, are the
original file byte for byte (checked on every run, before anything is written).

The shape (S16's measure, `.claude/s16_notes/split_main.py`, refined here):
  * a chain of scripts, each `extends` the one below; main.gd on top is still
    the scene's script (`scenes/main.tscn`);
  * every member (const / var / @onready var) goes to the bottom file,
    main_state.gd, in its original order, so every layer sees all of them;
  * the engine's own callbacks (`_ready`, `_input`, `_process`, ...) stay in
    main.gd, and so does the TANGLED CORE: the largest group of functions that
    call each other in a ring (a ring cannot be cut across files that only see
    downward). A function moves down only if nothing it can reach calls back
    into the core;
  * a movable function is given a layer by what it does (THEMES: its name, or
    the stretch of the original file it stood in); the layers are ordered by
    the call graph (the order that leaves the fewest lines away from their
    theme), and any function called from a lower layer then sinks into the
    lowest layer that calls it, until no layer calls upward. A parent script
    cannot see its child's functions: this is what makes the chain parse.
"""
from __future__ import annotations

import collections
import itertools
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1])
APPLY = "--apply" in sys.argv
SCRIPTS = ROOT / "godot-client" / "project-sovereign" / "scripts"
SRC = SCRIPTS / "main.gd"

STATE = "main_state.gd"
TOP = "main.gd"
# each layer: (file, what it holds, in everyday words)
THEME_WHAT = {
    "main_window.gd": "the command window and its frame: printing a line, the log and its scrolling, the window's size and text scale, the grips, the bars and their figures, the map's buttons",
    "main_render.gd": "what a reply says: the result, the battle report, the morning dispatch and the other printed reports",
    "main_road.gd": "the command line: the history, the predictor and its suggestions, the read-back under the line",
    "main_orders.gd": "orders on the map: clicking and dragging a corps, the order card, groups, directives and armies",
    "main_desk.gd": "the desk and the turn: THE PEACE / THE WAR / TO DECIDE, the strip of what is coming, the end-turn checks, the enemy's moves played on the map",
    "main_return.gd": "what waits while a card or letter is up, and how control comes back: the stashes, the routes, the battle days",
    "main_screens.gd": "screens, panels and dialogs: which one is open, the keys and buttons that open them, saving and loading",
    "main_kit.gd": "small helpers the other layers share",
}
THEMES = list(THEME_WHAT)
ENGINE = {"_ready", "_process", "_physics_process", "_input", "_unhandled_input",
          "_unhandled_key_input", "_gui_input", "_shortcut_input", "_notification", "_draw",
          "_enter_tree", "_exit_tree", "_init", "_get_minimum_size", "_can_drop_data",
          "_drop_data", "_get_drag_data", "_make_custom_tooltip", "_has_point", "_get_tooltip",
          "_to_string", "_get", "_set", "_get_property_list"}

# first match wins; tested against the function's name
RULES = [
    ("main_window.gd", r"^(add_output|_snap_output|_trim_old_messages|_scroll_output|_output_|_on_output_(?!meta)"
                       r"|_draw_output_head|_begin_reply|_end_reply|_reply_top_px|_hold_tall_reply|_resnap_output"
                       r"|_add_separator|_format_number|_signed_number|_stringify_list|_ui6_hold_reply"
                       r"|_ui6_note_log_line|_fr1_log_floor|_log_floor|_ui5_open_log|_ui5_close_log|_fold_header"
                       r"|_ui6_bb_escape|_ui6_thousands|_levy_text)"),
    ("main_return.gd", r"^(_stash_|_response_has_|_route_\w+_response$|_clear_pending_surfaces|_fill_pending_"
                       r"|_show_pending_petition|_take_pending_battle_days|_proposal_dismiss_key|_pw_shut_the_stack_list"
                       r"|_configure_response_routes|_raise_order_card|_release_the_day_panel|_ending_known|_consider_ending"
                       r"|_last_game_state_for_ending|_the_battle_is_closed|_the_same_battle|_mark_watched"
                       r"|_a_battle_waits_to_be_watched|_day_|_remember_day|_remember_days|_the_days_|_the_day_raises"
                       r"|_refresh_the_day|_on_day_refreshed|_park_the_day_table|_dismiss_day_notice|_prune_the_days"
                       r"|_queue_pinned_refresh|_refresh_pinned_now|_restore_parked_draft)"),
    ("main_render.gd", r"^(_display_|_render_law|_add_\w+_clock_line|congress_clock_tint|_peace_outcome_label"
                       r"|_pw_dialogue_echo|_say_|_print_quiet_fog_lines|_show_action_cost|_show_mild_dispatches"
                       r"|_enemy_phase_is_quiet_fog|_turn_head_of|_head_has_|_pw_digest_|_pw_say_the_digest"
                       r"|_fun4_say_|_ui5_ap_total|_ui5_verb_for|_ui5_order_cue|_status_mark|_note_the_end_of_the_day"
                       r"|_failure_line|_no_envoys_line)"),
    ("main_road.gd", r"^(_history_|_add_to_history|_forget_unreadable_command|_readback_|_on_readback|_ui6_install_readback_row"
                     r"|_install_suggestion_row|_on_suggestion_meta_clicked|_\w*suggestion|_accept_suggestion|_take_suggestion"
                     r"|_refresh_after_accept|_pw3_\w*line_ideas|_on_command_text_changed|_maybe_print_parser_hint"
                     r"|_contains_word|_is_word_char|_nation_forms|_names_a_nation|_mentions_a_nation|_names_court_after_to"
                     r"|_is_end_turn_phrasing|_is_text_key|_resume_editing|_offer_beside_line|_type_through_ready"
                     r"|_strip_desk_address|_is_advisory_question|_matches_cabinet_family|_is_diplomat_addressed"
                     r"|_cabinet_control_for|_redirect_diplomatic_command|_write_on_the_line|_line_insert_name"
                     r"|_refresh_send_button|_order_input_ready|_ui6_pen_writes_marshal|_ui6_dress_send_button)"),
    ("main_orders.gd", r"^(_click_|_select_marshal|_order_|_on_order_|_own_field_marshal|_last_click_|_piece_|_on_piece_"
                       r"|_stack_|_on_stack_|_fetch_order_|_on_march_|_reread_order_selection|_clear_order_selection"
                       r"|_on_modal_shown|_quote_key|_show_ghost_for|_reading_tag|_refusal_tag|_arrow_may_take_a_click"
                       r"|_on_standing_|_idle_marshals|_cycle_idle_marshal|_set_order_group|_directive_|directive_report"
                       r"|_ic_names_line|_build_order_strip|order_strip_text|_render_order_strip|_group_strip_text"
                       r"|_show_order_strip|_fit_order_strip|_pw_dock_card_beside_the_window|_ic_take_armies|_ic_army_"
                       r"|_ic_group_|_on_army_|_on_name_army|_region_lookup|_draft_region|_refresh_draft_glow"
                       r"|_ui6_marshal_rows|_ui6_refresh_marshal_row|_ui6_mark_selected|_ui6_selection_|_ui6_show_selection_card"
                       r"|_ui6_hide_selection_card|_ui6_group_total|_ui6_card_width_cap|_ui6_slot_digit|_ui6_digits_live"
                       r"|_ui6_press_slot|_ui6_order_answered|_ui6_after_order|_ui6_next_idle_after|_ui6_shared_offer_head"
                       r"|_ui6_dim|_pw3_note_take_back|_on_map_order_hover|_on_marshal_chip_|_on_marshal_row_|_on_selection_|_on_task_presets"
                       r"|_on_generals_locate_requested|_on_panel_marshal_select|_fetch_march_quotes|_marshal_key_for"
                       r"|_ic_go_to_marshal)"),
    ("main_desk.gd", r"^(_ic_|_fun4_|_pw_take|_pw_takers|_treasury_goes_negative|_army_warning_stands|_show_lapse_confirmation"
                     r"|_ui5_idle_|_pw_replay_|_pw_after_the_report|_take_goals_met|_flush_goals_met|_desk_mode"
                     r"|_open_the_dispatch|_on_report_dispatch_requested)"),
    ("main_window.gd", r"^(_minimize_terminal|_restore_terminal|_toggle_terminal|_apply_terminal_size|_relayout_terminal"
                       r"|_terminal_left|_hud_|_position_resize_grip|_reposition_after_layout|_create_resize_grip"
                       r"|_on_grip_gui_input|_resize_terminal_from_mouse|_reset_terminal_size|_on_root_resized|_fit_"
                       r"|_queue_fit|_apply_ui_scale|_on_ui_scale_changed|_step_ui_scale|_on_scale_(?:up|down)_pressed"
                       r"|_update_text_size_readout|_on_text_size_changed|_on_layout_reset|_ctrl_scale_key|_on_dock_changed"
                       r"|_on_bar_height_changed|_refit_hud_band|_build_scale_card|open_scale_card|_ui6_build_desk"
                       r"|_ui6_apply_desk_mode|_ui6_set_constant|_ui6_seat_|_ui6_column_top|_ui6_bar_log_height|_ui6_dress_"
                       r"|_ui6_refresh_status_tips|_ui6_refresh_bar|_ui6_bar_figures|_ui6_build_right_wing|_ui6_fit_right_wing"
                       r"|_ui6_dock_card_in_wing|_fr1_|_dress_status_glyphs|_war_hud_rect|_push_map_label_avoid_rects"
                       r"|_ui5_build_busy_chip|_ui5_place_busy_chip|_ui5_busy_sync|_ui5_bar_mode|_ui5_toggle_hud"
                       r"|_pw3_toggle_map_key|_pw3_fit_map_key|_refresh_map_controls|_on_map_zoom|_on_fit_europe"
                       r"|_on_wide_map_changed|_update_status|_update_diplomatic_top_bar|_set_pending_|_set_cabinet_locked"
                       r"|_set_open_envoys_prompt_visible|_update_gold_display|_apply_manpower|_update_manpower_display"
                       r"|_update_admiralty_chip|_update_war_panel_visibility|_on_output_scroll_resized)"),
    ("main_screens.gd", r"^(_is_modal_dialog_open|_is_screen_open|_is_hotkey_blocked|_petition_allows_lookup|_on_screen_changed"
                        r"|_on_wizard_|_open_|open_|_on_diplomacy_button_pressed|_on_reward_|_on_ledger_|_on_region_panel_closed"
                        r"|_on_map_fleet_clicked|_on_map_sea_link_clicked|_on_region_negotiate_requested|_on_war_"
                        r"|_on_coalition_header_clicked|_on_pause_|_on_tutorial_|_on_first_open_|_ui5_build_overlays"
                        r"|_ui5_overlay_open|_ui5_toggle_codex|_ui5_open_save_dialog|_ui5_resolve_leave|_ui5_quick"
                        r"|_ui5_map_mode_name|_ui5_current_map_mode|_ui5_refresh_map_mode_chip|_on_codex_closed"
                        r"|_on_save_dialog_|_on_quicksave_result|_on_quickload_listed|_on_show_on_map_requested"
                        r"|_on_focus_region_requested|_ui6_fill_more_menu|_ui6_on_more_menu_hidden|_ui6_on_rail_moved"
                        r"|_ui6_press_outside_folds_the_log|_ui6_toggle_log|_ui6_open_generals|_ui6_refresh_rail_suspension"
                        r"|_ui6_toast_reply|_show_welcome|_boot_view_shown|_on_llm_key_pushed|_push_stored_llm_key"
                        r"|_on_map_topology_received|_try_finalize_initial_map_bootstrap|_reset_frontend_state_for_world_swap"
                        r"|_on_campaign_end_main_menu_requested|_on_view_field_requested|_refresh_open_info_screens"
                        r"|_process_active_wars|_find_war_data|_is_war_archived_in_cache|_remember_game_state"
                        r"|_update_map_from_game_state|_close_)"),
]

raw = SRC.read_bytes()
CRLF = b"\r\n" in raw
text = raw.decode("utf-8").replace("\r\n", "\n")
if not text.lstrip("﻿").startswith("extends Control"):
    # the record of a one-time cut: run on the tree it was made for (S16's
    # `1eb9022b`), never on a main.gd that is already the top of the chain
    sys.exit(f"{SRC} is already split (its first line: {text.splitlines()[0]!r}) — nothing to do")
assert text.endswith("\n"), "main.gd must end with a newline"
lines = text[:-1].split("\n")

DECL = re.compile(r"^(?:@[A-Za-z_]+(?:\([^)]*\))?\s+)*(static\s+func|func|var|const|signal|enum|class_name|class|extends)\b\s*([A-Za-z_][A-Za-z0-9_]*)?")
ANNO = re.compile(r"^@[A-Za-z_]+(?:\(.*\))?\s*$")
BAR = re.compile(r"^# ?[=\u2500\u2550\-]{20,}\s*$")


def declaration_lines():
    out = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if line and not line[0].isspace() and not line.startswith("#"):
            if ANNO.match(line):
                j = i
                while j < n and ANNO.match(lines[j]):
                    j += 1
                if j < n and DECL.match(lines[j]):
                    out.append((i, j))
                    i = j + 1
                    continue
            if DECL.match(line):
                out.append((i, i))
        i += 1
    return out


chunks = []
for first, decl in declaration_lines():
    top = first
    while top > 0 and (lines[top - 1] == "" or lines[top - 1].startswith("#")):
        top -= 1
    chunks.append({"top": top, "decl": decl})
assert chunks[0]["top"] == 0, "the file must open with its extends line"
for k, c in enumerate(chunks):
    c["end"] = chunks[k + 1]["top"] if k + 1 < len(chunks) else len(lines)
    m = DECL.match(lines[c["decl"]])
    kind = " ".join(m.group(1).split())
    c["kind"] = "func" if kind.endswith("func") else kind
    c["name"] = m.group(2) or ""
    c["text"] = "\n".join(lines[c["top"]:c["end"]])
    c["lines"] = c["end"] - c["top"]
assert "\n".join(c["text"] for c in chunks) + "\n" == text, "the chunks do not add up to the file"
assert chunks[0]["kind"] == "extends" and lines[chunks[0]["decl"]].strip() == "extends Control"
for c in chunks:
    assert c["kind"] in ("extends", "const", "var", "func"), (c["kind"], c["name"])
    # no code line at column 0 inside a chunk but its own declaration: a
    # column-0 line in a string or a stray statement would be cut wrongly
    for i in range(c["decl"] + 1, c["end"]):
        line = lines[i]
        if line and not line[0].isspace() and not line.startswith("#"):
            assert c["kind"] != "func" and re.match(r"^[\]\)\}]", line), (c["name"], i + 1, line)

# the file's own opening banner (lines under `extends Control`, above the first
# member's own comment) is the controller's description: it stays at main.gd's head
first_member = chunks[1]
head_end = first_member["top"]
while head_end < first_member["decl"] and not (lines[head_end] == "" and head_end > first_member["top"]):
    head_end += 1
OPENING = "\n".join(lines[first_member["top"]:head_end])
assert "Main UI Controller" in OPENING, OPENING
first_member["text"] = "\n".join(lines[head_end:first_member["end"]])
first_member["lines"] = first_member["end"] - head_end

funcs = {c["name"]: c for c in chunks if c["kind"] == "func"}
assert len(funcs) == sum(1 for c in chunks if c["kind"] == "func"), "a function is defined twice"

STRING = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
IDENT = re.compile(r"(?<![A-Za-z0-9_\.])([A-Za-z_][A-Za-z0-9_]*)\b")
SELF = re.compile(r"\bself\.([A-Za-z_][A-Za-z0-9_]*)\b")


def names_in(body: str):
    found = set()
    for line in body.split("\n"):
        line = STRING.sub('""', line)
        cut = line.find("#")
        if cut >= 0:
            line = line[:cut]
        found.update(IDENT.findall(line))
        found.update(SELF.findall(line))
    return found


for c in chunks:
    c["calls"] = sorted(n for n in names_in(c["text"]) if n in funcs and n != c["name"])
for c in chunks:
    if c["kind"] != "func":
        assert not c["calls"], f"a member's initialiser calls a function: {c['name']} -> {c['calls']}"

# the tangled core: the largest strongly connected group
index, low, on, stack, groups, counter = {}, {}, set(), [], [], [0]
for start in funcs:
    if start in index:
        continue
    work = [(start, iter(funcs[start]["calls"]))]
    index[start] = low[start] = counter[0]
    counter[0] += 1
    stack.append(start)
    on.add(start)
    while work:
        node, it = work[-1]
        moved = False
        for nxt in it:
            if nxt not in index:
                index[nxt] = low[nxt] = counter[0]
                counter[0] += 1
                stack.append(nxt)
                on.add(nxt)
                work.append((nxt, iter(funcs[nxt]["calls"])))
                moved = True
                break
            if nxt in on:
                low[node] = min(low[node], index[nxt])
        if moved:
            continue
        work.pop()
        if work:
            low[work[-1][0]] = min(low[work[-1][0]], low[node])
        if low[node] == index[node]:
            group = []
            while True:
                w = stack.pop()
                on.discard(w)
                group.append(w)
                if w == node:
                    break
            groups.append(group)
core = set(max(groups, key=len))
assert len(core) > 50, "no tangled core found — the rule below would move everything"

sys.setrecursionlimit(10000)
_memo: dict = {}


def reaches_core(name):
    if name in _memo:
        return _memo[name]
    _memo[name] = False            # a ring outside the core cannot reach it through itself
    hit = name in core or any(reaches_core(g) for g in funcs[name]["calls"])
    _memo[name] = hit
    return hit


movable = {n for n in funcs if n not in ENGINE and not reaches_core(n)}

# the predictor's own banner section (CX-3): unnamed helpers there are the road's
road_from = road_to = None
marks = [i for i in range(len(lines) - 2)
         if BAR.match(lines[i]) and lines[i + 1].startswith("#") and BAR.match(lines[i + 2])]
for k, i in enumerate(marks):
    if "THE PREDICTOR" in lines[i + 1]:
        road_from = i
        road_to = 14_821 - 1   # the completer's helpers end where the UI-5 kit begins
        road_to = next((j for j in range(i, len(lines)) if lines[j].startswith("func _ui5_build_overlays")), road_to)
assert road_from is not None, "the predictor's section banner is gone"

wanted = {}
for name in funcs:
    if name not in movable:
        continue
    c = funcs[name]
    pick = None
    for file_name, pattern in RULES:
        if re.match(pattern, name):
            pick = file_name
            break
    if pick is None and road_from <= c["decl"] < road_to:
        pick = "main_road.gd"
    wanted[name] = pick or "main_kit.gd"

# an unnamed helper ("main_kit.gd") called only from ONE theme joins that theme
callers = collections.defaultdict(set)
for name, c in funcs.items():
    for g in c["calls"]:
        callers[g].add(name)
for _ in range(5):
    for name in sorted(wanted):
        if wanted[name] != "main_kit.gd":
            continue
        themes = {wanted.get(c, TOP) for c in callers[name]}
        themes.discard("main_kit.gd")
        if len(themes) == 1 and TOP not in themes:
            wanted[name] = themes.pop()

# order the layers: the order that leaves the fewest lines away from their theme
weight = collections.Counter()
for name, theme in wanted.items():
    for callee in funcs[name]["calls"]:
        if callee in wanted and wanted[callee] != theme:
            weight[(theme, wanted[callee])] += funcs[callee]["lines"]


def sink(order):
    level = {f: i for i, f in enumerate([STATE] + list(order) + [TOP])}
    home = {n: (wanted[n] if n in wanted else TOP) for n in funcs}
    changed = True
    while changed:
        changed = False
        for name, c in funcs.items():
            for callee in c["calls"]:
                if level[home[callee]] > level[home[name]]:
                    home[callee] = home[name]
                    changed = True
    moved = sum(funcs[n]["lines"] for n in wanted if home[n] != wanted[n])
    return moved, home


best = None
proxy = []
for order in itertools.permutations(THEMES):
    pos = {f: i for i, f in enumerate(order)}
    cost = sum(w for (a, b), w in weight.items() if pos[b] > pos[a])
    proxy.append((cost, order))
proxy.sort()
for cost, order in proxy[:200]:
    moved, home = sink(order)
    if best is None or moved < best[0]:
        best = (moved, order, home)
moved, ORDER, home = best
FILES = [STATE] + list(ORDER) + [TOP]
level = {f: i for i, f in enumerate(FILES)}
sunk = sorted(n for n in wanted if home[n] != wanted[n])
for name, c in funcs.items():
    for callee in c["calls"]:
        assert level[home[callee]] <= level[home[name]], (name, callee)
    assert home[name] == TOP or name in movable

parts = collections.OrderedDict((f, []) for f in FILES)
for c in chunks:
    if c["kind"] == "extends":
        continue
    parts[STATE if c["kind"] in ("const", "var") else home[c["name"]]].append(c)
# a layer left empty by the order is dropped from the chain
FILES = [f for f in FILES if parts[f] or f in (STATE, TOP)]

print(f"main.gd: {len(lines)} lines, {len(funcs)} functions, "
      f"{sum(1 for c in chunks if c['kind'] in ('const', 'var'))} members")
print(f"the tangled core: {len(core)} functions; movable: {len(movable)}; "
      f"lines away from their theme after the sink: {moved} ({len(sunk)} functions)")
for f in FILES:
    cs = parts[f]
    print(f"  {f:18} {sum(c['lines'] for c in cs):6} lines  "
          f"{sum(1 for c in cs if c['kind'] == 'func'):4} functions  "
          f"{sum(1 for c in cs if c['kind'] != 'func'):4} members")
by = collections.Counter((wanted[n], home[n]) for n in sunk)
for (a, b), n in sorted(by.items()):
    print(f"     sunk {n:3}: {a} -> {b}")

WHAT = dict(THEME_WHAT)
WHAT[STATE] = "what the controller remembers: every constant, variable and scene node"
WHAT[TOP] = "the scene's script: the engine's callbacks and the handlers that call one another"
NOW = "December 18, 2026"


def header(name: str, below: str | None) -> str:
    head = "extends Control" if below is None else f'extends "res://scripts/{below}"'
    chain = " <- ".join(FILES)
    out = (head + "\n\n"
           "# =============================================================================\n"
           f"# {name} — {WHAT[name]}\n"
           "# =============================================================================\n"
           f"# One layer of the main UI controller (CODE-6, {NOW}). The scene's script is\n"
           "# main.gd; it extends this chain, bottom to top:\n"
           f"#   {chain}\n"
           "# A layer may call its own functions and those of the layers BELOW it, never\n"
           "# one above: a parent script cannot see its child's functions, and Godot\n"
           "# refuses to parse the call. Every constant and variable lives in\n"
           "# main_state.gd, so each layer sees all of them. A test or tool reads the\n"
           "# whole chain through tests/_main_gd.py, never one file of it.\n"
           "# =============================================================================")
    if name == TOP:
        out += "\n" + OPENING
    return out


out = {}
below = None
for name in FILES:
    body = "\n".join(c["text"] for c in parts[name])
    out[name] = header(name, below) + "\n" + body + "\n"
    below = name

# nothing lost, nothing changed: every chunk is in exactly one file, whole, and
# the chunks in their original order are the original file
seen = 0
for name in FILES:
    for c in parts[name]:
        assert out[name].count(c["text"]) >= 1
        seen += 1
assert seen == len(chunks) - 1
order_of = {id(c): k for k, c in enumerate(chunks)}
rebuilt = [chunks[0]["text"], OPENING + "\n" + chunks[1]["text"]] + [c["text"] for c in chunks[2:]]
assert "\n".join(rebuilt) + "\n" == text, "the opening banner does not put back"

if APPLY:
    for name, body in out.items():
        data = body.replace("\n", "\r\n") if CRLF else body
        (SCRIPTS / name).write_bytes(data.encode("utf-8"))
    print("written:", ", ".join(FILES))
else:
    print("(plan only — nothing written)")
for flag in sys.argv:
    if flag.startswith("--map="):
        pathlib.Path(flag[6:]).write_text(json.dumps(
            {"files": FILES, "home": home, "wanted": wanted,
             "members": [c["name"] for c in chunks if c["kind"] in ("const", "var")],
             "sunk": sunk, "core": sorted(core)}, indent=1), encoding="utf-8")
