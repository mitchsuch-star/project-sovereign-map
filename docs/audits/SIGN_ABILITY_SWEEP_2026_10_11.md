# The Sign-Ability Sweep — DD-1 S6, the first instrument (October 11, 2026)

*Pre-Deploy S6, `docs/PRE_DEPLOY_PLAN.md` §3.1 "The instrument" 1. Tool
`tools/sign_ability_sweep.py`; records `docs/audits/dd1/sign_ability_<ARM>.json`;
pin `tests/test_dd1_sign_ability_sweep.py`; rules `SYSTEMS_REFERENCE.md` §106.1;
rows `BUG_FIXES.md` §DD-1 S6 (DD1-1 … DD1-4). Nothing fixed — the slice measures.*

## What was measured

On every diplomacy arm the driver runs (`tools/score_run.py`'s own argv: FC, OP,
VOLTE, CONG, PRESS, REACH-AAR) and on three fresh seeds of the commanded
40-turn script (`dd1-one`, `dd1-two`, `dd1-three`; the four-turn `dd1-quick` is
the pin's live arm), every surface that shows an answerable letter, an enabled
chip, a priced Congress row, a counsel line or a settlement verdict was
dry-run through the REAL ratifier at the moment it was shown — the accept
road itself on a clone of the world (`WorldState.from_dict(world.to_dict())`,
the save road, 6 ms a clone), never a second implementation of its rules.

| surface | the moment | the promise | the oracle |
|---|---|---|---|
| letter | `DialogueManager.push` (arrived) and `_promote` / `activate_mailbox_item` (shown) | an accept-shaped option on the letter | `handle_diplomatic_dialogue_response(option)` on the clone, chased through the settlement confirm or the paradox alert it opens |
| chip | the top of `TurnManager.end_turn` (the board the player saw all turn) | a `propose_*` row with `available: True` | `_ratify_treaty` on the clone, France proposing |
| counsel | the same | a hint naming a treaty type | the same |
| congress | the same | a row with a `peace` lever | the same |
| settlement | the same | the preview's `carries`, and the confirm's own Ratify button | `propose_white_peace` + `confirm_settlement` on the clone |
| real | the live world | — | `_ratify_treaty` and `ratify_settlement_confirm` as the driver clicked |

Two counts: **A** "shown as signable, refused when signed" and **B** "refused
without naming the clause" — a refusal is *named* when its message matches
one of the ratifier's own shapes, the settlement display layer's words
(`SETTLEMENT_DISABLED_REASON_DISPLAY`), or the petition's own refusals; a raw
snake_case code in a player-facing message is *unnamed* by definition.

## The reading

```
arm              shown letters  real    A  A-dry  A-real    B  asked  err  A by surface
CONG                79      10     3    0      0       0    0      2    0  {}
FC                  39       9     2    0      0       0    0      0    0  {}
OP                 215      45    18    3      3       0    1      3    0  {'letter': 3}
PRESS               68      23     8    1      1       0    0      2    0  {'letter': 1}
REACH-AAR          500      65    21    3      3       0    1     17    0  {'letter': 3}
SEED-dd1-one       450      32    15    0      0       0    0      2    0  {}
SEED-dd1-three     520      30    11    0      0       0    0      2    0  {}
SEED-dd1-two       451      36    14    4      4       0    0      2    0  {'letter': 4}
SEED-quick          65      12     8    0      0       0    0      0    0  {}
VOLTE              443      28    14    0      0       0    0      2    0  {}
TOTAL                                  11                   2
```

- **2,830 promises read; 2,287 chips, 253 Congress rows and 0 counsel lines
  dry-signed — every chip, every Congress row and every counsel line the
  five polled surfaces showed, the ratifier would have signed.** The counsel
  (`_recommend_action`) never named a treaty type on these arms (its hints
  on a war arm are "Propose peace with X" only when the war score is past
  ±20, which the arms' wars never reached before the table settled them).
- **The settlement preview and its confirm agree** on all 148 rows: where the
  preview did not carry (`Settlement legitimacy`, `no_direct_war_score_for_
  covered_enemy`, the one-on-one war), the confirm offered no Ratify; where
  the arms' letters opened a confirm, it ratified (30 of 32 `asked` rows).
- **A = 11, every one a LETTER.** The table said yes and the treaty said no
  on exactly four shapes:
  1. **The ally petition cannot be granted from the letter** (OP t7, REACH-AAR
     t7 — Bavaria and Spain, `ally_settlement_petition`, option
     `grant_ally_petition_clause`): *"The settlement table for this war is not
     open in authoring, Sire. Open the settlement (Return to Terms if under
     review), then answer the petition. Opening the settlement for Austria now
     — the petition waits in the mailbox."* At the letter's second showing the
     grant opens the settlement editor in PROPOSE mode, whose own Ratify is
     withheld with the raw code `no_direct_war_score_for_covered_enemy`
     (`ratify_blocked_reason`, which `proposal_confirm_popup.gd:643` renders)
     — **the B count's two rows.** → DD1-1.
  2. **The client petition's Grant is enabled for a province already given**
     (PRESS t28, Holland, a `client_petition`): *"Brunswick was given elsewhere
     by our own hand — it cannot be ceded to Holland. The petition stands until
     the turn ends, and a lapse is a refusal."* The petition's `enabled` is
     re-derived on read (`mailbox_payloads.py`), yet the grant refuses. → DD1-2.
  3. **A settlement offer for a war France does not lead** (SEED-dd1-two t28,
     Austria, `incoming_settlement_offer`): *"Only the war leader can settle
     this side."* — SFR-B1 reproduced by the instrument, at arrival and when
     shown. → cross-referenced on SFR-B1.
  4. **A settlement offer for a one-on-one war** (SEED-dd1-two t33, Austria):
     *"Use bilateral peace or armistice for a one-on-one war."* — the emitter
     sent a whole-war letter the settlement road refuses by its own
     eligibility gate; SF-V5's dry run reads the per-court table, not the
     one-to-one gate. → DD1-3.
- **A-real = 0 and no real sign by the player was refused on any arm**: SF-V1 /
  SF-V5 withhold the bilateral letters the table refuses, so the driver's
  clicks never met the ratifier's no. The eleven are letters the SF-V1 guard
  does not govern (petitions, settlement offers).
- **One more found in passing** (not an A row — the surface promised nothing):
  a white peace proposed WITH a `war_id` on a war that has become one-on-one
  refuses with *"This war changed while the review was open"* on a fresh
  propose (`settlement_helpers.resolve_or_backfill_war_instance_for_settlement`
  :1978-1982 returns `war_state_changed_since_open` for a requested war whose
  pair sides no longer match) — the clause is the wrong one; the preview
  beside it says `one_to_one_war`. → DD1-4.

## The done-when

§3.1: *the sign-ability sweep reads 0 on every committed arm and three fresh
seeds.* **NOT met: A = 11, B = 2.** The pin asserts it NOT met so it is
re-seated on purpose when Step 2's `can_sign` verdict lands; the committed
counts are lower-only per arm.

## How to re-read

```
.venv/Scripts/python.exe tools/sign_ability_sweep.py                 # every arm + the seeds (about a minute, 5 in parallel)
.venv/Scripts/python.exe tools/sign_ability_sweep.py --summarize     # the table from the records
.venv/Scripts/python.exe tools/sign_ability_sweep.py --quick         # the pin's live set
```

## The re-read — DD-1 S7 Slice B, `can_sign` (October 11, 2026)

*The ONE verdict (`treaty.can_sign`, `SYSTEMS_REFERENCE.md` §108) read by
every surface and the ratifier; the instrument re-run as it stands — not a
regex, not a surface read, not a moment changed. Landing record
`PRE_DEPLOY_PLAN.md` §3.1 "DD-1 S7 landing record, Slice B".*

```
arm              shown letters  real    A  A-dry  A-real    B  asked  err  A by surface
CONG                79      10     3    0      0       0    0      2    0  {}
FC                  39       9     2    0      0       0    0      0    0  {}
OP                 215      45    18    0      0       0    0      2    0  {}
PRESS               67      22     8    0      0       0    0      2    0  {}
REACH-AAR          497      65    21    0      0       0    0     16    0  {}
SEED-dd1-one       450      32    15    0      0       0    0      2    0  {}
SEED-dd1-three     520      30    11    0      0       0    0      2    0  {}
SEED-dd1-two       447      32    14    0      0       0    0      2    0  {}
SEED-quick          65      12     8    0      0       0    0      0    0  {}
VOLTE              443      28    14    0      0       0    0      2    0  {}
TOTAL                                   0                   0
```

- **A 11 → 0, B 2 → 0; 2,822 promises** (2,830 at the first reading — the
  eight fewer are the promises the surfaces no longer make: the ally
  petition's Grant at arrival behind a mounted editor, the client petition
  that is no longer issued for a province a sibling already named).
- **How each of the four shapes went.** (1) The ally petition (OP / REACH-AAR
  t7): at ARRIVAL the editor is the current hard stop and the instrument's
  dry run displaces it into the queue — a state the player cannot reach (the
  identity binding and the letter-book both refuse a queued petition while
  a hard stop is mounted); the verdict reads a MOUNTED editor as "back out
  first — the draft is kept" and the Grant arrives disabled with that reason,
  re-stamped at every read seam once the draft is suspended. At the second
  showing the grant's editor withheld Ratify with a hard stop whose `reason`
  key the confirm builder never read — it reads it through the display map
  now (B 2 → 0), and the arrival stamp means the instrument no longer
  dry-signs that letter at its showing. (2) The client petition (PRESS t28):
  TWO petitions for Brunswick — Hesse's by the Congress's summons, Holland's
  by the end turn; `petition_subject` skips a province a sibling's standing
  petition names. (3) SFR-B1 and (4) DD1-3 (SEED-dd1-two t28 / t33): the
  emitter reads the settlement road's eligibility gate before the carry; the
  letters are no longer sent, no cooldown spent.
- **The done-when of §3.1 — MET.** `tests/test_dd1_sign_ability_sweep.py`
  re-seated: the caps zero per arm, `(0, 0)` asserted, the four S6 clauses
  asserted gone from the refused letters, the live quick set matched to its
  re-recorded record.

## Re-recorded quick arms — S14D-X12 (October 23, 2026)

Pre-Deploy S14d part 1b made the Cabinet's PEACE branch emit the `propose_vassal` row DISABLED with the emitter's reason (it was absent, so a typed ask opened a 3-DP confirm that failed only at send). The instrument records a present-but-unavailable chip as `chip:not_shown`, so the quick arms moved and were re-recorded with the row named: **FC `chip:not_shown` 8 → 30 (+22, every one a `propose_vassal` chip at a court at PEACE)**, **SEED-quick 35 → 67 (+32, the same rows across its four turns)**; every other verdict identical, `shown` unchanged (45 / 77), **A = 0 and B = 0 on both** — the promise the instrument guards is untouched. `tests/test_dd1_sign_ability_sweep.py::TestTheInstrumentLive` re-seated on the new records.

## Re-recorded quick seed arm — row BA, BA-1 / WS-11 (November 14, 2026)

WS-11 made a battle's dice the campaign's wherever the game server holds the campaign on a rolled seed. The driver posts `/new_game`, so the sweep's `SEED-*` arms are such campaigns and their battles no longer draw from the ambient stream. `SEED-quick` (seed `dd1-quick`, four turns) moved by one treaty: `real:signed` 12 → 11 and `congress:signed` 11 → 12, every other verdict unchanged, A 0 and B 0. Proof of cause: with the seam held down (`campaign_variance.the_battle_dice_are_seeded` → False) the committed reading returns row for row; with it up two runs agree row for row. `FC` (the `historical` seed) is unchanged row for row. `sign_ability_SEED-quick.json` is re-recorded; `tests/test_dd1_sign_ability_sweep.py`'s live quick set matches it.

The whole sweep was run once on the same tree as a reading, not a re-record: ten arms, 3,405 promises, A 0, B 0, no errors. The nine other committed records date from November 8 and already differ from today's tree on every arm but `FC` — the Concert's later sessions moved those world-lines without re-recording the long arms — so they stand as dated readings, and the live pin keeps the quick set current.

## Re-recorded, all ten arms — row FUN, FUN-3 goals (November 27, 2026)

FUN-3 pays France gold when a goal on the 1805 ladder is met (`goal_ladder`, `SYSTEMS_REFERENCE.md` §242), and gold is what a court's counter-offer and an allegiance bid read. The live quick set moved by one promise: `SEED-quick` `chip:signed` 58 → 59 and `chip:not_shown` 65 → 64 — the bid for Saxony's allegiance on turn 2 ("The chest holds 87 gold, Sire — not the 100 the bid names") becomes affordable once "Beat Mack" has paid its 2,000 gold on turn 1's night, and the ratifier signs it. Some chips also read "Doubtful — may counter" / "Uncertain — a counter is likely" where they read "Doubtful" / "Uncertain": with the reward in the chest the real counter generator finds a counter France can pay (`get_likelihood_descriptor`'s `counter_constructible`). `FC` keeps every verdict (Ney beats Mack in its turn-1 battle, so the reward pays in that order's reply and the same words move). Proof of cause: with the seam held down (`goal_ladder.goals_pay_their_rewards` → False) `FC` and `SEED-quick` return their committed readings row for row; with it up two runs of `SEED-quick` agree row for row.

The whole sweep was then run on the same tree, both ways, and all ten records re-recorded from the tool's own run (row OC had last re-recorded all ten on November 18, 2026; the sessions since then moved the long arms' world-lines without re-recording them):

```
arm              committed  goal pay off  goal pay on    A  B  err
CONG                   157            97           97    0  0    0
FC                      46            46           46    0  0    0
OP                     246           248          248    0  0    0
PRESS                   69            76           76    0  0    0
REACH-AAR              529           513          513    0  0    0
SEED-dd1-one           621           511          512    0  0    0
SEED-dd1-three         631           551          551    0  0    0
SEED-dd1-two           612           519          519    0  0    0
SEED-quick              85            85           86    0  0    0
VOLTE                  617           563          563    0  0    0
TOTAL                3,613         3,209        3,211    0  0    0
```

- **FUN-3's own effect: two promises more over ten arms, both kept** — the Saxony bid above and a bid for Denmark's allegiance on `SEED-dd1-one`'s turn 3, each refused at "not the 100 the bid names" without the reward; every other verdict identical with the seam up or down.
- **The rest of the move (3,613 → 3,209 shown) is older than FUN-3** — it reads the same with no goal paying, so it belongs to the sessions after November 18 (the long arms were dated readings, as the BA-1 paragraph above describes).
- **A = 0, B = 0, no errors and no refused real sign on every arm**, both ways — the promise the instrument guards is untouched. `tests/test_dd1_sign_ability_sweep.py`'s live quick set matches the new records.
