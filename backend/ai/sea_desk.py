"""Row FUN, S16 (FUN5-81, December 14, 2026) — the sea desk.

The user's play of FUN-5, in his words: "how do you move navy to strait".
Typed into the game, that line opened the whole Admiralty reference; "move
the fleet to the Mediterranean" answered "Region 'Mediterranean' not found";
"why is the Strait of Messina closed" drew Berthier's shrug. Nothing on the
board moves a fleet, and a strait's own hover holds the answer — this desk
says so in a few sentences, free, from the ONE source the map reads
(`seas.strait_rows`, `seas.sea_rows`, `seas.fleet_seas`).

  route(line)          -> {"what": "fleet_move" | "strait", "strait", "sea"} or None
  answer(world, asked) -> the answer, or None for a line the desk does not read

Routed from `first_contact.first_contact_route` (kind "the_sea"), so it runs
before the order chain and the syntax-question arm; answered by the help
executor through `first_contact.answer_first_contact`. Nothing is relayed and
no action is spent.

It fails closed (pinned in `tests/test_s16_the_sea_answers.py`):

* a fleet line is claimed only when a fleet is what the line moves, and the
  line names none of the Admiralty's own orders (home waters, a blockade, a
  recall, a diversion, a landing, a keel), no troops and no price;
* a strait line is claimed only as a QUESTION that opens the line (why / how
  / can / is / who / what / when…) or as "open the strait…" — never as an
  order to a marshal, whose name would open the line.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

# ── the vocabulary ───────────────────────────────────────────────────────

_SOFT = r"(?:(?:so|and|but|ok|okay|well|then)\s*,?\s+)?"
_ASK = (r"(?:how\s+(?:do|does|can|could|would|should)\s+(?:i|we|you|one)\s+"
        r"|how\s+to\s+|(?:can|could|may|should|do)\s+(?:i|we|you)\s+"
        r"|where\s+(?:do|can|should)\s+(?:i|we)\s+"
        r"|i\s+(?:want|need|would\s+like|wish)\s+to\s+|let\s+me\s+|let(?:'s|\s+us)\s+"
        r"|please\s+|why\s+can(?:'?t|not)\s+(?:i|we)\s+)?")
_FLEET = r"(?:fleets?|navy|navies|ships?|warships?|squadrons?)"
_OWNED = (r"(?:(?:the|my|our|a|an|some|more|all|all\s+(?:the|my|our)"
          r"|part\s+of\s+(?:the|my|our))\s+)?(?:(?:whole|entire|french|own|main|grand)\s+)?")
# a verb that always means "move it"
_MOVES = (r"(?:move|send|sail|relocate|transfer|deploy|redeploy|reposition|shift|steer"
          r"|dispatch)")
# a verb that means "move it" only with somewhere to go ("get ships" is a keel)
_CARRIES = r"(?:get|put|take|bring|post|base)"
_WHERE = (r"(?:to|into|in|on|onto|at|through|past|near|toward|towards|across|over"
          r"|around|off|east|west|north|south|there|here|closer)")

_FLEET_MOVE_RES = (
    re.compile(r"^" + _SOFT + _ASK + _MOVES + r"\s+" + _OWNED + _FLEET + r"\b"),
    re.compile(r"^" + _SOFT + _ASK + _CARRIES + r"\s+" + _OWNED + _FLEET + r"\s+" + _WHERE + r"\b"),
    # "how does the fleet get to the Mediterranean", "can my navy move"
    re.compile(r"^" + _SOFT + r"(?:how|why|when|where|can|could|does|do|will|is|are)\b"
               r"(?:\s+[\w']+){0,4}?\s+" + _OWNED + _FLEET + r"\s+"
               r"(?:(?:ever|even|actually|really|not|n't)\s+)?"
               r"(?:move|moves|moved|moving|relocate\w*|redeploy\w*"
               r"|(?:sail|sails|go|goes|get|gets)\s+" + _WHERE + r")\b"),
    # the order put to the fleet itself (S16, December 15): "Navy, move to the
    # Strait of Messina" was answered "Region 'Strait Of Messina' not found",
    # "Navy, march to Vienna" "Which marshal shall march to Vienna, Sire?"
    re.compile(r"^" + _SOFT + r"(?:the\s+)?(?:navy|fleet|squadron|admiral(?:ty)?)\s*[,:;]\s*"
               r"(?:please\s+)?(?:" + _MOVES + r"|go|march|head|advance|proceed|make\s+(?:for|sail))\b"),
)
# A landing, a keel, a price, a sortie — never this desk's. (The Admiralty's
# two postures and its other errands are asked of its own reader, in `route`:
# `naval.derive_posture`, `naval._OTHER_NAVAL_ERRAND_RE`.)
_NOT_A_MOVE_RE = re.compile(
    r"\b(?:port|feint|sortie|carr(?:y|ies|ying)|ferr(?:y|ies|ying)|transport\w*"
    r"|land|lands|landing|ashore|troops|men|corps|army|armies|soldiers"
    r"|build\w*|lay\s+down|keels?|cost|costs|price)\b")
_WHAT_IS_RE = re.compile(r"^" + _SOFT + r"what(?:'s|\s+is|\s+are)\s+(?:a\s+|the\s+)?straits?$")
# Row FUN, FUN-6 (S16-17): a line that names the fleet and no station the game
# knows — "fleet, put to sea" asked "There is no Marshal 'fleet'" and offered
# Soult; "set the fleet posture" and "order the fleet out" drew Berthier's
# shrug, naming marshals. Answered as the fleet's own: its two stations.
_NO_STATION_RES = (
    # the fleet addressed: "fleet, put to sea", "navy: set sail", "fleet, sortie out"
    re.compile(r"^" + _SOFT + r"(?:the\s+|my\s+|our\s+)?(?:navy|fleet|squadron)\s*[,:;]\s*"
               r"(?:please\s+)?(?:put\s+(?:out\s+)?to\s+sea|put\s+out|set\s+sail|go\s+out"
               r"|head\s+out|weigh\s+anchor|get\s+under\s+way|cast\s+off|take\s+station"
               r"|(?:take\s+|await\s+)?(?:your\s+)?orders?)\s*(?:now|at\s+once|please)?$"),
    # the station asked for with none named: "set the fleet posture", "change
    # the fleet's posture", "the fleet's station", "give the fleet an order"
    re.compile(r"^" + _SOFT + _ASK + r"(?:(?:set|change|pick|choose|give|alter|switch)\s+)?"
               + _OWNED + r"(?:fleet|navy|squadron)(?:'s|s'|s)?\s+(?:posture|station|stance|orders?)$"),
    re.compile(r"^" + _SOFT + _ASK + r"(?:give|issue)\s+" + _OWNED + r"(?:fleet|navy|squadron)\s+"
               r"(?:an?\s+|its\s+|her\s+|some\s+|new\s+)?(?:orders?|posture|station)$"),
    # "order the fleet out", "send the navy out", "put the fleet to sea"
    re.compile(r"^" + _SOFT + _ASK + r"(?:order|send|take|get|put)\s+" + _OWNED
               + r"(?:fleet|navy|squadron)\s+(?:out|to\s+sea|out\s+to\s+sea)"
               r"(?:\s+(?:now|at\s+once|please))?$"),
)

_QUESTION_RE = re.compile(
    r"^" + _SOFT + r"(?:why|how|can|could|may|is|are|was|were|who|what|when|which|where"
    r"|will|would|does|do)\b")
_OPEN_IT_RE = re.compile(
    r"^" + _SOFT + _ASK + r"(?:open|reopen|unblock|clear|force|free)\s+(?:up\s+)?"
    r"(?:the\s+|a\s+|that\s+|this\s+)?")
_STRAIT_WORD_RE = re.compile(r"\bstraits?\b")

_SEA_WORDS = (
    ("black sea", "black_sea"), ("mediterranean", "mediterranean"),
    ("the med", "mediterranean"), ("baltic", "baltic"), ("atlantic", "atlantic"),
    ("north sea", "atlantic"),
)
# "the sound" and "the belt" are everyday words: read only with their article,
# and only beside a word of crossing — "is the sound on" asks of the music
_NEEDS_ARTICLE = frozenset({"sound", "belt"})
_OF_CROSSING_RE = re.compile(
    r"\b(?:open|opens|opened|closed|shut|cross|crosses|crossed|crossing|straits?"
    r"|pass|passage|blocked|barred|holds?|held|march|army|armies|corps|fleets?|navy"
    r"|ships?|baltic|jutland|scania|schleswig)\b")
_OTHER_SPELLINGS = {"bosporus": "bosphorus", "oresund": "sound", "øresund": "sound",
                    "great belt": "belt", "messine": "messina"}


def _strait_words() -> Dict[str, str]:
    """{the word a player types -> the strait's own name}, read off the
    registry (`seas._data`): "messina" -> "the Strait of Messina"."""
    from backend.game_logic import seas
    out: Dict[str, str] = {}
    for row in seas._data()["straits"].values():
        name = str(row.get("name") or "")
        bare = re.sub(r"^the\s+(?:straits?\s+of\s+)?", "", name.lower()).strip()
        if bare:
            out[bare] = name
    for typed, bare in _OTHER_SPELLINGS.items():
        if bare in out:
            out[typed] = out[bare]
    return out


def _strait_named(line: str) -> str:
    """The strait `line` names, by its own name — '' for none."""
    for typed, name in sorted(_strait_words().items(), key=lambda kv: -len(kv[0])):
        everyday = typed in _NEEDS_ARTICLE
        lead = r"\bthe\s+(?:straits?\s+of\s+)?" if everyday else r"\b"
        if re.search(lead + re.escape(typed) + r"\b", line) and (
                not everyday or _OF_CROSSING_RE.search(line)):
            return name
    return ""


def _sea_named(line: str) -> str:
    for typed, sea in _SEA_WORDS:
        if re.search(r"\b" + re.escape(typed) + r"\b", line):
            return sea
    return ""


def _the_older_rule_reads_it(line: str) -> bool:
    """"Send the fleet to attack Swabia" — a fleet told to ATTACK on land has
    its own answer already ("The fleet is not a corps, Sire … a province is
    attacked by a marshal", DD0-19): asked of that rule's own reader, so the
    desk takes no line of its."""
    from backend.ai.llm_client import fleet_is_told_to_attack
    return fleet_is_told_to_attack(line)


def route(line: str) -> Optional[Dict]:
    """What `line` asks of the sea desk, or None. `line` is the desk's own
    reading of a typed line (`first_contact._desk_text`: Berthier's address
    stripped, one-spaced, lowercase, no trailing punctuation)."""
    line = str(line or "").strip().lower()
    if not line:
        return None
    strait, sea = _strait_named(line), _sea_named(line)
    any_strait = bool(strait) or bool(_STRAIT_WORD_RE.search(line))
    # S16-17: the fleet named with no station is read before a move — "send
    # the fleet out" asks for a station, not a voyage
    if not strait and not sea and any(rx.match(line) for rx in _NO_STATION_RES):
        from backend.game_logic import naval
        if naval.derive_posture(line) is None and not naval._OTHER_NAVAL_ERRAND_RE.search(line):
            return {"what": "no_station", "strait": "", "sea": "", "straits": False}
    if any(rx.match(line) for rx in _FLEET_MOVE_RES) and not _NOT_A_MOVE_RE.search(line):
        # the Admiralty's own reader has the first word: a line it reads as a
        # posture ("bring the fleet home", "station the fleet…") or as its
        # other errands (a diversion, an expedition) is its order, not ours
        from backend.game_logic import naval
        if _the_older_rule_reads_it(line):
            return None
        if naval.derive_posture(line) is None and not naval._OTHER_NAVAL_ERRAND_RE.search(line):
            return {"what": "fleet_move", "strait": strait, "sea": sea,
                    "straits": any_strait and not strait}
        return None
    if any_strait and (_QUESTION_RE.match(line) or _OPEN_IT_RE.match(line)):
        return {"what": "strait", "strait": strait, "sea": "", "straits": not strait,
                "define": bool(_WHAT_IS_RE.match(line))}
    return None


# ── the answers ──────────────────────────────────────────────────────────

_RULE = ("A fleet is never moved: it sails every sea where its country holds a "
         "dockyard, in full in each of them at once")
_A_STRAIT_IS = ("A strait is a narrow water an army marches across like a river, with "
                "no ships to carry it — closed only while an enemy fleet holds its sea.")
_NO_BOARD = ("No order moves a fleet, Sire. " + _RULE + ", and a ship built at any "
             "dockyard joins the one fleet. A closed strait opens by peace with the "
             "court whose fleet holds its sea, by more ships, by a dockyard taken on "
             "that sea, or by an ally whose fleet sails it.")


def _ours(world, player: str, seas_map: dict) -> str:
    """Where our own fleet counts, and what its piece on the map is."""
    from backend.game_logic import naval, seas
    own = naval.get_fleet(world, player)
    if own is None:
        return "We keep no navy."
    listed = seas.seas_listed(seas.fleet_seas(world, player, seas_map))
    if not listed:
        return "Ours sails no sea: we hold no dockyard."
    line = f"Ours sails {listed}."
    yard = naval.keel_yard(world, player)
    if yard and int(own.get("ships", 0) or 0) > 0:
        line += f" Its piece on the map only marks its first dockyard, {yard}."
    return line


def _strait_row(world, player: str, name: str, seas_map: dict) -> Optional[dict]:
    from backend.game_logic import seas
    return next((r for r in seas.strait_rows(world, player, seas_map)
                 if r["name"] == name), None)


def _strait_said(row: dict) -> str:
    """One strait: its line, and what would open it while it is closed."""
    said = str(row.get("line") or "")
    if not row.get("open") and row.get("ways"):
        said += " " + str(row["ways"])
    return said


def _join(names: List[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _straits_said(world, player: str, seas_map: dict) -> str:
    """Every strait in a sentence or two: which are closed and by whom, which
    are open, and how to ask of one."""
    from backend.game_logic import seas
    rows = seas.strait_rows(world, player, seas_map)
    if not rows:
        return ""
    closed: Dict[str, List[str]] = {}
    for row in rows:
        if not row["open"]:
            closed.setdefault(str(row["short"]).replace("Closed: ", "", 1), []).append(row["name"])
    opened = [r["name"] for r in rows if r["open"]]
    parts: List[str] = []
    if closed:
        count = sum(len(v) for v in closed.values())
        parts.append(
            f"{count} of the {len(rows)} straits {'is' if count == 1 else 'are'} closed to "
            f"our armies: " + "; ".join(f"{_join(names)} ({why})"
                                        for why, names in closed.items()) + ".")
    if opened:
        head = _join(opened)
        parts.append(f"{head[:1].upper()}{head[1:]} {'is' if len(opened) == 1 else 'are'} open.")
    example = next((r["name"] for r in rows if not r["open"]), rows[0]["name"])
    parts.append(f"Ask of one by name — 'why is {example} closed' — or hover its mark "
                 f"on the map, for what would open it.")
    return " ".join(parts)


def strait_shores(dest: str):
    """(name, shore, shore) when `dest` names a strait, else None — the one
    read the march, the province resolver, the attack and the line under the
    command box share (S16-5)."""
    name = _strait_named(str(dest or "").strip().lower())
    if not name:
        return None
    from backend.game_logic import seas
    row = next((r for r in seas._data()["straits"].values() if r.get("name") == name), None)
    if row is None:
        return None
    a, b = [str(x) for x in row["between"]]
    return name, a, b


def strait_is_no_province(world, marshal, dest: str, here: str = "") -> Optional[str]:
    """Row FUN, FUN-6 (S16-5): "Ney, march to the Strait of Messina" — a
    strait named as the place to march to drew "I could not make out a
    destination". It is answered by name: a strait is no province, its two
    shores, whether it is open to us today (the map's own verdict,
    `seas.strait_rows`) and the two steps that cross it. None when `dest`
    names no strait."""
    shores = strait_shores(dest)
    if shores is None or world is None:
        return None
    from backend.display_names import humanize_entity_name
    from backend.game_logic import seas
    name, a, b = shores
    shown = humanize_entity_name(getattr(marshal, "name", "") or "") or "the corps"
    here = str(getattr(marshal, "location", "") or here or "")
    title = name[:1].upper() + name[1:]
    said = (f"{title} is no province, Sire — it is the narrow water between {a} and {b}, "
            f"which an army marches across like a river, with no ships to carry it.")
    player = str(getattr(world, "player_nation", "") or "")
    verdict = None
    if player and seas._on_europe(world):
        verdict = _strait_row(world, player, name, seas.fleet_seas_map(world))
    steps = ""
    if here in (a, b):
        far = b if here == a else a
        steps = (f" {shown} stands on its shore at {here}: march him to {far} to cross."
                 if marshal is not None else f" To cross, march to {far} from {here}.")
    elif here and world.get_region(here) is not None:
        near, far = sorted((a, b), key=lambda n: (world.get_distance(here, n), n))
        steps = f" To cross, march {shown} to {near} first, then on to {far}."
    said += steps
    if verdict is not None:
        said += " " + _strait_said(verdict)
    return said


def no_station_answer(world) -> str:
    """S16-17: the fleet's two stations, the one she holds, where their
    buttons are, what each costs and the words that give each — free, and
    no marshal offered in the fleet's place. Keyless: a cold parse with no
    board gets the stations alone."""
    from backend.ai.counsel import surface_pointer
    where = surface_pointer("admiralty") or "THE ADMIRALTY"
    stations = ("Blockade the enemy closes the ports of every court at war with us where "
                "our ships outmatch hers, and leaves our own coast unguarded; Recall to home "
                "waters covers every crossing that touches our own coast")
    if world is None:
        return (f"No order moves a fleet, Sire. A fleet is never moved; she keeps one of two "
                f"stations. {stations}. Both buttons are on "
                f"{where}; or type 'blockade the enemy' or 'guard home waters'.")
    from backend.game_logic import naval
    player = str(getattr(world, "player_nation", "") or "")
    if not naval.has_naval_layer(world) or not player:
        return ("This campaign has no naval theatre, Sire — the fleets of Europe "
                "are not in play on this map.")
    own = naval.get_fleet(world, player)
    if own is None:
        return ("We keep no navy, Sire — there is no fleet to give a station. Ships are "
                f"laid down at one of our dockyards, on {where}.")
    held = ("blockading the enemy" if str(own.get("posture") or "guard") == "blockade"
            else "in home waters")
    price = naval.ap_price_words(world, "set_fleet_posture")
    return (f"No order moves a fleet, Sire. A fleet is never moved; she keeps one of two "
            f"stations, and holds one now — she is {held}. "
            f"{stations}. Both buttons are on {where}, {price} each; or type 'blockade the "
            f"enemy' or 'guard home waters'. No marshal sails her: the fleet takes its "
            f"orders from the Emperor.")


def answer(world, asked: str) -> Optional[str]:
    """The sea desk's answer to `asked` (the line as typed), or None when it
    is not the desk's. A cold parse with no board gets the rule alone."""
    from backend.ai.first_contact import _desk_text
    found = route(_desk_text(asked))
    if found is None:
        return None if world is not None else _NO_BOARD
    if found["what"] == "no_station":
        return no_station_answer(world)
    if world is None:
        return _NO_BOARD
    from backend.game_logic import naval, seas
    player = str(getattr(world, "player_nation", "") or "")
    if not naval.has_naval_layer(world) or not seas._on_europe(world) or not player:
        return ("This campaign has no naval theatre, Sire — the fleets of Europe "
                "are not in play on this map.")
    seas_map = seas.fleet_seas_map(world)
    everywhere = seas._counts_everywhere(world)
    rule = ("A fleet is never moved: it counts in every sea at once." if everywhere
            else _RULE + ".")
    ours = "" if everywhere else " " + _ours(world, player, seas_map)
    row = _strait_row(world, player, found["strait"], seas_map) if found["strait"] else None

    if found["what"] == "strait":
        if row is not None:
            return _strait_said(row)
        said = f"{_straits_said(world, player, seas_map)} {rule}{ours}".strip()
        return f"{_A_STRAIT_IS} {said}" if found.get("define") else said

    # a line that would move a fleet
    head = "No order moves a fleet, Sire."
    if row is not None:
        # a closed strait's ways say the rule themselves
        tail = "" if (not row["open"] and row.get("ways") and not everywhere) else f" {rule}{ours}"
        return f"{head} {_strait_said(row)}{tail}"
    if found["sea"]:
        plate = next((r for r in seas.sea_rows(world, player, seas_map)
                      if r["id"] == found["sea"]), None)
        if plate is not None:
            said = f"{head} {plate['line']}"
            if plate["closed"] and plate["commander"]:
                return said + " " + seas._sea_ways(world, player, found["sea"],
                                                   plate["commander"], seas_map)
            return f"{said} {rule}{ours}"
    said = f"{head} {rule}{ours} A ship built at any of our dockyards joins the one fleet."
    if found["straits"]:
        return f"{said} {_straits_said(world, player, seas_map)}"
    from backend.ai.counsel import surface_pointer
    return (f"{said} What the navy can be told — guard home waters, blockade the enemy, "
            f"draw his fleet off, land a small corps across the sea — is on "
            f"{surface_pointer('admiralty')}.")
