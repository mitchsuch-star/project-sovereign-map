"""The AI drill fix (user-directed, September 27, 2026): "fix AI, be good —
we don't want them drilling when they can get attacked".

* THE DRILLING PENALTY IS READ (GR4, a pre-existing defect): `combat.py`
  cancelled the drill BEFORE `get_defense_modifier` read it, so the -25% a
  corps caught drilling suffers — printed on the report, snapshotted on the
  battle report — was never applied. Now the modifier reads the drill, then
  the drill is lost (lever `combat.DRILL_PENALTY_READ_BEFORE_THE_CLEAR`).
* THE ONE REACH PREDICATE (`enemy_ai.drill_reach_threat`): the first corps
  AT WAR with the drilling corps' court that could reach and strike it before
  the drill ends — (exposed enemy phases + 1) x its range: 3 regions for
  infantry, 6 for cavalry, 2 for an infantryman against Soult's one-day
  Drillmaster. A court at peace and a prisoner are not threats. Omniscient,
  like `_evaluate_capture_safety`.
* P4.9 DRILL TO HEAL: a debased corps (morale < 70, a real corps, the
  executor would take the order) drills where nothing can reach it — above
  P5, whose works would lock it out; it ignores P6's shock-bonus gate; it
  yields to P6.5's supply move, the AI-3c frontier and P7.4's reinforcement.
  Literals are held out (MC-V-2, the user's July 11 ruling;
  `LITERALS_DRILL_TO_HEAL`).
* P6 READS THE REACH (`AI_DRILL_READS_THE_REACH`): the shock drill asks the
  same predicate — measured, 7 of the old AI's 9 drills on the ambient board
  began within reach of a corps at war.
* THE DAY'S WORK (`DRILL_IS_THE_DAYS_WORK`) and EVERY DEFAULT LEAVES THE
  DRILL (`EVERY_DEFAULT_LEAVES_THE_DRILL`): a corps that began a drill is
  done for the phase; P8's aggressive default no longer orders a drilling
  corps a stance change the executor refuses (R1-5 guarded the cautious
  branch alone).

The four enemy_ai levers named above were retired in CODE-1 batch 4
(October 12, 2026): the rules are unconditional, and the lever-down arms
that reproduced the old AI live only in the measured-arms record
(`tools/_drill_fix_series_arms.json`, read by `TestTheMeasuredArms`).
"""
import contextlib
import io
import json
import random
from pathlib import Path

import pytest

import backend.ai.enemy_ai as EA
import backend.game_logic.combat as CB
from backend.commands.executor import CommandExecutor
from backend.game_logic.combat import CombatResolver
from backend.models.world_state import WorldState

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "godot-client" / "project-sovereign" / "assets" / "maps" / "europe_1805.json"


@contextlib.contextmanager
def _quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


@pytest.fixture
def world():
    with _quiet():
        return WorldState.from_scenario(str(MAP))


@pytest.fixture
def ai():
    return EA.EnemyAI(CommandExecutor())


def _at_distance(world, origin, k):
    for name in sorted(world.regions):
        if world.get_distance(origin, name) == k:
            return name
    raise AssertionError(f"no province {k} hops from {origin}")


def _only_threat(world, marshal, keep):
    """Every corps at war with `marshal`'s court but `keep` stands down (the
    pins are about ONE hostile corps, whatever else the board holds)."""
    for other in world.marshals.values():
        if (other.nation != marshal.nation and other.name != keep
                and world.is_at_war(marshal.nation, other.nation)):
            other.strength = 0


# ═══════════════════════════ THE DRILLING PENALTY IS READ ═════════════════════

def _battle(drilling):
    with _quiet():
        world = WorldState.from_scenario(str(MAP))
    ney, mack = world.marshals["Ney"], world.marshals["Mack"]
    ney.strength, mack.strength = 30000, 20000
    mack.drilling = mack.drilling_locked = drilling
    mack.drill_complete_turn = 5 if drilling else -1
    random.seed(7)
    with _quiet():
        result = CombatResolver().resolve_battle(ney, mack, apply_casualties=False)
    return result, mack


class TestTheDrillingPenaltyIsRead:

    def test_a_corps_caught_drilling_takes_the_printed_penalty(self):
        calm, _ = _battle(False)
        caught, _ = _battle(True)
        assert caught["drilling_penalty_triggered"].endswith("25% off his defence.")  # FUN-5 (FUN4-60, Dec 12, 2026): plain words, the figure kept
        # the defense modifier x0.75 divides into the casualty share: the
        # defender's loss is the undrilled loss / 0.75, to the man
        assert abs(caught["defender_raw_casualties"]
                   - calm["defender_raw_casualties"] / 0.75) <= 2
        assert caught["attacker_raw_casualties"] == calm["attacker_raw_casualties"]

    def test_the_drill_is_still_lost_after_the_read(self):
        _result, mack = _battle(True)
        assert (mack.drilling, mack.drilling_locked, mack.drill_complete_turn,
                mack.shock_bonus) == (False, False, -1, 0)

# ═══════════════════════════ THE ONE REACH PREDICATE ═════════════════════════

class TestTheReachPredicate:
    """Castanos (Spain, at war with Britain) at Andalusia; Moore the one
    British corps left standing, moved to a chosen distance."""

    def _place(self, world, k, cavalry=False):
        castanos, moore = world.marshals["Castanos"], world.marshals["Moore"]
        _only_threat(world, castanos, "Moore")
        moore.location = _at_distance(world, castanos.location, k)
        moore.movement_range = 2 if cavalry else 1
        return castanos, moore

    def test_infantry_reaches_three_regions(self, world):
        castanos, moore = self._place(world, 3)
        assert EA.drill_reach_threat(world, castanos) is moore
        castanos, _moore = self._place(world, 4)
        assert EA.drill_reach_threat(world, castanos) is None

    def test_cavalry_reaches_six_regions(self, world):
        castanos, moore = self._place(world, 6, cavalry=True)
        assert EA.drill_reach_threat(world, castanos) is moore
        castanos, _moore = self._place(world, 7, cavalry=True)
        assert EA.drill_reach_threat(world, castanos) is None

    def test_a_court_at_peace_is_no_threat(self, world):
        castanos = world.marshals["Castanos"]
        _only_threat(world, castanos, "")
        brunswick = world.marshals["Brunswick"]
        assert not world.is_at_war("Spain", "Prussia")
        brunswick.location = _at_distance(world, castanos.location, 1)
        assert EA.drill_reach_threat(world, castanos) is None

    def test_a_prisoner_is_no_threat(self, world):
        castanos, moore = self._place(world, 1)
        moore.captured_by = "Spain"
        assert EA.drill_reach_threat(world, castanos) is None

    def test_the_drillmaster_stands_exposed_one_phase(self, world):
        """Soult's drill completes the day it is ordered: one enemy phase,
        so an infantryman reaches two regions, not three."""
        soult, ney = world.marshals["Soult"], world.marshals["Ney"]
        assert soult.ability.get("name") == "Drillmaster of Boulogne"
        john = world.marshals["ArchdukeJohn"]
        _only_threat(world, soult, "ArchdukeJohn")
        john.location = _at_distance(world, soult.location, 3)
        assert EA.drill_reach_threat(world, soult) is None
        ney.location = soult.location
        assert EA.drill_reach_threat(world, ney) is john
        john.location = _at_distance(world, soult.location, 2)
        assert EA.drill_reach_threat(world, soult) is john


# ═══════════════════════════ P4.9 — DRILL TO HEAL ═════════════════════════════

def _heal(ai, world, name, nation):
    m = world.marshals[name]
    with _quiet():
        return ai._consider_heal_drill(
            m, nation, world, EA.get_effective_ai_personality(m, world),
            world.get_region(m.location))


class TestTheHealRung:

    @pytest.mark.parametrize("name,nation", [("Castanos", "Spain"),
                                             ("Hohenlohe", "Prussia"),
                                             ("Armfelt", "Sweden")])
    def test_a_debased_corps_out_of_reach_drills_before_it_fortifies(
            self, world, ai, name, nation):
        world.marshals[name].morale = 50
        # priority 5 is the rung it pre-empts: P5, the cautious works (its
        # first step, a stance change) — the heal answers in its place
        with _quiet():
            assert ai._evaluate_marshal(world.marshals[name], nation, world) == (
                {"marshal": name, "action": "drill"}, 5)

    def test_a_corps_within_reach_does_not_heal(self, world, ai):
        """Kutuzov at Podolia: Murat's cavalry is within six regions."""
        world.marshals["Kutuzov"].morale = 50
        assert EA.drill_reach_threat(world, world.marshals["Kutuzov"]) is not None
        assert _heal(ai, world, "Kutuzov", "Russia") is None

    def test_the_gates(self, world, ai):
        castanos = world.marshals["Castanos"]
        castanos.morale = 70
        assert _heal(ai, world, "Castanos", "Spain") is None       # not debased
        castanos.morale = 50
        castanos.strength = EA.STUB_STRENGTH_FLOOR - 1
        assert _heal(ai, world, "Castanos", "Spain") is None       # a remnant
        castanos.strength = 15000
        castanos.broken = True
        assert _heal(ai, world, "Castanos", "Spain") is None       # broken: FA-N6's limited corps
        castanos.broken = False
        castanos.fortified = True
        assert _heal(ai, world, "Castanos", "Spain") is None       # the executor refuses
        castanos.fortified = False
        assert _heal(ai, world, "Castanos", "Spain") == {"marshal": "Castanos", "action": "drill"}

    def test_the_heal_ignores_the_shock_bonus(self, world, ai):
        """P6 refuses a corps that holds a shock bonus — which only an attack
        clears, so a corps at peace would heal once. The heal heals again."""
        castanos = world.marshals["Castanos"]
        castanos.morale, castanos.shock_bonus = 60, 2
        assert _heal(ai, world, "Castanos", "Spain") == {"marshal": "Castanos", "action": "drill"}

    def test_a_literal_is_held_out_by_the_standing_ruling(self, world, ai, monkeypatch):
        """AIDR-D1 DECIDED September 28, 2026 (SR-5a session; the user
        delegated it: "make a decision — remember Mack sucked"): held out.
        The literal's rot in place is the character MC-V-2 authored."""
        assert EA.LITERALS_DRILL_TO_HEAL is False
        armfelt = world.marshals["Armfelt"]
        armfelt.morale, armfelt.personality = 50, "literal"
        assert EA.get_effective_ai_personality(armfelt, world) == "literal"
        assert _heal(ai, world, "Armfelt", "Sweden") is None
        monkeypatch.setattr(EA, "LITERALS_DRILL_TO_HEAL", True)
        assert _heal(ai, world, "Armfelt", "Sweden") == {"marshal": "Armfelt", "action": "drill"}

    @pytest.mark.parametrize("duty", ["_supply_pressure_move",
                                      "_find_defensive_reinforcement_position"])
    def test_it_yields_to_a_more_pressing_duty(self, world, ai, monkeypatch, duty):
        world.marshals["Castanos"].morale = 50
        monkeypatch.setattr(type(ai), duty,
                            lambda self, *a, **k: {"marshal": "Castanos", "action": "move"})
        assert _heal(ai, world, "Castanos", "Spain") is None

    def test_it_yields_to_the_war_intent_frontier(self, world, ai, monkeypatch):
        import backend.game_logic.war_council as WC
        world.marshals["Castanos"].morale = 50
        monkeypatch.setattr(WC, "get_intent_frontier",
                            lambda w, n: {"Portugal"} if n == "Spain" else set())
        assert _heal(ai, world, "Castanos", "Spain") is None


# ═══════════════════════════ P6 READS THE REACH ═══════════════════════════════

class TestTheShockDrillReadsTheReach:

    def test_no_shock_drill_within_reach(self, world, ai):
        """Moore two regions from Castanos — not adjacent, so the old fog
        check passed, yet he can march and strike before the drill ends.
        Out of reach (four regions), the same corps drills."""
        castanos, moore = world.marshals["Castanos"], world.marshals["Moore"]
        castanos.personality = "aggressive"
        _only_threat(world, castanos, "Moore")
        moore.location = _at_distance(world, castanos.location, 2)
        with _quiet():
            assert ai._consider_drill(castanos, world) is None
        moore.location = _at_distance(world, castanos.location, 4)
        with _quiet():
            assert ai._consider_drill(castanos, world) == {"marshal": "Castanos", "action": "drill"}


# ═══════════════════════════ THE DAY'S WORK / EVERY DEFAULT ═══════════════════

def _spain_phase():
    with _quiet():
        world = WorldState.from_scenario(str(MAP))
        world.marshals["Castanos"].morale = 50
        ai = EA.EnemyAI(CommandExecutor())
        results = ai.process_nation_turn("Spain", world, {"world": world})
    return world, ai, [r["ai_action"] for r in results if isinstance(r, dict) and r.get("ai_action")]


class TestTheDaysWork:

    def test_a_corps_that_began_a_drill_is_done_for_the_phase(self):
        world, ai, actions = _spain_phase()
        assert actions == [{"marshal": "Castanos", "action": "drill"}]
        assert world.marshals["Castanos"].drilling is True
        assert "Castanos" in ai._marshals_done_this_turn


class TestEveryDefaultLeavesTheDrill:

    def test_the_aggressive_default_orders_a_drilling_corps_nothing(self, world, ai):
        from backend.models.marshal import Stance
        castanos = world.marshals["Castanos"]
        castanos.personality = "aggressive"
        castanos.drilling, castanos.drilling_locked = True, True
        castanos.stance = Stance.NEUTRAL
        with _quiet():
            assert ai._get_default_action(castanos, world) == {"marshal": "Castanos", "action": "wait"}
        # the positive control: the same corps, not drilling, is ordered the
        # aggressive stance the default exists to buy
        castanos.drilling, castanos.drilling_locked = False, False
        with _quiet():
            assert ai._get_default_action(castanos, world) == {
                "marshal": "Castanos", "action": "stance_change", "target": "aggressive"}


# ═══════════════════════════ THE MEASURED ACCEPTANCE ══════════════════════════

class TestTheMeasuredArms:
    """`tools/_drill_fix_series_arms.py` — every lever set in the child, the
    recorded ambient board, every AI drill counted with the nearest corps at
    war with its court."""

    @pytest.fixture(scope="class")
    def arms(self):
        return json.loads((ROOT / "tools" / "_drill_fix_series_arms.json").read_text(encoding="utf-8"))

    def test_every_lever_down_reproduces_the_prior_series(self, arms):
        assert arms["arms"]["0"]["series"] == arms["recorded"]

    def test_the_old_ai_drilled_within_reach_and_the_fix_never_does(self, arms):
        assert arms["arms"]["0"]["drillfix"]["within_reach"] >= 1
        assert arms["arms"]["1"]["drillfix"]["within_reach"] == 0

    def test_the_heal_and_the_penalty_alone_leave_the_series_unmoved(self, arms):
        """The recorded SERIES only: the heal alone still changes the board
        (France 2 provinces at turn 40 on arm H, 3 on arm 0)."""
        for lever in ("H", "C"):
            assert arms["arms"][lever]["series"] == arms["recorded"], lever

    def test_the_shipped_series_is_the_fix(self, arms):
        """RE-SEATED by SR-5a "The chest" (September 28, 2026): the series
        was re-recorded once more, for the ruled balance package. The drill
        fix's arm 1 is now the prior record SR-5a's arm 0 (the pre-slice
        scenario, every lever down) reproduces byte for byte; SR-5a's arm 1
        is the standing series (`tools/_sr5a_series_arms.json`)."""
        from tests.test_ai_intent_threat_migration import BASELINE_SERIES, SERIES_BEFORE_THE_BENCH
        drill = arms
        # RE-SEATED by SR-5a "The chest" (September 28, 2026): one more link —
        # the drill fix's arm 1 is the prior record SR-5a's arm 0 (the
        # pre-slice scenario, every lever down) reproduces byte for byte, and
        # SR-5a's arm 1 (the ruled balance package) is the standing series.
        sr5a = json.loads((ROOT / "tools" / "_sr5a_series_arms.json").read_text(
            encoding="utf-8"))
        assert drill["arms"]["1"]["series"] == sr5a["recorded"]
        assert sr5a["arms"]["0"]["series"] == sr5a["recorded"]
        # RE-SEATED by Score Finish Step 3 "Europe acts without France" (October
        # 2, 2026): one more link — SR-5a's arm 1 is the prior record Step 3's
        # arm 0 (every Step-3 lever down in the child) reproduces byte for
        # byte, and Step 3's ALL arm (the shipped tree) is the standing series
        # (`tools/_step3_series_arms_final.json`, fifteen arms).
        step3 = json.loads((ROOT / "tools" / "_step3_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert sr5a["arms"]["1"]["series"] == step3["prior"]
        assert step3["arms"]["0"]["series"] == step3["prior"]
        # RE-SEATED by SR-7d "The Doctrines" (October 3, 2026): one more link —
        # Step 3's ALL arm is the prior record SR-7d's arm 0 (every doctrine
        # lever down in the child) reproduces byte for byte, and SR-7d's ALL
        # arm (the shipped tree: the five doctrines, the cures, the rung that
        # saves for the Staff) is the standing series
        # (`tools/_sr7d_series_arms_final.json`, nine arms).
        sr7d = json.loads((ROOT / "tools" / "_sr7d_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert step3["arms"]["ALL"]["series"] == sr7d["prior"]
        assert sr7d["arms"]["0"]["series"] == sr7d["prior"]
        # RE-SEATED by SF-LB-2 "The Defenceless Prize" (October 3, 2026): one
        # more link — SR-7d's ALL arm is the prior record SF-LB-2's arm 0
        # (every SF-LB-2 lever down in the child) reproduces byte for byte,
        # and SF-LB-2's ALL arm (the shipped tree: Prussia takes Hanover) is
        # the standing series (`tools/_sf_lb2_series_arms_final.json`, ten
        # arms).
        sflb2 = json.loads((ROOT / "tools" / "_sf_lb2_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert sr7d["arms"]["ALL"]["series"] == sflb2["prior"]
        assert sflb2["arms"]["0"]["series"] == sflb2["prior"]
        # RE-SEATED by SF-LB-2b "The Chest the Council Can Spend" (October 3,
        # 2026): one more link — SF-LB-2's ALL arm is the prior record
        # SF-LB-2b's arm 0 (the one lever down in the child) reproduces byte
        # for byte, and SF-LB-2b's ALL arm (the shipped tree: the crisis opens
        # on the ladder's turn) is the standing series
        # (`tools/_sf_lb2b_series_arms_final.json`, two arms).
        sflb2b = json.loads((ROOT / "tools" / "_sf_lb2b_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert sflb2["arms"]["ALL"]["series"] == sflb2b["prior"]
        assert sflb2b["arms"]["0"]["series"] == sflb2b["prior"]
        # RE-SEATED by VD-C "The Contingent" (October 3, 2026): one more link
        # — SF-LB-2b's ALL arm is the prior record VD-C's arm 0 (every lever
        # down and the deck entry stripped in the child) reproduces byte for
        # byte, and VD-C's ALL arm (the shipped tree: the boot satellites send
        # their contingents) is the standing series
        # (`tools/_vdc_series_arms_final.json`, eighteen arms).
        vdc = json.loads((ROOT / "tools" / "_vdc_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert sflb2b["arms"]["ALL"]["series"] == vdc["prior"]
        assert vdc["arms"]["0"]["series"] == vdc["prior"]
        # RE-SEATED by §6 row 16 "the coordination is read on the field"
        # (October 4, 2026): one more link — VD-C's ALL arm is the prior
        # record the field read's arm 0 (both levers down in the child)
        # reproduces byte for byte, and its ALL arm (the shipped tree) is the
        # standing series (`tools/_coord_field_series_arms_final.json`).
        coord = json.loads((ROOT / "tools" / "_coord_field_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert vdc["arms"]["ALL"]["series"] == coord["prior"]
        assert coord["arms"]["0"]["series"] == coord["prior"]
        # RE-SEATED by the economy audit (October 5, 2026): one more link —
        # the field read's ALL arm is the prior record the audit's arm 0
        # (all fourteen levers down in the child) reproduces byte for byte,
        # and its ALL arm (the shipped tree) is the standing series
        # (`tools/_econ_audit_series_arms_final.json`, sixteen arms).
        econ = json.loads((ROOT / "tools" / "_econ_audit_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert coord["arms"]["ALL"]["series"] == econ["prior"]
        assert econ["arms"]["0"]["series"] == econ["prior"]
        # RE-SEATED by the economy gate (October 5, 2026): one more link —
        # the audit's ALL arm is the prior record the gate's arm 0 (all ten
        # levers down in the child) reproduces byte for byte, and its ALL arm
        # (the shipped tree) is the standing series
        # (`tools/_econ_gate_series_arms_final.json`, twelve arms).
        gate = json.loads((ROOT / "tools" / "_econ_gate_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert econ["arms"]["ALL"]["series"] == gate["prior"]
        assert gate["arms"]["0"]["series"] == gate["prior"]
        # RE-SEATED by DDB-X3 (Pre-Deploy S13b part 3, October 15, 2026):
        # one more link — the gate's ALL arm is the prior the DD-B record's
        # arm 0 reproduces byte for byte, and its ALL arm (the shipped
        # tree, the AI's retreat onto an ally's soil) is the standing series
        # (`tools/_ddb_s13b_series_arms_final.json`).
        ddb = json.loads((ROOT / "tools" / "_ddb_s13b_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert gate["arms"]["ALL"]["series"] == ddb["prior"]
        assert ddb["arms"]["0"]["series"] == ddb["prior"]
        # RE-SEATED by PC-R7 (ii) part 3 "the bond" (Pre-Deploy S14 part 3,
        # October 20, 2026): one more link — the DD-B record's ALL arm is the
        # prior the bond's arm 0 (every bond rule down in the child)
        # reproduces byte for byte (the parts between were byte-identical),
        # and its ALL arm (the shipped tree: Britain binds Austria at turn 10)
        # is the standing series (`tools/_pc_s14p3_series_arms_final.json`).
        bond = json.loads((ROOT / "tools" / "_pc_s14p3_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert ddb["arms"]["ALL"]["series"] == bond["prior"]
        assert bond["arms"]["0"]["series"] == bond["prior"]
        assert SERIES_BEFORE_THE_BENCH == bond["arms"]["ALL"]["series"]
        # SF-RR4 (October 21, 2026): one more link — the bond record's ALL
        # arm is the prior the SF-RR4 arm 0 (every rule down in the child)
        # reproduces byte for byte, and its ALL arm (the bench and the
        # backtrack veto) is the standing series.
        rr4 = json.loads((ROOT / "tools" / "_sf_rr4_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert rr4["prior"] == bond["arms"]["ALL"]["series"]
        assert rr4["arms"]["0"]["series"] == rr4["prior"]
        # S14f p3 (October 25, 2026): SF-RR4's ALL was the standing series until
        # S14E-D12 moved it — the link reads the series before the defender's
        # muster (`SERIES_BEFORE_THE_DEFENDERS_MUSTER`), and the p3 record's
        # all-down control reproduces it byte for byte.
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_THE_DEFENDERS_MUSTER
        assert SERIES_BEFORE_THE_DEFENDERS_MUSTER == rr4["arms"]["ALL"]["series"]
        p3 = json.loads((ROOT / "tools" / "_s14f_p3_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert p3["prior"] == rr4["arms"]["ALL"]["series"] == p3["arms"]["ALL"]["series"]
        # The October 27, 2026 enemy-AI sweep: the p3 record's arm "0" (the
        # standing series until the sweep) is the prior the sweep's arm 0
        # (every seam's HEAD body swapped back in) reproduces byte for byte,
        # and the sweep's ALL arm is the standing series
        # (`tools/_oct27_series_arms_final.json`).
        oct27 = json.loads((ROOT / "tools" / "_oct27_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert p3["arms"]["0"]["series"] == oct27["prior"]
        assert oct27["arms"]["0"]["series"] == oct27["prior"]
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_THE_RULINGS
        assert SERIES_BEFORE_THE_RULINGS == oct27["arms"]["ALL"]["series"]
        # S14i part 1 (October 27, 2026): the sweep's ALL is the prior the
        # rulings' arm 0 (OCT27-D1 … D7 held down) reproduces byte for byte,
        # and the rulings' ALL is the standing series
        # (`tools/_s14i_p1_series_arms_final.json`).
        s14i = json.loads((ROOT / "tools" / "_s14i_p1_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert s14i["prior"] == oct27["arms"]["ALL"]["series"]
        assert s14i["arms"]["0"]["series"] == s14i["prior"]
        # S14i part 2 (October 27, 2026): part 1's ALL is the prior the
        # rulings' arm 0 (OCT27-D8 … D13 held down) reproduces byte for byte,
        # and part 2's ALL is the standing series
        # (`tools/_s14i_p2_series_arms_final.json`).
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_PART_2
        assert SERIES_BEFORE_PART_2 == s14i["arms"]["ALL"]["series"]
        s14i2 = json.loads((ROOT / "tools" / "_s14i_p2_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert s14i2["prior"] == s14i["arms"]["ALL"]["series"]
        assert s14i2["arms"]["0"]["series"] == s14i2["prior"]
        # S14j (the economy rebalance, October 27, 2026): S14i part 2's ALL is
        # the prior the rebalance's arm 0 (J1 … J3 held down) reproduces byte
        # for byte, and the rebalance's ALL is the standing series
        # (`tools/_s14j_series_arms_final.json`).
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_S14J
        assert SERIES_BEFORE_S14J == s14i2["arms"]["ALL"]["series"]
        s14j = json.loads((ROOT / "tools" / "_s14j_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert s14j["prior"] == s14i2["arms"]["ALL"]["series"]
        assert s14j["arms"]["0"]["series"] == s14j["prior"]
        # S14k part 1 (the courts take the field, October 28, 2026): S14j's
        # ALL is the prior the slice's arm 0 (K1 … K5 held down) reproduces
        # byte for byte, and part 1's ALL is the standing series
        # (`tools/_s14k_p1_series_arms_final.json`).
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_S14K
        assert SERIES_BEFORE_S14K == s14j["arms"]["ALL"]["series"]
        s14k = json.loads((ROOT / "tools" / "_s14k_p1_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert s14k["prior"] == s14j["arms"]["ALL"]["series"]
        assert s14k["arms"]["0"]["series"] == s14k["prior"]
        # S14k part 2 (the courts' goals, October 28, 2026): part 1's ALL is
        # the prior part 2's arm 0 (G1 … G3 held down) reproduces byte for
        # byte, and part 2's ALL is the standing series
        # (`tools/_s14k_p2_series_arms_final.json`).
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_S14K_PART_2
        assert SERIES_BEFORE_S14K_PART_2 == s14k["arms"]["ALL"]["series"]
        s14k2 = json.loads((ROOT / "tools" / "_s14k_p2_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert s14k2["prior"] == s14k["arms"]["ALL"]["series"]
        assert s14k2["arms"]["0"]["series"] == s14k2["prior"]
        # RE-H (the Haiti letter, November 1, 2026): part 2's ALL is RE-3's
        # standing series (`SERIES_BEFORE_RE_H`). H0 delivered the fourth
        # letter on the passive board (it lapses at T9 — Holland's rebellion a
        # turn forward), the squadron landing moved nothing there (nothing
        # sails on a passive France). The affairs rig's committed record is
        # the squadron landing's: its prior is H0's standing series; its AF0
        # arm (`deliver_due` down — no letter) and its arm 0 (every seam down)
        # reproduce RE-3's series byte for byte — the letter's own
        # attribution; its AFH / AFS arms (the squadron's seams down) and its
        # ALL arm are RE-H's standing series. The record is kept at
        # `tools/_affairs_series_arms_reh.json` since RE-6 re-recorded the
        # standing `_final` (below).
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_RE_6, SERIES_BEFORE_RE_H
        assert SERIES_BEFORE_RE_H == s14k2["arms"]["ALL"]["series"]
        reh = json.loads((ROOT / "tools" / "_affairs_series_arms_reh.json").read_text(
            encoding="utf-8"))
        assert reh["arms"]["AF0"]["series"] == reh["arms"]["0"]["series"] == SERIES_BEFORE_RE_H
        assert reh["prior"] == reh["arms"]["ALL"]["series"] == SERIES_BEFORE_RE_6
        assert reh["arms"]["AFH"]["series"] == reh["arms"]["AFS"]["series"] == SERIES_BEFORE_RE_6
        # RE-6 (the Edicts, November 2, 2026 — the courts' rung ARMED by the
        # user's word, "Flip it on"; `RECURRING_EVENTS_SPEC.md` §25.6): RE-H's
        # series is RE-6's prior. The rig's committed record is the flip's:
        # its AFE arm (the courts' rung down — the letters alone) reproduces
        # the prior byte for byte; its arm 0 (every seam down) RE-3's series;
        # its AF0 arm (no letter delivered, the courts decreeing) and its ALL
        # arm are the standing series, diverging at [10] — the courts'
        # decrees alone move the ambient board (the attribution block in
        # test_ai_intent_threat_migration.py); the squadron's seams down
        # (AFH / AFS) change nothing on a passive France.
        re6 = json.loads((ROOT / "tools" / "_affairs_series_arms_final.json").read_text(
            encoding="utf-8"))
        assert re6["prior"] == re6["arms"]["AFE"]["series"] == SERIES_BEFORE_RE_6
        assert re6["arms"]["0"]["series"] == SERIES_BEFORE_RE_H
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_AU
        assert re6["arms"]["AF0"]["series"] == re6["arms"]["ALL"]["series"] == SERIES_BEFORE_AU
        assert re6["arms"]["AFH"]["series"] == re6["arms"]["AFS"]["series"] == SERIES_BEFORE_AU
        assert re6["arms"]["ALL"]["first_divergence_vs_prior"] == 10
        assert re6["arms"]["ALL"]["reach"]["counts"]["edicts_granted"] > 0
        assert re6["arms"]["AFE"]["reach"]["counts"]["edicts_granted"] == 0
        # AU-4 part 1 (November 5, 2026 — AU-19 at its head, the user's "Fix at
        # AU-4's head"; `AUTHORITY_CURRENCY_SPEC.md` §6.7): RE-6's series is AU's
        # prior (`SERIES_BEFORE_AU`). The standing rig's committed record is AU-4
        # part 1's: its arm 0 (every AU seam down) and AUF (a capital lost by any
        # loser at it — the old rule) reproduce the prior byte for byte; ALL is the
        # standing series, diverging at [22] (France keeps its standing through the
        # opening); the courts forced up (AUC+) diverge at [10], parked. That
        # record is kept beside the flip's: `tools/_standing_series_arms_au4_part1.json`.
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_THE_COURTS
        au = json.loads((ROOT / "tools" / "_standing_series_arms_au4_part1.json").read_text(encoding="utf-8"))
        assert au["prior"] == au["arms"]["0"]["series"] == au["arms"]["AUF"]["series"] == SERIES_BEFORE_AU
        assert au["arms"]["ALL"]["series"] == SERIES_BEFORE_THE_COURTS
        assert au["arms"]["ALL"]["first_divergence_vs_prior"] == 22
        assert au["arms"]["AUC+"]["first_divergence_vs_prior"] == 10
        # The courts' flip (November 6, 2026 — the user's "Flip, flat grip";
        # `AUTHORITY_CURRENCY_SPEC.md` §6.8): the committed record is the flip's —
        # its prior AU-4 part 1's series, which AUC (the courts held down)
        # reproduces; arm 0 is RE-6's; AUD (AU-20 held down — the courts' Decree
        # paid in gold) is the series part 1's AUC+ measured; ALL is the shipped
        # series, at [16]
        # (T0-E/F/G, November 7, 2026: the flip's ALL is the live series no
        # longer — the constant moved on, the flip record stays the flip's;
        # its series is kept as SERIES_BEFORE_T0EFG. T0-H, the same day: the
        # chain re-ran the rig on the final tree, so the flip's RECORD is
        # kept too — `tools/_standing_series_arms_flip.json` — and these
        # clauses read the kept file; the fresh final closes the chain below.)
        from tests.test_ai_intent_threat_migration import (
            SERIES_BEFORE_T0EFG, SERIES_BEFORE_T3_3)
        flip = json.loads((ROOT / "tools" / "_standing_series_arms_flip.json").read_text(encoding="utf-8"))
        assert flip["prior"] == flip["arms"]["AUC"]["series"] == SERIES_BEFORE_THE_COURTS
        assert flip["arms"]["0"]["series"] == SERIES_BEFORE_AU
        assert flip["arms"]["AUD"]["series"] == au["arms"]["AUC+"]["series"]
        assert flip["arms"]["ALL"]["series"] == SERIES_BEFORE_T0EFG
        assert flip["arms"]["ALL"]["first_divergence_vs_prior"] == 16
        # S15's head, RE3-6 (November 6, 2026 — the user's "Ask him; loyalty
        # pays"; `EVENTS_SPEC.md` §18, `SYSTEMS_REFERENCE.md` §177.2): the affairs
        # rig re-run to its OWN record (RE-6's above stays RE-6's). The Crown's
        # seam AFR (`moments.crown_asks_a_vassal`) moves nothing on the passive
        # board — no road is proclaimed, so the Crown's premise is never asked
        # (`crown_reads` 0) — and ALL, AFR and every arm with the courts' rung up
        # reproduce the shipped series byte for byte; arm 0 and AFE (the rung
        # down) diverge at [10], the Edicts' known move. S15H-2 found here: the
        # rig's `grant_edict` shim had kept a fixed arity since AU-3a gave the
        # grant its `currency`, the TypeError was swallowed in the courts' admin
        # step, and the rig's board decreed nothing (`edicts_granted` 0 on every
        # arm, ALL diverging at [16] from a series the pin itself reproduces) —
        # every shim passes through whatever the caller passes now.
        # (T0-E/F/G, November 7, 2026: S15's head recorded against the
        # flip-era constant — its prior and arms read SERIES_BEFORE_T0EFG now.)
        s15 = json.loads((ROOT / "tools" / "_affairs_series_arms_s15_head.json").read_text(encoding="utf-8"))
        assert s15["prior"] == SERIES_BEFORE_T0EFG
        for arm in ("ALL", "AFR", "AF0", "AFB", "AFP", "AFN", "AFA", "AFH", "AFS"):
            assert s15["arms"][arm]["series"] == SERIES_BEFORE_T0EFG, arm
            assert s15["arms"][arm]["first_divergence_vs_prior"] is None, arm
        assert s15["arms"]["0"]["first_divergence_vs_prior"] == s15["arms"]["AFE"]["first_divergence_vs_prior"] == 10
        assert s15["arms"]["ALL"]["reach"]["counts"]["edicts_granted"] > 0
        # T0-E/F/G (November 7, 2026 — the sibling sweep, the eclipse brew,
        # the Staff and the Edicts; `SYSTEMS_REFERENCE.md` §182): the rig
        # `tools/_t0efg_series_arms.py` holds each of the seven fix seams
        # down on its own arm. Arm 0 (every fix down) AND T0G-EDS (the
        # edicts' hold alone down) reproduce the prior byte for byte — the
        # mover is GR-15 alone; ALL is the shipped series at [19]. The
        # reach proves the quiet fixes were CONSULTED: the reachability
        # guard read 226 times with 179 UNREACHABLE verdicts (the GR-47
        # band opened), 26 asks rested, the brakes read on every evaluation
        # — and the brew gate never read (the Third Coalition is active
        # from boot, so the historical loop never brews).
        t0 = json.loads((ROOT / "tools" / "_t0efg_series_arms_final.json").read_text(encoding="utf-8"))
        assert t0["prior"] == SERIES_BEFORE_T0EFG
        assert t0["arms"]["0"]["series"] == t0["arms"]["T0G-EDS"]["series"] == SERIES_BEFORE_T0EFG
        # Re-linked by T3-3 (November 8, 2026): the T0-EFG record's ALL
        # was the standing series in its day — T3-3's prior now.
        assert t0["arms"]["ALL"]["series"] == SERIES_BEFORE_T3_3
        assert t0["arms"]["ALL"]["first_divergence_vs_prior"] == 19
        for arm in ("T0E-P39", "T0E-STM", "T0E-DSP", "T0F-BRW", "T0F-ASK", "T0G-RCH"):
            assert t0["arms"][arm]["first_divergence_vs_prior"] == 19, arm
        _all = t0["arms"]["ALL"]["reach"]["counts"]
        assert _all["reach_guard_reads"] > 0 and _all["staff_unreachable"] > 0
        assert _all["asks_rested"] > 0 and _all["storm_reads"] > 0
        assert _all["desperation_reads"] > 0 and _all["edict_save_reads"] > 0
        assert _all["brew_gate_reads"] == 0, "the historical loop never brews"
        assert t0["arms"]["T0F-ASK"]["reach"]["counts"]["asks_rested"] == 0
        assert t0["arms"]["T0G-RCH"]["reach"]["counts"]["staff_unreachable"] == 0
        assert s15["arms"]["AFE"]["reach"]["counts"]["edicts_granted"] == 0
        assert all(s15["arms"][a]["reach"]["counts"]["crown_reads"] == 0 for a in s15["arms"])
        # T0-H (November 7, 2026): the chain's closing self-check — the
        # standing rig re-run on the FINAL tree. Its prior is HEAD's
        # re-pinned constant and its ALL arm reproduces it BYTE FOR BYTE
        # (divergence None): nothing drifted between T0-E/F/G's re-pin and
        # the re-record. The AU arms carry the final tree's own baselines
        # now (arm 0 at [22], AUC and AUY at [17], AUD at [10]) — their
        # flip-era attributions live in the KEPT record above. AUB stays
        # byte-identical to ALL: the books change no figure on this tree
        # either, AU-1's law standing.
        # (Re-linked by T3-3, November 8, 2026: T0-H's fresh rig recorded
        # the standing series of its day — T3-3's prior now.)
        fresh = json.loads((ROOT / "tools" / "_standing_series_arms_final.json").read_text(encoding="utf-8"))
        assert fresh["prior"] == SERIES_BEFORE_T3_3
        assert fresh["arms"]["ALL"]["series"] == SERIES_BEFORE_T3_3
        assert fresh["arms"]["ALL"]["first_divergence_vs_prior"] is None
        assert fresh["arms"]["AUB"]["first_divergence_vs_prior"] is None
        # T3-3 (November 8, 2026 — the leash and its conduct rule; the
        # Tier-3 gate record AI_INTENT_SPEC.md §13.2 R4;
        # `SYSTEMS_REFERENCE.md` §195): the rig `tools/_t3_3_series_arms.py`
        # holds each seam down on its own arm. Arm 0 (both down) and the
        # CONDUCT-down arm reproduce the prior byte for byte; the
        # LEASH-down arm IS the shipped series — THE MOVER IS THE CONDUCT
        # RULE ALONE, the leash consulted and inert on this loop (the boot
        # pull equals the design). The reach proves both were read.
        t33 = json.loads((ROOT / "tools" / "_t3_3_series_arms_final.json").read_text(encoding="utf-8"))
        assert t33["prior"] == SERIES_BEFORE_T3_3
        assert t33["arms"]["0"]["series"] == t33["arms"]["CONDUCT"]["series"] == SERIES_BEFORE_T3_3
        # Re-linked by T4-1 (November 9, 2026): the T3-3 record's shipped
        # series was the standing series in its day — T4-1's prior now.
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_T4_1
        assert t33["arms"]["LEASH"]["series"] == t33["arms"]["ALL"]["series"] == SERIES_BEFORE_T4_1
        assert t33["arms"]["ALL"]["first_divergence_vs_prior"] == 10
        _t33 = t33["arms"]["ALL"]["reach"]["counts"]
        assert _t33["leash_reads"] > 0 and _t33["annexations_refused"] > 0
        assert t33["arms"]["0"]["reach"]["counts"]["annexations_refused"] == 0
        assert t33["arms"]["CONDUCT"]["reach"]["counts"]["annexations_refused"] == 0
        # T4-1 (November 9, 2026 — the Alarm of Europe; the Tier-4 gate record
        # DYNAMISM_SPEC.md §3c; `SYSTEMS_REFERENCE.md` §199): the rig
        # `tools/_t4_1_series_arms.py` holds each seam down on its own arm.
        # Arm 0 (both down) and the WRITE-down arm reproduce the prior byte
        # for byte; the RUNG-down arm IS the shipped series — THE MOVER IS
        # THE WRITE ALONE, the rung consulted and pledging nothing on this
        # loop. The reach proves both were read and the write bit.
        t41 = json.loads((ROOT / "tools" / "_t4_1_series_arms_final.json").read_text(encoding="utf-8"))
        assert t41["prior"] == SERIES_BEFORE_T4_1
        assert t41["arms"]["0"]["series"] == t41["arms"]["WRITE"]["series"] == SERIES_BEFORE_T4_1
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_T4_2
        assert t41["arms"]["RUNG"]["series"] == t41["arms"]["ALL"]["series"] == SERIES_BEFORE_T4_2
        assert t41["arms"]["ALL"]["first_divergence_vs_prior"] == 26
        _t41 = t41["arms"]["ALL"]["reach"]["counts"]
        assert _t41["alarms_written"] > 0 and _t41["rung_reads"] > 0
        assert _t41["guarantees_pledged"] == 0, "the rung pledges nothing on this loop"
        assert t41["arms"]["0"]["reach"]["counts"]["alarms_written"] == 0
        assert t41["arms"]["WRITE"]["reach"]["counts"]["alarms_written"] == 0
        # T4-2 (November 9, 2026 — "sign at the last"; DYNAMISM_SPEC.md §3c
        # G5; `SYSTEMS_REFERENCE.md` §200): the rig
        # `tools/_t4_2_series_arms.py` holds the one seam down on arm 0,
        # which reproduces the prior byte for byte; the seam up IS the
        # shipped series. The reach proves the question was asked on both
        # arms (two last provinces fall on this loop) and answered ONCE:
        # Bavaria signs, the Kingdom of Italy still falls.
        t42 = json.loads((ROOT / "tools" / "_t4_2_series_arms_final.json").read_text(encoding="utf-8"))
        assert t42["prior"] == SERIES_BEFORE_T4_2
        assert t42["arms"]["0"]["series"] == SERIES_BEFORE_T4_2
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_BA6
        assert t42["arms"]["ALL"]["series"] == SERIES_BEFORE_BA6
        assert t42["arms"]["ALL"]["first_divergence_vs_prior"] == 8
        for _arm in ("0", "ALL"):
            assert t42["arms"][_arm]["reach"]["counts"]["last_provinces"] == 2
        assert t42["arms"]["0"]["reach"]["counts"]["signed"] == 0
        assert t42["arms"]["ALL"]["reach"]["counts"]["signed"] == 1
        assert t42["arms"]["ALL"]["reach"]["signed"][0][:2] == [5, "Bavaria"]
        # Re-pinned by row BA's session BA-6 and row MC (November 17, 2026;
        # `tools/_ba6_series_arms.py` → `tools/_ba6_series_arms_final.json`):
        # arm 0 (every row of `tests/_ba6_seams.py` down) reproduces T4-2's
        # series byte for byte; the shipped tree IS the live BASELINE_SERIES;
        # the movers are MCSEEDS ([12]), MCBONDS ([16]) and WS ([17]).
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_OC
        ba6 = json.loads((ROOT / "tools" / "_ba6_series_arms_final.json").read_text(encoding="utf-8"))
        assert ba6["prior"] == ba6["arms"]["0"]["series"] == SERIES_BEFORE_BA6
        assert ba6["arms"]["ALL"]["series"] == SERIES_BEFORE_OC
        assert ba6["arms"]["ALL"]["first_divergence_vs_prior"] == 12
        assert {arm: ba6["arms"][arm]["first_divergence_vs_prior"] for arm in ba6["arms"]
                if arm.startswith("+")} == {"+TELL": None, "+MC0": None, "+MCBOOK": None,
                                            "+MCSEEDS": 12, "+MCBONDS": 16, "+GRD": None,
                                            "+WS": 17, "+MCRANK": None, "+PEACE": None,
                                            "+SILENCE": None}
        # Re-pinned by row OC (November 18, 2026; `tools/_oc_series_arms.py` →
        # `tools/_oc_series_arms_final.json`): arm 0 (every row of `tests/_oc_seams.py`
        # down) reproduces BA-6's series byte for byte; the shipped tree IS the live
        # BASELINE_SERIES; the movers are CURE, CHEAP, STAFF and SAVE.
        oc = json.loads((ROOT / "tools" / "_oc_series_arms_final.json").read_text(encoding="utf-8"))
        assert oc["prior"] == oc["arms"]["0"]["series"] == SERIES_BEFORE_OC
        # Re-pinned by row IC, Session 4b, continued (November 23, 2026 — the
        # war plans fixed and switched on, "Switch them on";
        # `tools/_ic4_series_arms.py` → `tools/_ic4b_fix_series_arms_2026_11_23.json`):
        # arm 0 (every row of `tests/_ic4_seams.py` down) reproduces row OC's
        # series byte for byte; the plans-up arm (+PLAN) IS the live
        # BASELINE_SERIES, first moving at [9].
        from tests.test_ai_intent_threat_migration import SERIES_BEFORE_IC4B
        assert oc["arms"]["ALL"]["series"] == SERIES_BEFORE_IC4B
        ic4b = json.loads((ROOT / "tools" / "_ic4b_fix_series_arms_2026_11_23.json").read_text(encoding="utf-8"))
        assert ic4b["prior"] == ic4b["arms"]["0"]["series"] == SERIES_BEFORE_IC4B
        assert ic4b["arms"]["+PLAN"]["series"] == BASELINE_SERIES
        assert ic4b["arms"]["+PLAN"]["first_divergence_vs_prior"] == 9
        assert oc["arms"]["ALL"]["first_divergence_vs_prior"] == 10
        assert {arm: oc["arms"][arm]["first_divergence_vs_prior"] for arm in oc["arms"]
                if arm.startswith("+")} == {"+LETTER": None, "+ARREARS": None, "+RESTLESS": None, "+CURE": 9, "+STAFF": 17, "+SAVE": 22, "+USED": None, "+CHEAP": 10}
        assert all(n > 0 for n in oc["arms"]["0"]["reach"].values()), "every seam is read on the loop"
