"""S14d "The Table Lesson" — the first-open lines (`docs/TABLE_LESSON_SPEC.md`
§2–§3; Pre-Deploy S14d part 1, October 23, 2026).

Seven action screens name the mechanic they show the first time they open —
one short line, once per campaign, latched in the save:

    cabinet          the Cabinet's step 1 and step 2 (`GET /diplomatic_preview`)
    designs          the Emperor's Designs road page (`GET /imperial_designs`)
    formables        the Formable Nations page (`GET /formables`; the class
                     sweep of part 1's second landing, §0 Q3)
    settlement       every `settlement_confirm` dialogue (a PROPOSE and a REVIEW form)
    separate_peace   the pair-substitute chooser, peace arm only
    laws             the Strategic Ledger's eighth book
    admiralty_camp   the Admiralty's fleet block, only where camp provinces are authored
    moment_letter    the moment letter (`incoming_proposal` with `is_moment`)
    affair_letter    the affair of state (RE-2, `docs/RECURRING_EVENTS_SPEC.md`
                     §12b.1 — the same transport, its own register, its own
                     first line: the price on the button, the lapse's answer)

The muster is not here: `what_if_line` rides every muster road (S14D-X4).

THE RULES (§0 Q2):
- The store is `world.first_opens: {screen: turn}` on the shared `to_dict` line.
- A line is ATTACHED at the response edge, on a copy — never inside a stored
  dialogue — and only while unlatched: a read is not a showing
  (`objection_v2.py:908-917`).
- The client prints the line at the head of the surface when it first draws
  and acknowledges it once through `POST /first_open`; the acknowledgement is
  the showing and sets the latch (`mark_seen`).
- Every line is a function of the live constants, ≤ `LINE_CAP` characters,
  "Sire" in its opening, no quoted diplomatic order (`_TYPED`), no outcome
  the board can shut stated as certain.

Nothing here reads a mechanic or writes one (GR6); the census in
`tests/test_first_open.py` pins that no module outside this one and
`world_state.py` touches `first_opens`.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from backend.errors import report

SCREENS: Tuple[str, ...] = (
    "cabinet", "designs", "formables", "settlement", "separate_peace",
    "laws", "admiralty_camp", "moment_letter", "affair_letter", "correspondence",
    "battle_day", "desk",
    # Row IC, Session 2 (IC-8): the first task typed on the command line
    # (`GET /task_presets`, the general's card: "Give him a task…").
    "task",
)
LINE_CAP = 220
KEY = "first_open"


# ── the lines (§2) ─────────────────────────────────────────────────────────

def _line_cabinet(world, ctx: Optional[Mapping[str, Any]]) -> str:
    return ("Any court may be treated with here, Sire — ally, neutral or foe. "
            "Each act is priced in diplomatic points (DP), which return every "
            "turn; I read the court and name the price before you choose.")


def _line_designs(world, ctx: Optional[Mapping[str, Any]]) -> str:
    from backend.game_logic.imperial_designs import PROCLAIM_ADMIN_COST, PROCLAIM_DP_COST
    admin = "action" if int(PROCLAIM_ADMIN_COST) == 1 else "actions"
    return ("Your own aims, Sire, not the courts'. A road asks a construction, "
            "then a seal; hold both and the peace that seals it can be the "
            f"Decisive Peace. Proclaiming costs {int(PROCLAIM_DP_COST)} DP and "
            f"{int(PROCLAIM_ADMIN_COST)} administrative {admin} and cannot be undone.")


def _line_formables(world, ctx: Optional[Mapping[str, Any]]) -> str:
    # The class sweep (§0 Q3, second landing): the page's standing prompt names
    # the requirements and not what forming DOES. Class C is carved at the
    # table and born the carver's client (`formations.create_client`: loyalty,
    # the satellite's tribute, "marches when the sponsor calls"); Class T
    # forms by conquest and stands free (a vassal cannot form).
    return ("States not yet on the map, Sire; each row names what its birth "
            "requires. One carved at the table is born your client — it pays "
            "tribute and marches when you call; one that forms by conquest "
            "rises free.")


def _line_settlement(world, ctx: Optional[Mapping[str, Any]]) -> str:
    from backend.game_logic.settlement_scoring import ACCEPTANCE_THRESHOLD
    mode = str((ctx or {}).get("mode") or "").upper()
    # Row PW (plain words, November 18, 2026): the line names the table's
    # buttons as they now read (Ask more / Offer more / Leave out) and says
    # what the number means, in place of "the draft will not carry".
    head = ("This is the table, Sire. Every court seated here signs for itself — "
            f"each signs when its number reaches {int(ACCEPTANCE_THRESHOLD)}")
    if mode == "PROPOSE":
        return (head + ". Ask more of a court, offer it more, or leave it out to "
                "fight on; a court that is ready may sign alone.")
    return (head + "; the answer beside each row is that court's own, and the "
            "terms before you stand as offered.")


def _line_separate_peace(world, ctx: Optional[Mapping[str, Any]]) -> str:
    return ("A separate peace, Sire, takes this one court out of the war while "
            "the rest fight on. The allies fighting beside you in it are carried "
            "in; an ally still at war with her is left fighting, and resents it.")


def _line_laws(world, ctx: Optional[Mapping[str, Any]]) -> str:
    from backend.game_logic.reforms import ARREARS_WINDOW_TURNS
    return ("Laws are acts of state, Sire: bought once, then paid in gold every "
            "turn. When the chest cannot pay, the heaviest upkeep lapses first; a "
            f"lapsed law returns within {int(ARREARS_WINDOW_TURNS)} turns at half "
            "its price plus the arrears.")


def _camp_holds_off(world) -> str:
    """S14G-X153: `naval.camp_holds_off_clause` for the player's realm, or ""
    (no world, no realm, the camp not staged, no squadron held home)."""
    nation = getattr(world, "player_nation", "") if world is not None else ""
    if not nation:
        return ""
    from backend.game_logic.naval import camp_holds_off_clause
    return camp_holds_off_clause(world, nation)


def _line_admiralty_camp(world, ctx: Optional[Mapping[str, Any]]) -> str:
    from backend.game_logic.naval import (
        DESCENT_CAMP_MIN_TROOPS, DESCENT_CAMP_STAGED_TURNS, WINDOW_TURNS,
    )
    # S14G-X153 (Pre-Deploy S14h part 2, October 26, 2026): the line said "a
    # march out resets the count" and "Her blockade on you lifts" and never
    # what the break BRINGS BACK - S14G-32's clause (`naval.camp_holds_off_
    # clause`, the ONE sentence the march's reply, the quote and the Admiralty
    # carry). While the camp is staged with a squadron held home, the line
    # says it, in the lead's shortest form that fits the cap.
    held = _camp_holds_off(world)
    if held:
        for lead in ("The camp, Sire, is staged — no order; a march out resets the count, and ",
                     "The camp, Sire: a march out resets the count, and "):
            line = f"{lead}{held}."
            if len(line) <= LINE_CAP:
                break
        return line
    # S14E-13's sweep: a march out of the camp resets the count — said here
    # too, within the cap (Britain's recall was cut; the lifted blockade stays).
    return (f"The camp, Sire: {int(DESCENT_CAMP_MIN_TROOPS):,} men on the Channel "
            f"coast, {int(DESCENT_CAMP_STAGED_TURNS)} turns at war with Britain, "
            "stage a descent — no order; a march out resets the count. Her "
            "blockade on you lifts; a won Diversion can open the Channel for up to "
            f"{int(WINDOW_TURNS)} turns.")


def _line_moment_letter(world, ctx: Optional[Mapping[str, Any]]) -> str:
    return ("A moment of history, Sire: a decision the record sets before you — "
            "two answers, each priced below, or Not Now to set it aside. It waits "
            "this turn and the next; left unanswered, it takes the second answer "
            "for you.")


def _line_affair_letter(world, ctx: Optional[Mapping[str, Any]]) -> str:
    # RE-2 (RECURRING_EVENTS_SPEC.md §12b.1): the line as ruled — the bill of
    # the Emperor's own acts, the price on the button, the lapse's answer.
    return ("An affair of state, Sire: a bill of your own acts, laid before you by "
            "the office it touches. Each answer is priced on its button; Not Now "
            "sets it aside; left unanswered by the date, it takes the second answer "
            "for you.")


def _line_correspondence(world, ctx: Optional[Mapping[str, Any]] = None) -> str:
    # RE-C (RECURRING_EVENTS_SPEC.md §12b.1): the page's line as ruled — the
    # letters, the answers, what they did and what came of them; the Watch
    # below; nothing to order.
    return ("The Correspondence, Sire: each letter of state laid before you, the "
            "answer you gave, what it did and what came of it; below, the matters "
            "that may yet write to you. Nothing here asks for an order.")


def _line_battle_day(world, ctx: Optional[Mapping[str, Any]] = None) -> str:
    # Row BA, BA-4 (the user's tick at the plan gate — "First-open line"): the
    # first day of battle names its own rules, in the table's words — points,
    # a word, the enemy. The two silences are the day's own number
    # (`battle_day._spent`).
    from backend.game_logic.battle_telling import the_day_speaks_plainly
    if the_day_speaks_plainly():
        # Row PW (plain words): the same rules, said so a first reader can act.
        return ("No winner yet, Sire. Each side has battle points: an order costs points, "
                "not actions, and the enemy answers each one. It ends when an army breaks, "
                "someone withdraws, two turns pass with no order, or the points run out.")
    return ("The day hangs, Sire. Each side holds points for the rest of it: a "
            "word costs points, never an action, and the enemy answers each word "
            "in turn. Two silences running, or every point spent, and night falls.")


def _line_desk(world, ctx: Optional[Mapping[str, Any]] = None) -> str:
    # Row IC (the desk, November 19, 2026): the card's three lines, named once
    # — what each is for, and that a row is a door. ("in view", not "at the
    # head of your desk": the card stands at the map's corner — the review.)
    # Row FUN, Session FUN-3 (the review, lane 3): where the campaign authors
    # the goal ladder, THE PEACE's clause names the card's two new lines (the
    # line keeps its head and its 220-character cap); a world with no ladder
    # reads the line it always did.
    try:
        from backend.game_logic import goal_ladder
        if goal_ladder.reading(world):
            return ("Three things stay in view, Sire: THE PEACE — how the campaign is won, your "
                    "NEXT GOAL and how you would be judged today; THE WAR — what each war is for; "
                    "TO DECIDE — what wants your word now. Press a row to go there.")
    except Exception as exc:
        report(exc, "first_open._line_desk: goal_ladder.reading")
    return ("Three things stay in view, Sire: THE PEACE — how the campaign is won; "
            "THE WAR — what each war is fought for; TO DECIDE — what wants your "
            "word now. Press a row and it takes you there.")


def _line_task(world, ctx: Optional[Mapping[str, Any]] = None) -> str:
    return ("A task is typed, Sire: who, what and where — and, if you wish, for how long, "
            "and what to do if something happens. Before anything is spent the line "
            "says what it took and what it did not.")


LINES: Dict[str, Callable[[Any, Optional[Mapping[str, Any]]], str]] = {
    "cabinet": _line_cabinet,
    "designs": _line_designs,
    "formables": _line_formables,
    "settlement": _line_settlement,
    "separate_peace": _line_separate_peace,
    "laws": _line_laws,
    "admiralty_camp": _line_admiralty_camp,
    "moment_letter": _line_moment_letter,
    "affair_letter": _line_affair_letter,
    "correspondence": _line_correspondence,
    "battle_day": _line_battle_day,
    "desk": _line_desk,
    "task": _line_task,
}


# ── the store (§3) ─────────────────────────────────────────────────────────

def seen(world) -> Dict[str, int]:
    """The store, as a dict (created on the world if a legacy object lacks it)."""
    store = getattr(world, "first_opens", None)
    if not isinstance(store, dict):
        store = {}
        world.first_opens = store
    return store


def is_seen(world, screen: str) -> bool:
    return screen in seen(world)


def line_for(world, screen: str, ctx: Optional[Mapping[str, Any]] = None) -> str:
    """The screen's line while unlatched, and on every payload of the TURN it
    was first shown (a settlement dial restages the table, a ledger refreshes
    its books — the line must not vanish mid-read); "" on any later turn or
    for an unknown id. A pure read."""
    if screen not in LINES:
        return ""
    stamped = seen(world).get(screen)
    if stamped is not None and int(stamped) != int(getattr(world, "current_turn", 0) or 0):
        return ""
    return str(LINES[screen](world, ctx) or "")


def attach(payload: Dict[str, Any], world, screen: str,
           ctx: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Set `payload["first_open"] = {"screen", "line"}` while unlatched. The
    caller passes a FRESH dict (a GET's return, a builder's output, a copy
    at the response edge) — never a stored dialogue."""
    if not isinstance(payload, dict):
        return payload
    line = line_for(world, screen, ctx)
    if line:
        payload[KEY] = {"screen": screen, "line": line}
    return payload


def dialogue_screen(dialogue: Mapping[str, Any]) -> Tuple[Optional[str], Dict[str, Any]]:
    """Which screen a dialogue-borne payload opens, and the line's context."""
    if not isinstance(dialogue, Mapping):
        return None, {}
    dtype = str(dialogue.get("type") or dialogue.get("dialogue_type") or "")
    if dtype == "settlement_confirm":
        return "settlement", {"mode": str(dialogue.get("dialogue_mode") or "")}
    if dtype == "settlement_pair_substitute_confirm":
        if str(dialogue.get("proposal_type") or "") == "peace":
            return "separate_peace", {}
        return None, {}
    payload = dialogue.get("popup_payload")
    is_moment = bool(dialogue.get("is_moment")) or (
        isinstance(payload, Mapping) and bool(payload.get("is_moment")))
    if is_moment and dtype in ("", "incoming_proposal"):
        # RE-2: the letter's own register (the payload's `register`, written
        # by `moments.letter_payload`) — an affair has its own first line.
        register = str(dialogue.get("register") or (
            payload.get("register") if isinstance(payload, Mapping) else "") or "")
        return ("affair_letter" if register == "affair" else "moment_letter"), {}
    return None, {}


def with_line(world, dialogue):
    """The response-edge helper: a SHALLOW COPY of `dialogue` carrying its
    line while unlatched; the same object (untouched) otherwise. The stored
    dialogue never gains the key, so a re-serve after the acknowledgement
    carries none."""
    if not isinstance(dialogue, dict):
        return dialogue
    screen, ctx = dialogue_screen(dialogue)
    if screen is None:
        return dialogue
    line = line_for(world, screen, ctx)
    if not line:
        return dialogue
    out = dict(dialogue)
    out[KEY] = {"screen": screen, "line": line}
    return out


def mark_seen(world, screen: str) -> bool:
    """The acknowledgement: stamp the turn (idempotent), refuse an unknown id,
    and strip a stray key from any dialogue the manager holds."""
    if screen not in SCREENS:
        return False
    store = seen(world)
    if screen not in store:
        store[screen] = int(getattr(world, "current_turn", 0) or 0)
    _strip_stored(world)
    return True


def reset(world) -> int:
    """UI-5 (Settings' "show the first-open lines again"): clear the latch so
    every screen's line shows once more. Returns how many latches fell."""
    store = seen(world)
    count = len(store)
    store.clear()
    return int(count)


def _strip_stored(world) -> None:
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return
    held = []
    for attr in ("current", "_current", "queue", "_queue"):
        value = getattr(dm, attr, None)
        if isinstance(value, dict):
            held.append(value)
        elif isinstance(value, (list, tuple)):
            held.extend(v for v in value if isinstance(v, dict))
    for d in held:
        d.pop(KEY, None)
