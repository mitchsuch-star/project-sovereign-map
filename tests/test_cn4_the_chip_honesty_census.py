"""CN-4 — the chip-honesty census (the Command-Road Queue, slice 3's last
part). Build contract: `docs/audits/RECRUIT_ARM_UX_2026_09_20.md` R4; landing
record appended there.

The class: *a chip composes a command naming a parameter the executor
discards* — and its sibling, *a chip offered where the executor refuses*.
CN-3 closed it for the recruit row. This census closes it for every chip the
client composes, and it DRIVES the composed strings, never greps them:

* `TestEveryPanelChipIsHonoured` renders the REAL `region_panel.gd` headless
  (`tools/cn3_region_panel_harness.gd`) on a staged 1805 board — an enemy
  beside two French corps, an ally and a neutral beside a third, a damaged
  market, war damage, a small corps in a dockyard — and sends every rendered
  `do:` / `order:` chip through POST /command on a fresh copy of that board:
  each must act, and act on what it names. Skips without the engine; a skip
  is not a pass.
* The engine-free classes drive every other template the client composes —
  the diplomacy wizard's `_build_command`, the Vassals tab, the reward
  dialog, the Generals screen, the Admiralty's backend-composed chips — each
  template EXTRACTED from the `.gd`, so an edit cannot leave a pin green.
* `TestTheInventoryIsComplete` enumerates every chip url and every command
  template in the client and fails on any row this file has not reviewed.

Reproduced first (HEAD `8b6591b8`), all driven at POST /command: the attack
chip was offered against an ALLY ("Attack Deroy" at Franconia, always
refused); every Drill chip at the 1805 boot was refused (every corps stands
one province from Mack) and so was every fortified marshal's; the
Substitutes chip quoted the national "per 10,000" where a field purchase
delivers 3,000, was gated on a national room flag (Milan: enabled, always
refused) and at Franche-Comte named Murat, a cavalryman it always refuses;
the second keel of a turn and a short treasury left the dockyard chip
enabled and refused; the wizard's cede echo dropped the province the player
picked and its white-peace echo, re-sent from the up-arrow, proposed a
treaty with terms; the attack chip and the FORCES row printed the roster key
("ArchdukeCharles").
"""

import contextlib
import io
import re

import pytest
from fastapi.testclient import TestClient

import backend.main as M
from backend.commands import economy_executor as EE
from backend.commands.tactical_executor import drill_refusal, fortify_refusal
from backend.display_names import humanize_entity_name
from backend.game_logic import naval
from backend.game_logic.recruitment import build_recruitment_payload
from tests import _chip_census as C
from tests._main_gd import gd_files, read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

SCRIPTS = C.SCRIPTS

# The land grant needs conquered soil adjoining Holland: Osnabruck is
# Hanover's at boot and borders Holland's Friesland/Gelderland (measured).
CEDE_REGION = "Osnabruck"
BUILD_TYPES = {"depot": "supply_depot", "fort": "fortification",
               "market": "market", "stables": "stables",
               "training ground": "training_ground",
               # SR-5b / NV-D9 (Sept 28, 2026): the yard's own chip.
               "naval yard": "naval_yard"}


# ═══════════════════════════════════════════════════════════════════════════
# The staged board
# ═══════════════════════════════════════════════════════════════════════════
def stage(world):
    world.nation_gold["France"] = 20000
    lorraine = world.get_region("Lorraine")
    lorraine.buildings.append({"type": "market", "damaged": True})
    lorraine.war_damage = 0.30
    # An ENEMY beside Ney and Davout; a NEUTRAL beside Bernadotte and Deroy
    # (a Bavarian ally, who already stands at Franconia).
    world.get_marshal("ArchdukeCharles").location = "Rhineland"
    world.get_marshal("Brunswick").location = "Franconia"
    # A small corps in the senior yard: the landing chips.
    yards = naval.controlled_dockyards(world, "France")
    lannes = world.get_marshal("Lannes")
    lannes.strength = 12000
    lannes.location = yards[0]
    C.refresh_view(world)
    return yards


def fresh_staged():
    C.boot()
    stage(M.world)
    return TestClient(M.app)


# CRT-9 (Oct 3, 2026): a refused chip is dimmed and its reason said ONCE
# after every chip it stops (`region_panel._dimmed_chips`). One run = one or
# more dimmed chips, then the reason. Session UI-2 (November 12, 2026): the
# dimmed chip is a one-cell table (a dim rim on the old pill's ground) and
# its bound spaces ride inside the span — the label is stripped.
# Session UI-4 (November 12, 2026): a locked chip loses the look of a button —
# its cell is transparent (rim and ground 00000000, the cell kept so a row never
# jumps) and a lock glyph stands before its name (`Utils.bb_chip_disabled`).
# (the harness writes the chip's no-break spaces as plain ones, and the reason
# stands after the run's own gap)
_DIMMED_RUN = re.compile(
    r"((?:\s*\[table=1,baseline\]\[cell border=#00000000 bg=#00000000\]"
    r"\[img[^\]]*\][^\[]*lock-simple\.svg\[/img\][\u00a0 ]"
    r"(?:\[img[^\]]*\][^\[]*\[/img\][\u00a0 ])?"
    r"\[color=#6f7480\][^\[]+\[/color\]\[/cell\]\[/table\])+)\s+"
    r"\[color=#[0-9a-f]+\]([^\[]+)\[/color\]")


def dimmed_chips(line):
    """[(label, reason)] for every dimmed chip on a rendered line."""
    out = []
    for run, reason in _DIMMED_RUN.findall(line):
        for label in re.findall(r"\[color=#6f7480\]([^\[]+)\[/color\]", run):
            out.append((label.strip(), reason))
    return out


def snapshot(world):
    return {
        "gold": int(world.nation_gold.get("France", 0)),
        "pools": dict(world.manpower_pools.get("France", {})),
        "marshals": {m.name: {"loc": m.location, "strength": int(m.strength),
                              "fortified": bool(getattr(m, "fortified", False)),
                              "drilling": bool(getattr(m, "drilling", False)),
                              # CF-6: the Hold / Fall back chips' effects.
                              "order": ((m.strategic_order.command_type, m.strategic_order.target)
                                        if getattr(m, "strategic_order", None) else None),
                              "retreating": bool(getattr(m, "retreating", False))}
                     for m in world.marshals.values()},
        "regions": {r: {"damaged": sorted(b["type"] for b in reg.buildings
                                          if b.get("damaged")),
                        "building": (reg.building_under_construction or {}).get("type")
                        if isinstance(reg.building_under_construction, dict) else None,
                        "watchtower": reg.watchtower,
                        "war_damage": float(reg.war_damage),
                        # CF-6: the Garrison chip's effect.
                        "garrison": int(reg.garrison_strength)}
                    for r, reg in world.regions.items() if reg.controller == "France"},
    }


def _int(text):
    return int(text.replace(",", ""))


def judge(region, url, label, tail, before, after, response):
    """"" when the chip acted and acted on what it names; else why not."""
    cmd = C.chip_command(url)
    msg = response.get("message") or ""
    if not response.get("success"):
        return f"refused: {msg[:140]}"
    objection = M.world.pending_objection or {}
    m = re.fullmatch(r"recruit (\w+) in (.+)", cmd)
    if m:
        arm = label.strip().lower()
        spent = {k: before["pools"][k] - after["pools"][k] for k in before["pools"]
                 if before["pools"][k] != after["pools"][k]}
        return "" if list(spent) == [arm] and m.group(1) == arm else f"raised {spent}"
    m = re.fullmatch(r"build (.+) in (.+)", cmd)
    if m:
        kind, where = m.group(1), m.group(2)
        if kind == "watchtower":
            return "" if after["regions"][where]["watchtower"] == "under_construction" else "no tower"
        want = BUILD_TYPES.get(kind)
        got = after["regions"][where]["building"]
        return "" if want and got == want else f"built {got} for {kind}"
    m = re.fullmatch(r"repair buildings in (.+)", cmd)
    if m:
        r0, r1 = before["regions"][m.group(1)], after["regions"][m.group(1)]
        ok = r0["damaged"] and not r1["damaged"] and r1["war_damage"] == r0["war_damage"]
        return "" if ok else f"repaired {r0} -> {r1}"
    m = re.fullmatch(r"repair (.+)", cmd)
    if m:
        r0, r1 = before["regions"][m.group(1)], after["regions"][m.group(1)]
        ok = r1["war_damage"] < r0["war_damage"] and r1["damaged"] == r0["damaged"]
        return "" if ok else f"repaired {r0} -> {r1}"
    if cmd == "build ships":
        yard = region
        m = re.search(r"laid at (\S+) \(the senior yard\)", tail)
        if m:
            yard = m.group(1)
        return "" if f"A keel is laid at {yard}" in msg else f"keel elsewhere: {msg[:80]}"
    m = re.fullmatch(r"buy substitutes for (.+)", cmd)
    if m:
        who = m.group(1)
        t = re.match(r"(?P<man>[\w\- ]+) · (?P<men>[\d,]+) men · (?P<gold>[\d,]+)g", tail)
        if not t or t["man"] != who:
            return f"terms do not name the recipient: {tail!r}"
        grew = after["marshals"][who]["strength"] - before["marshals"][who]["strength"]
        paid = before["gold"] - after["gold"]
        ok = grew == _int(t["men"]) and paid == _int(t["gold"])
        return "" if ok else f"terms {tail!r} but +{grew} men for {paid}g"
    m = re.fullmatch(r"land (.+) in (.+)", cmd)
    if m:
        return "" if m.group(1) in msg and m.group(2) in msg else f"quote names neither: {msg[:80]}"
    m = re.fullmatch(r"(.+), attack (.+)", cmd)
    if m:
        who, enemy = m.group(1), m.group(2)
        order = objection.get("original_order") or objection.get("command") or {}
        target = str(order.get("target") or "")
        named = (enemy in msg or enemy.replace(" ", "") in msg
                 or humanize_entity_name(target) == enemy)
        return "" if named else f"attack did not reach {enemy}: {msg[:80]}"
    m = re.fullmatch(r"(.+), (fortify|unfortify|drill|scout)", cmd)
    if m:
        who, verb = m.group(1), m.group(2)
        asked = objection.get("marshal") == who
        state = after["marshals"][who]
        ok = {"fortify": state["fortified"] or asked,
              "unfortify": not state["fortified"],
              "drill": state["drilling"] or asked,
              "scout": msg.startswith(f"{who} scouts from")}[verb]
        return "" if ok else f"{verb} did not take: {msg[:80]}"
    # CF-6 (Oct 17, 2026): Hold · Fall back · Garrison — the hold stands as
    # his order where he stood (or is put to him), the retreat moves him
    # into recovery, the garrison raises the province's own.
    m = re.fullmatch(r"(.+), (hold|retreat|garrison)", cmd)
    if m:
        who, verb = m.group(1), m.group(2)
        strategic = getattr(M.world, "pending_strategic_objection", None) or {}
        asked = objection.get("marshal") == who or str(strategic.get("marshal") or "") == who
        b, a = before["marshals"][who], after["marshals"][who]
        ok = {"hold": a["order"] == ("HOLD", b["loc"]) or asked,
              "retreat": (a["loc"] != b["loc"] and a["retreating"]) or asked,
              "garrison": (after["regions"].get(b["loc"], {}).get("garrison", 0)
                           > before["regions"].get(b["loc"], {}).get("garrison", 0)) or asked}[verb]
        return "" if ok else f"{verb} did not take: {msg[:80]}"
    return f"unreviewed chip shape: {cmd!r}"


@pytest.fixture(scope="module")
def census(tmp_path_factory):
    work = tmp_path_factory.mktemp("cn4")
    with pytest.MonkeyPatch.context() as mp:
        C.board_env(mp)
        stage(M.world)
        gs = C.game_state_now()
        recruitment = build_recruitment_payload(M.world)
        overview = C.overview_now()
        wizard_cases = _wizard_cases()
        first = C.render(gs, sorted(gs["map_data"]), recruitment, work,
                         overview=overview, wizard_cases=wizard_cases)
        # The same board after one keel: the yards at capacity this turn.
        fresh_staged()
        C.post(TestClient(M.app), {"command": "build ships"})
        gs2 = C.game_state_now()
        yards = naval.controlled_dockyards(M.world, "France")
        work2 = tmp_path_factory.mktemp("cn4k")
        second = C.render(gs2, yards, recruitment, work2)
    return {"gs": gs, "rendered": first["regions"], "cards": first["cards"],
            "overview": overview, "after_keel": second["regions"],
            "wizard_cases": wizard_cases, "wizard": first["wizard"],
            "yards": yards, "errors": first["errors"] + second["errors"]}


@pytest.fixture(scope="module")
def zero(tmp_path_factory):
    """CRT-9 (CQ-21): the staged board with the turn's actions spent —
    no military action and no administrative one left."""
    work = tmp_path_factory.mktemp("cn4z")
    with pytest.MonkeyPatch.context() as mp:
        C.board_env(mp)
        stage(M.world)
        M.world.actions_remaining = 0
        M.world.admin_actions_remaining = 0
        gs = C.game_state_now()
        recruitment = build_recruitment_payload(M.world)
        overview = C.overview_now()
        out = C.render(gs, sorted(gs["map_data"]), recruitment, work,
                       overview=overview)
    return {"gs": gs, "rendered": out["regions"], "cards": out["cards"],
            "folded": out.get("regions_folded", {}),
            "overview": overview, "errors": out["errors"]}


def fresh_zero():
    client = fresh_staged()
    M.world.actions_remaining = 0
    M.world.admin_actions_remaining = 0
    return client


class TestZeroActionsDimEveryChip:
    """CRT-9 / CQ-21 (Oct 3, 2026): at zero military and zero
    administrative actions every chip that spends one was offered and
    refused — "Not enough actions! Need 1, have 0" — on the region panel and
    the Generals screen alike. Driven: the real panel and the real cards,
    rendered on the staged board with the turn's actions spent. No order
    chip stays lit; each dimmed chip carries the reason the executor gives;
    and every dimmed chip's command, sent, is refused for that reason at no
    cost."""

    _POOL_REASONS = ("no military action left this turn",
                     "no administrative action left this turn")

    def test_the_render_is_clean(self, zero):
        assert zero["errors"] == 0
        assert zero["gs"].get("action_pools") == {"military": 0, "admin": 0}

    def test_folded_every_dimmed_chip_carries_its_reason_as_its_hover(self, zero):
        """Session UI-3 (November 12, 2026): the census reads the panel On the
        page; with Explanations folded (the game's default) the reason beside
        a dimmed chip moves into the chip's own hover — every dimmed chip in
        the folded panel carries a hint, and every reason the page states
        rides in one (cleaned for the tag: an apostrophe typographic)."""
        dim_cell = re.compile(r"\[cell border=#4b505c bg=#20242c\](.*?)\[/cell\]")
        bare, missing = [], []
        assert zero["folded"], "the harness recorded no folded regions"
        for region, folded in zero["folded"].items():
            cells = dim_cell.findall(folded)
            bare += [(region, c[:60]) for c in cells if "[hint=" not in c]
            hints = set(re.findall(r"\[hint=([^\]]*)\]", folded))
            for line in zero["rendered"][region].split("\n"):
                for _label, why in dimmed_chips(line):
                    tip = why.replace("[", "(").replace("]", ")").replace('"', "").replace("'", "’")
                    if not any(tip.strip() in h for h in hints):
                        missing.append((region, why))
        assert bare == [], bare[:6]
        assert missing == [], missing[:6]

    def test_no_order_chip_stays_lit_on_the_panel(self, zero):
        """CF-6 (Oct 17, 2026): the one exception is the free retreat —
        `Fall back` costs nothing, so at zero actions it stays lit on a
        corps in visible danger and, sent, is taken at no action."""
        lit = [(region, url) for region, bb in zero["rendered"].items()
               for url, _label, _tail in C.chips(bb)
               if url.startswith(("order:", "do:")) and not url.startswith("order:retreat:")]
        assert lit == [], lit[:8]
        free = [url for _region, bb in zero["rendered"].items()
                for url, _label, _tail in C.chips(bb) if url.startswith("order:retreat:")]
        assert free, "no Fall back lit at zero actions — the staged board has Ney beside the enemy"
        with pytest.MonkeyPatch.context() as mp:
            C.board_env(mp)
            for url in free:
                client = fresh_zero()
                response = C.post(client, {"command": C.chip_command(url)})
                asked = (M.world.pending_objection or {}).get("marshal") == url.split(":")[2]
                assert response.get("success") or asked, (url, response.get("message"))
                assert M.world.actions_remaining == 0, url

    def test_the_panel_dims_with_the_pools_reason(self, zero):
        reasons = {}
        for region, bb in zero["rendered"].items():
            for line in bb.split("\n"):
                for label, why in dimmed_chips(line):
                    reasons.setdefault(why, []).append((region, label))
        pooled = sum(len(reasons.get(r, [])) for r in self._POOL_REASONS)
        assert pooled >= 20, sorted(reasons)[:10]
        # the order chips of every corps we field, and the works of our soil
        labels = {label for r in self._POOL_REASONS for _g, label in reasons.get(r, [])}
        assert {"Fortify", "Drill", "Scout"} & labels, labels
        assert any(label.startswith(("Depot", "Fort", "Market", "Watchtower",
                                     "Training", "Stables", "Repair"))
                   for label in labels), labels

    def test_the_cards_light_no_order_chip(self, zero):
        cards_bb = zero["cards"]
        assert cards_bb, "the harness rendered no Generals cards"
        # CF-6: the free Fall back is the one chip that may stay lit.
        lit = [url for url, _l, _t in C.chips(cards_bb)
               if url.startswith("order:") and not url.startswith("order:retreat:")]
        assert lit == [], lit
        assert "no military action left this turn" in cards_bb

    def test_every_dimmed_chip_is_refused_for_its_reason(self, zero):
        """Each dimmed Fortify / Drill / Scout of a corps, sent as typed,
        is refused at no cost — the reason beside it was the executor's."""
        sent = 0
        with pytest.MonkeyPatch.context() as mp:
            C.board_env(mp)
            for region, bb in sorted(zero["rendered"].items()):
                for line in bb.split("\n"):
                    head = re.match(r"\s*\[color=#[0-9a-f]+\]([^\[]+)\[/color\]", line)
                    for label, why in dimmed_chips(line):
                        verb = label.lower()
                        if verb not in ("fortify", "drill", "scout") or head is None:
                            continue
                        who = head.group(1)
                        client = fresh_zero()
                        before = snapshot(M.world)
                        response = C.post(client, {"command": f"{who}, {verb}"})
                        assert not response.get("success"), (who, verb, response.get("message"))
                        assert snapshot(M.world) == before, (who, verb)
                        if why == "no military action left this turn":
                            assert "Not enough actions" in str(response.get("message")), (
                                who, verb, response.get("message"))
                        sent += 1
        assert sent >= 6, sent


# ═══════════════════════════════════════════════════════════════════════════
# Every chip the region panel renders, driven
# ═══════════════════════════════════════════════════════════════════════════
class TestEveryPanelChipIsHonoured:

    def test_the_render_is_clean(self, census):
        assert census["errors"] == 0
        assert len(census["rendered"]) == len(census["gs"]["map_data"])

    def test_every_rendered_chip_acts_and_acts_on_what_it_names(self, census):
        chips = [(region, url, label, tail)
                 for region, bb in sorted(census["rendered"].items())
                 for url, label, tail in C.chips(bb)]
        kinds = {re.sub(r"\b(in|for) .*$|^\w+, (attack) .*|^land .*|^recruit \w+", r"\2",
                        C.chip_command(u)).strip() or C.chip_command(u)
                 for _r, u, _l, _t in chips}
        assert len(chips) > 100 and len(kinds) >= 10, (len(chips), kinds)
        bad = []
        with pytest.MonkeyPatch.context() as mp:
            C.board_env(mp)
            for region, url, label, tail in chips:
                client = fresh_staged()
                before = snapshot(M.world)
                response = C.post(client, {"command": C.chip_command(url)})
                after = snapshot(M.world)
                why = judge(region, url, label, tail, before, after, response)
                if why:
                    bad.append((region, url, why))
        assert bad == [], bad[:6]

    def test_the_attack_chip_is_an_order_not_a_declaration(self, census):
        """Only a court France is at war with: the ally (Deroy) and the
        neutral (Brunswick) beside Bernadotte get no chip; the enemy beside
        Ney and Davout does, by his printed name."""
        franconia = census["rendered"]["Franconia"]
        assert ", attack " not in franconia
        rhine = census["rendered"]["Rhineland"]
        assert "[url=do:Ney, attack Archduke Charles]" in rhine
        assert "[url=do:Davout, attack Archduke Charles]" in rhine

    def test_no_roster_key_reaches_the_panel(self, census):
        keys = [m.name for m in M.world.marshals.values()
                if humanize_entity_name(m.name) != m.name]
        assert keys, "no camelCase roster key on the board — the pin is vacuous"
        leaked = [(r, k) for r, bb in census["rendered"].items()
                  for k in keys if k in bb]
        assert leaked == [], leaked[:5]

    def test_a_dimmed_order_is_refused_for_the_reason_it_states(self, census):
        """Every Drill and Fortify the panel dims: `<M>, <verb>` is refused,
        and the reason beside the chip is the executor's own."""
        refusals = {"Drill": ("drill", drill_refusal),
                    "Fortify": ("fortify", fortify_refusal)}
        dimmed = []
        for region, bb in census["rendered"].items():
            for line in bb.split("\n"):
                for label, shown in dimmed_chips(line):
                    if label not in ("Drill", "Fortify"):
                        continue
                    who = re.match(r"\s*\[color=#[0-9a-f]+\]([^\[]+)\[/color\]",
                                   line).group(1)
                    dimmed.append((region, who, label, shown))
        labels = {d[2] for d in dimmed}
        assert labels == {"Drill", "Fortify"} and len(dimmed) >= 8, dimmed
        with pytest.MonkeyPatch.context() as mp:
            C.board_env(mp)
            for region, who, label, shown in dimmed:
                verb, predicate = refusals[label]
                client = fresh_staged()
                sentence, short = predicate(M.world, M.world.get_marshal(who))
                assert short == shown, (who, label, short, shown)
                response = C.post(client, {"command": f"{who}, {verb}"})
                assert not response.get("success"), (who, verb, response.get("message"))
                # The first line is the refusal; a stance refusal carries its
                # suggestion on the next.
                assert (response.get("message") or "").split("\n")[0] == sentence, (who, verb)

    def test_the_real_wizard_says_what_the_census_composes(self, census):
        """The engine-free wizard pins compose each echo from the template
        TEXT; a branch condition is invisible to that (the sweep proved it:
        disabling the cede branch left them green). So the REAL
        `_build_command` and `echo_note` run here, for every arm and both
        branches of the two conditional ones, and must equal what the census
        composes — which is what makes the engine-free pins trustworthy."""
        cases, echoes = census["wizard_cases"], census["wizard"]
        assert len(echoes) == len(cases) >= 27, (len(echoes), len(cases))
        for (action_id, nation, payload), (echo, note) in zip(cases, echoes):
            assert echo == _expected_echo(action_id, nation, payload), (
                action_id, payload, echo)
            assert bool(note) == (action_id in ("propose_white_peace", "outbid_bond")), (action_id, note)
        assert [f"cede {CEDE_REGION} to Holland", ""] in echoes
        assert ["cede territory to Holland", ""] in echoes

    def test_the_generals_cards_offer_only_what_acts(self, census):
        """The Generals screen's own order chips, rendered by its own
        renderer from the real `/marshal_overview`: a card whose payload
        carries a Drill/Fortify reason shows that reason and no chip; every
        chip the cards DO show acts when sent."""
        cards_bb = census["cards"]
        assert cards_bb, "the harness rendered no Generals cards"
        dimmed_seen = 0
        for card in census["overview"]["marshals"]:
            name = card["name"]
            if card.get("captured") or card.get("is_broken") or card.get("is_retreating"):
                continue
            for verb, key, busy in (("drill", "drill_refusal", "is_drilling"),
                                    ("fortify", "fortify_refusal", "is_fortified")):
                why = card.get(key, "")
                url = f"[url=order:{verb}:{name}]"
                if card.get(busy):
                    continue
                if why:
                    assert url not in cards_bb, (name, verb, why)
                    assert why in cards_bb, (name, verb, why)
                    dimmed_seen += 1
                else:
                    assert url in cards_bb, (name, verb)
        assert dimmed_seen >= 4
        bad = []
        with pytest.MonkeyPatch.context() as mp:
            C.board_env(mp)
            for url, label, tail in C.chips(cards_bb):
                client = fresh_staged()
                before = snapshot(M.world)
                response = C.post(client, {"command": C.chip_command(url)})
                after = snapshot(M.world)
                why = judge("", url, label, tail, before, after, response)
                if why:
                    bad.append((url, why))
        assert bad == [], bad

    def test_the_second_keel_dims_the_dockyard_chip(self, census):
        """After one keel the yards are at capacity this turn: the chip is
        dimmed beside the Admiralty's own reason, and the order it would have
        sent is refused for that reason."""
        refusal = census["gs"]["naval_overlay"]["ship_build_refusal"]
        assert refusal == ""
        for yard in census["yards"]:
            bb = census["after_keel"][yard]
            assert "[url=do:build ships]" not in bb, yard
            assert "at capacity this season" in bb, yard
        with pytest.MonkeyPatch.context() as mp:
            C.board_env(mp)
            client = fresh_staged()
            assert C.post(client, {"command": "build ships"})["success"]
            second = C.post(client, {"command": "build ships"})
            assert not second["success"]
            assert second["message"] == naval.build_ships_refusal(M.world, "France")


# ═══════════════════════════════════════════════════════════════════════════
# The Substitutes quote is what the executor does (engine-free drift pin)
# ═══════════════════════════════════════════════════════════════════════════
def _boards():
    """Five boards: funded boot; bled corps (room under the ceiling); an
    empty treasury; no administrative action; the census board."""
    yield "boot", lambda w: w.nation_gold.__setitem__("France", 20000)

    def bled(w):
        w.nation_gold["France"] = 20000
        for name in ("Soult", "Bernadotte", "Massena", "Ney"):
            w.get_marshal(name).strength -= 12000
    yield "bled", bled
    yield "poor", lambda w: w.nation_gold.__setitem__("France", 100)

    def no_admin(w):
        w.nation_gold["France"] = 20000
        w.admin_actions_remaining = 0
    yield "no_admin", no_admin
    yield "census", stage


class TestTheSubstituteQuoteIsWhatTheExecutorDoes:

    @pytest.fixture
    def board(self, monkeypatch):
        C.board_env(monkeypatch)
        return TestClient(M.app)

    def test_every_province_every_board(self, board):
        mismatches, acting, kinds = [], 0, set()
        for label, prep in _boards():
            C.boot()
            prep(M.world)
            C.refresh_view(M.world)
            quotes = {r: EE.substitute_quote(M.world, r) for r in sorted(M.world.regions)}
            for region, quote in quotes.items():
                if not quote:
                    continue
                kinds.add(quote["kind"])
                cmd = f"buy substitutes for {quote['recipient']}"
                C.boot()
                prep(M.world)
                C.refresh_view(M.world)
                before = snapshot(M.world)
                response = C.post(TestClient(M.app), {"command": cmd})
                after = snapshot(M.world)
                who = quote["recipient"]
                if not quote["ok"]:
                    if response.get("success") or after != before:
                        mismatches.append((label, region, "quote refused, executor acted"))
                    elif response.get("message") != quote["reason"]:
                        mismatches.append((label, region, quote["reason"][:60],
                                           (response.get("message") or "")[:60]))
                else:
                    acting += 1
                    grew = after["marshals"][who]["strength"] - before["marshals"][who]["strength"]
                    paid = before["gold"] - after["gold"]
                    if not (response.get("success") and grew == quote["men"]
                            and paid == quote["price"]):
                        mismatches.append((label, region, quote["terms"], grew, paid,
                                           (response.get("message") or "")[:80]))
        assert mismatches == [], mismatches[:5]
        assert acting >= 5
        assert {"ok", "wrong_arm", "no_room", "treasury", "no_admin_ap"} <= kinds, kinds

    def test_the_cavalryman_is_not_the_recipient(self, board):
        """Franche-Comte at boot: Lannes (infantry) and Murat (cavalry) — the
        quote names Lannes; alone, Murat is refused with the executor's own
        sentence."""
        _ = board
        quote = EE.substitute_quote(M.world, "Franche-Comte")
        assert quote["recipient"] == "Lannes"
        # The cavalryman FIRST: Murat stands before Bernadotte in the roster,
        # so "the first marshal" and "the first infantryman" differ here (the
        # boot board could not tell them apart — the sweep proved it).
        M.world.get_marshal("Lannes").location = "Lorraine"
        M.world.get_marshal("Bernadotte").location = "Franche-Comte"
        order = [m.name for m in M.world.get_marshals_in_region("Franche-Comte")
                 if m.nation == "France"]
        assert order[0] == "Murat" and "Bernadotte" in order, order
        quote = EE.substitute_quote(M.world, "Franche-Comte")
        assert quote["recipient"] == "Bernadotte" and quote["kind"] != "wrong_arm", quote
        M.world.get_marshal("Bernadotte").location = "Franconia"
        quote = EE.substitute_quote(M.world, "Franche-Comte")
        assert quote["recipient"] == "Murat" and quote["kind"] == "wrong_arm"
        assert quote["reason"] == EE._msg_subs_wrong_arm(M.world.get_marshal("Murat"))

    def test_a_province_with_no_marshal_of_ours_has_no_quote(self, board):
        _ = board
        assert EE.substitute_quote(M.world, "Paris") == {}
        summary = M.world.get_filtered_game_state_summary()["map_data"]
        assert summary["Paris"]["substitute_here"] == {}
        assert summary["Rhineland"]["substitute_here"]["recipient"] == "Ney"


# ═══════════════════════════════════════════════════════════════════════════
# The Drill refusal is the executor's (engine-free)
# ═══════════════════════════════════════════════════════════════════════════
class TestTheDrillRefusalIsTheExecutors:

    def test_every_french_marshal_on_two_boards(self, monkeypatch):
        C.board_env(monkeypatch)
        checked = 0
        for prep in (lambda w: None, stage):
            C.boot()
            prep(M.world)
            C.refresh_view(M.world)
            names = [m.name for m in M.world.get_player_marshals() if m.strength > 0]
            for name in names:
                C.boot()
                prep(M.world)
                C.refresh_view(M.world)
                marshal = M.world.get_marshal(name)
                sentence, short = drill_refusal(M.world, marshal)
                response = C.post(TestClient(M.app), {"command": f"{name}, drill"})
                if sentence:
                    assert not response.get("success"), name
                    assert response.get("message") == sentence, name
                    assert short
                else:
                    assert response.get("success"), (name, response.get("message"))
                checked += 1
        assert checked >= 16

    def test_a_fortified_marshal_is_told_to_unfortify(self, monkeypatch):
        C.board_env(monkeypatch)
        lannes = M.world.get_marshal("Lannes")
        lannes.location = "Paris"
        lannes.fortified = True
        C.refresh_view(M.world)
        assert drill_refusal(M.world, lannes)[1] == "fortified — unfortify first"

    def test_the_payload_and_the_card_carry_it(self, monkeypatch):
        C.board_env(monkeypatch)
        from backend.game_logic.marshal_overview import build_marshal_overview
        md = M.world.get_filtered_game_state_summary()["map_data"]
        ney = next(m for m in md["Rhineland"]["marshals"] if m["name"] == "Ney")
        assert ney["tactical_state"]["drill_refusal"] == "Mack is at Swabia, one region away"
        card = next(c for c in build_marshal_overview(M.world) if c["name"] == "Ney")
        assert card["drill_refusal"] == "Mack is at Swabia, one region away"

    def test_an_aggressive_stance_refuses_both_orders_in_one_voice(self, monkeypatch):
        """The stance gate the player's road always applied, now the first
        gate of both predicates: the payload says so for both chips, and the
        typed orders are refused in the same words with the same suggestion.
        Before, the battery refused `drill` in aggressive stance while
        `_execute_drill` — the AI's road — had no such gate, and the two roads
        refused `fortify` in two different wordings."""
        from backend.commands.tactical_executor import order_refusal_response
        from backend.models.marshal import Stance
        C.board_env(monkeypatch)
        lannes = M.world.get_marshal("Lannes")
        lannes.location = "Paris"
        lannes.stance = Stance.AGGRESSIVE
        C.refresh_view(M.world)
        md = M.world.get_filtered_game_state_summary()["map_data"]
        row = next(m for m in md["Paris"]["marshals"] if m["name"] == "Lannes")
        for verb, predicate in (("fortify", fortify_refusal), ("drill", drill_refusal)):
            sentence, short = predicate(M.world, lannes)
            assert short == "aggressive stance — change stance first", verb
            assert row["tactical_state"][f"{verb}_refusal"] == short, verb
            response = C.post(TestClient(M.app), {"command": f"Lannes, {verb}"})
            suggestion = "Change stance first: 'Lannes defensive' or 'Lannes neutral'"
            # The endpoint appends the suggestion on its own line.
            assert not response.get("success")
            assert response.get("message") == f"{sentence}\n{suggestion}", verb
        # The executor's road: fortify refuses in the same words (it always
        # had the stance gate). Drill did NOT — that road (the AI's, and the
        # player's strategic/autonomous executions that skip the battery)
        # never had the gate, and giving it one moved BASELINE_SERIES, so
        # CN-4 left it and filed the asymmetry (CQ-22). ⚑ FLIPPED CONSCIOUSLY
        # by Score Finish Step 3 / SR-7a (October 2, 2026, §6 row 5): ONE
        # stance rule for drill on every road — the executor refuses too,
        # in the same words, and the series was re-recorded once.
        sentence, _ = fortify_refusal(M.world, lannes)
        assert order_refusal_response(M.world, lannes, "fortify")["message"] == sentence
        assert order_refusal_response(M.world, lannes, "drill", stance_gate=False) is None
        drill_sentence, _ = drill_refusal(M.world, lannes)
        assert order_refusal_response(M.world, lannes, "drill")["message"] == drill_sentence
        # Driven on the executor itself (the road the battery never sees):
        # he no longer drills in AGGRESSIVE stance.
        from backend.commands.executor import CommandExecutor
        direct = CommandExecutor()._tactical._execute_drill(
            {"marshal": "Lannes", "action": "drill"}, {"world": M.world})
        assert direct.get("success") is False
        assert direct.get("message") == drill_sentence

    def test_no_objection_speaks_for_an_order_the_executor_refuses(self, monkeypatch):
        """The pre-objection battery reads the WHOLE gate. The objection roll
        is forced to STRONG, so the pin is deterministic: a refused drill or
        fortify returns the refusal and raises nothing; an order that would
        act draws the forced objection (the control — the patch is live).
        Measured before: `Murat, drill` beside Mack drew "Murat firmly
        objects" on the roll's bad turns."""
        import backend.commands.executor as X
        C.board_env(monkeypatch)
        monkeypatch.setattr(X, "evaluate_situation",
                            lambda *a, **k: X.ConcernLevel.STRONG)
        monkeypatch.setattr(X, "apply_mood_variance", lambda concern: concern)
        client = fresh_staged()
        murat = M.world.get_marshal("Murat")
        sentence, _ = drill_refusal(M.world, murat)
        assert sentence
        response = C.post(client, {"command": "Murat, drill"})
        assert not response.get("success") and response.get("message") == sentence
        assert not M.world.pending_objection
        ney = M.world.get_marshal("Ney")
        sentence, _ = fortify_refusal(M.world, ney)
        assert "engaged with enemy forces" in sentence
        response = C.post(client, {"command": "Ney, fortify"})
        assert not response.get("success") and response.get("message") == sentence
        assert not M.world.pending_objection
        # The control: Lannes (in the senior yard, no enemy near) may drill —
        # the forced roll objects, so the patch is live.
        assert drill_refusal(M.world, M.world.get_marshal("Lannes")) == ("", "")
        C.post(client, {"command": "Lannes, drill"})
        assert (M.world.pending_objection or {}).get("marshal") == "Lannes"

    def test_the_at_war_flag_rides_only_foreign_marshals(self, monkeypatch):
        C.board_env(monkeypatch)
        md = M.world.get_game_state_summary()["map_data"]
        flags = {m["name"]: m.get("at_war_with_player")
                 for v in md.values() if isinstance(v, dict)
                 for m in v.get("marshals", [])}
        assert flags["Mack"] is True and flags["Deroy"] is False
        assert flags["Ney"] is None


# ═══════════════════════════════════════════════════════════════════════════
# The client's other command templates, extracted and driven (engine-free)
# ═══════════════════════════════════════════════════════════════════════════
def _func_body(src, name):
    body = src[src.index("func " + name):]
    nxt = body.find("\nfunc ", 10)
    return body if nxt < 0 else body[:nxt]


def _arms(body):
    return re.findall(r'^\t\t"(\w+)":\n((?:\t\t\t.*\n)+)', body, re.M)


def _compose(expr, **values):
    """Evaluate a GDScript string concatenation with the named variables."""
    out = ""
    for lit, name in re.findall(r'"((?:[^"\\]|\\.)*)"|([A-Za-z_]\w*(?:\([\w.,\s"]*\))?)', expr):
        if lit or (not name):
            out += lit
            continue
        key = re.sub(r"^str\((\w+)\)$", r"\1", name)
        key = re.sub(r"^int\(float\(action_payload\.get\(\"amount\", 200\)\)\)$", "amount", key)
        if key not in values:
            raise KeyError(name)
        out += str(values[key])
    return out


WIZARD_NATION = {  # a court on which the action is legal on the staged board
    "propose_armistice": "Austria", "propose_peace": "Austria",
    "open_settlement": "Austria", "propose_white_peace": "Austria",
    "send_ultimatum": "Prussia", "invest_vassal": "Holland",
    "increase_autonomy": "Holland", "decrease_autonomy": "Holland",
    "release_vassal": "Holland", "grant_region_to_vassal": "Holland",
    "set_war_purpose": "Austria",   # PC-X42: a war on the boot's defensive purpose
    "set_autonomy": "Holland",      # PC-X50: a satellite of ours
    "make_amends_grievance": "Prussia", "repudiate_bargain": "Prussia",
    # PC-R7 (ii) part 3: the bond — France binds her ally Bavaria (at war with
    # Austria at the boot); the outbid opens the table with Austria
    "bind_to_war": "Bavaria", "outbid_bond": "Austria",
    # S14D-X12 (October 23, 2026): at PEACE the vassal row is disabled and the
    # typed ask is refused before the confirm — the ally Bavaria (ALLIANCE, in
    # VASSAL_MIN_STATES, under the power cap) is the court it is legal on.
    "propose_vassal": "Bavaria",
}
PROPOSAL_WORD = {  # the treaty the confirm dialogue must name
    "propose_armistice": "Armistice", "propose_peace": "Peace Treaty",
    "propose_open_borders": "Open Borders", "propose_non_aggression": "Non-Aggression",
    "propose_defensive_alliance": "Defensive Alliance", "propose_alliance": "Alliance",
    "propose_vassal": "Vassalage",
}


def _wizard_cases():
    """Every `_build_command` arm with a court on which it is legal, and both
    branches of the two conditional arms."""
    src = (SCRIPTS / "diplomacy_wizard.gd").read_text(encoding="utf-8")
    cases = []
    for action_id, _code in _arms(_func_body(src, "_build_command")):
        nation = WIZARD_NATION.get(action_id, "Prussia")
        payloads = [{}]
        if action_id == "sponsor_design":
            payloads = [{"aim": "Hanover", "amount": 200}, {"amount": 200}]
        if action_id == "grant_region_to_vassal":
            payloads = [{"region": CEDE_REGION}, {}]
        if action_id == "bid_for_allegiance":
            # PC-X45: the sum chosen on the row, and the chip's own 100
            payloads = [{"amount": 500}, {}]
        if action_id == "recognition_sweetener":
            payloads = [{"amount": 2000}, {}]                  # PC-X46
        if action_id == "set_autonomy":
            payloads = [{"level": "puppet"}, {}]               # PC-X50
        if action_id == "bind_to_war":
            payloads = [{"enemy": "Austria"}, {}]              # PC-R7 (ii) part 3
        for payload in payloads:
            cases.append([action_id, nation, payload])
    return cases


def _expected_echo(action_id, nation, payload):
    """What the census composes for a case — the branch chosen by the
    payload, as the GDScript chooses it."""
    src = (SCRIPTS / "diplomacy_wizard.gd").read_text(encoding="utf-8")
    rets = re.findall(r"return (.+)", dict(_arms(_func_body(src, "_build_command")))[action_id])
    if action_id == "sponsor_design":
        expr = rets[1] if payload.get("aim") else rets[0]
    elif action_id == "grant_region_to_vassal":
        expr = rets[1] if payload.get("region") else rets[0]
    elif action_id == "bind_to_war":
        expr = rets[1] if payload.get("enemy") else rets[0]
    else:
        assert len(rets) == 1, (action_id, rets)
        expr = rets[0]
    default_amount = {"bid_for_allegiance": 100, "recognition_sweetener": 1000}.get(action_id, 200)
    return _compose(expr.strip(), nation=nation, aim=payload.get("aim", ""),
                    amount=payload.get("amount", default_amount),
                    level=payload.get("level", "satellite"),
                    cede_region=payload.get("region", ""),
                    ask_region=payload.get("region", ""),
                    enemy=payload.get("enemy", ""))


def _wizard_board():
    C.boot()
    w = M.world
    w.nation_gold["France"] = 20000
    w.diplomatic_points = max(int(getattr(w, "diplomatic_points", 0) or 0), 20)
    w.regions[CEDE_REGION].controller = "France"
    C.refresh_view(w)
    return TestClient(M.app)


def _names(response, nation):
    from backend.display_names import display_nation
    dlg = response.get("diplomatic_dialogue") or {}
    msg = response.get("message") or ""
    return ((isinstance(dlg, dict) and dlg.get("target_nation") == nation)
            or nation in msg or display_nation(nation) in msg)


class TestTheWizardSaysWhatItSends:

    @pytest.fixture
    def env(self, monkeypatch):
        C.board_env(monkeypatch)

    def test_every_build_command_template_reaches_its_court(self, env):
        src = (SCRIPTS / "diplomacy_wizard.gd").read_text(encoding="utf-8")
        arms = _arms(_func_body(src, "_build_command"))
        assert len(arms) >= 25, len(arms)
        bad = []
        for action_id, code in arms:
            nation = WIZARD_NATION.get(action_id, "Prussia")
            for ret in re.findall(r"return (.+)", code):
                text = _compose(ret.strip(), nation=nation, aim="Hanover", amount=200, level="satellite",
                                cede_region=CEDE_REGION, ask_region="", enemy="Austria")
                client = _wizard_board()
                if action_id == "cancel_mission":
                    # A LIVE mission: "court" opens the confirm; begin it.
                    # (Without this, the cancel answers the pending confirm —
                    # which is how a first reading mistook "Very well, Sire."
                    # for a recall.)
                    opened = C.post(client, {"command": f"court {nation}"})
                    dlg = opened.get("diplomatic_dialogue") or {}
                    with contextlib.redirect_stdout(io.StringIO()):
                        client.post("/respond_to_diplomatic_dialogue",
                                    json={"choice": "Begin mission",
                                          "dialogue_id": dlg.get("dialogue_id")})
                    assert M.world.active_diplomatic_mission, "no mission to cancel"
                response = C.post(client, {"command": text})
                if action_id in PROPOSAL_WORD:
                    dlg = response.get("diplomatic_dialogue") or {}
                    pattern = (r"regarding the [\w\- ]*" + PROPOSAL_WORD[action_id]
                               + r"[\w\- ]* proposal to " + nation)
                    ok = (dlg.get("target_nation") == nation
                          and re.search(pattern, response.get("message") or "") is not None)
                elif action_id == "propose_white_peace":
                    continue    # display-only echo — pinned below
                elif action_id == "cancel_mission":
                    ok = (response.get("success") and _names(response, nation)
                          and not M.world.active_diplomatic_mission)
                else:
                    ok = _names(response, nation)
                if not ok:
                    bad.append((action_id, text, (response.get("message") or "")[:100]))
        assert bad == [], bad[:5]

    @staticmethod
    def _echo_key(action_id, payload=None):
        """The key `main.gd` looks the echo note up by for this wizard row:
        the payload's `echo_key` (S14E-X125: stamped by the wizard on the two
        rows that share "propose_common_peace" with another echo), else its
        `action`."""
        if action_id == "outbid_bond":
            return "outbid_bond"
        if action_id == "open_settlement" and (payload or {}).get("gold_offer"):
            return "open_settlement_offer"
        # S14E-X128: the rule "an echo that cannot be typed is display-only"
        # holds for the row the backend flags (`echo_display_only`: it opens
        # one court of several; typed, the echo opens the whole table) - the
        # wizard keys it "open_settlement_alone"
        if action_id == "open_settlement" and (payload or {}).get("echo_display_only"):
            return "open_settlement_alone"
        return action_id

    def _structured(self, action_id, nation, payload=None):
        """Drive the wizard's structured road and its echo, typed."""
        src = (SCRIPTS / "diplomacy_wizard.gd").read_text(encoding="utf-8")
        code = dict(_arms(_func_body(src, "_build_command")))[action_id]
        rets = re.findall(r"return (.+)", code)
        region = (payload or {}).get("region", "")
        # The cede arm returns its bare form first and the named province
        # last; every other structured arm has one return.
        echo = _compose(rets[-1].strip() if region else rets[0].strip(),
                        nation=nation, cede_region=region)
        data = {"action": {"open_settlement": "propose_common_peace",
                           "outbid_bond": "propose_common_peace"}.get(action_id, action_id),
                "target_nation": nation}
        # S14E-X128: `echo_display_only` is a flag on the Cabinet row the
        # wizard reads, not a request field - it never rides the wire
        data.update({k: v for k, v in (payload or {}).items() if k != "echo_display_only"})
        client = _wizard_board()
        structured = C.post(client, {"command": echo, **data})
        after_structured = snapshot(M.world)
        client = _wizard_board()
        typed = C.post(client, {"command": echo})
        after_typed = snapshot(M.world)
        return echo, structured, typed, after_structured, after_typed

    @staticmethod
    def _same(a, b):
        da = a.get("diplomatic_dialogue") or {}
        db = b.get("diplomatic_dialogue") or {}
        return (bool(a.get("success")) == bool(b.get("success"))
                and (da.get("type") if isinstance(da, dict) else None)
                == (db.get("type") if isinstance(db, dict) else None)
                and (a.get("message") or "") == (b.get("message") or ""))

    def test_an_echo_is_its_own_order_or_says_it_is_not(self, env):
        """Every structured echo, TYPED (as the up-arrow re-sends it), must do
        what the structured road did — unless the wizard lists it as display
        copy, which main.gd then keeps off the up-arrow."""
        src = (SCRIPTS / "diplomacy_wizard.gd").read_text(encoding="utf-8")
        display_only = set(re.findall(r'^\t"(\w+)": "',
                                      src[src.index("const ECHO_IS_DISPLAY_ONLY"):
                                          src.index("func echo_note")], re.M))
        cases = [("open_settlement", "Austria", None),
                 ("propose_white_peace", "Austria", None),
                 ("grant_region_to_vassal", "Holland", {"region": CEDE_REGION}),
                 ("grant_region_to_vassal", "Holland", None),
                 # PC-R7 (ii) part 3: the bid rides the structured road only
                 ("outbid_bond", "Austria", {"counsel_coverage": ["Austria"], "bond_bid": 1000}),
                 # S14E-X125: the counsel's lever row (the court alone, the sum
                 # staged) rides the structured road only, too
                 ("open_settlement", "Austria", {"counsel_coverage": ["Austria"], "gold_offer": 1000}),
                 # S14E-X128: the court alone WITHOUT a staged sum (the lever the
                 # chest cannot fund; a coverage the counsel stamped) - typed,
                 # the echo opens the whole table, so it is display copy too
                 ("open_settlement", "Austria", {"counsel_coverage": ["Austria"],
                                                 "echo_display_only": True})]
        for action_id, nation, payload in cases:
            echo, structured, typed, s_state, t_state = self._structured(
                action_id, nation, payload)
            same = self._same(structured, typed) and s_state == t_state
            # S14E-X125: the note is looked up the way main.gd looks it up —
            # `echo_key` first, else the action the payload names — not by the
            # wizard's action id (for the Outbid row that was a lookup main.gd
            # never made: its `data["action"]` is "propose_common_peace").
            key = self._echo_key(action_id, payload)
            if key in display_only:
                assert not same, (action_id, "listed as display copy but its echo "
                                  "does the same thing — take it off the list")
            else:
                assert same, (action_id, echo, (structured.get("message") or "")[:80],
                              (typed.get("message") or "")[:80])
        # S14E-X128: + "open_settlement_alone" (the court alone out of a larger table)
        assert display_only == {"propose_white_peace", "outbid_bond", "open_settlement_offer",
                                "open_settlement_alone"}
        # the wizard stamps exactly the keys the census treats as display copy
        arm = _func_body(src, "_structured_payload_for_action")
        stamped = set(re.findall(r'"echo_key"\]?\s*[:=]\s*"(\w+)"', arm))
        assert stamped == {"outbid_bond", "open_settlement_offer", "open_settlement_alone"}, stamped

    def test_the_cede_echo_names_the_province(self, env):
        echo, structured, typed, s_state, _t = self._structured(
            "grant_region_to_vassal", "Holland", {"region": CEDE_REGION})
        assert echo == f"cede {CEDE_REGION} to Holland"
        assert structured.get("success") and M.world.regions[CEDE_REGION].controller == "Holland"

    def test_main_keeps_display_copy_off_the_up_arrow(self):
        src = read_gd(SCRIPTS / "main.gd", encoding="utf-8")
        body = _func_body(src, "_on_wizard_structured_command_selected")
        # S14E-X125: the lookup reads the payload's own `echo_key` before its
        # action ("propose_common_peace" is shared by three rows, and the
        # action-keyed lookup never found the Outbid row's note)
        assert ('diplomacy_wizard.echo_note(str(data.get("echo_key", '
                'data.get("action", ""))))') in body
        gate = body.index('if echo_note == "":')
        assert body.index("_add_to_history(command)") > gate

    def test_the_vassal_and_reward_templates_reach_their_subject(self, env):
        ledger = (SCRIPTS / "diplomatic_ledger.gd").read_text(encoding="utf-8")
        reward = (SCRIPTS / "reward_dialog.gd").read_text(encoding="utf-8")
        templates = [_compose(ret.strip(), nation="Holland")
                     for _a, code in _arms(_func_body(ledger, "_vassal_chip_command"))
                     for ret in re.findall(r"return (.+)", code)]
        assert len(templates) == 4
        for tpl in re.findall(r'("(?:endow|grant|revoke) " \+ m_name[^,\n]*)', reward):
            templates.append(_compose(tpl.strip(), m_name="Ney", region=CEDE_REGION))
        assert len(templates) == 7, templates
        bad = []
        for text in templates:
            client = _wizard_board()
            response = C.post(client, {"command": text})
            subject = "Holland" if "Holland" in text else "Ney"
            if subject not in (response.get("message") or ""):
                bad.append((text, (response.get("message") or "")[:100]))
        assert bad == [], bad

    def test_the_generals_chips_reach_their_man(self, env):
        mm = (SCRIPTS / "marshal_management.gd").read_text(encoding="utf-8")
        verbs = set(re.findall(r'"order:(\w+):"', mm))
        assert verbs == {"fortify", "unfortify", "drill"}
        main = read_gd(SCRIPTS / "main.gd", encoding="utf-8")
        assert '_on_reward_command("commission " + candidate_name)' in main
        client = _wizard_board()
        response = C.post(client, {"command": "commission Marmont"})
        assert response.get("success") and "Marmont" in response["message"]
        assert M.world.get_marshal("Marmont") is not None


# ═══════════════════════════════════════════════════════════════════════════
# The Admiralty's backend-composed chips (engine-free)
# ═══════════════════════════════════════════════════════════════════════════
class TestTheAdmiraltyChipsAreTheirGates:

    def test_every_chip_on_three_boards(self, monkeypatch):
        """Each enabled chip's command acts; each disabled chip's command is
        refused — on the boot board, a poor board and after a keel."""
        C.board_env(monkeypatch)
        from backend.game_logic.ledger import build_strategic_ledger

        def boards():
            yield "boot", lambda w: None
            yield "poor", lambda w: w.nation_gold.__setitem__("France", 100)
            yield "keel", "keel"

        checked = 0
        for label, prep in boards():
            client = TestClient(M.app)
            C.boot()
            M.world.nation_gold["France"] = 20000
            if prep == "keel":
                C.post(client, {"command": "build ships"})
            else:
                prep(M.world)
            admiralty = build_strategic_ledger(M.world).get("admiralty") or {}
            chips = admiralty.get("chips") or []
            assert chips, label
            for chip in chips:
                C.boot()
                M.world.nation_gold["France"] = 20000
                if prep == "keel":
                    C.post(TestClient(M.app), {"command": "build ships"})
                else:
                    prep(M.world)
                response = C.post(TestClient(M.app), {"command": chip["command"]})
                assert bool(response.get("success")) == bool(chip["enabled"]), (
                    label, chip["command"], chip.get("reason"),
                    (response.get("message") or "")[:100])
                checked += 1
        assert checked >= 6


# ═══════════════════════════════════════════════════════════════════════════
# The inventory: every chip and template in the client is reviewed
# ═══════════════════════════════════════════════════════════════════════════
def _chip_urls(src):
    out = []
    for m in re.finditer(r"\b(?:Utils\.bb_button_chip|_button_chip)\(", src):
        i, depth, quote, buf = m.end(), 0, None, []
        while i < len(src):
            ch = src[i]
            if quote:
                buf.append(ch)
                if ch == quote:
                    quote = None
            elif ch in "\"'":
                quote = ch
                buf.append(ch)
            elif ch in "([{":
                depth += 1
                buf.append(ch)
            elif ch in ")]}":
                if depth == 0:
                    break
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                break
            else:
                buf.append(ch)
            i += 1
        out.append(re.sub(r"\s+", " ", "".join(buf).replace("\\\n", " ")).strip())
    return out


# Every chip url in the client, with its verdict. A new chip fails until a
# row names how it is driven — the memo's "0 unreviewed rows".
REVIEWED = {
    # region_panel.gd — DRIVEN by TestEveryPanelChipIsHonoured
    ("region_panel.gd", '"do:recruit " + str(arm) + " in " + _region'): "driven (CN-3 + here)",
    ("region_panel.gd", '"do:buy substitutes for " + str(sub_q.get("recipient", ""))'): "driven; quote drift-pinned",
    ("region_panel.gd", '"do:" + str(def[2]) % _region'): "driven (five buildings)",
    ("region_panel.gd", '"do:build watchtower in " + _region'): "driven",
    # SR-5b / NV-D9 (Sept 28, 2026): the naval yard's chip — lit only where
    # `can_build` passes (the backend's `build_terms.naval_yard.refusal`).
    ("region_panel.gd", '"do:build naval yard in " + _region'): "driven (SR-5b): builds the naval_yard it names",
    ("region_panel.gd", '"do:repair buildings in " + _region'): "driven",
    ("region_panel.gd", '"do:repair " + _region'): "driven",
    ("region_panel.gd", '"do:build ships"'): "driven; nation-scoped, the yard disclosed (NV-12)",
    ("region_panel.gd", '"do:land " + who + " in " + _region'): "driven (the quote step)",
    ("region_panel.gd", '"do:" + m_name + ", attack " + enemy_shown'): "driven; at-war courts only",
    # Row CC, CC-2 "March here" (October 2026): the march / support / attack
    # chips send the backend QUOTE's own command — every quote drift-pinned
    # against POST /command on a fresh board (tests/test_cc2_march_here.py),
    # the panel driven against real quotes (tools/cc_client_harness.gd).
    ("region_panel.gd", '"do:" + str(q.get("command", ""))'): "driven; the quote drift-pinned (CC-2)",
    # Row BA, BA-2 (November 15, 2026): the plan's chips — a `bring` row of an
    # attack quote (`order_quotes.bring_quotes`: the EXISTING support quote).
    # Every row's command is SENT on a fresh board and the muster read after it
    # (tests/test_ba2_backend_walls_guns_plan.py::TestBringQuotes — an order is
    # offered if and only if sending it brings the corps), and through
    # POST /command with the price checked
    # (tests/test_ba2_the_walls_and_the_guns.py::TestThePlanIsOrderable).
    ("region_panel.gd", '"do:" + str(b.get("command", ""))'):
        "the bring row's own command; sent and the muster read after it (BA-2)",
    ("order_confirm_card.gd", '"do:" + str(b.get("command", ""))'):
        "the same rows on the attack's card; the press is handed to main.gd's own send road (BA-2)",
    # Row IC, Session 2 (IC-7, November 20, 2026): a button for every simple
    # order. Each chip carries a row's own `command` — the order's line as the
    # read-back reads it (`order_quotes.enemy_alts` / `march_thens` /
    # `look_rows`), so the chip and the typed line are one reader; a row the
    # game would refuse is `bb_chip_disabled` beside the game's own reason.
    # Driven by `tests/test_ic7_the_buttons.py` (every ok row is taken by the
    # command road at the price it names; every refused row is refused).
    ("order_confirm_card.gd", '"do:" + str(a.get("command", ""))'):
        "the card's other simple orders and a march's 'then' — the row's own line (IC-7)",
    ("region_panel.gd", '"do:" + str(r.get("command", ""))'):
        "'Look at it' — the row's own scout line, priced and refused by the state probe (IC-7)",
    # Row BA, BA-3 (November 15, 2026): the day's chips. Each carries the
    # block's own `command` (an order the game already has, quoted by
    # `battle_day.the_offer` from `order_quotes`) or its word; a dim chip has no
    # url. The orders are sent and the purse read after them through the real
    # server (`tests/test_ba3_the_rounds.py::TestAWordIsFreeOfActions`); the
    # client's press is claimed by the walk (`tools/ba1_acts_walk.py`: one
    # press, one word; a dim chip sends nothing) and pressed in the real client
    # against a real server (`tools/ba3_mode_c_walk.py`, three boards).
    ("battle_acts.gd", '"day:%d" % i'):
        "the table's day chips: the index of the block's chip; the press emits its command or word on the host's word_given (BA-3)",
    # Row BA, BA-6 (November 17, 2026): the readers' lever 4 — "+N more" on a crowded day. It sends
    # nothing: pressing it shows the group's hidden chips in place ("show fewer" puts them back) and
    # re-lays the panel (`_relay_the_day`, BA6-R14); the digits are unchanged. The walk claims the toggle
    # and the re-lay (`tools/ba1_acts_walk.py` BA6-4), the switch-off table catches both
    # (`ba6_more_toggle`, `ba6_more_relay`).
    ("battle_acts.gd", "DAY_MORE_KEY"):
        "shows or hides the group's hidden chips in place; sends no order (BA-6, lever 4)",
    ("main.gd", '"day:" + command'):
        "a day read from the notice with no tableau held: the block's chip as a log line; main.gd's own guarded send road (BA-3)",
    ("main.gd", '"dayopen:" + enemy_key'):
        "the end-turn gate's \"Take the field\" for a day that still awaits our word: opens that day's table by the notice's own road (`_open_battle_day`), sends no order (BA-3)",
    ("region_panel.gd", '"do:" + command'):
        "the same chips above the province panel's ATTACK rows; handed to main.gd's send road (BA-3)",
    ("region_panel.gd", '"order:unfortify:" + m_name'): "driven",
    ("region_panel.gd", '"order:fortify:" + m_name'): "driven",
    ("region_panel.gd", '"order:drill:" + m_name'): "driven; dimmed with the executor's reason",
    ("region_panel.gd", '"order:scout:" + m_name'): "driven",
    # CF-6 (Oct 17, 2026): Hold · Fall back · Garrison — one expression, three
    # verbs; driven here (the judge's hold / retreat / garrison arm) and in
    # tests/test_cf_the_four_rows.py.
    ("region_panel.gd", '"order:" + verb + ":" + m_name'): "driven; dimmed with the probe's reason",
    ("region_panel.gd", '"negotiate:" + controller'): "opens the wizard at that court; sends nothing",
    # NUI "The Admiralty on the Map" (Sept 23, 2026): THE SEA block's link
    ("region_panel.gd", '"goal:" + _region'): "row IC directives: sends 'the war goal is <province>' (free; the server reads and gates it); shown only on an enemy's province",
    ("region_panel.gd", '"goalclear:" + str(goal.get("court", ""))'): "row IC directives: sends 'clear the war goal against <court>' (free); shown only on the open goal's province",
    ("region_panel.gd", '"admiralty"'): "opens THE ADMIRALTY (Ledger book 7) via main.gd; sends nothing",
    # marshal_management.gd
    ("marshal_management.gd", '"order:unfortify:" + chip_name'): "same command as the panel's",
    ("marshal_management.gd", '"order:fortify:" + chip_name'): "same command as the panel's",
    ("marshal_management.gd", '"order:drill:" + chip_name'): "same command; dimmed with the card's reason",
    # CF-6's sibling CF-X1: the card's Hold · Fall back · Garrison.
    ("marshal_management.gd", '"order:" + verb + ":" + str(m.get("name", ""))'): "same commands as the panel's; dimmed with the card's reason",
    ("marshal_management.gd", '"commission:" + cname'): "driven: `commission <name>`",
    ("marshal_management.gd", '"commission_open"'): "opens the bench; sends nothing",
    ("marshal_management.gd", '"ordersort:" + t[0]'): "re-sorts the order's rows from the cache; sends nothing",
    ("marshal_management.gd", '"title:" + str(m.get("name", ""))'): "row MC: POST /confer_title; dimmed with the quote's refusal when it cannot be conferred",
    ("marshal_management.gd", '"commission_back"'): "closes the bench; sends nothing",
    ("marshal_management.gd", '"reward:" + str(index)'): "opens the reward dialog; its commands driven",
    # PC15-10 B1 "The Antechamber" (Sept 26, 2026): the card's "Hear him"
    # chip — fetches the waiting petition (GET /marshal_petition) into its
    # dialog; its answers are the petition endpoint's, pinned in
    # tests/test_b1_the_antechamber.py.
    ("marshal_management.gd", '"audience:open"'): "opens the waiting petition's dialog; sends nothing",
    ("marshal_management.gd", "url_meta"): "the wrapper's own body",
    ("marshal_management.gd", "url_meta: String"): "the wrapper's signature",
    # diplomatic_ledger.gd
    ("diplomatic_ledger.gd", "meta"): "vassal:<action>:<nation> — driven via _vassal_chip_command; vassal_cede opens the wizard",
    ("diplomatic_ledger.gd", '"talleyrand_assess"'): "sends `Talleyrand, assess our situation` (W6-9)",
    # strategic_ledger.gd — backend-composed
    ("strategic_ledger.gd", '"do:" + str(chip.get("command", ""))'): "driven: the Admiralty's chips",
    # UXR3-F5 (Pre-Deploy S12 part 2): the Orders tab's Cancel became a chip
    # (it was a bracketed [url] word) — the same `cancel:` meta, sent by the
    # ledger itself through POST /cancel_order; it greys to "Sent: Cancel"
    # while the request is out. Gated on the turn's actions (dimmed with
    # bb_chip_disabled otherwise). Driven by the war-room road `ledger_cancel`.
    ("strategic_ledger.gd", '"cancel:" + mname'): "cancels the standing order via /cancel_order; gated on actions",
    # Session UI-5: the Territories book's sort — a client-side re-order of the rows it shows (income / name), no command sent
    ("strategic_ledger.gd", '"terr:sort:" + str(opt[0])'): "client-side: re-sorts the Territories table it is drawn on; sends nothing",
    # Session UI-6 (F08 — "show recruit as a button"): the Manpower book's levy chip per arm, the typed
    # `recruit <arm>` (the capital's default levy the book's card quotes) down the Admiralty chips' road
    # (`naval_command` -> main's `_on_naval_command`); a closed depot, an empty pool or a pool under one levy
    # dims it with bb_chip_disabled, the reason its hover.
    ("strategic_ledger.gd", '"do:recruit " + pool_type'): "sends `recruit <arm>` (the capital levy the card quotes); dimmed when the pool cannot levy",
    # main.gd — SR-5r RF-4b: the lapse forecast's "repeal X instead" chip on
    # the end-turn banner and the terminal dispatch (backend-composed; the
    # typed `repeal <law>` down the ledger's chip road). Driven through
    # /command in tests/test_rf4b_the_laws_everywhere.py — the law repealed,
    # the forecast cleared.
    ("main.gd", '"do:" + str(rescue.get("command", ""))'): "driven: the forecast's repeal lever (RF-4b)",
    # tutorial_overlay.gd
    ("tutorial_overlay.gd", '"suggest:" + str(step["suggest"])'): "fills the line, never sends (T-B1 pins each parse)",
    ("tutorial_overlay.gd", '"skipdone:"'): "concludes the lesson; sends nothing",
    # Sept 23, 2026 (the School of War refresh): the two new chips, both
    # observe-only — neither reaches /command.
    ("tutorial_overlay.gd", '"skipstep:"'): "releases the current card with a word; sends nothing",
    ("tutorial_overlay.gd", '"open:" + str(step["open"])'): "asks main.gd to open the real Cabinet on the named court (open_cabinet), or the Strategic Ledger on the named book (open_ledger — RF-4c's LAWS card); sends nothing",
    # dispatch_view.gd — UXR3-23 (Pre-Deploy S12): the TODAY orders, chips now
    ("dispatch_view.gd", '"type:" + str(order)'): "fills the command line with the briefing's own order and closes the dispatch onto it (main.gd's _on_tutorial_suggest_command); never sends",
    # S14D-X3 (October 23, 2026): the law line's door to the eighth book, on
    # both dispatch renderers — the same ledger opener T then 8 uses
    # (main.gd's _on_tutorial_open_ledger); neither sends.
    ("dispatch_view.gd", '"ledger:7"'): "opens the Strategic Ledger on THE LAWS through main.gd's _on_tutorial_open_ledger (ledger_tab_requested); never sends",
    # RE-C (RECURRING_EVENTS_SPEC.md §12b.1, November 2, 2026): the Correspondence
    # page's chips — from the consequence to its remedy; none sends an order.
    ("dispatch_view.gd", '"corr:read:" + str(mailbox_id)'): "the desk's Read the letter ▸ — closes the view and takes the rail card's road (POST /mailbox/activate through main.gd's _on_correspondence_read_letter); never sends",
    ("dispatch_view.gd", '"corr:court:" + nation'): "the court chip — closes the view and opens that court's Cabinet page through main.gd's guarded _on_ledger_open_diplomacy_for; never sends",
    ("dispatch_view.gd", '"ledger:6"'): "the Admiralty chip — the Strategic Ledger on THE ADMIRALTY through _on_tutorial_open_ledger (ledger_tab_requested); never sends",
    # Session UI-2 (November 11, 2026): the Congress card's chip (it was a bare [url=]).
    ("diplomatic_ledger.gd", '"congress_court:" + nation'): "opens that court's Cabinet page through open_diplomacy_for (the existing `open_diplomacy_for` road); never sends",
    # Session UI-2 (November 12, 2026): the settlement table's "+ / − Add demand" became a chip (it was a bare [url=]).
    ("proposal_confirm_popup.gd", '"addmenu:%d" % court_index'): "toggles that court's demand menu open or shut (_add_demand_expanded, then the table re-renders and re-fits); never sends",
    ("main.gd", '"ledger:7"'): "the terminal dispatch's twin of the LAWS door — _on_output_meta_clicked → _on_tutorial_open_ledger; never sends",
    # Row PW "Plain Words" (November 18, 2026 — the first playtest). Five chips.
    # The order that TAKES the province a corps stands in: the chip names the
    # corps; `_pw_take_where_he_stands` reads his own `tactical_state.stands_on`
    # (the backend's reading, `world_state._stands_on` <- `ground.standing`) and
    # sends ITS command through main.gd's guarded map-order road only where
    # nothing holds the province; a garrison, works or an enemy corps open the
    # order card instead (the quote, the odds). The command is the attack
    # road's own, sent and read back in
    # `tests/test_pw_plain_words.py::TestTheOrderThatTakes`.
    ("main.gd", '"pwtake:" + str(row.get("key", ""))'):
        "the end-turn ask's \"Take <province>\": the corps' own stands_on command by main.gd's guarded send road when nothing holds the ground, else the order card (row PW)",
    # The order card's remedy for a move that would enter and not take: "do:" +
    # the quote's `remedy_command` (the backend's, `ground.entering`) is handed
    # to main.gd's send road like the bring rows above; for a garrison or works
    # the chip is "take:<province>" and opens that order's OWN card (its
    # reckoning) — nothing is sent by the press.
    ("order_confirm_card.gd", "chip_meta"):
        "the quote's own remedy command on the card (\"Storm it instead\"): handed to main.gd's send road, or — a garrison, works — opens the take order's own card and sends nothing (row PW)",
    # Row FUN, FUN-1 (November 25, 2026): a march refused at a court's closed
    # border (at PEACE — `strategic.border_can_be_opened`) offers that court's
    # open-borders proposal: the press opens the Diplomacy window on the court
    # (`diplomacy_requested` → `main._on_order_card_diplomacy`), sends nothing.
    ("order_confirm_card.gd", '"diplo:" + closed'):
        "the refused march's \"Ask <court> for open borders\": opens the Diplomacy window on that court and sends nothing — diplomacy is never typed (row FUN, FUN-1)",
    # Row FUN, FUN-2 (November 26, 2026): the erase warning's "Offer <court>
    # peace now" - the press closes the card and opens the peace table with
    # that court (`peace_requested`); nothing is sent by the press.
    ("order_confirm_card.gd", '"peace:" + court'):
        "the erase warning's \"Offer <court> peace now\": closes the card and opens the peace table with that court, sends nothing (row FUN, FUN-2)",
    # Row FUN, FUN-2 (the real-client press, November 27, 2026): the same button
    # on the province window, above its march and attack chips (which send at
    # once, with no card): the panel shuts and the card's road opens the peace
    # table (`peace_requested` -> `main._on_region_peace_requested`).
    ("region_panel.gd", '"peace:" + court'):
        "the province window's \"Offer <court> peace now\" beside the price of the province falling: shuts the panel and opens the peace table with that court, sends nothing (row FUN, FUN-2)",
    # THIS DEAL's "Take <province>" beside a province an ally only occupies:
    # the guided table's own demand row for it (`plain_deal.allies_hand_back[]
    # .claims[]`, built from the court's `demand_suggestions`), sent as any
    # row's add is (`_emit_settlement_action`); the table restages.
    ("proposal_confirm_popup.gd", '"dealclaim:%d:%d" % [i, c]'):
        "the table's own guided demand for that province, by the per-court rows' road (_emit_settlement_action); restages the table (row PW)",
    # The land question under a press of "Offer them more": the named button
    # sends the table's own add verb for that one clause (the backend's
    # `land_offers` row: `settlement_demand_add`, group offer) — the ONLY road
    # by which the player's land enters the offer
    # (`tests/test_pw_plain_words.py::TestThePeaceTableInPlainWords`); "No —
    # keep it" strikes the question in place and sends nothing.
    ("proposal_confirm_popup.gd", '"landoffer:" + str(i)'):
        "the backend's land_offers row: the table's add verb for that one named province, by _emit_settlement_action; restages the table (row PW)",
    ("proposal_confirm_popup.gd", '"landkeep:" + str(i)'):
        "declines the land question in place (the row is marked kept, the head re-renders); never sends (row PW)",
}


class TestTheInventoryIsComplete:

    def test_every_chip_url_is_reviewed(self):
        found = set()
        for path in sorted(gd_files(SCRIPTS)):
            if path.name == "utils.gd":
                continue
            for expr in _chip_urls(read_gd(path, encoding="utf-8")):
                found.add((path.name, expr))
        unreviewed = sorted(found - set(REVIEWED))
        stale = sorted(set(REVIEWED) - found)
        assert unreviewed == [], unreviewed
        assert stale == [], stale

    def test_the_census_sees_a_new_chip(self):
        """Sensitivity: a chip added to a producer is caught."""
        src = (SCRIPTS / "region_panel.gd").read_text(encoding="utf-8")
        planted = src + '\n\tvar x = Utils.bb_button_chip("do:burn " + _region, "Burn", "fff", "000")\n'
        assert '"do:burn " + _region' in _chip_urls(planted)
        assert ("region_panel.gd", '"do:burn " + _region') not in REVIEWED


# ═══════════════════════════════════════════════════════════════════════════
# Session UI-6 (November 13, 2026): the province panel's two new links
# ═══════════════════════════════════════════════════════════════════════════
# A marshal's NAME in FORCES PRESENT and his "+N orders" toggle are [url] links,
# not bb_button_chip calls, so the chip inventory above does not see them. Each
# is reviewed HERE: neither sends a command (the chips under them do, and those
# are the rows above), and each is handled by `_on_meta_clicked`.
REVIEWED_PANEL_METAS = {
    "select:": "selects the marshal on the map (region_panel.marshal_select_requested -> main.gd); sends nothing",
    "toggle:orders:": "opens/shuts that marshal's remaining order chips in place (a local re-render); sends nothing",
}


class TestThePanelsLinkMetasAreReviewed:

    def _panel(self):
        return (C.SCRIPTS / "region_panel.gd").read_text(encoding="utf-8")

    def test_every_url_meta_the_panel_writes_is_a_chip_or_reviewed(self):
        src = self._panel()
        written = set()
        for m in re.finditer(r"\[url=([a-z_]+:?[a-z_]*:?)", src):
            written.add(m.group(1))
        # the chips' own metas (do:/order:/negotiate:/admiralty/toggle:build/
        # toggle:march_more) are the bb_button_chip rows in REVIEWED or the two
        # long-standing toggles; the rest must be named above
        # (row BA, BA-2: `toggle:bring` is the third fold — the ATTACK rows'
        # "Bring up" line, opened and shut in place; it sends nothing)
        long_standing = {"toggle:build", "toggle:march_more", "toggle:bring", "toggle:", "toggle"}
        unreviewed = sorted(w for w in written
                            if w not in REVIEWED_PANEL_METAS and w not in long_standing)
        assert unreviewed == [], unreviewed
        for meta in REVIEWED_PANEL_METAS:
            assert f"[url={meta}" in src, meta

    def test_each_reviewed_meta_is_handled_and_sends_no_command(self):
        src = self._panel()
        handler = src.split("func _on_meta_clicked(", 1)[1].split("\nfunc ", 1)[0]
        for meta in REVIEWED_PANEL_METAS:
            assert f'meta_str.begins_with("{meta}")' in handler, meta
        select = handler.split('begins_with("select:")', 1)[1]
        assert "marshal_select_requested.emit(picked)" in select
        assert "region_command.emit" not in select.split("\n\tel", 1)[0]
        toggle = handler.split('begins_with("toggle:orders:")', 1)[1].split('begins_with("select:")', 1)[0]
        assert "region_command.emit" not in toggle and "_orders_open" in toggle
