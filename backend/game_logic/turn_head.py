"""Row FUN, Session FUN-4 — "the turn diet": the report's head (December 8, 2026).

The review (`docs/GAMEPLAY_REVIEW_2026_11_25.md` §2 P3): "A turn is mostly
reading. Four actions against a flood of text. What only this game has —
marshals who argue, natures that clash — is buried among routine lines." The
Nov 28 play opened turn 2 on some seventy lines of log. Row PW already says
first what changed for the player (`while_you_waited`); this module cuts that
first word to FIVE LINES AT MOST, its heading one of them (`HEAD_ROWS`), folds
the rest beneath them (folded, never cut), and gives the turn's best marshal
line a place of its own.

THE HEAD — `turn_head` on every End Turn reply (`meta_executor.
_execute_end_turn` builds it; both End Turn roads, `/command` and the battle
hand's `_the_turn_goes_on`, carry it through `_apply_command_result_layers`):

    {"lines": [{"text", "tone", "kind", "region"?}, ...],   # HEAD_ROWS at most
     "rest":  [{"text", "tone", "kind", "region"?}, ...],   # every row the lines fold
     "more":  int}                                          # len(rest)

The lines, in this order:
  1. what changed for the player, ONE LINE A KIND, the kinds in the order
     KIND_ORDER — a province of his lost, a battle of his corps, a court turned
     against him (it declared war on him, joined the league against him, or
     sent him an ultimatum), a province he took, the enemy now beside him, his
     allies' provinces. A kind with one row says that row's own words; a kind
     with several names them in one line, and every row stands whole in
     `rest`. A quiet turn says so in one line;
  2. the turn's best marshal line, when there is one — it takes a slot (the
     plan's fork, one line to reverse: `the_marshal_takes_a_slot`): a marshal
     who attacked on his own for glory, else a marshal who asked to be heard
     this turn, else the first thing one of his commanders SAID after a battle
     of the turn (`battle_report.marshal_voice`, the report's own order);
  3. a goal met while the turn turned, beneath (the goal ladder's own words).
The change kinds take the slots the marshal line and the goal leave; a kind
that finds none is folded whole into `rest`.

PURE: reads the reply's pieces and the world; writes nothing. FOG: every row is
the digest's (fogged where it is built) or the player's own; diplomacy has no
fog. ints only (golden rule 2). No region scan (golden rule 8): the courts are
`get_active_nations()`, the log is read from its end back to the turn.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.display_names import humanize_entity_name
from backend.errors import report

# The report's five lines are the lines a reader meets above the fold, and the
# box's own heading ("WHAT CHANGED FOR YOU", drawn by the client; the log's
# "What changed for you" title) is one of them — M1's rule, written first,
# leaves out only the window's title. So the turn's rows are four at most
# (FUN4-29: a full head of five rows under its heading made six).
HEAD_MAX = 5
HEAD_ROWS = HEAD_MAX - 1
# The change kinds, most pressing first (the order the head names them in).
KIND_ORDER = ("lost", "battle", "turned", "gained", "beside", "allies")
NAMES_IN_A_LINE = 3
LINE_CAP = 220

QUIET_LINE = "Nothing of yours changed hands and none of your corps fought."


def the_report_is_five_lines() -> bool:
    """Row FUN, FUN-4 seam (one line to reverse). Down (False): no `turn_head`
    rides the End Turn reply, and the client tells the turn as row PW did — the
    box's whole digest, the log's whole morning report."""
    return True


def the_marshal_takes_a_slot() -> bool:
    """The plan's fork (one line to reverse): the turn's best marshal line
    takes a slot of the five. A function, not a module flag, so the
    code-health ratchet's lever count does not grow (CODE-1)."""
    return True


# ── the "before" (read as End Turn is pressed) ──────────────────────────────

def before(world) -> Dict[str, Any]:
    """What the head compares with when the turn has turned: the courts at war
    with the player, the league's members against him, the ultimatums that
    wait on him, and the petition that stands. {} with the seam down."""
    if not the_report_is_five_lines() or world is None:
        return {}
    try:
        return {"turn": int(getattr(world, "current_turn", 0) or 0),
                "foes": sorted(_foes(world)),
                "league": sorted(_league(world)),
                "ultimatums": sorted(_ultimatums(world)),
                "petition": _petition_key(world)}
    except Exception as exc:
        report(exc, "turn_head.before")
        return {}


def _player(world) -> str:
    return str(getattr(world, "player_nation", "") or "")


def _foes(world) -> set:
    player = _player(world)
    out = set()
    for nation in world.get_active_nations():
        if nation == player:
            continue
        try:
            if world.get_diplomatic_state(player, nation) == "WAR":
                out.add(str(nation))
        except Exception as exc:
            report(exc, "turn_head._foes: get_diplomatic_state")
    return out


def _league(world) -> set:
    league = getattr(world, "active_coalition", None) or {}
    if not isinstance(league, dict):
        return set()
    if str(league.get("target_nation") or _player(world)) != _player(world):
        return set()
    return {str(m) for m in (league.get("members") or []) if m}


def _ultimatums(world) -> set:
    """The courts whose ultimatum waits on the player (the dialogue slot and
    its queue — the ONE store of pending letters)."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return set()
    out = set()
    rows = ([dm.peek()] if dm.peek() else []) + list(dm.iter_queue())
    for d in rows:
        if isinstance(d, dict) and d.get("type") == "incoming_ultimatum":
            sender = str(d.get("target_nation") or (d.get("context") or {}).get("source_nation") or "")
            if sender:
                out.add(sender)
    return out


def _petition_speaker(petition) -> str:
    """Who asks (the jealousy module's own reading: `speaker`, else the
    context's marshal)."""
    if not isinstance(petition, dict):
        return ""
    context = petition.get("context") if isinstance(petition.get("context"), dict) else {}
    return str(petition.get("speaker") or context.get("marshal") or petition.get("marshal") or "")


def _petition_key(world) -> str:
    petition = getattr(world, "pending_marshal_petition", None)
    if not isinstance(petition, dict):
        return ""
    # the key the head compares: kind, who asks, the title
    return f"{petition.get('kind') or ''}|{_petition_speaker(petition)}|{petition.get('title') or ''}"


# ── the head ────────────────────────────────────────────────────────────────

def build(world, result: Dict[str, Any], before_the_turn: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The head of an End Turn's report — see the module docstring. {} with the
    seam down or nothing to compare with (a resumed close)."""
    if not the_report_is_five_lines() or world is None or before_the_turn is None:
        return {}
    try:
        return _build(world, result or {}, before_the_turn)
    except Exception as exc:
        report(exc, "turn_head.build")
        return {}


def _build(world, result: Dict[str, Any], was: Dict[str, Any]) -> Dict[str, Any]:
    digest = result.get("while_you_waited") if isinstance(result.get("while_you_waited"), dict) else {}
    kinds = _kinds(world, digest, was)
    marshal = _marshal_line(world, result, was)
    goals = _goal_lines(world)
    reserved = (1 if (marshal and the_marshal_takes_a_slot()) else 0) + (1 if goals else 0)
    room = max(1, HEAD_ROWS - reserved)
    lines: List[Dict[str, Any]] = []
    rest: List[Dict[str, Any]] = []
    present = [k for k in KIND_ORDER if kinds.get(k)]
    if not present:
        lines.append({"text": QUIET_LINE, "tone": "info", "kind": "quiet"})
    for k in present:
        rows = kinds[k]
        if len(lines) < room:
            lines.append(_kind_line(world, k, rows))
            if len(rows) > 1:
                rest.extend(rows)
        else:
            rest.extend(rows)
    if marshal:
        lines.append(marshal)
    if goals:
        lines.append(goals[0])
        rest.extend(goals[1:])
    lines = lines[:HEAD_ROWS]
    for row in lines + rest:
        row["text"] = _cap(str(row.get("text") or ""))
    return {"lines": lines, "rest": rest, "more": int(len(rest))}


def _cap(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= LINE_CAP else text[: LINE_CAP - 1].rstrip() + "…"


def _pointer(kind: str) -> str:
    """A screen named in the house form (`counsel.surface_pointer`: "the
    Generals screen (press G, or Alt+G while you type)") — never a bare "(G)"."""
    try:
        from backend.ai.counsel import surface_pointer
        return surface_pointer(kind) or ""
    except Exception as exc:
        report(exc, f"turn_head._pointer: {kind}")
        return ""


def _row(text: str, tone: str, kind: str, region: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {"text": text, "tone": tone, "kind": kind}
    if region:
        out["region"] = region
    return out


def _kinds(world, digest: Dict[str, Any], was: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Every row of the turn, by kind — each row in its own whole words."""
    out: Dict[str, List[Dict[str, Any]]] = {k: [] for k in KIND_ORDER}
    for r in digest.get("lost") or []:
        out["lost"].append(_row(str(r.get("line") or ""), "bad", "lost", str(r.get("region") or "")))
    for r in digest.get("battles") or []:
        tone = {"won": "good", "lost": "bad"}.get(str(r.get("result") or ""), "warn")
        row = _row(str(r.get("line") or ""), tone, "battle", str(r.get("place") or ""))
        # the two commanders and the place: the client's "⚔ View the field"
        # finds the phase's own battle by them (`enemy_phase_dialog._wyw_field_link`)
        for key in ("ours", "theirs", "place", "result"):
            if r.get(key):
                row[key] = str(r[key])
        out["battle"].append(row)
    out["turned"] = _turned_rows(world, was)
    for r in digest.get("gained") or []:
        out["gained"].append(_row(str(r.get("line") or ""), "good", "gained", str(r.get("region") or "")))
    for r in digest.get("beside") or []:
        out["beside"].append(_row(str(r.get("line") or ""), "warn", "beside", str(r.get("at") or "")))
    for r in digest.get("friends_lost") or []:
        out["allies"].append(_row(str(r.get("line") or ""), "bad", "allies", str(r.get("region") or "")))
    for r in digest.get("friends_gained") or []:
        out["allies"].append(_row(str(r.get("line") or ""), "good", "allies", str(r.get("region") or "")))
    # the digest counts what it does not list: the head counts them too (the
    # fold's own figure), so "+n more" is never smaller than the truth
    for k, key in (("lost", "lost_more"), ("battle", "battles_more"), ("gained", "gained_more"),
                   ("beside", "beside_more")):
        extra = int(digest.get(key, 0) or 0)
        if extra > 0:
            more = _row(f"… and {extra} more of the same — in {_pointer('dispatch')}.", "info", k)
            more["extra"] = int(extra)
            out[k].append(more)
    for k in KIND_ORDER:
        out[k] = [r for r in out[k] if str(r.get("text") or "").strip()]
    return out


def _court(world, nation: str) -> str:
    try:
        from backend.game_logic.formations import formed_display_name
        return formed_display_name(world, nation)
    except Exception as exc:
        report(exc, "turn_head._court: formed_display_name")
        return humanize_entity_name(str(nation))


def _turned_rows(world, was: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The courts that turned against the player while the turn turned: a war
    declared on him, the league joined against him, an ultimatum sent him."""
    rows: List[Dict[str, Any]] = []
    try:
        new_foes = sorted(_foes(world) - set(was.get("foes") or []))
        new_league = sorted(_league(world) - set(was.get("league") or []) - set(new_foes))
        new_ultimatums = sorted(_ultimatums(world) - set(was.get("ultimatums") or []))
    except Exception as exc:
        report(exc, "turn_head._turned_rows")
        return rows
    for nation in new_foes:
        rows.append(_row(f"{_court(world, nation)} is now at war with you.", "bad", "turned",
                         _capital(world, nation)))
        rows[-1]["nation"] = str(nation)
    for nation in new_league:
        rows.append(_row(f"{_court(world, nation)} joined the league against you.", "bad", "turned",
                         _capital(world, nation)))
        rows[-1]["nation"] = str(nation)
    for nation in new_ultimatums:
        # A lapsed ultimatum is not a defiance (no grudge, `dialogue_manager`
        # CURRENT_TURN_OFFER_TYPES) — what it does while it waits is shut
        # the Cabinet (S14G-D3); the line says that, never a price it lacks.
        rows.append(_row(f"{_court(world, nation)} sent you an ultimatum — it shuts the Cabinet "
                         f"until you answer it or the turn ends.",
                         "warn", "turned", _capital(world, nation)))
        rows[-1]["nation"] = str(nation)
    return rows


def _capital(world, nation: str) -> str:
    try:
        return str(world.get_nation_capital(nation) or "")
    except Exception as exc:
        # CODE-3: a broad handler speaks through backend/errors.py (the
        # code-health ratchet refuses a silent one outside its residue).
        report(exc, "turn_head._capital: get_nation_capital")
        caps = getattr(world, "nation_capitals", None) or {}
        return str(caps.get(nation) or "") if isinstance(caps, dict) else ""


def _names(rows: List[Dict[str, Any]], field: str = "region") -> List[str]:
    seen: List[str] = []
    for r in rows:
        name = str(r.get(field) or "")
        if name and name not in seen:
            seen.append(name)
    return seen


def _listed(names: List[str], total: int = 0) -> str:
    shown = names[:NAMES_IN_A_LINE]
    extra = max(len(names), int(total or 0)) - len(shown)
    if extra > 0:
        return ", ".join(shown) + f" and {extra} more"
    if len(shown) <= 1:
        return "".join(shown)
    return ", ".join(shown[:-1]) + " and " + shown[-1]


def _kind_line(world, kind: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One line for a kind: the row's own words when it is alone, else the
    rows named together."""
    real = [r for r in rows if r.get("region") or kind in ("turned",)]
    if len(rows) == 1:
        return dict(rows[0])
    first_region = str((real[0] if real else rows[0]).get("region") or "")
    n = (len(real) or len(rows)) + sum(int(r.get("extra", 0) or 0) for r in rows)
    if kind == "lost":
        text = f"You lost {n} provinces: {_listed(_names(real), n)}."
        tone = "bad"
    elif kind == "gained":
        text = f"You took {n} provinces: {_listed(_names(real), n)}."
        tone = "good"
    elif kind == "battle":
        tones = [str(r.get("tone") or "") for r in real]
        parts = []
        if tones.count("good"):
            parts.append(f"{tones.count('good')} won")
        if tones.count("bad"):
            parts.append(f"{tones.count('bad')} lost")
        if tones.count("warn"):
            parts.append(f"{tones.count('warn')} with no winner")
        text = f"Your corps fought {n} battles" + (": " + ", ".join(parts) if parts else "") + "."
        tone = "bad" if tones.count("bad") > tones.count("good") else ("good" if tones.count("good") else "warn")
    elif kind == "turned":
        courts = [str(r.get("text") or "").split(" is now", 1)[0].split(" joined", 1)[0].split(" sent", 1)[0]
                  for r in rows]
        text = f"{_listed(courts)} turned against you."
        tone = "bad"
    elif kind == "beside":
        text = f"{n} enemy forces moved next to yours: {_listed(_names(real), n)}."
        tone = "warn"
    else:
        bad = [r for r in real if r.get("tone") == "bad"]
        good = [r for r in real if r.get("tone") == "good"]
        parts = []
        if bad:
            parts.append(f"lost {_listed(_names(bad))}")
        if good:
            parts.append(f"took {_listed(_names(good))}")
        text = "Your allies " + " and ".join(parts) + "."
        tone = "bad" if bad else "good"
    return _row(text, tone, kind, first_region)


def with_woke(head: Dict[str, Any], woke: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The head with each system that woke this turn (`wake.tick`) as one
    line: after the change lines, in the head while there is room, else at
    the head of the fold. PURE: a new dict."""
    out = {"lines": [dict(r) for r in head.get("lines") or []],
           "rest": [dict(r) for r in head.get("rest") or []]}
    rows = []
    for w in woke or []:
        if not (w or {}).get("text"):
            continue
        row = _row(_cap(str(w.get("text") or "")), "info", "woke")
        row["system"] = str(w.get("system") or "")
        rows.append(row)
    # The first wake stands in the head even when it is full — it explains a
    # mark the player sees appear this turn (review, Dec 8: it fell behind
    # "+n more"); the line it displaces opens the fold. A second wake the
    # same night waits at the head of the fold.
    displaced = folded = 0
    for i, row in enumerate(rows):
        if len(out["lines"]) < HEAD_ROWS:
            out["lines"].append(row)
        elif i == 0 and out["lines"]:
            out["rest"].insert(0, out["lines"].pop())
            out["lines"].append(row)
            displaced = 1
        else:
            out["rest"].insert(displaced + folded, row)
            folded += 1
    out["more"] = int(len(out["rest"]))
    return out


# ── the marshal line ────────────────────────────────────────────────────────

def _glory_line(world, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A marshal who went at the enemy for glory while the turn turned, in
    the attack's own beat ("Murat, hungry for glory, has attacked Mack
    without waiting for orders." — `jealousy.process_autonomous_attacks`'s
    `jealousy_autonomous_attack` event, among the turn's own events), at the
    place he fought. FUN4-46 (the second M2 walk, December 8, 2026): the line
    was read off the attack's `message` — the battle's own combat text, "[Combat]
    Murat leads the charge! (Bold: +15% attack) …" — and stood in the report
    as the marshal's words. With no beat, the attack is said from its battle;
    never from its combat text."""
    player = _player(world)
    places: Dict[str, str] = {}
    foes: Dict[str, str] = {}
    for attack in result.get("jealousy_attacks") or []:
        if not isinstance(attack, dict):
            continue
        who = str(attack.get("jealousy_autonomous") or "")
        for event in attack.get("events") or []:
            if isinstance(event, dict) and event.get("type") == "battle":
                places.setdefault(who, str(event.get("location") or event.get("region_name") or ""))
                d = event.get("defender") if isinstance(event.get("defender"), dict) else {}
                foes.setdefault(who, str(d.get("name") or ""))
    for event in result.get("tactical_events") or []:
        if (isinstance(event, dict) and event.get("type") == "jealousy_autonomous_attack"
                and str(event.get("nation") or player) == player and str(event.get("message") or "").strip()):
            who = str(event.get("marshal") or "")
            return _row(str(event["message"]).strip(), "voice", "marshal", places.get(who, ""))
    for who, place in places.items():
        if who:
            foe = humanize_entity_name(foes.get(who, "")) or "the enemy"
            at = f" at {humanize_entity_name(place)}" if place else ""
            return _row(f"{humanize_entity_name(who)} went at {foe}{at} without waiting for orders.",
                        "voice", "marshal", place)
    return None


def _marshal_line(world, result: Dict[str, Any], was: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The turn's best marshal line — see the module docstring — or None."""
    glory = _glory_line(world, result)
    if glory:
        return glory
    try:
        if _petition_key(world) and _petition_key(world) != str(was.get("petition") or ""):
            petition = getattr(world, "pending_marshal_petition", None) or {}
            title = str(petition.get("title") or "")
            speaker = _petition_speaker(petition)
            who = humanize_entity_name(speaker) if speaker else ""
            if title and who and who in title:
                # the title names him already ("Marshal Lannes seeks an
                # audience" — review, Dec 8: the line said his name twice)
                return _row(f"{title}. His card is on {_pointer('marshals')}.", "voice", "marshal")
            if title and who and "marshals" not in title.lower():
                # Pressed on the run's ninth turn: "An account is asked at
                # Munich — his card is …" never said whose card it was.
                return _row(f"{who} asks to be heard — {title[:1].lower() + title[1:]}. "
                            f"His card is on {_pointer('marshals')}.", "voice", "marshal")
            if title:
                # the marshals together ("The marshals petition the Emperor")
                return _row(f"{title} — the card is on {_pointer('marshals')}.", "voice", "marshal")
    except Exception as exc:
        report(exc, "turn_head._marshal_line: the petition")
    player = _player(world)
    phase = result.get("enemy_phase") if isinstance(result.get("enemy_phase"), dict) else {}
    # the turn's battles in the order it ran (FUN4-46: his corps' own battles
    # outside the enemy phase are battles of the turn too — `own_battles`)
    try:
        from backend.game_logic.while_you_waited import own_battles
        own = own_battles(result)
    except Exception as exc:
        report(exc, "turn_head._marshal_line: own_battles")
        own = {"first": [], "after": []}
    actions = list(own["first"])
    for court in (phase.get("nations") or {}).values():
        if isinstance(court, dict):
            actions.extend(court.get("actions") or [])
    actions.extend(own["after"])
    for action in actions:
        br = (action or {}).get("battle_report") if isinstance(action, dict) else None
        if not isinstance(br, dict):
            continue
        by = br.get("marshal_voice_by")
        line = str(br.get("marshal_voice") or "")
        if isinstance(by, dict) and line:
            who = world.marshals.get(str(by.get("speaker") or "")) if hasattr(world, "marshals") else None
            if who is None or str(getattr(who, "nation", "")) == player:
                return _row(line, "voice", "marshal", str(br.get("region") or br.get("location") or ""))
    return None


# ── the goal met in the night ───────────────────────────────────────────────

def _goal_lines(world) -> List[Dict[str, Any]]:
    """The goals met while the turn turned (the goal ladder's chronicle rows,
    stamped with this morning's turn), in its own words."""
    try:
        from backend.game_logic import goal_ladder
    except Exception as exc:
        report(exc, "turn_head._goal_lines: import goal_ladder")
        return []
    now = int(getattr(world, "current_turn", 0) or 0)
    player = _player(world)
    rows: List[Dict[str, Any]] = []
    for e in reversed(list(getattr(world, "event_log", None) or [])):
        if not isinstance(e, dict):
            continue
        try:
            turn = int(e["turn"] if e.get("turn") is not None else -1)   # 0 is a turn
        except (TypeError, ValueError):
            continue
        if turn < now:
            break
        if (turn == now and e.get("type") == "imperial_design" and e.get("phase") == "goal"
                and str(e.get("told") or "") == "night" and str(e.get("nation") or "") == player):
            rows.append(_row("A goal is met: " + goal_ladder.met_line(e), "good", "goal"))
    rows.reverse()
    return rows
