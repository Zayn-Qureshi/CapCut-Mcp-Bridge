"""Camera moves on a clip: push in, pull out, pan, Ken Burns, hold, or any move between two framings.

Everything here is a convenience over visual.keyframe (scale + x + y). Defaults are suggestions; every value
can be overridden, and plain keyframes stay available for anything these moves don't cover.

Framing is given in plain terms: a zoom `scale` (1 = whole frame) and a `focus` point as fractions of the
frame (0,0 = top-left, 1,1 = bottom-right, 0.5,0.5 = centre), meaning "put this point of the picture in the
middle of the screen". The math below turns that into CapCut's position values (half-canvas units, +y up).
"""
from __future__ import annotations

from .project import CapCutError
from .timeline import find_segment, fmt, to_us
from . import visual as vis

EASES = {
    "smooth": lambda u: u * u * (3 - 2 * u),          # ease in and out
    "ease_in": lambda u: u * u,                        # starts slow
    "ease_out": lambda u: 1 - (1 - u) * (1 - u),       # ends slow
    "linear": lambda u: u,
}
TRANSFORM_KF = ("KFTypeScaleX", "KFTypePositionX", "KFTypePositionY")
CENTER = (0.5, 0.5)


def _focus(f, name="focus"):
    """Accepts [x, y], (x, y), 'x,y' or 'center'; x and y are 0-1 fractions of the frame."""
    if f is None:
        return None
    if isinstance(f, tuple) and len(f) == 2 and all(isinstance(v, float) for v in f):
        return f
    if isinstance(f, str):
        if f.strip().lower() in ("center", "centre", "middle"):
            return CENTER
        f = [p for p in f.strip("[]() ").replace(";", ",").split(",") if p.strip()]
    try:
        x, y = (float(v) for v in f)
    except (TypeError, ValueError):
        raise CapCutError(f"{name} must be two numbers from 0 to 1 like [0.7, 0.3] (0,0 = top-left), or 'center'.")
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise CapCutError(f"{name} values must be between 0 and 1 (fractions of the frame; 0,0 = top-left).")
    return x, y


def _scale(s, name):
    s = float(s)
    if not 0.05 <= s <= 20:
        raise CapCutError(f"{name} must be between 0.05 and 20 (1 = the whole frame, 2 = twice as close).")
    return s


def framing(scale: float, focus, keep_in_frame: bool = True) -> tuple[float, float, float]:
    """(scale, x, y) that puts `focus` in the middle at `scale`; optionally never showing past the clip's edge."""
    fx, fy = focus
    x, y = -scale * (fx - 0.5) * 2, scale * (fy - 0.5) * 2
    if keep_in_frame and scale >= 1:
        lim = scale - 1  # as close to the middle as the picture allows without showing past its edge
        x, y = max(-lim, min(lim, x)), max(-lim, min(lim, y))
    return scale, x, y


def framing_report(scale: float, focus, got: tuple[float, float, float]) -> dict | None:
    """When keep_in_frame kept `focus` off the centre: where it ends up on screen and the zoom that centres it."""
    out = {}
    for axis, f, v, sign in (("x", focus[0], got[1], -1), ("y", focus[1], got[2], 1)):
        c = (f - 0.5) * 2
        miss = abs(sign * scale * c - v)
        if miss < 0.02:  # within 1% of the frame
            continue
        on_screen = 0.5 + (scale * c + (v if axis == "x" else -v)) / 2
        need_s = 1 / (1 - abs(c)) if abs(c) < 0.98 else None  # the zoom at which the edge allows centring
        out[axis] = {"subject_on_screen": round(on_screen, 3),
                     "centre_at_scale": round(need_s, 2) if need_s and need_s <= 20 else None}
    return out or None


def _clear_range(content, seg, t0_us: int, t1_us: int) -> int:
    """Drop existing scale/x/y keys inside [t0, t1] (clip time) so a new move doesn't fight old ones."""
    src0, spd = vis._kf_base(seg)
    removed = 0
    for lst in seg.get("common_keyframes", []):
        if lst.get("property_type") not in TRANSFORM_KF:
            continue
        keep = []
        for k in lst.get("keyframe_list", []):
            t = (k["time_offset"] - src0) / spd
            if t0_us - 1 <= t <= t1_us + 1:
                removed += 1
            else:
                keep.append(k)
        lst["keyframe_list"] = keep
    seg["common_keyframes"] = [l for l in seg.get("common_keyframes", []) if l.get("keyframe_list")]
    return removed


def move(content, clip, to_scale=None, to_focus=None, from_scale=None, from_focus=None, start=None, end=None,
         ease="smooth", steps=None, keep_in_frame=True, _kind="move") -> dict:
    """Animate the framing of a clip from (from_scale, from_focus) to (to_scale, to_focus) between start and
    end (seconds from the clip start; default the whole clip). Existing camera keys inside [start, end] are
    replaced; keys outside it stay, and CapCut blends from/to them (e.g. a pan from 1-3 s on a clip that has a
    whole-clip ken_burns also drifts from 0-1 s and 3-4 s)."""
    _, seg = find_segment(content, clip)
    kind, _ = vis._seg_kind(content, seg)
    if kind == "audio":
        raise CapCutError("Camera moves go on video, image or text clips, not audio.")
    dur = seg["target_timerange"]["duration"]
    t0 = to_us(start) if start is not None else 0
    t1 = to_us(end) if end is not None else dur
    if not 0 <= t0 < t1 <= dur + 1000:
        raise CapCutError(f"start and end must be inside the clip (0-{fmt(dur)}s) with start before end.")
    t1 = min(t1, dur)
    if ease not in EASES:
        raise CapCutError(f"ease must be one of {', '.join(EASES)}.")
    a = framing(_scale(1.0 if from_scale is None else from_scale, "from_scale"),
                _focus(from_focus, "from_focus") or CENTER, keep_in_frame)
    b = framing(_scale(1.0 if to_scale is None else to_scale, "to_scale"),
                _focus(to_focus, "to_focus") or _focus(from_focus, "from_focus") or CENTER, keep_in_frame)
    # A clip that is already resized or moved (picture-in-picture, a placed photo) keeps that placement: the move
    # happens relative to it instead of snapping the clip back to full screen.
    cs = seg.get("clip") or {}
    bs = float((cs.get("scale") or {}).get("x", 1.0))
    bx, by = (float((cs.get("transform") or {}).get(k, 0.0)) for k in ("x", "y"))
    placed = abs(bs - 1) > 1e-6 or abs(bx) > 1e-6 or abs(by) > 1e-6
    if placed:
        a = framing(a[0], _focus(from_focus, "from_focus") or CENTER, False)
        b = framing(b[0], _focus(to_focus, "to_focus") or _focus(from_focus, "from_focus") or CENTER, False)
        a, b = ((v[0] * bs, bx + v[1] * bs, by + v[2] * bs) for v in (a, b))
    limited = None
    if keep_in_frame and not placed:
        fa = _focus(from_focus, "from_focus") or CENTER
        fb = _focus(to_focus, "to_focus") or fa
        limited = {k: r for k, r in (("from", framing_report(a[0], fa, a)), ("to", framing_report(b[0], fb, b)))
                   if r}
    n = int(steps) if steps is not None else (1 if ease == "linear" or a == b else 5)
    if not 1 <= n <= 30:
        raise CapCutError("steps must be between 1 and 30 (more steps = a smoother curve, more keyframes).")
    removed = _clear_range(content, seg, t0, t1)
    f = EASES[ease]
    for j in range(n + 1):
        u = j / n
        e = f(u)
        t_s = (t0 + (t1 - t0) * u) / 1e6
        vals = [a[i] + (b[i] - a[i]) * e for i in range(3)]
        for prop, v in zip(("scale", "x", "y"), vals):
            vis.keyframe(content, clip, prop, round(t_s, 6), round(v, 5))
    return {"clip": seg["id"][:8], "move": _kind, "start": fmt(t0), "end": fmt(t1), "ease": ease,
            "from": {"scale": round(a[0], 3), "x": round(a[1], 4), "y": round(a[2], 4)},
            "to": {"scale": round(b[0], 3), "x": round(b[1], 4), "y": round(b[2], 4)},
            "keyframes": (n + 1) * 3, "replaced": removed,
            **({"off_centre": limited,
                "note": "The subject is near the picture's edge, so it can't sit in the middle at this zoom without "
                        "showing past the edge (keep_in_frame). off_centre gives where it lands (0-1 of the "
                        "screen) and the zoom that would centre it; or move the focus point inwards."}
               if limited else {}),
            **({"relative_to": {"scale": round(bs, 3), "x": round(bx, 4), "y": round(by, 4)},
                "note": "The clip was already resized/moved, so the move is relative to its placement "
                        "(keep_in_frame does not apply)."} if placed else {})}


def push_in(content, clip, focus=None, from_scale=1.0, to_scale=1.25, start=None, end=None, ease="smooth",
            steps=None, keep_in_frame=True) -> dict:
    """Move closer to `focus` (default centre): 1.0 -> 1.25 over the clip unless told otherwise."""
    f = _focus(focus, "focus") or CENTER
    return move(content, clip, to_scale, f, from_scale, f, start, end, ease, steps, keep_in_frame, "push_in")


def pull_out(content, clip, focus=None, from_scale=1.25, to_scale=1.0, start=None, end=None, ease="smooth",
             steps=None, keep_in_frame=True) -> dict:
    """Start close on `focus` and pull back to the whole frame (or to_scale)."""
    f = _focus(focus, "focus") or CENTER
    return move(content, clip, to_scale, CENTER if float(to_scale) <= 1 else f, from_scale, f, start, end, ease,
                steps, keep_in_frame, "pull_out")


def pan(content, clip, from_focus=None, to_focus=None, scale=1.3, start=None, end=None, ease="smooth", steps=None,
        keep_in_frame=True) -> dict:
    """Slide across the picture at a fixed zoom, from one point to another."""
    if from_focus is None or to_focus is None:
        raise CapCutError("pan needs from_focus and to_focus (fractions of the frame, e.g. [0.3,0.5] -> [0.7,0.5]).")
    return move(content, clip, scale, to_focus, scale, from_focus, start, end, ease, steps, keep_in_frame, "pan")


def ken_burns(content, clip, focus=None, from_scale=1.0, to_scale=1.12, start=None, end=None, ease="linear",
              steps=None, keep_in_frame=True) -> dict:
    """A slow, steady drift in over the whole clip, classic for photos."""
    f = _focus(focus, "focus") or CENTER
    return move(content, clip, to_scale, f, from_scale, f, start, end, ease, steps, keep_in_frame, "ken_burns")


def hold(content, clip, scale=1.5, focus=None, start=None, end=None, keep_in_frame=True) -> dict:
    """A fixed framing (no movement) for part or all of a clip."""
    f = _focus(focus, "focus") or CENTER
    return move(content, clip, scale, f, scale, f, start, end, "linear", 1, keep_in_frame, "hold")


def clear(content, clip) -> dict:
    """Remove every camera move (scale/x/y keyframes) from a clip; other keyframes stay."""
    _, seg = find_segment(content, clip)
    removed = _clear_range(content, seg, -10**15, 10**15)
    return {"clip": seg["id"][:8], "removed": removed}
