extends CanvasLayer

# =============================================================================
# INK & IRON — THE SCHOOL OF WAR (POSITION 7 tutorial overlay)
# =============================================================================
# Berthier's tutor card for the Danube Lesson (tutorial_1805.json). A
# NON-MODAL CanvasLayer at 90: above the layer-50 screens and the TopBar (75)
# so the card survives the ledger opening, UNDER the 101+ modal band so an
# objection popup draws over it. Registered modal=false — a modal
# registration would block ESC/pause, hide the war HUD and block hotkeys.
#
# OBSERVE-ONLY DISCIPLINE (the NA-6b lesson): main.gd hands every backend
# response to observe() from the stash-first block of _on_command_result and
# from _on_interrupt_response. This overlay never routes, never blocks, and
# NEVER sends a command — the suggest chip FILLS the command line via the
# suggest_command signal (muscle memory for a typed-command game; main.gd
# owns the LineEdit). It must never become a _post_hud_response_routes entry
# (the documented end-turn-tail soft-lock, main.gd).
#
# ARMING: on_world_swap() reads game_state.scenario_name and binds the card
# to the LESSON of that name in `LESSONS` (S14d part 2, TABLE_LESSON_SPEC
# §4.4 — the Danube "tutorial", the Table "tutorial_table"), unless that
# lesson's per-machine latch is set (UiSettings.get_tutorial_done(lesson)).
# The current step is DERIVED from game_state.turn (turn_gate), never stored:
# a mid-lesson reload resumes at the turn's first step. Every cross-response
# latch is cleared on arming (`_reset_lesson_state`, S14D-X20), so a second
# lesson in the same scene starts clean. Completion/skip latches per-machine
# via UiSettings.set_tutorial_done(done, lesson).
#
# UNBREAKABLE (Sept 23, 2026): every card but the last carries a Skip chip;
# a refusal of the card's OWN suggested order releases the step at once
# (main.gd notes what was sent via note_sent(); the card reads the
# refusal); the Cabinet card's chip opens the real wizard (open_cabinet).
# The turn-gate catch-up below stays as the floor under all of it.
#
# ADVANCE RULE: at most ONE step per observed response; a step whose event
# passed unseen (the player ran ahead) is released by the turn-gate catch-up
# so the school can never stall. A step the WAR refuses (Aug 8 live report:
# Austria's reserve massed in Bohemia while IX demanded its capture) releases
# the same way — and once overdue the card SAYS so, re-rendering on turn
# change (TUT-F4c). Choice popups DEFER past enemy_phase responses (backend
# main.py) — no predicate requires a popup key and enemy_phase in the same
# response.
#
# No timers of any kind (pulses are tweens); the SceneTreeTimer ban that is
# test-pinned for menu code is kept absolute here.
# =============================================================================

signal suggest_command(cmd: String)
# Sept 23, 2026: the Cabinet chip — the card asks main.gd to open the REAL
# diplomacy wizard on a court (typed diplomatic verbs are redirected to
# that door by ruling G1, so a suggest chip would teach a dead route).
signal open_cabinet(nation: String)
# SR-5r RF-4c: the laws card's door — asks main.gd to open the Strategic
# Ledger on the named book (THE LAWS = 7). Sends nothing.
signal open_ledger(tab: int)
# S14d part 2 (TABLE_LESSON_SPEC §4.2, card II): the Table lesson's door —
# main.gd opens the REAL settlement table on the war the card names
# (`_on_war_settlement_clicked`). The card still sends nothing.
signal open_settlement(war_id: String, nation: String)

const CHIP_TEXT_HEX := "e8d4a8"
const CHIP_BG_HEX := Utils.COLOR_CHIP_BG   # FUN6-7: the order chip's one fill
# Session UI-2 (H): the card's one primary act (the lesson's door / quill) is a
# gilt chip — dark ink on gold; Skip is the quiet one (dim ink on the dim ground).
const PRIMARY_CHIP_TEXT_HEX := "1b1409"
const PROGRESS_METER_WIDTH := 180
# a paragraph holds at most this many characters before the next sentence
# starts a new one (the sentences are the card's own; only the breaks are new)
const PARAGRAPH_SOFT_LIMIT := 80
# Session UI-6 (F04): FOLDED, the lesson reads as a lead line and a short list
# (one sentence a bullet, the words and their order the lesson's own); a sentence
# that opens with one of these verbs carries it in bold. On the page keeps the
# paragraphs above. The banner is a wide scene (never a face), kept short.
const BODY_INK_HEX := "d8d4c8"
const BANNER_MAX_HEIGHT := 84.0
const KEY_VERBS := ["Order", "Send", "Press", "Type", "Ask", "Answer", "Spend", "Read", "Bombard",
	"Attack", "March", "Say", "Click", "Choose", "Confirm", "Hold", "Stand", "Raise", "Hire",
	"Scout", "Fortify", "Enact", "Open", "Restore", "Occupy", "Strike", "Compromise", "Yield"]
const BANNER_PICTURE := {"tutorial": "ulm", "tutorial_table": "treaty"}

# UXR-1 (October 9, 2026): the card is sized to the SCREEN, not to a 24-inch
# monitor. Its width is a fraction of the logical viewport between a floor
# (the authored 396) and a ceiling, so the auto-derived Interface Scale
# reaches it; its body is bounded by the viewport's height and SCROLLS past
# that (UXR-X3: at Interface Scale 3.0 on a 1440-px panel the logical
# viewport is 480 px tall and card XIX's 1,400 characters ran off it).
# UXR3-46 (Pre-Deploy S12 part 2): the card opens at 40 % of the HUD band's
# width, never under 520 px — at 22 % inside [396, 560] it was a sliver in
# the corner of the user's 5120-wide frame, and the lesson the surface is for
# lost the eye to the map. Its body reads at BodyLarge (the scene).
const CARD_WIDTH_FRACTION := 0.40
const CARD_MIN_WIDTH := 520.0
const CARD_MARGIN := 8.0
const CARD_TOP := 44.0
# UXR-2: the authored minimized-card button (212 x 30), placed with the card.
const RESTORE_BUTTON_SIZE := Vector2(212.0, 30.0)

# UXR-2: the notice rail (main.gd wires the top bar's RailPanel here). The card
# keeps clear of it; a setter, because the rail moves and shows/hides without
# a viewport resize (the region panel's avoid_control pattern).
var avoid_rail: Control = null:
	set(value):
		if avoid_rail != null and is_instance_valid(avoid_rail):
			if avoid_rail.item_rect_changed.is_connected(_on_rail_changed):
				avoid_rail.item_rect_changed.disconnect(_on_rail_changed)
			if avoid_rail.visibility_changed.is_connected(_on_rail_changed):
				avoid_rail.visibility_changed.disconnect(_on_rail_changed)
		avoid_rail = value
		if avoid_rail != null:
			avoid_rail.item_rect_changed.connect(_on_rail_changed)
			avoid_rail.visibility_changed.connect(_on_rail_changed)


func _on_rail_changed() -> void:
	if is_instance_valid(_card):
		_fit_card_width()
		_fit_card_height.call_deferred()
const BODY_MIN_HEIGHT := 96.0

# ── the Danube Lesson step table ────────────────────────────────────────────
# {id, turn_gate, title, body, suggest, suggest_action, advance}
# `suggest` is the EXACT string the chip fills into the command line; a
# backend test (test_tutorial_position7.py::test_every_suggest_mock_parses)
# regex-extracts every (suggest, suggest_action) pair and mock-parses it
# against the tutorial world — edit both fields together. suggest "" = no
# chip (e.g. pending-question tokens like insist/plunder never reach the
# parser, so they are named in the body, never chipped).
const STEPS := [
	{
		"id": "survey",
		"turn_gate": 1,
		"title": "I. The Situation",
		"body": "Sire — Austria has pushed two corps over the Iller while her main army musters at Vienna. Before orders, knowledge. Every command is TYPED into the line below: [color=#e8d4a8]Tab[/color] completes a half-typed order, and clicking any province on the map offers its orders as chips. Lost for words? Type [color=#e8d4a8]what can I do[/color], [color=#e8d4a8]status[/color] or [color=#e8d4a8]help[/color]; [color=#e8d4a8]Esc[/color] is the pause menu. Ask the treasury for its books first — it costs no action.",
		"suggest": "economy",
		"suggest_action": "economy",
		"advance": "_pred_any_success",
	},
	{
		"id": "first_move",
		"turn_gate": 1,
		"title": "II. The Army Marches",
		"body": "You hold 4 command actions and 2 administrative actions each turn — the counters stand above. A march costs one command action. Send Senarmont's guns forward through allied Bavaria — an ALLIANCE opens the road. Two orders may share a line: 'march to Munich then attack' engages whoever holds the ground on arrival, and any other second order is handed back to your line for your seal. A hold may carry its relief — 'hold Munich until Ney arrives'.",
		"suggest": "Senarmont, move to Munich",
		"suggest_action": "move",
		"advance": "_pred_senarmont_in_munich",
	},
	{
		"id": "first_end_turn",
		"turn_gate": 1,
		"title": "III. The Day Closes",
		"body": "Spend what actions you please, Sire — then close the day. The enemy moves when you have finished, and my morning dispatch reports what changed overnight. Whatever needs your answer afterwards — a letter, a grievance, a reward owed — waits on the notice rail at the top of the screen.",
		"suggest": "end turn",
		"suggest_action": "end_turn",
		"advance": "_pred_turn_advanced",
	},
	{
		"id": "objection",
		"turn_gate": 2,
		"title": "IV. The Marshal's Temper",
		"body": "Your marshals are men, not pieces — and a man may PUSH BACK against an order that offends his character: the Bold marshal hates to sit still, the Careful one hates long odds, the one who goes to the letter does exactly as told and never argues. Order Ney — who smells the enemy across the border — onto the DEFENSIVE, and hear what the bravest of the brave thinks of that.",
		"suggest": "Ney, defend",
		"suggest_action": "defend",
		"advance": "_pred_objection_pending",
	},
	{
		"id": "objection_answer",
		"turn_gate": 2,
		"title": "V. Trust, Insist, Compromise",
		# FA-N78: the card named three typed tokens for a modal that DISABLES
		# the command line, so the player was told to type words they could
		# not type. The buttons are built at runtime and carry the marshal's
		# name and the trust figures, so only the stable leading words are
		# named here.
		"body": "He objects — as he should. Answer on the card before you: [color=#e8d4a8]Trust[/color] to let him have his way, [color=#e8d4a8]Proceed as Ordered[/color] to be obeyed at a price in trust, or [color=#e8d4a8]Compromise[/color] to meet him halfway. TRUST is the currency of command — his card ([color=#e8d4a8]G[/color], or Alt+G while you type) shows the figure. Yield to him and it rises; overrule him and it falls. A marshal whose trust runs low may DEFY you — refuse an order, or act by his own judgement — and at the bottom he asks for a hearing you must answer. I advise PROCEED AS ORDERED, Sire — the lesson is that command costs something.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_objection_resolved",
	},
	{
		"id": "bombardment",
		# PC15-9: gate 3 -> 2. Jellacic's hold on Tyrol is only guaranteed
		# until Austria reacts to Kienmayer's fate (ambient combat RNG), so
		# the beat opens the FIRST turn the guns can legally fire (marched
		# T1, laid overnight) — two guaranteed turns instead of one.
		"turn_gate": 2,
		"title": "VI. The Guns Speak",
		"body": "Senarmont's batteries at Munich range the Tyrol passes, where Jellacic digs in. Artillery fires one province distant — but never on the day it marched; the guns must be laid. Bombard him while he still holds the pass; Austria rotates her corps within days. Should he slip away first, any enemy corps one province out serves the lesson — or end the turn and the school will move on.",
		"suggest": "Senarmont, bombard Jellacic",
		"suggest_action": "attack",
		"advance": "_pred_bombardment",
	},
	{
		"id": "cabinet",
		"turn_gate": 3,
		"title": "VII. The Cabinet",
		# Sept 23, 2026: the diplomacy lesson. Typed diplomatic verbs are
		# REDIRECTED to the Cabinet by ruling G1 (main.gd
		# _redirect_diplomatic_command), so a suggest chip would teach a
		# dead route — the card's chip OPENS the real wizard on Austria
		# instead (`open`), and the step completes when the mission the
		# wizard confirms is live on the base response.
		"body": "War is also made at the table. Press [color=#e8d4a8]F1[/color] — the Cabinet — or click below: choose Austria and send Talleyrand to GATHER INTELLIGENCE. For five turns her armies stand revealed to you, at one diplomatic point a turn (you hold 5; they return each turn). Confirm on the card that follows. From the same door you propose peace, alliances and open borders, hire a court's neutrality, or read every court's DESIGN — the why behind their armies; the Diplomatic Ledger ([color=#e8d4a8]D[/color], or Alt+D while you type) keeps the whole of Europe. Letters from other courts arrive in the mailbox at the top, and each one names its terms.",
		"suggest": "",
		"suggest_action": "",
		"open": "cabinet:Austria",
		"open_label": "Open the Cabinet on Austria ▸",
		"advance": "_pred_mission_started",
	},
	{
		"id": "first_battle",
		"turn_gate": 4,
		"title": "VIII. First Blood",
		"body": "Now the sword. Kienmayer's screen still stands across the Rhine on allied Bavarian soil — Ney carries three times their number. Attack, and read the battle report that follows: terrain, casualties, and the temper of the men. Then occupy Swabia ([color=#e8d4a8]Ney, move to Swabia[/color]); if the move is refused, his corps still stands — beaten men must be broken, so strike again before you walk in.",
		"suggest": "Ney, attack Kienmayer",
		"suggest_action": "attack",
		"advance": "_pred_battle_happened",
		# FA-42: the promised "trust branch pivot". Under `trust` Ney attacks
		# on turn 2 and the screen is gone by the time this card is due —
		# measured over 40 trials at a held seed: at large 21, a prisoner 18,
		# absent from the roster 1 — yet the card said "still stands" 12/12
		# and offered a chip the executor refuses.
		#
		# THREE RULES, each one measured:
		#   * The arms live in a nested `alt` dict, AFTER this step's own
		#     "suggest" and carrying no "id:" key. The `alt` re-uses the
		#     "suggest"/"suggest_action" names so T-B1 pins the branch chips
		#     for free; a new key name ships them unpinned, and an "id:"
		#     inside would mint a phantom step for the census in
		#     test_fa_slice8.
		#   * The top-level chip STAYS. A pin asserts that literal string is
		#     in this file, and it is the right pin: the branch is a
		#     variation, not a replacement.
		#   * A second gate-4 STEPS entry is NOT an option — STEPS.size() is
		#     rendered in the badge and _derive_step_for_turn resumes at the
		#     first step of the highest gate, so a mid-lesson reload would
		#     land on the wrong branch.
		"alt": {
			"running": {
				"body": "Now the sword — and Ney has already drawn it. Kienmayer's screen is broken and what is left of it is running; my scouts have not pinned it down. Order the pursuit if you please — if he is beyond our reach the refusal will say so, and it costs you nothing. Then read the battle report he sent up: terrain, casualties, and the temper of the men.",
				"suggest": "Ney, attack Kienmayer",
				"suggest_action": "attack",
			},
			"lost": {
				"body": "Now the sword — and Ney has already drawn it. Kienmayer's screen is broken; where the remnant went my scouts cannot say, and I will not send Ney chasing a rumour. Read the battle report he sent up — terrain, casualties, and the temper of the men — and the school will move on.",
				"suggest": "",
				"suggest_action": "",
			},
			"taken": {
				"body": "Now the sword — and you have already drawn it, Sire. Kienmayer is our prisoner; there is no screen left to break. Read the battle report your marshals sent up — terrain, casualties, and the temper of the men — and hold him for the peace table.",
				"suggest": "",
				"suggest_action": "",
			},
		},
	},
	{
		"id": "marshalate",
		"turn_gate": 5,
		"title": "IX. The Marshalate",
		# Sept 23, 2026: the relationships lesson. A turn-gated card (the
		# kind that releases itself), so it can never wedge: it reads no
		# event, and the muster line it describes may or may not have shown.
		# Gate 5, not 4: FA-42's rule (test_fa_slice14c) — a second gate-4
		# entry would land a mid-lesson reload on the wrong branch of VIII.
		# It shows from the moment VIII completes (as "waiting") and
		# releases itself on turn 5's first response.
		"body": "Read the MUSTER before every battle: it names who WILL JOIN, who WILL NOT, and why — ask [color=#e8d4a8]what if Ney attacks Mack[/color] and Berthier reads it for nothing, before you commit. Your marshals are men with histories — press [color=#e8d4a8]G[/color] (Alt+G while you type): each card shows his TRUST in you, his GLORY, his skills, and whom he loves and hates. Ney and Soult are at odds; two marshals at odds bring half their weight to a shared battle, and friends fight better side by side. Glory is a ladder — in the great campaign a man who watches a rival crowned grows ENVIOUS: he petitions you, demands an estate, and may even attack without waiting for orders. Here the school keeps the peace; envy sleeps in this lesson. Victories also raise a marshal's EXPECTATION of reward — the [color=#e8d4a8]Reward[/color] chip on his card pays it (an estate or a rente) before his loyalty erodes.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_turn_gte_5",
	},
	{
		"id": "strategic_order",
		"turn_gate": 5,
		"title": "X. Standing Orders",
		"body": "For distant objectives, give a STANDING order — it costs 2 command actions and executes itself each morning until done. March Davout for Franconia, two provinces east; watch the later legs move without you at dawn (he routes around enemies by himself). Every standing order stands on the map as an ARROW along the road still to march, its clock on the badge — click the arrow to cancel the order or change it. The Strategic Ledger's Orders book ([color=#e8d4a8]T[/color], or Alt+T while you type) lists them all. And [color=#e8d4a8].[/color] finds your next marshal with nothing to do ([color=#e8d4a8]Alt+.[/color] while you type).",
		"suggest": "Davout, march to Franconia",
		"suggest_action": "move",
		"advance": "_pred_davout_marching",
	},
	{
		"id": "capture",
		"turn_gate": 6,
		"title": "XI. Conquest",
		"body": "Bohemia is Austrian soil, one march past Franconia. When Davout reaches the border, march in and it is yours ([color=#e8d4a8]Davout, move to Bohemia[/color]); if an Austrian corps holds it, the refusal names him — attack that name, and the battle that breaks the last of them hands you the province. Should Austria mass there in strength, any Austrian province serves the lesson — the battered Tyrol will do — or fight your own war and the school will catch up. Capitals are not taken by walking: Munich's fortress holds 10,000, Vienna's 25,000.",
		"suggest": "Davout, move to Bohemia",
		"suggest_action": "move",
		"advance": "_pred_capture_pending",
	},
	{
		"id": "capture_answer",
		"turn_gate": 6,
		"title": "XII. The Conqueror's Choice",
		# FA-N78: same lie as card V — the capture modal disables the command
		# line. The button WORDS are right (they are built at runtime as
		# "PLUNDER (…)" / "SECURE (…)"); only "Type" was false.
		"body": "The province is yours, Sire — now choose its fate on the card before you: [color=#e8d4a8]PLUNDER[/color] for gold now and a hostile countryside after, or [color=#e8d4a8]SECURE[/color] for order and income that lasts. On an allied front, I counsel SECURE. Conquered soil costs upkeep to hold until it settles — the treasury's Occupation line — and every conquest raises Europe's alarm against you.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_capture_resolved",
	},
	{
		"id": "recruit_build",
		"turn_gate": 7,
		"title": "XIII. The Depots",
		"body": "War eats men and gold. Your 2 ADMINISTRATIVE actions recruit and build: raise infantry for Soult at Paris — the price is war-inflated, the capital discounts it, and clicking Paris on the map offers the same levy as a priced chip — then spend the second on [color=#e8d4a8]build watchtower in Lorraine[/color] to watch the frontier.",
		"suggest": "Soult, recruit troops",
		"suggest_action": "recruit",
		"advance": "_pred_recruited",
	},
	{
		"id": "free_scout",
		"turn_gate": 8,
		"title": "XIV. The Fog",
		"body": "You see only what your armies and towers see. Austria's main body is stirring — scout toward Bohemia and find it before it finds you. From here the school only advises, Sire; the war is yours.",
		"suggest": "Davout, scout Bohemia",
		"suggest_action": "scout",
		"advance": "_pred_turn_gte_9",
	},
	{
		"id": "free_stand",
		"turn_gate": 9,
		"title": "XV. The Counter-Blow",
		"body": "Charles and Schwarzenberg have been on you since the second morning — fifty thousand of them, and they will keep coming. Mountains favor the defender; so do earthworks ([color=#e8d4a8]Ney, fortify[/color]) and a garrison detachment. Stand where the ground is strong and let them bleed on it — but not too many men on poor ground: a province feeds only so many, and a corps that outstays its supply starves (the region panel names the limit).",
		"suggest": "Ney, fortify",
		"suggest_action": "fortify",
		"advance": "_pred_turn_gte_10",
	},
	{
		"id": "naval",
		"turn_gate": 10,
		"title": "XVI. The Wooden Wall",
		# Sept 23, 2026: the naval concept. The lesson authors no navies (the
		# scenario's own comment: naval dormant — an Admiralty bill would
		# bankrupt a 900-gold treasury), so this card TEACHES the great
		# campaign's rule and points at the book that shows it.
		"body": "There is no fleet in this lesson — the Danube is a river war — but the great campaign is fought against a sea power. Britain's Royal Navy holds the Channel: NO army crosses water she commands, and the map draws such a crossing CLOSED in crimson (an open one is a dashed route). The ledger's seventh book, THE ADMIRALTY ([color=#e8d4a8]T[/color], then 7; Alt+T, then Alt+7 while you type), shows your fleets and their readiness, the yards that lay keels (its [color=#e8d4a8]Lay down ships[/color] button), and every crossing's verdict. A BLOCKADE taxes your trade every turn — the treasury's Blockade line — and the Continental System is the answer to it. A small corps may still sail as an EXPEDITION where the odds allow, and the Grand Diversion draws the Royal Navy off for a season. Britain lands where an army will receive her: watch Normandy and Lisbon.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_turn_gte_11",
	},
	{
		"id": "congress",
		"turn_gate": 11,
		"title": "XVII. The Congress of Paris",
		# SR-1 reserve (September 26, 2026): the reign's ending, taught in the
		# tutor's voice — the lesson authors no Congress (its rules are not in
		# this scenario), so this card TEACHES the great campaign's road and
		# names the surfaces that count it (SR-1c's roads).
		"body": "The great campaign does not end when the last army breaks, Sire — it ends when EUROPE SIGNS. Hold forty-five provinces by TITLE — your own soil, what a treaty cedes or leaves in your hands (a signed peace titles what you keep of the loser's), a client's loyal homeland, or a conquest held twelve quiet turns — and you may summon the CONGRESS OF PARIS from the Cabinet ([color=#e8d4a8]F1[/color]). Every great power answers at a public table with its reason and its price; it sits eight turns; refusal has teeth, and every titled province, Paris and your own person must be held. The Diplomatic Ledger's CONGRESS tab ([color=#e8d4a8]D[/color], then 7; Alt+D, then Alt+7 while you type) counts the provinces and names each held one's road to title; the war room prices the roads it counsels. Full recognition is THE IMPERIAL PEACE — the reign's verdict.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_turn_gte_12",
	},
	{
		"id": "laws",
		"turn_gate": 12,
		"title": "XVIII. The Laws of State",
		# SR-5r RF-4c (REFORMS_SPEC §8a): the laws of state — the lesson
		# authors France's own five, the 1805 deck verbatim. A door (opens the
		# ledger's eighth book) and a quill (the Staff); the Council of State
		# asks the terms before anything is spent.
		"body": "The treasury buys more than muskets, Sire: it buys LAWS — acts of state, paid once and then every turn. The ledger's eighth book, [color=#e8d4a8]THE LAWS[/color] ([color=#e8d4a8]T[/color], then 8; Alt+T, then Alt+8 while you type), lists ours: what each does in numbers, its price, its upkeep, and whether we may enact it now. The Grand Quartier Général is the one road to a FIFTH order of the day — 9,000 gold, then 300 a turn. Say [color=#e8d4a8]enact the Staff[/color]: the Council of State names the terms and you answer. A political law is paid in AUTHORITY instead, and the Council names every line it crosses — the marshals' calm lives above 70. A law the treasury cannot pay LAPSES: the forecast warns a turn early, and repealing a cheaper law first keeps the one you need. Restored within ten turns, a lapsed law costs half its price and the arrears.",
		"suggest": "enact the Staff",
		"suggest_action": "enact_law",
		"open": "ledger:7",
		"open_label": "Open THE LAWS ▸",
		"advance": "_pred_law_enacted",
	},
	# Row IC, Session 4 (IC-13): two READING cards — nothing must be done to
	# pass them. They stand at gate 12, BEFORE "The Instruments": after it (at
	# gate 13) each cost one more response, and an idle Emperor ended the
	# lesson on "On His Own" without ever seeing the last card (the lesson's
	# own engine test, and the review). Here the catch-up walks them.
	{
		"id": "on_his_own",
		"turn_gate": 12,
		"title": "XIX. On His Own",
		"body": "You can set a bold or a careful marshal on his own. Type his task on the command line — for example [color=#e8d4a8]Ney, take Swabia on your own[/color] — or give him none: [color=#e8d4a8]Ney, act on your own[/color]. Before you press Enter he answers in his own words. He makes his move as each turn opens, before you give orders: your task guides him, and he weighs it against the chances around him. The morning report says what he did. A marshal who follows orders to the letter (Soult) takes exact orders instead: [color=#e8d4a8]Soult, hold Lorraine. If attacked, dig in.[/color]",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_any_success",
	},
	{
		"id": "ask_him",
		"turn_gate": 12,
		"title": "XX. Ask Him",
		"body": "You can ask a marshal a question at any time, and asking costs nothing: [color=#e8d4a8]Ney, what will you do?[/color], [color=#e8d4a8]Davout, what do you see?[/color], [color=#e8d4a8]Lannes, can you take Swabia?[/color] He answers in his own voice; the plain words beside his answer say what it means. Nothing changes until you give an order.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_any_success",
	},
	{
		"id": "free_books",
		"turn_gate": 13,
		"title": "XXI. The Instruments",
		"body": "Everything I have taught has a screen: [color=#e8d4a8]T[/color] the Strategic Ledger (eight books — forces, land, treasury, intelligence, manpower, orders, the Admiralty, the laws), [color=#e8d4a8]G[/color] your Generals, [color=#e8d4a8]D[/color] the courts of Europe, [color=#e8d4a8]R[/color] my morning dispatch again, [color=#e8d4a8]L[/color] the campaign log, [color=#e8d4a8]N[/color] Le Moniteur. Hold [color=#e8d4a8]Alt[/color] with the letter while you type. The treasury now carries occupation costs and the charges of empire — read them in the ledger. The notice rail at the top collects every matter that waits on you; [color=#e8d4a8]Esc[/color] saves, loads and sets the screen. Five more instruments the great campaign will hand you, Sire: the ledger's seventh book is [color=#e8d4a8]THE ADMIRALTY[/color] — fleets, blockades, and the crossings. [color=#e8d4a8]F1[/color] opens the diplomacy wizard, and its Formable Nations button shows what new crowns a settlement can carve. A general's card carries a [color=#e8d4a8]Reward[/color] chip when his service demands payment. And the ledger's Design rows read each court's ambition — the why behind their armies. And from F1 you may send Talleyrand himself on a mission — to warm a court, reassure an ally, spy, or pry two allies apart; it costs diplomatic points every turn it runs, and stands in the ledger's Orders book and on the notice rail until it is done.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_turn_gte_14",
	},
	{
		"id": "handoff",
		"turn_gate": 14,
		"title": "XXII. The Lesson Ends",
		"body": "That is the whole of the craft, Sire: orders, temper, battle, conquest, coin — and the courts beyond. The real war of 1805 waits at the main menu under BEGIN. Hold this little front as long as it amuses you.",
		"suggest": "",
		"suggest_action": "",
		"advance": "_pred_never",
	},
]

# ── the lessons' registry (S14d part 2, TABLE_LESSON_SPEC §4.4) ─────────────
# One School, several lessons: `on_world_swap` binds the card to the lesson
# whose scenario_name the world carries. The Danube's `STEPS` above is sliced
# as TEXT by its census pins and stays byte-identical; a second lesson brings
# its own steps script and its own entry here. `done` is the per-machine
# completion latch's key (UiSettings), `notes` the released-step lines in the
# lesson's own voice (S14D-X19: a war-voiced note read wrong on a diplomacy
# lesson). `%s` in `refused` takes the engine's one-line reason.
# S14d part 2: the Table's cards live in their own script (§4.2).
const TableLesson := preload("res://scripts/tutorial_table_steps.gd")
const LESSONS := {
	"tutorial": {
		"steps": STEPS,
		"title": "THE SCHOOL OF WAR",
		"done": "tutorial",
		"notes": {
			"refused": "The war refused that order — %s The school moves on.",
			"outran": "The war outran the last page — the school has moved on.",
			"overdue": "The war has outrun this page — fight it as you find it; end the turn and the school will move on.",
			"skipped": "You skipped the last page — the school moves on.",
		},
	},
	"tutorial_table": {
		"steps": TableLesson.STEPS,
		"title": "THE SCHOOL OF WAR — THE TABLE",
		"done": "tutorial_table",
		"notes": {
			"refused": "The table refused that act — %s The school moves on.",
			"outran": "The morning outran the last page — the school has moved on.",
			"overdue": "The morning has outrun this page — treat as you find it; end the turn and the school will move on.",
			"skipped": "You skipped the last page — the school moves on.",
		},
	},
}

# The lesson the card is bound to (the Danube until a swap says otherwise).
var _steps: Array = STEPS
var _lesson_id := "tutorial"
var _lesson_title := "THE SCHOOL OF WAR"
var _notes: Dictionary = LESSONS["tutorial"]["notes"]

var _active := false
var _done := false
var _step_index := 0
var _minimized := false
var _turn := 1
var _saw_objection := false
var _saw_capture := false
# SR-5r RF-4c: a law put in force (the Council's confirm answered) — latched,
# so a law enacted before the laws card is due completes it on the next reply.
var _saw_law := false
# FA-42: which arm of card VII is true. "" until a roster is seen.
var _kienmayer_state := ""
# S14d part 2: the Table lesson's branch key (`_note_table`) — "" on the
# board the cards assume; "austria_refused" / "letter_waiting" /
# "bavaria_countered" select a card's `alt` arm. Reset on arming.
var _table_state := ""
# The infantry pool as of the PREVIOUS observed response. Pools regenerate
# every turn, so recruit detection must be a drop BETWEEN responses, never a
# comparison against a turn-1 baseline (regen would mask the recruit).
# Updated AFTER the current step's predicate runs — the predicate compares
# the incoming response against this previous value.
var _last_infantry_pool := -1
var _pending_pulse := false
# Aug 8 live report (TUT-F4c): the card's waiting/overdue lines derive from
# _turn, but _render only ran on STEP change — a wedged step showed the same
# text forever while turns passed. Re-render whenever the observed turn moves.
var _last_rendered_turn := -1
# Sept 23, 2026 — THE LESSON CANNOT BE BROKEN BY THE WAR. The line the
# player SENT is noted (observe-only: main.gd tells the card what it sent;
# the card never sends), and a refusal of the card's own order releases
# the step at once, with the reason on the next card. Every card but the
# last also carries a Skip chip, so no step can hold the player hostage.
var _last_sent := ""
var _released_note := ""

@onready var _card: PanelContainer = $Card
@onready var _title_label: Label = $Card/VBox/HeaderRow/TitleLabel
@onready var _step_badge: Label = $Card/VBox/HeaderRow/StepBadge
@onready var _body: RichTextLabel = $Card/VBox/BodyText
@onready var _confirm_row: HBoxContainer = $Card/VBox/ConfirmRow
@onready var _restore_button: Button = $RestoreButton
# Session UI-5 (F04): the primary action button, and the vignette above the body.
var _act_button: Button = null
var _suggest_cmd: String = ""
var _banner: TextureRect = null


func _ready() -> void:
	hide()
	_body.meta_clicked.connect(_on_meta_clicked)
	$Card/VBox/HeaderRow/MinimizeButton.pressed.connect(_on_minimize)
	$Card/VBox/HeaderRow/SkipButton.pressed.connect(_on_skip_pressed)
	$Card/VBox/ConfirmRow/ConfirmYes.pressed.connect(_on_skip_confirmed)
	$Card/VBox/ConfirmRow/ConfirmNo.pressed.connect(func(): _confirm_row.visible = false)
	_restore_button.pressed.connect(_on_restore)
	# Session UI-5 (F04): both handlers play their own cue (back / select).
	$Card/VBox/HeaderRow/MinimizeButton.set_meta("no_click_sfx", true)
	_restore_button.set_meta("no_click_sfx", true)
	# F04: the card's one action, a gilt primary button under the body.
	_act_button = Button.new()
	_act_button.name = "ActButton"
	_act_button.theme_type_variation = &"PrimaryButton"
	_act_button.visible = false
	# Session UI-6 (F04): the face wraps rather than clips, and stands tall.
	_act_button.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_act_button.custom_minimum_size = Vector2(0, 40)
	_act_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_act_button.pressed.connect(_on_act_pressed)
	$Card/VBox.add_child(_act_button)
	$Card/VBox.move_child(_act_button, _body.get_index() + 1)
	# UXR-1: the card follows the viewport (a window resize, an Interface
	# Scale change — both change the logical rect).
	var vp := get_viewport()
	if vp != null and not vp.size_changed.is_connected(_on_viewport_changed):
		vp.size_changed.connect(_on_viewport_changed)
	_fit_card_width()


# ── sizing (UXR-1) ──────────────────────────────────────────────────────────

func _logical_viewport() -> Vector2:
	var vp := get_viewport()
	if vp == null:
		return Vector2(1600, 900)
	return vp.get_visible_rect().size


func _fit_card_width() -> void:
	"""Width = 40% of the HUD band, never under 520, never wider than the
	screen, anchored to the top-right corner as authored — beside the notice
	rail (UXR-2: the card covered the very rail its lessons point at), or
	below it when there is no room beside it in the right half."""
	var view := _logical_viewport()
	# Session UI-4: 40 % of the room the HUD SIZES against — the band, never
	# wider than the 16:9 zone on a very wide view (Utils.hud_size_room): at
	# the screen's edges of a 3200-px view the card keeps its 640, not 1,280.
	var width := maxf(Utils.hud_size_room(view) * CARD_WIDTH_FRACTION, CARD_MIN_WIDTH)
	width = minf(width, maxf(view.x - 2.0 * CARD_MARGIN, 0.0))
	var place := _card_placement(view, width)
	_card.offset_left = -(width + CARD_MARGIN + place.x)
	_card.offset_right = -(CARD_MARGIN + place.x)
	_card.offset_top = place.y
	# The minimized card's restore button sits where the card's header was.
	_restore_button.offset_right = _card.offset_right
	_restore_button.offset_left = _card.offset_right - RESTORE_BUTTON_SIZE.x
	_restore_button.offset_top = place.y
	_restore_button.offset_bottom = place.y + RESTORE_BUTTON_SIZE.y


func _card_placement(view: Vector2, width: float) -> Vector2:
	"""(right inset, top) for the card: the corner when the rail is not on
	screen; beside the rail when the card still sits in the right half; else
	below the rail's slot."""
	# UXR-D3: "the corner" and "the right half" are the HUD band's.
	var band := Utils.hud_band(view)
	var band_inset := view.x - band.y
	if avoid_rail == null or not is_instance_valid(avoid_rail) or not avoid_rail.is_visible_in_tree():
		return Vector2(band_inset, CARD_TOP + Utils.top_bar_growth())
	var rail := avoid_rail.get_global_rect()
	var inset := maxf(view.x - rail.position.x, 0.0)
	if view.x - (inset + CARD_MARGIN + width) >= (band.x + band.y) * 0.5:
		return Vector2(inset, CARD_TOP + Utils.top_bar_growth())
	return Vector2(band_inset, rail.end.y + CARD_MARGIN)


func _fit_card_height() -> void:
	"""Bound the body by the viewport: it fits its content while the whole
	card stays on screen, and scrolls once it would run past the bottom.
	Deferred by the caller — the body's content height needs the card's
	width settled, which is one layout pass after a render or a resize."""
	if _body == null or not is_instance_valid(_card):
		return
	var view := _logical_viewport()
	# S14G-X68 (Pre-Deploy S14h part 2, October 26, 2026): the budget was the
	# VIEWPORT's bottom alone, so a card standing over the command window's
	# columns (a window the player widened, an extreme Interface Scale) ran
	# down across a raised reply window; `_terminal_limit` stops it at the
	# window's top edge, the way `region_panel._fit_height` stops at
	# `avoid_control`.
	var budget := _terminal_limit(view) - _card.offset_top - CARD_MARGIN
	# The chrome is everything but the body: measure it from the current
	# layout so a confirm row or a longer header is counted when shown.
	var chrome := maxf(_card.size.y - _body.size.y, 0.0)
	var room := budget - chrome
	var content := float(_body.get_content_height())
	if content <= room:
		_body.fit_content = true
		_body.scroll_active = false
		_body.custom_minimum_size.y = 0.0
	else:
		_body.fit_content = false
		_body.scroll_active = true
		_body.custom_minimum_size.y = maxf(room, BODY_MIN_HEIGHT)
		# Session UI-4 (November 12, 2026): a scrolling body comes to rest on
		# whole lines, as every reading scroll does — at the shipped 115 % on the
		# compact 2.0 view its last line stood cut in half (12 px under the edge)
		Utils.keep_whole_lines(_body)


# S14G-X68 (Pre-Deploy S14h part 2, October 26, 2026): the command window
# (BottomLeftUI, the terminal) the card keeps its height above. A setter,
# because the window raises, lowers, widens and hides without a viewport
# resize (the `avoid_rail` pattern, and `region_panel.avoid_control`). main.gd
# may wire it; without the wire the sibling is found by name (the overlay is
# registered as a child of Main, beside BottomLeftUI).
var avoid_terminal: Control = null:
	set(value):
		if avoid_terminal != null and is_instance_valid(avoid_terminal):
			if avoid_terminal.item_rect_changed.is_connected(_on_terminal_changed):
				avoid_terminal.item_rect_changed.disconnect(_on_terminal_changed)
			if avoid_terminal.visibility_changed.is_connected(_on_terminal_changed):
				avoid_terminal.visibility_changed.disconnect(_on_terminal_changed)
		avoid_terminal = value
		if avoid_terminal != null:
			avoid_terminal.item_rect_changed.connect(_on_terminal_changed)
			avoid_terminal.visibility_changed.connect(_on_terminal_changed)


func _on_terminal_changed() -> void:
	if is_instance_valid(_card):
		_fit_card_height.call_deferred()


func _terminal_control() -> Control:
	"""The command window, or null: the wired `avoid_terminal`, else the
	Main-child sibling named BottomLeftUI (found once, then wired)."""
	if avoid_terminal != null and is_instance_valid(avoid_terminal):
		return avoid_terminal
	var host := get_parent()
	if host != null:
		var found := host.get_node_or_null("BottomLeftUI") as Control
		if found != null:
			avoid_terminal = found
	return avoid_terminal


func _terminal_limit(view: Vector2) -> float:
	"""The y the card's bottom may reach: the viewport's bottom, or the
	command window's top edge when the window is on screen AND stands under
	the card's columns (its right edge, plus the HUD margin, past the card's
	left edge). At the default widths the two are disjoint — the window is
	28 % of the HUD band (never under 400 px) from the left, the card 40 % (never
	under 520 px) from the right — so the limit is idle there; a window the
	player widened past the card's left edge, or an Interface Scale that
	shrinks the logical view, engages it. A raised reply window's top edge
	can sit above the card's own top; the body's `BODY_MIN_HEIGHT` is then
	the floor, the last resort the region panel keeps too."""
	var limit := _war_panel_limit(view, view.y)
	var term := _terminal_control()
	if term == null or not term.is_visible_in_tree():
		return limit
	var rect := term.get_global_rect()
	var card_left := view.x + _card.offset_left
	if rect.end.x + Utils.HUD_MARGIN <= card_left:
		return limit
	return minf(limit, rect.position.y)


# Session UI-5 interim fix (Nov 13, F04): the card ends above the Active Wars
# panel's top edge (its rows peeked out under the card's bottom). The panel is
# the Main-child sibling whose script is war_status_panel.gd; found once.
var _war_panel_ctl: Control = null


func _war_panel_limit(view: Vector2, limit: float) -> float:
	if _war_panel_ctl == null or not is_instance_valid(_war_panel_ctl):
		_war_panel_ctl = null
		var host := get_parent()
		if host != null:
			for child in host.get_children():
				var scr = child.get_script()
				if scr != null and str(scr.resource_path).ends_with("war_status_panel.gd"):
					var pc = child.get("panel_container")
					if pc is Control:
						_war_panel_ctl = pc
						if not _war_panel_ctl.item_rect_changed.is_connected(_on_terminal_changed):
							_war_panel_ctl.item_rect_changed.connect(_on_terminal_changed)
						break
	if _war_panel_ctl == null or not _war_panel_ctl.is_visible_in_tree():
		return limit
	var rect := _war_panel_ctl.get_global_rect()
	var card_left := view.x + _card.offset_left
	if rect.end.x <= card_left or rect.position.y <= _card.offset_top + BODY_MIN_HEIGHT:
		return limit
	return minf(limit, rect.position.y - 2.0 * CARD_MARGIN)


func _on_viewport_changed() -> void:
	_fit_card_width()
	_fit_card_height.call_deferred()


# ── payload safety ──────────────────────────────────────────────────────────

static func _as_int(value, fallback: int) -> int:
	# JSON null SURVIVES Dictionary.get()'s default (the key exists, holding
	# null — the `.get('key', 0)` trap from the CLAUDE.md table), and
	# int(null) is a script error ("Nonexistent 'int' constructor"): the
	# backend stamps `turn_ended: null` on every non-end-turn response, which
	# crashed the end-turn step live (Aug 8). Every int read off a PAYLOAD
	# goes through here; authored STEPS constants may keep bare int().
	match typeof(value):
		TYPE_INT:
			return value
		TYPE_FLOAT:
			return int(value)
		TYPE_BOOL:
			return 1 if value else 0
		TYPE_STRING:
			return int(value) if str(value).is_valid_int() else fallback
		_:
			return fallback


static func _truthy(value) -> bool:
	# TUT-F3 (the Aug 8 live report, second family): GDScript's bool()
	# constructor accepts ONLY bool/int/float — bool(null) AND
	# bool(Dictionary) are both "Invalid call. Nonexistent 'bool'
	# constructor", and the backend's popup passthroughs stamp
	# `pending_objection: null` / `pending_capture_choice: null` on every
	# response (present-but-null, so .get()'s default never applies — the
	# same trap _as_int closes for ints). Variant truthiness is what these
	# predicates mean: null / false / 0 / "" / {} / [] all read as absent.
	# Every bool read off a PAYLOAD goes through here, never bare bool().
	return true if value else false


# ── arming (world identity) ─────────────────────────────────────────────────

func on_world_swap(response) -> void:
	"""Arm iff the world says it is the tutorial. Called from
	_apply_world_swap_response AND the connection-test success arm — which is
	also the mandatory re-assert after dialog_manager.hide_all() (raw hide(),
	fired on every world swap)."""
	if typeof(response) != TYPE_DICTIONARY:
		return
	var gs = response.get("game_state")
	var name := ""
	if typeof(gs) == TYPE_DICTIONARY:
		name = str(gs.get("scenario_name", ""))
		_turn = _as_int(gs.get("turn"), _turn)
	var lesson = LESSONS.get(name)
	if typeof(lesson) != TYPE_DICTIONARY or UiSettings.get_tutorial_done(name):
		_active = false
		hide()
		return
	_bind_lesson(name, lesson)
	# S14D-X20: EVERY latch is cleared on arming — a second lesson in the same
	# scene (the Table after the Danube) must not inherit the first's.
	_reset_lesson_state()
	_active = true
	# FA-42: SEED it from the swap payload. /load carries `game_state.enemies`
	# and _derive_step_for_turn can resume ON card VII, so without this the
	# first frame after a mid-lesson reload renders the default arm — the
	# "screen still stands" body — over a board where he is a prisoner.
	_note_kienmayer(response)
	_last_infantry_pool = _pool_from(response)
	_step_index = _derive_step_for_turn(_turn)
	_card.visible = true
	_restore_button.visible = false
	show()
	_render()


func _bind_lesson(name: String, lesson: Dictionary) -> void:
	"""S14d part 2: the card reads the lesson's steps, title and notes from
	the registry — never a scenario literal below this line."""
	_lesson_id = name
	_steps = lesson.get("steps", STEPS)
	_lesson_title = str(lesson.get("title", "THE SCHOOL OF WAR"))
	_notes = lesson.get("notes", LESSONS["tutorial"]["notes"])


func _reset_lesson_state() -> void:
	"""S14D-X20: every cross-response latch, cleared on arming. `on_world_swap`
	used to reset three of the eight; the other five carried into a re-arm in
	the same scene — live once a second lesson can follow the first."""
	_done = false
	_minimized = false
	_saw_objection = false
	_saw_capture = false
	_saw_law = false
	_kienmayer_state = ""
	_table_state = ""
	_last_infantry_pool = -1
	_pending_pulse = false
	_last_rendered_turn = -1
	_last_sent = ""
	_released_note = ""


func _derive_step_for_turn(turn: int) -> int:
	"""Resume anchor: the FIRST step of the highest turn_gate <= turn
	(sub-turn progress resets to the turn's first step — accepted)."""
	var best_gate := 1
	for step in _steps:
		var gate := int(step["turn_gate"])
		if gate <= turn and gate > best_gate:
			best_gate = gate
	for i in _steps.size():
		if int(_steps[i]["turn_gate"]) == best_gate:
			return i
	return 0


# ── observation (advance-one + catch-up) ────────────────────────────────────

func observe(response) -> void:
	"""Observe-only read of a backend response. Never routes, never sends."""
	if not _active or _done:
		return
	if typeof(response) != TYPE_DICTIONARY:
		return
	var gs = response.get("game_state")
	if typeof(gs) == TYPE_DICTIONARY:
		_turn = _as_int(gs.get("turn"), _turn)
	var table_state_before := _table_state
	_note_observations(response)
	var step: Dictionary = _effective_step(_step_index)
	if call(str(step["advance"]), response):
		_advance_one()
	elif _refused_our_order(response, step):
		# S14D-X19: the lesson's own voice (the registry's `notes`).
		_release_step(str(_notes.get("refused", "%s")) % _refusal_reason(response))
	else:
		_maybe_catch_up()
	# One response consumes the note of what was sent.
	_last_sent = ""
	# AFTER the predicate: the pool memory rolls forward (see _pred_recruited).
	var pool_now := _pool_from(response)
	if pool_now >= 0:
		_last_infantry_pool = pool_now
	# TUT-F4c: the waiting/overdue lines read _turn — refresh them when the
	# turn moves even though the step did not (a step advance re-rendered
	# already and stamped _last_rendered_turn itself).
	if _turn != _last_rendered_turn:
		_render()
	elif _table_state != table_state_before:
		# S14d part 2: a Table card's `alt` arm turns on the response that
		# selects it (a letter, a refusal, a counter), not on the next turn.
		_render()


func _pool_from(response: Dictionary) -> int:
	var gs = response.get("game_state")
	if typeof(gs) == TYPE_DICTIONARY and typeof(gs.get("manpower_pools")) == TYPE_DICTIONARY:
		return _as_int(gs["manpower_pools"].get("infantry"), -1)
	return -1


func _note_observations(response: Dictionary) -> void:
	# Latches read by the *_resolved predicates.
	if response.get("pending_objection") or str(response.get("state", "")) == "awaiting_player_choice":
		_saw_objection = true
	if response.get("pending_capture_choice"):
		_saw_capture = true
	var events = response.get("events")
	if events is Array:
		for e in events:
			if e is Dictionary and str(e.get("type", "")) == "law_enacted":
				_saw_law = true
	_note_kienmayer(response)
	_note_table(response)


func _note_kienmayer(response: Dictionary) -> void:
	"""FA-42 — which of four things is true of the screen card VII names.

	Read from `game_state.enemies`, which rides EVERY response, so the branch
	does not depend on catching a transient battle event (the filed fix does,
	and that event arrives only on `/respond_to_objection`).

	⚠ FOG. This entry is fog-masked: `strength` reads 0 at PARTIAL against a
	truth of 900-1,500, and `location` can name a province the executor will
	refuse to pursue to. It is read here for a NEGATIVE test only — which arm
	to render — and neither field is ever printed. A missing row means
	LAST_KNOWN, UNKNOWN, or gone from the roster entirely, and those are
	indistinguishable from the payload, so it is `lost` and never `taken`.
	"""
	var gs = response.get("game_state")
	if typeof(gs) != TYPE_DICTIONARY:
		return
	var enemies = gs.get("enemies")
	if typeof(enemies) != TYPE_DICTIONARY:
		return
	if not enemies.has("Kienmayer"):
		# Only downgrade once we have seen him — a payload that carries no
		# roster at all must not manufacture a fate.
		if _kienmayer_state != "":
			_kienmayer_state = "lost"
		return
	var rec = enemies.get("Kienmayer")
	if typeof(rec) != TYPE_DICTIONARY:
		return
	if not rec.has("fog_level") and _as_int(rec.get("strength"), 0) <= 0:
		# No fog entry means FULL visibility, which passes the true strength.
		# Zero men in full view is a prisoner, not a screen.
		_kienmayer_state = "taken"
	elif str(rec.get("location", "")) == "Swabia":
		_kienmayer_state = "stands"
	else:
		_kienmayer_state = "running"


func _note_table(response: Dictionary) -> void:
	"""S14d part 2 (TABLE_LESSON_SPEC §4.2): which `alt` arm of the Table's
	cards is true — Austria's refusal or counter (card IV), a letter standing
	on the rail (card V), Bavaria's counter (card VI). Read from the response
	fields the client already renders: the dialogue's type and court, and the
	`diplomatic_proposal_returned` events. Nothing on the Danube."""
	if _lesson_id != "tutorial_table":
		return
	var dialogue = response.get("diplomatic_dialogue")
	if typeof(dialogue) == TYPE_DICTIONARY:
		var dtype := str(dialogue.get("type", ""))
		if dtype in ["incoming_proposal", "incoming_settlement_offer", "incoming_ultimatum"]:
			_table_state = "letter_waiting"
		elif dtype == "counter_offer_response":
			var court := str(dialogue.get("target_nation", dialogue.get("from_nation", "")))
			_table_state = "bavaria_countered" if court == "Bavaria" else "austria_refused"
	# The morning's verdict: `proposal_result {target_nation, outcome}` rides
	# the reply (REJECT / COUNTER_OFFER), beside the `diplomatic_proposal_
	# returned` event that names the court.
	var verdicts := []
	var result = response.get("proposal_result")
	if typeof(result) == TYPE_DICTIONARY:
		verdicts.append([str(result.get("target_nation", "")), str(result.get("outcome", ""))])
	var events = response.get("events")
	if events is Array:
		for e in events:
			if e is Dictionary and str(e.get("type", "")) == "diplomatic_proposal_returned":
				verdicts.append([str(e.get("target", e.get("nation", e.get("message", "")))), str(e.get("outcome", ""))])
	for v in verdicts:
		if v[1] in ["", "ACCEPT", "PENDING"]:
			continue
		if v[0].find("Austria") >= 0:
			_table_state = "austria_refused"
		elif v[0].find("Bavaria") >= 0:
			_table_state = "bavaria_countered"


func _advance_one() -> void:
	if _step_index >= _steps.size() - 1:
		return
	_released_note = ""
	_step_index += 1
	if visible and _card.visible:
		AudioManager.play("select")
	else:
		_pending_pulse = true
	_render()


func _maybe_catch_up() -> void:
	"""Liveness guarantee: a step whose event passed unseen (the player ran
	ahead of the school) is released once the campaign is a full turn past
	its gate — the free-play cards from XII gate on turns alone."""
	while _step_index < _steps.size() - 1 \
			and _turn > int(_steps[_step_index]["turn_gate"]) + 1 \
			and _turn >= int(_steps[_step_index + 1]["turn_gate"]):
		_released_note = str(_notes.get("outran", ""))
		_step_index += 1
		_render()


func note_sent(cmd: String) -> void:
	"""Observe-only: main.gd tells the card what the player SENT — typed, or
	filled from a chip and sealed with Enter. The card never sends. Read by
	`_refused_our_order`, so a refusal of the card's own suggestion releases
	the step at once instead of two turns later; consumed by the next
	observed response."""
	_last_sent = _norm_line(cmd)


static func _norm_line(line: String) -> String:
	var parts := line.strip_edges().to_lower().split(" ", false)
	return " ".join(parts)


func _effective_step(index: int) -> Dictionary:
	"""The step as rendered — the FA-42 branch arm folded in when one is
	authored and true. ⛔ `STEPS` is a `const`, and in Godot 4 a const
	Dictionary is READ-ONLY AT RUNTIME — assigning into it raises "Invalid
	assignment on read-only value" the moment the card draws, and the parse
	harness CANNOT see it because it never calls _render(). Duplicate first."""
	var step: Dictionary = _steps[index]
	var alt = step.get("alt")
	if typeof(alt) == TYPE_DICTIONARY and alt.has(_kienmayer_state):
		var arm = alt[_kienmayer_state]
		step = step.duplicate()
		for key in arm:
			step[key] = arm[key]
	elif typeof(alt) == TYPE_DICTIONARY and _table_state != "" and alt.has(_table_state):
		# S14d part 2: the Table's branch key; the Danube's idiom above
		# stays byte for byte for its pins.
		var arm = alt[_table_state]
		step = step.duplicate()
		for key in arm:
			step[key] = arm[key]
	return step


func _refused_our_order(response: Dictionary, step: Dictionary) -> bool:
	"""True when the response answers the card's OWN suggested order and the
	engine refused it — the step cannot complete as written, so it is
	released now rather than at the gate+2 catch-up. Read from what main.gd
	said it sent, never from the payload (the endpoint whitelists its keys
	and ships no command echo). A response that carries a question — an
	objection, a capture choice, a Cabinet confirm — is not a refusal."""
	# S14d part 2: a door card names the line its door sends (`refusal_of`) —
	# the Table's doors are structured commands main.gd notes the same way
	# the typed line is noted, so a refused door releases the step too.
	var line := str(step.get("refusal_of", step.get("suggest", "")))
	if _last_sent == "" or line == "":
		return false
	if _norm_line(str(step["suggest"])) != _last_sent and _norm_line(line) != _last_sent:
		return false
	if _truthy(response.get("success")):
		return false
	if _pred_objection_pending(response) or _truthy(response.get("pending_capture_choice")):
		return false
	if typeof(response.get("diplomatic_dialogue")) == TYPE_DICTIONARY:
		return false
	return true


static func _refusal_reason(response: Dictionary) -> String:
	var text := str(response.get("message", "")).strip_edges()
	text = text.replace("[", "(").replace("]", ")")
	var cut := text.find("\n")
	if cut > 0:
		text = text.substr(0, cut)
	if text.length() > 160:
		text = text.substr(0, 157).strip_edges() + "…"
	return text if text != "" else "the order could not be carried out."


func _release_step(note: String) -> void:
	"""Release the current step with a word on the next card — the refused
	order, the skip chip. Never past the last card."""
	if _step_index >= _steps.size() - 1:
		return
	_released_note = note
	_step_index += 1
	_render()


func on_control_returned() -> void:
	"""Cosmetic only — replay the advance cue if a modal covered the card
	when a step turned. Correctness never depends on this hook."""
	if _pending_pulse and _active and visible:
		_pending_pulse = false
		AudioManager.play("select")


# ── rendering ───────────────────────────────────────────────────────────────

func _render() -> void:
	if not _active:
		return
	_last_rendered_turn = _turn
	var step: Dictionary = _steps[_step_index]
	# FA-42: swap in the branch arm when one is authored and true.
	# ⛔ `STEPS` is a `const`, and in Godot 4 a const Dictionary is
	# READ-ONLY AT RUNTIME — assigning into it raises "Invalid assignment
	# on read-only value" the moment the card draws, and the parse harness
	# CANNOT see it because it never calls _render(). Duplicate first.
	# (`_effective_step` folds the same arm for observe(); the idiom is
	# kept HERE too because test_fa_slice14c pins it in this body.)
	var alt = step.get("alt")
	if typeof(alt) == TYPE_DICTIONARY and alt.has(_kienmayer_state):
		var arm = alt[_kienmayer_state]
		step = step.duplicate()
		for key in arm:
			step[key] = arm[key]
	elif typeof(alt) == TYPE_DICTIONARY and _table_state != "" and alt.has(_table_state):
		# S14d part 2: the Table's branch key (see _effective_step).
		var arm = alt[_table_state]
		step = step.duplicate()
		for key in arm:
			step[key] = arm[key]
	_title_label.text = _lesson_title
	_step_badge.text = "%d of %d" % [_step_index + 1, _steps.size()]
	var lines := PackedStringArray()
	_suggest_cmd = ""
	# Session UI-2 (H): figures first — the lesson's progress as a gilt meter
	# (the header strip above carries "n of total"), the page's title in the
	# title face, then the lesson as short paragraphs, then the act.
	# the compact view (Interface Scale 2.0) drops the meter and the spacing:
	# the header's "n of N" carries the progress, and the door stays in view
	var compact := Utils.compact_view()
	if not compact:
		lines.append(Utils.bb_meter(_step_index + 1, _steps.size(), PROGRESS_METER_WIDTH, 4))
	lines.append(Utils.HEAD_OPEN + str(step["title"]) + Utils.HEAD_CLOSE)
	# Session UI-4 (November 12, 2026): in the compact view the card's acts — the
	# quill, the door, the skip — stand under its title, the lesson under them:
	# at the shipped 115 % the body's window ended before its last paragraph, and
	# the door and the skip stood below it (S14D part 2: the card reads its head,
	# its door and its skip). A full view keeps the lesson first.
	var acts_at := lines.size()
	if Utils.explanations_folded():
		lines.append(_lead_and_bullets(str(step["body"])))
	else:
		lines.append(_paragraphs(str(step["body"]), "\n" if compact else "\n\n"))
	var waiting := int(step["turn_gate"]) > _turn
	# TUT-F4c: an event step the war refuses (the live case — Austria's
	# reserve massed in Bohemia while the card demanded its capture) must
	# SAY the school moves on. The catch-up already guarantees release at
	# gate+2; this line makes that guarantee visible. Turn-gated free-play
	# cards and the terminal handoff release themselves — no line there.
	var advance_name := str(step["advance"])
	var overdue := int(step["turn_gate"]) < _turn \
		and not advance_name.begins_with("_pred_turn_gte") \
		and advance_name != "_pred_never"
	if waiting:
		lines.append("[color=#" + Utils.COLOR_INFO + "]Berthier resumes with the morning dispatch — end the turn when ready.[/color]")
	elif str(step["suggest"]) != "":
		if not compact:
			lines.append("")
		var quill_note := "[color=#" + Utils.COLOR_INFO + "]Click the quill to place the order on your command line — you give the word.[/color]"
		if compact:
			# the compact card keeps its acts as chips leading the body (UI-4)
			var quill := Utils.bb_button_chip("suggest:" + str(step["suggest"]), "✎ " + str(step["suggest"]), PRIMARY_CHIP_TEXT_HEX, Utils.COLOR_GOLD)
			lines.insert(acts_at, quill)
			lines.insert(acts_at + 1, quill_note)
			acts_at += 2
		else:
			# F04: the full card's act is a gilt primary Button under the body
			_suggest_cmd = str(step["suggest"])
			lines.append(quill_note)
	if not waiting and step.has("open"):
		# Sept 23, 2026: a door, not an order — the chip opens the real
		# screen (the Cabinet) on the court the card names.
		# The door is the card's primary act unless a quill already is.
		var door_primary := str(step["suggest"]) == ""
		if door_primary and not compact:
			lines.append("")
		var door := Utils.bb_button_chip("open:" + str(step["open"]), str(step.get("open_label", "Open ▸")),
			PRIMARY_CHIP_TEXT_HEX if door_primary else CHIP_TEXT_HEX,
			Utils.COLOR_GOLD if door_primary else CHIP_BG_HEX)
		if compact:
			lines.insert(acts_at, door)
			acts_at += 1
		else:
			lines.append(door)
	if overdue:
		lines.append("[color=#" + Utils.COLOR_INFO + "]" + str(_notes.get("overdue", "")) + "[/color]")
	if _released_note != "":
		lines.append("[color=#" + Utils.COLOR_INFO + "]" + _released_note + "[/color]")
	if str(step["id"]) == "handoff":
		var conclude := Utils.bb_button_chip("skipdone:", "Conclude the lesson", PRIMARY_CHIP_TEXT_HEX, Utils.COLOR_GOLD)
		if compact:
			lines.insert(acts_at, conclude)
		else:
			lines.append("")
			lines.append(conclude)
	else:
		# Sept 23, 2026: no step may hold the player hostage — every card
		# but the last can be skipped on its own, at no cost.
		# Session UI-2 (H): the quiet one — dim ink on the dim ground.
		var skip := Utils.bb_button_chip("skipstep:", "Skip this lesson ▸", Utils.COLOR_INFO, Utils.CHIP_DIM_BG)
		if compact:
			lines.insert(acts_at, skip)
		else:
			lines.append(skip)
	_body.text = "\n".join(lines)
	_sync_act_button(compact)
	_sync_banner(compact)
	# UXR-1: a new body may be longer than the screen — re-bound it once the
	# text has laid out at the card's width.
	_fit_card_width()
	_fit_card_height.call_deferred()


func _sync_act_button(compact: bool) -> void:
	"""F04: shown only when the full card has an order to place."""
	if _act_button == null:
		return
	_act_button.visible = _suggest_cmd != "" and not compact
	# Session UI-5 interim fix (Nov 13): the face says what it does.
	_act_button.text = "✎ Write \"" + _suggest_cmd + "\" on the command line"
	_act_button.tooltip_text = "Place this order on your command line — you press Enter."


func _sync_banner(compact: bool) -> void:
	"""F04: a small vignette above the body when there is room."""
	if is_instance_valid(_banner):
		_banner.get_parent().remove_child(_banner)
		_banner.queue_free()
	_banner = null
	if compact:
		return
	var width: float = maxf(_card.offset_right - _card.offset_left - 20.0, 200.0)
	var picture: String = Illustrations.path_of(str(BANNER_PICTURE.get(_lesson_id, "ulm")))
	_banner = Illustrations.make_banner(picture if picture != "" else "school", width)
	if _banner == null:
		return
	_banner.custom_minimum_size.y = minf(_banner.custom_minimum_size.y, BANNER_MAX_HEIGHT)
	$Card/VBox.add_child(_banner)
	$Card/VBox.move_child(_banner, _body.get_index())


func _on_act_pressed() -> void:
	if _suggest_cmd != "":
		suggest_command.emit(_suggest_cmd)


# ── lead line and bullets (Session UI-6, F04) ───────────────────────────────

static func _sentences(body: String) -> PackedStringArray:
	"""The body cut after each sentence's end (the same rule `_paragraphs` uses)."""
	var sentences := PackedStringArray()
	var start := 0
	var n := body.length()
	var i := 0
	while i < n - 2:
		var ch := body[i]
		if (ch == "." or ch == "?" or ch == "!") and body[i + 1] == " ":
			var nxt := body[i + 2]
			if (nxt >= "A" and nxt <= "Z") or nxt == "[":
				sentences.append(body.substr(start, i + 1 - start))
				start = i + 2
				i += 2
				continue
		i += 1
	sentences.append(body.substr(start))
	return sentences


static func _lead_and_bullets(body: String) -> String:
	"""The first sentence as the lead line, every other sentence one bullet, a
	key verb opening a bullet in bold gold. Same words, same order."""
	var sentences := _sentences(body)
	var out := "[color=#" + BODY_INK_HEX + "]" + sentences[0] + "[/color]"
	if sentences.size() == 1:
		return out
	var items := PackedStringArray()
	for i in range(1, sentences.size()):
		var sentence: String = sentences[i]
		var cut := sentence.find(" ")
		var first := sentence.substr(0, cut) if cut > 0 else sentence
		var bare := first.trim_suffix(",").trim_suffix(";")
		if bare in KEY_VERBS:
			sentence = "[color=#" + Utils.COLOR_GOLD + "][b]" + bare + "[/b][/color]" + sentence.substr(bare.length())
		# The lead's frame reading (November 13): the list's bullet stood flush
		# against its words ("•Before orders") — a bound space opens the gap.
		items.append("[color=#" + BODY_INK_HEX + "] " + sentence + "[/color]")
	return out + "\n[ul]" + "\n".join(items) + "[/ul]"


# ── paragraphs (Session UI-2, H) ────────────────────────────────────────────

static func _paragraphs(body: String, joiner: String = "\n\n") -> String:
	"""The lesson's words as short paragraphs: the body is cut after a
	sentence's end (". " "? " "! " before a capital or a tag) and the sentences
	are gathered into paragraphs of about PARAGRAPH_SOFT_LIMIT characters. The
	words and their order are the card's own; only the breaks between
	sentences are new (a blank line stands where the space stood)."""
	var sentences := PackedStringArray()
	var start := 0
	var n := body.length()
	var i := 0
	while i < n - 2:
		var ch := body[i]
		if (ch == "." or ch == "?" or ch == "!") and body[i + 1] == " ":
			var nxt := body[i + 2]
			if (nxt >= "A" and nxt <= "Z") or nxt == "[":
				sentences.append(body.substr(start, i + 1 - start))
				start = i + 2
				i += 2
				continue
		i += 1
	sentences.append(body.substr(start))
	var paragraphs := PackedStringArray()
	var current := ""
	for sentence in sentences:
		if current != "" and current.length() + sentence.length() > PARAGRAPH_SOFT_LIMIT:
			paragraphs.append(current)
			current = sentence
		elif current == "":
			current = sentence
		else:
			current += " " + sentence
	if current != "":
		paragraphs.append(current)
	var out := PackedStringArray()
	for paragraph in paragraphs:
		out.append("[color=#d8d4c8]" + paragraph + "[/color]")
	return joiner.join(out)


# ── chip + button handlers ──────────────────────────────────────────────────

func _on_meta_clicked(meta) -> void:
	var meta_str := str(meta)
	if meta_str.begins_with("suggest:"):
		AudioManager.play("click")
		suggest_command.emit(meta_str.substr(8))
	elif meta_str.begins_with("skipdone:"):
		_conclude()
	elif meta_str.begins_with("skipstep:"):
		AudioManager.play("back")
		_release_step(str(_notes.get("skipped", "")))
	elif meta_str.begins_with("open:cabinet:"):
		AudioManager.play("click")
		open_cabinet.emit(meta_str.substr(13))
	elif meta_str.begins_with("open:ledger:"):
		AudioManager.play("click")
		open_ledger.emit(int(meta_str.substr(12)))
	elif meta_str.begins_with("open:settlement:"):
		# S14d part 2: "open:settlement:<war_id>:<court>" — the Table's door.
		AudioManager.play("click")
		var parts := meta_str.substr(16).split(":", false)
		if parts.size() >= 2:
			open_settlement.emit(str(parts[0]), str(parts[1]))


func _on_minimize() -> void:
	_minimized = true
	_card.visible = false
	_restore_button.visible = true
	AudioManager.play("back")


func _on_restore() -> void:
	_minimized = false
	_card.visible = true
	_restore_button.visible = false
	AudioManager.play("select")


func _on_skip_pressed() -> void:
	_confirm_row.visible = not _confirm_row.visible


func _on_skip_confirmed() -> void:
	_conclude()


func _conclude() -> void:
	UiSettings.set_tutorial_done(true, _lesson_id)
	_done = true
	_active = false
	hide()
	AudioManager.play("back")


# ── advance predicates (verified response fields ONLY) ──────────────────────
# Fields: events[] typed entries, battle_report, bombardment_result +
# action=="bombardment", turn_ended / action_info, game_state.*,
# pending_objection / state, pending_capture_choice / capture_choice,
# enemy_phase. Choice popups DEFER past enemy_phase responses — no predicate
# requires a popup key and enemy_phase together.

func _pred_any_success(response: Dictionary) -> bool:
	return _truthy(response.get("success")) and typeof(response.get("game_state")) == TYPE_DICTIONARY


func _marshal_location(response: Dictionary, marshal_name: String) -> String:
	# The REAL payload shape (caught by the S5 live drive, not by any unit
	# test): game_state.marshals is a DICTIONARY of name -> {location,
	# strength, morale}. A list-of-dicts arm is kept as tolerance.
	var gs = response.get("game_state")
	if typeof(gs) != TYPE_DICTIONARY:
		return ""
	var marshals = gs.get("marshals")
	if typeof(marshals) == TYPE_DICTIONARY:
		var rec = marshals.get(marshal_name)
		if typeof(rec) == TYPE_DICTIONARY:
			return str(rec.get("location", ""))
		return ""
	if typeof(marshals) == TYPE_ARRAY:
		for m in marshals:
			if typeof(m) == TYPE_DICTIONARY and str(m.get("name", "")) == marshal_name:
				return str(m.get("location", ""))
	return ""


func _pred_senarmont_in_munich(response: Dictionary) -> bool:
	return _marshal_location(response, "Senarmont") == "Munich"


func _pred_turn_advanced(response: Dictionary) -> bool:
	if _as_int(response.get("turn_ended"), 0) > 0:
		return true
	var info = response.get("action_info")
	if typeof(info) == TYPE_DICTIONARY and info.get("turn_advanced"):
		return true
	return _turn >= 2


func _pred_objection_pending(response: Dictionary) -> bool:
	return _truthy(response.get("pending_objection")) \
		or str(response.get("state", "")) == "awaiting_player_choice"


func _pred_objection_resolved(response: Dictionary) -> bool:
	return _saw_objection and not _pred_objection_pending(response) \
		and _truthy(response.get("success"))


func _pred_battle_happened(response: Dictionary) -> bool:
	if typeof(response.get("battle_report")) == TYPE_DICTIONARY:
		return true
	for ev in response.get("events", []):
		if typeof(ev) == TYPE_DICTIONARY and str(ev.get("type", "")) in ["battle", "conquest"]:
			return true
	return false


func _pred_bombardment(response: Dictionary) -> bool:
	return str(response.get("action", "")) == "bombardment" \
		or typeof(response.get("bombardment_result")) == TYPE_DICTIONARY


func _pred_davout_marching(response: Dictionary) -> bool:
	# Any waypoint counts — the S5 live drive saw the pathfinder route the
	# second leg through Munich around an enemy-held Franconia, which IS the
	# lesson ("he routes around enemies by himself").
	return _marshal_location(response, "Davout") in ["Swabia", "Munich", "Franconia"]


func _pred_capture_pending(response: Dictionary) -> bool:
	return _truthy(response.get("pending_capture_choice"))


func _pred_capture_resolved(response: Dictionary) -> bool:
	# Null-guarded: /capture_choice answers carry `capture_choice: null` when
	# the token was invalid, and str(null) is "<null>" — a false advance.
	#
	# FA-N78: and question-guarded. W6-8's `_maybe_mount_estate_choice`
	# mutates the stage-1 response IN PLACE, so an answer that mounts the
	# ESTATE stage carries `capture_choice` and `pending_capture_choice`
	# together — the card would advance while a modal it has not been
	# answered is still on screen. Latent in the lesson (the tutorial
	# scenario authors no `dotation_regions`, so no estate holder is ever
	# found) and already reachable on the typed route at HEAD, which is why
	# it is fixed here rather than filed.
	var choice = response.get("capture_choice")
	if choice != null and str(choice) != "" \
			and not _truthy(response.get("pending_capture_choice")):
		return true
	return _saw_capture and not response.get("pending_capture_choice") \
		and _truthy(response.get("success"))


func _pred_recruited(response: Dictionary) -> bool:
	# A DROP since the previous response — pools only fall when men are
	# recruited out of them (regen only raises them, at turn end).
	var pool_now := _pool_from(response)
	return pool_now >= 0 and _last_infantry_pool >= 0 \
		and pool_now < _last_infantry_pool


func _pred_mission_started(response: Dictionary) -> bool:
	# The Cabinet's mission confirm carries the live mission summary on the
	# base response ("Gather Intelligence → Austria"); with no mission it is
	# the string "None" — the backend's own sentinel — so both spellings of
	# absence read as absent. Any later response carries it too, so a
	# mission begun before this card is due completes it on the next reply.
	var summary = response.get("talleyrand_mission_summary")
	if summary == null:
		return false
	var text := str(summary).strip_edges()
	return text != "" and text != "None" and text != "<null>"


func _pred_turn_gte_5(_response: Dictionary) -> bool:
	return _turn >= 5


func _pred_turn_gte_9(_response: Dictionary) -> bool:
	return _turn >= 9


func _pred_turn_gte_10(_response: Dictionary) -> bool:
	return _turn >= 10


func _pred_turn_gte_11(_response: Dictionary) -> bool:
	return _turn >= 11


func _pred_turn_gte_12(_response: Dictionary) -> bool:
	return _turn >= 12


func _pred_turn_gte_14(_response: Dictionary) -> bool:
	return _turn >= 14


func _pred_law_enacted(_response: Dictionary) -> bool:
	# SR-5r RF-4c: the laws card — a law is in force (the latch above).
	return _saw_law


func _pred_never(_response: Dictionary) -> bool:
	return false


# ── the Table lesson's predicates (S14d part 2; response fields ONLY) ───────

func _pred_table_mounted(response: Dictionary) -> bool:
	# Card II: the settlement table is on the screen (the door's reply).
	var dialogue = response.get("diplomatic_dialogue")
	return typeof(dialogue) == TYPE_DICTIONARY and str(dialogue.get("type", "")) == "settlement_confirm"


func _proposal_sent(response: Dictionary, court: String) -> bool:
	# The send's reply carries `proposal_result {target_nation, outcome: PENDING}`
	# — the structured mark of Talleyrand's departure (the `diplomatic_
	# proposal_sent` event is logged, not shipped on the reply). The board
	# sends one proposal to each court, so the court names the act.
	var result = response.get("proposal_result")
	if typeof(result) != TYPE_DICTIONARY:
		return false
	return str(result.get("target_nation", "")) == court \
		and str(result.get("outcome", "")) == "PENDING"


func _treaty_signed(response: Dictionary, court: String, kind: String) -> bool:
	# The morning's reply carries `events[] {type: diplomatic_treaty_signed,
	# target, treaty_type, message: "Treaty signed: At War → Peace with
	# Austria."}` — the court and the kind are read structurally, the
	# message only as the fallback for an older payload.
	var events = response.get("events")
	if not (events is Array):
		return false
	for e in events:
		if not (e is Dictionary) or str(e.get("type", "")) != "diplomatic_treaty_signed":
			continue
		if str(e.get("target", "")) != court and str(e.get("message", "")).find(court) < 0:
			continue
		if str(e.get("treaty_type", "")).to_lower().begins_with(kind.to_lower()) \
				or str(e.get("message", "")).to_lower().find(kind.to_lower()) >= 0:
			return true
	return false


func _pred_austria_peace_sent(response: Dictionary) -> bool:
	return _proposal_sent(response, "Austria")


func _pred_austria_peace_signed(response: Dictionary) -> bool:
	return _treaty_signed(response, "Austria", "peace")


func _pred_bavaria_vassal_sent(response: Dictionary) -> bool:
	return _proposal_sent(response, "Bavaria")


func _pred_bavaria_vassal_signed(response: Dictionary) -> bool:
	return _treaty_signed(response, "Bavaria", "vassal")
