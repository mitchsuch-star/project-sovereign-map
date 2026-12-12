"""Row FUN, Session FUN-4 — "the turn diet": the Envoys list (December 8, 2026).

The review (`docs/GAMEPLAY_REVIEW_2026_11_25.md` §2 P3): every turn one to three
courts write, and the Nov 28 play opened turn 2 on two gift envoys before an
order was given. Its fix (§5, FUN-4): "envoys folded into one list; only a
letter that lapses with a price stays a TO DECIDE row".

THE RULE. A FREE LETTER is one whose lapse costs nothing but the court's
patience (it will not ask again for some seasons): an open-borders ask, a pact
of non-aggression (the one that asks gold if accepted too), a gift of friendship or an
offer of alliance — from a great
court or a small one. A free letter waits in the one Envoys list (the mailbox
the top bar's Envoys (n) opens, and the desk's one Envoys line); it never opens
itself. Everything else is unchanged: a letter that lapses with a price — a
client's petition, an ally's call to arms, a letter of state, an affair, an
ultimatum, a counter-offer's answer, any offer of peace or armistice (the
plan's fork: the war goes on if it is left) — keeps its TO DECIDE row and opens
as it always did.

The predicate keys on the letter's STABLE label (`context.proposal_type`), never
on its terms: the terms are rewritten downstream (`design_purchase` reads as
open borders, `sell_neutrality` as a pact — `envoy_digest.is_routine_small_court`
documents the trap), and a letter whose terms read war (`_letter_kinds` &
`WAR_DECISION_LETTER_TYPES`) is never free.

PURE: reads the dialogue manager; writes nothing. Diplomacy has no fog. ints only.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.errors import report

FREE_LETTER_KINDS = frozenset({
    "open_borders",
    "non_aggression",
    "friendly_gift",
    "alliance",
    "defensive_alliance",
    # a pact that asks gold each turn IF accepted (IGR-F keeps it out of the
    # letter-book's one-click answer, so its row opens in full and the price is
    # read before any yes) — but left alone it ends with the turn at no cost
    "opportunistic",
})


def the_letters_wait_in_one_list() -> bool:
    """Row FUN, FUN-4 seam (one line to reverse). Down (False): a great court's
    free letter opens itself as it did, the small courts' letter-book raises
    itself once a turn, the desk counts every lapsing letter as one that bites
    and the End Turn warning counts them all."""
    return True


def is_free_letter(dialogue: Optional[Dict[str, Any]], world=None) -> bool:
    """True when `dialogue` is a free letter (see the module docstring)."""
    if not isinstance(dialogue, dict) or dialogue.get("type") != "incoming_proposal":
        return False
    context = dialogue.get("context") if isinstance(dialogue.get("context"), dict) else {}
    if str((context or {}).get("proposal_type") or "") not in FREE_LETTER_KINDS:
        return False
    try:
        from backend.game_logic.call_to_arms import is_call_to_arms
        from backend.game_logic.moments import is_moment_letter
        from backend.game_logic.vassal import is_client_petition
        from backend.models.dialogue_manager import WAR_DECISION_LETTER_TYPES, _letter_kinds
        if is_moment_letter(dialogue) or is_client_petition(dialogue) or is_call_to_arms(dialogue):
            return False
        if _letter_kinds(dialogue) & WAR_DECISION_LETTER_TYPES:
            return False
    except Exception as exc:
        report(exc, "envoys.is_free_letter")
        return False
    return True


def counts_as_free(dialogue: Optional[Dict[str, Any]], world=None) -> bool:
    """A free letter while the seam is up — the one reading for every surface
    that treats a free letter apart from the rest (the desk, the End Turn
    warning, the map's envoy marks, the strip's letter clock, the Cabinet's
    lock). With the seam down nothing is free: every letter reads as it did
    before FUN-4."""
    return the_letters_wait_in_one_list() and is_free_letter(dialogue, world)


OPENED_KEY = "opened"


def mark_opened(dialogue: Optional[Dict[str, Any]]) -> None:
    """The player opened this free letter (its row in the Envoys list —
    `/mailbox/activate`, `/pending_envoy`) or answered it: from now it is
    answered like every other letter — a failed answer shows it again, and
    "Not Now" sets it aside. It still costs nothing to leave (it stays free
    for the desk's line and the End Turn warning), and it lapses with the turn
    as before, so the mark never outlives it."""
    if isinstance(dialogue, dict) and is_free_letter(dialogue):
        dialogue[OPENED_KEY] = True


def waits(dialogue: Optional[Dict[str, Any]], world=None) -> bool:
    """True when this letter waits in the Envoys list instead of opening
    itself (the seam up, a free letter, and not opened by the player)."""
    return (the_letters_wait_in_one_list() and is_free_letter(dialogue, world)
            and not bool((dialogue or {}).get(OPENED_KEY)))


def _held(world) -> List[Dict[str, Any]]:
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return []
    current = dm.peek()
    return ([current] if isinstance(current, dict) else []) + [d for d in dm.iter_queue() if isinstance(d, dict)]


def free_letters(world) -> List[Dict[str, Any]]:
    """Every free letter that waits, the active slot first — [] with the seam
    down."""
    if not the_letters_wait_in_one_list() or world is None:
        return []
    return [d for d in _held(world) if is_free_letter(d, world)]


def lapsing_free_count(world) -> int:
    """How many of `pending_lapsing_count`'s letters are free — the count the
    End Turn warning and the desk's TO DECIDE leave out. 0 with the seam
    down."""
    if not the_letters_wait_in_one_list() or world is None:
        return 0
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return 0
    turn = int(getattr(world, "current_turn", 0) or 0)
    try:
        return int(sum(1 for d in free_letters(world) if dm.item_lapses(d, turn)))
    except Exception as exc:
        report(exc, "envoys.lapsing_free_count")
        return 0


def _court(world, nation: str) -> str:
    try:
        from backend.game_logic.formations import formed_display_name
        return formed_display_name(world, nation)
    except Exception as exc:
        report(exc, "envoys._court: formed_display_name")
        from backend.display_names import humanize_entity_name
        return humanize_entity_name(str(nation))


def sender(dialogue: Dict[str, Any]) -> str:
    context = dialogue.get("context") if isinstance(dialogue.get("context"), dict) else {}
    return str(dialogue.get("target_nation") or (context or {}).get("source_nation") or "")


_KIND_WORDS = {"open_borders": "open borders", "non_aggression": "a pact", "opportunistic": "a pact",
               "friendly_gift": "a pact", "alliance": "an alliance", "defensive_alliance": "an alliance"}
# What a letter ASKS is read from its terms where they name it (a gift of
# friendship asks a pact, or open borders where the court is cool — W6-10);
# the gift is what the court PAYS, said apart (review, Dec 8: "They ask … a
# gift" read as the court asking France for gold).
_TERMS_WORDS = {"open_borders": "open borders", "non_aggression": "a pact",
                "alliance": "an alliance", "defensive_alliance": "an alliance"}
LINE_CAP = 90     # the desk's own row cap (`today.ROW_CAP`)
HEAD = "ENVOYS ({n}) — "   # the card's head for the line (`desk_lines.gd` writes it)


def desk_line(world) -> Optional[Dict[str, Any]]:
    """The desk's one Envoys line — {"text", "more", "n", "door"} — while a
    free letter waits; None when none does (the key is then absent, so a board
    with no letter carries the desk it always did). `text` fits the desk's row
    cap; `more` (the hover) says what they ask and what leaving them costs."""
    letters = free_letters(world)
    if not letters:
        return None
    courts: List[str] = []
    kinds: List[str] = []
    payers: List[str] = []
    lockers: List[str] = []
    for d in letters:
        name = _court(world, sender(d))
        if name and name not in courts:
            courts.append(name)
        if name and name not in lockers and shuts_the_cabinet(world, d):
            lockers.append(name)
        context = d.get("context") if isinstance(d.get("context"), dict) else {}
        label = str((context or {}).get("proposal_type") or "")
        terms = (context or {}).get("proposal") if isinstance((context or {}).get("proposal"), dict) else {}
        word = _TERMS_WORDS.get(str((terms or {}).get("type") or ""), "") or _KIND_WORDS.get(label, "")
        if word and word not in kinds:
            kinds.append(word)
        if label == "friendly_gift" and name and name not in payers:
            payers.append(name)
    # The head counts the list the row opens — the number the top bar's Envoys
    # (n) shows (`get_mailbox_count`) — and the words name the free letters,
    # then say how many others need an answer. FUN4-48 (the second M2 walk,
    # December 8, 2026): with Austria's priced letter waiting the top bar said
    # "Envoys (3)" and this row "ENVOYS (2) — Denmark and Hesse write", on one
    # screen. (A priced letter's own TO DECIDE row comes on its last turn
    # only, so the words say "needs an answer", never "under TO DECIDE".)
    n = len(letters)
    try:
        n = max(n, int(world.dialogue_manager.get_mailbox_count()))
    except Exception as exc:
        report(exc, "envoys.desk_line: get_mailbox_count")
    others = n - len(letters)
    tail = ("" if others <= 0 else " 1 other letter needs an answer." if others == 1
            else f" {others} other letters need an answer.")
    verb = "writes" if len(courts) == 1 else "write"
    # The body only: the card heads it "ENVOYS (n) — " as it heads THE PEACE
    # and THE WAR (`desk_lines.gd`), so the cap leaves the head its room.
    forms = []
    if lockers:
        # A great court's letter shuts the Cabinet until it is answered (the
        # user's ruling S14G-D3, `letter_locks_cabinet`): the line says so
        # where it would say "no answer is owed" (review, Dec 8, 2026).
        shut = "is" if len(lockers) == 1 else "are"
        if courts == lockers and len(courts) == 1:
            forms.append(f"{courts[0]} writes — the Cabinet stays shut until it is answered.")
        if 1 <= len(courts) <= 3:
            forms.append(f"{_and(courts)} {verb} — the Cabinet stays shut until {_and(lockers)} {shut} answered.")
        forms.append(f"{len(courts)} courts write — the Cabinet stays shut until {_and(lockers)} {shut} answered.")
        forms.append(f"{len(courts)} courts write — one keeps the Cabinet shut until answered.")
    else:
        if 1 <= len(courts) <= 3:
            forms.append(f"{_and(courts)} {verb}. No answer is owed.")
        if len(courts) > 1:
            forms.append(f"{len(courts)} courts write. No answer is owed.")
    if not forms:     # a letter that names no court (review, Dec 8: courts[-1] on an empty list)
        forms.append("A court writes. No answer is owed." if len(letters) == 1
                     else f"{len(letters)} letters wait. No answer is owed.")
    if tail:
        # every form with the others said; the shortest form alone, last, so a
        # crowded row still fits (the hover says the rest)
        forms = [f + tail for f in forms] + forms[-1:]
    text = next((f for f in forms if len(f) <= LINE_CAP - len(HEAD.format(n=n))), forms[-1])
    shut_line = ""
    if lockers:
        whose = _and([f"{c}'s" for c in lockers])
        shut_line = (f"{whose} letter stands unanswered — the Cabinet stays shut until it is answered "
                     f"or the turn ends. " if len(lockers) == 1 else
                     f"{whose} letters stand unanswered — the Cabinet stays shut until they are answered "
                     f"or the turn ends. ")
    more = ((f"They ask {_and(kinds)}. " if kinds else "")
            + (f"{_and(payers)} {'offers' if len(payers) == 1 else 'offer'} gold if you sign. " if payers else "")
            + shut_line
            + "Left unanswered, a letter like these ends with the turn and costs nothing — "
              "that court will not ask again for some seasons."
            + ("" if others <= 0 else
               " The list holds 1 other letter: leaving that one unanswered costs something." if others == 1
               else f" The list holds {others} other letters: leaving those unanswered costs something."))
    return {"text": text, "more": more, "n": int(n), "door": {"kind": "envoys"}}


def shuts_the_cabinet(world, dialogue: Optional[Dict[str, Any]]) -> bool:
    """This waiting letter keeps the Cabinet shut until it is answered (a great
    court's, by the user's ruling S14G-D3 — `DialogueManager.item_locks_cabinet`,
    the lock's one predicate)."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None or not isinstance(dialogue, dict):
        return False
    try:
        return bool(dm.item_locks_cabinet(dialogue))
    except Exception as exc:
        report(exc, "envoys.shuts_the_cabinet")
        return False


def _and(names: List[str]) -> str:
    """"A", "A and B", "A, B and C" — "" for none."""
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]
