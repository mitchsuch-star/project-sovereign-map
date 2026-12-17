"""
Naval Executor — the Wooden Wall's four verbs (DEF-5, docs/NAVAL_SPEC.md §9)

build_fleet · set_fleet_posture · naval_expedition · naval_diversion.
Thin adapters over backend/game_logic/naval.py (the vassal_executor idiom):
resolve args, validate through the SAME functions every surface quotes
(shown = applied), charge gold in-executor, return result dicts. The AI
rides the same verbs with `_acting_nation` (GR5).
"""
import re
from typing import Dict, Optional

from backend.game_logic import naval
from backend.display_names import nation_adjective  # AAR-22
from backend.display_names import plural as _plural  # S16, FUN5-39: "46 ships", never "46 sail"
from backend.display_names import marshal_title  # SF5-X3: the ONE style for a marshal in prose


# FA slice 7 (FA-N9 / FA-N24 — FA-11's optional half): the marshal-free
# naval verbs REFUSE an order addressed to a marshal in the field rather
# than discarding him — "Ney, lay down a ship" used to lay the keel and
# forget Ney. The posture verb already carried this arm; now all three do.

# SF6-X1 (Score Finish Step 6, October 4, 2026 — found playing the descent
# arm's re-stage): a CONFIRMED expedition ends the corps' standing order. The
# march that brought it to the yard is spent the moment it sails; left
# standing, it walked the corps off its own beachhead (measured: Oudinot,
# landed at Munster, "marches to Ulster. 7 regions to Normandy"). The QUOTE is
# a question and touches nothing — "Stand down" leaves the march as it was.
# False = the standing order survives the crossing, byte for byte.
SAILING_ENDS_THE_STANDING_ORDER = True
# SF7-X16 (Score Finish Step 7 slice 7, October 4, 2026): the Emperor
# addressing the Admiralty is not a marshal in the field. False = the
# pre-slice refusal ("not from Marshal Napoleon in the field").
THE_EMPEROR_COMMANDS_THE_ADMIRALTY = True


def _admiralty_pointer() -> str:
    """S14G-16 (Pre-Deploy S14h part 2, October 26, 2026): "THE ADMIRALTY (press T,
    then 7)" for the five refusals below — the ONE pointer, through
    `counsel.key_hint`: the bare keys type into the command line (it keeps the
    caret after nearly every reply); Alt+T, then Alt+7, work while typing."""
    from backend.ai.counsel import surface_pointer
    return surface_pointer("admiralty") or "THE ADMIRALTY"


def _admiralty_misaddressed(command: Dict, world, actor: str, example: str):
    if actor != getattr(world, "player_nation", "France"):
        return None  # the AI's rungs never carry a marshal
    name = command.get("marshal")
    if not name:
        return None
    # Review round (R2-13): the posture verb refuses on ANY bound marshal;
    # so do these two now — one predicate, not two.
    marshal = (getattr(world, "marshals", {}) or {}).get(name)
    # SF7-X16 (Step 7 slice 7): the refusal says the Admiralty takes its
    # orders from the Emperor — so the Emperor addressing it is not
    # misaddressed (the laws' rule, `reforms_executor._misaddressed`).
    # Under the court's own honorific the sentence had become "not from
    # the Emperor Napoleon in the field".
    if (THE_EMPEROR_COMMANDS_THE_ADMIRALTY and marshal is not None
            and getattr(marshal, "is_sovereign", False)):
        return None
    who = marshal_title(world, marshal.name if marshal is not None else str(name))
    return {"success": False, "variable_action_cost": 0, "message": (
        f"The Admiralty takes its orders from the Emperor, Sire, not from "
        f"{who} in the field — its orders are the buttons on "
        f"{_admiralty_pointer()}.")}


# S14E-33 (S14f part 2): the number in "lay down TWO ships". The verb phrase
# was matched and the count dropped — one keel was laid and the reply never
# said the other was ignored. Read from the player's own words (parser-side,
# deterministic: Golden Rule 6), one keel when none is named.
_COUNT_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10, "both": 2,
                "twin": 2, "pair": 2, "couple": 2, "brace": 2}
# S14E-X71 (the second wave): the same reader, a second noun set -- "build two
# depots in Paris" builds ONE and the two was dropped without a word. ONE
# number grammar (`_COUNT_HEAD`), two nouns; the ships' pattern is byte-for-byte
# what it was.
_COUNT_HEAD = (r"\b(?P<n>\d[\d,]*|one|two|three|four|five|six|seven|eight|nine|ten"
               r"|(?:a\s+)?(?:pair|couple|brace)(?:\s+of)?|both|twin)\s+"
               r"(?:(?:more|new|additional|further|fresh|great|big)\s+)*")
_SHIP_COUNT_RE = re.compile(
    _COUNT_HEAD + r"(?:ships?|keels?|hulls?|vessels?|frigates?|sail|battleships?)\b",
    re.IGNORECASE)
_BUILDING_COUNT_RE = re.compile(
    _COUNT_HEAD + r"(?:(?:supply|naval)\s+)?(?:depots?|forts?|fortifications?"
    r"|training\s+grounds?|markets?|stables?|watch\s*towers?|towers?"
    r"|(?:dock|ship)\s*yards?|yards?|buildings?)\b",
    re.IGNORECASE)
_NUMBER_NAMES = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five",
                 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}


def named_count_in(text, pattern) -> Optional[int]:
    """The count `pattern` (a `_COUNT_HEAD` + noun regex) finds in a typed
    line, or None. PURE."""
    match = pattern.search(str(text or ""))
    if match is None:
        return None
    word = re.sub(r"\s+of$", "", re.sub(r"^a\s+", "", match.group("n").lower()))
    count = int(word.replace(",", "")) if word[:1].isdigit() else _COUNT_WORDS.get(word)
    return int(count) if count and count > 0 else None


def ship_count_in(text) -> Optional[int]:
    """The count of ships a build line names ("lay down two ships", "build 3
    keels", "a pair of ships"), or None when it names none — "a ship" and
    "build ships" are one keel, and a figure that is not the ships' ("for 800
    gold", "in 2 turns") is not a count. PURE."""
    return named_count_in(text, _SHIP_COUNT_RE)


def building_count_in(text) -> Optional[int]:
    """S14E-X71: the count of BUILDINGS a build line names ("build two depots
    in Paris", "build 3 supply depots", "a pair of forts"), or None — the
    ships' reader's twin, the same number words, a building noun after them.
    PURE."""
    return named_count_in(text, _BUILDING_COUNT_RE)


# S14E-X141 (the third wave): the third noun set of the one reader -- "recruit
# TWO infantry for Davout" raises ONE levy and never said the two was dropped.
# The units a levy is counted in; "men" and "troops" are deliberately absent
# (a number before them is an AMOUNT -- PF-7 notes it, and a figure of 100 or
# more is never a count).
_RECRUIT_COUNT_RE = re.compile(
    _COUNT_HEAD + r"(?:infantry|cavalry|artillery|levy|levies|regiments?|battalions?"
    r"|squadrons?|batteries|battery|corps|drafts?|batch(?:es)?)\b",
    re.IGNORECASE)
RECRUIT_COUNT_MAX = 10


def recruit_count_in(text) -> Optional[int]:
    """S14E-X141: the count of LEVIES a recruit line names ("recruit two
    infantry for Davout", "recruit 3 levies", "a pair of cavalry"), or None.
    A small count with a unit noun only: a figure over `RECRUIT_COUNT_MAX`
    ("recruit 5000 infantry", "3,000 infantry") is an AMOUNT -- the figure
    PF-7 notes -- and reads as no count; so does "two thousand infantry".
    PURE."""
    count = named_count_in(text, _RECRUIT_COUNT_RE)
    return count if count is not None and count <= RECRUIT_COUNT_MAX else None


def _requested_keels(command: Dict, world, actor: str) -> int:
    """How many keels the order names: the parser's `count` field, else the
    line's own words; ONE for anyone but the player (the AI's rung carries
    no count and rides the same verb unchanged — GR5)."""
    if actor != getattr(world, "player_nation", None):
        return 1
    try:
        named = int((command or {}).get("count") or 0)
    except (TypeError, ValueError):
        named = 0
    if named <= 0:
        raw = str((command or {}).get("raw_input") or (command or {}).get("original_command")
                  or (command or {}).get("raw_command") or "")
        named = ship_count_in(raw) or 0
    return max(1, named)


def _green_crew_clause(outcome: Dict, keels: int = 1) -> str:
    """FA-45: what the KEEL cost the crews, which is often nothing.

    The receipt used to print the post-fold readiness under one fixed
    causal clause — "new crews come aboard green at 40" — and measured on
    four consecutive keels at the shipped boot the fold was −1, −1, **0**,
    **0**. From the third keel on, the sentence was blaming green crews for
    a number the keel had not moved at all.
    """
    before = outcome.get("readiness_before")
    after = int(outcome.get("readiness", 0) or 0)
    if not isinstance(before, int) or before <= 0:
        return (f" — a fleet rebuilt from nothing comes aboard green at "
                f"{naval.NEW_SHIP_READINESS}")
    drop = before - after
    if drop <= 0:
        return (f" (new crews come aboard green at "
                f"{naval.NEW_SHIP_READINESS}, but she is green enough "
                f"already — {'this keel' if keels == 1 else 'these keels'} "
                f"cost her nothing)")
    return (f" (down {drop} — new crews come aboard green at "
            f"{naval.NEW_SHIP_READINESS}; only sea-time makes a navy)")


def _blockade_rot_clause(world, actor: str) -> str:
    """FA-45: and the cause the receipt never named.

    Deliberately NOT `naval.blockade_forecast_sentence` — that returns a
    three-clause paragraph about Continental-System trade closure, and its
    self-blockade clause never states the per-turn number. A shipbuilding
    receipt needs one clause and the figure the player can act on.

    DDB-61 (Pre-Deploy S13b part 4): and what stops it — "that is the
    number to fix" named no fix (the sea #9). The remedy is the Diversion
    forecast's own sentence (`naval.window_remedy`), gated on the state it
    names.
    """
    blockader = (naval.blockade_forecast(world, actor) or {}).get(
        "self_blockaded_by")
    if not blockader:
        return ""
    from backend.display_names import display_nation
    return (f", and {display_nation(blockader)}'s blockade rots her "
            f"{naval.READINESS_TICK} a turn at anchor — "
            f"{naval.window_remedy(world, actor)}")


#: The great naval ports of 1805 a player may name, by the province they lie in
#: on this map. Only the keel's receipt reads it (`_named_yard_clause`): a ship
#: built at any yard joins the one fleet, so the town changes no rule.
PORT_CITIES = {
    "brest": "Brittany", "lorient": "Brittany",
    "toulon": "Provence", "marseille": "Provence", "marseilles": "Provence",
    "bordeaux": "Bordelais",
    "cherbourg": "Normandy", "le havre": "Normandy",
}


def _named_yard_clause(command: Dict, world, yards, keel_at: str = "") -> str:
    """DDB-62 (Pre-Deploy S13b part 4): the yard the line names, when it is
    one of ours — "lay down a ship at Normandy" was receipted at Bordelais,
    the first yard alphabetically, and the typed yard was read by nothing
    (the sea #11). A keel joins the ONE fleet whichever yard lays it, and the
    receipt says so; a province that is no yard of ours is named as such.

    Row FUN, S16 (FUN5-81): the yard named when the line names none is
    `naval.keel_yard`'s — the Admiralty button's and a closed strait's."""
    raw = str((command or {}).get("raw_input") or (command or {}).get("original_command")
              or (command or {}).get("raw_command") or "")
    target = str((command or {}).get("target") or "")
    keel_at = keel_at or yards[0]
    for yard in yards:
        if target.lower() == yard.lower() or re.search(
                r"\b" + re.escape(yard) + r"\b", raw, re.IGNORECASE):
            return f"{yard} — one fleet, whichever yard lays her keel"
    # Row FUN, S16 (December 15, 2026): "build ships at Brest" was receipted "A
    # keel is laid at Bordelais" and not a word about Brest. The map has
    # provinces, not towns; the great naval ports are known by their province.
    for city, province in PORT_CITIES.items():
        if re.search(r"\b" + re.escape(city) + r"\b", raw, re.IGNORECASE):
            shown = city.title()
            if province in yards:
                return (f"{province}, where {shown} lies — one fleet, whichever "
                        f"yard lays her keel")
            return (f"{keel_at} — {shown} lies in {province}, which is no yard of "
                    f"ours, and the fleet is one whichever yard lays her keel")
    if target and target in (getattr(world, "regions", {}) or {}):
        return (f"{keel_at} — {target} is no yard of ours, and the fleet is "
                f"one whichever yard lays her keel")
    return keel_at


def _detachment_echo(command: Dict) -> str:
    """FA-51: the player typed a troop figure and nothing read it.

    Sited in the EXECUTOR, not in `naval.over_lift_refusal`: that function
    is pinned byte-for-byte by
    `test_wo_slice6_the_admiralty_speaks_plainly.py` and has a second caller
    (`naval.expedition_blocked_reasons`, the region panel) which has no raw
    command text to read.
    """
    raw = str((command or {}).get("raw_input")
              or (command or {}).get("original_command") or "")
    match = re.search(r"with\s+([\d,]+)\s*(?:men|troops)", raw, re.I)
    if not match:
        return ""
    return (f" You asked for {match.group(1)} — there is no verb to embark "
            f"part of a corps; the transports take whole formations.")


def intercepted_at_sea_line(outcome: Dict, marshal_name: str, target: str,
                            sea_line: str = "") -> str:
    """AAR-22 (SR Chunk 2 reserve): the covering court speaks as an
    adjective — "the British squadrons", never "the Britain squadrons".
    ONE sentence for the interception, so the copy cannot drift from the
    outcome it reports."""
    coverer = nation_adjective(str(outcome.get("coverer") or "")) or "enemy"
    return (f"INTERCEPTED AT SEA: the {coverer} squadrons "
            f"catch the transports off {target}. {marshal_name} loses "
            f"{int(outcome.get('troops_lost', 0) or 0):,} men to the guns "
            f"and the water before the convoy scatters home.{sea_line}")


def landing_garrison_fights(region, nation) -> bool:
    """DDB-X1 (Pre-Deploy S13b part 3): a landing meets a garrison that
    fights by the attack's ONE predicate (`garrison_report.garrison_fights`,
    SR-7a's surrender floor included). The seam the BASELINE_SERIES
    attribution holds down (down -> the landing's own pre-slice copy)."""
    from backend.game_logic import garrison_report as _garrison_report
    return (getattr(region, "controller", None) != nation
            and _garrison_report.garrison_fights(region))


class NavalExecutor:
    """Handles the four naval commands."""

    def __init__(self, parent_executor):
        self._executor = parent_executor

    # ──────────────────────────────────────────────────────────────────
    # build_fleet — 1 admin AP + SHIP_COST gold lays down ONE ship
    # ──────────────────────────────────────────────────────────────────

    def _execute_build_fleet(self, command: Dict, game_state: Dict) -> Dict:
        """Lay down a ship of the line (N2: 400g + 1 admin AP; national
        rate cap 2/turn, 1 under blockade — the §3.5 three brakes). S14E-33:
        the player may NAME a count ("lay down two ships") — min(N, the
        yards' room this turn, what the treasury holds, the administrative
        actions that remain), each keel an order's worth of gold and AP, and
        the reply says how many and why not more."""
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}
        actor = command.get("_acting_nation") or getattr(world, 'player_nation', 'France')

        if not naval.has_naval_layer(world):
            return {"success": False, "message": (
                "This campaign has no naval theatre — the fleets of Europe "
                "are not in play on this map.")}
        misaddressed = _admiralty_misaddressed(
            command, world, actor, "lay down a ship of the line")
        if misaddressed:
            return misaddressed
        refusal = naval.check_build_fleet(world, actor)
        if refusal:
            return {"success": False, "message": refusal}
        # S14E-X196 / S14E-D19: the PLAYER's keels are gated against the ONE
        # chest (`instruments.purse_of`: the treasury less the recurring
        # settlement payments still owed) - the figure the Admiralty's chip
        # (`naval.build_ships_refusal`) names; an AI court keeps its raw treasury.
        from backend.game_logic.instruments import owed_suffix, purse_of
        coffers, treasury = purse_of(world, actor)
        if treasury < naval.SHIP_COST:
            return {"success": False, "message": (
                f"A ship of the line costs {naval.SHIP_COST}g — the treasury "
                f"holds {treasury}g{owed_suffix(coffers, treasury)}.")}

        # S14E-33: the keels this order lays — the count named, bounded by
        # the yards' room, the purse and the administrative pool (the parent
        # spends the first action; the rest are spent below).
        named = _requested_keels(command, world, actor)
        built_before = int((naval.get_fleet(world, actor) or {}).get("built_this_turn", 0) or 0)
        room = max(1, naval.build_rate(world, actor) - built_before)
        affordable = max(1, int(treasury // naval.SHIP_COST))
        admin_left = (max(1, int(world.admin_actions_remaining))
                      if actor == getattr(world, "player_nation", None) else 1)
        keels = min(named, room, affordable, admin_left)
        outcome = first_outcome = None
        for _keel in range(keels):
            world.nation_gold[actor] = int(world.nation_gold.get(actor, 0) - naval.SHIP_COST)
            # IQ1-2 (3): laying down a keel is a player purchase, so it belongs
            # in the turn's `Spent` line. GR5 — the actor may be an AI court.
            world.record_gold_spent(actor, int(naval.SHIP_COST))
            outcome = naval.lay_down_ship(world, actor)
            first_outcome = first_outcome or outcome
            world.log_event({
                "type": "fleet_laid_down", "turn": int(world.current_turn),
                "nation": actor, "ships": int(outcome["ships"]),
                "readiness": int(outcome["readiness"]),
            })
        if keels > 1:
            # a keel is an order's worth of administration: two keels in one
            # line cost what two lines cost (the parent spends the first).
            world.use_admin_action(keels - 1)
        rec = naval.get_fleet(world, actor) or {}
        yards = naval.controlled_dockyards(world, actor)
        rate = naval.build_rate(world, actor)
        laid = int(rec.get("built_this_turn", 0) or 0)
        crews = dict(outcome, readiness_before=first_outcome.get("readiness_before"))
        yard = _named_yard_clause(command, world, yards, naval.keel_yard(world, actor))
        if keels == 1:
            laid_line = f"A keel is laid at {yard} ({naval.SHIP_COST}g)."
        else:
            laid_line = (f"{_NUMBER_NAMES.get(keels, str(keels))} keels are laid at "
                         f"{yard} ({naval.SHIP_COST * keels}g, {keels} "
                         f"administrative actions).")
        short = ""
        if keels < named:
            if keels == room:
                why = (f"the yards allow {room}{' more' if built_before else ''} "
                       f"this turn"
                       + (" — the blockade slows the slips"
                          if naval.build_rate(world, actor) == naval.SHIP_BUILD_RATE_BLOCKADED
                          else ""))
            elif keels == affordable:
                why = f"the treasury holds {treasury}g{owed_suffix(coffers, treasury)}"
            else:
                why = (f"{admin_left} administrative action"
                       f"{'s' if admin_left != 1 else ''} "
                       f"remain{'s' if admin_left == 1 else ''}")
            short = f"Only {keels} of the {named} laid — {why}. "
        result = {
            "success": True,
            "message": (
                f"{short}{laid_line} The fleet "
                f"stands at {_plural(outcome['ships'], 'ship')} — readiness "
                f"{outcome['readiness']}{_green_crew_clause(crews, keels)}"
                f"{_blockade_rot_clause(world, actor)}. "
                f"{rate - laid} more keel{'s' if rate - laid != 1 else ''} "
                f"possible this turn."),
            "ships": int(outcome["ships"]),
            "readiness": int(outcome["readiness"]),
            "keels_laid": int(keels),
            "events": [{"type": "fleet_laid_down", "nation": actor}],
        }
        result["new_state"] = game_state
        return result

    # ──────────────────────────────────────────────────────────────────
    # set_fleet_posture — guard | blockade (untargeted, v1.0.3)
    # ──────────────────────────────────────────────────────────────────

    def _execute_set_fleet_posture(self, command: Dict, game_state: Dict) -> Dict:
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}
        actor = command.get("_acting_nation") or getattr(world, 'player_nation', 'France')

        rec = naval.get_fleet(world, actor)
        if not rec or int(rec.get("ships", 0) or 0) <= 0:
            return {"success": False,
                    "message": "We have no fleet to give orders to, Sire."}

        # Structured field first (GR5 — the AI/wizard never synthesizes
        # English), then the raw text.
        #
        # ⚠ FA-11, measured: the structured branch is production-DEAD.
        # `posture` is absent from `providers.PARSE_TOOL`, no mock, live, AI
        # or chip producer writes it, and the only writers in the repo are
        # tests — so the raw-text derivation below is not a fallback, it is
        # the whole implementation, and it used to be two bare substring
        # tests. The door stays open for the wizard and the AI; what changed
        # is that the English behind it goes through ONE pure rule
        # (`naval.derive_posture`) instead of `"blockade" in raw`.
        posture = (command.get("posture") or "").strip().lower()
        raw = (command.get("raw_input") or command.get("original_command")
               or command.get("raw_command") or "")
        derived_from_english = False
        # An EMPTY command carries no English to judge — it is the bare
        # `set_fleet_posture` the wizard and the Admiralty chips send when no
        # posture was named, and its answer is the prompt at the bottom of
        # this block, not a lecture about reports.
        if posture not in naval.POSTURES and raw.strip():
            derived_from_english = True
            # (a) THE ORDER MUST BE ADDRESSED TO THE ADMIRALTY. An addressed
            # marshal, or a target that names a province or a marshal, means
            # the player is investing a city, not putting the fleet to sea —
            # `Ney, blockade Vienna` and `Ney, blockade Mack` both stood the
            # fleet out on blockade and charged for it. MEMBERSHIP, never
            # truthiness: `blockade Britain` and `guard home waters` must
            # survive, and neither is a region or a marshal.
            target = command.get("target")
            regions = getattr(world, "regions", {}) or {}
            marshals = getattr(world, "marshals", {}) or {}
            # Row FUN, S16: the Emperor is the Admiralty's master (SF7-X16's
            # rule, the diversion's and the keel's own predicate) — "Napoleon,
            # blockade Britain" was refused as "not from a marshal in the field".
            misaddressed = _admiralty_misaddressed(command, world, actor, "") is not None or (
                isinstance(target, str)
                and (target in regions or target in marshals))
            # (b) A REPORT IS NOT AN ORDER. The only guard that catches the
            # class carrying neither a marshal nor a province.
            if misaddressed:
                return {"success": False, "message": (
                    "The Admiralty takes its orders from the Emperor, Sire, "
                    "not from a marshal in the field — and a fleet cannot "
                    "invest a city. Her posture is set on "
                    f"{_admiralty_pointer()} — Blockade the enemy, or Recall to home "
                    "waters; to invest a place, march on it.")}
            if not naval.sentence_is_an_order(raw):
                return {"success": False, "message": (
                    # FUN5-81's sweep (S16): "To move the fleet, use the
                    # posture buttons" — a fleet is never moved
                    "I have noted it, Sire, but that is intelligence, not an "
                    "order — nothing has gone to the Admiralty. To give the "
                    "fleet an order, use the posture buttons on "
                    f"{_admiralty_pointer()}.")}
            posture = naval.derive_posture(raw) or ""
        if posture not in naval.POSTURES:
            return {"success": False, "message": (
                "Give the Admiralty a posture, Sire, from its buttons on "
                f"{_admiralty_pointer()}: Blockade the enemy (close the ports of every "
                "at-war enemy our ships can outmatch) or Recall to home "
                "waters.")}

        previous = rec.get("posture", "guard")
        # (c) IDEMPOTENCE, on the TYPED path. Without it the row's own
        # behaviour test cannot pass: `lift the blockade` from a fleet
        # already guarding used to prepend "The fleet already holds that
        # station." and still charge 1 AP — a paid no-op, and the inversion
        # fix would have created a second one.
        #
        # Scoped to English deliberately. The structured field is the
        # AI/wizard door, where a redundant posture is the caller's own
        # decision, made without a sentence to misread; refusing it there
        # would change AI behaviour this row did not measure, and it reds a
        # WO-slice-6 pin that drives guard->guard structurally to read the
        # order's copy.
        if derived_from_english and posture == previous:
            return {"success": False, "message": (
                f"The fleet already lies at {previous}, Sire — no signal is "
                f"needed and none has been sent.")}
        # ── Who is ACTUALLY released, measured across the flip ──────────
        # Release is a MEMBERSHIP question, not an ownership one: a court a
        # second power also pins stays pinned when we stand down. The first
        # cut asked `blockade_forecast` (what OUR blockade meets the ratio
        # against) and so announced releasing a Russia that Britain was
        # also closing — measured, with her trade loss and her readiness
        # rot both continuing.
        #
        # It also recorded a FALSE reason for reading before the write. The
        # forecast is invariant to our own posture — `combined_effective`
        # adds our own strength unconditionally and `match_posture` filters
        # partners only — so the `previous == "blockade"` test was the
        # entire safeguard. The before/after difference below needs the
        # pre-read for a real reason: it is a set difference.
        _pinned_before = set(naval.blockaded_nations(world))
        rec["posture"] = posture
        _was_closing = sorted(_pinned_before
                              - set(naval.blockaded_nations(world)))
        if posture == "blockade":
            # ── WO-14 (row WO slice 6): the order states what it DOES ────
            # It used to name every at-war court with a `navies` row and
            # promise all of them pinned. Measured on the 1805 boot it
            # named "Austria, Britain, Russia" and Britain is unpinnable by
            # anyone on that board — 125.0 needed against France's 31.5.
            # The set now comes from `naval.blockade_forecast`, the same
            # source the Admiralty chip reads, computed AFTER the posture
            # write above so it is a present fact and not a forecast.
            #
            # The drill claim is gone rather than reworded: it was inverted
            # three ways at once (see `blockade_forecast`) — the fleet that
            # rots at the boot is OURS.
            at_war = [n for n in world.get_nations_at_war_with(actor)
                      if naval.get_fleet(world, n) is not None]
            # DDB-61: a fleet the enemy pins does not "stand out to sea" —
            # she is ordered to blockade stations and still pinned in port.
            _station = naval.posture_phrase(world, actor)
            _head = ("The fleet stands out to sea on blockade. "
                     if _station == "on blockade" else
                     f"The fleet is {_station}. ")
            if not at_war:
                message = (_head + "There "
                           "is no enemy at sea to close — we are at peace. "
                           "Our own coasts go unguarded.")
            else:
                message = (
                    _head
                    + naval.blockade_forecast_sentence(world, actor)
                    + " Our own coasts go unguarded.")
        else:
            # The mirror falsity: "pressure is lifted" was unconditional,
            # so a fleet that had pinned nobody announced relieving a siege
            # it never laid.
            message = (
                "The fleet returns to home waters on guard — every crossing "
                "touching our own coast is covered."
                + (" " + naval.release_clause(world, _was_closing)
                   if _was_closing else
                   " No blockade pressure is lifted; we were closing no "
                   "enemy port."))
        if previous == posture:
            message = f"The fleet already holds that station. {message}"
        world.log_event({
            "type": "fleet_posture", "turn": int(world.current_turn),
            "nation": actor, "posture": posture,
        })
        result = {"success": True, "message": message, "posture": posture,
                  "events": [{"type": "fleet_posture", "nation": actor,
                              "posture": posture}]}
        result["new_state"] = game_state
        return result

    # ──────────────────────────────────────────────────────────────────
    # naval_expedition — the H4 gamble (§4.3), odds quoted then confirmed
    # ──────────────────────────────────────────────────────────────────

    def _execute_naval_expedition(self, command: Dict, game_state: Dict) -> Dict:
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}

        marshal_name = (command.get("marshal") or "").strip()
        marshal = world.get_marshal(marshal_name) if marshal_name else None
        if not marshal or marshal.nation != (
                command.get("_acting_nation")
                or getattr(world, 'player_nation', 'France')):
            # NUI-2: the example named Soult, whose 30,000 are twice the
            # transports' lift — the sentence taught an order that always
            # fails. The form, and where the buttons are.
            return {"success": False, "message": (
                "Choose who embarks, Sire — click a coastal province on the "
                "map for its landing chip. A corps of 15,000 or fewer sails; "
                f"{_admiralty_pointer()} names who can, and where.")}
        # S14G-X85 (Pre-Deploy S14h part 2, October 26, 2026): "the Emperor
        # does not sail" was said by the counsel, the help and the term while
        # this verb quoted and sailed him (FA-D16's ruling (a) left the verb
        # ungated; a typed `land Napoleon in Ulster` drew up the expedition).
        # The ONE predicate every list and chip already reads
        # (`naval.sovereign_stays`) now refuses here, free, before anything is
        # quoted or in transit. The AI walks this executor too (Golden Rule 5):
        # `find_ai_expedition` skips the same man, so an authored AI sovereign is
        # never proposed and refused.
        if naval.sovereign_stays(marshal):
            return {"success": False, "variable_action_cost": 0,
                    "message": naval.sovereign_stays_line(marshal) + "."}
        if not naval.has_naval_layer(world):
            return {"success": False, "message": (
                "This campaign has no naval theatre — there are no "
                "transports to be had.")}

        target = self._resolve_expedition_target(command, world, marshal)
        if isinstance(target, dict):
            return target  # refusal dict from the resolver
        target_region = world.regions.get(target)

        # Embarkation: from home soil the expedition assembles at a yard we
        # control; from ABROAD (the beachhead return — §4.3 "the same verb
        # from the beachhead") any coastal shore serves, the transports
        # taking the corps off the beach.
        location = marshal.location
        loc_region = world.regions.get(location)
        loc_controller = getattr(loc_region, "controller", None)
        yards = naval.controlled_dockyards(world, marshal.nation)

        # FA-51: the LIFT first. A 30,000-man corps was sent to a yard and
        # then told at the yard that the transports carry 15,000 — the road
        # offered led to a wall, and the "with 12,000 men" the player typed
        # was read by nothing on either answer. The lift is a property of the
        # CORPS and holds wherever he stands, so it is the honest first word.
        # ⚠ It goes above the YARD arm only, NOT above the inland-abroad arm
        # below: a corps standing inland on foreign soil must hear about the
        # coast, or this becomes the same defect mirrored.
        _over_lift = int(marshal.strength) > naval.EXPEDITION_MAX_TROOPS
        if _over_lift:
            return {"success": False,
                    "message": naval.over_lift_refusal(world, marshal)
                    + _detachment_echo(command)}
        # DDB-21: "home soil" is the body of the realm a corps can march to
        # (`naval.on_home_soil`), not every province we hold — Oudinot on
        # Munster, titled to France by the peace, was sent to a yard across
        # the water; our own shore across the water is a beach the
        # transports take him off (the ONE rule, `naval.embark_position_ok`).
        if location not in yards and naval.on_home_soil(
                world, marshal.nation, location):
            if yards:
                return {"success": False, "message": (
                    f"An expedition assembles at a dockyard, Sire — "
                    f"{marshal.name} must stand at one of our yards: "
                    f"{', '.join(yards)}.")}
            # SR-5b / NV-D9: name the build half of the road when one exists.
            _road = naval.yard_road_clause(world, marshal.nation)
            return {"success": False, "message": (
                "We control no dockyard from which to embark an expedition."
                + (f" {_road[0].upper()}{_road[1:]}." if _road else ""))}
        if not naval.embark_position_ok(world, marshal, yards):
            return {"success": False, "message": (
                f"{marshal.name} stands inland at {location} — the boats "
                "cannot reach him. March to the coast first.")}

        troops = int(marshal.strength)
        if troops <= 0:
            return {"success": False,
                    "message": f"{marshal.name} commands no troops."}
        if troops > naval.EXPEDITION_MAX_TROOPS:
            # FA-51 hoisted this predicate above the yard gate, so on the
            # player's road it has already fired. Kept: `troops` is re-read
            # from `marshal.strength` after the gates above, and a future
            # caller that reaches this function another way must still be
            # refused rather than embarking a corps the boats cannot hold.
            # WO slice 6: the refusal named a remedy the executor refuses
            # everywhere on the boot board. `naval.over_lift_refusal` owns
            # the honest sentence, and the region panel's sibling
            # (`expedition_blocked_reasons`) calls the SAME source for its
            # detachment clause — the review round caught that first claim
            # of a shared source being false while the panel still shipped
            # "detach 15,000 first" on 28 provinces.
            return {"success": False,
                    "message": naval.over_lift_refusal(world, marshal)}

        quote = naval.expedition_slip_odds(world, marshal.nation, target, troops)

        raw = (command.get("raw_input") or command.get("original_command")
               or command.get("raw_command") or "").lower()
        confirmed = bool(command.get("confirmed")) or bool(
            re.search(r'\bconfirm(ed)?\b|\bset sail\b', raw))
        if not confirmed:
            # Two-step confirm on the EXISTING command_clarification channel
            # (no new dialogue type — §8): the option reissues a full
            # deterministic command string.
            reissue = f"land {marshal.name} in {target} confirmed"
            odds_line = (
                f"The transports slip past unseen {quote['odds']} times in "
                f"100" if quote["coverer"] else
                "No hostile fleet patrols these waters — the passage is "
                "unopposed")
            coverer_line = ""
            if quote["coverer"]:
                coverer_line = (
                    f" ({quote['coverer']} watches at {quote['coverage']:.0f} "
                    f"effective against our escort"
                    f"{' — our diversion holds it open' if quote['window'] else ''})")
            # SR-5b (AAR-D7): what would make it a better throw — the same
            # odds function re-asked, one lever at a time. "" when nothing
            # moves the odds (or the passage is unopposed).
            levers = naval.levers_line(naval.expedition_odds_levers(
                world, marshal.nation, target, troops))
            levers_clause = f" {levers}." if levers else ""
            # S14E-X54: an INTERCEPTED run brings the fleet to action too — the
            # card priced the corps' 30% and not the ships.
            intercept = naval.expedition_intercept_clause(
                world, marshal.nation, target, troops)
            intercept_clause = f" {intercept}" if intercept else ""
            # S14E-X67: a landing on an ally's or a neutral court's shore draws
            # campaign pay (EAD-1) the card used to leave unsaid.
            from backend.commands.movement_executor import campaign_pay_line, front_line
            _pay = campaign_pay_line(world, marshal, target)
            pay_clause = f" {_pay}" if _pay else ""
            # S14G-X29 (Pre-Deploy S14h part 1, October 26, 2026): and the
            # front the beach is, if a truce of ours leaves the ally's war on
            # that shore (the march's own sentence, `front_line`).
            _front = front_line(world, marshal, target)
            if _front:
                pay_clause += f" {_front}"
            # S14G-31 (Pre-Deploy S14h part 2, October 26, 2026): the card
            # priced the throw and the failure and never the prize. What a
            # landing at an enemy's shore gets - the formable's pointer ("Ulster
            # is half of the Ireland carve ..."), what waits ashore as far as
            # the fog admits, and the raiding-party floor for a small corps -
            # is `naval.landing_prize_clause`, the sentence the Land chips and
            # the Admiralty's chips print too.
            _prize = naval.landing_prize_clause(world, marshal.nation, target, marshal)
            prize_clause = f" If it lands: {_prize}." if _prize else ""
            # S14G-X138: and the price of sailing - the verb's own action
            # cost from the table (`naval.ap_price_words`), never a literal.
            sail_price = naval.ap_price_words(world, "naval_expedition")
            return {
                "success": True,
                "free_action": True,
                "state": "awaiting_clarification",
                "type": "clarification",
                "naval_confirm": True,
                "marshal": marshal.name,
                "original_command": command.get("raw_command", ""),
                "message": (
                    f"The expedition is drawn up, Sire: {marshal.name} with "
                    f"{troops:,} men, {location} to {target}. {odds_line}"
                    f"{coverer_line}. A failed run costs "
                    f"~{int(naval.EXPEDITION_INTERCEPT_LOSS * 100)}% of the "
                    f"corps if intercepted, "
                    f"~{int(naval.EXPEDITION_TURNBACK_LOSS * 100)}% turned "
                    f"back — and the fleet's readiness "
                    f"−{naval.EXPEDITION_TURNBACK_READINESS} if she is "
                    f"turned back.{intercept_clause}{levers_clause}{pay_clause}"
                    f"{prize_clause} Sailing costs {sail_price}. Sail? (yes / no)"),
                "interpreted_target": target,
                "options": [
                    {"label": f"Sail for {target}", "command": reissue,
                     "target": target,
                     "aliases": ["sail", "set sail", "embark", "go"]},
                    {"label": "Stand down", "command": "cancel",
                     "aliases": ["stand down", "no"]},
                ],
                "action_summary": world.get_action_summary(),
                "game_state": world.get_filtered_game_state_summary(),
            }

        # Confirmed: resolve now (shown = applied — same quote function).
        embarked_from = marshal.location
        outcome = naval.resolve_expedition(world, marshal, target)
        if SAILING_ENDS_THE_STANDING_ORDER and getattr(
                marshal, "strategic_order", None) is not None:
            # SF6-X1: landed, intercepted or turned back, the corps sailed —
            # its old march is spent (interrupts raised by it go with it).
            from backend.commands.strategic import clear_order_bound_interrupt
            _old = marshal.strategic_order
            marshal.strategic_order = None
            if getattr(_old, "command_type", "") == "HOLD":
                marshal.holding_position = False
                marshal.hold_region = ""
            clear_order_bound_interrupt(marshal)
        if outcome["landed"]:
            message = (
                f"THE LANDING: {marshal.name} slips past "
                # SRX-20: the adjective ("the British patrols"), as the
                # interception line already reads.
                f"{'the ' + nation_adjective(outcome['coverer']) + ' patrols' if outcome['coverer'] else 'the empty sea'}"
                f" and puts {troops:,} men ashore at {target} "
                f"(odds were {outcome['odds']} in 100).")
            capture = None
            _landing_alarm = ""  # S14G-X12: the capture's alarm line, if it wrote any
            controller = getattr(target_region, "controller", None)
            if controller and controller != marshal.nation and world.is_at_war(
                    marshal.nation, controller):
                defenders = [m for m in world.get_marshals_in_region(target)
                             if m.nation != marshal.nation and m.strength > 0]
                # Aug 30, 2026 review: "the existing land game takes over" was
                # only half true — the land game asks TWO questions before it
                # captures, is there a marshal AND is there a garrison, and
                # this arm asked only the first. A capital's garrison is not a
                # marshal, so 14,000 men put ashore at London walked past
                # 25,000 defenders and took the city, which then flipped to
                # the conqueror. Same predicate as `_execute_attack`'s
                # garrison gate: a detachment always fights, a capital
                # garrison fights above the 5,000 collapse threshold.
                # DDB-X1 (Pre-Deploy S13b part 3): the landing reads the
                # attack's ONE predicate (`garrison_report.garrison_fights`)
                # instead of re-implementing "garrison fights" without SR-7a's
                # floor — a detachment under 500 lays down its arms to the
                # landing, as it does to a march or an attack.
                from backend.game_logic import garrison_report as _garrison_report
                garrison_fights = landing_garrison_fights(target_region, marshal.nation)
                if not defenders and garrison_fights:
                    garrison_result = (
                        self._executor._combat._resolve_garrison_combat(
                            marshal, target_region, world, game_state))
                    message += " " + str(garrison_result.get("message") or "")
                    garrison_result["message"] = message
                    garrison_result["landed"] = True
                    garrison_result["odds"] = int(outcome["odds"])
                    return garrison_result
                from backend.commands.movement_executor import (
                    raiding_party_holds_no_ground, raiding_party_refusal)
                if (not defenders
                        and raiding_party_holds_no_ground(marshal, target_region, world)):
                    # VP-R1 (b): Shrapnel's 3,000 took Corsica on every GE-V
                    # arm. The corps is ashore; the homeland is not held.
                    message += " " + raiding_party_refusal(marshal, target)
                    capture = {"captured": False, "occupation_started": False,
                               "capture_refused_raiding_party": True}
                elif not defenders:
                    # DDB-X1: the surrender is said, as the attack says it
                    # (the capture clears the loser's garrison, AAR4-X1).
                    _surrenders = _garrison_report.detachment_surrenders(target_region)
                    if _surrenders:
                        message += (f" The detachment of "
                                    f"{int(target_region.garrison_strength):,} at "
                                    f"{target} lays down its arms.")
                    _landing_garrison = int(target_region.garrison_strength or 0)
                    _landing_from = target_region.controller or ""
                    # The existing land game takes over (§4.3): undefended
                    # soil falls through the SAME capture pipeline every
                    # march uses (capture-choice, estates, EC-W1 — all free).
                    # S14G-X12 (Pre-Deploy S14h part 1, October 26, 2026): the
                    # capture's +2 is Europe's alarm - said, as the march's is.
                    _landing_alarm_from = self._executor._combat._alarm_mark(world)
                    capture = self._executor._combat._attempt_region_capture(
                        marshal, target, world, game_state)
                    _landing_alarm = self._executor._combat._alarm_rider(
                        world, marshal, _landing_alarm_from)
                    # RR4-X10 (EG-X5's sibling): a capital's works, named.
                    if (isinstance(capture, dict) and capture.get("captured")
                            and not _surrenders):
                        _landing_line = _garrison_report.capture_garrison_line(
                            world, target, _landing_garrison, _landing_from)
                        if _landing_line:
                            message += f" {_landing_line}"
                else:
                    message += (
                        f" Enemy forces under {defenders[0].name} hold the "
                        f"country — the beachhead is contested.")
            result = {"success": True, "message": message,
                      "landed": True, "odds": int(outcome["odds"]),
                      "events": [{"type": "expedition_landed",
                                  "marshal": marshal.name, "target": target}]}
            if isinstance(capture, dict):
                for key in ("capture_choice", "capture_message", "region_captured"):
                    if capture.get(key) is not None:
                        result[key] = capture[key]
                if capture.get("message"):
                    result["message"] = message + " " + str(capture["message"])
                # S14G-X12: the alarm the landing's capture wrote.
                result["message"] += _landing_alarm
            # WO-34 (found while building slice 15): the landing mounts the
            # plunder/secure question in world state through the shared
            # pipeline above, but this result carried only the three keys
            # copied out of `capture` — never `pending_capture_choice` /
            # `capture_data`, which is what `main.gd` gates the modal on. So
            # an expedition that took a province asked a question the player
            # was never shown; they discovered it by having their next order
            # refused. Same two keys, same priced sentence, as every other
            # capture route (combat_executor's conquest attach).
            if (marshal.nation == world.player_nation
                    and world.pending_capture_choice):
                from backend.models.world_state import capture_choice_prompt
                result["message"] += capture_choice_prompt(
                    world.pending_capture_choice)
                result["pending_capture_choice"] = True
                result["capture_data"] = world.pending_capture_choice
            # S14E-15: a landing on a formable's road names the road — the
            # next step ("Ireland needs Ulster too — …"), whether the beach
            # was taken (the capture question carries the same sentence, so
            # it is never said twice) or only held.
            if marshal.nation == world.player_nation:
                from backend.game_logic.formations import road_note_for
                _road = road_note_for(world, target)
                if _road and _road not in result["message"]:
                    result["message"] += f" {_road}."
            # S14E-X67: and the campaign pay the beach draws, as the quote said.
            from backend.commands.movement_executor import campaign_pay_line, front_line
            _landed_pay = campaign_pay_line(world, marshal, target, embarked_from)
            if _landed_pay:
                result["message"] += f" {_landed_pay}"
            # S14G-X29: ... and the front the beach is, as the quote said.
            _landed_front = front_line(world, marshal, target)
            if _landed_front:
                result["message"] += f" {_landed_front}"
        elif outcome["intercepted"]:
            action = outcome.get("fleet_action")
            sea_line = ""
            if action:
                sea_line = (
                    f" The escorting fleet is brought to action and "
                    f"{'beaten decisively' if action['loser'] == marshal.nation and action['decisive'] else 'engaged'}"
                    f" — {naval.losses_sentence(action, marshal.nation)}.")
            result = {
                "success": True, "landed": False, "odds": int(outcome["odds"]),
                "message": intercepted_at_sea_line(
                    outcome, marshal.name, target, sea_line),
                "events": [{"type": "expedition_intercepted",
                            "marshal": marshal.name, "target": target}]}
            # NV-7: the escort was brought to action — the player watches it.
            if action and action.get("naval_diorama"):
                result["naval_diorama"] = action["naval_diorama"]
        else:
            result = {
                "success": True, "landed": False, "odds": int(outcome["odds"]),
                "message": (
                    f"TURNED BACK: the weather and the patrols close the "
                    f"passage to {target}. {marshal.name} returns to "
                    f"{marshal.location} minus {outcome['troops_lost']:,} "
                    f"men; the fleet's readiness suffers for the scramble."),
                "events": [{"type": "expedition_turned_back",
                            "marshal": marshal.name, "target": target}]}
        result["new_state"] = game_state
        return result

    def _resolve_expedition_target(self, command: Dict, world, marshal):
        """Resolve the landing target from the structured field or raw text
        (the vassal_executor region-scan idiom). Returns the region NAME or
        a refusal dict."""
        target = (command.get("region") or command.get("target") or "").strip()
        if target and target in world.regions:
            name = target
        else:
            raw = (command.get("raw_input") or command.get("original_command")
                   or command.get("raw_command") or "").lower()
            best = ""
            for region_name in world.regions:
                pattern = rf'(?<![a-z]){re.escape(region_name.lower())}(?![a-z])'
                if re.search(pattern, raw) and len(region_name) > len(best):
                    best = region_name
            if not best and target:
                # Fuzzy fall-through: the executor's matcher for typo'd names
                match = self._executor.fuzzy_matcher.match(
                    target, list(world.regions.keys()))
                if match:
                    best = match[0]
            name = best
        if not name:
            return {"success": False, "message": (
                f"Name the landing, Sire — click a coastal province on the map "
                f"for {marshal.name}'s landing chip; {_admiralty_pointer()} "
                "lists the best landings.")}
        if name == marshal.location:
            return {"success": False, "message":
                    f"{marshal.name} already stands at {name}."}
        region = world.regions.get(name)
        if not getattr(region, "is_coastal", False):
            return {"success": False, "message": (
                f"{name} has no shore to land on — the expedition must make "
                "for a coastal province.")}
        adjacent = name in (world.regions.get(marshal.location).adjacent_regions
                            if world.regions.get(marshal.location) else [])
        if adjacent and not naval.is_sea_link(world, marshal.location, name):
            return {"success": False, "message": (
                f"{name} lies adjacent by land — march there; the fleet is "
                "for crossings the army cannot make.")}
        # Row FUN, FUN-5: a fleet sails only its own seas — the same
        # predicate the chips, the reasons and the enemy read (GR5).
        # (A court whose ships sail no sea at all hears the embark gate's
        # answer below instead: where a naval yard may be raised.)
        _far = ("" if naval.sails_no_sea(world, marshal.nation)
                else naval.shore_out_of_reach_reason(world, marshal.nation, name))
        if _far:
            return {"success": False, "message": f"No landing at {name}: {_far}."}
        # NV-4 review (Aug 2, 2026) — THE CONSENT GATE. The land game asks
        # a neutral's leave before an army enters; the sea game did not,
        # so an expedition could put a corps on ANY neutral's coast with
        # no diplomacy at all — the neutrality-bypass hole. The rule is
        # the SAME predicate the AI's own targeting already used (GR5,
        # single source): our own soil is a sealift, an at-war shore is
        # the verb's whole point, and anyone else must actually RECEIVE
        # us — an ally, a vassal, or a court at
        # AI_EXPEDITION_HOST_RELATION or better (Portugal, 1808).
        holder = getattr(region, "controller", None)
        if (holder and holder != marshal.nation
                and not world.is_at_war(marshal.nation, holder)
                and not naval.is_expedition_host(world, marshal.nation, holder)):
            from backend.display_names import display_nation
            return {"success": False, "message": (
                f"{display_nation(holder)} has not opened her ports to our "
                f"army, Sire — a court receives an expedition only as a "
                f"friend (relation {naval.AI_EXPEDITION_HOST_RELATION} or "
                f"better), an ally, or a vassal. Court them first, or make "
                f"it war.")}
        return name

    # ──────────────────────────────────────────────────────────────────
    # naval_diversion — the Grand Diversion (§5.3.3a), once per war
    # ──────────────────────────────────────────────────────────────────

    def _execute_naval_diversion(self, command: Dict, game_state: Dict) -> Dict:
        world = game_state.get("world")
        if not world:
            return {"success": False, "message": "No active game."}
        actor = command.get("_acting_nation") or getattr(world, 'player_nation', 'France')
        if not naval.has_naval_layer(world):
            return {"success": False, "message": (
                "This campaign has no naval theatre, Sire.")}
        misaddressed = _admiralty_misaddressed(
            command, world, actor, "order the diversion")
        if misaddressed:
            return misaddressed
        # ── PC15-7: quote-then-confirm, the expedition's own idiom ──
        # The typed Grand Diversion resolved IRREVERSIBLY on one line
        # ("order the diversion" at readiness 53 → "caught coming home …
        # loses 46 sail") while its sibling naval_expedition quotes and
        # confirms. Same two-step now: the once-per-war 45% gamble states
        # its terms first. AI callers pass `_acting_nation` and confirm
        # implicitly (the rung already weighed it — GR5 unchanged).
        if actor == getattr(world, 'player_nation', 'France'):
            raw = (command.get("raw_input") or command.get("original_command")
                   or command.get("raw_command") or "").lower()
            confirmed = bool(command.get("confirmed")) or bool(
                re.search(r'\bconfirm(ed)?\b|\bset sail\b', raw))
            if not confirmed:
                rec = naval.get_fleet(world, actor)
                if not rec or int(rec.get("ships", 0) or 0) <= 0:
                    return {"success": False,
                            "message": "We have no fleet to sail, Sire."}
                # Row FUN, S16: with no hostile fleet the card quoted its
                # odds, then refused on "Order the diversion" — it refuses
                # here, in the resolver's own sentence, before any question.
                if (naval.diversion_wait(world, actor) > 0
                        or naval.diversion_hostile(world, actor) is None):
                    # SR-5c: the refusal names the wait, from the resolver's
                    # own sentence (one source).
                    return naval.resolve_diversion(world, actor)
                # Aug 30, 2026 review: shown = applied. The failure arm
                # docks readiness BEFORE the battle, so the quoted "current
                # readiness" was never the readiness she fought at. One
                # source, read here and by `resolve_diversion`.
                readiness = naval.diversion_failure_readiness(rec)
                # FA-31: state the thing being bought, not only the price.
                # ⚠ This arm is `awaiting_clarification` / `free_action` —
                # LOCAL_PLANNING, not a hard stop — so the player may end a
                # turn between the quote and the answer and the number goes
                # stale, exactly as the UX23-A reward price did (measured:
                # a quote of "readiness 60" resolving two turns later at
                # 50). The GUARANTEE is therefore the outcome sentence in
                # `resolve_diversion`, which is derived live after the
                # window is set; this clause is the advice.
                forecast_clause = naval.window_forecast_clause(world, actor)
                forecast_line = (f" And mark this, Sire: {forecast_clause}."
                                 if forecast_clause else "")
                # S14E-14: the card priced the window and the wait but not
                # the fleet a failure loses. The forecast reads the failure
                # arm's own readiness and `resolve_fleet_action`'s own
                # arithmetic (`naval.diversion_failure_clause`).
                price = naval.diversion_failure_clause(world, actor)
                price_line = f" {price}" if price else ""
                # FA-64: the Admiralty chip warned "no army is staged to use
                # the open water" and the TYPED confirm did not, so the
                # player who typed the order was the one who never heard it
                # — the once-per-war feint spent on a window nobody could
                # march through. ⚠ NOT the chip's whole note builder: since
                # FA-31 that note ENDS with the same forecast sentence
                # `forecast_line` already carries, so appending it would say
                # the 45% figure twice and the forecast twice. One clause.
                # S14G-31's sibling (X31.4): the card named the staged army
                # only by its absence; with the camp staged it now says what
                # the open water is for, off the same predicate.
                camp_line = (
                    f" An army is staged to use the open water "
                    f"({int(naval.camp_strength(world, actor)):,} men in the camp)."
                    if naval.camp_staged(world, actor) else
                    " No army is staged to use the open water.")
                return {
                    "success": True,
                    "free_action": True,
                    "state": "awaiting_clarification",
                    "type": "clarification",
                    "naval_confirm": True,
                    # WO slice 6: the modal had no subject, so it opened
                    # "MARSHAL ASKS:" — and the terminal line beside it
                    # read "Marshal requests clarification". The KEY must
                    # stay `marshal` (both client consumers read it and the
                    # slice touches no `.gd`), but a Grand Diversion has no
                    # marshal: `_execute_naval_diversion` never reads
                    # `world.marshals`, `resolve_diversion` is nation-keyed,
                    # and the parser refuses "Villeneuve, order the
                    # diversion". The admiral is NOT a safe subject either —
                    # 4 of the 10 authored fleets have no `admiral` row. So
                    # the subject is the standing institution, which reads
                    # correctly in BOTH renderings: the title upper-cases it
                    # ("THE ADMIRALTY ASKS:") and the terminal line does not
                    # ("The Admiralty requests clarification").
                    "marshal": "The Admiralty",
                    "original_command": command.get("raw_command", ""),
                    "message": (
                        (f"The Grand Diversion is drawn up, Sire. The fleet "
                         f"sails to draw the enemy squadrons off station: "
                         f"{naval.diversion_odds(world, actor)} times in 100 "
                         f"at her readiness "
                         f"({int(rec.get('readiness', 0) or 0)}) the crossings she "
                         f"covers open for {naval.WINDOW_TURNS} turns; otherwise "
                         f"she is caught coming home and fights at readiness "
                         f"{readiness}. Whatever the outcome, she may try it "
                         f"again {naval.DIVERSION_WAIT_TURNS} turns from now.")
                        + f"{price_line}{camp_line}{forecast_line} "
                        # S14G-X138: the diversion's price, from the table.
                        f"Ordering it costs "
                        f"{naval.ap_price_words(world, 'naval_diversion')}. "
                        f"Sail? (yes / no)"),
                    "options": [
                        {"label": "Order the diversion",
                         "command": "order the diversion confirmed",
                         "aliases": ["sail", "set sail", "yes", "go"]},
                        {"label": "Stand down", "command": "cancel",
                         "aliases": ["stand down", "no"]},
                    ],
                }
        outcome = naval.resolve_diversion(world, actor)
        result = dict(outcome)
        if outcome.get("success"):
            result["events"] = [{"type": "naval_diversion", "nation": actor,
                                 "window": bool(outcome.get("window"))}]
            result["new_state"] = game_state
        return result
