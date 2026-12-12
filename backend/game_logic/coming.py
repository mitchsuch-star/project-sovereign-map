"""Row FUN, Session FUN-4 — "the turn diet": the strip of what is coming (December 8, 2026).

The Nov 28 review (`docs/GAMEPLAY_REVIEW_2026_11_28.md` §5.1): the game keeps
a dozen clocks — a march that arrives, a letter's last turn, a league
brewing, a conquest that rises unless held, a truce running out, the Congress
sitting, the judgement at turn 44 — and each lives on its own screen. The
strip puts them in one row of small icons on the main screen, each with the
turns left; hover names it and when, a press opens where it is decided.

ONE SOURCE. Every figure is read from the function the game ENDS it by:
  march     `strategic.order_turns_remaining` (the Ledger's own call: range-
            aware, `before_tick`, from where he stands — CC-X16)
  letter    the lapse's own predicate (`dialogue_manager.item_lapses`; a call
            to arms stands to the end of `call_to_arms.answer_by_turn`)
  league    `coalition.league_clock` (the coalition tick stepped with the
            board held still — its "declare")
  rises     `fear.rises_in` (the province window's count)
  truce     `diplomacy.ARMISTICE_DURATION` less `world.armistice_turns` (the
            advance that brings the count to the duration ends it —
            `diplomacy.armistice_ends_this_turn`'s own arithmetic)
  congress  the sitting's `ends_turn` (`congress.process_congress` proclaims
            or dissolves at the end of that turn)
  judged    `game_end.verdict_turn` (the Verdict is rendered at that turn's end)

THE FIGURE. `turns` = the End Turns until it happens (1 = when this turn ends);
`due` = the turn whose morning finds it done (`current_turn + turns`). The
words say the same: "when this turn ends", "in 3 turns".

THE FACE (FUN4-34). A chip says what it counts in words on its face — "History
judges in 38 turns", "Ney reaches Vienna in 2 turns", "Austria's letter lapses
when this turn ends" — never a bare figure: M2's first blind reading (December
8) read the judgement's chip, a medal and "38", as "the medal count". The last
turn says "when this turn ends", the hover's own words (FUN4-49): the second
reading read "The Bavarian Match lapses this turn", seen the morning after an
End Turn, as a letter that had lapsed in the turn just played. The hover keeps
the whole line and the door. A face never holds the End Turn button's name: the
walks press that button by its words, and a chip that held them made the press
ambiguous (the second reading's first walk, December 8).

A row is {kind, turns, due, line, face, door, system, region?}; the strip shows
the nearest first. `system` names the system the row belongs to, for the wake
(`wake.py`: a sleeping system's row is not shown). PURE: reads only. FOG: the
player's own corps, letters and conquests; diplomacy has no fog. ints only
(golden rule 2). No region scan (golden rule 8): the player's own provinces
are `get_nation_regions` (cached), his marshals the roster.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.display_names import humanize_entity_name
from backend.errors import report

KIND_ORDER = ("letter", "march", "rises", "league", "truce", "congress", "judged")
HORIZON = 12        # a clock further off than this many turns is not shown (the judgement always is)
MAX_ROWS = 12


def the_strip_is_shown() -> bool:
    """Row FUN, FUN-4 seam (one line to reverse). Down (False): no `coming`
    rides the replies and the client draws no strip."""
    return True


def _when(turns: int) -> str:
    return "when this turn ends" if int(turns) <= 1 else f"in {int(turns)} turns"


TITLE_FACE_MAX = 24     # a letter of state's title longer than this is "A letter of state" on the chip


def _face(what: str, turns: int) -> str:
    """The chip's face (FUN4-34): what it counts, then when — "when this turn
    ends" for a clock that runs out at this turn's end (FUN4-49: "this turn"
    alone read as the turn just played; the hover says "when this turn
    ends"), "in N turns" for the rest."""
    return f"{what} when this turn ends" if int(turns) <= 1 else f"{what} in {int(turns)} turns"


def _row(kind: str, turns: int, line: str, door: Dict[str, Any], system: str,
         now: int, region: str = "", what: str = "") -> Dict[str, Any]:
    turns = int(max(1, turns))
    out: Dict[str, Any] = {"kind": kind, "turns": turns, "due": int(now + turns),
                           "line": line, "face": _face(what, turns), "door": dict(door), "system": system}
    if region:
        out["region"] = region
    return out


def _court(world, nation: str) -> str:
    try:
        from backend.game_logic.formations import formed_display_name
        return formed_display_name(world, nation)
    except Exception as exc:
        report(exc, "coming._court: formed_display_name")
        return humanize_entity_name(str(nation))


# ── the readers ─────────────────────────────────────────────────────────────

def _marches(world, now: int) -> List[Dict[str, Any]]:
    from backend.commands import strategic as road
    player = str(world.player_nation)
    rows = []
    for m in world.marshals.values():
        order = getattr(m, "strategic_order", None)
        if (m.nation != player or order is None or int(getattr(m, "strength", 0) or 0) <= 0
                or getattr(m, "captured_by", "") or str(getattr(order, "command_type", "")) != "MOVE_TO"):
            continue
        from backend.game_logic.ledger import _is_halted
        if _is_halted(m):       # FA-N36: no count for a man who is not moving (the Ledger's own test)
            continue
        try:
            turns = int(road.order_turns_remaining(order, now, movement_range=getattr(m, "movement_range", 1),
                                                   before_tick=True, location=m.location))
        except Exception as exc:
            report(exc, "coming._marches: order_turns_remaining")
            continue
        if turns <= 0:
            continue
        dest = str(getattr(order, "target", "") or "")
        what = f"{humanize_entity_name(m.name)} reaches {humanize_entity_name(dest)}"
        rows.append(_row("march", turns, f"{what} {_when(turns)}.",
                         {"kind": "marshal", "marshal": m.name}, "marches", now, dest, what=what))
    return rows


def _letters(world, now: int) -> List[Dict[str, Any]]:
    """A PRICED letter's last turn (a free letter's end costs nothing — it is
    not a clock the player must beat)."""
    from backend.game_logic import envoys, moments
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return []
    rows = []
    held = ([dm.peek()] if isinstance(dm.peek(), dict) else []) + [d for d in dm.iter_queue() if isinstance(d, dict)]
    for d in held:
        if envoys.counts_as_free(d, world) or str(d.get("type") or "") not in dm.CURRENT_TURN_OFFER_TYPES:
            continue
        turns = 0
        if dm.item_lapses(d, now):
            turns = 1
        else:
            try:
                from backend.game_logic.call_to_arms import answer_by_turn, call_terms_of, is_call_to_arms
                if is_call_to_arms(d):
                    turns = int(answer_by_turn(call_terms_of(d))) - now + 1
                elif moments.is_moment_letter(d):
                    # FUN4-31: a letter of state stands to the end of its
                    # answer-by turn (`moments.answer_by_turn`, the figure
                    # `keeps_open` reads) — its clock is shown from the turn it
                    # arrives, as a call to arms' is, not only on its last turn
                    turns = moments.answer_by_turn(d) - now + 1
            except Exception as exc:
                report(exc, "coming._letters: keeps_open")
        if turns <= 0:
            continue
        rows.append(_row("letter", turns, f"{_letter_name(world, d)} lapses {_when(turns)} if you do not answer it.",
                         {"kind": "envoys"}, "envoys", now, what=f"{_letter_name(world, d, short=True)} lapses"))
    return rows


def _letter_name(world, d: Dict[str, Any], short: bool = False) -> str:
    """Whose letter, in the strip's words: a court's ("Austria's letter"); a
    letter of state by its own title ("The Bavarian Match" — FUN4-31: the walk
    of December 8 read "A court's letter" of the Cabinet's own affair, which no
    court wrote); a letter that names neither, "A letter". `short` (the chip's
    face): a title longer than `TITLE_FACE_MAX` is "A letter of state"."""
    from backend.game_logic import envoys, moments
    if moments.is_moment_letter(d):
        payload = d.get("popup_payload") if isinstance(d.get("popup_payload"), dict) else {}
        title = str((payload or {}).get("title") or d.get("proposal_terms_summary") or "").strip()
        if short and len(title) > TITLE_FACE_MAX:
            return "A letter of state"
        return title or "A letter of state"
    who = envoys.sender(d)
    court = _court(world, who) if who else ""
    return f"{court}'s letter" if court else "A letter"


def _league(world, now: int) -> List[Dict[str, Any]]:
    from backend.game_logic import coalition
    if getattr(world, "active_coalition", None):
        return []
    clock = coalition.league_clock(world) or {}
    declare = clock.get("declare")
    if declare is None or int(declare) <= 0:
        return []
    # the door is the threat figure's own (the Balance of Europe: which courts
    # fear France) — a league has no one court to open (review, Dec 8: the
    # Cabinet door with no court did nothing)
    return [_row("league", int(declare), f"A league against you is declared {_when(int(declare))} "
                 f"unless the courts' fear falls.", {"kind": "balance"}, "leagues", now,
                 what="A league is declared against you")]


def _rises(world, now: int) -> List[Dict[str, Any]]:
    from backend.game_logic import fear
    rows = []
    player = str(world.player_nation)
    for name in world.get_nation_regions(player) or []:
        region = world.regions.get(name) if isinstance(name, str) else name
        if region is None:
            continue
        try:
            turns = fear.rises_in(world, region)
        except Exception as exc:
            report(exc, "coming._rises: fear.rises_in")
            continue
        if turns is None:
            continue
        rname = str(getattr(region, "name", name))
        rows.append(_row("rises", int(turns), f"{humanize_entity_name(rname)} rises {_when(int(turns))} "
                         f"unless a corps or a garrison holds it.", {"kind": "region", "region": rname},
                         "fear", now, rname, what=f"{humanize_entity_name(rname)} rises"))
    return rows


def _truces(world, now: int) -> List[Dict[str, Any]]:
    from backend.game_logic import diplomacy as D
    player = str(world.player_nation)
    states = getattr(world, "diplomatic_states", {}) or {}
    elapsed_map = getattr(world, "armistice_turns", {}) or {}
    rows = []
    for nation in world.get_active_nations():
        if nation == player:
            continue
        key = world._make_diplo_key(player, nation)
        if states.get(key) != "ARMISTICE":
            continue
        turns = max(1, int(D.ARMISTICE_DURATION) - int(elapsed_map.get(key, 0) or 0))
        rows.append(_row("truce", turns, f"The truce with {_court(world, nation)} ends {_when(turns)}.",
                         {"kind": "war", "opponent": nation}, "wars", now,
                         what=f"Truce with {_court(world, nation)} ends"))
    return rows


def _congress(world, now: int) -> List[Dict[str, Any]]:
    from backend.game_logic import congress
    if not congress.armed(world):
        return []
    record = congress.record(world) or {}
    if record.get("status") != congress.SITTING:
        return []
    turns = int(record.get("ends_turn", now) or now) - now + 1
    return [_row("congress", turns, f"The Congress of Paris decides {_when(turns)}.",
                 {"kind": "congress"}, "congress", now, what="Congress of Paris decides")]


def _judged(world, now: int) -> List[Dict[str, Any]]:
    from backend.game_logic import game_end
    vt = game_end.verdict_turn(world)
    if vt is None or not game_end.endings_armed(world) or game_end.terminal_ending(world) is not None:
        return []
    turns = int(vt) - now + 1
    if turns <= 0:
        return []
    return [_row("judged", turns, f"History judges the Empire {_when(turns)} (turn {int(vt)}).",
                 {"kind": "congress"}, "judgement", now, what="History judges")]


_READERS = (_letters, _marches, _rises, _league, _truces, _congress, _judged)


def rows(world) -> List[Dict[str, Any]]:
    """Every clock now running, nearest first — [] with the seam down."""
    if not the_strip_is_shown() or world is None or not getattr(world, "player_nation", None):
        return []
    now = int(getattr(world, "current_turn", 0) or 0)
    out: List[Dict[str, Any]] = []
    for reader in _READERS:
        try:
            out.extend(reader(world, now))
        except Exception as exc:
            report(exc, f"coming.rows: {reader.__name__}")
    out = [r for r in out if r["turns"] <= HORIZON or r["kind"] == "judged"]
    out.sort(key=lambda r: (r["turns"], KIND_ORDER.index(r["kind"]) if r["kind"] in KIND_ORDER else 99))
    return out[:MAX_ROWS]
