"""Row FUN, S16 (December 16, 2026) — every ship action has a button.

The user, on S16's plan: "do this and assure ships have ui for all actions."

What the check found, by reading and then by pressing every button:

  * RAISE A NAVAL YARD had its button on the site's own province panel and,
    on THE ADMIRALTY, only while France held no yard at all. Once she held
    one the Admiralty never offered another — yet a yard on a sea our fleet
    does not sail is the one way, short of conquest, to make it count there
    (his question in play: "how do you move navy to strait"). The Admiralty
    offers it; a closed strait's ways through and a closed voyage's remedy
    name it; Help names it.
  * The button's own words typed back — "raise a naval yard at Corsica" —
    were read as a levy of troops.
  * A typed order to the fleet read back "No marshal named — Berthier picks
    or asks", and "Ney, blockade Britain" read back as an order that goes.
  * At peace the posture's button was greyed for an order the game takes,
    and the Grand Diversion showed its odds for a throw it then refused.
  * "Napoleon, blockade Britain" was refused as "not from a marshal in the
    field", and "Napoleon, build ships", typed, was held as a marshal's tail.
  * "establish a naval yard at Corsica" drew a shrug; "build a navy yard in
    Corsica" laid a keel at Bordelais; "build a port in Corsica" was refused
    with the machine's names ("Valid types: supply_depot, fortification, …").

The standing rule this file keeps: THE VERBS COME FROM THE CODE. Every
`_execute_*` on the naval executor, each of `naval.POSTURES`, and the yard
must have a button on a prepared shipped board; the keyless reader reads the
button's order as that verb; a lit button pressed down the real `/command`
road does it (or opens its two-button question, and the first button
completes it) for the price the button showed; a greyed button says why and
the game refuses the same order, free. A navy verb added later without a
button fails here.

"Move the fleet" and "send part of a corps too big for the transports" are
not actions in the rules, so they have no button: a fleet is never moved
(`tests/test_s16_the_sea_answers.py` holds what the game says instead).

The proof rows are in `tools/_sweep_s16_the_typed_line.json` (ids "ships:").

Two finds were FILED here (`docs/BUG_FIXES.md` S16-17 and S16-18) and CLOSED
at Session FUN-6 (December 20, 2026), their tests at the foot of this file: a
line that names the fleet and no station is answered as the fleet's own, and
the reading of an administrative order names its work and its gold, or the
game's own refusal.
"""
from __future__ import annotations

import contextlib
import io
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.ai import dd0_rewrites as DD
from backend.ai.validation import VALID_ACTIONS
from backend.commands import parse_preview as PP
from backend.commands import task_line as TL
from backend.commands.economy_executor import EconomyExecutor
from backend.commands.naval_executor import NavalExecutor
from backend.commands.parser import CommandParser
from backend.game_logic import naval, seas
from backend.models.region import BUILDING_TYPES, can_build, unknown_work_line
from backend.models.world_state import WorldState, apply_secure_effects

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"

# THE VERBS COME FROM THE CODE: every order the naval executor carries out.
SHIP_VERBS = sorted(name[len("_execute_"):] for name in vars(NavalExecutor)
                    if name.startswith("_execute_"))
YARD_ORDER = "build naval yard in "
YARD_COST = int(BUILDING_TYPES[naval.NAVAL_YARD_BUILDING]["gold_cost"])
YARD_TURNS = int(BUILDING_TYPES[naval.NAVAL_YARD_BUILDING]["build_time"])
BALTIC_SITE = "Hanover"          # a capital with an anchorage on the Baltic, no yard
FRENCH_YARDS = ("Bordelais", "Brittany", "Normandy", "Provence")
PRICE_RE = re.compile(r"\((\d+) (admin )?actions?\b")


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


@pytest.fixture(scope="module")
def board():
    """The shipped 1805 board behind the real app and a mock parser (the shape
    of `tests/test_s16_the_typed_line_answers.py::board`): booted once, read
    back from its own save for every game, and the three seams restored."""
    mp = pytest.MonkeyPatch()
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        mp.delenv(key, raising=False)
    mp.setenv("LLM_MODE", "mock")
    prior = (M.world, M.game_state.get("world"), M.parser)
    with _quiet():
        M._reset_world_state()
        M.parser = CommandParser(use_real_llm=False)
    assert M.parser.llm.use_real_api is False, "a probe must never pay for a parse"
    snap = json.dumps(M.world.to_dict(), default=str)
    PP.invalidate()
    try:
        with TestClient(M.app) as client:
            yield client, snap
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        PP.invalidate()
        mp.undo()


def new_game(board, *, gold=6000, corps=True, posture=None, hold=(), lose=(), peace=False,
             ships=None, sailed_the_feint=False):
    """A fresh 1805 world behind the app, staged: gold for a keel and a yard,
    one corps small enough for the transports standing at a dockyard (`corps`;
    "away" leaves him where he began, far from every yard), the fleet's
    station, provinces handed to France (`hold`) or away from her (`lose`),
    every war of hers ended (`peace`)."""
    _client, snap = board
    with _quiet():
        world = WorldState.from_dict(json.loads(snap))
        M._set_active_world(world)
        M.parser = CommandParser(use_real_llm=False)
    world.gold = int(gold)
    if corps:
        lannes = world.marshals["Lannes"]
        lannes.strength = 9000
        if corps != "away":
            lannes.location = "Brittany"
        world._build_marshal_index()
    for name in hold:
        world.regions[name].controller = "France"
    for name in lose:
        world.regions[name].controller = "Britain"
    if hold or lose:
        world.invalidate_active_nations_cache()
    fleet = naval.get_fleet(world, "France")
    if posture:
        fleet["posture"] = posture
    if ships is not None:
        fleet["ships"] = int(ships)
    if sailed_the_feint:
        fleet["diversion_last_turn"] = int(world.current_turn)
    if peace:
        for key in list(world.diplomatic_states):
            if "France" in key:
                world.diplomatic_states[key] = "PEACE"
    PP.invalidate()
    return world


def post(board, line, typed=False):
    client, _snap = board
    with _quiet():
        return client.post("/command", json={"command": line, "typed": bool(typed)}).json()


def reading(board, line):
    client, _snap = board
    with _quiet():
        return client.get("/parse_preview", params={"line": line}).json()


def _pools(world):
    return {"military": int(world.actions_remaining),
            "admin": int(getattr(world, "admin_actions_remaining", 0))}


def _spent(before):
    now = _pools(M.world)
    return {pool: before[pool] - now[pool] for pool in before}


def _still(world):
    """What a refused order must leave as it was (gold aside: a goal met on a
    staged board pays out at the next line whatever that line is)."""
    out = dict(_pools(world))
    out["fleets"] = json.dumps({n: dict(r) for n, r in naval.iter_fleet_records(world)},
                               sort_keys=True, default=str)
    out["works"] = sorted((name, str((region.building_under_construction or {}).get("type")))
                          for name, region in world.regions.items()
                          if getattr(region, "building_under_construction", None))
    out["men"] = sorted((m.name, m.location, int(m.strength)) for m in world.marshals.values())
    return out


def _reads_as(world, line):
    """What the keyless reader makes of a button's order: its action."""
    with _quiet():
        parsed = M.parser.parse(line, M.game_state, world=world)
    assert parsed.get("success"), (line, parsed.get("error"))
    return str((parsed.get("command") or {}).get("action") or "")


def buttons(world):
    """Every ship button the client draws, as (where, chip): THE ADMIRALTY's
    orders and its expedition road (`strategic_ledger.gd` draws each row of
    both lists), and the province panel's three — the keel at a dockyard of
    ours, the yard at a site of ours, a landing on a shore (`region_panel.gd`
    builds each order from the same payload read here)."""
    report = naval.build_admiralty_report(world)
    rows = [("the Admiralty", chip) for chip in report["chips"]]
    rows += [("the Admiralty's road", chip) for chip in report["expedition_chips"]]
    overlay = naval.map_naval_overlay(world)
    for yard in overlay["player_dockyards"]:
        why = str(overlay["ship_build_refusal"] or "")
        rows.append((f"{yard}'s panel", {
            "command": "build ships", "label": "Lay down ships", "enabled": not why,
            "reason": why, "cost_note": overlay["ship_ap_note"]}))
    for name in world.get_nation_regions("France"):
        terms = naval.naval_yard_terms(world, world.regions[name], "France")
        if terms is not None:
            rows.append((f"{name}'s panel", {
                "command": YARD_ORDER + name, "label": "Naval Yard",
                "enabled": not terms["refusal"], "reason": str(terms["refusal"]),
                "cost_note": overlay["yard_ap_note"]}))
    for shore, corps in sorted(overlay["expedition_landings"].items()):
        for row in corps:
            rows.append((f"{shore}'s panel", {
                "command": f"land {row['marshal']} in {shore}", "label": f"Land {row['marshal']} here",
                "enabled": True, "reason": "", "cost_note": row["cost_note"]}))
    return rows


def lit(world, verb=None):
    return [chip for _where, chip in buttons(world) if chip["enabled"]
            and (verb is None or _reads_as(world, chip["command"]) == verb)]


def _price(chip):
    """(pool, how many) off the button's own price note."""
    found = PRICE_RE.search(str(chip.get("cost_note") or ""))
    assert found, f"the button shows no price: {chip}"
    return ("admin" if found.group(2) else "military"), int(found.group(1))


def press(board, chip):
    """Press a lit button down the real road: the order goes — or its
    two-button question opens, free, and the first button completes it — for
    the price the button showed. The last reply."""
    before = _pools(M.world)
    reply = post(board, chip["command"])
    assert reply.get("success") is True, (chip["command"], reply.get("message"))
    if reply.get("state") == "awaiting_clarification":
        assert reply.get("naval_confirm") is True, reply
        options = reply.get("options") or []
        assert len(options) == 2, options
        assert options[1]["command"] == "cancel", options
        assert _spent(before) == {"military": 0, "admin": 0}, "a question costs nothing"
        reply = post(board, options[0]["command"])
        assert reply.get("success") is True, (options[0]["command"], reply.get("message"))
    pool, cost = _price(chip)
    spent = _spent(before)
    assert spent[pool] == cost and sum(spent.values()) == cost, (
        chip["command"], chip["cost_note"], spent)
    return reply


def refused(board, world, chip):
    """A greyed button says why, and the same order, sent, is refused free."""
    assert str(chip.get("reason") or "").strip(), f"a greyed button with no reason: {chip}"
    before = _still(world)
    reply = post(board, chip["command"])
    for option in (reply.get("options") or [])[:1]:      # a question first? its yes must refuse
        reply = post(board, option["command"])
    assert reply.get("success") is False, (chip["command"], reply.get("message"))
    assert _still(M.world) == before, f"{chip['command']!r} was refused and still moved the board"
    return str(reply.get("message") or "")


# ════════════════════════════════════════════════════════
# 1. The verbs come from the code, and each has a button
# ════════════════════════════════════════════════════════

class TestEveryShipVerbHasAButton:

    def test_the_executors_verbs_are_the_navys_actions(self):
        """The list this file walks is the code's own: what the naval
        executor carries out is what the reader may name for the navy."""
        assert SHIP_VERBS, "the naval executor carries out nothing?"
        assert set(SHIP_VERBS) == {a for a in VALID_ACTIONS if "fleet" in a or "naval" in a}

    @pytest.mark.parametrize("verb", SHIP_VERBS)
    def test_the_verb_has_a_lit_button_that_does_it(self, board, verb):
        """On a board staged so every ship order is possible, some lit button's
        order is read as this verb — and pressed, it goes, for its price."""
        world = new_game(board)
        found = lit(world, verb)
        assert found, f"no button gives the order '{verb}' — a ship action without a control"
        press(board, found[0])

    @pytest.mark.parametrize("station", naval.POSTURES)
    def test_each_station_of_the_fleet_has_its_button(self, board, station):
        """One button or the other, by where the fleet lies: from each station
        a lit button orders the next — and pressed, the fleet takes it."""
        other = next(p for p in naval.POSTURES if p != station)
        world = new_game(board, posture=other)
        found = [chip for chip in lit(world, "set_fleet_posture")
                 if naval.derive_posture(chip["command"]) == station]
        assert found, f"from '{other}' no button orders the fleet to '{station}'"
        press(board, found[0])
        assert naval.get_fleet(M.world, "France")["posture"] == station

    def test_the_yard_has_its_button_on_the_admiralty_and_on_its_own_province(self, board):
        world = new_game(board)
        where = {place for place, chip in buttons(world) if chip["command"].startswith(YARD_ORDER)}
        assert "the Admiralty" in where, where
        assert "Corsica's panel" in where, where

    @pytest.mark.parametrize("place", ["the Admiralty", "Corsica's panel"])
    def test_the_yards_button_pressed_starts_the_yard(self, board, place):
        world = new_game(board)
        chip = next(chip for where, chip in buttons(world)
                    if where == place and chip["command"].startswith(YARD_ORDER))
        assert chip["enabled"], chip
        assert _reads_as(world, chip["command"]) == "build"
        site = chip["command"][len(YARD_ORDER):]
        gold = int(world.gold)
        press(board, chip)
        rising = M.world.regions[site].building_under_construction or {}
        assert rising.get("type") == naval.NAVAL_YARD_BUILDING, rising
        assert int(M.world.gold) == gold - YARD_COST

    def test_a_landing_has_its_button_on_the_shore_and_on_the_admiralty(self, board):
        world = new_game(board)
        rows = [(where, chip) for where, chip in buttons(world)
                if _reads_as(world, chip["command"]) == "naval_expedition"]
        assert any(where == "the Admiralty's road" for where, _chip in rows), rows[:3]
        shores = {where for where, _chip in rows if where.endswith("'s panel")}
        assert len(shores) >= 10, f"only {len(shores)} shores offer the landing"

    @staticmethod
    def _landings(world):
        PP.invalidate()
        report = naval.build_admiralty_report(world)
        return report, [chip["command"] for chip in report["expedition_chips"]
                        if chip["command"].startswith("land ")]

    def test_every_corps_ready_to_sail_has_a_landing_on_the_admiralty(self, board):
        """S16-37, found by pressing the client's own road: the Admiralty
        marched a small corps to a dockyard ("he embarks there"), and when he
        stood there its four landings were all another corps's — a smaller
        corps slips past more easily, and the buttons went by the odds alone.
        Each corps that is ready is offered its best landing before either is
        offered a second; the rest follow in the order they always had."""
        def ready(*, soult):
            world = new_game(board)                    # Lannes, 9,000 men, at Brittany
            if soult:
                man = world.marshals["Soult"]
                man.strength, man.location = 3000, "Normandy"
            else:
                world.marshals["Lannes"].location = "Lorraine"
            world._build_marshal_index()
            return world

        report, both = self._landings(ready(soult=True))
        assert {"Lannes", "Soult"} <= {row["marshal"] for row in report["embark_ready"]}, report["embark_ready"]
        assert len(both) == naval.EXPEDITION_CHIP_LANDINGS, both
        who = [line.split()[1] for line in both]
        assert who[0] == "Soult", f"the better odds lead: {both}"
        assert who[1] == "Lannes", f"the other ready corps has its button next: {both}"
        assert who[2:] == ["Soult", "Soult"], f"then the rest, by the odds as before: {both}"
        # each man's first landing is the best of his own — what he is offered alone
        _r, lannes_alone = self._landings(new_game(board))
        assert lannes_alone and both[1] == lannes_alone[0], (both, lannes_alone)
        world = ready(soult=True)
        world.marshals["Lannes"].location = "Lorraine"
        world._build_marshal_index()
        _r, soult_alone = self._landings(world)
        assert both[0] == soult_alone[0] and both[2:] == soult_alone[1:3], (both, soult_alone)

    def test_one_corps_ready_keeps_the_order_its_landings_always_had(self, board):
        """With one corps ready nothing is reordered: enemy shores first, then
        the odds, then the nearest — each of the four a landing of his."""
        report, lands = self._landings(new_game(board))
        assert len(lands) == naval.EXPEDITION_CHIP_LANDINGS and all(line.startswith("land Lannes in ") for line in lands)
        at_war = [bool(report and M.world.is_at_war("France", M.world.regions[line[len("land Lannes in "):]].controller))
                  for line in lands]
        assert at_war == sorted(at_war, reverse=True), f"an enemy shore never follows a neutral one: {lands}"

    def test_a_corps_too_far_from_a_yard_is_marched_there_by_a_button(self, board):
        """A corps the transports can lift, far from every yard: the
        Admiralty's road is the march that puts him at one — a lit button,
        and pressed, he marches."""
        world = new_game(board, corps="away")
        assert world.marshals["Lannes"].location not in FRENCH_YARDS
        road = [chip for chip in naval.build_admiralty_report(world)["expedition_chips"]
                if chip["command"].startswith("Lannes, march to ")]
        assert road and road[0]["enabled"], naval.build_admiralty_report(world)["expedition_chips"]
        assert road[0]["command"][len("Lannes, march to "):] in FRENCH_YARDS
        assert _reads_as(world, road[0]["command"]) == "move"
        press(board, road[0])
        assert M.world.marshals["Lannes"].strategic_order is not None

    def test_with_no_corps_small_enough_the_road_is_a_new_marshal(self, board):
        """No corps under the transports' lift: the road's button commissions
        a marshal — greyed with the treasury's reason until he can be paid,
        then lit, and pressed, he is raised."""
        def staged(gold):
            world = new_game(board, gold=gold, corps=False)
            for marshal in naval._small_corps(world, "France"):
                marshal.strength = naval.EXPEDITION_MAX_TROOPS + 1000
            return world
        world = staged(800)
        road = naval.build_admiralty_report(world)["expedition_chips"]
        assert len(road) == 1 and road[0]["command"].startswith("commission "), road
        assert _reads_as(world, road[0]["command"]) == "recruit_marshal"
        assert road[0]["enabled"] is False
        refused(board, world, road[0])
        world = staged(6000)
        road = naval.build_admiralty_report(world)["expedition_chips"]
        assert road[0]["enabled"] is True, road
        men = len(world.marshals)
        press(board, road[0])
        assert len(M.world.marshals) == men + 1

    def test_no_yard_at_all_shows_one_yard_button_and_only_on_the_road(self, board):
        """With every yard lost the expedition's road begins with the yard —
        the ONE button it has always shown, never a second among the orders."""
        world = new_game(board, lose=FRENCH_YARDS)
        assert naval.controlled_dockyards(world, "France") == []
        report = naval.build_admiralty_report(world)
        assert not [c for c in report["chips"] if c["command"].startswith(YARD_ORDER)]
        road = [c for c in report["expedition_chips"] if c["command"].startswith(YARD_ORDER)]
        assert len(road) == 1, report["expedition_chips"]
        assert road[0]["note"] == (f"{YARD_TURNS} turns — then keels may be laid down "
                                   f"and a corps embark there")
        press(board, road[0])


# ════════════════════════════════════════════════════════
# 2. A lit button works; a greyed one says why and is refused
# ════════════════════════════════════════════════════════

ROAD_STEPS = {"move", "recruit_marshal"}     # the march to a yard, a marshal to make it

BOARDS = {
    "the opening": dict(gold=800, corps=False),
    "a small corps far from the yards": dict(corps="away"),
    "staged, the fleet on guard": dict(),
    "staged, the fleet on blockade": dict(posture="blockade"),
    "at peace": dict(peace=True),
    "an empty treasury": dict(gold=100),
    "the feint sailed this turn": dict(sailed_the_feint=True),
    "no fleet in commission": dict(ships=0),
    "a yard site on the Baltic": dict(hold=(BALTIC_SITE,)),
}


class TestAButtonDoesWhatItSays:

    @pytest.mark.parametrize("name", sorted(BOARDS))
    def test_every_button_gives_an_order_the_game_knows(self, board, name):
        """A ship verb, the yard (the ordinary `build`), or a step of the
        expedition's road (the march that puts a corps at a yard, the marshal
        commissioned to make it) — never a line the reader cannot read."""
        world = new_game(board, **BOARDS[name])
        rows = buttons(world)
        assert rows, name
        for where, chip in rows:
            action = _reads_as(world, chip["command"])
            if chip["command"].startswith(YARD_ORDER):
                assert action == "build", (where, chip["command"], action)
            else:
                allowed = set(SHIP_VERBS) | (ROAD_STEPS if where == "the Admiralty's road" else set())
                assert action in allowed, (where, chip["command"], action)
            assert PRICE_RE.search(str(chip.get("cost_note") or "")), (where, chip)

    @pytest.mark.parametrize("name", sorted(BOARDS))
    def test_every_lit_button_pressed_goes_for_its_price(self, board, name):
        """Each lit button on its own fresh board (the landings: every fifth
        shore, by the alphabet — thirty shores sail by one rule)."""
        world = new_game(board, **BOARDS[name])
        orders, seen = [], set()
        landings = 0
        for where, chip in buttons(world):
            if not chip["enabled"] or chip["command"] in seen:
                continue
            if where.endswith("'s panel") and chip["command"].startswith("land "):
                landings += 1
                if landings % 5 != 1:
                    continue
            seen.add(chip["command"])
            orders.append(chip)
        assert orders, name
        for chip in orders:
            new_game(board, **BOARDS[name])
            press(board, chip)

    @pytest.mark.parametrize("name", sorted(BOARDS))
    def test_every_greyed_button_says_why_and_its_order_is_refused_free(self, board, name):
        world = new_game(board, **BOARDS[name])
        greyed, seen = [], set()
        for _where, chip in buttons(world):
            if not chip["enabled"] and chip["command"] not in seen:
                seen.add(chip["command"])
                greyed.append(chip)
        for chip in greyed:
            world = new_game(board, **BOARDS[name])
            refused(board, world, chip)

    def test_the_boards_between_them_grey_every_kind_of_button(self, board):
        """The census above is not vacuous: the yard, the keel, the feint and
        the station are each greyed on one of its boards (a landing is never
        greyed — a shore with no corps to land shows why, and no button)."""
        greyed = set()
        for name in BOARDS:
            world = new_game(board, **BOARDS[name])
            for _where, chip in buttons(world):
                if not chip["enabled"]:
                    greyed.add("yard" if chip["command"].startswith(YARD_ORDER)
                               else _reads_as(world, chip["command"]))
        assert {"yard", "build_fleet", "naval_diversion", "set_fleet_posture"} <= greyed, greyed

    def test_the_greyed_yard_and_the_refusal_say_the_same(self, board):
        world = new_game(board, gold=800, corps=False)
        chip = next(c for c in naval.build_admiralty_report(world)["chips"]
                    if c["command"].startswith(YARD_ORDER))
        assert not chip["enabled"]
        said = refused(board, world, chip)
        assert said and chip["reason"].startswith(said), (chip["reason"], said)

    def test_the_greyed_keel_and_the_refusal_say_the_same(self, board):
        world = new_game(board, gold=100)
        chip = next(c for c in naval.build_admiralty_report(world)["chips"]
                    if c["command"] == "build ships")
        assert not chip["enabled"]
        said = refused(board, world, chip)
        assert chip["reason"].lower() == said.rstrip(".").lower(), (chip["reason"], said)

    def test_the_greyed_feint_and_the_refusal_say_the_same(self, board):
        world = new_game(board, sailed_the_feint=True)
        chip = next(c for c in naval.build_admiralty_report(world)["chips"]
                    if c["command"] == "order the diversion")
        assert not chip["enabled"]
        said = refused(board, world, chip)
        assert chip["reason"].lower() in said.lower(), (chip["reason"], said)

    def test_a_shore_with_no_landing_says_why_and_the_order_is_refused(self, board):
        """No button there — the shore's panel carries the reason — and the
        order typed anyway spends nothing."""
        world = new_game(board)
        overlay = naval.map_naval_overlay(world)
        blocked = overlay["expedition_blocked"]
        assert blocked and all(str(why).strip() for why in blocked.values())
        shore = sorted(blocked)[0]
        assert shore not in overlay["expedition_landings"]
        before = _still(world)
        reply = post(board, f"land Lannes in {shore}")
        assert reply.get("state") != "awaiting_clarification", reply.get("message")
        assert _still(M.world) == before


# ════════════════════════════════════════════════════════
# 3. At peace: the station's button is lit, the feint refuses at once
# ════════════════════════════════════════════════════════

class TestAtPeace:

    def _chip(self, world, command):
        return next(c for c in naval.build_admiralty_report(world)["chips"] if c["command"] == command)

    def test_the_stations_button_is_lit_and_says_what_it_does(self, board):
        """It was greyed ("no enemy at sea to blockade") for an order the game
        takes and charges for."""
        world = new_game(board, peace=True)
        chip = self._chip(world, "blockade the enemy")
        assert chip["enabled"] and chip["reason"] == ""
        assert chip["note"] == "closes no enemy port — we are at peace; our own coasts go unguarded"
        reply = press(board, chip)
        assert "no enemy at sea to close" in reply["message"]
        assert naval.get_fleet(M.world, "France")["posture"] == "blockade"

    def test_at_war_with_no_navy_it_says_that_instead(self, board):
        world = new_game(board, peace=True)
        world.diplomatic_states[world._make_diplo_key("France", "Bavaria")] = "WAR"
        assert naval.get_fleet(world, "Bavaria") is None
        chip = self._chip(world, "blockade the enemy")
        assert chip["enabled"]
        assert chip["note"].startswith("closes no enemy port — no enemy of ours keeps a navy")

    def test_at_war_the_note_is_the_forecast_as_before(self, board):
        world = new_game(board)
        note = self._chip(world, "blockade the enemy")["note"]
        assert note.startswith("closes Austria and Russia"), note
        assert "we are at peace" not in note and "keeps a navy" not in note

    def test_the_feint_is_refused_before_any_question(self, board):
        """The card quoted "45 times in 100" for a throw with no fleet to
        draw away, then refused on its own yes."""
        world = new_game(board, peace=True)
        chip = self._chip(world, "order the diversion")
        assert not chip["enabled"] and chip["reason"] == "no naval power is at war with us"
        before = _still(world)
        reply = post(board, "order the diversion")
        assert reply.get("success") is False and reply.get("state") != "awaiting_clarification"
        assert reply["message"] == "There is no hostile fleet to draw away — the seas are open already."
        assert _still(M.world) == before

    def test_at_war_the_feint_still_asks_first(self, board):
        new_game(board)
        reply = post(board, "order the diversion")
        assert reply.get("state") == "awaiting_clarification" and reply.get("naval_confirm") is True
        assert [o["label"] for o in reply["options"]] == ["Order the diversion", "Stand down"]


# ════════════════════════════════════════════════════════
# 4. The yard on THE ADMIRALTY
# ════════════════════════════════════════════════════════

class TestTheYardsButtons:

    def _yards(self, world):
        return naval.naval_yard_chips(world, "France")

    def test_with_gold_the_one_button_is_lit_and_says_what_the_yard_gives(self, board):
        world = new_game(board)
        chips = self._yards(world)
        assert [c["command"] for c in chips] == [YARD_ORDER + "Corsica"]
        chip = chips[0]
        assert chip == {
            "command": "build naval yard in Corsica",
            "label": f"Raise a naval yard at Corsica ({YARD_COST:,}g)",
            "enabled": True, "reason": "",
            "cost_note": naval.ap_cost_note(world, "build"),
            "note": (f"{YARD_TURNS} turns — then a corps may embark there "
                     f"(our fleet sails the Mediterranean already)"),
        }
        assert chip["cost_note"] == "(1 admin action)"
        assert chip in naval.build_admiralty_report(world)["chips"]

    def test_without_the_gold_it_is_greyed_and_its_reason_still_says_what_it_gives(self, board):
        """A greyed row shows its reason and never its note (`_chip_row`), so
        the reason carries what the yard would give."""
        world = new_game(board, gold=800, corps=False)
        chip = self._yards(world)[0]
        assert chip["enabled"] is False and chip["note"] == ""
        assert chip["reason"] == (
            f"Insufficient gold! Need {YARD_COST}, have 800. A yard there would be one more "
            f"place for a corps to embark (our fleet sails the Mediterranean already).")

    def test_a_site_on_a_new_sea_comes_first_and_says_the_fleet_will_count_there(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        assert "baltic" not in seas.fleet_seas(world, "France")
        chips = self._yards(world)
        assert [c["command"] for c in chips] == [YARD_ORDER + BALTIC_SITE, YARD_ORDER + "Corsica"]
        assert chips[0]["note"] == (f"{YARD_TURNS} turns — then our fleet counts on the Baltic too, "
                                    f"and a corps may embark there")
        assert all(c["enabled"] for c in chips)

    def test_the_new_seas_yard_greyed_says_the_sea_in_its_reason(self, board):
        world = new_game(board, gold=800, hold=(BALTIC_SITE,))
        chips = self._yards(world)
        assert len(chips) == 1, "a second greyed row is left out: one locked row says it"
        assert chips[0]["command"] == YARD_ORDER + BALTIC_SITE and not chips[0]["enabled"]
        assert chips[0]["reason"].endswith("A yard there would put our fleet on the Baltic too.")

    def test_the_yard_built_puts_the_fleet_on_that_sea(self, board):
        """What the button promises is what the rules do."""
        world = new_game(board, hold=(BALTIC_SITE,))
        press(board, self._yards(world)[0])
        world = M.world
        assert "baltic" not in seas.fleet_seas(world, "France"), "a yard still rising counts for nothing"
        for _ in range(YARD_TURNS):
            world.process_construction_timers()
        assert BALTIC_SITE in naval.controlled_dockyards(world, "France")
        assert "baltic" in seas.fleet_seas(world, "France")

    def test_a_yard_rising_is_no_longer_offered(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        press(board, self._yards(world)[0])
        assert [c["command"] for c in self._yards(M.world)] == [YARD_ORDER + "Corsica"]

    def test_at_the_cap_one_greyed_row_says_the_cap(self, board):
        world = new_game(board, gold=9000, hold=(BALTIC_SITE,))
        for chip in self._yards(world):
            press(board, chip)
        world = M.world
        assert naval.raised_yards(world, "France") == ["Corsica", BALTIC_SITE]
        chips = self._yards(world)
        assert len(chips) == 1 and chips[0]["enabled"] is False
        assert chips[0]["reason"] == (
            f"We have raised our {naval.NAVAL_YARD_MAX_PER_NATION} yards (Corsica, {BALTIC_SITE}) "
            f"— a court raises no more than {naval.NAVAL_YARD_MAX_PER_NATION}.")

    def test_a_limit_of_one_is_the_first_only(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        assert [c["command"] for c in naval.naval_yard_chips(world, "France", limit=1)] == [
            YARD_ORDER + BALTIC_SITE]
        assert naval.naval_yard_chips(world, "France", limit=0) == []

    def test_a_court_with_no_fleet_record_is_offered_none(self, board):
        world = new_game(board)
        assert naval.get_fleet(world, "Bavaria") is None
        assert naval.naval_yard_chips(world, "Bavaria") == []


# ════════════════════════════════════════════════════════
# 5. A closed strait and a closed voyage name the yard of our own
# ════════════════════════════════════════════════════════

RAISE = f"raise a naval yard at {BALTIC_SITE} ({YARD_COST:,} gold, {YARD_TURNS} turns)"


def _strait(world, name):
    return next(row for row in seas.strait_rows(world, "France") if row["name"] == name)


class TestAClosedWaterNamesTheYard:

    def test_no_site_of_ours_there_no_yard_is_named(self, board):
        world = new_game(board)
        assert naval.yard_way_on(world, "France", "baltic") == ""
        row = _strait(world, "the Sound")
        assert not row["open"]
        assert "naval yard" not in row["ways"]
        assert "; or take a dockyard on the Baltic, and our fleet sails it too" in row["ways"]
        assert "Building alone will not open it" in row["ways"]

    def test_a_site_of_ours_there_is_named_first(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        assert naval.yard_way_on(world, "France", "baltic") == RAISE
        for name in ("the Sound", "the Belt"):
            ways = _strait(world, name)["ways"]
            assert (f"; or {RAISE}, or take a dockyard on the Baltic, and our fleet sails it too"
                    in ways), ways
            assert "Building warships alone will not open it" in ways, ways

    def test_the_words_named_are_an_order_the_game_takes(self, board):
        """The sentence is not a riddle: typed as it stands, it builds."""
        new_game(board, hold=(BALTIC_SITE,))
        typed = RAISE.split(" (")[0]
        reply = post(board, typed, typed=True)
        assert reply.get("success") is True, reply.get("message")
        rising = M.world.regions[BALTIC_SITE].building_under_construction or {}
        assert rising.get("type") == naval.NAVAL_YARD_BUILDING

    def test_a_yard_rising_there_is_waited_for(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        press(board, naval.naval_yard_chips(world, "France")[0])
        world = M.world
        waited = f"wait for the naval yard rising at {BALTIC_SITE} ({YARD_TURNS} turns)"
        assert naval.yard_way_on(world, "France", "baltic") == waited
        world.process_construction_timers()
        assert naval.yard_way_on(world, "France", "baltic") == waited.replace(
            f"{YARD_TURNS} turns", f"{YARD_TURNS - 1} turns")

    def test_a_yard_damaged_there_is_repaired(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        press(board, naval.naval_yard_chips(world, "France")[0])
        world = M.world
        for _ in range(YARD_TURNS):
            world.process_construction_timers()
        assert naval.yard_way_on(world, "France", "baltic") == "", "the fleet sails it: no way is wanted"
        apply_secure_effects(world.regions[BALTIC_SITE])
        assert "baltic" not in seas.fleet_seas(world, "France")
        assert naval.yard_way_on(world, "France", "baltic") == f"repair the naval yard at {BALTIC_SITE}"

    def test_a_sea_with_no_name_or_a_court_with_no_fleet_gets_nothing(self, board):
        world = new_game(board, hold=(BALTIC_SITE,))
        assert naval.yard_way_on(world, "France", None) == ""
        assert naval.yard_way_on(world, "France", "") == ""
        assert naval.yard_way_on(world, "Bavaria", "baltic") == ""

    def test_a_yard_rising_on_another_sea_is_no_way_onto_this_one(self, board):
        """Corsica's yard rising puts nothing on the Baltic: the Baltic's own
        site is still the one named."""
        new_game(board, hold=(BALTIC_SITE,))
        reply = post(board, YARD_ORDER + "Corsica")
        assert reply.get("success") is True, reply.get("message")
        assert naval.raised_yards(M.world, "France") == ["Corsica"]
        assert naval.yard_way_on(M.world, "France", "baltic") == RAISE

    def test_at_the_two_yard_cap_no_yard_is_named_to_raise(self, board):
        """Two raised elsewhere: a third cannot be, so the strait's ways name
        the conquest and never a yard the game would refuse."""
        new_game(board, gold=9000, hold=(BALTIC_SITE,))
        for site in ("Corsica", "Anjou"):
            reply = post(board, YARD_ORDER + site)
            assert reply.get("success") is True, (site, reply.get("message"))
        world = M.world
        assert naval.raised_yards(world, "France") == ["Anjou", "Corsica"]
        assert naval.yard_way_on(world, "France", "baltic") == ""
        ways = _strait(world, "the Sound")["ways"]
        assert "naval yard" not in ways and "; or take a dockyard on the Baltic" in ways

    def test_a_sea_our_fleet_sails_already_keeps_its_own_way(self, board):
        """Where ours sails the sea the way is more warships, never a yard."""
        world = new_game(board)
        ways = _strait(world, "the Strait of Messina")["ways"]
        assert "naval yard" not in ways and "build warships at Bordelais" in ways

    def test_a_closed_voyage_names_it_too(self, board):
        world = new_game(board)
        plain = naval.crossing_check(world, "France", "Estonia", "Finland")
        assert plain["verdict"] == "shut" and plain["sea"] == "baltic"
        assert "; or take a dockyard on the Baltic (a fleet is never moved" in plain["remedy"]
        assert "naval yard" not in plain["remedy"]
        world = new_game(board, hold=(BALTIC_SITE,))
        ours = naval.crossing_check(world, "France", "Estonia", "Finland")
        assert (f"; or {RAISE}, or take a dockyard on the Baltic (a fleet is never moved"
                in ours["remedy"]), ours["remedy"]
        assert ours["remedy"] in ours["message"]


# ════════════════════════════════════════════════════════
# 6. Help names the yard
# ════════════════════════════════════════════════════════

class TestHelpNamesTheYard:

    def test_the_admiraltys_help_lists_the_yard_with_its_price(self, board):
        new_game(board)
        text = str(post(board, "help navy").get("message") or "")
        assert (f"  naval yard - Raise a naval yard (1 admin action + {YARD_COST:,}g, "
                f"{YARD_TURNS} turns;\n") in text, text[-900:]
        assert (f"{naval.NAVAL_YARD_MAX_PER_NATION} a court at most): "
                f"our fleet sails that sea too.\n") in text
        assert text.index("naval yard - ") < text.index("THE STRAITS")

    def test_the_fleets_line_says_a_yard_may_be_raised(self, board):
        new_game(board)
        text = " ".join(str(post(board, "help navy").get("message") or "").split())
        assert "by a dockyard raised or taken on that sea, or by an ally whose fleet sails it." in text

    def test_the_section_still_fits_the_older_cap(self, board):
        """`tests/test_s14f_the_remeasure_rows.py` holds a named section under
        4,500 characters; the yard's entry is two lines for that reason."""
        new_game(board)
        assert len(str(post(board, "how do I build ships").get("message") or "")) < 4500


# ════════════════════════════════════════════════════════
# 7. The button's own words, typed
# ════════════════════════════════════════════════════════

YARD_WORDS = [
    "raise a naval yard at Corsica",             # the Admiralty button's label
    "raise a naval yard in Corsica",
    "raise another naval yard at Corsica",
    "raise a dockyard at Corsica",
    "put up a shipyard in Corsica",
    "I want a dockyard in Corsica",
    "Naval yard at Corsica",
    "build naval yard in Corsica",               # the button's order, the control
    "construct a dockyard at Corsica",
    # the verbs a work is begun with (each drew a shrug)
    "establish a naval yard at Corsica", "found a dockyard at Corsica",
    "create a naval yard in Corsica", "make a naval yard at Corsica",
    "open a new dockyard in Corsica",
    # a navy yard and a ship yard (each laid a keel at Bordelais)
    "build a navy yard in Corsica", "raise a navy yard at Corsica",
    "build a ship yard in Corsica", "build a navy base at Corsica",
    # a port, a harbour, a naval base (each was refused with the machine's names)
    "build a port in Corsica", "build a harbour at Corsica", "build a harbor in Corsica",
    "build a naval base at Corsica",
]
KEEL_WORDS = ["build ships", "build a ship", "build some warships", "build the navy",
              "expand the navy", "raise a fleet", "build a ship of the line", "lay down two ships"]


class TestTheYardInTypedWords:

    @pytest.mark.parametrize("line", YARD_WORDS)
    def test_the_line_raises_the_yard(self, board, line):
        """"raise a naval yard at Corsica" was read as a levy: "No marshal is
        available to receive reinforcements at Corsica"."""
        world = new_game(board)
        assert _reads_as(world, line) == "build"
        reply = post(board, line, typed=True)
        assert reply.get("success") is True, (line, reply.get("message"))
        rising = M.world.regions["Corsica"].building_under_construction or {}
        assert rising.get("type") == naval.NAVAL_YARD_BUILDING, (line, rising)

    def test_the_yard_is_one_of_the_works_the_idiom_knows(self):
        assert DD.rewrite_build_idiom("raise a naval yard at Corsica") == "build naval yard in Corsica"
        assert DD.rewrite_build_idiom("raise a dockyard at Corsica") == "build dockyard in Corsica"
        assert DD.rewrite_build_idiom("put up a shipyard in Anjou") == "build shipyard in Anjou"
        assert DD.rewrite_build_idiom("raise another fort in Lorraine") == "build fort in Lorraine"
        assert DD.rewrite_build_idiom("put up a second depot at Paris") == "build depot in Paris"

    @pytest.mark.parametrize("line", [
        "raise infantry in Paris", "raise 5000 men at Lorraine", "raise the alarm",
        "raise a new corps in Paris", "is there a dockyard in Brittany", "raise another army",
    ])
    def test_a_levy_and_a_question_are_left_alone(self, line):
        assert DD.rewrite_build_idiom(line) == line

    def test_raise_infantry_is_still_a_levy(self, board):
        world = new_game(board)
        assert _reads_as(world, "raise infantry in Paris") == "recruit"

    @pytest.mark.parametrize("line", KEEL_WORDS)
    def test_the_ship_words_still_lay_a_keel(self, board, line):
        """The control of "a navy yard is a work": with no yard named the
        words for a ship are a keel still."""
        world = new_game(board)
        assert _reads_as(world, line) == "build_fleet"

    @pytest.mark.parametrize("line", ["build a navy yard in Corsica", "build a ship yard in Corsica",
                                      "construct a navy base at Corsica"])
    def test_a_yard_is_a_work_and_never_a_keel(self, board, line):
        world = new_game(board)
        ships = int(naval.get_fleet(world, "France")["ships"])
        assert _reads_as(world, line) == "build"
        post(board, line, typed=True)
        assert int(naval.get_fleet(M.world, "France")["ships"]) == ships

    @pytest.mark.parametrize("raw,work", [
        ("build a naval yard in corsica", "naval_yard"), ("build a navy yard in corsica", "naval_yard"),
        ("build a naval base at corsica", "naval_yard"), ("build a navy base at corsica", "naval_yard"),
        ("build a dockyard in corsica", "naval_yard"), ("build dock yards at corsica", "naval_yard"),
        ("build a shipyard in corsica", "naval_yard"), ("build a ship yard in corsica", "naval_yard"),
        ("build a harbour at corsica", "naval_yard"), ("build a harbor at corsica", "naval_yard"),
        ("build a port in corsica", "naval_yard"), ("build a new port in corsica", "naval_yard"),
        ("build another port in corsica", "naval_yard"), ("build a seaport in corsica", "naval_yard"),
        # a port named with "the" is a place, and the work beside it stands
        ("build a depot at the port of brittany", "supply_depot"),
        ("build a fort in porto", "fortification"), ("build a fort in portugal", "fortification"),
        ("build a market in the port", "market"), ("build stables in lorraine", "stables"),
        ("build a lighthouse in corsica", ""),
    ])
    def test_which_work_a_build_names(self, raw, work):
        assert EconomyExecutor._extract_building_type(None, {"raw_command": raw}) == work

    def test_the_idiom_knows_the_verbs_a_work_is_begun_with(self):
        assert DD.rewrite_build_idiom("establish a naval yard at Corsica") == "build naval yard in Corsica"
        assert DD.rewrite_build_idiom("found a dockyard at Corsica") == "build dockyard in Corsica"
        assert DD.rewrite_build_idiom("create a naval yard in Corsica") == "build naval yard in Corsica"
        assert DD.rewrite_build_idiom("make a supply depot at Lorraine") == "build supply depot in Lorraine"
        assert DD.rewrite_build_idiom("open a market in Paris") == "build market in Paris"
        assert DD.rewrite_build_idiom("start a fort at Lorraine") == "build fort in Lorraine"
        assert DD.rewrite_build_idiom("raise a navy yard at Corsica") == "build navy yard in Corsica"

    @pytest.mark.parametrize("line", [
        "make peace with Austria", "open the road to Vienna", "found a new army in Paris",
        "create an army called the Grand Battery", "start the attack at Lorraine",
        "establish a garrison at Lorraine", "make Ney a duke", "open negotiations with Austria in Vienna",
    ])
    def test_the_new_verbs_take_nothing_that_is_no_work(self, line):
        assert DD.rewrite_build_idiom(line) == line

    def test_a_work_the_game_does_not_know_is_refused_in_everyday_words(self, board):
        """It read: "Unknown building type. Valid types: supply_depot,
        fortification, training_ground, market, stables, naval_yard,
        watchtower"."""
        world = new_game(board)
        before = _still(world)
        reply = post(board, "build a lighthouse in Corsica", typed=True)
        assert reply.get("success") is False
        assert reply["message"] == (
            "I know no work by that name, Sire. A province can be given: supply depot, "
            "fortification, training ground, market, stables, naval yard or watchtower.")
        assert "_" not in reply["message"]
        assert _still(M.world) == before

    def test_the_refusal_lists_every_work_there_is(self):
        """One sentence for the order and the terms, read off the works' own
        table: a work added to the game is in it the same day."""
        line = unknown_work_line()
        for key in BUILDING_TYPES:
            assert key.replace("_", " ") in line, key
        assert line.endswith(" or watchtower.") and "_" not in line
        nowhere = type("Province", (), {"name": "Nowhere"})()
        assert can_build(None, nowhere, "lighthouse", "France") == (False, line, "")

    def test_establish_a_naval_yard_is_no_law(self):
        """"establish the artillery reserve" enacts a law; a yard is a work."""
        for yard in ("establish a naval yard at corsica", "establish the dockyard at corsica",
                     "institute a ship yard at anjou"):
            assert DD.rewrite_pass_a_law(yard) == yard
        assert DD.rewrite_pass_a_law("establish the artillery reserve") == "enact artillery reserve"


# ════════════════════════════════════════════════════════
# 8. The typed line's read-back of an order to the fleet
# ════════════════════════════════════════════════════════

FLEET_LINES = [
    "blockade the enemy", "blockade Britain", "set the fleet to blockade",
    "guard home waters", "bring the navy home", "bring the fleet back to port",
    "lift the blockade", "recall the fleet", "order the diversion",
    "Navy, blockade Britain", "Napoleon, blockade Britain", "Napoleon, guard home waters",
    "Napoleon, order the diversion", "Ney, blockade Britain", "Ney, order the diversion",
    "Ney, build ships", "blockade Vienna", "Napoleon, blockade Vienna",
    "the fleet is guarding home waters", "build ships", "Napoleon, build ships",
    "stop guarding home waters", "the navy should sortie", "station the fleet",
]
STAGES = {
    "on guard": dict(),
    "on blockade": dict(posture="blockade"),
    "at peace": dict(peace=True),
    "no fleet": dict(ships=0),
    "the feint sailed": dict(sailed_the_feint=True),
}


def _parts(read, role):
    return [p["text"] for p in read.get("parts") or [] if p.get("role") == role]


class TestTheReadBackOfAFleetOrder:

    @pytest.mark.parametrize("stage", sorted(STAGES))
    @pytest.mark.parametrize("line", FLEET_LINES)
    def test_the_reading_and_the_road_agree(self, board, line, stage):
        """The reading is asked FIRST and the line sent SECOND, typed, on one
        board (the census `tests/test_parse_preview_vs_command.py` keeps for
        the marshals' lines): an order read costs what was quoted, a refusal
        read spends nothing — and no line to the fleet asks for a marshal."""
        world = new_game(board, **STAGES[stage])
        read = reading(board, line)
        assert read["kind"] in ("order", "refusal"), (line, stage, read["kind"], read["parts"])
        before, pools = _still(world), _pools(world)
        reply = post(board, line, typed=True)
        if read["kind"] == "refusal":
            assert reply.get("success") is False, (line, stage, reply.get("message"))
            assert _still(M.world) == before, (line, stage)
            assert _parts(read, "cost") == ["free refusal"] and read["refusal"]
            return
        assert reply.get("success") is True, (line, stage, read["parts"], reply.get("message"))
        asks = reply.get("state") == "awaiting_clarification"
        assert asks == bool(_parts(read, "warn")), (line, stage, read["parts"])
        if asks:
            assert _parts(read, "warn")[0].startswith("asks first")
            assert _spent(pools) == {"military": 0, "admin": 0}
            assert _parts(read, "cost")[0].endswith("if confirmed")
            reply = post(board, reply["options"][0]["command"])
            assert reply.get("success") is True, (line, stage, reply.get("message"))
        spent = _spent(pools)
        assert spent[read["pool"]] == read["ap"] and sum(spent.values()) == read["ap"], (
            line, stage, read["ap"], read["pool"], spent)

    @pytest.mark.parametrize("line,head", [
        ("blockade the enemy", "The fleet · blockade the enemy"),
        ("Navy, blockade Britain", "The fleet · blockade the enemy"),
        ("Napoleon, blockade Britain", "The fleet · blockade the enemy"),
        ("order the diversion", "The fleet · the Grand Diversion"),
        ("Napoleon, order the diversion", "The fleet · the Grand Diversion"),
    ])
    def test_an_order_to_the_fleet_names_the_fleet_and_its_price(self, board, line, head):
        """It read "No marshal named — Berthier picks or asks"."""
        new_game(board)
        read = reading(board, line)
        assert read["kind"] == "order" and _parts(read, "head") == [head], read["parts"]
        assert (read["ap"], read["pool"]) == (1, "military")
        assert _parts(read, "cost")[0].startswith("1 action")

    def test_from_blockade_the_fleet_is_read_home(self, board):
        new_game(board, posture="blockade")
        for line in ("guard home waters", "bring the navy home", "lift the blockade"):
            read = reading(board, line)
            assert _parts(read, "head") == ["The fleet · back to home waters"], (line, read["parts"])
            assert _parts(read, "cost") == ["1 action"]

    def test_the_feint_reads_that_it_asks_first(self, board):
        new_game(board)
        read = reading(board, "order the diversion")
        assert _parts(read, "warn") == ["asks first — with its odds and what a failure costs"]
        assert _parts(read, "cost") == ["1 action if confirmed"]

    @pytest.mark.parametrize("stage,line,why", [
        ("on guard", "bring the navy home", "The fleet is in home waters already"),
        ("on blockade", "blockade the enemy", "The fleet is on blockade already"),
        ("on guard", "Ney, blockade Britain", "The fleet takes its orders from you, not from Ney"),
        ("on guard", "Ney, order the diversion", "The fleet takes its orders from you, not from Ney"),
        ("on guard", "Ney, build ships", "The fleet takes its orders from you, not from Ney"),
        ("on guard", "blockade Vienna", "A fleet cannot invest Vienna — to take a place, march on it"),
        ("on guard", "the fleet is guarding home waters",
         "That is a report, not an order — nothing goes to the fleet"),
        ("no fleet", "blockade the enemy", "We keep no fleet to give orders to"),
        ("no fleet", "order the diversion", "We keep no fleet to give orders to"),
        ("at peace", "order the diversion", "There is no enemy fleet to draw away"),
        ("on guard", "stop guarding home waters",
         "Name the fleet’s station — blockade the enemy, or home waters"),
        ("the feint sailed", "order the diversion",
         "The fleet sailed the feint this turn — she may try it again in 4 turns"),
    ])
    def test_a_refusal_is_read_in_plain_words(self, board, stage, line, why):
        new_game(board, **STAGES[stage])
        read = reading(board, line)
        assert read["kind"] == "refusal" and read["refusal"] == why, (read["kind"], read["parts"])
        assert (read["ap"], read["pool"]) == (0, "none")

    def test_a_keel_keeps_its_own_reading(self, board):
        """A keel is an administrative act: its reading was right and stays —
        and since FUN-6 (S16-18) it names the ship and its gold."""
        new_game(board)
        read = reading(board, "build ships")
        assert _parts(read, "head") == ["Lay down a ship of the line · 400 gold"], read["parts"]
        assert _parts(read, "cost") == ["1 admin action"]
        assert (read["ap"], read["pool"]) == (1, "admin")

    def test_a_marshals_own_orders_still_read_as_his(self, board):
        new_game(board)
        read = reading(board, "Ney, march to Lorraine")
        assert read["kind"] == "order" and read["marshal"] == "Ney", read["parts"]
        assert reading(board, "fortify")["kind"] == "needs_marshal"

    def test_a_landing_is_the_marshals_order_and_reads_so(self, board):
        new_game(board)
        read = reading(board, "land Lannes in Cornwall")
        assert _parts(read, "head") == ["Lannes · land in Cornwall"]
        assert (read["ap"], read["pool"]) == (2, "military")


# ════════════════════════════════════════════════════════
# 9. The Emperor is the Admiralty's master
# ════════════════════════════════════════════════════════

class TestTheEmperorOrdersTheFleet:

    def test_napoleon_named_the_fleet_takes_its_station(self, board):
        """It was refused: "The Admiralty takes its orders from the Emperor,
        Sire, not from a marshal in the field"."""
        new_game(board)
        reply = post(board, "Napoleon, blockade Britain", typed=True)
        assert reply.get("success") is True, reply.get("message")
        assert naval.get_fleet(M.world, "France")["posture"] == "blockade"

    def test_a_marshal_named_is_still_refused(self, board):
        world = new_game(board)
        before = _still(world)
        reply = post(board, "Ney, blockade Britain", typed=True)
        assert reply.get("success") is False
        assert "The Admiralty takes its orders from the Emperor" in reply["message"]
        assert _still(M.world) == before

    def test_the_emperor_cannot_send_the_fleet_against_a_city_either(self, board):
        world = new_game(board)
        before = _still(world)
        reply = post(board, "Napoleon, blockade Vienna", typed=True)
        assert reply.get("success") is False and "a fleet cannot invest a city" in reply["message"]
        assert _still(M.world) == before

    def test_napoleon_build_ships_typed_lays_the_keel(self, board):
        """Typed, it was held: "'build ships' — a marshal's order marches,
        holds, chases or supports; give that order by itself"."""
        world = new_game(board)
        ships = int(naval.get_fleet(world, "France")["ships"])
        read = reading(board, "Napoleon, build ships")
        assert not _parts(read, "nottaken"), read["parts"]
        reply = post(board, "Napoleon, build ships", typed=True)
        assert reply.get("success") is True, reply.get("message")
        assert int(naval.get_fleet(M.world, "France")["ships"]) == ships + 1

    def test_the_keel_is_no_tail_of_its_own_line(self):
        assert "build_fleet" in TL.FORBIDDEN_ACTIONS
        assert {"recruit", "build", "repair", "purchase_levy", "recruit_marshal"} < TL.FORBIDDEN_ACTIONS

    def test_a_keel_behind_a_march_is_still_held(self, board):
        """The control: a second order behind a marshal's is never dropped
        in silence."""
        world = new_game(board)
        before = _still(world)
        reply = post(board, "Ney, march to Lorraine and build ships", typed=True)
        assert reply.get("success") is False and "Not sent" in reply["message"]
        assert _still(M.world) == before


# ════════════════════════════════════════════════════════
# 10. The client draws what the game sends
# ════════════════════════════════════════════════════════

class TestTheClientDrawsThem:

    def _source(self, name):
        return (SCRIPTS / name).read_text(encoding="utf-8")

    def test_the_admiralty_book_draws_every_row_of_both_lists(self):
        ledger = self._source("strategic_ledger.gd")
        orders = ledger[ledger.index("func _render_admiralty_orders("):ledger.index("func _chip_row(")]
        assert 'var chips = adm.get("chips", [])' in orders
        assert "for chip in chips:\n\t\tbbcode += _chip_row(chip)" in orders
        assert 'var road = adm.get("expedition_chips", [])' in orders
        assert "for chip in road:\n\t\t\tbbcode += _chip_row(chip)" in orders

    def test_a_row_is_a_button_when_lit_and_its_reason_when_greyed(self):
        ledger = self._source("strategic_ledger.gd")
        row = ledger[ledger.index("func _chip_row("):ledger.index("func _render_laws_tab(")]
        assert 'Utils.bb_button_chip("do:" + str(chip.get("command", "")),' in row
        assert 'var why = str(chip.get("reason", "not available"))' in row
        assert 'var cost_note = str(chip.get("cost_note", ""))' in row
        assert 'var note = str(chip.get("note", ""))' in row

    def test_the_province_panel_builds_the_three_orders_this_file_presses(self):
        panel = self._source("region_panel.gd")
        assert 'Utils.bb_button_chip("do:build naval yard in " + _region,' in panel
        assert 'var yard = terms.get("naval_yard", {})' in panel
        assert 'Utils.bb_button_chip("do:build ships",' in panel
        assert 'var yards = overlay.get("player_dockyards", [])' in panel
        assert 'var ship_why = str(overlay.get("ship_build_refusal", ""))' in panel
        assert 'Utils.bb_button_chip("do:land " + who + " in " + _region,' in panel
        assert 'var landings = naval.get("expedition_landings", {})' in panel
        assert 'var blocked = naval.get("expedition_blocked", {})' in panel

    def test_the_two_button_question_is_drawn_from_the_games_options(self):
        popup = self._source("clarification_popup.gd")
        assert 'var options = data.get("options", [])' in popup
        assert "for option in options:" in popup
        assert "func _options_carry_cancel(options: Array) -> bool:" in popup


# ════════════════════════════════════════════════════════
# 11. The rows filed (docs/BUG_FIXES.md, S16-17 and S16-18), CLOSED at
#     Session FUN-6 (December 20, 2026)
# ════════════════════════════════════════════════════════

class TestTheRowsFiled:
    """Each is the row's own behaviour test, closed at Session FUN-6."""

    @pytest.mark.parametrize("line", ["fleet, put to sea", "set the fleet posture", "order the fleet out"])
    def test_a_fleet_line_with_no_station_is_answered_as_the_fleets(self, board, line):
        """S16-17, CLOSED at Session FUN-6: it asked "There is no Marshal
        'fleet' …" and offered "Soult, put to sea", or shrugged naming
        marshals. The fleet's two stations, their buttons, free, no marshal."""
        world = new_game(board)
        before = _still(world)
        reply = post(board, line, typed=True)
        message = str(reply.get("message") or "")
        assert reply.get("state") != "awaiting_clarification", message[:160]
        assert "Blockade the enemy" in message and "home waters" in message, message[:200]
        assert "THE ADMIRALTY" in message and "Soult" not in message, message
        assert _still(M.world) == before

    def test_the_reading_of_a_yard_names_the_work_and_its_gold(self, board):
        """S16-18, CLOSED at Session FUN-6: it read "Build · Corsica · 1 admin
        action" for a yard of 1,200 gold."""
        new_game(board)
        read = reading(board, "build naval yard in Corsica")
        text = " · ".join(part["text"] for part in read["parts"])
        assert "naval yard" in text.lower() and f"{YARD_COST:,}" in text, text

    def test_the_reading_of_a_keel_we_cannot_pay_for_is_a_refusal(self, board):
        """S16-18, CLOSED at Session FUN-6: it read "Lay down ships · 1 admin
        action", and the game then refused it, free ("A ship of the line
        costs 400g — the treasury holds 100g")."""
        new_game(board, gold=100)
        read = reading(board, "build ships")
        assert read["kind"] == "refusal", read["parts"]
        text = " · ".join(part["text"] for part in read["parts"])
        assert "400 gold" in text and "100 gold" in text and int(read["ap"]) == 0, read
