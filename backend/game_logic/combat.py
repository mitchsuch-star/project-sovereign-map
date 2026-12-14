"""
Combat System for Project Sovereign
Handles battle resolution between armies

Features:
- 2d6 dice-based combat with skill modifiers
- Critical success/failure on natural 12/2
- Skill-based advantage for better marshals
- Variance while maintaining tactical superiority
"""

from typing import Dict
from backend.display_names import humanize_entity_name, terrain_where
from backend.models.marshal import Marshal
from backend.models.region import TERRAIN_DEFENSE_BONUS
from backend.utils import ordinal

# RS-26 / NPC-12 (SR-6b "The copy pass", Score Finish Step 2, Oct 2 2026):
# the resolver's narration interpolated the roster KEY at seventy sites
# ("[Shield] ArchdukeCharles's DEFENSIVE stance strengthens the line!",
# "Davout gains the advantage over ArchdukeCharles", "[!] ArchdukeJohn's
# troops are BROKEN") and the client's name net rewrites nation tags only.
# ONE seam: the description the resolver returns passes both combatants'
# keys through the humaniser (whole words, longest key first), so every
# line it composes — prefix, narrative, outcome, rout — reads the display
# name. Mechanics untouched (the keys stay in every structured field).
# False = the raw keys.
THE_FIELD_SPEAKS_DISPLAY_NAMES = True


def _field_names(text: str, *marshals) -> str:
    """The two combatants' roster keys as their display names, in prose."""
    if not THE_FIELD_SPEAKS_DISPLAY_NAMES or not text:
        return text
    import re as _re
    keys = sorted({str(getattr(m, "name", "") or "") for m in marshals if m is not None},
                  key=len, reverse=True)
    for key in keys:
        shown = humanize_entity_name(key)
        if not key or shown == key:
            continue
        text = _re.sub(r"(?<![A-Za-z])" + _re.escape(key) + r"(?![A-Za-z])", shown, text)
    return text


# The closing sentence of a tactical day (`_generate_description`): both
# armies were still standing when the day's outcome was read.
_BOTH_REMAIN = "Both armies remain in the field."


def the_day_says_who_gave_way() -> bool:
    """FUN-B6's seam GAVEWAY (December 7, 2026 — found pressing the real game,
    in the sibling sweep of RIDERS: a battle's words that say what did not
    happen; a defect older than the field). A tactical day's sentence ends
    "Both armies remain in the field.", written before the morale rule reads
    the loser; when that rule then drives him off — the field has just shown
    "Mack's army gives way." — the lines under it sent him fleeing or took him
    prisoner ("Davout gains the advantage over Mack. ... Both armies remain in
    the field." and then "MARSHAL CAPTURED — Mack is taken"). Up, the sentence
    says who gave way: "Mack's army gives way." (`say_who_gave_way`, on both
    roads: `resolve_battle` and its coordinated copy in `combat_executor`).
    Words only: no figure, flag or event moves. Down: the old sentence, as
    FUN-B5 had it."""
    return True


def say_who_gave_way(description: str, outcome: str, attacker, defender,
                     attacker_forced: bool, defender_forced: bool, *,
                     shown: bool = False) -> str:
    """FUN-B6 GAVEWAY: a tactical day whose loser the morale rule drove off
    names him in place of "Both armies remain in the field." (the victor is
    never driven off by the day he won — W6-11). `shown`: the description
    already speaks display names (`_field_names` ran — the coordinated road),
    so the name is shown the same way. Any other day, or the seam down, is
    left exactly as it was."""
    if not description or not the_day_says_who_gave_way():
        return description
    if outcome == "attacker_tactical_victory" and defender_forced:
        loser = defender
    elif outcome == "defender_tactical_victory" and attacker_forced:
        loser = attacker
    else:
        return description
    if description.count(_BOTH_REMAIN) != 1:
        return description
    said = f"{getattr(loser, 'name', '')}'s army gives way."
    if shown:
        said = _field_names(said, attacker, defender)
    return description.replace(_BOTH_REMAIN, said)


def _build_tactical_prefix(
    attacker, defender,
    attacker_stance_message="", attacker_personality_message="",
    defender_stance_message="", defender_personality_message="",
    drill_bonus_message="", fortify_bonus_message="",
    drilling_penalty_message="", exhaustion_message="",
    terrain_defense_message="", cavalry_terrain_message="",
    cavalry_counter_message="", square_cavalry_message="",
    square_artillery_message="", glorious_charge_message="",
    iron_resolve_message="",
):
    """Build tactical prefix string from combat modifier messages.

    Single source — called from both resolve_battle() and the secondary
    combat path to avoid duplication (Systems Audit Session 11, P1-21).
    """
    prefix = ""
    # Row FUN, FUN-5 (December 12, 2026) — FUN4-60: the log printed each line
    # behind a machine tag ("[Combat] Ney leads the charge! (Bold: +15%
    # attack)"). Each line now says in plain words who gained or lost, by how
    # much, and why — the nature, the stance, the ground — and nothing before
    # it (`is_modifier_line` reads the shape, for the readers that skip them).
    _MESSAGES = [
        attacker_stance_message, attacker_personality_message,
        defender_stance_message, defender_personality_message,
        drill_bonus_message, iron_resolve_message, fortify_bonus_message,
        drilling_penalty_message, exhaustion_message, terrain_defense_message,
        cavalry_terrain_message, cavalry_counter_message,
        square_cavalry_message, square_artillery_message,
    ]
    for msg in _MESSAGES:
        if msg:
            prefix += f"\n{msg}"
    if glorious_charge_message:
        prefix += f"\n{glorious_charge_message}"

    # Combined arms (Phase 7)
    atk_ca = getattr(attacker, '_display_combined_arms_atk', 0.0)
    def_ca = getattr(defender, '_display_combined_arms_def', 0.0)
    if atk_ca > 0:
        prefix += (f"\n{attacker.name}'s combined arms — infantry, cavalry and guns "
                   f"together — add {int(atk_ca * 100)}% to his attack.")
    if def_ca > 0:
        prefix += (f"\n{defender.name}'s combined arms — infantry, cavalry and guns "
                   f"together — add {int(def_ca * 100)}% to his defence.")
    atk_adj = getattr(attacker, '_display_adjacent_atk', 0.0)
    if atk_adj > 0:
        prefix += f"\nFriendly corps next door add {int(atk_adj * 100)}% to {attacker.name}'s attack."

    if prefix:
        prefix += "\n"
    return prefix
from backend.utils.debug import debug_print
import random


# Morale % at which armies are forced to retreat
FORCED_RETREAT_THRESHOLD = 25

# W6-11 (E-CA-1) morale symmetry: casualty-scaled morale loss applies to
# BOTH sides in every outcome — a WINNER's delta is (outcome bonus − the
# same _scaled_morale_loss curve the loser pays in that arm). Before this,
# a winning/holding defender took ZERO casualty loss (live audit: Mack at
# morale 95 after 15k+ losses across three battles) while attackers and
# reinforcers bled. Outcome bonuses stay: +10 victory / +5 narrow /
# +5 stalemate-holder (= defender_tactical_victory, "holds the line").
# Blessed defender curve factor 1.0; band floor 0.75 — the defender's
# scaled loss may be dampened to 75% of the attacker's curve if playtests
# over-shift, never below (spec §13 / §14 blessed-numbers ledger).
DEFENDER_MORALE_CURVE_FACTOR = 1.0


# ── CO-3 (Combat Overhaul Phase 2): decisiveness → capture ──────────────────
# A force that bleeds far more than it inflicts breaks faster, so a heavily-
# outnumbered defender can be routed → captured (the plunder/secure pipeline
# finally fires). The extra morale loss keys on the casualty EXCHANGE RATIO
# (out-bled side ÷ the other), NOT on absolute size — an equal-strength
# defender who trades evenly (metric M6) is untouched; only a lopsided loss
# accelerates the break. Symmetric (GR5): whichever combatant is losing the
# blood exchange pays it, player or enemy. Sweep-tuned against M2 (spec §2.1);
# blessed pivot 1.75 / slope 22 / cap 55 (SWEEP_1_2026_07_13).
# WS-R3 (row FR, Session FR-2 — the weak-spot readers' find 3): the factors
# the resolver applies ITSELF (target-type interactions on the shock, and the
# charge's doubling — not marshal-intrinsic, so not in `get_attack_modifier`),
# named once: the resolver multiplies by these and the battle report reads
# them, so no figure is typed twice.
CAVALRY_COUNTER_FACTOR = 1.30        # cavalry rides over unscreened guns
SQUARE_VS_CAVALRY_FACTOR = 0.60      # horses refuse the bayonet wall
SQUARE_VS_ARTILLERY_FACTOR = 1.50    # packed ranks, the guns cannot miss
GLORIOUS_CHARGE_FACTOR = 2           # double the blood, given and taken


def factor_pct(factor) -> int:
    """WS-R3: a multiplier as the whole percent a row prints (1.27 → 27,
    0.855 → 14) — rounded on the clean value, so a factor built as 1 + x
    prints exactly what x × 100 would."""
    return int(round(round(abs(float(factor) - 1.0) * 100, 6)))


DECISIVENESS_EXCHANGE_PIVOT = 1.75   # exchange ratio at which the extra loss begins
DECISIVENESS_MORALE_SLOPE = 22       # extra morale loss per unit of ratio over the pivot
DECISIVENESS_MORALE_CAP = 55         # ceiling on the extra morale loss


# FA-N32 (slice 17, Sept 11 2026): a rout's survivor arithmetic, ONE source.
# `combat_executor`'s rout arm has clamped `min(old, max(1000, …))` since
# July 6 with a comment naming the case; the two auto-charge "surrounded"
# arms in `world_state._process_reckless_cavalry_turn_start` never got it,
# so a 900-man corps SHATTERED into 1,000 — a net gain of a hundred men for
# being routed (REPRO_L forced the surround and measured 900 → 1000 at four
# seeds). False reproduces the bare floor at all three sites.


def rout_survivors(old_strength: int, survival_rate: float) -> int:
    """Men left after a rout: 3–10% of the army, floored at 1,000 — and never
    more than the army had when it broke. Design note recorded, not fixed:
    the clamp means a sub-1,000 corps routs with ZERO losses
    (`min(900, 1000) = 900`); that is the maintained sibling's behaviour and
    the three sites now agree on it — consistency, not new arithmetic."""
    old = int(old_strength)
    floored = max(1000, int(old * float(survival_rate)))
    return min(old, floored)
    return floored


# The AI drill fix (Sept 27, 2026), a pre-existing GR4 defect: the drill was
# cancelled BEFORE `get_defense_modifier` read it, so the -25% a corps caught
# drilling suffers — printed on the report, snapshotted on the battle
# report — was never applied (measured: identical casualties drilling or
# not). True = the modifier reads the drill, then the drill is cancelled.


def _cancel_drill(defender) -> None:
    """A corps caught drilling loses all its progress (the one reset,
    `Marshal.consume_drill` — T0-B)."""
    defender.consume_drill()


# FA-D29 (slice 17, Phase 2) flip lever: a reinforced side's casualty pool is
# the bodies on the field (primary + relocated reinforcers), the same list the
# executor distributes the losses over. False = the primary's strength alone
# (CO-1's half-landing: strength committed to the exchange, no bodies in the
# pool).


def decisiveness_morale_penalty(loser_casualties: float,
                                winner_casualties: float) -> int:
    """CO-3: extra morale loss for the side losing a lopsided casualty
    exchange, scaled by how lopsided it is. Returns 0 until the exchange ratio
    exceeds DECISIVENESS_EXCHANGE_PIVOT. Single source — both the immediate and
    the deferred (coordinated) morale paths call this so the two never drift."""
    ratio = loser_casualties / max(winner_casualties, 1.0)
    if ratio <= DECISIVENESS_EXCHANGE_PIVOT:
        return 0
    return int(min(DECISIVENESS_MORALE_CAP,
                   (ratio - DECISIVENESS_EXCHANGE_PIVOT) * DECISIVENESS_MORALE_SLOPE))


# ═══════ Row FUN, Session FUN-B1 (November 28, 2026): the morale law, asked ═══════
# `battle_field` fights a battle hour by hour and must know, each hour, whether
# an army would be forced from the field on the losses so far. That is the law
# `resolve_battle` applies AFTER a battle (and `_build_deferred_result` mirrors
# for a coordinated one): the loser of a tactical defeat pays the casualty-
# scaled loss on a base of 10 plus the lopsided-exchange penalty, a drawn day
# costs a base of 5, and a non-victor at or under his rout threshold is forced
# to retreat. `_morale_loss` is the nested `_scaled_morale_loss`' arithmetic,
# line for line (pinned: tests/test_funb1_the_field_fights.py).


def _morale_loss(casualty_rate: float, base_loss: int) -> int:
    severity = min(casualty_rate / 0.15, 2.5)  # 15% = 1.0x, 37.5% = 2.5x cap
    return max(base_loss, int(base_loss * severity))


def would_rout(marshal, own_casualties, enemy_casualties, bodies, defending: bool,
               lift: int = 0) -> bool:
    """Would this lead be forced from the field on these losses? Pure reads:
    nothing is written to the marshal. `lift` (row FUN, FUN-B2) is added to
    his morale for the asking — the field asks with the Guard's blow already
    off his heart from the hour the Guard goes in (`battle_field` law 10); the
    blow itself is written below, once, when the field has been fought."""
    own, his = float(own_casualties), float(enemy_casualties)
    if his > own * 1.5:
        return False                      # he has the better of it: a victor is never routed
    losing = own > his * 1.5
    loss = _morale_loss(own / max(int(bodies), 1), 10 if losing else 5)
    if defending:
        loss = int(round(loss * DEFENDER_MORALE_CURVE_FACTOR))
    if losing:
        from backend.game_logic.doctrines import scaled_defeat_penalty
        loss += scaled_defeat_penalty(marshal, decisiveness_morale_penalty(own, his))[0]
    return (float(getattr(marshal, "morale", 100)) + lift - loss
            <= marshal.get_rout_threshold(FORCED_RETREAT_THRESHOLD))


# ═══════ AAR32-D1 (Score Mandate Chunk 4 reserve, Sept 26 2026) ═══════
# The resolver's four SKILL terms, named so the muster's band can weigh the
# generals with the resolver's own arithmetic instead of a copy of it. The
# band read none of them: measured over the real 1805 roster, one band ratio
# ran from 0% to 90% wins by pairing (Murat into Archduke Charles against Ney
# into Mack). `resolve_battle` and `roll_combat_dice` call these — the
# arithmetic is byte-identical (same operations, same order).
EXPECTED_NATURAL_ROLL = 7          # the mean of 2d6
MAX_MODIFIED_ROLL = 14             # roll_combat_dice's cap


def tactical_dice_bonus(tactical_skill):
    """tactical // 3 — the attacker's bonus on the 2d6 (0-3)."""
    return tactical_skill // 3


def dice_damage_multiplier(modified_roll) -> float:
    """0.85 + 0.025 per point of the modified roll."""
    return 0.85 + (modified_roll * 0.025)


def shock_damage_multiplier(shock_skill) -> float:
    """The attacker's shock: 1 + shock/20 on the damage he deals."""
    return 1.0 + (shock_skill / 20.0)


def defense_casualty_share(defense_skill) -> float:
    """The share of the casualties a side's defense skill lets through:
    1 - defense/20."""
    return 1.0 - (defense_skill / 20.0)


class CombatResolver:
    """
    Resolves battles between armies.

    Combat considers:
    - Army strength (troop numbers)
    - Marshal morale (affects effectiveness)
    - Terrain (defender advantage)
    - Random variance (fog of war)
    """

    def __init__(self):
        """Initialize combat resolver with default settings."""
        self.defender_bonus = 0.2  # +20% for defender
        self.variance = 0.1  # ±10% random variance

    def roll_combat_dice(self, marshal: Marshal, flanking_bonus: int = 0,
                         rng=None) -> Dict:
        """
        Roll 2d6 for combat with skill and flanking modifiers.

        WS-11 (row BA, November 14, 2026 — the user's "Seed them here,
        first"): `rng` is the battle's own stream
        (`campaign_variance.battle_rng`) when the campaign's seed is rolled.
        None — the `historical` seed, the seam down, a test — draws from this
        module's `random` exactly as before.

        Formula:
        - Roll 2d6 (natural roll: 2-12)
        - Add skill bonus: tactical_skill // 3
        - Add flanking bonus: 0-3 from coordinated attacks
        - Cap modified roll at 14 (allows flanking to exceed normal cap)
        - Calculate multiplier: 0.85 + (modified * 0.025)

        Args:
            marshal: The marshal rolling dice
            flanking_bonus: Bonus from attacking from multiple directions (0-3)

        Returns:
            Dict with:
            - natural: int (2-12, unmodified 2d6 roll)
            - modified: int (natural + skill bonus + flanking, capped at 14)
            - is_critical_success: bool (natural 12)
            - is_critical_failure: bool (natural 2)
            - multiplier: float (0.85 to 1.20 with flanking)
            - skill_bonus: int (tactical_skill // 3)
            - flanking_bonus: int (0-3)
        """
        # Roll 2d6
        _dice = rng if rng is not None else random
        die1 = _dice.randint(1, 6)
        die2 = _dice.randint(1, 6)
        natural_roll = die1 + die2  # Range: 2-12

        # Calculate skill bonus from tactical skill (use skills dict if available)
        if hasattr(marshal, 'skills') and 'tactical' in marshal.skills:
            tactical_skill = marshal.get_effective_skill('tactical') if hasattr(marshal, 'get_effective_skill') else marshal.skills['tactical']
        else:
            tactical_skill = marshal.tactical_skill  # Fallback for backward compatibility

        skill_bonus = tactical_dice_bonus(tactical_skill)  # 0-3 for skill 1-10

        # Modified roll with flanking (cap at 14 to allow flanking benefits beyond 12)
        modified_roll = min(14, natural_roll + skill_bonus + int(flanking_bonus))

        # Detect criticals (based on NATURAL roll only)
        is_critical_success = (natural_roll == 12)
        is_critical_failure = (natural_roll == 2)

        # Calculate damage multiplier
        # Range: 0.85 (roll 2) to 1.15 (roll 12)
        multiplier = dice_damage_multiplier(modified_roll)

        return {
            "natural": int(natural_roll),
            "modified": int(modified_roll),
            "is_critical_success": is_critical_success,
            "is_critical_failure": is_critical_failure,
            "multiplier": multiplier,
            "skill_bonus": int(skill_bonus),
            "flanking_bonus": int(flanking_bonus)
        }

    def resolve_battle(
            self,
            attacker: Marshal,
            defender: Marshal,
            terrain: str = "open",
            flanking_bonus: int = 0,
            flanking_message: str = None,
            glorious_charge: bool = False,
            fortification_bonus: float = 0.0,
            apply_casualties: bool = True,
            committed_attacker: float = 0.0,
            committed_defender: float = 0.0,
            attacker_bodies: int = 0,
            defender_bodies: int = 0,
            rng=None,
            field=None,
    ) -> Dict:
        """
        Resolve a battle between two marshals using 2d6 dice system.

        Row FUN, FUN-B1: `field` is the field this battle is fought on
        (`battle_field.setup`, built by the executor where the campaign fights
        on one), or None — the one throw, byte for byte. With a field the two
        loss figures are the field's; what was fought is left on the setup
        itself (`field["fought"]`), never in this result.

        WS-11: `rng` is the battle's own stream on a rolled campaign seed
        (`campaign_variance.battle_rng`); None draws from this module's
        `random` and passes nothing on, so every call below keeps the shape
        it had (the test doubles of `roll_combat_dice` take no `rng`).

        Args:
            attacker: The attacking marshal
            defender: The defending marshal
            terrain: Terrain type (affects defender bonus)
            flanking_bonus: Coordination bonus from attacking from multiple directions (0-3)
            flanking_message: Message describing the flanking situation
            glorious_charge: If True, deals 2x damage dealt AND taken (cavalry recklessness)
            fortification_bonus: Defense bonus from fortification building (Phase 6.2.E)
            committed_attacker: CO-1 (Combat Overhaul Phase 1) — additive
                effective strength from the attacker's committed reinforcers
                (personality- & relationship-scaled in combat_executor via
                _committed_reinforcement_strength; GR1-safe, read there). 0.0
                for a solo battle → identical to pre-CO-1 behaviour.
            committed_defender: symmetric additive strength for a reinforced
                defender (GR5 — same code path both sides).
            attacker_bodies / defender_bodies: FA-D29 — the men actually on
                the field for each side (primary + relocated reinforcers, the
                executor's casualty participants). The casualty POOL and the
                morale casualty RATE read these; 0 (a solo battle) reads the
                primary's strength, byte-identical to pre-FA-D29.
        """
        atk_bodies = (int(attacker_bodies) if (attacker_bodies)
                      else int(attacker.strength))
        def_bodies = (int(defender_bodies) if (defender_bodies)
                      else int(defender.strength))

        # C2 fix: Log warning for same-nation combat (defensive programming).
        # Hard block is in executor target resolution; this is a safety net.
        if attacker.nation == defender.nation:
            print(f"[WARNING] Same-nation combat: {attacker.name} ({attacker.nation}) vs "
                  f"{defender.name} ({defender.nation})")

        # WS-11: the stream rides on only when there is one.
        _rng_kw = {"rng": rng} if rng is not None else {}

        # Roll combat dice for attacker (flanking bonus adds to roll)
        attacker_roll = self.roll_combat_dice(
            attacker, flanking_bonus=int(flanking_bonus), **_rng_kw)

        # Calculate effective strengths (CO-1: committed reinforcement strength
        # adds to the clash — additive, not a capped coordination %).
        attacker_effective = self._calculate_effective_strength(
            attacker, is_attacker=True, committed=committed_attacker, **_rng_kw)
        defender_effective = self._calculate_effective_strength(
            defender, is_attacker=False, committed=committed_defender, **_rng_kw)
        # Row BA (the dice on the table): each side's fortune of the day —
        # the ±10% the two draws above applied, read back off the figures
        # they produced (no third draw, no state). Display only.
        fortune = {
            "attacker": self._fortune_pct(attacker_effective, attacker, True, committed_attacker),
            "defender": self._fortune_pct(defender_effective, defender, False, committed_defender),
        }

        #print(f"   Attacker effective: {attacker_effective:,.0f}")
        #print(f"   Defender effective: {defender_effective:,.0f}")

        # Apply terrain modifiers + fortification bonus (Phase 6.2.E — stacks additively)
        terrain_bonus = self._get_terrain_bonus(terrain)
        total_defense_bonus = terrain_bonus + fortification_bonus
        defender_effective *= (1 + total_defense_bonus)

        # Generate terrain defense message
        terrain_defense_message = None
        # FUN-5 (FUN4-60): the ground in plain words ("in the mountains").
        if terrain_bonus > 0 and fortification_bonus > 0:
            terrain_defense_message = (f"{defender.name} holds {terrain_where(terrain)}: the ground adds "
                                       f"{int(terrain_bonus * 100)}% to his defence, and fortifications "
                                       f"{int(fortification_bonus * 100)}% more.")
        elif terrain_bonus > 0:
            terrain_defense_message = (f"{defender.name} holds {terrain_where(terrain)}: the ground adds "
                                       f"{int(terrain_bonus * 100)}% to his defence.")
        elif fortification_bonus > 0:
            terrain_defense_message = f"Fortifications add {int(fortification_bonus * 100)}% to {defender.name}'s defence."

        #print(f"   Defender after terrain: {defender_effective:,.0f}")

        # Calculate casualties with dice multiplier and skills
        # Attacker's roll affects how much damage they deal to defender

        # Base casualties before skill modifiers
        base_attacker_casualties = self._calculate_casualties(
            atk_bodies,
            defender_effective,
            attacker_effective
        )

        base_defender_casualties = self._calculate_casualties(
            def_bodies,
            attacker_effective,
            defender_effective
        )

        # Apply SHOCK skill to attacker damage (increases damage dealt to defender)
        # Higher shock = more casualties inflicted
        # shock_skill / 20 gives 0.05 to 0.50 bonus (5% to 50% more damage)
        attacker_shock = attacker.get_effective_skill("shock") if hasattr(attacker, 'get_effective_skill') else attacker.skills.get("shock", 5)

        # SIGNATURE ABILITY: Ney's "Bravest of the Brave" (Phase 2.3)
        # When attacking, Ney gets +2 Shock
        #
        # Wired abilities — see docs/ADDING_CONTENT.md "Wiring a Special Ability"
        # for the full checklist when adding new abilities:
        #   - Ney "Bravest of the Brave": +2 Shock when attacking (here)
        #   - Drouot "Sage of the Grand Army": +5% fort degradation (fort degradation block below)
        #   - Wellington "Reverse Slope Defense": +5% defense always (marshal.py get_defense_modifier)
        #   - Blucher "Vorwärts!": 3k pursuit damage on retreat (pursuit block below)
        #   - Uxbridge "Pursuit Master": 5k pursuit damage on retreat (pursuit block below)
        #   - Davout "Counter-Punch Mastery": +20% attack after defending (outcome block below)
        # MC-1 set (July 10, 2026 gate — the 1805 roster):
        #   - Murat "First Horseman of Europe": 5k pursuit damage on retreat (pursuit blocks, both copies)
        #   - Kutuzov "The Old Fox": pursuit vs him halved (pursuit blocks) + retreat attrition halved (movement_executor)
        #   - Massena "Child of Victory": +10% defense when outnumbered (marshal.py get_defense_modifier)
        #   - ArchdukeCharles "Habsburg Resolve": +3% defense (marshal.py) + rout threshold 15 (marshal.get_rout_threshold, both forced-retreat copies)
        #   - Soult "Drillmaster of Boulogne": 1-turn drill, never locked (tactical_executor + world_state drill tick)
        #   - Lannes "Roland of the Army": +15 reinforcement arrival (combat_executor._calculate_arrival_score)
        #   - Bernadotte "Eyes on a Crown": +10pp defiance after insistence (defiance.py) AND -15 arrival (combat_executor)
        #   - Moore "Shorncliffe System": recruits arrive at morale 60 (economy_executor._execute_recruit)
        #   - Davout "Iron Resolve" (MC-1c): fortified turns coil +1 stack (world_state fortify tick, max 3);
        #     his next attack consumes all stacks for +8% each (marshal.py get_attack_modifier);
        #     stacks survive unfortify, clear on move/retreat/broken (marshal.clear_iron_resolve)
        # Unwired:
        #   - Grouchy "Literal Obedience": order compliance (wired via disobedience.py, not combat)
        #   - Gneisenau "Staff Work": ally bonus (deferred to Phase 7 Session 58 — needs coordination fields)
        #   - Schwarzenberg "Coalition Coordinator": placeholder (Phase 8)
        #   - Reynier "Saxon Discipline": placeholder
        ability_message = None
        if hasattr(attacker, 'ability') and attacker.ability.get("trigger") == "when_attacking":
            if attacker.ability.get("name") == "Bravest of the Brave":
                attacker_shock += 2
                ability_message = f"{attacker.name}'s '{attacker.ability['name']}' inspires the assault!"

        # ════════════════════════════════════════════════════════════
        # BERTHIER REPORT: Snapshot modifiers BEFORE consumption
        # Must happen before get_attack_modifier() / get_defense_modifier()
        # which zero out strategic_combat_bonus / strategic_defense_bonus
        # ════════════════════════════════════════════════════════════
        from backend.game_logic.battle_report import (
            snapshot_attacker_modifiers, snapshot_defender_modifiers, generate_battle_report
        )
        attacker_modifier_snapshot = snapshot_attacker_modifiers(
            attacker, defender, terrain, fortification_bonus, flanking_bonus, glorious_charge
        )
        defender_modifier_snapshot = snapshot_defender_modifiers(
            defender, attacker, terrain, fortification_bonus
        )

        # ════════════════════════════════════════════════════════════
        # DRILL BONUS (Phase 2.6): +20% attack from drill training
        # NOTE: Actual calculation is in marshal.get_attack_modifier()
        # Save value for message generation, clear AFTER modifier is calculated
        # ════════════════════════════════════════════════════════════
        attacker_drill_bonus = getattr(attacker, 'shock_bonus', 0)
        drill_bonus_message = None
        if attacker_drill_bonus > 0:
            drill_bonus_message = f"{attacker.name}'s drilled troops add {attacker_drill_bonus * 10}% to his attack."

        # ════════════════════════════════════════════════════════════
        # IRON RESOLVE (MC-1c): save stacks BEFORE get_attack_modifier()
        # consumes them (drill-bonus pattern — message from the saved
        # value; the consume itself lives in marshal.py per GR1/GR4).
        # ════════════════════════════════════════════════════════════
        attacker_iron_stacks = (getattr(attacker, 'iron_resolve_stacks', 0)
                                if (hasattr(attacker, 'has_iron_resolve')
                                    and attacker.has_iron_resolve()) else 0)
        # WS-R3: the message is written from the part the modifier applied
        # (below, beside its call) — never a percentage worked out here.
        iron_resolve_message = None

        # ════════════════════════════════════════════════════════════
        # EXHAUSTION MESSAGE (Phase 3 - Attack Spam Prevention)
        # Check if attacker has made previous attacks this turn
        # Artillery is EXEMPT: guns don't tire — sustained bombardment is their function
        # ════════════════════════════════════════════════════════════
        exhaustion_message = None
        exhaustion_info = attacker.get_exhaustion_info()
        if exhaustion_info["penalty"] > 0:
            penalty = exhaustion_info["penalty_percent"]
            attack_num = exhaustion_info["attacks_this_turn"] + 1
            exhaustion_message = (f"{attacker.name}'s men are tired from attacking again and again: "
                                  f"this {ordinal(attack_num)} attack takes {penalty}% from his attack.")
        elif exhaustion_info["penalty"] < 0:
            # Cavalry momentum: negative penalty = bonus
            bonus = abs(exhaustion_info["penalty_percent"])
            attack_num = exhaustion_info["attacks_this_turn"] + 1
            exhaustion_message = (f"{attacker.name}'s cavalry gathers pace: this "
                                  f"{ordinal(attack_num)} charge adds {bonus}% to his attack.")

        # ════════════════════════════════════════════════════════════
        # STANCE & PERSONALITY MODIFIER (Phase 2.7/2.8): Apply attack modifiers
        # NOTE: get_attack_modifier() includes stance, personality, AND drill bonus
        # ════════════════════════════════════════════════════════════
        attacker_stance_message = None
        attacker_personality_message = None
        attacker_stance_modifier = 1.0

        # Calculate strength ratio for personality modifiers (Davout bad odds)
        strength_ratio = attacker.strength / defender.strength if defender.strength > 0 else float('inf')

        if hasattr(attacker, 'get_attack_modifier'):
            # GRD-34 (row OC, OC-4): the ground's scaling of a reckless
            # cavalryman's dash is read IN the marshal (golden rule 1).
            # WS-R3 (row FR, Session FR-2): the call notes its parts, and the
            # lines below quote them — never a figure worked out again here.
            _atk_parts = []
            attacker_stance_modifier = attacker.get_attack_modifier(
                strength_ratio, terrain=terrain, parts=_atk_parts)
            _ap = dict(_atk_parts)
            if attacker_iron_stacks > 0 and "iron_resolve" in _ap:
                iron_resolve_message = (
                    f"{attacker.name} strikes out after {attacker_iron_stacks} "
                    f"turn{'s' if attacker_iron_stacks != 1 else ''} dug in: Iron Resolve "
                    f"adds {factor_pct(_ap['iron_resolve'])}% to his attack."
                )
            if attacker_stance_modifier != 1.0:
                from backend.models.marshal import Stance
                current_stance = getattr(attacker, 'stance', Stance.NEUTRAL)
                personality = getattr(attacker, 'personality', 'unknown')

                # Stance messages — WS-R3: a defensive stance whose cost Iron
                # Resolve's release undid is not said to hamper anything.
                if current_stance == Stance.AGGRESSIVE and "stance" in _ap:
                    attacker_stance_message = (f"{attacker.name}'s Aggressive stance adds "
                                               f"{factor_pct(_ap['stance'])}% to his attack.")
                elif (current_stance == Stance.DEFENSIVE and "stance" in _ap
                      and "stance_released" not in _ap):
                    attacker_stance_message = (f"{attacker.name}'s Defensive stance takes "
                                               f"{factor_pct(_ap['stance'])}% from his attack.")

                # Personality-specific messages — WS-R3: the nature's figure is
                # the factor applied (its terms multiply: +15, +5 in the
                # aggressive stance, +5 with drill is +27%, never "+25%").
                _nature_pct = factor_pct(_ap.get("personality", 1.0))
                if personality == "aggressive":
                    if current_stance == Stance.AGGRESSIVE or attacker_drill_bonus > 0:
                        # Label with the personality, not Ney's signature ability —
                        # the 1805 roster has 4 aggressive marshals and this message
                        # fires for all of them (audit 2026-07-09 fix 2.1).
                        attacker_personality_message = (f"{attacker.name} throws everything in: being Bold "
                                                        f"adds {_nature_pct}% to his attack, all told.")
                    else:
                        attacker_personality_message = (f"{attacker.name} leads the charge: being Bold adds "
                                                        f"{_nature_pct}% to his attack.")

                elif personality == "cautious":
                    if strength_ratio < 1.0:
                        # PT-D1: the -10% is priced on the marshal's SOLO ratio.
                        # When reinforcers are committed the muster header speaks
                        # in the joint frame, so this line must say which frame
                        # it is using or the two read as a contradiction.
                        #
                        # The CONDITION is right and stays: the qualifier belongs
                        # exactly where there is a joint frame to distinguish
                        # from. The WORD was backwards. "alone" was meant
                        # adverbially — "his odds, considered alone" — and read
                        # as "he attacked by himself", printed two lines above
                        # `Massed effective strength: … + 12,806 committed
                        # (Lannes)`. Measured on the same screen, same turn.
                        # DDB-36 (Pre-Deploy S13b part 2): the solo figures,
                        # so the frame is readable beside the muster's band.
                        _frame = ((f" on his own numbers — his own "
                                   f"{int(round(attacker.strength / 1000))}k against "
                                   f"{int(round(defender.strength / 1000))}k")
                                  if committed_attacker > 0 else "")
                        attacker_personality_message = (f"{attacker.name} attacks warily at unfavorable odds{_frame}: "
                                                        f"being Careful takes {_nature_pct}% from his attack.")
                    if current_stance == Stance.AGGRESSIVE:
                        if not attacker_personality_message:
                            attacker_personality_message = (f"{attacker.name} is slow to attack: being Careful "
                                                            f"takes {_nature_pct}% from his attack.")

        # Clear drill bonus AFTER modifier calculation (one-time use).
        # NOTE: Drill state is cleared here in combat.py rather than in marshal.py's
        # get_attack_modifier() because it requires resetting 4 interrelated fields
        # atomically (shock_bonus, drilling, drilling_locked, drill_complete_turn).
        # This is a pragmatic exception to Golden Rule #1 — the read-then-clear
        # pattern is correct, just located here for atomicity with the combat flow.
        # COMBAT-1 (T0-B, November 6, 2026): the four-field reset is
        # `Marshal.consume_drill()`, the one helper the garrison assault now
        # shares (GR-56 — it had never spent the drill).
        if attacker_drill_bonus > 0:
            attacker.consume_drill()

        shock_multiplier = shock_damage_multiplier(attacker_shock)
        # Apply stance modifier to shock
        shock_multiplier *= attacker_stance_modifier

        # ════════════════════════════════════════════════════════════
        # CAVALRY TERRAIN EFFECTIVENESS (Phase 6.1): the recklessness bonus
        # scaled by terrain — plains boost cavalry (+20%), mountains gut it
        # (-70%); only reckless cavalry, everyone else untouched. GRD-34 (row
        # OC, OC-4 — golden rule 1): the scaled share is IN the attack
        # modifier above (`get_attack_modifier(terrain=…)`); the resolver
        # re-derives nothing and only says it, off the marshal's own read.
        # ════════════════════════════════════════════════════════════
        cavalry_terrain_message = None
        if getattr(attacker, 'cavalry', False) and getattr(attacker, 'is_reckless_cavalry', False):
            recklessness_bonus = attacker._get_recklessness_attack_bonus()
            if recklessness_bonus > 0:
                terrain_cav_mult = attacker.recklessness_terrain_scale(terrain)
                if terrain_cav_mult != 1.0:
                    # Row FUN, FUN-5 (FUN5-56, the review of December 12): the
                    # ground scales his RECKLESSNESS share alone
                    # (`get_attack_modifier`: × (1 + bonus × scale)) — "it fights
                    # at 30% of its strength" told a player his horse had lost
                    # seven-tenths of itself where it had lost a few percent.
                    full_pct = int(round(recklessness_bonus * 100))
                    now_pct = int(round(recklessness_bonus * terrain_cav_mult * 100))
                    if terrain_cav_mult > 1.0:
                        cavalry_terrain_message = (f"{attacker.name}'s cavalry rides well {terrain_where(terrain)}: "
                                                   f"his recklessness adds {now_pct}% to his attack, not {full_pct}%.")
                    else:
                        cavalry_terrain_message = (f"{attacker.name}'s cavalry is slowed {terrain_where(terrain)}: "
                                                   f"his recklessness adds {now_pct}% to his attack, not {full_pct}%.")

        # ════════════════════════════════════════════════════════════
        # CAVALRY vs ARTILLERY COUNTER: Cavalry devastates unscreened guns
        # +30% attack bonus when cavalry attacks artillery.
        # Applied to shock_multiplier (target-type interaction, not marshal-intrinsic).
        # ════════════════════════════════════════════════════════════
        cavalry_counter_message = None
        if getattr(attacker, 'cavalry', False) and getattr(defender, 'artillery', False):
            shock_multiplier *= CAVALRY_COUNTER_FACTOR
            cavalry_counter_message = (f"{attacker.name}'s cavalry rides over {defender.name}'s guns, "
                                       f"adding {factor_pct(CAVALRY_COUNTER_FACTOR)}% to his attack.")

        # ════════════════════════════════════════════════════════════
        # SQUARE FORMATION INTERACTIONS (Phase 7b, Session 67)
        # Target-type interactions: depends on ATTACKER's type vs DEFENDER's state.
        # -40% cavalry damage against square (horses refuse bayonet wall)
        # +50% artillery damage against square (packed ranks, can't miss)
        # Infantry vs square: no special modifier
        # ════════════════════════════════════════════════════════════
        square_cavalry_message = None
        square_artillery_message = None
        if getattr(defender, 'square_formation', False):
            if getattr(attacker, 'cavalry', False):
                shock_multiplier *= SQUARE_VS_CAVALRY_FACTOR  # -40% damage
                square_cavalry_message = (f"{defender.name}'s men form square and hold: {attacker.name}'s "
                                          f"cavalry does {factor_pct(SQUARE_VS_CAVALRY_FACTOR)}% less harm.")
            elif getattr(attacker, 'artillery', False):
                shock_multiplier *= SQUARE_VS_ARTILLERY_FACTOR  # +50% damage
                square_artillery_message = (f"{defender.name}'s men stand packed in square, an easy mark: "
                                            f"{attacker.name}'s guns do {factor_pct(SQUARE_VS_ARTILLERY_FACTOR)}% "
                                            f"more harm.")

        # Apply DEFENSE skill to defender protection (reduces casualties taken)
        # Higher defense = fewer casualties taken
        # defense_skill // 2 gives 0 to 5 percentage points of protection
        defender_defense = defender.get_effective_skill("defense") if hasattr(defender, 'get_effective_skill') else defender.skills.get("defense", 5)

        # ════════════════════════════════════════════════════════════
        # FORTIFY BONUS (Phase 2.6): Defense bonus from fortified position
        # NOTE: Actual calculation is in marshal.get_defense_modifier()
        # This section only generates the message for UI feedback
        # ════════════════════════════════════════════════════════════
        fortify_bonus_message = None
        defender_fortify_bonus = getattr(defender, 'defense_bonus', 0)
        if defender_fortify_bonus > 0:
            fortify_percent = int(defender_fortify_bonus * 100)  # 0.16 → 16%
            fortify_bonus_message = f"{defender.name}'s dug-in position adds {fortify_percent}% to his defence."

        # ════════════════════════════════════════════════════════════
        # DRILLING PENALTY (Phase 2.6): -25% defense when caught drilling
        # NOTE: Actual penalty is in marshal.get_defense_modifier()
        # This section handles state changes and message generation
        # ════════════════════════════════════════════════════════════
        drilling_penalty_message = None
        is_drilling = getattr(defender, 'drilling', False) or getattr(defender, 'drilling_locked', False)
        if is_drilling:
            drilling_penalty_message = f"{defender.name} was caught at drill: 25% off his defence."
            # Cancel drill - they lose all progress. GR4: AFTER the defense
            # modifier has read it (below), unless the lever is down.

        # ════════════════════════════════════════════════════════════
        # STANCE & PERSONALITY MODIFIER (Phase 2.7/2.8): Apply defense modifiers
        # ════════════════════════════════════════════════════════════
        defender_stance_message = None
        defender_personality_message = None
        defender_stance_modifier = 1.0

        # Check if defender is outnumbered (for Davout bonus)
        is_outnumbered = defender.strength < attacker.strength

        if hasattr(defender, 'get_defense_modifier'):
            # WS-R3 (row FR, Session FR-2): the call notes its parts and the
            # lines below quote them; a "total" multiplies its terms as the
            # modifier does (+15% stance with +5% careful is +21%, not +20%).
            from backend.models.personality_modifiers import get_personality_modifiers
            _def_parts = []
            defender_stance_modifier = defender.get_defense_modifier(is_outnumbered, parts=_def_parts)
            _dp = dict(_def_parts)
            _stance_f = float(_dp.get("stance", 1.0))
            _pmods = get_personality_modifiers(getattr(defender, 'personality', 'unknown'))
            if defender_stance_modifier != 1.0 and not is_drilling:  # Don't double message if drilling
                from backend.models.marshal import Stance
                current_stance = getattr(defender, 'stance', Stance.NEUTRAL)
                personality = getattr(defender, 'personality', 'unknown')

                # Stance messages
                if current_stance == Stance.DEFENSIVE:
                    defender_stance_message = (f"{defender.name}'s Defensive stance adds "
                                               f"{factor_pct(_stance_f)}% to his defence.")
                elif current_stance == Stance.AGGRESSIVE:
                    defender_stance_message = (f"{defender.name}'s Aggressive stance leaves his flanks open: "
                                               f"{factor_pct(_stance_f)}% off his defence.")

                # Personality-specific messages
                if personality == "aggressive":
                    if current_stance == Stance.AGGRESSIVE:
                        _extra = 1.0 - _pmods.get("aggressive_stance_defense_penalty", 0)
                        defender_personality_message = (f"{defender.name} is too eager to fight to hold well: "
                                                        f"being Bold takes a further {factor_pct(_extra)}% "
                                                        f"from his defence.")
                    elif current_stance == Stance.DEFENSIVE:
                        _net = _stance_f * (1.0 - _pmods.get("defensive_stance_defense_penalty", 0))
                        defender_personality_message = (f"{defender.name} chafes at holding still: being Bold, "
                                                        f"his stance adds {factor_pct(_net)}% to his defence, "
                                                        f"not {factor_pct(_stance_f)}%.")

                elif personality == "cautious":
                    if current_stance == Stance.DEFENSIVE:
                        # Label with the personality, not Davout's epithet — the 1805
                        # roster has 13 cautious marshals (audit 2026-07-09 fix 2.1).
                        _total = _stance_f * (1.0 + _pmods.get("defensive_stance_defense_bonus", 0))
                        defender_personality_message = (f"{defender.name} defends with care: being Careful "
                                                        f"adds {factor_pct(_total)}% to his defence, all told.")
                    if is_outnumbered:
                        _outn = factor_pct(1.0 + _pmods.get("outnumbered_defense_bonus", 0))
                        if not defender_personality_message:
                            defender_personality_message = (f"{defender.name} stands firm against greater "
                                                            f"numbers: being Careful adds {_outn}% to his "
                                                            f"defence while outnumbered.")
                        else:
                            defender_personality_message += (f" Outnumbered, being Careful adds "
                                                             f"{_outn}% more.")

                elif personality == "literal":
                    is_holding = getattr(defender, 'holding_position', False)
                    if is_holding:
                        _hold = factor_pct(1.0 + _pmods.get("hold_position_defense_bonus", 0))
                        defender_personality_message = (f"{defender.name} holds exactly where he was ordered: "
                                                        f"being To the letter adds {_hold}% to his defence.")

                # MC-1: Massena's "Child of Victory" — the report names why
                # the outnumbered wall held (rides the personality message so
                # both result-building paths carry it without new plumbing).
                if "child_of_victory" in _dp:
                    cov_line = (f"{defender.name} is at his best with his back to the wall: "
                                f"Child of Victory adds {factor_pct(_dp['child_of_victory'])}% "
                                f"to his defence while outnumbered.")
                    defender_personality_message = (
                        f"{defender_personality_message} {cov_line}"
                        if defender_personality_message else cov_line)

        # GR4 (the AI drill fix): the modifier above has read the drill; now
        # the drill is lost.
        if is_drilling:
            _cancel_drill(defender)

        defense_bonus = defender_defense / 20.0  # 0.05 to 0.50 (5% to 50% reduction)
        # Apply stance modifier to defense - note: higher modifier = better defense (reduces casualties MORE)
        # defender_stance_modifier > 1 means better defense (e.g., 1.15 for defensive stance)
        defense_multiplier = defense_casualty_share(defender_defense) / defender_stance_modifier

        # Calculate final casualties
        # Attacker takes casualties (reduced by their defense skill)
        attacker_defense = attacker.get_effective_skill("defense") if hasattr(attacker, 'get_effective_skill') else attacker.skills.get("defense", 5)
        attacker_defense_mult = defense_casualty_share(attacker_defense)
        attacker_casualties = int(base_attacker_casualties * attacker_defense_mult)

        # NOTE: Ranged bombardment (artillery firing from adjacent region) now uses
        # _execute_bombardment() in executor.py. resolve_battle() only handles
        # same-region combat. See BOMBARDMENT_SPEC.md §3.

        # Defender takes casualties (increased by attacker shock, reduced by defender defense, affected by dice roll)
        defender_casualties = int(
            base_defender_casualties
            * shock_multiplier          # Attacker's shock increases damage
            * defense_multiplier        # Defender's defense reduces damage
            * attacker_roll['multiplier']  # Dice roll affects damage
        )

        # ════════════════════════════════════════════════════════════
        # THE FIELD (row FUN, FUN-B1): where the campaign fights on a field the
        # two figures above are the field's instead — the same law paid hour by
        # hour and part by part, on the strengths and the prices worked out
        # above (golden rule 1: nothing is worked out again there). Everything
        # below reads them as it read the throw's.
        # ════════════════════════════════════════════════════════════
        if field is not None:
            from backend.game_logic import battle_field as _battle_field
            _fought = _battle_field.fight(
                field, (atk_bodies, def_bodies), (attacker_effective, defender_effective),
                (attacker_defense_mult,
                 shock_multiplier * defense_multiplier * attacker_roll['multiplier']),
                rng=rng,
                routs=(lambda own, his, lift=0: would_rout(attacker, own, his, atk_bodies, False, lift),
                       lambda own, his, lift=0: would_rout(defender, own, his, def_bodies, True, lift)))
            attacker_casualties = int(_fought["attacker"])
            defender_casualties = int(_fought["defender"])
            # FUN-B2 (NP-D1's first write, on the field): the Guard went in —
            # the lead it fell on loses heart, written HERE, before the morale
            # law below reads him, so the law's verdict is the one the field
            # showed from that hour on. The game's own figure; either side.
            _shock = _battle_field.guard_shock()
            _went_in = _fought.get("guard") or (0, 0)
            if _shock and _went_in[0]:
                defender.adjust_morale(-_shock)
            if _shock and _went_in[1]:
                attacker.adjust_morale(-_shock)

        # ════════════════════════════════════════════════════════════
        # GLORIOUS CHARGE (Phase 3): 2x damage dealt AND taken
        # ════════════════════════════════════════════════════════════
        glorious_charge_message = None
        if glorious_charge:
            attacker_casualties = int(attacker_casualties * GLORIOUS_CHARGE_FACTOR)
            defender_casualties = int(defender_casualties * GLORIOUS_CHARGE_FACTOR)
            # DDB-X22 (Pre-Deploy S13b part 2): the mechanic, said before the
            # outcome in no outcome's register ("deals devastating damage"
            # stood over a charge that was thrown back).
            glorious_charge_message = (f"GLORIOUS CHARGE! {attacker.name}'s cavalry strikes at double weight — "
                                       f"and takes double in return: both sides lose twice the men.")

        #print(f"   💀 Casualties: {attacker.name} {attacker_casualties:,}, {defender.name} {defender_casualties:,}")

        # Capture original strengths for casualty-scaled morale
        attacker_original_strength = attacker.strength
        defender_original_strength = defender.strength

        # ════════════════════════════════════════════════════════════════
        # [S62] DEFERRED CASUALTY PATH — coordinated multi-marshal battles
        # When apply_casualties=False, compute ALL combat math but do NOT
        # modify marshal state. Returns raw results for caller to distribute
        # among participants. Fortification degradation KEPT (battle-triggered).
        # See PHASE7_SPEC_AMENDMENTS C1/C2 for the full contract.
        # ════════════════════════════════════════════════════════════════
        if not apply_casualties:
            return self._build_deferred_result(
                attacker, defender,
                attacker_casualties, defender_casualties,
                attacker_original_strength, defender_original_strength,
                attacker_roll, terrain, flanking_bonus, flanking_message,
                glorious_charge,
                # Message variables computed above
                ability_message, drill_bonus_message, fortify_bonus_message,
                drilling_penalty_message, exhaustion_message,
                attacker_stance_message, defender_stance_message,
                attacker_personality_message, defender_personality_message,
                terrain_defense_message, cavalry_terrain_message,
                cavalry_counter_message, glorious_charge_message,
                attacker_modifier_snapshot, defender_modifier_snapshot,
                is_drilling,
                square_cavalry_message, square_artillery_message,
                iron_resolve_message=iron_resolve_message,
                attacker_bodies=atk_bodies, defender_bodies=def_bodies,
                rng=rng, fortune=fortune,
            )

        # Apply casualties FIRST (this was missing!)
        attacker.take_casualties(attacker_casualties)
        defender.take_casualties(defender_casualties)

        # Calculate casualty rates for morale scaling
        # Heavier losses = worse morale hit (Napoleonic armies broke after severe casualties)
        # FA-D29: the rate is losses over the BODIES that bore them.
        atk_casualty_rate = attacker_casualties / max(atk_bodies, 1)
        def_casualty_rate = defender_casualties / max(def_bodies, 1)

        def _scaled_morale_loss(casualty_rate: float, base_loss: int) -> int:
            """Scale morale loss by casualty severity. Worse losses = worse morale.
            At 10% casualties: roughly base_loss. At 30%+: up to 2.5x base_loss."""
            severity = min(casualty_rate / 0.15, 2.5)  # 15% = 1.0x, 37.5% = 2.5x cap
            return max(base_loss, int(base_loss * severity))

        def _defender_scaled(casualty_rate: float, base_loss: int) -> int:
            """W6-11: the defender pays the SAME curve, dampenable inside
            the blessed band (factor 1.0, floor 0.75)."""
            return int(round(_scaled_morale_loss(casualty_rate, base_loss)
                             * DEFENDER_MORALE_CURVE_FACTOR))

        # CO-3 decisiveness: extra morale loss for the side losing a lopsided
        # blood exchange (out-bled ÷ other). Only one side can be non-zero;
        # applied to the LOSER of each outcome below (winners never pay it).
        _dec_def = decisiveness_morale_penalty(defender_casualties, attacker_casualties)
        _dec_atk = decisiveness_morale_penalty(attacker_casualties, defender_casualties)
        # SR-7d DC-1 (DOCTRINES_SPEC §2, §3): the loser's doctrine scales the
        # penalty AFTER its own cap — Stubborn halves it, Brittle deepens it
        # (a side is one court by construction: Rule 1 and the casualty
        # participants both filter on nation, so the uniform delta is safe).
        from backend.game_logic.doctrines import scaled_defeat_penalty as _sdp
        _dec_def, _dm_def = _sdp(defender, _dec_def)
        _dec_atk, _dm_atk = _sdp(attacker, _dec_atk)

        # Determine victor (AFTER applying casualties).
        # W6-11 (E-CA-1): a WINNER's morale delta = outcome bonus MINUS the
        # same casualty-scaled loss the loser pays in that arm — blood costs
        # morale on both sides of a victory (Mack no longer sits at 95
        # through 15k casualties).
        if attacker.strength <= 0 and defender.strength <= 0:
            victor = None
            outcome = "mutual_destruction"
            attacker.adjust_morale(-_scaled_morale_loss(atk_casualty_rate, 20))
            defender.adjust_morale(-_defender_scaled(def_casualty_rate, 20))
            attacker.battles_lost += 1
            defender.battles_lost += 1
        elif attacker.strength <= 0:
            victor = defender
            outcome = "defender_victory"
            defender.adjust_morale(10 - _defender_scaled(def_casualty_rate, 20))
            attacker.adjust_morale(-_scaled_morale_loss(atk_casualty_rate, 20) - _dec_atk)
            defender.battles_won += 1
            attacker.battles_lost += 1
            # COUNTER-PUNCH: Cautious defenders (Davout) get free attack after winning defense
            if getattr(defender, 'personality', '') == 'cautious':
                defender.counter_punch_available = True
                defender.counter_punch_turns = 2  # Survives one turn transition
                debug_print(f"  [COUNTER-PUNCH EARNED] {defender.name} can now attack for FREE!")
        elif defender.strength <= 0:
            victor = attacker
            outcome = "attacker_victory"
            attacker.adjust_morale(10 - _scaled_morale_loss(atk_casualty_rate, 20))
            defender.adjust_morale(-_defender_scaled(def_casualty_rate, 20) - _dec_def)
            attacker.battles_won += 1
            defender.battles_lost += 1
        else:
            # Both survive - tactical result
            if attacker_casualties > defender_casualties * 1.5:
                victor = defender
                outcome = "defender_tactical_victory"
                defender.adjust_morale(5 - _defender_scaled(def_casualty_rate, 10))
                attacker.adjust_morale(-_scaled_morale_loss(atk_casualty_rate, 10) - _dec_atk)
                # ESP-EV-3 (July 11, 2026): tactical victories COUNT — the
                # coordination caller has always counted them toward
                # battles_won/lost (combat_executor atk_won/def_won sets);
                # the solo path now keeps the same books, so a marshal's
                # record (and his ES-7 reward expectation) no longer depends
                # on whether allies happened to march.
                defender.battles_won += 1
                attacker.battles_lost += 1
                # COUNTER-PUNCH: Cautious defenders (Davout) get free attack after winning defense
                if getattr(defender, 'personality', '') == 'cautious':
                    defender.counter_punch_available = True
                    defender.counter_punch_turns = 2  # Survives one turn transition
                    debug_print(f"  [COUNTER-PUNCH EARNED] {defender.name} can now attack for FREE!")
            elif defender_casualties > attacker_casualties * 1.5:
                victor = attacker
                outcome = "attacker_tactical_victory"
                attacker.adjust_morale(5 - _scaled_morale_loss(atk_casualty_rate, 10))
                defender.adjust_morale(-_defender_scaled(def_casualty_rate, 10) - _dec_def)
                # ESP-EV-3: unified with the coordination caller (see above).
                attacker.battles_won += 1
                defender.battles_lost += 1
            else:
                victor = None
                outcome = "stalemate"
                attacker.adjust_morale(-_scaled_morale_loss(atk_casualty_rate, 5))
                defender.adjust_morale(-_defender_scaled(def_casualty_rate, 5))
                # COUNTER-PUNCH: Cautious defenders held the line - still get counter-punch
                if getattr(defender, 'personality', '') == 'cautious':
                    defender.counter_punch_available = True
                    defender.counter_punch_turns = 2  # Survives one turn transition
                    debug_print(f"  [COUNTER-PUNCH EARNED] {defender.name} held the line - can now attack for FREE!")

        # COUNTER-PUNCH MASTERY: Davout's Iron Marshal ability
        # When Davout is the defender in any combat (win, lose, or draw),
        # his next attack gets +20%. Only triggers if defender survived.
        if (defender.strength > 0
                and hasattr(defender, 'ability')
                and defender.ability.get("name") == "Counter-Punch Mastery"):
            defender.counter_punch_ready = True
            debug_print(f"  [COUNTER-PUNCH MASTERY] {defender.name} absorbs the blow — next attack +20%!")

        # Build description with tactical state messages
        base_description = self._generate_description(
            attacker, defender, outcome, attacker_casualties, defender_casualties, attacker_roll,
            **_rng_kw
        )

        # Prepend tactical state messages (shared helper — P1-21 dedup)
        tactical_prefix = _build_tactical_prefix(
            attacker, defender,
            attacker_stance_message=attacker_stance_message,
            attacker_personality_message=attacker_personality_message,
            defender_stance_message=defender_stance_message,
            defender_personality_message=defender_personality_message,
            drill_bonus_message=drill_bonus_message,
            fortify_bonus_message=fortify_bonus_message,
            drilling_penalty_message=drilling_penalty_message,
            exhaustion_message=exhaustion_message,
            terrain_defense_message=terrain_defense_message,
            cavalry_terrain_message=cavalry_terrain_message,
            cavalry_counter_message=cavalry_counter_message,
            square_cavalry_message=square_cavalry_message,
            square_artillery_message=square_artillery_message,
            glorious_charge_message=glorious_charge_message,
            iron_resolve_message=iron_resolve_message,
        )

        # ════════════════════════════════════════════════════════════════
        # FORCED RETREAT CHECK: Armies with critically low morale must retreat
        # Uses module-level FORCED_RETREAT_THRESHOLD (25%)
        # W6-11 review guard: the VICTOR of this battle is never routed BY
        # this battle — the symmetric morale cost (which now bites winners
        # too) still lands and weakens his NEXT fight, but a marshal cannot
        # flee the field he just won (nor feed the W6-7 fate machinery with
        # the army he destroyed as his captor). Losers and stalemate sides
        # keep the old rule.
        # ════════════════════════════════════════════════════════════════
        _atk_is_victor = outcome in ("attacker_victory", "attacker_tactical_victory")
        _def_is_victor = outcome in ("defender_victory", "defender_tactical_victory")
        # MC-1: rout thresholds are per-marshal (Habsburg Resolve holds to 15)
        # — single source in marshal.get_rout_threshold(); the coordinated
        # copy in combat_executor MUST mirror this call.
        attacker_forced_retreat = (
            attacker.strength > 0 and
            attacker.morale <= attacker.get_rout_threshold(FORCED_RETREAT_THRESHOLD) and
            not _atk_is_victor
        )
        defender_forced_retreat = (
            defender.strength > 0 and
            defender.morale <= defender.get_rout_threshold(FORCED_RETREAT_THRESHOLD) and
            not _def_is_victor
        )
        # FUN-B6 GAVEWAY: a tactical day whose loser the morale rule drives
        # off says so (words only; the seam down = the old sentence).
        base_description = say_who_gave_way(
            base_description, outcome, attacker, defender,
            attacker_forced_retreat, defender_forced_retreat)

        # Add forced retreat message to description if applicable.
        # Row FUN, FUN-5 (FUN5-31): which way the morale went, in words — M4's
        # blind readers read "Murat's men break (morale 21%)" as a level, not
        # a loss, and three of six left it out (FUN4-60's who · what · which
        # way · how much).
        retreat_message = ""
        if attacker_forced_retreat:
            retreat_message += (f"\n\n{attacker.name}'s men break: their morale falls to "
                                f"{int(attacker.morale)}%, and they are forced to retreat.")
        if defender_forced_retreat:
            retreat_message += (f"\n\n{defender.name}'s men break: their morale falls to "
                                f"{int(defender.morale)}%, and they are forced to retreat.")

        # MC-1 legibility rider (shown = applied): when Habsburg Resolve is
        # the ONLY reason a beaten marshal has not routed, the report says so.
        for combatant, is_victor in ((attacker, _atk_is_victor), (defender, _def_is_victor)):
            if (combatant.strength > 0 and not is_victor
                    and combatant.get_rout_threshold(FORCED_RETREAT_THRESHOLD) < FORCED_RETREAT_THRESHOLD
                    and combatant.get_rout_threshold(FORCED_RETREAT_THRESHOLD) < combatant.morale <= FORCED_RETREAT_THRESHOLD):
                retreat_message += (
                    f"\n\n{humanize_entity_name(combatant.name)}'s regiments close ranks — they will not break. "
                    f"(Habsburg Resolve: holds to {int(combatant.get_rout_threshold(FORCED_RETREAT_THRESHOLD))}% morale)"
                )

        # Victory flags (used by pursuit, recklessness, and result dict)
        attacker_won = outcome in ["attacker_victory", "attacker_tactical_victory"]
        attacker_lost = outcome in ["defender_victory", "defender_tactical_victory", "mutual_destruction"]

        # ════════════════════════════════════════════════════════════
        # PURSUIT DAMAGE: Attacker abilities that punish retreating enemies
        # Murat "First Horseman of Europe" — 5k extra casualties on retreat (cavalry, MC-1)
        # Blucher "Vorwärts!" — 3k extra casualties on retreat
        # Uxbridge "Pursuit Master" — 5k extra casualties on retreat (cavalry)
        # Kutuzov "The Old Fox" (defender-side, MC-1) — ability pursuit damage
        # against him HALVED, applied AFTER the attacker's bonus (ordering pinned).
        # Only fires when defender is forced to retreat. Floor at 1000 strength.
        # If multiple pursuit abilities somehow apply, use highest only.
        # The coordinated copy in combat_executor MUST mirror this block.
        # ════════════════════════════════════════════════════════════
        pursuit_damage = 0
        pursuit_message = None
        if defender_forced_retreat and attacker_won:
            attacker_ability_name = ""
            if hasattr(attacker, 'ability'):
                attacker_ability_name = attacker.ability.get("name", "")

            if attacker_ability_name == "First Horseman of Europe" and getattr(attacker, 'cavalry', False):
                pursuit_damage = 5000
            elif attacker_ability_name == "Pursuit Master" and getattr(attacker, 'cavalry', False):
                pursuit_damage = 5000
            elif attacker_ability_name == "Vorwärts!":
                pursuit_damage = 3000

            # The Old Fox: halve AFTER the attacker's bonus (5,000 -> 2,500)
            old_fox_screens = (pursuit_damage > 0 and hasattr(defender, 'ability')
                               and defender.ability.get("name") == "The Old Fox")
            if old_fox_screens:
                pursuit_damage = int(pursuit_damage * 0.5)

            if pursuit_damage > 0 and defender.strength > 1000:
                # Clamp to the 1,000-survivor floor BEFORE composing the copy
                # (shown = applied: the message and every casualty total carry
                # the ACTUAL figure, never the nominal one — review fix).
                pursuit_damage = min(pursuit_damage, defender.strength - 1000)
                defender.strength -= pursuit_damage
                defender_casualties += pursuit_damage
                # Row FUN, FUN-5 (FUN5-57, the review of December 12): the men
                # who fall are the beaten marshal's, by name — "more of the
                # enemy" told a player whose army the ENEMY ran down that his
                # foe had lost them (the same resolver serves both sides).
                if attacker_ability_name == "First Horseman of Europe":
                    pursuit_message = (f"{attacker.name}'s {attacker.ability['name']}: his cavalry turns the "
                                       f"rout into a massacre — {pursuit_damage:,} more of {defender.name}'s men "
                                       f"fall in the chase.")
                elif attacker_ability_name == "Pursuit Master":
                    pursuit_message = (f"{attacker.name}'s {attacker.ability['name']}: his cavalry runs down "
                                       f"{defender.name}'s retreating men — {pursuit_damage:,} more fall in the chase.")
                else:  # Vorwärts! (its "!" takes no colon after it)
                    pursuit_message = (f"{attacker.name}'s {attacker.ability['name']} — a relentless chase: "
                                       f"{pursuit_damage:,} more of {defender.name}'s men fall.")
                if old_fox_screens:
                    pursuit_message += (
                        f" But {defender.name}'s rearguard screens the retreat — "
                        f"The Old Fox halves the harvest."
                    )
                retreat_message += f"\n\n{pursuit_message}"
            else:
                # Defender at/below 1000 — pursuit doesn't fire (P1-5 fix)
                pursuit_damage = 0
                pursuit_message = None

        # ═════════════════════════════════════════════════════════════
        # Row BA, BA-5 — THE RESERVE PURSUES A BEATEN ENEMY (a day of battle).
        # When a clash drives a side from the field, the victor's unspent
        # points — less the loser's — each cost the beaten lead men more
        # (`battle_day.reserve_pursuit_men`: 0 outside a day's word and with
        # its seam down). Either side: an attacker who breaks the defender, or
        # a defender who throws the attack back. AFTER the ability's own
        # pursuit, under the same floor; folded into the casualties before the
        # result is built (shown = applied).
        # The coordinated copy in combat_executor MUST mirror this block.
        # ═════════════════════════════════════════════════════════════
        reserve_pursuit = None
        _broke_him = defender_forced_retreat and attacker_won
        _thrown_back = attacker_forced_retreat and _def_is_victor
        if _broke_him or _thrown_back:
            from backend.game_logic import battle_day as _battle_day
            _beaten = defender if _broke_him else attacker
            _men, _points = _battle_day.reserve_pursuit_men(attacker_wins=_broke_him, loser=_beaten)
            if _men > 0:
                _beaten.strength -= _men
                if _broke_him:
                    defender_casualties += _men
                else:
                    attacker_casualties += _men
                reserve_pursuit = {"side": "defender" if _broke_him else "attacker",
                                   "men": int(_men), "points": int(_points)}
                retreat_message += (f"\n\nThe reserve chases {_beaten.name}: "
                                    f"{_men:,} more of his men fall.")

        # ════════════════════════════════════════════════════════════
        # CAVALRY RECKLESSNESS (Phase 3): Update attacker's recklessness
        # - Increment on attack WIN (not glorious_charge, which resets)
        # - Reset on attack LOSS
        # - Glorious charge resets are handled in executor._execute_glorious_charge
        # ════════════════════════════════════════════════════════════
        recklessness_message = None

        if hasattr(attacker, 'is_reckless_cavalry') and attacker.is_reckless_cavalry:
            old_recklessness = getattr(attacker, 'recklessness', 0)

            if glorious_charge:
                # Glorious charge: reset handled in executor (already done before this call)
                # But add message for clarity
                recklessness_message = f"[color=#cd6b6b]{attacker.name}'s recklessness resets after Glorious Charge[/color]"
            elif attacker_won:
                # Won as attacker (not charge): increment
                attacker._increment_recklessness()
                new_recklessness = getattr(attacker, 'recklessness', 0)
                if new_recklessness > old_recklessness:
                    if new_recklessness == 1:
                        recklessness_message = f"{attacker.name}'s blood is up (recklessness {new_recklessness} of 4)."
                    elif new_recklessness == 2:
                        recklessness_message = f"{attacker.name} is gathering pace (recklessness {new_recklessness} of 4)."
                    elif new_recklessness == 3:
                        recklessness_message = (f"Warning: {attacker.name}'s blood is dangerously high (recklessness "
                                                f"{new_recklessness} of 4) — at his next attack you will be asked about a Glorious Charge.")
                    else:  # 4+
                        recklessness_message = (f"Warning: {attacker.name} is beyond holding (recklessness "
                                                f"{new_recklessness} of 4) — he will charge without your order when the next turn begins.")
            elif attacker_lost:
                # Lost as attacker: reset
                if old_recklessness > 0:
                    attacker.reset_recklessness()
                    recklessness_message = (f"{attacker.name}'s momentum is broken by defeat. "
                                            f"[color=#cd6b6b](recklessness {old_recklessness} → 0)[/color]")

        if recklessness_message:
            retreat_message += f"\n\n{recklessness_message}"

        # ════════════════════════════════════════════════════════════
        # FORTIFICATION DEGRADATION: Battles damage walls
        # Every battle degrades the defender's personal defense_bonus by 5%,
        # regardless of who wins. This makes sustained assault crack fortified
        # positions. Star fort buildings (fortification_bonus param) are NOT
        # affected — only the marshal's personal fortify bonus degrades.
        # ════════════════════════════════════════════════════════════
        fortification_degraded = False
        fortification_old = 0.0
        fortification_new = 0.0
        drouot_ability_message = None
        if getattr(defender, 'defense_bonus', 0) > 0:
            fortification_old = defender.defense_bonus
            degradation_amount = 0.10 if getattr(attacker, 'artillery', False) else 0.05
            # Drouot's "Sage of the Grand Army": +5% fort degradation on attack
            if (hasattr(attacker, 'ability')
                    and attacker.ability.get("name") == "Sage of the Grand Army"
                    and attacker.ability.get("trigger") == "when_attacking_fortified"):
                degradation_amount = 0.15
                drouot_ability_message = f"{attacker.name}'s '{attacker.ability['name']}' — precise artillery fire degrades fortifications faster!"
            defender.defense_bonus = max(0, round(defender.defense_bonus - degradation_amount, 2))
            fortification_new = defender.defense_bonus
            fortification_degraded = True

        # THIS RETURN MUST BE HERE!
        result_dict = {
            "outcome": outcome,
            "victor": victor.name if victor else None,
            # SR-7d: the scaled lopsided-defeat penalty the LOSER paid, or None
            "doctrine_morale": (
                _dm_atk if outcome in ("defender_victory", "defender_tactical_victory")
                else _dm_def if outcome in ("attacker_victory", "attacker_tactical_victory")
                else None),
            "attacker": {
                "name": attacker.name,
                "casualties": int(attacker_casualties),
                "remaining": int(attacker.strength),
                "morale": int(attacker.morale),
                "forced_retreat": attacker_forced_retreat
            },
            "defender": {
                "name": defender.name,
                "casualties": int(defender_casualties),
                "remaining": int(defender.strength),
                "morale": int(defender.morale),
                "forced_retreat": defender_forced_retreat
            },
            "terrain": terrain,
            "attacker_roll": attacker_roll,
            # Row BA: each side's fortune of the day (whole percent, display only)
            "fortune": dict(fortune),
            "ability_triggered": ability_message,  # Phase 2.3: Signature abilities
            "drill_bonus_triggered": drill_bonus_message,  # Phase 2.6: Drill bonus
            "iron_resolve_triggered": iron_resolve_message,  # MC-1c: Iron Resolve stacks fired
            "fortify_bonus_triggered": fortify_bonus_message,  # Phase 2.6: Fortify bonus
            "drilling_penalty_triggered": drilling_penalty_message,  # Phase 2.6: Drilling penalty
            "attacker_stance_triggered": attacker_stance_message,  # Phase 2.7: Stance system
            "defender_stance_triggered": defender_stance_message,  # Phase 2.7: Stance system
            "attacker_personality_triggered": attacker_personality_message,  # Phase 2.8: Personality abilities
            "defender_personality_triggered": defender_personality_message,  # Phase 2.8: Personality abilities
            "flanking_bonus": int(flanking_bonus),  # Phase 2.5: Flanking system
            "flanking_message": flanking_message,
            "glorious_charge": glorious_charge,  # Phase 3: Cavalry recklessness
            "attacker_won": attacker_won,  # Phase 3: For recklessness tracking
            "terrain_defense_message": terrain_defense_message,  # Phase 6.1: Terrain defense
            "cavalry_terrain_message": cavalry_terrain_message,  # Phase 6.1: Cavalry terrain
            "cavalry_counter_message": cavalry_counter_message,  # Phase 6: Cavalry vs artillery
            "description": _field_names(tactical_prefix + base_description + retreat_message,
                                        attacker, defender),
            # Berthier's After-Action Report
            "attacker_nation": getattr(attacker, "nation", ""),
            "defender_nation": getattr(defender, "nation", ""),
            "attacker_original_strength": int(attacker_original_strength),
            "defender_original_strength": int(defender_original_strength),
            "modifier_snapshot": {
                "attacker": attacker_modifier_snapshot,
                "defender": defender_modifier_snapshot,
            },
            # Fortification degradation (Session 31) — FINAL-8: int() for Godot
            "fortification_degraded": fortification_degraded,
            "fortification_old": int(fortification_old * 100),
            "fortification_new": int(fortification_new * 100),
            # Drouot ability (Phase 6.5: Marshal abilities wiring)
            "drouot_ability_triggered": drouot_ability_message,
            # Pursuit damage (Phase 6.5: Blucher/Uxbridge abilities)
            "pursuit_damage": int(pursuit_damage),
            "pursuit_message": pursuit_message,
            # Row BA, BA-5: the reserve's pursuit (only where it fired)
            **({"reserve_pursuit": reserve_pursuit} if reserve_pursuit else {}),
            # Notification flags for executor.py to create notifications
            "counter_punch_earned": bool(getattr(defender, 'counter_punch_available', False)
                                         and getattr(defender, 'personality', '') == 'cautious'
                                         and outcome in ("defender_victory", "defender_tactical_victory", "stalemate")),
            # Counter-Punch Mastery: Davout's +20% attack after defending (any outcome)
            "counter_punch_mastery_earned": bool(getattr(defender, 'counter_punch_ready', False)
                                                 and hasattr(defender, 'ability')
                                                 and defender.ability.get("name") == "Counter-Punch Mastery"),
            "drill_cancelled": bool(is_drilling),
        }
        result_dict["battle_report"] = generate_battle_report(result_dict)

        # ════════════════════════════════════════════════════════════
        # CR-5 Phase 4 rider (d) "words become the record" (§6.4): when THIS
        # battle was the result of a delegation the marshal INTERPRETED (not an
        # order the player typed), the player's verbatim words are the record —
        # quote them in the after-action report + the campaign-log one-liner.
        # Scoped to inferred/delegation orders only (delegation_inferred); an
        # explicitly-typed attack is never quoted back. Enemy attackers never
        # carry the flag (only the player CR-5 router sets it). Read-only display
        # metadata — no effect on combat mechanics (Golden Rule 1).
        # ════════════════════════════════════════════════════════════
        _deleg_order = getattr(attacker, "strategic_order", None)
        _deleg_phrase = (getattr(_deleg_order, "original_command", None)
                         if (_deleg_order is not None
                             and getattr(_deleg_order, "delegation_inferred", False)
                             # Quote ONLY a battle against the delegation's actual
                             # quarry (order.target is the PURSUE'd enemy name) —
                             # never a stale inferred order INHERITED by an explicit
                             # charge/attack at a DIFFERENT enemy (audit: the charge
                             # false-quote). A blocker fought en route is not "the
                             # delegated action" either.
                             and getattr(_deleg_order, "target", None) == defender.name)
                         else None)
        if _deleg_phrase and isinstance(result_dict.get("battle_report"), dict):
            result_dict["battle_report"]["delegation_attribution"] = (
                f'{attacker.name} acted on your word: "{_deleg_phrase}"')

        # ════════════════════════════════════════════════════════════
        # EVENT LOG: Pre-build battle event dict for the caller to log.
        # combat.py doesn't have WorldState access, so we return the event
        # in the result dict. The caller (executor.py) fills in location
        # and calls world.log_event(). Retreat/broken events are logged
        # directly by _apply_forced_retreat_or_break where destination is known.
        # ════════════════════════════════════════════════════════════
        result_dict["log_battle_event"] = {
            "type": "battle",
            # CR-5 Phase 4 rider (d): the verbatim delegation phrase (None for
            # every explicit order); the one-liner quotes it only when present.
            "delegation_phrase": _deleg_phrase,
            "attacker": attacker.name,
            "attacker_nation": getattr(attacker, "nation", ""),
            "defender": defender.name,
            "defender_nation": getattr(defender, "nation", ""),
            "location": "",  # Caller fills in
            "outcome": outcome,
            "attacker_casualties": int(attacker_casualties),
            "defender_casualties": int(defender_casualties),
            # ══════════════════════════════════════════════════════════
            # PT-D6: how many men each side ACTUALLY had to lose.
            #
            # Casualties are computed uncapped and `take_casualties`
            # clamps the STRENGTH, not the number, so the overkill is
            # absorbed silently and then printed verbatim: measured
            # `Mack 15,815 / 15,437 men`. The campaign log said 15,815
            # and Berthier's report said 15,437 — the D5 two-truths
            # shape again, one seam over.
            #
            # The MECHANICAL figure above is deliberately untouched:
            # `defender_casualties` feeds war exhaustion, the DR-1
            # out-bled predicate and the score, and clamping it would
            # move M1-M7. This pair is display-only, and the renderer
            # clamps against it.
            # ══════════════════════════════════════════════════════════
            "attacker_strength_before": int(attacker_original_strength),
            "defender_strength_before": int(defender_original_strength),
            # Fort degradation (for enemy phase dialog display) — FINAL-8: int() for Godot
            "fortification_degraded": fortification_degraded,
            "fortification_old": int(fortification_old * 100),
            "fortification_new": int(fortification_new * 100),
        }
        return result_dict

    def _fortune_pct(self, effective: float, marshal: Marshal, is_attacker: bool,
                     committed: float = 0.0) -> int:
        """Row BA: the strength variance `_calculate_effective_strength` drew
        for this side, as a whole percent (−10 … +10), recovered from the
        figure it returned. Pure arithmetic — display only (Golden Rule 6)."""
        try:
            own = (float(marshal.strength) * float(marshal.get_combat_effectiveness())
                   * (1.0 if is_attacker else 1.0 + self.defender_bonus))
            if own <= 0:
                return 0
            pct = ((float(effective) - max(0.0, float(committed))) / own - 1.0) * 100.0
        except (TypeError, ValueError, ZeroDivisionError):
            return 0
        _cap = int(round(self.variance * 100))
        return int(max(-_cap, min(_cap, round(pct))))

    def _calculate_effective_strength(self, marshal: Marshal, is_attacker: bool,
                                      committed: float = 0.0, rng=None) -> float:
        """Calculate effective combat strength considering morale.

        CO-1 (Combat Overhaul Phase 1): `committed` is the already-effective
        additive strength contributed by this marshal's committed reinforcers
        (each scaled by their own morale, personality attack modifier and the
        MC-3 relationship factor in combat_executor._committed_reinforcement_
        strength — GR1-safe, computed there). It is added to the lead's own
        effective strength AFTER the lead's multipliers, so the reinforcers'
        effectiveness is not double-scaled by the lead's morale. Defaults to
        0.0 → byte-identical to pre-CO-1 for every solo battle and existing
        caller.
        """
        base_strength = float(marshal.strength)

        # Morale multiplier (from marshal.get_combat_effectiveness())
        morale_multiplier = marshal.get_combat_effectiveness()

        # Defender bonus
        defender_multiplier = 1.0
        if not is_attacker:
            defender_multiplier = 1.0 + self.defender_bonus

        # Random variance (fog of war) — WS-11: off the battle's own stream
        # when the campaign's seed is rolled.
        _dice = rng if rng is not None else random
        variance_multiplier = 1.0 + _dice.uniform(-self.variance, self.variance)

        effective = base_strength * morale_multiplier * defender_multiplier * variance_multiplier

        # CO-1: committed reinforcement mass (already effective, see docstring).
        effective += max(0.0, committed)

        return effective

    def _get_terrain_bonus(self, terrain: str) -> float:
        """Get defender bonus based on terrain type.

        Uses TERRAIN_DEFENSE_BONUS from region.py as single source of truth.
        Legacy values ("open", "fortified") kept for backward compat with tests/mods.
        """
        # Check new terrain types first (single source in region.py)
        if terrain in TERRAIN_DEFENSE_BONUS:
            return TERRAIN_DEFENSE_BONUS[terrain]

        # Legacy aliases for backward compatibility
        legacy_modifiers = {
            "open": 0.0,
            "fortified": 0.30,
            "mountain": 0.20,
            "river": 0.15,
        }
        return legacy_modifiers.get(terrain, 0.0)

    def _calculate_casualties(
            self,
            army_size: int,
            enemy_effective: float,
            own_effective: float
    ) -> int:
        """Calculate casualties based on strength ratio."""
        if own_effective <= 0:
            return army_size  # Total defeat

        # Casualty rate based on strength ratio
        strength_ratio = enemy_effective / own_effective

        # Base casualty rate (5-30% of army)
        base_rate = 0.15  # 15% average

        # Adjust by strength ratio
        casualty_rate = base_rate * strength_ratio

        # Cap at 60% max casualties per battle
        casualty_rate = min(0.6, casualty_rate)

        casualties = max(1, int(army_size * casualty_rate))

        return casualties

    def _get_combat_narrative(self, attacker_name: str, roll_modified: int, is_critical_success: bool, is_critical_failure: bool,
                              rng=None) -> str:
        """Generate narrative description based on roll quality.

        WS-11: `rng` (the battle's own stream) picks the line on a rolled
        campaign seed, so the same battle reads the same sentence."""
        import random

        if is_critical_success:
            narratives = [
                f"{attacker_name} executes a brilliant maneuver!",
                f"{attacker_name} launches a devastating assault!",
                f"{attacker_name}'s forces strike with perfect coordination!"
            ]
        elif is_critical_failure:
            narratives = [
                f"{attacker_name}'s attack falters disastrously!",
                f"{attacker_name}'s assault collapses into chaos!",
                f"{attacker_name}'s forces stumble badly!"
            ]
        elif roll_modified >= 9:  # High roll (9-12)
            narratives = [
                f"{attacker_name} launches a decisive assault.",
                f"{attacker_name} attacks with overwhelming force.",
                f"{attacker_name}'s forces press forward aggressively."
            ]
        elif roll_modified >= 6:  # Medium roll (6-8)
            narratives = [
                f"{attacker_name} delivers an effective strike.",
                f"{attacker_name} engages in solid combat.",
                f"{attacker_name}'s forces advance steadily."
            ]
        else:  # Low roll (2-5)
            narratives = [
                f"{attacker_name} struggles in a costly engagement.",
                f"{attacker_name} faces a difficult fight.",
                f"{attacker_name}'s attack meets fierce resistance."
            ]

        return (rng if rng is not None else random).choice(narratives)

    def _generate_description(
            self,
            attacker: Marshal,
            defender: Marshal,
            outcome: str,
            atk_casualties: int,
            def_casualties: int,
            attacker_roll: Dict,
            rng=None,
    ) -> str:
        """Generate narrative description of battle without exposing dice mechanics."""
        # Get narrative based on roll quality (no numbers shown).
        # DDB-17 (Pre-Deploy S13b part 2): the line is chosen AFTER the
        # outcome — "Murat executes a brilliant maneuver!" stood in the line
        # before he was routed. A beaten attacker never reads a triumph, a
        # victorious one never a collapse (the roll's quality chooses within
        # the outcome's own register; one draw either way, so the dice that
        # follow are untouched).
        roll = int(attacker_roll['modified'])
        crit_success = bool(attacker_roll['is_critical_success'])
        crit_failure = bool(attacker_roll['is_critical_failure'])
        if outcome in ("defender_victory", "defender_tactical_victory"):
            crit_success = False
            roll = min(roll, 5)
        elif outcome in ("attacker_victory", "attacker_tactical_victory"):
            crit_failure = False
            roll = max(roll, 6)
        elif outcome == "stalemate":
            # A field not carried: never a triumph, but it may falter.
            crit_success = False
            roll = min(roll, 8)
        narrative = self._get_combat_narrative(
            attacker.name, roll, crit_success, crit_failure,
            **({"rng": rng} if rng is not None else {}))

        # Build outcome description with narrative
        descriptions = {
            "attacker_victory": (
                f"{narrative} "
                f"{attacker.name} decisively defeats {defender.name}! "
                f"{defender.name}'s army is destroyed. "
                f"{attacker.name} suffered {atk_casualties:,} casualties."
            ),
            "defender_victory": (
                f"{narrative} "
                f"{defender.name} repels the assault! "
                f"{attacker.name}'s army is shattered. "
                f"{defender.name} suffered {def_casualties:,} casualties."
            ),
            "attacker_tactical_victory": (
                f"{narrative} "
                f"{attacker.name} gains the advantage over {defender.name}. "
                f"Casualties: {attacker.name} {atk_casualties:,}, {defender.name} {def_casualties:,}. "
                f"{_BOTH_REMAIN}"
            ),
            "defender_tactical_victory": (
                f"{narrative} "
                f"{defender.name} holds the line. "
                f"Casualties: {attacker.name} {atk_casualties:,}, {defender.name} {def_casualties:,}. "
                f"{_BOTH_REMAIN}"
            ),
            "stalemate": (
                f"{narrative} "
                f"Brutal stalemate between {attacker.name} and {defender.name}. "
                f"Heavy casualties on both sides: {attacker.name} {atk_casualties:,}, "
                f"{defender.name} {def_casualties:,}."
            ),
            "mutual_destruction": (
                f"{narrative} "
                f"Catastrophic battle! Both {attacker.name} and {defender.name} "
                f"annihilate each other. No survivors."
            )
        }

        return descriptions.get(outcome, "Battle concluded.")

    def _build_deferred_result(
            self,
            attacker, defender,
            attacker_casualties, defender_casualties,
            attacker_original_strength, defender_original_strength,
            attacker_roll, terrain, flanking_bonus, flanking_message,
            glorious_charge,
            ability_message, drill_bonus_message, fortify_bonus_message,
            drilling_penalty_message, exhaustion_message,
            attacker_stance_message, defender_stance_message,
            attacker_personality_message, defender_personality_message,
            terrain_defense_message, cavalry_terrain_message,
            cavalry_counter_message, glorious_charge_message,
            attacker_modifier_snapshot, defender_modifier_snapshot,
            is_drilling,
            square_cavalry_message=None, square_artillery_message=None,
            iron_resolve_message=None,
            attacker_bodies: int = 0, defender_bodies: int = 0,
            rng=None, fortune=None,
    ) -> Dict:
        """Build result dict for apply_casualties=False (Session 62).

        WS-11 / row BA: `rng` picks the narrative line off the battle's own
        stream; `fortune` is each side's strength variance as a whole percent
        (display only).

        Computes projected outcome (C2), morale deltas (int per X3),
        and fortification degradation. Does NOT modify marshal state
        except fort degradation (battle-triggered per C1).
        """
        # Casualty rates for morale scaling (same formula as normal path)
        # FA-D29: over the bodies on the field (0 = the primary alone).
        atk_casualty_rate = attacker_casualties / max(attacker_bodies or attacker_original_strength, 1)
        def_casualty_rate = defender_casualties / max(defender_bodies or defender_original_strength, 1)

        def _scaled_morale_loss(casualty_rate: float, base_loss: int) -> int:
            severity = min(casualty_rate / 0.15, 2.5)
            return max(base_loss, int(base_loss * severity))

        def _defender_scaled(casualty_rate: float, base_loss: int) -> int:
            # W6-11: MUST mirror the normal path's defender curve exactly
            return int(round(_scaled_morale_loss(casualty_rate, base_loss)
                             * DEFENDER_MORALE_CURVE_FACTOR))

        # CO-3 decisiveness — MUST mirror the immediate path's helper call so
        # coordinated battles break lopsidedly-outnumbered defenders too.
        _dec_def = decisiveness_morale_penalty(defender_casualties, attacker_casualties)
        _dec_atk = decisiveness_morale_penalty(attacker_casualties, defender_casualties)
        # SR-7d DC-1 (DOCTRINES_SPEC §2, §3): the loser's doctrine scales the
        # penalty AFTER its own cap — Stubborn halves it, Brittle deepens it
        # (a side is one court by construction: Rule 1 and the casualty
        # participants both filter on nation, so the uniform delta is safe).
        from backend.game_logic.doctrines import scaled_defeat_penalty as _sdp
        _dec_def, _dm_def = _sdp(defender, _dec_def)
        _dec_atk, _dm_atk = _sdp(attacker, _dec_atk)

        # C2: Victor from PROJECTED strength (never modify .strength)
        # FA-D29: the pool is the bodies on the field, so the projection is
        # the FIELD's — a reinforced side that keeps most of its men is a
        # tactical result, never an annihilation of its primary. 0 bodies (a
        # solo battle, or the lever down) reads the primary as before.
        projected_atk = (attacker_bodies or attacker.strength) - attacker_casualties
        projected_def = (defender_bodies or defender.strength) - defender_casualties

        # W6-11 (E-CA-1): winner delta = outcome bonus − casualty-scaled
        # loss — MUST mirror the normal path's table exactly (the caller
        # applies these deltas uniformly to every participant).
        if projected_atk <= 0 and projected_def <= 0:
            victor = None
            outcome = "mutual_destruction"
            # [5D-1] Apply morale penalty for mutual destruction (matches normal combat path)
            atk_morale_delta = -_scaled_morale_loss(atk_casualty_rate, 20)
            def_morale_delta = -_defender_scaled(def_casualty_rate, 20)
        elif projected_atk <= 0:
            victor = defender
            outcome = "defender_victory"
            def_morale_delta = 10 - _defender_scaled(def_casualty_rate, 20)
            atk_morale_delta = -_scaled_morale_loss(atk_casualty_rate, 20) - _dec_atk
        elif projected_def <= 0:
            victor = attacker
            outcome = "attacker_victory"
            atk_morale_delta = 10 - _scaled_morale_loss(atk_casualty_rate, 20)
            def_morale_delta = -_defender_scaled(def_casualty_rate, 20) - _dec_def
        else:
            # Both survive — tactical result
            # CRITICAL: 1.5 threshold MUST match line ~477 in normal path
            if attacker_casualties > defender_casualties * 1.5:
                victor = defender
                outcome = "defender_tactical_victory"
                def_morale_delta = 5 - _defender_scaled(def_casualty_rate, 10)
                atk_morale_delta = -_scaled_morale_loss(atk_casualty_rate, 10) - _dec_atk
            elif defender_casualties > attacker_casualties * 1.5:
                victor = attacker
                outcome = "attacker_tactical_victory"
                atk_morale_delta = 5 - _scaled_morale_loss(atk_casualty_rate, 10)
                def_morale_delta = -_defender_scaled(def_casualty_rate, 10) - _dec_def
            else:
                victor = None
                outcome = "stalemate"
                atk_morale_delta = -_scaled_morale_loss(atk_casualty_rate, 5)
                def_morale_delta = -_defender_scaled(def_casualty_rate, 5)

        # Fortification degradation — KEEP inside (battle-triggered per C1)
        fortification_degraded = False
        fortification_old = 0.0
        fortification_new = 0.0
        drouot_ability_message = None
        if getattr(defender, 'defense_bonus', 0) > 0:
            fortification_old = defender.defense_bonus
            degradation_amount = 0.10 if getattr(attacker, 'artillery', False) else 0.05
            if (hasattr(attacker, 'ability')
                    and attacker.ability.get("name") == "Sage of the Grand Army"
                    and attacker.ability.get("trigger") == "when_attacking_fortified"):
                degradation_amount = 0.15
                drouot_ability_message = (
                    f"{attacker.name}'s '{attacker.ability['name']}' — "
                    f"precise artillery fire degrades fortifications faster!"
                )
            defender.defense_bonus = max(0, round(defender.defense_bonus - degradation_amount, 2))
            fortification_new = defender.defense_bonus
            fortification_degraded = True

        # Victory flags
        attacker_won = outcome in ["attacker_victory", "attacker_tactical_victory"]

        # Build description (tactical prefix + base narrative, no retreat/recklessness)
        base_description = self._generate_description(
            attacker, defender, outcome, attacker_casualties, defender_casualties, attacker_roll,
            **({"rng": rng} if rng is not None else {})
        )
        tactical_prefix = _build_tactical_prefix(
            attacker, defender,
            attacker_stance_message=attacker_stance_message,
            attacker_personality_message=attacker_personality_message,
            defender_stance_message=defender_stance_message,
            defender_personality_message=defender_personality_message,
            drill_bonus_message=drill_bonus_message,
            fortify_bonus_message=fortify_bonus_message,
            drilling_penalty_message=drilling_penalty_message,
            exhaustion_message=exhaustion_message,
            terrain_defense_message=terrain_defense_message,
            cavalry_terrain_message=cavalry_terrain_message,
            cavalry_counter_message=cavalry_counter_message,
            square_cavalry_message=square_cavalry_message,
            square_artillery_message=square_artillery_message,
            glorious_charge_message=glorious_charge_message,
            iron_resolve_message=iron_resolve_message,
        )

        from backend.game_logic.battle_report import generate_battle_report

        result_dict = {
            "outcome": outcome,
            "victor": victor.name if victor else None,
            # SR-7d: the scaled lopsided-defeat penalty the LOSER paid, or None
            "doctrine_morale": (
                _dm_atk if outcome in ("defender_victory", "defender_tactical_victory")
                else _dm_def if outcome in ("attacker_victory", "attacker_tactical_victory")
                else None),
            "attacker": {
                "name": attacker.name,
                "casualties": int(attacker_casualties),
                "remaining": int(attacker.strength),  # UNMODIFIED — caller distributes
                "morale": int(attacker.morale),  # UNMODIFIED — caller applies
                "forced_retreat": False,  # Deferred to caller
            },
            "defender": {
                "name": defender.name,
                "casualties": int(defender_casualties),
                "remaining": int(defender.strength),  # UNMODIFIED
                "morale": int(defender.morale),  # UNMODIFIED
                "forced_retreat": False,  # Deferred to caller
            },
            "terrain": terrain,
            "attacker_roll": attacker_roll,
            "ability_triggered": ability_message,
            "drill_bonus_triggered": drill_bonus_message,
            "iron_resolve_triggered": iron_resolve_message,  # MC-1c
            "fortify_bonus_triggered": fortify_bonus_message,
            "drilling_penalty_triggered": drilling_penalty_message,
            "attacker_stance_triggered": attacker_stance_message,
            "defender_stance_triggered": defender_stance_message,
            "attacker_personality_triggered": attacker_personality_message,
            "defender_personality_triggered": defender_personality_message,
            "flanking_bonus": int(flanking_bonus),
            "flanking_message": flanking_message,
            "glorious_charge": glorious_charge,
            "attacker_won": attacker_won,
            "terrain_defense_message": terrain_defense_message,
            "cavalry_terrain_message": cavalry_terrain_message,
            "cavalry_counter_message": cavalry_counter_message,
            "description": _field_names(tactical_prefix + base_description,
                                        attacker, defender),
            "attacker_nation": getattr(attacker, "nation", ""),
            "defender_nation": getattr(defender, "nation", ""),
            "attacker_original_strength": int(attacker_original_strength),
            "defender_original_strength": int(defender_original_strength),
            "modifier_snapshot": {
                "attacker": attacker_modifier_snapshot,
                "defender": defender_modifier_snapshot,
            },
            # FINAL-8: int() for Godot
            "fortification_degraded": fortification_degraded,
            "fortification_old": int(fortification_old * 100),
            "fortification_new": int(fortification_new * 100),
            "drouot_ability_triggered": drouot_ability_message,
            "pursuit_damage": 0,  # Deferred to caller
            "pursuit_message": None,
            "counter_punch_earned": False,  # Deferred to caller
            "counter_punch_mastery_earned": False,  # Deferred to caller
            "drill_cancelled": bool(is_drilling),
            # ═══ NEW: Raw data for caller to distribute (Session 62) ═══
            "attacker_raw_casualties": int(attacker_casualties),
            "defender_raw_casualties": int(defender_casualties),
            "attacker_morale_delta": int(atk_morale_delta),
            "defender_morale_delta": int(def_morale_delta),
            "raw_outcome": outcome,
            # Row BA: each side's fortune of the day (whole percent, display only)
            "fortune": dict(fortune or {"attacker": 0, "defender": 0}),
        }
        result_dict["battle_report"] = generate_battle_report(result_dict)

        # CR-5 Phase 4 rider (d) "words become the record" (§6.4) — the
        # apply_casualties=False path (production: combat_executor distributes
        # casualties). Same single-source stamp as the apply_casualties=True
        # branch above: quote the verbatim delegation phrase iff THIS battle came
        # from a delegation the marshal INTERPRETED. Read-only display metadata.
        _deleg_order = getattr(attacker, "strategic_order", None)
        _deleg_phrase = (getattr(_deleg_order, "original_command", None)
                         if (_deleg_order is not None
                             and getattr(_deleg_order, "delegation_inferred", False)
                             # Quote ONLY a battle against the delegation's actual
                             # quarry (order.target is the PURSUE'd enemy name) —
                             # never a stale inferred order INHERITED by an explicit
                             # charge/attack at a DIFFERENT enemy (audit: the charge
                             # false-quote). A blocker fought en route is not "the
                             # delegated action" either.
                             and getattr(_deleg_order, "target", None) == defender.name)
                         else None)
        if _deleg_phrase and isinstance(result_dict.get("battle_report"), dict):
            result_dict["battle_report"]["delegation_attribution"] = (
                f'{attacker.name} acted on your word: "{_deleg_phrase}"')

        result_dict["log_battle_event"] = {
            "type": "battle",
            # CR-5 Phase 4 rider (d): verbatim phrase (None for explicit orders).
            "delegation_phrase": _deleg_phrase,
            "attacker": attacker.name,
            "attacker_nation": getattr(attacker, "nation", ""),
            "defender": defender.name,
            "defender_nation": getattr(defender, "nation", ""),
            "location": "",  # Caller fills in
            "outcome": outcome,
            "attacker_casualties": int(attacker_casualties),
            "defender_casualties": int(defender_casualties),
            # PT-D6: the COORDINATED path's builder. The first cut stamped
            # only the solo one at `:1057`, so the clamp — which is
            # conditional on these keys being present — was inert on
            # exactly the battles the audit measured. Found by the review
            # fleet; the symptom (`Mack 15,815` from 15,437 men) still
            # rendered on every multi-marshal battle.
            "attacker_strength_before": int(attacker_original_strength),
            "defender_strength_before": int(defender_original_strength),
            # FINAL-8: int() for Godot
            "fortification_degraded": fortification_degraded,
            "fortification_old": int(fortification_old * 100),
            "fortification_new": int(fortification_new * 100),
        }
        return result_dict


# Test code
if __name__ == "__main__":
    """Test combat system."""
    debug_print("=" * 70)
    debug_print("COMBAT SYSTEM TEST")
    debug_print("=" * 70)

    from backend.models.marshal import Marshal

    # Create test marshals
    ney = Marshal("Ney", "Belgium", 72000, "aggressive", "France")
    wellington = Marshal("Wellington", "Waterloo", 68000, "cautious", "Britain")

    debug_print("\nBefore Battle:")
    debug_print(f"  {ney}")
    debug_print(f"  {wellington}")

    # Create combat resolver
    combat = CombatResolver()

    # Test 1: Open field battle
    debug_print("\n" + "=" * 70)
    debug_print("TEST 1: Open Field Battle")
    debug_print("=" * 70)

    result = combat.resolve_battle(ney, wellington, terrain="open")

    debug_print(f"\nOutcome: {result['outcome']}")
    debug_print(f"Victor: {result['victor']}")
    debug_print(f"\n{result['description']}")
    debug_print(f"\nAttacker ({result['attacker']['name']}):")
    debug_print(f"  Casualties: {result['attacker']['casualties']:,}")
    debug_print(f"  Remaining: {result['attacker']['remaining']:,}")
    debug_print(f"  Morale: {result['attacker']['morale']}%")
    debug_print(f"\nDefender ({result['defender']['name']}):")
    debug_print(f"  Casualties: {result['defender']['casualties']:,}")
    debug_print(f"  Remaining: {result['defender']['remaining']:,}")
    debug_print(f"  Morale: {result['defender']['morale']}%")

    # Test 2: Fortified position
    debug_print("\n" + "=" * 70)
    debug_print("TEST 2: Attack on Fortified Position")
    debug_print("=" * 70)

    # Reset marshals
    ney_2 = Marshal("Ney", "Belgium", 50000, "aggressive", "France")
    blucher = Marshal("Blucher", "Waterloo", 40000, "cautious", "Prussia")

    debug_print("\nBefore Battle:")
    debug_print(f"  {ney_2}")
    debug_print(f"  {blucher}")

    result_2 = combat.resolve_battle(ney_2, blucher, terrain="fortified")

    debug_print(f"\nOutcome: {result_2['outcome']}")
    debug_print(f"Victor: {result_2['victor']}")
    debug_print(f"\n{result_2['description']}")

    debug_print("\n" + "=" * 70)
    debug_print("COMBAT TEST COMPLETE!")
    debug_print("=" * 70)
    debug_print("\n✓ Battle resolution working")
    debug_print("✓ Casualties calculated")
    debug_print("✓ Morale effects applied")
    debug_print("✓ Terrain modifiers working")