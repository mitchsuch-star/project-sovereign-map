"""Row FUN, Session FUN-4 — "the turn diet": systems wake when they matter (December 8, 2026).

The review (`docs/GAMEPLAY_REVIEW_2026_11_25.md` §5, FUN-4): "systems wake up
when they matter". On the first turn of the 1805 campaign the surfaces the
player sees every turn without asking — the top bar's chips, the desk card,
the strip, the turn's five lines, the notice rail — already carried a system
that had not yet touched France: the Admiralty's crimson chip and the rail's
"Blockade — Britain closes our ports", before any fleet had sailed for or
against her. Nothing is cut and no mechanic changes: a system's lines on those
surfaces wait until it first touches France, then appear with ONE line saying
what woke. Every screen opened by a key keeps everything (the Ledger's
Admiralty book, the Cabinet, the Balance of Europe).

THE INVENTORY (the hands-off run, historical seed, turns 1–10, and the boot;
`tools/fun4_wake_inventory.py` re-reads it). Of the game's systems, the ones
with a line on an every-turn surface before they touch France:
  navy      the Admiralty chip (top bar), the rail's naval notices
  leagues   the threat gauge (top bar; already shown only from 30), the rail's
            league notices, the strip's league clock — awake at the 1805 boot
            (the Third Coalition is at war with France)
and the ones whose lines appear only once they touch France — they gain the
line that says what woke, nothing is hidden:
  designs   the goal line's "proclaim a road" (the ladder names it)
  laws      the desk's "you can afford a law"
  marshalate  the desk's "you can commission a marshal"
  affairs   the first affair of state
  awakening a people under French rule stirring

THE STORE. `world.moments["wake"]` = {"awake": {system: turn}} — armed at a
scenario's boot (`arm`, the systems already touching France awake without a
line), latched at each End Turn (`tick`: a system that wakes stays awake and
its line rides that turn's report head), carried whole by a save (`install`).
A world with NO store — the bare flag world, a save from before FUN-4 — shows
every system (nothing sleeps that the player has already seen).

THE CLIENT hides a sleeping system's chips, rail notices and strip rows from
the `wake` key (`payload`) — unless Settings → "Show every system from the
first turn" is on, a client setting; the server stays a pure reader of its
own store. ints and strings only. No region scan.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from backend.errors import report

STORE_KEY = "wake"
LINE_CAP = 220


def systems_wake_when_they_matter() -> bool:
    """Row FUN, FUN-4 seam (one line to reverse). Down (False): no store is
    armed, nothing sleeps, no wake line is written — every system shows from
    the first turn, as before."""
    return True


# ── the predicates: "" while it sleeps, else what woke it (for the line) ────

# A blockade begun or broken is a posture, not a sailing: the 1805 board's own
# opening blockade is logged at the first End Turn (`naval` ticks it in), and
# the plan's predicate is "a fleet sails for or against France" — so the
# blockade's records do not wake the navy (its rail notice waits with it; the
# Ledger's Economy and Admiralty books show it from the first turn).
_NAVAL_EVENTS = frozenset({"expedition_landed", "expedition_intercepted", "expedition_turned_back",
                           "trafalgar", "fleet_action", "strait_open", "boulogne_camp",
                           "fleet_laid_down", "fleet_posture"})


def _player(world) -> str:
    return str(getattr(world, "player_nation", "") or "")


def _recent_events(world, since: int) -> List[Dict[str, Any]]:
    out = []
    for e in reversed(list(getattr(world, "event_log", None) or [])):
        if not isinstance(e, dict):
            continue
        try:
            # a turn of 0 is a turn (review, Dec 8: `or -1` read it as -1)
            if int(e["turn"] if e.get("turn") is not None else -1) < since:
                break
        except (TypeError, ValueError):
            continue
        out.append(e)
    return out


def _navy(world, since: int) -> str:
    """A fleet sails for or against France: an expedition she sends or that
    lands on her soil, a fleet action she fights, a diversion or a Descent
    camp of hers, a fleet she lays down or orders."""
    player = _player(world)
    for e in _recent_events(world, since):
        kind = str(e.get("type") or "")
        if kind not in _NAVAL_EVENTS:
            continue
        sides = {str(e.get(k) or "") for k in ("nation", "winner", "loser", "against")}
        target = str(e.get("target") or "")
        region = world.regions.get(target) if target and hasattr(world, "regions") else None
        on_her_soil = region is not None and str(getattr(region, "controller", "") or "") == player
        if player in sides or on_her_soil:
            return kind
    return ""


def _leagues(world, since: int) -> str:
    player = _player(world)
    league = getattr(world, "active_coalition", None)
    if isinstance(league, dict) and str(league.get("target_nation") or player) == player:
        return "league"
    brewing = getattr(world, "coalition_brewing", None)
    if isinstance(brewing, dict) and str(brewing.get("target_nation") or player) == player:
        return "brewing"
    try:
        from backend.game_logic.coalition import displayed_threat
        if int(displayed_threat(world)) >= 30:      # the top bar's own line (`top_bar.gd`: shown from 30)
            return "fear"
    except Exception as exc:
        report(exc, "wake._leagues: displayed_threat")
    return ""


def _designs(world, since: int) -> str:
    from backend.game_logic import goal_ladder, imperial_designs
    if imperial_designs.proclaimed_road(world):
        return "proclaimed"
    door = (goal_ladder.reading(world) or {}).get("door") or {}
    return "named" if str(door.get("kind") or "") == "designs" else ""


def _laws(world, since: int) -> str:
    from backend.game_logic import today
    return "within_reach" if today._rows_law(world, {}) else ""


def _marshalate(world, since: int) -> str:
    from backend.game_logic import today
    return "within_reach" if today._rows_commission(world, {}) else ""


def _affairs(world, since: int) -> str:
    from backend.game_logic.moments import is_quiet_letter
    dm = getattr(world, "dialogue_manager", None)
    if dm is None:
        return ""
    held = ([dm.peek()] if isinstance(dm.peek(), dict) else []) + list(dm.iter_queue())
    return "affair" if any(isinstance(d, dict) and is_quiet_letter(d) for d in held) else ""


def _awakening(world, since: int) -> str:
    from backend.game_logic import awakening
    if not awakening.armed(world):
        return ""
    bar = int(awakening.stirring(world))
    courts = (awakening.store(world).get("courts") or {})
    for court, row in courts.items():
        if isinstance(row, dict) and int(row.get("level", 0) or 0) >= bar:
            return "stirring"
    return ""


SYSTEMS: Dict[str, Dict[str, Any]] = {
    "navy": {
        "test": _navy, "chips": ["admiralty"], "notices": ["naval_state_changed"], "strip": [],
        "pointer": "admiralty",
        "line": ("Sire, a fleet has sailed in our affairs — the anchor on the top bar and {pointer} "
                 "now show our fleets, the blockade of our ports and the crossings."),
    },
    "leagues": {
        "test": _leagues, "chips": ["threat"],
        "notices": ["coalition_threat_tension", "coalition_murmurs", "coalition_brewing",
                    "balance_of_europe_shifted"],
        "strip": ["leagues"],
        "line": ("Sire, the courts begin to fear us — the gauge on the top bar shows how near a league "
                 "against France stands, and the strip counts the turns if one gathers."),
    },
    "designs": {
        "test": _designs, "chips": [], "notices": [], "strip": [],
        "pointer": "designs",
        "line": ("Sire, the Emperor's Designs are open — a road of the Empire can be proclaimed from "
                 "{pointer}; the goal line says which."),
    },
    "laws": {
        "test": _laws, "chips": [], "notices": [], "strip": [],
        "pointer": "laws",
        "line": ("Sire, a law is within reach of the treasury — bought once and kept up each turn; "
                 "{pointer} says what each would change."),
    },
    "marshalate": {
        "test": _marshalate, "chips": [], "notices": [], "strip": [],
        "pointer": "marshals",
        "line": ("Sire, a general is ready for a marshal's baton — {pointer} says who, "
                 "and what a new corps would cost."),
    },
    "affairs": {
        "test": _affairs, "chips": [], "notices": [], "strip": [],
        "line": ("Sire, the first affair of state has reached your desk — a matter of the realm with two "
                 "answers; left unanswered by its date, it takes the second."),
    },
    "awakening": {
        "test": _awakening, "chips": [], "notices": [], "strip": [],
        "pointer": "dispatch",
        "line": ("Sire, a people under our rule begins to stir — {pointer} names which; if it rises, "
                 "our armies on its soil will find less food."),
    },
}
ORDER = ("navy", "leagues", "designs", "laws", "marshalate", "affairs", "awakening")


def line(system: str) -> str:
    """A system's "Sire, …" line, its screen named in the house form
    (`counsel.surface_pointer`: "the Generals screen (press G, or Alt+G while
    you type)" — never a bare "(G)"), at most LINE_CAP characters."""
    spec = SYSTEMS.get(system) or {}
    text = str(spec.get("line") or "")
    kind = str(spec.get("pointer") or "")
    if kind:
        try:
            from backend.ai.counsel import surface_pointer
            text = text.replace("{pointer}", surface_pointer(kind) or "")
        except Exception as exc:
            report(exc, f"wake.line: {system}")
    return text[:LINE_CAP]


# ── the store ────────────────────────────────────────────────────────────────

def _store(world) -> Optional[Dict[str, Any]]:
    value = (getattr(world, "moments", None) or {}).get(STORE_KEY) if isinstance(
        getattr(world, "moments", None), dict) else None
    return value if isinstance(value, dict) else None


def clean_store(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict) or not isinstance(raw.get("awake"), dict):
        return {}
    awake = {}
    for key, turn in raw["awake"].items():
        if str(key) in SYSTEMS:
            try:
                awake[str(key)] = int(turn)
            except (TypeError, ValueError):
                continue
    return {"awake": awake}


def install(world, data: Dict[str, Any]) -> None:
    """`WorldState.from_dict`: a save's `moments.wake`, carried whole; a save
    without one keeps none (every system shows — it has all been seen)."""
    moments = (data or {}).get("moments")
    store = clean_store(moments.get(STORE_KEY) if isinstance(moments, dict) else None)
    if store:
        if not isinstance(getattr(world, "moments", None), dict):
            world.moments = {}
        world.moments[STORE_KEY] = store


def _test(world, system: str, since: int) -> str:
    try:
        return str(SYSTEMS[system]["test"](world, since) or "")
    except Exception as exc:
        report(exc, f"wake._test: {system}")
        return ""


def arm(world) -> None:
    """A scenario's boot (`WorldState.from_scenario`): the store, with every
    system that already touches France awake — no line is written for those
    (they are the campaign's opening, not news)."""
    if not systems_wake_when_they_matter() or world is None or not _player(world):
        return
    if not isinstance(getattr(world, "moments", None), dict):
        world.moments = {}
    turn = int(getattr(world, "current_turn", 0) or 0)
    awake = {s: turn for s in ORDER if _test(world, s, turn)}
    world.moments[STORE_KEY] = {"awake": awake}
    # FUN4-64: the predicates' reads leave the boot's per-turn caches cold, as
    # the boot left them before the store was armed — a province handed to
    # another owner straight after the boot (a smoke preset, a fixture) is
    # never counted against the provinces of before.
    invalidate = getattr(world, "invalidate_active_nations_cache", None)
    if callable(invalidate):
        invalidate()


def tick(world, turn_ended: int) -> List[Dict[str, Any]]:
    """End Turn (`meta_executor._execute_end_turn`, after the turn turned):
    each sleeping system that now touches France wakes and stays awake; its
    line is returned for the report's head ({"system", "text"}). [] with no
    store or the seam down."""
    store = _store(world)
    if not systems_wake_when_they_matter() or store is None:
        return []
    awake = store.setdefault("awake", {})
    now = int(getattr(world, "current_turn", 0) or 0)
    woke = []
    for system in ORDER:
        if system in awake:
            continue
        if _test(world, system, int(turn_ended)):
            awake[system] = now
            woke.append({"system": system, "text": line(system)})
    return woke


def asleep(world) -> List[str]:
    """The systems that sleep now — [] with no store or the seam down."""
    store = _store(world)
    if not systems_wake_when_they_matter() or store is None:
        return []
    awake = store.get("awake") or {}
    return [s for s in ORDER if s not in awake]


def payload(world) -> Optional[Dict[str, Any]]:
    """The `wake` key: {"asleep": [{"system", "chips", "notices", "strip"}]}
    — what the client hides — riding only while a system with a surface
    sleeps (absent = nothing hidden)."""
    rows = []
    for system in asleep(world):
        spec = SYSTEMS[system]
        if spec["chips"] or spec["notices"] or spec["strip"]:
            rows.append({"system": system, "chips": list(spec["chips"]),
                         "notices": list(spec["notices"]), "strip": list(spec["strip"])})
    return {"asleep": rows} if rows else None

