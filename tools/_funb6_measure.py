"""Row FUN, Session FUN-B6 - the decisive blow, the general, and Ulm: THE MEASURE
(December 6-7, 2026).

The user, December 6: "is the system fun do you feel like you can have an
austerlitz or good strategic win". FUN-B5 answered by measure: no Austerlitz
(the best plan 1.6 to 1, the Allies never give way), the hand mostly loses,
every general fights alike, Ulm is handed over. The plan he approved in Plan
Mode that day - R1 "the decisive blow", R2 "the general is the man", R3 "earn
Ulm", and a smaller share for each further gun corps at one edge - wrote every
mark below before any data; this tool reads them. A mark that is missed is said
as missed, with its table. A rule that misses its point or breaks a guard after
tuning on dice 0-11 is taken out, code and switch.

THE OUTCOME (December 7). Read on the tree AS BUILT - every rule up on ALL; the
records `tools/_funb6_<stage>_2026_12_06.json` (BUILT below), each tuned value
under its own key:
    R1     MISSED. As built (LINE_SHOCK 20) the Allies never gave way under the
           best hand (0 of 20 on both boards; the best over the marshal's own
           x1.230 on board A), and where France gave way to a broken line the best
           hand kept it on the field in 0 of 35. Tuned on dice 0-11: LINE_SHOCK 40
           and 60 still missed the point; 80 met it on board A (20 of 20, x1.556)
           and broke the answered guard (38 of 154). Taken out.
    R2     MISSED (a): the poor leads left x0.998 what the able left (x1.10 asked);
           EYE up alone x0.9965, and x0.9965 at EYE_LATE 4. Taken out.
    R3     MISSED: arm F still caught Mack STRAIGHT AT HIM in 4 seeds of 7 (5 with
           R3 up alone; at most 1 asked); arm A in 6 of 7, and A TURN AHEAD caught
           the Archduke Charles in 7 of 7 (at most 2 asked). Taken out: the
           straight attack keeps taking Mack.
    SHARE  MET at SHARE_STEP 0.25 - picked on dice 0-11 (0.5 as built and 0.35
           missed there), judged on dice 20-39, both sides. Kept.
    SCREEN R3's sibling sweep (a defect of FUN-B5's), kept with its own switch.
    RIDERS The chase line's sibling sweep (a defect of FUN-B1's), built AFTER
           this measure with its own switch: words only - no figure, block or
           event moves (`tests/test_funb6_a_further_gun_corps.py`,
           `test_words_only`), so no reading here moves with it. The records
           below were made before it; a re-run raises it on ALL and holds it
           down on B5.
    GAVEWAY RIDERS's sibling sweep, found pressing the real game (a defect
           older than the field), built after this measure with its own switch:
           words only - the day's sentence, never a figure, flag or event
           (`tests/test_funb6_the_day_says_who_gave_way.py`, `test_words_only`).
           Raised on ALL and held down on B5 the same way.
  The arms that raised the rules taken out (R1, R1-W, R1-L, R1-C, R2, R3) went
  with their code; their readings stand in the BUILT records under those names.
  On the tree AS IT SHIPS every stage writes this DAY's records and ALL is SHARE
  and SCREEN up: the band, FUN-B1's two rules, SHARE's point, Austerlitz and the
  Ulm boards are read again there, and `--verdict` reads both.

THE ARMS - the rows of `tests/_funb6_seams.py` held DOWN, in every process the
measure starts (`tools/_funb6_arm/sitecustomize.py`; the band through the
driver's own `--seam`):
    ALL    nothing down: the tree as it ships. EVERY MARK IS JUDGED ON ALL.
    B5     every row down: FUN-B5's battle and map (the "before" of each reading).
    SHARE  SHARE up alone.
    A      R3's arm A, measured because arm F missed (the plan: "If F misses, arm
           A is measured and ships if it meets them"): every row down, as B5, and
           Austria holds Munich at the start - the 1805 scenario's own
           `region_overrides` block (DEF-6) given Munich, held by Austria with no
           garrison, in the processes the measure starts only
           (`tools/_funb6_arm/sitecustomize.py`, FUNB6_MUNICH). Measured on ULM
           first: no game switch is built for a rule that misses.
  On the tree as built the arms were also R1 (WEIGHT, LINE and CHASE up, the rest
  down), R1-W, R1-L and R1-C (R1 with that one piece down: each piece's share),
  R2 (EYE up alone) and R3 (WAYHOME, TOLD and SCREEN up), each told beside ALL so
  that a miss on ALL could be laid at a rule's door. On the tree as it ships
  nothing writes a broken line's hour, a haul or a late reading, so the readings
  below that count them read 0 there.

THE BOARDS
    KEPT        the battles of fourteen fresh forty-turn campaigns (the seven seeds
                x the two plays) played on ALL (`--harvest`: the harvest's own child,
                as `tools/_funb5_austerlitz.py --captures` runs it, which keeps every
                field battle's inputs and every corps taken or destroyed). France's
                pitched battles and the courts', up to 24 each, taken as FUN-B5's
                tens take them.
    AUSTERLITZ  boards A and B as FUN-B5 laid them (its sizes, five layings each,
                the seeds tried in its order), laid afresh on ALL (`--lay`).
    ULM         FUN-B5's Ulm boards (its D5): the opening as booted on the seven
                seeds; STRAIGHT AT HIM, ROUND HIM, A TURN AHEAD, and A TURN AHEAD
                with the Archduke Charles in Mack's place.
  A best hand is CHOSEN on dice 0-11 and SCORED on dice 20-39 (FUN-B5's menu,
  `tools/_funb5_depth.py`); a recipe is read on dice 0-39 (no pick is made).
  "Average" over battles or layings is the geometric mean, as FUN-B5's tools read.

R1 - THE DECISIVE BLOW
  POINT  (a) IT CAN BE WON BIG. Under the best hand of France's whole menu the
             Allied army gives way in at least 12 fights of 20 (scored dice, over
             the layings), on board A or on board B.
         (b) THE PLAN MADE IT. On that same board the best hand is worth at least
             x1.25 the marshal's own play (the geometric mean over the layings).
  GUARDS NO NEW RECIPE. On France's KEPT battles, dice 0-39, no fixed recipe is
             worth more than x1.10 the marshal's own (geometric mean) or turns more
             than 2 battles in 10 (the enemy's army gives way in more than half the
             dice under it and not under the marshal's own). The recipes: FUN-B5's
             seventeen (its D2) and four combined - at the first stop the Guard, the
             reserve and the guns massed on the centre (as many of the three as the
             points afford, in that order), then the lead; the same on the left; on
             the right; and the plan's weight on the centre (attack) with the same
             three words on the centre at the first stop.
         THE BLOW CAN BE ANSWERED. Over France's KEPT battles and the AUSTERLITZ
             layings, on the scored dice: of the fights in which France's army gives
             way with its line broken (its centre or a second part lost) under the
             marshal's own play, the best hand keeps it on the field (it does not
             give way) in at least half. (None such: the guard is not tested, and is
             said so.)
         NO WILD SWINGS. On France's KEPT battles the best hand is worth at most
             x1.25 the marshal's own (geometric mean).
  TOLD   the exchange at Austerlitz (history about 3 to 1; FUN-B5's old mark 2.0);
         whether one plan or one first word is the best card's in more than 6
         battles of 10 (France's KEPT); whether the card picked on dice 0-11 stands
         in the best third of that battle's cards on dice 20-39 (FUN-B5's D1 (c));
         each piece's share (R1 against R1-W, R1-L and R1-C on the AUSTERLITZ
         layings).

R2 - THE GENERAL IS THE MAN
  THE BEST A GENERAL CAN DO: FUN-B5's menu cut to no plan and at most one word a
  stop - the card's places exchanged (no plan), his gun corps placed, and at each
  stop no word or ONE word (the attacker: or the attack broken off), then the
  lead. ON THE TABLE: that best (chosen, then scored) over the lead's own play
  (the day left wholly to him), scored. Read on the KEPT battles of both sides
  (France's and the courts'), each lead by his tactical skill as the battle's row
  carries it (the 1805 file's where it does not): ABLE 6 or more, POOR 4 or less.
  POINT  (a) THE POOR LEAVE MORE. What the poor leads leave on the table
             (geometric mean) is at least x1.10 what the able leads leave.
         (b) THE ABLE PLAY WELL. What the able leads leave is at most x1.075.
  TOLD   how often the battle names a late reading under the lead's own play (dice
         0-11), for poor, middling and able leads; FUN-B5's D3 (b) on the whole menu,
         (c) and (d), against FUN-B5's own marks; the courts' battles alone beside.

R3 - EARN ULM (on ULM, by FUN-B5's own D5 reader and figures)
  POINT  GOING ROUND WINS WHAT THE STRAIGHT ATTACK DOES NOT. Mack is caught in at
             least 4 seeds of 7 ROUND HIM and in at most 1 of 7 STRAIGHT AT HIM
             (FUN-B5: 7 and 6).
  GUARDS AT NO GREATER PRICE. France loses at most x1.10 as many men ROUND HIM as
             STRAIGHT AT HIM (the sums over the seeds).
         THE ABLE GENERAL IS NOT CAUGHT SO. A TURN AHEAD catches the Archduke
             Charles in at most 2 seeds of 7, and Mack in at least 4 of 7.
         THE OPENING HOLDS. On the three forty-turn runs of the band (below),
             Bavaria at turn 10 is at war with Austria and allied to France.
             (READ DECEMBER 6, BEFORE ANY FUN-B6 DATA, AS THIS TOOL WAS WRITTEN:
             on FUN-B5's own nine band runs - every arm - Austria has made peace
             with France and with Bavaria by turn 10 in all nine, and Bavaria is
             allied to France in all nine. As written the guard cannot be met with
             no rule changed at all. So it is read as written, and told; and as
             what it was for, and judged: Bavaria's two standings at turn 10 - with
             Austria, with France - are those of FUN-B5's ALL arm on each of the
             three runs.)
  TOLD   how many corps were taken or destroyed in the fourteen KEPT campaigns,
         whose and by whom (FUN-B5's count beside it); how often ROUND HIM takes
         him in turn 1 itself.

THE GUN CORPS' SHARE (SHARE)
  POINT  FUN-B5's C3 read again: a second gun corps at a side's own edge adds less
         than the first (two against one below one against none, geometric mean,
         dice 0-39), on France's KEPT battles and on the courts'.

FOR EVERY RULE (on ALL)
  THE BAND. France's provinces at turn 40 on the three commanded runs (`score_run`
         CMD-H / CMD-A / CMD-M, as FUN-B5's band tool plays them): 23 to 28 each.
  THE SWITCHES. Every switch down is FUN-B5 board for board - `tools/_funb6_
         fingerprint.py --check` and `tools/_funb6_road.py --check` (not this tool).
  FUN-B1'S TWO RULES on the KEPT battles: each side's win rate within 5 points of
         the game's throw in every odds band and the losses within FUN-B1's share
         (FUN-B1's own judge, the hand laid aside), the losses read on the day's
         fighting BEFORE the chase (the chase told on its own); and the army shown
         giving way is the game's in every battle (FUN-B1's agreement, the real
         attack road).
  THE WORDS (not this tool): three fresh readers, 5 of 6 each.

TUNING: a figure (`--set NAME=value,...`, e.g. SHARE_STEP=0.25) may be tuned where
a point is missed; a value is picked on the readings of dice 0-11 (every table
carries them) and judged on dice 20-39.

    .venv/Scripts/python.exe tools/_funb6_measure.py --probe [--arms ALL,B5,SHARE,A]
    .venv/Scripts/python.exe tools/_funb6_measure.py --harvest [--jobs 7]
    .venv/Scripts/python.exe tools/_funb6_measure.py --lay [--jobs 7]
    .venv/Scripts/python.exe tools/_funb6_measure.py --austerlitz [--arms ALL,B5] [--jobs 10]
    .venv/Scripts/python.exe tools/_funb6_measure.py --kept [--arms ALL,SHARE,B5] [--jobs 12]
    .venv/Scripts/python.exe tools/_funb6_measure.py --ulm [--arms ALL,B5] [--answer-captures] [--jobs 7]
    .venv/Scripts/python.exe tools/_funb6_measure.py --band [--arms ALL] [--jobs 3]
    .venv/Scripts/python.exe tools/_funb6_measure.py --rules [--fights 5] [--jobs 8]
    .venv/Scripts/python.exe tools/_funb6_measure.py --verdict

THIS PARENT RUNS PLAIN (never `-X utf8`), with `INK_IRON_FIELD`,
`INK_IRON_GUN_CORPS` and `INK_IRON_RETREAT_COVER` unset.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import json
import os
import pathlib
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
for _path in (str(ROOT), str(ROOT / "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import _funb5_austerlitz as A5  # noqa: E402
import _funb5_depth as D  # noqa: E402
import _funb5_measure as M5  # noqa: E402

SIDES, PARTS = M5.SIDES, M5.PARTS
CHOSEN, SCORED, EVERY = D.CHOSEN, D.SCORED, D.EVERY
SEEDS = A5.SEEDS
PLAYS = ("commanded", "ambient")
ARM_DIR = ROOT / "tools" / "_funb6_arm"
# the tree as it ships (SHARE and SCREEN up on ALL): every stage writes this DAY's records and runs
RUNS = ROOT / "tools" / "playtest_runs" / "funb6_shipped" / "measure"
RUNS_A = ROOT / "tools" / "playtest_runs" / "funb6_shipped" / "austerlitz"
RUNS_U = ROOT / "tools" / "playtest_runs" / "funb6_shipped" / "ulm"
RUNS_B = ROOT / "tools" / "playtest_runs" / "funb6_shipped" / "band"
DAY = "2026_12_07"
# the tree as built (every rule up on ALL): the records R1, R2 and R3 were judged on and taken out by
BUILT_DAY = "2026_12_06"
_STAGES = ("taken", "austerlitz", "kept", "ulm", "band", "rules", "verdict")
REC = {name: ROOT / "tools" / f"_funb6_{name}_{DAY}.json" for name in _STAGES}
BUILT = {name: ROOT / "tools" / f"_funb6_{name}_{BUILT_DAY}.json" for name in _STAGES}
TREE = "the tree as it ships: SHARE and SCREEN up on ALL (R1, R2 and R3 taken out, December 7)"
FUNB5_DAY = "2026_12_06"
FUNB5 = {"austerlitz": ROOT / "tools" / f"_funb5_austerlitz_{FUNB5_DAY}_final.json",
         "taken": ROOT / "tools" / f"_funb5_taken_{FUNB5_DAY}_final.json",
         "ulm": ROOT / "tools" / f"_funb5_ulm_{FUNB5_DAY}_final.json",
         "band_runs": ROOT / "tools" / "playtest_runs" / "funb5_band" / "ALL"}

ROWS = ("SHARE", "SCREEN", "RIDERS", "GAVEWAY")
FIELD_SEAMS = {"SHARE": "a_further_gun_corps_tells_less", "RIDERS": "the_chase_names_its_horse"}
COMBAT_SEAMS = {"GAVEWAY": "the_day_says_who_gave_way"}
ARMS = {
    "ALL": (),
    "B5": ROWS,
    "SHARE": ("SCREEN", "RIDERS", "GAVEWAY"),
    "A": ROWS,
}
# the arms that boot the 1805 scenario with Munich held (R3's arm A)
ARM_MUNICH = {"A": "Austria"}
# the tree as built's arms, gone with the rules they raised (their readings stand in BUILT)
TAKEN_OUT_ARMS = ("R1", "R1-W", "R1-L", "R1-C", "R2", "R3")

# the marks (the docstring's, as figures)
R1A_GAVE_OF_20, R1B_X = 12.0, 1.25
R1_RECIPE_X, R1_RECIPE_TURNED_OF_TEN = 1.10, 2
R1_ANSWERED_SHARE = 0.5
R1_SWING_X = 1.25
R1_TOLD_ONE_CARD_OF_TEN = 6
R2_POOR_X, R2_ABLE_X = 1.10, 1.075
ABLE, POOR = D.ABLE, D.POOR
R3_ROUND, R3_STRAIGHT, R3_PRICE_X, R3_ABLE, R3_POOR = A5.D5A_ROUND, A5.D5A_STRAIGHT, A5.D5B_X, A5.D5C_ABLE, A5.D5C_POOR
BAND = (23, 28)
BAND_ARMS = ("CMD-H", "CMD-A", "CMD-M")
COMBINED = ("guard", "reserve", "guns")


# ═══ the arms ════════════════════════════════════════════════════════════════

def arm_env(arm: str, sets: str = "") -> dict:
    """The environment a process of this arm starts in (the hook holds its rows down)."""
    env = dict(os.environ)
    for key in ("INK_IRON_RETREAT_COVER", "FUNB6_DOWN", "FUNB6_SET", "FUNB6_MUNICH"):
        env.pop(key, None)
    env["FUNB6_DOWN"] = ",".join(ARMS[arm])
    if arm in ARM_MUNICH:
        env["FUNB6_MUNICH"] = ARM_MUNICH[arm]
    env["FUNB6_ROOT"] = str(ROOT)
    if sets:
        env["FUNB6_SET"] = sets
    paths = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and p != str(ARM_DIR)]
    env["PYTHONPATH"] = os.pathsep.join([str(ARM_DIR)] + paths)
    return env


@contextlib.contextmanager
def arm_environ(arm: str, sets: str = ""):
    """This parent's environment set to the arm's while its processes start (they inherit it).
    The arm's environment is read BEFORE the parent's is cleared: read after, it was built on
    nothing, and every child started with no PATH and no SYSTEMROOT (December 7: the harvest and
    the layings died on `import _overlapped`, WinError 10106)."""
    saved = dict(os.environ)
    wanted = arm_env(arm, sets)
    os.environ.clear()
    os.environ.update(wanted)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def seams_now() -> dict:
    """{row: up?} as THIS process reads them (every worker's result carries it: the arm, proved)."""
    from backend.game_logic import battle_field as bf
    from backend.game_logic import combat as cb
    out = {row: bool(getattr(bf, name)()) for row, name in FIELD_SEAMS.items()}
    out.update({row: bool(getattr(cb, name)()) for row, name in COMBAT_SEAMS.items()})
    out["SCREEN"] = os.environ.get("INK_IRON_RETREAT_COVER", "") != "0"
    return out


def figures_now() -> dict:
    from backend.game_logic import battle_field as bf
    return {name: getattr(bf, name) for name in ("SHARE_STEP", "EDGE_SHARE") if hasattr(bf, name)}


def _want(arm: str) -> dict:
    return {row: row not in ARMS[arm] for row in ROWS}


def probe(arms, sets: str) -> int:
    """Prove each arm takes hold in a fresh process (the hook, the environment, the module)."""
    code = ("import json,os;from backend.game_logic import battle_field as bf;"
            "from backend.game_logic import combat as cb;"
            "from backend.models import world_state as ws;"
            f"print(json.dumps({{r: bool(getattr(bf, n)()) for r, n in {FIELD_SEAMS!r}.items()}}"
            f" | {{r: bool(getattr(cb, n)()) for r, n in {COMBAT_SEAMS!r}.items()}}"
            " | {'SCREEN': ws.only_a_corps_covers_a_retreat(), 'SHARE_STEP': bf.SHARE_STEP}))")
    ok = True
    for arm in arms:
        done = subprocess.run([sys.executable, "-c", code], env=arm_env(arm, sets), cwd=str(ROOT),
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        line = (done.stdout or "").strip().splitlines()[-1:] or [done.stderr[-300:]]
        try:
            got = json.loads(line[0])
        except ValueError:
            print(f"  {arm:6} FAILED: {line[0]}")
            ok = False
            continue
        held = {row: got[row] for row in ROWS}
        right = held == _want(arm)
        ok = ok and right
        print(f"  {arm:6} {'as the arm wants' if right else 'NOT AS THE ARM WANTS'}: "
              + " ".join(f"{row}={'up' if up else 'down'}" for row, up in held.items())
              + f"  SHARE_STEP {got['SHARE_STEP']}")
    return 0 if ok else 1


def _check_parent() -> None:
    for key in ("INK_IRON_FIELD", "INK_IRON_GUN_CORPS", "INK_IRON_RETREAT_COVER"):
        if os.environ.get(key, "") == "0":
            raise SystemExit(f"[funb6] {key}=0 is set: run this parent plain")
    if os.environ.get("FUNB6_DOWN") or os.environ.get("FUNB6_SET"):
        raise SystemExit("[funb6] FUNB6_DOWN / FUNB6_SET is set in the parent: run it plain")


def _geo(values) -> float:
    values = list(values)
    return M5.geo(values) if values else 0.0


def _write(path: pathlib.Path, data: dict) -> None:
    if path.name.endswith(f"_{DAY}.json"):
        data = dict(data, _tree=TREE)
    text = json.dumps(data, indent=1)
    if len(text) > 200_000:
        text = json.dumps(data, separators=(",", ":"))       # (a big record - every battle's rows - is written compact)
    path.write_text(text + "\n", encoding="utf-8")
    print(f"written: {path}")


def _load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# ═══ one battle, read (a pool worker) ════════════════════════════════════════

def dice_of(bf, cb, B1, alt, hand, dice_range, side, faults) -> list:
    """Per die: who gave way, each side's line broken (the hour, 0: not), each side's
    haul, our losses and his, and whether this side's lead read the field late."""
    foe = SIDES[1 - SIDES.index(side)]
    out = []
    for dice in dice_range:
        fought = M5.fight(bf, cb, B1, alt, hand, dice, side, faults)
        record = fought["record"]
        late = any(e.get("t") == "late" and e.get("side") == side
                   for hour in record.get("timeline") or [] for e in hour.get("events") or [])
        out.append({"gave": str(record.get("gave_way") or ""),
                    "broken": [int(h) for h in (fought.get("broken") or [0, 0])],
                    "hauled": [int(h) for h in (fought.get("hauled") or [0, 0])],
                    "ours": int(fought[side]), "his": int(fought[foe]), "late": bool(late)})
    return out


def general_words(bf, cb, B1, B2, alt, card, side, faults) -> list:
    """FUN-B5's words layer (`_funb5_depth.words_layer`) cut to what a general left to
    himself may say: at each stop no word or ONE word (the attacker: or the attack broken
    off), then the lead. [(got on the chosen dice, said, hand)]."""
    out = []
    sets = D.offered(bf, cb, B1, B2, alt, D.card_hand(card, words=[]), side, faults)
    if sets is None:
        return out
    firsts = []
    for one in [s for s in sets if len(s) <= 1] + ([None] if side == "attacker" else []):
        hand = D.card_hand(card, **D.first_hand(one))
        got = D.read2(bf, cb, B1, alt, hand, CHOSEN, side, faults)
        out.append((got, f"stop 1: {D.set_said(one)}; then the lead", hand))
        if one is not None:
            firsts.append((got["exchange"], one))
    firsts.sort(key=lambda item: -item[0])
    tried = [one for _g, one in firsts[:D.BEST_FIRST]]
    if [] not in tried:
        tried.append([])
    for one in tried:
        head = [[1, w, p] for w, p in one] + [[1, "stand", ""]]
        more = D.offered(bf, cb, B1, B2, alt, D.card_hand(card, words=head), side, faults)
        if more is None:
            continue
        for two in [s for s in more if len(s) <= 1] + ([None] if side == "attacker" else []):
            words = head + ([[2, "break_off", ""]] if two is None
                            else [[2, w, p] for w, p in two] + [[2, "stand", ""]])
            hand = D.card_hand(card, words=words, final=True)
            got = D.read2(bf, cb, B1, alt, hand, CHOSEN, side, faults)
            out.append((got, f"stop 1: {D.set_said(one)}; stop 2: {D.set_said(two)}", hand))
    return out


def recipe_all(bf, cb, B1, alt, side, faults, wanted: list, plan: dict = None) -> dict:
    """A combined recipe: the lead's own card (with `plan`, when given); at the first stop
    every one of `wanted` ([word, part], in order) the field offers and the points still
    afford, then the lead. No stop: the day is the lead's (under the plan)."""
    head = {"ask": True}
    head.update(plan or {})
    got = M5._offered(bf, cb, B1, alt, dict(head, words=[]), side, faults)
    if not got["halted"]:
        return dict(head, leave=1)
    offer = got["hand"].get("offer") or []
    ok = {(o["word"], o["part"]) for o in offer if o.get("ok")}
    prices = {(o["word"], o["part"]): int(o.get("price") or 0) for o in offer}
    purse = int(got["hand"]["points"][side][0])
    words = []
    for word, part in wanted:
        price = prices.get((word, part), 0)
        if (word, part) in ok and price <= purse:
            words.append([1, word, part])
            purse -= price
    return dict(head, leave=3, words=words + [[1, "stand", ""]])


def _lead_skill(row, side: str, skills: dict):
    lead = M5.lead_of(row["setup"][side])
    skill = lead.get("skill")
    if isinstance(skill, int) and not isinstance(skill, bool):
        return int(skill)
    return skills.get(str(lead.get("name")))


def one_battle(job) -> dict:
    """FUN-B5's reading of one battle (`_funb5_depth.one_depth`: the same menu, the same dice)
    and FUN-B6's beside it: the best hand kept to be fought die by die, the general's menu,
    the combined recipes, the late readings, the gun corps' ladder."""
    row, side, who, opts = job
    bf, cb, B1, B2 = M5._modules()
    began = time.time()
    faults = M5.Faults()
    foe = SIDES[1 - SIDES.index(side)]
    index = SIDES.index(side)
    base = M5.arrange(row, side)
    left = {"ask": True, "leave": 1}
    own_card = {"seats": {}, "weight": "", "mode": ""}

    def alt_of(place):
        return M5.arrange(row, side, place) if place else base

    own_c = D.read2(bf, cb, B1, base, None, CHOSEN, side, faults)
    own_s = D.read2(bf, cb, B1, base, None, SCORED, side, faults)
    menu = [(own_c, "own", "own", None, None)]          # (chosen, said, layer, place, hand)

    # the card
    seats = D.filled_in(bf, cb, B1, base, side, faults)
    cards = D.cards_of(row, side, seats)
    by_card = []
    for card in cards:
        hand = D.card_hand(card, leave=1)
        got = D.read2(bf, cb, B1, base, hand, CHOSEN, side, faults)
        by_card.append((got, card, hand))
        menu.append((got, D.card_said(card) + " left to the lead", "card", None, hand))
    by_card.sort(key=lambda item: -item[0]["exchange"])
    rank = None
    if len(by_card) >= D.D1C_CARDS:
        scored_cards = [D.read2(bf, cb, B1, base, hand, SCORED, side, faults)["exchange"] for _g, _c, hand in by_card]
        better = sum(1 for value in scored_cards if value > scored_cards[0] * (1.0 + 1e-9))
        rank = (better + 1) / float(len(scored_cards))

    # the guns' place
    by_place = []
    for place in M5.arrangements(row, side):
        got = D.read2(bf, cb, B1, alt_of(place), left, CHOSEN, side, faults)
        by_place.append((got, place))
        menu.append((got, f"guns {place}, left to the lead", "guns", place, left))
    by_place.sort(key=lambda item: -item[0]["exchange"])

    # the words, the lead's own card
    words = D.words_layer(bf, cb, B1, B2, base, own_card, side, faults, 1.0, D.BEST_FIRST)
    for got, said, hand in words:
        menu.append((got, said, "words", None, hand))
    firsts = [(got, said) for got, said, _h in words if said.endswith("then the lead") and "break off" not in said]
    firsts.sort(key=lambda item: -item[0]["exchange"])
    best_first = firsts[0][1].replace("stop 1: ", "").replace("; then the lead", "") if firsts else ""

    # together: the best
    best_place = by_place[0][1] if by_place else None
    alt_best = alt_of(best_place)
    for _got, card, _hand in by_card[:D.TOGETHER_CARDS]:
        for got, said, hand in D.words_layer(bf, cb, B1, B2, alt_best, card, side, faults, 1.0, D.TOGETHER_FIRST):
            menu.append((got, f"{D.card_said(card)} guns {best_place}; {said}", "together", best_place, hand))
    if best_place:
        for got, said, hand in D.words_layer(bf, cb, B1, B2, alt_best, own_card, side, faults, 1.0,
                                             D.TOGETHER_FIRST):
            menu.append((got, f"guns {best_place}; {said}", "together", best_place, hand))

    def scored(item) -> dict:
        _got, _said, _layer, place, hand = item
        if hand is None and place is None:
            return own_s
        return D.read2(bf, cb, B1, alt_of(place), hand, SCORED, side, faults)

    best = max(menu, key=lambda item: item[0]["exchange"])
    worst = min(menu, key=lambda item: item[0]["exchange"])
    best_s, worst_s = scored(best), scored(worst)

    # the best hand and the marshal's own, die by die (the blow, answered)
    own_dice = dice_of(bf, cb, B1, base, None, SCORED, side, faults)
    best_dice = own_dice if best[4] is None and best[3] is None else dice_of(
        bf, cb, B1, alt_of(best[3]), best[4], SCORED, side, faults)
    broke = [i for i, d in enumerate(own_dice) if d["gave"] == side and d["broken"][index] > 0]
    kept_on = sum(1 for i in broke if best_dice[i]["gave"] != side)

    # the lead's own play on the chosen dice: his late readings; and (D3 (d)) his first stop
    sent, reached, said_kinds, late_fights = 0, 0, collections.Counter(), 0
    for dice in CHOSEN:
        fought = M5.fight(bf, cb, B1, base, None, dice, side, faults)
        record = fought["record"]
        timeline = record.get("timeline") or []
        late_fights += any(e.get("t") == "late" and e.get("side") == side
                           for hour in timeline for e in hour.get("events") or [])
        stops = (record.get("hand") or {}).get("stops") or []
        if not stops or len(timeline) < int(stops[0]):
            continue
        reached += 1
        mine = [w for w in (record.get("hand") or {}).get("said") or []
                if w.get("side") == side and int(w.get("hour") or 0) == int(stops[0])]
        for w in mine:
            said_kinds[str(w.get("word"))] += 1
        sent += any(str(w.get("word")) in D.SENDS for w in mine)

    setup = row["setup"]
    lead = M5.lead_of(setup[side])
    out = {
        "battle": row["_id"], "who": who, "field": str(setup.get("region")), "side": side,
        "lead": str(lead.get("name")), "nation": str(lead.get("nation")), "nature": str(lead.get("nature")),
        "skill": _lead_skill(row, side, opts.get("skills") or {}),
        "enemy": str(M5.lead_of(setup[foe]).get("name")),
        "men": [int(row["bodies"][0]), int(row["bodies"][1])],
        "odds": round(row["strength"][0] / max(row["strength"][1], 1e-9), 3),
        "corps": len(setup[side]), "gun_corps": bool(M5.has_gun_corps(row, side)),
        "hands": len(menu), "cards": len(cards),
        "own": D._brief(own_s), "own_chosen": D._brief(own_c),
        "best": dict(D._brief(best_s), said=best[1], layer=best[2], chosen=D._brief(best[0])),
        "worst": dict(D._brief(worst_s), said=worst[1], layer=worst[2]),
        "best_x_own": round(D._x(own_s, best_s), 4), "worst_x_own": round(D._x(own_s, worst_s), 4),
        "best_x_worst": round(D._x(worst_s, best_s), 4),
        "best_x_own_chosen": round(D._x(own_c, best[0]), 4),
        "turned": D._turned(own_s, best_s), "decides": D._turned(worst_s, best_s),
        "best_plan": D.plan_said(by_card[0][1]) if by_card else "", "best_first": best_first,
        "card_rank": None if rank is None else round(rank, 4),
        "blow": {"broke": len(broke), "kept_on": kept_on,
                 "own_foe_broken": sum(1 for d in own_dice if d["broken"][1 - index] > 0),
                 "best_foe_broken": sum(1 for d in best_dice if d["broken"][1 - index] > 0),
                 "own_foe_hauled": sum(d["hauled"][1 - index] for d in own_dice),
                 "best_foe_hauled": sum(d["hauled"][1 - index] for d in best_dice),
                 "of": len(own_dice)},
        "first_stop": {"reached": reached, "sent": sent, "said": dict(said_kinds)},
        "late_fights": late_fights, "late_of": len(CHOSEN),
        "trade": False, "layers": {}, "recipes": {},
    }

    if opts.get("general"):
        # THE BEST A GENERAL CAN DO: no plan, at most one word a stop
        gmenu = [menu[0]]
        plain_cards = [(got, card, hand) for got, card, hand in by_card if not card.get("weight")]
        gmenu += [(got, D.card_said(card) + " left to the lead", "card", None, hand) for got, card, hand in plain_cards]
        gmenu += [item for item in menu if item[2] == "guns"]
        for got, said, hand in general_words(bf, cb, B1, B2, base, own_card, side, faults):
            gmenu.append((got, said, "words", None, hand))
        for _got, card, _hand in plain_cards[:D.TOGETHER_CARDS]:
            for got, said, hand in general_words(bf, cb, B1, B2, alt_best, card, side, faults):
                gmenu.append((got, f"{D.card_said(card)} guns {best_place}; {said}", "together", best_place, hand))
        if best_place:
            for got, said, hand in general_words(bf, cb, B1, B2, alt_best, own_card, side, faults):
                gmenu.append((got, f"guns {best_place}; {said}", "together", best_place, hand))
        gbest = max(gmenu, key=lambda item: item[0]["exchange"])
        gbest_s = scored(gbest)
        out["general"] = {"best": dict(D._brief(gbest_s), said=gbest[1], layer=gbest[2]),
                          "x_own": round(D._x(own_s, gbest_s), 4),
                          "x_own_chosen": round(D._x(own_c, gbest[0]), 4), "hands": len(gmenu)}

    if opts.get("recipes"):
        own_all = D.read2(bf, cb, B1, base, None, EVERY, side, faults)

        def recipe(name: str, hand, place=None) -> None:
            got = D.read2(bf, cb, B1, alt_of(place), hand, EVERY, side, faults)
            out["recipes"][name] = {"x": round(D._x(own_all, got), 4), "turned": D._turned(own_all, got),
                                    "exchange": round(got["exchange"], 4), "gave": got["gave"],
                                    "own_gave": got["own_gave"]}

        for part in PARTS:
            for mode in ("attack", "receive"):
                recipe(f"plan: weight {part}, {mode}", {"ask": True, "weight": part, "mode": mode, "leave": 1})
        for name, wanted in (("first: reserve centre", [["reserve", "centre"]]),
                             ("first: Guard centre (else reserve)", [["guard", "centre"], ["reserve", "centre"]]),
                             ("first: horse centre", [["horse", "centre"]]),
                             ("first: guns massed centre", [["guns", "centre"]]),
                             ("first: centre holds", [["hold", "centre"]]),
                             ("first: centre gives ground", [["back", "centre"]])):
            recipe(name, D.recipe_first(bf, cb, B1, B2, base, side, faults, wanted))
        recipe("silent: no word at either stop", {"ask": True, "final": True,
                                                  "words": [[1, "stand", ""], [2, "stand", ""]]})
        where = M5.places_of(row, side)
        if where:
            for part in PARTS:
                recipe(f"guns: every gun corps behind the {part}", left, {name: part for name in where})
        if side == "attacker":
            recipe("break: break off at the first stop", {"ask": True, "final": True,
                                                          "words": [[1, "break_off", ""]]})
        # FUN-B6's four combined recipes
        for part in PARTS:
            recipe(f"combined: Guard, reserve and guns on the {part} at the first stop",
                   recipe_all(bf, cb, B1, base, side, faults, [[w, part] for w in COMBINED]))
        recipe("combined: weight centre (attack) with Guard, reserve and guns on the centre",
               recipe_all(bf, cb, B1, base, side, faults, [[w, "centre"] for w in COMBINED],
                          plan={"weight": "centre", "mode": "attack"}))

    if opts.get("ladder"):
        # FUN-B5's C3: none, one, two gun corps at the side's own edge, dice 0-39
        # (and, for the tuning rule, the same ladder on dice 0-11 - where a figure is
        # picked - and on dice 20-39 - where it is judged: added December 7, before
        # any tuned value was read)
        nation = str(lead.get("nation"))
        ladder, ladder_c, ladder_s = [], [], []
        for many in (0, 1, 2):
            alt = json.loads(json.dumps(base))
            alt["setup"].setdefault("edge_guns", {})[side] = [M5._edge_gun(i, nation) for i in range(many)]
            if not alt["setup"]["edge_guns"][side]:
                alt["setup"]["edge_guns"].pop(side)
            if not alt["setup"]["edge_guns"]:
                alt["setup"].pop("edge_guns")
            ladder.append(M5.read(bf, cb, B1, alt, None, EVERY, side, faults))
            ladder_c.append(M5.read(bf, cb, B1, alt, None, CHOSEN, side, faults))
            ladder_s.append(M5.read(bf, cb, B1, alt, None, SCORED, side, faults))
        out["ladder"] = {"one_x_none": round(M5._x(ladder[0], ladder[1]), 4),
                         "two_x_one": round(M5._x(ladder[1], ladder[2]), 4),
                         "two_x_none": round(M5._x(ladder[0], ladder[2]), 4),
                         "chosen": {"one_x_none": round(M5._x(ladder_c[0], ladder_c[1]), 4),
                                    "two_x_one": round(M5._x(ladder_c[1], ladder_c[2]), 4)},
                         "scored": {"one_x_none": round(M5._x(ladder_s[0], ladder_s[1]), 4),
                                    "two_x_one": round(M5._x(ladder_s[1], ladder_s[2]), 4)}}

    out["seams"], out["figures"] = seams_now(), figures_now()
    out["faults"], out["seconds"] = faults.out(), round(time.time() - began, 1)
    return out


def _pool(arm: str, sets: str, jobs: int, work: list) -> list:
    with arm_environ(arm, sets):
        with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
            table = list(pool.map(one_battle, work))
    wrong = [r["battle"] for r in table if r["seams"] != _want(arm)]
    if wrong:
        raise SystemExit(f"[funb6] arm {arm}: the switches did not hold in {wrong[:5]}")
    return table


def _faults(table: list) -> dict:
    faults = M5.Faults()
    for r in table:
        faults.merge(r["faults"])
    return faults.out()


# ═══ the boards ══════════════════════════════════════════════════════════════

def kept_rows() -> list:
    """Every battle the fourteen KEPT campaigns fought, campaigns in the tools' order."""
    rows = []
    for play in PLAYS:
        for seed in SEEDS:
            path = RUNS / f"taken_{play}_{seed}.json"
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            for index, row in enumerate(data.get("battles") or []):
                row["_id"] = f"{play}_{seed}#{index}"
                row["_camp"] = f"{play}_{seed}"
                rows.append(row)
    return rows


def harvest(jobs: int) -> int:
    _check_parent()
    RUNS.mkdir(parents=True, exist_ok=True)
    with arm_environ("ALL"):
        code = A5.captures(RUNS, jobs, str(REC["taken"]), SEEDS, 40)
    data = _load(REC["taken"])
    data["_note"] = ("Row FUN, Session FUN-B6 - the fourteen KEPT campaigns (the seven seeds x the two plays, "
                     "forty turns) played on ALL, and the corps taken or destroyed in them: told, not judged "
                     "(tools/_funb6_measure.py). FUN-B5's count beside it: " + str(FUNB5["taken"].name))
    _write(REC["taken"], data)
    return code


def lay(jobs: int) -> int:
    """AUSTERLITZ: boards A and B laid afresh on ALL with FUN-B5's sizes."""
    _check_parent()
    RUNS_A.mkdir(parents=True, exist_ok=True)
    before = _load(FUNB5["austerlitz"])
    laid = []
    with arm_environ("ALL"):
        for which in ("A", "B"):
            sizes = before["boards"][which]["sizes"]
            print(f"\nBOARD {which}: FUN-B5's sizes {sizes}")
            for seed, row, _notes in A5.layings(which, sizes, RUNS_A, jobs):
                laid.append({"which": which, "seed": seed, "row": row})
    (RUNS_A / "layings.json").write_text(json.dumps(laid), encoding="utf-8")
    print(f"\n{len(laid)} layings: {[(l['which'], l['seed']) for l in laid]}")
    return 0 if laid else 1


# ═══ R1 on AUSTERLITZ ════════════════════════════════════════════════════════

def board_reading(rows: list) -> dict:
    n = len(rows)
    of = max(1, sum(r["best"]["of"] for r in rows))
    gave = 20.0 * sum(r["best"]["gave"] for r in rows) / of
    gave_c = 20.0 * sum(r["best"]["chosen"]["gave"] for r in rows) / max(1, sum(r["best"]["chosen"]["of"] for r in rows))
    own_gave = 20.0 * sum(r["own"]["gave"] for r in rows) / max(1, sum(r["own"]["of"] for r in rows))
    return {"layings": n,
            "own": {"gave_of_20": round(own_gave, 2),
                    "exchange": round(sum(r["own"]["exchange"] for r in rows) / n, 3),
                    "france_lost": int(sum(r["own"]["ours"] for r in rows) / n),
                    "allies_lost": int(sum(r["own"]["his"] for r in rows) / n)},
            "best": {"gave_of_20": round(gave, 2), "gave_of_20_chosen": round(gave_c, 2),
                     "exchange": round(sum(r["best"]["exchange"] for r in rows) / n, 3),
                     "france_lost": int(sum(r["best"]["ours"] for r in rows) / n),
                     "allies_lost": int(sum(r["best"]["his"] for r in rows) / n)},
            "best_x_own": round(_geo(r["best_x_own"] for r in rows), 4),
            "best_x_own_chosen": round(_geo(r["best_x_own_chosen"] for r in rows), 4),
            "said": [r["best"]["said"] for r in rows],
            "blow": {key: sum(r["blow"][key] for r in rows) for key in rows[0]["blow"]} if rows else {}}


def austerlitz(arms, jobs: int, sets: str) -> int:
    _check_parent()
    path = RUNS_A / "layings.json"
    if not path.exists():
        raise SystemExit("[funb6] no layings: run --lay first")
    laid = json.loads(path.read_text(encoding="utf-8"))
    skills = D.skills()
    work = [(l["row"], A5.BOARDS[l["which"]]["side"], l["which"], {"skills": skills}) for l in laid]
    record = _load(REC["austerlitz"]) or {"_note": "", "layings": [(l["which"], l["seed"]) for l in laid], "arms": {}}
    record["_note"] = ("Row FUN, Session FUN-B6 - R1 on the AUSTERLITZ boards (FUN-B5's A and B, laid afresh "
                       "on ALL), France's whole menu per arm: the marks are in tools/_funb6_measure.py's "
                       "docstring, written before the data.")
    for arm in arms:
        began = time.time()
        table = _pool(arm, sets, jobs, work)
        boards = {which: board_reading([r for r in table if r["who"] == which]) for which in ("A", "B")}
        record["arms"][arm + (f" [{sets}]" if sets else "")] = {
            "boards": boards, "battles": table, "faults": _faults(table), "seconds": round(time.time() - began)}
        print(f"\nAUSTERLITZ, arm {arm}{' ' + sets if sets else ''} ({time.time() - began:.0f} s)")
        for which, b in boards.items():
            print(f"  board {which}: own - the Allies give way {b['own']['gave_of_20']:.1f} of 20, exchange "
                  f"{b['own']['exchange']:.2f}; best - {b['best']['gave_of_20']:.1f} of 20 (chosen dice "
                  f"{b['best']['gave_of_20_chosen']:.1f}), exchange {b['best']['exchange']:.2f}, best over own "
                  f"x{b['best_x_own']:.3f} (chosen x{b['best_x_own_chosen']:.3f}); blow {b['blow']}")
        _write(REC["austerlitz"], record)
    return 0


# ═══ the KEPT battles: R1's guards, R2, SHARE ═════════════════════════════════

def kept(arms, jobs: int, sets: str, many: int) -> int:
    _check_parent()
    rows = kept_rows()
    if not rows:
        raise SystemExit("[funb6] no kept battles: run --harvest first")
    skills = D.skills()
    france = M5.the_ten(rows, D.want_france, many)
    courts = M5.the_ten(rows, D.want_courts, many)
    print(f"{len(rows)} battles kept; France's battles {len(france)}, the courts' {len(courts)}")
    work = ([(row, side, "france", {"general": True, "recipes": True, "ladder": True, "skills": skills})
             for row, side in france]
            + [(row, side, "courts", {"general": True, "recipes": False, "ladder": True, "skills": skills})
               for row, side in courts])
    record = _load(REC["kept"]) or {"arms": {}}
    record["_note"] = ("Row FUN, Session FUN-B6 - R1's guards, R2 and SHARE on the KEPT battles (fourteen "
                       "campaigns played on ALL), per arm: the marks are in tools/_funb6_measure.py's "
                       "docstring, written before the data.")
    for arm in arms:
        began = time.time()
        table = _pool(arm, sets, jobs, work)
        record["arms"][arm + (f" [{sets}]" if sets else "")] = {
            "battles": table, "faults": _faults(table), "seconds": round(time.time() - began),
            "summary": kept_summary(table, rows, arm)}
        _write(REC["kept"], record)
    return 0


def _group(skill) -> str:
    if not isinstance(skill, int):
        return "unknown"
    return "able" if skill >= ABLE else ("poor" if skill <= POOR else "middling")


def kept_summary(table: list, rows: list, arm: str) -> dict:
    ours = [r for r in table if r["who"] == "france"]
    theirs = [r for r in table if r["who"] == "courts"]
    out = {}
    print(f"\nTHE KEPT BATTLES, arm {arm}: France's {len(ours)}, the courts' {len(theirs)}")
    # R1 - no new recipe
    names = []
    for r in ours:
        for name in r["recipes"]:
            if name not in names:
                names.append(name)
    recipes, worst = {}, None
    for name in names:
        got = [r["recipes"][name] for r in ours if name in r["recipes"]]
        x = _geo(g["x"] for g in got)
        turned = sum(1 for g in got if g["turned"])
        ok = x <= R1_RECIPE_X and 10.0 * turned / max(1, len(got)) <= R1_RECIPE_TURNED_OF_TEN
        recipes[name] = {"battles": len(got), "x": round(x, 4), "turned": turned, "met": ok}
        worst = name if worst is None or x > recipes[worst]["x"] else worst
    out["recipes"] = {"recipes": recipes, "met": all(v["met"] for v in recipes.values())}
    print(f"  R1 NO NEW RECIPE ({len(names)} recipes; at most x{R1_RECIPE_X}, at most "
          f"{R1_RECIPE_TURNED_OF_TEN} in 10 turned): {'MET' if out['recipes']['met'] else 'MISSED'}")
    for name, v in recipes.items():
        print(f"    {name:70} x{v['x']:.3f} turned {v['turned']:2} of {v['battles']}{'' if v['met'] else '  MISSED'}")
    # R1 - no wild swings, the blow answered (the kept half)
    swing = _geo(r["best_x_own"] for r in ours)
    out["swing"] = {"x": round(swing, 4), "chosen": round(_geo(r["best_x_own_chosen"] for r in ours), 4),
                    "turned": sum(1 for r in ours if r["turned"]), "battles": len(ours),
                    "met": swing <= R1_SWING_X}
    print(f"  R1 NO WILD SWINGS: the best hand over the marshal's own x{swing:.3f} (at most x{R1_SWING_X}); turned "
          f"{out['swing']['turned']} of {len(ours)}: {'MET' if out['swing']['met'] else 'MISSED'}")
    out["blow"] = {key: sum(r["blow"][key] for r in ours) for key in ours[0]["blow"]} if ours else {}
    print(f"  R1 the blow (France's kept, scored dice): {out['blow']}")
    plans = collections.Counter(r["best_plan"] for r in ours if r["cards"] >= 2)
    firsts = collections.Counter(r["best_first"] for r in ours if r["best_first"])
    top_plan, top_first = (plans.most_common(1) or [("", 0)])[0], (firsts.most_common(1) or [("", 0)])[0]
    ranked = [r for r in ours if r["card_rank"] is not None]
    held = sum(1 for r in ranked if r["card_rank"] <= D.D1C_THIRD)
    out["told"] = {"plans": dict(plans), "firsts": dict(firsts),
                   "one_plan_over_6_of_10": top_plan[1] * 10 > R1_TOLD_ONE_CARD_OF_TEN * max(1, sum(plans.values())),
                   "one_first_over_6_of_10": top_first[1] * 10 > R1_TOLD_ONE_CARD_OF_TEN * max(1, sum(firsts.values())),
                   "card_held": held, "card_ranked": len(ranked)}
    print(f"  R1 told: the best card's plan {dict(plans.most_common())}; the best first word "
          f"{dict(firsts.most_common(6))}; the card picked held its place on other dice in {held} of {len(ranked)}")
    # R2 - the general's eye
    both = ours + theirs
    groups = collections.defaultdict(list)
    for r in both:
        groups[_group(r["skill"])].append(r)
    left = {g: round(_geo(r["general"]["x_own"] for r in rs), 4) for g, rs in groups.items()}
    left_c = {g: round(_geo(r["general"]["x_own_chosen"] for r in rs), 4) for g, rs in groups.items()}
    a_ok = bool(groups.get("able") and groups.get("poor")) and left.get("poor", 0) >= R2_POOR_X * left.get("able", 0)
    b_ok = bool(groups.get("able")) and left.get("able", 99) <= R2_ABLE_X
    late = {g: [sum(r["late_fights"] for r in rs), sum(r["late_of"] for r in rs)] for g, rs in groups.items()}
    courts_groups = collections.defaultdict(list)
    for r in theirs:
        courts_groups[_group(r["skill"])].append(r)
    out["r2"] = {"left": left, "left_chosen": left_c,
                 "battles": {g: len(rs) for g, rs in groups.items()},
                 "leads": {g: sorted({r["lead"] for r in rs}) for g, rs in groups.items()},
                 "a": a_ok, "b": b_ok, "late": late,
                 "courts_left": {g: round(_geo(r["general"]["x_own"] for r in rs), 4) for g, rs in courts_groups.items()}}
    print(f"  R2 on the table (the best a general can do over his own play), both sides: "
          + ", ".join(f"{g} x{left[g]:.3f} ({len(groups[g])} battles, chosen x{left_c[g]:.3f})" for g in sorted(left)))
    print(f"    (a) the poor leave at least x{R2_POOR_X} what the able leave: x"
          f"{left.get('poor', 0) / max(left.get('able', 0), 1e-9):.3f} - {'MET' if a_ok else 'MISSED'}")
    print(f"    (b) the able leave at most x{R2_ABLE_X}: x{left.get('able', 0):.3f} - {'MET' if b_ok else 'MISSED'}")
    print(f"    told: late readings under his own play (fights of 12): "
          + ", ".join(f"{g} {v[0]} of {v[1]}" for g, v in sorted(late.items()))
          + f"; the courts alone: {out['r2']['courts_left']}")
    if theirs:
        out["d3"] = D.enemy(theirs, rows)
        print("    (D3 above is read against FUN-B5's own marks: told, not judged)")
    # SHARE - FUN-B5's C3 read again
    share = {}
    for who, rs in (("france", ours), ("courts", theirs)):
        lad = [r["ladder"] for r in rs if r.get("ladder")]
        if not lad:
            continue
        one, two = _geo(l["one_x_none"] for l in lad), _geo(l["two_x_one"] for l in lad)
        share[who] = {"one_x_none": round(one, 4), "two_x_one": round(two, 4), "battles": len(lad),
                      "met": two < one}
        # the tuning rule's two readings (December 7): picked on dice 0-11, judged on 20-39
        for dice in ("chosen", "scored"):
            part = [l[dice] for l in lad if isinstance(l.get(dice), dict)]
            if part:
                o, t = _geo(p["one_x_none"] for p in part), _geo(p["two_x_one"] for p in part)
                share[who][dice] = {"one_x_none": round(o, 4), "two_x_one": round(t, 4), "met": t < o}
    out["share"] = {"sides": share, "met": bool(share) and all(v["met"] for v in share.values())}
    out["share"]["met_scored"] = bool(share) and all((v.get("scored") or {}).get("met") for v in share.values())
    print(f"  SHARE: a second gun corps adds less than the first: "
          + "; ".join(f"{who} one/none x{v['one_x_none']:.4f}, two/one x{v['two_x_one']:.4f} ({v['battles']})"
                      for who, v in share.items()) + f" - {'MET' if out['share']['met'] else 'MISSED'}")
    for dice, said in (("chosen", "dice 0-11, where a figure is picked"), ("scored", "dice 20-39, where it is judged")):
        if all(dice in v for v in share.values()):
            print(f"    {said}: "
                  + "; ".join(f"{who} one/none x{v[dice]['one_x_none']:.4f}, two/one x{v[dice]['two_x_one']:.4f}"
                              f" {'below' if v[dice]['met'] else 'NOT below'}" for who, v in share.items()))
    return out


# ═══ R3 on ULM ═══════════════════════════════════════════════════════════════

def ulm(arms, jobs: int, answer_captures: bool = False) -> int:
    """`answer_captures` (December 7, for arm A): the plays answer a captured
    province's question (secure; its estate respected) as a player would, where
    FUN-B5's plays left it standing - and every order after it refused. Arm A's
    ROUND HIM marches into Munich, Austria's, and is asked at once: unanswered,
    nothing more is ordered all game. The arm is recorded as "<arm> [captures
    answered]" (FUNB6_ANSWER_CAPTURES, read by `tools/_funb5_austerlitz.py`)."""
    _check_parent()
    record = _load(REC["ulm"]) or {"arms": {}}
    record["_note"] = ("Row FUN, Session FUN-B6 - R3 on FUN-B5's Ulm boards (its D5 reader and figures), per "
                       "arm: the marks are in tools/_funb6_measure.py's docstring, written before the data.")
    for arm in arms:
        runs = RUNS_U / (arm + ("_captures" if answer_captures else ""))
        runs.mkdir(parents=True, exist_ok=True)
        part = runs / "d5.json"
        began = time.time()
        with arm_environ(arm):
            if answer_captures:
                os.environ["FUNB6_ANSWER_CAPTURES"] = "1"
            A5.ulm(runs, jobs, str(part), SEEDS)
        got = _load(part)
        plays = got.get("plays") or []

        def count(play: str, target: str, key: str = "caught") -> int:
            return sum(1 for r in plays if r["play"] == play and r["target"] == target and r.get(key))

        def lost(play: str) -> int:
            return sum(int(r.get("france_lost") or 0) for r in plays if r["play"] == play and r["target"] == "Mack")

        reading = {"round": count("round", "Mack"), "straight": count("straight", "Mack"),
                   "ahead_charles": count("ahead", "ArchdukeCharles"), "ahead_mack": count("ahead", "Mack"),
                   "round_turn1": count("round", "Mack", "caught_turn1"),
                   "straight_turn1": count("straight", "Mack", "caught_turn1"),
                   "lost_round": lost("round"), "lost_straight": lost("straight"),
                   "errors": [f"{r['play']} {r['target']} {r['seed']}: {r['error']}" for r in plays if r.get("error")]}
        reading["price_x"] = round(reading["lost_round"] / float(max(1, reading["lost_straight"])), 4)
        reading["point"] = reading["round"] >= R3_ROUND and reading["straight"] <= R3_STRAIGHT
        reading["price"] = reading["price_x"] <= R3_PRICE_X
        reading["able"] = reading["ahead_charles"] <= R3_ABLE and reading["ahead_mack"] >= R3_POOR
        key = arm + (" [captures answered]" if answer_captures else "")
        record["arms"][key] = {"reading": reading, "plays": plays, "seconds": round(time.time() - began)}
        print(f"\nULM, arm {key}: {json.dumps({k: v for k, v in reading.items() if k != 'errors'})}"
              + (f"  ERRORS {reading['errors']}" if reading["errors"] else ""))
        _write(REC["ulm"], record)
    return 0


# ═══ the band, and Bavaria at turn 10 ════════════════════════════════════════

def _standing(save: pathlib.Path) -> dict:
    if not save.exists():
        return {"_": "no save"}
    world = json.loads(save.read_text(encoding="utf-8")).get("world_state") or {}
    states = world.get("diplomatic_states") or {}

    def st(a: str, b: str) -> str:
        return str(states.get(f"{a}|{b}") or states.get(f"{b}|{a}") or "-")

    return {"turn": world.get("current_turn"), "austria": st("Austria", "Bavaria"), "france": st("Bavaria", "France"),
            "munich": ((world.get("regions") or {}).get("Munich") or {}).get("controller")}


def band(arms, jobs: int) -> int:
    _check_parent()
    from concurrent.futures import ThreadPoolExecutor
    from tests._funb6_seams import FUNB6_SEAMS_BY_ROW
    from tools import score_run as SR
    record = _load(REC["band"]) or {"arms": {}}
    record["_note"] = ("Row FUN, Session FUN-B6 - the France band (23-28) on the commanded arms and Bavaria's "
                       "standings at turn 10, per arm (the driver's own --seam holds an arm's rows down): the "
                       "marks are in tools/_funb6_measure.py's docstring, written before the data.")
    record["funb5_bavaria"] = {name: _standing(FUNB5["band_runs"] / name / "saves" / f"{name}_t10.json")
                               for name in BAND_ARMS}
    jobs_ = [(arm, name) for arm in arms for name in BAND_ARMS]

    def one(job):
        arm, name = job
        arms_dir = RUNS_B / arm
        arms_dir.mkdir(parents=True, exist_ok=True)
        seams = [flag for row in ARMS[arm] for spec in FUNB6_SEAMS_BY_ROW[row] for flag in ("--seam", spec)]
        print(f"[funb6] band {arm} {name} ...", flush=True)
        result = SR._run_driver(ROOT, arms_dir, name, list(SR.ARMS[name]["argv"]) + seams + ["--record-desk"])
        if result["exit"] != 0:
            raise SystemExit(f"[funb6] band {arm} {name} failed: {result}")
        digest = [json.loads(line) for line in (arms_dir / name / "digest.jsonl").read_text(encoding="utf-8")
                  .splitlines() if line.strip()]
        ledgers = [r for r in digest if r.get("kind") == "ledger"]
        return (arm, name, int(ledgers[-1]["provinces"]), result.get("seconds"),
                _standing(arms_dir / name / "saves" / f"{name}_t10.json"),
                sum(1 for r in digest if r.get("kind") == "battle"))

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for arm, name, provinces, seconds, standing, battles in pool.map(one, jobs_):
            row = record["arms"].setdefault(arm, {"down": list(ARMS[arm])})
            row[name] = provinces
            row.setdefault("bavaria", {})[name] = standing
            row.setdefault("battles", {})[name] = battles
            print(f"[funb6] band {arm} {name}: {provinces} ({seconds} s); battles {battles}; Bavaria at turn 10 "
                  f"{standing}", flush=True)
    for arm, row in record["arms"].items():
        measured = [n for n in BAND_ARMS if n in row]
        row["_holds"] = bool(measured) and all(BAND[0] <= int(row[n]) <= BAND[1] for n in measured)
        bav = row.get("bavaria") or {}
        row["_bavaria_as_written"] = bool(bav) and all(
            v.get("austria") == "WAR" and v.get("france") == "ALLIANCE" for v in bav.values())
        row["_bavaria_as_funb5"] = bool(bav) and all(
            (v.get("austria"), v.get("france")) == (record["funb5_bavaria"][n].get("austria"),
                                                    record["funb5_bavaria"][n].get("france"))
            for n, v in bav.items())
        print(f"  {arm:6} {[row.get(n) for n in BAND_ARMS]} inside 23-28: {row['_holds']}; Bavaria as written "
              f"(at war with Austria, allied to France): {row['_bavaria_as_written']}; as FUN-B5's ALL arm: "
              f"{row['_bavaria_as_funb5']}")
    _write(REC["band"], record)
    return 0


# ═══ FUN-B1's two rules on the KEPT battles ══════════════════════════════════

def one_rules(job) -> dict:
    """FUN-B1's judge on a slice of the KEPT battles, the losses read before the chase."""
    rows, fights = job
    bf, cb, B1, _B2 = M5._modules()
    real = bf.fight
    hauled = {"fights": 0, "attacker": 0, "defender": 0}

    def before_the_haul(*args, **kwargs):
        out = real(*args, **kwargs)
        h = out.get("hauled")
        if h and (int(h[0]) or int(h[1])):
            hauled["fights"] += 1
            hauled["attacker"] += int(h[0])
            hauled["defender"] += int(h[1])
            out = dict(out, attacker=int(out["attacker"]) - int(h[0]), defender=int(out["defender"]) - int(h[1]))
        return out

    bf.fight = before_the_haul
    try:
        table = B1.judge(rows, fights, bf, cb)
    finally:
        bf.fight = real
    return {"table": table, "hauled": hauled, "seams": seams_now()}


def rules(fights: int, jobs: int) -> int:
    _check_parent()
    import _funb1_measure as B1
    rows = kept_rows()
    if not rows:
        raise SystemExit("[funb6] no kept battles: run --harvest first")
    slices = [(rows[i::max(1, jobs)], fights) for i in range(max(1, jobs))]
    with arm_environ("ALL"):
        with ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
            parts = list(pool.map(one_rules, slices))
    if any(p["seams"] != _want("ALL") for p in parts):
        raise SystemExit("[funb6] rules: the switches did not hold")
    merged = None
    hauled = collections.Counter()
    for p in parts:
        hauled.update(p["hauled"])
        if merged is None:
            merged = json.loads(json.dumps(p["table"]))
            continue
        for band_name, cell in p["table"].items():
            m = merged[band_name]
            m["n"] += cell["n"]
            m["battles"] += cell["battles"]
            for side in ("throw", "field"):
                for key, value in cell[side].items():
                    m[side][key] += value
    worst, lines, met = B1.verdict(merged)
    agree = B1.agreement(rows)
    print(f"\nFUN-B1'S RULE 1 on {len(rows)} KEPT battles x {fights} fights (the hand laid aside, the losses before "
          f"the chase): worst miss x{worst:.3f} of the rule - {'MET' if met else 'MISSED'}")
    for line in lines:
        print(line)
    print(f"  the chase, told on its own: {hauled['fights']} fights hauled; attacker {hauled['attacker']:,} men, "
          f"defender {hauled['defender']:,} men")
    agree_ok = agree["battles"] > 0 and agree["agree"] == agree["battles"]
    print(f"FUN-B1'S RULE 2: the field's verdict is the game's in {agree['agree']} of {agree['battles']} battles - "
          f"{'MET' if agree_ok else 'MISSED'}")
    for miss in agree["disagree"][:10]:
        print(f"    {miss}")
    _write(REC["rules"], {
        "_note": ("Row FUN, Session FUN-B6 - FUN-B1's two rules on the KEPT battles (ALL): the marks are in "
                  "tools/_funb6_measure.py's docstring, written before the data."),
        "battles": len(rows), "fights": fights, "rule1": {"worst": round(worst, 4), "met": met, "lines": lines,
                                                           "table": merged},
        "chase": dict(hauled), "rule2": {"agree": agree["agree"], "battles": agree["battles"], "met": agree_ok,
                                         "disagree": agree["disagree"]}})
    return 0


# ═══ the verdict: every record read together ═════════════════════════════════

def verdict() -> int:
    """Every mark read together. R1, R2 and R3 were judged on the tree AS BUILT (the BUILT
    records: every rule up on ALL, each tuned value under its own key) and taken out by the
    plan's rule; SHARE and the guards of every rule are judged on the tree AS IT SHIPS (this
    DAY's records: SHARE and SCREEN up on ALL)."""
    built = {k: _load(BUILT[k]) for k in ("austerlitz", "kept", "ulm", "band", "rules")}
    now = {k: _load(REC[k]) for k in ("austerlitz", "kept", "ulm", "band", "rules")}
    out = {}

    def arm_of(rec: dict, arm: str = "ALL") -> dict:
        return (rec.get("arms") or {}).get(arm) or {}

    def summary(rec: dict, arm: str = "ALL") -> dict:
        return arm_of(rec, arm).get("summary") or {}

    def names(rec: dict, head: str) -> list:
        return [arm for arm in (rec.get("arms") or {}) if arm.startswith(head)]

    # R1 - as built, and at each tuned value of LINE_SHOCK (its kept guards where they were read)
    def r1_on(aus_arm: str, kept_arm: str) -> dict:
        boards = arm_of(built["austerlitz"], aus_arm).get("boards") or {}
        k = summary(built["kept"], kept_arm)
        blow = collections.Counter()
        for b in boards.values():
            blow.update({key: v for key, v in (b.get("blow") or {}).items() if key in ("broke", "kept_on")})
        blow.update({key: v for key, v in (k.get("blow") or {}).items() if key in ("broke", "kept_on")})
        answered = None if not blow["broke"] else blow["kept_on"] >= R1_ANSWERED_SHARE * blow["broke"]
        point = {w: {"gave_of_20": b["best"]["gave_of_20"], "best_x_own": b["best_x_own"],
                     "met": b["best"]["gave_of_20"] >= R1A_GAVE_OF_20 and b["best_x_own"] >= R1B_X}
                 for w, b in boards.items()}
        row = {"read_on": [aus_arm, kept_arm if k else "(not read: the point missed)"],
               "point": {"boards": point, "met": any(v["met"] for v in point.values())},
               "recipe": (k.get("recipes") or {}).get("met"), "swing": (k.get("swing") or {}).get("met"),
               "answered": {"broke": blow["broke"], "kept_on": blow["kept_on"], "met": answered}}
        row["met"] = bool(row["point"]["met"] and row["recipe"] and row["swing"] and answered is not False)
        return row

    r1 = {"as built": r1_on("ALL", "ALL")}
    for arm in names(built["austerlitz"], "ALL ["):
        figure = arm[len("ALL ["):-1]
        r1[figure] = r1_on(arm, f"R1 [{figure}]")
    pieces = {arm: ((arm_of(built["austerlitz"], arm).get("boards") or {}).get("A") or {}).get("best_x_own")
              for arm in ("B5", "R1-W", "R1-L", "R1-C", "R1")}
    out["R1"] = {"readings": r1, "board_A_best_over_own_by_arm": pieces,
                 "taken_out": not any(v["met"] for v in r1.values())}

    # R2 - as built (ALL) and with the eye up alone, at each value tried
    def r2_on(arm: str) -> dict:
        s = summary(built["kept"], arm).get("r2") or {}
        left = s.get("left") or {}
        poor_able = round(left["poor"] / left["able"], 4) if left.get("poor") and left.get("able") else None
        return {"left": left, "poor_over_able": poor_able, "a": s.get("a"), "b": s.get("b"),
                "late": s.get("late"), "met": bool(s.get("a") and s.get("b"))}

    r2 = {"as built": r2_on("ALL")}
    for arm in names(built["kept"], "R2"):
        r2[arm] = r2_on(arm)
    out["R2"] = {"readings": r2, "taken_out": not any(v["met"] for v in r2.values())}

    # R3 - arm F (ALL, and alone) and arm A, on the Ulm boards as built; the Ulm boards as it ships
    def r3_on(rec: dict, arm: str) -> dict:
        u = arm_of(rec, arm).get("reading") or {}
        row = {k: u.get(k) for k in ("round", "straight", "ahead_charles", "ahead_mack", "price_x",
                                     "point", "price", "able")}
        row["met"] = bool(u.get("point") and u.get("price") and u.get("able"))
        return row

    r3 = {"F (ALL)": r3_on(built["ulm"], "ALL"), "F alone (R3)": r3_on(built["ulm"], "R3"),
          "A (captures answered)": r3_on(built["ulm"], "A [captures answered]")}
    out["R3"] = {"readings": r3, "bavaria_as_funb5_as_built": arm_of(built["band"]).get("_bavaria_as_funb5"),
                 "taken_out": not any(v["met"] for v in r3.values()),
                 "ulm_as_it_ships": {"ALL": r3_on(now["ulm"], "ALL"), "B5": r3_on(now["ulm"], "B5")}}

    # SHARE - tuned as built (SHARE up alone), judged as it ships (ALL)
    def share_of(rec: dict, arm: str) -> dict:
        s = summary(rec, arm).get("share") or {}
        return {"met": s.get("met"), "met_scored": s.get("met_scored"), "sides": s.get("sides")}

    shipped = share_of(now["kept"], "ALL")
    out["SHARE"] = {"tuning_as_built": {arm: share_of(built["kept"], arm) for arm in names(built["kept"], "SHARE")},
                    "as_it_ships": shipped, "kept": bool(shipped["met"] and shipped["met_scored"])}

    # every rule - as it ships (and as built, beside)
    def every(rec: dict) -> dict:
        b_all = arm_of(rec["band"])
        r1_, r2_ = rec["rules"].get("rule1") or {}, rec["rules"].get("rule2") or {}
        return {"band": b_all.get("_holds"), "band_reading": [b_all.get(n) for n in BAND_ARMS],
                "bavaria_as_funb5": b_all.get("_bavaria_as_funb5"),
                "rule1": r1_.get("met"), "rule1_worst": r1_.get("worst"),
                "rule2": r2_.get("met"), "rule2_reading": [r2_.get("agree"), r2_.get("battles")]}

    out["every_as_it_ships"] = every(now)
    out["every_as_built"] = every(built)
    boards = arm_of(now["austerlitz"]).get("boards") or {}
    out["austerlitz_as_it_ships"] = {w: {"own_gave_of_20": b["own"]["gave_of_20"],
                                         "best_gave_of_20": b["best"]["gave_of_20"],
                                         "best_exchange": b["best"]["exchange"], "best_x_own": b["best_x_own"]}
                                     for w, b in boards.items()}
    out["switches"] = ("every switch down is FUN-B5 board for board: tools/_funb6_fingerprint.py --check and "
                       "tools/_funb6_road.py --check (their own records), not this tool")
    print(json.dumps(out, indent=1))
    _write(REC["verdict"], {"_note": ("Row FUN, Session FUN-B6 - every mark read together "
                                      "(tools/_funb6_measure.py): R1, R2 and R3 on the tree as built, "
                                      "SHARE and the guards on the tree as it ships"), **out})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    for flag in ("probe", "harvest", "lay", "austerlitz", "kept", "ulm", "band", "rules", "verdict"):
        ap.add_argument(f"--{flag}", action="store_true")
    ap.add_argument("--arms", default="")
    ap.add_argument("--jobs", type=int, default=10)
    ap.add_argument("--many", type=int, default=24)
    ap.add_argument("--fights", type=int, default=5)
    ap.add_argument("--set", default="", help="the battlefield's figures for a tuning sweep, NAME=value,...")
    ap.add_argument("--answer-captures", action="store_true",
                    help="ULM: the plays answer a captured province's question (arm A)")
    args = ap.parse_args()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    for arm in arms:
        if arm in TAKEN_OUT_ARMS:
            raise SystemExit(f"[funb6] arm {arm!r} went with the rule it raised (taken out December 7); its "
                             f"readings stand in the BUILT records ({BUILT_DAY})")
        if arm not in ARMS:
            raise SystemExit(f"[funb6] no arm {arm!r}: {list(ARMS)}")
    if args.probe:
        return probe(arms or list(ARMS), args.set)
    if args.harvest:
        return harvest(args.jobs)
    if args.lay:
        return lay(args.jobs)
    if args.austerlitz:
        return austerlitz(arms or ["ALL", "B5"], args.jobs, args.set)
    if args.kept:
        return kept(arms or ["ALL", "SHARE", "B5"], args.jobs, args.set, args.many)
    if args.ulm:
        return ulm(arms or ["ALL", "B5"], args.jobs, args.answer_captures)
    if args.band:
        return band(arms or ["ALL"], args.jobs)
    if args.rules:
        return rules(args.fights, args.jobs)
    if args.verdict:
        return verdict()
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
