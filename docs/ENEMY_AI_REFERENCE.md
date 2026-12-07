# Enemy AI System Technical Reference

This document provides a comprehensive technical reference for the enemy AI system in Project Sovereign.

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Architecture](#architecture)
3. [Decision Tree](#decision-tree)
4. [Personality Behaviors](#personality-behaviors)
5. [Action Processing](#action-processing)
6. [Integration Points](#integration-points)
7. [State Checks](#state-checks)
8. [Combat Integration](#combat-integration)
9. [Configuration Reference](#configuration-reference)
10. [TODOs and Future Work](#todos-and-future-work)
11. [Troubleshooting](#troubleshooting)

---

## System Overview

The Enemy AI system provides decision-making for enemy nations during their turn phase. It follows the **Building Blocks Principle** - enemies use the SAME executor as player commands, ensuring identical game mechanics.

### Key Principles

| Principle | Description |
|-----------|-------------|
| **Building Blocks** | All actions flow through `executor.execute()` |
| **Real Generals** | Enemy marshals have same combat modifiers, abilities, states |
| **Personality-Driven** | Aggressive vs Cautious behavior affects all decisions |
| **No Disobedience** | Enemies don't use objection system (AI decides = AI executes) |
| **Nation-Based Actions** | 4 actions per NATION, not per marshal |

### Key Components

| Component | File | Purpose |
|-----------|------|---------|
| EnemyAI | `backend/ai/enemy_ai.py` | Decision tree, action selection |
| TurnManager | `backend/game_logic/turn_manager.py` | Calls AI during end_turn |
| CommandExecutor | `backend/commands/executor.py` | Executes AI actions (same as player) |
| WorldState | `backend/models/world_state.py` | Stores `enemy_nations`, `nation_actions` |

---

## Architecture

### Turn Flow

```
Player ends turn
       |
       v
+-------------------------------+
| turn_manager.end_turn()       |
+-------------------------------+
       |
       v
+-------------------------------+
| _process_autonomy_countdown() |  <-- Player autonomous marshals
+-------------------------------+
       |
       v
+-------------------------------+
| _process_enemy_turns()        |  <-- ENEMY AI PHASE
|   |                           |
|   +-> For each enemy nation:  |
|       |                       |
|       +-> EnemyAI.process_nation_turn()
|           |                   |
|           +-> For each action:|
|               - Evaluate all marshals
|               - Pick best action
|               - Execute via executor
+-------------------------------+
       |
       v
+-------------------------------+
| world.advance_turn()          |  <-- Tactical states, turn increment
+-------------------------------+
       |
       v
+-------------------------------+
| _check_victory_conditions()   |  <-- Win/loss check
+-------------------------------+
```

### Class Structure

```python
class EnemyAI:
    # Attack thresholds by personality (MC-V-3: dead balanced/loyal rows
    # removed post-MC-4; .get(_, 1.0) is the save-compat floor)
    ATTACK_THRESHOLDS = {
        "aggressive": 0.7,   # Attacks even slightly outnumbered
        "cautious": 1.3,     # Needs clear advantage
        "literal": 1.0,      # Even odds — by the book
    }

    # Survival threshold (% of starting strength)
    SURVIVAL_THRESHOLD = 0.25

    def __init__(self, executor): ...
    def process_nation_turn(self, nation, world, game_state) -> List[Dict]: ...
    def _find_best_action(self, marshals, nation, world) -> Optional[Dict]: ...
    def _evaluate_marshal(self, marshal, nation, world) -> Tuple[Optional[Dict], int]: ...

    # Priority handlers (P1-P8)
    def _get_recovery_action(self, marshal, world) -> Optional[Dict]: ...
    def _get_survival_action(self, marshal, nation, world) -> Optional[Dict]: ...
    def _check_threats(self, marshal, nation, world) -> Optional[Dict]: ...
    def _find_attack_opportunity(self, marshal, nation, world) -> Optional[Dict]: ...
    def _consider_fortify(self, marshal, world) -> Optional[Dict]: ...
    def _consider_drill(self, marshal, world) -> Optional[Dict]: ...
    def _consider_strategic_move(self, marshal, nation, world) -> Optional[Dict]: ...
    def _get_default_action(self, marshal, world) -> Dict: ...
```

---

## Decision Tree

### Priority System

The AI evaluates each marshal and assigns a **priority score** (lower = more urgent) via `_evaluate_marshal`. This per-marshal score gates and logs the decision, but it is **not** the cross-marshal sort key. `_select_next_marshal_action` picks WHO acts by the shipped sort (AUD-e canonized July 16, 2026): **paid actions before free ones → round-robin fairness (fewer actions-used first) → `marshal_priority` (turn order; lower = more urgent) → name**. A marshal is dropped for the rest of the turn only after it waits twice or takes the survival defend-once fallback.

| Priority | Name | Score | Trigger Condition |
|----------|------|-------|-------------------|
| P0 | Combat Engagement | 50 | Enemy in SAME region — MUST fight/retreat/wait |
| P1 | Retreat Recovery | 60 | `retreat_recovery > 0` |
| P2 | Critical Survival | 70 | `strength < 25% of starting` |
| P2.5 | Square Formation | — | Threat gone → break square (cooldown 2). Cavalry threat + no artillery → the square is WANTED here and formed only after every strike rung (P3.25 … P4.5) declines; P3's fortify / defensive stance yield to it; a formed square ends the corps' phase; a square broken by the corps' own action takes the cooldown (FA slice 4, Sept 4 2026) An administrative act (the admin recruit, a garrison detachment) neither breaks the square from the pick nor stamps the cooldown (slice-4 review round R1-3) |
| P3 | Threat Response / Attack | 75 | Meets personality threshold |
| P3.25 | Counter-punch | — | Cautious: free attack after defense — priced against the FIELD at the target's province, the mood threshold as a floor, drawn only when a target exists (FA slice 4) — never priced BELOW the target himself: a retreated target is not his neighbours (slice-4 review round R1-1) |
| P3.5 | Fortification Check | 77 | Unfortify if opportunity exists |
| P3.7 | Homeland Defense | 77 | Nation has lost originally-controlled regions — redirect nearest available marshal to recapture (capital=priority 2, range 6/unlimited, deathball split, enemy pathfinding for capitals) |
| P3.8 | Liberation Priority | 75 | Coalition member with a liberation objective — attacks vassal capitals held by the target nation (WPS-D §13.5) |
| P3.9 | Jealousy Glory Attack | 75 | Jealous AGGRESSIVE marshal, not fortified/drilling — attacks the weakest adjacent at-war enemy (Jealousy v3.2 §9b; +15% solo buff) |
| P4 | Attack (standard) | 75 | Valid target + meets threshold; NA-3 agenda bias — equal-ratio ties break toward, and nearest-picks credit 2 hops to, the nation's active design targets (agendas.get_agenda_military_targets — the acquire-only,
never-self-conquest narrowing; NOT get_agenda_covets, which is the wider
diplomacy-facing set and is non-empty for deny/contain courts) |
| P4.25 | Garrison Assault | 77 | Adjacent garrisoned capital — strength ratio vs threshold; SKIPPED when a visible field army stands in the province (P4's business — FA slice 4); **SKIPPED for a detachment under 500 — it surrenders to the first corps that marches in** (`garrison_report.garrison_fights` → `detachment_surrenders`, Score Finish Step 3 SR-7a / AAR-D8) |
| P4.5 | Capture Undefended | 80 | Adjacent undefended enemy region (skips garrisoned capitals) |
| P4.6 | Coordinated Attack Setup | 78 | Combined > 1.5x but solo < 1.5x, relationship >= Rival |
| P4.75 | Ally Support | 78 | Move toward outnumbered/engaged ally (relationship >= Rival, Devoted priority); the "attacking X to join" arm picks an ENEMY on the ally (FA slice 4) and is PRICED like P4 — the field, the mood floor, the futility brake, the crossing gate (slice-4 review round R1-2) |
| P4.8 | Consolidation | 78 | Weak marshal joins strong ally within 3 distance |
| P4.9 | Drill to Heal | — | **The AI drill fix (user-directed, Sept 27, 2026).** Morale below 70 (`HEAL_MORALE_BELOW`), a real corps (≥ 1,000), neither broken nor recovering, and the executor would take the order (`drill_refusal`) — and no corps AT WAR with its court within reach before the drill ends (`drill_reach_threat`: (exposed enemy phases + 1) × its range — 3 regions for infantry, 6 for cavalry, 2 for an infantryman against Soult's one-day Drillmaster; omniscient, like `_evaluate_capture_safety`; a court at peace and a prisoner are not threats). Every personality but the literal (the MC-V-2 ruling below; `LITERALS_DRILL_TO_HEAL`). Above P5, whose works would lock it out (FA-R2); it ignores P6's shock-bonus gate (a bonus only an attack clears); it yields to P6.5's supply move (`_supply_pressure_move`, the one P6.5 decision), the AI-3c war-intent frontier and P7.4's reinforcement. A corps that began a drill is done for the phase (`DRILL_IS_THE_DAYS_WORK`) |
| P5 | Fortification | 85 | Cautious + no attack target |
| P6 | Drilling | 90 | Aggressive + position secure; never while fortified — the executor refuses it (FA slice 4); never where a corps at war with its court could reach it before the drill ends — the same `drill_reach_threat` (the AI drill fix: 7 of the old AI's 9 drills on the ambient board began within reach; `AI_DRILL_READS_THE_REACH`) |
| P6.5 | Supply Awareness | 91 | Supply excess > 50% — mildly relocate to better-supplied region; never orders a drilling or a FORTIFIED corps (the movement seam refuses a fortified mover for every nation — slice-4 review round R1-5/R1-8) |
| P6.75 | Garrison Placement | 91 | Place capital garrison (max 1 per nation per turn) |
| P7 | Strategic Movement | 92 | Can advance toward enemy (P4.76 co-location guard, P4.77 cross-nation scoring); NA-3 agenda bias — target choice credits design regions 2 hops (gates unchanged) |
| P7.4 | Defensive Reinforcement | 92 | Move adjacent to threatened Rival+ ally for reinforcement readiness |
| P7.5 | Stagnation Breaker | 93 | Graduated escalation: Turn 2 unfortify, Turn 3+ lowered attack threshold — both attack arms read the crossing gate; the range arm prices the field (FA slice 4); `form_square` is meaningful, and a corps that drills or has acted THIS phase is not forced (the counter is last phase\'s — slice-4 review round R1-4) |
| P8 | Default | 95 | Stance adjustment or wait; a drilling corps is left to drill in EVERY personality's branch (R1-5 guarded the cautious branch alone — the aggressive default ordered a drilling corps a stance change the executor refuses; `EVERY_DEFAULT_LEAVES_THE_DRILL`, the AI drill fix) |

### Priority 6.5: Supply Awareness

Low-priority supply relocation check. The AI prioritizes combat, threats, and attacks first — supply relocation only happens when there is nothing more important to do. If attrition weakens the marshal, normal recruitment handles rebuilding.

Triggered when marshal is in a region where supply excess exceeds 50% and no higher-priority action is available.

**Behavior:**
- Scans adjacent friendly/neutral regions for better supply margin
- Picks the region with best `supply_capacity - total_troops_there` margin
- Will not move if no adjacent region has positive net margin (stays and takes attrition)
- This is a mild optimization, not a panic reaction — the AI will not abandon combat positions or skip attacks to avoid attrition

### Priority 4.6: Coordinated Attack Setup (Session 63)

Stages coordinated attacks when the marshal can't attack alone but combined force with nearby allies would succeed.

**Trigger:** Adjacent enemy exists AND solo ratio < 1.5x AND nearby allies (within 2 distance) with relationship >= Rival would push combined ratio > 1.5x.

**Behavior:**
- Scans adjacent enemy-held regions for defenders
- Excludes undefended regions (P4.5 handles those)
- Counts co-located + nearby allies with relationship >= Rival (-1)
- Hostile (-2) allies excluded from combined strength
- Returns MOVE toward nearest eligible ally to co-locate
- Once co-located, P4 (normal attack) handles the actual attack using combined strength

### Priority 4.75: Ally Support — Relationship Filtering (Session 63)

Enhanced existing ally support with relationship awareness.

**Changes from base P4.75:**
- Hostile (-2) allies filtered out — will not receive support
- Candidates sorted by relationship: Devoted (+2) → Friendly (+1) → Professional (0) → Rival (-1)
- Ties broken by threat level (existing behavior preserved)

### Priority 4.76: Co-Location Persistence Guard (Session 63)

**Not a standalone priority** — implemented as an early-return guard inside `_consider_strategic_move()`.

**Trigger:** Marshal co-located with same-nation ally AND hasn't moved this turn (settled) AND enemy threat in current or adjacent region.

**Behavior:**
- Returns None from `_consider_strategic_move()`, preventing P7 movement
- Marshal falls through to P7.5/P8 (typically waits)
- Prevents AI from moving away from a beneficial co-located position near threats
- Does NOT fire if marshal just arrived (moved_this_turn = True) or if no threat nearby

### Priority 4.77: Cross-Nation Adjacency Scoring (Session 63)

**Not a standalone priority** — scoring modifier inside `_consider_strategic_move()`.

**Scoring bonuses for candidate movement positions:**
- Adjacent to Devoted (+2) ally: +10 score
- Adjacent to Professional (0) or Friendly (+1) ally: +5 score
- Adjacent to Rival (-1) or Hostile (-2): 0 bonus
- Applied as tiebreaker alongside combined arms awareness (+20 for completing triangle)
- Works for same-nation and coalition allies (not player nation)

### Priority 7.4: Defensive Reinforcement Positioning (Session 63; relabelled from P4.78 by Phase-6 AI-1)

Moves adjacent to a threatened ally for reinforcement readiness. Fires after P7, before P7.5 — the label matches its true post-P7 evaluation position (behavior-preserving; the returned `action_priority` is unchanged).

**Trigger:** Ally with relationship >= Rival is threatened (enemy in or adjacent to their region) AND marshal is NOT already adjacent to or co-located with that ally.

**Behavior:**
- Finds all threatened allies (enemy adjacent), filtered by relationship >= Rival
- If already adjacent to any threatened ally, returns None (already positioned)
- Among reachable positions adjacent to ally, prefers those also adjacent to enemy
- Returns MOVE to best position, or None if unreachable

### Attack Threshold +8% Coordination Estimate (Session 63)

In `_find_attack_opportunity()`, the effective strength ratio is inflated by +0.08 per co-located ally. Additive: solo ratio 1.1 + 2 allies = 1.26. Makes AI slightly more willing to attack when it has friends nearby. Personality thresholds (cautious 1.3, balanced 1.0, aggressive 0.7) are NOT changed.

### Artillery Stagnation Override (Session 63)

In `_score_artillery_position()`, when `ai_stagnation_turns >= 3`, frontline avoidance penalties are reduced:
- Unscreened frontline: -50 → -20
- Screened frontline: -30 → -10
- Non-artillery marshals unaffected (they don't use this scoring method)
- Prevents artillery paralysis when the front line collapses around it

### Priority 1: Retreat Recovery

When a marshal is in retreat recovery, they have limited options:

```python
# Allowed during recovery
allowed = ["move", "wait", "defend", "defensive_stance", "neutral_stance"]

# Blocked during recovery
blocked = ["attack", "fortify", "drill", "scout", "aggressive_stance"]
```

**AI Behavior:** Switch to defensive stance if not already, then wait.

### Priority 2: Critical Survival

Triggered when `marshal.strength < 25% of starting_strength`.

**AI Behavior:**
- If enemy adjacent: Retreat to safety
- If no enemy adjacent: Defend/wait

### Priority 3: Threat Response

Triggered when a stronger enemy is adjacent.

**AI Behavior by Personality:**
- **Cautious:** Switch to defensive stance, then fortify
- **Aggressive:** May still attack (handled in P4)

### Priority 3.7: Homeland Defense (Recapture System)

When a nation has lost regions it originally controlled (tracked via `world.nation_starting_regions`), available marshals are redirected to recapture.

**Capital Elevation:** When the nation's capital is lost, homeland defense fires BEFORE P3 threat response at priority 2 (survival-level). This ensures capital recapture is never blocked by cautious marshals fortifying.

**Range:** 6 hops for normal regions, unlimited for capitals (was: 3 hops for all).

**P3 Throttling:** When 2+ regions are lost, only 1 marshal per nation stays on P3 threat defense. The rest fall through to P3.7 homeland recapture, preventing the entire army from turtling while territory is lost.

**Deathball Prevention:** The "someone closer" check now requires the closer marshal to be *available* (not fortified, drilling, broken, or recovering). Marshals track their assigned recapture target (`_recapture_marshal_assignments`) so multiple marshals split across different lost regions instead of all converging on one.

**Enemy Pathfinding:** For capital recapture only, marshals can path through enemy-occupied regions if they have at least 50% of the enemy's strength (P0 engagement handles the fight on arrival). Non-capital recapture still blocks enemy-occupied regions.

**Stagnation Fixes:**
- Skipped marshals (priority 999) now have their stagnation counter incremented
- Stagnation breaker returns `wait` instead of `None` (makes marshal visible to tracker)
- Cautious advance fallback allows non-friendly territory at stagnation >= 3

### Priority 4: Attack Opportunity

Evaluates all enemies in range against personality threshold.

**Attack Thresholds:**

| Personality | Threshold | Meaning |
|-------------|-----------|---------|
| Aggressive | 0.7 | Attacks at 70% strength ratio |
| Cautious | 1.3 | Only attacks with 30% advantage |
| Others | 1.0 | Only attacks at even odds or better |

**Target Selection:**
- **Aggressive:** Prefer weakest enemy (easy kill)
- **Cautious/Others:** Prefer nearest enemy

**Pre-Attack Actions:**
- If has drill bonus (`shock_bonus > 0`): Attack immediately to use it
- If aggressive and not in aggressive stance: Change stance first

### Priority 4.9: Drill to Heal (every personality but the literal)

The AI drill fix (user-directed, September 27, 2026). A corps drills to
restore its morale (+10 a drill, +15 on a training ground, plus its court's
drill law) when:
- its morale is below 70 (`HEAL_MORALE_BELOW`) and it is a real corps (≥ 1,000);
- it is neither broken nor recovering, and the executor would take the order (`drill_refusal`);
- no corps AT WAR with its court could reach it before the drill ends (`drill_reach_threat`: (exposed enemy phases + 1) × that corps' range — a court at peace and a prisoner are not threats);
- no more pressing duty applies: P6.5's supply move, the AI-3c frontier, P7.4's reinforcement.

It sits above P5 because a fortified corps cannot drill. It ignores P6's
shock-bonus gate. A literal is held out by the MC-V-2 ruling — AIDR-D1
DECIDED September 28, 2026: held out (the user delegated it, "remember Mack
sucked"; `DESIGN_REFINEMENT.md` AIDR-D1).

### Priority 5: Fortification (Cautious Only)

Cautious marshals fortify when:
- Not already fortified at max
- Not drilling
- In defensive stance (or will switch first)

### Priority 6: Drilling (Aggressive Only)

Aggressive marshals drill when:
- Not already drilling or have bonus
- No enemy adjacent (vulnerable during drill)
- No corps at war with their court could reach them before the drill ends (`drill_reach_threat`, the same predicate as P4.9 — the AI drill fix)
- Position is secure

A corps caught drilling fights at −25% defence (`Marshal.get_defense_modifier`;
until the AI drill fix `combat.py` cancelled the drill before the modifier
read it, so the penalty the report printed was never applied). A corps that
began a drill is done for the phase.

### Priority 7: Strategic Movement

**Aggressive:** Move toward nearest enemy
**Cautious:** Stay put (no movement action)

### Priority 8: Default

**Aggressive:**
1. Switch to aggressive stance if not already
2. Wait

**Cautious:**
1. Switch to defensive stance if not already
2. Defend

---

## Personality Behaviors

### Wellington (Britain - Cautious)

| Situation | Behavior |
|-----------|----------|
| Default stance | DEFENSIVE |
| Attack threshold | 1.3 (needs 30% advantage) |
| Enemy adjacent | Fortify if possible |
| No threats | Maintain position |
| Outnumbered | Never attacks |

**Typical Turn:**
1. stance_change -> defensive
2. fortify
3. defend
4. defend

### Blucher (Prussia - Aggressive)

| Situation | Behavior |
|-----------|----------|
| Default stance | AGGRESSIVE |
| Attack threshold | 0.7 (attacks when outnumbered) |
| Enemy in range | Attack immediately |
| No enemy | Drill for shock bonus |
| After drill | Move toward enemy |

**Typical Turn:**
1. stance_change -> aggressive
2. attack (uses shock bonus if available)
3. attack or move
4. drill (if safe) or wait

### Mack / Buxhowden / AI-run Deroy (Literal) — MC-V-2, July 11 2026

Enemy-nation literal marshals play LITERAL (previously aliased to cautious).
Single source: module-level `get_effective_ai_personality` in `enemy_ai.py` —
the literal→cautious conversion now applies ONLY to the player's own literal
marshals gone autonomous.

| Situation | Behavior |
|-----------|----------|
| Attack threshold | 1.0 (even odds), mood variance ±8% (most predictable) |
| Stronger enemy adjacent | NO defensive-stance/fortify reflex (P3 passes through) |
| Threatened in P7 | NO fall-back — stands his ground |
| Unthreatened in P7 | Holds his standing disposition; the stagnation breaker (turn 2+) is what finally moves him ("new orders arrive") |
| P5 fortify / P6 drill | Never on his own initiative (cautious-only / aggressive-only) |
| P4.9 drill to heal | Held out by this ruling (`LITERALS_DRILL_TO_HEAL = False`) — AIDR-D1 DECIDED September 28, 2026: held out; the rot in place is the literal's character (Mack at Ulm). Measured arm kept; re-open condition in `DESIGN_REFINEMENT.md` AIDR-D1 |
| P8 default | wait (no stance fiddling) |

Net read: Mack sits at Ulm and gives battle at fair odds without ever
improvising; Buxhowden is always late. Combat kit (Immovable hold) was always
GR5-clean; this decision fixed the DECISION layer. Pins:
`tests/test_mc_personality_assurance.py` (threshold divergence, stands-where-
cautious-falls-back, attacks-even-odds-where-cautious-declines).

---

## Action Processing

### Action Budget

Each nation gets a fixed action budget per turn:

```python
# world_state.py
self.nation_actions = {
    "Britain": 4,
    "Prussia": 4,
}
```

### Free vs Paid Actions

```python
# Free actions (don't consume budget)
free_actions = ["status", "help", "end_turn", "unknown", "retreat", "debug", "wait"]

# Variable cost actions (stance_change)
# Any → Neutral: FREE (0 actions)
# Neutral → Defensive/Aggressive: 1 action
# Defensive ↔ Aggressive: 2 actions

# All other actions cost 1 point
```

### Variable Action Cost Handling (January 2026 Fix)

The AI now properly handles variable action costs from the executor:

```python
# Check for variable_action_cost in result
variable_cost = result.get("variable_action_cost")
if variable_cost is not None:
    # Use actual cost from executor (0, 1, or 2)
    actual_cost = variable_cost
else:
    # Standard action - 1 if not free, 0 if free
    actual_cost = 1 if not is_free_action else 0

# Consume correct number of actions
actions_remaining -= actual_cost
```

### Safeguards Against Infinite Loops

```python
# enemy_ai.py
max_free_actions = 2        # Max free actions per turn
max_total_actions = actions_remaining * 2  # Absolute limit
```

### Action Execution

```python
def _execute_action(self, action: Dict, game_state: Dict) -> Dict:
    command = {
        "command": {
            "marshal": action["marshal"],
            "action": action["action"],
            "target": action.get("target"),
            "type": "specific"
        }
    }
    result = self.executor.execute(command, game_state)
    return result
```

**CRITICAL:** Same executor as player. No special enemy combat code.

---

## Integration Points

### WorldState Requirements

```python
# Required fields in WorldState
self.enemy_nations = ["Britain", "Prussia"]
self.nation_actions = {"Britain": 4, "Prussia": 4}
self.marshals = {}  # Unified dict (player + enemy)
```

### Nation-Aware Methods Used by AI

| Method | Purpose |
|--------|---------|
| `get_marshals_by_nation(nation)` | Get all marshals for a nation |
| `get_enemies_of_nation(nation)` | Get enemies from nation's perspective |
| `get_enemy_at_location_for_nation(loc, nation)` | Find enemy at location |
| `get_region(name)` | Get region data |
| `get_distance(a, b)` | BFS pathfinding |

### Executor Integration

**CRITICAL FIX (January 2025):** Enemy actions must NOT consume player's action economy.

```python
# executor.py - Check if player action before consuming
is_player_action = True
marshal_name = command.get("marshal")
if marshal_name:
    executing_marshal = world.get_marshal(marshal_name)
    if executing_marshal and executing_marshal.nation != world.player_nation:
        is_player_action = False  # Enemy AI action

if result.get("success") and action_costs_point and is_player_action:
    # Only consume player actions for player marshals
    action_result = world.use_action(action)
```

---

## State Checks

### Before Attack

```python
def _find_attack_opportunity(self, marshal, nation, world):
    # Cannot attack if drilling
    if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
        return None

    # Cannot attack if fortified (must unfortify first)
    if getattr(marshal, 'fortified', False):
        return None

    # Cannot attack if broken
    if getattr(marshal, 'broken', False):
        return None
```

### Before Drill

```python
def _consider_drill(self, marshal, world):
    # Cannot drill if already drilling
    if getattr(marshal, 'drilling', False) or getattr(marshal, 'drilling_locked', False):
        return None

    # Cannot drill if already have bonus
    if getattr(marshal, 'shock_bonus', 0) > 0:
        return None

    # Cannot drill with enemy adjacent
    for enemy in world.get_enemies_of_nation(marshal.nation):
        if enemy.location in marshal_region.adjacent_regions:
            return None
```

### Before Fortify

```python
def _consider_fortify(self, marshal, world):
    # Cannot fortify if already fortified at max
    if getattr(marshal, 'fortified', False):
        return None

    # Cannot fortify if drilling
    if getattr(marshal, 'drilling', False):
        return None

    # Must be in defensive stance
    if marshal.stance != Stance.DEFENSIVE:
        return stance_change action first
```

---

## Combat Integration

### Same Combat Resolver

Enemy attacks use `combat.resolve_battle()` - identical to player attacks.

### Modifier Application

Enemy marshals get same personality modifiers:

| Marshal | Attack Modifier | Defense Modifier |
|---------|-----------------|------------------|
| Wellington | -5% (cautious) | +20% (defensive stance + cautious) |
| Blucher | +15% (aggressive stance) | -10% (aggressive stance) |

### Forced Retreat

At 25% morale, enemies forced to retreat - same rules as player:
- Find safe retreat destination
- Enter 3-turn recovery
- Broken if surrounded

### Flanking

Flanking bonus applies automatically via `world.record_attack()`:
- Multiple enemies attacking same target from different regions = bonus
- AI doesn't explicitly coordinate, but can achieve flanking naturally

---

## Configuration Reference

### Constants

| Constant | Value | Location |
|----------|-------|----------|
| `ATTACK_THRESHOLDS["aggressive"]` | 0.7 | `enemy_ai.py:32` |
| `ATTACK_THRESHOLDS["cautious"]` | 1.3 | `enemy_ai.py:33` |
| `SURVIVAL_THRESHOLD` | 0.25 | `enemy_ai.py:41` |
| `LOW_STRENGTH_THRESHOLD` | 0.50 | `enemy_ai.py:44` |
| `max_free_actions` | 2 | `enemy_ai.py:93` |

### Nation Configuration

```python
# world_state.py
self.enemy_nations = ["Britain", "Prussia"]
self.nation_actions = {"Britain": 4, "Prussia": 4}
```

---

## Round-Robin System

Prevents a single marshal monopolizing actions. Fairness lives in the
`_select_next_marshal_action` sort (AUD-e canonized): within an action tier,
candidates with **fewer actions-used act first** (`used` is the second sort
key). There is no `priority <= 60` bypass — the ordering is paid/free tier →
`used` → `marshal_priority` → name.

```python
_marshals_done_this_turn: set  # marshals skipped for the rest of the turn

# A marshal is added to the done-set (and skipped thereafter) only when it:
#   • waits twice in one turn ("nothing useful to do"), or
#   • takes the survival defend-once fallback.
# Everyone else stays eligible; round-robin fairness keeps any one marshal
# from grabbing every action via the `used` sort key above.
```

---

## Stagnation Counter

Prevents marshals getting stuck doing nothing. Persisted on `world.ai_stagnation_turns`.

| Stagnation Turns | Escalation |
|------------------|------------|
| 0-1 | Normal behavior |
| 2 | Allow drill even with adjacent enemies |
| 1+ | Cautious marshals: advance toward nearest enemy if not threatened/fortified |
| 3 | Unfortify + move toward nearest ally |
| 4 | Lower attack threshold by 20% |
| 5+ | Lower threshold by 10% more (floor 0.3) |
| 3+ (surrounded) | Attack weakest adjacent enemy if no safe move exists |
| 2+ (no nearer step) | Reposition along the front: a safe neighbour no farther from the target, or none — then the lowered-threshold attack and the wait (OCT27-51, `_stagnation_fallback_dests`; the random walk it replaced could march a corps away from the enemy beside it) |

**Resets on:** Attack (win/lose), capture region, move toward enemy, consolidation move.
**NOT meaningful:** defend, drill, wait.
**Stagnation fix:** Fortify only counts as meaningful (resets stagnation) if an enemy is within 2 regions. Fortifying with no nearby threat is treated as stagnation.

### Re-Fortify Cooldown

Every unfortify path sets a 2-turn **re-fortify cooldown** on the marshal. This prevents the fortify→unfortify oscillation loop.

- **Set by:** Stagnation breaker (P7.5), P3.5 CHECK 0 (engaged), CHECK 1 (capture opportunity), CHECK 2 (reposition), CHECK 3 (ally support)
- Stored in `world.ai_refortify_cooldown` (Dict[str, int])
- Blocks P3 (threat fortify), P5 (fortification), and P8 (default fortify) when cooldown > 0
- Also blocked when marshal is in `_unfortified_this_turn` set (same-turn guard)
- Decremented at start of each `process_nation_turn()`
- Removed when it reaches 0
- **Artillery exemption:** Artillery marshals skip P3 fortify entirely (fall through to P4 bombardment)
- **P8 wait fallback:** When refortify is blocked and marshal isn't fortified, P8 returns `wait` instead of `None` (prevents all-marshals-skip-→-0-actions pattern)

### Attack Futility Tracker

Prevents AI from endlessly attacking an impregnable fortified position (e.g., Wellington attacking Davout's fortress 10+ times).

- Stored in `world.ai_attack_futility` (Dict[str, int]), key format `"attacker:defender"`
- After each nation's actions, battle events are scanned: victories reset the counter, losses increment it
- When counter >= 3 AND target is still fortified, `_find_attack_opportunity()` filters that target out
- If target unfortifies, the filter is bypassed (situation changed — retry is reasonable)
- Resets on: victory, region conquest, enemy destroyed
- Persists across turns (serialized)

### Cautious Advance

Cautious AI marshals (Wellington, Blucher) now advance toward the nearest enemy when:
1. Not threatened (no enemy in same region or adjacent)
2. Not fortified
3. Stagnation counter >= 1

This prevents the cautious AI from camping indefinitely. The marshal finds an adjacent region that is closer to the nearest enemy and moves there. This is evaluated during P7 (Strategic Movement).

**Fallback:** When no distance-reducing move exists and stagnation >= 2, the marshal falls back to any safe adjacent friendly region rather than staying stuck. This handles map topologies where the shortest path requires moving laterally first. Since October 27, 2026 (OCT27-51's sibling) the fallback reads the stagnation breaker's contact-keeping helper (`_stagnation_fallback_dests`): a lateral first step, never a step away from the target; with no such neighbour it holds.

### Garrison Assault (P4.25)

AI marshals evaluate whether to attack a garrisoned region. Handles both capital garrisons (>= 5k) and detachment garrisons (any size, `garrison_detachment=True`). The decision is based on:
- **Strength ratio** = marshal strength / garrison effective defense (includes terrain + fort bonuses)
- **Threshold** = personality attack threshold, adjusted by mood (anger lowers it, satisfaction raises it)
- If ratio >= threshold, the AI attacks the garrison
- **Artillery skip:** Artillery marshals are excluded entirely from P4.25 — garrison combat requires same-region presence, and artillery cannot bombard garrisons (Session 50)

Aggressive marshals will assault garrisons more readily (threshold 0.7), while cautious marshals need a stronger advantage (threshold 1.3).

**Step 3 (October 2, 2026, SR-7a):** a detachment under `SMALL_GARRISON_SURRENDER_FLOOR` (500) is never assaulted — `garrison_fights` reads `detachment_surrenders` and the march takes the province, the detachment laying down its arms (AAR-D8's four-turn grind on a 47-man garrison cannot recur). **The cautious kit's odds gate on P4** (`AI_ATTACKS_OBEY_THE_MUSTER_GATE`): a CAUTIOUS effective personality whose chosen target reads the muster band the player's own confirm gate arms on holds instead; a corps so held is not "idle" to the stagnation breaker, and a corps at peace keeps its works (`A_HELD_CORPS_IS_NOT_IDLE` — the dither guard). A drill in AGGRESSIVE stance is refused on the AI's roads too (P4.9 and P6, `tactical_executor.ONE_STANCE_RULE_FOR_DRILL`, CQ-22).

### AI Garrison Placement (P6.75)

AI marshals can detach 3,000 troops to garrison a controlled border region (same `_execute_garrison` as player — Building Blocks principle). Defensive luxury, not a combat priority.

**Conditions (all must be true):**
- Marshal strength >= 20,000 (`AI_GARRISON_MIN_STRENGTH`, tunable)
- Current region controlled by marshal's nation
- No existing garrison in region
- No enemy marshal in current region or adjacent (safe to split)
- No other friendly marshal in current region (they can defend instead)
- Region is adjacent to at least 1 non-friendly region (vulnerable border)
- Max 1 garrison per nation per turn (`_garrison_placed_this_turn` flag)

**Behavior:** AI garrisons use `garrison_detachment=True` — no regen, fight to destruction (same as player garrisons).

### Artillery AI Bombardment (Session 50)

AI artillery behavior for ranged bombardment. The executor routes artillery attacks to the dedicated `_execute_bombardment()` path transparently — the AI just issues "attack" commands and the routing handles the rest (Building Blocks principle).

**Bombardment-Specific AI Checks (in `_find_attack_opportunity`):**
- **Limit pre-check:** If `bombardments_this_turn >= 2`, skip P4 entirely (fall through to P5+)
- **Broken/retreating skip:** Skip targets with `broken=True` or `retreating=True` at range — waste of ammunition
- **Ratio bypass:** Artillery bypasses personality threshold for ranged targets. Bombardment costs only 1.5% own strength, making it favorable at any ratio. Same-region combat (P0) still uses normal thresholds.
- **Enhanced target sort:** Fort tier (building+fortify > fortify > none) → force density in region (collateral opportunity) → distance → terrain bombardment modifier (plains > forest > mountains)

**P4.25 Garrison Exclusion:** Artillery cannot assault garrisons — garrison combat requires physical presence.

**P2 Screen Check:** Exposed artillery (no infantry in same/adjacent region) retreats toward nearest friendly infantry when enemy cavalry is within 2 tiles.

**P7 Anti-Oscillation:** Artillery with adjacent targets stays put (skips P7 movement) to continue bombarding.

**P7 Frontline Avoidance:** Artillery position scoring penalizes front-line regions (adjacent to enemy territory): -50 without infantry screen, -30 with co-located infantry. Non-frontline positions behind infantry on the front line get +15 bonus. Prevents artillery advancing into freshly-conquered contested regions.

---

## Admin Phase

The AI performs an admin phase each turn (before combat actions) using admin AP. Actions are evaluated in strict priority order — the AI spends admin AP on the highest-priority action available, then moves to the next.

### Admin Priority Chain

| Priority | Action | Details |
|----------|--------|---------|
| 1 | Urgent recruit | Marshals below 50% starting strength — critical reinforcement |
| 1.5 | Estate endowment / rente | ES-7 reward rung — endow an expectation-shortfall marshal with an estate, falling back to a rente when no province is endowable (Economy Revisit S7 + §0.6.8) |
| 1.6 | Vassal shore-up | VP-D6 — bleeding vassal: invest → cede province (VS-3 grant) → grant autonomy, through the shared executor |
| 1.75 | Commission a marshal | The Marshalate — at war + standing roster < 3 + treasury >= cost+1000 (`recruitment.find_ai_commission`) |
| 1.78 | Enact a law | SR-5r RF-3 (`REFORMS_SPEC.md` §7) — the court's own authored deck, in deck order, at the player's prices, through the same `enact_law` verb and executor (GR5); at most one enactment every 3 turns. **It repeals before a lapse** (T0-D GR-16 corrected "never repeals"): the court repeals a law BEFORE it lapses whenever the repeal keeps the doomed law (`reforms.ai_repeal_before_lapse`, SFR-B14 — the admin chain's P0.5, through the same `repeal_law` verb), and a court whose law would lapse at this turn's end spends no gold on anything else that admin phase (`reforms.ai_holds_the_purse`, RR4-X9). The purse test (`reforms.ai_purse_refusal`): the chest ≥ the price + any arrears + 1,000 + 5 × the slate's upkeep including the new law; the forecast Net (`ledger._build_economy`) carries the new upkeep; an authority price never takes the court below 30 **and never leaves it fewer than 3 diplomatic points a turn** — §3's "the AI rung weighs it", ADDED at RF-3 as a floor, not struck (`reforms.find_ai_enactment`). **SR-7d DC-2 (October 3, 2026): the rung SAVES for the Staff** (`reforms.THE_AI_SAVES_FOR_THE_STAFF`) — once the chest passes half the Staff's price it enacts nothing cheaper until the Staff stands (every rival's doctrine cure rides its Staff, RV-15); measured T8: Austria's Staff turns 20–22, Britain's 19–24 on the four ambient seeds; Prussia and Russia never reach the chest bar in forty turns. |
| 1.79 | Decree an edict | RE-6 (`RECURRING_EVENTS_SPEC.md` §0 Q2, §16 "RE-6" — GR5) — the Edicts at the player's prices, for the courts that keep a laws deck (`reforms.REFORM_DECKS`): the first of E1–E3 in deck order whose premise holds this morning for the court (`affairs.premise_holds`, the instantaneous read — no streak, the streak paces the player's letter) and whose purse clears the laws rung's own bar (price + 1,000 + 5 × the slate's upkeep — `affairs.edict_refusal`, the ONE gate the letter's plan and the verb read too); one decree every `AI_ENACTMENT_EVERY_TURNS` (derived from the store, `affairs.last_decree_turn`); never while a law would lapse (`ai_holds_the_purse`); never the player; the `decree_edict` verb (the executor's chain beside `enact_law`, reached by the AI's structured command only — not in `VALID_ACTIONS`, not in the parser) grants through the one writer `affairs.grant_edict` and logs one `moment` / `outcome` row whose `press` the Moniteur prints ("VIENNA — The court of Austria buys remounts for its horse."). Seam `affairs.ai_decrees()` (`tests/_affairs_seams.py` AFE) — **ARMED by the user's word, November 2, 2026** ("Flip it on"; `RECURRING_EVENTS_SPEC.md` §25.3, §25.6: on the passive 40-turn board the five courts decree fifteen edicts for 29,500 gold — Britain the Remounts on turn 2 first — and every road arm's end turn moves against the unarmed control while the letters alone move none; the seam parks it in one line). |
| 1.8 | Lay down a ship | DEF-5 naval (NAVAL_SPEC §6) — at war + treasury > 2×SHIP_COST + a live naval want (blockaded, or its own blockade outmatched); the SAME priced `build_fleet` verb + `naval.check_build_fleet` gate the player uses (`naval.find_ai_build_fleet`) |
| 1.81 | Raise a naval yard | SR-5b / NV-D9 (Sept 28, 2026, GR5) — a court that keeps a navy (a fleet record with crews) but controls no yard, at war, with a chest above the yard's 1,200g plus the keel rung's reserve (`AI_FLEET_TREASURY_RESERVE × SHIP_COST`), never a second while one rises: the SAME `build` verb with `building_type: naval_yard` at its best lawful site (`naval.find_ai_naval_yard` → `naval_yard_sites` → `region.can_build`). Dormant while a court holds any yard — measured, asked 447 times on the 40-turn ambient board and never fired. Lever `naval.NAVAL_YARDS_CAN_BE_BUILT`. |
| 2 | Build market | At highest-income region |
| 3 | Build supply depot | At capital or major city; within each tier, prefers regions adjacent to enemy territory (forward logistics, Phase 6.2.H) |
| 4 | Build fortification | At border regions |
| 5 | Repair damaged buildings | Restore buildings damaged by war |
| 6 | Repair war damage | Fix war damage on regions |
| 6.5 | Build watchtower | At border regions — intel coverage |
| 7 | Rebuild recruit | Marshals at 50%-100% starting strength — enemies can reach full strength |
| 8 | Save AP | +25g per unused admin AP (V2-96 — aligned with the player rate) |

**Notes:**
- The AI uses the same admin commands as the player (Building Blocks principle)
- Recruitment is split into two tiers: urgent (below 50%, top priority) and rebuild (50%-100%, low priority) so enemies can reach full strength over time without sacrificing building and repair
- Building priorities reflect economic strategy: income first (market), then logistics (supply depot), then defense (fortification)
- Saving AP for gold is always the lowest priority — the AI prefers to spend
- **The law rung (1.78) and the diplomatic point (RF-3, September 27, 2026).** An AI court boots at authority 60 — exactly the line above which `diplomacy.calculate_dp` gives +1 a turn — so its first political act (every authority-priced law costs 15) costs it that point at once. The rung weighs it by a floor: a political act never leaves the court fewer than 3 diplomatic points a turn after the act (`AI_DIPLOMACY_FLOOR`). A hard "never cross 60" would bar all seven political acts of the four rival decks; the floor binds a court that has lost its capital and has no skilled envoy. An AI court's authority has no live writer (`REFORMS_SPEC.md` §7), so each court makes at most two political acts in a campaign (60 → 45 → 30, the authority floor).
- The law rung reads the court's OWN admin budget (the loop's local), never the player's pool; the executor defaults an AI actor to the one action the loop holds.

---

## Test Files

| File | Tests | Coverage |
|------|-------|----------|
| test_enemy_ai.py | 53 | Core decisions |
| test_enemy_ai_priority.py | 5 | Priority ordering |
| test_enemy_ai_action_budget.py | 4 | Action counting |
| test_ai_scoring.py | 24 | Strategic scoring |
| test_enemy_ai_bugs.py | 5 | Regression tests |
| test_ai_garrison.py | 29 | AI garrison placement + P4.25 awareness |
| test_rf3_the_ai_enacts.py | 21 | The P1.78 law rung, its purse test and the series attribution |

---

## Diplomatic proposal triggers (`ai_diplomacy.py` — a separate P1–P8 namespace)

`process_diplomatic_phase()` runs once per AI nation per turn (before the Morning Dispatch) and decides whether the nation proposes something to France. **Its P-numbers are a DIFFERENT namespace from the marshal decision tree above** — "P3" here has nothing to do with P3 Threat Response.

| Trigger | Condition | Proposal |
|---------|-----------|----------|
| P1 | Losing badly (war_score below the effective threshold, base −40) | Armistice / peace |
| P2 | Stalemate — war_score −10..+10 for 5+ turns | Armistice |
| **P-Intent** (AI-2 Stage C, BEFORE P3 — the design outranks the threat-shelter ask) | At peace with the player · a live non-survival design (deckless courts fall through byte-identically, pin 18). Three arms, first match: **(1) design purchase** — obstacle IS France, price `ask`/`buy` → demands the coveted province, pays gold at `buy` (accept cedes + satisfies; reject writes the pin-8 refusal record); **(2) sell-neutrality** — at war in a war France is NOT in, France looming (relation < 0 or the §3.5 mirror reads this court), price below `coerce`, obstacle NOT France → gold lump for a non-aggression pact whose acceptance mints the §3.3 neutrality compact; **(3) alignment ask** — obstacle is a third court France is hostile to, price `align`/`bandwagon` → the upgrade pact | `design_purchase` / `sell_neutrality` / upgrade types; every envelope tagged `intent_ask` and delivered under the §4.2c budget (`INTENT_ASK_BUDGET_PER_TURN = 2`, separate from the bandwagon cap; ultimatums exempt from both). The §4.2c opportunism valve: a design-family ask while the obstacle fights 2+ wars bypasses the NATION cooldown (type cooldown stands) |
| P3 | Threat > 60 AND not allied | Hegemony ask (live since W6-10; **AI-2c: statecraft reorders the candidates** — Prussia leads with gold, Austria with pacts — under the NA-2 design-advancing front-move) |
| P4 | Relation > +30 AND at peace | Relationship upgrade |
| P7 | Opportunism — France at war with 2+ nations, this nation at peace | Favorable terms |
| **NA-5 ultimatum** (between P7 and P8) | At peace · relation < 0 · active ACQUIRE design with a player-DIRECT-held unmet target · outside the player's bloc · fog-free strength ≥ 1.25× the player's · 15-turn per-nation cooldown (set at ISSUE) · max ONE live world-wide | `incoming_ultimatum` — the design target as the demand (player's own `generate_ultimatum_terms`, direction inverted); Defy plants the coalition pressure marker; exempt from the bandwagon throttle |
| P8 | Aggressive dominance — AI winning badly (war_score > 40) | Harsh peace demands (A1 iterative reduction) |
| P-Bandwagon | Player-hegemon arm unchanged; **AI-2 widened arm:** any NON-player hegemon at ≥50% share + this court's own intent price reads `bandwagon` → recipient-addressed upgrade to that hegemon through the converged AI-2a transport (boot-dormant on 1805 — France leads at 0.396) | Upgrade toward the hegemon |

**Court-to-court (AI-AI) additions, Stage C** (`_evaluate_ai_ai_proposal` trigger 0 + phase-level passes):

- **Trigger 0a — the design ask:** a court at `ask`/`buy` whose obstacle is the OTHER court asks it; never satisfiable by agreement in Stage C (territorial AI-AI transfer lands with AI-4's settlements) — the refusal IS the deliverable (§5 pin 8 record + the fog-visible `ai_ai_proposal_refused` event AI-3 escalates from).
- **Trigger 0b — the alignment ask:** a court at `align`+ courts the enemies of its obstacle (defensive-alliance ask; ratifiable).
- **The haggle arm (AI-2c):** a HAGGLING recipient (statecraft: Metternich/Hardenberg/Castlereagh, never Alexander) whose refusal fell in [35, 50) counters one rung down the upgrade ladder; dual consent ratifies the downgraded type (`countered: True` on the event). Non-hagglers keep accept-or-refuse byte-identically.
- **The sponsor branch (`_process_ai_sponsorships`):** a sponsor-first court (statecraft: Russia, Britain) with treasury ≥ 1,500 funds another court's live design against its own obstacle — the same AI-2b directed record the player mints, bond included; ≤ 1 new patronage per turn.
- **The allegiance auction (`process_allegiance_auctions`, §12.6):** a minor whose intent crests at `bandwagon` has its flip announced IN PLAY (3-turn window, serialized); resolved to the best suitor by relations + standing sponsorship (10g/turn = 1 lean point); a player win arrives as a refusable mailbox offer; a passed crest lapses.

**P1 effective threshold:** `effective_p1_threshold = -40 + personality delta (hawk -20 / dove +20) + war_exhaustion//20 + ticking pressure (±10) + NA-3 agenda resolve delta` — where the agenda resolve delta is: advancing design −8 (fights longer); satisfied design or survival override +10 (sues sooner) — `agendas.get_agenda_resolve_delta`.

- **NA-2 Pressburg arm:** a satisfied coalition member (or one under the survival override) may sue at war_score < −30 instead of the stock −50.
- **NA-2 hawk agenda-persistence:** hawks get a −2-turn cooldown discount on design-advancing ask types (check-time).
- **NA-3 paymaster generalization** lives in `coalition.py` §4e (any coalition member with a live authored paymaster posture pays, treasury-tiered 200/300/400 cap 400) — pointer only; this doc covers `enemy_ai.py`/`ai_diplomacy.py`.

**The War Council (AI-3, Stage D — `war_council.py`, the ladder's `fight` rung):**

`process_war_council` runs once per turn in `advance_turn` (after the AI-AI diplomatic phase). A
court with a live ACQUIRE design at intent price `fight` (weight ≥ 85) — **or at `coerce` (72) when the
holder cannot defend the prize: SF-LB-2 (October 3, 2026, `SCORE_FINISH_SPEC.md` §6.4), the holder plus
its guarantors at most half the asker's FREE strength (`war_council.holder_outmatched`, read once by the
weight term's +10 and the opening); the coerce road requires the restraints clear at the opening, and
under `A_CRISIS_OPENS_ONLY_WHERE_IT_CAN_DECLARE` so does the fight road** — a CLIMBED ladder (≥ 2
refusals on the serialized `diplomatic_refusals` record, or a §3.3 renege grievance which may skip
rungs; **the AI-AI design ask also fires at `coerce` while the ladder is unclimbed — a court asks before
it demands**), and passing restraints (no existing wars · treasury ≥ 500 · strength ≥ 1.25× the target
plus its guarantors · the `can_declare_war` preview · the D1 world-wide cap of **2** live
AI-initiated wars) opens a **crisis**: beat 2 fore-warns (one foregrounded crisis world-wide), the
coercive demand lands refused on the record (beat 3's AI-AI arm), and after 2 foregrounded turns
the council itself calls `declare_war` — the combat seam later finds the war live (§4.3a-1, no new
PEACE→WAR edge). A crisis that cools passes ON SCREEN with its cause named (beat 7: satisfied /
bought off / deterred / starved — pin 21). **v1 is AI-vs-AI only**: a player-targeted design
coerces through NA-5 and fights through the coalition, never here. AI instrument producers ride
the foregrounded crisis: a folds-statecraft holder buys the coveter off; one sponsor/align-
statecraft protector per turn pledges a guarantee. An AI guarantor of the target declares on the
aggressor at the declaration (`guarantee_honored`); France's own pledge produces the ward's plea
and the Stage C abandonment clock. **AI-3c**: a court with a live crisis biases P7 movement toward
its design's frontier (`get_intent_frontier` — the massing emerges from `_can_ai_move_to` stalling
corps at the border; released the turn the crisis cools).

**Third-party settlements (AI-4b, Stage D — `settlement_third_party.py`):** every live war France
is not in gets a per-turn peace attempt after 3 turns of age: the loser sues when its war score
falls through `effective_peace_threshold` (P1's own formula, extracted to one seam), terms =
purse-priced indemnity + up to 2 of the winner's design provinces (a great power's capital never
cedes; a minor's may — D2), the winner accepts through the common-peace scorer (hard stops veto;
surrender-shaped terms need no enthusiasm), and the headless ratify closes the war without ever
touching the dialogue manager. A court within 10 of its threshold asks FRANCE to broker
(`broker_peace` proposal; Accept convenes the congress at the broker margin, +10 relations with
both courts on success).

---

## TODOs and Future Work

All TODOs are tied to specific ROADMAP.md phases. Nothing is orphaned.

### Done (remove on next doc cleanup)

| Item | Status | When |
|------|--------|------|
| Undefended region capture | DONE | P4.5 |
| Enemy recruiting | DONE | Phase 6 (economy + admin phase) |
| Round-robin action distribution | DONE (partial) | `_marshals_done_this_turn` prevents monopolization |
| Defending key regions | DONE | P3.7 homeland defense + capital elevation |
| Allied coordination (basic) | DONE (partial) | P4.6/P4.75/P4.77 cross-nation (Session 63) |
| Square formation AI (P2.5) | DONE | Session 67 — cavalry threat → form square; threat gone → break square |
| Coalition trigger awareness | DONE | Live via `ai_diplomacy.py` P3 hegemony ask (since W6-10) |

### Phase 7b (Tactical Triangle)

| Item | Roadmap | Notes |
|------|---------|-------|
| Auto-bombardment + overwatch AI | Session 68 | AI SUPPORT artillery auto-bombards |

### Phase 8 (Diplomacy)

| Item | Roadmap | Notes |
|------|---------|-------|
| Full alliance coordination | Phase 8: Alliances | Britain/Prussia share intel, coordinate strategy |
| Nation surrender conditions | Phase 8: Peace Treaties | Nations sue for peace when losing |

### Phase 8.5 (Events & National Identity)

| Item | Roadmap | Notes |
|------|---------|-------|
| Strategic objectives | Phase 8.5: National Goals | Largely discharged by Nation Agendas (`docs/NATION_AGENDAS_SPEC.md`) — NA-3 target bias makes authored designs drive marshal targeting |
| LLM-enhanced decisions | Phase 8.5: Marshal Voice Tier 2 | LLM for high-drama AI moments |

### 1805 Campaign

| Item | Roadmap | Notes |
|------|---------|-------|
| AP scaling per nation | 1805: AI Enhancements for Scale | France 5, Russia 3, etc. |
| Nation-level strategy layer | 1805: Tiered Nation AI | Above-marshal resource allocation |
| AI fog of war | 1805: AI Fog of War | Softer fog, `get_visible_enemies_near()` toggle |
| Proper capital system | 1805 | Replace hardcoded capitals with region data |
| Encirclement handling | 1805 | Surrender/last stand when surrounded |
| `_are_allied()` check | 1805 | Replace hardcoded coalition assumption |
| Dynamic nation relevance | 1805 | Portugal becomes important mid-game |
| Enemy cavalry limits | 1805 | 3-turn defensive/fortified caps (same as player) |

### Post-EA

| Item | Roadmap | Notes |
|------|---------|-------|
| Deliberate flanking coordination | Post-EA: Advanced AI | Multiple marshals attack from different directions |
| Strategic retreat | Post-EA: Advanced AI | Use retreat to reposition |
| Full round-robin | Post-EA: Advanced AI | Each marshal gets 1 action, then cycle |

---

## Troubleshooting

### Common Issues

| Problem | Cause | Solution |
|---------|-------|----------|
| Turn advances too fast | Enemy actions consuming player budget | Check `is_player_action` flag in executor |
| Enemy drills with adjacent threat | Nation-aware check missing | Use `get_enemies_of_nation()` not `get_enemy_marshals()` |
| Infinite loop on wait | Free action doesn't decrement budget | Check `max_free_actions` safeguard |
| Fortified enemy attacks | Missing state check | Add `fortified` check in `_find_attack_opportunity()` |
| Region not captured | No defender to defeat | Design issue - need explicit capture action |
| Fortify→unfortify loop | P3 re-fortifies without checking cooldown | Fixed: P3 now checks `_unfortified_this_turn` + `ai_refortify_cooldown` |
| Artillery never bombards | P3 catches artillery before P4 | Fixed: Artillery exempt from P3 fortify |
| Enemy 0 actions per turn | All marshals return None from P8 | Fixed: P8 returns `wait` when refortify blocked |
| Enemy battles not in popup | Fog filter dict/string comparison | Fixed: Extract `.get("name")` from attacker/defender dicts |
| Enemy bombardment not shown | Fog filter + dialog miss bombardment type | Fixed: Check `"bombardment"` event type in both |
| Wellington attacks same fort forever | No futility tracking | Fixed: `ai_attack_futility` tracker skips fortified targets after 3+ failed attacks |
| Uxbridge permanently idle | Aggressive P8 returned wait with no enemies | Fixed: Aggressive P8 returns None (end turn early) when no adjacent enemies |
| Trust objection "Marshal None" | Alternative/compromise dicts missing marshal name | Fixed: Inject `marshal_name` before execution in `_execute_post_objection` |

### Debug Commands

```python
# Test enemy AI directly
from backend.models.world_state import WorldState
from backend.ai.enemy_ai import EnemyAI
from backend.commands.executor import CommandExecutor

world = WorldState(player_nation='France')
executor = CommandExecutor()
ai = EnemyAI(executor)
game_state = {'world': world}

# Process one nation's turn
results = ai.process_nation_turn('Britain', world, game_state)
for r in results:
    print(f"{r['ai_action']['marshal']} -> {r['ai_action']['action']}: {r['success']}")
```

### Verifying Personality Behavior

**Wellington should:**
- Prefer defensive stance
- Fortify when safe
- Only attack with 30%+ advantage
- Never attack when outnumbered

**Blucher should:**
- Prefer aggressive stance
- Attack at 70% strength ratio
- Drill when position secure
- Move toward enemies

---

## Quick Reference: AI Decision Summary

| Situation | Aggressive (Blucher) | Cautious (Wellington) |
|-----------|---------------------|----------------------|
| Enemy in range, even odds | **ATTACK** | Wait |
| Enemy in range, 30% advantage | **ATTACK** | **ATTACK** |
| Enemy in range, outnumbered | **ATTACK** (if ratio > 0.7) | Fortify |
| No enemy adjacent | Drill | Fortify |
| After drilling | Move toward enemy | Maintain position |
| Under attack | Stay aggressive | Defensive stance |
| Low morale | Keep fighting | Retreat |
| Retreat recovery | Wait | Defensive stance + wait |

---

*Last updated: July 17, 2026 (NA-3)*
*Recent additions: P3.7 homeland defense, P4.6 coordinated attack, P4.75 hostile exclusion, P4.76 co-location persistence, P4.77 cross-nation adjacency, P7.4 defensive positioning, +8% coordination estimate, artillery stagnation override, stagnation fortify fix, cautious advance fallback*

## The war plan's pass and gate (row IC, Session 4 — IC-14; SHIPS OFF)

`backend/game_logic/war_plans.py`; `SYSTEMS_REFERENCE.md` §235.5. **The seam `war_plans.the_courts_follow_a_plan` ships DOWN — built, not adopted (the measure's rule written before the data was missed; the choice is the user's). Down, nothing below runs.**

- **The pass** — `turn_manager._the_plans_night`, after the day's night and before `_process_enemy_turns`: holders settled, every planned man's lines read on one frozen board through his own court's sight, each acts once through the executor (`_strategic_execution`, `_ai_phase_nation` set).
- **The gate** — `EnemyAI._evaluate_marshal`, right after P2 critical survival: a planned man (`war_plans.planned`) whose court's capital stands returns `(None, 999)`. Above it still move him: the occupation tick, a stored intent, the ground he stands on (P-1), the limited-corps rule, a battle he is in (P0 — never a second blow on a night his orders moved him), retreat recovery (P1), the road home (P1.2), the gunner's screen, critical survival (P2).
- **Row FIGHT** (`a_planned_man_still_strikes_at_good_odds`, down): at the gate, the P4 attack rung alone, when his orders did not move him tonight.
- **The idle count** of a planned man is held at 0, so he does not lurch when his plan ends.
- **The favoured province** — `_plan_favour_set`: extra credit in `_agenda_biased_distance` for one of the court's own aims; `aim_pull_set` is untouched.
- **Arms, both down:** `each_man_has_his_own_mood` (the mood from the seed, the turn and his name; the nation's stream is still drawn and set aside), `the_enemy_hunts_a_lone_corps` (`_hunt_credit` in `_consider_strategic_move`).

## The courts' gun corps (row FUN, Session FUN-B5 — the guns, December 5–6, 2026)

Rule KEEP (`world_state.the_courts_keep_their_guns_with_the_line`, falling with the start's seam
`the_gun_corps_stand`) — the courts' side alone; the player commands his own guns (`SYSTEMS_REFERENCE.md` §247.3):

- **A gun corps never leads an attack while its line stands beside it** (`EnemyAI._engaged_guns_wait_on_their_line`)
  — the hunt of December 5 found a court's 1,813-man gun corps attacking a 12,177-man corps alone (FUNB5-1).
- **No court ships its gun corps** on a descent (the naval rung passes it over).
- **A gun corps alone beside an enemy army steps back** to its nearest foot.
- **The march** (December 6): a gun corps with no army of its line beside it takes the road to the nearest one
  within six provinces, by land (`_guns_march_to_their_army`; `GUNS_MARCH_REACH` 6, `GUNS_MARCH_ROADS` 3); one that
  stands with its line is not walked off alone by the court's other rungs (`_guns_would_leave_their_line`); one
  driven back with its army rallies WITH it (`_guns_rally_with_their_army`); and no corps of the line marches off
  leaving its guns alone (`_line_would_leave_its_guns`). Britain's guns stay in England: they are never shipped.
- **On the field** a court's commander places, masses and duels with his guns by his nature, by the same law as the
  player's marshal left to himself (`battle_field._gun_post`, `_nature_mass`); the card's choice is the player's alone.
- **Levies**: every levy selector passes a full park over (rule PARK, `gun_park_is_full`).
- Measured (`tools/_funb5_measure.py`, `tools/_funb5_depth.py`): the best hand in a court's place is worth ×1.006 its
  commander's own play (A1); a court's guns placed by its commander ×1.046 its guns left plain (A2); an able and a poor
  commander play the field alike (×1.039 and ×1.003 left on the table — D3, missed, said).
