# NAVAL_SPEC.md — "The Wooden Wall": the naval abstraction, the blockade war, and the liberation of Ireland (DEF-5)

> **v1.0 — AUTHORED August 1, 2026. STATUS: DRAFT FOR USER GATE (§12).**
> **v1.0.7 — December 12, 2026, row FUN, Session FUN-5 "the sea made plain" (§22):** seven straits are crossed like rivers, closed only while the enemy side that sails their sea is the stronger there; a fleet counts only in the seas of the yards its court holds and its authored `stations` (§3.1 and §4.1 amended; §4.2's blockade unchanged); the Descent's window opens voyages only. Nothing else in this spec moves.
> **v1.0.6 — November 1, 2026, NV-D5's PIN WRITTEN at RE-H (`RECURRING_EVENTS_SPEC.md` §16b, §22.1):** `tests/test_nv_d5_colonial_copy.py` — the allow-list scan of every string literal in `backend/**/*.py` (the AST; docstrings and bare keys are not surfaces) and the client's `scripts/*.gd`, and of the shipped scenario outside `moments.affairs`: the four surfaces are the Net line and its readers (`economy_executor.py`, `meta_executor.py`, `world_state.py`'s income breakdown, the two typed desks, `main.gd`), the ledger's "Overseas trade" row (`ledger.py`, `strategic_ledger.gd`), the affairs' authored copy (the Haiti letter in the scenario and the fixture; the letter's run-in default in `incoming_proposal_popup.gd`) and the Admiralty's squadron line (RE-H's second landing). Each allowed row must stay live, so the list cannot rot; a colonial string anywhere else fails. Nothing else in this spec moves.
> **v1.0.5 — October 30, 2026, NV-D5 AMENDED (the user's ruling of `RECURRING_EVENTS_SPEC.md` §0b P5, "Take the defaults"):** the §10 row's "no colonial strings on any v1 surface" becomes an **allow-list** — the affairs' authored copy (the Haiti letter, `RECURRING_EVENTS_SPEC.md` §6.5), the Net line, the ledger's "Overseas trade" row and the Admiralty's squadron line; no colonial *mechanic* enters (EB-2's `test_france_authors_no_overseas_pool` stands). The copy-scan pin v1.0.4 credited to NV-0 was found never written; it lands at RE-H as `tests/test_nv_d5_colonial_copy.py`. Nothing else in this spec moves.
> **v1.0.1 — August 2, 2026, pre-gate Q&A amendments (user questions):** the §3.2 admiral-talent
> ruling (structural, not a stat — with the one-number option recorded), the §4.4 trigger
> enumeration (battles fire in exactly two situations, never ordered), the §9 **Crossings
> verdict line** + `strait_open`/`strait_shut` flip beats (closes the "do we SEE when the
> Channel becomes crossable?" gap), and gate **Q7** (texture options, default OUT).
> **v1.0.2 — August 2, 2026 (user: "it should be tough to increase fleet"):** the §3.5
> **three-brakes** statement of record (time is the wall, gold is deliberately the weakest
> brake), **green-crew dilution** (new ships join at readiness 40 — crash-building buys
> hulls, only sea-time buys a navy), and the **no-prize ruling** (conquering a dockyard
> grants the YARD, never ships; an eliminated nation's fleet disperses; seizure = the
> NV-D2 Copenhagen family). The fast road to naval weight is DIPLOMACY (§5.3 pooling),
> with its authored discount — exactly the historical Combined-Fleet answer.
> **v1.0.4 — August 2, 2026, THE ASSURANCE PASS (user-directed; record = §13.6):** the §9
> **legibility contract table** — one named answer per naval state to "where do I SEE it?"
> — adding the two MAP render arms the spec had missed (sea-link verdict tint + port
> blockade glyph: the map is where movement decisions are made) and the Admiralty
> **Blockade board** (who blockades whom, effects quoted both directions); the §10 GR9
> tightening (every deferral row now carries a falsifiable test — NV-D5 gained the
> copy-scan pin; the no-player-facing-promise rule stated as the standing preamble); §8's
> appended campaign-log type list reconciled with the beats §9 actually names.
> **v1.0.3 — August 2, 2026, THE CODE-GROUNDED FEASIBILITY & COST REVIEW (user-directed;
> full record = §13):** every claimed seam verified against master and named; **measured
> boot economy** (France net +2,107/turn) re-blessed `SHIP_COST` 150→**400g** (a ship must
> out-price a fortification, not undercut a depot); **shipyards confirmed NOT a building**
> — the dockyard ruling is recorded (§13.3, deferral NV-D9); and TWO structural
> corrections the arithmetic forced: the blockade is now **untargeted** (covers/pins ALL
> at-war enemies — the RN's simultaneous Brest/Ferrol/Cadiz/Texel watch; a targeted
> blockade let Spain drill to 100 untouched and broke anchor A4) and readiness gained the
> **war drill ceiling 75** vs a superior hostile fleet (unbounded recovery let the Descent
> oscillate open whenever Britain massed the Channel). §5.3's worked math restated at the
> ceiling; A4 holds; the boot-rush variant recorded as live-by-design at the diversion's
> 45%. Nothing in this
> document is built. Owner rows consumed: `MAP_IMPLEMENTATION_PLAN.md` **DEF-5** (+ the
> Free Ireland rider), **DEF-6** (Channel edge — demotes to the naval-gated crossing here),
> **DEF-8** (explicitly NOT consumed — §3.4); ROADMAP **Phase 11** (Britain naval/subsidy
> pressure "needs DEF-5") is this spec's spine home.
>
> **The user's standing directive for this spec (Aug 1, 2026):** *build the naval spec — it
> can be abstracted; look into history; balance fun with lean design and usability.* Every
> section below answers to those four clauses, in that order of authority.
>
> **Why now (the played-world evidence):** the August-1 re-measure
> (`docs/audits/AI_V_SWEEP_2026_08_01.md` §10.5, rank 2) upgraded DEF-5 urgency — **Spain
> besieged London on turn 5** and the Channel walks both ways. The wooden wall that defined
> the period does not exist in the game, and its absence is now the believability ceiling.

---

## §0. Scope guard — what "abstracted" means here

**There is NO naval map layer.** No sea zones, no fleet pieces on the war table, no admiral
roster objects, no naval movement orders, no port sieges. A nation's navy is **one record**:
ships, readiness, posture. The sea exists in this game only through its four consequences on
the land war (§4). One new serialized field. Two postures. Four verbs. Zero new screens.

What the player experiences: the Channel finally *means something* (both ways), Britain can
be strangled or descended upon but never walked into, and Ireland becomes the mid-game naval
story the DEF-5 rider contracted. What the player never sees: hex-by-hex frigates.

Out-of-scope items each carry an owner in §10 (GR9) — nothing below is silently dropped.

---

## §1. History → mechanics (the "look into history" clause)

Each row is a load-bearing historical fact, its source anchor, and the ONE mechanic that
carries it. If a mechanic can't cite its row, it gets cut.

| # | The fact | Anchor | The mechanic |
|---|----------|--------|--------------|
| H1 | RN supremacy was **structural**, not tactical: ~100+ ships-of-the-line and the yards/crews to sustain them vs France's ~45 and Spain's ~30. No continental power could out-build it inside a war | 1805 orders of battle; the Trafalgar campaign | Authored fleet sizes (§3.2); build rate capped so parity-by-build takes ~25+ turns (anchor A1) |
| H2 | **Blockade rots the blockaded, not the blockader.** Cornwallis off Brest and Nelson off Toulon kept RN crews at sea and drilled; French crews sat in port and decayed — that gap, not ship quality, decided Trafalgar | The close blockade, 1803–05 | Readiness: blockading fleet holds 100; a blockaded fleet decays −5/turn to floor 50 and sorties at that readiness (§3.3) |
| H3 | The invasion of England needed the Channel **for a window, not forever**: "Let us be masters of the Strait for six hours, and we are masters of the world." The Boulogne camp waited two years for a window that never came; Villeneuve's West-Indies diversion was the attempt to make one, and Trafalgar was its price | Boulogne 1803–05; the Trafalgar campaign | The Descent chain (§5.3): a visible camp + a **window** (diversion gamble, fleet action, or pooled parity) — never permanent naval parity |
| H4 | **Small expeditions slip past.** Bantry Bay (Dec 1796) put 43 sails and ~15,000 men off Ireland unintercepted — the weather, not the RN, stopped the landing; Humbert landed ~1,100 at Killala in 1798 | Bantry Bay 1796; the 1798 rising; Emmet 1803 | Expedition evasion odds scale with size, not courage (§4.3): Ireland at Bantry scale is genuinely reachable; a Grand Army is not |
| H5 | **The real war was economic.** After Trafalgar, Napoleon's answer was the Berlin Decree — close the Continent's ports and bleed Britain's trade; Britain answered with Orders in Council. Neither side could touch the other's soldiers, so they besieged each other's ledgers | Continental System 1806–; Orders in Council 1807 | Blockade + CS 2.0 as income/war-weariness warfare (§5.1) — a real path to make Britain sue WITHOUT invasion, which the game today lacks entirely |
| H6 | **Coalition fleets pooled badly.** The Combined Fleet at Trafalgar was a Franco-Spanish patchwork — signal friction, undermanned Spanish ships, mutual distrust | Trafalgar, Oct 21, 1805 | Allied/vassal fleets pool at ×0.8 (§3.2) — Spain and the Batavian squadron matter, at a discount |
| H7 | Britain's counterstroke was the **descent** — Hanover 1805, Copenhagen 1807, the Peninsula — possible only because the RN owned the crossing | British expeditionary practice | The crossing gate (§4.1) is ratio-based, not France-literal: Britain's landings keep working at boot because their ratio clears; Spain's London walk dies because theirs doesn't |

The un-modelled remainder of history (weather, Copenhagen's fleet seizure, privateers,
colonies) is owned in §10, not forgotten.

---

## §2. Design principles (the "lean design and usability" clause)

1. **One store.** `world.fleets` is the only new serialized field (§8). Absent → all naval
   logic dormant (legacy world, bare flag world, every existing test: boot-zero by
   construction — the EC-W idiom).
2. **Consequences, not simulation.** The fleet record does exactly four things: gates
   crossings, blockades economies, carries expeditions, fights when those collide. If a
   proposed feature isn't one of the four, it goes to §10.
3. **Shown = applied.** Every odds figure, blockade cost, and readiness number the player
   sees is the number the resolver uses (the Q3/IGR-E discipline). Refusals name the gap
   ("The Royal Navy commands the Strait — 100 sail against our 31 effective").
4. **GR5 everywhere.** One predicate gates player and AI movement alike; the AI prices
   ships, postures, and expeditions through the same executor verbs. No France-literal
   naval logic (the existing Britain `naval_income` literal is *absorbed*, §5.1).
5. **Deterministic under `campaign_seed`.** Every roll (evasion, diversion, battle jitter)
   uses the AI-0b sha256 helpers. Same seed, same Trafalgar.
6. **Europe-scoped (N1).** Legacy fixture world authors no `navies` block; every legacy pin
   stays byte-identical.
7. **Authored, not derived (D7 discipline).** Fleet sizes, ports, dockyards are scenario
   content in `europe_1805.json`, validator-clamped — reviewable by reading the file.
   **Never** derived from the over-true `is_coastal` flag (§3.4).

---

## §3. The model

### 3.1 The fleet record

```python
world.fleets: Dict[str, dict]  # keyed by nation, present only for nations with authored navies
# {
#   "ships": int,            # ships-of-the-line equivalent (the only strength number)
#   "readiness": int,        # 40..100, the H2 mechanic
#   "posture": "guard" | "blockade",   # v1.0.3: UNTARGETED — blockade covers all at-war enemies
#   "camp_turns": int,       # §5.3 Descent prep counter (France-side; 0 for everyone else)
#   "diversion_last_turn": int,  # §5.3 / SR-5c — the turn of the last Grand Diversion this naval war (-1 none; was `diversion_used: bool`, migrated on load)
#   "window_turns": int,     # §5.3 — turns of open Channel remaining (0 = shut)
#   "squadron": {...},       # RE-H (November 1, 2026; RECURRING_EVENTS_SPEC.md §6.5) — a letter's squadron at
#                            #   sea: {ships, readiness, sailed, returns, to, odds, tag, issued}; written by
#                            #   `detach_squadron`, drilled and settled by `_squadron_tick`; absent otherwise
#   "squadron_last": {...},  # the last squadron's fate {tag, sailed, returned, outcome home|caught, ships, lost,
#                            #   odds, draw, readiness, to} — the affairs read it, the module never imports the deck
# }
```

**RE-H's `escort` override (November 1, 2026):** `expedition_slip_odds(world, nation, None, 0, escort=ships × readiness / 100)` quotes a squadron that sails ALONE on the open-water arm (guard fleets skipped, blockade fleets hunt) — the third override beside `window` and `escort_extra`; every live caller passes none, and a second model of the odds stays barred. At war against Britain's 100 sail the ratio sits on the cap for any squadron of eight or fewer: 36 in 100 (36.5 rounded half to even, pinned); 62 / 64 / 71 with a window won at readiness 50 / 70 / 80; with no hunter the quote REFUSES (100 is a sale — the letter's bill form is that road). The squadron drills `READINESS_TICK` a turn at sea toward 100 and folds back at that readiness (the `lay_down_ship` fold); caught, it is lost whole.

**Effective strength** = `ships × readiness/100 × pooling`. Pooling: co-belligerent allies
and vassals whose fleets share the same mode+target add at **×0.8** each (H6). The pool is
computed at read time from diplomatic state — no pool object, nothing new serialized.

### 3.2 Authored 1805 navies (scenario `navies` block, validator-clamped)

| Nation | Ships | Readiness | Admiral (display only) | Ports weight | Dockyards (build sites) |
|--------|-------|-----------|------------------------|--------------|-------------------------|
| Britain | 100 | 100 | Nelson | — (island) | London, Wessex, Cornwall |
| France | 45 | 70 | Villeneuve | 4 | Brittany, Provence, Flanders, Bordelais |
| Spain | 30 | 65 | Gravina | 3 | Galicia (Ferrol) + Toledo (the Cádiz stand-in — v1.0.3: the map's southern carve is Morocco/Aragon/Leon/Galicia/La Mancha/Asturias/Toledo/Madrid/Balearics; Toledo is the southern seat) |
| Denmark | 18 | 80 | Bille | 2 | Copenhagen |
| Ottoman | 15 | 60 | — | 3 | Constantinople |
| Holland | 12 | 70 | Verhuell | 2 | Holland (the Texel) |
| Russia | 20 | 65 | Senyavin | 2 | Estonia |
| Portugal | 10 | 70 | — | 2 | Lisbon (province verified on the map) |
| Sweden | 10 | 70 | — | 2 | Scania |
| Naples | 5 | 60 | — | 1 | Naples |
| *ports-only rows (v1.0.3)* | 0 | — | — | Austria 1 (Trieste) · Prussia 1 · Hanover 1 · KingdomOfItaly 1 · PapalStates 1 | — (no fleet record created at ships 0; the row exists so §5.1's closure denominator is authored, not derived) |

> **The yards as authored today.** The table above is the v1.0 gate design.
> Two later passes moved yards, and each is recorded where it landed:
> - Britain **London / East Anglia / Cornwall** (NV-0, §14: East Anglia, not
>   the inland Wessex).
> - France **Brittany / Provence / Normandy / Bordelais**, Holland
>   **Friesland**, Russia **Livonia** (NUI-2, §18: Flanders, Amsterdam and
>   Estonia are drawn inland on the painted map).
> - Spain **Galicia / Cartagena** and Sweden **Stralsund** (DEF-14,
>   September 24, 2026: the same yards, renamed to where the art paints them;
>   the real Toledo is inland, and the real Scania lies across the Baltic from
>   the German coast where the province is painted). `MAP_IMPLEMENTATION_PLAN.md`
>   DEF-14 has the record.
>
> `SYSTEMS_REFERENCE.md` §57 lists every yard.

France's 70 readiness at boot **is** the Brest/Toulon rot (H2) — Britain's boot blockade
(§6) pins it there until the pressure lifts. Admirals are strings for dispatch flavor,
never objects. `ports` is the CS closure weight (§5.1) — authored precisely so the broad
`is_coastal` flag is never consumed (DEF-8 stays un-triggered). Numbers are gate-blessed
defaults (§12 Q6), in-band tunable.

**The admiral-talent ruling (v1.0.1, recorded):** British admiral quality is carried
STRUCTURALLY, not as a stat — the 100-ship mass, boot readiness 100 vs France's 70, and
the H2 asymmetry (blockade duty trains the blockader while the blockaded rots) *are* the
talent model. That is the historically honest attribution: Trafalgar's edge was sea-time
and gunnery cadence, not a hero bonus — Nelson's genius was knowing his fleet could cash
a melee the enemy's couldn't. So "Nelson" stays a display string, and the system already
produces his outcomes. If the gate wants the *name* to carry a number anyway, the recorded
option is ONE authored `admiral_quality` multiplier (Britain 1.1, France 0.95, default
1.0) applied in §4.4 fleet actions only — never coverage — gate **Q7**, default OUT.

### 3.3 Readiness (the whole H2 economy in four rules — v1.0.3 shape)

- Blockading fleet: holds 100 (sea time drills crews).
- **The blockade is untargeted (v1.0.3):** a blockade-mode fleet covers and pins EVERY
  nation its owner is at war with, judged per target by the same ratio — blockaded means
  *some at-war enemy in blockade mode has effective ≥ 1.25× yours*. This is what the RN
  actually did (Brest, Ferrol, Cadiz and the Texel watched simultaneously — the reason
  Britain carries 100 hulls), and it closes the hole the review found: a France-targeted
  blockade left Spain free to drill to 100 and walk the §5.3 math open.
- Blockaded fleet: −5/turn, floor 50. It may still sortie/fight — at that readiness.
- Otherwise: +5/turn — toward **`NAVY_DRILL_CEILING = 75` while at war with a superior
  hostile fleet** (crews drill in the roadstead; only sea room makes a 100), toward 100
  in peace or for the superior fleet itself. v1.0.3: without this ceiling, Britain
  massing the Channel against a staged descent lapsed its own blockade and let the
  Combined Fleet recover to parity — the Descent oscillated open by procedure, no gamble
  needed.
- **Green crews (v1.0.2):** newly commissioned ships join at readiness **40** and fold in
  by weighted average. At the honest drip (2/turn into 45 hulls) the dilution is gentle;
  a sustained crash program visibly drags the fleet down toward green — you can see your
  navy getting bigger and worse at once, which is Villeneuve's Spanish problem made
  mechanical.
### 3.4a Ships change hands by NO other door (v1.0.2 ruling)

Fleets are national, never provincial. Conquering a dockyard province grants the **yard**
(a build site) — never ships. An eliminated nation's fleet **disperses** (removed; no
prize-taking in v1 — seizing an intact fleet is the NV-D2 Copenhagen family, owned there).
Vassalization/alliance contributes ships only through §3.2 pooling at ×0.8. Net: the fast
road to naval weight is diplomatic (Spain, the Batavian squadron), priced at the allied
discount and the partner's own readiness — the Combined Fleet, with its historical flaws
intact.

### 3.5 The three brakes on fleet growth (v1.0.2 statement of record)

Gold is deliberately the **weakest** brake. In order of bite: **(1) TIME** — the 2/turn
rate cap means 45→90 ships is ~23 turns *minimum* regardless of treasury (anchor A1: you
cannot crash-build a navy, which is the fact Napoleon ran into); **(2) PRESSURE** — a
blockaded nation builds at 1/turn, so escaping RN pressure is a prerequisite of
out-building it, not a result; **(3) WORK-UP** — green crews (§3.3) mean new hulls arrive
at 40 readiness and only uncontested sea-time turns them into a navy. Cost (**400g** + 1
admin AP per ship — the §13.2 measured re-bless; the full-rate drip is ~38% of France's
boot net) makes the program a real budget rivalry with recruitment without ever becoming
the wall.

### 3.4 What this deliberately does NOT read

The registry `is_coastal` flag (image-derived, over-true — Savoy and Anjou are flagged
coastal today). DEF-8's full re-derivation is **not** triggered: coverage keys off the 18
hand-authored `sea_links`, closure keys off authored `ports`, building keys off authored
`dockyards`. The one pre-existing consumer (Britain's `naval_income` coastal count,
saturating at 3) is absorbed by §5.1 and its read retired.

---

## §4. The four consequences

### 4.1 The crossing gate — kills "the Channel walks both ways"

Moving an army across a `sea_links` pair is free **unless a hostile fleet covers it**.
Coverage (derived at read time, ~10 fleets, GR8-trivial):

- A **guard** fleet covers every sea link touching its own nation's provinces.
- A **blockade** fleet covers every sea link touching the provinces of ANY nation its
  owner is at war with (v1.0.3 — untargeted, the simultaneous watch).

One predicate — `naval.crossing_check(world, mover_nation, from, to)` — consulted at BOTH
movement seams (player executor validation + enemy-AI movement gates, the AI-3c pattern):

| Mover's effective ÷ best hostile coverage | Result |
|---|---|
| No hostile coverage | **free** (unchanged behavior — the Danish straits, Naples–Sicily, the Baltic at peace all keep working) |
| ≥ 1.25× | **passes** (Britain's descents at boot: 100 vs France's ~31.5 effective — H7 preserved) |
| < 1.25× (or ≥ 0.9× only during a §5.3 window) | **refused, honestly**: the message names both numbers and the two real answers (build/pool a fleet, or the expedition gamble). No dice on ordinary MOVE — a player never loses 40,000 men to a movement order |

Boot truths this single table produces: Spain can no longer walk to London (**the headline
regression test**); France cannot walk to London; Britain can still land in Flanders;
nothing changes on any uncontested link; the legacy world (no fleets) changes nowhere.

### 4.2 Blockade — the economic siege

A nation is UNDER BLOCKADE when an at-war enemy in blockade mode has effective ≥ 1.25×
its own (per-target test, untargeted posture — §3.3). Effects, all ledger-legible:

- Trade income (`TRADE_INCOME` pairs) **×0.5** for the blockaded nation — applied at the
  `calculate_trade_income` chokepoint, shown as a signed **"Blockade"** Net component
  threaded the full EC-U2 ledger recipe (dispatch, ledger.py, strategic_ledger.gd,
  `NET_GOLD_COMPONENTS`).
- **Island clause (H5):** war-weariness +2/turn applies only to a blockaded nation whose
  `navies` entry authors `island: true` (Britain). Continental economies were
  import-resilient — that asymmetry is *why* the Continental System existed, and it keeps
  France's boot WE untouched.
- Britain's abstracted `naval_income` (absorbed into the navies block as authored
  `trade_dominance: 300`) scales by CS closure (§5.1) and suspends entirely while Britain
  is blockaded.

### 4.3 The expedition — the H4 verb

`naval_expedition(marshal, target_region, troops ≤ 15,000)` — a deliberate, priced gamble
from a friendly dockyard province to a coastal province with **no walkable route** (Ireland)
or across a covered link. Resolves the same turn (no in-flight limbo state):

- **Slip odds quoted before confirmation** (shown = applied): scale down with expedition
  size and hostile coverage-vs-escort ratio, up during a window (+25pp). Anchored, not
  formula-blessed: Bantry-scale Ireland run ≈ 55–65% at boot; a 15,000-man Channel run with
  no window ≈ ≤15% (anchor A3; exact curve fixed at NV-2 with the measured table in the
  landing record — the IGR-E discipline).
- **Success:** the marshal + corps land. Everything downstream is the existing land game —
  combat, capture-choice, EC-W1 Contributions against Britain's Irish income, supply
  attrition (Ireland has no depot: Humbert's fate is in the machine for free), glory,
  jealousy, the diorama.
- **Failure:** turned back (small attrition, readiness −10) or intercepted at sea on a
  decisive coverage ratio — corps loses 30%, and the fleet fights §4.4.
- Return trip is the same verb from the beachhead, same odds shape (stranding is real).

### 4.4 The fleet action — Trafalgar in one resolver

**Triggers, enumerated (v1.0.1 — the complete list):** a fleet action fires in exactly
two situations, both "you gambled and lost the roll" — **(1)** an expedition fails its
slip check and is intercepted (§4.3); **(2)** a Grand Diversion fails and is caught
coming home (§5.3). It is never orderable, never ambient, and the AI never initiates one
in v1 — a campaign sees a handful at most, each one a named event. (A deliberate "sortie
/ offer battle" verb is the recorded gate option **Q7**, default OUT: historically the RN
sought battle and France's whole problem was declining it — the collision model carries
that truth.)

When those collide: `naval.resolve_fleet_action`
compares effective strengths (readiness already inside). Ship losses by ratio
(lanchester-lite): loser 20% + 15%×min(r−1, 1), winner 8%/max(r, 1), seeded jitter ±10%.
Ratio ≥ 1.5 → **decisive**: loser an extra −20%, the **"trafalgar"** dispatch beat fires
(named battle line, both admirals), loser war-weariness +8. No land-combat code is touched
— M1–M7 byte-identical **by construction**.

---

## §5. The three arcs (the "fun" clause)

### 5.1 Arc 1 — The Strangulation (CS 2.0)

**RULED November 17, 2026 (row BA, session BA-6, under the user's "make decisions yourself"):** BRIT-1 (a strangled Britain cannot write without contact for fifteen turns) — HOMED: row OC, slice OC-3 (the Strangulation's letter); the arc's whole design is Britain suing without invasion, and Amiens (1802) was signed by a Britain no French corps had touched, so a closed-port Britain past exhaustion 80 may write for an armistice with no contact, on the benchmark's NAV1 arm; its pin is a strict xfail in `tests/test_oc_the_rulings_to_build.py` — `docs/audits/OPEN_CALLS_RULED_2026_11_17.md` §5.

**BUILT November 18, 2026 (row OC, OC-3):** `ai_diplomacy.a_strangled_britain_writes_without_contact` — `strangled_without_contact`: the trade power (`trade_dominance_nation`) whose ports the System closes at its first tier (`CS_WE_TIERS`, 0.40) and whose exhaustion is past her break-ranks line (80) reads P2's ordinary stalemate window, not the fifteen-turn no-contact one; Talleyrand reads her letter as the System's work. The arm it was found on is the shut-out arm (`SHUT-H`, the contactless seed — naval C4's historical row), not NAV1, whose scripted hunt meets a British corps the same turn her exhaustion passes 80 (both read per seed in `tools/_oc_sea_2026_11_18.json`); history: Britain opened talks uninvaded in 1796, 1797 and 1801, never after a lost land battle, and closure alone never brought her to the table (1808, 1810–12) — `SYSTEMS_REFERENCE.md` §226.

Today's Continental System is a 200g pinch (`apply_continental_system`: −75g/member trade
cap). It becomes the H5 siege while keeping every existing seam:

- **Closure** = Σ authored `ports` of (France + vassals auto-joined + CS members + allies
  at war with Britain) ÷ Σ all continental `ports`. Existing membership machinery untouched
  (settlement clause writes members; puppet/satellite auto-join; autonomous drop-out; the
  coalition decay bonus stays). **The boot fact (v1.0.3, computed from the §3.2 authored
  weights):** France 4 + Holland 2 + KingdomOfItaly 1 + at-war-with-Britain Spain 3 = 10
  of 26 continental ports ≈ **38% — one diplomatic move short of the first WE tier**. The
  System opens as an achievable early goal, not a distant abstraction.
- Britain's `trade_dominance` income scales **×(1 − closure)**, floor ×0.4 (smugglers and
  licences — the system leaked, historically and here).
- Britain war-weariness: closure ≥40% → +1/turn, ≥60% → +2, ≥80% → +3 — feeding the
  existing WE → `effective_peace_threshold` → sue-for-peace machinery. **This is the new
  win path: Britain can be brought to the table without a single soldier crossing water**
  (anchor A2). It compounds for free (v1.0.3): Britain already boots at WE 60
  (`world_state.py:1354`), and the EC-W2 war-effort skim is treasury × WE — so every
  closure tier also deepens Britain's own gold bleed through machinery that already
  ships.
- Ledger line: "The Continental System — 62% of the Continent's ports closed; Britain's
  war-weariness rising +2/turn." Neutral coercion (Portugal, the Peninsula trap) is
  **NV-D1, deferred with an owner** (§10).

### 5.2 Arc 2 — Free Ireland (the DEF-5 rider, contract already standing)

The owner row's completion definition is honored verbatim: *invade → clause → created
client with active `erin_free` deck*, GR5, `test_naval_free_ireland.py`.

1. **Invade:** §4.3 expedition into Ulster or Munster (both British at boot; Ireland's only
   map connection is Ulster↔Highlands, INSIDE Britain — which is why this was structurally
   impossible pre-naval and why the rider lives here).
2. **Clause:** holding both Irish provinces at war with Britain flips the availability gate
   on a `create_client` settlement clause for the authored formable **Ireland** — the NA-6c
   §11.4 machinery, zero new creation code. The Formables button lists Ireland with honest
   gate terms from day one ("Hold Ulster (held) · Hold Munster (not held) · At war with
   Britain (yes)").
3. **Created client:** carve pricing, CARVE_LOYALTY/patron seams, the Proclamation popup,
   campaign-log — all inherited. Authored: template `Ireland {regions: [Ulster, Munster]}`,
   deck `erin_free` (guard_neutrality Ulster+Munster, per the owner row), and the NA-6d
   per-formation `grudge_label: "The Irish Question"` — Britain's grudge machinery already
   knows what to do with it.
4. **GR5 pin:** the eligibility predicate is nation-neutral — the test proves an AI
   France-equivalent could run the same path (predicate-reachable, the AI-3r honest-zero
   discipline; no ambient AI expeditions in v1).

Free wins already in the machine: the liberator earns conquest glory (ladder/jealousy), his
corps starves without a depot unless supplied, estates on Irish soil hit the capture-choice
pipeline, and Britain's Irish income bleeds through EC-W1 while he stands there.

### 5.3 Arc 3 — The Descent on England (the campaign-defining gamble)

The full H3 chain, every step visible to both sides:

1. **The camp:** ≥40,000 men standing in an authored Channel-port province (Flanders,
   Artois, Normandy, Brittany) sets `camp_turns` ticking. At 2, the descent is *staged* —
   and Britain has seen it coming since turn one (**"boulogne_camp"** beat, Britain-side).
2. **Britain reacts (derived, §6):** posture flips blockade→guard, massing the Channel.
   Consequence the player can exploit: the blockade of Brest/Toulon LAPSES — French and
   allied readiness starts climbing, but only to the war drill ceiling of 75 (§3.3); the
   two-front tension is automatic, no scripting, and waiting alone can never open the
   Strait (v1.0.3 — the oscillation hole is closed).
3. **The window** — any one of: **(a) The Grand Diversion** (`naval_diversion`; **SR-5c,
   Sept 28, 2026: again 4 turns after the last throw, at the fleet's readiness less 25** — was once per
   war at a flat 45%, `SYSTEMS_REFERENCE.md` §78): the fleet sails to draw the RN west — seeded (45% at readiness 70): success halves Britain's Channel
   coverage for 2 turns (`window_turns`, shown in the Admiralty block: "The Strait lies
   open — 2 turns"); failure = intercepted returning = §4.4 at bad readiness = **Trafalgar,
   as it happened**. **(b)** Win a fleet action outright. **(c)** Pooled parity (H6).
4. **The crossing:** during a window the §4.1 MOVE floor drops to **0.9×**. The math,
   worked at the v1.0.3 drill ceiling (fleets recovered to 75 while Britain guards):
   France 45×0.75 = 33.75; + Spain (30×0.75×0.8 = 18.0) + Batavia (12×0.75×0.8 = 7.2) ≈
   **59 effective** vs Britain's 100 — hopeless (0.59); vs **50 during a diversion
   window** → ratio **1.18** → the Strait opens at the 0.9× floor. Without Spain the
   pool is 41 → 0.82 — **shut. The Combined Fleet with a successful diversion opens the
   Strait, and nothing less does.** (The pre-rot boot-rush variant — readiness ~70/65/70
   before the blockade bites → ≈54 vs 50 = 1.08 — is also live behind the diversion's
   45%, telegraphed two turns by the camp: accepted as the H3 truth, since this is
   precisely what Napoleon believed possible in the summer of 1805; measured at NV-3.)
   The mechanics *re-derive the actual 1805 plan*, including why it needed Spain and why
   Trafalgar ended it.
5. **The landing:** London, its 25k tier garrison, and everything after is the existing
   land game (the DEF-6 pins flip consciously at NV-3, recorded).

Failure at any rung is a story, not a whiff: a lost diversion is a named Trafalgar beat
with war-weariness and a gutted fleet; history's actual outcome is one of the reachable
endings.

---

## §6. Enemy AI (GR5, derived, no new decision phase)

One cheap per-turn posture derivation in `naval.py` (iterates the ~10-entry fleets dict —
GR8-trivial), same executor verbs as the player:

- **Britain:** at war → `blockade` (untargeted, v1.0.3 — the simultaneous watch pins
  every enemy fleet); a staged descent camp or live window → `guard` (the §5.3.2
  feedback). Peace → `guard`.
- **Everyone else:** `guard` home waters. Fleet-holding minors never bankrupt on upkeep
  because peacetime upkeep is zero (§7 N3).
- **AI build rung:** at war + treasury > 2× cost + a live naval want (blockaded, or its
  blockade outmatched) → `build_fleet` through the same priced verb (the P1.75 idiom).
- **No ambient AI expeditions/diversions in v1** — predicate-reachable, pinned honest
  (AI-3r §8.2 discipline), owner for ambition = NV-D8.

---

## §7. Numbers (gate-blessed defaults — §12 Q6; all in-band tunable)

| # | Constant | Default | Note |
|---|----------|---------|------|
| N1 | Authored navies | §3.2 table | Tier-1 content, fixed per seed (D7: no band, no variance) |
| N2 | `SHIP_COST` / `SHIP_BUILD_RATE` / `NEW_SHIP_READINESS` | **400g** + 1 admin AP / 2 per turn (1 if every dockyard blockaded) / joins at 40 | §13.2 measured re-bless (a ship out-prices a fortification, never undercuts a depot); 45 ships to RN parity ≈ 18,000g + 23 turns → anchor A1; the §3.5 three brakes |
| N3 | `SHIP_UPKEEP_WAR` | 2g/ship/turn **at war only** | "Laid up in ordinary" at peace; France boot +90g/turn, Britain +200 (offset by trade_dominance); signed "Admiralty" Net component |
| N4 | `BLOCKADE_RATIO` | 1.25× effective, judged per at-war target (untargeted posture, v1.0.3) | Same threshold as the crossing pass — one number to learn |
| N5 | Blockade effects | trade ×0.5 · island WE +2/turn · trade_dominance ×(1−closure), floor ×0.4 | §4.2/§5.1 |
| N6 | Readiness tick | ±5/turn, floor 50; recovery caps at `NAVY_DRILL_CEILING=75` while at war with a superior hostile fleet, 100 otherwise (v1.0.3) | §3.3 |
| N7 | `POOL_ALLIED` | 0.8 | H6 |
| N8 | Expedition | max 15,000 men · Ireland boot slip 55–65% · corps loss 30% on interception | anchors A3/A4; curve fixed at NV-2, measured table published |
| N9 | Diversion / window | 45% · 2 turns · MOVE floor 1.25×→0.9× · expedition +25pp | §5.3 |
| N10 | Fleet action | loser 20%+15%×min(r−1,1) · winner 8%/max(r,1) · decisive ≥1.5× → extra −20%, WE +8 | §4.4 |
| N11 | CS closure WE tiers | ≥40% +1 / ≥60% +2 / ≥80% +3 per turn | §5.1 |

**Falsifiable anchors** (the E1 discipline — measured at build, re-blessed consciously):

- **A1:** France cannot reach RN effective parity by building alone before turn ~25 at
  sustained spend.
- **A2 (re-anchored October 4, 2026 — SF-NAV-1-D1, gate record `SCORE_FINISH_SPEC.md` §6.6;
  CONFIRMED and re-anchored again October 5, 2026 under the user's delegation, §6.7):** SHUT OUT — the
  System at ≥ `cs_shutout_pct` of the Continent's ports with no British corps on the Continent —
  holds for 8 consecutive turns (a sitting's length) on a played road, on at least one benchmark
  seed, and the record names what breaks it on the others (the Tilsit road holds 17 turns on
  historical; on austerlitz British corps stay ashore, on marengo the next coalition draws a
  signatory back to war). ~~on at least 2 of 3 benchmark seeds~~ (October 4's wording, met on 1 of 3).
  Britain sues from her own war; the System is the squeeze that keeps her at the table, not the
  cause. ~~≥80% closure + blockade brings Britain to sue within 12–18 turns absent a continental
  war revival.~~ The 80% figure is retired as unreachable in play (21 of 26 ports — every coast in
  Europe but five; played peaks 13–14). Measured at the row-17 build (§21).
- **A3:** boot Ireland expedition (12k, unescorted) lands 55–65% of seeds; boot Channel
  crossing without a window: refused (not a roll).
- **A4 (restated v1.0.3):** the §5.3.4 worked example holds on the shipped scenario AT
  THE DRILL CEILING: Combined-Fleet pool + successful diversion ≥ 0.9× (measured shape:
  59 vs 50 = 1.18) — and no proper subset of it is (no-Spain 41 → 0.82, shut). The
  pre-rot boot-rush at ~1.08 is live-by-design behind the 45% diversion, camp-telegraphed.
- **A5 (the headline):** `test_naval_channel_gate` — a hostile army can NEVER walk
  London↔Flanders below ratio; **Spain besieging London turn 5 becomes structurally
  impossible** while Britain's own boot descents still pass.
- **Boot deltas** (conscious, MEASURED — §13.2): France −175 trade (350 × 0.5 under the
  boot blockade) − 90 ship upkeep ≈ **−265/turn ≈ 12.6% of the measured +2,107 net** —
  re-blessed at NV-1 with the E1-family discipline; `BASELINE_SERIES` re-records ONCE,
  attributed (the IGR-X4 discipline); M1–M7 byte-identical throughout (no navies in
  harness worlds).

---

## §8. Serialization & modding

- `world.fleets` — ONE new field: to_dict/from_dict (absent → `{}`),
  `SAVE_FORMAT_REFERENCE.md` row, `test_serialization_enforcement.py`.
- Scenario `navies` block + `Ireland` formable + `erin_free` deck: `modding/validator.py`
  schema (ships 0–150, readiness 40–100, ports ≥0, dockyards must be owned provinces,
  island bool) + `MODDING_FORMAT.md` rows.
- No new dialogue types, no popup-queue slots, no campaign-log renumbering beyond appended
  types (`trafalgar` · `blockade_begins`/`blockade_broken` · `expedition_landed`/
  `expedition_intercepted` · `boulogne_camp` · `strait_open`/`strait_shut` (v1.0.1) ·
  `cs_tier_shift` (v1.0.4) — pins flip consciously at each slice).

## §9. Surfaces — the legibility contract (the "usability" clause — all existing patterns)

**The contract table (v1.0.4): every naval state has ONE named answer to "where do I see
it?", every figure shown is the figure applied, and every surface is an existing pattern.**

| Naval state | Where the player sees it |
|---|---|
| **Can this army cross this link?** | **The map**: the drawn dashed sea-link routes tint by live verdict — normal = open/uncontested · crimson + anchor glyph = shut to your movement · gold = window open — so the answer is visible where the move is being considered · the Admiralty **Crossings verdict line** (ratio quoted) · and if a move is ordered anyway, the refusal names both numbers |
| **Is a nation under blockade — and where?** | **The map**: a blockade glyph on the blockaded nation's dockyard provinces (the watchtower-glyph idiom) · the Admiralty **Blockade board** — one row per blockaded nation, blockader named, effects quoted ("France — trade halved (−175/turn); the fleet pinned in port") · the region panel info block on any of its coastal provinces · the war-room belligerent line |
| **What is MY blockade doing to them?** | The Blockade board's own-squadron rows ("Our squadrons close Britain's ports — their trade halved, weariness +2/turn") · the enemy's weariness row in the war-detail popup (the AI-4c labelled row, already rendered) |
| **What is being blockaded costing ME?** | The signed **"Blockade"** Net component in the strategic ledger and the dispatch treasury delta — the EC-U2 recipe, same family as Contributions/War Effort |
| **The Continental System** | Admiralty closure % · the ledger CS line naming the live tier ("62% of the Continent's ports closed — Britain's weariness +2/turn") · the `cs_tier_shift` beat when a tier is crossed |
| **The window / the camp** | `strait_open`/`strait_shut` beats · the WINDOW verdict row with its countdown · the gold map tint; the camp: the French side reads the counter in the Admiralty, Britain's side gets the `boulogne_camp` beat |
| **Expedition / descent availability** | Honest gate terms IN ORDER in the Admiralty (the §11.6 idiom) · odds quoted on the confirm (shown = applied) |
| **AI symmetry** | The same predicate gates AI movement silently; a notable AI turn-back at a strait renders as an ordinary campaign-log line, never a popup |

- **Strategic Ledger — "THE ADMIRALTY" block:** own fleet (ships/readiness/posture/
  admiral), the **Blockade board** (both directions, per the contract table), CS closure
  %, expedition/descent availability as honest gate terms IN ORDER (the §11.6 idiom).
- **The Crossings verdict line (v1.0.1):** the Admiralty block lists every sea link
  touching the player's provinces or armies with a live verdict quoting the SAME ratio
  the §4.1 predicate reads (shown = applied): "OPEN — uncovered" / "OPEN — ours 1.3×
  theirs" / "SHUT — the Royal Navy at 3.2× (blockade)" / "WINDOW — open 2 more turns".
  When a verdict FLIPS, the **`strait_open` / `strait_shut` dispatch beats** fire
  (state-change only, never per-turn repetition; beat-exempt from the narration cap like
  the others). The player never has to *derive* crossability from fleet arithmetic — the
  game announces the moment the Channel opens, which is the §5.3 window's whole drama.
- **Verbs** (4, through the shared executor + the full 12-step new-action checklist +
  corpus rows): `build_fleet` · `set_fleet_posture` · `naval_expedition` ·
  `naval_diversion`. Typed grammar: "build ships", "blockade Britain", "guard home
  waters", "land Soult in Munster with 12,000 men", "order the diversion".
- **Region panel:** "Lay down ships (400g)" chip on owned dockyard provinces (the price
  quoted from the live constant, never hardcoded — the honest-chip idiom); the info block
  on any coastal province of a blockaded nation states the blockade and its effect
  (fog-clean — Q4 public data).
- **Dispatch beats** (existing transport, NARRATION_EXEMPT additions): blockade begins/
  broken · expedition sailed/landed/intercepted · trafalgar · boulogne_camp ·
  strait_open/strait_shut · cs_tier_shift — all state-change-only, never per-turn.
- **War room:** one naval line per belligerent with a fleet. **Fog ruling (recorded):**
  fleet counts and postures are PUBLIC (period newspapers printed orders of battle; the
  §3.6 "no fog on dispositions" precedent). The only uncertainty is outcome timing —
  seeded, like everything else.
- **Godot cost:** ledger block + one chip + beat lines + the two map render arms
  (sea-link verdict tint + port blockade glyph) on the EXISTING map layers — the data
  rides the map summary payload the client already consumes. No new scenes. XR-1 boot
  rule applies to any touched `.gd`.

## §10. Deferred, with owners (GR9 — none of these are promises in v1 copy)

**The standing rule (v1.0.4, audited — §13.6):** no row below appears in v1 player-facing
copy — no disabled affordances, no "coming soon" strings, no dead references; refusal and
advisory text names present-tense facts only. Every row carries an owner, a landing, and
a falsifiable test.

| Row | What | Owner / landing | Test on landing |
|-----|------|-----------------|-----------------|
| NV-D1 | CS neutral coercion — the Portugal ultimatum, the Peninsula trap | NA follow-on gate (rides the NA-5 ultimatum machinery), post-NV-V | `test_cs_coercion.py` |
| NV-D2 | Copenhagen 1807 — Britain's pre-emptive fleet seizure of a neutral | Same NA follow-on gate (it is an agenda behavior, not a naval one) | seizure event pins |
| ~~NV-D3~~ | ~~Privateers / commerce-raid posture~~ | **STRUCK September 28, 2026 by the user's ruling** ("we can strike privateer", SR-5b). No player-facing surface ever promised it. Re-open only on a played campaign where the blockade layer measures thin — the SR-5b arms did not (Britain sued on turn 8 on six of six). | none — the row is closed |
| ~~NV-D4~~ | ~~Naval battle presentation (diorama-class)~~ | **✅ CLOSED — re-opened and BUILT at the August 2, 2026 user gate ("a battle screen like for battles?"); landing record §15.5** | `test_naval_diorama.py` (22) + `docs/audits/NV7_NAVAL_DIORAMA_TRAFALGAR_2026_08_02.png` |
| NV-D5 | Colonies / Egypt / the wider world — no colonial **mechanic** in v1 (no overseas pool for France, `test_france_authors_no_overseas_pool`; no colonial map; no colonial trade term). **Amended October 30, 2026 by the user's ruling of `RECURRING_EVENTS_SPEC.md` §0b P5:** colonial **strings** may ship on four surfaces only — the affairs' authored copy (§6.5 the Haiti letter), the Net line (`economy_executor.py:1236`), the ledger's "Overseas trade" row and the Admiralty's squadron line (its destination read from the fleet record, frozen at the sailing; `naval.py` never imports the deck) | Post-EA expansion table (ROADMAP) — its own future gate defines scope + completion for any colonial mechanic; the strings' allow-list is this row's | **the copy-scan pin named at NV-0 was never written** (found October 30, 2026 — `AFFAIRS_DESIGN_PASS_2026_10_30.md` §A.5); **WRITTEN November 1, 2026 at RE-H** (`RECURRING_EVENTS_SPEC.md` §16b, §22.1) as an allow-list, `tests/test_nv_d5_colonial_copy.py` (each allowed row must stay live): a colonial string on any surface outside the four fails |
| NV-D6 | DEF-8 full `is_coastal` re-derivation | Stays at DEF-8, **not triggered** (§3.4 — v1 reads authored data only) | DEF-8's own row |
| NV-D7 | Weather/season on expeditions (Bantry's gale) | NV-V verdict decides if the odds curve needs it | curve re-bless |
| NV-D8 | Ambient AI expeditions/diversions (an AI France invading Ireland unprompted) | The first post-naval AI review (AI-V cadence) | predicate → ambient pins |
| ~~NV-D9~~ | ~~A buildable "Naval Yard" structure~~ | **BUILT September 28, 2026 in SR-5b** (the user's ruling, "Build them in SR-5b"): 1,200g, 4 turns, one admin action, at most 2 per court, a coastal city with a mooring, a court with an admiralty — a SITE, never a rate, never a port. Record §19. | `tests/test_sr5b_the_second_road_at_sea.py` TestTheNavalYard + TestTheAIRaisesAYard |

## §11. Build slices (each lands whole, suite-green, with its record)

- **NV-0 — The Admiralty (substrate):** `navies` authoring + validator + `world.fleets`
  boot + serialization + upkeep/ledger component + `build_fleet` + `set_fleet_posture` +
  readiness tick + boot postures (Britain blockades — untargeted, §3.3) + N1 legacy/dormancy pins +
  corpus rows + the Admiralty ledger block. `test_naval_substrate.py`. BASELINE_SERIES
  conscious re-record lands HERE, once.
- **NV-1 — The Blockade War:** coverage/blockade predicate + trade/trade_dominance/WE
  coupling + CS 2.0 closure + beats + Britain sue-path measured (anchor A2) + boot-delta
  record. `test_naval_blockade_cs.py`.
- **NV-2 — Crossings & Free Ireland:** the §4.1 gate at BOTH movement seams + A5 headline
  pin + `naval_expedition` + fleet action resolver + measured odds table + Ireland
  formable/deck/grudge_label + Formables row + Proclamation reachability +
  **`test_naval_free_ireland.py`** (creation + deck activation + once-only, per the DEF-5
  row) + `test_naval_channel_gate.py`.
- **NV-3 — The Descent:** camp + Britain's derived reaction + diversion/window + the A4
  worked-example pin + England landing end-to-end + the trafalgar beat + DEF-6 pin flips.
  `test_naval_descent.py`.
- **NV-V — The Reckoning:** live playthrough of all three arcs, anchors A1–A5 measured in
  the played world, naval pillar scored, NV-D7/NV-D8 verdicts written. Closes DEF-5,
  DEF-6's "demoted to a naval-gated edge" arm, and the MAP plan rows.

## §12. THE GATE (user decisions — recommended defaults marked)

- **Q1 — Model granularity.** (a) **One national fleet record + posture [RECOMMENDED —
  the "it can be abstracted" directive made structural]** · (b) 2–3 stationed squadrons
  per nation · (c) fleet pieces on the map. (b)/(c) buy simulation nobody asked for and
  cost the lean budget.
- **Q2 — v1 scope.** (a) **All three arcs, England as the final slice NV-3 [RECOMMENDED]**
  · (b) Strangulation + Ireland only, Descent to v1.1. Note: NV-3 may slip without
  orphaning anything — NV-0..2 already close DEF-5's contract and the believability
  defect; if it slips, its §10-style owner row is written at that moment.
- **Q3 — CS neutrals.** (a) **Vassals/allies/clause members only; neutral coercion stays
  NV-D1 [RECOMMENDED]** · (b) full coercion arc in v1 (drags NA-5 machinery into scope).
- **Q4 — Fleet fog.** (a) **Public counts/postures [RECOMMENDED — §9 ruling]** · (b)
  fogged behind port intel (adds intel plumbing for information the era's newspapers
  printed).
- **Q5 — EA scope.** ROADMAP currently lists naval as post-EA; the played-world defect
  says otherwise. (a) **Promote naval v1 into EA scope, amending ROADMAP [RECOMMENDED]**
  · (b) keep post-EA and accept the Channel absurdity through EA.
- **Q6 — The numbers.** Bless N1–N11 + anchors A1–A5 as defaults (in-band tunable;
  structural changes escalate) [RECOMMENDED].
- **Q7 — Texture options (v1.0.1), both DEFAULT OUT [RECOMMENDED: neither in v1].**
  (a) `admiral_quality` one-number multiplier in fleet actions (§3.2 ruling — the
  structural model already carries British talent); (b) a deliberate "sortie / offer
  battle" verb (§4.4 — the collision model carries the RN-seeks/France-declines truth).
  Re-open either at NV-V only if the played battles measure flat.

---

## §13. Feasibility & cost review (v1.0.3 — code-grounded, docs-only; August 2, 2026)

User-directed pre-gate pass: *"evaluate cost; see if shipyards are even a building; fully
review the spec for feasibility."* Every number below was measured on master (world booted
via `WorldState.from_scenario` on the shipped `europe_1805.json`, historical seed).

### 13.1 Measured boot economy (what costs are priced against)

**France:** income 3,400 + trade 350 + admin 50 + vassal tribute 937 ≈ 4,737 gross;
upkeep 2,630 (incl. the Grande-Armée surcharge 882) → **net +2,107/turn**, treasury 800.
**Britain:** 11 provinces at 1,500 income + trade 350 + the 300 naval read ≈ 2,150 gross,
treasury 2,000 — and **war_exhaustion already boots at 60** (`world_state.py:1354`), so
the §5.1 closure tiers push an already-weary belligerent, not a fresh one.

### 13.2 The cost re-bless (150 → 400g)

At 150g a ship-of-the-line undercut a supply depot (300g) and cost less than half a
fortification (400g) — wrong against history and against the game's own price ladder
(buildings 250–400g · war-priced recruits · marshal commissions 3,500–6,000g). Re-blessed
**`SHIP_COST` = 400g** (the fortification price, top of the building band): the full-rate
drip is 800g/turn ≈ **38% of France's measured net** — a genuine budget rivalry with
recruitment — and the 45-ship parity program ≈ 18,000g + 23 turns. Time remains the
binding brake (§3.5); the gold brake now at least engages. Upkeep stands at 2g/ship at
war (France 90, Britain 200 — Britain's fully offset by the absorbed `trade_dominance`
300). **Boot delta, concrete:** the boot blockade costs France −175 trade (measured 350 ×
0.5) − 90 upkeep ≈ **−265/turn ≈ 12.6% of net** — conscious, in-band, re-blessed at NV-1.

### 13.3 Shipyards are NOT a building today — the ruling of record

Verified: `BUILDING_TYPES` (`economy_executor.py`) is supply_depot 300g/2t · fortification
400g/3t · training_ground 250g/2t · watchtower 250g/2t — **no naval structure exists**,
and buildings are REGION-SLOTTED with per-region construction timers while `build_fleet`
is a NATIONAL order. The ruling: dockyards stay **authored scenario data**
(`navies.dockyards`), deliberately OUTSIDE the building family — a buyable yard would
sell the §3.5 time wall, because the build rate is national, not per-yard. The
region-panel chip on a dockyard province is a convenience entry to the national order and
consumes no building slot. **NV-D9** (§10) owns the only sanctioned future: a buildable
Naval Yard that unlocks a SITE, never rate.

> **Amended September 28, 2026 (SR-5b, §19).** NV-D9 is BUILT: a court with an admiralty may raise a
> yard as an ordinary WORK (a slot, the tier upkeep, razed by a plunder, damaged by a secure, restored
> by `repair`). The ruling's reason stands intact — the keel rate stays national, so a second yard buys
> a site and never a faster navy; the authored `navies.dockyards` stay what they were.

### 13.4 Seam verification (every load-bearing claim → the code that carries it)

| Claim | Seam, verified on master | Verdict |
|---|---|---|
| §4.1 crossing gate | `movement_executor.py` adjacency validation (the `adjacent_regions` membership checks, e.g. :948 "it is not adjacent") + the strategic first-step gates (the CR-5 `_inferred_first_step_gate` precedent) + enemy-AI movement scoring | FITS — one predicate at named seams |
| §4.2 trade ×0.5 | `diplomacy.calculate_trade_income` (:9158) is the single chokepoint (ledger, dispatch, income phase all call it) | FITS |
| naval_income absorption | `world_state.py:4400` (income) + `diplomacy.py:3128` (power score) — both sites found; both retire onto authored `trade_dominance` | FITS |
| WE coupling | `world.war_exhaustion: Dict[str,int]` 0–200 (`world_state.py:1016`) + the EC-W2 treasury skim + `effective_peace_threshold` (`ai_diplomacy.py:500`) | FITS — and compounds free: closure raises Britain's WE, WE scales Britain's war-effort gold bleed |
| "Admiralty"/"Blockade" ledger rows | the SC-33 `NET_GOLD_COMPONENTS` guard + the `ledger.py` economy dict (war_effort/contributions siblings measured live this pass) | FITS — two more family members |
| §5.2 Ireland | `formations.py` catalogue (`formable_nations` serialized on the world; template = provinces + display_name + optional flag/aggrieved, class-blind identity normalization) + the `create_client` clause | FITS — Ireland is one authored row |
| Dispatch beats | `queue_dispatch_event(world, type, payload, "always")` — verified live inside `apply_continental_system` | FITS |
| `world.fleets` name | zero collisions in `backend/` (measured) | CLEAN |
| Expedition marshal placement | precedent: captured marshals are relocated cross-map by executor code today | FITS |
| Geography | Portugal's `Lisbon` province exists; Spain's southern carve has no Andalusia → Toledo named the Cádiz stand-in (§3.2) | CORRECTED IN PLACE |

### 13.5 The two structural corrections the arithmetic forced

1. **The untargeted blockade** (§3.1/§3.3/§4.1/§6): with a France-targeted blockade,
   Spain and the Batavian squadron drilled to 100 unmolested and the pooled §5.3 math
   opened the Channel with no gamble at all — anchor A4 was FALSE as first written.
   Untargeted matches what the RN actually did (Brest, Ferrol, Cadiz, the Texel — watched
   simultaneously; the reason Britain carries 100 hulls) and makes the record SMALLER
   (the target field is deleted).
2. **The war drill ceiling** (`NAVY_DRILL_CEILING = 75`, §3.3): unbounded +5/turn
   recovery meant Britain's own defensive reaction (guard on a staged camp) un-pinned
   every enemy fleet toward 100 — stage a camp, wait, and the Strait opened by procedure.
   With the ceiling the §5.3.4 math holds at steady state (pool 59 vs windowed 50 = 1.18
   ≥ 0.9; the no-Spain subset 41 → 0.82, shut), and the pre-rot boot-rush (~1.08) stays
   live strictly behind the diversion's 45% — recorded as the H3 truth, measured at NV-3.

**Verdict: FEASIBLE as specced.** No claim in §3–§9 requires machinery that does not
exist; every coupling lands on a verified seam; the two holes the review found are closed
above; costs are now priced against measured income rather than assumption. The remaining
unknowns are tuning (the expedition odds curve, the CS pace), and both are owned by their
slices' measured-table discipline.

### 13.6 The GR9 + legibility assurance pass (v1.0.4 — user-directed)

**Deferral audit — CLEAN.** Every deferral-family phrase in the body ("v1", "deferred",
"stays", "owned", "may slip") was swept: each resolves to an owned §10 row or an explicit
§12 gate option (Q2's slip clause writes its owner row at decision time; Q7's texture
options re-open only at NV-V). All nine §10 rows now carry owner + landing + a
falsifiable test — NV-D5, the one bare row, gained the copy-scan pin (named here, never written — found October 30, 2026 and re-homed to RE-H as an allow-list; see the row). The standing rule
is stated in the §10 preamble: **nothing deferred appears in v1 player-facing copy** — no
disabled affordances, no "coming soon" strings; refusals name present-tense facts (a
crossing is refused because "the Royal Navy commands the Strait — 100 sail against 31",
never because a feature is missing).

**Legibility audit — one gap found and closed.** The §9 surfaces were ledger-complete but
MAP-silent: the player weighs movement on the war table, and the spec's only crossing
answers lived in the Admiralty text block and the refusal message. Closed by the two map
render arms (sea-link verdict tint + port blockade glyph, riding the existing map summary
payload) and the Admiralty **Blockade board** (who blockades whom, effects quoted in both
directions). The §9 contract table is now the normative answer to "where do I see it" for
every naval state; §8's appended campaign-log type list was reconciled with the beats §9
actually names (`strait_open`/`strait_shut`, `cs_tier_shift` added).

---

## §14. THE BUILD — landing record (August 2, 2026, AUTHORITATIVE where it
## amends the body; NV-0..NV-3 landed in ONE session under the user's
## "start coding the navy, follow the spec, fill gaps as found" directive,
## which stands as the §12 gate approval at recommended defaults: Q1(a)
## one-record model · Q2(a) all three arcs · Q3(a) NV-D1 deferred ·
## Q4(a) public counts · Q5(a) EA promotion · Q6 numbers blessed ·
## Q7 both texture options OUT)

**What landed** — the whole §11 slice ladder except NV-V's live-playthrough
half (owned below):

- **NV-0 The Admiralty:** `backend/game_logic/naval.py` (the ONE domain
  module: store/pooling/coverage/blockade/closure/crossing/expedition/
  diversion/fleet-action/tick/AI, every §7 constant) +
  `backend/commands/naval_executor.py` (the four verbs, vassal_executor
  idiom, `_acting_nation` GR5) + the authored `navies` block in
  `europe_1805.json` (15 rows, 26 continental ports) + validator
  `_validate_navies` + `world.fleets` serialization (beat baselines under
  the dunder `__naval__` meta key — the jealousy `__levels__` idiom) + the
  full 12-step new-action checklist ×4 incl. 6 corpus rows +
  `MOCK_REACHABLE_ACTIONS` + help's ADMIRALTY section. `build_fleet` is
  ADMIN (1 AP + 400g in-executor); posture/diversion 1 CP, expedition 2 CP
  (blessed defaults). `test_naval_substrate.py` (50).
- **NV-1 The Blockade War:** untargeted blockade predicate; trade ×0.5 as
  the signed **"Blockade"** Net component on the EC-W1 gross-plus-suspension
  pattern (the chokepoint stays GROSS — every existing trade pin survives;
  the loss applies at `process_trade_income`, the single mutating caller —
  an equivalent-placement note vs the spec's "at the chokepoint" phrasing);
  the **"Admiralty"** upkeep component; `trade_dominance` absorbing BOTH
  naval_income literals (income site closure-scaled ×(1−closure) floor
  0.4, suspended under blockade; power-score site STATIC — closure never
  feeds coalition math, recorded); island WE +2; CS closure (boot fact
  10/26 = 38% pinned) + N11 tiers + `cs_tier_shift`;
  blockade_begins/broken beats. Boot delta MEASURED = the spec's own
  −175 − 90 = **−265/turn, France net 2,107 → 1,842**; the E1 absorption
  metric stays in-band at 0.555 (no E1 re-tune needed — the band held).
  `test_naval_blockade_cs.py` (28).
- **NV-2 Crossings & Free Ireland:** `crossing_check` at EVERY movement
  seam — player move (sited BEFORE the enemy-presence check so "use
  ATTACK" is never a false suggestion, and before the fogged
  walk-in-blind arm: fog never smuggles an army past the RN), cavalry
  2-hop legs, the ATTACK arm (amphibious assaults refused), reinforcement
  eligibility rule 2b, glorious-charge advance, general-attack step,
  reckless-cavalry auto-move, `_can_ai_move_to(origin=...)` threaded at
  all 18 AI candidate sites + the retreat helpers, forced-retreat
  demotion with the **Corunna clause** (a cornered army takes to the
  boats rather than break in place), PF-8 `blocked_naval` stall arms
  (MOVE_TO + PURSUE), the `naval_turnback` campaign-log line at the AI
  chokepoint. The expedition: quote-then-confirm on the EXISTING
  clarification channel (registered by main.py's generic
  awaiting_clarification arm — no new dialogue type), whole-corps ≤15k
  (a larger corps is told to `garrison` the excess first — the split
  ships as its own existing verb, recorded), embark from an owned yard
  at home OR any coast abroad (the §4.3 beachhead-return promise), an
  unopposed sailing is administrative (odds 100), landings fall through
  `_attempt_region_capture` (capture-choice, estates, EC-W1 — the land
  game inherits everything). Ireland: authored formable row + `erin_free`
  deck + "The Irish Question" + companion rows (desire profile,
  Talleyrand, power tier minor, Utils color measured 13.2/7.88 over the
  perceptual floors, heraldry SVG imported); formables count pin 5→6.
  `test_naval_channel_gate.py` (28) + `test_naval_free_ireland.py` (13)
  honoring the DEF-5 rider verbatim.
- **NV-3 The Descent:** camp tick on the authored provinces (40k, staged
  at 2, `boulogne_camp` once) + Britain's derived guard flip (the
  blockade LAPSES — the two-front tension live) + `naval_diversion`
  (once-per-war, seeded 45%, reset at full peace; failure = §4.4 at bad
  readiness = Trafalgar as it happened) + window decrement +
  strait_open/shut verdict-flip beats + A1/A4 pinned + the London landing
  end-to-end through the opened gate. `test_naval_descent.py` (21).

**THE NORMAN BEACH (user-directed follow-up, same day):** *"make it so
British land in Normandy if they do land, not in the middle of the
country."* Measured first: the ambient run had Britain crossing at
**Flanders** — 352px east of London, one of the map's longest sea links —
and then walking **Flanders→Orleanais→Nivernais→Burgundy→Savoy**, i.e.
straight into central France (the same shape as the July-17 "Britain stood
in Orleanais" defect). Normandy sits 111px from London, well inside the
map's 55–449px sea-link span range, and is the historic descent coast.
**Fix:** the registry gained **London↔Normandy** as a 19th sea link (with
the mutual walkable adjacency the DEF-7 contract requires), and the
scenario's `region_overrides` gives Normandy the SAME 12,000-man
Channel-coast depot Flanders carries — the DEF-6 rule ("a beachhead is
never a free walk-in") applied to the new beach, which matters doubly
because Normandy is one march from Paris. **Measured after:** Britain
comes ashore at **Normandy on turn 1**, grinding the depot down in TWO
garrison assaults before breaking out. The crossing gate covers the new
link symmetrically and A5 holds on it (Britain 2.05× passes; France 0.54
shut both ways). Recorded observations, NOT changed: `Normandy↔Berry`
(162px) and `Flanders↔Orleanais` (128px) are each the longest LAND edge
out of their province and are the interior leaks a landed army uses — but
this map's adjacency is derived from DRAWN shared borders, so cutting them
would make the map visually lie (two provinces that touch but cannot be
marched between). ~~They are left for a user ruling after the visual pass.~~
**✅ RULED August 3, 2026 — NEITHER EDGE IS CUT (§15.15).** The "interior
leaks a landed army uses" reading was half the picture: `Normandy↔Berry` is
France's OWN lateral road, and measurement across five seeds showed cutting
it left Britain with MORE territory while France lost Paris on 5 of 5 seeds
instead of holding it on 3. Paris is Normandy's *shortest* edge (96px), so
the cut could never have stopped the walk inland regardless.
Pins: `test_naval_channel_gate.py::test_the_descent_beach_is_normandy` +
the other-way gate + the beach-depot pin; the DEF-6 balance test's "Flanders
is the sole gateway" clause is consciously generalised to "whichever beach
Britain uses, its depot was fought to zero"; `BASELINE_SERIES` re-recorded
a SECOND time (divergence index 9 — a Britain contesting the Norman coast
in front of Paris keeps French alarm higher through the midgame than one
drifting into the Low Countries); M1–M7 byte-identical throughout.

**Spec gaps found and closed while building (the user's standing "make
sure nothing is gapped" instruction):**

1. **Geography (×2):** the map has no province named "Holland" — the
   Dutch dockyard is authored at **Amsterdam** (the Texel roadstead); the
   map's Wessex is drawn INLAND — Britain's third yard is authored at
   **East Anglia** (the Nore/Medway) instead.
2. **A4's worked arithmetic omitted Russia** (§5.3.4/§13.5 quoted Britain
   alone at 100/50): the spec's OWN §3.1 pooling adds Russia's Baltic
   squadron to Britain's coverage (Britain|Russia allied, both at war
   with France, same guard mode) → coverage ≈110, windowed ≈55. The
   anchor's falsifiable SHAPE holds exactly — full Combined Fleet +
   window = 1.07 ≥ 0.9 OPENS, no-Spain subset 0.74 SHUT, no-window 0.53
   hopeless — and the 1805 conclusion (it needed Spain; Trafalgar ended
   it) is unchanged. Measured values pinned in `test_naval_descent.py`.
3. **Blockade needs naval presence:** a court with NO navies row
   (landlocked Bavaria) cannot be blockaded — a ports-only row CAN
   (its sea trade flows through the authored port).
4. **A ships-0 court that conquers a yard may found a navy** (Austria
   taking Naples' yard lays green keels); a court with NO navies row
   has no establishment to found (both pinned).
5. **Expedition target eligibility reads `is_coastal`** — the ONE
   scoped consumer (§3.4's ban covers coverage/closure/building, all
   still authored-only); over-true is merely permissive for landings
   and DEF-8 stays untriggered.
6. **N8's expedition curve fixed at NV-2** (the spec's mandate):
   `95 − 2.0/1000 men − 13 × min(weight × ratio, 4.5)`, weight 2.2
   covered-link / 0.3 open-water, window +25pp & coverage halved.
   Measured at boot: Ireland 12k = 64 (band 55–65), Channel 15k = 12
   (≤15). A3 holds.
7. **`guard home waters` vs the hold family:** the phrase must claim its
   words BEFORE the bare "guard" keyword (corpus row pins it).
8. **The §9 "naval line" fog note operationalized:** `war_status`
   belligerent rows carry `naval_line` (public data per the recorded
   ruling).

**Conscious pins flipped (each in its file with a dated note):**
campaign-log types 142→156 (14 naval types incl. `naval_turnback`, ×5
pins); the economy identity mirrors gain the two components (×5 files);
the London-rush DEF-6 test sinks the RN to reach the garrison layer it
owns (the naval refusal is A5's pin); the formables shape-parity test
exempts `fleets` (a carved client is born without a navy — §3.4a, not
drift); `BASELINE_SERIES` re-recorded ONCE, divergence index 5 = the very
turn the old run walked the Channel (attribution self-evident);
`test_nonplayer_slots_live_and_bounded`'s ambient liveness half became a
deterministic producer probe (the ambient zero is HONEST — the gate cut
the cross-Channel conquests that fed it; AI-3r discipline). M1–M7:
byte-identical WITHOUT re-record (the harness worlds fight no naval war).

**Recorded decisions:** naval beats are NOT added to
`NARRATION_EXEMPT_EVENT_TYPES` — they are queued directly via
`queue_dispatch_event`, structurally outside the intent producer's cap,
and extending that tuple would churn its sweep-duplicate + pin for
documentation only. The existing CS −75g/member pinch is KEPT (the
members' sacrifice) — closure/tiers/trade_dominance are ADDITIVE on fleet
worlds. Marshal objections/defiance do NOT fire on naval verbs in v1
(the odds confirm is the expedition's friction; display maps carry the
rows). The strait verdict beats fire from the per-turn tick + the
diversion's own emitters; mid-turn posture flips announce next tick.

**NV-V LIVE HALF — THE VISUAL PASS: PASSED (August 2, 2026).** Driven in
the real client (fresh backend, fresh 2560×1400 client, turns 1–2). Every
§9 surface confirmed ON SCREEN:

- **The map's two render arms** — the Channel draws a **Y-fork of crimson
  dashed links from London** (east to Flanders, south to the new Normandy
  beach), both SHUT to France; the Mediterranean links touching French
  Corsica are crimson too (the untargeted blockade, as specified); **red
  anchor glyphs** sit on the blockaded dockyards (Brittany, Provence,
  Amsterdam); both 12,000-man Channel depots show their garrison markers.
- **THE ADMIRALTY ledger block** — renders complete: *Fleet: 45 sail of the
  line — readiness 70 (Adm. Villeneuve)* · *Posture: guard — home waters
  covered* · *Yards: Bordelais, Brittany, Flanders, Provence (0/1 keels
  this turn)* — note the **0/1**, the blockaded build rate, shown = applied
  · *The Continental System: 38% of the Continent's ports closed* · **The
  Blockade Board** naming France (crimson, −175/turn), Holland and Spain
  (−100/turn) with their effects · **The Crossings** with live verdicts
  incl. *London–Normandy: SHUT — the Royal Navy at 1.9×* · **The Grand
  Diversion** with its three gate terms all green.
- **The signed Net components** — *Blockade: −175g (trade halved under
  enemy sail)* and *Admiralty: −90g* in gold beside Upkeep, Net +1842g.
- **The region-panel dockyard chip** — *Lay down ships (400g) · a keel in
  this yard* on Brittany, price from the live constant.
- **The beats** — `blockade_begins` in the campaign log: *"BLOCKADE:
  Britain closes France's ports — trade halved, crews rot at anchor"*.
- **The Norman landing on the board** — `Normandy captured by Britain` on
  turn 1, and the map shows the British red wedge on the **Channel coast
  opposite England**, which is the whole point of the beach change.

Two findings routed to `BUG_FIXES.md`, neither caused by this phase:
**NV-P1** the Strategic Ledger panel ignores the mouse wheel (pre-existing;
THE ADMIRALTY block sits below a long income list, so it bites here) and
**NV-P2** recorded working-as-designed (a blockading Britain stops tinting
a crossing once it owns both ends — §3.3's posture rule, re-filed never).
Still open for the user: the played A2 strangulation arc and the naval
pillar score.

**NV-V status:** the deterministic half RAN — anchors A1 (28-turn/18,000g
parity arithmetic), A3 (64/12 measured), A4 (measured shape), A5 (the
headline, both directions) all pinned green; A2's arithmetic arm pinned
(WE caps ≤12 turns under 80% closure + blockade; the full sue-path
measure belongs to the live playthrough). Live HTTP verify PASSED on a
fresh backend: the Admiralty block (45 sail / guard / CS 38% / the
Blockade board naming France −175), `build ships` laying a keel at 400g
with the green-crew fold, the expedition's honest yard refusal.
~~**OPEN (the user's next play session):** the in-client visual pass —
map verdict tints/anchor glyphs, THE ADMIRALTY ledger block, the dockyard
chip, the war-room naval line.~~ **✅ THE VISUAL PASS PASSED the same day** —
see "NV-V LIVE HALF — THE VISUAL PASS: PASSED (August 2, 2026)" above in
this same section; every §9 surface was confirmed on screen.

**STILL OPEN after that pass:** the **played-world A2 sue-path** and the
**naval pillar score** — both need a human playing a campaign, not a probe.
Note that §15.12 drove the A2 arc *scripted* and explicitly does **not**
falsify the 80%-closure acceptance arm, so the played measure is still owed.
Also open: the NV-P1 live wheel check, a visual sign-off on the NV-4..NV-11
**second-pass** surfaces, and the NV-V remainder (anchors A1–A5 measured in a
played world, the NV-D7/NV-D8 verdicts, the Q7 texture re-open check).
DEF-5 and DEF-6's demotion arm CLOSE on those; the MAP-plan rows are
annotated now.

*Companion reading: `MAP_IMPLEMENTATION_PLAN.md` DEF-5/6/7/8 (the map contracts this spec
consumes), `NATION_AGENDAS_SPEC.md` §11.4/§20/§21 (the creation machinery Ireland rides),
`ECONOMY_REVISIT_SPEC.md` + EC-W (the ledger recipe every naval component threads).*

---

## §15. NV-4 · NV-5 · NV-6 · NV-7 — THE SECOND PASS (landing record,
## August 2, 2026, AUTHORITATIVE where it amends the body)

User-directed: *"do another pass on naval, make sure it works and the ux is
fleshed out; does Normandy make sense for England to land at, how do we abstract
them entering on Portugal irl? do we need buttons anywhere, better visual rep, a
battle screen like for battles?"* Four decisions were put back and all four were
taken at the recommended default. **This section is the gate record and the
landing record together.**

### 15.1 What the measurement found first

A 16-turn ambient probe (historical seed, the `tools/ai_v_sweep.py` idiom) on
NV-3's master:

| Measured | Reading |
|---|---|
| Moore marched **30,000 men** ashore at Normandy on turn 1 and stood in **Berry by turn 2**; Paget drifted Orleanais → Flanders → Rhineland → **Gelderland** | The crossing gate asked only "is the water covered?", never "is the far shore hostile?" — so naval superiority bought a free, uncapped, unopposed landing on enemy home soil, twice the transports' cap |
| `naval_expedition` never fired, on any turn, for anyone | It was **strictly dominated**: nobody rolls odds with 15k when 30k marches for free |
| Spain laid a keel **every turn forever** (30 → 44 sail by turn 16, ~70 by turn 40) for +2.5 effective points | The AI build rung had no notion of "enough"; every green hull folded readiness back to the blockade floor |
| A turn-back logged **every other turn for the whole run** | THREE AI candidate rungs were missed by NV-2's threading entirely |
| CS closure boots at **38.5%** against a 40% first notch | The headline percentage was true and inert, with no way to tell from the surface |
| One interactive naval affordance in the entire game ("Lay down ships") | Posture, expedition and the Diversion were typed-command only |

### 15.2 The Normandy answer, and Portugal

The **crossing** was right — 111px, the historic descent coast, and far better
than the Flanders → central-France walk NV-3 replaced. What was wrong is what
followed. No British field army landed on French home soil in this period; the
army was small and went where a **host** received it: Portugal 1808 (Wellesley
put **15,000** men ashore at Mondego Bay — the transports' cap is historically
exact), Sicily, Hanover 1805, the Helder, Walcheren.

**NV-4 THE HOST RULE (§4.1a).** A sea link may not be MARCHED into a province
held by a court the mover is at war with, while any hostile fleet still covers
that water. Sited in `crossing_check`, the single-source predicate, so all ~25
gate seams inherit it; sited AFTER the ratio arm, so it can only change the
verdict for a mover who already commands the sea — a mover the water has
already turned back hears the stronger, truer refusal, and the blast radius is
the one case it was built for. Two escape hatches, both real and both pinned:

- **Uncontested water is an administrative ferry.** Beat the covering fleet and
  the army lands, unlimited. That is what "France can still be invaded, after
  the Royal Navy is beaten" means mechanically.
- **A §5.3 window waives it.** Drawing the enemy off station IS the moment the
  army crosses; the Descent would be unwinnable if the rule outlived the window
  it was designed alongside.

And once the shore is ours the link is ours: the rule gates the FIRST landing,
never the reinforcement of one that succeeded (Torres Vedras, not a raid).

New verdict `landing` with its own amber map tint, its own **DEFENDED SHORE**
Crossings line and its own dispatch beat — never "SHUT", because the water is
not lost and a player who reads a naval defeat that never happened builds the
wrong fleet. `link_verdicts` now evaluates the player's own direction of travel,
the gate having become directional.

### 15.3 NV-5 — the AI's naval life, so the rule opens a door

- **`find_ai_expedition`** sails for a shore that will RECEIVE an army before it
  ever considers an enemy beach. A **host** is an ally, a vassal, or a friend at
  `AI_EXPEDITION_HOST_RELATION` (25) or better — and the shipped 1805 board
  reads exactly right through that filter: **Portugal 40** and Naples 30 are
  hosts, Denmark/Hanover/Sardinia at 0 are not. No army walks onto an
  indifferent neutral's soil.
- **`nation_is_penned_in`** is land REACHABILITY, not adjacency. The first cut
  called *France* penned too — at boot it has no enemy on its border either, it
  simply has not marched. One land-only BFS, cached per turn for all nations.
- **Measured after:** Britain lands at **LISBON on turn 11** and fights up
  through Galicia → Asturias → Bordelais. Over 30 turns it runs three
  expeditions (Lisbon, Piedmont, Artois) and Paget reaches Limousin. Moore's
  30,000 stay home, being over the lift — which is where Britain's home army
  actually was until 1808.
- **The establishment ceiling** (`AI_FLEET_CEILING_FACTOR` 1.5 × the AUTHORED
  fleet, recorded at boot as `established`): Spain now halts at 45 sail. A
  DECISION ceiling on the AI only — the player's brakes stay the §3.5 three.
  Plus a deeper treasury reserve so a naval program never starves the army.
- **`find_ai_diversion`** — dormant on the shipped board (France is the player),
  live the moment anyone else wears that shoe.
- **Three pre-existing AI bugs fixed:** P4 attack, P4.25 garrison assault and
  P4.5 undefended capture all lacked the crossing gate, so the council ordered a
  barred crossing, had it refused at the executor and logged a turn-back.
  **20+ turn-backs over 22 turns → ZERO over 30.**
- **The Continental System stops lying by omission:** below the lowest notch the
  surface says "not yet biting" and names the ports that close the next one
  (measured at boot: 38% closed, next notch 40%, **one more port**).

### 15.4 NV-6 — the chips

`Orders to the Admiralty` in the ledger block, on the §11.6 honest-availability
idiom: each chip carries the same typed command a player would write, its
enabled state IS the executor's gate, and a withheld chip states why in present
tense (pinned: no chip is ever dark and silent; and every chip command is pinned
to actually parse, because a chip that types a command the parser does not know
is a dead button). The posture chip offers the station the fleet is NOT holding
and names who a blockade would close.

**The landing chip lives on the region panel**, because the expedition is the
one naval verb that needs a destination and the map is where a destination is
chosen. `expedition_landing_options` mirrors the executor's own target
eligibility and quotes `expedition_slip_odds` — the same function the confirm
prints and the resolver rolls. A chip that appears is a chip that sails.

**The Grand Diversion warns about the trap it cannot gate:** the verb does not
require a staged camp and is deliberately not being made to, but spending a
once-per-war card to open two turns of water with no army on the beach is a
trap, so the chip says so and stays clickable, because it works.

**NV-P1 fixed** (pre-existing): the ledger's `RichTextLabel` defaulted to
`MOUSE_FILTER_STOP` and ate the wheel before its own `ScrollContainer` saw it.

### 15.5 NV-7 — the Naval Diorama (row **NV-D4 re-opened and CLOSED**)

The same tableau the land battles get, in the same payload shape, rendered by
the same scene — and the mapping is the model, not a metaphor. §4.4's resolver
already bleeds every fleet that pooled on a side (H6), so its own per-nation
loss dict IS the order of battle: a CONTINGENT is a pooled navy, COMMITTED is
sail of the line, CASUALTIES are ships taken or sunk, the ARM is `ship`. On the
shipped board France's line comes up as **Villeneuve 45, Gravina 30, Verhuell
12** against **Nelson 100 and Senyavin 20** — the historical picture,
unprompted, because the pooling rule was already right.

The **ship is the fourth war-table piece**, carved by the same offline generator
in the same timber (`tools/gen_war_table_pieces.py`, 24 → 32 sprites). Diorama-
only and pinned so: Q1(a) keeps the naval model to one national fleet record, so
nothing on the map is a ship.

Presentation follows the fiction: chart-blue stage with ruled swell lines, SAIL
LOST odometers, "45 → 20 sail" (45 → 20 alone reads as a rout of twenty men), a
sea vocabulary on the banner (**THE SEA IS OURS / THE FLEET IS BROKEN / X HOLDS
THE SEA** — nothing is carried and no field is held), the waters engraved on the
plate because there are no sea zones to name, and the verdict spoken by **THE
ADMIRALTY** rather than by Berthier, who has no business reporting a fleet
action. The verdict names what a naval defeat MEANS — the crossing gate — so the
player reads a strategic fact and not a scoreline.

Built at the resolver (the BD §14.1 lesson applied before it could bite): the
tableau is created at the ONE seam every fleet action passes through, and the
terminal's replay link is emitted where it is stashed. Both surfaces open
unconditionally — there are exactly two ways to cause a fleet action and both
stake a campaign on it.

Evidence: `docs/audits/NV7_NAVAL_DIORAMA_TRAFALGAR_2026_08_02.png`, rendered
from a real payload through the real scene by the committed harness
`tools/naval_diorama_screenshot.gd`.

### 15.6 Pins flipped consciously (each dated in its file)

- Three `test_naval_channel_gate.py` pins that asserted Britain's free march.
  The RATIO is asserted UNCHANGED alongside the flip, so the change is provably
  the host rule and not a naval reversal.
- The `test_ai_square_thrash.py` reproduction shape moved ashore to
  Normandy/Maine after that file's OWN coverage guard caught its breaker going
  dead — exactly what the guard is for.
- The war-table pieces drift guard extended 24 → 32 sprites, so every U4 quality
  check now applies to the ship.
- **`BASELINE_SERIES` re-recorded ONCE**, divergence index 1 = the turn Britain
  used to take Normandy. **The attribution was verified by experiment, not
  argument:** with `HOST_RULE_ACTIVE` flipped False and every other NV-4/NV-5
  change left in place, the series reproduces the prior record byte-identically
  — so the expedition rung, the build ceiling and the three repaired filters are
  all threat-neutral and this re-record has exactly one cause. The tail runs
  lower and reaches 0 because the ambient France conquers nothing AND is invaded
  by nobody; that is the honest reading of a quiet France (AI-3r §8.2).
- **M1–M7 byte-identical throughout, without re-record.**

### 15.7 Also fixed in passing

"the France fleet" → "the French fleet": `display_names` now owns
`NATION_DEMONYMS` as the R7 single source and `strategic_parser` reads it, so
the parse side and the prose side cannot drift.

### 15.8 Still open

**~~⚠ ONE USER DECISION IS DUE — the adjacency ruling.~~ ✅ RULED AND CLOSED
August 3, 2026 — see §15.15. NEITHER EDGE IS CUT.** The user ruled "Normandy
but not Flanders"; measurement then showed the Normandy cut fails on its own
terms, and the call was delegated ("make the call on the landing"), so it was
NOT landed. Both edges stand. Full record and evidence: §15.15.

**Open on evidence, not permission** — each needs a human playing a campaign,
not another probe:

- the **naval pillar score**;
- the **played A2 sue-path**. ~~The A2 strangulation arc.~~ ✅ The arc itself
  was DRIVEN at NV-10 (§15.12) — but *scripted*, and §15.12 explicitly does
  **not** falsify the 80%-closure acceptance arm, so the played sue-path
  measure is still owed;
- the **NV-P1 live wheel check** (a one-line `mouse_filter` change no headless
  test can prove);
- a **visual sign-off** on the second-pass surfaces: the amber DEFENDED SHORE
  tint, the Admiralty chips, the region-panel landing chip, and the naval
  diorama in motion (the still is evidence; the cinematic tween is checked
  live);
- the **NV-V remainder DEF-5 closes on**: anchors A1–A5 measured in a played
  world, the NV-D7 (weather/season) and NV-D8 (ambient expedition) verdicts,
  and the Q7 texture-option re-open check.

### 15.9 The tightening review (same day — user-directed: "make all fixes
### found... look for bugs, assure UX/UI and functionality is tight, no
### ham-fisted solutions")

An adversarial pass over §15's own work plus the seams it touches. Five
defects found by hunting, all fixed; three candidates investigated and
cleared; one flagged decision re-examined and kept.

**Fixed:**

1. **THE NEUTRALITY BYPASS (the consent gate).** The land game asks a
   neutral's leave before an army enters; the sea game did not — an
   expedition could put a corps on ANY neutral's coast with zero diplomacy
   (France lands in Copenhagen, no consequence machinery). Closed with the
   SAME predicate the AI's targeting already used, made public
   (`is_expedition_host`, GR5 single source): own soil is a sealift, an
   at-war shore is the verb's point, anyone else must RECEIVE us — ally,
   vassal, or relation ≥ `AI_EXPEDITION_HOST_RELATION`. Enforced at the
   executor's target resolver AND mirrored in `expedition_landing_options`
   so the chip never offers a landing the executor refuses. The refusal
   quotes the bar and both doors ("court them first, or make it war").
   Free Ireland and the Descent are war targets — untouched, pinned.
2. **GUNS DO NOT CARRY ACROSS A STRAIT.** Measured: with both Channel
   fleets sunk, a London battery bombarded a French corps in Flanders —
   `success=True` across 30km of open sea. The attack-arm crossing gate
   refuses a COVERED link, but uncontested water read "open" (the ferry
   rule) and fell through to the bombardment branch. The rule is PHYSICAL,
   not naval-control, so it lives at the single `_execute_bombardment`
   seam both call sites use (normal route + SUPPORT auto-bombard), both
   sides, whoever owns the water. P4's artillery branch skips the target
   too, so the council never scores an order it cannot give.
3. **COUNTER-PUNCH STAYS A LAND REFLEX.** `_get_counter_punch_action`
   scanned raw `adjacent_regions` — sea links included — so a cautious
   marshal in London kept offering a Channel counter-punch the executor
   refused every time (the square-thrash log's own failure shape, live in
   production). Gated with `crossing_allowed`, host rule included; the
   land reflex is pinned intact by a control arm.
4. **THE TURN-BACK LOG NAMES REAL WATER.** An ATTACK's target is a MARSHAL
   name and the raw value produced "the London–Castanos crossing"
   (measured). The logger resolves a marshal target to its region.
5. **THE ENEMY PHASE CARRIES THE SEA.** The client's enemy-phase stash
   scanned only `battle_diorama`, so a fleet action fought in the enemy
   phase (the player's fleet intercepting an AI expedition) could never
   auto-play. The passthrough was already safe (`_build_visible_enemy_
   phase` strips only `new_state`); the scan now reads both keys, same
   player-side + dramatic bar.

**Investigated and cleared:** overwatch is same-region only (no
cross-water fire possible); `_build_visible_enemy_phase` passes
`naval_diorama` through untouched; the probe's Piedmont landing is
legitimate (Kingdom of Italy had entered the war — an enemy beach, not a
neutral), and its missing `expedition_landed` event is the known IGR-B
500-cap eviction, not a rule breach.

**Re-examined and kept:** the AI build ceiling (1.5× the authored
establishment). Flagged at landing as possibly blunt; re-read against the
board it is the right shape — Spain halting at 45 sail is Cádiz's real
establishment, and a Combined Fleet of France 45 + Spain 45 + Holland 12
pooling at 0.8 approaches the Royal Navy's 100+20, which is exactly the
1805 arithmetic that made Trafalgar necessary. The ceiling is authored-
data-derived, not a magic number.

**Also:** the help ADMIRALTY section now states the host rule, the
consent rule and the landing chip; `SAVE_FORMAT_REFERENCE` documents
`established`. Measured after: **zero** turn-backs over 30 turns, no
neutral landings, `BASELINE_SERIES` byte-identical WITHOUT re-record
(every order the new gates remove was already being refused — same
convergence the P4 gate showed). Suite 15,837/3.

### 15.10 NV-8 — the user's visual pass answered (August 2, 2026; the
### diorama screenshot review: "fix all of those... is it realistic...
### still a line connecting england to flanders... assure ai knows it can
### land units in allies with coasts")

**NV-8a — the ship rebuilt UNDER SAIL.** The first carving furled every
sail to its yard, and at 58px a stack of furled yards read as pancakes —
worse when the figure fell, when the mast-and-yard assembly read as spoked
WHEELS lying on the baize (the user's screenshot, exactly). A ship of the
line is recognised by her pyramid of set canvas, so she carries it now:
three distinct mast columns with courses and topsails drawn full, a jib to
the bowsprit, a gaff spanker aft, gun strakes with ports, a stern gallery,
and the faction ensign at the spanker peak. Three visual iterations
(blob → distinct columns → jib shrunk below the fore topsail), previewed
tinted at 58/96/256px each round. Still 100% generator-derived (the U4
contract), 32 sprites re-exported + re-imported.

**NV-8b — the sea's own presentation.**
- **A ship FOUNDERS; she does not topple.** The land verb's 78° fall is
  what made the wheels. `DioramaFigure.founder()`: heel 26° away from the
  enemy, settle 9px into the base, darken toward waterlogged timber, over
  0.7s — a ship dies with weight. `topple()` routes ships there
  automatically, so the tableau code needed no arm-awareness.
- **No land standards at sea.** The corps poles floated in open water, the
  captured-eagle animation dragged a tricolor across the British line, and
  a rear squadron's standard drew OVER Nelson's locket (the screenshot's
  worst overlap). Every ship already flies her faction ensign at the
  spanker peak — the sea needs no second flag. All three standard
  consumers null-guarded.
- **STRUCK / SUNK,** never "ROUTED" — a squadron strikes her colours.
- **Presence:** ship figures render at 1.3× with a 66px line spread — a
  liner is not a skirmisher.

**NV-8c — the Flanders line is CUT.** User-flagged: "looks like there is
still a line connecting england to flanders." The 352px London↔Flanders
sea link is removed from the registry (sea_links 19 → 18, both adjacency
folds), leaving **London↔Normandy as the ONE Channel crossing** — which is
what the Norman-beach re-stage had always meant. Flanders keeps its
authored 12k depot (an expedition can still land there over open water)
and stays a camp province and a dockyard. Re-pointed consciously: the A5
headline pins, the executor/reinforcement/retreat/Corunna seams, the
descent window arithmetic (identical numbers — the ratio maths is
fleet-based, only the link's existence matters), the DEF-6 walk-in and
London-rush pins, the slice-7 registry pin (now asserts the Flanders pair
ABSENT), and the square-thrash shapes. `BASELINE_SERIES` re-recorded once
— divergence index 12 is pathfinding (routes through the Flanders hop
lengthen by a turn; the shape is the prior series time-shifted, which is
exactly what a removed edge does), deterministic across two processes.
M1–M7 byte-identical.

**NV-8d — allies with coasts, assured.** Three explicit arms through the
ONE public predicate: a formal ALLIANCE opens the ports at ANY relation
(the state, not the mood, is the treaty); the AI rung embarks for the
allied coast under that alliance; and the player lands on allied Spain's
Galicia (GR5 both ways). Probe evidence: Britain still lands at Lisbon
turn 11 — and by turn 30 Moore's 25,000 stand at a Normandy held by
AUSTRIA, because a coalition ally took the beach, the shore became a
host, and Britain reinforced an allied beachhead across water it
commands. Emergent, correct, and the whole design in one sentence.

### 15.11 NV-9 — the adversarial review answered (August 2, 2026)

A 6-lens find→refute fleet over the day's whole naval range
(`7b9cf91..89576c5`) returned 16 findings. **The refuters were cut short
by a credit exhaustion, so "unrefuted" was treated as UNVERIFIED, not
confirmed** — every claim below was re-derived by hand, and the headline
reproduced exactly as reported. Ten fixes, each mutation-tested.

**THE P1 — the cavalry Channel hop.** Measured on master at 89576c5:
Murat (cavalry, range 2) at Paris, `attack Moore` at London → the battle
resolved and **Murat ended the turn standing in London**, across water
the Royal Navy commands at 1.9×. `crossing_check` gates the DIRECT pair,
and `is_sea_link(Paris, London)` is False, so it early-returned "open" —
the water was on the MIDDLE leg. The 2-tile MOVE seam had checked both
legs since NV-2; the attack, the charge and the post-victory advance had
not. Fixed as `naval.crossing_check_reach`, the movement seam's own model
made the single source: the direct verdict at range 1 (byte-identical),
and at range 2 "open" only if some intermediate route clears BOTH legs —
a strike may go round the water, never through it. Wired at the attack
gate, the AI's P4 scan (GR5), and a new `_naval_advance_allowed` seam
that answers for every post-combat move.

**The other nine:**

1. **The Glorious Charge had no gate at initiation** — only its advance
   was checked, so a reckless squadron could fight the full 2×-damage
   battle across the Channel for free and simply not move. The verb the
   attack arm refuses outright cannot be a bypass.
2. **Guns across a strait were refused BELOW the war declaration.** At
   peace nothing covers a strait, so a peacetime bombardment order passed
   the crossing gate, staged the war-purpose card, bought the war — and
   only then met the physical refusal. Moved above the declaration: a
   player must never pay for a war to be told the order was impossible.
3. **The muster preview promised a corps the crossing gate withholds.**
   Rule 2b refuses a reinforcement across covered water, but the preview
   ladder had no naval arm — newly common because NV-5's own expedition
   puts armies on the far side of water. New `sea_barred` reason with its
   player-facing line.
4. **`_decisive()` read the LAND grammar**, and a fleet action always
   carries a victor — so every sea action was "decisive", the indecisive
   banners were dead code, and an indecisive win read THE SEA IS OURS
   directly above an Admiralty verdict saying the enemy drew off in
   order. The payload already carried §4.4's real answer; the scene now
   reads it.
5. **An annihilated pooled squadron vanished from the tableau.**
   `iter_fleets` yields only ships > 0 and runs AFTER losses are applied,
   so a squadron sunk in the action lost its contingent, its SUNK label
   and its dead — the odometer disagreeing with the verdict on the same
   screen. The line is now seeded from the LOSSES dict, which is §4.4's
   own record of who bled.
6. **The enemy-phase fix was only half a fix.** NV-8's client scan was
   right, but the SERVER's visibility filter recognises only
   "battle"/"bombardment" for its involves-player arm: an intercepted AI
   expedition leaves the AI marshal at its home yard and a caught
   diversion carries no marshal at all, so both were suppressed before
   the client ever looked — the player's own fleet could lose thirty sail
   in silence. The filter now reads the builder's own `player_side`.
   Third-party actions still obey the fog (negative control pinned).
7. **A pre-NV-8c save reloaded the dead edge walkable and UNGATED** —
   `adjacent_regions` is serialized, but `is_sea_link` reads the live
   registry, so that one edge became a free Channel march with neither the
   A5 headline nor the host rule on it. Fixed with an all-or-nothing load
   migration; **the first cut was per-province and pruned TEN edges out of
   the legacy 19-region fixture**, because eleven legacy names also exist
   on the Europe map with different neighbours. Name overlap is not
   identity — caught by the test, N1 preserved.
8. **`nation_is_penned_in` went stale mid-turn** — cached per TURN alone,
   so an island power that had just taken a continental foothold still
   read "penned" for the rest of the phase. Hooked to the existing
   ownership-invalidation chokepoint, where it belongs.
9. **Three copy/legibility leaks:** the blockade chip's note skipped the
   R7 chokepoint ("closes KingdomOfItaly" was reachable), the sea
   overflow row said "corps in reserve", and three docs still asserted
   London↔Flanders as a present-tense live link.

**Four tests were repaired because they were not testing anything**, each
proven by deleting the code they claimed to pin and watching the suite
stay green: the penned-in gate (the None came from the transport-lift
filter), the AI odds floor (a tautology — every host shore quotes 100 on
the boot board), the DEF-6 depot pin (NV-5's own crossing skip had taken
over the refusal; the naval layer is now neutralised so the depot must do
the work, with a provocation control), and both retreat arms (neither
shape provoked the demotion; rebuilt so a FRIENDLY sea exit outranks
at-war land, which only the demotion can refuse).

**Verification:** 7/7 targeted mutations caught, suite **15,864/3**, ruff
clean, M1–M7 green, `BASELINE_SERIES` byte-identical WITHOUT re-record
(every order these gates remove was already being refused), Godot parse
harness EXIT=0. `tests/test_naval_reach_gate.py` (20).

### 15.12 NV-10 — THE A2 STRANGULATION ARC, DRIVEN (August 2, 2026)

The last open naval item, and it was open because it needed a *played*
world rather than a probe. Driven with `tools/a2_strangulation_drive.py`
(committed): a scripted France marches on **PORTUGAL** — Junot, 1807, the
Continental System's own central act, undertaken precisely to shut Lisbon
to British trade — with every order going through the real executor and
the ambient world running live underneath.

**Driving it found what reading it could not.** France took all four
Portuguese provinces by turn 12 and the closure went **DOWN**, 38.5% →
23.1%. Conquering a coast has to CLOSE it.

Cause: `closure_against` counted ports by NATION and read only who a
court was AT WAR with. Ports are authored per-nation (§3.2 deliberately
keeps the denominator authored), so a neutral whose coastline had been
overrun still counted as *open* to Britain — the System could not express
its own founding move. **NV-10:** a court whose CAPITAL is held by a
power at war with the target counts as closed. The conqueror keeps the
harbour, and the conqueror is at war. Scoped tight and pinned in all four
directions: the boot arithmetic is untouched (nobody is conquered at
boot), a conquest by a court at PEACE with the target closes nothing, and
losing a non-capital province changes nothing — the capital is the same
overrun threshold the rest of the game uses.

**Measured after, on the same drive:** Soult takes Lisbon on turn 9, the
closure flips **38.5% → 42.3%**, and `cs_tier_shift` fires to **tier 1** —
Britain's war-weariness begins taking the squeeze (+9/turn against the
+8 baseline). Then on turn 16 it falls back to tier 0 as Spain and the
Kingdom of Italy make their own peace with Britain and their ports
re-open. That is the arc working, including its fragility: **the System is
only as good as the coalition holding it**, which is the historical fact
the whole mechanic exists to dramatise.

**Recorded honestly — the arc's remaining half is NOT naval.** The A2
acceptance arm was always "WE caps ≤12 turns under **80%** closure +
blockade", and one conquered minor buys tier 1, not 80% — so this run does
not falsify it.

> **CORRECTION (August 2, 2026, same day).** This section originally read
> *"Britain's weariness reaches the 200 cap by turn 28 and Britain still
> does not sue."* **That claim was false, and the fault was my probe, not
> the game.** The observer keyed on a proposal's `from_nation`, but an AI
> overture carries its source in `context.source_nation` — so it saw
> nothing and I reported nothing happening. Instrumenting the real
> pipeline shows Britain suing for an armistice **twice** in that 30-turn
> drive, at T15 and T24.
>
> Driving it properly did find a real defect, but a different and worse
> one, now fixed as **DP-1** (`test_dp1_stalemate_counter_pair_keyed.py`):
> the P2 stalemate counter was keyed by NATION while meaning *"how long
> has this PAIR been deadlocked"*, and `cleanup_war_end` popped it for both
> nations of any ending war — so **Britain's separate peaces with Spain and
> Holland wiped its France clock.** Measured on the same seeded drive: the
> clock climbed to 14, was destroyed at T15, climbed to 9, was destroyed at
> T25, **and then flatlined at zero for the rest of the run** — a Britain
> that would never sue again. Pair-keyed it climbs monotonically to 30 and
> Britain returns to the table at T15, T22 and T29. See §15.14.

The **naval pillar score** stays open on purpose: it wants a human playing
a campaign, not a scripted drive.

### 15.13 NV-11 — the casualty spread, asked (August 2, 2026)

User question: *"did we address if the casualty spread here made any
sense?"* It had not been asked. NV-9 fixed how losses are DISPLAYED (an
annihilated squadron vanishing, the odometer disagreeing with the
verdict) without ever asking whether the numbers themselves were right.

**The shape checks out against history.** On the shipped board a decisive
action computes **loser 55% / winner 3.9%**; Trafalgar was **66.7% / 0.0%**
(Combined Fleet 33 of the line, 22 taken or destroyed; Royal Navy 27, none
lost). Slightly gentler on the loser and slightly harsher on the winner
than the real thing — a reasonable softening, and the strategic point of
the whole naval layer survives: a decisive action guts the loser and
barely scratches the winner. Pinned in a band so a future tune cannot
quietly flatten it.

**One thing did not make sense.** `_apply_side_losses` floored every loss
at `max(1, ...)`, so on the WINNING side a small ally bled wildly out of
proportion:

| squadron | raw | lost | rate |
|---|---|---|---|
| 100 sail | 3.90 | 4 | 4.0% |
| 12 sail | 0.47 | 1 | 8.3% |
| 5 sail | 0.20 | 1 | **20.0%** |
| 2 sail | 0.08 | 1 | **50.0%** |
| 1 sail | 0.04 | 1 | **100.0%** |

A lone-hull ally was **annihilated every single time its side WON** — and
that is the very case NV-9 had just taught the tableau to render, without
anyone asking why it was happening. Rounding alone is the honest rule and
the historical one (the Royal Navy lost zero ships at Trafalgar). The
losing side is untouched **by arithmetic, not by a branch**: at 55% even a
lone hull rounds to 1 and still goes down. No blessed constant moved.

Pinned as PROPORTIONALITY rather than an exact figure, because the ±10%
seeded jitter legitimately moves a squadron across a rounding line — a
first cut asserted Russia's 20 sail lose exactly zero and the jitter made
it 1, i.e. 5%, which is proportional and correct. **The assertion was
wrong, not the code**; the pin now reads every winning contingent's rate
against its own side's.

### 15.14 DP-1 — the deadlock clock that could never finish (August 3, 2026)

Not a naval defect. The A2 strangulation drive found it, so the trail is
recorded here; the fix is in the diplomacy layer.

**The symptom.** A Britain strangled by the Continental System, its war
weariness pinned at the 200 cap, would go silent partway through a
campaign and never sue for peace again.

**The cause, in one sentence.** `world.ai_stalemate_counters` was keyed by
NATION while meaning *"how many consecutive turns has this PAIR been
deadlocked"* — and `cleanup_war_end` (R110) popped it for **both nations of
any war that ended**.

Britain fought France, Spain and Holland at once. The P2 stalemate rung
wants N consecutive deadlocked turns, and for a pair that has never come
to blows that is `P2_NO_CONTACT_ESCAPE_TURNS` — which Britain and France,
separated by the Channel, structurally are. Every separate peace Britain
signed with a minor reset its clock against France.

Two failure modes, one root cause:

* **cross-war reset** — ending war X clears the clock for unrelated war Y
* **cross-war bleed** — deadlock in war X counts toward suing in war Y
  (and the reader was worse than the writer: `calculate_acceptance` looked
  up the counter under the *proposer's* name, so France asking Britain for
  terms priced **France's** deadlock, not Britain's)

**Measured, same seed, 30 turns, the two runs differing in the key and
nothing else** (`scratchpad/dp1_run.py`, `DP1=0|1`):

| | legacy (nation-keyed) | fixed (pair-keyed) |
|---|---|---|
| clock trajectory | 1→14, **wiped**, 1→9, **wiped**, then 0 for six turns | 1→30, monotonic |
| peak | 14 | 30 |
| Britain's overtures | T15, T24 | T15, T22, T29 |

The two histories share an opening and diverge once behaviour does, so the
right reading is not "one more proposal" — it is the **shape**: the legacy
clock dies and then stays dead, and a court whose deadlock clock cannot
accumulate is a court that stops coming to the table for the rest of the
campaign. The longer the war and the more fronts it has, the worse it
gets: exactly the strangled-Britain case the A2 arc exists to produce.

**The fix.** One canonical key, `ai_diplomacy.stalemate_counter_key`, used
by the writer, the cleanup and the acceptance reader alike — the world's
own `_make_diplo_key` pair key, so either side may ask and both get the
same clock. R110's intent is preserved exactly: ending a war still clears
*that war's* clock. Nothing else moved — the −10..+10 deadlock band, the
rung thresholds and the R143 cap are byte-identical.

**Load migration.** A pre-DP-1 save's nation keys are **dropped, not
migrated**: which war a nation-keyed count belonged to is unknowable, and
that ambiguity *is* the defect. The cost is bounded and self-healing — one
clock restarts, at most 15 turns.

**Sibling scan.** Every other store `cleanup_war_end` touches was checked
for the same shape. `armistice_cooldowns`, `war_start_turns` and
`cascade_triggered` are already pair-keyed; `war_exhaustion` is
legitimately per-nation and already guarded by R49's "no other active
wars" check. The stalemate counter was the only mismatch.

`test_dp1_stalemate_counter_pair_keyed.py` (24) — every assertion carries a
provocation control, and a three-seam mutation (writer key, cleanup pop,
load filter) fails 13 of the 24, the 11 survivors being the controls
themselves and the seams the mutation did not touch. Suite **15,901/3**;
M1–M7 and `BASELINE_SERIES` byte-identical without re-record.

### 15.15 The adjacency ruling — asked, measured, and NOT landed (August 3, 2026)

**The ruling.** The user ruled: *"I say Normandy but not Flanders"* — cut
`Normandy↔Berry`, keep `Flanders↔Orleanais` — and delegated execution:
*"make the call on the landing."*

**Flanders↔Orleanais: KEPT, and the user's instinct was right for a reason
the spec had not written down.** NV-8c removed the `London↔Flanders` sea
link, so **Flanders can no longer be landed at at all**. `Flanders↔Orleanais`
is now a purely internal French edge; cutting it would have been a map-lie
with zero gameplay benefit. Closed as ruled.

**Normandy↔Berry: NOT CUT.** The cut was built, measured, and reverted.

The rationale on file was *"the interior leaks a landed army uses."* Two
things were wrong with it.

**First, the edge is not what stops the walk inland.** Normandy's edges,
measured from the registry anchors:

| edge | length | |
|---|---|---|
| Berry | 162px | the proposed cut |
| Maine | 120px | |
| London | 111px | the sea link (the Norman beach) |
| Artois | 105px | |
| **Paris** | **96px** | **Normandy's SHORTEST edge** |

Paris is one march from the beach either way. Cutting Berry could never have
stopped an inland walk; at most it removes a *bypass* — the ability to reach
central-south France without going near Paris or the coast.

**Second, and decisively: it is France's road, and the player is France.**
Measured on the ambient 40-turn sim (a passive France, the same instrument
the `BASELINE_SERIES` pin runs), across five campaign seeds:

| | edge present | edge CUT |
|---|---|---|
| France at turn 40, mean | 17.8 provinces | **15.2** |
| French home soil lost, mean | 10.2 | **12.8** |
| **Paris still French** | **3 of 5 seeds** | **0 of 5** |
| Britain's holdings, mean | 11.8 | **13.0 — up** |
| threat scalar, mean | 5.8 | 26.8 |

**The cut fails on its own terms.** It was meant to contain the invader, and
the invader finished with *more* territory on average, while France lost
Paris on every single seed instead of holding it on three. `Normandy↔Berry`
is France's lateral link between the north-west and the centre; severing it
costs the defender interior lines far more than it costs an amphibious
attacker, who begins adjacent to the capital regardless.

The call, delegated, is therefore: **do not land it.** Both edges stand, the
registry is unchanged, `BASELINE_SERIES` needed no re-record, and the map
does not lie.

**Method note, because it nearly produced a false answer.** The first two
probe runs disagreed with the pinned baseline and I briefly believed the
world had changed under me. The cause was mine: `PYTHONHASHSEED` is fixed at
interpreter startup, so setting it *inside* the probe is a no-op — set
iteration order feeds AI decisions (pin 14(c)), and both runs were
hash-randomised. Exported from the caller, the probe reproduces
`BASELINE_SERIES` byte-for-byte, which is what made the comparison
trustworthy. Any future probe of this kind must export the seed, not assign
it.

**If the effect is still wanted**, the lever is the landing rather than
France's roads — the NV-4 host rule and the crossing gate already own that
surface, and tightening either is measurable in the same harness. A drawn
border is not the place to fix an invasion route.

**Routed, not fixed:** `tests/test_ai_intent_assurance.py::TestArmAAmbientDoD::test_pair_peace_is_exhaustion_driven`
failed three times in a row during this session and has not reproduced
since, including under a deliberate mutation. It passes in the full suite
and passed on eight consecutive targeted re-runs. An `LLM_MODE`-inheritance
hypothesis was raised and **disproved** — `ai_v_sweep.run_one` already forces
`LLM_MODE=mock` before importing the backend, so the proposed pin was a
no-op and was reverted rather than shipped as a fix for something it does not
fix. The flake is real, pre-existing at HEAD, and unexplained; it belongs to
whoever next touches the AI-V sweep.

---

## §16. NV-12 "THE CLEAR DECK" — the naval UI clarity pass (landing record,
## August 8, 2026 — user-directed at position 7: "make the ui for naval more
## clear like naval expeditions etc")

Zero mechanics — payload/copy + rendering only (GR6-clean; every resolver,
gate and constant untouched). The driving audit: a 6-question recon of every
naval surface found the system mechanically complete and presentationally
buried — a 13-gap list, of which the headline four: THE ADMIRALTY rendered at
the BOTTOM of the ledger's ECONOMY tab behind eight money sections;
`expedition_terms` was built at NV-6 and consumed by NO `.gd` file (the
Diversion rendered its gate terms, the Expedition's were dropped); the 15,000
transports cap appeared in no client copy anywhere (help text + two refusals
only); and an ineligible landing produced NO chip and NO message — absence
was the only signal, violating the NV-6 pin's own spirit ("no chip is ever
dark and silent").

### 16.1 What landed

- **THE ADMIRALTY is ledger tab 7** (`strategic_ledger.tscn` AdmiraltyTab +
  key 7). The ECONOMY page keeps its signed naval lines and points across
  ("→ THE ADMIRALTY has its own book — press 7"). Naval-less worlds render
  an honest "no naval theatre" page.
- **The Expedition block** renders beside the Diversion's: per-term
  {text, met, detail} — the dockyard term names the yards, the corps term
  names who is READY ("Ney (9,000 at Brittany)") or who is over the lift and
  by exactly how much ("detach 9,000 first") — plus two informational notes
  quoting the resolver's OWN constants (intercepted ~30% / turned back ~5% /
  readiness −10) and finally defining "effective = sail × readiness".
- **The Orders block survives fleetlessness** (recon trap 9): the chips list
  is no longer gated on `own_ships > 0` — Blockade renders disabled with
  "we keep no fleet in commission", the Diversion chip stands outside the
  fleet gate (its terms carry the reason), and a NEW nation-scoped
  **"Lay down ships (400g at {yard})"** chip lives here (the region-panel
  chip was region-scoped in appearance, nation-scoped in effect — recon gap
  11; its note now names the senior yard when they differ). The build chip's
  enabled state composes `check_build_fleet` WITH the executor's treasury
  check — honest availability end to end.
- **Blocked landings explained** (recon gap 3): `expedition_blocked_reasons`
  — the honest-availability partner of `expedition_landing_options`, riding
  `map_naval_overlay` as `expedition_blocked` — gives every coastal province
  that gets no landing chip its NAMEABLE executor reason: non-consenting
  shore ("court her to friendship (25), ally, or make it war"), corps over
  the lift ("detach N first"), or no corps at a yard ("march one there").
  The region panel renders it as a `bb_chip_disabled` pill + reason. The two
  dicts partition the coastal answer (disjointness pinned).
- **Crossings copy**: the destroyed-fleet bare-SHUT row (falsy ratio — recon
  trap 1) now names the coverer ("SHUT — the Royal Navy commands the water
  unopposed"); the WINDOW row names its effects ("their coverage halved; the
  defended-shore rule waived"); ONE legend + remedy line renders under the
  rows ("crimson = shut · amber = defended shore · gold = window. A shut
  crossing opens by building or pooling a fleet — or a small expedition
  slips past it") — **recorded deviation**: the plan's per-row remedy tails
  were folded into the single legend line (same clarity, less noise). The
  crossings line + chip notes now run through
  `humanize_nation_keys_in_text`.
- **The camp below threshold** (recon gap 5): 0 < camp < 40,000 renders
  "The Camp: 26,000 of the 40,000 men a descent requires" — the march to a
  descent is a visible count instead of nothing.
- **`war_detail_popup` consumes `naval_line`** (recon gap 8): the
  per-belligerent fleet strength/readiness/posture line `war_status.py` has
  built since NV-0 — and nothing had ever rendered — now shows as "Their
  fleet: …".
- **Confirm quote** states the loss magnitudes from the same constants the
  resolver rolls; **help text** teaches the AMBER verdict it omitted;
  disabled Admiralty chips join the `bb_chip_disabled` pill family (recon
  gap 13); client magic numbers (camp threshold, ship cost) became
  payload-driven (`camp_required`, `ship_cost` report keys).
- **Parser coverage**: golden-corpus row `naval-land-confirmed-reissue` pins
  the EXACT string the confirm button reissues (previously uncovered — a
  parser regression would have broken the button, not just typing);
  `prompt_builder.py` gains the `naval_diversion` few-shot (the only naval
  verb the live LLM had never been shown).

### 16.2 Found in passing, recorded not fixed

A cold parse (`CommandParser.parse(text, world=w)` with NO `game_state`)
resolves "land Soult in Munster" to marshal **Lannes** — the token "land"
outbids "Soult" in the world-side fuzzy stage once the mock scan's legacy
roster misses. **No production path uses this convention** (main.py always
passes the live-roster `game_state`, under which binding is correct — pinned
in `test_naval_ui_clarity.py`), so this is recorded as a calling-convention
quirk of the PARSE-NEG phantom family (*land*→Lannes joins *more*→Moore),
not filed as a defect.

### 16.3 Out of scope, still owned elsewhere

Map sea-link hover/tooltips (new hit-testing machinery), enemy-fleet map
glyphs, and every NV-D row — all unchanged. The ambient-run flake note at
the end of §15 stands.

### 16.4 Sign-off

**✅ THE ADMIRALTY tab visual sign-off PASSED August 8, 2026** (user, the
position-7 tutorial sign-off pass — evidence
`docs/audits/NV12_ADMIRALTY_TAB_2026_08_08.png`). The §15 evidence items
(played A2 arc, naval pillar score, NV-P1 wheel check, the NV-4..NV-11
surface sign-off) are separate and stand as listed.

Tests: `tests/test_naval_ui_clarity.py` (25) — terms met/detail arithmetic,
resolver-constant parity, fleetless chips, executor-gate parity on the build
chip, blocked/options disjointness + reason content, bare-SHUT coverer,
legend, dormant-world shape, client consumption pins, corpus row + few-shot.
**ONE pin flipped consciously** (`test_naval_host_rule.py` — the old
`test_a_fleetless_court_is_offered_nothing` pinned exactly the trap-9
behavior this pass exists to kill; now
`test_a_fleetless_court_is_offered_reasons_not_silence`, asserting the
disabled-with-reason chips + the build chip under Austria's own executor
gates). Every other standing naval suite byte-green; corpus 515 rows / 526
harness tests green; Godot import + parse harness EXIT=0; boot smoke
0 SCRIPT ERROR.

## §17. NUI "THE ADMIRALTY ON THE MAP" — the naval UI (landing record,
## September 23, 2026 — user-directed: "add naval ui and make the ux and ui
## work and while at it assure ux and ui is good in other key areas")

Zero mechanics (GR6-clean: every resolver, gate and constant untouched; the
map payload gains three DISPLAY arms). The finding that opened it: the Wooden
Wall shipped mechanically complete and presentationally buried — ledger tab
7, a few tinted dashes and an anchor glyph — and NOTHING on the map a player
could hover or click. The naval theatre had no presence where the game is
played.

### 17.1 What landed

- **The fleets stand on the map** (`naval.fleet_pieces` → `naval_overlay.fleets`;
  `map_renderer_base._update_fleet_pieces`): every fleet in commission is the
  FOURTH war-table piece (the NV-7 ship, `WarTablePiece.setup("ship", …)`),
  faction-tinted like the corps, its sail count above it (gold for ours,
  crimson when ours is blockaded or the fleet is an enemy at war), at its
  **senior yard** — `controlled_dockyards(...)[0]`, the SAME yard the region
  panel's "Lay down ships" chip names as where the keel goes (alphabetical:
  Bordelais for France, Cornwall for Britain). A fleet whose every yard has
  fallen has no station and is not drawn; the ledger still lists it. Counts
  and postures are PUBLIC (the §9 fog ruling — period newspapers printed
  orders of battle); the only player-relative field is `at_war_with_player`,
  which every enemy corps already carries (CX-R2). DIFF-updated like the
  corps (retire / re-place / create), hitboxes in world coords like the
  marshals'. **The row's name is the payload's adjectival `label`**
  (`_fleet_label`: "the French fleet", "the Royal Navy") — the first cut
  rendered "France fleet", the NV-4 copy defect the label exists to
  prevent; fixed the same day, pinned.
- **ONE crossing sentence** (`naval.crossing_line`): the Admiralty's
  Crossings row, the map's sea-link tooltip and the region panel's THE SEA
  block all read the same string (parity pinned entry for entry). The
  overlay's `sea_link_verdicts` carry `line` / `coverer` / `from_region` /
  `to_region` now.
- **A sea crossing answers a hover** over OPEN WATER (land always wins the
  hover, so a province click is never stolen by a crossing that ends on it):
  `_nearest_sea_link` hit-tests the drawn segments (`_sea_segments`, world
  coords, 14 px), the tooltip splits the Admiralty's sentence at its dash so
  the reason gets its own line; a crossing outside the Admiralty's watch says
  so. A fleet piece answers a hover with admiral / sail / readiness / posture
  / station / blockade both ways.
- **Three doors, one room:** a fleet piece, a crossing, the region panel's
  THE SEA link and the top bar's Admiralty chip all open THE ADMIRALTY —
  `top_bar.open_ledger_to_tab(6)` → `strategic_ledger.open_to_tab` — never a
  second naval surface (the modal gate holds; the region panel steps aside).
- **The Admiralty chip** (`naval.player_naval_summary` →
  `naval_overlay.player_summary` → `top_bar.update_admiralty`, fed on every
  map refresh by `main._update_admiralty_chip`): "⚓ 45 sail · BLOCKADED"
  crimson-bordered under blockade, gold while a window stands open, hidden on
  a world with no naval theatre; the tooltip is the backend's one sentence
  (*Villeneuve · 45 sail of the line · readiness 70 · guard — BLOCKADED by
  Britain; 3 crossing(s) shut to us*).
- **THE SEA block** on the region panel (`region_panel.gd`): every crossing
  that touches the province with the Admiralty's sentence, the port's
  blockade, the fleet stationed there, and the THE ADMIRALTY chip (reviewed
  in CN-4's inventory).
- **IQ10-X1 CLOSED** — the top bar goes COMPACT below 1,180 logical px
  (`top_bar._fit_bar`, on every viewport resize): nav buttons icon-only (the
  tooltip names the screen and both hotkeys — and falls back on the bare
  letter where no icon loaded, so the bar never shows a blank square), the
  Cabinet line hides, the chip keeps the count. Measured at 800×450 (Interface
  Scale 2.0's logical viewport): no visible BaseButton outside the viewport —
  the completion definition, driven (`tools/nui_top_bar_harness.gd`).
- **IQ10-X2 CLOSED** — the petition popup's "Grant unavailable: …" line is
  inserted under the header, above the fold (`incoming_proposal_popup.gd`;
  shot at 1600×900 / 1.0: the second line of the body).

### 17.2 Driven, not read

`tools/nui_top_bar_harness.gd` (the real top_bar.tscn at 1600×900 and
800×450, every BaseButton's rect recorded), the CN-3 harness (the real
region_panel.tscn with the boot's `naval_overlay`), and
`tools/nui_map_capture.gd` (the real `map.gd` fed exactly as main.gd feeds
it; headless for the pins, windowed for the evidence PNG) — all three named
in `godot_parse_check.gd`'s TOOL_SCRIPTS. Evidence:
`docs/audits/NUI_MAP_FLEETS_CROP_WEST_2026_09_23.png` + `NUI_MAP_FLEETS_CROP_NORTH_2026_09_23.png` (crops of the windowed capture — the 4.5 MB full frame is not committed),
`docs/audits/IQ10_TOP_BAR_BOOT_X2_2026_09_23.png` (the compact bar — the
harness renders no icons, hence the letters),
`docs/audits/IQ10_TOP_BAR_ADMIRALTY_2026_09_23.png` (+ `_X2`),
`docs/audits/IQ10_PETITION_POPUP_NO_DP_2026_09_23.png`. The IQ-10
two-command road gained the `top_bar_admiralty` shot and the
`naval_player_summary` payload key.

### 17.3 Recorded, not built

> **✅ BUILT October 19, 2026 (DDB-X6, Pre-Deploy S13b part 4; `SYSTEMS_REFERENCE.md` §132.5):** `naval._naval_notice` — `naval_state_changed`, HIGH, aged out after its turn, each naming its cause and the Admiralty line. **⚑ October 14, 2026:** the rail alerts recorded here (a blockade on France begins or lifts; a diversion window opens or shuts) are **brought before the deploy as `BUG_FIXES.md` DDB-X6, Pre-Deploy S13b part 4** — the sea road of the fresh-eyes campaign named the unannounced state changes. Drawing enemy fleets at sea stays an idea (`ROADMAP.md` §"Where the future work lives" §3).

- Naval rows on the notice rail (a blockade beginning, a window opening):
  the chip is the STANDING indicator and the dispatch carries the beat; a
  rail row would need a producer + the REV-V3 census — owner: the next naval
  UX pass, re-open on a played campaign that misses one.
- Enemy fleets at SEA (a blockading fleet drawn on the water it covers):
  the piece stands at the yard; the blockade is legible on the tinted
  crossing, the port glyph and the tooltip's "Blockading France".
- The IQ-10 capture harness renders no button ICONS (pre-existing, both
  dates' frames) — the compact bar's letter fallback is the honest answer
  there and a safety net in the game.

**Tests:** `tests/test_nui_the_admiralty_on_the_map.py` (31 — payload,
summary, one-sentence parity, the three doors, and the DRIVEN classes: the
bar fits at both sizes, THE SEA on a yard / a shore / an inland capital / the
enemy's yard, the map's pieces + hitboxes + the crossing hit-test).
**Sweep `tools/_sweep_nui.json`: 9/9 killed, 0 INERT, 0 BROKEN.** CN-4's inventory reviews the new
chip; `test_iq10_client_pass` + `test_godot_parse_harness` green; parse
harness EXIT=0 (51 scripts); boot smoke via the driven main.tscn harness
(`test_cx7_predictor_driven`) 0 SCRIPT ERROR. `BASELINE_SERIES` + M1–M7
untouched by construction (display payload only).


## §18. NUI-2 "THE FLEET RIDES AT ANCHOR" — the coast audit and the naval buttons (landing record,
## September 24, 2026 — user-directed: "amsterdam is no attached to ocean on map look for
## any more bugs like this explain how i use boats whats the ux", then "fix all those and
## we should add buttons for naval stuff maybe? its less clear what to type there and they
## never disobey etc")

The user saw Holland's dockyard on the Amsterdam plain. The audit that followed
read every province against the painted map, and the answer was wider:

- **Three dockyards stood on provinces the map draws inland** — Holland's
  **Amsterdam**, France's Channel yard **Flanders**, and Russia's only yard, the
  province named **Estonia**, whose one patch of "water" is a 246 px lake
  pocket behind a strip of land (the pixel view settles it: the channel to
  the Gulf is a province border line, not water).
- **Three coastal flags the map contradicts** — **Flanders**, **White Russia**
  (0 px of sea) and **Volhynia** (it meets the Black Sea at one corner point
  where three borders touch the water). These fed the naval layer's real
  readers of `is_coastal`: landing targets, embarkation abroad, shore supply
  and the AI's beach search.
- **Every fleet piece drew at its province's CENTRE**, offset a fixed step —
  Russia's 260 px from the nearest water, Holland's 136, Spain's 54,
  France's 52. A blockade glyph sat on the land too.
- The user's second point: **the naval orders were typed-only**, and — unlike
  a marshal's orders — they carry no voice to prompt the words (the Admiralty
  does not object; that is by design, and it is why buttons fit them).

### 18.1 What landed

- **The coast audit is a tool** — `tools/gen_port_anchors.py` (dev-only,
  Pillow + numpy, like `gen_war_table_pieces.py`). *Open sea* = the lookup's
  no-province pixels painted sea (R−B < 45) that belong to a water body of at
  least 5,000 px: on the shipped art exactly ONE body (1.54M px — the ocean,
  the Baltic, the Mediterranean and the Black Sea, connected), the next
  largest 246 px (the Estonia pocket). *A coast* = at least 100 px of the
  province within 4 px of it; the shipped art has a clean gap there (Wessex 29,
  Volhynia 50, then the first real coast at 236). `--audit` prints every flag
  the art contradicts, every yard that does not reach open water and every
  sea-link end that is inland, and exits 1 on anything not in its
  `ART_EXCEPTIONS` table — which records, with reasons, the **DEF-8 five**
  (the stylised Adriatic really does reach Bern, Franche-Comte, Milan, Munich
  and Tyrol; the flag follows the landlocked place) and **Estonia** (a DEF-7
  sea-link end, kept coastal by rule G3; it hosts no yard). `--check` also
  fails when the registry's anchors differ from what the art derives.
- **The registry follows the map.** `europe.json`: Flanders, White Russia,
  Volhynia → `is_coastal: false` (recorded as `adjacency_derivation
  .nui2_coast_pass`; adjacency untouched — never re-run
  `build_region_key_from_psd.py --adjacency-only`).
- **The yards moved to the coast** (`europe_1805.json`, the `_navies_comment`
  records why): Holland **Amsterdam → Friesland** (the Frisian coast and the
  Texel roadstead — Holland's only province on the sea), France **Flanders →
  Normandy** (Le Havre and Cherbourg; Flanders stays a CAMP province —
  Davout's camp at Bruges; the camp counts men standing there and never asks
  for a coast), Russia **Estonia → Livonia** (Riga — Russia's only province on
  the Baltic). The senior yards (alphabetical, §17.1) become Friesland and
  Livonia; France's stays Bordelais.
- **A dockyard on an inland province is a validation ERROR**
  (`validator._validate_navies`). The boot path reads the injected regions;
  the CLI path (the raw file omits `regions`) reads the registry rather than
  skipping, and says so if it cannot. **On the Europe registry a yard also
  needs open water to moor at** — a registry `port_anchor` — because a flag
  cannot see every case: Estonia keeps `is_coastal` as a DEF-7 sea-link end
  and has no open water, so the flag rule alone would have passed a yard
  there. Both rules refuse on both paths.
- **Every coastal province carries a `port_anchor`** — 77 of 78 (Estonia is
  the exception) — the base of a fleet piece on open water off that
  province's OWN shore: the nearest province to the point is the province
  itself, the point is at most 40 px out, and the piece fits on water (hull
  + sail count + the blockade glyph beside it; a narrower core box where the
  water is tight). The shipped scenario's yards moor first, then the rest
  (fewest mooring spots first), each at least 40 px from the others.
  Measured on the stdlib decode: every anchor strictly nearer its own
  province than any other (worst margin 0.48 px), at most 39.4 px offshore;
  all 16 yards carry at least the ship's core on water (14 the full box;
  London and Provence the core only — no wider water lies off their shores),
  and no two yards closer than 51 px.
- **The map draws the fleet there** (`map_renderer_base.gd`): the loader
  reads `port_anchor` into `province_shapes`; `_fleet_anchor` places the
  piece (the old centre offset is the fallback for a map without anchors);
  the blockade glyph sits beside the ship (`PORT_GLYPH_BESIDE_SHIP`).
- **An old save comes ashore on load** — `save_manager.load_game` calls
  `world_state.reconcile_saved_registry_corrections`: on a registry world
  (the all-or-nothing scope `_reconcile_saved_adjacency` argues for) it
  re-applies `SAVE_COAST_CORRECTIONS` (the three flags — TARGETED, because
  `is_coastal` is also a `region_overrides` field a mod may author and a
  blanket reconcile would overwrite it) and swaps any retired yard in a
  fleet record for its replacement (`naval.RETIRED_DOCKYARDS`, authored order
  kept, never doubled). Both tables duplicate the data on purpose and are
  drift-pinned (the EB-2 `OVERSEAS_INCOME_BACKFILL` idiom). `from_scenario`
  never runs it — its regions are injected fresh.
- **THE ADMIRALTY opens with its orders.** The "Orders to the Admiralty"
  block rendered at the bottom of the tab, below the Blockade Board, the
  Crossings and both sets of gate terms; it now sits directly under the
  fleet lines (`strategic_ledger._render_admiralty_block`).
- **The expedition's road is buttons** — `naval.expedition_road_chips` rides
  the report as `expedition_chips`, the NEXT step in the order a player takes
  them, each the same typed command the terminal takes and enabled by the
  same gate the executor applies:
  - a corps is ready → up to four **"Land X in Y"** buttons (enemy shores
    first, then the quoted odds, then the nearest), with the map for the
    rest;
  - else a corps under the lift stands away from a yard → **"X, march to
    Y"** to the yard with the shortest road the road law accepts (the
    executor's own `issuance_road_refusal` is asked);
  - else → **"Commission X (price)"** — the cheapest bench marshal the gate
    would pass with his price in hand, DISABLED with the gate's own refusal
    when the treasury cannot pay yet (the 1805 boot: *"Commissioning Oudinot
    costs 3,500g — the treasury holds 800g."*).
  The gate is asked, never copied: `recruitment.check_commission(...,
  treasury=)` is a counterfactual over the ONE rule, and
  `cheapest_commission_if_funded` reads it.
- **FA-D16 reaches its last two surfaces.** The expedition term said "march
  Napoleon (10,000) to a yard" at every 1805 boot — the Guard is the only
  French corps under the lift — and the region panel's withheld landing
  chip said "march one there". Both now read ONE sentence
  (`naval.no_small_corps_line`): the Guard is under the lift and the Emperor
  does not sail; a new marshal's 5,000-man corps is the road. The march
  buttons read the same `_small_corps` source.
- **The lift counsel names the price** (`marshalate_road`, lever
  `THE_LIFT_COUNSEL_NAMES_THE_PRICE`): when no commission is affordable it
  names the cheapest one and what the treasury holds, instead of falling
  silent at exactly the moment the player asked why nothing could sail.
- **The words teach a landing that can sail.** The help and two executor
  refusals taught `land Soult in Munster` — Soult's 30,000 are twice the lift,
  so the example always failed. They now teach `land <marshal> in <province>`
  and point to the Admiralty; the help's Admiralty header says every order
  under it is a button there. The help writes the form UNQUOTED, the help's
  own convention for a form with a slot in it (the `/debug` block): every
  quoted string in the help is parsed as an order by the CX-3 manual census,
  and `<marshal>` is not a marshal. The line also says a corps may embark from
  a foreign shore, which the executor has always allowed. The commission
  refusal gained thousands separators to match the button beside it.
- **Docs corrected where they said the flag is never read** — `naval.py`'s
  module docstring (nine readers), `fleet_pieces` (the order is
  alphabetical, per §17.1), `MODDING_FORMAT.md`'s navies row; `MAP_IMPLEMENTATION_PLAN.md`
  DEF-6 and DEF-8 record the moves.

### 18.2 Driven, not read

- `tools/nui_map_capture.gd` (the real `map.gd`, headless): every fleet
  hitbox's base resolves to its yard's registry `port_anchor`.
- `tools/nui2_admiralty_harness.gd` (NEW — the real `strategic_ledger.tscn`
  fed real `GET /ledger` payloads, opened on the Admiralty book): the orders
  sit above the report, the boot prices the commission without linking it,
  a ready corps is offered its landings. Named in `godot_parse_check.gd`'s
  TOOL_SCRIPTS.
- The CN-4 idiom on the road's four boards (boot, funded, raised, ready):
  every expedition button's command sent through `/command` — an enabled one
  acts, a disabled one is refused.
- Evidence: `docs/audits/NUI2_FLEETS_AT_ANCHOR_{CHANNEL,BALTIC,IBERIA}_2026_09_24.png`
  (crops of a windowed capture of the real map — the Royal Navy off
  Cornwall, the Dutch fleet off Friesland with its blockade anchor, the red
  anchors off Normandy and Brittany; the Danish, Russian (Livonia) and Swedish
  fleets; Spain off Galicia, France off Bordelais, Portugal off Lisbon) and
  `docs/audits/IQ10_LEDGER_BOOT_ADMIRALTY_2026_09_24.png` +
  `IQ10_LEDGER_ADMIRALTY_READY_2026_09_24.png` (+ `_X2`), against yesterday's
  `IQ10_LEDGER_BOOT_ADMIRALTY_2026_09_23.png` where the orders were below the
  fold.

### 18.3 Measured, and what it means

`BASELINE_SERIES` and M1–M7 are **byte-identical**. That is a fact about the
harness, not proof the change is inert: the 40-turn ambient run never lands
at, builds at or supplies through a moved yard or a corrected province (its
expeditions go to Lisbon and Corsica). The new data is live in it — the run
logs Friesland 24 times and Amsterdam never. On a played board the moves do
act: Normandy is now a French build site and a British capture there grants
a yard; Flanders, White Russia and Volhynia no longer offer a landing or take
shore supply; Holland builds at Friesland; Russia at Livonia.

**One counterfactual arm DID move, and it is re-recorded with its cause
measured.** `tests/test_wo_slice10_enemy_direction_gate.py` runs the ambient
board a second time with the WO-13 gates DOWN, to keep the defect those gates
fixed on the record. On that arm the AI plays differently, and
Britain's Paget sails from London on turn 16. He used to land at **Flanders**,
the province the map draws inland. He now lands at **Provence**. The board
forks there, and four of that file's pins moved:
- the collision counts, 28 + 7 → 40 + 7;
- the pairs: `Bern` now collapses onto Brunswick, because Bernadotte is
  Austria's prisoner by turn 25, and `Champagne` and `Maine` return;
- the ungated threat series, forking at index [17] (36 → 35);
- the ungated cooldown writes, 28 → 40.
The attribution was measured in hash-pinned children, reverting the NUI-2
data IN THE CHILD one change at a time. Reverting Flanders' flag alone
reproduces every old figure. White Russia's and Volhynia's flags and the
three moved yards are inert on that arm. The gated arm is unchanged: it
still equals `BASELINE_SERIES` and still writes 5.

**Pins flipped consciously, each with a dated note in its file:**
- `test_fa_slice17_p2a_…::test_the_road_names_the_cheapest_commission_…`
  asserted the lift counsel fell SILENT at the 1805 boot. It now names the
  price. The old reading is kept behind the lever in a new sibling test.
- `test_naval_ui_clarity.py`, two pins. They asserted "march … to a yard"
  and "march one there" at the boot, which was counsel to embark the Emperor.
  Each now pins the one sentence at the boot, plus a second arm where the
  march advice is true: Soult reduced under the lift.
- `test_nui_the_admiralty_on_the_map.py`: Russia's senior station is Livonia,
  not Estonia.

Not a flip: the CX-3 manual census went red on the first draft of the help
line. That draft quoted `"land <marshal> in Munster"`, which is not typable,
and the unquoted form above fixed it.

### 18.4 Recorded, not built

> **✅ BUILT October 19, 2026** (DDB-X6; §17.3's note). **⚑ October 14, 2026:** see §17.3's note — the alerts are DDB-X6 (Pre-Deploy S13b part 4); the rest stays an idea with its home in `ROADMAP.md` §"Where the future work lives".

- **DEF-14 "The Names Match the Map" — ✅ LANDED the same day** (September 24,
  2026; record `MAP_IMPLEMENTATION_PLAN.md` DEF-14): nine provinces renamed so
  each name sits where the art paints it — Bergen → Jutland, Oslo → Schleswig,
  Jutland → Holstein, Dalarna → Scania, Scania → Stralsund (Sweden's yard),
  Gothland → Norrland, Norrland → Uleaborg, Toledo → Cartagena (Spain's second
  yard), La Mancha → Andalusia. The yards did not move. One display change
  follows from the alphabet: the senior yard (§17.1) is alphabetical, so
  Spain's fleet piece is now drawn off Cartagena instead of off Galicia (the
  NUI-2 captures above predate it). The Low Countries (Amsterdam inland,
  Holland's and Hanover's provinces interleaved) are DEF-15.
- **London's and Provence's blockade glyph** may touch the coastline — no
  water wide enough for the full piece box lies off either shore; the ship's
  core is on water. Re-open if a player reads it as a land marker.
- **Fleets drawn AT SEA** (a blockading fleet on the water it covers) stays
  §17.3's recorded item — the piece now rides at its yard's anchor on the
  water, which is where a fleet in port belongs.

**Tests:** `tests/test_nui2_the_fleet_rides_at_anchor.py` (44 — the registry
against the art through the stdlib decoder, the yards, the validator both
rules and both paths, the save migration, the Admiralty's buttons and their
census, the gate's counterfactual, the words, and the two DRIVEN classes).
**Sweep `tools/_sweep_nui2.json`: 31/31 killed, 0 INERT, 0 BROKEN at close.**
The first run found one INERT pin: the positive price test set the lever it
was meant to catch, and it now reads the shipped default. It also found one
BROKEN mutation. Holland's yard put back at Amsterdam stops every module
importing, because `backend/main.py` boots the default scenario at import and
the validator refuses it. That is the guard working, which a sweep cannot
score. The claim is carried by NUI2-5 (the rule removed), and the slot now
pins Flanders staying a camp. NUI2-31 disables the mooring rule. Adding that
rule turned NUI2-2 (Russia's yard put back at Estonia) BROKEN in the same way,
because the boot now refuses it. That claim is carried by NUI2-31, and the
slot now pins Livonia's mooring against the art. Godot parse harness EXIT=0;
the map capture 0 `SCRIPT ERROR`.

## §19. SR-5b "THE SECOND ROAD AT SEA" — the expedition's levers and the naval yard (landing record,
## September 28, 2026 — Score Mandate Chunk 5; rules `SYSTEMS_REFERENCE.md` §77)

**What landed.** (1) **AAR-D7** — the expedition names the levers that move its odds: `expedition_odds_levers` re-asks
`expedition_slip_odds` with one thing changed (a won diversion first, a 5,000-man corps, the fleet at the readiness it climbs
toward, ten more sail, an ally's squadron), names only the roads this court can take and only when they move the odds by 2 or
more, and `levers_line` prints the same sentence on the confirm, the region panel's landing chip and THE ADMIRALTY's land chips.
(2) **NV-D9 BUILT** — the naval yard (§10, §13.3 amended): 1,200g, 4 turns, one admin action, at most two per court, at a coastal
city of its own with a mooring; a SITE (keels, embarkation) and never a rate or a port; the AI raises one at P1.81 when its navy has
lost every yard. (3) **NV-D3 STRUCK** by the user's ruling. (4) **SR5B-1**, found playing the evidence arm — a refused order no
longer destroys the marshal's standing order.

**Measured.** `BASELINE_SERIES` and M1–M7 byte-identical with every lever up, with the reason counted: on the 40-turn ambient board
the yard rung is asked 447 times and never finds a navy without a yard (0 orders), and no expedition quote is asked (the levers
ride the player's surfaces only). The landing-options payload with two corps at a yard: 2.6 ms before, 15.8 ms with the levers
unmemoised, 3.4 ms memoised (exact — every row re-asked directly).

**The standing DEF-5 evidence — played** (memo `docs/audits/SR5B_SHUT_OUT_ARM_2026_09_28.md`; six archived arms
`sr5b-{accept,decline}-{historical,ulm,austerlitz}`, script `tools/playtest_scripts/sr5b_shut_out.json`). France declares war on
Portugal and the Papal States, Soult marches on Lisbon, Massena on Rome, the rest of the army fights Austria.

- **The A2 sue-path is played:** Britain proposes an armistice while losing on **turn 8 on six arms of six** (war exhaustion 74–77) *(T0-D, November 7, 2026 — GR-18: on the final tree this offer no longer comes on the shut-out arm. Its cause was Paget's capture at T7 (Soult at Aragon), which dropped Britain's war score under her P1 threshold; the drifted script no longer stages it (Paget lands at Lisbon at T3, the T7 attack falls to a clarification), and exhaustion alone cannot sue — at WE 81 her threshold reads −64 against a war score near 0, the break-ranks clause only frees her from the league. The war ends at T13–14 by the league's settlement letter. The arm's re-stage: `BUG_FIXES.md` GR-66, owner T0-I.)* —
  and again on turns 14–24 when refused or when the war resumes — no soldier crosses to Britain. The Continental System contributes
  little to it: the closure reached tier 1 (≥40%) and never tier 2; the war's own tick (+8 a turn) carries Britain to the table.
  Anchor A2's "≥80% closure" is not reachable in play (peak 50%).
- **The SHUT OUT reading never held** in 240 played turns. Its closure term was met exactly (13 of 26) on three arms — Lisbon and
  Rome in French hands, or Lisbon in Spain's — and every time a British corps stood on the Continent (Wellesley, Moore, Paget,
  Shrapnel): Britain's descents land where the System bites, in Portugal. Routed as a design question, `DESIGN_REFINEMENT.md`
  SR5B-D1 — **RULED September 28, 2026: keep the rule, name the corps** (`SYSTEMS_REFERENCE.md` §80.1: the Congress price, the
  lapse beat and THE ADMIRALTY's System line name the British corps that keep the Continent open, fog-honestly).
- **At peace the System closes nothing** — `closure_against` counts the ports of courts at WAR with Britain (and vassals, members,
  conquered capitals), so every accepted British armistice drops the closure from 10–13 of 26 to 0–5. Working as designed (the
  System was a war measure); recorded so a reader of the arms is not surprised.

## §20 SF-NAV-1 — the strangulation, played (Score Finish Step 6, October 4, 2026)

The DEF-5 evidence SR-5b left owed — SHUT OUT had never held on a played board — played on the benchmark's new arm `NAV1-H/A/M` (`tools/playtest_scripts/sf_nav1_strangulation.json`; probe `tools/sf_nav1_strangulation_probe.py`; memo `docs/audits/SF_NAV1_STRANGULATION_2026_10_04.md`). **SHUT OUT holds for the first time:** historical turn 11 (14 of 26 ports), marengo turns 13–15 (13 of 26), with Britain's whole bench taken in Portugal and Lannes holding the Normandy beach against Moore's crossing. **It never holds through a sitting:** Spain's war with Britain ends on turn 16 on every seed by the exhausted-pair exit and the closure falls to 10–11. **Anchor A2 (≥ 80% closure) is unreachable** — tier 2 (60%) is never reached, peak 14 of 26 — and **goes to the user** (`SCORE_FINISH_SPEC.md` §6 row 17, owner row `DESIGN_REFINEMENT.md` SF-NAV-1-D1; recommended: the Tilsit clause on a separate peace). **Why Britain sues:** on turn 8 on every seed, at war exhaustion 70–79, from the war's own +8 a turn; the System adds at most +1 (tier 1). Found in passing: SF6-X1 — a confirmed expedition now ends the corps' standing order (`naval_executor.SAILING_ENDS_THE_STANDING_ORDER`). The descent arm was re-staged (SF-V6): it lands 5,000 at Munster from the Normandy yard on loop 5 and takes the province.

**The A2 anchor, ruled (Step 7, October 4, 2026; gate record `SCORE_FINISH_SPEC.md` §6.6, FOR USER CONFIRMATION):** option (a) — **the Tilsit clause on a separate peace** (`continental_system`, "joins the Continental System", no alliance; priced 0.2 harshness / −10 acceptance, +10 alarm), the System's missing exit (a member at war with France leaves it, as a named beat), and A2 re-anchored (§7). The research first played the conquest road the Step 6 arm never tried — Lisbon, Rome, Naples, Vienna and Hanover — on the three seeds (memo `docs/audits/SF_NAV1_D1_THE_A2_ANCHOR_2026_10_04.md`): peaks 10–13 of 26, SHUT OUT held at most 3 turns and never after Spain's exit; Vienna was not taken on any seed and Hanover fell to Prussia on two. The build is §21's.

## §21 The Tilsit clause — built and played (Score Finish Step 7 slice 4, October 4, 2026)

The A2 anchor's ruling (`SCORE_FINISH_SPEC.md` §6.6, FOR USER CONFIRMATION) built as contracted: a separate peace may carry `continental_system_join` — "joins the Continental System", no alliance — on a court the Emperor has beaten, through ONE membership write and ONE predicate, priced 0.2 harshness / −10 acceptance / +10 alarm, with the System's missing exit (a member at war with France leaves it) and THE ADMIRALTY naming the members (rules `SYSTEMS_REFERENCE.md` §93.5). **Played on the benchmark's new arm** `tools/playtest_scripts/sf_nav1_tilsit_road.json` (benchmark `NAV1T-H/A/M`) (evidence `docs/audits/playtest_digests/sf7s4-tilsit-{historical,austerlitz,marengo}/`): **historical** — Russia signs on turn 12, Austria on turn 13; SHUT OUT holds **turns 14–30, 17 consecutive turns**, peak **16 of 26 (tier 2, reached for the first time)**; Austria is drawn back to war by the next coalition on turn 20 and the line holds through its exit (16 → 15). **austerlitz** — Russia turn 12, Austria turn 13; peak 16 (tier 2) on turn 14; **SHUT OUT never** — British corps stand on the Continent all 30 turns: Moore lands 25,000 at Guyenne by turn 10 and campaigns in France's south-west (Bearn, Cartagena, Guyenne, Maine) with Wellesley and Shrapnel, and after Austria's separate peace Austria's closed frontier (Champagne, Burgundy and Berry — the status-quo peace left them to it) refuses every French march toward him (SF7-X7); Russia is drawn back to war on turn 17 (closure 13 → 11) and re-signs on turn 24. **marengo** — Russia turn 12, Austria turn 19; peak 16 (tier 2) on turns 13–15; **SHUT OUT never** — 13 of 26 holds turns 16–21 while Shrapnel stands with the Austrians (Hungary, Vienna), and the turn he is gone (22) Russia's return to war takes the closure to 11. The attribution, every seed: the next coalition forms 5–9 turns after the separate peaces (each signing adds the System's +10 alarm) and draws a signatory back to war, and the exit takes its ports — historical held because it had three ports of margin over the line; the other two did not. The 50% line is not tuned (§6.6). **A2 as re-worded (§7) is met on 1 of 3 seeds, not the 2 the anchor asks** — back with the user (`SCORE_FINISH_SPEC.md` §6 row 17, owner row `DESIGN_REFINEMENT.md` SF-NAV-1-D1). The System's tier 2 (16 of 26) is reached on all three seeds for the first time. **The NAV1 re-read** (Step 6's arm, unchanged; archive `docs/audits/playtest_digests/sf7s4-nav1-reread/`): historical 11 of 26 / never, austerlitz 12 / never, marengo 14 / turns 12–15 (4) — **identical on the pre-slice tree `c5ef3a60`** (slice 4 is inert on it: the System is empty all game). Step 6's own table (14 / turn 11; 12 / never; 13 / turns 13–15) reproduces exactly at slice 2's commit `b127e41e`, and historical already reads 11 / never at slice 3's `ee743a3c` — slice 3's field read moved this arm's battles.

## §22 Row FUN, Session FUN-5 — the sea made plain: four seas, seven straits crossed like rivers, a fleet that counts only in its own seas (December 12, 2026; rules `SYSTEMS_REFERENCE.md` §250)

The November 25 review (`GAMEPLAY_REVIEW_2026_11_25.md` §5, the FUN-5 row) found the sea the most confusing part of the game: Britain's blockade shut the Bosphorus, a sea where she had no ship (FUN1-11), and an army crossed a strait a few hundred yards wide only by a landing. FUN-5 amends this spec in four places, by the plan the user approved with his three answers ("Redraw the city into Europe", an attack across an open strait "Like any attack", Messina "Yes, a strait"); nothing else here moves.

- **§4.1, the crossing gate — the straits.** Seven straits — the Bosphorus (Constantinople–Anatolia, after the city's redraw into Europe), the Dardanelles (Rumelia–Anatolia), Messina, Gibraltar, Bonifacio, the Sound and the Belt — are land links crossed like rivers. A strait is closed to an army while the enemy side that sails its sea has more fighting strength there than the army's side (an ally or a vassal at four-fifths; a tie is open; the fleet's posture and the Descent's window do not matter — `seas.strait_verdict`, reached through `naval.crossing_check`). Otherwise it is a march: no landing, no odds, no shore rule, and an attack across it is like any attack. The long crossings stay voyages and keep every rule of §4.1 save which fleets count. One gate holds both sides (golden rule 5).
- **§3.1 and §4.1, coverage — a fleet counts only in its own seas.** Four seas: the Atlantic and the North Sea, the Baltic, the Mediterranean, the Black Sea (the Sea of Marmara is the Black Sea's; the Kattegat, the Sound and the Belt the Baltic's). A fleet sails the seas of every dockyard its court holds right now (a yard taken is a sea lost and the taker's gained; a raised yard takes its province's sea) and its authored `stations` — the scenario `navies` key (`MODDING_FORMAT.md`): Britain's Mediterranean (Gibraltar and Malta) and Baltic (1807–12: Copenhagen, then Saumarez's squadron). It counts at full strength in each sea it sails (ships are not split) and nowhere else — at a strait, on a voyage (`_fleet_covers_link`, `covering_fleets`, `combined_effective(sea=…)`) and at a landing (`fleet_reaches_shore`) alike; a fleet battle is fought in the seas both fleets sail (`_battle_seas`). Britain keeps no Black Sea station, so she never closes the Bosphorus (FUN1-11, closed).
- **§4.2, the blockade, is unchanged:** it prices trade, not crossings.
- **§5.3, the Descent's window,** opens voyages only: a strait's rule reads its sea's fleets, not the watch a diversion halves, so the window never names a strait (FUN5-74), and its words are "the crossings", never "the Strait" (FUN5-60).

**The seams** (`tests/_fun5_seams.py`): `seas.the_straits_are_crossed_like_rivers()` (down: a strait is judged as a voyage again) and `seas.a_fleet_counts_only_in_its_own_seas()` (down: every fleet counts in every sea — FUN1-11 again); both ship up. **The Sea view**, the map's fifth: a plate on each sea saying who holds it against France and with what; each strait's mark in every view; every closed crossing's hover names its sea, the fleet and a way through. **The record** (`SYSTEMS_REFERENCE.md` §250.5): in ten forty-turn campaigns, 552 closed strait verdicts, each by a fleet that sails the strait's sea, and no army across a closed strait; the staged arm (the Porte's army in Anatolia across the Bosphorus and the Dardanelles, twenty seeds) — France's fleet in both seas: no crossing in 294 verdicts; France's fleet sunk: a crossing on all twenty; France's provinces at turn 40, 28 / 28 / 28, the seams down and up. **Open:** FUN5-39 — 25 naval sentences still count ships as "sail", homed at S16's head (`BUG_FIXES.md`).
