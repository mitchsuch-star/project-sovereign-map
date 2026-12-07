"""Row FUN, Session FUN-B6 (December 7, 2026): GAVEWAY — the day's sentence
says who gave way.

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §13 (the landing record); the rule
`docs/SYSTEMS_REFERENCE.md` §248; the row `docs/BUG_FIXES.md` FUNB6-35. Found
pressing the real game — the 1805 opening, "Davout, attack Mack" after Ney's
day at Swabia — in the sibling sweep of RIDERS (a battle's words that say what
did not happen). A tactical day's sentence ended "Both armies remain in the
field.", written before the morale rule read the loser; when that rule then
drove him off (the field had just shown "Mack's army gives way."), the lines
under it sent him fleeing or took him prisoner:

    Davout gains the advantage over Mack. Casualties: ... Both armies remain in
    the field.
    [!] MARSHAL CAPTURED — Mack is taken by France at Swabia!

Up, the sentence says who gave way — "Mack's army gives way." — on both roads:
a lone corps' day (`CombatResolver.resolve_battle`) and the coordinated copy
(`combat_executor`, where the description already speaks display names).
Words only: every figure, flag, event and board is the same up or down
(`test_words_only`). The suite leaves it up; FUN-B1's to FUN-B5's files and the
golden replays hold it down with the session's other switches.
"""
from __future__ import annotations

import contextlib
import io
import json
import random
from unittest.mock import patch

import pytest

from backend.commands.executor import CommandExecutor
from backend.game_logic import combat
from backend.models.marshal import Marshal
from backend.models.world_state import WorldState
from tests._funb6_seams import FUNB6_SEAMS_BY_ROW, FUNB6_SEAMS_DOWN

OLD = "Both armies remain in the field."


def _mk(name, location, strength, nation="France", personality="cautious", morale=None):
    m = Marshal(name=name, location=location, strength=int(strength), personality=personality,
                nation=nation, movement_range=1, tactical_skill=7, spawn_location=location)
    if morale is not None:
        m.morale = morale
    return m


def _world(*marshals):
    world = WorldState()
    world.marshals = {m.name: m for m in marshals}
    nations = sorted({m.nation for m in marshals})
    for i, a in enumerate(nations):
        for b in nations[i + 1:]:
            world.diplomatic_states[world._make_diplo_key(a, b)] = "WAR"
    return world


# The legacy fixture world (the suite's own): Belgium borders Waterloo (hills).
CASES = {
    # a lone corps beats Mack, and the morale rule drives Mack off
    "lone": (lambda: (_mk("Ney", "Belgium", 40000, personality="aggressive"),
                      _mk("Mack", "Waterloo", 30000, nation="Austria", personality="literal", morale=26)),
             "Mack"),
    # Davout already stands on the field and fights beside Ney: the coordinated road
    "coordinated": (lambda: (_mk("Ney", "Belgium", 30000, personality="aggressive"),
                             _mk("Davout", "Waterloo", 20000),
                             _mk("Mack", "Waterloo", 40000, nation="Austria", personality="literal",
                                 morale=26)),
                    "Mack"),
    # Mack holds the line and the beaten attacker is driven back
    "thrown_back": (lambda: (_mk("Ney", "Belgium", 20000, personality="aggressive", morale=26),
                             _mk("Mack", "Waterloo", 60000, nation="Austria", personality="literal")),
                    "Ney"),
    # a tactical day whose loser still stands: the old sentence is true and stays
    "stands": (lambda: (_mk("Ney", "Belgium", 60000, personality="aggressive"),
                        _mk("Mack", "Waterloo", 30000, nation="Austria", personality="literal")),
               None),
}
DICE = (2, 4, 6)


def _fight(case, die, *, up=True):
    """The case's day through the real attack road (the dice set, the module's
    `random` seeded): (result without its world, the world)."""
    build, _loser = CASES[case]
    marshals = build()
    world = _world(*marshals)
    random.seed(7)
    with patch.object(combat, "the_day_says_who_gave_way", (lambda: True) if up else (lambda: False)), \
            patch("backend.game_logic.combat.random.randint", return_value=die), \
            patch("backend.game_logic.combat.random.uniform", return_value=0.0), \
            contextlib.redirect_stdout(io.StringIO()):
        result = CommandExecutor()._execute_attack(marshals[0], "Mack", world, {"world": world})
    return {k: v for k, v in result.items() if k != "new_state"}, world


def _event(result):
    return (result.get("events") or [{}])[0]


class TestTheDaySaysWhoGaveWay:

    def test_the_seam_is_up_and_held_down_with_the_sessions_others(self):
        assert combat.the_day_says_who_gave_way() is True
        assert FUNB6_SEAMS_BY_ROW["GAVEWAY"] == ["backend.game_logic.combat:the_day_says_who_gave_way=False"]
        assert FUNB6_SEAMS_BY_ROW["GAVEWAY"][0] in FUNB6_SEAMS_DOWN

    def test_only_a_tactical_days_loser_driven_off_is_named(self, monkeypatch):
        ney, mack = _mk("Ney", "Belgium", 1), _mk("Mack", "Waterloo", 1, nation="Austria")
        day = f"Ney gains the advantage over Mack. Casualties: Ney 2,000, Mack 9,000. {OLD}"
        say = combat.say_who_gave_way
        assert say(day, "attacker_tactical_victory", ney, mack, False, True) == day.replace(
            OLD, "Mack's army gives way.")
        held = f"Mack holds the line. Casualties: Ney 9,000, Mack 2,000. {OLD}"
        assert say(held, "defender_tactical_victory", ney, mack, True, False) == held.replace(
            OLD, "Ney's army gives way.")
        # he stands: the old sentence is true
        assert say(day, "attacker_tactical_victory", ney, mack, False, False) == day
        # the victor is never driven off by the day he won (W6-11): never named
        assert say(day, "attacker_tactical_victory", ney, mack, True, False) == day
        # a day with no such sentence, or one that says it twice, is left as it was
        for outcome in ("attacker_victory", "defender_victory", "stalemate", "mutual_destruction"):
            assert say("Brutal stalemate between Ney and Mack.", outcome, ney, mack, True, True) == \
                "Brutal stalemate between Ney and Mack."
        assert say(day + " " + OLD, "attacker_tactical_victory", ney, mack, False, True) == day + " " + OLD
        assert say("", "attacker_tactical_victory", ney, mack, False, True) == ""
        # the coordinated road's description speaks display names: so does the line
        charles = _mk("ArchdukeCharles", "Waterloo", 1, nation="Austria")
        shown = "Ney gains the advantage over Archduke Charles. " + OLD
        assert say(shown, "attacker_tactical_victory", ney, charles, False, True, shown=True) == \
            "Ney gains the advantage over Archduke Charles. Archduke Charles's army gives way."
        monkeypatch.setattr(combat, "the_day_says_who_gave_way", lambda: False)
        assert say(day, "attacker_tactical_victory", ney, mack, False, True) == day

    @pytest.mark.parametrize("case,outcome,side", [
        ("lone", "attacker_tactical_victory", "defender"),
        ("coordinated", "attacker_tactical_victory", "defender"),
        ("thrown_back", "defender_tactical_victory", "attacker"),
    ])
    def test_the_day_names_the_army_the_morale_rule_drove_off(self, case, outcome, side):
        loser = CASES[case][1]
        for die in DICE:
            result, _world_after = _fight(case, die)
            event = _event(result)
            assert event.get("outcome") == outcome, (case, die, event.get("outcome"))
            assert (event.get(side) or {}).get("forced_retreat") is True, (case, die)
            message = result["message"]
            assert f"{loser}'s army gives way." in message, (case, die, message[:600])
            assert OLD not in message, (case, die, message[:600])
            down, _ = _fight(case, die, up=False)
            assert OLD in down["message"] and f"{loser}'s army gives way." not in down["message"], (case, die)

    def test_each_case_is_fought_on_the_road_it_names(self):
        """The coordinated case really is fought on the coordinated road (the
        deferred result: only that branch rewrites the primary's casualties, and
        Davout's men are massed beside Ney's), the others on a lone corps' road."""
        from backend.commands.combat_executor import CombatExecutor
        real = CombatExecutor._rewrite_primary_casualties
        for case, coordinated in (("lone", False), ("coordinated", True), ("thrown_back", False)):
            calls = []

            def spy(*args, **kwargs):
                calls.append(1)
                return real(*args, **kwargs)

            with patch.object(CombatExecutor, "_rewrite_primary_casualties", staticmethod(spy)):
                result, _world_after = _fight(case, 4)
            assert bool(calls) is coordinated, case
            assert ("massed_strength" in result) is coordinated, case
            if coordinated:
                assert any("Davout" in str(line) for line in result.get("reinforcement_messages") or []), case

    def test_a_tactical_day_whose_loser_stands_keeps_its_sentence(self):
        for die in DICE:
            result, _world_after = _fight("stands", die)
            event = _event(result)
            assert event.get("outcome") == "attacker_tactical_victory", (die, event.get("outcome"))
            assert not (event.get("defender") or {}).get("forced_retreat"), die
            assert OLD in result["message"] and "army gives way." not in result["message"], die

    def test_words_only(self):
        """Up or down, the day is the same battle: every key of the result, every
        event and every marshal's record, with the one sentence put back."""
        for case, (_build, loser) in CASES.items():
            for die in DICE:
                up, world_up = _fight(case, die)
                down, world_down = _fight(case, die, up=False)
                said = f"{loser}'s army gives way." if loser else None
                up_text = json.dumps(up, default=str, sort_keys=True)
                down_text = json.dumps(down, default=str, sort_keys=True)
                if said:
                    assert up_text.count(said) >= 1 and down_text.count(said) == 0, (case, die)
                    up_text = up_text.replace(said, OLD)
                assert up_text == down_text, (case, die)
                assert {n: m.to_dict() for n, m in world_up.marshals.items()} == \
                    {n: m.to_dict() for n, m in world_down.marshals.items()}, (case, die)
