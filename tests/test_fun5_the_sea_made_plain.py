"""Row FUN, Session FUN-5 "the sea made plain" (December 12, 2026) — its
behaviour test (`docs/SYSTEMS_REFERENCE.md` §250, `docs/NAVAL_SPEC.md` §22).

Opened by FUN-1 (November 25, 2026) as a strict xfail for FUN1-11: once France
held Rumelia, Britain's blockade fleet counted as covering the Bosphorus, so a
march was "shut" by 100 British sail in a sea Britain has nothing to do with.
FUN-5 landed, the xfail turned red and is promoted below (its dated note says
where the redraw moved it).

What FUN-5 holds, each pinned here:
  * four seas, seven straits (`backend/game_logic/seas.py`; the registry's
    `seas`, `province_seas` and `straits`, drawn by `tools/gen_seas.py`);
  * a strait is crossed like a river: a march, closed only while the enemy's
    side has more fighting strength in its sea than ours (a tie open, the
    fleet's posture no matter), the enemy under the same rule (golden rule 5);
  * a fleet counts only in its own seas — its held yards' and its stations' —
    at a crossing, at a landing's odds and its levers, in a sea battle;
  * its ships carry a corps only to and from a shore of a sea it sails;
  * every closed crossing says why, and how it opens;
  * Constantinople redrawn into Europe (Rumelia – Constantinople a road, the
    Bosphorus at Constantinople – Anatolia); Stralsund – Pomerania a road;
  * an old save gains the registry's new roads and Britain's stations;
  * with the two seams down, the old rules come back.
"""
from __future__ import annotations

import json
import os
import random
from fractions import Fraction

import pytest

from backend.commands.executor import CommandExecutor
from backend.game_logic import naval, seas
from backend.game_logic.diplomacy import set_diplomatic_state
from backend.models.world_state import WorldState, reconcile_saved_registry_corrections

SCENARIO = os.path.join("godot-client", "project-sovereign", "assets", "maps", "europe_1805.json")
REGISTRY = os.path.join("godot-client", "project-sovereign", "assets", "maps", "europe.json")

STRAITS = {
    "the Bosphorus": ({"Constantinople", "Anatolia"}, "black_sea"),
    "the Dardanelles": ({"Rumelia", "Anatolia"}, "mediterranean"),
    "the Strait of Messina": ({"Rome", "Naples"}, "mediterranean"),
    "the Strait of Gibraltar": ({"Alentejo", "Morocco"}, "mediterranean"),
    "the Strait of Bonifacio": ({"Corsica", "Cagliari"}, "mediterranean"),
    "the Sound": ({"Jutland", "Scania"}, "baltic"),
    "the Belt": ({"Schleswig", "Scania"}, "baltic"),
}


@pytest.fixture(scope="module")
def _booted():
    return WorldState.from_scenario(SCENARIO)


@pytest.fixture()
def world(_booted):
    return WorldState.from_dict(_booted.to_dict())


@pytest.fixture(scope="module")
def registry():
    with open(REGISTRY, encoding="utf-8") as fh:
        return json.load(fh)


def _hold(world, *names, nation="France"):
    for name in names:
        world.regions[name].controller = nation


def _war(world, a, b):
    set_diplomatic_state(world, a, b, "WAR", reason="FUN-5 test")


def _clear(world, *provinces):
    """Walk any foreign army out of `provinces` (a march into an empty shore)."""
    for m in list(world.marshals.values()):
        if m.location in provinces and m.nation != "France":
            m.location = "Karaman"
    world._build_marshal_index()


# ═══════════════════════════════════════════════════════════════════════════
# FUN1-11 — the Royal Navy no longer shuts the Bosphorus
# ═══════════════════════════════════════════════════════════════════════════

class TestFUN5TheSeaMadePlain:

    def test_a_blockade_does_not_shut_a_strait_in_another_sea(self, world):
        """FUN1-11, promoted December 12, 2026 (it was FUN-1's strict xfail).
        Re-aimed with a dated note: the redraw put Constantinople in Europe,
        so Rumelia - Constantinople is a plain road (no fleet covers it) and
        the Bosphorus is Constantinople - Anatolia. Britain's fleet sails the
        Atlantic and its two stations, the Mediterranean and the Baltic —
        never the Black Sea — so it is never among the Bosphorus's fleets."""
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        assert naval.covering_fleets(world, "France", "Rumelia", "Constantinople") == []
        coverers = [c for c, _s in naval.covering_fleets(world, "France", "Constantinople", "Anatolia")]
        assert "Britain" not in coverers, coverers
        verdict = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert verdict["kind"] == "strait" and verdict["commander"] == "Ottoman", verdict

    def test_the_royal_navy_never_holds_the_black_sea(self, world):
        assert "black_sea" not in seas.fleet_seas(world, "Britain")
        assert seas.fleet_seas(world, "Britain") == {"atlantic", "baltic", "mediterranean"}
        commander, _theirs = seas.commander_of(world, "black_sea", "France")
        assert commander != "Britain"


# ═══════════════════════════════════════════════════════════════════════════
# A strait is crossed like a river
# ═══════════════════════════════════════════════════════════════════════════

class TestTheStraitIsCrossedLikeARiver:

    def test_the_bosphorus_is_a_march_at_war_once_no_enemy_fleet_holds_the_black_sea(self, world):
        """The Porte's one yard on the Black Sea is Constantinople: taken, its
        fleet sails no sea, and a corps marches across the Bosphorus at war —
        no landing, no odds card."""
        _hold(world, "Croatia", "Rumelia", "Constantinople")
        _war(world, "France", "Ottoman")
        assert seas.fleet_seas(world, "Ottoman") == frozenset()
        verdict = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert verdict["allowed"] is True and verdict["kind"] == "strait", verdict
        assert verdict["line"] == "The Bosphorus is open: no enemy fleet sails the Black Sea."
        _clear(world, "Anatolia", "Constantinople")
        murat = world.get_marshal("Murat")
        murat.location, murat.strength = "Constantinople", 14000
        world._build_marshal_index()
        world.actions_remaining = 9
        result = CommandExecutor().execute(
            {"command": {"marshal": "Murat", "action": "move", "target": "Anatolia",
                         "type": "specific"}}, {"world": world})
        assert result["success"] is True, result.get("message")
        assert murat.location == "Anatolia"

    def test_the_ottoman_fleet_closes_it_while_it_holds_the_sea(self, world):
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        verdict = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert verdict["allowed"] is False and verdict["verdict"] == "shut", verdict
        assert verdict["line"].startswith("The Bosphorus is closed: the Ottoman fleet holds the Black Sea")
        assert "landing" not in verdict["message"] and "transports" not in verdict["message"]
        assert "An army crosses the Bosphorus only while no enemy fleet holds its sea." in verdict["message"]

    def test_a_tie_is_open(self, world):
        """Ours and theirs equal on the strait's sea: the march goes."""
        _hold(world, "Croatia", "Rumelia", "Constantinople")
        _war(world, "France", "Ottoman")
        naval.get_fleet(world, "Ottoman")["stations"] = ["black_sea"]
        fr, ot = naval.get_fleet(world, "France"), naval.get_fleet(world, "Ottoman")
        fr["ships"], fr["readiness"] = 20, 50
        ot["ships"], ot["readiness"] = 10, 100
        for name in list(world.fleets):
            if name not in ("France", "Ottoman") and isinstance(world.fleets[name], dict):
                world.fleets[name]["ships"] = 0
        verdict = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert verdict["theirs"] == verdict["ours"] == 10.0, verdict
        assert verdict["allowed"] is True, verdict
        ot["ships"] = 11
        assert naval.crossing_check(world, "France", "Constantinople", "Anatolia")["allowed"] is False

    def test_the_fleets_posture_does_not_matter(self, world):
        _hold(world, "Croatia", "Rumelia")
        verdicts = []
        for posture in ("guard", "blockade"):
            naval.get_fleet(world, "Britain")["posture"] = posture
            verdicts.append(naval.crossing_check(world, "France", "Rumelia", "Anatolia")["verdict"])
        assert verdicts == ["shut", "shut"], verdicts

    def test_the_enemy_is_held_by_the_same_rule(self, world):
        """Golden rule 5: the Porte's own march back across the Bosphorus is
        closed while France's fleet holds the Black Sea (it took the yard),
        and open the day France has no ship there."""
        _hold(world, "Croatia", "Rumelia", "Constantinople")
        _war(world, "France", "Ottoman")
        back = naval.crossing_check(world, "Ottoman", "Anatolia", "Constantinople")
        assert back["allowed"] is False and back["commander"] == "France", back
        assert naval.crossing_allowed(world, "Ottoman", "Anatolia", "Constantinople") is False
        naval.get_fleet(world, "France")["ships"] = 0
        assert naval.crossing_allowed(world, "Ottoman", "Anatolia", "Constantinople") is True

    def test_a_strait_is_land_for_everything_but_the_gate(self, world):
        """Guns, the road home, formations and the Congress read `is_sea_link`
        as water: a strait is not one."""
        for name, (pair, _sea) in STRAITS.items():
            a, b = sorted(pair)
            assert naval.is_sea_link(world, a, b) is False, name
            assert naval.is_gated_crossing(world, a, b) is True, name
            assert b in world.regions[a].adjacent_regions, name


# ═══════════════════════════════════════════════════════════════════════════
# Every closed crossing says why, and how it opens
# ═══════════════════════════════════════════════════════════════════════════

class TestEveryClosedCrossingSaysWhy:

    def _board(self, world):
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        return naval.map_naval_overlay(world)

    def test_every_closed_strait_names_its_sea_its_fleet_and_a_way(self, world):
        overlay = self._board(world)
        closed = [row for row in overlay["straits"] if not row["open"]]
        assert closed, overlay["straits"]
        for row in closed:
            assert row["sea_name"] in row["line"], row
            assert "holds" in row["line"] and "fighting strength" in row["line"], row
            assert row["ways"].startswith(f"An army crosses {row['name']} only while"), row
            assert "To open it" in row["ways"], row

    def test_every_open_strait_says_why_it_is_open(self, world):
        for row in self._board(world)["straits"]:
            if row["open"]:
                assert " is open: " in row["line"] and row["sea_name"] in row["line"], row

    def test_the_sea_maps_line_under_each_strait_says_its_verdict_and_why(self, world):
        """FUN5-32 (M3's blind reading, Dec 12): the sea map writes, under each
        strait's name, open or closed and why — its sea, and who holds it;
        none of six readers could give a reason for a strait they could not
        hover, and all six asked which sea Gibraltar answers to."""
        boot = naval.map_naval_overlay(world)["straits"]   # the Bosphorus open
        rows = boot + self._board(world)["straits"]        # ...and shut by the Ottomans
        assert {row["open"] for row in rows} == {True, False}, rows   # both kinds
        for row in rows:
            if not row["open"]:
                fleet = naval._fleet_label(row["commander"], {})
                assert row["short"] == f"Closed: {fleet} holds {row['sea_name']}", row
            elif row["commander"]:
                assert row["short"] == f"Open: we hold our own on {row['sea_name']}", row
            else:
                assert row["short"] == f"Open: no enemy fleet sails {row['sea_name']}", row
        gibraltar = next(row for row in rows if "Gibraltar" in row["name"])
        assert gibraltar["short"].endswith("the Mediterranean"), gibraltar

    def test_every_crossing_has_a_line_and_a_sea(self, world):
        overlay = self._board(world)
        assert len(overlay["crossings"]) == 22, len(overlay["crossings"])
        for row in overlay["crossings"]:
            assert row["line"], row
            assert row["sea"] in seas.ALL_SEAS, row
            if row["verdict"] == "shut":
                assert "closed" in row["line"] and seas.sea_name(row["sea"]) in row["line"], row

    def test_the_four_plates_name_who_holds_each_sea(self, world):
        overlay = self._board(world)
        by_id = {row["id"]: row for row in overlay["seas"]}
        assert set(by_id) == set(seas.ALL_SEAS)
        assert by_id["mediterranean"]["commander"] == "Britain"
        assert by_id["black_sea"]["commander"] == "Ottoman"
        for row in by_id.values():
            assert row["line"] and row["short"], row


# ═══════════════════════════════════════════════════════════════════════════
# The figures add up (FUN5-37)
# ═══════════════════════════════════════════════════════════════════════════

class TestTheFlipSaysWhatTheDispatchSays:
    """FUN5-61 (the review of December 12): a crossing that turned against us
    read "The Constantinople–Anatolia crossing is shut — Ottoman commands the
    water" in the campaign log, under a dispatch header "THE STRAIT:", while
    the dispatch line, the map and the hover said "closed to our armies — the
    Ottoman fleet holds the Black Sea"; one that opened read "THE STRAIT LIES
    OPEN: … can be forced". The flip's event carries what the dispatch line
    reads (the strait by name, its sea), and both say the same words."""

    def _flip(self, world, before, after):
        from backend.campaign_log import format_event_oneliner
        from backend.game_logic.dispatch import _DIPLOMATIC_EVENT_TEMPLATES as T
        n_log, n_dis = len(world.event_log), len(world.pending_dispatch_events)
        naval._emit_verdict_flips(world, before, after)
        [event] = world.event_log[n_log:]
        [queued] = world.pending_dispatch_events[n_dis:]
        dispatch = T[queued["type"]].format(**queued["template_vars"])
        return format_event_oneliner(event, "France"), dispatch

    def test_a_strait_turned_against_us_reads_the_same_in_the_log_and_the_dispatch(self, world):
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        v = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert not v["allowed"] and v["kind"] == "strait", v
        log, dispatch = self._flip(world, {"Constantinople|Anatolia": "open"},
                                   {"Constantinople|Anatolia": v})
        assert log == "The Bosphorus is closed to our armies — the Ottoman fleet holds the Black Sea"
        assert dispatch == "THE SEA: the Bosphorus is closed to our armies — the Ottoman fleet holds the Black Sea."
        v_open = dict(v, verdict="open", allowed=True)
        log, dispatch = self._flip(world, {"Constantinople|Anatolia": "shut"},
                                   {"Constantinople|Anatolia": v_open})
        assert log == "The Bosphorus is open to our armies again"
        assert dispatch == "THE SEA: the Bosphorus is open to our armies again."

    def test_a_voyage_turned_against_us_names_the_fleet_and_its_sea(self, world):
        v = naval.crossing_check(world, "France", "Normandy", "London")
        assert not v["allowed"] and v["kind"] == "voyage", v
        log, dispatch = self._flip(world, {"Normandy|London": "open"}, {"Normandy|London": v})
        assert log == ("The Normandy–London crossing is closed to our armies — the Royal Navy "
                       "holds the Atlantic and the North Sea")
        assert dispatch == ("THE SEA: the Normandy–London crossing is closed to our armies — "
                            "the Royal Navy holds the Atlantic and the North Sea.")

    def test_an_event_logged_before_fun5_still_reads(self):
        from backend.campaign_log import format_event_oneliner
        old = {"type": "strait_shut", "link_a": "London", "link_b": "Normandy", "coverer": "Britain"}
        assert format_event_oneliner(old, "France") == (
            "The London–Normandy crossing is closed to our armies — the Royal Navy holds the water")
        window = {"type": "strait_open", "nation": "France", "against": "Britain", "window_turns": 2}
        assert format_event_oneliner(window, "France") == (
            "OPEN WATER: France's diversion draws the Royal Navy off station")


class TestAClosedStraitNeverReadsAsATie:
    """FUN5-62 (both review readers, December 12): a strait is closed only
    while the enemy's side is the stronger, and a tie is open — but every line
    rounded both figures whole, so 10.4 against our 10.0 read "closed …
    fighting strength 10 to our 10". The figures take the places that part
    them, when whole numbers would not."""

    def test_the_closed_line_parts_the_figures(self):
        line = seas.strait_closed_line("the Sound", "baltic", "Russia", 10.4, 10.0)
        assert line.endswith("fighting strength 10.4 to our 10.0."), line
        assert seas.strait_open_line("the Sound", "baltic", "Russia", 10.0, 10.0).endswith(
            "strength is 10 to the Russian fleet's 10."), "a true tie reads as one: it is open"
        assert seas._figures(47.1, 9.0) == ("47", "9")          # whole where whole parts them

    def test_any_two_unequal_figures_read_unequal(self):
        import random
        rng = random.Random(1805)
        for _ in range(4000):
            # sums of ships x readiness / 100 and four-fifths shares, as the rule adds them
            theirs = sum(rng.randint(1, 60) * rng.randint(40, 100) / 100 * rng.choice((1, 0.8))
                         for _ in range(rng.randint(1, 3)))
            ours = theirs + rng.choice((-1, 1)) * rng.choice((0.008, 0.01, 0.04, 0.3, 0.49))
            t, o = seas._figures(theirs, ours)
            assert t != o, (theirs, ours, t, o)
            # whole figures round half to even (6.5 reads 6), so within a half
            assert abs(float(t) - theirs) <= 0.5 and abs(float(o) - ours) <= 0.5


class TestTheFiguresAddUp:
    """FUN5-37 (M3's second reading, Dec 12): all six readers saw the fleets'
    numbers on the map (ships: France 45, Spain 30) and the plates' figures
    (fighting strength: our 47) and could not make one from the other. Each
    sea's hover now names the fleets behind both figures — ships times
    readiness, an ally's at four-fifths, the parts adding up to the plate —
    each fleet's hover gives its fighting strength and the seas it counts in,
    and the build way gives its price."""

    def _board(self, world):
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        return naval.map_naval_overlay(world)

    def test_each_side_s_fleets_add_up_to_the_rule_s_own_figure(self, world):
        self._board(world)
        smap = seas.fleet_seas_map(world)
        allies = 0
        for sid in seas.ALL_SEAS:
            commander, _theirs = seas.commander_of(world, sid, "France", smap)
            sides = [("France", commander or "")] + ([(commander, "France")] if commander else [])
            for side, against in sides:
                parts = seas.side_fleets(world, side, sid, against, smap)
                # the rule's own figure, read apart from the parts
                rule = naval.combined_effective(world, side, against, sea=sid, seas_map=smap)
                assert abs(sum(p["value"] for p in parts) - rule) < 1e-9, (sid, side, parts, rule)
                for p in parts:
                    assert seas.sails(world, p["nation"], sid, smap), (sid, p)
                    weight = naval.POOL_ALLIED if p["ally"] else 1.0
                    assert abs(p["value"] - weight * p["ships"] * p["readiness"] / 100.0) < 1e-9, p
                    allies += p["ally"]
        assert allies, "no ally counted at four-fifths on this board"

    def test_each_sea_s_hover_names_the_fleets_behind_its_figures(self, world):
        overlay = self._board(world)
        smap = seas.fleet_seas_map(world)
        for row in overlay["seas"]:
            count, commander = row["count"], row["commander"]
            if not commander and row["ours"] == 0:
                assert count == "", row
                continue
            if commander:
                assert f"Theirs, {row['theirs']}: " in count, row
            assert f"Ours, {row['ours']}" in count, row
            sides = [("France", commander)] + ([(commander, "France")] if commander else [])
            for side, against in sides:
                for p in seas.side_fleets(world, side, row["id"], against, smap):
                    who = ("our fleet" if p["nation"] == "France"
                           else naval._fleet_label(p["nation"], {}))
                    assert (f"{who} {seas._part_figure(p['value'])} ({p['ships']} ships, "
                            in count), (row["id"], p, count)
                    if p["ally"]:
                        assert "an ally, at four-fifths" in count, count
        med = next(r for r in overlay["seas"] if r["id"] == "mediterranean")
        assert "our fleet 31.5 (45 ships, 70% ready)" in med["count"], med
        assert "the Spanish fleet" in med["count"], med

    def test_each_fleet_says_its_fighting_strength_and_its_seas(self, world):
        overlay = self._board(world)
        smap = seas.fleet_seas_map(world)
        by_nation = {f["nation"]: f for f in overlay["fleets"]}
        for nation, piece in by_nation.items():
            rec = naval.get_fleet(world, nation)
            line = piece["counts_line"]
            head = (f"Fighting strength {seas._part_figure(naval.effective_strength(rec))}: "
                    f"{rec['ships']} ships, ")
            assert line.startswith(head), (nation, line)
            sailed = seas.fleet_seas(world, nation, smap)
            if not sailed:
                assert "It counts in no sea" in line, line
            for sid in seas.ALL_SEAS:
                assert (seas.sea_name(sid) in line) == (sid in sailed), (nation, sid, line)
        assert by_nation["France"]["counts_line"].startswith(
            "Fighting strength 31.5: 45 ships, 70% ready."), by_nation["France"]
        assert ("It counts only in the seas of its dockyards and its stations: "
                "the Atlantic and the North Sea, the Baltic, and the Mediterranean."
                in by_nation["Britain"]["counts_line"]), by_nation["Britain"]

    def test_an_ally_s_fleet_says_it_counts_at_four_fifths_on_its_side(self, world):
        """M3b (Dec 12): two readers of three read Spain's own 19.5 beside the
        15.6 the Mediterranean counts for it as a mistake. An ally's fleet
        says whose side it counts on, at four-fifths, and the figure the
        seas add for it; the holder and our own fleet count in full."""
        overlay = self._board(world)
        smap = seas.fleet_seas_map(world)
        by_nation = {f["nation"]: f for f in overlay["fleets"]}
        spain = by_nation["Spain"]["counts_line"]
        assert "On our side, as an ally, it counts at four-fifths: 15.6." in spain, spain
        russia = by_nation["Russia"]["counts_line"]
        assert "Beside the Royal Navy, as an ally, it counts at four-fifths: 10.4." in russia, russia
        for nation in ("France", "Britain"):
            assert "four-fifths" not in by_nation[nation]["counts_line"], by_nation[nation]
        # the figure each ally's line names is the part every sea it holds
        # beside adds for it (the plates' own rule, `side_fleets`)
        for nation, piece in by_nation.items():
            if "four-fifths" not in piece["counts_line"]:
                continue
            for sid in seas.ALL_SEAS:
                commander, _v = seas.commander_of(world, sid, "France", smap)
                for side, against in (("France", commander or ""), (commander, "France")):
                    if not side or not against:
                        continue
                    for p in seas.side_fleets(world, side, sid, against, smap):
                        if p["nation"] == nation:
                            assert p["ally"], p
                            assert f"four-fifths: {seas._part_figure(p['value'])}" in piece[
                                "counts_line"], (nation, sid, p, piece["counts_line"])

    def test_an_ally_s_four_fifths_names_its_seas_when_not_all(self, world, monkeypatch):
        """An ally sailing a sea that no enemy of ours holds counts there for
        nobody's side; its line then names the seas where it does."""
        self._board(world)
        smap = dict(seas.fleet_seas_map(world))
        smap["Spain"] = set(smap.get("Spain") or ()) | {"black_sea"}
        line = seas.fleet_counts_line(world, "Spain", naval.get_fleet(world, "Spain"), smap, "France")
        assert ("On our side, as an ally, it counts at four-fifths in the Atlantic and the North "
                "Sea, and the Mediterranean: 15.6.") in line, line
        # CONSCIOUS RE-SEAT (S16, FUN5-81, December 14, 2026): the list of seas
        # was the line's end; it is now followed by "A fleet is never moved…"
        # (the user's play: "how do you move navy to strait").
        assert ("It counts only in the seas of its dockyards: the Atlantic and the North Sea, "
                "the Mediterranean, and the Black Sea. A fleet is never moved: it counts in "
                "full in each of them at once.") in line, line
        assert line.endswith("it counts in full in each of them at once."), line

    def test_a_blockaded_fleet_says_what_the_blockade_costs(self, world, monkeypatch):
        """M3b (Dec 12): two readers of three saw "Blockaded by Britain" in
        red and could not tell what it did. The line says it, read from the
        rules' own figures: the trade the blockade takes
        (`blockade_trade_words`) and the yards' slower building (`build_rate`)."""
        overlay = self._board(world)
        by_nation = {f["nation"]: f for f in overlay["fleets"]}
        france = by_nation["France"]
        assert france["blockaded_by"] == "Britain", france
        assert france["blockade_line"] == ("Blockaded by the Royal Navy: our trade is halved, "
                                           "and our yards build one ship a turn, not two."), france
        assert naval.build_rate(world, "France") == naval.SHIP_BUILD_RATE_BLOCKADED == 1
        assert naval.SHIP_BUILD_RATE == 2
        assert by_nation["Spain"]["blockade_line"].startswith(
            "Blockaded by the Royal Navy: its trade is halved, and its yards"), by_nation["Spain"]
        for piece in by_nation.values():
            assert (piece["blockade_line"] == "") == (piece["blockaded_by"] == ""), piece
        # a law that deepens the blockade is said as the trade line says it
        monkeypatch.setattr(naval, "blockade_denial_factor_against", lambda w, n: 1.5)
        deeper = {f["nation"]: f for f in naval.map_naval_overlay(world)["fleets"]}["France"]
        assert "our trade is cut by 75%" in deeper["blockade_line"], deeper

    def test_the_build_way_gives_its_price(self, world):
        overlay = self._board(world)
        built = [s for s in overlay["straits"] if "build warships at" in (s.get("ways") or "")]
        assert built, overlay["straits"]
        for s in built:
            assert f"({naval.SHIP_COST} gold a ship)" in s["ways"], s


# ═══════════════════════════════════════════════════════════════════════════
# A fleet counts only in its own seas
# ═══════════════════════════════════════════════════════════════════════════

class TestAFleetCountsOnlyInItsOwnSeas:

    def test_a_fleet_sails_its_yards_seas_and_its_stations(self, world):
        assert seas.fleet_seas(world, "France") == {"atlantic", "mediterranean"}
        assert seas.fleet_seas(world, "Ottoman") == {"black_sea"}
        assert seas.fleet_seas(world, "Russia") == {"baltic"}
        assert seas.fleet_seas(world, "Britain") == {"atlantic", "baltic", "mediterranean"}

    def test_a_taken_yard_takes_its_sea(self, world):
        _hold(world, "Constantinople")
        assert "black_sea" in seas.fleet_seas(world, "France")
        assert seas.fleet_seas(world, "Ottoman") == frozenset()

    def test_a_landing_counts_only_the_fleets_of_its_sea(self, world):
        """Russia's squadron sails the Baltic: it no longer watches London."""
        coverer, coverage, _mode = naval.expedition_coverage(world, "France", "London")
        britain = naval.effective_strength(naval.get_fleet(world, "Britain"))
        assert coverer == "Britain" and coverage == pytest.approx(britain), coverage

    def test_the_sea_battle_counts_only_the_seas_both_fleets_sail(self, world):
        meet = naval._battle_seas(world, "France", "Britain")
        assert set(meet) == {"atlantic", "mediterranean"}
        britain_side = naval.combined_effective(world, "Britain", "France", sea=meet)
        assert britain_side == pytest.approx(
            naval.effective_strength(naval.get_fleet(world, "Britain")))   # no Russian squadron

    def test_the_ally_lever_names_only_a_squadron_of_the_landings_sea(self, world):
        _war(world, "Denmark", "Britain")
        levers = naval.expedition_odds_levers(world, "France", "London", 9000)
        assert not any(lv["key"] == "ally" and "Denmark" in lv["label"] for lv in levers), levers


# ═══════════════════════════════════════════════════════════════════════════
# A fleet's ships carry a corps only to and from a shore of its own seas
# ═══════════════════════════════════════════════════════════════════════════

class TestTheShipsReachOnlyTheirOwnSeas:

    def test_no_landing_is_offered_on_a_sea_our_ships_do_not_sail(self, world):
        lannes = world.get_marshal("Lannes")
        lannes.strength, lannes.location = 12000, "Bordelais"
        options = naval.expedition_landing_options(world, "France")
        assert options, "a landing must still be offered on the seas we sail"
        for shore in options:
            assert naval.fleet_reaches_shore(world, "France", shore), shore
        blocked = naval.expedition_blocked_reasons(world, "France")
        assert blocked["Ukraine"] == ("our ships do not sail the Black Sea — a fleet sails "
                                      "only the seas where we hold a dockyard"), blocked["Ukraine"]

    def test_the_order_says_so_in_plain_words(self, world):
        lannes = world.get_marshal("Lannes")
        lannes.strength, lannes.location = 12000, "Bordelais"
        world._build_marshal_index()
        world.actions_remaining = 9
        result = CommandExecutor().execute(
            {"command": {"marshal": "Lannes", "action": "naval_expedition", "target": "Ukraine",
                         "type": "specific"}}, {"world": world})
        assert result["success"] is False
        assert "No landing at Ukraine: our ships do not sail the Black Sea" in result["message"], result

    def test_a_corps_boards_only_where_our_ships_sail(self, world):
        _war(world, "France", "Ottoman")
        murat = world.get_marshal("Murat")
        murat.location, murat.strength = "Trebizond", 9000
        assert naval.embark_position_ok(world, murat) is False
        assert "a shore of the Black Sea, which our ships do not sail" in naval.embark_reason(world, murat)
        murat.location = "Syria"   # an Ottoman shore of the Mediterranean, which we sail
        assert naval.embark_position_ok(world, murat) is True

    def test_the_enemy_never_lands_where_its_ships_do_not_sail(self, world):
        """Golden rule 5, over a few boards: whatever the enemy's landing rung
        picks, its ships sail that shore's sea."""
        rng = random.Random(5)
        nations = [n for n, _r in naval.iter_fleets(world)]
        for _ in range(6):
            for nation in nations:
                if nation != "France" and rng.random() < 0.5:
                    _war(world, "France", nation)
            for nation in nations:
                pick = naval.find_ai_expedition(world, nation)
                if pick:
                    assert naval.fleet_reaches_shore(world, nation, pick["target"]), (nation, pick)


# ═══════════════════════════════════════════════════════════════════════════
# The map
# ═══════════════════════════════════════════════════════════════════════════

class TestTheMap:

    def test_the_seven_straits(self, world):
        got = {s["name"]: (set(s["between"]), s["sea"]) for s in seas.all_straits(world)}
        assert got == STRAITS

    def test_constantinople_stands_in_europe(self, world):
        assert seas.seas_of_province(world, "Constantinople") == ("black_sea",)
        assert "Constantinople" in world.regions["Rumelia"].adjacent_regions
        assert naval.is_gated_crossing(world, "Rumelia", "Constantinople") is False
        assert "Anatolia" in world.regions["Constantinople"].adjacent_regions
        assert "Anatolia" in world.regions["Rumelia"].adjacent_regions   # the Dardanelles

    def test_stralsund_and_pomerania_are_joined_by_road(self, world):
        assert "Pomerania" in world.regions["Stralsund"].adjacent_regions
        assert naval.is_gated_crossing(world, "Stralsund", "Pomerania") is False

    def test_fifteen_voyages_each_on_one_sea(self, world):
        pairs = naval.get_sea_link_pairs(world)
        assert len(pairs) == 15
        for pair in pairs:
            a, b = sorted(pair)
            assert seas.voyage_sea(world, a, b) in seas.ALL_SEAS, (a, b)

    def test_the_tools_say_the_tree_holds_them(self, capsys):
        from tools import fun5_redraw_constantinople, fun5_sea_pass, gen_seas
        assert fun5_redraw_constantinople.main(["--check"]) == 0, capsys.readouterr().out
        assert fun5_sea_pass.main(["--check"]) == 0, capsys.readouterr().out
        assert gen_seas.main(["--check"]) == 0, capsys.readouterr().out


# ═══════════════════════════════════════════════════════════════════════════
# An old save
# ═══════════════════════════════════════════════════════════════════════════

class TestAnOldSave:

    def test_an_old_save_gains_the_registrys_new_roads(self, world):
        """A save written before FUN-5 has no Dardanelles road: on load it
        gains every road the registry draws (it never loses one it keeps)."""
        stale = world.to_dict()
        for a, b in (("Rumelia", "Anatolia"), ("Anatolia", "Rumelia")):
            stale["regions"][a]["adjacent_regions"] = [
                x for x in stale["regions"][a]["adjacent_regions"] if x != b]
        loaded = WorldState.from_dict(stale)
        assert "Anatolia" in loaded.regions["Rumelia"].adjacent_regions
        assert "Rumelia" in loaded.regions["Anatolia"].adjacent_regions

    def test_an_old_save_gains_britains_stations(self, world):
        stale = world.to_dict()
        stale["fleets"]["Britain"].pop("stations", None)
        loaded = WorldState.from_dict(stale)
        moved = reconcile_saved_registry_corrections(loaded)
        assert moved["stations"] == 1, moved
        assert naval.get_fleet(loaded, "Britain")["stations"] == ["mediterranean", "baltic"]
        assert reconcile_saved_registry_corrections(loaded)["stations"] == 0

    def test_a_fleet_booted_without_stations_keeps_none_through_a_save(self, world):
        """FUN5-73 (the review of December 12): the backfill gave Britain the
        1805 stations whenever its record had no `stations` key — a mod that
        authors none lost that on its first load. Every record now boots with
        the key (empty when none are authored), so only a save written before
        FUN-5 is backfilled."""
        assert all(isinstance(rec.get("stations"), list)
                   for nation, rec in naval.iter_fleets(world)), "every fleet carries the key"
        with open(SCENARIO, encoding="utf-8") as fh:
            navies = json.load(fh)["navies"]
        navies["Britain"].pop("stations")
        naval.boot_fleets_from_navies(world, navies)
        assert naval.get_fleet(world, "Britain")["stations"] == []
        loaded = WorldState.from_dict(world.to_dict())
        assert reconcile_saved_registry_corrections(loaded)["stations"] == 0
        assert naval.get_fleet(loaded, "Britain")["stations"] == []
        assert "baltic" not in seas.fleet_seas(loaded, "Britain")


class TestTheWindowNeverNamesAStrait:
    """FUN5-74 (the review of December 12): the diversion's window ranks the
    crossings it would open by the camp and the army's mass — and a strait
    could win, though the strait rule reads its sea's fleets, not the watch a
    diversion halves: the report said a strait "lies open" by the window."""

    def test_a_strait_by_the_army_is_never_the_subject(self, world):
        strait, voyage = "Anatolia|Constantinople", "London|Normandy"
        ney = next(m for m in world.get_marshals_by_nation("France"))
        ney.location = "Constantinople"
        ney.strength = 90000
        world._build_marshal_index()
        assert naval._rank_links(world, "France", {strait, voyage}) == voyage
        assert naval._rank_links(world, "France", {strait}) == ""

    def test_with_the_strait_seam_down_a_strait_is_a_voyage_again(self, world, monkeypatch):
        monkeypatch.setattr(seas, "the_straits_are_crossed_like_rivers", lambda: False)
        assert naval._rank_links(world, "France", {"Anatolia|Constantinople"}) == "Anatolia|Constantinople"


# ═══════════════════════════════════════════════════════════════════════════
# The validator
# ═══════════════════════════════════════════════════════════════════════════

class TestTheValidatorReadsTheStations:

    @pytest.fixture(scope="class")
    def scenario(self):
        with open(SCENARIO, encoding="utf-8") as fh:
            return json.load(fh)

    def _errors(self, scenario, stations, nation="Britain"):
        from backend.modding.validator import validate_scenario
        data = json.loads(json.dumps(scenario))
        data["navies"][nation]["stations"] = stations
        return [e.message for e in validate_scenario(data).errors
                if e.path.endswith(".stations")]

    def test_the_shipped_stations_validate(self, scenario):
        from backend.modding.validator import validate_scenario
        assert validate_scenario(json.loads(json.dumps(scenario))).is_valid

    @pytest.mark.parametrize("stations, words", [
        (["the_red_sea"], "Unknown sea 'the_red_sea'"),
        (["baltic", "baltic"], "A sea is named twice"),
        ([], "Must be a non-empty list of sea ids"),
        ("baltic", "Must be a non-empty list of sea ids"),
    ])
    def test_a_bad_station_is_refused(self, scenario, stations, words):
        assert any(words in m for m in self._errors(scenario, stations)), stations


# ═══════════════════════════════════════════════════════════════════════════
# The wire: ints only (golden rule 2)
# ═══════════════════════════════════════════════════════════════════════════

def _floats(value, path="$"):
    if isinstance(value, float):
        yield path
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _floats(v, f"{path}.{k}")
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            yield from _floats(v, f"{path}[{i}]")


class TestTheSeaRowsAreInts:

    def test_no_float_rides_the_sea_map(self, world):
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        overlay = naval.map_naval_overlay(world)
        found = [p for key in ("seas", "straits", "crossings") for p in _floats(overlay[key], key)]
        assert found == [], found


# ═══════════════════════════════════════════════════════════════════════════
# The seams
# ═══════════════════════════════════════════════════════════════════════════

class TestTheSeams:

    def test_the_fleet_seam_down_is_fun1_11_again(self, world, monkeypatch):
        monkeypatch.setattr(seas, "a_fleet_counts_only_in_its_own_seas", lambda: False)
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        assert seas.fleet_seas(world, "Russia") == set(seas.ALL_SEAS)
        verdict = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert verdict["commander"] == "Britain", verdict
        assert naval.fleet_reaches_shore(world, "France", "Ukraine") is True
        # FUN5-37: the fleet's hover says the old rule too
        pieces = {f["nation"]: f for f in naval.fleet_pieces(world)}
        assert pieces["Russia"]["counts_line"].endswith("It counts in every sea."), pieces["Russia"]

    def test_the_fleet_seam_down_offers_only_true_ways_through(self, world, monkeypatch):
        """FUN5-72 (the review of December 12): with the seam down a closed
        strait's ways said "take their dockyards … and that fleet no longer
        sails there" and "our ships count only in the seas of our own
        dockyards" — both false then, as every fleet counts in every sea."""
        monkeypatch.setattr(seas, "a_fleet_counts_only_in_its_own_seas", lambda: False)
        _hold(world, "Croatia", "Rumelia")
        _war(world, "France", "Ottoman")
        verdict = naval.crossing_check(world, "France", "Constantinople", "Anatolia")
        assert not verdict["allowed"], verdict
        ways = seas.strait_ways_through(world, "France", "the Bosphorus", "black_sea",
                                        verdict["commander"], seas.fleet_seas_map(world))
        assert "no longer sails there" not in ways and "count only in the seas" not in ways, ways
        assert "whose fleet sails" not in ways, ways
        assert ways.startswith("An army crosses the Bosphorus only while no enemy fleet holds its sea. "
                               "To open it, build warships at "), ways
        assert ways.endswith("; or win an ally with a fleet."), ways
        rows = [r for r in naval.map_naval_overlay(world)["straits"] if not r["open"]]
        assert rows and all("count only in the seas" not in r["ways"] for r in rows), rows

    def test_the_strait_seam_down_judges_a_strait_as_a_voyage(self, world, monkeypatch):
        monkeypatch.setattr(seas, "the_straits_are_crossed_like_rivers", lambda: False)
        _hold(world, "Croatia", "Rumelia")
        verdict = naval.crossing_check(world, "France", "Rumelia", "Anatolia")
        assert verdict["kind"] == "voyage" and verdict["strait"] == "the Dardanelles", verdict
        assert verdict["verdict"] == "shut" and "ratio" in verdict, verdict


# ═══════════════════════════════════════════════════════════════════════════
# The rule over 2,000 boards, against an independent statement of it
# ═══════════════════════════════════════════════════════════════════════════

class TestTheRuleOverManyBoards:
    """2,000 random boards — wars, alliances, ships, readiness, who holds each
    yard — and every strait both ways for a random court: the gate's verdict
    is the rule as the plan words it, computed here from the registry alone
    and in exact arithmetic (`Fraction`): closed while the strongest enemy
    side that sails the strait's sea has more fighting strength there than
    ours; a court's side is its own fleet if it sails that sea plus each
    co-belligerent ally or vassal that does at 0.8; a fleet sails the seas of
    the yards its court holds and its stations; a tie is open."""

    N = 2000

    def test_the_gate_is_the_rule(self, world, registry):
        name_of = {k: v["name"] for k, v in registry["regions"].items()}
        prov_seas = {name_of[k]: set(v) for k, v in registry["province_seas"].items()}
        straits = [(s["name"], name_of[s["between"][0]], name_of[s["between"][1]], s["sea"])
                   for s in registry["straits"]]
        yards = list(naval.all_dockyard_provinces(world))
        fleets = {n: r for n, r in world.fleets.items()
                  if n != naval.META_KEY and isinstance(r, dict) and "ships" in r}
        courts = sorted(fleets)
        base_states = dict(world.diplomatic_states)
        base_owner = {y: world.regions[y].controller for y in yards}
        pooling = ("ALLIANCE", "DEFENSIVE_ALLIANCE")
        rng = random.Random(1805)
        checked = closed_seen = 0

        vassals = getattr(world, "vassals", {}) or {}

        def state(a, b):
            return world.diplomatic_states.get(world._make_diplo_key(a, b), "PEACE")

        def linked(a, b):
            if state(a, b) in pooling:
                return True
            return ((vassals.get(a, {}) or {}).get("lord") == b
                    or (vassals.get(b, {}) or {}).get("lord") == a)

        for _ in range(self.N):
            world.diplomatic_states.clear()
            world.diplomatic_states.update(base_states)
            for y in yards:
                world.regions[y].controller = rng.choice([base_owner[y]] * 3 + courts)
            for n in courts:
                fleets[n]["ships"] = rng.choice([0, 5, 10, 15, 20, 30, 45, 60, 100])
                fleets[n]["readiness"] = rng.choice([40, 50, 60, 70, 75, 80, 90, 100])
            for _k in range(rng.randint(0, 8)):
                a, b = rng.sample(courts, 2)
                world.diplomatic_states[world._make_diplo_key(a, b)] = rng.choice(
                    ["WAR", "WAR", "PEACE", "ALLIANCE"])
            mover = rng.choice(courts)
            # this board, once: each court's fighting strength, the seas it
            # sails (its held yards' and its stations), who is at war with whom
            eff = {}
            for n in courts:
                ships = int(fleets[n].get("ships", 0) or 0)
                eff[n] = (Fraction(ships * int(fleets[n].get("readiness", 0) or 0), 100)
                          if ships > 0 else Fraction(0))
            sailed = {n: set(fleets[n].get("stations") or []) for n in courts}
            for y in yards:
                holder = world.regions[y].controller
                if holder in sailed:
                    sailed[holder] |= prov_seas.get(y, set())
            war = {(p, q) for p in courts for q in courts if p != q and state(p, q) == "WAR"}

            def side(n, against, sea):
                total = eff[n] if sea in sailed[n] else Fraction(0)
                for p in courts:
                    if (p not in (n, against) and eff[p] > 0 and (p, against) in war
                            and sea in sailed[p] and linked(n, p)):
                        total += Fraction(4, 5) * eff[p]
                return total

            for name, a, b, sea in straits:
                enemies = [e for e in courts if (e, mover) in war
                           and eff[e] > 0 and sea in sailed[e]]
                sides = {e: side(e, mover, sea) for e in enemies}
                sides = {e: v for e, v in sides.items() if v > 0}
                if sides:
                    top = max(sides.values())
                    commander = min(e for e, v in sides.items() if v == top)
                    closed = top > side(mover, commander, sea)
                else:
                    commander, closed = None, False
                for x, y in ((a, b), (b, a)):
                    verdict = naval.crossing_check(world, mover, x, y)
                    assert verdict["kind"] == "strait", (name, verdict)
                    assert verdict["allowed"] is (not closed), (name, mover, x, y, sides, verdict)
                    if sides and list(sides.values()).count(top) == 1:
                        assert verdict["commander"] == commander, (name, sides, verdict)
                    checked += 1
                    closed_seen += int(closed)
        assert checked == self.N * len(straits) * 2
        assert 0.1 < closed_seen / checked < 0.9, closed_seen / checked


# ── FUN5-39: the ships are ships (homed at the next part's head) ───────────

import ast  # noqa: E402
import pathlib  # noqa: E402
import re  # noqa: E402
from tests._main_gd import gd_files, read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

_ROOT = pathlib.Path(__file__).resolve().parents[1]
# "45 sail", "{n} sail", "sail-effective", "sail effective", "under enemy
# sail": the period's count of ships, in a sentence a player reads
_SAIL_COUNT = re.compile(r"(?:\}|\d) sail\b|\bsail[- ]effective\b|under enemy sail")


def _sail_sentences() -> list:
    rows = []
    for path in sorted((_ROOT / "backend").rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(read_gd(path, encoding="utf-8"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                # "musters 45 sail" built by a plural helper: _plural(n, "sail")
                name = getattr(node.func, "id", "") or getattr(node.func, "attr", "")
                if "plural" in name and any(isinstance(a, ast.Constant) and a.value == "sail"
                                            for a in node.args):
                    rows.append(f"{path.relative_to(_ROOT).as_posix()}:{node.lineno}")
                continue
            if isinstance(node, ast.JoinedStr):
                text = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if isinstance(parents.get(node), (ast.JoinedStr, ast.Expr)):
                    continue   # a piece of an f-string read above, or a docstring
                text = node.value
            else:
                continue
            if _SAIL_COUNT.search(text):
                rows.append(f"{path.relative_to(_ROOT).as_posix()}:{node.lineno}")
    client = _ROOT / "godot-client" / "project-sovereign" / "scripts"
    for path in sorted(gd_files(client)):
        for n, line in enumerate(read_gd(path, encoding="utf-8").splitlines(), 1):
            if '" sail"' in line and not line.lstrip().startswith("#"):
                rows.append(f"{path.name}:{n}")
    return rows


def test_no_naval_sentence_counts_ships_as_sail():
    """FUN5-39 — CLOSED in S16 (December 15, 2026): 25 census rows and 16
    same-word siblings reworded ("our sail outmatches", "more sail", "under
    enemy sail", "SAIL LOST", "sail-effective" → ships / fighting strength);
    the strict-xfail marker this test carried is gone.

    FUN5-39 (M3b, Dec 12: a reader called "sail of the line" jargon;
    FUN5-38 fixed the fleet's own lines): the Blockade Board's legend
    ("Spain's 30 sail already count"), the naval news ("France loses 9
    sail", "22 sail lost in a decisive action"), the squadron's refusal
    ("24 sail in port"), the affair's board ("100 sail effective against
    our 31"), the expedition's odds and the war banner still count ships
    as "sail" — the period's word outside a named man's quoted line
    (golden rule 11). The parser's words ("sail", "set sail") are what a
    player may type and are not sentences."""
    rows = _sail_sentences()
    assert rows == [], "\n".join(rows)


def test_the_nearest_shore_is_one_we_may_reach(world):
    """FUN5-80 — CLOSED in S16 (December 15, 2026): `nearest_embark_shore`
    keeps to roads the corps may march, and from Lorraine names Normandy, a
    French yard; the strict-xfail marker this test carried is gone. Its wider
    tests are `tests/test_s16_the_ships_and_the_shore.py`.

    FUN5-80 (December 14, 2026 — seen starting the game for his play):
    with no small corps at a shore, every landing's hover ends "march one
    there" at `naval.nearest_embark_shore`'s answer. That walk follows every
    land road, so it may name a shore France may not enter. The shore it
    names must be one France may march to. Asked from Lorraine, where the
    live game's gun corps (Marmont, FUN-B5) stands, the hover's own case."""
    from backend.game_logic.diplomacy import can_enter_territory
    found = naval.nearest_embark_shore(world, "France", "Lorraine")
    assert found is not None
    steps, shore = found
    holder = world.regions[shore].controller
    assert holder == "France" or can_enter_territory(world, "France", holder), (
        f"the nearest shore, {shore} ({steps} provinces), is held by {holder}, "
        "whom France may not enter")


def test_a_closed_straits_ways_say_how_a_fleet_comes_to_its_sea(world):
    """PROMOTED December 14, 2026 (S16): it was FUN5-81's strict xfail; the fix
    landed at S16's head (`seas.strait_ways_through`, `naval.keel_yard`,
    `seas.peace_that_opens`, `seas.building_to_open`) and the marker came off.
    Its wider tests are `tests/test_s16_the_sea_answers.py`.

    FUN5-81 (December 14, 2026 — his play of FUN-5, in his words "how do
    you move navy to strait"): no ship is moved in this game. A fleet sails
    every sea where its court holds a dockyard (or keeps a station), at its
    full strength in each, and a keel laid down at any yard joins that one
    fleet. The Strait of Messina's ways read "build warships at Provence (400
    gold a ship); or win an ally whose fleet sails the Mediterranean": they
    never say how a fleet comes to a sea, the Admiralty's keel button reads
    "Lay down ships (400g at Bordelais)" for the same act, and they leave out
    the plainest way through — only the fleets of courts at war with us close
    a strait, so peace with Britain opens Messina (measured on the 1805
    opening: the Dardanelles, Bonifacio, Gibraltar and Messina open; the Belt
    and the Sound stay closed by the Russian fleet)."""
    row = next(r for r in seas.strait_rows(world, "France")
               if r["name"] == "the Strait of Messina")
    assert not row["open"] and row["commander"] == "Britain", row
    ways = str(row["ways"])
    keel = next(c for c in naval.build_admiralty_report(world).get("chips", [])
                if c.get("command") == "build ships")
    label = str(keel.get("label", ""))
    ours = sorted(naval.controlled_dockyards(world, "France"))
    problems = []
    if "peace" not in ways.lower():
        problems.append("the ways never name peace with Britain, whose fleet alone closes it")
    if "dockyard" not in ways.lower():
        problems.append("the ways never say how a fleet comes to a sea (the seas of its dockyards)")
    named_ways = [y for y in ours if y in ways]
    named_keel = [y for y in ours if y in label]
    if named_ways != named_keel:
        problems.append(f"the ways build at {named_ways or 'no yard'}, the Admiralty's keel "
                        f"button at {named_keel or 'no yard'}, for the same act")
    assert problems == [], f"{ways!r} / {label!r}: " + "; ".join(problems)
