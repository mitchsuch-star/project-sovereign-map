"""Row FUN, Session FUN-B6 — what FUN-B6 left on the card: the CLIENT's gate.

Owner: `docs/GAMEPLAY_REVIEW_2026_11_28.md` §13 (the landing record); the rules
`docs/SYSTEMS_REFERENCE.md` §248. The server's halves are
`tests/test_funb6_a_further_gun_corps.py` (the share, and the card's words for
it) and `tests/test_funb6_the_cover_of_a_retreat.py` (who stands in a named
man's place, and every surface saying so).

DRIVEN: the real battle window, headless, the scene run eight times faster.
Real conversations are had with the game first — through the real `/command`
and `/battle_hand`, the game AS IT SHIPS: every rule of the field up, FUN-B6's
share among them, each great power's gun corps standing on the map as a
campaign of 1805 begins (`tools/funb6_card_walk.py`) — and the window then
plays them by pressing the panel's OWN buttons:

    cover    "Ney, attack Smola": Smola's guns stand behind Mack's line, so
             the attack falls on Mack — the card says so first, in the
             battle's own sentence, and speaks of Mack's line
    twoguns  a second French gun corps (Senarmont, commissioned from the bench)
             beside Marmont in Lorraine, both kept next door: each "From next
             door" says its own share, and both are drawn at that edge, apart

each at 1600x900, in the player's own window (5120x1440 at 1.8, the game's own
115 % text), in a small one (1600x900 at 200 %) and with text at 130 %.

The claims are FUN-B2's (`funb2_hand_walk.check`: the field never changes size
while the battle is the player's, the panel keeps its place and size, every
word fits its room — or, too full even close, its rows scroll with the staff's
warnings first, FUNB6-27 — every hour the record's), FUN-B3's (each corps on
the road named on the field where the sheet has the room — on the two-gun day
too since FUNB6-26 was fixed, December 8, 2026), FUN-B5's
(`funb5_guns_walk.gun_claims`: every gun corps next door at its own side's edge
with its name, every shot drawn, the room) and FUN-B6's own
(`funb6_card_walk.card_claims`: the line on who the attack falls on, the share
words, two gun corps apart, a card that asks the same room at every face —
FUNB6-17). The walk found FUNB6-25 (the gun rows kept one order), FUNB6-26
(a road mark with no row beside two gun corps), FUNB6-27 and FUNB6-28 (a mark
the slides stepped over).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import funb6_card_walk as WALK  # noqa: E402

SHOTS = [shot for shot, _scene, _change in WALK.WALK]

# FUNB6-26 (CLOSED, row FUN, FUN-4, December 8, 2026): the biggest army's road
# marks found no row on a 1600x900 window — with two gun corps firing in from
# one edge, that edge's mark (the two batteries and their names filled its rows
# behind our line; the ground's words filled the room before it); with text at
# 130 %, the near edge's mark beside the right's. A mark with no row now takes
# its two-line form at its edge, or stands nearest that edge behind our line
# and says its side; where one is still left out the side marks are laid again
# hard under our line (`battle_field.gd` `_mark_rects`, THE_TIGHT_MARK_NAMES_ITS_SIDE).
NOT_MARKED = "is still on the road and no mark at the field's edge names him"


@pytest.fixture(scope="module")
def driven(tmp_path_factory):
    if not Path(WALK.GODOT_DEFAULT).exists():
        pytest.skip("the Godot engine is not on this machine")
    import backend.main as M
    from backend.commands import parse_preview
    prior = (M.world, M.game_state.get("world"), M.parser)
    floor = os.environ.get("INK_IRON_SAVE_DIR")      # the suite's save floor (conftest); the stage sets its own
    stage_dir = tmp_path_factory.mktemp("funb6_talks")
    try:
        os.environ["INK_IRON_RETREAT_COVER"] = "1"   # the game as it ships (the suite holds it down)
        manifest = WALK.stage(stage_dir)             # raises the field, the gun corps and the share for itself
    finally:
        M.world, M.parser = prior[0], prior[2]
        M.game_state["world"] = prior[1]
        parse_preview.invalidate()
        # the suite's pins, put back — and LEFT so (FUNB3-47)
        os.environ["INK_IRON_FIELD"] = "0"
        os.environ["INK_IRON_GUN_CORPS"] = "0"
        os.environ["INK_IRON_RETREAT_COVER"] = "0"
        os.environ["SOVEREIGN_SCENARIO"] = "none"
        os.environ["SOVEREIGN_SEED"] = "historical"
        if floor is not None:                        # the save floor put back, never taken away (FUNB6-36)
            os.environ["INK_IRON_SAVE_DIR"] = floor
    done = WALK.walk(stage_dir, tmp_path_factory.mktemp("funb6_walk"), time_scale=8.0)
    return {"floor": floor, "manifest": manifest, "jobs": {job["id"]: job for job in done["jobs"]},
            "records": done["got"]["results"], "errors": done["got"]["script_errors"],
            "exit": done["got"]["exit"], "failed": done["failed"]}


def _record(driven, shot):
    records = driven["records"]
    if isinstance(records, dict):
        return records[shot]
    return next(r for r in records if r.get("id") == shot)


def _cards(driven, shot):
    return [r for r in _record(driven, shot).get("rests") or [] if (r.get("panel") or {}).get("state") == "card"]


def _card_faces(job) -> list:
    return [s["answer"]["battle_hand"] for s in job["steps"]
            if (s["answer"].get("battle_hand") or {}).get("state") == "card"]


class TestFunB6sCardOnScreen:

    def test_the_stage_leaves_the_suites_pins_as_they_were(self, driven):
        assert driven["floor"] and os.environ.get("INK_IRON_SAVE_DIR") == driven["floor"]   # the save floor (FUNB6-36)
        for key in ("INK_IRON_FIELD", "INK_IRON_GUN_CORPS", "INK_IRON_RETREAT_COVER"):
            assert os.environ.get(key) == "0", key
        assert os.environ.get("SOVEREIGN_SCENARIO") == "none"

    def test_the_conversations_are_the_scenes(self, driven):
        """The game sent what the scenes are for: the cover card's first line
        names who the attack falls on; on the two-gun card, once both are kept
        next door, each "From next door" says its own share."""
        manifest = driven["manifest"]
        assert set(manifest) == set(WALK.SCENES) and not any("error" in row for row in manifest.values()), manifest
        for face in _card_faces(driven["jobs"]["cover__full"]):
            assert face["warnings"][0] == WALK.COVER_LINE and face["enemy"] == "Smola"
        last = _card_faces(driven["jobs"]["twoguns__full"])[-1]
        does = {gun["name"]: next(c["does"] for c in gun["choices"] if c["place"] == "edge") for gun in last["guns"]}
        assert does["Marmont"].endswith(WALK.SHARE_FIRST), does["Marmont"]
        assert WALK.SHARE_SECOND in does["Senarmont"], does["Senarmont"]
        # FUNB6-25: one order of the rows at every face
        assert {tuple(g["name"] for g in face["guns"]) for face in _card_faces(driven["jobs"]["twoguns__full"])} == {
            ("Marmont", "Senarmont")}

    def test_every_shot_holds_every_claim(self, driven):
        """Every claim of every shot holds."""
        assert driven["exit"] == 0 and not driven["errors"], driven["errors"][:4]
        assert set(driven["jobs"]) == set(SHOTS)
        assert not any(driven["failed"].values()), driven["failed"]

    def test_every_corps_on_the_road_is_marked_beside_two_gun_corps(self, driven):
        """FUNB6-26 (closed): with two gun corps firing in from the right, every
        corps on the road is named on the field at 1600x900 — at full size the
        right's mark that found no row stands nearest the right behind our line
        and says "on your right"; with text at 130 % the near edge's mark takes
        its two lines (the side marks laid hard under our line, leaving its row
        free), and the right's stands on two lines saying its side. A mark that
        found its row at its edge still says "here", on one line."""
        assert not any(NOT_MARKED in m for failed in driven["failed"].values() for m in failed), driven["failed"]
        drawn = {shot: {rest.get("step"): {k: v[0] for k, v in (rest.get("marks") or {}).items()}
                        for rest in _cards(driven, shot)}
                 for shot in ("twoguns__full", "twoguns__text_130")}
        full, big = drawn["twoguns__full"], drawn["twoguns__text_130"]
        assert full[2]["right|2"] == "Lannes, Murat's horse and the Guard come up on your right in the second hour", full[2]
        assert big[0]["back|2"] == "Davout, Marmont's guns and Senarmont's guns\ncome up here in the second hour", big[0]
        assert big[2]["right|2"] == "Lannes, Murat's horse and the Guard\ncome up on your right in the second hour", big[2]
        for marks in (full[0], full[1], big[1]):
            for text in marks.values():
                assert " up here in the " in text and "\n" not in text, marks

    def test_every_mark_the_sheet_has_room_for_is_drawn(self, driven):
        """FUNB6-28: the road marks drawn stay drawn. With text at 130 %, the
        first stop's back mark ("Davout and Senarmont's guns come up here")
        stands hard against the sheet's side, where the slides had stepped over
        the room it had. Since FUNB6-26, every step of the two-gun day draws
        every mark."""
        every = {"back|2", "left|2", "right|2"}
        want = {"twoguns__full": {0: every, 1: every, 2: every},
                "twoguns__his": {0: every, 1: every, 2: every},
                "twoguns__text_130": {0: every, 1: every, 2: every}}
        for shot, steps in want.items():
            drawn = {rest.get("step"): rest.get("marks") or {} for rest in _cards(driven, shot)}
            for step, sides in steps.items():
                assert sides <= set(drawn.get(step) or {}), (shot, step, sorted(drawn.get(step) or {}))
        back = {rest.get("step"): rest.get("marks") or {} for rest in _cards(driven, "twoguns__text_130")}[1]["back|2"]
        assert "Davout" in back[0] and "Senarmont" in back[0], back

    def test_a_card_too_full_even_close_scrolls_with_its_warnings_first(self, driven):
        """FUNB6-27: the day of six corps and two gun corps with text at 130 %
        asks more than a 900-high window leaves it beside the field's fair
        third, even close: its rows scroll, and the staff's warnings stand
        first where the card opens. Every card with room keeps its warnings
        last, and does not scroll."""
        cards = _cards(driven, "twoguns__text_130")
        assert cards
        for rest in cards:
            panel = rest["panel"]
            assert panel["close"] is True and panel["first"] is True and rest["panel_fits"] is False, \
                rest["panel_wants"]
            warned = [n for n, line in enumerate(panel["lines"]) if str(line).startswith(WALK.WARNED)]
            assert warned and warned == list(range(len(warned))), panel["lines"][:4]
        for shot in ("cover__full", "cover__his", "cover__text_130", "twoguns__full", "twoguns__his"):
            for rest in _cards(driven, shot):
                assert rest["panel"]["first"] is False and rest["panel_fits"] is True, (shot, rest["panel_wants"])
                assert str(rest["panel"]["lines"][-1]).startswith(WALK.WARNED), shot

    def test_the_line_on_who_the_attack_falls_on_stands_first_and_whole(self, driven):
        for shot in ("cover__full", "cover__his", "cover__text_130"):
            cards = _cards(driven, shot)
            assert cards, shot
            for rest in cards:
                warned = [line for line in rest["panel"]["lines"] if str(line).startswith(WALK.WARNED)]
                assert warned and warned[0] == WALK.WARNED + WALK.COVER_LINE, (shot, warned[:2])
                assert WALK.WARNED + WALK.COVER_LINE not in rest["panel"]["clipped"], shot

    def test_two_gun_corps_next_door_are_drawn_in_every_hour(self, driven):
        """Both gun corps fire in from the same side and both are drawn there,
        named, in every hour looked at (the claim that they lie apart is
        `card_claims`'s)."""
        for shot in ("twoguns__full", "twoguns__his"):
            hours = [h for h in _record(driven, shot).get("hours") or [] if h.get("mid")]
            assert hours, shot
            for played in hours:
                drawn = ((played["mid"].get("guns") or {}).get("edge") or {})
                assert len([u for u in drawn.values() if u.get("shown")]) >= 2, (shot, played.get("hour"))

    def test_the_card_measures_its_help_for_the_lines_it_is_meant_to_have(self):
        """FUNB6-17: the help line's cap is set before the panel is measured —
        at the card's first face it still held the cap of the face before, and
        the card measured two ways stood close, then open."""
        source = (REPO / "godot-client" / "project-sovereign" / "scripts" / "battle_hand.gd").read_text(
            encoding="utf-8")
        wanted = source.split("func wanted_height(", 1)[1].split("\nfunc ", 1)[0]
        assert wanted.index("_help.max_lines_visible = 1 if _tight else 2") < wanted.index("_rows_height(")
