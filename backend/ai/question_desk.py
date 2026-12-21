"""FA slice 7 (Sept 2026) — THE QUESTION DESK, FA-D25's cheap join.

Two halves, one file, so the vocabulary they share is written once:

  classify_question(text, marshals, enemies, regions) -> Optional[dict]
      parser-side and PURE — reads only the rosters the parser already has
      and never touches the world (Golden Rule 6: parsing only).

  answer_question(world, question) -> Optional[str]
      executor-side and FOG-HONEST — own marshals omniscient, enemies
      through the intel store exactly as Berthier's report reads them, a
      province's holder public (the map already paints it).

Only FACT questions the intelligence report already answers are taken by the
FIRST half: where a man stands, who holds a province, who is in it, what a
marshal is doing, how many men he has.

Measured before this desk existed (Agent F, Sept 4, 2026): every one of
`where is Mack?` / `who holds Swabia?` / `what is Davout doing?` / `how many
men does Ney have?` printed the 9,630-character COMMAND REFERENCE.

⚠ THE PARAGRAPH THAT USED TO STAND HERE IS NOW FALSE, AND IS CORRECTED
RATHER THAN DELETED. It read: *"Feasibility and advice ('can I attack
Mack?', 'should Ney…', 'how far…') stay on the COMMAND REFERENCE — that is
CR-8's advisory desk to replace, on its own gate — and the four corpus rows
pinning `can I attack Mack?` -> help are untouched by construction."*

**CX-2 (September 19, 2026) took feasibility**, on ruling R7's own re-open
condition — *"A question-answering Berthier is CR-6's to build; when it
exists, it replaces the `help` route, not the guard."* `can I attack Mack?`
and `should Ney attack Mack` are answered with the REAL muster preview, the
same `_format_muster_lines` string the attack itself prints, and the guard is
untouched: no battle, no action point. The corpus rows are flipped
consciously with their reason on the row, and their legacy twins still pin
the help route where the desk cannot classify the foe.

What is still NOT taken, and stays CR-8's: open-ended ADVICE ("what should I
do about Prussia", "is this wise"), and questions about the game's GRAMMAR
("how do I attack?"), for which the command reference genuinely is the
answer — `llm_client._SYNTAX_QUESTION_RE` keeps those on it.

The CX-2 half below (`classify_board_question` / `answer_board_question`)
answers the BOARD: the treasury, the war score, a court's design, whether a
corps can reach a province, what an attack would look like, what may be built
and what it costs, and what can be ordered at all.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

from backend.ai.clause_guards import HONORIFIC
from backend.display_names import marshal_title  # SF5-X3: the ONE style for a marshal in prose
from backend.errors import report

# ═══════════════════════════════════════════════════════════════════════════
# CRT-7 — "THE DESK ANSWERS WHAT THE ORDER WOULD DO" (Score Mandate Chunk 3,
# SR-3a part (ii), September 26, 2026). The through-line the CR-6 triage
# named: every desk answer asks the SEAM that would refuse or charge the
# order. Each rule below closes its row, measured at the real
# `POST /command` on the shipped 1805 boot before a line was written.
# ═══════════════════════════════════════════════════════════════════════════
# AAR-17: the first questions a player asks — "who am I fighting and why",
# "is Vienna safe?", "what does Kutuzov have with him?", "how long until the
# armistice with Austria expires?", "who are my allies", "how is the war
# effort", "what happened last turn" — every one of them drew "I cannot
# answer that from the dispatches" while the dispatch beside it listed three
# wars. Seven kinds: `wars`, `allies`, `safe`, `truce_clock`, `war_effort`,
# `news`, and the fact desk's `how_many` learning "what does X have".
# DESK-1 (a FOG LEAK, P2): `why not attack Kutuzov` answered "No corps of
# ours stands within reach of Kutuzov at Podolia" while `where is Kutuzov`
# answered "no word of Kutuzov's whereabouts" — the what-if named the cell
# of a corps the player had never seen, and tracked it live.
# DESK-4: the what-if mustered against Deroy (Bavaria, our ALLY) and against
# Mack under a TRUCE, where the order itself is refused — it asks the order's
# own refusals first (`friendly_fire_refusal`, the executor's armistice
# block) and says when the order would first put a declaration to the player.
# RS-12 (Score Finish Step 7 slice 5b): the what-if also asks the marshal's
# STATE first — the executor's gates before the range (`state_probe`), so a
# fortified / drill-locked / wounded / recovering / broken corps, or a spent
# turn, is answered with the refusal instead of a favorable muster. Lever
# down: the muster is weighed regardless.
THE_WHAT_IF_READS_THE_ORDERS_STATE = True
# DESK-2 (P2): `how much is a battalion` quoted "654 gold for 10,000 infantry
# at Rhineland" while the order raises 3,000 for 647 under Davout, and `how
# much is a gun` quoted 654 where the order refuses (no commander of guns).
# The price is `economy_executor.recruit_quote`, CN-1's single source — the
# bare order's ground (the capital) first, then the cheapest levy a standing
# corps can raise, as the order that raises it.
# DESK-5: "the provinces yield 3,400 and trade 350; the army costs 2,630.
# Net +1,842" — the named figures summed to 1,120. The sentence is built
# from `ledger.NET_GOLD_COMPONENTS` with their signs, so it sums by
# construction.
# DESK-7 (P2): `who is winning` built its list from the courts with MARSHALS
# on the board, so a war with a court whose army was elsewhere was missing,
# and a coalition read as three even scores instead of the ONE war-level
# score the banner shows. It reads the war banner's own rows now
# (`war_status.build_active_wars`), coalition collapsed as the banner does.
# DESK-15: our own FALLEN marshal could not be asked about — `where is Ney`
# after his corps was destroyed drew the shrug, because the parser's roster
# holds only marshals with strength > 0. The player's own tombstones join the
# desk's roster (no fog on our own dead) and are answered in the first person.
# The session exit of September 28, 2026 (its residue): "how many diplomatic
# points do I have?" / "how many actions do I have left?" — the Emperor's own
# counts, read off the sources the top bar and the command header print.

_APOS = "['’]"
_HON = r"(?:" + HONORIFIC + r")?"
_ADDR = r"(?:" + _HON + r"[A-Za-z][\w'’-]*\s*,\s*)?"
_LEAD = r"^\s*(?:so\s+|and\s+|but\s+|ok(?:ay)?\s*,?\s*|well\s*,?\s*)?" + _ADDR
_TAIL = (r"(?:\s+(?:now|today|at present|this turn|right now|at the moment))?"
         r"\s*[?.!]*\s*$")
_POSSESSIVE_TAIL = r"(?:" + _APOS + r"s\s+(?:corps|men|army|troops|division))?"

_KINDS: List[Tuple[str, "re.Pattern[str]"]] = [
    ("where", re.compile(
        _LEAD + r"where(?:" + _APOS + r"s|\s+is|\s+are)\s+" + _HON
        + r"(?:the\s+)?(?P<name>.+?)" + _POSSESSIVE_TAIL + _TAIL, re.IGNORECASE)),
    ("who_holds", re.compile(
        _LEAD + r"who\s+(?:holds|controls|owns|has|rules|governs)\s+(?:the\s+)?"
        r"(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    ("who_at", re.compile(
        _LEAD + r"who(?:" + _APOS + r"s|\s+is|\s+are)\s+(?:at|in|near|around)\s+"
        r"(?:the\s+)?(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    ("doing", re.compile(
        _LEAD + r"what(?:" + _APOS + r"s|\s+is|\s+are)\s+" + _HON
        + r"(?P<name>.+?)\s+(?:doing|up to|about)" + _TAIL, re.IGNORECASE)),
    ("how_many", re.compile(
        _LEAD + r"(?:how\s+(?:"
        r"many\s+(?:men|troops|soldiers)\s+(?:does|do|has|have)\s+" + _HON
        + r"(?P<name>.+?)(?:\s+(?:have|got|command|left|under\s+arms))?"
        r"|strong\s+is\s+" + _HON + r"(?P<name2>.+?)" + _POSSESSIVE_TAIL
        + r"|big\s+is\s+" + _HON + r"(?P<name3>.+?)" + _POSSESSIVE_TAIL
        + r")"
        # First contact (Sept 23, 2026): "is Mack strong" / "is Mack
        # dangerous" — the strength answer, asked the way a player asks
        # it. It routed to the unanswered tail while "how strong is
        # Mack" was answered a line above.
        + r"|(?:is|are)\s+" + _HON + r"(?P<name4>.+?)\s+"
        r"(?:strong|weak|powerful|dangerous|formidable|big|large|small"
        r"|a\s+threat|threatening|beatable|beaten)"
        # CRT-7 / AAR-17: "what does Kutuzov have with him?" — the strength
        # answer, asked the way the AAR asked it. `have/command/lead/bring/
        # field/muster` keep it off the board desk's `wants` kind ("what
        # does Austria want"), which is matched AFTER this table.
        + r"|what\s+(?:does|do)\s+" + _HON + r"(?P<name5>.+?)\s+"
        r"(?:have|command|lead|bring|field|muster)"
        r"(?:\s+(?:with|under)\s+(?:him|her|them|his\s+command|their\s+command))?"
        + r")" + _TAIL, re.IGNORECASE)),
]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _forms(name: str) -> List[str]:
    """Every register the game prints a name in (camelCase split, hyphen
    spaces) — ONE source, llm_client's, lazily imported (it imports this
    module lazily too, so neither loads the other at import time)."""
    from backend.ai.llm_client import name_match_patterns
    return sorted({_norm(p) for p in name_match_patterns(name)} | {_norm(name)})


_REGION_FIRST_KINDS = frozenset({"who_holds", "who_at"})


def _resolve(phrase: str, marshals: Iterable[str], enemies: Iterable[str],
             regions: Iterable[str], kind: str = "") -> Optional[Tuple[str, str]]:
    """(canonical name, subject type) for the phrase, or None. Exact whole-
    phrase matches win in roster order — regions FIRST for "who holds" /
    "who is at" (the review round, R1-12 / R3-3: "who holds Brunswick?" was
    answered about the Prussian marshal), marshals first otherwise; failing
    that, the ONE name across all three rosters that appears as whole words
    inside the phrase; two candidates or none -> None (the desk does not
    guess)."""
    want = _norm(phrase)
    if not want:
        return None
    rosters = [("marshal", list(marshals)), ("enemy", list(enemies)),
               ("region", list(regions))]
    if kind in _REGION_FIRST_KINDS:
        rosters = [rosters[2], rosters[0], rosters[1]]
    for subject_type, names in rosters:
        for name in names:
            if want in _forms(name):
                return (name, subject_type)
    contained = []
    for kind, names in rosters:
        for name in names:
            for form in _forms(name):
                if form and re.search(r"(?:^|\s)" + re.escape(form) + r"(?:\s|$)", want):
                    contained.append((name, kind))
                    break
    return contained[0] if len(contained) == 1 else None


def classify_question(text: str, marshals: Iterable[str] = (),
                      enemies: Iterable[str] = (),
                      regions: Iterable[str] = ()) -> Optional[Dict]:
    """The fact question in `text`, or None (the caller keeps `help`)."""
    if not text:
        return None
    for kind, pattern in _KINDS:
        match = pattern.match(text.strip())
        if not match:
            continue
        groups = match.groupdict()
        phrase = next((g for g in (groups.get("name"), groups.get("name2"),
                                   groups.get("name3"), groups.get("name4"),
                                   groups.get("name5"))
                       if g), "")
        resolved = _resolve(phrase, marshals, enemies, regions, kind)
        if resolved is None:
            return None
        subject, subject_type = resolved
        return {"kind": kind, "subject": subject, "subject_type": subject_type}
    return None


# ── the executor-side half ────────────────────────────────────────────────

def _display(name: str) -> str:
    from backend.display_names import humanize_entity_name
    return humanize_entity_name(name)


def _combat_reader():
    """S14E-X82's sweep: the combat executor the desk's what-if answers read
    (`_build_muster_preview`, the peace-soil refusal), built ONCE -- the very
    cached reader the objection path uses (`objection_v2._muster_totals_reader`)
    -- where each answer used to build a whole `CommandExecutor` (and print
    its banner)."""
    from backend.commands.objection_v2 import _muster_totals_reader
    return _muster_totals_reader()


def _court(world, nation: str, *, start: bool = False) -> str:
    """A court in a sentence — "the Kingdom of Italy", "Austria".

    SFR-D14 (iv) (SF-RR3, October 21, 2026): the name came bare, so the
    desk said "Milan is Kingdom of Italy's, Sire" and "a prisoner of
    Ottoman Empire"; it carries the article English wants
    (`with_definite_article`), capitalised where the court opens a
    sentence (`start`)."""
    if not nation:
        return "No one" if start else "no one"
    from backend.display_names import with_definite_article
    try:
        from backend.game_logic.formations import formed_display_name
        shown = formed_display_name(world, nation)
    except Exception as exc:
        report(exc, "question_desk._court: import backend.game_logic.formations")
        shown = str(nation)
    return with_definite_article(shown, capitalize=start)


def _possessive(name: str) -> str:
    """"the Kingdom of Italy's", "the Papal States'" (SRX-22's rule)."""
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _cap(text: str) -> str:
    """A sentence's first letter (a court opening it carries "The")."""
    return text[:1].upper() + text[1:]


def _order_clause(marshal) -> str:
    order = getattr(marshal, "strategic_order", None)
    if not order:
        return ""
    return " " + _order_phrase(order)


def _order_phrase(order) -> str:
    """"Under a standing order to march to Franche-Comte."

    SFR-D14 (ii) (SF-RR3, October 21, 2026): the order's raw type was
    lower-cased into the sentence — "Under a standing move to order —
    Franche-Comte." The order's verb is the Ledger's own word for it."""
    from backend.display_names import get_strategic_display
    cmd = str(getattr(order, "command_type", "") or "")
    verb = get_strategic_display(cmd).lower()
    target = getattr(order, "target", None)
    if target and target != "generic":
        shown = _display(str(target))
        return (f"Under a standing order to {verb} "
                f"{'to ' if cmd == 'MOVE_TO' else ''}{shown}.")
    return f"Under a standing order to {verb}."


def _state_words(marshal) -> List[str]:
    words = []
    if getattr(marshal, "fortified", False):
        words.append("fortified")
    if getattr(marshal, "square_formation", False):
        words.append("in square")
    if getattr(marshal, "broken", False):
        words.append("broken and recovering")
    elif int(getattr(marshal, "retreat_recovery", 0) or 0) > 0:
        words.append("recovering from a retreat")
    return words


def _last_report_of(world, name: str) -> Optional[Tuple[str, int]]:
    """(region, turns ago) of the player's newest sighting of this marshal —
    RR6-X3: the ONE rule (`intel_surfaces.last_seen`), the order's and the
    dispatch's, so "last reported at" names the province the order would
    march on. (Review round R2-6's rule — a corps that walked out of a
    still-PARTIAL province is "last reported" there — is the rule's own.)"""
    from backend.game_logic.intel_surfaces import last_seen
    seen = last_seen(world, world.player_nation, name)
    if not seen:
        return None
    return (seen["location"], int(world.current_turn - int(seen["intel_turn"])))


def _answer_region(world, kind: str, region_name: str) -> Optional[str]:
    from backend.models.intel import FULL, LAST_KNOWN, PARTIAL, STALE, UNKNOWN
    region = world.get_region(region_name)
    if region is None:
        return None
    player = world.player_nation
    holder = _court(world, region.controller)
    own_soil = region.controller == player
    if kind == "who_holds":
        if own_soil:
            return f"{region_name} is ours, Sire."
        if _norm(holder) == _norm(region_name):
            return f"{region_name} is held by its own crown, Sire."
        return f"{region_name} is held by {holder}."
    if kind == "where":
        adjacent = ", ".join(getattr(region, "adjacent_regions", []) or [])
        whose = "our own soil" if own_soil else f"held by {holder}"
        return f"{region_name} ({whose}) adjoins {adjacent or 'no province we know of'}."
    # who_at / doing / how_many on a province: who stands there
    lines = []
    own = [m for m in world.get_marshals_in_region(region_name)
           if m.nation == player and m.strength > 0]
    if own:
        lines.append("Our own: " + ", ".join(
            f"{_display(m.name)} ({int(m.strength):,})" for m in own) + ".")
    intel = world.get_region_intel(region_name)
    vis = intel.visibility
    if vis == FULL:
        foes = [m for m in world.get_marshals_in_region(region_name)
                if m.nation != player and m.strength > 0]
        if foes:
            lines.append("Confirmed: " + ", ".join(
                f"{_display(m.name)} of {_court(world, m.nation)} ({int(m.strength):,})"
                for m in foes) + ".")
    elif vis in (PARTIAL, STALE, LAST_KNOWN):
        # RR6-X11 (RR6-X3's sweep): the men the ONE sighting rule places here
        # (`intel_surfaces.enemy_sightings` — in sight now, else last seen
        # here and nowhere newer), never every name the province's snapshot
        # holds: "who is at Provence" answered "No army stands in Provence"
        # one line after "where is Archduke John" placed him there.
        from backend.game_logic.intel_surfaces import enemy_sightings
        from backend.models.intel import get_strength_band
        rows = [s for s in enemy_sightings(world, player)
                if s.get("location") == region_name and s.get("visibility") != FULL]
        if rows:
            newest = max(int(s.get("intel_turn") or 0) for s in rows)
            ago = int(world.current_turn - newest)
            when = "this turn" if ago <= 0 else f"{ago} turn{'s' if ago != 1 else ''} ago"
            if len(rows) == 1:
                shown_band = str(rows[0].get("strength_display") or intel.strength_band)
            elif all(s.get("source") == "live" for s in rows):
                shown_band = get_strength_band(sum(int(s.get("strength") or 0) for s in rows))
            else:
                shown_band = intel.strength_band
            # Review round (R2-11): the intelligence report prints no band at
            # LAST_KNOWN, so neither does the desk.
            band = f"{shown_band}, " if vis != LAST_KNOWN else ""
            lines.append(f"Reported: {', '.join(_display(s['roster_name']) for s in rows)} — "
                         f"{band}{when}.")
    elif vis == UNKNOWN and not own:
        return f"No word from {region_name}, Sire — it has not been scouted."
    # SR-4a (AAR-4's family): a known garrison is named — "No army stands in
    # Vienna that we know of" was said over a 25,000 garrison at FULL.
    from backend.game_logic import garrison_report as _garrison_report
    _form, _value = _garrison_report.garrison_view(world, region_name, player)
    if _form == "exact":
        lines.append(f"{'Our garrison' if own_soil else 'Garrison'}: {int(_value):,}.")
    elif _form == "band":
        lines.append(f"Garrison: {_value}.")
    if not lines:
        return f"No army stands in {region_name} that we know of, Sire ({holder} holds it)."
    return f"{region_name} ({holder}): " + " ".join(lines)


def _own_marshal_name(world, marshal) -> str:
    """The answer's subject — "The Emperor Napoleon stands at Lorraine".

    SFR-D14 (i) (SF-RR3): every line below opens with the name, and the
    Emperor's honorific opened it lower-case ("the Emperor Napoleon stands
    at …"); the title capitalises its article at a sentence's start."""
    from backend.display_names import marshal_title
    return marshal_title(world, marshal.name, start=True)


def _answer_own_marshal(world, kind: str, marshal) -> str:
    # NP-X7 (SR-6b, Oct 2 2026): the rank through the ONE honorific — "the
    # Emperor Napoleon stands at Lorraine", never "Marshal Napoleon".
    name = _own_marshal_name(world, marshal)
    if getattr(marshal, "captured_by", ""):
        # DDB-16 (Pre-Deploy S13b part 2): where and since when — "held at
        # Vilna since turn 16". (The roster now carries our prisoners, so
        # the question reaches this line instead of the shrug.)
        cell = f" at {marshal.location}" if getattr(marshal, "location", "") else ""
        since = int(getattr(marshal, "captured_turn", -1))
        when = f" since turn {since}" if since > 0 else ""
        held = f", held{cell}{when}" if (cell or when) else ""
        return (f"{name} is a prisoner of {_court(world, marshal.captured_by)}"
                f"{held}, Sire — no order can reach him until his release.")
    where = (f"{name} stands at {marshal.location} with "
             f"{int(marshal.strength):,} men (morale {int(marshal.morale)}).")
    if kind == "how_many":
        return (f"{name} commands {int(marshal.strength):,} men at "
                f"{marshal.location}, morale {int(marshal.morale)}.")
    if kind == "doing":
        states = _state_words(marshal)
        clause = _order_clause(marshal)
        if clause:
            return f"{name} is at {marshal.location}.{clause}" + (
                f" He is {', '.join(states)}." if states else "")
        if states:
            return f"{name} is {', '.join(states)} at {marshal.location}."
        return f"{name} awaits orders at {marshal.location}."
    return where + _order_clause(marshal)


def _answer_enemy(world, kind: str, name: str) -> str:
    from backend.models.intel import PARTIAL
    player = world.player_nation
    shown = _display(name)
    marshal = world.get_marshal(name)
    if marshal is None:
        tomb = (getattr(world, "fallen_marshals", None) or {}).get(name)
        # Review round (R2-2): a tombstone in a province never seen is not
        # ours to read out — the campaign log filters that battle too.
        if tomb and world.get_region_intel(
                tomb.get("location") or "").visibility_at_least(PARTIAL):
            return (f"{shown}'s corps no longer exists, Sire — it was destroyed at "
                    f"{tomb.get('location') or 'the field'} on turn "
                    f"{int(tomb.get('turn') or 0)}.")
        if tomb:
            return f"We have no word of {shown}'s whereabouts, Sire."
        return f"We have no record of {shown}, Sire."
    from backend.models.intel import FULL, PARTIAL
    captor = getattr(marshal, "captured_by", "")
    if captor == player:
        return f"{shown} is our prisoner at {marshal.location}, Sire — he leads no army."
    # Fog on his position, not his name: the ALLY at Franconia is answered
    # (R3-4 — `get_visible_enemies` lists enemies only), and a third court's
    # captive is reported only where the cell that holds him is in view
    # (R3-5 — no other player surface prints a far court's prisoners).
    visible = bool(world.get_region_intel(marshal.location).visibility_at_least(PARTIAL))
    if captor:
        if visible:
            return f"{shown} is a prisoner of {_court(world, captor)}, Sire — he leads no army."
        return f"We have no word of {shown}'s whereabouts, Sire."
    court = _court(world, marshal.nation)
    if visible:
        intel = world.get_region_intel(marshal.location)
        if intel.visibility == FULL:
            # Review round (R2-7): a foreign corps' works, square and rout are
            # in no player surface at FULL (the report prints strength,
            # morale, stance, ability) — the desk prints no more.
            if kind == "how_many":
                return (f"{shown} of {court} has {int(marshal.strength):,} men at "
                        f"{marshal.location} — confirmed.")
            if kind == "doing":
                stance = getattr(getattr(marshal, "stance", None), "value", None) or "neutral"
                return (f"{shown} of {court} stands at {marshal.location} in a {stance} "
                        f"stance.")
            return (f"{shown} of {court} is at {marshal.location} — "
                    f"{int(marshal.strength):,} men, confirmed.")
        # PARTIAL: the map's own rule — the live position with the MAN's
        # band, never the province's aggregate (R2-6: a 20,000 corps beside
        # Mack read "massive force").
        from backend.models.intel import get_strength_band
        band = get_strength_band(int(marshal.strength))
        return f"{shown} of {court} was reported at {marshal.location} — {band}."
    last = _last_report_of(world, marshal.name)
    if last:
        region_name, ago = last
        when = "this turn" if ago <= 0 else f"{ago} turn{'s' if ago != 1 else ''} ago"
        return (f"{shown} of {court} was last reported at {region_name}, {when}; "
                f"we have no fresher word.")
    return f"We have no word of {shown}'s whereabouts, Sire."


def answer_question(world, question: Optional[Dict]) -> Optional[str]:
    """Berthier's one-line answer, or None when the desk cannot answer (the
    caller falls back to the full intelligence report)."""
    if not question or world is None:
        return None
    kind = str(question.get("kind") or "")
    subject = str(question.get("subject") or "")
    subject_type = str(question.get("subject_type") or "")
    if not kind or not subject:
        return None
    # CX-2: this half owns FIVE kinds and no more. Without the guard a board
    # question carrying a marshal or an enemy subject — `reach`, `what_if` —
    # fell straight into `_answer_own_marshal`/`_answer_enemy`, which have no
    # arm for those kinds and answer with their generic line: measured, "can
    # Ney reach Vienna" was answered "Marshal Ney stands at Rhineland with
    # 24,000 men" and "what happens if I attack Mack" with Mack's position.
    # Both are true sentences and neither is the answer to the question.
    if kind not in {k for k, _pattern in _KINDS}:
        return None
    try:
        if subject_type == "region":
            return _answer_region(world, kind, subject)
        if subject_type == "marshal":
            marshal = world.get_marshal(subject)
            if marshal is None:
                # DESK-15: our own fallen, in the first person.
                tomb = (getattr(world, "fallen_marshals", None) or {}).get(subject)
                if tomb and (tomb or {}).get("nation") == world.player_nation:
                    return _answer_own_fallen(world, subject, tomb)
            if marshal is None or marshal.nation != world.player_nation:
                return _answer_enemy(world, kind, subject)
            return _answer_own_marshal(world, kind, marshal)
        if subject_type == "enemy":
            return _answer_enemy(world, kind, subject)
    except Exception as exc:  # the desk must never break the status verb
        report(exc, "question_desk.answer_question: the desk")  # TURN-4 (T0-A)
        return None
    return None


# ═══════════════════════════════════════════════════════════════════════════
# CX-2 — "BERTHIER ANSWERS THE BOARD"
# ═══════════════════════════════════════════════════════════════════════════
# The desk above answers five kinds and answers them well. Measured against
# the twelve questions a player actually asks (row CX recon, 152 driven rows):
# TWO were answered and TEN were not, and eight of the ten were answered by
# nothing at all, in any phrasing. Every one of the ten returned the SAME
# 12,717-character COMMAND REFERENCE — which does not contain the words
# `status`, `where is`, `who holds` or `how many men` even ONCE, so the desk
# that could have answered them was unreachable from the only surface the game
# hands a lost player.
#
# These kinds take no roster subject, or take a NATION, which the five above
# never did — so they are matched in their own pass, AFTER `_KINDS`, and the
# older five keep precedence on every phrasing they already own.
#
# Every answer is derived from the SAME seam the mechanic itself reads — the
# build gate, the levy pricer, the muster preview, the war score, the agenda
# deck, the diplomatic state — so a quoted figure is the applied figure and
# the two cannot drift. That is the row's central finding stated as code:
# *the chips are priced and the typed verbs are blind*, and this is where the
# typed road stops being blind. The rule: the desk answers the board.

# AAR-18 (Score Mandate Chunk 2 reserve, Sept 26 2026): "what can I
# build" answered "nowhere" whenever no corps stood on our own soil,
# while `build market at Paris` succeeded — the executor's build gate
# (`region.can_build`) needs no corps. With no corps to point at, the
# desk now answers from that same gate: the capital first, then the
# richest province where something can be raised. The rule: the desk
# breaks ground without a corps.

# ═══════════════════════════════════════════════════════════════════════════
# THE SESSION EXIT'S RESIDUE (Score Mandate, September 26, 2026 — memo
# `docs/audits/SR_SESSION_EXIT_2026_09_26.md`, findings F1 and F2). Each rule
# closes its finding.
# ═══════════════════════════════════════════════════════════════════════════
# F1 (P2): "is Vienna safe?" counted the corps at war with FRANCE whoever held
# the province — so Austria's own Archduke John was named the threat to
# Austria's own capital ("It is safe for a turn or two, no longer"), and a
# French corps one march from Vienna, the only thing that threatened it, was
# invisible to the answer. On soil that is not ours the threats are the corps
# at war with its HOLDER, and on enemy soil the holder's own corps are its
# cover, named as such.
# F2 (P2): "should Davout attack Mack" answered with the muster of whichever
# corps stood nearest (Ney's) — CRT-2's class, inside the desk. The named
# marshal is the one weighed; beyond his reach the answer says what the order
# would do and names who IS within reach, and never weighs a substitute.
# F2: "what are Ney's odds against Vienna" — the Creative AAR player's own
# turn-5 line — had no desk kind at all.
# F2: a PROVINCE never reached the what-if ("should Ney attack Vienna", "can
# Ney take Vienna" shrugged). It is weighed as the order reads it: the corps
# standing there (the muster), else its works (the resolver's own exchange,
# `CombatExecutor.garrison_exchange`), else open ground.
# Who "we" and "I" are in a what-if: the player, weighing the nearest corps.
_THE_ASKER = frozenset({"i", "we", "us", "our", "my", "the"})
# A subject the desk cannot place ends the classification: the older what-if
# entry would otherwise weigh the nearest corps in his stead.
_NO_SUBSTITUTE = object()

# The nouns a PRICE question may name. An allowlist rather than a free
# capture, because "how much ..." otherwise swallows "how many men does Ney
# have" — which the desk above already answers better.
_PRICEABLE = {
    "battalion": "infantry", "regiment": "infantry", "infantry": "infantry",
    "foot": "infantry", "soldier": "infantry", "soldiers": "infantry",
    "men": "infantry", "troops": "infantry", "recruit": "infantry",
    "cavalry": "cavalry", "horse": "cavalry", "squadron": "cavalry",
    "artillery": "artillery", "gun": "artillery", "guns": "artillery",
    "battery": "artillery",
    "depot": "supply_depot", "supply depot": "supply_depot",
    "fort": "fortification", "fortification": "fortification",
    "training ground": "training_ground", "market": "market",
    "stables": "stables", "watchtower": "watchtower",
    "ship": "fleet", "ships": "fleet", "fleet": "fleet", "keel": "fleet",
    # SR-5b / NV-D9: the raised yard is priced from BUILDING_TYPES.
    "naval yard": "naval_yard", "dockyard": "naval_yard",
    "shipyard": "naval_yard", "yard": "naval_yard",
}

_WIDE_KINDS: List[Tuple[str, "re.Pattern[str]"]] = [
    # SR-7d DC-3a (DOCTRINES_SPEC §4a): "what is our doctrine?" / "what is
    # Austria's doctrine?" / "what are Austria's weaknesses?" — read FIRST,
    # before any kind that could claim "what is … doctrine" as a subject.
    ("doctrine_own", re.compile(
        _LEAD + r"(?:what(?:" + _APOS + r"s|\s+is)\s+(?:our|my|france" + _APOS + r"s)\s+"
        r"(?:army" + _APOS + r"s\s+)?doctrine"
        r"|how\s+(?:does|do)\s+(?:our|my)\s+army\s+fight)" + _TAIL, re.IGNORECASE)),
    # SFR-H14 (SF-RR2, Oct 21, 2026): "whats the flaw in our doctrine" — the
    # doctrine's flaw (or strength) asked of it, the apostrophe optional.
    # Answered as `doctrine_own` (the seam `doctrine_flaw_kind`).
    ("doctrine_flaw", re.compile(
        _LEAD + r"(?:what(?:" + _APOS + r"?s|\s+is|\s+are)\s+(?:the\s+|our\s+)?"
        r"(?:flaws?|weakness(?:es)?|strengths?|problems?|catch|trouble|weak\s+(?:point|spot))\s+"
        r"(?:in|of|with)\s+(?:our|my|france" + _APOS + r"s|the\s+french)\s+(?:army" + _APOS + r"s\s+)?doctrine"
        # RR2-X9: "whats our doctrine's flaw"
        r"|what(?:" + _APOS + r"?s|\s+is|\s+are)\s+(?:our|my|france" + _APOS + r"s)\s+(?:army" + _APOS + r"s\s+)?"
        r"doctrine(?:" + _APOS + r"s)?\s+(?:flaws?|weakness(?:es)?|strengths?|problems?|catch|weak\s+(?:point|spot)))"
        + _TAIL, re.IGNORECASE)),
    ("doctrine_nation", re.compile(
        _LEAD + r"what(?:" + _APOS + r"s|\s+is|\s+are)\s+(?:the\s+)?(?P<name>[A-Za-z][\w .-]*?)"
        r"(?:" + _APOS + r"s)?\s+(?:army" + _APOS + r"s\s+)?"
        r"(?P<what>doctrine|weakness(?:es)?|flaws?|strengths?)" + _TAIL, re.IGNORECASE)),
    # "what's my income" / "how much gold do we have" / "how rich are we"
    ("treasury", re.compile(
        _LEAD + r"(?:what(?:" + _APOS + r"s|\s+is|\s+are)\s+(?:my|our|the)\s+"
        r"(?:income|revenue|treasury|gold|money|finances|budget|purse)"
        r"|how\s+much\s+(?:gold|money|coin)\s+(?:do|have)\s+(?:i|we)"
        r"(?:\s+(?:have|got))?"
        r"|how\s+rich\s+are\s+we"
        r"|what\s+do\s+we\s+(?:earn|make|take\s+in))" + _TAIL, re.IGNORECASE)),
    # "who is winning" / "are we winning" / "how goes the war"
    # Row FUN, S16 (December 16, 2026): "how am I doing", "am I losing" and
    # "am I going to lose" drew the shrug while "am I winning" was answered —
    # the same question from the worried side.
    ("winning", re.compile(
        _LEAD + r"(?:who(?:" + _APOS + r"s|\s+is)\s+(?:winning|losing)"
        r"|(?:am\s+i|are\s+we)\s+(?:winning|losing)"
        r"|(?:(?:am\s+i|are\s+we)\s+going\s+to|(?:will|can)\s+(?:i|we))\s+(?:win|lose)"
        r"(?:\s+(?:this|the)\s+(?:war|game|campaign))?"
        r"|how\s+am\s+i\s+doing"
        r"|how\s+(?:is|goes|are)\s+(?:the\s+war|we\s+doing)"
        r"(?:\s+going)?)" + _TAIL, re.IGNORECASE)),
    # "am I at war with Prussia". DESK-12 (CRT-7): the pattern once read
    # `at (?:war|peace) with` — the "peace" half was UNREACHABLE, because the
    # peace-intent route (`llm_client._is_peace_intent`) claims "are we at
    # peace with Austria" before the desk sees it. The dead half is deleted
    # rather than kept as a promise the code cannot honour; the answer arm
    # still says "No, Sire … stand at Peace" for a court we are not fighting.
    ("at_war", re.compile(
        _LEAD + r"(?:am\s+i|are\s+we|is\s+france)\s+"
        r"at\s+war\s+with\s+(?:the\s+)?(?P<name>.+?)" + _TAIL,
        re.IGNORECASE)),
    # ── CRT-7 / AAR-17: the first questions a player asks ─────────────────
    # "who am I fighting and why" / "who are we at war with" / "who is at war
    # with us" / "who are our enemies" / "why are we at war" / "what wars are
    # we in" / "am I at war" (no court named — the court-named form is
    # `at_war`, matched above).
    ("wars", re.compile(
        _LEAD + r"(?:who\s+(?:am\s+i|are\s+we)\s+(?:fighting|at\s+war\s+with|up\s+against)"
        r"(?:\s+and\s+why)?"
        r"|who\s+(?:is|are)\s+(?:at\s+war\s+with\s+(?:us|me|france)"
        r"|(?:our|my|the)\s+enem(?:y|ies)|against\s+(?:us|me))"
        r"|who\s+(?:are|is)\s+(?:we|i)\s+at\s+war\s+with"
        r"|who\s+(?:has|have)\s+declared\s+war\s+on\s+(?:us|me|france)"
        r"|(?:what|which)\s+(?:wars?|courts?|nations?|powers?)\s+"
        r"(?:am\s+i|are\s+we)\s+(?:in|fighting|at\s+war\s+with)"
        r"|why\s+(?:am\s+i|are\s+we)\s+(?:at\s+war|fighting)(?:\s+(?:at\s+all|them))?"
        r"|(?:am\s+i|are\s+we)\s+at\s+war(?:\s+with\s+any(?:one|body))?"
        r"|what\s+(?:is|are)\s+(?:the|our|my)\s+wars?(?:\s+about)?)" + _TAIL,
        re.IGNORECASE)),
    # "who are my allies" / "do we have any allies" / "who stands with us"
    ("allies", re.compile(
        _LEAD + r"(?:who\s+(?:are|is)\s+(?:my|our|france" + _APOS + r"s)\s+"
        r"(?:allies|ally|friends|friend)"
        r"|(?:do|does)\s+(?:i|we|france)\s+have\s+(?:any\s+)?(?:allies|friends)"
        r"|who\s+(?:is|are)\s+(?:allied|friendly)\s+(?:with|to)\s+(?:us|me|france)"
        r"|who\s+(?:stands|is|fights)\s+with\s+(?:us|me)"
        r"|(?:what|which)\s+(?:courts?|nations?|powers?)\s+(?:are|is)\s+"
        r"(?:on\s+our\s+side|with\s+us|our\s+allies))" + _TAIL, re.IGNORECASE)),
    # SFR-D29 (SF-RR4, Oct 21, 2026): the road home asked of — "why must
    # Massena go home?", "what is internment?", "is Murat safe from
    # internment?", "how long is the safe passage?". Read before `safe`.
    ("road_home", re.compile(
        _LEAD + r"(?:why\s+(?:must|does|do|should|has|have|is|are)\s+(?P<who>.+?)\s+"
        r"(?:(?:have|has|need|needs|got)\s+to\s+|going\s+to\s+|to\s+)?"
        r"(?:go|march|get|return|head|be\s+sent|being\s+sent|leave\s+for)\s+home"
        r"|why\s+(?:is|are)\s+(?P<who4>.+?)\s+(?:stranded|cut\s+off|trapped|marooned)"
        r"|what\s+(?:is|does|means?)\s+(?:an?\s+)?internment(?:\s+mean)?"
        r"|what\s+(?:is\s+it\s+to\s+be|happens\s+(?:when|if)\s+(?:a\s+corps\s+is|he\s+is|they\s+are))\s+interned"
        r"|(?:is|are)\s+(?P<who2>.+?)\s+(?:safe\s+from|in\s+danger\s+of|at\s+risk\s+of|threatened\s+with)\s+internment"
        r"|(?:will|would|could)\s+(?P<who3>.+?)\s+be\s+interned"
        r"|how\s+(?:long|many\s+turns)\s+(?:is|does|remains?\s+(?:on|of)|(?:is|are)\s+left\s+(?:on|of))\s+"
        r"(?:the|our|his|their)\s+safe\s+passage(?:\s+(?:last|run|hold))?"
        r"|what\s+is\s+(?:the\s+|a\s+)?(?:safe\s+passage|road\s+home))" + _TAIL, re.IGNORECASE)),
    # SFR-D29: "what does the truce with Austria mean?" — its terms, its
    # clock and the road home it grants.
    ("truce_terms", re.compile(
        _LEAD + r"what\s+(?:does|do|will)\s+(?:the|an?|our|this)\s+(?:armistice|truce|cease-?fire)"
        r"(?:\s+with\s+(?:the\s+)?(?P<name>[A-Za-z][\w' -]*?))?\s+mean(?:\s+for\s+us)?"
        + _TAIL, re.IGNORECASE)),
    # "is Vienna safe?" / "is Rhineland in danger" / "is Paris threatened"
    ("safe", re.compile(
        _LEAD + r"(?:is|are)\s+(?:the\s+)?(?P<name>.+?)\s+"
        r"(?:safe|secure|in\s+danger|threatened|under\s+threat|at\s+risk"
        r"|exposed|in\s+peril|defended|well\s+defended|covered)" + _TAIL,
        re.IGNORECASE)),
    # "how long until the armistice with Russia expires?" / "when does the
    # truce end" / "how many turns are left on the armistice"
    ("truce_clock", re.compile(
        _LEAD + r"(?:how\s+(?:long|many\s+turns)\s+"
        r"(?:until|till|before|(?:is|are)\s+left\s+(?:on|in|of)"
        r"|remains?\s+(?:on|in|of)|(?:does|will)\s+.*?\s+last)\s*"
        r"(?:the\s+)?(?:armistice|truce|cease-?fire)"
        r"(?:\s+with\s+(?:the\s+)?(?P<name>[A-Za-z][\w' -]*?))?"
        r"(?:\s+(?:expires?|ends?|lapses?|runs?\s+out|holds?|lasts?))?"
        r"|when\s+(?:does|will|is)\s+(?:the\s+)?(?:armistice|truce|cease-?fire)"
        r"(?:\s+with\s+(?:the\s+)?(?P<name2>[A-Za-z][\w' -]*?))?\s+"
        r"(?:expire|end|lapse|run\s+out|over|up)"
        r"|(?:is|are)\s+(?:we|i)\s+(?:in|under)\s+(?:an?\s+)?"
        r"(?:armistice|truce|cease-?fire)(?:\s+with\s+(?:the\s+)?(?P<name3>.+?))?"
        # RR4-X6 (SF-RR4): "how long does the truce with Austria last?" —
        # the verb after the truce, which the "does … last" arm never read.
        r"|how\s+long\s+(?:does|will|is)\s+(?:the\s+|our\s+)?(?:armistice|truce|cease-?fire)"
        r"(?:\s+with\s+(?:the\s+)?(?P<name4>[A-Za-z][\w' -]*?))?\s+(?:last|hold|run|go\s+on))"
        + _TAIL, re.IGNORECASE)),
    # "how is the war effort" / "how weary are we" / "what is our war
    # exhaustion" — the NATIONAL exhaustion, ours and every court's at war
    ("war_effort", re.compile(
        _LEAD + r"(?:how\s+(?:is|goes|stands|fares)\s+(?:the|our|my)\s+war\s+effort"
        r"|what(?:" + _APOS + r"s|\s+is)\s+(?:the|our|my)\s+"
        r"(?:war\s+)?(?:effort|weariness|exhaustion)(?:\s+(?:at|like))?"
        r"|how\s+(?:weary|exhausted|tired|war-weary)\s+"
        r"(?:are\s+we|is\s+france|is\s+the\s+(?:nation|army|country))"
        r"|how\s+(?:is|are)\s+(?:the\s+)?(?:nation|country|people)\s+"
        r"(?:bearing|taking|holding)\s+(?:up\s+under\s+)?the\s+war)" + _TAIL,
        re.IGNORECASE)),
    # "what happened last turn" / "what did I miss" / "anything new"
    ("news", re.compile(
        _LEAD + r"(?:what\s+happened(?:\s+(?:last\s+turn|yesterday|overnight"
        r"|this\s+morning|recently|while\s+i\s+was\s+(?:away|gone)|since))?"
        r"|what\s+did\s+(?:i|we)\s+miss"
        r"|(?:is\s+there\s+)?any(?:thing)?\s+(?:new|news)"
        r"|what(?:" + _APOS + r"s|\s+is)\s+(?:new|the\s+news|the\s+latest|the\s+word)"
        r"|what\s+(?:has\s+)?changed(?:\s+(?:since\s+)?(?:last\s+turn|overnight))?"
        r"|(?:bring\s+me\s+up\s+to\s+date|catch\s+me\s+up|brief\s+me))" + _TAIL,
        re.IGNORECASE)),
    # "what does Austria want"
    # SRX-5 (SR-6a, Score Finish Step 2, Oct 2 2026): "remind me what the
    # Russians demanded at the table" / "what did Austria offer" — the
    # court's last letter, read off the letter-book, the event log and the
    # Congress table (diplomacy has no fog). Sited ABOVE `wants`: the past
    # tense and the letter/table tails are its own; "what does Austria
    # want" keeps the design answer.
    ("demanded", re.compile(
        _LEAD + r"(?:(?:remind|tell)\s+me\s+(?:of\s+|about\s+)?)?"
        r"what\s+(?:"
        # "what did Austria demand / ask for / offer / propose / want"
        r"(?:did|has|have|had)\s+(?:the\s+)?(?P<name>.+?)\s+"
        r"(?:demand(?:ed)?|ask(?:ed)?(?:\s+for)?|offer(?:ed)?|propose[d]?"
        r"|put\s+(?:on\s+the\s+table|forward)|want(?:ed)?)"
        # "what the Russians demanded / asked for / offered" (no auxiliary:
        # the past tense alone; "what does Austria want" stays the design)
        r"|(?:the\s+)?(?P<name2>.+?)\s+"
        r"(?:demanded|asked(?:\s+for)?|offered|proposed|wanted"
        r"|put\s+(?:on\s+the\s+table|forward)))"
        r"(?:\s+(?:of|from)\s+(?:me|us|france))?"
        r"(?:\s+(?:at\s+the\s+table|in\s+(?:its|their|his|her|the)\s+"
        r"(?:letter|offer|terms|proposal|last\s+letter)))?" + _TAIL,
        re.IGNORECASE)),
    # RS-14 (the Step 2 reserve): "where are the Russians" / "where is the
    # enemy" — a court's corps in view (the older `where` kind takes a
    # marshal or a province and returns None on a court, which fell here).
    ("where_nation", re.compile(
        _LEAD + r"where(?:" + _APOS + r"s|\s+is|\s+are)\s+(?:the\s+)?"
        r"(?P<name>.+?)(?:" + _APOS + r"s?\s+(?:army|armies|corps|forces|men|troops))?"
        + _TAIL, re.IGNORECASE)),
    # SF-LB-3 (Score Finish Step 7b): the next league — "who will march
    # against us", "who would join a coalition against us", "which courts
    # would join a league", "who is in the next coalition". Read before the
    # alarm (the two answers name each other).
    ("league", re.compile(
        _LEAD + r"(?:who\s+(?:will|would|might|could)\s+(?:march|join|stand|rise)"
        r"(?:\s+(?:up\s+)?against\s+(?:us|me|france)"
        r"|\s+(?:a|the|the\s+next)\s+(?:league|coalition)(?:\s+against\s+(?:us|me|france))?)"
        r"|which\s+courts?\s+(?:will|would|might)\s+(?:march|join)"
        r"(?:\s+against\s+(?:us|me|france)|\s+(?:a|the|the\s+next)\s+(?:league|coalition))?"
        r"|who(?:" + _APOS + r"s|\s+is|\s+are)\s+in\s+the\s+next\s+(?:league|coalition)"
        r"|what\s+(?:is|will\s+be)\s+the\s+next\s+(?:league|coalition))" + _TAIL,
        re.IGNORECASE)),
    # "what keeps Austria out", "how do I keep Austria out of the league",
    # "what would keep Russia out of a coalition".
    ("keep_out", re.compile(
        _LEAD + r"(?:what\s+(?:keeps|would\s+keep|will\s+keep|can\s+keep|could\s+keep)"
        r"|how\s+(?:do|can|could|might|would|should)\s+(?:i|we)\s+keep)\s+"
        r"(?:the\s+)?(?P<name>.+?)\s+out"
        r"(?:\s+of\s+(?:a|the|any|the\s+next)\s+(?:league|coalition))?" + _TAIL,
        re.IGNORECASE)),
    # RS-14: the alarm — "why is Europe alarmed", "how alarmed is Europe",
    # "what is the threat level", "is a coalition brewing".
    ("alarm", re.compile(
        _LEAD + r"(?:why\s+(?:is|are)\s+(?:europe|the\s+powers|the\s+courts)\s+"
        r"(?:alarmed|afraid|worried|angry|hostile|against\s+us|so\s+alarmed)"
        r"|how\s+(?:alarmed|worried|afraid|hostile)\s+(?:is|are)\s+(?:europe|the\s+powers)"
        r"|what(?:" + _APOS + r"s|\s+is)\s+(?:the\s+)?(?:threat|alarm|coalition)"
        r"\s*(?:level|risk|gauge|at)?"
        r"|how\s+(?:close|near|far)\s+(?:is|are)\s+(?:a|the|another)\s+coalition"
        r"|is\s+(?:a|the|another)\s+coalition\s+(?:brewing|forming|coming|near)"
        r"|how\s+alarmed\s+is\s+europe)" + _TAIL, re.IGNORECASE)),
    ("wants", re.compile(
        _LEAD + r"what\s+(?:does|do)\s+(?:the\s+)?(?P<name>.+?)\s+"
        r"(?:want|seek|desire)(?:\s+from\s+(?:me|us|france))?" + _TAIL,
        re.IGNORECASE)),
    ("wants", re.compile(
        _LEAD + r"what\s+(?:is|are)\s+(?:the\s+)?(?P<name>.+?)"
        + _APOS + r"?s?\s+(?:design|designs|aim|aims|ambition|ambitions)"
        + _TAIL, re.IGNORECASE)),
    # "can Ney reach Vienna"
    ("reach", re.compile(
        _LEAD + r"(?:can|could)\s+" + _HON
        + r"(?P<name>[\w'’-]+(?:\s+[\w'’-]+)?)"
        r"\s+(?:reach|get\s+to|make\s+it\s+to)\s+(?:the\s+)?"
        r"(?P<place>.+?)"
        # RR2-X4 (SF-RR2's sweep): "can Ney reach Vienna from Bohemia?"
        r"(?:\s+from\s+(?:the\s+)?(?P<origin>[A-Za-z][\w'’ -]*?))?" + _TAIL, re.IGNORECASE)),
    # S14E-16 (S14f part 2): the MARSHAL-LESS route — "how do I get to
    # Vienna", "what's the road to Vienna", "which way to Vienna". The reach
    # kind above needs a marshal's name; the line that names none is the
    # commonest way a new player asks it, and (opening "how do I") it was
    # filed as grammar and answered with the whole manual.
    # Its siblings (the sweep): "can I / we get to Vienna", "who can reach
    # Vienna", "which marshal could get to Vienna", "is Vienna reachable".
    ("route", re.compile(
        _LEAD + r"(?:how\s+(?:do|can|could|would|should|might)\s+(?:i|we)\s+"
        r"(?:get|go|travel|reach|make\s+(?:my|our)\s+way)(?:\s+(?:to|towards?|into))?"
        r"|(?:can|could)\s+(?:i|we)\s+(?:get|go|travel|reach|make\s+it)"
        r"(?:\s+(?:to|towards?|into))?"
        r"|(?:who|which\s+(?:marshal|corps|general|man))\s+(?:can|could|would)\s+"
        r"(?:get|go|travel|reach|make\s+it)(?:\s+(?:to|towards?|into))?"
        r"|(?:what|which)(?:" + _APOS + r"s|\s+is)\s+the\s+"
        r"(?:(?:best|quickest|fastest|shortest|nearest)\s+)?(?:way|road|route)\s+(?:to|towards?)"
        r"|(?:which|what)\s+(?:way|road|route)\s+(?:to|towards?)"
        r"|the\s+(?:(?:best|quickest|fastest|shortest)\s+)?(?:way|road|route)\s+(?:to|towards?))\s+"
        r"(?:the\s+)?(?P<place>.+?)"
        r"(?:\s+from\s+(?:the\s+)?(?P<origin>[A-Za-z][\w'’ -]*?))?" + _TAIL,
        re.IGNORECASE)),
    ("route", re.compile(
        _LEAD + r"(?:is|are)\s+(?:the\s+)?(?P<place>.+?)\s+"
        r"(?:reachable|within\s+reach|in\s+reach|attainable)" + _TAIL, re.IGNORECASE)),
    # The NAMED corps asked the same way: "how can Ney get to Vienna", "how do
    # I get Ney to Vienna" (the reach kind reads only "can Ney reach …").
    ("reach", re.compile(
        _LEAD + r"(?:how\s+(?:can|could|would|does|should)\s+" + _HON
        + r"(?P<name>[\w'’-]+(?:\s+[\w'’-]+)?)\s+(?:get|go|travel|reach|make\s+it)"
        r"(?:\s+(?:to|towards?|into))?"
        r"|how\s+(?:do|can|could|would|should)\s+(?:i|we)\s+get\s+" + _HON
        + r"(?P<name2>[\w'’-]+(?:\s+[\w'’-]+)?)\s+(?:to|into))\s+(?:the\s+)?"
        r"(?P<place>.+?)"
        r"(?:\s+from\s+(?:the\s+)?(?P<origin>[A-Za-z][\w'’ -]*?))?" + _TAIL, re.IGNORECASE)),
    # S14E-X72 (the second wave): "how do I find Mack" / "take Vienna" / "stop
    # Ney" -- the verbs the help table cannot own (a "find" would steal "find
    # peace", a "take" "take a loan", a "stop" "stop the war"), so the desk
    # claims the line only when the OBJECT resolves: an enemy or friendly
    # marshal, a province, a marshal of ours (`_classify_how_to`).
    ("how_find", re.compile(
        _LEAD + r"how\s+(?:do|can|could|would|should|might)\s+(?:i|we)\s+"
        r"(?:find|locate|track(?:\s+down)?|hunt(?:\s+down)?|spot)\s+" + _HON
        + r"(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    ("how_take", re.compile(
        _LEAD + r"how\s+(?:do|can|could|would|should|might)\s+(?:i|we)\s+"
        r"(?:take|capture|conquer|seize|storm|occupy)\s+(?:the\s+)?"
        r"(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    ("how_stop", re.compile(
        _LEAD + r"how\s+(?:do|can|could|would|should|might)\s+(?:i|we)\s+"
        r"(?:stop|halt|cancel|abort|call\s+off|hold\s+back)\s+" + _HON
        + r"(?P<name>.+?)(?:" + _APOS + r"s\s+(?:march|marching|order|orders|advance"
        r"|advancing|attack|attacking|corps|army|men))?" + _TAIL, re.IGNORECASE)),
    # SR session-exit residue F2 (Sept 26, 2026): the NAMED what-if. The
    # subject is captured, so "should Davout attack Mack" weighs Davout, and
    # the verb reads its inflections and the province verbs ("what if Ney
    # attacks Vienna", "can Ney take Vienna"). Sited BEFORE the older entry
    # below, which still reads the unnamed what-if.
    ("what_if_named", re.compile(
        _LEAD + r"(?:what\s+(?:happens|would\s+happen)\s+if|what\s+if"
        r"|should|can|could)\s+(?P<who>i|we|" + _HON
        + r"[\w'’-]+(?:\s+[\w'’-]+)?)\s+"
        r"(?:attacks?|attacked|engages?|engaged|assaults?|assaulted"
        r"|fights?|beats?|takes?|storms?|seizes?|captures?)\s+"
        r"(?:the\s+)?(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    # F2: the ODDS — "what are Ney's odds against Vienna", "what are our
    # chances against Mack", "how good are the odds of taking Vienna", "what
    # odds does Ney have against Mack".
    ("what_if_odds", re.compile(
        _LEAD + r"(?:what(?:" + _APOS + r"s|\s+(?:is|are|were|would\s+be))\s+"
        r"(?:the\s+|our\s+|my\s+|(?P<who>" + _HON + r"[\w'’-]+?)"
        + _APOS + r"s?\s+)?(?:odds|chances?|prospects?)"
        r"|how\s+(?:good|strong|fair|bad|high)\s+(?:are|is)\s+"
        r"(?:the\s+|our\s+|my\s+|(?P<who2>" + _HON + r"[\w'’-]+?)"
        + _APOS + r"s?\s+)?(?:odds|chances?|prospects?)"
        r"|what\s+(?:odds|chances?)\s+(?:do|does|would)\s+(?P<who3>i|we|"
        + _HON + r"[\w'’-]+)\s+(?:have|stand|get))"
        r"\s+(?:of\s+(?:beating|taking|storming|carrying|winning\s+at)"
        r"|against|versus|vs\.?|at|on|for|with)\s+"
        r"(?:the\s+)?(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    # "what happens if I attack Mack" / "what if we attack Mack" /
    # "should I attack Mack"
    ("what_if", re.compile(
        _LEAD + r"(?:what\s+(?:happens|would\s+happen)\s+if|what\s+if"
        r"|should|can|could)\s+(?:i|we|" + _HON
        + r"[\w'’-]+)\s+(?:attack|engage|assault|fight|beat)\s+"
        r"(?:the\s+)?(?P<name>.+?)" + _TAIL, re.IGNORECASE)),
    # The MUSING forms — "why not attack Mack", "what about attacking Mack",
    # "how about we attack Mack". These are the most natural thing a person
    # types at a war table, they NAME the foe, and before CX-1 every one of
    # them fought a real battle. Having stopped them, the desk should answer
    # them: the muster is exactly the reply the player was reaching for, and
    # it costs nothing.
    ("what_if", re.compile(
        _LEAD + r"(?:why\s+not|what\s+about|how\s+about|is\s+it\s+time\s+to)"
        r"(?:\s+(?:i|we|" + _HON + r"[\w'’-]+))?"
        r"\s+(?:attack|attacking|engage|engaging|assault|assaulting"
        r"|fight|fighting)\s+(?:the\s+)?(?P<name>.+?)" + _TAIL,
        re.IGNORECASE)),
    # "what can I build here" / "what can we build in Paris"
    ("can_build", re.compile(
        _LEAD + r"what\s+can\s+(?:i|we)\s+build"
        r"(?:\s+(?:here|there))?"
        r"(?:\s+(?:in|at)\s+(?:the\s+)?(?P<place>.+?))?" + _TAIL,
        re.IGNORECASE)),
    # "how much is a battalion" / "what does a depot cost"
    ("price", re.compile(
        _LEAD + r"(?:how\s+much\s+(?:is|are|does|do)|what\s+(?:does|do))\s+"
        r"(?:a|an|the)?\s*(?P<thing>[A-Za-z ]+?)(?:\s+cost)?" + _TAIL,
        re.IGNORECASE)),
    # First contact (Sept 23, 2026): the WHOLE army — "how many men do I
    # have", "how big is my army", "what forces do we have", "how many
    # marshals do I have". The fact desk's `how_many` reads a NAME and
    # "I" resolves to nobody, so the commonest question a new player
    # asks fell to the unanswered tail.
    ("own_army", re.compile(
        _LEAD + r"(?:how\s+many\s+(?:men|troops|soldiers|marshals|generals|corps"
        r"|armies|regiments)\s+(?:do|does|have|has)\s+(?:i|we)"
        r"(?:\s+(?:have|got|command|left|under\s+arms|in\s+the\s+field))?"
        r"|how\s+(?:strong|big|large|many)\s+(?:is|are)\s+(?:my|our)\s+"
        r"(?:army|armies|forces|men|troops)"
        r"|what\s+(?:is|are)\s+(?:my|our)\s+(?:army|armies|forces|strength"
        r"|order\s+of\s+battle)(?:\s+like)?"
        r"|what\s+(?:forces|troops|men|armies|marshals)\s+(?:do|have)\s+(?:i|we)"
        r"(?:\s+(?:have|got|command))?"
        r"|(?:is|are)\s+(?:my|our)\s+(?:army|forces|armies)\s+"
        r"(?:strong|weak|big|large|small|ready)"
        r"|how\s+(?:is|are)\s+(?:my|our|the)\s+(?:army|forces|armies|men|troops)"
        r"(?:\s+doing)?"
        r"|where\s+(?:is|are)\s+(?:my|our)\s+(?:army|armies|forces|men|troops"
        r"|marshals))" + _TAIL, re.IGNORECASE)),
    # "what can I do" / "what are my options" / "what now"
    ("options", re.compile(
        _LEAD + r"(?:what\s+can\s+(?:i|we)\s+do"
        r"|what\s+(?:are|were)\s+(?:my|our)\s+options"
        r"|what\s+(?:should|shall)\s+(?:i|we)\s+do"
        r"|what\s+now)" + _TAIL, re.IGNORECASE)),
]

# The session exit's residue (Sept 28, 2026): the Emperor's own counts — the
# diplomatic points and the day's orders. Its own pattern (not a `_WIDE_KINDS`
# row) because the parser must ask it BEFORE the diplomat's address, whose
# name "diplomat" is a substring of "diplomatic".
# SFR-D19 (SF-RR2, Oct 21, 2026): "how many action points do I have?" read
# the rules of the day (the state desk's `ap` rule) while "how many actions
# do I have left?" counted — the AP the help names are the day's orders.
_ACTION_POINTS_RE = re.compile(r"\baction\s+points?\b|\baps?\b", re.IGNORECASE)


def action_points_kind(text: str) -> Optional[Dict]:
    """SFR-D19 (the seam): "how many action points (AP) do I have?" is the
    day's orders counted first — it printed the rules of the day."""
    if _ACTION_POINTS_RE.search(text or ""):
        return {"kind": "points", "subject": "", "subject_type": "board", "lead": "orders"}
    return None
_POINTS_RE = re.compile(
    _LEAD + r"(?:how\s+many\s+(?:(?:diplomatic\s+)?points|action\s+points?|aps?"
    r"|dps?|(?:military\s+|admin(?:istrative)?\s+)?"
    r"(?:actions|orders))"
    r"(?:\s+(?:do|have|has)\s+(?:i|we|you|he|talleyrand)(?:\s+(?:got|have|left))?)?"
    r"(?:\s+(?:left|remaining|to\s+spend))?"
    r"|what\s+(?:actions|orders|points)\s+(?:do\s+)?(?:i|we)\s+have(?:\s+left)?)" + _TAIL,
    re.IGNORECASE)


def classify_points_question(text: str) -> Optional[Dict]:
    """The points question in `text` ("how many diplomatic points do I
    have?"), or None."""
    if not text:
        return None
    if _POINTS_RE.match(text.strip()):
        if _ACTION_POINTS_RE.search(text):
            return action_points_kind(text)
        return {"kind": "points", "subject": "", "subject_type": "board"}
    return None


# The kinds whose captured `name` is a COURT, resolved against the nations the
# parser already knows rather than against the marshal/region rosters.
_NATION_KINDS = frozenset({"at_war", "wants", "demanded", "keep_out"})
# The kinds that need no subject at all.
_SUBJECTLESS_KINDS = frozenset({"treasury", "winning", "options", "own_army",
                                "wars", "allies", "war_effort", "news",
                                "alarm", "league"})
# SRX-5 / RS-14 (SR-6a + the Step 2 reserve): the desk reads the table's
# history, a court's corps in view, and the alarm. False = the shrug.
THE_DESK_READS_THE_TABLE = True
THE_DESK_PLACES_A_COURT = True
THE_DESK_READS_THE_ALARM = True
# SF-LB-3 (Score Finish Step 7b): the desk reads the next league — who would
# march and the price to keep each court out — off `coalition.league_forecast`
# (the alarm's answer names it too). False = the two kinds shrug.
THE_DESK_READS_THE_LEAGUE = True
def doctrine_flaw_kind() -> Optional[Dict]:
    """SFR-H14 (the seam): "whats the flaw in our doctrine" is the doctrine
    answer — it shrugged."""
    return {"kind": "doctrine_own", "subject": "", "subject_type": "board"}


# CRT-7 / AAR-17: the kinds the desk's war-question rule owns (the desk
# answers the war question).
_WAR_QUESTION_KINDS = frozenset({"wars", "allies", "safe", "truce_clock",
                                 "war_effort", "news"})


def _classify_how_to(kind: str, phrase: str, marshals: Iterable[str],
                     enemies: Iterable[str], regions: Iterable[str]) -> Optional[Dict]:
    """S14E-X72: "how do I find / take / stop <object>" -- claimed ONLY when
    the WHOLE object phrase is a name the board knows (the route kind's
    rule): a marshal for find (ours or the enemy's), a province for take, a
    marshal of ours for stop. "find peace", "take a loan", "stop the war" and
    a name no roster holds are not the desk's -- they keep the answers they
    had (the help table, the advisory)."""
    if kind == "how_take":
        found = _resolve(phrase, (), (), regions, kind="who_holds")
        subject_type = "region"
    elif kind == "how_find":
        found = _resolve(phrase, marshals, enemies, (), kind="where")
        subject_type = found[1] if found else ""
    else:
        found = _resolve(phrase, marshals, (), (), kind="where")
        subject_type = "marshal"
    if not found or _norm(phrase) not in _forms(found[0]):
        return None
    out = {"kind": kind, "subject": found[0], "subject_type": subject_type}
    if kind == "how_take":
        out["place"] = found[0]
    return out


def classify_board_question(text: str, marshals: Iterable[str] = (),
                            enemies: Iterable[str] = (),
                            regions: Iterable[str] = (),
                            nations: Iterable[str] = (),
                            bench: Iterable[str] = ()) -> Optional[Dict]:
    """The CX-2 board question in `text`, or None.

    Separate from `classify_question` so the five older kinds keep precedence
    on every phrasing they already own, and so a caller with no nation roster
    can still reach the subjectless kinds.
    """
    if not text:
        return None
    stripped = text.strip()
    for kind, pattern in _WIDE_KINDS:
        match = pattern.match(stripped)
        if not match:
            continue
        groups = match.groupdict()
        if kind == "alarm" and not THE_DESK_READS_THE_ALARM:
            continue
        if kind in ("league", "keep_out") and not _league_is_read():
            continue
        if kind in ("what_if_named", "what_if_odds"):
            weighed = _classify_the_weighed(groups, marshals, enemies, regions)
            if weighed is _NO_SUBSTITUTE:
                return None
            if weighed is None:
                continue
            return weighed
        if kind in _SUBJECTLESS_KINDS:
            return {"kind": kind, "subject": "", "subject_type": "board"}
        if kind == "doctrine_flaw":
            flaw = doctrine_flaw_kind()
            if flaw is None:
                continue
            return flaw
        if kind == "doctrine_own":
            return {"kind": kind, "subject": "", "subject_type": "board"}
        if kind == "doctrine_nation":
            nation = _resolve_nation(groups.get("name") or "", nations)
            if not nation:
                continue
            return {"kind": kind, "subject": nation, "subject_type": "nation",
                    "weaknesses": str(groups.get("what") or "").lower().startswith(("weak", "flaw"))}
        if kind == "safe":
            where = _resolve(groups.get("name") or "", (), (), regions,
                             kind="who_holds")
            if not where:
                continue
            return {"kind": kind, "subject": where[0], "subject_type": "region"}
        if kind == "road_home":
            phrase = next((groups.get(k) for k in ("who", "who2", "who3", "who4")
                           if groups.get(k)), "")
            if not phrase or re.fullmatch(
                    r"\s*(?:we|they|our\s+(?:corps|men|army|armies|troops|marshals)"
                    r"|the\s+(?:corps|men|army|troops))\s*", phrase, re.IGNORECASE):
                return {"kind": kind, "subject": "", "subject_type": "board"}
            found = _resolve(phrase, marshals, (), (), kind="road_home")
            if found is None:
                continue
            return {"kind": kind, "subject": found[0], "subject_type": "marshal"}
        if kind == "truce_terms":
            phrase = groups.get("name") or ""
            nation = _resolve_nation(phrase, nations) if phrase else None
            if phrase and not nation:
                continue
            return {"kind": kind, "subject": nation or "",
                    "subject_type": "nation" if nation else "board"}
        if kind == "truce_clock":
            phrase = next((groups.get(k) for k in ("name", "name2", "name3", "name4")
                           if groups.get(k)), "")
            nation = _resolve_nation(phrase, nations) if phrase else None
            if phrase and not nation:
                continue
            return {"kind": kind, "subject": nation or "",
                    "subject_type": "nation" if nation else "board"}
        if kind == "price":
            thing = _norm(groups.get("thing") or "")
            priced = _PRICEABLE.get(thing)
            if not priced:
                continue
            return {"kind": kind, "subject": priced, "subject_type": "price"}
        if kind == "demanded":
            if not THE_DESK_READS_THE_TABLE:
                continue
            phrase = groups.get("name") or groups.get("name2") or ""
            nation = _resolve_nation(phrase, nations)
            if not nation:
                continue
            return {"kind": kind, "subject": nation, "subject_type": "nation"}
        if kind == "where_nation":
            if not THE_DESK_PLACES_A_COURT:
                continue
            phrase = groups.get("name") or ""
            if _norm(phrase) in ("enemy", "enemies", "foe", "foes", "the enemy"):
                return {"kind": kind, "subject": "", "subject_type": "board"}
            nation = _resolve_nation(phrase, nations)
            if not nation:
                continue
            return {"kind": kind, "subject": nation, "subject_type": "nation"}
        if kind in _NATION_KINDS:
            nation = _resolve_nation(groups.get("name") or "", nations)
            if not nation:
                continue
            return {"kind": kind, "subject": nation, "subject_type": "nation"}
        if kind in ("how_find", "how_take", "how_stop"):
            how = _classify_how_to(kind, groups.get("name") or "", marshals,
                                   enemies, regions)
            if how is None:
                continue
            return how
        if kind == "reach":
            who = _resolve(groups.get("name") or groups.get("name2") or "",
                           marshals, (), (), kind="where")
            where = _resolve(groups.get("place") or "", (), (), regions,
                             kind="who_holds")
            if not who or not where:
                continue
            origin = _resolve(groups.get("origin") or "", (), (), regions,
                              kind="who_holds") if groups.get("origin") else None
            return {"kind": kind, "subject": who[0], "subject_type": "marshal",
                    "place": where[0], "origin": origin[0] if origin else ""}
        if kind == "route":
            # S14E-16: no marshal named — the province is the subject; a
            # place the board does not know is no route question (the
            # grammar section answers it).
            where = _resolve(groups.get("place") or "", (), (), regions,
                             kind="who_holds")
            # the WHOLE phrase is the province ("how do I get Ney to Vienna"
            # names a corps, and must not be read as a road to Vienna)
            if not where or _norm(groups.get("place") or "") not in _forms(where[0]):
                continue
            origin = _resolve(groups.get("origin") or "", (), (), regions,
                              kind="who_holds") if groups.get("origin") else None
            return {"kind": kind, "subject": where[0], "subject_type": "region",
                    "place": where[0], "origin": origin[0] if origin else "",
                    "origin_said": ("" if origin else
                                    str(groups.get("origin") or "").strip())}
        if kind == "what_if":
            foe = _resolve(groups.get("name") or "", (), enemies, (),
                           kind="where")
            if not foe:
                continue
            return {"kind": kind, "subject": foe[0], "subject_type": "enemy"}
        if kind == "can_build":
            place = groups.get("place")
            if place:
                where = _resolve(place, (), (), regions, kind="who_holds")
                if not where:
                    continue
                return {"kind": kind, "subject": where[0],
                        "subject_type": "region"}
            return {"kind": kind, "subject": "", "subject_type": "here"}
    points = classify_points_question(stripped)
    if points:
        return points
    # SF-CMD-1 W1 / CRT-9 "the state speaks first" (Oct 3, 2026): the second
    # table — every class the blind census found the desk shrugging. Sited
    # LAST so every older kind keeps precedence on the phrasings it owns.
    from backend.ai.state_desk import classify_state_question
    return classify_state_question(stripped, marshals=marshals, enemies=enemies,
                                   regions=regions, nations=nations, bench=bench)


# DDB-45 (Pre-Deploy S13b part 4): "how strong is Mack and where is Vienna"
# is TWO questions. Every classifier read a line as one: the how-many
# pattern captured "Mack and where is Vienna", found two names and stood
# aside, and the state desk then built `enemy_at` with the place Vienna —
# "No, Sire — Mack stands at Swabia, not Vienna". A line joining two
# questions with " and " + a question word is split, and each part is
# classified and answered on its own.
# DDB-X28 (found by DDB-45's sweep): "where is Mack and is he fortified?"
# answered the first and dropped the second in silence — a yes/no tail
# ("and is / are / does / can …") joins a second question too, and its
# pronoun is the first part's subject.
_COMPOUND_SPLIT_RE = re.compile(
    r"\s*,?\s+and\s+(?=(?:where|who|whom|whose|how|what|which|is|are|does|do"
    r"|did|can|could|will|would|has|have)\b)", re.IGNORECASE)
_PRONOUN_RE = re.compile(r"\b(he|him|she|her|they|them|it|his|their|its)\b",
                         re.IGNORECASE)


def split_compound_question(text: str) -> List[str]:
    """The questions a line joins (" and " + where / who / how / what /
    which, or a yes/no auxiliary), each as typed; a single question comes
    back alone."""
    parts = [p.strip(" ,;") for p in _COMPOUND_SPLIT_RE.split(text or "")]
    parts = [p for p in parts if p]
    return parts if len(parts) > 1 else [text]


def _name_the_pronoun(part: str, previous: Optional[Dict]) -> str:
    """DDB-X28: "… and is he fortified" — the pronoun is the previous part's
    subject (a marshal, a foe, a province, a court); otherwise the part is
    left as typed."""
    subject = str((previous or {}).get("subject") or "")
    if not subject or (previous or {}).get("subject_type") not in (
            "marshal", "enemy", "region", "nation"):
        return part
    name = _display(subject)

    def _swap(match) -> str:
        word = match.group(1).lower()
        return name + "'s" if word in ("his", "their", "its") else name
    return _PRONOUN_RE.sub(_swap, part, count=1)


def classify_compound_question(text: str, marshals: Iterable[str] = (),
                               enemies: Iterable[str] = (),
                               regions: Iterable[str] = (),
                               nations: Iterable[str] = (),
                               bench: Iterable[str] = ()) -> Optional[Dict]:
    """DDB-45: the `compound` question — one entry per part, each classified
    as the line alone would be (the five fact kinds first, then the board's);
    a part neither desk can take is carried as `unanswered` with its words.
    None when the line is one question, or when no part can be answered (the
    caller's own road then answers the line)."""
    parts = split_compound_question(text)
    if len(parts) < 2:
        return None
    marshals, enemies, regions = list(marshals), list(enemies), list(regions)
    nations, bench = list(nations), list(bench)
    out: List[Dict] = []
    for part in parts:
        part = _name_the_pronoun(part, out[-1] if out else None)
        q = classify_question(part, marshals=marshals, enemies=enemies,
                              regions=regions)
        if q is None:
            q = classify_board_question(part, marshals=marshals,
                                        enemies=enemies, regions=regions,
                                        nations=nations, bench=bench)
        out.append(q or {"kind": "unanswered", "subject": "",
                         "subject_type": "none", "asked": part})
    if all(p.get("kind") == "unanswered" for p in out):
        return None
    return {"kind": "compound",
            "subject": " / ".join(str(p.get("subject") or p.get("asked") or "")
                                  for p in out),
            "subject_type": "compound", "parts": out, "asked": text}


def _classify_the_weighed(groups, marshals, enemies, regions):
    """F2: the what-if's subject and object. The subject is the corps the
    question NAMES (a name the desk cannot place ends the classification —
    `_NO_SUBSTITUTE` — rather than let the older entry weigh the nearest
    corps in his stead); the object is a foreign commander, else a province."""
    who = next((groups.get(k) for k in ("who", "who2", "who3") if groups.get(k)), "")
    who = (who or "").strip()
    marshal, foreign = "", False
    if who and _norm(who) not in _THE_ASKER:
        hit = _resolve(who, marshals, enemies, (), kind="where")
        if not hit:
            return _NO_SUBSTITUTE
        marshal, foreign = hit[0], hit[1] != "marshal"
    phrase = groups.get("name") or ""
    foe = _resolve(phrase, (), enemies, (), kind="where")
    if foe:
        return {"kind": "what_if", "subject": foe[0], "subject_type": "enemy",
                "marshal": marshal, "marshal_foreign": foreign}
    where = _resolve(phrase, (), (), regions, kind="who_holds")
    if where:
        return {"kind": "what_if", "subject": where[0],
                "subject_type": "region", "marshal": marshal,
                "marshal_foreign": foreign}
    return None


def _demonym_forms(nation: str) -> List[str]:
    """RS-14: "russian" / "russians" / "the russians" for Russia — the ONE
    adjective table (`display_names.nation_adjective`), pluralised."""
    from backend.display_names import nation_adjective
    adjective = _norm(nation_adjective(nation))
    if not adjective or adjective == _norm(nation):
        return []
    plural = adjective + ("es" if adjective.endswith(("s", "sh", "ch")) else "s")
    return [adjective, plural]


def _resolve_nation(phrase: str, nations: Iterable[str]) -> Optional[str]:
    """A court name, matched whole. Never a guess: two candidates or none
    returns None, exactly as `_resolve` does for the other rosters. RS-14:
    the court's demonym counts as a form ("the Russians" is Russia)."""
    want = _norm(phrase)
    if not want:
        return None
    nations = list(nations)
    for nation in nations:
        if want in _forms(nation) or want in _demonym_forms(nation):
            return nation
    hits = [n for n in nations
            if any(f and re.search(r"(?:^|\s)" + re.escape(f) + r"(?:\s|$)",
                                   want)
                   for f in (_forms(n) + _demonym_forms(n)))]
    return hits[0] if len(hits) == 1 else None


# ── the executor-side half of the board desk ──────────────────────────────
# Each arm reads the seam the MECHANIC reads. Where a figure is quoted it is
# the figure that would be charged, because it comes from the same pricer;
# where a judgement is offered it is the executor's own predicate, because the
# counsel that proposes an order must never propose one the order would be
# refused on.


def _money(value) -> str:
    return f"{int(value or 0):,}"


# DESK-5: how each signed Net component reads in a sentence. Keyed on
# `ledger.NET_GOLD_COMPONENTS`, so a component added to the ledger without a
# label here still prints (as its key), and the sum still holds.
_NET_LABELS = {
    "income": "the provinces", "trade_income": "trade",
    "admin_bonus": "the administration", "treaty_gold": "treaty gold",
    "vassal_tribute": "vassal tribute", "settlement_gold": "settlement gold",
    "requisitions": "requisitions", "overseas": "overseas trade",
    "occupation": "occupation", "contributions": "contributions of war",
    "state_charges": "the Charges of Empire", "dotation_skim": "the dotations",
    "rente_cost": "the rentes", "laws": "the laws",
    "subsidies": "the subsidies",
    "continental_system": "the Continental System",
    "infrastructure": "infrastructure",
    "blockade": "the blockade", "admiralty": "the Admiralty",
    "upkeep_base": "the army",
    "upkeep_surcharge": "the surcharge above the force limit",
}


def _answer_treasury(world, player: str) -> Optional[str]:
    from backend.game_logic.ledger import _build_economy
    economy = _build_economy(world, player) or {}
    treasury = int(economy.get("treasury") or 0)
    income = int(economy.get("income") or 0)
    net = int(economy.get("net") or 0)
    trade = int(economy.get("trade_income") or 0)
    upkeep = int(economy.get("upkeep") or 0)
    sign = "+" if net >= 0 else ""
    pointer = surface_pointer("economy")
    # DESK-5: the sentence is the ledger's own identity — every non-zero
    # signed component, in and out, so the figures named SUM to the Net
    # stated (measured before: 3,400 + 350 − 2,630 = 1,120 against a printed
    # Net of +1,842; the administration, the tribute, the blockade and the
    # Admiralty had been left out of the sentence and in the sum).
    from backend.game_logic.ledger import NET_GOLD_COMPONENTS
    credits, debits = [], []
    for key, direction in NET_GOLD_COMPONENTS.items():
        signed = int(direction) * int(economy.get(key) or 0)
        if signed == 0:
            continue
        label = _NET_LABELS.get(key, key.replace("_", " "))
        (credits if signed > 0 else debits).append((abs(signed), label))
    credits.sort(key=lambda pair: -pair[0])
    debits.sort(key=lambda pair: -pair[0])
    parts = [f"The treasury holds {_money(treasury)} gold, Sire."]
    if credits:
        parts.append("In: " + ", ".join(f"{label} {_money(v)}" for v, label in credits) + ".")
    if debits:
        parts.append("Out: " + ", ".join(f"{label} {_money(v)}" for v, label in debits) + ".")
    parts.append(f"Net {sign}{_money(net)} a turn.")
    line = " ".join(parts)
    return f"{line} The full account is in {pointer}." if pointer else line


def _join(names: List[str]) -> str:
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _banner_rows(world):
    """The war banner's own rows (`war_status.build_active_wars`) — the ONE
    source the HUD reads, so the desk cannot disagree with it. `(rows,
    coalition)`; empty on any failure (the desk must never break)."""
    try:
        from backend.game_logic.war_status import build_active_wars
        data = build_active_wars(world) or {}
    except Exception as exc:
        report(exc, "question_desk._banner_rows: import backend.game_logic.war_status")
        return [], None
    return list(data.get("wars") or []), data.get("coalition")


def _row_courts(world, row) -> List[str]:
    opponents = [str(o) for o in (row.get("opponents") or []) if o]
    if not opponents and row.get("opponent"):
        opponents = [str(row.get("opponent"))]
    return [_court(world, o) for o in opponents]


def _row_name(world, row, coalition) -> str:
    """How the banner names a war: the coalition, with its members, where the
    row is the leader's collapsed coalition row; the court otherwise."""
    courts = _row_courts(world, row)
    if row.get("in_coalition") and row.get("is_coalition_leader") and len(courts) > 1:
        name = str((coalition or {}).get("name") or "the coalition")
        if not name.lower().startswith("the "):
            name = f"the {name}"
        return f"{name} ({_join(courts)})"
    return _join(courts) or _court(world, str(row.get("opponent") or ""))


def _score_word(score: int) -> str:
    return ("winning" if score > 20 else
            "losing" if score < -20 else "evenly matched")


def _answer_winning(world, player: str) -> Optional[str]:
    """The war score, from the war banner's own rows (DESK-7) — the same
    `build_active_wars` the HUD renders, coalition collapsed to ONE war-level
    score exactly as the banner shows it, and a court with no marshal on the
    board still named. Lever down: the pre-CRT-7 list, built from the courts
    with marshals on the board through `get_war_score_for`."""
    from backend.game_logic.diplomacy import get_war_score_for
    pointer = surface_pointer("war")
    tail = f" The breakdown is on {pointer}." if pointer else ""
    rows, coalition = _banner_rows(world)
    wars = [r for r in rows if str(r.get("status") or "war") == "war"]
    truces = [r for r in rows if str(r.get("status") or "") == "armistice"]
    # Row FUN, Session FUN-3 (the review, lane 3): "how are we doing?" also
    # says the desk's turn-44 board — "" on a world with no ladder.
    board = _board_words(world)
    if not wars and not truces:
        return (f"We are at war with no one, Sire.{board} "
                f"{CABINET_LINE_FOR_DESK}")
    parts = []
    for row in wars:
        score = int(row.get("war_score") or 0)
        parts.append(f"{_row_name(world, row, coalition)} {score:+d} "
                     f"({_score_word(score)})")
    text = ("War score, Sire — " + "; ".join(parts) + "." if parts
            else "No war is being fought today, Sire.")
    if truces:
        text += (" Under truce: "
                 + _join([_row_name(world, r, coalition) for r in truces]) + ".")
    return text + board + tail


def _board_words(world) -> str:
    """Row FUN, Session FUN-3: " If judged today: an empire contested (0
    points; ascendant at 2) — history judges at turn 44." — the desk's board;
    "" on a world with no ladder."""
    try:
        from backend.game_logic import game_end, goal_ladder
        board = goal_ladder.score(world)
        if not board:
            return ""
        if board.get("head") == "IF JUDGED TODAY":
            vt = game_end.verdict_turn(world)
            return f" If judged today: {board['line']} — history judges at turn {int(vt or 0)}."
        return f" History's verdict: {board['line']}."
    except Exception as exc:
        from backend.errors import report
        report(exc, "question_desk._board_words: goal_ladder.score")
        return ""


def _answer_at_war(world, player: str, nation: str) -> Optional[str]:
    from backend.display_names import STATE_DISPLAY
    state = world.get_diplomatic_state(player, nation)
    shown = STATE_DISPLAY.get(state, str(state).replace("_", " ").title())
    court = _court(world, nation)
    if state == "WAR":
        from backend.game_logic.diplomacy import get_war_score_for
        score = int(get_war_score_for(world, player, nation) or 0)
        return (f"Yes, Sire — we are at war with {court}. "
                f"The war score stands at {score:+d}.")
    return f"No, Sire. France and {court} stand at {shown}."


def _answer_wants(world, nation: str) -> Optional[str]:
    """The court's OWN active design, from the agenda deck — the same view
    the war room and the settlement scorer read (NA-1)."""
    from backend.game_logic.agendas import get_active_agenda
    court = _court(world, nation)
    view = get_active_agenda(nation, world)
    if view is None:
        return (f"{_cap(court)} pursues no design we can name, Sire — she plays for "
                f"survival and advantage as they come.")
    regions = ", ".join(view.regions) if getattr(view, "regions", None) else ""
    line = f"{_cap(court)} pursues {view.title}, Sire. {view.blurb}"
    if regions:
        line += f" The provinces in question: {regions}."
    pointer = surface_pointer("courts")
    return f"{line} Every court's design is listed in {pointer}." if pointer else line


def _letters_from(world, court: str) -> List[Dict]:
    """SRX-5: the court's letters on the desk — the active dialogue and
    the mailbox queue (the letter-book) — newest first."""
    manager = getattr(world, "dialogue_manager", None)
    if manager is None:
        return []
    rows = []
    current = getattr(manager, "_current", None)
    for d in ([current] if current else []) + list(getattr(manager, "_queue", []) or []):
        if not isinstance(d, dict):
            continue
        ctx = d.get("context") or {}
        source = str(d.get("proposer_nation") or d.get("target_nation")
                     or ctx.get("source_nation") or ctx.get("source") or "")
        if source != court:
            continue
        rows.append(d)
    rows.sort(key=lambda d: -int(d.get("turn_created", 0) or 0))
    return rows


def _letter_terms_lines(world, letter: Dict, court: str) -> List[str]:
    dtype = str(letter.get("type") or letter.get("dialogue_type") or "")
    if dtype == "incoming_settlement_offer":
        summary = [str(s) for s in (letter.get("terms_summary") or []) if s]
        if summary:
            return summary
        from backend.game_logic.settlement_presentation import _term_display
        return [_term_display(t) for t in (letter.get("settlement_terms") or [])
                if isinstance(t, dict)]
    ctx = letter.get("context") or {}
    terms = ctx.get("counter_terms") or ctx.get("proposal") or ctx.get("terms") or {}
    ptype = str(ctx.get("proposal_type") or letter.get("proposal_type")
                or (terms.get("type") if isinstance(terms, dict) else "") or "")
    # S14G-X107 (Pre-Deploy S14h part 2, October 26, 2026): a COUNTER letter
    # (the context holds the draft it answers beside the court's counter) was
    # read through `format_terms_for_display` unmarked - "what did Bavaria
    # ask?" listed "You pay Bavaria 142 gold; You pay Bavaria 100 gold" with
    # nothing marked new, the exact lines the popup marks ("Added by Bavaria:
    # you pay 100 gold more (242 at the signing)"). The desk reads the counter
    # through the popup's own diff (`counter_offer_clause_lines`), so the
    # struck, added and kept terms read the same on both.
    counter = ctx.get("counter_terms")
    original = ctx.get("original_proposal")
    if isinstance(counter, dict) and counter and isinstance(original, dict) and original:
        from backend.display_names import counter_offer_clause_lines
        from backend.game_logic.formations import formed_display_name
        player = str(getattr(world, "player_nation", "") or "")
        return [str(line) for line in counter_offer_clause_lines(
            original, counter, viewer=player, proposer=court, target=player,
            name_of=lambda n, _w=world: formed_display_name(_w, n))]
    if isinstance(terms, dict) and terms:
        from backend.display_names import format_terms_for_display
        return [str(line) for line in format_terms_for_display(terms, ptype, court)]
    from backend.display_names import proposal_display_name
    return [proposal_display_name(ptype)] if ptype else []


def _answer_demanded(world, player: str, court_tag: str) -> str:
    """SRX-5: what the court last asked of us — its letter on the desk,
    its Congress answer, or the log's record of a letter since answered.
    Diplomacy has no fog; the desk says so when there was none."""
    court = _court(world, court_tag)
    letters = _letters_from(world, court_tag)
    if letters:
        letter = letters[0]
        turn = int(letter.get("turn_created", 0) or 0)
        dtype = str(letter.get("type") or letter.get("dialogue_type") or "")
        lines = _letter_terms_lines(world, letter, court_tag)
        what = ("a settlement" if dtype == "incoming_settlement_offer"
                else "a proposal")
        when = f" on turn {turn}" if turn else ""
        terms = "; ".join(lines) if lines else "terms the letter does not state"
        more = (f" {len(letters) - 1} older letter{'s' if len(letters) > 2 else ''} "
                f"of {_possessive(court)} also wait{'s' if len(letters) == 2 else ''} in the mailbox."
                if len(letters) > 1 else "")
        return (f"{_cap(_possessive(court))} envoy brought {what}{when}, Sire — it asks: {terms}. "
                f"The letter waits in the mailbox.{more}")
    from backend.game_logic import congress as _congress
    record = _congress.record(world) or {}
    answers = record.get("answers") or {}
    if court_tag in answers and record.get("status"):
        row = dict(answers.get(court_tag) or {})
        stance = str(row.get("stance") or "")
        price = str(_congress.price(world, court_tag, row).get("text") or "")
        sitting = "while the Congress sits" if _congress.sitting(world) else "at the last Congress"
        if price:
            return (f"At the table {sitting}, {court} {stance.lower()}, Sire — "
                    f"its price: {price}.")
        return f"At the table {sitting}, {court} {stance.lower()}, Sire."
    for event in reversed(list(getattr(world, "event_log", []) or [])):
        if not isinstance(event, dict):
            continue
        etype = str(event.get("type") or "")
        if etype == "proposal_arrived" and str(event.get("source") or "") == court_tag:
            from backend.display_names import proposal_display_name
            what = proposal_display_name(str(event.get("proposal_type") or "")) or "a proposal"
            return (f"{_cap(_possessive(court))} last letter came on turn {int(event.get('turn', 0) or 0)}, "
                    f"Sire — {what.lower() if what[:1].isupper() else what}; it has "
                    f"been answered and its terms are no longer on the desk.")
    return f"No letter from {court} has reached the desk, Sire — nothing was demanded."


def _answer_where_nation(world, player: str, court_tag: str) -> str:
    """RS-14: a court's corps in view, each where the fog places it; the
    last report of those out of view; "no word" when there is none."""
    from backend.models.intel import FULL, get_strength_band
    courts = ([court_tag] if court_tag
              else sorted(world.get_nations_at_war_with(player) or []))
    if not courts:
        return "We are at war with no one, Sire — there is no enemy to place."
    # Row FUN, FUN-6 (S16-7): the MAP's rule — a foreign corps is drawn where
    # its province reads PARTIAL or better, at war with us or not (`in_sight`).
    # `get_visible_enemies` holds only the courts at war, so an ally's corps
    # the map draws was "last reported" here.
    from backend.game_logic.intel_surfaces import in_sight
    visible = {m.name: m for m in world.marshals.values() if in_sight(world, player, m)}
    parts: List[str] = []
    for tag in courts:
        court = _court(world, tag)
        corps = sorted((m for m in world.marshals.values()
                        if m.nation == tag and int(getattr(m, "strength", 0) or 0) > 0
                        and not getattr(m, "captured_by", "")),
                       key=lambda m: m.name)
        if not corps:
            parts.append(f"{court} fields no corps we know of")
            continue
        seen, unseen = [], []
        for m in corps:
            if m.name in visible:
                intel = world.get_region_intel(m.location)
                if intel.visibility == FULL:
                    seen.append(f"{_display(m.name)} at {m.location} "
                                f"({int(m.strength):,} men, confirmed)")
                else:
                    seen.append(f"{_display(m.name)} at {m.location} "
                                f"({get_strength_band(int(m.strength))})")
            else:
                last = _last_report_of(world, m.name)
                if last:
                    region_name, ago = last
                    when = "this turn" if ago <= 0 else f"{ago} turn{'s' if ago != 1 else ''} ago"
                    unseen.append(f"{_display(m.name)} last reported at {region_name}, {when}")
                else:
                    unseen.append(f"no word of {_display(m.name)}")
        clause = f"{court}: " + "; ".join(seen + unseen)
        parts.append(clause)
    return ("Sire — " + ". ".join(parts[:1] + [_cap(p) for p in parts[1:]]) + "."
            + (_fleet_clause(world, player, court_tag) if court_tag else ""))


def _fleet_clause(world, player: str, tag: str) -> str:
    """Row FUN, S16 (December 15, 2026): a court's strength is its fleet too.
    "how strong is Britain" and "where is the British fleet" were answered "no
    word of Moore; no word of Shrapnel" — her two corps, and not a word of the
    hundred ships that close four straits. The sentence is the fleet's own
    hover (`seas.fleet_counts_line`), which the map shows for every court's
    fleet: nothing here is behind the fog."""
    from backend.game_logic import naval, seas
    rec = naval.get_fleet(world, tag)
    if not rec or int(rec.get("ships", 0) or 0) <= 0:
        return ""
    label = seas._fleet_words(tag)
    return f" At sea, {label} — {seas.fleet_counts_line(world, tag, rec, player=player)}"


def _league_is_read() -> bool:
    from backend.game_logic import coalition as C
    return bool(THE_DESK_READS_THE_LEAGUE and C.THE_LEAGUE_IS_SEEN)


def _answer_league(world, player: str) -> str:
    """SF-LB-3: who would march against us, when the courts consult, the
    great powers' rows and the cheapest order that keeps one out — the
    league's ONE reader (`coalition.league_forecast`)."""
    from backend.game_logic import coalition as C
    line = C.league_summary_line(world)
    if getattr(world, "active_coalition", None):
        head = "Sire — a league stands against us already; the war is its answer."
    else:
        head = f"Sire — {line}" if line else "Sire — no court would join a league against us today."
    rows = [r for r in C.league_rows(world)
            if r["status"] in (C.LEAGUE_JOINS, C.LEAGUE_REFUSES, C.LEAGUE_BOUND,
                               C.LEAGUE_TRUCE)]
    majors = [r for r in rows if r.get("major")]
    for r in majors[:4]:
        head += f" {r['text']}"
    lesser = len(rows) - len(majors)
    if lesser:
        from backend.display_names import plural
        head += f" And {plural(lesser, 'lesser court')} besides."
    cheapest = C.league_cheapest_keep_out(world)
    if cheapest:
        head += f" {cheapest['order_text']}"
    pointer = surface_pointer("balance") or surface_pointer("courts")
    if pointer and rows:
        head += f" The whole table is on {pointer}."
    return head


def _answer_keep_out(world, player: str, nation: str) -> str:
    """SF-LB-3: "what keeps Austria out?" — her row in the league's table,
    and the orders that pay its price, each one the verb's own."""
    from backend.game_logic import coalition as C
    from backend.game_logic.formations import formed_display_name
    name = formed_display_name(world, nation)
    if nation in (getattr(world, "vassals", {}) or {}):
        return (f"Sire — {name} is a client; a client does not join a league "
                f"against its lord while it stands loyal.")
    forecast = C.league_forecast(world)
    row = next((r for r in forecast.get("courts") or [] if r["nation"] == nation), None)
    if row is None:
        return f"Sire — {name} is no court that could join a league against us."
    text = f"Sire — {C.league_row_text(world, row, forecast)}"
    if row.get("status") == C.LEAGUE_JOINS and not row.get("out_of_time"):
        # DDB-X8 (S13b): the Cabinet's rows, never typed lines the door
        # refuses ('improve relations with Austria', 'buy off Austria').
        orders = []
        if row.get("road") is not None:
            orders.append(f"F1 → {name} → Improve Relations")
        if row.get("buyoff") is not None and not row.get("buyoff_refusal"):
            orders.append(f"F1 → {name} → Buy Off Their Design")
        if orders:
            text += " In the Cabinet: " + " or ".join(orders) + "."
    return text


def _answer_alarm(world, player: str) -> str:
    """RS-14: Europe's alarm — the gauge every surface shows, its tier,
    this turn's sources, the next tick's forecast, and the screen it lives
    on (the Diplomatic Ledger's Balance of Europe tab)."""
    from backend.game_logic import coalition as C
    level = int(C.displayed_threat(world))
    formed = bool(getattr(world, "active_coalition", None))
    tier = C.get_threat_tier(level, coalition_formed=formed)
    head = f"Europe's alarm stands at {level} — {tier}, Sire."
    sources = []
    try:
        from backend.game_logic.diplomatic_ledger import _threat_source_label
        for s in getattr(world, "threat_sources_this_turn", None) or []:
            if not isinstance(s, dict) or s.get("target", player) != player:
                continue
            amount = int(s.get("amount") or 0)
            label = _threat_source_label(world, str(s.get("source") or ""))
            if label and amount:
                sources.append(f"{label} ({'+' if amount > 0 else ''}{amount})")
    except Exception as exc:
        report(exc, "question_desk._answer_alarm: import backend.game_logic.diplomatic_ledger")
        sources = []
    if sources:
        head += f" This turn it is fed by {', '.join(sources[:4])}."
    try:
        forecast = C.forecast_alarm_tick(world)
        nxt = int(forecast.get("next", level))
        if nxt != level:
            head += f" The next tick reads {nxt}."
    except Exception as exc:
        report(exc, "question_desk._answer_alarm: C.forecast_alarm_tick")
    if formed:
        head += " A coalition stands against us already."
    elif _league_is_read():
        # SF-LB-3: the alarm's own consequence — the league it is building.
        _line = C.league_summary_line(world)
        if _line:
            head += f" {_line}"
    pointer = surface_pointer("balance") or surface_pointer("courts")
    if pointer:
        head += f" The whole account is on {pointer}."
    return head


def _answer_reach(world, player: str, marshal_name: str,
                  place: str) -> Optional[str]:
    """Can he get there, and how long — asked of `find_path` with the
    MOVEMENT LAW applied (`passable_for`), so the answer is the road he would
    actually be allowed to walk rather than the one the map draws."""
    marshal = world.get_marshal(marshal_name)
    if marshal is None or marshal.nation != player:
        return None
    shown = _display(marshal_name)
    if marshal.location == place:
        return f"{shown} already stands at {place}, Sire."
    import backend.commands.strategic as _road
    return _answer_reach_by_the_march(world, player, marshal, shown, place)


def _answer_reach_by_the_march(world, player: str, marshal, shown: str,
                               place: str) -> str:
    """SR-2e CRT-4 (DESK-3 + DESK-10): the reach answer IS the march's.
    Yes exactly when `<marshal>, march to <place>` would be taken — the same
    state gates, the same road reader and its refusal in its own words — and
    the turn count is the march's own clock (`march_turns`): the order takes
    the first `range` provinces, the issuing turn's tick is skipped, then
    `range` a turn. A visible enemy standing on the road is named (the march
    is taken, and meets him)."""
    import backend.commands.strategic as _road
    from backend.display_names import plural
    road, refusal, _kind = _road.march_road(world, marshal, place, "MOVE_TO")
    if refusal is not None:
        said = str(refusal.get("message") or "the march is refused.")
        said = said[:1].lower() + said[1:]
        return (f"No — {said}" if "Sire" in said else f"No, Sire — {said}")
    road = list(road or [])
    turns = _road.march_turns(len(road), getattr(marshal, 'movement_range', 1))
    route = " -> ".join([marshal.location] + road)
    if turns == 0:
        when = "this very turn — the march arrives on the order"
    else:
        when = f"in {plural(turns, 'turn')}"
    answer = f"Yes, Sire — {shown} can reach {place} from {marshal.location} {when}: {route}."
    # CC-2: the same foe-on-road scan the March here quote reads.
    from backend.commands.order_quotes import visible_foe_on_road
    foe = visible_foe_on_road(world, player, road)
    if foe is not None:
        answer += (f" {_display(foe[0].name)} stands on the road at "
                   f"{foe[1]} — the march will meet him there.")
    # S14E-22 / S14E-X67 (the sweep): the quote's two riders — the detour
    # round a road the diplomacy shuts, and the campaign pay the stop draws —
    # so "can he reach it" says what the march would.
    from backend.commands.movement_executor import campaign_pay_line, front_line
    detour = _road.march_detour_reading(world, marshal, place, road)
    if detour is not None:
        answer += " " + _road.march_detour_sentence(place, detour)
    pay = campaign_pay_line(world, marshal, place)
    if pay:
        answer += " " + pay
    # S14G-X29 (Pre-Deploy S14h part 1, October 26, 2026): and the front the
    # stop is, if a truce of ours leaves the ally's war on that soil - the
    # march's own sentence (`movement_executor.front_line`), so "can he reach
    # it" says what the march would. No new seam.
    front = front_line(world, marshal, place)
    if front:
        answer += " " + front
    state = _road.march_state_refusal(world, marshal)
    if state:
        answer = (f"Not today, Sire — {state} "
                  + answer.replace("Yes, Sire — ", "Once he can: ", 1))
    return answer


def _answer_route(world, player: str, place: str, origin: str = "",
                  origin_said: str = "") -> Optional[str]:
    """S14E-16: "how do I get to Vienna?" — the question names no marshal, so
    the corps with the shortest road the march law allows answers it
    (`nearest_lawful_marcher`, the same pick the take-verbs make), through
    the SAME reach answer a named corps would get, and the order that takes
    the road is quoted. A place no corps can march to is refused in the
    march's own words; a "from <province>" the question names is honoured
    (the corps standing there walks it) or said not to be ours."""
    import backend.commands.strategic as _road
    if world.get_region(place) is None:
        return None
    marshal, road, refusal = _road.nearest_lawful_marcher(world, place)
    lead = ""
    if origin_said and not origin:
        lead = (f"Our maps hold no province called {origin_said}, Sire — "
                f"reckoned from the nearest corps: ")
    if origin:
        walkers = []
        for m in world.get_player_marshals():
            if (m.location != origin or m.location == place
                    or getattr(m, "captured_by", "")
                    or int(getattr(m, "strength", 0) or 0) <= 0):
                continue
            m_road, _refused, _kind = _road.march_road(world, m, place, "MOVE_TO")
            if m_road is not None:
                walkers.append((len(m_road), m.name, m))
        if walkers:
            marshal = min(walkers, key=lambda w: (w[0], w[1]))[2]
        else:
            lead = (f"No corps of ours can set out from {origin}, Sire — "
                    f"reckoned from the nearest: ")
    if marshal is None:
        if any(m.location == place and int(getattr(m, "strength", 0) or 0) > 0
               for m in world.get_player_marshals()):
            return f"A corps of ours already stands at {place}, Sire — there is no road to take."
        said = str((refusal or {}).get("message") or "no corps of ours has a road to it.")
        said = said[:1].lower() + said[1:]
        return (f"No — {said}" if "Sire" in said else f"No, Sire — {said}")
    shown = _display(marshal.name)
    body = _answer_reach_by_the_march(world, player, marshal, shown, place)
    return f"{lead}{body} The order is '{shown}, march to {place}'."


def _answer_how_take(world, player: str, place: str) -> Optional[str]:
    """S14E-X72: "how do I take Vienna?" -- the march-and-attack the manual
    teaches ("then attack", paid once), through the corps with the shortest
    lawful road (`nearest_lawful_marcher`, the route answer's own pick), and
    the free preview beside the attack (`attack_preview_hint`, the TODAY
    list's sentence). Our own soil is said ours; a court we are not at war
    with is the Cabinet's door, not an order."""
    import backend.commands.strategic as _road
    region = world.get_region(place)
    if region is None:
        return None
    holder = region.controller
    if holder == player:
        return f"{place} is already ours, Sire."
    if holder and not world.is_at_war(player, holder):
        return (f"{place} is held by {_court(world, holder)}, with whom we are not at "
                f"war, Sire — a province cannot be taken from a court at peace until "
                f"war is declared (press F1 for the Cabinet).")
    marshal, _path, refusal = _road.nearest_lawful_marcher(world, place)
    if marshal is None:
        said = str((refusal or {}).get("message") or "no corps of ours has a road to it.")
        said = said[:1].lower() + said[1:]
        return (f"No — {said}" if "Sire" in said else f"No, Sire — {said}")
    from backend.game_logic.dispatch import attack_preview_hint
    shown = _display(marshal.name)
    return (f"To take {place}, Sire, send a corps against it — {shown} has the "
            f"shortest road. '{shown}, march to {place} then attack' marches him "
            f"there and fights on arrival (paid once); '{shown}, attack {place}' "
            f"does it once he stands within reach of it. "
            f"{attack_preview_hint([f'{shown}, attack {place}'])}")


def _answer_how_find(world, player: str, name: str) -> Optional[str]:
    """S14E-X72: "how do I find Mack?" -- the where-answer (fog-honest: the
    desk's `_answer_enemy`, nothing the player could not ask "where is Mack"
    and be told), and, for an enemy short of FULL sight, the scout that would
    look: the corps nearest the province the answer names, within its reach."""
    seen = answer_question(world, {"kind": "where", "subject": name,
                                   "subject_type": "marshal"})
    man = world.get_marshal(name)
    if (seen is None or man is None or man.nation == player
            or getattr(man, "captured_by", "")):
        return seen
    from backend.models.intel import FULL, PARTIAL
    intel = world.get_region_intel(man.location)
    if intel.visibility == FULL:
        return seen                     # confirmed: nothing more a scout could show
    import backend.commands.strategic as _road
    from backend.commands.movement_executor import scout_range
    in_sight = bool(intel.visibility_at_least(PARTIAL))
    last = _last_report_of(world, name)
    # the province the answer ALREADY names: where he stands when we see him,
    # else where he was last reported (nothing is read that "where is" hides)
    place = man.location if in_sight else (last[0] if last else "")
    scout = None
    if place and world.get_region(place) is not None:
        scout = _road.nearest_lawful_marcher(world, place)[0]
    if scout is None:
        scout = next((m for m in world.get_player_marshals()
                      if int(getattr(m, "strength", 0) or 0) > 0
                      and not getattr(m, "captured_by", "")
                      and not getattr(m, "administrative", False)
                      and not getattr(m, "is_sovereign", False)), None)
    if scout is None:
        return seen
    shown = _display(scout.name)
    reach = int(scout_range(scout))
    if place and world.get_distance(scout.location, place) <= reach:
        order = f"'{shown}, scout {place}'"
    else:
        order = f"'{shown}, scout <a province within {reach} of him>'"
    lead = "To see more of him" if in_sight else "To look for him"
    return (f"{seen} {lead}, send a corps to scout the ground: {order} "
            f"shows what stands there.")


def _answer_how_stop(world, player: str, name: str) -> Optional[str]:
    """S14E-X72: "how do I stop Ney?" -- the cancel the game prints
    ("'Ney, cancel' recalls him", S14E-32), named for the order he is under;
    a man under none has nothing to recall."""
    shown = _display(name)
    marshal = world.get_marshal(name)
    if marshal is None or marshal.nation != player or getattr(marshal, "captured_by", ""):
        return f"{shown} leads no corps of ours in the field, Sire — there is nothing to stop."
    order = getattr(marshal, "strategic_order", None)
    if order is not None:
        phrase = _order_phrase(order)
        return (f"{shown} is {phrase[:1].lower()}{phrase[1:]} '{shown}, cancel' "
                f"recalls him (1 action).")
    return (f"{shown} is under no standing march or hold, Sire, so there is "
            f"nothing to recall; '{shown}, cancel' recalls a march or a hold "
            f"once he has one (1 action).")


def _answer_what_if(world, player: str, enemy_name: str,
                    marshal_name: str = "",
                    marshal_foreign: bool = False) -> Optional[str]:
    """The muster preview the ATTACK itself would print, without the attack.

    `_build_muster_preview` is the W6-4 source: who will march, who will not,
    and the odds band, fog-legal. Answering the question with the same object
    the order uses is the whole point — the player is told exactly what he
    would be told a moment later, and nothing is spent to learn it.
    """
    enemy = world.get_marshal(enemy_name)
    if enemy is None or enemy.nation == player:
        return None
    shown = _display(enemy_name)
    court = _court(world, enemy.nation)
    # DESK-1 (CRT-7): fog FIRST. The answer names a cell only where the
    # player has intelligence on it — the same rule `_answer_enemy` keeps
    # for "where is Kutuzov". A prisoner is answered by the prisoners'
    # module, which names the cell only where it is in view.
    from backend.models.intel import PARTIAL
    if getattr(enemy, "captured_by", ""):
        from backend.commands.prisoners import prisoner_refusal
        refusal = prisoner_refusal(world, enemy, player) or {}
        return (str(refusal.get("message") or
                    f"{shown} leads no army, Sire.")
                + " There is no battle to weigh.")
    if not world.get_region_intel(enemy.location).visibility_at_least(PARTIAL):
        # RR6-X6 (RR6-X3's sweep): out of sight is not "no word" when the
        # player HAS a sighting — the where-desk and the order both name it.
        last = _last_report_of(world, enemy.name)
        if last:
            region_name, ago = last
            when = "this turn" if ago <= 0 else f"{ago} turn{'s' if ago != 1 else ''} ago"
            return (f"{shown} was last reported at {region_name}, {when}, Sire — "
                    f"he is out of sight, and there is no battle to weigh. "
                    f"Scout for him to weigh one.")
        return (f"We have no word of {shown}'s whereabouts, Sire — there "
                f"is no battle to weigh. Scout for him before naming him.")
    candidates = []
    for marshal in world.get_player_marshals():
        if int(getattr(marshal, "strength", 0) or 0) <= 0:
            continue
        if getattr(marshal, "captured_by", "") or getattr(marshal, "administrative", False):
            continue
        if marshal.location == enemy.location:
            candidates.insert(0, marshal)
            continue
        region = world.get_region(marshal.location)
        if region is not None and enemy.location in (
                getattr(region, "adjacent_regions", None) or []):
            candidates.append(marshal)
    # DESK-4 (CRT-7): the ORDER's own refusals, asked of the seams the order
    # asks — `friendly_fire_refusal` (an ally, a vassal, our own), the
    # executor's armistice block — before any muster is drawn. A court at
    # PEACE is not a refusal: the order would first put the declaration to
    # the player, and the answer says so before the muster.
    preface = ""
    from backend.commands.combat_executor import friendly_fire_refusal
    probe = candidates[0] if candidates else next(
        (m for m in world.get_player_marshals()
         if int(getattr(m, "strength", 0) or 0) > 0
         and not getattr(m, "captured_by", "")), None)
    if probe is not None and friendly_fire_refusal(world, probe, enemy.nation):
        state = world.get_diplomatic_state(player, enemy.nation)
        bond = ("our vassal" if state == "VASSAL" else "our ally")
        return (f"{shown} is {_possessive(court)}, and {court} is {bond}, Sire — "
                f"the order would be refused, and nothing spent. "
                f"{CABINET_LINE_FOR_DESK}")
    state = world.get_diplomatic_state(player, enemy.nation)
    if state == "ARMISTICE":
        from backend.commands.executor import CommandExecutor
        block = CommandExecutor()._make_diplomatic_error(world, player, enemy)
        if block:
            return (f"{block.get('message')} The order would be refused, "
                    f"and nothing spent.")
    elif not world.is_at_war(player, enemy.nation):
        preface = (f"France is at peace with {court}, Sire — the order "
                   f"would first put a declaration of war to you.\n")
    if marshal_name:
        # F2: the corps the question named, never a substitute.
        chosen = _the_named_corps(world, player, marshal_name, marshal_foreign,
                                  enemy.location, f"{shown} at {enemy.location}",
                                  candidates, enemy_target=True)
        if isinstance(chosen, str):
            return preface + chosen
        candidates = [chosen]
    if not candidates:
        return (f"{preface}No corps of ours stands within reach of {shown} at "
                f"{enemy.location}, Sire — there is no battle to weigh.")
    combat = _combat_reader()
    # S14E-4: the order asks `field_on_peace_soil` before it weighs a field
    # (`_execute_attack`, after the declaration) — a corps standing on soil of
    # a court we are at peace with is refused at no cost, so the answer is that
    # refusal and no muster. (A court not at war with us is put a declaration
    # first: `preface` says so, and the muster follows as it always did.)
    if not preface:
        refusal = _peace_soil_refusal_text(combat, world, candidates[0], enemy)
        if refusal:
            return refusal
    preview = combat._build_muster_preview(
        candidates[0], enemy, world, {"world": world})
    if not preview:
        return None
    # The SAME renderer the attack itself prints (`_format_muster_lines`), so
    # what the QUESTION shows and what the ORDER shows are one string and can
    # never drift into two accounts of the same field.
    text = combat._format_muster_lines(preview)
    if not text:
        return None
    return (preface + "Were you to give the order, Sire:\n" + str(text).strip()
            + "\n\nNothing has been ordered, and nothing spent.")


def _peace_soil_refusal_text(combat, world, lead, enemy) -> str:
    """S14E-4: the order's own refusal of a field on soil we are at peace
    with (`combat_executor.field_on_peace_soil` — the lead's rule, DDB-14),
    in the words the order itself prints (`peace_soil_refusal`), for the
    what-if to say before it weighs a muster. '' when the field is open."""
    from backend.commands.combat_executor import field_on_peace_soil, peace_soil_refusal
    block = field_on_peace_soil(combat, lead, enemy.location, world,
                                enemy_nation=enemy.nation)
    if block is None:
        return ""
    said = str(peace_soil_refusal(lead, enemy, block, world)["message"])
    return f"The order would be refused, Sire: {said} Nothing spent."


def _the_named_corps(world, player: str, marshal_name: str, foreign: bool,
                     target_location: str, target_shown: str, candidates,
                     enemy_target: bool):
    """F2: the corps a what-if NAMED — the Marshal to weigh, or the sentence
    the order itself would answer with. Never a substitute: beyond his reach
    the answer names who IS within reach, and weighs nobody.

    The order's own gates, in the order `_execute_attack` asks them: the
    range (an enemy commander out of reach is pursued, a province out of
    reach is refused, and a gun engages only adjacent ground), then the
    engagement rule (a corps engaged where it stands attacks nothing
    elsewhere)."""
    shown_m = _display(marshal_name)
    marshal = world.get_marshal(marshal_name)
    if marshal is None:
        if marshal_name in (getattr(world, "fallen_marshals", None) or {}):
            return f"{shown_m} has fallen, Sire — he leads no army to weigh."
        return f"I know no corps under {shown_m}, Sire."
    if foreign or marshal.nation != player:
        return (f"{shown_m} is {_possessive(_court(world, marshal.nation))}, Sire — not "
                f"ours to order; I can weigh the field only for a corps of ours.")
    if getattr(marshal, "captured_by", ""):
        return f"{shown_m} is a prisoner, Sire — he leads no army to weigh."
    if getattr(marshal, "administrative", False):
        return f"{shown_m} serves at the desk, Sire — he leads no army to weigh."
    if int(getattr(marshal, "strength", 0) or 0) <= 0:
        return f"{shown_m} has no army left to weigh, Sire."
    if THE_WHAT_IF_READS_THE_ORDERS_STATE:
        # RS-12 (Score Finish Step 7 slice 5b): the executor meets the
        # marshal's STATE before the range — the action pool, the occupation
        # lock, the pre-objection battery (fortified, drill-locked, wounded,
        # recovering, broken) — and the what-if weighed a favorable muster
        # for an order the executor then refused ("fortified … unfortify
        # first"). ONE probe, the screens' own (`state_probe`).
        from backend.commands.state_probe import order_state_refusal
        short = order_state_refusal(world, marshal, "attack")
        if short:
            if short.startswith(("no military action", "needs ")):
                return (f"The order would be refused, Sire: {short} — "
                        f"nothing spent.")
            return (f"The order would be refused, Sire: {shown_m} is "
                    f"{short}. Nothing spent.")
    reach = int(getattr(marshal, "movement_range", 1) or 1)
    if world.get_distance(marshal.location, target_location) > reach:
        others = [c for c in candidates if c.name != marshal.name]
        within = ""
        if others:
            names = _join([_display(c.name) for c in others[:3]])
            within = (f" Of ours, {names} "
                      f"{'stands' if len(others) == 1 else 'stand'} within reach.")
        if enemy_target and not getattr(marshal, "artillery", False):
            then = ("the order would set him in pursuit, and there is no "
                    "battle to weigh yet")
        else:
            then = "the order would be refused, and nothing spent"
        return (f"{shown_m} stands at {marshal.location}, beyond reach of "
                f"{target_shown} this turn, Sire — {then}.{within}")
    if target_location != marshal.location:
        engaged = [e for e in world.get_marshals_in_region(marshal.location)
                   if e.nation != player
                   and int(getattr(e, "strength", 0) or 0) > 0
                   and world.is_at_war(player, e.nation)]
        if engaged:
            names = _join([_display(e.name) for e in engaged])
            return (f"The order would be refused, Sire: {shown_m} is engaged "
                    f"with {names} at {marshal.location}, who must be dealt "
                    f"with first — nothing spent.")
    return marshal


def _muster_lines(world, attacker, defender) -> Optional[str]:
    """The W6-4 muster the attack itself prints (`_build_muster_preview` +
    `_format_muster_lines`), for the corps and the defender given."""
    combat = _combat_reader()
    preview = combat._build_muster_preview(attacker, defender, world,
                                           {"world": world})
    if not preview:
        return None
    text = combat._format_muster_lines(preview)
    return str(text).strip() if text else None


def _answer_what_if_region(world, player: str, region_name: str,
                           marshal_name: str = "",
                           marshal_foreign: bool = False) -> Optional[str]:
    """F2: "what are Ney's odds against Vienna" / "should Ney attack Vienna"
    / "can Ney take Vienna" — the province weighed as `_execute_attack` reads
    a province, in the order's own sequence: out of reach it is refused; a
    corps engaged where it stands attacks nothing elsewhere; the crossing
    gate; then a corps AT WAR with us standing there is fought, whoever owns
    the ground (Mack at Bavarian Swabia is fought, not refused); only when
    none stands there does the province's holder decide — ours holds nothing
    to attack, an ally's soil is refused, a court at peace or under a truce
    would first be put a declaration — and then its works (the assault's own
    reckoning and the resolver's exchange, `garrison_report.
    assault_forecast`), else open ground. Fog: nothing in the province is
    named unless it is in view (PARTIAL+), and the garrison is a count only
    at FULL."""
    from backend.models.intel import PARTIAL
    region = world.get_region(region_name)
    if region is None:
        return None
    holder = getattr(region, "controller", "") or ""
    court = _court(world, holder) if holder else region_name
    visible = bool(world.get_region_intel(region_name).visibility_at_least(PARTIAL))
    enemy_there = (world.get_enemy_at_location_for_nation(region_name, player)
                   if visible else None)
    if holder == player and enemy_there is None:
        return f"{region_name} is ours, Sire — there is nothing there to attack."
    able = [m for m in world.get_player_marshals()
            if int(getattr(m, "strength", 0) or 0) > 0
            and not getattr(m, "captured_by", "")
            and not getattr(m, "administrative", False)]
    in_reach = sorted(
        (m for m in able
         if world.get_distance(m.location, region_name)
         <= int(getattr(m, "movement_range", 1) or 1)),
        key=lambda m: (world.get_distance(m.location, region_name),
                       -int(m.strength)))
    if marshal_name:
        chosen = _the_named_corps(world, player, marshal_name, marshal_foreign,
                                  region_name, region_name, in_reach,
                                  enemy_target=False)
        if isinstance(chosen, str):
            return chosen
    else:
        if not in_reach:
            return (f"No corps of ours stands within reach of {region_name}, "
                    f"Sire — there is nothing to weigh this turn.")
        chosen = None
        first_refusal = None
        for candidate in in_reach:
            verdict = _the_named_corps(world, player, candidate.name, False,
                                       region_name, region_name, in_reach,
                                       enemy_target=False)
            if isinstance(verdict, str):
                first_refusal = first_refusal or verdict
                continue
            chosen = verdict
            break
        if chosen is None:
            return first_refusal
    shown_m = _display(chosen.name)
    if getattr(world, "fleets", None):
        from backend.game_logic.naval import crossing_check_reach
        crossing = crossing_check_reach(world, player, chosen.location,
                                        region_name, int(chosen.strength))
        if not crossing.get("allowed", True):
            return (f"The order would be refused, Sire: "
                    f"{crossing.get('message')} Nothing spent.")
    closing = "\n\nNothing has been ordered, and nothing spent."
    if enemy_there is not None:
        # S14E-4 (the army what-if's sibling): the province road asks the
        # lead's rule too — `attack Moravia` against a corps standing there
        # is the same order, and the same refusal.
        refusal = _peace_soil_refusal_text(_combat_reader(), world,
                                           chosen, enemy_there)
        if refusal:
            return refusal
        text = _muster_lines(world, chosen, enemy_there)
        if not text:
            return None
        return "Were you to give the order, Sire:\n" + text + closing
    preface = ""
    if holder and not world.is_at_war(player, holder):
        from backend.commands.combat_executor import friendly_fire_refusal
        state = world.get_diplomatic_state(player, holder)
        if friendly_fire_refusal(world, chosen, holder):
            bond = "our vassal" if state == "VASSAL" else "our ally"
            return (f"{region_name} is {_possessive(court)}, and {court} is {bond}, Sire "
                    f"— the order would be refused, and nothing spent. "
                    f"{CABINET_LINE_FOR_DESK}")
        if state == "ARMISTICE":
            from backend.game_logic.diplomacy import ARMISTICE_DURATION
            key = world._make_diplo_key(player, holder)
            elapsed = int((getattr(world, "armistice_turns", {}) or {}).get(key, 0) or 0)
            left = max(0, ARMISTICE_DURATION - elapsed)
            preface = (f"We hold a truce with {court}, Sire ({left} "
                       f"{'turn' if left == 1 else 'turns'} remaining) — the "
                       f"order would first put a declaration of war to you.\n")
        else:
            preface = (f"France is at peace with {court}, Sire — the order "
                       f"would first put a declaration of war to you.\n")
    if not visible:
        return (preface + f"We have no intelligence on what holds "
                f"{region_name}, Sire — there is nothing to weigh. Scout it "
                f"before you strike.")
    if holder and not world.is_at_war(player, holder):
        # After the declaration, the holder's own corps standing there is
        # the defender the re-issued order would meet.
        defender = next(
            (m for m in world.marshals.values()
             if m.location == region_name and m.nation == holder
             and int(getattr(m, "strength", 0) or 0) > 0
             and not getattr(m, "captured_by", "")), None)
        if defender is not None:
            text = _muster_lines(world, chosen, defender)
            if not text:
                return None
            return preface + "Were you to give the order, Sire:\n" + text + closing
    from backend.game_logic import garrison_report as _garrison_report
    if _garrison_report.garrison_fights(region):
        return (preface + "Were you to give the order, Sire:\n"
                + _garrison_report.assault_forecast_text(world, player, chosen,
                                                         region) + closing)
    from backend.commands.movement_executor import (
        raiding_party_holds_no_ground, raiding_party_refusal)
    if raiding_party_holds_no_ground(chosen, region, world):
        return (preface + "The order would be refused, Sire: "
                + raiding_party_refusal(chosen, region_name) + " Nothing spent.")
    if int(getattr(region, "garrison_strength", 0) or 0) > 0:
        form, value = _garrison_report.garrison_view(world, region_name, player)
        count = f"{value:,}" if form == "exact" else str(value)
        return (preface + f"{region_name}'s garrison ({count}) is too weak to "
                f"stand against a corps, Sire — it would collapse before "
                f"{shown_m}, and {region_name} would fall to the march." + closing)
    return (preface + f"{region_name} stands open, Sire — {shown_m} would take "
            f"it by marching in." + closing)


def _answer_levy_price(world, player: str, arm: str) -> Optional[str]:
    """DESK-2 (CRT-7): the price is `economy_executor.recruit_quote`, CN-1's
    single source — the recipient, the men who arrive after the field cap
    and the gold the executor would charge. The bare order (`recruit <arm>`)
    is raised at the CAPITAL, so that ground is quoted first; where it
    refuses for want of a receiver, the cheapest levy a standing corps of
    ours can raise is quoted AS the order that raises it; where nothing
    raises, the executor's own refusal — the gun remedy, the empty chest —
    is the answer. Measured before: 654 gold for 10,000 of an arm nobody
    commanded."""
    from backend.commands.economy_executor import recruit_quote
    capital = None
    getter = getattr(world, "get_nation_capital", None)
    if callable(getter):
        capital = getter(player)
    home = recruit_quote(world, capital, arm, player) if capital else {}
    tail = " The price rises at war and above the force limit."

    def _field(q):
        return " — a field levy, capped by what the province feeds" if q.get("field_capped") else ""

    if home.get("ok"):
        return (f"{_money(home['price'])} gold for {_money(home['amount'])} "
                f"{arm}, Sire — 'recruit {arm}' raises them at {capital} under "
                f"{_display(str(home['recipient']))}{_field(home)}.{tail}")
    best = None
    priced = None
    seen = set()
    for marshal in world.get_player_marshals():
        if int(getattr(marshal, "strength", 0) or 0) <= 0:
            continue
        if getattr(marshal, "captured_by", ""):
            continue
        where = marshal.location
        if where in seen or where == capital or where not in world.regions:
            continue
        seen.add(where)
        quote = recruit_quote(world, where, arm, player)
        if quote.get("ok"):
            if best is None or int(quote["price"]) < int(best[1]["price"]):
                best = (where, quote)
        elif quote.get("kind") == "treasury":
            if priced is None or int(quote.get("price") or 0) < int(priced[1].get("price") or 0):
                priced = (where, quote)
    if best is not None:
        where, quote = best
        why_not_home = str(home.get("short") or home.get("reason")
                           or "no receiver stands within reach").strip().rstrip(".")
        return (f"{_money(quote['price'])} gold for {_money(quote['amount'])} "
                f"{arm}, Sire — 'recruit {arm} in {where}' raises them under "
                f"{_display(str(quote['recipient']))}{_field(quote)}. At "
                f"{capital} the bare order is refused: {why_not_home}."
                f"{tail}")
    if priced is not None:
        where, quote = priced
        return (f"{_money(quote.get('price'))} gold for {_money(quote.get('amount'))} "
                f"{arm}, Sire — 'recruit {arm} in {where}' under "
                f"{_display(str(quote.get('recipient')))} — but the treasury "
                f"holds {_money(quote.get('have'))}; the order is refused until "
                f"it can pay.{tail}")
    reason = (home.get("short") or home.get("reason")
              or "no corps of ours stands where the levy could reach it")
    return (f"No {arm} can be raised today, Sire. {str(reason).rstrip('.')}."
            f"{tail}")


def _answer_wars(world, player: str) -> Optional[str]:
    """AAR-17: who we are fighting, and why — the war banner's own rows
    (`build_active_wars`), each with its war-level score, its age, OUR stated
    purpose (LV-8's one sentence) and every opposing court's design (the
    agenda deck, NA-1's view). Diplomacy has no fog."""
    rows, coalition = _banner_rows(world)
    wars = [r for r in rows if str(r.get("status") or "war") == "war"]
    truces = [r for r in rows if str(r.get("status") or "") == "armistice"]
    if not wars and not truces:
        return f"We are at war with no one, Sire. {CABINET_LINE_FOR_DESK}"
    from backend.game_logic.agendas import get_active_agenda
    lines = []
    for row in wars:
        score = int(row.get("war_score") or 0)
        age = int(row.get("duration") or 0)
        age_words = ("declared this turn" if age <= 0 else
                     f"in its {age + 1}{_ordinal_suffix(age + 1)} turn")
        head = (f"We are at war with {_row_name(world, row, coalition)}, Sire — "
                f"war score {score:+d} ({_score_word(score)}), {age_words}.")
        purpose = row.get("objective") or {}
        why = ""
        if purpose:
            kind = str(purpose.get("type_display") or purpose.get("type") or "").lower()
            summary = str(purpose.get("target_summary") or "")
            if kind and summary:
                why = f" Our purpose: the {kind} of {summary}."
            elif kind:
                why = f" Our purpose: {kind}."
        reason = str(row.get("stated_reason") or "").strip()
        if reason:
            why += f" Their cause: {reason.rstrip('.')}."
        designs = []
        for opponent in (row.get("opponents") or [row.get("opponent")]):
            if not opponent:
                continue
            try:
                view = get_active_agenda(str(opponent), world)
            except Exception as exc:
                report(exc, "question_desk._answer_wars: get_active_agenda / str")
                view = None
            if view is not None and getattr(view, "title", None):
                designs.append(f"{_court(world, str(opponent))} pursues {view.title}")
        if designs:
            why += " Their designs: " + "; ".join(designs) + "."
        lines.append(head + why)
    if truces:
        lines.append("Under truce: "
                     + _join([_row_name(world, r, coalition) for r in truces]) + ".")
    pointer = surface_pointer("war")
    courts = surface_pointer("courts")
    tail = ""
    if pointer:
        tail += f" Each war is on {pointer}"
        tail += f"; every court's design in {courts}." if courts else "."
    return " ".join(lines) + tail


def _ordinal_suffix(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _answer_allies(world, player: str) -> Optional[str]:
    """AAR-17: our allies — every court in ALLIANCE or DEFENSIVE ALLIANCE
    with us (`are_allies`, the engine's own predicate) and every client that
    owes us fealty (`world.vassals`, lord == us). Diplomacy has no fog."""
    from backend.display_names import STATE_DISPLAY
    allies = []
    try:
        for nation in world.get_active_nations():
            if nation == player:
                continue
            if world.are_allies(player, nation):
                state = world.get_diplomatic_state(player, nation)
                shown = STATE_DISPLAY.get(state, str(state).replace("_", " ").title())
                allies.append(f"{_court(world, nation)} ({str(shown).lower()})")
    except Exception as exc:
        report(exc, "question_desk._answer_allies: world.get_active_nations / world.are_allies")
        allies = []
    clients = []
    for tag, row in (getattr(world, "vassals", None) or {}).items():
        if str((row or {}).get("lord") or "") == player:
            clients.append(_court(world, str(tag)))
    pointer = surface_pointer("courts")
    tail = f" Every treaty is in {pointer}." if pointer else ""
    if not allies and not clients:
        return (f"France stands alone, Sire — no alliance is signed and no "
                f"client owes us fealty.{tail} {CABINET_LINE_FOR_DESK}")
    parts = []
    if allies:
        parts.append(f"Our allies, Sire: {_join(allies)}.")
    else:
        parts.append("No alliance is signed, Sire.")
    if clients:
        parts.append(f"Our clients: {_join(clients)}.")
    return " ".join(parts) + tail


def _answer_safe(world, player: str, region_name: str) -> Optional[str]:
    """AAR-17: "is Vienna safe?" — the province, who holds it, what of ours
    stands there, and every enemy corps AT WAR with us within two marches
    THAT WE CAN SEE (`get_visible_enemies`, Golden Rule 5: a fogged corps is
    never named, and the answer says how far our intelligence reaches)."""
    region = world.get_region(region_name)
    if region is None:
        return None
    from backend.models.intel import PARTIAL
    holder = _court(world, getattr(region, "controller", "") or "")
    ours = getattr(region, "controller", None) == player
    own = [m for m in world.get_marshals_in_region(region_name)
           if m.nation == player and int(getattr(m, "strength", 0) or 0) > 0
           and not getattr(m, "captured_by", "")]
    # A foreign garrison is intelligence: it is read only where the cell is
    # in view (PARTIAL+), exactly as the region panel's fog sentinel does.
    in_view = ours or bool(world.get_region_intel(region_name).visibility_at_least(PARTIAL))
    garrison = int(getattr(region, "garrison_strength", 0) or 0) if in_view else 0
    # SR-4a (AAR-4's family): the garrison is read through the ONE fog rule —
    # a figure on our soil or at FULL, a band at PARTIAL (the map's sentinel);
    # it printed the exact figure at PARTIAL, more than the map allows.
    garrison_words = f"a garrison of {garrison:,}"
    from backend.game_logic import garrison_report as _garrison_report
    if garrison > 0:
        _form, _value = _garrison_report.garrison_view(world, region_name, player)
        if _form == "band":
            garrison_words = f"a garrison ({_value})"
    # Row IC (November 19, 2026): the two-march loop lives in ONE place now —
    # `game_logic/threats.py` — so the desk's TO DECIDE row, the map's mark and
    # this answer can never read a different board.
    from backend.game_logic import threats as _threats
    adjacent, two_off = _threats.two_marches(world, region_name)
    threats = _threats.visible_threats(world, player, region_name)
    parts = []
    whose = "ours" if ours else _possessive(holder)
    if own:
        parts.append(f"{region_name} is {whose}, Sire; "
                     + _join([f"{_display(m.name)}'s {int(m.strength):,}" for m in own])
                     + " stand there"
                     + (f" beside {garrison_words}" if garrison > 0 else "") + ".")
    elif garrison > 0:
        parts.append(f"{region_name} is {whose}, Sire, held by {garrison_words}.")
    elif not in_view:
        parts.append(f"{region_name} is {whose}, Sire; we have no intelligence "
                     f"on what holds it.")
    else:
        parts.append(f"{region_name} is {whose}, Sire, with no corps of ours in it.")
    if not ours:
        parts.extend(_safe_for_the_holder(world, player, region, region_name,
                                          adjacent, two_off, garrison, in_view,
                                          bool(own)))
        return " ".join(parts)
    if threats:
        said = []
        for steps, enemy, force in threats[:4]:
            distance = ("stands IN it" if steps == 0 else
                        f"is at {enemy.location}, one march away" if steps == 1 else
                        f"is at {enemy.location}, two marches off")
            said.append(f"{_display(enemy.name)} of {_court(world, enemy.nation)} "
                        f"{distance} ({force})")
        parts.append("Threats we can see: " + "; ".join(said) + ".")
        nearest = threats[0][0]
        # Row IC, IC-D1 (the sibling of the desk's danger row): what stops a
        # march is the attack road's own rule (`threats.stands_in_the_way`) —
        # a token garrison gives way to a march ("held, but threatened" was
        # false of it), and works with nobody behind them buy turns, not safety.
        way = _threats.stands_in_the_way(world, region, player,
                                         str(getattr(threats[0][1], "nation", "") or ""))
        if nearest == 0:
            verdict = "It is contested, not safe."
        elif nearest == 1 and not way and garrison > 0:
            verdict = "It is in danger — the garrison is too small to stop a march."
        elif nearest == 1 and not way:
            verdict = "It is in danger — nothing of ours stands in its way."
        elif nearest == 1 and way == "works":
            verdict = "Its works must be besieged, which buys time — but it is threatened."
        elif nearest == 1:
            verdict = "It is held, but threatened."
        else:
            verdict = "It is safe for a turn or two, no longer."
        parts.append(verdict)
    else:
        parts.append("No enemy corps stands within two marches of it, so far "
                     "as our intelligence reaches — it looks safe today.")
    return " ".join(parts)


def _safe_for_the_holder(world, player: str, region, region_name: str,
                         adjacent, two_off, garrison: int, in_view: bool,
                         ours_in_it: bool) -> List[str]:
    """F1: "is X safe?" on soil that is not ours — read from its HOLDER's
    side. The threats are the corps at war with the holder that we can see
    (ours always; any other only where the cell is in view, PARTIAL+), within
    two marches; on enemy soil the holder's own corps are its cover, named as
    such, never as a threat."""
    from backend.models.intel import FULL, PARTIAL, get_strength_band
    holder_nation = getattr(region, "controller", "") or ""
    holder = _court(world, holder_nation) if holder_nation else region_name
    enemy_soil = bool(holder_nation) and world.is_at_war(player, holder_nation)
    threats, cover = [], []
    for marshal in world.marshals.values():
        if int(getattr(marshal, "strength", 0) or 0) <= 0:
            continue
        if getattr(marshal, "captured_by", ""):
            continue
        where = marshal.location
        if where == region_name:
            steps = 0
        elif where in adjacent:
            steps = 1
        elif where in two_off:
            steps = 2
        else:
            continue
        ours_m = marshal.nation == player
        intel = world.get_region_intel(where)
        if not ours_m and not intel.visibility_at_least(PARTIAL):
            continue
        force = (f"{int(marshal.strength):,} men"
                 if ours_m or intel.visibility == FULL
                 else get_strength_band(int(marshal.strength)))
        if marshal.nation == holder_nation:
            if enemy_soil:
                cover.append((steps, marshal, force))
            continue
        if holder_nation and world.is_at_war(holder_nation, marshal.nation):
            threats.append((steps, marshal, force))
    threats.sort(key=lambda t: (t[0], -int(t[1].strength)))
    cover.sort(key=lambda t: (t[0], -int(t[1].strength)))

    def said(entries):
        out = []
        for steps, marshal, force in entries[:4]:
            name = _display(marshal.name)
            who = (name if marshal.nation == player
                   else f"{name} of {_court(world, marshal.nation)}")
            distance = ("stands IN it" if steps == 0 else
                        f"is at {marshal.location}, one march away" if steps == 1
                        else f"is at {marshal.location}, two marches off")
            out.append(f"{who} {distance} ({force})")
        return "; ".join(out)

    lines = []
    if threats:
        label = (f"Corps at war with {holder} within two marches"
                 if enemy_soil else "Threats we can see")
        lines.append(f"{label}: {said(threats)}.")
    if cover:
        lines.append(f"{_cap(_possessive(holder))} own we can see: {said(cover)}.")
    held = garrison > 0 or ours_in_it or any(s == 0 for s, _, _ in cover)
    if threats:
        nearest = threats[0][0]
        if nearest == 0:
            lines.append("It is contested." if enemy_soil
                         else "It is contested, not safe.")
        elif nearest == 1 and not in_view:
            lines.append("It is within reach of its enemies; what holds it "
                         "we cannot see.")
        elif nearest == 1 and not held:
            lines.append(f"It lies open — nothing of {_possessive(holder)} stands in "
                         f"the way." if enemy_soil else
                         "It is in danger — nothing stands in its way.")
        elif nearest == 1:
            lines.append("It is held, but within reach." if enemy_soil else
                         "It is held, but threatened.")
        else:
            lines.append("Its nearest enemy is two marches off." if enemy_soil
                         else "It is safe for a turn or two, no longer.")
    elif enemy_soil:
        lines.append(f"No corps at war with {holder} stands within two marches "
                     f"of it, so far as our intelligence reaches — it lies "
                     f"beyond our reach today.")
    else:
        lines.append(f"No corps at war with {holder} stands within two marches "
                     f"of it, so far as our intelligence reaches — it looks "
                     f"safe today.")
    return lines


def _answer_truce_clock(world, player: str, nation: str) -> Optional[str]:
    """AAR-17: how long the armistice has to run — `ARMISTICE_DURATION` less
    the turns elapsed (`world.armistice_turns`, the same counter the engine
    ticks), and which way it falls at expiry by the engine's own rule (the
    relation against `ARMISTICE_AUTO_PEACE_RELATION`: peace above, the war
    resumes below)."""
    from backend.display_names import STATE_DISPLAY, plural
    from backend.game_logic import diplomacy as D
    duration = int(getattr(D, "ARMISTICE_DURATION", 5) or 5)
    threshold = int(getattr(D, "ARMISTICE_AUTO_PEACE_RELATION", 0) or 0)
    elapsed_map = getattr(world, "armistice_turns", {}) or {}

    def _line(court_tag: str) -> str:
        key = world._make_diplo_key(player, court_tag)
        left = max(0, duration - int(elapsed_map.get(key, 0) or 0))
        relation = int((getattr(world, "nation_relations", {}) or {}).get(key, 0) or 0)
        court = _court(world, court_tag)
        outcome = (f"as relations stand ({relation:+d}, against {threshold:+d} "
                   f"needed) it would become peace"
                   if relation >= threshold else
                   f"as relations stand ({relation:+d}, against {threshold:+d} "
                   f"needed) the war would resume")
        when = ("lapses at the end of this turn" if left <= 0
                else f"has {plural(left, 'turn')} to run")
        return f"The armistice with {court} {when}, Sire; when it lapses, {outcome}."

    if nation:
        state = world.get_diplomatic_state(player, nation)
        if state != "ARMISTICE":
            shown = STATE_DISPLAY.get(state, str(state).replace("_", " ").title())
            standing = ("are at war" if state == "WAR"
                        else f"stand at {shown}")
            return (f"There is no armistice with {_court(world, nation)}, Sire — "
                    f"France and {_court(world, nation)} {standing}.")
        return _line(nation)
    courts = []
    for key, state in (getattr(world, "diplomatic_states", {}) or {}).items():
        if state != "ARMISTICE":
            continue
        parts = str(key).split("|")
        if len(parts) == 2 and player in parts:
            courts.append(parts[0] if parts[1] == player else parts[1])
    if not courts:
        return f"No armistice stands, Sire — every war is a war and every peace a peace."
    return " ".join(_line(c) for c in sorted(courts))


_ROAD_HOME_RULE = (
    "A peace or a truce gives every corps standing on the other court's "
    "ground — or in a conquest its ground cuts off from home — a safe "
    "passage home: a free march order and the right of way. A corps still "
    "off home ground when the passage runs out is interned: disarmed, and "
    "its marshal lost to us; the Emperor alone is escorted home, without "
    "his corps.")


def _road_home_line(world, row: Dict) -> str:
    """One corps on the road home, as the tick will judge him."""
    from backend.display_names import display_nation, plural, with_definite_article
    from backend.game_logic.withdrawal import stranding_clause
    shown = _display(row["marshal"])
    where = row["location"]
    clause = stranding_clause(world, row.get("cause"), where)
    if row.get("distance") is None:
        return (f"{shown} stands at {where}{clause}, and no land road leads "
                f"home even through the passage — his way home must be won "
                f"at the table.")
    host = ((row.get("cause") or {}).get("power")
            or getattr(world.regions.get(where), "controller", "") or "")
    by = f" by {with_definite_article(display_nation(host))}" if host else ""
    spare = int(row.get("turns_to_spare") or 0)
    if spare < 0:
        tail = f"the passage cannot carry him home in time — his corps will be interned{by} when this turn ends"
    elif spare == 0:
        tail = f"no turn to spare — he must march today, or his corps is interned{by}"
    else:
        tail = f"{plural(spare, 'turn')} to spare before his corps is interned{by}"
    return (f"{shown} stands at {where}{clause}: "
            f"{plural(int(row['distance']), 'march')} home through the passage, and {tail}.")


def _answer_road_home(world, player: str, marshal_name: str) -> Optional[str]:
    """SFR-D29 (SF-RR4, October 21, 2026): "why must Massena go home?",
    "what is internment?", "is Murat safe from internment?", "how long is
    the safe passage?" — all shrugged while the morning page threatened the
    corps with internment. The rule in the engine's terms and, for every
    corps that needs the road home, the reading the tick will judge
    (`withdrawal.passage_reading`)."""
    from backend.game_logic.withdrawal import passage_reading
    reading = passage_reading(world, player)
    running = reading["turns_left"] is not None
    rows = reading["rows"] if running else []
    if marshal_name:
        row = next((r for r in rows if r["marshal"] == marshal_name), None)
        if row is not None:
            return f"{_road_home_line(world, row)} {_ROAD_HOME_RULE}"
        marshal = (getattr(world, "marshals", {}) or {}).get(marshal_name)
        where = getattr(marshal, "location", "") if marshal is not None else ""
        if not running:
            return (f"No safe passage is running, Sire, so no internment threatens "
                    f"{_display(marshal_name)}. {_ROAD_HOME_RULE}")
        return (f"{_display(marshal_name)} stands on home ground"
                f"{f' at {where}' if where else ''}, Sire — no passage runs out on "
                f"him and no internment threatens him. {_ROAD_HOME_RULE}")
    if not running:
        return f"No safe passage is running, Sire. {_ROAD_HOME_RULE}"
    if not rows:
        return (f"Every corps of ours stands on home ground, Sire — no passage "
                f"runs out on any of them. {_ROAD_HOME_RULE}")
    return " ".join(_road_home_line(world, r) for r in rows) + f" {_ROAD_HOME_RULE}"


def _answer_truce_terms(world, player: str, nation: str) -> Optional[str]:
    """SFR-D29: "what does the truce with Austria mean?" — the truce's terms
    (the war paused, not over: neither army may strike the other or cross
    onto its ground), its clock (`_answer_truce_clock`) and the road home it
    grants, corps by corps."""
    clock = _answer_truce_clock(world, player, nation) or ""
    if nation and world.get_diplomatic_state(player, nation) != "ARMISTICE":
        return clock
    if not nation and clock.startswith("No armistice"):
        return clock
    terms = ("A truce pauses the war, Sire; it does not end it — while it holds, "
             "neither army may strike the other or cross onto its ground.")
    road = _answer_road_home(world, player, "") or ""
    return f"{terms} {clock} {road}".strip()


def _answer_war_effort(world, player: str) -> Optional[str]:
    """AAR-17 / DESK-8: "how is the war effort" — the NATIONAL war weariness
    (`world.war_exhaustion`, the figure the Charges of Empire and the peace
    threshold read), ours in the clear and every court's at war with us
    through the Diplomatic Ledger's own fogged line."""
    from backend.game_logic.diplomatic_ledger import _build_war_weariness_line
    exhaustion = getattr(world, "war_exhaustion", {}) or {}
    ours = int(exhaustion.get(player, 0) or 0)
    prev = int((getattr(world, "_prev_war_exhaustion", {}) or {}).get(player, 0) or 0)
    trend = "rising" if ours > prev else "falling" if ours < prev else "steady"
    parts = [f"France's war weariness stands at {ours} ({trend}), Sire."]
    foes = []
    try:
        foes = sorted(world.get_nations_at_war_with(player))
    except Exception as exc:
        report(exc, "question_desk._answer_war_effort: sorted / world.get_nations_at_war_with")
        foes = []
    read, unread = [], []
    for foe in foes:
        line = _build_war_weariness_line(foe, world)
        if line:
            read.append(f"{_court(world, foe)} {int(line.get('value') or 0)} "
                        f"({line.get('trend')})")
        else:
            unread.append(_court(world, foe))
    if read:
        parts.append("Of the courts at war with us: " + ", ".join(read) + ".")
    if unread:
        parts.append(f"{_join(unread)} we cannot read.")
    parts.append("It climbs while the war lasts and falls at peace; the "
                 "Charges of Empire draw on it, and a weary court sues sooner.")
    pointer = surface_pointer("courts")
    if pointer:
        parts.append(f"Each court's line is in {pointer}.")
    return " ".join(parts)


def _answer_news(world, player: str) -> Optional[str]:
    """AAR-17 / DESK-14: "what happened last turn" — this morning's dispatch
    (`world.last_morning_dispatch`: the headline and the turn's events), and
    where the whole briefing lives. Never the raw shrug."""
    dispatch = getattr(world, "last_morning_dispatch", None) or {}
    pointer = surface_pointer("dispatch")
    gazette = surface_pointer("gazette")
    tail = ""
    if pointer:
        tail = f" The whole briefing is on {pointer}"
        tail += f"; the record in {gazette}." if gazette else "."
    headline = ((dispatch.get("headline") or {}).get("text")
                if isinstance(dispatch.get("headline"), dict) else dispatch.get("headline"))
    events = []
    for entry in (dispatch.get("turn_events") or []):
        text = (entry.get("message") or entry.get("text") or entry.get("headline")
                if isinstance(entry, dict) else entry)
        if text:
            events.append(str(text).strip().rstrip("."))
    turn = int(dispatch.get("turn") or getattr(world, "current_turn", 0) or 0)
    if not headline and not events:
        if turn <= 1:
            return ("The campaign has just opened, Sire — there is no last turn "
                    f"to report.{tail}")
        return (f"Nothing of note reached the dispatches this morning, Sire — "
                f"turn {turn} opened quietly.{tail}")
    parts = []
    if headline:
        parts.append(f"This morning's dispatch leads with: {str(headline).strip()}")
    if events:
        parts.append("Overnight: " + "; ".join(events[:4])
                     + (f"; and {len(events) - 4} more" if len(events) > 4 else "") + ".")
    return " ".join(parts) + tail


def own_fallen_names(world) -> List[str]:
    """DESK-15: the player's own fallen marshals (the tombstones with our
    nation), so the desk can be asked about them. No fog on our own dead."""
    if world is None:
        return []
    player = getattr(world, "player_nation", None)
    return [name for name, tomb in (getattr(world, "fallen_marshals", None) or {}).items()
            if (tomb or {}).get("nation") == player]


def own_prisoner_names(world) -> List[str]:
    """DDB-16 (Pre-Deploy S13b part 2): the player's own captured marshals,
    askable at the desk — the roster held only marshals with men and the
    tombstones, so a prisoner was in neither and got the shrug ("where is
    Ney" → "I cannot answer that from the dispatches")."""
    if world is None:
        return []
    player = getattr(world, "player_nation", None)
    return [m.name for m in (getattr(world, "marshals", None) or {}).values()
            if m.nation == player and getattr(m, "captured_by", "")]


def _answer_own_fallen(world, name: str, tomb: Dict) -> str:
    """DESK-15: our own marshal who is gone — in the first person, with the
    cause the tombstone carries (a DISMISSED marshal was never destroyed,
    FA-47's rule)."""
    shown = _display(name)
    where = str(tomb.get("location") or "the field")
    turn = int(tomb.get("turn") or 0)
    cause = str(tomb.get("cause") or "")
    pointer = surface_pointer("marshals")
    bench = (f" The bench on {pointer} shows who may be commissioned in his place."
             if pointer else "")
    if cause == "dismissed":
        return (f"{marshal_title(world, name, start=True)} was dismissed from the service on turn {turn}, "
                f"Sire — he holds no command.{bench}")
    return (f"{marshal_title(world, name, start=True)} fell at {where} on turn {turn}, Sire — his corps "
            f"was destroyed and no order can reach him.{bench}")


def _answer_can_build(world, player: str, region_name: str) -> Optional[str]:
    """Read through `region.can_build`, THE single build gate — so the desk
    and the executor cannot disagree about what is legal, and every price is
    the price that would be charged."""
    from backend.models.region import BUILDING_TYPES, can_build
    region = world.get_region(region_name)
    if region is None:
        return None
    if getattr(region, "controller", None) != player:
        return (f"{region_name} is not ours to build in, Sire — it answers to "
                f"{_court(world, getattr(region, 'controller', '') or '')}.")
    allowed, refused = [], []
    from backend.game_logic.naval import naval_yard_terms
    for key, spec in BUILDING_TYPES.items():
        # SRX-18 (the exit of Sept 28, second): a naval yard is named only
        # where the province could ever take one (a mooring, an admiralty,
        # a city) — the desk had added "Not naval yard — Rhineland has no
        # anchorage" to every inland answer.
        if key == "naval_yard" and naval_yard_terms(world, region,
                                                    player) is None:
            continue
        verdict = can_build(world, region, key, player)
        ok = verdict[0] if isinstance(verdict, (tuple, list)) else bool(verdict)
        reason = (verdict[1] if isinstance(verdict, (tuple, list))
                  and len(verdict) > 1 else "")
        word = key.replace("_", " ")
        cost = _money(spec.get("gold_cost"))
        if ok:
            allowed.append(f"{word} ({cost}g)")
        elif reason:
            # One period: the refusal is the gate's own sentence, and the
            # answer below closes it.
            refused.append(f"{word} — {str(reason).rstrip('.')}")
    if not allowed:
        head = f"Nothing can be built at {region_name} today, Sire."
        if not refused:
            return head
        # A new sentence opens in capitals ("Sire. Supply depot — …").
        first = refused[0]
        return f"{head} {first[:1].upper()}{first[1:]}."
    head = (f"At {region_name} we may build: " + ", ".join(allowed) + ".")
    if refused:
        head += f" Not {refused[0]}."
    return head


def _answer_price(world, player: str, what: str) -> Optional[str]:
    """The live price, from the pricer that would charge it."""
    if what in ("infantry", "cavalry", "artillery"):
        return _answer_levy_price(world, player, what)
    if what == "fleet":
        from backend.game_logic import naval
        cost = int(getattr(naval, "SHIP_COST", 400) or 400)
        return (f"{_money(cost)} gold a keel, Sire, and one action of the "
                f"administration. New crews come aboard green.")
    from backend.models.region import BUILDING_TYPES
    spec = BUILDING_TYPES.get(what)
    if spec:
        word = what.replace("_", " ")
        return (f"A {word} costs {_money(spec.get('gold_cost'))} gold and "
                f"{int(spec.get('build_time') or 0)} turns, Sire.")
    if what == "watchtower":
        return "A watchtower costs 150 gold, Sire."
    return None


def _first_own_region_that_can_build(world, player: str) -> Optional[str]:
    """AAR-18: the first of our provinces where the executor's own gate
    (`region.can_build`) allows SOMETHING — the capital first, then by
    income. None when nothing can be built anywhere we hold."""
    from backend.models.region import BUILDING_TYPES, can_build
    getter = getattr(world, "get_nation_capital", None)
    capital = getter(player) if callable(getter) else None

    def _rank(name):
        region = world.get_region(name)
        income = int(getattr(region, "income_value", 0) or 0) if region else 0
        return (0 if name == capital else 1, -income, name)

    for name in sorted(world.get_nation_regions(player), key=_rank):
        region = world.get_region(name)
        if region is None:
            continue
        for key in BUILDING_TYPES:
            verdict = can_build(world, region, key, player)
            ok = verdict[0] if isinstance(verdict, (tuple, list)) else bool(verdict)
            if ok:
                return name
    return None


def _first_own_region_with_a_corps(world, player: str) -> Optional[str]:
    for marshal in world.get_player_marshals():
        if int(getattr(marshal, "strength", 0) or 0) <= 0:
            continue
        region = world.get_region(marshal.location)
        if region is not None and getattr(region, "controller", None) == player:
            return marshal.location
    return None


def _answer_own_army(world, player: str) -> str:
    """First contact: the whole army in one return — every corps of ours
    that stands in the field, strongest first, and where the full return
    lives. Captives and empty commands are left off (the Generals screen
    shows them); the total is the fielded total."""
    marshals = []
    for marshal in world.get_player_marshals():
        if getattr(marshal, "captured_by", ""):
            continue
        if int(getattr(marshal, "strength", 0) or 0) <= 0:
            continue
        marshals.append(marshal)
    if not marshals:
        # S14G-X70 (Pre-Deploy S14h part 2, October 26, 2026): the bare "press G"
        # typed a "g" into the command line - the pointer carries the Alt form.
        roster = surface_pointer("marshals") or "the Generals screen"
        return (f"No corps of ours stands in the field, Sire. {_cap(roster)} "
                f"shows the roster.")
    marshals.sort(key=lambda m: -int(m.strength))
    total = sum(int(m.strength) for m in marshals)
    plural = "s" if len(marshals) != 1 else ""
    head = (f"Our army stands at {total:,} men under {len(marshals)} "
            f"marshal{plural}, Sire:")
    rows = [f"  {_display(m.name)} — {int(m.strength):,} at {m.location}"
            f" (morale {int(getattr(m, 'morale', 0) or 0)})"
            for m in marshals[:8]]
    if len(marshals) > 8:
        rows.append(f"  … and {len(marshals) - 8} more")
    # S14G-X70: both pointers through the one source (the Alt form and all).
    forces = surface_pointer("forces") or "the Strategic Ledger"
    generals = surface_pointer("marshals") or "the Generals screen"
    tail = (f"{_cap(forces)} has the full return; {generals} has each man's card.")
    return "\n".join([head, *rows, tail])


def _answer_options(world, player: str) -> Optional[str]:
    """What can be ordered, right now, that would not be refused.

    ONE source with Berthier's shrug and the counsel line (`ai/counsel.py`),
    so the game can never propose an order on one surface that it refuses on
    another — which is exactly how the shrug came to print `declare war on
    Prussia` at a France that was at peace with Prussia.
    """
    from backend.ai.counsel import what_can_i_do
    lines = what_can_i_do(world, player, limit=6)
    # Row IC (the desk): "what now?" answers from the SAME rows the desk shows
    # under TO DECIDE (`today.what_now_lines`) — said after the orders, so the
    # sentences above them stand as they were. "" with the seam down or when
    # nothing wants a word.
    from backend.game_logic import today as _today
    decide = _today.what_now_lines(world, 3)
    to_decide = ("\nTo decide now:\n" + "\n".join(f"  {text}" for text in decide)) if decide else ""
    # Row FUN, Session FUN-3 (the review, lane 3): "what now?" also names the
    # campaign's next goal — the desk's own NEXT GOAL line; "" with no ladder.
    to_decide += _next_goal_words(world)
    if not lines:
        return (f"Nothing can be ordered this turn, Sire. {CABINET_LINE_FOR_DESK}" + to_decide)
    body = "\n".join(f"  {line}" for line in lines)
    # S14E-X80: an attack in the list is taught with its free preview, as the
    # TODAY list does (S14E-24); "" (and no line) when none is listed.
    from backend.game_logic.dispatch import attack_preview_hint
    hint = attack_preview_hint(lines)
    return ("These orders would be carried out today, Sire:\n" + body
            + (f"\n{hint}" if hint else "")
            + f"\n{CABINET_LINE_FOR_DESK}" + to_decide)


CABINET_LINE_FOR_DESK = "For any matter of state, press F1 for the Cabinet."


def _next_goal_words(world) -> str:
    """Row FUN, Session FUN-3: "\\nNext goal: …" — the desk's NEXT GOAL line,
    for the typed "what now?"; "" on a world with no ladder."""
    try:
        from backend.game_logic import goal_ladder
        view = goal_ladder.reading(world)
        line = str((view or {}).get("line") or "")
        return f"\nNext goal: {line}." if line else ""
    except Exception as exc:
        from backend.errors import report
        report(exc, "question_desk._next_goal_words: goal_ladder.reading")
        return ""


def surface_pointer(kind: str) -> Optional[str]:
    """Delegates to the ONE pointer table (`ai/counsel.py`), so the desk and
    the shrug name a screen the same way."""
    from backend.ai.counsel import surface_pointer as _pointer
    return _pointer(kind)


def _answer_points(world, player: str, lead: str = "") -> str:
    """The session exit's residue (Sept 28, 2026): the Emperor's own counts,
    read off what the top bar and the command header print — the diplomatic
    pool, its ceiling (`diplomacy.displayed_dp_ceiling`) and the refill's
    split (DP-1's transient `world._dp_refill`), then the day's orders
    (`world.get_action_summary`, the header's own source)."""
    from backend.display_names import plural
    from backend.game_logic import diplomacy as D
    diplomat = getattr((getattr(world, "diplomats", None) or {}).get(player), "name", "")
    who = diplomat or "Your foreign minister"
    dp = int(getattr(world, "diplomatic_points", 0) or 0)
    ceiling = int(D.displayed_dp_ceiling(world, player))
    head = f"{who} holds {plural(dp, 'diplomatic point')} of {ceiling}"
    split = (getattr(world, "_dp_refill", None) or {}).get(player)
    if split:
        regen, carried = int(split[0]), int(split[1])
        head += f" — {regen} came with this morning's refill"
        if carried:
            head += (f" and {carried} {'was' if carried == 1 else 'were'} "
                     f"carried from last turn")
    head += (f"; what he leaves unspent carries one turn, to at most "
             f"{D.DP_BANK_CAP}")
    summary = world.get_action_summary()
    if lead == "orders":
        # SFR-D19: "how many action points do I have?" — the day's orders
        # first (the header's own count), the diplomatic pool after.
        return (f"Today {int(summary['actions_remaining'])} of "
                f"{plural(int(summary['max_actions']), 'order')} (military actions) remain, Sire, and "
                f"{int(summary['admin_actions_remaining'])} of "
                f"{plural(int(summary['max_admin_actions']), 'administrative action')}. "
                f"{head}.")
    return (f"{head}. Today {int(summary['actions_remaining'])} of "
            f"{plural(int(summary['max_actions']), 'order')} remain, and "
            f"{int(summary['admin_actions_remaining'])} of "
            f"{plural(int(summary['max_admin_actions']), 'administrative action')}.")


def answer_board_question(world, question: Optional[Dict]) -> Optional[str]:
    """Berthier's answer to a CX-2 board question, or None."""
    if not question or world is None:
        return None
    kind = str(question.get("kind") or "")
    subject = str(question.get("subject") or "")
    player = world.player_nation
    # SF-CMD-1 W1 / CRT-9: the state desk's kinds are answered by its own
    # module (one dispatcher there, one here).
    from backend.ai.state_desk import STATE_KINDS, answer_state_question
    if kind in STATE_KINDS or kind == "alarm_natural":
        return answer_state_question(world, question)
    try:
        if kind == "treasury":
            return _answer_treasury(world, player)
        if kind == "winning":
            return _answer_winning(world, player)
        if kind == "at_war":
            return _answer_at_war(world, player, subject)
        if kind == "wants":
            return _answer_wants(world, subject)
        if kind in ("doctrine_own", "doctrine_nation"):
            from backend.game_logic.doctrines import doctrine_answer
            court = player if kind == "doctrine_own" else subject
            return doctrine_answer(world, court, court == player,
                                   weaknesses=bool(question.get("weaknesses")))
        if kind == "demanded":
            return _answer_demanded(world, player, subject)
        if kind == "where_nation":
            return _answer_where_nation(world, player, subject)
        if kind == "alarm":
            return _answer_alarm(world, player)
        if kind == "league":
            return _answer_league(world, player)
        if kind == "keep_out":
            return _answer_keep_out(world, player, subject)
        if kind == "reach":
            answer = _answer_reach(world, player, subject,
                                   str(question.get("place") or ""))
            origin = str(question.get("origin") or "")
            me = world.get_marshal(subject)
            if answer and origin and me is not None and origin != me.location:
                # RR2-X4: asked "from" where he does not stand — said, and
                # reckoned from where he stands.
                answer = (f"{_display(subject)} stands at {me.location}, not {origin}, Sire — "
                          f"reckoned from where he stands: " + answer)
            return answer
        if kind == "route":
            return _answer_route(world, player,
                                 str(question.get("place") or subject),
                                 str(question.get("origin") or ""),
                                 str(question.get("origin_said") or ""))
        if kind == "how_take":
            return _answer_how_take(world, player, str(question.get("place") or subject))
        if kind == "how_find":
            return _answer_how_find(world, player, subject)
        if kind == "how_stop":
            return _answer_how_stop(world, player, subject)
        if kind == "what_if":
            _named = str(question.get("marshal") or "")
            _foreign = bool(question.get("marshal_foreign"))
            if question.get("subject_type") == "region":
                return _answer_what_if_region(world, player, subject, _named,
                                              _foreign)
            if _named:
                return _answer_what_if(world, player, subject, _named, _foreign)
            return _answer_what_if(world, player, subject)
        if kind == "can_build":
            where = subject or _first_own_region_with_a_corps(world, player)
            if not where:
                # AAR-18: the executor's gate needs no corps.
                where = _first_own_region_that_can_build(world, player)
                if where:
                    return ("No corps of ours stands on our own soil, "
                            "Sire, but ground is broken without one. "
                            + _answer_can_build(world, player, where))
                if world.get_nation_regions(player):
                    return "Nothing can be built on our soil today, Sire."
            if not where:
                return ("No corps of ours stands on our own soil, Sire — "
                        "there is nowhere to break ground.")
            return _answer_can_build(world, player, where)
        if kind == "price":
            return _answer_price(world, player, subject)
        if kind == "options":
            return _answer_options(world, player)
        if kind == "own_army":
            return _answer_own_army(world, player)
        if kind == "points":
            return _answer_points(world, player, str(question.get("lead") or ""))
        # CRT-7 / AAR-17: the war question and its kin.
        if kind == "wars":
            return _answer_wars(world, player)
        if kind == "allies":
            return _answer_allies(world, player)
        if kind == "safe":
            return _answer_safe(world, player, subject)
        if kind == "truce_clock":
            return _answer_truce_clock(world, player, subject)
        if kind == "road_home":
            return _answer_road_home(world, player, subject)
        if kind == "truce_terms":
            return _answer_truce_terms(world, player, subject)
        if kind == "war_effort":
            return _answer_war_effort(world, player)
        if kind == "news":
            return _answer_news(world, player)
    except Exception as exc:  # the desk must never break the status verb
        report(exc, "question_desk.answer_board_question: the desk")  # TURN-4 (T0-A)
        return None
    return None
