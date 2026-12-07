"""Row FUN, Session FUN-B5 (the guns) - the harvest `tools/_funb5_measure.py` reads.

A child plays one 40-turn campaign of 1805 exactly as `tools/_funb1_measure.py`'s
child does (the same driver, the same seeds, the same two plays, the battlefield
up) and keeps every field battle's inputs as that tool keeps them - so every
older reader of a kept battle reads these too. Beside them it keeps, for the guns:

  per battle (`more`):
    turn, player      the turn it was fought in; the player's nation
    bonus, glorious   the defender's ground and works (what the resolver multiplies
                      his strength by, less one); a glorious charge (the two
                      figures are doubled after the field)
    guns              each side's gun corps that ANSWERED THE CALL from next door:
                      was it kept there, the row it has (or would have) on the
                      field, the row it has (or would have) at the edge, and the
                      side's committed strength and engaged bodies WITH it on the
                      field and WITHOUT - the executor's own two sums
                      (`_committed_reinforcement_strength`, `_committed_bodies`),
                      read again on the other list. Pure reads: no dice, no state.
    map               every gun corps of either side's nation as the battle found
                      it: in the province, answered (up / kept next door), firing
                      from next door unasked, beside it and silent, or away
    seen              the day as the field fought it with the campaign's own
                      dice: the corps, the batteries, each hour's events and guns,
                      the words said, the lines at the day's end
  per campaign:
    trace             every gun corps at each turn's end: where, how strong, alone
                      in its province, an enemy army in a province beside it; and
                      (December 6) the men of its own nation's line in its
                      province, the hops to the nearest body of that line, and the
                      largest body of it within six hops
    bombards          every bombardment ordered (by whom, on whom, did it fire)
    end               the gun corps standing when the campaign ends

Nothing here moves the campaign: the only calls added are reads, none draws a
die. `--check` proves it on a short campaign (this child's battles against
`_funb1_measure`'s own child's, figure for figure).

    .venv/Scripts/python.exe tools/_funb5_harvest.py --harvest --runs <dir> [--jobs 6] [--turns 40]
    .venv/Scripts/python.exe tools/_funb5_harvest.py --check [--turns 8] [--seed historical]

THIS PARENT RUNS PLAIN (never `-X utf8`), with `INK_IRON_FIELD` and
`INK_IRON_GUN_CORPS` unset (the new start), or `INK_IRON_GUN_CORPS=0` for the
old one.
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEEDS = ("historical", "austerlitz", "marengo", "ulm", "jena", "wagram", "lodi")
PLAYS = ("commanded", "ambient")


def _plain(value):
    """A JSON copy (the field's record is ints, strings and lists of them)."""
    return json.loads(json.dumps(value))


def _child(play: str, seed: str, turns: int, out: str, runs: str, plain: bool) -> int:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tools"))
    import _funb1_measure as B1
    B1.RUNS = pathlib.Path(runs)
    B1.RUNS.mkdir(parents=True, exist_ok=True)
    if plain:
        return B1._child(play, seed, turns, out)        # `--check`: the older child, untouched

    os.environ["INK_IRON_FIELD"] = "1"
    from backend.commands import combat_executor as ce
    from backend.commands.combat_executor import CombatExecutor
    from backend.game_logic import battle_field as bf
    from backend.game_logic import battle_hand as bh
    from backend.game_logic import combat as cb
    from backend.models.world_state import WorldState

    more: list = []
    pending: dict = {}
    trace: list = []
    bombards: list = []
    real_fight = bf.fight
    real_guns = CombatExecutor._field_guns
    real_resolve = cb.CombatResolver.resolve_battle
    real_bombard = CombatExecutor._execute_bombardment
    real_turn = WorldState.advance_turn
    resolve_sig = inspect.signature(real_resolve)

    def seen_of(record: dict) -> dict:
        sides = {}
        for name, side in (record.get("sides") or {}).items():
            sides[name] = {"lead": side.get("lead"),
                           "corps": [{k: c.get(k) for k in ("name", "nation", "arm", "nature", "men", "lead",
                                                             "seat", "blocks", "battery", "guns", "post",
                                                             "next_door", "edge", "own_guns", "hour", "road",
                                                             "off", "sovereign")
                                      if c.get(k) not in (None, "", 0, False) or k in ("name", "men")}
                                     for c in side.get("corps") or []]}
        hours = []
        for entry in record.get("timeline") or []:
            hour = {"hour": entry.get("hour"), "events": entry.get("events") or []}
            if "guns" in entry:
                hour["guns"] = entry["guns"]
            hour["bat"] = {i: v for i, v in (entry.get("blocks") or {}).items()
                           if (record.get("blocks") or {}).get(i, {}).get("guns")}
            hours.append(hour)
        return _plain({
            "ended": record.get("ended"), "gave_way": record.get("gave_way"), "spent": record.get("spent"),
            "sides": sides,
            "batteries": {i: b for i, b in (record.get("blocks") or {}).items() if b.get("guns")},
            "hours": hours, "guns": record.get("guns"), "hand": record.get("hand"),
        })

    def fight(setup_, bodies, strength, price, rng=None, routs=(None, None)):
        fought = real_fight(setup_, bodies, strength, price, rng=rng, routs=routs)
        if not bh.looking_ahead():
            row = pending.pop(id(setup_), None) or {}
            row["played"] = [int(fought["attacker"]), int(fought["defender"])]
            try:
                row["seen"] = seen_of(fought.get("record") or {})
            except Exception as err:           # a reader's fault never stops a campaign
                row["harvest_error"] = repr(err)
            more.append(row)
        return fought

    def where_of(gun, battle: str, beside: set, on_field: set, answered: set, next_door: set, fired: set) -> str:
        name, at = str(gun.name), str(getattr(gun, "location", "") or "")
        if name in next_door:
            return "answered_next_door"
        if name in on_field:
            return "answered_up" if name in answered else "here"
        if name in fired:
            return "fires_next_door"
        if at == battle:
            return "here_out"                 # in the province and no corps of this battle
        return "beside_silent" if at in beside else "away"

    def field_guns(self, ctx, setup):
        ahead = bh.looking_ahead()
        # every gun corps' row as the field would have it, read BEFORE the real
        # call takes a row kept next door off the field (a copy: a pure read)
        before = ({} if ahead else
                  {side: {str(r.get("name") or ""): dict(r) for r in (setup.get(side) or [])
                          if isinstance(r, dict) and r.get("arm") == "artillery"} for side in bf.SIDES})
        out = real_guns(self, ctx, setup)
        if ahead:
            return out
        try:
            world = ctx.world
            battle = str(getattr(ctx, "battle_region_name", "") or "")
            region = world.get_region(battle) if battle else None
            beside = set(getattr(region, "adjacent_regions", None) or ())
            answered = {str(a.name) for a in (getattr(ctx, "artillery_reinforced_adjacent", None) or [])}
            kept_next = set(getattr(ctx, "guns_next_door", None) or ())
            edge = setup.get("edge_guns") if isinstance(setup.get("edge_guns"), dict) else {}
            row = pending.setdefault(id(setup), {})
            row["turn"] = int(getattr(world, "current_turn", 0) or 0)
            row["player"] = str(getattr(world, "player_nation", "") or "")
            row["guns"], row["map"] = {}, {}
            for index, (side, lead, parts, rows) in enumerate((
                    ("attacker", ctx.marshal, ctx.atk_participants, ctx.attacker_reinforcements),
                    ("defender", ctx.enemy_marshal, ctx.def_participants, ctx.defender_reinforcements))):
                on_field = {str(r.get("name") or "") for r in (setup.get(side) or [])}
                fired = {str(g.get("name") or "") for g in (edge.get(side) or [])}
                row["map"][side] = [
                    {"name": str(m.name), "at": str(getattr(m, "location", "") or ""),
                     "men": int(getattr(m, "strength", 0) or 0),
                     "moved": bool(getattr(m, "moved_this_turn", False)),
                     "where": where_of(m, battle, beside, on_field, answered, kept_next, fired)}
                    for m in sorted(world.marshals.values(), key=lambda m: str(m.name))
                    if getattr(m, "artillery", False) and m.nation == lead.nation
                    and int(getattr(m, "strength", 0) or 0) > 0]
                coordinated = bool(ctx.is_coordinated_battle)
                late = ce.last_hour_names(rows) if coordinated else frozenset()
                hour = {"late": late} if late else {}
                actual = [p for p in (parts or []) if p.name not in kept_next]
                alts = []
                for g in (parts or []):
                    if g is lead or g.name == lead.name or not getattr(g, "artillery", False):
                        continue
                    if str(g.name) not in answered or not coordinated:
                        continue
                    kept = str(g.name) in kept_next
                    with_it = [p for p in parts if p.name not in kept_next or p is g]
                    without = [p for p in actual if p is not g]
                    on_row = next((dict(r) for r in (setup.get(side) or []) if r.get("name") == g.name), None)
                    edge_row = next((dict(r) for r in (edge.get(side) or []) if r.get("name") == g.name), None)
                    men = int(getattr(g, "strength", 0) or 0)
                    if on_row is None and edge_row is not None:
                        # kept next door: the row it would have had on the field
                        # (`_field_guns`' own three writes on the row `_field_for` built)
                        on_row = dict(before.get(side, {}).get(str(g.name)) or {})
                        if on_row:
                            on_row["guns"] = max(1, men // bf.MEN_A_GUN)
                            on_row["next_door"], on_row["edge"] = 1, str(edge_row.get("edge") or "own")
                        else:
                            on_row = None
                    elif edge_row is None and on_row is not None:
                        # brought up: the row it would have had at the edge (`gun_row`)
                        edge_row = bf.gun_row(g.name, g.nation, men, str(on_row.get("edge") or "own"), True,
                                              {"answered": 1, "hour": on_row.get("hour"),
                                               "road": on_row.get("road"), "from": on_row.get("from") or "",
                                               "nature_shown": on_row.get("nature_shown")})
                    alts.append({
                        "name": str(g.name), "kept_next_door": kept,
                        "men": int(getattr(g, "strength", 0) or 0),
                        "weight": float(self._committed_weight(lead, g, late)),
                        "late": bool(g.name in late),
                        "on_row": on_row, "edge_row": edge_row,
                        "strength_with": float(self._committed_reinforcement_strength(
                            lead, with_it, world, **hour)),
                        "strength_without": float(self._committed_reinforcement_strength(
                            lead, without, world, **hour)),
                        "bodies_with": int(self._committed_bodies(lead, with_it, **hour)),
                        "bodies_without": int(self._committed_bodies(lead, without, **hour)),
                    })
                row["guns"][side] = alts
        except Exception as err:               # a reader's fault never stops a campaign
            pending.setdefault(id(setup), {})["harvest_error"] = repr(err)
        return out

    def resolve(self, *a, **k):
        try:
            bound = resolve_sig.bind(self, *a, **k)
            field = bound.arguments.get("field")
            if field is not None and not bh.looking_ahead():
                row = pending.setdefault(id(field), {})
                row["bonus"] = float(self._get_terrain_bonus(bound.arguments.get("terrain", "open"))
                                     + float(bound.arguments.get("fortification_bonus", 0.0) or 0.0))
                row["glorious"] = bool(bound.arguments.get("glorious_charge", False))
        except Exception as err:
            pending.setdefault(id(k.get("field")), {})["harvest_error"] = repr(err)
        return real_resolve(self, *a, **k)

    def bombard(self, marshal, defender, world, game_state, *a, **k):
        out = real_bombard(self, marshal, defender, world, game_state, *a, **k)
        if not bh.looking_ahead():
            try:
                bombards.append({"turn": int(getattr(world, "current_turn", 0) or 0),
                                 "by": str(marshal.name), "nation": str(marshal.nation),
                                 "on": str(getattr(defender, "name", "")),
                                 "ok": bool(isinstance(out, dict) and out.get("success"))})
            except Exception:
                pass
        return out

    def advance_turn(self, *a, **k):
        if not bh.looking_ahead():
            try:
                at_war = self.is_at_war
                by_place: dict = {}
                for m in self.marshals.values():
                    if int(getattr(m, "strength", 0) or 0) > 0:
                        by_place.setdefault(str(getattr(m, "location", "") or ""), []).append(m)
                for g in sorted(self.marshals.values(), key=lambda m: str(m.name)):
                    if not getattr(g, "artillery", False) or int(getattr(g, "strength", 0) or 0) <= 0:
                        continue
                    here = str(getattr(g, "location", "") or "")
                    region = self.get_region(here) if here else None
                    friends = [m for m in by_place.get(here, []) if m is not g and m.nation == g.nation]
                    foes_beside = sum(
                        int(m.strength) for place in (getattr(region, "adjacent_regions", None) or ())
                        for m in by_place.get(place, [])
                        if m.nation != g.nation and at_war(g.nation, m.nation))
                    # its own nation's LINE (the cover rule's notion): the men of it in
                    # the gun corps' province, the hops to the nearest body of it, and
                    # the largest body of it within six hops (December 6: "the guns
                    # march with their army" - with its army = here x 2 >= the largest)
                    line: dict = {}
                    for m in self.marshals.values():
                        if (m is g or m.nation != g.nation or int(getattr(m, "strength", 0) or 0) <= 0
                                or getattr(m, "artillery", False) or getattr(m, "broken", False)
                                or getattr(m, "captured_by", "")):
                            continue
                        place = str(getattr(m, "location", "") or "")
                        line[place] = line.get(place, 0) + int(m.strength)
                    hops = {place: int(self.get_distance(here, place)) for place in line} if here else {}
                    nearest = min(hops.values()) if hops else -1
                    largest = max([men for place, men in line.items() if hops.get(place, 999) <= 6] or [0])
                    trace.append([int(getattr(self, "current_turn", 0) or 0), str(g.name), str(g.nation), here,
                                  int(g.strength), len(friends), int(foes_beside),
                                  1 if getattr(g, "moved_this_turn", False) else 0,
                                  int(line.get(here, 0)), int(nearest), int(largest)])
            except Exception:
                pass
        return real_turn(self, *a, **k)

    bf.fight = fight
    CombatExecutor._field_guns = field_guns
    cb.CombatResolver.resolve_battle = resolve
    CombatExecutor._execute_bombardment = bombard
    WorldState.advance_turn = advance_turn
    code = B1._child(play, seed, turns, out)              # the older child wraps OVER these and plays

    data = json.loads(pathlib.Path(out).read_text(encoding="utf-8"))
    battles = data.get("battles") or []
    data["aligned"] = bool(len(more) == len(battles) and all(
        m.get("played") == b.get("played") for m, b in zip(more, battles)))
    if data["aligned"]:
        for extra, battle in zip(more, battles):
            extra.pop("played", None)
            battle["more"] = extra
    data["trace"], data["bombards"] = trace, bombards
    try:
        import backend.main as M
        world = M.world
        data["end"] = {"turn": int(getattr(world, "current_turn", 0) or 0),
                       "player": str(getattr(world, "player_nation", "") or ""),
                       "guns": [{"name": str(m.name), "nation": str(m.nation),
                                 "men": int(getattr(m, "strength", 0) or 0),
                                 "at": str(getattr(m, "location", "") or "")}
                                for m in sorted(world.marshals.values(), key=lambda m: str(m.name))
                                if getattr(m, "artillery", False)]}
    except Exception as err:
        data["end"] = {"error": repr(err)}
    data["board"] = {key: os.environ.get(key) for key in ("INK_IRON_FIELD", "INK_IRON_GUN_CORPS")}
    pathlib.Path(out).write_text(json.dumps(data), encoding="utf-8")
    return code


def _run_child(play: str, seed: str, turns: int, out: pathlib.Path, runs: pathlib.Path, plain: bool = False):
    env = dict(os.environ, PYTHONHASHSEED="0", INK_IRON_FIELD="1", LLM_MODE="mock")
    argv = [sys.executable, str(pathlib.Path(__file__).resolve()), "--child", "--play", play, "--seed", seed,
            "--turns", str(turns), "--out", str(out), "--runs", str(runs)] + (["--plain"] if plain else [])
    return subprocess.run(argv, env=env, cwd=str(ROOT), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)


def harvest(jobs: int, turns: int, seeds, plays, runs: pathlib.Path) -> int:
    runs.mkdir(parents=True, exist_ok=True)
    work = [(play, seed) for play in plays for seed in seeds]

    def one(item):
        play, seed = item
        out = runs / f"{play}_{seed}.json"
        done = _run_child(play, seed, turns, out, runs)
        if not out.exists():
            (runs / f"{play}_{seed}.stderr.txt").write_text(done.stderr or "", encoding="utf-8")
            return play, seed, done.returncode, -1, False
        data = json.loads(out.read_text(encoding="utf-8"))
        return play, seed, done.returncode, len(data.get("battles") or []), bool(data.get("aligned"))

    bad = 0
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for play, seed, code, count, aligned in pool.map(one, work):
            print(f"  {play:9} {seed:10} exit {code}  battles kept {count}  guns' record aligned {aligned}",
                  flush=True)
            bad += (count < 0) or not aligned
    return 1 if bad else 0


def check(turns: int, seed: str, play: str) -> int:
    """The reads move nothing: this child's battles against the older child's."""
    work = pathlib.Path(tempfile.mkdtemp(prefix="funb5_harvest_check_"))
    outs = {}
    for name, plain in (("older", True), ("guns", False)):
        outs[name] = work / f"{name}.json"
        done = _run_child(play, seed, turns, outs[name], work / name, plain)
        if not outs[name].exists():
            print(f"{name}: no file. stderr tail:\n{(done.stderr or '')[-2000:]}")
            return 2
    older = json.loads(outs["older"].read_text(encoding="utf-8"))["battles"]
    guns = json.loads(outs["guns"].read_text(encoding="utf-8"))
    mine = guns["battles"]
    same = len(older) == len(mine) and all(
        a["played"] == b["played"] and a["bodies"] == b["bodies"] and a["strength"] == b["strength"]
        and a.get("left") == b.get("left") and a.get("outcome") == b.get("outcome")
        for a, b in zip(older, mine))
    with_more = sum(1 for b in mine if b.get("more"))
    errors = [b["more"].get("harvest_error") for b in mine if (b.get("more") or {}).get("harvest_error")]
    with_alts = sum(1 for b in mine if any((b.get("more") or {}).get("guns", {}).get(s) for s in ("attacker", "defender")))
    print(f"{play} {seed} {turns} turns: older child {len(older)} battles, this child {len(mine)}; "
          f"figure for figure the same: {same}; aligned: {guns.get('aligned')}; "
          f"with the guns' record: {with_more}; with a gun corps that answered: {with_alts}; "
          f"reader errors: {len(errors)} {errors[:2]}")
    print(f"trace rows {len(guns.get('trace') or [])}, bombardments {len(guns.get('bombards') or [])}, "
          f"end {json.dumps(guns.get('end'))[:400]}")
    print(f"files: {work}")
    return 0 if (same and guns.get("aligned") and not errors) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--harvest", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--child", action="store_true")
    ap.add_argument("--plain", action="store_true")
    ap.add_argument("--play", default="commanded")
    ap.add_argument("--seed", default="historical")
    ap.add_argument("--turns", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--out", default="")
    ap.add_argument("--runs", default="")
    ap.add_argument("--seeds", default="")
    ap.add_argument("--plays", default="")
    args = ap.parse_args()
    if args.child:
        return _child(args.play, args.seed, args.turns or 40, args.out, args.runs, args.plain)
    if args.check:
        return check(args.turns or 8, args.seed, args.play)
    if args.harvest:
        if not args.runs:
            print("--runs <dir> is needed")
            return 2
        seeds = tuple(s for s in args.seeds.split(",") if s) or SEEDS
        plays = tuple(p for p in args.plays.split(",") if p) or PLAYS
        return harvest(args.jobs, args.turns or 40, seeds, plays, pathlib.Path(args.runs).resolve())
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
