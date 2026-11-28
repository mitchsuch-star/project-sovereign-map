"""Row FUN, Session FUN-3 — "goals": France's goal ladder (November 27, 2026).

The review (`docs/GAMEPLAY_REVIEW_2026_11_25.md` §2 P1): the desk's one goal
was far off — hold 45 titled provinces, then summon the Congress of Paris —
with nothing in between, so the player could not say what to aim for this
turn or in five; and the Verdict at turn 44 was told only to a typed
question. EU4's missions and Civ's eras answer it with a ladder: something
that finishes soon, something in five to ten turns, something for the
campaign. This module is that ladder, Ulm to Tilsit, and the turn-44 board
(`score`).

THE BLOCK — the scenario's top-level `goals` key (the 1805 campaign's file):

    {"owner": "France",
     "ladder": [{"id", "title", "ask", "condition", "reward",
                 "opens"?, "passes"?, "shows_when"?, "door"?, "when"?}, ...]}

THE STORE rides INSIDE the moments store, `world.moments["goals"]` (the
Questions' idiom — `WorldState.to_dict` is pinned at 500 lines):

    {"block": <the block>,
     "state": {"met": {id: {"turn", "paid", "where"}}, "passed": {id: turn},
               "base": {marshal: battles_lost at the boot}}}

ARMED by the block alone: the bare flag world, the tutorials and the legacy
map author none, and every reader here answers [] / {} / "" there — their
desk, their saves and their replies are byte for byte what they were.

THE RULES (the plan approved November 27, 2026):

  * a goal is MET the first time its condition holds at a settle — wherever it
    sits on the ladder (proclaiming a road on turn 1 pays then) — and its
    reward is paid at once (gold to the chest, authority through the ONE
    writer `standing.move`);
  * a met goal CLOSES, unpaid, the goals it names in `passes` that are still
    open — the ladder never asks for a war already ended ("Take Vienna" after
    Austria's peace);
  * NEXT is the first goal, in the authored order, still open, REACHED (every
    goal that opens it met or closed) and SHOWN (`shows_when` holds — no goal
    tells the player to start a war); THEN is the first open goal NEXT opens;
  * settled at two seams: the reply every POST builds (`where="reply"`,
    `main.build_base_response` — told in that reply) and the turn's end
    (`where="night"`, `game_end.process_end_of_turn` — told by the morning
    report). Told ONCE: a goal is settled once, and each road tells only its
    own.

Every condition reads a system that already exists (golden rule 5: player
content, nation-parameterized on the block's `owner`; no AI code reads this
store). Golden rule 8: a condition reads the provinces and courts it names,
never a scan of the regions. Golden rule 2: ints and strings only.
"""
from __future__ import annotations

import copy
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from backend.errors import report

STORE_KEY = "goals"


# ════════════════════════════════════════════════════════════════════════
# The seam (`tools/playtest_driver.py --seam MODULE:NAME=EXPR`; the row list
# `tests/_fun3_seams.py`). The ladder's words carry no seam: they move no
# corps and no die.
# ════════════════════════════════════════════════════════════════════════

def goals_pay_their_rewards() -> bool:
    """PAY (row FUN, Session FUN-3): a goal met pays its reward — gold to the
    chest, authority through `standing.move`. Down: goals are still met,
    closed and told, and nothing is paid. One line to reverse."""
    return True


# ════════════════════════════════════════════════════════════════════════
# The closed sets (the validator reads them: `modding/validator.py`)
# ════════════════════════════════════════════════════════════════════════

COND_BEAT = "beat"                    # {marshal}
COND_HOLD = "hold"                    # {provinces, need?}
COND_OUT_OF_WAR = "out_of_war"        # {court}
COND_TERMS = "terms"                  # {court, manners?}
COND_ROAD = "road"                    # {}
COND_CLIENTS = "clients"              # {courts, need}
COND_PORTS = "ports"                  # {}
COND_CROWN = "crown"                  # {tag}
COND_IMPERIAL_PEACE = "imperial_peace"  # {}
COND_AT_WAR = "at_war"                # {court} — `shows_when` only
CONDITION_TYPES = (COND_BEAT, COND_HOLD, COND_OUT_OF_WAR, COND_TERMS, COND_ROAD,
                   COND_CLIENTS, COND_PORTS, COND_CROWN, COND_IMPERIAL_PEACE)
SHOWS_WHEN_TYPES = (COND_AT_WAR,)
COND_PARAMS = {
    COND_BEAT: ("marshal",), COND_HOLD: ("provinces", "need"), COND_OUT_OF_WAR: ("court",),
    COND_TERMS: ("court", "manners"), COND_ROAD: (), COND_CLIENTS: ("courts", "need"),
    COND_PORTS: (), COND_CROWN: ("tag",), COND_IMPERIAL_PEACE: (), COND_AT_WAR: ("court",),
}

REWARD_GOLD = "gold"
REWARD_AUTHORITY = "authority"
REWARD_NONE = "none"
REWARD_TYPES = (REWARD_GOLD, REWARD_AUTHORITY, REWARD_NONE)
REWARD_BOUNDS = {REWARD_GOLD: (1, 20000), REWARD_AUTHORITY: (1, 25)}

# The desk's doors a goal may author (`main.gd::_ic_open_door`'s kinds).
DOOR_KINDS = ("region", "court", "ledger", "congress", "designs")

GOAL_KEYS = ("id", "title", "ask", "condition", "reward", "opens", "passes",
             "shows_when", "door", "when")
TITLE_MAX = 60
ASK_MAX = 200
LADDER_MAX = 30

# Where a goal was settled (the store's `where`): the reply of the order that
# met it, the turn's end, or a save loaded from before the ladder.
WHERE_REPLY = "reply"
WHERE_NIGHT = "night"
WHERE_LOAD = "load"


# ════════════════════════════════════════════════════════════════════════
# The store
# ════════════════════════════════════════════════════════════════════════

def _real_keys(raw: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in raw.items() if not str(k).startswith("_")}


def clean_block(raw: Any) -> Optional[Dict[str, Any]]:
    """The authored block, comment keys dropped — None when it is not a block
    with an owner and at least one goal with an id (the validator says why)."""
    if not isinstance(raw, dict):
        return None
    block = copy.deepcopy(_real_keys(raw))
    owner = block.get("owner")
    ladder = [g for g in (block.get("ladder") or []) if isinstance(g, dict) and g.get("id")]
    if not isinstance(owner, str) or not owner or not ladder:
        return None
    block["ladder"] = [_real_keys(g) for g in ladder]
    return block


def _base_from(data: Dict[str, Any], block: Dict[str, Any]) -> Dict[str, int]:
    """Each named marshal's lost battles as authored (0 where none is): a
    `beat` goal counts the battles he loses from here."""
    marshals = (data or {}).get("marshals") if isinstance(data, dict) else None
    out: Dict[str, int] = {}
    for g in block.get("ladder") or []:
        cond = g.get("condition") or {}
        if cond.get("type") != COND_BEAT:
            continue
        name = str(cond.get("marshal") or "")
        row = marshals.get(name) if isinstance(marshals, dict) else None
        lost = row.get("battles_lost", 0) if isinstance(row, dict) else 0
        out[name] = int(lost) if isinstance(lost, int) and not isinstance(lost, bool) else 0
    return out


def fresh_state(base: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    return {"met": {}, "passed": {}, "base": dict(base or {})}


def _as_int(value: Any, default: int = 0) -> int:
    """A save's int, or `default` for anything else (a hand-edited or
    corrupt save never breaks the load — the review, lane 1)."""
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clean_store(raw: Any) -> Dict[str, Any]:
    """A save's store, kept whole where it is a store — {} otherwise."""
    if not isinstance(raw, dict):
        return {}
    block = clean_block(raw.get("block"))
    if not block:
        return {}
    state = raw.get("state") if isinstance(raw.get("state"), dict) else {}
    met = {}
    for gid, row in (state.get("met") if isinstance(state.get("met"), dict) else {}).items():
        if isinstance(row, dict):
            met[str(gid)] = {"turn": _as_int(row.get("turn")),
                             "paid": str(row.get("paid") or "")[:80],
                             "where": str(row.get("where") or "")[:16]}
    passed = {str(gid): int(t) for gid, t in (state.get("passed") if isinstance(state.get("passed"), dict)
                                                else {}).items()
              if isinstance(t, int) and not isinstance(t, bool)}
    base = {str(k): int(v) for k, v in (state.get("base") if isinstance(state.get("base"), dict)
                                         else {}).items()
            if isinstance(v, int) and not isinstance(v, bool)}
    return {"block": block, "state": {"met": met, "passed": passed, "base": base}}


def _moments(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    if not isinstance(value, dict):
        value = {}
        world.moments = value
    return value


def install(world, data: Dict[str, Any]) -> None:
    """`WorldState.from_dict`, beside the other installs: a save's
    `moments.goals` is the store (carried whole); a scenario's top-level
    `goals` is the authored block. Writes NOTHING on a world that authors
    none — the bare flag world, the tutorials and the legacy rollback keep
    `moments` byte-identical."""
    data = data or {}
    moments = data.get("moments")
    store = clean_store(moments.get(STORE_KEY) if isinstance(moments, dict) else None)
    if not store:
        block = clean_block(data.get(STORE_KEY))
        if not block:
            return
        store = {"block": block, "state": fresh_state(_base_from(data, block))}
    _moments(world)[STORE_KEY] = store


def backfill(world, scenario_data: Dict[str, Any]) -> bool:
    """A save of a scenario that NOW authors goals, from before the ladder,
    gains it on load (`save_manager._backfill_goals`). Every goal whose
    condition already holds is stamped met with NOTHING paid and never told
    (no burst of rewards for what was done before the ladder was kept). A save
    carrying a store is never overwritten."""
    if armed(world):
        return False
    block = clean_block((scenario_data or {}).get(STORE_KEY))
    if not block:
        return False
    state = fresh_state(_base_from(scenario_data, block))
    _moments(world)[STORE_KEY] = {"block": block, "state": state}
    turn = _turn(world)
    lord = owner(world)
    for g in ladder(world):
        gid = str(g["id"])
        if gid in state["met"] or gid in state["passed"]:
            continue
        if _holds(world, lord, g.get("condition") or {}, state):
            state["met"][gid] = {"turn": turn, "paid": "", "where": WHERE_LOAD}
            for other in g.get("passes") or []:
                if other not in state["met"]:
                    state["passed"].setdefault(str(other), turn)
    return True


def store(world) -> Dict[str, Any]:
    value = getattr(world, "moments", None)
    value = value.get(STORE_KEY) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


def armed(world) -> bool:
    return bool(store(world).get("block")) if world is not None else False


def _state(world) -> Dict[str, Any]:
    s = store(world)
    state = s.get("state")
    if not isinstance(state, dict):
        state = fresh_state()
        if s:
            s["state"] = state
    for key in ("met", "passed", "base"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    return state


def owner(world) -> str:
    return str((store(world).get("block") or {}).get("owner") or "")


def ladder(world) -> List[Dict[str, Any]]:
    return [g for g in ((store(world).get("block") or {}).get("ladder") or [])
            if isinstance(g, dict) and g.get("id")]


def goal(world, goal_id: str) -> Optional[Dict[str, Any]]:
    return next((g for g in ladder(world) if g.get("id") == goal_id), None)


def is_met(world, goal_id: str) -> bool:
    return goal_id in _state(world)["met"]


def is_closed(world, goal_id: str) -> bool:
    return goal_id in _state(world)["passed"]


def _turn(world) -> int:
    return int(getattr(world, "current_turn", 0) or 0)


# ════════════════════════════════════════════════════════════════════════
# The conditions — each a pure read of a system that exists
# ════════════════════════════════════════════════════════════════════════

def _active(world) -> set:
    try:
        return set(world.get_active_nations())
    except Exception as exc:
        report(exc, "goal_ladder._active: world.get_active_nations")
        return set()


def _top(world, nation: str) -> str:
    try:
        return str(world._top_overlord(nation) or nation)
    except Exception as exc:
        report(exc, "goal_ladder._top: world._top_overlord")
        return nation


def _bloc_holds(world, lord: str, region_name: str) -> bool:
    from backend.game_logic.agendas import _controlled_by_self_or_vassal
    return bool(_controlled_by_self_or_vassal(world, lord, region_name))


def _beat(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    """He is a prisoner, or his corps is gone — or he lost a battle (a tactical
    defeat counts — `combat.resolve_combat`'s own books) and no day of battle
    against him still stands open. FUN3-2 (pressed in the real client): a
    great battle's first clash books his loss while the battle table still
    says "NO WINNER YET" — the goal waits for the day to close (a word that
    decides it, a withdrawal, or the night)."""
    name = str(cond.get("marshal") or "")
    if name in (getattr(world, "fallen_marshals", None) or {}):
        return True
    man = (getattr(world, "marshals", None) or {}).get(name)
    if man is None:
        return False
    if getattr(man, "captured_by", ""):
        return True
    if int(getattr(man, "battles_lost", 0) or 0) <= int((state.get("base") or {}).get(name, 0)):
        return False
    return not _his_day_stands(world, name)


def _his_day_stands(world, name: str) -> bool:
    """A day of battle against `name` is open and still a day (both leads under
    arms where it found them, still at war) — `battle_day`'s own reading."""
    try:
        from backend.game_logic import battle_day
        day = battle_day.day_against(world, name)
        return bool(day) and bool(battle_day._alive(world, day))
    except Exception as exc:
        report(exc, "goal_ladder._his_day_stands: battle_day.day_against")
        return False


def _hold(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    provinces = [str(p) for p in (cond.get("provinces") or [])]
    need = int(cond.get("need", len(provinces)) or len(provinces))
    return bool(provinces) and sum(1 for p in provinces if _bloc_holds(world, lord, p)) >= need


def out_of_war(world, lord: str, court: str) -> bool:
    """The court is out of the war with `lord`: gone, `lord`'s satellite, or
    neither at war nor under a truce with him — whatever road ended it (a
    peace at the table, a peace at the last, a vassalage)."""
    if court not in _active(world):
        return True
    if court != lord and _top(world, court) == lord:
        return True
    state = str(world.get_diplomatic_state(lord, court) or "").upper()
    return state not in ("WAR", "ARMISTICE")


def _out_of_war(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    return out_of_war(world, lord, str(cond.get("court") or ""))


def _terms(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    from backend.game_logic import imperial_designs as ID
    if not ID.armed(world):
        return False
    met, manner = ID.terms_met(world, lord, str(cond.get("court") or ""))
    allowed = [str(m) for m in (cond.get("manners") or ID.MANNERS)]
    return bool(met) and manner in allowed


def _road(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    from backend.game_logic import imperial_designs as ID
    return bool(ID.proclaimed_road(world))


def _client_rows(world, lord: str, cond: Dict[str, Any]) -> List[Dict[str, Any]]:
    from backend.game_logic import imperial_designs as ID
    return ID.client_rows(world, lord, [str(c) for c in (cond.get("courts") or [])])


def _clients(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    need = int(cond.get("need", 1) or 1)
    return sum(1 for row in _client_rows(world, lord, cond) if row.get("member")) >= need


def _ports(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    from backend.game_logic import imperial_designs as ID
    p = ID.ports_reading(world, lord)
    return bool(p["gone"]) or (int(p["needed"]) > 0 and int(p["shut"]) >= int(p["needed"]))


def _crown(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    """The state erected by `lord`'s house (`formations`' permanent record:
    a crown or a carve made at a peace)."""
    rec = (getattr(world, "nation_formations", None) or {}).get(str(cond.get("tag") or ""))
    if not isinstance(rec, dict):
        return False
    sponsor = str(rec.get("sponsor") or "")
    return bool(sponsor) and (sponsor == lord or _top(world, sponsor) == lord)


def _imperial_peace(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    from backend.game_logic import congress
    return bool(congress.imperial_peace_signed(world))


def _at_war(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    return bool(world.is_at_war(lord, str(cond.get("court") or "")))


_READERS: Dict[str, Callable[..., bool]] = {
    COND_BEAT: _beat, COND_HOLD: _hold, COND_OUT_OF_WAR: _out_of_war, COND_TERMS: _terms,
    COND_ROAD: _road, COND_CLIENTS: _clients, COND_PORTS: _ports, COND_CROWN: _crown,
    COND_IMPERIAL_PEACE: _imperial_peace, COND_AT_WAR: _at_war,
}


def _holds(world, lord: str, cond: Dict[str, Any], state: Dict[str, Any]) -> bool:
    reader = _READERS.get(str((cond or {}).get("type") or ""))
    if reader is None:
        return False
    try:
        return bool(reader(world, lord, cond, state))
    except Exception as exc:
        report(exc, f"goal_ladder._holds: the {cond.get('type')} reader")
        return False


def holds(world, goal_id: str) -> bool:
    """Does the goal's condition hold now (whatever its state)?"""
    g = goal(world, goal_id)
    return bool(g) and _holds(world, owner(world), g.get("condition") or {}, _state(world))


# ════════════════════════════════════════════════════════════════════════
# Words — plain (golden rule 11); fog-safe (a province's holder is on the
# political map, a war's state is diplomacy's, which has no fog)
# ════════════════════════════════════════════════════════════════════════

def _court(world, nation: str, start: bool = False) -> str:
    from backend.game_logic.fear import court_name
    return court_name(world, nation, start)


def _lower_first(text: str) -> str:
    """"Take Vienna" → "take Vienna", "The Congress of Paris" → "the
    Congress of Paris" (a title's own capitals kept)."""
    return text[:1].lower() + text[1:] if text else text


def reward_words(g: Dict[str, Any]) -> str:
    """"3,000 gold" / "10 authority" / the authored words of a goal that pays
    nothing ("it wins the campaign")."""
    reward = g.get("reward") or {}
    kind = str(reward.get("type") or "")
    amount = int(reward.get("amount", 0) or 0)
    if kind == REWARD_GOLD:
        return f"{amount:,} gold"
    if kind == REWARD_AUTHORITY:
        return f"{amount} authority"
    return str(reward.get("says") or "")


def pays(g: Dict[str, Any]) -> bool:
    """Does the goal pay something (gold, authority) — or only bring what its
    words say (the last goal: "it wins the campaign")?"""
    return str((g.get("reward") or {}).get("type") or "") in (REWARD_GOLD, REWARD_AUTHORITY)


def _reward_clause(g: Dict[str, Any]) -> str:
    """" · reward 2,000 gold" — or " · it wins the campaign" (the review,
    lane 2: "reward the campaign is won" was not English)."""
    words = reward_words(g)
    if not words:
        return ""
    return f" · reward {words}" if pays(g) else f" · {words}"


def progress_words(world, g: Dict[str, Any]) -> str:
    """Where the goal stands now, in a few plain words — "Austria holds it",
    "10 of 13 shut", "not beaten yet"."""
    lord = owner(world)
    state = _state(world)
    gid = str(g.get("id") or "")
    if gid in state["met"]:
        return "done"
    if gid in state["passed"]:
        return "closed — no longer needed"
    cond = g.get("condition") or {}
    kind = str(cond.get("type") or "")
    # Short on purpose (the card's height at the user's 5120×1377, scale 1.8:
    # the NEXT GOAL line keeps to two lines); the hover says it in full.
    try:
        if kind == COND_BEAT:
            name = str(cond.get("marshal") or "")
            if _his_day_stands(world, name):
                return "the battle with him has no winner yet"
            return "not beaten yet"
        if kind == COND_HOLD:
            provinces = [str(p) for p in (cond.get("provinces") or [])]
            if len(provinces) == 1:
                region = (getattr(world, "regions", None) or {}).get(provinces[0])
                holder = str(getattr(region, "controller", "") or "") if region is not None else ""
                if not holder:
                    return "nobody holds it"
                if _top(world, holder) == lord:
                    return "you hold it"
                return f"{_court(world, holder, start=True)} holds it"
            need = int(cond.get("need", len(provinces)) or len(provinces))
            held = sum(1 for p in provinces if _bloc_holds(world, lord, p))
            return f"{held} of {need} held"
        if kind == COND_OUT_OF_WAR:
            court = str(cond.get("court") or "")
            dstate = str(world.get_diplomatic_state(lord, court) or "").upper()
            if dstate == "ARMISTICE":
                return "a truce, not yet a peace"
            return "still at war"
        if kind == COND_TERMS:
            return "no such peace yet"
        if kind == COND_ROAD:
            return "none proclaimed yet"
        if kind == COND_CLIENTS:
            need = int(cond.get("need", 1) or 1)
            rows = _client_rows(world, lord, cond)
            held = sum(1 for row in rows if row.get("member"))
            # the review, lane 2: a satellite under the loyalty line counts
            # for nothing yet — the nearest such miss is said beside the count
            near = next((row for row in rows if not row.get("member") and not row.get("gone")
                         and str(row.get("why") or "").startswith("loyalty")), None)
            tail = (f" ({_court(world, str(near['court']), start=True)}: {near['why']})"
                    if near is not None else "")
            return f"{held} of {need} so far{tail}"
        if kind == COND_PORTS:
            from backend.game_logic import imperial_designs as ID
            p = ID.ports_reading(world, lord)
            return f"{int(p['shut'])} of {int(p['needed'])} shut"
        if kind == COND_CROWN:
            return "not raised yet"
        if kind == COND_IMPERIAL_PEACE:
            from backend.game_logic import congress
            view = congress.titled(world)
            return f"{int(view['count'])} of {int(view['needed'])} titled provinces"
    except Exception as exc:
        report(exc, f"goal_ladder.progress_words: the {kind} words")
    return ""


def _shown_when_words(world, g: Dict[str, Any]) -> str:
    """" (while at war with Prussia)" for a goal shown only during a war."""
    cond = g.get("shows_when") or {}
    if cond.get("type") == COND_AT_WAR:
        return f" (while at war with {_court(world, str(cond.get('court') or ''))})"
    return ""


# ════════════════════════════════════════════════════════════════════════
# The ladder's order — NEXT and THEN
# ════════════════════════════════════════════════════════════════════════

def _parents(goals: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {str(g["id"]): [] for g in goals}
    for g in goals:
        for child in g.get("opens") or []:
            if str(child) in out:
                out[str(child)].append(str(g["id"]))
    return out


def _is_open(state: Dict[str, Any], gid: str) -> bool:
    return gid not in state["met"] and gid not in state["passed"]


def _reached(state: Dict[str, Any], parents: Dict[str, List[str]], gid: str) -> bool:
    return all(p in state["met"] or p in state["passed"] for p in parents.get(gid) or [])


def _shown(world, lord: str, g: Dict[str, Any], state: Dict[str, Any]) -> bool:
    cond = g.get("shows_when")
    return not cond or _holds(world, lord, cond, state)


def order(world) -> Dict[str, Any]:
    """{now, then, also, later, met, closed} — goal dicts, in the ladder's
    order. `later` is every open goal not reached or not shown now."""
    goals = ladder(world)
    state = _state(world)
    lord = owner(world)
    parents = _parents(goals)
    ready = [g for g in goals if _is_open(state, str(g["id"]))
             and _reached(state, parents, str(g["id"])) and _shown(world, lord, g, state)]
    now = ready[0] if ready else None
    then = None
    if now is not None:
        kids = {str(c) for c in (now.get("opens") or [])}
        then = next((g for g in goals if str(g["id"]) in kids and _is_open(state, str(g["id"]))
                     and _shown(world, lord, g, state)), None)
        if then is None:
            then = ready[1] if len(ready) > 1 else None
    taken = {id(x) for x in (now, then) if x is not None}
    return {
        "now": now, "then": then,
        "also": [g for g in ready if id(g) not in taken],
        "later": [g for g in goals if _is_open(state, str(g["id"])) and g not in ready and id(g) not in taken],
        "met": [g for g in goals if str(g["id"]) in state["met"]],
        "closed": [g for g in goals if str(g["id"]) in state["passed"]],
    }


def _door(world, g: Dict[str, Any]) -> Dict[str, Any]:
    """The goal's authored door; a `beat` goal's is the province where the man
    is seen today (fog-safe: `intel_surfaces.sighting_row`), else none."""
    door = g.get("door")
    if isinstance(door, dict) and door.get("kind") in DOOR_KINDS:
        return dict(door)
    cond = g.get("condition") or {}
    if cond.get("type") == COND_BEAT:
        try:
            from backend.game_logic import intel_surfaces
            man = (getattr(world, "marshals", None) or {}).get(str(cond.get("marshal") or ""))
            row = intel_surfaces.sighting_row(world, owner(world), man) if man is not None else None
            if row and row.get("location"):
                return {"kind": "region", "region": str(row["location"])}
        except Exception as exc:
            report(exc, "goal_ladder._door: intel_surfaces.sighting_row")
    return {}


def reading(world) -> Dict[str, Any]:
    """The desk's NEXT GOAL: {line, hint, door, now, then, met, of} — {} on
    an unarmed world or where the owner is not the player."""
    if not armed(world) or owner(world) != str(getattr(world, "player_nation", "") or ""):
        return {}
    o = order(world)
    goals = ladder(world)
    state = _state(world)
    now, then = o["now"], o["then"]
    out: Dict[str, Any] = {"met": int(len(state["met"])), "of": int(len(goals))}
    if now is None:
        if o["later"]:
            names = ", ".join(str(g["title"]) + _shown_when_words(world, g) for g in o["later"][:3])
            out.update(line=f"none open now · later: {names}", now={}, then={}, door={})
        else:
            out.update(line="every goal on the ladder is met", now={}, then={}, door={})
        out["hint"] = _hint(world, o)
        return out
    progress = progress_words(world, now)
    reward = reward_words(now)
    line = f"{now['title']}: {progress}" if progress else str(now["title"])
    line += _reward_clause(now)
    if then is not None:
        line += f" · then: {_lower_first(str(then['title']))}"
    out.update(
        line=line,
        hint=_hint(world, o),
        door=_door(world, now),
        now={"id": str(now["id"]), "title": str(now["title"]), "ask": str(now.get("ask") or ""),
             "progress": progress, "reward": reward},
        then=({"id": str(then["id"]), "title": str(then["title"])} if then is not None else {}),
    )
    return out


def _hint(world, o: Dict[str, Any]) -> str:
    """The whole ladder, for the line's hover: next, then, also open, later,
    done — and the rule a player needs (a goal met early still pays)."""
    state = _state(world)
    parts: List[str] = []
    now, then = o["now"], o["then"]
    if now is not None:
        when = f" ({now['when']})" if now.get("when") else ""
        progress = progress_words(world, now)
        reward = reward_words(now)
        paid = (f" Reward: {reward}, paid the moment it is met." if pays(now)
                else f" {reward[:1].upper()}{reward[1:]}." if reward else "")
        parts.append(f"NEXT: {now['title']} — {now.get('ask') or ''}{when}."
                     + (f" Now: {progress}." if progress else "") + paid)
    if then is not None:
        then_reward = reward_words(then)
        parts.append(f"THEN: {then['title']} — {then.get('ask') or ''}."
                     + (f" Reward: {then_reward}." if pays(then) else
                        f" {then_reward[:1].upper()}{then_reward[1:]}." if then_reward else ""))
    if o["also"]:
        parts.append("ALSO OPEN: " + " · ".join(f"{g['title']} ({reward_words(g)})" for g in o["also"]))
    if o["later"]:
        parts.append("LATER: " + " · ".join(f"{g['title']}{_shown_when_words(world, g)}" for g in o["later"]))
    done = []
    for g in o["met"]:
        row = state["met"].get(str(g["id"])) or {}
        paid = str(row.get("paid") or "")
        done.append(f"{g['title']} (turn {int(row.get('turn', 0))}" + (f", {paid} paid)" if paid else ")"))
    for g in o["closed"]:
        done.append(f"{g['title']} (closed — no longer needed)")
    parts.append("DONE: " + (" · ".join(done) if done else "none yet"))
    parts.append("A goal met out of turn still pays; a goal another makes needless closes unpaid.")
    return "\n".join(parts)


# ════════════════════════════════════════════════════════════════════════
# Settle — the ONE writer: met, paid, closed, logged
# ════════════════════════════════════════════════════════════════════════

def _pay(world, lord: str, g: Dict[str, Any]) -> str:
    """Pay the goal's reward through the systems that exist; return what was
    paid, in words ("" for nothing)."""
    reward = g.get("reward") or {}
    kind = str(reward.get("type") or "")
    amount = int(reward.get("amount", 0) or 0)
    if amount <= 0:
        return ""
    if kind == REWARD_GOLD:
        purse = getattr(world, "nation_gold", None)
        if not isinstance(purse, dict):
            return ""
        purse[lord] = int(purse.get(lord, 0) or 0) + amount
        return f"{amount:,} gold"
    if kind == REWARD_AUTHORITY:
        from backend.game_logic import standing as _standing
        moved = int(_standing.move(world, lord, amount, "goal_reward", goal=str(g.get("title") or "")))
        return f"{moved} authority" if moved > 0 else ""
    return ""


def _ended(world) -> bool:
    try:
        from backend.game_logic import game_end
        return game_end.terminal_ending(world) is not None
    except Exception as exc:
        report(exc, "goal_ladder._ended: game_end.terminal_ending")
        return False


def settle(world, where: str) -> List[Dict[str, Any]]:
    """Every goal whose condition holds now and is still open: MET (its reward
    paid at once, unless the PAY seam is down), the goals it `passes` CLOSED,
    one chronicle row each (`imperial_design`, phase "goal" — a phase, not a
    type, as the Acts are). Returns the goals met by this call, each
    {goal, title, reward, closed, next, where} — the reply carries them
    (`goals_met`); the morning report tells the night's. [] unarmed, after
    the campaign has ended, or when nothing is met."""
    if not armed(world) or _ended(world):
        return []
    lord = owner(world)
    if lord != str(getattr(world, "player_nation", "") or ""):
        # The review, lane 1 (golden rule 5): the ladder is the PLAYER's
        # content — a block authored for a court the player does not command
        # pays nothing into a computer court's chest or books.
        return []
    state = _state(world)
    turn = _turn(world)
    met_now: List[Dict[str, Any]] = []
    for g in ladder(world):
        gid = str(g["id"])
        if not _is_open(state, gid):
            continue
        if not _holds(world, lord, g.get("condition") or {}, state):
            continue
        paid = _pay(world, lord, g) if goals_pay_their_rewards() else ""
        state["met"][gid] = {"turn": turn, "paid": paid, "where": str(where)}
        closed = []
        for other in g.get("passes") or []:
            other = str(other)
            if _is_open(state, other):
                state["passed"][other] = turn
                shut = goal(world, other)
                closed.append(str((shut or {}).get("title") or other))
        met_now.append({"goal": gid, "title": str(g.get("title") or gid), "reward": paid,
                        "closed": closed, "where": str(where)})
    if not met_now:
        return []
    nxt = reading(world)
    next_title = str((nxt.get("now") or {}).get("title") or "")
    for row in met_now:
        row["next"] = next_title
        if hasattr(world, "log_event"):
            world.log_event({"type": "imperial_design", "phase": "goal", "nation": lord,
                             "goal": row["goal"], "title": row["title"], "reward": row["reward"],
                             "closed": list(row["closed"]), "next": next_title, "told": str(where)})
    return met_now


# ════════════════════════════════════════════════════════════════════════
# The lines every surface reads
# ════════════════════════════════════════════════════════════════════════

def met_line(row: Dict[str, Any]) -> str:
    """One goal met, as the reply's box, the morning report and the log say
    it: "Take Vienna (3,000 gold paid). Next goal: make Austria sign a
    peace." (The review, lane 2: no second dash after the report's "Sire —".)"""
    reward = str(row.get("reward") or "")
    text = f"{row.get('title') or ''}" + (f" ({reward} paid)." if reward else ".")
    closed = [str(c) for c in (row.get("closed") or []) if c]
    if closed:
        text += f" No longer needed: {', '.join(closed)}."
    nxt = str(row.get("next") or "")
    if nxt:
        text += f" Next goal: {_lower_first(nxt)}."
    return text


def answer_clause(world) -> str:
    """The typed "what is my goal?" answer's head (the sibling of the desk's
    line): the next goal, what it asks, where it stands, its reward and the
    one after it. "" unarmed."""
    view = reading(world)
    if not view:
        return ""
    now = view.get("now") or {}
    if not now:
        return f"Goals: {view.get('line') or ''}. "
    text = f"Next goal: {now['title']} — {now.get('ask') or ''}"
    if now.get("progress"):
        text += f"; {now['progress']}"
    g = goal(world, str(now.get("id") or "")) or {}
    if now.get("reward"):
        text += f"; reward {now['reward']}" if pays(g) else f"; {now['reward']}"
    text += "."
    then = view.get("then") or {}
    if then:
        text += f" Then: {_lower_first(str(then['title']))}."
    text += f" Goals met: {int(view.get('met', 0))} of {int(view.get('of', 0))} (hover the desk's NEXT GOAL line for the whole ladder). "
    return text


# ── The turn-44 board ───────────────────────────────────────────────────

TIER_WORDS = {"triumph": "a reign of triumph", "ascendant": "the ascendant empire",
              "contested": "an empire contested", "eclipse": "the eclipse"}
# The next tier, named short on the one-line board ("ascendant at 2").
TIER_SHORT = {"triumph": "triumph", "ascendant": "ascendant", "contested": "contested", "eclipse": "eclipse"}


def _tier_floors() -> List[Tuple[str, int]]:
    from backend.game_logic import game_end
    return [(tid, int(floor)) for tid, floor, _t, _l in game_end.VERDICT_TIERS if floor is not None]


def _next_tier(tier: str) -> Optional[Tuple[str, int]]:
    """The tier above `tier` and the score it needs, or None at the top (the
    eclipse has no floor: the next is the lowest floored tier)."""
    floors = dict(_tier_floors())
    here = floors.get(tier)
    above = [(tid, floor) for tid, floor in floors.items() if here is None or floor > here]
    return min(above, key=lambda t: t[1]) if above else None


def _signed(value: int) -> str:
    """"+2" / "−1" (a true minus) / "0"."""
    value = int(value)
    return ("+" if value > 0 else "−" if value < 0 else "") + str(abs(value))


def _num(value: int) -> str:
    """"2" / "−1" (a true minus) / "0" — a score, not a change."""
    return str(int(value)).replace("-", "−")


def _points(value: int) -> str:
    """"0 points" / "+1 point" / "−2 points" (a true minus)."""
    value = int(value)
    return f"{_signed(value)} point" + ("" if abs(value) == 1 else "s")


def _part_words(world, part: Dict[str, Any]) -> str:
    """One part of the score as the board's hover says it — "Land: you hold 28
    provinces (28 at the start): 0 points; the next point at 33 provinces"
    (the review, lane 2: a bare "— 0" read as a second figure)."""
    from backend.game_logic import game_end
    key = str(part.get("key") or "")
    pts = int(part.get("points", 0))
    worth = _points(pts)
    if key == "land":
        held, opening = int(part["held"]), int(part["opening"])
        nxt = ""
        for floor, points in sorted(game_end.LAND_STEPS):
            if points > pts:
                nxt = f"; the next point at {int(math.ceil(floor * opening - 1e-9))} provinces"
                break
        return f"Land: you hold {held} provinces ({opening} at the start): {worth}{nxt}"
    if key == "capital":
        capital = str(part.get("capital") or "your capital")
        return (f"{capital} held: {worth}" if part.get("held")
                else f"{capital} in enemy hands: {worth}")
    if key == "emperor":
        return {"captive": f"The Emperor a prisoner: {worth}",
                "dead": f"The Emperor dead: {worth}"}.get(str(part.get("emperor")),
                                                          f"The Emperor free: {worth}")
    if key == "knocked_out":
        courts = [str(c) for c in (part.get("courts") or [])]
        names = ", ".join(_court(world, c, start=True) for c in courts) if courts else "none yet"
        return (f"Great powers knocked out (made your satellite, or gone): {names}: {worth} "
                f"(+{game_end.KNOCKED_OUT_POINTS} points each, at most +{game_end.KNOCKED_OUT_CAP})")
    if key == "war":
        score = int(part.get("war_score", 0))
        return (f"The war with {_court(world, str(part.get('court') or ''))}, war score "
                f"{_signed(score)}: {worth} (+1 point at {game_end.WAR_SCORE_STEP} or more, "
                f"−1 at −{game_end.WAR_SCORE_STEP} or less)")
    if key == "satellites":
        return (f"Satellites you began with, {int(part.get('kept', 0))} of {int(part.get('opening', 0))} "
                f"kept: {worth} (−1 point if fewer than half)")
    if key == "treasury":
        return f"Treasury {'below' if int(part.get('treasury', 0)) < 0 else 'above'} zero: {worth}"
    if key == "decisive_peace":
        return f"The decisive peace: {worth}"
    return f"{key}: {worth}"


def score(world) -> Dict[str, Any]:
    """The desk's turn-44 board: {head, line, hint, tier, points} — the
    Verdict's own arithmetic (`game_end.verdict_tier` over `score_parts`),
    counted as the reign stands now; after the Verdict, what history said.
    {} unarmed (no goals block, or no Verdict authored)."""
    if not armed(world):
        return {}
    from backend.game_logic import game_end
    vt = game_end.verdict_turn(world)
    if vt is None:
        return {}
    from backend.game_logic.calendar import calendar_label
    when = calendar_label(getattr(world, "start_date", "") or "", int(vt))
    judged = next((r for r in game_end.endings(world) if r.get("cause") == game_end.CAUSE_VERDICT), None)
    inputs = game_end.verdict_inputs(world)
    verdict = game_end.verdict_tier(world, inputs)
    tier = str(verdict["tier"])
    points = int(verdict["score"])
    words = TIER_WORDS.get(tier, tier)
    parts = game_end.score_parts(inputs)
    hint_lines = [_part_words(world, part) for part in parts]
    summed = sum(int(p["points"]) for p in parts)
    if points > summed:
        # the review, lane 1: the Imperial Peace lifts the score to its floor
        hint_lines.append(f"The Imperial Peace lifts the score from {_num(summed)} to {_num(points)} "
                          "(the ascendant empire at the least).")
    hint_lines.append(f"Score {_num(points)}: " + ", ".join(
        f"{TIER_WORDS.get(tid, tid)} at {_num(floor)}" for tid, floor in _tier_floors())
        + "; below that, the eclipse.")
    if judged is not None:
        title = str(((judged.get("summary") or {}).get("verdict") or {}).get("title") or "").strip()
        said = TIER_WORDS.get(str(((judged.get("summary") or {}).get("verdict") or {}).get("tier") or ""), "")
        line = f"{said or title.lower() or words} · the campaign goes on"
        return {"head": "HISTORY'S VERDICT", "line": line, "tier": tier, "points": points,
                "hint": "History judged the reign at the end of turn "
                        f"{int(judged.get('turn', vt) or vt)}. As it stands now: {words} (score {_num(points)}).\n"
                        + "\n".join(hint_lines)}
    # ONE line on the card (the user's 5120×1377, scale 1.8): the tier, the
    # score and the next tier's bar; when history judges opens the hover.
    if tier == "eclipse" and (inputs.get("humbled") or inputs.get("fallen")):
        gap = "; a humbling peace or the Empire's fall keeps it there"
    else:
        up = _next_tier(tier)
        gap = f"; {TIER_SHORT.get(up[0], up[0])} at {_num(up[1])}" if up is not None else ""
    # (the review, lane 2: "points", not "score", says what the number is)
    line = f"{words} ({_points(points).lstrip('+')}{gap})"
    return {"head": "IF JUDGED TODAY", "line": line, "tier": tier, "points": points,
            "hint": (f"History judges the reign at the end of turn {int(vt)}"
                     + (f" ({when})" if when else "") + "; this is how it would judge it now.\n"
                     + "\n".join(hint_lines))}
