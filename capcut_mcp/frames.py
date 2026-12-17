"""Looking at footage: where the shots change, and a picture of the moments that matter, with their times.

Any AI app that reads images can use this to see a reference video or a source clip before editing it (what a shot
shows, where a subject sits for a zoom, where a cut lands). The approach of keying frames to scene changes and
dropping near-duplicates with tiny thumbnails follows bradautomates/claude-video's /watch skill (MIT); the code is
our own, on ffmpeg and Pillow.
"""
from __future__ import annotations

import io
import re
import subprocess
import time
from pathlib import Path

from . import config
from . import timeline as tl
from .timeline import need

MAX_FRAMES = 24


def _ffmpeg() -> str:
    ff = config.find_tool("ffmpeg")
    need(ff is not None, "This needs ffmpeg. Install it with 'winget install Gyan.FFmpeg' and restart.")
    return ff


def scene_scores(path: str, start: float = 0.0, end: float | None = None) -> list[tuple[float, float]]:
    """(time, scene score 0-1) for every frame between start and end."""
    args = [_ffmpeg(), "-hide_banner", "-nostdin"]
    if start:
        args += ["-ss", f"{start:.3f}"]
    if end is not None:
        args += ["-to", f"{end:.3f}"]
    args += ["-i", path, "-an", "-vf", "scale=320:-2,select='gte(scene,0)',metadata=print:key=lavfi.scene_score",
             "-f", "null", "-"]
    r = subprocess.run(args, capture_output=True, text=True, timeout=3600, creationflags=config.NO_WINDOW)
    return [(float(t) + (start or 0.0), float(v)) for t, v in
            re.findall(r"pts_time:([\d.]+)[^\n]*\n[^\n]*lavfi\.scene_score=([\d.]+)", r.stderr)]


def cuts_from(rows: list[tuple[float, float]], threshold: float, t0: float, t1: float) -> list[float]:
    """Times where the picture jumps: a score of at least `threshold` and 3x its neighbours. (A fixed high
    threshold misses cuts inside screen recordings, where shots share the same background.)"""
    sc = [v for _, v in rows]
    cuts: list[float] = []
    for i, (t, v) in enumerate(rows):
        nb = sc[max(0, i - 3):i] + sc[i + 1:i + 4]
        if v >= threshold and v >= 3 * max(nb or [0]) and t0 + 0.2 < t < t1 - 0.2 and (not cuts or t - cuts[-1] > 0.2):
            cuts.append(t)
    return cuts


def _grab(path: str, t: float, width: int):
    from PIL import Image
    r = subprocess.run([_ffmpeg(), "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
                        "-vf", f"scale={width}:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                       capture_output=True, timeout=60, creationflags=config.NO_WINDOW)
    if r.returncode != 0 or not r.stdout:
        return None
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def _tiny(im) -> list[int]:
    return list(im.resize((16, 16)).getdata())


def _differs(a, b, limit: float = 2.5) -> bool:
    """Mean channel difference of two 16x16 thumbnails: below `limit` (0-255) they show the same thing."""
    d = sum(abs(x - y) for pa, pb in zip(a, b) for x, y in zip(pa, pb)) / (len(a) * 3)
    return d >= limit


def _times(value) -> list[float]:
    if value in (None, "", []):
        return []
    if isinstance(value, str):
        value = [v for v in re.split(r"[,;\s]+", value) if v]
    if not isinstance(value, (list, tuple)):
        value = [value]
    return [tl.to_us(v) / tl.US for v in value]


def frames(path: str, start=None, end=None, count: int = 12, at=None, threshold: float = 0.05,
           width: int = 480) -> dict:
    """Frames of a video at its shot changes (evenly spaced when it has few), near-duplicates dropped, as one
    picture with the time printed on each frame. `at` pins exact moments first."""
    from PIL import Image, ImageDraw
    info = tl.probe(path)
    need(info["kind"] == "video", f"{Path(path).name} is not a video (frames are for video files).")
    dur = float(info.get("duration") or 0)
    need(dur > 0, f"Couldn't read the length of {Path(path).name}.")
    t0 = tl.to_us(start) / tl.US if start is not None else 0.0
    t1 = min(tl.to_us(end) / tl.US, dur) if end is not None else dur
    need(0 <= t0 < t1, f"start and end must be inside the video (0-{round(dur, 2)} s) with start before end.")
    count = int(count)
    need(1 <= count <= MAX_FRAMES, f"count must be between 1 and {MAX_FRAMES}.")
    width = int(width)
    need(160 <= width <= 1280, "width must be between 160 and 1280 pixels.")
    pinned = [t for t in _times(at) if t0 <= t <= t1]
    need(len(pinned) <= MAX_FRAMES, f"At most {MAX_FRAMES} moments in at.")

    cuts = cuts_from(scene_scores(path, t0, t1), float(threshold), t0, t1)
    bounds = [t0] + cuts + [t1]
    shots = [(a, b) for a, b in zip(bounds, bounds[1:]) if b - a > 0.05]
    # a frame a little into each shot (clear of the cut and any transition), then even fill if shots are few
    picks = [(t, "asked") for t in pinned]
    for a, b in shots:
        picks.append((min(a + min(0.4, (b - a) / 3), b - 0.04), "shot"))
    want = max(count, len(pinned))
    if len(picks) < want:
        n = want - len(picks)
        picks += [(t0 + (t1 - t0) * (i + 0.5) / n, "even") for i in range(n)]
    order = {"asked": 0, "shot": 1, "even": 2}  # choose by importance, show in time order
    picks.sort(key=lambda p: (order[p[1]], p[0]))

    kept, thumbs, dropped = [], [], 0
    for t, why in picks:
        if len(kept) >= want:
            break
        im = _grab(path, max(0.0, min(t, dur - 0.04)), width)
        if im is None:
            continue
        th = _tiny(im)
        # a detected cut already means the picture changed (screen recordings share one background, so tiny
        # thumbnails of different shots look alike): only the even fill is checked for repeats
        if why == "even" and any(not _differs(th, o) for o in thumbs):
            dropped += 1
            continue
        kept.append((t, why, im))
        thumbs.append(th)
    need(bool(kept), f"Couldn't read frames from {Path(path).name}.")
    kept.sort(key=lambda k: k[0])

    w, h = kept[0][2].size
    cols = 1 if len(kept) == 1 else 2 if len(kept) <= 4 else 3 if len(kept) <= 9 else 4
    rows = -(-len(kept) // cols)
    sheet = Image.new("RGB", (cols * w, rows * h), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    for i, (t, why, im) in enumerate(kept):
        x, y = (i % cols) * w, (i // cols) * h
        sheet.paste(im.resize((w, h)), (x, y))
        label = f"{i + 1}  {t:.2f}s"
        draw.rectangle([x, y, x + 8 + 7 * len(label), y + 22], fill=(0, 0, 0))
        draw.text((x + 6, y + 5), label, fill=(255, 255, 255))
    out = config.DATA_DIR / "frames"
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{re.sub(r'[^A-Za-z0-9]+', '-', Path(path).stem)[:40]}-{int(time.time() * 1000)}.jpg"
    sheet.save(dest, quality=85)
    return {"sheet": str(dest), "length_s": round(dur, 2), "part": [round(t0, 2), round(t1, 2)],
            "shots": len(shots), "cuts": [round(c, 2) for c in cuts[:200]],
            "frames": [{"n": i + 1, "t": round(t, 2), "why": why} for i, (t, why, _) in enumerate(kept)],
            **({"near_duplicates_dropped": dropped} if dropped else {}),
            "note": "Open the sheet image to look at the frames; each is numbered with its time. Frame positions "
                    "are fractions of the picture for motion focus points (0,0 = top-left)."}
