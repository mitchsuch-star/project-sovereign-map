"""Row FUN, S16 (December 15, 2026) — FUN5-39's and FUN5-80's wider tests.

FUN5-39: no sentence a player reads counts ships as "sail". The row's census
(`tests/test_fun5_the_sea_made_plain.py`, its strict xfail promoted) reads the
source; held here are the SENTENCES themselves, read off the real game, and
the same-word siblings the census could not see (the letters' authored lines,
the tutorial's "SHUT").

FUN5-80: a landing's hover names only a shore France is allowed to march to.
`naval.nearest_embark_shore` walked every land road, so from Lorraine in the
1805 opening it named Oldenburg — Hanover's, at peace. It now keeps to roads
the corps may march (`can_enter_territory`, the movement seams' own rule; a
strait closed to him is no road), and among shores equally near names ours
before a friend's, a friend's before the enemy's. Held here:

  * the opening's answers, and the board read again when war or peace changes;
  * soil he may not enter is neither named nor walked THROUGH;
  * a closed strait is no road;
  * every corps of every court gets the same answer as a second, independent
    walk — on four boards (golden rule 5: the rule is the enemy's too);
  * the sentences that carry the answer: the corps' own reason, the dimmed
    landing button's reason, and the hover that ends "march one there".
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from backend.game_logic import affairs, dispatch, moments, naval
from backend.game_logic.diplomacy import can_enter_territory, set_diplomatic_state
from backend.models.world_state import WorldState

SCENARIO = os.path.join("godot-client", "project-sovereign", "assets", "maps", "europe_1805.json")
_ROOT = Path(__file__).resolve().parents[1]
_CLIENT = _ROOT / "godot-client" / "project-sovereign"


@pytest.fixture(scope="module")
def _booted():
    return WorldState.from_scenario(SCENARIO)


@pytest.fixture()
def world(_booted):
    return WorldState.from_dict(_booted.to_dict())


def _a_small_corps(world):
    """The live game's gun corps (Marmont, FUN-B5) stands at Lorraine, small
    enough for the transports; the suite boots without the guns, so Soult's
    corps is cut to a size the Admiralty may counsel — the same case."""
    soult = world.marshals["Soult"]
    assert soult.location == "Lorraine"
    soult.strength = 9000
    return soult


def _reread(world):
    """A test moved a border by hand: drop what the board had remembered."""
    world.invalidate_bloc_members_cache()
    world._evac_direction_cache = None


# ── FUN5-80: the shore he may march to ────────────────────────────────────

def _every_road(world, start):
    """Marches from `start` over EVERY land road (no rule but "not the sea")."""
    dist = {start: 0}
    frontier = [start]
    while frontier:
        nxt = []
        for here in frontier:
            for adj in world.regions[here].adjacent_regions:
                if adj in dist or adj not in world.regions or naval.is_sea_link(world, here, adj):
                    continue
                dist[adj] = dist[here] + 1
                nxt.append(adj)
        frontier = nxt
    return dist


def _his_roads(world, nation, start):
    """Marches from `start` over the roads a corps of `nation` standing there
    may march — written apart from `nearest_embark_shore` (a table of
    distances, not a level walk): no sea link, no soil he may not enter, no
    strait the crossing gate closes to him."""
    dist = {start: 0}
    frontier = [start]
    while frontier:
        nxt = []
        for here in frontier:
            for adj in world.regions[here].adjacent_regions:
                if adj in dist or adj not in world.regions or naval.is_sea_link(world, here, adj):
                    continue
                holder = world.regions[adj].controller
                if not can_enter_territory(world, nation, holder, mover_location=start):
                    continue
                if not naval.crossing_check(world, nation, here, adj, words=False)["allowed"]:
                    continue
                dist[adj] = dist[here] + 1
                nxt.append(adj)
        frontier = nxt
    return dist


def _second_walk(world, nation, start):
    """The answer `nearest_embark_shore` owes, from `_his_roads`."""
    yards = naval.controlled_dockyards(world, nation)

    def whose(province):
        holder = world.regions[province].controller
        if holder == nation:
            return 0
        return 2 if (holder and world.is_at_war(nation, holder)) else 1

    shores = [(d, whose(p), p) for p, d in _his_roads(world, nation, start).items()
              if 0 < d <= naval.SHORE_SEARCH_DEPTH and naval._embark_at(world, nation, p, yards)]
    if not shores:
        return None
    d, _, p = min(shores)
    return d, p


def _boards(booted):
    """Four boards: the opening; France at peace with Austria; France at war
    with Hanover; Flanders in a neutral's hands."""
    opening = WorldState.from_dict(booted.to_dict())
    peace = WorldState.from_dict(booted.to_dict())
    set_diplomatic_state(peace, "France", "Austria", "PEACE", reason="S16 test")
    _reread(peace)
    war = WorldState.from_dict(booted.to_dict())
    set_diplomatic_state(war, "France", "Hanover", "WAR", reason="S16 test")
    _reread(war)
    shut = WorldState.from_dict(booted.to_dict())
    set_diplomatic_state(shut, "France", "Hanover", "WAR", reason="S16 test")
    shut.regions["Flanders"].controller = "Prussia"
    _reread(shut)
    return {"the opening": opening, "peace with Austria": peace,
            "war with Hanover": war, "Flanders shut": shut}


class TestTheShoreHeMayMarchTo:
    def test_from_lorraine_it_is_a_french_yard(self, world):
        """The row's own case: it named Oldenburg (3 provinces), Hanover's."""
        assert world.get_diplomatic_state("France", "Hanover") == "PEACE"
        assert world.regions["Oldenburg"].controller == "Hanover"
        assert _every_road(world, "Lorraine")["Oldenburg"] == 3
        assert naval.nearest_embark_shore(world, "France", "Lorraine") == (4, "Normandy")

    def test_the_board_is_read_again_when_war_comes(self, world):
        """At war with Hanover he MAY march to Oldenburg, and it is nearer."""
        set_diplomatic_state(world, "France", "Hanover", "WAR", reason="S16 test")
        _reread(world)
        assert naval.nearest_embark_shore(world, "France", "Lorraine") == (3, "Oldenburg")

    def test_the_board_is_read_again_when_peace_comes(self, world):
        """Bernadotte at Franconia is two marches from Carniola, Austria's —
        an enemy shore he may march to. At peace with Austria he may not."""
        assert naval.nearest_embark_shore(world, "France", "Franconia") == (2, "Carniola")
        set_diplomatic_state(world, "France", "Austria", "PEACE", reason="S16 test")
        _reread(world)
        assert naval.nearest_embark_shore(world, "France", "Franconia") == (3, "Piedmont")

    def test_the_road_home_is_his_only_if_he_is_stranded(self, world):
        """A peace opens a road home through the old enemy's land for a corps
        it strands there, and for no other. Soult, standing in Austrian Tyrol
        when the peace is signed, may march to Carniola next door; Bernadotte
        at Franconia, on an ally's soil, may not go that way (the test above)."""
        soult = _a_small_corps(world)
        soult.location = "Tyrol"
        _reread(world)
        assert world.regions["Tyrol"].controller == "Austria"
        set_diplomatic_state(world, "France", "Austria", "PEACE", reason="S16 test")
        _reread(world)
        assert can_enter_territory(world, "France", "Austria", mover_location="Tyrol")
        assert not can_enter_territory(world, "France", "Austria", mover_location="Franconia")
        assert not can_enter_territory(world, "France", "Austria", ignore_evacuation=True)
        assert naval.nearest_embark_shore(world, "France", "Tyrol") == (1, "Carniola")
        assert naval.nearest_embark_shore(world, "France", "Franconia") == (3, "Piedmont")

    def test_soil_he_may_not_enter_is_not_walked_through(self, world):
        """At war with Hanover the three-march road to Oldenburg runs through
        Flanders. With Flanders in a neutral's hands that road is closed: by
        every road Oldenburg is still three marches, by HIS roads four — and
        at four a French yard comes first."""
        set_diplomatic_state(world, "France", "Hanover", "WAR", reason="S16 test")
        world.regions["Flanders"].controller = "Prussia"
        _reread(world)
        assert world.get_diplomatic_state("France", "Prussia") == "PEACE"
        assert _every_road(world, "Lorraine")["Oldenburg"] == 3
        assert _his_roads(world, "France", "Lorraine")["Oldenburg"] == 4
        assert naval.nearest_embark_shore(world, "France", "Lorraine") == (4, "Normandy")

    def test_among_shores_equally_near_ours_comes_first(self, world):
        """Four marches from Lorraine stand two French yards, two clients'
        shores (Holland's Friesland, the kingdom of Italy's Piedmont) and
        Austrian Carniola. The answer is a yard — and with the yards gone, a
        friend's shore before the enemy's, though "Carniola" sorts first."""
        yards = naval.controlled_dockyards(world, "France")
        near = {p for p, d in _his_roads(world, "France", "Lorraine").items()
                if d == 4 and naval._embark_at(world, "France", p, yards)}
        assert near == {"Normandy", "Provence", "Friesland", "Piedmont", "Carniola"}, near
        assert naval.nearest_embark_shore(world, "France", "Lorraine") == (4, "Normandy")
        assert naval.nearest_embark_shore(world, "France", "Lorraine", yards=set()) == (4, "Friesland")
        assert world.is_at_war("France", "Austria") and not world.is_at_war("France", "Holland")
        assert sorted(near)[0] == "Carniola"

    def test_a_closed_strait_is_no_road(self, world, monkeypatch):
        """From Paris the yard is Normandy, one march. Were that road a strait
        closed to France, it would be no road; open, it is the road again."""
        assert naval.nearest_embark_shore(world, "France", "Paris") == (1, "Normandy")
        monkeypatch.setattr(naval._seas, "is_strait",
                            lambda w, a, b: {a, b} == {"Paris", "Normandy"})
        monkeypatch.setattr(naval, "crossing_allowed", lambda w, n, a, b: False)
        steps, shore = naval.nearest_embark_shore(world, "France", "Paris")
        assert (steps, shore) != (1, "Normandy") and steps > 1, (steps, shore)
        monkeypatch.setattr(naval, "crossing_allowed", lambda w, n, a, b: True)
        assert naval.nearest_embark_shore(world, "France", "Paris") == (1, "Normandy")

    def test_shut_in_on_every_side_there_is_no_shore(self, world):
        """A start whose every neighbour is closed to him (Hanover, a Baltic
        shore our ships do not sail, ringed by courts at peace): no shore,
        never a name he cannot reach."""
        assert naval.nearest_embark_shore(world, "France", "Hanover") is None
        soult = _a_small_corps(world)
        soult.location = "Hanover"
        _reread(world)
        assert naval.embark_reason(world, soult) == (
            "a shore of the Baltic, which our ships do not sail; no shore within reach")
        assert naval.landing_blocker_line(world, soult) == (
            "our ships do not sail the Baltic, and no shore he can sail from is within reach")
        # by every road there ARE shores near; none is his to march to
        yards = naval.controlled_dockyards(world, "France")
        assert any(d <= 3 and naval._embark_at(world, "France", p, yards)
                   for p, d in _every_road(world, "Hanover").items() if d)

    def test_every_corps_of_every_court_on_four_boards(self, _booted):
        """The walk and a second, independent walk agree for every corps on
        the board, whoever commands it; every shore named is one its court may
        enter, by a road of exactly that many marches."""
        asked = named = 0
        for label, board in _boards(_booted).items():
            for marshal in board.marshals.values():
                where = (label, marshal.nation, marshal.location)
                found = naval.nearest_embark_shore(board, marshal.nation, marshal.location)
                assert found == _second_walk(board, marshal.nation, marshal.location), where
                asked += 1
                if found is None:
                    continue
                named += 1
                steps, shore = found
                holder = board.regions[shore].controller
                assert can_enter_territory(board, marshal.nation, holder,
                                           mover_location=marshal.location), (where, shore, holder)
                assert _his_roads(board, marshal.nation, marshal.location)[shore] == steps, where
        assert asked >= 90 and named >= 30, (asked, named)


class TestTheSentencesCarryIt:
    def test_the_corps_own_reason_and_the_dimmed_buttons(self, world):
        soult = _a_small_corps(world)
        assert naval.embark_reason(world, soult) == (
            "inland; nearest shore 4 provinces (Normandy)")
        assert naval.landing_blocker_line(world, soult) == (
            "he stands inland — the nearest shore he can sail from is Normandy, 4 marches away")

    def test_the_hover_that_ends_march_one_there(self, world):
        """Every landing the panel withholds says why; none sends a corps to a
        shore France may not enter."""
        _a_small_corps(world)
        reasons = naval.expedition_blocked_reasons(world, "France")
        there = {why for why in reasons.values() if why.endswith(" — march one there")}
        assert there, sorted(set(reasons.values()))[:3]
        closed = sorted(name for name, region in world.regions.items()
                        if region.controller and region.controller != "France"
                        and not can_enter_territory(world, "France", region.controller,
                                                    ignore_evacuation=True))
        assert "Oldenburg" in closed and len(closed) > 20
        for why in there:
            assert "Soult at Lorraine — inland; nearest shore 4 provinces (Normandy)" in why, why
            named = re.findall(r"nearest shore \d+ provinces? \(([^)]+)\)", why)
            assert named and not set(named) & set(closed), why

    def test_the_admiraltys_terms_carry_it_too(self, world):
        _a_small_corps(world)
        text = json.dumps(naval.build_admiralty_report(world), default=str, ensure_ascii=False)
        assert "Oldenburg" not in text and "nearest shore 4 provinces (Normandy)" in text
        for shore in re.findall(r"nearest shore \d+ provinces? \(([^)]+)\)", text):
            holder = world.regions[shore].controller
            assert can_enter_territory(world, "France", holder, ignore_evacuation=True), shore


# ── FUN5-39: ships are counted as ships ───────────────────────────────────

class TestShipsAreCountedAsShips:
    def test_the_words_for_a_count(self):
        assert moments.sail_words(1) == "one ship of the line"
        assert moments.sail_words(5) == "five ships of the line"
        assert moments.sail_words(22) == "22 ships of the line"

    def test_the_loss_names_ships(self):
        action = {"losses": {"France": {"France": 1}, "Britain": {"Britain": 2}}}
        assert naval.losses_sentence(action, "France") == "France loses 1 ship"
        action["losses"]["France"]["France"] = 9
        assert naval.losses_sentence(action, "France") == "France loses 9 ships"

    @pytest.mark.parametrize("lost, words", [(1, "1 ship lost"), (22, "22 ships lost")])
    def test_the_dispatch_counts_the_lost_as_ships(self, lost, words):
        for kind in ("trafalgar", "fleet_action"):
            text = dispatch._format_dispatch_event_text(kind, {
                "winner": "Britain", "loser": "France", "winner_admiral": "Nelson",
                "loser_admiral": "Villeneuve", "loser_ships_lost": lost,
                "loser_losses_sentence": f"France loses {lost}", "banner": "TRAFALGAR"})
            assert "{" not in text, text
            assert words in text and " sail" not in text, (kind, text)

    def test_the_haiti_letter_reads_ships(self, world):
        """The letter's two authored lines (the scenario's own words) and the
        board's line (the game's)."""
        text = Path(SCENARIO).read_text(encoding="utf-8")
        assert "Five ships are five ships, Sire; Boulogne counts them too." in text
        assert "all five ships; Ferrand has his men" in text
        assert not re.search(r"\b(?:five|all five) sail\b", text)
        fixture = (_ROOT / "tests" / "fixtures" / "affairs_block.json").read_text(encoding="utf-8")
        assert "Five ships are five ships" in fixture and "five sail" not in fixture.lower()
        assert affairs is not None

    def test_the_help_and_the_notes_say_fighting_strength(self, world):
        notes = " ".join(naval.build_admiralty_report(world).get("expedition_notes") or [])
        assert "fighting strength — ships × readiness" in notes
        assert "effective = sail" not in notes and "sail" not in notes.replace("sails", "")

    def test_the_client_says_ships(self):
        diorama = (_CLIENT / "scripts" / "battle_diorama.gd").read_text(encoding="utf-8")
        assert '" SHIPS LOST"' in diorama and "SAIL LOST" not in diorama
        bar = (_CLIENT / "scripts" / "top_bar.gd").read_text(encoding="utf-8")
        assert 'text += " ship" if ships == 1 else " ships"' in bar
        ledger = (_CLIENT / "scripts" / "strategic_ledger.gd").read_text(encoding="utf-8")
        assert "trade halved by enemy ships" in ledger and "under enemy sail" not in ledger

    def test_the_tutorial_draws_a_crossing_closed(self):
        """FUN5-61's sibling: the one screen that still said "SHUT"."""
        text = (_CLIENT / "scripts" / "tutorial_overlay.gd").read_text(encoding="utf-8")
        assert "CLOSED in crimson" in text and "SHUT" not in text
