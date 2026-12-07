"""Row FUN, Session FUN-B6 - the measure's arms (`tools/_funb6_measure.py`).

Python imports a module of this name at the start of every process whose
search path holds this folder. The measure puts the folder on `PYTHONPATH`
for the processes IT starts (its pool workers and the real-game children of
`tools/_funb5_austerlitz.py` and of the driver), never anywhere else - so in
an ordinary run, in the suite and in the game this file is never read.

    FUNB6_DOWN   the rows of `tests/_funb6_seams.py` held DOWN in this process,
                 by name ("SHARE,SCREEN"): the battlefield's by its function
                 (`battle_field.a_further_gun_corps_tells_less = lambda:
                 False`), the day's sentence by its function on the resolver
                 (`combat.the_day_says_who_gave_way`), the map's by its
                 environment key
                 (`INK_IRON_RETREAT_COVER=0`, which that seam reads). (R1, R2
                 and R3's rows - EYE, WEIGHT, LINE, CHASE, WAYHOME, TOLD - went
                 with their code, December 7.)
    FUNB6_SET    the battlefield's own figures for a tuning sweep
                 ("SHARE_STEP=0.25"): each set on the module.
    FUNB6_ROOT   the repository, put at the END of the search path so the
                 battlefield module can be found before the script runs.
    FUNB6_MUNICH R3's arm A (below): the court that holds Munich at the start.

Every seam is read at call time through its module
(`bf.a_further_gun_corps_tells_less()`; `world_state.only_a_corps_covers_a_
retreat()` imported inside the function that asks), so a seam set here holds
wherever it is asked.
"""
import os

_DOWN = [row.strip() for row in os.environ.get("FUNB6_DOWN", "").split(",") if row.strip()]
_SET = [item.strip() for item in os.environ.get("FUNB6_SET", "").split(",") if item.strip()]

if _DOWN or _SET:
    _FIELD = {"SHARE": "a_further_gun_corps_tells_less", "RIDERS": "the_chase_names_its_horse"}
    _COMBAT = {"GAVEWAY": "the_day_says_who_gave_way"}
    _ENV = {"SCREEN": "INK_IRON_RETREAT_COVER"}
    _unknown = [row for row in _DOWN if row not in _FIELD and row not in _COMBAT and row not in _ENV]
    if _unknown:
        raise SystemExit(f"[funb6 arm] FUNB6_DOWN names no such row: {_unknown}")
    for _row in _DOWN:
        if _row in _ENV:
            os.environ[_ENV[_row]] = "0"
    if _SET or any(_row in _FIELD or _row in _COMBAT for _row in _DOWN):
        import sys
        _root = os.environ.get("FUNB6_ROOT", "")
        if _root and _root not in sys.path:
            sys.path.append(_root)
        from backend.game_logic import battle_field as _bf
        for _row in _DOWN:
            if _row in _FIELD:
                setattr(_bf, _FIELD[_row], lambda: False)
        if any(_row in _COMBAT for _row in _DOWN):
            from backend.game_logic import combat as _cb
            for _row in _DOWN:
                if _row in _COMBAT:
                    setattr(_cb, _COMBAT[_row], lambda: False)
        for _item in _SET:
            _name, _eq, _value = _item.partition("=")
            _name = _name.strip()
            if not _eq or not hasattr(_bf, _name) or callable(getattr(_bf, _name)):
                raise SystemExit(f"[funb6 arm] FUNB6_SET: battle_field has no figure {_name!r}")
            setattr(_bf, _name, type(getattr(_bf, _name))(float(_value)))

# ── R3's arm A, measured (December 7): Austria holds Munich at the start ──
# The plan: "If F misses, arm A is measured and ships if it meets them." Arm A
# is "the proposal as put: Austria holds Munich at the start, from a scenario
# block read only with its switch on". Measured BEFORE any game switch is built
# (a rule that misses is not built): the 1805 scenario's own `region_overrides`
# block - the road a scenario author takes (DEF-6) - is given Munich held by the
# named court with no garrison (the Austrians entered Munich in September 1805;
# their army there is Mack's own), in the processes the measure starts only.
_MUNICH = os.environ.get("FUNB6_MUNICH", "").strip()
if _MUNICH:
    import json as _json

    _real_load = _json.load

    def _load_with_munich(fp, *args, **kwargs):
        data = _real_load(fp, *args, **kwargs)
        if (isinstance(data, dict) and str(data.get("sovereign_map") or "").strip().lower() == "europe"
                and isinstance(data.get("marshals"), dict)):
            over = data.get("region_overrides")
            if not isinstance(over, dict):
                over = data["region_overrides"] = {}
            row = over.get("Munich") if isinstance(over.get("Munich"), dict) else {}
            row.update({"controller": _MUNICH, "garrison_strength": 0})
            over["Munich"] = row
        return data

    _json.load = _load_with_munich
