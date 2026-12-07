"""Row FUN, Session FUN-B1 — "the field fights" (November 28, 2026).

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §3 and §6 (the review the user
adopted with "Yes, start FUN-B1"); the rules `docs/SYSTEMS_REFERENCE.md` §243.
The user's words: "look at the battles please its just numbers ticking look at
dominokn 4 another lowe budget game we want massive improvments".

A battle fought ON A FIELD. Three PARTS — left, centre, right, named in the
attacker's own frame (his left faces the defender's right) — and a reserve
behind each line. Each corps stands as one to four BLOCKS. The day is eight
HOURS. Each hour the blocks in a part exchange fire; a block that has bled
enough WAVERS, then BREAKS and leaves the line; a part with no line left is
CARRIED and its victor turns on the flank of the part beside it; a commander
feeds his reserve by his nature; an army GIVES WAY when the game's own morale
law says it would rout on the losses so far — and by nothing else. What it
returns is what the resolver asked for — each side's losses — with each corps'
share of them and an hour-by-hour RECORD the client plays.

The laws of this module:

1. The field replaces ONLY the resolver's two loss figures
   (`combat.CombatResolver.resolve_battle`). Morale, the outcome's class, the
   forced retreat, capture, pursuit, the reports, the day of battle and the AI
   all read those two figures as they always did.
2. The same law, in space and in time. `combat._calculate_casualties` says a
   side loses `0.15 x enemy strength / own strength` of its men in a battle
   (0.6 at most), times its price. Said another way: a side's loss is the
   ENEMY'S FIRE over its own per-man worth. Here that is paid hour by hour and
   part by part — the fire being that of the blocks actually in the line there
   — so a day in which every block stands in line and none breaks ends on the
   resolver's own figures.
3. Golden rule 1. No bonus is worked out here. The two strengths and the two
   prices arrive from the resolver, made of `marshal.get_attack_modifier` /
   `get_defense_modifier`, the dice, the ground and the skills, as before.
4. Golden rule 5. Both sides are deployed, fed and broken by the same rules;
   the commander's nature is the only thing that differs.
5. Its own dice. ONE draw is taken from the battle's stream (or the module
   `random` on an unseeded board) and seeds a private stream, so the count of
   draws made here never moves a later roll of that battle.
6. Ints only in the record (the tableau's payload is not float-stripped), and
   nothing here is saved: the record rides the reply's `battle_diorama`.
7. The field never shows a verdict the game does not give (FUNB1-4). Who
   leaves the field is the resolver's morale law's to say, on the day's whole
   losses; so (a) nothing but that law makes an army give way here — a centre
   driven in and a wing gone are losses and flanks, not a rout; (b) the last
   block of a side's line wavers and STANDS (an army the game finds standing
   is on the field at dusk); and (c) a day whose army gave way at an hour the
   day's final losses do not bear out is fought again, on the same dice, with
   that army holding until a later hour (`fight`). Measured before the rule:
   in 31 of 100 battles the field showed an army running that the game then
   found standing (`tools/_funb1_measure.py`, the agreement line).

Armed like `fear` and `goals`: the 1805 campaign's `battlefield` block. The
bare flag world, the tutorials and the legacy map author none and keep the one
throw byte for byte. And only where a campaign is PLAYED
(`campaign_variance.campaign_is_served`), so a harness that builds its own
world keeps the series it pins.

ROW FUN, SESSION FUN-B2 — "the order of battle and the hand" (November 28,
2026; `docs/SYSTEMS_REFERENCE.md` §244). The seven laws stand. On top of them:

 8. Each part of a line has a COMMANDER (the corps with the most men there) and
    he fights it as the man he is: a bold man presses, a careful one holds
    until he has the odds, a man who goes to the letter does what the plan
    says. A commander's wish sets the PACE of his part — and the pace moves
    WHERE a side's losses of the hour fall, never how many: each side's losses
    are shared between the parts by the pace and scaled, side by side, so the
    side's sum is the unpaced one (law 3, to the letter). Every field battle,
    both sides (golden rule 5).
 9. THE HAND rides the setup (`setup["hand"]`, a side each): the card's SEATS
    (the corps EXCHANGE the places the army was deployed in — the card never
    leaves a part of the line empty, never holds back more than was held
    back, and the Guard stays held back; untouched, the deployment is
    FUN-B1's byte for byte), the PLAN (where the weight goes; attack or
    receive), the battle's POINTS and the WORDS given at the two STOPS (after
    the third and the sixth hour of eight). A word moves blocks or changes a
    wing's posture; it adds no fire. A commander left to it — and every enemy
    commander — gives his words by the same rule, as the man he is.
10. The Guard's blow is the game's own (`battle_day.GUARD_SHOCK`: the heart of
    the lead it falls on), and law 7 reads it: from the hour the Guard goes
    in, the morale law is asked with that heart gone. Nothing else here ends
    an army's day. An attack broken off ends the day at a stop with the losses
    so far; no army has left the field.
11. A day asked to WAIT for a word (`ask`) halts at the first stop its player
    has not CLOSED ("go on", or the attack broken off) and returns the hours
    fought so far, the words he has given there already said; fought again
    with his next answer it is the same day to that hour (the same dice, the
    same words) — so the rounds a player has watched are the rounds of the
    battle applied. A day he leaves to his lead at a stop is his up to that
    stop's hour and the lead's from the hour after it.

ROW FUN, SESSION FUN-B3 — "the roads onto the field" (November 29, 2026;
`docs/SYSTEMS_REFERENCE.md` §245). The eleven laws stand. On top of them:

12. A corps comes onto the field BY ITS ROAD AND IN ITS OWN HOUR. Its row may
    carry a `road` — "field" (it stood in the battle's province, or leads: on
    the field from the first hour), "own" (it marched to the guns and comes up
    behind its own line), "left" / "right" (it comes in on that flank, in its
    own side's frame), "behind" (it comes up behind the enemy) — and the `hour`
    it comes in (two to six), both read off the map and the march the game
    already rolls (`battle_roads`; `combat_executor._field_for`). Until its
    hour it is off the field; then it gives in the hours left what it would
    have given in the day (the `fresh` of FUN-B1's late corps — law 3: the
    road moves WHERE and WHEN a corps' weight tells, never how much the
    resolver gave it). A corps of the line that comes in on a flank goes in
    on that wing — or, finding no enemy there, on the flank of the nearest
    part where he stands; one that comes up behind the enemy stands in his
    rear where his line is thickest. The enemy blocks of the part so hit
    count an enemy on their flank for NERVE (the field's own
    `FLANKED_NERVE`); the corps that came gets no flank's fire for it. The
    horse and the Guard are held back wherever their road brings them —
    behind their own line, or (a road behind the enemy) behind HIS, from
    where they go in on his rear; the guns come up behind their own line.
    A corps that STANDS behind his line as the day ends closes his road back
    to the province it came from, where the map says so (`closes`, `across`;
    the retreat's rule is the executor's — the user's answer: "Yes, the road
    is closed"). Command of a wing passes to the corps that brings the most
    men to it (law 8); the lead keeps the centre. While corps are still on the road a line of fewer than
    three blocks is laid as three — the lead screens the whole front — so no
    part of it stands open at dawn. The card (law 9) exchanges the places of
    the corps that are free to take any — the ones on the field at dawn; a
    corps that comes up behind its own line goes in where the card sends it;
    a corps whose road brings it in on a flank or behind the enemy fights
    where it comes in (the user's answer in Plan Mode: "No, it fights where
    it comes in"). Every field battle, both sides (golden rule 5). A row with
    no road — and every row with the seam down — fights as FUN-B2 fought it,
    byte for byte. FOG: a row carries the province a corps marched from
    (`from`) only for the player's own corps, and what is sent of a battle
    that waits holds no enemy corps that has not yet come (`battle_hand`).

13. THE HORSE CHARGES (the user's word, November 29, 2026: "do cavalry behave
    differently? if not, assure they do"). A wavering block with steady
    enemy horse standing before it in its part is charged — once: it loses
    `CHARGE_NERVE` there and then, and may break that hour. Men in square
    are not broken by it (the row's `square`); shaken horse does not charge.
    It moves HEART, never weight (laws 1 to 3): a block of horse fires as any
    block. A commander on his own sends his horse where there are shaken men
    to charge (`_ripe`). With the seam down (`the_horse_charges`) a block of
    horse fights as a block of foot, as FUN-B1 fought it.

ROW FUN, SESSION FUN-B5 — "the guns" (December 5, 2026;
`docs/SYSTEMS_REFERENCE.md` §247). The thirteen laws stand. On top of them:

14. THE GUNS STAND BEHIND THE LINE AND FIRE AT RANGE (the user's word, December
    4, 2026: "make cannons work better in big battles — remember they don't
    need to be in the same space as what they hit"). A gun corps is THERE or
    NEXT DOOR (his word: "maybe different items for if they are there or
    adjacent").
    THERE — a BATTERY. Where a side has a line to stand behind, its gun corps
    holds no part of that line: its blocks stand at `GUNS`, posted behind one
    part (`post`), and each hour they fire into the part in front and the
    parts beside it (`BESIDE`; a wing's battery cannot reach the far wing) —
    wherever an enemy line stands; with none in front, all of it beside. The
    battery's weight is its own share of the side's strength, as a block of
    foot's would be (laws 2 and 3: the guns move WHERE and WHEN that weight
    tells, never how much the resolver gave); it joins the fire of the part it
    lands in before the hour's fortune and the pace are told (law 8), and no
    new die is thrown for it (law 5). Muskets do not reach it: the losses of
    a part fall on its line. Where its fire lands in a part its own line does
    not stand in, the enemy there takes it and gives none back. What the guns
    do most is to HEART: every enemy block of the line under them loses
    `GUN_FEAR` an hour for each ten guns that bear on it (`GUN_FEAR_CAP` at
    most; as much in a great battle as in a small one) — heart, not weight,
    as the horse's charge is (law 13) — and half again in square.
    NEXT DOOR — a gun corps in a province beside the battle's fires in from
    its own side's edge, from the first hour, attack and defence, both armies
    (`setup["edge_guns"]`, the executor's list). It is no block and no corps
    of this field: the pool, the strength and the losses never see it. It
    frightens only, at `EDGE_SHARE` of a gun on the field; it cannot be
    duelled, silenced or ridden down.
    "MASS THE GUNS" moves nothing: every gun of the side that can bear — the
    batteries in reach, every gun next door — turns ALL its fire on the one
    part named, until the next stop. THE DUEL: a battery firing into a part
    with an enemy battery behind it spends `DUEL_SHARE` of that fire on those
    guns (their men fall to it, within the side's own sum). THE HEAVIER FIRE
    WINS: a battery is hurt by the guns on it over the guns it puts on the
    enemy's (`DUEL_AN_HOUR`, to its own number of guns) — two that answer each
    other gun for gun hurt neither, and massed guns win the duel in front of
    them; hurt whole, it falls silent for the day and the line it stood
    behind loses heart once (`SILENCED_NERVE`). THE HORSE: a battery
    whose own line in front of it is gone, with enemy horse standing there, is
    RIDDEN DOWN — out for the day, and it pays most if its army is then driven
    off; with no horse there it LIMBERS UP, pulls back behind the nearest part
    its side still holds (the next hour is spent on the move) and fires again
    the hour after. Horse that came up behind the enemy rides down the battery
    of the part it goes in on; foot that came up there makes it limber up. A
    battery with no enemy left in its reach limbers up and follows its line.
    Its PLACE is the card's (the row's `post`), else its lead's as the man he
    is: bold — behind the part where his odds are best; careful — behind the
    part hardest pressed; to the letter — behind the centre. MASSED guns
    frighten `MASS_FEAR` as much as the same guns unmassed. And a commander
    left to it masses his guns as the man he is — never for fewer than
    `MASS_HOURS` hours (at the day's last stop the guns break nothing), and
    never with the two points his Guard may still want: bold — where the
    enemy is shaken, else where his own odds are best; careful — only on a
    sure thing, where his massed guns can bring the enemy's line to the
    edge of breaking before the next stop (`_guns_can_break`); to the
    letter — where the plan's weight is, and with no plan by the book: the
    part most of his guns fire on already. (The December 6 massing study:
    massed where the guns already bear on a worn line the word pays; turned
    on a fresh line, on a line already shaken, or for the last two hours,
    it does not — and "careful: where he is hardest pressed", the first
    rule, cost the careful man more than it mended.) Every field battle,
    both sides (golden rule 5). A side
    whose guns have no line to stand behind (a gun corps alone) fights them in
    the line, as before; and with the seam down (`the_guns_stand_back`) every
    battle is FUN-B4's, byte for byte.
    EVERY CORPS BRINGS GUNS OF ITS OWN (the user's word, December 5, 2026:
    "give all units some guns just make the main gun units do more and able
    to bombard"). A corps that is not a battery has one gun to each
    `CORPS_MEN_A_GUN` men (`own_guns`; each block of its line carries its
    share). They stand IN its line and fire only at the enemy line in front of
    it, where both lines stand: every block of that line loses
    `CORPS_GUN_FEAR` an hour for each ten of them (`CORPS_GUN_CAP` at most,
    beside what the gun corps take). HEART ALONE — their weight is in the corps' own fire already,
    so not a man more falls for them and no die is thrown (laws 1 to 5). They
    share their line's fate: they are never massed, never fire from next
    door, never reach the part beside, never duel, and are not ridden down
    apart from it. THE GUN CORPS DOES MORE: gun for gun six times the fear
    (`GUN_FEAR` against `CORPS_GUN_FEAR`), the reach, the fire from next door,
    the massing, the duel, and men killed. With that seam down (`every_corps_brings_guns`) only a gun corps
    has guns, and a battle with none shows no cannon.

ROW FUN, SESSION FUN-B6 — "the decisive blow, the general, and Ulm" (December
6-7, 2026; `docs/SYSTEMS_REFERENCE.md` §248). Law 14 is AMENDED: A FURTHER GUN
CORPS TELLS LESS (`a_further_gun_corps_tells_less`) — of a side's gun corps
firing in from next door at one edge, the largest frightens at `EDGE_SHARE` of
a gun on the field and each after it at `SHARE_STEP` of the one before (FUN-B5
measured a second gun corps next door adding more than the first). With its
seam down each counts `EDGE_SHARE`, as FUN-B5 had it. And law 7 (c)'s chase is
told of the horse that rides (`the_chase_names_its_horse`, words only): "Murat's
horse rides down the beaten army", where FUN-B1's line put the army's lead's
name on another man's horse. The session's other field rules — the general's
eye, weight, the broken line, the chase's haul — were built, measured against
marks written before the data, missed them, and were taken out (§248).
"""
from __future__ import annotations

import os
import random
import zlib
from typing import Any, Callable, Dict, List, Optional, Sequence

from backend.display_names import humanize_entity_name

STORE_KEY = "battlefield"
RECORD_VERSION = 1

SIDES = ("attacker", "defender")
PARTS = ("left", "centre", "right")           # the attacker's own frame
RESERVE, OFF, REAR = "reserve", "off", "rear"
STEADY, WAVERING, BROKEN = 0, 1, 2

_DEFAULTS = {"hours": 8, "block_men": 8000}
_BOUNDS = {"hours": (4, 12), "block_men": (2000, 20000)}
MAX_BLOCKS_A_CORPS = 4

# The resolver's own law (`combat._calculate_casualties`): 15% of a side's men
# at even strength, 60% at most.
DAY_RATE = 0.15
DAY_CAP = 0.6

# The field's own figures — settled by `tools/_funb1_measure.py` against the
# rule written before its data (SYSTEMS_REFERENCE §243.4): in each band of
# odds the attacker wins within five points in a hundred of how often the one
# throw gives him the day, and each side's losses stay within a tenth.
TEMPO = 1.02             # the day's price against the one throw's
TILT = 0.15              # an hour's fortune in one part, either way
WAVER_FIRE = 1.0         # a wavering block's fire (it wavers; it still fires)
FLANK_FIRE = 1.15        # the fire of a block that has turned a flank
NERVE_PER_LOSS = 1.4     # nerve lost for each hundredth of a block's men lost
WAVER_MARGIN = 20        # a block wavers this far above the nerve it breaks at
DAWN_NERVE = 10          # ... and stands at least this far above it when the day opens
FLANKED_NERVE = 3        # nerve lost for each hour with an enemy on the flank
CHARGE_NERVE = 8         # nerve a wavering block loses, once, when horse charges it (FUN-B3)
SHAKEN_AT_DAWN = 10      # a lead this near the morale he breaks at goes at the first losing hour — the
                         # resolver's smallest losing blow (`combat._morale_loss`, base 10): said so (FUN-B5)
NEIGHBOUR_NERVE = 5      # ... and for each block of its own part already gone
BLOCK_SPENT = 0.6        # a block that has lost this share of its men is gone
LATE_HOUR = 6            # "came up at the last hour"
ROUT_HOURS = 2           # the hours a beaten army is chased
LOSER_REST = 1.0         # of the day's price still unpaid, what the beaten side pays in them
VICTOR_REST = 1.0        # ... and the victor: both pay the rest of the throw's price, no more
ROUT_HORSE = 1.15        # the beaten side's share with fresh horse behind it
GAIN_SCALE = 900         # ground gained for a hundredth more of the enemy's line lost
GAIN_AN_HOUR = 16        # ... in one hour, at most (of a hundred: the part carried)
GAIN_TOLD = 7            # an hour's gain worth a line of its own

# Row FUN, FUN-B2 — the hand's figures (`tools/_funb2_measure.py`, the rules
# written before their data: SYSTEMS_REFERENCE §244.5).
PRESS = 1.3              # a pressing commander's wish for the pace of his part
HOLD = 0.75              # a holding one's
BACK = 0.5               # a wing told to give ground
CAREFUL_ODDS = 1.25      # a careful man holds until his fire there is this much the enemy's
TOLD_HOURS = 3           # a bold man told to hold or give ground does so this long
POSTURE_STEP = 8         # ground a wing giving ground yields in an hour (of a hundred; shown)
# what a word costs of the battle's points (`battle_day.PRICES` prices the
# Guard at two and every other priced word at one)
WORD_PRICES = {"reserve": 1, "guard": 2, "guns": 1, "horse": 1, "hold": 1, "back": 1,
               "break_off": 0, "stand": 0}
WORDS_TO_A_PART = ("reserve", "guard", "guns", "horse", "hold", "back")

# Row FUN, FUN-B3 — the roads (law 12; `battle_roads` reads them off the map).
ROAD_OWN, ROAD_LEFT, ROAD_RIGHT, ROAD_BEHIND = "own", "left", "right", "behind"
ROADS = (ROAD_OWN, ROAD_LEFT, ROAD_RIGHT, ROAD_BEHIND)
SCREEN_BLOCKS = 3        # with corps still on the road a line is laid as this many blocks at least
BEHIND_SEAT = "behind"   # the card's word for a corps that comes up behind the enemy

# Row FUN, FUN-B5 — the guns (law 14; `tools/_funb5_measure.py`, the rules
# written before their data: SYSTEMS_REFERENCE §247.5).
GUNS = "guns"            # a battery's place: behind its own line, in no part of it
NEXT_DOOR = "edge"       # the card's word for a gun corps kept in the province beside the battle's
EDGES = ("own", "left", "right")   # the edge of the field a gun corps next door fires in from (its own frame)
MEN_A_GUN = 100          # a gun corps of 3,000 men is 30 guns
BESIDE = 0.3             # of a battery's fire, what goes into the parts beside the one in front
EDGE_SHARE = 0.5         # what a gun next door frightens, of a gun on the field
GUN_FEAR = 3.0           # heart every block of a line loses in an hour under each ten guns of a gun corps that bear on it
GUN_FEAR_CAP = 12.0      # ... in one hour, at most
SQUARE_FEAR = 1.5        # a square under the guns: half again
DUEL_SHARE = 0.35        # of the fire into a part with an enemy battery behind it, what goes on those guns
DUEL_AN_HOUR = 1.25      # the hurt a battery takes in an hour (one whole: silenced) from guns on it, over what
#                          it puts on the enemy's guns, to its own number of guns — the heavier fire wins
DUEL_CAP = 0.25          # ... in one hour, at most (no battery falls silent in less than four hours under fire:
#                          the day's first stop always comes before a battery can be silenced)
SILENCED_NERVE = 5       # heart a line loses, once, when the battery behind it falls silent
RIDDEN_WEIGHT = 4.0      # a ridden-down battery's share of what its beaten army loses as it runs
MASS_PRICE = 1           # what "Mass the guns" costs of the battle's points (rule 3: the lowest of 1 and 2 that meets it)
CORPS_MEN_A_GUN = 2500   # every corps brings a gun of its own to each 2,500 men (a corps of 25,000: ten guns)
CORPS_GUN_FEAR = 0.5     # heart a line loses in an hour under each ten of the corps' own guns before it
CORPS_GUN_CAP = 0.75     # ... in one hour, at most
MASS_FEAR = 1.5          # massed guns: their fear on the part they are turned on, against the same guns unmassed
MASS_HOURS = 3           # massed for fewer hours than this the guns break nothing: no commander masses for less
MASS_SURE = 10           # a careful commander masses where his massed guns can bring the line this near its
#                          breaking before the next stop (half of `WAVER_MARGIN`: horse and foot do the rest)
NO_GUN_CORPS = "You have no gun corps in this battle. Each corps' own guns stay with it."
# what a battery is doing, in the record: firing · silenced · ridden down · limbered up · gone with its army
GUNS_FIRE, GUNS_SILENT, GUNS_RIDDEN, GUNS_LIMBER, GUNS_GONE = 0, 1, 2, 3, 4
# Row FUN, FUN-B6 — a further gun corps tells less (law 14, amended). Tuned on the
# measure's dice 0-11 (0.5 as built and 0.35: a second gun corps still added more
# than the first; 0.25: less) and judged on dice 20-39 (tools/_funb6_measure.py).
SHARE_STEP = 0.25        # of the gun corps next door at one edge, what each after the largest counts of the one before

# kind -> (the feature of one part, the word for the other two, the defender's
# edge there, his edge elsewhere). The three edges average one: the ground
# shifts the defender's advantage between the parts and never changes its sum.
_GROUND = {
    "plains": ("village", "open", 1.06, 0.97),
    "forest": ("wood", "open", 1.16, 0.92),
    "hills": ("ridge", "slope", 1.16, 0.92),
    "mountains": ("heights", "pass", 1.20, 0.90),
    "urban": ("town", "fields", 1.20, 0.90),
    "river_crossing": ("ford", "stream", 0.80, 1.10),
}

_WHERE = {
    "village": "by the village", "open": "in the open", "wood": "in the wood",
    "ridge": "on the ridge", "slope": "on the slope", "heights": "on the heights",
    "pass": "in the pass", "town": "in the town", "fields": "in the fields",
    "ford": "at the ford", "stream": "along the stream",
}

_ORDINALS = ("", "first", "second", "third", "fourth", "fifth", "sixth", "seventh",
             "eighth", "ninth", "tenth", "eleventh", "twelfth")


# ═══════════════════════════════════════════════════════════════════════
# The seam, and the arming
# ═══════════════════════════════════════════════════════════════════════

def the_field_fights() -> bool:
    """FUN-B1's seam — a FUNCTION, not a module lever (the code-health ratchet
    caps those). Up: in a played campaign whose scenario authors the
    `battlefield` block, a field battle is fought on the field. Down: every
    battle is the one throw, as before the session.

    It is held down two ways: a tool's `--seam
    backend.game_logic.battle_field:the_field_fights=False`, and the
    environment (`INK_IRON_FIELD=0`). The suite pins the second
    (`tests/conftest.py`) as it pins the scenario and the seed, because a
    variable reaches what a patch cannot — the driver's children and the
    sandboxed backends — so every board recorded before the field replays
    under the rules it was recorded under; the field's own tests raise it."""
    return os.environ.get("INK_IRON_FIELD", "") != "0"


def a_wing_fights_by_its_nature() -> bool:
    """FUN-B2's seam (a function). Up: a part's commander sets its pace by his
    nature (law 8). Down: every part fights at one pace — FUN-B1's exchange,
    loss for loss (pinned)."""
    return True


def the_hand_is_given() -> bool:
    """FUN-B2's seam (a function). Up: a key battle the player orders waits
    for his card and stops for his words (`battle_hand`), and both commanders
    hold the battle's points. Down: no battle waits and no point is spent —
    every field battle is fought whole, as FUN-B1 fought it."""
    return True


def a_field_battle_opens_no_day() -> bool:
    """FUN-B2's seam (a function). Up: a battle fought on the field opens no
    day of clashes on the old table — its eight hours ARE the day
    (`combat_executor._after_the_battle_no_day_on_the_field`). Down: a field
    battle that does not decide opens the day's table, as FUN-B1 left it."""
    return True


def a_corps_comes_by_its_road() -> bool:
    """FUN-B3's seam (a function). Up: a corps comes onto the field by the
    road its row carries and in its own hour (law 12). Down: every row fights
    as FUN-B2 fought it — on the field from dawn, or at the sixth hour where
    its side is hardest pressed."""
    return True


def a_road_hits_the_flank() -> bool:
    """FUN-B3's seam (a function). Up: the enemy blocks of a part that a corps
    came in on from a flank or from behind count an enemy on their flank for
    nerve. Down: a road moves where and when a corps comes in, and no more."""
    return True


def a_corps_behind_closes_the_road() -> bool:
    """FUN-B3's seam (a function; the user's answer in Plan Mode: "Yes, the
    road is closed"). Up: a corps that comes up behind the enemy from a
    province beside the one his army would leave carries `closes`; while it
    stands behind his line his road back to that province is closed — said on
    the card, on the field and in the line that says why, and RULED once the
    field has been fought: a beaten army may not retreat into it
    (`combat_executor._roads_closed`, `WorldState.roads_closed_to`). The
    review: the road was closed from the order of battle, before the fight —
    for a corps that never reached the field. Down: nothing is said, and the
    retreat's rules are as they were."""
    return True


def the_men_shown_are_the_men_who_fought() -> bool:
    """FUN-B3's seam (a function; the user's answer: "The men who fought").
    Up: a field battle's end screen and its "Why:" count the men who stood on
    the field, and name the whole corps where only a part came. Down: they
    count every corps whole, as before."""
    return True


def a_day_lost_says_how() -> bool:
    """FUN-B3's seam (a function; the user's answer: "Keep the banner, fix the
    line"). Up: where no army gave way and the game still names a winner, the
    field's line says how the day went. Down: "Neither line broke before
    night." alone."""
    return True


def the_horse_charges() -> bool:
    """FUN-B3's seam (a function; the user's word, November 29, 2026: "do
    cavalry behave differently? if not, assure they do"). Up: shaken men break
    at a charge — a wavering block with enemy horse standing before it loses
    `CHARGE_NERVE` once, there and then (men in square do not: the game's own
    Tactical Triangle); and horse that comes up behind the enemy is held back
    there, like the Guard, until it is loosed. It moves heart, never weight
    (the field's laws). Down: a block of horse fights as a block of foot, as
    FUN-B1 fought it — its charge a word and no more — and horse behind the
    enemy goes straight into his rear."""
    return True


def the_hand_reaches_the_turn() -> bool:
    """FUN-B4's seam (a function; `docs/SYSTEMS_REFERENCE.md` §246). Up: a
    pitched battle the player's marshal LEADS — as attacker or as defender —
    that begins while the turn turns waits for the player's card and stops for
    his words: the turn is fought ahead on a copy of the board, stops at that
    battle's door, and goes on after his last word (`battle_hand`
    `through_the_turn`). Down: the marshal commands it, as FUN-B2 left it (the
    user's "Marshal commands", November 28, 2026, with the hand there homed as
    this session)."""
    return True


def a_gift_is_shown_where_it_tells() -> bool:
    """FUN-B3's seam (a function). Up: a corps' row carries its commander's
    gift where it told in this battle, and his title of victory. Down: none."""
    return True


# ── Row FUN, Session FUN-B5: the guns (law 14). Every seam below but the
# first also needs the first: with `the_guns_stand_back` down there is no
# battery, no gun next door, and the battle is FUN-B4's.

def the_guns_stand_back() -> bool:
    """FUN-B5's first seam (a function; the user's word, December 4, 2026:
    "they don't need to be in the same space as what they hit"). Up: where a
    side has a line to stand behind, its gun corps stands as a BATTERY behind
    one part of it, fires into the part in front and the parts beside, is not
    reached by muskets, and takes the heart of the men under it. Down: a block
    of guns fights in the line as a block of foot, as FUN-B4 fought it."""
    return True


def the_guns_fire_from_next_door() -> bool:
    """FUN-B5's seam (a function). Up: a gun corps in a province beside the
    battle's fires in from its own side's edge (`setup["edge_guns"]`) — heart
    only, at `EDGE_SHARE`. Down: guns next door do nothing unless they
    answered the call, and those that did come onto the field."""
    return True


def the_guns_place_is_chosen() -> bool:
    """FUN-B5's seam (a function; the user's answer: "I choose on the card").
    Up: a battery stands behind the part the card gives it (the row's `post`),
    else where its lead would put it as the man he is; a gun corps that
    answered the call from next door is brought up or kept there by the card,
    else by the lead's nature (`combat_executor._field_guns`). Down: every
    battery stands behind the centre, and every gun corps that answered the
    call comes up."""
    return True


def the_guns_mass() -> bool:
    """FUN-B5's seam (a function). Up: "Mass the guns" moves nothing — every
    gun of the side that can bear turns all its fire on the part named until
    the next stop. Down: the word re-posts the batteries behind that part
    (FUN-B2's "the guns move there")."""
    return True


def the_guns_duel() -> bool:
    """FUN-B5's seam (a function). Up: a battery firing into a part with an
    enemy battery behind it spends a share of that fire on those guns; the
    one that takes the heavier fire for its size falls silent for the day.
    Down: guns never fire at guns."""
    return True


def the_horse_takes_the_guns() -> bool:
    """FUN-B5's seam (a function). Up: a battery whose line is gone, or behind
    which the enemy has come, is ridden down where enemy horse stands. Down:
    it always limbers up and pulls back."""
    return True


def the_guns_break_the_square() -> bool:
    """FUN-B5's seam (a function). Up: men in square lose heart half again as
    fast under the guns (the game's own Tactical Triangle: a square is the
    guns' target). Down: a square is frightened as any line."""
    return True


def commanders_mass_their_guns() -> bool:
    """FUN-B5's seam (a function). Up: a commander left to it — ours, and
    every enemy's — masses his guns at a stop as the man he is. Down: only
    the player's own word masses them."""
    return True


def every_corps_brings_guns() -> bool:
    """FUN-B5's seam (a function; the user's word, December 5, 2026: "give
    all units some guns just make the main gun units do more and able to
    bombard"). Up: every corps that is not a battery brings guns of its own —
    one to each `CORPS_MEN_A_GUN` men — which stand in its line, fire only at
    the enemy line in front of it, and take a little of that line's heart each
    hour (heart alone: their weight is in the corps' own fire already). They
    share their line's fate. A GUN CORPS does more: it has many more guns, it
    reaches the part beside, it fires in from next door, it is massed, it
    duels, and it kills. Down: only a gun corps has guns."""
    return True


def a_shaken_army_is_told_as_shaken() -> bool:
    """FUN-B5's seam for a fault of FUN-B1's words, found in the real game on
    December 6 ("Mack's army gave way in the first hour under its losses" -
    85 men, his army still shaken from a defeat two turns before). Up: a lead
    that came onto the field near his breaking point and went in the first
    two hours is said to have been shaken when the day began. Down: the day's
    end says "under its losses", as FUN-B4 said it. Words alone: no block,
    loss or hour moves (`tools/_funb5_fingerprint.py`: 252 of the 1,308 kept
    battles say the new line, every loss the same)."""
    return True


def a_corps_the_day_ended_before_never_came() -> bool:
    """FUN-B5's seam for a fault of FUN-B1's and FUN-B3's record, found in the
    real game on December 6 (Berthier wrote that Teulie's corps arrived; the
    end screen said the day ended before he came up). Up: a corps that marched
    to the battle and was still off the field when the day ended is marked
    `day_ended` (`combat_executor._day_ended_before_they_came`), so Berthier's
    arrival line, the command window's and the rescue in the book of incidents
    read the field. Down: nothing is marked, as FUN-B4 had it - a rescue it
    wrote moves a marshal's bond, so the road (`tools/_funb5_road.py`) reads
    FUN-B4's board only with this seam down too."""
    return True


def a_further_gun_corps_tells_less() -> bool:
    """FUN-B6's seam for the proposal's smaller item (`docs/GAMEPLAY_REVIEW_
    2026_11_28.md` §12, §13; FUN-B5's C3, missed: a second gun corps next door
    added more than the first). Up: of a side's gun corps firing in from next
    door at one edge, the largest counts `EDGE_SHARE` of a gun on the field and
    each after it `SHARE_STEP` of the one before it (law 14). Down: each counts
    `EDGE_SHARE`, as FUN-B5 had it."""
    return True


def the_chase_names_its_horse() -> bool:
    """FUN-B6's seam RIDERS (December 7, 2026 — the sibling sweep of the
    session's chase line, found by the blind reading's battle and kept when the
    chase's haul was taken out; a defect of FUN-B1's): up, the chase's hour line
    names the horse that rides the beaten army down as every line names a corps
    (`_riders`: "Murat's horse rides down the beaten army."). FUN-B1's line put
    the army's lead's name on whatever horse rode ("Ney's horse rides down the
    beaten army" of Murat's cavalry). Words only: no figure, no event, no block
    moves. Down: the lead's name, as FUN-B1 to FUN-B5 had it."""
    return True


def guard_shock() -> int:
    """The Guard's blow on the lead it falls on — the game's own figure
    (`battle_day.GUARD_SHOCK`, NP-D1), 0 with its numbers switched off."""
    from backend.game_logic import battle_day
    return int(battle_day.GUARD_SHOCK) if battle_day.the_guards_numbers_bite() else 0


def stops_of(hours: int) -> List[int]:
    """The hours after which the day stops for a word: three rounds (after
    the third and the sixth hour of eight)."""
    hours = max(1, int(hours))
    return sorted({max(1, hours * 3 // 8), max(2, hours * 3 // 4)} - {hours})


def _int_or(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):   # FUNB1-13: a save's `Infinity` is a float JSON reads
        return int(default)


def clean_block(raw: Any) -> Optional[Dict[str, int]]:
    """The `battlefield` block, clamped (`modding/validator.py` reports the
    same bounds). None when absent or not a mapping — the field stays off."""
    if not isinstance(raw, dict):
        return None
    out: Dict[str, int] = {}
    for key, default in _DEFAULTS.items():
        lo, hi = _BOUNDS[key]
        out[key] = max(lo, min(hi, _int_or(raw.get(key, default), default)))
    return out


def _moments(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    if not isinstance(value, dict):
        value = {}
        world.moments = value
    return value


def install(world, data: Dict[str, Any]) -> None:
    """`WorldState.from_dict`, beside the other installs: a save's
    `moments.battlefield` is the store; a scenario's top-level `battlefield`
    is the authored block. Writes NOTHING on a world that authors none."""
    data = data or {}
    moments = data.get("moments")
    saved = moments.get(STORE_KEY) if isinstance(moments, dict) else None
    block = clean_block(saved.get("block") if isinstance(saved, dict) else None)
    if block is None:
        block = clean_block(data.get(STORE_KEY))
    if block is None:
        return
    _moments(world)[STORE_KEY] = {"block": block}


def backfill(world, scenario_data: Dict[str, Any]) -> bool:
    """A save of a scenario that NOW authors the block, from before the field,
    gains it on load (`save_manager._backfill_battlefield`). A save carrying a
    store is never overwritten."""
    if armed(world):
        return False
    block = clean_block((scenario_data or {}).get(STORE_KEY))
    if block is None:
        return False
    _moments(world)[STORE_KEY] = {"block": block}
    return True


def store(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    value = value.get(STORE_KEY) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


def armed(world) -> bool:
    return bool(store(world).get("block")) if world is not None else False


def rule(world, key: str) -> int:
    block = store(world).get("block") or {}
    return _int_or(block.get(key), _DEFAULTS[key])


def fights(world) -> bool:
    """Is a field battle of this world fought on the field? The seam, the
    scenario's block and a campaign the game itself holds — all three."""
    if world is None or not the_field_fights() or not armed(world):
        return False
    from backend.game_logic.campaign_variance import campaign_is_served
    return campaign_is_served(world)


# ═══════════════════════════════════════════════════════════════════════
# What the executor hands over
# ═══════════════════════════════════════════════════════════════════════

def corps_row(marshal, men: float, lead: bool, late: bool, world=None,
              rout_base: int = 25, more: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """One corps as the field reads it: plain reads of the marshal, and the
    men he ENGAGED (the executor's `_committed_weight` — the split's own
    arithmetic). `more` (FUN-B3): the keys law 12 reads — `road`, `hour`,
    `from`, `whole`, `gift`, `title`, `closes` — written only where they say
    something, so a row without them is FUN-B2's row. FUN-B5 (law 14): a gun
    corps' `guns` (its number of guns), its `post` (the part the card puts it
    behind), and — for one that answered the call from next door — `next_door`
    with the `edge` it would have fired in from had it been kept there."""
    from backend.display_names import nature_of
    nature = str(getattr(getattr(marshal, "personality", ""), "value",
                         getattr(marshal, "personality", "")) or "").lower()
    sovereign = bool(getattr(marshal, "is_sovereign", False))
    if sovereign and world is not None and getattr(marshal, "nation", None) != getattr(
            world, "player_nation", None):
        nature = "aggressive"            # an enemy sovereign plays bold (`nature_of`)
    arm = ("cavalry" if getattr(marshal, "cavalry", False)
           else "artillery" if getattr(marshal, "artillery", False) else "infantry")
    row: Dict[str, Any] = {
        "name": str(getattr(marshal, "name", "") or ""),
        "nation": str(getattr(marshal, "nation", "") or ""),
        "men": max(0, int(men)),
        "arm": arm,
        "nature": nature,
        "nature_shown": str(nature_of(marshal, world).get("nature") or ""),
        "morale": max(0, min(100, _int_or(getattr(marshal, "morale", 100), 100))),
        "rout_at": _int_or(marshal.get_rout_threshold(rout_base)
                           if hasattr(marshal, "get_rout_threshold") else rout_base, rout_base),
        "lead": bool(lead),
        "sovereign": sovereign,
        "late": bool(late),
    }
    for key, value in (more or {}).items():
        if key in ("road", "from", "title", "post", "edge") and value:
            row[key] = str(value)
        elif key in ("hour", "whole", "guns") and _int_or(value, 0) > 0:
            row[key] = _int_or(value, 0)
        elif key in ("closes", "square", "next_door") and value:
            row[key] = 1
        elif key == "gift" and isinstance(value, dict) and value.get("name"):
            row[key] = {"name": str(value["name"]), "says": str(value.get("says") or ""),
                        "at": str(value.get("at") or "")}
    return row


def setup(world, region: str, terrain: str, attacker: List[Dict[str, Any]],
          defender: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The field as it stands before the first hour — what `fight` reads, and
    where it leaves what was fought (`setup["fought"]`)."""
    return {
        "hours": rule(world, "hours"),
        "block_men": rule(world, "block_men"),
        "region": str(region or ""),
        "terrain": str(terrain or ""),
        "attacker": [dict(row) for row in attacker if int(row.get("men") or 0) > 0],
        "defender": [dict(row) for row in defender if int(row.get("men") or 0) > 0],
    }


def ground_of(terrain: str, region: str) -> Dict[str, Any]:
    """The province's ground laid over the three parts. Which part holds the
    feature is the province's own — the same field every time it is fought."""
    kind = str(terrain or "")
    feature, plain, edge, elsewhere = _GROUND.get(kind, ("open", "open", 1.0, 1.0))
    at = PARTS[zlib.crc32(f"{region}|{kind}".encode("utf-8")) % len(PARTS)]
    return {
        "kind": kind,
        "features": {part: (feature if part == at else plain) for part in PARTS},
        "edge": {part: int(round((edge if part == at else elsewhere) * 100)) for part in PARTS},
    }


def _share_out(total: int, weights: Sequence[float]) -> List[int]:
    """`total` split by `weights` in whole men that sum to it (largest
    remainder; ties to the earlier)."""
    total = max(0, int(total))
    if not weights:
        return []
    whole = float(sum(weights)) or 1.0
    exact = [total * float(w) / whole for w in weights]
    out = [int(x) for x in exact]
    order = sorted(range(len(out)), key=lambda i: (-(exact[i] - out[i]), i))
    for i in order[:max(0, total - sum(out))]:
        out[i] += 1
    return out


def gun_row(name: str, nation: str, men: int, edge: str, seen: bool = True, more: Optional[Dict[str, Any]] = None
            ) -> Dict[str, Any]:
    """FUN-B5 (law 14): one gun corps NEXT DOOR as the field reads it — a row
    of `setup["edge_guns"][side]`, never a corps of the field. `edge`: the edge
    of the field it fires in from, in its own side's frame (`EDGES`). `seen`:
    may the player be told whose guns they are (the fog law: his own always;
    an enemy's only where he sees that corps on the map). `more`: `from` (the
    province — the player's own corps alone), `answered` (it answered the call
    and could have been brought up), `hour` and `road` (when and how it would
    have come), `nature_shown`."""
    row: Dict[str, Any] = {
        "name": str(name or ""), "nation": str(nation or ""),
        "men": max(0, int(men)), "guns": max(1, int(men) // MEN_A_GUN),
        "edge": edge if edge in EDGES else "own", "seen": 1 if seen else 0,
    }
    for key, value in (more or {}).items():
        if key in ("from", "road", "nature_shown") and value:
            row[key] = str(value)
        elif key == "hour" and _int_or(value, 0) > 0:
            row[key] = _int_or(value, 0)
        elif key == "answered" and value:
            row[key] = 1
    return row


def _reach(post: str) -> tuple:
    """Law 14: the parts a battery behind `post` can fire into — the part in
    front and the parts beside it; a wing's battery cannot reach the far wing."""
    return (post,) + (("left", "right") if post == "centre" else ("centre",))


class _Block:
    __slots__ = ("id", "side", "corps", "arm", "men0", "lost", "mood", "at", "was",
                 "flank", "free", "flanked", "wavered", "fresh", "has", "came", "rear", "charged",
                 "post", "guns", "silent", "limber", "hits", "shelled", "took", "own")

    def __init__(self, block_id: str, side: int, corps: int, arm: str, men: int):
        self.id = block_id
        self.side = side
        self.corps = corps
        self.arm = arm
        self.men0 = max(1, int(men))
        self.has = max(0, int(men))            # what it can lose (a share of nothing loses nothing)
        self.lost = 0.0
        self.mood = STEADY
        self.at = OFF
        self.was = ""
        self.flank = False
        self.free = False
        self.flanked = 0
        self.wavered = False
        self.fresh = 1.0
        self.came = ""                         # FUN-B3: the part it came in on from a flank or the rear
        self.rear = False                      # ... and whether it stands BEHIND the enemy's line there
        self.charged = 0                       # FUN-B3: 1 — horse charged it home; 2 — it stood in square
        # FUN-B5 (law 14). A battery: the part it stands behind, its guns, whether it
        # is out for the day (GUNS_SILENT / GUNS_RIDDEN), the hour it is limbered up
        # through, the hits of the duel. A block of the line: the heart the guns took
        # (`took`: the same, as the record shows it — hundredths of its heart at dawn).
        self.post = ""
        self.guns = 0
        self.silent = 0
        self.limber = 0
        self.hits = 0.0
        self.shelled = 0.0
        self.took = 0
        self.own = 0.0                         # a block of the line: its share of its corps' own guns

    @property
    def men(self) -> int:
        return max(0, self.men0 - int(self.lost))


# ═══════════════════════════════════════════════════════════════════════
# The day
# ═══════════════════════════════════════════════════════════════════════

class _Field:
    """One battle's field. Side 0 attacks, side 1 defends."""

    def __init__(self, setup_: Dict[str, Any], bodies: Sequence[float],
                 strength: Sequence[float], price: Sequence[float], rng,
                 routs: Sequence[Optional[Callable[[int, int], bool]]],
                 not_before: Sequence[int] = (1, 1)):
        self.hours = max(1, _int_or(setup_.get("hours"), _DEFAULTS["hours"]))
        self.block_men = max(1, _int_or(setup_.get("block_men"), _DEFAULTS["block_men"]))
        source = rng if rng is not None else random
        self.rng = random.Random(source.getrandbits(64))        # law 5
        self.rows = [[dict(row) for row in setup_.get(name) or []] for name in SIDES]
        # FUN-B3 (law 12): does any corps of this battle come by a road? With
        # none — and with the seam down — every branch below is FUN-B2's
        self.roaded = a_corps_comes_by_its_road() and any(
            str(row.get("road") or "") in ROADS for rows in self.rows for row in rows)
        self.came_by: Dict[tuple, tuple] = {}             # (side, corps name) -> (hour, part, road)
        # FUN-B5 (law 14): the gun corps that stand as batteries behind their
        # line, and the guns next door. With neither — and with the seam down —
        # `guns_on` is False and every branch below is FUN-B4's
        self.battery = [self._batteries(side) for side in (0, 1)]
        for side in (0, 1):
            for index in self.battery[side]:
                self.rows[side][index]["battery"] = 1
        self.edge_guns = self._edge_guns(setup_)
        # ... and every corps' own guns (the user's word, December 5: "give all
        # units some guns"): with that seam up every field battle has guns
        self.own_guns = bool(the_guns_stand_back() and every_corps_brings_guns())
        self.guns_on = bool(self.battery[0] or self.battery[1] or self.edge_guns[0] or self.edge_guns[1]
                            or self.own_guns)
        self.line_guns: Dict[str, List[int]] = {}         # part -> each side's corps guns that fired there, this hour
        self.massed = ["", ""]                            # the part each side's guns are massed on
        self.silenced: Dict[tuple, int] = {}              # (side, part) -> batteries fallen silent behind it
        self.shots: List[List[Any]] = []                  # the hour's shots, for the record
        self.under: Dict[str, List[int]] = {}             # part -> the guns on each side's line there, this hour
        self.gun_fates: List[tuple] = []                  # (hour, what, side, corps, by)
        self.guns_opened: set = set()                     # the batteries whose first fire has been told
        self.pool = [max(1, int(bodies[0])), max(1, int(bodies[1]))]
        self.strength = [max(1.0, float(strength[0])), max(1.0, float(strength[1]))]
        self.price = [max(0.0, float(price[0])), max(0.0, float(price[1]))]
        self.routs = list(routs) + [None, None]
        self.not_before = [int(not_before[0]), int(not_before[1])]   # law 7(c)
        # FUN-B2 (law 9): the hand — a side each; {} is FUN-B1's day
        hand = setup_.get("hand") if isinstance(setup_.get("hand"), dict) else {}
        self.hand = [dict(hand.get(name) or {}) if isinstance(hand.get(name), dict) else {}
                     for name in SIDES]
        self.seats = [dict(h.get("seats") or {}) if isinstance(h.get("seats"), dict) else {}
                      for h in self.hand]
        self.plan = [(str(h.get("weight") or ""), str(h.get("mode") or "")) for h in self.hand]
        self.purse = [max(0, _int_or(h.get("points"), 0)) for h in self.hand]
        self.purse_of = list(self.purse)
        self.told: List[Dict[str, tuple]] = [{}, {}]      # part -> (word, the hour it was given)
        self.guard_in = [0, 0]                            # the hour each side's Guard went in
        self.halted = 0                                   # law 11: the stop the day waits at
        self.at_card = False                              # ... or the card, before the first hour
        self.broke_off: Optional[int] = None
        self.next_events: List[Dict[str, Any]] = []
        self.words_said: List[Dict[str, Any]] = []
        self.holder: Dict[tuple, int] = {}                # (side, part) -> the corps that commands it
        self.posture: List[Dict[str, str]] = [{}, {}]
        self.pace: Dict[str, int] = {}
        self.posture_told: set = set()
        self.spent: Optional[int] = None
        self.destroyed: Optional[int] = None   # law 14 (g): the army that left because no man of it was left
        self.ground = ground_of(setup_.get("terrain"), setup_.get("region"))
        self.blocks: List[_Block] = []
        for side in (0, 1):
            self._raise(side)
        self.per_man = [self.strength[s] / float(sum(b.men0 for b in self._of(s)) or 1)
                        for s in (0, 1)]
        self.lost = [0.0, 0.0]
        self.carried: Dict[str, int] = {}
        self.stood: Dict[tuple, bool] = {}
        self.gone: Dict[tuple, int] = {}
        self.gave_way: Optional[int] = None
        self.gave_way_hour = 0
        self.first_carry: Dict[int, tuple] = {}
        self.turned: Dict[int, bool] = {}
        self.hour = 0
        self.push = {part: 0 for part in PARTS}   # + : the attacker gains ground
        self.events: List[Dict[str, Any]] = []
        self.timeline: List[Dict[str, Any]] = []
        self.plan_seats: List[Dict[str, str]] = [{}, {}]     # law 12: where an "own" road goes in
        for side in (0, 1):
            self._deploy(side)
        if self.roaded:
            self.plan_seats = [self._plan_seats(0), self._plan_seats(1)]
        if self.guns_on:
            self.edge = self._edges()              # (the posts read each part's odds)
            self._post_guns()                      # law 14: the batteries behind their line
        self.opening = {b.id: b.at for b in self.blocks}
        self.dawn_line = self._dawn_guns()         # law 14: every corps' own guns, as the lines stand at dawn
        self.edge = self._edges()
        self.stops = stops_of(self.hours)
        self.dawn_seats = [self.seats_now(side) for side in (0, 1)]
        self.dawn_command: Dict[tuple, str] = {}       # (side, part) -> who commanded it at dawn
        for side in (0, 1):
            for part in PARTS:
                row = self._commander(side, part)
                if row is not None:
                    self.dawn_command[(side, part)] = str(row["name"])

    # ── the men ──────────────────────────────────────────────────────────

    def _of(self, side: int) -> List[_Block]:
        return [b for b in self.blocks if b.side == side]

    def _engaged(self, side: int, part: str) -> List[_Block]:
        return [b for b in self.blocks if b.side == side and b.at == part and b.mood != BROKEN]

    def _lead(self, side: int) -> Dict[str, Any]:
        for row in self.rows[side]:
            if row.get("lead"):
                return row
        return self.rows[side][0] if self.rows[side] else {"name": "", "nature": ""}

    def _raise(self, side: int) -> None:
        rows = self.rows[side]
        if not rows:
            rows.append({"name": "", "nation": "", "men": self.pool[side], "arm": "infantry",
                         "nature": "", "nature_shown": "", "morale": 100, "rout_at": 25,
                         "lead": True, "sovereign": False, "late": False})
        shares = _share_out(self.pool[side], [max(1, int(r["men"])) for r in rows])
        counts = [max(1, min(MAX_BLOCKS_A_CORPS, int(round(men / float(self.block_men)))))
                  for men in shares]
        self._screen(rows, counts, side)
        for index, (row, men) in enumerate(zip(rows, shares)):
            row["men"] = men
            count = counts[index]
            row["blocks"] = []
            own = 0
            if self.own_guns and not row.get("battery"):
                # law 14: the corps' own guns — a gun corps that fights in the line
                # (it has no line to stand behind) brings every gun it has
                own = (self._guns_of(row) if row.get("arm") == "artillery"
                       else max(1, int(round(men / float(CORPS_MEN_A_GUN)))))
                row["own_guns"] = own
            for part_men in _share_out(men, [1] * count):
                block = _Block(f"{'ad'[side]}{len(self._of(side))}", side, index,
                               str(row.get("arm") or "infantry"), part_men)
                block.own = own * part_men / float(max(1, men))
                self.blocks.append(block)
                row["blocks"].append(block.id)

    # ── the roads (FUN-B3, law 12) ───────────────────────────────────────

    def _road(self, row: Dict[str, Any]) -> str:
        """The road a corps comes by — "" for one that stands on the field at
        dawn, and for every corps of a battle with no road in it. The guns
        come up behind their own line whatever province they fire from."""
        if not self.roaded:
            return ""
        road = str(row.get("road") or "")
        if road not in ROADS:
            return ""
        return ROAD_OWN if row.get("arm") == "artillery" else road

    def _marches(self, row: Dict[str, Any]) -> bool:
        """Is this corps off the field at dawn? One that comes by a road, and
        FUN-B1's corps that came up at the last hour."""
        return bool(self._road(row)) or bool(row.get("late"))

    def _hour_of(self, row: Dict[str, Any]) -> int:
        """The hour a corps comes onto the field (1: it stands there at dawn)."""
        last = min(LATE_HOUR, self.hours)
        if self._road(row):
            return max(1, min(_int_or(row.get("hour"), last), last))
        return last if row.get("late") else 1

    @staticmethod
    def _held_back_kind(row: Dict[str, Any]) -> bool:
        """The horse and the Guard: what a commander holds back (`_deploy`)."""
        return not row.get("lead") and (row.get("arm") == "cavalry" or bool(row.get("sovereign")))

    def _road_place(self, side: int, row: Dict[str, Any]) -> str:
        """Where its road brings a corps: a wing (a PART), RESERVE (the horse
        and the Guard — a Guard that comes up behind the enemy is held back
        THERE, behind his line), BEHIND_SEAT (the enemy's rear — horse too) —
        or "" where the road leaves the place open (it comes up behind its own
        line and goes in where the card sends it)."""
        road = self._road(row)
        if not road:
            return ""
        held_back = self._held_back_kind(row)
        if road == ROAD_BEHIND and not row.get("sovereign") and not (
                held_back and the_horse_charges()):
            return BEHIND_SEAT                         # (the horse too, with its own rule down)
        if held_back:
            return RESERVE
        if road in (ROAD_LEFT, ROAD_RIGHT):
            return _wing(side, road)                       # its own frame -> a part
        return ""

    def _mine(self, side: int) -> tuple:
        """The order a side's line takes its places at dawn: the centre, then
        the wings — the attacker's right first, the defender's left (FUN-B1).
        FUN-B3: a wing that a road will fill is taken last."""
        mine = ("centre", "right", "left") if side == 0 else ("centre", "left", "right")
        if not self.roaded:
            return mine
        due = {self._road_place(side, row) for row in self.rows[side] if self._marches(row)}
        return (mine[0],) + tuple(sorted(mine[1:], key=lambda part: part in due))

    def _screen(self, rows: List[Dict[str, Any]], counts: List[int], side: Optional[int] = None) -> None:
        """Law 12: while corps are still on the road, a line of fewer than
        three blocks is laid as three — the lead screens the whole front, so
        no part of it stands open at dawn for the enemy to walk through.
        (Law 14: a battery is no corps of the line — it neither screens the
        front nor, on the road, asks for a screen.)"""
        guns = self.battery[side] if side is not None else frozenset()
        if not self.roaded or not any(self._marches(row) for i, row in enumerate(rows) if i not in guns):
            return
        line = [i for i, row in enumerate(rows)
                if not self._marches(row) and not self._held_back_kind(row) and i not in guns]
        if not line:
            return
        short = SCREEN_BLOCKS - sum(counts[i] for i in line)
        if short <= 0:
            return
        head = next((i for i in line if rows[i].get("lead")), line[0])
        counts[head] = min(MAX_BLOCKS_A_CORPS, counts[head] + short)

    def to_come(self, side: int) -> List[Dict[str, Any]]:
        """The corps of a side still on the road at this hour, soonest first."""
        by_id = {b.id: b for b in self.blocks}
        rows = [row for row in self.rows[side]
                if self._marches(row) and any(by_id[i].at == OFF for i in row["blocks"])]
        return sorted(rows, key=lambda row: (self._hour_of(row), str(row["name"])))

    def _deploy(self, side: int) -> None:
        """The lead's corps in the centre, the next two on the wings, the rest
        — and the horse, and a sovereign's corps that is not the lead — in
        reserve. A line of three blocks or more leaves no part empty."""
        rows = self.rows[side]
        order = sorted(range(len(rows)),
                       key=lambda i: (not rows[i].get("lead"), -int(rows[i]["men"]), rows[i]["name"]))
        line: List[int] = []
        reserve: List[int] = []
        for i in order:
            row = rows[i]
            if self._marches(row):
                continue                                   # off the field until his hour
            if i in self.battery[side]:
                continue                                   # law 14: behind the line (`_post_guns`)
            if not row.get("lead") and (row.get("arm") == "cavalry" or row.get("sovereign")):
                reserve.append(i)
            else:
                line.append(i)
        reserve += line[3:]
        line = line[:3]
        if not reserve and len(line) == 3:
            spare = sum(len(rows[i]["blocks"]) for i in line[:2])
            if spare >= 4:                                 # the line can spare a reserve
                reserve.append(line.pop())
        mine = self._mine(side)
        by_id = {b.id: b for b in self.blocks}
        for slot, i in enumerate(line):
            for block_id in rows[i]["blocks"]:
                by_id[block_id].at = mine[slot]
        for i in reserve:
            for block_id in rows[i]["blocks"]:
                by_id[block_id].at = RESERVE
        in_line = [b for b in self._of(side) if b.at in PARTS]
        if len(in_line) >= 3:
            for part in mine[1:]:
                if any(b.at == part for b in in_line):
                    continue
                fullest = max(mine, key=lambda p: (sum(1 for b in in_line if b.at == p), p == "centre"))
                donors = [b for b in in_line if b.at == fullest]
                if len(donors) >= 2:
                    donors[-1].at = part
        for b in self._of(side):
            if b.at in PARTS:
                self.stood[(side, b.at)] = True
        self._seat(side)

    # ── the card (FUN-B2, law 9) ─────────────────────────────────────────

    def seat_of(self, side: int, row: Dict[str, Any]) -> str:
        """Where a corps stands, for the card: the place most of its blocks
        hold (the line before the reserve, the centre before a wing); a corps
        not yet on the field, where it will go in ("" — hardest pressed).
        FUN-B3: a corps whose road brings it to a place holds that place.
        FUN-B5: a battery holds no place of the line — `GUNS`."""
        if row.get("battery"):
            return GUNS
        by_id = {b.id: b for b in self.blocks}
        if self._marches(row):
            # (the review) once it has come onto the field its seat is where it
            # stands: the card's seat is not always the one it could take
            up = [by_id[i] for i in row["blocks"] if by_id[i].at != OFF] if self.roaded else []
            if not up:
                place = self._road_place(side, row)
                if place:
                    return place
                seat = self.seats[side].get(row["name"])
                return seat if seat in PARTS else str(self.plan_seats[side].get(row["name"], ""))
            if any(b.rear and b.at in PARTS for b in up):
                return BEHIND_SEAT
        here = [by_id[i].at for i in row["blocks"]]
        if not here:
            return RESERVE
        return max(sorted(set(here)), key=lambda p: (here.count(p), p != RESERVE, p == "centre"))

    def seats_now(self, side: int) -> Dict[str, str]:
        return {row["name"]: self.seat_of(side, row) for row in self.rows[side]}

    def guard_of(self, side: int) -> set:
        """The corps that is this side's Guard: a sovereign's corps that does
        not lead the army. It is the last reserve — the card never seats it in
        the line (law 9)."""
        return {i for i, row in enumerate(self.rows[side])
                if row.get("sovereign") and not row.get("lead")}

    def _seat(self, side: int) -> None:
        """The card's seats laid over the deployment. The card EXCHANGES
        PLACES: the seats are the ones the army was deployed in (FUN-B1's — a
        corps to each part of the line it holds, the rest held back), and the
        card says which corps takes which. A corps named to a seat changes
        places with the corps that holds it — first with one the card sends
        the other way, then with one it sends elsewhere, then with one it does
        not name; a seat whose holder the card keeps there stays his. The
        Guard stays held back. So the card never leaves a part of the line
        empty, never holds back more than was held back, and never fights the
        Guard as a corps of the line — the three seatings the first measure of
        the real build found to be a free win (rule 3, x1.13 against x1.075;
        `docs/SYSTEMS_REFERENCE.md` §244.5). No seats, or every seat as filled
        in: the deployment is untouched."""
        seats = self.seats[side]
        if not seats:
            return
        rows = self.rows[side]
        by_id = {b.id: b for b in self.blocks}
        filled = {i: self.seat_of(side, row) for i, row in enumerate(rows)
                  if not self._marches(row) and not row.get("battery")}
        guard = self.guard_of(side)
        want = dict(filled)

        def asked(j: int) -> str:
            seat = seats.get(rows[j]["name"])
            return seat if seat in PARTS + (RESERVE,) else ""

        for i in sorted(filled):
            seat = asked(i)
            if i in guard or not seat or seat == want[i]:
                continue
            there = [j for j in sorted(want) if j != i and j not in guard and want[j] == seat]
            other = (next((j for j in there if asked(j) == want[i]), None)
                     if there else None)
            if other is None:
                other = next((j for j in there if asked(j) and asked(j) != seat), None)
            if other is None:
                other = next((j for j in there if not asked(j)), None)
            if other is None:
                continue                                   # its holder is kept there: the seat stays his
            want[i], want[other] = seat, want[i]
        if want == filled:
            return                                         # every seat as filled in
        for i, seat in want.items():
            for block_id in rows[i]["blocks"]:
                by_id[block_id].at = seat
        in_line = [b for b in self._of(side) if b.at in PARTS]
        mine = self._mine(side)
        if len(in_line) >= 3:                              # no part left empty that can be held
            for part in mine:
                if any(b.at == part for b in in_line):
                    continue
                fullest = max(mine, key=lambda p: (sum(1 for b in in_line if b.at == p), p == "centre"))
                donors = [b for b in in_line if b.at == fullest]
                if len(donors) >= 2:
                    donors[-1].at = part
        for key in [k for k in self.stood if k[0] == side]:
            del self.stood[key]
        for b in self._of(side):
            if b.at in PARTS:
                self.stood[(side, b.at)] = True

    # ── who commands a part, and what he makes of it (FUN-B2, law 8) ─────

    def _commander(self, side: int, part: str) -> Optional[Dict[str, Any]]:
        """The corps that commands a part: the one with the most men standing
        there when it was first asked, for as long as any of his stand there."""
        blocks = self._engaged(side, part)
        if not blocks:
            return None
        key = (side, part)
        held = self.holder.get(key)
        if held is None or not any(b.corps == held for b in blocks):
            by: Dict[int, int] = {}
            for b in blocks:
                by[b.corps] = by.get(b.corps, 0) + b.men
            held = max(sorted(by), key=lambda i: (by[i], bool(self.rows[side][i].get("lead"))))
            self.holder[key] = held
        return self.rows[side][held]

    def _wish(self, side: int, part: str) -> tuple:
        """(what he does, the pace he wishes his part) — a word given him
        first, answered as the man he is; then his nature; then the plan."""
        row = self._commander(side, part)
        if row is None:
            return ("even", 1.0)
        nature = str(row.get("nature") or "")
        told = self.told[side].get(part)
        if told:
            word, since = told
            if not (nature == "aggressive" and self.hour > since + TOLD_HOURS):
                return ("back", BACK) if word == "back" else ("hold", HOLD)
        if nature == "aggressive":
            return ("press", PRESS)
        if nature == "cautious":
            return ("hold", HOLD) if self._balance(side, part) < CAREFUL_ODDS else ("even", 1.0)
        weight, mode = self.plan[side]
        if mode == "attack" and weight == part:
            return ("press", PRESS)
        if mode == "receive":
            return ("hold", HOLD)
        return ("even", 1.0)

    def _paces(self) -> Dict[str, float]:
        """Each contested part's pace as its two commanders wish it (their
        wishes multiplied) — not yet scaled; and what each commander does."""
        raw: Dict[str, float] = {}
        paced = a_wing_fights_by_its_nature()
        before = [dict(self.posture[0]), dict(self.posture[1])]
        self.posture = [{}, {}]
        for part in PARTS:
            if not self._engaged(0, part) or not self._engaged(1, part):
                continue
            wishes = (self._wish(0, part), self._wish(1, part)) if paced else (("even", 1.0),) * 2
            for side in (0, 1):
                self.posture[side][part] = wishes[side][0]
                was = before[side].get(part)
                told = self.told[side].get(part)
                if (told and was in ("hold", "back") and wishes[side][0] == "press"):
                    # the word has lapsed: a bold man will be held no longer
                    self.events.append({"t": "lapse", "side": SIDES[side], "part": part,
                                        "corps": self._commander(side, part)["name"]})
                    del self.told[side][part]
            raw[part] = wishes[0][1] * wishes[1][1]
        return raw

    # ── the guns (FUN-B5, law 14) ────────────────────────────────────────

    def _batteries(self, side: int) -> frozenset:
        """Law 14: the rows of a side that stand as BATTERIES behind its line
        — its gun corps, where the side has a line to stand behind at dawn
        without them (a corps that is not guns, is not on the road, and is
        not the horse or the Guard a commander holds back). A gun corps alone
        — or with only held-back corps beside it — fights in the line, as
        FUN-B4 fought it."""
        if not the_guns_stand_back():
            return frozenset()
        rows = self.rows[side]
        guns = [i for i, row in enumerate(rows) if row.get("arm") == "artillery"]
        if not guns:
            return frozenset()
        line = any(row.get("arm") != "artillery" and not self._marches(row)
                   and not self._held_back_kind(row) for row in rows)
        return frozenset(guns) if line else frozenset()

    @staticmethod
    def _edge_guns(setup_: Dict[str, Any]) -> List[List[Dict[str, Any]]]:
        """Law 14: each side's gun corps NEXT DOOR, as the executor listed
        them (`gun_row`) — none with either seam down."""
        out: List[List[Dict[str, Any]]] = [[], []]
        by = setup_.get("edge_guns")
        if not (isinstance(by, dict) and the_guns_stand_back() and the_guns_fire_from_next_door()):
            return out
        for side, name in enumerate(SIDES):
            for raw in by.get(name) or []:
                if not isinstance(raw, dict) or _int_or(raw.get("guns"), 0) <= 0:
                    continue
                gun = dict(raw)
                gun["id"] = f"{'ad'[side]}e{len(out[side])}"
                gun["guns"] = _int_or(raw.get("guns"), 0)
                gun["edge"] = gun.get("edge") if gun.get("edge") in EDGES else "own"
                gun["aim"] = ""
                gun["share"] = EDGE_SHARE
                out[side].append(gun)
            if a_further_gun_corps_tells_less():
                # FUN-B6: of the gun corps at one edge, the largest counts in full
                for edge in EDGES:
                    at = sorted((gun for gun in out[side] if gun["edge"] == edge),
                                key=lambda gun: (-gun["guns"], str(gun.get("name") or ""), gun["id"]))
                    for rank, gun in enumerate(at):
                        if rank:
                            gun["share"] = EDGE_SHARE * SHARE_STEP ** rank
        return out

    @staticmethod
    def _guns_of(row: Dict[str, Any]) -> int:
        """A gun corps' number of guns: the row's own (`guns`, the executor's
        count of the whole corps), else one to each `MEN_A_GUN` men it brings."""
        guns = _int_or(row.get("guns"), 0)
        return guns if guns > 0 else max(1, int(round(int(row.get("men") or 0) / float(MEN_A_GUN))))

    def _gun_post(self, side: int, row: Dict[str, Any]) -> str:
        """The part of its own line a battery stands behind. The card's
        (`post`) where its side's line stands there — else the nearest part
        that line holds; with no card, its lead's choice as the man he is:
        bold — where his odds are best (the plan's weight first); careful —
        where he is hardest pressed; to the letter — the centre."""
        held = [p for p in PARTS if self._engaged(side, p)] or ["centre"]

        def nearest(part: str) -> str:
            if part in held:
                return part
            return "centre" if "centre" in held else held[0]

        if not the_guns_place_is_chosen():
            return nearest("centre")
        # (the card's own choice — kept apart at dawn, so a battery that comes up
        # later stands where the card put it if its line holds that part by then)
        post = str(row.get("chosen") or row.get("post") or "")
        if post in PARTS:
            return nearest(post)
        fought = [p for p in held if self._engaged(1 - side, p)]
        nature = str(self._lead(side).get("nature") or "")
        if nature == "aggressive":
            weight = self.plan[side][0]
            if weight in held:
                return weight
            if fought:
                return max(fought, key=lambda p: (self._balance(side, p), p == "centre"))
        elif nature == "cautious" and fought:
            return min(fought, key=lambda p: (self._balance(side, p), p != "centre"))
        return nearest("centre")

    def _post_guns(self) -> None:
        """Law 14: at dawn every battery is given its post. One on the field
        takes it now; one still on the road takes it when it comes
        (`_guns_come`) — or the nearest part its side then holds."""
        by_id = {b.id: b for b in self.blocks}
        for side in (0, 1):
            for index in sorted(self.battery[side]):
                row = self.rows[side][index]
                blocks = [by_id[i] for i in row["blocks"]]
                for b, guns in zip(blocks, _share_out(self._guns_of(row), [1] * len(blocks))):
                    b.guns = max(1, guns)
                # (the review, December 6: the dawn post was written over the card's
                # choice, and a battery still on the road then took the dawn post —
                # behind the centre where the card had said the left, and the left's
                # corps came up in the same hour)
                row["chosen"] = str(row.get("post") or "")
                row["post"] = self._gun_post(side, row)
                if self._marches(row):
                    continue
                for b in blocks:
                    b.at, b.post = GUNS, row["post"]

    def _guns_come(self, coming: List[tuple]) -> None:
        """Law 14: the batteries whose hour this is unlimber behind their
        line — after the hour's other corps of both sides have come in, so
        each side's guns find the same field."""
        fresh = self.hours / float(self.hours - self.hour + 1)
        for side, row in coming:
            blocks = [b for b in self._of(side) if b.id in row["blocks"] and b.at == OFF]
            if not blocks:
                continue
            post = self._gun_post(side, row)
            row["post"] = post
            for b in blocks:
                b.at, b.post, b.fresh = GUNS, post, fresh
            road = self._road(row)
            self.came_by[(side, str(row["name"]))] = (int(self.hour), GUNS, road)
            self.events.append({"t": "arrive", "side": SIDES[side], "corps": row["name"],
                                "part": post, "road": road, "guns": 1})

    def _fires(self, b: _Block) -> bool:
        """Is this battery in action this hour? On the field, not silenced or
        ridden down, not gone with its army, and not limbered up."""
        return b.at == GUNS and b.mood != BROKEN and not b.silent and self.hour > b.limber

    def _guns_behind(self, side: int, part: str) -> List[_Block]:
        """A side's batteries that stand behind a part of its line (silenced
        ones too; not the ones ridden down or gone)."""
        return [b for b in self.blocks if b.side == side and b.at == GUNS and b.post == part
                and b.mood != BROKEN and b.silent != GUNS_RIDDEN]

    def _gun_state(self, b: _Block) -> int:
        if b.silent == GUNS_RIDDEN:
            return GUNS_RIDDEN
        if b.mood == BROKEN:
            return GUNS_GONE
        if b.silent:
            return GUNS_SILENT
        return GUNS_LIMBER if self.hour <= b.limber else GUNS_FIRE

    def _aim(self, side: int, b: _Block) -> Dict[str, float]:
        """Where a battery's fire goes this hour — {part: its share}. Massed:
        all of it on the part named, where it can reach. Else the part in
        front, with `BESIDE` of it into the parts beside; no enemy in front,
        all of it beside. {} — no enemy line stands in its reach."""
        foe = 1 - side
        reach = _reach(b.post)
        mass = self.massed[side]
        if mass and mass in reach and self._engaged(foe, mass):
            return {mass: 1.0}
        there = [p for p in reach if self._engaged(foe, p)]
        if not there:
            return {}
        if b.post not in there:
            return {p: 1.0 / len(there) for p in there}
        beside = [p for p in there if p != b.post]
        if not beside:
            return {b.post: 1.0}
        aim = {b.post: 1.0 - BESIDE}
        for p in beside:
            aim[p] = BESIDE / len(beside)
        return aim

    def _edge_aim(self, side: int, gun: Dict[str, Any]) -> str:
        """The part a gun corps next door fires into: the part its side has
        massed on; else the part its own edge looks along (a flank's edge, that
        wing; its own rear, the centre) — or, with no enemy line there, the
        nearest part that has one ("" — none stands anywhere)."""
        foe = 1 - side
        mass = self.massed[side]
        if mass and self._engaged(foe, mass):
            return mass
        first = _wing(side, gun["edge"]) if gun["edge"] in ("left", "right") else "centre"
        rest = [p for p in PARTS if p != first]
        if first == "centre":
            rest.sort(key=lambda p: -sum(b.men for b in self._engaged(foe, p)))
        else:
            rest.sort(key=lambda p: p != "centre")
        return next((p for p in [first] + rest if self._engaged(foe, p)), "")

    def _guns_fire(self) -> Dict[str, Any]:
        """The hour's gun fire, read before the exchange: each side's weight
        of fire into each part (`fire`), what of it goes on the enemy battery
        there (`duel`), the guns bearing on his line (`bear` — a gun next door
        counts `EDGE_SHARE`), the guns on each enemy battery (`hits`) and who
        fired at whom (`pairs`). No die is thrown here (law 5)."""
        fire = [{p: 0.0 for p in PARTS}, {p: 0.0 for p in PARTS}]
        duel = [{p: 0.0 for p in PARTS}, {p: 0.0 for p in PARTS}]
        bear = [{p: 0.0 for p in PARTS}, {p: 0.0 for p in PARTS}]
        told = [{p: 0.0 for p in PARTS}, {p: 0.0 for p in PARTS}]    # ... of them, the guns the record may count
        hits: Dict[str, float] = {}
        sent: Dict[str, float] = {}                # the guns each battery put on the enemy's guns
        pairs: List[tuple] = []
        duels = the_guns_duel()
        self.shots = []
        for side in (0, 1):
            if self.massed[side] and not self._engaged(1 - side, self.massed[side]):
                self.massed[side] = ""             # the enemy there is gone: the guns are massed on nothing
        for b in self.blocks:
            if not self._fires(b):
                continue
            side, foe = b.side, 1 - b.side
            aim = self._aim(side, b)
            weight = b.men0 * b.fresh * self.per_man[side]
            row = self.rows[side][b.corps]
            for part in PARTS:
                share = aim.get(part)
                if not share:
                    continue
                his = [e for e in self._guns_behind(foe, part) if self._fires(e)] if duels else []
                on_guns = DUEL_SHARE if his else 0.0
                fire[side][part] += weight * share
                duel[side][part] += weight * share * on_guns
                bear[side][part] += b.guns * share * (1.0 - on_guns)
                told[side][part] += b.guns * share * (1.0 - on_guns)
                self.shots.append([b.id, part, 0, max(1, int(round(b.guns * share * (1.0 - on_guns))))])
                if his:
                    each = b.guns * share * on_guns / float(len(his))
                    sent[b.id] = sent.get(b.id, 0.0) + b.guns * share * on_guns
                    for e in his:
                        hits[e.id] = hits.get(e.id, 0.0) + each
                        pairs.append((b.id, e.id))
                    self.shots.append([b.id, part, 1, max(1, int(round(b.guns * share * on_guns)))])
            if aim and b.id not in self.guns_opened:
                self.guns_opened.add(b.id)
                if not any(e.get("t") == "guns" and e.get("corps") == row["name"]
                           and e.get("side") == SIDES[side] for e in self.events):
                    self.events.append({"t": "guns", "side": SIDES[side], "corps": row["name"],
                                        "part": max(aim, key=lambda p: (aim[p], p == b.post))})
        for side in (0, 1):
            for gun in self.edge_guns[side]:
                part = self._edge_aim(side, gun)
                gun["aim"] = part
                if not part:
                    continue
                bear[side][part] += gun["guns"] * gun["share"]
                seen = bool(gun.get("seen"))           # (the fog law: an unseen corps' guns are not counted out)
                told[side][part] += gun["guns"] if seen else 0
                self.shots.append([gun["id"], part, 0, int(gun["guns"]) if seen else 0])
                if gun["id"] not in self.guns_opened:
                    self.guns_opened.add(gun["id"])
                    self.events.append({"t": "guns", "side": SIDES[side], "part": part,
                                        "corps": gun["name"] if seen else "",
                                        "edge": gun["edge"]})
        # every corps' own guns: they stand in its line and fire at the enemy line in
        # front of it — heart alone, and only where both lines stand
        light = [{p: 0.0 for p in PARTS}, {p: 0.0 for p in PARTS}]
        self.line_guns = self._line_guns()
        if self.own_guns:
            for part in self.line_guns:
                for side in (0, 1):
                    light[side][part] = sum(b.own for b in self._engaged(side, part))
        return {"fire": fire, "duel": duel, "bear": bear, "told": told, "hits": hits, "sent": sent,
                "pairs": pairs, "light": light}

    def _line_guns(self) -> Dict[str, List[int]]:
        """Law 14, every corps' own guns: {part: [the attacker's, the
        defender's]} — the guns of the corps that stand in each side's line
        where BOTH lines stand (the corps' guns fire at the line in front of
        them and at nothing else). {} with the seam down."""
        out: Dict[str, List[int]] = {}
        if not self.own_guns:
            return out
        for part in PARTS:
            lines = (self._engaged(0, part), self._engaged(1, part))
            if lines[0] and lines[1]:
                out[part] = [int(round(sum(b.own for b in lines[0]))),
                             int(round(sum(b.own for b in lines[1])))]
        return out

    def _dawn_guns(self) -> Dict[str, List[int]]:
        """Law 14: the corps' own guns as each side's line stands at dawn —
        {part: [the attacker's, the defender's]}, whether or not an enemy
        stands before them yet (the card shows the player's own alone)."""
        return {part: [int(round(sum(b.own for b in self._engaged(side, part)))) for side in (0, 1)]
                for part in PARTS
                if self.own_guns and (self._engaged(0, part) or self._engaged(1, part))}

    def _guns_tell(self, guns: Dict[str, Any], tilts: Dict[str, float]) -> None:
        """Law 14, after the hour's exchange. THE DUEL: THE HEAVIER FIRE WINS
        — a battery is hurt by the guns on it (by the hour's fortune in its
        part) over the guns it puts on the enemy's, to its own number; two
        that answer each other gun for gun hurt neither. At one whole it falls
        silent for the day and the line it stood behind loses heart — and of
        two batteries that fought each other only the harder hit falls silent.
        THE HEART: every enemy block of the line under the guns loses
        `GUN_FEAR` for each ten guns that bear on it."""
        by_id = {b.id: b for b in self.blocks}
        crossed: List[_Block] = []
        for block_id in sorted(set(guns["hits"]) | set(guns["sent"])):
            e = by_id[block_id]
            tilt = tilts.get(e.post, 1.0)
            luck = tilt if e.side == 1 else 1.0 / tilt     # the part's fortune this hour is the shooter's too
            net = guns["hits"].get(block_id, 0.0) * luck - guns["sent"].get(block_id, 0.0)
            e.hits = max(0.0, e.hits + min(DUEL_CAP, DUEL_AN_HOUR * net / float(max(1, e.guns))))
            if e.hits >= 1.0:
                crossed.append(e)
        spared: set = set()
        for e in sorted(crossed, key=lambda b: (-b.hits, b.id)):
            if e.id in spared:
                continue
            shooters = [by_id[s] for s, target in guns["pairs"] if target == e.id]
            spared.update(s.id for s in shooters)
            e.silent = GUNS_SILENT
            key = (e.side, e.post)
            self.silenced[key] = self.silenced.get(key, 0) + 1
            by = max(shooters, key=lambda b: (b.guns, b.id)) if shooters else None
            who = self.rows[e.side][e.corps]["name"]
            by_name = self.rows[by.side][by.corps]["name"] if by is not None else ""
            self.events.append({"t": "silence", "side": SIDES[1 - e.side], "part": e.post,
                                "corps": by_name, "guns": who})
            self.gun_fates.append((int(self.hour), "silence", e.side, who, by_name))
        square = the_guns_break_the_square()
        for side in (0, 1):
            foe = 1 - side
            for part in PARTS:
                bearing = guns["bear"][side][part]
                light = guns["light"][side][part]       # (the corps' own guns before this line)
                line = self._engaged(foe, part)
                if (bearing <= 0.0 and light <= 0.0) or not line:
                    continue
                # (a gun corps' guns massed on this part frighten `MASS_FEAR` as much)
                massed = MASS_FEAR if (bearing > 0.0 and self.massed[side] == part) else 1.0
                rate = (min(GUN_FEAR_CAP * massed, GUN_FEAR * massed * bearing / 10.0)
                        + min(CORPS_GUN_CAP, CORPS_GUN_FEAR * light / 10.0))
                for b in line:
                    in_square = square and self.rows[foe][b.corps].get("square")
                    b.shelled += rate * (SQUARE_FEAR if in_square else 1.0)
                if bearing <= 0.0:
                    continue                       # (only the corps' own guns: every line is under those)
                # the GUN CORPS' guns on this line, for the record: the ones it may count
                # (-1: under guns, and none of them a corps the player sees — the fog law)
                told = int(round(guns["told"][side][part]))
                self.under.setdefault(part, [0, 0])[foe] = told if told > 0 else -1

    def _guns_keep_their_line(self) -> None:
        """Law 14, as the hour ends. A battery whose own line in front of it
        is gone while the enemy stands there — or behind which the enemy has
        come — is ridden down by his horse, or limbers up and pulls back; a
        battery with no enemy line left in its reach limbers up and follows
        its own line to where it can bear."""
        for side in (0, 1):
            foe = 1 - side
            for part in PARTS:
                guns = self._guns_behind(side, part)
                if not guns:
                    continue
                his = self._engaged(foe, part)
                threat = [b for b in his if b.rear] or ([] if self._engaged(side, part) else his)
                if threat:
                    horse = [b for b in threat if b.arm == "cavalry"]
                    actor = max(horse or threat, key=lambda b: (b.men, b.id))
                    self._guns_lose_their_line(side, part, guns, bool(horse),
                                               self.rows[foe][actor.corps]["name"])
                    continue
                if any(self._engaged(foe, p) for p in _reach(part)):
                    continue
                to = [p for p in PARTS if p != part and self._engaged(side, p)
                      and any(self._engaged(foe, q) for q in _reach(p))]
                if not to:
                    continue
                to.sort(key=lambda p: (p != "centre", self._balance(side, p)))
                moved = [b for b in guns if b.mood != BROKEN and self.hour >= b.limber]
                for b in moved:
                    b.post, b.limber = to[0], self.hour + 1
                for name in sorted({self.rows[side][b.corps]["name"] for b in moved if not b.silent}):
                    self.events.append({"t": "limber", "side": SIDES[side], "corps": name,
                                        "part": to[0], "from": part, "forward": 1})

    def _guns_lose_their_line(self, side: int, part: str, guns: List[_Block], horse: bool,
                              by: str) -> None:
        """The batteries behind a part where their line is gone, or where the
        enemy has come in behind it: ridden down where his horse is (out for
        the day); else limbered up and pulled back behind the nearest part
        their side still holds — or, with nowhere left to go, taken."""
        foe = 1 - side
        ridden = horse and the_horse_takes_the_guns()
        held = [p for p in PARTS if p != part and self._engaged(side, p)
                and not any(b.rear for b in self._engaged(foe, p))]
        if not ridden and not held:
            ridden = True                          # nowhere to pull back to: the guns are taken
        names = sorted({self.rows[side][b.corps]["name"] for b in guns})
        if ridden:
            for b in guns:
                b.silent = GUNS_RIDDEN
            for name in names:
                self.events.append({"t": "ridden", "side": SIDES[foe], "corps": by, "guns": name,
                                    "part": part, "horse": 1 if horse else 0})
                self.gun_fates.append((int(self.hour), "ridden" if horse else "taken", side, name, by))
            return
        held.sort(key=lambda p: (p != "centre", -sum(b.men for b in self._engaged(side, p))))
        for b in guns:
            b.post, b.limber = held[0], self.hour + 1
        for name in names:
            self.events.append({"t": "limber", "side": SIDES[side], "corps": name,
                                "part": held[0], "from": part})

    def _guns_that_bear(self, side: int, part: str, hour: Optional[int] = None) -> List[tuple]:
        """The gun corps of a side whose fire can be turned on a part: the
        batteries on the field that are not out of action and reach it, and
        every gun corps next door — (name, guns, where it stands). `hour`:
        only the batteries that will be in action in that hour (one limbering
        until then fires after it: the review, R1-5)."""
        out: List[tuple] = []
        for index in sorted(self.battery[side]):
            blocks = [b for b in self._of(side) if b.corps == index and b.at == GUNS
                      and b.mood != BROKEN and not b.silent and (hour is None or hour > b.limber)]
            if blocks and any(part in _reach(b.post) for b in blocks):
                out.append((str(self.rows[side][index]["name"]), sum(b.guns for b in blocks),
                            blocks[0].post))
        for gun in self.edge_guns[side]:
            out.append((str(gun["name"]), int(gun["guns"]), NEXT_DOOR))
        return out

    def _left_unanswered(self, side: int, part: str) -> List[tuple]:
        """Massing on `part`, said before the press: this side's batteries that
        would turn away from enemy guns now firing on them — (ours, his) by
        name. Guns that are not answered win their duel (the heavier fire).
        Only a duel being FOUGHT is left (the review, December 6): his battery
        fires on ours, and ours fires on the part he stands behind now — a
        battery already turned elsewhere (massed at an earlier stop) leaves
        nothing it was answering."""
        foe = 1 - side
        out: List[tuple] = []
        for b in self._of(side):
            if not self._fires(b) or part not in _reach(b.post):
                continue
            aimed = self._aim(side, b)
            for e in self._of(foe):
                if (self._fires(e) and e.post != part and b.post in self._aim(foe, e)
                        and e.post in aimed and the_guns_duel()):
                    pair = (str(self.rows[side][b.corps]["name"]), str(self.rows[foe][e.corps]["name"]))
                    if pair not in out:
                        out.append(pair)
        return out

    def _guns_mass(self, side: int) -> bool:
        """Does "Mass the guns" turn this side's fire (law 14) — it has a
        battery or guns next door, and the seam is up? Else the word moves
        guns, as FUN-B2 had it."""
        return bool(the_guns_mass() and (self.battery[side] or self.edge_guns[side]))

    def _price(self, side: int, word: str) -> int:
        """What a word costs this side of the battle's points."""
        if word == "guns" and self._guns_mass(side):
            return int(MASS_PRICE)
        return int(WORD_PRICES[word])

    def _cannot_mass(self, side: int, part: str) -> str:
        """Why the guns cannot be massed on this part now — "" when they can."""
        if not self._engaged(1 - side, part):
            return "No enemy stands there."
        if self.massed[side] == part:
            return "Your guns are massed there already."
        if self._guns_that_bear(side, part):
            return ""
        on_the_road = self._not_yet_up(side, "guns")
        if on_the_road:
            return on_the_road
        left = [b for b in self._of(side) if b.at == GUNS and b.mood != BROKEN and not b.silent]
        if left:
            return "Your guns cannot reach that part of the field from where they stand."
        if any(b.at == GUNS for b in self._of(side)):
            return "Your guns are out of action."
        return "Your gun corps is not on the field yet." if self.own_guns else "There are no guns on this field."

    def _heart_left(self, side: int, part: str) -> Optional[float]:
        """The heart a side's line in a part has left above breaking: the mean
        over its blocks, by their men (`_nerve`, the one reading). None — no
        line of that side stands there."""
        line = self._engaged(side, part)
        men = float(sum(b.men for b in line))
        if not line or men <= 0.0:
            return None
        total = 0.0
        for b in line:
            nerve, breaks_at, _took, _dawn = self._nerve(side, part, b)
            total += (nerve - breaks_at) * b.men
        return total / men

    def _heart_seen(self, side: int, part: str) -> Optional[float]:
        """Law 14, the reading a BUTTON says (the review, December 6 — the fog
        law): the heart a side's line in a part has left above breaking as the
        other side can judge it. What the day has taken from it is shown on the
        field — its men lost, an enemy on its flank, its neighbours gone, a
        charge, the heart the guns have taken, its battery silenced — so it is
        `_nerve`'s own; the heart it stood with at dawn is its commander's,
        which nobody across the field can see, so an ordinary corps' stands in
        for it (morale 100). The nerve it breaks at is the corps' own: the one
        thing that moves it is a gift the field shows by its name (Habsburg
        Resolve, "hold longer before they give way" — `Marshal.
        get_rout_threshold`; read as the resolver's `FORCED_RETREAT_THRESHOLD`
        for every other corps). The commanders' own readings (`_heart_left`)
        are unchanged. None — no line of that side stands there."""
        line = self._engaged(side, part)
        men = float(sum(b.men for b in line))
        if not line or men <= 0.0:
            return None
        total = 0.0
        for b in line:
            nerve, breaks_at, _took, own_dawn = self._nerve(side, part, b)
            dawn = max(100.0, breaks_at + DAWN_NERVE)
            total += (dawn - (own_dawn - nerve) - breaks_at) * b.men
        return total / men

    def _guns_now_on(self, side: int, part: str) -> float:
        """The guns of this side's gun corps that fire on a part as they stand,
        unmassed (a gun next door counts `EDGE_SHARE`)."""
        total = 0.0
        for b in self._of(side):
            if b.at == GUNS and b.mood != BROKEN and not b.silent:
                total += b.guns * (self._aim(side, b).get(part) or 0.0)
        for gun in self.edge_guns[side]:
            if self._edge_aim(side, gun) == part:
                total += gun["guns"] * gun["share"]
        return total

    def _massed_fear(self, side: int, part: str, hour: Optional[int] = None) -> float:
        """Law 14: the heart every block of the enemy's line in a part would
        lose in an hour with this side's guns massed on it (`_guns_fire`'s own
        arithmetic: a battery gives `DUEL_SHARE` of its fire to enemy guns in
        action behind that line; a gun next door counts `EDGE_SHARE`). `hour`:
        in that hour - a battery limbering until then is not yet firing."""
        foe = 1 - side
        duel = the_guns_duel() and any(self._fires(e) for e in self._guns_behind(foe, part))
        guns = 0.0
        shares = {str(gun["name"]): gun["share"] for gun in self.edge_guns[side]}
        for _name, count, stands in self._guns_that_bear(side, part, hour=hour):
            if stands == NEXT_DOOR:
                guns += count * shares.get(str(_name), EDGE_SHARE)
            else:
                guns += count * ((1.0 - DUEL_SHARE) if duel else 1.0)
        return min(GUN_FEAR_CAP * MASS_FEAR, GUN_FEAR * MASS_FEAR * guns / 10.0)

    def _hours_massed(self, index: int) -> int:
        """The hours guns massed at stop `index` (1-based) stay massed: to the
        next stop, or to nightfall."""
        if not self.stops or index < 1 or index > len(self.stops):
            return 0
        until = self.stops[index] if index < len(self.stops) else self.hours
        return max(0, int(until) - int(self.stops[index - 1]))

    def _guns_can_break(self, side: int, part: str, index: int, seen: bool = False) -> bool:
        """Law 14, a commander's reading (and, `seen`, the button's, said before
        the press): massed on this part at stop `index`, can this side's guns
        bring the enemy's line there to the edge of breaking (`MASS_SURE` above
        it) before the next stop? Not a line already shaken — shaken men are the
        horse's and the foot's, and the guns add little there. A commander reads
        the enemy's heart as the field holds it; the button reads what the
        player can see of it (`_heart_seen`: the fog law)."""
        heart = (self._heart_seen if seen else self._heart_left)(1 - side, part)
        if heart is None or heart <= WAVER_MARGIN:
            return False
        return heart <= self._massed_fear_over(side, part, index) + MASS_SURE

    def _massed_fear_over(self, side: int, part: str, index: int) -> float:
        """Law 14: the heart the enemy's line in a part would lose with this
        side's guns massed on it from stop `index` to the next stop (or
        nightfall). The review (R1-5, December 6): a battery limbering at the
        stop fires an hour late, and the forecast - the button's and a careful
        commander's - counted it from the first hour; it now counts each hour
        the guns that will be firing in it. With no battery limbering it is
        the hourly figure times the hours, as it always was."""
        hours = self._hours_massed(index)
        if not 1 <= index <= len(self.stops):
            return self._massed_fear(side, part) * hours
        start = int(self.stops[index - 1])
        if not any(b.at == GUNS and b.mood != BROKEN and not b.silent and b.limber > start
                   for b in self._of(side)):
            return self._massed_fear(side, part) * hours
        return sum(self._massed_fear(side, part, hour=h) for h in range(start + 1, start + hours + 1))

    def _nature_mass(self, side: int, index: int, words: List[tuple]) -> List[tuple]:
        """Law 14: a commander left to it masses his guns at a stop as the man
        he is — one more word, where his purse can spare it (never with the
        two points his Guard may still want), and never for fewer than
        `MASS_HOURS` hours (at the day's last stop the guns break nothing).
        Bold — where the enemy is shaken, else where his own odds are best.
        Careful — only on a sure thing: where his massed guns can bring the
        enemy's line to the edge of breaking before the next stop
        (`_guns_can_break`); of those, where most of his guns fire already. To
        the letter — where the plan's weight is; with no plan, by the book:
        the part most of his guns fire on already. [] — he does not."""
        if not (self.guns_on and commanders_mass_their_guns() and self._guns_mass(side)):
            return []
        if self._hours_massed(index) < MASS_HOURS:
            return []
        price = self._price(side, "guns")
        purse = self.purse[side] - sum(self._price(side, word) for word, _part in words)
        if purse < price:
            return []
        rows = self.rows[side]
        guard_waits = any(b.at == RESERVE and rows[b.corps].get("sovereign") for b in self._of(side))
        if guard_waits and purse - price < WORD_PRICES["guard"]:
            return []
        foe = 1 - side
        can = [p for p in PARTS if self._engaged(foe, p) and self._guns_that_bear(side, p)]
        if not can:
            return []
        fought = [p for p in can if self._engaged(side, p)]
        nature = str(self._lead(side).get("nature") or "")
        if nature == "aggressive":
            shaken = [p for p in can if self._shaken(foe, p)]
            where = shaken or sorted(fought, key=lambda p: (-self._balance(side, p), p != "centre", p)) or can
            return [("guns", where[0])]
        # (the part most of his guns fire on already first: turned wholly away
        # from where they bore, massed guns lost more than they won)
        posted = sorted(can, key=lambda p: (-self._guns_now_on(side, p), p != "centre", p))
        if nature == "cautious":
            sure = [p for p in posted if self._guns_can_break(side, p, index)]
            return [("guns", sure[0])] if sure else []
        weight = self.plan[side][0]
        if weight:
            return [("guns", weight)] if weight in can else []
        return [("guns", posted[0])]

    def _edge_shown(self, side: int, gun: Dict[str, Any]) -> Dict[str, Any]:
        """One gun corps next door as the record shows it. Whose guns they
        are, how many, and the province they stand in — only where `seen`
        (the fog law: the player's own; an enemy's he sees on the map)."""
        seen = bool(gun.get("seen"))
        shown: Dict[str, Any] = {"id": gun["id"], "side": SIDES[side], "edge": gun["edge"],
                                 "corps": str(gun["name"]) if seen else "",
                                 "guns": int(gun["guns"]) if seen else 0}
        if seen:
            for key in ("from", "road", "nature_shown"):
                if gun.get(key):
                    shown[key] = str(gun[key])
            if gun.get("answered"):
                shown["answered"] = 1              # it answered the call: the card could have brought it up
                if _int_or(gun.get("hour"), 0) > 0:
                    shown["hour"] = _int_or(gun.get("hour"), 0)
        return shown

    def _guns_took(self) -> Dict[str, int]:
        """Law 14, for the record: {block: the hundredths of its dawn heart the
        guns have taken so far} — the blocks that stand in a line, and only
        those the guns have touched."""
        return {b.id: int(b.took) for b in self.blocks
                if b.took > 0 and b.at in PARTS and b.mood != BROKEN}

    def _guns_told(self) -> Dict[str, Any]:
        """The hour's guns, for the record (ints and names only): where each
        battery stands and what it is doing, each shot, where each gun corps
        next door fired, the part each side's guns are massed on, the guns
        on each line, and the heart the guns have taken from each block that
        stands in a line (`took`: hundredths of its heart at dawn); `line`:
        every corps' own guns that fired this hour, part by part ([the
        attacker's, the defender's] — only where both lines stood)."""
        return {
            "at": {b.id: [b.post, self._gun_state(b), min(100, int(b.hits * 100))]
                   for b in self.blocks if b.at == GUNS},
            "took": self._guns_took(),
            "line": {part: list(guns) for part, guns in self.line_guns.items()},
            "edge": {gun["id"]: (str(gun.get("aim") or "")
                                 if any(shot[0] == gun["id"] for shot in self.shots) else "")
                     for side in (0, 1) for gun in self.edge_guns[side]},
            "shots": [list(shot) for shot in self.shots],
            "massed": {SIDES[side]: self.massed[side] for side in (0, 1) if self.massed[side]},
            "under": {part: list(guns) for part, guns in self.under.items()},
        }

    # ── an hour ──────────────────────────────────────────────────────────

    def play(self) -> None:
        if any(h.get("ask") and h.get("card") for h in self.hand):
            self.at_card = True                    # law 11: the card is still being set —
            return                                 # the field is laid and nothing is fought
        for hour in range(1, self.hours + 1):
            self.hour = hour
            self.events, self.next_events = self.next_events, []
            self.edge = self._edges()
            if self.guns_on:
                self.shots, self.under, self.line_guns = [], {}, {}
            self._arrive()
            self._wheel()
            for side in (0, 1):
                self._commit(side)
            self._exchange()
            self._moods()
            self._carry()
            if self.guns_on:
                self._guns_keep_their_line()       # law 14: ridden down, limbered up, or following
            loser = self._gives_way()
            if loser is None and self.guns_on:
                # law 14 (g): an army with no man left has left the field — the
                # morale law reads the two losses against each other and can find
                # a wiped-out army "standing" (a lone gun corps of 5,453 before
                # 42,161: the field told "Night falls; neither army has left the
                # field" over a line with no man in it, and the game then struck
                # the corps off). Shown as the army that left; nobody is chased.
                loser = next((side for side in (0, 1)
                              if sum(b.men for b in self._of(side)) <= 0), None)
                if loser is not None:
                    self.destroyed = loser
            if loser is not None:
                self.gave_way, self.gave_way_hour = loser, hour
                self.events.append({"t": "give_way", "side": SIDES[loser],
                                    **({"dead": 1} if self.destroyed == loser else {})})
                self._break_up(loser)
            elif hour == self.hours:
                self.events.append({"t": "night"})
            self._tell()
            if loser is not None:
                if self.destroyed != loser:
                    self._rout(loser)
                break
            if hour in self.stops and not self._stop(hour):
                break                              # the day waits for a word, or is broken off

    def _arrive(self) -> None:
        """A corps that came up at the last hour. The game counts the weight it
        brings — already cut for its lateness — for the WHOLE battle, so it
        goes straight into the line where its side is hardest pressed and gives
        in the hours left what the line gave in the day (FUNB1-5: fed in a
        block an hour from the reserve, it brought a third of that)."""
        if self.roaded:
            self._arrive_by_road()                 # FUN-B3 (law 12): each corps in its own hour
            return
        if self.hour != min(LATE_HOUR, self.hours):
            return
        for side in (0, 1):
            for row in self.rows[side]:
                if not row.get("late"):
                    continue
                if row.get("battery"):
                    continue                           # law 14: the guns unlimber once the line is laid (below)
                held = [p for p in PARTS if self._engaged(side, p)] or ["centre"]
                seat = self.seats[side].get(row["name"])       # FUN-B2: where the card sends him
                part = (seat if seat in held
                        else min(held, key=lambda p: (self._balance(side, p), p != "centre", p)))
                for b in self._of(side):
                    if b.id in row["blocks"] and b.at == OFF:
                        b.at = part
                        b.fresh = self.hours / float(self.hours - self.hour + 1)
                self.stood[(side, part)] = True
                self.events.append({"t": "arrive", "side": SIDES[side], "corps": row["name"],
                                    "part": part})
        if self.guns_on:
            self._guns_come([(side, row) for side in (0, 1) for row in self.rows[side]
                             if row.get("late") and row.get("battery")])

    def _arrive_by_road(self) -> None:
        """Law 12: the corps whose hour this is come onto the field, each by
        its road. Both sides are placed on the field as it stood when the hour
        opened — neither sees the other's corps come first."""
        coming = [(side, index, row) for side in (0, 1) for index, row in enumerate(self.rows[side])
                  if self._marches(row) and self._hour_of(row) == self.hour]
        if not coming:
            return
        stands = {(side, part): bool(self._engaged(side, part)) for side in (0, 1) for part in PARTS}
        thick = {(side, part): sum(b.men for b in self._engaged(side, part))
                 for side in (0, 1) for part in PARTS}
        balance = {(side, part): self._balance(side, part) for side in (0, 1) for part in PARTS}
        fresh = self.hours / float(self.hours - self.hour + 1)
        for side, index, row in coming:
            foe = 1 - side
            blocks = [b for b in self._of(side) if b.id in row["blocks"] and b.at == OFF]
            if not blocks:
                continue
            if row.get("battery"):
                continue                           # law 14: the guns unlimber once the line is laid (below)
            road = self._road(row)
            place = self._road_place(side, row)
            hit, rear, found_none = "", False, False
            if place == RESERVE:
                part = RESERVE                     # the horse and the Guard: held back ...
                rear = road == ROAD_BEHIND         # ... the Guard behind HIS line, where its road brought it
            elif place == BEHIND_SEAT:
                his = [p for p in PARTS if stands[(foe, p)]] or ["centre"]
                part = max(his, key=lambda p: (thick[(foe, p)], p == "centre", p))
                hit, rear = part, True
            elif place in PARTS:
                part = place
                if not stands[(foe, part)]:        # no enemy before him there: the nearest that has one
                    near = (["centre"] if part != "centre" else []) + [p for p in PARTS if p != part]
                    part = next((p for p in near if stands[(foe, p)]), part)
                    found_none = part != place
                hit = part
            else:                                  # behind its own line (and FUN-B1's last-hour corps)
                held = [p for p in PARTS if stands[(side, p)]] or ["centre"]
                seat = self.seats[side].get(row["name"])       # where the card sends him ...
                if seat not in held:
                    seat = self.plan_seats[side].get(row["name"])   # ... or the order of battle
                part = (seat if seat in held
                        else min(held, key=lambda p: (balance[(side, p)], p != "centre", p)))
                if not stands[(foe, part)]:
                    # FUNB3-8 (rule 3's first reading): no enemy stands where he was
                    # sent — he goes in where one does (hardest pressed first), like
                    # a corps on a flank road. Sent to an empty wing he stood idle
                    # all day: the weight the game counted for him never told.
                    his = [p for p in PARTS if stands[(foe, p)]]
                    ours = [p for p in his if p in held] or his
                    if ours:
                        part = min(ours, key=lambda p: (balance[(side, p)], p != "centre", p))
                        found_none = True
            for b in blocks:
                b.at = part
                if part in PARTS:
                    b.fresh = fresh
                    b.came, b.rear = hit, rear
                elif rear:
                    b.rear = True                  # held back behind his line until it is sent in
            self.came_by[(side, str(row["name"]))] = (int(self.hour), part, road)
            event = {"t": "arrive", "side": SIDES[side], "corps": row["name"],
                     "part": part if part in PARTS else "", "road": road}
            if rear:
                event["rear"] = 1
            if found_none:
                event["open"] = 1
            self.events.append(event)
            if part in PARTS:
                self.stood[(side, part)] = True
                if self.carried.get(part) is not None and stands[(foe, part)]:
                    del self.carried[part]         # the part is fought for again
                self._takes_command(side, part, index)
        if self.guns_on:
            self._guns_come([(side, row) for side, _index, row in coming if row.get("battery")])

    def _plan_seats(self, side: int) -> Dict[str, str]:
        """Law 12: where a corps that comes up behind its own line goes in, as
        the order of battle is filled in — the wings that order still has
        open (no corps of the line stands there at dawn but the lead's screen,
        and no road brings one), the larger corps first as FUN-B1 deploys
        them; none left open, "" — where its side is hardest pressed."""
        rows = self.rows[side]
        by_id = {b.id: b for b in self.blocks}
        taken = set()
        for row in rows:
            if row.get("battery"):
                continue                                   # law 14: a battery takes no seat of the line
            if self._marches(row):
                taken.add(self._road_place(side, row))
            elif not row.get("lead"):
                taken.update(by_id[i].at for i in row["blocks"])
        free = [wing for wing in self._mine(side)[1:] if wing not in taken]
        order = sorted((row for row in rows if self._road(row) and not self._road_place(side, row)
                        and not row.get("battery")),
                       key=lambda row: (-int(row["men"]), str(row["name"])))
        return {str(row["name"]): (free.pop(0) if free else "") for row in order}

    def _takes_command(self, side: int, part: str, index: int) -> None:
        """Law 12: command of a WING passes to the corps that has just brought
        the most men to it (law 8's commander is otherwise his for as long as
        any of his men stand there). The lead keeps the centre."""
        key = (side, part)
        held = self.holder.get(key)
        if held is None or held == index:
            return
        if part == "centre" and self.rows[side][held].get("lead"):
            return
        by: Dict[int, int] = {}
        for b in self._engaged(side, part):
            by[b.corps] = by.get(b.corps, 0) + b.men
        if by.get(index, 0) > by.get(held, 0):
            self.holder[key] = index
            self.events.append({"t": "command", "side": SIDES[side], "part": part,
                                "corps": self.rows[side][index]["name"]})

    def _edges(self) -> Dict[str, float]:
        """The ground in each part, as a factor on the defender's fire and worth
        there — scaled over where his line STANDS so that it averages one. The
        ground moves the resolver's terrain bonus between the parts and adds
        nothing to it (law 3; FUNB1-5: unscaled, a defender standing only where
        the heights were had a fifth more than the game gave him)."""
        raw = self.ground["edge"]
        stand = {part: sum(b.men0 for b in self._engaged(1, part)) for part in PARTS}
        whole = float(sum(stand.values()))
        if whole <= 0.0:
            return {part: 1.0 for part in PARTS}
        mean = sum(raw[part] * stand[part] for part in PARTS) / whole
        return {part: raw[part] / mean for part in PARTS}

    def _fire(self, side: int, blocks: List[_Block], part: str) -> float:
        """The fire of a side's line in one part."""
        total = 0.0
        for b in blocks:
            total += (b.men0 * (WAVER_FIRE if b.mood == WAVERING else 1.0)
                      * (FLANK_FIRE if b.flank else 1.0) * b.fresh)
        if side == 1:
            total *= self.edge[part]
        return total * self.per_man[side]

    def _worth(self, side: int, part: str) -> float:
        """A man's worth where he stands: what the enemy's fire is spread over."""
        worth = self.per_man[side]
        if side == 1:
            worth *= self.edge[part]
        return max(worth, 1e-9)

    def _exchange(self) -> None:
        """The hour's exchange, part by part. FUN-B2 (law 8): each side's
        losses of the hour are SHARED between the contested parts by the pace
        their commanders set, and scaled, side by side, so that the side's sum
        is the unpaced one — the pace moves where the losses fall, never how
        many. With every pace one (no nature at work, or the seam down) this
        is FUN-B1's exchange, loss for loss."""
        self.edge = self._edges()
        base = DAY_RATE * TEMPO / float(self.hours)
        pace = self._paces()
        best = ("", 0)
        due: Dict[str, List[float]] = {}
        # FUN-B5 (law 14): the guns' fire joins the fire of the part it lands in
        # BEFORE the hour's fortune and the pace are told — and where it fell on
        # the enemy's guns, that share of his losses there is his battery's
        guns = self._guns_fire() if self.guns_on else None
        tilts: Dict[str, float] = {}
        on_guns: Dict[str, List[float]] = {}
        for part in PARTS:
            ours, theirs = self._engaged(0, part), self._engaged(1, part)
            if not ours or not theirs:
                continue
            tilt = self.rng.uniform(1.0 - TILT, 1.0 + TILT)
            fire = [self._fire(0, ours, part) * tilt, self._fire(1, theirs, part) / tilt]
            if guns is not None:
                tilts[part] = tilt
                plain = [self._fire(0, ours, part) + guns["fire"][0][part],
                         self._fire(1, theirs, part) + guns["fire"][1][part]]
                fire = [plain[0] * tilt, plain[1] / tilt]
                # (of side 0's losses here, what falls on ITS battery: side 1's fire on those guns)
                on_guns[part] = [guns["duel"][1][part] / plain[1] if plain[1] > 0.0 else 0.0,
                                 guns["duel"][0][part] / plain[0] if plain[0] > 0.0 else 0.0]
            due[part] = [base * self.price[0] * fire[1] / self._worth(0, part),
                         base * self.price[1] * fire[0] / self._worth(1, part)]
        scale = [1.0, 1.0]
        for side in (0, 1):
            plain = sum(due[p][side] for p in due)
            paced = sum(due[p][side] * pace.get(p, 1.0) for p in due)
            if paced > 0.0:
                scale[side] = plain / paced
        self.pace = {p: int(round(100.0 * pace.get(p, 1.0) * (scale[0] + scale[1]) / 2.0)) for p in due}
        for part in PARTS:
            if part not in due:
                continue
            ours, theirs = self._engaged(0, part), self._engaged(1, part)
            stood = [float(sum(b.men for b in ours)) or 1.0, float(sum(b.men for b in theirs)) or 1.0]
            before = list(self.lost)
            spared = on_guns.get(part)
            if spared is None:
                self._bleed(0, ours, due[part][0] * pace.get(part, 1.0) * scale[0])
                self._bleed(1, theirs, due[part][1] * pace.get(part, 1.0) * scale[1])
            else:
                self._bleed(0, ours, due[part][0] * pace.get(part, 1.0) * scale[0] * (1.0 - spared[0]))
                self._bleed(1, theirs, due[part][1] * pace.get(part, 1.0) * scale[1] * (1.0 - spared[1]))
            gain = ((self.lost[1] - before[1]) / stood[1]) - ((self.lost[0] - before[0]) / stood[0])
            step = max(-GAIN_AN_HOUR, min(GAIN_AN_HOUR, int(round(gain * GAIN_SCALE))))
            for side in (0, 1):                    # a wing giving ground yields it, seen
                if self.posture[side].get(part) == "back":
                    step += POSTURE_STEP if side == 1 else -POSTURE_STEP
            self._shift(part, step)
            if abs(step) > abs(best[1]):
                best = (part, step)
            if spared is not None:
                # law 14: what the enemy's guns put on a battery falls on the battery
                # (told after the ground: the line's push reads the line's own losses)
                for side in (0, 1):
                    if spared[side] > 0.0:
                        self._bleed(side, [b for b in self._guns_behind(side, part) if self._fires(b)],
                                    due[part][side] * pace.get(part, 1.0) * scale[side] * spared[side])
        if best[0] and abs(best[1]) >= GAIN_TOLD:
            side = 0 if best[1] > 0 else 1
            head = max(self._engaged(side, best[0]), key=lambda b: (b.men, b.id))
            self.events.append({"t": "gain", "side": SIDES[side], "part": best[0],
                                "corps": self.rows[side][head.corps]["name"]})
        if guns is not None:
            self._guns_fire_alone(guns, due, base)
            self._guns_tell(guns, tilts)           # law 14: the duel, and the heart the guns took

    def _guns_fire_alone(self, guns: Dict[str, Any], due: Dict[str, List[float]], base: float) -> None:
        """Law 14: guns that fire into a part where their own line does not
        stand (the part beside, with the enemy unopposed in it). His line there
        takes their fire and gives none back — the guns are out of his muskets'
        reach. No die is thrown for it (law 5): the hour's fortune is one."""
        for part in PARTS:
            if part in due:
                continue
            for side in (0, 1):
                foe = 1 - side
                fire = guns["fire"][side][part]
                line = self._engaged(foe, part)
                if fire <= 0.0 or not line:
                    continue
                men = base * self.price[foe] * fire / self._worth(foe, part)
                on_his_guns = guns["duel"][side][part] / fire
                self._bleed(foe, line, men * (1.0 - on_his_guns))
                if on_his_guns > 0.0:
                    self._bleed(foe, [b for b in self._guns_behind(foe, part) if self._fires(b)],
                                men * on_his_guns)

    def _shift(self, part: str, step: int) -> None:
        self.push[part] = max(-90, min(90, self.push[part] + int(step)))

    def _bleed(self, side: int, blocks: List[_Block], men: float) -> None:
        """`men` lost by this side, spread over `blocks` by their strength;
        the guns, behind the line, take half (as `_distribute_casualties`)."""
        room = self.pool[side] * DAY_CAP * max(self.price[side], 1e-9) - self.lost[side]
        men = max(0.0, min(float(men), room))
        if men <= 0.0 or not blocks:
            return
        weights = [b.men * (0.5 if (b.arm == "artillery"
                                    and any(o.arm != "artillery" for o in blocks)) else 1.0)
                   for b in blocks]
        if self.guns_on:                           # law 14: a ridden-down battery pays most as its army runs
            weights = [w * (RIDDEN_WEIGHT if b.silent == GUNS_RIDDEN else 1.0)
                       for b, w in zip(blocks, weights)]
        whole = float(sum(weights))
        if whole <= 0.0:
            return
        for b, weight in zip(blocks, weights):
            # FUNB1-14: what the block has LEFT, to the fraction — its whole-man
            # count let it bleed a man more than it stood with
            taken = min(max(0.0, float(b.has) - b.lost), men * weight / whole)
            b.lost += taken
            self.lost[side] += taken

    def _nerve(self, side: int, part: str, b: _Block) -> tuple:
        """A block's heart as the day has left it — (its nerve now, the nerve
        it breaks at, what the guns have taken of it, its nerve at dawn). The
        ONE reading: `_moods` judges by it, and a commander weighing where his
        guns can tell (`_heart_left`) reads the same figure."""
        row = self.rows[side][b.corps]
        breaks_at = int(row["rout_at"])
        # A corps already shaken stands in the line at dawn and
        # fights before it breaks (FUNB1-5: the one throw counts
        # its whole weight; a block of a corps at morale 10 that
        # ran in the first hour took a third off its enemy's losses)
        dawn = max(int(row["morale"]), breaks_at + DAWN_NERVE)
        nerve = (dawn - NERVE_PER_LOSS * 100.0 * b.lost / b.men0
                 - FLANKED_NERVE * b.flanked
                 - NEIGHBOUR_NERVE * self.gone.get((side, part), 0)
                 - (CHARGE_NERVE if b.charged == 1 else 0))
        guns_took = 0.0
        if self.guns_on:
            # law 14: the heart the guns took, and the battery behind it silenced
            guns_took = b.shelled + SILENCED_NERVE * self.silenced.get((side, part), 0)
            nerve -= guns_took
        return nerve, breaks_at, guns_took, dawn

    def _moods(self) -> None:
        by_road = self.roaded and a_road_hits_the_flank()
        charges = the_horse_charges()
        for part in PARTS:
            riders = {s: ([e for e in self._engaged(s, part) if e.arm == "cavalry" and e.mood == STEADY]
                          if charges else []) for s in (0, 1)}
            for side in (0, 1):
                flanked = any(b.flank for b in self._engaged(1 - side, part))
                if by_road and not flanked:
                    # law 12: a corps that came in here from a flank or the rear
                    # is an enemy on the flank — for nerve; it fires as any block
                    flanked = any(b.came == part for b in self._engaged(1 - side, part))
                # FUN-B3, the horse's rule: enemy horse standing before this line
                # charges its shaken men — each wavering block once (heart, not weight)
                # (steady horse only: shaken horse does not charge home; read for both
                # sides as the hour's fire left them, before either line's heart is told)
                horse = riders[1 - side]
                stood = len(self._engaged(side, part))
                struck: List[_Block] = []
                squares = broke = 0
                for b in self._engaged(side, part):
                    if flanked:
                        b.flanked += 1
                    row = self.rows[side][b.corps]
                    if horse and b.mood == WAVERING and not b.charged:
                        b.charged = 2 if row.get("square") else 1
                        if b.charged == 1:
                            struck.append(b)
                        else:
                            squares += 1
                    nerve, breaks_at, guns_took, dawn = self._nerve(side, part, b)
                    if self.guns_on:
                        # ... for the record: of the heart it had at dawn (down to where it
                        # breaks), the hundredths the guns have taken — the screen's red strip
                        b.took = min(100, int(round(100.0 * guns_took / max(1.0, float(dawn - breaks_at)))))
                    spent = b.lost >= BLOCK_SPENT * b.men0
                    breaks = nerve <= breaks_at or spent
                    if breaks and sum(len(self._engaged(side, p)) for p in PARTS) <= 1:
                        breaks = False              # law 7(b): the last of his line stands
                    if breaks:
                        b.mood, b.was, b.at = BROKEN, part, REAR
                        broke += 1 if b in struck else 0
                        self.gone[(side, part)] = self.gone.get((side, part), 0) + 1
                        self._shift(part, -25 if side == 0 else 25)
                        self.events.append({"t": "break", "side": SIDES[side], "block": b.id,
                                            "corps": row["name"], "part": part})
                        if guns_took and not spent and nerve + guns_took > breaks_at:
                            # (law 14) "... under the guns": without them it would still stand
                            self.events[-1]["guns"] = 1
                    elif nerve <= breaks_at + WAVER_MARGIN or spent:
                        b.mood = WAVERING
                        if not b.wavered:
                            b.wavered = True
                            self.events.append({"t": "waver", "side": SIDES[side], "block": b.id,
                                                "corps": row["name"], "part": part})
                            if guns_took and not spent and nerve + guns_took > breaks_at + WAVER_MARGIN:
                                self.events[-1]["guns"] = 1
                if struck or squares:
                    head = max(horse, key=lambda e: (e.men, e.id))
                    self.events.append({
                        "t": "charge" if broke else "check", "side": SIDES[1 - side], "part": part,
                        "corps": self.rows[1 - side][head.corps]["name"], "struck": len(struck),
                        "broke": broke, "all": 1 if broke and broke == stood else 0,
                        "square": 1 if squares and not struck else 0})

    def _carry(self) -> None:
        for part in PARTS:
            if part in self.carried:
                continue
            stand = [bool(self._engaged(0, part)), bool(self._engaged(1, part))]
            if stand[0] == stand[1]:
                continue
            winner = 0 if stand[0] else 1
            self.carried[part] = winner
            self.push[part] = 100 if winner == 0 else -100
            taken = bool(self.stood.get((1 - winner, part)))
            head = self._engaged(winner, part)[0]
            who = self.rows[winner][head.corps]["name"]
            if self.roaded:
                # law 12: with the lead's screen along the whole front the first
                # block of a part is no longer its master — the part's commander is
                who = (self._commander(winner, part) or {}).get("name", who)
            if taken:
                # (the part, the hour, who took it — FUN-B2: the line that says why names him)
                self.first_carry.setdefault(1 - winner, (part, self.hour, who))
            for b in self._engaged(winner, part):
                b.free = True
            self.events.append({"t": "carry", "side": SIDES[winner], "part": part,
                                "corps": who, "open": 0 if taken else 1})

    def _wheel(self) -> None:
        """The victors of a carried part turn on the part beside it."""
        for b in list(self.blocks):
            if not b.free or b.mood == BROKEN or b.at not in PARTS:
                continue
            b.free = False
            foe = 1 - b.side
            near = ["centre"] if b.at != "centre" else ["left", "right"]
            far = [p for p in PARTS if p != b.at and p not in near]
            targets = [p for p in near + far if self._engaged(foe, p)]
            if not targets:
                continue
            if len(targets) > 1 and b.at == "centre":
                targets.sort(key=lambda p: (self._balance(b.side, p), p))
            b.at, b.flank = targets[0], True
            b.came, b.rear = "", False             # (law 12) it has left the place its road brought it to
            self.stood[(b.side, b.at)] = True
            self.turned[foe] = True
            self.events.append({"t": "wheel", "side": SIDES[b.side], "block": b.id,
                                "corps": self.rows[b.side][b.corps]["name"], "part": b.at})

    def _balance(self, side: int, part: str) -> float:
        """This side's fire over the enemy's in a part (low: hard pressed)."""
        mine = self._fire(side, self._engaged(side, part), part)
        his = self._fire(1 - side, self._engaged(1 - side, part), part)
        return mine / max(his, 1e-9)

    def _commit(self, side: int) -> None:
        """A commander feeds his reserve, one block an hour, by his nature:
        bold — early, where the enemy wavers; careful — late, where his own
        line wavers; any other — from mid-day, where he is hardest pressed."""
        rows = self.rows[side]
        reserve = [b for b in self._of(side) if b.at == RESERVE]
        if self._emperor(side):
            # FUN-B2: where the player himself commands, the Guard moves at his
            # word alone; and until the last stop so does the whole reserve —
            # his words send it (the stops would else offer him nothing: a bold
            # lead has it all in by the third hour) — unless his PLAN sends it.
            # After the last stop the lead brings in what was left, his way.
            reserve = [b for b in reserve if not rows[b.corps].get("sovereign")]
            if not self.plan[side][0] and self.stops and self.hour <= self.stops[-1]:
                return
        elif self.purse_of[side] >= WORD_PRICES["guard"]:
            # ... and wherever a commander holds the battle's points, his Guard
            # goes in at HIS word (two points, and its blow with it: law 10) —
            # never as one more block of the reserve (the same rule, both sides)
            reserve = [b for b in reserve if not rows[b.corps].get("sovereign")]
        if not reserve:
            return
        foe = 1 - side
        held = self._held(side)
        if not held:
            return
        own = [p for p in held if self._shaken(side, p)]
        his = [p for p in held if self._shaken(foe, p) and self._engaged(foe, p)]
        pressed = sorted(held, key=lambda p: (self._balance(side, p), p != "centre", p))
        nature = str(self._lead(side).get("nature") or "")
        if nature == "aggressive":
            go, where = self.hour >= 2, (his or own or pressed)
        elif nature == "cautious":
            go, where = bool(own) or self.hour >= 5, (own or pressed)
        else:
            go, where = bool(own) or self.hour >= 4, (own or his or pressed)
        weight, mode = self.plan[side]
        if weight:
            # FUN-B2, the plan: the reserve goes where the weight is set — at
            # once on the attack; on the counter-stroke when he wavers there,
            # to mend our own line, or late
            target = weight if weight in held else pressed[0]
            if mode == "receive":
                if target in his:
                    go, part = True, target
                elif own:
                    go, part = True, (target if target in own else own[0])
                else:
                    go, part = self.hour >= 5, target
            else:
                go, part = self.hour >= 2, target
            if not go:
                return
        else:
            if not go:
                return
            part = "centre" if "centre" in where and where is not pressed else where[0]
        charge = part in his and part not in own

        def keep_back(b: _Block) -> tuple:
            guard = bool(rows[b.corps].get("sovereign"))
            horse = b.arm == "cavalry"
            last = guard and not (self.hour >= 6 or (part == "centre" and part in own))
            return (last, horse != charge, -b.men0, b.id)

        block = sorted(reserve, key=keep_back)[0]
        if block.arm == "cavalry" and the_horse_charges():
            # (the horse's rule) his horse goes in where there are shaken men to
            # charge — "shaken" alone also meant a part whose shaken men had
            # already run, and the charge then struck nobody
            ripe = self._ripe(side, held)
            if ripe and part not in ripe:
                part, charge = ripe[0], True
        block.at = part
        if block.rear:
            block.came = part                      # (law 12) held behind his line: it goes in from his rear
        self.stood[(side, part)] = True
        self.events.append({"t": "commit", "side": SIDES[side], "block": block.id,
                            "corps": rows[block.corps]["name"], "part": part,
                            "charge": 1 if (charge and block.arm == "cavalry") else 0,
                            "guard": 1 if rows[block.corps].get("sovereign") else 0})

    def _ripe(self, side: int, parts: Sequence[str]) -> List[str]:
        """The horse's rule: the parts where this side's horse has shaken men to
        charge — an enemy block wavers there, and no charge has struck it yet —
        the part with the most of them first."""
        foe = 1 - side
        found = {p: sum(1 for e in self._engaged(foe, p) if e.mood == WAVERING and not e.charged)
                 for p in parts}
        return sorted((p for p in parts if found[p]), key=lambda p: (-found[p], p != "centre", p))

    # ── the stops and the words (FUN-B2, laws 9 and 11) ──────────────────

    def _shaken(self, who: int, part: str) -> bool:
        return (bool(self.gone.get((who, part)))
                or any(b.mood == WAVERING for b in self._engaged(who, part)))

    def _held(self, side: int) -> List[str]:
        """The parts this side can still send men to."""
        foe = 1 - side
        held = [p for p in PARTS if self.carried.get(p) != foe and self._engaged(side, p)]
        if not held:
            held = [p for p in PARTS if p not in self.carried]
        return held

    def _left_from(self, side: int) -> int:
        """When this side's day was left to its lead. 0: never. 1: from the
        card — he commands the whole day. k + 1: at stop k — the player
        commanded up to that stop's hour, the lead from the hour after it."""
        leave = self.hand[side].get("leave")
        return 1 if leave is True else max(0, _int_or(leave, 0))

    def _emperor(self, side: int) -> bool:
        """Does the PLAYER himself command this side at this hour? His hand
        asks (or brings words), and he has not left the day to his lead."""
        hand = self.hand[side]
        if not (hand.get("ask") or hand.get("words")):
            return False
        leave = self._left_from(side)
        if not leave:
            return True
        if leave < 2 or not self.stops:
            return False
        return self.hour <= self.stops[min(leave - 1, len(self.stops)) - 1]

    def _nature_words(self, side: int, index: int) -> List[tuple]:
        """What a commander left to it says at a stop — one word at most, as
        the man he is. Ours when the day is left to him, and every enemy's:
        the same rule (golden rule 5)."""
        purse = self.purse[side]
        if purse <= 0:
            return []
        rows = self.rows[side]
        foe = 1 - side
        reserve = [b for b in self._of(side) if b.at == RESERVE]
        guard = [b for b in reserve if rows[b.corps].get("sovereign")]
        horse = [b for b in reserve if b.arm == "cavalry" and b not in guard]
        foot = [b for b in reserve if b not in guard and b not in horse]
        contested = [p for p in self._held(side) if self._engaged(foe, p) and self._engaged(side, p)]
        if not contested:
            return []
        own = [p for p in contested if self._shaken(side, p)]
        his = [p for p in contested if self._shaken(foe, p)]
        by_odds = sorted(contested, key=lambda p: (self._balance(side, p), p != "centre", p))
        pressed, strongest = by_odds[0], by_odds[-1]
        nature = str(self._lead(side).get("nature") or "")
        last = index >= len(self.stops)
        can_guard = bool(guard) and purse >= WORD_PRICES["guard"]
        # a word to a wing is not paid for with the Guard's two points while the
        # Guard still waits and a later stop may want it
        spare = last or not guard or purse - WORD_PRICES["hold"] >= WORD_PRICES["guard"]
        if nature == "aggressive":                       # he strikes where he is winning
            if last and can_guard:
                return [("guard", (his or [strongest])[0])]
            if horse and his:
                ripe = self._ripe(side, his) if the_horse_charges() else []
                return [("horse", (ripe or his)[0])]
            if foot:
                return [("reserve", (his or [strongest])[0])]
            if horse and last:
                return [("horse", strongest)]
            return []
        if nature == "cautious":                         # he mends where he is hurt
            if own and foot:
                return [("reserve", own[0])]
            if foot and self._balance(side, pressed) < 1.0:
                return [("reserve", pressed)]
            if last and can_guard and "centre" in own:
                return [("guard", "centre")]
            if (not foot and spare and self._balance(side, pressed) < 0.8
                    and pressed not in self.told[side]):
                return [("back", pressed)]
            return []
        if own and foot:                                 # to the letter: no more than he must
            return [("reserve", own[0])]
        if last and foot:
            return [("reserve", pressed)]
        if last and can_guard and own:
            return [("guard", own[0])]
        if not foot and spare and own and own[0] not in self.told[side]:
            return [("hold", own[0])]                    # nothing to send: the hurt wing holds
        return []

    def _moved_by(self, side: int, word: str, part: str) -> List[_Block]:
        """The blocks a word would move to a part."""
        rows = self.rows[side]
        reserve = [b for b in self._of(side) if b.at == RESERVE]
        if word == "reserve":
            return [b for b in reserve if not rows[b.corps].get("sovereign") and b.arm != "cavalry"]
        if word == "guard":
            return [b for b in reserve if rows[b.corps].get("sovereign")]
        if word == "horse":
            return [b for b in reserve if b.arm == "cavalry" and not rows[b.corps].get("sovereign")]
        if word == "guns":
            if self._guns_mass(side):
                return []                          # law 14: massed guns turn their fire; nothing moves
            moved = [b for b in self._of(side) if b.arm == "artillery" and b.mood != BROKEN
                     and (b.at in PARTS or b.at == RESERVE) and b.at != part]
            if self.battery[side]:                 # (the massing seam down: the batteries re-post)
                moved += [b for b in self._of(side) if b.at == GUNS and b.mood != BROKEN
                          and not b.silent and b.post != part]
            return moved
        return []

    def _not_yet_up(self, side: int, word: str) -> str:
        """Law 12: the word asks for men who are still on the road — said so,
        with the hour they come ("" where that is not why)."""
        if not self.roaded or word not in ("guard", "horse", "guns"):
            return ""
        for row in self.to_come(side):
            guard = bool(row.get("sovereign")) and not row.get("lead")
            held_back = self._road_place(side, row) == RESERVE
            if word == "guard" and guard:
                return f"The Guard has not come up yet: it comes in the {_ordinal(self._hour_of(row))} hour."
            if word == "horse" and held_back and row.get("arm") == "cavalry" and not guard:
                return (f"{_name(row['name'])}'s horse has not come up yet: it comes in the "
                        f"{_ordinal(self._hour_of(row))} hour.")
            if word == "guns" and row.get("arm") == "artillery":
                return (f"{_name(row['name'])}'s guns have not come up yet: they come in the "
                        f"{_ordinal(self._hour_of(row))} hour.")
        return ""

    def cannot(self, side: int, word: str, part: str = "") -> str:
        """Why this word cannot be given now, in plain words — "" when it can."""
        price = WORD_PRICES.get(word)
        if price is None:
            return "No such word."
        price = self._price(side, word)
        if price > self.purse[side]:
            return ("The battle's points are spent." if self.purse[side] <= 0 else
                    f"That asks {price} points; {self.purse[side]} is left.")
        if word == "stand":
            return ""
        if word == "break_off":
            return "" if side == 0 else "Only the attacker can break off."
        if part not in PARTS:
            return "Name the part of the field."
        if word == "guns" and self._guns_mass(side):
            return self._cannot_mass(side, part)    # law 14: the guns are turned, not moved
        rows = self.rows[side]
        if word in ("hold", "back"):
            if not self._engaged(side, part):
                return "No line of yours stands there."
            if not self._engaged(1 - side, part):
                return "No enemy stands before your line there."
            told = self.told[side].get(part)
            if told and told[0] == word:
                return "He has that word already."
            return ""
        if part not in self._held(side):
            # (seen in the real game, December 6: "That part of the field is lost."
            # stood under a part France had CARRIED — the one sentence was said of
            # every part his men cannot be sent to)
            if self.carried.get(part) == side:
                return "That part of the field is yours: no enemy stands there."
            if self.carried.get(part) == 1 - side:
                return "That part of the field is lost."
            return "No line of yours stands there."
        if self._moved_by(side, word, part):
            return ""
        guns_up = self.roaded and word == "guns" and any(
            b.arm == "artillery" and b.mood != BROKEN and b.at != OFF for b in self._of(side))
        on_the_road = "" if guns_up else self._not_yet_up(side, word)
        if on_the_road:
            return on_the_road
        if word == "reserve":
            # FUNB2-26, seen in the real game: "No reserve is left to send." under
            # Murat's horse and the Guard, both standing held back on the screen
            horse = bool(self._moved_by(side, "horse", part))
            guard = bool(self._moved_by(side, "guard", part))
            if horse and guard:
                return "Only the horse and the Guard are held back: each goes in at its own word."
            if horse:
                return "Only the horse is held back: it goes in at its own word."
            if guard:
                return "Only the Guard is held back: it goes in at its own word."
            if self.roaded:                        # law 12: the men to be held back are still on the road
                for row in self.to_come(side):
                    if self._road_place(side, row) == RESERVE:
                        who = ("the Guard" if row.get("sovereign") else f"{_name(row['name'])}'s horse")
                        return (f"Nothing is held back yet: {who} comes in the "
                                f"{_ordinal(self._hour_of(row))} hour.")
            return "No reserve is left to send."
        if word == "guard":
            guard = [b for b in self._of(side) if rows[b.corps].get("sovereign")]
            return "The Guard is already in." if guard else "The Guard is not on this field."
        if word == "horse":
            return "No horse is held back."
        guns = [b for b in self._of(side) if b.arm == "artillery" and b.mood != BROKEN]
        if guns:
            return "The guns already stand there."
        # (every corps brings its own guns: "no guns on this field" would not be true)
        return (NO_GUN_CORPS if self.own_guns else "There are no guns on this field.")

    def _say(self, side: int, word: str, part: str, yours: bool) -> bool:
        """Give a word. It moves blocks or changes a wing's posture; it adds no
        fire (law 9). False, and nothing spent, when it cannot be given."""
        if self.cannot(side, word, part):
            return False
        rows = self.rows[side]
        corps = ""
        massing = word == "guns" and self._guns_mass(side)
        if massing:
            # law 14: every gun that can bear turns on this part until the next stop
            self.massed[side] = part
            bearing = self._guns_that_bear(side, part)
            corps = max(bearing, key=lambda gun: (gun[1], gun[0]))[0] if bearing else ""
        elif word in ("reserve", "guard", "horse", "guns"):
            moved = self._moved_by(side, word, part)
            for b in moved:
                if b.at == GUNS:
                    b.post = part                  # (law 14, the massing seam down) the battery re-posts
                    continue
                b.at = part
                if b.rear:
                    b.came = part                  # (law 12) held behind his line: it goes in from his rear
            if any(b.at == part for b in moved):
                self.stood[(side, part)] = True
            corps = rows[max(moved, key=lambda b: (b.men, b.id)).corps]["name"]
            if word == "guard":
                self.guard_in[side] = self.hour + 1
        elif word in ("hold", "back"):
            self.told[side][part] = (word, self.hour)
            corps = (self._commander(side, part) or {}).get("name", "")
        elif word == "break_off":
            self.broke_off = side
        self.purse[side] -= self._price(side, word)
        said = {"hour": int(self.hour), "side": SIDES[side], "word": word, "part": part,
                "corps": corps, "yours": 1 if yours else 0}
        if massing:
            said["mass"] = 1
            if self.own_guns:
                said["gun_corps"] = 1              # (every corps has guns of its own: only the gun corps' turn)
        self.words_said.append(said)
        if word != "stand":
            self.next_events.append(dict(said, t="word"))
        return True

    def _stop(self, hour: int) -> bool:
        """The stop after `hour`. Both commanders give their words on the field
        as it stands — neither hears the other's first.

        A side whose player commands (`ask`) has the day WAIT at the stop until
        he CLOSES it — "go on" (the word "stand") or the attack broken off: the
        words he has given there so far are said, so what he may say next and
        the points left are as they stand, and the day halts for his next word
        (law 11). The run that is applied (`final`) never waits: a stop he has
        not closed is closed as it stands. A day left to the lead at this stop
        or before it is his from here: he adds his own word, as the man he is.

        False: the day goes no further now — it waits, or it is broken off."""
        index = self.stops.index(hour) + 1
        said: List[List[tuple]] = []
        waits = False
        if self.guns_on:
            self.massed = ["", ""]                 # law 14: massed until the next stop — this one
        for side in (0, 1):
            hand = self.hand[side]
            given = [(str(w[1]), str(w[2]), True) for w in (hand.get("words") or [])
                     if isinstance(w, (list, tuple)) and len(w) >= 3 and _int_or(w[0], 0) == index]
            leave = self._left_from(side)
            if hand.get("ask") and not (leave and index >= leave - 1):
                closed = any(word in ("stand", "break_off") for word, _part, _yours in given)
                waits = waits or not (closed or hand.get("final"))
                said.append(given)
            else:
                own = self._nature_words(side, index)
                if self.guns_on:
                    own = own + self._nature_mass(side, index, own)   # law 14: and his guns, as the man he is
                said.append(given + [(word, part, False) for word, part in own])
        for side in (0, 1):
            if waits and not self.hand[side].get("ask"):
                continue                           # his words are his when the day goes on
            for word, part, yours in said[side]:
                self._say(side, word, part, yours)
        if waits:
            self.halted = hour
            return False
        return self.broke_off is None

    # ── the end of the day ───────────────────────────────────────────────

    def would_rout(self, side: int) -> bool:
        """The resolver's morale law, on the losses as they stand — asked, from
        the hour the enemy's Guard went in, with that blow to this side's
        heart (law 10)."""
        rout = self.routs[side]
        if not rout:
            return False
        own, his = int(self.lost[side]), int(self.lost[1 - side])
        since = self.guard_in[1 - side]
        shock = guard_shock() if (since and self.hour >= since) else 0
        if shock:
            try:
                return bool(rout(own, his, -shock))
            except TypeError:                  # a law that takes no lift (a test's own)
                return bool(rout(own, his))
        return bool(rout(own, his))

    def _gives_way(self) -> Optional[int]:
        """Law 7(a): an army gives way when the resolver's own morale law says
        it would rout on the losses so far — and by nothing else. Where both
        would, the one that has bled the greater share of its men goes."""
        down = [side for side in (0, 1)
                if self.hour >= self.not_before[side] and self.would_rout(side)]
        if not down:
            return None
        if len(down) == 2:
            down.sort(key=lambda s: -(self.lost[s] / float(self.pool[s])))
        return down[0]

    def _break_up(self, loser: int) -> None:
        """The beaten army leaves its line (seen in the hour it gives way)."""
        for b in self._of(loser):
            if b.at == OFF:
                continue                       # a corps that never reached the field
            if b.at == GUNS:
                b.mood = BROKEN                # law 14: its guns go off with the army (shown so)
                continue
            if b.at in PARTS:
                b.was = b.at
            b.mood, b.at = BROKEN, REAR
        self.posture = [{}, {}]                # no wing presses or holds once a line is gone

    def _rest(self, side: int) -> float:
        """What is left of the day's price for a side at this hour: the one
        throw's figure for the hours not yet fought."""
        left = (self.hours - self.hour) / float(self.hours)
        return (self.pool[side] * DAY_RATE * TEMPO * left
                * self.strength[1 - side] / self.strength[side] * self.price[side])

    def _rout(self, loser: int) -> None:
        """The hours after an army gives way: it is chased off the field. The
        day ends early, so what was left of its price is settled here — the
        beaten side pays `LOSER_REST` of its share while it runs (more with
        fresh horse behind it), the victor `VICTOR_REST` of his."""
        victor = 1 - loser
        horse = any(b.arm == "cavalry" and b.mood != BROKEN and b.at != OFF
                    for b in self._of(victor))
        hours = min(ROUT_HOURS, self.hours - self.hour)
        owed = [0.0, 0.0]
        if hours > 0:
            owed[loser] = self._rest(loser) * LOSER_REST * (ROUT_HORSE if horse else 1.0) / hours
            owed[victor] = self._rest(victor) * VICTOR_REST / hours
        for _ in range(hours):
            self.hour += 1
            # law 14: no gun fires into a rout — a gun corps', nor a corps' own (found
            # by the walk: the last fought hour's corps guns were told again in each
            # hour of the chase, and the screen had nobody left to fire them)
            self.shots, self.under, self.line_guns = [], {}, {}
            self.events = [{"t": "pursue", "side": SIDES[victor], "horse": 1 if horse else 0}]
            chased = [b for b in self._of(loser) if b.men > 0 and b.at != OFF]
            chasers = [b for p in PARTS for b in self._engaged(victor, p)]
            self._bleed(loser, chased, owed[loser])
            self._bleed(victor, chasers, owed[victor])
            self._tell()

    # ── what is handed back ──────────────────────────────────────────────

    def _wings(self, as_told: bool = False) -> Dict[str, Dict[str, List[str]]]:
        """Each side's contested parts: who commands there and what he does
        (FUN-B2 — "press", "hold", "back", or "even"): in the hour just fought,
        or (`as_told`, at a stop) as he will fight the next — with the words
        given him there."""
        out: Dict[str, Dict[str, List[str]]] = {}
        paced = a_wing_fights_by_its_nature()
        for side, name in enumerate(SIDES):
            out[name] = {}
            parts = dict(self.posture[side])
            if as_told:
                parts = {part: (self._wish(side, part)[0] if paced else "even") for part in PARTS
                         if self._engaged(0, part) and self._engaged(1, part)}
            for part, does in parts.items():
                row = self._commander(side, part)
                if row is not None:
                    out[name][part] = [str(row["name"]), str(does)]
        return out

    def across(self, side: int) -> List[str]:
        """Law 12 (the review): this side's corps that STAND behind the enemy's
        line as the day ends — in his rear, or held back there — where the map
        says that closes his road (`closes`). A corps the day ended before its
        hour, one whose men there all broke, and one that left the place to
        turn a flank close nothing."""
        by_id = {b.id: b for b in self.blocks}
        return sorted(str(row["name"]) for row in self.rows[side] if row.get("closes")
                      and any(by_id[i].rear and by_id[i].mood != BROKEN
                              and (by_id[i].at in PARTS or by_id[i].at == RESERVE)
                              for i in row["blocks"]))

    def _rear_now(self) -> List[str]:
        """Law 12: the blocks that stand BEHIND the enemy's line (drawn so)."""
        return [b.id for b in self.blocks
                if b.rear and (b.at in PARTS or b.at == RESERVE) and b.mood != BROKEN]

    def _tell(self) -> None:
        self.timeline.append({
            "hour": self.hour,
            "events": [dict(e) for e in self.events],
            "blocks": {b.id: [b.men, b.mood, b.at] for b in self.blocks},
            "push": dict(self.push),
            "wings": self._wings(),
            "said": _said(self),
        })
        if self.roaded:
            self.timeline[-1]["rear"] = self._rear_now()
        if self.guns_on:
            self.timeline[-1]["guns"] = self._guns_told()      # law 14

    def split(self, side: int) -> Dict[str, int]:
        """Each corps' share of the side's losses, in whole men that sum to
        the side's figure."""
        rows = self.rows[side]
        exact = [sum(b.lost for b in self._of(side) if b.corps == i) for i in range(len(rows))]
        shares = _share_out(int(self.lost[side]), exact) if sum(exact) > 0 else [0] * len(rows)
        return {rows[i]["name"]: shares[i] for i in range(len(rows))}

    def _row_more(self, row: Dict[str, Any], shown: Dict[str, Any]) -> None:
        """FUN-B3: what a corps' row of the record says beyond FUN-B2's — the
        road it came by and its hour (`late`: the hour it comes in, for every
        corps off the field at dawn), the province it marched from where its
        row carries one (the player's own corps only: `combat_executor.
        _field_for`), its whole men where only a part came, its commander's
        gift and title. A row that carries none of it is left as it was."""
        if self._road(row):
            shown["late"] = int(self._hour_of(row))
            shown["road"] = self._road(row)
            shown["hour"] = int(self._hour_of(row))
            if row.get("from"):
                shown["from"] = str(row["from"])
        for key in ("whole", "title", "closes"):
            if row.get(key):
                shown[key] = row[key]
        if isinstance(row.get("gift"), dict):
            shown["gift"] = dict(row["gift"])
        if _int_or(row.get("own_guns"), 0) > 0:
            shown["own_guns"] = _int_or(row.get("own_guns"), 0)   # law 14: the corps' own guns
        if row.get("battery"):
            # law 14: a battery — its guns, the part it stands behind (or will, when
            # it comes), and whether it answered the call from next door (the card's
            # choice to keep it there; `edge`: the edge it would fire in from)
            shown["battery"] = 1
            shown["guns"] = int(self._guns_of(row))
            shown["post"] = str(row.get("post") or "")
            if row.get("next_door"):
                shown["next_door"] = 1
                shown["edge"] = str(row.get("edge") or "own")
        if self._marches(row) and the_men_shown_are_the_men_who_fought():
            off = {b.id for b in self.blocks if b.at == OFF}
            if row["blocks"] and all(i in off for i in row["blocks"]):
                shown["off"] = 1                   # not on the field (the day ended before its hour)

    def record(self) -> Dict[str, Any]:
        sides = {}
        for side, name in enumerate(SIDES):
            sides[name] = {
                "lead": self._lead(side)["name"],
                "corps": [{"name": row["name"], "nation": row.get("nation", ""),
                           "arm": row["arm"], "nature": row.get("nature_shown", ""),
                           "men": int(row["men"]), "lead": bool(row.get("lead")),
                           "sovereign": bool(row.get("sovereign")),
                           "late": LATE_HOUR if row.get("late") else 0,
                           "seat": str(self.dawn_seats[side].get(row["name"], "")),
                           "blocks": list(row["blocks"])}
                          for row in self.rows[side]],
            }
            for row, shown in zip(self.rows[side], sides[name]["corps"]):
                self._row_more(row, shown)
        out = {
            "v": RECORD_VERSION,
            "hours": self.hours,
            "ended": self.hour,
            "parts": list(PARTS),
            "ground": {"kind": self.ground["kind"], "features": dict(self.ground["features"])},
            "sides": sides,
            "blocks": {b.id: {"side": SIDES[b.side], "corps": self.rows[b.side][b.corps]["name"],
                              "arm": b.arm, "men": b.men0, "at": self.opening[b.id]}
                       for b in self.blocks},
            "timeline": self.timeline,
            "gave_way": SIDES[self.gave_way] if self.gave_way is not None else "",
            "spent": SIDES[self.spent] if self.spent is not None else "",
            "why": _why(self),
        }
        if self.guns_on:
            # law 14: each battery's guns and dawn post beside its block, and the
            # gun corps next door (whose they are only where `seen`: the fog law)
            for b in self.blocks:
                if self.rows[b.side][b.corps].get("battery"):
                    out["blocks"][b.id]["guns"] = int(b.guns)
                    out["blocks"][b.id]["post"] = str(self.rows[b.side][b.corps].get("post") or "")
            out["guns"] = {"edge": [self._edge_shown(side, gun) for side in (0, 1)
                                    for gun in self.edge_guns[side]],
                           "told": _guns_said(self)}
            if self.own_guns:
                # ... and every corps' own guns as the lines stood at dawn
                out["guns"]["line"] = {part: list(guns) for part, guns in self.dawn_line.items()}
        hand = self._hand_record()
        if hand:
            out["hand"] = hand                 # FUN-B2: only where a hand rode the setup
        return out

    def _hand_record(self) -> Dict[str, Any]:
        """The hand as the day keeps it: the stops, each purse, the words said
        — and, where the day waits (law 11), what the asking side may say."""
        if not any(self.hand) or not any(self.purse_of):
            return {}
        out: Dict[str, Any] = {
            "stops": [int(h) for h in self.stops],
            "halted": int(self.halted),
            "at_card": 1 if self.at_card else 0,
            "points": {SIDES[s]: [int(self.purse[s]), int(self.purse_of[s])] for s in (0, 1)},
            "said": [dict(word) for word in self.words_said],
            "guard": {SIDES[s]: int(self.guard_in[s]) for s in (0, 1)},
            "broke_off": SIDES[self.broke_off] if self.broke_off is not None else "",
        }
        asks = next((s for s in (0, 1) if self.hand[s].get("ask")), None)
        if asks is not None:
            out["asks"] = SIDES[asks]
            out["plan"] = [self.plan[asks][0], self.plan[asks][1]]
            if self.halted:
                out["offer"] = _offer(self, asks)
                # the field as it stands at the stop, after the words given there
                # so far: a block a word moved is where it now stands, a wing is
                # as it was told (the hour's own frame is from before the words)
                out["now"] = {"blocks": {b.id: [b.men, b.mood, b.at] for b in self.blocks},
                              "wings": self._wings(as_told=True)}
                if self.roaded:
                    out["now"]["rear"] = self._rear_now()
                if self.guns_on:                   # law 14: the guns as they stand after the words given here
                    out["now"]["guns"] = {
                        "at": {b.id: [b.post, self._gun_state(b), min(100, int(b.hits * 100))]
                               for b in self.blocks if b.at == GUNS},
                        "took": self._guns_took(),
                        "line": self._line_guns(),
                        "massed": {SIDES[side]: self.massed[side] for side in (0, 1) if self.massed[side]}}
            if self.roaded:
                # law 12: the asking side's corps still on the road, soonest first
                out["coming"] = [{"name": str(row["name"]), "hour": int(self._hour_of(row)),
                                  "road": self._road(row), "place": self._road_place(asks, row)}
                                 for row in self.to_come(asks)]
        return out

    def result(self) -> Dict[str, Any]:
        return {
            "attacker": int(self.lost[0]),
            "defender": int(self.lost[1]),
            "split": {"attacker": self.split(0), "defender": self.split(1)},
            "record": self.record(),
            # FUN-B2: the day waits at this hour for a word (0: it was fought whole);
            # the hour each side's Guard went in (the resolver applies its blow) —
            # 0 where the day ended before that hour came (a word given, then the
            # attack broken off: the Guard never went in)
            "halted": int(self.halted),
            "guard": [int(g) if g and g <= self.hour else 0 for g in self.guard_in],
            # FUN-B3: each side's corps that stood behind the other's line as the
            # day ended (the executor closes those roads; never sent to the client)
            "across": {SIDES[side]: self.across(side) for side in (0, 1)},
        }


def fight(setup_: Dict[str, Any], bodies: Sequence[float], strength: Sequence[float],
          price: Sequence[float], rng=None,
          routs: Sequence[Optional[Callable[[int, int], bool]]] = (None, None)) -> Dict[str, Any]:
    """Fight the day. `bodies` are the men of each side's pool, `strength` its
    effective strength and `price` what multiplies its losses — the resolver's
    own figures, attacker first. `routs[side](own_losses, enemy_losses)` is the
    resolver's morale law: would that side's lead rout on those losses?

    Law 7(c): an army that gives way at an hour pays the rest of the day's
    price in the rout, and the day's whole losses may then not bear the rout
    out (the law reads the two losses against each other). The game would find
    that army standing — so the day is fought again ON THE SAME DICE with it
    holding until a later hour, until the army the field shows running is one
    the law, on the final losses, sends from the field. An army that gives way
    in the last hour pays nothing more, so the last pass always agrees.

    Returns `{"attacker": n, "defender": n, "split": {...}, "record": {...}}`
    and leaves the same under `setup_["fought"]`."""
    source = rng if rng is not None else random
    dice = source.getrandbits(64)                     # law 5: the battle's stream moves by ONE
    hours = max(1, _int_or(setup_.get("hours"), _DEFAULTS["hours"]))
    not_before = [1, 1]
    field = None
    for _ in range(2 * hours + 1):
        field = _Field(setup_, bodies, strength, price, random.Random(dice), routs, not_before)
        field.play()
        loser = field.gave_way
        if loser is None or field.destroyed == loser or field.would_rout(loser):
            break                                     # (an army with no man left is not fought again)
        not_before[loser] = field.gave_way_hour + 1
    if field.gave_way is not None and field.would_rout(1 - field.gave_way):
        field.spent = 1 - field.gave_way              # a drawn day that spends both armies
    fought = field.result()
    setup_["fought"] = fought
    return fought


# ═══════════════════════════════════════════════════════════════════════
# The words (golden rule 11: everyday words; names as the map shows them)
# ═══════════════════════════════════════════════════════════════════════

_EVENT_RANK = ("give_way", "pursue", "ridden", "charge", "word", "silence", "carry", "break", "check",
               "wheel", "commit", "limber", "arrive", "lapse", "waver", "night", "guns", "gain", "command")


def _name(raw: Any) -> str:
    return humanize_entity_name(str(raw or "")) or "the enemy"


def _wing(side: int, part: str) -> str:
    """A part in a side's OWN frame: the attacker's left faces the defender's right."""
    if side == 1 and part != "centre":
        return "right" if part == "left" else "left"
    return part


def _where(side: int, part: str) -> str:
    """Where a corps goes in, in its own side's frame — never "his left"
    (whose?): "on the left", "at the centre"."""
    return "at the centre" if part == "centre" else f"on the {_wing(side, part)}"


def _part_or_all(field: "_Field", event: Dict[str, Any], side: int, part: str, mood: int) -> tuple:
    """(of the lead's wing, of the block's own corps): is the WHOLE of it in
    this state — broken (`mood` BROKEN: none of it still stands) or wavering
    (every block of it still standing wavers) — or only a part? A corps stands
    as one to four blocks and they break one at a time: the line says so
    (FUNB1-16 — "Charles's centre breaks and runs" was said of one block in
    four)."""
    block = next((b for b in field.blocks if b.id == event.get("block")), None)
    here = field._engaged(side, part)
    mine = ([b for b in field._of(side) if b.corps == block.corps and b.mood != BROKEN
             and b.at in PARTS + (RESERVE,)] if block is not None else [])
    if mood == BROKEN:
        return (not here, not mine)
    return (bool(here) and all(b.mood == WAVERING for b in here),
            bool(mine) and all(b.mood == WAVERING for b in mine))


def _line_for(field: "_Field", event: Dict[str, Any]) -> str:
    kind = event.get("t")
    side = SIDES.index(event["side"]) if event.get("side") in SIDES else 0
    foe = 1 - side
    lead, his_lead = _name(field._lead(side)["name"]), _name(field._lead(foe)["name"])
    corps = _name(event.get("corps")) if event.get("corps") else lead
    part = str(event.get("part") or "")
    wing = f"{lead}'s {_wing(side, part) if part else 'line'}"
    if kind == "give_way":
        if event.get("dead"):
            return f"{lead}'s army is destroyed: not a man of it is left on the field."
        return f"{lead}'s army gives way."
    if kind == "pursue":
        if event.get("horse"):
            riders = _riders(field, side) if the_chase_names_its_horse() else []   # FUN-B6 RIDERS
            if riders:
                return f"{_listed(riders)} {'ride' if len(riders) > 1 else 'rides'} down the beaten army."
            return f"{lead}'s horse rides down the beaten army."
        return f"{lead}'s men press the beaten army off the field."
    if kind == "carry":
        if event.get("open"):
            return f"{corps} finds no enemy before him on {his_lead}'s {_wing(foe, part)}."
        return f"{corps} takes {his_lead}'s {_wing(foe, part)}."
    under = " under the guns" if event.get("guns") else ""     # law 14 (never set with the seam down)
    if kind == "break":
        whole_wing, whole_corps = _part_or_all(field, event, side, part, BROKEN)
        if corps == lead:
            return (f"{wing} breaks and runs{under}." if whole_wing
                    else f"Part of {wing} breaks and runs{under}.")
        return (f"{corps}'s men break and run{under}." if whole_corps
                else f"Some of {corps}'s men break and run{under}.")
    if kind == "guns":
        # law 14: the first fire of a battery — or of guns in the next province
        his = f"{his_lead}'s {_wing(foe, part)}"
        if event.get("edge"):
            whose = f"{_name(event.get('corps'))}'s guns" if event.get("corps") else "Guns"
            return f"{whose} open on {his} from the next province."
        return f"{corps}'s guns open on {his}."
    if kind == "silence":
        whose = f"{corps}'s guns" if event.get("corps") else f"{lead}'s guns"
        return (f"{whose} silence {_name(event.get('guns'))}'s guns behind {his_lead}'s "
                f"{_wing(foe, part)}.")
    if kind == "ridden":
        row = next((r for r in field.rows[side] if r["name"] == event.get("corps")), None)
        who, many = _called(row, corps)
        where = f"{_name(event.get('guns'))}'s guns behind {his_lead}'s {_wing(foe, part)}"
        if event.get("horse"):
            return f"{who} {'ride' if many else 'rides'} down {where}."
        return f"{who} {'take' if many else 'takes'} {where}."
    if kind == "limber":
        to = f"behind {lead}'s {_wing(side, part)}"
        if event.get("forward"):
            return f"{corps}'s guns limber up and follow the line {to}."
        return f"{corps}'s guns limber up and pull back {to}."
    if kind == "wheel":
        return f"{corps} turns on {his_lead}'s {_wing(foe, part)} from the flank."
    if kind == "commit":
        where = _where(side, part)
        if event.get("charge"):
            return f"{corps}'s horse charges {his_lead}'s shaken {_wing(foe, part)}."
        if event.get("guard"):
            return f"{corps} goes in with the reserve {where}."
        if corps == lead:
            return f"{lead} sends in more of his men {where}."
        return f"{lead} sends {corps} in {where}."
    if kind == "arrive":
        if event.get("guns"):                      # law 14: a battery comes up behind its line
            return f"{corps}'s guns come up and unlimber behind {lead}'s {_wing(side, part)}."
        if event.get("road"):
            row = next((r for r in field.rows[side] if r["name"] == event.get("corps")), None)
            return _road_line(event, side, row, corps, lead, his_lead, part)
        if not part:
            return f"{corps} comes up late in the day."
        return f"{corps} comes up late in the day and goes in {_where(side, part)}."
    if kind == "command":
        return f"{corps} takes over {wing}."
    if kind in ("charge", "check"):
        # FUN-B3, the horse's rule: what the charge did, in the hour it was made
        his = f"{his_lead}'s {_wing(foe, part)}"
        if event.get("square"):
            return f"{corps}'s horse charges {his}, but his men there stand in square: the charge fails."
        if kind == "check":
            return f"{corps}'s horse charges {his_lead}'s shaken {_wing(foe, part)}, but his men there hold on."
        return (f"{corps}'s horse charges {his_lead}'s shaken {_wing(foe, part)}: "
                f"{'it breaks' if event.get('all') else 'part of it breaks'} and runs.")
    if kind == "waver":
        whole_wing, whole_corps = _part_or_all(field, event, side, part, WAVERING)
        if corps == lead:
            return f"{wing} wavers{under}." if whole_wing else f"Part of {wing} wavers{under}."
        return f"{corps}'s men waver{under}." if whole_corps else f"Some of {corps}'s men waver{under}."
    if kind == "night":
        return "Night falls; neither army has left the field."
    if kind == "word":
        return _word_line(event, side, lead, corps, his_lead)
    if kind == "lapse":
        return f"{corps} will be held no longer: he presses again."
    if kind == "gain":
        where = _WHERE.get(str(field.ground["features"].get(part) or ""), "")
        if corps == lead:
            return f"{wing} gains ground{(' ' + where) if where else ''}."
        return f"{corps}'s men gain ground{(' ' + where) if where else ''}."
    return ""


def _riders(field: "_Field", side: int) -> List[str]:
    """FUN-B6 RIDERS: the horse that chases a beaten army in this hour — each
    corps of `side` with horse on the field and not broken (the chase's own
    test, `_rout`), most horse first, then by name; called as every line calls
    a corps (`_called`: "Murat's horse", "Napoleon's Guard"), and a corps of
    foot or the army's lead by his name ("Ney's horse")."""
    horse: Dict[int, int] = {}
    for b in field._of(side):
        if b.arm == "cavalry" and b.mood != BROKEN and b.at != OFF and b.men > 0:
            horse[b.corps] = horse.get(b.corps, 0) + b.men
    rows = field.rows[side]
    out: List[str] = []
    for index in sorted(horse, key=lambda i: (-horse[i], str(rows[i].get("name") or ""))):
        row = rows[index]
        who = _name(row.get("name"))
        called, _many = _called(row, who)
        out.append(called if called.endswith(("'s horse", "'s Guard")) else f"{who}'s horse")
    return out


def _called(row: Optional[Dict[str, Any]], name: str = "") -> tuple:
    """How a corps is called in a line, and whether that is plural: a man by
    his name; a sovereign's corps that does not lead, "Napoleon's Guard"; the
    horse, "Murat's horse"; the guns, "Marmont's guns" (plural) — the same
    words on the field, the card and the panel, for either side."""
    if not row:
        return name, False
    who = _name(row.get("name"))
    if row.get("lead"):
        return who, False
    if row.get("sovereign"):
        return f"{who}'s Guard", False
    if row.get("arm") == "cavalry":
        return f"{who}'s horse", False
    if row.get("arm") == "artillery":
        return f"{who}'s guns", True
    return who, False


def _road_line(event: Dict[str, Any], side: int, row: Optional[Dict[str, Any]], corps: str,
               lead: str, his_lead: str, part: str) -> str:
    """A corps comes onto the field by its road (FUN-B3, law 12) — said of
    either side's corps in the same words: where it comes in, never the
    province it marched from. A corps behind the enemy closes his road back
    where the map says so (`closes`: the game's own retreat rule)."""
    road = str(event.get("road") or "")
    who, many = _called(row, corps)
    comes, held = ("come", "are held back") if many else ("comes", "is held back")
    closed = f": {his_lead}'s road back is closed." if (row or {}).get("closes") else "."
    if not part:                                   # the horse and the Guard: held back
        if event.get("rear"):
            return f"{who} {comes} up behind {his_lead}'s line and {held} there{closed}"
        if road in (ROAD_LEFT, ROAD_RIGHT):
            return f"{who} {comes} up on {lead}'s {road} and {held}."
        return f"{who} {comes} up behind {lead}'s line and {held}."
    if road == ROAD_BEHIND:
        return f"{who} {comes} up behind {his_lead}'s line{closed}"
    if road in (ROAD_LEFT, ROAD_RIGHT):
        if event.get("open"):
            return (f"{who} {comes} up on {lead}'s {road}, finds no enemy before him, and turns "
                    f"on {his_lead}'s {_wing(1 - side, part)}.")
        if a_road_hits_the_flank():
            return f"{who} {comes} up on {lead}'s {road} and falls on {his_lead}'s flank."
        return f"{who} {comes} up on {lead}'s {road}."
    return f"{who} {comes} up behind {lead}'s line and {'go' if many else 'goes'} in {_where(side, part)}."


def _word_line(event: Dict[str, Any], side: int, lead: str, corps: str, his_lead: str = "") -> str:
    """A word given at a stop (FUN-B2). The player's own is said as his —
    "You send in the Guard at the centre." — a commander's as the commander's.
    FUN-B5 (law 14): guns MASSED turn their fire and do not move — said of the
    enemy's wing they turn on (`his_lead`, where the caller has his name)."""
    word = str(event.get("word") or "")
    part = str(event.get("part") or "")
    where = _where(side, part) if part else ""
    yours = bool(event.get("yours"))
    if word == "reserve":
        return f"You send the reserve in {where}." if yours else f"{lead} sends his reserve in {where}."
    if word == "guard":
        return f"You send in the Guard {where}." if yours else f"{lead} sends in the Guard {where}."
    if word == "guns" and event.get("mass"):
        on = (f"{his_lead}'s {_wing(1 - side, part)}" if his_lead
              else f"the enemy before {'your' if yours else 'his'} {_wing(side, part)}")
        # (said with the button's own word, "Mass the guns": December 6, the readers of
        # the player's own window did not know "turns his gun corps' fire on" for the
        # enemy's massing — two of three missed it)
        if event.get("gun_corps"):
            # (every corps brings its own guns, and those are not turned: the word is the gun corps')
            return (f"You mass your gun corps' fire on {on}." if yours
                    else f"{lead} masses his gun corps' fire on {on}.")
        return f"You mass every gun on {on}." if yours else f"{lead} masses every gun on {on}."
    if word == "guns":
        return f"You mass the guns {where}." if yours else f"{lead} masses his guns {where}."
    if word == "horse":
        return f"You loose the horse {where}." if yours else f"{lead} looses his horse {where}."
    if word == "hold":
        if yours:
            return f"You tell {corps} to hold {where}."
        return f"{lead} holds {where}." if corps == lead else f"{lead} tells {corps} to hold {where}."
    if word == "back":
        if yours:
            return f"You tell {corps} to give ground {where}."
        return (f"{lead} gives ground {where}." if corps == lead
                else f"{lead} has {corps} give ground {where}.")
    if word == "break_off":
        return "You break off the attack." if yours else f"{lead} breaks off the attack."
    return ""


_POSTURE_VERBS = {"press": "presses", "hold": "holds", "back": "gives ground"}


def _posture_lines(field: "_Field") -> List[str]:
    """Who presses, who holds, who gives ground — each said once in a day, in a
    quiet hour (FUN-B2, law 8): "Ney's centre presses.", "Davout holds on
    Ney's right." A corps that stands on BOTH wings and does the same on each
    is said once, of both (FUNB2-21: "Massena presses on Ney's left." was said
    of a man whose name stood on the right, by the larger body of his men)."""
    out: List[str] = []
    for side in (0, 1):
        lead = _name(field._lead(side)["name"])
        does: Dict[str, tuple] = {}
        for part in PARTS:
            verb = _POSTURE_VERBS.get(field.posture[side].get(part, ""))
            row = field._commander(side, part) if verb else None
            if row is not None:
                does[part] = (_name(row["name"]), verb)
        both = "left" in does and does.get("left") == does.get("right") and does["left"][0] != lead
        for part in PARTS:
            if part not in does or (both and part == "right"):
                continue
            corps, verb = does[part]
            wing = _wing(side, part)
            if corps == lead:
                line = f"{lead}'s {wing} {verb}."
            elif part == "centre":
                line = f"{corps} {verb} in {lead}'s centre."
            elif both:
                line = f"{corps} {verb} on both of {lead}'s wings."
            else:
                line = f"{corps} {verb} on {lead}'s {wing}."
            if line not in field.posture_told:
                out.append(line)
    return out


_QUIET_HOURS = ("The firing goes on along the line.", "Neither line gives ground.",
                "The guns answer one another.", "Both lines hold; the smoke thickens.")


def _quiet_hours(field: "_Field") -> tuple:
    """A quiet hour's lines. FUN-B5 (law 14): "The guns answer one another."
    is said only of an hour in which both sides' guns fired; one side's —
    "Ney's guns keep up their fire."; no gun fired — the muskets'. (Seam down:
    FUN-B1's four lines, whatever stands on the field.)"""
    if not the_guns_stand_back():
        return _QUIET_HOURS
    fired = sorted({0 if str(shot[0]).startswith("a") else 1 for shot in field.shots}
                   | {side for guns in field.line_guns.values() for side in (0, 1) if guns[side] > 0})
    if len(fired) == 2:
        return _QUIET_HOURS
    line = (f"{_name(field._lead(fired[0])['name'])}'s guns keep up their fire." if fired
            else "The musketry rolls along the line.")
    return _QUIET_HOURS[:2] + (line,) + _QUIET_HOURS[3:]


def _guns_said(field: "_Field") -> List[str]:
    """Law 14: what became of the guns, for the day's end — one plain line for
    each battery silenced, ridden down or taken, in the order it happened."""
    out: List[str] = []
    for hour, what, side, corps, by in field.gun_fates:
        when = f"in the {_ordinal(hour)} hour"
        theirs = f"{_name(corps)}'s guns"
        if what == "silence":
            out.append(f"{_name(by)}'s guns silenced {theirs} {when}." if by
                       else f"{theirs} fell silent {when}.")
            continue
        row = next((r for r in field.rows[1 - side] if r["name"] == by), None)
        who, _many = _called(row, _name(by))
        out.append(f"{who} {'rode down' if what == 'ridden' else 'took'} {theirs} {when}.")
    return out


def _said(field: "_Field") -> str:
    """The hour's one line: its heaviest happening — and never the line the
    hour before it had (a second hour of the same thing is said another way).
    FUN-B2: a quiet hour says who presses and who holds, each once, before it
    says that ground was gained."""
    last = field.timeline[-1]["said"] if field.timeline else ""
    events = sorted(field.events,
                    key=lambda e: _EVENT_RANK.index(e["t"]) if e.get("t") in _EVENT_RANK else 99)
    if events and events[0].get("t") == "word" and events[0].get("word") == "horse":
        # (FUN-B3) the horse he loosed, and what its charge did: one line, the charge's
        told = next((e for e in events if e.get("t") == "check" and e.get("side") == events[0].get("side")
                     and e.get("part") == events[0].get("part")), None)
        if told is not None:
            events = [told] + [e for e in events if e is not told]
    heavy = [e for e in events if e.get("t") != "gain"]
    lines = [line for line in (_line_for(field, e) for e in heavy) if line]
    if field.hour == 1 and not heavy:
        lines.insert(0, f"The lines close: {_name(field._lead(0)['name'])} "
                        f"against {_name(field._lead(1)['name'])}.")
    if events and events[0].get("t") == "pursue" and lines and lines[0] == last:
        lines.insert(0, "The pursuit goes on until dark.")
    postures = _posture_lines(field)
    lines += postures
    lines += [line for line in (_line_for(field, e) for e in events if e.get("t") == "gain") if line]
    quiet = _quiet_hours(field)
    lines += [quiet[(field.hour + k) % len(quiet)] for k in range(len(quiet))]
    for line in lines:
        if line != last:
            if line in postures:
                field.posture_told.add(line)
            return line
    return lines[0]


def _ordinal(hour: int) -> str:
    return _ORDINALS[max(0, min(int(hour), len(_ORDINALS) - 1))]


def _given(field: "_Field", side: int, part: str, corps: str = "") -> str:
    """The man the PLAYER gave this part of his line — as the map shows his
    name — or "": only where the player's own card stood for this side, and
    (with `corps`) only when it is that man."""
    hand = field.hand[side]
    if not (hand.get("ask") or hand.get("words")) or field._left_from(side) == 1:
        return ""
    held = field.dawn_command.get((side, part), "")
    if not held or (corps and held != corps):
        return ""
    return _name(held)


def _guard_said(field: "_Field", side: int, lead: List[str]) -> str:
    """ " You sent in the Guard at the centre after the sixth hour." — or ""."""
    word = next((w for w in field.words_said
                 if w.get("word") == "guard" and w.get("side") == SIDES[side]), None)
    if word is None:
        return ""
    who = "You" if word.get("yours") else lead[side]
    return (f" {who} sent in the Guard {_where(side, str(word.get('part') or ''))} "
            f"after the {_ordinal(int(word.get('hour') or 0))} hour.")


def _came_said(field: "_Field", side: int, raw: Any) -> str:
    """ "Soult came up on Ney's right in the fourth hour" · "Davout came up
    behind Mack's line in the fourth hour, closing Mack's road back" — of a
    corps that came INTO THE LINE by a flank road or behind the enemy; else ""."""
    came = field.came_by.get((side, str(raw or "")))
    if not came or came[1] not in PARTS:
        return ""
    hour, _part, road = came
    who = _name(raw)
    if road == ROAD_BEHIND:
        his = _name(field._lead(1 - side)['name'])
        row = next((r for r in field.rows[side] if r["name"] == raw), None) or {}
        closing = f", closing {his}'s road back" if row.get("closes") else ""
        return f"{who} came up behind {his}'s line in the {_ordinal(hour)} hour{closing}"
    if road in (ROAD_LEFT, ROAD_RIGHT):
        return f"{who} came up on {_name(field._lead(side)['name'])}'s {road} in the {_ordinal(hour)} hour"
    return ""


def _first_road_said(field: "_Field", side: int) -> str:
    """The first of a side's corps to come in by a flank or the rear, said."""
    rows = sorted((came[0], name) for (who, name), came in field.came_by.items()
                  if who == side and came[1] in PARTS and came[2] in (ROAD_LEFT, ROAD_RIGHT, ROAD_BEHIND))
    return _came_said(field, side, rows[0][1]) if rows else ""


def _across_said(field: "_Field", loser: int, line: str) -> str:
    """ " Davout stood behind Mack's line: Mack's road back was closed." — a
    corps that stood behind the beaten army when it gave way and closed its
    road (`closes`), where the line has not said so already. The Guard held
    back behind his line is named too."""
    foe = 1 - loser
    rows = {str(row["name"]): row for row in field.rows[foe]}
    names = [_called(rows.get(name), _name(name))[0] for name in field.across(foe)
             if f"{_name(name)} came up behind" not in line]
    if not names:
        return ""
    his = _name(field._lead(loser)['name'])
    return f" {_listed(names)} stood behind {his}'s line: {his}'s road back was closed."


_MEN_CLAUSES = ("you had more men — ", "he had more men — ", "the numbers were close — ")


def the_men_said(why: Any, ours: int, his: int, margin: float) -> Any:
    """FUN-B3 (the user's answer: "The men who fought"). The "Why:" clause
    that counts the men (`battle_telling.why_plain`, the player's own view) is
    said again with the men who stood on the field, by the same margin — so
    the card, the blocks, the end screen and "Why:" give ONE figure. Only what
    is SAID changes: the game's rulings on who was outnumbered read what they
    read. A list with no such clause, or no men to count, is left as it was."""
    ours, his = int(ours or 0), int(his or 0)
    if not isinstance(why, list) or ours <= 0 or his <= 0:
        return why
    if ours >= margin * his:
        said = f"you had more men — {ours:,} against {his:,}"
    elif his >= margin * ours:
        said = f"he had more men — {his:,} against your {ours:,}"
    else:
        said = f"the numbers were close — your {ours:,} against {his:,}"
    return [said if isinstance(line, str) and line.startswith(_MEN_CLAUSES) else line
            for line in why]


def say_how_the_day_went(record: Dict[str, Any], outcome: str) -> None:
    """FUN-B3 (the user's answer: "Keep the banner, fix the line"). A day on
    which no army gave way and the game still names a winner (a victory on
    points: the beaten side lost more than one and a half times what the
    victor did, and both armies stay on the field) says so in the field's own
    line — the banner over it ("THE FIELD IS LOST", "THE ASSAULT FAILS") is
    the table's, and no longer stands over "Neither line broke before night."
    alone. Called by the executor once the game has classed the battle; the
    field itself gives no verdict (law 7)."""
    if not a_day_lost_says_how() or not isinstance(record, dict):
        return
    if record.get("gave_way") or (record.get("hand") or {}).get("broke_off"):
        return
    winner = {"attacker_tactical_victory": "attacker", "attacker_victory": "attacker",
              "defender_tactical_victory": "defender", "defender_victory": "defender"}.get(str(outcome or ""))
    sides = record.get("sides") or {}
    if not winner or not isinstance(sides.get(winner), dict):
        return
    loser = "defender" if winner == "attacker" else "attacker"
    won = _name((sides.get(winner) or {}).get("lead"))
    lost = _name((sides.get(loser) or {}).get("lead"))
    why = str(record.get("why") or "").rstrip()
    said = f"{won} had the better of the day: {lost} lost many more men."
    if why.startswith("Neither line broke before night."):
        rest = why[len("Neither line broke before night."):]
        record["why"] = f"Neither line broke before night, but {said}{rest}"
    elif said not in why:
        record["why"] = f"{why} {said}".strip()


def _why(field: "_Field") -> str:
    """What decided the day, in one line that is true because the field did
    it. FUN-B2: where the player's own card stood, the line names his hand —
    the man he gave the wing that decided it; the Guard he sent in."""
    lead = [_name(field._lead(side)["name"]) for side in (0, 1)]
    if field.broke_off is not None:
        side = field.broke_off
        yours = any(w.get("word") == "break_off" and w.get("yours") for w in field.words_said)
        return (f"{'You' if yours else lead[side]} broke off the attack after the "
                f"{_ordinal(field.hour)} hour; neither army had left the field.")
    if field.gave_way is None:
        # the player's own Guard, sent in on a day no army left the field: said too
        guard = "".join(_guard_said(field, side, lead) for side in (0, 1)
                        if field.guard_in[side] and field.guard_in[side] <= field.hour
                        and any(w.get("word") == "guard" and w.get("yours") and w.get("side") == SIDES[side]
                                for w in field.words_said))
        hurt = [side for side in (0, 1) if field.first_carry.get(side)]
        if len(hurt) == 2:
            return "Both lines were broken into, and both armies held till night." + guard
        if hurt:
            side = hurt[0]
            part, when, taker = field.first_carry[side]
            came = _came_said(field, 1 - side, taker)
            if came:                               # FUN-B3: the line names the road
                return (f"{came}; he took {lead[side]}'s {_wing(side, part)} in the "
                        f"{_ordinal(when)} hour, but {lead[side]}'s army held till night.") + guard
            mine = _given(field, 1 - side, part, taker)
            if mine:
                return (f"You gave {mine} the {_wing(1 - side, part)}; he took {lead[side]}'s "
                        f"{_wing(side, part)} in the {_ordinal(when)} hour, but {lead[side]}'s "
                        f"army held till night.") + guard
            lost = _given(field, side, part)
            if lost:
                return (f"You gave {lost} the {_wing(side, part)}; it was driven in, "
                        f"but {lead[side]}'s army held till night.") + guard
            return (f"{lead[side]}'s {_wing(side, part)} was driven in, "
                    f"but his army held till night.") + guard
        return "Neither line broke before night." + guard
    loser = field.gave_way
    hour = _ordinal(field.gave_way_hour)
    if field.destroyed == loser:
        return f"{lead[loser]}'s army was destroyed in the {hour} hour: not a man of it was left on the field."
    first = field.first_carry.get(loser)
    came = _came_said(field, 1 - loser, first[2]) if first else _first_road_said(field, 1 - loser)
    if not first:
        # (seen in the real game, December 6: "Mack's army gave way in the first hour
        # under its losses" — 85 men; his army came onto the field still shaken from
        # the defeat of two turns before, and the line gave no reason the player
        # could see. A lead this near his breaking point at dawn goes at the first
        # losing hour: the resolver's smallest losing blow, `SHAKEN_AT_DAWN`.)
        row = field._lead(loser)
        shaken = (a_shaken_army_is_told_as_shaken()
                  and _int_or(row.get("morale"), 100) <= _int_or(row.get("rout_at"), 25) + SHAKEN_AT_DAWN
                  and field.gave_way_hour <= 2)
        why = "already shaken when the day began" if shaken else "under its losses"
        if shaken:
            line = (f"{came}; {lead[loser]}'s army was {why}, and gave way in the {hour} hour."
                    if came else f"{lead[loser]}'s army was {why}, and gave way in the {hour} hour.")
        else:
            line = (f"{came}; {lead[loser]}'s army gave way in the {hour} hour {why}."
                    if came else f"{lead[loser]}'s army gave way in the {hour} hour {why}.")
    else:
        part, when, taker = first
        mine = "" if came else _given(field, 1 - loser, part, taker)
        lost = "" if (mine or came) else _given(field, loser, part)
        if came:                                   # FUN-B3: the line names the road
            line = f"{came}; he took {lead[loser]}'s {_wing(loser, part)} in the {_ordinal(when)} hour"
            if field.turned.get(loser):
                line += f", {lead[loser]}'s line was hit in the flank"
            line += (f", and {lead[loser]}'s army gave way." if when == field.gave_way_hour
                     else f", and {lead[loser]}'s army gave way in the {hour} hour.")
        elif mine or lost:
            line = (f"You gave {mine} the {_wing(1 - loser, part)}; he took {lead[loser]}'s "
                    f"{_wing(loser, part)} in the {_ordinal(when)} hour" if mine else
                    f"You gave {lost} the {_wing(loser, part)}; it broke in the {_ordinal(when)} hour")
            if field.turned.get(loser):
                line += f", {lead[loser]}'s line was hit in the flank"
            line += (f", and {lead[loser]}'s army gave way." if when == field.gave_way_hour
                     else f", and {lead[loser]}'s army gave way in the {hour} hour.")
        else:
            line = f"{lead[loser]}'s {_wing(loser, part)} broke in the {_ordinal(when)} hour"
            if field.turned.get(loser):
                line += " and his line was hit in the flank"
            line += ("; his army gave way." if when == field.gave_way_hour
                     else f"; his army gave way in the {hour} hour.")
    if field.guard_in[1 - loser] and field.gave_way_hour >= field.guard_in[1 - loser]:
        line += _guard_said(field, 1 - loser, lead)
    line += _across_said(field, loser, line)
    if field.spent is not None:
        line += f" {lead[field.spent]}'s army was worn out as well, and left the field too."
    return line


def _listed(names: List[str]) -> str:
    names = [n for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _offer(field: "_Field", side: int) -> List[Dict[str, Any]]:
    """What the side asked may say at this stop: every word with its price,
    whether it can be given and why not, and what it will DO — in everyday
    words, said before it is pressed (golden rule 11)."""
    lead = _name(field._lead(side)["name"])
    foe = _name(field._lead(1 - side)["name"])
    rows = field.rows[side]
    out: List[Dict[str, Any]] = []
    purse = int(field.purse[side])
    later = [h for h in field.stops if h > field.halted]
    until = f"the {_ordinal(later[0])} hour" if later else "nightfall"

    def add(word: str, part: str, label: str, does: str, mass: bool = False) -> None:
        why = "" if word == "leave" else field.cannot(side, word, part)
        out.append({"word": word, "part": part,
                    "price": field._price(side, word) if word in WORD_PRICES else 0,
                    "ok": 0 if why else 1, "why": why, "label": label, "does": does})
        if mass:
            out[-1]["mass"] = 1                    # law 14: this word turns the guns' fire; nothing moves

    def tell(part: str) -> str:
        """Law 14 — what the massed guns can do to that line in the hours they
        have, said before the press (the reading a careful commander masses by,
        `_guns_can_break` — on what the player can SEE of that line: the review,
        December 6, found it read the enemy's own morale, which no screen shows,
        and the button told a corps shaken before the battle from a fresh one)."""
        index = (field.stops.index(field.halted) + 1) if field.halted in field.stops else 0
        if index and field._hours_massed(index) < MASS_HOURS:
            return "Too little of the day is left for massed guns to break a line."
        heart = field._heart_seen(1 - side, part)
        if field._shaken(1 - side, part) or (heart is not None and heart <= WAVER_MARGIN):
            return ("His men there are shaken already: your horse and foot can break them, and the "
                    "guns add little.")
        if index and field._guns_can_break(side, part, index, seen=True):
            return f"His men there look worn: your guns should bring them to breaking before {until}."
        return (f"His men there look fresh: your guns will wear them down, not break them, "
                f"before {until}.")

    def massed_on(part: str) -> str:
        """Law 14 — what "Mass the guns" will do, said before the press: which
        guns turn, on whom, for how long, what they can do to that line in
        those hours, and what the rest of his line is spared. (December 6,
        2026: in fewer words — at the player's own window, 5120x1440 at 1.8
        with his text at 115 %, the panel's help shows two lines and this ran
        to three; the hour is said once, by the reading where it says it.)"""
        his = f"{foe}'s {_wing(1 - side, part)}"
        bearing = field._guns_that_bear(side, part)
        if not bearing:
            return f"Your guns turn their fire on {his}."
        turned = _listed([
            f"{_name(name)}'s {guns} gun{'' if int(guns) == 1 else 's'} "
            + ("from next door" if stands == NEXT_DOOR else f"behind your {_wing(side, stands)}")
            for name, guns, stands in bearing])
        verb = "turns its" if len(bearing) == 1 and int(bearing[0][1]) == 1 else "turn their"
        reading = tell(part)
        when = "" if f"before {until}" in reading else f" until {until}"
        names = {name for name, _guns, _stands in bearing}
        others = sorted({_name(rows[b.corps]["name"]) for b in field._of(side)
                         if field._fires(b) and rows[b.corps]["name"] not in names})
        rest = (f" {_listed(others)}'s guns cannot reach it and fire on as before." if others
                else " The rest of his line is spared your guns' fire.")
        if field.own_guns:
            # (every corps brings its own guns: those are not turned — the word's
            # own help says so, `battle_hand.MASSING_SAYS_GUN_CORPS`, shown as the
            # word is chosen; each part's sentence says only the gun corps')
            rest = (f" {_listed(others)}'s guns cannot reach it and fire on as before." if others
                    else " The rest of his line is spared your gun corps' fire.")
        # the duel, said before the press: his guns behind that part take some of
        # this fire; his guns that fire on yours go unanswered where yours turn away
        behind = sorted({_name(field.rows[1 - side][e.corps]["name"])
                         for e in field._guns_behind(1 - side, part) if field._fires(e)})
        duel = f" Some of your fire falls on {_listed(behind)}'s guns behind them." if behind else ""
        for ours, theirs in field._left_unanswered(side, part):
            duel += (f" {_name(theirs)}'s guns fire on {_name(ours)}'s, which will not answer meanwhile "
                     f"and may be silenced.")
        return f"{turned} {verb} fire on {his}{when}. {reading}{duel}{rest}"

    def who(word: str, part: str) -> str:
        moved = field._moved_by(side, word, part)
        seen: List[str] = []
        for b in moved:
            name = _name(rows[b.corps]["name"])
            if name not in seen:
                seen.append(name)
        return _listed(seen)

    shock = guard_shock()
    for part in PARTS:
        where = _where(side, part)
        to = "to the centre" if part == "centre" else f"to the {_wing(side, part)}"
        men = who("reserve", part)
        add("reserve", part, f"Send the reserve {to}",
            f"{men}'s men go in {where} now, all at once." if men
            else f"The men held back go in {where} now, all at once.")
        add("guard", part, f"Send in the Guard {where}",
            f"The Guard goes in {where}. {foe} loses heart"
            + (f" ({shock} off his morale)" if shock else "")
            + ". If your army is beaten after it, every corps of yours that fought loses heart too.")
        men = who("horse", part)
        if men and the_horse_charges():
            # (the horse's rule) the button says what the charge will do, before the press
            shaken = any(b.mood == WAVERING for b in field._engaged(1 - side, part))
            add("horse", part, f"Loose the horse {where}",
                (f"{men}'s horse charges {where}: {foe}'s shaken men there may break at once."
                 if shaken else
                 # (seen staging the walk: at the two stops his line is nearly always
                 # steady, and "a charge breaks only shaken men" read as "do not" —
                 # loosed there the horse charges of itself the hour they waver)
                 f"{men}'s horse goes in {where}. {foe}'s men there are steady: the horse will charge "
                 f"them when they waver."))
        else:
            add("horse", part, f"Loose the horse {where}",
                f"{men}'s horse charges {where}." if men else f"The horse held back charges {where}.")
        if field._guns_mass(side):
            add("guns", part, f"Mass the guns on {foe}'s {_wing(1 - side, part)}", massed_on(part),
                mass=True)
            continue
        men = who("guns", part)
        if field.own_guns and not any(b.arm == "artillery" and b.mood != BROKEN for b in field._of(side)):
            # every corps brings its own guns, and this side has no gun corps to mass:
            # the button says what the word is for (its `why`: `NO_GUN_CORPS`)
            add("guns", part, f"Mass the guns on {foe}'s {_wing(1 - side, part)}",
                "A gun corps turns all its fire on one part of his line. Each corps' own guns "
                "stay with it and fire at the men in front of them.")
            continue
        add("guns", part, f"Mass the guns {where}",
            f"{men}'s guns move {to}." if men else f"The guns move {to}.")
    for part in PARTS:
        row = field._commander(side, part)
        if row is None:
            continue
        man = _name(row["name"])
        where = _where(side, part)
        bold = str(row.get("nature") or "") == "aggressive"
        spell = (f" He is a bold man: after {TOLD_HOURS} hours he presses again." if bold else "")
        add("hold", part, f"Tell {man} to hold {where}",
            f"{man} holds: fewer of his men fall there, and more fall elsewhere in your line.{spell}")
        add("back", part, f"Tell {man} to give ground {where}",
            f"{man} gives ground: far fewer of his men fall there, more fall elsewhere, "
            f"and {foe} gains ground on that wing.{spell}")
    if side == 0:
        # (FUN-B4) only the attacker can break off — a defender's stop does not
        # offer a word he can never give (it was offered closed: "Only the
        # attacker can break off.")
        add("break_off", "", "Break off the attack",
            "The battle ends now with the losses so far. Nobody is driven off: both armies "
            "stay on this field.")
    add("stand", "", "Go on", f"No more words here. The battle goes on to {until}.")
    # (FUNB2-35: it did not say that a battle left to him is his — the Guard too)
    guard_waits = purse >= WORD_PRICES["guard"] and any(
        b.at == RESERVE and rows[b.corps].get("sovereign") for b in field._of(side))
    add("leave", "", f"Leave the rest to {lead}",
        (f"{lead} commands the rest of the day, and spends the {purse} "
         f"point{'' if purse == 1 else 's'} left as the man he is"
         + (" — he may send in the Guard. " if guard_waits else ". ") if purse
         else f"{lead} commands the rest of the day. ")
        + "The battle stops no more.")
    return out
