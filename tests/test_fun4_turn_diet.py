"""Row FUN, Session FUN-4 "the turn diet" — its behaviour test (December 8, 2026).

Owner: `docs/GAMEPLAY_REVIEW_2026_11_25.md` §2 P3/P6, §5 (FUN-4) and
`docs/GAMEPLAY_REVIEW_2026_11_28.md` §5.1; the rules `docs/SYSTEMS_REFERENCE.md`
§249; the rows `docs/BUG_FIXES.md` §"Row FUN, Session FUN-4".

A turn was mostly reading: the Nov 28 play opened turn 2 on some seventy lines of
log, six matters, two gift envoys and an audience. FUN-4 folds it, never cuts it:

  1. the report opens on FIVE LINES at most (`turn_head`), "+n more" folds the
     rest, the log prints the same five lines and a door to the Dispatch screen;
  2. the turn is told on the map (`turn_marks`): a battle, a province that
     changed hands, a court turned against France, an envoy waiting — each mark
     stays until the next End Turn, says its line on hover and opens on a press;
  3. the envoys wait in ONE list (`envoys`): a letter whose lapse costs nothing
     never opens itself; a priced letter keeps its TO DECIDE row and opens as it
     always did; the End Turn warning counts only the priced ones;
  4. systems wake when they matter (`wake`): a system's chips, notices and strip
     rows wait until it first touches France, then ONE line says what woke;
     Settings → "Show every system from the first turn" shows them all;
  5. THE PEACE's definition of a titled province moves into its hover;
  6. the strip of what is coming (`coming`): every clock with its turns left,
     each read from the function the game ends it by.

THE MEASURE — each rule written BEFORE its data (M1's in `tools/fun4_turn_walk.py`,
read on today's tree first, December 8, 2026: box lines 6/5/8/7/7/11/11/7/9/4,
popups beside the box 0/1/2/0/0/1/1/0/0/0 — M1(a) missed, M1(b) met):

  M1  hands-off run, historical seed, ten turns, every battle card left to its
      marshal: every turn's report box ≤ 5 lines; besides the box, the median
      turn ≤ 1 popup and at least 8 of 10 turns ≤ 1 (counts and kinds reported,
      the count with the box said beside; the battle window is the battle itself,
      counted apart, never a popup).
  M2  three fresh blind readers, each shown three turns at the player's setup
      (the map with its marks, the five lines, the strip) say what happened on
      each turn; the key is written first from the game's own payload. A reader
      passes on 2 of 3 turns right; an answer that names a happening the turn did
      not have fails that reader. MET when every reader passes.
  M3  every clock the strip shows ends on the turn it says: on crafted boards,
      one per kind (pinned here — `TestTheStripsClocks`), and on the hands-off
      run every clock that read "when this turn ends" ended at that End Turn,
      each exception named with what moved it (a corps halted, a letter
      answered, the courts' fear fell).
  M4  the desk card ≤ 60 % of the view's height at the player's setup
      (5120×1377, text 1.8) on every turn of the hands-off run; three blind
      readers say what a titled province is from the hover's frame — 3 of 3.
  M5  the France band is reported, never gated; the forty-turn series re-pinned
      with its history kept by name if it moves.
"""
from __future__ import annotations

import json
import os
import pathlib
import re

import pytest

from backend.game_logic import coming, envoys, today, turn_head, turn_marks, wake
from backend.models.dialogue_manager import DialogueManager, _waits_in_the_envoys_list
from backend.models.world_state import WorldState
from tests._main_gd import gd_files, read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

REPO = pathlib.Path(__file__).resolve().parent.parent
SCENARIO = os.path.join("godot-client", "project-sovereign", "assets", "maps", "europe_1805.json")
CLIENT = REPO / "godot-client" / "project-sovereign"


@pytest.fixture(scope="module")
def _booted():
    return WorldState.from_scenario(SCENARIO, seed="historical")


@pytest.fixture()
def world(_booted):
    return WorldState.from_dict(json.loads(json.dumps(_booted.to_dict(), default=str)))


def _letter(kind, nation="Bavaria", dtype="incoming_proposal", turn=1, **extra):
    d = {"type": dtype, "target_nation": nation, "turn_created": turn,
         "context": {"proposal_type": kind, "source_nation": nation}}
    d.update(extra)
    return d


def _src(rel: str) -> str:
    return read_gd(CLIENT / rel, encoding="utf-8")


def _func(src: str, name: str) -> str:
    start = src.index(f"func {name}(")
    nxt = src.find("\nfunc ", start + 1)
    return src[start:nxt if nxt >= 0 else len(src)]


# ═══════════════════════════════════════════════════════════════════════
# 1. Envoys in one list — the free letter waits, the priced one opens
# ═══════════════════════════════════════════════════════════════════════

class TestTheEnvoysWaitInOneList:

    @pytest.mark.parametrize("kind", sorted(envoys.FREE_LETTER_KINDS))
    def test_a_letter_whose_lapse_costs_nothing_is_free(self, kind):
        assert envoys.is_free_letter(_letter(kind))
        assert envoys.waits(_letter(kind))

    @pytest.mark.parametrize("kind", ["peace", "armistice", "harsh_peace", "vassalage", "trade_agreement"])
    def test_a_priced_or_war_letter_is_not(self, kind):
        assert not envoys.is_free_letter(_letter(kind))

    def test_an_ultimatum_and_a_counter_offer_are_never_free(self):
        assert not envoys.is_free_letter(_letter("open_borders", dtype="incoming_ultimatum"))
        assert not envoys.is_free_letter(_letter("open_borders", dtype="counter_offer"))

    def test_a_letter_whose_terms_read_war_is_never_free(self):
        letter = _letter("alliance")
        letter["context"]["proposal"] = {"type": "peace"}
        assert not envoys.is_free_letter(letter)

    def test_a_letter_that_opens_itself_takes_the_head_from_a_free_one(self):
        dm = DialogueManager()
        gift = _letter("friendly_gift")
        dm.push(gift)
        peace = _letter("peace", nation="Austria")
        dm.push(peace)
        assert dm.peek() is peace
        assert list(dm.iter_queue()) == [gift]

    def test_a_free_letter_behind_another_does_not_take_the_head(self):
        dm = DialogueManager()
        peace = _letter("peace", nation="Austria")
        dm.push(peace)
        dm.push(_letter("open_borders"))
        assert dm.peek() is peace

    def test_promotion_puts_every_letter_that_opens_itself_first(self):
        dm = DialogueManager()
        dm.push(_letter("peace", nation="Austria"))
        gift = _letter("friendly_gift", nation="Saxony")
        ultimatum = _letter("demand", nation="Prussia", dtype="incoming_ultimatum")
        dm.push(gift)
        dm.push(ultimatum)
        dm.pop()
        assert dm.peek() is ultimatum, "the priced letter is promoted before the free one"

    def test_an_opened_free_letter_holds_the_slot_like_any_letter(self):
        dm = DialogueManager()
        gift = _letter("friendly_gift")
        dm.push(gift)
        envoys.mark_opened(gift)
        assert not envoys.waits(gift) and envoys.is_free_letter(gift)
        dm.push(_letter("peace", nation="Austria"))
        assert dm.peek() is gift, "the letter the player opened stays open"

    def test_the_seam_down_is_the_queue_it_was(self, monkeypatch):
        monkeypatch.setattr(envoys, "the_letters_wait_in_one_list", lambda: False)
        dm = DialogueManager()
        gift = _letter("friendly_gift")
        dm.push(gift)
        dm.push(_letter("peace", nation="Austria"))
        assert dm.peek() is gift
        assert not _waits_in_the_envoys_list(gift)


class TestTheDeskAndTheWarning:

    def test_a_free_letter_waits_on_the_envoys_line_not_in_to_decide(self, world):
        world.dialogue_manager.push(_letter("friendly_gift", turn=world.current_turn))
        desk = today.desk(world)
        line = desk.get("envoys")
        assert line and line["n"] == 1 and line["door"] == {"kind": "envoys"}
        assert line["text"] == "Bavaria writes. No answer is owed."
        assert len(envoys.HEAD.format(n=1) + line["text"]) <= envoys.LINE_CAP
        assert "costs nothing" in line["more"] and "They ask a pact." in line["more"]
        # the gift is what the court PAYS, said apart (review, Dec 8)
        assert "Bavaria offers gold if you sign." in line["more"] and "a gift" not in line["more"]
        assert not [r for r in desk.get("decide") or [] if str(r.get("id", "")).startswith("lapse")]
        assert envoys.lapsing_free_count(world) == 1

    def test_a_priced_letter_keeps_its_to_decide_row(self, world):
        world.dialogue_manager.push(_letter("peace", nation="Austria", turn=world.current_turn))
        desk = today.desk(world)
        assert "envoys" not in desk
        lapse = [r for r in desk.get("decide") or [] if str(r.get("id", "")).startswith("lapse")]
        assert lapse and "1 envoy is still unanswered" in lapse[0]["text"]
        assert envoys.lapsing_free_count(world) == 0

    def test_the_row_counts_the_list_the_top_bar_counts(self, world):
        """FUN4-48 (the second M2 walk, December 8, 2026): with Austria's
        priced letter waiting, the top bar said "Envoys (3)" and the desk row
        "ENVOYS (2) — Denmark and Hesse write", on one screen. The head counts
        the list (the top bar's `get_mailbox_count`); the words name the free
        letters and say how many others need an answer."""
        dm = world.dialogue_manager
        dm.push(_letter("friendly_gift", turn=world.current_turn))
        dm.push(_letter("peace", nation="Austria", turn=world.current_turn))
        line = today.desk(world)["envoys"]
        assert line["n"] == dm.get_mailbox_count() == 2
        assert line["text"] == "Bavaria writes. No answer is owed. 1 other letter needs an answer."
        assert len(envoys.HEAD.format(n=2) + line["text"]) <= envoys.LINE_CAP
        assert "The list holds 1 other letter: leaving that one unanswered costs something." in line["more"]
        for nation in ("Saxony", "Württemberg", "Baden", "Denmark", "Hesse"):
            dm.push(_letter("open_borders", nation=nation, turn=world.current_turn))
        crowded = today.desk(world)["envoys"]
        assert crowded["n"] == dm.get_mailbox_count() == 7
        assert len(envoys.HEAD.format(n=7) + crowded["text"]) <= envoys.LINE_CAP, crowded["text"]

    def test_many_courts_fit_the_line(self, world):
        for nation in ("Bavaria", "Saxony", "Württemberg", "Baden", "Denmark"):
            world.dialogue_manager.push(_letter("open_borders", nation=nation, turn=world.current_turn))
        line = today.desk(world)["envoys"]
        assert line["n"] == 5
        assert len(envoys.HEAD.format(n=5) + line["text"]) <= envoys.LINE_CAP

    def test_what_a_letter_asks_is_read_from_its_terms(self, world):
        cool = _letter("friendly_gift", nation="Saxony", turn=world.current_turn)
        cool["context"]["proposal"] = {"type": "open_borders"}
        world.dialogue_manager.push(cool)
        world.dialogue_manager.push(_letter("alliance", nation="Bavaria", turn=world.current_turn))
        more = today.desk(world)["envoys"]["more"]
        assert more.startswith("They ask open borders and an alliance. Saxony offers gold if you sign.")

    def test_a_letter_that_names_no_court_still_has_its_line(self, world):
        lone = {"type": "incoming_proposal", "turn_created": world.current_turn,
                "context": {"proposal_type": "open_borders"}}
        world.dialogue_manager.push(lone)
        line = envoys.desk_line(world)
        assert line and line["text"] == "A court writes. No answer is owed." and line["n"] == 1

    def test_a_great_courts_letter_says_it_keeps_the_cabinet_shut(self, world):
        """The user's ruling S14G-D3 stands: a great court's letter shuts the
        Cabinet until it is answered — a courtesy too. Its letter waits in
        Envoys with no price at the turn's end, so every surface says the
        lock where it would say "no answer is owed" (review, Dec 8, 2026:
        the line said "no answer is owed" of a letter that shut the Cabinet)."""
        dm = world.dialogue_manager
        courtesy = _letter("open_borders", nation="Prussia", turn=world.current_turn)
        dm.push(courtesy)
        assert envoys.waits(courtesy) and dm.item_locks_cabinet(courtesy), "the ruling's lock is untouched"
        line = today.desk(world)["envoys"]
        assert line["text"] == "Prussia writes — the Cabinet stays shut until it is answered."
        assert len(envoys.HEAD.format(n=1) + line["text"]) <= envoys.LINE_CAP
        assert ("Prussia's letter stands unanswered — the Cabinet stays shut until it is answered or the "
                "turn ends.") in line["more"]
        mark = [m for m in turn_marks.marks(world) if m["kind"] == "envoy"][0]
        assert mark["line"] == ("Prussia's envoy waits in Envoys — the Cabinet stays shut until the letter is "
                                "answered or the turn ends.") and mark["tone"] == "warn"
        dm.push(_letter("friendly_gift", nation="Bavaria", turn=world.current_turn))
        both = today.desk(world)["envoys"]
        assert both["text"] == "Prussia and Bavaria write — the Cabinet stays shut until Prussia is answered."
        assert len(envoys.HEAD.format(n=2) + both["text"]) <= envoys.LINE_CAP
        small = [m for m in turn_marks.marks(world) if m.get("nation") == "Bavaria"][0]
        assert small["line"] == "Bavaria's envoy waits in Envoys — no answer is owed."

    def test_many_great_courts_still_fit_the_line(self, world):
        for nation in ("Prussia", "Russia", "Austria", "Britain", "Bavaria"):
            world.dialogue_manager.push(_letter("open_borders", nation=nation, turn=world.current_turn))
        line = today.desk(world)["envoys"]
        assert len(envoys.HEAD.format(n=5) + line["text"]) <= envoys.LINE_CAP, line["text"]
        assert "Cabinet" in line["text"]

    def test_the_seam_down_counts_every_lapsing_letter_as_before(self, world, monkeypatch):
        monkeypatch.setattr(envoys, "the_letters_wait_in_one_list", lambda: False)
        world.dialogue_manager.push(_letter("friendly_gift", turn=world.current_turn))
        desk = today.desk(world)
        assert "envoys" not in desk
        assert [r for r in desk.get("decide") or [] if str(r.get("id", "")).startswith("lapse")]
        assert envoys.lapsing_free_count(world) == 0

    def test_the_reply_carries_the_free_count_and_the_client_leaves_it_out(self, world, monkeypatch):
        import backend.main as M
        world.dialogue_manager.push(_letter("friendly_gift", turn=world.current_turn))
        assert M._free_letter_count(world) == 1
        main = _src("scripts/main.gd")
        assert 'diplo_data["pending_free_letter_count"] = response.get(' in main
        assert ("_current_lapsing_count = maxi(0, _current_lapsing_count\n"
                '\t\t\t\t- int(diplo_data.get("pending_free_letter_count", 0)))') in main


# ═══════════════════════════════════════════════════════════════════════
# 2. The report's head — five lines at most, the rest folded
# ═══════════════════════════════════════════════════════════════════════

def _digest(**rows):
    return {"while_you_waited": rows}


class TestTheReportIsFiveLines:

    def _was(self, world):
        return turn_head.before(world)

    def test_a_quiet_turn_says_so_in_one_line(self, world):
        head = turn_head.build(world, _digest(), self._was(world))
        assert [r["kind"] for r in head["lines"]] == ["quiet"]
        assert head["lines"][0]["text"] == turn_head.QUIET_LINE and head["more"] == 0

    def test_one_line_a_kind_and_every_row_folded_whole(self, world):
        lost = [{"region": r, "line": f"You lost {r}."} for r in ("Bavaria", "Swabia", "Tyrol", "Franconia")]
        gained = [{"region": "Venetia", "line": "You took Venetia."}]
        battles = [{"place": "Ulm", "line": "Ney beat Mack at Ulm.", "result": "won", "ours": "Ney", "theirs": "Mack"}]
        head = turn_head.build(world, _digest(lost=lost, gained=gained, battles=battles), self._was(world))
        kinds = [r["kind"] for r in head["lines"]]
        assert kinds == ["lost", "battle", "gained"]
        assert head["lines"][0]["text"] == "You lost 4 provinces: Bavaria, Swabia, Tyrol and 1 more."
        assert head["lines"][1]["text"] == "Ney beat Mack at Ulm."
        assert [r["region"] for r in head["rest"]] == ["Bavaria", "Swabia", "Tyrol", "Franconia"]
        assert head["more"] == len(head["rest"])

    def test_never_more_than_five_and_the_kinds_left_are_folded(self, world):
        digest = _digest(
            lost=[{"region": "Bavaria", "line": "You lost Bavaria."}],
            battles=[{"place": "Ulm", "line": "Ney beat Mack at Ulm.", "result": "won"}],
            gained=[{"region": "Venetia", "line": "You took Venetia."}],
            beside=[{"at": "Tyrol", "line": "Austrians stand beside Tyrol."}],
            friends_lost=[{"region": "Saxony", "line": "Saxony lost Dresden."}],
            friends_gained=[{"region": "Baden", "line": "Baden took Breisgau."}])
        head = turn_head.build(world, digest, self._was(world))
        # FUN4-29: the box's own heading is one of the five lines a reader
        # meets above the fold (M1's rule leaves out only the window's title)
        assert len(head["lines"]) <= turn_head.HEAD_ROWS == turn_head.HEAD_MAX - 1 == 4
        folded = {r["kind"] for r in head["rest"]}
        assert "allies" in folded or "beside" in folded
        for row in head["lines"] + head["rest"]:
            assert len(row["text"]) <= turn_head.LINE_CAP

    def test_a_court_that_declared_war_is_a_turned_line(self, world):
        from backend.game_logic.diplomacy import set_diplomatic_state
        was = self._was(world)
        set_diplomatic_state(world, "France", "Prussia", "WAR", "test")
        head = turn_head.build(world, _digest(), was)
        turned = [r for r in head["lines"] if r["kind"] == "turned"]
        assert turned and turned[0]["text"].endswith("is now at war with you.")
        assert turned[0]["nation"] == "Prussia" and turned[0]["region"] == world.get_nation_capital("Prussia")

    def test_an_ultimatum_says_what_waiting_does_and_never_a_price_it_lacks(self, world):
        was = turn_head.before(world)
        world.dialogue_manager.push(_letter("demand", nation="Prussia", dtype="incoming_ultimatum",
                                            turn=world.current_turn))
        rows = turn_head._turned_rows(world, was)
        assert [r["text"] for r in rows] == [
            "Prussia sent you an ultimatum — it shuts the Cabinet until you answer it or the turn ends."]
        assert rows[0]["nation"] == "Prussia"

    @pytest.mark.parametrize("title, speaker, expect, named", [
        ("Marshal Lannes seeks an audience", "Lannes", "Marshal Lannes seeks an audience. His card is on", 1),
        ("An account is asked at Munich", "Lannes", "Lannes asks to be heard — an account is asked at Munich. "
                                                    "His card is on", 1),
        ("The marshals petition the Emperor", "Ney", "The marshals petition the Emperor — the card is on", 0),
    ])
    def test_the_marshals_line_names_him_once(self, world, title, speaker, expect, named):
        """Review, Dec 8: "Lannes asks to be heard — marshal Lannes seeks an
        audience" said his name twice."""
        was = turn_head.before(world)
        world.pending_marshal_petition = {"kind": "x", "title": title, "speaker": speaker}
        row = turn_head._marshal_line(world, {}, was)
        assert row and row["text"].startswith(expect), row
        assert row["text"].count(speaker) == named
        assert "marshal Lannes" not in row["text"]

    def test_a_turn_of_naught_is_read_as_a_turn(self, world):
        world.event_log = [{"turn": 0, "type": "fleet_laid_down", "nation": "France"}]
        assert wake._recent_events(world, 0) == world.event_log
        assert wake._navy(world, 0) == "fleet_laid_down"

    def test_a_system_that_woke_joins_the_lines_while_there_is_room(self):
        head = {"lines": [{"text": "a", "kind": "lost"}], "rest": [], "more": 0}
        out = turn_head.with_woke(head, [{"system": "navy", "text": wake.line("navy")}])
        assert out["lines"][-1]["kind"] == "woke" and out["lines"][-1]["system"] == "navy"
        full = {"lines": [{"text": str(i), "kind": "lost"} for i in range(turn_head.HEAD_ROWS)],
                "rest": [{"text": "r"}], "more": 1}
        out = turn_head.with_woke(full, [{"system": "navy", "text": wake.line("navy")}, {"system": "x"}])
        # review, Dec 8: the wake explains a mark that appears this turn, so it
        # stands in the head even when it is full; the line it displaces
        # opens the fold
        assert len(out["lines"]) == turn_head.HEAD_ROWS and out["lines"][-1]["system"] == "navy"
        assert [r["text"] for r in out["rest"]] == ["3", "r"] and out["more"] == 2
        two = turn_head.with_woke(full, [{"system": "navy", "text": "a"}, {"system": "laws", "text": "b"}])
        assert two["lines"][-1]["system"] == "navy"
        assert [r.get("system", r["text"]) for r in two["rest"]] == ["3", "laws", "r"]

    def test_a_full_turn_meets_five_lines_with_its_heading(self, world, monkeypatch):
        """FUN4-29: every kind, the marshal line, a goal and a wake — the rows
        stay four, and the box draws ONE heading above them: five lines above
        the fold, whatever the turn held."""
        digest = _digest(
            lost=[{"region": "Bavaria", "line": "You lost Bavaria."}],
            battles=[{"place": "Ulm", "line": "Ney beat Mack at Ulm.", "result": "won"}],
            gained=[{"region": "Venetia", "line": "You took Venetia."}],
            beside=[{"at": "Tyrol", "line": "Austrians stand beside Tyrol."}])
        monkeypatch.setattr(turn_head, "_marshal_line",
                            lambda *a: {"text": 'Ney: "Sire."', "tone": "info", "kind": "marshal"})
        monkeypatch.setattr(turn_head, "_goal_lines",
                            lambda *a: [{"text": "A goal is met: Beat Mack.", "tone": "good", "kind": "goal"}])
        head = turn_head.build(world, digest, self._was(world))
        head = turn_head.with_woke(head, [{"system": "navy", "text": wake.line("navy")}])
        assert len(head["lines"]) == turn_head.HEAD_ROWS
        assert [r["kind"] for r in head["lines"]][-1] == "woke"
        assert head["more"] == len(head["rest"]) > 0
        src = (CLIENT / "scripts" / "enemy_phase_dialog.gd").read_text(encoding="utf-8")
        block = src[src.index("func _head_block()"):src.index("func _head_fold_line(")]
        assert block.count("WHAT CHANGED FOR YOU") == 1
        assert 1 + len(head["lines"]) <= turn_head.HEAD_MAX

    def test_the_seam_down_writes_no_head(self, world, monkeypatch):
        monkeypatch.setattr(turn_head, "the_report_is_five_lines", lambda: False)
        assert turn_head.build(world, _digest(), {"foes": []}) == {}
        assert turn_head.before(world) == {}


# ═══════════════════════════════════════════════════════════════════════
# 3. The turn told on the map
# ═══════════════════════════════════════════════════════════════════════

class TestTheTurnOnTheMap:

    def _digest(self):
        return {"battles": [{"place": "Ulm", "line": "Ney beat Mack at Ulm.", "result": "won",
                             "ours": "Ney", "theirs": "Mack"}],
                "lost": [{"region": "Tyrol", "line": "You lost Tyrol."}],
                "gained": [{"region": "Venetia", "line": "You took Venetia."}]}

    def test_the_marks_are_the_reports_own_rows(self, world):
        head = {"lines": [{"kind": "turned", "region": "Berlin", "text": "Prussia is now at war with you.",
                           "tone": "bad", "nation": "Prussia"}], "rest": []}
        marks = turn_marks.build(world, self._digest(), head)
        assert [(m["kind"], m["region"], m["open"]) for m in marks] == [
            ("battle", "Ulm", "report"), ("lost", "Tyrol", "province"), ("gained", "Venetia", "province"),
            ("turned", "Berlin", "court")]
        assert marks[0]["line"] == "Ney beat Mack at Ulm." and marks[3]["nation"] == "Prussia"
        # FUN4-52: the report under a mark never says the mark's own line again
        assert marks[0]["lines"] == [], "no battle report on this board — nothing but the head to say"

    def test_no_arrival_line_says_the_corps_came_as_ordered(self):
        """FUN4-53 (the press of December 8): a corps that marched to the guns
        by its own judgement was told as having come "as ordered". The arrival
        banks fire whoever sent the corps; only the hostile-forced bank (a
        SUPPORT order obeyed under protest) may say it was ordered."""
        from backend.game_logic import battle_report
        banks = [k for k in battle_report._OBSERVATIONS if k.startswith("coordination_reinforcement_")]
        assert {"coordination_reinforcement_arrival", "coordination_reinforcement_arrival_held",
                "coordination_reinforcement_arrival_lost", "coordination_reinforcement_mixed"} <= set(banks)
        said = [line for k in banks for line in battle_report._OBSERVATIONS[k] if "ordered" in line.lower()]
        assert said == []

    def test_a_battle_marks_report_never_repeats_its_line(self, world):
        """FUN4-52 (the press of December 8): the hover and the log said the
        battle's line twice — once as the mark's head, once as the report's
        first row."""
        phase = {"nations": {"Austria": {"actions": [{
            "battle_name": "Battle of Ulm",
            "battle_report": {"casualty_summary": {"attacker_name": "Ney", "defender_name": "Mack"},
                              "observation": "The Austrian line broke at noon.",
                              "marshal_voice": "Ney: “They ran, Sire.”"}}]}}}
        mark = turn_marks.build(world, self._digest(), {}, phase)[0]
        assert mark["line"] == "Ney beat Mack at Ulm."
        assert mark["lines"] == ["The Austrian line broke at noon.", "Ney: “They ran, Sire.”"]

    def test_a_mark_stays_until_the_next_end_turn_and_rides_a_save(self, world):
        turn_marks.stamp(world, self._digest(), {})
        assert len(turn_marks.marks(world)) == 3
        again = WorldState.from_dict(json.loads(json.dumps(world.to_dict(), default=str)))
        assert turn_marks.marks(again) == turn_marks.marks(world)
        world.current_turn += 1
        assert turn_marks.marks(world) == [], "a mark is shown only on the turn it was written for"
        turn_marks.stamp(world, {}, {})
        assert turn_marks.STORE_KEY not in world.moments, "a quiet turn clears the store"

    def test_a_mark_of_several_full_reports_rides_a_save_whole(self, world):
        """FUN4-63 (the whole suite, December 8): a province's one mark holds
        every battle fought there (FUN4-33) — here two full reports, twelve
        lines — but a save read back kept six; the treaty fuzzer's round trip
        and the forty-turn save faults both caught it. A mark is stored
        through the load's own cleaner, with room for four battles' reports."""
        def fought(ours, theirs, word):
            return {"battle_name": f"Battle of Milan ({word})",
                    "battle_report": {"casualty_summary": {"attacker_name": theirs, "defender_name": ours},
                                      "observation": f"{word}: the line held till noon.",
                                      "marshal_voice": f"{ours}: “{word}, Sire.”",
                                      "enemy_voice": f"{theirs}: “{word}.”",
                                      "morale_line": f"{word}: our men are shaken.",
                                      "campaign_cost_note": f"{word}: guns lost."}}
        phase = {"nations": {"Austria": {"actions": [fought("Massena", "Archduke Charles", "First"),
                                                      fought("Teulie", "Archduke Charles", "Second")]}}}
        digest = {"battles": [
            {"place": "Milan", "line": "Milan: Archduke Charles attacked Massena — no winner.", "result": "draw",
             "ours": "Massena", "theirs": "Archduke Charles"},
            {"place": "Milan", "line": "Milan: Archduke Charles attacked Teulie and won.", "result": "lost",
             "ours": "Teulie", "theirs": "Archduke Charles"}]}
        turn_marks.stamp(world, digest, {}, phase)
        milan = next(m for m in turn_marks.marks(world) if m["kind"] == "battle")
        assert len(milan["lines"]) > turn_marks.REPORT_LINES + 1, milan["lines"]
        assert "Second: guns lost." in milan["lines"], "the second battle's report is kept whole"
        again = WorldState.from_dict(json.loads(json.dumps(world.to_dict(), default=str)))
        assert again.moments[turn_marks.STORE_KEY] == world.moments[turn_marks.STORE_KEY]

    def test_several_battles_in_one_province_are_one_mark_naming_them_all(self, world):
        """FUN4-33: the walk of December 8 fought two battles at Milan; the mark
        named only the first ("no winner") while the report said one was lost."""
        digest = {"battles": [
            {"place": "Milan", "line": "Milan: Archduke Charles attacked Massena — no winner.", "result": "draw",
             "ours": "Massena", "theirs": "Archduke Charles"},
            {"place": "Milan", "line": "Milan: Archduke Charles attacked Teulie and won.", "result": "lost",
             "ours": "Teulie", "theirs": "Archduke Charles"},
            {"place": "Ulm", "line": "Ney beat Mack at Ulm.", "result": "won", "ours": "Ney", "theirs": "Mack"}]}
        marks = [m for m in turn_marks.build(world, digest, {}) if m["kind"] == "battle"]
        assert [m["region"] for m in marks] == ["Milan", "Ulm"]
        milan = marks[0]
        assert milan["line"] == "2 battles at Milan: 1 lost, 1 with no winner."
        assert milan["tone"] == "bad", "a loss outweighs a draw"
        assert milan["lines"][:1] == ["Milan: Archduke Charles attacked Massena — no winner."]
        assert "Milan: Archduke Charles attacked Teulie and won." in milan["lines"]
        assert marks[1]["line"] == "Ney beat Mack at Ulm." and marks[1]["tone"] == "good"

    def test_an_envoy_waits_at_his_courts_capital(self, world):
        world.dialogue_manager.push(_letter("friendly_gift", turn=world.current_turn))
        world.dialogue_manager.push(_letter("peace", nation="Austria", turn=world.current_turn))
        rows = {m["nation"]: m for m in turn_marks.marks(world) if m["kind"] == "envoy"}
        assert rows["Bavaria"]["region"] == "Munich" and rows["Bavaria"]["open"] == "letter"
        assert rows["Bavaria"]["line"] == "Bavaria's envoy waits in Envoys — no answer is owed."
        assert rows["Austria"]["tone"] == "warn"
        assert rows["Austria"]["line"].endswith("answer before the turn ends, or the letter lapses.")

    def test_a_call_to_arms_that_stands_longer_never_says_before_the_turn_ends(self, world):
        """FUN4-4: the envoy mark said "answer before the turn ends" of an ally's
        call to arms, which stands to its own answer-by turn — the mark asks the
        lapse's one predicate (`item_lapses`) which letters end with this turn."""
        from backend.game_logic.call_to_arms import CALL_TO_ARMS_TYPE
        now = world.current_turn
        call = _letter(CALL_TO_ARMS_TYPE, nation="Bavaria", turn=now)
        call["context"]["proposal"] = {"type": CALL_TO_ARMS_TYPE, "proposer_nation": "Bavaria",
                                       "issued_turn": now, "answer_by_turn": now + 1}
        world.dialogue_manager.push(call)
        assert not world.dialogue_manager.item_lapses(call, now), "it stands to its answer-by turn"
        row = next(m for m in turn_marks.marks(world) if m["kind"] == "envoy" and m["nation"] == "Bavaria")
        assert row["line"] == "Bavaria's envoy waits — an answer is owed."
        world.current_turn = now + 1
        assert world.dialogue_manager.item_lapses(call, now + 1)
        row = next(m for m in turn_marks.marks(world) if m["kind"] == "envoy" and m["nation"] == "Bavaria")
        assert row["line"] == "Bavaria's envoy waits — answer before the turn ends, or the letter lapses."

    def test_several_courts_turning_mark_each_courts_own_capital(self, world):
        was = turn_head.before(world)
        for nation in ("Prussia", "Russia"):
            world.dialogue_manager.push(_letter("demand", nation=nation, dtype="incoming_ultimatum",
                                                turn=world.current_turn))
        head = turn_head.build(world, {}, was)
        joined = [r for r in head["lines"] if r.get("kind") == "turned"]
        assert joined and "Prussia and Russia turned against you." == joined[0]["text"]
        assert "nation" not in joined[0], "the line for several courts names no one court"
        marks = [m for m in turn_marks.build(world, {}, head) if m["kind"] == "turned"]
        assert sorted(m["nation"] for m in marks) == ["Prussia", "Russia"]
        assert all(m["region"] == world.get_nation_capital(m["nation"]) for m in marks)
        assert all(m["open"] == "court" for m in marks)

    def test_the_envoys_seam_down_reads_every_letter_as_it_was(self, world, monkeypatch):
        """Review, Dec 8: the map's envoy mark and the strip read the free
        rule without its seam — down, a free letter opened itself again but
        its mark still said "no answer is owed" and the strip still left it
        out."""
        monkeypatch.setattr(envoys, "the_letters_wait_in_one_list", lambda: False)
        world.dialogue_manager.push(_letter("friendly_gift", nation="Bavaria", turn=world.current_turn))
        envoy = [m for m in turn_marks.marks(world) if m["kind"] == "envoy"]
        assert envoy and "no answer is owed" not in envoy[0]["line"]
        assert envoy[0]["line"] == "Bavaria's envoy waits — answer before the turn ends, or the letter lapses."
        assert [r for r in coming.rows(world) if r["kind"] == "letter"], "the strip counts it again"

    def test_the_seam_down_marks_nothing(self, world, monkeypatch):
        monkeypatch.setattr(turn_marks, "the_turn_is_told_on_the_map", lambda: False)
        turn_marks.stamp(world, self._digest(), {})
        world.dialogue_manager.push(_letter("friendly_gift", turn=world.current_turn))
        assert turn_marks.marks(world) == [] and turn_marks.STORE_KEY not in world.moments


# ═══════════════════════════════════════════════════════════════════════
# 4. Systems wake when they matter
# ═══════════════════════════════════════════════════════════════════════

class TestSystemsWake:

    def test_the_1805_boot_arms_the_store_with_what_already_touches_france(self, world):
        assert world.moments[wake.STORE_KEY] == {"awake": {"leagues": 1}}
        assert "navy" in wake.asleep(world) and "leagues" not in wake.asleep(world)
        assert wake.payload(world) == {"asleep": [{"system": "navy", "chips": ["admiralty"],
                                                   "notices": ["naval_state_changed"], "strip": []}]}

    def test_a_fleet_sailing_for_france_wakes_the_navy_once_with_its_line(self, world):
        turn = world.current_turn
        world.event_log.append({"type": "fleet_laid_down", "nation": "France", "turn": turn})
        world.current_turn += 1
        woke = wake.tick(world, turn)
        assert [w["system"] for w in woke] == ["navy"]
        assert woke[0]["text"] == wake.line("navy") and "navy" not in wake.asleep(world)
        assert wake.tick(world, turn) == [], "a system that woke stays awake: its line is said once"
        assert wake.payload(world) is None

    def test_another_courts_fleet_does_not_wake_it(self, world):
        turn = world.current_turn
        world.event_log.append({"type": "fleet_laid_down", "nation": "Spain", "turn": turn})
        assert wake.tick(world, turn) == []

    @pytest.mark.parametrize("system", wake.ORDER)
    def test_every_line_is_plain_short_and_names_its_screen_in_the_house_form(self, system):
        text = wake.line(system)
        assert text.startswith("Sire, ") and len(text) <= wake.LINE_CAP
        assert "{pointer}" not in text
        assert not re.search(r"\(\w\)", text), "never a bare (G): the house form names the screen and its key"

    def test_the_boot_leaves_the_province_cache_cold(self):
        """FUN4-64 (the whole suite, December 8): arming the store at the boot
        read every system's predicate, and the reads filled the per-turn
        province cache; a board that handed France's provinces to Spain
        straight after the boot was then priced with France's 28 (the chest's
        IQ1-2 and IQ1-5 pins). The boot leaves the cache as it found it."""
        fresh = WorldState.from_scenario(SCENARIO, seed="historical")
        assert fresh.moments[wake.STORE_KEY] == {"awake": {"leagues": 1}}, "the store was armed"
        given = next(name for name, r in fresh.regions.items() if r.controller == "France")
        fresh.regions[given].controller = "Spain"
        assert given not in fresh.get_nation_regions("France")
        assert given in fresh.get_nation_regions("Spain")

    def test_a_world_without_the_store_shows_every_system(self):
        bare = WorldState()
        assert wake.asleep(bare) == [] and wake.payload(bare) is None and wake.tick(bare, 1) == []

    def test_the_store_rides_a_save_whole(self, world):
        world.moments[wake.STORE_KEY]["awake"]["navy"] = 3
        again = WorldState.from_dict(json.loads(json.dumps(world.to_dict(), default=str)))
        assert again.moments[wake.STORE_KEY] == {"awake": {"leagues": 1, "navy": 3}}

    def test_the_seam_down_hides_nothing(self, world, monkeypatch):
        monkeypatch.setattr(wake, "systems_wake_when_they_matter", lambda: False)
        assert wake.asleep(world) == [] and wake.payload(world) is None


# ═══════════════════════════════════════════════════════════════════════
# 5. The strip of what is coming (M3: crafted boards, one per kind)
# ═══════════════════════════════════════════════════════════════════════

class TestTheStripsClocks:

    def _kinds(self, world):
        return {r["kind"]: r for r in coming.rows(world)}

    def test_the_judgement_is_always_shown_and_ends_on_its_turn(self, world):
        from backend.game_logic import game_end
        row = self._kinds(world)["judged"]
        vt = int(game_end.verdict_turn(world))
        assert row["turns"] == vt - world.current_turn + 1 and row["due"] == vt + 1
        assert row["line"] == f"History judges the Empire in {row['turns']} turns (turn {vt})."
        # FUN4-34: the chip's face says what it counts — M2's first reading took
        # a medal and "38" for "the medal count"
        assert row["face"] == f"History judges in {row['turns']} turns"
        world.current_turn = vt
        assert self._kinds(world)["judged"]["line"].startswith("History judges the Empire when this turn ends")
        assert self._kinds(world)["judged"]["face"] == "History judges when this turn ends"

    def _end_turns(self, world, monkeypatch, n):
        client = TestTheEndTurnCarriesIt()._client(world, monkeypatch)
        for _ in range(n):
            reply = client.post("/command", json={"command": "end turn"}).json()
            hops = 0
            while isinstance(reply, dict) and reply.get("battle_hand") and hops < 20:
                answer = {"action": "leave"}
                if reply["battle_hand"].get("battle_id"):
                    answer["battle_id"] = reply["battle_hand"]["battle_id"]
                reply = client.post("/battle_hand", json=answer).json()
                hops += 1

    def test_a_priced_letter_ends_when_the_strip_says_and_a_free_one_is_no_clock(self, world, monkeypatch):
        world.dialogue_manager.push(_letter("friendly_gift", turn=world.current_turn))
        assert "letter" not in self._kinds(world), "a free letter's end costs nothing"
        peace = _letter("peace", nation="Austria", turn=world.current_turn)
        world.dialogue_manager.push(peace)
        row = self._kinds(world)["letter"]
        assert row["turns"] == 1 and row["door"] == {"kind": "envoys"}
        assert row["line"] == "Austria's letter lapses when this turn ends if you do not answer it."
        assert row["face"] == "Austria's letter lapses when this turn ends"
        self._end_turns(world, monkeypatch, 1)
        dm = world.dialogue_manager
        assert all(d is not peace for d in [dm.peek()] + list(dm.iter_queue())), "it lapsed at that End Turn"

    def test_a_letter_of_state_is_named_by_its_title_and_counted_from_its_arrival(self, world):
        """FUN4-31: the walk of December 8 read "A court's letter lapses when
        this turn ends" of The Bavarian Match — the Cabinet's own letter, which
        no court wrote — and showed its clock only on its last turn."""
        from backend.game_logic import moments
        now = world.current_turn
        world.dialogue_manager.push({
            "type": "incoming_proposal", "turn_created": now,
            "context": {"proposal_type": moments.MOMENT_LETTER_TYPE, "moment_id": "bavarian_match",
                        "issued_turn": now, "answer_by_turn": now + 1},
            "proposal_terms_summary": "The Bavarian Match",
            "popup_payload": {"is_moment": True, "title": "The Bavarian Match"}})
        row = self._kinds(world)["letter"]
        assert row["turns"] == 2
        assert row["line"] == "The Bavarian Match lapses in 2 turns if you do not answer it."
        assert row["face"] == "The Bavarian Match lapses in 2 turns"
        world.current_turn = now + 1
        row = self._kinds(world)["letter"]
        assert row["turns"] == 1
        assert row["line"] == "The Bavarian Match lapses when this turn ends if you do not answer it."
        assert row["face"] == "The Bavarian Match lapses when this turn ends"

    def test_a_long_title_is_a_letter_of_state_on_the_chip(self, world):
        from backend.game_logic import moments
        now = world.current_turn
        title = "The Question of the Rhenish Bishoprics"
        assert len(title) > coming.TITLE_FACE_MAX
        world.dialogue_manager.push({
            "type": "incoming_proposal", "turn_created": now,
            "context": {"proposal_type": moments.MOMENT_LETTER_TYPE, "moment_id": "rhenish_bishoprics",
                        "issued_turn": now, "answer_by_turn": now + 2},
            "proposal_terms_summary": title, "popup_payload": {"is_moment": True, "title": title}})
        row = self._kinds(world)["letter"]
        assert row["line"].startswith(title + " lapses in 3 turns"), "the hover keeps the whole title"
        assert row["face"] == "A letter of state lapses in 3 turns"

    def test_a_letter_that_names_no_court_is_never_a_courts(self, world):
        world.dialogue_manager.push(_letter("peace", nation="", turn=world.current_turn))
        row = self._kinds(world)["letter"]
        assert row["line"] == "A letter lapses when this turn ends if you do not answer it."
        assert row["face"] == "A letter lapses when this turn ends"

    def test_a_truce_ends_on_the_turn_it_says(self, world, monkeypatch):
        from backend.game_logic import diplomacy as D
        D.set_diplomatic_state(world, "France", "Austria", "ARMISTICE", "test")
        key = world._make_diplo_key("France", "Austria")
        world.armistice_turns[key] = D.ARMISTICE_DURATION - 2
        row = self._kinds(world)["truce"]
        assert row["turns"] == 2 and row["door"] == {"kind": "war", "opponent": "Austria"}
        assert row["face"] == "Truce with Austria ends in 2 turns"
        self._end_turns(world, monkeypatch, 1)
        assert world.get_diplomatic_state("France", "Austria") == "ARMISTICE"
        assert self._kinds(world)["truce"]["turns"] == 1
        self._end_turns(world, monkeypatch, 1)
        assert world.get_diplomatic_state("France", "Austria") != "ARMISTICE", "it ended on the turn it said"

    def test_an_unheld_conquest_rises_on_the_turn_it_says(self, world):
        from backend.game_logic import fear as F
        from tests.test_fun2_conquest_with_a_cost import _clear_austrian_armies, _turn
        _clear_austrian_armies(world)
        world.capture_region("Tyrol", "France")
        seen = []
        for _ in range(4):
            row = next(r for r in coming.rows(world) if r["kind"] == "rises" and r.get("region") == "Tyrol")
            assert row["turns"] == F.rises_in(world, world.regions["Tyrol"])
            assert row["face"] == coming._face("Tyrol rises", row["turns"])
            seen.append(row["turns"])
            assert world.regions["Tyrol"].controller == "France"
            _turn(world)
        assert seen == [4, 3, 2, 1] and world.regions["Tyrol"].controller == "Austria"

    def test_a_league_is_declared_on_the_turn_it_says(self, world):
        from backend.game_logic import coalition
        from tests.test_vp2_the_imperial_peaces_morning import _coalition_tick
        world.fear_rules = None        # the relation rule the league clock is pinned on (VP-2's board)
        world.active_coalition = None
        world.coalition_cooldown = 0
        world.threat_by_target["France"] = 70
        rows = [r for r in coming.rows(world) if r["kind"] == "league"]
        assert rows, coalition.league_clock(world)
        # a league has no one court: its chip opens the Balance of Europe
        # (review, Dec 8: the Cabinet door with no court did nothing)
        assert rows[0]["door"] == {"kind": "balance"}
        k = rows[0]["turns"]
        assert rows[0]["face"] == coming._face("A league is declared against you", k)
        for n in range(1, k + 1):
            assert not world.active_coalition, f"declared before the turn the strip said ({n - 1})"
            _coalition_tick(world)
        assert world.active_coalition, "declared on the turn the strip said"

    def test_the_congress_decides_on_the_turn_it_says(self, world):
        from backend.game_logic import congress
        from tests.test_congress_of_paris import _sit, _tick
        _sit(world)
        row = self._kinds(world)["congress"]
        assert row["turns"] == int(congress.record(world)["ends_turn"]) - world.current_turn + 1
        assert row["face"] == coming._face("Congress of Paris decides", row["turns"])
        for _ in range(row["turns"]):
            assert congress.record(world)["status"] == congress.SITTING
            _tick(world)
        assert congress.record(world)["status"] != congress.SITTING, "it decided on the turn it said"

    def test_a_march_arrives_on_the_turn_the_strip_says(self, world, monkeypatch):
        """Soult marches from Lorraine across French soil, far from any enemy:
        the strip's figure is the Ledger's own call, and he stands in Brittany at
        the end of exactly that many End Turns (a battle card on the way is left
        to its marshal, as the hands-off run leaves it)."""
        from backend.commands import strategic as road
        client = TestTheEndTurnCarriesIt()._client(world, monkeypatch)
        client.post("/command", json={"command": "Soult, march to Brittany"})
        soult = world.marshals["Soult"]
        assert soult.strategic_order is not None and soult.location != "Brittany"
        row = next(r for r in coming.rows(world) if r["kind"] == "march")
        want = road.order_turns_remaining(soult.strategic_order, world.current_turn,
                                          movement_range=soult.movement_range, before_tick=True,
                                          location=soult.location)
        assert row["turns"] == int(want) >= 1 and row["door"] == {"kind": "marshal", "marshal": "Soult"}
        assert row["line"] == f"Soult reaches Brittany {coming._when(row['turns'])}."
        assert row["face"] == coming._face("Soult reaches Brittany", row["turns"])
        for n in range(1, row["turns"] + 1):
            assert soult.location != "Brittany", f"he arrived before the turn the strip said ({n - 1})"
            reply = client.post("/command", json={"command": "end turn"}).json()
            hops = 0
            while isinstance(reply, dict) and reply.get("battle_hand") and hops < 20:
                block = reply["battle_hand"]
                answer = {"action": "leave"}
                if block.get("battle_id"):
                    answer["battle_id"] = block["battle_id"]
                reply = client.post("/battle_hand", json=answer).json()
                hops += 1
        assert soult.location == "Brittany", "he stands where the strip said, on the turn it said"

    def test_the_rows_are_nearest_first_and_capped(self, world):
        world.dialogue_manager.push(_letter("peace", nation="Austria", turn=world.current_turn))
        rows = coming.rows(world)
        assert [r["turns"] for r in rows] == sorted(r["turns"] for r in rows)
        assert len(rows) <= coming.MAX_ROWS
        for r in rows:
            assert isinstance(r["turns"], int) and isinstance(r["due"], int) and r["system"]
            # FUN4-34: never a bare figure on a chip
            assert r["face"].endswith("when this turn ends" if r["turns"] == 1 else f"in {r['turns']} turns"), r
            assert len(r["face"].split()) >= 4, r

    def test_the_face_says_when_in_plain_words_and_never_the_buttons_name(self):
        """A face that held "End Turn" made the End Turn button ambiguous to the
        walks, which press it by its words (the second reading's first walk,
        December 8: "Switzerland's letter lapses at End Turn"). FUN4-49: the
        last turn says "when this turn ends" — the second reading read "lapses
        this turn", seen the morning after an End Turn, as already lapsed."""
        assert coming._face("History judges", 1) == "History judges when this turn ends"
        assert coming._face("The Bavarian Match lapses", 1) == "The Bavarian Match lapses when this turn ends"
        assert coming._face("History judges", 2) == "History judges in 2 turns"
        assert coming._face("History judges", 38) == "History judges in 38 turns"
        for turns in (1, 2, 12):
            assert "end turn" not in coming._face("Austria's letter lapses", turns).lower()

    def test_the_seam_down_shows_nothing(self, world, monkeypatch):
        monkeypatch.setattr(coming, "the_strip_is_shown", lambda: False)
        assert coming.rows(world) == []


# ═══════════════════════════════════════════════════════════════════════
# 6. THE PEACE's definition in its hover
# ═══════════════════════════════════════════════════════════════════════

class TestThePeaceDefinesInItsHover:

    def test_the_line_keeps_the_aim_and_the_count_and_the_hover_defines(self, world):
        peace = today.desk(world)["peace"]
        assert re.fullmatch(r"Win the peace: hold \d+ titled provinces, then summon the Congress of Paris\. "
                            r"You hold \d+\.", peace["text"])
        assert peace["hint"].startswith("A titled province is one held for good:")

    def test_the_seam_down_defines_on_the_line(self, world, monkeypatch):
        monkeypatch.setattr(today, "the_peace_line_defines_in_its_hover", lambda: False)
        assert "titled province" in today.desk(world)["peace"]["text"]


# ═══════════════════════════════════════════════════════════════════════
# 7. The End Turn road carries it all
# ═══════════════════════════════════════════════════════════════════════

class TestTheEndTurnCarriesIt:

    def _client(self, world, monkeypatch):
        import backend.main as M
        from backend.commands.parser import CommandParser
        from fastapi.testclient import TestClient
        monkeypatch.setattr(M, "world", world)
        monkeypatch.setitem(M.game_state, "world", world)
        monkeypatch.setattr(M, "parser", CommandParser())
        return TestClient(M.app)

    def test_the_reply_opens_on_its_head_and_the_navy_wakes_in_it(self, world, monkeypatch):
        client = self._client(world, monkeypatch)
        world.event_log.append({"type": "fleet_laid_down", "nation": "France", "turn": world.current_turn})
        reply = client.post("/command", json={"command": "end turn"}).json()
        head = reply.get("turn_head") or {}
        assert 1 <= len(head.get("lines") or []) <= 5
        assert head["more"] == len(head.get("rest") or [])
        assert [r for r in head["lines"] + head["rest"] if r.get("kind") == "woke" and r.get("system") == "navy"]
        assert "woke" not in reply, "the line rides the head when there is one"
        assert "navy" not in wake.asleep(world)
        assert "wake" not in reply or not [r for r in reply["wake"]["asleep"] if r["system"] == "navy"]
        assert reply.get("desk"), "the desk rides the same reply"


class TestTheirOwnBattlesAreTold:
    """FUN4-46 / FUN4-47 (the second M2 walk, December 8, 2026: Murat went at
    Mack for glory and won; the report said only "Mack moved to Munich" and,
    as the marshal's line, "[Combat] Murat leads the charge! (Bold: +15%
    attack) …"). The digest read only the enemy phase, so a battle his corps
    fought while the turn turned outside it went untold; the marshal line read
    the attack's combat text; and a pursuit's row carried no battle at all, so
    a turn whose only fight was a pursuit said "none of your corps fought".
    Each driven through a real End Turn on a small board."""

    @staticmethod
    def _board(**where):
        from tests.conftest import MarshalFactory, WorldFactory
        ney = MarshalFactory.infantry(name="Ney", location=where.get("ney", "Rhineland"),
                                      strength=where.get("ney_men", 25000), personality="aggressive")
        murat = MarshalFactory.infantry(name="Murat", location="Lyon", strength=21000, personality="aggressive")
        mack = MarshalFactory.enemy(name="Mack", location=where.get("mack", "Rhineland"), nation="Austria",
                                    strength=where.get("mack_men", 12000), personality="cautious")
        board = WorldFactory.with_marshals([ney, murat, mack])
        key = "|".join(sorted(["France", "Austria"]))
        board.diplomatic_states[key] = "WAR"
        board.war_start_turns[key] = board.current_turn
        board.calculate_visibility()
        board.actions_remaining = 4
        return board

    @staticmethod
    def _end_turn(board, seed):
        import random
        from backend.commands.executor import CommandExecutor
        random.seed(seed)
        executor = CommandExecutor()
        return executor._meta._execute_end_turn({"action": "end_turn"}, {"world": board, "executor": executor})

    @staticmethod
    def _rows(reply):
        head = reply.get("turn_head") or {}
        return list(head.get("lines") or []), list(head.get("rest") or [])

    def test_a_marshal_who_went_for_glory_is_told_in_his_attacks_own_words(self):
        board = self._board()
        ney = board.marshals["Ney"]
        ney.jealous_of = "Murat"
        ney.jealousy_autonomous_warned = True
        reply = self._end_turn(board, 5)
        assert reply.get("jealousy_attacks"), "the board must fire the attack for glory"
        lines, rest = self._rows(reply)
        battles = [r for r in lines if r.get("kind") == "battle"]
        assert battles and battles[0]["text"].startswith("Rhineland: Ney attacked Mack"), lines
        marshal = [r for r in lines if r.get("kind") == "marshal"]
        assert marshal and marshal[0]["text"] == (
            "Ney, hungry for glory, has attacked Mack without waiting for orders."), lines
        for row in lines + rest:
            # FUN-5 (FUN4-60): the combat text lost its tag; it is known by its words.
            assert "being Bold" not in row["text"] and "(Bold:" not in row["text"], row
        assert not (reply.get("while_you_waited") or {}).get("quiet")
        mark = next(m for m in turn_marks.marks(board) if m["kind"] == "battle")
        assert mark["region"] == "Rhineland" and len(mark["lines"]) >= 1, mark   # the report is found
        assert mark["line"] not in mark["lines"], mark   # FUN4-52

    def test_a_pursuits_battle_rides_its_row_and_is_never_called_quiet(self):
        from backend.models.marshal import StrategicOrder
        board = self._board(ney_men=30000, mack="Bavaria", mack_men=9000)
        ney = board.marshals["Ney"]
        ney.strategic_order = StrategicOrder(command_type="PURSUE", target="Mack", target_type="marshal",
                                             started_turn=board.current_turn, original_command="Ney, pursue Mack")
        reply = self._end_turn(board, 3)
        row = next(r for r in reply.get("strategic_reports") or [] if r.get("marshal") == "Ney")
        assert row["message"].startswith("Ney catches up with Mack at Bavaria and attacks!"), row["message"]
        assert "being Bold" not in row["message"]   # FUN-5: the combat text, by its new words
        assert row["battle_message"] and row["battle_report"]
        assert [e for e in row["battle_details"]["events"] if e.get("type") == "battle"]
        lines, _ = self._rows(reply)
        assert turn_head.QUIET_LINE not in [r["text"] for r in lines], lines
        assert [r for r in lines if r.get("kind") == "battle" and r["text"].startswith("Bavaria: Ney attacked Mack")]
        mark = next(m for m in turn_marks.marks(board) if m["kind"] == "battle")
        assert mark["region"] == "Bavaria" and len(mark["lines"]) >= 1, mark
        assert mark["line"] not in mark["lines"], mark   # FUN4-52

    def test_a_glory_attack_with_no_beat_is_said_from_its_battle_never_its_combat_text(self, world):
        result = {"jealousy_attacks": [{
            "jealousy_autonomous": "Murat",
            "message": "[Combat] Murat leads the charge! (Bold: +15% attack)",
            "events": [{"type": "battle", "location": "Swabia", "attacker_nation": "France",
                        "defender_nation": "Austria", "attacker": {"name": "Murat"},
                        "defender": {"name": "Mack"}}]}]}
        row = turn_head._marshal_line(world, result, {})
        assert row["text"] == "Murat went at Mack at Swabia without waiting for orders.", row
        assert row["region"] == "Swabia"

    def test_one_battle_under_two_keys_of_a_row_is_told_once(self):
        from backend.game_logic import while_you_waited
        battle = {"type": "battle", "location": "Bavaria", "outcome": "attacker_victory",
                  "attacker": {"name": "Ney", "casualties": 900}, "defender": {"name": "Mack", "casualties": 2100}}
        result = {"strategic_reports": [{"marshal": "Ney", "events": [dict(battle)],
                                         "action_events": [dict(battle)]}]}
        first, after = while_you_waited._own_events(result)
        assert first == [] and len(after) == 1
        assert while_you_waited._own_events({"strategic_reports": [{"marshal": "Ney", "message": "x"}]}) == ([], [])


# ═══════════════════════════════════════════════════════════════════════
# 8. The client's half (source pins; the driven walk presses it)
# ═══════════════════════════════════════════════════════════════════════

class TestTheClientsHalf:

    def test_the_map_draws_hovers_and_presses_the_marks(self):
        layer = _src("scenes/map_order_layer.gd")
        for name in ("set_turn_marks", "turn_mark_at", "_draw_turn_marks", "turn_mark_slot_offset"):
            assert f"func {name}(" in layer, name
        assert "_turn_marks.is_empty()" in layer or "not _turn_marks.is_empty()" in layer
        base = _src("scenes/map_renderer_base.gd")
        assert "signal turn_mark_clicked(mark: Dictionary)" in base
        assert "turn_mark_clicked.emit(hovered_turn_mark.duplicate(true))" in base
        for door in ('"report"', '"province"', '"court"', '"letter"'):
            assert door in base[base.index("const TURN_MARK_DOORS"):base.index("const TURN_MARK_DOORS") + 600]
        assert "Utils.wrap_text(" in _func(base, "_draw_turn_mark_tooltip")
        main = _src("scripts/main.gd")
        assert "map_area.turn_mark_clicked.connect(_on_turn_mark_clicked)" in main
        press = _func(main, "_on_turn_mark_clicked")
        for door in ('"report"', '"province"', '"court"', '"letter"'):
            assert door in press, door

    def test_the_log_prints_the_five_lines_and_the_door_not_the_whole_dispatch(self):
        main = _src("scripts/main.gd")
        say = _func(main, "_say_the_head")
        assert "What changed for you" in say and "DISPATCH_DOOR_META" in say
        assert 'Keys.hint("dispatch")' in say and '"+" + str(more) + " more — "' in say

    def test_the_strip_has_its_doors_and_sits_beside_the_desk(self):
        strip = _src("scripts/coming_strip.gd")
        assert "signal door_pressed(door: Dictionary)" in strip
        for kind in coming.KIND_ORDER:
            assert f'"{kind}"' in strip, kind
        main = _src("scripts/main.gd")
        assert '_coming_strip.door_pressed.connect(_ic_open_door)' in main
        assert "func _fun4_fit_strip(" in main

    def test_a_chip_says_what_it_counts_and_the_strip_wraps(self):
        """FUN4-34 (M2's first blind reading, Dec 8): the judgement's chip, a
        medal and "38", read as "the medal count" — a chip draws the row's face
        in words, the judgement wears the hourglass, and the chips wrap short of
        the war list rather than run under it."""
        strip = _src("scripts/coming_strip.gd")
        assert 'chip.text = face if face != "" else str(turns)' in _func(strip, "_rebuild")
        assert '"judged": "turn"' in strip and '"medal"' not in strip
        assert "_row = HFlowContainer.new()" in strip
        for fn in ("natural_width", "widest_chip"):
            assert f"func {fn}(" in strip, fn
        fit = _func(_src("scripts/main.gd"), "_fun4_fit_strip")
        assert "_coming_strip.natural_width()" in fit and "_coming_strip.widest_chip()" in fit
        assert "Utils.hud_anchor_band(size).x - Utils.HUD_MARGIN" in fit, "it stops short of the war list"

    def test_a_sleeping_system_is_hidden_on_the_chips_the_rail_and_the_strip(self):
        top = _src("scripts/top_bar.gd")
        assert 'or _sleeping_chips.has("admiralty")' in _func(top, "update_admiralty")
        assert '_sleeping_chips.has("threat")' in _func(top, "_apply_threat")
        bar = _src("scripts/notification_bar.gd")
        upd = _func(bar, "update_notifications")
        assert upd.index("notifications = _awake_rows(notifications)") < upd.index("for notif in notifications:"), \
            "a hidden row is never marked seen: it rings on the turn it first shows"
        assert "_raw_notifications = kept" in _func(bar, "_on_dismiss_pressed")
        main = _src("scripts/main.gd")
        assert "notification_bar.set_hidden_types(_fun4_sleeping(\"notices\").keys(), refill)" in main
        assert "UiSettings.get_show_every_system()" in _func(main, "_fun4_sleeping")

    def test_the_reviews_client_fixes_hold(self):
        """Review, Dec 8 (three readers on a frozen copy): each finding tried
        against the code and fixed — pinned here by its own lines."""
        main = _src("scripts/main.gd")
        door = _func(main, "_ic_open_door")
        assert '"balance":' in door and 'open_diplomatic_ledger_review("ledger_balance")' in door
        strip = _src("scripts/coming_strip.gd")
        assert '"balance": "Click — the Balance of Europe: which courts fear France"' in strip
        assert '"war": "Click — this court in the Cabinet"' in strip, "a truce's chip never says war"
        # the strip goes with the HUD and the campaign, and dodges a raised window
        assert "_fun4_queue_fit_strip()" in _func(main, "_ui5_toggle_hud")
        assert main.count("_campaign_over = true\n\t\t_fun4_queue_fit_strip()") \
            + main.count("_campaign_over = true\n\t_fun4_queue_fit_strip()") == 2
        fit = _func(main, "_fun4_fit_strip")
        assert "bottom_left_ui.get_global_rect()" in fit and "shown = false" in fit
        assert "bottom_left_ui.item_rect_changed.connect(_fun4_queue_fit_strip)" in main
        # a mark that names no court opens its province
        court = _func(main, "_on_turn_mark_clicked")
        assert 'if str(mark.get("nation", "")) == "":' in court
        # a blocked Dispatch door says where the report waits
        assert "answer the question in front first" in _func(main, "_open_the_dispatch")
        base = _src("scenes/map_renderer_base.gd")
        assert "if not event.double_click:\n\t\t\t\t\tturn_mark_clicked.emit(" in base
        setter = _func(base, "set_turn_marks")
        assert setter.index("order_layer.set_turn_mark_hover(-1)") < setter.index("order_layer.set_turn_marks(entries)")
        terms = _src("scripts/codex_terms.gd")
        assert "in the 1805 campaign the courts already do" in terms
        assert "So does an ultimatum: left alone it lapses with the turn and is not counted as defied" in terms
        assert "an offer of peace, an ultimatum" not in terms

    def test_the_settings_switch_and_its_store(self):
        ui = _src("scripts/ui_settings.gd")
        assert "func get_show_every_system()" in ui and '"show_every_system"' in ui
        panel = _src("scripts/settings_panel.gd")
        assert "Show every system from the first turn" in panel
        assert "_fun4_rail_wake(true)" in _func(_src("scripts/main.gd"), "_on_pause_menu_closed")

    def test_help_teaches_each_new_surface(self):
        terms = _src("scripts/codex_terms.gd")
        for title in ("Envoys", "Systems that wake", "The turn on the map", "What is coming"):
            assert f'["{title}", ' in terms, title
        # FUN4-34 / FUN4-49: Help says the chips speak in words, never "the turns left (1 = …)"
        assert "Each chip says what is coming and when, in words" in terms
        assert "Each chip shows the turns left" not in terms

    def test_the_toasts_stand_below_the_strip(self):
        """FUN4-50 (the second M2 walk's turn 6, at the player's 5120 x 1377 /
        1.8): the autosave toast covered the strip's first chip as the new
        turn showed. The strip registers its rect; a toast column that would
        cross it stands just below it; a hidden strip clears it."""
        toast = _src("scripts/toast_layer.gd")
        assert "static func keep_clear_of(rect: Rect2) -> void:" in toast
        recentre = _func(toast, "_recentre")
        assert "Rect2(at, _column.size).intersects(_clear_of)" in recentre
        assert "at.y = _clear_of.end.y + 6.0" in recentre
        fit = _func(_src("scripts/main.gd"), "_fun4_fit_strip")
        assert "ToastLayer.keep_clear_of(_coming_strip.get_global_rect() if shown else Rect2())" in fit

    def test_the_save_format_reference_names_the_three_stores(self):
        doc = (REPO / "docs" / "SAVE_FORMAT_REFERENCE.md").read_text(encoding="utf-8")
        for key in ("moments.wake", "moments.turn_marks"):
            assert key in doc, key


# ═══════════════════════════════════════════════════════════════════════
# 9. The press of December 8, at the player's setup (FUN4-51…55)
# ═══════════════════════════════════════════════════════════════════════

def _call_args(src: str, start: int) -> list:
    """The top-level arguments of the call whose "(" ends at `start`."""
    depth, i, cur, out, in_str = 0, start, "", [], None
    while i < len(src):
        ch = src[i]
        if in_str:
            cur += ch
            if ch == "\\":
                cur += src[i + 1]
                i += 2
                continue
            if ch == in_str:
                in_str = None
        elif ch in "\"'":
            in_str = ch
            cur += ch
        elif ch in "([{":
            depth += 1
            cur += ch
        elif ch in ")]}":
            if depth == 0:
                out.append(cur.strip())
                return out
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
        i += 1
    return out


class TestThePressOfDecember8:

    def test_a_pursuit_ends_on_a_sentence_of_its_own(self, world):
        """FUN4-54: "Mack destroyed", shown after the pursuer's name and before
        his own quoted line, read "Ney: Mack destroyed Ney: ..." — as if Mack
        had destroyed Ney. One wording, at both of the pursuit's ends."""
        from backend.commands import strategic
        assert strategic.pursuit_over("Mack", "destroyed") == "Mack destroyed — the pursuit is over."
        assert strategic.pursuit_over("Mack", "taken prisoner").startswith("Mack taken prisoner — ")
        src = (REPO / "backend" / "commands" / "strategic.py").read_text(encoding="utf-8")
        assert src.count("pursuit_over(") == 3          # the helper and its two ends
        assert 'f"{_quarry} {_fate}"' not in src and 'f"{_hum(order.target)} {_fate}"' not in src

    def test_the_notice_names_each_order_in_plain_words(self, world):
        """FUN4-54: the rail said "Ney has completed their PURSUE order —
        arrived at Bavaria." of every order — the raw key, and "arrived" of a
        pursuit, a hold and a support."""
        from backend.commands.strategic import StrategicOrderProcessor, pursuit_over
        from backend.models.marshal import StrategicOrder
        from backend.notifications import STRATEGIC_ORDER_COMPLETE
        ney = world.get_marshal("Ney")
        cases = {"MOVE_TO": (f"Ney arrives at {ney.location} and holds it.", "Ney arrived"),
                 "PURSUE": (pursuit_over("Mack", "destroyed"), "Ney's pursuit is over"),
                 "HOLD": ("the hold ran its two turns", "Ney's hold is over"),
                 "SUPPORT": ("Soult is secure", "Ney's support is over")}
        for kind, (reason, title) in cases.items():
            world.notifications = type(world.notifications)()
            ney.strategic_order = StrategicOrder(kind, "Mack" if kind == "PURSUE" else ney.location,
                                                 target_type="region", started_turn=1,
                                                 original_command="Ney, carry on", path=[])
            StrategicOrderProcessor(None)._complete_order(ney, world, reason)
            notice = next(n for n in world.notifications.get_pending()
                          if n["type"] == STRATEGIC_ORDER_COMPLETE)
            assert notice["title"] == title, (kind, notice)
            for word in (kind, "completed their", "arrived at"):
                assert word not in notice["message"], (kind, notice["message"])
            assert notice["message"].count(ney.location) == 1, (kind, notice["message"])
            assert notice["message"][0].isupper() and notice["message"][-1] in ".!?", notice["message"]

    def test_the_attack_chip_hover_is_its_tip_never_its_icon(self):
        """FUN4-55: the province panel's attack chip passed its hover fifth —
        where the icon's path goes — so the engine reported a missing picture
        and the chip never showed its hover."""
        panel = _src("scripts/region_panel.gd")
        head = "Utils.bb_button_chip("
        calls = [m.start() + len(head) for m in re.finditer(
            r'Utils\.bb_button_chip\("do:" \+ m_name \+ ", attack " \+ enemy_shown, ', panel)]
        tipped = [args for args in (_call_args(panel, at) for at in calls) if len(args) > 4]
        assert len(calls) == 2 and len(tipped) == 1, calls   # the row's plain chip, and the one with a hover
        assert tipped[0][4] == '""' and tipped[0][5] == '" · ".join(PackedStringArray(tips))', tipped

    def test_the_map_draws_below_the_panels_set_over_it(self):
        """FUN4-56 (the press of December 8, at 1600 x 900 with text at 130 %):
        the corps' orders, the danger marks and the turn's marks (the order
        layer, z 60) drew across the desk card's lines — "pursues Mack",
        "Rhineland" and the dashed roads over its text; only the names dodged.
        The panels stand at z 0 in the map's canvas; the map is shifted below
        them as one, its own order kept, its tooltips lifted back over them."""
        main = _src("scripts/main.gd")
        assert "const MAP_UNDER_THE_PANELS_Z := -100" in main
        assert "map_area.z_index = MAP_UNDER_THE_PANELS_Z" in _func(main, "_ready")
        # no panel of main's lifts itself: the shift is the one rule
        assert re.findall(r"^\s*[\w.]+\.z_index\s*=.*$", main, re.M) == [
            "\t\tmap_area.z_index = MAP_UNDER_THE_PANELS_Z"]
        base = (CLIENT / "scenes" / "map_renderer_base.gd").read_text(encoding="utf-8")
        own = {name: int(z) for name, z in re.findall(r"^\t+(\w+)\.z_index = (-?\d+)$", base, re.M)}
        assert own["order_layer"] == 60 and own["map_label_layer"] == 50
        assert max(own.values()) - 100 < 0, "every layer of the map under the panels once shifted"
        assert "const MAP_TOOLTIP_Z := 200" in base and "tooltip_layer.z_index = MAP_TOOLTIP_Z" in base
        assert 200 - 100 > 0 and 200 > max(own.values()), "the tooltips over the panels and the map"
        for folder in ("scenes", "scripts"):
            for f in gd_files(CLIENT / folder):
                assert "z_as_relative = false" not in read_gd(f, encoding="utf-8"), f.name

    def test_a_toast_steps_around_the_desk_card(self):
        """FUN4-57 (the press of December 8, at 1600 x 900): the card stands
        under the top-centre in a window narrower than the player's, and a
        toast ("Goal met: Beat Mack") lay over its NEXT GOAL line. The column
        steps right of the card where the right has its room, else below it;
        FUN4-50's rule (below the strip) still holds after it."""
        toast = _src("scripts/toast_layer.gd")
        assert "static func keep_beside(rect: Rect2) -> void:" in toast
        recentre = _func(toast, "_recentre")
        beside, strip = recentre.index("_beside.has_area()"), recentre.index("_clear_of.has_area()")
        assert beside < strip, "the card first, then the strip"
        assert "at.x = _beside.end.x + (room - _column.size.x) * 0.5" in recentre
        assert "at.y = _beside.end.y + 6.0" in recentre
        fit = _func(_src("scripts/main.gd"), "_fun4_fit_strip")
        assert "ToastLayer.keep_beside(_desk_card.get_global_rect() if card_up else Rect2())" in fit
        build = _func(_src("scripts/main.gd"), "_fun4_build_strip")
        assert "_desk_card.item_rect_changed.connect(_fun4_queue_fit_strip)" in build
        assert "_desk_card.visibility_changed.connect(_fun4_queue_fit_strip)" in build

    def test_the_strip_steps_around_the_notice_rail(self):
        """FUN4-58 (the press of December 8, at 1600 x 900): the compact view
        has no right column, and the notice rail's "IMPERIAL BOX" lay over the
        strip's second chip ("History judges in 43 turns"). The strip stops
        short of the rail (and of the war list where it stands that high)
        where the room left is a strip's, else steps below it — after the
        card's rule, before its width is set; both move it again."""
        main = _src("scripts/main.gd")
        fit = _func(main, "_fun4_fit_strip")
        card, rail, width = (fit.index("card.end.y + Utils.HUD_MARGIN"), fit.index("for other in [rail, _war_hud_rect()]:"),
                             fit.index("want.x = maxf(_coming_strip.widest_chip()"))
        assert card < rail < width, "the card's rule, then the rail's, then the width"
        assert "rail = notification_bar.rail_rect()" in fit
        assert "if box.position.x - Utils.HUD_MARGIN - at.x >= minf(want.x, STRIP_BESIDE_MIN):" in fit
        assert "right = box.position.x - Utils.HUD_MARGIN" in fit
        assert "at.y = box.end.y + Utils.HUD_MARGIN" in fit
        assert "_fun4_queue_fit_strip()" in _func(main, "_ui6_on_rail_moved")
        build = _func(main, "_fun4_build_strip")
        assert "war_status_panel.panel_container.item_rect_changed.connect(_fun4_queue_fit_strip)" in build
        assert "war_status_panel.visibility_changed.connect(_fun4_queue_fit_strip)" in build

    def test_no_chip_is_handed_words_where_its_icon_goes(self):
        """FUN4-55's sweep: every `bb_button_chip` / `bb_chip_disabled` call in
        the client hands its icon slot a path, a glyph or nothing."""
        pathy = re.compile(r'res://|ICON|glyph|GLYPH|\.svg|\.png|path|icon', re.I)
        calls, loose = 0, []
        for f in sorted(list(gd_files(CLIENT / "scripts")) + list(gd_files(CLIENT / "scenes"))):
            src = read_gd(f, encoding="utf-8")
            for name, idx in (("bb_button_chip", 4), ("bb_chip_disabled", 1)):
                for m in re.finditer(r"\b" + name + r"\(", src):
                    if src[max(0, m.start() - 12):m.start()].endswith("static func "):
                        continue
                    calls += 1
                    args = _call_args(src, m.end())
                    if len(args) > idx and args[idx] not in ('""', "''") and not pathy.search(args[idx]):
                        loose.append(f"{f.name}:{src.count(chr(10), 0, m.start()) + 1}: {args[idx][:80]}")
        assert calls >= 40, calls          # sensitive: the census finds them
        assert loose == [], loose


class TestNoBareMarkInFrontOfALine:
    """FUN4-65 — the user at play (December 8, 2026), asked "Does the turn read fast?": "YEP SOME
    ITEMS HAVE ! INFRONT OF THEM THOUGH". The blind readers had said it of the End Turn list first
    ("the ! in front of a matter is not explained"), and a key under the rows did not do it. Golden
    rule 11 (plain words): what a mark said, a word says — "Urgent:" on a matter that bites when
    the turn ends (the card's rows, its one line and its hover, the End Turn list), "Warning:" on the
    staff's warnings on the battle card, "blockaded" after the count on the narrow bar's anchor; the Dispatch table's
    one-character marks are gone (its glyph and its State words say it), and the log's list of the
    marshals gives the free strike its glyph where it wore a bare "»"; the map's danger sign, the one "!"
    on his screen as he answered, keeps its drawn triangle and its plate says "Rhineland in danger" where it
    said the name alone. The sibling sweep, pinned: no script puts a bare "!" (or "»") in front of a line."""

    BARE = (
        re.compile(r'"!\s*"\s*\+'),               # "! " + text
        re.compile(r':=\s*"!"'),                   # a mark constant
        re.compile(r'\+=\s*"!"'),                  # a mark added to a face
        re.compile(r'\[\s*"!"\s*,'),               # a mark in a list of marks
        re.compile(r':\s*"!"\s*,'),                # a mark in a table of letters
        re.compile(r'(?<![!=<>])=\s*"[!»]"'),      # a lone mark set, to stand before a name
    )

    def test_no_script_puts_a_bare_mark_in_front_of_a_line(self):
        scripts = sorted(gd_files(CLIENT / "scripts")) + sorted(gd_files(CLIENT / "scenes"))
        assert len(scripts) > 80, len(scripts)       # sensitive: the sweep reads the whole client
        found = []
        for path in scripts:
            for n, line in enumerate(read_gd(path, encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if any(p.search(line) for p in self.BARE):
                    found.append(f"{path.name}:{n}: {line.strip()}")
        assert found == [], found

    def test_the_words_that_stand_in_its_place(self):
        desk = (CLIENT / "scripts" / "desk_lines.gd").read_text(encoding="utf-8")
        assert 'const MARK_BITES := "Urgent:"' in desk
        assert 'return (MARK_BITES + " ") if row is Dictionary and int((row as Dictionary).get("tier", 0)) == BITES else ""' in desk
        assert 'b.text = "%d. %s%s" % [index + 1, urgent_word(row), str(row.get("text", ""))]' in desk
        assert 'urgent_word(first) + str(first.get("text", ""))' in desk     # the card's one line
        listing = (CLIENT / "scripts" / "turn_end_list.gd").read_text(encoding="utf-8")
        assert '[DeskLinesScript.urgent_word(row), str(row.get("text", ""))' in listing
        assert 'Still to decide before the turn ends — %s. Press one to go to it.' in listing
        hand = (CLIENT / "scripts" / "battle_hand.gd").read_text(encoding="utf-8")
        assert 'const WARNING_WORD := "Warning:"' in hand
        assert '_label(_rows, WARNING_WORD + " " + str(line), &"Caption", Utils.UI_WARNING)' in hand
        bar = (CLIENT / "scripts" / "top_bar.gd").read_text(encoding="utf-8")
        assert 'text += " \\u00b7 blockaded"' in bar     # after the count: "\u2693 45 \u00b7 blockaded"
        assert 'text = "\\u2693 blockaded"' not in bar  # the count of sail stays on the narrow bar
        dispatch = (CLIENT / "scripts" / "dispatch_view.gd").read_text(encoding="utf-8")
        assert 'Utils.bb_glyph(row_glyph, 16, row_hex) + " " + m_name' in dispatch
        assert "var icon" not in dispatch
        layer = (CLIENT / "scenes" / "map_order_layer.gd").read_text(encoding="utf-8")
        assert 'const DANGER_WORDS := " in danger"' in layer
        assert layer.count("var label: String = _danger_plate(i)") == 2   # drawn, and dodged by the names

    def test_the_walks_read_the_cards_own_word(self):
        """The window walks find the card's warnings by the word the card writes (one source)."""
        import sys
        tools = str(REPO / "tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import funb2_hand_walk as walk
        hand = (CLIENT / "scripts" / "battle_hand.gd").read_text(encoding="utf-8")
        word = re.search(r'const WARNING_WORD := "([^"]+)"', hand).group(1)
        assert walk.WARNED == word + " "
        reading = (REPO / "tools" / "_fun3_reading.py").read_text(encoding="utf-8")
        assert 'mark = "Urgent: " if' in reading and "can cost you when the turn ends" not in reading
