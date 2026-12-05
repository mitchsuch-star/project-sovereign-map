"""Save/Load manager for game state persistence.

Handles all file I/O for save games: manual save, manual load, autosave,
listing saves, and deleting saves.

Save format:
{
    "metadata": {
        "format_version": 3,
        "save_name": "...",
        "saved_at": "ISO-8601",
        "turn": int,
        "calendar_label": "...",       # HC-0, "" without an anchor
        "player_nation": "...",
        "campaign_seed": "...",        # AI-0b display copy
        "ending": {...} | null         # GE-1 R6: the compact ending
    },
    "world_state": { ... }  # Output of world.to_dict()
}

The hard part (serialization) is already done — WorldState.to_dict()/from_dict()
handle all nested objects (marshals, regions, trust, strategic orders, etc.)
with .get(key, default) for backward compatibility.

DD-C "Nothing fails silently" (Pre-Deploy S7b, October 12, 2026): every way
a save or a load can fail is a typed `SaveError` RAISED by the stage that
met it — the folder, the world's own `to_dict`, the write, the read, the
parse, the rebuild — and CONVERTED at the door the caller used (`save_game`,
`load_game`, `autosave`, `write_final_save`, `delete_save`, `list_saves`):
logged at WARNING with its site (`backend/errors.py`) and handed back as a
sentence the player can act on, a filename at most and never a path. The
doors keep FA-S15-2's contract — none of them raises, because a save is never
allowed to break the turn it rides — so no caller has anything to remember.
"""

import errno
import json
import os  # noqa: E402 - used in atomic save write
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, List, Dict, Tuple

from backend.models.world_state import WorldState
from backend import notifications
from backend.errors import report


def _resolve_save_dir() -> Path:
    """Resolve where saves live (Aug 2026 shippable-build P0).

    A bare ``Path("saves")`` is CWD-relative — fine for the dev repo, but a
    frozen (PyInstaller) build writes saves wherever the exe happened to be
    launched from: Desktop, a zip-extract temp dir, Program Files (where the
    write may silently fail). Precedence:

    1. ``INK_IRON_SAVE_DIR`` env — explicit override, wins everywhere.
    2. Frozen build (``sys.frozen``) — ``%APPDATA%/InkAndIron/saves`` on
       Windows, ``~/.ink_iron/saves`` where APPDATA is absent.
    3. Dev default — repo-relative ``saves/`` (unchanged; the whole test
       suite patches ``backend.save_manager.SAVE_DIR`` and keeps working).
    """
    env_dir = os.getenv("INK_IRON_SAVE_DIR")
    if env_dir:
        return Path(env_dir)
    if getattr(sys, "frozen", False):
        appdata = os.getenv("APPDATA")
        if appdata:
            return Path(appdata) / "InkAndIron" / "saves"
        return Path.home() / ".ink_iron" / "saves"
    return Path("saves")


SAVE_DIR = _resolve_save_dir()
AUTOSAVE_FILENAME = "autosave.json"
# Format history (DEF-2 — every bump invalidates older saves with a clear
# message rather than a silent crash):
#   1 — 13-region map
#   2 — 19-region map (pre-Europe-cutover)
#   3 — 126-province Europe map cutover (Map Slice 5); region keys changed
FORMAT_VERSION = 3
# (Aug 2026 health-check audit: the dead `MAX_MANUAL_SAVES = 10` constant was
# removed — no code ever enforced a manual-save cap; if a cap is wanted it
# belongs in save_game with an oldest-non-autosave prune, as its own slice.)


def ensure_save_dir():
    """Create saves directory if it doesn't exist.

    parents=True: the frozen-build location (%APPDATA%/InkAndIron/saves)
    is two levels deep on first run.
    """
    SAVE_DIR.mkdir(parents=True, exist_ok=True)


class SaveError(Exception):
    """A save or a load that failed, in the player's words (DD-C).

    `message` is the sentence the player reads; `reason` is its clause alone
    (the autosave's rail row reads it); `kind` names the class (`disk_full`,
    `permission`, `folder`, `unserializable`, `write`, `missing`, `read`,
    `corrupt`, `not_a_save`, `version`, `rebuild`, `delete`, `unexpected`);
    `site` is the report's; `detail` reaches the log only (which part of the
    state could not be written down)."""

    def __init__(self, message: str, *, kind: str, site: str, reason: str = "",
                 detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.site = site
        self.reason = reason or message
        self.detail = detail

    def __str__(self) -> str:
        return f"{self.message} [{self.detail}]" if self.detail else self.message


SAVE_FAILED_HEAD = "Save failed — "
LOAD_FAILED_HEAD = "Load failed — "
UNSERIALIZABLE_REASON = ("Part of the campaign could not be written down. This is "
                         "a bug; the server log names the part.")


def _sentence(head: str, reason: str) -> str:
    return head + reason[:1].lower() + reason[1:]


def _os_words(exc: OSError) -> str:
    """What the OS said, never the path it said it about."""
    if exc.strerror:
        return str(exc.strerror)
    if exc.args and isinstance(exc.args[0], str):
        return exc.args[0]
    return type(exc).__name__


def _os_failure(exc: OSError, head: str, site: str, verb: str) -> SaveError:
    """A full disk, a refused folder, or the OS's own words for anything else."""
    code = getattr(exc, "errno", None)
    if code in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)):
        kind, reason = "disk_full", "The disk is full. Free some space and save again."
    elif isinstance(exc, PermissionError) or code in (
            errno.EACCES, errno.EPERM, getattr(errno, "EROFS", errno.EACCES)):
        kind, reason = "permission", (
            "The saves folder cannot be written to (permission denied).")
    else:
        kind, reason = ("write" if verb == "written" else "read"), (
            f"The file could not be {verb} ({_os_words(exc)}).")
    return SaveError(_sentence(head, reason), kind=kind, site=site, reason=reason)


def _unexpected(exc: BaseException, head: str, site: str) -> SaveError:
    reason = (f"An unexpected error stopped it ({type(exc).__name__}). The "
              "server log has the details.")
    return SaveError(_sentence(head, reason), kind="unexpected", site=site, reason=reason)


def first_unserializable(value: Any, path: str = "world_state", _seen=None) -> str:
    """The first value JSON cannot write, named by its path —
    `world_state.marshals.Ney.original_nation (object)` — or "" (the log's
    `detail`, so a P1 like FA-S15-1 names its own field)."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return ""
    seen = _seen if _seen is not None else set()
    if id(value) in seen:
        return f"{path} (a circular reference)"
    if isinstance(value, dict):
        seen.add(id(value))
        for key, item in value.items():
            if not (key is None or isinstance(key, (str, bool, int, float))):
                return f"{path}[{key!r}] (a {type(key).__name__} key)"
            found = first_unserializable(item, f"{path}.{key}", seen)
            if found:
                return found
        seen.discard(id(value))
        return ""
    if isinstance(value, (list, tuple)):
        seen.add(id(value))
        for i, item in enumerate(value):
            found = first_unserializable(item, f"{path}[{i}]", seen)
            if found:
                return found
        seen.discard(id(value))
        return ""
    return f"{path} ({type(value).__name__})"


def _failed(err: SaveError, *, reported: bool = False, **extra) -> Dict:
    """A door's failure: reported at WARNING with its site (every time — a
    save is a player's own act), handed back as the sentence."""
    if not reported:
        report(err, err.site, every=True)
    return {"success": False, "message": err.message, **extra}


def _ensure_folder() -> None:
    """Stage 1: the saves folder (FA-S15-2's two measured triggers — a locked
    directory, and a FILE where the folder should be)."""
    site = "save_manager.save_game: the saves folder"
    try:
        ensure_save_dir()
    except (FileExistsError, NotADirectoryError) as exc:
        reason = "The saves folder could not be created: a file stands where it should be."
        raise SaveError(_sentence(SAVE_FAILED_HEAD, reason), kind="folder",
                        site=site, reason=reason) from exc
    except OSError as exc:
        raise _os_failure(exc, SAVE_FAILED_HEAD, site, "written") from exc


def _save_data(world: WorldState, save_name: str) -> Dict:
    """Stage 2: the dict — FA-S15-1's `delattr` failed HERE, in the world's
    own `to_dict`, on every save for the rest of the campaign."""
    try:
        return {
            "metadata": {
                "format_version": FORMAT_VERSION,
                "save_name": save_name,
                "saved_at": datetime.now(timezone.utc).isoformat(),
                "turn": int(world.current_turn),
                # HC-0: dated save-slot label ("" without an anchor —
                # the menu renders it only when non-empty).
                "calendar_label": world.get_calendar_label(),
                "player_nation": world.player_nation,
                # AI-0b display affordance: the campaign's seed on the save
                # slot (the authoritative copy rides world_state.campaign_seed).
                "campaign_seed": str(
                    getattr(world, "campaign_seed", "historical")),
                # GE-1 R6: the ending stamped on the slot — the TERMINAL one
                # when the campaign has fallen, else the latest marked one
                # (the Verdict, a Humbled Peace), else None. Display copy;
                # the authoritative record rides `world_state.endings`.
                "ending": _slot_ending(world),
            },
            "world_state": world.to_dict()
        }
    except Exception as exc:
        raise SaveError(_sentence(SAVE_FAILED_HEAD, UNSERIALIZABLE_REASON),
                        kind="unserializable",
                        site="save_manager.save_game: reading the world",
                        reason=UNSERIALIZABLE_REASON) from exc


def _to_the_disk(handle) -> None:
    """WS-4 (the weak-spot review, November 14, 2026): the bytes reach the
    disk BEFORE the rename puts them in the slot's place. Without it the
    rename can outlive a power cut that the data did not — the slot (the
    autosave is written over every turn) is then an empty or half-written
    file, and the save it replaced is gone. The flush is the write itself (a
    full disk fails here, as it did at close); the sync is best-effort — a
    file system that refuses it must not fail a save that was written."""
    handle.flush()
    try:
        os.fsync(handle.fileno())
    except (OSError, ValueError, AttributeError) as exc:
        report(exc, "save_manager.save_game: syncing the file to the disk")


def _write(filepath: Path, save_data: Dict) -> None:
    """Stage 3: the atomic write — a temp file, then the rename, so a failure
    never leaves the slot half-written (the previous save stays whole).
    `json.dump` streams into the file: a value JSON cannot write fails here."""
    site = "save_manager.save_game: writing the file"
    tmp_path = filepath.with_suffix('.tmp')
    try:
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(save_data, f, indent=2)
            _to_the_disk(f)
        os.replace(str(tmp_path), str(filepath))
    except Exception as exc:
        _discard(tmp_path)
        if isinstance(exc, OSError):
            raise _os_failure(exc, SAVE_FAILED_HEAD, site, "written") from exc
        if isinstance(exc, (TypeError, ValueError, RecursionError)):
            raise SaveError(_sentence(SAVE_FAILED_HEAD, UNSERIALIZABLE_REASON),
                            kind="unserializable", site=site,
                            reason=UNSERIALIZABLE_REASON,
                            detail=first_unserializable(save_data.get("world_state"))) from exc
        raise


def _discard(tmp_path: Path) -> None:
    try:
        if tmp_path.exists():
            tmp_path.unlink()
    except OSError as exc:
        report(exc, "save_manager.save_game: removing the half-written file")


RESERVED_NAME_REASON = "That name belongs to the autosave. Choose another."
EMPTY_NAME_REASON = "Name the save first."


def reserved_name_refusal(safe_name: str) -> str:
    """WS-4 (the weak-spot review, November 14, 2026): the sentence that
    refuses a MANUAL save its file name, or "". The autosave's slot is the
    autosave's: `save autosave` (typed, or sent to /save) wrote the player's
    named save into autosave.json, and the next end of turn wrote over it
    without a word — the save dialog alone refused the name (`save_dialog.gd`,
    the same sentence). A name that leaves no file stem is refused too (it
    wrote `.json`)."""
    stem = str(safe_name or "").strip()
    if not stem:
        return _sentence(SAVE_FAILED_HEAD, EMPTY_NAME_REASON)
    if stem.lower() == Path(AUTOSAVE_FILENAME).stem.lower():
        return _sentence(SAVE_FAILED_HEAD, RESERVED_NAME_REASON)
    return ""


def save_game(world: WorldState, save_name: str = "Quicksave", filepath: Optional[Path] = None) -> Dict:
    """
    Save game state to JSON file.

    Args:
        world: Current WorldState
        save_name: Display name for the save
        filepath: Optional explicit path. If None, auto-generates in SAVE_DIR.

    Returns:
        {"success": True/False, "message": str, "filepath": str} — and NEVER
        raises (FA-S15-2: a raise here destroyed four keys of the end-turn
        response on both turn roads, and the typed `save <name>` command
        returns this dict straight to the player). A failure is a
        `SaveError` from one of the three stages, reported and turned into
        its sentence here.
    """
    try:
        if filepath is None:
            # Auto-generate filename from save name
            safe_name = "".join(c if c.isalnum() or c in "- _" else "_" for c in save_name)
            _refused = reserved_name_refusal(safe_name)   # WS-4: the autosave's slot
            if _refused:
                return {"success": False, "message": _refused, "filepath": ""}
            filepath = SAVE_DIR / f"{safe_name}.json"
        _ensure_folder()
        save_data = _save_data(world, save_name)
        _write(filepath, save_data)
    except SaveError as err:
        return _failed(err, filepath="")
    except Exception as exc:    # the door never raises (FA-S15-2)
        report(exc, "save_manager.save_game: an unexpected failure", every=True)
        site = "save_manager.save_game: an unexpected failure"
        return _failed(_unexpected(exc, SAVE_FAILED_HEAD, site), reported=True, filepath="")
    return {"success": True, "message": f"Game saved: {save_name}", "filepath": str(filepath)}


def load_game(filepath: Path) -> Dict:
    """
    Load game state from JSON file.

    Returns:
        {"success": True/False, "message": str, "world": WorldState or None,
        "metadata": dict} — and NEVER raises: a failure is a `SaveError` from
        one of the stages (the read, the parse, the version, the rebuild),
        reported and turned into its sentence here. The caller's running
        campaign is untouched by a failed load (the route swaps the world
        only on success).
    """
    metadata: Dict = {}
    try:
        save_data = _read(filepath)
        metadata = save_data.get("metadata", {})
        world_data = save_data.get("world_state")
        _check_version(metadata)
        if world_data is None:
            raise SaveError("Invalid save file: no world_state", kind="not_a_save",
                            site="save_manager.load_game: reading the file")
        world = _rebuild(world_data, filepath)
    except SaveError as err:
        keep = metadata if err.kind in ("version", "not_a_save") else {}
        return _failed(err, world=None, metadata=keep)
    except Exception as exc:    # the door never raises
        report(exc, "save_manager.load_game: an unexpected failure", every=True)
        site = "save_manager.load_game: an unexpected failure"
        return _failed(_unexpected(exc, LOAD_FAILED_HEAD, site), reported=True,
                       world=None, metadata={})
    return {"success": True, "message": f"Loaded: {metadata.get('save_name', 'Unknown')}", "world": world, "metadata": metadata}


def _read(filepath: Path) -> Dict:
    """Stage 1: the file, as JSON. A truncated or damaged file is `corrupt`
    — the word the Load menu and the client both say."""
    site = "save_manager.load_game: reading the file"
    if not filepath.exists():
        reason = f"Save file not found: {filepath.name}"
        raise SaveError(_sentence(LOAD_FAILED_HEAD, reason), kind="missing",
                        site=site, reason=reason)
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            save_data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        reason = ("The save file is corrupt and cannot be read; it may have been "
                  "cut short while it was written.")
        raise SaveError(_sentence(LOAD_FAILED_HEAD, reason), kind="corrupt",
                        site=site, reason=reason) from exc
    except OSError as exc:
        raise _os_failure(exc, LOAD_FAILED_HEAD, site, "read") from exc
    if not isinstance(save_data, dict):
        reason = "This file is not a campaign save."
        raise SaveError(_sentence(LOAD_FAILED_HEAD, reason), kind="not_a_save",
                        site=site, reason=reason)
    return save_data


def _check_version(metadata: Dict) -> None:
    """Stage 2 — the hard break: reject saves that predate the current map
    (DEF-2). v1 = 13-region map, v2 = 19-region map; the 126-province Europe
    cutover (format v3) changed every region key, so older saves cannot load
    — fail with a clear versioned message, never crash. Aug 2026
    health-check audit: coerce defensively (a null/string format_version used
    to raise TypeError into the generic "Load failed: '<' not supported…"
    handler) and reject NEWER saves too — feeding a future-format save to
    from_dict mis-loads silently."""
    site = "save_manager.load_game: the format version"
    try:
        save_version = int(metadata.get("format_version") or 1)
    except (TypeError, ValueError):
        save_version = 0
    if save_version < FORMAT_VERSION:
        raise SaveError(
            f"This save (format v{save_version}) predates the "
            f"126-province Europe map (format v{FORMAT_VERSION}) "
            "and is incompatible with the current version.",
            kind="version", site=site)
    if save_version > FORMAT_VERSION:
        raise SaveError(
            f"This save (format v{save_version}) was written by a "
            f"NEWER version of the game (this build reads "
            f"v{FORMAT_VERSION}). Update the game to load it.",
            kind="version", site=site)


def _rebuild(world_data: Dict, filepath: Path) -> WorldState:
    """Stage 3: the campaign, rebuilt — `from_dict`, the backfills, the
    reconciles, the fog. Any failure in here is a bug in the save or the
    loader, never the player's, and the sentence says so."""
    try:
        return _rebuild_world(world_data, filepath)
    except Exception as exc:
        reason = (f"The campaign in this save could not be rebuilt "
                  f"({type(exc).__name__}). This is a bug; the server log has the "
                  "details. Your current campaign is untouched.")
        raise SaveError(_sentence(LOAD_FAILED_HEAD, reason), kind="rebuild",
                        site="save_manager.load_game: rebuilding the campaign",
                        reason=reason) from exc


def _rebuild_world(world_data: Dict, filepath: Path) -> WorldState:
    # DEF-14 (Sept 24, 2026): nine provinces were renamed to where the
    # art paints them. A save written before carries the old names, so
    # it is renamed on the RAW dict, before `from_dict`: the registry
    # reconciles below (and inside `from_dict`) only run on a world whose
    # every province the registry knows.
    from backend.models.world_state import rename_provinces_in_save_data
    rename_provinces_in_save_data(world_data)

    world = WorldState.from_dict(world_data)

    # GE-1 R7: a save written before GE-1 carries no `campaign_end`, so
    # an in-flight 1805 campaign would load with its endings unarmed and
    # never end. Backfilled from the AUTHORED block of the scenario the
    # save names (the IGR-E / EB-2 backfill precedent) — never a copy of
    # the numbers here. A scenario that authors no block stays unarmed.
    _backfill_campaign_end(world)
    # SR-5r RF-0 (REFORMS_SPEC §10): a save written before the laws
    # carries no `reforms` store; an in-flight 1805 campaign is armed
    # with the scenario's authored decks, nothing in force.
    _backfill_reforms(world)
    _backfill_doctrines(world)
    # VD-C (Step 5): a pre-VD-C save carries no authored contingent
    # commanders; an in-flight 1805 campaign is armed with the
    # scenario's table (a raised contingent would otherwise take the
    # generic "<Adjective> Contingent" name).
    _backfill_contingent_commanders(world)
    # S14k K2: a pre-S14k save of the 1805 campaign gains the benches its
    # scenario NOW authors for the courts that had none (Hanover's
    # Wallmoden, Switzerland's Wattenwyl ...) — never overwriting a bench the
    # save already carries.
    _backfill_court_benches(world)
    # VP-1 (S14b): a pre-VP-1 save of a scenario that NOW authors the
    # Emperor's designs is armed with them, a fresh state (no road).
    _backfill_imperial_designs(world)
    # S14c (docs/EVENTS_SPEC.md §3.5): a pre-S14c save of a scenario that
    # authors the moments gains them, resolved with its own seed; a window
    # closed by the save turn is `passed(before_save)` — nothing retroactive.
    _backfill_moments(world)
    # RE-1 (docs/RECURRING_EVENTS_SPEC.md §11): a pre-RE save whose scenario
    # NOW authors the recurring deck gains it, every streak at 0, its first
    # letter no sooner than the save turn + 3 — nothing retroactive.
    _backfill_affairs(world)
    # DY-2 (docs/DYNAMISM_SPEC.md §4): a pre-Tier-5 save whose scenario NOW
    # authors the Questions of Europe gains the block, its latch empty.
    _backfill_questions(world)
    # DY-4 (docs/DYNAMISM_SPEC.md §5): a pre-Tier-6 save whose scenario NOW
    # authors the Awakening gains the store, every people at 0.
    _backfill_awakening(world)
    # FUN-2 (row FUN, "conquest with a cost"): a pre-FUN-2 save whose
    # scenario NOW authors the fear rules gains them, every court at 0.
    _backfill_fear(world)
    # DY-6 (docs/DYNAMISM_SPEC.md §6): a pre-Tier-8 save whose scenario NOW
    # authors the crowns gains the store (the princes, the legitimists).
    _backfill_crowns(world)
    # Row FUN, Session FUN-3: a pre-FUN-3 save whose scenario NOW authors the
    # goal ladder gains it — every goal already met stamped done, nothing paid.
    _backfill_goals(world)
    # Row FUN, Session FUN-B1: a save from before the field, whose scenario NOW
    # authors the `battlefield` block, fights its battles on the field.
    _backfill_battlefield(world)
    # Session G4 (docs/DYNAMISM_SPEC.md §7d): the deck rides the save, so a
    # campaign saved before the proclamation bar gains the scenario's
    # `forms.at` / `forms.first` on its own deck entries.
    _backfill_forms(world)

    # GE-1 verification round: a fallen campaign's save that does not
    # name its own Final file — written by 975f1f13, which stamped
    # `final_save` only AFTER the write — ADOPTS the file it was loaded
    # from, so the response seam's Final-save write does not mint
    # "(2)", "(3)", "(4)" on every load.
    from backend.game_logic.game_end import terminal_ending as _terminal
    _fallen = _terminal(world)
    if _fallen is not None and not _fallen.get("final_save"):
        _fallen["final_save"] = str(filepath)

    # NUI-2 (Sept 24, 2026): a save written before the coast audit
    # carries the old coastal flags and the three inland dockyards
    # (Amsterdam, Flanders, Estonia) in its fleet records. Registry
    # worlds only; a no-op on every save written since.
    from backend.models.world_state import reconcile_saved_registry_corrections
    reconcile_saved_registry_corrections(world)

    # Clear transient per-turn data that shouldn't persist across save/load
    #
    # REV-F1 (Aug 31, 2026) — a FIFTH deliberate non-clear, and the reason
    # the fourth is documented two lines down. `battles_this_turn` was
    # wiped here, and the glorious charge's V2-2 engagement gate
    # (`combat_executor._execute_glorious_charge`) reads exactly that list
    # to refuse a second engagement of the same pair in one turn. MEASURED
    # through the typed command path on five seeds: Ney (recklessness
    # carried from an earlier turn) attacks Wellington to a stalemate,
    # then `charge` — refused, "has already engaged". Save mid-turn,
    # reload, charge again — the full 2x-damage GLORIOUS CHARGE lands.
    # Every other gate on that path (cavalry, aggressive, recklessness,
    # AP, range, terrain, the naval crossing) survives the round trip, so
    # nothing masked it. The list is serialized under `to_dict`'s
    # mid-turn-save contract, restored by `from_dict`, and cleared at the
    # real turn boundary by `clear_turn_battles` — the same contract the
    # other four non-clears cite. It also feeds cannon-fire detection,
    # vassal loyalty and the war-score reader, all of which were reading
    # an empty list after a mid-turn load.
    #
    # Aug 30, 2026 review — a FOURTH deliberate non-clear, for the reason
    # the first three were added. `in_combat_this_turn` was wiped here,
    # and the turn-end idle pass reads it as one of its only two
    # exemptions, so a mid-turn save/load marked every marshal who had
    # fought that turn as IDLE. `idle_turns` drives real mechanics: the
    # jealousy grievance threshold drops to hair-trigger at >= 3, the
    # hostile-pair triggers REQUIRE >= 2, and vindication decays on it.
    # The flag is serialized, restored by `from_dict`, and cleared at the
    # real turn boundary by `clear_turn_battles` — which is precisely the
    # contract the other three non-clears cite.
    #
    # FA-100 (half a), Sept 6, 2026 — THREE MORE, and the block's own
    # comment was already the argument against them:
    #
    #   * `mild_concerns_this_turn` is a per-marshal DEDUPE list, so the
    #     wipe was not cosmetic — a mid-turn save/load let a marshal who
    #     had already raised a mild concern raise it again. That is the
    #     WO-23 budget-refresh shape exactly.
    #   * `gold_spent_this_turn` is SNAPSHOT (one-way, `.copy()`) inside the
    #     end-turn banner builders, and it is DISPLAY ONLY.
    #     ⚠ SYNTHESIS-ROUND CORRECTION: this clause used to read "is
    #     saved/restored around post-objection", which is false twice over
    #     and contradicted the correction four lines below it. There is no
    #     RESTORE — the only writers are `world_state.from_dict` and
    #     `_advance_turn_internal`'s clear, and all four `saved_gold_spent`
    #     sites (`executor.py` x2, `meta_executor.py` x2) are one-way
    #     `.copy()` then `.get(nation, 0)`, never assigned back. And the
    #     siting is TURN ADVANCE, not post-objection: the enclosing
    #     functions are `_execute_one`'s auto-end-turn block and
    #     `_execute_end_turn`, and `handle_objection_response`'s own PT-F5
    #     comment records that that path never re-enters
    #     `CommandExecutor.execute`. Inherited verbatim from slice 16c.
    #     ⚠ IQ1-2 CORRECTION: this used to say it "is read by the recruit
    #     pricing". It is not, and the same claim was in IQ-1 SW-0's own
    #     commit body. An AST census of its readers: `ledger._build_economy`,
    #     `economy_executor`'s typed economy report, and the two end-turn
    #     banner snapshots. `_calculate_recruit_cost` does NOT read it —
    #     which is what makes it display-only, and is the basis for IQ1-2
    #     being byte-identical to the series by construction.
    #   * `threat_sources_this_turn` is the coalition's own record of WHY
    #     the alarm rose. Measured: 4 sources live, 4 after `from_dict`,
    #     **0 after `load_game`** — and the diplomatic ledger's "why" rows
    #     went with them, 2 to 0.
    #
    # All three are serialized, all three are restored by `from_dict`,
    # and all three are cleared at the real boundary by
    # `_advance_turn_internal`. That is the same contract the five
    # non-clears below cite, so they are not cleared here either.
    # Aug 2026 health-check audit — deliberate NON-clears:
    # `diplomatic_trust_applied` is the ±5/turn diplomatic trust cap
    # ("survives save/load" is its in-code contract; wiping it here let
    # a mid-turn save/load refresh every marshal's budget), and
    # `attacks_this_turn` is serialized under an explicit "for mid-turn
    # saves" contract (wiping it cost the player the flanking bonus).
    #
    # WO-23 (Aug 21, 2026) adds a THIRD, for the identical reason the
    # first was added: `objection_popups_this_turn` is the ONLY live
    # limiter on the objection trust channel — max one MODERATE+
    # objection popup per marshal per turn (`world_state`, read by
    # `executor` and `strategic_executor`) — and wiping it here let a
    # mid-turn save/load refresh every marshal's budget. The trigger is
    # trust-INDEPENDENT (`objection_v2._evaluate_relationship_support`
    # reads personality and relationship only), so nothing self-limits
    # the loop as trust climbs: it runs to the 100 clamp. Three of the
    # four non-literal French marshals sit on authored -2 pairs at the
    # 1805 boot, so the vehicle ships with the game.
    #
    # All three are restored by from_dict and cleared at the real turn
    # boundary by _advance_turn_internal / reset_attack_tracking.

    # Fog of War: recalculate visibility after load (Phase 6 Session 33)
    # Handles backward compat for old saves that have no intel data —
    # calculate_visibility() populates from current game state.
    world.calculate_visibility()
    return world


def _slot_ending(world: WorldState) -> Optional[Dict]:
    """GE-1 R6: the compact ending a save slot carries (or None)."""
    from backend.game_logic.game_end import compact, latest_ending, terminal_ending
    return compact(terminal_ending(world) or latest_ending(world))


def _reason_of(message: str) -> str:
    """The clause of a save sentence, for the rail row that already says
    the save failed."""
    if message.startswith(SAVE_FAILED_HEAD):
        rest = message[len(SAVE_FAILED_HEAD):]
        return rest[:1].upper() + rest[1:]
    return message


def _announce_failure(world: WorldState, result: Dict, *, final: bool = False) -> None:
    """The ONE producer of the save-failure rail row (FA-S15-2 pins a single
    call node): the autosave's, and — DD-C — the Final save's, which the
    review found failing without a word on both of its roads."""
    notifications.report_save_failure(
        world, _reason_of(str(result.get("message") or "")),
        getattr(world, "current_turn", 0), final=final)


def write_final_save(world: WorldState) -> Dict:
    """GE-1 R6: the "Final — <calendar date>" save of a fallen campaign —
    written ONCE (the terminal ending remembers its file). Called from the
    autosave door (both end-turn roads) and from the /command response when
    the Emperor fell in the player's own attack. Never raises — the ending is
    never broken by its record — and a failure reaches the rail (DD-C)."""
    from backend.game_logic.game_end import close_campaign, terminal_ending
    record = None
    try:
        record = close_campaign(world) or terminal_ending(world)
        if record is None:
            return {"success": False, "message": "No ending to record", "filepath": ""}
        if record.get("final_save"):
            return {"success": True, "message": "Final save already written",
                    "filepath": str(record.get("final_save"))}
        label = record.get("calendar_label") or f"Turn {int(record.get('turn', 0) or 0)}"
        save_name = f"Final — {label}"
        # Review round (Sept 25): every 1805 campaign shares the authored start
        # date, so two campaigns that fell on the same turn wrote ONE file and
        # the earlier record was lost without a word. A Final save is written
        # once per campaign, so any file already at the name belongs to another
        # campaign: the new one takes the next free name. And the record names
        # its own file BEFORE the write, so the Final save itself remembers it
        # (a load of that file never writes a second one); rolled back on a
        # failure.
        safe = "".join(c if c.isalnum() or c in "- _" else "_" for c in save_name)
        target = SAVE_DIR / f"{safe}.json"
        n = 2
        while target.exists():
            target = SAVE_DIR / f"{safe} ({n}).json"
            n += 1
        record["final_save"] = str(target)
        result = save_game(world, save_name=save_name, filepath=target)
    except Exception as exc:  # never let a save break the ending
        report(exc, "save_manager.write_final_save: an unexpected failure", every=True)
        site = "save_manager.write_final_save: an unexpected failure"
        result = _failed(_unexpected(exc, SAVE_FAILED_HEAD, site), reported=True,
                         filepath="")
    if not result.get("success"):
        if record is not None:
            record["final_save"] = None
        _announce_failure(world, result, final=True)
    return result


_BACKFILL_SCENARIOS = {
    # scenario_name -> the scenario file that authors it
    "The Third Coalition, 1805": ("godot-client", "project-sovereign", "assets",
                                  "maps", "europe_1805.json"),
}


def _backfill_campaign_end(world: WorldState) -> None:
    """GE-1 R7: arm a pre-GE-1 save of a scenario that NOW authors a
    `campaign_end` block, reading the block from the scenario file itself."""
    if getattr(world, "campaign_end", None):
        return
    if getattr(world, "sovereign_map", "legacy") != "europe":
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                block = json.load(fh).get("campaign_end")
        except (OSError, ValueError):
            continue
        if isinstance(block, dict) and block:
            world.campaign_end = dict(block)
            # Review round (Sept 25): the rules arrive mid-campaign — seed
            # what the record can still derive (the opening, a conquest
            # record for every province held off its owner's homeland) and
            # mark where the record begins, so the end screen never prints
            # twenty turns of war as zeros and old conquests can still be
            # titled.
            from backend.game_logic.game_end import backfill_record
            backfill_record(world)
            return


def _backfill_reforms(world: WorldState) -> None:
    """SR-5r RF-0 (REFORMS_SPEC §10): arm a pre-reform save with the decks
    its scenario NOW authors, nothing in force — ONLY the 1805 campaign (the
    doctrines review, DOCTRINES_SPEC §9): a tutorial or modded save receives
    no deck, and a save already carrying a store is never overwritten."""
    if getattr(world, "reforms", None):
        return
    # The scenario name is the gate: only the 1805 campaign is in
    # `_BACKFILL_SCENARIOS`, and only a Europe world carries its name.
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                block = json.load(fh).get("reforms")
        except (OSError, ValueError):
            continue
        if isinstance(block, dict) and block:
            import copy as _copy
            from backend.game_logic.reforms import standing_deck
            from backend.models.world_state import reform_deck_stands
            world.reforms = {
                str(k): _copy.deepcopy(standing_deck(list(v)))
                for k, v in block.items()
                if not str(k).startswith("_") and isinstance(v, list)
                and reform_deck_stands(str(k))  # S14k G3: the boot's own seam
                and standing_deck(list(v))      # T4-3: the promotion laws' own
            }
            return


def _backfill_doctrines(world: WorldState) -> None:
    """SR-7d RV-8 (DOCTRINES_SPEC §9): arm a pre-doctrine save with the
    doctrines its scenario NOW authors — ONLY the 1805 campaign (the
    `_backfill_reforms` idiom): a tutorial or modded save receives none, and
    a save already carrying a store is never overwritten. The marshals'
    derived terms are refreshed afterwards (RV-6)."""
    if getattr(world, "doctrines", None):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    from backend.game_logic.doctrines import refresh_doctrine_terms, store_from_data
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                store = store_from_data(json.load(fh))
        except (OSError, ValueError):
            continue
        if store:
            world.doctrines = store
            refresh_doctrine_terms(world)
            return


def _backfill_imperial_designs(world: WorldState) -> None:
    """VP-1 (docs/VP1_DESIGNS_SPEC.md §3): arm a pre-VP-1 save with the
    designs its scenario NOW authors (the `_backfill_reforms` idiom): ONLY the
    1805 campaign, and a save already carrying a store is never overwritten —
    S14b part 3: a store saved before the Acts of the Empire gains the block's
    `acts` list (its state, `acts` included, is kept)."""
    existing = getattr(world, "imperial_designs", None)
    if existing and (existing.get("block") or {}).get("acts") is not None:
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    from backend.game_logic.imperial_designs import store_from_data
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                store = store_from_data(json.load(fh))
        except (OSError, ValueError):
            continue
        if store and existing:
            if "acts" in store["block"]:
                existing["block"]["acts"] = store["block"]["acts"]
            return
        if store:
            world.imperial_designs = store
            return


def _backfill_moments(world: WorldState) -> None:
    """S14c (docs/EVENTS_SPEC.md §3.5): arm a pre-S14c save with the moments
    its scenario NOW authors (the `_backfill_imperial_designs` idiom): ONLY
    the 1805 campaign, and a save already carrying a store is never
    overwritten. The block's windows resolve with the save's own
    `campaign_seed` (`moments.backfill_store`), so a saved campaign reads the
    turns its boot would have."""
    # DY-2 (Tier 5): the Questions ride the same store under their own key
    # — a save armed with Questions alone is still a pre-S14c save here.
    existing = getattr(world, "moments", None)
    if isinstance(existing, dict) and existing.get("block"):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    from backend.game_logic.moments import backfill_store
    from backend.game_logic.questions import STORE_KEY as _QUESTIONS
    from backend.game_logic.awakening import STORE_KEY as _AWAKENING
    from backend.game_logic.crowns import STORE_KEY as _CROWNS
    from backend.game_logic.goal_ladder import STORE_KEY as _GOALS
    from backend.game_logic.battle_field import STORE_KEY as _BATTLEFIELD
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        store = backfill_store(world, data, str(getattr(world, "campaign_seed", "") or "historical"))
        if store:
            # DY-2 / DY-4 / DY-6 / FUN-3: the sibling stores ride the same key —
            # carried across the rebuild, never rebuilt.
            for sibling in (_QUESTIONS, _AWAKENING, _CROWNS, _GOALS, _BATTLEFIELD):
                carried = (existing or {}).get(sibling) if isinstance(existing, dict) else None
                if isinstance(carried, dict) and carried:
                    store[sibling] = carried
            world.moments = store
        return


def _backfill_questions(world: WorldState) -> None:
    """DY-2 (DYNAMISM_SPEC.md §4, Tier 5): a pre-Tier-5 save of a scenario
    that NOW authors the Questions of Europe gains the block on load (the
    `_backfill_moments` idiom), its latch empty — nothing retroactive; a
    save carrying the store is never overwritten."""
    from backend.game_logic import questions as _questions
    if _questions.armed(world):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _questions.backfill(world, data)
        return


def _backfill_awakening(world: WorldState) -> None:
    """DY-4 (DYNAMISM_SPEC.md §5, Tier 6): a pre-Tier-6 save of a scenario
    that NOW authors the Awakening gains the store on load (the
    `_backfill_questions` idiom): every people at 0, the save's own web as
    the boot web — nothing retroactive; a save carrying the store is never
    overwritten."""
    from backend.game_logic import awakening as _awakening
    if _awakening.armed(world):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _awakening.backfill(world, data)
        return


def _backfill_fear(world: WorldState) -> None:
    """FUN-2 (row FUN, "conquest with a cost"): a pre-FUN-2 save of a scenario
    that NOW authors the `fear` block gains the rules on load (the
    `_backfill_awakening` idiom): every court's fear at 0, nothing
    retroactive; a save carrying the rules is never overwritten."""
    from backend.game_logic import fear as _fear
    if _fear.armed(world):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _fear.backfill(world, data)
        return


def _backfill_forms(world: WorldState) -> None:
    """Session G4 (DYNAMISM_SPEC.md §7d): a save of a scenario that NOW
    authors a proclamation bar (`forms.at`) or a pursuit order
    (`forms.first`) gains them on the matching deck entries
    (`formations.backfill_forms` — the `_backfill_crowns` idiom); a key the
    save already holds is never overwritten."""
    from backend.game_logic import formations as _formations
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _formations.backfill_forms(world, data)
        return


def _backfill_crowns(world: WorldState) -> None:
    """DY-6 (DYNAMISM_SPEC.md §6, Tier 8): a pre-Tier-8 save of a scenario
    that NOW authors the crowns gains the store on load (the
    `_backfill_awakening` idiom) — the princes and the legitimists, nothing
    retroactive; a save carrying the store is never overwritten."""
    from backend.game_logic import crowns as _crowns
    if _crowns.armed(world):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _crowns.backfill(world, data)
        return


def _backfill_goals(world: WorldState) -> None:
    """Row FUN, Session FUN-3: a pre-FUN-3 save of a scenario that NOW authors
    the goal ladder gains it on load (the `_backfill_crowns` idiom). Every
    goal whose condition already holds is stamped met with NOTHING paid and
    never told; a save carrying the store is never overwritten."""
    from backend.game_logic import goal_ladder as _goal_ladder
    if _goal_ladder.armed(world):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _goal_ladder.backfill(world, data)
        return


def _backfill_battlefield(world: WorldState) -> None:
    """Row FUN, Session FUN-B1: a save of a scenario that NOW authors the
    `battlefield` block, from before the field, gains it on load (the
    `_backfill_goals` idiom); a save carrying the store is never overwritten."""
    from backend.game_logic import battle_field as _battle_field
    if _battle_field.armed(world):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        _battle_field.backfill(world, data)
        return


def _backfill_affairs(world: WorldState) -> None:
    """RE-1 (docs/RECURRING_EVENTS_SPEC.md §11): arm a pre-RE save's moments
    store with the recurring deck its scenario NOW authors
    (`moments.backfill_affairs`: the deck under `block["affairs"]`, every
    streak at 0, `not_before` = the save turn + 3). ONLY the 1805 campaign;
    a store already carrying the deck, or a save with no moments store, is
    left alone. A no-op while the shipped scenario authors no `affairs` key."""
    store = getattr(world, "moments", None)
    if not isinstance(store, dict) or not store.get("block"):
        return
    if isinstance(store["block"].get("affairs"), dict) and store["block"]["affairs"].get("deck"):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    from backend.game_logic.moments import backfill_affairs
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        backfill_affairs(world, data)
        return


def _backfill_contingent_commanders(world: WorldState) -> None:
    """VD-C (VASSAL_DEEPENING_SPEC.md §9.1): arm a pre-VD-C save with the
    contingent commanders its scenario NOW authors (the `_backfill_reforms`
    idiom): ONLY the 1805 campaign, and a save already carrying a table is
    never overwritten."""
    if getattr(world, "contingent_commanders", None):
        return
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                block = json.load(fh).get("contingents")
        except (OSError, ValueError):
            continue
        if isinstance(block, dict) and block:
            world.contingent_commanders = {
                str(k): [dict(c) for c in (v or [])]
                for k, v in block.items()
                if not str(k).startswith("_") and isinstance(v, list)
            }
            return


def _backfill_court_benches(world: WorldState) -> None:
    """S14k K2: arm a pre-S14k save with the benches its scenario NOW
    authors (the `_backfill_contingent_commanders` idiom): ONLY the 1805
    campaign; a court whose bench the save already carries keeps it (an
    emptied bench stays empty); each court reads `bench_stands`, the boot's
    own seam."""
    parts = _BACKFILL_SCENARIOS.get(str(getattr(world, "scenario_name", "") or ""))
    if not parts:
        return
    candidates = [Path(__file__).resolve().parents[1].joinpath(*parts)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base).joinpath(*parts))
    from backend.models.world_state import bench_stands
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                block = json.load(fh).get("marshal_pool")
        except (OSError, ValueError):
            continue
        if not isinstance(block, dict):
            return
        pool = getattr(world, "marshal_pool", None)
        if not isinstance(pool, dict):
            pool = {}
            world.marshal_pool = pool
        for nation, rows in block.items():
            if str(nation).startswith("_") or not isinstance(rows, list):
                continue
            if nation in pool or not bench_stands(nation):
                continue
            pool[nation] = [dict(row) for row in rows if isinstance(row, dict)]
        return


def autosave(world: WorldState) -> Dict:
    """Save to autosave slot. Called at start of each new turn.

    The tutorial ("The Danube Lesson") NEVER touches the slot: autosave.json
    belongs to the player's campaign, and the menu's Continue reads the newest
    save — a lesson that wrote here would both destroy the campaign autosave
    (at /new_game AND every tutorial end-turn) and hijack Continue into
    resuming the school instead of the war. Manual, player-named saves of the
    tutorial stay allowed (scenario_name rides the save, so the overlay
    re-arms on load). Position-8 session fix, Aug 8 2026.

    ⚠ FA-S15-2 (L2). The announcement lives HERE, in the one door all three
    callers already use — not in a new `autosave_and_report` they would each
    have to remember. A second door beside this one is the defect class this
    build keeps shipping: a fourth caller reaches the un-announced one.
    Notifying here covers BOTH turn roads (the typed `end turn` and the
    last-AP auto-advance) with zero call-site edits. Never raises: a save is
    never allowed to break the turn (the FA-S15-2 ruling), so the whole door
    sits inside one belt.
    """
    # Row FUN, FUN-B4: a turn fought AHEAD on a copy of the board (to find the
    # battles that wait for the player's card) writes no save — the copy's turn
    # has not happened, and may never happen as it was fought.
    from backend.game_logic.battle_hand import looking_ahead
    if looking_ahead():
        return {"success": True, "skipped": "looking ahead",
                "message": "A turn fought ahead writes no save", "filepath": ""}
    try:
        return _autosave(world)
    except Exception as exc:            # never let a save break the turn
        report(exc, "save_manager.autosave: an unexpected failure", every=True)
        site = "save_manager.autosave: an unexpected failure"
        result = _failed(_unexpected(exc, SAVE_FAILED_HEAD, site), reported=True,
                         filepath="")
        _announce_failure(world, result)
        return result


def _autosave(world: WorldState) -> Dict:
    # S14d part 2: every School lesson skips the campaign's autosave slot
    # (the one predicate); the tag `"skipped": "tutorial"` is kept — the
    # client and /new_game read it as "a lesson".
    from backend.game_logic.tutorial_state import is_school_world
    if is_school_world(world):
        notifications.clear_save_failure(world)
        return {
            "success": True,
            "skipped": "tutorial",
            "message": "Tutorial — campaign autosave untouched",
            "filepath": "",
        }

    # GE-1 R6: after the Fall the autosave is NOT overwritten — it keeps the
    # turn before the fall, so the campaign can be taken up again from the
    # last turn it could still be saved — and a named "Final — <date>" save
    # records the ending instead (written once; it announces its own failure).
    from backend.game_logic.game_end import terminal_ending
    if terminal_ending(world) is not None:
        result = write_final_save(world)
        result["skipped"] = "fall"
        return result

    result = save_game(
        world,
        save_name=f"Autosave - Turn {world.current_turn}",
        filepath=SAVE_DIR / AUTOSAVE_FILENAME
    )
    if result.get("success"):
        notifications.clear_save_failure(world)
    else:
        # `save_game` already reported it at WARNING with its stage's site;
        # the player's half is the rail row.
        _announce_failure(world, result)
    return result


DAMAGED_SAVE_MESSAGE = "This save file is corrupt and cannot be read."


def _modified_at(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return ""


def scan_saves() -> Tuple[List[Dict], List[Dict]]:
    """Every file in the saves folder, split: the saves that can be loaded
    (`list_saves`' rows, sorted as it sorts them) and the files that cannot.

    DD-C: a damaged file used to be skipped without a word — gone from the
    Load menu, and Continue silently resumed whatever older save came next.
    It is now reported at WARNING and listed beside the saves
    (`{"filename", "saved_at" (the file's own time), "message"}`, newest
    first), for `GET /saves` to carry as `damaged`."""
    ensure_save_dir()
    saves = []
    damaged = []

    for f in SAVE_DIR.glob("*.json"):
        try:
            with open(f, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            metadata = data.get("metadata", {})
            if not isinstance(metadata, dict):
                raise ValueError("the save's metadata is not a table")
            saves.append({
                "filename": f.name,
                "filepath": str(f),
                "metadata": metadata
            })
        except Exception as exc:
            report(exc, "save_manager.list_saves: a save that cannot be read")
            damaged.append({"filename": f.name, "saved_at": _modified_at(f),
                            "message": DAMAGED_SAVE_MESSAGE})

    # Sort: newest first — except that a campaign's FINAL save (GE-1 R6: a
    # record of a fallen Empire, which loads onto the end screen) sorts after
    # every save that can still be played, so the menu's Continue (which
    # takes the first row) resumes the campaign one turn before the fall
    # rather than reopening the end screen. The Load list shows both.
    def _key(s):
        ending = (s.get("metadata") or {}).get("ending") or {}
        playable = 0 if (isinstance(ending, dict) and ending.get("terminal")) else 1
        return (playable, s["metadata"].get("saved_at", ""))
    saves.sort(key=_key, reverse=True)
    damaged.sort(key=lambda row: row["saved_at"], reverse=True)
    return saves, damaged


def list_saves() -> List[Dict]:
    """
    List all save files with metadata.

    Returns:
        List of {"filename": str, "filepath": str, "metadata": dict}
        Sorted by saved_at descending (newest first). A file that cannot be
        read is not in it — `scan_saves` lists those beside it.
    """
    return scan_saves()[0]


def _is_autosave_slot(filepath: Path) -> bool:
    """WS-4 (the weak-spot review, November 14, 2026): the autosave's file by
    any spelling the file system reads as it — NTFS ignores case and trailing
    dots and spaces, so `Autosave.json` and `autosave.json.` open
    autosave.json."""
    if str(filepath.name).rstrip(". ").lower() == AUTOSAVE_FILENAME:
        return True
    try:
        slot = filepath.parent / AUTOSAVE_FILENAME
        return slot.exists() and filepath.exists() and os.path.samefile(filepath, slot)
    except OSError as exc:
        report(exc, "save_manager.delete_save: reading the slot")
        return False


def delete_save(filepath: Path) -> Dict:
    """Delete a save file. Cannot delete autosave."""
    if _is_autosave_slot(filepath):
        return {"success": False, "message": "Cannot delete autosave"}
    try:
        if filepath.exists():
            filepath.unlink()
            return {"success": True, "message": f"Deleted: {filepath.name}"}
        return {"success": False, "message": "File not found"}
    except Exception as e:
        report(e, "save_manager.delete_save: removing the file", every=True)
        words = _os_words(e) if isinstance(e, OSError) else type(e).__name__
        return {"success": False,
                "message": f"Delete failed — the file could not be removed ({words})."}
