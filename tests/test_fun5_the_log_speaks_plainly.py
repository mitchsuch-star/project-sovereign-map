"""Row FUN, Session FUN-5 (December 12, 2026) — FUN4-60: the log speaks plainly.

The November 25 review's command window printed a battle as machine tags:
"[Combat] Ney leads the charge! (Bold: +15% attack)", "[Shield] Mack holds
the position exactly as ordered! (Immovable: +15% defense)", "[!] DRILL
CANCELLED", "[NOTE: …]". FUN-4's blind reader read each tag as a word of the
report. Every line a player can read now says in plain words who gained or
lost, which way and by how much — "Ney leads the charge: being Bold adds 15%
to his attack." — with nothing in front of it.

Two readings, each red on the tree before FUN-5 and green after:
  * the static census: no backend string a player can see starts a line with
    a bracketed tag (BBCode is lowercase and stays; the server's own console
    lines, docstrings and regular expressions are not the player's);
  * the driven census: crafted battles fire the stance, nature, ground,
    works, drill, square, guns, charge, pursuit, break and recklessness
    lines; none carries a tag, and every modifier line names its man, says
    which way and by how much.
"""
from __future__ import annotations

import ast
import pathlib
import re

import pytest

from backend.game_logic.combat import CombatResolver
from backend.models.marshal import Marshal, Stance
from tests._main_gd import gd_files, read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"

# A bracketed tag at the start of a line: "[Combat] …", "[!] …", "[NOTE: …]".
# BBCode ([color=…], [b], [url=…]) is lowercase and is not a tag.
LINE_TAG = re.compile(r"(?:^|\n)[ \t]*\[(?P<tag>!|[A-Z][^\]\n]{0,60})\]")
# A tag anywhere inside a line ("… won. [Immovable: +15% defense]").
ANY_TAG = re.compile(
    r"\[(?P<tag>!|Combat|Shield|Cavalry|Fort|Warning|Alert|Terrain|Explosion|"
    r"BROKEN|Materiel|Alarm|Vindication|The Emperor|Blocked|FIGHTING RETREAT|"
    r"NOTE[^\]]*|Immovable[^\]]*|Shifted to[^\]]*|Auto-shifted[^\]]*)\]")

# The server's console and the regular expressions are not the player's.
NOT_THE_PLAYERS = {
    "print", "debug_print", "ai_debug", "debug", "info", "warning", "error",
    "exception", "critical", "warn", "log", "report",
    "compile", "findall", "finditer", "match", "fullmatch", "search", "sub",
    "subn", "split",
}

# Each with its reason; nothing else may stand at a line's start in brackets.
# FUN5-44 (December 12, 2026): the one entry, the help's "[Request Terms]",
# named a button by a face it no longer wears; the help now names it as the
# button reads, in quotes — "Ask what they want" — so nothing is allowed.
ALLOWED: set = set()


def _call_name(node) -> str:
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return ""


def _literal_text(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str)
                       else "{}" for v in node.values)
    return None


def _census() -> list[str]:
    rows: list[str] = []
    for path in sorted(BACKEND.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            text = _literal_text(node)
            if text is None or isinstance(parents.get(node), ast.JoinedStr):
                continue
            if isinstance(parents.get(node), ast.Expr):
                continue   # a docstring
            p, call, depth = parents.get(node), "", 0
            while p is not None and depth < 8:
                if isinstance(p, ast.Call):
                    call = _call_name(p)
                    break
                p, depth = parents.get(p), depth + 1
            if call in NOT_THE_PLAYERS:
                continue
            tags = [m.group("tag") for m in LINE_TAG.finditer(text)]
            tags += [m.group("tag") for m in ANY_TAG.finditer(text)]
            for tag in tags:
                # a character class such as "[A-Za-z]" or "[a-z']" is a pattern
                if re.fullmatch(r"[A-Za-z]-[A-Za-z].*|[A-Z][a-z]?", tag):
                    continue
                if (rel, tag) in ALLOWED:
                    continue
                rows.append(f"{rel}:{node.lineno}  [{tag}]")
    return sorted(set(rows))


def test_no_player_line_starts_with_a_machine_tag():
    rows = _census()
    assert rows == [], ("a line a player reads still carries a bracketed tag "
                        "(write what it means in plain words):\n  " + "\n  ".join(rows))


# ── the driven census ─────────────────────────────────────────────────────

DIRECTION = re.compile(r"\b(adds?|takes?|off|more|less|fall|falls|fights at)\b")
AMOUNT = re.compile(r"\d+%|\d[\d,]* (more|of)")


def _m(name, personality, nation, strength=40000, **kw) -> Marshal:
    m = Marshal(name, "Bavaria", strength, personality, nation)
    m.morale = kw.pop("morale", 90)
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def _battle(attacker, defender, **kw) -> dict:
    import random as _random
    _random.seed(1805)
    return CombatResolver().resolve_battle(attacker, defender, **kw)


def _lines(result: dict) -> list[str]:
    out = []
    for key in ("description", "message", "tactical_prefix"):
        text = result.get(key)
        if isinstance(text, str):
            out.extend(line.strip() for line in text.splitlines() if line.strip())
    return out


CASES = {
    "bold attacker, careful defender on high ground, works": (
        lambda: _m("Ney", "aggressive", "France", stance=Stance.AGGRESSIVE),
        lambda: _m("Kutuzov", "cautious", "Russia", stance=Stance.DEFENSIVE),
        {"terrain": "mountains", "fortification_bonus": 0.10},
        ["Ney", "Kutuzov"]),
    "bold leads the charge, to the letter holds": (
        lambda: _m("Lannes", "aggressive", "France"),
        lambda: _m("Mack", "literal", "Austria", holding_position=True),
        {"terrain": "open"},
        ["Lannes", "Mack"]),
    "careful at poor odds, bold defender too eager": (
        lambda: _m("Davout", "cautious", "France", strength=20000),
        lambda: _m("Bagration", "aggressive", "Russia", strength=60000,
                   stance=Stance.AGGRESSIVE),
        {"terrain": "open"},
        ["Davout", "Bagration"]),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_battles_modifier_lines_are_plain_and_whole(case):
    make_a, make_d, kw, names = CASES[case]
    res = _battle(make_a(), make_d(), **kw)
    lines = _lines(res)
    assert lines, f"{case}: the battle printed nothing"
    tagged = [ln for ln in lines if LINE_TAG.search(ln) or ANY_TAG.search(ln)]
    assert tagged == [], f"{case}: tagged lines:\n  " + "\n  ".join(tagged)
    modifier = [ln for ln in lines if "%" in ln and any(n in ln for n in names)]
    assert modifier, f"{case}: no modifier line was printed:\n  " + "\n  ".join(lines)
    for ln in modifier:
        assert DIRECTION.search(ln), f"{case}: which way? {ln!r}"
        assert AMOUNT.search(ln), f"{case}: how much? {ln!r}"


def test_a_broken_army_s_morale_line_says_which_way_it_went():
    """FUN5-31 (M4's blind reading, Dec 12): "Murat's men break (morale 21%)
    and are forced to retreat" — a level in brackets, read as a state, not a
    loss; three of six readers left it out. The line says which way the
    morale went and how far."""
    res = _battle(_m("Murat", "aggressive", "France", strength=8000, morale=30),
                  _m("Abdurrahman", "cautious", "Ottoman", strength=40000), terrain="hills")
    assert res["attacker"].get("forced_retreat") or res["defender"].get("forced_retreat"), res.keys()
    lines = _lines(res)
    broke = [ln for ln in lines if "men break" in ln]
    assert broke, "\n".join(lines)
    for ln in broke:
        assert re.search(r"^(Murat|Abdurrahman)'s men break: their morale falls to \d+%, "
                         r"and they are forced to retreat\.$", ln), ln
    assert not any("(morale " in ln for ln in lines), lines


def test_the_why_line_names_each_side_s_own_square_and_guns():
    """FUN5-23 (found pressing M4 at 1600 x 900, Dec 12): after Murat's horse
    rode at Abdurrahman's square the line under the battle read "Why: … your
    square formation (vs cavalry) −40%" — three rows of the ATTACKER's list are
    named for the DEFENDER's own asset, and the Why line said each as the
    attacker's. Each is said as its owner's, from both sides of the table."""
    from backend.game_logic import battle_telling as T

    class Ctx:
        battle_result = {"modifier_snapshot": {
            "attacker": [{"type": "penalty", "label": "Square formation (vs cavalry)", "value": 40},
                         {"type": "penalty", "label": "Artillery overwatch", "value": 20},
                         {"type": "bonus", "label": "Square formation (vs artillery)", "value": 50}],
            "defender": []}}
        marshal = enemy_marshal = None
        world = None

    ours_attack = T.why_plain(Ctx(), True)
    assert "his packed square gave your guns +50%" in ours_attack, ours_attack
    assert "his square cut your cavalry's attack by 40%" in ours_attack, ours_attack
    ours_defend = T.why_plain(Ctx(), False)
    assert "your packed square gave his guns +50%" in ours_defend, ours_defend
    assert "your square cut his cavalry's attack by 40%" in ours_defend, ours_defend
    # (only two named a side: the third, overwatch, said as its owner's too)
    Ctx.battle_result["modifier_snapshot"]["attacker"] = [
        {"type": "penalty", "label": "Artillery overwatch", "value": 20}]
    assert T.why_plain(Ctx(), True) == ["his guns firing from next door cut your attack by 20%"]
    assert T.why_plain(Ctx(), False) == ["your guns firing from next door cut his attack by 20%"]
    for line in ours_attack + ours_defend:
        assert "your square formation (vs" not in line and "his square formation (vs" not in line, line


# ── FUN5-25 / FUN5-26: the client's own lines (the sibling sweep) ─────────

_CLIENT = ROOT / "godot-client" / "project-sovereign" / "scripts"
_BBCODE = ("color|b|i|u|s|center|url|img|font|font_size|right|left|indent|ul|ol|"
           "table|cell|code|bgcolor|fgcolor|outline_color|outline_size|hint|lb|rb|p|"
           "wave|shake|tornado|rainbow|fade|pulse|fill|dropcap|lang|char|"
           "opentype_features")
_WORD_IN_BRACKETS = re.compile(r"\[(?!/?(?:" + _BBCODE + r")\b)(?P<body>[^\]\n]{1,80})\]")
_PRINTS = re.compile(r"(add_output\s*\(|append_text\s*\(|bbcode\s*\+=)")
_LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')


def _bracketed_words(path):
    """Words in square brackets (not bbcode) on the lines a script prints —
    the string literals of one line joined with an X where an expression
    stands, so a bracket opened in one literal and closed in the next is
    seen ("[" + str(n) + "/" + str(m) + " actions remaining]")."""
    found = []
    for n, line in enumerate(read_gd(path, encoding="utf-8").splitlines(), 1):
        if not _PRINTS.search(line):
            continue
        lits = _LITERAL.findall(line)
        if not lits:
            continue
        joined = re.sub(r"\[color=#X\]", "", "X".join(lits))
        for m in _WORD_IN_BRACKETS.finditer(joined):
            if not m.group("body").startswith(("color=", "url=", "font_size=", "%")):
                found.append((path.name, n, m.group("body")))
    return found


def test_the_log_and_the_dispatch_screen_print_no_word_in_brackets():
    """FUN5-25: the client printed three — "[3/4 actions remaining]" after
    every order, the morning's "Threat: 68/100 [Murmurs]" (in the log and on
    the Dispatch screen), and "click [Diplomacy]". Now "3 of 4 actions left
    this turn", "Threat: 68/100 — Murmurs: the courts talk of a coalition",
    "click Diplomacy". Red on the tree before."""
    found = _bracketed_words(_CLIENT / "main.gd") + _bracketed_words(_CLIENT / "dispatch_view.gd")
    assert found == []
    utils = (_CLIENT / "utils.gd").read_text(encoding="utf-8")
    assert '"Murmurs": "the courts talk of a coalition"' in utils
    assert "static func coalition_tier_words(tier: String) -> String:" in utils


def test_a_treaty_warning_s_weight_is_a_word():
    """FUN5-26: the Diplomatic Ledger's treaty warnings read "• [HARD STOP]
    code"; now "• Blocks the treaty: code" / "• Warning: code"."""
    src = (_CLIENT / "diplomatic_ledger.gd").read_text(encoding="utf-8")
    assert '"HARD_STOP": "Blocks the treaty", "WARNING": "Warning", "INFO": "Note"' in src
    assert '"]• " + weight + ": " + code' in src
    assert '"]• [" + sev' not in src


def _player_literals(rel_path: str) -> list[str]:
    """Every string a player can read in one backend file: its literals, not
    its docstrings (implicit concatenation is one literal once parsed)."""
    tree = ast.parse(read_gd(ROOT / rel_path, encoding="utf-8"))
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    out = []
    for node in ast.walk(tree):
        text = _literal_text(node)
        if text is None or isinstance(parents.get(node), (ast.JoinedStr, ast.Expr)):
            continue
        out.append(text)
    return out


def test_the_muster_speaks_plainly():
    """FUN5-41 (the FUN-5 press, the battle of Karaman's muster): "Standing
    modifiers, already in the band:", "The band weighs more than the men:"
    and "Every corps in the province shares the field — that is the design."
    were the odds engine's words and a builder's note. Now "Already counted
    in these odds:", "The odds read worse than the numbers, because:" and
    "... shares the field — all of them fight." (the rules unchanged; their
    behaviour pins re-seated in `test_ddb_s13b_the_field.py` and
    `test_wo_slice8_panel_states_its_terms.py`)."""
    said = "\n".join(_player_literals("backend/commands/combat_executor.py"))
    for old in ("already in the band", "weighs more than the men", "that is the design"):
        assert old not in said, old
    for new in ("Already counted in these odds: ",
                "The odds read worse than the numbers, because: ", "all of them fight"):
        assert new in said, new


def test_the_ledger_s_wait_to_ask_again_is_plain():
    """FUN5-40 (FUN4-60's class on the Diplomatic Ledger): a court's proposal
    cooldowns read "Cooldowns: [Alliance: 3 turns]"; now "Ask again:
    Alliance in 3 turns"."""
    src = (_CLIENT / "diplomatic_ledger.gd").read_text(encoding="utf-8")
    assert '"  Cooldowns: [color=#' not in src
    assert ('bbcode += "  Ask again: [color=#" + COLOR_AMBER + "]" + '
            '", ".join(PackedStringArray(cd_parts)) + "[/color]\\n"') in src
    assert 'cd_key.capitalize() + " in " + str(cd_val)' in src


def test_a_question_s_log_line_says_it_waits_for_an_answer():
    """FUN5-42 (the FUN-5 press): "Murat awaits your orders!" printed under
    "Murat, attack Abdurrahman" while Berthier's question stood, and read as
    the order lost. The line now says the popup waits on an answer."""
    src = read_gd(_CLIENT / "main.gd", encoding="utf-8")
    assert '" awaits your orders![/color]"' not in src
    assert 'marshal_name + " waits for your answer.[/color]"' in src


# ── FUN5-43 / FUN5-44: a line names a button by the face it wears ──────────

_SCENES = ROOT / "godot-client" / "project-sovereign" / "scenes"


def _button_faces() -> set:
    """Every face a button is given: `text = "…"` in a scene, `.text = "…"`
    (or `"… (%d)"`) and the `const … := "…"` faces in the client's scripts."""
    faces = set()
    for path in list(_SCENES.glob("*.tscn")) + list(gd_files(_CLIENT)):
        for line in read_gd(path, encoding="utf-8").splitlines():
            for m in re.finditer(r'(?:^text = |\.text = |^const [A-Z_]+ := )"([^"%]+)', line.strip()):
                faces.add(m.group(1).strip())
    return faces


def test_every_button_the_log_names_in_bold_wears_that_face():
    """FUN5-43 (the press's log frames, the boot help): "click [b]Diplomacy[/b]
    (or press F1)" named the top bar's "Diplomacy (D)" while F1 opens "⚖ The
    Cabinet". Every
    "click/press [b]X[/b]" the command window prints names a key or a face
    some button wears — the sibling sweep of FUN5-43 and FUN5-44."""
    faces = _button_faces()
    src = read_gd(_CLIENT / "main.gd", encoding="utf-8")
    named = re.findall(r"(?:[Cc]lick|[Pp]ress) \[b\]([^\[]+)\[/b\]", src)
    assert named, "the sweep found no bold-named button"
    for name in named:
        is_key = len(name) <= 3 or re.fullmatch(r"F\d{1,2}", name) is not None
        assert is_key or any(face == name or face.startswith(name + " (") for face in faces), name
    # The button a help line names beside a key is the button that key
    # opens: "Diplomacy (D)" is a real face — the Diplomatic Ledger's, on
    # the top bar — which is why "click Diplomacy (or press F1)" misled.
    scene = (_SCENES / "main.tscn").read_text(encoding="utf-8")
    cabinet = scene[scene.index('[node name="DiplomacyButton"'):]
    cabinet = cabinet[:cabinet.index("\n[node ")]
    assert 'text = "⚖ The Cabinet"' in cabinet and 'tooltip_text = "The Cabinet (F1)' in cabinet
    for name, key in re.findall(r"[Cc]lick \[b\]([^\[]+)\[/b\] \(or press (F\d{1,2})\)", src):
        assert key == "F1" and name == "⚖ The Cabinet", (name, key)


def test_no_line_names_the_war_panels_button_by_its_old_face():
    """FUN5-44 (FUN5-43's sibling): row PW renamed the war panel's
    "Request Terms" to "Ask what they want" (`war_detail_popup.ASK_TERMS`);
    Berthier's redirect, the war room's counsel, the Congress's price line
    and lever and the help still named the old face. Now each names the
    button as it reads."""
    popup = (_CLIENT / "war_detail_popup.gd").read_text(encoding="utf-8")
    assert 'const ASK_TERMS := "Ask what they want"' in popup
    for rel in ("backend/commands/meta_executor.py", "backend/game_logic/congress.py",
                "backend/game_logic/diplomatic_advisory.py"):
        said = "\n".join(_player_literals(rel))
        assert "Request Terms" not in said, rel
        assert "Ask what they want" in said, rel
    client = read_gd(_CLIENT / "main.gd", encoding="utf-8")
    for line in client.splitlines():
        if "add_output(" in line:
            assert "Request Terms" not in line, line.strip()[:120]


def test_the_battle_report_spells_defence_one_way():
    """FUN5-15 (FUN4-60's walk): the enemy's-moves box printed "Defense:"
    under a log that prints "Defence:" for the same report. One spelling."""
    for name in ("enemy_phase_dialog.gd", "main.gd"):
        src = read_gd(_CLIENT / name, encoding="utf-8")
        assert re.search(r'"\]\s+Defence: " \+ def_name', src), name
        assert not re.search(r'"\]\s+Defense: "', src), name


def test_the_help_names_every_map_view_by_its_face():
    """FUN5-45 (FUN-5's own sweep: the Sea view must be found): the boot
    help said "Alt+M cycles view (blended / political / terrain)" — the
    code's keys, and neither "Who fears you" (FUN-2) nor "Sea". It is now
    built from the names the view button shows, and every view the map
    cycles through has one."""
    src = read_gd(_CLIENT / "main.gd", encoding="utf-8")
    assert "(blended / political / terrain)" not in src
    assert 'for view in UI5_MAP_MODE_NAMES:' in src
    assert '"]  • Map: Alt+M changes the view (" + " / ".join(view_names) + ")' in src
    names = src[src.index("const UI5_MAP_MODE_NAMES := {"):]
    names = names[:names.index("}")]
    renderer = (_SCENES / "map_renderer_base.gd").read_text(encoding="utf-8")
    order = re.search(r"const MAP_FILL_MODE_ORDER: Array = \[([^\]]*)\]", renderer).group(1)
    for mode in re.findall(r'"(\w+)"', order):
        assert f'"{mode}": "' in names, mode
    assert '"sea": "Sea"' in names


_VIEW_KEY_PROMISE = re.compile(r"\b[Pp]ress (?:Alt\+)?M (?:for|to (?:see|open|show))\b")


def test_a_line_that_sends_the_player_to_the_sea_view_says_how_it_is_reached():
    """FUN5-55 (the records' own reading, December 12): the map key's strait
    row and the Codex's "The seas" said "Press M for the sea map" — but M,
    like the view button under the map, steps to the NEXT view (Lands & rule
    → Political → Terrain → Who fears you → Sea), so one press from the
    opening view shows the Political map, not the sea. A line now names the
    view by the face its button shows and says to step until it reads Sea.
    No line a player reads promises that one press of the key opens a view."""
    for rel in ("scripts/map_key.gd", "scripts/codex_terms.gd", "scripts/main.gd",
                "scenes/map_renderer_base.gd"):
        src = read_gd(ROOT / "godot-client" / "project-sovereign" / rel, encoding="utf-8")
        for text in _LITERAL.findall(src):
            assert not _VIEW_KEY_PROMISE.search(text), (rel, text[:120])
    for rel in ("backend/game_logic/seas.py", "backend/game_logic/naval.py"):
        for text in _player_literals(rel):
            assert not _VIEW_KEY_PROMISE.search(text), (rel, text[:120])
    reached = "The Sea map view (the view button under the map, or M, until it says Sea) shows "
    key = (_CLIENT / "map_key.gd").read_text(encoding="utf-8")
    codex = (_CLIENT / "codex_terms.gd").read_text(encoding="utf-8")
    assert reached + "which sea each strait lies on, and who holds it." in key
    assert reached + "who holds each sea against you, and which straits your armies can cross." in codex
    names = read_gd(_CLIENT / "main.gd", encoding="utf-8")
    names = names[names.index("const UI5_MAP_MODE_NAMES := {"):]
    assert '"sea": "Sea"' in names[:names.index("}")]


@pytest.mark.parametrize("terrain", ["mountains", "plains"])
def test_the_cavalry_s_ground_line_says_what_the_ground_scales(terrain):
    """FUN5-56 (the review of December 12): "Murat's cavalry is slowed in the
    mountains: it fights at 30% of its strength" — but the ground scales his
    RECKLESSNESS share alone (`Marshal.get_attack_modifier`: × (1 + bonus ×
    scale)), a few percent, never seven-tenths of his horse. The line gives
    the share the battle used, and what it would have been."""
    atk = _m("Murat", "aggressive", "France", cavalry=True, recklessness=2)
    bonus = atk._get_recklessness_attack_bonus()
    scale = atk.recklessness_terrain_scale(terrain)
    assert bonus > 0 and scale != 1.0
    res = _battle(atk, _m("Mack", "cautious", "Austria", strength=50000), terrain=terrain)
    line = res["cavalry_terrain_message"]
    now, full = int(round(bonus * scale * 100)), int(round(bonus * 100))
    assert line.endswith(f": his recklessness adds {now}% to his attack, not {full}%."), line
    assert "of its strength" not in line
    # shown = applied: the attack modifier carries exactly that share
    fresh = _m("Murat", "aggressive", "France", cavalry=True, recklessness=2)
    assert fresh.get_attack_modifier(consume=False, terrain=terrain) == pytest.approx(
        fresh.get_attack_modifier(consume=False) * (1 + bonus * scale) / (1 + bonus))


@pytest.mark.parametrize("ability,cavalry", [("First Horseman of Europe", True),
                                             ("Pursuit Master", True), ("Vorwärts!", False)])
def test_the_chase_names_whose_men_fall(ability, cavalry):
    """FUN5-57 (the review of December 12): the chase said "5,000 more of the
    enemy fall" — but the same resolver serves the enemy's pursuit, so a
    player whose army an Austrian horseman ran down read that his foe had
    lost them. The line names the beaten marshal's men; and the "!" of
    Vorwärts! takes no colon after it."""
    atk = _m("Liechtenstein", "aggressive", "Austria", strength=90000, cavalry=cavalry,
             ability={"name": ability})
    res = _battle(atk, _m("Ney", "cautious", "France", strength=24000, morale=35),
                  terrain="plains")
    assert res["defender"].get("forced_retreat"), "the crafted battle must be a rout"
    lines = _lines(res)
    chase = [ln for ln in lines if ability in ln]
    assert chase, "\n".join(lines)
    for ln in chase:
        assert "Ney's" in ln and "enemy" not in ln, ln
        assert re.search(r"\d[\d,]* more (of Ney's men )?fall", ln), ln
    assert not any("!:" in ln for ln in lines), lines


_THE_WINDOW_AS_A_STRAIT = re.compile(r"\b[Tt]he Strait\b(?! of)|\bStrait window\b|\bthe strait opens\b")


def test_the_help_names_its_buttons_and_its_sea_as_they_are():
    """FUN5-58 – FUN5-60 (the review of December 12; FUN5-43's sibling sweep):
    the help named the Cabinet's door "[Diplomacy]" — the top bar's
    "Diplomacy (D)" is the Diplomatic Ledger — and the Generals screen's
    button "[ Reward... ]" (FUN5-58); its sea lines were the sea before
    FUN-5 — a voyage called "a shut strait CRIMSON", "an army never MARCHES
    onto a defended enemy coast" (it does, over an open strait) and no word
    of the seven straits (FUN5-59); and the Descent's diversion window was
    "the Strait" in seven lines, though FUN-5 gave that word to seven narrow
    passages crossed like rivers (FUN5-60)."""
    from backend.commands.meta_executor import MetaExecutor
    text = MetaExecutor(None)._execute_help({}, {})["message"]
    flat = " ".join(text.split())
    # FUN5-58: each button by the face it wears
    assert "[Diplomacy]" not in text and "[ Reward" not in text
    assert "Press F1 (or click “⚖ The Cabinet”) for the Cabinet" in flat
    assert "its button “Reward — estate or rente…” lights once he has EARNED" in flat
    assert '"Reward — estate or rente…"' in (_CLIENT / "marshal_management.gd").read_text(encoding="utf-8")
    # FUN5-59: the straits as FUN-5 made them, and the crossings' colours as the key says
    assert ("THE STRAITS (the Bosphorus, the Dardanelles, Messina, Gibraltar, Bonifacio, "
            "the Sound and the Belt) are crossed like rivers") in flat
    assert "a closed crossing RED" in flat and "CRIMSON" not in flat
    assert "never MARCHES over a sea crossing onto a defended enemy coast" in flat
    key = (_CLIENT / "map_key.gd").read_text(encoding="utf-8")
    assert "Red: an enemy fleet has closed it." in key
    # the ports section still follows THE ADMIRALTY (its anchor is the AMBER line)
    assert flat.index("AMBER: that shore is taken by expedition") < flat.index(
        "PORTS AND THE CONTINENTAL SYSTEM")
    # FUN5-60: no line a player reads calls the window "the Strait"
    assert not _THE_WINDOW_AS_A_STRAIT.search(flat), _THE_WINDOW_AS_A_STRAIT.search(flat)
    found = []
    for path in sorted(BACKEND.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        found += [f"{rel}: {t[:90]!r}" for t in _player_literals(rel)
                  if _THE_WINDOW_AS_A_STRAIT.search(t)]
    for path in sorted(gd_files(_CLIENT)) + sorted(gd_files(_SCENES)):
        src = read_gd(path, encoding="utf-8")
        found += [f"{path.name}: {t[:90]!r}" for t in _LITERAL.findall(src)
                  if _THE_WINDOW_AS_A_STRAIT.search(t)]
    assert found == [], "\n".join(found)


_OLD_CROSSING_WORDS = re.compile(
    r"hostile sail|commands? the water|crossing is shut|crossings? shut to us|"
    r"THE STRAIT LIES OPEN|can be forced|water we do not command")


def test_a_closed_crossing_is_told_in_the_map_s_words():
    """FUN5-61 (the review of December 12) and its sweep: the campaign log
    said "The A–B crossing is shut — Ottoman commands the water", an open one
    "THE STRAIT LIES OPEN: … can be forced", Berthier counted "crossings shut
    to us", and a halted march, pursuit or retreat read "hostile sail command
    the crossing" — while the map, the hover and the dispatch say "closed to
    our armies — <the fleet> holds <its sea>". No line a player reads keeps
    the old words."""
    found = []
    for path in sorted(BACKEND.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        found += [f"{rel}: {t[:90]!r}" for t in _player_literals(rel)
                  if _OLD_CROSSING_WORDS.search(t)]
    for path in sorted(gd_files(_CLIENT)) + sorted(gd_files(_SCENES)):
        src = read_gd(path, encoding="utf-8")
        found += [f"{path.name}: {t[:90]!r}" for t in _LITERAL.findall(src)
                  if _OLD_CROSSING_WORDS.search(t)]
    assert found == [], "\n".join(found)
    from backend.campaign_log import format_event_oneliner
    halted = {"type": "naval_turnback", "marshal": "Mack", "nation": "Austria",
              "link_a": "Rome", "link_b": "Naples", "coverer": "France"}
    assert format_event_oneliner(halted, "France") == (
        "Austria's Mack halts at the Rome–Naples crossing — the French fleet holds the water")
