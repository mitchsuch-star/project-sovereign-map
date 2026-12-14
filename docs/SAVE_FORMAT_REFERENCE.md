# Save Format Reference

## Overview

This document defines the serialization format for all game objects in Project Sovereign.
A future save/load system should use this as the specification.

**Serialization validation:** All roundtrip tests pass (33 tests in `tests/test_serialization.py`).

## Version

- **Format version:** 3 (`save_manager.FORMAT_VERSION` — v3 since Map Slice 5's Europe cutover, July 1, 2026; pre-cutover v1/v2 saves fail with a clear versioned message, see the Version-3 migration paragraph near the end of this doc)
- **Save location (Aug 15, 2026 pre-build pass):** resolved once at import by `save_manager._resolve_save_dir()` — `INK_IRON_SAVE_DIR` env override wins everywhere → frozen (PyInstaller, `sys.frozen`) builds write `%APPDATA%\InkAndIron\saves` (`~/.ink_iron/saves` where APPDATA is absent) → dev default stays repo-relative `saves/`. Tests keep patching `backend.save_manager.SAVE_DIR` (the seam is unchanged); `ensure_save_dir` creates parents for the nested APPDATA path.
- **Last updated:** 2026-07-02 (Map Slice 9 header reconciliation; the example blocks below are LEGACY-shaped — 19-region world, `max_turns: 40`, 5-nation tables — kept as compact illustrations; a Europe-world save carries `"sovereign_map": "europe"`, 126 name-keyed regions, the 20-nation tables, `max_turns: 60`, and per-region `grid_position`/`is_coastal`)
- **Compatible with:** Memory and Pressure v2.4.3 substrate (nation-level `diplomatic_reliability`, `betrayal_history`, `next_episode_id`, `commitment_paradox_popup`, `anti_renewal_cooldown`, `oathbreaker_posture`, `call_to_arms_loyalty_bonds`) + Diplomacy Button Session A + Peace Deals WPS-A (`war_objectives`) + WPS-C (`alliance_origins`) + WB-A (`diplomatic_commitments`, `next_commitment_id`) + WB-C (`next_join_opportunity_id`, `war_entry_reroll_memory`, `pending_ally_entry_opportunities`) + Imperial Settlement Slices A1/A2/A3 (`next_war_instance_id`, `war_instances`, `archived_war_instances`, plus bargain `war_id`/`side_at_creation`/`side_leader_at_creation` snapshot fields and `participant_meta[nation].exited_turn`/`exit_path` elimination stamps) + Imperial Settlement Slice B1 + B2 (`war_contribution_scores` episode-scoped per-nation records with B2 emitter dedupe state `seen_occupation_event_ids`, `seen_support_event_ids`, `support_caps`) + pending Imperial Settlement Slice C/D fields documented below

> Slice A3 post-review fix `d5bcefc` extends merge rewrite and invariant coverage to nested event-log / ledger payload `war_id` fields in addition to bargains, pending dispatch events, and no-op-safe future Slice B/C containers.

## Top-Level Structure (WorldState)

```json
{

  "player_nation": "France",
  "current_turn": 1,
  "max_turns": 40,
  "gold": 800,
  "nation_gold": {"France": 800, "Britain": 1500, "Prussia": 800, "Austria": 600, "Saxony": 200},
  "manpower_pools": {
    "France": {"infantry": 80000, "cavalry": 15000, "artillery": 10000},
    "Britain": {"infantry": 50000, "cavalry": 8000, "artillery": 5000},
    "Prussia": {"infantry": 60000, "cavalry": 10000, "artillery": 5000},
    "Austria": {"infantry": 40000, "cavalry": 5000, "artillery": 3000},
    "Saxony": {"infantry": 20000, "cavalry": 3000, "artillery": 2000}
  },
  "game_over": false,
  "victory": null,
  "campaign_end": {"verdict_turn": 44, "fall_grace_turns": 5,
                   "captivity_grace_turns": 10, "title_turns": 12},
  "fall_clock": {"chains": {"turns": 3, "since": 31, "captor": "Britain", "captured_turn": 31, "paused": false}},
  "endings": [],
  "campaign_totals": {"battles_fought": 0, "battles_won": 0, "opening": {"provinces": 28}},
  "province_title": {"Franconia": {"kind": "conquest", "since": 12, "from": "Bavaria", "holder": "France", "house": "France"}},

  "max_actions_per_turn": 4,
  "actions_remaining": 4,
  "bonus_actions": 0,
  "admin_actions_remaining": 2,
  "max_admin_actions": 2,

  "nation_bankruptcy_turns": {"France": 0, "Britain": 0},
  "gold_spent_this_turn": {"France": 0, "Britain": 0, "Prussia": 0},
  "materiel_spent_this_turn": {"France": 137},

  "regions": { ... },
  "marshals": { ... },

  "authority_tracker": { ... },
  "vindication_tracker": { ... },
  "pending_objection": null,
  "pending_redemption": null,
  "pending_capture_choice": null,

  "mild_concerns_this_turn": [],
  "objection_popups_this_turn": [],

  "enemy_nations": ["Britain", "Prussia", "Austria", "Saxony"],
  "nation_actions": {"Britain": 4, "Prussia": 4},
  "diplomatic_states": {"Austria|Britain": "NON_AGGRESSION", "Austria|France": "PEACE", ...},
  "nation_relations": {"Austria|Britain": 0, "Austria|France": -20, ...},
  "diplomats": {"France": {"name": "Talleyrand", "nation": "France", "personality": "schemer", "skill": 10, "trust": 55, "biography": "..."}, ...},
  "diplomatic_points": 4,
  "max_diplomatic_points": 5,
  "nation_authority": {"Britain": 60, "Prussia": 60, "Austria": 60, "Saxony": 60},
  "war_scores": {},
  "battle_records": {},
  "decisive_battles": {},
  "armistice_cooldowns": {},
  "armistice_turns": {},
  "nation_dp": {},
  "previous_treaties": {},
  "turns_below_threshold": {},

  "pending_diplomatic_dialogue": null,
  "active_diplomatic_mission": null,
  "intel_grants": {},
  "talleyrand_state": "IDLE",
  "proposal_in_transit": null,
  "player_proposal_cooldowns": {},
  "active_treaties": {},

  "ai_proposal_cooldowns": {},
  // "diplomatic_queue" REMOVED — legacy items migrated to dialogue_manager on load
  "proactive_suggestion_cooldowns": {},
  "ai_stalemate_counters": {},
  "ai_proposal_metadata": {},
  "previous_war_scores": {},
  "relation_history": {},

  "talleyrand_defiance_cooldown": 0,
  "pending_talleyrand_sabotage": null,
  "talleyrand_override_history": [],
  "talleyrand_override_tally": {"good": 0, "bad": 0},
  "talleyrand_counsel_memory": {},

  "threat_level": 0,
  "threat_sources_this_turn": [],
  "active_coalition": null,
  "coalition_brewing": null,
  "coalition_cooldown": 0,
  "coalition_count": 0,
  "war_exhaustion": {},
  "we_dispatched_thresholds": {},
  "war_start_turns": {},

  "casus_belli": {},
  "ultimatum_global_cooldown": 0,
  "diplomatic_reliability": {"France": 0, "Britain": -10},
  "betrayal_history": {},
  "next_episode_id": 1,
  "diplomatic_history": [],
  "commitment_paradox_popup": null,
  "peace_ratification_log": [],
  "war_objectives": {},
  "alliance_origins": {},
  "diplomatic_commitments": {},
  "archived_diplomatic_commitments": [],
  "next_commitment_id": 1,
  "next_war_instance_id": 1,
  "war_instances": {},
  "archived_war_instances": [],
  "war_contribution_scores": {},
  "archived_war_contribution_scores": {},
  "reparations_cooldown": {},
  "anti_renewal_cooldown": {},
  "oathbreaker_posture": {},
  "call_to_arms_loyalty_bonds": {},
  // legacy alias: "alliance_paradox_popup" is accepted on load and migrated to "commitment_paradox_popup"

  "active_battles": {},
  "battle_history": [],

  "battles_this_turn": [],
  "command_history": [],

  "event_log": [],

  "notifications": [],
  "last_bankruptcy_notification_tier": 0,
  "eliminated_nations_notified": [],

  "coordination_tutorial_shown": false,
  "delegation_hint_shown": false,

  "nation_starting_regions": {
    "France": ["Paris", "Belgium", "Normandy", "Lyon", "Brittany", "Bordeaux", "Marseille", "Milan"],
    "Britain": ["Netherlands", "Waterloo", "Hanover"],
    "Prussia": ["Berlin", "Rhineland"],
    "Austria": ["Vienna", "Bavaria", "Bohemia", "Tyrol"],
    "Saxony": ["Saxony", "Dresden"]
  },

  "last_morning_dispatch": {},

  "intel": {
    "Paris": { ... },
    "Belgium": { ... }
  }
}
```

### WorldState Fields

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| ~~`format_version`~~ | — | — | **REMOVED (Aug 2026 health-check audit).** The world payload's `"format_version"` string was dead — read by nothing. The REAL version is the integer `metadata.format_version` written by `save_manager.py` (`FORMAT_VERSION = 3`); the load gate refuses both older AND newer values. |
| `player_nation` | string | "France" | Nation controlled by player |
| `sovereign_map` | string | "legacy" | Which map the world was built on: "legacy" (19-region fixture) or "europe" (126-province game map). `from_dict` rebuilds the matching region set + roster (Map Slice 4/5). |
| `campaign_seed` | string | "historical" | **AI-0b (`AI_INTENT_SPEC.md` §3.8, D7):** the campaign's serialized variance seed. `from_dict` restores the stored value EXACTLY — never a fresh or env-derived one (§5 pin 14c); a pre-seed save reads "historical". "historical" (or unset `SOVEREIGN_SEED`) reproduces today's boot byte-for-byte; any other string resolves the scenario's authored variance bands deterministically. Also mirrored into save METADATA for slot display. |
| `scenario_name` | string | "" | **POSITION 7:** display-only identity of the authored scenario this world booted from (`""` = bare/default world). Stamped via `from_dict` from the scenario JSON's `scenario_name`; the client's School of War overlay arms on `"tutorial"`. NO mechanic may ever branch on it. |
| `start_date` | string | "" | **HC-0 "The Calendar":** display-only anchor date (`"YYYY-MM-DD"`) from the scenario JSON's top-level `start_date` (`""` = no anchor — the legacy world keeps plain "Turn N"). One turn = half a month; the derived label (`get_calendar_label()`, e.g. "Late September 1805") is NEVER stored. Also mirrored into save METADATA as `calendar_label` for slot display. NO mechanic may read it before the HC-6 seasons gate. |
| `campaign_end` | dict | {} | **GE-1 (`GAME_END_SPEC.md` R7, landed September 25, 2026):** the scenario's authored `campaign_end` block, copied through `from_dict` (the scenario key and the save key are one). Its PRESENCE arms the endings — the derived flag `WorldState.endings_armed` / `game_end.endings_armed` (never `sandbox_mode`). `{}` = unarmed: the bare flag world, the tutorial, the legacy map. Keys read by this build: `verdict_turn`, `fall_grace_turns`, `captivity_grace_turns`, `title_turns`. **A pre-GE-1 save carries none**; `save_manager.load_game` backfills the authored block for a known scenario (`_BACKFILL_SCENARIOS` — read from the scenario file, never a copy of the numbers). |
| `fall_clock` | dict | {} | **GE-1 R1:** the PLAYER's fall clocks, keyed by arm — `soil_or_sword` `{turns, since, realm, sword, paused}` and `chains` `{turns, since, captor, captured_turn, paused}`. ONE writer, `fall.tick_fall_clocks`, once per end turn after `advance_turn`. An arm whose predicate lifts is dropped (its clock resets); the chains arm PAUSES (`paused: true`) while France is not at war with the captor and resets on release or a fresh capture (an entry whose `captor` or `captured_turn` differs from the live captivity starts over — review round; a pre-review entry without `captured_turn` adopts the live one); the soil arm PAUSES while France's only quarrels stand in a truce (review round) and resets at a peace with everyone. Verification round: the `chains` entry also counts `paused_turns` — the ticks a truce held the clock — so the cause line names "N of them at war with his captor" only when the pauses account for the rest of his captivity (a clock that merely STARTED late, on a pre-GE-1 save loaded with the Emperor already a prisoner, never paused). Sparse and never nation-keyed (only the player's Fall ends the game — GR5 lives in the predicate, `fall.get_fall_state(world, nation)`). |
| `endings` | list | [] | **GE-1 R7:** every ending stamped, in order — `{kind, cause, register, title, cause_line, turn, calendar_label, terminal, nation, detail, summary}` (+ `final_save`, the Final save's path — stamped BEFORE the write, so the Final file names itself, cleared on a failed write; + `closed`, set once by `game_end.close_campaign` when a terminal record's summary is rebuilt on the finished field — review round). `detail` gains `held` (the provinces still held, the realm arm) and `captured_turn` / `held_turns` (the chains arm — how long he was held, which a truce makes longer than the clock). ONE writer, `game_end.record_ending`; each cause is stamped once. Causes: `soil_or_sword` / `chains` / `eagle_falls` (terminal — they set `game_over`), `humbled_peace` and `verdict` (marked — never `game_over`). `summary` is `build_campaign_summary` AT THE MOMENT (the Verdict's inputs are never stored beyond the stamped result, R2), carrying the `epilogue` (the exile story) for a Fall or a Humbled Peace. The spec's `ending` is PLURAL here because §7.10 requires a Humbled Peace and a Verdict to stand together. |
| `campaign_totals` | dict | {} | **GE-1 R4:** the display-only accumulator (GR6 — no mechanic reads it), written at the moment each thing happens because nothing the engine keeps is durable (the event log rolls at 500, the war ledgers pop at peace): `battles_fought/won/lost/drawn`, `men_lost/inflicted`, `battles_in_person`, `greatest_victory`/`worst_defeat` `{name, turn, region, enemy, inflicted, suffered, side}`, `provinces_taken/lost`, `lost_to`/`taken_from` `{nation: n}`, `provinces_ceded`/`provinces_gained_by_treaty`, `enemy_marshals_taken`/`own_marshals_taken`, `marshals_fallen`/`enemy_corps_destroyed`, `coalitions_faced` + `coalition_names` (last 12), `peaces_signed` + `treaties` (last 12 `{turn, with, source, war_ending, ceded, gained, vassal_of}`), and `opening` `{turn, provinces, satellites}` seeded at boot by `from_scenario`. Review round: `lost_regions` (the DISTINCT provinces lost, for the epilogue's count) and `record_since_turn` — set only when a pre-GE-1 save is armed at load (`game_end.backfill_record`, which also seeds `opening` there), carried on the summary so the end screen says where the record begins. Verification round: `lost_region_to` `{region: court}` — the court that took each lost province LAST, so the epilogue ranks the courts in the same unit as the count; and `lost_regions_partial` — set when a save written before the distinct list existed (975f1f13) had already lost provinces, so the epilogue counts the LOSSES, the unit that record kept. Player-scoped. |
| `province_title` | dict | {} | **GE-1 / ENDGAME_PLAN §2.2 (the Congress's substrate):** `{region: {kind, since, from, holder, house[, carve]}}` — `kind` `conquest` (written at `capture_region` and the auto-charge bypass; titled after `title_turns` quiet turns) or `treaty` (written at the three ratify seams and an ultimatum yield; titled at once). A province returning to its own homeland court is POPPED (homeland is title by construction). A record whose holder no longer holds the province is dropped by the per-turn pass `game_end.reconcile_province_titles`, which also restarts a conquest's quiet clock when a hostile army stands on it or its former owner is at war with its holder. Review round: a record whose province passes to another court INSIDE the holder's bloc is re-homed (`holder` rewritten, kind and clock kept); every entry into WAR turns a `treaty` record between the two sides into a `conquest` record from that turn (`game_end.break_signed_titles`); a pre-GE-1 save armed at load gets a `conquest` record, `since` = the loaded turn, for every province held off its holder's homeland. Region-keyed, so DEF-14's rename walk migrates it. Written for every nation (GR5). Verification round (supersedes the review round's `carve_broken`, retired): `house` is the court the title BELONGS to — the SIGNATORY of a treaty, the conquering bloc's leader for a conquest (a legacy record is stamped by the per-turn pass). A hand-off follows it (the record is re-homed to any holder of the same house — a grant, and the lord's reclaim from a rebel), and a signature is broken only by the two courts that signed it (`from` and `house`): a renewed war between them, or a treaty repudiated without war (`diplomacy.break_treaty`, the paradox choice) — never a satellite's own war, and never the settlement's ARMISTICE→WAR→VASSAL bookkeeping hop. GE-3 review #12 (display only): a record a renewed war breaks carries `reopened_by` (the ceder) and `reopened_turn`, so the Congress's hold names the war that reopened a cession. A Tilsit carve writes a `treaty` record with `carve: true` for each CARVED province (`game_end.record_carve_titles`, from `formations.apply_create_client_clause`), so it reconciles, re-homes, breaks and outlives the client's release like any signed cession. **SR-1a (Score Mandate Chunk 1, Sept 26 2026):** a `treaty` record may carry `retained: true` — a status-quo retention written at the ONE state setter on a SIGNED war-ending peace (`game_end.title_status_quo_retentions`; `house` = the signatory's lord): it counts and breaks like any signature but is NEVER reconciled (`reconciled_regions` skips it). Old saves need no migration (the key absent = an ordinary treaty record). |
| `congress` | dict \| null | null | **GE-3 "The Congress of Paris" (`ENDGAME_PLAN.md` §2; `backend/game_logic/congress.py`) — the ONE new field.** `null` until a great power signs a war-ending treaty with the player or the Congress is first summoned. Keys: `status` (`sitting` / `dissolved` / `concluded` / `ended` — a Fall closed it while it sat, `ended_turn`), `number` (the Congresses summoned), `summoned_turn`, `ends_turn`, `answers` (`{court: {stance, by, reason, score, refusing_since}}` — the last tick's answers; the table itself is always re-derived live), `strip` (`[{turn, day, held, titled, stances}]` — one per end turn of the sitting), the hold's latches `lost` (titled provinces taken by force), `declared` (courts France declared on), `joined` (`{court: ally}` — an ally's offensive war France entered during the sitting; it breaks the hold as a declaration does), `rebellions` (satellites that broke free or defected) + `defections` (`{satellite: the court it defected to}`), `withdrawn` (`{court: reason}` — a recognizer that withdrew this sitting), `sweeteners` (`{court: gold}` paid at the table), `shut_out_broken` (the ports fell short at an end turn — SHUT OUT is spent for this Congress), `subsidized`/`paid_this_turn` (London's purse), `warned` + `warned_turn` (`{court: turn}` — the War of the Congress fore-warning; the war comes at least one end turn after it), `signed_at_table` (`{court: turn}` — a recognition at the table, latched for the sitting), `sued` (`{court: turn}` — the sue envoy's cadence), `league_at_summons` (the `id` of the coalition standing at the summons — PC-F80, S13e part 3: a league formed SINCE the summons guards the proclamation), `petition_owed`, `signed` (`{court: {turn, broken, kind}}` — the TREATY RECOGNITION: a war-ending peace the player ratified with a great power WHILE the Congress sits (`kind: "table"`), or one in which the court ceded provinces to the player's bloc (`kind: "beaten"`), recognizes the order until a new war between them or the EMPEROR's own capture from its bloc or of its covets breaks it; written at `game_end.note_ratification` (GE-3 review #0: any other peace feeds the formula), and after a dissolution `dissolved_turn`, `dissolve_reason`, `dissolve_key`, `refusers` (the REFUSERS only — they bear the grudge), `sued_at_the_end` (courts still suing at the eighth turn, named apart), `expectation_raised`; after the Imperial Peace `concluded_turn`, `route`. Province names inside are migrated by DEF-14's rename walk. A pre-GE-3 save loads `null`. |
| `doctrines` | dict | {} | **SR-7d "The Doctrines" (`DOCTRINES_SPEC.md` §9; `backend/game_logic/doctrines.py`) — the ONE new field.** `{"courts": {court: {name, says, strength, flaw, cured_by[, shared_on_purpose]}}, "poor_country": [...]}` — the scenario's per-court table (its `doctrines` + top-level `poor_country` keys) and the save's one field, read by ONE shape function (`doctrines.store_from_data`). Whether a flaw is cured, stripped country and each marshal's standing term are all DERIVED (the laws in force + the court's Staff; `region.war_damage`; `Marshal._doctrine_terms`). Empty on the legacy world, the tutorial and a created client. **Backfill:** a pre-doctrine save of the 1805 campaign is armed at load (`save_manager._backfill_doctrines`, 1805-only); a save already carrying a store is never overwritten. |
| `reforms` | dict | {} | **SR-5r "The Laws" (`REFORMS_SPEC.md` §10; `backend/game_logic/reforms.py`) — the ONE new field.** `{court: [law row]}` — each court's authored deck, copied from the scenario's `reforms` block at `from_scenario` (one shape for scenario and save: `from_dict` reads both), in deck order (the AI's order, §7). Each row: `id`, `name`, `date`, `currency` (`gold`/`authority`), `price`, `upkeep` (gold a turn), `effects` (1–2 clauses from §4's closed set — `{type, value, …}`), `says`, and the in-force state ON the row: `enacted_turn` (present while the law is in force) and `lapsed_turn` (present after a LAPSE until the law is restored or re-enacted — the R8 Arrears clock; a REPEAL never writes it). Effects are DERIVED at their seams from this store and never written anywhere else (the Staff's +1 is read at `calculate_max_actions` and at the AI restore, never into `bonus_actions`). Empty on a world whose scenario authors none (the legacy world, the tutorial). **Backfill:** a pre-reform save of the 1805 campaign (`scenario_name` "The Third Coalition, 1805") is armed at load with the decks its scenario now authors, nothing in force (`save_manager._backfill_reforms`); a tutorial or modded save receives no deck; a save already carrying a store is never overwritten. A created client (NA-6c) gets no deck. **S14k G3 (October 28, 2026):** the store may carry the Porte's deck (the New Order) and a row may carry the authored `under_threat` flag (read by the AI rung only). A save that carries a store keeps it as written — a pre-S14k save gains no Porte's deck (the never-overwrite rule); the no-store backfill reads `world_state.reform_deck_stands`, the boot's own seam. **T4-3 (November 10, 2026):** the store may carry the five minor courts' one-row PROMOTION decks (the crowns of 1806) and a row may carry the authored `requires_design` (its grounds) and a `rank` clause; a court's rank is DERIVED from the row's `enacted_turn` at every read (`WorldState.get_power_tier` → `reforms.rank_of_laws`) — NO rank field exists anywhere, and a grounds lapse writes `lapsed_turn` exactly as a treasury lapse does. A pre-T4-3 save keeps its store as written (the never-overwrite rule): it gains no crown. **Row OC (OC-1, GRD-15, November 18, 2026):** a row may carry `used_from` (int) — the first turn its court gave an order one of the row's order-effects serves (a drill completed with room for morale for `drill_morale`; a recruit of the effect's arm, or any arm for `"all"`, for `recruit_price`; the same where the law's morale would apply — no training ground, no Moore's floor — for `recruit_morale`), written by `reforms.note_law_used` from the shared executor for AI courts only and only with the seam `reforms.a_law_buys_what_is_used` up; read by `reforms.law_is_used`, the law rung's demand. Never authored (the validator refuses it in a scenario, as it refuses `enacted_turn`); it outlives a repeal or a lapse (the court's use is history); a save from before row OC carries none and reads "not yet used". |
| `imperial_designs` | dict | {} | **VP-1 "The Emperor's Designs" (`VP1_DESIGNS_SPEC.md` §3; `backend/game_logic/imperial_designs.py`) — the ONE new field (S14b part 1, October 22, 2026).** `{"block": <the scenario's authored `imperial_designs` key>, "state": {"road", "proclaimed_turn", "prologue_turn", "fulfilled": {design: turn}, "rewarded": [design], "hold": {design: int}, "terms": {court: {manner, turn, broken, allied_turn[, broken_turn]}}, "britain_signed": {turn, members, lifted, homeland_whole, qualified}, "acts": {}}}` — one shape for the scenario key and the save (`imperial_designs.store_from_data`); `{}` = unarmed (every reader answers None / False / 0). A pre-VP-1 1805 save is armed with the scenario's block on load (`save_manager._backfill_imperial_designs`, the `_backfill_reforms` idiom; a carried store is never overwritten). Transient, never serialized: `RatifyTreatyContext._held_cessions` (VP1-X1, one ratification's held cessions). |
| `moments` | dict | {} | **S14c "Events and Historical Moments" (`EVENTS_SPEC.md` §3.5; `backend/game_logic/moments.py`) — part 1, October 22, 2026.** `{"block": <the scenario's authored `moments` key, each window's `turn` resolved to an int at boot>, "state": {moment_id: {"status": fired|answered|lapsed|passed, "turn": int, "answer"?: accept|decline, "answered_turn"? | "lapsed_turn"?, "reason"?: premise|forsworn|crowded|verdict|before_save}}}` — pending is the absence of a row (the latch lives here, never in the 500-row log); one shape for the scenario key and the save (`moments.store_from_data`); `{}` = unarmed (the bare flag world, the tutorial, the legacy rollback; the shipped 1805 boot is armed from S14c part 2). A pre-S14c 1805 save is armed with the scenario's block on load, resolved with its own `campaign_seed`; a window closed by the save turn is written `passed(before_save)` (`save_manager._backfill_moments`, `moments.backfill_store`; a carried store is never overwritten). The `to_dict` key shares the designs' line (S14C-X16). **Part 4 (S14C-X24):** `"due"?: {moment_id: int}` — the first morning a deferred letter was due (absent until one is; `moments.store_from_data` carries it from a save); a letter once due arrives or is crowded out on screen. **RE-1 "Affairs of State" (October 31, 2026; `RECURRING_EVENTS_SPEC.md` §5, §9, §11; `backend/game_logic/affairs.py`):** `block.affairs` is the authored recurring deck (copied with the block; **the shipped 1805 scenario authors it from RE-3, November 1, 2026 — the live boot is armed**; the tutorials and the bare flag world carry none); the `state` gains OCCURRENCE rows keyed `"<template>#<n>"`, frozen at delivery — `{id, status: fired|answered|lapsed|withdrawn|passed, turn, lord, bind: {host? | region? + sovereign? | law?}, tier, form?, answer?, answered_turn? | lapsed_turn? | withdrawn_turn? (+ set_aside_for), reason?, receipt? (≤ 120), echo? (≤ 160)}` (ints and short strings; the receipt and the echo are the copy the Correspondence re-reads — never the 500-row log); **RE-H (November 1, 2026, the Haiti letter):** `last_fate?` (home | caught), `last_sailed?` and `last_ships?` (the fleet record's last squadron at delivery, frozen — the chapter and the board line read the row), `home_by?` (the squadron's expected return, written at the Accept — `{date}` in the reaction copy), `outcome?` / `outcome_turn?` / `outcome_line?` (≤ 160 — the squadron's fate, written by `affairs.settle_squadrons` on the morning it returns; the fate's SITUATION line reads `outcome_turn == turn`); `remark_by?` (≤ 40 — RE-R, `RECURRING_EVENTS_SPEC.md` §12c: the marshal whose remark stands as the Host's Decline's `echo`, written at the answer; absent when no corps stood on the host's soil); `until?` (RE-6, November 2, 2026, `RECURRING_EVENTS_SPEC.md` §16 "RE-6": the first morning an offer's decree is no longer in force — the answered row of an `offer` whose Accept carried the `edict` op, written by `_stamp_receipt`; `{until}` in the reaction copy; the Correspondence's "in force until …"); and the RUNTIME key `"affairs"?: {streaks: {"<template>|<subject>": int}, masks: {template: int (a 12-bit latch)}, due: {key: int (busy mornings waited)}, set_aside: {count, turn}, watched: {template: turn}, morning: turn, not_before?: turn, edicts?: {"<lord>|<template>": until_turn}, decreed?: {"<lord>|<template>": count}, edict_gold?: {lord: gold}, edict_authority?: {lord: int}}` — **RE-6: `edicts` is THE store of the Edicts** (`affairs.grant_edict` the one writer, for the letter's Accept and the courts' `decree_edict` verb alike): a decree is in force while `until > current_turn` and rests until `until + rest`; expiry is derived from the turn, never ticked; `reforms.effect_terms` reads the edicts in force as its second source, so every law seam applies them; `decreed` and `edict_gold` are the measure's tallies (AU-3a: `edict_authority` the authority the Decree spent, apart from the gold) (the per-turn spend tally is cleared every advance) (`moments._clean_runtime` — ints and {str: int} maps only; written on an armed world alone). A pre-RE save whose scenario NOW authors the deck gains it on load with `not_before` = the save turn + 3 (`save_manager._backfill_affairs`, `moments.backfill_affairs`; a store carrying the deck is never overwritten). The `moment` log row gains `register: "affair"`, `occurrence` and the phases `withdrawn` / `outcome`; a moment's rows are byte-identical. **DY-2 "The Questions of Europe" (Tier 5, session B, November 10, 2026; `DYNAMISM_SPEC.md` §4 and §4a; `backend/game_logic/questions.py`):** the RUNTIME key `"questions"?: {block: [the scenario's authored `questions` entries — id, title, voice, provinces, claimants], latch: {question_id: {nation, turn}}, turned: {question_id: house}, ruled: {question_id: {holder, turn}}}` — the latch is the Questions' one durable mark (written at the capture chokepoint and its auto-charge mirror, cleared by a Congress's ruling); carried whole by `questions.install` on load (a scenario's top-level `questions` key becomes the block at boot; a save's `moments.questions` is the store), written only where the scenario authors a table (the bare flag world's `moments` stays `{}`); a pre-Tier-5 1805 save gains the block on load with an empty latch (`save_manager._backfill_questions`), and `_backfill_moments` now reads the deck (`block`), not the store's truthiness, so a store carrying Questions alone is still backfilled. **DY-6 (November 10, 2026):** a third sibling key, `crowns` — `{"princes": [...], "legitimists": [...], "until": "beaten"}`, the scenario's `crowns` block normalised (`crowns.install` on `from_dict`; `save_manager._backfill_crowns` for a pre-Tier-8 save; carried across `_backfill_moments`' rebuild with `questions` and `awakening`); absent where the scenario authors none. **Row FUN, Session FUN-3 "goals" (November 27, 2026; `SYSTEMS_REFERENCE.md` §242; `backend/game_logic/goal_ladder.py`):** a fourth sibling key, `goals` — `{"block": <the scenario's authored `goals` key: owner, ladder>, "state": {"met": {goal_id: {"turn": int, "paid": str (≤ 80 — what was paid, in words; "" when nothing), "where": "reply" | "night" | "load"}}, "passed": {goal_id: turn (closed unpaid — another goal made it needless)}, "base": {marshal: int (his lost battles at the boot — a `beat` goal counts from it)}}}` (`goal_ladder.install` on `from_dict`: a scenario's top-level `goals` block becomes the block, a save's `moments.goals` is carried whole; written only where the scenario authors a ladder — the bare flag world's `moments` stays `{}`); a pre-FUN-3 1805 save gains the block on load with every goal already met stamped `"where": "load"` and nothing paid (`save_manager._backfill_goals`); carried across `_backfill_moments`' rebuild with its three siblings. A save keeps the ladder it was saved with — a later change to the scenario's `goals` (a reward, a goal added) reaches new campaigns only, as with the other stores. **Row FUN, Session FUN-B1 "the field fights" (November 28, 2026; `SYSTEMS_REFERENCE.md` §243; `backend/game_logic/battle_field.py`):** a fifth sibling key, `battlefield` (`moments.battlefield`) — `{"block": {"hours": int, "block_men": int}}`, the scenario's `battlefield` block with each figure held inside its bounds (`battle_field.install` on `from_dict`; `save_manager._backfill_battlefield` for a save from before it; carried across `_backfill_moments`' rebuild with its four siblings); absent where the scenario authors none. It holds the field's two rules and nothing of any battle: a battle's hour-by-hour record rides that reply's `battle_diorama` and is never saved. **Row FUN, Session FUN-4 "the turn diet" (December 8, 2026; `SYSTEMS_REFERENCE.md` §249):** two more sibling keys. `turn_marks` (`moments.turn_marks`, `backend/game_logic/turn_marks.py`) — `{"turn": int (the turn the marks were written for: they show while it is the current turn), "marks": [{"kind": battle\|lost\|gained\|allies\|turned, "region": str, "line": str (≤ 220), "tone": good\|bad\|warn\|info, "open": report\|province\|court, "nation"?: str (a court turned against France), "lines"?: [str] (a battle's report, ≤ 6 lines of ≤ 220)}, … ≤ 16]}` — written at End Turn by `turn_marks.stamp` from the report's own rows, cleared by a turn that told nothing (`turn_marks.install` on `from_dict`, carried whole; absent until a turn tells something); an envoy's mark is read from the letters held on every reply and never saved. `wake` (`moments.wake`, `backend/game_logic/wake.py`) — `{"awake": {system: turn}}`, the systems that have touched France and the turn each woke (navy, leagues, designs, laws, marshalate, affairs, awakening — ints only); written at a scenario's boot by `wake.arm` (a system already touching France is awake from the boot, with no line) and latched at End Turn by `wake.tick`; `wake.install` carries it whole. No store = every system shows: the bare flag world, the tutorials, and every save from before FUN-4 (it has all been seen — no backfill). The client's "Show every system from the first turn" switch is a client setting, never saved in the game. |
| `first_opens` | dict | {} | **S14d "The Table Lesson" (`TABLE_LESSON_SPEC.md` §3; `backend/game_logic/first_open.py`) — part 1, October 23, 2026.** `{screen_id: turn}` — the action screens whose first-open line has been acknowledged (`POST /first_open`), stamped with the turn it was first shown; the line rides every payload of that turn and never after. Ids are `first_open.SCREENS` (`cabinet`, `designs`, `formables`, `settlement`, `separate_peace`, `laws`, `admiralty_camp`, `moment_letter`, `affair_letter`, `correspondence`, and — row BA's session BA-4, November 16, 2026 — `battle_day`, the day of battle's own line, carried on an open day's block and acknowledged when the table shows it; and — row IC, November 19, 2026 — `desk`, the line that names the card's three lines THE PEACE / THE WAR / TO DECIDE, carried on the reply's `desk` block while a row stands and acknowledged when the log prints it; and — row IC's Session 2, November 20, 2026 — `task`, the line that says what a task is, carried on `GET /task_presets` the first time "Give him a task…" is pressed and acknowledged when the log prints it); values coerced to int on load, a bad value dropped. Display-only: no mechanic reads it (the census in `tests/test_first_open.py`). A pre-S14d save loads `{}` and shows each line once more. The Danube lesson pre-sets `cabinet` and `laws` (its cards open them); the Table lesson pre-sets none. |
| `last_battle_turn_by_nation` | dict | {} | **S14E-35 (Pre-Deploy S14f part 2, October 25, 2026).** `{nation: turn}` — the turn each court last fought, written ONLY by `WorldState.stamp_battle_turn` at the post-combat stamp sites in `combat_executor.py` (both sides of a battle, every arrived reinforcement); keeps the latest. Read by `coalition.last_battle_turn_of` (the armed peace's quiet-turns clock) as the max of this store and the standing marshals' own `last_battle_turn`, so a stand-down, a destroyed lone corps or a strength of 0 no longer erases the court's battle history. Values coerced to int on load, a bad value dropped. A pre-S14E-35 save loads `{}` and reads the marshals' stamps alone, as before. |
| `battle_days` | dict | *(absent)* | **Row BA, session BA-3 "the day's points" (November 15, 2026; `BATTLE_DIORAMA_SPEC.md` §15.14–§15.15; `backend/game_logic/battle_day.py`).** The days of battle still open: `{"days": {<enemy lead's name>: day}, "barred": {<enemy lead>: <our lead>}}`. A `day` is `{enemy, lead, field, our_ground, his_ground, side ("attack"/"defence"), ours, theirs (points left, ints), ours_of, theirs_of (what each purse held when the day opened), awaits ("ours"/"theirs"), silences, words, turn, offered, read {ahead, our_loss, his_loss, guard_thrown_back?}, told [{who, kind, line}] (the last 8), pending? {kind, price, marshal, by, order} (`by`: "objection" or "question" — what parked the word; `order`: the objected order as `[action, target]`; both from BA-3's review of November 16, 2026 — a day saved without them reads as before), strikes_ours?, strikes_theirs?}`. **Row BA, session BA-4 (November 16, 2026; `SYSTEMS_REFERENCE.md` §222):** a day opened since BA-4 also keeps `name` (the BATTLE's name — the opening clash's; a later clash is told "<name> — the second clash"), `opened_at` (the province the day opened on; `field` follows the last clash), `clashes` (int) and `toll {ours, his}` (what its clashes have cost each side). They are written at the day's OPENING clash or never: a day that a save made before BA-4 carries open has none of them and gains none, so its close tells no count it did not keep (`tests/test_ba4_the_roads_and_the_fog.py::TestASaveMadeBeforeTheSession`, on the fixture `tests/fixtures/playtest_saves/fixture_ba3_open_day_aeae6967.json`). **Row BA, session BA-5 (November 17, 2026; `SYSTEMS_REFERENCE.md` §223):** an open day may also keep `said` (the words said so far, `[[who, kind], …]` — the close reads the day's shape from them), `his_men` (int: his lead's men as the last clash's table counted them; the figure the day's cards say where the map's own sighting of him is only a band — our guns' toll takes it down, nothing takes it up) and `clash_line` (a clash's own line, until it is told). Each is written only with its seam up (`battle_telling.the_close_names_what_told`, `a_word_says_what_it_does`, `the_day_tells_its_clashes`); a day saved before BA-5 has none of them, gains `his_men` at its next clash, and reads as before. `first_shown_at` (a short list: the day as it stood — its words, silences, purses, clashes and whose word it awaited — when the client said it had drawn the first day's line, `battle_day.the_days_line_was_shown`) marks the table that showed that line, so that a later table of the day does not say it again; absent on a day whose table never showed it. `decided_for`, `decided_by` and `verdict_told` are written on the day as its deciding clash closes it and are never in a save. The closing line itself (`close`) rides the closing block and the campaign log, never the save — a closed day is not kept. `barred` lives only between a night and the dawn after it (since BA-4, only for a day that was still alive when its night began — BA3-X13). **Written ONLY when it holds something** (`**({...} if self.battle_days else {})` on `to_dict`'s line): a save with no day open carries no such key and is byte for byte what it was before BA-3; an old save (and a malformed value) reads `{}`. Deep-copied both ways. A day exists only in a campaign the game server holds, so a harness world never writes the key. Pinned by `tests/test_ba3_the_rounds.py::TestTheStoreIsSavedOnlyWhenItHoldsSomething` and `tests/test_serialization_enforcement.py` (its populated world carries a day). |
| `marshal_ledger` | dict | *(absent)* | **Row MC "Mon Cousin" (November 17, 2026; `MARSHALATE_SPEC.md` §2.2; `backend/game_logic/precedence.py`).** The book of incidents between marshals: `{"A|B": {incidents, won, lost, waiting?}}`, the key the two names sorted. An incident is `{turn, kind, place, a, b, a_to_b, b_to_a[, note, note_a, note_b]}` (`a`/`b` the sorted names; `a_to_b` what A's view of B moved by; a founding `seed` keeps each direction's own cause in `note_a` / `note_b`); a pair keeps `BOOK_KEEP` 4, the founding one never dropped. `won` counts shared real victories (brothers in arms), `lost` a friend's forgiven defeat; `waiting` holds a scenario cause naming a marshal still in the pool, handed to him at his commission. Written by `precedence.note` / `record` / `seed_the_book`. **Written ONLY when it holds something** (`**({...} if self.marshal_ledger else {})` on `to_dict`'s line): a campaign that never wrote one saves byte for byte as before; an old save (and a malformed value) reads `{}`. Deep-copied both ways. |
| `marshal_accounts` | list of dict | *(absent)* | **Row MC.** The accounts waiting on the Emperor after a joint defeat of the player's corps (`precedence._queue_account`): `[{lead, others [names], place, turn[, named]}]`; offered through the marshal-petition channel, let lie after `ACCOUNT_SHOWS_FOR` 3 turns unseen, dropped when answered or when the lead is gone. **Written ONLY when non-empty**; an old save (and a malformed value) reads `[]`. Deep-copied both ways. |
| `armies` | dict | *(absent)* | **Row IC, directives (November 19, 2026; `backend/game_logic/armies.py`; `SYSTEMS_REFERENCE.md` §230.2).** `{name: {"members": [marshal key, …], "formed_turn": int}}` — the player's NAMED armies, written only by the free action `army` (form · add · remove · disband — `directive_executor._execute_army`). A name contains "army" or "armée" and is no marshal's, nation's or province's whole name; a marshal stands in one army at most. Pruned of the fallen, the captured and the dismissed (`armies.prune`: `destroy_marshal`, `stand_down_marshal`, a capture, the turn's start); an army left with nobody is dissolved and said so. **Written only when non-empty** — a save with no army formed is byte-identical to one from before row IC; `from_dict` reads `.get("armies")`, keeps only rows whose members are lists of strings, and an old save loads `{}`. No mechanic reads it beyond the address of a typed line ("Army of Italy, hold") and the client's chips; it moves no number. A court keeps none. **Row IC, Session 3b (November 21–22, 2026; `SYSTEMS_REFERENCE.md` §234.1):** a row may carry `"commander": marshal key` — the man NAMED to command the army ("Massena commands the Army of Italy"; the free verb `command` of the action `army`), the one set on his own when the army is given a task. Written only when one is named (an army with none saves the two keys it always did); `from_dict` keeps it; `armies.commander` reads it only while he is still one of the army's men. |
| `war_goals` | dict | *(absent)* | **Row IC, directives (November 19, 2026; `backend/game_logic/war_goals.py`; `SYSTEMS_REFERENCE.md` §230.3).** `{court: {"kind": "place" | "army", "target": province or marshal key, "turn": int}}` — the goal the player names for a war ("the war goal is Vienna", "make Mack the war goal"), written only by the free action `set_war_goal` (`directive_executor._execute_set_war_goal`). One goal a WAR: a new goal for any court of the same war replaces it. Dropped when that war ends (`war_goals.prune`, the turn's start); a goal taken stays, said "(taken)" / "(destroyed)", until the war ends or the player clears it. NOT the war's purpose (`war_objectives`, the terms fought for at the peace table) — the two never share a key. **Written only when non-empty**; an old save loads `{}`. Display and the desk's offer only: it moves no number. |
| `war_plans` | dict | *(absent)* | **Row IC, Session 4 (IC-14; `backend/game_logic/war_plans.py`; `SYSTEMS_REFERENCE.md` §235).** `{"sets": [...], "holders": {holder: {plan, step, since, live_turns, favour, courts, enrolled, compromised, done, torn, learnt}}}` — the scenario's written plan sets and each holder's plan as it stands. Saved ONLY beside a holder's plan (`war_plans.to_save`): the written sets are the scenario's content and every load reads them back from the world's own scenario (`war_plans.from_saved`) — so a save carries no key until a court at war with France has drawn its plan (the plans ship UP since November 23, 2026: a save made in the boot war carries one); a scenario that cannot be read back (a mod's) keeps its sets in the save. |
| `learned` | dict | *(absent)* | **Row IC, Session 4 (IC-15's store; `backend/game_logic/learned.py`).** `{"marshals": {name: {court, orders, turn, how, where}}, "courts": {court: {favour, turn, how}}}` — what France has learned of the enemy's plans (the spy, captured orders), each with the turn it was learned. Saved only when held; never written while the plans are off. |
| `gazette_issues` | list | [] | **HC-G "Le Moniteur":** the Gazette's back-issue archive — issues COMPOSED fog-honest at publish time and stored (cap 20, oldest evicted; never recomposed from the 500-capped event log — the IGR-B trap). Each issue: `{number, turn, dateline, masthead, special, special_reason, special_key, lead, war[], courts[], army[], bourse}` — `special_key` (WO slice 12 / WO-44, Sept 1, 2026) identifies the EVENT the special was about so the next tick's same tail-stamped event is not a second edition; older issues lack it and dedupe against nothing. Display-only (GR6); dormant (stays `[]`) without a calendar anchor. |
| `current_turn` | int | 1 | Current turn number |
| `max_turns` | int | 40 | Maximum turns before game ends |
| `gold` | int | 800 | Player's treasury (backward compat, reads from nation_gold) |
| `nation_gold` | dict | {"France": 800, ...} | Per-nation treasury |
| `manpower_pools` | dict | DEFAULT_MANPOWER_POOLS | Per-nation infantry/cavalry/artillery reserve pools |
| `game_over` | bool | false | Whether game has ended |
| `victory` | string\|null | null | "victory", "defeat", or null |
| `max_actions_per_turn` | int | 4 | Base actions per turn |
| `actions_remaining` | int | 4 | Actions left this turn |
| `bonus_actions` | int | 0 | Extra actions from admin role |
| `admin_actions_remaining` | int | 2 | Admin actions left this turn (Phase 6.2.B) |
| `max_admin_actions` | int | 2 | Max admin actions per turn (Phase 6.2.B) |
| `nation_bankruptcy_turns` | dict | {} | Per-nation bankruptcy counter {nation: int} (Phase 6.2.B) |
| `nation_pay_arrears` | dict | {} | **The economy audit, EA-8 (October 5, 2026).** Per-nation pay arrears {nation: int}: +2 for a turn ended in deficit, −1 for a turn ended solvent, floor 0 (a nation at 0 is dropped). A deficit turn deserts at arrears ≥ 5, beside the consecutive count's own three-in-a-row rule (`WorldState.deserts_now`; lever `world_state.ARREARS_ARE_REMEMBERED`; `SYSTEMS_REFERENCE.md` §97.6). Pre-audit saves default to `{}` — the shipped rule, whole. |
| `gold_spent_this_turn` | dict | {} | Per-nation gold spending tracker for turn summary. **DISPLAY ONLY** — its readers are `ledger._build_economy` (`Spent`), the typed `economy` report and the two end-turn banner snapshots; no pricer reads it. Reset at start of each turn. ⚠ **IQ1-2 correction:** this said "(recruit, build, repair)". It records **player purchases**, which since IQ1-2 also means fleets, buy-offs, reparations, ultimatum payments, vassal investment and vassal bribes. Three outflows are permanently excluded with reasons at their call sites (the EC-W3 materiel bill, its reckless-cavalry twin, and vassal tribute, which debits the vassal); five recurring obligations are excluded pending IQ1-3a, which gives them signed Net lines instead. The exact set is pinned as `UNRECORDED_OUTFLOWS` in `tests/test_iq1_sw0_chest_speaks.py`, with an AST census that reds on a new one. |
| `materiel_spent_this_turn` | dict | {} | **PT-C4.** Per-nation EC-W3 Butcher's Bill for the span of one end-turn report. The bill mutates the treasury directly and declares no Net component, so the enemy-phase copy landed inside the banner's measured window and vanished into the `Other` residual. Opened (reset) in `_execute_end_turn` at the same instant `treasury_before_turn` is snapshotted — NOT in `advance_turn`, because the enemy phase runs before it. |
| `regions` | dict | {} | Map of region_name -> Region |
| `marshals` | dict | {} | Map of marshal_name -> Marshal |
| `authority_tracker` | dict | {} | AuthorityTracker state |
| `vindication_tracker` | dict | {} | VindicationTracker state |
| `pending_objection` | dict\|null | null | Objection awaiting response |
| `pending_redemption` | dict\|null | null | Redemption event awaiting response |
| `pending_capture_choice` | dict\|null | null | Plunder/secure choice awaiting response (Phase 6.2.E). **IGR-E (July 26, 2026)** built it through the single builder `world_state.build_capture_choice` and widened the shape to `{region, capturer, previous_controller, plunder_gold, dialogue_id}` (a speculative `region_income` key was minted for one commit and deleted by the post-landing review — no reader ever existed). `plunder_gold` is what Plunder will pay, from the same expression that pays it (`world_state.plunder_yield`) so the quoted figure and the applied one cannot drift; `dialogue_id` is minted from the dialogue manager's W6-0 counter — **stage 1 never had one before IGR-E**, which left the stale-answer guard structurally inert. Pre-IGR-E saves lack the new keys: `from_dict` **backfills `plunder_gold`** from the live region at load (estate-stage dicts, which price with `windfall`, are left alone; `dialogue_id` is deliberately NOT invented for an old question), and if the backfill cannot resolve the region every reader — the modal, the terminal sentence, the restatements — **omits the figure rather than quoting "+0 gold"** for a choice that pays the real sum. The `stage: "estate"` second question (W6-8) rides the same field with its own keys — **SF5-X3 (Step 7 slice 7, Oct 4, 2026):** + `estate_holder_title` (display only: the holder with his court's rank, "the Archduke Charles", for the static restatement; `estate_holder` stays the machine key; a payload without it falls back to `estate_holder_display` under the old honorific). **S14f part 1 (S14E-15, October 24, 2026):** the optional string `road_note` — the begun formable road's sentence (`formations.road_note_for`) stamped by `build_capture_choice` when the province is on a begun road; `capture_choice_prompt` says it. Absent otherwise; a pre-S14f save reads none. |
| `pending_marshal_petition` | dict\|null | null | **Jealousy v3.2:** the marshal-petition channel — kind-discriminated (`jealousy_confrontation`/`rivalry_confrontation`/`fontainebleau`/`war_weary`) with `title/body/speaker/options[]/context`. Answered via POST `/marshal_petition_response`; re-pushed to the popup queue each turn while unanswered. **PC15-10 B1 (Sept 26, 2026):** carries a `tier` key (`"audience"` / `"crisis"`, set by its builder — no new field); an AUDIENCE card is never pushed to the queue (it waits in the antechamber, served by `GET /marshal_petition`) and the load re-prime pushes only a crisis; a card with no `tier` (a pre-B1 save's) is a crisis. |
| `jealousy_confrontations_seen` | list[str] | [] | §6 confrontations already shown. **CA8-D3 (Aug 8, 2026): keyed per (pair, escalation level)** — sorted `"A\|B@Ln"` keys (n = 0..3, one petition per level per pair). Legacy bare `"A\|B"` keys (pre-CA8-D3 saves) read as "level 0 seen"; both formats coexist in one list. |
| `rivalry_transitions_seen` | list[str] | [] | §6b transitions already fired (`"A\|B@-1"` keys — once per transition per pair). |
| `fontainebleau_last_turn` | int | -999 | ESP-1 cooldown anchor (last collective-petition turn). |
| `marshal_pool` | dict | {} | **Marshal Recruitment:** authored candidate bench per nation `{nation: [entries]}` — entries removed as commissioned (`MARSHAL_RECRUITMENT_SPEC.md`). **S14k (October 28, 2026):** no new field — a pre-S14k 1805 save gains, on load, the bench of every court its scenario now authors and the save does not carry (`save_manager._backfill_court_benches`, the contingents' idiom; a bench the save already emptied stays empty; each court read through the boot's own seam `world_state.bench_stands`). |
| `agendas` | dict | {} | **Nation Agendas (NA-0):** authored deck per nation `{nation: [entries]}` — scenario data; the ACTIVE agenda is derived per turn, never stored (`NATION_AGENDAS_SPEC.md`). **AI Intent Stage E AI-5b(i) (July 31, 2026): the store also carries RUNTIME-promoted emergent designs** — front-inserted `acquire_regions` entries `{id: revanche_<nation>, title: Revanche, regions, emergent: true, author, promoted_turn}` written by `emergent_designs.process_emergent_designs`; they round-trip like any authored entry (max one per nation, the `emergent` key is the latch). **OCT27-D8(b) (S14i part 2):** a satisfied emergent entry is refreshed by a fresh partition — its `regions` become the union, `author` the new despoiler, and it gains `renewed_turn`; the `design_promoted` event and its dispatch row carry `renewed`. **S14k G1 (October 28, 2026):** the 1805 boot authors decks for Saxony, Hesse, Portugal, Hanover and Switzerland and a second entry behind Denmark's and the Porte's neutrality. No save backfill: a save keeps the decks it was written with (the AI-0d precedent), so the goals arrive with a new 1805 campaign. **Session G4 (November 11, 2026) — the one exception, and a narrow one:** a deck entry's `forms` block gains the scenario's authored `at` and `first` on load where the saved block lacks them (`formations.backfill_forms` from `save_manager._backfill_forms`) — rule parameters of an entry the save already holds, never a new entry and never over a saved value. |
| `war_weary_petitions_seen` | list[str] | [] | **A10 (CA9 row 3, August 9, 2026).** Was the dynamic `world._war_weary_petitions_seen`. `"marshal|target_nation"` keys whose ESP-2 war-weary petition has already been offered — a `set` in memory, dumped **sorted** so a save is byte-stable (str hashing is randomised, so a set's iteration order is not). Absent on pre-CA9 saves → `set()`, identical to what the old `getattr` default produced. Guards a once-per-pair beat, which is exactly the class of promise a missing serialization silently breaks. |
| `fontainebleau_armed` | bool | true | **A10 (CA9 row 3, August 9, 2026).** Was the dynamic `world._fontainebleau_armed`. The ESP-1 collective-petition re-arm latch: `true` = may fire; the beat disarms it and the cooldown re-arms it. **Boots `true`** — matching the old `getattr(world, ..., True)` default, so a legacy load is byte-identical. |
| `nation_intent_seen` | dict[str, str] | {} | **AI Intent Stage F AI-6 (landed August 1, 2026).** The routine ladder-movement dedup — nation -> "want_id|price" as last observed by `intent.process_intent_movements` (the `nation_agenda_seen` idiom: first observation silent, want-changes silent — the shift beat owns them — survival silent; only a same-want RUNG change queues an `intent_hardens`/`intent_eases` dispatch line, capped at 2/dispatch + one tail). Pre-Stage-F saves default to `{}` and the first post-load poll records silently — never a line burst. |
| `statecraft` | dict | {} | **AI War Decision (AI-3r §2.6, ruling R1):** the authored statecraft OVERRIDE per nation — `{nation: {"wary_of": {neighbour: multiplier}}}`, scenario key = save key (the `agendas` idiom). `wary_of` ONLY in v1; merged over the `nation_config.NATION_STATECRAFT` code table at `get_statecraft`. Multiplies neighbour menace in the war council's rear-reserve calculus (`AI_WAR_DECISION_SPEC.md`). Absent on pre-AI-3r saves = code table only (every posture 1.0). |
| `nation_agenda_seen` | dict | {} | **Nation Agendas (NA-1):** last-announced agenda id per nation — the dispatch shift beat's dedup across save/load ("" = observed no-agenda state). |
| `fallen_marshals` | dict | {} | **PC15-1/PC15-4 (Aug 15, 2026):** the roster of the DEAD — `{name: {nation, turn, location, cause}}` (**GE-1:** + `sovereign: true` on the tombstone of a sovereign killed with his corps — "The Eagle Falls"; the `marshal_destroyed` event carries the same key). Written ONLY by `WorldState.destroy_marshal` (the one marshal-removal seam; causes: `battle`, `charge`, `bombardment`, `attrition`, `nation_eliminated`, `dismissed`). Read by the parser's fallen-name guard so an addressed order to a destroyed marshal refuses by name instead of silently commanding the nearest substitute. Absent on pre-PC15 saves = no recorded falls (the guard has nothing to refuse on; captured marshals are unaffected — they stay in `marshals` at strength 0). **SF5-X3 (Score Finish Step 7 slice 7, Oct 4, 2026):** + `original_nation` on the tombstone of a client's general (a contingent's commander or an assimilated corps' general), so `display_names.marshal_honorific` styles the fallen "General Teulie", never "Marshal"; absent = the pre-slice style. |
| `nation_formations` | dict | {} | **Nation Agendas (NA-6):** the formation latch `{tag: {id, sponsor, turn}}` — `id` = the `forms`-carrying agenda entry, `sponsor` = the lord/carver at proclamation ("" = it freed itself), `turn` = when. **`template`** (optional) names the record's `formable_nations` template. It is stamped at CREATION (Class C) and then **preserved across a later formation** (NA-6d's C→T chain — a formed Poland keeps the Duchy of Warsaw template forever, because the `from_dict` capital re-derivation below keys off it). **`formed: true`** (NA-6d audit) is the explicit permanence latch, stamped by `_proclaim`. **`rewarded: true`** is the PAY-ONCE latch, also stamped by `_proclaim` and deliberately **carried across a re-erection** while `formed` is not: a state erased from the map and genuinely re-carved may proclaim again (so a liberated-then-lost Poland is not frozen under "Duchy of Warsaw"), but `_proclaim` then skips the windfall. The aggrieved blow DOES re-fire (the §11.9 wound lapses when the nation dies, so a second raising is a second outrage). Clearing `rewarded` by hand re-opens a gold farm. **Resolution order matters and is the reverse of what NA-6c documented:** identity resolves through the DECK ENTRY arm first (keyed on `id`), the template arm second — template-first would resolve a formed Poland back to "Duchy of Warsaw". A record with `formed` absent and `id == template` is a client CREATED but not yet formed; anything else is formed. Do not hand-edit these three keys together — that equality plus the marker is what gates the formation poll, the §11.6-5 watcher, and identity resolution. Formation is permanent for the LIVING state and its windfall is once-only per tag; the internal tag NEVER changes (only the display identity). Absent on pre-NA-6 saves = nothing has formed. **Session G2 (November 11, 2026):** a crowned creation's record also carries `crown`, `king`, `king_kind`, `king_display` — the vassal row's own keys, kept past the row's removal (`crowns.reigning_rows`, `crowns.rebel_king_words`); no new field. **Session G4 (November 11, 2026):** a marshal king driven out by his people leaves `king_state: "driven_out"`, `returned_turn`, `returned_with`, `returned_to` on the same record (`crowns.king_at_the_rebellion`); absent = he reigns, or kept his crown. |
| `formable_nations` | dict | {} | **Nation Agendas (NA-6c):** the Class C carve-out CATALOGUE `{tag: template}` — scenario data, serialized like `agendas` because it is read at RUNTIME: the carve eligibility predicate reads `provinces`, and a created client re-derives its display identity from its template on every load. **Load-bearing beyond identity:** `nation_capitals` is deliberately NOT serialized project-wide (rebuilt at construction, hence its `KNOWN_EXCLUSIONS` entry), so a CARVED capital is re-derived in `from_dict` from this block plus `nation_formations` — without it the client silently loses its capital on every load and pays −1 DP per turn forever. Absent on pre-NA-6c saves = no carve is possible. **T4-2b (November 10, 2026):** a court's MOVED seat is not serialized either — it rides the new seat's `Region.is_capital` flag and is re-read at load, after this block and the regions (`game_end.rederive_moved_seats`: a court whose authored capital is not in its hands sits at its homeland province flagged capital that is no court's authored capital). |
| `fleets` | dict | {} | **DEF-5 naval (`NAVAL_SPEC.md` §3.1/§8):** the ONE naval store, `{nation: record}`. A FLEET record carries live state — `ships` int, `readiness` 40–100, `posture` "guard"/"blockade" (untargeted, v1.0.3), `camp_turns`, `diversion_last_turn` (SR-5c, Sept 28, 2026: the turn of the last Grand Diversion this naval war, −1 none — replaces `diversion_used`; a pre-SR-5c save's flag migrates on load, a spent card becoming a throw on the load turn), `window_turns`, `built_this_turn`, `built_dockyards` (SR-5b / NV-D9, Sept 28, 2026: the provinces where this court RAISED a naval yard — a yard counts only while its `naval_yard` work stands undamaged in `region.buildings`; absent on every earlier save, which loads unchanged), `established` (NV-5: the AUTHORED boot fleet size, never mutated — the AI's build-ceiling anchor; absent on pre-NV-5 saves → `ai_fleet_ceiling` falls back to the live count), **`squadron`?** (RE-H, November 1, 2026 — `RECURRING_EVENTS_SPEC.md` §6.5: a squadron at sea, written by `naval.detach_squadron` at a letter's Accept and popped by `naval._squadron_tick` on its morning: `{ships, readiness (drilled +5 a turn at sea), sailed, returns, to (≤ 32), odds, tag (the occurrence id), issued}` — ints and short strings; the port count `ships` is already less by it) and **`squadron_last`?** (the last squadron's fate: `{tag, sailed, returned, outcome: home|caught, ships, lost, odds, draw, readiness, to}`; `affairs.settle_squadrons` reads it on the morning of `returned`, the next letter's row freezes `last_fate` from it); both absent on every earlier save and on a record that never sailed one — plus the authored pass-throughs `ports` (CS closure weight), `dockyards` (build-site provinces; conquest grants the YARD, never ships), `island` (the blockade-WE clause + the RN blockade doctrine), `admiral` (display string), `trade_dominance` (the absorbed Britain naval_income), `camp_provinces` (the §5.3 Descent staging shores). A ships-0 row is PORTS-ONLY (the authored closure denominator; no fleet fields). The dunder `__naval__` entry is derived-state memory for the state-change beats (blockaded set, strait verdicts, CS tier — the jealousy `__levels__` idiom; **DDB-X6** adds `blockaders`, `{nation: the court holding its blockade}`, so a blockade's lifting can name its cause — absent on older saves, which name the plain cause). Absent → the whole naval layer is dormant (every pre-naval save loads unchanged; the legacy fixture world never mints it). Populated at scenario boot by `naval.boot_fleets_from_navies` from the scenario `navies` block — the save key round-trips the LIVE records. **NUI-2 load migration (September 24, 2026):** `save_manager.load_game` swaps a RETIRED yard in any fleet record for its replacement (`naval.RETIRED_DOCKYARDS`: Holland Amsterdam → Friesland, France Flanders → Normandy, Russia Estonia → Livonia — the painted map draws the old three inland), authored order kept, never doubled, registry worlds only; `from_scenario` never runs it. **Row FUN, FUN-5 (December 12, 2026):** a FLEET record carries `stations` (a list of sea ids — `atlantic`, `baltic`, `mediterranean`, `black_sea` — the seas its court's fleet sails beyond those of the yards it holds, read by `seas.fleet_seas`); `naval.boot_fleets_from_navies` writes it on every FLEET record, `[]` when the scenario authors none (FUN5-73), and a ports-only row has none. **FUN-5 load migration:** `reconcile_saved_registry_corrections` → `naval.migrate_fleet_stations` gives a FLEET record with NO `stations` key (a save written before FUN-5) its 1805 stations from `naval.FLEET_STATIONS_BACKFILL` (Britain: the Mediterranean and the Baltic; a drift pin holds the table equal to `europe_1805.json`); a record that has the key, even empty, is never touched; registry worlds only. A mod save written before FUN-5 cannot be told from an 1805 one; none exists before the deploy. |
| `nation_proclamation_popup` | dict/null | null | **Nation Agendas (NA-6):** the pending Proclamation card (§11.8 stage 2), held in the PopupQueue slot until a response delivers it. Serialized so a save taken between the formation and its delivery does not lose the landmark. |
| `nation_proclamation_popups` | list | [] | **Nation Agendas (NA-6):** overflow for the single slot above — TWO nations can form on one tick (free both satellites, win in Italy and Flanders the same turn). Drained one per response by the delivery seams; the `vassal_rebellion_imminent_popups` precedent. |
| `mild_concerns_this_turn` | list | [] | V2a: MILD concerns for turn log (cleared each turn) |
| `objection_popups_this_turn` | list | [] | V2a: Per-marshal popup cap tracking (cleared each turn) |
| `ai_failed_action_cooldowns` | dict | {} | AI failed action retry cooldowns {marshal: {key: turns}}. **OCT27-D13(a) (S14i part 2, October 27, 2026):** the key is `"action|target"` for a targeted order (`enemy_ai.failed_order_key`) and the bare action for a targetless one; a save's bare `"attack"` key still cools every attack. |
| `ai_refortify_cooldown` | dict | {} | Per-marshal re-fortify cooldown turns {marshal_name: int}. Set to 2 when stagnation forces unfortify, decremented each turn. Blocks P5/P8 fortify while active. |
| `enemy_nations` | list | ["Britain", "Prussia", "Austria", "Saxony"] | AI-controlled nations |
| `nation_actions` | dict | {} | Actions per nation |
| `diplomatic_states` | dict | {} | Bilateral diplomatic state per nation-pair. Keys alphabetically sorted ("Austria\|Britain"). Values: WAR, PEACE, NON_AGGRESSION, OPEN_BORDERS, DEFENSIVE_ALLIANCE, ALLIANCE. Empty dict for legacy saves. |
| `nation_relations` | dict | {} | Bilateral relation score per nation-pair (-100 to +100). Same key format as diplomatic_states. Empty dict for legacy saves. |
| `diplomats` | dict | (5 starting) | DiplomaticRepresentative per nation. Keys: nation name. Values: {name, nation, personality, skill, trust, biography}. Empty dict → creates defaults. |
| `diplomatic_points` | int | 4 | Player's diplomatic points (non-accumulating, reset each turn). |
| `max_diplomatic_points` | int | 5 | Maximum DP per turn. |
| `nation_authority` | dict | {each: 60} | AI nation authority levels (0-100). Affects DP generation. |
| `war_scores` | dict | {} | War score per active war. Keys: "NationA\|NationB". Values: -100 to +100 (positive = first nation winning). |
| `battle_records` | dict | {} | Battle records per war for war score. Keys: diplo_key. Values: list of {turn, winner, attacker, defender, casualties}. **PC-F6 (October 15, 2026):** a row whose battle booked the decisive bonus carries `decisive: true` (absent otherwise, and on every pre-fix row) — the war panel's star reads it. |
| `decisive_battles` | dict | {} | Decisive battle records (max 2 per war). Keys: diplo_key. Values: list of {turn, winner, total_casualties, ratio}. **PC-F6 (October 15, 2026):** `winner` is the side credited — the winner only when it INFLICTED the exchange (`battle_scale.decisive_credit`); new records add `location`. On load, a legacy record (no `location`) whose battle row is still kept and whose winner BLED is dropped (`battle_scale.drop_misbooked_decisives`); a record whose battle was pruned is kept. |
| `campaign_ledgers` | dict | {} | **PT-J2 "The Campaign Ledger"** (gate record `PLAYTEST_FIXES_SPEC.md` §4). The war's memory per pair. Keys: diplo_key. Values: `{"captures": {nation: [region names]}, "casualties": {nation: int}}` — unique provinces taken by force this war (once per province per side) + each side's own dead. Feeds the war score's `campaign`/`blood` components and PT-J3's pensions charge term. Cleared in `cleanup_war_end` only when `conclude_objectives` (formal peace) — SURVIVES an armistice, deliberately unlike `battle_records`. Pre-ledger saves default `{}`. **S14E-X201 (S14f part 2)** adds a third SPARSE key beside HC-1's `blockade_turns`: `"drawn": [turn, ...]` — the turn of every DRAWN battle (stalemate / mutual destruction: no winner, so no `battle_records` row) large enough to count as a battle (`battle_scale.is_a_battle`); written by `WorldState.record_drawn_battle`, aged out in `apply_war_score_decay` with the 10-turn window the battle records keep; read only by the war title's record (`war_title._record_parts`) and the peace preview's `battles_drawn` — display, no score. Absent on every older save (no drawn battle recorded), exactly right for one. **S14E-X209 (S14f part 2)** adds a fourth SPARSE key beside `drawn`: `"drawn_dead": [{"turn": int, "dead": {nation: int}}, ...]` — each drawn battle's dead (both sides of the pair, by nation name), stamped by the same `record_drawn_battle` call that stamps its turn, aged out in `apply_war_score_decay` with the same 10-turn window; read only by `diplomacy.drawn_battle_dead`, which adds a stalemate's dead to the peace preview's `french_casualties_total` / `enemy_casualties_total` and to `_capture_pre_cleanup_war_data` (the ratification summary's `casualties_france` / `casualties_enemy`) — display, no score (the war score's blood component reads the ledger's own `casualties`). Absent on every older save and on every war with no drawn battle. |
| `battle_counts` | dict | {} | **W6-2 Dynamic Battle Naming.** Region → count of NAMED field battles fought there ("Battle of X" → "Second Battle of X" → …). Garrison assaults/bombardments never increment. `compose_battle_name` is the single writer for regions. **SFR-B8 (SF-RR3, Oct 21, 2026):** one more key no province carries, `"decisive actions at sea"` (`naval.DECISIVE_ACTIONS_KEY`), counts the campaign's decisive fleet actions — written only by `naval._log_fleet_action`, read by its banner (the first is TRAFALGAR, a later one is named by its waters). The `trafalgar` / `fleet_action` events carry a `banner` key; `evacuation_granted` events carry `treaty` ("truce" / "peace", SFR-D43). **Row BA, session BA-4 (November 16, 2026):** a second kind of key no province carries, `"<province> (later clashes of a day)"` (`WorldState.DAY_CLASHES_SUFFIX`; `battle_day.later_clashes_key`), counts the later clashes of a day of battle fought there. The province's own count still advances once a clash (the battle's dice and the voice rotation read it); `compose_battle_name` subtracts this one from the ordinal, so the next battle fought there is "the Second" and a day keeps one name. Written only by `battle_day.the_clashs_name`. Old saves: absent keys read as before. |
| `muster_hint_shown` | bool | false | **W6-4.** First-use standing-orders tutorial line on the muster preview — latch-on-surface (set the first time a muster block renders, even if that attack is then cancelled). |
| `evacuation_grants` | dict | {} | **WIN-D3 "The Road Home".** A standing right of transit for a pair that has just LEFT WAR, so a corps caught on the wrong side of a new frontier can walk home. Keys: diplo_key (shared, not directed — both sides are walking home). Values: expiry turn. Read at the ONE `can_enter_territory` chokepoint through `has_evacuation_grant`, whose DIRECTION term (WO-17) means only a genuinely stranded corps may use it. Written by `open_evacuation_corridor`, retired when everybody is home or the expiry passes, revoked outright if the pair re-enters WAR. (Undocumented until FA slice 14 part 2d, which is why the row is here.) |
| `corridor_windows` | dict | {} | **FA-S12-1.** A MEMORY that a peace happened here, NOT a right of transit — deliberately a separate store, and invisible to `has_evacuation_grant`, so no marshal can walk on one. Keys: diplo_key. Values: expiry turn (`CORRIDOR_MINIMUM_WINDOW` = 3 turns from the peace). Written by BOTH rollback branches of `open_evacuation_corridor` — the case where nobody was stranded and the case where everybody was cut off — and skipped entirely when the new diplomatic state already opens the border. When a corps is discovered stranded while a window stands, `_promote_minimum_windows` writes a REAL corridor SIZED AT DISCOVERY and spends the window. Purged when the pair re-enters WAR. A corps stranded more than 3 turns after the peace is not covered — the stated horizon of the fix. |
| `armistice_cooldowns` | dict | {} | Turns remaining before same pair can re-enter armistice. Keys: diplo_key. Values: int (decrements each turn). |
| `armistice_turns` | dict | {} | **Phase 2A.** Turns elapsed in current armistice per pair. Keys: diplo_key. Values: int (0-5). After 5 turns, armistice expires to PEACE (or WAR if relation < -60). Cleared on expiration or when pair leaves ARMISTICE state. |
| `nation_dp` | dict | {} | **Phase 2A.** AI nation diplomatic points per turn. Keys: nation name. Values: int. Stored during DP regeneration; **seeded at the scenario boot** from each court's regen (VP1-X13, `diplomacy.seed_purse` — only when the scenario names no `nation_dp`; a save keeps its own) and at a carved court's birth. Player DP uses `diplomatic_points` field. |
| `previous_treaties` | dict | {} | Past treaty records per pair for escalating harshness. Empty for now. |
| `turns_below_threshold` | dict | {} | Auto-downgrade tracking: consecutive turns relation is 30+ below state threshold. |
| `pending_diplomatic_dialogue` | dict/null | null | **Session 3.** Active Talleyrand dialogue awaiting player response. Contains type, target_nation, options, context. |
| `pending_dialogue_queue` | list[dict] | [] | **V2-89.** Queue of dialogues generated during advance_turn. Popped to pending_diplomatic_dialogue by priority: `commitment_paradox` > `vassal_rebellion` > `sabotage` > `ai_proposal` (legacy `alliance_paradox` loads as `commitment_paradox`). **Session 2 follow-up:** Mailbox items now carry `mailbox_id`, `mailbox_order`, `mailbox_priority` metadata. `next_mailbox_id` (int, default 1) tracks the monotonic ID sequence. Legacy items without `mailbox_id` are auto-stamped on load. **W6-0 (BUG-CA-7):** every dialogue is stamped with a `dialogue_id` (monotonic identity, mirrored onto `popup_payload`); `next_dialogue_id` (int, default 1) serializes on the dialogue manager. Legacy dialogues without `dialogue_id` are auto-stamped on load. Responses carrying a `dialogue_id` that no longer matches the current top are refused (`stale_dialogue`). |
| `active_diplomatic_mission` | dict/null | null | **Session 3.** Talleyrand's ongoing mission: {type, target, turns_active, paused, paused_turns, started_turn, initial_relation}. UNDERMINE_ALLIANCE adds `target_ally` and `initial_pair_relation` (the target↔ally baseline, MS-7b). `completed: true` marks a finished mission that is kept as a RECORD (MS-1) — the surfaces read it for "Last mission", it holds no desk (`mission_is_live`). **IQ-4 (Sept 14, 2026): no new keys** — the Strategic Ledger's `cabinet` block, the notice rail row and the `diplomatic_mission_ended` log row are all derived from these fields; the rail's last beat lives in the notification row's `details`. **S14f part 1 (S14E-9, October 24, 2026):** four new keys, the mission's BOOKS, written by the same ticks and shocks the mechanic applies: `earned` (int — the landed delta of every funded tick), `shocks` (list of `{turn, delta, kind, by, on}`, cap `MISSION_SHOCK_CAP` 12 — `declare_war`, `execute_downgrade`, `break_treaty`), `paused_errand` (int), `paused_starved` (int). The Cabinet row's ledger line, the rail's "So far:" and the campaign log's "Tally:" are derived from them. A pre-S14f save reads them as zero and claims nothing. **S14f part 2 (S14E-34, October 25, 2026):** two optional keys. `started_state` (str — `"WAR"` or `"ARMISTICE"`, written by the `start_mission` arm only when the mission began in one of those states; ABSENT otherwise and on an older save, which then runs as it always did): an Improve Relations mission carrying it ends on the tick its pair is at peace (`diplomacy._complete_mission_at_peace`). `end_reason` (str — `"peace"`, written only by that completion): how the kept record ended, read by the Strategic Ledger's "Last mission" line (absent = derived as before). **S14f part 2 (S14E-X110, October 25, 2026):** `started_state` also takes `"ALLIANCE"` (a `REASSURE_ALLY` mission begun in an alliance; absent when begun at any other state) and `end_reason` two more values, `"lapsed"` (the pair slid out of ALLIANCE to a defensive alliance or below) and `"war"` (the pair went to war), written by `diplomacy._complete_reassure_if_alliance_gone` on the tick it finds the alliance gone. The shocks list (`MISSION_SHOCK_CAP` 12) now also holds the S14E-X37 kinds (`ultimatum`, `ultimatum_rejection`, `make_amends`, `counter_rejection`, `forced_alliance_drift`, `blowback`, the coalition, settlement and vassal kinds); at the cap the two oldest FOLD into one `earlier` entry (no shock is dropped, so the ledger's derived `drift` term stays true); consecutive standing writes of one kind fold into one entry. |
| `intel_grants` | dict | {} | **BF4.** Temporary intel grants from GATHER_INTEL: {region_name: expiry_turn}. Prevents decay while active. |
| `talleyrand_state` | str | "IDLE" | **Session 3.** "IDLE", "IN_TRANSIT", or "ON_MISSION". |
| `proposal_in_transit` | dict/null | null | **Session 3.** Proposal sent and awaiting resolution next turn: {target, proposal, turn_sent, dp_cost, acceptance_snapshot, diplomatic_state_at_send, `payer_gold_at_send`, `outcome_at_send`, `components_at_send`} — the last two since S14G-X172 (S14h part 2, October 26, 2026): the card's verdict and its numeric acceptance terms at the send, read by the reply's "what moved most" sentence; absent on an older save = no sentence. **S14D-X39 (October 23, 2026):** `payer_gold_at_send` is the proposer's treasury when the proposal was sent — the envoy's counter bridge walks it, so the preview and the resolution read one purse; a save without it reads the live purse. |
| `player_proposal_cooldowns` | dict | {} | **Session 3.** Cooldowns per nation (3 turns) and per type (5 turns) after rejection. |
| `active_treaties` | dict | {} | **Session 3.** Active treaties keyed by diplo pair key. Contains nations, type, clauses, turn_signed, harshness. **S13e part 2 (October 16, 2026):** a `gold_per_turn` clause may carry `turns` (a dictated stream's countdown, decremented by `_process_treaty_clauses`; the clause is retired at 0) and `surety_regions` (the ceder's provinces held until paid, returned with the last payment — `_return_surety_regions`); a `prisoner_return` clause may carry `marshals` (PC-F13: one term, several men; `marshal` keeps the first); a `territory_cede` / `gold_lump` clause's `to` may be an allied beneficiary (PC-F70); a treaty that began as a truce and ended in the truce's signed exit is re-typed `peace` / `dictated_peace` with `signed_reason`. Pre-part-2 saves read every field absent. |
| `ai_proposal_cooldowns` | dict | {} | **Session 4.** AI proposal cooldown timers. Keys: "nation\|nation" or "nation\|type" (the player-addressed arm), the ordered pair "proposer>recipient\|type" (AI-2a; written since the October 27, 2026 sweep by a recipient's AI-AI refusal, OCT27-13), "nation\|volte_face", "nation\|province_return_ask" (an allied court's province letter to France, 8 turns between asks — OCT27-D9), "nation\|offer_vassalage" (issue-time cooldowns a refusal never shortens, OCT27-27) and "nation\|allegiance_auction" (a closed auction's rest, `ALLEGIANCE_AUCTION_COOLDOWN_TURNS`, OCT27-7). Values: int (turns remaining), decremented by the one cooldown tick. Prevents AI from spamming proposals to the same target or of the same type. |
| `diplomatic_queue` | ~~list~~ | ~~[]~~ | **REMOVED (Session 2 follow-up).** Legacy saves with this field are auto-migrated: items delivered into `dialogue_manager` on load. All pending diplomacy now lives in `dialogue_manager.queue` with `mailbox_id`, `mailbox_order`, `mailbox_priority` metadata. |
| `proactive_suggestion_cooldowns` | dict | {} | **Session 4.** Proactive suggestion cooldowns. Keys: "nation\|trigger_type". Values: int (turns remaining). Prevents repeated advisory suggestions for the same diplomatic opportunity. |
| `ai_stalemate_counters` | dict | {} | **Session 4; re-keyed by DP-1 (Aug 3, 2026).** Consecutive stalemate turns per **war pair**. Keys: the canonical diplo key `"A\|B"` (`stalemate_counter_key`). Values: int (turn count). Used by AI to detect prolonged wars and trigger peace proposals. **Load migration:** pre-DP-1 saves keyed by bare nation name are DROPPED at load — which war such a count belonged to is unknowable, and that ambiguity was the defect. Cost is bounded and self-healing (one clock restarts, ≤15 turns). Record: `NAVAL_SPEC.md` §15.14. |
| `ai_proposal_metadata` | dict | {} | **R126.** Tracks war_score at time of last AI proposal per nation. Keys: nation name. Values: {war_score_at_proposal: int, turn: int}. Used for urgent re-proposal detection (bypasses nation cooldown when war score drops 20+). |
| `previous_war_scores` | dict | {} | **Audit 4.** End-of-turn war score snapshot. Keys: diplo key ("Nation1\|Nation2"). Values: int. Used by Talleyrand Trigger 2 to compute per-turn delta. Snapshotted at end of advance_turn(). |
| `war_score_history` | dict[str,list[int]] | {} | **BPH-B.** Last three end-of-turn war score snapshots per active war. Keys: diplo key. Values use canonical storage perspective (positive = first nation winning). Used by peace preview trend arrows. |
| `previous_nation_relations` | dict[str,int] | {} | Snapshot of nation_relations from previous turn for Trigger 4 threshold crossing detection |
| `relation_history` | dict | {} | **N7 Diplo Screen.** Relation trend history (last 3 snapshots). Keys: diplo key ("Nation1\|Nation2"). Values: list of int. Snapshotted at start of advance_turn() before diplomatic processing. Used for trend arrows in diplomatic ledger. |
| `vassals` | dict | {} | **Session 5.** Vassal state per nation. Keys: nation name. Values: {lord, loyalty, autonomy (0=puppet/1=satellite/2=autonomous), path (treaty/conquest), created_turn, tribute_rate, carved_from, regions}. **VS-3 (July 16, 2026) adds two OPTIONAL nested keys** riding the wholesale row copy: `granted_regions` (list[str] — provenance for reclaim-on-rebellion; cleared on VS-5 transfer) and `grant_cooldown` (int, popped at 0). Old saves lack them (`.get()` reads); the serialization-enforcement suite cannot see inside plain dicts, so the round-trip is pinned in `test_vassal_land_grant.py::TestSerialization`. **WO-8 (September 1, 2026) adds a third OPTIONAL nested key** by the same route: `courted_turn` (int) — the per-TARGET courting stamp, written when a court succeeds and compared against `world.current_turn`, so one satellite can be courted at most once per turn world-wide. A turn-stamp rather than a countdown, so it needs no per-turn tick-down; old saves lack it (`.get()` read); round-trip pinned in `test_wo_slice9_the_courting_cap.py::TestTheStampRidesTheVassalRow`. **IQ-7 (Sept 16, 2026):** each vassal row may also carry `petitioned_turn` (int — the turn the client's last petition was issued, whatever the answer; the 8-turn cadence reads it) and `remission_left` (int — tribute collections still remitted by a granted relief; decremented by `process_vassal_tribute` itself and left at 0 when spent). Both are copied by the row copy in `to_dict`/`from_dict`; every reader uses `.get(…, 0)`, so a save without them loads as "never petitioned, no remission". `process_vassal_loyalty` writes neither (the Q6 pin). **Review round (Sept 18, 2026):** both are POPPED by `transfer_vassal` on a VS-5 / VS-6 lord change (lever `THE_TRANSFER_SHEDS_THE_REMISSION`) — a remission is the old lord's gift and the cadence stamp the old court's; `created_turn` is not reset. **DY-6 (November 10, 2026, `DYNAMISM_SPEC.md` §6):** a CROWN's row (a carve of a template with a `crown` block) carries `crown` (the royal style), `recognized_by` (list — empty at erection, DY-7's), and where a king was seated `king` (a marshal's name or a prince's), `king_kind` (`marshal` / `prince`), `king_display` and `crowned_turn`; a king's `loyalty` is seeded from his trust (30–95), a prince's at 50. All ride the wholesale row copy; every reader uses `.get()`; round-trip pinned in `test_dy6_the_crown_erected.py`. A crowned marshal keeps his `Marshal` row with `nation` = the client's tag (THE setter) and `location` = the seat. **DY-7 (November 10, 2026, session F):** `recognized_by` is now WRITTEN — by the peace chokepoints (a legitimist that signs a peace as the loser with the crown's house; `crowns.note_peace_signed`) and by the Congress's grant (`crowns.congress_grants`); a crown's row may also carry `recognition_refused` (dict court → the summons turn of the Congress it refused at — once a sitting). Both ride the wholesale row copy; `.get()` reads; round-trip pinned in `test_dy7_recognition.py`. |
| `vassal_investment_cooldowns` | dict | {} | **Session 5.** Investment cooldown per vassal. Keys: nation name. Values: int (turns remaining). 3-turn cooldown after invest_in_vassal(). |
| `vassal_release_cooldowns` | dict | {} | **Phase 3 R14.** Release cooldown per nation. Keys: nation name. Values: int (turns remaining). 5-turn cooldown after release_vassal() — blocks treaty re-vassalization. |
| `cascade_triggered` | list→set | [] | **Session 5.** Defection cascade keys already fired. Serialized as list, deserialized to set. Each key: "vassal\|diplo_key". Prevents cascade from firing twice per war. |
| `continental_system_members` | list | [] | **Session 5.** Nations participating in the Continental System. PUPPET/SATELLITE vassals auto-join if lord is a member. Members lose trade income with Britain. |
| `continental_system_lifted_until` | int | 0 | **PC-F83 (S13e part 4, October 17, 2026).** The turn until which a treaty's lifting of the Continental System stands (`diplomacy.lift_continental_system`: every member released, no enrolment, no closure charge while `current_turn < until`). 0 = not lifted. |
| `talleyrand_defiance_cooldown` | int | 0 | **Session 6.** Turns remaining on Talleyrand defiance cooldown. Blocks new sabotage when > 0. Decremented in advance_turn(). Set to 5 on confrontation. |
| `pending_talleyrand_sabotage` | dict\|null | null | **Session 6.** Active sabotage record. Keys: original_proposal, modified_proposal, defiance_type, discovery_chance, turns_hidden, discovered, target_nation. Cleared after confrontation resolution. |
| `talleyrand_override_history` | list | [] | **Session 6.** Last 5 override records. Each: {proposal_type, override_result ("good"/"bad"), turn}. Used by dispatch honesty note ("pessimistic"/"prescient"). Capped at 5 entries. |
| `talleyrand_override_tally` | dict | {"good": 0, "bad": 0} | **PC-R8 (S13e part 1, October 16, 2026).** The running count of resolved overrides across the campaign — "good" = the Emperor was right to overrule him, "bad" = Talleyrand was (`resolve_pending_override`; a re-stamp moves the count). Read by `override_tally_sentence` (the dispatch note, the counsel's preference line). Absent on an older save → zeros. |
| `talleyrand_counsel_memory` | dict | {} | **PC-R8 (S13e part 1).** Per court, the counsel's last line: {situation, index, line, turn, priced_terms}. Written by the wizard open only (`counsel.counsel_for_wizard(remember=True)`); forbids a repeat while the situation is unchanged; `priced_terms` ({"peace": …, "armistice": …}) is the draft the roads priced this turn, pre-filled into the confirm (`priced_terms_for_confirm`). Absent on an older save → {}. |
| `threat_level` | int | 0 | **Session 7.** Coalition threat level (0-100 clamped). Accumulates from aggressive player actions (battles +3, decisive +5, capital +15, war declaration +20, vassalization +5/+25, annexation +8/region). Decays per turn. **AI-4a steps 1-4 (Stage C, July 24, 2026):** now a PROPERTY over `threat_by_target[player_nation]` — still written to the save for legacy readers; on load a scalar-only save seeds the player's slot. |
| `threat_by_target` | dict | {player: 0} | **AI-4a steps 1-4 (AI_INTENT_SPEC §4.4a, July 24, 2026); steps 5-6 LANDED Stage D (spec §17, same day).** Per-target threat store. Keys: the ACTOR nation accruing threat (never the victim). Values: int 0-100. `threat_level` is a view over the player's slot. Every producer now passes its actor as target; non-player slots decay per target on the player's schedule and feed D3's eclipse pass (brewing-only, share-gated, §16.1-8 exclusive ruling). Written alongside the legacy scalar for one release; the dict is authoritative when present. |
| `threat_sources_this_turn` | list | [] | **Session 7.** Per-turn threat source log. Each entry: {source: str, amount: int, target?: str, applied?: int}. **IQ-3 review (Sept 14, 2026):** `applied` is written only when the 100 cap clipped the add (the change that actually reached the slot; `amount` stays the act's own figure) — the league spend reads it to recover the alarm that stood before a treaty's own add. **AI-4a step 3 + Stage D step 6:** every writer stamps `target` (the actor) except the player-slot legacy decay writer; readers default missing targets to the player, and player-facing panels filter to player-targeted entries. Cleared at turn start. Used by dispatch for threat breakdown. |
| `diplomatic_refusals` | dict | {} | **AI-2a Stage B (AI_INTENT_SPEC §4.2 seam 5, July 24, 2026; doc row added at Stage D).** The refusal ledger AI-3's ladder gate reads (§5 pin 8: serialized, or "no cold-open wars" lies across a load). Keys: ordered `"{proposer}>{recipient}"`. Values: list of `{type, turn}`, deduped per (pair, type) inside 6 turns, pruned past the 12-turn memory at write/read. Stage D adds the `coercive_demand` entry type (beat 3's AI-AI arm). Pre-Stage-B saves read {}. **Session G2 (November 11, 2026):** the write keeps entries `LADDER_MEMORY_TURNS` (24) with `ai_diplomacy.the_ladder_outlasts_the_rest` up — the war council's ladder gate reads that window, every other reader the 12. |
| `agenda_violation_turns` | dict | {} | **OCT27-D8(a) (S14i part 2, October 27, 2026).** The Ansbach latch's record: `"{violator}>{guard_holder}"` → the turn of the pair's last violation, written by `agendas._note_violation` and pruned to `AGENDA_VIOLATION_COOLDOWN` at the write. The latch read the 500-event log and failed closed when it was full. Pre-S14i saves read {}. |
| `agenda_violation_map_since` | int or null | null | **OCT27-D8(a).** null on a world that has always kept the latch's map (every new campaign); a save from before the map loads with the turn it was loaded, and the latch keeps the log's record and its rolled-log guard until the map covers a whole window. |
| `design_ask_first_stood` | dict | {} | **SF-LB-2c (SCORE_FINISH_SPEC §6 row 15, October 3, 2026).** The turn a court first stood at its design-ask rung against a holder — keys ordered `"{asker}>{holder}"`, values int turn. Written only when the pair's seeded patience is > 0 (the historical seed writes nothing), never rewritten; the first court-to-court design ask waits until `turn − anchor ≥ patience`. Pre-SF-LB-2c saves read {} (the dwell restarts on load, bounded by 4 turns). |
| `vassal_contingents` | dict | {} | **VD-C "The Contingent" (Score Finish Step 5, October 3, 2026 — `VASSAL_DEEPENING_SPEC.md` §9.1).** The ONE store of serving contingents, keyed by the satellite: `{marshal, lord, raised_turn, raised_strength, last_strength, won_at_raise, state ("serving" | "homeward"), homeward_turn, host}`. Lives off the vassal row so a break that deletes the row cannot delete the record its exit hook reads; a record a nameless exit leaves is reconciled the next turn. The contingent's marshal is an ordinary serialized `Marshal` (lord's flag, `original_nation` = the satellite). Pre-VD-C saves read {} (no contingent has ever served). The vassal row gains one key when a contingent comes home or is lost: `contingent_rest_until` (int turn). |
| `contingent_commanders` | dict | {} | **VD-C.** The authored contingent commanders per satellite — the scenario's `contingents` table (the bench's candidate shape, no cost), carried in the save under this key (`from_dict` also reads the scenario key `contingents`). A pre-VD-C 1805 save is armed with the scenario's table on load (`save_manager._backfill_contingent_commanders`, the `_backfill_reforms` idiom); a tutorial or modded save receives none. |
| `vassal_hint_spent` | list[str] | [] | **IQ7-X3 (VD-C's rider).** The satellites whose loyalty-recovery hint is SPENT for the current downturn; a tick that does not fall re-arms it (the name leaves the list). Off the vassal row by VS-R's Q6 guardrail. Pre-X3 saves read [] (every hint owed — at most one extra hint at the next downturn). |
| `war_intents` | dict | {} | **AI-3 Stage D (AI_INTENT_SPEC §4.3, §17, July 24, 2026).** The war council's open crises. Keys: coveter nation. Values: `{coveter, target, design_id, want_title, opened_turn, foregrounded, foregrounded_turn, coerce_recorded_turn, treaty_broken_turn, stall_turns?, soft_stall_turns?, last_soft_block?, buyoff_attempted?, guarantee_considered?, opened_at_price?}` — `opened_at_price` (SF-LB-2, October 3, 2026) is the rung the crisis opened at (`coerce` for a defenceless prize, else `fight`), display + the variance pin; pre-SF-LB-2 records lack it — `last_soft_block` (AI-3r §2.5-1, July 25, 2026) records the latest soft gate that blocked declaration (ladder/busy/penniless/exposed/outmatched) so beat 7 cools with the TRUE cause across a save. Serialized so fore-warning TENURE survives a save (a re-derived crisis would skip beat 2's clock and beat 7's owed ending). One foregrounded crisis world-wide. Pre-Stage-D saves read {}. War instances additionally carry `ai_initiated`/`design_id`/`stated_reason`/`third_party_peace_attempt_turn`/`broker_ask_turn` and design-war objectives carry `design` — all inside containers already serialized wholesale. |
| `directed_sponsorships` | list | [] | **AI-2b Stage C (AI_INTENT_SPEC §6 D5-2, §12.3, July 24, 2026).** The ONE directed record for sponsorship + the licence + sell-neutrality. Each: `{id, kind: "sponsorship"\|"neutrality"\|"bond", payer, recipient, aim, amount_per_turn (0 = the licence), started_turn, expiry_turn, turns_remaining}` (the TERM COUNTER, review fix: both player- and AI-minted records pay exactly `turns` times regardless of where the mint sits in the turn cycle; legacy records derive it from `expiry_turn`). Sponsorship binds the PAYER (pin 23: warring the recipient or guaranteeing the aim = reneging); neutrality binds the RECIPIENT (entering the war against the payer = reneging); **`kind: "bond"`** (PC-R7 (ii) part 3, October 20, 2026 — the league's no-separate-peace bond, Chaumont, `backend/game_logic/bond.py`) binds the RECIPIENT not to sign a separate peace with the `aim` while the payer fights on (her separate peace inside the term = reneging; the common peace lapses it honoured) — the same shape, no new field. Processed per turn in `instruments.process_instruments`. Pre-Stage-C saves read []. |
| `compensation_bargains` | list | [] | **AI-2b Stage C (§6 D5-1, §3.3).** Struck buy-offs: `{id, payer, recipient, design_id, granted: {gold\|region\|...}, turn, expires_turn}` (the suspension is FINITE — `COMPENSATION_TERM_TURNS` 15: the design sleeps for the term, then wakes quietly per §3.1a). While a bargain stands the recipient's deck entry `design_id` is SUSPENDED at the agenda chokepoint; renege (the post-mint AGGRESSOR of a war between the parties — read from the war_instances attackers side, review P1 fix — or the payer's side retaking a granted region) removes the record (the design wakes), mints the `bargain_reneged` grievance and the intent weight surge. Pre-Stage-C saves read []. **PC-R7 (ii) (S14 part 1, October 20, 2026):** the compensation clause strikes its bargain at the PEACE TABLE (`instruments.record_peace_compensation`, no new field): `granted: {clause: "territory_compensate", form: "paid"\|"pointed", region, pointed_to?}`; a PAID compensation mints one record with `design_id: ""` (it suspends nothing — the hostage bond: retaking the region is reneging), a POINTED one a record per design it puts to sleep. |
| `diplomatic_guarantees` | list | [] | **AI-2b Stage C (§6 D5-3).** Pledges: `{id, guarantor, protected, started_turn}`. Live guarantees deter coveters (intent weight −8, shown in the ledger); a guarantee not honoured within the grace window when the protected court is attacked becomes the `guarantee_abandoned` grievance and the record is removed. Pre-Stage-C saves read []. |
| `allegiance_auctions` | dict | {} | **AI-2d Stage C (§12.6).** Open allegiance auctions: `{minor: {opened_turn, resolves_turn, bids?}}`. Announced when a minor's intent crests at `bandwagon`; resolved (or lapsed, when the crest passes) by `ai_diplomacy.process_allegiance_auctions`. **`bids` (DD-1 S8 Step 3, SFR-D40, October 12, 2026):** `{suitor: gold}` — the cumulative gold each court laid before the minor through `place_allegiance_bid` (`bid for <court>, N gold`; the gold moves to the minor's chest at once), weighed at the resolution as `gold // AUCTION_SPONSORSHIP_LEAN_DIVISOR` beside relations and standing patronage; a bidder is a suitor by that act. Absent on a record with no bids; pre-S8 saves read it absent. Pre-Stage-C saves read {}. |
| `schemer_rejection_pressure` | dict | {} | **Metternich DD8 (8.EVAL Batch Q, July 16 2026).** Expiring war-pressure markers from rejected Schemer peace overtures. Keys: nation name. Values: `expires_on_turn` (int). While `expires_on_turn > current_turn` the nation adds coalition threat; markers are pruned on expiry. Anti-stacking (one marker per nation). |
| `ultimatum_rejection_pressure` | dict | {} | **NA-5 §8 (July 18, 2026).** Expiring war-pressure markers from DEFIED AI ultimatums (the DD8 idiom: 8-turn lifetime, +2/turn each, cap 4 total). Keys: nation name. Values: `expires_on_turn` (int). Planted by `coalition.record_ultimatum_rejection` on the player's Defy; pruned on expiry; anti-stacking refresh. |
| `active_coalition` | dict\|null | null | **Session 7.** Active coalition state. Keys: name, members (list), leader, strategic_posture, formed_turn, war_exhaustion (per-member). null = no active coalition. **FUN-2:** a league against the player formed or joined in an armed world carries `by_fear` (list — the members that declared by fear; only they fade home under the leave line). The boot league carries none. |
| `coalition_brewing` | dict\|null | null | **Session 7.** Brewing coalition state. Keys: qualifying_nations, turns_remaining (3→0 countdown), started_turn. null = not brewing. |
| `coalition_cooldown` | int | 0 | **Session 7.** Post-dissolution cooldown (5 turns). Prevents new coalition formation while > 0. Decremented in process_coalition_turn(). |
| `coalition_count` | int | 0 | **Session 7.** Total coalitions formed this game. Used for naming ("First Coalition", "Second Coalition", etc.). |
| `war_exhaustion` | dict | {} | **Session 7.** War exhaustion per nation, intentionally shared across simultaneous wars in v0.1. Keys: nation name. Values: int 0-200. +casualties//1000 per battle (cap 20), +8/turn at war, -5/turn at peace. Affects coalition loyalty penalty and pending common-peace acceptance. |
| `we_dispatched_thresholds` | dict | {} | **Session 5 audit.** Highest WE threshold dispatched per nation. Keys: nation name. Values: int (20/40/60/80). Prevents double-firing of WE threshold dispatch events. Cleared on coalition dissolution. |
| `war_start_turns` | Dict[str, int] | {} | **R142.** diplo_key → turn war began (R142 war weariness tracking). Cleared by `cleanup_war_end()`. |
| `court_grudges` | dict | {} | **Row FUN, Session FUN-2 (November 26, 2026; `backend/game_logic/fear.py`; SYSTEMS_REFERENCE §240).** `{court: int 0–100}` — each court's fear of France (the brief's name; the player reads "fear of France"). Written by each capture of France's house (`fear.capture_deltas` → `fear.apply_deltas`, 8 × nearness × stake, the capital ×3), faded 2 a turn (`fear.fade`, a court at 0 leaves the dict); read by the player's league (`coalition.qualifies_for_coalition`). Written to a save ONLY in an armed world (or one holding fear) — an unarmed world's save stays byte-identical. Values coerced to int and clamped on load. |
| `fear_rules` | dict \| null | null | **FUN-2.** The scenario's top-level `fear` block that arms every FUN-2 rule — `{join, leave, fade, rises}` (clamped by `fear.clean_block`; `modding/validator.py` `_validate_fear`). null = the rules are off (the bare flag world, the tutorials, the legacy map). A pre-FUN-2 save of the 1805 campaign gains it on load (`save_manager._backfill_fear`, every court at 0). Written with `court_grudges`. |
| `fear_book` | dict | `{"causes": {}, "faded": {}}` | **FUN-2.** `causes` — `{court: [{region, amount, turn}]}`, the last three captures each court minds (the Balance of Europe's "minds …"); `faded` — `{court: turn}`, a court whose fear faded it out of a league (`fear.faded_home`), read by `calculate_acceptance`'s `fear_faded_mod` while its war with France runs and cleared when that war ends (`diplomacy.set_diplomatic_state`); **FUN-2b (November 27, 2026; SYSTEMS_REFERENCE §241):** `taken` — `{region: {court: int}}`, what each taking of a province now held by France's house added to each court's fear (written by `fear.apply_deltas` — a capture or a cession at the table — replaced on a re-taking; faded with the fear — each entry loses the fade step every turn; read by `fear.calm` when France's house gives a province it HELD to a court by treaty, which lowers THAT court's fear by what remains of its amount; pruned at the fade of provinces the house no longer holds; written only while it holds something and the seam CALM is up — an older save carries none). Written with `court_grudges`. |
| `casus_belli` | dict | {} | **Phase 4.** Casus belli flags per nation-pair. Keys: diplo_key ("Nation1\|Nation2"). Values: bool. Set true when ultimatum rejected — halves war declaration relation penalties. |
| `ultimatum_global_cooldown` | int | 0 | **PL-14 Session 12.** Global ultimatum cooldown (replaces per-target dict). Blocks all ultimatums while > 0. Starts at 5 on use, decremented in `advance_turn()`. Migration: if old `ultimatum_cooldowns` dict exists and new field absent, takes `max()` of old dict values. |
| `diplomatic_reliability` | dict | {} | **Memory and Pressure v2.4.3.** Diplomatic reliability score per nation. Keys: nation name. Values: int. Read as a light global reputation scalar (`// 10`, capped `-6..+6`) rather than a per-pair ledger. Legacy v1.0 saves may still carry diplo-keyed values; load-side migration normalizes them to the nation-keyed shape. |
| `betrayal_history` | dict | {} | **Memory and Pressure.** Directional `actor|victim` betrayal memory store tracking active strikes, grievance flags, witness scoping, and episode lineage. Do not sort these keys; they are distinct from sorted diplomatic pair keys. Values: structured per-pair history records. Per-pair shape: `{strikes: list[StrikeRecord], grievance_flags: list[GrievanceFlag], categories: list[str], last_turn: int}`. **B-B4 §8.8.4** adds `grievance_flags` to the canonical record shape (durable victim-grade flags; do NOT decay under §8.6 passive rules; cleared only via Make Amends grievance variant). Each grievance flag: `{grievance_type: str, episode_id: str, turn: int, source_episode_type: str}`. Pre-B-B4 saves load with `grievance_flags: []` defaulted. |
| `next_episode_id` | int | 1 | **Memory and Pressure.** Monotonic allocator for commitment / betrayal episode lineage. Missing-field default is `1`. |
| `diplomatic_history` | list | [] | **Phase 4.** Diplomatic event log (max 20 entries). Each entry: `{type, from_nation, to_nation, turn, details?}`. Types: "proposal", "war_declaration", "treaty_break", "ultimatum_accepted", "ultimatum_rejected". Displayed in Talleyrand tab. |
| `commitment_paradox_popup` | dict\|null | null | **Memory and Pressure v2.4.3.** Pending paradox popup for the renamed `commitment_paradox` hard stop. Legacy `alliance_paradox_popup` remains accepted on load and is migrated to this canonical field. |
| `peace_ratification_log` | list | [] | **Peace Deals BPH-D (landed).** Last 5 peace ratification summaries. Each entry: `{target_nation, previous_state, new_state, turn, war_duration_turns, war_outcome, territory_gained, territory_lost, gold_received, gold_paid, casualties_france, casualties_enemy, final_war_score, terms_ratified, political_aftermath, target_capital}`. Capped at 5 entries. Pre-BPH-D saves load with `[]` defaulted. |
| `war_objectives` | dict | {} | **Peace Deals WPS-A (landed).** Diplo-key → nation → objective record. Each record: `{type, declaring_nation, target_nation, target_regions, accumulated_ticking, created_turn, ticking_active, objective_met_turn, concluded_turn?}`. Types: conquest/subjugation/forced_alliance/defense/liberation. Liberation adds `vassal_nations`. Ticking caps at 25. Pre-WPS-A saves load with `{}` defaulted. **PC-R7 (ii) part 2 (S14 part 2, October 20, 2026):** a record may carry `declared_terms` — the war's ARTICLES declared with the objective (`declared_goals.py`, at most two): `[{kind: province|indemnity|client, from, region?, tag?, provinces?, alarm, declared_turn, settled?: taken|dropped, refund?, settled_turn?}]`; absent on every record written before the part (and on any declared with none). Saved and loaded DEEP (`copy.deepcopy` per record, so a saved copy never shares the list). |
| `alliance_origins` | dict | {} | **Peace Deals WPS-C (landed).** Diplo-key → `"forced"` or `"voluntary"`. Set on treaty ratification containing a `forced_alliance` clause; cleared when the diplomatic state drops below ALLIANCE, enters WAR, or becomes VASSAL. Drives the -10/turn forced-alliance relation drift in `process_diplomacy_turn` step 12a. Pre-WPS-C saves load with `{}` defaulted. |
| `diplomatic_commitments` | dict | {} | **Peace Deals WB-A (landed).** Stringified commitment-id → war bargain record dict. Each record carries `id`, `type`, `promiser`, `beneficiary`, `target_enemy`, `entry_term`, `claim_term`, `status`, `source_pair`, `cooldown_key`, lifecycle timestamps, and terminal-state fields. **Imperial Settlement Slice A3 (landed)** adds three war-instance snapshot fields populated by `create_war_bargain_commitment` when an active war_instance covers the (promiser, target_enemy) pair: `war_id` (rewritten on merge to point to the surviving instance via `_rewrite_absorbed_war_id_in_bargains`), `side_at_creation` (`"attackers"` / `"defenders"` / `None`; **PRESERVED through merges** per spec §11.3 line 1573), and `side_leader_at_creation` (nation name at bargain birth; **also preserved through merges**). Pre-A3 records default those fields to `None` via `dict.get()` semantics — no migration needed. Pre-WB-A saves load with `{}` defaulted. |
| `archived_diplomatic_commitments` | list | [] | **Peace Deals WB scale hardening (landed).** Terminal war bargain records moved out of `diplomatic_commitments` after a 10-turn grace period. Each archive entry preserves the bargain record and adds `archived_turn` plus `archived_commitment_id`. Pre-hardening saves load with `[]` defaulted. |
| `next_commitment_id` | int | 1 | **Peace Deals WB-A (landed).** Monotonic commitment-id allocator. Pre-WB-A saves load with `1` defaulted. |
| `next_join_opportunity_id` | int | 1 | **Peace Deals WB-C (landed).** Monotonic join-opportunity-id allocator. Pre-WB-C saves load with `1` defaulted. |
| `war_entry_reroll_memory` | dict | {} | **Peace Deals WB-C (landed).** Reroll-key (`"{beneficiary}\|{named_enemy}\|{request_type}\|{turn}"`) -> `{score_inputs_hash, counter_bargain}` for deterministic counter-bargain reroll. Cleared when the score-input hash changes between evaluations. Pre-WB-C saves load with `{}` defaulted. |
| `pending_ally_entry_opportunities` | list[dict] | [] | **Peace Deals WB-C (landed).** Queue of unresolved ally-entry join opportunities surfaced by `build_declaration_preview()`. Each carries `id`, `beneficiary`, `named_enemy`, `request_type`, `promiser`, `origin_episode_id`, nested `war_entry_score`, `hard_blocks`, and optional `counter_bargain` for the 25-49 band. Consumed by the ally-entry review flow or `resolve_join_opportunity()`. Pre-WB-C saves load with `[]` defaulted. |
| `next_war_instance_id` | int | 1 | **Imperial Settlement Slice A1 (landed).** Monotonic allocator for `war_id = f"war_{n}"` per `WAR_SETTLEMENT_ALLY_PARTICIPATION_SPEC.md` §7.2. A2 declaration / cascade / direct-entry seams call `_allocate_war_id` and increment this counter; never derive ids from turn / sides / `diplo_key`. Pre-A1 saves load with `1` defaulted. |
| `war_instances` | dict | {} | **S13e part 2 (October 16, 2026):** two optional keys per record — `offer_history` (list; one entry per dictated letter sent on the instance: `{turn, proposer, recipient, channel: "bilateral"|"settlement", tier, label, summary, ask_gold, outcome: "sent"|"refused"|"lapsed", answered_turn}`; PC-R3's ratchet reads it; **T0-D GR-61 (November 7, 2026): capped** — `ai_diplomacy.OFFER_HISTORY_CAP` (24), trimmed by `trim_offer_history` on each write, which keeps the last 24 entries plus, wherever older, each pair's latest two refused/lapsed letters, its latest answer by turn and each pair-and-channel's latest unanswered letter; a longer list in an older save is trimmed at its next letter) and `truce_sureties` (dict keyed by diplo key: `{gold_per_turn, from, to, loser, victor, held: [regions], turn}` — the sureties filed at the armistice's ratification; PC-R2's dictated exit reads it). Pre-part-2 saves read both absent. **Imperial Settlement Slices A1 + A2 + A3 (landed).** Active war-level container records keyed by `war_id` per spec §7.1. Each record carries `created_turn`, `created_sequence`, `originator`, `origin_target`, `origin_diplo_key`, `objective_keys`, `active_diplo_keys`, `resolved_diplo_keys`, `diplo_key_meta` (per-pair `pair_status` of `war`/`armistice`/`resolved`), side leaders + `leader_source_by_side`, `attackers`/`defenders`/`side_by_nation`, `active_participants` + `participant_meta`, `separate_peaced`, `war_bargains`, and terminal `ended_turn`/`end_reason`. A2 wires every WAR seam to allocate / reuse via `ensure_war_instance_for_pair`. **A3** owns the transitive merge transaction (`merge_war_instances` consolidates connected components, picks oldest `created_sequence` as survivor, unions participant/pair/episode/objective_keys data, runs side-scoped leader replacement, rewrites absorbed `war_id` on `diplomatic_commitments` + `pending_dispatch_events`, and asserts `assert_war_instance_invariants(..., context="post_merge")` always-on). A3 also stamps `participant_meta[nation].exited_turn` + `exit_path = "eliminated"` on elimination via `mark_participant_eliminated_in_all_wars`, and stamps `ended_turn` + `end_reason = "all_pairs_resolved"` when the last active pair resolves. Transient `war_instances_by_leader` / `war_instances_by_participant` indexes are NOT serialized; they are rebuilt lazily after load via `invalidate_war_instance_indexes()` + dirty-flag rebuild. Pre-A1 saves load with `{}` defaulted. |
| `archived_war_instances` | list[dict] | [] | **Imperial Settlement Slices A1 + A3 (landed).** Terminal `war_instance` records moved out of `war_instances` after the §7.5 10-turn retention window (`ARCHIVE_RETENTION_TURNS = 10`). A3 wires the active→archived transition: `archive_terminal_war_instances(world)` runs once per turn at the start of `_advance_turn_internal`, deep-copying every `(current_turn - ended_turn) >= 10` instance into this list and removing it from active `war_instances`. Each archived entry preserves the original record (including `ended_turn` / `end_reason`). Archived `war_id`s remain valid references for ledger / log readers; the post-merge invariant treats them as resolved (not absorbed). Pre-A1 saves load with `[]` defaulted. |
| `reparations_cooldown` | dict | {} | **Memory and Pressure v2.4.3 (B-B7 — landed).** Pair-key (sorted `"A\|B"`) -> turn number at which Make Amends (spec §8.6.1) is next available for that pair. Absent / `0` = immediately available. Shared cooldown across the standard variant (live) and the grievance variant that ships with B-B4. |
| `anti_renewal_cooldown` | dict | {} | **Memory and Pressure v2.4.3 (B-B4 — landed).** Pair-key (sorted `"A\|B"`) -> turn number at which new ALLIANCE / DEFENSIVE_ALLIANCE ratification is available again for that pair after a `call_to_arms_refused_defensive` episode per spec §8.8.7. Absent / `0` = no block. Default authored window is 15 turns. Gated by `diplomacy.is_anti_renewal_active` in `calculate_acceptance`; NON_AGGRESSION / OPEN_BORDERS / PEACE proposals are unaffected. Pre-B-B4 saves load with `{}` defaulted. |
| `oathbreaker_posture` | dict | {} | **Memory and Pressure v2.4.3 (DG-4 completion audit - landed).** Nation-keyed posture store for repeated defensive-call refusals. Each record tracks posture start/expiry, refusal count, and source episode lineage. Active records mechanically block incoming ALLIANCE / DEFENSIVE_ALLIANCE acceptance through `diplomacy.is_oathbreaker_auto_reject_active`; missing or expired records behave as `{}`. Pre-DG-4-completion saves load with `{}` defaulted. |
| `call_to_arms_loyalty_bonds` | dict | {} | **Memory and Pressure v2.4.3 (DG-4 completion audit - landed).** Nation-keyed list of costly-honor loyalty-bond records emitted by `call_to_arms_honored_costly`. Records preserve honorer, ally, turn, episode id, relation bonus, and expiry metadata for future UI/AI consumption. Pre-DG-4-completion saves load with `{}` defaulted. |
| `cascade_profile` | dict | direct-only DG-4 defaults | **Scale Readiness DG-4 amendment (landed).** Authored direct-only cascade settings consumed by call-to-arms resolution and DG-4 severity/cooldown helpers. Includes `mode`, `qualifying_treaty_states`, `include_vassals`, event-family names, `impossibility_threshold`, `defensive_refusal_severity_multiplier`, `oathbreaker_posture`, and `anti_renewal_window_turns`. Missing saves load with the default direct-only profile. |
| `coalition_popup` | dict\|null | null | **Session 8A.** Pending coalition popup data for Godot frontend. Set by coalition formation, cleared after read in /command response. |
| `diplomatic_sabotage_popup` | dict\|null | null | **Session 8A.** Pending Talleyrand sabotage popup data. Set by sabotage discovery, cleared after read in /command response. |
| `vassal_rebellion_imminent_popup` | dict\|null | null | **Session 8A.** Current vassal rebellion warning popup (popped from list). Set by loyalty check, cleared after read in /command response. |
| `vassal_rebellion_imminent_popups` | list[dict] | [] | **V2-90.** Queue of vassal rebellion popups. Multiple vassals can trigger simultaneously. Auto-pops to singular field in _include_popup_passthroughs. |
| `talleyrand_redemption_popup` | dict\|null | null | **Session 8C.** Pending Talleyrand redemption popup. Set by trust<=20 check, cleared after read in /command response. |
| `diplomatic_objection_popup` | dict\|null | null | **Session 8C.** Pending diplomatic objection popup. Set by pre-proposal objection, cleared after read in /command response. |
| `incoming_proposal_popup` | dict\|null | null | **Session 8C.** Pending AI proposal popup data. Set by deliver_ai_proposal, cleared after read in /command response. |
| `incoming_settlement_offer_popup` | dict\|null | null | **Aug 2026 health-check audit.** The auto-show card for an unopened incoming settlement offer — the one PopupQueue slot that previously had no serialization pair (the offer survived in the mailbox; the card did not). Property-backed on the queue like its siblings. |
| `diplomatic_trust_applied` | dict | {} | **V2-16.** Per-turn cap tracking for diplomatic trust changes. {marshal_name: amount_applied}. Cleared at start of each turn. Replaces dynamic attrs that didn't survive save/load. |
| `last_advanced_turn` | int | 0 | **R20.** Idempotency guard for advance_turn(). Stores the pre-increment turn number of the last successful advance_turn call. Prevents double-processing (double income/attrition) on retry after crash. |
| `ai_stagnation_turns` | dict | {} | **Enemy AI.** Per-marshal stagnation counter. Keys: marshal name. Values: int (consecutive turns with no action). At 2+, AI forces aggressive fallback. Decrements on action taken. |
| `ai_attack_futility` | dict | {} | **Enemy AI.** Per-target-pair attack futility counter. Keys: "attacker\|defender". Values: int (consecutive failed attacks). At 2, AI avoids that target. Decays per turn. |
| `last_redemption_turn` | int | 0 | **Diplomatic defiance.** Turn when last Talleyrand redemption event fired. 5-turn cooldown between redemption events. |
| `active_battles` | dict | {} | Currently ongoing battles |
| `battle_history` | list | [] | Completed battle records |
| `battles_this_turn` | list | [] | Battles this turn (Phase 5.2). **NOT cleared by `load_game` (REV-F1, Aug 31, 2026)**: the glorious charge's V2-2 gate reads it to refuse a second engagement of the same pair in one turn, so wiping it bought the player a free extra 2× charge for the price of a save and a load — measured through the typed command path. It also feeds cannon-fire detection, vassal loyalty and the war-score reader. Cleared at the real turn boundary by `clear_turn_battles`. |
| `base_nation_actions` | dict | world-scoped | **EC-0.** Per-nation BASE action points, snapshotted at construction (`build_europe_nation_actions`/`build_default_nation_actions` or a scenario's own `nation_actions`). `advance_turn` resets `nation_actions` from this each turn before treaty AP clauses apply. from_dict defaults to the loaded `nation_actions` when absent (pre-fix saves / fresh scenarios). |
| `command_history` | list | [] | Last 50 parsed commands (sliding window). Each entry: `{raw_input, marshal, action, target, turn}` (+ `relayed: true` — CR-7-3, Sept 22 2026 — when the client sent a relayed compound tail UNCHANGED from its fill; the CR-7-8 queue re-open instrument, optional, absent otherwise). Recorded in BOTH mock and live modes (CR-4). Feeds the live LLM repetition prompt AND CR-4 context carryover ("again"/"same target"/"him"/"there"/"not you, X"). `target` added CR-4. Round-trips as a shallow dict-copy list — no per-field schema enforcement. ⚠ `WorldState._pending_relay` (CR-7-3, the tail waiting behind a question) is TRANSIENT BY CONTRACT — never in `to_dict`, cleared at the turn boundary; a serialized relay would be the retired cross-turn queue in disguise. |
| `event_log` | list | [] | Structured game event history. Each entry is a dict with `type`, `turn`, and event-specific fields. Accumulates across full game, never cleared. Used by Campaign Log, Gazette. DG-4 `call_to_arms_refused_defensive` entries may include `coalition_threat_partners_at_refusal` and `severity_factors`; these are event payload fields, not separate top-level save keys. Future Ally Participation `settlement_summary` entries store one common-peace log record with `war_id`, `terms_summary`, and structured `participant_reactions`, not one event per participant. **IQ-5 (Sept 14, 2026):** `battle` entries from a coordinated battle also carry display-only `attacker_field_before` / `defender_field_before` (int, each side's summed participant strength before the resolve — the campaign log's casualty clamp reads it first) and `attacker_participant_losses` / `defender_participant_losses` (list of `{marshal, casualties, strength_before}` — the morning dispatch's `own_mauled` names the man who bled). Stamped only with `CombatExecutor.BOTH_SIDES_NAME_THEIR_SCOPE` up; every reader falls back when they are absent, so pre-IQ-5 saves render exactly as before. **IQ-5 review round (Sept 16, 2026):** a `battle` entry whose LONE side the rubble rule or the overkill cap destroyed also carries display-only `attacker_applied_casualties` / `defender_applied_casualties` (int — the loss actually applied, which the campaign-log one-liner prefers on that side); the `*_participant_losses` casualties are the REALISED loss (share + rubble). The mechanical `attacker_casualties` / `defender_casualties` never move. **F6 (row EP, Sept 25, 2026):** `jealousy_resolved` entries carry `location` (str — the battle region for a battle-time resolution, `""` otherwise; display-only, read by `jealousy.settled_once_clause` for the reopened card's first line; absent on pre-F6 entries and read as `""`). **S14E-D13 (S14f p3, October 25, 2026):** `diplomatic_downgrade` entries carry `relation_cost` (int — what the downgrade took off the actor's relation with every other court: 5 on the two treaty steps, 0 below) and `player` (str); the AI's downgrade logs one too now (`execute_downgrade` is the one road). A pre-D13 entry reads 0 / `"France"`. **S14G-1 / S14G-D1 (S14h part 1, October 26, 2026):** a `region_captured` entry for a LIBERATION (an ally's or client's ground retaken from an enemy and handed back at once) carries `method: "liberated"`, `liberated_to` (the home court's key) and `capital: true` when the province is that court's capital; the `battle`, `conquest`, `glorious_charge` and `move` entries of such a capture carry `liberated_to` (and the display-only `liberated_to_name`, the court as printed); the capture result's `capture_choice` may read `"liberated"`. Absent on every conquest and on every pre-S14h entry. **S14h part 2 (October 26, 2026):** `region_captured` is unchanged; `blockade_begins` entries carry `cause` (str — the broken Descent camp or the closed Strait window that sent the squadrons back; absent on a plain beginning, S14G-32) and `blockade_broken` entries carry `cause` (str — the peace, the recall home or our own line, the player's lift only; absent before S14h and on an AI court's lift, S14G-X154) and a new `pool_left` event / dispatch beat names a pooled partner whose sail no longer count (S14G-M5); `evacuation_granted` entries read their `treaty` word off the pair's live state when absent ("truce", "peace" or the new "accord", S14G-21). **Row FUN, FUN-5 (December 12, 2026):** `strait_open` / `strait_shut` entries carry `kind` (`"strait"` or `"voyage"`), `strait` (the strait's name, `""` on a voyage) and `sea` (the sea id) — display-only, read by the campaign log's one-liner ("The Bosphorus is closed to our armies — the Ottoman fleet holds the Black Sea"); an entry logged before FUN-5 carries the pair and the coverer alone and reads as "The A–B crossing" and "the water". |
| `notifications` | list | [] | Pending notification alerts. Each entry: `{id, type, priority, title, message, turn_created, details}`, plus `base_title` / `repeat_count` (PC-9 repeat collapsing) and `turn_refreshed` (**UX23-A**, Aug 23 2026). **DDB-46 (Pre-Deploy S13b part 4, October 19, 2026):** a one-shot EVENT type (`notifications.EVENT_NOTICE_TYPES`) carries `expires_after_turn` (int, its turn) and is retired by the advance once that turn has passed (`NotificationCollector.retire_aged_events`); a row without it (every state card, and every pre-part-4 save's rows) stands until dismissed, as before. **DDB-X6** adds the HIGH event type `naval_state_changed` (`details.kind`: `blockade_begins` / `blockade_lifted` / `window_open` / `window_shut` / `window_open_against_us`). Persists until player dismisses. Serialized via `NotificationCollector.to_list()/from_list()`. Commitments notices carry §8.1 routing metadata in `details` (`template_key`, `icon`, `label`, `speaker`, `review_target`, `review_label`); the two reward-rail notices (`dotation_expectation` / `dotation_erosion`) add `marshal`, `route_id` and the **UX23-A** one-click keys `action_command`, `action_label`, `action_detail`. All of those are display-only (GR6) — nothing reads them back into a mechanic — but they DO land in the save, so a loaded row renders the caption it was written with. `turn_refreshed` is absent from pre-UX23-A saves and falls back to `turn_created` (`NotificationCollector._currency`), so an old campaign sorts and evicts exactly as it did before the field existed. ⚠ **FA-S15-2** (Sept 6, 2026) adds the CRITICAL type `save_failed` — raised when the autosave cannot be written, retired on the next successful save. Until DD-C its `message` carried the raw OS error VERBATIM, which on a permissions or disk failure included a user filesystem path that then persisted into every later save file. **DD-C (Pre-Deploy S7b, October 12, 2026):** `details.detail` and the message's tail are the save path's own authored sentence (`save_manager.SaveError.reason` — "The disk is full. Free some space and save again."; the OS's words at most, never a path), and a second title marks a failed Final save ("The campaign's Final save could not be written"). A save written before DD-C still carries the old raw text on a standing row; it is display-only and is retired by the next successful save as before. |
| `headline_lead_memory` | dict | {} | The morning dispatch's front-page memory (PC-7's lead streaks and the realm line's last-told titled count, `realm.titled`). **DDB-53 (Pre-Deploy S13b part 4, October 19, 2026):** `realm.names` — the titled provinces' names, remembered with the count, so the realm line names the title lost ("down from 41 (Vienna lost)"); absent on older saves, whose next morning names nothing and remembers the names from then on. Display-only (GR6). |
| `last_bankruptcy_notification_tier` | int | 0 | Last bankruptcy tier for which a notification was fired (0-3). Prevents per-turn spam. Resets to 0 when bankruptcy ends. |
| `eliminated_nations_notified` | list | [] | Nation names already notified as eliminated. Prevents per-turn spam. Serialized as list, deserialized to set. |
| `last_morning_dispatch` | dict | {} | Last morning dispatch dict for dispatch re-read screen (Session A). Stored by `build_morning_dispatch()`. Contains turn, situation, marshals, intelligence, turn_events, berthier_note, diplomatic_events. All primitives, no circular refs. **Row EP F1 (Sept 23, 2026):** no new field — a campaign is now BORN with it filled (the boot briefing, `build_morning_dispatch(world, boot=True)`, built by `main._ensure_first_morning` at creation and on `/load` of a save without one), and the boot briefing alone carries a `today` dict (`orders`, `doors`, `cabinet`). `situation.enemy_regions_are_at_war` (Europe only) says the region count is the courts at war. A pre-F1 save with `{}` loads unchanged and is given the boot briefing at `/load`. |
| `pending_dispatch_events` | list | [] | **Session 8D.** Queue of diplomatic dispatch events awaiting delivery. Each entry: `{type, template_vars, fog_rule}`. Cleared at start of `advance_turn()`, consumed by `build_morning_dispatch()`. DG-4 witness rows retain individual `episode_id` entries in this substrate; presentation collapses same-episode witness rows when building dispatch output. |
| `coordination_tutorial_shown` | bool | false | Whether the first-time coordination tutorial has been shown (Session 66). Set to true after first player combined arms attack. |
| `opening_attack_guidance_shown` | bool | false | Once-per-campaign latch for Berthier's first-hour opening guidance (the Ney-at-Belgium vs Wellington-at-Waterloo opener on the legacy fixture world) — set true when the card is surfaced on a DIRECT player attack; a standing or autonomous order never flips it (S14D-X1, October 23, 2026). Row added by S14D-X24 (it was missing). |
| `delegation_hint_shown` | bool | false | CR-5 (§6.7): whether the once-per-campaign delegation discoverability hint has fired. Set true the first time the player issues a delegation verb ("deal with X"). |
| `commission_hint_shown` | bool | false | **PT-J4 "The Bench Speaks."** Once-per-campaign latch for the first-affordable commission notification — set true the first turn the treasury covers a bench commission the executor's own gate (`check_commission`) would grant. |
| `nation_starting_regions` | Dict[str, list] | {} | Starting regions per nation at game start, used by AI homeland defense. Key: nation name, Value: list of region names. Empty dict for legacy saves. |
| `intel` | dict | {} | Map of region_name -> RegionIntel. Fog of war intel store. Empty dict for backward compat (old saves populate via `calculate_visibility()` on load). |

### Pending Imperial Settlement WorldState Fields

These fields are specified for `WAR_SETTLEMENT_ALLY_PARTICIPATION_SPEC.md` v1.21 but are not live until their implementation slices land. They should be added to `WorldState.to_dict()` / `WorldState.from_dict()` with the listed defaults in the owning slice. Slice A1 owns `next_war_instance_id`, `war_instances`, and `archived_war_instances` as part of the foundation gate before any behavioral settlement work starts.

| Field | Type | Default | Owning slice |
|-------|------|---------|--------------|
| `next_war_instance_id` | int | 1 | Slice A: monotonic war-instance allocator; `war_id = "war_{next_war_instance_id}"`, stored as `created_sequence`, then incremented. |
| `war_instances` | dict | {} | Slice A: active/recent political war containers keyed by `war_id`, grouping existing pairwise war state through pair keys, leaders, participant episodes, objective references, and terminal metadata. |
| `archived_war_instances` | list[dict] | [] | Slice A: compact terminal war records moved out of `war_instances` after the 10-turn live retention window. |
| `war_contribution_scores` | dict | {} | **Slice B1 + B2 + B3 (landed).** Episode-scoped contribution store keyed by `war_id` then by nation. Each per-nation record carries `current_episode_id`, `episodes` (dict of `episode_id` → `{joined_turn, exited_turn, battle, occupation, staying_power, support, total}` plus B3 staying-power counters `staying_power_credited_turns`, `last_staying_power_turn`), `historical_total`, plus B2 emitter dedupe state: `seen_occupation_event_ids: list[str]`, `seen_support_event_ids: list[str]`, and `support_caps: {access: int, supply: int}` (per-`(war_id, supporter, support_kind)` raw cap of 5 per spec §9.2 line 674; re-entry into the same `war_id` does not reset the cap). Episode ids follow the canonical `{nation}_{war_sequence}_{episode_index}` form. B1 ships the data shape, episode helpers, share/standing math, the §9.6 old-record adapter, and the §8.2 standing classifier. B2 ships `accrue_battle_contribution` (called BEFORE the 1000-casualty war-score gate), `detect_battle_theater` (one-hop adjacency), `accrue_occupation_event` + `emit_capture_occupation_event` (enemy_region_captured 20 / enemy_capital_captured 40 / allied_region_restored 15 / liberated_region_restored 15 / treaty_transfer 0), `accrue_support_event` (gold|subsidy //100, ap *5, manpower //500, access|supply 1/turn capped at 5) with episode-id dedupe, plus `resolve_british_subsidy_war_id` (deterministic war attribution: unique_eligible / matching_coalition_target / highest_overlap / oldest_sequence / unattributed_subsidy). Wired call sites: `world_state.capture_region` (occupation), `world_state._ratify_treaty` (gold_lump support + territory_cede `allied_region_restored` + liberation `liberated_region_restored`), `world_state._process_treaty_clauses` (per-turn gold/manpower/AP), `coalition._process_british_subsidy` (subsidy). B3 wires `_open_contribution_episode_for_participant` / `_close_contribution_episode_for_participant` into every WAR-entry / exit seam in `settlement_helpers.py`, adds `accrue_staying_power_for_war` / `accrue_staying_power_all_wars` (+5/turn capped at 10 turns / 50 raw, idempotent per `(war_id, nation, current_turn)`) wired as step 7b in `process_diplomacy_turn`, and routes `cleanup_war_end(conclude_objectives=True)` through `resolve_pair_to_resolved` so PEACE outcomes close the contribution episode. Pre-B1 saves load with `{}` defaulted; pre-B2 saves load without the new dedupe / cap fields and they default empty on first emission; pre-B3 saves load without `staying_power_credited_turns` / `last_staying_power_turn` and the per-turn helper sets them on first invocation. |
| `archived_war_contribution_scores` | dict | {} | **Slice B3 (landed).** Compact per-nation totals from `war_contribution_scores[war_id]` once the owning `war_instance` clears the 10-turn retention window in `archive_terminal_war_instances`. Keyed by `war_id`; each entry carries `archived_turn` and `per_nation_totals[nation]` with `battle`, `occupation`, `staying_power`, `support`, `material_total`, `total`, `episode_count`, `first_joined_turn`, `last_exited_turn`, and `historical_total`. Episode detail is intentionally dropped (spec §9.5 line 178). Pre-B3 saves load with `{}` defaulted. |
| `ai_settlement_cooldowns` | dict[str, int] | {} | Slice C2 + SC-5 reversal: common-peace AI anti-spam cooldowns AND the AI settlement-offer producer per-`war_id` cooldown (next-allowed turn). After SC-5 commit 1 (`2a1f9d7`) the producer in `ai_diplomacy.process_settlement_offer_phase` writes `cooldowns[war_id] = current_turn + SETTLEMENT_OFFER_COOLDOWN_TURNS` after each offer; survives save/load so cooldowns persist across sessions. Separate from bilateral proposal cooldown namespaces. |
| `settlement_terms_requests` | dict[str, dict] | {} | **SC-30 / Slice G1 (landed July 2, 2026).** The Request Terms lifecycle store, keyed by `war_id`. Each entry: `{"status": "requested"|"granted"|"refused", "requested_turn": int, "resolved_turn": int|null, "resolve_reason": "" | "terms_granted" | "offer_already_available" | "winning_side_refuses" | "war_changed", "cooldown_until_turn": int, "answering_leader": str}`. Written by `DiplomaticExecutor._execute_request_terms` (1 DP); resolved each AI phase by `ai_diplomacy._resolve_settlement_terms_requests` — a GRANT emits a real `incoming_settlement_offer` tagged `requested_by_player: true` through the shared producer emission and writes BOTH cooldowns; a court refusal (`get_war_score_for(answering_leader, player) >= REQUEST_TERMS_REFUSAL_WAR_SCORE`) voices through `settlement_request_terms_refused_court` and quiets the periodic producer for the same window. Pre-G1 saves load with `{}` defaulted. |
| `ally_petition_state` | dict[str, dict] | {} | **Slice H (landed July 3, 2026).** Ally petition resolution state, keyed by `f"{war_id}|{ally}"`. Each entry: `{"last_petition_turn": int, "cooldown_until_turn": int, "declined_types": [str], "granted_types": [str]}`. Written by the `settlement_offers` Slice H handlers (`grant_ally_petition_clause` / `decline_ally_petition` / `honor_bargain_in_settlement` — any resolution stamps the 5-turn `ALLY_PETITION_COOLDOWN_TURNS` absolute cooldown; queueing stamps `last_petition_turn` only); read by the Slice H petition finders' cooldown gate. Decline memories ride the existing `settlement_memories` store (`memory_type="petition_declined"`, expiring) — no parallel store. Pre-Slice-H saves default to `{}`. |
| `pending_settlement_dialogues` | list[dict] | [] | Slice C2 + SC-5 reversal commit 1/2: settlement-owned producer staging list for `incoming_settlement_offer` entries written by `ai_diplomacy.process_settlement_offer_phase` and for legacy locked `settlement_confirm` payloads. After SC-5 commit 2 (May 17, 2026) the `promote_pending_settlement_offers(world)` helper drains `incoming_settlement_offer` entries into the dialogue_manager mailbox queue (idempotent across save/load); the drain runs once per turn after the producer, and once per `/mailbox` / `/pending_envoy` / `/mailbox/activate` request so save-loaded saves drain cleanly. Each `incoming_settlement_offer` entry carries `offer_id` (stable `settlement_offer:{war_id}:{turn}:{seq}`), `war_id`, `proposer_nation`, `proposer_side`, `accepting_side`, `accepting_leader`, `covered_enemy_participants`, `settlement_terms`, `turn_created`, and (PC-R4, S13e part 3) `left_at_war` — the covered courts the letter left their war because their own rows refused it (absent on older entries). |
| `pending_settlement_drafts` | *(removed — CH-3, June 10, 2026)* | — | **Deleted field.** The legacy war_id-keyed draft store is gone; `pending_settlement_drafts_by_key` is the ONE draft store. `from_dict` migrates an old save that carries a draft ONLY under this key into the scoped store (keyed `compute_settlement_draft_key(war_id, None, [])`, which the war-prefix reopen fallback restores), then ignores the key. New saves never write it. |
| `pending_settlement_drafts_by_key` | dict[str, list[dict]] | {} | **SC-5R-1 scoped draft store; PF-2 made it the reopen store; CH-3 (June 10, 2026) made it the ONE draft store — the legacy `pending_settlement_drafts` is deleted everywhere (writers, end-turn discard notices, war-merge re-key, ratify/back-out cleanup).** Authored settlement draft clauses keyed by `compute_settlement_draft_key(war_id, selected_target_nation, covered_enemy_participants)` (`settlement_draft:{war_id}:{selected}:{scope_hash}`). Written by `save_scoped_settlement_draft` on every restage/suspend; read by `load_scoped_settlement_draft` with the PF-2 fallback chain (exact key → `(war, target)` prefix → war prefix, most recent wins). End-turn discard notices (SC-28) now derive from this store (one notice per war, the most recently saved entry — the draft a reopen would have restored). War-instance merge re-keys absorbed-war entries to the surviving war id (survivor wins on exact-key collision). Clauses are the canonical settlement clause dicts; **GT-Slice-1 (Guided Terms §3.5, landed June 10, 2026) adds the optional `authored_by` clause field** (`"player"` = hand-authored via the guided demand verbs or hand-set magnitude; absent = Talleyrand-suggested baseline/seed) — registered as an optional key on every `CANONICAL_CLAUSE_TYPES` entry, it rides these plain-dict stores and the staged dialogue payload through save/load unchanged and drives the §3.5 dial-protection rule. Old saves default to `{}`; untagged clauses keep full legacy dial semantics. |
| `pending_settlement_draft_notices` | list[dict] | [] | **Settlement UI Cleanup SC-28 / G2-Slice-6 (landed).** One-shot player notices for non-empty settlement drafts discarded at end turn. Each entry carries `war_id`, `turn_discarded`, `draft_clause_count`, `selected_target_nation`, and `message_display`; notices survive save/load until `build_base_response` drains them once through `drain_settlement_draft_notices()`, then clear. They never restore a discarded draft or permit ratification from stale data. Old saves default to `[]`. |
| `settlement_route_seq` | dict[str, dict[int, int]] | {} | **Settlement UI Cleanup G2-Slice-3 SC-14c (landed).** Per-`war_id`, per-turn settlement route sequence used to produce stable `settlement:{war_id}:{turn}:{seq}` route ids. The staged dialogue mints the id; reaction event, dispatch, ledger, notification meta, and result feedback consume it verbatim. Serialized keys may round-trip through JSON strings and must be normalized back to integer turn keys on load; old saves default to `{}`. |
| `settlement_reopen_attempts` | dict[str, dict[int, int]] | {} | **Settlement UI Cleanup G2-Slice-3 SC-14b (landed).** Per-`(war_id, turn)` reopen attempt counter. Attempts 1..3 may reopen when the target is valid; the next attempt returns `must_reopen=False` with the SC-14b "We cannot reopen this settlement review - choose from war detail" copy. The counter resets at every `world.advance_turn` because a new turn can legitimately change war eligibility, acceptance, participants, or hard stops. Old saves default to `{}`. |
| `recurring_settlement_payments` | list[dict] | [] | **Settlement UI Cleanup G2-Slice-9 SC-33 / DWL-SET-SC33 (landed).** Active recurring `gold_per_turn` obligations ratified through settlement. Each record: `{payment_id: str, from: str, to: str, amount_per_turn: int, turns_remaining: int, total_turns: int, war_id: str, ratified_turn: int, settlement_route_id: str, source_clause_index: int, surety_regions: list[str]}` (`surety_regions` — S13e part 2, October 16, 2026: the ceder's provinces held until paid, returned to it at natural completion; `[]` on every older record). `payment_id` is `f"recurring_gold:{from}:{to}:{ratified_turn}:{seq}"` where `seq` is a per-ratified-turn monotonic counter so multiple obligations created on the same turn remain distinct. Processed once per income phase by `process_recurring_settlement_payments` after vassal tribute and before bankruptcy check: transfers `min(amount_per_turn, payer_balance)` from payer to recipient (never negative), decrements `turns_remaining`, emits `settlement_recurring_gold_paid` / `settlement_recurring_gold_partial` dispatch events as appropriate. On `turns_remaining == 0` the record is removed and a `settlement_recurring_gold_completed` event is queued. Cancellation conditions (record removed, `settlement_recurring_gold_cancelled` event queued): payer eliminated (no active regions outside vassalage; legacy absence from `nation_gold` remains a fallback), payer vassalized (present in `world.vassals`), recipient eliminated, renewed war between payer and recipient (active WAR/ARMISTICE in `diplomatic_states`). Pre-G2-Slice-9 saves default to `[]`. |
| `respected_estates` | list[dict] | [] | **W6-8 The Spoils of War (landed July 10, 2026).** Titles the conqueror chose to HONOR on occupied estate soil. Entries `{region, marshal, nation, respecter}` — `nation` = the estate-holder's nation, `respecter` = the occupying nation that made the choice. A LIVE entry (respecter still controls the region, the estate still on the marshal's `dotation_regions` rolls) keeps the estate out of the ES-7 prune, keeps it counting toward the marshal's satisfaction (`dotation.get_satisfaction`), and grants the respecter a +5 acceptance term with the holder's nation (`dotation.respected_estate_mod`, cap one per nation, consumed in `calculate_acceptance`). Pruned by `dotation.prune_respected_estates` at turn advance. The estate CAPTURE choice itself rides `pending_capture_choice` with `stage: "estate"` plus a `dialogue_id` minted from the dialogue manager's W6-0 counter (`mint_dialogue_id`), so the pending dict and the id counter round-trip together. Pre-W6-8 saves default to `[]`. |
| `settlement_memories` | dict | {} | **Slice D1/D2 (landed).** Per-pair settlement memories keyed by `f"{actor}|{subject}"`, value list of memory dicts `{actor, subject, memory_type, episode_id, turn, expires_on_turn, payload}`. `memory_type` ∈ {`they_chose_us` (durable), `settlement_gratitude` (10-turn transient, refreshable, gates `settlement_gratitude_mod` acceptance hook), `sold_out_by_war_leader` (10-turn transient, refreshable, payload includes burdens / leader / severity_score / relation deltas), `settlement_context` (durable, attaches standing_share / severity / cross_war context for ledger), `settlement_shut_out` (durable mirror of the same-name `betrayal_history.grievance_flags` entry), `punitive_settlement` (durable — **AI Intent Stage E AI-5b(i), landed July 31, 2026**: written at all three ratify seams (`settlement_ratify`, `settlement_third_party`, `WorldState._ratify_treaty`) via `emergent_designs.record_punitive_cessions` when one signing strips a court of its capital or >= 2 provinces, actor = plurality receiver, payload {provinces, author}; read by the emergent-design promotion poll and the volte-face foreclosure — a partition is never forgotten)}. Per-turn pruning runs in `prune_expired_settlement_memories` from `world.advance_turn`; durable records (`expires_on_turn` is `None`) are never auto-pruned. Negative acceptance penalties remain on `betrayal_history[pair]["grievance_flags"]` per spec §14.1 line 1449. |

Reserved future `event_log` payloads:

```json
{
  "type": "settlement_summary",
  "turn": 24,
  "war_id": "war_12",
  "covered_enemy_participants": ["Austria", "Bavaria"],
  "terms_summary": ["territory_cede:Saxony->Prussia"],
  "route_id": "settlement:war_12:24:1",
  "acceptance_at_staging": {"total": 54, "threshold": 50, "band": "near_acceptable"},
  "acceptance_snapshot": {"total": 58, "threshold": 50, "band": "accept"},
  "participant_reactions": [
    {
      "nation": "Prussia",
      "standing_level": "consult",
      "reaction_type": "settlement_gratitude",
      "relation_delta": 5,
      "grievance_type": null
    }
  ],
  "warnings": []
}
```

---

## Marshal Format

```json
{
  "name": "Ney",
  "location": "Belgium",
  "strength": 72000,
  "starting_strength": 72000,
  "personality": "aggressive",
  "nation": "France",
  "spawn_location": "Paris",
  "movement_range": 2,
  "tactical_skill": 8,

  "skills": {
    "tactical": 7,
    "shock": 9,
    "defense": 4,
    "logistics": 5,
    "administration": 4,
    "command": 8
  },

  "ability": {
    "name": "Bravest of the Brave",
    "description": "...",
    "trigger": "when_attacking",
    "effect": "+2 Shock skill when attacking"
  },
  "biography": "The Bravest of the Brave. Charges before his orders are read...",

  "morale": 100,
  "orders_overridden": 0,
  "battles_won": 0,
  "battles_lost": 0,

  "trust": {"value": 75},
  "vindication_score": 0,
  "recent_battles": [],
  "recent_overrides": [],

  "redemption_pending": false,
  "trust_warning_shown": false,

  "dotation_regions": ["Swabia"],
  "expectation_grace_turn": -1,
  "expectation_covered_at_freeze": -1,
  "administrative": false,
  "administrative_strength": 0,
  "administrative_location": null,
  "pension": 0,
  "last_expectation_seen": 0,
  "expectation_steps": 0,
  "last_expectation_rise_turn": -1,
  "glory_rank_seen": 0,

  "relationships": {"Davout": -2, "Grouchy": 0},

  "co_location_turns": {"Davout": 3},
  "last_relationship_change_turn": {},

  "drilling": false,
  "drilling_locked": false,
  "drill_complete_turn": -1,
  "shock_bonus": 0,
  "strategic_combat_bonus": 0,
  "strategic_defense_bonus": 0,

  "precision_execution_active": false,
  "precision_execution_turns": 0,

  "strategic_order": null,
  "pending_interrupt": null,

  "in_combat_this_turn": false,
  "acted_this_turn": false,
  "last_combat_turn": null,
  "last_combat_result": null,
  "last_combat_location": null,

  "fortified": false,
  "defense_bonus": 0.0,

  "retreating": false,
  "retreat_recovery": 0,
  "retreated_this_turn": false,
  "_recovery_destination": null,

  "broken": false,
  "broken_recovery": 0,

  "stance": "neutral",

  "cavalry": true,
  "artillery": false,
  "moved_this_turn": false,
  "turns_in_defensive_stance": 0,
  "turns_fortified": 0,
  "cumulative_fortification_turns": 0,

  "counter_punch_available": false,
  "counter_punch_turns": 0,
  "counter_punch_ready": false,
  "iron_resolve_stacks": 0,
  "wounded_until_turn": 0,

  "holding_position": false,
  "hold_region": "",

  "recklessness": 0,
  "pending_glorious_charge": false,
  "pending_charge_target": "",
  "pending_charge_restrain_target": "",

  "attacks_this_turn": 0,

  "bombardments_this_turn": 0,

  "idle_turns": 0,

  "last_battle_turn": -1,

  "square_formation": false,
  "ai_square_cooldown": 0,

  "occupation_region": null,
  "occupation_turns_held": 0,
  "occupation_turns_required": 0
}
```

### Marshal Fields Reference

#### Core Identity
| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Marshal's name |
| `location` | string | Current region name |
| `strength` | int | Current army size |
| `starting_strength` | int | Original army size |
| `personality` | string | "aggressive", "cautious", "literal", "balanced" |
| `nation` | string | "France", "Britain", "Prussia", "Austria", "Saxony" |
| `original_nation` | string/null | Pre-vassalage nation. Cleared on rebellion. (Phase 1 R61) |
| `spawn_location` | string | Capital/respawn region |
| `movement_range` | int | 1 (infantry) or 2 (cavalry) |
| `tactical_skill` | int | Legacy skill rating 0-12 |
| `cavalry` | bool | Whether marshal commands cavalry |
| `artillery` | bool | Whether marshal commands artillery (mutually exclusive with cavalry) |
| `moved_this_turn` | bool | Whether artillery moved this turn (blocks attack, -25% defense) |
| `biography` | string | Marshal biography text for Marshal Management UI |

#### Skills (6-Skill System)
| Skill | Range | Description |
|-------|-------|-------------|
| `tactical` | 1-10 | Combat rolls, flanking bonuses |
| `shock` | 1-10 | Attack damage, pursuit effectiveness |
| `defense` | 1-10 | Defender bonus, retreat casualties |
| `logistics` | 1-10 | Supply range, attrition resistance |
| `administration` | 1-10 | Recruitment speed, desertion prevention |
| `command` | 1-10 | Morale management, discipline |

#### Game State
| Field | Type | Description |
|-------|------|-------------|
| `morale` | int | 0-100, affects combat effectiveness |
| `orders_overridden` | int | Times player insisted over objections |
| `battles_won` | int | Victories counter |
| `battles_lost` | int | Defeats counter |
| `days` | list of dict | **Row BA, session BA-5 "a marshal's days" (November 17, 2026; `BATTLE_DIORAMA_SPEC.md` §15.23; `backend/game_logic/battle_day.py` `_keep_his_battle` / `_keep_his_day`, ONE writer `Marshal.keep_day`).** The last six pitched battles he LED for the player, oldest first: `{name (the battle's name; a day's own), turn, place, against (the enemy lead's key), verdict ("won" / "lost" / "won on points" / "lost on points" / "drawn"), told (what told, in the table's words, or ""), shape (what kind of day it was, for a great battle fought in turns, or ""), our_loss, his_loss (ints), clashes? (int, a day's only)}`. Read by his card on the Generals screen (`marshal_overview._build_days`) and by NO rule of the game (`tests/test_ba5_the_finish.py::TestAMarshalsDays::test_no_rule_of_the_game_reads_the_record`). **Written ONLY while it holds something** (`Marshal.KEPT_ONLY_WHEN_HELD_FIELDS`; the precedent is `battle_days`): a marshal who has led no pitched battle on a served campaign carries no such key, so a save made by a campaign that never wrote one is byte for byte what it was before the field existed; an old save reads `[]`; `from_dict` keeps the last six. Written only on a campaign the game server holds (where a day of battle exists), for the player's own leads. Both field censuses read the declared tuple narrowly — an EMPTY `days` is owed no key, one that holds a day and is not saved is reported (`tests/test_ba5_the_finish.py::TestAMarshalsDays::test_the_field_censuses_still_see_a_day_that_is_not_saved`). |
| `seniority` | int | **Row MC "Mon Cousin" (November 17, 2026; `MARSHALATE_SPEC.md` §2.1, §5; `backend/game_logic/precedence.py`).** His seat on the list: the scenario's `seniority` for his nation (France's are the numbers of the 1804 list), seeded at the opening by `seed_the_book`; a commissioned marshal is seated after every baton already given. `0` = no authored seat (he ranks after the list, in roster order). Written ONLY when non-zero (`Marshal.KEPT_ONLY_WHEN_HELD_FIELDS`); an old save reads `0`. |
| `renown` | int | **Row MC.** His banked laurels: every laurel he wins is added for good (`precedence.bank_renown`, from the one glory chokepoint `jealousy._append_glory`); a defeat that costs glory costs one (floor 0). The sovereign banks none. Beside, never instead of, the eight-turn `glory_events` window. Written ONLY when non-zero; an old save reads `0`. |
| `honours` | list of dict | **Row MC.** His titles of victory, oldest first: `{tier (1 a duke, 2 a prince), name ("Duke of <field>"), place, turn}`; written by `precedence.confer_title` / `_confer`. Read by the order of precedence (titles first) and his style. Written ONLY when it holds a title; an old save reads `[]`; `from_dict` keeps dict entries only. |
| `title_due` | dict or null | **Row MC.** The title standing in the Emperor's gift for him: `{tier, name, place, turn, expires}` (`expires` = `turn` + `precedence.TITLE_DUE_TURNS` 8), set by `precedence.victory_earns` for a decisive victory he led away from the Emperor's eye, cleared on conferring and by `_lapse_titles`. Written ONLY while set; an old save reads `None`. |
| `last_claim_turn` | int | **Row MC.** The turn he last asked the Emperor for his due (`precedence._check_claims`); a claim is not asked again for `CLAIM_COOLDOWN` 12 turns. Written ONLY when non-zero; an old save reads `0`. |

#### Disobedience System
| Field | Type | Description |
|-------|------|-------------|
| `trust` | dict | {"value": 0-100} Trust object |
| `vindication_score` | int | -5 to +5, affects objection boldness |
| `recent_battles` | list | Last 3 battle results |
| `recent_overrides` | list | Last 5 override events (bool) |
| `last_objection_turn` | int | Turn of last objection (V2b vindication decay timer) |
| `defiance_cooldown_until` | int | Turn when defiance becomes available again (V2b) |

#### The audience, and the task to prove himself (row IC, Session 2b — was "Autonomy System")
| Field | Type | Description |
|-------|------|-------------|
| `redemption_pending` | bool | Redemption event triggered |
| `redemption_cooldown_until` | int | Turn when redemption can next fire (5-turn cooldown, V2b) |
| `trust_warning_shown` | bool | Warning shown at trust < 40 |
| `trial` | dict (absent when he is on none) | **Row IC, Session 2b (November 20, 2026) — THE TASK TO PROVE HIMSELF** (`backend/game_logic/trial.py`; `SYSTEMS_REFERENCE.md` §232). Written ONLY while he is on his task: `{line, words, task ("take" \| "hold"), place, turns_left, turns_done, rolls, given, record_won, record_lost, tick_won, tick_lost, taken, walked_in, next_take}` — the order as it was given and its plain words; the count (three turns, one more for each last turn ended on a victory, six at most); his battle record as it stood when the task was given and when the last turn closed (what he achieved is read against them); the defended places he took, and the places nobody defended (said, never counted). The place he marches on tonight is read from his ORDER (`StrategicOrder.opening_take`), not from `next_take`. Absent, or anything that is not a dict → no task. The morning's lines ride the event log (`marshal_trial` events; a `told` mark on each once it has been told). |
| `own_odds` | int (absent when 0) | **Row IC, Session 3 (November 21, 2026) — ON HIS OWN** (`backend/game_logic/own_order.py`; `SYSTEMS_REFERENCE.md` §233). His own figure — he attacks at "our N to their 10" or better — authored in the scenario's marshal row (`own_odds`, the validator clamps 3–20: Murat 5, Ney 6, Lannes 7, Masséna 8, Davout 10, Bernadotte 14). Written only while non-zero; 0 / absent → by nature (bold 7, careful 11). |
| `own_record` | dict (absent when empty) | **Row IC, Session 3 — his saved nights on his own**, kept across orders: `{acts: the last three [act, place, turn], quiet, last ("won" \| "lost" \| ""), held, said, idle_run, tick_won, tick_lost}` — the third-night rule, his recent record (one step), whether his last win beat off an attack (the careful man's counter-attack), the morning's "Last night" line, four quiet nights → he asks. Written only while it holds something. **Row IC, Session 4b (November 23, 2026; `SYSTEMS_REFERENCE.md` §236):** each act is now FIVE parts, `[act, place, turn, where he stood, whom or what]` — the step he came by (a move that only retraces it weighs less) and last turn's mark (he finishes what he started); an old three-part act loads and reads as it always did (every reader checks the length). `said` is the line of his move as THIS turn opened (his card's "This turn: …"), and grows "— then the usual roll drew him into X's battle at Y" when a later man's battle drew him on. The quiet front's ask (`quiet`) is read only at peace. |
| `said_lately` | list[int] (absent when empty) | **Row IC, Session 4 (IC-13; `backend/game_logic/said_lately.py`).** The keys of the last three lines he SAID (a short hash of each line's words) — "no line twice within his last three". One writer (`said_lately.say`); a preview writes nothing. It rides `marshals`, so an order taken back takes its line back. An old save loads with none. His one memory rides `own_record["memory"]` (`{what, who, turn}`), said once and removed. |
| `autonomous`, `autonomy_turns`, `autonomy_reason`, `autonomous_battles_won`, `autonomous_battles_lost`, `autonomous_regions_captured` | — | **No longer written** (row IC, Session 2b: the trust crisis's "Grant Autonomy" is removed). In an OLDER save they are read ONCE, at load, by `trial.settle_legacy`: a man in the middle of the old three turns is settled on what he had achieved — the same bands — with one line the next morning; a save written afterwards carries none of them. |

#### Estate Endowments (ES-7, Economy Revisit S7 + §0.6.8 second pass)
| Field | Type | Description |
|-------|------|-------------|
| `dotation_regions` | list | Provinces endowed to this marshal — their full effective income redirects to his household; pruned when a province leaves the nation's hands. Default `[]`. |
| `expectation_grace_turn` | int | Turn an unmet reward expectation was first observed (-1 = none). Erosion fires after the `dotation.GRACE_TURNS` grace window (4 since Aug 23, 2026; was 2). Save-compat: absent → -1, so old saves take no retroactive erosion. |
| `expectation_covered_at_freeze` | int | FA-N46 (slice 14). The expectation a FROZEN grace clock is covering, or -1 when none is frozen. WO-18 freezes the clock on a met turn bought by a load-bearing rente; this records WHAT it covered, so the unmet branch can tell a shortfall that re-opened because the marshal WON AGAIN (a new window is owed) from one that re-opened because the payment STOPPED (WO-18's dodge — no new window). Save-compat: absent → -1, which is how pre-slice saves behaved. |
| `administrative` | bool | FA-S9-D1 (slice 14). True while the marshal sits at the desk (the `administrative_role` redemption answer). **Declared and serialized only since slice 14** — before it, all three of these were ad-hoc attributes set by assignment in two files and absent from this model entirely, so one save deleted the flag, the men and the max-one-admin rule: the attrition sweep then DESTROYED him, and save-freeze-load-repeat was an unbounded +1-military-action farm. Save-compat: absent → false. |
| `administrative_strength` | int | The corps held in depot while he is at the desk; `recall <marshal>` restores exactly this and zeroes it. Absent → 0, which is why a pre-slice save refuses the recall honestly rather than restoring an empty corps. |
| `administrative_location` | str/null | Where he was standing when he was frozen. Kept for the record and NOT used as the restore destination — `recruitment.find_spawn_region` is, because the old province may be in enemy hands. Absent → null. |
| `pension` | int | ES-7 second pass (§0.6.8): the rente FACE in g/turn. Counts fully toward satisfaction; the treasury pays `ceil(1.5 × face)`/turn through the income phase. Neither pays nor counts while captured (W6-7). Default `0`. |
| `last_expectation_seen` | int | Last expectation value announced in the Morning Dispatch's expectation-rise lines; reconciled at dispatch build. Default `0`. |
| `expectation_steps` | int | **Row EP F4 "The fuse is longer"** (September 24, 2026; `SYSTEMS_REFERENCE.md` §59). The reward curve's own count — the number of DEEDS that raised his expectation (`dotation.REP_STEP × steps`, capped); kept apart from `battles_won`, the printed record. Save-compat: absent → backfilled from `battles_won`, the count the old curve read, so nobody's claim vanishes on load. |
| `last_expectation_rise_turn` | int | F4. The turn of his last rise (-1 = never) — the per-marshal cooldown `dotation.raise_expectation` reads (`EXPECTATION_RISE_COOLDOWN` 4). Absent → -1. |
| `glory_rank_seen` | int | F4. His ladder position as the last jealousy pass saw it (1-based; 0 = off the ladder or never observed). A rise in RANK earned by his own accrual is the second deed; the first observation is silent. Absent → 0. |

#### Relationships & Co-Location (Phase 4 / Phase 7 S59)
| Field | Type | Description |
|-------|------|-------------|
| `relationships` | dict | Marshal name → relationship level (-2 to +2). **Jealousy v3.2:** a live grievance's temporary −1 is DERIVED in `get_relationship` and never written here. |
| `co_location_turns` | dict | Marshal name → turn when co-location streak started |
| `last_relationship_change_turn` | dict | Marshal name → last turn relationship changed (S64 cooldown) |

#### Jealousy System (v3.2, July 11, 2026 — docs/JEALOUSY_SPEC.md §0)
| Field | Type | Description |
|-------|------|-------------|
| `jealous_of` | str\|null | Grievance target marshal name (`null` = content). Drives the derived −1, expressions, and resolution arc. Default `null`. |
| `jealousy_turns_remaining` | int | Grievance countdown (2–5, delta-scaled). Default `0`. |
| `jealousy_surge_turns` | int | "I showed them" surge countdown (+10% attack/defense or lingering Literal intel for 1 turn after ACTION resolution). Default `0`. |
| `jealousy_autonomous_warned` | bool | Aggressive advance-warning latch — the attack fires at end-turn unless the player orders him. Default `false`. |
| `glory_events` | list[dict] | Rolling glory record `[{turn, points}]`, pruned to the 5-turn window each evaluation. Default `[]`. Row MC (November 17, 2026): an event also carries `place` (the field the laurel was won on) while the book's seam is up; absent on an older event. |
| `jealousy_history` | dict | Lifetime fires per target `{name: [turns]}` **plus** the `"__levels__"` key → `{name: escalation_level}` dict (mixed-shape — serialization copies each value by its true shape). Default `{}`. **SR-4c (Sept 26, 2026):** the `"__audience__"` key → `{"turn": N}`, the turn this marshal's last §6 confrontation card queued (the audience cooldown's clock — `jealousy.last_audience_turn`); absent = he has never asked (every pre-SR-4c save). NP-3's `"__shadow__"` → `{"turns": N}` rides the same dict. **S14h part 2 (October 26, 2026) — two keys on EXISTING records, no new field:** `fleets["__naval__"]["pool"]` = `{partner: ships}` (the player's island-foe pool at the last naval tick; `{}` with no island foe at war) and `fleets["__naval__"]["pool_left"]` = `{partner: ships}` (present only while a departed partner has sail afloat that no longer count; dropped when she counts again or the island war ends — S14G-M5), and `fleets["__naval__"]["held_home"]` = `{island fleet: "camp" | "window"}` (written only while a staged camp or an open window holds the squadrons; popped otherwise — S14G-32); `last_morning_dispatch["threat_rows_yesterday"]` = the player's alarm-row dicts of the turn just ended (`source`, `amount`, `target`, optional `applied` / `label`), written by `_advance_turn_internal` before the clear and read once by the next dawn's coalition section for "up 8 since yesterday (…)" (S14G-M3). Old saves lack all four and read as silent baselines. **S14G-5 (S14h part 1, October 26, 2026):** the `"__warned__"` key → `{"quarry": name, "region": province, "turn": N}` — whom the dispatch's autonomous-attack warning named, so the fire-time beat can say when the man actually struck differs; absent = never warned (every pre-S14h save), read as no record. |
| `consecutive_hold_turns` | int | Literal sidelining counter (HOLD/no-order while peers actively engaged). Default `0`. |
| `last_ordered_turn` | int\|null | **Row IC, Session 2 (IC-9).** The turn he was last given an order BY HAND and it was carried out (`if_thens.ordered_by_hand`, the one writer: the executor's close, the order carried out after an objection, a join by his written line) — never the game's own carrying-out of a standing order, a read, "stay put" or an administrative act that merely names him. "One thing a turn": on that turn the if-thens of his standing order sleep. Default `null` (never). |
| `stay_put_turn` | int\|null | **Row IC, Session 2 (IC-7).** The turn he was told to stay put (the bare `wait`; the card's "Stay put"): he is not listed as waiting for orders that turn — the desk, the End Turn list, the idle badge (`today.is_idle`; `tactical_state.stay_put`). It is no work for a literal man's restlessness and stands no warned strike down. Default `null` (never). |
| `separation_flagged` | dict | §6b "Separate Them" `{marshal_name: true}` — dispatch warns when a flagged pair stands within reach. Default `{}`. **A9 (CA9 row 3): now RETIRED automatically** once the pair's *stored* standing is no longer negative (the rivalry it watches is mended). It was previously set `true` in one place and `false` in none. |
| `separation_warned_turn` | dict | **A9 (CA9 row 3).** `{marshal_name: turn}` — when this pair was last warned about, giving the §6b subscription a `SEPARATION_WARNING_COOLDOWN` (4-turn) gap instead of a per-turn nag. Absent on pre-CA9 saves → `{}` = never warned, so the first proximity after a load warns. Default `{}`. |
| `jealousy_escalation_hold` | dict | **Q1(b) (CA9 row 3 ruling).** `{other_marshal_name: turn}` — while the stored turn is in the future, a qualifying fire against that man cannot advance the pair's escalation level. Written in BOTH directions by the §6 "Promise Glory" arm (`CONFRONT_PROMISE_HOLD_TURNS`, 6) and by nothing else, which is why M1–M7 and `BASELINE_SERIES` are byte-identical — no harness answers a petition, so no AI pair can carry one. **This is the field that makes the confrontation modal a decision**: before it, escalation was written only at fire time, so every answer (including no answer) converged on the same permanent −2 and the arms could differ in price and nothing else. Absent on pre-CA9 saves → `{}` = no promise outstanding. Default `{}`. |
| `jealousy_rebuked_cycle` | bool | **A10 (CA9 row 3).** Was the dynamic `_jealousy_rebuked_cycle`. Set when an aggressive marshal is rebuked in the §6 confrontation; suppresses his autonomous glory-attack that cycle. Serialized because the modal *promises* it out loud ("He will not act on his own this cycle") and a save in between used to break a promise the player paid 5 trust for. Default `false`. |
| `literal_intel_paused_turn` | int | **A10 (CA9 row 3).** Was the dynamic `_literal_intel_paused_turn`. The turn on which a rebuked literal marshal's obsessive-patrol intel expression is suppressed. `-1` = never. Default `-1`. |
| `glory_crowned` | bool | Crowned with Glory: #1 on the nation's ladder (+1 shock/defense/administration via `get_effective_skill`/`get_admin_with_crown`). Recomputed every evaluation; serialized so a mid-turn save keeps the buff live. Default `false`. |

#### Tactical State
| Field | Type | Description |
|-------|------|-------------|
| `drilling` | bool | Currently drilling (turn N) |
| `drilling_locked` | bool | Locked in drill (turn N+1) |
| `drill_complete_turn` | int | Turn when drill completes |
| `shock_bonus` | int | +2 = +20% attack from drill |
| `fortified` | bool | Currently fortified |
| `defense_bonus` | float | 0.0-0.20, decimal (0.16 = 16%) |
| `square_formation` | bool | In square formation (Session 67). +5% def, cavalry -40%, artillery +50% |
| `ai_square_cooldown` | int | Turns before this corps may re-form square (anti-oscillation, 2 on break). ⚠ Added by FA-91, Sept 6 2026 — it had been created lazily and serialized nowhere, so a save/load cleared it and the guard could be walked through. Pre-FA-91 saves load as 0, the value a fresh marshal has. |

#### Strategic Order System (Phase 5.2)
| Field | Type | Description |
|-------|------|-------------|
| `strategic_order` | dict\|null | StrategicOrder if active |
| `pending_interrupt` | dict\|null | Interrupt awaiting response. A `last_stand` ask carries `location` since FA slice 2 (Sept 4, 2026) — the province he was cornered in; `last_stand_is_live` tolerates its absence in older saves. No new top-level field. |
| `strategic_combat_bonus` | int | % bonus from inspiring commands |
| `strategic_defense_bonus` | int | % bonus from clear orders |
| `precision_execution_active` | bool | +1 to all skills active |
| `precision_execution_turns` | int | Countdown (3 turns) |

#### Combat Tracking
| Field | Type | Description |
|-------|------|-------------|
| `in_combat_this_turn` | bool | Fought this turn. NOT cleared by `load_game` (Aug 30, 2026): it is one of only two exemptions the turn-end idle pass honours, so wiping it made a mid-turn save/load mark every marshal who had fought as IDLE. Cleared at the real turn boundary by `clear_turn_battles`. |
| `acted_this_turn` | bool | Moved or attacked this turn (Aug 30, 2026). Promoted from the setattr-created `_acted_this_turn`, which nothing serialized and which the underscore filter in `test_serialization_enforcement` could not see — the second half of the same idle-clock defect. |
| `last_combat_turn` | int\|null | Turn of last combat |
| `last_combat_result` | string\|null | "victory", "defeat", "stalemate" |
| `last_combat_location` | string\|null | Region of last combat |

#### Retreat/Broken State
| Field | Type | Description |
|-------|------|-------------|
| `retreating` | bool | In retreat recovery |
| `retreat_recovery` | int | 0-3 recovery stage |
| `retreated_this_turn` | bool | Retreated this turn (ally cover) |
| `_recovery_destination` | str/null | AI retreat destination cache |
| `broken` | bool | Army shattered |
| `broken_recovery` | int | 0-4 recovery stage |

#### Stance System
| Field | Type | Valid Values |
|-------|------|-------------|
| `stance` | string | "neutral", "defensive", "aggressive" |

#### Cavalry Limits
| Field | Type | Description |
|-------|------|-------------|
| `turns_in_defensive_stance` | int | Counter (triggers at 3) |
| `turns_fortified` | int | Counter (triggers at 3) |
| `cumulative_fortification_turns` | int | Total fortification turns across unfortify/refortify cycles. Used for decay calculation to prevent exploit. |

#### Ability State
| Field | Type | Description |
|-------|------|-------------|
| `counter_punch_available` | bool | Cautious free attack earned (personality trait) |
| `counter_punch_turns` | int | Turns to use counter-punch |
| `counter_punch_ready` | bool | Davout Counter-Punch Mastery: +20% next attack after defending |
| `iron_resolve_stacks` | int | Iron Resolve (MC-1c): coiled fortify stacks, max 3 — next attack consumes all for +8% each; survive unfortify, clear on move/retreat/broken. Load default 0 |
| `wounded_until_turn` | int | VP-M1 "The Fortunes of War" (GE-D1, Sept 25, 2026): the campaign turn the wound heals; 0 = unwounded. While `current_turn` is below it the marshal cannot attack, charge, bombard, pursue or take a PURSUE/HOLD order (the corps stands, defends and marches). Load default 0 |
| `holding_position` | bool | Grouchy Immovable active |
| `hold_region` | string | Region where holding |

#### Recklessness System
| Field | Type | Description |
|-------|------|-------------|
| `recklessness` | int | 0-4, builds from wins |
| `pending_glorious_charge` | bool | Popup pending |
| `pending_charge_target` | string | Target of pending charge |
| `pending_charge_restrain_target` | string | WO slice 17 review round (Sept 1, 2026): the man RESTRAIN attacks — on a terrain-blocked redirect the charge target is the alternative and this is the blocked original the popup promised. Legacy saves omit it → `""` → RESTRAIN falls back to the charge target, as before |

#### Exhaustion
| Field | Type | Description |
|-------|------|-------------|
| `attacks_this_turn` | int | Attacks made this turn |

#### Bombardment Tracking (Sessions 2, 48)
| Field | Type | Description |
|-------|------|-------------|
| `bombardments_this_turn` | int | Number of bombardments fired this turn (max 2, reset at turn start) |
| `cannon_fire_ignored_turn` | int\|null | Turn when marshal ignored cannon fire (personality trigger, null if never) |
| `road_home_offered` | bool | FA-N61 (slice 12): has the standing peace already handed this corps its road home? Written by `withdrawal.offer_road_home` where the road is GIVEN; read where it would be given again, so the treaty never chases a corps who let it go however the order went away. Cleared when a new corridor opens for his nation and when he reaches home. Pre-slice saves load `False`. |

#### Idle Tracking (V2a)
| Field | Type | Description |
|-------|------|-------------|
| `idle_turns` | int | Consecutive turns without attack or move (V2b: triggers idle objections) |
| `last_battle_turn` | int | **W6-1 (BUG-CA-9).** Turn this marshal last fought a field battle (primary or arrived reinforcer); -1 = never. Feeds W6-3 dispatch arc memory. |
| `captured_by` | str | **W6-7 Marshal Fates.** Captor nation ("" = free). A captured marshal sits at the captor's capital with strength 0 (never swept by the attrition elimination), excluded from rosters/muster/reinforcement scans; ES-7 expectations freeze. |
| `captured_turn` | int | **W6-7.** Turn of capture; -1 = never captured. |

#### Contested Capture (Phase 6.2.F)
| Field | Type | Description |
|-------|------|-------------|
| `occupation_region` | string\|null | Region being occupied (null if not occupying) |
| `occupation_turns_held` | int | Turns held so far |
| `occupation_turns_required` | int | Turns needed to complete capture (1 = ungarrisoned, 2 = garrisoned) |

#### Reinforcement (Phase 7 S61a)
| Field | Type | Description |
|-------|------|-------------|
| `reinforced_this_turn` | bool | Whether marshal already reinforced this turn (blocks double-reinforcement, cleared at turn start) |

---

## StrategicOrder Format

```json
{
  "command_type": "MOVE_TO",
  "target": "Belgium",
  "target_type": "region",
  "started_turn": 3,
  "original_command": "march to Belgium",
  "path": ["Paris", "Belgium"],
  "follow_if_moves": true,
  "join_combat": true,
  "target_snapshot_location": null,
  "attack_on_arrival": false,
  "delegation_inferred": false,
  "condition": null,
  "last_combat_enemy": null,
  "last_combat_turn": null,
  "last_combat_result": null,
  "last_contact_enemy": null,
  "last_contact_turn": null,
  "arrival_target": null,
  "condition_progress": [],
  "standing_follow": false,
  "arrival_verb": null,
  "if_thens": [],
  "opening_take": null
}
```

### StrategicOrder Fields

| Field | Type | Description |
|-------|------|-------------|
| `command_type` | string | "MOVE_TO", "PURSUE", "HOLD", "SUPPORT" |
| `target` | string | Region name, marshal name, or "generic" |
| `target_type` | string | "region", "marshal", "battle", "generic" |
| `started_turn` | int | Turn when order was issued |
| `original_command` | string | Raw command text |
| `path` | list | Planned route as region names |
| `follow_if_moves` | bool | (SUPPORT) Follow if ally moves |
| `join_combat` | bool | (SUPPORT) Join ally's combat |
| `target_snapshot_location` | string\|null | For "Move to Ney" - where Ney was |
| `attack_on_arrival` | bool | (MOVE_TO) Attack on reaching destination |
| `delegation_inferred` | bool | CR-5: action inferred from an aggressive marshal's personality off a delegation verb (not explicitly typed). Gates EVERY auto-attack seam this order can reach (per-turn MOVE_TO arrival + all PURSUE sites + both first-step PURSUE seams) on fortification-aware bad odds; explicit typed orders stay gate-free. When set, `original_command` holds the player's VERBATIM delegation phrase (rider d "words become the record") rather than the synthetic reissue |
| `condition` | dict\|null | StrategicCondition if set |
| `last_combat_enemy` | string\|null | Combat loop prevention |
| `last_combat_turn` | int\|null | Combat loop prevention |
| `last_combat_result` | string\|null | "victory", "defeat", "stalemate" |
| `bombardment_target` | string\|null | Locked target for artillery HOLD |
| `arrived_turn` | int\|null | (SUPPORT) Turn when marshal first reached ally. Timed SUPPORT counts from this, not started_turn. |
| `last_contact_enemy` | string\|null | (PURSUE) Last enemy contacted during pursuit (fog-of-war tracking) |
| `last_contact_turn` | int\|null | (PURSUE) Turn of last enemy contact |
| `condition_progress` | list[string] | CR-7-9 (Sept 22, 2026): the arms of an ALL-OF condition already met, in the order they landed (`max_turns`, `until_marshal_arrives`, …) — the latch that keeps an arm counted after it has passed. Empty on every any-of order; absent in older saves → `[]`. |
| `standing_follow` | bool | AO (Oct 17, 2026, `REFORMS_SPEC.md` §5a): a SUPPORT that STANDS — "Soult, follow Ney" marches where Ney marches and to his guns and never lapses on "secure" (`strategic._execute_support`). Absent in older saves → `False` → the support it was. |
| `arrival_target` | string\|null | CR-7-6 (Sept 22, 2026): the enemy marshal an arrival tail NAMED (`march to Swabia then attack Archduke Charles`); read by `strategic.pick_contact_enemy` at the first-step / mid-path / arrival seams, which prefer him among the enemies met and fall back to the first otherwise. Absent in older saves → `None` → the pre-CR-7-6 pick. |
| `arrival_verb` | string\|null | CC-4 / D7 (Oct 19, 2026, S13c part 4): (MOVE_TO) what the march does on arrival — `"fortify"`, `"hold"`, `"drill"` or `"defend"` (`march to Orleanais then fortify`); done free on arrival by `strategic._handle_move_to_arrival` (`hold` becomes a standing HOLD where he arrives). Absent in older saves → `None` → the march ends on arrival, as before. |
| `if_thens` | list | **Row IC, Session 2 (IC-9, November 20, 2026) — EXACT ORDERS** (`backend/commands/if_thens.py`; `SYSTEMS_REFERENCE.md` §231.2). The if-thens the order carries, in order — each `{if, who, friend, place, then, to, any_odds, clause, used, written}`: `if` one of `enemy_near`, `attacked`, `outnumbered`, `surrounded`, `friend_attacked`, `place_falls`, `friend_arrives`; `who` the named enemy (`null` = any), `friend` the named friend, `place` the named place; `then` one of `attack`, `fall_back`, `march`, `join`, `dig_in`; `to` the province of a fall back or a march; `any_odds` "attack whatever the odds"; `clause` the typed words; `used` true once it has fired (or was struck — then `struck` carries the reason); `written` the turn it was given (a line is live from the turn after). Three for a marshal who follows orders to the letter, on any standing order; one, on a hold, for anyone else. Fired free by `StrategicOrderProcessor._if_thens_pass` / `_fire_if_then`; a `join` line inside the friend's battle (`combat_executor._calculate_reinforcements`). **It replaces CC-4 / D8's `contingency`** (`{who, then, to, clause}`, October 19, 2026): an older save's `contingency` loads as a one-line list, already live (`if_thens.from_legacy`), and the key is no longer written. Absent → `[]` → a plain order. |
| `opening_take` | string\|null | **Row IC (IC-9; read since Session 2b, November 20, 2026).** The place the order's man marches on as the turn it was ANNOUNCED for ends — the take of a marshal on his task to prove himself (`trial.run_take`): the take order as the card builds it ("<Marshal>, attack <Province>"), run once by the strategic pass at no cost, then cleared; set again when a roll announces his next place (`trial._press_on`). His card, the Generals page, the ledger and the map read it through `trial.announced_take`. `None` on every other order and in every older save. |
| `own` | dict (absent when the order is not one on his own) | **Row IC, Session 3 (November 21, 2026) — A TASK ON HIS OWN** (`own_order.py`, `SYSTEMS_REFERENCE.md` §233): `{task ("take" \| "pursue" \| "hold" \| "support"), target, area (1–2 provinces), risk (−1 \| 0 \| +1), state ("given" \| "road" \| "work" \| "asks"), given, paid (actions refunded by a stand-down the same turn), ring (a pursuit's centre), last_seen, unseen, blocked, stepped_out (his one step outside his area), asks ({why, since} or null), acted (the turn of his last act — his if-thens sleep that night), line, late (Bernadotte's turn late)}`. The order's `command_type` is the task's standing type (take → MOVE_TO); the strategic pass skips it. Written only while it holds a task (`StrategicOrder.KEPT_ONLY_WHEN_HELD_FIELDS`). **Row IC, Session 3b (`SYSTEMS_REFERENCE.md` §234):** two more keys, each only when it holds something — `army` (the named army he COMMANDS on its own; the men of it who follow him are found by `army_task.following`, derived from their own FOLLOW orders and never stored) and `goal` (the court the war goal he serves was named against: "Ney, take the war goal"; dropped when the goal is reached or cleared, or when he is left unticked at a changed goal). **Row IC, Session 4b (November 23, 2026; `SYSTEMS_REFERENCE.md` §236):** `task` may be `"free"` — on his own with NO task ("Ney, act on your own"): he makes war as he sees fit, his order a HOLD on his own ground (never his task's standing type); `target` and `area` are empty. One more key, only while it holds something: `question` (`{why, since}`) — a question he asks you IN A WAR while he carries on by his own judgement (a barred road, a target too strong, a lost quarry, a fallen friend); it drops unanswered after three turns and never stands him down. `state` "asks" (he stops and waits) is now only for trust under 30 or a country at peace. A forced retreat (and its five siblings) no longer wipes `own`: he keeps his task. An old save loads as it always did — no key is renamed. |

---

## StrategicCondition Format

```json
{
  "max_turns": 10,
  "until_marshal_arrives": "Davout",
  "until_marshal_destroyed": null,
  "until_battle_won": true,
  "require_all": false,
  "until_relieved": false
}
```

### StrategicCondition Fields

| Field | Type | Description |
|-------|------|-------------|
| `max_turns` | int\|null | Maximum turns for order |
| `until_marshal_arrives` | string\|null | End when marshal arrives |
| `until_marshal_destroyed` | string\|null | End when enemy destroyed |
| `until_battle_won` | bool | End when battle won (or stalemate) |
| `require_all` | bool | CR-7-9 (Sept 22, 2026): `and` between clauses — EVERY arm must be met (all-of, latched on the order's `condition_progress`); `False` (the default, and every older save) = whichever comes first. |
| `until_relieved` | bool | End when relieved by ally |
| `cap_turns` | int\|null | CC-X7 (Oct 19, 2026, S13c part 4): a Compromise's agreed timer merged into an ALL-OF condition — it ends the order on its own, whichever comes first (`strategic._check_condition`), never one more arm to wait for. An any-of condition takes the agreed term as `max_turns` instead. Absent in older saves → `None`. |

---

## Region Format

```json
{
  "name": "Paris",
  "adjacent_regions": ["Belgium", "Lyon", "Brittany", "Waterloo"],
  "income_value": 300,
  "is_capital": true,
  "terrain": "urban",
  "region_type": "capital",
  "controller": "France",
  "garrison_strength": 0,
  "garrison_detachment": false,
  "stability": 100,
  "war_damage": 0.0,
  "plundered": false,
  "buildings": [{"type": "supply_depot", "damaged": false}],
  "building_under_construction": null,
  "watchtower": "none",
  "watchtower_turns_remaining": 0
}
```

### Region Fields

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Region name |
| `adjacent_regions` | list | Names of bordering regions |
| `income_value` | int | Gold per turn when controlled |
| `is_capital` | bool | Whether this is a capital. **T4-2b:** also `true` on a court's MOVED seat — a homeland province a court removed to when a treaty signed its capital away; the flag is the durable record of the removal (`nation_capitals` is rebuilt, never saved) and comes down when the seat returns, moves again or the court falls. The authored capital keeps its own flag throughout. |
| `terrain` | string | Terrain type: plains, forest, hills, mountains, urban, river_crossing. Default "plains" for backward compat. |
| `region_type` | string | Region type: capital, major_city, city, town, rural. Default "town" for backward compat. |
| `is_coastal` | bool | Whether the region borders the sea. Default false for backward compat. **NUI-2 (September 24, 2026):** on a Europe registry world the flag follows the painted map; `save_manager.load_game` re-applies `world_state.SAVE_COAST_CORRECTIONS` (Flanders, White Russia, Volhynia → false) to a save written before the correction — TARGETED, not a blanket registry reconcile, because a mod may author `is_coastal` through `region_overrides`. |
| `grid_position` | list\|null | `(row, col)` for direction resolution — authored for the legacy 19, centroid spatial-rank for the 126 Europe provinces (Map Slice 4). Default null for backward compat. |
| `controller` | string\|null | Nation controlling region |
| `garrison_strength` | int | Garrison troops (capital: 15k start, player-placed: 3k detachment) |
| `garrison_detachment` | bool | True if garrison was placed by marshal detachment — player or AI (no regen, no 5k collapse). Default false. Backward compat: `from_dict` also reads old `garrison_player_placed` key. |
| `stability` | int | 0-100, affects income via tiered modifier. Default 100 for backward compat. (Phase 6.2.C) |
| `unheld_turns` | int | **FUN-2.** Consecutive turns this province (France's by conquest) stood Hostile with no French corps and no garrison; at the scenario's `fear.rises` (4) it rises (`fear.tick_risings`). Written ONLY while above 0 (a calm province's save is unchanged); default 0. |
| `war_damage` | float | 0.0-0.5, reduces income. Default 0.0 for backward compat. (Phase 6.2.C) |
| `plundered` | bool | True if region was plundered on capture. Clears when stability > 50. Default false. (Phase 6.2.E) |
| `buildings` | list | Built buildings: `[{"type": str, "damaged": bool}]`. Default []. (Phase 6.2.E) |
| `building_under_construction` | dict\|null | Active construction: `{"type": str, "turns_remaining": int}`. Default null. (Phase 6.2.E) |

### Computed Properties (not serialized)

| Property | Derived From | Description |
|----------|-------------|-------------|
| `Marshal._doctrine_terms` | `world.doctrines` + the laws in force (SR-7d, RV-6) | The court's combat clauses with the cure applied — `{attack, defense, defeat_morale (+ names)}`; declared in `Marshal.DERIVED_STANDING_FIELDS`, re-derived whole at every load (after the `reforms` store), at every change of the marshal's court (`doctrines.set_marshal_nation`), at every enactment / repeal / lapse and at a commission; never serialized (both serialization censuses exempt the union of the declared sets). |
| `defense_bonus` | terrain | Defender bonus (0.0-0.25) |
| `movement_cost` | terrain | Attrition multiplier (1.0-2.0) |
| `supply_modifier` | terrain | Supply capacity modifier (0.5-1.2) |
| `cavalry_effectiveness` | terrain | Cavalry combat multiplier (0.3-1.2) |
| `get_effective_income()` | stability, war_damage, buildings | Actual income: `int(int((income_value + depot_bonus) * market_mult) * stability_mod * (1 - war_damage))`. Market mult = 1.25 if functional market, else 1.0. |
| `get_stability_label()` | stability | "Hostile" / "Unrest" / "Settling" / "Stable" |
| `max_building_slots()` | region_type | Capital: 2, major_city/city: 1, town/rural: 0 |
| `has_building(type)` | buildings | True if functional (undamaged) building of that type exists |

---

## Trust Format

```json
{
  "value": 75
}
```

### Trust Fields

| Field | Type | Range | Description |
|-------|------|-------|-------------|
| `value` | int | 0-100 | Trust level (81+ Loyal, 61-80 Reliable, 41-60 Questioning, 21-40 Strained, 0-20 Broken) |

---

## AuthorityTracker Format

```json
{
  "authority": 100,
  "recent_responses": [
    {"choice": "trust", "turn": 1},
    {"choice": "insist", "turn": 2},
    {"choice": "compromise", "turn": 3}
  ],
  "_crossed_thresholds": [70],
  "moves": [
    {"seq": 1, "turn": 4, "delta": -5, "key": "own_hand_lost",
     "cause": "the field at Elchingen under your own hand", "party": ""}
  ],
  "held": {"seq": 1, "turn": 4, "told": 1}
}
```

### AuthorityTracker Fields

| Field | Type | Description |
|-------|------|-------------|
| `authority` | int | 0-100, Napoleon's authority |
| `recent_responses` | list | Last 10 enriched responses. Each entry: `{"choice": str, "turn": int}`. V2b format — backward-compatible from_dict accepts bare strings. |
| `_crossed_thresholds` | list | Threshold events already triggered (70, 50, 30) — AU-1: re-armed when the figure climbs back above a line |
| `moves` | list | **AU-1 (`AUTHORITY_CURRENCY_SPEC.md` §5.2)** — the ring of the last 24 moves, oldest first: `{"seq": int, "turn": int, "delta": int, "key": str, "cause": str, "party": str}` (`key` a `display_names.AUTHORITY_CAUSES` key, `cause` its text in the creditor's voice, `party` the creditor — a marshal, a court, a minister). Written by `AuthorityTracker.move` alone; a zero move (the clamp) is no row; `from_dict` assigns the figure directly, so a load books no phantom move. |
| `held` | dict | **AU-1** — the keyed rule state: `seq` (the ring's counter), `turn` (the last move's turn), `told` (the last `seq` the morning's dent clause told — `standing.dent_clause` stamps it at build), `events` (the threshold crossings queued for the next response, at most 3; absent when none), `last:<key>` (a regrowth's last turn, `standing.regrow`'s cooldown — `last:te_deum`, `last:bulletin`, `last:amends:<court>`, …); AU-4: `last:<court>|<key>` (written since the courts' flip, November 6, 2026 — a court's regrowth cooldown — its Te Deum's twelve turns, its Bulletin's three — kept in the player's tracker, `standing._cooldown_key`, so the world gains no field). AU-2a: `claims` (the paid claims, `"<marshal>:<opening turn>"`), `breach:<episode>` (an episode's strikes taken), `owed:<court>` (the breach's debt Make Amends repays). AU-2b: `bulletin_paid` (`{seq: points}` — the field's dents the Bulletin repaid, each point once, pruned to the ring), `council_owed` (the Arch-Chancellor's Declines the Return repays), `away_since` (the morning the sovereign left his seat), `honoured:<marshal>` (the turn of an honour — AU-3a writes it, the battle step pops it). AU-3a: `pushes` (the turns of the player's buys within the recency window — `standing.buy` books one per buy and prunes past six turns, `standing.push_price` counts them). The later slices add their keys here, never on `WorldState` (`to_dict` is at its 500-line ratchet). `restore(snapshot)` puts the whole store back (the RS-5 rollback). |

---

## VindicationTracker Format

```json
{
  "pending": {
    "Ney": {
      "choice": "insist",
      "original_order": {"action": "attack", "target": "Wellington"},
      "alternative": {"action": "defend"},
      "turn_recorded": null
    }
  },
  "history": [
    {
      "marshal": "Ney",
      "choice": "trust",
      "result": "victory",
      "vindication_change": 1,
      "trust_change": 3,
      "authority_change": 0,
      "message": "...",
      "new_vindication": 1,
      "new_trust": 78
    }
  ],
  "pending_defensive_vindication": {
    "Davout": {
      "order": {"action": "defend", "target": "Belgium"},
      "timestamp": 5
    }
  }
}
```

### VindicationTracker Fields

| Field | Type | Description |
|-------|------|-------------|
| `pending` | dict | marshal_name -> pending vindication data; `choice` is `trust`, `insist`, `compromise` or `word` (AU-3a — the Word's entry is judged only on a battle within three turns of `turn_recorded`: lost, trust −5 and authority −3; won, the vindication −1 alone; past the window cleared unjudged) |
| `history` | list | List of resolved vindication events |
| `pending_defensive_vindication` | dict | marshal_name -> pending defensive vindication (V2a) |

---

## RegionIntel Format (Fog of War)

```json
{
  "region_name": "Belgium",
  "visibility": "partial",
  "known_marshals": [
    {"name": "Wellington", "nation": "Britain", "band": "large force"}
  ],
  "strength_band": "large force",
  "exact_strength": null,
  "morale": null,
  "stance": null,
  "last_scouted_turn": 0,
  "last_updated_turn": 1,
  "intel_source": "adjacent"
}
```

### RegionIntel Fields

| Field | Type | Description |
|-------|------|-------------|
| `region_name` | string | Region this intel applies to |
| `visibility` | string | Current visibility level: "full", "partial", "stale", "last_known", "unknown" |
| `known_marshals` | list | Snapshot of marshals last seen: `[{name, nation, strength?, band?, seen_turn?}]`. Frozen during decay. `seen_turn` (RR6-X3, October 21, 2026; optional, absent on older saves): the turn the enemy-phase dialog showed this man here, written after the province's own read (`intel_surfaces.record_shown_sightings`) — the entry's turn for `get_last_known_location` and the sighting rule (`intel.entry_seen_turn`), the province's `last_updated_turn` otherwise. A bare name in place of a dict reads as `{name}`. |
| `strength_band` | string | Aggregate strength band: "no forces", "screening force", "small force", "substantial force", "large force", "massive force" |
| `exact_strength` | int\|null | Exact total troop count. Only set at FULL visibility. |
| `morale` | int\|null | Morale value. Only set at FULL visibility. |
| `stance` | string\|null | Stance value. Only set at FULL visibility. |
| `last_scouted_turn` | int | Turn when last scouted via scout action. Default 0. |
| `last_updated_turn` | int | Turn when intel was last refreshed by any source. Default 0. |
| `intel_source` | string | Best source: "own_territory", "marshal_present", "scout", "battle", "watchtower", "adjacent", "transit" |

### Visibility Levels (priority order)

| Level | Priority | Data Available |
|-------|----------|----------------|
| `full` | 4 | Exact strength, morale, stance, marshal names |
| `partial` | 3 | Marshal names + strength band, no morale/stance |
| `stale` | 2 | Frozen snapshot from last refresh, aging |
| `last_known` | 1 | Old snapshot, "last seen X turns ago" |
| `unknown` | 0 | Never scouted, no intel |

### Strength Bands

| Threshold | Band |
|-----------|------|
| 0 | "no forces" |
| 1 - 4,999 | "screening force" |
| 5,000 - 14,999 | "small force" |
| 15,000 - 39,999 | "substantial force" |
| 40,000 - 69,999 | "large force" |
| 70,000+ | "massive force" |

### Decay Timeline

| Turns since update | Effect |
|--------------------|--------|
| 0-2 | Stays at current level (fresh) |
| 3-4 | Degrades to STALE (exact data cleared, snapshot frozen) |
| 5+ | Degrades to LAST_KNOWN (persists indefinitely) |

---

## Validation Checklist

When implementing save/load, verify:

- [ ] All fields listed here are saved
- [ ] All fields listed here are restored
- [ ] Nested objects are proper instances, not plain dicts
  - `marshal.trust` is `Trust`, not `dict`
  - `marshal.strategic_order` is `StrategicOrder`, not `dict`
  - `marshal.strategic_order.condition` is `StrategicCondition`, not `dict`
  - `world.authority_tracker` is `AuthorityTracker`, not `dict`
  - `world.vindication_tracker` is `VindicationTracker`, not `dict`
  - All regions are `Region`, not `dict`
  - All intel entries are `RegionIntel`, not `dict`
- [ ] None values are handled correctly (field present with null value)
- [ ] Enum values are stored as strings, restored as enums (e.g., Stance)
- [ ] Unknown fields in save file are ignored (forward compatibility)
- [ ] All integer fields use `int()` wrapper (Godot compatibility)
- [ ] All float fields (defense_bonus) preserve precision

## Test Coverage

Serialization is validated by `tests/test_serialization.py`:

| Test Class | Tests | Coverage |
|------------|-------|----------|
| TestStrategicConditionSerialization | 3 | All condition fields |
| TestStrategicOrderSerialization | 5 | All order types |
| TestMarshalSerialization | 6 | All 50+ marshal fields |
| TestTrustSerialization | 3 | Value roundtrip |
| TestRegionSerialization | 3 | All region fields |
| TestAuthorityTrackerSerialization | 3 | Authority and thresholds |
| TestVindicationTrackerSerialization | 3 | Pending and history |
| TestWorldStateSerialization | 4 | Complete game state |
| TestParseResultSerialization | 2 | Command parsing |

**Total: 33 roundtrip tests, all passing**

---

## Future Considerations

### Version Migration

When format changes:
1. Increment `format_version`
2. Add migration function for old -> new format
3. Support reading old versions

**Version 2 (Session 1A):** Map expanded from 13 to 19 regions. Hard break — version 1 saves are rejected with a clear message. No migration path (map structure changed too fundamentally).

**Version 3 (Map Slice 5, July 1, 2026):** The 126-province Europe cutover (`save_manager.FORMAT_VERSION = 3`). Region keys changed wholesale, so pre-cutover (v1/v2) saves are rejected with a clear versioned message naming both formats (DEF-2 — no silent crash, no migration path). The `metadata.format_version` written by `save_manager.py` is the integer 3; new fields `sovereign_map` (WorldState) and `grid_position`/`is_coastal` (Region) are documented above.

**Within version 3 — load-time corrections (no version bump):** the NV-9 adjacency reconcile (`_reconcile_saved_adjacency`, in `from_dict`), the EB-2 `overseas_income` backfill, **NUI-2's coast + dockyard correction** (`reconcile_saved_registry_corrections`, in `save_manager.load_game`, September 24, 2026), and **DEF-14's province rename** (`rename_provinces_in_save_data`, in `save_manager.load_game` on the RAW world dict BEFORE `from_dict`, September 24, 2026: nine provinces renamed to where the art paints them — Bergen → Jutland, Oslo → Schleswig, Jutland → Holstein, Dalarna → Scania, Scania → Stralsund, Gothland → Norrland, Norrland → Uleaborg, Toledo → Cartagena, La Mancha → Andalusia; applied SIMULTANEOUSLY because three names were reused; every string equal to an old name, and each part of a `|`-joined crossing key, takes the new name; prose is left as written; a save is recognised as old by a name that exists only before the rename). **Row FUN, FUN-5 (December 12, 2026)** widens two of them: the adjacency reconcile now also ADDS a registry road a save lacks (the Dardanelles, Rumelia–Anatolia, and Cyprus–Karaman, from Constantinople's redraw into Europe; Cyprus–Trebizond is dropped, as an edge the registry no longer has always was), and `reconcile_saved_registry_corrections` gives a fleet record with no `stations` key its 1805 stations (`"stations": n` in what it returns). Each is scoped to the Europe registry world and is a no-op on a save written after it. The rename runs first because the registry reconciles only run on a world whose every province the registry knows.

### Save File Structure (Pre-EA)

Suggested file structure for actual save/load:

```json
{
  "metadata": {
    "format_version": 3,
    "game_version": "0.8.0-dev",
    "saved_at": "2026-01-28T12:34:56Z",
    "save_name": "Campaign Turn 15",
    "playtime_seconds": 3600
  },
  "world_state": { ... }
}
```

### Compression

For large save files (200+ regions), consider:
- JSON with gzip compression
- Binary format (msgpack)

### Checksums

For corruption detection:
```json
{
  "checksum": "sha256:abc123...",
  "world_state": { ... }
}
```

> **S14f part 1 (October 24, 2026) — shapes that ride existing stores, no `to_dict` change:** a wizard dialogue's `context.back_stack` (`terms_guidance`, `ultimatum_demand_wizard`, `ultimatum_confirm` — a list of prior wizard-step snapshots, absent or empty on a first step; ~1.3 KB a step; a mid-wizard save made before S14f reloads without Back or Never mind); the transient `muster_preview` that rides `pending_interrupt` gains `campaign_note`, `campaign_pay_more` (int), `attacker.floor_strength`, `attacker.bad_day_strength` (ints), `rows[].cannot_arrive` (bool); the `settlement_confirm` dialogue's per-court row gains `top_blocker_clause`, `top_blocker_cure`, `top_blocker_line`, `top_blocker_terms` and the preview `shut_out_forecast` (JSON-plain, int amounts). `world._elimination_receipts`, `StrategicCommandContext.origin_location` / `departure_msg` and `RatifyTreatyContext._carried_shut_out` are transient and never saved.

> **Row FUN, Session FUN-B2 (November 28–29, 2026) — the order of battle and the hand: NOTHING SAVED, no `to_dict` change.** A pitched battle that waits for the player's card or word lives in `world._pending_battle` (in memory only, like `_pending_group` and `_pending_relay`; stripped from the copy the look-ahead fights on), and a save is refused while it waits. The hand itself (the seats, the plan, the words) rides the battle's setup and the field's record on the battle's tableau, which is not saved either. A game saved before the session loads unchanged; a day of battle such a save left open is carried on by the old table.

> **Row FUN, Session FUN-B3 (November 29, 2026) — the roads onto the field: NOTHING SAVED, no `to_dict` change.** The road a corps comes by, its hour, the province it marched from, its gift and the marks `closes`, `square` and `off` ride the battle's setup and the field's record on the battle's tableau, which is not saved. The road a corps closed behind a beaten army (`world._roads_closed`, read by `WorldState.roads_closed_to`) lives beside the world in memory only, for the retreat of the battle just fought; the next battle's field clears it, and it is never in `to_dict`. The 1805 file gains no block: the roads are read off the registry's province anchors. A game saved before the session loads unchanged.

> **Row FUN, Session FUN-B4 (November 30, 2026) — the hand on the defence: NOTHING SAVED, no `to_dict` change.** A battle of the turn that waits for the player's card lives in `world._pending_battle`, as FUN-B2's does, with its kept door (a deep copy of the board at the door, the door's dice and process state, its own order and combat object); the turn's own record — the hands filed so far, the End Turn order, the process state at the turn's first press — lives in `world._turn_hands`, and the turn's last reply, kept for an answer sent again, in `world._turn_reply_kept`. All three are in memory only (`battle_hand.IN_MEMORY`: never in `to_dict`, stripped from every copy a look fights on), and a save is refused while a battle waits; no autosave is written while a turn is fought ahead (`save_manager.autosave` → `skipped: "looking ahead"`). A game saved before the session loads unchanged.

> **S14f part 2 (October 25, 2026) — the muster (S14E-17, S14E-D11), no `to_dict` change:** the transient `muster_preview` that rides `pending_interrupt` gains `target.unscouted_note` (string, absent unless the band weighs a defender's muster the player has not scouted); `attacker.committed_strength` (an int, as before) is now the exact per-outcome expectation, not the one-stamp mean.


> **S14f part 2 (October 25, 2026) — the settlement table's allies (S14E-D8, S14E-X51), no `to_dict` change:** the `settlement_confirm` dialogue and its preview gain `ally_standing_forecast` (a list of plan rows, JSON-plain, int amounts: `nation`, `kind` `rewarded`|`fights_on`, `relation_delta`, `display`, `awarded_regions` / `fights_on_against`), and `review_sections` gains `ally_standing_preview`; the staged dialogue's `shut_out_forecast` rows keep `kind: shut_out`. A pre-S14f save that holds a staged table reloads without the block (the client reads `.get`).