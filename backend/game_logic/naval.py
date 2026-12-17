"""
naval.py — "The Wooden Wall" (DEF-5, docs/NAVAL_SPEC.md v1.0.4).

THE ABSTRACTION: there is NO naval map layer. A nation's navy is ONE record in
the ONE new serialized store `world.fleets` (ships / readiness / posture plus
the Descent counters). The sea exists only through its four consequences on
the land war (spec §4):

    1. the crossing gate   — `crossing_check` at every movement seam
    2. the blockade        — `is_blockaded` → trade ×0.5, island WE, closure
    3. the expedition      — `resolve_expedition` (the H4 Bantry verb)
    4. the fleet action    — `resolve_fleet_action` (Trafalgar in one resolver)

Design rules (spec §2):
- ONE store. `world.fleets` absent/empty → every hook in this module returns
  its dormant value (legacy world, bare flag world, every fixture: boot-zero
  by construction — the EC-W idiom).
- Shown = applied: every ratio/odds figure a surface renders comes from the
  same functions the resolvers read (the Q3/IGR-E discipline).
- GR5: one predicate gates player and AI movement alike; the AI prices ships,
  postures and expeditions through the same executor verbs.
- Deterministic under `campaign_seed` — every roll uses the AI-0b sha256
  helpers, namespaced by turn/actor so a re-attempt after losses re-rolls.
- Authored, not derived (D7): fleets/ports/dockyards are scenario content in
  `europe_1805.json`. Coverage keys off the 18 hand-authored `sea_links`;
  closure keys off authored `ports`; building keys off `dockyards`. The
  registry's `is_coastal` IS read, for the shore itself: which provinces an
  expedition may land on or embark from abroad, which coasts a fleet feeds
  (`shore_supply_state`) and where the AI looks for a beach. NUI-2 (Sept 24,
  2026) audited it against the painted map — `tools/gen_port_anchors.py
  --audit` — so a flag now means "the map draws a coast here"; the recorded
  exceptions (the DEF-8 five, Estonia) carry their reasons in that tool. A
  dockyard must be coastal (a validation ERROR otherwise).

Derived-state memory (blockade transitions, strait verdicts, CS tier) lives
under `world.fleets[META_KEY]` — the jealousy `__levels__` idiom: one
serialized field, dunder-keyed meta, skipped by every fleet iterator.
"""

import copy
import math
import re

from typing import Any, Dict, List, Optional, Tuple

from backend.display_names import plural as _plural  # LV-9 (row EP F2)
from backend import errors as _errors
from backend.ai.counsel import key_hint as _key_hint  # S14G-X151: the focus-safe key sentence
from backend.game_logic import seas as _seas  # Row FUN, FUN-5: which sea, and whose

# ═══════════════════════════════════════════════════════════════════════════
# CONSTANTS (spec §7 — gate-blessed defaults, in-band tunable; structural
# changes escalate)
# ═══════════════════════════════════════════════════════════════════════════

# N2 — §13.2 measured re-bless: a ship-of-the-line out-prices a fortification
# (400g, top of the building band), never undercuts a depot. The full-rate
# drip (2/turn = 800g) ≈ 38% of France's measured boot net.
SHIP_COST = 400
SHIP_BUILD_RATE = 2            # per turn, national — the §3.5 TIME wall
SHIP_BUILD_RATE_BLOCKADED = 1  # §3.5 brake (2): pressure slows the slips
NEW_SHIP_READINESS = 40        # §3.3 green crews — hulls are not a navy

# N3 — "laid up in ordinary" at peace: upkeep bills at war only.
SHIP_UPKEEP_WAR = 2            # g/ship/turn

# N4 — one number to learn: the same 1.25× judges blockade and crossing.
BLOCKADE_RATIO = 1.25
CROSSING_RATIO = 1.25
WINDOW_CROSSING_FLOOR = 0.9    # N9 — during a §5.3 window only

# NV-4 "THE HOST RULE" (§4.1a) — an opposed landing is not a march. Marching
# a sea link INTO a province held by a court we are at war with is refused
# while ANY hostile fleet still covers that water: an army does not stroll
# ashore against a defended coast. The two doors that remain are the two
# history used — put ≤EXPEDITION_MAX_TROOPS into the transports, or beat the
# fleet that covers the passage (uncontested water = an administrative
# ferry, unlimited). A §5.3 window WAIVES the rule: drawing the enemy off
# station is precisely the moment the army crosses, which is the Descent's
# whole point. Landing on our OWN, an ally's or a neutral's shore was never
# gated — that is the Portugal case (Mondego Bay 1808), and it is why
# Britain's army reaches the Continent at all.

# N5 — blockade effects
BLOCKADE_TRADE_FACTOR = 0.5
ISLAND_BLOCKADE_WE = 2         # island clause (H5) — authored `island: true`
TRADE_DOMINANCE_FLOOR = 0.4    # smugglers and licences — the System leaked

# N6 — readiness economy (the whole H2 model)
READINESS_TICK = 5
READINESS_BLOCKADE_FLOOR = 50
READINESS_MIN = 40
READINESS_MAX = 100
NAVY_DRILL_CEILING = 75        # v1.0.3 — only sea room makes a 100

# N7 — H6: coalition fleets pooled badly
POOL_ALLIED = 0.8

# N8 — the expedition (curve measured + published at NV-2, anchors A3/A4)
EXPEDITION_MAX_TROOPS = 15000
EXPEDITION_BASE_PCT = 95
EXPEDITION_SIZE_PENALTY_PER_1000 = 2.0
EXPEDITION_COVERAGE_PENALTY = 13.0
EXPEDITION_COVERAGE_CAP = 4.5
# Measured at NV-2 against anchors A3 (boot Ireland 55-65 / Channel-15k
# ≤15): link 2.2 · open water 0.3 give 64 / 12 at boot readiness.
EXPEDITION_LINK_WEIGHT = 2.2    # a covered link: the fleet stands ON the lane
EXPEDITION_OPEN_WATER_WEIGHT = 0.3  # a descent: the patrol must CATCH you
EXPEDITION_WINDOW_BONUS_PP = 25
EXPEDITION_INTERCEPT_LOSS = 0.30
EXPEDITION_TURNBACK_LOSS = 0.05
EXPEDITION_TURNBACK_READINESS = 10
EXPEDITION_INTERCEPT_RATIO = 1.5  # decisive coverage → intercepted, not turned

# N9 — the Grand Diversion
DIVERSION_SUCCESS_PCT = 45   # the pre-SR-5c odds; since SR-5c = readiness 70 − 25
WINDOW_TURNS = 2
WINDOW_COVERAGE_FACTOR = 0.5

# SR-5c "The Descent's second throw" (Score Mandate Chunk 5, RULED by the user
# September 28, 2026: "Readiness sets the odds, repeatable"). One roll of the
# Grand Diversion was the whole Descent: once per war at a flat 45%, and a
# failed throw (caught coming home, a Trafalgar at bad readiness) ended the
# arc. Now the fleet may sail the feint again DIVERSION_WAIT_TURNS after its
# last throw, and the odds are the fleet's readiness less
# DIVERSION_READINESS_OFFSET — 45 at the boot readiness 70, 50 at the drill
# ceiling 75, 25 at the blockade floor 50 — so a failed throw leaves a fleet
# whose readiness must be rebuilt before the next is worth sailing (and a
# blockade that rots the crews keeps the odds low). The wait resets when the
# naval war ends (FA-N83's reading of "this war"). One source,
# `diversion_odds`, for the roll, the confirm, the chip, the terms and the
# expedition's diversion lever (the prior rule: once per war, 45%).
DIVERSION_WAIT_TURNS = 4
DIVERSION_READINESS_OFFSET = 25
DIVERSION_ODDS_FLOOR = 5
DIVERSION_ODDS_CEILING = 95

# SR-5b "The second road at sea" (AAR-D7, Score Mandate Chunk 5, September
# 28, 2026) — the expedition names the levers that move its odds. The
# Creative AAR's Irish expedition went at a quoted 56 and cost 4,500 men and
# 24 sail, and nothing on the Admiralty board said what would have made it a
# better throw: a won diversion first, a smaller corps, a fitter fleet, more
# sail, an ally's squadron beside ours. Each lever below is the resolver's
# OWN odds function re-run with one thing changed (`expedition_slip_odds`
# takes the override), so the figure a lever quotes is the figure that
# throw would roll (the prior quote named the odds alone).
EXPEDITION_LEVER_MIN_GAIN = 2      # a lever that moves the odds less is not named
EXPEDITION_LEVER_SAIL = 10         # the "more sail" lever: 5 turns at the full keel rate
EXPEDITION_LEVER_CORPS = 5000      # a new marshal's corps (recruitment.RECRUIT_MARSHAL_CORPS)
EXPEDITION_LEVERS_SHOWN = 3        # the three that move the odds most

# SR-5b / NV-D9 "The Naval Yard" (RULED by the user September 28, 2026:
# "Build them in SR-5b"). A court that keeps an admiralty may raise a yard
# at a coastal city of its own: 1,200 gold, 4 turns, one administrative
# action, at most two per court. The yard unlocks a SITE — keels may be laid
# down there, an expedition may embark there — and NEVER the rate: the keel
# rate stays national (§13.3, the §3.5 time wall), and the yard adds no port
# to the Continental System's denominator. The building is an ordinary work
# on the province (a slot, the tier upkeep, razed by a plunder, damaged by a
# secure, restored by `repair`), and it serves as a yard only while it
# stands undamaged (before SR-5b, dockyards were authored data only).
NAVAL_YARD_BUILDING = "naval_yard"
NAVAL_YARD_MAX_PER_NATION = 2

# N10 — the fleet action (lanchester-lite)
FLEET_ACTION_LOSER_BASE = 0.20
FLEET_ACTION_LOSER_SCALE = 0.15
FLEET_ACTION_WINNER_BASE = 0.08
FLEET_ACTION_DECISIVE_RATIO = 1.5
FLEET_ACTION_DECISIVE_EXTRA = 0.20
FLEET_ACTION_LOSER_WE = 8
FLEET_ACTION_JITTER_PCT = 10

# N11 — CS closure war-weariness tiers (highest first)
CS_WE_TIERS = ((0.80, 3), (0.60, 2), (0.40, 1))

# §5.3 — the Descent camp
DESCENT_CAMP_MIN_TROOPS = 40000
DESCENT_CAMP_STAGED_TURNS = 2

# NV-5 — the AI's naval DECISION constants (§6). These bound what the
# council chooses, never what the rules allow: the player's own brakes are
# untouched (§3.5's three), and every mechanic stays GR5-symmetric.
AI_FLEET_CEILING_FACTOR = 1.5    # × the AUTHORED establishment
AI_FLEET_TREASURY_RESERVE = 4    # × SHIP_COST held back for the army
AI_EXPEDITION_MIN_ODDS = 55      # below this the council will not risk a corps
AI_EXPEDITION_MIN_TROOPS = 3000  # a corps, not a raiding party
AI_EXPEDITION_HOST_RELATION = 25  # a shore that will actually receive an army

# AP prices live in world_state._action_costs (the ONLY cost table — the
# three documented-looking constants that used to sit here were referenced
# by nothing and were removed in the Aug 2026 health-check audit; retuning
# them changed nothing, which is worse than absent documentation).

# The dunder meta key inside world.fleets (jealousy `__levels__` idiom).
META_KEY = "__naval__"

POSTURES = ("guard", "blockade")

# ── FA-11: the posture RULE, extracted from the executor ────────────────────
# `_execute_set_fleet_posture` derived the order from two bare substring
# tests, and — measured — the structured `posture` field its comment calls
# the first branch is production-dead: `posture` is absent from
# `providers.PARSE_TOOL`, no mock, live, AI or chip producer writes it, and
# the only writers in the repo are tests. So the two substrings were not a
# fallback, they were the whole implementation.
#
# What that cost, measured on the 1805 boot: `lift the blockade`, `raise the
# blockade` and `end the blockade` ALL put the fleet to sea on blockade — the
# opposite of the order — for 1 AP, and so did `Ney, blockade Vienna`,
# `Davout, blockade the city` and `Ney, blockade Mack`, none of which is a
# naval order at all. The guard arm had the identical defect through
# `home waters`.
#
# The inversion is a DIRECTION, not a verb list: an inverting marker before
# the posture noun flips the sense. The row's four verbs miss four live
# phrasings; this catches all eight and the ones nobody has typed yet.
_POSTURE_INVERSION_RE = re.compile(
    r"\b(?:lift|lifts|lifted|raise|raises|raised|end|ends|ended|ending"
    r"|call\s+off|calls\s+off|called\s+off|abandon(?:s|ed)?"
    r"|stop|stops|stopped|cease|ceases|ceased|break|breaks|broke"
    r"|discontinue[sd]?|withdraw\s+from|lower|lowers|lowered"
    r"|no\s+more|halt|halts|halted"
    r")\b",
    re.IGNORECASE,
)
_BLOCKADE_NOUN_RE = re.compile(r"\bblockades?\b|\bclose\s+the\s+ports\b",
                               re.IGNORECASE)
_GUARD_NOUN_RE = re.compile(
    # SF-CMD-1 W8 (Oct 3, 2026): "bring the fleet home" / "back to port".
    r"\bhome\s+waters\b|\brecall\b|\bguard\b|\bdefend\b|\bstation\b"
    r"|\bhome\b|\bback\s+to\s+port\b|\bcome\s+home\b",
    re.IGNORECASE)
# A sentence that also names one of the fleet's OTHER errands is not a
# posture order. Measured: `send an expedition to Ireland to break the
# blockade` and `a diversion against the blockade` both set the posture and
# spent the AP — the Free Ireland and Grand Diversion arcs, eaten by the arm
# above them in the chain.
_OTHER_NAVAL_ERRAND_RE = re.compile(
    r"\bexpeditions?\b|\bembark\w*\b|\bdiversion\b|\bdraw\s+(?:them\s+)?off\b",
    re.IGNORECASE)
# A report is not an order. Two halves, because a report can carry the
# posture NOUN without carrying a posture VERB, and vice versa.
#
# (i) an explicit report/question marker — "the enemy IS in home waters",
#     "our trade IS hurting under the blockade", "report on the blockade";
_NOT_AN_ORDER_RE = re.compile(
    r"\b(?:is|are|was|were|has|have|had|will\s+be)\b"
    r"|\breport\b|\bhow\s|\bwhat\s|\bwhy\s|\bwhen\s|\?",
    re.IGNORECASE,
)
# (ii) and the sentence must contain a VERB the Admiralty can act on.
#      "Britain threatens our home waters" carries the noun and no verb;
#      it recalled the fleet from blockade, for 1 AP, on a sentence that
#      ordered nothing. An inversion verb counts — "lift the blockade" is
#      an order — which is why they share this test.
_POSTURE_VERB_RE = re.compile(
    r"\b(?:blockade[sd]?|blockading|close|closing|guard(?:s|ing)?"
    r"|recall(?:s|ed|ing)?|station(?:s|ed|ing)?|defend(?:s|ing)?"
    r"|patrol(?:s|led|ling)?|stand\s+out|put\s+to\s+sea"
    # SF-CMD-1 W8: "bring the fleet home" / "return the fleet to port".
    r"|bring(?:s|ing)?|return(?:s|ing)?|come\s+home)\b"
    # Row FUN, S16 (December 16, 2026): "call the fleet home" was read as the
    # Admiralty's order and then answered "that is intelligence, not an order"
    # — the verb was not on the list. A verb of sending in the IMPERATIVE with
    # the fleet as its object ("call / order / send / take / get / pull /
    # withdraw the fleet …"), and only where a command begins: at the head of
    # the sentence, after an address ("Admiral, …") or after "and / then /
    # please". "The British order the fleet into our home waters" and "Britain
    # sends her navy into our home waters" are still reports.
    r"|(?:^\s*|[,;:.!]\s*|\b(?:and|then|please|kindly|now|let\s+us|let['’]s)\s+)"
    r"(?:call|order|send|take|get|pull|withdraw)\s+(?:the\s+|our\s+|my\s+)?"
    r"(?:fleet|navy|squadron|warships|ships)\b",
    re.IGNORECASE,
)


def derive_posture(raw: str) -> Optional[str]:
    """The posture an English order asks for, or None when it asks for none.

    Pure, on the `recruit_arm.extract_requested_arm` precedent — the
    identical pathology is documented eight lines above the blockade branch
    in `llm_client`. Returns "blockade", "guard", or None; None means the
    sentence is not a posture order and the caller must refuse rather than
    guess.
    """
    text = raw or ""
    if not text.strip():
        return None
    if _OTHER_NAVAL_ERRAND_RE.search(text):
        return None
    blockade = _BLOCKADE_NOUN_RE.search(text)
    guard = _GUARD_NOUN_RE.search(text)
    noun = blockade or guard
    if not noun:
        return None
    inverted = any(m.end() <= noun.start()
                   for m in _POSTURE_INVERSION_RE.finditer(text))
    if blockade and (not guard or blockade.start() <= guard.start()):
        return "guard" if inverted else "blockade"
    # A guard-family word cannot be meaningfully inverted into a blockade —
    # "stop guarding home waters" names no new station — so an inversion
    # here means the sentence is not an order for a posture we can carry.
    return None if inverted else "guard"


def sentence_is_an_order(raw: str) -> bool:
    """False for a REPORT or a QUESTION that merely mentions the fleet."""
    text = raw or ""
    if _NOT_AN_ORDER_RE.search(text):
        return False
    return bool(_POSTURE_VERB_RE.search(text)
                or _POSTURE_INVERSION_RE.search(text))

# Alliance-family states that pool fleets (H6) — vassal links pool too.
_POOLING_STATES = ("ALLIANCE", "DEFENSIVE_ALLIANCE")


# ═══════════════════════════════════════════════════════════════════════════
# THE STORE
# ═══════════════════════════════════════════════════════════════════════════

def get_fleets(world) -> Dict[str, dict]:
    """The raw store ({} when the world has no naval layer)."""
    return getattr(world, "fleets", None) or {}


def has_naval_layer(world) -> bool:
    """Master dormancy switch: any non-meta entry (fleet OR ports-only row)."""
    return any(k != META_KEY for k in get_fleets(world))


def iter_fleets(world):
    """Yield (nation, record) for REAL fleets only — ships > 0 authored or
    built. Ports-only rows (§3.2: closure denominator, no fleet) and the
    meta record are skipped."""
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        if int(rec.get("ships", 0) or 0) > 0:
            yield nation, rec


def iter_fleet_records(world):
    """Yield (nation, record) for EVERY authored naval row — ships or not.

    FA-N82: `iter_fleets` is the ships > 0 iterator and its docstring says
    so, but three sibling loops in `process_naval_turn` read one rule
    through it and one of them is not about ships at all. The Boulogne camp
    is an ARMY fact: at 0 sail the camp stopped ticking, so the fleet that
    has just been annihilated could never pull the Royal Navy home — the one
    move left to a power that has lost its navy. The housekeeping loop 200
    lines below was moved off `iter_fleets` in August 2026 with a comment
    naming this exact trap; `_camp_tick` was not.
    """
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        yield nation, rec


def get_fleet(world, nation: str) -> Optional[dict]:
    """The nation's fleet record, or None (ports-only rows return their
    record too when present — callers that need a REAL fleet check ships)."""
    rec = get_fleets(world).get(nation)
    return rec if isinstance(rec, dict) else None


def has_fleet(world, nation: str) -> bool:
    rec = get_fleet(world, nation)
    return bool(rec) and int(rec.get("ships", 0) or 0) > 0


# S14G-X151 (Pre-Deploy S14h part 2, October 26, 2026): the bare "press T, then
# 7" TYPES into the command line (it keeps the caret after nearly every reply);
# the focus-safe form is Alt+<letter> - `counsel.key_hint`, the one sentence for
# pressing a screen's key (S14G-16). Identical to
# `counsel.surface_pointer("admiralty")`.
ADMIRALTY_POINTER = f"THE ADMIRALTY (press {_key_hint('T', then='7')})"


def _naval_notice(world, kind: str, title: str, message: str) -> None:
    """DDB-X6 (Pre-Deploy S13b part 4): the sea's state changes on the rail
    — HIGH, a one-shot event that ages out after its turn
    (`notifications.EVENT_NOTICE_TYPES`). The sea player's "the rules kept
    shifting" was state changes no notice named (`docs/audits/dd_b/sea/
    player_notes.md`). Player-facing only: the caller passes the player's
    own changes."""
    collector = getattr(world, "notifications", None)
    if collector is None:
        return
    from backend.notifications import (NAVAL_STATE_CHANGED, NotificationPriority,
                                       create_notification)
    collector.add(create_notification(
        NAVAL_STATE_CHANGED, NotificationPriority.HIGH, title, message,
        int(getattr(world, "current_turn", 0) or 0),
        details={"kind": kind, "nation": str(getattr(world, "player_nation", "") or "")}))


def _lift_cause(world, nation: str, blockader: str) -> str:
    """DDB-X6: why a blockade on `nation` lifted — the peace, the squadrons
    called home, or our own sail holding them off."""
    from backend.display_names import display_nation
    if not blockader:
        return "The enemy squadrons have left our coast"
    shown = display_nation(blockader)
    if not world.is_at_war(nation, blockader):
        return f"The peace with {shown} lifts the blockade"
    if (get_fleet(world, blockader) or {}).get("posture") != "blockade":
        return f"{shown}'s squadrons have been called home to guard her own waters"
    return f"Our fleet now holds {shown}'s squadrons off our coast"


def _return_cause(world, nation: str, blockader: str, held_by: str) -> str:
    """S14G-32 (Pre-Deploy S14h part 2, October 26, 2026): why a blockade on
    `nation` BEGAN again - `_lift_cause`'s twin. The lift named its cause
    (the peace, the squadrons called home, our own sail) and the return named
    none: the player (DD-B sea #7) marched the camp's main body out and read
    "Britain closes France's ports ... 62%" two turns on with nothing tying it
    to the order. `held_by` is what was holding the blockader's squadrons home
    on the PREVIOUS tick (`_held_home_by`, remembered in the naval record):
    "camp" - the Descent camp, since broken - or "window" - the Strait
    window, since shut. "" for a plain beginning (no sentence, as before)."""
    if not blockader or held_by not in ("camp", "window"):
        return ""
    from backend.display_names import display_nation
    shown = display_nation(blockader)
    if held_by == "camp":
        where = ", ".join((get_fleet(world, nation) or {}).get("camp_provinces") or [])
        return (f"The Descent camp ({where}) was broken, and {shown}'s "
                f"squadrons, no longer held home to guard against it, are "
                f"back on the blockade")
    # Row FUN, FUN-5 (FUN5-60): "the Strait" was the Channel's period name;
    # FUN-5 gave the word to the seven narrow passages crossed like rivers.
    return (f"The diversion's window has closed, and {shown}'s squadrons, no "
            f"longer held home to guard against the crossing, are back on "
            f"the blockade")


def _held_home_by(world) -> Dict[str, str]:
    """S14G-32: ``{island fleet at war with the player: "camp" | "window"}``
    for the squadrons `derive_ai_postures` has JUST held at "guard" because of
    the player's staged camp or open window. Asked straight after the posture
    derivation, before the camp tick can reset the count - the one moment the
    cause is still on the record. Player-facing memory only; no mechanic reads
    it."""
    player = getattr(world, "player_nation", None)
    rec = get_fleet(world, player) if player else None
    if not rec:
        return {}
    cause = ("camp" if camp_staged(world, player) else
             "window" if int(rec.get("window_turns", 0) or 0) > 0 else "")
    if not cause:
        return {}
    return {enemy: cause for enemy in _island_war_enemies(world, player)
            if (get_fleet(world, enemy) or {}).get("posture") != "blockade"}


def _meta(world) -> dict:
    """The derived-state memory record (created on first use)."""
    fleets = getattr(world, "fleets", None)
    if fleets is None:
        return {}
    return fleets.setdefault(META_KEY, {})


def boot_fleets_from_navies(world, navies: Optional[dict]) -> None:
    """Transform the scenario's authored `navies` block into live fleet
    records (from_scenario only — saves round-trip `world.fleets` directly).

    A row with ships > 0 becomes a full fleet record; a ships-0 row stays a
    ports-only entry (§3.2 — the closure denominator is authored, never
    derived). Boot postures are derived immediately after the scenario's
    starting wars are seeded (§6: Britain's boot blockade is the H2 rot)."""
    if not navies:
        return
    fleets: Dict[str, dict] = {}
    for nation, row in navies.items():
        if not isinstance(row, dict):
            continue
        ships = int(row.get("ships", 0) or 0)
        rec: Dict = {"ships": ships, "ports": int(row.get("ports", 0) or 0)}
        for key in ("dockyards", "camp_provinces"):
            if row.get(key):
                rec[key] = [str(r) for r in row[key]]
        # Row FUN, FUN-5: the seas a court's squadrons keep without a yard on
        # them (Britain's Mediterranean and Baltic stations) — `seas.fleet_seas`.
        # FUN5-73 (the review of December 12): on every record, empty when the
        # scenario authors none — a save then carries the key, and the
        # backfill for saves written before FUN-5 (`migrate_fleet_stations`)
        # never gives a mod's fleet the 1805 stations it did not author.
        rec["stations"] = [str(s) for s in (row.get("stations") or [])]
        if row.get("admiral"):
            rec["admiral"] = str(row["admiral"])
        if row.get("island"):
            rec["island"] = True
        if row.get("trade_dominance") is not None:
            rec["trade_dominance"] = int(row["trade_dominance"])
        # EB-2: the authored colonial pool rides the fleet record like
        # trade_dominance (validator-clamped [0, 1200]; runtime trusts it).
        if row.get("overseas_income") is not None:
            rec["overseas_income"] = int(row["overseas_income"])
        if ships > 0:
            rec.update({
                "readiness": int(row.get("readiness", 70) or 70),
                "posture": "guard",
                "camp_turns": 0,
                "diversion_last_turn": -1,
                "window_turns": 0,
                "built_this_turn": 0,
                # NV-5: the authored establishment — what this court's yards
                # and seamen actually support. The AI's build ceiling reads
                # it (the player's does not; the player's brakes stay gold
                # and time). Never mutated after boot.
                "established": ships,
            })
        fleets[nation] = rec
    world.fleets = fleets
    derive_ai_postures(world)


# ═══════════════════════════════════════════════════════════════════════════
# STRENGTH, POOLING, GEOGRAPHY
# ═══════════════════════════════════════════════════════════════════════════

def effective_strength(rec: dict) -> float:
    """ships × readiness/100 — the only strength number (§3.1)."""
    ships = int(rec.get("ships", 0) or 0)
    if ships <= 0:
        return 0.0
    return ships * int(rec.get("readiness", 0) or 0) / 100.0


def _is_pooled_partner(world, principal: str, partner: str, against: str) -> bool:
    """H6: a co-belligerent ally or vassal-link nation pools at ×0.8 — it
    must share the war against `against`."""
    if partner == principal or partner == against:
        return False
    if not world.is_at_war(partner, against):
        return False
    state = world.get_diplomatic_state(principal, partner)
    if state in _POOLING_STATES:
        return True
    vassals = getattr(world, "vassals", {}) or {}
    if (vassals.get(partner, {}) or {}).get("lord") == principal:
        return True
    if (vassals.get(principal, {}) or {}).get("lord") == partner:
        return True
    return False


def combined_effective(world, nation: str, against: str,
                       match_posture: Optional[str] = None,
                       own_readiness: Optional[int] = None,
                       sea: Any = None,
                       seas_map: Optional[dict] = None,
                       leaving: Any = ()) -> float:
    """Pooled effective strength of `nation`'s side against `against`
    (§3.1). Pool = co-belligerent allies/vassals at ×0.8 each, computed at
    read time from diplomatic state — no pool object. `match_posture`
    restricts partners to the same mode (coverage pooling, §3.1
    "same mode+target"). `own_readiness` (S14E-14) reads the principal's OWN
    fleet at another readiness — the failed diversion's, `diversion_failure_
    readiness` — without touching the record; a pooled partner keeps her
    own.

    Row FUN, FUN-5: `sea` (one sea id, or several) counts only the fleets
    that sail it (`seas.sails` — their held yards' seas and their stations);
    None, every caller before FUN-5, counts every fleet. `seas_map` is
    `seas.fleet_seas_map`, passed by a caller that reads many.

    Row FUN, S16 (FUN5-81): `leaving` names courts read as if they had made
    peace with `against` — none of them pools here (`seas.peace_that_opens`
    asks "whose peace opens this sea?" without touching the board)."""
    own = get_fleet(world, nation)
    if own and own_readiness is not None:
        own = {**own, "readiness": int(own_readiness)}
    if sea is not None and seas_map is None and not _seas._counts_everywhere(world):
        seas_map = _seas.fleet_seas_map(world)
    total = (effective_strength(own)
             if own and _seas.sails(world, nation, sea, seas_map) else 0.0)
    for partner, rec in iter_fleets(world):
        if leaving and partner in leaving:
            continue
        if not _is_pooled_partner(world, nation, partner, against):
            continue
        if match_posture and rec.get("posture") != match_posture:
            continue
        if not _seas.sails(world, partner, sea, seas_map):
            continue
        total += POOL_ALLIED * effective_strength(rec)
    return total


def get_sea_link_pairs(world) -> frozenset:
    """The 18 hand-authored sea-link pairs as frozenset({name, name}) —
    empty on any non-Europe map (legacy world: gate dormant)."""
    if getattr(world, "sovereign_map", "legacy") != "europe":
        return frozenset()
    return _europe_sea_link_pairs()


_SEA_LINK_CACHE: Optional[frozenset] = None


def _europe_sea_link_pairs() -> frozenset:
    global _SEA_LINK_CACHE
    if _SEA_LINK_CACHE is None:
        from backend.models.region import _load_europe_registry
        registry = _load_europe_registry()
        raw = registry.get("regions", {})
        pairs = set()
        for a, b in registry.get("sea_links", []):
            ra = raw.get(f"Region_{int(a):03d}")
            rb = raw.get(f"Region_{int(b):03d}")
            if ra and rb:
                pairs.add(frozenset((ra["name"], rb["name"])))
        _SEA_LINK_CACHE = frozenset(pairs)
    return _SEA_LINK_CACHE


def is_sea_link(world, region_a: str, region_b: str) -> bool:
    return frozenset((region_a, region_b)) in get_sea_link_pairs(world)


def is_gated_crossing(world, region_a: str, region_b: str) -> bool:
    """Row FUN, FUN-5: does the crossing gate judge this pair — a voyage (a
    sea link) or a strait? `is_sea_link` stays "is this water", the reading
    of the guns, the landings, the road home and the Congress: a strait is
    land for all of them."""
    return is_sea_link(world, region_a, region_b) or _seas.is_strait(world, region_a, region_b)


def _controller(world, region_name: str) -> Optional[str]:
    region = world.regions.get(region_name)
    return getattr(region, "controller", None) if region else None


# NUI-2 (Sept 24, 2026) — the three dockyards the coast audit moved off
# inland provinces (tools/gen_port_anchors.py --audit: the painted map draws
# Amsterdam, Flanders and the province named Estonia with no shore). A save
# written before the move carries the old yard in its fleet record, which
# round-trips verbatim, so the build chip, the blockade glyph and the fleet
# piece would stand on land again. `migrate_retired_dockyards` swaps the old
# yard for its replacement on load. The table DUPLICATES the scenario on
# purpose (the EB-2 OVERSEAS_INCOME_BACKFILL idiom): a drift pin asserts
# every replacement is authored in europe_1805.json and every retired yard
# is not.
RETIRED_DOCKYARDS: Dict[str, Dict[str, str]] = {
    "Holland": {"Amsterdam": "Friesland"},
    "France": {"Flanders": "Normandy"},
    "Russia": {"Estonia": "Livonia"},
}


def migrate_retired_dockyards(world) -> int:
    """Swap a retired yard for its replacement in every fleet record of a
    loaded save — authored order kept, no duplicate if the replacement is
    already listed. Scoped to the Europe registry world (the caller decides;
    see `save_manager.load_game`). Returns the number of yards moved (0 on
    every save written after NUI-2)."""
    moved = 0
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        table = RETIRED_DOCKYARDS.get(nation)
        yards = rec.get("dockyards")
        if not table or not isinstance(yards, list):
            continue
        out: List[str] = []
        for prov in yards:
            new = table.get(prov, prov)
            if new != prov:
                moved += 1
            if new not in out:
                out.append(new)
        rec["dockyards"] = out
    return moved


# Row FUN, FUN-5 (December 12, 2026) — a fleet sails the seas of its held
# yards and its STATIONS (`seas.fleet_seas`). A save written before FUN-5
# carries no stations in its fleet records, which round-trip verbatim, so the
# Royal Navy would lose the Mediterranean and the Baltic on load.
# `migrate_fleet_stations` writes them into a record that has none. The table
# DUPLICATES the scenario on purpose (the RETIRED_DOCKYARDS idiom above): a
# drift pin asserts it equals europe_1805.json's `navies.<court>.stations`.
FLEET_STATIONS_BACKFILL: Dict[str, Tuple[str, ...]] = {
    "Britain": ("mediterranean", "baltic"),
}


def migrate_fleet_stations(world) -> int:
    """Give each fleet record named in `FLEET_STATIONS_BACKFILL` its stations
    when it has no `stations` key (a save written before FUN-5 — every
    record booted since carries the key, empty when none are authored,
    FUN5-73). Scoped to the Europe registry world by the caller
    (`reconcile_saved_registry_corrections`). Returns the number of records
    given stations (0 on every save written since)."""
    moved = 0
    for nation, stations in FLEET_STATIONS_BACKFILL.items():
        rec = get_fleet(world, nation)
        if rec is None or "stations" in rec or int(rec.get("ships", 0) or 0) <= 0:
            continue
        rec["stations"] = list(stations)
        moved += 1
    return moved


def _yard_stands(world, province: str) -> bool:
    """SR-5b / NV-D9: a BUILT yard serves while its work stands undamaged —
    the building is the yard. A plunder razes it (the province loses its
    works), a secure damages it (`repair` restores it)."""
    region = world.regions.get(province)
    return bool(region is not None
                and region.has_building(NAVAL_YARD_BUILDING))


def nation_dockyards(world, nation: str) -> List[str]:
    """One record's yards — the authored list, then the yards this court
    raised that still stand (SR-5b / NV-D9). Authored order kept."""
    rec = get_fleet(world, nation) or {}
    out = [str(p) for p in (rec.get("dockyards", []) or [])]
    for prov in rec.get("built_dockyards", []) or []:
        if str(prov) not in out and _yard_stands(world, str(prov)):
            out.append(str(prov))
    return out


def all_dockyard_provinces(world) -> Dict[str, str]:
    """{dockyard province -> authoring nation}. Conquest grants the YARD
    (§3.4a) — build rights follow CONTROL of any listed province. SR-5b /
    NV-D9: a yard a court RAISED counts while its work stands (the builder
    is its "authoring" nation; control decides who builds there)."""
    yards: Dict[str, str] = {}
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        for prov in rec.get("dockyards", []) or []:
            yards[str(prov)] = nation
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        for prov in rec.get("built_dockyards", []) or []:
            if str(prov) not in yards and _yard_stands(world, str(prov)):
                yards[str(prov)] = nation
    return yards


def controlled_dockyards(world, nation: str) -> List[str]:
    """Dockyard provinces `nation` controls right now (its build sites)."""
    return sorted(
        prov for prov in all_dockyard_provinces(world)
        if _controller(world, prov) == nation
    )


def keel_yard(world, nation: str) -> str:
    """Row FUN, S16 (FUN5-81, December 14, 2026): the ONE dockyard every
    surface names for a keel — the first, by the alphabet, of the yards
    `nation` controls ("" when it holds none).

    The user's play: a closed strait's hover said "build warships at
    Provence" while THE ADMIRALTY's button said "Lay down ships (400g at
    Bordelais)", and the fleet's piece stands at Bordelais — he asked "how do
    you move navy to strait". A keel joins the one fleet whichever yard lays
    it, so the yard named is a name only; the button, the receipt, the
    fleet's station on the map and a closed strait's way through all read it
    here and can never name two."""
    yards = controlled_dockyards(world, nation)
    return str(yards[0]) if yards else ""


def on_home_soil(world, nation: str, location: str) -> bool:
    """The embark rule's "home soil" (DDB-21): `nation`'s own province on
    the body of its realm a corps can MARCH to — the Road Home's home zone
    walked by land (`withdrawal.cached_home_zone(by_land=True)`). From home
    soil an expedition assembles at a yard; anywhere else a coastal shore
    serves."""
    if _controller(world, location) != nation:
        return False
    from backend.game_logic.withdrawal import cached_home_zone
    return location in cached_home_zone(world, nation, by_land=True)


def embark_position_ok(world, marshal, yards=None) -> bool:
    """The ONE embark rule — read by the executor (`naval_expedition`), the
    Admiralty's expedition terms, the region panel's landing chips and their
    blocked reasons (four copies before DDB-21, each reading "own soil →
    a yard").

    From home soil an expedition assembles at a yard we control; from abroad
    — or from our own province across the water, cut off from the body of
    the realm (DDB-21: Munster titled to France by the peace with Britain;
    and the §4.3 "same verb from the beachhead" while the war runs, a captured
    Irish beach being our soil) — any coastal shore serves, the transports
    taking the corps off the beach. An inland province never does."""
    location = getattr(marshal, "location", None)
    if yards is None:
        yards = controlled_dockyards(world, marshal.nation)
    return _embark_at(world, marshal.nation, location, yards)


def _embark_at(world, nation: str, location, yards) -> bool:
    """The embark rule asked of a PROVINCE (not a corps): a yard we control,
    or a coastal province that is not the home soil of the realm's body.
    `embark_position_ok` and the nearest-shore walk (`nearest_embark_shore`)
    both read it, so the rule and its reason cannot drift (S14G-17)."""
    if location in yards:
        return True
    region = world.regions.get(location)
    if region is None or not getattr(region, "is_coastal", False):
        return False
    if on_home_soil(world, nation, location):
        return False
    # Row FUN, FUN-5: the transports come only to a shore our ships sail.
    return fleet_reaches_shore(world, nation, location)


# S14G-17 (Pre-Deploy S14h part 2, October 26, 2026): the Admiralty readied a
# corps at Moravia (turn 10) and asked for a march when the follow had carried
# it to Dresden (turn 11) with NO reason printed either time - one rule, and
# nothing said why a province qualified or failed. The WHY, in the rule's own
# terms, beside the rule: the ready line, the failed term, the chips and the
# region panel's landing rows all read `embark_reason`.
SHORE_SEARCH_DEPTH = 12   # provinces walked looking for the nearest shore


def nearest_embark_shore(world, nation: str, location, yards=None
                         ) -> Optional[Tuple[int, str]]:
    """`(provinces, name)` of the nearest province, walked by LAND from
    `location`, where `_embark_at` holds - the nearest yard or foreign/
    across-the-water coast - or None within `SHORE_SEARCH_DEPTH`. A level-by-
    level walk (a sea link is a crossing, not a road); the first level with a
    shore wins, and among its shores ours comes before a friend's, a friend's
    before the enemy's, then the alphabetically-first name, so the reply is
    deterministic. Bounded by the depth, never a scan of the world.

    Row FUN, S16 (FUN5-80, December 15, 2026): the walk keeps to roads the
    corps may MARCH. It followed every land road, so from Lorraine in the
    1805 opening it named Oldenburg — Hanover's, at peace, a province France
    may not enter — and every landing's hover ended "march one there". A
    province whose holder `nation` may not enter (`can_enter_territory`, the
    movement seams' own rule, asked for a corps standing at `location`) is
    neither named nor walked through, and a strait closed to `nation` (the
    crossing gate) is no road; the count is the marches of the road found."""
    if yards is None:
        yards = controlled_dockyards(world, nation)
    start = world.regions.get(location)
    if start is None:
        return None
    from backend.game_logic.diplomacy import can_enter_territory
    may_enter: Dict[Optional[str], bool] = {}   # per holder: one asking a walk

    def _open_to_us(province: str) -> bool:
        holder = _controller(world, province)
        if holder not in may_enter:
            may_enter[holder] = bool(can_enter_territory(
                world, nation, holder, mover_location=location))
        return may_enter[holder]

    def _whose(province: str) -> int:
        """Among shores equally near: ours first, then a friend's, then the
        enemy's (from Lorraine two French yards and Austrian Carniola all
        stand four marches off — the answer is a yard, not a battle)."""
        holder = _controller(world, province)
        if holder == nation:
            return 0
        return 2 if (holder and world.is_at_war(nation, holder)) else 1

    seen = {location}
    frontier = [location]
    for steps in range(1, SHORE_SEARCH_DEPTH + 1):
        found = []
        nxt = []
        for here in frontier:
            for adj in sorted(getattr(world.regions.get(here), "adjacent_regions", []) or []):
                if adj in seen or adj not in world.regions:
                    continue
                if is_sea_link(world, here, adj):
                    continue
                if not _open_to_us(adj):
                    continue          # FUN5-80: soil he may not enter
                if _seas.is_strait(world, here, adj) and not crossing_allowed(
                        world, nation, here, adj):
                    continue          # FUN5-80: a closed strait is no road
                seen.add(adj)
                nxt.append(adj)
                if _embark_at(world, nation, adj, yards):
                    found.append(adj)
        if found:
            return steps, min(found, key=lambda p: (_whose(p), p))
        frontier = nxt
        if not frontier:
            break
    return None


def _shore_holder_words(world, nation: str, holder) -> str:
    """Whose shore a foreign beach is, in the one phrase the Admiralty uses."""
    if not holder:
        return "an unheld shore"
    if holder == nation:
        return "our own shore across the water"
    if world.is_at_war(nation, holder):
        return "an enemy shore"
    if world.get_diplomatic_state(nation, holder) in _POOLING_STATES:
        return "an allied shore"
    if getattr(world, "vassals", None) and world.vassals.get(holder, {}).get(
            "lord") == nation:
        return "a client's shore"
    return "a neutral shore"


def embark_reason(world, marshal, yards=None) -> str:
    """S14G-17: WHY `embark_position_ok` says what it says - one clause, the
    same rule in words. A corps that may embark reads where it stands ("a
    dockyard of ours", "an allied shore", "an enemy shore", "our own shore
    across the water", "a neutral shore"); one that may not reads what is
    wrong and the nearest remedy ("inland; nearest shore 2 provinces
    (Moravia)", "home soil, not a yard; nearest shore 3 provinces (Normandy)").
    The map is stylised (DEF-8): an Adriatic reaching inland is a shore here,
    so the clause is the rule's own word, not a geography lesson."""
    location = getattr(marshal, "location", None)
    nation = marshal.nation
    if yards is None:
        yards = controlled_dockyards(world, nation)
    if location in yards:
        return "a dockyard of ours"
    if embark_position_ok(world, marshal, yards):
        return _shore_holder_words(world, nation, _controller(world, location))
    region = world.regions.get(location)
    coastal = bool(region is not None and getattr(region, "is_coastal", False))
    head = "home soil, not a yard" if coastal else "inland"
    if coastal and not on_home_soil(world, nation, location):
        # Row FUN, FUN-5: a foreign shore on a sea our ships do not sail.
        _seas_here = " or ".join(_seas.sea_name(s) for s in
                                 (_landing_seas(world, location) or ()))
        head = f"a shore of {_seas_here}, which our ships do not sail"
    near = nearest_embark_shore(world, nation, location, yards)
    if near is None:
        return f"{head}; no shore within reach"
    steps, shore = near
    return f"{head}; nearest shore {_plural(int(steps), 'province')} ({shore})"


def corps_embark_reasons(world, corps, yards=None) -> str:
    """S14G-17: `embark_reason` for several corps, those that stand together
    named together - "Ney and Davout at Dresden — inland; nearest shore 2
    provinces (Moravia)"; groups joined with "; "."""
    groups: Dict[Tuple[str, str], List[str]] = {}
    for m in corps:
        groups.setdefault((str(m.location), embark_reason(world, m, yards)),
                          []).append(m.name)
    out = []
    for (location, why), names in groups.items():
        who = (names[0] if len(names) == 1
               else ", ".join(names[:-1]) + " and " + names[-1])
        out.append(f"{who} at {location} — {why}")
    return "; ".join(out)


# S14G-17: "the Emperor does not sail" was a sentence in the counsel
# (FA-D16, ruling (a): the lift counsel never names the sovereign) while the
# Admiralty's ready list and landing chips went on offering him. ONE
# predicate and ONE sentence, read by the counsel (`_small_corps`,
# `no_small_corps_line`, `over_lift_refusal`) AND by every list and chip that
# OFFERS a corps (the ready list, the landing options, the blocked reasons).
def sovereign_stays(marshal) -> bool:
    """True of the man the Admiralty never offers to the transports - the
    sovereign (FA-D16)."""
    return bool(getattr(marshal, "is_sovereign", False))


def sovereign_stays_line(marshal) -> str:
    """"Napoleon does not sail — the Emperor stays with the army." (no
    full stop: callers join it)."""
    return f"{marshal.name} does not sail — the Emperor stays with the army"


def sovereign_left_out_line(world, nation: str, yards=None) -> str:
    """The sentence above, once, when the sovereign stands where the rule
    would let a corps embark and under the lift (so he would have been
    offered) - "" otherwise."""
    if yards is None:
        yards = controlled_dockyards(world, nation)
    for m in world.get_marshals_by_nation(nation):
        if (sovereign_stays(m) and 0 < int(m.strength) <= EXPEDITION_MAX_TROOPS
                and embark_position_ok(world, m, yards)):
            return sovereign_stays_line(m)
    return ""


# ═══════════════════════════════════════════════════════════════════════════
# THE NAVAL YARD (SR-5b / NV-D9 — a site, never a rate)
# ═══════════════════════════════════════════════════════════════════════════

_MOORINGS_CACHE: Optional[frozenset] = None


def mooring_provinces(world) -> frozenset:
    """Provinces the painted map gives open water to moor at — the registry
    `port_anchor` (NUI-2, `tools/gen_port_anchors.py`). The SAME test the
    scenario validator puts to an authored yard (`modding/validator.py`,
    the NUI-2 mooring check), so a yard raised in play stands where an
    authored one could. Empty off the Europe registry world (the legacy
    fixture has no naval layer and no anchors)."""
    global _MOORINGS_CACHE
    if getattr(world, "sovereign_map", "legacy") != "europe":
        return frozenset()
    if _MOORINGS_CACHE is None:
        try:
            from backend.models.region import _load_europe_registry
            _MOORINGS_CACHE = frozenset(
                entry.get("name")
                for entry in _load_europe_registry()["regions"].values()
                if "port_anchor" in entry)
        except Exception as exc:
            _errors.report(exc, "naval.mooring_provinces: import backend.models.region")
            return frozenset()
    return _MOORINGS_CACHE


def raised_yards(world, nation: str) -> List[str]:
    """The yards this court has raised or is raising, in provinces it holds —
    a standing work (damaged or not) or one under construction. The count
    `NAVAL_YARD_MAX_PER_NATION` caps. Read off the court's OWN provinces
    (`get_nation_regions`, cached per turn — GR8), never a map scan."""
    out: List[str] = []
    for name in world.get_nation_regions(nation):
        region = world.regions.get(name)
        if region is None:
            continue
        rising = (region.building_under_construction or {}).get("type")
        if (rising == NAVAL_YARD_BUILDING
                or region.has_building(NAVAL_YARD_BUILDING,
                                       functional_only=False)):
            out.append(name)
    return sorted(out)


def naval_yard_site_refusal(world, region, nation: str) -> str:
    """Why `region` cannot take a naval yard for `nation` — "" when the SITE
    is lawful. ONE source for the build gate (`region.can_build`, which the
    executor, the counsel, the desk and the region panel all read) and the
    AI rung. The ordinary works' gates (a slot, stability, gold, a work
    already rising) follow it inside `can_build`."""
    name = getattr(region, "name", "")
    if not has_naval_layer(world):
        return "This campaign has no naval theatre, Sire."
    if get_fleet(world, nation) is None:
        # NV-0's ruling of record: a court with no navies row has no
        # admiralty, no cadres and no seamen — a yard would build nothing.
        return ("We keep no naval establishment, Sire — a yard needs an "
                "admiralty and seamen to answer to it.")
    if name not in mooring_provinces(world):
        return (f"{name} has no anchorage — a yard needs open water to "
                f"moor at.")
    if name in all_dockyard_provinces(world):
        return f"{name} is already a dockyard."
    held = raised_yards(world, nation)
    if (len(held) >= NAVAL_YARD_MAX_PER_NATION
            and not region.has_building(NAVAL_YARD_BUILDING,
                                        functional_only=False)):
        return (f"We have raised our {NAVAL_YARD_MAX_PER_NATION} yards "
                f"({', '.join(held)}) — a court raises no more than "
                f"{NAVAL_YARD_MAX_PER_NATION}.")
    return ""


def register_built_yard(world, province: str, nation: str) -> bool:
    """A finished yard joins its builder's fleet record (`built_dockyards`,
    which rides the record through every save verbatim). A province can be
    one court's yard only, so a rebuilt yard leaves any earlier builder's
    list. Returns False when the controller keeps no fleet record — the
    work then stands as a plain building and builds nothing (the site gate
    refuses to START one in that case; this covers a province that changed
    hands by treaty while the work was rising)."""
    rec = get_fleet(world, nation)
    if rec is None:
        return False
    for other, orec in get_fleets(world).items():
        if other == META_KEY or not isinstance(orec, dict):
            continue
        built = orec.get("built_dockyards")
        if other != nation and isinstance(built, list) and province in built:
            orec["built_dockyards"] = [p for p in built if p != province]
    built = list(rec.get("built_dockyards") or [])
    if province not in built:
        built.append(province)
    rec["built_dockyards"] = built
    return True


def naval_yard_sites(world, nation: str) -> List[Tuple[str, str]]:
    """Every province of ours that could take a yard, as (province,
    refusal) — refusal "" where `can_build` would start the work now. The
    lawful sites first, then by income (the richest port is the natural
    yard), then by name. Read off our OWN provinces (GR8)."""
    if get_fleet(world, nation) is None:
        return []
    out: List[Tuple[int, int, str, str]] = []
    for name in world.get_nation_regions(nation):
        region = world.regions.get(name)
        terms = naval_yard_terms(world, region, nation)
        if terms is None:
            continue
        refusal = str(terms["refusal"])
        out.append((0 if not refusal else 1,
                    -int(getattr(region, "income_value", 0) or 0),
                    name, refusal))
    out.sort()
    return [(name, refusal) for _lawful, _inc, name, refusal in out]


def yard_road_clause(world, nation: str) -> str:
    """The honest tail for "we hold no yard": where one may be raised and
    for what, or "" when no province of ours could take one. SR-5b / NV-D9
    made the Admiralty's old "take or build one" true — this names the
    build half."""
    sites = naval_yard_sites(world, nation)
    if not sites:
        return ""
    from backend.models.region import BUILDING_TYPES
    spec = BUILDING_TYPES[NAVAL_YARD_BUILDING]
    name, refusal = sites[0]
    head = (f"a naval yard may be raised at {name} "
            f"({int(spec['gold_cost']):,}g, {int(spec['build_time'])} turns)")
    return head if not refusal else f"{head} — not yet: {refusal}"


def naval_yard_terms(world, region, nation: str) -> Optional[Dict]:
    """The region panel's naval-yard chip — None when the province is no
    candidate SITE (no anchorage, no admiralty, already a yard, not ours),
    else the price and the executor's own verdict (`can_build`): an empty
    `refusal` is a chip that builds, a non-empty one says why it does not
    (the §11.6 honest idiom). Figures from BUILDING_TYPES, never copied."""
    if region is None:
        return None
    if getattr(region, "controller", None) != nation:
        return None
    from backend.models.region import BUILDING_TYPES, can_build
    spec = BUILDING_TYPES[NAVAL_YARD_BUILDING]
    # A town can never take a work (0 slots), so it is no SITE at all — the
    # panel hides its build row there for every other work too.
    if (not has_naval_layer(world) or get_fleet(world, nation) is None
            or region.region_type not in spec["allowed_in"]
            or region.name not in mooring_provinces(world)
            or region.name in all_dockyard_provinces(world)):
        return None
    ok, refusal, _remedy = can_build(world, region, NAVAL_YARD_BUILDING, nation)
    return {
        "cost": int(spec["gold_cost"]),
        "turns": int(spec["build_time"]),
        "refusal": "" if ok else str(refusal),
        "raised": len(raised_yards(world, nation)),
        "cap": int(NAVAL_YARD_MAX_PER_NATION),
    }


def yard_way_on(world, nation: str, sea: Optional[str]) -> str:
    """Row FUN, S16 (December 16, 2026 — the user: "assure ships have ui for
    all actions"; his play: "how do you move navy to strait"): how a yard of
    `nation`'s OWN puts its fleet on `sea`, as the clause a closed strait's
    ways through and a closed voyage's remedy both carry — "" when there is
    none. A fleet sails every sea where its court holds a dockyard, and both
    sentences said only "take a dockyard on the Baltic": the yard we may
    raise ourselves was on the site's own province panel and nowhere else.

      "repair the naval yard at Hanover"                     ours stands there damaged
      "wait for the naval yard rising at Hanover (2 turns)"   ours is rising there
      "raise a naval yard at Hanover (1,200 gold, 4 turns)"   a province of ours could take one

    The site is lawful as a SITE (`naval_yard_site_refusal`: an anchorage, no
    yard there, under the two-per-court cap). The works' own gates — the
    treasury, a slot — are the button's to say (`naval_yard_chips`)."""
    if not sea or get_fleet(world, nation) is None:
        return ""
    for name in raised_yards(world, nation):
        if sea not in _seas.seas_of_province(world, name):
            continue
        rising = world.regions[name].building_under_construction or {}
        if rising.get("type") == NAVAL_YARD_BUILDING:
            left = int(rising.get("turns_remaining", 0) or 0)
            return f"wait for the naval yard rising at {name} ({_plural(left, 'turn')})"
        if not _yard_stands(world, name):
            return f"repair the naval yard at {name}"
    from backend.models.region import BUILDING_TYPES
    spec = BUILDING_TYPES[NAVAL_YARD_BUILDING]
    for name, _refusal in naval_yard_sites(world, nation):
        if (sea in _seas.seas_of_province(world, name)
                and not naval_yard_site_refusal(world, world.regions.get(name), nation)):
            return (f"raise a naval yard at {name} ({int(spec['gold_cost']):,} gold, "
                    f"{_plural(int(spec['build_time']), 'turn')})")
    return ""


def naval_yard_chips(world, nation: str, limit: int = 2) -> List[Dict]:
    """Row FUN, S16 (December 16, 2026 — the user: "assure ships have ui for
    all actions"): the buttons that raise a naval yard, for THE ADMIRALTY.

    The yard was offered there only while a court held NO yard at all (the
    expedition's road, SR-5b). Once it held one the order lived on the site's
    own province panel and nowhere else — yet a yard on a sea our fleet does
    not sail is the one way, short of conquest, to make it count there.

    With no yard held: the ONE button the expedition's road has always shown
    (the best site, `naval_yard_sites`), unchanged. With a yard held, up to
    `limit`: the best site on a sea the fleet does not sail yet, then the best
    site on a sea it does — each saying what the yard would give. A site
    whose yard is already rising or standing is no offer. A button that
    cannot build says why in the executor's own words (`can_build`); a second
    button that cannot build is left out (one locked row says the order
    exists and why not today). A greyed button shows its reason and never its
    note (`strategic_ledger.gd` `_chip_row`), so the reason carries the sea."""
    sites = naval_yard_sites(world, nation)
    if not sites or limit <= 0:
        return []
    from backend.models.region import BUILDING_TYPES
    spec = BUILDING_TYPES[NAVAL_YARD_BUILDING]
    cost, turns = int(spec["gold_cost"]), int(spec["build_time"])
    first_yard = not controlled_dockyards(world, nation)
    sailed = _seas.fleet_seas(world, nation)

    def gained(site: str) -> List[str]:
        """The seas a yard at `site` would put the fleet on, that it does
        not sail today."""
        return [s for s in _seas.seas_of_province(world, site) if s not in sailed]

    if first_yard:
        picks = sites[:1]
    else:
        raised = set(raised_yards(world, nation))
        offered = [(name, refusal) for name, refusal in sites if name not in raised]
        new_sea = next((row for row in offered if gained(row[0])), None)
        same_sea = next((row for row in offered if not gained(row[0])), None)
        picks = [row for row in (new_sea, same_sea) if row is not None]
    chips: List[Dict] = []
    for site, refusal in picks[:limit]:
        if chips and refusal:
            break
        would = ""   # what a yard there would give, for a button that cannot build today
        if first_yard:
            note = f"{turns} turns — then keels may be laid down and a corps embark there"
        elif gained(site):
            new = _seas.seas_listed(gained(site))
            note = (f"{turns} turns — then our fleet counts on {new} too, and a corps "
                    f"may embark there")
            would = f"A yard there would put our fleet on {new} too."
        else:
            shore = _seas.seas_listed(_seas.seas_of_province(world, site))
            sails = f" (our fleet sails {shore} already)" if shore else ""
            note = f"{turns} turns — then a corps may embark there{sails}"
            would = f"A yard there would be one more place for a corps to embark{sails}."
        reason = refusal
        if (refusal and would
                and not naval_yard_site_refusal(world, world.regions.get(site), nation)):
            reason = f"{refusal if refusal[-1:] in '.!?' else refusal + '.'} {would}"
        chips.append({
            "command": f"build naval yard in {site}",
            "label": f"Raise a naval yard at {site} ({cost:,}g)",
            "enabled": not refusal,
            "reason": reason,
            # S14G-29: the verb's price, from the table (an administrative act).
            "cost_note": ap_cost_note(world, "build"),
            "note": note if not refusal else "",
        })
    return chips


# ═══════════════════════════════════════════════════════════════════════════
# THE BLOCKADE (§4.2 — consequence 2)
# ═══════════════════════════════════════════════════════════════════════════

def blockader_against(world, target: str) -> Tuple[Optional[str], float]:
    """The strongest at-war enemy fleet in blockade mode pinning `target`
    (untargeted posture, v1.0.3 — the simultaneous watch), with its pooled
    coverage. Returns (None, 0.0) when nobody qualifies on the ratio.

    Blockade requires the target to have authored naval presence (a fleet or
    a ports row) — a landlocked court with no entry cannot be blockaded
    (spec-gap ruling recorded in the NV-1 landing record)."""
    target_rec = get_fleet(world, target)
    if target_rec is None:
        return None, 0.0
    own_eff = effective_strength(target_rec)
    best_nation, best_cov = None, 0.0
    for nation, rec in iter_fleets(world):
        if nation == target or rec.get("posture") != "blockade":
            continue
        if not world.is_at_war(nation, target):
            continue
        coverage = combined_effective(world, nation, target,
                                      match_posture="blockade")
        if coverage >= BLOCKADE_RATIO * own_eff and coverage > best_cov:
            best_nation, best_cov = nation, coverage
    return best_nation, best_cov


def blockade_watch(world, target: str) -> float:
    """Row FUN, S16 (FUN5-81): the greatest pooled strength any at-war fleet
    in blockade posture brings against `target` — `blockader_against`'s own
    figure, without its ratio test. `target` is blockaded while this is
    BLOCKADE_RATIO times its own fighting strength (`blockade_holds`), so a
    count of how far building is can say when the blockade would lift
    (`seas.building_to_open`). 0.0 when nobody watches, or `target` keeps no
    naval record."""
    if not has_naval_layer(world) or get_fleet(world, target) is None:
        return 0.0
    best = 0.0
    for nation, rec in iter_fleets(world):
        if nation == target or rec.get("posture") != "blockade":
            continue
        if not world.is_at_war(nation, target):
            continue
        best = max(best, combined_effective(world, nation, target,
                                            match_posture="blockade"))
    return best


def blockade_holds(watch: float, own_effective: float) -> bool:
    """`blockader_against`'s ratio test on `blockade_watch`'s figure: the
    watch pins a fleet of `own_effective` fighting strength."""
    return watch > 0 and watch >= BLOCKADE_RATIO * own_effective


def is_blockaded(world, nation: str) -> bool:
    if not has_naval_layer(world):
        return False
    return blockader_against(world, nation)[0] is not None


def blockaded_nations(world) -> List[str]:
    """Every naval-present nation currently under blockade (sorted)."""
    if not has_naval_layer(world):
        return []
    out = []
    for nation in get_fleets(world):
        if nation == META_KEY:
            continue
        if is_blockaded(world, nation):
            out.append(nation)
    return sorted(out)


def blockade_forecast(world, actor: str) -> Dict[str, Any]:
    """WO-14 (row WO slice 6): who a blockade by `actor` ACTUALLY closes,
    who it cannot reach, and by how much — the ONE source both producers
    read.

    Both the executor's order message and the Admiralty chip used to build
    their "currently:"/"closes" set as *every at-war court with a `navies`
    row*, never intersected with the pin predicate. Measured on the 1805
    boot, France's order named Austria, Britain and Russia; Britain is not
    pinnable by anyone on that board (her threshold is 125.0 against
    France's 31.5) and the message promised it anyway.

    PURE, and deliberately so — it never touches `posture`. That is what
    lets the executor call it after the flip to state a present fact and
    the chip call it while still on `guard` to forecast one, without the
    chip having to mutate the world or read `blockaded_nations()`, which
    at that moment returns the courts BRITAIN is pinning, France among
    them (spec §3 slice 6, correction 2).

    A partner only pools into coverage if it is ALREADY on blockade
    (`match_posture`), which is the same rule `blockader_against` applies
    — so the forecast cannot promise an ally's sail that will not sail.
    """
    closes: List[Dict[str, Any]] = []
    beyond: List[Dict[str, Any]] = []
    for target in world.get_nations_at_war_with(actor):
        rec = get_fleet(world, target)
        if rec is None:
            continue          # no naval entry: not blockadable at all
        needed = BLOCKADE_RATIO * effective_strength(rec)
        ours = combined_effective(world, actor, target,
                                  match_posture="blockade")
        row = {"nation": target, "ours": round(ours, 1),
               "needed": round(needed, 1)}
        # Classify on the raw values (that is what the predicate does), but
        # never RENDER two identical numbers either side of "where … is
        # needed" — a sentence the player cannot act on. Reachable at 26
        # sail / readiness 97 against our 31.5, and 1 decimal is not always
        # enough (31.5 vs 31.525), so precision escalates until the pair
        # separates and the copy says "a hair" when it cannot.
        row["render"] = None
        for _dp in (0, 1, 2):
            _pair = (f"{ours:.{_dp}f}", f"{needed:.{_dp}f}")
            if _pair[0] != _pair[1]:
                row["render"] = _pair
                break
        row["hair"] = row["render"] is None
        if row["render"] is None:
            row["render"] = (f"{ours:.2f}", f"{needed:.2f}")
        (closes if ours >= needed else beyond).append(row)
    closes.sort(key=lambda r: r["nation"])
    beyond.sort(key=lambda r: r["nation"])
    return {
        "closes": closes,
        "beyond_reach": beyond,
        # The inverted-drill root: a blockading fleet that is ITSELF
        # blockaded still rots (`_readiness_tick` short-circuits on the
        # blockaded arm before any posture credit). At the 1805 boot the
        # speaker of the old drill boast is the only French fleet on the
        # board, and it is the one rotting.
        "self_blockaded_by": blockader_against(world, actor)[0],
    }


def posture_phrase(world, nation: str) -> str:
    """DDB-61 (Pre-Deploy S13b part 4): the fleet's station in ONE phrase,
    honest about a blockade on her. A blockaded fleet may still take the
    blockade posture, and the war banner printed "on blockade (UNDER
    BLOCKADE — pinned in port)" — she stands out to sea and is pinned in port
    at once (the sea #10). Read by the war banner and the posture order."""
    from backend.display_names import display_nation
    rec = get_fleet(world, nation) or {}
    posture = str(rec.get("posture", "guard"))
    pinner = blockader_against(world, nation)[0] if is_blockaded(world, nation) else None
    if posture == "blockade":
        if pinner:
            return (f"ordered to blockade stations — {display_nation(pinner)} "
                    f"still pins her in port")
        return "on blockade"
    if pinner:
        return f"guarding home waters — pinned in port by {display_nation(pinner)}"
    return "guarding home waters"


def _name_list(nations: List[str]) -> str:
    """Player-facing join, through the R7 display chokepoint. Producer 2
    got this at NV-9 and producer 1 never did, so the order message could
    render `closes KingdomOfItaly` the moment Italy entered the war."""
    from backend.display_names import display_nation
    shown = [display_nation(n) for n in nations]
    if not shown:
        return ""
    if len(shown) == 1:
        return shown[0]
    return ", ".join(shown[:-1]) + " and " + shown[-1]


def release_clause(world, released: List[str]) -> str:
    """WO slice 6 review: the guard arm told a fleetless court its crews
    would recover.

    The slice's own record identifies this inversion — "Austria having no
    ships to rot" — and then the mirror arm written by the same slice
    reproduced it: `"Austria is released, and their crews will begin to
    recover"` for a court whose authored row is ships-0. Her real relief
    is the 175g/turn of trade, which went unmentioned. Split on whether
    there are crews at all.
    """
    with_crews, ports_only = [], []
    for nation in released:
        rec = get_fleet(world, nation)
        (with_crews if rec and effective_strength(rec) > 0
         else ports_only).append(nation)
    parts = []
    if with_crews:
        parts.append(f"{_name_list(with_crews)} "
                     f"{'is' if len(with_crews) == 1 else 'are'} released, "
                     f"and {'her' if len(with_crews) == 1 else 'their'} "
                     f"crews will begin to recover.")
    if ports_only:
        parts.append(f"{_name_list(ports_only)} "
                     f"{'has' if len(ports_only) == 1 else 'have'} no fleet "
                     f"to recover, but {'her' if len(ports_only) == 1 else 'their'} "
                     f"trade reopens.")
    return " ".join(parts)


def blockade_forecast_sentence(world, actor: str) -> str:
    """The honest blockade sentence, shared by the order message, the
    Admiralty chip note and `help`. States what closes, what does not and
    by what margin, and never claims a drill the mechanic does not grant.
    """
    fc = blockade_forecast(world, actor)
    parts: List[str] = []
    if fc["closes"]:
        _n = len(fc["closes"])
        _poss = "her" if _n == 1 else "their"
        _cut = "halved"
        if getattr(world, "reforms", None):
            from backend.game_logic.reforms import blockade_denial_factor
            _f = blockade_denial_factor(world, actor)
            if _f != 1.0:
                # T0-D (GR-50): the ONE source of the figure (RF-4a), never a
                # second copy of its arithmetic.
                _cut = f"cut by {blockade_cut_percent(_f)}%"
        parts.append(
            f"{_name_list([r['nation'] for r in fc['closes']])} "
            f"{'is' if _n == 1 else 'are'} closed — {_poss} "
            f"ports watched and {_poss} trade {_cut}.")
    else:
        parts.append("No enemy port is closed by it.")
    for row in fc["beyond_reach"]:
        _ours_s, _need_s = row["render"]
        if row.get("hair"):
            parts.append(
                f"{_name_list([row['nation']])} is beyond our reach by a "
                f"hair: a fighting strength of {_ours_s} against her, and it is "
                f"not quite enough.")
        else:
            parts.append(
                f"{_name_list([row['nation']])} is beyond our reach: "
                f"a fighting strength of {_ours_s} against her, where "
                f"{_need_s} is needed.")
    if fc["self_blockaded_by"]:
        parts.append(
            f"And we are blockaded ourselves — "
            f"{_name_list([fc['self_blockaded_by']])} stands off our coast, "
            f"so our own crews go on rotting at anchor whatever station we "
            f"take.")
    return " ".join(parts)


def _garrison_detachment_size() -> int:
    """The executor's own constant, read not copied — the over-lift copy
    and the Admiralty term both quote it, and a divergence between the
    quoted figure and the applied one is the CA9 through-line exactly."""
    from backend.commands.economy_executor import EconomyExecutor
    return int(EconomyExecutor.GARRISON_DETACHMENT_SIZE)


class _LazyInt:
    """Resolves `GARRISON_DETACHMENT_SIZE` at render time, not import time.

    The review round corrected this docstring: there is NO import cycle to
    break — `economy_executor` does not import `naval` at any level. The
    real reason is ordering, `naval` being imported early enough that a
    module-level executor import is a needless coupling. `__str__` is
    defined because without it `str(_GARRISON_DETACHMENT)` would ship a
    repr into Admiralty copy with nothing able to notice; `__int__` had no
    caller and is kept for the same reason, as a total interface rather
    than a partial one."""

    def __format__(self, spec):
        return format(_garrison_detachment_size(), spec)

    def __str__(self):
        return f"{_garrison_detachment_size():,}"

    def __int__(self):
        return _garrison_detachment_size()


_GARRISON_DETACHMENT = _LazyInt()


def over_lift_refusal(world, marshal) -> str:
    """WO slice 6: the refusal a corps too big for the transports gets.

    It used to read "Detach the excess first ('X, garrison 15,000 men
    here')". Measured on the 1805 boot, that advice is illegal for every
    French marshal on every province:

      * `garrison` detaches a FIXED `GARRISON_DETACHMENT_SIZE` (3,000) —
        it cannot take the quoted amount, whatever the amount is;
      * `GARRISON_MAX_PER_NATION` is 3 and France holds exactly 3 at boot
        (Paris, Normandy, Flanders), so the verb refuses everywhere; and
      * on unheld soil — the beachhead case — it refuses outright.

    `garrison` is the only verb in `VALID_ACTIONS` that reduces a
    marshal's strength, so for a 30,000-man corps there is frequently NO
    road at all, and the honest sentence says so rather than sending the
    player at a wall. The arithmetic quoted here is stated, never
    promised: it names the fixed detachment and the live garrison count,
    both facts, instead of predicting a gate it does not own.
    """
    from backend.commands.economy_executor import EconomyExecutor
    lift = EXPEDITION_MAX_TROOPS
    troops = int(marshal.strength)
    excess = troops - lift
    held = sum(1 for r in world.get_nation_regions(marshal.nation)
               if world.regions[r].garrison_strength > 0)
    cap = EconomyExecutor.GARRISON_MAX_PER_NATION
    detach = EconomyExecutor.GARRISON_DETACHMENT_SIZE
    # Is there another corps that COULD sail? Named, because "send a
    # smaller corps" is only advice if one exists.
    # FA-D16 (slice 17, Phase 2): the Emperor is never the counsel — at
    # boot every French corps but his Guard is over the lift, so the only
    # expedition advice a player got was to ship Napoleon to Ireland.
    under_lift = sorted(
        (m for m in world.get_marshals_by_nation(marshal.nation)
         if m.name != marshal.name and 0 < int(m.strength) <= lift),
        key=lambda m: -int(m.strength))
    # S14G-17: the ONE predicate (`sovereign_stays`) the offers read too.
    eligible = [m for m in under_lift if not sovereign_stays(m)]
    sovereign_only = [m for m in under_lift if m not in eligible]
    parts = [f"The transports lift {lift:,} men; {marshal.name} commands "
             f"{troops:,} — {excess:,} too many."]
    need = -(-excess // detach)              # ceil
    room = cap - held
    # The gate itself, never a copy of it — the review round caught the
    # first cut reading the nation-wide count ALONE, so it promised a
    # detachment on soil we do not control (the beachhead, the one place
    # this refusal is reachable from foreign ground) and on a province that
    # already held a garrison. Measured both.
    here_refuses = EconomyExecutor.garrison_refusal_probe(world, marshal)
    _promised = False
    if held >= cap:
        # The nation-wide fact reads better as arithmetic than as the
        # staff's own refusal line, which is Berthier's voice and would sit
        # oddly quoted inside the Admiralty's.
        parts.append(
            f"He cannot be lightened: a garrison detaches a fixed "
            f"{detach:,}, and we already hold our {cap} "
            f"({held} of {cap} in all).")
    elif here_refuses is not None:
        parts.append(
            f"He cannot be lightened where he stands. {here_refuses} "
            f"A garrison detaches a fixed {detach:,} in any case.")
    elif need <= room:
        parts.append(
            f"Detaching {need} garrison{'s' if need > 1 else ''} of "
            f"{detach:,} would bring him under the lift — we have "
            f"{room} of our {cap} still free.")
        _promised = True
    else:
        parts.append(
            f"He cannot be lightened: a garrison detaches a fixed "
            f"{detach:,}, so it would take {need} of them and only "
            f"{room} of our {cap} remain.")
    if eligible:
        best = eligible[0]
        parts.append(f"Send a corps of {lift:,} or fewer instead — "
                     f"{best.name} stands at {int(best.strength):,}.")
    elif sovereign_only:
        # FA-D16: the Guard IS under the lift — say why it is not offered
        # rather than pretend no corps is.
        parts.append(f"Only {sovereign_only[0].name}'s Guard is under the lift, and the "
                     f"Emperor does not sail on an expedition.")
    elif not _promised:
        # Gated on the promise arm: without this the sentence could read
        # "Detaching 1 garrison would bring him under the lift … No corps
        # of ours is under the lift, so none can sail."
        parts.append(f"No corps of ours is under the lift this turn, so "
                     f"none can sail.")
    road = marshalate_road(world, marshal.nation)
    if road:
        parts.append(road)
    return " ".join(parts)


# FA-D16 (slice 17, Phase 2): the lift counsel excludes the sovereign and
# names the Marshalate's road (a 5,000-man commission); the prior counsel
# named the Emperor.
# NUI-2 (Sept 24, 2026): when no bench marshal is affordable yet, the lift
# counsel still names the cheapest one the gate would pass WITH the gold,
# and his price against the treasury. The prior counsel fell silent —
# measured on the 1805 boot, France holds 800g against a cheapest
# commission of 3,500g, so the one road to an expedition corps was never
# named at the moment the player asked why nothing could sail.


def marshalate_road(world, nation: str) -> str:
    """The historical road to an expedition corps: commission the cheapest
    bench marshal the executor's own gate would pass RIGHT NOW (PT-J4's
    `first_affordable_commission`, never a copy of the rule) — his corps is
    under the lift by construction. When nobody is affordable yet, the
    cheapest man the gate would pass with his price in hand
    (`cheapest_commission_if_funded`) and what the treasury lacks."""
    try:
        from backend.game_logic.recruitment import (
            RECRUIT_MARSHAL_CORPS, cheapest_commission_if_funded,
            first_affordable_commission)
    except Exception as exc:
        _errors.report(exc, "naval.marshalate_road: import backend.game_logic.recruitment")
        return ""
    cand = first_affordable_commission(world, nation)
    if cand:
        name = str(cand.get("name") or cand.get("id") or "")
        cost = int(cand.get("cost", 0) or 0)
        if not name:
            return ""
        return (f"Or commission {name} — {int(RECRUIT_MARSHAL_CORPS):,} men for {cost:,}g, "
                f"under the transports' lift from the day he is raised — and march him to a yard.")
    cand = cheapest_commission_if_funded(world, nation)
    if not cand:
        return ""
    name = str(cand.get("name") or cand.get("id") or "")
    cost = int(cand.get("cost", 0) or 0)
    if not name:
        return ""
    # S14E-X237 / S14E-D19: "we hold N" names the PURSE the commission is
    # gated against (`purse_of`: the player's chest), not the raw coffers
    from backend.game_logic.instruments import owed_suffix, purse_of
    coffers, gold = purse_of(world, nation)
    return (f"Or, when the treasury allows, commission {name} — "
            f"{int(RECRUIT_MARSHAL_CORPS):,} men for {cost:,}g (we hold "
            f"{gold:,}g{owed_suffix(coffers, gold)}), under the transports' lift from the day he is "
            f"raised — and march him to a yard.")


def blockade_trade_loss(world) -> Dict[str, int]:
    """{nation: gold lost to blockade this turn} — the signed "Blockade" Net
    component. Trade income stays FULL at the `calculate_trade_income`
    chokepoint (the EC-W1 Contributions pattern: gross shown, the suspension
    its own line); `process_trade_income` applies full − loss."""
    if not has_naval_layer(world):
        return {}
    from backend.game_logic.diplomacy import calculate_trade_income
    full = calculate_trade_income(world)
    losses: Dict[str, int] = {}
    for nation in blockaded_nations(world):
        gross = int(full.get(nation, 0))
        if gross > 0:
            base = gross - int(gross * BLOCKADE_TRADE_FACTOR)
            # SR-5r RF-2 (REFORMS_SPEC §4 `blockade_denial`): the BLOCKADER's
            # law deepens the loss (the Orders in Council) — here, inside the
            # one function every surface reads, so shown = applied.
            factor = blockade_denial_factor_against(world, nation)
            losses[nation] = (base if factor == 1.0
                              else min(gross, int(round(base * factor))))
    return losses


def blockade_denial_factor_against(world, nation: str) -> float:
    """The multiplier on `nation`'s blockade loss: its blockader's laws."""
    if not getattr(world, "reforms", None):
        return 1.0
    from backend.game_logic.reforms import blockade_denial_factor
    blockader, _coverage = blockader_against(world, nation)
    return blockade_denial_factor(world, blockader) if blockader else 1.0


def blockade_cut_percent(factor: float) -> int:
    """The share of a blockaded court's trade the blockade takes, in percent,
    under a blockade-denial factor (1.0 = halved). ONE source for the phrase
    below and the LAWS tab's effect line (RF-4a)."""
    return min(int(round((1.0 - BLOCKADE_TRADE_FACTOR) * float(factor) * 100)), 100)


def blockade_trade_words(world, nation: str) -> str:
    """What the blockade does to `nation`'s trade, in words — "halved", or
    the deeper cut and the law that made it (T8). ONE phrase for the Board,
    the ledger note, the blockade beat and the campaign log."""
    factor = blockade_denial_factor_against(world, nation)
    if factor == 1.0:
        return "halved"
    share = blockade_cut_percent(factor)
    blockader, _c = blockader_against(world, nation)
    from backend.game_logic.reforms import blockade_denial_terms
    names = " and ".join(n for n, _v in blockade_denial_terms(world, blockader))
    return f"cut by {share}% ({names})" if names else f"cut by {share}%"


def ship_upkeep(world, nation: str) -> int:
    """N3 — 2g/ship/turn AT WAR only ("laid up in ordinary" at peace).
    The signed "Admiralty" Net component."""
    rec = get_fleet(world, nation)
    if not rec:
        return 0
    ships = int(rec.get("ships", 0) or 0)
    if ships <= 0:
        return 0
    if not world.get_nations_at_war_with(nation):
        return 0
    return int(ships * SHIP_UPKEEP_WAR)


# ═══════════════════════════════════════════════════════════════════════════
# THE CONTINENTAL SYSTEM 2.0 (§5.1 — closure, tiers, trade dominance)
# ═══════════════════════════════════════════════════════════════════════════

def trade_dominance_nation(world) -> Optional[str]:
    """The authored trade_dominance holder (Britain on the shipped scenario)
    — GR5: derived from authored data, never a nation literal."""
    # GE-1 E3: a dead court holds no trade dominance (measured: Britain
    # eliminated still read as the dominance holder — the Admiralty kept a
    # Continental System row aimed at a court that no longer existed).
    # Europe worlds; the store itself is untouched (yards, NV-10).
    active = (set(world.get_active_nations())
              if getattr(world, "sandbox_mode", False) else None)
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        if active is not None and nation not in active:
            continue
        if rec.get("trade_dominance"):
            return nation
    return None


def continental_ports_total(world) -> int:
    """Σ authored ports over every non-island navies entry (26 at boot)."""
    total = 0
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        if rec.get("island"):
            continue
        total += int(rec.get("ports", 0) or 0)
    return total


def _decree_counts(world, lord: str) -> bool:
    if not getattr(world, "reforms", None):
        return False
    from backend.game_logic.reforms import decree_counts_every_client
    return decree_counts_every_client(world, lord) is not None


def decree_clients(world, target: str, decree_by: str = "") -> List[str]:
    """T8: the clients whose ports are counted against `target` ONLY by
    their lord's decree (autonomous clients under the Berlin Decree) — the
    same test `closure_against` applies, for the Admiralty's CS line.

    S14c (`docs/EVENTS_SPEC.md` M4): with `decree_by`, read as if THAT lord
    held the decree — the Decree letter's premise and quote ("would shut a
    port") without touching the live law."""
    if not getattr(world, "reforms", None) and not decree_by:
        return []
    from backend.game_logic.vassal import AUTONOMY_PUPPET, AUTONOMY_SATELLITE
    out = []
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or nation == target or not isinstance(rec, dict):
            continue
        if rec.get("island") or int(rec.get("ports", 0) or 0) <= 0:
            continue
        if world.is_at_war(nation, target):
            continue
        vstate = (getattr(world, "vassals", {}) or {}).get(nation) or {}
        lord = vstate.get("lord")
        if (lord and world.is_at_war(lord, target)
                and vstate.get("autonomy", AUTONOMY_SATELLITE)
                not in (AUTONOMY_PUPPET, AUTONOMY_SATELLITE)
                and (lord == decree_by or _decree_counts(world, lord))):
            out.append(nation)
    return out


def _decree_line(world, lord: str, target: str) -> str:
    """"the Berlin Decree counts 2 autonomous clients: Holland and the
    Kingdom of Italy" — or "" when the decree counts none."""
    clients = [c for c in decree_clients(world, target)
               if (getattr(world, "vassals", {}) or {}).get(c, {}).get("lord") == lord]
    if not clients:
        return ""
    from backend.display_names import display_nation
    from backend.game_logic.reforms import decree_counts_every_client
    law = decree_counts_every_client(world, lord) or "the decree"
    names = [display_nation(c) for c in clients]
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return (f"{law[0].upper() + law[1:]} counts {len(names)} autonomous "
            f"client{'s' if len(names) != 1 else ''}: {joined}")


def _members_line(world, target: str) -> str:
    """The courts that keep the Continental System as MEMBERS (the Tilsit
    clause's slice, SCORE_FINISH_SPEC §6.6 item 6) — "Members of the System:
    Austria (2 ports) and Prussia (1 port)" — each with the ports it brings;
    "" when there are none. A member with no continental port is left out
    (it closes nothing)."""
    members = sorted(str(m) for m in
                     (getattr(world, "continental_system_members", []) or []))
    if not members:
        return ""
    from backend.display_names import display_nation
    fleets = get_fleets(world)
    rows = []
    for member in members:
        if member == target:
            continue
        rec = fleets.get(member)
        if not isinstance(rec, dict) or rec.get("island"):
            continue
        ports = int(rec.get("ports", 0) or 0)
        if ports <= 0:
            continue
        rows.append(f"{display_nation(member)} ({ports} port{'s' if ports != 1 else ''})")
    if not rows:
        return ""
    joined = rows[0] if len(rows) == 1 else ", ".join(rows[:-1]) + " and " + rows[-1]
    return f"Members of the System: {joined}"


def closure_against(world, target: str) -> float:
    """§5.1 closure = Σ ports of (nations at war with `target` + their
    PUPPET/SATELLITE vassals + CS members) ÷ Σ all continental ports.
    Boot fact (pinned): France 4 + Spain 3 + Holland 2 + KingdomOfItaly 1
    = 10 of 26 ≈ 0.385."""
    total = continental_ports_total(world)
    if total <= 0:
        return 0.0
    return closed_ports_against(world, target) / float(total)


def closed_ports_against(world, target: str, extra_members=(), decree_by: str = "",
                         autonomy_as=None) -> int:
    """The closure's numerator: the ports closed against `target` today —
    or, with `extra_members`, as if those courts kept the System too (the
    Tilsit clause's row reads "closes 14 → 15 of 26 ports" off it), or, with
    `decree_by`, as if that lord held the Berlin Decree (S14c, the Decree
    letter's quote), or with `autonomy_as` {court: level}, as if those
    clients stood at that autonomy (S14C-X10, the autonomy plan's line). A
    pure read; `closure_against` is this divided by the Continent's ports."""
    return sum(ports for _nation, ports, closed
               in ports_by_court_against(world, target, extra_members, decree_by=decree_by,
                                         autonomy_as=autonomy_as)
               if closed)


# DDB-58 (Pre-Deploy S13b part 4): the rule, in the Admiralty's one sentence.
PORT_CLOSURE_RULE = ("A court's ports are shut to {target} while it is at war "
                     "with her, keeps the System as a member, is a satellite of "
                     "a lord at war with her, or has its capital held by a "
                     "power at war with her.")


def ports_by_court_against(world, target: str, extra_members=(),
                           decree_by: str = "", autonomy_as=None) -> List[Tuple[str, int, bool]]:
    """DDB-58: every continental court with ports, as (court, ports, closed
    against `target`) — the ONE per-court reading `closed_ports_against`
    sums and the Admiralty's open-courts line lists (the payload counted the
    closed ports and never said which were open, the diplomacy-first #22)."""
    from backend.game_logic.vassal import AUTONOMY_PUPPET, AUTONOMY_SATELLITE
    vassals = getattr(world, "vassals", {}) or {}
    members = set(getattr(world, "continental_system_members", []) or [])
    members |= set(extra_members or ())
    rows: List[Tuple[str, int, bool]] = []
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or nation == target or not isinstance(rec, dict):
            continue
        if rec.get("island"):
            continue
        ports = int(rec.get("ports", 0) or 0)
        if ports <= 0:
            continue
        counted = False
        if world.is_at_war(nation, target):
            counted = True
        elif nation in members:
            counted = True
        else:
            vstate = vassals.get(nation) or {}
            lord = vstate.get("lord")
            autonomy = (autonomy_as or {}).get(nation, vstate.get("autonomy", AUTONOMY_SATELLITE))
            if (lord and world.is_at_war(lord, target)
                    and (autonomy
                         in (AUTONOMY_PUPPET, AUTONOMY_SATELLITE)
                         # SR-5r RF-2 (REFORMS_SPEC §4 `cs_closure`): under
                         # the lord's Berlin Decree every client shuts its
                         # ports, whatever its autonomy — read LAST so an
                         # unreformed board never asks.
                         or lord == decree_by
                         or _decree_counts(world, lord))):
                counted = True
            else:
                # NV-10 — THE CONQUERED COAST. Ports are authored per
                # NATION (§3.2 keeps the denominator authored), and until
                # now the numerator read only who a court was AT WAR with
                # — so overrunning a neutral's coastline did nothing to
                # the System. Measured on the scripted A2 drive: France
                # took all four Portuguese provinces by turn 12 and the
                # closure went DOWN. That is backwards, and it is the
                # System's own central act: Napoleon invaded Portugal in
                # 1807 precisely to shut Lisbon to British trade. A
                # court whose CAPITAL is held by a power at war with the
                # target no longer opens its harbours to that target —
                # the conqueror does, and the conqueror is at war.
                capital = world.get_nation_capital(nation)
                region = world.regions.get(capital) if capital else None
                holder = getattr(region, "controller", None)
                if (holder and holder != nation
                        and world.is_at_war(holder, target)):
                    counted = True
        rows.append((nation, ports, counted))
    return rows


def open_ports_line(world, target: str) -> str:
    """DDB-58: "Open to Britain: Denmark (1 port) and Portugal (2 ports)" —
    the courts whose ports `target`'s trade still uses — or "" when none."""
    from backend.display_names import display_nation
    rows = sorted((n, p) for n, p, closed in ports_by_court_against(world, target)
                  if not closed)
    if not rows:
        return ""
    shown = [f"{display_nation(n)} ({p} port{'s' if p != 1 else ''})" for n, p in rows]
    joined = shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]
    return f"Open to {display_nation(target)}: {joined}"


def cs_closure_tier(closure: float) -> int:
    """0..3 — the N11 tier index (the WE add per turn IS the tier)."""
    for threshold, tier in CS_WE_TIERS:
        if closure >= threshold:
            return tier
    return 0


def trade_dominance_income(world, nation: str) -> Optional[int]:
    """The absorbed naval_income (§4.2/§5.1): authored trade_dominance
    × (1 − closure), floor ×0.4 — suspended entirely under blockade.
    None when this nation holds no authored trade_dominance (callers keep
    their legacy arm)."""
    rec = get_fleet(world, nation)
    if not rec or not rec.get("trade_dominance"):
        return None
    if is_blockaded(world, nation):
        return 0
    base = int(rec["trade_dominance"])
    closure = closure_against(world, nation)
    return int(base * max(TRADE_DOMINANCE_FLOOR, 1.0 - closure))


# EB-2 "The Wealth of Nations" (Econ Balance gate, Aug 7 2026 — gate record
# docs/audits/ECON_BALANCE_GATE_2026_08_07.md §3 EB-2): a colonial power's
# overseas trade while AT WAR with the trade-dominance holder — the RN sits
# on the sea lanes (the 1804 frigate seizure, the post-Trafalgar silver
# collapse) — one derived condition, no new state. B8, band 0.0–0.4.
OVERSEAS_WAR_FACTOR = 0.25

# EB-2 save-compat (review [12]): pre-EB-2 Europe saves round-trip fleet
# records without `overseas_income`, so from_dict backfills MISSING keys
# from this map — otherwise an in-flight campaign silently never receives
# the colonial pool. This deliberately DUPLICATES the europe_1805.json
# authored values; the duplication is safe because a drift pin
# (test_econ_balance_eb.py) asserts the two stay equal. France authors
# NONE by design and is absent here too.
# SR-5a (September 28, 2026): Britain 500 -> 1,000 with the ruled balance
# package ("Britain up, France trimmed"). A save written after EB-2 carries
# its own authored figure and keeps it (the key is present, so nothing is
# backfilled); only a pre-EB-2 save missing the key receives the new one.
OVERSEAS_INCOME_BACKFILL = {
    "Britain": 1000,
    "Spain": 250,
    "Holland": 150,
    "Portugal": 150,
}


def overseas_trade_income(world, nation: str) -> int:
    """EB-2: the authored `overseas_income` pool (colonies as a MODIFIER,
    never map objects), modulated by who commands the sea.

    - The trade-dominance holder (Britain): × (1 − closure), floor ×0.4,
      ×0 under blockade — the same rules its trade_dominance obeys. This is
      what gives the Continental System an economic target: closure now
      strangles the pool that funds the paymaster's subsidies.
    - A non-holder colonial power (Spain's silver, the Dutch Indies,
      Brazil): ×0 while blockaded · ×OVERSEAS_WAR_FACTOR while at war with
      the dominance holder · ×1.0 otherwise.

    Its own positive signed "Overseas Trade" Net component — deliberately
    NOT folded invisibly into `income` (the NV-5 decoration lesson).
    Returns 0 when the nation authors no overseas_income (incl. France —
    a design pin: France's "overseas" arm is continental extraction).
    """
    rec = get_fleet(world, nation)
    if not rec:
        return 0
    base = int(rec.get("overseas_income", 0) or 0)
    if base <= 0:
        return 0
    if is_blockaded(world, nation):
        return 0
    holder = trade_dominance_nation(world)
    if holder == nation:
        closure = closure_against(world, nation)
        return int(base * max(TRADE_DOMINANCE_FLOOR, 1.0 - closure))
    if holder and world.is_at_war(nation, holder):
        return int(base * OVERSEAS_WAR_FACTOR)
    return base


# ═══════════════════════════════════════════════════════════════════════════
# THE CROSSING GATE (§4.1 — consequence 1)
# ═══════════════════════════════════════════════════════════════════════════

def _fleet_covers_link(world, nation: str, rec: dict,
                       region_a: str, region_b: str) -> bool:
    """§4.1 coverage: a GUARD fleet covers every sea link touching its own
    nation's provinces; a BLOCKADE fleet covers every link touching the
    provinces of ANY nation its owner is at war with (untargeted)."""
    posture = rec.get("posture", "guard")
    for region_name in (region_a, region_b):
        controller = _controller(world, region_name)
        if not controller:
            continue
        if posture == "guard":
            if controller == nation:
                return True
        else:
            if controller != nation and world.is_at_war(nation, controller):
                return True
    return False


def covering_fleets(world, mover_nation: str,
                    region_a: str, region_b: str,
                    leaving: Any = ()) -> List[Tuple[str, float]]:
    """Hostile fleets covering this link against `mover_nation`, with their
    pooled coverage values (window halving applied — §5.3.4).

    Row FUN, FUN-5 (FUN1-11): on the Europe map a plain road is no crossing
    and no fleet covers it, and a crossing is covered only by the fleets that
    sail its sea (`seas.crossing_sea`) — the Royal Navy, at war with a court
    whose shore touches the Bosphorus, no longer covers a strait of a sea it
    does not sail.

    Row FUN, S16 (FUN5-81): `leaving` — courts read as if at peace with
    `mover_nation` (`peace_that_lifts_voyage`); none covers, none pools."""
    covers: List[Tuple[str, float]] = []
    sea = None
    seas_map = None
    if _seas._on_europe(world):
        if not is_gated_crossing(world, region_a, region_b):
            return covers
        sea = _seas.crossing_sea(world, region_a, region_b)
        if sea is not None and not _seas._counts_everywhere(world):
            seas_map = _seas.fleet_seas_map(world)
    mover_rec = get_fleet(world, mover_nation)
    window_open = bool(mover_rec and int(mover_rec.get("window_turns", 0) or 0) > 0)
    for nation, rec in iter_fleets(world):
        if nation == mover_nation:
            continue
        if not world.is_at_war(nation, mover_nation):
            continue
        if leaving and nation in leaving:
            continue
        if not _seas.sails(world, nation, sea, seas_map):
            continue
        if not _fleet_covers_link(world, nation, rec, region_a, region_b):
            continue
        coverage = combined_effective(world, nation, mover_nation,
                                      match_posture=rec.get("posture"),
                                      sea=sea, seas_map=seas_map, leaving=leaving)
        if window_open:
            coverage *= WINDOW_COVERAGE_FACTOR
        if coverage > 0:
            covers.append((nation, coverage))
    covers.sort(key=lambda item: (-item[1], item[0]))
    return covers


# HC-4a "The Royal Navy's lifeline" (gate §5a).


def shore_supply_state(world, army_nation: str,
                       region_name: str) -> Optional[str]:
    """HC-4a — the naval supply verdict for an AT-WAR army standing on a
    COASTAL province: 'lifeline' | 'strangled' | None.

    The model keeps ONE fleet store and no naval map layer (§12), so
    "the adjacent water" is the abstraction's water: a fleet reaches a
    shore by PROJECTING (blockade posture — the untargeted watch), and
    a side's own pooled fleet runs its convoys in any posture. The
    gate's arms, read literally (presence, not dominance):
      - friendly afloat AND no hostile projecting → 'lifeline'
        (Britain's Lisbon corps eats like a home army);
      - hostile projecting AND NO friendly coverage at all →
        'strangled' (the coast-dominating fleet strains the shore —
        the post-Trafalgar arc);
      - both afloat → contested → None; neither → None — today's
        behavior byte-identically. The 1805 boot is thereby
        boot-neutral for France: the Combined Fleet is outmatched but
        AFLOAT, so the Royal Navy's watch does not yet starve the
        French coast (that takes sinking it).
    ZERO new constants; fleetless worlds return None before any read;
    the caller gates on `region.is_coastal` (authored per province).
    """
    if not has_naval_layer(world):
        return None
    hostile_nation: Optional[str] = None
    hostile_cov = 0.0
    for nation, rec in iter_fleets(world):
        if nation == army_nation or rec.get("posture") != "blockade":
            continue
        if not world.is_at_war(nation, army_nation):
            continue
        cov = combined_effective(world, nation, army_nation,
                                 match_posture="blockade")
        if cov > hostile_cov:
            hostile_nation, hostile_cov = nation, cov
    # The army side's own pooled strength — pooled against the covering
    # enemy when one stands, else against any of the army's war enemies
    # (the pool needs a shared foe to form; the own fleet always counts).
    against = hostile_nation
    if against is None:
        enemies = world.get_nations_at_war_with(army_nation)
        against = enemies[0] if enemies else ""
    friendly = combined_effective(world, army_nation, against) if against \
        else effective_strength(get_fleet(world, army_nation) or {})
    if friendly > 0 and hostile_cov <= 0:
        return "lifeline"
    if hostile_cov > 0 and friendly <= 0:
        return "strangled"
    return None


def is_hostile_shore(world, mover_nation: str, to_region: str) -> bool:
    """NV-4 (§4.1a): is `to_region` held by a court `mover_nation` is at war
    with? The ONE reading of "opposed" — own soil, an ally's soil and a
    neutral's soil are all hosts, and a host is never stormed."""
    holder = _controller(world, to_region)
    if not holder or holder == mover_nation:
        return False
    return bool(world.is_at_war(mover_nation, holder))


def crossing_check(world, mover_nation: str,
                   from_region: str, to_region: str,
                   mover_strength: Optional[int] = None, *,
                   words: bool = True) -> Dict:
    """THE predicate (§4.1) — consulted at every movement seam, both sides
    (GR5). Returns a verdict dict; `allowed` is the only key a gate needs,
    the rest feed the honest refusal and the Crossings verdict line
    (shown = applied):

        {"allowed", "verdict", "coverer", "coverage", "mover_effective",
         "ratio", "floor", "window", "message", "kind", "sea"}

    verdict ∈ open (uncovered) · open_ratio · window · shut · landing.
    `landing` is NV-4's host rule (§4.1a): the water is ours but the far
    shore is enemy country and still watched — an expedition, not a march.
    No dice on ordinary MOVE — a refusal is flat, never a roll.

    Row FUN, FUN-5: `kind` ∈ land · voyage · strait. A strait is judged by
    the strait rule (`seas.strait_verdict`: closed while the enemy holds its
    sea; no ratio, no landing, no posture) and its verdict adds `strait`,
    `commander`, `ours`, `theirs` and `line`; a voyage counts only the fleets
    that sail its `sea`, on both sides. With the seam
    `seas.the_straits_are_crossed_like_rivers` down a strait is judged as a
    voyage.

    Row FUN, S16 (FUN5-81): `words=False` — a gate that reads `allowed` alone
    (`crossing_allowed`, the candidate scans) skips the refusal's ways
    through (whose peace opens it, how far building is): the verdict and
    every figure are the same, only `message` is shorter."""
    result = {
        "allowed": True, "verdict": "open", "coverer": None,
        "coverage": 0.0, "mover_effective": 0.0, "ratio": None,
        "floor": CROSSING_RATIO, "window": False, "message": "",
        "kind": "land", "sea": None,
    }
    if not has_naval_layer(world):
        return result
    strait = _seas.strait_at(world, from_region, to_region)
    if strait is not None and _seas.the_straits_are_crossed_like_rivers():
        return _seas.strait_verdict(world, mover_nation, from_region, to_region, result,
                                    words=words)
    if strait is None and not is_sea_link(world, from_region, to_region):
        return result
    sea = _seas.crossing_sea(world, from_region, to_region)
    result["kind"] = "voyage"
    result["sea"] = sea
    if strait is not None:
        result["strait"] = strait["name"]   # the seam down: a strait judged as a voyage
    covers = covering_fleets(world, mover_nation, from_region, to_region)
    if not covers:
        return result
    coverer, coverage = covers[0]
    mover_rec = get_fleet(world, mover_nation)
    window_open = bool(mover_rec and int(mover_rec.get("window_turns", 0) or 0) > 0)
    mover_eff = combined_effective(world, mover_nation, coverer, sea=sea)
    floor = WINDOW_CROSSING_FLOOR if window_open else CROSSING_RATIO
    ratio = (mover_eff / coverage) if coverage > 0 else float("inf")
    allowed = ratio >= floor
    result.update({
        "allowed": allowed,
        "coverer": coverer,
        "coverage": round(coverage, 1),
        "mover_effective": round(mover_eff, 1),
        "ratio": round(ratio, 2),
        "floor": floor,
        "window": window_open,
    })
    if allowed and not window_open and is_hostile_shore(
            world, mover_nation, to_region):
        # NV-4 the host rule (§4.1a). Sited AFTER the ratio arm so it can
        # only ever change the verdict for a mover who already commands the
        # water — a mover the ratio has already turned back hears the
        # stronger, truer refusal. Uncontested water never reaches here
        # (no covers → early return), so beating the covering fleet
        # outright still opens the shore.
        result["allowed"] = False
        result["verdict"] = "landing"
        holder = _controller(world, to_region)
        from backend.display_names import display_nation_in_sentence
        # Row FUN, FUN-1 (November 25, 2026): plain words, and the two ways
        # that really cross. "Break the fleet that covers the passage" named
        # an order no player has — a sea battle comes only of a landing caught
        # at sea or a diversion that fails — while a diversion's window opens
        # this very crossing (the `window_open` arm above skips the host rule).
        result["message"] = (
            f"{to_region} is enemy coast and "
            f"{_fleet_label(coverer, get_fleet(world, coverer) or {})} still "
            f"watches that water, so an army cannot march ashore there: it "
            f"must land. Put a corps of {EXPEDITION_MAX_TROOPS:,} men or fewer "
            f"into the transports (a landing) — or, if our fleet still has a "
            f"diversion to try, draw theirs off this crossing for a few turns."
            + (f" {display_nation_in_sentence(holder)[:1].upper()}"
               f"{display_nation_in_sentence(holder)[1:]} holds the shore."
               if holder else ""))
    elif allowed:
        result["verdict"] = "window" if window_open else "open_ratio"
    else:
        result["verdict"] = "shut"
        coverer_rec = get_fleet(world, coverer) or {}
        coverer_ships = int(coverer_rec.get("ships", 0) or 0)
        # §2.3: the refusal names the gap and the two real answers. Never a
        # feature reference (§10 standing rule) — present-tense facts only.
        # Row FUN, FUN-5: plain words — the sea named, "fighting strength"
        # for "effective" (ships counted at their readiness).
        water = _seas.sea_name(sea) if sea else "the water"
        # Row FUN, S16 (FUN5-81's sweep): whose peace lifts it, and whether
        # our own fleet sails this sea at all — skipped for a gate that reads
        # `allowed` alone (`words`).
        peace = (peace_that_lifts_voyage(world, mover_nation, from_region, to_region)
                 if words else [])
        ours_sail = (bool(mover_rec) and _seas.sails(world, mover_nation, sea)
                     if words and sea else None)
        # Row FUN, S16: and the yard we may raise ourselves on that sea.
        yard = yard_way_on(world, mover_nation, sea) if ours_sail is False else ""
        remedy = _shut_remedy(mover_strength, sea, peace, ours_sail, yard)
        if words:
            # the ways through alone, for an answer that has already said the
            # crossing's own line (`state_desk._answer_crossing`)
            result["remedy"] = remedy
        result["message"] = (
            f"The crossing from {from_region} to {to_region} is closed: "
            f"{_fleet_label(coverer, coverer_rec)} holds {water} with "
            f"{coverer_ships} ships of the line, fighting strength "
            f"{result['coverage']:.0f} to our {result['mover_effective']:.0f}. "
            + remedy
        )
    return result


def peace_that_lifts_voyage(world, mover_nation: str,
                            from_region: str, to_region: str) -> List[str]:
    """Row FUN, S16 (FUN5-81's sweep): the courts whose peace with
    `mover_nation` lifts a CLOSED voyage, in order — the court whose fleet
    covers it, then whoever would cover it once that court had made peace,
    until the ratio passes or nobody covers it. The gate's own figures with
    the courts named counted out (`leaving`); the board is not touched."""
    sea = _seas.crossing_sea(world, from_region, to_region)
    mover_rec = get_fleet(world, mover_nation)
    window_open = bool(mover_rec and int(mover_rec.get("window_turns", 0) or 0) > 0)
    floor = WINDOW_CROSSING_FLOOR if window_open else CROSSING_RATIO
    gone: List[str] = []
    while len(gone) < 64:
        covers = covering_fleets(world, mover_nation, from_region, to_region, leaving=gone)
        if not covers:
            break
        coverer, coverage = covers[0]
        ours = combined_effective(world, mover_nation, coverer, sea=sea)
        if coverage <= 0 or ours / coverage >= floor:
            break
        gone.append(coverer)
    return gone


def _shut_remedy(mover_strength: Optional[int], sea: Optional[str] = None,
                 peace: Optional[List[str]] = None,
                 ours_sail: Optional[bool] = None, yard: str = "") -> str:
    """WO slice 6: the SHUT refusal's remedy clause, corps-size aware.

    It ended "or land a small expedition where the patrols are thin" for
    every corps, including one three times the transports' lift — advice
    that walks the player straight into the over-lift refusal. The gate
    itself is nation-level and never sees the marshal, so callers who KNOW
    the corps pass its strength; every caller that does not keeps the old
    sentence exactly. `allowed` and `verdict` are computed before this and
    are untouched, so this is message-only at every one of the ~25 seams
    that inherit the predicate.
    """
    # Row FUN, FUN-1 (November 25, 2026): plain words — "pool" was the
    # Admiralty's word for allies' squadrons counted with ours, and every
    # dockyard builds into the ONE fleet (`fleets` is a store per nation, not a
    # squadron per sea), so a yard far from this water still helps here.
    # Row FUN, FUN-5: no longer — a fleet counts only in the seas of its own
    # dockyards and stations (`seas.fleet_seas`), so the remedy names the sea.
    # Row FUN, S16 (FUN5-81, the user's play: "how do you move navy to
    # strait"): "build more warships at a dockyard on the Mediterranean" sent
    # him looking for ships to put there. A ship built at ANY yard joins the
    # one fleet, which sails every sea where we hold a yard — so the remedy
    # says so, says "take a dockyard" only where our fleet does not sail
    # (`ours_sail`), and names the peace that lifts it (`peace`).
    if sea and _seas.a_fleet_counts_only_in_its_own_seas():
        if ours_sail is False:
            base = (f"Take a dockyard on {_seas.sea_name(sea)} (a fleet is never "
                    f"moved: our warships count there only once we hold one) or win "
                    f"allies whose fleets sail it, until we outnumber them")
            if yard:
                # Row FUN, S16: the yard of our own first (`yard_way_on`) —
                # "take" one was the only way named, with a site of ours on
                # that very sea.
                base = f"{yard[0].upper()}{yard[1:]}, or t{base[1:]}"
        elif ours_sail:
            base = (f"Build more warships (a ship built at any of our dockyards joins "
                    f"the one fleet, which sails {_seas.sea_name(sea)} already) or win "
                    f"allies whose fleets sail it, until we outnumber them")
        else:
            base = (f"Build more warships (a fleet is never moved: it sails every sea "
                    f"where its country holds a dockyard) or win allies whose fleets "
                    f"sail {_seas.sea_name(sea)}, until we outnumber them")
    else:
        base = ("Build more warships (any of our dockyards adds to the one fleet) "
                "or win allies with fleets until we outnumber them")
    if peace:
        # "To cross, make peace with …", as the strait's own hover says "To open
        # it, make peace with …" (`seas.strait_ways_through`). It is advice, never the
        # name of a control: the act of treating with one court of a coalition
        # keeps its ONE name, "Separate peace with X" (S14D-X34).
        base = f"To cross, make peace with {_seas._courts(list(peace))}; or {base[0].lower()}{base[1:]}"
    if mover_strength is not None and mover_strength > EXPEDITION_MAX_TROOPS:
        return (f"{base} — this corps is {mover_strength:,} strong and the "
                f"transports lift {EXPEDITION_MAX_TROOPS:,}, so no "
                f"expedition can carry it.")
    return (f"{base}, or land a small expedition "
            f"({EXPEDITION_MAX_TROOPS:,} men or fewer) where the patrols "
            f"are thin.")


def _fleet_label(nation: str, rec: dict) -> str:
    from backend.display_names import nation_adjective
    if nation == "Britain":
        return "the Royal Navy"
    # Adjectival, not the raw tag: "the French fleet", never "the France
    # fleet" (spotted in the NV-4 refusal copy, August 2, 2026).
    return f"the {nation_adjective(nation)} fleet"


def crossing_allowed(world, mover_nation: str,
                     from_region: str, to_region: str) -> bool:
    """Boolean arm for candidate filters (AI destination scans). It reads
    `allowed` alone, so the refusal's words are not built (`words=False`)."""
    if not getattr(world, "fleets", None):
        return True
    return crossing_check(world, mover_nation, from_region,
                          to_region, words=False)["allowed"]


def crossing_check_reach(world, mover_nation: str,
                         from_region: str, to_region: str,
                         mover_strength: Optional[int] = None) -> Dict:
    """NV-9 — THE REACH GATE: the crossing predicate for a strike whose
    range is 2, where the water may lie on the MIDDLE leg.

    The direct-pair check is blind to it: `is_sea_link(Paris, London)` is
    False, so `crossing_check` early-returns "open" and a cavalry charge
    Paris→(Normandy)→London resolves a battle across water the Royal Navy
    commands — and, on victory, ADVANCES INTO LONDON. Measured on master
    at 89576c5: Murat ended his charge standing in London. The 2-tile MOVE
    seam has always checked both legs (`movement_executor` §4.1); this is
    that model made the single source, so every ranged strike inherits it.

    Returns the DIRECT verdict when the destination is one step away. At
    range 2 it returns `open` if ANY intermediate route clears both legs
    (a strike may go round the water), and otherwise the blocking verdict
    of the best route — the honest refusal naming the sea that stopped it."""
    direct = crossing_check(world, mover_nation, from_region, to_region,
                            mover_strength)
    if not has_naval_layer(world) or not direct["allowed"]:
        return direct
    origin = world.regions.get(from_region)
    dest = world.regions.get(to_region)
    if origin is None or dest is None:
        return direct
    if to_region in (getattr(origin, "adjacent_regions", []) or []):
        return direct  # one step: the direct verdict IS the whole path
    blocked: Optional[Dict] = None
    for middle in getattr(origin, "adjacent_regions", []) or []:
        mid_region = world.regions.get(middle)
        if mid_region is None:
            continue
        if to_region not in (getattr(mid_region, "adjacent_regions", []) or []):
            continue
        leg1 = crossing_check(world, mover_nation, from_region, middle,
                              mover_strength)
        leg2 = crossing_check(world, mover_nation, middle, to_region,
                              mover_strength)
        if leg1["allowed"] and leg2["allowed"]:
            return direct  # a dry route exists — the strike goes round
        if blocked is None:
            blocked = leg1 if not leg1["allowed"] else leg2
    return blocked if blocked is not None else direct


# ═══════════════════════════════════════════════════════════════════════════
# THE FLEET ACTION (§4.4 — consequence 4: Trafalgar in one resolver)
# ═══════════════════════════════════════════════════════════════════════════

def _seed(world) -> str:
    return str(getattr(world, "campaign_seed", "historical"))


def _pct_roll(world, namespace: str, chance_pct: int) -> bool:
    """Deterministic percentage roll on the campaign seed (AI-0b helper).
    NOTE: uses seeded_int directly, NOT seeded_jitter — the historical seed
    must still ROLL (jitter's historical arm returns 0, which would make
    every gamble auto-succeed); determinism, not scripting, is the pin."""
    from backend.game_logic.campaign_variance import seeded_int
    return seeded_int(_seed(world), namespace, 0, 99) < int(chance_pct)


def _battle_seas(world, attacker: str, defender: str):
    """Row FUN, FUN-5 (December 12, 2026): where two fleets can meet — the
    seas both sail (`seas.fleet_seas`), so a squadron that keeps another sea
    (Russia's in the Baltic) is not in a battle off Brittany. None — every
    squadron counts, as before FUN-5 — off the Europe map, with the seam
    `seas.a_fleet_counts_only_in_its_own_seas` down, or when they share no sea."""
    if _seas._counts_everywhere(world):
        return None
    seas_map = _seas.fleet_seas_map(world)
    shared = (_seas.fleet_seas(world, attacker, seas_map)
              & _seas.fleet_seas(world, defender, seas_map))
    return tuple(sorted(shared)) or None


def _fleet_action_odds(world, attacker: str, defender: str, jitter: float = 0.0,
                       attacker_readiness: Optional[int] = None) -> Dict:
    """§4.4's arithmetic, ONE copy (S14E-14): who wins on pooled effective
    strength, the ratio, whether it is decisive, and each side's loss
    fraction at `jitter` (the resolver passes the seeded roll; the forecast
    passes 0.0 — the expected action). `attacker_readiness` reads the
    attacker's own fleet at another readiness without touching the record
    (the failed diversion fights at `diversion_failure_readiness`). The
    resolver and `fleet_action_forecast` both read it, so what the card
    quotes is what the action takes."""
    meet = _battle_seas(world, attacker, defender)   # Row FUN, FUN-5
    atk_eff = combined_effective(world, attacker, defender,
                                 own_readiness=attacker_readiness, sea=meet)
    def_eff = combined_effective(world, defender, attacker, sea=meet)
    if atk_eff >= def_eff:
        winner, loser, w_eff, l_eff = attacker, defender, atk_eff, def_eff
    else:
        winner, loser, w_eff, l_eff = defender, attacker, def_eff, atk_eff
    ratio = (w_eff / l_eff) if l_eff > 0 else 3.0
    decisive = ratio >= FLEET_ACTION_DECISIVE_RATIO

    loser_frac = (FLEET_ACTION_LOSER_BASE
                  + FLEET_ACTION_LOSER_SCALE * min(ratio - 1.0, 1.0))
    if decisive:
        loser_frac += FLEET_ACTION_DECISIVE_EXTRA
    winner_frac = FLEET_ACTION_WINNER_BASE / max(ratio, 1.0)
    loser_frac = max(0.05, loser_frac * (1.0 + jitter))
    winner_frac = max(0.01, winner_frac * (1.0 - jitter))
    return {"winner": winner, "loser": loser, "ratio": ratio,
            "decisive": bool(decisive), "loser_frac": loser_frac,
            "winner_frac": winner_frac,
            "attacker_effective": atk_eff, "defender_effective": def_eff}


def fleet_action_forecast(world, attacker: str, defender: str,
                          attacker_readiness: Optional[int] = None) -> Optional[Dict]:
    """S14E-14 (Pre-Deploy S14f part 1): what `resolve_fleet_action` would take
    from each pooled fleet if `attacker` met `defender` now — the EXPECTED
    action (the seeded ±10% jitter at 0): the effective strengths, the ratio,
    the verdict and, fleet by fleet, ships before, lost and left. Built from
    the resolver's own arithmetic (`_fleet_action_odds`, `combined_effective`,
    the `FLEET_ACTION_*` constants and the loss rounding of
    `_side_loss_counts`), never a second formula; PURE — nothing is written.
    `attacker_readiness` reads the attacker's own fleet at another readiness
    (the failed diversion's). None when either side has no fleet to meet."""
    if not get_fleet(world, attacker) or not get_fleet(world, defender):
        return None
    odds = _fleet_action_odds(world, attacker, defender, 0.0, attacker_readiness)
    if odds["attacker_effective"] <= 0 and odds["defender_effective"] <= 0:
        return None
    fracs = {odds["loser"]: odds["loser_frac"], odds["winner"]: odds["winner_frac"]}
    sides: Dict[str, Dict] = {}
    for key, principal, enemy in (("attacker", attacker, defender),
                                  ("defender", defender, attacker)):
        counts = _side_loss_counts(world, principal, enemy, fracs[principal])
        fleets = []
        for member, lost in counts.items():
            ships = int((get_fleet(world, member) or {}).get("ships", 0) or 0)
            fleets.append({"nation": member, "ships": int(ships),
                           "lost": int(lost), "left": int(ships - lost)})
        sides[key] = {"nation": principal,
                      "fraction_pct": int(round(fracs[principal] * 100)),
                      "fleets": fleets}
    readiness = (int(attacker_readiness) if attacker_readiness is not None
                 else int((get_fleet(world, attacker) or {}).get("readiness", 0) or 0))
    return {
        "attacker": attacker, "defender": defender,
        "winner": odds["winner"], "loser": odds["loser"],
        "decisive": bool(odds["decisive"]), "ratio": round(odds["ratio"], 2),
        "attacker_effective": int(round(odds["attacker_effective"])),
        "defender_effective": int(round(odds["defender_effective"])),
        "attacker_readiness": int(readiness),
        "attacker_side": sides["attacker"], "defender_side": sides["defender"],
    }


def _share_phrase(fraction_pct: int) -> str:
    """"about half" near 50%, else "about N%"."""
    if 45 <= int(fraction_pct) <= 55:
        return "about half"
    return f"about {int(fraction_pct)}%"


def _fleets_phrase(fleets: List[Dict]) -> str:
    from backend.display_names import display_nation
    return ", ".join(
        f"{display_nation(f['nation'])} {f['ships']}→~{f['left']}" for f in fleets)


def fleet_action_clause(forecast: Optional[Dict]) -> str:
    """The forecast, said once for every surface (the Grand Diversion's card,
    chip note, ledger term and help; the expedition's intercept arm):
    "she meets Britain's 116 effective against our 53 — a decisive defeat is
    the likely result: about half of every pooled fleet (France 49→~25, Spain
    33→~17, Holland 12→~6) is lost; Britain's side loses ~4%." — the caller
    prefixes the condition ("If she is caught …", "If she is intercepted …").
    "" when there is nothing to forecast. Written for OUR side as `attacker`;
    its tail adapts when she would carry the action instead."""
    if not forecast:
        return ""
    from backend.display_names import display_nation
    foe = display_nation(forecast["defender"])
    ours, theirs = forecast["attacker_side"], forecast["defender_side"]
    head = (f"she meets {foe}'s {forecast['defender_effective']} effective "
            f"against our {forecast['attacker_effective']}")
    if forecast["loser"] == forecast["attacker"]:
        verdict = ("a decisive defeat is the likely result" if forecast["decisive"]
                   else "she is beaten, if not broken")
        return (f"{head} — {verdict}: {_share_phrase(ours['fraction_pct'])} of "
                f"every pooled fleet ({_fleets_phrase(ours['fleets'])}) is "
                f"lost; {foe}'s side loses ~{theirs['fraction_pct']}%.")
    return (f"{head} — she carries the action: {foe}'s side loses "
            f"{_share_phrase(theirs['fraction_pct'])} of every pooled fleet "
            f"({_fleets_phrase(theirs['fleets'])}); ours ~{ours['fraction_pct']}%.")


def _stamp_fleet_action_clock(world, attacker: str, defender: str) -> None:
    """S14E-D16 / S14E-X130 (Pre-Deploy S14f part 3, October 25, 2026): THE
    SEAM of a fleet action restarting Europe's armed-peace fuse. A fleet
    action is a battle the courts read in the Gazette, but the naval layer
    keeps no battle record by design (`NAVAL_SPEC.md` §4.4), so it stamped
    nothing: the hegemon's quiet-turn count (`coalition.last_battle_turn_of`)
    ran on through a Trafalgar. Both principals fought, and (S14E-X243) so
    did every court whose squadron pooled on either side and bled with the
    line - the land battle stamps a reinforcer's court the same way
    (X118). Stamped through the world's ONE writer (`stamp_battle_turn`),
    at the resolver's START so every caller (the intercepted expedition, the
    caught diversion) restarts the fuse alike. The series arm holds it down
    with `lambda world, attacker, defender: None` - the old behaviour (a
    fleet action stamps nothing)."""
    turn = int(world.current_turn)
    courts = {attacker, defender}
    courts.update(_side_members(world, attacker, defender))
    courts.update(_side_members(world, defender, attacker))
    for court in sorted(c for c in courts if c):
        world.stamp_battle_turn(court, turn)


def resolve_fleet_action(world, attacker: str, defender: str,
                         context: str = "action") -> Dict:
    """§4.4 — fires in exactly two situations (an intercepted expedition, a
    caught diversion); never orderable, never ambient. Compares pooled
    effective strengths; loser 20% + 15%×min(r−1,1), winner 8%/max(r,1),
    seeded jitter ±10%; ratio ≥ 1.5 → decisive (loser extra −20%, the
    `trafalgar` beat, loser WE +8). No land-combat code is touched — but the
    action IS a battle for Europe's clock (S14E-D16: both courts and every
    pooled court are stamped at the start, `_stamp_fleet_action_clock`)."""
    from backend.game_logic.campaign_variance import seeded_int
    _stamp_fleet_action_clock(world, attacker, defender)
    jitter = seeded_int(
        _seed(world),
        f"naval::action::{int(world.current_turn)}::{attacker}::{defender}",
        -FLEET_ACTION_JITTER_PCT, FLEET_ACTION_JITTER_PCT) / 100.0

    odds = _fleet_action_odds(world, attacker, defender, jitter)
    winner, loser = odds["winner"], odds["loser"]
    ratio, decisive = odds["ratio"], odds["decisive"]
    loser_frac, winner_frac = odds["loser_frac"], odds["winner_frac"]

    losses = {
        loser: _apply_side_losses(world, loser, winner, loser_frac),
        winner: _apply_side_losses(world, winner, loser, winner_frac),
    }

    we = getattr(world, "war_exhaustion", None)
    if decisive and isinstance(we, dict):
        we[loser] = int(min(200, int(we.get(loser, 0)) + FLEET_ACTION_LOSER_WE))

    atk_rec = get_fleet(world, attacker) or {}
    def_rec = get_fleet(world, defender) or {}
    battle_name = f"the {_action_waters(world, attacker, defender)} action"
    result = {
        "winner": winner, "loser": loser, "decisive": bool(decisive),
        "ratio": round(ratio, 2), "context": str(context),
        "attacker": attacker, "defender": defender,
        "attacker_admiral": str(atk_rec.get("admiral", "")),
        "defender_admiral": str(def_rec.get("admiral", "")),
        "losses": losses, "battle_name": battle_name,
    }
    _log_fleet_action(world, result)
    # NV-7: the tableau. Built HERE, at the one seam every fleet action
    # passes through, so no caller can produce an action that has no
    # picture — the BD §14.1 lesson (the link and the stash must be
    # structurally inseparable from the render).
    from backend.game_logic.naval_diorama import build_naval_diorama
    diorama = build_naval_diorama(world, result)
    if diorama:
        # Rides the result only — the client stashes and raises it on
        # control return, exactly as it does the land tableau. Nothing new
        # is serialized onto the world.
        result["naval_diorama"] = diorama
    return result


def _action_waters(world, a: str, b: str) -> str:
    """A display handle for the engagement (no sea zones exist — name the
    action by its combatants)."""
    from backend.display_names import display_nation
    return f"{display_nation(a)}–{display_nation(b)}"


def _side_members(world, principal: str, enemy: str) -> List[str]:
    """Every fleet that pooled on `principal`'s side of an action against
    `enemy` (the Combined Fleet bled together at Trafalgar — H6)."""
    return [principal] + [
        partner for partner, _rec in iter_fleets(world)
        if _is_pooled_partner(world, principal, partner, enemy)
    ]


def _side_loss_counts(world, principal: str, enemy: str, frac: float) -> Dict[str, int]:
    """The ships each fleet of `principal`'s side loses at `frac` — computed,
    not applied (S14E-14: the resolver's loss rule and the forecast's are
    this one function)."""
    out: Dict[str, int] = {}
    for member in _side_members(world, principal, enemy):
        rec = get_fleet(world, member)
        if not rec:
            continue
        ships = int(rec.get("ships", 0) or 0)
        if ships <= 0:
            continue
        # NV-11: proportional, with NO minimum-of-one floor. The floor
        # made a small ally's losses wildly disproportionate on the
        # WINNING side — at the measured winner fraction of 3.9% a
        # 100-sail flagship lost 4.0% while a 5-sail squadron lost 20%,
        # a 2-sail squadron 50%, and a 1-sail ally was ANNIHILATED every
        # single time its side won. Rounding alone is the honest rule and
        # it is also the historical one: the Royal Navy lost ZERO ships
        # at Trafalgar. The losing side is unaffected — at 55% even a
        # lone hull rounds to 1 and still goes down.
        lost = int(round(ships * frac)) if frac > 0 else 0
        lost = min(lost, ships)
        out[member] = int(lost)
    return out


def _apply_side_losses(world, principal: str, enemy: str, frac: float) -> Dict[str, int]:
    """Apply a loss fraction to every fleet that pooled on this side."""
    out = _side_loss_counts(world, principal, enemy, frac)
    for member, lost in out.items():
        rec = get_fleet(world, member)
        ships = int(rec.get("ships", 0) or 0)
        rec["ships"] = int(ships - lost)
    return out


# SFR-B8: the campaign's count of decisive fleet actions rides the
# serialized `battle_counts` under a key no province carries.
DECISIVE_ACTIONS_KEY = "decisive actions at sea"


def fleet_action_banner(nth: int, result: Dict) -> str:
    """The rail's banner for the campaign's nth decisive fleet action.

    SFR-B8 (SF-RR3, October 21, 2026): every decisive action was headlined
    "TRAFALGAR" — "TRAFALGAR: … 26 sail lost" then, a turn later,
    "TRAFALGAR: … 12 sail lost". Trafalgar is the campaign's first decisive
    action; a later one is named by its waters ("THE CHANNEL ACTION")."""
    if int(nth) <= 1:
        return "TRAFALGAR"
    return str(result.get("battle_name") or "the action at sea").upper()


def _log_fleet_action(world, result: Dict) -> None:
    from backend.game_logic.dispatch import queue_dispatch_event
    banner = "ACTION AT SEA"
    if result["decisive"]:
        counts = getattr(world, "battle_counts", None)
        if counts is None:
            counts = world.battle_counts = {}
        nth = int(counts.get(DECISIVE_ACTIONS_KEY, 0) or 0) + 1
        counts[DECISIVE_ACTIONS_KEY] = nth
        banner = fleet_action_banner(nth, result)
    event = {
        "type": "trafalgar" if result["decisive"] else "fleet_action",
        "banner": banner,
        "turn": int(world.current_turn),
        "winner": result["winner"], "loser": result["loser"],
        "decisive": bool(result["decisive"]),
        "battle_name": result["battle_name"],
        "context": result["context"],
        "losses": {k: dict(v) for k, v in result["losses"].items()},
    }
    world.log_event(event)
    winner_rec = get_fleet(world, result["winner"]) or {}
    loser_rec = get_fleet(world, result["loser"]) or {}
    queue_dispatch_event(world, "trafalgar" if result["decisive"] else "fleet_action", {
        "winner": result["winner"], "loser": result["loser"],
        "winner_admiral": winner_rec.get("admiral", "the flag officer"),
        "loser_admiral": loser_rec.get("admiral", "the flag officer"),
        # FA-59: the LOSER's own sail, not the pooled side total.
        "loser_ships_lost": own_ships_lost(result, result["loser"]),
        "loser_losses_sentence": losses_sentence(result, result["loser"]),
        "banner": banner,
    }, "always")


def own_ships_lost(action: Dict, nation: str) -> int:
    """How many sail THIS court lost in a fleet action.

    FA-59: `_apply_side_losses` returns a per-MEMBER dict and
    `resolve_fleet_action` files the whole dict under one SIDE key, so every
    text site that did `sum(losses[side].values())` printed the pooled
    allied total under one nation's name. Measured on the shipped boot: a
    forced diversion produced `{'France': {'France': 25, 'Spain': 17,
    'Holland': 7}}` and the player was told "loses 49 sail" — while France
    held 45. Nation-parameterised, not loser-keyed, because two of the three
    callers ask about the DIVERTING or the MARCHING court, which is not
    necessarily the loser.
    """
    for side_losses in (action.get("losses") or {}).values():
        if isinstance(side_losses, dict) and nation in side_losses:
            return int(side_losses.get(nation, 0) or 0)
    return 0


def allied_ships_lost(action: Dict, nation: str) -> Dict[str, int]:
    """The rest of `nation`'s own side, by court. The pooled figure is not
    wrong — it is simply not `nation`'s, and a squadron that bled for us is
    worth naming rather than absorbing."""
    for side_losses in (action.get("losses") or {}).values():
        if isinstance(side_losses, dict) and nation in side_losses:
            return {n: int(v or 0) for n, v in side_losses.items()
                    if n != nation and int(v or 0) > 0}
    return {}


def losses_sentence(action: Dict, nation: str) -> str:
    """"France loses 25 sail; Spain 17 and Holland 7 beside her." ONE source
    for every text site, so the pooled figure can never again be printed
    under one court's name."""
    from backend.display_names import display_nation
    own = own_ships_lost(action, nation)
    beside = allied_ships_lost(action, nation)
    text = f"{display_nation(nation)} loses {_plural(int(own), 'ship')}"
    if beside:
        parts = [f"{display_nation(n)} {v}"
                 for n, v in sorted(beside.items(), key=lambda kv: -kv[1])]
        joined = (parts[0] if len(parts) == 1
                  else ", ".join(parts[:-1]) + " and " + parts[-1])
        text += f"; {joined} beside her"
    return text


# ═══════════════════════════════════════════════════════════════════════════
# THE EXPEDITION (§4.3 — consequence 3: the H4 verb)
# ═══════════════════════════════════════════════════════════════════════════

def _landing_seas(world, target_region: Optional[str]):
    """Row FUN, FUN-5: the seas a landing at `target_region` crosses — its
    shore's seas; None (every fleet counts) off the Europe map, for no
    target, or for a shore the registry gives no sea."""
    if not target_region:
        return None
    found = _seas.seas_of_province(world, str(target_region))
    return tuple(found) if found else None


def fleet_reaches_shore(world, nation: str, target_region: Optional[str],
                        seas_map: Optional[dict] = None) -> bool:
    """Row FUN, FUN-5 (December 12, 2026): can `nation`'s ships come to
    `target_region`'s shore — to land a corps there, or to take one off it?
    A fleet sails only the seas of the dockyards its court holds and of its
    stations (`seas.fleet_seas`), and its transports with it; before, a
    descent from Bordeaux onto the Black Sea, which no French ship sails,
    slipped past nobody at 100 in 100. True with the seam
    `seas.a_fleet_counts_only_in_its_own_seas` down, off the Europe map, or
    for a shore the registry gives no sea, as before. ONE predicate: the
    order, the chips, the reasons, the counsel and the enemy read it (GR5)."""
    target_seas = _landing_seas(world, target_region)
    if target_seas is None:
        return True
    return _seas.sails(world, nation, target_seas, seas_map)


def sails_no_sea(world, nation: str) -> bool:
    """Row FUN, FUN-5: does `nation`'s fleet sail no sea at all — no yard
    held, no station? Then no shore is in reach and the reach rule stands
    aside for the older, better answer, where a naval yard may be raised
    (`yard_road_clause`): the order's own gate, the withheld-landing reason
    and the dimmed landing button say that instead. False with the seam
    `seas.a_fleet_counts_only_in_its_own_seas` down or off the Europe map."""
    if _seas._counts_everywhere(world):
        return False
    return not _seas.fleet_seas(world, nation)


def shore_out_of_reach_reason(world, nation: str, target_region: Optional[str],
                              seas_map: Optional[dict] = None) -> str:
    """`fleet_reaches_shore`'s no, in plain words: "our ships do not sail the
    Black Sea — a fleet sails only the seas where we hold a dockyard". ""
    when our ships can come to that shore."""
    if fleet_reaches_shore(world, nation, target_region, seas_map):
        return ""
    seas = " or ".join(_seas.sea_name(s)
                       for s in (_landing_seas(world, target_region) or ()))
    rec = get_fleet(world, nation) or {}
    where = ("the seas where we hold a dockyard or keep a station"
             if rec.get("stations") else "the seas where we hold a dockyard")
    return f"our ships do not sail {seas} — a fleet sails only {where}"


def expedition_coverage(world, mover_nation: str,
                        target_region: str,
                        window: Optional[bool] = None
                        ) -> Tuple[Optional[str], float, str]:
    """Hostile naval coverage against an expedition to `target_region`.
    Returns (coverer, coverage, mode) — mode 'link' when the run crosses a
    covered sea link from the embarkation shore (the fleet stands ON the
    lane), 'open_water' for a no-route descent (Bantry: the patrol must
    catch you at sea). Window halving applies (§5.3).

    SR-5b: `window` forces the window's reading (None = the record's own,
    which every live caller passes) — the diversion lever asks what the
    same run would face with the strait held open."""
    mover_rec = get_fleet(world, mover_nation)
    if window is None:
        window_open = bool(mover_rec
                           and int(mover_rec.get("window_turns", 0) or 0) > 0)
    else:
        window_open = bool(window)
    target_controller = _controller(world, target_region)
    best: Tuple[Optional[str], float] = (None, 0.0)
    # Row FUN, FUN-5: only a fleet that sails the target shore's sea watches
    # a landing there (`seas.seas_of_province`; no sea named = every fleet).
    target_seas = _landing_seas(world, target_region)
    seas_map = (_seas.fleet_seas_map(world)
                if target_seas is not None and not _seas._counts_everywhere(world) else None)
    for nation, rec in iter_fleets(world):
        if nation == mover_nation:
            continue
        if not world.is_at_war(nation, mover_nation):
            continue
        if not _seas.sails(world, nation, target_seas, seas_map):
            continue
        # Any hostile fleet patrols against a landing on or from its side of
        # the water: guard defends its own coast, blockade hunts everywhere
        # its war reaches (untargeted).
        relevant = False
        posture = rec.get("posture", "guard")
        if posture == "guard":
            relevant = bool(target_controller) and target_controller == nation
        else:
            relevant = True
        if not relevant:
            continue
        coverage = combined_effective(world, nation, mover_nation,
                                      match_posture=posture,
                                      sea=target_seas, seas_map=seas_map)
        if window_open:
            coverage *= WINDOW_COVERAGE_FACTOR
        if coverage > best[1]:
            best = (nation, coverage)
    mode = "open_water"
    # A covered-link run: the target sits across an authored sea link from a
    # province of the mover's shore (the Channel dash) — weightier coverage.
    if best[0] is not None:
        for pair in get_sea_link_pairs(world):
            if target_region in pair:
                other = next(iter(pair - {target_region}), None)
                if other and _controller(world, other) == mover_nation:
                    mode = "link"
                    break
    return best[0], best[1], mode


def expedition_slip_odds(world, mover_nation: str, target_region: str,
                         troops: int, window: Optional[bool] = None,
                         escort_extra: float = 0.0,
                         escort: Optional[float] = None) -> Dict:
    """N8 — the quoted-and-applied odds (IGR-E discipline). Scale down with
    size and coverage-vs-escort ratio, up (+25pp) during a window. With no
    hostile fleet at all the sailing is administrative: 100.

    SR-5b (AAR-D7): two counterfactual overrides for the levers —
    `window` (None = the record's own) and `escort_extra` (effective
    strength added to our side: more sail, a fitter fleet, an ally's
    squadron). Every live caller passes neither, so the quote, the confirm
    and the resolver read exactly what they always read; a lever is THIS
    function asked one question, never a second model of the odds.

    RE-H (RECURRING_EVENTS_SPEC.md §6.5, P4): `escort` is a third override —
    the sailing force ALONE (ships × readiness / 100), for a squadron that
    leaves the home fleet in port (the Haiti letter's five of the line on
    the open-water arm: no target region, so guard fleets are skipped and
    blockade fleets hunt). Every live caller passes none; a second model of
    the odds stays barred."""
    troops = int(troops)
    coverer, coverage, mode = expedition_coverage(world, mover_nation,
                                                  target_region, window=window)
    if coverer is None or coverage <= 0:
        return {"odds": 100, "coverer": None, "coverage": 0.0, "ratio": 0.0,
                "mode": mode, "window": False}
    target_seas = _landing_seas(world, target_region)
    if escort is None:
        escort_eff = max(combined_effective(world, mover_nation, coverer, sea=target_seas)
                         + float(escort_extra), 1.0)
    else:
        escort_eff = max(float(escort), 1.0)
    ratio = coverage / escort_eff
    weight = (EXPEDITION_LINK_WEIGHT if mode == "link"
              else EXPEDITION_OPEN_WATER_WEIGHT)
    mover_rec = get_fleet(world, mover_nation)
    if window is None:
        window_open = bool(mover_rec
                           and int(mover_rec.get("window_turns", 0) or 0) > 0)
    else:
        window_open = bool(window)
    odds = (EXPEDITION_BASE_PCT
            - EXPEDITION_SIZE_PENALTY_PER_1000 * (troops / 1000.0)
            - EXPEDITION_COVERAGE_PENALTY
            * min(weight * ratio, EXPEDITION_COVERAGE_CAP))
    if window_open:
        odds += EXPEDITION_WINDOW_BONUS_PP
    odds = int(round(max(5, min(95, odds))))
    return {"odds": odds, "coverer": coverer, "coverage": round(coverage, 1),
            "ratio": round(ratio, 2), "mode": mode, "window": window_open,
            "sea": list(target_seas) if target_seas else None}


def expedition_odds_levers(world, nation: str, target_region: str,
                           troops: int) -> List[Dict]:
    """SR-5b (AAR-D7) — what would make this landing a better throw, each
    lever the resolver's own odds re-asked with one thing changed
    (`expedition_slip_odds`'s overrides): a won diversion first (the window
    halves the watch and adds 25), a smaller corps, the fleet at the
    readiness it is climbing toward, ten more sail, an ally's squadron
    beside ours. A lever is named only when it is a road this court can
    take — the diversion only while its own gate is open, readiness only
    while no blockade rots the crews, sail only while we hold a yard, an
    ally only a court at war with the watcher and at peace with us — and
    only when it moves the odds by `EXPEDITION_LEVER_MIN_GAIN` or more.
    Each lever is quoted ALONE from today's board, never stacked. The
    three that move the odds most, most first; [] for an unopposed
    passage."""
    troops = int(troops)
    base = expedition_slip_odds(world, nation, target_region, troops)
    coverer = base.get("coverer")
    if coverer is None:
        return []
    now = int(base["odds"])
    levers: List[Dict] = []
    # Row FUN, FUN-5: a squadron counts only on the seas it sails — our own
    # (readiness, more sail) and an ally's lever only where it sails the
    # landing shore's sea, as the odds themselves count it.
    target_seas = _landing_seas(world, target_region)
    seas_map = (_seas.fleet_seas_map(world)
                if target_seas is not None and not _seas._counts_everywhere(world) else None)
    ours_sail_here = _seas.sails(world, nation, target_seas, seas_map)

    def _add(key: str, label: str, quote: Dict, order: str = "") -> None:
        gain = int(quote["odds"]) - now
        if gain >= EXPEDITION_LEVER_MIN_GAIN:
            levers.append({"key": key, "label": label,
                           "odds": int(quote["odds"]), "gain": int(gain),
                           "order": order})

    # 1. A won diversion first — only while the Diversion may be thrown.
    if (not base.get("window")
            and all(t["met"] for t in diversion_terms_for(world, nation))):
        _add("diversion",
             f"a won diversion first ({diversion_odds(world, nation)} in 100)",
             expedition_slip_odds(world, nation, target_region, troops,
                                  window=True),
             "order the diversion")
    # 2. A smaller corps — a new marshal's corps is the size the Marshalate
    # raises (the lift counsel's own road).
    if troops > EXPEDITION_LEVER_CORPS:
        _add("corps", f"a {EXPEDITION_LEVER_CORPS:,}-man corps",
             expedition_slip_odds(world, nation, target_region,
                                  EXPEDITION_LEVER_CORPS))
    rec = get_fleet(world, nation) or {}
    ships = int(rec.get("ships", 0) or 0)
    # 3. The fleet at the readiness it climbs toward — never under blockade,
    # where the crews only rot (§3.3 rule 1).
    if ships > 0 and not is_blockaded(world, nation) and ours_sail_here:
        ceiling = readiness_ceiling(world, nation)
        readiness = int(rec.get("readiness", 0) or 0)
        if readiness < ceiling:
            turns = -(-(ceiling - readiness) // READINESS_TICK)
            _add("readiness",
                 f"the fleet at readiness {ceiling} ({turns} turn"
                 f"{'s' if turns != 1 else ''} in port)",
                 expedition_slip_odds(
                     world, nation, target_region, troops,
                     escort_extra=ships * (ceiling - readiness) / 100.0))
    # 4. More sail — green crews fold in at NEW_SHIP_READINESS (§3.3), so
    # ten keels add exactly ten × 40 / 100 effective. Only with a yard.
    if controlled_dockyards(world, nation) and ours_sail_here:
        _add("sail",
             f"{EXPEDITION_LEVER_SAIL} more ships "
             f"({EXPEDITION_LEVER_SAIL * SHIP_COST:,}g)",
             expedition_slip_odds(
                 world, nation, target_region, troops,
                 escort_extra=(EXPEDITION_LEVER_SAIL * NEW_SHIP_READINESS
                               / 100.0)),
             "build ships")
    # 5. An ally's squadron beside ours — the pooling rule's own terms (H6):
    # a court at war with the watcher, at peace with us, not pooled yet.
    best: Optional[Tuple[str, float, int]] = None
    for partner, prec in iter_fleets(world):
        if partner in (nation, coverer):
            continue
        if not world.is_at_war(partner, coverer):
            continue
        if world.is_at_war(partner, nation):
            continue
        if _is_pooled_partner(world, nation, partner, coverer):
            continue
        if not _seas.sails(world, partner, target_seas, seas_map):
            continue   # Row FUN, FUN-5: her squadron does not sail this sea
        eff = effective_strength(prec)
        if best is None or (eff, partner) > (best[1], best[0]):
            best = (partner, eff, int(prec.get("ships", 0) or 0))
    if best is not None:
        from backend.display_names import display_nation
        _add("ally",
             f"an alliance with {display_nation(best[0])} ({_plural(int(best[2]), 'ship')} "
             f"beside ours)",
             expedition_slip_odds(world, nation, target_region, troops,
                                  escort_extra=POOL_ALLIED * best[1]))
    levers.sort(key=lambda lv: (-lv["odds"], lv["key"]))
    return levers[:EXPEDITION_LEVERS_SHOWN]


def levers_line(levers: List[Dict]) -> str:
    """The one sentence every surface prints — the confirm, the region
    panel's landing chip, the Admiralty's land chips. "" when nothing
    would move the odds (or the passage is unopposed)."""
    if not levers:
        return ""
    return "What moves the odds: " + " · ".join(
        f"{lv['label']} → {lv['odds']}" for lv in levers)


def expedition_intercepts(world, nation: str, quote: Dict) -> bool:
    """`resolve_expedition`'s failure-arm test, named (S14E-X54): is the
    covering watch decisive enough that a failed run is INTERCEPTED at sea —
    the corps −30% and the fleet brought to action — rather than turned back?
    ONE predicate for the resolver and the card's price."""
    coverer = quote.get("coverer")
    if coverer is None:
        return False
    # Row FUN, FUN-5: the escort counted in the shore's seas, as the quote's.
    escort = max(combined_effective(world, nation, coverer or "",
                                    sea=quote.get("sea") or None), 1.0)
    return bool(quote["coverage"] >= EXPEDITION_INTERCEPT_RATIO * escort)


def expedition_intercept_clause(world, nation: str, target_region: str,
                                troops: int) -> str:
    """S14E-X54 (the sweep of S14E-14): an intercepted expedition fights the
    SAME fleet action a caught diversion does — `resolve_expedition` hands the
    fleet and the coverer to `resolve_fleet_action`, at the fleet's CURRENT
    readiness (the −10 is the turned-back arm's) — and the confirm card priced
    only the corps' 30%. "If she is intercepted she meets …", from
    `fleet_action_forecast`; "" when this run cannot be intercepted or she
    keeps no fleet to be brought to action."""
    quote = expedition_slip_odds(world, nation, target_region, troops)
    if not expedition_intercepts(world, nation, quote):
        return ""
    fleet = get_fleet(world, nation)
    if not fleet or int(fleet.get("ships", 0) or 0) <= 0:
        return ""
    clause = fleet_action_clause(
        fleet_action_forecast(world, nation, quote["coverer"]))
    return f"If she is intercepted {clause}" if clause else ""


def fleet_action_rule_phrase() -> str:
    """The action's loss rule from its constants — "the beaten line loses 20%
    of every pooled fleet, up to 55% in a decisive defeat at 1.5 to 1 or
    worse" — for the generic notes and the help (S14E-14)."""
    low = int(round(FLEET_ACTION_LOSER_BASE * 100))
    high = int(round((FLEET_ACTION_LOSER_BASE + FLEET_ACTION_LOSER_SCALE
                      + FLEET_ACTION_DECISIVE_EXTRA) * 100))
    return (f"the beaten line loses {low}% of every pooled fleet, up to "
            f"{high}% in a decisive defeat at {FLEET_ACTION_DECISIVE_RATIO:g} "
            f"to 1 or worse")


def resolve_expedition(world, marshal, target_region: str) -> Dict:
    """Resolve a confirmed expedition the same turn (no in-flight limbo).
    Success relocates the corps; failure is turned back (small attrition,
    fleet readiness −10) or — on a decisive coverage ratio — intercepted at
    sea: corps −30% and the fleet fights §4.4."""
    troops = int(marshal.strength)
    quote = expedition_slip_odds(world, marshal.nation, target_region, troops)
    namespace = (f"naval::slip::{int(world.current_turn)}::{marshal.name}"
                 f"::{troops}::{target_region}")
    slipped = quote["odds"] >= 100 or _pct_roll(world, namespace, quote["odds"])
    result = {
        "success": True, "landed": bool(slipped), "odds": quote["odds"],
        "coverer": quote["coverer"], "target": target_region,
        "marshal": marshal.name, "troops": troops, "intercepted": False,
    }
    if slipped:
        origin = marshal.location
        marshal.move_to(target_region)
        world.log_event({
            "type": "expedition_landed", "turn": int(world.current_turn),
            "marshal": marshal.name, "nation": marshal.nation,
            "origin": origin, "target": target_region, "troops": troops,
        })
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(world, "expedition_landed", {
            "marshal": marshal.name, "nation": marshal.nation,
            "target": target_region, "troops": f"{troops:,}",
        }, "always")
        return result

    # Failure arm: decisive coverage → intercepted at sea; else turned back.
    decisive_coverage = expedition_intercepts(world, marshal.nation, quote)
    fleet = get_fleet(world, marshal.nation)
    if decisive_coverage:
        result["intercepted"] = True
        lost = int(round(troops * EXPEDITION_INTERCEPT_LOSS))
        marshal.strength = int(max(0, marshal.strength - lost))
        result["troops_lost"] = lost
        if fleet and int(fleet.get("ships", 0) or 0) > 0 and quote["coverer"]:
            result["fleet_action"] = resolve_fleet_action(
                world, marshal.nation, quote["coverer"], context="expedition")
        world.log_event({
            "type": "expedition_intercepted",
            "turn": int(world.current_turn), "marshal": marshal.name,
            "nation": marshal.nation, "target": target_region,
            "troops_lost": int(lost), "coverer": quote["coverer"] or "",
        })
        from backend.game_logic.dispatch import queue_dispatch_event
        queue_dispatch_event(world, "expedition_intercepted", {
            "marshal": marshal.name, "nation": marshal.nation,
            "target": target_region,
            "coverer": quote["coverer"] or "the enemy",
            "troops_lost": f"{int(lost):,}",
        }, "always")
    else:
        lost = int(round(troops * EXPEDITION_TURNBACK_LOSS))
        marshal.strength = int(max(0, marshal.strength - lost))
        result["troops_lost"] = lost
        if fleet and int(fleet.get("ships", 0) or 0) > 0:
            fleet["readiness"] = int(max(
                READINESS_MIN,
                int(fleet.get("readiness", 0) or 0) - EXPEDITION_TURNBACK_READINESS))
        world.log_event({
            "type": "expedition_turned_back",
            "turn": int(world.current_turn), "marshal": marshal.name,
            "nation": marshal.nation, "target": target_region,
            "troops_lost": int(lost),
        })
    return result


# ═══════════════════════════════════════════════════════════════════════════
# THE DESCENT (§5.3 — camp, diversion, window)
# ═══════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════
# THE SQUADRON (RE-H — RECURRING_EVENTS_SPEC.md §6.5 "the mechanism", P2–P4)
# ═══════════════════════════════════════════════════════════════════════════
# A letter of state may send a SQUADRON off the map — five of the line for
# Santo Domingo — on the one expedition model asked one question
# (`expedition_slip_odds` with `escort` = the sailing force alone). The ships
# leave the fleet record (`rec["ships"] -= ships`) and ride `rec["squadron"]`
# — ints and short strings, frozen at the answer, so shown = applied — until
# `_squadron_tick` settles them on the morning they are due: home, folding
# back at the readiness they drilled to at sea; caught, lost whole. The naval
# module stays pure naval: the letter's row, the morning's line and the log
# are the affairs' (`affairs.settle_squadrons`), read off `rec["squadron_
# last"]`. No battle clock, no diorama, no rail notice. The destination is
# the record's own `to` — the module never imports the deck (NV-D5).

SQUADRON_RESERVE = 20          # sail that must stay in port behind a squadron (§6.5: min_ships ≥ ships + 20)
SQUADRON_SHIPS_MAX = 8         # the ratio sits on the cap for any squadron of eight or fewer at war
SQUADRON_AWAY_BOUNDS = (3, 6)  # turns at sea


def squadron_at_sea(world, nation: str) -> Optional[dict]:
    """The nation's squadron away from port, or None."""
    rec = get_fleet(world, nation) or {}
    sq = rec.get("squadron")
    return sq if isinstance(sq, dict) else None


def last_squadron(world, nation: str) -> Optional[dict]:
    """The last squadron's fate record (`squadron_last`), or None."""
    rec = get_fleet(world, nation) or {}
    last = rec.get("squadron_last")
    return last if isinstance(last, dict) else None


def squadron_hunter(world, nation: str) -> Optional[str]:
    """The enemy fleet that would hunt a squadron sailing alone — the
    coverer on the open-water arm (a blockade-posture fleet at war; guard
    fleets defend their own coast and never patrol the ocean). None at peace
    or with every hostile fleet guarding."""
    if not has_naval_layer(world):
        return None
    return expedition_coverage(world, nation, None)[0]


def squadron_quote(world, nation: str, ships: int, away: int, to: str, turn: int) -> Dict:
    """THE quote of a squadron (shown = applied): `before` / `after` sail in
    port, the `odds` of coming home whole (`expedition_slip_odds`, the
    sailing force alone — 100 with no hunter), the `hunter`, `home_by`
    (`turn + away`), and the `refusal` — no fleet; fewer than `ships` +
    `SQUADRON_RESERVE` in port; a squadron already at sea."""
    ships, away = int(ships), int(away)
    rec = get_fleet(world, nation)
    out: Dict = {"ships": ships, "away": away, "to": str(to or "")[:32], "before": 0, "after": 0,
                 "odds": 0, "hunter": "", "home_by": int(turn) + away, "refusal": ""}
    in_port = int((rec or {}).get("ships", 0) or 0)
    if not rec or in_port <= 0:
        out["refusal"] = "There is no fleet in commission to find the ships."
        return out
    out["before"], out["after"] = in_port, in_port - ships
    sq = rec.get("squadron")
    if isinstance(sq, dict):
        out["refusal"] = (f"A squadron is already at sea for {sq.get('to') or 'its station'}; "
                          f"the Marine can spare no second until it is home.")
        return out
    if in_port < ships + SQUADRON_RESERVE:
        out["refusal"] = (f"{_plural(in_port, 'ship')} in port; the Marine will not detach {ships} and leave "
                          f"fewer than {SQUADRON_RESERVE} at anchor.")
        return out
    readiness = int(rec.get("readiness", 0) or 0)
    quote = expedition_slip_odds(world, nation, None, 0, escort=ships * readiness / 100.0)
    out["odds"] = int(quote["odds"])
    out["hunter"] = str(quote.get("coverer") or "")
    if not out["hunter"]:
        # P2 / P18: with no hunter at sea a squadron at 100 is a sale — the
        # stores go by two frigates (the bill); a letter frozen in the
        # squadron form whose hunter has since left the coast closes its
        # Accept with these words, never a silent re-plan
        out["refusal"] = ("No enemy squadron holds the coast: the stores can go by two frigates, "
                          "and the Marine will not send the line to sea for nothing.")
    return out


def detach_squadron(world, nation: str, ships: int, away: int, to: str, odds: int,
                    tag: str, issued: int) -> dict:
    """The sailing (the answer's apply): the ships leave the port count and
    ride the record as `squadron` — frozen at the answer, ints and short
    strings only. The caller has quoted and the quote is what is applied."""
    rec = get_fleet(world, nation)
    rec["ships"] = int(rec.get("ships", 0) or 0) - int(ships)
    rec["squadron"] = {"ships": int(ships), "readiness": int(rec.get("readiness", 0) or 0),
                       "sailed": int(issued), "returns": int(issued) + int(away), "to": str(to or "")[:32],
                       "odds": int(odds), "tag": str(tag or "")[:40], "issued": int(issued)}
    return dict(rec["squadron"])


def _squadron_tick(world) -> List[Dict]:
    """The per-turn pass over EVERY fleet record (`iter_fleet_records`, not
    `iter_fleets` — a squadron outliving a Trafalgar must still settle): a
    squadron at sea drills (+READINESS_TICK toward READINESS_MAX, the §3.3
    sea-time rule); on the morning it is due the one seeded draw decides —
    `seeded_int` on `naval::squadron::{issued}::{nation}::{tag}` (the issued
    turn in the namespace), `_pct_roll`'s idiom. Home: the ships fold back at
    the readiness they sailed to (`lay_down_ship`'s weighted fold; a fleet
    annihilated meanwhile takes them back whole). Caught: lost whole. The
    fate is written to `squadron_last`; the returned rows are for the trace.
    Runs in `process_naval_turn` after `_readiness_tick`."""
    from backend.game_logic.campaign_variance import seeded_int
    turn = int(getattr(world, "current_turn", 0) or 0)
    settled: List[Dict] = []
    for nation, rec in iter_fleet_records(world):
        sq = rec.get("squadron")
        if not isinstance(sq, dict):
            continue
        sq["readiness"] = int(min(READINESS_MAX, int(sq.get("readiness", 0) or 0) + READINESS_TICK))
        if turn < int(sq.get("returns", 0) or 0):
            continue
        draw = int(seeded_int(_seed(world),
                              f"naval::squadron::{int(sq.get('issued', 0) or 0)}::{nation}::{sq.get('tag', '')}",
                              0, 99))
        home = draw < int(sq.get("odds", 0) or 0)
        ships = int(sq.get("ships", 0) or 0)
        if home:
            in_port = int(rec.get("ships", 0) or 0)
            if in_port <= 0:
                rec["ships"] = ships
                rec["readiness"] = int(sq["readiness"])
                rec.setdefault("posture", "guard")
                rec.setdefault("camp_turns", 0)
                rec.setdefault("diversion_last_turn", -1)
                rec.setdefault("window_turns", 0)
            else:
                folded = int(round((in_port * int(rec.get("readiness", 0) or 0) + ships * int(sq["readiness"]))
                                   / (in_port + ships)))
                rec["ships"] = in_port + ships
                rec["readiness"] = int(max(READINESS_MIN, min(READINESS_MAX, folded)))
        rec["squadron_last"] = {"tag": str(sq.get("tag") or ""), "sailed": int(sq.get("sailed", 0) or 0),
                                "returned": turn, "outcome": "home" if home else "caught", "ships": ships,
                                "lost": 0 if home else ships, "odds": int(sq.get("odds", 0) or 0), "draw": draw,
                                "readiness": int(sq["readiness"]), "to": str(sq.get("to") or "")}
        rec.pop("squadron", None)
        settled.append({"nation": nation, **rec["squadron_last"]})
    return settled


_SAIL_WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight"}


def squadron_line(world, nation: str) -> str:
    """The Admiralty's line while a squadron is away — its destination and
    its expected return from the record alone (display; the dateline is
    the calendar's label, as every other dated surface prints it)."""
    sq = squadron_at_sea(world, nation)
    if not sq:
        return ""
    from backend.game_logic.calendar import calendar_label
    n = int(sq.get("ships", 0) or 0)
    words = _SAIL_WORDS.get(n, str(n))
    when = calendar_label(getattr(world, "start_date", ""), int(sq.get("returns", 0) or 0)) or \
        f"turn {int(sq.get('returns', 0) or 0)}"
    return (f"{words} of the line {'is' if n == 1 else 'are'} at sea for {sq.get('to') or 'their station'}, "
            f"readiness {int(sq.get('readiness', 0) or 0)}; expected home by {when}.")


def camp_strength(world, nation: str) -> int:
    """Total friendly strength standing in the nation's authored camp
    provinces (0 when none are authored)."""
    rec = get_fleet(world, nation)
    if not rec:
        return 0
    provinces = rec.get("camp_provinces") or []
    if not provinces:
        return 0
    total = 0
    for marshal in world.get_marshals_by_nation(nation):
        if marshal.location in provinces and marshal.strength > 0:
            total += int(marshal.strength)
    return int(total)


def camp_staged(world, nation: str) -> bool:
    rec = get_fleet(world, nation)
    return bool(rec) and int(rec.get("camp_turns", 0) or 0) >= DESCENT_CAMP_STAGED_TURNS


def camp_line(world, nation: str) -> str:
    """DDB-59 (Pre-Deploy S13b part 4): the camp is a STATE the turn's end
    counts, not an order — "staged" read as a thing to do (the sea #4 /
    #13). Two end-of-turn checks with DESCENT_CAMP_MIN_TROOPS in the camp
    while at war with an island power stage it (`_camp_tick`), any truce
    resets the count; this says the count, and why no army is staged.
    "" where no camp is authored."""
    from backend.display_names import display_nation
    rec = get_fleet(world, nation) or {}
    provinces = list(rec.get("camp_provinces") or [])
    if not provinces:
        return ""
    enemies = _island_war_enemies(world, nation)
    where = ", ".join(provinces)
    if not enemies:
        return (f"No army is staged: the camp ({where}) stages only while we "
                f"stand at war with an island power — no order needed.")
    foe = display_nation(enemies[0])
    strength = camp_strength(world, nation)
    turns = int(rec.get("camp_turns", 0) or 0)
    need = int(DESCENT_CAMP_STAGED_TURNS)
    if strength < DESCENT_CAMP_MIN_TROOPS:
        return (f"No army is staged: {strength:,} of the "
                f"{DESCENT_CAMP_MIN_TROOPS:,} men a descent requires stand in "
                f"the camp ({where}) — it stages after {need} turns there at "
                f"war with {foe}, no order needed.")
    if turns >= need:
        # S14E-13: the staged line names where the camp is, and that a march
        # out of it is the one thing that undoes it (the sea #5).
        # S14G-32 (Pre-Deploy S14h part 2, October 26, 2026): and what the
        # staged camp is HOLDING OFF - the line said only that a march out
        # "resets the count" (`camp_holds_off_clause`, the one sentence the
        # march's reply and the quote read too).
        _held = camp_holds_off_clause(world, nation)
        _held_tail = f", and then {_held}" if _held else ""
        return (f"Staged: {strength:,} men have stood {turns} turns in the camp "
                f"({where}) at war with {foe} — no order needed; marching "
                f"out of those provinces resets the count{_held_tail}.")
    return (f"Staged after {need} turns standing at war with {foe} "
            f"({turns} of {need}) — no order needed.")


# S14E-D10 (Pre-Deploy S14f part 2, October 25, 2026): the camp on the map.
# The keys a camp province's region payload carries while the camp counts —
# `world_state.get_game_state_summary` stamps them, the fog filter copies
# them, the renderer washes the province by them and the tooltip prints the
# note. A board where the camp does not count carries none (byte-identical).
CAMP_MAP_KEYS = ("camp", "camp_men", "camp_turns", "camp_staged", "camp_note")


def camp_map_payload(world, nation: str) -> Dict[str, Dict[str, Any]]:
    """S14E-D10: the Descent camp as the map shows it — ``{province: fields}``
    for the nation's authored camp provinces WHILE THE CAMP COUNTS, ``{}``
    otherwise. READ OFF THE CAMP'S OWN PREDICATE (the one `camp_leave_line`
    and `_camp_tick` read): the nation at war with an island power
    (`_island_war_enemies`) with at least `DESCENT_CAMP_MIN_TROOPS` standing in
    `camp_provinces` (`camp_strength`); the live `camp_turns` count and
    `DESCENT_CAMP_STAGED_TURNS` say how far it has got.

    Fields (every number an int — Godot crashes on floats): ``camp`` True,
    ``camp_men``, ``camp_turns``, ``camp_staged`` (the tick has counted the
    descent staged) and ``camp_note`` — the Admiralty's count in the
    tooltip's words: "Descent camp: 46,500 men, 1 of 2 turns" / "Descent camp:
    46,500 men, 2 turns — staged". Public to the player (it is his own men on
    his own soil); the player's nation only — the caller passes it."""
    rec = get_fleet(world, nation) or {}
    provinces = list(rec.get("camp_provinces") or [])
    if not provinces or not _island_war_enemies(world, nation):
        return {}
    men = int(camp_strength(world, nation))
    if men < DESCENT_CAMP_MIN_TROOPS:
        return {}
    turns = int(rec.get("camp_turns", 0) or 0)
    need = int(DESCENT_CAMP_STAGED_TURNS)
    staged = turns >= need
    note = (f"Descent camp: {men:,} men, {turns} turns — staged" if staged
            else f"Descent camp: {men:,} men, {turns} of {need} turns")
    fields = {"camp": True, "camp_men": men, "camp_turns": turns,
              "camp_staged": bool(staged), "camp_note": note}
    return {province: dict(fields) for province in provinces}


def blockade_return_figures(world, nation: str, blockader: str) -> Dict[str, int]:
    """S14G-32: what `blockader`'s blockade on `nation` would cost the turn it
    RETURNS - ``{"cut_pct", "gold"}`` - off the blockade's own arithmetic, not
    typed here. ``cut_pct`` is the share of the trade the blockade takes
    (`blockade_cut_percent` over the blockader's own laws,
    `reforms.blockade_denial_factor`); ``gold`` is `blockade_trade_loss`'s
    per-nation line for the SAME gross (`calculate_trade_income`) - mirrored
    rather than called because that function reads the postures as they stand
    and the camp is holding them at "guard" (a parity pin forces the posture
    and compares the two). A court with no trade loses nothing (gold 0)."""
    from backend.game_logic.diplomacy import calculate_trade_income
    factor = 1.0
    if getattr(world, "reforms", None):
        from backend.game_logic.reforms import blockade_denial_factor
        factor = blockade_denial_factor(world, blockader)
    gross = int(calculate_trade_income(world).get(nation, 0))
    gold = 0
    if gross > 0:
        base = gross - int(gross * BLOCKADE_TRADE_FACTOR)
        gold = base if factor == 1.0 else min(gross, int(round(base * factor)))
    return {"cut_pct": int(blockade_cut_percent(factor)), "gold": int(gold)}


def camp_held_squadrons(world, nation: str) -> List[str]:
    """S14G-32: the island fleets a STAGED camp of `nation` is holding home -
    at war with her, posture "guard" (`derive_ai_postures` sets it while a
    staged camp or an open window stands), and strong enough that the
    blockade would pin her the moment they sailed (`blockader_against`'s own
    ratio, read with their own sail). [] when the camp is not staged."""
    if not camp_staged(world, nation):
        return []
    own = get_fleet(world, nation)
    if own is None:
        return []          # no naval entry: not blockadable at all
    needed = BLOCKADE_RATIO * effective_strength(own)
    held = []
    for enemy in _island_war_enemies(world, nation):
        rec = get_fleet(world, enemy) or {}
        if rec.get("posture") == "blockade":
            continue
        if combined_effective(world, enemy, nation,
                              match_posture="blockade") >= needed:
            held.append(enemy)
    return sorted(held)


def camp_holds_off_clause(world, nation: str) -> str:
    """S14G-32 (Pre-Deploy S14h part 2, October 26, 2026): what the staged
    camp is holding off, in ONE sentence - "Britain's squadrons, held home by
    the camp, go back to the blockade (trade -62%, crews rot 5 a turn, about
    -320g a turn) from the turn after next" (no full stop). The turn after
    next because posture is derived BEFORE the camp tick (`process_naval_turn`
    step 1 vs 4): the turn the count breaks they are still "guard", and they
    sail on the next tick. "" while the camp is not staged or no fleet is
    held. Read by the march's reply and the quote (`camp_leave_line`) and the
    Admiralty's staged line (`camp_line`) - none composes its own."""
    from backend.display_names import display_nation
    held = camp_held_squadrons(world, nation)
    if not held:
        return ""
    # The strongest holds the pin (`blockader_against`'s own pick).
    chief = max(held, key=lambda n: combined_effective(
        world, n, nation, match_posture="blockade"))
    figures = blockade_return_figures(world, nation, chief)
    bits = [f"trade −{figures['cut_pct']}%",
            f"crews rot {READINESS_TICK} a turn"]
    if figures["gold"] > 0:
        bits.append(f"about −{figures['gold']:,}g a turn")
    names = [display_nation(n) for n in held]
    whose = (f"{names[0]}'s squadrons" if len(names) == 1
             else f"the squadrons of {', '.join(names[:-1])} and {names[-1]}")
    return (f"{whose}, held home by the camp, go back to the blockade "
            f"({', '.join(bits)}) from the turn after next")


def camp_leave_line(world, marshal, road, origin: Optional[str] = None) -> str:
    """S14E-13 (Pre-Deploy S14f part 1): a march that takes the camp's men
    out of the camp provinces resets the staging count, and no order said so
    (the sea #5: Flanders → Picardy → Artois → Normandy stood the whole
    46,500-man camp in non-camp Picardy at the turn's end tick, and the
    Admiralty read "No army is staged").

    The counterpart of `movement_executor.supply_warning_line`: said on the
    march's reply, the plain move's reply, the standing march's turn report
    and the confirm card's quote. READ OFF THE CAMP'S OWN PREDICATE —
    `camp_strength` (the men in `camp_provinces`), `DESCENT_CAMP_MIN_TROOPS`,
    `_island_war_enemies` and the live `camp_turns` that `_camp_tick` resets —
    so shown == applied: the line appears exactly when the move changes what
    the turn's end tick finds.

    `road` is the stops AHEAD of `origin` (the quote: the whole road from
    where he stands; a reply: the stop he made), `origin` where he started
    (default: where he stands now). The stop the tick will find him at is the
    road's `movement_range`-th stop. "" when the move costs the camp nothing:
    not a corps of the player's, not starting in a camp province, the stop
    still in the camp, no war with an island power (the camp is not counting),
    or the men left behind still stand at 40,000 or the men were never
    enough."""
    nation = getattr(marshal, "nation", None)
    if not nation or nation != getattr(world, "player_nation", None):
        return ""
    stops = [str(r) for r in (road or []) if r]
    rec = get_fleet(world, nation) or {}
    provinces = list(rec.get("camp_provinces") or [])
    men = int(getattr(marshal, "strength", 0) or 0)
    if not provinces or not stops or men <= 0:
        return ""
    start = origin if origin is not None else marshal.location
    if start not in provinces:
        return ""
    reach = max(1, int(getattr(marshal, "movement_range", 1) or 1))
    stop = stops[min(reach, len(stops)) - 1]
    if stop in provinces:
        return ""
    if not _island_war_enemies(world, nation):
        return ""
    standing = camp_strength(world, nation)
    # The quote reads him still in the camp; a reply reads him already out.
    in_camp_now = marshal.location in provinces
    before = standing if in_camp_now else standing + men
    after = standing - men if in_camp_now else standing
    if before < DESCENT_CAMP_MIN_TROOPS or after >= DESCENT_CAMP_MIN_TROOPS:
        return ""
    turns = int(rec.get("camp_turns", 0) or 0)
    head = f"{stop} lies outside the camp — this takes {men:,} men out of it"
    if turns <= 0:
        return f"{head}; no turn counts toward staging while they stand there."
    # S14G-32 (Pre-Deploy S14h part 2, October 26, 2026): the reply said the
    # count resets, never what the STAGED camp was holding off - the player
    # (DD-B sea #7, turn 8) marched the main body out and found "Blockade:
    # -320g" two turns on, with nothing at the order or the notice naming the
    # cause. The clause is read off the blockade's own arithmetic and says the
    # lag (`camp_holds_off_clause`); "" while the camp is not yet staged.
    held = camp_holds_off_clause(world, nation)
    tail = f" — {held}" if held else ""
    return f"{head}; the {turns}-turn count resets at the turn's end{tail}."


def _pooled_partners(world, nation: str, foes: Optional[List[str]] = None) -> Dict[str, int]:
    """S14G-M5: `{partner: ships}` for every court whose sail counts with
    `nation`'s against `foes` today (default: the island foes, the crossings'
    usual holders, else any fleet court at war with `nation`) - the ONE read
    `pooled_sail_clause` and the per-turn pool baseline share."""
    if foes is None:
        foes = _island_war_enemies(world, nation) or sorted(
            n for n, _rec in iter_fleets(world) if world.is_at_war(nation, n))
    out: Dict[str, int] = {}
    for partner, rec in sorted(iter_fleets(world), key=lambda kv: kv[0]):
        ships = int(rec.get("ships", 0) or 0)
        if ships <= 0:
            continue
        if any(_is_pooled_partner(world, nation, partner, foe) for foe in foes):
            out[partner] = ships
    return out


def _pool_left_cause(world, partner: str, foes: List[str]) -> str:
    """S14G-M5: why `partner`'s sail stopped counting, in the words the notice
    and the Admiralty share - the peace she made with the foe, the armistice,
    or (still at war with him) the alliance that no longer binds her."""
    from backend.display_names import display_nation
    foe = display_nation(foes[0]) if foes else "the foe"
    if foes and not any(world.is_at_war(partner, f) for f in foes):
        if world.get_diplomatic_state(partner, foes[0]) == "ARMISTICE":
            return f"she has agreed an armistice with {foe}"
        return f"she has made peace with {foe}"
    return "she is no longer our ally in the war"


def pooled_sail_clause(world, nation: str) -> str:
    """DDB-59: pooling is no order — an ally at war with the same foe adds
    POOL_ALLIED of her sail on her own (`_is_pooled_partner`); the legend
    said a crossing "opens by building or pooling a fleet" (the sea #4).
    "Spain's 30 sail already count" — read against the island foes, the
    crossings' usual holders.

    S14G-M5 (Pre-Deploy S14h part 2, October 26, 2026): and the partner whose
    sail STOPPED counting is named once, with the reason - the Descent's
    window closed when Spain's sail left on her peace with Britain and this
    clause dropped her without a word (DD-B conquest #4). The record is the
    naval meta's `pool_left`, written by `process_naval_turn` on the tick she
    left; it ends when she counts again."""
    from backend.display_names import display_nation
    foes = _island_war_enemies(world, nation) or sorted(
        n for n, _rec in iter_fleets(world) if world.is_at_war(nation, n))
    pooled = _pooled_partners(world, nation, foes)
    counted: List[str] = [f"{display_nation(partner)}'s {_plural(int(ships), 'ship')}"
                          for partner, ships in pooled.items()]
    if not counted:
        base = "an ally at war with the same foe would add her ships on her own"
    else:
        joined = counted[0] if len(counted) == 1 else ", ".join(counted[:-1]) + " and " + counted[-1]
        base = f"an ally at war with the same foe adds her ships on her own ({joined} already count)"
    gone = []
    # a PEEK, not `_meta()`: a read must not create the record in a save
    _record = get_fleets(world).get(META_KEY)
    _left = (_record or {}).get("pool_left") if isinstance(_record, dict) else None
    for partner, ships in sorted((_left or {}).items()):
        if partner in pooled or not has_fleet(world, partner):
            continue
        gone.append(f"{display_nation(partner)}'s {_plural(int(ships), 'ship')} no longer count — "
                    f"{_pool_left_cause(world, partner, foes)}")
    return base + (f"; {'; '.join(gone)}" if gone else "")


def rot_line(world, nation: str) -> str:
    """DDB-61: what stops the readiness rot — "" when she does not rot."""
    if not is_blockaded(world, nation):
        return ""
    from backend.display_names import display_nation
    pinner = blockader_against(world, nation)[0]
    return (f"{display_nation(pinner) if pinner else 'The enemy'}'s blockade rots her crews "
            f"{READINESS_TICK} a turn at anchor, to {READINESS_BLOCKADE_FLOOR} — "
            f"{window_remedy(world, nation)}.")


def has_naval_war(world, nation: str) -> bool:
    """Is a court WITH A FLEET at war with this nation?

    FA-N83: the ONE reading of "this war" that the Grand Diversion means.
    Both the once-per-war reset in `process_naval_turn` and the gate term in
    `build_admiralty_report` read it here, so they cannot drift apart again
    — which is exactly how a card spent against Britain came to be withheld
    through a peace with Britain because Austria was still in the field.
    """
    return any(n != nation and world.is_at_war(nation, n)
               for n, _rec in iter_fleets(world))


def _island_war_enemies(world, nation: str) -> List[str]:
    """At-war enemies with an island fleet (the descent's only object)."""
    out = []
    for enemy, rec in iter_fleets(world):
        if rec.get("island") and world.is_at_war(nation, enemy):
            out.append(enemy)
    return out


def _diversion_outcome_sentence(world, nation: str) -> str:
    """What the won window actually DID, read off the board after the fact.

    FA-31's fourth surface, and the worst of the four because it is not a
    forecast: `resolve_diversion` said *"The Strait lies open: 2 turns"*
    unconditionally, so at readiness 50 the game reported an open strait on
    the turn it was measurably shut. This reads `link_verdicts_for` with
    `window_turns` already set on the live record — shown IS applied, at the
    moment of the act. (It also fixes the sibling wart in the same sentence:
    the old copy said "the Britain fleet" where `_fleet_label` gives "the
    Royal Navy", which is the exact thing that function was written for.)
    """
    verdicts = link_verdicts_for(world, nation, words=False)
    opened = [k for k, v in verdicts.items()
              if v.get("verdict") in _OPEN_VERDICTS]
    if not opened:
        return ("But the squadrons are too worn to use it — every crossing "
                "of ours is still barred. The water is halved and it is not "
                "enough.")
    # ⚠ Rank over EVERY tracked link, not only the opened ones, so this
    # sentence and the forecast clause name the SAME crossing. Ranking the
    # opened set alone reproduced the ranking defect one layer down in a
    # new costume: with the Channel shut and a Mediterranean link open, the
    # chip said "even a success leaves London-Normandy shut" and the report
    # of the same event announced Cagliari-Corsica — two surfaces, two
    # subjects, one act. Measured on the delayed-staging walk at turn 7.
    subject = _rank_links(world, nation, set(verdicts))
    others = [k for k in opened if k != subject]
    tail = (f" ({len(others)} other crossing"
            f"{'s' if len(others) != 1 else ''} with it)"
            if others else "")
    if subject in opened:
        return (f"The {_render_pair(subject)} crossing lies open: "
                f"{WINDOW_TURNS} turns{tail}.")
    named = ", ".join(_render_pair(k) for k in sorted(others))
    return (f"But {_render_pair(subject)} is still barred — the halved water "
            f"opens only {named}, which our army cannot use.")


def diversion_terms_for(world, nation: str) -> List[Dict]:
    """The Grand Diversion's gate terms IN ORDER (the §11.6 idiom), each with
    its own negative phrasing (NV-6: a disabled chip renders "<label> —
    <reason>"). ONE source for THE ADMIRALTY's terms and chip and the
    expedition's diversion lever (SR-5b) — the lever is offered only while
    every term is met, so it never names a feint the executor refuses."""
    own = get_fleet(world, nation) or {}
    own_ships = int(own.get("ships", 0) or 0)
    wait = diversion_wait(world, nation)
    ready = {"text": (f"the fleet free to sail the feint (again "
                      f"{DIVERSION_WAIT_TURNS} turns after the last)"),
             "met": wait == 0,
             # Every term carries its negative phrasing even while met
             # (NV-6: a disabled chip renders it as the reason).
             "unmet": (diversion_wait_sentence(world, nation)
                       or f"the fleet must wait {DIVERSION_WAIT_TURNS} "
                          f"turns between feints")}
    # S14E-14: the throw's price in ships, said where its terms are — as a
    # DETAIL of the third term, never a fourth gate (a fourth term would
    # disable the chip: `test_no_fourth_gate_row_was_added`).
    price = diversion_failure_clause(world, nation)
    if price:
        ready["detail"] = price
    return [
        {"text": "a fleet in commission", "met": own_ships > 0,
         "unmet": "we keep no fleet in commission"},
        {"text": "at war with a naval power",
         "met": has_naval_war(world, nation),
         "unmet": "no naval power is at war with us"},
        ready,
    ]


def last_diversion_turn(rec: Optional[dict]) -> int:
    """SR-5c: the turn the fleet last sailed the Grand Diversion in this
    naval war, -1 when it has not. A save from before SR-5c carries the old
    `diversion_used` flag instead; `migrate_diversion_records` converts it on
    load, and a record still carrying it reads as thrown at turn 0."""
    rec = rec or {}
    last = rec.get("diversion_last_turn")
    if last is None:
        return 0 if rec.get("diversion_used") else -1
    return int(last)


def diversion_wait(world, nation: str) -> int:
    """Turns before the fleet may sail the feint again — 0 when it may."""
    last = last_diversion_turn(get_fleet(world, nation))
    if last < 0:
        return 0
    return int(max(0, last + DIVERSION_WAIT_TURNS
                   - int(getattr(world, "current_turn", 0) or 0)))


def diversion_wait_sentence(world, nation: str) -> str:
    """The wait, said — "" when the fleet may sail now."""
    wait = diversion_wait(world, nation)
    if wait <= 0:
        return ""
    ago = int(getattr(world, "current_turn", 0) or 0) - last_diversion_turn(
        get_fleet(world, nation))
    when = ("this turn" if ago <= 0
            else f"{ago} turn{'s' if ago != 1 else ''} ago")
    return (f"the fleet sailed the feint {when} — she may try it again in "
            f"{wait} turn{'s' if wait != 1 else ''}")


def diversion_odds(world, nation: str) -> int:
    """SR-5c — the odds the Grand Diversion rolls: the fleet's readiness
    less DIVERSION_READINESS_OFFSET, clamped to the floor and ceiling. ONE
    source for the roll, the confirm, the chip, and the expedition's
    diversion lever (shown = applied). Lever down: the flat 45."""
    rec = get_fleet(world, nation) or {}
    readiness = int(rec.get("readiness", 0) or 0)
    return int(max(DIVERSION_ODDS_FLOOR,
                   min(DIVERSION_ODDS_CEILING,
                       readiness - DIVERSION_READINESS_OFFSET)))


def migrate_diversion_records(world) -> int:
    """SR-5c load migration: a pre-SR-5c save's spent card
    (`diversion_used: True`) becomes a throw on the load turn — the wait
    counts from there, the one fixed point the save offers; an unspent card
    becomes -1. The old key is retired. Returns the records converted."""
    moved = 0
    turn = int(getattr(world, "current_turn", 0) or 0)
    for nation, rec in get_fleets(world).items():
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        if "diversion_used" not in rec:
            continue
        used = bool(rec.pop("diversion_used"))
        if "diversion_last_turn" not in rec:
            rec["diversion_last_turn"] = turn if used else -1
        moved += 1
    return moved


def diversion_failure_readiness(rec: Optional[dict]) -> int:
    """The readiness the fleet ACTUALLY fights at if the Diversion fails.

    Aug 30, 2026 review: the confirm modal quoted "she is caught coming home
    and fights at her current readiness (N)" while the failure arm docked
    `EXPEDITION_TURNBACK_READINESS` first and fought at N minus that — shown
    was not applied on the one number the player is being asked to bet on.
    One source now, read by the modal and by the resolver.
    """
    current = int((rec or {}).get("readiness", 0) or 0)
    return int(max(READINESS_MIN, current - EXPEDITION_TURNBACK_READINESS))


def diversion_hostile(world, nation: str) -> Optional[str]:
    """The fleet the Grand Diversion draws off — and meets, if it fails: the
    first at-war island power, else the strongest at-war fleet (the diversion
    needs a watcher to draw off). ONE source for `resolve_diversion` and the
    failure forecast (S14E-14: shown == applied)."""
    enemies = _island_war_enemies(world, nation)
    hostile = enemies[0] if enemies else None
    if hostile is None:
        at_war = [(n, effective_strength(r)) for n, r in iter_fleets(world)
                  if world.is_at_war(nation, n)]
        at_war.sort(key=lambda item: -item[1])
        hostile = at_war[0][0] if at_war else None
    return hostile


def diversion_failure_forecast(world, nation: str) -> Optional[Dict]:
    """S14E-14: the action a CAUGHT diversion fights — `fleet_action_forecast`
    of the fleet at `diversion_failure_readiness` against `diversion_hostile`,
    the very pair `resolve_diversion`'s failure arm hands to
    `resolve_fleet_action`. None when she has no fleet to sail or no hostile
    fleet to be caught by."""
    rec = get_fleet(world, nation)
    if not rec or int(rec.get("ships", 0) or 0) <= 0:
        return None
    hostile = diversion_hostile(world, nation)
    if hostile is None:
        return None
    return fleet_action_forecast(
        world, nation, hostile,
        attacker_readiness=diversion_failure_readiness(rec))


def diversion_failure_clause(world, nation: str) -> str:
    """The Grand Diversion's price in ships, said before the order — the card,
    the chip note, the Admiralty's ledger term and the help all read this one
    sentence: "If she is caught she meets Britain's 116 effective against our
    53 — a decisive defeat is the likely result: about half of every pooled
    fleet (France 49→~25, Spain 33→~17, Holland 12→~6) is lost; Britain's side
    loses ~4%." "" when there is nothing to be caught by."""
    clause = fleet_action_clause(diversion_failure_forecast(world, nation))
    return f"If she is caught {clause}" if clause else ""


def resolve_diversion(world, nation: str) -> Dict:
    """§5.3.3(a) — the Grand Diversion. SR-5c: sailed again
    DIVERSION_WAIT_TURNS after the last throw, at the fleet's readiness less
    25 (`diversion_odds`, seeded). Success halves the enemy's coverage for 2
    turns (`window_turns`) and fires `strait_open`; failure is intercepted
    returning — §4.4 at bad readiness (Trafalgar, as it happened)."""
    rec = get_fleet(world, nation)
    if not rec or int(rec.get("ships", 0) or 0) <= 0:
        return {"success": False,
                "message": "We have no fleet to sail, Sire."}
    if diversion_wait(world, nation) > 0:
        sentence = diversion_wait_sentence(world, nation)
        return {"success": False, "message": (
            f"{sentence[0].upper()}{sentence[1:]}. The squadrons cannot "
            f"repeat the feint while the enemy still watches for it.")}
    hostile = diversion_hostile(world, nation)
    if hostile is None:
        return {"success": False, "message": (
            "There is no hostile fleet to draw away — the seas are open already.")}
    # SR-5c: the odds read BEFORE the throw changes anything.
    odds = diversion_odds(world, nation)
    rec["diversion_last_turn"] = int(world.current_turn)
    namespace = f"naval::diversion::{int(world.current_turn)}::{nation}"
    if _pct_roll(world, namespace, odds):
        rec["window_turns"] = int(WINDOW_TURNS)
        world.log_event({
            "type": "strait_open", "turn": int(world.current_turn),
            "nation": nation, "against": hostile, "window_turns": int(WINDOW_TURNS),
        })
        from backend.game_logic.dispatch import queue_dispatch_event
        from backend.display_names import display_nation, nation_adjective
        queue_dispatch_event(world, "strait_open", {
            "line": (f"{display_nation(nation)}'s diversion draws the "
                     f"{nation_adjective(hostile)} fleet off station — "
                     f"{WINDOW_TURNS} turns of open water"),
        }, "always")
        # DDB-X6: the window opens — on the rail when it is ours, or when
        # it is drawn off OUR fleet (GR5: an AI's diversion on us).
        _player = getattr(world, "player_nation", None)
        if nation == _player:
            _naval_notice(
                world, "window_open", f"The crossings lie open — {WINDOW_TURNS} turns",
                (f"Our diversion drew the {nation_adjective(hostile)} fleet off "
                 f"station: for {WINDOW_TURNS} turns a crossing she covered is "
                 f"open to us. {ADMIRALTY_POINTER} — the Crossings, gold."))
        elif hostile == _player:
            _naval_notice(
                world, "window_open_against_us",
                f"{display_nation(nation)} draws our fleet off station",
                (f"{display_nation(nation)}'s diversion has drawn our squadrons "
                 f"away: for {WINDOW_TURNS} turns her army may cross the water "
                 f"we covered. {ADMIRALTY_POINTER} — the Crossings."))
        return {
            "success": True, "window": True, "against": hostile,
            "window_turns": int(WINDOW_TURNS), "odds": int(odds),
            "message": (
                f"The diversion succeeds — "
                f"{_fleet_label(hostile, get_fleet(world, hostile) or {})} "
                f"is drawn off station. "
                f"{_diversion_outcome_sentence(world, nation)}"),
        }
    # Intercepted returning, at bad readiness.
    rec["readiness"] = diversion_failure_readiness(rec)
    action = resolve_fleet_action(world, nation, hostile, context="diversion")
    ships_lost = own_ships_lost(action, nation)
    again = (f" She may try it again in {DIVERSION_WAIT_TURNS} turns, at "
             f"the odds her readiness then gives.")
    return {
        "success": True, "window": False, "against": hostile,
        "fleet_action": action, "odds": int(odds),
        # NV-7: this is Trafalgar's own arm — the diversion caught coming
        # home at bad readiness. If any battle in this game deserves a
        # tableau, it is this one.
        "naval_diorama": action.get("naval_diorama"),
        "message": (
            f"The diversion is caught coming home — the fleet is brought to "
            f"battle at bad readiness. {losses_sentence(action, nation)}. "
            + ("A decisive defeat: the enemy's line held the weather gage."
               if action["loser"] == nation and action["decisive"] else
               "The squadrons limp back to port.")
            + again),
    }


# ═══════════════════════════════════════════════════════════════════════════
# THE PER-TURN TICK (§3.3 readiness · §5.3 camp/window · §6 postures · beats)
# ═══════════════════════════════════════════════════════════════════════════

def derive_ai_postures(world) -> None:
    """§6 — one cheap derivation, no new decision phase. Island fleets at
    war blockade (the RN doctrine, authored via `island: true`) — unless a
    staged enemy camp or a live enemy window pulls them home to guard
    (§5.3.2, the two-front tension). Everyone else guards. The PLAYER's own
    posture is never derived — it is theirs to set."""
    player = getattr(world, "player_nation", None)
    for nation, rec in iter_fleets(world):
        if nation == player:
            continue
        posture = "guard"
        if rec.get("island") and world.get_nations_at_war_with(nation):
            posture = "blockade"
            # FA-N82: read the DECLARED predicate over the ships-agnostic
            # record set. This scan re-implemented `camp_staged` inline over
            # `iter_fleets`, so even once the camp ticked at 0 sail the enemy
            # scan still could not see it — two readings of one rule, and
            # neither was the one with the name on it.
            for enemy, enemy_rec in iter_fleet_records(world):
                if enemy == nation or not world.is_at_war(nation, enemy):
                    continue
                if (camp_staged(world, enemy)
                        or int(enemy_rec.get("window_turns", 0) or 0) > 0):
                    posture = "guard"
                    break
        rec["posture"] = posture


def readiness_ceiling(world, nation: str,
                      snapshot: Optional[Dict[str, float]] = None) -> int:
    """§3.3 rules 2-3 — the readiness a fleet NOT under blockade climbs
    toward: 100 blockading at war; the war drill ceiling 75 while a superior
    hostile fleet exists; 100 otherwise. ONE source for the per-turn tick
    (which passes its order-free snapshot) and the expedition's readiness
    lever (SR-5b), so the lever never promises a fitness the tick withholds."""
    rec = get_fleet(world, nation) or {}
    at_war = bool(world.get_nations_at_war_with(nation))
    if rec.get("posture") == "blockade" and at_war:
        return READINESS_MAX
    if snapshot is None:
        snapshot = {n: effective_strength(r) for n, r in iter_fleets(world)}
    superior = any(
        other != nation and world.is_at_war(nation, other)
        and eff > snapshot.get(nation, 0.0)
        for other, eff in snapshot.items())
    return NAVY_DRILL_CEILING if (at_war and superior) else READINESS_MAX


def readiness_step(readiness: int, blockaded: bool, ceiling: int) -> int:
    """One turn's change to a fleet's readiness (§3.3) — the ONE rule for
    `_readiness_tick` and for a closed strait's count of how far building is
    (`seas.building_to_open`: row FUN, S16, FUN5-81). Blockaded: −5 a turn to
    the floor 50 (`ceiling` unread); else +5 toward `ceiling`."""
    if blockaded:
        # FA-58: the floor is a FLOOR ON THE ROT, not a floor on the
        # fleet. `max(FLOOR, r - TICK)` LIFTED any blockaded fleet
        # already below 50 — measured, France at readiness 40 became 50
        # after one tick, so the enemy's blockade HEALED the fleet it had
        # just beaten. Two ordinary roads reach it: a failed Grand
        # Diversion (which sets readiness well below the floor), and a
        # small blockaded navy laying one green keel (Holland at 12 sail
        # folds 50 -> 49 and was lifted straight back).
        return int(min(
            readiness if readiness <= READINESS_BLOCKADE_FLOOR
            else max(READINESS_BLOCKADE_FLOOR, readiness - READINESS_TICK),
            READINESS_MAX))
    if readiness < ceiling:
        readiness = min(ceiling, readiness + READINESS_TICK)
    return int(max(READINESS_MIN, readiness))


def _readiness_tick(world) -> None:
    """§3.3 — the whole H2 economy in four rules, applied on a snapshot so
    order never matters:
      1. blockaded: −5/turn to floor 50 (the rot);
      2. blockading at war: +5 toward 100 (sea time drills crews);
      3. otherwise +5 toward the war drill ceiling 75 while a superior
         hostile fleet exists, toward 100 in peace / for the superior fleet
         itself."""
    snapshot = {n: effective_strength(r) for n, r in iter_fleets(world)}
    blockaded = set(blockaded_nations(world))
    for nation, rec in iter_fleets(world):
        readiness = int(rec.get("readiness", 0) or 0)
        if nation in blockaded:
            rec["readiness"] = readiness_step(readiness, True, 0)
            continue
        rec["readiness"] = readiness_step(
            readiness, False, readiness_ceiling(world, nation, snapshot))


def _camp_tick(world) -> List[Dict]:
    """§5.3.1 — the visible camp: ≥40,000 men standing in the authored camp
    provinces of a nation at war with an island naval power ticks
    `camp_turns`; at 2 the descent is STAGED and the `boulogne_camp` beat
    fires once (Britain has seen it coming since turn one)."""
    events: List[Dict] = []
    # FA-N82: the ships-agnostic walk. `camp_provinces` is the real filter —
    # only five ports-only rows exist on the shipped board and none of them
    # authors a camp, so this widening reaches exactly one extra state: a
    # camp-owning nation whose fleet has been sunk.
    for nation, rec in iter_fleet_records(world):
        if not rec.get("camp_provinces"):
            continue
        enemies = _island_war_enemies(world, nation)
        strength = camp_strength(world, nation) if enemies else 0
        previous = int(rec.get("camp_turns", 0) or 0)
        if strength >= DESCENT_CAMP_MIN_TROOPS:
            rec["camp_turns"] = previous + 1
            if (previous < DESCENT_CAMP_STAGED_TURNS
                    and rec["camp_turns"] >= DESCENT_CAMP_STAGED_TURNS):
                event = {
                    "type": "boulogne_camp",
                    "turn": int(world.current_turn), "nation": nation,
                    "against": enemies[0], "strength": int(strength),
                }
                world.log_event(event)
                events.append(event)
                from backend.game_logic.dispatch import queue_dispatch_event
                queue_dispatch_event(world, "boulogne_camp", {
                    "nation": nation, "against": enemies[0],
                    "strength": f"{int(strength):,}",
                }, "always")
        else:
            rec["camp_turns"] = 0
    return events


def _actor_shore(world, actor: str) -> set:
    """Every province the actor holds OR has a standing corps on.

    Extracted from `_tracked_links` at FA-31 so the same rule can answer for
    a nation that is not the player (the GR5 mirror). Two readers of one
    definition; `_player_travel_direction` open-coded the identical body and
    now shares it.
    """
    shore = set(world.get_nation_regions(actor))
    for marshal in world.get_marshals_by_nation(actor):
        if marshal.strength > 0 and marshal.location:
            shore.add(marshal.location)
    return shore


def _tracked_links_for(world, actor: str) -> List[frozenset]:
    """Every sea link touching the ACTOR's provinces or armies, in
    `_link_key` order.

    IQ-8 "The Harness Tells the Truth": the walk is SORTED. The cache is a
    frozenset of frozensets of province names, so its iteration order follows
    `str` hashing and therefore PYTHONHASHSEED. Measured before the sort: every
    reader downstream inherited that order — `link_verdicts_for`'s dict, the
    EMISSION order of `_emit_verdict_flips` (so two links flipping in one turn
    swapped their `strait_open` rail rows between hash seeds 0 and 1, the only
    thing that moved across 40 commanded turns), and the key order of the
    SERIALIZED `fleets["__naval__"]["verdicts"]`, so a save file's bytes varied
    with the hash seed while the game did not. The board never moved: nothing
    downstream reads this order for a decision. The order is display and
    storage only, which is why this is a sort and not a lever."""
    if not actor:
        return []
    shore = _actor_shore(world, actor)
    # Row FUN, FUN-5: the straits too — the gate judges them (`is_gated_crossing`).
    return [pair for pair in sorted(_seas.gated_pairs(world), key=_link_key)
            if pair & shore]


def _tracked_links(world) -> List[frozenset]:
    """The Crossings list (§9): every sea link touching the player's
    provinces or armies."""
    return _tracked_links_for(world, getattr(world, "player_nation", None))


def _link_key(pair: frozenset) -> str:
    return "|".join(sorted(pair))


def _player_travel_direction(world, player: str, a: str, b: str):
    """NV-4: the crossing gate is DIRECTIONAL now (the host rule reads the
    far shore), so the Crossings board must evaluate the direction the
    player would actually travel — outward from the end we hold or stand
    on. With both ends ours (or neither) the sorted order is kept, which is
    the pre-NV-4 behaviour byte-for-byte."""
    ours = _actor_shore(world, player)
    a_ours, b_ours = a in ours, b in ours
    if b_ours and not a_ours:
        return b, a
    return a, b


def link_verdicts_for(world, actor: str, words: bool = True) -> Dict[str, Dict]:
    """`link_verdicts`, for any actor. See that function's docstring.

    FA-31: the Crossings board and the map overlay stay PLAYER-scoped (all
    three production call sites, including the serialized `meta["verdicts"]`
    flip-beat store, pass the player and must keep doing so). This variant
    exists for `window_forecast`, whose GR5 mirror has to answer for Britain
    as readily as for France — with the player-keyed original, a Britain
    forecast would have scanned FRANCE's shore.

    Row FUN, S16 (FUN5-81): `words=False` for a reader of the verdict and its
    line alone (the map's payload, THE ADMIRALTY's Crossings rows, the turn's
    flip beats) — the refusal's ways through are not built for it.
    """
    out: Dict[str, Dict] = {}
    if not actor or not has_naval_layer(world):
        return out
    for pair in _tracked_links_for(world, actor):
        a, b = sorted(pair)
        origin, dest = _player_travel_direction(world, actor, a, b)
        verdict = crossing_check(world, actor, origin, dest, words=words)
        verdict["from_region"] = origin
        verdict["to_region"] = dest
        out[_link_key(pair)] = verdict
    return out


def link_verdicts(world, words: bool = True) -> Dict[str, Dict]:
    """{link_key: crossing_check verdict} for the player-relevant links —
    the SAME predicate the movement gate reads (shown = applied). The key
    stays the sorted pair (stable for the flip-beat store and the map
    payload); the VERDICT is computed for the player's own direction of
    travel (`from_region`/`to_region` ride the dict)."""
    return link_verdicts_for(world, getattr(world, "player_nation", None), words)


# ── FA-31 — what a won Grand Diversion actually buys ────────────────────────
#
# The card costs a once-per-war gamble and three surfaces quoted the 45%
# roll while NONE of them quoted the thing being bought. Measured at boot
# the window opens the Channel (0.975 against a 0.9 floor); measured four
# turns later, after the blockade has rotted the Combined Fleet to readiness
# 50, a WON roll leaves it shut at 0.79 — and the chip's only warning
# ("no army is staged") had gone quiet by then, because it is keyed on the
# CAMP and the truth is keyed on READINESS. The two are orthogonal: over a
# fifteen-turn walk the warning and the reality disagreed on 5 turns in BOTH
# directions.

_OPEN_VERDICTS = frozenset({"open", "open_ratio", "window"})


def _forecast_snapshot(world) -> Dict[str, dict]:
    return copy.deepcopy(get_fleets(world))


def _restore_fleets(world, snapshot: Dict[str, dict]) -> None:
    """Put the store back IN PLACE, all the way down.

    Rebinding `world.fleets` to the snapshot restores the VALUES and breaks
    IDENTITY, and identity is held in two places: `_meta` hands out
    `fleets.setdefault(META_KEY, {})`, and `process_naval_turn` binds each
    nation's `rec` for the length of a tick. Restoring the outer dict alone
    is not enough either — the sub-dicts would still be fresh copies. Each
    surviving record is emptied and refilled so every reference anybody
    already holds keeps pointing at the live row.
    """
    fleets = getattr(world, "fleets", None)
    if fleets is None:
        return
    for key in [k for k in fleets if k not in snapshot]:
        del fleets[key]
    for key, value in snapshot.items():
        current = fleets.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            current.clear()
            current.update(value)
        else:
            fleets[key] = value


def window_forecast(world, actor: str) -> Dict[str, Any]:
    """What a WON diversion would buy the actor — measured, not modelled.

    PURE. The whole `world.fleets` store is deep-copied, the forecast
    mutates the copy, and a `try/finally` puts the original back. That
    `finally` is load-bearing and its absence is not a theoretical risk: an
    exception raised mid-forecast leaves the actor holding a free two-turn
    window, the blockade lifted, and **+5 readiness on every navy in
    Europe including the enemy's allies** — ten records — granted by
    pressing L to open the ledger. The purity pin's exception arm is the
    only one that catches it; a two-clean-calls arm passes either way.

    TWO calls, because the window is two turns and they are not the same
    turn. `process_naval_turn` runs `derive_ai_postures` at step 1 and
    `_readiness_tick` at step 3, so:

      * **turn T** is the live board with `window_turns` set and nothing
        else changed — shape (i);
      * **turn T+1** is that, then derive, then tick, IN THAT ORDER (the
        tick reads `blockaded_nations`, which reads postures) — shape (ii).

    Both are exact by construction. The single-call hybrid the row's own
    `fix_shape` prescribes — force the window, derive postures, skip the
    tick — is neither, and it is wrong in 8 of 24 measured states: it says
    "shut 0.85" where the truth is "window 0.92". Shipping it would have
    told the player the Channel stays shut on a turn it opens.

    Returns `{"turn_1": {key: verdict}, "turn_2": {...}, "subject": key,
              "opens_t1": bool, "opens_t2": bool, "now": {key: verdict}}`.
    """
    out: Dict[str, Any] = {
        "now": {}, "turn_1": {}, "turn_2": {},
        "subject": "", "opens_t1": False, "opens_t2": False,
    }
    if not actor or not has_naval_layer(world):
        return out
    rec = get_fleet(world, actor)
    if not rec:
        return out
    out["now"] = link_verdicts_for(world, actor, words=False)
    snapshot = _forecast_snapshot(world)
    try:
        live = get_fleet(world, actor)
        live["window_turns"] = int(WINDOW_TURNS)
        out["turn_1"] = link_verdicts_for(world, actor, words=False)
        derive_ai_postures(world)
        _readiness_tick(world)
        out["turn_2"] = link_verdicts_for(world, actor, words=False)
    finally:
        _restore_fleets(world, snapshot)
    subject = _rank_links(world, actor,
                          set(out["turn_1"]) | set(out["turn_2"]))
    out["subject"] = subject
    if subject:
        out["opens_t1"] = (out["turn_1"].get(subject, {}).get("verdict")
                           in _OPEN_VERDICTS)
        out["opens_t2"] = (out["turn_2"].get(subject, {}).get("verdict")
                           in _OPEN_VERDICTS)
    return out


def _rank_links(world, actor: str, keys) -> str:
    """Which crossing the player MEANS when they spend the card.

    A ranking is a pipeline and every reader must share it. The prototype
    for this row picked the alphabetically-first opened link twice, one
    layer apart, and told a player standing at Normandy with two corps that
    a success would open **Cagliari–Corsica** — true, useless, and it drops
    the Channel. Camp province first, then army mass on either shore, then
    the sorted key so the answer is deterministic.
    """
    # FUN5-74 (the review of December 12): a strait is never the window's
    # subject — the strait rule reads the fleets on its sea, not the watch a
    # diversion halves (`seas.strait_verdict`: "window": False), so the window
    # opens no strait; an open one near the camp or the army was named as the
    # crossing the window "lies open" on.
    if _seas.the_straits_are_crossed_like_rivers():
        keys = [k for k in keys if not _seas.is_strait(world, *k.split("|"))]
    if not keys:
        return ""
    rec = get_fleet(world, actor) or {}
    camp = set(rec.get("camp_provinces") or [])
    mass: Dict[str, int] = {}
    for marshal in world.get_marshals_by_nation(actor):
        if marshal.strength > 0 and marshal.location:
            mass[marshal.location] = (mass.get(marshal.location, 0)
                                      + int(marshal.strength))

    def score(key: str):
        ends = key.split("|")
        return (1 if camp.intersection(ends) else 0,
                sum(mass.get(e, 0) for e in ends))

    return sorted(keys, key=lambda k: (-score(k)[0], -score(k)[1], k))[0]


def _render_pair(key: str) -> str:
    a, b = key.split("|")
    return f"{a}-{b}"


def window_remedy(world, actor: str) -> str:
    """The ONE remedy sentence for a rotting fleet (DDB-61: read by the
    Diversion forecast, the keel receipt and the Admiralty's readiness
    line)."""
    return _window_remedy(world, actor)


def _window_need(forecast: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """S14G-M5: the window's own arithmetic for the crossing a success would
    open, read off a `window_forecast`: the coverer, the least mover that
    opens it (`ceil(coverage x floor)`, the clause's number, the easier of the
    window's two turns) and the mover's effective strength now. None when the
    forecast names no covered crossing."""
    subject = forecast.get("subject")
    if not subject:
        return None
    best = None
    for turn_key in ("turn_1", "turn_2"):
        verdict = (forecast.get(turn_key) or {}).get(subject) or {}
        coverer, coverage, floor = (verdict.get("coverer"), verdict.get("coverage"),
                                    verdict.get("floor"))
        if not coverer or not coverage or not floor:
            continue
        needed = math.ceil(float(coverage) * float(floor) - 1e-9)
        if best is None or needed < best["needed"]:
            best = {"coverer": coverer, "needed": int(needed),
                    "mover": float(verdict.get("mover_effective") or 0.0),
                    # Row FUN, FUN-5: the crossing's sea, for the ceiling read
                    "sea": verdict.get("sea")}
    return best


def _ceiling_truth(world, actor: str, forecast: Optional[Dict[str, Any]] = None) -> str:
    """S14G-M5 (Pre-Deploy S14h part 2, October 26, 2026): the false hope in
    `_window_remedy` - "readiness recovers +5/turn to 75" - told a player whose
    line could never reach the bar that waiting would open the window: after
    Spain's sail left, "31 effective against 50, 45 is the least that opens
    it" stood beside "+5/turn" and the camp staged for nothing (DD-B conquest
    #4). This computes the pool AT THE CEILING the crews can recover to
    (`NAVY_DRILL_CEILING`, through `combined_effective`'s `own_readiness` -
    a pooled partner keeps her own) and, when even that is below what the
    window needs, says so: "even at readiness 75 our line stands at 33; only
    more sail, or an ally at war with Britain, opens it". "" when waiting
    would do (or the crews already stand at the ceiling, or no crossing is
    covered). PURE."""
    rec = get_fleet(world, actor) or {}
    if int(rec.get("readiness", 0) or 0) >= NAVY_DRILL_CEILING:
        return ""
    try:
        need = _window_need(forecast if forecast is not None else window_forecast(world, actor))
    except Exception as exc:
        _errors.report(exc, "naval._ceiling_truth: window_forecast")
        return ""
    if need is None:
        return ""
    at_ceiling = combined_effective(world, actor, need["coverer"],
                                    own_readiness=NAVY_DRILL_CEILING,
                                    sea=need.get("sea"))   # Row FUN, FUN-5
    if math.floor(at_ceiling + 1e-9) >= need["needed"]:
        return ""
    from backend.display_names import display_nation
    return (f"even at readiness {NAVY_DRILL_CEILING} our line stands at "
            f"{int(at_ceiling)}; only more ships, or an ally at war with "
            f"{display_nation(need['coverer'])}, opens it")


def _window_remedy(world, actor: str, forecast: Optional[Dict[str, Any]] = None) -> str:
    """What to actually DO about a window that would open nothing.

    ⚠ The remedy must be gated on the state it names or it becomes FA-31
    again one layer down. A first cut told an already-staged player to stage
    the camp, and told a player whose blockade had already lifted that
    staging would lift it — measured on the real board at t5 and t6.

    S14G-M5: and it must not promise a recovery that cannot reach the bar -
    `_ceiling_truth` replaces the "+5/turn" tail with the ceiling's own
    arithmetic where even full readiness would leave the line short.
    """
    blockaded = actor in blockaded_nations(world)
    staged = camp_staged(world, actor)
    truth = _ceiling_truth(world, actor, forecast)
    if blockaded and not staged:
        if truth:
            return f"staging the camp lifts the blockade — but {truth}"
        return ("staging the camp lifts the blockade and readiness recovers "
                f"+{READINESS_TICK}/turn to {NAVY_DRILL_CEILING}")
    if blockaded and staged:
        if truth:
            return ("the blockade lifts as the enemy squadrons come home to "
                    f"the camp — but {truth}")
        return ("the blockade lifts as the enemy squadrons come home to the "
                f"camp; readiness then recovers +{READINESS_TICK}/turn to "
                f"{NAVY_DRILL_CEILING}")
    if truth:
        return truth
    return (f"readiness recovers +{READINESS_TICK}/turn to "
            f"{NAVY_DRILL_CEILING} — wait for the crews")


def window_forecast_clause(world, actor: str) -> str:
    """One sentence for the chip note, the confirm and nothing else.

    FOUR arms, not three: the shut/open pair is not symmetric in time. A
    window whose FIRST turn is shut and whose SECOND is open is reachable
    organically on the shipped board (readiness 60, blockaded, the enemy
    coming home behind the player's own success), and a three-arm clause
    renders a lie there through its fall-through.
    """
    forecast = window_forecast(world, actor)
    subject = forecast.get("subject")
    if not subject:
        return ""
    pair = _render_pair(subject)
    t1, t2 = bool(forecast["opens_t1"]), bool(forecast["opens_t2"])
    if t1 and t2:
        return f"a success opens {pair} for both turns of the window"
    if t1 and not t2:
        return (f"a success opens {pair} for the first turn only — the "
                f"second closes as the enemy squadrons come home")
    if t2 and not t1:
        return (f"a success opens {pair} on the second turn only — the "
                f"first is still barred")
    verdict = forecast["turn_1"].get(subject) or {}
    mover = verdict.get("mover_effective")
    coverage = verdict.get("coverage")
    floor = verdict.get("floor")
    detail = ""
    if mover is not None and coverage is not None and floor:
        # Quote the number that ACTUALLY opens it, not the rounded ratio.
        # `crossing_check` allows on `mover / coverage >= floor`, so the
        # least sufficient mover is `ceil(coverage x floor)` — `round` is
        # off by one on exactly the states this clause exists for (coverage
        # 56.0 x 0.9 = 50.4 rounds DOWN to 50, and a mover of 50 is still
        # refused). The epsilon is float hygiene: 50.0 x 0.9 evaluates to
        # 45.000000000000007, and a bare `ceil` would demand 46 for a
        # crossing that opens at 45.
        needed = math.ceil(float(coverage) * float(floor) - 1e-9)
        detail = (f" — {int(mover)} effective against {int(coverage)}, and "
                  f"{needed} is the least that opens it")
    return (f"even a success leaves {pair} shut{detail}; "
            f"{_window_remedy(world, actor, forecast)}")


def _emit_verdict_flips(world, before: Dict[str, str],
                        after: Dict[str, Dict]) -> None:
    """§9 — `strait_open`/`strait_shut` fire on state-change only, never
    per-turn repetition. Open-family = open/open_ratio/window."""
    from backend.game_logic.dispatch import queue_dispatch_event
    from backend.display_names import display_nation
    open_family = {"open", "open_ratio", "window"}
    for key, verdict in after.items():
        now = verdict["verdict"]
        was = before.get(key)
        if was is None:
            continue  # newly-tracked link: no flip to announce
        was_open = was in open_family
        now_open = now in open_family
        if was_open == now_open:
            continue
        a, b = key.split("|")
        event_type = "strait_open" if now_open else "strait_shut"
        # FUN5-61: the campaign log says what the dispatch line says — the
        # strait by name, the sea its holder holds (an event logged before
        # FUN-5 carries the pair and the coverer alone).
        world.log_event({
            "type": event_type, "turn": int(world.current_turn),
            "link_a": a, "link_b": b,
            "coverer": verdict.get("coverer") or "",
            "kind": str(verdict.get("kind") or ""),
            "strait": str(verdict.get("strait") or ""),
            "sea": str(verdict.get("sea") or ""),
        })
        coverer = verdict.get("coverer")
        if verdict.get("kind") == "strait":
            # Row FUN, FUN-5: a strait is named, and its sea's holder.
            name = str(verdict.get("strait") or f"the strait between {a} and {b}")
            if now_open:
                line = f"{name} is open to our armies again"
            else:
                line = (f"{name} is closed to our armies — "
                        f"{_fleet_label(str(coverer or ''), {})} holds "
                        f"{verdict.get('sea_name') or 'its sea'}")
            queue_dispatch_event(world, event_type, {"line": line}, "always")
            continue
        if now_open:
            # Row FUN, FUN-5: plain words, as the strait's news and the map's.
            line = f"the {a}–{b} crossing is open to our armies again"
        elif now == "landing":
            # NV-4: not "shut" — the water is ours, the shore is not. Say
            # which, or the player reads a naval defeat that never happened.
            dest = verdict.get("to_region") or b
            line = (f"the {a}–{b} crossing is ours to sail, but {dest} is a "
                    f"defended shore — only an expedition puts men on it")
        else:
            # Row FUN, FUN-5: the fleet named as the map names it, and its sea.
            water = (_seas.sea_name(verdict.get("sea")) if verdict.get("sea")
                     else "the water")
            tail = (f" — {_fleet_label(str(coverer), get_fleet(world, str(coverer)) or {})} "
                    f"holds {water}" if coverer else "")
            line = f"the {a}–{b} crossing is closed to our armies{tail}"
        queue_dispatch_event(world, event_type, {"line": line}, "always")


def posture_blockade_answered(world, denier: str) -> bool:
    """PC-F64 (S13e part 3, October 16, 2026): True while `denier` suffers
    Continental-System closure at the tier-1 notch (CS_WE_TIERS' 0.40) — its
    own posture blockade is ANSWERED and books no war-score turn, so the
    closure arm credits France against Britain without Britain's posture
    cancelling it (the Strangulation arc's source, NAVAL_SPEC §5.1). Below
    the notch the posture arm accrues as before. The series attribution
    holds it down (`--seam backend.game_logic.naval:posture_blockade_answered=
    lambda w, d: False`)."""
    if not denier:
        return False
    rec = (get_fleets(world) or {}).get(denier)
    if not isinstance(rec, dict):
        return False
    return closure_against(world, denier) >= CS_WE_TIERS[-1][0]


def _record_blockade_pressure(world, now_blockaded: List[str]) -> None:
    """HC-1 (gate §2) — credit each war pair where a side's fleets deny
    the opponent's trade, once per (denier, victim) per turn.

    Two arms, both derived from EXISTING state:
      1. posture — the strongest blockade-posture fleet pinning the
         victim (`blockader_against`, the same verdict the trade loss
         and the beats read);
      2. closure — the victim suffers CS closure at the tier-1 notch
         (CS_WE_TIERS' 0.40) and the denier's own authored ports sit in
         that closure's numerator (an at-war continental port-owner).
    Symmetric both directions (GR5: Britain strangling France counts
    for Britain; France closing the continent counts against Britain).
    The counter rides `world.campaign_ledgers` — it survives armistice
    and demobilizes with the ledger on formal peace, like every other
    war memory.
    """
    if not hasattr(world, "record_blockade_turn"):
        return
    credited = set()

    # Arm 1: posture blockade (the untargeted watch, resolved per victim).
    # PC-F64 (S13e part 3): a denier itself STRANGLED by the System at the
    # tier-1 notch books nothing by its posture — the Orders in Council are
    # answered by the Decrees (`posture_blockade_answered`); otherwise the
    # two arms differenced to 0 for ever (8 / 8 after eight turns at 77 %
    # closure) and Britain could never be brought to the table at sea.
    for victim in now_blockaded:
        denier, _cov = blockader_against(world, victim)
        if denier and (denier, victim) not in credited:
            if posture_blockade_answered(world, denier):
                continue
            world.record_blockade_turn(denier, victim)
            credited.add((denier, victim))

    # Arm 2: Continental-System closure at the tier-1 notch.
    closure_notch = CS_WE_TIERS[-1][0]  # 0.40 — the lowest tier's floor
    fleets = get_fleets(world)
    for victim, vrec in fleets.items():
        if victim == META_KEY or not isinstance(vrec, dict):
            continue
        if not world.get_nations_at_war_with(victim):
            continue
        if closure_against(world, victim) < closure_notch:
            continue
        for denier, drec in fleets.items():
            if denier in (META_KEY, victim) or not isinstance(drec, dict):
                continue
            if drec.get("island"):
                continue
            if int(drec.get("ports", 0) or 0) <= 0:
                continue
            if not world.is_at_war(denier, victim):
                continue
            if (denier, victim) in credited:
                continue
            world.record_blockade_turn(denier, victim)
            credited.add((denier, victim))


def process_naval_turn(world) -> List[Dict]:
    """The one per-turn naval pass — sited in `_advance_turn_internal`
    immediately BEFORE the income phase, so this turn's trade ×0.5 and
    trade_dominance scaling read this turn's blockade verdict. Order:

      1. derive AI postures (§6 — wars settled by the diplomacy pass above)
      2. snapshot blockade set / strait verdicts / CS tier (beat baselines)
      3. readiness tick (§3.3, on a snapshot)
      4. camp tick (§5.3.1) · window decrement · per-turn build reset ·
         diversion reset at full peace
      5. island blockade WE (+2) and CS closure WE tiers (N11)
      6. beats: blockade_begins/broken · boulogne_camp · strait flips ·
         cs_tier_shift — all state-change-only, baselines in the META
         record (serialized inside the one store)."""
    if not has_naval_layer(world):
        return []
    events: List[Dict] = []
    meta = _meta(world)

    # 1-2. postures, then baselines from the PREVIOUS tick's stored state.
    # S14G-32: what held the island squadrons home last tick, read before the
    # derivation overwrites postures (a read of the record only); and what
    # holds them now, asked straight after it and before the camp tick resets
    # the count.
    prev_held = dict(meta.get("held_home", {}) or {})
    derive_ai_postures(world)
    held_now = _held_home_by(world)
    prev_blockaded = list(meta.get("blockaded", []))
    prev_verdicts = dict(meta.get("verdicts", {}))
    prev_tier = int(meta.get("cs_tier", 0) or 0)

    # 3. readiness (before the new blockade set is stored — judged live).
    _readiness_tick(world)
    # 3b. RE-H: the squadrons at sea — drilled a tick, settled on their
    # morning (the affairs tick reads `squadron_last` later this advance).
    _squadron_tick(world)

    # 4. camp / window / build-rate / diversion resets.
    events.extend(_camp_tick(world))
    # Aug 30, 2026 review: NOT `iter_fleets`, which yields only records with
    # ships > 0 — so a navy sunk to the last hull stopped being ticked at all.
    # `built_this_turn` then stayed frozen at whatever it held when the fleet
    # died, and the yard refused to lay a keel ("0/1 keels this turn") for the
    # rest of the war; `window_turns` never counted down and `diversion_used`
    # never cleared. The nation that most needs to rebuild was the one locked
    # out of rebuilding. Housekeeping runs on every real record; the ships > 0
    # rule stays where it belongs, on the questions that ask about a FLEET.
    for nation, rec in list(get_fleets(world).items()):
        if nation == META_KEY or not isinstance(rec, dict):
            continue
        window = int(rec.get("window_turns", 0) or 0)
        if window > 0:
            rec["window_turns"] = int(window - 1)
            # DDB-X6: the window shuts — said on the rail when it is ours.
            if window == 1 and nation == getattr(world, "player_nation", None):
                _naval_notice(
                    world, "window_shut", "The crossings close again",
                    (f"The enemy squadrons are back on station: the crossings "
                     f"our diversion opened are shut again. {ADMIRALTY_POINTER} "
                     f"— the Crossings."))
        rec["built_this_turn"] = 0
        # FA-N83: "once per war" now means the NAVAL war it was spent in.
        # This read `get_nations_at_war_with` — ANY war — while the gate term
        # 200 lines below asks whether a court WITH A FLEET is at war with us.
        # Two readings of one phrase, and the stricter one owned the reset:
        # measured, a peace with Britain never returned the card while an
        # Austrian land war stood, and a BRAND-NEW war with Britain inherited
        # the previous war's spent card with the chip reading "the diversion
        # is already spent this war" about a war that started this turn.
        # SR-5c: the wait between feints resets with the war, as the
        # once-per-war card did.
        if (last_diversion_turn(rec) >= 0
                and not has_naval_war(world, nation)):
            rec["diversion_last_turn"] = -1

    # 5. war-weariness couplings.
    now_blockaded = blockaded_nations(world)
    we = getattr(world, "war_exhaustion", None)
    if isinstance(we, dict):
        for nation in now_blockaded:
            rec = get_fleet(world, nation) or {}
            if rec.get("island"):
                we[nation] = int(min(200, int(we.get(nation, 0)) + ISLAND_BLOCKADE_WE))
        target = trade_dominance_nation(world)
        tier = 0
        if target:
            closure = closure_against(world, target)
            tier = cs_closure_tier(closure)
            if tier > 0 and world.get_nations_at_war_with(target):
                we[target] = int(min(200, int(we.get(target, 0)) + tier))
            if tier != prev_tier:
                # VP1-X5's siblings: the closure in ports of the Continent
                # beside its percentage (the Congress, the designs and the
                # counsel all count ports).
                _shut = int(closed_ports_against(world, target))
                _total = int(continental_ports_total(world))
                event = {
                    "type": "cs_tier_shift", "turn": int(world.current_turn),
                    "target": target, "closure_pct": int(round(closure * 100)),
                    "ports_closed": _shut, "ports_total": _total,
                    "tier": int(tier), "previous_tier": int(prev_tier),
                }
                world.log_event(event)
                events.append(event)
                from backend.game_logic.dispatch import queue_dispatch_event
                queue_dispatch_event(world, "cs_tier_shift", {
                    "target": target,
                    "closure_pct": int(round(closure * 100)),
                    "ports_closed": _shut, "ports_total": _total,
                    "tier": int(tier),
                    "direction": "tightens" if tier > prev_tier else "loosens",
                }, "always")
        meta["cs_tier"] = int(tier)

    # 5b. HC-1 "The Silver Blockade": sustained denial writes the war's
    # memory — once per (denier, victim) pair per turn, onto the PT-J2
    # campaign ledger (war-gated inside the recorder).
    _record_blockade_pressure(world, now_blockaded)

    # 6. blockade transition beats.
    from backend.game_logic.dispatch import queue_dispatch_event
    for nation in now_blockaded:
        if nation not in prev_blockaded:
            blockader, _cov = blockader_against(world, nation)
            # SR-5r RF-2 (T8): the beat and the log say what the blockade
            # does to the trade AS IT BEGINS — "halved", or the deeper cut
            # and the law that made it (the Orders in Council).
            trade_words = blockade_trade_words(world, nation)
            # S14G-32: the cause of a RETURN (the camp broken, the window shut),
            # when the squadrons had been held home; "" for a plain beginning.
            _is_player = nation == getattr(world, "player_nation", None)
            cause = (_return_cause(world, nation, blockader or "",
                                   prev_held.get(blockader or "", ""))
                     if _is_player else "")
            event = {
                "type": "blockade_begins", "turn": int(world.current_turn),
                "nation": nation, "blockader": blockader or "",
                "trade_words": trade_words,
            }
            if cause:
                event["cause"] = cause
            world.log_event(event)
            events.append(event)
            _beat = {
                "nation": nation, "blockader": blockader or "the enemy",
                "trade_words": trade_words,
            }
            if cause:
                _beat["cause"] = cause
            queue_dispatch_event(world, "blockade_begins", _beat, "always")
            if _is_player:
                from backend.display_names import display_nation
                _lead = f"{cause}. " if cause else ""
                _naval_notice(
                    world, "blockade_begins",
                    f"Blockade — {display_nation(blockader) if blockader else 'the enemy'} closes our ports",
                    (f"{_lead}{display_nation(blockader) if blockader else 'The enemy'}'s fleet now outmatches "
                     f"ours {BLOCKADE_RATIO:g} to 1 off our coast: our trade is {trade_words}, "
                     f"our crews rot {READINESS_TICK} a turn at anchor and the yards lay one "
                     f"keel a turn. {ADMIRALTY_POINTER} — the Blockade Board."))
    _prev_blockaders = dict(meta.get("blockaders", {}) or {})
    for nation in prev_blockaded:
        if nation not in now_blockaded and get_fleet(world, nation) is not None:
            # S14G-X154 (Pre-Deploy S14h part 2, October 26, 2026): the notice
            # named WHY the blockade lifted (`_lift_cause`: the peace, the
            # squadrons called home, our own sail) while the event, the
            # campaign log and the dispatch beat carried none - the records the
            # player reads later said "her ports breathe again" and no more.
            # The cause rides the PLAYER's event (the cause is worded "our
            # coast"); a plain lift - an AI court's - reads as it did.
            _lifted_is_player = nation == getattr(world, "player_nation", None)
            lift_cause = (_lift_cause(world, nation, str(_prev_blockaders.get(nation) or ""))
                          if _lifted_is_player else "")
            event = {
                "type": "blockade_broken", "turn": int(world.current_turn),
                "nation": nation,
            }
            if lift_cause:
                event["cause"] = lift_cause
            world.log_event(event)
            events.append(event)
            _lift_beat = {"nation": nation}
            if lift_cause:
                _lift_beat["cause"] = lift_cause
            queue_dispatch_event(world, "blockade_broken", _lift_beat, "always")
            if _lifted_is_player:
                _naval_notice(
                    world, "blockade_lifted", "The blockade on our ports lifts",
                    (f"{lift_cause}: "
                     f"our trade runs whole again and the crews recover. "
                     f"{ADMIRALTY_POINTER} — the Blockade Board."))
    meta["blockaded"] = list(now_blockaded)
    # S14G-32: what held the squadrons home THIS tick, so the tick that sends
    # them back can name the cause. Absent when nothing holds them - a board
    # with no staged camp or open window keeps its record byte-identical.
    if held_now:
        meta["held_home"] = held_now
    else:
        meta.pop("held_home", None)
    # DDB-X6: who held each blockade, so its lifting can name the cause.
    meta["blockaders"] = {n: str(blockader_against(world, n)[0] or "")
                          for n in now_blockaded}

    # 7. strait verdict flips (player-relevant links).
    verdicts = link_verdicts(world, words=False)
    _emit_verdict_flips(world, prev_verdicts, verdicts)
    meta["verdicts"] = {key: v["verdict"] for key, v in verdicts.items()}

    # 8. S14G-M5: the pool baseline - who counted with the player's line this
    # tick, so the tick a partner's sail STOPS counting says so.
    _pool_baseline_tick(world, meta)
    return events


def _pool_left_line(world, partner: str, ships: int, foes: List[str]) -> str:
    """S14G-M5: the one sentence the rail notice and the dispatch beat share -
    "Spain's 30 sail no longer count with ours - she has made peace with
    Britain. The Grand Diversion's window now needs 45 effective; our line
    stands at 31." The window half is read off the forecast (the Descent's
    own arithmetic) and omitted where no crossing is covered."""
    from backend.display_names import display_nation
    line = (f"{display_nation(partner)}'s {_plural(int(ships), 'ship')} no longer count with "
            f"ours — {_pool_left_cause(world, partner, foes)}.")
    player = getattr(world, "player_nation", None)
    try:
        need = _window_need(window_forecast(world, player))
    except Exception as exc:
        _errors.report(exc, "naval._pool_left_line: window_forecast")
        need = None
    if need is not None:
        line += (f" The Grand Diversion's window now needs {need['needed']} "
                 f"effective; our line stands at {int(need['mover'])}.")
    return line


def _pool_baseline_tick(world, meta: dict) -> None:
    """S14G-M5 (Pre-Deploy S14h part 2, October 26, 2026): the Descent's window
    closed when Spain's sail left on her peace with Britain, and the only word
    of it was the Admiralty page's silent omission - pooling is computed at
    READ time (`_is_pooled_partner` needs the partner at war with the foe), the
    tick kept no baseline, and `_emit_verdict_flips` fires only on an
    open/shut flip (the Channel was already shut).

    `meta["pool"] = {partner: ships}` (a serialized key on the existing record)
    is who counted against the player's island foes at the last tick; a partner
    who counted then and does not now - with her fleet still afloat - is
    announced once, on the rail (`_naval_notice`) and in the dispatch (`"always"`,
    the `strait_*` precedent), and remembered in `meta["pool_left"]` until she
    counts again (`pooled_sail_clause` names her). Player-only (the notice and
    the words; no mechanic reads the record) and silent at peace with every
    island foe."""
    player = getattr(world, "player_nation", None)
    foes = _island_war_enemies(world, player) if player else []
    if not foes:
        meta["pool"] = {}
        meta.pop("pool_left", None)
        return
    now = _pooled_partners(world, player, foes)
    prev = meta.get("pool")
    left = {k: int(v) for k, v in (meta.get("pool_left") or {}).items()}
    if isinstance(prev, dict):
        for partner, ships in sorted(prev.items()):
            if partner in now or not has_fleet(world, partner):
                continue
            left[partner] = int(ships)
            line = _pool_left_line(world, partner, int(ships), foes)
            from backend.display_names import display_nation
            _naval_notice(world, "pool_left",
                          f"{display_nation(partner)}'s ships no longer count",
                          f"{line} {ADMIRALTY_POINTER} — the Crossings.")
            from backend.game_logic.dispatch import queue_dispatch_event
            queue_dispatch_event(world, "pool_left", {
                "partner": partner, "ships": int(ships), "line": line,
            }, "always")
    for partner in list(left):
        if partner in now:
            del left[partner]
    meta["pool"] = {k: int(v) for k, v in now.items()}
    if left:
        meta["pool_left"] = left
    else:
        meta.pop("pool_left", None)


# ═══════════════════════════════════════════════════════════════════════════
# BUILD (N2 — the §3.5 three brakes) and the AI rung (§6)
# ═══════════════════════════════════════════════════════════════════════════

def build_rate(world, nation: str) -> int:
    """2/turn — 1 while under blockade (§3.5 brake 2: escaping pressure is a
    prerequisite of out-building it)."""
    return (SHIP_BUILD_RATE_BLOCKADED if is_blockaded(world, nation)
            else SHIP_BUILD_RATE)


def check_build_fleet(world, nation: str) -> Optional[str]:
    """Shown = applied: the ONE validator both the executor and the AI rung
    consult. Returns a refusal string, or None when a ship can be laid
    down (gold/AP charged by the caller).

    Ruling (recorded, NV-0 landing record): a court with NO navies row at
    all has no naval establishment and cannot found one — but a ports-only
    court (Austria, Prussia) that CONQUERS a dockyard province may lay down
    ships there (§3.4a: conquest grants the YARD)."""
    rec = get_fleet(world, nation)
    if rec is None:
        return ("We keep no naval establishment, Sire — no admiralty, no "
                "cadres, no tradition of the sea.")
    yards = controlled_dockyards(world, nation)
    if not yards:
        # SR-5b / NV-D9: the refusal names the build half of the road.
        road = yard_road_clause(world, nation)
        return ("We hold no dockyard. Ships of the line are laid down only "
                "in a yard we control."
                + (f" {road[0].upper()}{road[1:]}." if road else ""))
    if int(rec.get("built_this_turn", 0) or 0) >= build_rate(world, nation):
        rate = build_rate(world, nation)
        pressed = (" — the blockade slows the slips"
                   if rate == SHIP_BUILD_RATE_BLOCKADED else "")
        return (f"The yards are at capacity this season ({rate} keel"
                f"{'s' if rate != 1 else ''} per turn{pressed}). Time, not "
                "gold, builds a navy.")
    return None


def build_ships_refusal(world, nation: str) -> str:
    """Why `build ships` would be refused now — "" when a keel would be laid.
    The executor's own validator composed with its treasury check: ONE gate
    for the Admiralty's keel chip (NV-12) and the region panel's dockyard
    chip (CN-4). Measured before CN-4: the panel's chip was gated on nothing
    but "this is our yard", so the second keel of a turn (the yards at
    capacity) and a short treasury were enabled chips the executor refused."""
    reason = check_build_fleet(world, nation)
    if reason is not None:
        return reason
    # S14E-X196 / S14E-D19: the PLAYER's keel is gated against the ONE chest
    # (`instruments.purse_of` - the treasury less the recurring settlement
    # payments still owed); an AI court keeps its raw treasury.
    from backend.game_logic.instruments import owed_suffix, purse_of
    coffers, treasury = purse_of(world, nation)
    if treasury < SHIP_COST:
        return (f"a ship of the line costs {SHIP_COST}g — the treasury holds "
                f"{treasury}g{owed_suffix(coffers, treasury)}")
    return ""


def keel_fold(ships: int, readiness: int) -> Tuple[int, int]:
    """One keel's fold (§3.3): the fleet after one more ship comes aboard
    green — (ships + 1, the readiness the whole fleet then stands at). The
    ONE rule for `lay_down_ship` and for a closed strait's count of how far
    building is (`seas.building_to_open`: row FUN, S16, FUN5-81)."""
    if ships <= 0:
        return 1, int(NEW_SHIP_READINESS)
    folded = int(round((ships * readiness + NEW_SHIP_READINESS) / (ships + 1)))
    return ships + 1, int(max(READINESS_MIN, min(READINESS_MAX, folded)))


def lay_down_ship(world, nation: str) -> Dict:
    """Add one ship at green readiness (weighted fold — §3.3: you can watch
    your navy get bigger and worse at once). Caller has validated + paid."""
    rec = get_fleet(world, nation)
    ships = int(rec.get("ships", 0) or 0)
    if ships <= 0:
        first, green = keel_fold(ships, 0)
        rec["ships"] = first
        rec.setdefault("posture", "guard")
        rec["readiness"] = green
        rec.setdefault("camp_turns", 0)
        rec.setdefault("diversion_last_turn", -1)
        rec.setdefault("window_turns", 0)
        rec["built_this_turn"] = int(rec.get("built_this_turn", 0) or 0) + 1
        # FA-45: BOTH arms carry `readiness_before`. This one is reachable —
        # `check_build_fleet` returns None for a 0-ship nation, so a fleet
        # annihilated at Trafalgar takes this path on its next keel, and a
        # caller reading the key off the other arm alone would KeyError.
        return {"ships": 1, "readiness": int(rec["readiness"]),
                "readiness_before": int(ships and rec["readiness"])}
    readiness = int(rec.get("readiness", 0) or 0)
    rec["ships"], rec["readiness"] = keel_fold(ships, readiness)
    rec["built_this_turn"] = int(rec.get("built_this_turn", 0) or 0) + 1
    return {"ships": int(rec["ships"]), "readiness": int(rec["readiness"]),
            "readiness_before": int(readiness)}


def crossing_line(world, a: str, b: str, verdict: Dict,
                  player: Optional[str]) -> str:
    """NUI "The Admiralty on the Map" — the ONE sentence for a crossing's
    verdict. THE ADMIRALTY's Crossings rows, the map's sea-link tooltip and
    the region panel's THE SEA block all read it (shown = applied; the text
    was the Admiralty's inline chain until September 23, 2026).

    Row FUN, FUN-5: plain words (rule 11) — "open", "closed", the sea named,
    the two fighting strengths; a strait says its own line (`seas.
    strait_verdict`'s `line`, the strait rule's figures)."""
    if verdict.get("kind") == "strait" and verdict.get("line"):
        return str(verdict["line"])
    v = verdict["verdict"]
    sea = verdict.get("sea")
    on_sea = f" on {_seas.sea_name(sea)}" if sea else ""
    the_sea = _seas.sea_name(sea) if sea else "the water"
    coverer = verdict.get("coverer")
    coverer_label = (_fleet_label(coverer, get_fleet(world, coverer) or {})
                     if coverer else "")
    if v == "open":
        return f"{a}–{b}: open — no enemy fleet watches this crossing{on_sea}"
    if v == "open_ratio":
        return (f"{a}–{b}: open — our fighting strength{on_sea} is "
                f"{float(verdict.get('mover_effective') or 0):.0f} to "
                f"{coverer_label}'s {float(verdict.get('coverage') or 0):.0f}")
    if v == "landing":
        # NV-4 (§4.1a): the water is ours; the shore is not.
        return (f"{a}–{b}: the water is ours, but "
                f"{verdict.get('to_region', b)} is a defended enemy shore — "
                f"only a landing puts men on it, not a march")
    if v == "window":
        own_rec = (get_fleet(world, player) or {}) if player else {}
        # NV-12: the countdown finally names what the window DOES.
        return (f"{a}–{b}: open for "
                f"{_plural(int(own_rec.get('window_turns', 0) or 0), 'more turn')} "
                "while their fleet is drawn off (their watch halved; an army may "
                "march ashore without a landing)")
    if verdict.get("ratio"):
        return (f"{a}–{b}: closed — {coverer_label} holds "
                f"{the_sea}, fighting strength "
                f"{float(verdict.get('coverage') or 0):.0f} to our "
                f"{float(verdict.get('mover_effective') or 0):.0f}")
    if coverer_label:
        # NV-12 (recon trap 1): a destroyed fleet made the ratio falsy and
        # the row degraded to a bare "SHUT" — the worst-informed state
        # produced the least information. The coverer is still named.
        return (f"{a}–{b}: closed — {coverer_label} holds "
                f"{the_sea} and we have no fleet there to meet it")
    return f"{a}–{b}: closed"


def _small_corps(world, nation: str) -> List:
    """Corps under the transports' lift the Admiralty may COUNSEL — the
    Emperor's Guard excluded (FA-D16), largest first."""
    return sorted(
        (m for m in world.get_marshals_by_nation(nation)
         if 0 < int(m.strength) <= EXPEDITION_MAX_TROOPS
         and not sovereign_stays(m)),   # S14G-17: the one predicate
        key=lambda m: -int(m.strength))


def no_small_corps_line(world, nation: str) -> str:
    """NUI-2 (Sept 24, 2026): FA-D16's ruling reaches its last two surfaces.
    The lift counsel stopped offering the Emperor at slice 17, while the
    Admiralty's expedition term went on reading "march Napoleon (10,000) to
    a yard" at every 1805 boot and the region panel's withheld landing chip
    said "march one there" — his Guard is the only French corps under the
    lift. ONE sentence for both, for the moment no counselable corps is
    under the lift: it names the Guard when that is why, and the road that
    does exist (a new marshal's corps)."""
    from backend.game_logic.recruitment import RECRUIT_MARSHAL_CORPS
    new_corps = (f"a new marshal's {int(RECRUIT_MARSHAL_CORPS):,}-man corps "
                 f"is under it from the day he is raised")
    guard = [m for m in world.get_marshals_by_nation(nation)
             if 0 < int(m.strength) <= EXPEDITION_MAX_TROOPS
             and sovereign_stays(m)]   # S14G-17: the one predicate
    if guard:
        return (f"only {guard[0].name}'s Guard is under the "
                f"{EXPEDITION_MAX_TROOPS:,} lift, and the Emperor does not "
                f"sail on an expedition — {new_corps}")
    return (f"no corps of ours is under the {EXPEDITION_MAX_TROOPS:,} lift "
            f"— an expedition needs a smaller command, and only a garrison "
            f"sheds strength ({_GARRISON_DETACHMENT:,} at a time); "
            f"{new_corps}")


# NUI-2 (Sept 24, 2026) — "the fleet rides at anchor": the expedition's
# ROAD as buttons. The Admiralty rendered the expedition's gate terms and a
# corps list, but every step toward a sailing was still a sentence the
# player had to compose — "commission Mortier", "Davout, march to Brittany",
# "land Davout in Munster" — and the naval orders carry no marshal's voice
# to prompt them (the Admiralty does not object). Each button below is the
# SAME typed command the terminal takes, enabled by the SAME gate the
# executor reads (the §11.6 honest idiom): a shown button works; a withheld
# one says why.
EXPEDITION_CHIP_LANDINGS = 4   # the best landings listed; the map has the rest
EXPEDITION_CHIP_MARCHES = 2    # corps offered a march to a yard


# S14G-29 (Pre-Deploy S14h part 2, October 26, 2026): every Admiralty chip
# omitted its action price - the "march to the yard" link spent 2 of the turn's
# 4 actions and the player learned it from the counter (DD-B sea #1). The
# tree states AP elsewhere (the region panel's "Soult · 2 AP · 3 turns", the
# order replies); the Admiralty's chips now carry theirs at the point of
# choice. The price is the verb's REAL one - the world's own action table
# (`get_action_cost`, what `use_action` charges) and the pool the executor
# routes the verb to (`ADMIN_ACTIONS`: a keel, a yard, a commission spend the
# ADMINISTRATIVE pool) - never a number typed here.
def ap_price_words(world, action: str) -> str:
    """"2 actions" / "1 admin action" - the price of the verb `action` in the
    pool it is charged to (row PW, PW2-D1: no price tag says "AP")."""
    from backend.commands.meta_executor import ADMIN_ACTIONS
    price = int(world.get_action_cost(action))
    return _plural(price, "admin action" if action in ADMIN_ACTIONS else "action")


def ap_cost_note(world, action: str) -> str:
    """The chip's cost note: "(2 AP)" - rendered beside the label."""
    return f"({ap_price_words(world, action)})"


def _grid_distance(world, a: str, b: str) -> int:
    ra, rb = world.regions.get(a), world.regions.get(b)
    ga = getattr(ra, "grid_position", None) if ra is not None else None
    gb = getattr(rb, "grid_position", None) if rb is not None else None
    if not ga or not gb:
        return 0
    return abs(int(ga[0]) - int(gb[0])) + abs(int(ga[1]) - int(gb[1]))


# The lines of a march quote that ride its chip, in the REGION PANEL's order
# (`region_panel.gd` `_quote_notes`): the contact, the camp, what the march
# costs the corps as it stands, the detour, the campaign pay, the guarded
# ground, the front, the standing order's terms.
_MARCH_QUOTE_LINES = ("note", "camp", "departs", "march_cost", "detour", "pay", "guard",
                      "front", "terms")   # BA2-X21: the men the first march costs


def march_quote_notes(quote: Dict) -> List[str]:
    """S14G-29: the quote's rider lines, in the panel's order - then what it
    would REPLACE and whether he may object. One reader for the Admiralty's
    march chip; the same words the province panel prints."""
    parts = [str(quote.get(k) or "") for k in _MARCH_QUOTE_LINES]
    replaces = str(quote.get("replaces") or "")
    if replaces and not quote.get("already"):
        parts.append(f"replaces {replaces}")
    if str(quote.get("objection") or "none") == "possible":
        parts.append("he may object")
    return [p for p in parts if p]


def march_to_yard_chip(world, marshal, yard: str, road, yards) -> Dict:
    """S14G-29 (+ S14G-17): the "march to the yard" link, built from the
    QUOTE the order's own road gives (`order_quotes.march_quote`) - its price
    and its clock beside the label ("(2 AP · 4 turns)"), the camp / pay /
    front / guard / terms lines under it, and a withheld chip that says why.
    It spent 2 of the turn's 4 actions with no price shown (DD-B sea #1); the
    S14E-22 detour ask fires only for a road twice the direct one, so the
    price at the point of choice is the fix. No ask: a march is cheap and
    cancellable. S14G-17: the corps' own position is read in the rule's words
    ("Dumonceau at Paris - inland; nearest shore 2 provinces (Normandy)")."""
    from backend.commands.order_quotes import march_quote
    try:
        quote = march_quote(world, marshal, yard)
    except Exception as exc:
        _errors.report(exc, "naval.march_to_yard_chip: order_quotes.march_quote")
        quote = {"ok": True, "ap": int(marshal.strategic_order_ap(order_type="MOVE_TO")),
                 "turns": 0, "road": list(road or [])}
    steps = len(quote.get("road") or road or [])
    head = (f"{int(marshal.strength):,} men, {_plural(int(steps), 'province')} "
            f"to the yard — he embarks there")
    where = f"{marshal.name} at {marshal.location} — {embark_reason(world, marshal, yards)}"
    notes = [head, where] + march_quote_notes(quote)
    ok = bool(quote.get("ok")) and not quote.get("already")
    turns = int(quote.get("turns", 0) or 0)
    if ok:
        ap = int(quote.get("ap", 0) or 0)
        price = (f"({_plural(ap, 'action')} · "
                 f"{'this turn' if turns == 0 else _plural(turns, 'turn')})")
    else:
        # A refused quote carries no price (0) and no clock; the order's own
        # price is still what it WOULD cost (`strategic_order_ap`).
        ap = int(marshal.strategic_order_ap(order_type="MOVE_TO"))
        price = f"({_plural(ap, 'action')})"
    reason = ""
    if not ok:
        reason = (str(quote.get("refusal") or "")
                  or str(quote.get("note") or "")
                  or f"{marshal.name} is already marching to {yard}.")
    return {
        "command": f"{marshal.name}, march to {yard}",
        "label": f"{marshal.name}, march to {yard}",
        "enabled": ok, "reason": reason,
        "cost_note": price,
        "ap": ap,
        "turns": turns,
        "note": " · ".join(notes) if ok else "",
    }


def expedition_road_chips(world, player: str, yards: List[str],
                          ready_corps: List) -> List[Dict]:
    """The next step toward an expedition, as buttons, in the order a
    player takes them: land a ready corps (the best few landings — enemy
    shores first, then the odds, then the nearest); else march a corps
    under the lift to a yard (a lawful road, asked of the road law itself);
    else commission a marshal (the cheapest the gate would pass, disabled
    with the treasury's own refusal when it cannot pay yet)."""
    chips: List[Dict] = []
    if not yards:
        # SR-5b / NV-D9: the first step of the road is a yard — the button
        # raises it at the best site, or states why it cannot yet (the
        # executor's own `can_build` verdict, the §11.6 honest idiom).
        # Row FUN, S16: the ONE builder (`naval_yard_chips`), which THE
        # ADMIRALTY's own orders read once a yard is held (with none held it
        # offers the one best site).
        return naval_yard_chips(world, player)
    if ready_corps:
        ready = {m.name for m in ready_corps}
        rows = []
        # S14E-15: the shore that takes a begun formable road its next step
        # (Ulster, with Munster held) ranks before every other landing —
        # the road's own builder names it, so the Admiralty, the page and
        # the capture reply cannot disagree about which shore it is.
        from backend.game_logic.formations import road_notes
        road_shores = {
            p: r for r in road_notes(world)["roads"] if r["state"] == "open"
            for p in r["missing"]}
        for region, corps_list in expedition_landing_options(world, player).items():
            holder = _controller(world, region)
            enemy = bool(holder and holder != player
                         and world.is_at_war(player, holder))
            for corps in corps_list:
                if corps.get("marshal") not in ready:
                    continue
                rows.append((0 if region in road_shores else 1,
                             0 if enemy else 1, -int(corps.get("odds", 0)),
                             _grid_distance(world, str(corps.get("from", "")), region),
                             region, str(corps.get("marshal", "")), corps))
        rows.sort(key=lambda r: r[:6])
        # Row FUN, S16 (S16-37): every ready corps is offered its best landing
        # before any corps is offered a second. A smaller corps slips past
        # more easily, so with two corps ready every button went to the
        # smaller — and the corps this road had just marched to a yard ("he
        # embarks there") found none for itself.
        lead: Dict[str, int] = {}
        for at, row in enumerate(rows):
            lead.setdefault(row[5], at)
        firsts = sorted(lead.values())
        taken = set(firsts)
        order = firsts + [at for at in range(len(rows)) if at not in taken]
        for at in order[:EXPEDITION_CHIP_LANDINGS]:
            (_road, _enemy, _odds, _dist, region, who, corps) = rows[at]
            note = (f"{int(corps.get('odds', 0))} in 100 slip past · "
                    f"{int(corps.get('strength', 0)):,} men from "
                    f"{corps.get('from', '')}")
            # S14G-17: and why he may embark there (the rule in words).
            if corps.get("from_reason"):
                note += f" ({corps['from_reason']})"
            if region in road_shores:
                _r = road_shores[region]
                note += (f" · the next step on the road to "
                         f"{_r['display_name']} ({', '.join(_r['held'])} held)")
            # SR-5b (AAR-D7): the land chip names what would move its odds.
            if corps.get("levers"):
                note += f". {corps['levers']}"
            # S14G-31: and what winning the throw gets him there (the confirm
            # card's own sentence, built once on the row).
            if corps.get("prize"):
                note += f". If it lands: {corps['prize']}"
            chips.append({
                "command": f"land {who} in {region}",
                "label": f"Land {who} in {region}",
                "enabled": True, "reason": "",
                # S14G-29: the verb's price - an expedition is a real commitment.
                "cost_note": ap_cost_note(world, "naval_expedition"),
                "note": note,
            })
        return chips

    from backend.commands.strategic import issuance_road_refusal, plot_route
    under = [m for m in _small_corps(world, player)
             if m.location and m.location not in yards
             and not getattr(m, "captured_by", "")
             and not getattr(m, "administrative", False)]
    for marshal in under:
        best = None
        for yard in yards:
            road, verdict = plot_route(world, marshal, yard, use_weighted=True,
                                       want_verdict=True)
            if not road or issuance_road_refusal(world, marshal, yard,
                                                 "MOVE_TO", verdict):
                continue
            if best is None or (len(road), yard) < (len(best[1]), best[0]):
                best = (yard, road)
        if best is None:
            continue
        yard, road = best
        chips.append(march_to_yard_chip(world, marshal, yard, road, yards))
        if len(chips) >= EXPEDITION_CHIP_MARCHES:
            break
    if chips:
        return chips

    try:
        from backend.game_logic.recruitment import (
            RECRUIT_MARSHAL_CORPS, cheapest_commission_if_funded,
            check_commission, find_spawn_region, first_affordable_commission)
    except Exception as exc:
        _errors.report(exc, "naval.expedition_road_chips: import backend.game_logic.recruitment")
        return chips
    cand = (first_affordable_commission(world, player)
            or cheapest_commission_if_funded(world, player))
    if not cand:
        return chips
    name = str(cand.get("name") or "")
    if not name:
        return chips
    cost = int(cand.get("cost", 0) or 0)
    refusal = check_commission(world, player, cand)
    spawn = find_spawn_region(world, player) or "the capital"
    chips.append({
        "command": f"commission {name}",
        "label": f"Commission {name} ({cost:,}g)",
        "enabled": refusal is None,
        "reason": refusal or "",
        # S14G-29: a commission is an administrative act (+ the gold above).
        "cost_note": ap_cost_note(world, "recruit_marshal"),
        "note": (f"a {int(RECRUIT_MARSHAL_CORPS):,}-man corps raised at "
                 f"{spawn}, under the lift from the day he is raised — then "
                 f"march him to a yard" if refusal is None else ""),
    })
    return chips


def build_admiralty_report(world) -> Dict:
    """§9 — THE ADMIRALTY block: everything the ledger (and the map payload)
    renders, from the SAME functions the resolvers read (shown = applied).
    Fog ruling (recorded): fleet counts and postures are PUBLIC — period
    newspapers printed orders of battle."""
    player = getattr(world, "player_nation", None)
    report: Dict = {"active": bool(has_naval_layer(world))}
    if not report["active"] or not player:
        return report

    own = get_fleet(world, player)
    if own and int(own.get("ships", 0) or 0) > 0:
        laid = int(own.get("built_this_turn", 0) or 0)
        rate = build_rate(world, player)
        report["own_fleet"] = {
            "ships": int(own.get("ships", 0)),
            "readiness": int(own.get("readiness", 0)),
            "posture": str(own.get("posture", "guard")),
            "admiral": str(own.get("admiral", "")),
            "yards": controlled_dockyards(world, player),
            "build_rate": int(rate),
            "laid_this_turn": int(laid),
            "window_turns": int(own.get("window_turns", 0) or 0),
            # SR-5c: `diversion_used` kept for the payload's readers — it
            # now means "may not sail the feint this turn".
            "diversion_used": diversion_wait(world, player) > 0,
            "diversion_wait": int(diversion_wait(world, player)),
            "diversion_odds": int(diversion_odds(world, player)),
            "camp_turns": int(own.get("camp_turns", 0) or 0),
            "camp_strength": int(camp_strength(world, player)),
            "camp_provinces": list(own.get("camp_provinces") or []),
            # DDB-61: her station in one phrase, honest about a blockade on
            # her; and what stops the rot, when she rots.
            "posture_phrase": posture_phrase(world, player),
            "rot_line": rot_line(world, player),
            # DDB-59: the camp is a STATE, not an order — its count and why.
            "camp_line": camp_line(world, player),
            # RE-H (§6.5): a squadron at sea, its destination from the record
            "squadron_line": squadron_line(world, player),
        }
    else:
        report["own_fleet"] = None

    # The Blockade board — both directions, effects quoted (§9 v1.0.4).
    board: List[Dict] = []
    losses = blockade_trade_loss(world)
    for nation in blockaded_nations(world):
        blockader, coverage = blockader_against(world, nation)
        rec = get_fleet(world, nation) or {}
        effects = []
        loss = int(losses.get(nation, 0))
        if loss > 0:
            effects.append(f"trade {blockade_trade_words(world, nation)} (−{loss}/turn)")
        if int(rec.get("ships", 0) or 0) > 0:
            effects.append("the fleet pinned in port")
        if rec.get("island"):
            effects.append(f"war-weariness +{ISLAND_BLOCKADE_WE}/turn")
        board.append({
            "nation": nation,
            "blockader": blockader or "",
            "ours": bool(blockader == player),
            "against_us": bool(nation == player),
            "effects": ", ".join(effects) if effects else "ports watched",
        })
    report["blockade_board"] = board

    # Continental System closure (§5.1).
    target = trade_dominance_nation(world)
    if target:
        closure = closure_against(world, target)
        total_ports = continental_ports_total(world)
        # NV-5 legibility: the shipped board boots at 38.5% closure and the
        # lowest tier needs 40% — so the headline percentage was true and
        # did nothing, with no way to tell from the surface. Name the next
        # notch and what it costs, in ports, so the number is a target
        # rather than a decoration.
        next_threshold = None
        for pct, _tier in sorted(CS_WE_TIERS):
            if closure < pct:
                next_threshold = pct
                break
        report["continental_system"] = {
            "target": target,
            "closure_pct": int(round(closure * 100)),
            "tier": int(cs_closure_tier(closure)),
            "ports_closed": int(round(closure * total_ports)),
            "ports_total": int(total_ports),
            "next_tier_pct": (int(round(next_threshold * 100))
                              if next_threshold is not None else None),
            "ports_to_next_tier": (
                max(1, int(-(-(next_threshold * total_ports
                              - closure * total_ports) // 1)))
                if next_threshold is not None else None),
            # SR-5r RF-4b (T8): the clients counted ONLY by the lord's decree
            # (the Berlin Decree), named — `decree_clients`, the same test
            # `closure_against` applies.
            "decree_line": _decree_line(world, player, target),
            # The Tilsit clause's slice: the courts that keep the System as
            # members, named with their ports.
            "members_line": _members_line(world, target),
            # DDB-58: how a port closes, and which courts are still open.
            "rule_line": PORT_CLOSURE_RULE.format(target=_name_list([target])),
            "open_line": open_ports_line(world, target),
        }
        # SR5B-D1 (ruled September 28, 2026): what the System's endgame use
        # takes — the Congress of Paris's SHUT OUT reading — and which of her
        # corps keeps the Continent open today, named where it stands.
        from backend.game_logic import congress as _congress
        shut_out_line = _congress.admiralty_shut_out_line(world)
        if shut_out_line:
            report["continental_system"]["shut_out_line"] = shut_out_line

    # The Crossings verdict lines (§9 v1.0.1) — the SAME predicate the
    # movement gate reads. NUI: ONE sentence per crossing (`crossing_line`),
    # shared with the map's sea-link tooltip and the region panel's THE SEA
    # block, so three surfaces cannot describe one strait three ways.
    crossings: List[Dict] = []
    for key, verdict in sorted(link_verdicts(world, words=False).items()):
        a, b = key.split("|")
        crossings.append({"link_a": a, "link_b": b,
                          "verdict": verdict["verdict"],
                          "line": crossing_line(world, a, b, verdict, player)})
    report["crossings"] = crossings
    # NV-12: one legend + remedy line under the Crossings header (chosen
    # over per-row remedy tails — same clarity, less noise; §16 records the
    # deviation). The remedy copy previously fired ONLY on an attempted
    # march.
    # DDB-59: pooling is no order — an ally at war with the same foe adds
    # her sail on her own, and the legend says whose already counts.
    # Row FUN, S16 (FUN5-81's sweep): "opens by building warships at a
    # dockyard on its sea" sent the player looking for ships to put there. A
    # fleet is never moved; peace opens a crossing too; any yard builds.
    report["crossings_legend"] = (
        "red = closed · amber = only a landing can cross · gold = open for a "
        "short time. A strait is closed only while an enemy fleet holds its sea "
        "(stronger there than ours and our allies'). A fleet is never moved: it "
        "sails every sea where its country holds a dockyard. A closed crossing "
        "opens by peace with the court whose fleet holds its sea, or by building "
        "warships (a ship built at any of our dockyards joins the one fleet) — "
        + pooled_sail_clause(world, player)
        + " — or a small expedition slips past it.")

    # Honest gate terms IN ORDER (the §11.6 idiom) for the two gambles.
    own_ships = int((own or {}).get("ships", 0) or 0)
    # NV-6: each term carries its own NEGATIVE phrasing. The gate-terms
    # rows read as conditions ("+ the diversion not yet spent this war"),
    # which is right beside a tick — but a disabled chip renders
    # "<label> — <reason>", and reusing the condition text there said
    # "The Grand Diversion — the diversion not yet spent this war", i.e.
    # exactly backwards. Caught live.
    diversion_terms = diversion_terms_for(world, player)
    report["diversion_terms"] = diversion_terms
    report["diversion_available"] = all(t["met"] for t in diversion_terms)
    yards = controlled_dockyards(world, player)
    # NV-12 "The Clear Deck": the expedition's gate terms, evaluated against
    # the player's REAL candidates (the Diversion idiom). This list was
    # built at NV-6 and then read by NO surface at all — the Diversion
    # rendered its terms while the Expedition's were dropped. Term 2 is
    # honest availability: it names who qualifies, or who is over the lift
    # and by exactly how much.
    player_corps = list(world.get_marshals_by_nation(player))

    # Mirror the EXECUTOR's embark rule exactly (Aug 2026 health-check
    # audit): from home soil an expedition assembles at a controlled yard;
    # from ABROAD any coastal shore serves (the §4.3 beachhead return). The
    # old yards-only read told a player whose corps stood on a foreign
    # beach "march a corps to a yard" while the region panel offered him
    # the landing chip. DDB-21: the ONE rule, `embark_position_ok`.
    def _embark_ok(m) -> bool:
        return embark_position_ok(world, m, yards)

    # S14G-17 (Pre-Deploy S14h part 2, October 26, 2026): the list offered the
    # Emperor ("Davout, Ney, Lannes and Napoleon were listed ready", turn 10)
    # while the counsel said "the Emperor does not sail" - the list now leaves
    # out whom the counsel leaves out, through the ONE predicate
    # (`sovereign_stays`), and says so once (the term's detail below).
    ready_corps = sorted(
        (m for m in player_corps
         if 0 < int(m.strength) <= EXPEDITION_MAX_TROOPS
         and not sovereign_stays(m)
         and _embark_ok(m)),
        key=lambda m: -int(m.strength))
    over_corps = [m for m in player_corps
                  if int(m.strength) > EXPEDITION_MAX_TROOPS
                  and not sovereign_stays(m)
                  and _embark_ok(m)]
    # S14G-17: WHY each ready corps qualifies ("an allied shore"), in the
    # rule's words (`embark_reason`).
    embark_reasons = {m.name: embark_reason(world, m, yards) for m in ready_corps}
    if ready_corps:
        corps_detail = "ready: " + ", ".join(
            f"{m.name} ({int(m.strength):,} at {m.location} — "
            f"{embark_reasons[m.name]})"
            for m in ready_corps[:3])
    elif over_corps:
        smallest = min(over_corps, key=lambda m: int(m.strength))
        corps_detail = (
            f"{smallest.name} commands {int(smallest.strength):,} — "
            f"{int(smallest.strength) - EXPEDITION_MAX_TROOPS:,} over the "
            f"lift, and a garrison sheds only "
            f"{_GARRISON_DETACHMENT:,} at a time")
    else:
        # ── WO slice 6: the else-arm told the player to do something that
        # helps ONE corps in eight. Measured at the 1805 boot: no French
        # marshal stands at a yard OR on a coast, so this arm always fires
        # — and of the eight corps, seven are ABOVE the 15,000 lift, for
        # whom marching to a yard changes nothing, because `garrison` is
        # the only verb in the game that reduces a marshal's strength and
        # it detaches a fixed 3,000 against a nation-wide cap of 3.
        # "March a corps to a yard" was, for seven of eight, a road that
        # leads to the over-lift refusal. It now names WHICH corps the
        # advice is for, and says plainly when the only one is the
        # sovereign.
        _under = _small_corps(world, player)
        if not _under:
            corps_detail = no_small_corps_line(world, player)
        elif yards:
            corps_detail = (
                "march "
                + ", ".join(f"{m.name} ({int(m.strength):,})"
                            for m in _under[:3])
                + " to a yard — "
                + ("; ".join(yards[:3]) if len(yards) <= 3
                   else "; ".join(yards[:3]) + f"; and {len(yards) - 3} more")
                # S14G-17: and why each stands where he cannot embark
                # ("Ney at Dresden — inland; nearest shore 2 provinces
                # (Moravia)") - the failed term's own reason. (The yard list
                # ended in " …"; a full stop after an ellipsis read "….")
                + ". " + corps_embark_reasons(world, _under[:3], yards) + ".")
        else:
            # SR-5b / NV-D9: "take or build one" named a building that did
            # not exist; the build half now names its site and price.
            _road = yard_road_clause(world, player)
            corps_detail = (
                "we hold no dockyard to embark from — take one"
                + (f", or {_road}" if _road else ""))
    # S14G-17: the Emperor, said ONCE - the sentence the counsel carries
    # (`no_small_corps_line` already says it when his Guard is the only corps
    # under the lift).
    _stays = sovereign_left_out_line(world, player, yards)
    if _stays and "does not sail" not in corps_detail:
        corps_detail = corps_detail.rstrip(".") + f". {_stays}."
    # Verify-fleet copy corrections (Aug 2026): term 1 is scoped to HOME
    # embarkation (the executor's abroad arm has no yard requirement), and
    # term 2 names both lawful embark states.
    expedition_terms = [
        {"text": "a dockyard under our flag (to embark from home soil)",
         "met": bool(yards),
         "detail": (", ".join(yards) if yards else
                    "take one" + (f", or {yard_road_clause(world, player)}"
                                  if yard_road_clause(world, player) else ""))},
        {"text": (f"a corps of {EXPEDITION_MAX_TROOPS:,} men or fewer at a "
                  "yard, or on a shore abroad or of ours across the water"),
         "met": bool(ready_corps), "detail": corps_detail},
    ]
    report["expedition_terms"] = expedition_terms
    # The numbers a captain would ask before sailing — from the SAME
    # constants the resolver rolls (shown = applied).
    report["expedition_notes"] = [
        ("odds fall with corps size and the hostile fleet's fighting "
         "strength — ships × readiness"),
        # Shown = applied (Aug 2026 health-check audit): only the TURNED-BACK
        # arm pays the readiness penalty (NAVAL_SPEC §Descent); the
        # intercepted arm fights a fleet action instead. The old "either
        # way" promised a charge the resolver never applies.
        (f"a failed run: intercepted ~{int(EXPEDITION_INTERCEPT_LOSS * 100)}% "
         f"of the corps lost, turned back ~{int(EXPEDITION_TURNBACK_LOSS * 100)}% "
         f"— and the fleet's readiness −{EXPEDITION_TURNBACK_READINESS} if she "
         f"is turned back; an intercepted run also brings the fleet to action "
         f"({fleet_action_rule_phrase()})"),
    ]
    # S14E-15: the landing's terms name a formable road the bloc has begun —
    # the Free Ireland player on Munster is told Ulster is a march away, not
    # a landing, and that the carve is authored at a table while the war
    # runs. The road's own sentence, from the ONE builder (a corps on the
    # held province is never offered the land-adjacent shore as a chip).
    from backend.game_logic.formations import road_notes
    _road_ctx = road_notes(world)
    for _road in _road_ctx["roads"]:
        if _road.get("state") == "ready":
            continue  # whole-held: no shore to point at (the war card says it)
        report["expedition_notes"].append(_road["text"])
    # S14G-31: and the carve the bloc has not begun - the FIRST landing's
    # pointer (the begun roads above say the next step; a prospect says the
    # whole), the same builder's row.
    for _prospect in _road_ctx.get("prospects", []):
        report["expedition_notes"].append(_prospect["text"])
    # Payload-driven client numbers (the client's hardcoded fallbacks were
    # duplicated backend constants — trap 8 of the NV-12 recon).
    report["ship_cost"] = int(SHIP_COST)
    report["camp_required"] = int(DESCENT_CAMP_MIN_TROOPS)

    # ── NV-6: the chips (§9's "usability" clause, the §11.6 honest idiom) ──
    # Every naval verb but `build_fleet` was typed-command only. Each chip
    # below carries the SAME typed command a player would write and the
    # SAME gate the executor applies, so a shown chip is a chip that works
    # and a withheld one says why in present tense.
    chips: List[Dict] = []
    if own and own_ships > 0:
        posture = str(own.get("posture", "guard"))
        if posture == "blockade":
            chips.append({
                "command": "guard home waters",
                "label": "Recall to home waters",
                "reason": "", "enabled": True,
                # S14G-29: the posture order's price, from the table.
                "cost_note": ap_cost_note(world, "set_fleet_posture"),
                "note": "covers every crossing touching our own coast"})
        else:
            blockadable = [n for n in world.get_nations_at_war_with(player)
                           if get_fleet(world, n) is not None]
            # ── WO-14 (row WO slice 6): the chip forecasts HONESTLY ──────
            # It named every at-war court with a naval row and said
            # "closes" all of them. Measured at the boot: "closes Austria,
            # Britain, Russia", where Britain needs 125.0 against our 31.5.
            #
            # It reads `blockade_forecast`, NOT `blockaded_nations()`: this
            # chip renders only while we are still on `guard`, and at that
            # moment `blockaded_nations()` returns the courts BRITAIN is
            # pinning — France, Holland and Spain — so a literal reading
            # would have told the player her own blockade closes her own
            # harbours. The forecast is pure and never touches posture,
            # which is exactly what makes it safe to ask here.
            #
            # The chip stays ENABLED when the order closes nobody: the
            # order is still legal and still uncovers our coast. Honest
            # availability means saying what it will do, not hiding it.
            _fc = blockade_forecast(world, player)
            if _fc["closes"]:
                _note = "closes " + _name_list(
                    [r["nation"] for r in _fc["closes"]])
                if _fc["beyond_reach"]:
                    _r = _fc["beyond_reach"][0]
                    _note += (f" — not {_name_list([_r['nation']])} "
                              f"({_r['ours']:.0f} against her, "
                              f"{_r['needed']:.0f} needed)")
            elif _fc["beyond_reach"]:
                _r = _fc["beyond_reach"][0]
                _note = (f"closes no enemy port — {_name_list([_r['nation']])} "
                         f"needs {_r['needed']:.0f} and we can bring "
                         f"{_r['ours']:.0f}")
            else:
                # Row FUN, S16: with no navy to close, the button said "no
                # enemy at sea to blockade" and was greyed — for an order the
                # game takes (WO-14 pins it). It is lit, and says what it does.
                _note = ("" if blockadable else "closes no enemy port — "
                         + ("no enemy of ours keeps a navy"
                            if world.get_nations_at_war_with(player) else "we are at peace"))
            # DDB-61 (Pre-Deploy S13b part 4): the order's price BEFORE the
            # order — the rot and the unguarded coast were said only once it
            # was spent (the sea #10).
            _price = ["our own coasts go unguarded"]
            if _fc.get("self_blockaded_by"):
                _price.append(
                    f"{_name_list([_fc['self_blockaded_by']])} still pins her — "
                    f"her crews rot {READINESS_TICK} a turn at anchor whatever "
                    f"her station")
            _note = "; ".join([p for p in [_note] + _price if p])
            chips.append({
                "command": "blockade the enemy",
                "label": "Blockade the enemy",
                "enabled": True, "reason": "",
                "cost_note": ap_cost_note(world, "set_fleet_posture"),   # S14G-29
                "note": _note})
    else:
        # NV-12 (recon trap 9): the whole list used to be gated on
        # own_ships > 0 — which deleted the Orders header, every
        # disabled-with-reason chip AND the embark hint for exactly the
        # player who needs the explanation most. The fleetless state now
        # reads as present-but-locked, never as missing.
        chips.append({
            "command": "blockade the enemy",
            "label": "Blockade the enemy",
            "enabled": False,
            "reason": "we keep no fleet in commission",
            "cost_note": ap_cost_note(world, "set_fleet_posture"),   # S14G-29
            "note": ""})
    # The Diversion chip stands OUTSIDE the fleet gate: its own terms carry
    # the fleetless reason.
    if not report["diversion_available"]:
        unmet = [t.get("unmet") or t["text"]
                 for t in diversion_terms if not t["met"]]
        chips.append({
            "command": "order the diversion",
            "label": "The Grand Diversion",
            "enabled": False,
            "reason": "; ".join(unmet),
            "cost_note": ap_cost_note(world, "naval_diversion"),   # S14G-29
            "note": ""})
    else:
        # The verb does NOT require a staged camp, and deliberately is
        # not being made to — but spending a once-per-war card to open
        # two turns of water with no army on the beach is a trap, so
        # the chip says so instead of quietly letting it happen.
        note = (f"{diversion_odds(world, player)} in 100 at readiness "
                f"{int((own or {}).get('readiness', 0) or 0)} — and again "
                f"{DIVERSION_WAIT_TURNS} turns after, whatever the outcome")
        if not camp_staged(world, player):
            note += "; no army is staged to use the open water"
        # FA-31: and what the 45% actually BUYS. The staging warning above
        # is keyed on the camp; whether the window opens anything is keyed
        # on readiness, and the two are orthogonal — measured over fifteen
        # turns they disagreed on five, in both directions.
        clause = window_forecast_clause(world, player)
        if clause:
            note += f"; {clause}"
        # S14E-14: and what a failure costs in ships — the same forecast the
        # card and the ledger quote (`diversion_failure_clause`).
        price = diversion_failure_clause(world, player)
        if price:
            note += f"; {price[0].lower()}{price[1:]}"
        chips.append({
            "command": "order the diversion",
            "label": "The Grand Diversion",
            "enabled": True, "reason": "",
            "cost_note": ap_cost_note(world, "naval_diversion"),   # S14G-29
            "note": note})
    # NV-12: the keel chip — build_fleet was region-panel-only, and that
    # chip is region-scoped in appearance while nation-scoped in effect
    # (recon gap 11). THE ADMIRALTY is its honest, nation-scoped home; the
    # gate composes check_build_fleet (the executor's own validator) with
    # the executor's treasury check, so enabled state IS the executor gate.
    build_reason = build_ships_refusal(world, player) or None
    # Row FUN, S16 (FUN5-81): the yard through the ONE rule (`keel_yard`) —
    # a closed strait's way through names the same yard, or neither names one.
    keel_at = keel_yard(world, player)
    build_label = (f"Lay down ships ({SHIP_COST}g at {keel_at})"
                   if keel_at else f"Lay down ships ({SHIP_COST}g)")
    chips.append({
        "command": "build ships",
        "label": build_label,
        "enabled": build_reason is None,
        "reason": "" if build_reason is None else build_reason,
        # S14G-29: gold was the only price the label carried; a keel is also
        # one ADMINISTRATIVE action (`ADMIN_ACTIONS`).
        "cost_note": ap_cost_note(world, "build_fleet"),
        "note": ("a keel joins the fleet at green readiness"
                 if build_reason is None else "")})
    # Row FUN, S16 (the user: "assure ships have ui for all actions"): the
    # yard's button, here once we hold a yard (with none it is the first step
    # of the expedition's road below — one button, never two).
    chips.extend(naval_yard_chips(world, player) if yards else [])
    report["chips"] = chips

    # The expedition needs a DESTINATION, and the map is where a
    # destination is chosen — so its chip lives on the region panel (see
    # `expedition_landings` in map_naval_overlay) and the Admiralty block
    # only names the corps that are ready to sail and where from.
    # Verify-fleet correction (Aug 2026): built from the SAME mirrored
    # predicate as the gate term above — the old yards-only read made the
    # Admiralty tab disagree with itself (term said Ney ready on a foreign
    # beach, this list omitted him).
    report["embark_ready"] = [
        {"marshal": m.name, "strength": int(m.strength),
         "location": m.location,
         # S14G-17: why he may embark where he stands, in the rule's words.
         "reason": embark_reasons[m.name]}
        for m in ready_corps]
    report["expedition_chips"] = expedition_road_chips(world, player, yards,
                                                       ready_corps)
    return report


def map_naval_overlay(world) -> Dict:
    """§9 v1.0.4 — the two MAP render arms, riding the map summary payload:
    sea-link verdict tint (player perspective) + the port blockade glyph on
    blockaded nations' dockyard provinces. Fog-clean (Q4: public data).

    NUI "The Admiralty on the Map" (September 23, 2026) — three more arms on
    the same payload: every verdict entry carries the Admiralty's OWN
    crossing sentence (`crossing_line`) for the sea-link tooltip, `fleets`
    puts every fleet in commission on the map at its senior yard (public
    counts — the §9 fog ruling: period newspapers printed orders of battle),
    and `player_summary` is the top bar's Admiralty chip."""
    if not has_naval_layer(world):
        return {"sea_link_verdicts": [], "blockaded_ports": [],
                "expedition_blocked": {}, "fleets": [],
                "player_summary": {"active": False},
                "crossings": [], "seas": [], "straits": []}
    player = getattr(world, "player_nation", None)
    verdicts = []
    for key, v in sorted(link_verdicts(world, words=False).items()):
        a, b = key.split("|")
        verdicts.append(_verdict_entry(world, a, b, v, player))
    # Row FUN, FUN-5: every crossing on the map — the voyages and the straits,
    # not only those touching our shore — for the sea map mode's tint and the
    # march predictor; and the four seas' plates (`seas.sea_rows`).
    crossings = []
    if player:
        for pair in sorted(_seas.gated_pairs(world), key=_link_key):
            a, b = sorted(pair)
            origin, dest = _player_travel_direction(world, player, a, b)
            v = crossing_check(world, player, origin, dest, words=False)
            v["from_region"], v["to_region"] = origin, dest
            crossings.append(_verdict_entry(world, a, b, v, player))
    ports: List[str] = []
    for nation in blockaded_nations(world):
        # SR-5b / NV-D9: a raised yard is a port the blockade shuts too.
        for prov in nation_dockyards(world, nation):
            if _controller(world, prov) == nation:
                ports.append(prov)
    return {"sea_link_verdicts": verdicts,
            "crossings": crossings,
            "seas": _seas.sea_rows(world, player) if player else [],
            "straits": _seas.strait_rows(world, player) if player else [],
            "blockaded_ports": sorted(set(ports)),
            "fleets": fleet_pieces(world),
            "player_summary": player_naval_summary(world, verdicts),
            # The region panel's honest chip (§9): player-controlled build
            # sites + the live price, never hardcoded client-side.
            "player_dockyards": (controlled_dockyards(world, player)
                                 if player else []),
            # Row FUN, S16 (FUN5-81): the yard a keel is laid at, by the ONE
            # rule (`keel_yard`) — the region panel's note read the list's
            # first entry for itself.
            "keel_yard": keel_yard(world, player) if player else "",
            "ship_cost": int(SHIP_COST),
            # S14G-29: and the actions those two chips spend (a keel and a
            # raised yard are ADMINISTRATIVE acts) - the verb's own price from
            # the table, for the region panel's keel and yard chips.
            "ship_ap_note": ap_cost_note(world, "build_fleet"),
            "yard_ap_note": ap_cost_note(world, "build"),
            # CN-4: the dockyard chip's gate — the Admiralty's own
            # (`build_ships_refusal`), "" when a keel would be laid.
            "ship_build_refusal": (build_ships_refusal(world, player)
                                   if player else ""),
            # NV-6: {region: [{marshal, strength, odds}]} — which corps may
            # land HERE and at what odds, resolved server-side through the
            # same eligibility the executor applies and the same
            # `expedition_slip_odds` the confirm quotes and the resolver
            # rolls (shown = applied). A chip that appears is a chip that
            # sails; the region panel never guesses.
            "expedition_landings": (expedition_landing_options(world, player)
                                    if player else {}),
            # NV-12: the honest-availability partner — why a coastal province
            # got NO landing chip (the executor's own gates, named).
            "expedition_blocked": (expedition_blocked_reasons(world, player)
                                   if player else {})}


def _verdict_entry(world, a: str, b: str, v: Dict, player: Optional[str]) -> Dict:
    """One crossing's row on the map payload (`sea_link_verdicts`,
    `crossings`): the verdict, the Admiralty's own sentence, and — Row FUN,
    FUN-5 — what kind of crossing it is, its sea and a strait's name."""
    return {
        "link_a": a, "link_b": b, "verdict": v["verdict"],
        "line": crossing_line(world, a, b, v, player),
        "coverer": str(v.get("coverer") or ""),
        "from_region": str(v.get("from_region") or a),
        "to_region": str(v.get("to_region") or b),
        "kind": str(v.get("kind") or "voyage"),
        "sea": str(v.get("sea") or ""),
        "strait": str(v.get("strait") or ""),
    }


def fleet_pieces(world) -> List[Dict]:
    """NUI — the fleets on the map. One row per fleet IN COMMISSION (ships >
    0), drawn at its `station`: the senior dockyard the nation still
    controls — `keel_yard`, the first by the ALPHABET (the NUI landing
    record, NAVAL_SPEC §17.1: Bordelais for France, Cornwall for Britain),
    the same yard the keel chip names. The piece only MARKS that yard: a
    fleet is never moved, and counts in every sea its court holds a yard on
    (row FUN, S16 — FUN5-81). The client draws the
    piece at that yard's registry `port_anchor` — on the water off its
    shore (NUI-2) — never at the province centre. A fleet whose every
    yard has fallen has no station and is not drawn — the ledger still
    lists it. Public counts and postures (the §9 fog ruling); the only
    player-relative field is `at_war_with_player`, which every enemy corps
    on the map already carries (CX-R2)."""
    player = getattr(world, "player_nation", None)
    blockaded = list(blockaded_nations(world))
    blockader_of: Dict[str, str] = {}
    for nation in blockaded:
        who, _cov = blockader_against(world, nation)
        if who:
            blockader_of[nation] = who
    out: List[Dict] = []
    # GE-1 E3: a dead court's fleet is not drawn (display only).
    _active = (set(world.get_active_nations())
               if getattr(world, "sandbox_mode", False) else None)
    # Row FUN, FUN-5 (FUN5-37): one pass over the yards for every fleet's
    # seas (golden rule 8), read by each piece's `counts_line`.
    seas_map = (_seas.fleet_seas_map(world)
                if _seas._on_europe(world) and not _seas._counts_everywhere(world) else None)
    for nation, rec in iter_fleets(world):
        if _active is not None and nation not in _active:
            continue
        blockading = sorted(n for n, who in blockader_of.items() if who == nation)
        out.append({
            "nation": nation,
            # The adjectival name every naval sentence uses ("the Royal
            # Navy", "the French fleet") — never "the France fleet", the
            # NV-4 copy defect; the client renders this, not the tag.
            "label": _fleet_label(nation, rec),
            "ships": int(rec.get("ships", 0) or 0),
            "readiness": int(rec.get("readiness", 0) or 0),
            "posture": str(rec.get("posture", "guard") or "guard"),
            "admiral": str(rec.get("admiral", "") or ""),
            "station": keel_yard(world, nation),   # FUN5-81: the ONE rule
            "is_player": bool(player and nation == player),
            "at_war_with_player": bool(
                player and nation != player and world.is_at_war(player, nation)),
            "blockaded_by": str(blockader_of.get(nation, "")),
            "blockading": blockading,
            "island": bool(rec.get("island")),
            # FUN5-37: its fighting strength (the figure the sea plates add
            # up), whose side it counts on, and the seas it counts in, in words
            "counts_line": _seas.fleet_counts_line(world, nation, rec, seas_map, player),
            # ...and what its blockade costs ("" when none)
            "blockade_line": fleet_blockade_line(world, nation, blockader_of.get(nation, ""),
                                                 player),
        })
    return sorted(out, key=lambda r: (-r["ships"], r["nation"]))


_FEW_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}


def fleet_blockade_line(world, nation: str, blockader: str,
                        player: Optional[str]) -> str:
    """Row FUN, FUN-5 (FUN5-37): what a blockade costs the fleet's court, in
    words, for the fleet's hover — M3b's readers saw "Blockaded by Britain"
    in red and could not tell what it did. "Blockaded by the Royal Navy: our
    trade is halved, and our yards build one ship a turn, not two." """
    if not blockader:
        return ""
    whose = "our" if player and nation == player else "its"
    slow, full = int(SHIP_BUILD_RATE_BLOCKADED), int(SHIP_BUILD_RATE)
    return (f"Blockaded by {_fleet_label(blockader, {})}: {whose} trade is "
            f"{blockade_trade_words(world, nation)}, and {whose} yards build "
            f"{_FEW_WORDS.get(slow, str(slow))} ship{'' if slow == 1 else 's'} a turn, "
            f"not {_FEW_WORDS.get(full, str(full))}.")


def player_naval_summary(world, verdicts: Optional[List[Dict]] = None) -> Dict:
    """NUI — the top bar's Admiralty chip: what the player's fleet is, and
    the one thing about the sea that matters right now (blockaded / a window
    open / N crossings closed to us). `line` is the chip's tooltip; the client runs
    it through the nation-name humaniser. Dormant worlds get `active: False`
    and the chip stays hidden."""
    player = getattr(world, "player_nation", None)
    if not player or not has_naval_layer(world):
        return {"active": False}
    if verdicts is None:
        verdicts = [{"verdict": v["verdict"]}
                    for v in link_verdicts(world, words=False).values()]
    own = get_fleet(world, player) or {}
    ships = int(own.get("ships", 0) or 0)
    counts = {"shut": 0, "landing": 0, "window": 0, "open": 0}
    for entry in verdicts:
        v = str(entry.get("verdict", ""))
        if v in ("open", "open_ratio"):
            counts["open"] += 1
        elif v in counts:
            counts[v] += 1
    blockader, _cov = (blockader_against(world, player)
                       if player in blockaded_nations(world) else (None, 0.0))
    blockading = sorted(n for n in blockaded_nations(world)
                        if blockader_against(world, n)[0] == player)
    window = int(own.get("window_turns", 0) or 0)
    if ships > 0:
        # FUN5-38: "ships of the line", the map key's words, not the period's "sail"
        head = (f"{own.get('admiral') or 'The fleet'} · {ships} ships of the "
                f"line · readiness {int(own.get('readiness', 0) or 0)} · "
                f"{str(own.get('posture', 'guard') or 'guard')}")
    else:
        head = "No fleet in commission"
    tails = []
    if blockader:
        tails.append(f"blockaded by {blockader}")   # row FUN, FUN-5: plain words
    if blockading:
        tails.append("blockading " + ", ".join(blockading))
    if window > 0:
        tails.append(f"a window is open — {_plural(int(window), 'more turn')}")
    if counts["shut"]:
        tails.append(f"{_plural(int(counts['shut']), 'crossing')} closed to us")
    if counts["landing"]:
        tails.append(f"{_plural(int(counts['landing']), 'defended shore')}")
    return {
        "active": True,
        "ships": ships,
        "readiness": int(own.get("readiness", 0) or 0),
        "posture": str(own.get("posture", "guard") or "guard"),
        "admiral": str(own.get("admiral", "") or ""),
        "blockaded_by": str(blockader or ""),
        "blockading": blockading,
        "window_turns": window,
        "shut": int(counts["shut"]),
        "landing": int(counts["landing"]),
        "window": int(counts["window"]),
        "open": int(counts["open"]),
        "line": head + (" — " + "; ".join(tails) if tails else ""),
    }


# S14G-31 (Pre-Deploy S14h part 2, October 26, 2026): the expedition's confirm
# card priced the throw (the odds) and the failure (30% lost, the fleet action)
# and never the PRIZE: the success branch is the capture pipeline for undefended
# soil, a fight or "the beachhead is contested" for a garrison or a marshal, and
# a corps under the raiding-party floor holds no homeland it walks onto - the
# player (DD-B sea #5, turn 6) found out what winning got him only afterwards.
# `landing_prize_clause` is that sentence, built ONCE from the facts the success
# branch reads (the formable's own road record, the intel the player holds, the
# movement law's floor constant); the confirm card, the Land chips, the
# Admiralty's chips and the diversion's sibling read it, none composes their own.
def landing_ashore_clause(world, nation: str, target: str) -> Tuple[str, Optional[bool]]:
    """(sentence, defended) for the shore at `target`, FOG-HONEST: below
    PARTIAL the province is unscouted and nothing is said of it
    (``defended`` None); in sight, the garrison the fog admits (exact on a FULL
    read, a band on PARTIAL) and the corps in view. ``defended`` is True when a
    garrison that fights or a corps stands in view (a battle, so the floor is
    moot), False when the shore is in view and open."""
    from backend.models.intel import PARTIAL, VISIBILITY_PRIORITY
    intel = world.get_region_intel(target)
    if VISIBILITY_PRIORITY.get(intel.visibility, 0) < VISIBILITY_PRIORITY[PARTIAL]:
        return "what waits ashore is unscouted", None
    from backend.display_names import humanize_entity_name
    from backend.game_logic import garrison_report
    region = world.regions.get(target)
    bits: List[str] = []
    form, value = garrison_report.garrison_view(world, target, nation)
    if form == "exact":
        bits.append(f"a garrison of {int(value):,}")
    elif form == "band":
        bits.append(f"a garrison ({value})")
    corps = 0
    for foe in world.get_visible_enemies_in_region(target, nation):
        corps += 1
        if isinstance(foe, dict):
            bits.append(f"{humanize_entity_name(str(foe.get('name') or ''))} "
                        f"({foe.get('strength_band') or 'a force'})")
        else:
            bits.append(f"{humanize_entity_name(foe.name)} ({int(foe.strength):,})")
    # Fog-honest: only what the player's read admits decides it. An exact
    # garrison (FULL, or our own) is asked the attack's one predicate; a
    # garrison seen only as a band is a garrison standing in view - a fight to
    # expect - and decides nothing finer than that.
    defended = bool(corps) or (
        form == "band"
        or (form == "exact" and region is not None
            and garrison_report.garrison_fights(region)))
    if not bits:
        return "nothing is in view ashore", False
    return "in view ashore: " + " and ".join(bits), bool(defended)


def landing_floor_clause(world, marshal, target: str) -> str:
    """The raiding-party floor (`movement_executor.RAIDING_PARTY_FLOOR`, the
    constant the walk-in and the landing both read - never a literal) in THIS
    corps' terms: said only when his men are under it and the province is one
    the rule refuses him (`raiding_party_holds_no_ground`)."""
    if marshal is None:
        return ""
    from backend.commands.movement_executor import (
        RAIDING_PARTY_FLOOR, raiding_party_holds_no_ground)
    from backend.display_names import humanize_entity_name
    if not raiding_party_holds_no_ground(marshal, world.regions.get(target), world):
        return ""
    return (f"{humanize_entity_name(marshal.name)}'s {int(marshal.strength):,} "
            f"men are under {int(RAIDING_PARTY_FLOOR):,} — a corps that "
            f"small holds no homeland province it walks onto")


def landing_region_prize(world, nation: str, target: str,
                         notes: Optional[Dict] = None) -> Tuple[str, Optional[bool]]:
    """The REGION half of the prize (the same for every corps that sails
    there): the formable's pointer (`formations.road_note_for` - a begun road's
    next step or an unbegun carve's prospect, one builder) and what waits
    ashore. ("", None) when the shore is not an enemy's: our own soil is the
    beachhead return, a host's is paid campaign (`campaign_pay_line`), and
    neither is a prize to win."""
    holder = _controller(world, target)
    if (not holder or holder == nation or target not in world.regions
            or not world.is_at_war(nation, holder)):
        return "", None
    from backend.game_logic.formations import road_note_for
    parts: List[str] = []
    road = road_note_for(world, target, notes)
    if road:
        parts.append(road)
    ashore, defended = landing_ashore_clause(world, nation, target)
    parts.append(ashore)
    return "; ".join(parts), defended


def landing_prize_clause(world, nation: str, target: str, marshal=None,
                         notes: Optional[Dict] = None,
                         shore: Optional[Tuple[str, Optional[bool]]] = None) -> str:
    """S14G-31: what winning the throw GETS the corps at `target` - "Ulster is
    half of the Ireland carve (with Munster) — hold both while the war
    with Britain runs and Britain can be made to erect it at a table; what
    waits ashore is unscouted; Dumonceau's 4,100 men are under 5,000 — a corps
    that small holds no homeland province it walks onto" (no full stop). ""
    when the shore is not an enemy's. The floor is said only when the shore is
    not known to be defended (a battle won takes ground at any size).
    `shore` is the region half already asked (the Land chips' loop asks it
    once per shore, not once per corps)."""
    region_part, defended = (shore if shore is not None else
                             landing_region_prize(world, nation, target, notes))
    if not region_part:
        return ""
    floor = "" if defended else landing_floor_clause(world, marshal, target)
    return f"{region_part}; {floor}" if floor else region_part


def landing_corps_for(world, nation: str, dest: str, prefer: str = "") -> List[str]:
    """Row FUN, FUN-1 (November 25, 2026): the corps that could sail for ONE
    shore — `expedition_landing_options`' own eligibility, asked of `dest`
    alone (GR8: a refused march's card never sweeps the map) — with `prefer`
    first when he is among them, then the larger corps. A march refused at a
    sea crossing offers the first as its landing button. The review (FUN-1,
    lane B): a corps that may sail but cannot act this turn (out of actions,
    broken, engaged — `order_state_refusal(…, "land")`) goes behind those
    that can, as the region panel's own rows rank them."""
    if not landing_shore_ok(world, nation, dest):
        return []
    yards = set(controlled_dockyards(world, nation))
    fits = []
    for marshal in world.get_marshals_by_nation(nation):
        if not (0 < int(marshal.strength) <= EXPEDITION_MAX_TROOPS) or sovereign_stays(marshal):
            continue
        if dest == marshal.location or not embark_position_ok(world, marshal, yards):
            continue
        origin = world.regions.get(marshal.location)
        if origin is not None and dest in (getattr(origin, "adjacent_regions", []) or []) \
                and not is_sea_link(world, marshal.location, dest):
            continue   # march there; the fleet is for what feet cannot
        fits.append(marshal)
    from backend.commands.state_probe import order_state_refusal
    ready = {m.name: not order_state_refusal(world, m, "land") for m in fits}
    fits.sort(key=lambda m: (not ready[m.name], m.name != prefer, -int(m.strength), m.name))
    return [m.name for m in fits]


def landing_shore_ok(world, nation: str, dest: str) -> bool:
    """Row FUN, FUN-1: whether `dest` takes a landing by `nation` at all — a
    fleet to carry it, a coast, and a shore the executor's consent gate lets
    us land on (our own, an enemy's, or a host's). The landing button and its
    dimmed reason are asked only of a shore that passes (the review, lane B: a
    corps's own reason must never stand for a shore that takes no landing)."""
    if not has_naval_layer(world) or not get_fleet(world, nation):
        return False
    region = world.regions.get(dest)
    if region is None or not getattr(region, "is_coastal", False):
        return False
    if not sails_no_sea(world, nation) and not fleet_reaches_shore(world, nation, dest):
        return False   # Row FUN, FUN-5: our ships do not sail its sea
    holder = _controller(world, dest)
    return not (holder and holder != nation
                and not world.is_at_war(nation, holder)
                and not is_expedition_host(world, nation, holder))


def landing_blocker_line(world, marshal) -> str:
    """Row FUN, FUN-1 (November 25, 2026): why `marshal` himself cannot sail,
    in plain words ("" when he can) — the dimmed landing button's reason on a
    refused crossing's card. The rules are the embark rule's own (`_embark_at`,
    `nearest_embark_shore`): from our own soil joined to France by land a
    landing sails only from a dockyard; from anywhere else, any coast. A corps
    that has just taken Rumelia stands on our own soil — he marches to the
    nearest shore he can sail from."""
    if sovereign_stays(marshal):
        return "the Emperor does not sail"
    strength = int(getattr(marshal, "strength", 0) or 0)
    if strength > EXPEDITION_MAX_TROOPS:
        return (f"his {strength:,} men are more than the transports' "
                f"{EXPEDITION_MAX_TROOPS:,}")
    yards = set(controlled_dockyards(world, marshal.nation))
    if embark_position_ok(world, marshal, yards):
        return ""
    region = world.regions.get(getattr(marshal, "location", None))
    coastal = bool(region is not None and getattr(region, "is_coastal", False))
    head = ("our own soil sails only from a dockyard" if coastal
            else "he stands inland")
    if coastal and not on_home_soil(world, marshal.nation, marshal.location):
        # Row FUN, FUN-5: a shore abroad on a sea our ships do not sail.
        _here = " or ".join(_seas.sea_name(s) for s in
                            (_landing_seas(world, marshal.location) or ()))
        head = f"our ships do not sail {_here}"
    near = nearest_embark_shore(world, marshal.nation, marshal.location, yards)
    if near is None:
        return f"{head}, and no shore he can sail from is within reach"
    steps, shore = near
    return (f"{head} — the nearest shore he can sail from is {shore}, "
            f"{_plural(int(steps), 'march')} away")


def expedition_landing_options(world, nation: str) -> Dict[str, List[Dict]]:
    """NV-6 — the region panel's landing chips. Mirrors
    NavalExecutor._resolve_expedition_target's eligibility exactly: a
    coastal province that is not where the corps already stands and is not
    reachable by an ordinary land march."""
    if not has_naval_layer(world) or not get_fleet(world, nation):
        return {}
    yards = set(controlled_dockyards(world, nation))
    # S14G-17: the Emperor is not offered (`sovereign_stays`, the counsel's
    # own predicate).
    corps = [m for m in world.get_marshals_by_nation(nation)
             if 0 < int(m.strength) <= EXPEDITION_MAX_TROOPS
             and not sovereign_stays(m)
             and embark_position_ok(world, m, yards)]
    if not corps:
        return {}
    # S14G-17 / S14G-29: why each corps may embark where he stands, and the
    # verb's price - the same for every landing of one corps, said once here
    # and carried on each row for the region panel's chip.
    from_reason = {m.name: embark_reason(world, m, yards) for m in corps}
    price = ap_cost_note(world, "naval_expedition")
    options: Dict[str, List[Dict]] = {}
    lever_memo: Dict[Tuple[int, str, str], str] = {}
    # S14G-31: the formables' road builder asked ONCE for the whole sweep (GR8:
    # no per-province rebuild), the region half of the prize memoised per shore.
    from backend.game_logic.formations import road_notes
    road_ctx = road_notes(world)
    seas_map = _seas.fleet_seas_map(world)   # Row FUN, FUN-5: ONE pass (GR8)
    for region_name, region in world.regions.items():
        if not getattr(region, "is_coastal", False):
            continue
        if not fleet_reaches_shore(world, nation, region_name, seas_map):
            continue   # Row FUN, FUN-5: our ships do not sail its sea
        # NV-4 review — the consent gate, mirrored: the chip must not offer
        # a landing the executor refuses. Own soil = sealift; at-war = the
        # verb's point; anyone else must be a host (the same predicate the
        # executor and the AI read).
        holder = _controller(world, region_name)
        if (holder and holder != nation
                and not world.is_at_war(nation, holder)
                and not is_expedition_host(world, nation, holder)):
            continue
        shore_prize = None
        for marshal in corps:
            if region_name == marshal.location:
                continue
            origin = world.regions.get(marshal.location)
            if origin is not None and region_name in (
                    getattr(origin, "adjacent_regions", []) or []):
                if not is_sea_link(world, marshal.location, region_name):
                    continue  # march there; the fleet is for what feet cannot
            quote = expedition_slip_odds(world, nation, region_name,
                                         int(marshal.strength))
            row = {
                "marshal": marshal.name,
                "strength": int(marshal.strength),
                "odds": int(quote["odds"]),
                "from": marshal.location,
                "from_reason": from_reason[marshal.name],
                "cost_note": price,
            }
            # S14G-31: what winning the throw gets him at THIS shore (the
            # confirm card's own sentence, `landing_prize_clause`); the shore's
            # half is asked once, the floor is this corps'.
            if shore_prize is None:
                shore_prize = landing_region_prize(world, nation, region_name, road_ctx)
            _prize = landing_prize_clause(world, nation, region_name, marshal,
                                          shore=shore_prize)
            if _prize:
                row["prize"] = _prize
            # CRT-9 (Oct 3, 2026): the state probe's verdict on THIS corps'
            # landing (the turn's actions — an expedition is two — and his
            # state), so the chip dims with the reason instead of sailing
            # into "Not enough actions! Need 2, have 0". Display-only.
            try:
                from backend.commands.state_probe import order_state_refusal
                _why = order_state_refusal(world, marshal, "land")
            except Exception as exc:
                _errors.report(exc, "naval.expedition_landing_options: import backend.commands.state_probe")
                _why = ""
            if _why:
                row["refusal"] = _why
            # SR-5b (AAR-D7): what would make it a better throw — the same
            # odds function re-asked (`expedition_odds_levers`). Asked only
            # of an opposed passage; "" rides when nothing moves it.
            # Memoised per (corps size, watcher, mode, the shore's seas): a
            # watcher's coverage is its pooled strength on the seas it sails,
            # the same against every shore of those seas (Row FUN, FUN-5:
            # the seas joined the key — a fleet counts only where it sails),
            # so the levers are exact per key — measured, this keeps the
            # payload off ~6x the quotes with two corps at a yard (GR8). A
            # drift pin re-asks every row directly.
            if quote.get("coverer"):
                key = (int(marshal.strength), quote["coverer"], quote["mode"],
                       tuple(quote.get("sea") or ()))
                if key not in lever_memo:
                    lever_memo[key] = levers_line(expedition_odds_levers(
                        world, nation, region_name, int(marshal.strength)))
                row["levers"] = lever_memo[key]
            options.setdefault(region_name, []).append(row)
    return options


def expedition_blocked_reasons(world, nation: str) -> Dict[str, str]:
    """NV-12 "The Clear Deck" — the honest-availability partner of
    expedition_landing_options: for every coastal province that gets NO
    landing chip, the NAMEABLE reason why (recon gap 3: absence was the only
    signal — a too-large, inland, or non-consenting landing produced no chip
    and no message anywhere).

    Mirrors the executor's own gates; region-independent causes are computed
    ONCE and fanned out (GR8 — this runs per map refresh)."""
    if not has_naval_layer(world) or not get_fleet(world, nation):
        return {}
    yards = set(controlled_dockyards(world, nation))
    all_corps = list(world.get_marshals_by_nation(nation))
    # S14G-17: the Emperor is not an embarkable corps (`sovereign_stays`).
    eligible = [m for m in all_corps
                if 0 < int(m.strength) <= EXPEDITION_MAX_TROOPS
                and not sovereign_stays(m)
                and embark_position_ok(world, m, yards)]
    # The one region-independent near-miss, computed once: a corps in an
    # embark-legal position but over the transports' lift. Verify-fleet
    # correction (Aug 2026): the near-miss reads the SAME embark predicate
    # as `eligible` (yards OR abroad-coastal) — the old yards-only read told
    # a player whose only corps was oversized on a foreign beach to "march
    # one to a yard" when the executor's real refusal is "detach the excess".
    def _embark_position_ok(m) -> bool:
        return embark_position_ok(world, m, yards)

    no_corps_reason = ""
    if not eligible:
        over_embarkable = [m for m in all_corps
                           if int(m.strength) > EXPEDITION_MAX_TROOPS
                           and not sovereign_stays(m)
                           and _embark_position_ok(m)]
        if over_embarkable:
            m = min(over_embarkable, key=lambda m: int(m.strength))
            # WO slice 6 review [F2]: the panel is the surface the player
            # sees FIRST — on a province click, before any order is issued
            # — and it kept its own copy of the retired sentence. Measured
            # at boot with Soult at a yard, 28 blocked coastal provinces
            # read "detach 15,000 first" while the executor, one order
            # later, said he could not be lightened at all. It now shares
            # the single source rather than paraphrasing it.
            no_corps_reason = over_lift_refusal(world, m)
        elif yards and not _small_corps(world, nation):
            # NUI-2: "march one there" named a corps that does not exist
            # (at the 1805 boot the only one under the lift is the Guard).
            no_corps_reason = no_small_corps_line(world, nation)
        elif yards:
            # S14G-17: and why the counselable corps stand where they cannot
            # embark ("Ney at Dresden — inland; nearest shore 2 provinces
            # (Moravia)"), the Emperor left out once.
            _why = corps_embark_reasons(world, _small_corps(world, nation)[:3], yards)
            _stays = sovereign_left_out_line(world, nation, yards)
            no_corps_reason = (
                f"no corps of {EXPEDITION_MAX_TROOPS:,} or fewer stands at "
                f"a yard ({', '.join(sorted(yards))}) or on a shore abroad "
                f"or of ours across the water: {_why}"
                + (f"; {_stays}" if _stays else "")
                + " — march one there")
        else:
            _road = yard_road_clause(world, nation)
            no_corps_reason = ("we control no dockyard to embark from"
                               + (f" — {_road}" if _road else ""))
    blocked: Dict[str, str] = {}
    seas_map = _seas.fleet_seas_map(world)   # Row FUN, FUN-5: ONE pass (GR8)
    # A court whose ships sail no sea hears where a yard may be raised
    # (`no_corps_reason`'s own arm), never the reach line on every shore.
    _sails_none = sails_no_sea(world, nation)
    for region_name, region in world.regions.items():
        if not getattr(region, "is_coastal", False):
            continue
        # Row FUN, FUN-5: no ships of ours sail its sea — the first reason,
        # our own soil's sealift included (no row is offered there either).
        _far = "" if _sails_none else shore_out_of_reach_reason(
            world, nation, region_name, seas_map)
        if _far:
            blocked[region_name] = _far
            continue
        holder = _controller(world, region_name)
        if holder == nation:
            continue  # own soil sealift is an option row, never a refusal
        if (holder and not world.is_at_war(nation, holder)
                and not is_expedition_host(world, nation, holder)):
            from backend.display_names import display_nation
            blocked[region_name] = (
                f"{display_nation(holder)} has not opened her ports — court "
                "her to friendship (25), ally, or make it war")
        elif no_corps_reason:
            blocked[region_name] = no_corps_reason
        else:
            # Aug 2026 health-check audit: the land-adjacency refusal was
            # the ONE executor gate this map never named — a lawful target
            # whose every eligible corps stands land-adjacent without a sea
            # link got no chip AND no reason (absence as the only signal,
            # the exact NV-12 gap). Mirror the options builder's skip.
            away = [m for m in eligible if m.location != region_name]
            if away and all(
                (world.regions.get(m.location) is not None
                 and region_name in (getattr(world.regions.get(m.location),
                                             "adjacent_regions", []) or [])
                 and not is_sea_link(world, m.location, region_name))
                    for m in away):
                blocked[region_name] = (
                    "adjacent by land — march there; the fleet is for "
                    "what feet cannot reach")
    return blocked


def nation_is_penned_in(world, nation: str) -> bool:
    """NV-5 (§6): does this court hold NO province with a LAND border onto a
    court it is at war with? Then its army reaches the war only by sea —
    which is Britain's whole strategic situation, and after NV-4 it is a
    real one rather than a walk across the Channel.

    ADJACENCY IS NOT THE TEST, and the first cut of this function got that
    wrong: at boot France has no province touching an at-war enemy either
    (its neighbours are all clients and neutrals) — yet France is plainly
    not an island power, it simply has not marched yet. The real question
    is REACHABILITY: walking only over land edges, from any province we
    hold, can the army arrive at an enemy at all? Britain: no, ever.
    France: yes, straight through Bavaria into Austria.

    One land-only breadth-first walk over ≤126 nodes, cached per TURN for
    every nation at once (GR8). Deliberately not serialized — it derives
    from ownership and war state, both of which round-trip on their own."""
    turn = int(getattr(world, "current_turn", 0))
    cache = getattr(world, "_naval_penned_cache", None)
    if cache is None or cache[0] != turn:
        cache = (turn, {})
        world._naval_penned_cache = cache
    if nation in cache[1]:
        return cache[1][nation]

    enemies = set(world.get_nations_at_war_with(nation))
    penned = bool(enemies)
    if enemies:
        seen = set(world.get_nation_regions(nation))
        frontier = list(seen)
        while frontier and penned:
            region_name = frontier.pop()
            region = world.regions.get(region_name)
            if region is None:
                continue
            for adjacent in getattr(region, "adjacent_regions", []) or []:
                if adjacent in seen:
                    continue
                if is_sea_link(world, region_name, adjacent):
                    continue  # water is not a road
                if _controller(world, adjacent) in enemies:
                    penned = False
                    break
                seen.add(adjacent)
                frontier.append(adjacent)
    cache[1][nation] = penned
    return penned


def is_expedition_host(world, nation: str, holder: str) -> bool:
    """NV-5: will this court receive our army? An ally or a vassal always
    will; anyone else needs real friendship. Measured on the shipped 1805
    board: Britain–Portugal 40 (the oldest alliance in Europe, and the
    reason Wellesley had a port at all), Britain–Naples 30 — both hosts;
    Denmark, Hanover and Sardinia sit at 0 and are not."""
    if world.is_at_war(nation, holder):
        return False
    if world.get_diplomatic_state(nation, holder) in _POOLING_STATES:
        return True
    if getattr(world, "vassals", None) and world.vassals.get(holder, {}).get(
            "lord") == nation:
        return True
    key = world._make_diplo_key(nation, holder)
    return int(world.nation_relations.get(key, 0)) >= AI_EXPEDITION_HOST_RELATION


def find_ai_expedition(world, nation: str) -> Optional[Dict]:
    """NV-5 (§6, promoting NV-D8's expedition arm) — how Britain's army
    reaches the Continent now that NV-4 has closed the Channel to marching.

    History is the algorithm (§1): Britain's army went where a HOST received
    it. Portugal 1808 — Wellesley put 15,000 men ashore at Mondego Bay
    because the oldest alliance in Europe opened its ports, and marched into
    Spain from there. Sicily, Hanover 1805, the Helder. So the target search
    is ordered: a friendly or neutral shore that BORDERS the war first, an
    open enemy beach only if no host will have us.

    Returns a `naval_expedition` command dict (the same verb, the same
    executor, the same odds the player is quoted — GR5) or None."""
    if not has_naval_layer(world) or not world.get_nations_at_war_with(nation):
        return None
    rec = get_fleet(world, nation)
    if not rec or int(rec.get("ships", 0) or 0) <= 0:
        return None
    if not nation_is_penned_in(world, nation):
        return None  # the army has a land war to fight; it marches
    yards = set(controlled_dockyards(world, nation))
    if not yards:
        return None

    enemies = set(world.get_nations_at_war_with(nation))
    contested = {m.location for m in world.marshals.values()
                 if m.strength > 0 and m.nation in enemies}

    # Candidate landings, best first. `rank` 0 = a HOST shore on the war's
    # doorstep (Mondego Bay), 2 = an open enemy beach when no host will
    # have us. A host is a court that will actually receive an army: an
    # ally, or a friend at AI_EXPEDITION_HOST_RELATION or better. Britain's
    # authored 1805 board reads exactly right through that filter —
    # Portugal 40 and Naples 30 are hosts, Denmark/Hanover/Sardinia at 0
    # are not, and no army walks onto an indifferent neutral's soil.
    candidates: List[Tuple[int, int, str]] = []
    seas_map = _seas.fleet_seas_map(world)   # Row FUN, FUN-5: ONE pass (GR8)
    for region_name, region in world.regions.items():
        if not getattr(region, "is_coastal", False):
            continue
        if region_name in contested:
            continue  # never land into a defended beachhead
        if not fleet_reaches_shore(world, nation, region_name, seas_map):
            continue  # Row FUN, FUN-5: our ships do not sail its sea (GR5)
        holder = _controller(world, region_name)
        if not holder or holder == nation:
            continue  # our own soil is a garrison, not an expedition
        borders_the_war = any(
            _controller(world, adj) in enemies
            for adj in (getattr(region, "adjacent_regions", []) or [])
            if not is_sea_link(world, region_name, adj))
        if holder in enemies:
            rank = 2
        elif borders_the_war and is_expedition_host(world, nation, holder):
            rank = 0
        else:
            continue
        candidates.append((rank, -int(getattr(region, "income_value", 0) or 0),
                           region_name))
    if not candidates:
        return None
    candidates.sort()

    # The corps: the largest that the transports will lift, from a yard.
    # FUN-B5 KEEP: never the gun corps — "the largest corps the transports
    # will lift" was Britain's 3,000 gunners, alone, to Lisbon on turn 3 in
    # every campaign of the trials (the verb itself is open to the player).
    from backend.models.world_state import the_courts_keep_their_guns_with_the_line
    _guns_stay = the_courts_keep_their_guns_with_the_line()
    embarkable = [
        m for m in world.get_marshals_by_nation(nation)
        if (m.strength >= AI_EXPEDITION_MIN_TROOPS
            and m.strength <= EXPEDITION_MAX_TROOPS
            and not (_guns_stay and getattr(m, "artillery", False))
            and m.location in yards
            # S14G-X85: the verb refuses a sovereign (`sovereign_stays`);
            # the rung does not propose him. No AI nation has one on the
            # shipped board (only Napoleon is `is_sovereign`), so the series
            # is untouched; an authored enemy sovereign sends his next corps.
            and not sovereign_stays(m)
            # the capture field is `captured_by` (Aug 2026 audit — the old
            # `is_captured` read was a dead guard; harmless only because
            # capture also zeroes strength)
            and not getattr(m, "captured_by", ""))]
    if not embarkable:
        return None
    marshal = max(embarkable, key=lambda m: m.strength)

    for _rank, _income, target in candidates:
        if target == marshal.location:
            continue
        # VP-R1 (b): an open enemy BEACH is worth sailing for only if the
        # corps can hold it — a raiding party takes no homeland, and the
        # landing seam reads the same rule. A HOST shore (rank 0) is a
        # door into the war, not a conquest, and stays.
        if _rank == 2:
            from backend.commands.movement_executor import raiding_party_holds_no_ground
            if raiding_party_holds_no_ground(marshal, world.regions.get(target), world):
                continue
        quote = expedition_slip_odds(world, nation, target,
                                     int(marshal.strength))
        if int(quote["odds"]) < AI_EXPEDITION_MIN_ODDS:
            continue
        return {"marshal": marshal.name, "action": "naval_expedition",
                "target": target, "region": target, "confirmed": True,
                "_acting_nation": nation}
    return None


def find_ai_diversion(world, nation: str) -> Optional[Dict]:
    """NV-5 (§6) — the §5.3 Grand Diversion as an AI decision. A court whose
    invasion army is STAGED and whose ports are shut has exactly one card:
    draw the blockading fleet off station. Dormant on the shipped board
    (France is the player), live the moment anyone else wears that shoe."""
    if not has_naval_layer(world):
        return None
    rec = get_fleet(world, nation)
    if not rec or int(rec.get("ships", 0) or 0) <= 0:
        return None
    if (diversion_wait(world, nation) > 0
            or int(rec.get("window_turns", 0) or 0) > 0):
        return None
    if not camp_staged(world, nation):
        return None  # no army on the beach — a window would open onto nothing
    if not _island_war_enemies(world, nation):
        return None
    # FA-31 / GR5: the rung used to REQUIRE the trap state — a staged camp
    # under a blockade is exactly when the rot has made a won window worth
    # nothing — so it steered the AI into spending its once-per-war card on
    # water that stays shut. It now asks the same question the player's chip
    # asks. Sited LAST, after `camp_staged`, because the forecast deep-copies
    # the fleet store and this rung is evaluated 446 times over 40 turns.
    #
    # The gate keys on the RANKED SUBJECT, not on "any link opens". Measured
    # with the naive any-link form: in the trap state the rung still returned
    # a candidate, because a Mediterranean link the army cannot use opens.
    forecast = window_forecast(world, nation)
    if not (forecast["opens_t1"] or forecast["opens_t2"]):
        return None
    return {"marshal": None, "action": "naval_diversion", "target": None,
            "_acting_nation": nation}


def ai_fleet_ceiling(world, nation: str) -> int:
    """NV-5 — what this court's yards and seamen support: AI_FLEET_CEILING_
    FACTOR × the AUTHORED establishment (§3.2). Measured defect this closes:
    on the August-2 probe a blockaded Spain laid down one keel every turn
    forever (30 → 44 sail by turn 16, still climbing, ~70 by turn 40) for a
    net gain of 2.5 effective points, because every green hull folded its
    readiness back down to the blockade floor. The rung had no notion of
    'enough'. This is a DECISION ceiling on the AI only — the player's
    brakes stay the §3.5 three (gold, the rate cap, yards held)."""
    rec = get_fleet(world, nation) or {}
    # Legacy saves predate `established`; fall back to the live count so an
    # older campaign inherits a ceiling at its current size rather than 0.
    established = int(rec.get("established", rec.get("ships", 0)) or 0)
    return int(round(established * AI_FLEET_CEILING_FACTOR))


def find_ai_naval_yard(world, nation: str, treasury: int) -> Optional[Dict]:
    """SR-5b / NV-D9 — the AI's yard rung (P1.81, GR5): a court that keeps a
    navy (a fleet record with crews — the build rung's own test) but has
    lost every yard it could lay a keel in raises one at its best lawful
    site, at war and with a chest that survives the price and the build
    rung's own reserve. Never a second yard while one is rising, never a
    yard for a court that already holds one. The site and every refusal are
    `can_build`'s (via `naval_yard_sites`) — the same verb, price and gate
    as the player."""
    rec = get_fleet(world, nation)
    if not rec or "readiness" not in rec:
        return None
    if controlled_dockyards(world, nation):
        return None
    if not world.get_nations_at_war_with(nation):
        return None
    for name in raised_yards(world, nation):
        region = world.regions.get(name)
        if (region is not None and (region.building_under_construction or {})
                .get("type") == NAVAL_YARD_BUILDING):
            return None  # one is already rising
    from backend.models.region import BUILDING_TYPES
    cost = int(BUILDING_TYPES[NAVAL_YARD_BUILDING]["gold_cost"])
    if int(treasury) <= cost + AI_FLEET_TREASURY_RESERVE * SHIP_COST:
        return None
    lawful = [name for name, refusal in naval_yard_sites(world, nation)
              if not refusal]
    if not lawful:
        return None
    return {"marshal": None, "action": "build", "target": lawful[0],
            "building_type": NAVAL_YARD_BUILDING, "_acting_nation": nation}


def find_ai_build_fleet(world, nation: str, treasury: int) -> Optional[Dict]:
    """§6 — the AI build rung (the P1.75 idiom): at war + a war chest that
    survives the keel + a live naval want (blockaded, or its own blockade
    outmatched) + room under the establishment ceiling. Same priced verb as
    the player."""
    rec = get_fleet(world, nation)
    if not rec or "readiness" not in rec:
        return None
    if not world.get_nations_at_war_with(nation):
        return None
    # NV-5: a deeper reserve than the old 2× — a naval program must never be
    # the reason an army goes unrecruited.
    if int(treasury) <= AI_FLEET_TREASURY_RESERVE * SHIP_COST:
        return None
    if int(rec.get("ships", 0) or 0) >= ai_fleet_ceiling(world, nation):
        return None
    want = is_blockaded(world, nation)
    if not want and rec.get("posture") == "blockade":
        # Its blockade is outmatched: some at-war enemy fleet out-weighs it.
        own = effective_strength(rec)
        want = any(
            world.is_at_war(nation, other) and eff > own
            for other, eff in ((n, effective_strength(r))
                               for n, r in iter_fleets(world))
            if other != nation)
    if not want:
        return None
    if check_build_fleet(world, nation) is not None:
        return None
    return {"marshal": None, "action": "build_fleet", "target": None,
            "_acting_nation": nation}
