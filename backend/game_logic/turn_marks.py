"""Row FUN, Session FUN-4 — "the turn diet": the turn told on the map (December 8, 2026).

The review (`docs/GAMEPLAY_REVIEW_2026_11_25.md` §5, FUN-4): "the turn told on
the map — icons where things happened". Row PW's replay already plays the
enemy's moves on the map, but its plaques go when it ends and cannot be
pressed. These MARKS stay until the next End Turn: a battle of the player's
corps, a province of his (or an ally's) that changed hands, a court that turned
against him (it declared war on him, joined the league against him or sent him
an ultimatum), and an envoy waiting at his court's capital. Each says its one
line on hover; a press opens it — the battle's report, the province's panel,
the court's Cabinet page, the letter.

ONE SOURCE. A mark is a row the turn's report already holds (`while_you_waited`
for the provinces and battles, `turn_head` for the courts that turned): the map
says nothing the report does not. The envoys are read live from the dialogue
manager on every reply (a letter answered takes its mark with it).

THE STORE. `world.moments["turn_marks"]` = {"turn": int, "marks": [...]} —
written by End Turn (`meta_executor._execute_end_turn`), replaced by the next,
carried whole by a save (`install`); a mark is shown only on the turn it was
written for. ints and strings only (golden rule 2). FOG: the digest's rows are
fogged where they are built; diplomacy has no fog. No region scan (golden rule
8): the marks are the rows, the capitals are one lookup each.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from backend.display_names import humanize_entity_name
from backend.errors import report

STORE_KEY = "turn_marks"
MAX_MARKS = 16
MARK_KINDS = ("battle", "lost", "gained", "allies", "turned", "envoy")
LINE_CAP = 220
REPORT_LINES = 5
# FUN4-63: every battle fought in one province joins its one mark (FUN4-33), so
# a mark holds up to four battles' reports — and a mark is stored through the
# same cleaner a save's is read back through (`stamp`), so the game before a
# save and after a load hold the same lines.
MARK_LINES_CAP = (REPORT_LINES + 1) * 4


def the_turn_is_told_on_the_map() -> bool:
    """Row FUN, FUN-4 seam (one line to reverse). Down (False): no mark is
    written or sent; the map shows only row PW's replay, as before."""
    return True


def _cap(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= LINE_CAP else text[: LINE_CAP - 1].rstrip() + "…"


def _moments(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    if not isinstance(value, dict):
        value = {}
        world.moments = value
    return value


# ── the store ────────────────────────────────────────────────────────────────

def _clean_mark(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "")
    region = str(raw.get("region") or "")
    if kind not in MARK_KINDS or not region:
        return None
    out: Dict[str, Any] = {"kind": kind, "region": region, "line": _cap(raw.get("line")),
                           "tone": str(raw.get("tone") or "info"), "open": str(raw.get("open") or "")}
    for key in ("nation",):
        if raw.get(key):
            out[key] = str(raw[key])
    lines = raw.get("lines")
    if isinstance(lines, list):
        out["lines"] = [_cap(x) for x in lines if str(x or "").strip()][:MARK_LINES_CAP]
    return out


def clean_store(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    marks = [m for m in (_clean_mark(x) for x in (raw.get("marks") or [])) if m]
    try:
        turn = int(raw.get("turn", -1))
    except (TypeError, ValueError):
        return {}
    return {"turn": turn, "marks": marks[:MAX_MARKS]} if marks else {}


def install(world, data: Dict[str, Any]) -> None:
    """`WorldState.from_dict`, beside the other installs: a save's
    `moments.turn_marks`, carried whole. Writes nothing when the save holds
    none (a world that never told a turn keeps `moments` as it was)."""
    moments = (data or {}).get("moments")
    store = clean_store(moments.get(STORE_KEY) if isinstance(moments, dict) else None)
    if store:
        _moments(world)[STORE_KEY] = store


# ── the marks of the turn that just turned ─────────────────────────────────

def _report_lines(battle_row: Dict[str, Any], phase: Optional[Dict[str, Any]],
                  own: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """The battle's report, in its own words: the digest's line, then the
    Berthier report's observation, the two commanders' lines and the war's
    cost (the `battle_report` for this place and these two men — the enemy
    phase's, or a battle his corps fought outside it, `while_you_waited.
    own_battles`: FUN4-46)."""
    out = [str(battle_row.get("line") or "")]
    place = str(battle_row.get("place") or "")
    pair = {str(battle_row.get("ours") or ""), str(battle_row.get("theirs") or "")} - {""}
    found: List[Dict[str, Any]] = []
    actions = [a for court in ((phase or {}).get("nations") or {}).values() if isinstance(court, dict)
               for a in court.get("actions") or []]
    for action in actions + list(own or []):
        br = action.get("battle_report") if isinstance(action, dict) else None
        cs = br.get("casualty_summary") if isinstance(br, dict) else None
        if not isinstance(cs, dict) or len(pair) < 2:
            continue
        names = {humanize_entity_name(str(cs.get("attacker_name") or "")),
                 humanize_entity_name(str(cs.get("defender_name") or ""))}
        if pair <= names:
            found.append({"br": br, "where": str(action.get("battle_name") or "")})
    if not found:
        return [x for x in out if x]
    # the same two men can meet twice in a night: the battle named for the place first
    best = next((f for f in found if place and place in f["where"]), found[0])
    for key in ("observation", "marshal_voice", "enemy_voice", "morale_line", "campaign_cost_note"):
        said = str(best["br"].get(key) or "").strip()
        if said and said not in out:
            out.append(said)
    return [x for x in out if x][: REPORT_LINES + 1]


def _capital(world, nation: str) -> str:
    try:
        return str(world.get_nation_capital(nation) or "")
    except Exception as exc:
        report(exc, "turn_marks._capital: get_nation_capital")
        return ""


def build(world, digest: Optional[Dict[str, Any]], head: Optional[Dict[str, Any]],
          phase: Optional[Dict[str, Any]] = None,
          own: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """The marks of the turn that just turned — the report's own rows, each at
    its province. [] when nothing of his happened. `own`: the battles his
    corps fought outside the enemy phase (`while_you_waited.own_battles`,
    both sides flat), whose reports a battle mark opens too."""
    digest = digest if isinstance(digest, dict) else {}
    marks: List[Dict[str, Any]] = []
    seen = set()

    def add(mark: Dict[str, Any]) -> None:
        key = (mark["kind"], mark["region"])
        if mark["region"] and key not in seen and len(marks) < MAX_MARKS:
            seen.add(key)
            marks.append(mark)

    # FUN4-33: one mark a province, so every battle fought there joins it (the
    # walk of December 8: two battles at Milan, the mark named only the first —
    # "no winner" — while the report said one was lost)
    by_place: Dict[str, List[Dict[str, Any]]] = {}
    for row in digest.get("battles") or []:
        if isinstance(row, dict):
            by_place.setdefault(str(row.get("place") or ""), []).append(row)
    for place, fought in by_place.items():
        tones = [{"won": "good", "lost": "bad"}.get(str(r.get("result") or ""), "warn") for r in fought]
        line = _cap(str(fought[0].get("line") or "") if len(fought) == 1 else _battles_line(place, tones))
        # FUN4-52 (the press of December 8): the report under the mark never
        # says the mark's own line again — the hover and the log both said it
        # twice. A count line keeps each battle's own line under it.
        report_rows = [_cap(x) for r in fought for x in _report_lines(r, phase, own)]
        add({"kind": "battle", "region": place, "line": line, "tone": _worst(tones), "open": "report",
             "lines": [x for x in report_rows if x != line]})
    for key, kind, tone in (("lost", "lost", "bad"), ("gained", "gained", "good"),
                            ("friends_lost", "allies", "bad"), ("friends_gained", "allies", "good")):
        for row in digest.get(key) or []:
            if isinstance(row, dict):
                add({"kind": kind, "region": str(row.get("region") or ""), "line": _cap(row.get("line")),
                     "tone": tone, "open": "province"})
    rows = list((head or {}).get("lines") or []) + list((head or {}).get("rest") or [])
    for row in rows:
        # one court a mark: the head's line for several courts ("Prussia and
        # Russia turned against you") names no one court, so its mark would
        # open no Cabinet page — each court's own row (in the fold) marks its
        # capital (review, Dec 8, 2026)
        if (isinstance(row, dict) and row.get("kind") == "turned" and row.get("region")
                and row.get("nation")):
            add({"kind": "turned", "region": str(row["region"]), "line": _cap(row.get("text")),
                 "tone": str(row.get("tone") or "bad"), "open": "court", "nation": str(row["nation"])})
    return marks


def _battles_line(place: str, tones: List[str]) -> str:
    """Several battles in one province, in the report's own words
    (`turn_head._kind_line`'s count): "2 battles at Milan: 1 lost, 1 with no
    winner." """
    parts = []
    for tone, words in (("good", "won"), ("bad", "lost"), ("warn", "with no winner")):
        if tones.count(tone):
            parts.append(f"{tones.count(tone)} {words}")
    return f"{len(tones)} battles at {humanize_entity_name(place)}" + (": " + ", ".join(parts) if parts else "") + "."


def _worst(tones: List[str]) -> str:
    """A mark's tone for its battles: a loss outweighs, then a draw."""
    return "bad" if "bad" in tones else ("warn" if "warn" in tones else "good")


def stamp(world, digest: Optional[Dict[str, Any]], head: Optional[Dict[str, Any]],
          phase: Optional[Dict[str, Any]] = None,
          own: Optional[List[Dict[str, Any]]] = None) -> None:
    """End Turn: the marks of the turn that just turned replace the last
    turn's (`meta_executor._execute_end_turn`, after the report's head). A
    turn with none clears the store, so a mark never outlives its turn."""
    if not the_turn_is_told_on_the_map() or world is None:
        return
    try:
        # FUN4-63: through the load's own cleaner, so a save round-trips whole
        store = clean_store({"turn": int(getattr(world, "current_turn", 0) or 0),
                             "marks": build(world, digest, head, phase, own)})
        moments = getattr(world, "moments", None)
        if store:
            _moments(world)[STORE_KEY] = store
        elif isinstance(moments, dict) and STORE_KEY in moments:
            del moments[STORE_KEY]
    except Exception as exc:
        report(exc, "turn_marks.stamp")


# ── what the map draws ──────────────────────────────────────────────────────

def _envoy_marks(world) -> List[Dict[str, Any]]:
    """An envoy waiting, at his court's capital — one mark a court, read live
    from the letters held (a letter answered takes its mark with it)."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return []
    from backend.game_logic import envoys
    held = ([dm.peek()] if isinstance(dm.peek(), dict) else []) + [d for d in dm.iter_queue() if isinstance(d, dict)]
    out: List[Dict[str, Any]] = []
    courts: Dict[str, Dict[str, Any]] = {}
    mailbox_types = getattr(dm, "SOFT_STOP_MAILBOX_TYPES", frozenset())
    turn = int(getattr(world, "current_turn", 0) or 0)
    for d in held:
        if str(d.get("type") or "") not in mailbox_types:
            continue
        nation = envoys.sender(d)
        if not nation or nation == str(getattr(world, "player_nation", "") or ""):
            continue
        capital = _capital(world, nation)
        if not capital:
            continue
        row = courts.get(nation)
        if row is None:
            row = {"kind": "envoy", "region": capital, "nation": nation, "open": "letter",
                   "tone": "info", "n": 0, "free": 0, "due": 0, "shut": 0}
            courts[nation] = row
            out.append(row)
        row["n"] += 1
        if envoys.shuts_the_cabinet(world, d):
            row["shut"] += 1
        if envoys.counts_as_free(d, world):
            row["free"] += 1
        else:
            # a priced letter that ends with THIS turn (a call to arms stands to
            # its own answer-by turn — the lapse's one predicate says which)
            try:
                if dm.item_lapses(d, turn):
                    row["due"] += 1
            except Exception as exc:
                report(exc, "turn_marks._envoy_marks: item_lapses")
        if "mailbox_id" not in row and d.get("mailbox_id") is not None:
            row["mailbox_id"] = int(d.get("mailbox_id") or 0)
    for row in out:
        court = envoys._court(world, row["nation"])
        n, free, due = int(row.pop("n")), int(row.pop("free")), int(row.pop("due"))
        shut = int(row.pop("shut"))
        if free == n and shut:
            # a great court's courtesy: no price at the turn's end, but the
            # Cabinet waits on it (the user's ruling S14G-D3; review, Dec 8)
            row["tone"] = "warn"
            row["line"] = (f"{court}'s envoy waits in Envoys — the Cabinet stays shut until the letter "
                           f"is answered or the turn ends." if n == 1 else
                           f"{n} letters from {court} wait in Envoys — the Cabinet stays shut until they "
                           f"are answered or the turn ends.")
            continue
        if free == n:
            row["line"] = (f"{court}'s envoy waits in Envoys — no answer is owed." if n == 1
                           else f"{n} letters from {court} wait in Envoys — no answer is owed.")
            continue
        row["tone"] = "warn"
        if due and n == 1:
            row["line"] = f"{court}'s envoy waits — answer before the turn ends, or the letter lapses."
        elif due:
            row["line"] = (f"{n} letters from {court} wait — "
                           + ("one lapses" if due == 1 else f"{due} lapse") + " when this turn ends.")
        else:
            row["line"] = (f"{court}'s envoy waits — an answer is owed." if n == 1
                           else f"{n} letters from {court} wait — an answer is owed.")
    return out[:MAX_MARKS]


def marks(world) -> List[Dict[str, Any]]:
    """The marks the map draws now: the turn's own (only on the turn they were
    written for) and the envoys waiting. [] with the seam down."""
    if not the_turn_is_told_on_the_map() or world is None:
        return []
    out: List[Dict[str, Any]] = []
    try:
        store = (getattr(world, "moments", None) or {}).get(STORE_KEY)
        if isinstance(store, dict) and int(store.get("turn", -1)) == int(getattr(world, "current_turn", 0) or 0):
            out.extend(copy.deepcopy(store.get("marks") or []))
    except Exception as exc:
        report(exc, "turn_marks.marks: the store")
    try:
        out.extend(_envoy_marks(world))
    except Exception as exc:
        report(exc, "turn_marks.marks: the envoys")
    return out
