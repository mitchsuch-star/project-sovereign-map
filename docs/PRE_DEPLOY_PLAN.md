# The Pre-Deploy Plan — code health, the UX/UI review, and three deep dives

> **Status: PLAN, October 8, 2026. Nothing under it is built.** Written at the
> user's direction: *"organize next steps. first of all we should organize code
> so its easier to fix and debug … make plan for ux and ui review … prioritize
> them then choose key weak spots for a full deep dive before we deploy game."*
>
> This is the umbrella. The two plans it orders are
> `docs/CODE_HEALTH_PLAN.md` (rows CODE-1 … CODE-6) and
> `docs/UX_UI_REVIEW_PLAN.md` (rows UXR-0 … UXR-4). The deep dives are DD-A,
> DD-B, DD-C below. **While this plan runs, the Score Finish residue
> (`SCORE_FINISH_SPEC.md` §3 Step 9, SF-RR1 (ii) … RR6) is PAUSED behind it**
> and resumes at position 10 — the user may re-order.
>
> Every number here was measured on this tree at `4680b361` on October 8, 2026
> with `tools/_code_health_census.py` (new, read-only) and the greps recorded in
> each plan. Re-run the census before building a row; the counts drift.

## 1. The picture

**The game is scored at 7.4–7.5 and still ships a bug every forty seconds of
fresh play.** The final reading's hand-played campaign filed **16.5 defect rows
per 10 turns**; the scripted arms file **0.4**. The 30,000 pins guard the roads
already walked. Two things make the next fifty fixes expensive:

- **The code cannot be held in one head.** 247,116 backend lines; 26 files over
  3,000 lines; **34 functions over 500 lines**, the largest `_execute_attack`
  at **3,945 lines and 382 `if`s**. Every review round since September has
  found a P1 *inside the fix*, and the record says why each time: the function
  the fix touched was too large to see the seam it broke.
- **The scaffolding is still up.** **665 module-level flip levers, 661 ON**,
  each keeping an old branch alive so a test can flip it back (748 test arms set
  one to `False`). **397 `except Exception` handlers, 368 of them neither log
  nor re-raise** — the class that hid the save failure (FA-S15-2) for as long as
  it existed. The session docs cost every session: `CLAUDE.md` is **524 KB**,
  `STATUS.md` **1.6 MB**, `BUG_FIXES.md` **2.2 MB**.

**And the client is unreadable on the user's own monitor.** The tutorial card is
a 396-px fixed rect of 12–13-px type; the project sets no stretch mode and no
DPI detection, so the interface draws at 1:1 physical pixels on an ultra-wide
with Interface Scale defaulting to 1.0 and capped at 2.0. ~~Only four surfaces
have a resize grip.~~ *(Corrected October 9 by the adjustability census: ONE
grip — the terminal's — and a hidden, unsaved edge-drag on the war HUD; the
"four" was a grep matching* the Emperor's grip *in two files.)* The IQ-10
capture harness shoots a 1600×900 window at scales 1.0 and 2.0 — it has never
produced the frame the user sees, which is why 262 clean frames and a "UI/UX
7.5" coexisted with the report. *(Measured October 9: the user's monitor is ONE
5120×1440 panel at 100% Windows scaling, not the 3440×1440 this plan assumed;
and the capture window had been parked ON it, at x = 2565, for every run since
September.)*

None of the code-health rows changes what the game does, so none moves the
score; their gate is **byte-identity** (series, M1–M7, corpus, the score arms'
digests). The UX rows change only what the player sees; their gate is a
measured readability floor and the user's eyes.

## 2. The order

Sizes are sessions. Each code slice carries the byte-identity gate; each UX
slice carries the readability instrument's reading and ends with frames at the
three resolutions. The head of every session from S2 on takes one lever batch
(CODE-1) before its main row.

**Every error is fixed before the deploy** (the user's delegation, October 14,
2026: "assure the plan has all errors fixed in coming sessions and any similar
errors they find while working"):
- **Every open row has a session.** At that date the ledgers held 143 open
  defect rows and no open design row; each names its session below — the DD-B
  rows S13b, the Score Finish residue and SFR-B3 S14, the UXR-4 marks S15's
  head. A row filed later is homed to a session in this table the day it is
  filed, never after the deploy.
- **The sibling sweep** (from S13b on): every fix ends with a search for its
  class — the same mechanism on the other courts, dialogues, popups and roads,
  and the AI's side of the same executor. Each sibling found is filed as a
  found row (tagged) and fixed in the same slice with its own test; one too
  large for the slice heads the next part. A slice's commit names its sweep
  (what was searched, what was found).
- **The re-measure** (S14e, after the new features): if DD-B's done-when is
  not met, its new rows become S14f before S15. The third measure (S14g, October 25–26,
  2026) read 5.5 rows per 10 turns and 0 P1 — NOT met on the rate: its rows are S14h,
  before S15.
- **The deploy gate** (S15): the release build waits for 0 OPEN defect rows.
- **What comes in before the deploy** (the user, October 14, 2026: "add events
  to plan as well … i agree with rest … make sure everything reflects future
  plans"): VP-1 "The Emperor's Designs" (S14b), the events system with its
  historical moments (S14c), the table lesson — the onboarding pass (S14d), DW-2
  (DDB-X5, S13b part 1), the naval rail alerts (DDB-X6, S13b part 4) and code
  signing (S15). Everything else after the deploy has its home in
  `docs/ROADMAP.md` §"Where the future work lives".

| # | Row | What lands | Size | Why here |
|---|-----|-----------|------|----------|
| ~~S1~~ **S1a ✅ LANDED October 9, 2026** | **UXR-0 + UXR-1** | The readability instrument (physical-pixel text census at 1920×1080 / 2560×1440 / 3440×1440 / **5120×1440** / 3840×2160) and the fix with the widest reach: Interface Scale auto-derived from the screen at first boot, the cap 2.0 → 3.0, a theme text floor, the first-run "can you read this?" card. **Landing record `UX_UI_REVIEW_PLAN.md` §UXR-1 landing record: named set RED 255 → 0, P1 750 → 0; the user's eyes = UXR-4.** | 1.0 | The user's report; first contact is the tutorial and it cannot be read. Smallest change, largest reach. |
| ~~S1b~~ **✅ LANDED October 9, 2026** | **the Settings additions** (the adjustability review's decisions 4 + 5) | Window mode + size picker; the terminal's default footprint as a viewport fraction; Ctrl+= / − / 0; Reset layout; a CONTROLS reference; the *Body text: Garamond · Plain* option; the sizing card from Settings — and the floor's residue from the whole-client census (the log tiers, six 15s). **Landing record `UX_UI_REVIEW_PLAN.md` §S1b landing record; named set still RED 0 / P1 0.** | 0.5 | Cheap, same seams; the review's "is anything missing" answer |
| S2 step 0 ✅ **LANDED October 9, 2026** | **the hook pays its way** | The pre-commit hook runs the full suite under pytest-xdist (`-n 8 --dist loadgroup`): serial 26:13 → **5:12** measured, the gate whole; two order-dependent pins fixed (an unseeded 30-draw dice test; an endpoint pin reading whatever world the previous module left in `backend.main`); the stall under xdist traced to child processes inheriting the worker's execnet stdin (now DEVNULL in a worker). Record: `CLAUDE.md` Workflow + Commands. **November 10, 2026 (your "Yes, split it"):** the suite had grown to 38,900 tests and the hook to 10:48, and the timed run read why — one `engine` group kept one worker busy for ten of those minutes. The lane is three (`tests/conftest.py` ENGINE_LANES: one window at a time, the headless harnesses beside it), the heaviest groups go first, 10 workers: **8:49** measured; what binds now is the suite's total work on eight cores and 16 GB (12 workers: 8:21, free memory down to 0.2 GB). Pins `tests/test_the_engine_lanes.py`. | 0.3 | The user's October 9 ask ("it takes sooo long"); every S2 commit after it pays the new price. |
| ~~S2~~ ✅ **LANDED October 9, 2026** | **CODE-4** (record `CODE_HEALTH_PLAN.md` §CODE-4) + **CODE-1 batch 1** (record §CODE-1; 20 of the batch's 46 levers retired — the 26 that landed in October keep their session; `tools/retire_lever.py` + the ratchet pin) | The docs diet (CLAUDE.md → rules + a one-screen state; STATUS/BUG_FIXES history to archives, the census tool reading both) + the lever-retirement tool and its first 100 levers | 1.0 | Pays back every session after it. The tool is proven on small modules before the monsters. |
| ~~S3~~ ~~S4~~ ✅ **S3 LANDED October 10, 2026** (the instrument — §3.0 landing record: the parse trace + the typed `why`, the metamorphic corpus 2,100 cases / 161 in the ledger, the third blind set 137 / 152 of 300; **S3b the same day: the findings fixed — the ledger 161 → 30, the blind set 162 / 170 of 300, 0 executed-other-than-meant**; S3's head **CODE-1 batch 2** ✅ **LANDED October 10, 2026** — 83 of the game_logic batch's 138 levers retired, 56 October ones kept; levers 645 → 562; record `CODE_HEALTH_PLAN.md` §CODE-1) → **S4 IN PROGRESS: part 1 ✅ LANDED October 10, 2026** (the Reading + the exit predicate + the vocabulary — §3.0 "S4 landing record, part 1": the ledger 30 → 0, the third set re-read 162 → 177, the sixteen command rows struck); the HOLD arm re-read 12 → 18 of 20; **part 2 ✅ the measurement, the same day: the FRESH fourth-author set reads keyless 119 of 300 (39.7 %) / keyed 134 — the ≥ 85 % done-when NOT met, the worklist DD0-11 … DD0-17 filed; part 3 ✅ the same day: both spines split byte-identical, the slot reader, DD0-11 … DD0-17 fixed, the fourth set re-read 119 → 145 / 141 (two runs, the dice); the FIFTH fresh author reads 125 of 300 as meant (41.7 %) / 241 read right by hand (80.3 %) — the done-when NOT met a second time; **RULED October 11, 2026: the instrument is RE-BASED — the done-when reads READ RIGHT BY HAND ≥ 85 % keyless + 0 executed-other-than-meant on a FRESH set, `as_meant` beside (§3.0 the ruling line); part 4 ✅ LANDED October 11, 2026 — the instrument (`unrehearsed_census.py --by-hand`, a hand file beside each record), DD0-18 and DD0-19 fixed (the fifth and sixth sets re-read 289 and 290 of 300 by hand, 0 executions), and the SEVENTH fresh author reads 255 of 300 by hand (85.0 %) with 0 executed-other-than-meant — MET at the floor; DD0-20 (its register) OPEN, owned by S5's head. S4 STRUCK.** | **DD-0 THE COMMAND ROAD** | The one deep dive the user asked for (§3.0): the parse trace on every response, the metamorphic corpus, a third blind author set, one `Reading` object through the pipeline (absorbs CODE-2's `_parse_with_mock_chain` + `_execute_one` splits), the "did I do what was named" predicate | 2.0 | The game's premise; the largest open pillar; where every review round found a P1 inside the fix. |
| S5–S6 (▶ IN PROGRESS: **the head, CODE-1 batch 3, ✅ LANDED October 11, 2026** — 66 of the four files' 78 levers retired, 12 October ones kept; levers 562 → 496; record `CODE_HEALTH_PLAN.md` §CODE-1 BATCH 3, which also files batch 5 for the 116 levers in the game_logic modules over 3,000 lines the plan had left unnamed; **DD0-20 ✅ LANDED the same day** — the seventh set re-read 255 → 294 of 300 by hand keyless (98.0 %), keyed 281 → 296, 0 executed-other-than-meant (§3.0 "DD-0 S5 landing record"); **DD-1 S6 THE INSTRUMENT ✅ LANDED October 11, 2026** — the sign-ability sweep (A = 11, B = 2), the treaty fuzzer (81 distinct violations in 7 classes over 10 × 1,000) and the answer-binding shuffle (4 misbinds, one class) built and read, DD1-1 … DD1-12 filed (§3.1 "DD-1 S6 landing record"); **Step 2 the structural fix ▶ NEXT**) | **DD-1 THE TABLE AND THE TREATY** | The diplomacy deep dive (§3.1): one `can_sign` verdict read by every surface that shows a letter, a chip, a price or a counsel line AND by the ratifier; the treaty state-machine fuzzer over the §70/§81 invariants; the three unbuilt verbs the depth campaign reached for | 1.5 | The second-largest open pillar by weight (10 rows, 5 P2); the quarter's P1s were all "the table said yes and the treaty said no". |
| ~~S7~~ (✅ **STRUCK October 11, 2026** — **Slice A LANDED** the same day: one exit for a pair, DD1-5 … DD1-11 fixed, the fuzzer **81 → 0** over 10 × 1,000 + the smoke seed, the shuffle **4 → 0** over 312 rows (§3.1 "DD-1 S7 landing record, Slice A"; rules §107); **Slice B LANDED** after the review pause: `treaty.can_sign` the ONE verdict read by every surface AND the ratifier, DD1-1 … DD1-4 + DD1-12 + SFR-B1 / B2 / B5 / D34 fixed, **the sweep 11 / 2 → 0 / 0** on every committed arm and the three seeds, the diplomacy pillar re-read 8.5 (§3.1 "DD-1 S7 landing record, Slice B"; rules `SYSTEMS_REFERENCE.md` §108). **DD-1 Step 3 the verbs = S8's head**; CODE-3 + DD-C = S7b) | **DD-1 Step 2 THE STRUCTURAL FIX** | Slice A: `cleanup_war_end` the one exit (every road restamps the instance), the client rule on ENTRY, the re-entry's stamps, the purpose on re-war, the round trip's three producers, the declaration's words, the display map's nouns. Slice B: `treaty.can_sign(world, letter) → Verdict` read by every surface AND the ratifier; DD1-1 … DD1-4 + DD1-12 + SFR-B1 / B2 / B5 / D34; the sweep 11 / 2 → 0 / 0 | 1.0 | DD-1 was sized 1.5 sessions; Step 2 takes this slot and the rows below move one down. |
| ~~S7b~~ ✅ **LANDED October 12, 2026** (three commits: `43dd8c59` CODE-1 batch 5 at its head — levers 429 → 358, `CODE_HEALTH_PLAN.md` §CODE-1 BATCH 5; `d495b2b2` `backend/errors.py` + DD-C — the save path's typed `SaveError`, every fault a sentence and a WARNING with its site, 40 of 40 injected faults reached the player over the commanded forty-turn campaign, §3 "DD-C landing record"; the third, the conversion — **silent handlers 367 → 6**, the residue named, 0 report sites in five played campaigns, `CODE_HEALTH_PLAN.md` §CODE-3 parts 1–2; rules `SYSTEMS_REFERENCE.md` §110. **CODE-3 DONE; DD-C DONE**) | **CODE-3** + **DD-C** | One `errors.swallow(ctx)` helper through all 368 silent handlers, narrowed where the type is obvious, a ratchet pin; **the save path raises and the player is told**; save/load fault injection over a 40-turn run | 1.0 | The silent class is the one that produced an invisible P1. |
| ~~S8~~ ✅ **TAKEN by DD-1 Step 3 THE VERBS — LANDED October 12, 2026** (§3.1 "DD-1 S8 landing record": `ask <ally> to return <province>`, `bid for <court>`, the truce's followers announced — SFR-D42 / D40 / D28 FIXED, rules `SYSTEMS_REFERENCE.md` §109, pins `tests/test_dd1_s8_the_verbs.py`; the head **CODE-1 batch 4**, levers 496 → 429, `CODE_HEALTH_PLAN.md` §CODE-1 BATCH 4). **CODE-2a moves one down; S7b (CODE-3 + DD-C) LANDED October 12, 2026.** ~~S8b~~ ✅ **CODE-2a LANDED October 12, 2026** (`CODE_HEALTH_PLAN.md` §CODE-2 "CODE-2a landing record": `_execute_attack` a driver of twenty `_attack_*` stages behind one `AttackContext`, `BASELINE_SERIES` + M1–M7 byte-identical with no re-record, functions over 500 lines 34 → 33, pins `tests/test_code2a_the_attack_is_staged.py`; the head **CODE-1 batch 6**, levers 358 → 231, §CODE-1 BATCH 6). **S9 UXR-2 is NEXT.** | **CODE-2a** | `_execute_attack` split into named stages behind one context object; pure refactor | 1.0 | The single largest function; every combat fix since July touched it. |
| ~~S9~~ ✅ **LANDED October 12, 2026** (`UX_UI_REVIEW_PLAN.md` §UXR-2 landing record. Six commits: A `77172273` the routed families (UXR-X5/X6), B `5a62690e` the named sizes + scroll, C `af7f1e79` the grips + the refit road, the review fixes `95b3a1b5`, D `7ce88863` the anchors, E the landing re-shoot. The law holds for every CanvasLayer, the allowlist is empty, and six screens plus the war HUD resize and remember (driven). Raw font-size overrides 72 → 18; the whole client reads 0 RED / 0 P1 at five resolutions. Rules `SYSTEMS_REFERENCE.md` §111; rows `BUG_FIXES.md` §UXR-2 UXR-X5 … X20. **S9b is NEXT.**) | **UXR-2** | The layout law: every panel anchors to a viewport fraction or clamps; a grip on the five big screens; the tutorial card resizable and theme-sized; the 268 font-size overrides reduced to named theme sizes | 1.0 | "Only some boxes are adjustable." |
| ~~S9b~~ ✅ **LANDED October 13, 2026** (`UX_UI_REVIEW_PLAN.md` §UXR-2's S9b landing record. Four commits: A `1f91f761` Text size, B `a472497f` HUD width + `[− ⌂ +]`, C `786839b9` the map's furniture, D High contrast. Text size at 150 % reads 0 RED with every text node scaled; Centred holds every HUD rect inside a 2560-px band at 5120×1440; the map's `map_small` 34 → 0; contrast under the floor 20 → 0. Rules `SYSTEMS_REFERENCE.md` §112; rows `BUG_FIXES.md` §UXR-2's extras UXR-X21 … X28. **S10 is NEXT.**) | **UXR-2's adjustability extras** (re-homed from S9 by the user's ruling, October 12, 2026 — `UX_UI_REVIEW_PLAN.md` §UXR-2 landing record) | Four rows filed against S9 that the layout law does not need, each with its own done-when and test: **UXR-D1**, a *Text size* slider for the theme's named sizes alone (needs part 4's diet first); **UXR-D2**, *High contrast*; **UXR-D3**, *HUD width: Full · Centred* plus a ⌂ Fit Europe button; **UXR-X4**, the map's own labels follow the Interface Scale (and the map tooltip's 11-px `draw_string` text, which no census sees). The rows are in `DESIGN_REFINEMENT.md` §UXR and `BUG_FIXES.md` §UXR-0 / UXR-1. | 1.0 | They land before UXR-3 so the review sees them. UXR-D4 (the Side Desk) keeps its own gate. |
| ~~S10~~ ✅ **LANDED October 13, 2026** (`CODE_HEALTH_PLAN.md` §CODE-2b landing records, slices 1–3. Three commits: `b135a7d0` `execute_command` = fifteen `_command_*` stages; `9e819cc4` `format_event_oneliner` = twelve `_oneliner_*` stages; then `_execute_strategic_command` = eleven `_strategic_*` stages. Functions over 500 lines 33 → 30; `score_run check` identical at every cut. **S10b is NEXT.**) | **CODE-2b** | The monster functions the two deep dives did not absorb: `execute_command`, `format_event_oneliner`, `_execute_strategic_command` (one each, as S8) | 1.0 each | DD-0 took `_parse_with_mock_chain` + `_execute_one` (38 and 11 lines). DD-1 was to take `_process_dialogue_choice` + `_ratify_treaty` and did not split them: they are S10b's. |
| ~~S10b~~ ✅ **LANDED October 13, 2026** (`CODE_HEALTH_PLAN.md` §CODE-2c landing records, slices 1–2. Two commits: `80b05b2f` `_ratify_treaty` = nine `_ratify_*` stages; then `_process_dialogue_choice` = nine `_choice_*` stages, cut by the tool's new elif mode. Functions over 500 lines 30 → 28; `score_run check` identical at both cuts. **CODE-2 is DONE. S11 is NEXT.**) | **CODE-2c** | The two DD-1 left whole (measured closing S10; the user's ruling, October 13, 2026): `WorldState._ratify_treaty` (1,024 lines, body mode) then `DiplomaticExecutor._process_dialogue_choice` (2,210 lines, ONE `elif` chain: the tool needs an elif-chain mode). One commit each, run straight through: the user's October 13 ruling made every decision in advance, so there is no review pause. Done when neither is over 500 and the cap reads 28; CODE-2's done-when is then met (`CODE_HEALTH_PLAN.md` §CODE-2c) | 1.0 | Net: DD-1's sweep, fuzzer and shuffle, `score_run check`, the series, byte-for-byte. |
| ~~S11~~ ✅ **LANDED October 13, 2026** (`UX_UI_REVIEW_PLAN.md` §UXR-3 landing record; the review `docs/audits/UXR3_REVIEW_2026_10_13.md`. Three commits and the close: `603d983f` the checklist frozen (`docs/UX_CHECKLIST_V1.json`: R1–R8, and 145 surfaces in the ten groups), `db565b1a` the evidence (five resolutions, the action probe, the consistency census, the fit report), `1cca0d31` the reading: three blind readers, two of three, **787 ✓ / 373 ✗** on 1,160 marks, the worst five named, 84 rows in `BUG_FIXES.md` §UXR-3 — the review. Rules `SYSTEMS_REFERENCE.md` §113. **S12 is NEXT, re-sized to two sessions.**) | **UXR-3** | The look-and-feel review: every surface scored on the 8-item UX checklist at three resolutions, by three blind readers, fixes filed | 1.0 | The "full look feel ux review." Needs UXR-0's frames. |
| ~~S12 (two parts)~~ ✅ **LANDED October 14, 2026; S12 STRUCK** (`UX_UI_REVIEW_PLAN.md` §UXR-3 part 1 and part 2 landing records; the closing re-read `docs/audits/UXR3_REREAD2_2026_10_14.md`: **787 → 977 → 1,149 of 1,160 ✓**; seven items at 145 of 145, R2 134; **no surface under 6** (82 → 9 → 0); 134 surfaces at 8 of 8; 74 of the 78 rows FIXED with their re-reads, 7 re-homed to UXR-4 (S15) with frames, reasons and decided fixes; UXR-X28 to S12b's head. Part 1: six commits `de86a83c` … `46f668ef` and the close; part 2: eight commits `56fe00b0` … `d34cbe91` and the close. The top five groups read 104 of their 115 surfaces at 8 of 8 — the eleven short are R2 marks the user reads at UXR-4. **S12b is NEXT.**) | **UXR-3 fixes** | The review's own rows (`BUG_FIXES.md` §UXR-3 — the review: 83 of its 84; the end screen's copy row is S14's), worst surfaces first. Part 1: the three popups never shot, then the classes: R3 by token, R5/R6's inert controls, R4 by file. Part 2: R6's driven proofs (a war-room mode of the action probe against a sandboxed backend), the never-pressed controls, the per-board hierarchy, the rows found while reading, and the closing re-read. Done when the top five groups read 8 of 8, no surface reads under 6, and every row is fixed with its re-read or re-homed with a reason (`UX_UI_REVIEW_PLAN.md` §UXR-3) | 2.0 | Re-sized by the S11 close (October 13, 2026): 373 ✗ in 83 rows, three surfaces never shot, and R6's hand-offs need a driven proof the harness does not have yet. |
| ~~S12b~~ ✅ **LANDED October 14, 2026; S12b STRUCK** (four commits on master, `4b863aad` … `2a14b290`, and the close; `DESIGN_REFINEMENT.md` UXR-D4's landing record, `BUG_FIXES.md` UXR-X28 FIXED; rules `SYSTEMS_REFERENCE.md` §114; records `docs/audits/uxr_d4/`. **UXR-X28:** the map's furniture 71 overlaps → 0 at five resolutions, dock closed and open. **UXR-D4:** the six screens pin non-modal in the right third; the HUD and the map's view give the dock its third; the driven proof — a pinned ledger survives a command, a popup and an end turn beside a live map — passes against a sandboxed backend; the census reads 0 RED / 0 P1, 0 cut lines, 0 map overlaps. **S13 is NEXT.**) | **UXR-D4 "The Side Desk"** | **Its head: UXR-X28** (moved from S12 at its close, October 14, 2026 — the map's furniture at the whole-map view, measured with the dock open and closed; the harness first records the map tier's rects; `BUG_FIXES.md` §UXR-2's extras). Then: a layer-50 screen pinned NON-modal in the right third beside a live map. Ruled October 13, 2026 under the user's delegation; the contract is `DESIGN_REFINEMENT.md` UXR-D4. Done when a pinned ledger survives a command, a popup and an end turn; test `tests/test_uxr_d4_the_side_desk.py` | 1.0 | The one feature a 32:9 player names first, and the user plays at 5120×1440; it lands before DD-B so the campaigns use it. |
| ~~S13~~ ✅ **LANDED October 14, 2026; S13 STRUCK — done-when NOT met, every row filed and homed** (`docs/audits/DD_B_FRESH_EYES_2026_10_14.md`; records `docs/audits/dd_b/`; rules `SYSTEMS_REFERENCE.md` §115; four commits on master: `a4fd195b` the instrument, `2ca0fed5` / `fb6d751e` / the close the three roads. Three players who had read nothing played 20 turns each in the client at 5120×1440 — conquest, diplomacy-first, the sea, all to Turn 21, 1,075 actions, 0 SCRIPT ERRORs; the ONE judge reads 0 P1 (it learned two reply shapes, 0 committed census orders moved). 96 player rows → **69 causes: 11.5 rows per 10 turns, 3 P1** (per road 14.0 / 16.0 / 12.5). 62 rows to **S13b** (`BUG_FIXES.md` §DD-B), 9 design questions to `DESIGN_REFINEMENT.md` §DD-B for the user at S15. **S13b is NEXT.**) | **DD-B** | Three fresh-eyes hand-played campaigns IN THE CLIENT at the user's resolution, three roads (conquest / diplomacy-first / the sea); defects per 10 turns as the metric | 1.5 | The 16.5 is the honest number; nothing else measures a new player. |
| ~~S13b (four parts)~~ ✅ **COMPLETE October 19, 2026** | **DD-B fixes and the rulings' builds** | `BUG_FIXES.md` §DD-B: DDB-1 … DDB-62 (P1s first), the rulings' builds DDB-R1 … R7, the siblings DDB-X1 … X3 and the two rows brought forward DDB-X5 (DW-2) and DDB-X6 (the naval rail alerts) — the nine design rows ruled October 14, 2026 under the user's delegation (`docs/audits/DD_B_RULINGS_2026_10_14.md`). ~~**Part 1**~~ ✅ **LANDED October 14, 2026** (`08c54539` the P1s, `6f360d03` the table; rules `SYSTEMS_REFERENCE.md` §116): the P1s with D8 / D9 built (DDB-1; DDB-2 with "France is asked"; DDB-3 with "a truce pauses the shared war"), the table's P2s (DDB-4 … 12) and DDB-X5 FIXED; its sweep found DDB-X7 … X11 (X7, X8, X10 FIXED; X9, X11 head part 2); the series byte-identical on every arm. ~~**Part 2**~~ ✅ **LANDED October 15, 2026** (`8f3f1141` the head, `33643c45` the table, `cd8f3210` the field; rules `SYSTEMS_REFERENCE.md` §117): DDB-X9, DDB-X11, DDB-13 … 20 and DDB-22 … 44 FIXED; its sweeps found DDB-X12 … X22 (all FIXED but X17, which heads part 3); the series byte-identical on all eighteen arms. ~~**Part 3**~~ ✅ **LANDED October 15, 2026** (`eba57ba4` the head, `ab6314a9` the orders, `89db8acc` the garrison and the retreat; rules `SYSTEMS_REFERENCE.md` §118): DDB-X17 FIXED; the rulings' builds DDB-R1 … R7 BUILT (ask first; the muster gate widened; no auto-end; the arm refused; the peace's sink; the capitulation at 4:1; the withdrawal named); DDB-X1 … X3 FIXED; its sweeps found DDB-X23 … X25 (all FIXED); `BASELINE_SERIES` re-pinned once, by DDB-X3 (the AI's retreat onto an ally's soil), every other arm byte-identical. ~~**Part 4**~~ ✅ **LANDED October 19, 2026** (`94ce4c44` the code, then the close; rules `SYSTEMS_REFERENCE.md` §132): DDB-21 (a corps on soil its court holds by title is home; ONE embark rule), the voice (DDB-45 … 53), the client (DDB-54 … 57, driven and walked on `SOVEREIGN_PORT=8007`, `docs/audits/ddb_s13b_client/`) and the sea (DDB-58 … 62, DDB-X6) FIXED; its sweeps found DDB-X26 … X32 (all FIXED); the series byte-identical with every part-4 seam up and down (`tools/_ddb_s13b4_series_arms_final.json`). **S13b COMPLETE — 0 rows homed to S13b OPEN; S14 is NEXT.** **The sibling sweep holds in every part** (the rule above the table). Done when every row is FIXED with its test (`tests/test_ddb_s13b_<slice>.py::TestDDB<n>`, `tests/test_ddb_s13b_the_rulings.py::TestDDBR<n>` / `TestDDBX<n>`); DD-B's re-measure is S14e | 4.0 | Added by the S13 close and re-sized by the rulings (October 14, 2026): 62 rows + 7 builds + 5 siblings and brought-forward rows, P1s first. The re-measure moved to S14e so it reads the new features too. |
| ~~S13c (five parts)~~ ✅ **COMPLETE October 19, 2026** — **CC-0 + CC-1 ✅ LANDED October 15, 2026; CC-2 ✅ LANDED October 15, 2026; part 2 (CC-3) ✅ LANDED October 17, 2026; part 3 (CC-5) ✅ LANDED October 18, 2026; part 4 (CC-4) ✅ LANDED October 19, 2026** | **CC "Click & Command"** (brought ahead of S13b part 4 by the user, October 15, 2026: "lets focus on comamnds"; the four features they picked — names clicked into the line, "March here", select-then-click orders, smarter typed chaining — plus the creative extras; the plan `~/.claude/plans/sorted-yawning-clover.md`) | **Every click order travels the same `/command` road as typed text, the rules stay in the backend, and a half-typed line is never destroyed.** ~~**Part 0**~~ ✅ CC-0 "The line is the player's" + CC-1 "Click names into the line" — type-through, offers held beside the line, every sender retiring the end-turn latch, the panel chip's wire guard, the front piece wins; a map click while the caret waits for a name writes it, Shift-click always, the suggestion row clickable, the map lights the province the draft names (`BUG_FIXES.md` §CC: CC-X1 … X5 FIXED, and CC-X10 — the next order's keys dropped after Enter, found by the row's own capture; pins `tests/test_cc_click_and_command.py`, driven by `tools/cc_client_harness.gd`). ~~**Part 1 CC-2 "March here"**~~ ✅ (landing record `SYSTEMS_REFERENCE.md` §121; the boot drift census 1,000 / 1,000 and 72 / 72) — `strategic.march_quote()` extracted from the question desk's reach answer (one builder; AP by `strategic_order_ap(order_type="MOVE_TO")`), `GET /march_quotes`, the panel's March here / Support / March & attack rows, drift-pinned against `/command`, and CC-X8. ~~**Part 2 CC-3 "Select, click, Enter"**~~ ✅ (landing record `SYSTEMS_REFERENCE.md` §128; pins `tests/test_cc3_select_click_enter.py`) — select a piece (the ring, the strip), the ETA tint from one pathfinding pass per rung of the road law (`GET /march_reach`, pinned equal to `march_road` and `march_quote` on every province), the ghost road, the confirm card on the exact quote (`GET /march_quotes?marshal=…`; modal, Enter / Esc its own, placed clear of the road it confirms), drag-to-order with an 8 px threshold, the Esc ladder and the clearing rules; CC-X11 … X13 FIXED (an enemy known by his fog chip is the attack's target; a line filled by code lets the selection go; a restored terminal stands on its newest line); the Mode C walk on `SOVEREIGN_PORT=8007` (`docs/audits/cc3_client/`). ~~**Part 3 CC-5 "The war table"**~~ ✅ (landing record `SYSTEMS_REFERENCE.md` §129; pins `tests/test_cc5_the_war_table.py`) — every standing order an arrow along its remaining road (the player-only `tactical_state.order_road`, derived — our corps only, pinned) with its ETA badge and a Cancel / Change card (one cancel road through `/cancel_order`), `.` the next idle marshal, Ctrl-click groups on ONE card summed against the pool and sent one line at a time down the typed road, stopping at the first question or refusal (the named-list line is CQ-8's relay by ruling — the landing record says why); CC-X14 … X16 FIXED (the literal march's detour in the quote and the reach, the Orders tab's cancel on the one road, the stale road head); the Mode C walk (`docs/audits/cc5_client/`). ~~**Part 4 CC-4 "Chained orders"**~~ ✅ (landing record `SYSTEMS_REFERENCE.md` §130; pins `tests/test_cc4_chained_orders.py`; commits `d6a0cd8d` the head, then the builds) — CC-X6, CC-X7, CC-X9 and CC-X17 at its head; `arrival_verb` (march … then fortify / hold / drill / defend, done free on arrival; a `move to` with such a tail is the march); the contradiction asked first, nothing spent, with the order that gives both offered beside the line where it is coherent (the user's D6); the standing contingency ("if Mack advances, fall back to Lorraine" / "… attack") on its own field, watching only what the holder sees, fired free at the turn's end; CF-5 and the siblings CC-X18 … X24 FIXED (a conditional line is never an interrupt's answer; a cautious holder's works rise at the turn's end); the Mode C walk on `SOVEREIGN_PORT=8007` (`docs/audits/cc4_client/`). Done when every part's pins pass through the hook, the driven attribution arms are byte-identical (or each movement attributed and named), and a Mode C walk on `SOVEREIGN_PORT=8007` shows each gesture | 5 parts (CC-0 + CC-1 done) | The user asked for it by name; CC-0's fixes (the turn ending mid-draft, the overwritten draft) were live defects in the command road every other row's player uses. **S13c COMPLETE (row CC complete); next: S13b part 4 (✅ LANDED October 19, 2026), then S14.** |
| ~~S13d (one part)~~ ✅ **LANDED October 15, 2026; S13d STRUCK** (`BUG_FIXES.md` §PC: PC-F1, F3, F5, F6 FIXED with the sweeps' PC-X1 … X4; rules `SYSTEMS_REFERENCE.md` §120; pins `tests/test_pc_peace_conundrum_fixes.py`; the series attributed — `BASELINE_SERIES` byte-identical, the commanded CMD-H campaign re-timed from turn 11 by PC-F5 alone; the report's B–E stay the user's) | **PC — the peace conundrum's fixes** (`docs/audits/PEACE_CONUNDRUM_2026_10_15.md` §4 A; the report's B–E expansions are the user's to rule) | `BUG_FIXES.md` §PC: PC-F1 (name the ally), PC-F3 (the war panel shows the score the peace math reads), PC-F5 (the AI reads this turn's score), PC-F6 (the decisive credit and the holding garrison), each with its sibling sweep. Proposed October 15, 2026 as its own session; if not started by S14, it heads S14 | 1 | The live campaign that asked "why won't Austria make peace" found two scoring defects and two legibility gaps on the road every war ends by. |
| S13e (**four parts**, one session each — ✅ COMPLETE October 17, 2026; the user's calls October 16, 2026: "assure these items are next up in work", then "make all decisions and make this work next before rest of work" — ahead of S13c part 2, which follows it with S13c parts 3–4 and S13b part 4) — **part 1 ✅ LANDED October 16, 2026** (`SYSTEMS_REFERENCE.md` §122), **part 2 ✅ LANDED October 16, 2026** (`SYSTEMS_REFERENCE.md` §123), **part 3 ✅ LANDED October 16, 2026** (`SYSTEMS_REFERENCE.md` §124), **part 4 ✅ LANDED October 17, 2026** (`SYSTEMS_REFERENCE.md` §127; pins `tests/test_pc_rulings.py`; **S13e is COMPLETE** — PC-R7 (ii) heads S14; **S13c part 2 (CC-3) is NEXT**) | **PC parts 2–5 — the peace research's defects and its rulings, DECIDED** (`docs/audits/PEACE_CONUNDRUM_2026_10_15.md` Parts II–V; **§46 the gate record, October 16, 2026, under the user's delegation: B folded into C, C, D, I, E, H, G and J decided, F unchanged, K — Talleyrand's counsel alive — added** ("we want to make sure tallyrand recs work better … arent just set in stone and boring"); builds `BUG_FIXES.md` §PC **PC-R1 … R8**) | ~~**Part 1 — the one verdict and the counsel:**~~ ✅ LANDED October 16, 2026 — PC-R1 (i)–(iv) (the HARD_STOP a priced WARNING or a carry-in, owner `COALITION_SPEC.md` §6a.1; `carried_in_allies` read by the table's plan and the bilateral ratifier; `court_own_readiness` + §6a's loyalty term; `separate_peace_words` on every surface; F53's `to`) and **PC-R8** (`counsel.py`: a reading over the roads that carry, composed from the authored pools with a per-court memory, his own mind and the override tally, one builder for the wizard, the card and the table, and K item 6 — the road he names opens with the draft he priced); the P1s **PC-F9, F49, F50, F51**; the client's lies F48, F34, F67, F78, F65, F73, F76, F37; the counsel's rows F12, F35, F36, F40, F43, F10, F25, F88; siblings PC-X5 … X7. The sweep A = 0 / B = 0, the fuzzer 0, the series byte-identical on eight arms (`tools/_pc_s13e_series_arms_final.json`). The Part IV M1 / M3 / M5 frames re-shot (`docs/audits/peace_client/`). ~~**Part 2 — the truce and the dictated peace:**~~ ✅ LANDED October 16, 2026 — PC-R2 (D: the ledger and the war's age kept through the truce and the collapse, exhaustion held, the two signed exits and the collapse with the hope predicate read once by the expiry and the AI's ask, the one wording F44), PC-R3 (I: the player's clause types by tier priced by the player's scorers, the offer history's ratchet, the indemnity to the war with sureties held until paid, the refusal's price on the Charges / the petitions / the panel, the regime arm; the ulm pin), PC-R1 (v) (the ally's bill from the desire profile, F81's standing, the two Pressburgs' line, F70); F59, F69, F82, F87; the table's authoring holes F54, F56, F52, F62; F13, F22; siblings PC-X8 … X12. The series byte-identical on seven arms (`tools/_pc_s13e2_series_arms_final.json`), the sweep A = 0 / B = 0, the fuzzer 0; the M7 / M8 frames re-shot (`SYSTEMS_REFERENCE.md` §123). ~~**Part 3 — the scores and the clock:**~~ ✅ LANDED October 16, 2026 — PC-R4 (E: each court on its OWN pair for the base and the tier, the 0.10 stake floor — covered, not consulted, never a veto; a burdened court always consulted; the payee credited in full; the league's letter dry-run as the player's, written by contribution on the writer's own pair — F63), PC-R5 (H: +8 kept; occupation +1 a province, subsidy ±2, finance +2, named on the war popup and the HUD; the gate reads the live rate; F42, F31, F20), PC-R6 (G: caps kept, decay then cap, the shield down with the capital held and a ticking that falls, the fill shown, the trend drawn — F84; every ±100 literal pinned; F38, F39); F55, F71, F60, F61, F27, F26; the coalition's shape F58, F66, F77, F79, F80 (at its root); the sea F64, F68; siblings PC-X13 … X20. The series byte-identical on fourteen arms (`tools/_pc_s13e3_series_arms_final.json`), the sweep A = 0 / B = 0, the fuzzer 0; the M1 / M2 frames re-shot (`SYSTEMS_REFERENCE.md` §124). ~~**Part 4 — the stake, the memory, the instruments:**~~ ✅ LANDED October 17, 2026 — PC-R7 (i) (J: the war titled by its stake on every surface — `war_title.py`, one builder; the table titles the same object); F41, F72; the AI's memory F57, F74, F75, F83 and F81's second road; F28, F29, F30, F33; F11, F14, F45; the instruments F85 (the fixtures driven / producible), F86; siblings PC-X21 … X27. **PC-R7 (ii) — the compensation clause, composed terms, the ally's bond — sized at the part's head and HEADS S14** (two sessions by §40 J; the row stays OPEN). F's reactivity re-read (the report's §47): on the Vienna-held board all ten levers move at least one court's answer (three only where G's decay or D's truce made them live). The series byte-identical on eleven arms (`tools/_pc_s13e4_series_arms_final.json`), the sweep A = 0 / B = 0, the fuzzer 0; the Part IV frames re-shot at 5120×1440 on both turn-6 boards (`SYSTEMS_REFERENCE.md` §127). Each part: the sibling sweep after every fix; a series attribution where a fix reaches the AI (`BASELINE_SERIES` attributed, never re-pinned blind); the DD-1 sign-ability sweep and fuzzer re-run where the predicate moves. **Done when:** 0 OPEN §PC rows; the Part IV frames re-shot on the two turn-6 boards so every peace moment names the road that carries and its price; the three Part V replays pass as tests (the Pressburg trade authorable and ratified with Tyrol to Bavaria; a truce that keeps the ledger; a dictated peace carrying a province on ulm). PC-F46 and F47 (layout) stay with UXR-4 at S15's head. | 4 | The research found the AI's beaten court silent where it should sue, Talleyrand's surfaces offering, pricing or drafting what the game then refuses, and his counsel a fixed string; the five peaces of the period showed what the machinery must sign. |
| ~~S13f (one part)~~ ✅ **LANDED October 17, 2026; S13f STRUCK** (gate + landing record `REFORMS_SPEC.md` §5a; rules `SYSTEMS_REFERENCE.md` §125; pins `tests/test_ao_the_army_order.py`; rows `BUG_FIXES.md` §CF: CF-1 and CF-9 FIXED, CF-2 and CF-3 STRUCK by the user, CF-5 folded into CC-4, CF-4 / CF-6 / CF-7 / CF-8 FIXED October 17, 2026 in a side session — rules `SYSTEMS_REFERENCE.md` §126, pins `tests/test_cf_the_four_rows.py`) | **AO "the army order"** — from the command-feel review (`docs/audits/COMMAND_FEEL_2026_10_16.md` §10) and the user's rulings of October 16–17, 2026 ("the army moves as one after getting the tech; before then the corps may follow a friendly unit, it just costs more; all army orders only work if Napoleon's authority is high enough"; then "make decisions and code it, make it work well") | **FOLLOW** — `Soult, follow Ney` / `march with` / `keep pace with` / `accompany`: a SUPPORT that stands (`standing_follow`), re-paths each turn, never lapses on "secure"; `follow <enemy>` is the PURSUE. **The fan-out** — `everyone fortify`, `all marshals march to Swabia`, `the army marches on Munich`: every corps in turn at its own price, the sum against the pool at the head, refusals named, the pool's edge named, an objection pausing the order (the popup) and the rest going on when it is answered — on the popup, interrupt and typed roads. **The army order** — with the Staff in force a collective standing order is ONE order at 2 actions for the Emperor's column (within 2 provinces of the sovereign), free and unasked for its members under the authority gate (70 carries · 50–69 a doubter refuses · below 50 the fan-out with the reason). The province panel's FOLLOW rows and THE ARMY row (a dimmed chip that names the reform until it is bought). "everyone retreat" and "everyone attack Mack" unchanged. Three questions left open to the user in §5a. | 1 | The group order was the typed road's largest hole (fortify is 15 % of everything a France issues) and the Staff's +1 was a thin reward for 9,000 gold; the user's ladder gives the reform its historical meaning. |
| ~~S14~~ ✅ **COMPLETE October 21, 2026** (part 1 ✅ LANDED October 20, 2026; part 2 ✅ LANDED October 20, 2026; part 3 ✅ LANDED October 20, 2026 — PC-R7 CLOSED; part 4 ✅ LANDED October 20, 2026 — SF-RR7, SFR-B3 / PC-X69 / DDB-X4 FIXED; **the Score Finish residue: SF-RR1 (ii) ✅ CLOSED by its re-read and SF-RR2 … RR6 ✅ LANDED October 21, 2026 (`SYSTEMS_REFERENCE.md` §137–§141) — the residue COMPLETE; its last sibling, RR6-X3, and the ending's copy row UXR3-F11 head S14b**) | **PC-R7 (ii) + SF-RR7 + SF-RR1 (ii) … RR6** | **Its head, PC-R7 (ii) "the moderate peace"** (ruling J's second half, sized at S13e part 4's head and moved here — `BUG_FIXES.md` §PC PC-R7, OPEN). ~~**Part 1 — the compensation clause**~~ ✅ **LANDED October 20, 2026** (rules `SYSTEMS_REFERENCE.md` §133): `territory_compensate` (`backend/game_logic/compensation.py` — paid: a third party's frontier province; pointed: the loser's own design recognised and licensed) validated, scored by both scorers, ratified by both ratifiers, authored from the guided rows, carried by the hand-off and asked by the AI's letter; the moderate Pressburg carries on the Vienna-held board (71 / 58 against the harsh 36); the siblings PC-X28 … X32 FIXED; the series byte-identical on four arms, IQ-6's courted drive re-measured and attributed. ~~**Part 2 — declared goals**~~ ✅ **LANDED October 20, 2026** (rules `SYSTEMS_REFERENCE.md` §134; sized at its head — the bond did not fit beside it and heads part 3): the War Purpose card and the AI's design war declare up to two ARTICLES (a province, an indemnity, a client — `backend/game_logic/declared_goals.py`), priced at the declaration in the treaty annex's per-province alarm on the declarer's slot; a declared article is legitimate at the table (the tier read's surprise skips it), the table opens on the declared draft, its guided rows lead with them and the counsel prices that draft first; every road that ends a war settles each article once, a dropped one refunding half its alarm; the series byte-identical on six arms. ~~**Part 3 — the bond**~~ ✅ **LANDED October 20, 2026; PC-R7 CLOSED** (rules `SYSTEMS_REFERENCE.md` §135): the league's no-separate-peace bond (Chaumont — `backend/game_logic/bond.py`), a dated D5 record of `kind="bond"` the paymaster mints for the member about to break ranks whom its gold can hold (GR5: France's Cabinet row "Bind <ally> to the War" calls the same mint); priced on each surface at its own gold rate — the break-ranks lines deeper, the table's component on her separate peace (−40 for a fresh 400-gold bond), the bilateral's (−12); a separate peace inside the term reneged as a broken bargain; France's bid (1,000 gold, or a compensation) offsets it — named by the counsel, offered at the table, staged by the Cabinet's "Outbid Britain's Bond"; the siblings PC-X52 … X60 FIXED; the series moved by the mint alone (Britain binds Austria at turn 10), attributed and re-pinned. The whole of (ii): the `territory_compensate` clause (the loser paid in a third party's province, or its design pointed elsewhere) validated, scored by both scorers, ratified by both ratifiers and offered by the AI; declared goals at the declaration plus composable articles at the table (a declared term dropped at the peace refunds part of its cost); the coalition's no-separate-peace bond priced; the moderate Pressburg (Salzburg for Tyrol) authorable and carrying on the Vienna-held board. Done when `tests/test_pc_rulings.py::TestPCR7` carries the (ii) pins and the series moved is attributed. ~~**Part 4 — SF-RR7 "the morning of the peace"**~~ ✅ **LANDED October 20, 2026** (rules `SYSTEMS_REFERENCE.md` §136; pins `tests/test_vp2_the_imperial_peaces_morning.py`): SFR-B3 ruled "Europe waits on Paris" and built — while the Congress sits and fewer than two great powers refuse it no new league declares against France (a brew holds at its last turn, the instant bar brews instead; the two-refuser gate untouched), the signing spends the alarm to the Armed Peace's watch (45) and dismisses any brew, and the page names what the peace bought; the PRESS arm's morning carries no league, the alarm reads 45; PC-X69 ruled (a bonded great power's Congress suit is her priced separate peace — the sue line reads the bond's depth, every surface tells it, the renege stands); DDB-X4 (the Congress's series arms flip fourteen live seams and re-read `BASELINE_SERIES` byte for byte); the siblings RR7-X1 … X9 FIXED. **Then the Score Finish residue resumes (NEXT),** with the October 13 rulings: EG-D3's bench for Spain, Sweden and Bavaria (SF-RR4) and EG-D1's checklist v1.2 re-band (SF-RR6); EG-D2 was ruled keep, with nothing to build | per spec | |
| S14b (gate + three parts; **its head ✅ LANDED October 21, 2026 — RR6-X3 one sighting rule (with RR6-X4 … X11) and UXR3-F11 the titled tally, `SYSTEMS_REFERENCE.md` §142; VP-1's gate ✅ RULED October 22, 2026 — `docs/VP1_DESIGNS_SPEC.md` (three roads, six designs, THE DECISIVE PEACE; its siblings `BUG_FIXES.md` §VP1); part 1 ✅ LANDED October 22, 2026 — the substrate unarmed, `SYSTEMS_REFERENCE.md` §143, the record §12 (VP1-X1, X2, X3, X9, X11, X12 FIXED; the Tilsit road no longer latches the Blockade, so VP1-RH carries part 3's done-when); part 2 ✅ LANDED October 22, 2026 — the road armed on the existing screens, in two landings, `SYSTEMS_REFERENCE.md` §144–§145, the record §13 (VP1-X4 … X8, X10, X13 and the finds X14 … X19 FIXED; the census reads 0 open VP1 rows); part 3 ✅ LANDED October 22, 2026 — the Acts of the Empire, THE DECISIVE PEACE stamped with its fifth register and the Verdict's +2, the arms (VP1-RH stamps on turn 13 and VP1-TH on turn 20 on all three seeds, VP1-CS on none), `SYSTEMS_REFERENCE.md` §146, the record §14 (the finds X20, X21 FIXED); condition (c) MET; **S14b COMPLETE**; ▶ NEXT — S14c, events, its gate first**) | **VP-1 "The Emperor's Designs"** (from ROADMAP 12, brought before the deploy October 14, 2026) | **France's own objectives**, on the nation-agendas substrate the AI's designs already use: a short deck of designs for France (each an objective with its progress shown on an existing screen — the Diplomatic Ledger's Balance of Europe and the morning dispatch — and a reward on completion), two or three paths with the branch irreversible, and a **decisive-peace triumph** that ends a campaign short of the Congress through GE's `record_ending` seam (mark and continue, as every ending). **The gate first**, ruled in its own session under the standing delegation (research, then rule; a reversal of a user ruling is flagged): the drafted questions (`docs/audits/ROAD_TO_EA_REPLAN_2026_08_03.md` §52), what the designs are (the Rhine / Italy / the Continental System / humbling a court — history-first, the user's lean), their rewards, how the triumph sits beside the Congress and the Verdict, and the two parked ideas it absorbs — WO-D4(b) winning by economic dominance and SF-ECON-1 "Acts of the Empire" (a gold road into the designs, the peace road's sink). Done when the gate is recorded, the designs are playable and pinned through the real endpoints, a commanded 40-turn arm completes one design and the triumph records, the series moved re-pinned with this row named, and the store page's entry condition (c) reads met | 3.0 | No road reached an ending in 20 turns, the peace road's second half was empty (DD-B), and the store page's own condition (c) asks for it. |
| S14c (gate + four parts; **the gate ✅ RULED October 22, 2026 — `docs/EVENTS_SPEC.md`: four letters (the Bavarian Match, the Throne of Holland, the Crown of the Reich, the Decree of Berlin), each gated on the board that makes its fork real; the situational class and Trafalgar / Tilsit struck with their covering surfaces (A1, flagged for the user); its siblings `BUG_FIXES.md` §S14C, S14C-X1 … X17; part 1 ✅ LANDED October 22, 2026 — the engine and its transport, unarmed, `SYSTEMS_REFERENCE.md` §147, the record §13 (S14C-X4, X6, X7, X8, X9, X13, X16, X17 and the finds X18 … X20 FIXED — reproducing X8 found every AI ultimatum's Yield and every offered crown's Accept closed as "a downgrade"); part 2's first landing ✅ LANDED October 22, 2026 — the client and the instruments, `SYSTEMS_REFERENCE.md` §147.7–§147.9, the record §14 (S14C-X1, X3, X10, X11, X14, X15 and the finds X21 … X23 FIXED, X2 closed by ruling — a standing call keeps the wizard lock; the census reads 0 open S14C rows); part 2's second landing ✅ LANDED October 22, 2026 — three letters armed, `SYSTEMS_REFERENCE.md` §147.10, the record §15 (the series byte-identical; the commanded arms meet the Match and Holland, attributed); part 3 ✅ LANDED October 22, 2026 — the Crown of the Reich and its special, the twelve matrix cells, clauses A–G, `SYSTEMS_REFERENCE.md` §147.11, the record §16; part 4 ✅ LANDED October 22, 2026 — the sweep, the walk, the close, `SYSTEMS_REFERENCE.md` §147.12, the record §17 (the finds S14C-X24 … X28 FIXED; 0 ceiling and 0 floor breaches on all 45 measured runs; the census reads 0 open S14C rows); **S14c COMPLETE**; ▶ NEXT — S14d**) | **Events and historical moments** (from ROADMAP §8.5 and the August 3 cut list, brought before the deploy by the user October 14, 2026: "add events to plan as well") | **An event engine on the existing transport** (as landed, A1): a moment is a decision letter on the incoming-proposal / mailbox road — two answers plus the free lapse — whose every effect runs through the closed op table of shared functions (gold, diplomatic points, a court's goodwill, a vassal's loyalty or autonomy, Europe's alarm, a law enacted), deterministically (Golden Rule 6). **A first authored deck for 1805–1807 — four letters**: the Bavarian Match, the Throne of Holland, the Crown of the Reich (the end of the Holy Roman Empire, a turn after the Confederation of the Rhine) and the Decree of Berlin, each gated on the board that makes its fork real, their dates varied per campaign seed inside authored bands (AI_INTENT D7's rule). **Struck, not deferred (A1, `docs/EVENTS_SPEC.md` §11):** Trafalgar's news (`naval.fleet_action_banner` names the fight when it happens), Tilsit (VP-1's decisive peace and the Verdict), and the situational examples — a marshal's quarrel (the marshal-petition channel), a province's unrest (a self-healing stat; the capture choice), a court's overture (the AI ladder's asks); the Confederation is VP-1's proclamation, so it gives the Reich its anchor rather than a letter of its own. Events about AI courts reach them through the same functions (Golden Rule 5). Paced by the one-foregrounded-crisis tempo rule (AI_INTENT §4.6a) so the log never floods (IGR-1). **The gate first**, under the standing delegation: does the derived drama already cover a moment (the August 3 memo's question), the deck's contents, the cap, and the **Diplomacy & Flavor Content Menu** (`DESIGN_REFINEMENT.md` 8.EVAL rows: marriage alliances, vassal personality events, secret treaties, the point-of-no-return popup …) picked at the same gate. Done when the gate is recorded, the engine and the deck are pinned, a seeded 40-turn sweep shows events firing within the cap on every seed, the client shows each as a decision with its consequences named, and the moved series re-pinned with this row named **VP-1 hand-off (October 22, 2026, `docs/VP1_DESIGNS_SPEC.md` §11):** an event on the Confederation of the Rhine, the end of the Holy Roman Empire, the Berlin Decree or Tilsit reads `world.imperial_designs` — it never fires on a forsworn road and never doubles a proclamation. | 4.0 | The empty second half of the peace road (DD-B), and the narrative the user asked for; the engine is new machinery, so it lands before the re-measure reads it. |
| S14d (gate + three parts; ✅ **COMPLETE October 24, 2026** — the gate ✅ RULED October 23 — `docs/TABLE_LESSON_SPEC.md` §0–§12, 48 siblings filed as `BUG_FIXES.md` §S14D; part 1 ✅ LANDED October 23 in two landings + part 1b — eight first-open lines on the shared save line, attached at the response edge, `SYSTEMS_REFERENCE.md` §148–§148.8, the records §13–§14; part 2 ✅ LANDED October 23–24 — the lessons' registry with the Danube byte-identical (§148.9, §15) and "The Table" (§148.10, §16: the Pressburg board tuned by `tools/_table_board_probe.py`, seven cards, the settlement door, 15 driven pins through the real overlay); part 3 ✅ LANDED October 24 — the Mode C walk, the frozen build's fourth file, the close (§148.11, §17); **A1 applied:** the done-when's "reaches the table on turn 1" reads as **mounts** in the campaign (true: 0 DP, 0 AP) and **signs** in the lesson, and the row was **re-sized 1.5 → 2.5** by its gate; the census reads 0 open S14D rows) | **The table lesson — the onboarding pass** (`DESIGN_REFINEMENT.md` 8.EVAL "Pre-EA Onboarding & Teaching Pass": R159 + "The Congress" lesson) | **Each core screen names the mechanic it shows** the first time it opens (the Cabinet, the settlement table, the per-court separate peace, the LAWS book, the Admiralty's camp and staging, the muster's free "what if" preview, VP-1's designs, an event letter), and **a second School of War lesson, "The Table"**: a short authored scenario that teaches a separate peace, a vassal proposal and Talleyrand's missions in a few steps, built like the Danube lesson. Built last of the new features so it teaches final mechanics (the roadmap's own warning). **S14c's hand-off (October 22, 2026, `docs/EVENTS_SPEC.md` §11):** the first moment letter names the mechanic when it first opens (the record, the board, what each answer does, the unanswered line are already on the letter — the line says what a moment of history is and that it waits two turns). Done when every core screen carries its line, the lesson plays through on the real client (the DD-B instrument) and its pins hold, and a new-player run reaches the table on turn 1 (**read as:** mounts in the campaign, signs in the lesson — A1) | 2.5 (1.5 at sizing; re-sized by the gate) | Every road to the table was shut on turn 1 for the diplomacy player; the settlement screens made most of DD-B's P2s; LAWS and staging went unexplained. |
| S14e (✅ **COMPLETE October 24, 2026** — measured; the done-when NOT met, its rows S14f) | **DD-B's re-measure** (moved from S13b part 5) | Three fresh players, the same brief and roads, 20 turns each IN THE CLIENT on the DD-B instrument (`SYSTEMS_REFERENCE.md` §115; rules §149), reading the game Round 0 will meet. **Measured October 24, 2026** (`docs/audits/DD_B_RE_MEASURE_2026_10_24.md`; records `docs/audits/dd_b/*_2026_10_24/`, `causes_2026_10_24.json`, `metric_2026_10_24.json` read by `tools/dd_b_metric.py`): three roads to Turn 21, 1,149 actions, 0 script errors; 35 rows → **35 causes = 5.8 rows per 10 turns (conquest 6.5, diplomacy-first 4.5, the sea 7.0), 1 P1** — the done-when (under 5 per 10 turns, 0 P1) **NOT met** by one P1 and five causes; against the first measure (11.5, 3 P1) the rate halved and none of DDB-1 … 62 was sighted again. Every row filed by DD-B's rule and homed to S14f (`BUG_FIXES.md` §S14E, S14E-1 … 35); the four design halves S14E-D1 … D4 (`DESIGN_REFINEMENT.md` §S14E) for the user. Nothing in the game changed; the instrument's four corrections are recorded in §115.3 | 1.0 | Measures the build external testers will get. |
| S14f (✅ **COMPLETE October 25, 2026** — part 1 October 24 — `SYSTEMS_REFERENCE.md` §150: S14E-1 … 15 and 31, D1 … D4; part 2 October 25 — §151: the nineteen P3s, the twelve homed siblings, D5 … D11 built (D7 on the user's yes), 145 siblings swept (seventeen by the re-play) and 127 fixed, the closing re-play `docs/audits/dd_b/replay_2026_10_25/`; the sixteen ruling-tied siblings wait on D12 … D20, two homed rows at the next session's head at the next session's head, before the deploy gate) | **The re-measure's rows** | The 35 rows S14e filed (`BUG_FIXES.md` §S14E), the P1 first, the sibling sweep in force (Rule 10). **Part 1:** the P1 S14E-1 with its ruling's build (S14E-D1, the march that fights unasked asks first), the other three halves as the user rules them (S14E-D2 the legitimacy tier reads the court's own slice; S14E-D3 the table's shut-out price kept and stated; S14E-D4 a floor on the war title's ground rung) — each defect half lands as written whatever the ruling — and the fourteen P2s S14E-2 … 15. **Part 2:** the nineteen P3s S14E-16 … 30 and 32 … 35 (S14E-31 fell to D4's build in part 1), the twelve siblings part 1 homed (S14E-X6, X22, X25, X31, X33, X36 … X39, X51, X63, X67), the seven rulings D5 … D11 as the user rules them, and the closing re-play of every sighting on the DD-B instrument (`tools/dd_b_play.py`, the cited frames re-shot). Done when every row is FIXED with its test (`tests/test_s14f_the_remeasure_rows.py::TestS14E<n>`) and the census reads 0 open S14E and 0 open S14E-X. **A third measure** is the user's call at S14f's close (the plan's rule homes a miss's rows and goes to the deploy gate; the diplomacy road already meets the done-when and the rate halved once — a 1.0-session measure on the three roads after S14f would read the build the testers get) | 2.0 | Sized at S14e's close (October 24, 2026): 35 rows + 4 rulings, two parts. The deploy gate (0 open defect rows) holds S15 until it is empty. |
| S14g (✅ **COMPLETE October 26, 2026** — measured; the done-when NOT met on the rate, met on the P1 bar; its rows S14h) | **DD-B's third measure** (called by the user at S14f's close) | Three fresh players, the same brief and roads, 20 turns each IN THE CLIENT on the DD-B instrument (`SYSTEMS_REFERENCE.md` §115; rules §154), reading the build the testers will get (master `a47bc116`). **Measured October 25–26, 2026** (`docs/audits/DD_B_THIRD_MEASURE_2026_10_25.md`; records `docs/audits/dd_b/*_2026_10_25/`, `causes_2026_10_25.json`, `metric_2026_10_25.json` read by `tools/dd_b_metric.py`): three roads to Turn 21, 990 actions, 0 script errors; 37 rows → **33 causes = 5.5 rows per 10 turns (conquest 6.0, diplomacy-first 7.5, the sea 4.5), 0 P1** — the done-when (under 5 per 10 turns, 0 P1) **NOT met on the rate** (four causes over) and met on the P1 bar for the first time (3 → 1 → 0); none of the second measure's 35 rows was sighted again as filed, five came back in part, 27 of the 33 causes are siblings of or partial returns of a fixed row. Every row filed by DD-B's rule and homed to S14h (`BUG_FIXES.md` §S14G, S14G-1 … 33 and the instrument row S14G-I1); the six design halves and the done-when's own question S14G-D1 … D7 (`DESIGN_REFINEMENT.md` §S14G; ruled as recommended October 26, 2026). Nothing in the game changed; the judge learned one reply shape (§154.3) | 1.0 | Measures the build external testers will get. |
| S14h (✅ **COMPLETE October 26, 2026** — part 1 the twelve P2s and D1, D2, D3, D6 (`SYSTEMS_REFERENCE.md` §155); part 2 the twenty-one P3s, D4, D5, S14G-I1, the five mentions and the re-play (§156); the census 0 open S14G rows) | **The third measure's rows** | The 33 rows S14g filed (`BUG_FIXES.md` §S14G, S14G-1 … 33, the twelve P2s first) and the instrument row S14G-I1, the sibling sweep in force (Rule 10) — and this time it carries each fixed sentence to every surface where its choice is made. **Part 1:** the twelve P2s with the four rulings' builds as ruled October 26, 2026 — all as recommended (S14G-D1 the liberation of an ally's ground; D2 the aggressive marshal's support interrupt; D3 which letters shut the Cabinet; D6 the bought-off court in the league) — each defect half lands as written whatever the ruling. **Part 2:** the twenty-one P3s, D4 and D5, S14G-I1, the five mentions the players' notes carry that no row does (`DD_B_THIRD_MEASURE_2026_10_25.md` §8) and the closing re-play of every sighting on the DD-B instrument from crafted saves (`tools/_s14f_replay_scenes.py`, as S14f part 2 did). Done when every row is FIXED with its test (`tests/test_s14h_the_third_measure_rows.py::TestS14G<n>`) and the census reads 0 open S14G. **No fourth measure** before the deploy (S14G-D7's recommendation; the user's call). **Part 1 ✅ LANDED October 26, 2026** (`SYSTEMS_REFERENCE.md` §155): S14G-1 … 12 FIXED, D1 / D2 / D3 / D6 BUILT, 55 siblings S14G-X1 … X55 filed and fixed (3 closed by pin or judgement), `BASELINE_SERIES` byte-identical; the census 22 open defect rows (S14G-13 … 33, S14G-I1) and 2 open design rows (D4, D5). **Part 2 ✅ LANDED October 26, 2026** (§156): S14G-13 … 33 and S14G-I1 FIXED, D4 / D5 BUILT, the five mentions S14G-M1 … M5 (four FIXED, M2 REFUTED), the sweep's S14G-X56 … X172 (90 FIXED, 27 closed), the closing re-play from fourteen crafted scenes (29 SEEN, 4 PARTLY, 1 NOT SEEN of 34; two finds X171 / X172 fixed); `BASELINE_SERIES` byte-identical; **the census 0 open S14G rows — 0 open defect rows, 0 open design rows: the deploy gate's condition holds.** | 2.0 | Sized at S14g's close (October 26, 2026): 33 rows + 1 instrument row + 7 rulings, two parts; both landed October 26, 2026. The deploy gate (0 open defect rows) is met — S15's build and clean-machine run are next. |
| S14i (**RULED October 27, 2026 — the user: "Take OCT27-D1 … D13 as recommended under the standing delegation; S14i builds them before S15." Part 1 ✅ LANDED October 27, 2026 (D1 … D7, `SYSTEMS_REFERENCE.md` §158); part 2 ✅ LANDED October 27, 2026 (D8 … D13, §158.11 … 158.18) — S14i ✅ COMPLETE: the census 0 open OCT27 design rows; S15 NEXT**) | **The enemy-AI sweep's design questions** | The thirteen questions the October 27, 2026 sweep's audits raised (`DESIGN_REFINEMENT.md` §OCT27, OCT27-D1 … D13, each with a recommendation; `SYSTEMS_REFERENCE.md` §157.12): the coalition's friction floor, the eclipse league's loyalty, the threat slot the shelter rungs read, the AI-to-AI table's shared-menace term, the sponsorship and bond stack and the rivalry's pace, the reserve's double count and the branded guarantor, the guarantor's other roads, the Ansbach latch and the one emergent design, the province letter, the courts' answers' seven measured gaps, the rungs' prices, the vassal roads, the generals' remaining class. The user rules each; S14i builds what is ruled with its pin (`tests/test_oct27_ai_sweep_batches.py::TestOCT27D<k>`), every behavioural change behind a seam and the series attributed per seam as the sweep did (`tools/_oct27_series_arms.py`). Done when every OCT27-D row is ruled — built, kept or rejected — and the census reads 0 open OCT27 design rows | 1.0 | Filed by the sweep, October 27, 2026: balance and design choices are the user's, never the code's. |
| S14j (**✅ COMPLETE October 27, 2026** — the user: "lets actually fix this economy before build … it shouldnt run away like this. in reall ife you need to maintain conquests"; `SYSTEMS_REFERENCE.md` §159, record `docs/audits/ECONOMY_REBALANCE_2026_10_27.md`) | **The economy rebalance** | Why a peaceful treasury ran away, measured (France's field army melts to 50–80k while its gross holds at ~4,350, so peace banked +3,000 to +3,800 a turn; nothing France holds cost anything; the crown term drew 1.2% a turn; the courts banked 70–95% of their income), and three amounts, the same for every court: **J1** a corps detached into a garrison keeps its pay (the courts' standing garrisons stay free — paying them emptied the coalition's war chests, measured and taken back); **J2** conquered soil costs 0.15 more of its base in every stability tier (IGR-E's judge unchanged); **J3** the Charges' crown term 30 → 250, and the AI's purse reads the Net before the Charges. The opening untouched (France's turn-1 bill 2,834, E1 0.722). Done when France's chest levels off under 40k and every court's under 35k on the four commanded seeds, the series is attributed per amount (`tools/_s14j_series_arms.py`), and the suite is green | 1.0 | Before S15 by the user's ruling; the RE spec's Edicts (RE-6) re-size against S14j's numbers. |
| S14k (**✅ COMPLETE October 28, 2026 — part 1 (armies, benches, the ceiling) and part 2 (the goals, the New Order) LANDED** — the user: "they should get armies or the ability to make them, we want the game dynamic", then "it should be possible for underdog stories, see EU4: generally the same but some runs are surprising"; plan approved in Plan Mode; `SYSTEMS_REFERENCE.md` §160, record `docs/audits/COURTS_IN_ARMS_2026_10_28.md`) | **The courts take the field** | Nine courts booted with no army and no bench, three more had one general and no bench, and the force limit's one floor let a one-province court arm toward 94,000. **Part 1 — armies, benches, the ceiling:** K1 Saxony's observation corps of 1805 (Zezschwitz, 15,000) and Portugal's army (Bernardim Freire, 12,000) at boot; K2 a bench for every court that fought (Portugal, Saxony, Hesse, Hanover, the three clients; Denmark, Naples and the Ottomans beside their one general), Sardinia and the Papal States garrisons only; K3 a court with no general is called to arms by a design priced against it; K4 a satellite fights its lord's war by its contingent; K5 the force limit's floor reads the court's tier (60k / 30k / 15k). **Part 2 — the underdog road:** goals for the courts that have none (Saxony's Wettin Crown on Posen, Hesse's Westphalian Duchy; neutrality designs for Portugal, Hanover, Switzerland; Denmark's Scania and the Ottomans' Black Sea Shore behind their neutrality), tuned to "a minor opens a war of its own on 1–3 of 10 ambient seeds" — by the courts' statecraft weight (Saxony −8, Hesse −12) once the two banded relations measured inert (`SYSTEMS_REFERENCE.md` §160.11; shipped: 1 of 10); the Ottoman New Order (Nizam-i Cedid) as a one-row law (R6 amended; a `force_limit` effect raising its floor to the major tier). Done when each part's measure (the commanded arms, the conquest road on three seeds, the ten-seed sweep, the checklist like for like) keeps F1 and the coalition breaking the conqueror, the series is attributed per row (`tools/_s14k_series_arms.py`), and the suite is green | 2.0 | Before S15 (the parent session's routing; the user may rule part 2 after the deploy). |
| RE (**✅ COMPLETE November 2, 2026 — RE-5 the close landed (§26; `SYSTEMS_REFERENCE.md` §168): the Mode C walk on 8007, the reach review (the user: "Keep all seven"), the dial's instrument; the four tiers closed; brought BEFORE S15 by the user's ruling, October 31, 2026: "NOPE EVENTS FIRST DO IT IN NEW SESSION" (`docs/RECURRING_EVENTS_SPEC.md` §0c)**; **RE-1 and RE-2 ✅ LANDED October 31, 2026 (§19, §20; `SYSTEMS_REFERENCE.md` §161, §162); RE-3 ✅ LANDED November 1, 2026 (§21; §163) — the deck ARMED in the shipped scenario, the reach re-measured on 52 runs, the Rhine road unmoved against an unarmed control; RE-H ✅ LANDED November 1, 2026 in two commits (§22; §164) — H0 the Haiti letter's bill alone, `bites` on the floor half by the user's word so the letter APPEARS (16 of 52 runs, the passive board's first affair at T6–T9), tier 1 "the letter" closed; then the squadron — five of the line at the naval module's own odds, home or lost on a seeded roll, the fate's amber morning line, the Admiralty's line (tier 4's letter), then Decrès to headquarters (ERR-5); RE-C ✅ LANDED November 1, 2026 (§23; §165) — the Correspondence, the home of the letters: a page of the Dispatch with the desk, the offing, the answered letters with their receipts, echoes and fates, the set-aside and the closing record, tier 2 "the home" closed; RE-R ✅ LANDED November 2, 2026 (§24; §166) — the reactions: the echo on the answer's response, the marshal's remark, the morning's receipt in both views, the Moniteur's COURTS line, the remember line, the seal's key forwarded (RER-1), tier 3 "the reactions" closed; RE-6 ✅ LANDED November 2, 2026 in two commits (§25; §167) — the Edicts: a decree for a term on `reforms.effect_terms`' second source (expiry derived from the turn), the three offers armed with their citations (the Magazines, the Remounts, the Camps of Instruction), the LAWS book's EDICTS block, the courts' rung and verb at the same prices measured with the rung up — every road arm moved against the control, the letters alone moved none — then PARKED for the user's ruling and ARMED by the user's word the same evening ("Flip it on" — §25.6, a third commit: the reach, the spend, the roads, the probe and the series re-measured and re-pinned), RE6-1 … RE6-4 fixed; RE-5 the close next, with RE3-6 / RE3-7 / RE3-9 open for the user (`BUG_FIXES.md` §RE3)**; **✅ RULED October 27, 2026** — the user took every recommended default, the Edicts in principle; `docs/RECURRING_EVENTS_SPEC.md` §0; **the October 30 design pass ✅ RULED October 30, 2026 — every default, §0b P1–P20**) | **Recurring era events — "Affairs of State"** | **Not a defect row; it opens no ledger row. From October 31, 2026 it precedes S15 by the user's word.** The user asked whether the game has recurring events (gold sinks; brakes on a runaway France). The gate's measured answer: three recurring letters live on today's boards, on the moments engine with no new `WorldState` field — the Arch-Chancellor's letters, the Host's Claims and Berthier's war-time door — and the **Edicts**, ruled in principle as the honest recurring gold sink, with their three offers. The other seven conditional templates (the domestic setters, Imperial Governance, a Papal province, EC-5b's leakage, a court's authority regrowth) stay options, not promises. Slices RE-1 (the engine, unarmed), RE-2 (the client), RE-3 (the three armed), RE-6 (the Edicts, their contract written at its head), RE-5 (the close); a court-run deck struck by the ruling (§16). **The October 30 design pass** (`docs/audits/AFFAIRS_DESIGN_PASS_2026_10_30.md`; the mocks `docs/audits/affairs_mocks/`) added five sections, **ruled into the contract the same day (every default taken)** — §0b the twenty questions, §6.5 the Haiti letter (Decrès's squadron for Santo Domingo on the one expedition model, the Decline in standing where it bites), §12b the Correspondence (a Dispatch page) and the letter's dress, §12c the reaction layer, §16b the slices — adding RE-H (the Haiti letter, after RE-3), RE-C (the Correspondence) and RE-R (the reactions); `NAVAL_SPEC.md` NV-D5 amended to an allow-list, its pin at RE-H | **≈10.5 as ruled October 30, 2026, in four shippable tiers (§16b): the letter 5.5, + the home 6.75, + the reactions 7.5, + the squadron 8.75, with the Edicts 10.5** (the October 27 ruling's ≈5 = 3.5 + the Edicts' 1.5) | ◆ Before S15 (October 31, 2026, §0c), in §16's order — RE-1 the engine unarmed → RE-2 the client and the dress → RE-3 the three armed with H0 → RE-H the Haiti letter → RE-C the Correspondence → RE-R the reactions → RE-6 the Edicts → RE-5 the close — each its own commit and review pause, on today's unsplit `main.gd` and today's `main.py` (the safety valve at its current address, before S17c); the four tiers each their own STATUS line (§16b); first played in Round 0 (ROADMAP row 11); S15 follows RE, S16 and S17a–d the deploy. |
| AU (**✅ COMPLETE November 6, 2026 — the gate ✅ RULED November 3, 2026 (`AUTHORITY_CURRENCY_SPEC.md` §4 the rulings, §4.1 the readings for the user's confirmation, §5 the design contract, §6 the build, §7 AU-1's plan); the build BEFORE S15 by the user's ruling (Q7): seven slices, about 6.8 sessions, each its own commit through the hook and the user's review — **AU-1 the books and the figure ✅ LANDED November 3, 2026 (§6.1: the instrument on HEAD and its record, one writer with a cause at every write, the ring and `held` on the tracker, the chip beside DP, the dent the morning it lands, the boxes with their text, the word; residual 0 on every measured row; the series byte-identical); AU-2a the hits ✅ LANDED November 4, 2026 (§6.2: the Chancellor at any standing, the Host's Complaint clamped at the floor and said (the user's "Clamp it first", §6.2.5), the Claims of the Army, the word broken and Make Amends, the stakes told; the Chancellor 11 → 21 of 58 runs, the Host 20 → 9 at the floor and back to 20 clamped, the hoarder ends at 72; the series byte-identical on six arms); AU-2b the lumps and the Show ✅ LANDED November 4, 2026 (§6.3: the Te Deum, the Bulletin of the Field, the Return, the honour's payback seam, the Show's two Acts, the ceremonies; 64 Bulletins on 35 runs, the bled roads back by the field; the series byte-identical on seven arms); AU-2c the Bank and the Pope ✅ LANDED November 4, 2026, ARMED November 5 by the user's "Arm both" (§6.4, §6.4.6: the two letters authored — the Pope on the war with Britain and −10 with the Papal court by the user's answers, the Bank latched on the war outrunning the chest — and measured on 55 runs: the Bank arrives 5 times, the Pope 13; armed, the shipped records reproduce the review's on every run and the series is byte-identical on eight arms); AU-3a the three buys ✅ LANDED November 5, 2026 (§6.5: Decree it, By my word, Honour him and By Decree — each quoted and closed with its reason under 60, the recency rise; the shipped tree buys nothing and reproduces AU-2c's records, the series byte-identical on nine arms; a spender's arm buys in every campaign, never under 60; the band pin and the Mode C walk; AU-14 the courts' Decree parked with the flip, AU-17 the tier words heading AU-3b); AU-3b crowns and offices ✅ LANDED November 5, 2026 (§6.6: AU-17 one word for the figure at its head; Endow them on the Fontainebleau card and the Titles of the Confederation, the Princes' Dotations' second purse; the Proclamation authored and measured, re-premised on the eve of battle by the user's "Re-premise it first" and ARMED by the user's "Arm it" (§6.6.5, §6.6.6 — 28 arrivals on 21 of 55 runs, the Haiti letter 30 → 18); the shipped records reproduced, the series byte-identical on twelve arms); AU-4 the courts' flip — part 1 ✅ LANDED November 5, 2026 (§6.7: AU-19 fixed at its head — a capital lost only by its defender, 248 bookings → 1; the courts' writes built and PARKED, measured both ways); the flip ✅ LANDED November 6, 2026 by the user's "Flip, flat grip" (§6.8: AU-20 fixed at its head — the courts' Decree paid in authority, not gold; AU-5 decided, the flat 75; `BASELINE_SERIES` re-pinned at [16]); the row CLOSED (§6.8.4)**; the user's word, November 1, 2026, at RE-H's review: "we have to make authority a usable currency as well, assure that gets hit, it should be a push and pull … mark that for next after events; other uses for auth even if it's events"**) | **Authority as a currency — the push and the pull** | **The gate (the S14c pattern in its own session: two researchers, three designers, two judges, the synthesis, the user's rulings in Plan Mode).** The user took the historically fuller option on the band, the pushes, the pulls and the regrowth, and the recommended default on the display, the courts and the placement. **Q1 the band:** 71–95, nothing by waiting; purchases allowed down to 60 (the letters' Declines keep 71, the Claims never under 80; new gains stop at 95; the field and the Temple reach 100). **Q2 the pushes:** "Honour him" (4) and "By decree" (5) on the marshals' cards; "By my word" the fifth objection answer (2/3/4/5 by trust tier; no trust cost, no defiance roll; a commanded loss −5 trust / −3 standing); "Decree it" a third answer on the Edict letters (5/3/4 standing in place of the gold, the same action); plus "Endow them" (6), the Titles of the Confederation and the Proclamation. **Q3 the pulls:** the Arch-Chancellor's letter at any standing (`bites: "floor"`), the Claims of the Army (−3 per marshal at fourteen turns unpaid while the chest could pay, never under 80), the word broken (−3 per strike, at most −6 an episode; Make Amends +2), the Host's Complaint (−2/−3/−4), the Bank's Panic and the Pope's Refusal as new letters authored at AU-2c's head; the hit is offered in every campaign, never forced. **Q4 regrowth:** the Te Deum (+4, war score ≥ +25, once per twelve turns per lord, in `cleanup_war_end`), the Bulletin of the Field (+4 and the field's dents repaid up to +8), the Return (the Council's dents up to 5), the honour's payback (+2), the Show (the Feast of Saint Napoleon +5, the Arc de Triomphe +8) and the ceremonies (+2 on Accept); nothing by waiting. **Q5:** a chip on the top bar beside DP, the dent in the morning line with its causes, one quote on every button, the threshold boxes fixed, the word "Authority". **Q6:** the courts take the same rules through one writer of (world, lord), parked behind `courts_move()` and flipped in AU-4 on the user's word with the series re-pinned. **The survey corrected (§1.6):** the hoarder sits at 100 for forty turns, the war roads end at 47–55, the passive board at 70 by T7; the Chancellor's letter came once in 55 runs; the courts sit at 30–45 from T10 and never regrow; the threshold boxes print no text. **The slices (§6):** AU-1 the books and the figure (1.5) → AU-2a the hits (1.0) → AU-2b the lumps and the Show (1.1) → AU-2c the Bank and the Pope (0.6) → AU-3a the three buys (1.9) → AU-3b crowns and offices (1.0) → AU-4 the courts' flip (0.4); the first slice's plan §7; the instrument (`tools/_standing_trace.py`, the HEAD record first) and the series rig with function seams. | the gate 0.5 ✅; the build about 6.8 in seven slices | the user's word at RE-H's review: the letters price their refusals in standing, and standing is neither spent on purpose nor felt at peace — the push and the pull must exist before the deploy ships the letters |
| S15-R (**▶ NEXT — the November 6, 2026 whole-game review and its tiers, BEFORE the deploy by the user's word ("do tiered implementation of all of these — make this happen after the bug fixes"); the record `docs/audits/GAME_REVIEW_2026_11_06.md`; the rows `BUG_FIXES.md` §GR (63 open at filing) and `DESIGN_REFINEMENT.md` §GRD (36); Step 0 ✅ November 6, 2026 — the record, the rows and this row committed**) | **The review's defects, then dynamism** | **Tier 0** — the verified defects in nine slices, each its own commit and review: T0-A the turn's recovery (✅ November 6, 2026 — TURN-2 an exception inside `advance_turn` wedged the campaign, now the close resumes; TURN-1 a court's crash row fogged out, now said; the fourteen console-only excepts report; `SYSTEMS_REFERENCE.md` §178), T0-B Rule 4 and the drill (✅ November 6, 2026 — COMBAT-1 the drill bonus never consumed by a garrison assault, now one reset `consume_drill()`; COMBAT-2 the HOLD/hold case-mix, now case-blind; COMBAT-5 the clamp; `SYSTEMS_REFERENCE.md` §179), T0-C the command road's silences (✅ November 6, 2026 — CMDFEEL-1 … 7, 9, 10, 15 and the two harness rows: the null march with an attack leg refused free and the leg named; the stance verb with a place; the objection's alternative vetted by the executor's peace-soil rule; the parser's province-first, army-after-the-verb, Emperor-as-subject and terrain-hold readings; "probe" and "appoint"; no War Purpose card under the fresh-peace floor; the levy names its man; the driver refuses an unknown script key and prints a MARSHALS row; `SYSTEMS_REFERENCE.md` §180), T0-D small fixes and the books (✅ November 7, 2026 — twenty-three rows: the purse read without the tab's rows, the edicts read the store first, the summary's one bucket and the index rebuilt only when a corps moved, the offer history capped; the applied loyalty, the short chest named, the neutrality floor, the white peace's words, the plural possessive; a sleeping design wakes silently, the regen never deletes men, the player in hand, every trait names its code path, the player's lead keeps the player's rule in the AI's four ranged rungs, the bankrupt named in the driver's purses; the garrison counter said once; the repeal rung, the post-break states, the dead wrapper and the second blockade copy; GR-18 closed as not an engine defect — Paget's capture, which the drifted shut-out arm no longer stages, carried Britain's turn-8 offer — its re-stage GR-66 to T0-I; `SYSTEMS_REFERENCE.md` §181), T0-E the sibling sweep of FA-N72 (✅ November 7, 2026 — P3.9, BOTH stagnation attack arms and P4.25 read FA-N72's brakes: the first three through `_engageable_enemies`, the storm by the pair stamp its region target always wrote (the futility counter never keys a garrison — CA8-19, pinned); GR-37 the errors tally surfaced per-run in the driver's meta.json `errors_tally` and FAULTS lines, the boot resetting the process-global counter; `SYSTEMS_REFERENCE.md` §182), T0-F the eclipse brew (✅ November 7, 2026 — the brew reads the league's own formation gate at BOTH brew sites and a failed expiry rests the chanceries and says the effort collapsed: jena 5 announcements → 0, friedland 5 → ONE, resolved; a refused design ask rests the ordered pair — OCT27-13's reader at last — the every-6 cadence stretched to 6/12 alternating; §182.3), T0-G the Staff and the Edicts (✅ November 7, 2026 — the rung saves only for a Staff its chest can REACH (the purse ceiling against `_purse_bar`, ONE saving predicate, the counsel's hint the sibling) and a saving court's gold edicts are HELD, the authority Decree open; T8 re-measured: STILL MISSED and not by the saving rule — 0 of 4 before, after and on both attribution arms, all four rivals held by the CHEST 40 of 40 turns — S14j war-economy drift, the residue the user's (GRD-37, RF-3's half per the spec's own rule); THE series mover is GR-15 alone (`BASELINE_SERIES` re-pinned at [19]; the rig's arm 0 and T0G-EDS reproduce the prior byte for byte); §182.4–§182.5), T0-H one re-record chain on the final tree (✅ November 7, 2026 — the reach, the probe, the standing record (59 arms, residual 0), the road record (the decisive peace on TWO benchmark seeds now; RE3-7's kept dated), the standing rig (the flip's kept; the fresh ALL reproduces the re-pinned `BASELINE_SERIES` byte for byte — the re-pin's closing self-check), the flip record recomposed, the buys (all four of AU-3a's purchases taken in play), the benchmark compared — directional 7.57 → 7.69, 12 of 14 pillars exercised, THE VOLTE-FACE firing on the benchmark; every record-value pin re-seated with its cause; `SYSTEMS_REFERENCE.md` §183), T0-I the benchmark's own arms (✅ November 7, 2026 — VOLTE READ, not re-staged: the beat fires on T0-H's live benchmark arm, byte-pinned; SEA re-staged to the post-S14j chest's own curve — the yard at loop 4, the commission at loop 8, the landing quoted and SAILED, naval F2 green; the shut-out arm's blind attack-by-names removed, GR-66 CLOSED — Britain sues at T8 on austerlitz and marengo, and on historical Spain destroys Paget before France can reach him, the GR-18 ruling standing, the per-seed truth recorded; `commanded_provoke40.json` + the DRAMA arm, GR-2 FIXED and GR-3 MEASURED — 13 objections pressed, the chest spent, the trust cost on the row, and the defiance road priced shut at full authority, the design question filed GRD-38; the digest rows DIP-3 (incoming proposals' TERMS) and ECON-1 (the treaty lump on the books); AIF-9, AIF-10, LAW-5; the record `tools/_t0i_benchmark_arms.json`, the rules `SYSTEMS_REFERENCE.md` §184; **the seven harness rows' status cells closed November 9, 2026** — GR-9, GR-10, GR-14, GR-17, GR-64 and GR-65 re-read at ab2d43ea by their own repros and standing, GR-11 (ECON-1) found NOT fixed for a treaty that is no peace and completed at the cause (`receipt_gold` on the treaty event, the driver's `rollover_treaty_lump`; §184.6) — the census 0 open defect rows). **THE DYNAMISM TIERS — RESTRUCTURED November 7, 2026 ("The Concert and the Awakening"), by the user's word ("rereturucture plan r making game more dyanmic perhaps we incoporate rising nationalism too and dont make rivals an exact copy of euiv? but soemthing for the era …"); OWNING SPEC `docs/DYNAMISM_SPEC.md` (the gate record §0: Q1 the deploy cut ✅ RULED "After the Questions"; Q2–Q6 standing with defaults, put at each tier's head); the thesis — Europe a society of courts: conquest spends standing, ambition sits at the era's named tables, nationhood awakens under occupation; everything expressed through letters, instruments and the table, never a tooltip number.** **Tier 1** — ✅ LANDED November 8, 2026 (`SYSTEMS_REFERENCE.md` §185; pins `tests/test_tier1_the_seed.py`): a bare New Game ROLLS a readable seed (`roll_campaign_seed()`, adjective-noun-NN, `secrets`-fed — the ambient RNG untouched, never `historical`) and SHOWS it — the reply's message, the first morning's briefing line (boot only, both renderers), the load dialog's rows, the menu's seed box prefilled from GET /test's `suggested_seed` (kept or overtyped; only Begin carries it); precedence explicit > SOVEREIGN_SEED env > roll, so the suite (conftest pins the env), every harness arm and every rig keeps today's boot byte for byte and NEVER rolls; a School lesson never rolls (a lesson's beats are identical for every player). **Tier 2** — Europe varies (gate record `AI_INTENT_SPEC.md` §3.8.2 ✅ RULED November 8, 2026 in Plan Mode — the standing band catalog recorded, the new bands ruled, the story class defined with its event-type contract; `SYSTEMS_REFERENCE.md` §186): T2-1 ✅ LANDED November 8, 2026 — DY-0's columns and the story class in the sweep, the pre-band baseline archived (`tools/_dy_signature_baseline.json`, a chain alone: story classes 9 of 10, the floor the Concert must beat; pins `tests/test_dy0_the_signature.py`), T2-B ✅ LANDED November 8, 2026 — the ruled bands authored (readiness ±6 on the majors' first designs, Russia none; the lean as banded statecraft `weight_mod` over the eligible set; resolvers + validator clauses + the roster widening; the dated re-record: story classes 10 of 10, historical byte-identical; `SYSTEMS_REFERENCE.md` §187); carrying DY-0's columns from day one (`questions_turned`, `awakening_events`, `rank_promotions`, `guarantees_given`, `formations` — `DYNAMISM_SPEC.md` §7); T2-2 ✅ LANDED November 8, 2026 — peace closes the theatre (the fresh-peace clause in the ONE coveting predicate, `coalition.fresh_peace_turns_left`, the design sleeping DERIVED — Austria signs and turns to the Eastern Question — and waking at the floor's lapse or the war's return; dormancy never satisfies, the phantom United Netherlands caught and pinned; the dated re-record holds 10 of 10 with historical byte-identical; `SYSTEMS_REFERENCE.md` §188); T2-3 ✅ LANDED November 8, 2026 — Prussia's hook (the bandwagoner, statecraft-derived: joins the stronger side of a live AI-vs-AI war against the weaker side's leader at relation < 0, the ally-entry join idiom, one join a turn; reneges ONCE a campaign when the scales turn, the quota a `participant_meta` stamp; the dated re-record holds 10 of 10 — marengo alone moves, Prussia joining Hesse's war on Hanover at T20 and Hanover falling at T23, historical byte-identical; `SYSTEMS_REFERENCE.md` §189); T2-4 ✅ LANDED November 8, 2026 — Russia's two shores: the quiet-window sleep (a contain design sleeps once the court's own war with its hegemon has been over 8 turns — the ended-war witness required, never-fought stays armed, WAR or ARMISTICE wakes it at once; the arbiter stands down and `gulf_and_straits` wakes; DERIVED from the war stores, never dice — pin 22 and the unbanded deck untouched, no scenario line moved; the dated re-record holds 10 of 10 with ZERO ambient movers, historical byte-identical — the road to the second shore is the player's own peace; `SYSTEMS_REFERENCE.md` §190); T2-5 ✅ LANDED November 8, 2026 — Prussia's second design: `swedish_pomerania` (the drawn Stralsund), seated BEHIND the guard so the Ansbach trap and the S14k neutral posture stand — the claim a belligerent Prussia presses once the Hanover question is settled; boot-invisible on every seed, no band, no readiness, no seam; the §12.7 restraint annotated (`SYSTEMS_REFERENCE.md` §191); T2-6 ✅ LANDED November 8, 2026 — the casting band, **TIER 2 COMPLETE**: the seed casts ONE understudy from (Saxony, Bavaria, Denmark, Naples) — its first ACQUIRE boots at its deck's head (the live-first ruling) with the bold dial (8, band [4, 12]) over its lean; Bavaria's and Naples' decks authored (the Tyrol boot-live; the September Treaty + the Roman Expedition — Spain alone remains S14k-3's residue); historical casts nobody; marengo's cast Saxony joins the fight and Switzerland SURVIVES; the DD-1 twin-letter catch fixed at the ratify chokepoint, all ten committed arms A=0 (`SYSTEMS_REFERENCE.md` §192). The lawful lucky nation. **Tier 3** — the strategist (gate record `AI_INTENT_SPEC.md` §13.2 ✅ RULED November 8, 2026 in Plan Mode at the tier's head — the aim-set deliberately narrow, enemy soil never automatically in-aim; "chains C and D" resolved as the tier's closing chains): **T3-1 ✅ LANDED November 8, 2026** — the march metric offline from the digest, the dated baseline the tier's starting DEBT (397 ambient outside-aim captures, 22–72 per seed, Austria 11–26 on every one; `SYSTEMS_REFERENCE.md` §193); **T3-2 ✅ LANDED November 8, 2026** — `war_council.war_aim` on the existing objective record (the derivation moved home, the instrument delegates; the words speak the OUTSTANDING object; three surfaces fold with zero client changes; zero ambient movers, the debt 397 unchanged; `SYSTEMS_REFERENCE.md` §194); **T3-3 ✅ LANDED November 8, 2026** — the leash (`aim_pull_set`, the at-war pull toward the stated object, the recall riding the aim) and its conduct rule by the user's word (an at-war court annexes only its pull or an enemy's seat); AI-3c found already built at Stage D, Q1 re-verified; the debt 386 → 208 on every seed, story classes 10 → 8 the honest cost (`SYSTEMS_REFERENCE.md` §195); **T3-4 ✅ LANDED November 9, 2026** — the terms (a court holding its aim offers peace on it: AI–AI the aim's provinces ceded by treaty, AI–player P8-Aim at 25 — P8 found already built; "held" = a delivered gain; ten aim peaces, story classes held at 8, the debt 208 → 228 a purse butterfly on austerlitz, Hanover saved on marengo — `SYSTEMS_REFERENCE.md` §196); **T3-5 ✅ LANDED November 9, 2026 — TIER 3 COMPLETE** (the terms made consistent by the user's "do what's best" — the lenient aim peace only for a loser still standing, a broken loser paying and every peace signing a held aim over by name; the conduct rule binding the harness France; chain C reproduces T3-3's world-lines, against T2-6 story classes 10 → 8 and the debt 386 → 208; chain D France's entry 245 → 194 — `AI_INTENT_SPEC.md` §13.3, `SYSTEMS_REFERENCE.md` §197); **T3-6 ✅ LANDED November 9, 2026** — occupation is not annexation (an AI peace keeps its aims and hands the rest back; the gate measures `annexations_outside_aim`; the kept debt 42 → 7 ambient, 8 in the AI-France harness — the spoils of eliminated minors, owned by Tier 4 — `SYSTEMS_REFERENCE.md` §198). **Tier 4** — THE ALARM OF EUROPE (`DYNAMISM_SPEC.md` §3, DY-1): every AI court's annexation writes threat against the CONQUEROR at the one capture chokepoint (`add_threat`, the serialized `threat_by_target`; the player's captures write nothing new); the instruments are the existing ones — the guarantee rung, the brew, the eclipse; alarm is never a number on a player surface (Q6 — Talleyrand and the Balance tab say it in words); plus promotion's first teeth (§3b, DY-1b: a minor that fulfils its design and holds its grounds enacts its promotion law — the Porte's New Order generalized; rank moves force limit, call weight and table standing). **The gate ✅ RULED November 9, 2026** (`DYNAMISM_SPEC.md` §3c, in Plan Mode — five census corrections; the erasure rule "sign at the last" added as row DY-1c, the T3-6 residual's mechanism; Q5 teeth at once, Q6 words only, each the user's "your call"); **T4-1 ✅ LANDED November 9, 2026** — the Alarm (an AI court's capture alarms Europe against its house — 6 a province, 12 a capital, 8 a third court's client — and an alarmed neighbour gives its word for the next victim, only where it binds against the conqueror alone; Prussia's word for Bavaria against Austria at turn 7 on austerlitz, lodi and ulm; story classes 8 → 10; the kept debt 7 unchanged, T4-2's; the AI-France harness's AI courts 8 → 7; `SYSTEMS_REFERENCE.md` §199); **T4-2 ✅ LANDED November 9, 2026** — sign at the last (§200); **session A ✅ LANDED November 10, 2026 — TIER 4 COMPLETE** — T4-2b the court removes (a court whose seat is signed away to another AI court moves it and returns with its capital) and T4-3 promotion (rank derived from a law in force, the five crowns of 1806); the seat alone moves every seed, story classes 9 → 10; no court took a crown on either surface; the France band 28 / 27 / 26; one province left on the annexation line for the user (`SYSTEMS_REFERENCE.md` §201; the remaining plan in seven sessions, `DYNAMISM_SPEC.md` §2b — next, session B: Tier 5 whole). **Tier 5** — THE QUESTIONS OF EUROPE (§4, DY-2/DY-3 — the era's rivalry, deliberately not EU4's pairs): four authored Questions (German, Italian, Eastern, Polish), each provinces + claimants + a voice; the latch at the capture chokepoint; ONE deterministic envy term in `_derive_weight` (a claimant's gain quickens the other claimants' designs at that table); the "Question turns" beat; the Balance tab's Questions panel in words; DY-3 the Congress rules a Question (the tier's cut-first tail). **Tier 6:** THE AWAKENING (§5, DY-4/DY-5 — rising nationalism): a per-court scalar raised by occupation of home soil, a dictated peace, a squeezed client, the captured sovereign; cooled by years and home rule; three expressions first — the ulcer (occupier supply attrition on awakened soil, France included by Q3's default), the liberation levée (manpower surge on contested home soil), client drag or THE TIGER RIDDEN (a client of an awakened nation bleeds loyalty at low autonomy, gains it at autonomy ≥ 2); letters on the affairs engine, the Gazette naming the stirring. **Tier 7** — bounded timing dice, evaluated at the deploy gate and built only if the story-class count falls short of 4 (variance earned by content first; pin 14 bounds any dice). **Tier 8 — the marquee:** CROWNS & RECOGNITION (§6, DY-6/DY-7): `create_client` promoted to a first-class guided term, the marshal king (Murat in Naples — the roster loses its man, his glory satisfied, the passed-over take grievances), legitimist courts withholding recognition, the Congress granting it. **→ S15 THE DEPLOY** (Q1's ruling "After the Questions" REVERSED the same day, November 7, 2026, by the user's word, verbatim: "we should stop being afraid of adding conent to rush deploy cuts keep happening without my consent" — the Awakening and Crowns & Recognition ship BEFORE the deploy; no player-facing content is cut or moved post-deploy without the user's explicit word on that item; `DYNAMISM_SPEC.md` §0). Done when `tools/defect_census.py --open` reads 0 GR rows, the story classes read ≥ 4 of 10 by DY-0's signature with the historian test green on every seed, `annexations_outside_aim` reads 0 on the ten ambient seeds and for the AI courts of the AI-France sweep (amended at T3-6 — annexation, not occupation; the sibling sweep of T4-1 caught this cell unamended), the commanded arms' France band 23–28 holds, and §3.8.2, §13 and `DYNAMISM_SPEC.md` §0 carry the user's word | Tier 0 ≈ 4 · Tier 1 ≈ 0.5 · Tier 2 ≈ 3 · Tier 3 ≈ 4 · Tier 4 ≈ 2 · Tier 5 ≈ 2 · Tier 6 ≈ 3–4 · Tier 8 ≈ 4 · Tier 7 gated → S15 | ◆ Before S15, by the user's word of November 6, 2026; each slice its own commit through the hook and the user's review; the measure chains run alone. |
| BA (**row BA "the battle in acts" — BEFORE the deploy by the user's ruling of November 14, 2026 ("Before the deploy"); the gate ✅ RULED November 14, 2026 (`BATTLE_DIORAMA_SPEC.md` §15, the ten rulings of §15.2); BA-1 ✅ LANDED November 14, 2026 (§15.10; `SYSTEMS_REFERENCE.md` §219); BA-2 ✅ LANDED November 15, 2026 (§15.11–§15.12; `SYSTEMS_REFERENCE.md` §220)**) | **The battle in acts** | A battle that unfolds in five acts on the war table, each development made from a number the game already has, each corps moving by its commander's temperament, the dice shown and no longer re-rollable; then one order at the crisis. Four sessions, each one commit and one review, each after the first opening in Plan Mode: **BA-1 the dice and the acts** (✅ November 14, 2026 — WS-11 closed: a battle's dice are the campaign's where the server holds the campaign, a measuring tool's own world keeps the stream it pins; the five-act script inside the tableau's payload, fog-true for the player's side, the enemy's and a battle only watched; the plinths, the sequencer, the dice on the baize, Settings → Battle scenes; eight finds, `BUG_FIXES.md` §BA1 — six fixed; BA1-X4 the tableau at Text size 150 % and over and BA1-X8 a triumph's laurels on the seal and under Replay open at Session H's head); **BA-2 the board, the walls and the guns** (✅ November 15, 2026 — by the user's ruling on battle agency of November 14, "an enaging autobattler with abtract player feedback you are playing the emperor thew whole time": the order of battle, three seats a side and a reserve, Napoleonic movement; a garrison assault's and a bombardment's tableau on both roads, closing the garrison rider CA8-25; the plan of battle named in Act I from the orders the game already has and orderable at the attack row as the existing SUPPORT order; seven finds, `BUG_FIXES.md` §BA2 — four fixed; BA2-X2 a court's turn lost to a corps raised mid-phase and BA2-X7 Berthier's muster promising what an order does not deliver open (both since re-homed to BA-4), BA2-X6 the province panel scrolled onto a cut line open at Session H's head); **BA-3 the day's points** (§15.14 the gate — the user's "what if battles just have x amount of points in them and how you and enemy use them is at discretion": a great battle that hangs is fought in turns on points that are the battle's own, both sides; a small battle is told as before — with WS-16, NP-D1, BA2-X14's left half and BA2-X17. **✅ LANDED November 16, 2026** (§15.17: it stopped at its own measure — the session's `sense` bot read 28 / 22 / 23 — and was finished on the user's "do whatever is best not easiest": the measure re-read as eight seeds by nine arms against a rule written before the data, the deploy gate's reading 28 / 27 / 27, no rule or number changed; thirty finds of the finish, twenty-nine fixed and BA3-X5 filed for BA-4, §15.16); **BA-4 the roads and the fog ✅ LANDED November 16, 2026** (§15.19 the gate, §15.20 the landing record, §15.21 its review; `SYSTEMS_REFERENCE.md` §222 — the user's approval of BA-3's plan: BA2-X2, BA2-X7, BA2-X10 with the support order's approach rule, BA2-X12, BA2-X20 with the Gazette's news, BA2-X21, the two ticked rules — reinforcing pursuers count, the last hour bites; BA3-X2, BA3-X5 and BA3-X13 to BA3-X16; ONE re-read of the gate, on all three of its surfaces — **S15 reads the gate against BA-4's records**). Done when `BATTLE_DIORAMA_SPEC.md` §15.7's "done when" column holds for all four | 3.0 | The user, November 13 and 14, 2026: "i also want to improve the battle screen …" and "yes for the battle gate …"; ruling 9 "Before the deploy". BA-3's gate re-framed the rounds as the day's points (§15.14). WS-16 was BA-3's and is closed; BA2-X2, BA2-X7, BA2-X10, BA2-X12, BA2-X20, BA2-X21, BA3-X2, BA3-X5 and the four rows BA-3's review filed (BA3-X13 to BA3-X16, §15.18) were BA-4's and are closed (November 16, 2026); the weak-spot review's other open rows, BA1-X4, BA1-X8, BA2-X6 and BA2-X16 stay S15's. |
| OC (**row OC "the rulings built" — BEFORE session H by the November 17 rulings (`docs/audits/OPEN_CALLS_RULED_2026_11_17.md` §5, row BA's BA-6, under the user's "leave no open calls or anything make decisions yourself soundlt with research"); ✅ LANDED November 18, 2026 (`SYSTEMS_REFERENCE.md` §226; the ledger `BUG_FIXES.md` §OC)**) | **The rulings built** | Four slices and one measure: **OC-1** the courts' purse (GRD-15 a law buys what is used; GRD-37 / GRD-14 / GRD-28 the Staff saved for without the upkeep reserve; GRD-21 a cheap rung keeps a turn of upkeep; GRD-29 a cure is never stranded by an edict), **OC-2** the Emperor's purse (GRD-20 a deficit one turn in three accrues; GRD-19 restlessness priced by the province), **OC-3** the Strangulation's letter (BRIT-1), **OC-4** golden rule 1 (GRD-34). Done when each ruling's pin in `tests/test_oc_the_rulings_to_build.py` is a behaviour test, the measure is recorded (`tools/_oc_*_2026_11_18.json`) and the deploy gate still reads MET — **met**: arm 0 the commit before on every surface, the band 26 / 27 / 28, the gate MET with its clause 2 read on thirty ambient seeds by the user's ruling (`DYNAMISM_SPEC.md` §7); GRD-21's two closing courts read to their cause (war), T8 still the recorded miss | 1.0 | Ruled November 17, 2026 (BA-6); built November 18, 2026 — the plan approved at its gate; the user's "deep research and best decision" (OC-3's proof) and "make best deciison for gameplayt im confused by your wording do research" (clause 2). |
| IC (**row IC "Independent Command" — BEFORE session H by the design's D23 and the user's standing rule that content is not cut or pushed back to protect a date (`docs/INDEPENDENT_COMMAND_SPEC.md` §15); Session 1 ✅ BUILT November 19, 2026 — the desk (`SYSTEMS_REFERENCE.md` §229) and directives (§230), both pushed; the design's version 6 written November 20, 2026 by the user's "review the new autonomous generla conmcept … full reveiw and u[pdates" (§19.4; the ledger `docs/audits/ic_focus_groups/round4_review_ledger.md`). Sessions 2–4 had no home in this table until that day**) | **On his own — buttons, typed tasks, judgement, the enemy's plans** | Sessions of one commit and one review each, each opening in Plan Mode: **Session 2 ✅ BUILT November 20, 2026** (`SYSTEMS_REFERENCE.md` §231) — IC-7 the buttons for every simple order (IC-V4), IC-8 the line for tasks with its read-back and word table (IC-V1, IC-V2, and the typed road's rows moved here from Session H's head: UI6-X70, X73, X74, X75, WS-12 with GRD-33, WS-14), IC-9's first half, exact orders (IC-V3 closed by a guard); **Session 2b ✅ BUILT November 20, 2026** (`SYSTEMS_REFERENCE.md` §232) — IC-9's second half: the trust crisis's "Grant Autonomy" replaced by a task to prove himself and the old engine deleted (ledger row IC2-D1, closed — handed on at Session 2's checkpoint, the fork its plan had decided beforehand; by the user's rulings in its Plan Mode it has no call-back and runs longer on a roll); **Session 3 ✅ BUILT November 21, 2026** (`SYSTEMS_REFERENCE.md` §233) — IC-10 on his own (the order, Tonight, the count and its law), IC-11 the men differ (R-VARIETY) — with the user's direction of November 20, 2026 at its head: the men really act, work with each other and help their friends (R-ACTS, R-TOGETHER, R-FRIENDS); **Session 3b ✅ BUILT November 22, 2026** (`SYSTEMS_REFERENCE.md` §234) — IC-12 an army's task (one list, its commander on his own, the rest following him) and "take the war goal", handed on whole by Session 3's decided fork (ledger row IC3-D1, closed); **Session 4** (November 22, 2026; `SYSTEMS_REFERENCE.md` §235) — IC-13 the voice ✅ BUILT; IC-14 war plans BUILT and switched OFF (the measure's rule written first was missed — the user's call, `BUG_FIXES.md` IC4-D1); the mood and the hunt measured and left off. **Session 4b** — the plans switched on once the twenty wide seeds are read (the user's ruling of November 22, IC4-D1); IC-15 what you learn (natures on every screen, what was learned shown with its age, captured orders told, the spy's words); the user's ruling of November 22 — a marshal given autonomy is his own commander, your orders guiding him: he takes the initiative and never sits still in a war (IC4-D3, the spec's D40); the voice read again; the closing measure. Done when every rule of the spec's §13 is met on the final tree or the report says which was not, and the census lists no IC row but the two Session H owns (IC2-N1, IC3-N1) — **✅ BUILT November 23, 2026** (`SYSTEMS_REFERENCE.md` §236): his own judgement — an AI whose decision tree your goals weigh, "never sits still" struck by his correction (D40 as corrected) — his move at the start of the turn (D43), IC-15 whole, IC4-N1; every Part 1 rule met; the plans read and kept OFF (the gate's clause 2) and the voice's last clause missed — both back to the user; **Session 4c** — the user's three answers (the price of a chance off held ground, the plans, the voice), done when the census lists no IC row but IC2-N1 and IC3-N1; **✅ ROW IC COMPLETE November 23, 2026** — the three answered the same day (`SYSTEMS_REFERENCE.md` §236.8): the price kept at 12; the war plans fixed (a plan drawn only by a court at war with France) and, shown the measure, switched on ("Switch them on"); the voice passed ("Count it as passed"); the census lists no IC row but IC2-N1 and IC3-N1 (Session H's) | 3.0 | Session 1 by the user's Plan-Mode rulings of November 19 ("One list for all", "Yes, named armies", "Desk, then directives"); version 6's three rulings from his words of November 20 (the spec §1.1); about three sessions — sizing, not pressure; one line to reverse. November 20, 2026: Session 2 built the same day; Sessions 2b, 3 and 4 remain (still about three sessions). November 21, 2026: Sessions 2b and 3 built; Sessions 3b and 4 remain (about two sessions). November 23, 2026: Sessions 3b, 4 and 4b built, and Session 4c's three answers carried out the same day — the row is complete; row FR, then row TU, then Session H (the user's word of November 23, 2026). |
| FR (**row FR "the five open rows" — BEFORE session H by the user's word of November 23, 2026 ("after this give pro,mpt for a session to update tutorial so it reflects all updates we made and ficx Five defect rows remain open can eb mul;tiple sessions"); the five rows moved here that day from Session H's head; the prompt is `docs/NEXT_SESSION_PROMPT.md`, its first block; Session FR-2's design is `docs/WEAK_SPOT_FINDS_SPEC.md` (written November 23, 2026, at FR-1's head: the twelve finds read in the code, first readings, find 12's rule written before the data, the split)**) | **The five open defect rows** | **Session FR-1** — the four rows on the player's screen, one pressing pass at the first player's setup (Interface Scale 1.8 on 5120 × 1377) and the small window, one commit: WS-10 (a docked ledger leaves the bare digits to the war room and turns its books on Alt+1–8, its lead line saying so — the ruling `docs/audits/OPEN_CALLS_RULED_2026_11_17.md` §3), IC3-N1 (the actions counter's hover says what an action is, a chip that writes into the typed line says so, the Congress tab says what a titled province is before it uses the words), PW3-D1 (at least five courts on the Cabinet's first page without scrolling at 1.8 on a 765-px-tall view), IC2-N1 (the command line shows at least forty characters at that setup); done when the four rows are closed in `BUG_FIXES.md`, each with a behaviour test and its strict xfail dropped, IC3-N1's blind reading met, and the census lists WS-R alone — **✅ BUILT November 23, 2026** (`SYSTEMS_REFERENCE.md` §237): the four rows closed, each with a behaviour test driven in the real client (`tests/test_dd_b_the_client_hands.py::TestRowFR1TheFourRows`, `TestRowFR1AtTheSmallWindow`); two older defects found on the way and fixed — FR1-1 the pinned flag written where no reader looked (UI-6's stand-aside had never fired), FR1-2 a long reading lifting the command window's head under the top bar; IC3-N1's blind reading 15 of 15; the census lists WS-R alone; committed as 8dd99217 and pushed at the user's word ("Push it"). **Session FR-2** — WS-R, the weak-spot readers' twelve finds: each confirmed in the code and fixed under its own id with a behaviour test and rule 10's sweep, or refuted with its reason; find 12 (a bombardment's war score) settled by a rule written before the data; a fix that moves a measured world-line re-pins the standing series with its history; done when the census lists no open defect row and `TestWSRTheReviewsUnconfirmedFinds` passes (the design `docs/WEAK_SPOT_FINDS_SPEC.md` §6; mind its §1 — the WS-R row must close with ✅ CLOSED or FIXED at its head, never REFUTED, or the pin stays red) — **✅ BUILT November 23, 2026, all twelve in one session** (`SYSTEMS_REFERENCE.md` §238; the landing record `docs/WEAK_SPOT_FINDS_SPEC.md` §7): ten confirmed and fixed under their own rows (WS-R1 … WS-R5, WS-R7 … WS-R11 — each for the part that was real, the rest refuted in its row), one refuted (WS-R6), find 12 a farm by the rule written before the data and fixed (WS-R12: a salvo writes a won battle only past 5,000 dead); the four fixes that move a battle sit behind seams (`tests/_fr2_seams.py`: BANK, SHELL, FLOOR, SALVO) — the standing forty-turn series byte-identical on every arm (not re-pinned), the France band 28 / 28 / 26 (arm 0 the standing 28 / 25 / 26); the battle report's new rows passed by a blind reading in three rounds (Help & Keys' line on multiplied bonuses homed to row TU, `docs/TUTORIAL_UPDATE_SPEC.md` §3, §5); its review on a frozen copy found four defects of the session's own fixes, all fixed with tests (FR2-1 … FR2-4 — the worst, a province typed with an enemy hidden in it gave his name back); the census lists no open defect row and `TestWSRTheReviewsUnconfirmedFinds` passes; committed at the user's word (“Commit the working tree changes with a sensible message”, November 24), pushed November 26 with FUN-1 (“Push it”) | 2.0 | The release waits for 0 open defect rows, and these five were Session H's head. Row FR goes before row TU because the lessons show the keys, words and screens FR-1 changes. Sizing, not pressure. FR-2's design (§5) finds it likely two sessions — FR-2a the combat finds (1, 3, 4, 5, 7, 12), FR-2b the roads, the read-back and the client (2, 6, 8, 9, 10, 11) — which makes row FR about 3.0 if taken. FR-2 held all twelve in one session, so row FR stays 2.0. |
| FUN (**row FUN "make it fun" — BEFORE session H by the user's word of November 25, 2026 after his second play ("ITS STILL NOT FUN AND UX ISNT GRETA PLEAS EDO DEEP REVIEW OF GAMPLEY LOOP AND ARCHITECTURE", then "Yes, start FUN-1"); OWNING DOC `docs/GAMEPLAY_REVIEW_2026_11_25.md` (§5 the five sessions and their done-whens, the appendix FUN-1's brief); FUN-1's plan approved in Plan Mode the same day; **FUN-1 ✅ BUILT November 25, 2026** (`SYSTEMS_REFERENCE.md` §239; `BUG_FIXES.md` FUN1-1 … FUN1-19), committed (f3df82a4) and pushed at the user's word (November 26); FUN1-11 open, FUN-5's; **FUN-2 ✅ BUILT November 26, 2026** (`SYSTEMS_REFERENCE.md` §240; `BUG_FIXES.md` FUN2-1 … FUN2-27), committed and pushed at the user's word ("coe commit push"); its sixth point is **Session FUN-2b** (peace terms priced, `tests/test_fun2b_peace_terms_priced.py`); **FUN-2b ✅ BUILT November 27, 2026** (`SYSTEMS_REFERENCE.md` §241; `BUG_FIXES.md` FUN2B-1 … FUN2B-24), committed and pushed at the user's word ("code commit push"); **FUN-3 ✅ BUILT November 27, 2026** (`SYSTEMS_REFERENCE.md` §242; `BUG_FIXES.md` FUN3-1 … FUN3-26), committed at the user's word ("Commit the working tree changes with a sensible message", November 28) and pushed; **THE SECOND REVIEW, November 28, 2026** — the user's "look at the battles please its just numbers ticking … we want massive improvments", then "Yes, start FUN-B1": SECOND OWNING DOC `docs/GAMEPLAY_REVIEW_2026_11_28.md` (§3 the field, §6 the plan — three sessions on the battle BEFORE FUN-4 — §8 FUN-B1's landing record); **FUN-B1 ✅ BUILT November 28, 2026** (`SYSTEMS_REFERENCE.md` §243; `BUG_FIXES.md` FUNB1-1 … FUNB1-29), committed (78c65219) at the user's word ("Yes, commit it", November 28), pushed November 29 with FUN-B2 ("Push both"); **FUN-B2 ✅ BUILT November 28–29, 2026** (`SYSTEMS_REFERENCE.md` §244; `BUG_FIXES.md` FUNB2-1 … FUNB2-39; FUNB1-12 closed in it — the user's "Yes, open it first"), committed (89425a0c) at the user's word ("Commit the working tree changes with a sensible message", November 29) and pushed ("Push both"); the user's play of it — "Did who you put where change what you saw?" — "Yes, it did" (November 29); **FUN-B3 the roads onto the field — BUILT November 29, 2026** (`SYSTEMS_REFERENCE.md` §245), committed (4904cb8d) and pushed at the user's word ("so commit push then start b4", November 30); his play of it — "Did where your corps stood on the map matter in the battle?" — "Yes, it did" (November 30; at that play he said of the horse "they just shoot like normal units in the visual" — on screen it now rides and never fires, §245.12 — and then "Yes, it does"); **FUN-B4 the hand on the defence** homed by the user's ruling in FUN-B2's Plan Mode ("Marshal commands": in a battle that starts while the turn turns the marshal commands; the hand there is a session of its own, after FUN-B3), its plan approved November 30 ("sounds good make any changes you see fit"); **FUN-B4 — BUILT November 30, 2026** (`SYSTEMS_REFERENCE.md` §246; committed as 168b8278 and pushed December 5, 2026 at the user's word of December 4 ("If FUN-B4 isn't committed yet, commit and push it first (that's my word)"); his play of it — "When the enemy fell on you, was the battle yours to fight?" — still owed)**) | **Make it fun — the hands, conquest with a cost, goals, the battles fought on a field, the turn diet, the sea** | Eleven sessions, each ending with a build the user plays for 20–30 minutes and one question he answers. **FUN-1 the hands** — what the box under the cursor names is what the click does (left click, right click, drop); the selected general's line steady and honest; a refused sea crossing offers the landing as a button and a closed border the open-borders proposal; the Codex's landing line corrected; the fast test lane (`tools/fast_lane.py`); done when the real-window probe `tests/test_fun1_the_hands.py` passes at 5120×1377 / 1.8 and at 1920×1080 / 1.0 and the user's play answers "do the clicks and the line behave?". **FUN-2 conquest with a cost** ✅ — a fear of France per court, join rules with a border or a stake and three to a league, a declaration angering its target and the target's friends only, the "erase this country?" card, land that must be held or it rises, the "Who fears you" map mode (`tests/test_fun2_conquest_with_a_cost.py`). **FUN-2b peace terms priced** ✅ — every province priced at the table (its cost and how many more the court would give, said on the table), no whole country at one peace France's house signs, the guided table within what the war buys, land at the table frightening like a capture and land handed back calming (`tests/test_fun2b_peace_terms_priced.py`). **FUN-3 goals** ✅ — France's goal ladder, Ulm to Tilsit (thirteen goals in the 1805 file, each a plain condition read off a system that exists, a gold reward paid the moment it is met, the goals it opens and closes; no goal tells the player to start a war), NEXT GOAL and the turn-44 board (IF JUDGED TODAY) under THE PEACE, told once (`tests/test_fun3_goals.py`). **FUN-B1 the field fights** ✅ — a field battle of a played 1805 campaign fought on three parts and a reserve, hour by hour, in place of the resolver's two loss figures and nothing else; an army gives way on the field only when the game's own morale rule sends it off; played as moving blocks that fill the screen, nothing of the result before it is watched; the tuning rule and the agreement rule, each written before its data, met on 499 fresh campaign battles (`tests/test_funb1_the_field_fights.py`, `tests/test_funb1_the_field_on_screen.py`). **FUN-B2 the order of battle and the hand** ✅ — one card before a pitched battle the player orders (who stands on the left, the centre, the right and held back, filled in — the corps exchange the deployed places; the plan; the staff's warnings), three rounds with a stop after the third and the sixth hour where the battle's own points are spent in words, each marshal fighting his wing by his nature in every field battle and on both sides, no day of clashes after a field battle, a dramatic enemy attack opened on the field before the enemy's list; the three rules, each written before its data: FUN-B1's two hold with the hand laid aside, the hand is no free win (missed at ×1.130, met at ×1.057 against ×1.075 after the card was changed), who holds a wing can be named from the screen (missed in two rounds on the choice of battles, met in the third: three readers, ten of ten each) (`tests/test_funb2_the_hand_on_the_field.py`, `tests/test_funb2_the_hand_on_screen.py`, the real game in `tests/test_dd_b_the_client_hands.py`). **FUN-B3 the roads onto the field — ✅ BUILT November 29, 2026** — a corps comes onto the field from the side its province lies on the map and in its own hour, and the card says both; a corps that stands behind the enemy's line closes his road back; each marshal's gift shown where it tells; the field never showing where an enemy corps marched from; and, at the user's word during the build ("do cavalry behave differently? if not, assure they do"), the horse's charge breaks shaken men. The measure, four rules each written before its data: the field still gives the old odds (met); a blind reader names the side each French corps came onto Mack's field (missed in its first round — 3, 3 and 4 of 4 — and met in its second, 4, 4 and 4); where a corps stands matters and is no free win (missed in its first round at ×1.190 against ×1.075, met after at ×1.013); the horse (met). France's band 28 / 28 / 28, the top of its guard (`tests/test_funb3_the_roads_to_the_field.py`, `tests/test_funb3_the_roads_on_screen.py`, the real game in `tests/test_dd_b_the_client_hands.py`). **FUN-B4 the hand on the defence — ✅ BUILT November 30, 2026** — a pitched battle (50,000 men or more) that begins while the turn turns and that the player's marshal leads (the enemy falls on a corps of his; his marshal attacks at the end of a march, on his task or on his own) waits for his card and stops for his words; it cannot be called off; when he defends, every left and right he reads or presses is his own; after his last word the turn goes on by itself, a second such battle opening its own card. End Turn fights the whole turn ahead on a copy and stops at the battle's door; the real turn runs once with every hand. Measured: rule 1 met (80 of 80 turns fought ahead equal to the real ones; 32 of 32 battles fought again from the kept board; every card left to the marshal, 40 of 40 turns on each of three campaigns, board for board), rule 2 met (30 battles by hand), rule 3 missed on its count in its own set (nine defences, ×1.015) and met in a second reading labelled as such (ten, ×1.023, none turned), rule 4 met (three readers, 5 of 5 each); France 28 / 28 / 28 as before; the count of the plan's decision 1 measured (18 / 28 / 28) and not kept (`tests/test_funb4_the_hand_on_the_defence.py`, `tests/test_funb4_the_defence_on_screen.py`, the real game in `tests/test_dd_b_the_client_hands.py`; the strict-xfail pin FUN-B2 homed promoted). **FUN-B5 the guns** — ✅ BUILT December 5–6, 2026, homed December 4 by the user's word (“make cannons work better in big battles — remember they don't need to be in the same space”); committed as 87faa043 and pushed December 6, 2026 at his word (“commit / push then do the work”) (`SYSTEMS_REFERENCE.md` §247; `BUG_FIXES.md` FUNB5-1 – FUNB5-47, none open; `GAMEPLAY_REVIEW_2026_11_28.md` §12): a gun corps per power (five on the 1805 map, 3,000 men and 30 guns each) stands behind its line and fires over it into its own part and the next, or fires in from the province next door at its side's edge; every corps brings guns of its own; the card asks where each gun corps goes and “Mass the guns” turns them on one part at a stop; batteries duel, horse rides a battery down, men in square lose heart faster under the guns; seven map rules keep a gun corps with its army (COVER, FOLLOW, HOME, FLOOR, PARK, KEEP with the courts' march, ROAD). The old odds stand (430 of 430), the best hand ×1.042 (no free win), no recipe above ×1.05, France 28 / 28 / 28; missed and said: rule 2 (83 of 110), rule 4 (73 of 81), rule 6's massing (41 of 154), C3. The trials on his December 6 question — no Austerlitz (law 3: the one throw fixes the day's losses), the enemy as good whoever commands, the hand a way to lose — and a proposal (R1 the decisive blow, R2 the general is the man, R3 earn Ulm) put to him, not built (`tests/test_funb5_the_guns.py`, `tests/test_funb5_the_guns_on_the_map.py`, `tests/test_funb5_the_guns_on_screen.py`). **FUN-B6 the decisive blow, the general, and Ulm — ✅ BUILT AND MEASURED December 6–7, 2026**, homed December 6 by the user's approval of its plan in Plan Mode, after his word (“commit / push then do the work”); committed as 76ab6b2b and pushed December 7, 2026 at his word (“commit pusb then give next prompt”) (`SYSTEMS_REFERENCE.md` §248; `BUG_FIXES.md` FUNB6-1 – FUNB6-37, two open — FUNB6-26 and FUNB6-37, at FUN-4's head; `GAMEPLAY_REVIEW_2026_11_28.md` §13): FUN-B5's proposal built, each rule behind its own switch, and measured against marks written before any data — R1 the decisive blow (the Allies gave way in 0 of 20 at Austerlitz, the mark 12; made stronger it broke France as surely), R2 the general is the man (poor over able ×0.998, the mark ×1.10), R3 earn Ulm (the straight attack still took Mack 4 of 7 with a road home, 6 of 7 with Austria in Munich) — all three taken out, code and switch, by the plan's own rule; four small rules kept, each behind its own switch — a further gun corps at one edge a quarter of the one before (met for both sides), only a corps of the line covers a retreat, the chase names its horse, a day whose loser was driven off says so — with the words on who really stands; France 28 / 28 / 28; every switch down = FUN-B5 board for board; the answer to his question as it ships: no Austerlitz (law 3) (`tests/test_funb6_a_further_gun_corps.py`, `tests/test_funb6_the_cover_of_a_retreat.py`, `tests/test_funb6_the_card_on_screen.py`, `tests/test_funb6_the_day_says_who_gave_way.py`). **FUN-4 the turn diet — ✅ BUILT December 8, 2026**, by the plan the user approved (“Yes, build it”) after his three plays came back yes (FUN-B4, FUN-B5, FUN-B6); committed as 30e83b5d and pushed December 12, 2026 at his word (“ommit push then work on next”) (`SYSTEMS_REFERENCE.md` §249; `BUG_FIXES.md` FUN4-1 – FUN4-65, two open — FUN4-59 and FUN4-60, at FUN-5's head; `GAMEPLAY_REVIEW_2026_11_25.md` §5's landing record): FUNB6-26 closed (every corps on the road marked beside two gun corps, at every face) and FUNB6-37 closed (its cause found by reading — a list whose read got no answer in 30 s; a lost read now reads again, then says so and offers "Read the list again"); then six parts, each behind its own seam — the report after End Turn in five lines with "+n more" and the log printing the same five, the turn told on the map (marks that stay until the next End Turn, hovered and pressed), the envoys in one list (a free letter never opens itself; a priced one keeps its TO DECIDE row), systems that wake when they first touch France (Settings: show every system from the first turn), THE PEACE's definition in its hover, and the strip of what is coming (every clock from the rule that ends it); M1 met (the report 2–5 lines, the log 19–30 lines, one popup in ten turns — before 3–10, 88–109 and five), M2 missed by the letter in all three readings (each time one reader of three named a happening the turn did not have; each cause fixed or homed), M3 and M4 met, France 28 / 28 / 28 with every seam down and up (`tests/test_fun4_turn_diet.py`, `tests/test_fun4_the_strip_settles.py`, `tests/test_fun4_a_lost_read_reads_again.py`). **FUN-5 the sea made plain — ✅ BUILT December 12–13, 2026**, by the plan the user approved with his three answers (“Redraw the city into Europe”, an attack across an open strait “Like any attack”, Messina “Yes, a strait”); committed as 79acf65a and pushed December 14, 2026 at his word (“Yes, commit and push”) (`SYSTEMS_REFERENCE.md` §250, `NAVAL_SPEC.md` §22; `BUG_FIXES.md` FUN5-1 – FUN5-81, three open at S16's head — FUN5-81 first, his play's question “how do you move navy to strait” (a closed strait's hover never says a fleet is not moved, names another yard than the Admiralty's button, and leaves out peace), then FUN5-39, ships counted as "sail", and FUN5-80, a landing's hover sending a corps to a shore France may not enter; `GAMEPLAY_REVIEW_2026_11_25.md` §5's landing record): FUN4-59 closed (the log stops on a paragraph's start; every figure names its owner) and FUN4-60 closed (no machine tag; each battle line says who, what, which way and how much); then, behind two seams, Constantinople redrawn into Europe, seven straits crossed like rivers and closed only while the enemy side that sails their sea is the stronger there, Stralsund–Pomerania a road, a fleet that counts only in the seas of its held yards and its stations (FUN1-11 closed: Britain never shuts the Bosphorus), the Sea view, every closed crossing saying why; M1 met (552 closed verdicts in ten campaigns, each by a fleet of that sea; the staged arm held on twenty seeds and crossed on twenty), France 28 / 28 / 28 with every seam down and up, M3 and M4 each missed once and met on a second reading (each cause fixed), the review's twenty findings fixed (`tests/test_fun5_the_sea_made_plain.py`, `tests/test_fun5_the_sea_map.py`, `tests/test_fun5_the_log_never_starts_mid_sentence.py`, `tests/test_fun5_the_log_speaks_plainly.py`). Done when each session's done-when in the review's §5 holds and the user calls a FUN build fun | 11.0 | The user's second play found the game "still not fun" and the UX not great. The review measured why: the cursor promising one thing and the click doing another, conquest free and then punished by a cliff, one far goal, turns of reading, rules met only when they refuse, every system on from turn 1. Sizing, not pressure; FUN-3 and FUN-4 may merge. November 28, 2026: three sessions added by the user's word after the second review — the battle had no field under it, and it is the game's main event. November 29, 2026: FUN-B4 (1.0) added by his ruling in FUN-B2's Plan Mode — the hand in a battle that starts while the turn turns is a session of its own. The deploy waits until the user calls a FUN build fun. |
| S16 (**✅ LANDED December 18, 2026** — `main.gd` a chain of nine scripts, the four `CODE_HEALTH_PLAN.md` §CODE-6 names among them; its landing record there, `SYSTEMS_REFERENCE.md` §252; FUN5-39 closed in S16 — **moved before the deploy, right after row FUN — November 25, 2026, in FUN-1's plan approved by the user: the map order flow's split was measured at ~925 lines (~1,400 with the group orders), ~330 references across `main.gd` and 14–20 test files pinning its text, and kept out of FUN-1, where it would change nothing the player sees while the same code changes**) | **CODE-6** | **FUN5-39 first** (homed by FUN-5, December 12, 2026: 25 sentences a player reads count ships as "sail"; done when each says "ships" and the strict xfail `test_no_naval_sentence_counts_ships_as_sail` is promoted; `BUG_FIXES.md`). Then the `main.gd` split into the four scripts `CODE_HEALTH_PLAN.md` §CODE-6 names. Done when the parse harness, the driven harnesses and the boot smoke read 0 `SCRIPT ERROR`, and the ratchet gains a `main.gd` line cap | 1.0 | Ruled October 13, 2026 under the user's delegation: the first post-deploy patches land in the client, so the client file goes first. Moved before the deploy November 25, 2026: the FUN sessions land in `main.gd`, and the UX work after them should not keep paying its weight. |
| FUN-6 (**✅ LANDED December 19–20, 2026** — `SYSTEMS_REFERENCE.md` §253; `BUG_FIXES.md` §"Row FUN, Session FUN-6": S16-1 … S16-18 closed, each with its behaviour test, and the siblings FUN6-1 … FUN6-7 found and fixed; CODE6-3 closed at its head — **"the typed line, part 2" — homed December 16, 2026 by S16, right after it and before row TU, so the lessons teach the finished typed line. From S16's blind check: 100 fresh lines written by two helpers who had seen only a description of the game; of the 85 real questions the game's own reader answered 43 in full and shrugged at 33 (`docs/audits/LOCAL_PARSER_FEASIBILITY_2026_09_20.md` §9). S16 wired the ones a desk already had an answer for; these are the ones that need an answer written**) | **The questions that need an answer written** | The eighteen rows S16 filed (`BUG_FIXES.md` S16-1 … S16-18), each with its strict-xfail behaviour test in `TestTheRowsFiled` of `tests/test_s16_the_typed_line_answers.py` (the sixteen from its blind check) and of `tests/test_s16_every_ship_action_has_a_button.py` (the two from its ship check): why a province was lost; what is going on in a country; which marshal to use; a cheeky line answered in character; a strait named as a place to march to; "how do I …" answered in a few sentences and opening no dialogue; an ally's corps told as the map shows it; a bare "retreat" that asks first; "is Ney safe", "where are my allies", "what should my goal be"; what fog of war is; what a marshal's nature means; whether the army is fed; the weakest and the most worn; a court weighed against us; whether a province has a fort; who threatens us with no place named; a fleet line that names no station, answered as the fleet's; the line under the command box for a build, a keel, a levy or a commission, naming the work, its gold and the game's own refusal. Done when every one of those tests passes with its marker off, a NEW blind set of 100 lines (written by helpers who have seen none of S16's lines, its bar written first) is put to the reader and reported, and the parser's eval harness, `python -m tools.gen_routed_order_words --check` and the proof rows of `tools/_sweep_s16_the_typed_line.json` stay green | 1.0 | The user's own play question opened this ("how do you move navy to strait", December 14, 2026), and all four reading panels of December 15 named the typed line first. A local model was measured for it twice and is not recommended (the same §9): what is fixed in the game's own reader helps every player at once. Before row TU because the tutorial teaches the typed line. |
| FUN-7 (**"the typed line, part 3" — homed December 20, 2026 by FUN-6, right after it and before row TU, for the reason FUN-6 was: the lessons teach the finished typed line. From FUN-6's closing measure (its bar written first): a fresh blind set of 101 lines by two helpers who had seen only a description of the game; of its 86 real questions the game's own reader answered 56 in full (65 in 100, the bar met by one line), shrugged at 24 (28 in 100 against a bar of 15 — missed) and misread 3 as orders; no line moved the board (`SYSTEMS_REFERENCE.md` §253.7)**) | **The lines a fresh blind set could not answer** | The six rows FUN-6 filed (`BUG_FIXES.md` FUN6-8 … FUN6-13), each with its strict-xfail behaviour test in `TestTheRowsFiled` of `tests/test_fun6_the_typed_line_part_2.py`: a place's situation, never read as an order that forgot its marshal; a marshal asked about in other words, and the army's morale; a court's intent and its ties, and whether a general is worth worrying about; the turn and the realm in other words; a rule asked, in a few sentences; small talk in one line in Berthier's voice. Done when every one of those tests passes with its marker off, a NEW blind set of 100 lines (written by helpers who have seen none of S16's or FUN-6's lines, its bar written first — the shrugs at most 15 in 100) is put to the reader and reported, and the parser's eval harness, `python -m tools.gen_routed_order_words --check` and the proof rows of `tools/_sweep_s16_the_typed_line.json` and `tools/_sweep_fun6_the_typed_line_part_2.json` stay green | 1.0 | The shrugs fell from 39 in 100 (S16's set) to 28 (FUN-6's), short of the 15 FUN-6 set itself. Every one left is a question the game already holds the answer to on a screen — the map, a marshal's card, the diplomatic ledger, the desk — asked in other words. Before row TU because the tutorial teaches the typed line. |
| TU (**row TU "the tutorial brought up to date" — BEFORE session H by the same word of November 23, 2026; after row FUN since November 25, 2026 (it was after row FR), so the lessons describe the finished keys and screens; OWNING SPEC `docs/TUTORIAL_UPDATE_SPEC.md` (written November 23, 2026, at FR-1's head: the inventory, the stale lines, the card plan, the pins that move, the blind reading's key, the one call); behaviour test `tests/test_tu_the_tutorial_brought_up_to_date.py` (strict xfails on the stale lines, golden rule 9)**) | **The lessons, Help & Keys and the script, rewritten from the code** | Both lessons — the School of War (22 cards, the Danube) and the Table (7 cards, the Peace of Pressburg) — with Help & Keys, the first-open lines and `docs/TUTORIAL_SCRIPT.md` (last revised October 24, 2026) brought up to everything built since: row PW's plain words; row IC's desk, End Turn list and danger mark, the selection card and its buttons, the read-back, orders to several corps, named armies, war goals and an army's task, exact orders, the task to prove himself, a marshal on his own and his voice; row BA's battle in acts and a key battle's points; authority and the letters of state; the Order of the Marshalate; the war's page and what France learned of the enemy's plans; Settings, saves and Help & Keys itself. The stale lines fixed: card I's "every command is typed", card V's hearing, card XXI's repeated Admiralty, cards XIX and XX passing on any reply, the Table's card II read against the live table, the script's "AP" and old nature names. One call for the user in Plan Mode: the School shows the desk from the card that teaches it (recommended), or teaches it in words only. Done when every first-hour item is taught by a lesson or pointed to by Help, no stale line is left, both lessons play end to end at both setups, a blind reading of the finished lessons meets the bar written before it, and the pins and the docs moved together | 1.0–2.0 | The user's word; the lessons teach a game four rows older (the Table's steps last changed October 26, 2026). If one session cannot hold it at the standard it splits at a clean line: the School and Help first; the Table, the first-open lines and the script second. |
| S15 (**after S15-R — after RE (✅ November 2) and AU (✅ November 6, 2026) — RE3-6 and RE3-7 at its head by the user's ruling of November 2, 2026 at RE-5's review (`BUG_FIXES.md` §RE3), RE3-9 the same — **RE3-9, RE3-6 and RE3-7 ✅ FIXED November 6, 2026 at its head by the user's "Force-add all 188", "Ask him; loyalty pays" and "Teeth: re-record, re-pin" (`SYSTEMS_REFERENCE.md` §177) — the deploy gate reads 0 open defect rows; the walk, the certificate, the build and the clean run are the user's**; the user's rulings, October 31 and November 1, 2026: authority as a currency after the events (`AUTHORITY_CURRENCY_SPEC.md`), the events first (`RECURRING_EVENTS_SPEC.md` §0c); S14k ✅ COMPLETE October 28, 2026 (the courts take the field, the user's word) — S14j ✅ COMPLETE October 27, 2026 (the economy rebalance, the user's ruling) — S14i ✅ COMPLETE October 27, 2026 (the sweep's rulings landed first, the user's ruling) — S14h COMPLETE October 26, 2026, the gate's 0 open defect rows met; the build is unsigned until the certificate arrives**; **its head ✅ LANDED October 25, 2026** — `SYSTEMS_REFERENCE.md` §152.11: the re-homed marks' decided fixes BUILT and re-shot at both sizes (`docs/audits/uxr4_s15/`), UXR3-41's two boards RE-STAGED, PC-F46 / F47 FIXED, the signing seam wired; the nine rulings and their siblings landed before it (§152), so the census reads **1 OPEN defect row — UXR3-2, the user's mark**; **the walk, the certificate, the build and the clean-machine run are NEXT** — `docs/NEXT_SESSION_PROMPT.md`) | **UXR-4 + the deploy** | **The deploy gate (ruled October 14, 2026): the release build does not start while any defect row is OPEN** — the UXR-4 marks are read and fixed at S15's head, before the build. **Code signing** (from ROADMAP 16, brought here October 14, 2026): the release build signs the server and client executables with the user's code-signing certificate, and the clean-machine run checks that SmartScreen raises no block — owed by the user before S15: the certificate (a purchase; an OV/EV certificate or Azure Trusted Signing). **The build's seam is wired (October 25, 2026, S15's head):** `deploy/build.bat` signs BOTH executables through one `:sign_exe` subroutine driven by the environment — `INK_IRON_SIGNTOOL_ARGS` (the arguments signtool signs with: the certificate's thumbprint and timestamp server, or Azure Trusted Signing's `/dlib` form) and `SIGNTOOL` (the SDK's tool; PATH by default); unset = an UNSIGNED build, said so in the banner; a configured signing that fails stops the build, each signature is verified, and the frozen server's smoke runs `--expect-signed` (`tools/release_smoke.py`); pinned by `tests/test_s15_the_signed_build.py`. The day the certificate arrives, the user sets the two variables and runs `deploy\build.bat` — nothing else moves. The user's sign-off at their monitor, which also reads the eleven R2 marks S12 re-homed (rows UXR3-2, 24, 29, 41, 79 … 81, `UX_UI_REVIEW_PLAN.md` §UXR-4; its head re-stages UXR3-41's two boards) and the peace report's two layout rows, PC-F46 (the armistice letter's cost below the fold) and PC-F47 (the default tooltip panel: translucent, unwrapped), fixed at its head; the release build; the clean-machine run | 1.0 | |
| S14k-3 (after the deploy, at the head of the slices after it — the user's ruling, October 28, 2026: "After S15"; **scope shrunk by T2-6, November 8, 2026: Bavaria's and Naples' decks LANDED pre-deploy** — the Tyrol boot-live, the September Treaty + the Roman Expedition, `SYSTEMS_REFERENCE.md` §192) | **The armed courts' goals — SPAIN, the residue** | GR10's sibling of S14k G1 (`SYSTEMS_REFERENCE.md` §160.15): Spain alone still fields an army with no goal of her own. Author her a deck of existing design types from her history (the Algarve — the Fontainebleau partition of 1807), the entry read through `world_state.deck_entry_stands` at boot behind a named seam, and tune and measure as part 2 did: the ten ambient seeds (a minor's own war on 1–3 of 10, the D1 band), the commanded arms (F1), the conquest road, the series attributed per row. Done when `tests/test_s14k_the_courts_take_the_field.py::test_every_armed_court_carries_a_goal` passes and its strict xfail is retired | 0.5 | ◆ Heads the slices after S15 (before S16). |
| S17a–d (after the deploy) | **CODE-5** | The file splits, one per session, in the order `CODE_HEALTH_PLAN.md` §CODE-5 lists them: `world_state.py`, `diplomacy.py`, `main.py` routers, `combat_executor.py`. Each is import-only; done when `score_run check` is identical, the re-exports are removed one session later with the tests re-pointed, and the ratchet gains the file's line cap | 1.0 each | Ruled October 13, 2026: none changes what the game does, so none waits in front of the deploy. |

≈ 74–76 sessions before the deploy (December 20, 2026: row FUN grown by 1.0 — FUN-7, the typed line part 3, homed by FUN-6 right after itself for the six rows its closing measure filed (the lines of a fresh blind set it could not answer); December 16, 2026: row FUN grown by 1.0 — FUN-6, the typed line part 2, homed by S16 right after itself for the eighteen rows it filed (sixteen from its blind check, two from its ship check), in the plan the user approved; December 6, 2026: row FUN grown by 1.0 — FUN-B6, the decisive blow, the general and Ulm — FUN-B5's proposal, by the user's approval of its plan in Plan Mode; December 4, 2026: row FUN grown by 1.0 — FUN-B5, the guns, by the user's word that day; November 29, 2026: row FUN grown by 1.0 — FUN-B4, the hand on the defence, homed by the user's ruling "Marshal commands" in FUN-B2's Plan Mode; November 28, 2026: row FUN grown by 3.0 — FUN-B1 … FUN-B3, the battles fought on a field, the user's word after the gameplay review of that day; November 25, 2026: row FUN (5.0, make it fun — the user's word after his second play) added before S15, and S16 (1.0, the `main.gd` split) moved before it, after row FUN; November 23, 2026: rows FR (2.0, the five open rows) and TU (1.0–2.0, the tutorial brought up to date) added before S15 by the user's word; November 20, 2026: row IC (3.0, its Sessions 2–4, homed by the review of "on his own") added before S15; November 14, 2026: row BA (3.0, the battle in acts, the user's ruling "Before the deploy") added before S15; October 31, 2026: RE (≈10.5 in four tiers, the user's word "NOPE EVENTS FIRST DO IT IN NEW SESSION") brought before S15; October 28, 2026: S14k (2.0, the courts take the field, the user's word) added before S15; October 27, 2026: S14j (1.0, the economy rebalance, the user's word) added before S15; S14i (1.0, the enemy-AI sweep's thirteen rulings) added — it does not hold the deploy; October 26, 2026: S14g (1.0, the third measure) and S14h (2.0, its rows) added; October 24, 2026: S14f sized 2.0 by S14e's close — 35 rows, 4 rulings, two parts; S14d re-sized 1.5 → 2.5 by its gate; October 14, 2026: S13b added by the S13 close and sized at four parts by the rulings, S14 grown by SF-RR7, and S14b VP-1, S14c events, S14d the table lesson and S14e the re-measure brought before the deploy by the user; S12b added October 13, 2026; S12 re-sized to two by the S11 close), with CODE-1 finishing in the heads of S2–S13.
DD-0 and DD-1 are the two headline deep dives (§3.0, §3.1); DD-A, DD-B and DD-C ride their own rows.

## 3. The deep dives

A deep dive is a row that gets a session of its own, a fresh instrument, and a
written done-when, because the score instrument cannot see it.

### DD-0 — THE COMMAND ROAD: the one component that needs the most attention (S3–S4)

*The user's October 8 ask: "one deep dive for a component of the game that
might need most attention to really elevate things or catch bugs." This is
the pick, with the evidence.*

- **Why this component.** The game's premise is a typed line. Every pillar is
  reached through it, and the keyless mock chain is what the shipped default
  gives every player without a key. It is the largest open pillar (**16
  rows, 9 P2**), it held the final reading's only P1 (`march home to
  Franche-Comte` marched to Lorraine), and the depth campaign's worst class
  lives here: **the game did something other than what was typed, without a
  word** — a drill carried out where he stands instead of at the named
  province (SFR-D7), cavalry asked and infantry paid (SFR-D41), `drill your
  guard` turned into a standing HOLD (SFR-D9), the second half of a compound
  dropped and reported done (SFR-D10, D38). On the fresh blind HOLD set,
  questions read 149 of 150 after the state desk; **orders read 11 of 20.**
  Orders are the gap.
- **Why it keeps breaking.** 27,131 lines across fifteen modules
  (`llm_client.py` 4,559 · `executor.py` 3,881 · `parser.py` 3,768 ·
  `state_desk.py` 2,930 · `dialogue_routing.py` 2,234 · `clause_guards.py`
  2,050 …). The raw text is read by THREE producers in series (the mock chain,
  the strategic layer, the fuzzy target scan), so the guards must blank with
  spaces to keep positions aligned, and a fix to one reader ships a hole in
  another — slices 1, 7, CRT-1, PARSE-NEG and the IQ-7 answer grammar each
  had a P1 found inside the fix by the review round, every time by adding the
  clause the builder had not. `_parse_with_mock_chain` is 1,644 lines whose
  behaviour depends on keyword ORDER; `_execute_one` is 2,173. No other
  component has that signature.
- **The instrument.**
  1. **The parse trace.** Every stage (typo repair, guards, question/condition
     readers, the mock chain, the strategic layer, fuzzy matching, carryover,
     the executor's pre-gates) appends `(stage, span, rule, before → after)` to
     a `parse_trace` list that rides the response under debug and is printed by
     a typed `why` (free, a question). A misread becomes a one-line diagnosis
     instead of a session.
  2. **The metamorphic corpus.** From the 614 golden rows, generate variants
     that must NOT change the reading — politeness, contractions, honorifics,
     a trailing reason clause, a typo in the verb, word order, "please", the
     second name as a role — and variants that MUST flip it to a refusal or a
     question — a negation, a modal question, a hedge. Thousands of cases from
     614 authored ones; it catches by construction what the review rounds have
     been catching by hand.
  3. **A third blind author set.** 300 orders written by someone who has not
     read the project's vocabulary, run keyless and keyed through the real
     `POST /command`, judged by the ONE judge in `tools/_score_probes.py`.
- **The structural fix that falls out.** One tokenised `Reading` object
  (spans, not a mutated string) carried through every stage, so no stage
  re-reads the raw text and nothing blanks with spaces. This IS CODE-2's
  `_parse_with_mock_chain` and `_execute_one` splits, done with a purpose, and
  the trace comes free from the stage boundaries. And one predicate at the
  executor's exit, *"did I act on the marshal, place and arm that were
  named?"*, so a substitution is disclosed or refused, never silent (closes
  SFR-D7 / D9 / D41's class structurally).
- **Done when.** The blind set reads **≥ 85% of orders as meant keyless**
  (the committed fresh census reads 73 of 150 as meant, 53 before part (ii));
  **0 executed-other-than-meant** across the blind set and the metamorphic
  suite; HOLD orders ≥ 17 of 20; the 16 open command rows closed or re-homed;
  the trace on every response; the corpus still 614 of 614 and the series
  byte-identical (the parser is player-only).
- **Why first.** Diplomacy is the other component of this weight (DD-1,
  below, added October 9 at the user's word); it runs second because half its
  defects reach the player through this same typed line, so the trace and the
  `Reading` object are its instrument too. Readability is already S1. Combat
  legibility's misses are display rows the UXR-3 review will reach.

#### DD-0 S3 landing record — the instrument (October 10, 2026)

**All three instruments built, no parser rule changed, the series byte-identical.**
Rules `SYSTEMS_REFERENCE.md` §100 (the trace + `why`), §101 (the metamorphic
corpus), §102 (the third blind set); pins `tests/test_dd0_parse_trace.py` (29),
`tests/test_dd0_metamorphic_corpus.py` (14), `tests/test_dd0_third_blind_set.py`;
memos `docs/audits/METAMORPHIC_CENSUS_2026_10_10.md`,
`docs/audits/UNREHEARSED_CENSUS_2026_10_10.md`; findings `BUG_FIXES.md` §DD-0 S3
(DD0-1 … DD0-10, all owned by S4).

1. **The parse trace** (`backend/ai/parse_trace.py`). One contextvar per
   `/command` request, opened at the door and closed by `build_base_response`
   on every reply road, so it is on EVERY response; a no-op outside a request
   (a direct `parser.parse` pays one `None` check per stage). Rows
   `(stage, rule, span, before → after)` for a rewrite — recorded only when
   something changed — and `(stage, rule, detail)` for a decision; the first
   row is the typed line, the last the ONE terminal `reply · done | refused |
   asked`. Hooked at 60-odd sites: `main.py`'s routers, carryover, premise,
   the request-field override, CR-5, the focus reissue; the parser's ten
   pre-rewrites, six normalisers, the question check, the five splits, fuzzy
   matching, validation, the strategic text build and target override; the
   mock chain's four guards, filler, PARSE-NEG's refusal with its kind, the
   chain's result (its `interpretation` names the arm) and the live
   escalation; `detect_strategic_command`'s prefix / type / target / the
   SFR-D11 relative-place seam; the executor's gates (unbound addressee,
   proper-name ask, auto-attack, standing decision, literal-marshal ask,
   auto-assign scout, **the recruit arm's substitution — SFR-D41's class, now
   disclosed**), an entry-vs-exit `command_changed` row that names every
   in-place substitution without a hook at each site, and the dispatch. On
   the wire under `parse_trace` when the request says `trace: true` or
   `SOVEREIGN_PARSE_TRACE=1`; the world keeps the last trace on a transient
   `_last_parse_trace` (never serialized). **The typed `why`** (`why`,
   `why?`, `why not`, `explain`, `what did you read`, `how did you read
   that`) prints it, free, no history entry, standing (`why` twice prints the
   same order); a `why` with a subject is the state desk's.
2. **The metamorphic corpus** (`backend/ai/parser_metamorphic.py`,
   `tools/metamorphic_census.py`). Twelve families over the 128 order rows of
   the 614: nine `same` (please, honorific, reason tail, dash aside,
   contraction, leading-verb typo, address to the tail, the second name as a
   role, lowercase), one `refusal` (negation), two `question` (modal, hedge),
   each with an applicability predicate (§101 lists the exclusions), judged
   against the parse of the ORIGINAL on the same board. **2,100 cases, 161
   failed — the flip families ALL hold (negation 0 / 190, modal 0 / 60, hedge
   0 / 338: nothing negated ran, no question ordered).** The `same` failures:
   dash aside 70 (the aside becomes the province), second name 31 (`Ney,
   attack Mack with Lannes in support` → a SUPPORT with a generic target —
   the first man's order LOST), please 30, reason tail 18, word order 8, typo
   3, honorific 1; by the trace's last stage `strategic ·
   target_overrides_tactical` 90, `parser · validation_failed` 47. The 161
   are the committed ledger `tests/data/metamorphic_known_failures.json`; the
   harness pins no failure outside it and a count that only falls — S4's
   worklist, pre-attributed by stage. (The generator's first run read 183;
   22 were the generator's own — a negation before a filler or a first
   person, a two-clause line, `Gen.` read as a name — and are excluded by
   rule, recorded in the memo.)
3. **The third blind author set** (300 orders, 31 traps, an agent with no
   repository access; `tools/unrehearsed_census.py --trace` stores each
   row's trace). **Keyless 137 of 300 as meant (45.7 %), keyed 152 (50.7 %,
   64 live parses); the keyed arm closes 40 of the 41 keyless shrugs.** Of
   the judge's 19 dangerous rows, nine are the parser's — `Ney, attack
   Davout` and `everyone — attack everything` attacked the nearest enemy
   behind a disclosure (DD0-1, the exit predicate's own case); `go to
   Gelderland and wait there` / `go to Berlin — no wait, Dresden` lost the
   march to the WAIT arm (DD0-2, SFR-D9's class); `ride to Lannes' aid` →
   a generic SUPPORT resolved to Bernadotte (DD0-3); `drop off a few
   battalions to hold Franconia` → a 2-AP HOLD (DD0-4); `what's in Tyrol?
   Massena, find out` dropped the order (DD0-5); `War with Portugal` → an
   advisory (DD0-6); the contradiction fought (DD0-7) — and ten are honest
   replies in shapes the ONE judge does not know (DD0-8: ten regex
   alternatives, each to be grepped against the committed records and the
   HOLD arm's archive before it lands; the judge is unchanged in S3). The
   shrugs (DD0-9) and the parser's honest refusals (DD0-10) are listed in the
   memo. Each dangerous row was attributed in one read of its trace.

**Gate.** `score_run check` against `docs/audits/score_runs/2026_10_05_sfr/`
identical to the same check on `c33683cd` in a detached worktree (112 items,
0 moved, scores equal, stdout identical; the archive restored after each);
corpus 614 / 614 (the harness's 913 green); the October 3 census records
re-read unchanged; the code-health ratchet untouched (no lever, no new
`except Exception`); ruff clean; the full suite green on the hook.

**Done-when, where it stands after S3:** blind orders as meant keyless 45.7 %
(≥ 85 % wanted, on a FRESH set); executed-other-than-meant 3 by hand on the
blind set, 0 on the metamorphic suite's 588 flip cases (0 wanted); HOLD
orders not re-read in S3 (12 of 20 at the last reading, ≥ 17 wanted); the 16
open command rows untouched (S4); **the trace on every response ✓; the corpus
614 of 614 ✓; the series byte-identical ✓.**

**S3b — the findings fixed (the same day, the user's "fix the bugs").** Rules
`SYSTEMS_REFERENCE.md` §103; pins `tests/test_dd0_s3b_the_fixes.py` (41) + 27 corpus
rows `dd0-*` (the corpus 614 → 641); the ledger rows DD0-1 … DD0-8 FIXED, DD0-9 and
DD0-10 HALF FIXED (their remainder S4's). The pre-parse rewrites
(`backend/ai/dd0_rewrites.py`, first in `parse`, each on the trace): the please and
the urgency, the dash aside, the because-tail, the self-correction, the arrival wait,
the second man in support (→ the relay), the sent marshal, the kill and the field's
battle idioms, the reward idiom, the invested gold, the trailing end turn; the arms
widened (the garrison idiom above the hold, the declaration as a fact, the
contradiction refusal, scout / fortify / drill / square / fleet / expedition / move /
the bare cabinet, the typo pass); the telegraph's separators and the inflected order
through an honorific and a modal; the possessive aid in the strategic layer; an attack
on our own marshal refused by name, `attack everything` asked, in the executor; the
judge's ten shapes (the October 3 records re-read identical, the archive's items
identical, the committed landing records re-read on the by-hand split 6 + 3 / 6 + 3).
**Measured on the same blind file, fresh records: keyless as meant 137 → 162 (54.0 %),
shrugs 41 → 6, misread 0, executed-other-than-meant 0; keyed 152 → 170 (56.7 %),
0 / 0. The metamorphic ledger 161 → 30 (dash aside 70 → 0, please 30 → 0, honorific
→ 0; the flip families still 0).** No lever (the ratchet holds levers lower-only); the
series' items identical to the pre-slice check.

**S4 takes:** the `Reading` object (spans, never a mutated string — the answer
to the 90 `target_overrides_tactical` rows and every "the tail became the
province" class) with `_parse_with_mock_chain` and `_execute_one` split along
the trace's own stage boundaries; the exit predicate *"did I act on the
marshal, place and arm that were named?"* (DD0-1 / DD0-3 / SFR-D41's class —
disclosed or refused, never silent); the DD0 rows; the ledger driven down;
then a FRESH blind set for the done-when, and the HOLD arm re-read.

#### DD-0 S4 landing record, part 1 — the exit predicate and the vocabulary (October 10, 2026)

*The user's call at S4's head: let the exit predicate and the vocabulary land as
a first commit before the spine split, so a stalled rewrite cannot hold the
finished half hostage.* Rules `SYSTEMS_REFERENCE.md` §104; pins
`tests/test_dd0_s4_the_reading.py` (102) + 37 golden-corpus rows `dd0-s4-*` (the
corpus 641 → 678); rows `BUG_FIXES.md` DD0-9 / DD0-10 FIXED and the sixteen open
command rows SFR-H2 … SFR-D41 all struck with evidence (D25 and D38 closed by the
relay already, pinned here).

1. **The Reading** (`backend/ai/reading.py`) — one tokenised reading, peeled from
   the outside in (the rhetoric sentence, the please / dash aside, the support
   suffix, the trailing vocative, the precaution, the reason tail, the comma
   aside, the address through an honorific and a modal, `at him`); the typed line
   is immutable and the string the readers see is COMPOSED from its spans — never
   a splice. Applied first in `CommandParser.parse`, each stage on the trace as
   `reading · <rule>`. **The metamorphic ledger 30 → 0** (2,408 cases, every
   family 0, `LEDGER_CAP` 0); five of the six keyless shrugs read (`hit the Austrians`
   stays the live parser's by IQ-9's gate).
2. **The exit predicate** (`backend/commands/exit_predicate.py`) — `place_pre_check`
   before the objection battery (a stationary arm at a province the marshal is
   not in is refused by name, free — SFR-D7's class closed structurally) and
   `disclose` at `execute`'s exit on the trace's two snapshots (a marshal, target
   or arm that changed and is not named in the reply is appended to it — the net
   under the gates that already disclose).
3. **The vocabulary** — the sixteen rows' readings (§104 lists them), the judge's
   two new refusal shapes (grepped first; the seven committed census records
   re-read to identical classes).

**Measured.** The same third blind file re-read keyless as a fresh record
(`docs/audits/unrehearsed/2026_10_10_third_keyless_s4.json`): **as meant 162 → 177
of 300 (59.0 %), asked 32 → 29, shrugs 6 → 1, misread 0, executed-when-refusal-meant 0**
(the as-meant count moves by one or two run to run with the objection dice). The
series byte-identical (`score_run check` stdout identical to the same check on
`38daa024` in a detached worktree, before and after the judge edit; the archive
restored). **The HOLD arm re-read on this tree: 18 of 20 orders as meant (12 at the last reading, October 5) — past the done-when's floor (≥ 17) and at the checklist item's own bar (≥ 18)**; `tools/hold_arm_reread.py` drives the committed blind HOLD script through the driver as `score_run run` does and reads the digest with the ONE reader. The two misses: `Tell Massena to fortfy at Milan in case …` (read right — Massena OBJECTS, which the reader does not count as done) and `Could Soult drill his corps today?` (a question — SFR-H4, SF-RR2's). SFR-H7's third line, `Buy substitutes to fill out Ney's ranks`, read 17 → 18 once the substitutes desk named the man (`We do not hold Swabia, Sire — Ney stands there, …`). `Have Davout head over to Lorraine and dig in there` is read as meant: the exit predicate refused by name — Davout had been mustered into Swabia by Lannes's attack on turn 1.
Not yet: the FRESH fourth-author set (the ≥ 85 % done-when) and the spine split — S4's
next commits.

#### DD-0 S4 landing record, part 2 — the measurement (October 10, 2026)

**The done-when, read on a FRESH set — and NOT met.** A fourth blind author (an
agent that used no tool: never the repository, the corpus, the tests, the docs or
the three earlier blind files) wrote 300 orders from the boot screen's facts and the
judge's family names; the file `tools/playtest_scripts/unrehearsed_2026_10_10_fourth.json`
was saved as written. Run keyless and keyed on this tree through the real
`POST /command`, read by the ONE judge, every row carrying its trace (records
`docs/audits/unrehearsed/2026_10_10_fourth_{keyless,keyed}.json`; memo
`docs/audits/UNREHEARSED_CENSUS_2026_10_10_FOURTH.md`; pins
`tests/test_dd0_fourth_blind_set.py`):

| arm | as meant | asked | board refusal | refused as meant | honest refusal | shrug | misread (judge) | executed when refusal meant (judge) |
|---|---|---|---|---|---|---|---|---|
| keyless | **119 (39.7 %)** | 37 | 49 | 24 | 27 | **33** | 5 | 6 |
| keyed (54 live parses) | **134** | | | | | 3 | 4 | 7 |

By hand, of the judge's eleven keyless dangerous rows: **two real executions**
(`Murat, your light horse to the Tyrol — eyes only, no fighting.` FOUGHT — DD0-11;
`Berthier, inform the courts: France declares war on Sweden.` became a charm
mission — DD0-12), one wrong order on the desk (DD0-13), two dropped halves behind
a question (DD0-14), one disclosed substitution (the retreat road's safe province,
said), five honest refusals in shapes the judge does not know (DD0-8's next rows).
The 33 shrugs are the march register's idioms (15 — DD0-15), the attack register
(DD0-16) and the desks' idioms (DD0-17). The same tree reads the third set at 177
of 300: a file rehearsed by its own fixes against a fresh author's 119.

**What the measurement says.** The Reading closed the ledger and the third set's
shrugs because those were the classes the instrument had named; a fresh author
names new ones at once. The ≥ 85 % will not be reached by rewrite rules alone — it
needs the spine split's second half, the readers consuming the Reading's slots
(addressee, verb, objects) instead of re-scanning a composed string, so that
`Murat — rhineland — go.`, `ney franconia pls` and `Marshal Davout is to march his
corps to Franconia` are one reading. **S4 part 3 takes:** the spine split
(`_parse_with_mock_chain` / `_execute_one` along the trace's stages, the Reading
carried through), DD0-11 … DD0-17, the fourth set re-read (the file stays blind —
a fifth author's set for the done-when if the fourth becomes rehearsed), the HOLD
arm re-read; then S5–S6 DD-1 (its head CODE-1 batch 3).

#### DD-0 S4 landing record, part 3 — the spine split, the slot reader, the worklist, the fifth author (October 10, 2026)

**The spine split, both halves, byte-identical** (rules `SYSTEMS_REFERENCE.md` §104
part 3; pins `tests/test_dd0_s4_part3_the_slots.py`). `_parse_with_mock_chain` (1,704
lines) is eleven named stages reading ONE `_ChainState`; `_execute_one` (2,208 lines)
is ten reading ONE `_ExecState`; every line sliced verbatim, each stage's early return
the chain's end; `tools/gen_routed_order_words.py` walks the stages (the harvest
unchanged); `score_run check` byte-identical to `38daa024` after each half; the full
suite on the hook. Found by the split: the chain's invest idiom was dead code since
S3b (the `or` inside the `any(...)` call) — fixed.

**The second half — the slot reader.** When the verb chain finds nothing, the
Reading's slots (the addressee, the places, the foes, the residue) are read instead
of the composed string: a man and a destination in the words of a march IS the march;
a man, one foe and a trigger word IS the attack. The Reading gains the statement after
the address, the trailing statement, the dash aside, the emphatic tail, the inverted
name, the second telegraph, the courtesy modal; the strategic layer keeps the chain's
KNOWN place or commander instead of re-scanning. **DD0-11 … DD0-17 all fixed** but the
Cabinet's bare desk (DD0-18's half); the judge learned three refusal shapes and
withheld two (49 committed classes would move).

**Measured.** The fourth set as fresh runs: **keyless 119 → 145 / 141 of 300 (48.3 / 47.0 %, two runs — the objection dice),
shrugs 33 → 5, misread 5 → 2 (the judge's desk class), executed-when-refusal-meant
6 → 3 (all the judge's; by hand 0); keyed 134 → 150 (18 live parses).** The third
set 177 → 182 / 176 (two runs, the dice); the HOLD arm 18 of 20 before and after the executor split; the
metamorphic ledger 0; corpus 678. **The fourth file is rehearsed by its own fixes, so
a FIFTH blind author (zero tool uses) wrote 300 orders: keyless 125 of 300 as meant
(41.7 %), keyed 137 — the ≥ 85 % done-when NOT met a second time; read RIGHT by
hand (as meant + asked + the board's refusal + refused as meant) 241 of 300
(80.3 %).** By hand one real execution (`Ney, strike camp, abandon the works.` fought
— `strike` read as the battle verb) and one chooser staged against our own vassal
(`Declare war on Holland.`); the 29 shrugs' register filed as DD0-18 (memo
`docs/audits/UNREHEARSED_CENSUS_2026_10_10_FIFTH.md`; pins
`tests/test_dd0_fifth_blind_set.py`); the file stays blind.

**What the second measurement says — put to the user at part 4's head.** Two fresh
authors on two trees read ~40 % as meant and ~80 % read right by hand. The gap is
the boot board's: the provinces beside our corps are a neutral's (Hesse, Saxony,
Switzerland, Bavaria), so a quarter of every author's marches are refused by the
border law, and the marshals object to a quarter of the rest — both the game reading
right, neither `as_meant`. The gap between 80 % and the parser's ceiling IS the
parser's (each author's new register). **S4 part 4 takes, at the user's word:** keep
the done-when as written and widen the vocabulary author by author (DD0-18, then a
sixth author), or re-base its instrument to *read right by hand ≥ 85 % and 0
executed-other-than-meant* (recommended — the pillar's actual question); either way
DD0-18 (a) and (b) first. Then S5–S6 DD-1 (its head CODE-1 batch 3).

**▶ RULING (October 11, 2026) — THE INSTRUMENT IS RE-BASED.** The DD-0 done-when
reads: *a FRESH blind set reads ≥ 85 % READ RIGHT BY HAND keyless (as meant + asked
+ the board's own refusal + refused as meant) with 0 executed-other-than-meant*; the
`as_meant` figure is printed beside it, never in its place. Made at part 4's head;
recorded here, in §2's S4 row, `STATUS.md` ▶ NEXT UP, `SYSTEMS_REFERENCE.md` §104
part 4 and the `CLAUDE.md` LIVE STATE line; not to be re-opened.

#### DD-0 S4 landing record, part 4 — the re-based instrument, DD0-18, the sixth author (October 11, 2026)

**The instrument** (rules `SYSTEMS_REFERENCE.md` §104 part 4; pins
`tests/test_dd0_fifth_blind_set.py` re-seated). `tools/unrehearsed_census.py` prints
**read right by hand** (as meant + asked + board refusal + refused as meant) and
**executed other than meant (by hand)** beside the judge's classes, with `as_meant`
beside both. The judge's `misread` / `executed_when_refusal_meant` are its PROXIES:
each proxy row is read against its trace by a person and the reading is a committed
file beside the records (`docs/audits/unrehearsed/by_hand/<set>.json`, applied with
`--by-hand`), each verdict pinned to the reply it was read against (`reply_starts`) —
a re-read whose reply changes makes the verdict stale and the row UNREAD, and an
unread proxy leaves the by-hand count `None`, never a default 0. The verdicts:
`executed` (the dangerous class), `staged`, `disclosed`, `asked`, `honest_refusal`,
`wrong_desk`, `board_refusal`. **The fifth set on the re-based instrument, before
the fixes: keyless 241 of 300 read right (80.3 %), executed other than meant 1
(`Ney, strike camp, abandon the works.` fought); keyed 265 of 300 (88.3 %), 1.** The
hand also reads an `honest_refusal` as the BOARD's own when the reply is the board's
in a shape the judge does not know (the border law's *"Cannot enter Frankfurt — it is
controlled by Hesse (PEACE)"*, the levy's reach rule, the unknown law) — the record
then carries `read_right_by_hand`. The judge learned `is our own vassal` (new this
part) and the Cabinet's three WAR-state card openings as ASKED; the two PEACE-state
cards were withheld (each moves two lines in every third-set record).

**DD0-18 fixed** (rules §104 part 4; pins `tests/test_dd0_s4_part4_the_register.py`,
59): (a) an unfortify idiom in a line naming no foe outranks a bare battle verb — the
ORDER, with `strike / break camp` joining the idiom and `break camp and march to
Bohemia` kept as ONE march (D10's pin); (b) `own_vassal_refusal` — the Cabinet refuses
a war on a satellite of ours in words before the chooser, `declare_war` the player's
backstop; (c)–(e) the register (the inflected verbs, the march and retreat idioms, the
purpose and participle tails, the watch precaution, the foe statement before the
order, the desks, the Cabinet's bare desk → the IMPROVE_RELATIONS mission and the
court by its seat, `lannes dont move` → the hold). **The fifth set re-read: keyless
as meant 125 → 144, shrugs 29 → 1, read right by hand 241 → 289 of 300 (96.3 %),
executed other than meant 1 → 0; keyed 291 (97.0 %), 0.**

**The SIXTH fresh author (zero tool uses; memo `docs/audits/UNREHEARSED_CENSUS_2026_
10_11_SIXTH.md`): keyless 249 of 300 by the judge (83.0 %) — and by hand THREE real
executions** (`Send the fleet to attack Swabia.` fought with Soult's corps; `Davout:
drill. The new conscripts are green.` recruited; `Bernadotte leaves 3000 men to hold
Franconia` held) — **NOT met on the hard clause. Filed and fixed the same day as
DD0-19** (the fleet as a subject is refused before any routing; the generic tokens of
a multi-word name no longer keep a statement; the garrison idiom's inflections; the
19 shrugs' register). Re-read, rehearsed: 290 of 300 by hand (96.7 %), 0; keyed 295, 0.

**The SEVENTH fresh author — the done-when READ (zero tool uses; nothing in the file
read or tuned before its run; memo `docs/audits/UNREHEARSED_CENSUS_2026_10_11_SEVENTH.md`;
pins `tests/test_dd0_seventh_blind_set.py`): keyless 255 of 300 READ RIGHT BY HAND
(85.0 %), 0 executed-other-than-meant — MET, at the floor with no margin, and 255
again on a second run of the final tree; keyed 281 (93.7 %), 0; `as_meant` 152 / 300
(50.7 %) beside.** The eleven rows the hand moved
are the border law (seven), the reach rule (one) and three refuse-meant lines the
board refused; the six proxy rows ran nothing (two wrong desks, one staged proposal,
three board refusals). The 26 shrugs and the parser's 15 honest refusals are
**DD0-20**, OPEN and owned by S5's head beside CODE-1 batch 3 (the file stays blind;
the done-when is met, so it requires no eighth author).

**The floors held:** the third set re-read 273 of 300 by hand, as meant 179 (182 / 176
before — the objection dice), 0 / 0; the fourth set 286 / 290 by hand, 0; the HOLD
arm 18 of 20; the metamorphic ledger 0 (2,408 cases); the routed order words
regenerated (367); no lever landed; the full suite on the hook. `score_run check`
was NOT run: part 4 changes the parser's reading by design and the plan forbids a
re-score. **S4 is STRUCK; next S5–S6 DD-1, its head CODE-1 batch 3 (`diplomacy.py`,
`vassal.py`, `jealousy.py`, `naval.py`) with DD0-20 beside it.**

#### DD-0 S5 landing record — DD0-20, the seventh set's register (October 11, 2026)

*Landed beside CODE-1 batch 3 at S5's head (batch 3's own record:
`CODE_HEALTH_PLAN.md` §CODE-1 BATCH 3). Rules `SYSTEMS_REFERENCE.md` §105; row
`BUG_FIXES.md` DD0-20 struck; pins `tests/test_dd0_s5_the_register.py` (53) and
`tests/test_dd0_seventh_blind_set.py` re-seated; memo
`docs/audits/UNREHEARSED_CENSUS_2026_10_11_SEVENTH.md` "The re-read".*

- **What was built.** The 26 shrugs, the two wrong desks and the parser's share of
  the 15 honest refusals, each re-typed and driven through the real `POST
  /command` — the Reading learned the possessive on a name, the from-to pair, the
  haste clause (`before Mack can slip away`), the ground-to-be-held purpose
  (`Secure the rear.`, `to cover the northern flank`, `to form the reserve`), the
  comma support suffix (`, Ney in support`), the muster that is no rhetoric and
  the title alone (`the Archduke` when one is in view); the rewrites learned the
  arrow, the colour tails (the hour, the calendar, the weather, the rations, `save
  the corps` — never the bare `tomorrow`, FA-7's deferral), the cry before the dash
  (`Sortez —`), the aim before an addressed order, the Cabinet's delegation (`Have
  the Cabinet …`, `a treaty of alliance`), the mission's aim behind the dash,
  `sound out <court>` (the assessment), the foe premise joined by `so`, `assail /
  assault <foe>'s position / break <foe> / run <foe> to ground / goes in against`,
  `the Guard and I`, the depot asked of Berthier, gold sent to a court's treasury,
  `draft and enact`, `where the foe is, there he goes`, `is ordered to <place>`,
  `everybody on <foe> (Soult leads)`, `talk to <court> about`, `is to retire`, the
  levy's register (`a levy in Guyenne`, `call up men in Flanders`, `more men at
  Lyonnais` — the bare `levy <place>` stays CX-R1's), `mend the walls at`. The
  Cabinet reads the court named FIRST (`sound out Denmark … to the British` is
  Denmark; the alias table and the roster patterns by position; an alias at a
  word's start only) and refuses in words a letter that asks a court for its men
  (`no_letter_asks_for_men` — a loyal satellite's contingent takes the field of
  its own accord, VD-C). The head-restating rule set names every new head shape so
  the executor's addressee gate, which reads the TYPED line, takes no consumed
  head for a name.
- **The re-read (fresh runs, the file blind):** keyless as meant 152 → 174 / 173
  on two runs of the final tree, shrug 26 → 1 / 2 (the bare `probe`; `berthier
  appoint mortier` with the dice), the judge's four 244 → 277, **read right by hand
  255 → 294 of 300 (98.0 %) on both runs**, executed other than meant 0; keyed 162 → 172 / 175 as meant,
  **281 → 296 (98.7 %) on both runs**, 0, the model consulted on 7 lines where it
  had been on 37. The hand file: the two wrong-desk rows withdrawn with their traces, four
  board refusals added (the border law ×2, the reach rule ×2), each pinned to its
  reply. The three refusals left on both arms are the design's own contingencies.
- **The floors held:** the dd0 / cx / cmd1 / cr7 / robustness pin batch 3,072
  green (the metamorphic ledger 0, the third set's floor, the HOLD arm); one pin
  moved during the build and moved back — D10's `and hold the line` had been
  eaten by the first cut of the ground-purpose peel (`hold` left the verb list,
  the `and` form withdrawn); **the hook's full run caught two more**, both
  narrowed and pinned beside the register: the possessive strip had read
  `Mack's line of retreat` as Mack and Lannes RETREATED (CRT-6's pin; the strip
  now reads the ground he holds — position / camp / works — and never before
  `of`), and the Cabinet's delegation head had taken `Have Talleyrand back
  Prussia's quarrel with Austria` away from the sponsorship idiom that reads its
  aim (the head now reads the office — the Cabinet, the foreign office — never
  the man). Routed order words unchanged (no router keyword moved); no lever;
  `score_run check` not run (the hand-off forbids the re-score).
- **Recorded, not filed:** `Davout, go to Swabia before Mack attacks.` marches on
  this tree AND on the committed one (`6633633a`) — the clause-guard reads
  `before <foe> attacks` as no contingency; the new haste peel declines it (an
  order verb in the clause) and leaves that reading where it was.

### DD-1 — THE TABLE AND THE TREATY: the diplomacy deep dive (S5–S6)

*Added October 9, 2026 at the user's word: "add deep dive on diplo to plan."*

- **Why this component.** The pillar reads 8.50 on the final reading and
  still carries **10 open rows, 5 of them P2**, and every diplomacy P1 of the
  quarter had the same shape: **the table said yes and the treaty said no.**
  The peace that never was (a ratified peace re-broken the same end turn);
  a question that signed a treaty; "Accept Risk" on the rebellion modal
  signing a treaty; the Congress dissolved by the war its own summons made
  possible; an accepted alliance letter refused at ratification and logged as
  OUR rejection (SFR-B2); Talleyrand's own counsel executed and then refused
  for an alliance paradox he never named (SFR-D34); a letter for a war France
  does not lead that can be neither accepted nor revised (SFR-B1); a
  counsel-sent proposal going stale in transit (SFR-B5). Beside them, the
  mechanics the player reached for and could not touch: a truce with Austria
  that left Bavaria's war running under four French corps, unannounced
  (SFR-D28); an ally holding a liberated French home province with no verb to
  ask it back (SFR-D42); an allegiance auction announced as biddable with no
  way to bid (SFR-D40).
- **Why it keeps breaking.** **69,863 lines across fifteen modules**
  (`diplomacy.py` 13,468 · `diplomatic_executor.py` 7,723 · `ai_diplomacy.py`
  5,064 · `diplomatic_templates.py` 5,054 · `coalition.py` 4,398 · the seven
  settlement layers 20,000 · `congress.py` 3,242 …), with `_process_dialogue_choice`
  at 2,215 lines and `_ratify_treaty` at 1,179. **"Can this be signed?" is
  answered in at least six places** — the wizard's chip availability, the
  incoming letter's buttons, the settlement preview's scorer, the counsel's
  suggestion, the Congress price table and the ratifier — and three ratify
  seams apply the clauses. The CA9 through-line in its purest form: the
  advisory surface and the executor are separate implementations of one rule
  and only one is maintained. SF-V1/SF-V5 closed it for AI LETTERS by running
  the ratifier's dry run before the letter is sent; the other five surfaces
  still compute their own answer.
- **The instrument.**
  1. **The sign-ability sweep.** On every arm the driver already runs, every
     surface that shows an answerable letter, an enabled chip, a priced
     Congress row or a counsel line is dry-run through the real ratifier AT THE
     MOMENT IT IS SHOWN (the SF-V1 consent dry run, generalised), and a row
     counts each "shown as signable, refused when signed" and each "refused
     without naming the clause the preview missed". The pin is zero on the
     committed arms and on three fresh seeds.
  2. **The treaty state-machine fuzzer.** Random lawful sequences of
     propose / accept / counter / break / truce / vassalize / release /
     declare / separate peace / Congress summons across courts and seeds, a
     thousand steps a seed, asserting the invariants `SYSTEMS_REFERENCE.md`
     §70 / §81 already state: every war pair has an instance and a purpose; a
     client's war is the lord's war and a truce binds every court that follows
     him; no state changes except through `set_diplomatic_state`; cooldowns
     never negative; `war_instances` / `participant_meta` / `diplo_key_meta`
     agree; the world round-trips through save/load at every step. A
     violation prints the sequence that reached it.
  3. **The answer-binding sweep.** With two or three letters queued in every
     order, every typed answer and every button is asserted to bind to the
     court it names (the IQ-7 closed grammar and the FA-N5 identity stamp,
     generalised to a shuffle test).
- **The structural fix that falls out** (and it absorbs CODE-2's `_process_dialogue_choice` and `_ratify_treaty` splits, done with purpose — *corrected October 13, 2026: it did not; both stayed over 500 lines and are S10b's CODE-2c*). ONE verdict, `treaty.can_sign(letter,
  world) → Verdict(ok, clause, price, who_must_consent)`, which IS the
  ratifier's own guard sequence lifted out, read by all six surfaces so a chip
  is enabled, a letter is answerable, a counsel line is offered and a Congress
  row is priced only when the ratifier would sign — and a refusal always
  names the clause. A letter that cannot be signed by construction (SFR-B1's
  leader-only war) is shown as mail with its reason and no buttons.
- **The verbs.** The three the depth campaign reached for: `ask <ally> to
  return <province>` (the liberated home soil, priced by the acceptance
  formula or refused with the clause); `bid for <court>` on an open allegiance
  auction (the §12.6 auction's missing player half); and the truce's followers
  announced — a truce that leaves a satellite's war running says so on the
  confirm and the dispatch, and the satellite's war is the lord's (RS-2's rule
  read at the truce). Each through the shared executor, GR5, a corpus row, a
  wizard chip.
- **Done when.** The sign-ability sweep reads 0 on every committed arm and
  three fresh seeds; the fuzzer holds its invariants for 10 seeds × 1,000
  steps; the answer-binding shuffle reads 0 misbinds; the 10 open rows closed
  or re-homed; `BASELINE_SERIES` byte-identical or re-recorded once with the
  verb's reach counted (the AI never bids or asks back in v1 unless GR5 says
  it must); the diplomacy items hold at 8.25 or better on a re-read of the
  CONG / OP / VOLTE arms.

#### DD-1 S6 landing record — the instrument before the fix (October 11, 2026)

*The three instruments built and read on the committed tree, nothing fixed —
the findings are Step 2's worklist, exactly as DD-0 S3 did. Rules
`SYSTEMS_REFERENCE.md` §106; rows `BUG_FIXES.md` §DD-1 S6 (DD1-1 … DD1-12, all
OPEN, owned by Step 2); memos `docs/audits/SIGN_ABILITY_SWEEP_2026_10_11.md`,
`docs/audits/TREATY_FUZZER_2026_10_11.md`, `docs/audits/ANSWER_BINDING_2026_10_11.md`;
records `docs/audits/dd1/`; pins `tests/test_dd1_sign_ability_sweep.py` (20),
`tests/test_dd1_treaty_fuzzer.py` (14), `tests/test_dd1_answer_binding_shuffle.py`
(10); ledgers `tests/data/treaty_fuzzer_known_violations.json`,
`tests/data/answer_binding_known_misbinds.json`. No change in `backend/`:
`BASELINE_SERIES` byte-identical by construction, no lever, no `.gd`, no
re-score.*

- **1. The sign-ability sweep** (`tools/sign_ability_sweep.py`). Every promise
  of the six surfaces dry-run through the REAL ratifier on a clone of the
  world at the moment it is shown (the accept road itself — never a second
  copy of its rules; 6 ms a clone), on `score_run`'s six diplomacy arms and
  three fresh seeds. **2,830 promises; A "shown as signable, refused when
  signed" = 11, every one a LETTER** — the ally petition that cannot be
  granted from the letter (×4, and its editor's raw code is B = 2), the
  client petition for a province already given, SFR-B1's leader-only
  settlement letter (×2, reproduced), the one-on-one settlement letter (×2);
  **every chip (2,287), Congress row (253) and settlement verdict (148) agreed
  with the ratifier**; the counsel never named a treaty on these arms; no real
  sign by the player was refused on any arm (SF-V1 / SF-V5 hold for the
  bilateral letters they govern — the eleven are petitions and settlement
  offers, which they do not).
- **2. The treaty state-machine fuzzer** (`tools/treaty_fuzzer.py`). Random
  lawful sequences of the ten verbs through the real executor as structured
  commands, the §70 / §81 invariants read after every step, the world
  round-tripped every step, every write to `diplomatic_states` attributed to
  its frame. **10 seeds × 1,000 steps: 81 distinct violations in 7 classes** —
  the bilateral armistice and the conquest vassalage leave the war instance
  claiming the pair at war (14, up to 330 steps); a WAR pair with no purpose
  (5, papered over by the load migration); the save round trip not identity
  on the pending popups, a counter-offer's `blocking`, a notification and the
  purpose (55); a client taken by an AI lord keeps the wars the lord does not
  fight (4 — SFR-D28's rule from the other side); a re-declared resolved pair
  keeps its exited / resolved stamps (3). **I3 held on every seed — 0 writes
  outside `set_diplomatic_state` over 10,000 steps**; nothing below zero; no
  verb raised. The refusal tally: the raw `war_instance_side_conflict` code
  36 times; the smoke seed's I7: `VASSAL→OPEN_BORDERS` signed by the ratifier.
- **3. The answer-binding shuffle** (`tools/answer_binding_shuffle.py`). Three
  letters in every order, every typed form and every button through the real
  endpoints against the shipped contract. **312 rows: 308 bound; 4 misbinds,
  ONE class** — `decline <court>'s pact` is not read as an answer (`pact` is no
  matter noun) and falls to the order desk; nothing moved.
- **The done-when, read:** the sweep 0 / 0 → **11 / 2, NOT met**; the fuzzer
  0 → **81 in 7 classes, NOT met**; the shuffle 0 → **4, NOT met** — each
  asserted NOT met in its pin so it is re-seated on purpose when Step 2 lands;
  every count lower-only, every class ledger a ratchet.
- **What the reading says about Step 2.** The five polled surfaces already
  agree with the ratifier on these arms — the "six places" problem is live in
  the LETTERS (petitions, settlement offers) and in the ratifier's own
  blindness (`validate_transition` unread; the instance not restamped on the
  bilateral exits). `can_sign` therefore has two halves: the guard sequence
  lifted out (the state machine first, then the ladder, the floors, the
  eligibility gates, the clauses) read by every emitter and every button; and
  ONE exit for a pair (the ratifier, the conquest and the settlement all
  restamp the instance through it). DD1-1 … DD1-12 are the worklist, with
  SFR-B1 / B2 / B5 / D34 and the other open diplomacy rows beside them.
- **Found building, kept in the tools:** the driver re-execs itself when
  `PYTHONHASHSEED` is unset (the child sets it); a dry run on a clone must
  restore `random`'s state or it moves the arm's own dice; the engine prints
  through `print`, not only `debug_print`, so the fuzzer captures stdout per
  step; `settlement_actions` imports `ratify_settlement_confirm` by name, so
  both bindings are patched; the console's cp1252 chokes on the arrows in the
  engine's own messages — every tool reconfigures stdout to UTF-8.

#### DD-1 S7 landing record, Slice A — one exit for a pair (October 11, 2026)

*Step 2b and the fuzzer's and shuffle's rows, fixed at their seams and read
back by the instruments as they stand; Slice B (`can_sign`, Step 2a) follows
the review pause. Rules `SYSTEMS_REFERENCE.md` §107; rows DD1-5 … DD1-11
FIXED in `BUG_FIXES.md` §DD-1 S6 (each with its re-read as evidence); pins
`tests/test_dd1_s7_one_exit.py` (nine); the instruments' own pins re-seated
to 0 (`tests/test_dd1_treaty_fuzzer.py`, `tests/test_dd1_answer_binding_shuffle.py`);
one older pin re-seated (`test_sr1b…::test_the_lords_truce_is_the_clients_truce`,
"war" → "armistice"). No lever, no `.gd`, no re-score; `BASELINE_SERIES`
byte-identical. The §2 table: DD-1 was sized 1.5 sessions, so Step 2 takes
the S7 slot and CODE-3 + DD-C move to S7b.*

- **The reading.** `tools/treaty_fuzzer.py`: **81 → 0** distinct violations
  over 10 × 1,000 + the 120-step smoke seed (every record re-run, the ledger
  `tests/data/treaty_fuzzer_known_violations.json` emptied); I3 still 0
  writes outside the setter; the refusal tally no longer carries a raw code.
  `tools/answer_binding_shuffle.py`: **4 → 0** misbinds over 312 rows (the
  record re-run, the ledger emptied). The sweep untouched (A = 11 / B = 2 —
  Slice B's rows).
- **The one exit** (§107.1): `cleanup_war_end` restamps the pair's instance
  from the state the setter wrote — ARMISTICE pauses the pair
  (`mark_pair_armistice`), a peace resolves it — on every road that already
  passed through it; the typed conquest and the forced-alliance arm (its
  setter now first) join it; the cheat's own mark retired (DD1-5, I1
  ownership 14 → 0).
- **The client rule on ENTRY** (§107.2): `_reconcile_vassal_diplomacy` reads
  §70.2 when a court becomes a client — its wars with courts the lord does not
  fight follow the lord's footing through the exit, its own war (it or that
  court leads) excepted, the settlement's plan rows skipped; reason
  `vassalage_entry` is a signed peace (DD1-8, I2 4 → 0).
- **The re-entry** (§107.3): a reopened pair leaves the resolved list; a
  returning court's row is merged, exit stamps cleared, first `joined_turn`
  kept (DD1-10, I5 3 → 0). **The purpose** (§107.4): live = not concluded;
  the load migration stays dormant for pre-S7 saves — the user's call, the
  default taken (DD1-6, I1 purpose 5 → 0).
- **The round trip** (§107.5, DD1-7): the row's popup diagnosis was wrong —
  `from_dict` restored the slots; the load pass retired what the live world
  kept stale. Three producers fixed, no load change: the letter-popup slots
  read against the manager; the counter producers write `blocking: False` (a
  current-turn offer by type; `blocking` has no reader); a cooled quarrel
  retires its standing card on the live world (I6 55 → 0). Nothing re-homed
  to DD-C. The hook's first run caught four older pins that held the OLD
  behaviour (the counter's `blocking` True; the GET as the first seam to
  retire a cooled card; a stale letter slot survivable on the live world;
  F6 / SR-4c's replacement bypass keyed on a stale card still standing) —
  each re-seated with its rule, the bypass keyed on the settlement record
  instead, and the load pass reading the raw slot so a pre-S7 save keeps its
  receipt.
- **The words** (§107.6, DD1-11): `backend/game_logic/treaty.py` born with
  `declaration_refusal_words` — "Bavaria fights beside us in the war with
  Austria — end that war first". **The nouns** (§107.7, DD1-9):
  `_CLOSED_MATTER_NOUNS` ∪ the words of `PROPOSAL_TYPE_DISPLAY`.
- **Found fixing, kept:** `_ratify_treaty` is `WorldState._ratify_treaty`
  (`world_state.py`), not the executor's; its refusal dict is prose only. A
  synthetic fixture whose states table disagrees with its instance must keep
  the old behaviour — the exit trusts only an ARMISTICE written or
  `conclude_objectives`, nothing defensive beyond that. A re-war on a
  resolved pair opens a FRESH instance unless the pair is re-attached to the
  old one (`attach_pair_to_war_instance` is the reopening, the fuzzer's
  road). The fuzzer's I2 exempts a war the client OR the court leads — the
  entry rule mirrors it verbatim. The ally petition speaks `available` and
  the client petition `enabled`, and the sweep reads `enabled` — Slice B's
  `stamp_option` writes both from one verdict.
- **Slice B's worklist, unchanged:** DD1-1 … DD1-4, DD1-12; SFR-B1 / B2 /
  B5 / D34 closed by it; SFR-B3 / B4 / D43 already homed (ending /
  ai_aliveness / narration); Step 3's verbs (SFR-D28 announce half, D40, D42)
  for S8's head.

#### DD-1 S7 landing record, Slice B — `can_sign`, the ratifier's spine (October 11, 2026)

*Step 2a: ONE verdict, `treaty.can_sign(world, letter) → Verdict`, the
ratifier's guard sequence lifted out of `WorldState._ratify_treaty` and read
by every surface that shows a letter, a chip, a price or a counsel line AND
by the ratifier, which keeps no guard of its own. Rules
`SYSTEMS_REFERENCE.md` §108; rows DD1-1 … DD1-4 and DD1-12 FIXED in
`BUG_FIXES.md` §DD-1 S6, SFR-B1 / B2 / B5 / D34 FIXED in §Step 8 (each
with the sweep's re-read as evidence); SFR-B3 / B4 / D43 recorded there as
already homed (VP-2 / SF-RR3 / SF-RR3 — ending, ai_aliveness, narration);
pins `tests/test_dd1_s7_can_sign.py` (25, one per rule),
`tests/test_dd1_sign_ability_sweep.py` re-seated to 0 / 0 (the done-when
MET, the four S6 clauses asserted gone, the caps zero, the live quick set
matched to its re-recorded record); the ten records
`docs/audits/dd1/sign_ability_*.json` re-recorded; memo
`docs/audits/SIGN_ABILITY_SWEEP_2026_10_11.md` §The re-read. ONE `.gd` edit
(`incoming_proposal_popup.gd`: `enabled` read for any letter's accept). No
lever, no re-score, no new serialized field; `BASELINE_SERIES` byte-identical.*

- **The reading.** `tools/sign_ability_sweep.py`: **A 11 → 0, B 2 → 0** over
  the nine committed arms and the quick seed (2,822 promises; the fuzzer and
  the shuffle still 0, their pins now assert it). Reproduced before fixing on
  the OP and PRESS arms from the committed records: PRESS t28 was TWO client
  petitions for Brunswick (Hesse's by the Congress's summons, Holland's by the
  end turn — the two producers each read the lord's own list); OP / REACH-AAR
  t7 was the ally petition read at ARRIVAL while the settlement editor was the
  current hard stop (the instrument displaces the editor into the queue, a
  state no player road reaches) and read again when shown, its grant's
  editor withholding Ratify with a hard stop whose `reason` key the
  confirm builder never read (so the popup fell back to the raw code).
- **The verdict** (§108.1). Four letter kinds, dispatched by shape: (a) a
  TREATY letter — the ladder (its sentence byte-identical), the `vassal_pair`
  clause (no treaty is signed inside a vassalage; release is the road),
  `validate_transition` (DD1-12 — the ratifier had never read the state
  machine), the floors (player only, byte-identical), the AP clause read
  PROPOSER-over-target (it read the player's score against `target`, which
  on an AI letter was France against herself), the AI-AI alliance rule, the
  war bargains, the vassal gates through the creator's ONE predicate
  (`vassal.vassal_treaty_refusal`, which `create_vassal_treaty` reads too),
  and with `at_send=True` the send road's own paradox HARD_STOP on a player's
  outgoing peace (SFR-D34); (b) a SETTLEMENT offer — the settlement road's
  eligibility gate for France's side, closing ONLY on `one_to_one_war` /
  `not_side_leader` (DD1-3, SFR-B1; the other codes would silence the
  producer, whose `offer_already_pending` already governs), then SF-V5's own
  carry; (c) an ALLY petition — the war live, a suspended draft to join (a
  MOUNTED editor means "back out first" — the handler's mounted arm is
  reachable by no answer seam), the clause still prevalidating (DD1-1); (d)
  a CLIENT petition — `vassal._grant_verdict` (DD1-2). Every refusal in
  words; `names_a_raw_code` is the sweep's own `_RAW_CODE_RX`.
- **The stamp** (§108.2). `stamp_option` writes ONE verdict under every key
  its readers use — `enabled` + `reason` (the client petition's popup, the
  driver, the sweep), `available` + `disabled_reason_display` (the ally
  petition's popup, the wizard) — and the `closed_clause` marker. Two verdicts
  disable WITHOUT the marker (`closes=False`): a client petition's `stands`
  (its handler's road must run — IQ7-RV2's DP-short Grant STANDS) and an ally
  petition's closed table (its handler's refusal ROUTES to the table, SR-2a).
- **Who reads it** (§108.3). The ratifier (`refusal_dict`: the same dict plus
  `clause`); SF-V1's `treaty_offer_refusal` (the legacy debug strings kept
  for the ladder and floor clauses); SF-V5's `_emit_settlement_offer_for_war`
  (the eligibility arm before the carry, the refusal named in telemetry);
  `build_ai_proposal_dialogue` at build and `refresh_letter_verdict` at the
  four `main.py` read seams (the incoming-proposal popup, the envoy payload,
  the pending-envoy poll and the mailbox activation for settlement letters);
  the ally petition at birth and at its refresher; the client petition's keys;
  the answer seam (NPC-21 widened by MARKER, never by dialogue type — a
  marked accept is refused with the verdict's words, the letter standing,
  nothing logged as our rejection, no cooldown: SFR-B2 / SFR-B5); the send
  road (`execute_proposal` reads `can_sign(at_send=True)` — a proposal the
  table would refuse never departs, SFR-D34's paradox named through the same
  words); the wizard's chips (`_proposal_action` asks the verdict first, its
  sentence on `disabled_reason_display`, FA-D17's words kept for the paradox);
  the Congress's `_treaty_lever` and the peace levers (closed in words under
  `peace_closed`); the counsel's `_treaty_hint` (an alliance at relation 31
  against a floor of 40 now hints the defensive alliance; at war under the
  paradox, the armistice); the in-transit stale return names the clause.
- **Beside the verdict.** DD1-2's root: `petition_subject` skips a province
  another client's STANDING petition names (`regions_under_petition`). DD1-1's
  B rows: the confirm's `ratify_blocked_reason` reads a hard stop's `reason`
  through the settlement display map (`no_direct_war_score_for_covered_enemy`
  added, in words, the court named beside). DD1-4: `propose_white_peace` on a
  live war the player names reads the eligibility gate BEFORE the backfill
  resolver, so a war gone one-on-one refuses with its own clause.
- **Found by the fuzzer's live pin, fixed (its walk differs per
  `PYTHONHASHSEED`; seeds 4 and 5 reached what 0–3 did not):** the carve's
  pair stamp (`formations._seed_client_roster`) wrote `diplomatic_states`
  directly — through the setter now (I3); and a shadow-command card whose
  marshal (or Emperor) marched in `advance_turn` stood stale on the live
  world while the load pass retired it (DD1-7's class) — `end_turn` reads
  `petition_retirement_reason` once more after `advance_turn`, with its
  receipt (I6). Both seeds read 0 under every hash seed tried.
- **Pins re-seated with the rule (seven):** `test_sr2a_one_verdict_per_screen::
  test_an_open_table_flips_the_arm` (a mounted editor reads "back out
  first"; the suspended draft is the open table); `test_crt1…::
  test_the_proposal_confirm_twin_sends_nothing` and `test_phase4_batch3…::
  test_proposal_sent_logged` (the send road refuses a pact under its floor
  and a peace with a court already at peace — the fixtures send a treaty
  the table signs); `test_iq10_client_pass::test_the_line_does_not_add_a_
  second_full_stop` (the `.gd` verb line); `test_iq7_review_round::
  TestClientSourcePins` (the `.gd` reads `enabled` for any letter);
  `test_igr_f_envoy_digest::test_the_headline_names_a_formed_court` (the
  Kingdom of Italy boots as France's client — its letter is withheld now; the
  headline is read on a released Italy); the sweep pin (above).
- **Found fixing, kept:** the ratifier's refusal dict names `target_nation`
  on the ladder / floor / AP clauses and the player's counterpart on the
  bargain / vassal clauses — the verdict carries `target` so the dict is
  byte-identical; the paradox is the SEND road's gate, not the ratifier's
  (an incoming peace under it is a WARNING, and the Congress's "sign a peace"
  lever reads the ratifier's view, since the court's own envoy can bring it);
  the chip under the paradox keeps FA-D17's exact words (pinned); a hard
  stop is `{"reason", "enemy"}`, never `display` / `code`.
- **The score re-read** (CONG / OP / VOLTE through `score_run run` into a
  scratch dir, `check` run THERE, the archive untouched): the diplomacy
  items — see §108.5 for the figures.
- **S8's head:** Step 3 the verbs — `ask <ally> to return <province>`
  (SFR-D42), `bid for <court>` (SFR-D40), the truce's followers announced
  (SFR-D28's announce half); then CODE-3 + DD-C (S7b). CODE-1 batch 4 / 5
  ride the heads after DD-1. ✅ **S8 LANDED October 12, 2026 — the record
  below.**

#### DD-1 S8 landing record, Step 3 — the verbs (October 12, 2026)

*Step 3: the three verbs the depth campaign reached for and could not touch,
each through the shared executor (GR5), a corpus row and a wizard chip, each
reading ONE verdict the way `can_sign` taught. Rules `SYSTEMS_REFERENCE.md`
§109; rows `BUG_FIXES.md` SFR-D42 / SFR-D40 / SFR-D28 FIXED (SFR-D28's entry
half was Slice A's DD1-8); pins `tests/test_dd1_s8_the_verbs.py` (37); seven
corpus rows `dd1-s8-*`; `backend/ai/routed_order_words.py` regenerated (+7
words: asks, bid, bids, demands, enter, outbid, requests — `tell` / `urge`
left out of the ask regex: as routed order words they turned CRT-3's
"well then tell me why not retreat" from a question into an order); the
sweep's chip poll widened to the two new chips (`tools/sign_ability_sweep.py`
`VERB_CHIPS` / `dry_verb_chip`), its committed records UNCHANGED (no arm shows
either chip: no home province is ally-held and no auction opens on the nine
arms or the quick seed — A 0 / B 0 re-read); the fuzzer and the shuffle 0;
`BASELINE_SERIES` + M1–M7 byte-identical with no re-record; two `.gd` edits
(the wizard's two echoes; the Cabinet door's court-gated keywords in
`main.gd`, so a typed ask-back or bid is claimed by the wizard like every
other diplomatic order — WO slice 7's ruling; the Godot parse report
regenerated). The session's head was CODE-1 batch 4
(`CODE_HEALTH_PLAN.md` §CODE-1 BATCH 4): levers 496 → 429.*

- **`ask <ally> to return <province>` (SFR-D42).** `treaty.can_ask_return(world,
  asker, holder, region) → Verdict` is the ONE gate — the clause in words
  when the ask cannot be made: no province named (the ones the ally holds
  listed), unknown, not our home soil, already ours, not held by that court,
  not an ally (the state named), the holder's own live war purpose on it, no
  DP; `treaty.ask_return_score` is the ONE answer, the acceptance formula for
  a return (the relation between the courts, +25 fighting beside us against a
  common enemy, −income // 10 and −20 more for a capital, +15 when the ally
  took it from OUR enemy — the liberator's road, −40 when it took it from us;
  granted at 40). `diplomacy.ask_return_province` is the act: a delivered
  ask costs 1 DP whatever the answer (the player's pool; an AI court's
  `nation_dp` when it holds any — the sponsor rung's rule); a grant moves
  the province exactly as a treaty cession does (controller, stability 50,
  the title record — popped, a home province being title by construction);
  ONE log type `province_returned` with its `outcome`, the dispatch beat on a
  grant. Read by the chip under the ally's card (`_ask_return_actions`, one
  per home province the ally holds, `region` on the row, the likelihood from
  the formula), the typed road (`diplomatic_ask_return` — the ask-verb
  regex `_asks_a_province_back`, read before the mission and proposal arms
  that swallowed it; the province resolved from the raw text by the longest
  region name) and the AI's own tick (`ai_diplomacy.process_province_returns`,
  GR5: a court asks its ally only when the formula says the ally would
  grant — boot-dormant, pinned; the series unmoved).
- **`bid for <court>` (SFR-D40).** `ai_diplomacy.allegiance_bid_refusal` is
  the ONE gate (no auction open — the court named and the ones in play
  listed; at war with it; no sum; the chest; the DP), `place_allegiance_bid`
  the act: the gold moves to the minor's chest at once (a gift, not a bond),
  the bid is recorded on the auction (`bids[suitor]`, cumulative, in the
  save — `SAVE_FORMAT_REFERENCE.md`) and weighed at the resolution as
  `gold // AUCTION_SPONSORSHIP_LEAN_DIVISOR` beside relations and standing
  patronage (100 gold = ten turns of a 10 g/turn subsidy); a bidder is a
  suitor by that act. The typed road (`diplomatic_bid`, `_bids_for_a_court`;
  the sum from the raw text, `DEFAULT_ALLEGIANCE_BID` 100 when none), the
  chip on the court's card (`_bid_actions`, shown only while the auction is
  open) and the chip on the auction's own notice (`action_command` on the
  flip announcement — the dotation / recall idiom); the Admiralty-style
  ledger line names our standing bid. No AI court bids in v1 (its standing
  patronage is its bid, §12.6) — the function is theirs to call.
- **The truce's followers (SFR-D28's announce half).** `get_peace_commitment_
  conflicts(…, truce=True)`: for an ARMISTICE the paradox arm is not a stop
  (the send road exempts a truce) but the truce's own WARNING — `war_runs_on`,
  "Bavaria stays at war with Austria under this truce — an ally, not a
  client: her war runs on, and 3 French corps stand on Bavarian soil under
  the truce" (`allies_whose_war_runs_on`: the speaker's allies, never its
  clients, still at war with the counterpart or its clients; our corps on
  that ally's soil counted) — read by the armistice's confirm and the
  incoming letter through `build_war_context_snapshot`; the clients the truce
  BINDS stay on the SR-1b clients line beside it. The dispatch's
  `armistice_ratified` carries `{followers}` = `diplomacy.truce_followers_line`
  (both halves) from the ratifier's one producer.
- **The recipe, walked:** `VALID_ACTIONS` + the no-marshal list + the
  `DIPLOMATIC_ACTION_ALLOWLIST`, the parser's list, `_action_costs` (0 AP),
  the executor's free-action list and dispatch tuple, the delegated-method
  set, the three display maps, the prompt builder's diplomatic types,
  `CAMPAIGN_LOG_TYPES` 173 → 175 (`allegiance_bid`, `province_returned`,
  flipped consciously; the category, the routine tier, the court-to-court
  visibility arm, the one-liners), the dispatch's template / row / priority,
  the transit-gated sets (both verbs dispatch through `_execute_diplomatic`'s
  gate; the FA-N81 echo table taught the ask arm's `ask_region` var), the
  CN-4 census taught the same var.
- **Found building, kept:** a French corps already stands on Bavarian soil
  at boot, so the followers line counts three with Ney and Lannes marched in
  (the pins count, never hard-code); the notification collector's reader is
  `to_list`, not `get_all`. **The hook's first run failed 41:** four more
  `len(CAMPAIGN_LOG_TYPES) == 173` pins (flipped to 175 with the note), the
  meta-executor's twin `free_actions` list, the IQ-1 chest census (the bid
  now calls `record_gold_spent`), the AAR-15 truce pin's exact
  `template_vars` (the `followers` key popped before the compare), and the
  seventeen parser cassettes — the parse prompt renders its action list
  from `VALID_ACTIONS`, so the two new actions moved every prompt's hash;
  the fingerprints were re-stamped keylessly (the L-1 / RF-1 idiom:
  `request.prompt_sha256` / `prompt_chars`, the manifest, the re-stamp
  record; the responses untouched) and the prompt builder's own text was
  left as it was (the fast parser routes both verbs above the LLM gate).
- **Gate:** the new pins 37; `test_campaign_log`, `test_ai_intent_participation`,
  `test_cx_r1…` (the routed words), `test_dd1_s7_can_sign`, the serialization
  pin, `test_sr2a…`, the FA-N81 transit pins, the CR-1 corpus gate (685
  rows), the ratchet (`LEVERS_CAP` 429), the CN-4 chip census (31), the DD-1
  instrument pins (sweep / fuzzer / shuffle, 83 with the one-exit and
  retire-tool pins), `test_ai_intent_threat_migration` + `_variance` +
  `_assurance` (121 — `BASELINE_SERIES` byte-identical); `ruff` clean; the
  full suite on the hook.
- **Next:** S7b — CODE-3 + DD-C (`CODE_HEALTH_PLAN.md` §CODE-3; §3 DD-C),
  CODE-1 batch 5 at its head (the 116 levers in the `game_logic` modules
  over 3,000 lines).

### DD-A — "Can a new player read it?" (= UXR-0 + UXR-1, S1)

- **Weak spot.** The first ten minutes are the tutorial, and on a 3440-px
  monitor its card is 396 px of 13-px type. There is no DPI detection, no
  stretch mode, and the capture harness never shoots a physical ultra-wide
  frame.
- **Instrument.** The IQ-10 harness gains a `physical` mode: a window of the
  target resolution, Interface Scale as the player would have it, and a census
  of every visible text node's rendered cap height in PHYSICAL pixels. A node
  under **16 px** (≈ 11 pt at arm's length on a 27-inch 1440 panel) is a red
  row; under 13 px is a P1.
- **Done when.** Zero red rows on the tutorial, the dispatch, the terminal, the
  top bar and the Generals screen at all four resolutions with the auto-derived
  scale; the user reads the tutorial card on their monitor without leaning in.

### DD-B — "The fresh-eyes campaign" (S13)

- **Weak spot.** 16.5 defect rows per 10 hand-played turns against 0.4 scripted.
  The driver answers every popup by policy and never clicks; the client is
  where the player lives.
- **Instrument.** Three agents who have not read the ledgers, each playing
  20 turns in the real client (Mode C, `SOVEREIGN_PORT=8006`, the user's
  resolution) on a stated road, filing every confusion as a row with a frame.
  The judge is the ONE judge in `tools/_score_probes.py`; the metric is rows
  per 10 turns by severity.
- **Done when.** Under **5 rows per 10 turns** and **0 P1** across the three
  roads, or the rows are filed and homed and the user rules on the remainder.
- **✅ Run October 14, 2026 (S13) — NOT met; filed and homed.** 69 causes in 60
  turns (11.5 per 10 turns; P1 3 · P2 21 · P3 45); 62 rows to S13b, 9 design
  questions to `DESIGN_REFINEMENT.md` §DD-B for the user at S15. The write-up is
  `docs/audits/DD_B_FRESH_EYES_2026_10_14.md`.

### DD-C — "Nothing fails silently" (= CODE-3's second half, S7)

- **Weak spot.** 368 handlers swallow without a word; the save failure that
  broke every save for the rest of a campaign reached the server console and
  nobody else.
- **Instrument.** Fault injection on `save_game` / `autosave` / `load_game`
  (disk full, a non-serializable field planted on a marshal, a truncated file)
  once per turn over a 40-turn driver run; a round-trip equality check
  (`to_dict(from_dict(x)) == x`) on every autosave; the client's save/load
  surfaces asserted to SHOW the failure.
- **Done when.** Every injected fault reaches the player as a sentence on the
  rail or the save dialog and the log at WARNING with the site; the ratchet pin
  holds the silent-handler count at zero in `save_manager.py`,
  `world_state.py`'s serialization and `main.py`'s save routes.

#### DD-C landing record — nothing fails silently: the save path (October 12, 2026)

*Pre-Deploy S7b, the session's second commit (after CODE-1 batch 5 at its
head); CODE-3 slice 1 lands beside it (`CODE_HEALTH_PLAN.md` §CODE-3, part
1). Rules `SYSTEMS_REFERENCE.md` §110; pins
`tests/test_dd_c_nothing_fails_silently.py` (33).*

- **What was still silent, measured on `91c85e43`** (FA-S15-2 had already put
  the AUTOSAVE's failure on the rail): a manual save's and a load's failure
  reached the player as the raw OS error — filesystem path included — and
  reached no log at all; a corrupt save **vanished from the Load menu without
  a word**, so Continue silently resumed whatever older save came next; a
  failed **Final save** said nothing on either of its roads, and
  `write_final_save` could raise before its own `try`; `list_saves`' `except
  (json.JSONDecodeError, Exception)` swallowed as broadly as any bare handler
  and the census could not see it (a tuple); the client printed "Save failed:
  Save failed: [Errno 28] …".
- **The reading of "the save path raises `SaveError`"** (a deviation from the
  plan's words, recorded): the STAGES raise a typed
  `save_manager.SaveError(message, kind, site, reason, detail)` — the folder,
  the world's own `to_dict` (FA-S15-1's `delattr` failed there), the write,
  the read, the parse, the version, the rebuild — and the DOORS (`save_game`,
  `load_game`, `autosave`, `write_final_save`, `delete_save`, `list_saves`)
  convert it: `report(err, err.site, every=True)` and the sentence. The doors
  keep FA-S15-2's contract and ruling — none raises, a save never aborts the
  turn — because `executor.py`'s typed `save <name>`, the routes and the
  fixture tools consume the dict, and a raising door is the one-of-several
  shape FA-S15-2 refused. One conversion per door; no caller remembers anything.
- **The sentences** (a filename at most, never a path; every pinned fragment
  kept): "Save failed — the disk is full. Free some space and save again." /
  "…the saves folder cannot be written to (permission denied)." / "…part of
  the campaign could not be written down. This is a bug; the server log names
  the part." / "Load failed — the save file is corrupt and cannot be read; it
  may have been cut short while it was written." / "…save file not found:
  x.json" / "…the campaign in this save could not be rebuilt (KeyError). This
  is a bug; the server log has the details. Your current campaign is
  untouched." The log names the first value JSON cannot write by its path
  (`world_state.marshals.Ney.original_nation (object)`). The write keeps
  `json.dump` streaming into the temp file (FA-S15-2's forcing shim fails the
  save there), and a failed write removes the half-written temp file and
  leaves the previous save whole.
- **The surfaces.** The autosave's rail row (still its one producer, now
  behind `save_manager._announce_failure`) carries the reason sentence in
  `details.detail` instead of the OS text; a failed Final save raises its own
  title ("The campaign's Final save could not be written") on both roads;
  `GET /saves` carries `damaged: [{filename, saved_at, message}]` beside
  `saves` (no `success` key — the clients gate on shape; `list_saves()` keeps
  its contract); `load_dialog.gd` lists the damaged files disabled with the
  reason; Continue in `main.gd` resumes the newest READABLE save and names any
  newer file it could not read; `_failure_line` prints the backend's sentence
  once (the prefix only where a route's own refusal lacks it).
  `load_dialog.gd` joined the parse harness and its stale-guard list; the
  harness reads 67 scripts, 0 failures.
- **The routes** (`main.py`, CODE-3 item 4): the 14 crash handlers report at
  WARNING with their site (`every=True`) and carry `debug_error {class, site}`
  under `DEBUG_MODE` only; their `traceback.print_exc()` STAYS — the score
  instrument's `ai_aliveness.F2` reads "Traceback" in an arm's log as a crash,
  and a route that fails is one (the design review's catch). The five silent
  preview / ledger routes speak the same way. `main.py` reads 0 silent.
- **The instrument:** `tools/save_faults.py`, driven by the driver's new
  `--save-faults` at FA-102's turn boundary (in-process only; `getattr`, the
  hand-built `Namespace`s; in `meta.json` only when on): one fault a turn,
  rotating a full disk (the write raises `OSError(ENOSPC)` after a partial
  write), a non-JSON value planted in a serialized Marshal field alternating
  with FA-S15-1's own `delattr`, and a save cut to half its bytes; each probe
  checks the sentence reached the player (the `/save` / `/load` reply, the
  rail row, the `/saves` damaged list), a WARNING named the stage's site (and
  the planted field's path), the world was untouched (measured around direct
  `save_manager` calls — the HTTP envelope mutates the world on its own), the
  next clean autosave recovered and retired the row, and the round trip
  `to_dict(from_dict(x)) == x` held on the file it wrote.
- **The reading** (`commanded_full40.json`, 40 turns, 32 s): **40 of 40
  faults reached the player and the log** — disk full 14, unserializable 13
  (planted 7, `delattr` 6), truncated 13; **40 of 40 round trips equal**; the
  world untouched every time. **The instrument is transparent:** the probed
  run's digest equals the plain run's line for line. *Found reaching that:*
  the round trip's scratch world passes `WorldState.__init__`, which empties
  Berthier's display-only line rotation (IQ-8 item 8's chokepoint for "a
  campaign begins") — twelve battle lines took other words, casualties
  identical; the instrument restores the counter around its check. (The
  default driver policy's passive France falls at turn 34 — The Eclipse — so
  the forty-turn reading rides the commanded script.)
- **The design review** (a read-only Plan agent before slice 1) is folded in
  throughout: the `report` binding in five modules (`turn_manager` keeps a
  local `report = []` beside a silent handler — the conversion uses an
  `_errors` alias there), the F2 "Traceback" gate, the tuple handler, the
  identifier-only site hints, `debug_error` read from main's own
  `DEBUG_MODE` (the dev `.env` sets it, conftest does not pin it), the Final
  save, and the envelope's pollution of a diff taken across a route.
- **Retired with the rewrite:** FA-S15-2's two levers
  (`SAVE_DIR_FAILURE_IS_CAUGHT`, `SAVE_FAILURE_IS_ANNOUNCED`, Sept 6) and
  their two lever-down tests; L1's live half is re-pinned
  (`test_save_game_never_raises_on_a_directory_failure`).
- **Found by the hook, not by the slice's own family run** (the first commit
  attempt aborted on three): two FA-16c source pins read the load's
  "Clear transient per-turn data" block through
  `inspect.getsource(load_game)` — the block moved into `_rebuild_world` with
  the rebuild stage, so both re-seat onto that stage, their intent unchanged;
  and EP-F2's plural-hedge census caught the Continue line's "file(s)" (now
  `Utils.plural` with its verb agreeing).
- **Gate:** the DD-C pins 33, FA-S15-2 + `test_save_load` + the endpoint,
  restart, tutorial, menu, GE-1 and health-check families (383 together);
  `BASELINE_SERIES` + M1–M7 byte-identical with no re-record, the CR-1 corpus
  harness, the driver's own pins (1,224 together); `ruff` clean; the Godot
  parse harness 0 failures; the full suite on the hook.
- **Done-when:** every injected fault reaches the player as a sentence on the
  rail or the save dialog and the log at WARNING with the site — **MET** (40
  of 40); 0 silent handlers in `save_manager.py` and `main.py` — **MET**;
  `world_state.py`'s — **MET** by CODE-3's conversion, the session's third
  commit (`CODE_HEALTH_PLAN.md` §CODE-3 part 2: silent 367 → 6, the residue
  the console tee and the reporter's guard). **DD-C DONE.**

## 4. What is deliberately NOT in this plan

- **No balance or mechanics change** — except where a row names one: since
  October 14, 2026 the DD-B rulings (S13b), SFR-B3 (S14), VP-1 (S14b), the
  events (S14c) and DW-2 (DDB-X5). Each re-pins any series it moves with its
  row named; a code-health slice that moves `BASELINE_SERIES` is still a bug in
  the slice.
- **No new UI surfaces** — except where a row names one: the first-run sizing
  card, and since October 14, 2026 the event letter (S14c, on the existing
  mailbox transport), VP-1's designs (S14b, on existing screens) and the
  School's second lesson (S14d, the existing lesson frame).
- **No re-score** until the Score Finish residue resumes (S10); a reading
  during the refactor would measure the instrument's noise.
- **The lever convention stays for NEW slices** (a lever lands with its
  attribution and is retired the session after); CODE-1 retires the backlog,
  it does not ban the practice.

## 5. The user's calls (each has a default; silence takes it)

1. **Order.** Code health first, as asked; UXR-0/1 ahead of it because it is
   one session and the user's own report. *Default: the table above.* ✅ *Taken
   October 9, 2026 ("go"), with the adjustability review's seven decisions at
   their defaults (`docs/audits/UXR_ADJUSTABILITY_REVIEW_2026_10_09.md` §7): S1
   grows to S1a (landed) + S1b (the Settings additions, next).*
2. **The Score Finish residue** pauses until S14. *Default: pause.*
3. **Interface Scale cap** 2.0 → 3.0 and an auto-derived default. *Default: yes.*
4. **Lever retirement scope.** Everything landed before October 1, 2026; the
   October levers keep one more session of attribution. *Default: yes.*
5. **DD-B's players** are agents in the client; the user plays the fourth
   campaign at their own pace. *Default: yes.*
