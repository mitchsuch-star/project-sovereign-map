"""Row FUN, Session FUN-B5 — "the guns": the walk of record.

Real conversations had with the game through the real `/command` and
`/battle_hand` — every rule of the field up, FUN-B5's among them, and each
great power's gun corps standing on the map as a campaign of 1805 begins — and
then played in the real battle window by pressing the panel's own buttons
(`tools/funb2_hand_walk.py`'s road and probe; its claims read a battle with
guns in it as they read one without):

  nextdoor   the 1805 opening as the map has it: Ney on Mack, Marmont's gun
             corps in Lorraine. The card asks where Marmont goes: kept next
             door. His guns fire in from the edge of the field on his own side
             from the first hour; at the first stop "Mass the guns" turns them
             on Mack's centre.
  broughtup  the same card, Marmont sent next door and then brought up behind
             the right: his battery comes onto the field in its hour, stands
             behind Ney's line, fires at the part in front and the part beside,
             and duels Smola's battery behind Mack's centre.
  centre     Marmont brought up behind the centre, then the day left to Ney.
  defence    a battle that falls on the player with his guns in the province:
             turn 2, Archduke Charles on Massena at Milan, Marmont's battery
             standing in Milan. The card asks only which part it stands behind.
  ridden     Murat's horse stands at Munich, behind Mack as Ney comes from the
             Rhineland: it comes up behind Mack's line, and loosed at the
             centre it rides down Smola's battery.
  silenced   Marmont's park at its ceiling (60 guns), brought up behind the
             centre straight across from Smola's battery and massed there at
             every stop: the heavier fire silences Smola's guns. (December 6:
             the duel was slowed — two equal batteries hurt neither — so the
             brought-up battle no longer shows a silence; it shows a duel.)

What the claims read, on top of FUN-B2's, FUN-B3's and FUN-B4's (which hold for
these battles too) — off the engine's own record of what the window showed
(`battle_field.gd` `guns_now`, `fx_now`, `layouts`), never a picture:

  the card    a row for each gun corps with a button for each place it may
              take, ONE marked, each saying what the guns will do there; the
              line that says where it stands; one line for the guns every
              corps brings; no place in the line for a battery.
  every hour  every battery of the record is drawn, behind its own line and
              inside the field; every gun corps next door is drawn at its own
              side's edge, never in a part, with its name (an enemy's by name
              only where the record names it); every shot the record tells is
              drawn from its guns to the part it hits — the part beside its
              own among them; the line under the guns is marked, a massed line
              as massed; every corps' own guns are drawn on its blocks and
              fire at the line in front; the cannon is heard.
  the fates   a silenced battery reads "silenced", one ridden down "ridden
              down" (or "taken"); the day's end says what became of the guns.
  the room    no gun, no gun's name and no word by a line lies over a standing
              block, a commander's name or a mark.

FOR PICTURES walk in a window at a slower clock (`--windowed --time-scale 1.5`).
The claims hold headless at any clock.

    .venv/Scripts/python.exe tools/funb5_guns_walk.py --stage <dir>
    .venv/Scripts/python.exe tools/funb5_guns_walk.py --walk <dir> --out <out dir>
        [--windowed] [--time-scale 1.5] [--size 1600x900] [--scale 1.0] [--only shot,shot]

The window is parked off the desktop (`--position 5200,20`); nothing is typed
or clicked on the user's screen, and no port is opened (the game is the app,
in-process).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import funb2_hand_walk as H  # noqa: E402

GODOT_DEFAULT = H.GODOT_DEFAULT
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
PARTS = ("left", "centre", "right")
GUN_FIRES, GUN_SILENT, GUN_RIDDEN, GUN_LIMBERED, GUN_GONE = 0, 1, 2, 3, 4


# ── the conversations ───────────────────────────────────────────────────────

def _mass(talk, prefer=("centre", "left", "right")):
    """ "Mass the guns" on the first part of these it is offered for — None where
    the stop does not offer it."""
    for part in prefer:
        if talk.can("guns", part):
            talk.word("guns", part)
            return ("guns", part)
    return None


def _scene_nextdoor(talk) -> str:
    talk.guns("Marmont", "edge")
    talk.fight()
    said = []
    if talk.waits():
        pick = _mass(talk)
        if pick:
            said.append(pick)
        talk.go_on()
    talk.to_the_end()
    talk.words = said
    return f"Marmont's guns kept next door; massed at the first stop: {said}"


def _scene_broughtup(talk) -> str:
    talk.guns("Marmont", "edge")                   # sent next door ...
    talk.guns("Marmont", "right")                  # ... and brought up again, behind the right
    talk.fight()
    talk.to_the_end()
    return "Marmont's guns sent next door, then brought up behind the right; every hour watched"


def _scene_centre(talk) -> str:
    talk.guns("Marmont", "centre")
    talk.leave()
    return "Marmont's guns brought up behind the centre; then the day left to Ney"


def _scene_silenced(talk) -> str:
    """Marmont brought up behind the centre, straight across from Smola's
    battery behind Mack's; "Mass the guns" on the centre at every stop that
    offers it — massed guns win the duel in front of them (December 6: the duel
    was slowed, so the other scenes no longer show a battery silenced)."""
    talk.guns("Marmont", "centre")
    talk.fight()
    said = []
    for _ in range(4):
        if not talk.waits():
            break
        if talk.can("guns", "centre"):
            talk.word("guns", "centre")
            said.append(("guns", "centre"))
        talk.go_on()
    talk.to_the_end()
    talk.words = said
    return f"Marmont's guns behind the centre, across from Smola's; massed on the centre: {said}"


def _scene_defence(talk) -> str:
    talk.guns("Marmont", "right")                  # his own left: the field's right
    talk.fight()
    said = []
    if talk.waits():
        pick = _mass(talk)
        if pick:
            said.append(pick)
        talk.go_on()
    talk.to_the_end()
    talk.words = said
    return f"a defence with his battery in the province, placed behind his own left; massed: {said}"


def _scene_ridden(talk) -> str:
    """Murat's horse comes up BEHIND Mack's line (he stands at Munich as Ney
    comes from the Rhineland) and is held back there; loosed at the first stop
    on the part Smola's battery stands behind, it rides the guns down."""
    talk.guns("Marmont", "edge")
    talk.fight()
    said = []
    for _ in range(4):
        if not talk.waits():
            break
        if not said and talk.can("horse", "centre"):
            talk.word("horse", "centre")
            said.append(("horse", "centre"))
        talk.go_on()
    talk.words = said
    return f"Murat's horse, behind Mack's line, loosed at the centre: {said}"


SCENES = {"nextdoor": _scene_nextdoor, "broughtup": _scene_broughtup, "centre": _scene_centre,
          "defence": _scene_defence, "ridden": _scene_ridden, "silenced": _scene_silenced}


def _final(talk) -> dict:
    tableau = talk.last.get("battle_hand_done") or talk.last.get("battle_diorama") or {}
    return tableau.get("battlefield") or {}


def _first_card(talk) -> dict:
    return next((s["answer"].get("battle_hand") for s in talk.steps if s["answer"].get("battle_hand")), {})


def _events(record: dict, kind: str) -> list:
    return [e for hour in record.get("timeline") or [] for e in hour.get("events") or [] if e.get("t") == kind]


def _gun_row(card: dict, name: str) -> dict:
    return next((g for g in card.get("guns") or [] if g.get("name") == name), {})


def _wanted_nextdoor(talk) -> bool:
    record = _final(talk)
    asked = _gun_row(_first_card(talk), "Marmont")
    return (len(asked.get("choices") or []) == 4
            and any(g.get("corps") == "Marmont" for g in (record.get("guns") or {}).get("edge") or [])
            and len(getattr(talk, "words", [])) == 1
            and any(((hour.get("guns") or {}).get("massed") or {}).get("attacker")
                    for hour in record.get("timeline") or []))


def _battery(record: dict, side: str, name: str) -> dict:
    return next((c for c in ((record.get("sides") or {}).get(side) or {}).get("corps") or []
                 if c.get("name") == name and c.get("battery")), {})


def _duelled(record: dict) -> bool:
    """A duel was fought: a battery took hurt from the guns on it, silenced or
    not (December 6: the duel was slowed — about one battery in two falls
    silent now — so the scene no longer waits on a silence)."""
    if _events(record, "silence"):
        return True
    return any(int(at[2] or 0) > 0 for hour in record.get("timeline") or []
               for at in ((hour.get("guns") or {}).get("at") or {}).values())


def _wanted_broughtup(talk) -> bool:
    record = _final(talk)
    ours = _battery(record, "attacker", "Marmont")
    return (bool(ours) and ours.get("post") == "right" and int(ours.get("hour") or 0) >= 2
            and bool(_battery(record, "defender", "Smola")) and _duelled(record))


def _wanted_centre(talk) -> bool:
    return _battery(_final(talk), "attacker", "Marmont").get("post") == "centre"


def _wanted_defence(talk) -> bool:
    card = _first_card(talk)
    asked = _gun_row(card, "Marmont")
    record = _final(talk)
    return (card.get("player_side") == "defender" and card.get("in_turn") is True
            and sorted(c["place"] for c in asked.get("choices") or []) == sorted(PARTS)
            and _battery(record, "defender", "Marmont").get("post") == "right"
            and len(getattr(talk, "words", [])) == 1)


def _wanted_ridden(talk) -> bool:
    """Murat's horse rides Smola's guns down — and Mack's army gives way with an
    hour of the day left, so the chase is walked too (no gun fires in it)."""
    record = _final(talk)
    return (getattr(talk, "words", []) == [("horse", "centre")]
            and any(e.get("horse") == 1 and e.get("guns") == "Smola" for e in _events(record, "ridden"))
            and bool(_events(record, "give_way")) and bool(_events(record, "pursue")))


def _wanted_silenced(talk) -> bool:
    """A battery falls silent in the duel — either side's."""
    return bool(_events(_final(talk), "silence"))


WANTED = {"nextdoor": _wanted_nextdoor, "broughtup": _wanted_broughtup, "centre": _wanted_centre,
          "defence": _wanted_defence, "ridden": _wanted_ridden, "silenced": _wanted_silenced}


def _marmont_at_milan(M):
    """The board before End Turn: FUN-B4's (turn 1 left to the marshals,
    Bernadotte drawn back, so ONE battle of France's comes in turn 2 — Charles
    on Massena and Teulie at Milan) with Marmont's gun corps standing in Milan."""
    import funb4_defence_walk as D
    D._turn_two_at_milan(M)
    M.world.get_marshal("Marmont").location = "Milan"
    import random
    random.seed(1805)
    return None


def _murat_behind_mack(M):
    """The board before the order: Murat at Munich — BEHIND Mack as Ney comes
    from the Rhineland — and every march arrives on the same good march (so the
    scene does not hang on a roll). Returns what puts the game's own rolls back."""
    from backend.commands.combat_executor import CombatExecutor
    M.world.get_marshal("Murat").location = "Munich"
    kept = (CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold)
    CombatExecutor._calculate_arrival_score = lambda self, corps, lead, world, rng=None: 88
    CombatExecutor._arrival_threshold = lambda self, *args, **kwargs: 65

    def undo():
        CombatExecutor._calculate_arrival_score, CombatExecutor._arrival_threshold = kept
    return undo


def _marmont_full_park(M):
    """The board before the order: Marmont's park at its ceiling (60 guns — the
    corps' own batch and one levy, as a player may raise it), so the duel across
    the centre is the heavier fire against the lighter: two equal batteries hurt
    neither (law 14), and a silence needs the scales uneven."""
    from backend.models.world_state import GUN_CORPS_MAX_MEN
    M.world.get_marshal("Marmont").strength = GUN_CORPS_MAX_MEN
    return None


PREPARE = {"defence": _marmont_at_milan, "ridden": _murat_behind_mack, "silenced": _marmont_full_park}
ORDERS = {"defence": "end turn"}


def stage(out_dir: pathlib.Path, names=None) -> dict:
    """The conversations — every rule of the field up, the gun corps on the map."""
    names = list(names or SCENES)
    manifest = {}
    for order in sorted({ORDERS.get(name, H.ORDER) for name in names}):
        batch = [name for name in names if ORDERS.get(name, H.ORDER) == order]
        manifest.update(H.stage(out_dir, batch, roads=True, scenes=SCENES, wanted=WANTED, prepare=PREPARE,
                                order=order, seeds=SEEDS, gun_corps=True))
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


# ── the walk ────────────────────────────────────────────────────────────────

# shot id -> (scene, what the job changes): three shapes of window — 1600x900,
# the player's (5120x1440, the interface at 1.8: the panel stands beside the
# field) and a small one (1600x900 at 200 %)
WALK = (
    ("nextdoor__full", "nextdoor", {}),
    ("nextdoor__wide", "nextdoor", {"window": [5120, 1440], "scale": 1.8}),
    ("nextdoor__small", "nextdoor", {"window": [1600, 900], "scale": 2.0}),
    ("broughtup__full", "broughtup", {}),
    ("broughtup__wide", "broughtup", {"window": [5120, 1440], "scale": 1.8}),
    ("broughtup__small", "broughtup", {"window": [1600, 900], "scale": 2.0}),
    ("broughtup__text_130", "broughtup", {"text_size": 1.3, "skip_rounds": True}),
    ("centre__card", "centre", {}),
    ("defence__full", "defence", {}),
    ("defence__wide", "defence", {"window": [5120, 1440], "scale": 1.8}),
    ("defence__small", "defence", {"window": [1600, 900], "scale": 2.0}),
    ("ridden__full", "ridden", {}),
    ("ridden__wide", "ridden", {"window": [5120, 1440], "scale": 1.8}),
    ("silenced__full", "silenced", {}),
    ("silenced__wide", "silenced", {"window": [5120, 1440], "scale": 1.8}),
)


# ── the guns' own claims ────────────────────────────────────────────────────

def _centre(rect) -> tuple:
    return rect[0] + rect[2] / 2.0, rect[1] + rect[3] / 2.0


def _screen_parts(low: str) -> list:
    """The field's parts left to right on the screen (a defender's field is drawn mirrored)."""
    return ["right", "centre", "left"] if low == "defender" else ["left", "centre", "right"]


def _third(x: float, sheet) -> int:
    return max(0, min(2, int((x - sheet[0]) / (sheet[2] / 3.0))))


def _edge_on_screen(side: str, edge: str, low: str) -> str:
    """Where a gun corps next door stands on the SCREEN: "left", "right", or
    "rear" (its own side's rear edge). `edge` is in that side's own frame; the
    field's parts are named in the attacker's frame; a defender's field is
    drawn mirrored."""
    if edge not in ("left", "right"):
        return "rear"
    field = edge if side == "attacker" else ("right" if edge == "left" else "left")
    order = _screen_parts(low)
    return "left" if order.index(field) == 0 else "right"


def _under_words(guns: int, massed: bool) -> str:
    """`battle_field.gd` `_under_words`."""
    if guns < 0:
        return "Under massed guns" if massed else "Under the guns"
    figure = "1 gun" if guns == 1 else f"{guns} guns"
    if massed:
        return "Under %d massed gun%s" % (guns, "" if guns == 1 else "s")
    return "Under " + figure


def _card_gun_claims(rest, block, out) -> None:
    panel = rest.get("panel") or {}
    lines = panel.get("lines") or []
    buttons = panel.get("buttons") or []
    narrow = H._narrow(panel)
    for gun in block.get("guns") or []:
        name, shown = gun["name"], gun["shown"]
        figure = "1 gun" if gun["guns"] == 1 else f"{gun['guns']} guns"
        if f"{shown} · {figure}" not in lines and f"{shown}\n{figure}" not in lines:
            out.append(f"the card has no row for {name}'s guns ({figure})")
        if gun["says"] not in lines:
            out.append(f"the card does not say where {name}'s guns stand: {gun['says']!r}")
        row = [b for b in buttons if b.get("guns", "").split("|")[0] == name]
        want = [c["place"] for c in gun.get("choices") or []]
        if [b["guns"].split("|")[1] for b in row] != want:
            out.append(f"{name}'s row offers {[b['guns'] for b in row]}; the game offers {want}")
        on = [b["guns"].split("|")[1] for b in row if b.get("on")]
        if want and on != [gun["place"]]:
            out.append(f"{name}'s row marks {on} as chosen; its place is {gun['place']!r}")
        for b, choice in zip(row, gun.get("choices") or []):
            if b["says"] != choice["does"]:
                out.append(f"{name}'s button {b['text']!r} does not say the game's own sentence")
            words = choice["label"]
            if narrow:
                words = "Next door" if choice["place"] == "edge" else "Behind " + (
                    choice["label"].rsplit(" ", 1)[-1])
            if b["text"] != words:
                out.append(f"{name}'s button for {choice['place']!r} reads {b['text']!r}; it should read {words!r}")
        if want and panel.get("guns", {}).get(name) != gun["place"]:
            out.append(f"the panel holds {name} at {panel.get('guns', {}).get(name)!r}; the game at {gun['place']!r}")
    # a battery holds no place in the line
    for corps in block.get("corps") or []:
        if corps.get("battery") and any(b.get("seat", "").split("|")[0] == corps["name"] for b in buttons):
            out.append(f"the card offers {corps['name']}'s battery a place in the line")
    brought = [f"{c['shown']} {c['own_guns']}" for c in block.get("corps") or [] if c.get("own_guns")]
    said = next((line for line in lines if " — they fire at the enemy in front of them" in line), "")
    if brought and not said.startswith(" · ".join(brought) + " — "):
        out.append(f"the card does not say the guns each corps brings ({brought}): {said!r}")
    if not brought and said:
        out.append("the card tells of corps' own guns where no corps brings any")
    # what is drawn before the first hour: ours alone — a gun corps next door at
    # its edge with its name, a battery in the province behind its line, and
    # nothing of one still on the road
    drawn = rest.get("guns") or {}
    mine = str(block.get("player_side") or "attacker")
    for gun in ((block.get("record") or {}).get("guns") or {}).get("edge") or []:
        unit = (drawn.get("edge") or {}).get(gun["id"]) or {}
        if gun.get("side") != mine:
            out.append("the card's record carries an enemy gun corps before the first hour")
        elif not unit.get("shown"):
            out.append(f"{gun.get('corps')}'s guns, next door, are not drawn on the card")
        elif _shown(gun.get("corps")) not in str(unit.get("words")):
            out.append(f"{gun.get('corps')}'s guns at the edge are not named on the card: {unit.get('words')!r}")
    for block_id, row in ((block.get("record") or {}).get("blocks") or {}).items():
        if "guns" not in row:
            continue
        unit = (drawn.get("batteries") or {}).get(block_id) or {}
        if row.get("at") == "off" and unit.get("shown"):
            out.append(f"the battery {block_id}, still on the road, is drawn on the card")
        if row.get("at") == "guns" and not unit.get("shown"):
            out.append(f"the battery {block_id} stands in the province and is not drawn on the card")


def _shown(name) -> str:
    return H._shown(str(name or ""))


def _hour_gun_claims(job, record, final, low, out) -> None:
    """Every hour that was played and looked at: the guns as drawn against the
    guns as the game recorded them."""
    info = final.get("blocks") or {}
    side_of = {b: row.get("side") for b, row in info.items()}
    batteries = {b for b, row in info.items() if "guns" in row}
    rows = {(side, c["name"]): c for side in ("attacker", "defender")
            for c in ((final.get("sides") or {}).get(side) or {}).get("corps") or []}
    own_blocks = {b for (side, name), c in rows.items() if int(c.get("own_guns") or 0) > 0
                  for b in c.get("blocks") or []}
    edge_rows = {g["id"]: g for g in (final.get("guns") or {}).get("edge") or []}
    timeline = final.get("timeline") or []
    order = _screen_parts(low)
    seen = {"shots": 0, "beside": 0, "edge": 0, "own": 0, "bands": 0, "broke": 0}
    last_shown: dict = {}
    for played in record.get("hours") or []:
        hour = int(played.get("hour", 0))
        mid = played.get("mid") or {}
        drawn = mid.get("guns")
        fx = mid.get("fx") or {}
        if hour < 1 or hour > len(timeline) or not isinstance(drawn, dict):
            continue
        told = timeline[hour - 1]
        g = told.get("guns") or {}
        before = timeline[hour - 2] if hour >= 2 else None
        sheet = drawn.get("sheet") or mid.get("sheet")
        shown = mid.get("blocks") or {}
        shown_before, last_shown = last_shown, shown
        over = any(e.get("t") in ("give_way", "pursue") for e in told.get("events") or [])
        came = {str(e.get("corps")) for e in told.get("events") or [] if e.get("t") == "arrive"}
        moved = {str(e.get("corps")) for e in told.get("events") or [] if e.get("t") == "limber"}
        # every battery the record has on the field is drawn, inside the field,
        # in the look the record gives it (this hour's, or — until the hour's
        # own moment for it — the hour before's)
        for block_id, (post, state, _hurt) in (g.get("at") or {}).items():
            unit = (drawn.get("batteries") or {}).get(block_id)
            who = info.get(block_id, {}).get("corps")
            if not unit or not unit.get("shown"):
                out.append(f"hour {hour}: {who}'s battery is on the field and is not drawn")
                continue
            rect = unit["rect"]
            if not (sheet[0] - 1 <= rect[0] and rect[0] + rect[2] <= sheet[0] + sheet[2] + 1
                    and sheet[1] - 1 <= rect[1] and rect[1] + rect[3] <= sheet[1] + sheet[3] + 1):
                out.append(f"hour {hour}: {who}'s battery lies outside the field: {rect} in {sheet}")
            was = ((before.get("guns") or {}).get("at") or {}).get(block_id) if before else None
            states = {int(state), int(was[1]) if was else GUN_FIRES}
            if int(unit.get("state", -1)) not in states:
                out.append(f"hour {hour}: {who}'s battery is drawn in state {unit.get('state')}; "
                           f"the record's is {state} (before it {was[1] if was else 0})")
            if who in came or who in moved or over or int(state) in (GUN_RIDDEN, GUN_LIMBERED, GUN_GONE):
                continue
            # behind its own line, in the part it is posted behind
            x, y = _centre(rect)
            if post in PARTS and order[_third(x, sheet)] != post:
                out.append(f"hour {hour}: {who}'s battery, posted behind the {post}, stands in the "
                           f"{order[_third(x, sheet)]} third of the field")
            side = side_of.get(block_id)
            line = [shown[b][1] + shown[b][3] / 2.0 for b, st in told["blocks"].items()
                    if side_of.get(b) == side and st[2] == post and st[1] != 2 and b in shown
                    and abs(shown[b][6]) < 0.1 and b not in (told.get("rear") or [])
                    and info[b]["corps"] not in came]
            if line:
                behind = (y > max(line)) if side == low else (y < min(line))
                if not behind:
                    out.append(f"hour {hour}: {who}'s battery does not stand behind its own line "
                               f"(it lies at {y:.0f}; the line at {min(line):.0f}-{max(line):.0f})")
        # every gun corps next door: at its own side's edge, named, in every hour
        for edge_id, gun in edge_rows.items():
            unit = (drawn.get("edge") or {}).get(edge_id)
            who = gun.get("corps") or "an enemy gun corps"
            if not unit or not unit.get("shown"):
                out.append(f"hour {hour}: {who}, firing from next door, is not drawn")
                continue
            seen["edge"] += 1
            x, y = _centre(unit["rect"])
            where = _edge_on_screen(str(gun.get("side")), str(gun.get("edge")), low)
            near = 0.16
            ok = ((where == "left" and x <= sheet[0] + sheet[2] * near)
                  or (where == "right" and x >= sheet[0] + sheet[2] * (1.0 - near))
                  or (where == "rear" and ((y >= sheet[1] + sheet[3] * (1.0 - near)) if gun.get("side") == low
                                           else (y <= sheet[1] + sheet[3] * near))))
            if not ok:
                out.append(f"hour {hour}: {who}'s guns from next door do not stand at the {where} edge "
                           f"({x:.0f},{y:.0f} in {sheet})")
            words = str(unit.get("words") or "")
            if gun.get("corps"):
                if not words.startswith(_shown(gun["corps"]) + "'s guns"):
                    out.append(f"hour {hour}: {gun['corps']}'s guns at the edge read {words!r}")
            elif words != "Enemy guns":
                out.append(f"hour {hour}: an enemy gun corps the map does not show reads {words!r}")
        # every shot the record tells is drawn, from its guns to the part it hits
        want = sorted([str(s[0]), str(s[1]), int(s[2]), int(s[3])] for s in g.get("shots") or [])
        got = sorted([str(s[0]), str(s[1]), int(s[2]), int(s[3])] for s in fx.get("shots") or [])
        if want != got:
            out.append(f"hour {hour}: the shots drawn are {got}; the record's are {want}")
        lines = drawn.get("lines") or {}
        for shooter, part, kind, _guns in want:
            seen["shots"] += 1
            line = lines.get(f"{shooter}|{part}|{kind}")
            if line is None:
                out.append(f"hour {hour}: no line of fire is laid from {shooter} to the {part} (kind {kind})")
                continue
            source = ((drawn.get("batteries") or {}).get(shooter) or (drawn.get("edge") or {}).get(shooter) or {})
            rect = source.get("rect")
            fx_, fy_ = line["from"]
            if rect and not (rect[0] - 6 <= fx_ <= rect[0] + rect[2] + 6 and rect[1] - 6 <= fy_ <= rect[1] + rect[3] + 6):
                out.append(f"hour {hour}: the line of fire of {shooter} does not start at its guns "
                           f"({line['from']} against {rect})")
            tx, ty = line["to"]
            if order[_third(tx, sheet)] != part:
                out.append(f"hour {hour}: {shooter}'s shot at the {part} lands in the "
                           f"{order[_third(tx, sheet)]} third of the field")
            # ... on the enemy's side of the field — or, where his line in that part
            # has broken into ours (a part carried, a wheel onto our flank), on his
            # men where they stand: the guns fire on the line, not on the ground.
            # A line that broke in this very hour is fired on where it stood as the
            # hour opened (`battle_field.gd` `_aim_at`: "the ground it held") — and
            # only as the hour opens: its line is drawn no more by the hour's
            # picture (`_guns_hour`, FIRE_ON_BREAKING, December 6).
            shooter_side = side_of.get(shooter) or (edge_rows.get(shooter) or {}).get("side")
            mid_y = sheet[1] + sheet[3] / 2.0
            enemy_low = shooter_side != low
            if (ty > mid_y) != enemy_low and abs(ty - mid_y) > sheet[3] * 0.04:
                slack = sheet[3] * 0.04

                def _his(blocks_now, where):
                    return [where[b][1] + where[b][3] / 2.0 for b, st in (blocks_now or {}).items()
                            if b in where and side_of.get(b) not in (None, shooter_side) and st[2] == part
                            and int(st[1]) != 2 and ((b in batteries) == (int(kind) == 1))]
                theirs = _his(told["blocks"], shown) or _his((before or {}).get("blocks"), shown_before)
                if not theirs or not (min(theirs) - slack <= ty <= max(theirs) + slack):
                    out.append(f"hour {hour}: {shooter}'s shot at the {part} lands on its own side of the field")
            # ... and a line that has given way in this hour is fired on no more by
            # the hour's picture (its own men may stand on that ground by then)
            if int(kind) == 0:
                stands_now = [b for b, st in (told["blocks"] or {}).items()
                              if side_of.get(b) not in (None, shooter_side) and st[2] == part
                              and int(st[1]) != 2 and b not in batteries]
                if not stands_now:
                    seen["broke"] += 1
                    if line.get("drawn"):
                        out.append(f"hour {hour}: {shooter}'s line of fire at the {part} is still drawn at the "
                                   f"hour's picture, and the line it fires on has given way")
            post = ((g.get("at") or {}).get(shooter) or [""])[0]
            if shooter in batteries and post in PARTS and part != post:
                seen["beside"] += 1
        # the line under the guns is marked — a massed line as massed
        bands = {row["key"]: row for row in drawn.get("bands") or []}
        massed = g.get("massed") or {}
        for part, (on_attacker, on_defender) in (g.get("under") or {}).items():
            for side, guns in (("attacker", on_attacker), ("defender", on_defender)):
                if not guns:
                    continue
                key = f"{side}|{part}"
                foe = "defender" if side == "attacker" else "attacker"
                stands = [b for b, st in told["blocks"].items()
                          if side_of.get(b) == side and st[2] == part and st[1] != 2]
                if not stands:
                    continue                        # the line was driven off this hour: no one is left to mark
                seen["bands"] += 1
                if key not in bands:
                    out.append(f"hour {hour}: the {side}'s {part} is under {guns} guns and is not marked")
                    continue
                is_massed = massed.get(foe) == part
                if bool(bands[key].get("massed")) != is_massed:
                    out.append(f"hour {hour}: the {side}'s {part} is marked massed={bands[key].get('massed')}; "
                               f"the record says {is_massed}")
                words = ((drawn.get("under") or {}).get(key) or {}).get("words")
                if words is not None and words != _under_words(int(guns), is_massed):
                    out.append(f"hour {hour}: the words by the {side}'s {part} read {words!r}; "
                               f"they should read {_under_words(int(guns), is_massed)!r}")
        # every corps' own guns: drawn on each of its blocks that stands on the
        # field, and fired at an enemy block where both lines stand
        for block_id in sorted(own_blocks):
            st = told["blocks"].get(block_id)
            if not st or st[2] not in PARTS + ("reserve",) or st[1] == 2 or block_id not in shown:
                continue
            if shown[block_id][5] < 0.5 or info[block_id]["corps"] in came:
                continue
            if not (drawn.get("own") or {}).get(block_id):
                out.append(f"hour {hour}: block {block_id} brings guns of its own and none is drawn on it")
        firing = fx.get("own") or {}
        for part, (a_guns, d_guns) in (g.get("line") or {}).items():
            for side, guns in (("attacker", a_guns), ("defender", d_guns)):
                if not guns:
                    continue
                fired = [b for b, target in firing.items() if side_of.get(b) == side
                         and side_of.get(target) not in (None, side)]
                there = [b for b in fired if (told["blocks"].get(b) or [0, 0, ""])[2] == part
                         or ((before or {}).get("blocks") or {}).get(b, [0, 0, ""])[2] == part]
                seen["own"] += 1
                if not there:
                    out.append(f"hour {hour}: the {side}'s corps fire {guns} guns of their own on the {part} "
                               f"and no block there is drawn firing them")
        if (want or g.get("line")) and not fx.get("cannon"):
            out.append(f"hour {hour}: guns fire and the cannon is not heard")
        # the panel says where each gun corps of the player's stands and what it does
        panel = mid.get("panel") or {}
        if panel.get("state") == "round":
            lines_said = panel.get("lines") or []
            said = dict(zip(lines_said[0::2], lines_said[1::2]))
            for (side, name), corps in rows.items():
                if side != low or not corps.get("battery"):
                    continue
                does = next((d for who, d in said.items() if who.startswith(_shown(name) + " ") and "gun" in who), None)
                if does is None:
                    out.append(f"hour {hour}: the panel has no row for {name}'s guns")
            for edge_id, gun in edge_rows.items():
                if gun.get("side") != low:
                    continue
                does = next((d for who, d in said.items()
                             if who.startswith(_shown(gun["corps"]) + " ") and "gun" in who), None)
                if does is None or not does.startswith("Next door"):
                    out.append(f"hour {hour}: the panel does not say {gun['corps']}'s guns fire from next door "
                               f"({does!r})")
    record["guns_seen"] = seen


def _fate_claims(record, final, low, out) -> None:
    """At the day's end: a silenced battery reads "silenced", one ridden down
    "ridden down" or "taken"; and the line under the field says what became of
    the guns, in the game's own words."""
    end = next((r for r in record.get("rests") or [] if r.get("what") == "end"), None)
    if end is None:
        return
    drawn = end.get("guns") or {}
    last = (final.get("timeline") or [{}])[-1]
    info = final.get("blocks") or {}
    for block_id, (_post, state, _hurt) in ((last.get("guns") or {}).get("at") or {}).items():
        row = info.get(block_id) or {}
        name = (drawn.get("names") or {}).get(f"{row.get('side')}|{row.get('corps')}") or {}
        words = str(name.get("words") or "")
        unit = (drawn.get("batteries") or {}).get(block_id) or {}
        if int(unit.get("state", -1)) != int(state):
            out.append(f"at the end {row.get('corps')}'s battery is drawn in state {unit.get('state')}; "
                       f"the record's is {state}")
        if int(state) == GUN_SILENT and "silenced" not in words:
            out.append(f"at the end {row.get('corps')}'s silenced battery reads {words!r}")
        if int(state) == GUN_RIDDEN and not ("ridden down" in words or "taken" in words):
            out.append(f"at the end {row.get('corps')}'s battery, ridden down, reads {words!r}")
    for line in (final.get("guns") or {}).get("told") or []:
        if line not in str(end.get("said") or ""):
            out.append(f"the end does not say what became of the guns: {line!r}")


def _room_claims(record, out) -> None:
    """No gun at an edge, no gun's name and no word by a line lies over a
    standing block, a commander's name or a mark — in any hour (the field's own
    `layouts`, read where the window stood still)."""
    for rest in record.get("rests") or []:
        for row in rest.get("layouts") or []:
            guns = row.get("guns") or {}
            solid = ([("block " + k, r) for k, r in (row.get("blocks") or {}).items()]
                     + [("the name of " + k, r) for k, r in (row.get("names") or {}).items()]
                     + [("the mark " + k, r) for k, r in (row.get("marks") or {}).items()])
            things = ([("the gun corps " + k, r) for k, r in (guns.get("edge") or {}).items()]
                      + [("the name of the gun corps " + k, r) for k, r in (guns.get("edge_names") or {}).items()]
                      + [("the words at " + k + "'s post", r) for k, r in (guns.get("posts") or {}).items()]
                      + [("the words by the line " + k, r) for k, r in (guns.get("under") or {}).items()])
            for index, (what, rect) in enumerate(things):
                if not rect:
                    continue
                for other, o in solid:
                    if o and H._hit(rect, o):
                        out.append(f"{what} lies over {other} at hour {row.get('hour')} ({H._when(rest)})")
                for other, o in things[index + 1:]:
                    if o and H._hit(rect, o):
                        out.append(f"{what} lies over {other} at hour {row.get('hour')} ({H._when(rest)})")


def _wing_claims(record, out) -> None:
    """December 6: a word waits for its part. Where the panel shows its help
    line, what each part's button says (read with that button focused, as a
    player pointing at it sees it: `funb2_hand_probe.gd` `_wing_reads`) fits in
    the lines the help shows. Where the help is let go — the tightest room —
    the button's tooltip says it all, as FUN-B2 laid the panel."""
    for wing in record.get("wings") or []:
        for row in wing.get("parts") or []:
            if row.get("visible") and int(row.get("lines") or 0) > int(row.get("shown") or 0):
                out.append(f"step {wing.get('step')}: what the word {row.get('kind')!r} on the {row.get('part')} "
                           f"will do takes {row.get('lines')} lines; the help shows {row.get('shown')}")


def gun_claims(job: dict, record: dict) -> list:
    out: list = []
    if record.get("error"):
        return out
    _wing_claims(record, out)
    steps = job["steps"]
    blocks = {i: s["answer"].get("battle_hand") for i, s in enumerate(steps)}
    final = next(((s["answer"].get("battle_hand_done") or s["answer"].get("battle_diorama"))["battlefield"]
                  for s in steps
                  if ((s["answer"].get("battle_hand_done") or s["answer"].get("battle_diorama") or {})
                      .get("battlefield"))), None)
    low = next((str(b.get("player_side") or "attacker") for b in
                (s["answer"].get("battle_hand") for s in steps) if b), "attacker")
    for rest in record.get("rests") or []:
        block = blocks.get(int(rest.get("step", -1)))
        if block and block.get("state") == "card":
            _card_gun_claims(rest, block, out)
    _room_claims(record, out)
    if final is None:
        return out
    _hour_gun_claims(job, record, final, low, out)
    _fate_claims(record, final, low, out)
    return out


def walk(stage_dir: pathlib.Path, out_dir: pathlib.Path, windowed=False, size="1600x900",
         scale=1.0, time_scale=6.0, only=()) -> dict:
    done = H.walk(stage_dir, out_dir, windowed=windowed, size=size, scale=scale,
                  time_scale=time_scale, only=only, shots=WALK)
    seen = {}
    for job in done["jobs"]:
        record = done["got"]["results"].get(job["id"])
        if record is None:
            continue
        misses = gun_claims(job, record)
        seen[job["id"]] = record.get("guns_seen")
        if misses:
            done["failed"].setdefault(job["id"], []).extend(misses)
    done["record"]["failed"] = done["failed"]
    done["record"]["guns_seen"] = seen
    (out_dir / "walk_record.json").write_text(json.dumps(done["record"], indent=1), encoding="utf-8")
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="")
    ap.add_argument("--scenes", default=",".join(SCENES))
    ap.add_argument("--walk", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--size", default="1600x900")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--time-scale", type=float, default=6.0)
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.stage:
        manifest = stage(pathlib.Path(args.stage), [n for n in args.scenes.split(",") if n])
        print(json.dumps(manifest, indent=1, ensure_ascii=False))
        return 0 if all("error" not in row for row in manifest.values()) else 1
    if args.walk:
        done = walk(pathlib.Path(args.walk), pathlib.Path(args.out), windowed=args.windowed,
                    size=args.size, scale=args.scale, time_scale=args.time_scale,
                    only=tuple(s for s in args.only.split(",") if s))
        record = done["record"]
        print(f"{len(record['shots'])} shots | engine exit {record['exit']} | script errors "
              f"{len(record['script_errors'])} | shots with a claim that fails: {len(record['failed'])}")
        for shot, misses in record["failed"].items():
            for miss in misses[:16]:
                print(f"   {shot}: {miss}")
        for line in record["script_errors"][:10]:
            print("  ", line)
        print("stances compared:", record["stances_compared"], "| frames:", record["frames"])
        print("guns seen:", record.get("guns_seen"))
        return 0 if not record["failed"] and not record["script_errors"] and record["exit"] == 0 else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
