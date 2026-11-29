"""Row FUN, Session FUN-B2 — rule 2 of the measure: the pictures a reader is shown.

`tools/_funb2_measure.py --plays <dir> [--round 2|3]` lays the two plays of each
of the ten battles (the payloads, and `key.json`). This tool plays every one of
them in the REAL battle window (`tools/funb1_field_probe.gd`, a window of
1600x900 parked off the desktop, the interface at 100 %, the game's own text
size), keeps one frame an hour — two seconds into the hour, when its moves are
made and its smoke hangs — and sets, for each hour, Play 1 above Play 2 under
the names "PLAY 1" and "PLAY 2" and nothing else:

    <out>/frames/            the window's own frames, and the engine's record
    <out>/plain/             battle_NN_hour_H.png — what the three readers see
    <out>/masked/            the same with every commander's name plate and the
                             hour's line painted out (the fourth reader:
                             reported, never gated)

    .venv/Scripts/python.exe tools/_funb2_readers_pictures.py <plays dir> <out dir>

The readings themselves are the session's (one fresh agent a battle a reader,
the two questions word for word); every answer is kept in
`tools/_funb2_readers_2026_11_28.json`. Keep `key.json` out of any folder a
reader is pointed at.

THIS PARENT RUNS PLAIN. It needs Pillow, and the Godot engine.
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

HOUR_S = 3.0             # `battle_field.gd`: an hour of a battle played in full ...
OPEN_HOLD_S = 0.9        # ... after the opening hold
INTO_THE_HOUR_S = 2.0
STRIP = 30               # the name strip over each play, in pixels
PLATE_INK = (92, 84, 62)
LINE_INK = (18, 14, 12)


def frames(plays: pathlib.Path, out: pathlib.Path) -> dict:
    """Play every payload once and keep a frame an hour -> the engine's records by job."""
    import funb1_field_walk as walk
    key = json.loads((plays / "key.json").read_text(encoding="utf-8"))
    jobs = []
    for row in key:
        for play in (1, 2):
            shots = [round(OPEN_HOLD_S + INTO_THE_HOUR_S + HOUR_S * (hour - 1), 2)
                     for hour in range(1, int(row["hours"]) + 1)]
            jobs.append({"id": f"b{int(row['battle']):02d}_p{play}",
                         "payload": str((plays / f"battle_{int(row['battle']):02d}_play{play}.json").resolve()),
                         "frames": str(out.resolve()), "scale": 1.0, "time_scale": 4.0, "cinematic": True,
                         "mode": "acts", "speed": "x1", "reduce_motion": False, "shots": shots,
                         "skip_at": -1.0, "replay_at_end": False, "close_at_end": True, "cap_s": 150,
                         "frame_at_end": True})
    got = walk.run(jobs, out, windowed=True, size="1600x900", timeout=1800)
    if got["exit"] != 0 or got["script_errors"]:
        raise SystemExit(f"the window did not play them cleanly: exit {got['exit']}, {got['script_errors'][:3]}")
    return got["results"]


def _strip(text: str, width: int):
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("arialbd.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    image = Image.new("RGB", (width, STRIP), (20, 20, 20))
    ImageDraw.Draw(image).text((12, 3), text, fill=(240, 240, 240), font=font)
    return image


def _masked(frame, state: dict):
    """Every commander's name plate (portrait, name, nature, the word by it)
    and the hour's line under the field, painted out."""
    from PIL import ImageDraw
    out = frame.copy()
    draw = ImageDraw.Draw(out)
    for row in (state.get("labels") or {}).values():
        if row[1]:
            x, y, w, h = row[2], row[3], row[4], row[5]
            draw.rectangle([x - 3, y - 3, x + w + 3, y + h + 3], fill=PLATE_INK)
    said = (state.get("rects") or {}).get("said")
    if said:
        draw.rectangle([said[0], said[1] - 2, said[0] + said[2], said[1] + said[3] + 2], fill=LINE_INK)
    return out


def pictures(plays: pathlib.Path, shot: pathlib.Path, out: pathlib.Path, records: dict) -> int:
    from PIL import Image
    key = json.loads((plays / "key.json").read_text(encoding="utf-8"))
    made = 0
    for row in key:
        battle = int(row["battle"])
        for hour in range(1, int(row["hours"]) + 1):
            both, states = [], []
            for play in (1, 2):
                state = records[f"b{battle:02d}_p{play}"]["frames"][hour - 1]
                if int(state["hour"]) != hour:
                    raise SystemExit(f"battle {battle} play {play}: frame {hour} shows hour {state['hour']}")
                both.append(Image.open(shot / f"b{battle:02d}_p{play}_{hour - 1:02d}.png").convert("RGB"))
                states.append(state)
            for kind, pair in (("plain", both), ("masked", [_masked(f, s) for f, s in zip(both, states)])):
                width = pair[0].width
                sheet = Image.new("RGB", (width, 2 * (STRIP + pair[0].height)), (0, 0, 0))
                y = 0
                for play, picture in zip((1, 2), pair):
                    sheet.paste(_strip(f"PLAY {play}   -   hour {hour}", width), (0, y))
                    sheet.paste(picture, (0, y + STRIP))
                    y += STRIP + picture.height
                (out / kind).mkdir(parents=True, exist_ok=True)
                sheet.save(out / kind / f"battle_{battle:02d}_hour_{hour}.png")
                made += 1
    return made


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    plays, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    shot = out / "frames"
    records = frames(plays, shot)
    made = pictures(plays, shot, out, records)
    print(f"{made} pictures in {out / 'plain'} and {out / 'masked'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
