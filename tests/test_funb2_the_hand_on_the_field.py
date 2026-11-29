"""Row FUN, Session FUN-B2 "the order of battle and the hand" — its behaviour
test, opened by FUN-B1 (November 28, 2026) for the one row the user ruled that
day and FUN-B2 builds (`docs/NEXT_SESSION_PROMPT.md`, FUN-B2's block;
`PRE_DEPLOY_PLAN.md` §2 row FUN; `STATUS.md`).

FUNB1-12 (`docs/BUG_FIXES.md`, OPEN, owner row FUN, landing FUN-B2): the
enemy's-turn list names a battle's result and both sides' losses in its "Your
battles" row before the player has opened the battle — seen in the press:
"Milan: Archduke Charles attacked Massena — no winner yet … Losses: you 5,860,
him 4,829". FUN-B1 kept nothing of the result from a battle the player ORDERS;
a battle in the enemy's turn was put to the user, and he ruled it the same day:
"Yes, open it first". A dramatic enemy attack on his corps (the list's own bar:
`dramatic`, on the player's side) opens on the field BEFORE the list, and its
row is written into the list after.

Which of two windows opens first is the client's alone, so the strict xfail
reads the client's source: the road to the list (`main.gd`:
`_on_command_result`, its `enemy_phase` branch) does not yet look at the battle
stashed for the player (`pending_diorama_data`). It turns red the day FUN-B2
lands the ruling there, and FUN-B2 then replaces it with the DRIVEN claim its
brief names — in the real window, the row's losses are absent from the list
until the battle window has closed.
"""
from __future__ import annotations

from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MAIN = REPO / "godot-client" / "project-sovereign" / "scripts" / "main.gd"

THE_LIST_AT_ONCE = "_show_enemy_phase_dialog(response.enemy_phase, turn, wyw)"
THE_LIST_AFTER_THE_MAP = "_pw_play_then_report(response.enemy_phase, turn, wyw)"


def _the_road_to_the_list() -> str:
    """`_on_command_result`, from where it meets an enemy phase to where it
    opens the list — by either road (the enemy's moves played on the map first,
    or at once)."""
    source = MAIN.read_text(encoding="utf-8")
    handler = source.split("\nfunc _on_command_result(", 1)[1].split("\nfunc ", 1)[0]
    branch = handler.split('\t\tif response.has("enemy_phase"):\n', 1)[1]
    return branch.split(THE_LIST_AT_ONCE, 1)[0]


class TestTheEnemysAttackOpensOnTheFieldFirst:

    def test_the_road_to_the_list_is_where_the_pin_reads(self):
        """The plain half: both roads to the list lie on the stretch the pin reads."""
        road = _the_road_to_the_list()
        assert THE_LIST_AFTER_THE_MAP in road
        assert "pending_enemy_phase_response = response" in road
        source = MAIN.read_text(encoding="utf-8")
        assert source.count(THE_LIST_AT_ONCE) == 1 and source.count(THE_LIST_AFTER_THE_MAP) == 1
        # the battle that waits for the player is stashed under this name
        assert "pending_diorama_data = best" in source

    @pytest.mark.xfail(strict=True, reason="FUNB1-12 — ruled by the user November 28, 2026 "
                                           "(\"Yes, open it first\"); owner row FUN, landing Session FUN-B2")
    def test_a_dramatic_enemy_attack_opens_on_the_field_before_the_list(self):
        assert "pending_diorama_data" in _the_road_to_the_list()
