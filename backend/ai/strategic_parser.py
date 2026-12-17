"""
Strategic Command Parser for Project Sovereign (Phase 5.2).

Detects multi-turn strategic commands (MOVE_TO, PURSUE, HOLD, SUPPORT)
and classifies targets as region, marshal, or generic.

This module provides detection functions called by parser.py.
It does NOT execute strategic orders — that's Phase C (StrategicExecutor).

DESIGN NOTES:
- "move to" (2 words) = tactical (immediate 1-region move)
- "march to" = strategic (multi-turn campaign)
- Enemy marshal MOVE_TO auto-converts to PURSUE
- Friendly marshal MOVE_TO snapshots their location
"""

import re
from typing import Dict, Optional, Tuple

from backend.ai import parse_trace as _ptrace  # DD-0 S3: the parse trace (no-op outside a request)
from backend.errors import report

# Try to import WorldState for type hints; not strictly required at runtime
try:
    from backend.models.world_state import WorldState
except ImportError:
    WorldState = None


# ════════════════════════════════════════════════════════════════════════════════
# CARDINAL DIRECTION SYSTEM
# ════════════════════════════════════════════════════════════════════════════════
# Approximate grid positions (row=0 is north, col=0 is west) for direction resolution.
# These are rough geographic placements — no real coordinates needed.

# Derived from region.py grid_position (single source of truth)
from backend.models.region import REGIONS_DATA as _REGIONS_DATA
from backend.ai.nation_names import resolve_typed_nation
from backend.ai.clause_guards import HONORIFIC
from backend.ai.attack_vocabulary import (
    LeveredPattern, arrival_tail_alternation, levered_arrival_pattern)

REGION_POSITIONS: Dict[str, Tuple[int, int]] = {
    name: data["grid_position"]
    for name, data in _REGIONS_DATA.items()
}

# Direction keywords → (row_delta, col_delta) where negative row = north, positive col = east
DIRECTION_VECTORS: Dict[str, Tuple[int, int]] = {
    "north": (-1, 0), "northward": (-1, 0), "northwards": (-1, 0),
    "south": (1, 0), "southward": (1, 0), "southwards": (1, 0),
    "east": (0, 1), "eastward": (0, 1), "eastwards": (0, 1),
    "west": (0, -1), "westward": (0, -1), "westwards": (0, -1),
    "northeast": (-1, 1), "northwest": (-1, -1),
    "southeast": (1, 1), "southwest": (1, -1),
}

# Relative direction keywords (resolved contextually)
RELATIVE_KEYWORDS = [
    "the front", "front lines", "front line", "front", "forward",
    "back", "rear", "the rear", "home",
]

DIRECTION_WORDS = set(DIRECTION_VECTORS.keys()) | set(RELATIVE_KEYWORDS)

# SF-RR1 / SFR-D11 (Score Finish Step 9, October 5, 2026 — the final reading's
# one P1, verified at the wire): "Lannes, march home to Franche-Comte" marched
# to Lorraine. `_clean_target_text`'s purpose-clause cut read " to
# franche-comte" as "to <verb>" and left the relative word "home" — one step
# toward the capital — and the grounding note owned the substitution. A
# relative word followed by a connector and a province the map names is an
# adverb of the march: the named province is the destination (CRT-2's rule —
# the name is never replaced). Only a province on the map takes the order:
# "march home to rest the men" still goes home. Flip lever: False restores
# the old reading.
A_NAMED_PLACE_OUTRANKS_HOME = True
_RELATIVE_THEN_PLACE_RE = re.compile(
    r"\b(?:home|back|the\s+rear|rear)\s+(?:to|toward|towards|into)\s+(?P<rest>.+)$",
    re.IGNORECASE)
_RELATIVE_HEAD_RE = re.compile(r"^(?:home|back|the\s+rear|rear)\b", re.IGNORECASE)


def _plain_name(text) -> str:
    """Lower-cased, accents folded ("Franche-Comté" == "franche-comte")."""
    import unicodedata
    folded = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in folded if not unicodedata.combining(ch)).lower().strip()


def province_named_after_relative(text: str, world) -> Optional[str]:
    """The province a relative word's connector names ("home to Franche-Comte"
    -> "Franche-Comte"), when the map has it; else None (SFR-D11)."""
    if not A_NAMED_PLACE_OUTRANKS_HOME or world is None or not text:
        return None
    m = _RELATIVE_THEN_PLACE_RE.search(_strip_conditions(text))
    if not m:
        return None
    rest = _clean_target_text(m.group("rest"))
    if not rest:
        return None
    want = _plain_name(rest)
    for name in (getattr(world, "regions", None) or {}):
        if _plain_name(name) == want:
            return name
    return None

# F2 / deixis fix: figurative, collective, and self-location phrasings that must
# never be title-cased into a phantom region ("our lines" -> "Our Lines",
# "here"/"there" -> "Here"/"There", "the ranks" -> "The Ranks"). These are routed
# to a generic target so the executor resolves sensibly or asks for clarification
# instead of fabricating a Norwegian province the player never named.
NON_REGION_TARGET_WORDS = frozenset({
    "here", "there", "hither", "thither",
    "lines", "line", "position", "positions", "ranks",
    # CQ-37 (Score Mandate Chunk 3 reserve): "hold fast", "hold firm", "hold
    # steady" are the idiom for a bare hold — "fast" was title-cased into a
    # province and refused ("I could not make out a destination").
    "fast", "firm", "steady",
})
NON_REGION_TARGET_PHRASES = (
    "our lines", "the line", "the lines", "our position", "our positions",
    "the ranks", "current position", "present position", "my position",
)

# Aug 30, 2026 review: terrain the 126-province map does not model. These are
# NOT routed generic — CA8-28's negative control is deliberate and stands: the
# player named a PLACE, and quietly holding somewhere else while charging 2 AP
# is the "did something other than what I said" defect, not a kindness. What
# was wrong is the REFUSAL COPY, which complained it "could not make out a
# destination" when the player had given a perfectly clear one the map simply
# has no province for. The executor names the terrain instead.
UNMAPPED_TERRAIN_NOUNS = frozenset({
    "pass", "passes", "ford", "fords", "bridge", "bridges", "defile",
    "heights", "ridge", "crossroads", "gap", "pastures", "moor", "marsh",
    "hill", "hills", "valley", "woods", "forest", "river", "crossing",
})


def unmapped_terrain_noun(target_text: str) -> Optional[str]:
    """The terrain noun in `target_text`, if that is all it names.

    "the mountain pass" -> "pass"; "Swabia" -> None. Lets a refusal say what
    is actually true — the map has no passes — instead of claiming no
    destination was given.
    """
    if not target_text:
        return None
    for word in reversed(str(target_text).lower().replace("-", " ").split()):
        stripped = word.strip(",.!?;:'\"")
        if stripped in UNMAPPED_TERRAIN_NOUNS:
            return stripped
    return None

# CR-0: irregular demonyms for live-nation generic-target classification
# ("pursue the austrians" is a generic order, not a region named
# "The Austrians"). Regular nations derive below (-a → +"n", else +"ian").
# R7 single source: the table now lives in display_names beside the other
# nation-name translations, so the parse side and the prose side ("the
# French fleet") can never drift apart.
from backend.display_names import NATION_DEMONYMS as _NATION_DEMONYM_OVERRIDES


def demonym_to_nation(token: str, world) -> str:
    """PT-H3: the nation a demonym names, or "".

    The inverse of `_nation_demonyms`, built from the same roster and the
    same overrides so the two cannot drift. The parser drops a demonym
    target to None BY DESIGN (the "Austrians" -> Asturias fix); this is
    what lets the executor still honour the nation the player named.
    """
    if not token or world is None:
        return ""
    get_nations = getattr(world, "get_active_nations", None)
    if not callable(get_nations):
        return ""
    try:
        nations = get_nations() or []
    except Exception as exc:
        report(exc, "strategic_parser.demonym_to_nation: get_nations")
        return ""
    tokens = {t for t in re.findall(r"[A-Za-z]+", str(token).lower())}
    for nation in nations:
        base = str(nation).lower()
        demonym = _NATION_DEMONYM_OVERRIDES.get(base)
        if demonym is None:
            demonym = base + "n" if base.endswith("a") else base + "ian"
        if demonym in tokens or (demonym + "s") in tokens:
            return str(nation)
    return ""


def _nation_demonyms(world) -> list:
    """Demonym forms ("austrian", "austrians") for the live nation roster.

    Uses the per-turn-cached get_active_nations() (Golden Rule 8). A missed
    irregular just means that phrasing stays unrecognized — same as before.
    """
    get_nations = getattr(world, "get_active_nations", None)
    if not callable(get_nations):
        return []
    try:
        nations = get_nations() or []
    except Exception as exc:
        report(exc, "strategic_parser._nation_demonyms: get_nations")
        return []
    forms = []
    for nation in nations:
        base = str(nation).lower()
        demonym = _NATION_DEMONYM_OVERRIDES.get(base)
        if demonym is None:
            demonym = base + "n" if base.endswith("a") else base + "ian"
        forms.extend([demonym, demonym + "s"])
    return forms


def resolve_direction(from_region: str, direction: str, world, marshal_name: Optional[str] = None) -> Optional[str]:
    """
    Resolve a cardinal or relative direction to a specific adjacent region.

    Args:
        from_region: Marshal's current location.
        direction: Direction keyword (e.g. "north", "the front", "back").
        world: WorldState for adjacency and enemy lookups.
        marshal_name: Issuing marshal name (for nation-aware "front" resolution).

    Returns:
        Region name, or None if no valid region in that direction.
    """
    if not world:
        return None

    region_obj = world.get_region(from_region)
    if not region_obj:
        return None

    adjacent = region_obj.adjacent_regions
    direction_lower = direction.lower().strip()

    # Handle relative keywords
    if direction_lower in ("the front", "front lines", "front line", "front", "forward"):
        # "The front" = nearest region with enemy presence
        marshal = world.get_marshal(marshal_name) if marshal_name else None
        nation = marshal.nation if marshal else world.player_nation
        # R5: Fog-filtered for player, omniscient for AI (R14 handles AI fog)
        if nation == world.player_nation:
            enemies = world.get_visible_enemies(nation)
        else:
            enemies = world.get_enemies_of_nation(nation)
        enemies = [e for e in enemies if e.strength > 0]
        if enemies:
            nearest_enemy = min(enemies,
                                key=lambda e: world.get_distance(from_region, e.location))
            # Pick adjacent region closest to that enemy
            best = None
            best_dist = 999
            for adj in adjacent:
                d = world.get_distance(adj, nearest_enemy.location)
                if d < best_dist:
                    best_dist = d
                    best = adj
            return best
        return None

    if direction_lower in ("back", "rear", "the rear", "home"):
        # "Back" = toward capital
        # V2-78/item 7: world-scoped nation capital, legacy global as the
        # fallback (world may be None or a mock here)
        from backend.models.region import NATION_CAPITALS
        marshal_obj = world.get_marshal(marshal_name) if marshal_name and world else None
        nation = marshal_obj.nation if marshal_obj else (world.player_nation if world else "France")
        capitals = (getattr(world, "nation_capitals", None) if world else None) or NATION_CAPITALS
        capital = capitals.get(nation, "Paris")
        if from_region == capital:
            return None  # Already at capital
        path = world.find_path(from_region, capital)
        if path and len(path) > 1:
            return path[1]  # Next step toward capital
        return None

    # Cardinal direction resolution
    vector = DIRECTION_VECTORS.get(direction_lower)
    if not vector:
        return None

    # Prefer the grid_position carried on the live region object (world-scoped,
    # so the Europe and legacy maps never collide on a shared name); fall back to
    # the module-level REGION_POSITIONS derived from the legacy REGIONS_DATA.
    from_pos = getattr(region_obj, "grid_position", None) or REGION_POSITIONS.get(from_region)
    if not from_pos:
        return None

    dr, dc = vector
    best_region = None
    best_score = -999

    for adj in adjacent:
        adj_obj = world.get_region(adj)
        adj_pos = (getattr(adj_obj, "grid_position", None) if adj_obj else None) or REGION_POSITIONS.get(adj)
        if not adj_pos:
            continue
        # How well does this adjacent region match the requested direction?
        adj_dr = adj_pos[0] - from_pos[0]  # positive = south
        adj_dc = adj_pos[1] - from_pos[1]  # positive = east
        # Dot product with direction vector — higher = better match
        score = adj_dr * dr + adj_dc * dc
        if score > best_score:
            best_score = score
            best_region = adj

    # Only return if the direction actually makes sense (positive dot product)
    return best_region if best_score > 0 else None


# ════════════════════════════════════════════════════════════════════════════════
# STRATEGIC KEYWORDS
# ════════════════════════════════════════════════════════════════════════════════
# Order matters within each list — longer phrases checked first via "in" matching.

STRATEGIC_KEYWORDS = {
    "MOVE_TO": [
        # Multi-word phrases first (longer = checked first)
        # FA slice 7 review round: the "towards" forms of the two verbs whose
        # "to" form is already in this table must come BEFORE it — measured,
        # "fall back towards Lorraine" marched to the phantom "Wards Lorraine".
        "fall back towards", "fall back toward",
        "withdraw towards", "withdraw toward",
        # "towards" variants BEFORE "toward" (longer match first)
        "make your way to", "advance towards", "march towards", "push towards",
        "campaign towards", "sweep towards", "press towards", "drive towards",
        "head towards", "move towards",
        "advance toward", "march toward", "push toward",
        "campaign toward", "sweep toward", "press toward", "drive toward",
        "head toward", "press on to",
        "march to", "advance to", "proceed to", "head to",
        "make for", "travel to", "withdraw to", "fall back to",
        "campaign to", "push to", "move toward",
        "journey to", "relocate to", "deploy to",
        # FA slice 7 (FA-80): the plain destination forms the mock chain
        # now accepts, so they become standing marches like their siblings.
        # (longest first — the review round measured "push on towards Paris"
        # marching to the phantom "Wards Paris" when "push on to" came first)
        "push on towards", "push on toward", "push on to",
        "pull back towards", "pull back toward", "pull back to",
        "retire towards", "retire toward", "retire to",
        "advance upon", "advance on", "onwards to", "onward to", "forward to",
        # SF-CMD-1 W3 (Oct 3, 2026): the collective march's own verb, and
        # the mock's "head for" (the march had the verb, the table did not).
        "converge on", "converge upon", "converge at", "head for",
        # Bare verbs for cardinal directions ("march north", "fall back north")
        # V2-57: Removed "advance", "push", "head" — mock parser requires directional
        # suffixes ("advance to", "push to", "head to") so bare forms are unreachable
        "march", "fall back", "withdraw",
    ],
    "PURSUE": [
        # Multi-word phrases first
        "follow and destroy", "hunt down", "track down", "run down",
        "give chase", "go after", "drive against",
        "pursue", "chase", "hunt", "intercept", "track",
        "harry", "hound", "shadow",
    ],
    "HOLD": [
        # Multi-word phrases first
        "hold at all costs", "hold your ground", "don't give ground",
        "hold position", "hold the line", "fortify and hold",
        "defend and hold", "secure and hold",
        "stand fast", "stand firm", "maintain position", "anchor at",
        "stand your ground", "stand ground",  # FA slice 7 (FA-80)
        "hold",
        "guard", "protect",
        # NOTE: "dig in" deliberately excluded — maps to tactical fortify, not strategic HOLD (V2-56)
    ],
    "SUPPORT": [
        # Multi-word phrases first
        "come to the aid of", "link up with", "move to reinforce",
        "rally to", "back up", "shore up", "combine with",
        "support", "reinforce", "assist", "aid",
        "bolster", "join",
        # FA slice 7 (FA-D20): object REQUIRED — a friendly marshal must
        # follow, see _OBJECT_MUST_BE_A_MARSHAL in _detect_strategic_type.
        "go help", "help", "cover", "screen", "shield",
        # AO (October 17, 2026): "follow <friend>" — the SUPPORT that stands
        # (`standing_follow`); "follow <enemy>" is converted to the PURSUE
        # below. "follow and destroy" is PURSUE's own phrase and is read
        # first (the table's key order).
        "follow",
    ],
}

# AO: the follow word at the order's head — read on the cleaned text once the
# SUPPORT type and a marshal target are known.
_FOLLOW_LEAD_RE = re.compile(r"\bfollow\b", re.IGNORECASE)

# These keywords overlap with existing tactical actions in llm_client.py.
# Strategic detection runs AFTER the mock parser, inspecting raw_command text
# to decide if the parsed tactical action should be upgraded to strategic.
#
# "hold" → always upgraded to strategic HOLD (2 AP). Players wanting 1 AP tactical
#   defend should use "defend" instead (V2-58 documentation fix).
# "support" → tactical reinforce. BUT "support Ney" → strategic SUPPORT.
# The condition/target analysis disambiguates.


def detect_strategic_command(
    command_text: str,
    marshal_name: Optional[str],
    world,
    condition_override: Optional[Dict] = None,
) -> Optional[Dict]:
    """
    Detect if a command is strategic and parse its details.

    Args:
        command_text: Raw command text from the player.
        marshal_name: Name of the issuing marshal (from parser), or None.
        world: WorldState instance for marshal/region lookups.
        condition_override: CR-7-5 — the clause guard's HAND-OFF, already
            validated against the friendly roster; applied in place of the
            sentence's own `until` read (the handed-off span has been
            blanked out of ``command_text`` by the caller).

    Returns:
        None if this is a tactical command.
        Dict with strategic details if strategic:
        {
            "is_strategic": True,
            "strategic_type": "MOVE_TO" | "PURSUE" | "HOLD" | "SUPPORT",
            "target": str,
            "target_type": "region" | "marshal" | "generic",
            "target_snapshot_location": Optional[str],
            "condition": Optional[Dict],  # StrategicCondition format
            "attack_on_arrival": bool,
        }
    """
    command_lower = command_text.lower()

    # Strip marshal name prefix (e.g. "Grouchy, march to Belgium" → "march to Belgium")
    # so keyword matching works on the order part
    cleaned = _strip_marshal_prefix(command_lower, marshal_name)
    _ptrace.note("strategic", "strip_marshal_prefix", command_lower, cleaned)

    # Step 1: Detect strategic type
    friendly_forms = _friendly_forms(marshal_name, world)
    strategic_type = _detect_strategic_type(cleaned, friendly_forms)
    if strategic_type is None:
        return None
    _ptrace.decide("strategic", "type", strategic_type)

    # Step 2: Extract target text from command
    target_text = _extract_target_text(cleaned, strategic_type, friendly_forms)
    _ptrace.decide("strategic", "target_text", target_text)
    # SF-RR1 / SFR-D11: "home to <province>" names the province — read
    # whenever the target begins with a relative word ("home" after the
    # purpose cut, "home toward franche-comte" when no cut fired).
    if (target_text and world is not None
            and _RELATIVE_HEAD_RE.match(target_text.strip())):
        _named = province_named_after_relative(cleaned, world)
        if _named:
            _ptrace.note("strategic", "province_named_after_relative", target_text, _named)
            target_text = _named
    if not target_text:
        # No target found — could be "hold" (use current location) or generic
        if strategic_type == "HOLD" and marshal_name and world:
            marshal = world.get_marshal(marshal_name)
            if marshal:
                # CR-7-4: the SAME grammar read as the targeted arm below —
                # this branch used to call the legacy unvalidated read, so
                # "hold until Davout arrives" issued to Davout, and "unless
                # attacked, hold position", were read without the referent
                # check and without the unread-clause note.
                _c, _r, _n = _read_condition(cleaned, marshal.location,
                                             marshal_name, world, condition_override)
                return {
                    "is_strategic": True,
                    "strategic_type": "HOLD",
                    "target": marshal.location,
                    "target_type": "region",
                    # CRT-2 (SR-3b): the GAME placed this province — no name
                    # was read, so no reading is disclosed (the executor's
                    # default-hold rule reads no name).
                    "target_placed_by_the_game": True,
                    "target_snapshot_location": None,
                    "condition": _c,
                    "attack_on_arrival": False,
                    "arrival_target": None,
                    "condition_refusal": _r,
                    "condition_notes": _n,
                }
        # Generic target (no specific target identified)
        _c, _r, _n = _read_condition(cleaned, "generic", marshal_name, world,
                                     condition_override)
        return {
            "is_strategic": True,
            "strategic_type": strategic_type,
            "target": "generic",
            "target_type": "generic",
            "target_snapshot_location": None,
            "condition": _c,
            "attack_on_arrival": False,
            "arrival_target": None,
            "condition_refusal": _r,
            "condition_notes": _n,
        }

    # Step 3: Classify target (region, friendly marshal, enemy marshal, generic)
    target_info = _classify_target(target_text, marshal_name, world)

    # Step 4: Auto-convert enemy marshal MOVE_TO → PURSUE
    if strategic_type == "MOVE_TO" and target_info["convert_to_pursue"]:
        strategic_type = "PURSUE"
        # ASCII only — a non-cp1252 char here crashed the whole parse on
        # Windows consoles (caught by the safety net as "Parser error:
        # 'charmap' codec...", killing 'march to <enemy>' commands)
        print("[PARSER] Converted MOVE_TO -> PURSUE (enemy marshal target)")
    # FA slice 7 (FA-D20): "protect Davout" / "guard Davout" name a MAN of
    # our own army — SUPPORT, not a HOLD "at" him. A province, an enemy or
    # a bare "guard" keep HOLD.
    # AO (October 17, 2026): "follow <friend>" is a SUPPORT that STANDS — it
    # marches where he marches and does not lapse when he is secure.
    # "follow <enemy>" is the chase (PURSUE), as "march to <enemy>" is.
    standing_follow = False
    if strategic_type == "SUPPORT" and _FOLLOW_LEAD_RE.search(cleaned):
        if target_info.get("convert_to_pursue"):
            strategic_type = "PURSUE"
            print("[PARSER] Converted SUPPORT -> PURSUE (follow an enemy marshal)")
        elif target_info.get("target_type") == "marshal":
            standing_follow = True
    if (strategic_type == "HOLD" and target_info.get("target_type") == "marshal" and not target_info.get("convert_to_pursue") and _GUARD_VERB_RE.search(cleaned)):
        strategic_type = "SUPPORT"

    # Step 5: Parse conditions — CR-7-4: ONE grammar (condition_grammar) reads
    # them, validates every referent against the board, floors the turn forms
    # and names what it could not read. A refusal here is answered at 0 AP by
    # the parser (`condition_refusal`), never minted into an order.
    condition, condition_refusal, condition_notes = _read_condition(
        cleaned, target_info["target"], marshal_name, world, condition_override)

    # Step 6: Check attack_on_arrival hints
    # CC-X6: stamped only on the order types whose executor READS it — a
    # HOLD / SUPPORT carried `attack_on_arrival` (and its object) and fought
    # nothing ("support Davout until relieved then attack Mack").
    attack_on_arrival = (strategic_type in ARRIVAL_CARRYING_TYPES
                         and _detect_attack_on_arrival(cleaned))
    # CR-7-6: the arrival order carries its OBJECT. "march to Swabia then
    # attack Archduke Charles" names a man; before this the bool alone
    # survived and every contact seam fought `enemies[0]`.
    arrival_target = (_extract_arrival_target(cleaned, marshal_name, world)
                      if attack_on_arrival else None)
    # SF-V4 §6.3 item 4 (Oct 3, 2026): "march to Swabia then attack Zorglub"
    # — a proper name the map does not know arms NO attack on arrival (it
    # would have fought `enemies[0]`, CR-7-6's fallback), and the echo names
    # the dropped word. A description ("then attack the retreating column")
    # keeps its armed arrival.
    dropped_arrival_note = None
    if attack_on_arrival and arrival_target is None and world is not None:
        _obj = _ARRIVAL_OBJECT_RE.search(cleaned)
        if _obj:
            from backend.commands.proper_name import arrival_object_note
            _dropped = arrival_object_note(_obj.group("obj") or "", world, marshal_name)
            if _dropped:
                attack_on_arrival = False
                condition_notes = list(condition_notes or []) + [_dropped]
                dropped_arrival_note = _dropped

    result = {
        "is_strategic": True,
        "strategic_type": strategic_type,
        "target": target_info["target"],
        "target_type": target_info["target_type"],
        "target_snapshot_location": target_info["target_snapshot_location"],
        "condition": condition,
        "attack_on_arrival": attack_on_arrival,
        "arrival_target": arrival_target,
        # CC-4 / D7: what the march does on arrival (MOVE_TO only).
        "arrival_verb": (_detect_arrival_verb(cleaned)
                         if strategic_type == "MOVE_TO" and not attack_on_arrival
                         else None),
        "condition_refusal": condition_refusal,
        "condition_notes": condition_notes,
        "dropped_arrival_note": dropped_arrival_note,
        "standing_follow": standing_follow,
    }

    # Phase 5.2-C: Add interpretation for generic targets (Grouchy clarification)
    result = _add_interpretation(result, marshal_name, world)

    return result


# ════════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ════════════════════════════════════════════════════════════════════════════════

def _read_condition(cleaned: str, target: str, marshal_name: Optional[str],
                    world, condition_override: Optional[Dict]):
    """CR-7-4: ONE read for every branch of `detect_strategic_command`.

    Returns ``(condition, refusal, notes)`` — the StrategicCondition-shaped
    dict (or None), the grammar's refusal (or None), and the plain-text
    fragments the confirmation echoes ("'for three turns' read as for 3
    turns"; "'unless attacked' is not a clause I can hold — the order
    stands without it"). With a CR-7-5 hand-off the condition is the guard's
    and the note says the hold begins NOW.
    """
    from backend.ai.condition_grammar import parse_condition as _grammar_read
    notes: list = []
    if condition_override is not None:
        who = condition_override.get("until_marshal_arrives")
        # The guard validated the name against the FRIENDLY roster; the
        # board-level checks the grammar applies to an `until` (not himself,
        # not a prisoner) are applied here too, so a hand-off can never mint
        # what an `until` would refuse.
        if world is not None:
            from backend.ai.condition_grammar import _resolve_marshal
            found = _resolve_marshal(str(who or ""), world)
            if found is None:
                return None, {"kind": "unknown_referent", "name": str(who)}, []
            if marshal_name and found.name == marshal_name:
                return None, {"kind": "self_referent", "name": found.name}, []
            if getattr(found, "captured_by", "") or getattr(found, "strength", 1) <= 0:
                return None, {"kind": "fallen_referent", "name": found.name}, []
            who = found.name
        notes.append(
            f"'{condition_override.get('_clause') or 'the clause'}' read as until "
            f"{who} arrives — {marshal_name or 'the marshal'} holds NOW, and stands "
            f"down when he arrives")
        condition = {k: v for k, v in condition_override.items()
                     if not str(k).startswith("_")}
        return condition, None, notes
    read = _grammar_read(cleaned, target, world=world, issuing_marshal=marshal_name)
    notes.extend(read.notes)
    for clause in read.unread:
        notes.append(f"'{clause}' is not a clause I can hold — the order stands "
                     f"without it")
    return read.condition, read.refusal, notes


def _strip_marshal_prefix(command_lower: str, marshal_name: Optional[str]) -> str:
    """Remove 'Grouchy,' or 'Marshal Grouchy,' prefix for cleaner matching."""
    if not marshal_name:
        return command_lower
    name_lower = marshal_name.lower()
    # "grouchy, march to belgium" → "march to belgium"
    cleaned = re.sub(rf'^(?:{HONORIFIC})?{re.escape(name_lower)}[,\s]+', '', command_lower).strip()
    return cleaned


_OBJECT_MUST_BE_A_MARSHAL = frozenset({"help", "go help", "cover", "screen", "shield"})
_GUARD_VERB_RE = re.compile(r'(?:^|[\s,;!])(?:guard|protect|cover|screen|shield)\s+')


def _friendly_forms(marshal_name, world):
    """Match forms of every OTHER marshal of the ordering marshal's nation
    (both registers, ONE source: llm_client's name_match_patterns)."""
    if world is None:
        return ()
    try:
        from backend.ai.llm_client import name_match_patterns
        me = world.get_marshal(marshal_name) if marshal_name else None
        nation = me.nation if me else getattr(world, "player_nation", None)
        forms = []
        for m in (getattr(world, "marshals", {}) or {}).values():
            if m.nation != nation or (me is not None and m.name == me.name):
                continue
            forms.extend(name_match_patterns(m.name))
        return tuple(sorted(set(forms), key=len, reverse=True))
    except Exception as exc:
        report(exc, "strategic_parser._friendly_forms: import backend.ai.llm_client")
        return ()


def _detect_strategic_type(command_lower: str, friendly_forms=()) -> Optional[str]:
    """Detect which strategic command type, if any.

    Uses word-boundary-aware matching to prevent substring false positives
    (e.g. "attack" should NOT match "track" → PURSUE).
    """
    import re
    for cmd_type, keywords in STRATEGIC_KEYWORDS.items():
        for keyword in keywords:
            # Use word boundary regex to avoid substring matches
            pattern = r'(?:^|[\s,;!])' + re.escape(keyword) + r'(?:[\s,;!.]|$)'
            if re.search(pattern, command_lower):
                if keyword in _OBJECT_MUST_BE_A_MARSHAL:
                    if not friendly_forms:
                        continue
                    alternation = "|".join(re.escape(f) for f in friendly_forms)
                    if not re.search(
                            r'(?:^|[\s,;!])' + re.escape(keyword)
                            + r'\s+(?:' + HONORIFIC + r')?(?:' + alternation + r')\b',
                            command_lower):
                        continue
                return cmd_type
    return None


def _friendly_head(after: str, friendly_forms) -> Optional[str]:
    """FA slice 7 review round (R1-6 / R1-15 / R3-7): when the words after a
    SUPPORT or HOLD keyword BEGIN with a friendly marshal, the marshal is the
    object and the tail is dropped — "help Davout attack Mack" refused with
    "Cannot find marshal 'Davout Attack Mack'", "join Davout at Lorraine"
    likewise, and "protect Ney's flank" stood a 2-AP HOLD on the phantom
    province "Ney'S Flank"."""
    if not after or not friendly_forms:
        return None
    text = after.strip()
    # CRT-11 / RS-6 (Oct 3, 2026): "in support of Ney" left "of ney" after
    # the keyword and the order refused "Cannot find marshal 'Of Ney'". The
    # pre-parse rewrite restates the anchored forms; this is the reader's own
    # half, for a phrasing that reaches it unrewritten.
    import backend.ai.second_name as _sn
    if _sn.THE_SUPPORT_ROLE_IS_HEARD:
        text = re.sub(r"^of\s+", "", text, flags=re.IGNORECASE)
    text = re.sub("^" + HONORIFIC, "", text, flags=re.IGNORECASE)
    for form in friendly_forms:
        if re.match(r"(?i)" + re.escape(form) + r"(?:['’]s)?(?:\b|$)", text):
            return form
    return None


# ───────────────────────────────────────────────────────────────────────────
# SF-CMD-2's head (Score Finish Step 7, October 4, 2026) — CX5-L5-F7: A
# POSITION IS NOT A PLACE. `Ney, protect the rear` took a 2-action standing
# HOLD and MARCHED to Lorraine ("our maps read Lorraine as the province nearest
# your order" — the executor's region matcher read "Rear"); `Ney, guard the
# rear` the same; `Lannes, guard the retreat` was refused "Region 'Retreat'
# not found. Did you mean 'Crete'?"; `Davout, protect our flank` "could not
# make out a destination" (measured at `POST /command` on a fresh 1805 boot).
# The army's own positions — its rear, its flank(s), its retreat, its line,
# its front, its wing — are where the marshal stands: the HOLD is read with
# no target, which is the in-place hold. "cover the retreat" stays the
# SUPPORT family's (a man must follow it); "protect Ney's flank" stays a
# SUPPORT of Ney (`_friendly_head` reads first). Lever down: the noun is a
# target, as before.
# ───────────────────────────────────────────────────────────────────────────
A_POSITION_IS_NOT_A_PLACE = True
_POSITION_NOUN_RE = re.compile(
    r"^(?:(?:our|my|his|your|the|this|that)\s+)?"
    r"(?:(?:left|right|northern|southern|eastern|western)\s+)?"
    r"(?:rear(?:\s*guard)?|flanks?|retreat|lines?|positions?|ground|front|"
    r"cent(?:re|er)|wings?)"
    r"(?:\s+of\s+(?:the|our)\s+army)?\s*[.!]*$",
    re.IGNORECASE)


_POSSESSIVE_OBJECT_THEN_DEST_RE = re.compile(
    r"^(?:your|his|her|the|our|my|their)\s+(?:whole\s+|entire\s+)?"
    r"(?:corps|men|army|troops|division|divisions|column|command|horse|cavalry|infantry|guard|guns|brigade|regiments?)"
    r"\s+(?:up\s+|over\s+|back\s+|on\s+|off\s+|down\s+)?(?:to|into|toward|towards|for|on)\s+(?P<dest>.+)$",
    re.IGNORECASE)


def _extract_target_text(command_lower: str, strategic_type: str,
                         friendly_forms=()) -> Optional[str]:
    """
    Extract the target portion from the command text.

    Examples:
        "march to Belgium until relieved" → "belgium"
        "pursue Wellington to destruction" → "wellington"
        "hold Belgium for 3 turns" → "belgium"
        "support Ney until battle won" → "ney"
    """
    # Strip condition suffixes first so they don't pollute target
    cleaned = _strip_conditions(command_lower)

    # For MOVE_TO keywords: target is after the keyword
    if strategic_type == "MOVE_TO":
        for keyword in STRATEGIC_KEYWORDS["MOVE_TO"]:
            if keyword in cleaned:
                after = cleaned.split(keyword, 1)[1].strip()
                # DD0-15 (S4 part 3, October 10, 2026): "march his corps to
                # Franconia" stored a march to the province "His Corps" —
                # the possessive object is the men, the destination follows
                # its preposition.
                _obj = _POSSESSIVE_OBJECT_THEN_DEST_RE.match(after)
                if _obj:
                    after = _obj.group("dest").strip()
                return _clean_target_text(after) if after else None

    # For PURSUE: target is after the keyword
    if strategic_type == "PURSUE":
        for keyword in STRATEGIC_KEYWORDS["PURSUE"]:
            if keyword in cleaned:
                after = cleaned.split(keyword, 1)[1].strip()
                return _possessive_quarry(_clean_target_text(after)) if after else None

    # For HOLD: target is after the keyword (or current location if absent)
    if strategic_type == "HOLD":
        for keyword in STRATEGIC_KEYWORDS["HOLD"]:
            if keyword in cleaned:
                after = cleaned.split(keyword, 1)[1].strip()
                head = _friendly_head(after, friendly_forms)
                if head:
                    return head
                target = _clean_target_text(after) if after else None
                # CX5-L5-F7 (Step 7): "protect the rear", "guard the retreat",
                # "hold our flank" name a POSITION of the army, never a
                # province — the order is to hold where he stands.
                if (A_POSITION_IS_NOT_A_PLACE and target
                        and _POSITION_NOUN_RE.match(target)):
                    return None
                return target

    # For SUPPORT: target is after the keyword
    if strategic_type == "SUPPORT":
        # DD0-3 (October 10, 2026): "ride to Lannes' aid" / "go to Davout's
        # side" — the possessive names the man; the keyword after it has no
        # object of its own.
        _poss = re.search(
            r"\b(?P<name>[a-z][\w-]*)['’]s?\s+(?:aid|side|help|relief|assistance|support|rescue|defen[cs]e)\b",
            cleaned)
        if _poss:
            head = _friendly_head(_poss.group("name"), friendly_forms)
            return head or _poss.group("name")
        for keyword in STRATEGIC_KEYWORDS["SUPPORT"]:
            if keyword in cleaned:
                after = cleaned.split(keyword, 1)[1].strip()
                head = _friendly_head(after, friendly_forms)
                if head:
                    return head
                return _clean_target_text(after) if after else None

    return None


# CX5-L5-N4 (Score Finish Step 7 slice 5a): "Lannes, pursue Mack's retreat"
# answered "Cannot find 'Mack'S Retreat' to pursue." — the chain read Mack and
# the strategic PURSUE layer took the possessive phrase whole. A pursuit's
# quarry is the MAN whose retreat, column or army is named. Flip lever: False.
A_PURSUIT_NAMES_THE_MAN = True
_POSSESSIVE_QUARRY_RE = re.compile(
    r"^(?P<name>[a-z][\w .'-]*?)['’]s\s+(?:retreat(?:ing\s+\w+)?|withdrawal|flight"
    r"|columns?|army|armies|corps|men|troops|forces?|rear(?:\s*guard)?|baggage"
    r"|train)$", re.IGNORECASE)


def _possessive_quarry(target: Optional[str]) -> Optional[str]:
    if not A_PURSUIT_NAMES_THE_MAN or not target:
        return target
    m = _POSSESSIVE_QUARRY_RE.match(target.strip())
    return m.group("name").strip() if m else target


def _strip_conditions(text: str) -> str:
    """Remove condition phrases from text so they don't get parsed as targets.

    CR-7-4: the strip and the read are ONE list (`condition_grammar`). The
    two used to hold different vocabularies — `until` but not `till`, digits
    but not word-numbers — so "hold Lorraine till Ney arrives" held the
    phantom province "Lorraine Till Ney Arrives". CR-7-1's arrival-tail cut
    (`and then` consumed whole, `;` a boundary) lives there too, and CR-7-3
    adds the bare comma.
    """
    from backend.ai.condition_grammar import strip_condition_text
    return strip_condition_text(text)


def _clean_target_text(text: str) -> Optional[str]:
    """Clean extracted target text — remove articles, directional lead-ins, trim."""
    text = text.strip()
    # Remove leading articles
    text = re.sub(r'^(the|a|an)\s+', '', text)
    # FA slice 7: "protect Marshal Davout" names Davout, not "marshal davout".
    text = re.sub('^' + HONORIFIC, '', text, flags=re.IGNORECASE)
    # Strip a leading directional lead-in so the region resolves:
    # "north to Tyrol" → "Tyrol", "south toward Vienna" → "Vienna". A BARE
    # direction ("north") has no connector+region after it and is preserved
    # for resolve_direction(). Region names that merely BEGIN with a cardinal
    # word ("East Prussia", "Northumbria") are untouched — the strip requires
    # a following connector (to/toward/into/for/on).
    text = re.sub(
        r'^(?:' + '|'.join(re.escape(d) for d in DIRECTION_VECTORS) + r')\s+'
        r'(?:to|toward|towards|into|for|on|onto)\s+',
        '', text, flags=re.IGNORECASE)
    # PF-1: strip a BARE leading preposition ("march on Tyrol" → "Tyrol",
    # "at Vienna" → "Vienna"). The directional strip above only fires on a
    # DIRECTION word FOLLOWED BY a connector; a lone connector ("on"/"at") got
    # through and left a phantom target ("On Tyrol") that no region matched.
    # The trailing \s+ requires a following word, so a single-token name that
    # merely BEGINS with these letters ("Toulon", "Forez") is untouched, and a
    # cardinal region ("East Prussia") is not in this preposition set.
    text = re.sub(r'^(?:on|onto|to|at|toward|towards|into|for)\s+', '',
                  text, flags=re.IGNORECASE)
    # CRT-11 / RS-8 (Oct 3, 2026): "Ney, march against Mack" stored a march
    # to the phantom province "Against Mack" — "against" is "on" said with
    # intent, and the man after it is the order's object.
    import backend.ai.attack_vocabulary as _av
    if _av.THE_DESTROY_CLAUSE_IS_HEARD:
        text = re.sub(r'^against\s+', '', text, flags=re.IGNORECASE)
    # Take first word or two (target name)
    # "belgium and attack" → "belgium"
    text = re.sub(r'\s+(and|then|or)\s+.*$', '', text)
    # CR-7-1: a region name never ENDS in a conjunction. When an upstream
    # cut lands between "and" and "then" ("vienna and then attack" cut at
    # the `then`), the dangling word must not ride into the target.
    text = re.sub(r'\s+(?:and|then|or)\s*$', '', text, flags=re.IGNORECASE)
    # PARSE-NEG: a target never spans a sentence boundary. "Ney, hold your
    # position, do not attack" produced the HOLD target "your position, do not
    # attack" and "Ney, hold. Do not attack." produced ". Do Not Attack." —
    # both title-cased into the Strategic Ledger as the province being held.
    # Region names contain no commas or terminal punctuation, so cutting here
    # can only ever discard prose.
    text = re.split(r'[,;.!?]', text, maxsplit=1)[0].strip()
    # …nor a subordinate clause. Same shape as the purpose-clause cut below,
    # for the temporal/conditional connectors: "march to Milan after Davout
    # arrives" must not hold "Milan After Davout Arrives".
    text = re.sub(
        r'\s+(?:after|once|when|while|before|unless|if|because|since)\s+\w+.*$',
        '', text, flags=re.IGNORECASE)
    # F3 fix: cut a trailing prepositional/qualifier clause so a support/move
    # target resolves to the marshal or region name rather than the whole phrase:
    # "Soult with fresh troops" → "Soult", "Davout using the cavalry" → "Davout".
    text = re.sub(r'\s+(with|using)\s+.*$', '', text, flags=re.IGNORECASE)
    # Creative audit July 19 2026: cut a trailing PURPOSE clause. "Murat, march
    # to Milan to reinforce Massena" kept the whole tail as the destination and
    # title-cased it into the phantom region "Milan To Reinforce Massena" —
    # which then rendered as the order's target in the Strategic Ledger. The
    # infinitive must be followed by a word so a region whose name merely ends
    # in "to" is untouched, and the leading-preposition strip above has already
    # consumed the "to" of "march to Milan" before this runs.
    text = re.sub(
        r'\s+(?:in\s+order\s+to|so\s+as\s+to|so\s+that|to)\s+\w+.*$',
        '', text, flags=re.IGNORECASE)
    # Row FUN, S16 (December 16, 2026): a word of haste is not part of the
    # name. "murat should head for Bern quickly" stored — and printed — a
    # march "to Bern Quickly", "… in haste" one "to Bern In Haste", "… asap"
    # one "to Bern Asap". No province or commander's name ends in one of
    # these (a word must stand before it: a bare "fast" after "hold" is
    # untouched). Before the particle cut below, which would take the "away"
    # of "right away" and leave "Bern Right".
    for _ in range(2):
        text = _HASTE_TAIL_RE.sub('', text)
    # SF-CMD-1 W7 / CRT-2 (Oct 3, 2026): a phrasal verb's PARTICLE is not
    # part of the name. "hunt Mack down" / "run him off" / "drive them back"
    # read 'Mack Down' as the quarry and refused him. No province or
    # commander on the board ends in one of these words.
    text = re.sub(r'\s+(?:down|out|off|away|up|back)\s*$', '', text, flags=re.IGNORECASE)
    return text.strip() if text.strip() else None


_HASTE_TAIL_RE = re.compile(
    r'(?<=\S)\s+(?:quickly|swiftly|speedily|rapidly|urgently|hastily|promptly|instantly'
    r'|immediately|asap|pronto|fast|now|today|tonight|at\s+once|right\s+(?:away|now)'
    r'|this\s+(?:turn|instant)|in\s+(?:all\s+)?haste'
    r'|with\s+(?:all\s+)?(?:possible\s+)?(?:haste|speed)|post-?haste|double[\s-]quick'
    r'|(?:on|at)\s+the\s+double|without\s+delay|forthwith'
    r'|as\s+(?:soon|fast|quick(?:ly)?)\s+as\s+(?:possible|you\s+can|he\s+can|they\s+can))\s*$',
    re.IGNORECASE)


def _known_place_of(world, issuing, marshal) -> Optional[str]:
    """UI6-X21 (Session UI-6, November 13, 2026): the snapshot a NON-war
    commander target is stored with — where the ISSUER may place him. Our
    own corps (and any target of an AI issuer, who reads its own board) live;
    a FOREIGN commander, for the player, by THE one sighting rule
    (`intel_surfaces.last_seen`: in sight, where he stands; out of sight, his
    newest sighting) — None when no report places him. The parse used to
    store an UNSEEN neutral's LIVE province (`Hohenlohe` → Silesia) on the
    order it rode; nothing printed it yet, and now nothing can."""
    player = getattr(world, "player_nation", None)
    issuer_nation = getattr(issuing, "nation", None) if issuing is not None else player
    if (getattr(marshal, "nation", None) == issuer_nation
            or issuer_nation != player):
        return marshal.location
    try:
        from backend.game_logic.intel_surfaces import last_seen
        seen = last_seen(world, player, marshal.name)
    except Exception as exc:
        from backend.errors import report
        report(exc, "strategic_parser._known_place_of: intel_surfaces.last_seen")
        return None
    return str(seen["location"]) if seen and seen.get("location") else None


def _classify_target(
    target_text: str,
    issuing_marshal: Optional[str],
    world,
) -> Dict:
    """
    Classify target as region, friendly marshal, enemy marshal, or generic.

    Returns:
        {
            "target": str (canonical name),
            "target_type": "region" | "marshal" | "generic",
            "target_snapshot_location": Optional[str],
            "convert_to_pursue": bool,
        }
    """
    if not world:
        return {
            "target": target_text,
            "target_type": "region",
            "target_snapshot_location": None,
            "convert_to_pursue": False,
        }

    # Check if target is a region (case-insensitive lookup)
    for region_name in world.regions:
        if region_name.lower() == target_text.lower():
            return {
                "target": region_name,
                "target_type": "region",
                "target_snapshot_location": None,
                "convert_to_pursue": False,
            }

    # Check if target is a marshal (case-insensitive lookup)
    from backend.display_names import humanize_entity_name as _shown
    _typed = target_text.lower()
    for marshal_name, marshal in world.marshals.items():
        # UI6-X34: the printed form too ("Bernardim Freire") — only the roster
        # key matched, so the spaced name was a PROVINCE the readback priced.
        if marshal_name.lower() == _typed or _shown(marshal_name).lower() == _typed:
            issuing = world.get_marshal(issuing_marshal) if issuing_marshal else None
            is_enemy = False
            if issuing:
                is_enemy = marshal.nation != issuing.nation and world.is_at_war(issuing.nation, marshal.nation)
            elif marshal.nation != world.player_nation:
                # No issuing marshal known — assume player perspective
                is_enemy = True

            if is_enemy:
                return {
                    "target": marshal_name,
                    "target_type": "marshal",
                    "target_snapshot_location": None,  # PURSUE tracks dynamically
                    "convert_to_pursue": True,
                }
            else:
                return {
                    "target": marshal_name,
                    "target_type": "marshal",
                    "target_snapshot_location": _known_place_of(world, issuing, marshal),
                    "convert_to_pursue": False,
                }

    # Check for cardinal/relative direction keywords
    target_lower = target_text.lower().strip()
    if target_lower in DIRECTION_VECTORS or target_lower in RELATIVE_KEYWORDS:
        issuing = world.get_marshal(issuing_marshal) if issuing_marshal and world else None
        from_region = issuing.location if issuing else None
        if from_region and world:
            resolved = resolve_direction(from_region, target_lower, world, issuing_marshal)
            if resolved:
                print(f"[PARSER] Direction '{target_lower}' from {from_region} -> {resolved}")
                return {
                    "target": resolved,
                    "target_type": "region",
                    "target_snapshot_location": None,
                    "convert_to_pursue": False,
                }
        # Direction couldn't resolve — fall through to generic
        return {
            "target": target_text,
            "target_type": "generic",
            "target_snapshot_location": None,
            "convert_to_pursue": False,
        }

    # Check for generic indicators
    generic_indicators = [
        "the enemy", "enemy", "enemies", "them", "the prussians",
        "the british", "hostile forces", "prussians", "british",
        "whoever needs it", "whoever needs it most", "left flank",
        "right flank", "the flank",
        # CR-1: "hound the retreating forces" title-cased into a phantom
        # region "Retreating Forces" — retreating-enemy phrasings are
        # generic pursuit targets
        "retreating",
        # Bare forms (after _clean_target_text strips "the")
        "marshal", "general", "commander", "someone", "somebody",
        "anyone", "whoever", "nearest", "closest",
    ]
    target_lower_full = target_text.lower()
    # IGR-A3: a BARE NATION NAME is a named court, not a generic army. This
    # only matters for the handful of tags that are their own demonym
    # ("Ottoman", "PapalStates" → "papal"), where the loop below would
    # otherwise classify "march to Ottoman" as generic and send the marshal at
    # whatever enemy happens to be nearest — an Austrian, in the boot world.
    # Plural/adjectival forms ("the Ottomans", "papal troops") do NOT match
    # here and stay generic, which is the pre-existing behaviour the CR-0 pins
    # protect.
    if resolve_typed_nation(target_text, world):
        return {
            "target": target_text,
            "target_type": "region",
            "target_snapshot_location": None,
            "convert_to_pursue": False,
        }
    # CR-0: live-nation demonyms ("austrians", "russians") classify as
    # generic too — previously only the two legacy literals above did.
    # WORD-boundary matched, never substring: "saxon" must not fire inside
    # the place name "Saxony" ("march to Saxony" is not a generic order).
    for demonym in _nation_demonyms(world):
        if re.search(r'\b' + re.escape(demonym) + r'\b', target_lower_full):
            return {
                "target": target_text,
                "target_type": "generic",
                "target_snapshot_location": None,
                "convert_to_pursue": False,
            }
    if any(ind in target_text.lower() for ind in generic_indicators):
        return {
            "target": target_text,
            "target_type": "generic",
            "target_snapshot_location": None,
            "convert_to_pursue": False,
        }

    # F2 / deixis fix: don't title-case figurative / self-location phrasings into
    # a phantom region — classify them generic so the executor asks or resolves.
    if target_lower in NON_REGION_TARGET_WORDS or any(
            phrase in target_lower for phrase in NON_REGION_TARGET_PHRASES):
        return {
            "target": target_text,
            "target_type": "generic",
            "target_snapshot_location": None,
            "convert_to_pursue": False,
        }

    # Unknown — treat as region (might fail at execution, that's ok)
    # Capitalize first letter for region-like names
    canonical = target_text.strip().title()
    return {
        "target": canonical,
        "target_type": "region",
        "target_snapshot_location": None,
        "convert_to_pursue": False,
    }


def _parse_condition(command_lower: str, target: str, world=None,
                     issuing_marshal: Optional[str] = None) -> Optional[Dict]:
    """
    Parse condition from command text.

    Returns:
        Dict matching StrategicCondition.to_dict() format, or None.

    CR-7-4: a thin face on `condition_grammar.parse_condition` — the legacy
    two-argument read (no world) is byte-for-byte what it was; with a world
    the referents are validated and a refused read returns None here (the
    refusal itself is read by `detect_strategic_command`).
    """
    from backend.ai.condition_grammar import parse_condition as _grammar_read
    return _grammar_read(command_lower, target, world=world,
                         issuing_marshal=issuing_marshal).condition


# CR-7-1: the arrival hint is read at a clause BOUNDARY — `then`, `and then`,
# `and`, or a semicolon — followed by one of the three tail verbs the split
# gate (`parser._ATTACK_ON_ARRIVAL_TAIL_RE`) exempts. The old substring list
# knew no `;`, so `march to Swabia; attack Mack` fused as a plain MOVE_TO with
# the attack silently gone — the semicolon downgraded the engine's one
# supported two-step order to a march. `\b` keeps "Holland and attack" from
# reading its own last syllable as the conjunction. CR-7-3 (CQ-10): the bare
# comma is the fifth boundary — `march to Swabia, attack Mack` had fused as
# a plain MOVE_TO with the attack silently gone, one token over from the `;`.
# CRT-11 / RS-8 (Oct 3, 2026): every battle and capture verb (the ONE
# vocabulary in `attack_vocabulary`) — "and destroy Mack" was a plain march.
_ATTACK_ON_ARRIVAL_HINT_RE = levered_arrival_pattern(
    r'(?:\b(?:and\s+)?then\b|\band\b|;|,)\s*(?:{verbs})\b')
_ARRIVAL_OBJECT_RE = LeveredPattern(
    r'(?:\b(?:and\s+)?then\b|\band\b|;|,)\s*(?:'
    + arrival_tail_alternation(True) + r')\s+'
    r'(?:the\s+)?(?:' + HONORIFIC + r')?(?P<obj>[a-z][a-z\'’ -]*?)\s*[.!]?\s*$',
    r'(?:\b(?:and\s+)?then\b|\band\b|;|,)\s*(?:'
    + arrival_tail_alternation(False) + r')\s+'
    r'(?:the\s+)?(?:' + HONORIFIC + r')?(?P<obj>[a-z][a-z\'’ -]*?)\s*[.!]?\s*$')


def _detect_attack_on_arrival(command_lower: str) -> bool:
    """Detect if the player wants to attack on arrival."""
    return bool(_ATTACK_ON_ARRIVAL_HINT_RE.search(command_lower))


def _extract_arrival_target(command_lower: str, marshal_name: Optional[str],
                            world) -> Optional[str]:
    """CR-7-6 — the man the arrival tail names, as a canonical marshal on
    the board who is NOT of the issuer's nation; None for a bare tail
    ("then attack"), a generic one ("then attack the Austrians") or a name
    the board does not carry. The seams that pick a contact enemy prefer
    this man when he stands among them (`strategic.pick_contact_enemy`)."""
    if world is None:
        return None
    m = _ARRIVAL_OBJECT_RE.search(command_lower)
    if not m:
        return None
    obj = (m.group("obj") or "").strip().lower()
    if not obj:
        return None
    try:
        from backend.ai.condition_grammar import _resolve_marshal, _issuer_nation
        from backend.commands.proper_name import object_words
    except Exception as exc:  # pragma: no cover
        report(exc, "strategic_parser._extract_arrival_target: import backend.ai.condition_grammar")
        return None
    found = _resolve_marshal(obj, world)
    if found is None:
        # UI6-X9's sweep: "then attack Mack and Archduke John" named Mack
        # first and armed nobody (the whole run resolved to no one, and every
        # contact seam fell back to `enemies[0]`) — the object names its man
        # FIRST, up to the first conjunction (`proper_name`'s grammar).
        words = object_words(obj)
        for k in range(len(words), 0, -1):
            found = _resolve_marshal(" ".join(words[:k]), world)
            if found is not None:
                break
    if found is None:
        return None
    nation = _issuer_nation(world, marshal_name)
    if nation is not None and getattr(found, "nation", None) == nation:
        return None
    # UI6-X9 (Session UI-6, November 13, 2026): the arrival attack is armed
    # on a foe IN SIGHT — the drop note's own rule ("No foe called … is in
    # sight — no attack armed on arrival"). This read the whole roster, so
    # "march to Swabia then attack Kutuzov" with Kutuzov in fog armed an
    # attack on him and withheld the note a name on no roster gets
    # (`proper_name.arrival_object_note` now says it for him too). The
    # player's own orders only: an AI's march reads its own omniscient board.
    player = getattr(world, "player_nation", None)
    if nation is not None and nation == player:
        try:
            from backend.game_logic.intel_surfaces import in_sight
            if not in_sight(world, player, found):
                return None
        except Exception as exc:
            report(exc, "strategic_parser._extract_arrival_target: intel_surfaces.in_sight")
            return None
    return found.name


def clause_is_a_hold_order(clause: str) -> bool:
    """CR-7-5 — is this (guarded) residue a standing HOLD?  The hand-off's
    fail-closed check: `when Ney arrives, hold Lorraine` becomes a hold NOW
    until Ney arrives; `when Ney arrives, attack` stays a refusal."""
    return _detect_strategic_type(clause.lower()) == "HOLD"


# ── CR-7-1: which clauses can CARRY an arrival ──────────────────────────────
# The order types whose executor READS `StrategicOrder.attack_on_arrival`:
# `strategic._handle_move_to_arrival` and the PURSUE contact arms
# (`strategic.py` / `strategic_executor.py`, `personality == "aggressive" or
# attack_on_arrival`). HOLD and SUPPORT never read the flag, so an attack
# tail fused onto either is stamped and then lost — the tail vanishes one
# stage later than the swallow this slice closes. Derived from the ONE
# strategic routing table (`STRATEGIC_KEYWORDS`), never a second hand list.
ARRIVAL_CARRYING_TYPES = frozenset({"MOVE_TO", "PURSUE"})


# ── CC-4 / D7: the arrival VERB ─────────────────────────────────────────────
# "march to Vienna then fortify | hold | drill | defend" — the march carries
# what it does on arrival (`StrategicOrder.arrival_verb`), paid once. MOVE_TO
# only: a pursuit arrives at a man, not a place. Read at the END of the line,
# so a third clause behind the verb is still split and reported.
ARRIVAL_VERBS = ("fortify", "hold", "drill", "defend")
# T0-C (CMDFEEL-7, GR-27): "… and hold the passes" / "then fortify the
# heights" — a terrain noun the map does not draw (`UNMAPPED_TERRAIN_NOUNS`)
# is the ground he arrives on, not a province of its own; the tail fuses
# onto the march as its arrival verb instead of standing a HOLD on the
# phantom province "Passes" (refused "Did you mean 'Posen' or 'Paris'?").
_ARRIVAL_VERB_OBJECTS = (r'place|province|ground|town|city|position|'
                         + "|".join(sorted(UNMAPPED_TERRAIN_NOUNS, key=len, reverse=True)))
_ARRIVAL_VERB_TAIL = (r'(?P<verb>' + "|".join(ARRIVAL_VERBS) + r')\b'
                      r'(?:\s+(?:it|there|(?:the|these|those|its|our)\s+(?:(?:mountain|river|high|low)\s+)?(?:'
                      + _ARRIVAL_VERB_OBJECTS + r')))?')
_ARRIVAL_VERB_HINT_RE = re.compile(
    r'(?:\b(?:and\s+)?then\b|\band\b|;|,)\s*' + _ARRIVAL_VERB_TAIL + r'\s*[.!]?\s*$',
    re.IGNORECASE)
ARRIVAL_VERB_TAIL_RE = re.compile(r'^' + _ARRIVAL_VERB_TAIL + r'\s*[.!]?\s*$', re.IGNORECASE)


def _detect_arrival_verb(command_text: str) -> Optional[str]:
    """CC-4 / D7: the arrival verb a march's tail names, else None."""
    m = _ARRIVAL_VERB_HINT_RE.search(command_text or "")
    return m.group("verb").lower() if m else None


def clause_can_carry_an_arrival_verb(clause: str) -> bool:
    """CC-4 / D7: may an arrival-verb tail fuse onto this head?  A MOVE_TO
    keyword with a destination — the march arrives somewhere."""
    lowered = clause.lower()
    if _detect_strategic_type(lowered) != "MOVE_TO":
        return False
    return bool(_extract_target_text(lowered, "MOVE_TO"))


# CX3-R2 (Score Finish Step 7 slice 8, October 4, 2026): a MOVE_TO keyword
# that TAKES an object ("march to", "advance on", "make for") and is the
# end of the line names no destination at all — it is not the vague
# "march on the enemy" the generic resolution exists for. The completer
# writes exactly that line ("Ney, march to ", one Tab from the verb), and
# it cost an action, staged a standing order for the nearest enemy
# province and raised a bad-odds interrupt at Mack, while its sibling
# `move to ` asked where for free.
_OBJECT_PREPOSITIONS = ("to", "toward", "towards", "for", "on", "upon")


_LONE_MARCH_RE = re.compile(
    r"^\s*(?:" + HONORIFIC + r")?(?:[A-Za-z][\w'’-]*(?:\s+[A-Za-z][\w'’-]*)?\s*[,:]\s*)?"
    r"(?:march|move|go|proceed)(?:\s+(?:now|at\s+once|out))?\s*[.!?…]*\s*$",
    re.IGNORECASE)


def march_verb_stands_alone(raw_text) -> bool:
    """UI6-X72: True when the order is a march verb with NOTHING after it ("Ney,
    march", "Davout: move now") - no destination named, as `march_slot_is_empty`'s
    "Ney, march to" names none. "Ney, march on the enemy" and "Ney, pursue" keep
    the nearest foe in sight."""
    return bool(raw_text) and _LONE_MARCH_RE.match(str(raw_text)) is not None


def march_slot_is_empty(raw_text) -> bool:
    """CX3-R2: True when the line ENDS on a MOVE_TO keyword that takes an
    object — the player named no destination. Read from the ONE strategic
    routing table, longest keyword first."""
    if not raw_text:
        return False
    text = re.sub(r"[\s.!?…]+$", "", str(raw_text).lower())
    for keyword in sorted(STRATEGIC_KEYWORDS["MOVE_TO"], key=len, reverse=True):
        if keyword.rsplit(" ", 1)[-1] not in _OBJECT_PREPOSITIONS:
            continue
        if re.search(r"(?:^|[\s,])" + re.escape(keyword) + r"$", text):
            return True
    return False


def clause_can_carry_an_arrival(clause: str) -> bool:
    """CR-7-1 — can this clause, on its own, carry an attack-on-arrival
    tail?  True only for a marching order WITH a destination: a MOVE_TO or
    PURSUE keyword from `STRATEGIC_KEYWORDS` followed by a target. A bare
    "withdraw" (generic MOVE_TO, no destination) cannot arrive anywhere, and
    a fortify / scout / drill / defend / retreat / unfortify / form square /
    garrison / bombard / recruit head is not a march at all.
    """
    lowered = clause.lower()
    strategic_type = _detect_strategic_type(lowered)
    if strategic_type not in ARRIVAL_CARRYING_TYPES:
        return False
    return bool(_extract_target_text(lowered, strategic_type))


def clause_is_a_standing_order(clause: str) -> bool:
    """CR-7-1 — does this clause carry ANY strategic keyword (MOVE_TO /
    PURSUE / HOLD / SUPPORT)?  The `until` arm of the split gate rides a
    standing order only: `hold until Davout arrives then attack` is the
    engine's one implemented condition and a pinned corpus row, while
    `fortify until Davout arrives then attack Mack` is a tactical fortify
    with a tail that must be reported, not a fused attack."""
    return _detect_strategic_type(clause.lower()) is not None


def _add_interpretation(result: Dict, marshal_name: Optional[str], world) -> Dict:
    """
    For generic targets, pick a literal interpretation and list alternatives.

    Enables the Grouchy clarification popup:
    "You wish me to pursue Blucher (nearest enemy), Sire? Or did you mean another?"

    Only populates interpreted_target when target_type == "generic".
    """
    if result.get("target_type") != "generic":
        return result

    if not world or not marshal_name:
        return result

    marshal = world.get_marshal(marshal_name)
    if not marshal:
        return result

    strategic_type = result.get("strategic_type")

    if strategic_type == "PURSUE":
        # R5: Fog-filtered for player, omniscient for AI
        if marshal.nation == world.player_nation:
            enemies = world.get_visible_enemies(marshal.nation)
        else:
            enemies = world.get_enemies_of_nation(marshal.nation)
        enemies = [e for e in enemies if e.strength > 0]
        if enemies:
            nearest = min(enemies,
                          key=lambda e: world.get_distance(marshal.location, e.location))
            result["interpreted_target"] = nearest.name
            result["interpretation_reason"] = "nearest"
            result["alternatives"] = [e.name for e in enemies
                                      if e.name != nearest.name][:3]

    elif strategic_type == "SUPPORT":
        allies = [m for m in world.marshals.values()
                  if m.nation == marshal.nation
                  and m.name != marshal.name
                  and m.strength > 0
                  and not getattr(m, 'administrative', False)]
        if allies:
            def threat_level(ally):
                threats = len(world.get_enemies_in_region(ally.location, ally.nation))
                region = world.get_region(ally.location)
                if region:
                    for adj in region.adjacent_regions:
                        threats += len(world.get_enemies_in_region(adj, ally.nation))
                return threats

            most_threatened = max(allies, key=threat_level)
            result["interpreted_target"] = most_threatened.name
            result["interpretation_reason"] = "most threatened"
            result["alternatives"] = [a.name for a in allies
                                      if a.name != most_threatened.name][:3]

    elif strategic_type == "MOVE_TO":
        # Generic MOVE_TO ("march to the front") — pick nearest enemy region
        # R5: Fog-filtered for player, omniscient for AI
        if marshal.nation == world.player_nation:
            enemies = world.get_visible_enemies(marshal.nation)
        else:
            enemies = world.get_enemies_of_nation(marshal.nation)
        enemies = [e for e in enemies if e.strength > 0]
        if enemies:
            nearest = min(enemies,
                          key=lambda e: world.get_distance(marshal.location, e.location))
            result["interpreted_target"] = nearest.location
            result["interpretation_reason"] = "nearest enemy position"
            result["alternatives"] = list(set(
                e.location for e in enemies if e.location != nearest.location
            ))[:3]

    return result
