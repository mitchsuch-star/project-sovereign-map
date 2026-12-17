"""Row FUN, Session FUN-5 (December 12, 2026) — the sea made plain: four
seas, seven straits.

The ONE source for which sea a province, a fleet, a voyage or a strait
belongs to, and for who commands a sea against a court. `naval.py` keeps the
fleets, the blockade, the landings and the gate's other arms; this module
answers "which sea, and whose" (SYSTEMS_REFERENCE §250, NAVAL_SPEC §22).

    THE SEAS       the Atlantic and the North Sea, the Baltic, the
                   Mediterranean, the Black Sea (the Sea of Marmara counts as
                   the Black Sea's; the Kattegat, the Sound and the Belt as the
                   Baltic's). Drawn from the painted water by
                   `tools/gen_seas.py`, which writes the registry's `seas`,
                   `province_seas` and `straits`.
    A FLEET'S SEAS the seas of every dockyard its court holds right now (a
                   yard taken is a sea lost, and the taker's gained) and its
                   authored stations (the scenario's `navies.<court>.stations`
                   — Britain's Mediterranean and Baltic squadrons). A fleet
                   counts at its full strength in each of its seas; a fleet
                   with no yard and no station sails no sea.
    A STRAIT       a narrow passage the painting draws as narrow water,
                   crossed like a river: a march, no landing, no odds. It is
                   closed to a court while that court's enemies have more
                   fighting strength in its sea than it and its allies —
                   readiness counted, a co-belligerent ally or vassal at 0.8
                   (`naval.combined_effective`), a tie open, the fleet's
                   posture no matter. The enemy uses the same rule (golden
                   rule 5). For everything but the crossing gate a strait is
                   land (guns firing in from next door, the road home, the
                   Congress's mainland, formations).
    A VOYAGE       the long crossings (the registry's `sea_links`) keep their
                   rules (`naval.crossing_check`), save that only fleets that
                   sail the voyage's sea count, on both sides; a landing
                   counts the fleets that sail the target's seas.

Seams (named functions — `tools/playtest_driver.py --seam`):
    `the_straits_are_crossed_like_rivers()` — down, a strait is judged as a
        voyage (the covering fleet's posture, the 1.25 ratio, the shore rule).
    `a_fleet_counts_only_in_its_own_seas()` — down, every fleet counts in
        every sea (FUN1-11: the Royal Navy shut the Bosphorus).
"""
from __future__ import annotations

from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple, Union

ALL_SEAS = ("atlantic", "baltic", "mediterranean", "black_sea")

# A tie is open. Two sides' figures are sums of ships x readiness / 100 and
# 0.8 shares, added in different orders: a true tie can differ in the last
# float bit, and a real difference is never under 0.008.
_TIE = 1e-9

SeaArg = Union[None, str, Iterable[str]]


def the_straits_are_crossed_like_rivers() -> bool:
    """Row FUN, FUN-5 seam (one line to reverse). Down (False): a strait is
    judged as a voyage — covered by posture, the 1.25 ratio, the shore rule —
    instead of the strait rule."""
    return True


def a_fleet_counts_only_in_its_own_seas() -> bool:
    """Row FUN, FUN-5 seam (one line to reverse). Down (False): every fleet
    counts in every sea, as before FUN-5 (FUN1-11)."""
    return True


# ── the registry's sea blocks, by province NAME ──────────────────────────

_CACHE: Dict[str, object] = {"key": None, "data": None}


def _data() -> dict:
    """The registry's `seas`, `province_seas` and `straits`, re-keyed by
    province name — built once per registry object (`_load_europe_registry`
    is lru_cached, so this is once per process unless a test clears it)."""
    from backend.models.region import _load_europe_registry
    registry = _load_europe_registry()
    if _CACHE["key"] is not registry:
        regions = registry.get("regions", {}) or {}

        def name(rid) -> Optional[str]:
            key = rid if isinstance(rid, str) else f"Region_{int(rid):03d}"
            row = regions.get(key)
            return str(row["name"]) if row else None

        province_seas: Dict[str, Tuple[str, ...]] = {}
        for rid, seas in (registry.get("province_seas", {}) or {}).items():
            n = name(rid)
            if n:
                province_seas[n] = tuple(str(s) for s in seas)
        straits: Dict[FrozenSet[str], dict] = {}
        for row in registry.get("straits", []) or []:
            ends = [name(r) for r in (row.get("between") or [])[:2]]
            if len(ends) == 2 and all(ends):
                straits[frozenset(ends)] = {
                    "name": str(row.get("name", "")), "sea": str(row.get("sea", "")),
                    "between": (str(ends[0]), str(ends[1])),
                    "icon": [int(v) for v in (row.get("icon") or [0, 0])[:2]]}
        seas = {str(s.get("id")): dict(s) for s in registry.get("seas", []) or []}
        _CACHE["data"] = {"province_seas": province_seas, "straits": straits, "seas": seas}
        _CACHE["key"] = registry
    return _CACHE["data"]  # type: ignore[return-value]


def _on_europe(world) -> bool:
    return getattr(world, "sovereign_map", "legacy") == "europe"


def sea_name(sea: Optional[str]) -> str:
    """'the Black Sea' — the registry's own words for a sea id."""
    if not sea:
        return "the sea"
    row = _data()["seas"].get(sea) or {}
    return str(row.get("name") or str(sea).replace("_", " "))


def seas_of_province(world, province: str) -> Tuple[str, ...]:
    """The seas a province's shore lies on (none inland or off the Europe
    map)."""
    if not _on_europe(world):
        return ()
    return _data()["province_seas"].get(str(province), ())


def strait_at(world, region_a: str, region_b: str) -> Optional[dict]:
    """The strait between two provinces, or None."""
    if not _on_europe(world):
        return None
    return _data()["straits"].get(frozenset((str(region_a), str(region_b))))


def is_strait(world, region_a: str, region_b: str) -> bool:
    return strait_at(world, region_a, region_b) is not None


def all_straits(world) -> List[dict]:
    """Every strait, by name (none off the Europe map)."""
    if not _on_europe(world):
        return []
    return sorted(_data()["straits"].values(), key=lambda s: s["name"])


def strait_pairs(world) -> FrozenSet[FrozenSet[str]]:
    if not _on_europe(world):
        return frozenset()
    return frozenset(_data()["straits"])


def gated_pairs(world) -> FrozenSet[FrozenSet[str]]:
    """Every pair the crossing gate judges: the voyages and the straits."""
    from backend.game_logic.naval import get_sea_link_pairs
    return frozenset(get_sea_link_pairs(world)) | strait_pairs(world)


def voyage_sea(world, region_a: str, region_b: str) -> Optional[str]:
    """The one sea a voyage sails (`tools/gen_seas.py --check` holds every
    voyage to exactly one)."""
    other = seas_of_province(world, region_b)
    common = [s for s in seas_of_province(world, region_a) if s in other]
    return common[0] if common else None


def crossing_sea(world, region_a: str, region_b: str) -> Optional[str]:
    """The sea a strait or a voyage crosses; None for a plain road."""
    strait = strait_at(world, region_a, region_b)
    if strait is not None:
        return strait["sea"]
    from backend.game_logic.naval import is_sea_link
    if not is_sea_link(world, region_a, region_b):
        return None
    return voyage_sea(world, region_a, region_b)


# ── which seas a fleet sails ──────────────────────────────────────────────

def fleet_seas_map(world) -> Dict[str, FrozenSet[str]]:
    """{court -> the seas its fleet sails}: each court's authored stations,
    and the seas of every dockyard it holds right now — one pass over the
    yards (no per-region scan: golden rule 8). A court not in the map sails
    no sea."""
    from backend.game_logic import naval
    out: Dict[str, set] = {}
    for nation, rec in naval.iter_fleet_records(world):
        out[nation] = {str(s) for s in (rec.get("stations") or []) if str(s) in ALL_SEAS}
    for yard in naval.all_dockyard_provinces(world):
        holder = naval._controller(world, yard)
        if holder:
            out.setdefault(holder, set()).update(seas_of_province(world, yard))
    return {n: frozenset(s) for n, s in out.items()}


def _counts_everywhere(world) -> bool:
    return not a_fleet_counts_only_in_its_own_seas() or not _on_europe(world)


def fleet_seas(world, nation: str, seas_map: Optional[dict] = None) -> FrozenSet[str]:
    """The seas `nation`'s fleet sails. Seam down, or off the Europe map:
    every sea."""
    if _counts_everywhere(world):
        return frozenset(ALL_SEAS)
    seas_map = seas_map if seas_map is not None else fleet_seas_map(world)
    return seas_map.get(nation, frozenset())


def _as_seas(sea: SeaArg) -> Optional[FrozenSet[str]]:
    if sea is None:
        return None
    if isinstance(sea, str):
        return frozenset((sea,))
    found = frozenset(str(s) for s in sea)
    return found or None


def sails(world, nation: str, sea: SeaArg, seas_map: Optional[dict] = None) -> bool:
    """Does `nation`'s fleet count in `sea` (one sea, or any of several)?
    Always, for no sea named, with the seam down, or off the Europe map."""
    wanted = _as_seas(sea)
    if wanted is None or _counts_everywhere(world):
        return True
    return bool(wanted & fleet_seas(world, nation, seas_map))


def sea_strength(world, nation: str, sea: SeaArg, against: str,
                 seas_map: Optional[dict] = None, leaving: Iterable[str] = ()) -> float:
    """`nation`'s side's fighting strength in `sea` against `against`: its own
    fleet if it sails that sea, each co-belligerent ally or vassal that does
    at 0.8 (`naval.combined_effective`, read sea by sea). `leaving`: courts
    read as if at peace with `against` (`peace_that_opens`)."""
    from backend.game_logic import naval
    return naval.combined_effective(world, nation, against, sea=sea, seas_map=seas_map,
                                    leaving=leaving)


def commander_of(world, sea: Optional[str], against: str,
                 seas_map: Optional[dict] = None,
                 leaving: Iterable[str] = ()) -> Tuple[Optional[str], float]:
    """The enemy of `against` with the most fighting strength in `sea` (its
    side pooled), and that figure; (None, 0.0) when no enemy sails it. A tie
    goes to the name first in the alphabet (a stable reading). `leaving`:
    courts read as if they had made peace with `against` — none holds the
    sea, none pools beside another (`peace_that_opens`)."""
    from backend.game_logic import naval
    seas_map = seas_map if seas_map is not None else fleet_seas_map(world)
    best: Optional[str] = None
    best_v = 0.0
    for nation, _rec in naval.iter_fleets(world):
        if nation == against or not against or not world.is_at_war(nation, against):
            continue
        if leaving and nation in leaving:
            continue
        if not sails(world, nation, sea, seas_map):
            continue
        value = sea_strength(world, nation, sea, against, seas_map, leaving)
        if value <= 0:
            continue
        if value > best_v or (value == best_v and best is not None and nation < best):
            best, best_v = nation, value
    return best, best_v


# ── FUN5-81: what opens a closed sea — peace, and how far building is ────────
# The user's play of FUN-5 (December 14, 2026): over a closed strait he asked
# "how do you move navy to strait". Nothing on the board moves a fleet: the
# hover now says so, names the peace that opens the sea, and says how many
# ships building alone would take.

_KEELS_CAP = 5000   # a guard on the count's loop; no board comes near it


def peace_that_opens(world, mover: str, sea: Optional[str],
                     seas_map: Optional[dict] = None) -> List[str]:
    """The courts whose peace with `mover` opens `sea`'s straits, in order:
    the court that holds it, then whoever would hold it once that court had
    made peace, until `mover`'s side is no longer the weaker there. The
    strait rule's own figures with the courts named counted out (`leaving`)
    — the board is not touched. Empty when no enemy holds the sea."""
    seas_map = seas_map if seas_map is not None else fleet_seas_map(world)
    gone: List[str] = []
    while len(gone) < 64:
        commander, theirs = commander_of(world, sea, mover, seas_map, leaving=gone)
        if commander is None:
            break
        if theirs <= sea_strength(world, mover, sea, commander, seas_map) + _TIE:
            break
        gone.append(commander)
    return gone


def building_to_open(world, mover: str, sea: Optional[str], commander: Optional[str],
                     seas_map: Optional[dict] = None,
                     watch: Optional[float] = None) -> Optional[Tuple[int, int]]:
    """How far building is: (ships, turns) — the new ships `mover` must lay
    down, at the most its yards build a turn, before its side matches the
    holder's fighting strength in `sea` (a tie is open), and the turns that
    takes. Played out by the yards' and the crews' own rules, turn by turn:
    the turn's keels, each come aboard green (`naval.keel_fold`; one a turn
    while a blockade holds, else two), then the turn's change to the crews'
    readiness (`naval.readiness_step` — a blockade wears them down to 50;
    free of it they drill up to `naval.readiness_ceiling`). The blockade is
    asked each turn of the fleet as it then stands (`naval.blockade_holds`):
    a fleet built large enough is no longer blockaded.

    What is read as it stands today and held so: every OTHER fleet — the
    holder's, our allies', the watch on our ports.

    None when no keel of `mover`'s counts in `sea`: it keeps no navy, or its
    fleet does not sail that sea. (0, 0) when its side is not the weaker.
    `watch`: a caller that has read `naval.blockade_watch` already hands it
    in (a pass over the fleets)."""
    from backend.game_logic import naval
    own = naval.get_fleet(world, mover)
    if own is None or not commander or not sails(world, mover, sea, seas_map):
        return None
    theirs = sea_strength(world, commander, sea, mover, seas_map)
    allies = (sea_strength(world, mover, sea, commander, seas_map)
              - naval.effective_strength(own))
    ships, readiness = int(own.get("ships", 0) or 0), int(own.get("readiness", 0) or 0)

    def strength() -> float:
        return ships * readiness / 100.0

    def short() -> bool:
        return theirs > allies + strength() + _TIE

    if not short():
        return 0, 0
    watch = float(naval.blockade_watch(world, mover) if watch is None else watch)
    others: Optional[Dict[str, float]] = None   # the fleets' strengths, read once if needed
    laid = turns = 0
    while laid < _KEELS_CAP:
        turns += 1
        built = 0
        while built < (naval.SHIP_BUILD_RATE_BLOCKADED
                       if naval.blockade_holds(watch, strength())
                       else naval.SHIP_BUILD_RATE):
            ships, readiness = naval.keel_fold(ships, readiness)
            laid += 1
            built += 1
            if not short():
                return laid, turns
        if naval.blockade_holds(watch, strength()):
            readiness = naval.readiness_step(readiness, True, 0)
        else:
            if others is None:
                others = {n: naval.effective_strength(r) for n, r in naval.iter_fleets(world)}
            others[mover] = strength()
            readiness = naval.readiness_step(
                readiness, False, naval.readiness_ceiling(world, mover, others))
        if not short():
            return laid, turns
    return laid, turns


def _courts(names: List[str]) -> str:
    """'Britain', 'Britain and Russia', 'Britain, Russia and the Ottoman
    Empire' — each court as it stands inside a sentence."""
    from backend.display_names import display_nation_in_sentence
    shown = [display_nation_in_sentence(n) for n in names]
    if len(shown) <= 1:
        return "".join(shown)
    return ", ".join(shown[:-1]) + " and " + shown[-1]


def building_words(world, mover: str, sea: Optional[str], commander: Optional[str],
                   seas_map: Optional[dict] = None) -> str:
    """How far building is, in words — "about 116 more ships to match them —
    about 116 turns, as our yards build 1 a turn while we are blockaded (a
    blockade also wears our crews down to 50% ready)". "" when no keel of
    ours counts in `sea` (`building_to_open` is None) or none is needed."""
    from backend.game_logic import naval
    own = naval.get_fleet(world, mover)
    if own is None or not commander or not sails(world, mover, sea, seas_map):
        return ""
    watch = naval.blockade_watch(world, mover)
    found = building_to_open(world, mover, sea, commander, seas_map, watch)
    if not found or not found[0]:
        return ""
    need, turns = found
    # "about" once it takes more than a turn: the board moves while the keels
    # are laid, and the count holds today's (the docstring above)
    about = "about " if turns > 1 else ""
    blockaded = naval.blockade_holds(watch, naval.effective_strength(own))
    rate = int(naval.SHIP_BUILD_RATE_BLOCKADED if blockaded else naval.SHIP_BUILD_RATE)
    pace = f"our yards build {rate} a turn"
    if blockaded:
        pace += " while we are blockaded"
        floor = int(naval.READINESS_BLOCKADE_FLOOR)
        if int(own.get("readiness", 0) or 0) > floor:
            # the count above holds it: the rot to the floor is played out
            pace += f" (a blockade also wears our crews down to {floor}% ready)"
    return (f"{about}{need} more ship{'' if need == 1 else 's'} to match them — "
            f"{about}{turns} turn{'' if turns == 1 else 's'}, as {pace}")


def _fleet_words(nation: Optional[str]) -> str:
    from backend.game_logic.naval import _fleet_label
    return _fleet_label(str(nation or ""), {})


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _figure(x: float) -> str:
    return f"{x:.0f}"


def _figures(theirs: float, ours: float) -> Tuple[str, str]:
    """Row FUN, FUN-5 (FUN5-62, the review of December 12): the two sides'
    figures, whole — unless they round alike while one side is the stronger,
    when they take the places that part them ("10.4 to our 10.0"). A strait
    is closed only while theirs is the greater and a tie is open, so a closed
    strait must never read as a tie (the figures differ by 0.008 at least,
    `_TIE`'s note, so three places always part them)."""
    t, o = _figure(theirs), _figure(ours)
    for places in (1, 2, 3):
        if t != o or abs(theirs - ours) <= _TIE:
            break
        t, o = f"{theirs:.{places}f}", f"{ours:.{places}f}"
    return t, o


# ── how a figure is made (FUN5-37) ─────────────────────────────────────────
# M3's second reading (Dec 12): all six readers saw the fleets' numbers on the
# map (ships: France 45, Spain 30) and the plates' figures (our 47) and could
# not make one from the other. The plate counts each fleet's ships times its
# readiness, an ally's at four-fifths; the hover now says so, fleet by fleet.

def side_fleets(world, nation: str, sea: SeaArg, against: str,
                seas_map: Optional[dict] = None) -> List[dict]:
    """The fleets behind `sea_strength(world, nation, sea, against)`, one row
    each — read by `naval.combined_effective`'s own rule (shown = applied):
    `nation`'s fleet if it sails `sea`, then each co-belligerent ally or
    vassal that sails it, at four-fifths."""
    from backend.game_logic import naval
    if sea is not None and seas_map is None and not _counts_everywhere(world):
        seas_map = fleet_seas_map(world)
    rows: List[dict] = []
    own = naval.get_fleet(world, nation)
    if own and sails(world, nation, sea, seas_map):
        value = naval.effective_strength(own)
        if value > 0:
            rows.append({"nation": nation, "ally": False, "value": value,
                         "ships": int(own.get("ships", 0) or 0),
                         "readiness": int(own.get("readiness", 0) or 0)})
    for partner, rec in naval.iter_fleets(world):
        if not naval._is_pooled_partner(world, nation, partner, against):
            continue
        if not sails(world, partner, sea, seas_map):
            continue
        value = naval.POOL_ALLIED * naval.effective_strength(rec)
        if value > 0:
            rows.append({"nation": partner, "ally": True, "value": value,
                         "ships": int(rec.get("ships", 0) or 0),
                         "readiness": int(rec.get("readiness", 0) or 0)})
    return rows


def _part_figure(x: float) -> str:
    """A part of a figure: whole when it is whole, else to one place — the
    parts then add up to the plate's whole figure (31.5 + 15.6 = 47.1, "47")."""
    return f"{x:.0f}" if abs(x - round(x)) < 0.05 else f"{x:.1f}"


def _ready_words(readiness: int) -> str:
    return "all ready" if int(readiness) >= 100 else f"{int(readiness)}% ready"


def _part_words(row: dict, mover: str) -> str:
    who = "our fleet" if row["nation"] == mover else _fleet_words(row["nation"])
    tail = "; an ally, at four-fifths" if row["ally"] else ""
    return (f"{who} {_part_figure(row['value'])} ({row['ships']} ships, "
            f"{_ready_words(row['readiness'])}{tail})")


def count_line(world, sea: str, nation: str, commander: Optional[str],
               seas_map: Optional[dict] = None) -> str:
    """The sea hover's last sentence: each side's figure, fleet by fleet —
    "Theirs, 110: the Royal Navy 100 (100 ships, all ready), the Russian
    fleet 10.4 (20 ships, 65% ready; an ally, at four-fifths). Ours, 0: no
    fleet of ours or of an ally sails it." Empty when neither side counts."""
    if commander:
        theirs = side_fleets(world, commander, sea, nation, seas_map)
        ours = side_fleets(world, nation, sea, commander, seas_map)
    else:
        theirs = []
        ours = (side_fleets(world, nation, sea, "", seas_map)
                if sails(world, nation, sea, seas_map) else [])
    if not theirs and not ours:
        return ""
    allied = any(r["ally"] for r in theirs + ours)
    lead = ("Each fleet counts its ships times how ready they are"
            + (", an ally's at four-fifths." if allied else "."))
    parts = [lead]
    ours_total = sum(r["value"] for r in ours)
    ours_fig = _figure(ours_total)
    if commander:
        theirs_fig, ours_fig = _figures(sum(r["value"] for r in theirs), ours_total)
        parts.append(f"Theirs, {theirs_fig}: "
                     + ", ".join(_part_words(r, nation) for r in theirs) + ".")
    if ours:
        parts.append(f"Ours, {ours_fig}: "
                     + ", ".join(_part_words(r, nation) for r in ours) + ".")
    else:
        parts.append("Ours, 0: no fleet of ours or of an ally sails it.")
    return " ".join(parts)


def _pooled_seas(world, nation: str, player: Optional[str],
                 seas_map: Optional[dict] = None) -> Dict[str, List[str]]:
    """{principal -> the seas where `nation`'s fleet counts at four-fifths
    beside it} — read by the plates' own rule (`sea_rows`): in each sea it
    sails that an enemy of the player's holds, an ally or vassal of the
    player's pools on the player's side (principal = the player) and an ally
    of the holder's on the holder's; the holder itself counts in full. Off
    the Europe map or with the fleet seam down, one entry without seas."""
    from backend.game_logic import naval
    out: Dict[str, List[str]] = {}
    if not player or nation == player:
        return out
    if not _on_europe(world) or _counts_everywhere(world):
        for enemy, _r in naval.iter_fleets(world):
            if enemy in (player, nation) or not world.is_at_war(enemy, player):
                continue
            if naval._is_pooled_partner(world, player, nation, enemy):
                return {player: []}
            if naval._is_pooled_partner(world, enemy, nation, player):
                out.setdefault(enemy, [])
        return out
    for sid in ALL_SEAS:
        if not sails(world, nation, sid, seas_map):
            continue
        holder, _v = commander_of(world, sid, player, seas_map)
        if not holder or holder == nation:
            continue
        if naval._is_pooled_partner(world, player, nation, holder):
            out.setdefault(player, []).append(sid)
        elif naval._is_pooled_partner(world, holder, nation, player):
            out.setdefault(holder, []).append(sid)
    return out


def seas_listed(sailed: Iterable[str]) -> str:
    """'the Atlantic and the North Sea, and the Mediterranean' — the seas in
    `sailed`, in the map's order, a comma before the last "and" (one sea's own
    name holds an "and"). '' for none."""
    wanted = {str(s) for s in sailed}
    names = [sea_name(s) for s in ALL_SEAS if s in wanted]
    if not names:
        return ""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + ", and " + names[-1]


def fleet_counts_line(world, nation: str, rec: dict,
                      seas_map: Optional[dict] = None, player: Optional[str] = None) -> str:
    """A fleet's hover: its fighting strength (ships times readiness, the
    figure the plates add up) and the seas it counts in — "Fighting strength
    31.5: 45 ships, 70% ready. It counts only in the seas of its dockyards:
    the Atlantic and the North Sea, the Mediterranean, and the Black Sea." """
    from backend.game_logic import naval
    head = (f"Fighting strength {_part_figure(naval.effective_strength(rec))}: "
            f"{int(rec.get('ships', 0) or 0)} ships, "
            f"{_ready_words(int(rec.get('readiness', 0) or 0))}.")
    # M3b (Dec 12): two readers of three read Spain's own 19.5 beside the
    # 15.6 the Mediterranean counts for it as a mistake — an ally's fleet
    # says it counts four-fifths on its side (and where, when not in every
    # sea it counts in)
    pooled = _part_figure(naval.POOL_ALLIED * naval.effective_strength(rec))
    every = set(fleet_seas(world, nation, seas_map)) if _on_europe(world) else set()
    for principal, where in sorted(_pooled_seas(world, nation, player, seas_map).items()):
        side = ("On our side" if principal == player
                else f"Beside {_fleet_words(principal)}")
        place = ""
        if where and set(where) != every:
            named = [sea_name(s) for s in where]
            place = " in " + (named[0] if len(named) == 1
                              else ", ".join(named[:-1]) + ", and " + named[-1])
        head += f" {side}, as an ally, it counts at four-fifths{place}: {pooled}."
    if not _on_europe(world):
        return head
    if _counts_everywhere(world):
        return head + " It counts in every sea."
    sailed = fleet_seas(world, nation, seas_map)
    if not sailed:
        return head + " It counts in no sea: it holds no dockyard."
    names = [sea_name(s) for s in ALL_SEAS if s in sailed]
    listed = seas_listed(sailed)
    stations = any(str(s) in ALL_SEAS for s in (rec.get("stations") or []))
    whose = "the seas of its dockyards and its stations" if stations else "the seas of its dockyards"
    # the reason first, then the list (the press: "…and the Black Sea, the
    # seas of its dockyards" read as a fourth sea)
    # Row FUN, S16 (FUN5-81): the piece stands at one yard and its hover
    # named a "Station" — the user asked how to move it to a strait. It is
    # never moved: it counts whole in each of its seas, all at once.
    never = (" A fleet is never moved: it counts there in full." if len(names) == 1
             else " A fleet is never moved: it counts in full in each of them at once.")
    return f"{head} It counts only in {whose}: {listed}.{never}"


# ── the strait rule ───────────────────────────────────────────────────────

def strait_verdict(world, mover: str, from_region: str, to_region: str,
                   base: dict, seas_map: Optional[dict] = None,
                   words: bool = True) -> dict:
    """The strait rule: closed to `mover` while its enemies have more
    fighting strength in the strait's sea than its side does. The result
    keeps every key of `naval.crossing_check`'s (`allowed` the only one a
    gate reads) and adds `kind`, `sea`, `sea_name`, `strait`, `commander`,
    `ours` and `theirs`; `line` says the verdict in plain words, open or
    closed (the hover); `message` is the refusal, with the ways through
    (`words=False`, a gate that reads `allowed` alone: the line only)."""
    strait = strait_at(world, from_region, to_region) or {}
    sea = str(strait.get("sea") or "") or None
    name = str(strait.get("name") or "the strait")
    seas_map = seas_map if seas_map is not None else fleet_seas_map(world)
    commander, theirs = commander_of(world, sea, mover, seas_map)
    ours = sea_strength(world, mover, sea, commander, seas_map) if commander else 0.0
    out = dict(base)
    out.update({"kind": "strait", "sea": sea, "sea_name": sea_name(sea),
                "strait": name, "commander": commander,
                "theirs": round(theirs, 1), "ours": round(ours, 1),
                "floor": 1.0, "window": False})
    if commander is None:
        out.update({"allowed": True, "verdict": "open", "message": ""})
        out["line"] = strait_open_line(name, sea, None, 0.0, 0.0)
        return out
    out.update({"coverer": commander, "coverage": round(theirs, 1),
                "mover_effective": round(ours, 1),
                "ratio": round(ours / theirs, 2) if theirs > 0 else None})
    if theirs <= ours + _TIE:   # a tie is open
        out.update({"allowed": True, "verdict": "open_ratio", "message": ""})
        out["line"] = strait_open_line(name, sea, commander, theirs, ours)
        return out
    out.update({"allowed": False, "verdict": "shut"})
    out["line"] = strait_closed_line(name, sea, commander, theirs, ours)
    out["message"] = out["line"]
    if words:
        out["message"] += " " + strait_ways_through(world, mover, name, sea, commander, seas_map)
    return out


def strait_open_line(name: str, sea: Optional[str], commander: Optional[str],
                     theirs: float, ours: float) -> str:
    """'The Bosphorus is open: no enemy fleet sails the Black Sea.'"""
    if commander is None:
        return f"{_cap(name)} is open: no enemy fleet sails {sea_name(sea)}."
    t, o = _figures(theirs, ours)
    return (f"{_cap(name)} is open: on {sea_name(sea)} our side's fighting "
            f"strength is {o} to {_fleet_words(commander)}'s {t}.")


def strait_closed_line(name: str, sea: Optional[str], commander: Optional[str],
                       theirs: float, ours: float) -> str:
    """'The Bosphorus is closed: the Ottoman fleet holds the Black Sea,
    fighting strength 9 to our 0.'"""
    t, o = _figures(theirs, ours)
    return (f"{_cap(name)} is closed: {_fleet_words(commander)} holds "
            f"{sea_name(sea)}, fighting strength {t} to our {o}.")


def strait_short(open_: bool, sea: Optional[str], commander: Optional[str]) -> str:
    """The strait's second line on the sea map, under its name: open or closed
    to our armies, and why — the sea it lies on and who holds it there.
    'Closed: the Royal Navy holds the Baltic'.

    Row FUN, FUN-5 (FUN5-32): M3's blind readers named every sea's holder,
    but for the four straits the pictures did not hover they had only the
    ring's colour ("red, I assume closed") and no reason; and all six asked
    which sea the Strait of Gibraltar answers to (its mark stands at the
    Atlantic's edge; its sea is the Mediterranean)."""
    if not open_:
        if commander:
            return f"Closed: {_fleet_words(commander)} holds {sea_name(sea)}"
        return f"Closed to our armies: an enemy fleet holds {sea_name(sea)}"
    if commander:
        return f"Open: we hold our own on {sea_name(sea)}"
    return f"Open: no enemy fleet sails {sea_name(sea)}"


def strait_ways_through(world, mover: str, name: str, sea: Optional[str],
                        commander: Optional[str], seas_map: dict,
                        by_sea: Optional[dict] = None) -> str:
    """The closed strait's ways through, each one true on this board: make
    peace with the court (or courts) whose fleet holds the sea, take their
    yards on it (when yards, not a station, put them there), build — at the
    yard THE ADMIRALTY's button names — or take a yard on it, win an ally
    whose fleet sails it.

    Row FUN, S16 (FUN5-81, December 14, 2026 — the user's play: "how do you
    move navy to strait"): it says first that a fleet is never moved and
    whether ours sails this sea already; it names ONE yard, the keel
    button's (`naval.keel_yard` — it named the yards on the strait's own sea,
    Provence, while the button said Bordelais); it names the peace that
    opens it (`peace_that_opens`); and it ends on how far building is
    (`building_words`: the ships to match them, the yards' rate).

    Everything after the first sentence is the SEA's, not the strait's
    (`_sea_ways`); `by_sea` is a caller's memo for it — the four straits of
    the Mediterranean read it once (`strait_rows`)."""
    key = (sea, commander)
    if by_sea is not None and key in by_sea:
        tail = by_sea[key]
    else:
        tail = _sea_ways(world, mover, sea, commander, seas_map)
        if by_sea is not None:
            by_sea[key] = tail
    return f"An army crosses {name} only while no enemy fleet holds its sea. {tail}"


def _sea_ways(world, mover: str, sea: Optional[str], commander: Optional[str],
              seas_map: Optional[dict]) -> str:
    """`strait_ways_through` after its first sentence: the ways to open the
    straits of `sea`, held against `mover` by `commander`."""
    from backend.game_logic import naval
    yards = naval.all_dockyard_provinces(world)
    peace = peace_that_opens(world, mover, sea, seas_map)
    keel_at = naval.keel_yard(world, mover)
    one_fleet = "a ship built at any of our dockyards joins the one fleet"
    building = building_words(world, mover, sea, commander, seas_map)
    ways: List[str] = []
    if _counts_everywhere(world):
        # FUN5-72 (the review of December 12): the seam down, every fleet
        # counts in every sea — a yard taken stops no fleet sailing anywhere,
        # and any yard of ours builds for this sea (`naval._shut_remedy`'s rule).
        if keel_at:
            ways.append(f"build warships at {keel_at} ({naval.SHIP_COST} gold a ship) — "
                        f"{one_fleet}" + (f": {building}" if building else ""))
        else:
            ways.append("take a dockyard, to build warships at")
        if peace:
            ways.append(f"make peace with {_courts(peace)}")
        ways.append("win an ally with a fleet")
        return "To open it, " + "; or ".join(ways) + "."
    own = naval.get_fleet(world, mover)
    ours_sail = own is not None and sails(world, mover, sea, seas_map)
    own_strength = naval.effective_strength(own) if own else 0.0
    never = "A fleet is never moved: it sails every sea where its country holds a dockyard"
    if own is None:
        moved = f"{never}, and we keep no navy."
    elif not ours_sail:
        moved = f"{never}, and we hold none on {sea_name(sea)}."
    elif own_strength <= 0:
        moved = f"{never}, and ours would sail {sea_name(sea)}, but we have no ships."
    else:
        moved = f"{never}, and ours sails {sea_name(sea)} already."
    if peace:
        ways.append(f"make peace with {_courts(peace)}")
    theirs = sorted(y for y in yards if naval._controller(world, y) == commander
                    and sea in seas_of_province(world, y))
    stationed = sea in {str(s) for s in ((naval.get_fleet(world, commander or "") or {})
                                         .get("stations") or [])}
    if theirs and not stationed:
        names = " and ".join(theirs) if len(theirs) <= 2 else ", ".join(theirs)
        ways.append(f"take {names} — {'its dockyard' if len(theirs) == 1 else 'their dockyards'} "
                    f"on {sea_name(sea)} — and that fleet no longer sails there")
    last = ""
    if ours_sail and keel_at:
        # FUN5-37: the price beside the way (M3's reader: "build warships
        # at Provence" said nothing of what it costs)
        ways.append(f"build warships at {keel_at} ({naval.SHIP_COST} gold a ship) — {one_fleet}")
        if building:
            last = f" Building alone needs {building}."
    elif own is not None and not ours_sail:
        ways.append(f"take a dockyard on {sea_name(sea)}, and our fleet sails it too")
        # Row FUN, S16 (the user: "assure ships have ui for all actions"): the
        # yard of our own first — raised, rising or to repair — where a
        # province of ours lies on that sea (`naval.yard_way_on`). "Take" one
        # was the only way named; THE ADMIRALTY's button raises it.
        yard = naval.yard_way_on(world, mover, sea)
        if yard:
            ways[-1] = f"{yard}, or {ways[-1]}"
        last = (f" Building {'warships ' if yard else ''}alone will not open it: our "
                f"ships count on {sea_name(sea)} "
                f"only once we hold a dockyard there")
        if own_strength > 0 and commander:
            held = sea_strength(world, commander, sea, mover, seas_map)
            would = sea_strength(world, mover, sea, commander, seas_map) + own_strength
            t, o = _figures(held, would)
            last += f" (they would count {o} to their {t} today)"
        last += "."
    ways.append(f"win an ally whose fleet sails {sea_name(sea)}")
    return f"{moved} To open it, " + "; or ".join(ways) + "." + last


def strait_rows(world, nation: str, seas_map: Optional[dict] = None) -> List[dict]:
    """Every strait with `nation`'s verdict on it, for the map: the strait
    rule's own figures (shown = applied)."""
    if not _on_europe(world) or not nation:
        return []
    from backend.game_logic import naval
    seas_map = seas_map if seas_map is not None else fleet_seas_map(world)
    rows: List[dict] = []
    by_sea: dict = {}   # FUN5-81: a sea's ways, read once for all its straits
    for strait in all_straits(world):
        a, b = strait["between"]
        base = {"allowed": True, "verdict": "open", "coverer": None, "coverage": 0.0,
                "mover_effective": 0.0, "ratio": None, "floor": 1.0, "window": False,
                "message": ""}
        if naval.has_naval_layer(world) and the_straits_are_crossed_like_rivers():
            # the row carries its ways apart (below): the verdict's words once
            v = strait_verdict(world, nation, a, b, base, seas_map, words=False)
        else:
            v = naval.crossing_check(world, nation, a, b)
            v.setdefault("line", "")
        verdict = str(v.get("verdict", "open"))
        open_ = verdict in ("open", "open_ratio", "window")
        commander = str(v.get("commander") or v.get("coverer") or "")
        ways = ""
        if not open_ and naval.has_naval_layer(world) and the_straits_are_crossed_like_rivers():
            ways = strait_ways_through(world, nation, strait["name"], strait["sea"],
                                       commander or None, seas_map, by_sea)
        rows.append({"name": strait["name"], "link_a": a, "link_b": b,
                     "sea": strait["sea"], "sea_name": sea_name(strait["sea"]),
                     "icon": list(strait["icon"]), "verdict": verdict, "open": open_,
                     "commander": commander,
                     "line": str(v.get("line") or naval.crossing_line(world, a, b, v, nation)),
                     "short": strait_short(open_, strait["sea"], commander or None),
                     "ways": ways})
    return rows


def sea_rows(world, nation: str, seas_map: Optional[dict] = None) -> List[dict]:
    """The sea map mode's plates: for each sea, who commands it against
    `nation`, the two fighting strengths and the line — the strait rule's own
    figures (shown = applied)."""
    if not _on_europe(world) or not nation:
        return []
    from backend.game_logic import naval
    seas_map = seas_map if seas_map is not None else fleet_seas_map(world)
    own = naval.get_fleet(world, nation) or {}
    has_ships = int(own.get("ships", 0) or 0) > 0
    rows: List[dict] = []
    for sid, row in _data()["seas"].items():
        commander, theirs = commander_of(world, sid, nation, seas_map)
        if commander:
            ours = sea_strength(world, nation, sid, commander, seas_map)
        else:
            ours = (sea_strength(world, nation, sid, "", seas_map)
                    if sails(world, nation, sid, seas_map) else 0.0)
        held = commander is not None and theirs > ours + _TIE
        # The straits on this sea, by name — none lies on the Atlantic (the
        # sea probe's find: its plate said "its straits are closed").
        here = sorted(s["name"] for s in _data()["straits"].values() if s["sea"] == sid)
        if here:
            names = _cap(" and ".join([", ".join(here[:-1]), here[-1]]) if len(here) > 1
                         else here[0])
            verb = "is" if len(here) == 1 else "are"
            open_tail = f" {names} {verb} open to our armies."
            shut_tail = f" {names} {verb} closed to our armies."
        else:
            open_tail = shut_tail = (" No strait lies on it: each crossing's dashed line on "
                                     "the map says whether our armies may cross it.")
        # the plate's second line: who holds it against us, the two figures
        t_fig, o_fig = _figures(theirs, ours)
        if commander is None:
            short = f"No enemy fleet · ours {_figure(ours)}" if ours > 0 else "No enemy fleet"
        elif held:
            short = f"{_cap(_fleet_words(commander))} holds it: {t_fig} to our {o_fig}"
        else:
            short = f"Ours to cross: {o_fig} to {_fleet_words(commander)}'s {t_fig}"
        if commander is None:
            if ours > 0:
                tail = f" Ours sails it, fighting strength {_figure(ours)}."
            elif not has_ships:
                tail = " We have no fleet."
            else:
                tail = " Ours does not sail it: we hold no dockyard on it."
            line = f"No enemy fleet sails {sea_name(sid)}.{tail}{open_tail}"
        elif held:
            line = (f"{_cap(_fleet_words(commander))} holds {sea_name(sid)}, fighting "
                    f"strength {t_fig} to our {o_fig}.{shut_tail}")
        else:
            line = (f"We hold our own on {sea_name(sid)}, fighting strength {o_fig} "
                    f"to {_fleet_words(commander)}'s {t_fig}.{open_tail}")
        rows.append({"id": sid, "name": sea_name(sid),
                     "plate": [int(v) for v in (row.get("plate") or [0, 0])[:2]],
                     # Row FUN, FUN-5 (FUN5-16): every point of the sea's
                     # own water the plate may stand at, ranked; the map
                     # takes the first one clear of the panels
                     "plates": [[int(v) for v in p[:2]]
                                for p in (row.get("plates") or [row.get("plate") or [0, 0]])],
                     "commander": commander or "",
                     # whole numbers: Godot crashes on floats (golden rule 2)
                     "theirs": int(round(theirs)), "ours": int(round(ours)),
                     "closed": bool(held), "line": line,
                     "short": short,
                     # FUN5-37: the fleets behind the two figures
                     "count": count_line(world, sid, nation, commander, seas_map)})
    return rows
