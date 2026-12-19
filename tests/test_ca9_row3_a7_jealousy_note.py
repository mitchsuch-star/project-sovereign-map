"""CA9 row 3 / A7 — `jealousy_note` reaches every battle.

Audit record: `docs/audits/GRIEVANCE_REVISIT_INVESTIGATION_2026_08_09.md`
(authoritative), item A7.

The note was composed in `_execute_attack` ONLY, from a heuristic
(`jealousy_surge_turns > 0 and not jealous_of`) rather than from what the
resolver actually decided. Three consequences, all fixed here:

* a grievance settled on DEFENCE was composed but then **dropped by the
  client** — `enemy_phase_dialog._format_berthier_report` has a field
  whitelist and `jealousy_note` was not in it;
* the **glorious charge** and the **reckless auto-charge** resolve
  grievances, ship a `battle_report`, and never carried a note at all
  (the row-3 memo asserted the reckless site "has no `battle_report` in
  scope" — it does: `combat_result["battle_report"]`, the very dict the
  event ships);
* the heuristic **lied**. A surge granted by last turn's ladder shift
  survives into this turn (`process_turn` decrements at step 0 and grants
  at step 1), so an unrelated battle claimed *"his grievance is settled"*
  about a battle that settled nothing; a marshal's second battle in a turn
  repeated the claim; and a PARTICIPANT's resolution — which the resolver
  has always granted — was invisible, because the loop only ever inspected
  the two primaries.

N36 closes here too: the battle surface OWNS a battle-time resolution, and
the duplicate next-morning bullet is withheld for exactly the men the note
named. Non-battle resolutions (timer, petition, ladder shift) keep their
bullet untouched, so A2's cause-naming and A13's `by_action` discriminator
both survive intact.
"""

import ast
import io
import tokenize
from pathlib import Path

import pytest

from backend.campaign_log import CAMPAIGN_LOG_TYPES
from backend.commands.executor import CommandExecutor
from backend.game_logic import jealousy as J

from tests._attack_stages import is_attack_function
from tests.conftest import MarshalFactory, WorldFactory
from tests._main_gd import read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

REPO = Path(__file__).resolve().parents[1]
GD = REPO / "godot-client" / "project-sovereign" / "scripts"


# ════════════════════════════════════════════════════════════════════════
# Fixtures
# ════════════════════════════════════════════════════════════════════════

def _strip_comments(src: str) -> str:
    """Source with `#` comments removed (string literals kept)."""
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type != tokenize.COMMENT:
            out.append(tok.string)
    return "\n".join(out)


def _war(world, a="France", b="Austria"):
    key = "|".join(sorted([a, b]))
    world.diplomatic_states[key] = "WAR"
    world.war_start_turns[key] = world.current_turn


@pytest.fixture()
def trio():
    """A literal Soult envious of Ney, plus an Austrian to fight.

    `literal` is deliberate: its resolution predicate is "meaningful
    contact with the enemy", which fires on ANY battle participation
    regardless of who wins — so the seam is exercised deterministically
    and these tests do not depend on a combat roll.
    """
    soult = MarshalFactory.infantry(name="Soult", location="Belgium",
                                    strength=30000, personality="literal")
    ney = MarshalFactory.infantry(name="Ney", location="Paris",
                                  strength=30000, personality="aggressive")
    mack = MarshalFactory.enemy(name="Mack", location="Belgium",
                                nation="Austria", strength=24000,
                                personality="cautious")
    world = WorldFactory.with_marshals([soult, ney, mack])
    _war(world)
    world.calculate_visibility()
    return world, CommandExecutor()


# ════════════════════════════════════════════════════════════════════════
# The composer — driven by the resolver, not by a heuristic
# ════════════════════════════════════════════════════════════════════════

class TestComposerIsDrivenByTheResolver:
    def test_a_settled_grievance_is_named(self, trio):
        world, _ = trio
        soult = world.marshals["Soult"]
        record = {"marshal": "Soult", "target": "Ney", "nation": "France",
                  "personality": "literal", "by_action": True,
                  "reason": "meaningful contact with the enemy",
                  "is_player": True}
        note, reported = J.compose_battle_jealousy_note(
            world, (soult, world.marshals["Mack"]), [record])
        assert "Soult" in note and "grievance is settled" in note, note
        assert reported == ["Soult"]

    def test_a_still_aggrieved_primary_keeps_its_pre_a7_copy(self, trio):
        """The three personality strings are byte-identical to the ones
        the pre-A7 heuristic produced — this arm was never the defect."""
        world, _ = trio
        ney = world.marshals["Ney"]
        ney.jealous_of = "Soult"
        note, reported = J.compose_battle_jealousy_note(
            world, (ney, world.marshals["Mack"]), [])
        assert note == ("Ney fought with particular ferocity — though one "
                        "wonders if it was for France or for himself.")
        # An aggrieved man is NOT a resolution, so nothing is suppressed.
        assert reported == []

    def test_a_participant_resolution_is_named(self, trio):
        """Impossible before A7: the loop only ever saw the two primaries,
        so a cautious ally who settled 'shoulder to shoulder' — which the
        resolver has always granted — was reported nowhere."""
        world, _ = trio
        soult, mack = world.marshals["Soult"], world.marshals["Mack"]
        record = {"marshal": "Lannes", "target": "Ney", "nation": "France",
                  "personality": "cautious", "by_action": True,
                  "reason": "a victory won shoulder to shoulder",
                  "is_player": True}
        note, reported = J.compose_battle_jealousy_note(
            world, (soult, mack), [record])
        assert "Lannes" in note, note
        assert reported == ["Lannes"]

    def test_an_enemy_resolution_is_never_narrated(self, trio):
        world, _ = trio
        record = {"marshal": "Mack", "target": "ArchdukeCharles",
                  "nation": "Austria", "personality": "cautious",
                  "by_action": True, "reason": "x", "is_player": False}
        note, reported = J.compose_battle_jealousy_note(
            world, (world.marshals["Soult"], world.marshals["Mack"]),
            [record])
        assert note == ""
        assert reported == []

    # ── the three lies the heuristic told ──────────────────────────────

    def test_a_stale_surge_no_longer_claims_a_settlement(self, trio):
        """NEGATIVE CONTROL for the ladder-shift leak.

        `process_turn` decrements the surge at step 0 and GRANTS one at
        step 1 (ladder-shift resolution), so a surge granted on turn N
        survives all of turn N+1. Under the old heuristic every battle
        that marshal fought on N+1 printed "fought like a man with
        something to prove — and proved it", about a battle that settled
        nothing. The state that fooled it is set up exactly here.
        """
        world, _ = trio
        soult = world.marshals["Soult"]
        soult.jealousy_surge_turns = 1     # the heuristic's first clause
        soult.jealous_of = None            # ...and its second
        note, reported = J.compose_battle_jealousy_note(
            world, (soult, world.marshals["Mack"]), [])   # no resolution
        assert note == "", note
        assert reported == []

    def test_a_second_battle_in_one_turn_does_not_repeat_the_claim(self, trio):
        """Same root cause: the surge is still set after the first battle
        of the turn, so battle two replayed the settlement line."""
        world, _ = trio
        soult = world.marshals["Soult"]
        soult.jealousy_surge_turns = 1
        soult.jealous_of = None
        first, _ = J.compose_battle_jealousy_note(
            world, (soult, world.marshals["Mack"]),
            [{"marshal": "Soult", "target": "Ney", "nation": "France",
              "personality": "literal", "by_action": True, "reason": "r",
              "is_player": True}])
        second, _ = J.compose_battle_jealousy_note(
            world, (soult, world.marshals["Mack"]), [])
        assert "grievance is settled" in first
        assert second == "", second


# ════════════════════════════════════════════════════════════════════════
# The resolver returns its work, and defers the bullet on request
# ════════════════════════════════════════════════════════════════════════

class TestResolverContract:
    def _resolve(self, world, **kw):
        soult, mack = world.marshals["Soult"], world.marshals["Mack"]
        soult.jealous_of = "Ney"
        return J.check_battle_resolution(
            world, soult, mack, True, False, 30000, 24000, **kw)

    def test_it_returns_the_records(self, trio):
        world, _ = trio
        records = self._resolve(world)
        assert [r["marshal"] for r in records] == ["Soult"]
        assert records[0]["by_action"] is True
        assert records[0]["is_player"] is True
        assert records[0]["personality"] == "literal"

    def test_the_default_still_emits_the_bullet(self, trio):
        """Safe-by-default: a caller that does not opt in keeps today's
        behaviour (a duplicated line) rather than silently losing the
        beat. That is why `defer_dispatch` defaults to False."""
        world, _ = trio
        before = len(J._pending_events(world))
        self._resolve(world)
        new = J._pending_events(world)[before:]
        assert any(e["type"] == "jealousy_resolved" for e in new)

    def test_defer_dispatch_withholds_the_bullet(self, trio):
        world, _ = trio
        before = len(J._pending_events(world))
        self._resolve(world, defer_dispatch=True)
        new = J._pending_events(world)[before:]
        assert not any(e["type"] == "jealousy_resolved" for e in new)

    def test_deferring_never_suppresses_the_campaign_log_record(self, trio):
        """The record is a record. Only the NARRATION moves surfaces."""
        world, _ = trio
        before = len(world.event_log)
        self._resolve(world, defer_dispatch=True)
        logged = world.event_log[before:]
        assert any(e["type"] == "jealousy_resolved" for e in logged)

    def test_clear_jealousy_returns_a_record(self, trio):
        world, _ = trio
        soult = world.marshals["Soult"]
        soult.jealous_of = "Ney"
        rec = J.clear_jealousy(world, soult, resolved_by_action=False,
                               events=[], reason="time")
        assert rec["marshal"] == "Soult" and rec["target"] == "Ney"
        assert rec["by_action"] is False


class TestUnreportedResolutionsStillGetTheirBullet:
    def test_a_named_man_is_suppressed(self, trio):
        world, _ = trio
        rec = {"marshal": "Soult", "target": "Ney", "nation": "France",
               "personality": "literal", "by_action": True, "reason": "r",
               "is_player": True}
        before = len(J._pending_events(world))
        J.emit_unreported_resolutions(world, [rec], ["Soult"])
        assert J._pending_events(world)[before:] == []

    def test_an_unnamed_man_is_not(self, trio):
        world, _ = trio
        rec = {"marshal": "Soult", "target": "Ney", "nation": "France",
               "personality": "literal", "by_action": True, "reason": "r",
               "is_player": True}
        before = len(J._pending_events(world))
        J.emit_unreported_resolutions(world, [rec], [])
        new = J._pending_events(world)[before:]
        assert len(new) == 1
        assert new[0]["by_action"] is True
        assert "Soult" in new[0]["message"]

    def test_the_bullet_is_single_sourced(self, trio):
        """`_action_resolution_event` is built in two places now (clear
        time and deferred re-emission). Two copies of this sentence is
        how the surfaces drift apart, so they must be one function.

        The equality alone is INERT — it compares two calls to the same
        helper, so mutating the helper moves both sides together and the
        assertion still holds (a mutation sweep caught exactly that). It
        is binding only alongside the content pin below and the structural
        pin that `clear_jealousy` routes through the helper at all.
        """
        world, _ = trio
        soult = world.marshals["Soult"]
        soult.jealous_of = "Ney"
        events = []
        J.clear_jealousy(world, soult, resolved_by_action=True,
                         events=events, reason="meaningful contact")
        at_clear = events[0]["message"]
        deferred = J._action_resolution_event(
            {"marshal": "Soult", "nation": "France", "personality": "literal",
             "reason": "meaningful contact"})["message"]
        assert at_clear == deferred
        # …and the sentence is the one A2 landed, on BOTH surfaces.
        assert "Soult's grievance is satisfied — meaningful contact" \
            in at_clear, at_clear
        assert "+10% attack this turn" not in at_clear   # literal, not aggressive
        assert "His patrols keep their edge" in at_clear

    def test_clear_jealousy_routes_through_the_shared_builder(self):
        """The structural half: the action branch must CALL the helper,
        not re-author the sentence beside it."""
        src = (REPO / "backend/game_logic/jealousy.py").read_text(
            encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef)
                  and n.name == "clear_jealousy")
        calls = {getattr(c.func, "id", None) or getattr(c.func, "attr", None)
                 for c in ast.walk(fn) if isinstance(c, ast.Call)}
        assert "_action_resolution_event" in calls
        # And the sentence itself exists in exactly one place. Comments are
        # stripped first — the surrounding prose legitimately QUOTES the
        # line when explaining why the cooling branch says something else,
        # and a naive `src.count` reads that as a second copy.
        code = _strip_comments(src)
        assert code.count("grievance is satisfied") == 1


# ════════════════════════════════════════════════════════════════════════
# The three battle paths
# ════════════════════════════════════════════════════════════════════════

class TestTheNoteReachesTheBattle:
    def test_the_players_own_attack(self, trio):
        world, executor = trio
        world.marshals["Soult"].jealous_of = "Ney"
        result = executor.execute(
            {"success": True,
             "command": {"marshal": "Soult", "action": "attack",
                         "target": "Mack"}},
            {"world": world})
        report = result.get("battle_report") or {}
        assert "jealousy_note" in report, sorted(report)
        assert "Soult" in report["jealousy_note"]

    def test_a_grievance_settled_on_DEFENCE(self, trio):
        """The enemy phase runs through the SAME `_execute_attack` (GR5),
        with the player marshal as defender. The note was already composed
        for this case — the client threw it away."""
        world, executor = trio
        world.marshals["Soult"].jealous_of = "Ney"
        result = executor.execute(
            {"success": True,
             "command": {"marshal": "Mack", "action": "attack",
                         "target": "Soult"}},
            {"world": world})
        report = result.get("battle_report") or {}
        assert "jealousy_note" in report, sorted(report)
        assert "Soult" in report["jealousy_note"]

    def test_the_battle_surface_owns_it_and_the_bullet_is_withheld(self, trio):
        """N36: one surface, not three. A battle-resolved grievance emits
        no next-morning bullet AND no end-turn terminal echo, because both
        read the same `_pending_jealousy_turn_events` stash."""
        world, executor = trio
        world.marshals["Soult"].jealous_of = "Ney"
        before = len(J._pending_events(world))
        executor.execute(
            {"success": True,
             "command": {"marshal": "Soult", "action": "attack",
                         "target": "Mack"}},
            {"world": world})
        new = J._pending_events(world)[before:]
        assert not [e for e in new
                    if e.get("type") == "jealousy_resolved"
                    and e.get("marshal") == "Soult"], new

    def test_a_NON_battle_resolution_keeps_its_bullet(self, trio):
        """The other half of N36 — and the guard on A2/A13. A timer
        expiry, a petition answer and a ladder shift have no battle
        surface, so their bullet must be untouched."""
        world, _ = trio
        soult = world.marshals["Soult"]
        soult.jealous_of = "Ney"
        events = []
        J.clear_jealousy(world, soult, resolved_by_action=False,
                         events=events, reason="time")
        assert [e for e in events if e["type"] == "jealousy_resolved"]


# ════════════════════════════════════════════════════════════════════════
# Structural: every resolution seam carries an arm
# ════════════════════════════════════════════════════════════════════════

class TestEveryCallSiteCarriesAnArm:
    """A call-site census rather than three hand-written pins.

    The whole A7 defect was that ONE of three seams composed the note.
    A fourth seam added later must not be able to reintroduce it silently,
    so the pin is over the call sites themselves.
    """

    SITES = [
        ("backend/commands/combat_executor.py", "_execute_attack"),
        ("backend/commands/combat_executor.py", "_post_combat_pipeline"),
        ("backend/models/world_state.py",
         "_process_reckless_cavalry_turn_start"),
    ]

    def _calls(self, path):
        """Every `check_battle_resolution(...)` call, with its enclosing
        function and whether it passes `defer_dispatch`."""
        tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        found = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = getattr(fn, "attr", None) or getattr(fn, "id", None)
            if name != "check_battle_resolution":
                continue
            owner, cur = None, node
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, ast.FunctionDef):
                    owner = cur.name
                    break
            defers = any(k.arg == "defer_dispatch" for k in node.keywords)
            found.append((owner, defers))
        return found

    def test_the_census_is_exactly_the_three_known_seams(self):
        actual = set()
        for path in {p for p, _ in self.SITES}:
            for owner, _ in self._calls(path):
                # CODE-2a: the attack is a driver plus stages — a call in any
                # of them is the `_execute_attack` seam.
                if path == "backend/commands/combat_executor.py" and is_attack_function(owner):
                    owner = "_execute_attack"
                actual.add((path, owner))
        assert actual == set(self.SITES), (
            "a new battle seam calls check_battle_resolution — give it a "
            f"jealousy_note arm or add it here: {actual ^ set(self.SITES)}")

    def test_every_seam_defers_its_bullet(self):
        for path in {p for p, _ in self.SITES}:
            for owner, defers in self._calls(path):
                assert defers, f"{path}::{owner} does not pass defer_dispatch"

    def test_every_seam_composes_a_note(self):
        for path in {p for p, _ in self.SITES}:
            src = (REPO / path).read_text(encoding="utf-8")
            assert src.count("compose_battle_jealousy_note") == \
                len(self._calls(path)), path
            assert src.count("emit_unreported_resolutions") == \
                len(self._calls(path)), path


class TestGodotSurfaces:
    def test_the_enemy_phase_dialog_reads_the_note(self):
        """The payload always carried it here; the whitelist did not read
        it — so a grievance settled while the player was being ATTACKED,
        which is most of them, was reported nowhere."""
        src = (GD / "enemy_phase_dialog.gd").read_text(encoding="utf-8")
        assert '"jealousy_note"' in src

    def test_the_player_attack_surface_still_reads_it(self):
        src = read_gd(GD / "main.gd", encoding="utf-8")
        assert '"jealousy_note"' in src


def test_no_new_campaign_log_type():
    """A7 adds no event type — it moves an existing one between
    surfaces. Pinned in six files; this is the local statement of it."""
    assert len(CAMPAIGN_LOG_TYPES) == 197  # 195->197 flipped consciously: row FUN, FUN-2 (Nov 26, 2026) adds `province_rose` - a conquest of ours left with no troops rose and went back to its old court (or an erased court rose again there) - and `coalition_member_joined` - a court that joined the league against us when its fear of France passed the line (fear.py); no inert type retired in exchange  # 194->195 flipped consciously: row IC, Session 4b (Nov 23, 2026) adds `own_night` - a marshal on his own: set, his move as each turn opens, asks, done, stood down (logged since Session 3 under a constant the census could not read: a silent drop); no inert type retired in exchange  # 193->194 flipped consciously: row IC, Session 2b (Nov 20, 2026) adds `marshal_trial` - a marshal's task to prove himself: given, pressed on (a roll), ended, or an old save's three turns settled on loading (trial.py); no inert type retired in exchange  # 191->193 flipped consciously: row IC, directives (Nov 19, 2026) adds `army_roster` - a named army formed, changed or dissolved (armies.py) - and `war_goal` - the goal the Emperor names for a war, or drops (war_goals.py); no inert type retired in exchange  # 188->191 flipped consciously: row MC (Nov 17, 2026) adds `marshal_bond` - a move of one marshal's view of another, written in the book of incidents with its cause (precedence.note), `title_in_the_gift` - a title of victory in the Emperor's gift after a decisive victory, and `title_conferred` - a title conferred and the seniors it passed over; no inert type retired in exchange  # 186->188 flipped consciously: row BA, BA-4 (Nov 16, 2026) adds `battle_day_closed` — a day of battle closed, its clashes and its toll in one line (the closing table told it; the night's close had no surface at all) — and `foreign_battle` — news of a battle between crowns the player is no party to, the crowns and who held the field, written since a battle lights its field only for those who fought (BA2-X20); no inert type retired in exchange  # 185->186 flipped consciously: DY-7 (Nov 10, 2026) adds `recognition` — a crown recognized or refused by a legitimist court, by the peace that beat it or at the Congress (DYNAMISM_SPEC.md §6, session F; `crowns._beat`); no inert type retired in exchange  # 184->185 flipped consciously: DY-5 (Nov 10, 2026) adds `levee` — a nation's liberation levée rises or stands down, its National Guard armed (DYNAMISM_SPEC.md §5; `awakening._the_levee_beats`); no inert type retired in exchange  # 183->184 flipped consciously: DY-4 (Nov 10, 2026) adds `awakening` — a people of Europe crosses a phase of the Awakening (stirring, risen, quiet again; DYNAMISM_SPEC.md §5; DY-0's column reads the prefix); no inert type retired in exchange  # 182->183 flipped consciously: DY-2 (Nov 10, 2026) adds `question_turns` — a Question of Europe turns, a claimant's capture made it the table's plurality holder (DYNAMISM_SPEC.md §4; DY-0's column reads it); no inert type retired in exchange  # 181->182 flipped consciously: T4-3 (Nov 10, 2026) adds `rank_promotion` — a minor that holds its design's grounds takes its crown (DYNAMISM_SPEC.md §3c G6; DY-0's column reads it); no inert type retired in exchange  # 180->181 flipped consciously: AU-2b (Nov 4, 2026) adds `te_deum` — a Te Deum sung for a war won had no persistent surface for Le Moniteur; no inert type retired in exchange  # 179->180 flipped consciously: S14c part 1 (Oct 22, 2026) adds `moment` — a letter of the record arrived, answered or passed out of its season (moments.py); no inert type retired in exchange  # 178->179 flipped consciously: VP-1 (S14b part 2, Oct 22, 2026) adds `imperial_design` — a road proclaimed, a design of the Empire fulfilled and THE SUN OF AUSTERLITZ had no persistent surface; no inert type retired in exchange  # 176->178 flipped consciously: PC-R7 (ii) part 2 (S14 part 2, Oct 20, 2026) adds `war_articles_declared` and `war_articles_settled` — a war's declared articles and their settling at the peace had no persistent surface; no inert diplomacy type retired in exchange  # 175->176 flipped consciously: PC-R2 (S13e part 2, Oct 16, 2026) adds `surety_returned` — a surety province held until a dictated stream is paid and returned at its end had no persistent surface; no inert diplomacy type retired in exchange  # 173->175 flipped consciously: DD-1 S8 Step 3 (Oct 12, 2026) adds `allegiance_bid` (a bid laid before a court in play, SFR-D40) and `province_returned` (a home province asked back from an ally, with its outcome, SFR-D42) — neither act had a persistent surface; no inert diplomacy type retired in exchange  # 157->158 flipped consciously: PC15-1 adds `marshal_destroyed`  # 158->160 flipped consciously: WIN-D3 adds `evacuation_granted` + `evacuation_lapsing` (internment itself reuses PC15-1's `marshal_destroyed` with cause="interned").  # 160->161 flipped consciously: FA-R5 adds `garrison_assault` (two of the resolver's three exits left NO trace on any persistent surface; no inert type was available to retire in exchange — the only six producerless types are all `diplomacy`, while all seventeen `combat` types have producers).  # 161->162 flipped consciously: FA-N52 (slice 17) adds `glory_crown_lost` — the laurels passing had a dispatch beat and no log row, so Le Moniteur's collector key for it was dead  # 162->163 flipped consciously: IQ-1 SW-1 adds `substitutes_purchased` — the substitute market is the first purchase in the game limited by gold alone, and an AI nation buying 30,000 men had no persistent surface to appear on  # 163->164 flipped consciously: IQ-4: diplomatic_mission_ended -- the log never recorded how a mission ended  # 164->165 flipped consciously: IQ-7 (Sept 16, 2026) adds `client_petition_answered` — a loyal satellite's petition (THE PROVINCE / THE RELIEF) is the web's first non-rebellion decision, and its answer — granted, refused, or left to lapse — had no persistent surface (no inert diplomacy type was retired in exchange: the six producerless ones are the FA-R5 census's, not this slice's)  # 165->166 flipped consciously: GE-1 adds `campaign_ending` (the Fall, the Verdict, a Humbled Peace each leave one chronicle line)  # 166->167 flipped consciously: GE-3 adds the congress chronicle type (summons, recognitions, the War of the Congress, the dissolution)  # 167->168 flipped consciously: VP-M1 (GE-D1, Sept 25, 2026) adds `marshal_wounded` — a general carried from the field, the corps standing; a killed general rides `marshal_destroyed` with cause killed_in_action  # 168->171 flipped consciously: RF-1 adds `law_enacted` / `law_repealed` / `law_lapsed` — a court's laws had no persistent record  # 171->172 flipped consciously: VD-C (Step 5, Oct 3, 2026) adds `vassal_contingent` — the men a loyal client gives its lord (raised / marching home / home crowned or decimated / lost / walked out) had no persistent surface  # 172->173 flipped consciously: TILSIT (SF-NAV-1-D1, Score Finish Step 7, Oct 4, 2026) adds `continental_system_membership` — a court joining or leaving France's Continental System (by the Tilsit clause, a forced alliance, a satellite's auto-join, or the exit at war) had no persistent surface
