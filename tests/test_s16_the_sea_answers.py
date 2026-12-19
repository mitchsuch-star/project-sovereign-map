"""Row FUN, S16 (December 14, 2026) — the sea answers: FUN5-81's wider tests.

The user's play of FUN-5, in his words: "how do you move navy to strait".

No ship is moved in this game. A fleet is one record per court; it sails
every sea where that court holds a dockyard (or keeps an authored station),
at its full strength in each, and a keel laid at any yard joins it. A strait
is closed only while the fleets of courts AT WAR with us are the stronger in
its sea. The closed strait's hover named a yard the Admiralty's button did
not, never said how a fleet comes to a sea, and left out the plainest way
through — peace. Typed, his question opened the whole Admiralty reference;
"move the fleet to the Mediterranean" answered "Region 'Mediterranean' not
found"; "why is the Strait of Messina closed" drew Berthier's shrug.

What is held here (`tests/test_fun5_the_sea_made_plain.py` holds the row's
promoted strict xfail):

  * every closed strait names the peace that opens it, and that peace really
    opens it at the gate (`seas.peace_that_opens`, `naval.crossing_check`);
  * its ways say a fleet is never moved and whether ours sails that sea;
  * ONE yard: the keel button, the order's receipt, the fleet's piece, the
    map's payload and the strait's ways move together (`naval.keel_yard`);
  * "how far building is" is the game's own arithmetic, proved by PLAYING it
    with the yards' and the crews' own functions (`seas.building_to_open`);
  * a gate that reads `allowed` alone builds no words, and words change no
    verdict (`words=False`);
  * the typed lines: a line that would move a fleet, a strait asked by name,
    a crossing asked by its far shore, every crossing at once — answered
    free, the board unmoved (`ai/sea_desk.py`, `ai/state_desk.py`);
  * the Admiralty's own orders stay its own; "is the sound on" asks of the
    music; no order to a marshal reaches the desk.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.ai import sea_desk
from backend.ai.first_contact import answer_first_contact, first_contact_route
from backend.commands.executor import CommandExecutor
from backend.commands.parser import CommandParser
from backend.game_logic import naval, seas
from backend.game_logic.diplomacy import set_diplomatic_state
from backend.models.world_state import WorldState
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

SCENARIO = os.path.join("godot-client", "project-sovereign", "assets", "maps", "europe_1805.json")
_ROOT = Path(__file__).resolve().parents[1]
_CLIENT = _ROOT / "godot-client" / "project-sovereign"

# the courts whose peace opens each strait closed at the 1805 opening
PEACE = {
    "the Dardanelles": ["Britain"],
    "the Strait of Bonifacio": ["Britain"],
    "the Strait of Gibraltar": ["Britain"],
    "the Strait of Messina": ["Britain"],
    "the Belt": ["Britain", "Russia"],
    "the Sound": ["Britain", "Russia"],
}
NEVER = "A fleet is never moved: it sails every sea where its country holds a dockyard"


@pytest.fixture(scope="module")
def _booted():
    return WorldState.from_scenario(SCENARIO)


@pytest.fixture()
def world(_booted):
    return WorldState.from_dict(_booted.to_dict())


def _copy(world):
    return WorldState.from_dict(world.to_dict())


def _row(world, name):
    return next(r for r in seas.strait_rows(world, "France") if r["name"] == name)


def _yards_named(world, text):
    return sorted(y for y in naval.all_dockyard_provinces(world) if y in str(text))


# ═══════════════════════════════════════════════════════════════════════════
# 1. The hover: what opens a closed strait
# ═══════════════════════════════════════════════════════════════════════════

class TestTheHoverSaysWhatOpensIt:

    def test_the_six_straits_closed_at_the_opening(self, world):
        rows = seas.strait_rows(world, "France")
        assert {r["name"] for r in rows if not r["open"]} == set(PEACE)
        assert [r["name"] for r in rows if r["open"]] == ["the Bosphorus"]
        assert _row(world, "the Bosphorus")["ways"] == ""

    @pytest.mark.parametrize("name", sorted(PEACE))
    def test_a_closed_strait_names_the_peace_that_opens_it(self, world, name):
        row = _row(world, name)
        assert seas.peace_that_opens(world, "France", row["sea"]) == PEACE[name]
        assert f"To open it, make peace with {' and '.join(PEACE[name])};" in row["ways"], row["ways"]

    @pytest.mark.parametrize("name", sorted(PEACE))
    def test_the_peace_it_names_really_opens_it(self, world, name):
        """The words against the GATE: peace with each court named, in turn —
        closed until the last of them, open after it."""
        row = _row(world, name)
        a, b = row["link_a"], row["link_b"]
        assert not naval.crossing_check(world, "France", a, b)["allowed"]
        courts = PEACE[name]
        for court in courts[:-1]:
            set_diplomatic_state(world, "France", court, "PEACE", reason="S16 test")
            assert not naval.crossing_check(world, "France", a, b)["allowed"], (
                f"{name} opened before peace with {courts[-1]}")
        set_diplomatic_state(world, "France", courts[-1], "PEACE", reason="S16 test")
        assert naval.crossing_check(world, "France", a, b)["allowed"], name

    def test_a_sea_no_enemy_holds_asks_no_peace(self, world):
        assert seas.peace_that_opens(world, "France", "black_sea") == []

    def test_the_peace_stops_at_the_court_that_tips_the_sea(self, world):
        """With a dockyard of ours on the Baltic, Russia's fleet alone is the
        weaker there: the hover asks peace with Britain and NOT with Russia
        — and that one peace really opens the Sound."""
        world.regions["Copenhagen"].controller = "France"
        ours = seas.sea_strength(world, "France", "baltic", "Britain")
        russia = seas.sea_strength(world, "Russia", "baltic", "France", leaving=["Britain"])
        assert 0 < russia < ours, (russia, ours)
        assert seas.peace_that_opens(world, "France", "baltic") == ["Britain"]
        row = _row(world, "the Sound")
        assert not row["open"]
        assert "To open it, make peace with Britain; or build warships at " in row["ways"], (
            row["ways"])
        assert "Russia" not in row["ways"], row["ways"]
        set_diplomatic_state(world, "France", "Britain", "PEACE", reason="S16 test")
        assert naval.crossing_check(world, "France", row["link_a"], row["link_b"])["allowed"]

    def test_the_ways_say_a_fleet_is_never_moved_and_whether_ours_sails_there(self, world):
        for row in seas.strait_rows(world, "France"):
            if row["open"]:
                continue
            ways = row["ways"]
            assert ways.startswith(f"An army crosses {row['name']} only while no enemy "
                                   f"fleet holds its sea. {NEVER}"), ways
            if row["sea"] == "mediterranean":
                assert f"{NEVER}, and ours sails the Mediterranean already." in ways
                assert "a ship built at any of our dockyards joins the one fleet" in ways
            else:
                assert f"{NEVER}, and we hold none on the Baltic." in ways
                assert "take a dockyard on the Baltic, and our fleet sails it too" in ways
                assert "build warships at" not in ways, ways

    def test_what_a_dockyard_on_that_sea_would_count_is_what_it_then_counts(self, world):
        """The Baltic's hover: "they would count 32 to their 110 today" — take
        a dockyard there (Copenhagen, of a court not at war) and our side
        counts that figure, theirs the same."""
        ways = _row(world, "the Sound")["ways"]
        theirs = seas.sea_strength(world, "Britain", "baltic", "France")
        assert seas.sea_strength(world, "France", "baltic", "Britain") == 0
        assert seas.building_to_open(world, "France", "baltic", "Britain") is None
        world.regions["Copenhagen"].controller = "France"
        ours = seas.sea_strength(world, "France", "baltic", "Britain")
        assert ours > 0
        assert seas.sea_strength(world, "Britain", "baltic", "France") == theirs
        assert (f"Building alone will not open it: our ships count on the Baltic only once we "
                f"hold a dockyard there (they would count {ours:.0f} to their {theirs:.0f} "
                f"today).") in ways, ways

    def test_a_court_with_no_navy_is_not_told_to_build(self, world):
        del world.fleets["France"]
        ways = _row(world, "the Strait of Messina")["ways"]
        assert f"{NEVER}, and we keep no navy." in ways, ways
        assert "build warships" not in ways and "Building alone" not in ways, ways

    def test_the_seam_down_keeps_the_old_rule_in_plain_words(self, world, monkeypatch):
        """Every fleet counts in every sea (FUN5-72): no "takes a dockyard on
        that sea", the one yard still named."""
        monkeypatch.setattr(seas, "a_fleet_counts_only_in_its_own_seas", lambda: False)
        ways = _row(world, "the Strait of Messina")["ways"]
        assert "build warships at Bordelais (400 gold a ship)" in ways, ways
        assert "take a dockyard on" not in ways and "sails every sea where" not in ways, ways


# ═══════════════════════════════════════════════════════════════════════════
# 2. ONE yard
# ═══════════════════════════════════════════════════════════════════════════

class TestOneYard:

    @staticmethod
    def _surfaces(world):
        chip = next((c for c in naval.build_admiralty_report(world).get("chips", [])
                     if c.get("command") == "build ships"), {})
        piece = next((p for p in naval.fleet_pieces(world) if p["nation"] == "France"), {})
        payload = str(naval.map_naval_overlay(world).get("keel_yard") or "")
        receipt = CommandExecutor()._naval._execute_build_fleet(   # on a copy: a keel is laid
            {"action": "build_fleet", "raw_command": "build ships"}, {"world": _copy(world)})
        laid = str(receipt.get("message") or "").split(" (")[0] if receipt.get("success") else ""
        return {
            "the keel button": _yards_named(world, chip.get("label", "")),
            "the order's receipt": _yards_named(world, laid),
            "the fleet's piece": [str(piece["station"])] if piece.get("station") else [],
            "the map's payload": [payload] if payload else [],
            "the strait's ways": _yards_named(world, _row(world, "the Strait of Messina")["ways"]),
            "the typed answer": _yards_named(world, sea_desk.answer(world, "how do I move the fleet")),
        }

    def test_every_surface_names_the_keel_yard(self, world):
        assert naval.keel_yard(world, "France") == "Bordelais"
        assert set(map(tuple, self._surfaces(world).values())) == {("Bordelais",)}, (
            self._surfaces(world))

    def test_every_surface_reads_the_one_rule(self, world, monkeypatch):
        """They can never name two: every surface asks `naval.keel_yard`. With
        the rule answering another yard of ours, all six follow it."""
        monkeypatch.setattr(naval, "keel_yard",
                            lambda _world, nation: "Provence" if nation == "France" else "")
        assert set(map(tuple, self._surfaces(world).values())) == {("Provence",)}, (
            self._surfaces(world))

    def test_they_move_together_when_the_yard_is_lost(self, world):
        world.regions["Bordelais"].controller = "Britain"
        yard = naval.keel_yard(world, "France")
        assert yard and yard != "Bordelais"
        assert set(map(tuple, self._surfaces(world).values())) == {(yard,)}, self._surfaces(world)

    def test_none_is_named_when_we_hold_none(self, world):
        for yard in naval.controlled_dockyards(world, "France"):
            world.regions[yard].controller = "Britain"
        assert naval.keel_yard(world, "France") == ""
        surfaces = self._surfaces(world)
        assert set(map(tuple, surfaces.values())) == {()}, surfaces
        ways = _row(world, "the Strait of Messina")["ways"]
        assert "build warships at" not in ways, ways
        assert f"{NEVER}, and we hold none on the Mediterranean." in ways, ways

    def test_the_keel_yard_is_the_first_we_hold_by_the_alphabet(self, world):
        held = naval.controlled_dockyards(world, "France")
        assert held == sorted(held) and naval.keel_yard(world, "France") == held[0]
        assert naval.keel_yard(world, "Austria") == ""      # ports, and no yard


# ═══════════════════════════════════════════════════════════════════════════
# 3. How far building is — the game's own arithmetic, played
# ═══════════════════════════════════════════════════════════════════════════

def _play_the_building(world, sea, commander, cap=3000):
    """(ships laid, turns): lay keels at the yards' own rate and turn the
    crews' own tick until France's side matches the holder's in `sea`. Every
    other fleet is held as it stands today (`seas.building_to_open`'s word)."""
    rec = naval.get_fleet(world, "France")
    held = {n: dict(r) for n, r in naval.iter_fleet_records(world) if n != "France"}

    def short():
        return (seas.sea_strength(world, commander, sea, "France")
                > seas.sea_strength(world, "France", sea, commander) + 1e-9)

    if not short():
        return 0, 0
    laid = turns = 0
    while turns < cap:
        turns += 1
        rec["built_this_turn"] = 0
        while int(rec["built_this_turn"]) < naval.build_rate(world, "France"):
            assert naval.check_build_fleet(world, "France") is None
            naval.lay_down_ship(world, "France")
            laid += 1
            if not short():
                return laid, turns
        naval._readiness_tick(world)
        for nation, was in held.items():
            now = naval.get_fleet(world, nation)
            now.clear()
            now.update(was)
        if not short():
            return laid, turns
    raise AssertionError("the play never matched them")


def _board(world, which):
    ours, britain = naval.get_fleet(world, "France"), naval.get_fleet(world, "Britain")
    if which == "Britain at guard":         # no blockade on us: two keels a turn, crews drill
        britain["posture"] = "guard"
    elif which == "no ship of ours":
        ours["ships"] = 0
    elif which == "a weaker Royal Navy":
        britain["ships"] = 60
    elif which == "no ally at sea":         # the match lies well past the blockade's lifting
        for ally in ("Spain", "Holland"):
            naval.get_fleet(world, ally)["ships"] = 0
    elif which == "crews already worn down":
        ours["readiness"] = 45
    elif which == "a drilled fleet a little short":
        ours["ships"], ours["readiness"] = 84, 100
    else:
        assert which == "the opening"


class TestHowFarBuildingIs:

    BOARDS = ["the opening", "Britain at guard", "no ship of ours", "a weaker Royal Navy",
              "no ally at sea", "crews already worn down", "a drilled fleet a little short"]

    @pytest.mark.parametrize("which", BOARDS)
    @pytest.mark.parametrize("sea", ["mediterranean", "atlantic"])
    def test_the_count_is_the_play(self, world, which, sea):
        _board(world, which)
        commander, _theirs = seas.commander_of(world, sea, "France")
        assert commander == "Britain"
        said = seas.building_to_open(world, "France", sea, commander)
        assert said == _play_the_building(_copy(world), sea, commander), which

    def test_the_boards_differ(self, world):
        """The boards are so many different plays (none of them a no-op)."""
        seen = set()
        for which in self.BOARDS:
            board = _copy(world)
            _board(board, which)
            seen.add(seas.building_to_open(board, "France", "mediterranean", "Britain"))
        assert len(seen) == len(self.BOARDS), seen

    def test_a_lifting_blockade_is_counted(self, world):
        """A fleet built large enough is no longer blockaded (the watch must
        be 1.25 times it): from then the yards lay two keels a turn and the
        crews drill, so the turns fall well short of the ships. Read as if
        the blockade held to the end, it would be a turn a ship."""
        _board(world, "no ally at sea")
        assert naval.is_blockaded(world, "France")
        ships, turns = seas.building_to_open(world, "France", "mediterranean", "Britain")
        assert turns < ships, (ships, turns)
        held = seas.building_to_open(world, "France", "mediterranean", "Britain", watch=1e9)
        assert held[0] == held[1] and held[0] > ships + 20, (held, ships, turns)

    def test_the_hover_says_the_plays_figures(self, world):
        ships, turns = _play_the_building(_copy(world), "mediterranean", "Britain")
        assert ships > 50 and turns > 50
        assert (f" Building alone needs about {ships} more ships to match them — about "
                f"{turns} turns, as our yards build 1 a turn while we are blockaded (a "
                f"blockade also wears our crews down to 50% ready)."
                ) in _row(world, "the Strait of Messina")["ways"]

    def test_a_green_keel_thins_a_drilled_fleet(self, world):
        """84 ships, all ready, are 0.4 short of the Royal Navy with Spain
        beside them — and one more ship is not enough: its green crew brings
        the whole fleet's readiness down. The count plays that out; free of
        the blockade the yards lay two a turn."""
        _board(world, "a drilled fleet a little short")
        assert not naval.is_blockaded(world, "France")
        assert seas.building_to_open(world, "France", "mediterranean", "Britain") == (4, 2)
        assert seas.building_words(world, "France", "mediterranean", "Britain") == (
            "about 4 more ships to match them — about 2 turns, as our yards build 2 a turn")

    def test_one_ship_in_one_turn_is_said_plainly(self, world, monkeypatch):
        monkeypatch.setattr(seas, "building_to_open", lambda *_a, **_k: (1, 1))
        assert seas.building_words(world, "France", "mediterranean", "Britain").startswith(
            "1 more ship to match them — 1 turn, as our yards build ")

    def test_no_count_where_no_keel_of_ours_counts(self, world):
        assert seas.building_to_open(world, "France", "baltic", "Britain") is None
        assert seas.building_words(world, "France", "baltic", "Britain") == ""
        assert seas.building_to_open(world, "Austria", "mediterranean", "Britain") is None

    def test_none_needed_when_we_are_not_the_weaker(self, world):
        naval.get_fleet(world, "France").update(ships=200, readiness=100)
        assert seas.building_to_open(world, "France", "mediterranean", "Britain") == (0, 0)
        assert seas.building_words(world, "France", "mediterranean", "Britain") == ""

    @pytest.mark.parametrize("which", BOARDS)
    def test_blockade_holds_is_the_games_own_blockade(self, world, which):
        """`blockade_watch` + `blockade_holds` (the count's reading) against
        `is_blockaded` (the tick's and the yards'), court by court."""
        _board(world, which)
        for nation, rec in naval.iter_fleet_records(world):
            watch = naval.blockade_watch(world, nation)
            assert naval.blockade_holds(watch, naval.effective_strength(rec)) == \
                naval.is_blockaded(world, nation), (which, nation, watch)

    def test_the_keel_and_the_tick_are_the_one_rule(self, world):
        """`keel_fold` is `lay_down_ship`'s arithmetic and `readiness_step`
        is `_readiness_tick`'s, from every start the count can reach."""
        rec = naval.get_fleet(world, "France")
        for ships in (0, 1, 7, 45, 300):
            for readiness in (40, 50, 69, 70, 100):
                rec["ships"], rec["readiness"] = ships, readiness
                want = naval.keel_fold(ships, readiness)
                done = naval.lay_down_ship(world, "France")
                assert (done["ships"], done["readiness"]) == want, (ships, readiness)
        for readiness in (40, 45, 50, 52, 70, 75, 98, 100):
            rec["ships"], rec["readiness"] = 45, readiness
            blockaded = naval.is_blockaded(world, "France")
            want = naval.readiness_step(readiness, blockaded,
                                        naval.readiness_ceiling(world, "France"))
            naval._readiness_tick(world)
            assert rec["readiness"] == want, readiness


# ═══════════════════════════════════════════════════════════════════════════
# 4. A gate builds no words; words change no verdict
# ═══════════════════════════════════════════════════════════════════════════

class TestWordsAreForReaders:

    def test_a_gate_builds_no_words(self, world, monkeypatch):
        def boom(*_a, **_k):
            raise AssertionError("a gate built the ways through")
        for owner, name in ((naval, "peace_that_lifts_voyage"), (seas, "strait_ways_through"),
                            (seas, "peace_that_opens"), (seas, "building_to_open")):
            monkeypatch.setattr(owner, name, boom)
        asked = 0
        for pair in seas.gated_pairs(world):
            a, b = sorted(pair)
            for mover in ("France", "Britain", "Russia"):
                for origin, dest in ((a, b), (b, a)):
                    naval.crossing_allowed(world, mover, origin, dest)
                    asked += 1
        assert asked >= 100
        assert naval.link_verdicts(world, words=False)
        assert naval.player_naval_summary(world).get("active")

    def test_words_change_no_verdict(self, world):
        shut_voyages = 0
        for pair in seas.gated_pairs(world):
            a, b = sorted(pair)
            for mover in ("France", "Britain", "Russia"):
                for origin, dest in ((a, b), (b, a)):
                    full = naval.crossing_check(world, mover, origin, dest)
                    bare = naval.crossing_check(world, mover, origin, dest, words=False)
                    for verdict in (full, bare):
                        verdict.pop("message")
                    ways = full.pop("remedy", None)
                    assert full == bare, (mover, origin, dest)
                    assert (ways is not None) == (full["verdict"] == "shut"
                                                  and full["kind"] == "voyage")
                    shut_voyages += ways is not None
        assert shut_voyages

    def test_a_closed_voyage_names_the_peace_that_lifts_it(self, world):
        verdict = naval.crossing_check(world, "France", "Normandy", "London")
        assert verdict["verdict"] == "shut"
        assert naval.peace_that_lifts_voyage(world, "France", "Normandy", "London") == ["Britain"]
        assert verdict["remedy"].startswith("To cross, make peace with Britain; or build more warships "
                                            "(a ship built at any of our dockyards joins the one "
                                            "fleet, which sails the Atlantic and the North Sea "
                                            "already)"), verdict["remedy"]
        assert verdict["message"].endswith(verdict["remedy"])
        set_diplomatic_state(world, "France", "Britain", "PEACE", reason="S16 test")
        assert naval.crossing_check(world, "France", "Normandy", "London")["verdict"] != "shut"

    def test_a_voyage_on_a_sea_ours_does_not_sail_says_take_a_dockyard(self, world):
        """Estonia – Finland, the Baltic: held by Russia against a France
        that holds no Baltic yard."""
        world.regions["Estonia"].controller = "France"
        verdict = naval.crossing_check(world, "France", "Estonia", "Finland")
        if verdict["verdict"] == "shut":
            assert ("take a dockyard on the Baltic (a fleet is never moved: our warships "
                    "count there only once we hold one)") in verdict["remedy"], verdict["remedy"]
            assert "Build more warships" not in verdict["remedy"]
        else:   # the board must still make the case this test names
            pytest.fail(f"Estonia–Finland is no longer shut to France: {verdict}")


# ═══════════════════════════════════════════════════════════════════════════
# 5. The other places that say it
# ═══════════════════════════════════════════════════════════════════════════

class TestEverySurfaceSaysIt:

    def test_the_fleets_hover(self, world):
        piece = next(p for p in naval.fleet_pieces(world) if p["nation"] == "France")
        assert piece["counts_line"].endswith(
            "It counts only in the seas of its dockyards: the Atlantic and the North Sea, "
            "and the Mediterranean. A fleet is never moved: it counts in full in each of "
            "them at once."), piece["counts_line"]
        ottoman = next(p for p in naval.fleet_pieces(world) if p["nation"] == "Ottoman")
        assert ottoman["counts_line"].endswith(
            "the Black Sea. A fleet is never moved: it counts there in full."), ottoman

    def test_the_crossings_legend(self, world):
        legend = naval.build_admiralty_report(world)["crossings_legend"]
        for words in ("A fleet is never moved: it sails every sea where its country holds a "
                      "dockyard.",
                      "A closed crossing opens by peace with the court whose fleet holds its sea",
                      "a ship built at any of our dockyards joins the one fleet"):
            assert words in legend, legend
        assert "on that sea" not in legend, legend

    def test_the_client_says_a_fleet_is_never_moved(self):
        codex = (_CLIENT / "scripts" / "codex_terms.gd").read_text(encoding="utf-8")
        key = (_CLIENT / "scripts" / "map_key.gd").read_text(encoding="utf-8")
        assert codex.count("A fleet is never moved") >= 2, "the Codex: Fleets and The seas"
        assert "peace with that court" in codex, "the Codex: Strait"
        assert "It is never moved: it counts in every sea where its country holds a dockyard" in key

    def test_the_map_keys_three_columns_keep_the_sea_alone(self):
        """S16-36: the fleet's entry grew by two lines when it said a fleet is
        never moved, and with THE LAND under THE SEA the middle column ran 13 px
        off the foot of the first player's screen (2844 x 765). THE LAND stands
        with ORDERS now. The size itself is guarded where it was caught, by the
        window walk at his screen: `test_dd_b_the_client_hands.py::
        TestRowPW3TheFinishingPass::test_the_maps_key_opens_over_the_controls_and_esc_puts_it_away`."""
        key = (_CLIENT / "scripts" / "map_key.gd").read_text(encoding="utf-8")
        assert '\t3: [["ARMIES"], ["THE SEA"], ["THE LAND", "ORDERS"]],' in key
        table = key.split("const COLUMNS := {", 1)[1].split("\n}", 1)[0]
        rows = [line.strip() for line in table.splitlines() if line.strip()]
        assert len(rows) == 3, rows
        for row in rows:    # every arrangement holds each section once, in the map's own order
            assert row.split('"')[1::2] == ["ARMIES", "THE SEA", "THE LAND", "ORDERS"], row

    def test_the_map_key_scrolls_in_a_room_shorter_than_itself(self):
        """S16-38, the sibling of S16-36 (golden rule 10), found by measuring the
        key at other screens: in one column — every screen narrower than about
        1,900 px — it stood 1,455 px tall and ran 690 px off the foot of a
        1536 x 814 screen (a 1080p laptop at 125 %), THE LAND and ORDERS unread;
        at 800 x 450 it stood 248 px off the right edge too. The key is never
        taller than its room: its body scrolls and its header says so, and in a
        room narrower than one column it stands over the command window. The
        behaviour is pressed in the real client at 800 x 450:
        `test_dd_b_the_client_hands.py::TestRowS16TheMapsKeyOnASmallScreen`."""
        key = (_CLIENT / "scripts" / "map_key.gd").read_text(encoding="utf-8")
        main = read_gd(_CLIENT / "scripts" / "main.gd", encoding="utf-8")
        assert "func fit(room_width: float = 0.0, room_height: float = 0.0) -> void:" in key
        assert "\t_seat_body(room_height)\n\treset_size()\n" in key, "the body is seated before the panel is sized"
        assert "\t_scroll.add_child(_columns_box)\n" in key, "the columns stand inside the scroll"
        assert "\tvar scrolled: bool = room_height > 0.0 and whole > room_height\n" in key
        assert "room_height - (whole - body)" in key, "the body takes what the room leaves under the header"
        assert 'const SCROLL_HINT := "Scroll for the rest · Esc or × closes"' in key
        assert "\t\t_hint.text = SCROLL_HINT if scrolled else CLOSE_HINT\n" in key
        seat = main.split("func _pw3_fit_map_key() -> void:", 1)[1].split("\nfunc ", 1)[0]
        assert "_map_key.fit(right - left, floor_y - _ui6_column_top())" in seat
        assert seat.index("floor_y = minf(floor_y, map_controls.position.y") < seat.index("_map_key.fit("), \
            "the room's foot is known before the key is fitted"
        assert "x = minf(x, maxf(band.x + Utils.HUD_MARGIN, right - ks.x))" in seat

    def test_the_pieces_hover_marks_a_dockyard_and_names_no_station(self):
        base = (_CLIENT / "scenes" / "map_renderer_base.gd").read_text(encoding="utf-8")
        assert '"Shown at " + shown_at + ", its first dockyard"' in base
        assert '"Station: "' not in base

    def test_the_dockyard_chip_reads_the_one_rule(self):
        panel = (_CLIENT / "scripts" / "region_panel.gd").read_text(encoding="utf-8")
        assert 'overlay.get("keel_yard", "")' in panel
        assert "it joins the one fleet" in panel


# ═══════════════════════════════════════════════════════════════════════════
# 6. The typed lines
# ═══════════════════════════════════════════════════════════════════════════

@pytest.fixture
def shipped(monkeypatch):
    """A fresh SHIPPED 1805 world at all three seams with a mock parser (the
    CR-7-1 idiom, as `tests/test_first_contact_keyless.py`)."""
    for key in ("SOVEREIGN_SCENARIO", "SOVEREIGN_MAP", "SOVEREIGN_SMOKE_START"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_MODE", "mock")
    M._reset_world_state()
    monkeypatch.setattr(M, "parser", CommandParser(use_real_llm=False))
    assert M.parser.llm.use_real_api is False, "a probe must never pay for a parse"
    return TestClient(M.app), M.world


def _snapshot(world):
    out = {"ap": int(world.actions_remaining),
           "admin": int(getattr(world, "admin_actions_remaining", 0)),
           "gold": int(world.gold),
           "fleets": {n: dict(r) for n, r in naval.iter_fleet_records(world)},
           "dialogue": (world.pending_diplomatic_dialogue or {}).get("type")}
    for m in world.marshals.values():
        out["m:" + m.name] = (m.location, int(m.strength), bool(getattr(m, "strategic_order", None)))
    return out


def say(client, world, sentence):
    """POST the sentence; the board must not move; the reply's message."""
    before = _snapshot(world)
    reply = client.post("/command", json={"command": sentence}).json()
    assert _snapshot(world) == before, f"{sentence!r} moved the board"
    assert reply.get("success") is True, (sentence, reply.get("message"))
    return str(reply.get("message") or "")


MOVES_A_FLEET = [
    "how do you move navy to strait",       # his words
    "how do I move the fleet", "how do i move my navy", "how to move ships",
    "can I move the fleet", "can my navy move", "move the fleet",
    "Berthier, move the fleet", "move ships to the channel", "deploy the fleet",
    "take the fleet to Egypt", "post the fleet off Brest", "send the fleet out",
    "sail the fleet out", "put the fleet to sea", "get the fleet to the strait",
    "send a fleet to Ireland", "move the fleet to take Malta",
]
# DD0-19's rule (October 11, 2026): a fleet told to ATTACK on land is refused
# in words — "The fleet is not a corps, Sire". The first two are its own
# lines; the rest opened a pitched battle's card for Soult's corps until S16
# (the fleet named with "my", as the instrument, or behind another verb).
A_FLEET_TOLD_TO_ATTACK = [
    "Send the fleet to attack Swabia.", "send the fleet to fight",
    "use the fleet to attack Swabia", "attack Swabia with the fleet",
    "have my fleet attack Swabia", "order my navy to attack Mack",
    "tell my ships to attack London", "my fleet must attack Mack",
    "attack Mack with the navy", "move the fleet to attack London",
    "sail the fleet to attack Swabia", "deploy the navy to attack Mack",
]
THE_ADMIRALTYS_OWN = [
    "build ships", "raise a fleet", "lay down ships", "build a fleet at Brittany",
    "draw off the fleet", "send the fleet to draw off the British",
    "recall the fleet", "recall the squadron to home waters", "bring the fleet home",
    "send the fleet home", "send the fleet back to port", "the navy should sortie",
    "the fleet should guard home waters", "station the fleet in the channel",
    "station the fleet at Brest", "send the fleet to blockade Britain",
    "move the fleet to blockade", "send an expedition to Ireland",
    "send ships to carry Ney to London", "help navy", "how much do ships cost",
    "how do I get ships", "how do I build ships", "get more ships", "where is my fleet",
]
NOT_THE_SEA = [
    "is the sound on", "how do I turn the sound off", "why is the sound so loud",
    "is it sound to attack Mack", "tighten the belt", "Ney, move to Lorraine",
    "move to Lorraine", "Ney, attack Mack", "Massena, march to Naples",
    "move Ney to Lorraine", "send Ney to Lorraine", "send Davout to the Rhine",
    "who holds Naples", "where is Mack", "how do I move", "how do I move my army",
    "how do I move Ney", "hello", "how do I win", "Ney, cross the Bosphorus",
    "Ney, march to Constantinople", "end turn", "", "sail to London",
]


class TestTheDeskReadsOnlyItsOwn:

    @pytest.mark.parametrize("line", MOVES_A_FLEET)
    def test_a_line_that_would_move_a_fleet_reaches_the_desk(self, line):
        assert first_contact_route(line) == {"kind": "the_sea", "asked": line}

    @pytest.mark.parametrize("line", THE_ADMIRALTYS_OWN)
    def test_the_admiraltys_own_orders_stay_its_own(self, line):
        assert first_contact_route(line) is None, line

    @pytest.mark.parametrize("line", NOT_THE_SEA)
    def test_a_line_that_is_not_the_seas_is_left_alone(self, line):
        found = first_contact_route(line)       # a greeting, the goal: other desks' own
        assert found is None or found["kind"] != "the_sea", line
        assert sea_desk.route(line.lower()) is None, line

    def test_the_admiraltys_reader_has_the_first_word(self):
        """Every posture word the Admiralty reads keeps a fleet line out of
        the desk — asked of its own rule, not of a list kept here."""
        for word in ("home", "home waters", "recall", "guard", "defend", "station",
                     "back to port", "blockade", "close the ports"):
            line = f"send the fleet to {word}"
            assert naval.derive_posture(line) is not None, word
            assert sea_desk.route(line) is None, line
        for line in ("send the fleet on a diversion", "move the fleet to embark Ney"):
            assert sea_desk.route(line) is None, line

    def test_the_sound_and_the_belt_need_a_word_of_crossing(self):
        for line in ("is the sound open", "why is the sound closed", "can I cross the belt",
                     "who holds the sound", "is the belt open"):
            assert sea_desk.route(line)["what"] == "strait", line
        for line in ("is the sound on", "where is the sound setting", "what is the belt",
                     "is it sound to march the army north"):
            assert sea_desk.route(line) is None, line

    @pytest.mark.parametrize("line", A_FLEET_TOLD_TO_ATTACK)
    def test_a_fleet_told_to_attack_is_the_older_rules(self, line):
        assert first_contact_route(line) is None, line

    def test_a_strait_is_read_by_its_own_name_off_the_map(self, world):
        typed = sea_desk._strait_words()
        names = {r["name"] for r in seas.strait_rows(world, "France")}
        assert set(typed.values()) == names
        for word, name in (("messina", "the Strait of Messina"), ("bosphorus", "the Bosphorus"),
                           ("bosporus", "the Bosphorus"), ("gibraltar", "the Strait of Gibraltar"),
                           ("sound", "the Sound"), ("belt", "the Belt")):
            assert typed[word] == name

    def test_a_cold_parse_is_answered_with_the_rule(self):
        cold = answer_first_contact("the_sea", "x", None)
        assert cold and "A fleet is never moved" in cold and "peace" in cold


class TestHisQuestionIsAnswered:

    def test_how_do_you_move_navy_to_strait(self, shipped):
        client, world = shipped
        said = say(client, world, "how do you move navy to strait")
        assert said.startswith(
            "No order moves a fleet, Sire. A fleet is never moved: it sails every sea where "
            "its country holds a dockyard, in full in each of them at once. Ours sails the "
            "Atlantic and the North Sea, and the Mediterranean. Its piece on the map only "
            "marks its first dockyard, Bordelais. A ship built at any of our dockyards joins "
            "the one fleet. 6 of the 7 straits are closed to our armies: "), said
        for name in PEACE:
            assert name in said, name
        assert "The Bosphorus is open." in said
        assert "COMMAND REFERENCE" not in said and "THE ADMIRALTY (the wooden wall" not in said

    def test_a_line_that_would_move_a_fleet_is_answered_free(self, shipped):
        client, world = shipped
        for line in MOVES_A_FLEET:
            said = say(client, world, line)
            assert said.startswith("No order moves a fleet, Sire. "), (line, said)
            assert "A fleet is never moved" in said, line
            assert "not found" not in said, (line, said)

    def test_a_fleet_sent_to_a_sea_hears_who_holds_it_and_what_opens_it(self, shipped):
        client, world = shipped
        said = say(client, world, "move the fleet to the mediterranean")
        plate = next(r for r in seas.sea_rows(world, "France") if r["id"] == "mediterranean")
        assert said == ("No order moves a fleet, Sire. " + plate["line"] + " "
                        + seas._sea_ways(world, "France", "mediterranean", "Britain",
                                         seas.fleet_seas_map(world)))
        assert "make peace with Britain" in said and "Bordelais" in said
        baltic = say(client, world, "send my ships to the baltic")
        assert "we hold none on the Baltic" in baltic and "Britain and Russia" in baltic
        black = say(client, world, "send the fleet to the black sea")
        assert "No enemy fleet sails the Black Sea." in black
        assert "The Bosphorus is open to our armies." in black

    def test_a_fleet_sent_to_a_strait_hears_that_straits_hover(self, shipped):
        client, world = shipped
        row = _row(world, "the Strait of Messina")
        said = say(client, world, "move navy to strait of messina")
        assert said == f"No order moves a fleet, Sire. {row['line']} {row['ways']}"

    @pytest.mark.parametrize("ask", ["why is {} closed", "how do I open {}", "is {} open",
                                     "can Massena cross {}", "open {}", "who holds {}",
                                     "Berthier, why is {} closed?"])
    def test_a_strait_asked_by_name_answers_with_its_hover(self, shipped, ask):
        client, world = shipped
        for row in seas.strait_rows(world, "France"):
            said = say(client, world, ask.format(row["name"]))
            want = row["line"] if row["open"] else f"{row['line']} {row['ways']}"
            assert said == want, (ask, row["name"])

    def test_the_straits_asked_all_at_once(self, shipped):
        client, world = shipped
        said = say(client, world, "which straits are closed")
        assert said.startswith(
            "6 of the 7 straits are closed to our armies: the Belt and the Sound (the Royal "
            "Navy holds the Baltic); the Dardanelles, the Strait of Bonifacio, the Strait of "
            "Gibraltar and the Strait of Messina (the Royal Navy holds the Mediterranean). "
            "The Bosphorus is open. Ask of one by name — 'why is the Belt closed' — or hover "
            "its mark on the map, for what would open it. A fleet is never moved"), said
        what = say(client, world, "what is a strait")
        assert what.startswith("A strait is a narrow water an army marches across like a "
                               "river, with no ships to carry it"), what
        assert what.endswith(said)

    def test_the_count_follows_the_board(self, shipped):
        """Peace with Britain: four straits open, the answer says so."""
        client, world = shipped
        set_diplomatic_state(world, "France", "Britain", "PEACE", reason="S16 test")
        # the next line through the road pays the goal that peace meets; let it
        client.post("/command", json={"command": "status"})
        said = say(client, world, "which straits are closed")
        assert said.startswith("2 of the 7 straits are closed to our armies: the Belt and "
                               "the Sound (the Russian fleet holds the Baltic)."), said
        assert say(client, world, "is the strait of messina open").startswith(
            "The Strait of Messina is open")

    def test_where_is_my_fleet_says_where_she_counts(self, shipped):
        client, world = shipped
        for line in ("where is my fleet", "where are my ships", "where is my fleet stationed"):
            said = say(client, world, line)
            assert ("She sails the Atlantic and the North Sea, and the Mediterranean — a "
                    "fleet is never moved: she counts in full in every sea where we hold a "
                    "dockyard.") in said, (line, said)

    def test_a_report_is_not_told_to_move_the_fleet(self, shipped):
        client, world = shipped
        reply = client.post("/command", json={"command": "the navy should sortie"}).json()
        said = str(reply.get("message") or "")
        assert "To give the fleet an order, use the posture buttons" in said, said
        assert "move the fleet" not in said.lower()

    def test_the_help_says_it(self, shipped):
        client, world = shipped
        said = say(client, world, "help navy")
        assert "A FLEET IS NEVER MOVED: it sails every sea where its country" in said
        assert "peace with the court whose fleet holds its sea" in said


class TestAFleetIsNoCorps:
    """DD0-19's siblings (found by FUN5-81's sweep, fixed in it): the fleet
    named as the one that attacks — with "my", as the instrument ("with the
    fleet"), or behind "use" / "move" / "sail" / "deploy" — opened a pitched
    battle's card for Soult's corps. `llm_client.fleet_is_told_to_attack`."""

    @pytest.mark.parametrize("line", A_FLEET_TOLD_TO_ATTACK)
    def test_it_is_refused_in_words_and_nothing_is_relayed(self, shipped, line):
        client, world = shipped
        before = _snapshot(world)
        reply = client.post("/command", json={"command": line}).json()
        said = str(reply.get("message") or "")
        assert reply.get("success") is False, (line, said)
        assert "The fleet is not a corps, Sire" in said and "I have relayed nothing" in said, (
            line, said)
        assert not reply.get("battle_card") and not reply.get("battle_diorama"), line
        assert _snapshot(world) == before, f"{line!r} moved the board"

    @pytest.mark.parametrize("line", ["Ney, attack Mack", "attack Mack",
                                      "Soult, attack Swabia with everything",
                                      "Ney, attack Mack with the cavalry",
                                      "blockade Britain with the fleet",
                                      "use the fleet to blockade Britain"])
    def test_an_order_that_is_not_the_fleets_attack_is_left_alone(self, line):
        from backend.ai.llm_client import fleet_is_told_to_attack
        assert not fleet_is_told_to_attack(line.lower()), line


class TestACrossingAskedByItsFarShore:

    @pytest.mark.parametrize("line", ["can I cross to Naples", "can we cross to Naples",
                                      "why can't Massena cross to Naples"])
    def test_naples_names_the_strait_of_messina(self, shipped, line):
        client, world = shipped
        row = _row(world, "the Strait of Messina")
        said = say(client, world, line)
        assert said.startswith(f"The crossing, Sire: {row['line']} {row['ways']} And on the "
                               f"far shore: Cannot enter Naples — it belongs to Naples, whose "
                               f"border is closed to our armies while we are at peace."), said
        assert "No sea road of ours ends at" not in said

    def test_a_closed_voyage_says_what_would_open_it(self, shipped):
        client, world = shipped
        ways = naval.crossing_check(world, "France", "Normandy", "London")["remedy"]
        for line in ("can we cross to London", "is the channel open", "can I cross the channel"):
            said = say(client, world, line)
            assert said == ("The crossing, Sire: London–Normandy: closed — the Royal Navy "
                            "holds the Atlantic and the North Sea, fighting strength 100 to "
                            f"our 54. {ways}"), (line, said)
        assert ways.startswith("To cross, make peace with Britain; or ")

    def test_every_crossing_at_once(self, shipped):
        client, world = shipped
        for line in ("what crossings are open", "which crossings are closed", "where can I cross"):
            said = say(client, world, line)
            assert said == (
                "The crossings, Sire. The Strait of Bonifacio, Corsica–Piedmont, the "
                "Dardanelles, the Strait of Gibraltar and the Strait of Messina: closed — the "
                "Royal Navy holds the Mediterranean, fighting strength 100 to our 47. "
                "London–Normandy: closed — the Royal Navy holds the Atlantic and the North "
                "Sea, fighting strength 100 to our 54. The Belt and the Sound: closed — the "
                "Royal Navy holds the Baltic, fighting strength 110 to our 0. The Bosphorus: "
                "open — no enemy fleet sails the Black Sea. Ask of one by name for what would "
                "open it."), (line, said)

    def test_a_shore_of_our_own_has_no_border_to_close(self, shipped):
        """Corsica is ours: the answer names its crossings and no border."""
        client, world = shipped
        assert world.regions["Corsica"].controller == "France"
        said = say(client, world, "can I cross to Corsica")
        assert said.startswith("The crossings, Sire: ") and "Corsica–Piedmont" in said, said
        assert "the Strait of Bonifacio" in said.lower() or "The Strait of Bonifacio" in said
        assert "And on the far shore" not in said and "Cannot enter" not in said, said

    def test_an_unheld_shore_has_no_border_to_close(self, shipped):
        """A far shore no court holds ("Neutral", the older boards' word):
        nobody's border is said to be closed."""
        client, world = shipped
        held = say(client, world, "can I cross to Naples")
        assert "And on the far shore: " in held, held
        world.regions["Naples"].controller = "Neutral"
        said = say(client, world, "can I cross to Naples")
        assert "The Strait of Messina" in said, said
        assert "And on the far shore" not in said and "Neutral" not in said, said

    def test_a_courts_own_crossing_is_still_the_routers(self, shipped):
        """"can Prussia cross to Naples" is a question about a COURT's act
        (CRT-3) — the new first-person reading does not take it."""
        client, world = shipped
        for line in ("can Prussia cross to Naples", "could Austria cross the Rhine"):
            said = say(client, world, line)
            assert "The crossing" not in said, (line, said)


class TestBoardsWithNoSea:

    def test_a_board_with_no_fleets_says_so(self, world):
        world.fleets = {}
        assert sea_desk.answer(world, "move the fleet") == (
            "This campaign has no naval theatre, Sire — the fleets of Europe are not in "
            "play on this map.")

    def test_a_court_with_no_navy(self, world):
        del world.fleets["France"]
        said = sea_desk.answer(world, "how do I move the fleet")
        assert "We keep no navy." in said, said

    def test_the_fleet_seam_down(self, world, monkeypatch):
        monkeypatch.setattr(seas, "a_fleet_counts_only_in_its_own_seas", lambda: False)
        said = sea_desk.answer(world, "how do I move the fleet")
        assert said.startswith("No order moves a fleet, Sire. A fleet is never moved: it "
                               "counts in every sea at once."), said
        assert "holds a dockyard" not in said

    def test_a_line_the_desk_does_not_read(self, world):
        assert sea_desk.answer(world, "Ney, attack Mack") is None
