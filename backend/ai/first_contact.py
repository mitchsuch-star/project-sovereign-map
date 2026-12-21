"""First contact — what Berthier says to a player who has typed something
that is neither an order nor a question about the board.

The keyless first-contact report (September 23, 2026) drove 92 wild
sentences at the shipped fast parser and found ONE canned reply fitting
everything: a greeting, `quit`, `undo`, `what now`, `I'm stuck` and `win the
war` all drew the same "Forgive me, Sire, but I cannot interpret that order"
— a reply that never once names `help`, `what can I do` or `status`, and
never points `quit` / `restart` / `undo` at the pause menu. A stuck player
was handed the one sentence that could not unstick them.

This module is the ONE source for that first contact — the vocabulary the
mock chain routes on AND the copy the help executor prints — so the two can
never drift, and so Berthier's shrug can quote the same three doors.

Design rules (all pinned in `tests/test_first_contact_keyless.py`):

* **Anchored, whole-line, closed vocabulary.** Every pattern matches the
  WHOLE address-stripped line. An order addressed to a marshal ("Ney, go
  back") never reaches this desk — the address is a marshal's name, not the
  desk's — and no order verb the parser knows appears in any pattern.
* **Nothing is relayed.** Every kind here is answered by `help` (free) or by
  the `status` desk's `options` answer (free). No AP, no state, no LLM.
* **The desk runs BEFORE the question arm and the order chain** in
  `llm_client._parse_with_mock_chain`, and never in front of the literal
  argument commands (`save`, `load`, `debug`, cheats).
* **Fail closed.** A line the desk does not recognise returns None and the
  parse continues exactly as before.
* **One fenced exception: the sea desk** (row FUN, S16 — FUN5-81, December
  14, 2026; `ai/sea_desk.py`, kind `the_sea`). The user typed "how do you
  move navy to strait"; nothing on the board moves a fleet, and "move the
  fleet to the Mediterranean" drew "Region 'Mediterranean' not found". That
  desk reads a line that would MOVE a fleet and a question about a strait.
  Its patterns anchor at the line's START (never past a marshal's name) and
  the fleet must be what the verb moves; a line the Admiralty's own reader
  takes for a posture or another errand (`naval.derive_posture`) is left to
  it. Pinned in `tests/test_s16_the_sea_answers.py`.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional
from backend.errors import report
# S14G-16 (Pre-Deploy S14h part 2, October 26, 2026): every "press <letter>" below
# goes through the ONE hint — the bare key types into the command line.
from backend.ai.counsel import key_hint

# ── the lever ────────────────────────────────────────────────────────────

# ── the three doors (quoted by the shrug, the greeting and the goal) ──────
THREE_DOORS = ("Type 'what can I do' for the orders this board will take, "
               "'status' for the state of the board, or 'help' for the "
               "full command reference.")
ESCAPE_MENU_LINE = ("The Emperor's own affairs — saving, loading, the "
                    "settings, a new campaign, the main menu — are on the "
                    "pause menu: press Esc.")
CABINET_DOOR = "For any matter of state, press F1 for the Cabinet."

# The kinds the help executor answers here; `options` is answered by the
# question desk (`question_desk._answer_options`) so the counsel stays ONE
# source with Berthier's shrug and the "what can I do" question.
#
# GE-3: `congress` is minted by the mock chain's Congress route, not by
# `first_contact_route` — a QUESTION about the Congress of Paris ("can we
# summon the congress?") fails closed into `help`, and this desk is where the
# help executor's answer for it lives, beside the goal it completes. Read off
# `backend.game_logic.congress`'s own public API, so the answer and the
# executor's refusal are the same sentence.
# Row FUN, S16 (FUN5-81): `the_sea` — a line that would MOVE a fleet, or that
# asks of a strait ("how do you move navy to strait", the user's own words).
# Its vocabulary and its copy are `ai/sea_desk.py`'s.
# Row FUN, S16: `thanks` — a line that is nothing but a word of thanks.
# Row FUN, FUN-6 (S16-6, S16-4): `how_to` — how do I recruit / move / get gold
# / end my turn / make peace, in two or three sentences naming the order and
# the button; `cheek` — an insult said to Berthier, answered in character.
# Their vocabulary and their copy are `ai/plain_answers.py`'s.
FIRST_CONTACT_HELP_KINDS = frozenset({"greeting", "escape_menu", "undo", "goal",
                                      "congress", "laws", "designs", "the_sea",
                                      "thanks", "how_to", "cheek"})
FIRST_CONTACT_KINDS = FIRST_CONTACT_HELP_KINDS | {"options"}

_ADDRESS_RE = re.compile(
    r"^\s*(?:(?:marshal|general|chief\s+of\s+staff|monsieur)\s+)?berthier\s*[,:!?]?\s*",
    re.IGNORECASE)
_TRAIL = r"(?:\s+(?:please|now|then|berthier|sire|again|already))*"

_GREETING_RE = re.compile(
    r"^(?:hello|hi|hey|hiya|howdy|greetings|salutations|bonjour|salut|yo|sup"
    r"|good\s+(?:morning|day|afternoon|evening)|what'?s\s+up|how\s+are\s+you"
    r"|how\s+goes\s+it|how\s+do\s+you\s+do|berthier)"
    r"(?:\s+(?:there|berthier|sire|general|marshal|everyone|all|again|to\s+you|"
    r"my\s+friend))*" + _TRAIL + r"$", re.IGNORECASE)

# Row FUN, S16 (December 16, 2026): a word of thanks drew "I cannot interpret
# that order". Only a line that is NOTHING but thanks: "Ney, attack Mack,
# thank you" is still Ney's order (the aside is cut before the read), and
# "good work, Ney" names a man, so it is not this desk's.
_THANKS_RE = re.compile(
    r"^(?:(?:ok(?:ay)?|good|great|fine|right|very\s+well|excellent|perfect|splendid)[,\s]+)?"
    r"(?:(?:many\s+|much\s+)?thanks(?:\s+(?:a\s+lot|very\s+much|so\s+much"
    r"|for\s+(?:that|this|the\s+help|your\s+help)))?"
    r"|thank\s+you(?:\s+(?:very\s+much|so\s+much|kindly"
    r"|for\s+(?:that|this|the\s+help|your\s+help)))?"
    r"|thx|cheers|merci(?:\s+beaucoup)?|much\s+obliged|well\s+done|good\s+(?:work|job)"
    r"|that(?:\s+will\s+be|'s|\s+is)\s+all(?:\s+for\s+now)?)"
    r"(?:[,\s]+(?:berthier|sire|my\s+friend|old\s+friend))*"
    r"(?:[,\s]+that(?:\s+will\s+be|'s|\s+is)\s+all(?:\s+for\s+now)?)?"
    + _TRAIL + r"$", re.IGNORECASE)

_ESCAPE_RE = re.compile(
    r"^(?:(?:i\s+(?:want|need|would\s+like|wish)\s+to\s+|let\s+me\s+|can\s+i\s+"
    r"|how\s+do\s+i\s+|how\s+to\s+|how\s+can\s+i\s+)?"
    r"(?:"
    r"(?:quit|exit|leave|close|pause|restart|reload|resume)"
    r"(?:\s+(?:the|this|my))?(?:\s+(?:game|campaign|war\s+room|app|program|session))?"
    r"|(?:go\s+(?:to\s+)?(?:the\s+)?)?(?:main\s+|pause\s+|game\s+)?menu"
    r"|options|settings|preferences|config(?:uration)?|volume|sound|music"
    r"|full\s*screen|resolution|graphics"
    r"|new\s+game|new\s+campaign|start\s+(?:over|again|afresh|a\s+new\s+(?:game|campaign))"
    r"|begin\s+again|restart\s+the\s+(?:game|campaign|war)"
    r"|(?:i\s+)?(?:give\s+up|resign|quit)|i\s+quit|surrender\s+the\s+game"
    r"|load\s+(?:a\s+|my\s+|the\s+|an?\s+earlier\s+)?(?:save|saved\s+game|save\s+file|game|campaign)"
    r"|save\s+(?:my\s+|the\s+|this\s+)?(?:game|progress|campaign)"
    r"|save"
    r")"
    r")" + _TRAIL + r"$", re.IGNORECASE)

_UNDO_RE = re.compile(
    r"^(?:(?:can\s+i\s+|how\s+do\s+i\s+|how\s+can\s+i\s+|i\s+want\s+to\s+|let\s+me\s+|please\s+)?"
    r"(?:undo|un-do|redo|revert|rewind|go\s+back|take\s+(?:that|it|this)\s+back"
    r"|take\s+back\s+(?:that|the\s+last|my\s+last)(?:\s+\w+)?)"
    r"(?:\s+(?:that|it|this|the\s+last\s+\w+|my\s+last\s+\w+|a\s+turn|the\s+turn|"
    r"that\s+order|that\s+move|that\s+command))?"
    r"|oops|whoops|i\s+didn'?t\s+mean\s+(?:that|it|to)|that\s+was\s+a\s+mistake"
    r"|wrong\s+(?:order|command|marshal|man)|i\s+made\s+a\s+mistake"
    r")" + _TRAIL + r"$", re.IGNORECASE)

_STUCK_RE = re.compile(
    r"^(?:what\s+now|now\s+what|what\s+next|what(?:'s|\s+is)\s+next|and\s+now"
    r"|(?:so\s+|and\s+)?then\s+what|what\s+then|so\s+what\s+now|what\s+else"
    r"|what\s+(?:to\s+do|do\s+(?:i|we)\s+do|should\s+(?:i|we)\s+do|shall\s+(?:i|we)\s+do"
    r"|can\s+(?:i|we)\s+do|could\s+(?:i|we)\s+do|must\s+(?:i|we)\s+do|ought\s+(?:i|we)\s+(?:to\s+)?do"
    r"|am\s+i\s+(?:supposed|meant)\s+to\s+do|are\s+we\s+(?:supposed|meant)\s+to\s+do"
    r"|do\s+you\s+(?:suggest|advise|recommend|think|propose)"
    r"|would\s+you\s+(?:do|suggest|advise|recommend|propose)"
    r"|are\s+(?:my|our|the)\s+(?:options|choices|moves))"
    r"(?:\s+(?:now|next|today|first|here|this\s+turn))?"
    r"|i(?:'m|\s+am|m)\s+(?:stuck|lost|confused|not\s+sure(?:\s+what\s+to\s+do)?"
    r"|at\s+a\s+loss|out\s+of\s+ideas)|stuck|lost|confused"
    r"|(?:i\s+(?:have|got)\s+|i've\s+(?:got\s+)?)?no\s+(?:idea|clue)(?:\s+what\s+to\s+do)?"
    r"|i\s+(?:don'?t|do\s+not)\s+know(?:\s+what\s+to\s+do(?:\s+next)?)?|idk|dunno"
    r"|any\s+(?:ideas?|suggestions?|advice|tips|thoughts|recommendations?)"
    r"|suggestions?|ideas?|advice|advise\s+me|counsel\s+me|guide\s+me"
    r"|help\s+me(?:\s+out)?|i\s+need\s+help|i\s+need\s+advice|what\s+are\s+my\s+choices"
    r")" + _TRAIL + r"$", re.IGNORECASE)

_GOAL_RE = re.compile(
    r"^(?:win|win\s+(?:the|this)\s+(?:war|game|campaign)"
    r"|(?:how\s+(?:do|can|could|would|should)\s+(?:i|we|you)\s+|how\s+to\s+)win"
    r"(?:\s+(?:the|this)\s+(?:war|game|campaign))?"
    # S16 (December 15, 2026): "what is MY goal" was shrugged off while "what
    # is THE goal" was answered — a first-hour reader's own line.
    r"|what(?:'s|\s+is|\s+are)\s+(?:the|my|our)\s+(?:next\s+|first\s+|main\s+)?"
    r"(?:goals?|objectives?|point|aims?|object|purpose|mission|task"
    r"|win\s+conditions?|victory\s+conditions?)"
    r"(?:\s+(?:of\s+(?:the|this)\s+(?:game|campaign|war)|here|now|today))?"
    r"|what\s+(?:am\s+i|are\s+we)\s+(?:aiming|playing|fighting|going)\s+for"
    r"|what\s+should\s+(?:i|we)\s+(?:aim|go|play)\s+for"
    # FUN-6 (S16-9): the goal asked as advice — "what should my goal be"
    r"|what\s+should\s+(?:my|our)\s+(?:next\s+|first\s+|main\s+)?(?:goals?|objectives?|aims?"
    r"|priorit(?:y|ies)|focus|plan)\s+be"
    r"|what\s+should\s+(?:i|we)\s+(?:aim\s+(?:at|for)|focus\s+on|work\s+towards?|prioriti[sz]e)"
    r"|what\s+(?:am\s+i|are\s+we)\s+(?:supposed|meant|trying)\s+to\s+(?:do|achieve|accomplish)"
    r"|what\s+do\s+(?:i|we)\s+need\s+to\s+do\s+to\s+win"
    r"|how\s+do\s+(?:i|we|you)\s+play(?:\s+(?:this|the\s+game))?"
    r"|how\s+does\s+(?:this|the\s+game|it)\s+work|what\s+is\s+this(?:\s+game)?"
    r"|explain\s+the\s+game|what\s+do\s+i\s+do\s+here|what\s+is\s+the\s+game"
    r")" + _TRAIL + r"$", re.IGNORECASE)

# Bare `save …` and a bare `load` are the executor's own literal-argument
# meta-commands (they save and list saves today) and must keep working; the
# desk never stands in front of them.
_LITERAL_META_PREFIXES = ("save", "/debug", "debug ")


def _desk_text(text: str) -> str:
    """The line the desk reads: address stripped, trimmed, one-spaced,
    trailing punctuation dropped, lowercase."""
    line = _ADDRESS_RE.sub("", str(text or ""))
    line = re.sub(r"\s+", " ", line).strip().strip("!.,;:?").strip()
    return line.lower()


def first_contact_route(text: str) -> Optional[Dict]:
    """The first-contact kind of `text`, or None.

    Returns `{"kind": ..., "asked": <original>}` for a greeting, a word for
    the pause menu (`escape_menu`), an undo (`undo`), a stuck phrasing
    (`options` — answered by the question desk) or a question about the
    goal of the game (`goal`). None for everything else, including every
    line that starts with a literal-argument meta-command.
    """
    raw = str(text or "")
    lowered = raw.strip().lower()
    if not lowered or lowered.startswith(_LITERAL_META_PREFIXES) or lowered == "load":
        return None
    # A bare question mark is the oldest "what now" there is.
    if lowered.strip("?! .") == "" and "?" in lowered:
        return {"kind": "options", "asked": raw}
    line = _desk_text(raw)
    if not line:
        # A bare "Berthier" / "Berthier?" is a greeting to the desk itself.
        return ({"kind": "greeting", "asked": raw}
                if _ADDRESS_RE.match(raw) else None)
    if line in ("berthier",) or _GREETING_RE.match(line):
        return {"kind": "greeting", "asked": raw}
    if _THANKS_RE.match(line):
        return {"kind": "thanks", "asked": raw}
    from backend.ai import plain_answers
    if plain_answers.is_cheek(line):          # FUN-6 (S16-4)
        return {"kind": "cheek", "asked": raw}
    if _UNDO_RE.match(line):
        return {"kind": "undo", "asked": raw}
    if _ESCAPE_RE.match(line):
        return {"kind": "escape_menu", "asked": raw}
    if _GOAL_RE.match(line):
        return {"kind": "goal", "asked": raw}
    if plain_answers.how_to_route(line) is not None:     # FUN-6 (S16-6)
        return {"kind": "how_to", "asked": raw}
    if _STUCK_RE.match(line):
        return {"kind": "options", "asked": raw}
    # Row FUN, S16 (FUN5-81): the sea desk — no order moves a fleet, and a
    # strait's hover holds why it is closed and what would open it.
    from backend.ai import sea_desk
    if sea_desk.route(line) is not None:
        return {"kind": "the_sea", "asked": raw}
    return None


# ── the answers ──────────────────────────────────────────────────────────

def _counsel(world, limit: int = 3) -> List[str]:
    """The ONE counsel source (`ai/counsel.what_can_i_do`), or []."""
    if world is None:
        return []
    try:
        from backend.ai.counsel import what_can_i_do
        return list(what_can_i_do(world, getattr(world, "player_nation", None),
                                  limit=limit) or [])
    except Exception as exc:
        report(exc, "first_contact._counsel: import backend.ai.counsel")
        return []


def _standing_order_holder(world) -> Optional[str]:
    """The display name of the first player marshal under a standing order,
    so the undo answer can name the one thing that CAN be stood down."""
    if world is None:
        return None
    try:
        from backend.display_names import humanize_entity_name
        for marshal in world.get_player_marshals():
            if getattr(marshal, "strategic_order", None):
                return humanize_entity_name(marshal.name)
    except Exception as exc:
        report(exc, "first_contact._standing_order_holder: import backend.display_names")
        return None
    return None


def _endings_armed(world) -> bool:
    """GE-1 R7: the scenario authored the campaign's endings."""
    if world is None:
        return False
    try:
        from backend.game_logic.game_end import endings_armed
        return bool(endings_armed(world))
    except Exception as exc:
        report(exc, "first_contact._endings_armed: import backend.game_logic.game_end")
        return False


def _is_open_ended(world) -> bool:
    """A Europe world whose scenario authors NO endings plays sandbox (the
    bare flag world, the tutorial). GE-1 R7 re-pointed this: where the
    scenario arms the endings (the 1805 campaign), the campaign is judged and
    can fall, and the goal answer names both. The legacy world keeps its own
    objectives line."""
    if world is None:
        return True
    try:
        if _endings_armed(world):
            return False
        return bool(getattr(world, "sandbox_mode", True))
    except Exception as exc:
        report(exc, "first_contact._is_open_ended: _endings_armed")
        return True


_SMALL_WORDS = frozenset({"a", "an", "the", "of", "and", "in", "on", "at"})


def _tier_title_case(text: str) -> str:
    """'A REIGN OF TRIUMPH' → 'A Reign of Triumph' (never `str.title()`,
    which gives 'A Reign Of Triumph' — verification round)."""
    words = str(text or "").lower().split()
    return " ".join(w if (i and w in _SMALL_WORDS) else w[:1].upper() + w[1:]
                    for i, w in enumerate(words))


def _congress_goal_clause(world) -> tuple[str, bool]:
    """GE-3: the WIN, named beside the Verdict and the Fall with the
    scenario's own numbers — the Congress of Paris and the Imperial Peace
    (ENDGAME_PLAN §2). Returns `(clause, signed)`; the clause is '' where no
    Congress is armed (the bare flag world, the tutorial), so those answers
    are byte-unchanged."""
    try:
        from backend.game_logic import congress, game_end
        if not congress.armed(world):
            return "", False
        if congress.imperial_peace_signed(world):
            if congress.imperial_peace_route(world) == "universal_monarchy":
                return ("The reign is WON, Sire: no great power remains to "
                        "contest the order — the Universal Monarchy stands, "
                        "and the Imperial Peace is proclaimed. "), True
            return ("The reign is WON, Sire: Europe recognized the new order "
                    "at the Congress of Paris, and the Imperial Peace is "
                    "signed. "), True
        need = int(congress.hold_titled(world))
        have = int(congress.titled(world)["count"])
        quiet = int(game_end.cfg(world, "title_turns",
                                 game_end.TITLE_TURNS_DEFAULT))
        turns = int(congress.congress_turns(world))
        capital = world.get_nation_capital(
            getattr(world, "player_nation", "")) or "the capital"
    except Exception as exc:
        report(exc, "first_contact._congress_goal_clause: import backend.game_logic")
        return "", False
    return (f"The reign is WON at the Congress of Paris, Sire: hold {need} "
            f"TITLED provinces — homeland, ceded by treaty, a client's soil, or "
            f"held {quiet} quiet turns ({have} today) — summon the Congress "
            f"from the Cabinet ({congress.SUMMON_CONTROL}), and for its "
            f"{turns} turns keep them, {capital} and the Emperor's freedom, "
            f"declare no war, and win every great power's recognition: that is "
            f"the Imperial Peace. "), False


def _ladder_clause(world) -> str:
    """Row FUN, Session FUN-3: the goal ladder's next goal for the typed goal
    answer (`goal_ladder.answer_clause`) — '' with no ladder authored."""
    try:
        from backend.game_logic import goal_ladder
        return goal_ladder.answer_clause(world) if world is not None else ""
    except Exception as exc:
        report(exc, "first_contact._ladder_clause: goal_ladder.answer_clause")
        return ""


def _judged_goal(world) -> str:
    """GE-1: the goal answer on a world whose endings are armed — the
    Verdict and the Fall, named with the scenario's own numbers. GE-3: and
    the win before both — the Congress of Paris."""
    from backend.game_logic import fall, game_end
    from backend.game_logic.calendar import calendar_label
    vt = game_end.verdict_turn(world) or 0
    label = calendar_label(getattr(world, "start_date", ""), vt) if vt else ""
    when = f"{label} (turn {vt})" if label else f"turn {vt}"
    soil = int(game_end.cfg(world, "fall_grace_turns", fall.FALL_GRACE_TURNS))
    chains = int(game_end.cfg(world, "captivity_grace_turns",
                              fall.CAPTIVITY_GRACE_TURNS))
    # The Fall is not "before the Verdict" only — the clocks keep ticking
    # after it; and the chains clock counts turns of WAR with the captor
    # (review round).
    fall_clause = (f"a realm reduced to one province, or left with no corps "
                   f"and no marshal to commission, falls after {soil} turns "
                   f"of war; an Emperor held prisoner through {chains} turns "
                   f"of war with his captor is deposed; and an Emperor who "
                   f"leads from the front can die with his corps")
    tail = (" Take provinces, keep the Emperor free and the marshals loyal, "
            "and make peace on your own terms. The Strategic Ledger "
            f"(press {key_hint('T')}) "
            "keeps the score and the Cabinet (F1) holds every court.")
    # GE-3: the win leads — the Congress of Paris — and the Verdict and the
    # Fall follow it; "Sire" is said once.
    won, signed = _congress_goal_clause(world)
    sire = "" if won else ", Sire"
    verdict = next((r for r in game_end.endings(world)
                    if r.get("cause") == game_end.CAUSE_VERDICT), None)
    if verdict is not None:
        # Rendered already: name what history said, in the past tense — on
        # the date it was SAID (verification round: a pre-GE-1 save loaded
        # after the authored turn is judged when it is next ended, and the
        # answer named the authored date the end screen contradicted).
        v_turn = int(verdict.get("turn", vt) or vt)
        v_label = str(verdict.get("calendar_label") or "")
        when = f"{v_label} (turn {v_turn})" if v_label else f"turn {v_turn}"
        tier = str(((verdict.get("summary") or {}).get("verdict") or {})
                   .get("title") or "").strip()
        judged = (f"History has judged the reign{sire}, at the end of {when}: "
                  f"{_tier_title_case(tier) if tier.isupper() else tier}. "
                  if tier else
                  f"History rendered its Verdict at the end of {when}{sire}. ")
        return (f"{won}{judged}The campaign goes on, and the Empire can still "
                f"fall — {fall_clause}.{tail}")
    head = ("The reign will be judged, Sire:" if not won else
            "The reign will still be judged:" if signed else
            "Short of that, the reign will be judged:")
    return (f"{won}{head} at the end of {when} history "
            f"renders its Verdict, and the campaign goes on after it. At any "
            f"time the Empire can fall — {fall_clause}.{tail}")


_SWEETENER_ASKED_RE = re.compile(r"\brecogni[sz]|\brecognition\b|\bsweeten")


def _named_court(world, asked: str) -> Optional[str]:
    """The great power a Congress question names — by key, printed name or
    seat ("London", "St Petersburg") — or None."""
    from backend.display_names import display_nation
    from backend.game_logic import congress
    low = (asked or "").lower()
    for court in congress.great_powers(world):
        forms = {court.lower(), display_nation(court).lower(),
                 congress.seat(world, court).lower()}
        if any(form and re.search(r"\b" + re.escape(form) + r"\b", low)
               for form in forms):
            return court
    return None


def _congress_answer(asked: str, world) -> str:
    """GE-3: a question about the Congress of Paris, ANSWERED and never
    executed — the gate terms before a summons, the table while it sits.
    Every figure and every refusal is read off `game_logic.congress`'s own
    public API, so this answer and the executor's refusal are the same
    sentence (shown = applied)."""
    from backend.game_logic import congress
    relayed = " Nothing has been relayed."
    if world is None:
        return (f"The Congress of Paris, Sire, is how the reign is won: with "
                f"{congress.HOLD_TITLED} titled provinces the Emperor may "
                f"summon the powers from the Cabinet "
                f"({congress.SUMMON_CONTROL}), and for {congress.CONGRESS_TURNS} "
                f"turns every great power answers.{relayed}")
    if not congress.armed(world):
        return ("There is no Congress of Paris in this campaign, Sire — its "
                "rules are not authored here." + relayed)
    from backend.ai.counsel import surface_pointer
    from backend.display_names import display_nation
    pointer = surface_pointer("congress")
    table = f" The table is on {pointer}." if pointer else ""
    phase = congress.phase(world)
    if phase == "concluded":
        if congress.imperial_peace_route(world) == "universal_monarchy":
            return ("The Imperial Peace is proclaimed, Sire — no great power "
                    "remained to contest the order, and there is no Congress "
                    "left to summon." + relayed)
        # SF-RR7: what the peace bought, as its page stamped it.
        bought = congress.stamped_bought_line(world)
        return ("The Imperial Peace is signed, Sire — Europe recognized the "
                "new order at the Congress of Paris, and there is no Congress "
                "left to summon." + (f" {bought}" if bought else "") + relayed)
    if phase == "ended":
        return ("The campaign has ended, Sire — no Congress will sit." + relayed)
    from backend.game_logic import game_end
    per = int(game_end.cfg(world, "sweetener_per_1000",
                           congress.SWEETENER_PER_1000))
    cap = int(game_end.cfg(world, "sweetener_cap", congress.SWEETENER_CAP))
    from backend.display_names import plural
    sweetener = (f"A sweetener is laid at the table — the Cabinet's Offer Gold "
                 f"for Recognition (F1 → the court): +{per} for every 1,000 gold, at most "
                 f"+{cap} a court, and "
                 f"{plural(congress.SWEETENER_DP_COST, 'diplomatic point')} "
                 f"to carry it.")
    if phase == "sitting":
        parts = [f"{congress.state_line(world)}."]
        court = _named_court(world, asked)
        if court:
            row = congress.answer(world, court)
            line = (f"{congress.seat(world, court)}: {display_nation(court)} "
                    f"{row['stance']}")
            if row.get("reason"):
                line += f" — {row['reason']}"
            if row["stance"] not in congress.SATISFIED:
                price = (congress.price(world, court, row) or {}).get("text")
                if price:
                    line += f"; the price: {price}"
            parts.append(line + ".")
        else:
            blocker = congress.counsel(world)
            if blocker:
                line = (f"The greatest blocker is {display_nation(blocker['court'])}, "
                        f"which {blocker['stance']}")
                if blocker.get("reason"):
                    line += f" — {blocker['reason']}"
                if blocker.get("price"):
                    line += f"; the price: {blocker['price']}"
                parts.append(line + ".")
            else:
                ends = int((congress.record(world) or {}).get("ends_turn") or 0)
                parts.append("Every great power recognizes, is shut out or is "
                             "gone — hold, and the Imperial Peace is signed at "
                             f"the end of turn {ends}.")
        # The BREACH, never the condition ("The hold is failing: Paris held").
        from backend.campaign_log import congress_dissolve_reason
        broken = [congress_dissolve_reason(t["key"], t["text"])
                  for t in congress.hold_conditions(world) if not t.get("met")]
        if broken:
            parts.append("The hold is failing: " + "; ".join(broken) + ".")
        parts.append(sweetener)
        return " ".join(parts) + table + relayed
    terms = congress.gate_terms(world)
    listed = "; ".join(("✓ " if t["met"] else "✗ ") + str(t["text"])
                       for t in terms)
    refusal = congress.summon_refusal(world, skip_admin=False)
    if refusal is None:
        verdict = (f"It can be summoned this morning, Sire, from the Cabinet "
                   f"({congress.SUMMON_CONTROL}) — "
                   f"{plural(congress.SUMMON_DP_COST, 'diplomatic point')} "
                   f"and 1 administrative action, and it cannot be undone.")
    else:
        verdict = f"Not yet, Sire: {refusal}"
    text = f"The Congress of Paris — {listed}. {verdict}"
    # SR-1c: the held provinces and the road each has to title.
    roads = game_end.title_roads(world, getattr(world, "player_nation", "France"))
    if roads:
        text += (" The held provinces and their roads: "
                 + "; ".join(r["short"] for r in roads[:6])
                 + (f"; and {len(roads) - 6} more" if len(roads) > 6 else "") + ".")
    if _SWEETENER_ASKED_RE.search((asked or "").lower()):
        text += (" A sweetener is paid only at the table, while the Congress "
                 "sits.")
    return text + table + relayed


# The session exit of September 28, 2026 (its residue). R2: a question that
# NAMES a law ("what does the Code Abroad do?") is answered with what it does
# (its authored `says`), not its price alone. R3: a refused law's line had
# said its price twice ("3,000 gold, then 150 gold a turn — the Artillery
# Reserve costs 3,000 gold; the treasury holds 800"); the refusal's own
# sentence keeps only what the court holds.


def _refusal_after_the_price(refusal: str) -> str:
    """`law_refusal`'s price sentence ("X costs N gold; the treasury holds
    M.") without the price the line has already said; any other refusal
    whole."""
    head, sep, holds = refusal.partition("; ")
    if not sep or " costs " not in head:
        return refusal
    if holds.startswith("the treasury holds"):
        return holds
    if holds.startswith("the court holds"):
        return holds.rstrip(".") + " authority."
    return refusal


def _laws_answer(asked: str, world) -> str:
    """SR-5r RF-1: a question about the laws, ANSWERED and never executed —
    the court's deck, each law's state and price read off
    `game_logic.reforms`'s own predicate and price (shown = applied)."""
    from backend.game_logic import reforms
    relayed = " Nothing has been enacted."
    player = getattr(world, "player_nation", "") if world is not None else ""
    rows = [r for r in reforms.deck(world, player)] if world is not None else []
    if not rows:
        return "There are no laws of state in this campaign, Sire." + relayed
    # RF-4b: the law the question names leads; what is in force is said
    # first of all.
    named = reforms.law_named_in(world, player, asked)
    if named is not None:
        rows = [named] + [r for r in rows if r is not named]
    in_force = [reforms.display_name(r) for r in reforms.laws_in_force(world, player)]
    lines = [("In force: " + ", ".join(in_force) + ".") if in_force
             else "No law is in force."]
    for row in rows:
        name = reforms.display_name(row)
        name = name[0].upper() + name[1:]
        upkeep = int(row.get("upkeep", 0) or 0)
        says = (str(row.get("says") or "").strip()
                if row is named else "")
        if says and not says.endswith("."):
            says += "."
        if reforms.is_in_force(row):
            lines.append(f"{name} is in force (since turn {int(row['enacted_turn'])}, "
                         f"{upkeep:,} gold a turn).")
            if says:
                lines.append(says)
            continue
        quote = reforms.restoration_price(world, player, row)
        unit = "gold" if quote["currency"] == "gold" else "authority"
        price = f"{int(quote['price']):,} {unit}"
        if quote["arrears"]:
            price += (f" and {int(quote['arrears']):,} gold in arrears — it "
                      f"disperses in {int(quote['disperses_after'])} turn"
                      f"{'s' if int(quote['disperses_after']) != 1 else ''}")
        refusal = reforms.law_refusal(world, player, str(row.get("id")))
        if refusal:
            refusal = _refusal_after_the_price(refusal)
        state = ("ready to enact" if not refusal
                 else refusal[0].lower() + refusal[1:].rstrip("."))
        lines.append(f"{name}: {price}, then {upkeep:,} gold a turn — {state}.")
        if says:
            lines.append(says)
    return ("The laws of state, Sire. " + " ".join(lines)
            + " Say 'enact <law>' to enact one, or 'repeal <law>' to strike "
              f"one down; the Laws tab (press {key_hint('T', then='8')}) "
              "keeps them all."
            + relayed)


def _designs_goal_clause(world) -> str:
    """VP-1: the goal answer's head — condition (c), the door, the road
    (`imperial_designs.goal_clause`); '' when the world authors no designs."""
    if world is None:
        return ""
    from backend.game_logic import imperial_designs
    return imperial_designs.goal_clause(world)


def _designs_answer(world) -> str:
    """VP-1: "what are our designs" — the roads, each design ✓ / ✗."""
    from backend.game_logic import imperial_designs
    if world is None:
        return (f"The Emperor's designs, Sire, are three roads — the Protector of the "
                f"Rhine, the Crowns of Italy, the Continental System — and one "
                f"proclamation that cannot be undone, in the Cabinet "
                f"({imperial_designs.DESIGNS_CONTROL}). Nothing has been relayed.")
    return "Berthier unrolls the map. \"" + imperial_designs.designs_answer(world) + "\""


def answer_first_contact(kind: str, asked: str, world) -> Optional[str]:
    """Berthier's answer for a `FIRST_CONTACT_HELP_KINDS` kind, or None."""
    if str(kind or "") == "laws":
        return _laws_answer(asked, world)
    if str(kind or "") == "congress":
        # GE-3 — the question desk for the Congress; needs no counsel lines.
        return _congress_answer(asked, world)
    if str(kind or "") == "designs":
        # VP-1 (S14b part 2): each design ✓ / ✗, off the one payload.
        return _designs_answer(world)
    if str(kind or "") == "the_sea":
        from backend.ai import sea_desk
        return sea_desk.answer(world, asked)
    if str(kind or "") in ("how_to", "cheek"):
        # Row FUN, FUN-6: free, short, and nothing is done.
        from backend.ai import plain_answers
        return (plain_answers.how_to_answer(asked, world) if kind == "how_to"
                else plain_answers.cheek_answer(asked))
    if str(kind or "") == "thanks":
        # Row FUN, S16: free, short, and it says nothing was done.
        return ("Berthier inclines his head. \"At your service, Sire. The staff "
                "is ready for your next order.\"")
    kind = str(kind or "")
    counsel = _counsel(world)
    first = f" This morning, '{counsel[0]}' would be carried out at once." if counsel else ""
    # S14E-X80: an attack named here is taught with its free preview, as the
    # TODAY list does (S14E-24) -- the hint reads the lines THIS answer names.
    from backend.game_logic.dispatch import attack_preview_hint
    if first:
        _hint = attack_preview_hint(counsel[:1])
        first += f" {_hint}" if _hint else ""
    if kind == "greeting":
        return (f"Berthier bows. \"Sire. The army stands ready for your "
                f"orders.{first} {THREE_DOORS} {CABINET_DOOR} "
                f"Esc opens the pause menu.\"")
    if kind == "escape_menu":
        return (f"Berthier sets down his pen. \"That is the Emperor's own "
                f"business, Sire, not the army's. {ESCAPE_MENU_LINE} "
                f"Nothing has been relayed.\"")
    if kind == "undo":
        holder = _standing_order_holder(world)
        cancel = (f" {holder}'s standing order can be stood down — "
                  f"'cancel {holder}' — and that is free."
                  if holder else
                  " A standing march or hold can be stood down with "
                  "'cancel <marshal>', free.")
        # Row PW part 3: an order CAN be taken back while it has shown and
        # rolled nothing (`take_back.py`, the Take back button, Ctrl+Z); this
        # answer is reached only when the last one stands — and says why.
        from backend.commands import take_back as _take_back
        stands = str(_take_back.offer(world).get("why") or "")
        if _take_back.a_taken_order_can_be_taken_back() and stands:
            return (f"Berthier shakes his head. \"{stands} An order can be taken "
                    f"back only until it shows you something new, starts a "
                    f"fight or raises a question, Sire.{cancel} An earlier day "
                    f"can be recalled from a saved game on the pause menu (Esc). "
                    f"Nothing has been relayed.\"")
        return (f"Berthier shakes his head. \"There is no unsaying an order "
                f"once relayed, Sire — what has gone out has gone out.{cancel} "
                f"An earlier day can be recalled from a saved game on the "
                f"pause menu (Esc). Nothing has been relayed.\"")
    if kind == "goal":
        # Row FUN, Session FUN-3 (the sibling of the desk's NEXT GOAL line):
        # the ladder's next goal leads every road of this answer — '' on a
        # world with no ladder, so every other answer stays byte-unchanged.
        ladder = _ladder_clause(world)
        if _endings_armed(world):
            # VP-1 (S14b part 2, the record §6.6): condition (c) leads, then
            # the road page and the road — '' on a world with no designs.
            goal = ladder + _designs_goal_clause(world) + _judged_goal(world)
        elif ladder:
            goal = ladder
        elif _is_open_ended(world):
            goal = ("This campaign is played open-ended, Sire — there is no "
                    "laurel to be handed out; the war is the game. Take "
                    "provinces, keep the marshals loyal and the treasury "
                    "whole, and make peace on your own terms. The Strategic "
                    f"Ledger (press {key_hint('T')}) keeps the score and the "
                    "Cabinet (F1) holds every court.")
        else:
            goal = ("The campaign's objectives are on the Strategic Ledger, "
                    f"Sire (press {key_hint('T')}) — that is the measure of "
                    "the war.")
        today = ""
        if counsel:
            today = " Today: " + "; ".join(f"'{line}'" for line in counsel[:3]) + "."
            _hint = attack_preview_hint(counsel[:3])
            if _hint:
                today += f" {_hint}"
        return f"Berthier unrolls the map. \"{goal}{today} {THREE_DOORS}\""
    return None
