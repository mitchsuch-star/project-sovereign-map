"""Row FUN, Session FUN-6 (December 19, 2026) — the typed line, part 2.

S16 answered the plain typed questions a first player asks, and filed the
ones it did not (`docs/BUG_FIXES.md` S16-1 … S16-16). This module answers
them, each from what a screen already shows:

  * ONE reading — `read(asked)`, asked by the state desk's own row seam
    (`state_desk._plain_question_fun6`) with the classifier's reading of the
    line — and ONE answer, `answer(world, question)`, for its kinds (`KINDS`);
  * the first-contact desk's two new kinds: `how_to` (how do I recruit / move
    / get gold / end my turn / make peace — two or three sentences naming the
    order and the button, never a section of the manual) and `cheek` (an
    insult said to Berthier, answered in character in one line, free).

Golden rule 6: every answer reads the board and none of them changes it.
The fog (R5): an enemy is named only where the map shows him (`in_sight`).
Golden rule 11: every answer in everyday words; Berthier's own voice only
inside his quoted line.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from backend.errors import report

KINDS = frozenset({"lost_place", "land", "which_marshal", "marshal_safe", "allies_where",
                   "fog", "nature", "supply_all", "weakest_foe", "most_worn",
                   "weigh_court", "forts", "threatens_me"})

# ── the lands that are no single province (S16-2) ─────────────────────────
# A player says "Italy", "Germany", "Spain": the board knows provinces and
# courts, and in 1805 Italy and Germany are neither. Each land is the
# provinces of the shipped map that a reader of the period would call by
# that name (`tests/test_fun6_the_typed_line_part_2.py` pins that every one
# is a province of the map).
LANDS: Dict[str, Dict[str, object]] = {
    "italy": {"name": "Italy", "words": ("italy", "the italian lands", "the italian states"),
              "provinces": ("Piedmont", "Milan", "Rome", "Naples", "Cagliari")},
    "germany": {"name": "Germany", "words": ("germany", "the germanies", "the german lands",
                                             "the german states", "the rhine"),
                "provinces": ("Rhineland", "Westphalia", "Hanover", "Brunswick", "Oldenburg",
                              "East Frisia", "Osnabruck", "Frankfurt", "Nassau", "Franconia",
                              "Swabia", "Munich", "Dresden", "Berlin", "Brandenburg",
                              "Pomerania", "Silesia", "Stralsund", "Holstein")},
    "spain": {"name": "Spain", "words": ("spain", "iberia", "the peninsula"),
              "provinces": ("Madrid", "Aragon", "Asturias", "Leon", "Galicia", "Andalusia",
                            "Cartagena", "Balearics")},
    "poland": {"name": "Poland", "words": ("poland", "the polish lands"),
               "provinces": ("Posen", "Vilna", "Lithuania", "Volhynia", "Podolia")},
    "england": {"name": "England", "words": ("england",),
                "provinces": ("London", "Cornwall", "Wessex", "Midlands", "East Anglia",
                              "Northumbria")},
    "ireland": {"name": "Ireland", "words": ("ireland",),
                "provinces": ("Munster", "Ulster")},
    "norway": {"name": "Norway", "words": ("norway",),
               "provinces": ("Nordland", "Trondheim")},
    "low_countries": {"name": "the Low Countries",
                      "words": ("the low countries", "belgium", "the netherlands"),
                      "provinces": ("Flanders", "Brabant", "Amsterdam", "Friesland",
                                    "Gelderland")},
    "balkans": {"name": "the Balkans", "words": ("the balkans", "balkans"),
                "provinces": ("Croatia", "Albania", "Epirus", "Rumelia", "Constantinople")},
    "north_africa": {"name": "North Africa", "words": ("north africa", "africa", "the barbary coast"),
                     "provinces": ("Morocco", "Oran", "Algiers", "Tripoli", "Egypt")},
}

_ABOUT = r"(?:in|from|of|at|across|around|throughout|over)"
_LAND_ASKED_RE = re.compile(
    r"\b(?:going on|happening|happened|the situation|situation|the news|any news|news"
    r"|state of (?:things|affairs|play)|the state of|what(?:'s| is) up|status|the front"
    r"|the war|the fighting|who(?:'s| is) (?:there|in)|what(?:'s| is) (?:there|in))\b"
    r"|^(?:what|how) about\b|^how (?:are|is) (?:things|it|the war|the fighting)\b")


def _land_named(norm: str) -> str:
    for key, land in LANDS.items():
        for word in land["words"]:
            if re.search(r"(?:^(?:what|how) about |\b" + _ABOUT + r" )" + re.escape(str(word)) + r"\b", norm):
                return key
    return ""


# ── the reading ────────────────────────────────────────────────────────────

def _q(kind: str, subject: str = "", subject_type: str = "board", **extra) -> Dict:
    out = {"kind": kind, "subject": subject, "subject_type": subject_type}
    out.update(extra)
    return out


_US = r"(?:me|us|ours|france|my (?:army|armies|forces|marshals|corps)|our (?:army|armies|forces|marshals|corps))"
_WEIGHED_RE = re.compile(
    r"\b(?:stronger|weaker|bigger|smaller|larger|more powerful|outnumbers?|outnumbered)\b"
    r"|\b(?:than|to|with|vs|versus|against) " + _US + r"\b(?! (?:at|in) war)")
# "is Ney in trouble" keeps S16's card answer (the worried side: no yes or no)
_SAFE_WORDS = (r"\b(?:safe|in danger|threatened|at risk|exposed|in peril|under threat"
               r"|surrounded|cut off|outnumbered)\b")
_NATURE_WORDS_RE = re.compile(r"\b(?:bold|careful|to the letter)\b")
_NATURE_ASKED_RE = re.compile(
    r"\bmean|\bdo\b|\bdoes\b|\bdiffer|\bvs\b|\bversus\b|\bbetter\b|\bworse\b|\bwhat (?:is|are) (?:a |the )?"
    r"|\bnatures?\b|\bpersonalit|\bexplain\b|\beffect|\bwork\b|\bmatter\b")
_SUPPLY_RE = re.compile(r"\bsuppl(?:y|ies|ied)\b|\bfed\b|\bfeed(?:ing)?\b|\bfood\b|\bforag\w*"
                        r"|\bstarv\w*|\battrition\b|\bprovisions?\b|\brations?\b")
_WORN_RE = re.compile(
    r"\b(?:tired|tiredest|most tired|exhausted|worn|worn out|weary|wear(?:y|iest)|fatigued|battered"
    r"|lowest morale|worst morale|most beaten|spent|fresh(?:est)?|least tired)\b")
_FORT_RE = re.compile(r"\bforts?\b|\bfortress(?:es)?\b|\bfortified\b|\bfortifications?\b"
                      r"|\bwalls\b|\bdefen[cs]e works\b|\bdefences\b|\bdefenses\b")


def read(asked: Dict) -> Optional[Dict]:
    """The FUN-6 kind of a line the state desk could not place, or None.
    `asked` is the state desk's own reading (`state_desk._asked`)."""
    a = asked
    norm = str(a.get("norm") or "")

    def has(pattern: str) -> bool:
        return re.search(pattern, norm) is not None

    place, marshal, court = a.get("first_place") or "", a.get("first_marshal") or "", a.get("first_court") or ""
    question = has(r"^(?:so |and |but |ok |okay |well )?(?:how|what|who|whom|which|why|where|when|is|are|am|do|does"
                   r"|did|has|have|can|could|will|would|any|tell me|should)\b")
    # S16-1: "why did I lose Swabia" — the record of the loss.
    if place and not has(r"\bbattle|\bfight") and (
            has(r"\b(?:why|how|when) (?:did|have|has|had|was|were) (?:i|we|france|it|they)\b.*\blos[et]\b")
            or has(r"\bwho (?:took|captured|seized|has taken|had taken|won|got)\b.*\bfrom (?:me|us|france)\b")
            or has(r"\b(?:why|how) (?:is|was) .* (?:lost|gone|taken)\b")):
        return _q("lost_place", place, "region")
    # S16-3: "which marshal should I use" — no task named.
    if not a.get("ours") and not a.get("foes") and not place and has(
            r"^(?:so |and |ok |okay |well )?(?:which|what|who|whom)(?: (?:marshal|general|commander|corps|one|man)s?"
            r"| of (?:my|our) (?:marshals|generals|men|commanders))? (?:should|shall|do|would|could|can|must|ought to)"
            r" (?:i|we) (?:use|send|pick|choose|employ|rely on|put forward|deploy|lead with|go with|field|trust)"
            r"(?: (?:first|now|today|next|here|most|then|this turn))?$"
            r"|^who(?:'s| is) (?:my|our) best (?:marshal|general|commander)$"
            r"|^(?:which|what) (?:marshal|general|commander) is (?:the )?best$"):
        return _q("which_marshal")
    # S16-9: "is Ney safe" — the man's own ground.
    if marshal and not place and not a.get("foes") and has(_SAFE_WORDS) and question:
        return _q("marshal_safe", marshal, "marshal")
    # S16-9: "where are my allies".
    if not a.get("courts") and has(
            r"\b(?:where|who|which|what) (?:are|is) (?:my|our) (?:allies|ally|friends|vassals|satellites|clients)\b"
            r"|\bwho (?:are|is) (?:on )?(?:my|our) side\b|\bwho (?:are|is) allied (?:with|to) (?:us|me|france)\b"
            r"|\bdo (?:i|we) have (?:any )?(?:allies|friends)\b|^(?:my|our) allies$"
            r"|\bwho (?:are|is) (?:my|our) (?:allies|ally|friends)\b"):
        return _q("allies_where")
    # S16-10: "what is fog of war" / "why can't I see the enemy army".
    if has(r"\bfog\b") and question or has(
            r"^(?:so |and |but )?why (?:can't|cannot|can not|don't|do not|can i not|do i not) (?:i |we )?(?:see|find|spot)\b"
            r"|^why (?:is|are) (?:the )?(?:enemy|enemies|map|provinces?|they|it|everything) (?:hidden|grey|gray|dark|unknown|invisible)\b"):
        return _q("fog", why=has(r"^(?:so |and |but )?why\b"))
    # S16-11: "what does Bold mean for a marshal" / "Bold vs Careful".
    if not a.get("ours") and _NATURE_WORDS_RE.search(norm) and _NATURE_ASKED_RE.search(norm):
        return _q("nature", words=[w for w in ("bold", "careful", "to the letter") if re.search(r"\b" + w + r"\b", norm)])
    if not a.get("ours") and has(r"\b(?:natures?|personalit(?:y|ies))\b") and has(
            r"\bmarshals?\b|\bgenerals?\b|\bwhat\b|\bmean\b|\bdo\b"):
        return _q("nature", words=[])
    # S16-12: "how are my supplies".
    if not place and not marshal and question and _SUPPLY_RE.search(norm) and not has(
            r"\bdepots?\b|\bcost|\bbuild|\bprice|\bline of\b|\bwhat is supply\b|\bhow does supply\b"):
        return _q("supply_all")
    # S16-13: "who is the weakest enemy general" / "which of my guys is the tiredest".
    if has(r"\b(?:weakest|smallest|feeblest|least dangerous|least strong|easiest)\b") and has(
            r"\b(?:enemy|enemies|foe|foes|their|opponents?|opposing)\b") or (court and court != a.get("player")
                                                                           and has(r"\b(?:weakest|smallest|feeblest)\b")
                                                                           and has(r"\b(?:general|marshal|commander|corps|army)\b")):
        if has(r"\b(?:general|marshal|commander|corps|army|armies|target|force|forces|one|man)\b"):
            return _q("weakest_foe", court, "nation" if court else "board")
    if not marshal and _WORN_RE.search(norm) and has(r"\b(?:my|our|which|who|whom)\b") and (
            has(r"\b(?:marshals?|generals?|guys|men|corps|commanders?|troops|armies|army|of them|one)\b")
            or has(r"^(?:who|which)\b")):
        return _q("most_worn", fresh=has(r"\bfresh(?:est)?\b|\bleast tired\b"))
    # S16-14: "is Austria stronger than me".
    if court and _WEIGHED_RE.search(norm) and (len(a.get("courts") or []) == 1 or has(r"\b" + _US + r"\b")):
        return _q("weigh_court", court, "nation")
    # S16-15: "any forts in Rhineland?" / "is Rhineland fortified".
    if place and _FORT_RE.search(norm) and not has(r"^(?:build|repair|fortify|raze|demolish|destroy)\b") and (
            question or has(r"^forts? (?:in|at)\b")):
        return _q("forts", place, "region")
    # S16-16: "who threatens me".
    if not place and has(
            r"^(?:so |and )?(?:who|what|which (?:enemy|enemies|corps|armies|courts?))(?:'s| is| are)? "
            r"(?:threaten\w*|endanger\w*|menac\w*|a (?:threat|danger) to)(?: (?:me|us|france|my \w+|our \w+))?$"
            r"|\bwho (?:could|can|might|will) (?:attack|hit|strike|reach) (?:me|us|france)\b"
            r"|^(?:am i|are we|is france) (?:in danger|threatened|under threat|at risk)$"
            r"|\bwhat are the (?:threats|dangers)\b|^any threats\b|\bwhere (?:is|are) the (?:danger|threats?)\b"
            r"|^(?:who|what) is (?:the )?(?:biggest|greatest|main|worst) (?:threat|danger)(?: to (?:me|us|france))?$"):
        return _q("threatens_me")
    # S16-2: "what is going on in Italy".
    land = _land_named(norm)
    if land and not a.get("ours") and (_LAND_ASKED_RE.search(norm) or has(r"^(?:what|how) about\b")):
        return _q("land", land, "land")
    return None


# ── the answers ────────────────────────────────────────────────────────────

def answer(world, question: Optional[Dict]) -> Optional[str]:
    if not question or world is None:
        return None
    kind = str(question.get("kind") or "")
    subject = str(question.get("subject") or "")
    if kind == "lost_place":
        return _answer_lost(world, subject)
    if kind == "land":
        return _answer_land(world, subject)
    if kind == "which_marshal":
        return _answer_which_marshal(world)
    if kind == "marshal_safe":
        return _answer_marshal_safe(world, subject)
    if kind == "allies_where":
        return _answer_allies(world)
    if kind == "fog":
        return fog_answer(world, why=bool(question.get("why")))
    if kind == "nature":
        return _answer_nature(world, list(question.get("words") or []))
    if kind == "supply_all":
        return _answer_supply(world)
    if kind == "weakest_foe":
        return _answer_weakest_foe(world, subject)
    if kind == "most_worn":
        return _answer_most_worn(world, fresh=bool(question.get("fresh")))
    if kind == "weigh_court":
        return _answer_weigh(world, subject)
    if kind == "forts":
        return _answer_forts(world, subject)
    if kind == "threatens_me":
        return _answer_threatens(world)
    return None


def _desk():
    from backend.ai import state_desk
    return state_desk


def _shown(name: str) -> str:
    return _desk()._display(name)


def _court(world, tag: str, *, start: bool = False) -> str:
    return _desk()._court(world, tag, start=start)


def _join(names: List[str]) -> str:
    return _desk()._join(list(names))


def _player(world) -> str:
    return str(getattr(world, "player_nation", "") or "")


def _seen(world, man) -> bool:
    from backend.game_logic.intel_surfaces import in_sight
    return in_sight(world, _player(world), man)


def _force(world, man) -> str:
    """A corps' size as the map shows it: the count at FULL, the band at PARTIAL."""
    from backend.game_logic.threats import _force_words
    return _force_words(world, man)


# S16-1 ────────────────────────────────────────────────────────────────────

_HOW_TAKEN = {"plunder": "by force, and plundered it", "secure": "by force",
              "liberated": "and called it a liberation", "handed back": "by a treaty that handed it back",
              "charge": "by force"}


def _answer_lost(world, place: str) -> str:
    player = _player(world)
    region = world.get_region(place)
    holder = str(getattr(region, "controller", "") or "") if region is not None else ""
    log = list(getattr(world, "event_log", None) or [])
    for row in reversed(log):
        kind = str(row.get("type") or "")
        turn = int(row.get("turn", 0) or 0)
        if (kind == "region_captured" and row.get("region") == place
                and row.get("captured_from") == player):
            by = str(row.get("captured_by") or "")
            how = _HOW_TAKEN.get(str(row.get("method") or ""), "by force")
            # a battle there that same turn is the record's "by a battle";
            # none, and the record says only that his corps took it
            fought = any(str(r.get("type") or "") == "battle"
                         and str(r.get("location") or r.get("region") or "") == place
                         and int(r.get("turn", 0) or 0) == turn for r in log)
            why = (f"after a battle there that turn" if fought
                   else "his corps marched in; the record names no battle for it")
            line = (f"{_court(world, by, start=True)} took {place} from us on turn {turn}, "
                    f"{how}, Sire — {why}.")
            return line + _now_held(world, place, holder, player)
        if (kind == "peace_ratified" and place in (row.get("territory_lost") or [])):
            other = next((n for n in (row.get("proposer_nation"), row.get("target_nation"))
                          if n and n != player), "")
            line = (f"{place} was given up by treaty on turn {turn}, Sire — the peace with "
                    f"{_court(world, other)} ceded it.")
            return line + _now_held(world, place, holder, player)
    if holder == player:
        return f"{place} is ours, Sire — it has not been lost."
    return (f"The record holds no loss of {place}, Sire: it was never ours in this campaign. "
            f"It is {_desk()._possessive(_court(world, holder))}." if holder
            else f"The record holds no loss of {place}, Sire.")


def _now_held(world, place: str, holder: str, player: str) -> str:
    if holder == player:
        return f" It is ours again now."
    if holder:
        from backend.ai.counsel import surface_pointer
        log = surface_pointer("log")
        return (f" Today it is {_desk()._possessive(_court(world, holder))}. "
                f"{log[:1].upper() + log[1:]} has the day.")
    return ""


# S16-2 ────────────────────────────────────────────────────────────────────

def _answer_land(world, key: str) -> str:
    land = LANDS.get(key)
    if not land:
        return ""
    player = _player(world)
    names = [n for n in land["provinces"] if world.get_region(n) is not None]
    title = str(land["name"])
    head = f"{title[:1].upper()}{title[1:]} is no single province on this map, Sire — it is {_join(names)}."
    ours = [m for m in _desk()._standing(world) if m.location in names]
    lines = [head]
    if ours:
        lines.append("Ours there: " + "; ".join(
            f"{_shown(m.name)}, {int(m.strength):,} men at {m.location}" for m in ours) + ".")
    else:
        lines.append("No corps of ours stands there.")
    foreign = sorted((m for m in world.marshals.values()
                      if m.location in names and _seen(world, m)),
                     key=lambda m: (not world.is_at_war(player, m.nation), m.location, m.name))
    if foreign:
        rows = []
        for m in foreign[:6]:
            tag = "at war with us" if world.is_at_war(player, m.nation) else "not at war with us"
            rows.append(f"{_shown(m.name)} of {_court(world, m.nation)} ({_force(world, m)}) "
                        f"at {m.location}, {tag}")
        more = f", and {len(foreign) - 6} more" if len(foreign) > 6 else ""
        lines.append("In sight: " + "; ".join(rows) + more + ".")
    else:
        lines.append("No foreign corps there is in sight.")
    held: Dict[str, List[str]] = {}
    for n in names:
        held.setdefault(str(getattr(world.get_region(n), "controller", "") or ""), []).append(n)
    holds = [("we hold" if c == player else f"{_court(world, c)} holds") + f" {_join(p)}"
             for c, p in held.items() if c]
    lines.append("Who holds it: " + "; ".join(holds) + ".")
    fights = _fighting_in(world, set(names))
    lines.append(fights or "No battle there is on our record yet.")
    return " ".join(lines)


def _fighting_in(world, names: set) -> str:
    """The last battles in `names` on the campaign log's own fog filter."""
    from backend.campaign_log import filter_campaign_log, format_event_oneliner
    rows = list(getattr(world, "event_log", None) or [])[-400:]
    try:
        rows = list(filter_campaign_log(rows, world) or [])
    except Exception as exc:
        report(exc, "plain_answers._fighting_in: filter_campaign_log")
        rows = []
    hits = []
    for r in reversed(rows):
        kind = str(r.get("type") or "")
        if "battle" not in kind and kind != "region_captured":
            continue
        where = str(r.get("region") or r.get("location") or "")
        if where in names:
            hits.append(r)
        if len(hits) >= 3:
            break
    if not hits:
        return ""
    said = []
    for r in hits:
        try:
            said.append(f"turn {int(r.get('turn', 0) or 0)}: {format_event_oneliner(r, world=world)}")
        except Exception as exc:
            report(exc, "plain_answers._fighting_in: format_event_oneliner")
    return ("Lately there: " + "; ".join(said) + ".") if said else ""


# S16-3 ────────────────────────────────────────────────────────────────────

_TASKS = (("shock", "an assault"), ("defense", "a defence"), ("tactical", "the open field"),
          ("administration", "the levies"))


def _answer_which_marshal(world) -> str:
    desk = _desk()
    rows = [m for m in desk._standing(world)
            if str(getattr(getattr(m, "personality", ""), "value", getattr(m, "personality", ""))
                   or "").lower() != "sovereign"]   # the Emperor is the player, not a marshal
    if not rows:
        return "No marshal of ours stands in the field, Sire."

    def val(m, skill):
        try:
            return int(m.get_effective_skill(skill))
        except Exception as exc:
            report(exc, "plain_answers._answer_which_marshal: get_effective_skill")
            return int((getattr(m, "skills", None) or {}).get(skill, 5) or 5)
    picks = []
    for skill, word in _TASKS:
        top = max(rows, key=lambda m: (val(m, skill), int(m.strength)))
        picks.append(f"for {word}, {_shown(top.name)} ({skill} {val(top, skill)} of 10)")
    line = "For what, Sire? " + "; ".join(picks)[:1].upper() + "; ".join(picks)[1:] + "."
    from backend.ai.first_contact import _counsel
    counsel = [c for c in _counsel(world) if any(_shown(m.name) in c for m in rows)]
    if counsel:
        line += f" This morning I would send '{counsel[0]}'."
    return line + " Name the task for the full ranking: 'which marshal is best for attacking Mack'."


# S16-9 ────────────────────────────────────────────────────────────────────

def _answer_marshal_safe(world, name: str) -> str:
    me = _desk()._own(world, name)
    if me is None:
        return f"{_shown(name)} leads no corps of ours, Sire."
    if getattr(me, "captured_by", ""):
        return f"{_shown(me.name)} is a prisoner of {_court(world, me.captured_by)}, Sire."
    from backend.ai.question_desk import _answer_safe
    said = _answer_safe(world, _player(world), me.location) or ""
    bits = []
    if getattr(me, "retreating", False):
        bits.append("he is falling back")
    if getattr(me, "broken", False):
        bits.append("his corps is broken")
    state = f" ({', '.join(bits)})" if bits else ""
    return f"{_shown(me.name)} stands at {me.location}{state}. {said}".strip()


def _answer_allies(world) -> str:
    """"where are my allies" — the courts the older "who are my allies"
    answer names (`question_desk._answer_allies`: `are_allies`, and every
    client whose lord is us), each with where its corps stand in sight."""
    player = _player(world)
    allied = [t for t in world.get_active_nations() if t != player and world.are_allies(player, t)]
    clients = [str(t) for t, row in (getattr(world, "vassals", None) or {}).items()
               if str((row or {}).get("lord") or "") == player and str(t) not in allied]
    if not allied and not clients:
        return ("We have no ally today, Sire. An alliance is offered in the Cabinet (press F1): "
                "pick the court and choose Propose Alliance.")
    parts = []
    for tag in allied + clients:
        corps = [m for m in world.marshals.values() if m.nation == tag and _seen(world, m)]
        where = (_join([f"{_shown(m.name)} at {m.location} ({_force(world, m)})" for m in corps[:3]])
                 if corps else "no corps of theirs in sight")
        what = "our client" if tag in clients else "our ally"
        parts.append(f"{_court(world, tag, start=True)}, {what} — {where}")
    from backend.ai.counsel import surface_pointer
    return "Sire: " + "; ".join(parts) + f". {surface_pointer('courts')} has their terms."


# S16-10 ───────────────────────────────────────────────────────────────────

def fog_answer(world=None, *, why: bool = False) -> str:
    """The fog of war in a few sentences — the help's own rule (the Codex's
    "Fog of war" entry), with what a scout and a watchtower add and where the
    map shows it."""
    from backend.models.intel import FRESH_TURNS
    head = ("Because it stands in the fog of war, Sire. You" if why else "The fog of war, Sire: you")
    example = ""
    if world is not None:
        player = _player(world)
        for m in _desk()._standing(world):
            here = world.get_region(m.location)
            near = [n for n in (getattr(here, "adjacent_regions", None) or [] if here else [])
                    if getattr(world.get_region(n), "controller", None) not in (None, player)]
            if near:
                example = f" ('{_shown(m.name)}, scout {near[0]}', one action)"
                break
    return (head + " are told only what your army can see; the battles and the marches always "
            "use the true board. Your own provinces and the ground next to your corps are seen in "
            "part — someone is there, and roughly how many; where a corps of ours stands is seen in "
            f"full, and so is a province you scouted or fought in, for {FRESH_TURNS} turns. To see "
            f"further, scout{example} or build a watchtower on your border, which shows the provinces "
            "beside it. On the map a force seen through the fog has no count on its marker: hover it "
            "for a rough size.")


# S16-11 ───────────────────────────────────────────────────────────────────

def _pct(value: float) -> str:
    return f"{int(round(float(value) * 100))}%"


def _nature_lines() -> Dict[str, str]:
    """Each nature's effect in play, read from the figures the game applies
    (`personality_modifiers`, through `marshal.get_*_modifier`)."""
    from backend.models import personality_modifiers as P
    ney, dav, gro = P.NEY_MODIFIERS, P.DAVOUT_MODIFIERS, P.GROUCHY_MODIFIERS
    base_fort = P.get_max_fortify_bonus("") if hasattr(P, "get_max_fortify_bonus") else 0.12
    bold = (f"Bold — attacks readily, even at worse odds, and hates to sit idle: "
            f"+{_pct(ney['base_attack_bonus'])} in every attack, "
            f"+{_pct(ney['aggressive_stance_attack_bonus'])} more in an Aggressive stance and "
            f"+{_pct(ney['drill_shock_bonus'])} more after a drill; but "
            f"−{_pct(ney['aggressive_stance_defense_penalty'])} in defence in an Aggressive stance, "
            f"−{_pct(ney['defensive_stance_defense_penalty'])} from a Defensive stance, and he digs in "
            f"only to +{_pct(ney['max_fortify_bonus'])} (others +{_pct(base_fort)}).")
    careful = (f"Careful — holds good ground and attacks only when the odds are good: "
               f"+{_pct(dav['defensive_stance_defense_bonus'])} in a Defensive stance and "
               f"+{_pct(dav['outnumbered_defense_bonus'])} in defence when outnumbered; he digs in "
               f"faster (+{_pct(P.get_fortify_rate('cautious'))} a turn) and takes "
               f"+{_pct(dav['instant_fortify_bonus'])} at once when he does; he scouts "
               f"{int(dav['scout_range_bonus'])} province further; but "
               f"−{_pct(dav['bad_odds_attack_penalty'])} in an attack at worse than even odds and "
               f"−{_pct(dav['aggressive_stance_attack_penalty'])} in an Aggressive stance.")
    letter = (f"To the letter — does exactly what the order says, no more, no less: "
              f"+{_pct(gro['hold_position_defense_bonus'])} in defence while he holds his ground on "
              f"a hold order; he never improves on an order, nor strays from it.")
    return {"bold": bold, "careful": careful, "to the letter": letter}


def _answer_nature(world, words: List[str]) -> str:
    lines = _nature_lines()
    asked = [w for w in words if w in lines] or list(lines)
    from backend.display_names import nature_of
    who: Dict[str, List[str]] = {}
    for m in _desk()._standing(world):
        word = str(nature_of(m, world).get("nature") or "").lower()
        if word:
            who.setdefault(word, []).append(_shown(m.name))
    out = []
    for w in asked:
        men = who.get(w) or []
        out.append(lines[w] + (f" Ours: {_join(men)}." if men else " None of ours."))
    head = "A marshal's nature is how he fights and how he takes your orders, Sire. "
    return head + " ".join(out)


# S16-12 ───────────────────────────────────────────────────────────────────

def _answer_supply(world) -> str:
    player = _player(world)
    places = []
    for m in _desk()._standing(world):
        if m.location not in places:
            places.append(m.location)
    short, fed = [], 0
    for place in places:
        forecast = world.supply_forecast(place, player)
        if not forecast:
            continue
        if int(forecast.get("loss", 0) or 0) > 0:
            men = [_shown(m.name) for m in world.get_marshals_in_region(place)
                   if m.nation == player and int(m.strength) > 0]
            why = "short supply" if forecast.get("shortage") else "crowding — too many corps on one province"
            short.append((int(forecast["loss"]),
                          f"{place} ({_join(men)}) feeds {int(forecast['fed']):,}; the "
                          f"{int(forecast['standing']):,} men there would lose ~{int(forecast['loss']):,} "
                          f"a turn to {why}"))
        else:
            fed += 1
    if not short:
        return (f"Every corps of ours is fed, Sire — no province where they stand is short of "
                f"supply this turn. A march's reply warns before a corps goes somewhere that cannot feed it.")
    short.sort(key=lambda r: -r[0])
    total = sum(r[0] for r in short)
    head = ("One place where our corps stand is short of supply" if len(short) == 1
            else f"{len(short)} places where our corps stand are short of supply")
    rest = (f" The other {fed} {'place is' if fed == 1 else 'places are'} fed." if fed else "")
    return (f"{head}, Sire — ~{total:,} men lost a turn in all: " + "; ".join(r[1] for r in short)
            + ". Spread the corps out, or move them to richer ground." + rest)


# S16-13 ───────────────────────────────────────────────────────────────────

def _answer_weakest_foe(world, court: str) -> str:
    from backend.game_logic.threats import _shown_strength
    player = _player(world)
    foes = [m for m in world.get_visible_enemies(player)
            if int(getattr(m, "strength", 0) or 0) > 0 and (not court or m.nation == court)]
    if not foes:
        whom = _court(world, court) if court else "the enemy"
        return f"No corps of {whom} is in sight, Sire — scout to find one."
    foes.sort(key=lambda m: (_shown_strength(world, m), m.name))
    low = foes[0]
    rest = "; ".join(f"{_shown(m.name)} ({_force(world, m)}) at {m.location}" for m in foes[1:3])
    return (f"Of the enemy corps in sight, {_shown(low.name)} of {_court(world, low.nation)} is the "
            f"smallest, Sire — {_force(world, low)} at {low.location}."
            + (f" Then {rest}." if rest else "")
            + " Only the corps in sight are counted; scout for the rest.")


def _answer_most_worn(world, *, fresh: bool = False) -> str:
    rows = _desk()._standing(world)
    if not rows:
        return "No corps of ours stands in the field, Sire."

    def wear(m):
        return (int(bool(getattr(m, "broken", False))) * 2 + int(bool(getattr(m, "retreating", False))),
                -int(getattr(m, "morale", 0) or 0))
    rows.sort(key=wear, reverse=not fresh)
    if fresh:
        rows.sort(key=lambda m: -int(getattr(m, "morale", 0) or 0))
    top = rows[0]
    notes = []
    if getattr(top, "broken", False):
        notes.append("broken")
    if getattr(top, "retreating", False):
        notes.append("falling back")
    try:
        attacks = int((top.get_exhaustion_info() or {}).get("attacks_this_turn", 0) or 0)
    except Exception as exc:
        report(exc, "plain_answers._answer_most_worn: get_exhaustion_info")
        attacks = 0
    if attacks:
        notes.append(f"{attacks} attack{'s' if attacks != 1 else ''} this turn")
    extra = f", {', '.join(notes)}" if notes else ""
    then = ", ".join(f"{_shown(m.name)} {int(m.morale)}" for m in rows[1:4])
    if fresh:
        return (f"Morale is the measure of it, Sire: {_shown(top.name)} is the freshest, at morale "
                f"{int(top.morale)}{extra}. Then {then}.")
    return (f"Morale is the measure of wear, Sire: {_shown(top.name)} is the most worn, at morale "
            f"{int(top.morale)}{extra}. Then {then}.")


# S16-14 ───────────────────────────────────────────────────────────────────

def _answer_weigh(world, court: str) -> str:
    from backend.game_logic.threats import _shown_strength
    player = _player(world)
    ours = sum(int(m.strength) for m in world.get_player_marshals() if int(m.strength) > 0)
    corps = [m for m in world.marshals.values()
             if m.nation == court and int(getattr(m, "strength", 0) or 0) > 0]
    seen = [m for m in corps if _seen(world, m)]
    them = sum(_shown_strength(world, m) for m in seen)
    unseen = len(corps) - len(seen)
    name = _court(world, court, start=True)
    if not seen:
        weigh = (f"{name}: no corps of theirs is in sight, so I cannot weigh them, Sire. "
                 f"Our own army is {ours:,} men.")
    else:
        verdict = ("more than we can see of theirs" if ours > them
                   else "fewer than we can see of theirs" if ours < them else "about the same")
        weigh = (f"Our army is {ours:,} men, Sire — {verdict}: {name} shows about {them:,} in "
                 f"{len(seen)} corps in sight ("
                 + "; ".join(f"{_shown(m.name)} {_force(world, m)}" for m in seen[:4]) + ").")
    if unseen > 0:
        weigh += f" {name} fields {unseen} more corps we cannot see."
    from backend.ai.question_desk import _fleet_clause
    return weigh + _fleet_clause(world, player, court)


# S16-15 ───────────────────────────────────────────────────────────────────

def _answer_forts(world, place: str) -> str:
    from backend.models.intel import PARTIAL
    player = _player(world)
    region = world.get_region(place)
    if region is None:
        return f"I know no province {place}, Sire."
    ours = getattr(region, "controller", None) == player
    if not ours and not world.get_region_intel(place).visibility_at_least(PARTIAL):
        return (f"{place} is out of sight, Sire — whether it is fortified is not known. "
                f"Scout it to see its works.")
    works = [b for b in (getattr(region, "buildings", None) or []) if b.get("type") == "fortification"]
    if works:
        state = "damaged — it gives no cover until it is repaired" if works[0].get("damaged") else "standing"
        line = f"{place} has a fortification, Sire, and it is {state}."
    else:
        line = f"{place} has no fortification, Sire."
        if ours:
            from backend.models.region import BUILDING_TYPES
            cost = int((BUILDING_TYPES.get("fortification") or {}).get("gold_cost", 0) or 0)
            if cost:
                line += f" One can be built: 'build fortification in {place}' — {cost:,} gold."
    dug = [m for m in world.get_marshals_in_region(place)
           if m.nation == player and getattr(m, "fortified", False)]
    if dug:
        line += f" {_join([_shown(m.name) for m in dug])} {'is' if len(dug) == 1 else 'are'} dug in there."
    tower = str(getattr(region, "watchtower", "none") or "none")
    if tower == "active" and (ours or world.get_region_intel(place).visibility_at_least(PARTIAL)):
        line += " A watchtower stands there."
    return line


# S16-16 ───────────────────────────────────────────────────────────────────

def _answer_threatens(world) -> str:
    from backend.game_logic.threats import _shown_strength, in_danger
    player = _player(world)
    ours = {m.location: m for m in _desk()._standing(world)}
    rows = []
    for enemy in world.get_visible_enemies(player):
        if int(getattr(enemy, "strength", 0) or 0) <= 0 or not world.is_at_war(player, enemy.nation):
            continue
        here = world.get_region(enemy.location)
        near = [enemy.location] + list(getattr(here, "adjacent_regions", None) or [] if here else [])
        corps = [ours[n] for n in near if n in ours]
        soil = [n for n in near if (world.get_region(n) is not None
                                    and getattr(world.get_region(n), "controller", None) == player)]
        if not corps and not soil:
            continue
        steps = 0 if enemy.location in ours or enemy.location in soil else 1
        reach = []
        if corps:
            reach.append(_join([f"{_shown(m.name)} at {m.location}" for m in corps[:2]]))
        if soil:
            reach.append(f"{'from ' if corps else ''}our {_join(soil[:3])}")
        rows.append((steps, -_shown_strength(world, enemy),
                     f"{_shown(enemy.name)} of {_court(world, enemy.nation)} ({_force(world, enemy)}) at "
                     f"{enemy.location} — {'on' if steps == 0 else 'one march from'} " + ", and ".join(reach)))
    if not rows:
        return ("No enemy corps in sight can reach our soil or our corps in one march, Sire. "
                "Only what is in sight is counted; scout to see further.")
    rows.sort(key=lambda r: (r[0], r[1]))
    shown = [r[2] for r in rows[:6]]
    more = f" And {len(rows) - 6} more." if len(rows) > 6 else ""
    line = "In sight and within reach of us, nearest first, Sire: " + "; ".join(shown) + "." + more
    open_ground = [r for r in in_danger(world, player)]
    if open_ground:
        line += " Undefended: " + " ".join(str(r.get("line") or "") for r in open_ground[:3])
    return line


# ═══════════════════════════════════════════════════════════════════════════
# The first-contact desk's two kinds (`first_contact.first_contact_route`)
# ═══════════════════════════════════════════════════════════════════════════

_HOW = (r"(?:how\s+(?:do|can|could|should|would|shall|may)\s+(?:i|we|you|one)\s+|how\s+to\s+"
        r"|where\s+do\s+(?:i|we)\s+(?:go\s+to\s+)?)")
_HOW_TO_RES = (
    ("recruit", re.compile(
        r"^" + _HOW + r"(?:recruit|levy|conscript)(?:\s+(?:more\s+|new\s+|some\s+|extra\s+)?"
        r"(?:men|troops|soldiers|infantry|cavalry|artillery|units?|regiments?))?$"
        r"|^" + _HOW + r"(?:get|raise|find|add|hire|train|build)\s+(?:more\s+|new\s+|some\s+|extra\s+)?"
        r"(?:men|troops|soldiers|recruits|an?\s+(?:bigger\s+|larger\s+)?army|a\s+bigger\s+army)$")),
    ("move", re.compile(
        r"^" + _HOW + r"(?:move|march)(?:\s+(?:my|the|our)\s+(?:army|armies|troops|men|corps|marshals?"
        r"|forces|units?|soldiers))?$")),
    ("gold", re.compile(
        r"^" + _HOW + r"(?:get|make|earn|raise|find|gain)\s+(?:more\s+|some\s+|enough\s+)?"
        r"(?:gold|money|income|cash|funds)$")),
    ("end_turn", re.compile(
        r"^" + _HOW + r"(?:end|finish|pass|close|complete|skip)\s+(?:my\s+|the\s+|this\s+|a\s+)?"
        r"(?:turn|day|round)$")),
    ("peace", re.compile(
        r"^" + _HOW + r"(?:make|get|sue\s+for|ask\s+for|negotiate|have|seek|propose|offer|sign)\s+"
        r"(?:a\s+|the\s+)?peace(?:\s+(?:treaty|deal))?(?:\s+with\s+(?P<court>[a-z' -]+))?$"
        r"|^" + _HOW + r"(?:end|stop|finish)\s+(?:a|the|this|my)\s+war(?:\s+with\s+(?P<court2>[a-z' -]+))?$")),
)


def how_to_route(line: str) -> Optional[Dict]:
    """`{"topic", "court"}` when `line` (the desk's text: address stripped,
    lowercase, no trailing punctuation) asks how to do one of the five
    first things, else None."""
    for topic, rx in _HOW_TO_RES:
        m = rx.match(line or "")
        if m:
            groups = m.groupdict()
            court = (groups.get("court") or groups.get("court2") or "").strip()
            return {"topic": topic, "court": court}
    return None


def _counsel_line(world, starts: str) -> str:
    if world is None:
        return ""
    from backend.ai.first_contact import _counsel
    for line in _counsel(world, limit=6):
        if line.lower().startswith(starts):
            return line
    return ""


def how_to_answer(asked: str, world) -> str:
    from backend.ai.first_contact import _desk_text
    found = how_to_route(_desk_text(asked)) or {"topic": "recruit", "court": ""}
    topic = found["topic"]
    if topic == "recruit":
        example = _counsel_line(world, "recruit ")
        typed, price = (example.split(" — ", 1) + [""])[:2] if example else ("recruit infantry in Paris", "")
        return ("Click one of your provinces on the map and press Infantry, Cavalry or Artillery on its "
                "Recruit row — each button says its price before you press it. Or type it: "
                f"'{typed}'" + (f" ({price} today)" if price else "") + ". A levy costs gold and one admin "
                "action, and the men join a corps of yours standing in that province, so one must be there.")
    if topic == "move":
        example = (_counsel_line(world, "") if world is not None else "")
        example = next((c for c in ([example] if example else []) if " march to " in c), "") or \
            _first_march(world) or "Davout, march to Lorraine"
        return (f"Type the marshal and the place: '{example}' — he marches on by himself, a step each "
                f"turn, until he arrives. Or click the province you want on the map: under SEND A CORPS "
                f"HERE its panel lists each corps that can go, with its price and how long it takes.")
    if topic == "gold":
        from backend.models.region import BUILDING_TYPES
        market = int((BUILDING_TYPES.get("market") or {}).get("gold_cost", 0) or 0)
        from backend.ai.counsel import surface_pointer
        return ("Gold comes in each turn from the provinces you hold, so every province taken raises it. "
                f"A market adds to a city's income ('build market at Paris' — {market:,} gold, one admin "
                "action), and a treaty of open borders or better, made in the Cabinet (F1), brings trade "
                f"every turn. What comes in and goes out is on {surface_pointer('economy')}.")
    if topic == "end_turn":
        return ("Press End Turn beside the command box (or E), or type 'end turn'. The marches you have "
                "ordered go on, the other courts make their moves, and the turn's report opens.")
    # peace
    court_tag = _court_named(world, found.get("court") or "")
    if world is not None and court_tag:
        whom = f"pick {_court(world, court_tag)}"
    elif world is not None:
        at_war = sorted(world.get_nations_at_war_with(_player(world)) or [])
        whom = ("pick the court (we are at war with " + _join([_court(world, t) for t in at_war]) + ")"
                if at_war else "pick the court")
    else:
        whom = "pick the court"
    return ("Diplomacy is done in the Cabinet: press ⚖ The Cabinet beside the command box (or F1), "
            f"{whom} and choose an offer under END THE WAR — each shows what it asks and how far it "
            "stands from being accepted before you send it. A court makes peace more readily when the "
            "war is going your way.")


def _first_march(world) -> str:
    if world is None:
        return ""
    from backend.ai.first_contact import _counsel
    return next((c for c in _counsel(world, limit=6) if " march to " in c), "")


def _court_named(world, phrase: str) -> str:
    if world is None or not phrase:
        return ""
    from backend.ai.question_desk import _resolve_nation
    try:
        return str(_resolve_nation(phrase, list(world.get_active_nations())) or "")
    except Exception as exc:
        report(exc, "plain_answers._court_named: _resolve_nation")
        return ""


_CHEEK_RE = re.compile(
    r"^(?:(?:you(?:'re|\s+are|\s+r)?|u\s+r|ur|berthier(?:\s+is|,?\s+you(?:'re|\s+are)))\s+"
    r"(?:(?:such|so|a|an|really|very|totally|completely|utterly|the\s+worst|truly|just)\s+)*"
    r"(?:fool|idiot|moron|imbecile|dolt|clown|buffoon|useless|incompetent|stupid|dumb|hopeless"
    r"|worthless|pathetic|terrible|awful|slow|lazy|disgrace|traitor|coward|joke|failure|fired"
    r"|dismissed|bad\s+at\s+(?:this|your\s+job))"
    r"(?:\s+(?:at\s+this|at\s+your\s+job))?"
    r"|shut\s+up|you\s+suck|(?:stupid|useless)\s+(?:berthier|staff|man)"
    r"|idiot|fool|moron|imbecile)"
    r"(?:[,\s]+(?:berthier|sire|old\s+man|man|my\s+friend))*"
    r"(?:\s+(?:please|now|then|again|already))*$", re.IGNORECASE)
_DISMISSED_RE = re.compile(r"\b(?:fired|dismissed)\b", re.IGNORECASE)


def is_cheek(line: str) -> bool:
    return bool(_CHEEK_RE.match(line or ""))


def cheek_answer(asked: str) -> str:
    """One line in character, free; it says nothing was done."""
    if _DISMISSED_RE.search(asked or ""):
        return ('Berthier bows stiffly. "Then I serve until my successor is named, Sire. '
                'Your next order?"')
    return ('Berthier does not look up from the maps. "As you say, Sire. The staff awaits '
            'your next order all the same."')
