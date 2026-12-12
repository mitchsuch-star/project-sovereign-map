"""PLAYTEST DRIVER — scripted campaigns at the /command surface, digested.

The standing playtest harness (Aug 2026, "make the test easier" session).
Documentation of record: docs/PLAYTESTING.md — future sessions START THERE.

What it is
----------
A player that drives the game through the SAME HTTP surface the Godot
client uses (parser -> executor -> response formatting -> popup
passthroughs), answers blocking popups/dialogues by a stated policy, and
writes a compact per-turn DIGEST so a session reads ONE small file
instead of a hundred raw JSON payloads. The Aug-9 CA9 playtest was 108
hand-driven request/response pairs; this replaces that loop.

Two transports, one driver:
  * in-process (default): FastAPI TestClient. No server to start, no
    stale-backend trap, no port collision, fully seeded. Saves are
    SANDBOXED via INK_IRON_SAVE_DIR before backend import, so /new_game's
    autosave NEVER touches the player's real saves (the TUT-F2 lesson).
  * --http URL: the same driving against a LIVE server (wire testing).
    That server's own autosave WILL be touched — the driver warns.

Honesty rules (same spirit as tools/a2_strangulation_drive.py):
  * every order goes through POST /command — the real parser and the
    real executor, never hand-set state;
  * every popup answered is LOGGED in the digest with the policy that
    answered it — an unattended run hides nothing;
  * unknown blocking shapes are logged loudly and, under --strict, fail
    the run (exit 3) instead of being silently clicked through.

Usage
-----
  # 12 ambient turns (France issues no orders), mock parser, seeded:
  python tools/playtest_driver.py --turns 12 --name ambient12

  # scripted campaign:
  python tools/playtest_driver.py --script tools/playtest_scripts/danube.json

  # continue from a fixture save:
  python tools/playtest_driver.py --from-save tests/fixtures/playtest_saves/fixture_t10_ambient.json --turns 5

  # drive a LIVE server instead (the wire test):
  python tools/playtest_driver.py --http http://127.0.0.1:8005 --turns 3

  # France actively sues for peace (WO slice 5) — the bilateral-peace
  # path, exercised instead of assumed:
  python tools/playtest_driver.py --turns 20 --diplomacy propose

  # Talleyrand goes on the missions the game's own counsel names (IQ-4):
  python tools/playtest_driver.py --turns 40 --missions advisor --diplomacy decline

  # Refuse every client petition on an otherwise accepting arm (IQ-7):
  python tools/playtest_driver.py --turns 40 --diplomacy accept --client-petition refuse

Outputs (under --out, default tools/playtest_runs/<name>/ — gitignored):
  digest.md      the human read — one block per turn
  digest.jsonl   the machine read — one record per event
  meta.json      seed/mode/args/finish state + the RNG record (WO-H slice 1)
                 + what was requested, what was resolved (the world's own
                 seed, board and post-import env), the platform, the engine
                 revision and the action-point counters (IQ-8)
  saves/         the sandboxed SAVE_DIR (autosave + --save-at snapshots)

Determinism (WO-H slice 1, Aug 21 2026 — Mode A ONLY):
  * the module RNG is reseeded at boot and at every turn boundary from
    sha256(f"{seed}:{world_turn}") — sufficient because the backend has
    ZERO random.Random() instances (spec §2 H-1), so all twenty consuming
    modules share the module-level RNG this process owns;
  * PYTHONHASHSEED is pinned: main() re-execs the driver with
    PYTHONHASHSEED=0 when the variable is unset (hash order is
    load-bearing — the BASELINE_SERIES runner pins it for the same
    reason), and meta.json records the value either way;
  * --http (Mode B) drives a SEPARATE server process whose RNG the driver
    cannot reach — Mode B digests carry a "NONDETERMINISTIC" banner in
    meta.json, as does any --llm anthropic run (live parses vary).
  * IQ-8 (Sept 17 2026): the digest is byte-identical ACROSS hash seeds too
    — the one hash-ordered walk (`naval._tracked_links_for`) is sorted, and
    the pin above stays so a new one is still held to one order. A
    --from-save run plays the SAVE's campaign seed; an explicitly requested
    seed that differs drives the dice only, and the header says so.

Archiving (WO-H slice 1): tools/playtest_runs/ is gitignored and
overwritten, so a digest there is a local artifact, not evidence. The
--archive flag copies digest.md + meta.json to
docs/audits/playtest_digests/<name>/ (committed). A memo may only cite an
archived digest.

Script file format (all keys optional):
  {
    "name": "danube-opening",
    "seed": "historical",
    "llm": "mock",
    "turns": {"1": ["Ney, attack Mack", "status"], "3": ["end turn"]},
    "policy": {"objection": "trust", "diplomacy": "decline"}
  }
Turns not listed just end. An explicit "end turn" in a list is allowed
but implicit — the driver always ends the turn after the list runs.
"""

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ═══════════════════════════════════════════════════════════════════════
# Determinism (WO-H slice 1) — the module-RNG seeding scheme, recorded
# verbatim in meta.json so a digest reader can audit the derivation.
# Seeding the DRIVER's `random` module seeds the BACKEND's too: Mode A is
# in-process, and the backend holds zero random.Random() instances
# (WEIRD_OUTCOMES_SPEC §2 H-1 — verified, not assumed).
# ═══════════════════════════════════════════════════════════════════════

RNG_SCHEME = ("module RNG reseeded at boot (world_turn=0) and at each "
              "turn boundary: random.seed(int(hashlib.sha256("
              "f'{seed}:{world_turn}'.encode()).hexdigest(), 16) "
              "& 0xFFFFFFFF)")


def seed_module_rng(campaign_seed, world_turn):
    """Deterministic module-RNG reseed — sha256, never hash() (PYTHONHASHSEED
    is pinned separately, but the derivation must not depend on it)."""
    digest = hashlib.sha256(f"{campaign_seed}:{world_turn}".encode()).hexdigest()
    random.seed(int(digest, 16) & 0xFFFFFFFF)

# ═══════════════════════════════════════════════════════════════════════
# Provenance (IQ-8 "The Harness Tells the Truth", September 17, 2026).
#
# PR-D4 could not be reproduced OR root-caused: the published commanded table
# (20 / 24 / 22 provinces, "160 of 160 action points") had no archive, and even
# an archived meta.json could not have answered the question, because it
# recorded what a run ASKED for as though it were what the run PLAYED, named no
# platform and no engine revision, hashed the driver's raw bytes (one commit
# hashed two ways across a CRLF and an LF checkout), counted no action points,
# and let a repo `.env` put back the board variables the driver had popped.
# Each lever below closes one of those. False reproduces the pre-IQ-8 surface
# byte for byte.
# ═══════════════════════════════════════════════════════════════════════

# `meta.json` gains `requested` / `resolved` / `platform` / `engine_revision`,
# and the digest header prints what was played and on what. False = no new
# keys and the pre-IQ-8 header.
META_NAMES_WHAT_WAS_PLAYED = True
# `--from-save` plays the SAVE's campaign seed, and the module dice follow it
# unless a seed was explicitly requested (flag or script key), in which case
# the header prints a WARNING naming both. Measured before: `--from-save
# fixture_t10 --seed austerlitz` recorded `"seed": "austerlitz"` while the world
# played `historical`, and a flagless load of a `marengo` save rolled
# `historical` dice — a silent hybrid either way. False = the dice follow the
# request-or-`historical` exactly as before.
THE_SAVE_OWNS_ITS_SEED = True
# The driver SETS the game-shaping variables to their no-op values instead of
# popping them. `backend.main` runs `load_dotenv()` at import, and dotenv fills
# every variable that is NOT PRESENT — so a pop was undone by any `.env` naming
# one (demonstrated: popped → `None`, imported → `settlement_losing`). dotenv
# never overrides a variable that is present, and the engine reads `""` as unset
# for the scenario and smoke variables, so the boot is byte-identical. The map
# is set to `europe`, not `""`: `_resolve_sovereign_map` warns on every boot for
# an empty value. False = the three pops.
THE_DRIVER_SETS_THE_BOARD_ENV = True
# `driver_revision` hashes the driver with its line endings normalised to LF,
# so a Windows (CRLF) and a Linux (LF) checkout of one commit stamp one value.
# False = the raw-bytes hash.
THE_REVISION_IGNORES_LINE_ENDINGS = True
# `counters.ap_available` / `ap_spent` / `cmd_refused`. "160 of 160 AP" was the
# script's LINE COUNT, never a measurement — the driver had no AP counter at
# all. False = the four pre-IQ-8 counters only.
THE_HARNESS_COUNTS_ACTION_POINTS = True
# SF-CL-1 "The forecast keeps its word" (October 3, 2026): every POST response
# that carries a prediction — the muster's "expect about X … up to Y" and its
# band, the WILL JOIN / WILL NOT rows, an objection's or a bad-odds
# interrupt's band, a scout's garrison figure — is recorded to the jsonl as a
# `forecast` row beside what the resolver then committed (`massed_strength`,
# the diorama's contingents, the casualty summary, a garrison assault's
# figures). `tools/forecast_census.py` reads the rows. False = the pre-SF-CL-1
# digest byte for byte (no `forecast` rows).
THE_DIGEST_KEEPS_THE_FORECAST = True
# SF-V7 (Score Finish Step 6, October 4, 2026): the bill an end turn APPLIED —
# the `turn_end` event's `state_charges` and `laws`, with the end turn's own
# Butcher's Bill (`materiel`) — recorded once per ended turn as an
# `applied_bill` row. The `economy` row the driver writes after an end turn
# comes from `/ledger`, a FORWARD projection: it is the NEXT turn's quote, so a
# reader that held a quote against it compared two forecasts a turn apart
# (economy C3, "one tick low"). False = no applied_bill rows.
THE_DIGEST_RECORDS_THE_APPLIED_BILL = True
# SF7-X36 (the Step 7 exit, October 5, 2026): the morning's DISPATCH line
# and record carry the headline's own text — or NO_HEADLINE when the
# morning had none. Before, the call site passed the first "text" a
# breadth-first dig reached, which on a headless morning is a turn event,
# so the digest printed "DISPATCH: Supply cost you 3,331 men, at Swabia."
# as a headline and narration F1 read 0 headless turns where the records
# held 58 of 120. False = the pre-fix line byte for byte.
THE_DIGEST_RECORDS_THE_HEADLINE_ITSELF = True
# SF7-X39 (Score Finish Step 7b): the dispatch record carries the whole page
# — the headline's full text, its sub-beats, and the coalition section's
# league rows and line — so living balance C5 can read whether a sponsorship
# or a newly free great power reached the page at all (it read the headline
# line only). False = the record as it was.
THE_DIGEST_READS_THE_WHOLE_PAGE = True
# SF-R (Step 8): a live run records the parser it reached — each command's
# `parser_notice`, and meta.json's `parser` (the key status and the count of
# lines the model read). False = the record as before.
THE_DIGEST_RECORDS_THE_LIVE_PARSER = True
NO_HEADLINE = "(no headline)"

# The variables that shape the board, recorded AFTER `import backend.main` (so
# the record is what the engine read, `.env` included).
# (Row FUN, FUN-B1: `INK_IRON_FIELD` — "0" holds the battlefield down and every
# battle is the one throw; unset or anything else, a played 1805 campaign's
# field battles are fought on the field. A run made before November 28, 2026
# has no such key and was the one throw.)
# (Row FUN, FUN-B5: `INK_IRON_GUN_CORPS` — "0" begins a campaign of 1805 as it
# began before December 5, 2026, every gun corps on its court's bench; unset
# or anything else, each great power's gun corps stands on the map at the
# start. A run made before that day has no such key and began without them.)
# (Row FUN, FUN-B6: `INK_IRON_RETREAT_COVER` — "0" lets any man of a beaten
# corps' nation beside him cover his retreat, as before December 7, 2026;
# unset or anything else, only a corps of the line does (no gun corps, no
# remnant). A run made before that day has no such key and let any man cover.)
BOARD_ENV_KEYS = ("SOVEREIGN_SCENARIO", "SOVEREIGN_SMOKE_START", "SOVEREIGN_MAP",
                  "SOVEREIGN_SEED", "LLM_MODE", "DEBUG_MODE", "INK_IRON_FIELD",
                  "INK_IRON_GUN_CORPS", "INK_IRON_RETREAT_COVER")
# What THE_DRIVER_SETS_THE_BOARD_ENV sets. Each is the engine's own no-op:
# `_resolve_scenario_path` / `_build_new_world` `.strip()` the scenario and the
# smoke preset and read "" as unset; `europe` is `_resolve_sovereign_map`'s
# default.
BOARD_ENV_NO_OPS = (("SOVEREIGN_SCENARIO", ""), ("SOVEREIGN_SMOKE_START", ""),
                    ("SOVEREIGN_MAP", "europe"))
# The engine a run is attributed to: every backend module, plus the map
# registry and the scenarios the driver can boot (`backend.main`'s default and
# its `/new_game` allowlist). Paths are hashed with their contents, so a moved
# or added file changes the hash as surely as an edited one.
ENGINE_CONTENT_DIRS = ("backend",)
ENGINE_CONTENT_FILES = (
    "godot-client/project-sovereign/assets/maps/europe.json",
    "godot-client/project-sovereign/assets/maps/europe_1805.json",
    "godot-client/project-sovereign/assets/maps/tutorial_1805.json",
    "godot-client/project-sovereign/assets/maps/tutorial_table_1805.json",
)
ENGINE_CONTENT_SCOPE = ("backend/**/*.py + the map registry + the 1805 and "
                        "the School scenarios JSON, line endings normalised to LF")
# `git status` is scoped to what the engine and the harness are made of, so an
# edited memo does not mark a run dirty.
ENGINE_DIRTY_PATHS = ("backend", "tools/playtest_driver.py",
                      "godot-client/project-sovereign/assets/maps")
# `WorldState.from_dict`: `str(data.get("campaign_seed") or HISTORICAL_SEED)`.
SAVE_DEFAULT_SEED = "historical"


def lf_bytes(path) -> bytes:
    """A file's bytes with CRLF normalised to LF — what a hash of a checked-in
    text file must read, because `core.autocrlf` decides the working-tree
    endings, not the commit."""
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def engine_revision() -> dict:
    """The engine a run was played on: the git commit and a dirty flag when git
    can answer, else `"unknown"` / `None`; and always a content hash that needs
    no git at all (an exported snapshot, a zip, a container without `.git`).

    Read-only git: `rev-parse` and a `--no-optional-locks` status, so a run
    beside another process never takes the index lock."""
    import subprocess
    commit, dirty = "unknown", None
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT),
                              capture_output=True, text=True, timeout=60)
        if head.returncode == 0 and head.stdout.strip():
            commit = head.stdout.strip()
            status = subprocess.run(
                ["git", "--no-optional-locks", "status", "--porcelain", "--",
                 *ENGINE_DIRTY_PATHS],
                cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60)
            if status.returncode == 0:
                dirty = bool(status.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        commit, dirty = "unknown", None
    files = []
    for rel_dir in ENGINE_CONTENT_DIRS:
        root = REPO_ROOT / rel_dir
        if root.is_dir():
            files.extend(p for p in root.rglob("*.py")
                         if "__pycache__" not in p.parts)
    files.extend(REPO_ROOT / rel for rel in ENGINE_CONTENT_FILES
                 if (REPO_ROOT / rel).is_file())
    content = hashlib.sha256()
    counted = 0
    for path in sorted(files, key=lambda p: p.relative_to(REPO_ROOT).as_posix()):
        content.update(path.relative_to(REPO_ROOT).as_posix().encode("utf-8"))
        content.update(b"\0")
        content.update(lf_bytes(path))
        content.update(b"\0")
        counted += 1
    return {"git_commit": commit, "dirty": dirty,
            "dirty_scope": list(ENGINE_DIRTY_PATHS),
            "content_hash": content.hexdigest(), "content_files": counted,
            "content_scope": ENGINE_CONTENT_SCOPE}


def platform_block() -> dict:
    """The interpreter a run was played on."""
    import platform
    return {"python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "os": platform.platform(),
            "machine": platform.machine(),
            "pythonhashseed": os.environ.get("PYTHONHASHSEED", "(unset)")}


def board_env_snapshot() -> dict:
    """The game-shaping environment as the engine will read it. Called AFTER
    `import backend.main`, so a value `.env` restored is recorded."""
    return {key: os.environ.get(key) for key in BOARD_ENV_KEYS}


def save_campaign_seed(save_path):
    """The campaign seed a save will play, read off the file BEFORE the load
    (the boot reseed happens before `/load`), with `WorldState.from_dict`'s own
    default. None when the file cannot be read — the resolved read after the
    load then names what was played, and the header warns on any mismatch."""
    try:
        data = json.loads(Path(save_path).read_text(encoding="utf-8"))
        world = data.get("world_state") if isinstance(data, dict) else None
        if not isinstance(world, dict):
            world = data if isinstance(data, dict) else {}
        return str(world.get("campaign_seed") or SAVE_DEFAULT_SEED)
    except Exception:
        return None


def resolve_seed_plan(args, script: dict) -> dict:
    """The run's three seeds, decided once, before the backend is imported.

    `requested` — what was asked (flag over script key over the default; on a
    `--from-save` run under THE_SAVE_OWNS_ITS_SEED the default is `""`, meaning
    "the save decides"). `dice` — the label every `seed_module_rng` call uses.
    `env` — the `SOVEREIGN_SEED` the in-process backend boots with."""
    explicit = args.seed or script.get("seed") or ""
    if THE_SAVE_OWNS_ITS_SEED and getattr(args, "from_save", ""):
        save_seed = save_campaign_seed(args.from_save)
        dice = explicit or save_seed or SAVE_DEFAULT_SEED
        return {"requested": explicit, "dice": dice,
                "env": save_seed or dice, "save": save_seed}
    dice = explicit or "historical"
    return {"requested": dice, "dice": dice, "env": dice, "save": None}


def resolved_block(transport, boot, dice_label) -> dict:
    """What the run PLAYED, read after `/new_game` or `/load` returned.

    In process, off the world itself. Under `--http` (or a stub transport), off
    the boot response and `GET /ledger`, which carry everything but the map
    flag — recorded as None rather than guessed."""
    out = {"source": None, "campaign_seed": None, "scenario_name": None,
           "sovereign_map": None, "regions": None, "player_nation": None,
           "boot_turn": None, "dice_label": dice_label, "env": None}
    world = getattr(getattr(transport, "backend_main", None), "world", None)
    if world is not None:
        out.update({
            "source": "world",
            "campaign_seed": str(getattr(world, "campaign_seed", "")),
            "scenario_name": str(getattr(world, "scenario_name", "")),
            "sovereign_map": str(getattr(world, "sovereign_map", "")),
            "regions": len(getattr(world, "regions", {}) or {}),
            "player_nation": getattr(world, "player_nation", None),
            "boot_turn": int(getattr(world, "current_turn", 0)),
        })
    else:
        out["source"] = "response"
        try:
            state = (boot or {}).get("game_state") or {}
            summary = (boot or {}).get("action_summary") or {}
            out["scenario_name"] = state.get("scenario_name")
            out["player_nation"] = state.get("player_nation")
            out["regions"] = state.get("total_regions")
            out["boot_turn"] = summary.get("turn", state.get("turn"))
            body = (transport.get("/ledger") or {}).get("ledger") or {}
            out["campaign_seed"] = body.get("campaign_seed")
        except Exception:
            pass
    board_env = getattr(transport, "board_env", None)
    if board_env is not None:
        out["env"] = dict(board_env)
    else:
        out["env_note"] = ("not recorded: the backend is not this process "
                           "(--http), so its environment is its own")
    return out


def seed_warning(meta) -> str:
    """The one-line WARNING a two-seed run carries in its header, or ""."""
    resolved = meta.get("resolved") or {}
    world_seed = resolved.get("campaign_seed")
    if not world_seed:
        return ""
    if meta.get("transport") != "in-process":
        asked = (meta.get("requested") or {}).get("seed")
        if asked and asked != world_seed:
            return (f"⚠ WARNING — two seeds: the server plays campaign seed "
                    f"`{world_seed}`; the requested seed `{asked}` reaches no "
                    f"die (Mode B cannot seed the server's RNG).")
        return ""
    dice = resolved.get("dice_label")
    if not dice or dice == world_seed:
        return ""
    whose = "the save's" if meta.get("from_save") else "the world's"
    return (f"⚠ WARNING — two seeds: the world plays campaign seed "
            f"`{world_seed}` ({whose}); the module dice follow `{dice}`. World "
            f"jitter and tiebreaks follow the first and every die the driver "
            f"reseeds follows the second — a hybrid, a replay of neither.")


def provenance_lines(meta) -> list:
    """The header lines that say what was played and on what."""
    lines = []
    resolved = meta.get("resolved") or {}
    if resolved:
        board = resolved.get("scenario_name") or "(an unnamed world)"
        lines.append(
            f"played: board `{board}` · map `{resolved.get('sovereign_map')}` "
            f"({resolved.get('regions')} provinces) · "
            f"{resolved.get('player_nation')} from turn "
            f"{resolved.get('boot_turn')} · campaign seed "
            f"`{resolved.get('campaign_seed')}` · dice "
            f"`{resolved.get('dice_label')}`")
    plat = meta.get("platform") or {}
    rev = meta.get("engine_revision") or {}
    if plat or rev:
        commit = rev.get("git_commit") or "unknown"
        short = commit if commit == "unknown" else commit[:12]
        dirty = rev.get("dirty")
        flag = (" (dirty)" if dirty is True else "" if dirty is False
                else " (dirty: unknown)")
        lines.append(
            f"platform: {plat.get('implementation')} {plat.get('python')} · "
            f"{plat.get('os')} ({plat.get('machine')}) · PYTHONHASHSEED "
            f"`{plat.get('pythonhashseed')}` · engine `{short}`{flag} · "
            f"content `{str(rev.get('content_hash') or '')[:12]}` · driver "
            f"`{meta.get('driver_revision')}`")
    warning = seed_warning(meta)
    if warning:
        lines.append(warning)
    return lines



_BAND_RX = re.compile(r"balance of force looks (\w+)")
_BAND_WORD_RX = re.compile(r"\b(unfavou?rable|favou?rable|even)\b", re.I)


def _band_word(text: str) -> str:
    """The odds band a sentence names: the muster's own phrase first, else
    the bare word. 'unfavorable' is checked before 'favorable' by the regex's
    alternation order; British spellings fold."""
    if not isinstance(text, str) or not text:
        return ""
    m = _BAND_RX.search(text) or _BAND_WORD_RX.search(text)
    if not m:
        return ""
    word = m.group(1).lower().replace("favourable", "favorable")
    for band in ("unfavorable", "favorable", "even"):
        if word.startswith(band):
            return band
    return ""


class ForecastLedger:
    """SF-CL-1: prediction beside commitment, as a `Transport` observer.

    Every POST response the run receives passes through `observe`; the rows
    it writes (`kind: forecast`) are the census's input
    (`tools/forecast_census.py`). Families:
      muster      a `muster_preview` (the muster the attack printed, or the
                  what-if's) — predicted {lead, expected, ceiling, band,
                  will_join, will_not}; committed {total, lead, committed,
                  arrived, absent, own_losses, enemy_losses} when the same
                  response carried the battle, else None (refused, objected,
                  interrupted, or a question)
      objection   a `pending_objection` on an attack, with the band its
                  message names (if any)
      interrupt   a `pending_interrupt` (contact_bad_odds and kin), with
                  the band its message names
      scout       a `scout` event's garrison figure for its province
      garrison_assault  a `garrison_assault` event: the garrison met
                  (`garrison_before` = remaining + losses), losses, remaining
    `seq` orders rows inside a turn so an objection can be paired with the
    muster that followed it."""

    def __init__(self, digest):
        self.d = digest
        self.seq = 0

    def _emit(self, **fields):
        self.seq += 1
        self.d.record("forecast", seq=self.seq, **fields)

    @staticmethod
    def _turn(response):
        summary = response.get("action_summary")
        if isinstance(summary, dict) and isinstance(summary.get("turn"), int):
            return summary["turn"]
        return None

    def observe(self, path, payload, response):
        if not isinstance(response, dict):
            return
        turn = self._turn(response)
        text = ""
        if isinstance(payload, dict):
            text = str(payload.get("command") or payload.get("choice") or "")
        pv = response.get("muster_preview")
        if isinstance(pv, dict) and isinstance(pv.get("attacker"), dict):
            self._muster(path, text, turn, pv, response)
        obj = response.get("pending_objection")
        if obj and not isinstance(obj, dict):
            # The wire carries a bare flag with the detail on the sibling
            # key (the answerer reads it the same way).
            obj = _as_dict(response.get("objection"))
        if isinstance(obj, dict) and obj:
            order = obj.get("original_order") if isinstance(obj.get("original_order"), dict) else {}
            self._emit(family="objection", path=path, turn=turn, text=text,
                       marshal=obj.get("marshal"), action=order.get("action"),
                       target=order.get("target"), band=_band_word(obj.get("message")),
                       message=first_line(obj.get("message"), 240))
        itr = response.get("pending_interrupt")
        if itr and not isinstance(itr, dict):
            itr = _as_dict(response.get("strategic_interrupt"))
        if isinstance(itr, dict) and itr:
            self._emit(family="interrupt", path=path, turn=turn, text=text,
                       marshal=itr.get("marshal"), kind=itr.get("interrupt_type") or itr.get("type"),
                       target=itr.get("enemy") or itr.get("target"),
                       band=_band_word(itr.get("message")),
                       message=first_line(itr.get("message"), 240))
        for ev in response.get("events") or []:
            if not isinstance(ev, dict):
                continue
            if ev.get("type") == "scout" and isinstance(ev.get("intel"), dict):
                intel = ev["intel"]
                self._emit(family="scout", path=path, turn=turn, text=text,
                           marshal=ev.get("marshal"), region=ev.get("target"),
                           garrison=(int(intel["garrison"]) if intel.get("garrison") is not None else None),
                           works_bonus=intel.get("works_bonus"))
            elif ev.get("type") == "garrison_assault":
                losses = int(ev.get("garrison_losses", 0) or 0)
                remaining = int(ev.get("garrison_remaining", 0) or 0)
                self._emit(family="garrison_assault", path=path, turn=turn, text=text,
                           marshal=ev.get("marshal"), region=ev.get("region"),
                           garrison_before=losses + remaining, garrison_losses=losses,
                           garrison_remaining=remaining,
                           attacker_losses=int(ev.get("attacker_losses", 0) or 0))

    def _muster(self, path, text, turn, pv, response):
        atk, tgt = pv["attacker"], pv.get("target") or {}
        rows = pv.get("rows") or []
        predicted = {
            "lead_name": atk.get("name"),
            "lead": int(atk.get("strength", 0) or 0),
            "expected": int(atk.get("committed_strength", atk.get("strength", 0)) or 0),
            "ceiling": int(atk.get("ceiling_strength", 0) or 0) or None,
            "band": pv.get("odds_band"),
            "target": tgt.get("name"),
            "location": tgt.get("location"),
            "will_join": [r.get("marshal") for r in rows if r.get("will_join")],
            "will_not": [r.get("marshal") for r in rows if not r.get("will_join")],
            # VP-R1 (a): each WILL JOIN row's quoted arrival odds (percent;
            # None where the row quotes none — a co-located corps rolls no die).
            "arrival_odds": {r.get("marshal"): r.get("arrival_odds") for r in rows
                             if r.get("will_join")},
        }
        committed = None
        report = response.get("battle_report")
        if isinstance(report, dict):
            ms = response.get("massed_strength") if isinstance(response.get("massed_strength"), dict) else None
            bd = response.get("battle_diorama") if isinstance(response.get("battle_diorama"), dict) else None
            arrived, absent = [], []
            if ms and isinstance(ms.get("arrived"), list):
                arrived = [str(n) for n in ms["arrived"]]
            if ms and isinstance(ms.get("contributors"), list):
                for n in ms["contributors"]:
                    if str(n) not in arrived:
                        arrived.append(str(n))
            if ms and isinstance(ms.get("absent"), list):
                absent = [[str(a[0]), str(a[1])] for a in ms["absent"] if isinstance(a, list) and len(a) == 2]
            if bd:
                side = bd.get(bd.get("player_side") or "attacker") or {}
                for c in side.get("contingents") or []:
                    if c.get("lead"):
                        continue
                    if c.get("status") in ("engaged", "reinforced", "destroyed", "routed"):
                        if c.get("name") not in arrived:
                            arrived.append(c.get("name"))
                    elif all(c.get("name") != a[0] for a in absent):
                        absent.append([c.get("name"), c.get("status")])
            cs = report.get("casualty_summary") if isinstance(report.get("casualty_summary"), dict) else {}
            own = cs.get("attacker_casualties")
            enemy = cs.get("defender_casualties")
            committed = {
                "total": (int(ms["total"]) if ms else None),
                "lead": (int(ms["lead"]) if ms else None),
                "committed": (int(ms["committed"]) if ms else None),
                "arrived": arrived, "absent": absent,
                "own_losses": (int(own) if isinstance(own, (int, float)) else None),
                "enemy_losses": (int(enemy) if isinstance(enemy, (int, float)) else None),
                "victor": (bd.get("victor") if bd else None),
            }
        self._emit(family="muster", path=path, turn=turn, text=text,
                   predicted=predicted, committed=committed)


class ActionPointMeter:
    """What a run's turns actually had and actually spent, in action points.

    Fed by every POST response (`action_summary` carries the world turn and
    `actions_remaining` on every one, `build_base_response`) and by the two
    `GET /ledger` reads the loop already makes — the turn-start read and the
    read before `end turn`. A turn is counted when it ENDS, as
    `start − unused`: `start` is its AP the first time it is seen, `unused` the
    last reading before it ended. `/command` auto-ends a turn only when both AP
    pools are empty (`WorldState.use_action`'s `should_end_turn`), so a turn the
    engine advanced for us (`action_info.turn_advanced`) ended with 0 unused,
    whatever the stale reading before the last order said.

    A turn still open when the run finishes counts only if the loop PLAYED it
    (a blocked run's last turn). The turn every completed run ends ON — opened
    by the last `end turn` response and never played — does not.

    Honest limit: a mid-turn refund or grant is netted into `spent`, and admin
    actions (a separate pool) are not counted at all."""

    def __init__(self):
        self.available = 0
        self.spent = 0
        self.turn = None
        self.start = 0
        self.last = 0
        self.played = False

    @staticmethod
    def _int(value):
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    def reading(self, turn, ap, auto_advanced=False):
        turn, ap = self._int(turn), self._int(ap)
        if turn is None or ap is None:
            return
        if self.turn is None:
            self.turn, self.start, self.last, self.played = turn, ap, ap, False
        elif turn != self.turn:
            unused = 0 if auto_advanced else self.last
            self.available += self.start
            self.spent += self.start - unused
            self.turn, self.start, self.last, self.played = turn, ap, ap, False
        else:
            self.last = ap

    def turn_start(self, turn, ap):
        """The loop's turn-start `/ledger` read: this turn is PLAYED."""
        self.reading(turn, ap)
        if self._int(turn) is not None and self._int(turn) == self.turn:
            self.played = True

    def before_end_turn(self, ap):
        """The `/ledger` read taken just before `end turn` is posted."""
        if self.turn is not None:
            self.reading(self.turn, ap)

    def observe(self, path, payload, response):
        """A `Transport` observer: every POST response the run receives."""
        if not isinstance(response, dict):
            return
        summary = response.get("action_summary")
        if not isinstance(summary, dict):
            return
        info = response.get("action_info")
        advanced = bool(info.get("turn_advanced")) if isinstance(info, dict) else False
        self.reading(summary.get("turn"), summary.get("actions_remaining"),
                     auto_advanced=advanced)

    def snapshot(self) -> dict:
        available, spent = self.available, self.spent
        if self.turn is not None and self.played:
            available += self.start
            spent += self.start - self.last
        return {"ap_available": available, "ap_spent": spent}

# ═══════════════════════════════════════════════════════════════════════
# Answer policy — every default is a DECISION a digest reader can audit.
# ═══════════════════════════════════════════════════════════════════════

POLICY_DEFAULTS = {
    # Marshal objection: trust builds goodwill and never dead-ends a run.
    "objection": "trust",           # trust | insist | compromise | word (AU-3a: where open, else trust)
    # Incoming proposals / settlement offers / envoy letters: decline —
    # an unattended run must not sign treaties nobody scripted. Override
    # per-run when the playtest IS about diplomacy.
    #
    # `propose` (WO slice 5) is the ACTIVE arm: France sues. It answers
    # incoming exactly as `accept` does — a run that asks for peace must
    # sign the peace it is handed, or it measures nothing — and in
    # addition sends ONE bilateral peace command per turn, round-robin
    # over the courts France is at war with. It exists because the WO
    # campaigns never once pressed the bilateral-peace path: every arm
    # declined, so a war that both sides would have ended stayed open for
    # thirty turns and nobody could tell whether that was the engine or
    # the harness.
    "diplomacy": "decline",         # decline | accept | first | propose
    # Post-capture: secure (plunder is the special case worth scripting).
    "capture": "secure",            # secure | plunder
    # W6-8 estate stage of the same popup:
    "estate": "respect",            # respect | confiscate
    # Ney's recklessness trigger:
    "glorious_charge": "restrain",  # restrain | charge
    # Talleyrand pre-proposal objection:
    "diplomatic_objection": "proceed",   # proceed | modify | cancel
    # A marshal's redemption audience (trust <= 20; rare). Answered through
    # POST /respond_to_redemption since Sept 1, 2026 — before that this key
    # was read by nothing (WO-41's landing found it).
    # FA-79 (slice 17, Sept 11 2026): the default was `dismiss` — the
    # PERMANENT `destroy_marshal` arm (a `fallen_marshals` tombstone) — and
    # the archive's one redemption line is exactly that: "Bernadotte, 9 →
    # dismiss", never mentioned again. An unattended camera must not delete
    # a marshal by default. `administrative_role` permanently adds
    # `bonus_actions += 1` and zeroes the corps. Both remain dials.
    # Row IC, Session 2b (November 20, 2026): the default is `trial` — the
    # TASK TO PROVE HIMSELF, which stands where "Grant Autonomy" stood (the
    # old default, `grant_autonomy`: removed from the game). Like it, the task
    # ends by itself (three turns, six at most on a roll), changes no roster
    # and grants no permanent action. R-INERT's one written exception: a run
    # that meets an audience answers it with the task now, so it may move
    # (`tools/_ic2b_measure.py` reads it per seed). The retired word is still
    # taken on the command line and read as `trial`; recorded digests keep it.
    "redemption": "trial", # trial | administrative_role | dismiss
    # Marshal petitions (jealousy/rivalry/Fontainebleau/war-weary):
    # first ENABLED option — usually the free acknowledge arm.
    # FA-79: `rotate` cycles the ENABLED arms per petition kind so the paid
    # and adversarial arcs get exercised — OPT-IN ONLY (it makes every
    # archived digest non-regenerable and ties the reward economy to
    # petition order), never bundled into the default.
    "petition": "first_enabled",    # first_enabled | rotate | buy (AU-3a: the arm priced in authority)
    # PC15-10 B1 (Sept 26, 2026) "The Antechamber": an AUDIENCE-tier
    # petition is no modal — the response names it under
    # `marshal_audience` and the card is fetched on demand. `open` (the
    # default) hears it the moment it is named, with the `petition` dial
    # choosing the arm — the engaged player the channel measures;
    # `ignore` leaves it waiting (a player who never opens the Generals
    # screen). The digest logs it as POPUP marshal_audience, so a count of
    # modals and a count of audiences are two different lines.
    "audience": "open",             # open | ignore
    # FA-S17-D6 (Phase 4, Sept 12 2026): the player's OWN declare-war
    # confirmation after Talleyrand's objection — `force_declare_war_
    # confirmation`. It was in no table, so it fell to the generic diplomacy
    # block, where "Proceed — break the treaty" carries none of the accept
    # needles; `picked` stayed None and the fallback took `options[0]`, which
    # IS Proceed. Measured: 9 of 10 Phase-3 runs tore up a treaty France had
    # just signed, so no balance arm could show a France at peace. `cancel`
    # is the honest default for an unattended camera — an irreversible
    # diplomatic act the script never asked for is not the harness's to take
    # — and `proceed` reproduces every pre-Phase-4 archived digest.
    "declare_war": "cancel",        # cancel | proceed
    # Strategic interrupts (cannon fire / blocked path / ally moving):
    # first offered option.
    "interrupt": "first",
    # FA-72: the two standalone decisions the interrupt arm answers get
    # their own dials. Defaults stay `first` (= today's answers:
    # `fight_to_the_last`, `attack_anyway`) so every archived digest and the
    # FA-D27 balance measurement stay comparable — a RECORDED deviation from
    # the row's "least state-changing arm" prescription. `last_stand`:
    # first | fight | breakout. `contact`: first | attack | around | hold |
    # cancel.
    "last_stand": "first",
    "contact": "first",
    # FA-72 / FA-N35: the commitment paradox had NO policy — under `decline`
    # the needle "no" substring-matched ho-NO-r_defender and DECLARED WAR;
    # under every other mode `options[0]` was honor_defender too. Neither arm
    # is state-neutral (honor = war; break = ALLIANCE→PEACE + a betrayal
    # record), so the default is CHOSEN and named: `honor` — France keeps her
    # word, which is what every archived arm effectively did (the archive
    # stays comparable) and which does not write a permanent betrayal.
    "paradox": "honor",             # honor | break
    # FA-N35: the vassal-rebellion and sabotage decisions, answered the way
    # the client answers them (by action id + dialogue_id). `accept` = let
    # events unfold (the camera's choice: spends nothing); `confront` =
    # authority +5.
    "rebellion": "accept",          # accept | invest | garrison
    "sabotage": "confront",         # confront | overlook
    # FA-90 (ii): the Emperor Pays — type the reward rail's own
    # `action_command` ("grant Ney a rente") once per notification. OFF by
    # default: it spends admin AP the scripts budgeted for.
    "reward": "ignore",             # ignore | pay
    # PT-F1 war purpose gate: the script ORDERED the attack, so backing
    # out would contradict it — an unattended run declares Conquest.
    "war_purpose": "1",
    # NA-5 ultimatums: France does not bend unscripted.
    "ultimatum": "defy",
    # CR-2 / naval-confirm clarifications ("state": "awaiting_clarification"):
    # first offered option, answered as the typed index "1" — the server's
    # own interpret_clarification_answer resolves it to the first actionable
    # option's full command string (WO-H slice 1 item 4; before this arm the
    # driver was blind to EVERY clarification question, which was the whole
    # of WO-D3's measured failure).
    "clarification": "first",   # first | cancel
    # IGR-F letter-book rows (routine small-court asks): answered through
    # POST /mailbox/respond once per turn, EXPLICIT and counted in the
    # digest (WO-H slice 1 item 5). `diplomacy: accept` accepts them.
    # ⚠ An explicit decline is NOT the old silent lapse (review round):
    # it writes the serialized diplomatic_refusals record and a 3-turn
    # court cooldown where a lapse wrote no record and a 2-turn cooldown
    # (type cooldown 6 either way; the refusal entries are behaviorally
    # inert for the player direction — war_council's ladder is guarded
    # AI-vs-AI). A per-decline cadence shift vs pre-Aug-21 digests is the
    # HARNESS's doing, not the game's.
    # (No separate policy key: the letter-book is diplomacy.)
}

# Diplomacy modes that SIGN what is put in front of them. `propose` is
# here because an arm that sues for peace and then declines the peace it
# is offered measures nothing.
ACCEPTING_DIPLOMACY_MODES = ("accept", "first", "propose")

# Hard-stop dialogue types whose answer is a KEYWORD/index the driver
# knows even when the payload enumerates no options list. Anything not
# here and without options is left standing (and fails under --strict).
DIALOGUE_TYPE_ANSWERS = {
    "war_purpose_selection": "war_purpose",     # policy key
    "incoming_ultimatum": "ultimatum",          # policy key
    "incoming_proposal": "diplomacy",           # decline|accept|first
    "incoming_settlement_offer": "diplomacy",
    # The player's OWN action confirmation (e.g. the declare-war confirm
    # after Talleyrand's objection was answered "proceed") — confirming
    # is the only coherent continuation of the script's order.
    "proposal_confirm": "confirm",
    # The settlement sibling of proposal_confirm ("the terms on the
    # table"): ships WITHOUT an options list, so it must be in this table
    # to reach the keyword-less fallback ("1" under accept, "decline"
    # under decline). Found blocked in the Aug-15 comprehensive playtest
    # (diplomacy arm, fixture_t20 + --diplomacy accept).
    "settlement_confirm": "diplomacy",
    # PC15-3/PC15-H: the pair-substitute chooser — previously unanswerable
    # by policy (the Aug-15 wedge). An unattended run stays with the joint
    # settlement; typed "keep" resolves keep_joint_settlement.
    "settlement_pair_substitute_confirm": "keep",
    # FA-72 / FA-N35 (slice 17): the three blocking decisions, each on its
    # own policy key, answered BEFORE the generic diplomacy block.
    "commitment_paradox": "paradox",
    "vassal_rebellion_imminent": "rebellion",
    "sabotage_confrontation": "sabotage",
    # FA-S17-D6 (Phase 4): own dial, above the generic diplomacy read.
    "force_declare_war_confirmation": "declare_war",
    # IQ-4 S4: Talleyrand's mission confirm ("Begin mission" / "Not now",
    # and the cancel form "Confirm cancel" / "Continue mission"). Its own
    # key, `missions` — which DEFAULTS TO MIRRORING `--diplomacy`: with the
    # dial off the answer falls through to the generic diplomacy read below,
    # exactly the answer it got before it had a row here (`decline` takes
    # "Not now", `accept` takes "Begin mission"), so every existing arm is
    # byte-identical. `--missions advisor` answers the advisor's own intent.
    "mission": "missions",
}

# FA-N35: the popup keys of those three decisions. Since slice 0 each
# payload carries the `dialogue_id` of the dialogue it renders, so the
# driver answers exactly like the client: the action id + the id, through
# POST /respond_to_diplomatic_dialogue. Measured (Sept 11, 2026): the
# paradox rides as BOTH `diplomatic_dialogue` and its popup key with one id
# (answered once per chain); the rebellion queues behind the morning's
# letters and reaches the wire only once the mail is answered; the sabotage
# confrontation is deferred off the enemy-phase response. A payload without
# an id is left standing AND SAID.
DECISION_POPUP_KEYS = {
    "vassal_rebellion_imminent": ("rebellion", {
        "accept": "accept_vassal_rebellion", "invest": "invest_vassal_rebellion",
        "garrison": "garrison_vassal_rebellion"}),
    "commitment_paradox_popup": ("paradox", {
        "honor": "honor_defender", "break": "break_defender_alliance"}),
    "diplomatic_sabotage": ("sabotage", {
        "confront": "confront_sabotage", "overlook": "overlook_sabotage"}),
}

# Popup keys that are DISPLAY-ONLY: delivered popped (the queue clears on
# inclusion), nothing to answer — digest and move on.
# FA-N35 (slice 17): `diplomatic_sabotage`, `vassal_rebellion_imminent` and
# `commitment_paradox_popup` LEFT this tuple — they are DECISIONS (see
# DECISION_POPUP_KEYS). Ten of eleven archived rebellion popups read
# "→ display-only" and the paradox never appeared in any digest at all.
DISPLAY_ONLY_KEYS = (
    "nation_proclamation",
    "proposal_result",
    "battle_diorama",
)

# A popup answered can surface the next; cap the chain so a genuine loop
# cannot hang a run.
# Row NP (Aug 15, 2026): raised 8 -> 16. The Emperor's Presence makes a
# big stack win hard enough to take several provinces in ONE turn, and
# each capture is its own decision (plus a W6-8 estate stage behind it) —
# at 8 the chain ran out mid-sequence, `end turn` was refused forever
# ("you must decide the fate of Marshal X's estate first"), and the run
# reported `blocked` on what is a HARNESS limit, not an engine defect.
MAX_ANSWERS_PER_POST = 16
# FA-74: how many times one dialogue id may be ANSWERED in a chain when the
# backend keeps refusing it as STALE (a DIFFERENT dialogue was on top).
# Two attempts = one retry: the refusal reply carries the dialogue actually
# current, so the chain answers that and the original comes back under its
# own identity. A surface that goes stale twice is wedged, and the digest
# says so rather than spinning.
MAX_STALE_ATTEMPTS = 2


# FA-87/FA-86: a line of pure punctuation carries nothing. The bombardment
# message opens with `'=' * 40` on its own line (combat_executor), so every
# artillery attack in every archived digest rendered as
# `========================================` — six times in audit-ambient40
# alone, and once under a 🏴 capture flag.
_HAS_WORD_RE = re.compile(r"[0-9A-Za-z]")
# A leading bracketed annotation — `[Shield] …`, `[Combat] …`, `[!] …`,
# `[Square broken — …]` — is a tactical FOOTNOTE the engine prepends to the
# real prose. It won the summary slot on every row that carried one, which
# is why `audit-propose` reports "ArchdukeJohn's DEFENSIVE stance hampers
# offensive operations" as the enemy's action for a turn he captured two
# French provinces.
_ANNOTATION_RE = re.compile(r"^\[[^\]]*\]")


# FA-84: the third parties' own story. The rail is PLAYER-addressed and
# capped at six rows, so an AI war opening, a coalition forming or a court
# being eliminated by somebody else reached no digest surface at all.
#
# ⚠ Every name here must exist in `campaign_log.CAMPAIGN_LOG_TYPES`, and a
# pin asserts it — the row's own filed allowlist named `coalition_formed`,
# which is not a type (the real ones are `coalition_declared`,
# `coalition_brewing_started`, `coalition_dissolved`, …).
#
# ⚠ AND it must COVER the engine's own court-to-court arm. The slice-15
# review round measured the first cut of this list overlapping
# `campaign_log.COURT_TO_COURT_EVENT_TYPES` by 5 of 19: `british_subsidy`
# was served to the digest 21 times on one 30-turn board and dropped every
# time, so a reader concluded the paymaster funded nobody, and
# `sponsorship_granted` was printed while `sponsorship_reneged` — the
# strongest casus belli in the game — was not. A one-directional census is
# how that shipped; the pin runs both ways now, and anything deliberately
# left out has to be named in `_NOT_A_THIRD_PARTY_BEAT` below.
#
# A module-level import: `REPO_ROOT` is on `sys.path` from line 99, and this
# module is pure data with no game state. Deriving beats restating — the pin
# below asserts the import actually resolved, because an empty fallback would
# make the coverage half of the census vacuous, which is the failure it
# exists to prevent.
from backend.campaign_log import COURT_TO_COURT_EVENT_TYPES as _ENGINE_ARM  # noqa: E402
# IQ1-2 (4): the same rule, one module over. The digest kept a FOURTH
# hand-maintained copy of the ledger's net expression and it had drifted.
# The ledger is the source — its own reconciliation test has said so in a
# docstring since it was written — so the signs are derived, never restated.
#
# ⚠ REVIEW ROUND: this import does NOT inherit `campaign_log`'s "pure data with
# no game state" licence, and the comment above must not be read as extending
# it. Measured: `backend.campaign_log` pulls 7 backend modules; this one pulls
# 23 more, including `world_state`, `region`, `nation_config`, `dispatch` and
# `agendas`. It is still safe, for a reason worth stating rather than assuming:
# `backend.main` is NOT among them (the world is not booted), and an AST census
# of MODULE-SCOPE `os.environ` reads across all 29 finds exactly one —
# `backend/utils/debug.py`'s `INK_DEBUG`, which this driver never sets. So none
# of the six variables `make_inprocess_transport` sets is captured at import
# time. The risk is latent, not live; if a module-scope env read is ever added
# under `backend/game_logic/`, move `NET_GOLD_COMPONENTS` to a leaf constants
# module that both the ledger and this driver import.
from backend.game_logic.ledger import (  # noqa: E402
    NET_GOLD_COMPONENTS as _ENGINE_NET_COMPONENTS,
)

_NET_NEGATIVE_KEYS = frozenset(
    k for k, sign in _ENGINE_NET_COMPONENTS.items() if sign < 0
) | {"upkeep"}   # the folded total stands in for base + surcharge

_ENGINE_COURT_TO_COURT = frozenset(_ENGINE_ARM)

# Deliberate exclusions from the engine's arm, each with its reason. These
# are the only names allowed to be in the engine's list and not in ours.
_NOT_A_THIRD_PARTY_BEAT = frozenset({
    # A war France is in is the player's own story, and the HIGH rail plus
    # the war panel both carry it; printing it here says it twice.
    "diplomatic_war_declared",
})

AI_AI_LOG_TYPES = frozenset({
    "ai_ai_proposal_refused",
    "ai_proposal_rejected",
    "diplomatic_ai_ai_treaty",
    "coalition_declared",
    "coalition_brewing_started",
    "coalition_brewing_cancelled",
    "coalition_dissolved",
    "coalition_dissolved_for_france",
    "coalition_member_left",
    "nation_eliminated",
    "third_party_peace",
    "design_promoted",
    "volte_face",
    "sponsorship_granted",
    "sponsorship_expired",
    "vassal_auto_join_war",
    "vassal_broke_free",
    "defensive_cascade",
    "auto_downgrade",
} | (_ENGINE_COURT_TO_COURT - _NOT_A_THIRD_PARTY_BEAT))


# The Net components, MODULE-level for the same reason as the two caps
# below: `ledger_line` IS borrowed by a stub, and it read `self.NET_COMPONENTS`
# — measured by the slice-15 review round, the slice's own `_Recorder` raised
# on `ledger_line(..., economy=...)`. The class re-exports it, so existing
# `Digest.NET_COMPONENTS` readers are unchanged.
NET_COMPONENTS = (
    ("income", "income"), ("trade_income", "trade"),
    # IQ1-2 (4): `admin_bonus` was MISSING, and it is the only component the
    # digest's NET line omitted. Measured on the archived turn-40 row:
    #   3550 + 620 + 937 - 624 - 1038 - 15 - 480 = 2,950 against a printed
    #   net of +3,000 — a residual of exactly +50, on 40 of 40 rows of BOTH
    # post-SW-0 arms. This was a fourth hand-maintained copy of the ledger's
    # own net expression; it is now checked against the canonical map below.
    ("admin_bonus", "admin"),
    ("overseas", "overseas"), ("vassal_tribute", "tribute"),
    ("treaty_gold", "treaty"), ("settlement_gold", "settlement"),
    # EA-1 (the economy audit, October 5, 2026): the recurring transfers.
    ("subsidies", "subsidies"),
    ("continental_system", "continental"),  # EA-4
    ("upkeep", "upkeep"), ("state_charges", "charges"),
    ("contributions", "contributions"), ("requisitions", "requisitions"),
    ("occupation", "occupation"), ("blockade", "blockade"),
    ("recognition", "recognition"),  # DY-7: a crown unrecognized — our trade with the withholding courts halved
    ("admiralty", "admiralty"), ("infrastructure", "infrastructure"),
    ("dotation_skim", "dotations"), ("rente_cost", "rentes"),
    ("laws", "laws"),  # SR-5r RF-1
)

# The one deliberate difference from the ledger's canonical map: the digest
# prints the FOLDED `upkeep` total where the ledger declares `upkeep_base`
# and `upkeep_surcharge` separately. `total == base + surcharge` is a pinned
# ES-3 invariant, so the fold sums identically and the archived digests stay
# diff-comparable. Anything else that diverges is drift.
NET_COMPONENTS_FOLDED = {"upkeep": ("upkeep_base", "upkeep_surcharge")}



def _bill_notes_kw(economy) -> dict:
    """SF-M (Sept 29, 2026): the ledger's own notes on why the bills moved
    (SR-5a's `why_the_bills_moved` — the `*_note` strings of the economy
    section), recorded beside the chest so the instrument can read "every
    Net-line move names its cause" (economy C2) off the archive. The notes
    live only in the running ledger (a save carries no `last` snapshot), so
    a probe on a save reads them empty; the digest is the one place they
    survive. Absent or empty -> the record is the pre-SF-M record."""
    if not isinstance(economy, dict):
        return {}
    notes = {k: str(v) for k, v in economy.items()
             if k.endswith("_note") and isinstance(v, str) and v.strip()}
    return {"bill_notes": notes} if notes else {}

# The rail's cap, and the fog's. MODULE-level, because a stub Digest that
# BORROWS `dispatch` or `enemy_phase` has no class of ours — reaching for
# `self.MAX_RAIL_ROWS` from a borrowed method is the same break as reaching
# for a private helper, one step out. The class re-exports them so existing
# `Digest.MAX_RAIL_ROWS` readers are unchanged.
MAX_RAIL_ROWS = 6
# FA-N79 / FA-N86: the nothing-visible arm carries ONE sentence per hidden
# court and measured 9-10 on every fogged turn of the ambient board.
MAX_FOG_ROWS = 4

# The rail's filter: the priorities it prints. The single source for the
# rail itself AND for IQ-6's split below, so the two cannot disagree about
# which rows the rail already showed.
RAIL_PRIORITIES = ("HIGH", "CRITICAL")

# IQ-6 N1 (PR-X4, September 14, 2026) — THE DIGEST READS THE WHOLE DISPATCH.
# The rail keeps HIGH and CRITICAL only, so every MEDIUM and LOW row of the
# morning dispatch was invisible to every digest ever written: measured on
# the commanded historical arm, 30 of 122 diplomatic rows printed (all 42
# MEDIUM and all 50 LOW dropped), 39 of 148 on ulm. The AI-6 routine intent
# lines (`intent_hardens` MEDIUM, `intent_eases` / `intent_movement_tail`
# LOW) were among them, which is the whole reason the rescore memo recorded
# them as "0 in twelve runs" while the engine fired them on every board.
# With the lever up the digest:
#   (a) records EVERY `diplomatic_events` row to the jsonl as `dispatch_row`
#       (type, priority, full text), outside the rail cap;
#   (b) prints the Stage-F rows on their own `- COURTS: <text>` line — the
#       engine already caps them at INTENT_DISPATCH_CAP lines plus one tail
#       a dispatch, so no cap is needed here, and the prefix never contains
#       "RAIL" (the rail pins read that substring and stay as they are);
#   (c) prints one `- DIPLO +N medium/low (<types>)` line for the MEDIUM/LOW
#       rows it did not print, and keeps a per-type `dispatch_type_counts`
#       (every row, every priority) in meta.json.
# False = the pre-IQ-6 digest, byte for byte (digest.md, digest.jsonl and
# meta.json). The lines are purely additive and follow every existing line
# of the dispatch block, so a lever-up digest minus them IS the lever-down
# digest.
THE_DIGEST_READS_THE_WHOLE_DISPATCH = True
# The AI-6 routine intent narration (`intent.process_intent_movements`).
COURTS_DISPATCH_TYPES = ("intent_hardens", "intent_eases",
                         "intent_movement_tail")
# SFR-B15 (SF-RR3): the satellites' unrest rows ride their own `- VASSALS:`
# line, never the medium/low tally.
VASSAL_DISPATCH_TYPES = ("diplomatic_vassal_unrest",)
# IQ-7 R4 "the digest can finally see the web". The IQ-7 recon measured the
# digest rendering 0 of 67 loyalty ticks, 0 of 3 tier crossings and 0 of 14
# courting notices on the commanded arm — the first vassal line after the
# turn-4 peace was the rebellion modal at turn 29. With this up, every LEDGER
# row carries a `vassals` bit (`vassals Holland 88 · Kingdom of Italy 84 ·
# Switzerland 71`, display names, from the Vassals tab's own rows) and the
# jsonl `ledger` record a `vassals` map. False = the pre-IQ-7 LEDGER line and
# record byte for byte, and no per-turn GET /diplomatic_ledger at all — the
# bit is appended LAST, so a lever-up row minus it IS the lever-down row.
THE_DIGEST_SEES_THE_WEB = True

# T0-C (CMDFEEL-14, GR-31) "the digest can see the marshals". The November 6
# review's thirteen command arms carried no row with a marshal's trust,
# relationship or vindication — the only trust figure in all of them came
# from a typed question — so "trust that moves and matters" could not be
# measured from a digest. With this up, every turn's LEDGER row is followed
# by one MARSHALS row: each marshal of ours with his trust and its label, his
# glory and ladder rank, his vindication score when one stands (and
# `vind pending` while the tracker holds a claim), the man he envies when he
# does, and `captured` when he is — read off `GET /marshal_overview` (the
# Marshal Management card's own figures, player-side data, so it may go to
# the markdown) — and the jsonl a `marshals` record. False = no row and no
# per-turn GET: the pre-T0-C digest byte for byte.
THE_DIGEST_SEES_THE_MARSHALS = True

# T0-E (GR-37) "the faults are counted where the sweeps read them". A backend
# fault report (`backend.errors.report`) logs ONCE per site and then only
# counts, so a persistent fault — the defender's friends priced at 0 by
# `_muster_price`'s swallowed exception — degrades silently after one console
# line. An in-process run reads the counter at the close: meta.json carries
# `errors_tally` whenever this lever is up (empty list = measured clean;
# ABSENT = not measured — a live-HTTP run's backend is another process, and
# the driver's own tally would read clean whatever the server suffered), and
# the digest's markdown names each site only when one reported. The jsonl is
# untouched. False = the pre-T0-E file byte for byte.
THE_DIGEST_HEARS_THE_FAULTS = True

# T0-D (GR-12, ECON-2) "the purses name the bankrupt". The review read
# Austria at -317 after turn 1 on every historical arm and found no
# "bankrupt" anywhere: the cause is the Butcher's Bill (EC-W3, charged in
# full at the battle — Ney's turn-1 victory costs Austria 1,072 against a
# 700 chest), the courts' spend rungs hold, and `_update_bankruptcy` counts
# the deficit (the mercy rule's first turn). With this up, the jsonl
# `purses` record carries `bankrupt` — {court: deficit turns} for every court
# whose count stands — whenever one does (omniscient, jsonl only, as the
# purses are). False = the pre-T0-D record byte for byte.
THE_PURSES_NAME_THE_BANKRUPT = True

# GE-3 "The Congress of Paris": one CONGRESS line a turn off the Strategic
# Ledger's `congress_clock` (the one-source `congress.state_line`) — while
# the Congress sits, while it is cooling down, or once the gate OPENS (50
# titled). A board that never reaches the gate (every pre-GE-3 arm, 35
# titled) prints nothing, so its digest is byte-identical. False = no line.
THE_DIGEST_SEES_THE_CONGRESS = True


def fog_sentences(phase):
    """The "there is something you cannot see" sentences the CLIENT renders
    and the digest never did.

    The two keys are MUTUALLY EXCLUSIVE by construction and the client
    enforces the same precedence (`enemy_phase_dialog.gd` guards
    `fog_hidden_nations` with `not has("fog_hidden_summary")`):
    `fog_hidden_summary` rides the nothing-visible arm and is one sentence per
    hidden court; `fog_hidden_nations` rides the partly-visible arm and names
    them in one. Read summary first, fall back to nations, so the digest and
    the screen agree.

    ⚠ A MODULE function, not a method, and `_seen` below is the same lesson:
    five stub Digests in the test files BORROW the real `Digest`'s methods and
    re-implement only a subset by hand, so a new `self.` helper breaks them
    from a distance. Measured: siting these on the class red three pins in
    `test_fa_slice8`, and the drift pin that exists for exactly this hazard
    did not fire, because it checks the REAL `Digest`.
    """
    if not isinstance(phase, dict):
        return []
    for key in ("fog_hidden_summary", "fog_hidden_nations"):
        value = phase.get(key)
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        if isinstance(value, list):
            out = [str(v).strip() for v in value if str(v).strip()]
            if out:
                return out
    return []


# SFR-I2 (SF-RR6, October 21, 2026) — THE DIGEST PRINTS WHAT THE DIALOG
# SHOWS. `enemy_phase_dialog.gd` rebuilds every line from STRUCTURED fields
# (the actor, the verb, the target, the move's `captured_from`, the conquest,
# garrison and battle events) and never renders an action's `message` or the
# phase's `summary[]` (`tools/_name_census.py` UNRENDERED_PATHS). The digest
# quoted the message, so the depth campaign and the panel read raw roster keys
# ("ArchdukeJohn assaults the Milan garrison!", "Captured: KingdomOfItaly →
# Austria") and the enemy's first-person prose as the game (SFR-D12, SFR-D13),
# and combat legibility C5 counted them (SFR-I7). With this up the enemy-phase
# line and its 🏴 rows quote the dialog's own lines (the mirror below); the
# message stays in the jsonl beside them, marked unrendered, and meta.json
# says `enemy_phase_text: rendered` so a reader can tell the two digests
# apart. False = the message's salient line, as before.
THE_DIGEST_PRINTS_WHAT_THE_DIALOG_SHOWS = True

# `_format_action`'s `match action_type` arms, verb for verb — a drift pin in
# `tests/test_sf_rr6_the_instrument.py` holds the two tables together. `{t}`
# is the humanized target; an arm whose dialog drops an empty target carries
# its no-target phrase second.
ENEMY_VERB_PHRASES = {
    "attack": ("attacks {t}", None),
    "move": ("moves to {t}", None),
    "defend": ("defends", None),
    "fortify": ("fortifies position", None),
    "unfortify": ("abandons fortified position", None),
    "drill": ("drills troops", None),
    "stance_change": ("changes stance to {t}", None),
    "retreat": ("retreats to {t}", None),
    "wait": ("holds position", None),
    "recruit": ("recruits troops", None),
    "scout": ("scouts {t}", None),
    "repair": ("repairs {t}", None),
    "grant_dotation": ("is endowed with {t}", "is endowed with an estate"),
    "grant_pension": ("is granted a rente upon the treasury", None),
    "form_square": ("forms square", None),
    "break_square": ("breaks from square", None),
    "garrison": ("detaches a garrison at {t}", "detaches a garrison"),
    "naval_expedition": ("embarks an expedition for {t}", "embarks an expedition"),
    # T0-A TURN-1 (November 6, 2026; GR-51): a court's crash row — the dialog's own arm.
    "error": ("did not complete its turn — an error was recorded", None),
}


def _humanized(name):
    from backend.display_names import humanize_entity_name
    return humanize_entity_name(str(name or ""))


def _court_name(nation):
    """`Utils.display_nation_name`: the authored name, else the camel split."""
    from backend.display_names import display_nation, humanize_entity_name
    nation = str(nation or "")
    shown = display_nation(nation)
    return shown if shown != nation else humanize_entity_name(nation)


def _choice_suffix(choice, words=(" (plundered)", " (secured)")):
    return {"plunder": words[0], "secure": words[1]}.get(str(choice or ""), "")


def _events_of(action):
    return [e for e in (action.get("events") or []) if isinstance(e, dict)]


def rendered_enemy_line(action):
    """The dialog's action line for one enemy action, without its "- "."""
    ai = action.get("ai_action") if isinstance(action.get("ai_action"), dict) else {}
    actor = _humanized(ai.get("marshal", ""))
    verb = str(ai.get("action") or "")
    target = _humanized(ai.get("target", ""))
    if not verb and str(action.get("action") or "") == "error":
        verb = "error"  # T0-A TURN-1 (GR-51): the court's crash row, as the dialog reads it
    if not verb:
        # UXR3-F9: a battle handed on as-is names its mover and its foe.
        battle = next((e for e in _events_of(action) if e.get("type") == "battle"), None)
        if battle is not None:
            actor = _humanized((battle.get("attacker") or {}).get("name", ""))
            target = _humanized((battle.get("defender") or {}).get("name", ""))
            verb = "attack"
        else:
            verb = "acts"
    subject = actor or (_court_name(action.get("nation")) if action.get("nation") else "")
    lead = f"{subject} " if subject else ""
    if verb == "attack" and action.get("bombardment_result") is not None:
        return f"{lead}bombards {target}"
    if verb == "forced_march":
        fm = action.get("forced_march") if isinstance(action.get("forced_march"), dict) else {}
        route = " → ".join(str(s) for s in (fm.get("stages") or []))
        if fm.get("from") is not None:
            route = f"{fm.get('from')} → {route}"
        line = f"{lead}drives a forced march — {route or target}"
        losses = int(fm.get("march_losses", 0) or 0)
        return line + (f" ({losses:,} lost on the march)" if losses > 0 else "")
    if verb == "build":
        building = str(ai.get("building_type") or "building").replace("_", " ")
        return f"{lead}builds {building} at {target}"
    if verb == "acts":
        return f"{lead}acts" if lead else "An enemy court acts"
    phrase, bare = ENEMY_VERB_PHRASES.get(verb, (None, None))
    if phrase is None:
        line = lead + verb.replace("_", " ") + (f" {target}" if target else "")
    elif bare is not None and not target:
        line = lead + bare
    else:
        line = lead + phrase.format(t=target)
    if verb == "recruit" and isinstance(action.get("doctrine_note"), str) and action["doctrine_note"]:
        line += f" ({action['doctrine_note']})"
    if verb == "move":
        taken = next((e for e in _events_of(action)
                      if e.get("type") == "move" and str(e.get("captured_from") or "")), None)
        if taken is not None:
            line += f" — {target} falls (was {_court_name(taken.get('captured_from'))})"
            line += _choice_suffix(taken.get("capture_choice"),
                                   (" and is sacked", " and is secured"))
    return line


def rendered_capture_lines(action):
    """The dialog's capture lines under one action: the move that takes a
    province (its own action line), the conquest, the garrison destroyed, the
    field battle that took the ground. [] = the action took nothing."""
    out = []
    for event in _events_of(action):
        kind = event.get("type")
        if kind == "move" and str(event.get("captured_from") or ""):
            out.append(rendered_enemy_line(action))
        elif kind == "garrison_destroyed":
            out.append(f"The garrison of {event.get('region', 'the works')} is destroyed.")
        elif kind == "conquest":
            region = event.get("region", "territory")
            gave_way = int(event.get("garrison_gave_way", 0) or 0)
            if gave_way > 0:
                out.append(f"The last {gave_way:,} of the garrison of {region} give way.")
            was = (f" (was {_court_name(event.get('captured_from'))})"
                   if str(event.get("captured_from") or "") else "")
            out.append(f"Region captured: {region}{was}{_choice_suffix(event.get('capture_choice'))}")
        elif kind == "battle" and event.get("region_conquered"):
            was = (f" (was {_court_name(event.get('captured_from'))})"
                   if str(event.get("captured_from") or "") else "")
            out.append(f"{event.get('region_name', 'territory')} CAPTURED!{was}"
                       f"{_choice_suffix(event.get('capture_choice'))}")
    return out


# SFR-I4 (SF-RR6) — THE DIGEST RECORDS THE UNMET MARSHALS. The dispatch's
# `situation` carries the "Unmet Marshals" block and its `expectation_rises`
# (`dispatch_view.gd` renders both); the digest recorded neither, so the
# earliest notice of an unpaid claim — "Soult expects 160g/turn, holds 80g —
# patience holds 2 more turns" — was on no archive, and marshal drama C5 could
# not tell an announced claim from an unannounced one. With this up both ride
# the dispatch record (structured, plus the line the screen draws) and print
# under the DISPATCH line. False = no block, as before.
THE_DIGEST_RECORDS_THE_UNMET_BLOCK = True


def unmet_marshal_rows(situation):
    """{"expectation_rises": [...], "unmet_marshals": [...]} off a dispatch's
    `situation`, each row with the line `dispatch_view.gd` draws; {} when
    neither block has a row (or the lever is down)."""
    if not THE_DIGEST_RECORDS_THE_UNMET_BLOCK or not isinstance(situation, dict):
        return {}
    rises, unmet = [], []
    for row in situation.get("expectation_rises") or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("marshal", "?"))
        exp, sat = int(row.get("expectation", 0) or 0), int(row.get("satisfaction", 0) or 0)
        rises.append({"marshal": name, "expectation": exp, "previous": int(row.get("previous", 0) or 0),
                      "satisfaction": sat,
                      "line": (f"{name}'s victories raise his expectation — he now looks for "
                               f"{exp}g/turn (holds {sat}g).")})
    for row in situation.get("unmet_marshals") or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("marshal", "?"))
        exp, sat = int(row.get("expectation", 0) or 0), int(row.get("satisfaction", 0) or 0)
        eroding = bool(row.get("eroding"))
        grace = int(row.get("grace_turns_left", -1) if row.get("grace_turns_left") is not None else -1)
        pension = int(row.get("pension", 0) or 0)
        note = (" — loyalty eroding" if eroding
                else (f" — patience holds {grace} more turn{'s' if grace != 1 else ''}"
                      if grace >= 0 else ""))
        unmet.append({"marshal": name, "expectation": exp, "satisfaction": sat,
                      "eroding": eroding, "grace_turns_left": grace, "pension": pension,
                      "line": (f"{name} expects {exp}g/turn, holds {sat}g"
                               + (f" (incl. {pension}g rente)" if pension > 0 else "") + note)})
    out = {}
    if rises:
        out["expectation_rises"] = rises
    if unmet:
        out["unmet_marshals"] = unmet
    return out


# EA-2 (SF-RR6) — THE DIGEST MEASURES THE CHEST. `net_residual` is the ledger's
# Net minus the ledger's own components: zero by construction, and it never
# reads a treasury — the economy audit's sponsorship arm read 0 on 12 of 12
# records while France lost 200 a turn outside the books. With this up, every
# end turn records the chest the driver MEASURED across the POST (Mode A: the
# world's own `nation_gold`, read before and after) beside the Net the
# accounts applied (the morning dispatch's `treasury_delta`, `_build_economy`
# over the applied income phase — the same figure the Dispatch screen prints
# "by the accounts"). `off_books` = the measured change, less the window's
# one-shots (a purchase or a battle bill paid inside the command that ended
# the turn — 0 for a plain `end turn`) and the Butcher's Bill (outside the Net
# by design), against that applied Net: 0 when the books are whole. False =
# no record. Measured on the boot board before the build: 14 of 14 end turns
# read 0.
THE_DIGEST_MEASURES_THE_CHEST = True

# SFR-I5 (SF-RR6): France's own wars, read off the world before every end
# turn — so AI aliveness C6 counts the turns France stood at war, never a
# declaration between two other courts. False = no record.
THE_DIGEST_RECORDS_FRANCES_WARS = True


def _world_of(transport):
    bm = getattr(transport, "backend_main", None)
    return getattr(bm, "world", None) if bm is not None else None


def player_chest(transport):
    """The player's chest off the in-process world, or None (no handle)."""
    try:
        world = _world_of(transport)
        if world is None:
            return None
        return int((getattr(world, "nation_gold", None) or {}).get(world.player_nation, 0))
    except Exception:
        return None


def player_wars(transport):
    """The courts at war with the player, sorted, or None (no handle)."""
    try:
        world = _world_of(transport)
        if world is None:
            return None
        return sorted(str(n) for n in world.get_nations_at_war_with(world.player_nation))
    except Exception:
        return None


# SFR-I6 (SF-RR6) — A SCRIPT NAMES ITS PRECONDITIONS. A docked line measures
# its row only on the board the script meant: the DL arm's what-if (RS-12)
# asks about a FORTIFIED Davout with Mack within reach, and its levy (AAR-6)
# runs at zero military actions on French ground. The staging drifted and two
# items read ✗ for boards the script never staged. A script's `preconditions`
# map names, per line, what must hold before it is typed; the driver checks it
# on the in-process world and, when it fails, writes ⚠ SCRIPT PRECONDITION
# into the digest and `script_preconditions_failed` into meta.json, so the
# reader reads the line as unmeasured, never as the game's answer.
PRECONDITION_CHECKS = ("fortified", "within_reach", "military_actions",
                       "on_own_ground")


def precondition_failures(transport, spec):
    """[reasons] the script's precondition `spec` fails on the live world;
    [] when it holds; None when it cannot be read (no in-process world)."""
    world = _world_of(transport)
    if world is None or not isinstance(spec, dict):
        return None
    failures = []
    for need in spec.get("require") or []:
        if not isinstance(need, dict):
            continue
        for check, arg in need.items():
            if check == "fortified":
                m = world.marshals.get(str(arg))
                if m is None or not getattr(m, "fortified", False):
                    failures.append(f"{arg} is not fortified")
            elif check == "within_reach":
                a, b = (world.marshals.get(str(x)) for x in arg)
                region = world.regions.get(getattr(a, "location", "")) if a else None
                if (a is None or b is None or region is None
                        or (b.location != a.location
                            and b.location not in region.adjacent_regions)):
                    failures.append(f"{arg[1]} is not within {arg[0]}'s reach")
            elif check == "military_actions":
                if int(getattr(world, "actions_remaining", 0) or 0) != int(arg):
                    failures.append(f"{int(getattr(world, 'actions_remaining', 0) or 0)} "
                                    f"military actions remain, not {int(arg)}")
            elif check == "on_own_ground":
                m = world.marshals.get(str(arg))
                region = world.regions.get(getattr(m, "location", "")) if m else None
                if region is None or region.controller != world.player_nation:
                    failures.append(f"{arg} stands at {getattr(m, 'location', '?')}, "
                                    f"not on {world.player_nation}'s ground")
    return failures


def _seen(digest, name):
    """A dedupe set that exists on any object, stub or real."""
    return digest.__dict__.setdefault(name, set())


def _summary_gold(summary):
    """A peace's ratification summary as one signed figure (the player's)."""
    return (int(summary.get("gold_received", 0) or 0)
            - int(summary.get("gold_paid", 0) or 0))


def rollover_treaty_lump(response):
    """The gold the end turn's OWN treaties moved through the chest, signed.

    T0-I ECON-1 read one peace's ratification summary. GR-11's own evidence
    was a treaty that is no peace — "Austria has accepted our Vassalage! You
    paid Austria 750 gold from the treasury." — which carries no summary, so
    it still read OFF THE BOOKS (closed November 9, 2026). The end turn's
    events hold every treaty the rollover signed: a peace by its summary, any
    other treaty by `receipt_gold` (`display_names.treaty_receipt_gold` — the
    figure behind the receipt's sentence). A peace the settlement road signs
    with no treaty event still rides the response alone, as before; it is
    read only when no event carried a summary, so one peace is counted once.
    """
    if not isinstance(response, dict):
        return 0
    lump, peace_on_an_event = 0, False
    for event in (response.get("events") or []):
        if (not isinstance(event, dict)
                or event.get("type") != "diplomatic_treaty_signed"):
            continue
        summary = event.get("peace_ratification_summary")
        if isinstance(summary, dict):
            peace_on_an_event = True
            lump += _summary_gold(summary)
        else:
            lump += int(event.get("receipt_gold", 0) or 0)
    if not peace_on_an_event:
        summary = response.get("peace_ratification_summary")
        if not isinstance(summary, dict):
            pr = response.get("proposal_result")
            summary = (pr.get("peace_ratification_summary")
                       if isinstance(pr, dict) else None)
        if isinstance(summary, dict):
            lump += _summary_gold(summary)
    return lump


def _dispatch_type_counts(digest):
    """IQ-6 N1 (c): the run's per-type dispatch-row tally, created lazily on
    any object, stub or real (the `_seen` idiom — a borrowed `dispatch` must
    not reach for eagerly-created state)."""
    return digest.__dict__.setdefault("_dispatch_type_counts", {})


def first_line(text, limit=170):
    if not text:
        return ""
    for line in str(text).splitlines():
        line = line.strip()
        if line and _HAS_WORD_RE.search(line):
            return (line[: limit - 1] + "…") if len(line) > limit else line
    return ""


# SR session-exit residue F4 (Sept 26, 2026): SR-4a made an assault's one-line
# muster the FIRST line of the reply, and the digest records the first line —
# so every assault's OUTCOME fell out of the archive (the exit read "ASSAULT —
# Ney storms the works at Vienna alone…" and nothing of what followed). The
# line after the muster is recorded beside it.
THE_DIGEST_KEEPS_THE_ASSAULT_RESULT = True
_ASSAULT_MUSTER_PREFIX = "ASSAULT —"


def assault_result_line(text, limit=400):
    """The outcome line an assault's muster pushed down — the first salient
    line after a reply that OPENS with the assault's muster; "" otherwise."""
    if not THE_DIGEST_KEEPS_THE_ASSAULT_RESULT:
        return ""
    lines = [line.strip() for line in str(text or "").splitlines()
             if line.strip() and _HAS_WORD_RE.search(line)]
    if len(lines) < 2 or not lines[0].startswith(_ASSAULT_MUSTER_PREFIX):
        return ""
    line = lines[1]
    return (line[: limit - 1] + "…") if len(line) > limit else line


# The exit's own re-read found the same blindness one reply over: a desk
# answer opens with a LEAD-IN ("Were you to give the order, Sire:"), and the
# digest recorded the lead-in and nothing of the answer. A first line that
# ends in a colon announces the lines below it; the next two are recorded.
THE_DIGEST_READS_PAST_A_LEAD_IN = True


def continuation_line(text, limit=400):
    """What a reply's FIRST line pushed down: the assault's outcome after its
    muster (`assault_result_line`), or — after a lead-in ending in ":" — the
    next two salient lines joined " / "; "" otherwise."""
    result = assault_result_line(text, limit)
    if result or not THE_DIGEST_READS_PAST_A_LEAD_IN:
        return result
    lines = [line.strip() for line in str(text or "").splitlines()
             if line.strip() and _HAS_WORD_RE.search(line)]
    if len(lines) < 2 or not lines[0].endswith(":"):
        return ""
    body = " / ".join(lines[1:3])
    return (body[: limit - 1] + "…") if len(body) > limit else body


def _battle_for_digest(details):
    """The battle a strategic report fought, as the digest reads a report.

    SFR-D15 (SF-RR3, October 21, 2026): a standing order's battle rides the
    report as `battle_details`, whose casualty summary is NESTED under
    `battle_report`; read at the top level it fell to the first line of
    the message — the tactical prefix "Murat leads the charge! (Aggressive:
    +15% attack)" — and the digest printed a battle with no outcome, while
    the client prints the outcome (`battle_message` and "Result:"). The
    report inside is the battle."""
    inner = details.get("battle_report") if isinstance(details, dict) else None
    if isinstance(inner, dict) and isinstance(inner.get("casualty_summary"), dict):
        return inner
    return details


def salient_line(text, limit=170):
    """`first_line`, but a bracketed tactical annotation yields to the prose.

    Falls back to `first_line` when every line is an annotation — an
    annotation is better than nothing.
    """
    for line in str(text or "").splitlines():
        line = line.strip()
        if (line and _HAS_WORD_RE.search(line)
                and not _ANNOTATION_RE.match(line)):
            return (line[: limit - 1] + "…") if len(line) > limit else line
    return first_line(text, limit)


def matching_line(text, needles, limit=170):
    """The SENTENCE that carries one of `needles`; else `salient_line`.

    The capture detector greps the whole message and then printed its FIRST
    line, so a real conquest was captioned with whatever annotation happened
    to precede it — measured in the archive, `🏴 Austria: [Shield] Massena is
    at his best with his back to the wall!` and, once,
    `🏴 Austria: ========================================`.

    Sentence, not line, because the engine puts the conquest at the END of a
    long combat paragraph: *"…Casualties: ArchdukeCharles's army 1,188, Deroy
    7,465. Both armies remain in the field. Bohemia has been captured by
    Austria!"* — a whole-line answer truncates before the only clause that
    justifies the flag.
    """
    for line in str(text or "").splitlines():
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", line.strip())]
        for i, sentence in enumerate(parts):
            if not sentence or not any(n in sentence.lower() for n in needles):
                continue
            # Keep as much of the run-up as fits, ending on the match — the
            # capture clause is often a trailing fragment whose subject is
            # the sentence before it ("ArchdukeJohn marches from Tyrol into
            # Carniola unopposed! (232 lost to march) Captured: Bavaria →
            # Austria").
            start = i
            while start > 0 and len(" ".join(parts[start - 1:i + 1])) <= limit:
                start -= 1
            excerpt = " ".join(parts[start:i + 1])
            if len(excerpt) > limit:
                excerpt = "…" + excerpt[-(limit - 1):]
            return excerpt
    return salient_line(text, limit)


def _record_morning_headline(digest, morning) -> None:
    """The morning's DISPATCH line and record (one call per turn).

    SF7-X36: the headline's own text, or NO_HEADLINE when the morning had
    none — never the first turn event a breadth-first dig happened to
    reach ("DISPATCH: Supply cost you 3,331 men, at Swabia." read as a
    headline on a headless morning). Lever down = the dig, as before."""
    _headline = morning.get("headline")
    text = dig(morning, "text", "content", "message", default="")
    if THE_DIGEST_RECORDS_THE_HEADLINE_ITSELF:
        text = ((str(_headline.get("text") or "")
                 if isinstance(_headline, dict) else "") or NO_HEADLINE)
    page = None
    if THE_DIGEST_READS_THE_WHOLE_PAGE and isinstance(_headline, dict):
        coalition = morning.get("coalition_status")
        coalition = coalition if isinstance(coalition, dict) else {}
        page = {
            "headline_text": str(_headline.get("text") or ""),
            "sub_beats": [str(b) for b in (_headline.get("sub_beats") or [])],
            "league_rows": [
                {"nation": str(r.get("nation") or ""), "status": str(r.get("status") or ""),
                 "major": bool(r.get("major")), "text": str(r.get("text") or "")}
                for r in (coalition.get("league_rows") or []) if isinstance(r, dict)],
            "league_line": str(coalition.get("league_line") or ""),
        }
    situation = morning.get("situation") if isinstance(morning.get("situation"), dict) else {}
    unmet = unmet_marshal_rows(situation)
    if unmet:
        # SFR-I4: the page carries the block, so a stub that takes `page=`
        # is unchanged and a page-less morning still records it.
        page = dict(page or {}) | unmet
    digest.dispatch(text,
                    events=morning.get("diplomatic_events"),
                    turn_events=morning.get("turn_events"),
                    headline_class=((_headline or {}).get("class")
                                    if isinstance(_headline, dict) else ""),
                    page=page)


def dig(payload, *names, default=None):
    """Tolerant recursive search: first value under any of the given key
    names, breadth-first, dicts and lists. Digest extraction only — never
    used to make a game decision."""
    from collections import deque

    queue = deque([payload])
    while queue:
        node = queue.popleft()
        if isinstance(node, dict):
            for name in names:
                if name in node and node[name] is not None:
                    return node[name]
            queue.extend(node.values())
        elif isinstance(node, list):
            queue.extend(node)
    return default


# ═══════════════════════════════════════════════════════════════════════
# Transport
# ═══════════════════════════════════════════════════════════════════════

def driver_revision() -> str:
    """FA-75/FA-79 step 3 (slice 17): the driver revision every run's
    meta.json names. REPRO_L's "archive a fresh digest set" is NOT re-run for
    the nine old `audit-*` digests (they stay as historical evidence with the
    driver that produced them); attributability is met by stamping THIS —
    a content hash of the driver, deterministic, no git dependency.

    IQ-8: with THE_REVISION_IGNORES_LINE_ENDINGS the bytes are LF-normalised
    first. Measured before: one commit stamped `45486d028708` on a CRLF
    checkout and `2756127add4a` on an LF one, so the Linux archives' stamp could
    never be matched against a Windows run of the same driver."""
    import hashlib
    if THE_REVISION_IGNORES_LINE_ENDINGS:
        return hashlib.sha256(lf_bytes(__file__)).hexdigest()[:12]
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


# EG-I3 (the economy gate, October 5, 2026): a landing line answered "There
# is no Marshal 'Oudinot' in the order of battle" (an `unknown_name`
# clarification) never ran either — measured on the gate's DESC arm, where the
# staging commission fell 18 gold short and the arm was filed as naval
# evidence. False = only an outright refusal counts as not run.
THE_TRACKER_KNOWS_AN_UNKNOWN_NAME = True


class ExpeditionTracker:
    """FA-85: a naval script whose every `land` / expedition line is REFUSED
    must not be filed as evidence of a mechanic that never ran — the archived
    naval digest carried two refusals and zero expeditions for a month."""
    NEEDLES = ("land ", "naval_expedition", "expedition")

    def __init__(self):
        self.issued = 0
        self.ran = 0

    def observe(self, text, response):
        low = str(text or "").strip().lower()
        if not any(low.startswith(n) or n in low for n in self.NEEDLES):
            return
        self.issued += 1
        resp = response or {}
        if resp.get("success") is False:
            return
        if (THE_TRACKER_KNOWS_AN_UNKNOWN_NAME
                and resp.get("state") == "awaiting_clarification"
                and resp.get("clarification_kind") == "unknown_name"):
            return
        self.ran += 1

    def precondition_failed(self) -> bool:
        return self.issued > 0 and self.ran == 0

    def report(self, digest):
        if self.precondition_failed():
            digest.note(f"⚠ SCRIPT PRECONDITION — every expedition line in the "
                        f"script was refused ({self.issued}); this digest is NOT "
                        f"evidence about naval expeditions")
            if isinstance(getattr(digest, "meta", None), dict):
                digest.meta["script_precondition_failed"] = True


def reload_round_trip(transport, digest, answerer, name, turn, strict):
    """FA-102: save then load at the TURN BOUNDARY, stamp the round trip, and
    put the questions the load re-raised INTO the digest before the ordinary
    drain answers them.

    Contract (re-stated from the row, which promised more than the seam can
    give): identical to the no-reload run MODULO the load lines, any answer
    the load re-raises, AND Berthier's display-only after-battle observation
    — its per-pair rotation restarts on load (`battle_report.reset_
    observation_rotation`, run by `WorldState.__init__`; TURN-3, T0-A,
    November 6, 2026: the review's reload arm differed from its control in
    two such lines and nothing else) — Mode A only (`seed_module_rng` is
    skipped under --http, and any POST inside a turn shifts that turn's
    draws)."""
    filename = f"{name}_reload_t{turn}"
    saved = transport.post("/save", {"save_name": filename})
    loaded = transport.post("/load", {"filename": f"{filename}.json"})
    reraised = [k for k in ("pending_capture_choice", "pending_interrupt",
                            "redemption_event", "pending_redemption",
                            "diplomatic_dialogue", "marshal_petition",
                            "pending_objection")
                if loaded.get(k)]
    digest.note(f"RELOAD t{turn}: save → {first_line(saved.get('message'), 60)} "
                f"· load → {first_line(loaded.get('message'), 60)}")
    digest.note(f"    ↳ re-raised on load: {', '.join(reraised) if reraised else 'nothing'}")
    drain(transport, digest, answerer, loaded, strict)


def _own_policy_lines(wanted: int, at_start: int = 0) -> list:
    """Row IC, Session 3: the typed lines that set men on their own up to
    `wanted` (and the count) — his own proposal, the farthest from the Emperor
    first. In-process only (reads the world the TestClient serves)."""
    try:
        import backend.main as _bm
        from backend.game_logic import own_order as _own
        world = _bm.world
        if at_start > 0:
            _own.COUNT_AT_START = int(at_start)     # the measure's "N 2 at the start" arm
        free = min(int(wanted), _own.allowed(world)) - _own.count(world)
        if free <= 0:
            return []
        emperor = next((m for m in world.get_player_marshals()
                        if getattr(m, "personality", "") == "sovereign"), None)
        rows = []
        for m in world.get_player_marshals():
            if _own.on_his_own(m) or _own.why_not(world, m):
                continue
            d = _own._distance(world, m.location, emperor.location) if emperor is not None else 0
            rows.append((-(d or 0), m.name, m))
        lines = []
        for _d, _n, m in sorted(rows)[:free]:
            lines.append(_own.proposal(world, m)["line"])
        return lines
    except Exception as exc:
        print(f"[driver] --own: {exc}")
        return []


# Row FR, Session FR-2 — find 12's measure (`docs/WEAK_SPOT_FINDS_SPEC.md` §3, the
# rule as amended at FR-2's Plan Mode): the battery arm (`--battery silent|fire`)
# and the war-score trace (`--trace-war-score`). Both read the world the
# TestClient serves, so both are in-process only; off, both are inert.
BATTERY_COMMANDER = "Marmont"


def _fr2_world():
    import backend.main as _bm
    return _bm.world


def _fr2_wars(world) -> list:
    me = world.player_nation
    return sorted(n for n in world.get_active_nations()
                  if n != me and world.is_at_war(me, n))


def _fr2_batteries(world) -> list:
    me = world.player_nation
    return sorted((m for m in world.marshals.values()
                   if m.nation == me and getattr(m, "artillery", False)
                   and int(m.strength or 0) > 0 and not getattr(m, "captured_by", "")),
                  key=lambda m: m.name)


def _fr2_seen_foes(world) -> list:
    me = world.player_nation
    return [e for e in world.get_visible_enemies(me)
            if int(getattr(e, "strength", 0) or 0) > 0 and not getattr(e, "captured_by", "")
            and world.is_at_war(me, e.nation)]


def _fr2_grant(sign: int = 1) -> int:
    """The commission's price, granted to (sign 1) or taken back from (sign −1)
    France's treasury, so the battery stands from turn 1 in BOTH arms as the
    rule says while the script's own economy is left as shipped (the
    treasury holds 800 on turn 1; Marmont costs 4,500). Returns the amount."""
    from backend.game_logic import recruitment as _rec
    world = _fr2_world()
    me = world.player_nation
    cand = _rec.find_candidate(world, me, BATTERY_COMMANDER)
    cost = int((cand or {}).get("cost", 0) or 0)
    world.nation_gold[me] = int(world.nation_gold.get(me, 0) or 0) + sign * cost
    return cost


def _battery_next(mode: str, sent: list) -> str:
    """The battery's next typed line this turn, or "" (find 12's measure).

    With no French gun commander in the field, commission Marmont (once a
    turn). Each gun commander marches one province toward the nearest enemy
    corps France can see; with `mode == "fire"` he bombards the largest seen
    enemy corps in an adjacent province instead — at most twice a turn, the
    game's own limit. `silent` never fires. A line already sent this turn is
    never sent again (a refused salvo or march is not retried)."""
    try:
        world = _fr2_world()
        batteries = _fr2_batteries(world)
        if not batteries:
            line = f"commission {BATTERY_COMMANDER}"
            if line in sent:
                return ""
            sent.append(line)
            return line
        foes = _fr2_seen_foes(world)
        for gun in batteries:
            if f"moved:{gun.name}" in sent:
                continue                        # one march a turn; guns that marched set up
            here = world.regions.get(gun.location)
            near = set(getattr(here, "adjacent_regions", []) or []) if here else set()
            in_range = [e for e in foes if e.location in near]
            if (mode == "fire" and in_range
                    and int(getattr(gun, "bombardments_this_turn", 0) or 0) < 2):
                for target in sorted(in_range, key=lambda e: (-int(e.strength), e.name)):
                    line = f"{gun.name}, bombard {target.name}"
                    tag = f"{line} #{int(getattr(gun, 'bombardments_this_turn', 0) or 0)}"
                    if tag not in sent:
                        sent.append(tag)
                        return line
                continue
            if in_range:
                continue                        # silent: holds beside the enemy
            best = None
            for e in foes:
                path = world.find_path(gun.location, e.location)
                if path and len(path) > 2 and (best is None or len(path) < len(best)):
                    best = path
            if best:
                sent.append(f"moved:{gun.name}")
                return f"{gun.name}, move to {best[1]}"
        return ""
    except Exception as exc:
        print(f"[driver] --battery: {exc}")
        return ""


class _WarScoreTrace:
    """Find 12's record: each turn France's battle points and total war score
    per war, the war's dead on each side, and every battle row as it appears
    — a salvo's rows marked by the battery arm as it fires them."""

    def __init__(self):
        self.seen = set()
        self.salvo_rows = set()

    @staticmethod
    def _key(world, nation):
        return world._make_diplo_key(world.player_nation, nation)

    def _dead(self, world, nation):
        ledger = (getattr(world, "campaign_ledgers", {}) or {}).get(self._key(world, nation), {}) or {}
        dead = ledger.get("casualties") or {}
        return int(dead.get(world.player_nation, 0) or 0), int(dead.get(nation, 0) or 0)

    def _rows(self, world, nation):
        return list((getattr(world, "battle_records", {}) or {}).get(self._key(world, nation), []) or [])

    def before_salvo(self, nation):
        world = _fr2_world()
        return self._dead(world, nation), {id(r) for r in self._rows(world, nation)}

    def after_salvo(self, digest, line, nation, before, fired=True):
        world = _fr2_world()
        (fr0, en0), ids0 = before
        fr1, en1 = self._dead(world, nation)
        fresh = [r for r in self._rows(world, nation) if id(r) not in ids0]
        for r in fresh:
            self.salvo_rows.add(id(r))
        digest.record("fr2_salvo", turn=int(world.current_turn), line=line, nation=nation,
                      fired=bool(fired), fr_dead=fr1 - fr0, en_dead=en1 - en0,
                      row_written=bool(fresh))

    def turn(self, digest, final=False):
        from backend.game_logic import diplomacy as _dip
        world = _fr2_world()
        me = world.player_nation
        wars, rows = {}, []
        for nation in _fr2_wars(world):
            parts = _dip.calculate_war_score(me, nation, world, return_components=True)
            fr, en = self._dead(world, nation)
            wars[nation] = {"battles": int(parts.get("battles", 0)),
                            "total": int(parts.get("total", 0)),
                            "fr_dead": fr, "en_dead": en}
            for r in self._rows(world, nation):
                if id(r) in self.seen:
                    continue
                self.seen.add(id(r))
                fr_side = r.get("attacker") == me
                rows.append({"nation": nation, "turn": int(r.get("turn", 0)),
                             "winner": r.get("winner"), "salvo": id(r) in self.salvo_rows,
                             "fr_dead": int(r.get("attacker_casualties" if fr_side
                                                  else "defender_casualties", 0)),
                             "en_dead": int(r.get("defender_casualties" if fr_side
                                                  else "attacker_casualties", 0))})
        digest.record("fr2_war", turn=int(world.current_turn), final=bool(final),
                      wars=wars, new_rows=rows)


ARMY_TASK_NAME = "Army of the Rhine"
ARMY_TASK_MEN = ("Ney", "Davout", "Soult")


def _army_task_next(sent: list) -> str:
    """Row IC, Session 3b (`--army-task`, the measure's arm): the next typed
    line of an army's task — form the Army of the Rhine (Ney, Davout, Soult)
    once; give it its ready task (`army_task.proposal`) whenever it has none;
    give the same task again while a man of it in the field does not follow
    yet (the list adds him). "" when there is nothing to send, or the line was
    sent this turn already. In-process only (reads the world the TestClient
    serves)."""
    try:
        import backend.main as _bm
        from backend.commands import army_task as _at
        from backend.game_logic import armies as _ar
        from backend.game_logic import own_order as _own
        world = _bm.world
        if _ar.find(world, ARMY_TASK_NAME) is None:
            who = [n for n in ARMY_TASK_MEN
                   if world.get_marshal(n) is not None and int(world.get_marshal(n).strength or 0) > 0
                   and not getattr(world.get_marshal(n), "captured_by", "")]
            if len(who) < 2:
                return ""
            line = f"form the {ARMY_TASK_NAME} with {', '.join(who[:-1])} and {who[-1]}"
            return "" if line in sent else line
        held = _at.task_of(world, ARMY_TASK_NAME)
        have = int(getattr(world, "actions_remaining", 0) or 0)
        if not held:
            if have < 2 or _own.count(world) >= _own.allowed(world):
                return ""
            line = str(_at.proposal(world, ARMY_TASK_NAME).get("line") or "")
            return "" if (not line or line in sent) else line
        lead = world.get_marshal(held["lead"])
        waiting = [n for n in _ar.field_members(world, ARMY_TASK_NAME)
                   if n != held["lead"] and not _own.on_his_own(world.get_marshal(n))
                   and _at.following(world, world.get_marshal(n)) is not lead]
        if not waiting or have < 1:
            return ""
        line = f"{ARMY_TASK_NAME}, {held['words']}"
        return "" if line in sent else line
    except Exception as exc:
        print(f"[driver] --army-task: {exc}")
        return ""


class Transport:
    """POST/GET against either an in-process TestClient or a live server.

    In-process, the backend prints its whole console to stdout; that
    noise defeats the read-one-file goal, so it is redirected to
    server_console.log unless --verbose."""

    def __init__(self, client, label, console_log=None):
        self.client = client
        self.label = label
        self.console_log = console_log
        # IQ-8: read-only callbacks `(path, payload, response)` handed every
        # POST response — the one chokepoint every answer, order and end turn
        # passes through (the ActionPointMeter). An observer never changes a
        # response and never stops a run.
        self.observers = []
        # SF7 slice 7 (the name census): GET responses, for an observer that
        # must read the campaign log, the ledger and the petition card too.
        # A separate list — the POST observers count action points and
        # forecasts, which a read must never feed.
        self.get_observers = []

    def _call(self, fn):
        import contextlib
        if self.console_log is None:
            return fn()
        with self.console_log.open("a", encoding="utf-8", errors="replace") as fh:
            with contextlib.redirect_stdout(fh):
                return fn()

    def post(self, path, payload=None):
        response = self._call(lambda: self.client.post(path, json=payload or {}))
        response.raise_for_status()
        body = response.json()
        for observer in list(getattr(self, "observers", None) or ()):
            try:
                observer(path, payload, body)
            except Exception:
                pass
        return body

    def get(self, path):
        response = self._call(lambda: self.client.get(path))
        response.raise_for_status()
        body = response.json()
        for observer in list(getattr(self, "get_observers", None) or ()):
            try:
                observer(path, None, body)
            except Exception:
                pass
        return body


def _save_turn_reply(args, out_dir, turn, response, tag: str = "") -> None:
    """Row FUN, Session FUN-4: with `--save-turn-replies`, an End Turn's reply
    as the client receives it, one JSON file a turn (the retry's beside it)."""
    if not getattr(args, "save_turn_replies", False) or not isinstance(response, dict):
        return
    folder = Path(out_dir) / "turn_replies"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"turn_{int(turn or 0):02d}" + (f"_{tag}" if tag else "") + ".json"
    (folder / name).write_text(json.dumps(response, indent=1, ensure_ascii=False, default=str),
                               encoding="utf-8")


def make_inprocess_transport(args, out_dir):
    """Set the env BEFORE the backend import — the import boots the world.

    load_dotenv() does not override existing env vars, so everything set
    here wins over the dev .env (which says LLM_MODE=anthropic and
    DEBUG_MODE=true — neither belongs in an unattended playtest unless
    asked for).
    """
    import contextlib

    os.environ["LLM_MODE"] = args.llm
    # IQ-8: on a `--from-save` run the save's own seed (`resolve_seed_plan`);
    # it shapes only the world `import backend.main` boots and `/load` replaces.
    os.environ["SOVEREIGN_SEED"] = getattr(args, "env_seed", None) or args.seed
    os.environ["INK_IRON_SAVE_DIR"] = str(out_dir / "saves")
    os.environ["DEBUG_MODE"] = "true" if args.cheats else "false"
    # Ambient leaks that would silently reshape the boot world:
    if THE_DRIVER_SETS_THE_BOARD_ENV:
        # SET, never pop: a popped variable is exactly what `load_dotenv()`
        # fills back in from a repo `.env` during the import below.
        for key, value in BOARD_ENV_NO_OPS:
            os.environ[key] = value
    else:
        os.environ.pop("SOVEREIGN_SCENARIO", None)
        os.environ.pop("SOVEREIGN_SMOKE_START", None)
        os.environ.pop("SOVEREIGN_MAP", None)

    console_log = None if args.verbose else out_dir / "server_console.log"

    from fastapi.testclient import TestClient
    if console_log is not None:
        with console_log.open("w", encoding="utf-8", errors="replace") as fh:
            with contextlib.redirect_stdout(fh):
                import backend.main as backend_main
    else:
        import backend.main as backend_main
    _apply_levers(getattr(args, "lever", None) or [])
    _apply_seams(getattr(args, "seam", None) or [])

    # T0-E (GR-37; the slice's own review fleet found the leak): the errors
    # tally is PROCESS-global, so a second in-process run in one process
    # would report the first run's faults as its own. Reset at the run's
    # start — `errors_tally` is THIS run's measure, and "empty = measured
    # clean" holds per run, not per process.
    import backend.errors as _errors
    _errors.reset_tally()

    tx = Transport(TestClient(backend_main.app), "in-process", console_log)
    # IQ-8: the game-shaping environment AFTER the import — what the engine
    # read, whatever a `.env` did during it.
    tx.board_env = board_env_snapshot()
    # IQ-1 SW-0: the in-process transport can see the whole board. Used for
    # ONE thing — recording every nation's treasury to the jsonl so a GR5
    # economy claim is falsifiable from a digest. Never read for anything
    # the player-facing markdown renders.
    tx.backend_main = backend_main
    return tx


def make_http_transport(args):
    import httpx

    print(f"[driver] WARNING: driving LIVE server {args.http} — its autosave "
          f"and world state WILL be modified.", file=sys.stderr)
    client = httpx.Client(base_url=args.http, timeout=120.0)
    return Transport(client, args.http)


# ═══════════════════════════════════════════════════════════════════════
# Digest
# ═══════════════════════════════════════════════════════════════════════

def _all_purses(transport):
    """Every nation's treasury, or None when the driver has no world.

    IQ-1 SW-0. Omniscient by construction, so the caller records it to the
    jsonl only. Returns None under `--http` (no in-process handle) and on
    any failure, because a measurement instrument that raises is worse than
    one that is silent about a thing it could not see.
    """
    bm = getattr(transport, "backend_main", None)
    if bm is None:
        return None
    try:
        world = getattr(bm, "world", None)
        gold = getattr(world, "nation_gold", None)
        if not isinstance(gold, dict):
            return None
        return dict(gold)
    except Exception:
        return None


def _all_bankruptcies(transport):
    """T0-D (GR-12): {court: consecutive deficit turns} for every court whose
    count stands (`world.nation_bankruptcy_turns`, the mercy rule's own
    counter), or None — omniscient, jsonl only, the purses' contract."""
    bm = getattr(transport, "backend_main", None)
    if bm is None:
        return None
    try:
        counts = getattr(getattr(bm, "world", None), "nation_bankruptcy_turns", None)
        if not isinstance(counts, dict):
            return None
        return {str(k): int(v) for k, v in counts.items() if int(v or 0) > 0}
    except Exception:
        return None


_MARSHAL_STANDING_KEYS = ("trust", "label", "vindication", "pending", "glory", "rank",
                          "jealous_of", "captured")


def _marshal_standing(transport):
    """T0-C (CMDFEEL-14, GR-31): the marshals as the Marshal Management card
    shows them — one dict per marshal of ours, in the overview's order
    (`name`, `trust`, `label`, `vindication`, `pending`, `glory`, `rank`,
    `jealous_of`, `captured`), or None when the read fails. Read off
    `GET /marshal_overview` (a pure read: `build_marshal_overview` drains no
    queue and writes no world field), so it works under `--http` as well as
    in-process. `[]` is a real answer (no marshal of ours stands), None is not."""
    try:
        payload = transport.get("/marshal_overview") or {}
        cards = payload.get("marshals") if isinstance(payload, dict) else None
        if not isinstance(cards, list):
            return None
        rows = []
        for card in cards:
            if not isinstance(card, dict) or not card.get("name"):
                continue
            rows.append({
                "name": str(card.get("name")),
                "trust": int(card.get("trust_value", 0) or 0),
                "label": str(card.get("trust_label") or ""),
                "vindication": int(card.get("vindication_score", 0) or 0),
                "pending": bool(card.get("has_pending_vindication")),
                "glory": int(card.get("glory", 0) or 0),
                "rank": int(card.get("glory_rank", 0) or 0),
                "jealous_of": str(card.get("jealous_of") or ""),
                "captured": bool(card.get("captured")),
            })
        return rows
    except Exception:
        return None


def _vassal_loyalties(transport):
    """IQ-7 R4: the web as the Vassals tab shows it — `[(display, loyalty)]`
    for every satellite of the player, in the tab's own (sorted) order, or
    None when the read fails.

    Read off `GET /diplomatic_ledger` (a pure read: `build_diplomatic_ledger`
    drains no popup queue and writes no world field), so it works under
    `--http` as well as in-process, and it is PLAYER-SIDE data — France's own
    clients' loyalty — so it may go to the markdown, unlike `_all_purses`.
    Nation tags go through the R7 chokepoint; the tab's rows carry the tag.
    `[]` is a real answer ("France holds no client states"), None is not.
    """
    try:
        payload = transport.get("/diplomatic_ledger") or {}
        ledger = payload.get("ledger") if isinstance(payload, dict) else None
        section = (ledger or {}).get("vassals") if isinstance(ledger, dict) else None
        rows = (section or {}).get("rows") if isinstance(section, dict) else None
        if not isinstance(rows, list):
            return None
        from backend.display_names import display_nation
        return [(display_nation(str(row.get("name"))), int(row.get("loyalty", 0) or 0))
                for row in rows
                if isinstance(row, dict) and row.get("name")]
    except Exception:
        return None


class Digest:
    def __init__(self, out_dir, meta):
        self.md_path = out_dir / "digest.md"
        self.jsonl_path = out_dir / "digest.jsonl"
        self.meta_path = out_dir / "meta.json"
        self.meta = meta
        # `update`, never a subscript: the header reads only the five keys
        # every fixture carries (test_fa_slice15b's AST pin).
        if THE_DIGEST_PRINTS_WHAT_THE_DIALOG_SHOWS:
            # SFR-I2: the enemy-phase lines quote the dialog, not the message
            # — a reader tells this digest from an older one by this key.
            self.meta.update(enemy_phase_text="rendered")
        if THE_DIGEST_RECORDS_THE_UNMET_BLOCK:
            # SFR-I4: the dispatch's Unmet Marshals block rides this digest.
            self.meta.update(unmet_block="recorded")
        self.unknown_blockers = []
        self.recent = []
        self._last_provinces = None
        # FA-77 / FA-84: `Answerer.scan` re-runs on drain follow-ups and the
        # strategic processor re-emits a parked decision every turn, so both
        # new surfaces dedupe rather than filter. Created LAZILY by `_seen`
        # so a stub Digest that borrows these methods still works.
        self.counters = {"commands": 0, "popups": 0, "battles": 0, "turns": 0}
        # IQ-8: the action-point meter and the refused-order count. Created
        # here, never by a borrowed method, so a stub Digest keeps its four
        # counters exactly.
        self.ap_meter = None
        if THE_HARNESS_COUNTS_ACTION_POINTS:
            self.counters.update({"ap_available": 0, "ap_spent": 0,
                                  "cmd_refused": 0})
            self.ap_meter = ActionPointMeter()
        # SF-CL-1: the forecast ledger (prediction beside commitment).
        self.forecast = ForecastLedger(self) if THE_DIGEST_KEEPS_THE_FORECAST else None
        header = (f"# Playtest digest — {meta['name']}\n\n"
                  f"seed `{meta['seed']}` · llm `{meta['llm']}` · "
                  f"transport {meta['transport']} · policy "
                  f"`{json.dumps(meta['policy'])}`\n")
        # IQ-8: kept so `provenance` can splice the played-on lines under it.
        self.header_text = header
        self.md_path.write_text(header, encoding="utf-8")
        self.jsonl_path.write_text("", encoding="utf-8")
        self._write_meta()

    def _write_meta(self):
        # IQ-6 N1 (c): the per-type tally of every diplomatic row the run's
        # dispatches carried, so a memo counts from data instead of grepping.
        # Present (possibly `{}`) whenever the lever is up, so "measured zero"
        # is distinguishable from "not measured"; ABSENT with the lever down,
        # so that meta.json is the pre-IQ-6 file byte for byte.
        extra = {}
        if THE_DIGEST_READS_THE_WHOLE_DISPATCH:
            extra["dispatch_type_counts"] = dict(
                sorted(_dispatch_type_counts(self).items()))
        meter = getattr(self, "ap_meter", None)
        if meter is not None:
            self.counters.update(meter.snapshot())
        self.meta_path.write_text(
            json.dumps(self.meta | {"counters": self.counters,
                                    "unknown_blockers": self.unknown_blockers}
                       | extra,
                       indent=2),
            encoding="utf-8")

    def _md(self, line):
        with self.md_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def provenance(self, lines):
        """IQ-8: splice what the run PLAYED, and on what, under the header.

        Written once the boot has resolved (the header itself is written before
        the backend exists). Markdown only — never the jsonl, which must stay
        byte-identical across hash seeds and between a flagless `--from-save`
        and the same load with `--seed <the save's seed>`."""
        if not lines:
            return
        block = "".join(f"- {line}\n" for line in lines)
        text = self.md_path.read_text(encoding="utf-8")
        header = getattr(self, "header_text", None)
        if header and text.startswith(header):
            text = header + block + text[len(header):]
        else:
            text = text + block
        self.md_path.write_text(text, encoding="utf-8")

    def record(self, kind, **fields):
        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": kind} | fields, default=str) + "\n")

    def turn_header(self, turn, label):
        self.counters["turns"] += 1
        # ⚠ The two new dedupe sets are PER TURN, and this is where they are
        # cleared. The hazard they exist for is intra-turn: `Answerer.scan`
        # re-runs on every drain follow-up, and the strategic processor
        # re-emits a parked decision. Keeping them for the whole run instead
        # was measured to drop 8 of 11 ORDER rows on a ten-turn hold — the
        # digest could not tell a standing order that ran for ten turns from
        # one that stopped after two, which is the blindness FA-77 was filed
        # to close. Reset by NAME, not by rebinding, so a stub Digest that
        # borrows this method and never created them is unaffected.
        # `_seen_log_rows` is deliberately NOT in this list: it is keyed on
        # the log BLOCK's own turn number, so it dedupes a re-read block
        # across the whole run while still letting a genuinely new beat in an
        # old block through. Clearing it per turn would reprint the entire
        # visible log every turn.
        for _dedupe in ("_seen_order_rows", "_seen_rail_types"):
            self.__dict__.pop(_dedupe, None)
        self._md(f"\n## Turn {turn}" + (f" — {label}" if label else ""))
        self.record("turn", turn=turn, label=label)

    def command(self, text, response):
        self.counters["commands"] += 1
        # IQ-8: a refused order, as the jsonl records it (`success is False`).
        # Keyed on the counter's presence, so a stub that borrows this method
        # is untouched.
        if response.get("success") is False and "cmd_refused" in self.counters:
            self.counters["cmd_refused"] += 1
        ok = "✓" if response.get("success", True) else "✗"
        # FA-39: WHICH PARSER answered. Nine archived runs used the live
        # parser and issued 334 commands between them, and no digest can say
        # how many the model actually parsed — `flagship-live` and
        # `flagship-mock` are byte-identical for their whole shared length.
        # The mode is only printed when it is NOT mock, so a mock run's
        # digest is unchanged line for line.
        mode = response.get("parse_mode")
        confidence = response.get("parse_confidence")
        mark = ""
        if mode and mode != "mock":
            self.counters["live_parses"] = self.counters.get("live_parses", 0) + 1
            mark = f" [{mode}"
            if isinstance(confidence, (int, float)):
                # S14E-X100: the wire carries a whole percent (62); the mark
                # keeps its 0.62 form.
                mark += f" {confidence / 100:.2f}"
            mark += "]"
        self._md(f"- CMD `{text}` → {ok}{mark} "
                 f"{first_line(response.get('message'))}")
        _assault_result = continuation_line(response.get("message"))
        if _assault_result:
            self._md(f"  - ↳ {first_line(_assault_result)}")
        if response.get("capture_refused_recovering"):
            # FA-9 review round (L1-3): the walk-in that annexed nothing.
            self._md("  - ↳ walked in and annexed nothing — the corps is still "
                     "rallying from the rout (FA-9)")
        # SF-R (Step 8): a live parse that failed is said once per session
        # (`parser_notice`) — the OP-LIVE arm's reader must tell "no line
        # needed the model" from "the model was never reached".
        _notice = (response.get("parser_notice")
                   if THE_DIGEST_RECORDS_THE_LIVE_PARSER else None)
        self.record("command", text=text, success=response.get("success"),
                    parse_mode=mode, parse_confidence=confidence,
                    message=first_line(response.get("message"), 400),
                    **({"result": _assault_result} if _assault_result else {}),
                    **({"parser_notice": _notice} if _notice else {}))

    def battle(self, report):
        self.counters["battles"] += 1
        summary = report.get("casualty_summary") if isinstance(report, dict) else None
        if isinstance(summary, dict) and summary.get("attacker_name"):
            # FA-S17-10 (Phase 4): the game sets `attacker_casualties_scope`
            # = "own corps" whenever the report's figure is the LEAD's corps
            # and the prose names the whole army (PT-D5's two-figures-one-label
            # rule). The digest printed the number and dropped the label, so a
            # reader comparing the two surfaces saw a contradiction the game
            # does not have — 14 of 14 compared pairs in the Phase-3 evidence.
            # The row is NARROWED to this line.
            _atk_scope = str(summary.get("attacker_casualties_scope") or "")
            # IQ-5 / PR-X2: the defender mirror. A reinforced DEFENDER's
            # figure is his lead corps' share too, and the digest printed it
            # bare — the harness was blind to the very case (FA-S17-1's) the
            # FA-D29 ruling was about. The game leaves the key "" for a side
            # that fought alone, so a solo line is byte-identical.
            _def_scope = str(summary.get("defender_casualties_scope") or "")
            _atk_lost = (f"{summary.get('attacker_casualties', '?')}"
                         + (f", {_atk_scope}" if _atk_scope else ""))
            _def_lost = (f"{summary.get('defender_casualties', '?')}"
                         + (f", {_def_scope}" if _def_scope else ""))
            head = (f"{summary['attacker_name']} (lost "
                    f"{_atk_lost}) vs "
                    f"{summary.get('defender_name', '?')} (lost "
                    f"{_def_lost})")
            observation = first_line(dig(report, "observation"), 120)
            if observation:
                head += f" — {observation}"
            # IQ-5 / PR-X3 (FA-D23): trust's price, named where it was paid.
            # Read off the report itself (never `dig`, which would wander
            # into nested payloads), whitespace-flattened so a note naming
            # several men stays on the one digest line. Absent → unchanged.
            _trust_note = report.get("trust_note")
            if isinstance(_trust_note, str) and _trust_note.strip():
                head += f" — {' '.join(_trust_note.split())}"
            # EG-X5 (SF-RR4): the works a field win took, as the report
            # (and the client) names them.
            _capture_note = report.get("capture_note")
            if isinstance(_capture_note, str) and _capture_note.strip():
                head += f" — {' '.join(_capture_note.split())}"
            # SR-7d DC-3b: the report's doctrine lines and morale line ride the
            # digest (T10's census reads them; a doctrine moment the digest
            # cannot show is the IGR-B trap one instrument over).
            if THE_DIGEST_PRINTS_THE_DOCTRINE:
                for _dl in (report.get("doctrine_lines") or []):
                    if isinstance(_dl, str) and _dl.strip():
                        head += f" — {' '.join(_dl.split())}"
                _ml = report.get("morale_line")
                if isinstance(_ml, str) and _ml.strip():
                    head += f" — {' '.join(_ml.split())}"
                for _dr in (report.get("doctrine_rows") or []):
                    if isinstance(_dr, str) and _dr.strip():
                        head += f" — {' '.join(_dr.split())}"
        else:
            head = (first_line(dig(report, "headline", "summary", "outcome",
                                   "observation", "message"))
                    or "battle report captured")
        self._md(f"  - ⚔ {head}")
        # SF-M (Sept 29, 2026): the marshal's own post-battle line, so the
        # instrument can read "no marshal repeats a victory line within his
        # last three wins" (drama C3) off the archive. Absent -> unchanged.
        _voice = report.get("marshal_voice") if isinstance(report, dict) else None
        # SF-MD-1 (Oct 2, 2026): the enemy commander's line rides the same
        # record, so the per-marshal repeat census reads both mouths.
        _enemy_voice = report.get("enemy_voice") if isinstance(report, dict) else None
        _extra = {}
        if _voice:
            _extra["voice"] = _voice
        if _enemy_voice:
            _extra["enemy_voice"] = _enemy_voice
        self.record("battle", headline=head, **_extra)

    def popup(self, key, summary, answer):
        self.counters["popups"] += 1
        # Signature trail for drain()'s cycle guard — every answered
        # surface passes through here, so this is the one honest place
        # to notice that the run is going in circles.
        #
        # The signature MUST include the summary: every dialogue family
        # shares the key `diplomatic_dialogue`, so (key, answer) alone
        # read "decline an incoming proposal, then decline a settlement
        # offer" as a loop and stopped a chain that was making progress.
        # And a surface that was NOT answered is not evidence of
        # anything — only real answers count.
        # A skipped stale passthrough is likewise not an answer — it is the
        # guard WORKING. Counting it re-created the false cycle the same
        # review had just removed (measured: 4 spurious `ANSWER CYCLE`
        # blockers on an 18-turn propose run whose turns all ended clean).
        if (str(answer) not in ("(left standing)", "display-only",
                                "(no options)")
                and not str(answer).startswith("(stale passthrough")):
            self.recent.append((str(key), str(summary), str(answer)))
        self._md(f"  - POPUP {key}: {summary} → {answer}")
        self.record("popup", key=key, summary=summary, answer=answer)

    def discount_answer(self, key, summary, answer):
        """Retract an answer from the cycle-guard trail — it did not happen.

        FA-10/FA-74. `popup()` records the signature BEFORE the POST,
        because the digest line must read in order (the answer, then the
        `↳ refused` note under it). When the backend refuses the answer as
        STALE, that attempt never reached the executor: the dialogue is
        re-offered once, and without this the legitimate retry would answer
        the same surface with the same word twice in one chain — which is
        precisely what `drain()`'s guard calls an ANSWER CYCLE. It would
        stop the chain and leave every other blocker standing.

        The LINE stays in the digest (WO slice 5's rule: a wedge must be
        legible). Only the signature is withdrawn.
        """
        sig = (str(key), str(summary), str(answer))
        if sig in self.recent:
            self.recent.remove(sig)

    def note(self, text):
        self._md(f"  - {text}")
        self.record("note", text=text)

    def envoy_state(self, lapsed, pending, count):
        """FA-75 (A-half): what LAPSED unanswered and which envoys WAIT — both
        were on `GET /dispatch` all along (`lapsed_offers`,
        `pending_envoys`), fetched every turn and printed nowhere. Measured:
        16 of 38 mailbox item-turns were unreachable to the driver, Britain's
        settlement offer standing ten consecutive turns unseen."""
        lapsed = [r for r in (lapsed or []) if isinstance(r, dict)]
        pending = [r for r in (pending or []) if isinstance(r, dict)]
        if lapsed:
            self._md("- LAPSED " + " · ".join(
                (str(r.get("line") or "a letter of the record") if r.get("is_moment")
                 else f"{r.get('nation', '?')} {r.get('proposal_type', '?')}")
                for r in lapsed))
        if pending:
            self._md(f"- ENVOYS WAITING {int(count or len(pending))} · " + " · ".join(
                f"{r.get('nation', '?')} {r.get('proposal_type', '?')}"
                + (f" ({str(r.get('status')).lower()})" if r.get('status') else "")
                for r in pending))
        if lapsed or pending:
            self.record("envoys", lapsed=lapsed, pending=pending)

    def ratified(self, summary):
        """FA-90 (i): WHAT was signed — `peace_ratification_summary` is
        stamped on the response by `_include_peace_ratification_summary` and
        was read by nothing in the driver."""
        text = (summary.get("summary") or summary.get("text") or summary.get("message")
                if isinstance(summary, dict) else summary)
        if not text and isinstance(summary, dict):
            # Review round (L2-10): `build_peace_ratification_summary` writes
            # target_nation / new_state / war_outcome / territory_gained /
            # gold_received, never a prose key — compose, do not dump JSON.
            bits = [str(summary.get("target_nation") or "?"),
                    str(summary.get("new_state") or "")]
            if summary.get("war_outcome"):
                bits.append(str(summary["war_outcome"]))
            if summary.get("territory_gained"):
                bits.append(f"gained {summary['territory_gained']}")
            if summary.get("gold_received"):
                bits.append(f"gold {summary['gold_received']}")
            text = " · ".join(b for b in bits if b)
        text = first_line(text, 300) if text else json.dumps(summary, default=str)[:300]
        self._md(f"  - RATIFIED {text}")
        self.record("ratified", summary=summary)

    def settlement_terms(self, dialogue):
        """SF-AGD-1: the terms a settlement table STATES — every clause line
        the player reads (its type, the client a carve erects and the
        provinces it takes, the gold) — so an arm can read that a carve
        stated its terms before it was signed. Display only."""
        if not THE_DIGEST_STATES_THE_TERMS or not isinstance(dialogue, dict):
            return
        terms = dialogue.get("settlement_terms") or dialogue.get("terms") or []
        if isinstance(terms, dict):
            terms = (terms.get("demands") or []) + (terms.get("sweeteners") or [])
        rows = []
        for term in terms if isinstance(terms, list) else []:
            if not isinstance(term, dict):
                continue
            rows.append({k: term.get(k) for k in (
                "type", "from", "to", "tag", "client_display_name", "provinces",
                "region", "amount", "turns") if term.get(k) is not None})
        if not rows:
            return
        carves = [r for r in rows if r.get("type") == "create_client"]
        line = ", ".join(
            (f"{r.get('client_display_name') or r.get('tag')} from "
             f"{r.get('from')} ({'/'.join(r.get('provinces') or [])})")
            if r.get("type") == "create_client" else str(r.get("type"))
            for r in rows)
        self._md(f"  - TERMS ({dialogue.get('type') or '?'} "
                 f"{dialogue.get('dialogue_mode') or ''}): {line[:280]}")
        self.record("settlement_terms", dialogue_type=dialogue.get("type"),
                    dialogue_mode=dialogue.get("dialogue_mode"), terms=rows,
                    carves=carves)

    def proposal_terms(self, dialogue):
        """T0-I DIP-3 (the November 6, 2026 review): the terms an INCOMING
        AI proposal states — the clause lines the player reads (the popup's
        own `clauses`, written by `mailbox_payloads.
        build_pending_envoy_popup_from_terms`; never a second rendering) —
        so proportionality can be audited from a run. The settlement table
        has `settlement_terms`; this is its sibling for the envoy's letter.
        Display only; the same lever governs both."""
        if not THE_DIGEST_STATES_THE_TERMS or not isinstance(dialogue, dict):
            return
        # The incoming-proposal shape (the bare-shape discriminator the
        # answer arm uses): a proposer and a proposal type. Settlement
        # dialogues keep their own TERMS row.
        if not dialogue.get("from_nation") or not dialogue.get("proposal_type"):
            return
        clauses = dialogue.get("clauses")
        rows = [first_line(str(c), 120) for c in (clauses or [])
                if str(c).strip()] if isinstance(clauses, list) else []
        if not rows:
            return
        who = str(dialogue.get("from_nation"))
        ptype = str(dialogue.get("proposal_type"))
        self._md(("  - TERMS (incoming " + ptype + " from " + who + "): "
                  + " · ".join(rows))[:300])
        self.record("proposal_terms", from_nation=who, proposal_type=ptype,
                    clauses=rows,
                    is_counter_offer=bool(dialogue.get("is_counter_offer")),
                    is_ultimatum=bool(dialogue.get("is_ultimatum")))

    def loyalty_tick(self, response):
        """Step 5's exit (vassals C2's instrument correction): every
        `vassal_loyalty` event on the end-turn response, as a `loyalty` row —
        the satellite, its lord, the loyalty the tick started from, where it
        ended and the applied delta. Records only (no digest.md line). An
        event is emitted only when the tick moved loyalty by 2 or more (VS-1),
        so a quiet satellite has no row — and the reader falls back to its
        band."""
        if not THE_DIGEST_READS_THE_LOYALTY_TICK or not isinstance(response, dict):
            return
        for event in response.get("events") or []:
            if not isinstance(event, dict) or event.get("type") != "vassal_loyalty":
                continue
            self.record("loyalty", vassal=event.get("vassal"), lord=event.get("lord"),
                        old=event.get("old_loyalty"), new=event.get("new_loyalty"),
                        delta=event.get("delta"))

    def school_step(self, step):
        """FA-89: the School's step, from the backend's display-only
        `tutorial_step` key — a SECOND, approximate source by construction
        (the overlay's advance predicates are GDScript functions over
        cross-response latches the backend does not have), so the line says so."""
        if not isinstance(step, dict):
            return
        self._md(f"- SCHOOL step {step.get('step', '?')} ({step.get('title', step.get('id', '?'))})"
                 + (" — approximate" if step.get("approximate") else ""))
        self.record("school", **{k: step.get(k) for k in ("step", "id", "title")})

    def enemy_phase(self, actions, phase=None):
        """FA-N79 / FA-N86: what the enemy did, INCLUDING what we could not see.

        `phase` is the raw `enemy_phase` payload. It is optional so the
        existing call shape (and every stub Digest in the test files) keeps
        working, but without it the digest is silent on exactly the turns the
        fog is thickest.

        Measured on a 40-turn ambient board before this: 1,185 raw enemy
        actions, 93 of them visible (7.8%), a fog sentence available on 40 of
        40 turns and printed on 0 — and on 12 of those turns `actions` is
        EMPTY, so the whole block was skipped and the digest said nothing at
        all about the enemy phase. Two of the archived propose arm's silent
        turns are turns on which Britain took a province.
        """
        fog = fog_sentences(phase)
        if not actions:
            # ⚠ The arm the old early return threw away. A turn where nothing
            # was visible is not a turn where nothing happened.
            if fog:
                self._md(f"- enemy phase: nothing visible — {fog[0]}")
                for extra in fog[1:MAX_FOG_ROWS]:
                    self._md(f"  - fogged: {extra}")
                # No silent caps. Measured 9-10 hidden courts on a fogged
                # turn against a cap of 4, so the markdown was dropping five
                # of them without saying so — and the count lived only in the
                # jsonl, which `--archive` does not copy.
                if len(fog) > MAX_FOG_ROWS:
                    self._md(f"  - fogged: +{len(fog) - MAX_FOG_ROWS} more "
                             f"court(s) not listed")
                # ⚠ ONE schema for this kind, both arms. The first cut wrote
                # `actions=0` here and `actions=[...]` on the visible arm, so
                # `kind == "enemy_phase"` was polymorphic and any consumer
                # doing `len(rec["actions"])` crashed or read a different
                # quantity depending on the weather.
                self.record("enemy_phase", count=0, attacks=0, captures=0,
                            verbs={}, actions=[], fogged=len(fog),
                            **({"unrendered": ["message"]}
                               if THE_DIGEST_PRINTS_WHAT_THE_DIALOG_SHOWS else {}))
            return
        # The verb lives at row["ai_action"]["action"] (turn_manager.py:964
        # builds it, and _build_visible_enemy_phase FOG-FILTERS, collapses
        # move chains and recomputes action_count — an older comment here
        # said it "only strips new_state", which was never true).
        # PC15-H tried to fix the "0 attacks" under-read by reading
        # row["action"] — but that key does not exist, so the counter
        # stayed 0 on EVERY run, including the ones that concluded things
        # about how often the AI attacks. Read the real key, keep the old
        # ones as fallbacks.
        attacks = [a for a in actions if "attack" in _verb(a)]
        shown = THE_DIGEST_PRINTS_WHAT_THE_DIALOG_SHOWS
        if shown:
            # SFR-I2: the dialog's own line for each attack.
            lines = [rendered_enemy_line(a) for a in attacks[:4]]
        else:
            # FA-87: `salient_line`, not `first_line` — the engine prepends
            # tactical annotations (`[Shield] …`, `[Combat] …`, `[!] …`) and
            # a `'=' * 40` banner to the prose, and those won the slot on
            # every row that carried one.
            lines = [salient_line(a.get("message") or a.get("action")
                                  or a.get("action_type"), 120)
                     for a in attacks[:4]]
        summary = f"enemy phase: {len(actions)} actions, {len(attacks)} attacks"
        if fog:
            summary += f" — {fog[0]}"
        if lines:
            summary += " — " + " · ".join(lines)
        self._md(f"- {summary}")

        # Aug-16 win-campaign: the digest showed ONLY attack lines, so a
        # province changing hands in the enemy phase was invisible. The
        # single most consequential event of that campaign — the ALLY,
        # Bavaria, taking Vienna and four more Austrian provinces while
        # France destroyed the field army — never appeared in any digest.
        # Surface conquest explicitly; keep it player-visible text only.
        if shown:
            # SFR-I2: a capture is what the dialog renders as one — the move
            # that takes a province, the conquest, the garrison destroyed,
            # the field battle that took the ground — read off the events,
            # captioned with the dialog's own lines.
            taken = [a for a in actions if rendered_capture_lines(a)]
            for act in taken[:6]:
                head = rendered_enemy_line(act)
                rest = [line for line in rendered_capture_lines(act) if line != head]
                self._md(f"  - 🏴 {_court_name(act.get('nation')) or '?'}: {head}"
                         + (f" — {' · '.join(rest)}" if rest else ""))
        else:
            needles = ("captur", "has fallen", "falls to", "taken by", "seized")
            taken = [a for a in actions
                     if any(w in str(a.get("message") or "").lower()
                            for w in needles)]
            for act in taken[:6]:
                # FA-87: the detector greps the WHOLE message and then printed
                # its FIRST line, so a real conquest was captioned with the
                # annotation above it — measured in the archive, `🏴 Austria:
                # ========================================` and `🏴 Austria:
                # [Shield] Massena is at his best with his back to the wall!`.
                self._md(f"  - 🏴 {act.get('nation', '?')}: "
                         f"{matching_line(act.get('message'), needles, 150)}")

        # WO-H2: an enemy-phase attack that resolved combat carries the full
        # battle_report on its own row (the fog filter strips only
        # `new_state`) — the driver counted none of them, so the `battles`
        # counter read 0 for campaigns the world logged a dozen battles in.
        for act in actions:
            if isinstance(act.get("battle_report"), dict):
                self.battle(act["battle_report"])

        verbs = {}
        for act in actions:
            verb = _verb(act) or "?"
            verbs[verb] = verbs.get(verb, 0) + 1
        if verbs:
            self._md("  - verbs: " + ", ".join(
                f"{v}×{n}" for v, n in sorted(verbs.items(),
                                              key=lambda kv: -kv[1])))
        # Full fidelity to the jsonl — the query surface should never be
        # thinner than the markdown.
        #
        # FA-87: it WAS thinner, in the exact way that comment forbids. The
        # message was stored as `first_line(..., 200)`, so the jsonl held the
        # bombardment banner or the tactical annotation and nothing else —
        # and a capture clause that sits later in the same line was cut off.
        # Measured while building this row: a probe scanning the jsonl for
        # capture prose found ONE of the three the markdown had flagged.
        # This is a machine surface; store the message.
        #
        # SFR-I2: beside it, the line the dialog shows (`shown`), and the
        # record names the field the player never sees (`unrendered`).
        rendered = {"unrendered": ["message"]} if shown else {}
        self.record("enemy_phase", count=len(actions), attacks=len(attacks),
                    captures=len(taken), verbs=verbs, fogged=len(fog),
                    actions=[{"nation": a.get("nation"),
                              "action": _verb(a),
                              "marshal": (a.get("ai_action") or {}).get("marshal")
                              if isinstance(a.get("ai_action"), dict) else None,
                              "message": a.get("message"),
                              **({"shown": rendered_enemy_line(a)} if shown else {})}
                             for a in actions],
                    **rendered)

    def autonomous_attacks(self, rows):
        """WO-H2: autonomous jealousy attacks ship on the end-turn result's
        `jealousy_attacks` key (turn_manager.py:405 — each row is the full
        executor result, new_state stripped, battle_report nested). The
        driver never read it, so the Pacifist arm's centrepiece — 11
        autonomous attacks, 12 battles — was structurally invisible to its
        own digest."""
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            head = first_line(row.get("message"), 160)
            self._md(f"  - ⚡ AUTONOMOUS: {head or 'jealousy attack'}")
            self.record("autonomous_attack", message=head,
                        success=row.get("success"))
            if isinstance(row.get("battle_report"), dict):
                self.battle(row["battle_report"])

    def envoy_answer(self, row, choice, outcome):
        """WO-H slice 1 item 5: one letter-book row answered (or refused)
        through POST /mailbox/respond — explicit and counted, instead of
        silently lapsing at end turn."""
        self.counters["popups"] += 1
        summary = (f"{row.get('from_nation', '?')}: "
                   f"{row.get('proposal_type_display') or row.get('proposal_type', '?')}")
        self._md(f"  - LETTER {summary} → {choice}{outcome}")
        # T0-I DIP-3: the letter-book row carries the popup's own `clauses`
        # (envoy_digest._digest_row) — recorded so the jsonl states the
        # terms the letter asked, not just the type that was answered.
        clauses = row.get("clauses")
        self.record("envoy_digest_answer", mailbox_id=row.get("mailbox_id"),
                    from_nation=row.get("from_nation"),
                    proposal_type=row.get("proposal_type"),
                    choice=choice, outcome=outcome.strip() or "answered",
                    clauses=[first_line(str(c), 120) for c in clauses
                             if str(c).strip()]
                    if isinstance(clauses, list) else None)

    # FA-37: the signed Net components, in the order the ledger states them.
    # `net` alone answers "is France solvent"; it cannot answer WHY, which is
    # the only question an economy evaluation asks. Every archived digest had
    # to be re-derived with a bespoke probe to learn that Contributions fired
    # when Paget stood on Normandy, or that the restless-interior term flipped
    # Net negative. The keys are `GET /ledger`'s own — measured against a live
    # payload, not guessed.
    NET_COMPONENTS = NET_COMPONENTS
    MAX_RAIL_ROWS = MAX_RAIL_ROWS
    MAX_FOG_ROWS = MAX_FOG_ROWS


    def order_progress(self, reports):
        """FA-77: what a STANDING ORDER did this turn.

        `strategic_reports` rides the end-turn response and no digest surface
        carried it, so a stall, a reroute, a silent lost turn and an "Order
        cancelled" were all equally invisible. Measured on a 12-turn scripted
        march: 8 report rows, 0 digested — and one of them was a marshal who
        never left his province for eleven turns while the DISPATCH went on
        listing him where he started.

        ⚠ DEDUPE, do not filter. The statuses that actually occur are
        `active`, `continues` and `completed`, and `continues` is 5 of 8 —
        filtering to a "named interesting set" would delete the march
        narrative this exists to recover. Slices 2/3 also emit a `retired`
        row per parked decision per turn and `Answerer.scan` re-runs on
        follow-ups, so the same row can arrive twice.
        """
        if not isinstance(reports, list):
            return
        for report in reports:
            if not isinstance(report, dict):
                continue
            marshal = str(report.get("marshal") or "?")
            status = str(report.get("order_status") or "")
            message = first_line(report.get("message"), 150)
            if not status and not message:
                continue
            key = (marshal, status, message)
            if key in _seen(self, "_seen_order_rows"):
                continue
            _seen(self, "_seen_order_rows").add(key)
            label = f"[{status}]" if status else ""
            self._md(f"- ORDER {marshal} {label}: {message}".replace("  ", " "))
            self.record("order_progress", marshal=marshal,
                        order_status=status, message=message)

    def trial_lines(self, events):
        """Row IC, Session 2b: how a marshal's task to prove himself went —
        he pressed on (a roll), it ended and how he did, or an old save's man
        was settled on loading. These ride the turn's events (`tactical_events`,
        type `marshal_trial`), told once by the game; no order row carries
        them, so without this a digest showed a task given and never its end."""
        if not isinstance(events, list):
            return
        for event in events:
            if not isinstance(event, dict) or event.get("type") != "marshal_trial":
                continue
            # (400: a roll's line runs to about 250 characters, and the cut
            # dropped "… in 3 turns at most." — the review)
            message = first_line(event.get("message"), 400)
            if not message:
                continue
            marshal = str(event.get("marshal") or "?")
            phase = str(event.get("phase") or "")
            self._md(f"- TASK {marshal} [{phase}]: {message}")
            self.record("trial", marshal=marshal, phase=phase,
                        band=str(event.get("band") or ""), message=message)

    def campaign_log(self, events, turn=None):
        """FA-84: the AI-vs-AI beats no other surface carries.

        "Did an AI war open, did a coalition form or dissolve" could not be
        answered from any archived arm. The rail is player-addressed and
        capped; these rows are the third parties' own story. Types the rail
        already prints are skipped so the digest does not say it twice.
        """
        if not isinstance(events, list):
            return
        for event in events:
            if not isinstance(event, dict):
                continue
            etype = str(event.get("type") or "")
            # S14C-X3: the letters of the record (and a moment's lapse) are
            # read too — `offer_lapsed` for any other letter stays unprinted,
            # so every archived digest is unchanged.
            is_moment_row = (etype in MOMENT_LOG_TYPES
                             or (etype == "offer_lapsed"
                                 and str(event.get("proposal_type") or "") == "moment_letter"))
            if ((etype not in AI_AI_LOG_TYPES and not is_moment_row)
                    or etype in _seen(self, "_seen_rail_types")):
                continue
            text = first_line(event.get("display") or event.get("text"), 150)
            if not text:
                continue
            key = (turn, etype, text)
            if key in _seen(self, "_seen_log_rows"):
                continue
            _seen(self, "_seen_log_rows").add(key)
            self._md(f"  - LOG {etype}: {text}")
            self.record("campaign_log", dtype=etype, text=text, log_turn=turn)

    def observe_spend(self, economy):
        """Review round: keep the HIGH-WATER MARK of the turn's tally.

        `/command` auto-ends the turn when the last action point is spent,
        and `_advance_turn_internal` clears `gold_spent_this_turn` — so a
        single read taken before `end turn` misses a purchase made with the
        last AP. Reading after each command and keeping the max closes every
        case except the auto-advance itself, which is stated at the call site.
        """
        if not isinstance(economy, dict):
            return
        spent = int(economy.get("spent", 0) or 0)
        if spent > int(getattr(self, "_turn_spend_peak", 0) or 0):
            self._turn_spend_peak = spent
            self._turn_spend_treasury = int(economy.get("treasury", 0) or 0)

    def applied_bill(self, response):
        """SF-V7: record what the end turn BILLED — the `turn_end` event both
        end-turn producers stamp (`executor.py` auto-advance, `meta_executor`
        end turn) — once per ended turn. Lazily-created state only (FA slice
        15: a method the driver calls must survive a stub Digest)."""
        if not THE_DIGEST_RECORDS_THE_APPLIED_BILL or not isinstance(response, dict):
            return
        seen = getattr(self, "_applied_bill_turns", None)
        if seen is None:
            seen = set()
            self._applied_bill_turns = seen
        for event in (response.get("events") or []):
            if not isinstance(event, dict) or event.get("type") != "turn_end":
                continue
            turn = int(event.get("old_turn", 0) or 0)
            if turn in seen:
                continue
            seen.add(turn)
            # `materiel` is the Butcher's Bill paid INSIDE this end turn — the
            # enemy phase's battles, fought before the income phase drew the
            # bill (the window opens at the end turn's start, meta_executor
            # PT-C4). A battle there moves the chest and the campaign's dead
            # (the pensions term) after the quote was read, so a reader can
            # tell that explained gap from a forecast that lied.
            self.record("applied_bill", turn=turn,
                        charges=int(event.get("state_charges", 0) or 0),
                        laws=int(event.get("laws", 0) or 0),
                        materiel=int(event.get("materiel", 0) or 0))

    def chest_window(self, response, before, after):
        """EA-2: the chest measured across one end turn against the Net the
        accounts applied (see THE_DIGEST_MEASURES_THE_CHEST). `before` and
        `after` are the driver's own reads around the POST that ended the
        turn; the turn_end event says where the engine opened its window
        (`treasury - net`), so a purchase made with the last action point —
        the command that auto-ends the turn — is the window's one-shot."""
        if (not THE_DIGEST_MEASURES_THE_CHEST or before is None or after is None
                or not isinstance(response, dict)):
            return
        event = next((e for e in (response.get("events") or [])
                      if isinstance(e, dict) and e.get("type") == "turn_end"), None)
        if event is None:
            return
        morning = response.get("morning_dispatch")
        situation = (morning.get("situation") if isinstance(morning, dict) else None) or {}
        applied = situation.get("treasury_delta")
        materiel = int(event.get("materiel", 0) or 0)
        opened = int(event.get("treasury", 0) or 0) - int(event.get("net", 0) or 0)
        one_shots = opened - int(before)
        measured = int(after) - int(before)
        # T0-I ECON-1 (the November 6, 2026 review): a treaty lump paid at
        # the rollover is NAMED by the end turn's own popups — the
        # ratification summary rides the response (top level, or on the
        # `proposal_result` the drain will print: "Russia has accepted our
        # Peace Treaty!" with the 1,000g indemnity France had offered) —
        # and used to read as an off-the-books flow. A named lump is on the
        # books; the residue line is for flows nothing named.
        treaty = rollover_treaty_lump(response)
        off = (measured - one_shots + materiel - treaty - int(applied)
               ) if applied is not None else None
        self.record("chest_window", turn=int(event.get("old_turn", 0) or 0),
                    before=int(before), after=int(after), measured=measured,
                    one_shots=one_shots, materiel=materiel,
                    treaty_lump=treaty,
                    applied_net=int(applied) if applied is not None else None,
                    off_books=off)
        if off:
            self._md(f"  - ⚠ OFF THE BOOKS {off:+,}g — the chest moved {measured:+,} across the "
                     f"end turn; the accounts applied {int(applied):+,} (Butcher's Bill "
                     f"{materiel:,}, the window's one-shots {one_shots:+,}"
                     + (f", the treaty's lump {treaty:+,}" if treaty else "")
                     + ")")

    def wars(self, turn, enemies):
        """SFR-I5: the courts at war with France as the turn ends (jsonl)."""
        if THE_DIGEST_RECORDS_FRANCES_WARS and enemies is not None:
            self.record("wars", turn=int(turn), enemies=list(enemies))

    def precondition(self, text, spec, failures):
        """SFR-I6: a script line's precondition, read before it is typed."""
        row = str((spec or {}).get("row", "?"))
        self.record("precondition", text=text, row=row,
                    held=(None if failures is None else not failures),
                    failures=list(failures or []))
        if failures:
            self.note(f"⚠ SCRIPT PRECONDITION — `{text}` ({row}): "
                      f"{'; '.join(failures)} — its reply is NOT evidence for {row}")
            failed = self.meta.setdefault("script_preconditions_failed", [])
            if row not in failed:
                failed.append(row)
            self.meta["script_precondition_failed"] = True

    def observe_end_turn_spend(self, response):
        """⚠ REVIEW-ROUND SYNTHESIS: close the auto-advance hole rather than
        restate it.

        `/command` auto-ends the turn when the last action point is spent and
        `_advance_turn_internal` clears the tally inside that same call, so a
        purchase made with the last AP was invisible to every /ledger read. The
        first fix called that "a stated limit — the figure is in the end-turn
        banner the digest already prints", and THAT WAS FALSE: `Digest.command`
        prints `first_line(message)` only, and the banner is on a later line —
        measured, the archived spender digest contains ZERO occurrences of
        `| Spent:`. So the figure was recoverable from no archive at all.

        It does not need to be. Both end-turn producers already stamp a
        STRUCTURED `spent` on the `turn_end` event (`executor.py` and
        `meta_executor.py`), which rides the response. Read that.
        """
        if not isinstance(response, dict):
            return
        for event in (response.get("events") or []):
            if not isinstance(event, dict) or event.get("type") != "turn_end":
                continue
            spent = int(event.get("spent", 0) or 0)
            if spent > int(getattr(self, "_turn_spend_peak", 0) or 0):
                self._turn_spend_peak = spent
                self._turn_spend_treasury = int(event.get("treasury", 0) or 0)

    def turn_spend(self, economy):
        """IQ1-2 (5): what THIS turn's orders cost, read before the turn
        ends and the engine clears the tally. Prints only when the player
        actually bought something, so a passive arm is unchanged."""
        # ⚠ NO self-call to `observe_spend`. A stub Digest BORROWS single
        # methods (the module comment above records it), so one borrowed method
        # calling another breaks from a distance — which this slice's own pin
        # caught immediately. The peak update is inlined instead.
        if isinstance(economy, dict):
            _last = int(economy.get("spent", 0) or 0)
            if _last > int(getattr(self, "_turn_spend_peak", 0) or 0):
                self._turn_spend_peak = _last
                self._turn_spend_treasury = int(economy.get("treasury", 0) or 0)
        spent = int(getattr(self, "_turn_spend_peak", 0) or 0)
        treasury = int(getattr(self, "_turn_spend_treasury", 0) or 0)
        self._turn_spend_peak = 0
        self._turn_spend_treasury = 0
        if spent <= 0:
            return
        self._md(f"- SPENT {spent}g on this turn's orders")
        self.record("turn_spend", spent=spent, treasury=treasury)

    def marshals_line(self, standing):
        """T0-C (CMDFEEL-14, GR-31): one MARSHALS row a turn — every marshal
        of ours with his trust and its label, his glory and rank, his
        vindication when it stands, the man he envies, `captured` when he is
        — as `_marshal_standing` read them off the Marshal Management card.
        None prints nothing (the read failed, or the lever is down); `[]`
        prints `none`. The jsonl `marshals` record keys the same figures by
        name, so a reader measures trust turn over turn without the markdown."""
        if standing is None:
            return
        bits = []
        record = {}
        for row in standing:
            if not isinstance(row, dict) or not row.get("name"):
                continue
            name = str(row["name"])
            if row.get("captured"):
                bit = f"{name} captured"
            else:
                bit = f"{name} trust {int(row.get('trust', 0) or 0)}"
                if row.get("label"):
                    bit += f" {row['label']}"
                rank = int(row.get("rank", 0) or 0)
                bit += f" glory {int(row.get('glory', 0) or 0)}" + (f" (#{rank})" if rank else "")
                vind = int(row.get("vindication", 0) or 0)
                if vind:
                    bit += f" vind {vind:+d}"
                if row.get("pending"):
                    bit += " vind pending"
                if row.get("jealous_of"):
                    bit += f" envies {row['jealous_of']}"
            bits.append(bit)
            record[name] = {k: row.get(k) for k in _MARSHAL_STANDING_KEYS}
        self._md("- MARSHALS " + (" · ".join(bits) if bits else "none"))
        self.record("marshals", marshals=record)

    def ledger_line(self, treasury, net, threat, provinces=None,
                    economy=None, purses=None, army=None, vassals=None,
                    bankrupt=None):
        bits = []
        if treasury is not None:
            bits.append(f"treasury {treasury}")
        if net is not None:
            bits.append(f"net {net:+}" if isinstance(net, int) else f"net {net}")
        if threat is not None:
            bits.append(f"threat {threat}")
        # The conquest scoreboard. `territories` is the player's OWN
        # region list, so this is fog-free and honest. Without it a
        # campaign can destroy an empire's whole army and never notice
        # that its own map did not grow (Aug-16: France held 29 provinces
        # on turn 1 and 29 on turn 11, having won every battle).
        if provinces is not None:
            # Read defensively: a stub Digest that BORROWS this method has no
            # `__init__` of ours and therefore no `_last_provinces`. Writing
            # is always safe; it is the READ that breaks from a distance, and
            # a census in `test_fa_slice8` now forbids the unguarded shape.
            last = getattr(self, "_last_provinces", None)
            delta = ("" if last is None
                     else f" ({provinces - last:+d})")
            bits.append(f"provinces {provinces}{delta}")
            self._last_provinces = provinces
        # IQ-1 SW-0 "The Chest Speaks". Two numbers the digest could never
        # show: what the turn actually SPENT (`gold_spent_this_turn`,
        # serialized since Phase 6 and rendered nowhere) and where EB-1's
        # Charges of Empire are steering the chest at the rate now in force.
        # Without them a run's economy story is a treasury column with no
        # cause beside it.
        spent = None
        ceiling = None
        if isinstance(economy, dict):
            # Review round: `spent` is STRUCTURALLY DEAD on this read.
            # `_advance_turn_internal` clears `gold_spent_this_turn`, and this
            # line runs AFTER the end turn — so it recorded a FALSE 0 in the
            # jsonl beside `turn_spend`'s true figure, which is worse than
            # recording nothing. The live read is `turn_spend`, in the turn
            # loop. Kept only as an assertion that it IS zero here.
            spent = int(economy.get("spent", 0) or 0)
            ceiling = int(economy.get("ceiling", 0) or 0)
            if ceiling:
                bits.append(f"ceiling {ceiling}")
        # IQ1-2 (5): the army, beside the chest. Completion item (ii) — "a
        # losing France's Net is worse than a winning France's AT THE SAME
        # ARMY SIZE" — has no instrument without it, and the figure was on
        # the payload the driver already fetched.
        if army is not None:
            bits.append(f"army {army}")
        # IQ-7 R4: the web, LAST — so a row without it is the pre-IQ-7 row
        # exactly (see THE_DIGEST_SEES_THE_WEB). `[]` prints `vassals none`:
        # a France that has lost every satellite must say so on every turn,
        # not fall silent. The record key exists only when the bit does, so a
        # lever-down jsonl is the pre-IQ-7 file byte for byte.
        web_record = {}
        if vassals is not None:
            web = list(vassals)
            bits.append("vassals " + (" · ".join(f"{name} {loyalty}"
                                                 for name, loyalty in web)
                                      if web else "none"))
            web_record = {"vassals": {str(name): int(loyalty)
                                      for name, loyalty in web}}
        if bits:
            self._md("- LEDGER " + " · ".join(bits))
            self.record("ledger", **_bill_notes_kw(economy), treasury=treasury, net=net, threat=threat,
                        provinces=provinces, ceiling=ceiling,
                        # Review round: WHICH zero. `ceiling` is an int-safe
                        # GR2 sentinel, so 0 meant two different facts — "the
                        # charges do not draw at all" and "the chest is not
                        # growing" — and an archived run could not tell them
                        # apart. The backend now says; record what it says.
                        ceiling_state=(economy.get("ceiling_state")
                                       if isinstance(economy, dict) else None),
                        army=army, **web_record)
        # IQ-1 SW-0: the OTHER purses. The digest recorded the player's
        # treasury and no AI treasury at all, so no GR5 claim about the
        # economy was falsifiable from any archived digest — measured
        # September 12, 2026, and it needed a bespoke probe to see that a
        # neutral Ottoman Empire ends a 40-turn ambient run as the richest
        # state in Europe (55,062g, 68.8x its boot chest). This is OMNISCIENT
        # data: it goes to the jsonl only, never to the markdown the digest
        # reads like a player's eye view, and it is None under --http, where
        # the driver has no world handle.
        if purses:
            # T0-D (GR-12): the courts whose deficit count stands, beside.
            extra = ({"bankrupt": {str(k): int(v) for k, v in bankrupt.items()}}
                     if bankrupt else {})
            self.record("purses", purses={str(k): int(v)
                                          for k, v in purses.items()}, **extra)
        # FA-37. Only the components that MOVED — a run's economy story is
        # which term turned on, and a line of eleven zeroes hides it.
        if isinstance(economy, dict):
            moved = {label: int(economy[key])
                     for key, label in NET_COMPONENTS
                     if isinstance(economy.get(key), (int, float))
                     and int(economy[key])}
            if moved:
                self._md("  - NET " + " · ".join(
                    f"{label} {value}" for label, value in moved.items()))
            # IQ1-2 (4): the NET sub-line must re-sum to the `net` printed
            # beside it. Recorded (never printed) so a drift is falsifiable
            # from any archived run rather than needing a bespoke probe.
            residual = None
            if isinstance(net, int):
                total = 0
                for key, _label in NET_COMPONENTS:
                    value = economy.get(key)
                    if not isinstance(value, (int, float)):
                        continue
                    sign = -1 if key in _NET_NEGATIVE_KEYS else +1
                    total += sign * int(value)
                # Review round: SIGN CORRECTED. `printed_net - component_sum`,
                # so a POSITIVE residual means the printed sub-line UNDER-counts
                # — which is the direction every prose statement of this defect
                # uses ("under-counted by exactly 50"). The first cut computed
                # it the other way round and read -50.
                residual = int(net) - total
            self.record("economy", net_residual=residual, **moved)

    def dispatch(self, text, events=None, turn_events=None, headline_class="",
                 page=None):
        head = first_line(text, 200)
        if head:
            self._md(f"- DISPATCH: {head}")
            # SF-M (Sept 29, 2026): the headline's CLASS beside its text, so
            # the instrument can read "no class leads more than 4 of any 10
            # turns" (narration C1) off the archive instead of matching prose.
            # Absent (a pre-SF-M caller, or a headline with no class) -> the
            # record is the pre-SF-M record byte for byte.
            fields = {"headline": head}
            if headline_class:
                fields["headline_class"] = str(headline_class)
            if page:
                # SF7-X39: the whole page rides the jsonl record; the
                # digest's line stays one line (the instrument's prose
                # readers scan digest.md, and a sub-beat is not a line of
                # its own there).
                fields.update(page)
                # SFR-I4: the Unmet Marshals block and the rises, as the
                # Dispatch screen draws them, one line a row.
                for row in page.get("expectation_rises") or []:
                    self._md(f"  - EXPECTS: {row.get('line', '')}")
                for row in page.get("unmet_marshals") or []:
                    self._md(f"  - UNMET: {row.get('line', '')}")
            self.record("dispatch", **fields)
        # FA-37: the DIPLOMATIC EVENTS rail. Defections, transfers,
        # rebellions, eliminations, war declarations and every naval and
        # AI-Intent beat land here and nowhere else, so the archived
        # audit-ambient40 digest holds 40 turns with no mention of France's
        # three vassals although all three were lost.
        #
        # HIGH only. The six LOW types are the AI-6 routine intent chatter
        # the cap already governs, and MEDIUM is the tide rather than the
        # event; every family this row was filed for — vassal defected /
        # transferred / rebelled, nation eliminated, treaty broken, war
        # declared — is graded HIGH in `dispatch._DIPLOMATIC_EVENT_PRIORITY`,
        # which a drift pin holds there.
        # FA-84 rider, found while building it: the filter was `== "HIGH"`,
        # so it DROPPED every CRITICAL event. Six types can grade CRITICAL,
        # and `RELIABILITY_COMMITMENTS_SPEC` §8.8.10 calls the DG-4
        # call-to-arms refusals the severest diplomatic notice in the game.
        # Measured on the ambient board: `balance_of_europe_shifted` graded
        # CRITICAL twice and printed zero rail lines.
        #
        # ⚠ And CRITICAL sorts FIRST. `diplomatic_ai_proposal` supplies 53 of
        # the 63 HIGH rows on that board, so widening the filter without
        # sorting would let proposal spam evict the notices this exists to
        # surface — the cap is six.
        rows = [e for e in (events or [])
                if isinstance(e, dict)
                and str(e.get("priority")) in RAIL_PRIORITIES]
        rows.sort(key=lambda e: str(e.get("priority")) != "CRITICAL")
        for event in rows[:MAX_RAIL_ROWS]:
            _seen(self, "_seen_rail_types").add(str(event.get("type") or ""))
            self._md(f"  - RAIL {event.get('type', '?')}: "
                     f"{first_line(event.get('text'), 150)}")
            self.record("rail", dtype=event.get("type"), text=event.get("text"),
                        priority=event.get("priority"))
        if len(rows) > MAX_RAIL_ROWS:
            self._md(f"  - RAIL +{len(rows) - MAX_RAIL_ROWS} more")
        if turn_events:
            self._md(f"  - TURN EVENTS {len(turn_events)}")
            self.record("turn_events", count=len(turn_events))
        # IQ-6 N1: the rest of the dispatch (see the lever's comment). AFTER
        # every pre-IQ-6 line and record, so lever-up minus these lines is
        # lever-down exactly.
        if not THE_DIGEST_READS_THE_WHOLE_DISPATCH:
            return
        tally = _dispatch_type_counts(self)
        unprinted = {}                     # type -> count, first-seen order
        for event in (events or []):
            if not isinstance(event, dict):
                continue
            dtype = str(event.get("type") or "?")
            tally[dtype] = tally.get(dtype, 0) + 1
            # (a) EVERY row, whatever its priority and outside the rail cap.
            self.record("dispatch_row", dtype=event.get("type"),
                        priority=event.get("priority"), text=event.get("text"))
            if str(event.get("priority")) in RAIL_PRIORITIES:
                continue                   # the rail's, printed or tallied
            if dtype in COURTS_DISPATCH_TYPES:
                # (b) Europe's temperature, on its own prefix. Never "RAIL".
                self._md(f"- COURTS: {first_line(event.get('text'), 200) or dtype}")
            elif dtype in VASSAL_DISPATCH_TYPES:
                # SFR-B15: a satellite's unrest and its remedy, as the
                # dispatch prints it (the client shows every row, MEDIUM
                # in grey); the tally hid it from the vassals reader.
                self._md(f"- VASSALS: {first_line(event.get('text'), 300) or dtype}")
            else:
                unprinted[dtype] = unprinted.get(dtype, 0) + 1
        if unprinted:
            # (c) one tally line a turn: the MEDIUM/LOW rows not printed.
            kinds = ", ".join(dtype if count == 1 else f"{dtype} ×{count}"
                              for dtype, count in unprinted.items())
            self._md(f"- DIPLO +{sum(unprinted.values())} medium/low ({kinds})")

    def mission_line(self, cabinet, beat=None):
        """IQ-4 S4: Talleyrand's mission, one line per turn, off `GET /ledger`
        `cabinet` (the one-source `mission_status`). Printed only while a
        mission is LIVE, and once on the turn its end record first appears —
        an idle desk prints nothing, so a run that launches no mission (every
        pre-IQ-4 arm) has a byte-identical digest.

        `beat` is the notice rail's last beat for the mission (the end-turn
        response's `diplomatic_mission` row), when the caller found one."""
        if not isinstance(cabinet, dict):
            return
        if cabinet.get("live"):
            try:
                net = int(cabinet.get("net_per_turn") or 0)
            except (TypeError, ValueError):
                net = 0
            line = (f"- MISSION {cabinet.get('type_display', '?')} — "
                    f"{cabinet.get('target_display', '?')} · net {net:+d} a turn"
                    f" · {cabinet.get('remaining_note', '')}")
            if beat:
                line += f" · beat {beat}"
            self._md(line)
            self.record("mission", live=True, type=cabinet.get("type"),
                        target=cabinet.get("target"), net=net,
                        remaining_kind=cabinet.get("remaining_kind"),
                        remaining_turns=cabinet.get("remaining_turns"),
                        remaining_note=cabinet.get("remaining_note"),
                        paused=bool(cabinet.get("paused")), beat=beat)
            return
        last = cabinet.get("last")
        if not isinstance(last, dict) or not last:
            return
        # Deduped for the whole run: the end record stands on every idle
        # turn until the next mission, and it is news once.
        key = (str(last.get("type_display", "")), str(last.get("target_display", "")),
               str(last.get("reason", "")), str(last.get("expiry", "")))
        seen = _seen(self, "_seen_mission_ends")
        if key in seen:
            return
        seen.add(key)
        phrase = last.get("reason_phrase") or last.get("reason") or ""
        self._md(f"- MISSION ended: {last.get('type_display', '?')} — "
                 f"{last.get('target_display', '?')}, {phrase}")
        self.record("mission", live=False, type_display=last.get("type_display"),
                    target_display=last.get("target_display"),
                    reason=last.get("reason"), beat=beat)

    def congress_line(self, clock):
        """GE-3: the Congress's clock, one line a turn while it matters —
        sitting (every turn: the stances move), cooling down, or the gate
        reached (titled at the summons' count — open, or blocked by a term,
        which the line names). A closed gate (titled below the summons)
        prints nothing.

        Review #50f/#67: the dedupe is reset whenever the phase changes, so
        a gate that REOPENS after a dissolution prints again (the first cut
        kept one seen-set for the whole run and went silent), and a gate
        blocked by alarm, the capital, the Emperor or a satellite prints its
        blocker (the first cut printed only an OPEN gate — blind exactly
        where a fiat or over-alarmed arm stands)."""
        if not THE_DIGEST_SEES_THE_CONGRESS or not isinstance(clock, dict):
            return
        line = str(clock.get("line") or "")
        phase = str(clock.get("phase") or "")
        if not line:
            return
        if (phase == "gate" and "may be summoned" not in line
                and line.endswith("summon from the Cabinet (F1)")):
            return   # titled below the summons' count: the gate is closed
        seen = _seen(self, "_seen_congress_lines")
        if getattr(self, "_last_congress_phase", None) != phase:
            seen.clear()
            self._last_congress_phase = phase
        if phase != "sitting" and line in seen:
            return
        seen.add(line)
        self._md(f"- CONGRESS {line}")
        self.record("congress", phase=phase, line=line,
                    severity=clock.get("severity"))

    def unknown_blocker(self, key, payload):
        self.unknown_blockers.append(key)
        self._md(f"  - ⚠ UNKNOWN BLOCKER `{key}` — answered nothing; "
                 f"payload logged in jsonl")
        self.record("unknown_blocker", key=key, payload=payload)

    def finish(self, status):
        self.meta["status"] = status
        # SF-DC-1: the doctrine census's verdict, when the run carried one.
        census = getattr(self, "census", None)
        if census is not None:
            self.meta["doctrine_census"] = census.summary()
            for line in census.digest_lines():
                self._md(line)
            census.uninstall()
        # SF7 slice 7: the name census's verdict, when the run carried one.
        names = getattr(self, "name_census", None)
        if names is not None:
            self.meta["name_census"] = names.summary()
            for line in names.digest_lines():
                self._md(line)
        # S14c part 4: the moments' trace, when the run carried one — its
        # verdict in meta.json ONLY, so the digest stays byte-identical.
        trace = getattr(self, "moments_trace", None)
        if trace is not None:
            self.meta["moments_trace"] = trace.summary()
            trace.uninstall()
        # AU-1 (AUTHORITY_CURRENCY_SPEC.md §5.8): the standing's trace, when the
        # run carried one — its verdict in meta.json ONLY, the digest unchanged.
        standing = getattr(self, "standing_trace", None)
        if standing is not None:
            self.meta["standing_trace"] = standing.summary()
            standing.uninstall()
        # T0-E (GR-37): the errors tally surfaced at the close — see the
        # lever's note. In-process only; empty = measured clean.
        if (THE_DIGEST_HEARS_THE_FAULTS
                and self.meta.get("transport") == "in-process"):
            import backend.errors as _errors
            _fault_rows = _errors.tally()
            self.meta["errors_tally"] = _fault_rows
            for _row in _fault_rows:
                self._md(f"FAULTS: {_row['site']} ×{_row['count']}"
                         f" — first: {_row['first']}")
        self._md(f"\n---\nfinished: **{status}** · commands "
                 f"{self.counters['commands']} · popups {self.counters['popups']}"
                 f" · battles {self.counters['battles']}")
        self._write_meta()


# ═══════════════════════════════════════════════════════════════════════
# Popup / dialogue answering
# ═══════════════════════════════════════════════════════════════════════

# WO-H1: the ally-entry review's options carry `action` keys and no `id` —
# `_option_id` returned None for every one, `find()` matched nothing, and the
# literal-"confirm" fallback answered a word the endpoint's keyword list does
# not contain. The World Burns arm ran FIFTEEN complete declare-war ceremonies
# and declared war on ZERO nations, every one logged as a success. Read every
# key an option legitimately answers by — but NEVER `label`: labels are
# display strings, and matching them would couple the driver to copy.
_OPTION_ID_KEYS = ("id", "choice", "keyword", "action", "command", "value")


def _option_id(option):
    if isinstance(option, dict):
        for key in _OPTION_ID_KEYS:
            value = option.get(key)
            if value is not None and value != "":
                return value
        return None
    return option


def _enabled(option):
    if isinstance(option, dict):
        return option.get("enabled", True) is not False
    return True


def _summ(payload, *names):
    if not isinstance(payload, dict):
        return str(payload)
    vals = [str(payload.get(n)) for n in names if payload.get(n)]
    return ", ".join(vals) if vals else "(no summary fields)"


def _as_dict(value):
    """Popup fields arrive as a dict OR as a bare flag (True) with the
    detail on sibling keys — normalize for the answer arms."""
    return value if isinstance(value, dict) else {}


def _verb(action_row):
    """The AI verb for one enemy-phase row, lower-cased ('' if absent)."""
    if not isinstance(action_row, dict):
        return ""
    inner = action_row.get("ai_action")
    if isinstance(inner, dict) and inner.get("action"):
        return str(inner["action"]).lower()
    return str(action_row.get("action")
               or action_row.get("action_type") or "").lower()


def _interrupt_reports(response):
    """EVERY strategic report awaiting player input, in row order.

    FA slice 3 review round (R2-F6): FA-68 made the backend ask every
    deferred marshal and the Godot client queues every row — but this
    driver answered one question per response, so the second marshal
    stood idle a turn and was asked a turn late in every sweep digest."""
    if not isinstance(response, dict):
        return []
    return [report for report in response.get("strategic_reports") or []
            if isinstance(report, dict) and report.get("requires_input")]


def _interrupt_report(response):
    """The first strategic report awaiting player input (NPC-16).

    An end-turn interrupt never reaches response["pending_interrupt"];
    the client finds it here and so must the driver. Returns {} when
    there is none, so callers can treat it as a falsy payload."""
    reports = _interrupt_reports(response)
    return reports[0] if reports else {}


def _blockade_latched_in(payload) -> bool:
    """VP1-CS: the Continental System's construction (`system.blockade`)
    has latched, read off GET /imperial_designs (a later lapse keeps its
    fulfilment turn)."""
    for road in (payload or {}).get("roads") or []:
        if not isinstance(road, dict) or road.get("id") != "system":
            continue
        for design in road.get("designs") or []:
            if isinstance(design, dict) and design.get("id") == "system.blockade":
                return int(design.get("fulfilled_turn", -1) or -1) >= 0
    return False


class Answerer:
    """Scans a response for blocking surfaces, answers them by policy,
    and digests everything. Returns the FOLLOW-UP responses it produced
    (each of which is scanned in turn by the caller, up to a cap)."""

    def _court_declined(self, dialogue) -> bool:
        """GE-V's `--decline-from` and VP1-CS's `--decline-until-latch`: the
        court's envoy is refused — always, or until the Blockade latches
        (then its first qualifying offer is answered by `--diplomacy`). The
        latch is read only for that court's dialogue, so an arm without the
        dial never touches the transport here."""
        court = _court_of(dialogue)
        if court in declined_courts(self.policy):
            return True
        until = str((self.policy or {}).get("decline_until_latch") or "")
        if not court or court != until or self._design_latched:
            return False
        try:
            self._design_latched = _blockade_latched_in(self.t.get("/imperial_designs") or {})
        except Exception:
            return True
        return not self._design_latched

    def __init__(self, transport, digest, policy, strict):
        self.t = transport
        self.d = digest
        self.policy = policy
        self.strict = strict
        # VP1-CS (S14b part 3): `--decline-until-latch` — sticky once read.
        self._design_latched = False
        # RE-3: the quiet letters `--affair lapse` left in the mailbox, each
        # said once (the mailbox lists a standing letter every turn).
        self._affairs_left_in_the_mailbox = set()
        # W6-0 dialogue identities already answered during the CURRENT
        # answer chain (reset by drain()). See begin_post().
        self._answered_dialogue_ids = set()
        # Choices the backend REFUSED, per dialogue identity. Never reset:
        # a word the executor rejected is not worth re-sending on any later
        # turn either. See the refusal arm in scan(). (WO slice 5 review.)
        #
        # FA-10: an ORDERING refusal never lands here. `stale_dialogue` says
        # only that a different dialogue was on top at that instant — the
        # executor did not judge the word, and treating it as a judgement
        # blacklisted the only sane answer to four major-court offers for
        # the whole run.
        self._refused_choices = {}
        # FA-74: how often a dialogue id has been refused as STALE in this
        # chain. Bounded so a genuinely wedged surface is left standing with
        # its reason instead of spinning. Reset by begin_post().
        self._stale_refusals = {}
        # FA-78: why the last dialogue was left standing (a disabled-only
        # option list), so the digest line can say it.
        self.last_standing_reason = ""
        # FA-79: `petition: rotate` — the next enabled arm per petition kind.
        self._petition_rotation = {}
        # SRX-7: settlement tables dialled harsher once in THIS chain (reset
        # by begin_post()), and why the last one was closed (the digest).
        self._dialled_tables = set()
        self.last_close_reason = ""
        # FA-90 (ii): reward notifications already typed, by id.
        self._rewarded_ids = set()
        # IQ-4 S4: what the `--missions advisor` hook meant by the command it
        # just sent ({"kind": "begin"|"recall", "ally": ...}) — read by the
        # mission-confirm answer, cleared by the advisor after the drain.
        self.mission_intent = None
        # SF-AGD-1 (Step 5, October 3, 2026): the SCRIPT'S OWN CLICKS on a
        # dialogue. A script line beginning with "@" answers the dialogue
        # standing on the desk with that action (and JSON action_params) —
        # the client's own road (`proposal_confirm_popup` emits
        # `settlement_demand_add`, `submit_settlement_for_review`, … to the
        # same endpoint). While the NEXT script line is an "@" click, the
        # dialogue a line opened is HELD (never policy-answered), so the
        # script can author on it; `held_dialogue` is the one it holds.
        self.hold_dialogue = False
        self.held_dialogue = None

    def script_click(self, text):
        """SF-AGD-1: `@<action> <json params>` — the script's own click on
        the held dialogue (none held: the dialogue that is current). Posted
        exactly as the client posts it."""
        body_text = text.strip()[1:].strip()
        action, _, raw = body_text.partition(" ")
        params = json.loads(raw) if raw.strip() else {}
        dialogue = getattr(self, "held_dialogue", None)
        # None held: no id is sent, and the backend answers the dialogue
        # that is current — as a bare client answer does.
        body = {"choice": action}
        # PC-F86: the chooser this click opens is the script's choice to make
        self._last_script_action = action
        if isinstance(dialogue, dict) and dialogue.get("dialogue_id") is not None:
            body["dialogue_id"] = dialogue.get("dialogue_id")
        if params:
            body["action_params"] = {"action": action, **params}
        self.held_dialogue = None
        return self.t.post("/respond_to_diplomatic_dialogue", body)

    def begin_post(self):
        """Start a fresh answer chain (called by drain()).

        NOTE the scope is the CHAIN, not one POST: drain() calls this once
        and then walks a queue of follow-up responses produced by many
        POSTs. The name is kept because three test doubles implement it.

        Why (found by WO slice 5's own `--diplomacy propose` arm): every
        POST handler rebuilds the popup passthroughs, so a response
        generated BEFORE an answer lands re-carries the dialogue that
        answer has since popped. When one command raises two surfaces —
        a marshal petition AND a proposal confirm, which is ordinary on
        a turn France sues for peace — the petition's reply still shows
        the pending confirm, and the driver answered dialogue #27 twice:
        once for real, once against whatever the stack had promoted in
        the meantime (the CA9 typed-router shape, from the harness side).
        The cycle guard then STOPPED THE CHAIN, leaving real blockers
        standing. Nine of eighteen turns under `propose`; zero under
        every other policy, which is why it had never been seen.

        `dialogue_id` is a monotonic per-dialogue identity stamped on
        every push (`dialogue_manager._assign_dialogue_id`), so this
        skips only a surface that is provably the same instance.
        """
        self._answered_dialogue_ids = set()
        self._stale_refusals = {}
        self._dialled_tables = set()

    def hand_answer(self, block):
        """Row FUN, FUN-B2/FUN-B4: the answer the `battle_hand` dial gives a
        battle's card or stop (absent = leave): leave = the lead commands the
        whole day; fight = the card as filled in and no word at any stop;
        cancel = the attack called off (a card that cannot be called off — a
        battle that came in the turn — is left to the lead). The answer names
        its battle (FUN-B4: never given to the next one)."""
        mode = str(self.policy.get("battle_hand") or "leave")
        if block.get("state") == "stop":
            answer = ({"action": "leave"} if mode != "fight" else
                      {"action": "word", "word": {"word": "stand", "part": ""}})
        elif mode == "cancel" and block.get("can_cancel"):
            answer = {"action": "cancel"}
        elif mode == "fight":
            answer = {"action": "fight"}
        else:
            answer = {"action": "leave"}
        if block.get("battle_id"):
            answer["battle_id"] = block["battle_id"]
        return answer

    def scan(self, response):
        followups = []

        for key in DISPLAY_ONLY_KEYS:
            payload = response.get(key)
            if payload:
                self.d.popup(key, _summ(payload, "title", "message", "nation",
                                        "headline"), "display-only")

        # FA-90 (i): what was signed, when a response says so.
        if response.get("peace_ratification_summary") and hasattr(self.d, "ratified"):
            self.d.ratified(response["peace_ratification_summary"])

        # 2b FIRST. Row FUN, FUN-B2: a key battle waits for the card and the
        # words (`battle_hand`, POST /battle_hand) — and while it waits the game
        # answers nothing else (FUNB2-30), so it is answered before any other
        # question of the same reply and ALONE: the rest are asked again once it
        # is settled. The dial `battle_hand` (absent = leave): leave = the lead
        # commands the whole day, no stop; fight = the card as filled in and no
        # word at any stop; cancel = the attack called off (a card that cannot
        # be called off is left to the lead).
        block = _as_dict(response.get("battle_hand"))
        if block:
            answer = self.hand_answer(block)
            self.d.popup("battle_hand", _summ(block, "state", "stop", "battle_name", "lead"),
                         str(answer["action"]))
            followups.append(self.t.post("/battle_hand", answer))
            return followups

        # 0. The three blocking DECISIONS that used to be filed display-only
        #    (FA-N35). Answered like the client: action id + dialogue_id.
        #    Deduped per chain against the dialogue arm below, because the
        #    paradox rides on both transports with one id.
        for key, (policy_key, actions) in DECISION_POPUP_KEYS.items():
            payload = _as_dict(response.get(key))
            if not payload:
                continue
            did = payload.get("dialogue_id")
            summary = _summ(payload, "nation", "target_nation", "attacker",
                            "defiance_type")
            if did is None:
                self.d.popup(key, summary, "(left standing — no dialogue_id on the payload)")
                continue
            if did in self._answered_dialogue_ids:
                self.d.popup(key, summary, f"(stale passthrough — #{did} already answered this chain)")
                continue
            choice = actions.get(str(self.policy.get(policy_key, "")))
            if choice is None:
                choice = next(iter(actions.values()))
            self.d.popup(key, f"{summary} #{did}", choice)
            reply = self.t.post("/respond_to_diplomatic_dialogue",
                                {"choice": choice, "dialogue_id": did})
            if reply.get("success") is False:
                self.d.note(f"    ↳ refused: {first_line(reply.get('message'), 110)}")
            else:
                self._answered_dialogue_ids.add(did)
            followups.append(reply)

        if response.get("battle_report"):
            self.d.battle(response["battle_report"])

        # WO-H2 (review round, Aug 21): battles AUTO-resolved during
        # end-turn strategic processing DISCARD their battle_report from
        # the report row (WO-33 — the aggressive auto-attack and the
        # pursue-completion keep only a message with action=="combat"; the
        # HOLD sally keeps its report under the different key
        # `battle_details`). Count what is recoverable, and say when the
        # report itself was discarded.
        for report in response.get("strategic_reports") or []:
            if not isinstance(report, dict) or report.get("requires_input"):
                continue
            if isinstance(report.get("battle_details"), dict):
                self.d.battle(_battle_for_digest(report["battle_details"]))
            elif str(report.get("action") or "") == "combat":
                self.d.battle({"headline": (
                    first_line(report.get("message"), 150)
                    or "auto-resolved battle (report discarded — WO-33)")})

        # 1. Marshal objection ------------------------------------------------
        # RE3-8 (RE-H, November 1, 2026): an answer the pool cannot pay is
        # refused by the backend in its own words (ACH-X10 — the objection
        # KEPT, the roads still open in `choices`), and the objection stands.
        # The refusal's reply carries no `pending_objection` key (that key
        # rides the /command road alone), so a driver that read only it never
        # answered again: `end turn` was refused and the run stopped at the
        # first unpayable insist (VP1-CS austerlitz at T4 — Lannes's fortify
        # from NEUTRAL costs two actions with one left). Read the refusal's
        # own keys too, and answer the first open road the policy would take —
        # trust, then compromise, then cancel — saying so once.
        open_roads = response.get("choices") if response.get("objection_kept") else None
        kept = isinstance(open_roads, list) and bool(open_roads)
        if response.get("pending_objection") or kept:
            payload = _as_dict(response.get("pending_objection"))
            if not payload:
                payload = _as_dict(response.get("objection"))
            payload = payload or {}
            choice = self.policy["objection"]
            _word = payload.get("word")
            if choice == "word" and not (isinstance(_word, dict) and _word and not _word.get("refusal")):
                choice = "trust"       # AU-3a: the Word where the objection offers it open, else trust
            if kept and choice not in open_roads:
                fallback = next((c for c in ("trust", "compromise", "cancel")
                                 if c in open_roads), str(open_roads[0]))
                # the refusal names its marshal ("Lannes's objection stands")
                named = re.search(r"(\w[\w' -]*?)'s objection stands", str(response.get("message") or ""))
                who = payload.get("marshal") or (named.group(1) if named else "the marshal")
                self.d.note(f"⚠ '{choice}' cannot be paid — {who}'s objection answered "
                            f"'{fallback}' instead (RE3-8)")
                choice = fallback
            self.d.popup("objection",
                         _summ(payload or response.get("message"),
                               "marshal", "objection_text", "message"),
                         choice)
            followups.append(self.t.post("/respond_to_objection",
                                         {"choice": choice}))

        # 2. Strategic interrupt ----------------------------------------------
        # NPC-16 (harness half): an interrupt raised during END-TURN
        # processing is never promoted to response["pending_interrupt"] —
        # it rides ONLY strategic_reports[i].requires_input, which is
        # where the Godot client reads it (main.gd:4218). A driver that
        # scanned only the top-level key never saw it: step 0a then
        # returned "awaiting_response" forever, the marshal froze, and the
        # turn loop froze behind him (measured Aug 16: current_turn stuck
        # at 7, ONE interrupt answered across four campaign arms). Read
        # BOTH sources, exactly like the client does.
        elif response.get("pending_interrupt") or _interrupt_report(response):
            # FA slice 3 review round (R2-F6): answer EVERY marshal awaiting
            # input on this response, not only the promoted first one — the
            # /strategic_response replies carry no strategic_reports, so a
            # question not answered here waits a whole turn.
            payloads = []
            seen = set()
            promoted = _as_dict(response.get("pending_interrupt"))
            for payload in [promoted] + _interrupt_reports(response):
                if not payload:
                    continue
                key = str(payload.get("marshal", ""))
                if key in seen:
                    continue
                seen.add(key)
                payloads.append(payload)
            for payload in payloads:
                options = payload.get("options") or payload.get("choices") or []
                choice = None
                # FA-72: the two standalone decisions read their own dials
                # (defaults `first` = the historical answers).
                kind = str(payload.get("interrupt_type") or "")
                ids = [str(_option_id(o) or "") for o in options]
                wanted = None
                if kind == "last_stand":
                    wanted = {"fight": "fight_to_the_last",
                              "breakout": "attempt_breakout"}.get(
                        str(self.policy.get("last_stand", "first")))
                elif kind in ("contact_bad_odds", "enemy_contact", "blocked_path",
                              "attack_on_arrival"):
                    wanted = {"attack": "attack_anyway", "around": "go_around",
                              "hold": "hold_position", "cancel": "cancel_order"}.get(
                        str(self.policy.get("contact", "first")))
                if wanted and wanted in ids and _enabled(options[ids.index(wanted)]):
                    choice = wanted
                if choice is None:
                    for opt in options:
                        if _enabled(opt):
                            choice = _option_id(opt)
                            break
                choice = choice or "continue"
                self.d.popup("strategic_interrupt",
                             _summ(payload, "marshal", "interrupt_type", "message"),
                             choice)
                followups.append(self.t.post("/strategic_response", {
                    "marshal_name": payload.get("marshal", ""),
                    # handle_response dispatches on the STORED interrupt_type,
                    # so this field is advisory — send the real one anyway.
                    "response_type": (payload.get("interrupt_type")
                                      or payload.get("response_type")
                                      or payload.get("type", "")),
                    "choice": str(choice),
                }))

        # (2b, a battle that waits, is answered FIRST and alone: the scan's head)

        # 3. Capture / estate choice ------------------------------------------
        if response.get("pending_capture_choice"):
            # WO-H3: on the /command path `pending_capture_choice` arrives as
            # a bare True with the detail on the SIBLING `capture_data`
            # (stage / dialogue_id / region — main.py stamps both keys at
            # every producer). Reading only the flag lost the stage, so the
            # ESTATE stage was answered with the plunder/secure token — which
            # the executor refuses WITHOUT clearing, wedging the whole rest
            # of the campaign behind "You must decide the fate of…".
            payload = (_as_dict(response["pending_capture_choice"])
                       or _as_dict(response.get("capture_data")))
            stage = payload.get("stage", "capture")
            # WO slice 5 review: an identity guard was drafted here and then
            # REMOVED — the claimed mechanism ("the keys are stamped on every
            # response while the world attribute is set") reads `main.py:4054`,
            # which is `/load`'s filler; the command paths carry these keys off
            # the executor RESULT. `/capture_choice` also has its own
            # `dialogue_id` + `stale_dialogue` arm, so a duplicate is refused,
            # not misapplied. Unproven mechanism, no guard.
            choice = (self.policy["estate"] if stage == "estate"
                      else self.policy["capture"])
            self.d.popup(f"capture_choice[{stage}]",
                         _summ(payload, "region", "capturer", "estate_holder"),
                         choice)
            body = {"choice": choice}
            # Carry the W6-0 identity so the stale-answer guard arms.
            if payload.get("dialogue_id") is not None:
                body["dialogue_id"] = payload["dialogue_id"]
            followups.append(self.t.post("/capture_choice", body))

        # 3b. Clarification question (CR-2 / naval confirm / pursuit ask) ------
        # WO-H slice 1 item 4: the driver never read response["state"], so it
        # was blind to EVERY awaiting_clarification question — the Grand
        # Diversion confirm, "Which marshal, Sire?", the pursuit ask. Answer
        # by stated policy: the typed index "1" resolves server-side
        # (interpret_clarification_answer) to the FIRST ACTIONABLE option's
        # own command string — the driver never guesses at copy.
        if response.get("state") == "awaiting_clarification":
            options = response.get("options") or []
            actionable = [o for o in options if isinstance(o, dict)
                          and (o.get("command") or o.get("target"))]
            summary = _summ(response, "marshal", "clarification_kind",
                            "message")
            if not actionable or response.get("clarification_registered") is False:
                # No option the server's own interpreter can resolve (or the
                # question never reached the dialogue manager, so a typed
                # index would parse as a command) — the question stands, and
                # the next command's unconditional pop will discard it: the
                # recorded H-13 seam, not the driver's to fix. Say so rather
                # than burning a blind token.
                self.d.popup("clarification", summary, "(left standing)")
            elif self.policy["clarification"] == "cancel":
                self.d.popup("clarification", summary, "cancel")
                followups.append(self.t.post("/command",
                                             {"command": "cancel"}))
            else:
                label = str(actionable[0].get("label")
                            or actionable[0].get("command")
                            or actionable[0].get("target") or "")
                self.d.popup("clarification", summary,
                             f"1 (first option: {first_line(label, 60)})")
                followups.append(self.t.post("/command", {"command": "1"}))

        # 4. Marshal petition --------------------------------------------------
        # FA slice 17 Phase 3 (September 11, 2026): the end-turn response
        # has carried the petition under `deferred_marshal_petition` since
        # slice 6 (backend/main.py; the client reads that key), and the
        # driver read only `marshal_petition` — 25 of 34 Phase-3 runs
        # answered no petition at all and the rest answered after it lapsed.
        _petition_raw = (response.get("marshal_petition")
                         or response.get("deferred_marshal_petition"))
        if _petition_raw:
            payload = _as_dict(_petition_raw)
            options = payload.get("options") or []
            enabled = [o for o in options if _enabled(o)]
            choice = None
            if enabled and str(self.policy.get("petition", "first_enabled")) == "rotate":
                # FA-79: cycle the enabled arms per kind (opt-in).
                kind = str(payload.get("kind") or payload.get("type") or "petition")
                idx = self._petition_rotation.get(kind, 0)
                choice = _option_id(enabled[idx % len(enabled)])
                self._petition_rotation[kind] = idx + 1
            elif enabled and str(self.policy.get("petition", "first_enabled")) == "buy":
                # AU-3a: the arm priced in authority where it is open, else the first enabled
                choice = _option_id(([o for o in enabled if o.get("standing_cost") is not None] or enabled)[0])
            elif enabled:
                choice = _option_id(enabled[0])
            if choice is None and options:
                choice = _option_id(options[0])
            self.d.popup("marshal_petition",
                         _summ(payload, "marshal", "kind", "title"),
                         choice or "(no options)")
            if choice is not None:
                reply = self.t.post("/marshal_petition_response",
                                    {"choice": str(choice)})
                # FA-79 (A-third): the REPLY, which used to be dropped — a
                # refusal (FA-N76's offered-arms guard) was invisible.
                self.d.note(("    ↳ refused: " if reply.get("success") is False
                             else "    ↳ ")
                            + first_line(reply.get("message"), 110))
                followups.append(reply)

        # 4b. The Antechamber (PC15-10 B1) -----------------------------------
        # An AUDIENCE-tier petition never rides a response as a modal: the
        # envelope names who waits (`marshal_audience`) and the card is
        # fetched on demand — the rail row's and the Generals chip's road.
        _audience = response.get("marshal_audience")
        if (_audience and not _petition_raw
                and str(self.policy.get("audience", "open")) == "open"):
            fetched = self.t.get("/marshal_petition")
            payload = _as_dict(fetched.get("petition"))
            if payload:
                options = payload.get("options") or []
                enabled = [o for o in options if _enabled(o)]
                choice = None
                if enabled and str(self.policy.get("petition", "first_enabled")) == "rotate":
                    kind = str(payload.get("kind") or "petition")
                    idx = self._petition_rotation.get(kind, 0)
                    choice = _option_id(enabled[idx % len(enabled)])
                    self._petition_rotation[kind] = idx + 1
                elif enabled and str(self.policy.get("petition", "first_enabled")) == "buy":
                    choice = _option_id(([o for o in enabled if o.get("standing_cost") is not None]
                                         or enabled)[0])          # AU-3a
                elif enabled:
                    choice = _option_id(enabled[0])
                if choice is None and options:
                    choice = _option_id(options[0])
                self.d.popup("marshal_audience",
                             _summ(payload, "marshal", "kind", "title"),
                             choice or "(no options)")
                if choice is not None:
                    reply = self.t.post("/marshal_petition_response",
                                        {"choice": str(choice)})
                    self.d.note(("    ↳ refused: " if reply.get("success") is False
                                 else "    ↳ ")
                                + first_line(reply.get("message"), 110))
                    followups.append(reply)
            elif fetched.get("message"):
                self.d.note("    ↳ audience: " + first_line(fetched.get("message"), 110))

        # 5. Talleyrand pre-proposal objection ---------------------------------
        if response.get("diplomatic_objection"):
            payload = _as_dict(response["diplomatic_objection"])
            choice = self.policy["diplomatic_objection"]
            self.d.popup("diplomatic_objection",
                         _summ(payload, "action", "target_nation", "message"),
                         choice)
            followups.append(self.t.post("/respond_to_diplomatic_objection", {
                "choice": choice,
                "action": payload.get("action"),
                "target_nation": payload.get("target_nation"),
            }))

        # 6. Glorious charge ----------------------------------------------------
        if response.get("glorious_charge") or response.get("pending_glorious_charge"):
            payload = _as_dict(response.get("glorious_charge")
                               or response.get("pending_glorious_charge"))
            choice = self.policy["glorious_charge"]
            self.d.popup("glorious_charge", _summ(payload, "marshal", "target"),
                         choice)
            followups.append(self.t.post("/respond_to_glorious_charge",
                                         {"choice": choice}))

        # 6b. Redemption audience (found by the WO-41 landing, Sept 1 2026) ----
        # The `"redemption"` policy key had existed since Aug 15 and was READ
        # BY NOTHING: no unattended arm could answer
        # `awaiting_redemption_choice`, so the whole trust-collapse arc was a
        # blind spot of every digest before this date. Same shape as the
        # glorious-charge arm; the choice is logged like every other answer.
        if response.get("redemption_event"):
            payload = _as_dict(response.get("redemption_event"))
            choice = self.policy.get("redemption", "trial")
            if choice == "grant_autonomy":      # the retired word (row IC, Session 2b)
                choice = "trial"
            self.d.popup("redemption", _summ(payload, "marshal", "trust"),
                         choice)
            reply = self.t.post("/respond_to_redemption", {"choice": choice})
            # FA-79 (A-third): the reply — since slice 14's FA-N76 a choice the
            # audience did not offer is refused and the question STANDS, so a
            # blind default against a Last-Marshal audience was a silent,
            # permanent no-op that re-raised every turn.
            self.d.note(("    ↳ refused: " if reply.get("success") is False
                         else "    ↳ ")
                        + first_line(reply.get("message"), 110))
            followups.append(reply)

        # 7. Diplomatic dialogue (incoming proposals, settlement offers,
        #    ultimatums, envoys — anything answerable on the dialogue stack).
        dialogue = (response.get("diplomatic_dialogue")
                    or response.get("incoming_proposal")
                    or response.get("incoming_settlement_offer"))
        if (getattr(self, "hold_dialogue", False) and dialogue
                and isinstance(dialogue, dict)
                and dialogue.get("dialogue_id") is not None):
            # SF-AGD-1: held for the script's own clicks — said, never answered.
            self.held_dialogue = dialogue
            self.d.popup("diplomatic_dialogue",
                         _summ(dialogue, "type", "nation", "from_nation",
                               "proposal_type") + f" #{dialogue.get('dialogue_id')}",
                         "(held for the script's own clicks)")
            if hasattr(self.d, "settlement_terms"):
                self.d.settlement_terms(dialogue)
            dialogue = None
        if dialogue and isinstance(dialogue, dict):
            did = dialogue.get("dialogue_id")
            summary = _summ(dialogue, "type", "nation", "from_nation",
                            "proposal_type")
            if did is not None and did in self._answered_dialogue_ids:
                # Same instance, already answered in this chain — a stale
                # passthrough, not a new question. See begin_post().
                #
                # WO slice 5 review: SAY SO. The first cut set `dialogue =
                # None` and fell through, so thirteen answer-surface events
                # vanished from an 18-turn digest — the reported cycle became
                # a silent one, in a harness whose whole point is that a
                # wedge is legible.
                self.d.popup("diplomatic_dialogue", summary,
                             f"(stale passthrough — #{did} already answered "
                             f"this chain)")
                dialogue = None
            elif (did is not None
                  and self._stale_refusals.get(did, 0) >= MAX_STALE_ATTEMPTS):
                # FA-74: the retry bound. One re-offer per chain; a surface
                # the backend calls stale twice is genuinely wedged, and the
                # honest digest line is that it was left standing AND WHY —
                # not a silent skip, and not an ANSWER CYCLE the guard would
                # otherwise raise on the third attempt.
                self.d.popup("diplomatic_dialogue", summary,
                             f"(left standing — #{did} refused as stale "
                             f"{self._stale_refusals[did]}× this chain)")
                dialogue = None
        if (dialogue and isinstance(dialogue, dict)
                and dialogue.get("type") == "settlement_confirm"
                and hasattr(self.d, "settlement_terms")):
            # SF-AGD-1: what the table states, before it is answered.
            self.d.settlement_terms(dialogue)
        if (dialogue and isinstance(dialogue, dict)
                and hasattr(self.d, "proposal_terms")):
            # T0-I DIP-3: what the envoy's letter states, before it is
            # answered (the method filters to the incoming-proposal shape).
            self.d.proposal_terms(dialogue)
        if dialogue and isinstance(dialogue, dict):
            choice = self._dialogue_choice(dialogue)
            # The cycle guard's signature carries the dialogue identity, so
            # two DIFFERENT surfaces of the same type answered the same way
            # in one chain no longer read as a loop (WO slice 5 review: the
            # legitimate five-stage settlement ceremony ends in two distinct
            # `proposal_confirm`s and tripped it every long propose run).
            label = summary + (f" #{did}" if did is not None else "")
            standing = "(left standing)"
            if choice is None and self.last_standing_reason:
                # FA-78: WHY — the option list was all disabled, and the
                # reason is the engine's own honest-availability text.
                standing = f"(left standing — disabled: {first_line(self.last_standing_reason, 90)})"
            answer_text = choice or standing
            if choice is not None and self.last_close_reason:
                # SRX-7: the table was closed, and the line says why.
                answer_text = f"{choice} (closed — {self.last_close_reason})"
            self.d.popup("diplomatic_dialogue", label, answer_text)
            if choice is not None:
                body = {"choice": choice}
                if did is not None:
                    body["dialogue_id"] = did
                reply = self.t.post("/respond_to_diplomatic_dialogue", body)
                # ══════════════════════════════════════════════════════
                # FA-10 + FA-74: A STALE REFUSAL IS NOT AN ANSWER.
                #
                # The backend's W6-0 guard returns success False with
                # `stale_dialogue` purely because a DIFFERENT dialogue was
                # on top at that instant ("Sire, another matter has arrived
                # since") — it is the guard WORKING, and it says nothing
                # about the word we sent. The driver was recording it in
                # three separate memories as though it did:
                #
                #   `_answered_dialogue_ids` (chain-scoped) — so the same
                #       offer, promoted back in the same chain, logged
                #       "(stale passthrough — already answered)" [FA-74];
                #   `_refused_choices` (RUN-scoped, never reset) — so the
                #       only sane answer to that offer was blacklisted for
                #       the rest of the campaign, and a bare-shape popup
                #       with no options list had nothing else to try, so it
                #       was "(left standing)" forever [FA-10];
                #   the digest's cycle signature — which is why the naive
                #       fix cannot stop at the first two: a legitimate
                #       retry answers the same dialogue with the same word
                #       twice in one chain, which is exactly what
                #       `drain()`'s guard calls an ANSWER CYCLE. It would
                #       have stopped the chain and left every OTHER
                #       blocker standing — a worse failure than the one
                #       being fixed.
                #
                # Measured cost of the old behaviour: four major-court
                # offers in the archived 24-turn flagship (Russia and
                # Britain armistices, Prussia open borders twice) neither
                # accepted nor declined, and an `--diplomacy accept` run
                # answering a settlement with "request revision" because
                # `accept` had been banned.
                #
                # The reply CARRIES the dialogue actually on top, so the
                # chain answers that one next and the original comes back
                # under its own identity. One retry per chain is the bound
                # — a surface that goes stale twice is genuinely wedged and
                # is left standing WITH ITS REASON, which is the honest
                # digest line.
                # ══════════════════════════════════════════════════════
                stale = bool(reply.get("stale_dialogue"))
                if did is not None:
                    if stale:
                        self._stale_refusals[did] = (
                            self._stale_refusals.get(did, 0) + 1)
                        self.d.discount_answer(
                            "diplomatic_dialogue", label, answer_text)
                    else:
                        self._answered_dialogue_ids.add(did)
                # WO slice 5 review: the digest rendered a REFUSED answer
                # exactly like a signed one. Measured on the archived run:
                # of the seven bare-shape popups the new arm answered, FIVE
                # were refused (`stale_dialogue` — a queued popup answered
                # against whatever dialogue was actually active) and two
                # landed, and the digest said the same thing about all
                # seven. So "0 (left standing)" was never evidence the
                # offers were answered; they only stopped saying so. The
                # letter-book has done this since IGR-F — the same shape.
                if reply.get("success") is False:
                    self.d.note(
                        f"    ↳ refused: "
                        f"{first_line(reply.get('message'), 110)}")
                # WO slice 5 review: a REFUSED answer must never be repeated.
                # Measured: `--diplomacy propose` spends 3 DP a turn, the
                # settlement_confirm's first option (`seek_bilateral_peace`)
                # then costs DP France no longer has, the executor refuses
                # WITHOUT popping, and the driver re-sent the same word every
                # turn until `end turn` was refused forever — `blocked` on 3
                # of 7 seeds. Remembering the refusal turns the DP shortage
                # into the evidence the arm was built to produce.
                #
                # FA-10: an ORDERING refusal is exempt — the executor never
                # judged the word, so there is nothing to remember.
                if reply.get("success") is False and not stale:
                    self._refused_choices.setdefault(
                        self._refusal_key(dialogue), set()).add(str(choice))
                followups.append(reply)

        return followups

    def answer_envoy_digest(self, digest_payload):
        """WO-H slice 1 item 5: answer the IGR-F letter-book by policy.

        The letter-book rides GET /mailbox (the /command copy is nulled on
        every enemy-phase response, so an ambient run never sees it there).
        Called once per turn BEFORE the turn's commands — unanswered letters
        lapse when the turn ends. Default `decline`, explicit and counted;
        `--diplomacy accept` accepts them. NOTE an explicit decline is not
        a lapse — see the POLICY_DEFAULTS comment for the mechanical delta
        (refusal record + 3-turn court cooldown vs none + 2-turn).
        Returns the reply responses for the caller to drain."""
        if not isinstance(digest_payload, dict):
            return []
        choice = ("accept"
                  if self.policy["diplomacy"] in ACCEPTING_DIPLOMACY_MODES
                  else "decline")
        replies = []
        for row in digest_payload.get("items") or []:
            if not isinstance(row, dict) or row.get("mailbox_id") is None:
                continue
            reply = self.t.post("/mailbox/respond",
                                {"mailbox_id": int(row["mailbox_id"]),
                                 "choice": choice})
            answered = reply.get("digest_row_answered") is not None
            outcome = ("" if answered else
                       f" (refused: {first_line(reply.get('message'), 90)})")
            self.d.envoy_answer(row, choice, outcome)
            replies.append(reply)
        return replies

    def answer_mailbox_items(self, mailbox_payload, answered_ids=()):
        """FA-75 (B-half): every mailbox item the letter-book did NOT answer
        — a major court's proposal, an armistice, a settlement offer — is
        ACTIVATED (`POST /mailbox/activate`) and the returned payload handed
        back to be drained through the ordinary dialogue arm. Before this
        the driver's only mailbox read was the letter-book, so Britain's
        settlement offer stood ten turns unseen and no archived arm could
        ratify a settlement."""
        if not isinstance(mailbox_payload, dict):
            return []
        replies = []
        skip = set(int(i) for i in answered_ids)
        leave_affairs = affair_mode(self.policy) == "lapse"
        for row in mailbox_payload.get("items") or []:
            if not isinstance(row, dict) or row.get("mailbox_id") is None:
                continue
            mid = int(row["mailbox_id"])
            if mid in skip:
                continue
            court = row.get("source_nation") or row.get("from_nation") or "?"
            kind = (row.get("item_type") or row.get("proposal_type")
                    or row.get("type") or "?")
            # Review round (L2-10): the row's own `summary` ("Prussia — Open
            # Borders Agreement") beside the transport type.
            label = str(row.get("summary") or "").strip()
            kind = f"{kind}: {label}" if label else kind
            # RE-3 (RECURRING_EVENTS_SPEC.md §16 "RE-3", the lapse default):
            # under `--affair lapse` a quiet letter of state is LEFT IN THE
            # MAILBOX, unopened — a player who lets a letter lapse never
            # opens it, and the engine lapses it in the queue on its
            # answer-by turn (`moments.lapse_gate_rows` reads the queue).
            # Activating it every turn put it in the active slot and
            # displaced the dialogue standing there (a client's petition,
            # which then lapsed unanswered) — the Rhine road moved on two
            # seeds for that, not for the letter (the attribution: the
            # same move with the Host's decline billing nothing).
            if leave_affairs and str(row.get("register") or "") == "affair":
                if mid not in self._affairs_left_in_the_mailbox:
                    self._affairs_left_in_the_mailbox.add(mid)
                    self.d.note(f"MAILBOX #{mid} {court} {kind} → left in the mailbox "
                                f"({AFFAIR_LAPSE_REASON})")
                continue
            reply = self.t.post("/mailbox/activate", {"mailbox_id": mid})
            self.d.note(f"MAILBOX #{mid} {court} {kind} → "
                        + ("activated" if reply.get("success") is not False
                           else f"refused: {first_line(reply.get('message'), 80)}"))
            replies.append(reply)
        return replies

    def reward_from_rail(self, response):
        """FA-90 (ii): `--reward pay` types the reward rail's own
        `details.action_command` (the UX23-A "grant Ney a rente" string, a
        pinned corpus row) once per notification id. Returns the replies."""
        if str(self.policy.get("reward", "ignore")) != "pay":
            return []
        replies = []
        for row in response.get("notifications") or []:
            if not isinstance(row, dict):
                continue
            command = ((row.get("details") or {}).get("action_command")
                       if isinstance(row.get("details"), dict) else None)
            nid = row.get("id") or row.get("uuid")
            if not command or nid in self._rewarded_ids:
                continue
            self._rewarded_ids.add(nid)
            reply = self.t.post("/command", {"command": str(command)})
            self.d.note(f"REWARD `{command}` → "
                        + ("✓ " if reply.get("success", True) else "✗ ")
                        + first_line(reply.get("message"), 100))
            replies.append(reply)
        return replies

    @staticmethod
    def _refusal_key(dialogue):
        """Identity for the refused-choice memory.

        `dialogue_id` when the surface carries one; otherwise the shape —
        because the surfaces that lack an id are exactly the ones the W6-0
        identity binding cannot reach either.
        """
        did = dialogue.get("dialogue_id")
        if did is not None:
            return ("id", did)
        return ("shape", str(dialogue.get("type") or ""),
                str(dialogue.get("target_nation")
                    or dialogue.get("from_nation") or ""),
                tuple(str(_option_id(o) or "")
                      for o in (dialogue.get("options")
                                or dialogue.get("choices") or [])))

    def _dialogue_choice(self, dialogue):
        """Pick a dialogue answer. Order: the type table (types whose
        right answer the driver knows even without an options list), then
        the diplomacy policy over the dialogue's OWN option keywords.

        A choice the backend already REFUSED for this dialogue is never
        re-offered — the next option is tried instead, and when the list is
        exhausted the surface is left standing and SAID so.
        """
        refused = self._refused_choices.get(self._refusal_key(dialogue))
        picked = self._pick_dialogue_choice(dialogue)
        if not refused or picked is None or str(picked) not in refused:
            return picked
        for option in (dialogue.get("options")
                       or dialogue.get("choices") or []):
            candidate = _option_id(option)
            if candidate is not None and str(candidate) not in refused:
                return candidate
        return None

    def _pick_dialogue_choice(self, dialogue):
        dtype = str(dialogue.get("type") or "")
        all_options = dialogue.get("options") or dialogue.get("choices") or []
        # PC-F86 (S13e part 4): the bilateral chooser the script's OWN
        # `@seek_bilateral_peace` opened proceeds with the bilateral — the
        # table's "keep" answer undid the script's click and backed out.
        if (dtype == "settlement_pair_substitute_confirm"
                and getattr(self, "_last_script_action", "") == "seek_bilateral_peace"
                and any(_option_id(o) == "confirm_pair_substitute" and _enabled(o)
                        for o in all_options)):
            self._last_script_action = ""
            return "confirm_pair_substitute"
        # FA-78: a DISABLED option is never pressed. The archive's `propose`
        # arm pressed a greyed "Send as suggested" seven times and recorded
        # WIN-1's honest refusals as artefacts. Enabled-only from here on —
        # and the literal fallbacks below are gated on `any_enabled`, because
        # filtering the list alone is a measured NO-OP on the headline case
        # (the `proposal_confirm` branch returned the literal "confirm").
        options = [o for o in all_options if _enabled(o)]
        any_enabled = bool(options) or not all_options
        self.last_standing_reason = ""
        self.last_close_reason = ""
        if all_options and not options:
            first = all_options[0]
            self.last_standing_reason = (str(first.get("description") or first.get("label") or "")
                                         if isinstance(first, dict) else str(first))
        # The literal "confirm" is resolved SERVER-side to the confirm-family
        # option (execute / confirm / send / proceed). If THAT option is the
        # disabled one, the literal would press it — so the gate is on the
        # option the word resolves to, not on "is anything enabled".
        disabled_confirm = [o for o in all_options if isinstance(o, dict) and not _enabled(o)
                            and any(t in str(_option_id(o) or "").lower()
                                    for t in ("execute", "confirm", "send", "proceed"))]
        if disabled_confirm and not self.last_standing_reason:
            first = disabled_confirm[0]
            self.last_standing_reason = str(first.get("description") or first.get("label") or "")
        keywords = [str(_option_id(o) or "").lower() for o in options]

        # IQ-7: a client's petition answers from ITS OWN dial, before the
        # ultimatum discriminator, the bare-shape arm and every diplomacy-
        # mode reading of the options — an explicit branch keyed on the
        # producer's own predicate, so the answer never depends on what the
        # option labels happen to contain (`find("accept", …)` would grant
        # by accident of label text, and a renamed label would flip it).
        # A DISABLED grant/refuse arm is never pressed (FA-78): the digest
        # says why and the petition is left standing.
        if _is_client_petition_surface(dialogue):
            mode = client_petition_mode(self.policy)
            wanted = CLIENT_PETITION_ACTIONS[mode]
            for option in all_options:
                if str(_option_id(option) or "") != wanted:
                    continue
                if _enabled(option):
                    return CLIENT_PETITION_LABELS[mode]
                self.last_standing_reason = str(
                    option.get("description") or option.get("label") or "")
                return None
            # The bare popup-payload shape carries no options list; the
            # endpoint resolves the label against the real dialogue's.
            return CLIENT_PETITION_LABELS[mode]

        # S14C-X3 (S14c part 2): a moment letter answers from ITS OWN dial
        # (`--moment`, absent = decline — the letter's own lapse), by the
        # option's action id, never by position. A closed Accept is never
        # pressed: the letter stands, the digest says why — it used to fall
        # through to the first enabled option, the Decline, silently.
        if _is_moment_surface(dialogue):
            # RE-2: an AFFAIR of state answers from ITS OWN dial (`--affair`,
            # absent = decline — the letter's lapse); never the moment dial.
            mode = (affair_mode(self.policy) if _is_affair_surface(dialogue)
                    else moment_mode(self.policy))
            if mode == "lapse":
                # RE-3: the letter stands and lapses on its own day
                self.last_standing_reason = AFFAIR_LAPSE_REASON
                return None
            if mode == "decree" and not any(str(_option_id(o) or "") == AFFAIR_ACTIONS["decree"]
                                            for o in all_options):
                mode = "decline"       # AU-3a: the Decree where the letter offers it, else the default
            wanted = AFFAIR_ACTIONS[mode]
            for option in all_options:
                if str(_option_id(option) or "") != wanted:
                    continue
                if _enabled(option):
                    return wanted
                self.last_standing_reason = str(
                    option.get("reason") or option.get("disabled_reason_display")
                    or option.get("description") or option.get("label") or "")
                return None
            return wanted

        # WO slice 5 REVIEW (August 22, 2026) — the ultimatum discriminator.
        # An `incoming_ultimatum` recovers through the SAME transport as a
        # proposal: `main.py`'s incoming_proposal safety valve and the popup
        # queue both render it with `mailbox_payloads.
        # build_pending_envoy_popup_from_terms`, which stamps neither a
        # `type` key nor an options list. The bare-shape arm below therefore
        # could not tell the two apart, and MEASURED end to end: under any
        # accepting policy the driver answered "accept", the router mapped it
        # to `accept_ai_ultimatum`, and France YIELDED — Hanover ceded to
        # Prussia, 300g/turn tribute, 5,000 conscripts — silently overriding
        # the `ultimatum` policy the run's own meta.json records as `defy`.
        # `is_ultimatum` is the producer's own field
        # (`ai_diplomacy._build_ai_ultimatum_dialogue`) and `ultimatum_demand`
        # is its terms type; either restores the dtype the table owns.
        if not dtype and (dialogue.get("is_ultimatum")
                          or str(dialogue.get("proposal_type", "")
                                 ).startswith("ultimatum")):
            dtype = "incoming_ultimatum"

        # WO slice 5. The AI's own peace offer arrives as the incoming-
        # proposal POPUP payload (`mailbox_payloads.
        # build_pending_envoy_popup_from_terms` — the review corrected a
        # fabricated name here): a rendering of a real dialogue that carries
        # its `dialogue_id` but neither the `type` key nor an options list.
        # FOUR dialogue types render through it — `incoming_proposal`,
        # `counter_offer`, `counter_offer_response` and `incoming_ultimatum`
        # — which is precisely why the ultimatum arm above exists. The
        # driver's type table and both keyword searches missed the shape and
        # it was logged `(left standing)` — measured seven times in eighteen
        # turns the first time an arm ever made France sue for peace,
        # including Russia's own answer to the overture. An arm that asks for
        # peace and then cannot sign it measures nothing.
        #
        # Answered exactly as the client answers it: a bare keyword plus
        # the payload's dialogue_id (`main.gd _on_incoming_proposal_
        # choice`), the words taken from the router's own table
        # (`dialogue_routing.DIALOGUE_ACTION_KEYWORDS`: accept ->
        # accept_ai_proposal, reject -> reject_ai_proposal).
        #
        # ⚠ Digest delta, same shape as the letter-book's: a run that used
        # to LAPSE these now refuses them explicitly.
        if (not dtype and not options
                and dialogue.get("from_nation")
                and dialogue.get("proposal_type")):
            if self._court_declined(dialogue):
                return "reject"
            return ("accept"
                    if self.policy["diplomacy"] in ACCEPTING_DIPLOMACY_MODES
                    else "reject")

        def find(*needles):
            # FA-72: WHOLE `_`-tokens, never substrings — "no" used to match
            # ho-NO-r_defender and declare war under `decline`.
            for i, kw in enumerate(keywords):
                tokens = set(kw.replace("-", "_").split("_"))
                for needle in needles:
                    if needle in tokens:
                        return _option_id(options[i])
            return None

        if dtype in DIALOGUE_TYPE_ANSWERS:
            policy_key = DIALOGUE_TYPE_ANSWERS[dtype]
            # FA-72 / FA-N35: the three decisions answer from their OWN
            # dials, before any diplomacy-mode reading of the options.
            if policy_key in ("paradox", "rebellion", "sabotage"):
                actions = {
                    "paradox": {"honor": "honor_defender", "break": "break_defender_alliance"},
                    "rebellion": {"accept": "accept_vassal_rebellion",
                                  "invest": "invest_vassal_rebellion",
                                  "garrison": "garrison_vassal_rebellion"},
                    "sabotage": {"confront": "confront_sabotage", "overlook": "overlook_sabotage"},
                }[policy_key]
                wanted = actions.get(str(self.policy.get(policy_key, "")))
                if wanted is None:
                    wanted = next(iter(actions.values()))
                if all_options and not any(str(_option_id(o) or "") == wanted for o in options):
                    return None if not any_enabled else wanted
                return wanted
            if policy_key == "confirm":
                return find("confirm", "yes", "proceed", "send") or (
                    None if disabled_confirm or not any_enabled else "confirm")
            # PC15-3/PC15-H: the pair-substitute chooser. `keep` is a
            # documented NO-OP that restores the prior settlement_confirm
            # — so under an ACCEPTING policy it cycles forever against
            # that dialogue's own option 1 (Aug-16 win campaign). An
            # accepting run commits to the substitute it just chose;
            # a declining run keeps the joint draft.
            if policy_key == "keep":
                # WO slice 5 review: the constant, not a third hand-written
                # copy of it — `first` is an accepting mode, and taking the
                # documented NO-OP `keep` under it restages the substitute
                # forever.
                if self.policy["diplomacy"] in ACCEPTING_DIPLOMACY_MODES:
                    return (find("confirm_pair", "confirm", "substitute")
                            or "confirm_pair_substitute")
                return find("keep") or ("keep" if any_enabled else None)
            # FA-S17-D6: the declaration confirm answers from its own dial.
            # `cancel` looks for the cancel/keep-the-peace arm and falls back
            # to the LAST option (the confirm arm is always offered first);
            # `proceed` reproduces the pre-Phase-4 `options[0]` answer.
            if policy_key == "declare_war":
                if str(self.policy.get("declare_war", "cancel")) == "proceed":
                    return (find("proceed", "declare", "war")
                            or (_option_id(options[0]) if options else None))
                return (find("cancel", "keep", "abort", "no")
                        or (_option_id(options[-1]) if options else None))
            if policy_key in ("war_purpose", "ultimatum"):
                answer = self.policy[policy_key]
                if answer == "defy":
                    return find("defy", "refuse") or ("defy" if any_enabled else None)
                return answer
            # IQ-4 S4: Talleyrand's mission confirm. `advisor` answers the
            # advisor's own intent; with the dial off it FALLS THROUGH to the
            # diplomacy read below — the answer it always got (mirror).
            if policy_key == "missions" and missions_mode(self.policy) == "advisor":
                picked = self._advisor_mission_choice(dialogue, options, find)
                if picked is not None:
                    return picked
            if policy_key == "missions" and missions_mode(self.policy) in ("begin", "decline"):
                picked = (find("start", "begin") if missions_mode(self.policy) == "begin"
                          else find("dismiss", "cancel", "not"))
                if picked is not None:
                    return picked

        mode = self.policy["diplomacy"]
        # GE-V (September 25, 2026): the SETTLEMENT dial. The coalition's
        # common-peace offer (`incoming_settlement_offer` + its
        # `settlement_confirm`) is answered from `--settlement` when set,
        # so an arm can sign the pacts and the bilateral sues it is handed
        # (`--diplomacy accept`) while refusing the league's turn-4 table
        # that would end every war at once — absent, it mirrors
        # `--diplomacy`, so every archived arm is byte-identical.
        if dtype in SETTLEMENT_DIALOGUE_TYPES:
            mode = settlement_mode(self.policy)
        # GE-V: `--decline-from`. An envoy from a named court is refused
        # whatever the mode — the arm conquering Hanover does not sign
        # Hanover's armistice because the dial that signs Austria's peace
        # is up. Read off the dialogue's own court fields; a dialogue that
        # names no court (the player's own confirms) is never touched.
        if self._court_declined(dialogue):
            mode = "decline"
        if mode in ("accept", "propose"):
            # NOT the constant: `first` keeps its own "take options[0]"
            # meaning here, which is the whole point of the mode.
            picked = find("accept", "agree", "yes", "sign")
            if picked is None:
                closing = self._close_unratifiable_table(
                    dtype, dialogue, options, find)
                if closing is not None:
                    return closing
        elif mode == "first":
            picked = _option_id(options[0]) if options else None
        else:  # decline
            # PC-F86 (S13e part 4, October 17, 2026): the player's OWN
            # settlement confirm — the terms the SCRIPT put on the table
            # (`proposer_nation` is the player) — follows the script, as
            # `PLAYTESTING.md` promises ("the player's own confirms are never
            # touched"): the decline dial answered it `back_out_settlement`,
            # so a scripted `seek_bilateral_peace` never sent under decline.
            # The league's own table (`--settlement decline`, GE-V) and an
            # incoming offer's chained confirm keep the dial: only a confirm
            # the player authored, under the MIRRORED mode, is confirmed.
            if (dtype == "settlement_confirm"
                    and str((self.policy or {}).get("settlement") or "") not in SETTLEMENT_MODES
                    and str(dialogue.get("caller_kind") or "player_editor") == "player_editor"
                    and str(dialogue.get("proposer_nation") or "") in (
                        "", str(getattr(self, "player_nation", None) or "France"))
                    and any(_option_id(o) == "confirm_settlement" for o in options)):
                # the table's own ENABLED ratify (FA-78: a disabled one is never
                # pressed; a PROPOSE table with none keeps the decline answer)
                return "confirm_settlement"
            # FA-72: "no" dropped — it earned nothing (decline/reject/refuse
            # cover the live vocabulary) and cost a war declaration.
            picked = find("decline", "reject", "refuse")
        if picked is None and options:
            picked = _option_id(options[-1] if mode == "decline" else options[0])
        # IQ-4: `mission` is kept OUT of this fallback. Before it had a row in
        # the table it never reached this line, and the mirror promise is
        # that the dial off answers it exactly as it was answered then.
        if (picked is None and dtype in DIALOGUE_TYPE_ANSWERS
                and DIALOGUE_TYPE_ANSWERS[dtype] != "missions" and any_enabled):
            # Known-answerable family with no options list: the endpoint
            # accepts a keyword — "decline" is the family's safe word.
            picked = "decline" if mode == "decline" else "1"
        return picked

    def _close_unratifiable_table(self, dtype, dialogue, options, find):
        """SRX-7: the closing option when this settlement table was already
        dialled harsher once in this chain and still cannot be ratified;
        None otherwise — the first time, the fallback's dial is let through
        and the table is remembered."""
        if (not UNRATIFIABLE_TABLE_CLOSES
                or dtype not in SETTLEMENT_DIALOGUE_TYPES
                or dialogue.get("can_ratify") is not False):
            return None
        table = str(dialogue.get("draft_key") or dialogue.get("war_id")
                    or _court_of(dialogue) or dtype)
        if table not in self._dialled_tables:
            if options and "harsher" in str(_option_id(options[0]) or ""):
                self._dialled_tables.add(table)
            return None
        closing = find(*_TABLE_CLOSING_WORDS)
        if closing is None:
            return None
        reason = (str(dialogue.get("ratify_blocked_reason") or "").strip()
                  or "the engine will not ratify it")
        self.last_close_reason = (
            f"still unratifiable after one harsher dial: {first_line(reason, 90)}")
        return closing

    def _advisor_mission_choice(self, dialogue, options, find):
        """IQ-4 S4 `--missions advisor`: answer Talleyrand's mission confirm
        by the advisor's stated intent (`self.mission_intent`, set just
        before it sends its own command, cleared after the drain).

        * recall → "Confirm cancel" (`cancel_mission`);
        * begin with a preferred ally (UNDERMINE) → the 1-based INDEX of the
          `start_mission` option naming that ally — every ally option shares
          the id `start_mission`, and the endpoint resolves an index exactly;
        * anything else — including a SCRIPT's own typed mission under
          advisor — "Begin mission" (`start_mission`).

        Returns None when the dialogue offers nothing the intent can press
        (the Dismiss-only refusals), and the caller falls back to the
        diplomacy read. Enabled options only (`options` is pre-filtered)."""
        intent = getattr(self, "mission_intent", None) or {}
        if intent.get("kind") == "recall":
            return find("cancel")
        ally = intent.get("ally")
        if ally:
            all_options = dialogue.get("options") or []
            for index, option in enumerate(all_options):
                if not (isinstance(option, dict) and _enabled(option)):
                    continue
                terms = option.get("terms") if isinstance(option.get("terms"), dict) else {}
                if (_option_id(option) == "start_mission"
                        and str(terms.get("target_ally", "")) == str(ally)):
                    return str(index + 1)
        return find("start")


# ═══════════════════════════════════════════════════════════════════════
# The campaign loop
# ═══════════════════════════════════════════════════════════════════════

def _flatten_enemy_phase(enemy_phase):
    """main.py ships {"nations": {name: {"actions": [...]}}, "total_actions": N}
    (fog-filtered). Flatten to one action list with the nation stamped."""
    if not isinstance(enemy_phase, dict):
        return []
    flat = []
    for nation, nation_data in (enemy_phase.get("nations") or {}).items():
        for action in (nation_data or {}).get("actions", []) or []:
            if isinstance(action, dict):
                flat.append({"nation": nation} | action)
    return flat


def peace_overture(status_payload, turn_index):
    """The `--diplomacy propose` arm (WO slice 5): ONE bilateral peace
    command per turn, or None.

    Why it exists: across every WO campaign the driver's diplomacy policy
    was `decline` on incoming and SILENT outbound, so the bilateral-peace
    path was never pressed once — and a France|Russia war that both courts
    would have signed out of sat open for thirty turns with no way to tell
    whether the engine or the harness was at fault.

    Two roads, chosen off the game's OWN honest-availability field rather
    than a copy of its rules: if this court leads a war whose
    `request_terms_state` is `available`, ask them to name terms (the
    surface the war room's counsel points at); otherwise propose peace
    directly. Both phrasings are golden-corpus rows.

    Round-robin by turn index over the sorted at-war courts, so a long run
    asks everyone and DP shortage / cooldowns / refusals all land in the
    digest as evidence instead of being engineered around. (That claim was
    FALSE as first shipped — a DP shortage stopped the run on 3 of 7 seeds
    rather than landing as evidence, because the driver re-sent a choice the
    executor had already refused. The refused-choice memory in
    `Answerer._dialogue_choice` is what makes it true; WO slice 5 review.) The driver keeps
    typed diplomacy deliberately (spec §6 never-do 12): the slice-7 Cabinet
    redirect lives in main.gd, client-side, and POST /command is the
    surface under test.
    """
    wars = ((status_payload or {}).get("active_wars") or {}).get("wars") or []
    courts = {}
    for row in wars:
        if str(row.get("status", "")) != "war":
            continue
        leader = str(row.get("opponent", "") or "")
        terms_ok = str((row.get("request_terms_state") or {}).get(
            "state", "")) == "available"
        for court in (row.get("opponents") or [leader]):
            if not court:
                continue
            courts.setdefault(str(court),
                              terms_ok and str(court) == leader)
    if not courts:
        return None
    names = sorted(courts)
    court = names[(int(turn_index) - 1) % len(names)]
    if courts[court]:
        return f"request terms from {court}"
    return f"propose peace with {court}"


# GE-2 "the client": the digest prints the END SCREEN's own blocks under each
# ending — the date and register, the Verdict's tier and three lines, the
# record, the exile epilogue — read off the SAME payload the client renders
# (`game_end.screen_payload` via GET /campaign_end). A headless arm that
# reaches an ending is then evidence about what the screen says, not only
# that it fired. False = the GE-1 one-liner alone.
THE_DIGEST_RENDERS_THE_END_SCREEN = True
# Score Finish Step 3 (Oct 2 2026): the answered interrupt's reply prints its
# muster line under the POPUP row (combat C1's reader looks for it there).
THE_DIGEST_PRINTS_THE_ANSWERED_MUSTER = True


def _end_screen_lines(row: dict) -> list:
    """The end screen's blocks, one digest line each (GE-2)."""
    summary = row.get("summary") or {}
    lines = [
        f"    ↳ {row.get('calendar_label') or 'undated'} (turn {row.get('turn')}) · "
        f"register `{row.get('register')}`"
        + (" · TERMINAL — Load / Main Menu" if row.get("terminal")
           else " · marked — the campaign continues")
    ]
    verdict = summary.get("verdict") or {}
    if isinstance(verdict, dict) and verdict.get("title"):
        lines.append(f"    ↳ THE VERDICT — {verdict.get('title')}: "
                     + " / ".join(str(ln) for ln in (verdict.get("lines") or [])))
        if verdict.get("closing"):
            lines.append(f"    ↳ {verdict['closing']}")
    totals = summary.get("totals") or {}
    if isinstance(totals, dict) and totals:
        def _n(key):
            try:
                return int(totals.get(key, 0) or 0)
            except (TypeError, ValueError):
                return 0
        lines.append(
            f"    ↳ THE RECORD — battles {_n('battles_fought')} "
            f"({_n('battles_won')} won, {_n('battles_lost')} lost) · "
            f"men lost {_n('men_lost'):,}, inflicted {_n('men_inflicted'):,} · "
            f"provinces taken {_n('provinces_taken')}, lost {_n('provinces_lost')} · "
            f"marshals fallen {_n('marshals_fallen')}, taken {_n('own_marshals_taken')} · "
            f"coalitions faced {_n('coalitions_faced')} · peaces signed {_n('peaces_signed')}")
    since = summary.get("record_since_turn")
    if since is not None:
        lines.append(f"    ↳ (the record was kept from turn {since} only)")
    # GE-3: the gold card's own blocks — the four courts, the titled count,
    # the sitting's eight turns, the final Moniteur line.
    congress_block = summary.get("congress") or {}
    if isinstance(congress_block, dict) and congress_block:
        courts = " · ".join(f"{c.get('display') or c.get('nation')} {c.get('stance')}"
                            for c in (congress_block.get("courts") or [])
                            if isinstance(c, dict))
        route = congress_block.get("route") or "congress"
        lines.append(f"    ↳ THE CONGRESS ({route}) — {courts or 'no great power remains'}"
                     f" · {congress_block.get('titled')} of "
                     f"{congress_block.get('hold_titled')} titled")
        days = [d for d in (congress_block.get("sitting") or []) if isinstance(d, dict)]
        if days:
            lines.append("    ↳ THE SITTING — " + " ".join(
                f"t{d.get('turn')}{'✓' if d.get('held') else '✗'}" for d in days))
    if summary.get("moniteur_line"):
        lines.append(f"    ↳ {summary['moniteur_line']}")
    epilogue = summary.get("epilogue") or {}
    paragraphs = epilogue.get("paragraphs") if isinstance(epilogue, dict) else None
    for i, para in enumerate(paragraphs or []):
        lead = (f"THE EXILE ({epilogue.get('variant')}) — " if i == 0 else "")
        lines.append(f"    ↳ {lead}{para}")
    return lines


def _ending_stop_due(args, seen_before: int, seen_after: int) -> bool:
    """GE-2 `--stop-on-ending`: a MARKED ending stamped since the last read
    ends the run (a Fall stops it as `game-over` before this is asked)."""
    return bool(getattr(args, "stop_on_ending", False)) and int(seen_after) > int(seen_before)


def _note_new_endings(transport, digest, seen: int) -> int:
    """GE-1 review round: the campaign's endings, read off `GET
    /campaign_end` (the one record), each new one noted once. Returns the
    new count. Never raises — a missing endpoint (an older server on the
    Mode-B road) keeps the prior count. GE-2: each new ending is followed by
    the end screen's blocks (`_end_screen_lines`)."""
    try:
        payload = transport.get("/campaign_end") or {}
    except Exception:
        return seen
    rows = [r for r in (payload.get("endings") or []) if isinstance(r, dict)]
    for row in rows[seen:]:
        digest.note(
            f"ENDING — {row.get('title')}: {row.get('cause_line')}"
            + (f" [{row.get('tier_title')}]" if row.get("tier_title") else ""))
        if THE_DIGEST_RENDERS_THE_END_SCREEN:
            for line in _end_screen_lines(row):
                digest.note(line)
    return max(seen, len(rows))


def settle_turn_cards(transport, digest, answerer, response, cap=40):
    """Row FUN, FUN-B4 ("the hand on the defence"): End Turn may answer with a
    battle's CARD — a key battle the player's marshal leads that came in the
    turn — and then nothing of the turn has happened yet. Each card (and stop)
    is answered by the `battle_hand` dial, exactly as the scan's arm 2b answers
    one, and the follow-up taken, until the reply is the turn's own: the reply
    every digest line of the turn is then read from."""
    hops = 0
    while isinstance(response, dict) and _as_dict(response.get("battle_hand")) and hops < cap:
        block = _as_dict(response.get("battle_hand"))
        answer = answerer.hand_answer(block)
        digest.popup("battle_hand", _summ(block, "state", "stop", "battle_name", "lead"),
                     str(answer["action"]))
        response = transport.post("/battle_hand", answer)
        hops += 1
    return response


def drain(transport, digest, answerer, response, strict):
    """Digest a response and answer its blockers, chaining follow-ups.

    Cycle guard (Aug-16 win campaign): two surfaces can legally answer
    each other forever. `settlement_confirm` option 1 stages a bilateral
    PAIR SUBSTITUTE; the chooser's `keep_joint_settlement` is documented
    to restore the prior dialogue — so "1" then "keep" returns exactly
    where it started. Neither is a game defect, but the pair spun 97
    popups and reported the campaign `blocked`, which reads like an
    engine fault and is not one. Answering the SAME surface with the
    SAME choice twice in one post means the policy cannot make progress:
    stop, and say so in the words of what actually happened."""
    seen = 0
    queue = [response]
    digest.recent = []
    answerer.begin_post()
    while queue and seen < MAX_ANSWERS_PER_POST:
        current = queue.pop(0)
        if THE_DIGEST_PRINTS_THE_ANSWERED_MUSTER and current is not response:
            # Score Finish Step 3 (combat C1): the reply to an answered
            # interrupt (`attack_anyway` on a contact question) carries the
            # muster block the battle opened on — the digest printed the
            # question and the battle and never the muster between them,
            # so the instrument read a muster-less fight the game had
            # mustered. One sub-line, under the POPUP line.
            _msg = str((current or {}).get("message") or "") if isinstance(current, dict) else ""
            _muster = next((ln.strip() for ln in _msg.splitlines() if "MUSTER" in ln), "")
            if _muster:
                digest._md(f"  - ↳ {_muster[:240]}")
        followups = answerer.scan(current)
        seen += len(followups)
        queue.extend(followups)

        counts = {}
        for sig in digest.recent:
            counts[sig] = counts.get(sig, 0) + 1
        looping = [s for s, n in counts.items() if n >= 2]
        if looping:
            key, summary, choice = looping[0]
            digest.note(f"⚠ ANSWER CYCLE — `{key}` ({summary}) answered "
                        f"`{choice}` {counts[looping[0]]}× in one post; the "
                        f"policy cannot resolve this surface. Stopping the "
                        f"chain.")
            digest.unknown_blockers.append(
                {"key": key, "summary": summary, "choice": choice,
                 "reason": "answer-cycle"})
            if strict:
                raise RuntimeError(f"answer cycle on {key} under --strict")
            return

    if queue and seen >= MAX_ANSWERS_PER_POST:
        digest.note(f"⚠ answer chain capped at {MAX_ANSWERS_PER_POST} "
                    f"for one post — see jsonl")
        if strict:
            raise RuntimeError("answer chain cap hit under --strict")


# SR-7d DC-3b: the digest prints the battle report's doctrine lines and its
# morale line (False = the Step-3 digest byte for byte).
THE_DIGEST_PRINTS_THE_DOCTRINE = True

# SF-AGD-1 (Step 5, October 3, 2026): the digest records what a settlement
# table STATES (`settlement_terms` rows) — False = the pre-Step-5 digest byte
# for byte. The script's own "@" clicks are grammar, not a digest change.
THE_DIGEST_STATES_THE_TERMS = True

# Step 5's exit (October 4, 2026 — an instrument correction for vassals C2):
# the digest records each satellite's end-turn loyalty tick (`loyalty` rows:
# old, new, delta, read off the end-turn response's `vassal_loyalty` events),
# so a petition's quote is read against the loyalty the tick STARTED from —
# not against a ledger that also carries the turn's battles. Records only;
# digest.md is unchanged. False = the pre-correction digest byte for byte.
THE_DIGEST_READS_THE_LOYALTY_TICK = True


def _apply_levers(specs) -> None:
    """SR-1d: `--lever MODULE:NAME=0|1` — set a backend flip lever for this run
    (after the backend import, before the first request). A malformed spec
    is an error, never a silent no-op: an arm that thinks it moved a lever
    and did not is the s16_d4 lesson."""
    import importlib
    for spec in specs or []:
        try:
            target, value = str(spec).split("=", 1)
            module_name, attr = target.split(":", 1)
        except ValueError as exc:
            raise SystemExit(f"--lever expects MODULE:NAME=0|1, got {spec!r}") from exc
        module = importlib.import_module(module_name)
        if not hasattr(module, attr):
            raise SystemExit(f"--lever: {module_name} has no lever {attr!r}")
        setattr(module, attr, value.strip().lower() in ("1", "true", "yes", "on"))


def _apply_seams(specs) -> None:
    """Pre-Deploy S13b part 3 (DDB-R3 / DDB-X3): `--seam MODULE:NAME=EXPR` —
    replace a backend FUNCTION seam for this run with `lambda *a, **k: EXPR`
    (the series arms' idiom, `tools/_ddb_s13b_series_arms.py`): the code-
    health ratchet forbids a new module lever, so a decided fix is held down
    at its seam, e.g.
    `backend.game_logic.garrison_report:detachment_capitulates=False`.
    Applied after the levers; a malformed spec, or a name that is not a
    callable, is an error, never a silent no-op.

    S14f p3 (S14E-D12, October 25, 2026): a seam may be a METHOD —
    `MODULE:Class.method=EXPR` walks the dotted name from the module
    (`backend.commands.combat_executor:CombatExecutor._defender_mean_exact=None`);
    the lambda is set on the class, so `a[0]` is the instance."""
    import importlib
    for spec in specs or []:
        try:
            target, expr = str(spec).split("=", 1)
            module_name, attr = target.split(":", 1)
        except ValueError as exc:
            raise SystemExit(f"--seam expects MODULE:NAME=EXPR, got {spec!r}") from exc
        module = importlib.import_module(module_name)
        owner = module
        *path, name = attr.split(".")
        for step in path:
            owner = getattr(owner, step, None)
            if owner is None:
                raise SystemExit(f"--seam: {module_name} has no {'.'.join(path)!r}")
        if not callable(getattr(owner, name, None)):
            raise SystemExit(f"--seam: {module_name} has no seam {attr!r}")
        setattr(owner, name, eval("lambda *a, **k: " + expr.strip(), {}))


# T0-C (CMDFEEL-13, GR-30): the top-level keys this driver READS, and the
# sidecar keys other tools read off the same script files (named, so a script
# that carries one still runs here). Anything else is refused by name — the
# blind `unrehearsed_*.json` census files carry an `orders` key, and run as
# driver scripts they played ten "end turn"s that looked like a completed arm.
# A key beginning with "_" is a note and is never read.
SCRIPT_KEYS = frozenset({
    "name", "seed", "llm", "scenario", "turns", "policy", "policy_at", "preconditions",
})
SCRIPT_SIDECAR_KEYS = frozenset({
    "dl_lines",          # tools/score_run.py / tools/_score_probes.py (the DL walk's lines)
    "clicks", "doors",   # tools/iq10_capture_payloads.py (the capture arm's UI walk)
    "hold",              # tools/hold_arm_reread.py (the HOLD arm's re-read)
})


def unknown_script_keys(script) -> list:
    """T0-C (CMDFEEL-13): the top-level keys of a script this driver would
    silently ignore — sorted, '' when every key is read (or a sidecar's, or a
    note). A script that is not an object answers `["<not an object>"]`."""
    if not isinstance(script, dict):
        return ["<not an object>"]
    return sorted(str(k) for k in script
                  if not str(k).startswith("_")
                  and k not in SCRIPT_KEYS and k not in SCRIPT_SIDECAR_KEYS)


def run(args):
    script = {}
    if args.script:
        script = json.loads(Path(args.script).read_text(encoding="utf-8"))
        # T0-C (CMDFEEL-13, GR-30): a script this driver cannot read is refused
        # by its keys, never played as empty turns.
        _unknown = unknown_script_keys(script)
        if _unknown:
            print(f"[driver] {args.script}: this driver does not read the key(s) "
                  f"{', '.join(repr(k) for k in _unknown)} and would play "
                  f"{getattr(args, 'turns', '?')} empty turns. A driver script carries "
                  f"its orders under 'turns' (the module docstring); a blind census file "
                  f"('orders') runs through tools/unrehearsed_census.py. Nothing played.",
                  file=sys.stderr)
            return 2
    # Precedence (WO-H slice 1, learned the expensive way): an EXPLICIT CLI
    # flag beats the script's own key, which beats the built-in default. The
    # old rule — script always wins — silently ignored `--seed` (making a
    # seed sweep over committed scripts impossible) and redirected `--name`
    # into the script's canonical run dir, where `--fresh` then DELETED the
    # original evidence digest. name/seed/llm default to None in argparse so
    # "explicitly passed" is distinguishable from "left at default".
    args.name = args.name or script.get("name") or "run"
    # IQ-8: `resolve_seed_plan` keeps that precedence and adds the from-save
    # rule — the save's campaign seed is the default, never `historical`.
    seed_plan = resolve_seed_plan(args, script)
    args.seed = seed_plan["dice"]
    args.env_seed = seed_plan["env"]
    args.llm = args.llm or script.get("llm") or "mock"
    # FA-40: a script that only makes sense on one scenario must be able to
    # SAY so. `scenario` was CLI-only, so `tutorial_lesson.json` could be run
    # against the 1805 campaign — silently, and the archive could not show
    # which board produced it. Same precedence as name/seed/llm: the flag
    # wins, the script fills in.
    args.scenario = args.scenario or script.get("scenario") or ""

    out_dir = Path(args.out) / args.name
    if out_dir.exists() and args.fresh:
        shutil.rmtree(out_dir)
    (out_dir / "saves").mkdir(parents=True, exist_ok=True)

    policy = resolve_policy(args, script)

    if args.http:
        transport = make_http_transport(args)
    else:
        transport = make_inprocess_transport(args, out_dir)

    # WO-H slice 1 item 6/7: the RNG record — meta.json states whether this
    # digest is a measurement or an anecdote, and exactly how the dice were
    # pinned. Mode B cannot be made deterministic from the driver (separate
    # server process); a live-parser run varies even with the RNG pinned.
    if args.http:
        rng_meta = {
            "deterministic": False,
            "scheme": ("NONDETERMINISTIC — Mode B (--http): the server "
                       "process's RNG is unreachable from the driver"),
        }
    else:
        rng_meta = {"deterministic": args.llm == "mock", "scheme": RNG_SCHEME}
        if args.llm != "mock":
            rng_meta["llm_note"] = ("NONDETERMINISTIC — live parser "
                                    "(--llm anthropic): parses vary run to "
                                    "run even with the module RNG pinned")
    rng_meta["pythonhashseed"] = os.environ.get("PYTHONHASHSEED", "(unset)")

    # IQ-8: what was ASKED, on what interpreter, on which engine — known
    # before the boot, so a run that fails to boot still records them.
    # `resolved` is a placeholder until the boot answers (null = never
    # resolved). The pre-IQ-8 flat keys below stay: `seed` is the dice label
    # the driver rolls, the rest are the requests they always were.
    provenance_meta = {}
    if META_NAMES_WHAT_WAS_PLAYED:
        provenance_meta = {
            "requested": {"seed": seed_plan["requested"],
                          "scenario": getattr(args, "scenario", None) or "",
                          "from_save": args.from_save or "",
                          "llm": args.llm},
            "resolved": None,
            "platform": platform_block(),
            "engine_revision": engine_revision(),
        }

    # FA-N89: `meta.json` recorded the run's DICE but not its WORLD. Measured
    # over the whole archive: 52 of 52 lack `scenario`, 52 of 52 lack
    # `script`. Slice 8's FA-40 then gave scripts their own `scenario` key,
    # so a run's board could be set by a file `meta.json` did not name AND by
    # a flag it did not name.
    digest = Digest(out_dir, {
        "name": args.name, "seed": args.seed, "llm": args.llm,
        "transport": transport.label, "policy": policy,
        "turns_requested": args.turns, "started": time.strftime("%Y-%m-%d %H:%M"),
        "from_save": args.from_save or "",
        "scenario": getattr(args, "scenario", None) or "",
        "script": getattr(args, "script", None) or "",
        "cheats": bool(getattr(args, "cheats", False)),
        # SR-1d: the flip levers this run set (provenance — an arm played
        # with a lever down says so in its own record).
        "levers": list(getattr(args, "lever", None) or []),
        "seams": list(getattr(args, "seam", None) or []),
        "strict": bool(getattr(args, "strict", False)),
        "rng": rng_meta,
        # FA-75/79 (slice 17): the driver revision that produced this run —
        # the attribution REPRO_L's "archive a fresh set" step exists for.
        "driver_revision": driver_revision(),
        "reload_every": int(getattr(args, "reload_every", 0) or 0),
        # DD-C: recorded only when on, so no existing run's record changes.
        **({"save_faults": True} if getattr(args, "save_faults", False) else {}),
        **provenance_meta,
    })
    answerer = Answerer(transport, digest, policy, args.strict)
    # BA-3: the day's points — every POST response's `battle_day` is read.
    rounds = RoundsPlayer(transport, digest, answerer, policy, args.strict)
    if isinstance(getattr(transport, "observers", None), list):
        transport.observers.append(rounds.observe)
    # IQ-8: every POST response feeds the action-point meter.
    meter = getattr(digest, "ap_meter", None)
    if meter is not None and isinstance(getattr(transport, "observers", None), list):
        transport.observers.append(meter.observe)
    # SF-CL-1: every POST response feeds the forecast ledger too.
    forecast = getattr(digest, "forecast", None)
    if forecast is not None and isinstance(getattr(transport, "observers", None), list):
        transport.observers.append(forecast.observe)
    # SF-DC-1: the doctrine census (opt-in). Installed BEFORE the boot so the
    # boot POST is observed too; in-process only — over --http it cannot read
    # the world and says so.
    census = None
    if getattr(args, "doctrine_census", False):
        from tools._doctrine_census import DoctrineCensus, unmeasured
        if args.http:
            digest.meta["doctrine_census"] = unmeasured(
                "--http: the census reads the in-process world")
        else:
            census = DoctrineCensus(digest, transport.backend_main).install()
            transport.observers.append(census.observe)
            digest.census = census
    # SF7 slice 7 (NPC-12 / SF5-X3): the name census (opt-in), POST and GET.
    if getattr(args, "name_census", False):
        from tools._name_census import NameCensus, unmeasured as _nc_unmeasured
        if args.http:
            digest.meta["name_census"] = _nc_unmeasured(
                "--http: the census reads the in-process world's roster")
        else:
            names = NameCensus(digest, transport.backend_main)
            transport.observers.append(names.observe)
            transport.get_observers.append(names.observe_get)
            digest.name_census = names
    # S14c part 4 (docs/EVENTS_SPEC.md §7): the moments' trace (opt-in), in
    # process only — it wraps the engine's own reads and calls through.
    if getattr(args, "moments_trace", False):
        from tools._moments_trace import MomentsTrace, unmeasured as _mt_unmeasured
        if args.http:
            digest.meta["moments_trace"] = _mt_unmeasured(
                "--http: the trace reads the in-process engine")
        else:
            digest.moments_trace = MomentsTrace(
                lambda: transport.backend_main.world).install()
    # AU-1 (AUTHORITY_CURRENCY_SPEC.md §5.8): the standing's trace (opt-in), in
    # process only — the books' writer, the direct writers and every morning,
    # read through and called through; `residual` is what no book recorded.
    if getattr(args, "standing_trace", False):
        from tools._standing_trace import StandingTrace, unmeasured as _st_unmeasured
        if args.http:
            digest.meta["standing_trace"] = _st_unmeasured(
                "--http: the trace reads the in-process store")
        else:
            digest.standing_trace = StandingTrace(
                lambda: transport.backend_main.world).install()

    # Boot ------------------------------------------------------------------
    if not args.http:
        seed_module_rng(args.seed, 0)
    if args.from_save:
        fixture = Path(args.from_save)
        target = out_dir / "saves" / fixture.name
        shutil.copy2(fixture, target)
        boot = transport.post("/load", {"filename": fixture.name})
        digest.note(f"loaded save `{fixture.name}` → "
                    f"{first_line(boot.get('message'))}")
    else:
        boot = transport.post("/new_game", {"scenario": args.scenario})
        digest.note(f"new game → {first_line(boot.get('message'))}")
    if not boot.get("success", True):
        digest.finish("boot-failed")
        print(f"[driver] boot failed: {boot.get('message')}", file=sys.stderr)
        return 2
    if META_NAMES_WHAT_WAS_PLAYED:
        # IQ-8: what the boot actually produced — read before the drain, so
        # `boot_turn` is the turn the save or the new game handed us.
        digest.meta["resolved"] = resolved_block(
            transport, boot, None if args.http else args.seed)
        digest.provenance(provenance_lines(digest.meta))
        _warning = seed_warning(digest.meta)
        if _warning:
            # ASCII on the console: a Windows console's code page cannot print
            # the warning sign, and the digest header carries the real line.
            print("[driver] " + _warning.replace("⚠ ", "").replace("—", "--")
                  .encode("ascii", "replace").decode("ascii"), file=sys.stderr)
        digest._write_meta()
    drain(transport, digest, answerer, boot, args.strict)

    save_at = {int(x) for x in args.save_at.split(",") if x.strip()} \
        if args.save_at else set()
    turn_scripts = {str(k): v for k, v in (script.get("turns") or {}).items()}
    # SFR-I6: the board each staged line needs, keyed by the line's text.
    preconditions = {str(k): v for k, v in (script.get("preconditions") or {}).items()
                     if isinstance(v, dict)}

    status = "completed"
    expeditions = ExpeditionTracker()          # FA-85
    advisor = MissionAdvisor()                 # IQ-4 S4 (`--missions advisor`)
    reload_every = int(getattr(args, "reload_every", 0) or 0)
    # DD-C (Pre-Deploy S7b): `getattr`, because tests build this Namespace by
    # hand; in-process only (the probes patch the backend's own modules).
    save_faults_on = bool(getattr(args, "save_faults", False)) and not args.http
    fault_rows: list = []
    # GE-1 review round: endings already on the record when the run starts
    # (a `--from-save` past the Verdict) are not this run's news.
    try:
        _endings_seen = len((transport.get("/campaign_end") or {}).get("endings") or [])
    except Exception:
        _endings_seen = 0
    # Row FR, Session FR-2: find 12's war-score trace (in-process only).
    _fr2_trace = (_WarScoreTrace() if getattr(args, "trace_war_score", False)
                  and not getattr(args, "http", None) else None)
    for turn_index in range(1, args.turns + 1):
        # NB: `status` is the run's finish state — this one is the payload.
        status_payload = transport.get("/status")
        current_turn = dig(status_payload, "turn", default=turn_index)
        # WO-H slice 1 item 6: the turn-boundary reseed. Identical
        # trajectories produce identical (seed, world_turn) labels, so two
        # invocations of the same script at the same seed draw the same dice
        # all campaign long.
        if not args.http:
            seed_module_rng(args.seed, current_turn)
        _start_ledger = transport.get("/ledger")
        label = dig(_start_ledger, "calendar_label", "date_label",
                    default="")
        digest.turn_header(current_turn, label)
        if getattr(args, "record_desk", False) and not args.http:
            _record_desk(digest, current_turn)
        if _fr2_trace is not None:
            _fr2_trace.turn(digest)
        # SF-NAV-1-D1's research (Step 7, October 4, 2026): `policy_at` — the
        # script's own dials change from a given LOOP on, e.g. a road that
        # refuses Austria's peace until Vienna falls and signs it after. The
        # answerer holds this same dict, so the change takes from the next
        # answer. A script without the key is byte-identical.
        for _key, _value in ((script.get("policy_at") or {})
                             .get(str(turn_index)) or {}).items():
            policy[_key] = _value
            digest.note(f"POLICY {_key} -> {_value}")
        if meter is not None:
            # IQ-8: the turn-start read the driver already makes — this turn
            # is PLAYED, and its allotment is what the ledger says it is.
            _start_body = (_start_ledger.get("ledger")
                           if isinstance(_start_ledger, dict) else None)
            meter.turn_start(current_turn, (_start_body or {}).get(
                "actions_remaining") if isinstance(_start_body, dict) else None)

        # WO-H slice 1 item 5: the letter-book, answered BEFORE the turn's
        # commands — unanswered letters lapse when the turn ends, and the
        # /command copy of envoy_digest is nulled on every enemy-phase
        # response, so GET /mailbox is where an unattended run must read it.
        mailbox = transport.get("/mailbox") or {}
        letterbook = mailbox.get("envoy_digest") or {}
        for reply in answerer.answer_envoy_digest(letterbook):
            drain(transport, digest, answerer, reply, args.strict)
        # FA-75 (B-half): the rest of the mailbox — what the letter-book
        # excludes (majors, armistices, settlement offers) — activated and
        # drained. Sited AFTER the letter-book so a routine ask never blocks
        # a major court's offer.
        answered = {int(r["mailbox_id"]) for r in (letterbook.get("items") or [])
                    if isinstance(r, dict) and r.get("mailbox_id") is not None}
        for reply in answerer.answer_mailbox_items(mailbox, answered):
            drain(transport, digest, answerer, reply, args.strict)

        # BA-3: the days the enemy opened in his phase await us now.
        rounds.turn_head(current_turn)

        # Row IC, Session 3 (`--own N`, the measure's arms; 0 = off, inert):
        # set up to N marshals ON THEIR OWN — as many as the count allows —
        # each with his own proposal typed as the player would, the man
        # farthest from the Emperor first.
        if int(getattr(args, "own", 0) or 0) > 0 and not getattr(args, "http", None):
            for line in _own_policy_lines(int(args.own), int(getattr(args, "own_at_start", 0) or 0)):
                response = transport.post("/command", {"command": line, "typed": True})
                digest.command(line, response)
                drain(transport, digest, answerer, response, args.strict)

        # Row IC, Session 3b (`--army-task`, the measure's arm; off = inert):
        # an army's task — the Army of the Rhine formed once, given its ready
        # task whenever it has none, and again while a man does not follow yet.
        if getattr(args, "army_task", False) and not getattr(args, "http", None):
            _army_sent: list = []
            for _try in range(3):
                line = _army_task_next(_army_sent)
                if not line:
                    break
                _army_sent.append(line)
                response = transport.post("/command", {"command": line})
                digest.command(line, response)
                drain(transport, digest, answerer, response, args.strict)

        # Row FR, Session FR-2 (`--battery`, find 12's measure; off = inert):
        # the battery's lines before the script's — commission Marmont, march
        # him on the nearest seen enemy corps, and (fire) bombard the largest
        # in range twice; each salvo's dead and its battle row recorded.
        if getattr(args, "battery", "") and not getattr(args, "http", None):
            _battery_sent: list = []
            for _try in range(6):
                line = _battery_next(args.battery, _battery_sent)
                if not line:
                    break
                _salvo_nation = None
                if ", bombard " in line and _fr2_trace is not None:
                    _target = _fr2_world().get_marshal(line.split(", bombard ", 1)[1])
                    _salvo_nation = getattr(_target, "nation", None)
                _before = (_fr2_trace.before_salvo(_salvo_nation)
                           if _salvo_nation else None)
                _granted = _fr2_grant(1) if line.startswith("commission ") else 0
                response = transport.post("/command", {"command": line})
                if _granted and not response.get("success"):
                    _fr2_grant(-1)
                elif _granted:
                    digest.note(f"battery: the commission's {_granted:,}g granted (both arms)")
                digest.command(line, response)
                drain(transport, digest, answerer, response, args.strict)
                if _before is not None:
                    _fr2_trace.after_salvo(digest, line, _salvo_nation, _before,
                                           fired=bool(response.get("success")))

        # SF-AGD-1: the turn's lines without the implicit end turn, read
        # ahead so the dialogue a line opens is HELD while the next line is
        # the script's own click on it.
        _lines = [t for t in turn_scripts.get(str(turn_index), [])
                  if t.strip().lower() != "end turn"]
        _line_no = 0
        for text in turn_scripts.get(str(turn_index), []):
            if text.strip().lower() == "end turn":
                continue  # implicit below
            _line_no += 1
            answerer.hold_dialogue = (_line_no < len(_lines)
                                      and _lines[_line_no].lstrip().startswith("@"))
            if text.lstrip().startswith("@"):
                response = answerer.script_click(text)
                digest.command(text, response)
                drain(transport, digest, answerer, response, args.strict)
                answerer.hold_dialogue = False
                continue
            if text in preconditions:                    # SFR-I6
                digest.precondition(text, preconditions[text],
                                    precondition_failures(transport, preconditions[text]))
            _chest = player_chest(transport)             # EA-2
            response = transport.post("/command", {"command": text})
            _after = player_chest(transport)
            digest.command(text, response)
            digest.chest_window(response, _chest, _after)
            digest.applied_bill(response)                # SF-V7: an auto-advance bills too
            expeditions.observe(text, response)          # FA-85
            # IQ1-2 review round: keep the turn's spend HIGH-WATER MARK as we
            # go. `/command` auto-ends the turn on the last action point and
            # the engine clears the tally then, so a single read before
            # `end turn` misses a purchase made with the last AP (measured).
            if not response.get("turn_advanced"):
                _seen = transport.get("/ledger")
                _seen_body = _seen.get("ledger") if isinstance(_seen, dict) else None
                digest.observe_spend(
                    (_seen_body or {}).get("economy")
                    if isinstance(_seen_body, dict) else None)
            drain(transport, digest, answerer, response, args.strict)
            rounds.after_order(response)                 # BA-3
            for reply in answerer.reward_from_rail(response):   # FA-90 (ii)
                drain(transport, digest, answerer, reply, args.strict)
        answerer.hold_dialogue = False   # SF-AGD-1: never past the script's lines

        # IQ-4 S4: the Cabinet advisor — AFTER the script's own orders (a
        # script's typed diplomacy must never be refused for want of points or
        # an envoy the harness just spent; the WO slice 5 lesson) and BEFORE
        # the peace overture, because an overture takes Talleyrand abroad and
        # every mission row reads "Talleyrand in transit" until he returns.
        # Off by default; a no-op on every run that does not pass it.
        if missions_mode(policy) == "advisor":
            advisor.turn(transport, digest, answerer, current_turn, args.strict)

        # WO slice 5: the active peace arm, drained like any other command
        # so the settlement dialogue it raises is answered by the same
        # accept-family policy.
        #
        # Sent AFTER the script's own orders (WO slice 5 review). The first
        # cut sent it first, reasoning that "a scripted campaign's commands
        # still decide the turn" — true of military orders, and exactly
        # inverted for diplomatic ones: the overture costs 3 DP and takes
        # Talleyrand out of the country, so a script's own
        # `propose peace to Austria` was refused wholesale ("Talleyrand is
        # currently en route to a foreign court") for want of points the
        # harness had just spent. Ambient runs have no script lines, so the
        # move is a no-op there — measured byte-identical.
        if policy["diplomacy"] == "propose":
            overture = peace_overture(status_payload, turn_index)
            if overture:
                response = transport.post("/command", {"command": overture})
                digest.command(overture, response)
                drain(transport, digest, answerer, response, args.strict)
                rounds.after_order(response)             # BA-3

        if turn_index in save_at:
            saved = transport.post("/save",
                                   {"save_name": f"{args.name}_t{turn_index}"})
            digest.note(f"saved `{args.name}_t{turn_index}` → "
                        f"{first_line(saved.get('message'))}")

        # IQ1-2 (5): read the chest BEFORE the turn ends. `_advance_turn_internal`
        # clears `gold_spent_this_turn`, and the driver's only two `/ledger`
        # reads were the turn header and post-end-turn — so `spent` rendered on
        # ZERO rows of all three archived IQ-1 digests, INCLUDING the spender
        # arm that bought 18,852 gold of substitutes. A sink the instrument
        # cannot see cannot be measured, and this row is the whole point of
        # IQ-1. Cheap: one GET, and only what the turn actually spent is kept.
        _pre = transport.get("/ledger")
        _pre_body = _pre.get("ledger") if isinstance(_pre, dict) else None
        _pre_econ = (_pre_body or {}).get("economy") if isinstance(_pre_body, dict) else None
        # ⚠ REVIEW ROUND — A SECOND CLEAR, NOW CLOSED. The tally is
        # cleared by `_advance_turn_internal`, and `/command` AUTO-ENDS THE
        # TURN when the last action point is spent — so a purchase made with
        # the last AP is already gone by the time this read happens, measured.
        # `turn_spend` takes the MAX of every reading taken during the turn
        # (see the per-command reads above) AND of the structured `spent` on
        # the end-turn event, which is why the flush happens after the end turn
        # rather than before it. The synthesis round killed the earlier claim
        # that the auto-advance case was "a stated limit, the figure is in the
        # banner the digest already prints" — the digest prints only the first
        # line of the message, so it was a silent hole. It is closed.
        digest.observe_spend(_pre_econ)
        if meter is not None and isinstance(_pre_body, dict):
            meter.before_end_turn(_pre_body.get("actions_remaining"))

        digest.wars(current_turn, player_wars(transport))      # SFR-I5
        _chest = player_chest(transport)                       # EA-2
        response = transport.post("/command", {"command": "end turn"})
        # FUN-B4: a battle of the turn that waits for its card is answered
        # first; the turn's own reply is what every line below reads
        response = settle_turn_cards(transport, digest, answerer, response)
        _save_turn_reply(args, out_dir, current_turn, response)     # row FUN, FUN-4
        _after = player_chest(transport)
        digest.command("end turn", response)
        digest.chest_window(response, _chest, _after)
        digest.observe_end_turn_spend(response)
        digest.applied_bill(response)                    # SF-V7
        digest.loyalty_tick(response)
        digest.turn_spend(None)
        digest.enemy_phase(_flatten_enemy_phase(response.get("enemy_phase")),
                           response.get("enemy_phase"))
        # FA-77: sited in the LOOP, not in `Answerer.scan`. Measured over 52
        # driven turns, EVERY `strategic_reports` row arrives on the end-turn
        # `/command` response and none on a drain follow-up; both sitings
        # produce byte-identical output, and the `scan` site costs 20 pin
        # failures because five stub Digests in the test files would each
        # need the new method. (`/respond_to_objection` can carry the key —
        # structurally possible, measured zero. Stated limit.)
        digest.order_progress(response.get("strategic_reports"))
        digest.trial_lines(response.get("tactical_events"))      # row IC, Session 2b
        digest.autonomous_attacks(response.get("jealousy_attacks"))
        drain(transport, digest, answerer, response, args.strict)
        # GE-1: every ending stamped since the last read is written into the
        # digest — read off the campaign's own record, not the end-turn
        # response alone (review round: an Emperor killed on an answered
        # interrupt, or a Humbled Peace ratified in the drain, was stamped
        # OUTSIDE the end-turn window and never reached the digest).
        _endings_before_turn = _endings_seen
        _endings_seen = _note_new_endings(transport, digest, _endings_seen)

        if response.get("success") is False and response.get("game_over"):
            # GE-1: the war was already over (the Emperor killed by the
            # turn's own orders) — a game over, not a blocker. The guard
            # response now carries the terminal ending (review round).
            _ending = response.get("ending") or {}
            digest.note("GAME OVER reported — stopping"
                        + (f" ({_ending.get('title')}: {_ending.get('cause_line')})"
                           if _ending else ""))
            status = "game-over"
            break

        if response.get("success") is False:
            # A blocker refused the end turn; the drain above answered
            # what it could — retry ONCE, then stop rather than spin.
            _chest = player_chest(transport)             # EA-2
            response = transport.post("/command", {"command": "end turn"})
            response = settle_turn_cards(transport, digest, answerer, response)   # FUN-B4
            _save_turn_reply(args, out_dir, current_turn, response, "retry")   # row FUN, FUN-4
            _after = player_chest(transport)
            digest.command("end turn (retry)", response)
            digest.chest_window(response, _chest, _after)
            digest.applied_bill(response)                # SF-V7
            digest.loyalty_tick(response)
            digest.enemy_phase(_flatten_enemy_phase(response.get("enemy_phase")),
                               response.get("enemy_phase"))
            digest.order_progress(response.get("strategic_reports"))
            digest.trial_lines(response.get("tactical_events"))  # row IC, Session 2b
            digest.autonomous_attacks(response.get("jealousy_attacks"))
            drain(transport, digest, answerer, response, args.strict)
            if response.get("success") is False:
                digest.note("⚠ end turn still refused after the answer "
                            "pass — stopping the run")
                status = "blocked"
                break

        ledger = transport.get("/ledger")
        # `territories` is the player's own region list (ledger.py
        # _build_territories filters on controller == player), so len()
        # is the honest conquest scoreboard. GET /ledger wraps it as
        # {"success":…, "ledger": {…}} — read that nesting explicitly
        # rather than via dig(), which would happily find some other list.
        body = ledger.get("ledger") if isinstance(ledger, dict) else None
        own = (body or {}).get("territories") if isinstance(body, dict) else None
        try:
            morning = (transport.get("/dispatch") or {}).get("dispatch") or {}
        except Exception:
            morning = {}
        # FA-75 (A-half): what lapsed and who waits — zero POSTs, zero
        # backend change; the keys were on this payload all along.
        digest.envoy_state(morning.get("lapsed_offers"),
                           morning.get("pending_envoys"),
                           morning.get("pending_envoy_count"))
        # FA-89: the School's (approximate, display-only) step.
        if response.get("tutorial_step"):
            digest.school_step(response.get("tutorial_step"))
        # FA-37 / FA-39: `threat` sat in `ledger_line`'s signature and never
        # printed. `GET /ledger` carries no `threat_level` at any depth, so
        # the recursive dig returned None on EVERY turn of every archived
        # run — 1,246 LEDGER rows across 52 digests, not one with a figure.
        #
        # FA-N87 (slice 15): slice 8 moved the read to the morning dispatch's
        # `coalition_status`, and that is STILL blank on 17 of 40 turns —
        # `_build_coalition_section` returns None below `THREAT_TENSION_MIN`
        # (30), and the blank turns are the back half of the campaign, i.e.
        # exactly the collapse the FA-D27 measurement is about. Worse,
        # `GET /dispatch` serves the STORED `last_morning_dispatch`, so it is
        # a cached artefact.
        #
        # `build_base_response` stamps a live `threat_level` on EVERY POST.
        # Read that; keep the dispatch dig as the fallback so slice 8's own
        # pin still binds.
        threat = response.get("threat_level")
        if threat is None:
            threat = dig(morning.get("coalition_status"), "threat_level",
                         "threat")
        digest.ledger_line(dig(ledger, "treasury", "gold"),
                           dig(ledger, "net_gold", "net"),
                           threat,
                           len(own) if isinstance(own, list) else None,
                           economy=(body or {}).get("economy"),
                           purses=_all_purses(transport),
                           bankrupt=(_all_bankruptcies(transport)
                                     if THE_PURSES_NAME_THE_BANKRUPT else None),
                           army=((body or {}).get("economy") or {}).get(
                               "army_strength_total"),
                           # IQ-7 R4: the web. The GET is gated too, so the
                           # lever-down run makes exactly the pre-IQ-7 calls.
                           vassals=(_vassal_loyalties(transport)
                                    if THE_DIGEST_SEES_THE_WEB else None))
        # T0-C (CMDFEEL-14): the marshals beside the chest — trust, glory,
        # vindication, envy — off the Marshal Management card. The GET is
        # gated too, so the lever-down run makes exactly the pre-T0-C calls.
        digest.marshals_line(_marshal_standing(transport)
                             if THE_DIGEST_SEES_THE_MARSHALS else None)
        # IQ-4 S4: Talleyrand's mission beside the chest — the cross-check on
        # the advisor's counts, read off the ledger the driver already holds.
        # Prints nothing while the desk is idle (every pre-IQ-4 arm).
        digest.mission_line((body or {}).get("cabinet") if isinstance(body, dict) else None,
                            beat=_mission_beat(response))
        # GE-3: the Congress's clock off the same ledger (prints nothing
        # below the gate — every pre-GE-3 arm's digest is unchanged).
        digest.congress_line((body or {}).get("congress_clock")
                             if isinstance(body, dict) else None)
        try:
            _record_morning_headline(digest, morning)
        except Exception:
            pass
        # FA-84, and it must be read PER TURN. `MAX_EVENT_LOG_SIZE` is 500
        # and the log rolls inside a 40-turn ambient run — at turn 40 the
        # earliest block still served is turn 14. A single read at the end
        # would silently lose a third of the campaign, which is the IGR-B
        # eviction trap exactly.
        try:
            log = transport.get("/campaign_log") or {}
            turns = log.get("turns")
            if isinstance(turns, list):
                # ⚠ EVERY block, not `turns[0]`. Measured at the first cut:
                # `turns[0]` is the just-BEGUN turn on 8 of 8 reads, never
                # the just-ended one FA-84 asked for, and the fog filter and
                # the IGR-B collapse re-derive the whole log against the
                # CURRENT world on every call — so blocks keep gaining events
                # after the driver has walked past them (after one end turn,
                # blocks 7, 6, 5 and 3 each gained one). 20 of 57 beats were
                # never handed to the digest and 18 reached no surface at
                # all, the whole paymaster thread among them. The per-turn
                # read still matters — the log rolls at 500 rows — but it is
                # the roll it protects against, not this. The `_seen_log_rows`
                # dedupe makes re-reading a block free.
                for block in turns:
                    digest.campaign_log((block or {}).get("events"),
                                        turn=(block or {}).get("turn"))
        except Exception as exc:
            # Not silence. This surface going dark for a whole run is
            # exactly the "absence is not evidence of absence" failure the
            # instrument exists to prevent, and a bare `pass` reported
            # `completed` with no trace of it.
            digest.note(f"⚠ campaign log unavailable this turn: "
                        f"{type(exc).__name__}: {exc}"[:200])

        if response.get("game_over"):
            digest.note("GAME OVER reported — stopping")
            status = "game-over"
            break

        # GE-2: `--stop-on-ending` — a MARKED ending (the Verdict, a Humbled
        # Peace) ends the run too, so an arm can be told "play until the
        # campaign is judged" without guessing the turn count. A Fall still
        # reports `game-over` above.
        if _ending_stop_due(args, _endings_before_turn, _endings_seen):
            digest.note("ENDING reached — stopping (--stop-on-ending)")
            status = "ending-reached"
            break

        # FA-102: the save/load round trip at the TURN BOUNDARY — after every
        # read of this turn, before the next iteration's reseed — so a
        # save-transparency defect is legible rather than absorbed. Mode A
        # only (see reload_round_trip).
        if reload_every and not args.http and turn_index % reload_every == 0:
            reload_round_trip(transport, digest, answerer, args.name,
                              current_turn, args.strict)

        # DD-C (Pre-Deploy S7b): one save/load fault at the same boundary —
        # injected, checked to reach the player and the log, reverted inside
        # the probe, then a clean autosave and its round trip.
        if save_faults_on:
            from tools import save_faults as _save_faults
            _fault = _save_faults.probe(transport, current_turn, len(fault_rows))
            fault_rows.append(_fault)
            digest.note(_save_faults.digest_line(_fault))

    if _fr2_trace is not None:
        _fr2_trace.turn(digest, final=True)
    if save_faults_on:
        from tools import save_faults as _save_faults
        (out_dir / "save_faults.json").write_text(json.dumps(
            {"rows": fault_rows, "summary": _save_faults.summary(fault_rows)},
            indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    expeditions.report(digest)                 # FA-85
    if THE_DIGEST_RECORDS_THE_LIVE_PARSER and args.llm != "mock":
        # SF-R (Step 8): which parser a live run actually reached — the key's
        # own status line (GET /config/llm) and the count of lines the model
        # read, so the OP-LIVE reader never scores a run that never got through.
        try:
            _cfg = transport.get("/config/llm") or {}
        except Exception as exc:                # an instrument records its own
            _cfg = {"error": repr(exc)[:200]}
        digest.meta["parser"] = {
            **{k: _cfg.get(k) for k in ("provider", "key_source", "live",
                                        "key_status", "error") if k in _cfg},
            "live_parses": int(digest.counters.get("live_parses", 0)),
        }
    if rounds.mode != "none" or rounds.seen():
        digest.meta["rounds"] = rounds.summary()        # BA-3
    digest.finish(status)
    print(f"[driver] {status}: {digest.md_path}")

    # WO-H slice 1 item 8: tools/playtest_runs/ is gitignored and
    # overwritten — a digest there is a local artifact, not evidence. The
    # archive copy (digest.md + meta.json, never the raw jsonl) is the
    # committed, citable record. A memo may only cite an archived digest.
    if args.archive:
        archive_dir = (REPO_ROOT / "docs" / "audits" / "playtest_digests"
                       / args.name)
        archive_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(digest.md_path, archive_dir / "digest.md")
        shutil.copy2(digest.meta_path, archive_dir / "meta.json")
        # IQ-1 IQ1-3D: the JSONL too. It was left out for a defensible reason
        # (the markdown is the readable record), and the reason stopped holding
        # the moment row IQ-1 started grading itself on machine keys: SW-0's
        # per-nation `purses` — the only instrument that makes a GR5 economy
        # claim falsifiable from an archive — and IQ1-2's `net_residual` and
        # `turn_spend` rows are jsonl-only, so every archived arm lost them and
        # the IQ1-2 pair had to be copied by hand.
        if digest.jsonl_path.exists():
            shutil.copy2(digest.jsonl_path, archive_dir / "digest.jsonl")
        print(f"[driver] archived: {archive_dir}")

    if digest.unknown_blockers and args.strict:
        return 3
    return 0


# ═══════════════════════════════════════════════════════════════════════
# IQ-4 S4 — `--missions advisor`: a France that follows the game's own
# counsel at the Cabinet (build contract §5.2). The completion item asks
# whether the mission MIX is alive when something chooses missions; before
# this arm nothing did (0 launches in 360 driven turns), so "not one type"
# measured the harness, not the game.
# ═══════════════════════════════════════════════════════════════════════

# Sept 23, 2026 (the School of War refresh): `begin` presses "Begin
# mission" on every Cabinet confirm and `decline` presses "Not now",
# independent of --diplomacy — the lesson script begins one mission
# (gather intelligence on Austria) while declining every proposal.
MISSIONS_MODES = ("off", "advisor", "begin", "decline")


def missions_mode(policy) -> str:
    """The run's mission dial. The key is ABSENT from the policy unless it
    was set (flag or script key), because the digest header prints the
    policy verbatim and every pre-IQ-4 arm must stay byte-identical. Absent
    reads as `off`, which MIRRORS `--diplomacy`: a mission confirm falls
    through to the diplomacy read, the answer it always got."""
    mode = str((policy or {}).get("missions") or "off")
    return mode if mode in MISSIONS_MODES else "off"


# ═══════════════════════════════════════════════════════════════════════
# IQ-7 "The Satellites Have a Position" — `--client-petition`: a loyal
# satellite's petition (a province or relief from tribute), GRANTED or
# REFUSED. Same idiom as `--missions`: the key is absent unless passed (the
# digest header prints the policy verbatim), and absent MIRRORS `--diplomacy`
# — accept / first / propose grant, decline refuses.
# ═══════════════════════════════════════════════════════════════════════

CLIENT_PETITION_MODES = ("grant", "refuse")


# GE-V (September 25, 2026) — `--settlement`: the coalition's common-peace
# table answered from its own dial. The two dialogue types of that road;
# a bilateral peace/armistice envoy is NOT here (it rides
# `incoming_proposal`/the bare shape and stays `--diplomacy`'s).
SETTLEMENT_DIALOGUE_TYPES = ("incoming_settlement_offer", "settlement_confirm")
SETTLEMENT_MODES = ("accept", "decline")

# SRX-7 (Score Mandate Chunk 4 reserve, Sept 26 2026): an accepting policy
# pressed "Harsher terms" on a table the engine says cannot be ratified until
# the 16-answer cap — sixteen dials on turn 7 of the AAR arm, on both trees,
# for a white peace that "claims a victory the field has not delivered". The
# first answer every archived arm gave (one harsher dial) is kept; if the
# table that dial re-shows still cannot be ratified (`can_ratify` False, no
# signing arm), the policy closes it (Back Out / withdraw / decline) and the
# digest line says why. Per answer chain: the next typed proposal gets its
# own one dial. Lever False = the unbounded dial.
UNRATIFIABLE_TABLE_CLOSES = True
_TABLE_CLOSING_WORDS = ("suspend", "back", "withdraw", "decline", "reject",
                        "close", "cancel")


def declined_courts(policy) -> frozenset:
    """GE-V: the courts whose envoys are refused whatever `--diplomacy`
    says — `--decline-from Hanover,Naples`. Empty by default, so every
    existing arm is byte-identical."""
    raw = str((policy or {}).get("decline_from") or "")
    return frozenset(c.strip() for c in raw.split(",") if c.strip())


def _court_of(dialogue) -> str:
    """The court an incoming dialogue speaks for, off its own fields (the
    producers stamp `nation` / `from_nation` / `proposer_nation` /
    `source_nation` depending on the transport); "" when it names none —
    the player's own confirms, which the decline list must never touch."""
    if not isinstance(dialogue, dict):
        return ""
    for key in ("from_nation", "proposer_nation", "source_nation", "nation"):
        value = dialogue.get(key)
        if isinstance(value, str) and value:
            return value
    if THE_DECLINE_LIST_READS_THE_STORED_SHAPE:
        # SF7-X1 (Step 7, October 4, 2026): the STORED dialogue — the shape a
        # stale answer's refusal re-carries (`diplomatic_executor`'s W6-0
        # binding returns the stored dialogue, not its popup rendering) —
        # keeps its court in `context.source_nation`, and an incoming
        # proposal's in `target_nation`. Neither was read, so on a mailbox
        # burst the re-carried envoy named no court and was SIGNED: Step 6's
        # own NAV1-H arm accepted Portugal's armistice on turn 20 under
        # `--decline-from Portugal`. `context.source_nation` is stamped only
        # by the AI's envoy producers; `target_nation` is read only on an
        # incoming proposal, so the player's own confirms (whose
        # `target_nation` is the court France writes TO) stay untouched.
        context = dialogue.get("context")
        if isinstance(context, dict):
            value = context.get("source_nation")
            if isinstance(value, str) and value:
                return value
        if str(dialogue.get("type") or "") == "incoming_proposal":
            value = dialogue.get("target_nation")
            if isinstance(value, str) and value:
                return value
    return ""


# SF7-X1: the lever for the stored-shape read above (down = the court reader
# as Step 6 shipped it).
THE_DECLINE_LIST_READS_THE_STORED_SHAPE = True


def settlement_mode(policy) -> str:
    """`accept` or `decline` for the league's settlement table. Explicit
    dial when set; otherwise the diplomacy dial's own direction, so every
    pre-GE-V arm answers the table the way it answered everything else."""
    mode = str((policy or {}).get("settlement") or "")
    if mode in SETTLEMENT_MODES:
        return mode
    diplomacy = str((policy or {}).get("diplomacy") or "decline")
    return "accept" if diplomacy in ACCEPTING_DIPLOMACY_MODES else "decline"


def client_petition_mode(policy) -> str:
    """`grant` or `refuse`. Explicit dial when set; otherwise the diplomacy
    dial's own direction (an accepting run grants, a declining run refuses),
    so every pre-IQ-7 arm answers a petition the way it answered the letter
    it rode in on."""
    mode = str((policy or {}).get("client_petition") or "")
    if mode in CLIENT_PETITION_MODES:
        return mode
    diplomacy = str((policy or {}).get("diplomacy") or "decline")
    return "grant" if diplomacy in ACCEPTING_DIPLOMACY_MODES else "refuse"


# The petition's own option labels (ai_diplomacy._build_client_petition_
# dialogue): multi-word, never a bare verb. The driver SENDS the label — the
# response endpoint resolves a full option label exactly as the typed
# terminal does — so the digest reads `→ grant the petition`, the button's
# own words, rather than an action id.
CLIENT_PETITION_LABELS = {"grant": "grant the petition",
                          "refuse": "refuse the petition"}
CLIENT_PETITION_ACTIONS = {"grant": "accept_ai_proposal",
                           "refuse": "reject_ai_proposal"}


# S14C-X3 (S14c part 2): the moment letter's own dial — `accept` or
# `decline`, absent = decline (never the diplomacy dial: a letter of the
# record is France's choice, not a court's offer).
MOMENT_MODES = ("accept", "decline")
MOMENT_ACTIONS = {"accept": "accept_ai_proposal", "decline": "reject_ai_proposal"}
MOMENT_LOG_TYPES = frozenset({"moment"})


def moment_mode(policy) -> str:
    mode = str((policy or {}).get("moment") or "")
    return mode if mode in MOMENT_MODES else "decline"


def _is_moment_surface(dialogue) -> bool:
    """A moment letter on EITHER shape the driver sees: the popup payload
    (`is_moment`, `proposal_type` "moment_letter") or the dialogue dict (the
    producer's own predicate)."""
    if not isinstance(dialogue, dict):
        return False
    if dialogue.get("is_moment") or str(dialogue.get("proposal_type") or "") == "moment_letter":
        return True
    from backend.game_logic.moments import is_moment_letter
    return bool(is_moment_letter(dialogue))


# RE-2 (RECURRING_EVENTS_SPEC.md §12): the affair's own dial — `accept` or
# `decline`, absent = decline (answered on arrival). RE-3: `lapse` leaves the
# letter STANDING, unanswered, so it lapses on its answer-by turn through the
# real lapse (`lapse_pending_offers` → `moments.lapse_default`) — the lapse
# default §16 measures the Rhine road against.
AFFAIR_MODES = MOMENT_MODES + ("lapse", "decree")
AFFAIR_LAPSE_REASON = "left to lapse (--affair lapse)"
# AU-3a: `decree` answers an Edict letter by its third answer (paid in
# authority) and every other letter by the default (decline)
AFFAIR_ACTIONS = dict(MOMENT_ACTIONS, decree="decree_ai_proposal")


def affair_mode(policy) -> str:
    mode = str((policy or {}).get("affair") or "")
    return mode if mode in AFFAIR_MODES else "decline"


def _is_affair_surface(dialogue) -> bool:
    """An AFFAIR on either shape: the payload's `register` ("affair") or an
    occurrence id (`template#n`), or the dialogue dict by the engine's own
    predicate (`moments.is_quiet_letter`)."""
    if not isinstance(dialogue, dict):
        return False
    from backend.game_logic.moments import is_occurrence, is_quiet_letter
    if str(dialogue.get("register") or "") == "affair":
        return True
    if is_occurrence(str(dialogue.get("moment_id") or "")):
        return True
    return bool(is_quiet_letter(dialogue))


def _is_client_petition_surface(dialogue) -> bool:
    """A client petition on EITHER shape the driver sees: the dialogue dict
    (the producer's own predicate, `vassal.is_client_petition`, reads
    `context.proposal_type` / `context.proposal.type`) or the popup payload
    (`is_petition`, and `proposal_type` = the petition's terms type — which
    for this family IS the stable label, never rewritten)."""
    if not isinstance(dialogue, dict):
        return False
    if dialogue.get("is_petition"):
        return True
    from backend.game_logic.vassal import (
        CLIENT_PETITION_TYPE, is_client_petition,
    )
    if str(dialogue.get("proposal_type") or "") == CLIENT_PETITION_TYPE:
        return True
    return bool(is_client_petition(dialogue))


# The wizard's OWN command text (`diplomacy_wizard.gd` `_action_to_command`):
# the advisor types exactly what the F1 row sends — the Cabinet redirect lives
# client-side, and POST /command is the surface under test. Drift-pinned
# against the .gd source by tests/test_iq4_driver_missions.py.
WIZARD_COMMANDS = {
    "mission_improve_relations": "improve relations with {nation}",
    "mission_court": "court {nation}",
    "mission_gather_intel": "gather intel on {nation}",
    "mission_reassure": "reassure {nation}",
    "mission_undermine": "undermine {nation}",
    "cancel_mission": "Talleyrand, cancel mission with {nation}",
    "propose_open_borders": "propose open borders with {nation}",
    "propose_non_aggression": "propose non aggression with {nation}",
    "propose_defensive_alliance": "propose defensive alliance with {nation}",
    "propose_alliance": "propose alliance with {nation}",
}
# The treaties a mission "prepares": the four the Court's Favour prices
# (diplomacy.COURT_FAVOUR_PROPOSAL_TYPES), as the wizard's rows.
PREPARED_TREATY_ROWS = ("propose_non_aggression", "propose_open_borders",
                        "propose_defensive_alliance", "propose_alliance")
# The counsel's machine key (`/diplomatic_preview` `recommended_mission`,
# display-only on the backend) → the Cabinet row it names.
COUNSEL_ROWS = {"COURT_NATION": "mission_court",
                "IMPROVE_RELATIONS": "mission_improve_relations"}
ADVISOR_BRANCHES = {1: "reassure an ally", 2: "follow the counsel",
                    3: "gather intelligence", 4: "undermine an alliance"}
ADVISOR_DESK_LIMIT = 12       # §5.2: no branch holds the desk longer
ADVISOR_INTEL_GAP = 8         # §5.2 branch 3: no intel mission in 8 turns
ADVISOR_REASSURE_BELOW = 50   # §5.2 branch 1: an ALLIANCE court below this
# ACCEPT, as the counsel arm reads it: [40, 50) is a counter-offer and 50 is
# where a courted treaty turns (`diplomacy.ACCEPT_SCORE`, which `_mission_counsel` prices both roads to).
ADVISOR_ACCEPT_SCORE = 50
_ALLIED_STATES = ("ALLIANCE", "DEFENSIVE_ALLIANCE")


def wizard_command(action_id, nation) -> str:
    template = WIZARD_COMMANDS.get(str(action_id))
    return template.format(nation=nation) if template else ""


def _preview_row(preview, action_id):
    for row in (preview or {}).get("actions") or []:
        if isinstance(row, dict) and row.get("action") == action_id:
            return row
    return None


def _row_available(preview, action_id) -> bool:
    row = _preview_row(preview, action_id)
    return bool(row) and row.get("available") is True


def _mission_beat(response):
    """The notice rail's last beat for the mission, off a response's
    `notifications` (display-only; the digest's cross-check)."""
    for row in (response or {}).get("notifications") or []:
        if isinstance(row, dict) and row.get("type") == "diplomatic_mission":
            details = row.get("details") if isinstance(row.get("details"), dict) else {}
            return details.get("beat")
    return None


class MissionAdvisor:
    """`--missions advisor` (IQ-4 contract §5.2). When Talleyrand is idle it
    takes the FIRST branch that applies, choosing ONLY among Cabinet rows
    `GET /diplomatic_preview?nation=X` marks available, and types the
    wizard's own command:

      1. REASSURE an ALLIANCE-state court whose relation is below 50;
      2. FOLLOW THE COUNSEL — a court whose preview carries
         `recommended_mission` (COURT or IMPROVE); smallest ACCEPT gap first,
         so the COURT/IMPROVE choice is the game's own, not the harness's;
      3. GATHER_INTEL on the at-war enemy holding the most provinces, when
         no intel mission was launched in the last 8 turns;
      4. UNDERMINE an allied pair of France's enemies.

    Limits: no branch holds the desk more than 12 consecutive turns (a recall
    benches that branch for the next pick); when the treaty a mission
    prepared reads ACCEPT, the advisor sends it — and recalls Talleyrand once
    he is HOME, never while he carries it (a recall in transit forfeits the
    Court's Favour the send snapshot is priced on). It never touches a
    mission it did not send.

    ⚠ The previews it reads are not RNG-free: the peace-class snapshot jitters
    suggested gold on the module RNG, so an advisor arm's dice diverge from
    the control arm's. Still deterministic seed-for-seed (Mode A)."""

    def __init__(self):
        self.desk = None             # the advisor's own mission, while live
        self.last_intel_turn = None
        self.benched = None          # a branch skipped on the next pick
        self.blind_noted = False

    # -- the choice: pure over its inputs, pinned with canned payloads -----
    def pick(self, categories, preview_of, nation_rows, world_turn):
        """Return {"branch", "action", "nation", "ally", "prepared"} or None."""
        categories = categories if isinstance(categories, dict) else {}
        benched, self.benched = self.benched, None

        def names(*keys):
            return sorted({str(e.get("name")) for key in keys
                           for e in categories.get(key) or []
                           if isinstance(e, dict) and e.get("name")})

        at_war = set(names("at_war"))

        if benched != 1:
            allies = sorted(
                (e for e in categories.get("treaties") or []
                 if isinstance(e, dict) and e.get("name")
                 and e.get("state") == "ALLIANCE"
                 and int(e.get("relation") or 0) < ADVISOR_REASSURE_BELOW),
                key=lambda e: (int(e.get("relation") or 0), str(e.get("name"))))
            for entry in allies:
                name = str(entry.get("name"))
                if _row_available(preview_of(name), "mission_reassure"):
                    return {"branch": 1, "action": "mission_reassure",
                            "nation": name, "ally": None, "prepared": None}

        if benched != 2:
            best = None
            for name in names("at_war", "treaties", "neutral"):
                preview = preview_of(name)
                row_id = COUNSEL_ROWS.get(str(preview.get("recommended_mission") or ""))
                if not row_id or not _row_available(preview, row_id):
                    continue
                score, prepared = self._best_proposal(preview)
                gap = ADVISOR_ACCEPT_SCORE - score
                if best is None or (gap, name) < (best["gap"], best["nation"]):
                    best = {"branch": 2, "action": row_id, "nation": name,
                            "ally": None, "prepared": prepared, "gap": gap}
            if best is not None:
                return best

        if benched != 3 and (self.last_intel_turn is None
                             or world_turn - self.last_intel_turn >= ADVISOR_INTEL_GAP):
            enemies = sorted(
                (r for r in nation_rows or []
                 if isinstance(r, dict) and str(r.get("name")) in at_war),
                key=lambda r: (-int(r.get("regions_controlled") or 0), str(r.get("name"))))
            for row in enemies:
                name = str(row.get("name"))
                if _row_available(preview_of(name), "mission_gather_intel"):
                    return {"branch": 3, "action": "mission_gather_intel",
                            "nation": name, "ally": None, "prepared": None}

        if benched != 4:
            for row in sorted((r for r in nation_rows or [] if isinstance(r, dict)),
                              key=lambda r: str(r.get("name"))):
                name = str(row.get("name"))
                if name not in at_war:
                    continue
                partners = sorted(
                    str(x.get("nation")) for x in row.get("ai_relations") or []
                    if isinstance(x, dict) and x.get("state") in _ALLIED_STATES
                    and str(x.get("nation")) in at_war)
                if partners and _row_available(preview_of(name), "mission_undermine"):
                    return {"branch": 4, "action": "mission_undermine",
                            "nation": name, "ally": partners[0], "prepared": None}
        return None

    @staticmethod
    def _best_proposal(preview):
        """(the best available proposal's score — the counsel's own reading,
        -999 when none — and the best available prepared-treaty row)."""
        score, prepared, prepared_score = -999, None, None
        for row in (preview or {}).get("actions") or []:
            if not isinstance(row, dict) or row.get("available") is not True:
                continue
            action = str(row.get("action") or "")
            if not action.startswith("propose_"):
                continue
            value = int(row.get("likelihood_score") or 0)
            score = max(score, value)
            if action in PREPARED_TREATY_ROWS and (prepared_score is None
                                                   or value > prepared_score):
                prepared, prepared_score = action, value
        return score, prepared

    # -- the turn ------------------------------------------------------------
    @staticmethod
    def _cabinet(transport):
        ledger = transport.get("/ledger")
        body = ledger.get("ledger") if isinstance(ledger, dict) else None
        cabinet = body.get("cabinet") if isinstance(body, dict) else None
        return cabinet if isinstance(cabinet, dict) else None

    def turn(self, transport, digest, answerer, world_turn, strict):
        cabinet = self._cabinet(transport)
        if cabinet is None:
            if not self.blind_noted:
                self.blind_noted = True
                digest.note("⚠ MISSION ADVISOR blind — `GET /ledger` carries no "
                            "`cabinet` (the IQ-4 ledger lever is down); it "
                            "sends nothing")
            return
        previews = {}

        def preview_of(name):
            if name not in previews:
                reply = transport.get(f"/diplomatic_preview?nation={name}")
                previews[name] = (reply if isinstance(reply, dict)
                                  and reply.get("success", True) is not False else {})
            return previews[name]

        if cabinet.get("live"):
            self._tend(cabinet, transport, digest, answerer, world_turn, strict,
                       preview_of)
            return
        self.desk = None
        listing = transport.get("/diplomatic_preview") or {}
        dledger = transport.get("/diplomatic_ledger") or {}
        rows = ((dledger.get("ledger") or {}).get("nations") or []
                if isinstance(dledger, dict) else [])
        choice = self.pick(listing.get("categories") if isinstance(listing, dict) else {},
                           preview_of, rows, world_turn)
        if choice is None:
            return
        command = wizard_command(choice["action"], choice["nation"])
        digest.note(f"MISSION ADVISOR branch {choice['branch']} "
                    f"({ADVISOR_BRANCHES[choice['branch']]}) → `{command}`")
        self._send(command, {"kind": "begin", "ally": choice.get("ally")},
                   transport, digest, answerer, strict)
        after = self._cabinet(transport)
        if after and after.get("live") and str(after.get("target")) == choice["nation"]:
            self.desk = {"branch": choice["branch"], "type": after.get("type"),
                         "target": choice["nation"], "prepared": choice.get("prepared"),
                         "sent": False}
            if choice["action"] == "mission_gather_intel":
                self.last_intel_turn = world_turn

    def _tend(self, cabinet, transport, digest, answerer, world_turn, strict,
              preview_of):
        desk = self.desk
        target = str(cabinet.get("target") or "")
        if not desk or desk["target"] != target or desk["type"] != cabinet.get("type"):
            return      # a mission the advisor did not send is never its to end
        if desk.get("sent"):
            if cabinet.get("pause_reason") != "transit":
                self._recall(cabinet, "the treaty it prepared has been answered",
                             transport, digest, answerer, strict)
            return
        prepared = desk.get("prepared")
        if prepared:
            row = _preview_row(preview_of(target), prepared)
            score = int((row or {}).get("likelihood_score") or 0)
            if row and row.get("available") is True and score >= ADVISOR_ACCEPT_SCORE:
                command = wizard_command(prepared, target)
                digest.note(f"MISSION ADVISOR: the treaty the mission prepared "
                            f"reads ACCEPT ({score}) → `{command}`; Talleyrand is "
                            f"recalled once he is home")
                self._send(command, None, transport, digest, answerer, strict)
                after = self._cabinet(transport) or {}
                if after.get("pause_reason") == "transit":
                    desk["sent"] = True
                else:
                    # Refused or never sent (cooldown, DP, a declined confirm):
                    # say so once and let the mission run on to its own end.
                    digest.note("MISSION ADVISOR: the treaty did not go out — "
                                "the mission runs on")
                    desk["prepared"] = None
                return
        held = world_turn - int(cabinet.get("started_turn") or world_turn)
        if held >= ADVISOR_DESK_LIMIT:
            self.benched = desk["branch"]
            self._recall(cabinet, f"branch {desk['branch']} has held the desk "
                                  f"{held} turns (limit {ADVISOR_DESK_LIMIT})",
                         transport, digest, answerer, strict)

    def _recall(self, cabinet, why, transport, digest, answerer, strict):
        command = str(cabinet.get("recall_command") or "")
        self.desk = None
        if not command:
            return
        digest.note(f"MISSION ADVISOR: recalling Talleyrand — {why}")
        self._send(command, {"kind": "recall"}, transport, digest, answerer, strict)

    @staticmethod
    def _send(command, intent, transport, digest, answerer, strict):
        answerer.mission_intent = intent
        try:
            response = transport.post("/command", {"command": command})
            digest.command(command, response)
            drain(transport, digest, answerer, response, strict)
        finally:
            answerer.mission_intent = None
        return response


# Row BA, BA-3 (the day's points): the `rounds` dial — what France says on a great
# battle's day (docs/PLAYTESTING.md). ABSENT from POLICY_DEFAULTS (pinned by
# tests/test_affairs_client.py); read with `policy.get("rounds", "none")`.
ROUNDS_MODES = ("none", "press", "guard", "dig_in", "break_off", "leave", "sense")
# Row FUN, FUN-B2: the dial of a battle that waits for the player's card
# (`battle_hand`). ABSENT from POLICY_DEFAULTS, like `rounds`; read with
# `policy.get("battle_hand") or "leave"` (the scan's arm 2b).
BATTLE_HAND_MODES = ("leave", "fight", "cancel")
MAX_WORDS_PER_DAY = 8


def rounds_mode(policy) -> str:
    mode = str((policy or {}).get("rounds") or "none")
    return mode if mode in ROUNDS_MODES else "none"


class RoundsPlayer:
    """BA-3: answers an open `battle_day` awaiting ours, by the `rounds` dial.

    `observe` is a transport observer: every POST response's top-level
    `battle_day` block is the day's state (never guessed), and the counters
    (days opened, words by kind, days ended by kind) are kept in every mode.
    `turn_head` (GET /battle_day: days the enemy opened in his phase) and
    `after_order` (a driver order's own response) give the words."""

    def __init__(self, transport, digest, answerer, policy, strict):
        self.transport = transport
        self.digest = digest
        self.answerer = answerer
        self.policy = policy
        self.strict = strict
        self.mode = rounds_mode(policy)
        self.turn = 0
        self.latest = {}            # enemy key -> latest block seen
        self.live = set()           # enemy keys of days seen open and not yet closed
        self.dug = set()            # days where dig_in was already given
        self.days_opened = 0
        self.words_by_kind = {}
        self.days_ended = {}
        self.day_rows = {}          # BA-4: enemy key -> a day's row until its first offer is seen
        # BA-5 (the reserve's rule, `tools/_ba5_measure.py`): every pursuit the
        # reserve paid in this run - [{turn, men, points, from}], "from" being
        # "him" (our reserve pursued his beaten lead) or "us"
        self.reserve = []
        self._watch_the_reserve()

    # -- state ------------------------------------------------------------
    def seen(self) -> bool:
        return bool(self.days_opened or self.words_by_kind)

    def summary(self) -> dict:
        out = {"mode": self.mode, "days_opened": self.days_opened,
               "words_given": sum(self.words_by_kind.values()),
               "words_by_kind": dict(sorted(self.words_by_kind.items())),
               "days_ended": dict(sorted(self.days_ended.items()))}
        if self.reserve:
            # BA-5: only where the reserve pursued (a run without one reads as before)
            out["reserve"] = {
                "days": len(self.reserve),
                "men_from_him": sum(r["men"] for r in self.reserve if r["from"] == "him"),
                "men_from_us": sum(r["men"] for r in self.reserve if r["from"] == "us"),
                "largest": max(r["men"] for r in self.reserve),
                "rows": list(self.reserve)}
        return out

    def _watch_the_reserve(self) -> None:
        """BA-5: a read-only watch on `battle_day.reserve_pursuit_men` (the ONE
        function both combat roads ask how many men the reserve takes) for the
        in-process server: what it returns is returned unchanged; a pursuit that
        took men is noted. Over HTTP the server is another process and nothing is
        watched (the tally stays empty)."""
        try:
            from backend.game_logic import battle_day as _bd
        except Exception:
            return
        inner = getattr(_bd, "reserve_pursuit_men", None)
        if inner is None:
            return
        holder = getattr(inner, "_ba5_watch", None)
        if holder is not None:
            holder["player"] = self          # one watch a process; the newest run reads it
            return
        holder = {"player": self}

        def watched(*, attacker_wins, loser):
            men, points = inner(attacker_wins=attacker_wins, loser=loser)
            player = holder.get("player")
            if men and player is not None:
                try:
                    import backend.main as _main
                    ours = getattr(loser, "nation", "") == getattr(_main.world, "player_nation", None)
                    turn = int(getattr(_main.world, "current_turn", 0) or 0)
                except Exception:
                    ours, turn = False, int(player.turn)
                player.reserve.append({"turn": turn, "men": int(men), "points": int(points),
                                       "from": "us" if ours else "him",
                                       "loser": str(getattr(loser, "name", ""))})
            return men, points

        watched._ba5_watch = holder
        _bd.reserve_pursuit_men = watched

    def _take(self, block) -> None:
        if not isinstance(block, dict) or not block.get("enemy"):
            return
        key = str(block["enemy"])
        self.latest[key] = block
        if block.get("open"):
            if key not in self.live:
                self.live.add(key)
                self.days_opened += 1
                self.day_rows[key] = {
                    "turn": self.turn, "field": block.get("field"), "enemy": key,
                    "lead": block.get("lead"), "side": block.get("side"),
                    "ours": block.get("ours"), "theirs": block.get("theirs")}
            self._day_row(key, block)
        elif key in self.live:
            self._day_row(key, block, closing=True)
            self.live.discard(key)
            self.dug.discard(key)
            ended = str(block.get("ended") or "over")
            self.days_ended[ended] = self.days_ended.get(ended, 0) + 1

    def _day_row(self, key, block, closing=False) -> None:
        """BA-4 (the key bar's measure, `tools/_ba4_measure.py`): ONE `day` row a
        day of battle met — written when its first offer is seen (how many words
        were lit for us, how many of them priced), or at its close if it never
        awaited our word. Read only; it sends nothing."""
        row = self.day_rows.get(key)
        if row is None:
            return
        chips = [c for c in (block or {}).get("chips") or [] if isinstance(c, dict)]
        if not chips and not closing:
            return
        lit = [c for c in chips if c.get("ok", True)]
        row["chips"] = len(lit)
        row["priced"] = sum(1 for c in lit if int(c.get("price") or 0) > 0)
        self.digest.record("day", **row)
        del self.day_rows[key]

    def observe(self, path, payload, body) -> None:
        if isinstance(body, dict):
            self._take(body.get("battle_day"))

    # -- the words --------------------------------------------------------
    @staticmethod
    def _lit(block, kind=None, word=None):
        for chip in block.get("chips") or []:
            if not isinstance(chip, dict) or not chip.get("ok", True):
                continue
            if kind is not None and chip.get("kind") != kind:
                continue
            if word is not None and chip.get("word") != word:
                continue
            if word is None and kind == "stand" and chip.get("word") == "leave_it":
                continue
            if chip.get("command") or chip.get("word"):
                return chip
        return None

    def _stand(self, block):
        return self._lit(block, "stand", "stand") or {
            "kind": "stand", "word": "stand", "command": "", "label": "Stand"}

    def _chip_for(self, key, block):
        """The chip (or a synthetic word) the dial gives next, or None."""
        mode = self.mode
        if mode == "sense":
            ahead = str(block.get("ahead") or "even")
            mode = {"ours": "press", "theirs": "break_off"}.get(ahead, "dig_in")
        if mode == "press":
            return self._lit(block, "press") or self._stand(block)
        if mode == "guard":
            return (self._lit(block, "guard") or self._lit(block, "press")
                    or self._stand(block))
        if mode == "dig_in":
            if key not in self.dug:
                chip = self._lit(block, "dig_in")
                if chip:
                    return chip
            return self._stand(block)
        if mode == "break_off":
            return self._lit(block, "break_off") or self._stand(block)
        if mode == "leave":
            return self._lit(block, "stand", "leave_it") or self._stand(block)
        return None

    @staticmethod
    def _snap(block):
        return (block.get("ours"), block.get("theirs"), block.get("awaits"),
                bool(block.get("open")), bool(block.get("pending")),
                len(block.get("told") or []))

    def _send(self, block, chip):
        if chip.get("command"):
            text = str(chip["command"])
            response = self.transport.post("/command", {"command": text})
            self.digest.command(text, response)
            via = "command"
        else:
            text = str(chip.get("word") or "stand")
            response = self.transport.post(
                "/battle_day/word", {"enemy": str(block.get("enemy")), "word": text})
            self.digest.command(f"[day word] {text}", response)
            via = "word"
        drain(self.transport, self.digest, self.answerer, response, self.strict)
        return text, via, response

    def answer(self, key) -> None:
        """Words on ONE day until it stops awaiting ours (or the cap)."""
        refused = set()
        for _ in range(MAX_WORDS_PER_DAY):
            block = self.latest.get(key) or {}
            if not (block.get("open") and block.get("awaits") == "ours") or block.get("pending"):
                return
            chip = self._chip_for(key, block)
            if chip is None:
                return
            sig = (chip.get("kind"), chip.get("word"), chip.get("command"))
            if sig in refused:
                chip = self._stand(block)
                sig = (chip.get("kind"), chip.get("word"), chip.get("command"))
                if sig in refused:
                    return
            before = self._snap(block)
            kind = str(chip.get("kind") or "stand")
            if kind == "dig_in":
                self.dug.add(key)
            text, via, response = self._send(block, chip)
            after_block = self.latest.get(key) or block
            if self._snap(after_block) == before:
                refused.add(sig)
            self.words_by_kind[kind] = self.words_by_kind.get(kind, 0) + 1
            reply = after_block.get("reply") or {}
            row = {
                "turn": self.turn, "field": block.get("field"), "enemy": key,
                "lead": block.get("lead"), "side": block.get("side"),
                "rounds": self.mode, "word": text, "via": via, "word_kind": kind,
                "success": response.get("success", True) is not False,
                "ours_before": block.get("ours"), "ours_after": after_block.get("ours"),
                "theirs_before": block.get("theirs"), "theirs_after": after_block.get("theirs"),
                "ahead_before": block.get("ahead"), "ahead": after_block.get("ahead"),
                "stood": "open" if after_block.get("open") else
                         str(after_block.get("ended") or "over"),
                "ended": str(after_block.get("ended") or ""),
                "reply": str(reply.get("kind") or ""),
                "pending": bool(after_block.get("pending")),
            }
            self.digest.record("round", **row)
            self.digest._md(
                f"  - ROUND {row['field']} vs {key}: {text} ({kind}) · points "
                f"{row['ours_before']}/{row['theirs_before']} -> "
                f"{row['ours_after']}/{row['theirs_after']} · ahead {row['ahead']} · "
                f"{row['stood']}" + (f" · he: {row['reply']}" if row["reply"] else ""))

    def answer_all(self) -> None:
        if self.mode == "none":
            return
        for key in list(self.latest):
            block = self.latest.get(key) or {}
            if block.get("open") and block.get("awaits") == "ours":
                self.answer(key)

    def after_order(self, response) -> None:
        """After one of the driver's own orders: its response's block first."""
        if self.mode == "none" or not isinstance(response, dict):
            return
        block = response.get("battle_day")
        if isinstance(block, dict) and block.get("open"):
            self.answer_all()

    def turn_head(self, turn) -> None:
        """The days the enemy opened in his phase (and any left standing)."""
        self.turn = int(turn) if isinstance(turn, int) else self.turn
        try:
            days = (self.transport.get("/battle_day") or {}).get("days") or []
        except Exception:
            return
        listed = set()
        for block in days:
            if isinstance(block, dict) and block.get("enemy"):
                if block.get("open"):
                    listed.add(str(block["enemy"]))
                self._take(block)
        for key in list(self.live):             # the game closed it at end turn
            if key not in listed:
                self._day_row(key, self.latest.get(key) or {}, closing=True)
                self.live.discard(key)
                self.dug.discard(key)
                self.days_ended["end_turn"] = self.days_ended.get("end_turn", 0) + 1
                (self.latest.get(key) or {})["open"] = False
        self.answer_all()


# Every decision dial a CLI flag may set, flag over script key over default.
# IQ-3 (Sept 14, 2026): `declare_war` was missing. FA-S17-D6 added the
# `--declare-war` flag and the policy key but never this row, so the flag
# was parsed and dropped — every run passing `--declare-war proceed` ran
# `cancel`, and its meta.json said so. (The default was cancel anyway, so
# runs that left the flag alone measured what they claimed.)
# IQ-4: `missions` — set in the policy ONLY when passed, so the header of
# every run that does not pass it is unchanged (see `missions_mode`).
# IQ-7: `client_petition` — same rule as `missions` (absent unless passed).
POLICY_FLAG_KEYS = ("redemption", "petition", "audience", "paradox", "rebellion",
                    "sabotage", "reward", "last_stand", "contact",
                    "declare_war", "missions", "client_petition",
                    "settlement", "decline_from", "decline_until_latch", "moment",
                    "affair", "rounds", "battle_hand")


def resolve_policy(args, script: dict) -> dict:
    """The run's decision policy: flag over script key over default."""
    policy = POLICY_DEFAULTS | (script.get("policy") or {})
    if getattr(args, "objection", ""):
        policy["objection"] = args.objection
    if getattr(args, "diplomacy", ""):
        policy["diplomacy"] = args.diplomacy
    for key in POLICY_FLAG_KEYS:
        value = getattr(args, key, "")
        if value:
            policy[key] = value
    return policy


def _record_desk(digest, turn) -> None:
    """Row FUN, Session FUN-3 (`--record-desk`): the desk as every reply carries
    it (`today.desk`), read off the played world at the turn's head — the text
    the blind reading is shown (`tools/_fun3_reading.py`). In-process only; a
    world with no desk records an empty row."""
    try:
        import backend.main as _M
        from backend.game_logic import goal_ladder as _ladder
        from backend.game_logic import today as _today
        _world = _M.game_state["world"]
        desk = _today.desk(_world) or {}
        _state = _ladder._state(_world) if _ladder.armed(_world) else {"met": {}, "passed": {}}
        met = sorted(((gid, int(row.get("turn", 0)), str(row.get("where") or ""))
                      for gid, row in (_state.get("met") or {}).items()), key=lambda r: (r[1], r[0]))
        passed = sorted((gid, int(t)) for gid, t in (_state.get("passed") or {}).items())
    except Exception as exc:
        digest.note(f"DESK unreadable: {type(exc).__name__}: {exc}")
        return
    peace = desk.get("peace") or {}
    goal = peace.get("goal") or {}
    board = peace.get("score") or {}
    digest.record(
        "desk", turn=turn,
        peace=str(peace.get("text") or ""),
        goal=str(goal.get("line") or ""),
        goal_now=str((goal.get("now") or {}).get("title") or ""),
        goal_then=str((goal.get("then") or {}).get("title") or ""),
        goal_met=int(goal.get("met", 0) or 0),
        score_head=str(board.get("head") or ""),
        score=str(board.get("line") or ""),
        war=str((desk.get("war") or {}).get("text") or ""),
        decide=[str(r.get("text") or "") for r in desk.get("decide") or [] if isinstance(r, dict)],
        decide_tiers=[int(r.get("tier", 0) or 0) for r in desk.get("decide") or [] if isinstance(r, dict)],
        shown=int(desk.get("shown", 3) or 3),
        more=int(desk.get("more", 0) or 0),
        goals_met=[list(r) for r in met],
        goals_closed=[list(r) for r in passed],
    )


def main():
    # WO-H slice 1 item 6: PYTHONHASHSEED must be pinned — hash order is
    # load-bearing (the BASELINE_SERIES runner pins it for the same reason),
    # and an "instrument fixed" claim that skipped hash seeding would still
    # be nondeterministic across shells. Re-exec with 0 when unset; the value
    # is recorded in meta.json either way.
    if os.environ.get("PYTHONHASHSEED") is None:
        import subprocess
        env = dict(os.environ, PYTHONHASHSEED="0")
        raise SystemExit(subprocess.call([sys.executable, *sys.argv], env=env))

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # name/seed/llm default to None so run() can tell "explicitly passed"
    # from "left at default" — an explicit flag beats the script's own key.
    ap.add_argument("--name", default=None)
    ap.add_argument("--turns", type=int, default=10)
    ap.add_argument("--seed", default=None)
    ap.add_argument("--llm", default=None, choices=["mock", "anthropic"])
    ap.add_argument("--scenario", default="",
                    help="allowlist name for /new_game ('' = default 1805)")
    ap.add_argument("--script", default="",
                    help="JSON script file (see module docstring)")
    ap.add_argument("--from-save", default="",
                    help="save file to load instead of /new_game")
    ap.add_argument("--http", default="",
                    help="drive a live server at this base URL instead of "
                         "in-process (its state WILL be modified)")
    ap.add_argument("--out", default=str(REPO_ROOT / "tools" / "playtest_runs"))
    ap.add_argument("--save-at", default="",
                    help="comma-separated turn numbers to POST /save at")
    ap.add_argument("--objection", default="",
                    choices=["", "trust", "insist", "compromise", "word"],
                    help="AU-3a: word = 'By my word' where the objection offers it open, else trust")
    ap.add_argument("--diplomacy", default="",
                    choices=["", "decline", "accept", "first", "propose"],
                    help="propose = France actively sues for peace (one "
                         "bilateral overture per turn) and signs what she "
                         "is offered")
    # FA slice 17 part f — the decision dials (see POLICY_DEFAULTS).
    ap.add_argument("--redemption", default="",
                    choices=["", "trial", "administrative_role", "dismiss", "grant_autonomy"],
                    help="the audience's answer: trial = a task to prove himself (the default); "
                         "grant_autonomy is the retired word, read as trial")
    ap.add_argument("--own", type=int, default=0,
                    help="row IC, Session 3: set up to N marshals on their own (their own "
                         "proposals), as many as the count allows; 0 = off")
    ap.add_argument("--own-at-start", dest="own_at_start", type=int, default=0,
                    help="row IC, Session 3: the measure's arm — the count at the start (1 unless set)")
    ap.add_argument("--army-task", dest="army_task", action="store_true",
                    help="row IC, Session 3b: the measure's arm — form the Army of the Rhine (Ney, "
                         "Davout, Soult) and keep it on its ready task (its commander on his own, "
                         "the rest following him); off = inert")
    ap.add_argument("--battery", default="", choices=["", "silent", "fire"],
                    help="row FR, Session FR-2 (find 12's measure): commission Marmont and march "
                         "him each turn toward the nearest enemy corps France can see; 'fire' "
                         "bombards the largest seen corps in range twice instead of marching, "
                         "'silent' never fires; off = inert")
    ap.add_argument("--trace-war-score", dest="trace_war_score", action="store_true",
                    help="row FR, Session FR-2: each turn's war score per war (battle points, "
                         "total, the war's dead) and every battle row as it appears, salvos marked")
    ap.add_argument("--petition", default="", choices=["", "first_enabled", "rotate", "buy"],
                    help="rotate cycles the enabled arms per petition kind (opt-in); AU-3a: buy "
                         "takes the arm priced in authority where it is open")
    ap.add_argument("--audience", default="", choices=["", "open", "ignore"],
                    help="PC15-10 B1: hear an antechamber audience when the "
                         "response names it (open, default) or leave it waiting")
    ap.add_argument("--declare-war", dest="declare_war", default="",
                    choices=["", "cancel", "proceed"],
                    help="FA-S17-D6: answer the player's own declare-war "
                         "confirmation. Default cancel — an unattended run "
                         "does not break a treaty the script never named.")
    ap.add_argument("--paradox", default="", choices=["", "honor", "break"])
    ap.add_argument("--rebellion", default="", choices=["", "accept", "invest", "garrison"])
    ap.add_argument("--sabotage", default="", choices=["", "confront", "overlook"])
    ap.add_argument("--reward", default="", choices=["", "ignore", "pay"],
                    help="pay = type the reward rail's own command once per notice")
    ap.add_argument("--last-stand", dest="last_stand", default="",
                    choices=["", "first", "fight", "breakout"])
    ap.add_argument("--contact", default="",
                    choices=["", "first", "attack", "around", "hold", "cancel"])
    # `begin` / `decline` (Sept 23, 2026) are SCRIPT-ONLY dials (the lesson
    # scripts carry them) — the CLI keeps its three arms, as pinned.
    ap.add_argument("--missions", default="", choices=["", "off", "advisor"],
                    help="IQ-4: advisor = send Talleyrand on the missions the "
                         "game's own counsel names (Cabinet rows marked "
                         "available only); off (default) answers a mission "
                         "confirm as --diplomacy does")
    ap.add_argument("--client-petition", dest="client_petition", default="",
                    choices=["", *CLIENT_PETITION_MODES],
                    help="IQ-7: answer a loyal satellite's petition (a "
                         "province or relief from tribute). Absent mirrors "
                         "--diplomacy: accept/first/propose grant, decline "
                         "refuses")
    ap.add_argument("--settlement", dest="settlement", default="",
                    choices=["", *SETTLEMENT_MODES],
                    help="GE-V: answer the league's common-peace table "
                         "(incoming_settlement_offer + settlement_confirm) "
                         "on its own dial. Absent mirrors --diplomacy. A "
                         "bilateral envoy stays --diplomacy's")
    ap.add_argument("--decline-from", dest="decline_from", default="",
                    help="GE-V: comma-separated courts whose envoys are "
                         "refused whatever --diplomacy says (the arm "
                         "conquering Hanover refuses Hanover's armistice)")
    ap.add_argument("--decline-until-latch", dest="decline_until_latch", default="",
                    help="VP1-CS (S14b part 3): refuse this court's envoys until the "
                         "Continental System's Blockade latches, then answer its first "
                         "qualifying offer by --diplomacy. Absent = every arm unchanged")
    ap.add_argument("--moment", dest="moment", default="", choices=["", *MOMENT_MODES],
                    help="S14c: how a moment letter of the record is answered — accept "
                         "or decline (absent = decline, the letter's own lapse; never "
                         "mirrors --diplomacy). Absent = every arm unchanged")
    ap.add_argument("--affair", dest="affair", default="", choices=["", *AFFAIR_MODES],
                    help="RE-2: how an affair of state is answered — accept or decline "
                         "(absent = decline, answered on arrival; never mirrors --moment or "
                         "--diplomacy); RE-3: lapse = the letter left standing to lapse on "
                         "its answer-by turn; AU-3a: decree = the Edicts' third answer where the "
                         "letter offers it open, else decline. Absent = every arm unchanged")
    ap.add_argument("--rounds", dest="rounds", default="", choices=["", *ROUNDS_MODES],
                    help="BA-3: what France says on a great battle's day (the day's points) — "
                         "press / guard / dig_in / break_off / leave, or sense (read who is "
                         "ahead: press, break off or dig in); none = silent, the game closes "
                         "an unanswered day at end turn. Absent = every arm unchanged")
    ap.add_argument("--battle-hand", dest="battle_hand", default="", choices=["", *BATTLE_HAND_MODES],
                    help="FUN-B2: how a key battle that waits for France's card is answered — "
                         "leave (the lead commands the whole day, no stop), fight (the card as "
                         "filled in and no word at any stop: the Guard is never sent in), "
                         "cancel (the attack called off). Absent = leave")
    ap.add_argument("--stop-on-ending", dest="stop_on_ending", action="store_true",
                    help="GE-2: stop the run when a MARKED ending (the Verdict, "
                         "a Humbled Peace) is stamped; a Fall stops it anyway")
    ap.add_argument("--reload-every", dest="reload_every", type=int, default=0,
                    help="FA-102: save+load every N turns at the turn boundary "
                         "(Mode A only); the re-raised questions are digested")
    ap.add_argument("--save-faults", dest="save_faults", action="store_true",
                    help="DD-C (Pre-Deploy S7b): one save/load fault a turn at "
                         "the turn boundary — a full disk, an unserializable "
                         "marshal field, a truncated file — each checked to "
                         "reach the player and the log; writes save_faults.json "
                         "(Mode A only; tools/save_faults.py)")
    ap.add_argument("--cheats", action="store_true",
                    help="arm DEBUG_MODE for the run (cheat commands work)")
    ap.add_argument("--strict", action="store_true",
                    help="unknown blockers / capped answer chains fail the run")
    ap.add_argument("--verbose", action="store_true",
                    help="let the backend console print to stdout instead of "
                         "server_console.log")
    # SR-1d (September 26, 2026): a flip lever set IN THE RUN, so a subprocess
    # arm can play a board a slice's lever has moved off — `MODULE:NAME=0|1`,
    # repeatable, applied right after the backend import and recorded in
    # meta.json (an instrument's dial, never a game config surface).
    ap.add_argument("--seam", action="append", default=[], metavar="MODULE:NAME=EXPR",
                    help="hold a backend function seam down for this run, e.g. "
                         "backend.game_logic.garrison_report:detachment_capitulates=False")
    ap.add_argument("--lever", action="append", default=[], metavar="MODULE:NAME=0|1",
                    help="set a backend flip lever for this run, e.g. "
                         "backend.game_logic.ai_diplomacy:THE_LEAGUE_TREATS_WHEN_SPENT=0")
    # SF-DC-1 "Nothing unnamed" (Score Finish Step 7, October 4, 2026): the
    # doctrines' T9 drift pin + T10 unnamed-effect census as one in-process
    # observer (`tools/_doctrine_census.py`). Off by default: it wraps four
    # engine methods for the run, and every other digest stays byte-identical.
    ap.add_argument("--name-census", action="store_true",
                    help="run the NPC-12 / SF5-X3 name census: every rendered "
                         "string, POST and GET, read for a raw roster key "
                         "(tools/_name_census.py)")
    ap.add_argument("--doctrine-census", action="store_true",
                    help="run the SF-DC-1 doctrine census (T9 drift + T10 unnamed "
                         "effects) on an in-process run; the summary lands in "
                         "meta.json and at the digest's foot")
    ap.add_argument("--moments-trace", dest="moments_trace", action="store_true",
                    help="trace the moments' mornings and answers on an in-process "
                         "run (tools/_moments_trace.py); the verdict lands in meta.json")
    ap.add_argument("--standing-trace", dest="standing_trace", action="store_true",
                    help="trace the lord's authority on an in-process run — a morning row "
                         "per turn, a move row per write, the residual no book recorded "
                         "(tools/_standing_trace.py); the verdict lands in meta.json")
    ap.add_argument("--fresh", action="store_true",
                    help="delete the run directory first")
    ap.add_argument("--save-turn-replies", dest="save_turn_replies", action="store_true",
                    help="write each End Turn's reply (after its battle cards are answered) to "
                         "<out>/<name>/turn_replies/turn_NN.json (row FUN, Session FUN-4: the turn "
                         "diet's measure reads what a turn tells)")
    ap.add_argument("--record-desk", dest="record_desk", action="store_true",
                    help="record the desk (THE PEACE, NEXT GOAL, the turn-44 board, THE WAR, "
                         "TO DECIDE) at each turn's head as a `desk` row in digest.jsonl — "
                         "in-process only (row FUN, Session FUN-3: the blind reading's text)")
    ap.add_argument("--archive", action="store_true",
                    help="copy digest.md + meta.json to docs/audits/"
                         "playtest_digests/<name>/ — the committed, citable "
                         "record (memos may only cite archived digests)")
    args = ap.parse_args()
    raise SystemExit(run(args))


if __name__ == "__main__":
    main()
