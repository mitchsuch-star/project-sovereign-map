"""GE-1 "The Verdict and the Fall" — how a campaign ENDS.

Spec: docs/GAME_END_SPEC.md §2 (R1–R9, the gate record) and
docs/ENDGAME_PLAN.md §3–§6 (RULED — the routing authority for row EP). The
user's September 25, 2026 additions ride here too: the Emperor's death as
the third arm of the Fall ("The Eagle Falls"), and the exile story on the
Fall, told from the campaign's own record.

One module, one seam per concern:

* **The flag (R7).** The rules arm only where a scenario AUTHORS them — a
  `campaign_end` block (`europe_1805.json`). A new derived flag,
  `endings_armed`, never `sandbox_mode` (read in nine modules to mean "this
  is the Europe world"; flipping it would re-arm the 75% conquest win and the
  60-turn defeat EC-6 removed). The tutorial and the bare flag world never
  arm, so the suite's `SOVEREIGN_SCENARIO=none` pin keeps every sandbox test
  as it is.
* **`record_ending(world, kind, cause)`** — the ONE entry point every ending
  passes through (R7), into ONE serialized list `world.endings`. A terminal
  ending (the Fall) sets `game_over`; a marked one (the Verdict, the Humbled
  Peace) never does. Each cause is stamped once.
* **`process_end_of_turn`** — the ONE per-turn caller: the fall clocks
  (`fall.tick_fall_clocks`) and the Verdict at the authored turn. Called
  from `TurnManager.end_turn` after `advance_turn`, never from the victory
  check (which runs twice a turn).
* **`campaign_totals`** — ONE display-only accumulator (R4), written at the
  moment each thing happens because nothing the engine keeps is durable
  (`event_log` rolls at 500, the war ledgers pop at peace). GR6: never read
  by a mechanic.
* **`province_title`** — the stabilization substrate GE-3's Congress counts
  (ENDGAME_PLAN §2.2): a conquest joins the order only when the loser signs
  for it or when Europe has stopped contesting it.
* **The Humbled Peace** — a marked, non-terminal defeat stamped at the ratify
  seams when France signs away Paris, half its homeland, or its crown.
* **The Verdict** — four tiers from the state of the realm at the authored
  turn; **the exile story** — a deterministic epilogue (GR6: never the LLM).

GR5: every predicate answers for any nation; only the player's endings end
anything.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Iterable, List, Optional, Tuple
from backend.errors import report

# ════════════════════════════════════════════════════════════════════════
# Levers (the file convention: False reproduces the pre-GE-1 game).
# ════════════════════════════════════════════════════════════════════════

# R7: the campaign can end where the scenario authors a `campaign_end`
# block. Down, `endings_armed` is False everywhere — no clock, no Verdict,
# no Humbled Peace, no death roll: the sandbox byte-for-byte.

# The user's Sept 25, 2026 ask ("or if Napoleon dies"): at the ONE removal
# seam, a sovereign whose corps is destroyed on the battlefield may DIE
# instead of being taken. Down, the NP-4 death guard converts every removal
# to capture, as before.

# The chance, in percent, that a sovereign whose corps is annihilated in the
# fighting dies with it rather than being taken. Blessed default, in-band
# tunable. 15: a battlefield death stays the rare catastrophe (Lannes at
# Aspern, the Réunion cannonball at Bautzen) — most annihilated corps give
# up their commander alive — while never being a thing the player can rule
# out. Measured frequency in the landing record.
SOVEREIGN_DEATH_CHANCE_PCT = 15

# The causes that are a BATTLEFIELD: an army annihilated in the fighting.
# Never attrition (starving is capture by the nearest court), internment,
# dismissal or a nation's teardown — and never while captive (a prisoner is
# never destroyed at all). "bombardment" is the auto-bombardment kill: the
# preparatory barrage that destroys a corps before the assault — a
# cannonball is a battlefield death.
BATTLEFIELD_CAUSES = frozenset({"battle", "charge", "bombardment"})

# The Humbled Peace (ENDGAME_PLAN §3 / GAME_END_SPEC §7.6).

# §2.2 reconciliation: a court that SIGNED a cession has that province's
# Revanche weight read 0 while the treaty holds. Read by agendas.py.

# SR-1a "Status quo is a cession" (Score Mandate Chunk 1, September 26,
# 2026; AAR-D2). A province one signatory HOLDS of the other's — the other's
# homeland, or ground it captured from the other — that a SIGNED war-ending
# peace leaves in its hands is titled by treaty at the signature: uti
# possidetis is a title everywhere in the period's practice, and the AAR's
# Treaty of Vienna (turn 9) left Vienna, Bohemia, Hungary and Moravia
# "held, unsettled" while the treaty had been signed for them. Written at
# the ONE diplomatic-state setter, per pair, after the state write, so every
# ratifier inherits it (the bilateral treaty, the settlement table, the
# headless AI-AI peace, the exhausted-pair exit — GR5); a clause the same
# treaty applies AFTER the setter (the bilateral ratifier) overwrites or
# pops the record by its own title write, so the ordering is harmless. Only
# a SIGNED peace titles: the reasons below and nothing else — a truce that
# runs out into peace, an elimination, a repudiated treaty and the cheat
# write nothing (the codebase's own rule: a truce is not a signature).
# A retained title is NOT reconciled (`reconciled_regions` skips it): the
# loser signed no cession, so its designs still covet the ground and the
# Congress still has to be won at the table — uti possidetis titles the
# province for the COUNT, recognition is bought separately. Flip lever.
# T3-6 (November 9, 2026 — recorded, not silently edited): at a peace
# between AI COURTS the retention keeps only what the holder may keep — its
# house's authored aims and its declared articles; the rest of the loser's
# homeland it occupies is evacuated (`aim_evacuations`, the seam
# `a_peace_evacuates_what_it_does_not_cede`). The player's peaces keep this
# rule whole.
# SF7-X7 (Score Finish Step 7 slice 7, October 4, 2026): a peace says what
# EACH side keeps under the status quo — before it is signed (the proposal's
# forecast, read off the same `status_quo_retentions` the ratifier titles
# with) and after (the dispatch names the soil the enemy keeps, not only
# ours). Measured on slice 4's austerlitz arm: Austria's peace left it
# Champagne, Burgundy and Berry and no surface said so until every French
# march south was refused at the closed frontier. False = the pre-slice
# silence (the ratification summary already carried both directions).
THE_PEACE_NAMES_WHAT_EACH_SIDE_KEEPS = True
SIGNED_PEACE_REASONS = frozenset({
    "treaty_ratification",          # the bilateral treaty (player, AI-AI)
    "common_peace_settlement",      # the settlement table + the third-party peace
    "mutual_exhaustion",            # the exhausted-pair exit (an AI white peace)
    "sub_pair_loser_sues",          # PC-F28: a beaten sub-pair's loser sues; the held line titled
    "aim_held_sue",                 # T3-4: a court holding its war's aim sues; the aim ceded, the rest titled
    "last_refuge",                  # T4-2: a court at its last province signs; its off-aim homeland goes home
    "treaty_vassalization",         # a court submitting by signed clause
    "conquest_vassalization",       # a beaten court subjugated (GEV-1's gate)
    "vassalage_entry",              # DD1-8: a new client's wars follow its lord's peace
    # PC-R2 — ruling D item 3 (the peace report §46, October 16, 2026): a
    # peace signed under a truce IS signed. The truce's two signed exits
    # (`diplomacy._process_armistice_expiration`) title what each side holds
    # on the held line — the DICTATED peace (the loser beaten, its hope dead;
    # the sureties filed at the truce its terms) and the courted peace (the
    # −60 line). Before: "a truce that runs out into peace writes nothing",
    # so Vienna stayed "held, unsettled" after the peace and no surface said so.
    "armistice_expired_peace",
    "armistice_dictated_peace",
})

# ── Defaults (the scenario's block overrides; `cfg`) ──────────────────────
TITLE_TURNS_DEFAULT = 12

# ════════════════════════════════════════════════════════════════════════
# The flag.
# ════════════════════════════════════════════════════════════════════════


def campaign_end_block(world) -> Dict[str, Any]:
    block = getattr(world, "campaign_end", None)
    return dict(block) if isinstance(block, dict) else {}


def endings_armed(world) -> bool:
    """True where the scenario authored the rules (R7). Europe worlds only;
    the tutorial and the bare flag world author no block."""
    if world is None:
        return False
    if not getattr(world, "sandbox_mode", False):
        return False
    return bool(campaign_end_block(world))


def cfg(world, key: str, default: Any) -> Any:
    value = campaign_end_block(world).get(key, default)
    if isinstance(value, bool) or value is None:
        return default
    return value


def verdict_turn(world) -> Optional[int]:
    value = campaign_end_block(world).get("verdict_turn")
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return int(value)


# ════════════════════════════════════════════════════════════════════════
# The endings.
# ════════════════════════════════════════════════════════════════════════

CAUSE_SOIL = "soil_or_sword"
CAUSE_CHAINS = "chains"
CAUSE_EAGLE_FALLS = "eagle_falls"
CAUSE_HUMBLED = "humbled_peace"
CAUSE_VERDICT = "verdict"
# GE-3's victory (ENDGAME_PLAN §2.6, D7 mark-and-continue): the register and
# its title are declared HERE so the end screen (GE-2) takes the fourth
# register from the same table the other three ride, and GE-3's
# `record_ending(world, "victory", CAUSE_IMPERIAL_PEACE)` needs no client
# change. Nothing stamps it before GE-3 lands the Congress.
CAUSE_IMPERIAL_PEACE = "imperial_peace"
# VP-1 (S14b part 3, docs/VP1_DESIGNS_SPEC.md §4): a road of the Empire sealed —
# both its designs latched, its construction holding, the sealing court
# brought to terms and at peace, the realm free and whole. Stamped ONLY by
# `imperial_designs.stamp_decisive_peace`, after the designs' tick. Marked
# and continued: a waypoint toward the Congress, never its end.
CAUSE_DECISIVE_PEACE = "decisive_peace"

TERMINAL_CAUSES = frozenset({CAUSE_SOIL, CAUSE_CHAINS, CAUSE_EAGLE_FALLS})

REGISTERS = {
    CAUSE_SOIL: "fall",
    CAUSE_CHAINS: "fall",
    CAUSE_EAGLE_FALLS: "fall",
    CAUSE_HUMBLED: "humbled_peace",
    CAUSE_VERDICT: "verdict",
    CAUSE_IMPERIAL_PEACE: "imperial_peace",
    CAUSE_DECISIVE_PEACE: "decisive_peace",
}

REGISTER_TITLES = {
    "fall": "THE FALL OF THE EMPIRE",
    "humbled_peace": "THE HUMBLED PEACE",
    "verdict": "THE VERDICT OF HISTORY",
    "imperial_peace": "THE IMPERIAL PEACE",
    "decisive_peace": "THE DECISIVE PEACE",
}


def _cause_line(world, cause: str, detail: Dict[str, Any]) -> str:
    """The one sentence the end screen leads with (ENDGAME_PLAN §4)."""
    from backend.game_logic import fall
    if cause == CAUSE_SOIL:
        realm, sword = bool(detail.get("realm")), bool(detail.get("sword"))
        held = [str(r) for r in (detail.get("held") or []) if r]
        # Worded by the count (review round): the arm fires at ≤ 1 province,
        # so "no soil remains" was false while Paris itself was still French.
        if realm and not sword:
            if held:
                return (f"The Empire is reduced to {held[0]} alone — a province, "
                        f"not a realm.")
            return ("No soil remains to the Emperor — his armies fight on for "
                    "a realm that is gone.")
        if sword and not realm:
            return ("No sword remains to the Emperor — no corps stands, and "
                    "none can be raised.")
        if held:
            return (f"The Empire is reduced to {held[0]} alone, and no sword "
                    f"remains to hold it.")
        return "No soil and no sword remain to the Emperor."
    if cause == CAUSE_CHAINS:
        grace = int(cfg(world, "captivity_grace_turns", fall.CAPTIVITY_GRACE_TURNS))
        held_for = int(detail.get("held_turns") or 0)
        paused = int(detail.get("paused_turns") or 0)
        # The clock counts turns at WAR with the captor; a truce pauses it.
        # Say what is true when the two differ (review round) — and name the
        # turns at war only when the truces account for the rest
        # (verification round: a clock that merely STARTED late, on a
        # pre-GE-1 save loaded with the Emperor already a prisoner, never
        # paused, and "10 of them at war" was false of 19 turns of war).
        if held_for > grace and paused > 0 and held_for == grace + paused:
            return (f"The Emperor, a prisoner these {held_for} turns — "
                    f"{grace} of them at war with his captor — is deposed.")
        if held_for > grace:
            return f"The Emperor, a prisoner these {held_for} turns, is deposed."
        return (f"The Emperor, a prisoner these {grace} turns, is deposed.")
    if cause == CAUSE_EAGLE_FALLS:
        return "The Emperor is dead."
    if cause == CAUSE_HUMBLED:
        return "The Emperor has signed a peace that humbles the Empire."
    if cause == CAUSE_VERDICT:
        return "The reign, unfinished, is judged as it stands."
    if cause == CAUSE_IMPERIAL_PEACE:
        # GE-3 E1: with no great power left standing, nobody signs — the
        # order simply stands (ENDGAME_PLAN §2.6). The Congress's own arm,
        # and a detail-less stamp, keep the declared line.
        if detail.get("route") == "universal_monarchy":
            return ("No great power remains to contest the order of the "
                    "French Empire.")
        return "Europe accepts the order of the French Empire."
    if cause == CAUSE_DECISIVE_PEACE:
        # VP-1: the treaty and its manner, from the stamp's own detail.
        from backend.game_logic import imperial_designs as _designs
        return _designs.cause_line(detail)
    return ""


def endings(world) -> List[Dict[str, Any]]:
    value = getattr(world, "endings", None)
    return value if isinstance(value, list) else []


def terminal_ending(world) -> Optional[Dict[str, Any]]:
    for record in endings(world):
        if record.get("terminal"):
            return record
    return None


def latest_ending(world) -> Optional[Dict[str, Any]]:
    records = endings(world)
    return records[-1] if records else None


def has_ending(world, cause: str) -> bool:
    return any(r.get("cause") == cause for r in endings(world))


def record_ending(world, kind: str, cause: str,
                  detail: Optional[Dict[str, Any]] = None,
                  turn: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """The ONE seam every ending passes through (R7).

    Stamps the ending once per cause into `world.endings`, builds its
    campaign summary AT THE MOMENT (the Verdict's inputs are "derived at the
    moment and never stored beyond the stamped result" — R2), and — for a
    terminal cause — ends the war (`game_over`, `victory = "defeat"`).
    Returns the record, or None when the rules are not armed, the cause was
    already stamped, or a terminal ending already closed the campaign."""
    if not endings_armed(world):
        return None
    if has_ending(world, cause):
        return None
    if terminal_ending(world) is not None:
        return None
    if not isinstance(getattr(world, "endings", None), list):
        world.endings = []
    stamp_turn = int(turn if turn is not None
                     else getattr(world, "current_turn", 0) or 0)
    from backend.game_logic.calendar import calendar_label
    record: Dict[str, Any] = {
        "kind": str(kind),
        "cause": str(cause),
        "register": REGISTERS.get(cause, "verdict"),
        "title": REGISTER_TITLES.get(REGISTERS.get(cause, "verdict"), ""),
        "cause_line": _cause_line(world, cause, detail or {}),
        "turn": stamp_turn,
        "calendar_label": calendar_label(getattr(world, "start_date", ""),
                                         stamp_turn),
        "terminal": cause in TERMINAL_CAUSES,
        "nation": str(getattr(world, "player_nation", "") or ""),
        "detail": copy.deepcopy(detail or {}),
    }
    # PC-R3 (ruling I item 5, GE-2's owner): a Fall ends in a peace the
    # SUCCESSOR government signs — recognition of the successor the term
    # that buys one tier's leniency (Paris 1814). Stamped on the record at
    # the moment; the exile story prints it.
    if record["terminal"]:
        try:
            from backend.game_logic.ai_diplomacy import successor_peace
            _succ = successor_peace(world, str(getattr(world, "player_nation", "") or ""))
        except Exception as exc:
            report(exc, "game_end.record_ending: successor_peace")
            _succ = None
        if _succ:
            record["detail"]["successor_peace"] = _succ
    # Appended BEFORE its summary is built, so the summary grades the world
    # WITH this ending in it (review round: a Humbled Peace's own stamped
    # Verdict read "ascendant", because `verdict_inputs` could not yet see
    # the Humbled Peace that forces the eclipse).
    world.endings.append(record)
    record["summary"] = build_campaign_summary(world, record)
    if record["terminal"]:
        world.game_over = True
        world.victory = "defeat"
        # GE-3 review #49: a Fall ends a sitting Congress with it — no
        # dissolution, no proclamation, and no surface left saying it sits.
        from backend.game_logic import congress as _congress
        _congress.close_on_fall(world, stamp_turn)
    try:
        verdict = (record.get("summary") or {}).get("verdict") or {}
        world.log_event({
            "type": "campaign_ending",
            "nation": record["nation"],
            "cause": record["cause"],
            "register": record["register"],
            "terminal": bool(record["terminal"]),
            "title": record["title"],
            "cause_line": record["cause_line"],
            "tier_title": str(verdict.get("title") or ""),
            "message": f"{record['title']}: {record['cause_line']}",
        })
    except Exception as exc:
        report(exc, "game_end.record_ending: record.get")
    return record


def compact(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The ending as a save slot and a game-state summary carry it — the
    screen payload without the heavy epilogue facts."""
    if not isinstance(record, dict):
        return None
    summary = record.get("summary") or {}
    verdict = summary.get("verdict") or {}
    return {
        "kind": record.get("kind"),
        "cause": record.get("cause"),
        "register": record.get("register"),
        "title": record.get("title"),
        "cause_line": record.get("cause_line"),
        "turn": int(record.get("turn", 0) or 0),
        "calendar_label": record.get("calendar_label", ""),
        "terminal": bool(record.get("terminal")),
        "tier": verdict.get("tier", ""),
        "tier_title": verdict.get("title", ""),
    }


def screen_payload(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The ending as the END SCREEN needs it (GE-2): the compact view plus
    the summary taken at the moment — totals, the Verdict's tier and lines,
    and the epilogue for a Fall or a Humbled Peace. Rides the end-turn road,
    `/load` and a `/command` that ended the war; `GET /campaign_end` returns
    every one. The client never recomputes any of it."""
    view = compact(record)
    if view is None:
        return None
    view["summary"] = copy.deepcopy(record.get("summary") or {})
    return view


# Flip lever (review round, Sept 25): False skips the CLOSE — the terminal
# summary stays as it was built at the stamp, and the unanswerable questions
# are left standing. It does NOT restore the pre-review /command-only attach
# (verification round): that attach was deleted, not kept behind this switch,
# so every response of a fallen campaign carries `game_over`/`ending` and
# the Final save either way.


def close_campaign(world) -> Optional[Dict[str, Any]]:
    """The war is over: finalize the TERMINAL record once, after whatever
    road stamped it has finished resolving, and clear every question nobody
    can answer.

    Called by every response (`main.build_base_response`), by the end-turn
    exits, by the Final save and by `/load` — idempotent (`closed`). The
    Emperor's death is stamped INSIDE the battle that kills him, before the
    battle is counted, before the province it takes changes hands; a summary
    built at the stamp said "0 battles" and laid him in state in a Paris
    that fell in the same fight. Rebuilt here, it reads the finished field.
    Returns the terminal record, or None.

    The summary is rebuilt ONCE; the clearing runs on EVERY call
    (verification round): a pause save taken after the Fall, or a question
    re-seeded by a road that runs after the response seam, would otherwise
    raise a card nobody can answer on every later response and load."""
    record = terminal_ending(world)
    if record is None:
        return record
    if not record.get("closed"):
        record["closed"] = True
        try:
            record["summary"] = build_campaign_summary(world, record)
        except Exception as exc:
            report(exc, "game_end.close_campaign: build_campaign_summary")
    clear_unanswerable(world)
    return record


def clear_unanswerable(world) -> None:
    """Every choice a fallen campaign can no longer act on — the ONE list
    (run once, by `close_campaign`; the end-turn exits and every response
    close the campaign). A superset of the legacy
    `TurnManager._clear_game_over_modal_state`, which the unarmed game-over
    paths keep. Every command endpoint refuses once the war is over, so a question left
    standing is a card nobody can answer: in the response that ended the
    war, in the Final save, and in the load that opens it."""
    dm = getattr(world, "dialogue_manager", None)
    if dm is not None:
        try:
            while dm.peek():
                dm.pop()
        except Exception as exc:
            report(exc, "game_end.clear_unanswerable: dm.peek / dm.pop")
    queue = getattr(world, "_popup_queue", None)
    if queue is not None:
        try:
            from backend.models.cooldown_manager import PopupQueue
            for popup_type in PopupQueue.PRIORITY_ORDER:
                queue.clear_type(popup_type)
        except Exception as exc:
            report(exc, "game_end.clear_unanswerable: import backend.models.cooldown_manager")
    for attr, empty in (("vassal_rebellion_imminent_popups", []),
                        ("nation_proclamation_popups", []),
                        ("pending_capture_choice", None),
                        ("pending_objection", None),
                        ("pending_strategic_objection", None),
                        ("pending_redemption", None),
                        ("pending_marshal_petition", None)):
        if hasattr(world, attr):
            try:
                setattr(world, attr, copy.copy(empty))
            except Exception as exc:
                report(exc, "game_end.clear_unanswerable: setattr / copy.copy")
    player = _player(world)
    for marshal in (getattr(world, "marshals", {}) or {}).values():
        if getattr(marshal, "nation", None) != player:
            continue
        if getattr(marshal, "pending_interrupt", None):
            marshal.pending_interrupt = None
        if getattr(marshal, "pending_glorious_charge", False):
            try:
                marshal.reset_recklessness()
            except Exception as exc:
                report(exc, "game_end.clear_unanswerable: marshal.reset_recklessness")
                marshal.pending_glorious_charge = False


def victory_check(world) -> Dict[str, Any]:
    """`_check_victory_conditions`' sandbox arm: game over only when a
    TERMINAL ending has been recorded. A pure read — the clocks tick in
    `process_end_of_turn`, never here (the check runs twice a turn)."""
    record = terminal_ending(world) if endings_armed(world) else None
    if record is None:
        return {"game_over": False, "result": None, "reason": None}
    return {"game_over": True, "result": "defeat",
            "reason": record.get("cause_line") or record.get("title") or ""}


def process_end_of_turn(world, turn_ended: int) -> List[Dict[str, Any]]:
    """The ONE per-turn caller (after `advance_turn`): tick the fall clocks,
    then — at the authored turn, if the campaign still stands — render the
    Verdict. Returns the endings stamped this tick."""
    if not endings_armed(world):
        return []
    from backend.game_logic import fall
    stamped: List[Dict[str, Any]] = []
    fell = fall.tick_fall_clocks(world)
    if fell is not None:
        view = (fall.get_fall_state(world) or {}).get("arms", {}).get(fell) or {}
        detail = {"arm": fell}
        if view:
            d = view.get("detail") or {}
            if fell == fall.ARM_CHAINS:
                detail["captor"] = d.get("captor", "")
                taken = int(d.get("captured_turn", -1))
                if taken >= 0:
                    # How long he was HELD (the clock counts only turns at
                    # war with the captor — a truce pauses it).
                    detail["captured_turn"] = taken
                    detail["held_turns"] = max(0, int(turn_ended) - taken + 1)
                    entry = (getattr(world, "fall_clock", {}) or {}).get(fall.ARM_CHAINS) or {}
                    detail["paused_turns"] = int(entry.get("paused_turns", 0) or 0)
            else:
                detail["realm"] = bool(d.get("realm"))
                detail["sword"] = bool(d.get("sword"))
                detail["held"] = sorted(
                    world.get_nation_regions(_player(world)) or [])
        rec = record_ending(world, "defeat", fell, detail=detail,
                            turn=int(turn_ended))
        if rec is not None:
            stamped.append(rec)
    # GE-3: E1 and the Congress's tick — after the fall clocks (a Fall this
    # turn ends everything: no dissolution, no proclamation) and BEFORE the
    # Verdict, so a Verdict on the same turn grades the Imperial Peace.
    if terminal_ending(world) is None:
        from backend.game_logic import congress as _congress
        stamped.extend(_congress.process_end_of_turn(world, int(turn_ended)))
        # The morning's Moniteur went to press inside the advance, before
        # this tick — its Congress column is re-set from the answers just
        # taken (review #42; dormant without a summons).
        from backend.game_logic import gazette as _gazette
        _gazette.recompose_congress_column(world)
        # VP-1 (S14b part 1): the designs' holds, latches and one-shot rewards
        # — after the Congress (a design's peace may latch it), before the
        # Verdict. THE DECISIVE PEACE's stamp is part 3's (its seam is held).
        from backend.game_logic import imperial_designs as _designs
        _designs.tick(world, int(turn_ended))
        # S14b part 3: THE DECISIVE PEACE — stamped here only, once.
        rec = _designs.stamp_decisive_peace(world, int(turn_ended))
        if rec is not None:
            stamped.append(rec)
        # Row FUN, Session FUN-3: the goal ladder — every goal met while the
        # turn turned is paid now and told by the morning report (built
        # after this tick). Its own arming: a world with no `goals` block
        # writes nothing.
        # (the review, lane 1: a failed settle never takes the turn's close down)
        try:
            from backend.game_logic import goal_ladder as _goal_ladder
            _goal_ladder.settle(world, _goal_ladder.WHERE_NIGHT)
        except Exception as exc:
            report(exc, "game_end.process_end_of_turn: goal_ladder.settle")
    vt = verdict_turn(world)
    if (vt is not None and int(turn_ended) >= vt
            and terminal_ending(world) is None
            and not has_ending(world, CAUSE_VERDICT)):
        rec = record_ending(world, "verdict", CAUSE_VERDICT,
                            turn=int(turn_ended))
        if rec is not None:
            stamped.append(rec)
    return stamped


# ════════════════════════════════════════════════════════════════════════
# "The Eagle Falls" — the Emperor's death (Sept 25, 2026).
# ════════════════════════════════════════════════════════════════════════

def sovereign_death_roll(world, marshal, cause: str) -> bool:
    """Does the sovereign whose corps was just annihilated DIE?

    Called from `WorldState.destroy_marshal`'s sovereign arm — the ONE
    removal seam — and nowhere else. Armed worlds only; battlefield causes
    only; a deterministic draw on the campaign seed (`seeded_int`, the
    `naval._pct_roll` idiom: the historical seed still ROLLS — the
    historical-neutral arms of `seeded_jitter`/`seeded_tiebreak` would make
    him immortal on the suite's own seed). No module RNG is consumed (M1–M7
    and 21 test files depend on its draw order). The namespace carries the
    turn, the man and the cause, so two annihilations are two rolls."""
    if not endings_armed(world):
        return False
    if str(cause) not in BATTLEFIELD_CAUSES:
        return False
    if getattr(marshal, "captured_by", ""):
        return False
    from backend.game_logic.campaign_variance import seeded_int
    seed = str(getattr(world, "campaign_seed", "historical") or "historical")
    namespace = (f"sovereign::death::{int(getattr(world, 'current_turn', 0) or 0)}"
                 f"::{marshal.name}::{cause}")
    return seeded_int(seed, namespace, 0, 99) < int(SOVEREIGN_DEATH_CHANCE_PCT)


def record_sovereign_death(world, marshal, cause: str, victor: str = "",
                           location: str = "") -> None:
    """After the sovereign's removal: the ending (player) or nothing more
    (a foreign sovereign — GR5 by construction; none is authored in 1805).
    `location` is the FIELD he fell on (an attacker is destroyed before he
    advances, so his own `location` is still the province he marched from)."""
    if marshal.nation != getattr(world, "player_nation", None):
        return
    record_ending(world, "defeat", CAUSE_EAGLE_FALLS, detail={
        "location": str(location or getattr(marshal, "location", "") or ""),
        "cause": str(cause),
        "victor": str(victor or ""),
        "sovereign": marshal.name,
    })


# ════════════════════════════════════════════════════════════════════════
# campaign_totals — the display-only accumulator (R4, GR6).
# ════════════════════════════════════════════════════════════════════════

_COUNTERS = (
    "battles_fought", "battles_won", "battles_lost", "battles_drawn",
    "men_lost", "men_inflicted", "battles_in_person",
    "provinces_taken", "provinces_lost",
    "provinces_ceded", "provinces_gained_by_treaty",
    "enemy_marshals_taken", "own_marshals_taken",
    "marshals_fallen", "enemy_corps_destroyed",
    "coalitions_faced", "peaces_signed",
)
TREATY_MEMORY = 12
COALITION_MEMORY = 12


def totals(world) -> Dict[str, Any]:
    """The accumulator, with every key present (lazily completed)."""
    data = getattr(world, "campaign_totals", None)
    if not isinstance(data, dict):
        data = {}
        world.campaign_totals = data
    for key in _COUNTERS:
        data.setdefault(key, 0)
    # A record kept before the distinct list existed (a 975f1f13 save that
    # had already lost provinces): the distinct count and its courts cannot
    # be recovered, so the epilogue counts the LOSSES instead — the unit the
    # old record kept (verification round: "One province was lost, to
    # Austria." after six were lost, the one listed to Britain).
    if ("lost_regions" not in data
            and int(data.get("provinces_lost", 0) or 0) > 0):
        data["lost_regions_partial"] = True
    data.setdefault("lost_to", {})
    data.setdefault("taken_from", {})
    data.setdefault("lost_regions", [])
    data.setdefault("lost_region_to", {})
    data.setdefault("coalition_names", [])
    data.setdefault("treaties", [])
    data.setdefault("greatest_victory", None)
    data.setdefault("worst_defeat", None)
    data.setdefault("opening", {})
    return data


def _player(world) -> str:
    return str(getattr(world, "player_nation", "") or "")


def count_battle(world, *, player_side: str, won: bool, lost: bool,
                 inflicted: int, suffered: int, name: str, region: str,
                 enemy: str, in_person: bool = False) -> None:
    """One battle the player's army fought (every combat path's pipeline,
    plus the auto-charge's mirrored arm)."""
    data = totals(world)
    data["battles_fought"] += 1
    if won:
        data["battles_won"] += 1
    elif lost:
        data["battles_lost"] += 1
    else:
        data["battles_drawn"] += 1
    data["men_lost"] += max(0, int(suffered or 0))
    data["men_inflicted"] += max(0, int(inflicted or 0))
    if in_person:
        data["battles_in_person"] += 1
    row = {
        "name": str(name or f"the fighting at {region}"),
        "turn": int(getattr(world, "current_turn", 0) or 0),
        "region": str(region or ""),
        "enemy": str(enemy or ""),
        "inflicted": max(0, int(inflicted or 0)),
        "suffered": max(0, int(suffered or 0)),
        "side": str(player_side),
    }
    best = data.get("greatest_victory")
    if won and (not isinstance(best, dict)
                or row["inflicted"] > int(best.get("inflicted", 0))):
        data["greatest_victory"] = row
    worst = data.get("worst_defeat")
    if lost and (not isinstance(worst, dict)
                 or row["suffered"] > int(worst.get("suffered", 0))):
        data["worst_defeat"] = row


def count_capture(world, old_controller: str, capturing_nation: str,
                  region: str = "") -> None:
    """A province changing hands by force with the player on one side.
    `lost_regions` keeps the DISTINCT provinces lost (a province lost twice
    is one province — the epilogue says so), bounded by the map, and
    `lost_region_to` the court that took each LAST (verification round: the
    courts were ranked by capture events against a distinct count, so a
    province lost three times to Austria outweighed two lost to Britain)."""
    player = _player(world)
    if not player or old_controller == capturing_nation:
        return
    if capturing_nation == player and old_controller:
        data = totals(world)
        data["provinces_taken"] += 1
        data["taken_from"][old_controller] = int(
            data["taken_from"].get(old_controller, 0)) + 1
    elif old_controller == player and capturing_nation:
        data = totals(world)
        data["provinces_lost"] += 1
        data["lost_to"][capturing_nation] = int(
            data["lost_to"].get(capturing_nation, 0)) + 1
        if region:
            lost_regions = data.setdefault("lost_regions", [])
            if region not in lost_regions:
                lost_regions.append(str(region))
            data.setdefault("lost_region_to", {})[str(region)] = str(capturing_nation)


def count_marshal_captured(world, marshal_nation: str, captor: str) -> None:
    player = _player(world)
    if captor == player:
        totals(world)["enemy_marshals_taken"] += 1
    elif marshal_nation == player:
        totals(world)["own_marshals_taken"] += 1


def count_marshal_destroyed(world, marshal_nation: str, cause: str,
                            victor: str) -> None:
    player = _player(world)
    if marshal_nation == player and cause not in ("dismissed", "nation_eliminated"):
        totals(world)["marshals_fallen"] += 1
    elif victor and victor == player and marshal_nation != player:
        totals(world)["enemy_corps_destroyed"] += 1


def count_coalition(world, name: str) -> None:
    data = totals(world)
    data["coalitions_faced"] += 1
    names = data["coalition_names"]
    if name:
        names.append(str(name))
        del names[:-COALITION_MEMORY]


def seed_opening(world) -> None:
    """At boot (from_scenario only — never at load): what the reign began
    with, for the Verdict and the epilogue."""
    player = _player(world)
    if not player:
        return
    data = totals(world)
    data["opening"] = {
        "turn": int(getattr(world, "current_turn", 1) or 1),
        "provinces": int(len(getattr(world, "nation_starting_regions", {})
                             .get(player, []) or [])),
        "satellites": sorted(v for v, row in (getattr(world, "vassals", {}) or {}).items()
                             if isinstance(row, dict) and row.get("lord") == player),
    }
    coalition = getattr(world, "active_coalition", None) or {}
    if isinstance(coalition, dict) and coalition.get("target_nation") == player:
        count_coalition(world, str(coalition.get("name") or ""))


def backfill_record(world) -> None:
    """A save from before GE-1, armed at load (`save_manager`'s backfill):
    the opening seeded as boot would have (the homeland from the scenario's
    own starting regions), `record_since_turn` stamped so the summary says
    where the record begins, and a CONQUEST title record — quiet clock
    starting now — for every province held off its holder's homeland, so a
    conquest made before the upgrade can still earn title (review round:
    "held" forever, invisible to GE-3's count). One scan, at load only."""
    data = totals(world)
    if not data.get("opening"):
        seed_opening(world)
    data["record_since_turn"] = int(getattr(world, "current_turn", 0) or 0)
    store = _title_store(world)
    if store:
        return
    owners: Dict[str, str] = {}
    for nation, names in (getattr(world, "nation_starting_regions", {}) or {}).items():
        for name in names or []:
            owners.setdefault(name, nation)
    turn = int(getattr(world, "current_turn", 0) or 0)
    for name, region in (getattr(world, "regions", {}) or {}).items():
        holder = getattr(region, "controller", "") or ""
        if not holder or _is_homeland(world, name, holder):
            continue
        store[name] = {"kind": TITLE_CONQUEST, "since": turn,
                       "from": owners.get(name, ""), "holder": holder,
                       "house": str(world._top_overlord(holder) or holder)}
    # A carve made before the upgrade is a cession like one made after it
    # (verification round): its provinces the client still holds take the
    # carve's treaty record.
    for tag, row in (getattr(world, "vassals", {}) or {}).items():
        if not isinstance(row, dict) or not row.get("carved_from"):
            continue
        carved = [p for p in (row.get("regions") or [])
                  if getattr((getattr(world, "regions", {}) or {}).get(p),
                             "controller", "") == tag]
        record_carve_titles(world, carved, str(row.get("carved_from")), tag,
                            str(row.get("lord") or ""))


# ════════════════════════════════════════════════════════════════════════
# province_title — the stabilization substrate (ENDGAME_PLAN §2.2).
# ════════════════════════════════════════════════════════════════════════

TITLE_CONQUEST = "conquest"
TITLE_TREATY = "treaty"


def _title_store(world) -> Dict[str, Dict[str, Any]]:
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        store = {}
        world.province_title = store
    return store


def _is_homeland(world, region: str, nation: str) -> bool:
    return region in (getattr(world, "nation_starting_regions", {}) or {}).get(nation, [])


def record_province_title(world, region: str, kind: str, from_nation: str,
                          receiver: str, house: str = "",
                          retained: bool = False) -> None:
    """Write (or clear) the title record when `region` changes hands.

    `house` (verification round) is the court the title belongs to — the
    SIGNATORY of a treaty, the conquering bloc's leader for a conquest
    (default: the receiver's top overlord). It is what survives a hand-off:
    the record follows the province to any holder of the same house (a
    satellite given it, the lord reclaiming it), and a signature is broken
    only by the two courts that signed it. GR5: written for every nation. A
    province returning to its own homeland court needs no record (homeland
    is title by construction) — the record is popped. Never raises (a title
    is display substrate, never a reason to fail a capture).

    `retained` (SR-1a): the title is a status-quo retention — a signed peace
    left the province in the holder's hands with no clause naming it. It
    counts as a treaty title and breaks like one, and it is never
    reconciled (the ceder signed no cession)."""
    if not region or not receiver:
        return
    try:
        store = _title_store(world)
        if str(kind) == TITLE_TREATY:
            # FUN-2b (row FUN, "peace terms priced"): land moved by treaty
            # frightens like a capture on its way into France's house and
            # calms the court it goes to on its way out — read BEFORE the
            # homeland pop (a hand-back IS a homeland return) and with the
            # title as it stood (land the house already held paid its fear).
            # (its own guard — the review, lane 1: a fault in the fear must
            # never cost the province its title)
            try:
                from backend.game_logic import fear as _fear
                _fear.treaty_moves_land(world, str(region), str(from_nation or ""),
                                        str(receiver), dict(store.get(region) or {}),
                                        house=str(house or ""))
            except Exception as exc:
                report(exc, "game_end.record_province_title: fear.treaty_moves_land")
        if _is_homeland(world, region, receiver):
            store.pop(region, None)
            # T4-2b: the court's own ground comes home — its authored
            # capital returns the seat; a court left seatless seats itself.
            a_province_comes_home(world, str(region), str(receiver))
            return
        rec = {
            "kind": str(kind),
            "since": int(getattr(world, "current_turn", 0) or 0),
            "from": str(from_nation or ""),
            "holder": str(receiver),
            "house": str(house or world._top_overlord(receiver) or receiver),
        }
        if retained:
            rec["retained"] = True
        store[region] = rec
        if str(kind) == TITLE_TREATY:
            # T4-2b: a treaty that titles a court's seat to another holder.
            a_treaty_takes_a_seat(world, str(region), str(from_nation or ""),
                                  str(receiver))
    except Exception as exc:
        report(exc, "game_end.record_province_title: _title_store")
        return


# ════════════════════════════════════════════════════════════════════════
# T4-2b — the court removes (DYNAMISM_SPEC.md §3c, "The seat"; session A,
# November 10, 2026 — the user's "use best judgment but focus on utmost
# quality" at T4-2's plan).
#
# A court whose seat a treaty of its OWN house titles to another holder
# removes to the richest homeland province still in its hands (authored
# order breaks ties) — the Bavarian court at Würzburg in 1805, the
# Habsburgs out of Vienna, the Bourbons of Naples at Palermo — and returns
# the day its authored capital comes home. Only a signature moves a seat:
# an OCCUPIED capital stays the capital (its recapture is still the
# court's first business), and a treaty between two other courts moves no
# third court's seat. The player's house is exempt on either side (T4-2's
# own exemption): Paris signed away is the Emperor's own catastrophe and no
# rule softens it, and a court whose capital HIS house holds by treaty stays
# under the knife — the Congress's hold (RS-D1) reads that capital in his
# hands. The rule binds between the AI courts.
#
# Two reads of "the capital", kept apart: the court's SEAT is where it
# sits (`world.get_nation_capital` — the guard, the diplomatic point, the
# war score, the conduct rule's "enemy's seat", the homing); the capital
# whose LOSS is its grievance is the authored one (`historic_capital` —
# the punitive bar, the partition manner, the Revanche).
#
# NO new store, NO new serialized field: `world.nation_capitals` is
# in-memory (rebuilt from the authored table at construction), so the
# moved seat rides the new seat's serialized `Region.is_capital` flag and
# is re-derived at load (`rederive_moved_seats`). The authored capital
# keeps its own flag — a capital-class city regens toward its holder's
# tier, as any captured capital does. ONE writer of the map and the flag:
# `_seat_the_court`; its three callers are the two arms of the treaty-title
# chokepoint above and a fallen court's reset.
# ════════════════════════════════════════════════════════════════════════

def a_court_removes_its_seat() -> bool:
    """T4-2b seam: a court whose seat is signed away moves it, and the
    seat returns with the authored capital. Down: a court's seat is its
    authored capital for ever (the pre-T4-2b world — a court that signed
    its capital away read "capital lost" until it fell)."""
    return True


def authored_capital(world, nation: str) -> str:
    """The capital the scenario AUTHORS for `nation` — the map's own table
    (Europe or legacy), or a carved client's template capital; '' when
    none. The live seat is `world.get_nation_capital`."""
    if getattr(world, "sovereign_map", "legacy") == "europe":
        from backend.nation_config import EUROPE_NATION_CAPITALS as table
    else:
        from backend.models.region import NATION_CAPITALS as table
    capital = table.get(nation)
    if capital:
        return str(capital)
    record = (getattr(world, "nation_formations", None) or {}).get(nation) or {}
    template = ((getattr(world, "formable_nations", None) or {})
                .get(str(record.get("template") or "")) or {})
    provinces = [str(p) for p in (template.get("provinces") or []) if p]
    return provinces[0] if provinces else ""


def seat_is_removed(world, nation: str) -> bool:
    """Has the court's seat removed? — its live seat is not its authored
    capital, and that capital is out of its hands (the rule's own
    precondition; a world that carries no capital map of its own, a test
    double, reads False)."""
    capitals = getattr(world, "nation_capitals", None)
    if not isinstance(capitals, dict):
        return False
    seat = str(capitals.get(nation) or "")
    home = authored_capital(world, nation)
    if not seat or not home or seat == home:
        return False
    region = (getattr(world, "regions", None) or {}).get(home)
    return region is not None and getattr(region, "controller", None) != nation


def historic_capital(world, nation: str) -> str:
    """The capital whose LOSS is the court's grievance — the authored one.
    A seat that has removed is where the court sits, not what it lost: the
    punitive bar, the partition manner and the Revanche ask "did they take
    the capital", and Munich stays the answer while the court sits at
    Würzburg. The live seat for every court that has not removed."""
    if seat_is_removed(world, nation):
        return authored_capital(world, nation)
    return str(world.get_nation_capital(nation) or "")


def seat_as_metonym(world, nation: str) -> str:
    """The seat's name where it may stand for the court — "Vienna", "the
    cabinet of Berlin" — which is only while the court sits at its AUTHORED
    capital (a city's name); '' once the seat has removed (the new seat is
    a province's name, no court's metonym), and the caller names the court."""
    if seat_is_removed(world, nation):
        return ""
    return str(world.get_nation_capital(nation) or "")


def _same_house(world, a: str, b: str) -> bool:
    return bool(a) and bool(b) and (
        str(world._top_overlord(a) or a) == str(world._top_overlord(b) or b))


def _seat_candidate(world, court: str, leaving: str = "", keep: str = "") -> str:
    """The richest homeland province in the court's own hands that is no
    capital already (authored order breaks ties); '' when it holds none.
    `keep` is the temporary seat it sits at now, weighed with the rest.
    Walks the court's homeland only (Rule 8)."""
    regions = getattr(world, "regions", {}) or {}
    best, best_income = "", -1
    for name in (getattr(world, "nation_starting_regions", {}) or {}).get(court) or []:
        region = regions.get(name)
        if (name == leaving or region is None or region.controller != court
                or (getattr(region, "is_capital", False) and name != keep)):
            continue
        income = int(getattr(region, "income_value", 0) or 0)
        if income > best_income:
            best, best_income = str(name), income
    return best


def _seat_the_court(world, court: str, seat: str) -> bool:
    """THE one writer of a court's seat — the map AND the region flag
    (`formations._seed_client_roster`'s pattern: both garrison seams key off
    `region.is_capital`, never the map). A TEMPORARY seat left behind is a
    province again: its flag comes down and its guard goes with the court —
    home with it when the seat returns in the court's own hands. A new
    temporary seat is guarded at once (to the court's tier target, as a
    carved client's capital is), never a detachment's province."""
    regions = getattr(world, "regions", {}) or {}
    new_region = regions.get(seat)
    if new_region is None:
        return False
    from backend.game_logic.formations import _ensure_owned_capitals
    _ensure_owned_capitals(world)
    old = str(world.nation_capitals.get(court) or "")
    if old == seat:
        return False
    home = authored_capital(world, court)
    world.nation_capitals[court] = seat
    guard = 0
    old_region = regions.get(old)
    if old_region is not None and old != home:
        old_region.is_capital = False
        if not getattr(old_region, "garrison_detachment", False):
            if old_region.controller == court:
                guard = int(getattr(old_region, "garrison_strength", 0) or 0)
            old_region.garrison_strength = 0
    if seat != home:
        new_region.is_capital = True
        guard = int(world.get_capital_garrison_target(court))
    if (guard > 0 and new_region.controller == court
            and not getattr(new_region, "garrison_detachment", False)):
        new_region.garrison_strength = max(
            int(getattr(new_region, "garrison_strength", 0) or 0), guard)
    if hasattr(world, "invalidate_active_nations_cache"):
        world.invalidate_active_nations_cache()
    return True


SEAT_REMOVED = "court_removed"      # `province_returned`'s outcome keys —
SEAT_RETURNED = "court_returned"    # no new log type


def _removal_this_turn(world, court: str):
    """The log row of the court's removal THIS turn, or None — the one
    sentence a turn's removal is, and the mark of a peace still settling."""
    turn = int(getattr(world, "current_turn", 0) or 0)
    for row in reversed((getattr(world, "event_log", None) or [])[-80:]):
        if (row.get("type") == "province_returned" and row.get("nation") == court
                and row.get("outcome") == SEAT_REMOVED and row.get("turn") == turn):
            return row
    return None


def _say_the_seat(world, court: str, seat: str, outcome: str,
                  lost: str = "", holder: str = "") -> None:
    """One campaign-log row (an existing type, `province_returned`, keyed
    by its `outcome`) and one dispatch line a move. A second removal in the
    same turn — one treaty signing away the capital and then the province
    the court had just removed to — rewrites the first row and line: the
    turn's removal is ONE sentence, naming the capital actually left."""
    from backend.game_logic.dispatch import queue_dispatch_event
    from backend.game_logic.formations import formed_display_name
    turn = int(getattr(world, "current_turn", 0) or 0)
    row = _removal_this_turn(world, court) if outcome == SEAT_REMOVED else None
    if row is not None:
        row["region"] = seat
        for queued in reversed(getattr(world, "pending_dispatch_events", None) or []):
            if (queued.get("type") == "court_removes"
                    and (queued.get("template_vars") or {}).get("nation") == court
                    and queued.get("queued_turn") == turn):
                queued["template_vars"]["seat"] = seat
                break
        return
    world.log_event({
        "type": "province_returned",
        "nation": court, "target_nation": holder, "region": seat,
        "outcome": outcome, "lost": lost, "by": "seat", "turn": turn,
    })
    if outcome == SEAT_REMOVED:
        queue_dispatch_event(world, "court_removes", {
            "nation": court, "seat": seat, "lost": lost,
            "holder_name": formed_display_name(world, holder) if holder else "another court",
        }, "always")
    else:
        queue_dispatch_event(world, "court_returns", {
            "nation": court, "seat": seat}, "always")


def _court_removes(world, court: str, lost: str, holder: str) -> bool:
    seat = _seat_candidate(world, court, leaving=lost)
    if not seat or not _seat_the_court(world, court, seat):
        return False
    _say_the_seat(world, court, seat, SEAT_REMOVED, lost=lost, holder=holder)
    return True


def _seat_signed_away(world, court: str, seat: str) -> str:
    """The holder a treaty of the court's own house titled `seat` to, or ''
    — the standing form of `a_treaty_takes_a_seat`'s condition."""
    region = (getattr(world, "regions", {}) or {}).get(seat)
    rec = (getattr(world, "province_title", None) or {}).get(seat) or {}
    holder = str(rec.get("holder") or "")
    if (region is None or region.controller == court or not holder
            or holder == court or rec.get("kind") != TITLE_TREATY
            or not _same_house(world, str(rec.get("from") or ""), court)
            or _in_the_emperors_hands(world, holder)):
        return ""
    return holder


def the_emperors_treaty_moves_a_seat() -> bool:
    """T5-SEAT seam (DY-1g, session B, November 10, 2026 — the user's
    "reason best solution for gameplay" on the seat's boundaries): a court
    whose capital the PLAYER's house takes by treaty removes its seat like
    any other (his Pressburg is the most-played road, and every read that
    follows the seat — the guard, the AI's object, the war score, the
    homing — read a province the court did not hold); the Congress's
    recognition by defeat reads the HISTORIC capital (`historic_capital`),
    so its hold is unchanged. The player's OWN court never removes
    (boundary 1 kept: Paris signed away is the Fall's story). Down: session
    A's boundary (2) — a capital in the Emperor's hands by treaty moves no
    seat."""
    return True


def _in_the_emperors_hands(world, holder: str) -> bool:
    """A capital the PLAYER's house holds by treaty moved no seat at session
    A: the Emperor's table is its own (T4-2's exemption, the player's house
    on either side), and the Congress's whole hold on such a court (RS-D1's
    recognition by defeat) read that capital in his bloc. T5-SEAT: the
    Congress reads the historic capital now, so with the seam up this stops
    nothing and the court removes."""
    if the_emperors_treaty_moves_a_seat():
        return False
    player = str(getattr(world, "player_nation", "") or "")
    return bool(player) and _same_house(world, holder, player)


def a_treaty_takes_a_seat(world, region: str, ceder: str, receiver: str) -> None:
    """T4-2b — the treaty-title chokepoint's first arm: a TREATY record was
    just written on `region` for `receiver`, signed away by `ceder`. Every
    court whose CURRENT seat it is — and whose own house signed it (the
    court itself, its lord for it) — removes. A court with no homeland
    province in hand stays where it is until one comes home
    (`a_province_comes_home`). Never for a capital titled to the player's
    house (`_in_the_emperors_hands`). Reads one dict of courts (Rule 8)."""
    if not a_court_removes_its_seat() or _in_the_emperors_hands(world, receiver):
        return
    capitals = getattr(world, "nation_capitals", None) or {}
    player = str(getattr(world, "player_nation", "") or "")
    for court in sorted(c for c, seat in capitals.items() if seat == region):
        if court in (receiver, player) or not _same_house(world, ceder, court):
            continue
        _court_removes(world, court, region, receiver)


def a_province_comes_home(world, region: str, court: str) -> None:
    """T4-2b — the chokepoint's second arm (the record popped: a return by
    treaty, a liberation, the court's own recapture). The AUTHORED capital
    home in the court's hands returns the seat; any other homeland province
    seats a court whose seat was signed away while it held none."""
    if not a_court_removes_its_seat():
        return
    if court == str(getattr(world, "player_nation", "") or ""):
        return
    seat = str((getattr(world, "nation_capitals", None) or {}).get(court) or "")
    if not seat or seat == region:
        return
    held = (getattr(world, "regions", {}) or {}).get(region)
    if held is None or held.controller != court:
        return
    if region == authored_capital(world, court):
        if _seat_the_court(world, court, region):
            _say_the_seat(world, court, region, SEAT_RETURNED)
        return
    holder = _seat_signed_away(world, court, seat)
    if holder:
        _court_removes(world, court, seat, holder)
        return
    # The peace is still settling: a cession is applied before the same
    # treaty's evacuations come home, so the court first sat at whatever it
    # held in that hour. A richer province home in the removal's own turn
    # takes the seat — "the richest homeland province not signed away" is
    # read once the peace has settled, and the turn's removal stays ONE
    # sentence.
    if _removal_this_turn(world, court) is not None:
        best = _seat_candidate(world, court, keep=seat)
        if best and best != seat and _seat_the_court(world, court, best):
            _say_the_seat(world, court, best, SEAT_REMOVED)


def restore_authored_seat(world, court: str) -> None:
    """T4-2b — a court that falls leaves no seat behind: the map reads its
    authored capital again and the temporary flag comes down (silent — the
    fall is its own event). Called by `WorldState._eliminate_nation`."""
    home = authored_capital(world, court)
    seat = str((getattr(world, "nation_capitals", None) or {}).get(court) or "")
    if home and seat and seat != home:
        _seat_the_court(world, court, home)


def rederive_moved_seats(world) -> None:
    """T4-2b at LOAD (`WorldState.from_dict`, after the formations' block
    and the regions): `nation_capitals` is rebuilt from the authored table,
    so a moved seat is re-read off its flag — a court whose authored
    capital is not in its hands sits at the homeland province flagged
    capital that is no court's authored capital (the one in its own hands
    first, then authored order). One region scan, at load only."""
    capitals = getattr(world, "nation_capitals", None)
    regions = getattr(world, "regions", {}) or {}
    if not isinstance(capitals, dict) or not regions:
        return
    authored = {str(c) for c in capitals.values() if c}
    flagged = {name for name, region in regions.items()
               if getattr(region, "is_capital", False) and name not in authored}
    if not flagged:
        return
    homes = getattr(world, "nation_starting_regions", {}) or {}
    for court, capital in sorted(capitals.items()):
        seat_region = regions.get(capital)
        if seat_region is None or seat_region.controller == court:
            continue
        mine = [name for name in homes.get(court) or [] if name in flagged]
        if not mine:
            continue
        held = [name for name in mine if regions[name].controller == court]
        from backend.game_logic.formations import _ensure_owned_capitals
        _ensure_owned_capitals(world)
        world.nation_capitals[court] = str((held or mine)[0])
        flagged.discard(world.nation_capitals[court])


def _bloc_of(world, leader: str) -> List[str]:
    """The leader plus every court whose top overlord it is — the title
    rule's bloc (never allies; `titled_provinces`' own definition)."""
    out = [leader]
    for name in sorted(getattr(world, "vassals", {}) or {}):
        if name != leader and world._top_overlord(name) == leader:
            out.append(name)
    return out


def home_nation_of(world, region_name: str) -> str:
    """DDB-12: a province's home nation — its `starting_controller` where the
    map authors one, else the court whose starting homeland lists it (the
    Europe map's own record, `nation_starting_regions`). '' when none."""
    region = (getattr(world, "regions", {}) or {}).get(region_name)
    authored = str(getattr(region, "starting_controller", "") or "") if region else ""
    if authored:
        return authored
    for nation, regions in (getattr(world, "nation_starting_regions", {}) or {}).items():
        if region_name in (regions or []):
            return str(nation)
    return ""


def _co_belligerent(world, home: str, holder: str, ceder: str) -> bool:
    """`home` fought `ceder` beside `holder`: allied to the holder (or its
    lord / its client), or itself still at war (or in truce) with the ceder."""
    if not home or home in (holder, ceder):
        return False
    if home not in (world.get_active_nations() or []):
        return False
    if world.get_diplomatic_state(home, holder) in ("ALLIANCE", "DEFENSIVE_ALLIANCE", "VASSAL"):
        return True
    if world._top_overlord(holder) == home or world._top_overlord(home) == holder:
        return True
    return world.get_diplomatic_state(home, ceder) in ("WAR", "ARMISTICE")


def homeland_returns(world, holder_leader: str, ceder: str,
                     kept: Dict[str, List[str]]) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """DDB-12 (Pre-Deploy S13b, October 14, 2026): split a retention map. A
    province whose home nation is a CO-BELLIGERENT of its holder (outside the
    holder's bloc, not the ceder) — retaken from the enemy by an ally — is
    titled back to its home nation by the status quo, never to the ally (the
    sea #18: France's Franche-Comte went Bavarian at the peace). Returns
    (kept, returned) — `returned` keyed by the home nation. Pure read."""
    bloc = set(_bloc_of(world, holder_leader))
    keep: Dict[str, List[str]] = {}
    back: Dict[str, List[str]] = {}
    for holder, regions in (kept or {}).items():
        for region_name in regions:
            home = home_nation_of(world, region_name)
            if home and home not in bloc and _co_belligerent(world, home, holder, ceder):
                back.setdefault(home, []).append(region_name)
            else:
                keep.setdefault(holder, []).append(region_name)
    return ({h: sorted(r) for h, r in keep.items()},
            {h: sorted(r) for h, r in back.items()})


def ally_homeland_returns(world, holder_leader: str, ceder: str) -> Dict[str, List[str]]:
    """PC-F75 (S13e part 4, October 17, 2026) — verified real: `homeland_
    returns` splits only what `status_quo_retentions` lists (the CEDER's
    homeland and ground captured FROM the ceder), so a co-belligerent's
    homeland retaken from the ceder's ALLY never reached it: Carniola —
    Austria's, taken by Bavaria, retaken by Britain — stayed British
    through the France–Britain peace while Russia's Carniola, captured from
    France herself, went home. The ONE rule, read beside the other: a
    province the holder's bloc holds whose conquest record names a member
    of the ceder's bloc (its allies and clients — `get_bloc_members`), whose
    home nation is a co-belligerent of the holder (not the holder, not of
    the ceder's bloc), goes home at the peace. Pure read; {home: [regions]}."""
    out: Dict[str, List[str]] = {}
    if not holder_leader or not ceder or holder_leader == ceder:
        return out
    store = getattr(world, "province_title", None)
    store = store if isinstance(store, dict) else {}
    ceder_bloc = set(world.get_bloc_members(ceder) or []) | {ceder}
    for holder in _bloc_of(world, holder_leader):
        for region_name in world.get_nation_regions(holder) or []:
            rec = store.get(region_name) or {}
            if not (isinstance(rec, dict) and rec.get("kind") == TITLE_CONQUEST):
                continue
            taken_from = str(rec.get("from") or "")
            if taken_from == ceder or taken_from not in ceder_bloc:
                continue
            home = home_nation_of(world, region_name)
            if not home or home == holder or home in ceder_bloc:
                continue
            if not _co_belligerent(world, home, holder, ceder):
                continue
            out.setdefault(home, []).append(region_name)
    return {h: sorted(r) for h, r in out.items()}


def _return_home(world, region_name: str, home: str, holder: str) -> None:
    """The status quo's homeland return — moved as a treaty cession moves a
    province (controller, stability 50; the homeland's title record is
    popped by construction)."""
    region = world.regions.get(region_name)
    if region is None:
        return
    region.controller = home
    region.stability = 50
    if hasattr(world, "invalidate_active_nations_cache"):
        world.invalidate_active_nations_cache()
    record_province_title(world, region_name, TITLE_TREATY, holder, home)
    world.log_event({
        "type": "province_returned",
        "nation": home, "target_nation": holder, "region": region_name,
        "outcome": "returned", "by": "status_quo",
        "turn": int(getattr(world, "current_turn", 0) or 0),
    })


def a_peace_evacuates_what_it_does_not_cede() -> bool:
    """T3-6 "occupation is not annexation" (DYNAMISM_SPEC.md §8 row T3-6,
    the residual debt ruled November 9, 2026 — the user's "make best call,
    best design not easiest"): at a peace between AI courts, the winner
    keeps what the treaty cedes and its authored aims, and EVACUATES the
    rest of the loser's homeland it occupies — Pressburg (Vienna evacuated,
    Venetia and the Tyrol kept). Armies still occupy what they enter during
    the war; only the peace decides what is kept. The player's peaces keep
    SR-1a whole (and PC-R3's held line). Down: SR-1a's retention for every
    peace (an AI court keeps all it holds of the loser's)."""
    return True


def a_peace_evacuates_a_third_courts_ground() -> bool:
    """BA-5's ruling 1, built as it pre-decided (row BA, session BA-6 — BA6-X8,
    November 17, 2026: "it is built before the gate is read if the ambient
    line ever reads above 0"; the final measure read 1 — rivoli, Saxony
    holding Swabia): T3-6's law of peace reaches a third court's ground. At a
    peace between AI courts, ground the holder took FROM the ceder — a
    province the ceder held, whosever homeland it is (Swabia, Bavaria's,
    held by Austria) — that lies outside what the holder may keep goes back
    to the ceder, as the ceder's own homeland already does: a peace
    evacuates what it does not cede. The holder's own homeland never goes;
    the player's peaces keep SR-1a. Down (False): only the ceder's homeland
    goes home (Saxony kept Swabia by the treaty's retention)."""
    return True


def aim_evacuations(world, nation_a: str, nation_b: str, holder_leader: str,
                    ceder: str, kept: Dict[str, List[str]]
                    ) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """T3-6 — split a retention map at a peace between AI courts: the
    CEDER's homeland an AI holder occupies OUTSIDE what it may keep
    (`war_council.keepable_regions` — its house's authored aims and the
    articles it declared) goes home; the rest is retained as before.
    Untouched (returns the map whole) with the seam down, or when either
    signatory belongs to the player's house (the human's peace keeps
    SR-1a — and the AI's dictated letters their held line). Ground that
    is not the ceder's homeland stays retained (its home may be a third
    court's). Pure read; (kept, evacuated) keyed by the holder."""
    if not a_peace_evacuates_what_it_does_not_cede():
        return kept, {}
    player = str(getattr(world, "player_nation", "") or "")
    if player and player in {world._top_overlord(nation_a) or nation_a,
                             world._top_overlord(nation_b) or nation_b}:
        return kept, {}
    from backend.game_logic.war_council import keepable_regions
    home = set((getattr(world, "nation_starting_regions", {}) or {}).get(ceder, []) or [])
    keep: Dict[str, List[str]] = {}
    gone: Dict[str, List[str]] = {}
    third = a_peace_evacuates_a_third_courts_ground()
    for holder, regions in (kept or {}).items():
        allowed = keepable_regions(world, holder, ceder)
        for region_name in regions:
            # BA6-X8: a third court's ground the holder took from the ceder
            # goes back too (`status_quo_retentions` keeps only the ceder's
            # homeland or ground captured FROM the ceder) — never the
            # holder's own homeland
            outside = region_name not in allowed and (
                region_name in home
                or (third and not _is_homeland(world, region_name, holder)))
            if outside:
                gone.setdefault(holder, []).append(region_name)
            else:
                keep.setdefault(holder, []).append(region_name)
    return ({h: sorted(r) for h, r in keep.items()},
            {h: sorted(r) for h, r in gone.items()})


def status_quo_retentions(world, holder_leader: str, ceder: str,
                          *, forecast: bool = False) -> Dict[str, List[str]]:
    """The provinces `holder_leader`'s bloc holds of `ceder`'s that a peace
    between the two leaves in its hands: the ceder's homeland, or ground
    captured FROM the ceder (a conquest record naming it). Pure read; the
    map is `{holder: [regions]}`. A holder still at WAR with the ceder on
    its own account (a satellite whose pair the lord's peace has not yet
    resolved) retains nothing — the peace is not its yet.

    SF7-X7: `forecast=True` reads the same rule BEFORE the peace, for the
    proposal's own forecast — the pair is still at war then, and the whole
    bloc follows its lord into the peace (SR-1b), so the at-war skip does
    not apply."""
    out: Dict[str, List[str]] = {}
    if not holder_leader or not ceder or holder_leader == ceder:
        return out
    home = set((getattr(world, "nation_starting_regions", {}) or {}).get(ceder, []) or [])
    store = getattr(world, "province_title", None)
    store = store if isinstance(store, dict) else {}
    for holder in _bloc_of(world, holder_leader):
        if not forecast and world.is_at_war(holder, ceder):
            continue
        kept: List[str] = []
        for region_name in world.get_nation_regions(holder) or []:
            rec = store.get(region_name) or {}
            # A live SIGNED title (a cession this holder was ceded, or an
            # earlier retention) is already a title — never overwritten.
            if (isinstance(rec, dict) and rec.get("kind") == TITLE_TREATY
                    and str(rec.get("holder") or "") == holder):
                continue
            if region_name in home:
                kept.append(region_name)
            elif (isinstance(rec, dict) and rec.get("kind") == TITLE_CONQUEST
                    and str(rec.get("from") or "") == ceder):
                kept.append(region_name)
        if kept:
            out[holder] = sorted(kept)
    return out


def title_status_quo_retentions(world, nation_a: str, nation_b: str,
                                old_state: str, new_state: str,
                                reason: str) -> List[Dict[str, Any]]:
    """SR-1a — the retention pass at the ONE diplomatic-state setter, after
    the state write. Fires only when a pair leaves WAR or ARMISTICE for a
    state above ARMISTICE by a SIGNED road (`SIGNED_PEACE_REASONS`). Both
    directions: what A's bloc holds of B's is titled to its holders, and
    what B's bloc holds of A's likewise. Returns the entries written (one
    per direction that titled anything) and stashes them on the world for
    the ratifier that is speaking (`take_status_quo_titled`). Never raises
    (a title is display substrate)."""
    if old_state not in ("WAR", "ARMISTICE") or new_state in ("WAR", "ARMISTICE"):
        return []
    if str(reason or "") not in SIGNED_PEACE_REASONS:
        return []
    entries: List[Dict[str, Any]] = []
    try:
        turn = int(getattr(world, "current_turn", 0) or 0)
        for holder_leader, ceder in ((nation_a, nation_b), (nation_b, nation_a)):
            kept = status_quo_retentions(world, holder_leader, ceder)
            # PC-F75: an ally's homeland retaken from the ceder's ally goes
            # home too (it is not in `kept` — read beside it).
            ally_home = ally_homeland_returns(world, holder_leader, ceder)
            if not kept and not ally_home:
                continue
            # DDB-12: a co-belligerent's homeland retaken by an ally goes
            # home, titled back; the rest is retained as before.
            kept, returned = homeland_returns(world, holder_leader, ceder, kept)
            # T3-6 — occupation is not annexation: at a peace between AI
            # courts the ceder's homeland an AI holder occupies outside its
            # authored aims goes home (`aim_evacuations`).
            kept, evacuated = aim_evacuations(world, nation_a, nation_b,
                                              holder_leader, ceder, kept)
            if evacuated:
                gone = {r for regions in evacuated.values() for r in regions}
                returned[ceder] = sorted(set(returned.get(ceder) or []) | gone)
            for home, regions in ally_home.items():
                returned.setdefault(home, [])
                returned[home] = sorted(set(returned[home]) | set(regions))
            for home, regions in returned.items():
                for region_name in regions:
                    holder = str(getattr(world.regions.get(region_name), "controller", "") or "")
                    _return_home(world, region_name, home, holder)
            if not kept and not returned:
                continue
            # The HOUSE is the signatory's lord: a satellite signing its own
            # pair (SR-1b's cascade, or its own treaty) titles for its lord's
            # house, so one renewed war between the lords breaks it.
            house = str(world._top_overlord(holder_leader) or holder_leader)
            for holder, regions in kept.items():
                for region_name in regions:
                    record_province_title(world, region_name, TITLE_TREATY,
                                          ceder, holder, house=house,
                                          retained=True)
            entry = {
                "pair": world._make_diplo_key(nation_a, nation_b),
                "turn": turn,
                "house": house,
                "ceder": ceder,
                "reason": str(reason or ""),
                "titled": {h: list(r) for h, r in kept.items()},
                "returned": {h: list(r) for h, r in returned.items()},
            }
            if evacuated:
                entry["evacuated"] = {h: list(r) for h, r in evacuated.items()}
            entries.append(entry)
        if entries:
            stash = getattr(world, "_status_quo_titled", None)
            if not isinstance(stash, list):
                stash = []
            # Entries from an earlier turn nobody read (an AI-AI peace no
            # ratifier speaks for) are dropped here — the stash is a
            # same-turn hand-off, never a record (the record is the title).
            stash = [e for e in stash if int(e.get("turn", -1)) == turn]
            stash.extend(entries)
            world._status_quo_titled = stash
            _announce_status_quo(world, entries)
    except Exception as exc:
        report(exc, "game_end.title_status_quo_retentions: int / getattr")
        return entries
    return entries


def _announce_status_quo(world, entries: List[Dict[str, Any]]) -> None:
    """The player's own dispatch beat (the morning after, and the rail):
    only for a retention the player's bloc holds. Never for an AI-AI peace
    (not the Emperor's business; the fog filter would drop it anyway)."""
    player = str(getattr(world, "player_nation", "") or "")
    if not player:
        return
    try:
        from backend.game_logic.dispatch import queue_dispatch_event
        from backend.game_logic.formations import formed_display_name
        for entry in entries:
            if entry.get("house") != player:
                # SF7-X7: the other direction — the soil OUR bloc cedes by
                # the status quo, named the morning after (the proposal
                # already warned before it was signed).
                if (THE_PEACE_NAMES_WHAT_EACH_SIDE_KEEPS
                        and world._top_overlord(str(entry.get("ceder") or "")) == player):
                    lost = sorted(r for rs in (entry.get("titled") or {}).values()
                                  for r in rs)
                    if lost:
                        queue_dispatch_event(world, "status_quo_conceded", {
                            "provinces": _join_names(lost),
                            "holder": formed_display_name(
                                world, str(entry.get("house") or "")),
                            "count": len(lost),
                        }, "always")
                continue
            names = sorted(r for rs in (entry.get("titled") or {}).values() for r in rs)
            if not names:
                continue
            queue_dispatch_event(world, "status_quo_titled", {
                "provinces": _join_names(names),
                "ceder": formed_display_name(world, str(entry.get("ceder") or "")),
                "count": len(names),
            }, "always")
    except Exception as exc:
        report(exc, "game_end._announce_status_quo: import backend.game_logic.dispatch")
        return


def _join_names(names: List[str]) -> str:
    names = [str(n) for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def take_status_quo_titled(world, pairs: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    """Read the retention entries a ratifier's own pairs wrote, and CLEAR
    the stash (state clearing after reading). With `pairs` given, entries
    for other pairs — an AI-AI peace resolved earlier in the same phase —
    are dropped rather than handed to the wrong summary."""
    stash = getattr(world, "_status_quo_titled", None)
    world._status_quo_titled = []
    if not isinstance(stash, list):
        return []
    if pairs is None:
        return list(stash)
    wanted = set(str(p) for p in pairs)
    return [e for e in stash if str(e.get("pair") or "") in wanted]


def status_quo_summary_lines(world, entries: Iterable[Dict[str, Any]],
                             speaker: str) -> List[str]:
    """The ratification summary's sentence per direction, from `speaker`'s
    chair: 'Status quo: Vienna, Bohemia, Hungary and Moravia stay ours by
    the treaty — titled.' / 'Provence stays British by the treaty.'"""
    from backend.display_names import nation_adjective
    from backend.game_logic.formations import formed_display_name
    lines: List[str] = []
    for entry in entries or []:
        # Row PW: ground an independent ally only OCCUPIED (T3-6's evacuation)
        # is said as that — "Vienna and Moravia go back to Austria: Bavaria only
        # occupied them, and this treaty does not award them" — where it read
        # "return to Austria by the treaty — homeland retaken by an ally", the
        # sentence of another rule.
        evacuated = entry.get("evacuated") or {}
        handed = {r for rs in evacuated.values() for r in rs} \
            if the_forecast_reads_each_holders_own_peace() else set()
        # DDB-12: a homeland the status quo titles back to its court.
        for home, regions in sorted((entry.get("returned") or {}).items()):
            back = sorted(r for r in regions if r not in handed)
            gone = sorted(r for r in regions if r in handed)
            to = "us" if home == speaker else formed_display_name(world, home)
            if back:
                verb = "returns" if len(back) == 1 else "return"
                lines.append(f"Status quo: {_join_names(back)} {verb} to {to} "
                             f"by the treaty — homeland retaken by an ally.")
            if gone:
                holders = _join_names(sorted(
                    formed_display_name(world, h) for h, rs in evacuated.items()
                    if any(r in gone for r in rs)))
                one = len(gone) == 1
                lines.append(
                    f"{_join_names(gone)} {'goes' if one else 'go'} back to {to}: "
                    f"{holders} only occupied {'it' if one else 'them'}, and this treaty "
                    f"does not award {'it' if one else 'them'}.")
        # PC-X22 (S13e part 4): a province the same instrument then CEDED
        # (Tyrol to Bavaria — the status quo titles at the state write, the
        # cession moves it after) is no longer the holder's; the sentence
        # names only what each holder still holds, as the forecast does.
        names = sorted(r for holder, rs in (entry.get("titled") or {}).items() for r in rs
                       if str(getattr((getattr(world, "regions", {}) or {}).get(r), "controller", holder)
                              or holder) == str(holder))
        if not names:
            continue
        house = str(entry.get("house") or "")
        verb = "stays" if len(names) == 1 else "stay"
        if house == speaker:
            lines.append(f"Status quo: {_join_names(names)} {verb} ours by the treaty — titled.")
        else:
            adj = nation_adjective(house) if house else ""
            whose = adj if adj and adj != house else f"with {formed_display_name(world, house)}"
            lines.append(f"Status quo: {_join_names(names)} {verb} {whose} by the treaty.")
    return lines


def the_forecast_reads_each_holders_own_peace() -> bool:
    """Row PW seam (one line to reverse): `status_quo_forecast` reads T3-6's
    evacuation for every holder against its OWN pair with the ceder, as the
    retention pass applies it. Down (False): the forecast keeps every holding
    of the leader's bloc, as before (and an independent ally's occupation of
    the ceder's homeland is promised to it, then handed back)."""
    return True


def status_quo_forecast(world, nation_a: str, nation_b: str,
                        moved: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """SF7-X7: the retention entries a signed peace between the two leaders
    would write NOW, in the stash's own shape — the same
    `status_quo_retentions` rule the ratifier runs (shown == applied), with
    the provinces the package itself moves (`moved`: its cessions and
    carves) left out, as the incoming offer's letter leaves them out
    (SR-2d). Pure read; [] with either lever down."""
    if not (THE_PEACE_NAMES_WHAT_EACH_SIDE_KEEPS):
        return []
    if not nation_a or not nation_b or nation_a == nation_b:
        return []
    gone = set(str(r) for r in (moved or []))
    entries: List[Dict[str, Any]] = []
    try:
        for holder_leader, ceder in ((nation_a, nation_b), (nation_b, nation_a)):
            kept = status_quo_retentions(world, holder_leader, ceder, forecast=True)
            kept = {h: [r for r in rs if r not in gone] for h, rs in kept.items()}
            kept = {h: rs for h, rs in kept.items() if rs}
            # PC-F75: the forecast reads the ally-homeland rule the pass applies.
            ally_home = {h: [r for r in rs if r not in gone]
                         for h, rs in ally_homeland_returns(world, holder_leader, ceder).items()}
            ally_home = {h: rs for h, rs in ally_home.items() if rs}
            if not kept and not ally_home:
                continue
            kept, returned = homeland_returns(world, holder_leader, ceder, kept)
            # Row PW (November 18, 2026 — the first playtest: "i also got
            # austrias land then it went back to them aftr peace"). The pass
            # applies T3-6 PER SIGNING PAIR: an independent ally's own pair
            # with the ceder (Bavaria–Austria, closed by its lord's peace) is
            # a peace between AI courts, and `aim_evacuations` sends home what
            # that ally occupies outside its aims — while this forecast, read
            # for the leaders' pair alone, said the ally KEPT it ("Vienna and
            # Moravia stay Bavarian by the treaty"; the treaty then handed
            # them back). Each holder is now read against ITS OWN pair, as the
            # pass reads it: shown == applied.
            evacuated: Dict[str, List[str]] = {}
            if the_forecast_reads_each_holders_own_peace():
                still_kept: Dict[str, List[str]] = {}
                for holder, regions in kept.items():
                    theirs, sent_home = aim_evacuations(
                        world, holder, ceder, holder, ceder, {holder: list(regions)})
                    if theirs.get(holder):
                        still_kept[holder] = theirs[holder]
                    for _holder, _regions in sent_home.items():
                        if _regions:
                            evacuated[_holder] = sorted(_regions)
                kept = still_kept
                if evacuated:
                    _gone = {r for rs in evacuated.values() for r in rs}
                    returned[ceder] = sorted(set(returned.get(ceder) or []) | _gone)
            for home, regions in ally_home.items():
                returned[home] = sorted(set(returned.get(home, [])) | set(regions))
            entry = {
                "house": str(world._top_overlord(holder_leader) or holder_leader),
                "ceder": ceder,
                "titled": kept,
                "returned": returned,
            }
            if evacuated:
                entry["evacuated"] = evacuated
            entries.append(entry)
    except Exception as exc:
        report(exc, "game_end.status_quo_forecast: status_quo_retentions / kept.items")
        return []
    return entries


def status_quo_forecast_lines(world, nation_a: str, nation_b: str, speaker: str,
                             moved: Iterable[str] = ()) -> Dict[str, List[str]]:
    """SF7-X7: the proposal's forecast from `speaker`'s chair — the
    ratification summary's own sentences (`status_quo_summary_lines`), and
    a WARNING for every province of the speaker's HOMELAND the other side
    keeps: at peace it is a closed frontier, and nothing else on the
    proposal said so. `{"lines": [...], "warnings": [...]}` — a province
    is named once: in the warning when it is the speaker's homeland, else in
    the summary sentence."""
    entries = status_quo_forecast(world, nation_a, nation_b, moved)
    out: Dict[str, List[str]] = {"lines": [], "warnings": []}
    if not entries:
        return out
    from backend.display_names import nation_adjective
    from backend.game_logic.formations import formed_display_name
    home = set((getattr(world, "nation_starting_regions", {}) or {}).get(speaker, []) or [])
    plain: List[Dict[str, Any]] = []
    for entry in entries:
        house = str(entry.get("house") or "")
        titled = entry.get("titled") or {}
        if house == speaker:
            plain.append(entry)
            continue
        ours = sorted(r for rs in titled.values() for r in rs if r in home)
        rest = {h: [r for r in rs if r not in home] for h, rs in titled.items()}
        rest = {h: rs for h, rs in rest.items() if rs}
        # DDB-12: an entry whose homeland returns home is said too.
        if rest or entry.get("returned"):
            plain.append(dict(entry, titled=rest))
        if not ours:
            continue
        adj = nation_adjective(speaker) if speaker else ""
        soil = f"{adj} soil" if adj and adj != speaker else "our homeland"
        verb = "stays" if len(ours) == 1 else "stay"
        out["warnings"].append(
            f"{_join_names(ours)} {verb} with {formed_display_name(world, house)} "
            f"by this peace — {soil} behind a closed frontier once it is signed.")
    out["lines"] = status_quo_summary_lines(world, plain, speaker)
    return out


def record_carve_titles(world, provinces: Iterable[str], ceder: str,
                        client: str, carver: str) -> None:
    """A Tilsit carve is a cession (verification round): each carved province
    gets a TREATY record — from the ceder, held by the client, signed by the
    carver — so it reconciles, re-homes and breaks exactly like a province
    signed away by treaty, and outlives the client's release. Written
    directly: the client's homeland IS the carve (`create_client_nation`
    seeds its starting regions), so `record_province_title`'s homeland pop
    would erase the very record. Only the provinces carved — never whatever
    else the client later holds."""
    if not ceder or not client:
        return
    try:
        store = _title_store(world)
        turn = int(getattr(world, "current_turn", 0) or 0)
        for name in provinces or []:
            if not name:
                continue
            # FUN-2b: the carve is a cession — the one writer reads it too,
            # signed to the carver (its client may not be of the house yet).
            try:
                from backend.game_logic import fear as _fear
                _fear.treaty_moves_land(world, str(name), str(ceder), str(client),
                                        dict(store.get(str(name)) or {}),
                                        house=str(carver or ""))
            except Exception as exc:
                report(exc, "game_end.record_carve_titles: fear.treaty_moves_land")
            store[str(name)] = {
                "kind": TITLE_TREATY,
                "since": turn,
                "from": str(ceder),
                "holder": str(client),
                "house": str(carver or world._top_overlord(client) or client),
                "carve": True,
            }
            # T4-2b, the sibling writer: a carve that takes a court's seat.
            a_treaty_takes_a_seat(world, str(name), str(ceder), str(client))
    except Exception as exc:
        report(exc, "game_end.record_carve_titles: _title_store")
        return


def _house(world, rec: Dict[str, Any]) -> str:
    """The court a record's title belongs to (a record written before the
    key existed reads its holder's lord)."""
    house = str(rec.get("house") or "")
    if house:
        return house
    holder = str(rec.get("holder") or "")
    return str(world._top_overlord(holder) or holder) if holder else ""


def title_signed_cessions(world, terms: Iterable[Dict[str, Any]]) -> None:
    """A cession SIGNED for a province the receiver already occupies: the
    clause itself is skipped by the ratifiers (the ceder no longer holds it),
    but the loser has signed — title is immediate (§2.2 "ceded by treaty")."""
    try:
        from backend.game_logic.settlement_validation import _territory_term_regions
    except Exception as exc:
        report(exc, "game_end.title_signed_cessions: import backend.game_logic.settlement_validation")
        return
    for term in terms or []:
        if not isinstance(term, dict):
            continue
        if term.get("type") not in ("territory_cede", "territory"):
            continue
        if term.get("held_line"):
            # VP1-X2: a dictated peace's held line — the setter already titled
            # it as the status quo's retention (its `retained` mark kept).
            continue
        receiver = str(term.get("to") or "")
        ceder = str(term.get("from") or "")
        if not receiver or not ceder:
            continue
        for region_name in _territory_term_regions(term):
            region = getattr(world, "regions", {}).get(region_name)
            if region is None or not region.controller:
                continue
            # The receiver's own satellite occupying the signed province is
            # the receiver's bloc holding it (review round): titled, with
            # the record's holder the court that actually holds it.
            if (region.controller == receiver
                    or world._top_overlord(region.controller)
                    == world._top_overlord(receiver)):
                record_province_title(world, region_name, TITLE_TREATY,
                                      ceder, region.controller,
                                      house=world._top_overlord(receiver))


# RS-2 "The peace holds" (Score Finish Step 1, September 29, 2026): while
# the Congress of Paris sits, a war France NEITHER DECLARED NOR JOINED does
# not break the treaty titles the ceder gave the Emperor — it CONTESTS them.
# Measured on the September-28 retest's turn-24 save: the league the summons
# made possible marched Austria on day 3, Austria's war unsigned every
# province it had ceded (47 -> 41 of 45) and the Congress dissolved on the
# same end turn, at the moment Austria's own answer became "SUES — we hold
# Vienna" — a P1 the GE-3 review (#10/#19/#41) had fixed for recognizers only.
# A contested title stays a treaty title for the COUNT (the hold names the
# contest); the break applies when that war ends without a signature, or
# when the sitting ends with the war still on; a peace signed while the
# Congress sits re-signs them and latches the court's recognition; a
# province actually LOST still breaks the hold (`congress.note_capture`).
# The Emperor's own sword — a war he declared, or an ally's offensive war he
# joined — breaks the titles as before (the hold already dissolves on it).
# Player titles only: the Congress is France's. False = the pre-RS-2 break
# byte-for-byte.


def player_drew_the_sword(world, nation_a: str, nation_b: str, reason: str) -> bool:
    """Whether the WAR entry `(nation_a, nation_b, reason)` at the ONE
    diplomatic-state setter was the Emperor's own act — the setter's
    argument order is the seam's own: `declare_war` passes (aggressor,
    target); the offensive cascade (joiner, target); the defensive cascade
    (joiner, root aggressor). Any other road (a treaty repudiated, a cheat)
    is read as the Emperor's, so the shelter never widens by accident."""
    player = str(getattr(world, "player_nation", "") or "")
    if not player or player not in (nation_a, nation_b):
        return True
    if reason == "war_declaration":
        return nation_a == player
    if reason == "offensive_cascade":
        return nation_a == player
    # DDB-2: France answered an ally's call to arms with Join — she chose to
    # draw (the joiner, then the target, as the cascade passes them).
    if reason == "offensive_cascade_accepted":
        return nation_a == player
    if reason == "defensive_cascade":
        return nation_b == player
    return True


def congress_shelters_titles(world, nation_a: str, nation_b: str, reason: str) -> bool:
    """RS-2's shelter: the lever up, the Congress sitting, and a war the
    Emperor neither declared nor joined."""
    try:
        from backend.game_logic import congress as _congress
        if not _congress.sitting(world):
            return False
    except Exception as exc:
        report(exc, "game_end.congress_shelters_titles: import backend.game_logic")
        return False
    return not player_drew_the_sword(world, nation_a, nation_b, reason)


def _reopen_record(rec: Dict[str, Any], turn: int) -> None:
    """The break itself: a treaty record becomes a conquest record whose
    quiet clock starts now, naming the ceder whose war reopened it."""
    rec["kind"] = TITLE_CONQUEST
    rec["since"] = int(turn)
    # Display only (GE-3 review #12): which court's war reopened the
    # cession, so the Congress's hold can name it rather than read
    # "the titled provinces fell short" with no cause.
    rec["reopened_by"] = str(rec.get("from") or "")
    rec["reopened_turn"] = int(turn)
    rec.pop("contested", None)


def contested_titles(world, leader: Optional[str] = None) -> Dict[str, List[str]]:
    """{ceder: [regions]} — the treaty titles a sitting Congress shelters
    (RS-2), for the hold's text, the ledger and the dispatch. Pure read."""
    out: Dict[str, List[str]] = {}
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        return out
    leader = leader or str(getattr(world, "player_nation", "") or "")
    for region_name, rec in store.items():
        if not isinstance(rec, dict) or rec.get("kind") != TITLE_TREATY:
            continue
        contest = rec.get("contested")
        if not isinstance(contest, dict) or _house(world, rec) != leader:
            continue
        out.setdefault(str(contest.get("by") or rec.get("from") or ""), []).append(region_name)
    return {k: sorted(v) for k, v in out.items() if k}


def resolve_contested_titles(world, nation_a: str, nation_b: str,
                             signed: bool) -> List[str]:
    """The contest ends with the war (RS-2): a SIGNED peace keeps the titles
    (the record loses its contest mark — the retention pass re-signs them
    at the same setter, and `congress.note_ratification` latches the court);
    an unsigned end (a truce that ran out into peace, an elimination, a
    repudiation) applies the deferred break now. Called from the ONE
    diplomatic-state setter when a pair leaves WAR. Returns the regions
    reopened."""
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        return []
    turn = int(getattr(world, "current_turn", 0) or 0)
    pair = {str(nation_a or ""), str(nation_b or "")}
    reopened: List[str] = []
    for region_name, rec in store.items():
        if not isinstance(rec, dict) or rec.get("kind") != TITLE_TREATY:
            continue
        if not isinstance(rec.get("contested"), dict):
            continue
        if {str(rec.get("from") or ""), _house(world, rec)} != pair:
            continue
        if signed:
            rec.pop("contested", None)
        else:
            _reopen_record(rec, turn)
            reopened.append(region_name)
    return reopened


def lapse_contested_titles(world) -> List[str]:
    """The shelter lasts only while the Congress sits: once it has
    dissolved or concluded with a contested war still on, the break the
    contest deferred is applied (the per-turn pass calls this; a war that
    ended by any road the setter saw was resolved there). Returns the
    regions reopened."""
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        return []
    try:
        from backend.game_logic import congress as _congress
        sits = bool(_congress.sitting(world))
    except Exception as exc:
        report(exc, "game_end.lapse_contested_titles: import backend.game_logic")
        sits = False
    turn = int(getattr(world, "current_turn", 0) or 0)
    reopened: List[str] = []
    for region_name, rec in list(store.items()):
        if not isinstance(rec, dict) or rec.get("kind") != TITLE_TREATY:
            continue
        if not isinstance(rec.get("contested"), dict):
            continue
        former = str(rec.get("from") or "")
        house = _house(world, rec)
        # A truce is not the war's end: the contest stands through it.
        state = str(world.get_diplomatic_state(world._top_overlord(former),
                                               world._top_overlord(house)) or "") if former else ""
        at_war = state in ("WAR", "ARMISTICE")
        if not at_war:
            # The war ended by a road the setter did not carry to us
            # (a load, a fixture): the contest is over, the title stands.
            rec.pop("contested", None)
            continue
        if not sits:
            _reopen_record(rec, turn)
            reopened.append(region_name)
    return reopened


def _signed_between(world, rec: Any, pair: set) -> bool:
    """The break rule's own match: a TREATY record whose two signatories —
    the ceder (`from`) and the record's `house` — are exactly `pair`. ONE
    predicate for `break_signed_titles` and the league rows that quote
    what a war would reopen (`treaty_titles_between`)."""
    if not isinstance(rec, dict) or rec.get("kind") != TITLE_TREATY:
        return False
    return {str(rec.get("from") or ""), _house(world, rec)} == pair


def treaty_titles_between(world, nation_a: str, nation_b: str,
                          house: Optional[str] = None) -> List[str]:
    """SF-LB-3: the treaty titles a renewed war between the two courts
    would break (`break_signed_titles`' own predicate), sorted — only those
    belonging to `house` when it is given (the league rows ask for OUR
    titles a joiner's war would reopen). Pure read."""
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        return []
    pair = {str(nation_a or ""), str(nation_b or "")}
    return sorted(region for region, rec in store.items()
                  if _signed_between(world, rec, pair)
                  and (house is None or _house(world, rec) == house))


def break_signed_titles(world, nation_a: str, nation_b: str,
                        reason: str = "") -> None:
    """A renewed WAR between the two courts that SIGNED a cession breaks the
    signature (§2.2's renewed-war restart): the treaty record becomes a
    conquest record whose quiet clock starts now. A later treaty that
    re-signs the province re-titles it (`title_signed_cessions`); a truce or
    a white peace that does not, no longer reconciles it (review round: an
    armistice inside the very war that broke the cession had read as "the
    treaty stands" and silenced the Revanche again). A carve is a treaty
    record like any other (`record_carve_titles`), broken the same way.

    The signatories are the ceder (`from`) and the record's `house` —
    never the two courts' BLOCS (verification round: a French satellite's
    own war with Austria, France and Austria still allied, unsigned
    France's Tyrol; a satellite's war pauses the reconciliation through
    `reconciled_regions`' at-war read instead). Called from the ONE
    diplomatic-state setter on every entry into WAR (the settlement's
    vassalage bookkeeping hop excepted), and from the two roads that
    repudiate a treaty without war (`diplomacy.break_treaty`, the paradox
    choice).

    RS-2: while the Congress of Paris sits, a war the Emperor neither
    declared nor joined (`reason`, the setter's own) CONTESTS the player's
    treaty titles instead of breaking them — `congress_shelters_titles`."""
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict):
        return
    turn = int(getattr(world, "current_turn", 0) or 0)
    pair = {str(nation_a or ""), str(nation_b or "")}
    player = str(getattr(world, "player_nation", "") or "")
    shelter = congress_shelters_titles(world, nation_a, nation_b, reason)
    contested: Dict[str, List[str]] = {}
    for region_name, rec in store.items():
        if not _signed_between(world, rec, pair):
            continue
        if shelter and _house(world, rec) == player and rec.get("from") != player:
            # Counted while the Congress sits; the break waits on the war.
            ceder = str(rec.get("from") or "")
            rec["contested"] = {"by": ceder, "turn": turn}
            contested.setdefault(ceder, []).append(region_name)
            continue
        _reopen_record(rec, turn)
    for ceder, names in sorted(contested.items()):
        try:
            world.log_event({
                "type": "congress", "phase": "contested", "nation": player,
                "court": ceder, "regions": sorted(names), "turn": turn,
                "message": (f"{ceder}'s war contests what it ceded "
                            f"({', '.join(sorted(names))}) — counted while "
                            f"the Congress sits."),
            })
        except Exception as exc:
            report(exc, "game_end.break_signed_titles: world.log_event / sorted")


def reconcile_province_titles(world) -> None:
    """The per-turn pass (advance_turn's NA block): a conquest's quiet
    clock restarts when a hostile army stands on it or its former owner is
    at war with its holder. A record whose holder no longer holds the
    province is dropped (it changed hands by a road that writes no title).
    ONE marshal pass (`get_disrupted_regions`) + the records (GR8)."""
    store = getattr(world, "province_title", None)
    if not isinstance(store, dict) or not store:
        return
    turn = int(getattr(world, "current_turn", 0) or 0)
    # RS-2: a contest outlives its sitting by nothing — the deferred break
    # falls due here once the Congress has ended with the war still on.
    lapse_contested_titles(world)
    disrupted = None
    for region_name in list(store.keys()):
        rec = store.get(region_name)
        region = getattr(world, "regions", {}).get(region_name)
        if not isinstance(rec, dict) or region is None:
            store.pop(region_name, None)
            continue
        # The house is stamped while the holder's allegiance is still the
        # one that titled it (a record written before the key existed).
        if not rec.get("house"):
            rec["house"] = _house(world, rec)
        if region.controller != rec.get("holder"):
            # A hand-off to another holder of the same HOUSE — a VS-3 grant
            # to a satellite, the IQ-7 petition's province, and the lord's
            # reclaim of a grant from a rebel — carries the record (kind,
            # clock and ceder) to the new holder (review round: the grant
            # made a treaty province permanently "held"; verification round:
            # the reclaim ran after the rebel had left the bloc, so a bloc
            # test popped the record and the ceder's Revanche woke while the
            # treaty stood). A province returned to its new holder's own
            # homeland needs no record.
            new_holder = str(region.controller or "")
            new_top = world._top_overlord(new_holder) if new_holder else ""
            if (new_holder
                    and (new_top == rec.get("house")
                         or new_top == world._top_overlord(
                             str(rec.get("holder") or "")))
                    and not _is_homeland(world, region_name, new_holder)):
                rec["holder"] = new_holder
            else:
                store.pop(region_name, None)
                continue
        if rec.get("kind") == TITLE_TREATY:
            # The backup to the setter's `break_signed_titles`: the two
            # courts that signed (or their lords) at war breaks the
            # signature too. Never a satellite's own leftover sub-war, older
            # than the cession — that pauses the reconciliation
            # (`reconciled_regions` reads it) without unsigning the treaty.
            # RS-2: a title the sitting Congress shelters is left to its
            # contest (`lapse_contested_titles` applies the break when the
            # sitting ends with the war still on).
            if isinstance(rec.get("contested"), dict):
                continue
            former = str(rec.get("from") or "")
            if former and world.is_at_war(world._top_overlord(former),
                                          world._top_overlord(rec["house"])):
                rec["kind"] = TITLE_CONQUEST
                rec["since"] = turn
            continue
        if rec.get("kind") != TITLE_CONQUEST:
            continue
        if disrupted is None:
            disrupted = world.get_disrupted_regions()
        former = str(rec.get("from") or "")
        contested = region_name in disrupted
        if not contested and former:
            holder_top = world._top_overlord(region.controller)
            former_top = world._top_overlord(former)
            contested = (world.is_at_war(former, region.controller)
                         or world.is_at_war(former_top, holder_top))
        if contested:
            rec["since"] = turn


def province_title_kind(world, region_name: str, leader: str) -> str:
    """`homeland` / `treaty` / `conquest` (quiet ≥ title_turns) / `held`
    (in the bloc, unsettled) / `` (not the bloc's).

    The bloc is the leader plus its vassal chain — never its allies
    (`get_bloc_members` includes ALLIANCE partners; the title rule is France
    plus her satellites)."""
    region = getattr(world, "regions", {}).get(region_name)
    if region is None or not region.controller:
        return ""
    holder = region.controller
    if world._top_overlord(holder) != leader:
        return ""
    if _is_homeland(world, region_name, holder):
        if holder == leader:
            return "homeland"
        row = (getattr(world, "vassals", {}) or {}).get(holder) or {}
        return "homeland" if int(row.get("loyalty", 0) or 0) >= 40 else "held"
    rec = (getattr(world, "province_title", {}) or {}).get(region_name) or {}
    if not rec or (world._top_overlord(str(rec.get("holder") or "")) != leader
                   and _house(world, rec) != leader):
        # (A hand-off inside the bloc — or back to the house that titled it,
        # a reclaim — keeps its record even before the per-turn pass
        # re-homes it.)
        return "held"
    if rec.get("kind") == TITLE_TREATY:
        return "treaty"
    title_turns = int(cfg(world, "title_turns", TITLE_TURNS_DEFAULT))
    if int(getattr(world, "current_turn", 0) or 0) - int(rec.get("since", 0)) >= title_turns:
        return "conquest"
    return "held"


def holds_by_title(world, region_name: str, nation: str) -> bool:
    """DDB-21 (Pre-Deploy S13b part 4): does `nation` hold this province by
    right — its own homeland, a signature (a treaty's cession or the status
    quo's retention, SR-1a), or a conquest past its quiet clock?

    The Road Home's "is he home" (`withdrawal.title_is_home`): a corps on
    soil its own court holds by title is home wherever the frontier runs —
    the sea #21 player's Oudinot stood on Munster, titled to France by the
    peace with Britain, and was told to walk home through Britain or be
    interned. The court's OWN record, not the bloc's count:
    `province_title_kind` reads the leader's house and a satellite's loyalty
    for the Congress; a court's corps on its own titled soil is home
    whoever its lord is. GR5: every court alike. Pure read."""
    region = getattr(world, "regions", {}).get(region_name)
    if region is None or not nation or region.controller != nation:
        return False
    if _is_homeland(world, region_name, nation):
        return True
    rec = (getattr(world, "province_title", {}) or {}).get(region_name) or {}
    if str(rec.get("holder") or "") != nation:
        return False
    if rec.get("kind") == TITLE_TREATY:
        return True
    if rec.get("kind") != TITLE_CONQUEST:
        return False
    title_turns = int(cfg(world, "title_turns", TITLE_TURNS_DEFAULT))
    return (int(getattr(world, "current_turn", 0) or 0)
            - int(rec.get("since", 0) or 0)) >= title_turns


def titled_provinces(world, leader: str) -> Dict[str, List[str]]:
    """The bloc's provinces split titled / held-unsettled — the count GE-3's
    Congress summons on. Reads the per-turn cached region index per bloc
    member (GR8)."""
    members = [leader] + sorted(v for v in (getattr(world, "vassals", {}) or {})
                                if world._top_overlord(v) == leader and v != leader)
    titled: List[str] = []
    held: List[str] = []
    for member in members:
        for region_name in world.get_nation_regions(member) or []:
            kind = province_title_kind(world, region_name, leader)
            if kind in ("homeland", "treaty", "conquest"):
                titled.append(region_name)
            elif kind == "held":
                held.append(region_name)
    return {"titled": sorted(titled), "held": sorted(held)}


ROAD_QUIET = "quiet"          # a conquest on its clock, at peace with the ceder
ROAD_PEACE = "peace"          # a conquest whose ceder is still at war with us
ROAD_LOYALTY = "loyalty"      # a satellite's own homeland, its loyalty under 40
ROAD_SIGNATURE = "signature"  # no clock at all — only a treaty titles it


def title_roads(world, leader: str) -> List[Dict[str, Any]]:
    """SR-1c "The gate line teaches the road" (Score Mandate Chunk 1): for
    every HELD, unsettled province of the bloc, its shortest road to title —
    derived from the same record `province_title_kind` reads, so the road
    and the count can never disagree. Four kinds:

    * `quiet` — a conquest on its quiet clock at peace with the ceder: the
      turns left and the turn it titles on (a hostile army restarts it);
    * `peace` — a conquest whose ceder is still at WAR with us: a peace that
      leaves it ours titles it at the signature (SR-1a), else the clock
      runs from the peace (`reconcile_province_titles` restarts it every
      turn of the war — "12 quiet turns" is only true at peace);
    * `loyalty` — a satellite's own homeland while its loyalty is under 40;
    * `signature` — no record (or another house's): no clock runs at all.

    `short` is the Moniteur's and the desk's clause; `text` the ledger's
    sentence. Pure read; ints only (GR2).

    S14E-X119: a held province that lies on a begun carve (Free Ireland: Munster
    held, Ulster to take) ends with the SAME clause the Congress clock gives it
    — "— on the road to Ireland" (`formations.road_clause_for`), in `text` and
    `short` alike, so the Territories tab, the Moniteur and the desk no longer
    name Munster without the carve that settles it. The clause is the PLAYER's
    (the road notes read his bloc); nothing is added where no road is begun, so
    every other board's roads are byte-identical."""
    from backend.game_logic.formations import (
        formed_display_name, road_clause_for, road_notes)
    view = titled_provinces(world, leader)
    road_ctx = (road_notes(world)
                if view.get("held") and leader == getattr(world, "player_nation", None)
                else None)
    title_turns = int(cfg(world, "title_turns", TITLE_TURNS_DEFAULT))
    turn = int(getattr(world, "current_turn", 0) or 0)
    store = getattr(world, "province_title", None)
    store = store if isinstance(store, dict) else {}
    vassals = getattr(world, "vassals", {}) or {}
    roads: List[Dict[str, Any]] = []
    for region_name in view.get("held") or []:
        region = getattr(world, "regions", {}).get(region_name)
        holder = str(getattr(region, "controller", "") or "") if region is not None else ""
        rec = store.get(region_name)
        rec = rec if isinstance(rec, dict) else {}
        road: Dict[str, Any] = {
            "region": region_name, "holder": holder, "kind": "", "ceder": "",
            "turns_left": 0, "titles_on_turn": 0, "at_war": False,
            "text": "", "short": "",
        }
        if holder and holder != leader and _is_homeland(world, region_name, holder):
            row = vassals.get(holder) if isinstance(vassals.get(holder), dict) else {}
            loyalty = int(row.get("loyalty", 0) or 0)
            from backend.display_names import with_definite_article
            who = with_definite_article(formed_display_name(world, holder))
            road.update(
                kind=ROAD_LOYALTY,
                text=(f"{region_name} — {who}'s own soil; it counts once its "
                      f"loyalty reaches 40 (now {loyalty}): invest in it, or "
                      f"grant its petition"),
                short=f"{region_name} waits on {who}'s loyalty ({loyalty} of 40)",
            )
        elif rec.get("kind") not in (TITLE_CONQUEST, TITLE_TREATY):
            road.update(
                kind=ROAD_SIGNATURE,
                text=(f"{region_name} — no clock runs on it; only a treaty "
                      f"that cedes it titles it"),
                short=f"{region_name} waits on a treaty",
            )
        else:
            ceder = str(rec.get("from") or "")
            ceder_top = world._top_overlord(ceder) if ceder else ""
            at_war = bool(ceder) and (world.is_at_war(ceder, holder)
                                      or world.is_at_war(ceder_top, leader))
            since = int(rec.get("since", turn) or 0)
            left = max(0, title_turns - (turn - since))
            on = since + title_turns
            cname = formed_display_name(world, ceder) if ceder else "its former owner"
            road.update(ceder=ceder, at_war=bool(at_war), turns_left=int(left),
                        titles_on_turn=int(on))
            if at_war:
                road.update(
                    kind=ROAD_PEACE,
                    text=(f"{region_name} — a peace with {cname} that leaves it "
                          f"ours titles it at the signature; otherwise "
                          f"{title_turns} quiet turns from the peace"),
                    short=f"{region_name} needs a peace with {cname}",
                )
            else:
                tail = ""
                if rec.get("reopened_by"):
                    tail = (f" — the cession {cname} signed was reopened by war on "
                            f"turn {int(rec.get('reopened_turn') or since)}; a new "
                            f"peace re-titles it")
                road.update(
                    kind=ROAD_QUIET,
                    text=(f"{region_name} — {left} more quiet "
                          f"{'turn' if left == 1 else 'turns'} (titled on turn "
                          f"{on}); a hostile army standing on it restarts the "
                          f"clock{tail}"),
                    short=f"{region_name} titles on turn {on}",
                )
        if road_ctx is not None:
            clause = road_clause_for(world, region_name, road_ctx)
            if clause:
                road["text"] += f" — {clause}"
                road["short"] += f" — {clause}"
        roads.append(road)
    return roads


def reconciled_regions(world, nation: str) -> set:
    """§2.2 rider: the provinces `nation` has SIGNED away while the treaty
    still holds — its Revanche reads them 0. Zero new world fields: the
    TREATY title record names the ceder, and "the treaty stands" is the
    record staying `treaty` — broken into a conquest by a renewed war
    between the signatories, or by a treaty repudiated without war
    (`break_signed_titles`); the `active_treaties` row is NOT read (review
    round: the armistice's own row had counted as "the treaty stands"). A
    Tilsit carve is a treaty record too (`record_carve_titles` —
    verification round: read off the client's vassal row, it reconciled the
    client's whole live territory, and lapsed when the client was released
    in peace). A war between the ceder and the province's holder, or the
    holder's lord, or the house that signed, PAUSES the reconciliation."""
    out = set()
    store = getattr(world, "province_title", None)
    if isinstance(store, dict):
        for region_name, rec in store.items():
            if not isinstance(rec, dict) or rec.get("kind") != TITLE_TREATY:
                continue
            if rec.get("from") != nation:
                continue
            # SR-1a: a status-quo retention is a title for the COUNT, not a
            # cession the ceder signed — its designs still covet the ground.
            if rec.get("retained"):
                continue
            holder = str(rec.get("holder") or "")
            if not holder:
                continue
            holder_top = world._top_overlord(holder)
            house = _house(world, rec)
            if (world.is_at_war(nation, holder)
                    or world.is_at_war(nation, holder_top)
                    or (house and world.is_at_war(nation, house))):
                continue
            out.add(region_name)
    return out


# ════════════════════════════════════════════════════════════════════════
# The ratification seams — title, totals, and the Humbled Peace.
# ════════════════════════════════════════════════════════════════════════

def released_prisoner_lines(world, pairs: Iterable[str], speaker: str) -> List[str]:
    """DDB-50 (Pre-Deploy S13b part 4): the marshals this peace sent home,
    from `speaker`'s chair — this turn's `marshal_released` (the setter's
    `release_mutual_prisoners`, reason `peace_treaty`) for the ratifier's own
    pairs. The peace with Austria released Mack and no surface said so
    (diplomacy-first #33): the event carried Austria's nation and the
    dispatch drops foreign rows. Pure read of the event log."""
    from backend.display_names import humanize_entity_name, nation_adjective
    wanted = {str(p) for p in (pairs or []) if p}
    turn = int(getattr(world, "current_turn", 0) or 0)
    lines: List[str] = []
    for event in reversed(list(getattr(world, "event_log", None) or [])):
        if int(event.get("turn", -1) or -1) != turn:
            break
        if event.get("type") != "marshal_released" or event.get("reason") != "peace_treaty":
            continue
        nation, captor = str(event.get("nation") or ""), str(event.get("captor") or "")
        if wanted and world._make_diplo_key(nation, captor) not in wanted:
            continue
        if speaker not in (nation, captor):
            continue
        name = humanize_entity_name(str(event.get("marshal") or ""))
        marshal = (getattr(world, "marshals", None) or {}).get(str(event.get("marshal") or ""))
        home = str(getattr(marshal, "location", "") or "")
        if captor == speaker:
            adj = nation_adjective(nation) or nation
            article = "an" if adj[:1].lower() in "aeiou" else "a"
            lines.append(f"Prisoners: {name}, our captive, goes home to {home} under "
                         f"this peace — {article} {adj} commander back in the field.")
        else:
            lines.append(f"Prisoners: {name} comes home to {home} under this peace.")
    lines.reverse()
    return lines


def take_recognition_lines(world) -> List[str]:
    """RS-D1: the recognition lines the last ratification wrote, read once
    by the ratifier that is speaking (the settlement's summary, the bilateral
    treaty's terms list) and cleared."""
    lines = getattr(world, "_recognition_lines", None)
    world._recognition_lines = []
    return [str(x) for x in (lines or []) if x]


def receiver_in_bloc(world, receiver: str, player: str) -> bool:
    """VP1-X3 / X11 (Pre-Deploy S14b part 1, `docs/VP1_DESIGNS_SPEC.md` §10):
    a cession's receiver is the Emperor's when it is France or a court of her
    vassal chain — the rule `_ours`, the giver line, `capital_kept` and
    `congress._beaten_recently` already read. The beaten latch and the gained
    counter read the literal `to == player`, so Austria ceding Carniola to the
    Kingdom of Italy (Pressburg's Venetia) latched nothing. A seam (the series
    arms hold it down to the literal)."""
    receiver = str(receiver or "")
    if not receiver or not player:
        return False
    return receiver == player or str(world._top_overlord(receiver) or receiver) == player


def note_armistice_exit(world, nation_a: str, nation_b: str, *,
                        clauses: Iterable[Dict[str, Any]], source: str,
                        was_vassal: bool) -> None:
    """VP1-X2 (Pre-Deploy S14b part 1): an armistice that ripens into a
    signed peace (the dictated exit on the held line, or the courted exit —
    PC-R2: the peace is SIGNED) is a ratification the Emperor signs, and runs
    `note_ratification` like every ratifier: the treaties row, the Congress's
    treaty latch, the Humbled-Peace check, the designs' terms. It counted the
    peace alone (`count_peace`), so a dictated peace that left Vienna titled
    to France read REFUSES at the Congress where the bilateral peace on the
    same board read RECOGNIZES. An AI–AI pair keeps `count_peace` exactly (a
    no-op). A seam (the series arms hold it down to `count_peace`)."""
    player = _player(world)
    if not player or player not in (nation_a, nation_b):
        count_peace(world, nation_a, nation_b)
        return
    counterparts = [n for n in (nation_a, nation_b) if n != player]
    note_ratification(world, signed_terms=list(clauses or []), applied_clauses=[],
                      was_vassal=bool(was_vassal), counterparts=counterparts,
                      war_ending=True, source=str(source))


def count_peace(world, nation_a: str, nation_b: str) -> None:
    """A peace that no ratifier signs — an armistice that runs out into
    PEACE (`diplomacy._process_armistice_expiration`). The truce itself was
    never counted (a truce is not a peace), so the war it ends is counted
    here, once."""
    player = _player(world)
    if player and player in (nation_a, nation_b):
        totals(world)["peaces_signed"] += 1


def note_ratification(world, *, signed_terms: Iterable[Dict[str, Any]],
                      applied_clauses: Iterable[Dict[str, Any]],
                      was_vassal: bool, counterparts: Iterable[str],
                      war_ending: bool, source: str) -> Optional[Dict[str, Any]]:
    """Called once per ratification by the two top-level ratifiers
    (`WorldState._ratify_treaty` and `settlement_ratify.ratify_settlement_confirm`)
    — never inside `_apply_settlement_terms` or `apply_create_client_clause`,
    which run on headless paths and would stamp twice (the carve's applied
    clause is in both callers' lists, so the plan's third seam is covered).

    Titles every SIGNED cession (occupied provinces included), counts the
    player's peaces and cessions, and stamps the Humbled Peace when France
    signed away Paris, at least half its homeland, or its crown. Returns the
    Humbled-Peace record when one was stamped."""
    signed = [dict(t) for t in (signed_terms or []) if isinstance(t, dict)]
    applied = [dict(c) for c in (applied_clauses or []) if isinstance(c, dict)]
    title_signed_cessions(world, signed)
    player = _player(world)
    parties = [str(c) for c in (counterparts or []) if c]
    if not player or not parties:
        return None
    try:
        from backend.game_logic.settlement_validation import _territory_term_regions
    except Exception as exc:
        report(exc, "game_end.note_ratification: import backend.game_logic.settlement_validation")
        return None
    ceded = set()
    gained = set()
    regions = getattr(world, "regions", {}) or {}

    def _ours(region_name: str) -> bool:
        # France or a satellite of France — never France's new LORD's bloc
        # (a treaty that makes France a vassal must not read every province
        # it ceded to that lord as still "ours").
        region = regions.get(region_name)
        if region is None or not region.controller:
            return False
        return (region.controller == player
                or world._top_overlord(region.controller) == player)

    # What actually changed hands (review round): a clause the ratifier
    # SKIPPED (PL-20's elimination guard, a carve that failed its
    # re-verification) left the province French, and was counted — "gave
    # away Paris itself" stamped while France still held Paris. A signed
    # territory term counts when the province is no longer ours (occupied
    # provinces signed away included — that is the point of the signature);
    # a carve counts only from the APPLIED list.
    for term in signed + applied:
        ttype = term.get("type")
        # PC-R7 (ii): a province PAID as compensation is ceded / gained like
        # a cession (the pointed form moves no soil).
        if ttype in ("territory_cede", "territory") or (
                ttype == "territory_compensate" and not term.get("design")):
            names = _territory_term_regions(term)
            if term.get("from") == player:
                ceded.update(r for r in names if not _ours(r))
            elif receiver_in_bloc(world, str(term.get("to") or ""), player):
                # VP1-X11 (X3's twin): gained by the Emperor's bloc.
                gained.update(r for r in names if _ours(r))
    for term in applied:
        if term.get("type") == "create_client" and term.get("from") == player:
            ceded.update(str(p) for p in (term.get("provinces") or [])
                         if p and not _ours(str(p)))
    data = totals(world)
    if war_ending:
        data["peaces_signed"] += 1
    data["provinces_ceded"] += len(ceded)
    data["provinces_gained_by_treaty"] += len(gained)
    lord = str(((getattr(world, "vassals", {}) or {}).get(player) or {}).get("lord") or "")
    made_vassal = bool(lord) and not was_vassal
    row = {
        "turn": int(getattr(world, "current_turn", 0) or 0),
        "with": sorted(set(parties)),
        "source": str(source),
        "war_ending": bool(war_ending),
        "ceded": sorted(ceded),
        "gained": sorted(gained),
        "vassal_of": lord if made_vassal else "",
    }
    data["treaties"].append(row)
    del data["treaties"][:-TREATY_MEMORY]
    # GE-3 §2.4: a great power that signs a war-ending treaty with the
    # Emperor recognizes the order it signed (the Congress's treaty latch).
    # Only a SITTING Congress's peace, or the peace of a court that ceded
    # to the Emperor's bloc in this treaty, latches (review round #0).
    beaten = set()
    for term in signed + applied:
        if term.get("type") not in ("territory_cede", "territory"):
            continue
        if not term.get("from") or not receiver_in_bloc(world, str(term.get("to") or ""), player):
            continue
        if any(_ours(r) for r in _territory_term_regions(term)):
            giver = str(term.get("from"))
            beaten.add(giver)
            beaten.add(str(world._top_overlord(giver) or giver))
    from backend.game_logic import congress as _congress
    # RS-D1: the great powers whose capital this signed peace leaves in the
    # Emperor's bloc (read off the map AFTER the clauses applied — a clause
    # handing the capital back has already run).
    capital_kept = set()
    for court in set(parties):
        if court not in set(_congress.great_powers(world)):
            continue
        # T5-SEAT: the capital whose LOSS is the court's grievance — the
        # authored one; the seat may already have removed under this very
        # treaty's cession.
        capital = str(historic_capital(world, court) or "")
        region = regions.get(capital) if capital else None
        holder = getattr(region, "controller", None) if region is not None else None
        if holder and world._top_overlord(holder) == player:
            capital_kept.add(court)
    latched = _congress.note_ratification(world, parties, bool(war_ending),
                                          beaten=beaten, capital_kept=capital_kept)
    # The wording rides the ratifier's own summary (`take_recognition_lines`
    # — a same-turn hand-off, like the status-quo stash).
    world._recognition_lines = _congress.recognition_lines(world, latched or {})
    # VP-1 (S14b, docs/VP1_DESIGNS_SPEC.md §3): the Emperor's terms with each
    # court — a fact recorded at every treaty he signs (the seals read it).
    from backend.game_logic import imperial_designs as _designs
    _designs.note_ratification(world, terms=signed + applied,
                               counterparts=parties, war_ending=bool(war_ending))
    homeland = list((getattr(world, "nation_starting_regions", {}) or {}).get(player, []) or [])
    capital = world.get_nation_capital(player) or ""
    ceded_home = ceded & set(homeland)
    capital_ceded = bool(capital) and capital in ceded
    half = bool(homeland) and len(ceded_home) * 2 >= len(homeland)
    if not (made_vassal or capital_ceded or half):
        return None
    return record_ending(world, "defeat", CAUSE_HUMBLED, detail={
        "with": row["with"],
        "ceded": sorted(ceded),
        "homeland_ceded": sorted(ceded_home),
        "homeland_total": len(homeland),
        "capital": capital,
        "capital_ceded": capital_ceded,
        "vassal_of": lord if made_vassal else "",
        "source": str(source),
    })


# ════════════════════════════════════════════════════════════════════════
# The Verdict of History (R2).
# ════════════════════════════════════════════════════════════════════════

# The tiers, best first: (id, minimum score, title, its three lines). The
# thresholds are in-band tunable; the SHAPE — four tiers, a status-quo reign
# reading "contested", a Humbled Peace forcing the eclipse — is the ruling.
VERDICT_TIERS = (
    ("triumph", 5, "A REIGN OF TRIUMPH", (
        "Europe has been remade, and it knows it.",
        "The great powers that stood against him in 1805 no longer stand as they did.",
        "History will call it the zenith — and ask only how long it could last.",
    )),
    ("ascendant", 2, "THE ASCENDANT EMPIRE", (
        "The Empire stands larger and surer than it began.",
        "Its enemies are fewer, or poorer, or both.",
        "History will call it a rising star — not yet fixed in the heavens.",
    )),
    ("contested", -1, "AN EMPIRE CONTESTED", (
        "The Empire holds what it held, and Europe has not accepted it.",
        "The coalition is beaten in the field and unbeaten at the table.",
        "History will call it unfinished — the question of 1805, still open.",
    )),
    ("eclipse", None, "THE ECLIPSE", (
        "The Empire is smaller, poorer and more alone than it began.",
        "Its enemies have learned that it can be beaten.",
        "History will call it the beginning of the end.",
    )),
)
# GE-3 (D7): the Imperial Peace floors the Verdict at "ascendant" (the
# ascendant tier's minimum score) — a Humbled Peace or a Fall still forces
# the eclipse, whenever it came.
IMPERIAL_PEACE_TIER_FLOOR = 2
# VP-1 (A2, docs/VP1_DESIGNS_SPEC.md §4): THE DECISIVE PEACE adds to the score
# (a waypoint toward the Congress), it floors nothing — the Imperial Peace
# keeps its exclusive floor.
DECISIVE_PEACE_VERDICT_TERM = 2

TIER_LINE_CLOSINGS = {
    "triumph": "The Verdict of History: a reign of triumph.",
    "ascendant": "The Verdict of History: an empire ascendant.",
    "contested": "The Verdict of History: an empire contested, the question of 1805 still open.",
    "eclipse": "The Verdict of History: the eclipse.",
}


def great_powers(world) -> List[str]:
    """The other majors on the ROSTER (never `get_active_nations()`, which
    drops the dead): authored tier "major", else the canonical five."""
    player = _player(world)
    roster = [player] + list(getattr(world, "enemy_nations", []) or [])
    majors = []
    for nation in roster:
        if nation == player or nation in majors:
            continue
        try:
            tier = world.get_power_tier(nation)
        except Exception as exc:
            report(exc, "game_end.great_powers: world.get_power_tier")
            tier = None
        if tier == "major":
            majors.append(nation)
    if not majors:
        from backend.game_logic.coalition import _CANONICAL_MAJORS
        majors = [n for n in _CANONICAL_MAJORS if n != player]
    return majors


def _eliminated(world, nation: str) -> bool:
    try:
        return not world.get_nation_regions(nation)
    except Exception as exc:
        report(exc, "game_end._eliminated: world.get_nation_regions")
        return False


def verdict_inputs(world) -> Dict[str, Any]:
    """Derived at the moment (R2) — never stored beyond the stamped result."""
    from backend.game_logic import fall
    from backend.game_logic.diplomacy import get_war_score_for
    player = _player(world)
    data = totals(world)
    opening = data.get("opening") or {}
    opening_provinces = int(opening.get("provinces") or len(
        (getattr(world, "nation_starting_regions", {}) or {}).get(player, []) or []))
    held = len(world.get_nation_regions(player) or [])
    capital = world.get_nation_capital(player) or ""
    capital_region = getattr(world, "regions", {}).get(capital) if capital else None
    capital_held = bool(capital_region is not None and capital_region.controller == player)
    sov = fall.sovereign_of(world, player)
    fallen_sov = any(isinstance(t, dict) and t.get("sovereign") and t.get("nation") == player
                     for t in (getattr(world, "fallen_marshals", {}) or {}).values())
    at_war = set(world.get_nations_at_war_with(player) or [])
    majors = great_powers(world)
    knocked_out = []
    at_war_rows = []
    vassals = getattr(world, "vassals", {}) or {}
    for nation in majors:
        row = vassals.get(nation) or {}
        if row.get("lord") == player or (_eliminated(world, nation) and nation not in vassals):
            knocked_out.append(nation)
            continue
        if nation in at_war:
            at_war_rows.append({"nation": nation,
                                "war_score": int(get_war_score_for(world, player, nation))})
    opening_sats = list(opening.get("satellites") or [])
    kept = [s for s in opening_sats if (vassals.get(s) or {}).get("lord") == player]
    return {
        "opening_provinces": opening_provinces,
        "provinces_held": int(held),
        "capital": capital,
        "capital_held": capital_held,
        "emperor": ("dead" if fallen_sov else
                    ("captive" if sov is not None and getattr(sov, "captured_by", "")
                     else ("free" if sov is not None else "absent"))),
        "great_powers": majors,
        "great_powers_knocked_out": knocked_out,
        "great_powers_at_war": at_war_rows,
        "satellites_opening": opening_sats,
        "satellites_kept": kept,
        "treasury": int(getattr(world, "gold", 0) or 0),
        "humbled": has_ending(world, CAUSE_HUMBLED),
        # A Fall forces the eclipse, as a Humbled Peace does (verification
        # round: a reign that had doubled its provinces and knocked out two
        # great powers closed the Emperor's funeral with "an empire
        # ascendant … a rising star", a paragraph after the Senate declared
        # the Empire at an end).
        "fallen": terminal_ending(world) is not None,
        # GE-3 (D7): the Verdict still grades after the Imperial Peace —
        # and a reign Europe signed for is never read "contested" ("Europe
        # has not accepted it"): the tier floors at ascendant.
        "imperial_peace": has_ending(world, CAUSE_IMPERIAL_PEACE),
        # GE-3 review #46: HOW it was won — "congress" (the powers signed at
        # Paris) or "universal_monarchy" (none was left to sign).
        "imperial_peace_route": next(
            (str((r.get("detail") or {}).get("route") or "congress")
             for r in endings(world) if r.get("cause") == CAUSE_IMPERIAL_PEACE), ""),
        # VP-1 (A2): the decisive peace is a SCORE term (+2), not a floor —
        # and the treaty that sealed it, for the tier lines.
        "decisive_peace": has_ending(world, CAUSE_DECISIVE_PEACE),
        "decisive_treaty": next(
            (str((r.get("detail") or {}).get("treaty") or "")
             for r in endings(world) if r.get("cause") == CAUSE_DECISIVE_PEACE), ""),
    }


# The land term's steps (held ÷ held at the start → points), best first —
# `score_parts`' first term, and the desk's "the next point at N provinces".
LAND_STEPS = ((1.75, 3), (1.4, 2), (1.15, 1), (0.9, 0), (0.6, -1), (0.3, -2))
LAND_FLOOR_POINTS = -3
WAR_SCORE_STEP = 25            # a great power at war: +1 at 25 or more, -1 at -25 or less
KNOCKED_OUT_POINTS = 2         # each great power knocked out ...
KNOCKED_OUT_CAP = 4            # ... at most this many points in all


def land_points(held: int, opening: int) -> int:
    """The land term: `held` provinces against the `opening` count."""
    ratio = int(held) / float(max(1, int(opening)))
    for floor, points in LAND_STEPS:
        if ratio >= floor:
            return points
    return LAND_FLOOR_POINTS


def score_parts(inputs: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Row FUN, Session FUN-3: the Verdict's score as its named parts — the
    ONE arithmetic `verdict_tier` sums and the desk's turn-44 board shows
    ("how am I doing", every turn). Each part: {key, points, …what it read}.
    Pure, ints only."""
    parts: List[Dict[str, Any]] = []
    opening = max(1, int(inputs["opening_provinces"]))
    held = int(inputs["provinces_held"])
    parts.append({"key": "land", "points": land_points(held, opening),
                  "held": held, "opening": opening})
    parts.append({"key": "capital", "points": 0 if inputs["capital_held"] else -2,
                  "capital": str(inputs.get("capital") or ""), "held": bool(inputs["capital_held"])})
    emperor = str(inputs["emperor"])
    parts.append({"key": "emperor", "emperor": emperor,
                  "points": -3 if emperor == "captive" else (-5 if emperor == "dead" else 0)})
    knocked = list(inputs["great_powers_knocked_out"])
    parts.append({"key": "knocked_out", "courts": knocked,
                  "points": min(KNOCKED_OUT_CAP, KNOCKED_OUT_POINTS * len(knocked))})
    for row in inputs["great_powers_at_war"]:
        score = int(row["war_score"])
        points = 1 if score >= WAR_SCORE_STEP else (-1 if score <= -WAR_SCORE_STEP else 0)
        parts.append({"key": "war", "court": str(row["nation"]), "war_score": score, "points": points})
    opening_sats = list(inputs["satellites_opening"])
    kept = list(inputs["satellites_kept"])
    parts.append({"key": "satellites", "opening": len(opening_sats), "kept": len(kept),
                  "points": -1 if opening_sats and len(kept) * 2 < len(opening_sats) else 0})
    treasury = int(inputs["treasury"])
    parts.append({"key": "treasury", "treasury": treasury, "points": -1 if treasury < 0 else 0})
    if inputs.get("decisive_peace"):
        parts.append({"key": "decisive_peace", "points": int(DECISIVE_PEACE_VERDICT_TERM),
                      "treaty": str(inputs.get("decisive_treaty") or "")})
    return parts


def verdict_tier(world, inputs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The Verdict — a score over the inputs (the sum of `score_parts`), read
    as one of four tiers."""
    inputs = inputs or verdict_inputs(world)
    score = sum(int(part["points"]) for part in score_parts(inputs))
    tier_id, title, lines = VERDICT_TIERS[-1][0], VERDICT_TIERS[-1][2], VERDICT_TIERS[-1][3]
    if not inputs["humbled"] and not inputs.get("fallen"):
        # The floor holds a SETTLED peace (review #17): never a reign whose
        # Emperor sits in a cell or whose capital another court holds.
        if (inputs.get("imperial_peace") and inputs.get("capital_held", True)
                and inputs.get("emperor") not in ("captive", "dead")):
            score = max(score, IMPERIAL_PEACE_TIER_FLOOR)
        for tid, floor, ttitle, tlines in VERDICT_TIERS:
            if floor is None or score >= floor:
                tier_id, title, lines = tid, ttitle, tlines
                break
    return {"tier": tier_id, "title": title,
            "lines": _tier_lines(world, tier_id, lines, inputs),
            "closing": TIER_LINE_CLOSINGS[tier_id],
            "score": int(score), "inputs": inputs}


def _tier_lines(world, tier_id: str, lines, inputs: Dict[str, Any]) -> List[str]:
    """The tier's three lines, each chosen from what is TRUE (review round:
    the fixed lines told a France that lost every battle "the coalition is
    beaten in the field", and one that had ceded eleven provinces "the
    Empire holds what it held"). The first line reads the provinces — and
    the capital and the Emperor, the losses the count cannot see
    (verification round) — the second the field; the third is History's
    judgement and always stands. A Fall, like a Humbled Peace, is always
    the eclipse (`verdict_tier`).
    `VERDICT_TIERS` keeps the canonical lines — the ones a reign that fits
    its tier exactly reads."""
    out = list(lines)
    data = totals(world)
    won = int(data.get("battles_won", 0) or 0)
    lost = int(data.get("battles_lost", 0) or 0)
    held = int(inputs.get("provinces_held", 0) or 0)
    opening = int(inputs.get("opening_provinces", 0) or 0)
    knocked = list(inputs.get("great_powers_knocked_out") or [])
    emperor = str(inputs.get("emperor") or "")
    capital = str(inputs.get("capital") or "")
    capital_lost = bool(capital) and not inputs.get("capital_held", True)
    beaten_somewhere = bool(lost) or capital_lost or emperor in ("captive", "dead")
    # The loss the province count cannot see (verification round: a
    # contested reign "holds what it held" with Paris in Austrian hands; an
    # ascendant one "stands surer" with its Emperor in chains).
    qualifier = ("its Emperor is a prisoner" if emperor == "captive" else
                 f"{capital} is in enemy hands" if capital_lost else "")
    signed = bool(inputs.get("imperial_peace"))
    # VP-1: a reign that sealed a road decided one question at the table —
    # the copy stops saying "unbeaten at the table" (the record §4).
    decisive = bool(inputs.get("decisive_peace")) and not signed
    treaty = str(inputs.get("decisive_treaty") or "the decisive peace")
    treaty = treaty[0].upper() + treaty[1:]
    monarchy = inputs.get("imperial_peace_route") == "universal_monarchy"
    signed_line = ("No great power remained to contest the order."
                   if monarchy else "The great powers signed the order at Paris.")
    if tier_id == "triumph":
        if not knocked or (signed and monarchy):
            out[1] = (signed_line
                      if signed else
                      "The great powers still stand, but none of them as tall as in 1805.")
        if qualifier:
            out[0] = f"Europe has been remade, and it knows it — though {qualifier}."
    elif tier_id == "ascendant":
        if signed:
            out[1] = ("No great power remained to contest the order." if monarchy
                      else "The great powers have signed the order at Paris.")
        elif decisive:
            out[1] = f"{treaty} decided the question it was fought for."

        if qualifier:
            out[0] = (f"The Empire stands larger than it began, though {qualifier}."
                      if held > opening else
                      f"The Empire stands where it began, though {qualifier}."
                      if held == opening else
                      f"The Empire stands, though {qualifier}.")
        elif held < opening:
            out[0] = "The Empire stands surer than it began, if not larger."
        elif held == opening:
            out[0] = "The Empire stands where it began, and surer of itself."
    elif tier_id == "contested":
        if held < opening:
            out[0] = ("The Empire has given ground it held in 1805, and Europe "
                      "has not accepted the rest.")
        elif qualifier:
            out[0] = (f"The Empire holds {'more than' if held > opening else 'as much as'} "
                      f"it held, though {qualifier}, and Europe has not accepted it.")
        elif held > opening:
            out[0] = "The Empire holds more than it held, and Europe has not accepted it."
        if decisive:
            out[1] = (f"{treaty} decided one question at the table; the rest of "
                      "Europe has not signed.")
        elif lost > won:
            out[1] = ("The field has gone against it more often than not, and "
                      "the table is no kinder.")
        elif won == lost:
            out[1] = "Neither the field nor the table has settled anything."
    elif tier_id == "eclipse":
        worse = []
        if held < opening:
            worse.append("smaller")
        if int(inputs.get("treasury", 0) or 0) < 0:
            worse.append("poorer")
        opening_sats = list(inputs.get("satellites_opening") or [])
        if opening_sats and len(inputs.get("satellites_kept") or []) < len(opening_sats):
            worse.append("more alone")
        if worse:
            adj = (worse[0] if len(worse) == 1 else
                   ", ".join(worse[:-1]) + f" and {worse[-1]}")
            out[0] = f"The Empire is {adj} than it began."
        elif inputs.get("humbled"):
            out[0] = "The Empire signed away what its armies had not lost."
        # Name the loss that DROVE the eclipse when the provinces cannot
        # (verification round: "no greater than it began" of an Empire
        # holding 34 provinces of its 28, its Emperor dead or in chains).
        elif emperor == "dead":
            out[0] = "The Empire has lost its Emperor, whatever ground it holds."
        elif emperor == "captive":
            out[0] = ("The Empire has lost its Emperor to his captors, whatever "
                      "ground it holds.")
        elif capital_lost:
            out[0] = f"The Empire has lost {capital}, whatever ground it holds."
        elif held > opening:
            out[0] = "The Empire holds more than it began, and is losing its wars."
        else:
            out[0] = "The Empire is no greater than it began, and no longer feared."
        if not beaten_somewhere:
            out[1] = "Its enemies have learned that it can be made to yield."
    return out


# ════════════════════════════════════════════════════════════════════════
# The campaign summary (R4) and the exile story (Sept 25, 2026).
# ════════════════════════════════════════════════════════════════════════

def build_campaign_summary(world, ending: Dict[str, Any]) -> Dict[str, Any]:
    """The ONE payload GE-2's end screen renders, for every register."""
    data = copy.deepcopy(totals(world))
    verdict = verdict_tier(world)
    summary: Dict[str, Any] = {
        "register": ending.get("register"),
        "title": ending.get("title"),
        "cause_line": ending.get("cause_line"),
        "turn": int(ending.get("turn", 0) or 0),
        "calendar_label": ending.get("calendar_label", ""),
        "nation": _player(world),
        "provinces_held": int(len(world.get_nation_regions(_player(world)) or [])),
        "total_regions": int(len(getattr(world, "regions", {}) or {})),
        "totals": {k: data.get(k) for k in _COUNTERS},
        "greatest_victory": data.get("greatest_victory"),
        "worst_defeat": data.get("worst_defeat"),
        "coalition_names": list(data.get("coalition_names") or []),
        "verdict": {k: verdict[k] for k in ("tier", "title", "lines", "closing", "score")},
        # A save from before GE-1 kept no record until it was loaded: the
        # totals begin on that turn, and the end screen must say so rather
        # than print twenty turns of war as zeros (review round). None for a
        # campaign recorded from its first turn.
        "record_since_turn": data.get("record_since_turn"),
    }
    if ending.get("register") in ("fall", "humbled_peace"):
        summary["epilogue"] = build_exile_story(world, ending, verdict=verdict)
    elif ending.get("register") == "imperial_peace":
        # GE-3: the gold card's own blocks — the four flags SIGNED / SHUT OUT
        # / GONE, the titled count, the sitting's strip, the final Moniteur
        # line — built from the ending's OWN detail (the summary is
        # persisted at the stamp; the live Congress moves on).
        from backend.game_logic import congress as _congress
        block = _congress.summary_block(ending.get("detail") or {})
        summary["congress"] = block
        summary["moniteur_line"] = block.get("moniteur_line", "")
    elif ending.get("register") == "decisive_peace":
        # VP-1: the road, its two designs and the treaty — from the ending's
        # OWN detail, as the gold card's blocks are.
        from backend.game_logic import imperial_designs as _designs
        summary["designs"] = _designs.summary_block(ending.get("detail") or {})
    return summary


# The places a captor sends a deposed Emperor. Britain's is history (the
# Bellerophon, St Helena); the continental courts' are their own state
# prisons, each with an echo the court would enjoy: Austria held Lafayette at
# Olmütz (1794–97); Prussia's Frederick was held at Küstrin by his father;
# Russia kept its state prisoners in Schlüsselburg on the Neva.
_CAPTIVITY = {
    "Britain": ("aboard the Bellerophon, and then to St Helena",
                "a rock in the South Atlantic from which no army marches"),
    "Austria": ("to the fortress of Olmütz",
                "where Austria once kept Lafayette, and knew how to keep a man"),
    "Prussia": ("to the citadel of Küstrin",
                "where Prussia once kept its own crown prince"),
    "Russia": ("to Schlüsselburg on the Neva",
               "where the Tsars keep the prisoners they do not name"),
}

# One line each, in the court's own voice (docs/DIPLOMAT_VOICE_BIBLE.md).
_CAPTOR_VOICE = {
    "Britain": ("Castlereagh writes, without warmth: \"His Majesty's "
                "Government observes that the island is sufficiently remote.\""),
    "Austria": ("Metternich, with perfect politeness: \"A small inconvenience "
                "of residence. The air at Olmütz is said to be bracing.\""),
    "Prussia": ("Hardenberg, stiffly: \"Prussia remembers Jena. Küstrin will "
                "serve.\""),
    "Russia": ("Czartoryski, with sweeping calm: \"History has appointed "
               "Russia the keeper of Europe's peace — and of its prisoners.\""),
}


def _court(world, nation: str) -> str:
    from backend.display_names import with_definite_article
    from backend.game_logic.formations import formed_display_name
    return with_definite_article(formed_display_name(world, nation))


def _Court(world, nation: str) -> str:
    text = _court(world, nation)
    return text[:1].upper() + text[1:]


def _man(name: str) -> str:
    from backend.display_names import humanize_entity_name
    return humanize_entity_name(name)


def _join_names(names: List[str]) -> str:
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + f" and {names[-1]}"


def _date_of(world, turn: int) -> str:
    """'early July 1807' (the HC-0 label, lower-cased for prose), or
    'turn 44' without an anchor."""
    from backend.game_logic.calendar import calendar_label
    label = calendar_label(getattr(world, "start_date", ""), int(turn))
    if not label:
        return f"turn {int(turn)}"
    return label[:1].lower() + label[1:]


def _on(date: str) -> str:
    """'In early July 1807' / 'On turn 44'."""
    return f"On {date}" if date.startswith("turn ") else f"In {date}"


def build_exile_story(world, ending: Dict[str, Any],
                      verdict: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The epilogue of a Fall (or a Humbled Peace) — three to six paragraphs,
    every clause derived from a fact on the record, with its source named in
    `facts`. Deterministic (GR6)."""
    from backend.game_logic import fall
    player = _player(world)
    verdict = verdict or verdict_tier(world)
    cause = ending.get("cause")
    detail = ending.get("detail") or {}
    data = totals(world)
    date = _date_of(world, ending.get("turn", 0))
    when = _on(date)
    facts: Dict[str, Any] = {"marshals": [], "courts": [], "battles": [],
                             "sources": {}}
    paragraphs: List[str] = []
    sov = fall.sovereign_of(world, player)
    sov_name = (sov.name if sov is not None else str(detail.get("sovereign") or ""))
    captor = str(getattr(sov, "captured_by", "") or "") if sov is not None else ""

    # ── 1. the fall, and the place ────────────────────────────────────
    if cause == CAUSE_EAGLE_FALLS:
        variant = "funeral"
        where = str(detail.get("location") or "")
        victor = str(detail.get("victor") or "")
        how = {"charge": "cut down in a charge",
               "bombardment": "struck by a cannonball in the barrage",
               }.get(str(detail.get("cause") or ""), "killed in the fighting")
        lead = (f"{when}, at {where}, the Emperor was {how}"
                + (f", his corps annihilated by {_court(world, victor)}" if victor else "")
                + ". France has no heir; within the week the Senate declared "
                  "the Empire at an end.")
        if victor:
            facts["courts"].append(victor)
        facts["sources"]["death"] = "fallen_marshals tombstone + the eagle_falls ending detail"
        capital = world.get_nation_capital(player) or ""
        cap_region = getattr(world, "regions", {}).get(capital) if capital else None
        if cap_region is not None and cap_region.controller == player:
            lead += (f" He lay in state in {capital}, and the city that had cheered "
                     f"his coronation walked past the bier in silence.")
        elif cap_region is not None and cap_region.controller:
            holder = cap_region.controller
            facts["courts"].append(holder)
            lead += (f" There was no state funeral: {capital} was in "
                     f"{_court(world, holder)}'s hands, and he was buried where "
                     f"he fell.")
        paragraphs.append(lead)
    elif cause == CAUSE_HUMBLED:
        variant = "humbled"
        parties = [p for p in (detail.get("with") or []) if p]
        facts["courts"].extend(parties)
        clauses = []
        if detail.get("capital_ceded"):
            clauses.append(f"{detail.get('capital')} itself")
        home = detail.get("homeland_ceded") or []
        if home and not detail.get("capital_ceded"):
            clauses.append(f"{len(home)} of the {int(detail.get('homeland_total') or 0)} "
                           f"provinces of the homeland")
        if detail.get("vassal_of"):
            facts["courts"].append(detail["vassal_of"])
            clauses.append(f"the crown's own sovereignty, to "
                           f"{_court(world, detail['vassal_of'])}")
        signed_away = _join_names(clauses) or "what the war had not already taken"
        paragraphs.append(
            f"{when}, the Emperor signed. The peace with "
            f"{_join_names([_court(world, p) for p in parties])} gave away "
            f"{signed_away}. He kept his throne; the reign goes on, humbled, "
            f"under terms every court in Europe has read.")
        facts["sources"]["treaty"] = "the humbled_peace ending detail (the signed terms)"
    elif captor:
        variant = "captivity"
        facts["courts"].append(captor)
        place, gloss = _CAPTIVITY.get(captor, (
            f"to a fortress of {_court(world, captor)}", "and the doors were locked"))
        grace = int(cfg(world, "captivity_grace_turns", fall.CAPTIVITY_GRACE_TURNS))
        taken = int(getattr(sov, "captured_turn", -1) or -1) if sov is not None else -1
        _taken_date = _date_of(world, taken) if taken >= 0 else ""
        taken_clause = ((f", taken {'on' if _taken_date.startswith('turn ') else 'in'} "
                         f"{_taken_date},") if _taken_date else "")
        # How long he was HELD, not the clock's count — a truce pauses the
        # clock, and the sentence names both dates (review round: "taken in
        # late September 1805 … for 10 turns" when he was held 17).
        held_for = int(detail.get("held_turns") or 0) or grace
        from backend.display_names import plural as _plural
        opening = (f"{when}, the Empire fell. The Emperor{taken_clause} had been "
                   f"a prisoner of {_court(world, captor)} for "
                   f"{_plural(held_for, 'turn')}, and "
                   if cause == CAUSE_CHAINS else
                   f"{when}, the Empire fell. The Emperor was a prisoner of "
                   f"{_court(world, captor)}, and ")
        paragraphs.append(
            opening + "Paris stopped waiting. "
            + f"{_Court(world, captor)} sent him {place} — {gloss}.")
        facts["sources"]["captivity"] = "the sovereign's captured_by / captured_turn"
    else:
        variant = "abdication"
        capital = world.get_nation_capital(player) or ""
        cap_region = getattr(world, "regions", {}).get(capital) if capital else None
        holder = (cap_region.controller if cap_region is not None
                  and cap_region.controller and cap_region.controller != player else "")
        lost_to = data.get("lost_to") or {}
        victor = holder or (max(sorted(lost_to), key=lambda n: lost_to[n])
                            if lost_to else "")
        if victor:
            facts["courts"].append(victor)
        realm, sword = bool(detail.get("realm")), bool(detail.get("sword"))
        # Worded by the count, as the cause line is (verification round:
        # "with no soil left to govern" beside "reduced to Paris alone").
        held = [str(r) for r in (detail.get("held") or []) if r]
        soil = (f"with only {held[0]} left to govern" if held
                else "with no soil left to govern")
        why = (f"{soil} and no sword left to hold it"
               if (realm and sword) else
               soil if realm else
               "with no army left to hold the realm" if sword else
               "with the war lost")
        paragraphs.append(
            f"{when}, {why}, the Emperor signed his abdication at "
            f"Fontainebleau. "
            + (f"{_Court(world, victor)} and its allies sent him to Elba — "
               if victor else "The Allies sent him to Elba — ")
            + "a small island, a small court, and a sovereign who had once "
              "governed a continent.")
        facts["sources"]["abdication"] = ("the capital's controller / "
                                          "campaign_totals.lost_to")

    # ── 2. the men ────────────────────────────────────────────────────
    marshals = getattr(world, "marshals", {}) or {}
    ours = [m for m in marshals.values()
            if m.nation == player and not getattr(m, "is_sovereign", False)]

    def _bond(m) -> int:
        try:
            return int(m.get_relationship(sov_name)) if sov_name else 0
        except Exception as exc:
            report(exc, "game_end.build_exile_story._bond: int / m.get_relationship")
            return 0

    def _trust(m) -> int:
        try:
            return int(m.trust.value)
        except Exception as exc:
            report(exc, "game_end.build_exile_story._trust: int")
            return 50

    free_men = [m for m in ours if not getattr(m, "captured_by", "")]
    loyal = sorted([m for m in free_men if _bond(m) >= 1 or _trust(m) >= 70],
                   key=lambda m: (-_bond(m), -_trust(m), m.name))[:2]
    broke = sorted([m for m in free_men if m not in loyal
                    and (_bond(m) <= -2 or _trust(m) <= 30)],
                   key=lambda m: (_bond(m), _trust(m), m.name))[:1]
    tombs = getattr(world, "fallen_marshals", {}) or {}
    # Only a battlefield death is "fallen" (the generals' death-odds memo,
    # §5(c)(i)): a starved-out, interned or dismissed corps is not a man
    # killed in the field, and the epilogue must never say it is.
    fallen = sorted(
        [(name, t) for name, t in tombs.items()
         if isinstance(t, dict) and t.get("nation") == player
         and not t.get("sovereign")
         and t.get("cause") in BATTLEFIELD_CAUSES],
        key=lambda nt: (int(nt[1].get("turn", 0)), nt[0]))[:3]
    captives = sorted(m.name for m in ours if getattr(m, "captured_by", ""))[:2]
    men: List[str] = []
    if loyal:
        names = _join_names([_man(m.name) for m in loyal])
        facts["marshals"].extend(m.name for m in loyal)
        if variant == "funeral":
            men.append(f"{names} stood at the bier.")
        elif variant == "humbled":
            men.append(f"{names} stayed at his side through the signing.")
        elif variant == "captivity":
            men.append(f"{names} asked to share his captivity, and "
                       f"{'was' if len(loyal) == 1 else 'were'} refused.")
        else:
            men.append(f"{names} followed him to the boat.")
    if fallen:
        parts = []
        for name, t in fallen:
            facts["marshals"].append(name)
            where = str(t.get("location") or "")
            parts.append(f"{_man(name)} at {where}" if where else _man(name))
        men.append(f"Some had not lived to see it: {_join_names(parts)} had "
                   f"fallen before him.")
    if captives:
        facts["marshals"].extend(captives)
        men.append(f"{_join_names([_man(n) for n in captives])} "
                   f"{'was' if len(captives) == 1 else 'were'} still "
                   f"{'a prisoner' if len(captives) == 1 else 'prisoners'} "
                   f"of the enemy.")
    if broke:
        m = broke[0]
        facts["marshals"].append(m.name)
        men.append(f"{_man(m.name)} had long since stopped answering his letters.")
    if men:
        paragraphs.append(" ".join(men))
        facts["sources"]["men"] = ("marshals' relationships to the sovereign and "
                                   "trust; fallen_marshals tombstones; captured_by")

    # ── 3. the record ─────────────────────────────────────────────────
    record: List[str] = []
    fought = int(data.get("battles_fought", 0))
    if fought:
        record.append(
            f"In {fought} {'battle' if fought == 1 else 'battles'} the Empire "
            f"won {int(data.get('battles_won', 0))} and lost "
            f"{int(data.get('battles_lost', 0))}; "
            f"{int(data.get('men_inflicted', 0)):,} of the enemy fell against "
            f"{int(data.get('men_lost', 0)):,} of our own.")
    best = data.get("greatest_victory")
    if isinstance(best, dict) and best.get("name"):
        facts["battles"].append(best["name"])
        record.append(f"{_battle_subject(best['name'])} "
                      f"({_date_of(world, best.get('turn', 0))}) "
                      f"was the high-water mark.")
    worst = data.get("worst_defeat")
    if isinstance(worst, dict) and worst.get("name"):
        facts["battles"].append(worst["name"])
        record.append(f"{_battle_subject(worst['name'])} was the worst day.")
    lost_regions = list(data.get("lost_regions") or [])
    region_to = {str(r): str(c) for r, c in
                 (data.get("lost_region_to") or {}).items() if c}
    # The courts are ranked in the SAME unit as the count (verification
    # round): distinct provinces, each credited to the court that took it
    # last. A record that cannot say that — kept before the distinct list or
    # its attribution existed — counts the losses instead, the unit it kept.
    partial = bool(data.get("lost_regions_partial")) or any(
        r not in region_to for r in lost_regions)
    if partial:
        losses = int(data.get("provinces_lost", 0) or 0)
        counts = {n: int(c) for n, c in (data.get("lost_to") or {}).items()
                  if int(c) > 0}
    else:
        losses = len(lost_regions)
        counts = {}
        for region_name in lost_regions:
            court = region_to[region_name]
            counts[court] = counts.get(court, 0) + 1
    if losses and counts:
        # "most of them" only when one court truly took most (review round:
        # "1 province … most of them", and a 2–2 tie named one court).
        ranked = sorted(counts, key=lambda n: (-counts[n], n))
        best_count = counts[ranked[0]]
        leaders = [n for n in ranked if counts[n] == best_count]
        facts["courts"].extend(leaders)
        if losses == 1:
            record.append(f"One province was lost, to {_court(world, ranked[0])}.")
        elif partial:
            head = f"Provinces were lost to the enemy {losses} times"
            if len(counts) == 1:
                record.append(f"{head}, every time to {_court(world, ranked[0])}.")
            elif len(leaders) == 1:
                record.append(f"{head}, most often to {_court(world, ranked[0])}.")
            elif len(leaders) == 2:
                record.append(f"{head}, as often to {_court(world, leaders[0])} "
                              f"as to {_court(world, leaders[1])}.")
            else:
                record.append(f"{head}, to "
                              f"{_join_names([_court(world, n) for n in leaders])} "
                              f"alike.")
        elif len(counts) == 1:
            record.append(f"{losses} provinces were lost to the enemy, all of them "
                          f"to {_court(world, ranked[0])}.")
        elif len(leaders) == 1:
            record.append(f"{losses} provinces were lost to the enemy; "
                          f"{_court(world, ranked[0])} took the most.")
        elif len(leaders) == 2:
            record.append(f"{losses} provinces were lost to the enemy, as many to "
                          f"{_court(world, leaders[0])} as to "
                          f"{_court(world, leaders[1])}.")
        else:
            record.append(f"{losses} provinces were lost to the enemy, shared among "
                          f"{_join_names([_court(world, n) for n in leaders])}.")
    names = list(data.get("coalition_names") or [])
    faced = int(data.get("coalitions_faced", 0))
    if faced:
        last = names[-1] if names else ""
        if faced == 1:
            record.append("One coalition stood against him"
                          + (f" — {_coalition_name(last)}." if last else "."))
        else:
            record.append(f"{faced} coalitions stood against him"
                          + (f" — the last, {_coalition_name(last)}." if last else "."))
    peaces = int(data.get("peaces_signed", 0))
    if peaces:
        humbled = has_ending(world, CAUSE_HUMBLED) and variant != "humbled"
        record.append(f"He signed {peaces} {'peace' if peaces == 1 else 'peaces'}"
                      + (", and one of them humbled him." if humbled else "."))
    since = data.get("record_since_turn")
    if record and since is not None:
        record.insert(0, f"(The record was kept from {_date_of(world, int(since))} "
                         f"only.)")
    if record:
        paragraphs.append(" ".join(record))
        facts["sources"]["record"] = "campaign_totals (written at the moment of each event)"

    # ── 3b. the regime arm (PC-R3, ruling I item 5): the peace the
    #        successor government signs ─────────────────────────────────
    _succ = detail.get("successor_peace") if isinstance(detail, dict) else None
    if isinstance(_succ, dict) and _succ.get("line"):
        paragraphs.append(str(_succ["line"]))
        facts["courts"].append(str(_succ.get("court") or ""))
        facts["sources"]["successor_peace"] = (
            "ai_diplomacy.successor_peace at the moment of the ending — the dictating "
            "court's tier, one tier gentler for the recognition")

    # ── 4. the verdict, and one voice ─────────────────────────────────
    closing = verdict.get("closing") or ""
    voice = ""
    if variant == "captivity" and captor in _CAPTOR_VOICE:
        voice = _CAPTOR_VOICE[captor]
    elif variant == "funeral":
        voice = "Berthier closed the last order book and did not open another."
    elif variant == "humbled":
        voice = ("Talleyrand, leaving the signing: \"It is not a peace, Sire. "
                 "It is a truce with better handwriting.\"")
    else:
        voice = ("Talleyrand, who had served every government France had ever "
                 "had, served the next one too.")
    paragraphs.append(" ".join(p for p in (closing, voice) if p))
    facts["sources"]["verdict"] = "verdict_tier at the moment of the ending"
    facts["courts"] = sorted(set(facts["courts"]))
    facts["marshals"] = sorted(set(facts["marshals"]))
    return {"variant": variant, "paragraphs": paragraphs, "facts": facts}


def _coalition_name(name: str) -> str:
    """Mid-sentence form: "the Third Coalition", and a name authored with
    its own article is lower-cased ("the Fourth Austrian Coalition", never
    "— the last, The Fourth…")."""
    name = str(name or "").strip()
    if not name:
        return ""
    if name.lower().startswith("the "):
        return "the " + name[4:]
    return f"the {name}"


def _cap(text: str) -> str:
    """A sentence begins with a capital ("The assault on Vienna", not "the
    assault on Vienna" — the pipeline's fallback battle names are
    mid-sentence phrases)."""
    text = str(text or "")
    return text[:1].upper() + text[1:]


def _battle_subject(name: str) -> str:
    """A battle's name as the subject of a sentence: capitalised, and with
    its article (verification round: `compose_battle_name` gives "Battle of
    Swabia" / "Second Battle of X" bare, so "Battle of Munich was the worst
    day." sat beside "The Great Battle of Swabia … was the high-water
    mark.")."""
    # Row BA, BA-4: a clash of a day is named for its battle here ("… — the
    # second clash was the high-water mark" names a clash, not a battle).
    from backend.game_logic.battle_day import the_battle_of
    text = _cap(the_battle_of(name))
    low = text.lower()
    if not low.startswith("the ") and "battle of " in low:
        return "The " + text
    return text
