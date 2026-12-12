# Gameplay Review 2 — the battles, and what comes after goals — November 28, 2026

> **Asked for:** "please review the fun items and before doing fun 4 deeply evaluate what can
> make this game better look at march of eagles euiv etc, and look at the battles please its
> just numbers ticking look at dominokn 4 another lowe budget game we want massive improvments"
>
> **Research only — nothing in the game was changed.** This is the review and a proposed plan
> (§6). The plan waits for your word; until then the plan of record is unchanged (next is
> FUN-4, `docs/NEXT_SESSION_PROMPT.md`).
>
> **ADOPTED November 28, 2026 by your "Yes, start FUN-B1".** FUN-B1 was built the same day
> (`SYSTEMS_REFERENCE.md` §243); what the build changed against §3 is §8 below. The text of
> the review is kept as it was written.
>
> **How it was done:** I played the first turn and a half of the 1805 campaign in the real
> game at your screen shape (5120×1440, scale 1.8) and watched two battles from start to
> finish; read the battle code; looked at the battle frames on record; and ran three research
> lanes (Napoleonic games, battles you watch, what keeps a strategy turn interesting). Where a
> web page could not be opened the claim is left out or marked.

---

## The short version

1. **You are right about the battles, and no drawing can fix it.** A battle in this game has
   no ground and no positions. It is one throw of two dice between two totals; everything on
   the screen is a story told after the result is known. Six sessions of row BA made the
   telling better (acts, dice, the day's words). The battle itself never got a field, so there
   is nothing underneath to watch. (§1)
2. **The fix is a real field.** Left, centre, right and a reserve; each corps a few blocks
   under its own marshal; the fight run hour by hour; blocks that fire, charge, waver, break
   and run; a corps that marches to the guns coming onto the field from the side its road
   comes from. Drawn as moving blocks on the survey sheet you already have — the look of the
   period's own staff maps, cheap to make, and it fills an ultrawide screen. (§3)
3. **Your part in it is the part Napoleon played:** before — who commands the left, the
   centre, the right and the reserve, and where the weight goes; during — a few points spent
   at the turning points (the reserve, the Guard, the guns, the horse). Each marshal then
   fights his wing as the man he is. That puts the game's own hook — marshals with natures —
   at the centre of its main event. (§3.4)
4. **The same illness shows across the game: it works things out well and then tells them as
   text.** In my first turn, Bernadotte hung back out of jealousy, Soult would not march
   without a written order, Murat sulked the next morning. All of it true, all of it good, all
   of it a line in a log. (§2)
5. **Row FUN so far holds up.** The clicks did what they said, the price was on the card, the
   next goal was always in view. Two finds: the first goal falls to the first click of the
   campaign, and the game tells you a battle's result before it plays it. FUN-4 and FUN-5 are
   still right, but they are trims. The battle is the massive one. (§4)

**What I recommend:** the field first (three sessions, each ending in a build you play), then
FUN-4 widened by one thing (a strip of what is coming), then FUN-5. (§6)

---

## 1. The battles — what is really there

### 1.1 What I watched

**Turn 1, the first click of the campaign.** I selected Ney, clicked Mack, pressed Send. One
action. Davout, Lannes, Murat and Napoleon answered on their own; 100,000 against 52,000. The
card had already said "the balance of force looks favorable". Twenty seconds later: Mack
routed and taken prisoner, "You won. Why: you had more men — 100,000 against 52,000."

What was on the screen for those twenty seconds, at your screen shape:

- A box in the middle third of the screen. The other two thirds stayed the map and panels.
- Four stands of wooden figures that never left their places. Ney's 24,000 and Mack's 52,000
  were each drawn as the same five figures.
- Numbers counting: "24,000 → 22,580", "FRANCE LOSSES 3,881", two bars shrinking.
- One line of words per act ("Ney's blow lands harder: Bravest of the Brave"), two dice, and
  the sentence "Ney rolled 6, +1 skill = 7 … the roll added +0% to the attack".

That is numbers ticking. The pieces do shift a little and topple at the end, but nothing on
the table goes anywhere.

**Turn 2, a big battle with choices.** Archduke Charles attacked Masséna at Milan and "the
day hung", so the battle waited for me with a menu: counter-attack (1 point), dig in (+9%),
send another corps, wait, retreat, let Masséna decide. I pressed counter-attack. The game
threw the same dice again — this time in Tyrol's mountains (+25% to him), with Ney pulled in
from Franconia. The choice is real. But it is a choice between numbers on cards, not a move
on a field.

### 1.2 What the code does

Each of these was read in the code (file and line in the audit lane's record; the main ones
checked by hand):

- **One throw decides a battle.** `CombatResolver.resolve_battle`
  (`backend/game_logic/combat.py:320`) runs once: two dice plus the attacker's skill, turned
  into a small multiplier on a formula of strength, morale, ground and stance. No rounds, no
  wings, no ground beyond one word for the whole province ("mountains").
- **The acts are told afterwards.** `backend/game_logic/battle_script.py` says so in its own
  first lines: display only; "every beat is made from a number or a flag the resolver already
  produced". Approach, cannonade, assault, crisis and pursuit are five ways of reading one
  result.
- **The "three seats" are not left, centre and right.** They are the lead corps, the
  Emperor's corps and the largest other one. Each seat's losses are the side's total shared
  out by head count. No seat has a fight of its own.
- **A corps is one number.** `Marshal` carries `strength` and two flags, cavalry or artillery
  (`backend/models/marshal.py:366, 697, 702`). No divisions, no mix of arms inside a corps.
- **The big battle's "day" is that same throw again**, once for each word you or the enemy
  spend (`backend/game_logic/battle_day.py`).
- **The client plays a fixed show**: 20 seconds for a big battle, 7.5 for a small one
  (`battle_acts.gd:41-42`), pieces sliding a few dozen pixels.

So the screen is honest: it shows numbers because numbers are all a battle is.

### 1.3 Two more things the play showed

- **The result is told before the battle plays.** The moment I pressed Send, a toast said
  "Goal met: Beat Mack — 2,000 gold", the war bar jumped to "winning +21" and the alarm went
  72 → 80 — while the battle box still read losses 0, Act I. The log printed GOAL MET during
  Act III. Whatever tension the dice could give is spent before the first figure moves.
- **The battle screen wastes your monitor.** An ultrawide screen is the shape of a
  battlefield. The battle uses a third of it.

---

## 2. The rest of the game — the same pattern

**What my turn was.** Turn 1: two orders (the attack, 1 action; "Ney, march to Vienna", 2
actions — three provinces away, "arrives in 3 turns"), then End Turn, asked twice. Turn 2
opened with: a tidy box of the enemy's moves (good — two lines for me, the rest folded away),
then a battle playing itself, five icons, six matters to decide, two envoys bringing gifts,
Murat asking for an audience, and about seventy new lines in the log.

**The good things in those seventy lines:**

- "Bernadotte hesitated — the I Corps weighed its own ambitions and did not march." He
  resents Ney's glory.
- "Soult awaits explicit orders and did not march to the sound of the guns." He is a
  to-the-letter man, and that is what such a man does.
- The order card warned: "Murat ranks above Ney and will resent serving under him." The next
  morning: Murat "has grown loud at the staff table about who is given the honours".
- Ney, after the battle: "They stood, Sire. Briefly."

These are the game nobody else has made. They are worked out properly, by rules, from who
these men are. And every one of them reached me as a sentence between "Supply shortage at
Franconia: Deroy loses 442 troops" and "Sweden and Russia have signed an Open Borders
Agreement".

**The pattern:** the game computes rich things and then reports them. EU4, March of the
Eagles and Dominions compute simpler things and *show* them — an army walking, a siege
ticking down, a flank giving way. The massive improvement is not a new system. It is to give
what the game already works out a place and a time you can see: first on a battlefield, then
on the map.

**One more find — the opening is a click, not a campaign.** Beating Mack is the first goal of
the ladder, and it is done by the first order of the game with no choice in it: who came, from
where and how were all settled for me. The field (§3) turns that same first minute into your
first battle plan, which is the right first minute.

---

## 3. The field — the proposal

### 3.1 What the research says

- **Dominions** (the low-budget game you named). Before a battle you place your squads and
  give each a simple order — hold then attack, fire, guard the commander; commanders get five
  scripted moves. Then the fight is worked out unit by unit, with morale and rout (an army
  that has lost half its men tests every round; at three quarters it runs), and you watch it
  as a replay with speed keys and a text box whose detail you can turn up. Reviews call the
  graphics crude; players talk about predicting and countering, with the replay as the
  verdict on their plan. **Lesson: a cheap look is fine when what you watch is the real
  fight and your own earlier choices are visible in it.**
- **March of the Eagles.** An army fights as a left flank, a centre and a right flank, each
  under its own general, with a reserve under the army's commander. A flank fights the flank
  opposite; a flank that wins turns on the centre; what a flank may try depends on its troops.
  Its preview at PCGamesN still found the player stood to one side with too little say in the
  fight to feel it. **Lesson: take the structure, and add the decision it lacked.**
- **Napoleon's Triumph** (the board game of Austerlitz). Blocks whose strength is hidden
  until contact; an attack is declared as a threat that may be a feint; reserves decide it.
  **Lesson: a Napoleonic battle is about where the weight falls and when the reserve goes
  in.**
- **Football Manager.** Dots on a pitch. The length of the highlights follows how tense the
  match is; shouts from the touchline act on the players' state of mind. **This is the
  closest thing to what you asked for on November 14 — an autobattler with an abstract hand:
  you pick the team and the plan, watch them play it as the men they are, and shout a few
  times.** Your marshals, their natures, their grudges and their pecking order are the squad.
  What the game lacks is match day.
- **Gratuitous Space Battles** (Cliff Harris, one developer). With no control during the
  fight, the planning screen and the explanation afterwards carry the game. He says of his
  first game's orders that they were "a completely opaque system that nobody understood", and
  he refuses if-then orders because they turn play into work. **Lesson: few orders, each one
  visible on the field.**
- **EU4's battle window** does one thing right: morale, not men, is what runs out. A battle
  ends when a side breaks, and "broke and ran" reads better than "lost 4,000".

Sources are in §7.

### 3.2 What a battle becomes

**The field.** Three parts — left, centre, right — and behind each army's line, its reserve.
The province's ground gives each part a feature drawn on the survey sheet (a ridge, a
village, a wood, a stream, open ground), and a feature helps whoever holds it.

**The blocks.** Each corps stands in one part of the field as a few blocks, worked out from
its men and its arm — about one block of foot per 8,000 men, horse for a cavalry corps, guns
for the guns — with its marshal's name over it. No unit-building screen; nothing new to
manage.

**The fight.** Eight "hours". Each hour, in each part of the field, blocks fire, close,
charge. A block has nerve; when it runs out, the block breaks and runs. A part of the field
is lost when its line has broken and no reserve fills the gap; the winner there turns on the
flank of the part beside it. An army breaks when its centre goes or two parts go. Fresh horse
rides down a broken army (Murat's pursuit, which today is a line of text adding 5,000).

**The rules it keeps.** The same dice, seeded by the campaign. Every bonus still read from
its one place (`marshal.py`, golden rule 1) — the field uses them, it does not invent its
own. The enemy fights by the same rules (golden rule 5). The horse, the square and the guns
already beat one another by fixed amounts; on the field those become things that happen — a
charge that breaks on a square, a battery tearing the square open.

**The direction you come from is the flank you hit.** A corps that marches to the guns from
the next province comes onto the field in a later hour, on the side its road comes from. A
corps arriving behind the enemy stands across his road — which is the rule, already in the
game, by which Mack was taken. This is Napoleon's whole art (march apart, arrive together,
fall on the flank), it needs no finer map, and it makes where your corps stood on the big map
matter in a way you can see.

### 3.3 What you see

Moving blocks on the survey sheet, the way the staff of the day marked a battle on a map and
the way animated battle maps tell history now. Blue blocks and white ones with a facing; a
thin wide block is a line, a narrow deep one a column, a tight box a square; smoke along a
firing line; a streak and dust for a charge; a broken block turning grey and sliding away
with its flag down; a marshal's name and nature over each wing; one line of words under the
field, said by the men themselves. Speed keys, click to skip, a replay. All of it flat shapes
and movement — nothing to paint.

It fills the screen. A small battle plays through in about ten seconds with no stops. A big
one runs longer the closer it is, and stops only where you have something to say.

### 3.4 Your hand

By your own rulings (the battle plays itself; you are the Emperor in every battle; a battle
has its own points and the enemy spends his as you spend yours; the full hand only in key
battles), kept as they are:

**Before a key battle — one card.**
- **Who commands where:** the left, the centre, the right, the reserve. Filled in already as
  the leading marshal would have it, so one press fights. Change it and it matters: Ney
  attacks whatever you give him; Davout holds a wing against odds; Bernadotte may come late
  or not at all; Murat will not serve under Ney without sulking, and a senior man passed over
  for the place of honour remembers it. Those rules exist today — this is where they would
  finally be played.
- **The plan:** where the weight goes (left, centre or right) and whether you attack or
  receive. Or "Leave it to Ney". The enemy chooses his the same way and neither side sees the
  other's. Berthier reads the enemy's temper for you, as he does now.

**During — the battle's own points** (two, or three under a great captain, as today). The
field stops at a turning point — a wing wavering, a corps arriving — at most three times, and
offers what a commander of the day could do: send the reserve to a wing, send in the Guard,
mass the guns on one part, loose the horse, tell a wing to hold or give ground, break off.
The marshal there answers as the man he is, and may not do as told. "Leave it to him" takes
every stop away.

**After — why.** One line that is true because the field did it: "Davout came up on their
left in the fourth hour and their line gave way."

**Small battles** play on the same field with no card and no stops. Your ruling was that a
small battle keeps its screen and simply carries no extra mechanics; it would keep that, but
its screen would look different — blocks on a field, not stands on a table. That change is
yours to allow.

### 3.5 What it costs, plainly

- **Every battle's result would come from the field, not from the one throw.** So the field
  must be tuned to give, on average, the results the game gives now, or the whole campaign's
  balance moves. The rule, written before any data: over 2,000 seeded battles, in each band of
  odds, the attacker wins within five points in a hundred of how often he wins today, and the
  losses stay within a tenth. Every standing record of a campaign (the France band, the
  forty-turn series) is then re-recorded once, with its old reading kept by name.
- **Size.** Three sessions, each ending in a build you play. Row BA took six.
- **What it replaces.** The five-act script, the three seats and the day's menu. The dice,
  the points, the key-battle bar, the survey ground, the sounds and Berthier's verdict stay.
- **The cheaper version, which I do not recommend:** keep the one throw and draw moving
  blocks acting out the result. It is what row BA did with figures. It would look better for
  a week and feel the same, because nothing you watched could have gone another way.
- **Not proposed:** a free grid with hundreds of men as in Dominions (too much to build, too
  hard to read); real counts of foot, horse and guns inside each corps; a finer map.

---

## 4. Row FUN reviewed

| Session | What my play found |
|---|---|
| **FUN-1 the hands** (built) | Every click did what it said: the chip selected Ney, Mack's piece opened the attack card with its road drawn, the card's chips were clear. Not tested by me: a real mouse on your monitor (the tool sends its clicks already scaled). |
| **FUN-2 / FUN-2b conquest with a cost** (built) | The price was on the card before the click: "A win here adds +3 to Europe's alarm (+5 more if decisive)". I did not reach a peace table. |
| **FUN-3 goals** (built) | NEXT GOAL was in view the whole time and I always knew what to aim for. Two finds: the first goal ("Beat Mack") falls to the first order of the campaign; and its toast gives the battle away before the battle plays (§1.3). |
| **FUN-4 the turn diet** (planned) | Still needed. Turn 2 opened with about seventy log lines, six matters, five icons, two gift envoys. The enemy-moves box is already the right shape. Worth adding: one strip of **what is coming** (§5.1). |
| **FUN-5 the sea made plain** (planned) | Nothing new; I did not reach the sea. Still right, still last. |

---

## 5. Beyond the battle — what else to borrow

Ranked. None is a new system; each shows or sharpens something the game already has.

### 5.1 A strip of what is coming
EU4 and Civilization keep you pressing "one more turn" because several clocks are always
running and one of them ends soon. This game knows its clocks and prints them in different
places: a march's arrival ("Vienna · 2 turns"), an envoy's offer ending, a league gathering,
land you took that will rise unless held, a truce running out, the judgement at turn 44. One
strip of small icons with a number each, on the main screen. Small; it belongs in FUN-4.
*(Landed in FUN-4, December 8, 2026 — `SYSTEMS_REFERENCE.md` §249, `coming.py`: every clock read from the
rule that ends it, each chip saying in words what it counts — "History judges in 38 turns", "Ney reaches
Vienna in 2 turns", "Austria's letter lapses when this turn ends"; every clock ended on the turn it said.)*

### 5.2 Never tell the end before the show
Hold the goal toast, the war bar, the alarm and the log's lines until the battle has been
watched or skipped (§1.3). Small; it rides with the first field session.

### 5.3 Marshals who visibly grow
The game already gives laurels, titles of victory, a pecking order and each man's own gift
("Bravest of the Brave", "First Horseman of Europe"). On the field those become things you
watch — Ney's wing going in ahead of the order, Murat's horse riding down the rout — and a
title won at one battle is seen at the next. No new rules: the third field session.

### 5.4 The actions question — one short trial, your call
In my first turn the first order was worth more than every other order I could have given
together, and seven corps had nothing to do. Old World, the game whose designer made a shared
pool of orders work, says such a pool is interesting only while each order has a rival use.
The game's own answers exist (an army's task, a man set on his own) and they are your design
— I am not proposing to change it. I do think one trial is worth a short session: a build in
which each corps may make one ordinary march a turn for nothing, and actions pay for attacks,
long marches and tasks. Play it for twenty minutes and keep whichever feels better. If you
would rather not, nothing else here depends on it.

### 5.5 Looked at and not recommended
- **A finer map** (March of the Eagles and EU4 have many more provinces, which is where their
  chases and cut-offs come from). Recutting 126 provinces is very large, and §3.2's arrival
  rule gives the manoeuvre without it.
- **Real time with pause**, a **technology tree**, a **deeper economy**. Each is a second
  game. Sid Meier's rule from the first review stands: one good game beats two great ones.

---

## 6. The plan — proposed, waiting for your word

Row FUN, re-cut. Each session ends with a build you play for 20–30 minutes and one question.

| Session | What changes for you | Done when | Your question |
|---|---|---|---|
| **FUN-B1 the field fights** | Every battle is fought on the field — three parts and a reserve, blocks, hours, nerve, rout — and played as moving blocks filling the screen. Watching only: no new choices yet. The result is no longer told before the show. | The tuning rule of §3.5 holds on 2,000 seeded battles; the standing records re-recorded; a small battle plays in about ten seconds; pressed in the real game at your setup. | "Is it a battle you want to watch?" |
| **FUN-B2 the order of battle and the hand** | The card before a key battle (who commands where; the plan); the battle's points spent at the turning points; the enemy doing the same; each marshal fighting his wing by his nature. | In ten seeded key battles, changing who holds a wing changes what happens on that wing in a way a fresh reader can name from the screen alone (bar 8 of 10, the key written first). | "Did who you put where change what you saw?" |
| **FUN-B3 the roads onto the field** | A corps marching to the guns arrives from its own side and in its own hour; a corps behind the enemy cuts his road; each marshal's gift and title shown on the field; the line that says why. | On the 1805 opening, the corps come onto Mack's field from the sides their provinces lie; a blind reader says from which side each came (bar 4 of 5). | "Did where your corps stood on the map matter in the battle?" |
| **FUN-4 the turn diet** (as planned, plus §5.1) ✅ BUILT December 8, 2026 (`SYSTEMS_REFERENCE.md` §249) | The turn told on the map; a short report; envoys in one list; systems that wake when they matter; the strip of what is coming. | As `docs/NEXT_SESSION_PROMPT.md` has it, plus: every clock the strip shows ends on the turn it says. | "Does the turn read fast?" |
| **FUN-5 the sea made plain** (as planned) | Unchanged. | Unchanged. | Unchanged. |

Then S16, row TU and Session H, as now.

**If you want the smaller step first:** FUN-4 can go before the field; nothing in it depends
on the battle. I put the field first because it is the thing you named and the widest gap
between what the game works out and what it shows.

**Decided in advance, each one word to reverse:**
1. A real field, not a staged replay of the old throw.
2. Three parts and a reserve — not a free grid.
3. Blocks worked out from a corps' men and arm — nothing new to manage.
4. The order-of-battle card comes filled in; one press fights.
5. Stops only in key battles (today's bar, 50,000 men), three at most; "Leave it to him"
   removes them.
6. The battle fills the screen.
7. Tuned to today's odds by the rule in §3.5.
8. Small battles change their look (§3.4) — the one point here that touches a ruling of
   yours.

**Nothing is cut.** The battle's dice, points and words stay; they move onto a field.

---

## 7. Sources

Read and checked for this review:

- Dominions — squad orders and commander scripts: https://magicgameworld.com/?p=98463 · the
  replay, its speed keys and its text box: https://www.magicgameworld.com/dominions-5-battles-view/
  · formations, morale and rout: https://wikiwiki.jp/dominions4/Combat
- March of the Eagles — three flanks with a commander each, the reserve under the army's
  commander, and the previewer's lack of say in the fight:
  https://pcgamesn.com/hands-march-eagles-paradoxs-napoleonic-wargame · reviews:
  https://www.gamewatcher.com/march-of-the-eagles/review ,
  https://armchairgeneral.com/march-of-the-eagles-pc-game-review.htm
- Napoleon's Triumph —
  https://theboardgaminglife.com/2014/12/07/all-around-the-block-a-look-at-the-utterly-unique-designs-of-rachel-simmons-a-boardgaming-life-review
- Gratuitous Space Battles' orders, in its designer's words —
  https://www.positech.co.uk/cliffsblog/2025/08/15/designing-the-orders-system-for-ridiculous-space-battles/
- Football Manager's match day (the maker's own page, so read it as their claim) —
  https://www.footballmanager.com/fm26/features/where-storytelling-evolves-fm26s-match-day-experience
- Old World's orders, by its designer — https://www.designer-notes.com/old-world-designer-notes-1-orders/
- EU4's battles — https://www.gamewatcher.com/eu4-army-compositions-how-does-combat-really-work-in-europa-universalis-iv

Not verified, and so not leaned on: why March of the Eagles faded; how the courier games
(HistWar, Scourge of War) handle orders; any figure for how long a watched battle should
last — that one is settled by your play.

**The record of my play:** a run folder outside the repository (frames 0003–0019: the
opening board, the order card, the battle of Swabia from first frame to last, the enemy's
moves, the battle of Milan and its menu). The battle frames on record in the repository show
the same screen: `docs/audits/ba1_client/BA1_05_ulm_the_line_breaks.jpg`,
`BA1_19_three_seats_and_the_reserve.jpg`, and
`docs/audits/ba6_mode_c_2026_11_17/day/frames/BA4_WALK_01_first_day_line_2026_11_17.jpg`.

---

## 8. FUN-B1's landing record — what was built against §3 (November 28, 2026)

Adopted by your "Yes, start FUN-B1" and built the same day (`SYSTEMS_REFERENCE.md` §243;
`BUG_FIXES.md` §"Row FUN, Session FUN-B1"). Where the build differs from the proposal, and why:

| §3 said | What was built |
|---|---|
| "An army breaks when its centre goes or two parts go." (§3.2) | **Not built, and it must not be.** That rule was mine, not the game's: with it, the field showed an army running in 31 battles of 100 while the game found it standing and went on with the day. An army gives way on the field only when the game's own morale rule sends it from the field. A centre driven in is losses and an open flank — not a verdict. |
| The tuning rule: "over 2,000 seeded battles … within five points … within a tenth" (§3.5) | Met on 4,990 seeded fights of 499 battles from fourteen fresh campaigns, in all six bands of odds (worst miss 0.60 of the bar). A second rule was added the same day and met: in every battle, the army the field shows giving way is the army the game sends off. |
| "a feature helps whoever holds it" (§3.2) | The ground moves the DEFENDER's terrain bonus between the parts where he stands, and adds nothing to it. "Whoever holds it" would have been a bonus the game does not give — and, unscaled, it was: a small defender standing only where the heights were got a fifth more than the game's terrain bonus. |
| "blocks fire, close, charge … a charge that breaks on a square, a battery tearing the square open" (§3.2) | Fire, wavering, breaking, flanks, the reserve going in, the horse's charge at a shaken wing, the pursuit. The square and the guns' own act are not drawn yet: the rules by which horse, square and guns beat one another still reach the field through the two strengths the game works out, as before. They belong with the hand (FUN-B2: "mass the guns", "loose the horse"). FUN-B2 built the words only; the guns' own act and the square are homed in FUN-B5, the guns (December 4, 2026). Built in FUN-B5 (December 5–6, 2026; §12): batteries behind the line and guns next door, their lines of fire, the massed guns, the duel, the horse riding a battery down; men in square lose heart faster under the guns (the square itself is drawn as any block). |
| "The direction you come from is the flank you hit." (§3.2) | FUN-B3, as planned. For now a corps that came late enters at hour six where its side is hardest pressed, and brings the weight the game already counts for it. |
| "Every standing record of a campaign … re-recorded once, with its old reading kept by name." (§3.5) | The France band is re-recorded with both readings kept: 28 / 28 / 25 with the field off (the old reading, exactly), 26 / 27 / 28 with it on. The forty-turn series did not move (that world is not a played campaign). The test suite's own recorded boards are HELD on the old battle by one switch instead of being re-recorded — thousands of pins — so what proves the field is its own tests and the measure. |
| "It replaces the five-act script, the three seats and the day's menu." (§3.5) | For a field battle, the field replaces the acts and the seats. The day's menu stays on the old table until FUN-B2, shown after the field. Sieges, cannonades, the cavalry charge and battles at sea keep the table. |
| "A small battle plays through in about ten seconds." (§3.3) | 10.0 seconds, measured; a great one 28; Speed ×2 halves it; a click skips. |
| "The result is no longer told before the show." (§6) | Held for a battle you order: the field covers the window and a goal it wins is told when you close it. NOT yet for a battle in the enemy's turn: the enemy's list names its losses in its row before you open it — put to you, and ruled by you the same day: "Yes, open it first"; FUN-B2 builds it (FUNB1-12). |

What pressing the real game found that no test had asked: the field did not cover the screen (the
log, with the battle's report already written, was readable beside it); a battle watched from the
enemy's list was played a second time; the end screen broke on a small window at 200%. Each is
fixed and each now has a check that would have caught it.

And what the last look at the frames at your own screen size found, after every check had passed:
in the great battle's opening hours one commander's name was cut off by the Emperor's portrait and
another sat on top of its own block. A name now stands by the larger body of a commander's men,
never over a block or another name — and the check that reads where names stand reads every hour
of every staged battle, where it had read only the end (FUNB1-29).

**Your play, the same day — "Is it a battle you want to watch?": "Yes".**

---

## 9. FUN-B2's landing record — what was built against §3.4 (November 28–29, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §244; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B2".

| §3.4 said | What was built |
|---|---|
| "Before a key battle, one card: who commands the left, the centre, the right and the reserve — filled in." | Built for a pitched battle you order (50,000 men or more). The card EXCHANGES the places your marshal chose — a corps given a place changes with the one that holds it, and the Guard stays held back — because a free seating was a free win (the measure's first round: ×1.13 against a bound of ×1.075). |
| "Each marshal then fights his wing as the man he is." | Built for every field battle and both sides: a bold man presses, a careful one holds until he has the odds, a man who goes to the letter does what the plan says. It moves where a side's losses fall, never how many. |
| "A few points spent at the turning points." | Three rounds; a stop after the third and the sixth hour; the battle's own points buy six words (the reserve, the Guard, the guns, the horse, hold, give ground) and the attack can be broken off. The Guard goes in at your word alone. |
| "The line that says why names the hand." | "You sent in the Guard at the centre after the sixth hour." · "You gave Ney the right; he took Mack's left in the third hour, and Mack's army gave way." |
| The old table's menu | Gone from field battles: a pitched battle that does not decide ends on the field at nightfall. |
| The enemy's attack named in his list before it is shown (§5.2) | A dramatic enemy attack on your corps opens on the field first (your ruling, "Yes, open it first"). |
| Your hand in a battle that starts while the turn turns | Not built: the marshal commands there (your ruling, "Marshal commands"). Homed as Session FUN-B4 — built November 30, 2026 (§11). |

What pressing the real game found that no test had asked: after the last hour and Close the battle came up
again and played from the start; a line of the card was cut off at your screen size (the window walk had run
with text at 100 %, yours is 115 %). Each is fixed, and the real game is now pressed by a test.

What the session's own review found (three readers on a frozen copy, each finding read against the code):
while a battle waited the game still took some other answers — a take-back, a title, a letter's reply — which
your window cannot send then but a script could; the card's data named the enemy's whole army with its numbers
though the screen showed none; and a game that stopped answering left no way out of the battle window. Each is
fixed (rows FUNB2-30 to FUNB2-36). And what the whole test suite found on its first run: 21 failures — six
small faults of the session, thirteen older tests re-seated on the new order of the enemy's turn and the new
card, two from the shell's own setting (FUNB2-38).

**Your play, November 29 — "Did who you put where change what you saw?": "Yes, it did".**

## 10. FUN-B3's landing record — what was built against §3.2 (November 29, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §245; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B3".

| §3.2 and §6 said | What was built |
|---|---|
| "The direction you come from is the flank you hit." | A corps that marches to a battle comes onto the field from the side its province lies on the map — behind your line, on your left, on your right, behind the enemy — read off the map the game already has. The enemy's wing it falls on from the side or from behind loses heart faster; nothing is added to anyone's fire. |
| "March apart, arrive together." | Each corps comes in its own hour: the arrival roll the game already makes, five points an hour, the sixth hour for a march barely made and the second at best. The card says both before the battle, and a corps fights where it comes in (your answer: "No, it fights where it comes in"). |
| "A corps that arrives behind the enemy stands across his road." | While it stands behind his line, he cannot retreat into the province it came from (your answer: "Yes, the road is closed") — and only then: a corps the day ended before its hour closes nothing. The Emperor's corps and the horse are held back there, behind his line, until you send them in. |
| "Each marshal's gift and title shown on the field." | By its name beside his own in the hours it tells, with what it does in plain words on the panel; nothing invented about a man. |
| "The field never shows where an enemy corps marched from." | Kept, and tightened: an enemy corps that has not come is in nothing the game sends before the day is over. |
| One figure for the men; the line under a day lost | Your answers "The men who fought" and "Keep the banner, fix the line": the men who stood on the field, with the whole corps beside them; "Neither line broke before night, but Mack had the better of the day: Ney lost many more men." |
| (not in the review) the cavalry | Your word during the build — "do cavalry behave differently? if not, assure they do". Until then a block of horse in the fight fought as a block of foot. Now shaken men break at a charge; men in square do not; the button says what the charge will do before the press. |
| (not in the review) the cavalry, as it is seen | Your word at your own play, November 30 — "they just shoot like normal units in the visual". The picture had given the horse the foot's musket smoke. Now a block of horse never fires: before the enemy its squadrons ride at his line and back, by turns, with the dust of it, and the charge sends every squadron in at once. The rules did not change; the picture did (§245.12). Your verdict the same day, in your own game: "Yes, it does". |

What the measure found that the build had not: the best roads beat "every corps behind our own line" by ×1.19
— not because roads were too strong, but because a corps behind its own line could be sent to a wing where no
enemy stood and stand idle all day; and two of three blind readers took the Guard, which comes from the right
and is held back, for a corps from the bottom. Both rules missed in their first round and were met after the
cause was fixed.

What the session's own review found (three readers on a frozen copy, each finding read against the code):
the road was closed from the order of battle, so a corps that never reached the field cornered an army; the
men figure counted corps that never came; the card cut off the men figure; a name at the edge outlived the
day; seventeen lines were not plain. And one error of the session's own, caught by a test: the closed-road
rule taken out for an hour on the belief that the game already had it.

Where it stands against the plan of §6: FUN-B1, FUN-B2 and FUN-B3 are built; FUN-B4 (the hand on the defence)
is next (built November 30, 2026: §11). France's forty-turn result reads 28 / 28 / 28 — the top of its guard on all three runs.

What your own play found that neither the measure nor the review had (November 30): the horse fired like
foot on screen — the walk's frames had been looked at in the hour of the charge, and in every other hour the
horse stood and smoked; and the steps handed to you hung on a roll — Murat's march fails about one time in
four at the opening, and it failed in your first battle, so you looked for the horse in Ney ("isnt ney horses
though? nwhy does it not look diff"). "Murat, support Ney" before "Ney, attack Mack" brings him for certain.

**Your play, November 30 — "Did where your corps stood on the map matter in the battle?": "Yes, it did".**
Said on the way to it: "looks good"; "No, it's fine" (the horse's block as it is drawn); "they just shoot like
normal units in the visual" (changed the same day); and, shown the change in your own game and asked "Does
the cavalry now look and fight like cavalry on the field?" — "Yes, it does".

## 11. FUN-B4's landing record — the hand on the defence (November 30, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §246; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B4".

| §3.4 and §9 said | What was built |
|---|---|
| "You are the Emperor in every battle" (your ruling of November 14–15) — and §9's last row: "Your hand in a battle that starts while the turn turns: not built … Homed as Session FUN-B4." | Built. A pitched battle (50,000 men or more) that begins while the turn turns, and that your marshal leads — the enemy falls on your corps, or your marshal attacks at the end of a march, on his task or on his own — waits for your card and stops for your words, as a battle you order does. It cannot be called off. A battle where your corps only joins an ally's fight, the cavalry's charge, a siege and the sea come with no card. |
| "Before a key battle — one card … Or 'Leave it to Ney'." | The same card, with Fight and Leave it to <marshal>: "Archduke Charles falls on Massena at Milan. You defend: set your order of battle, then fight." Nothing of his army is shown before the first hour. |
| "During — the battle's own points … break off." | The same three rounds and two stops. When you defend, the field is drawn from your side and every left and right you read or press is your own; only the attacker can break off. |
| (the brief) "the same turn whether watched or left to the marshal" | The whole turn is fought ahead on a copy and stops at your battle's door; after your last word the turn goes on by itself — a second pitched battle of the turn opens its own card — and the real turn then runs once with every order you gave. Left to the marshal on an untouched card, the turn is exactly the turn without this session: three forty-turn campaigns, 40 of 40 turns each, board for board. |

What the measure found: the rule that your hand on the defence is no free win asked for ten defences from the
commanded campaigns, and they held nine (×1.015 against a bound of ×1.075, none turned) — said as missed on its
count; a second reading on ten from a wider set met it (×1.023, none turned), and in seven of the ten your
marshal's own order was already the best. A change decided under your word — counting every corps that stands in
the battle's province towards the 50,000 — was measured against France's guard and not kept (18 provinces in one
run of three).

What walking the battle window found that no test had asked: in a defence the battle panel had named your wings
from the attacker's side since FUN-B1 ("On the left" was your right) — unseen because a defence had only ever
been watched; and at the small window the card's two-line message squeezed its rows. Both fixed. Three fresh
readers, shown four pictures of a defence, answered all five questions each — and said the card never said
outright that they defend; it says so now.

What the session's own review found (three readers on a frozen copy, each finding tried against the code by a
second reader): a card whose places you changed and then left to the marshal lost your order of battle — the check
for an untouched card compared the card with itself; after a turn with a card, a province won in the night asked
nothing until your next order was refused; a lost reply could skip a battle's end or the turn's report; "View the
field" on the enemy's list replayed a battle you had fought by hand. Each is fixed with a test (rows FUNB4-9 to
FUNB4-17).

Where it stands against the plan of §6: FUN-B1 to FUN-B4 are built — the battle stands on a field, you order it,
the roads bring the corps onto it, and your hand reaches the battles the turn brings. FUN-B5 (the guns — your word of December 4, 2026: cannons that work better in big battles, firing from
where they stand) came next (§12), then FUN-4 (the turn diet). France's forty-turn result reads 28 / 28 / 28, as before this session.

**Your play — one question, asked at the hand-over: "When the enemy fell on you, was the battle yours to fight?"**

## 12. FUN-B5's landing record — the guns (December 5–6, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §247; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B5".

| Your words and §8 said | What was built |
|---|---|
| "make cannons work better in big battles — remember they don't need to be in the same space" (December 4), and §8: "the guns' own act and the square are homed in FUN-B5" | Built. A gun corps brought up stands behind one part of your line, where muskets cannot reach it, and fires over your men into the part in front and the part beside it. A gun corps in the province next door fires in from your edge of the field: it only frightens, and less, but nothing can reach it and it keeps its province. Men in square lose heart faster under the guns (the square is still drawn as any block). |
| "A gun corps per power" (December 5) | Five on the 1805 map — Marmont (France), Smola (Austria), Kutaisov (Russia), Holtzendorff (Prussia), Shrapnel (Britain) — 3,000 men and 30 guns each. A park holds 60 guns at most. |
| "Frighten, not kill" | Guns take heart, not men: the day's losses are still the game's one throw; the guns move where the lines break. |
| "I choose on the card" | The card has a row for each gun corps: kept next door, or behind the left, the centre or the right — each button says what the guns will do there. At a stop, "Mass the guns" turns them all on one part of his line until the next stop. |
| "actually give all units some gund just make the main 'gun units' do more and able to bombard etc" (December 5) | Every corps brings a few guns of its own, in its line, that shake the enemy in front a little; a gun corps does six times as much, gun for gun, and bombards by the game's own order. |
| (your question) "does the ai effectivley fight these battles are there cheese methods or faults" | The enemy places, masses and duels with its guns by the same rules, by its commander's nature. Fourteen fresh campaigns found six faults on the map, each now a rule: an attack on a gun corps falls on the army standing with it; the guns go with their beaten army; guns next door keep their province; a whole gun corps is no remnant; a park has a ceiling; the courts never ship their guns or let them stand alone by an enemy army, and march them to their army. And one worse: a court's gun corps led an attack by itself — no more. |

What the measure found (every mark written before its data; misses said as misses): the guns change where
battles break without changing who wins them — win rates in every odds band stay inside the old marks, and the
army shown giving way is the game's in 430 of 430. Your best hand is worth at most ×1.042 your marshal's own,
massing on the right part ×1.039 against the wrong one, and bringing the guns up beats keeping them next door in
6 battles of 10 (next door keeps the gunners alive). Missed: a battery's fire reaches the part beside it in 83 of
110 battles (the mark was 9 in 10 — the rest had no enemy standing there); commanders mass their guns in 41 of 154
sides (the mark 1 in 3 — careful men now mass only on a sure thing, because massing where they were hardest
pressed cost them); three picture readers answered 73 of 81 questions (they missed the enemy's massed fire and the
duel; those captions are plainer now); and a second gun corps next door adds more than the first (×1.04 against
×1.01) — still under the bound, and the same for the enemy. France's forty-turn result reads 28 / 28 / 28, as
before.

**Your question of December 6 — depth, cheap tricks, the enemy's play, an Austerlitz.** Measured, not guessed:

- **No cheap trick inside a battle.** No fixed recipe — always weight the centre, always send the Guard first,
  always mass the guns, always bring them up — beats your marshal's own play by more than ×1.05 or turns more
  than 2 battles in 10. One cheap trick on the map was found and closed: 3,000 guns marched alone onto a beaten
  army's last road took the whole army. Now a lone gun corps closes no road. By the mark as written the cork
  still pays — the beaten army falls back INTO the guns' province and the next attack, fought with those guns,
  finishes it — and no enemy general ever falls on a lone gun corps.
- **The enemy plays well — too evenly.** The best hand for the enemy's side is worth only ×1.020 its
  commander's own play. But an able commander and a poor one play the field equally well (×1.039 and ×1.003
  left on the table): a general's quality shows only in the price of his battles and in his nature on the map
  (Mack sits on his war plan; the Archduke Charles breaks out). No court's army commander is bold.
- **Depth: the hand is a way to lose, not to win.** "Leave it to the marshal" is the best card in 19 battles of
  24; the best hand beats the worst by ×1.15 or more in only 6 of 24; a real trade exists in 1 of 24. A bad
  hand throws away 40 per cent; the best adds a few.
- **No Austerlitz.** Laid in the real game at history's sizes (73,000 against 85,000), the best of about 1,100
  hands gives an exchange of 1.60 when the Allies attack and 1.43 when you do, and the Allies give way in 0
  fights of 20 (history: 3 to 1, the Allied army broken). The reason is law 3: the day's losses are fixed by the
  one throw, and an army gives way only on far more loss than a day deals.
- **Strategic wins come from numbers and roads.** Going round Mack takes his army 7 times in 7 at under half the
  French loss — but going straight at him takes it 6 times in 7, so the game's own Ulm is handed over.

A panel of five readers (written first; three kinds of player, two who read the code) read the evidence. All
three players: no Austerlitz today, the hand is not a decision worth making in most battles, and the map alone is
not a whole game. On the proposal below, two of three said yes with conditions; all named the same dangers — a new
fixed recipe ("always mass the Guard and guns on the centre"), the enemy using the decisive blow as precisely as
you, and R3 moving the opening without a measure — so it does not pass as written. Both code readers: it can be
built, inside the field's laws, with named changes.

**The proposal — put to you, nothing built:**
R1 "The decisive blow" — a broken centre, or two of three parts, makes an army give way (by the Guard's road in
law 10, mirrored in the game's own morale rule), local superiority shakes the men it falls on (heart, not the
day's losses), and an army that gives way before fresh horse or the Guard loses men in the pursuit; with its own
marks (the Allies give way in 12 of 20 at Austerlitz under the best plan, the best plan ×1.25 the marshal's own,
no recipe above ×1.10, the same rules for the enemy). R2 "The general is the man" — a commander left to himself
plays the field as well as he is: an able one near the best, a poor one making named mistakes you can see and
punish (the reserve an hour early, guns massed where they tell least). R3 "Earn Ulm" — Austria holds Munich at
the start, so Mack has a road home until you close it. Smaller: a smaller share for each further gun corps at one
edge; one bold enemy army commander; any small corps beside a big target takes a share of the shells.

What the session's own review found (three readers on a frozen copy, each finding tried against the code): the
"Mass the guns" offer read the enemy's hidden morale; a bombardment skipped the rule that the line covers its
guns; a 200-man marshal could shield 3,000 guns; guns that followed their army kept their fortify and drill —
each fixed with a test (rows FUNB5-23 to FUNB5-37). Pressed in the real game: Berthier praised a corps whose day
ended before it came, and "that part of the field is lost" was said of a part you had won — both fixed.

Where it stands against the plan of §6: FUN-B1 to FUN-B5 are built — the battle stands on a field, you order it,
the roads bring the corps onto it, your hand reaches the battles the turn brings, and the guns fire from where they
stand. FUN-4 (the turn diet) is next.

**Your play — one question, asked at the hand-over: "Did your cannons matter in the big battle — from where they stood?"**

## 13. FUN-B6's landing record — the decisive blow, the general, and Ulm (December 6–7, 2026)

The rules are `docs/SYSTEMS_REFERENCE.md` §248; the ledger `docs/BUG_FIXES.md` §"Row FUN, Session FUN-B6".

| §12's proposal | What was built, and what came of it |
|---|---|
| R1 "The decisive blow", for your question of December 6: "is the system fun do you feel like you can have an austerlitz or good strategic win" | Built behind its own switch and measured: men massed where the enemy's line is thin shook the men they fell on, a broken centre or a second part shook the whole army, and horse or the Guard held back chased a beaten army harder. **Missed:** under the best plan the Allies gave way in 0 fights of 20 at Austerlitz (the mark 12), and the best plan was worth ×1.23 the marshal's own (the mark ×1.25). Made stronger, it met the mark on one board — and broke France as surely: where France's line broke, the best order at a stop saved it in 38 of 154 (the mark half). Taken out, code and switch. |
| R2 "The general is the man" | Built and measured: a commander left to himself read the field one hour late at skill 5, two at 4 or less. **Missed:** a poor commander left no more on the table than an able one (×0.998; the mark ×1.10). Taken out. |
| R3 "Earn Ulm" | Built two ways and measured. A road home (an enemy province with no enemy corps, bordering his own soil): the straight attack still took Mack in 4 campaigns of 7 (the mark at most 1). Austria in Munich at the start: 6 of 7, and the Archduke Charles was caught a turn ahead in 7 of 7 (the mark at most 2). **Missed both ways.** Taken out; the straight attack keeps taking Mack. |
| "A smaller share for each further gun corps at one edge" | Built and kept: each further gun corps at one edge counts a quarter of the one before it, and each card button says its own share. Met for both sides: France ×1.012 for the first, ×1.005 for the second; the courts ×1.021 and ×1.010 (in FUN-B5 the second added more than the first). |
| "One bold enemy army commander" | Not built: each man keeps his own character (your rule), and changing a court's commander moves the opening. Not promised. |
| "Any small corps beside a big target takes a share of the shells" | Not built: the read-back before every bombardment would have to name every corps it hits, and nothing measured asks for it. Not promised. |

Found on the way and kept, each behind its own switch: only a corps of the line covers a beaten man's retreat
(Smola's 3,000 guns had "stepped forward" for Mack's beaten army and fought as a line of foot); the battle names
the horse that rides down a beaten army (it said "Davout's horse" of Murat's cavalry); and a day whose loser the
morale rule drove off says "Mack's army gives way." where it said "Both armies remain in the field." just above
his capture — found pressing the real game. With them, the words: the card says first who an attack really falls
on, and why ("Smola's guns stand behind Mack's line: the attack falls on Mack."), and so do the read-back and the
Trust screen. Three fresh readers answered 6 of 6 each.

**Your question of December 6, as it ships.** Still no Austerlitz: the best plan gives 1.6 to 1 when the Allies
attack and 1.43 to 1 when you do, and the Allies give way in 0 fights of 20. Still "leave it to the marshal" the
best card in 19 battles of 24. Still an able and a poor commander playing the field alike. Ulm still falls to the
straight attack 6 times in 7.

**Why each rule missed — one reason.** Law 3 stands: one throw of the dice fixes the day's losses; the field
decides only where and when the lines break. The blow strong enough to rout the Allies routed France as surely,
and a word at a stop could not answer it, because the throw had already set what each side would lose. A
general's late reading changed little, because a general's own choices on the field move little. A road home did
not save Mack's army: where he got away, he got away with 600 to 2,000 men of his 52,000. The plan kept law 3
on purpose; changing it would change every battle in the game.

**What would change the answer, and whose call it is.** Only a change to law 3 — letting the field decide how
many fall, at least in the great battles — could give an Austerlitz. Nothing of R1, R2 or R3 is promised. A
change to law 3 is not planned: it would need its own plan, measured against FUN-B1's two rules again, and
whether to try it is yours. The recommended order is unchanged: your play of FUN-B5 and FUN-B6 first, then
FUN-4 (the turn diet) with FUNB6-26 at its head.

What the session's own reviews found (readers on a frozen copy, each finding tried against the code): on the
tree as built, nine rows — closed with the rules taken out, refuted with the reason, or fixed (who stands, said
on every surface; a dead retreat finder removed); on the tree as it ships,
the courts' own copy of the old cover rule (FUNB6-24) — fixed with a test, with the lesser findings. One row is
open: with two of your gun corps firing in from one side, that side's road mark finds no room on the field at
the small window (FUNB6-26); the card's rows still say where and when every corps comes up. It heads FUN-4.

Where it stands against the plan of §6: FUN-B1 to FUN-B6 are built — the battle stands on a field, you order it,
the roads bring the corps onto it, your hand reaches the battles the turn brings, the guns fire from where they
stand, and the decisive blow was tried and measured out. FUN-4 (the turn diet) is next.

**Your play — one question, asked at the hand-over: “Order ‘Ney, attack Smola’ on the first turn: did the card tell you plainly who you would really be fighting?”**
