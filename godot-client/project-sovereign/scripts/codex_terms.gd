extends RefCounted
class_name CodexTerms

# =============================================================================
# Session UI-5 (November 12, 2026) — the words of "Help & Keys" (data only).
# =============================================================================
# Every line below was written from the code and the docs it names, and only
# what could be confirmed there is listed (an unconfirmed term is left out,
# not guessed). Sources: docs/SYSTEMS_REFERENCE.md (§2 trust, authority,
# defiance, vindication; §3 states; §6 cavalry; §9 fog; §17 coalition; war
# exhaustion; autonomy levels), docs/DIPLOMACY_SPEC.md (§ treaty states),
# docs/DYNAMISM_SPEC.md (§3 Alarm, §4 Questions, §6 crowns), docs/NAVAL_SPEC.md
# (§4), docs/JEALOUSY_SPEC.md, docs/MARSHAL_RECRUITMENT_SPEC.md,
# backend/models/region.py (stability tiers), backend/models/world_state.py
# (supply attrition), backend/game_logic/calendar.py, backend/game_logic/
# vassal.py, backend/game_logic/diplomacy.py (OBJECTIVE_TYPE_DISPLAY),
# backend/ai/validation.py (VALID_ACTIONS), backend/ai/question_desk.py and
# the boot help in main.gd (_print_boot_help); the day's points, great battles
# and the Guard from backend/game_logic/battle_day.py (row BA, BA-3); the last
# hour and pursuit from backend/commands/combat_executor.py, news of a battle
# from backend/game_logic/battle_news.py and intel_surfaces.py (row BA, BA-4).
# Terms are sorted A to Z.

const TERMS: Array = [
	["Actions", "Your marshals' day is a pool of military actions: an order spends them, a question to Berthier is free. A marching order (march, pursue, hold) costs two, support one, garrison two, and waiting is free. Look at the counter by the End Turn button for what is left."],
	["Administrative actions", "A second, separate pool for the business of the realm: recruiting troops, building, repairing, laws, decrees and commissioning marshals. Spending one never touches the orders you can give your marshals, and the reverse."],
	["Alarm of Europe", "When another court swallows a province, the courts around it grow alarmed at the conqueror, a capital more than an ordinary province, so conquest by Europe's own courts is not free. Your own conquests raise your threat and each country's fear of France instead (see Threat and Fear)."],
	["Alliance", "The top of the treaty ladder: offensive and defensive, joint wars, the largest trade income. A nation cannot keep an alliance or defensive alliance with two courts that are at war with each other, which is how coalitions are split."],
	["Armistice", "A ceasefire between two courts at war: no combat, no trade, no entering the other's soil. It lasts at least five turns, either side may end it (back to war), and it ripens into peace only if relations have not fallen below -60."],
	["Attrition", "Armies that stand in a province beyond what it can feed lose men every turn, up to 6% of their strength. Three or more corps crowded into one province lose a further 1% per extra marshal even when they are fed, so one great ball of an army starves faster than scattered corps."],
	["Authority", "Your standing as Emperor, from 0 to 100, with every marshal and court. You spend it to overrule a marshal by your own word and on titles and laws; victories win it back; defeats, broken promises and always giving way to objections cost it. Nothing can be bought that would leave it under 60. At 80 or more the marshals obey more readily; below 50 they defy more and the trust you earn is halved. The crown on the top bar shows it — hover it for what each level does."],
	["Autonomy", "How much freedom a vassal keeps: Puppet, Satellite or Autonomous. The tighter the grip, the more tribute you take and the faster its loyalty drains each turn; an Autonomous vassal keeps its own marshals and its loyalty slowly mends."],
	["Berthier's reading", "On the table of a day that awaits your word, Berthier reads the enemy commander's next word as things stand: he will strike, he may strike, or he will not strike. It is the rule he follows, read at the two ends of his mood, and it says only what you could see for yourself: \"may\" is said of anything that turns on his mood, or on a corps or a state out of your sight. A clash changes the reading. Left to it, your own marshal says what he would do the same way."],
	["Blockade", "A fleet in blockade posture that is at least 1.25 times as strong as the defender's fleet shuts the blockaded court's trade: its trade income is halved. It covers every enemy at war with it at once, and the Admiralty shows who blockades whom."],
	["The Cabinet", "Talleyrand and your envoys. Every diplomatic act is made through the Cabinet and priced in diplomatic points, and Talleyrand will give counsel and assess whether a proposal is likely to be accepted before you spend a point."],
	["The calendar", "One turn is half a month, two turns a month, twenty-four a year. The date is only a label (the campaign opens on Late September 1805) and no rule reads it."],
	["Cavalry limits", "Horses cannot sit still. A cavalry corps held in a defensive stance for three turns is switched to aggressive, and one fortified for three turns is unfortified, each at a cost of 3 trust. Infantry has no such limit."],
	["Coalition", "The price of winning. Each country keeps its own fear of France (see Fear). When your threat in Europe reaches 60 a coalition begins to gather for three turns; at 80 it is declared at once. A country whose fear passes 50 joins — unless it is your ally, your vassal or under truce with you, or it neither borders you (or a vassal of yours) nor lost or wants land you hold. A coalition needs at least three. While one stands, any country that crosses the line joins it. A member that joined out of fear goes home when its fear falls under 25, and will then take your peace. Its weakest member, the one most worn by war, may be approached for separate terms."],
	["Crowns and recognition", "A new crown can be erected at the peace table, and a marshal may be crowned king, which costs you your best sword and leaves the marshals passed over with grievances. Legitimist courts may withhold recognition of a new crown."],
	["The day's points", "In the 1805 campaign a pitched battle is fought on the battlefield in three rounds (see Order of battle); this entry is for a battle still fought as a day of clashes — a game saved before the battlefield, with a day still open. When a pitched battle — 50,000 men or more engaged, both sides together — does not decide the day, the day stays open and each side holds points for the rest of it: two, or three under a commander of high command (8 or more). You and the enemy speak in turns, and the side that did not open the battle speaks first. A word is an order you already know, and it costs points, never an action: the lead presses, another corps leads, the guns open, a corps is brought up or the lead digs in for one point; the Guard for two. To stand, to break off, to fall back or to leave the rest of the day to your marshal costs nothing. The table offers to bring up a corps only where a written order would bring him to this field; a support order for any other corps is an ordinary order, at an action, and the day keeps its points. The enemy answers by his own temper. Two silences in a row, both purses empty or a side leaving the field, and night falls. Say nothing and your corps has stood: he plays what he has left as your turn ends. On the battle table the day's stakes head the words — each purse in pips and in figures, his temper, his road and Berthier's reading of what he will do (see Berthier's reading) — the digits 1 to 9 give the words, and every word says under its name what it costs and what it does: a press its odds and the men on each side, to dig in what the stance is worth to that marshal, an exit that it is free and what it ends. A line that breaks decides the day at once; a day no clash decides drives nobody off, and the fight may be renewed the next turn. A lead holds one day at a time: a second pitched battle he fights while it is open is a single clash. If he wins it and advances he has left his first field, and that day ends where it stands. However a day ends, its clashes and its toll are told in one line, and a day the night closes is told in the morning."],
	["Declared goals (war purpose)", "The stated reason for a war: Conquest, Subjugation, Forced Alliance, Defense or Liberation. It costs no action, and it decides what the peace table may legitimately demand."],
	["Defiance", "After you insist on an order against a marshal's moderate, strong or extreme objection, he may refuse and do what his nature prefers. The chance is capped at 40%. Bold men attack and careful men fortify; a marshal who goes to the letter never defies."],
	["Diplomatic points (DP)", "The Cabinet's currency. Proposals, missions and the other acts of diplomacy are priced in them, and they return each turn."],
	["The Dispatch", "The morning briefing at the start of each turn, drawn only from what your scouts and borders let you see. It can be read again from its own screen (see Keys)."],
	["Drill", "A two-turn exercise: the first turn drilling, the second locked in. The next attack the marshal makes gets +20%, once. While drilling he defends at -25%, so do not be caught at it."],
	["End of the day", "The day ends when you say so, with End Turn. Spending your very last action never ends it for you. Then Europe moves, the day becomes half a month later, and the Morning Dispatch tells what happened."],
	["Ending a war", "Press Make peace on the war's card at the top right of the map, or open the Cabinet, choose the court and look under END THE WAR. The peace table opens. THIS DEAL says in plain words what you get, what you give and what you keep, and each court's row says whether it will sign and, if not, why. Offer them more and Ask for more change the deal; Review and sign shows it once more. Nothing is sent until you sign, and a court you leave out stays at war."],
	["The enemy's moves", "What the other courts did when you ended the turn. First the map shows it: the armies you can see march to where they went, then the provinces that changed hands take their new colour, with a caption on the ones that are your business. Click, or press any key, to skip it; the switch Show the enemy's moves on the map, under Orders in Settings, turns it off. Then the report opens. It begins with what changed for you:the provinces you or your allies lost or gained and how (an army marched in and nobody held it, a battle, a siege), your battles, and the enemy armies now next to you. Those provinces flash on the map when you close it. Everything else the other courts did is folded underneath."],
	["Expedition", "A landing of up to 15,000 men by sea — sailing from one of your dockyards, or from any coast abroad where the corps stands — to a coastal province you cannot walk to, or across a sea crossing an enemy fleet watches. An enemy coast is always landed on, never marched onto. It is a gamble: the odds of slipping through are quoted before you confirm."],
	["Fear", "Each country's own fear of France, from 0 to 100. Every province you take — by force or at the peace table — frightens the countries: the one that lost it and its neighbours most (8), countries one step further half as much, the rest a quarter; a capital counts three times, and a country that lost or wants that province twice. Taking back your own land frightens nobody, and a province confirmed at the peace that you already held frightens nobody again. A province you hand back calms the country it goes to by as much as taking it frightened her. Fear falls by 2 every turn. Past 50, a country that borders you or lost or wants land you hold may join a coalition against you. See it on the Balance of Europe tab and the 'Who fears you' map view; the order card warns before a capture that would erase a country or push one past 50, and the peace table says what its terms would add. (The figures are the 1805 campaign's.)"],
	["Fleets", "Each court's navy is one record: ships, readiness and posture (guard or blockade). New ships join with poor readiness, so a navy is made by sea-time and years, not gold alone. Fleets decide who may cross a sea link."],
	["Fog of war", "Fog filters what you are told, never what happens: combat and movement use the true board. Your own soil and the ground next to your armies are seen in part; a province you scouted, or one you fought in, is seen in full for two turns. A battle between other crowns shows you nothing of its province (see News of a battle)."],
	["Fortify", "A marshal digs in and gains a defensive bonus that grows 2% a turn to a ceiling of 12% (8% for a bold man). Enemy bombardment can strip it away."],
	["Garrison", "Detach 3,000 men from a marshal to hold a province you control, for two actions. A court may keep at most three garrisons, the capital's included. A capital garrison replenishes itself; a detachment does not."],
	["Glory and grievance", "Victories raise a marshal's glory, and the marshal at the head of the ladder is Crowned with Glory (+1 shock, +1 defense, +1 administration). The others grow jealous, bring petitions to you, and in the end may attack without waiting for orders."],
	["Goals", "The steps of the campaign, from Ulm to the Congress of Paris. The NEXT GOAL line under THE PEACE names the next one, where it stands, its reward and the goal after it; hover it for the whole ladder, and press it to go where the goal is won (when it has such a place). A goal is met the moment its condition holds — even one you reach early — and its reward is paid at once; a goal that another makes needless (Vienna, once Austria has signed a peace) closes unpaid. A goal that needs a war shows only while that war is on: no goal tells you to start one. The line beneath it, IF JUDGED TODAY, is the Verdict of History counted as things stand — history judges the reign at the end of turn 44 (July 1807); hover it for what counts. (The ladder is the 1805 campaign's.)"],
	["Great battle", "A battle with 80,000 men or more engaged, both sides together: its name says so, and news of it reaches every court. A pitched battle — 50,000 men or more — that you order yourself opens with your order of battle and is fought in three rounds (see Order of battle); a smaller battle plays through, as ever."],
	["The Guard", "In a day of battle the Emperor's own attack is the Guard going in, for two points. As it goes in, the enemy's lead loses 10 morale. If it is thrown back, every corps of yours that fought loses 10."],
	["Intelligence levels", "What you know of a province: Full (names, exact strength, morale), Partial (names and a strength band), Stale or Last known (an old snapshot, marked with its age) and Unknown (the province is there, nothing is known of its troops)."],
	["Keeping a province", "A province with nobody in it can be walked back into by any enemy army: that is how a province you took can be lost again without a battle. Leave a corps in it, or post a garrison there (see Garrison), to hold it."],
	["The last hour", "A corps that marches to a battle rolls to arrive in time. A roll won by five points or fewer brings it up at the last hour, with three-quarters of its weight in the fighting; this holds for both sides. The muster shows each corps's chance of arriving and counts a last-hour arrival in the figures it prints."],
	["Le Moniteur (the Gazette)", "The periodical of the capital: a printed issue every few turns, with a back-issue archive you can page through. It tells the war, the courts and the army as the paper saw them."],
	["Marshal recruitment", "A court with a bench of candidates may commission a new marshal for his price in gold, one administrative action and a first corps of 5,000 men from the infantry pool. He arrives at the capital."],
	["Named army", "A name you give a group of your corps — “form the Army of Italy with Massena and Ney” — so one chip or one line orders them all again (“Army of Italy, hold”). Its chip stands beside your marshals: press it to select its corps. A marshal is in one army at most; one who falls or is taken leaves it; an army with nobody left is dissolved. It costs nothing and changes no battle."],
	["An army's task", "Give a named army a task — “Army of Italy, take Swabia”, “…, chase Mack”, “…, hold Milan”, “…, take the war goal” — and its men take different parts. Its commander is given the task to carry out by his own judgement (2 actions); every other man follows him (1 action each, and they are not counted among the marshals you may set on their own). You see ONE list first — who commands and why, each man's part, who is left out, the price — and nothing is spent until you Give. The commander is the man you named (“Massena commands the Army of Italy”, or “Army of Italy under Massena, take Swabia”), else the highest-ranked of its men who can be given a task this way. The followers move with him as each turn opens, and may join his battles next to him. “Army of Italy, hold” (no place), fortify, drill, march and fall back stay the same order for every corps; add “by exact orders” to give a task's words that way."],
	["Morale", "A corps's will to fight, changed by battle in both victory and defeat according to its casualties. A corps whose morale falls to 25 is forced to retreat."],
	["News of a battle", "A battle shows you its province in full only when you fought in it or it was fought on your own soil. A great battle between other crowns, or an ally's battle in a war you share, reaches you as news instead: the crowns, the province and how the day ended — a great battle's two commanders by name — and never a figure. Le Moniteur prints it, and a great one forces a special edition."],
	["Order of battle", "Before a pitched battle you order yourself — 50,000 men or more engaged, both sides together — the battle opens on the field with your order of battle: who commands the left, the centre and the right, and who is held back. It is filled in as your lead would have it, so one press fights. You change who stands where: a corps given a place changes with the corps that holds it, and the Guard stays held back. Each marshal fights his part as the man he is: a bold man presses whatever stands before him, a careful man holds until he has the odds, a man who goes to the letter does what the plan says — and you see it on the field: a wing that presses stands close to the enemy, one that holds stands off. You may set a plan — where the weight goes, and whether to attack or to receive and then strike — and the men you hold back follow it. The battle is fought in three rounds: it stops after the third and the sixth hour (unless an army gives way first), and at each stop you may spend the battle's points (two, or three under a commander of high command): send the reserve to any part of your line, send in the Guard (two points; the enemy's commander loses heart), mass the guns, loose the horse, tell a part of your line to hold or to give ground — a point each. To go on, to break off the attack or to leave the rest to your marshal costs nothing. While you command, the Guard goes in at your word alone, and the men you hold back wait for your word or your plan; a battle you leave to your marshal is his, and he may send in the Guard himself. The enemy's commander spends his points by the same rules, as the man he is. Nothing has happened until you press Fight: the order can be called off free (not one you pressed through a marshal's objection). A battle a marshal starts without your order, one at the end of a march and an enemy's attack are commanded by the marshal on the field."],
	["Orders to several corps", "Any order to more than one marshal — “everyone, fortify”, “Ney, Lannes and Murat, march to Swabia”, a named army, or corps you Ctrl-click and send — first shows ONE list: each man's order, its price, whether he may object, who will not go and why, and the total against the actions you have. Untick a man to leave him out; Give sends the ticked orders as one, and Take back undoes them all. An attack stays one battle: the first man leads and the rest are called to it."],
	["Objection", "A marshal weighs each order against his nature, his trust in you and the situation, and may object. You may trust his counsel, insist, or take a compromise. Trusting raises his trust; insisting lowers it, and a man at low trust objects more."],
	["Peace terms (the settlement table)", "How a war ends. Terms are drawn up with guided suggestions, not typed, and each court's willingness to accept reads the war score and its relations to you — the number beside its name; it signs at 50. Each province you ask costs that court the figure beside it (her capital more), and the sixth costs as much as the first; Talleyrand offers only the land a court would still give, and says how many more provinces she would give. No country gives up every province it holds at one peace: taking a whole country takes more than one war. A high war score with the enemy's capital in hand allows dictated terms."],
	["Personality", "Each marshal is Bold, Careful or To the letter, and his nature colours his combat, his objections and his defiance. A marshal who goes to the letter follows his orders exactly and never defies."],
	["Pursuit", "When a beaten enemy is driven from the field, a commander with a gift for pursuit rides him down for more casualties: Murat's cavalry takes 5,000. The lead pursues if the gift is his own; if it is not, the best among the corps that fought beside him does. One pursuit is made, never two, and a master of the rearguard such as Kutuzov halves it."],
	["Questions of Europe", "A Question is a named set of disputed provinces with the courts that claim them seated at it: the German, Italian, Eastern and Polish questions. A Congress, once summoned, may rule on one."],
	["Redemption", "When a marshal's trust falls to 20 or lower he asks you for an audience. One answer gives him a task to prove himself: his own proposal, carried out by himself for three turns (longer while he keeps winning) — he takes no orders until it ends, and his trust comes back by what he does. Another sets him to administrative duty, which freezes his corps and gives you one more military action for the day; recalling him costs an administrative action and brings the question back if his trust is still low."],
	["Relations", "A number between two courts, separate from the treaty between them: hostility within a state of peace is expressed by relations, not by another state. Relations decide what a court will accept."],
	["Separate peace", "A peace with one court while its partners fight on: in the Cabinet, Offer peace to that court alone; at the peace table, leave the others out. Your other wars go on."],
	["Square formation", "Infantry form square as a defence against cavalry, for one action. Breaking square afterward is free."],
	["Stability", "How settled a province is, from 0 to 100. Hostile (25 or less) yields no income, Unrest (to 50) a quarter, Settling (to 75) three quarters, and Stable the whole. Conquered soil costs upkeep to hold until it settles, and gives recruits only once it is Settling. A province you took by force does not settle while it is Hostile and none of your troops stand in it; after 4 such turns it rises and goes back to its old country (a country you erased rises again there). The province window counts the turns down — leave a corps or a garrison to hold it."],
	["Supply", "Each province feeds only so many men. Your own soil feeds an army half again as well, and so does the soil of an ally, a defensive ally or a vassal. Past the limit, attrition begins."],
	["Take back", "A slipped order can be taken back: press Take back on the map's controls, press Ctrl+Z, or type undo. The board is put back as it stood and the actions are yours again. It works until the order shows you something new, starts a fight, raises a question or the turn ends — after that it stands. Several orders can be taken back one after another."],
	["Taking a province", "A corps takes an enemy province by walking in only when nothing holds it: no enemy corps, no garrison that fights, no fortification. On the enemy's home soil the corps must also have at least 5,000 men, and a corps still rallying from a rout takes nothing. Before you send him, the tag by the cursor says what will happen: takes the province, or enters only and why. A corps already standing there has a Take button on his card: it storms a garrison, or lays siege to a fortified province, which falls when the turn ends if he still stands there."],
	["Threat", "Europe's alarm at France, one figure for all Europe: the clock that gathers a coalition. Winning a battle adds to it, a decisive victory more, a captured province 2, a captured capital 15, and declaring war 20; it fades a little every turn. Who would join the coalition is each country's own fear (see Fear)."],
	["Tribute", "The share of a vassal's income that comes to its lord: all of it from a Puppet, three quarters from a Satellite, half from an Autonomous vassal."],
	["Trust", "A marshal's confidence in you. High trust makes him object less and obey when you insist (at 80 or more, always); low trust does the reverse. At 20 or less a redemption audience is demanded."],
	["Vassal (client)", "A court bound to a lord. The lord takes tribute, and the vassal joins the lord's wars. Its loyalty rises and falls each turn; investing (1 DP and 200 gold) adds 10, and at zero the vassal rebels and goes to war with its lord."],
	["Vindication", "A marshal's track record: when events prove him right to have objected, he is bolder next time (up to 1.15 times), and proved wrong he is more timid (0.85 times)."],
	["War exhaustion", "A court's weariness with war, rising each turn at war and falling at peace; the loser of a battle takes more. It slows manpower, and a worn coalition member grows readier to negotiate."],
	["War goal", "What a war aims at — a place to take, or an enemy army to beat — named by you and free: “the war goal is Vienna”, or “Make this the war goal” on a province of a court you are fighting. The desk names it, the map rings it in gold, and the desk offers the march on it as one list. “Ney, take the war goal” (or “Army of Italy, take the war goal”) gives him the goal as his task; name a new goal later and the men serving it are turned to it — a list first, 1 action each (a man you leave out keeps his old target). It is not the war's purpose (the terms you would fight for at the peace table)."],
	["War score", "A running measure of a war from -100 to +100: battles won, provinces held and capitals taken raise it. The higher you stand, the more the peace table will bear — each province asked costs the court a part of it; at 70 with the enemy's capital in hand even harsh terms can be dictated."],
	["What told", "Under the headline of a battle your marshal led, the table names the one thing that weighed most for the side that did better, by a fixed rule: numbers, when the men committed stood 5 to 4 or better; else the largest named advantage of 10 points or more in the battle's own report (the ground, works, a dug-in line, the guns); else the dice, when the throw stood 3 or more from seven; else it was an even fight. Each clash of a day of battle says it in its own line, and the clash that decides a day is named. The dice on the table are the attacker's throw: the table names him."],
	["White peace", "A peace with no terms: nobody pays and nothing is demanded. Who keeps which occupied province is listed on the peace table, under THIS DEAL, before you sign."],
]


# The order grammar and the verbs, for the ORDERS tab. [verb, example, what it does].
const ORDER_GRAMMAR: String = "An order names the marshal first, then the verb, then what it concerns: <Marshal>, <verb> <target>. The staff reads plain speech, but this form is always understood."

const ORDERS: Array = [
	["Attack", "Ney, attack Mack", "Marches on the named enemy and gives battle."],
	["Move", "Ney, move to Flanders", "To a province within his reach: one action, and he arrives now. On the map, select him and click the province."],
	["March", "Ney, march to Vienna", "For a province further off: a standing order, the marshal walks the whole road over several turns. It costs two actions (the arrow shows on the map)."],
	["Pursue", "Ney, pursue Mack", "A standing order to chase an enemy marshal wherever he goes."],
	["Support", "Davout, support Ney", "A standing order to march to an ally's side. It costs one action."],
	["Hold", "Ney, hold position", "A standing order to stay put."],
	["Cancel", "cancel", "Halts a standing order. It costs one action."],
	["Several", "Ney, Lannes and Murat, march to Swabia", "The same order to each man named (or “everyone, fortify”). A list shows each man's order and price first; Give sends it as one order."],
	["Army", "Army of Italy, hold", "The same order to every corps of a named army (see “form the Army of …”)."],
	["Scout", "Ney, scout Swabia", "Lights up a province for two turns."],
	["Defend", "Soult, defend", "Takes a defensive stance where he stands."],
	["Wait", "Ney, wait", "Does nothing, for free."],
	["Retreat", "Ney, retreat", "Falls back; a free order."],
	["Drill", "Ney, drill the troops", "Trains for a bonus on the next attack."],
	["Fortify", "Ney, dig in", "Digs in for a defensive bonus. “Unfortify” (“abandon fortifications”) takes it down."],
	["Stance", "Ney, go aggressive", "Changes the corps's stance."],
	["Form square", "Ney, form square", "Infantry against cavalry. “Break square” returns to line, free."],
	["Charge", "Murat, glorious charge!", "A cavalry charge. “Restrain Murat” holds a reckless cavalry commander back."],
	["Garrison", "garrison Paris", "Leaves 3,000 men to hold the province."],
	["Recruit", "recruit infantry at Paris", "Raises troops; an administrative action."],
	["Build", "build market in Paris", "Raises a building; an administrative action."],
	["Repair", "repair the fort", "Mends war damage or a damaged building; an administrative action."],
]

# Row IC, Session 2 (IC-8): a TASK is typed — an order with a time limit, a
# condition or an if-then. [what to say, what it becomes]. Every sentence is
# one of the word table's examples (`task_words.gd` EXAMPLES), which the suite
# runs through the real parser — so the page teaches nothing the game refuses.
const TASKS: Array = [
	["Davout, hold Lorraine for three turns.", "A hold with a time limit."],
	["Davout, hold Lorraine until Ney arrives.", "A hold that ends when a friend arrives."],
	["Murat, chase Mack until he is destroyed.", "A pursuit that ends with its quarry."],
	["Soult, follow Ney.", "He goes where Ney goes, and to his guns."],
	["Ney, march to Lorraine, then dig in.", "A march, and what he does on arrival (to dig in is to fortify)."],
	["Soult, hold Lorraine. If attacked, dig in. If outnumbered, fall back to Champagne.",
		"An exact order: he does each line once, by himself, when it comes true. Three lines for a marshal who follows orders to the letter; one for anyone else, on a hold."],
]

# Commands with no marshal. [command, what it does].
const BARE: Array = [
	["status", "Berthier's report of the war (“how is the war going”). Free."],
	["end turn", "Ends the day. The End Turn button (E) does the same."],
	["economy", "The treasury: income, upkeep and the breakdown (“show me the treasury”). Free."],
	["help", "The list of commands (“commands”). Free."],
	["what can I do", "Berthier names the orders the board takes today. Free."],
	["form the Army of Italy with Ney and Lannes", "Names a group of corps; its chip appears beside your marshals. “add Murat to …”, “remove Ney from …”, “disband the Army of Italy”. Free."],
	["the war goal is Vienna", "Names what a war aims at (“make Mack the war goal”; “clear the war goal”). Free."],
	["Army of Italy, take Swabia", "A task for a named army: its commander carries it out by his own judgement and the others follow him — one list first, nothing spent until you Give. Also “…, chase Mack”, “…, hold Milan”, “…, take the war goal”."],
	["Ney, take the war goal", "Gives him the war's goal as his task (2 actions); he is turned when you name a new goal."],
]

# Questions to Berthier: free, they cost no action. [question, what it answers].
const QUESTIONS: Array = [
	["what if Ney attacks Mack", "A free preview: who would march with him, before you commit."],
	["where is Kutuzov", "Where a marshal stands, as far as you can know."],
	["who am I fighting", "The wars you are in."],
	["is Paris safe", "How secure a province is."],
	["what happened last turn", "The last day's events."],
	["who holds Swabia", "Who controls a province."],
	["what is Davout doing", "A marshal's standing order and state."],
	["how many action points do I have", "Today's orders and administrative actions that remain."],
]

# The fixed keys (the remappable ones are listed from Keys.actions()). [keys, what they do].
const FIXED_KEYS: Array = [
	["Esc", "Closes the topmost screen or window; with nothing open it opens the menu, and closes it again. In the command line it first clears the suggestions, then a selected corps."],
	["Enter", "Sends the order you typed, or confirms."],
	["Alt + key", "The screen and map keys work while you type if you hold Alt: Alt+L, T, G, D, R (or B), N, E, ` (the command window), M, Home, + and -, and the idle-corps key."],
	["Tab, Shift+Tab, Down", "In the command line: Tab takes the highlighted suggestion (it never sends), Tab again walks the list, Shift+Tab walks back, and Down walks forward."],
	["Up, Down", "In the command line: your earlier orders, back and forward."],
	["Arrow keys", "Pan the map (when you are not typing)."],
	["+ and -", "Zoom the map; the keypad keys work too."],
	["1 to 8", "A ledger's tabs, when a ledger is open (Alt+1 to 8 while you type). Pinned beside the map, a ledger's tabs turn on Alt+1 to 8 only — the number keys stay with your marshal's card."],
	["Ctrl+= , Ctrl+- , Ctrl+0", "Interface Scale: larger, smaller, and back to this screen's own size."],
	["?", "Opens this book, as does its key above."],
	["Double-click a province", "Centres the map on it."],
	["Mouse wheel", "Zooms the map at the cursor."],
	["Middle button drag", "Pans the map."],
	["Right click", "With a corps selected, his order, as a left click gives it: a province sends him, an enemy is attacked, another of your corps is supported. With none selected, it selects the corps under it, or dismisses a card or panel opened from the map."],
	["Click a corps, then a province", "He is sent at once: the tag by the cursor has already said the price, when he arrives and what will happen there. A card asks first only where it matters: a province he would enter without taking, or a road that meets an enemy. Settings, Orders, Ask before every order brings the card back for every order."],
	["Click a stack's label", "Where several corps stand together the label reads a name and how many more: click it for a list, and pick the corps you mean."],
	["Click a corps, then an enemy", "A card shows the attack before it goes."],
	["Click another of your corps", "Selects him instead (support him with a right click or a drag)."],
	["The row under a corps's seven orders", "The simple orders with no number: Stand here (one action, this turn), Stay put (free), Posture (attacking, steady or defending, and the square) and Give him a task, which writes a ready sentence on the command line."],
	["1 to 7, with a corps selected", "His card's orders on an empty line: Hold, Fortify (or Unfortify), Drill, Scout, Fall back, Garrison, Cancel order — even with a ledger or the Generals screen pinned beside the map. A locked one only sounds; its reason is the button's hover."],
	["Drag a corps", "The same as a click: drop it on a province, an enemy, or another of your corps to support him."],
	["Ctrl-click several corps", "Then a province: they march together on one card."],
	["Click a standing order's arrow", "Cancel or change that order."],
]
