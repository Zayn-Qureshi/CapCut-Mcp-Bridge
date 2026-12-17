"""Read and change the timeline JSON.

New items are built by the vendored pyJianYingDraft engine in a throw-away draft and
merged into the real CapCut JSON, so the engine never has to load CapCut 10's format.
"""
from __future__ import annotations

import json
import subprocess
import sys
import uuid
from pathlib import Path

from . import config
from .project import CapCutError

_TP = Path(__file__).resolve().parent.parent / "third_party"
if str(_TP) not in sys.path:
    sys.path.insert(0, str(_TP))
import pyJianYingDraft as eng  # noqa: E402

US = 1_000_000
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma"}


# ---------------- time helpers ----------------
def to_us(t) -> int | None:
    """Seconds (1.5 or '1,5'), 'hh:mm:ss.ms', 'mm:ss' or '1.5s' -> microseconds."""
    if t is None or t == "":
        return None
    bad = CapCutError(f"Can't read the time {t!r}. Use seconds (1.5), 'mm:ss.ms' or 'hh:mm:ss.ms'.")
    if isinstance(t, bool):
        raise bad
    if isinstance(t, (int, float)):
        if t != t or abs(t) == float("inf"):
            raise bad
        return int(round(float(t) * US))
    s = str(t).strip().lower().replace(",", ".")
    s = s[:-3] if s.endswith("sec") else s.rstrip("s")
    try:
        if ":" in s:
            sec = 0.0
            for part in s.split(":"):
                sec = sec * 60 + float(part)
            return int(round(sec * US))
        return int(round(float(s) * US))
    except ValueError:
        raise bad from None


def need(cond: bool, msg: str) -> None:
    """Reject a bad input with a message the user can act on."""
    if not cond:
        raise CapCutError(msg)


def fmt(us: int) -> float:
    return round(us / US, 3)


def frame_us(content: dict) -> float:
    return US / float(content.get("fps") or 30.0)


def snap_start(content: dict, us: int) -> int:
    """CapCut keeps clip starts on the frame grid."""
    f = frame_us(content)
    return int(round(round(us / f) * f))


def snap_len(content: dict, us: int) -> int:
    """CapCut rounds clip lengths up to whole frames (6.101 s at 30 fps -> 184 frames)."""
    import math
    f = frame_us(content)
    return int(round(math.ceil(us / f - 0.05) * f))  # 2.467 s = 74.01 frames counts as 74


# ---------------- media probing ----------------
def probe(path: str) -> dict:
    p = Path(path)
    if not p.is_absolute():
        raise CapCutError(f"Give the full path of the file (like C:\\Videos\\clip.mp4), not '{path}'.")
    if not p.exists():
        raise CapCutError(f"File not found: {path}")
    if p.is_dir():
        raise CapCutError(f"'{path}' is a folder. Give a video, image or audio file inside it.")
    if p.stat().st_size == 0:
        raise CapCutError(f"'{p.name}' is empty (0 bytes). It may still be downloading or copying.")
    ext = p.suffix.lower()
    if ext in IMAGE_EXT:
        try:
            from PIL import Image
            with Image.open(p) as im:
                w, h = im.size
                alpha = False  # screenshots are often RGBA with every pixel opaque: look at the pixels
                if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
                    alpha = im.convert("RGBA").getchannel("A").getextrema()[0] < 250
        except Exception:
            w, h, alpha = 1920, 1080, False
        return {"kind": "image", "width": w, "height": h, "duration": None, "has_audio": False,
                **({"has_alpha": True} if alpha else {})}
    ffprobe = config.find_tool("ffprobe")
    if not ffprobe:
        raise CapCutError("ffprobe not found. Install FFmpeg (winget install Gyan.FFmpeg) and retry.")
    out = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,codec_name,width,height,duration,pix_fmt:stream_tags=rotate,alpha_mode",
                          "-of", "json", str(p)], capture_output=True, text=True, timeout=60, creationflags=config.NO_WINDOW)
    if out.returncode != 0:
        why = out.stderr.strip().splitlines()[-1] if out.stderr.strip() else ""
        why = why.split(": ", 1)[-1] if str(p) in why or "@" in why else why
        raise CapCutError(f"'{p.name}' isn't a readable video, image or audio file (it may be damaged, still "
                          f"downloading, or not media at all). ffprobe says: {why[:120]}")
    data = json.loads(out.stdout or "{}")
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float(data.get("format", {}).get("duration") or (v or a or {}).get("duration") or 0)
    if v and ext not in AUDIO_EXT:
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        if str((v.get("tags") or {}).get("rotate", "0")) in ("90", "270", "-90"):
            w, h = h, w
        pf = str(v.get("pix_fmt") or "")
        alpha = (pf.startswith(("yuva", "rgba", "bgra", "argb", "abgr", "gbrap", "ya"))
                 or str((v.get("tags") or {}).get("alpha_mode", "0")) == "1")  # VP9 WebM keeps alpha in a side stream
        return {"kind": "video", "width": w, "height": h, "duration": dur, "has_audio": a is not None,
                **({"has_alpha": True} if alpha else {})}
    if a:
        return {"kind": "audio", "duration": dur, "has_audio": True}
    raise CapCutError(f"'{p.name}' has no video or audio stream.")


# ---------------- reading the timeline ----------------
TRACK_PREFIX = {"video": "v", "audio": "a", "text": "t", "effect": "e", "filter": "f", "sticker": "s", "adjust": "j"}


def tracks_of(content: dict, ttype: str) -> list[dict]:
    return [t for t in content.get("tracks", []) if t.get("type") == ttype]


def track_label(content: dict, track: dict) -> str:
    same = tracks_of(content, track["type"])
    return f"{TRACK_PREFIX.get(track['type'], track['type'][:1])}{same.index(track)}"


def material_index(content: dict) -> dict:
    idx = {}
    for kind, items in content.get("materials", {}).items():
        if isinstance(items, list):
            for m in items:
                if isinstance(m, dict) and "id" in m:
                    idx[m["id"]] = (kind, m)
    return idx


def _text_of(mat: dict) -> str:
    raw = mat.get("content")
    try:
        return json.loads(raw).get("text", "") if isinstance(raw, str) else str(raw)
    except ValueError:
        return str(raw)[:80]


def describe_segment(seg: dict, mats: dict) -> dict:
    kind, mat = mats.get(seg.get("material_id"), (None, {}))
    tr = seg.get("target_timerange") or {}
    out = {"id": seg["id"][:8], "start": fmt(tr.get("start", 0)),
           "end": fmt(tr.get("start", 0) + tr.get("duration", 0))}
    if kind == "videos":
        out["media"] = mat.get("material_name") or Path(mat.get("path", "")).name
        out["kind"] = "image" if mat.get("type") == "photo" else "video"
    elif kind == "audios":
        out["media"] = mat.get("name") or Path(mat.get("path", "")).name
        out["kind"] = "audio"
    elif kind == "texts":
        out["text"] = _text_of(mat)[:60]
        out["kind"] = "text"
    elif kind:
        out["kind"] = kind.rstrip("s")
        out["name"] = mat.get("name", "")
    st = seg.get("source_timerange")
    if st and out.get("kind") in ("video", "audio"):
        out["source"] = [fmt(st["start"]), fmt(st["start"] + st["duration"])]
    if seg.get("speed", 1.0) not in (1, 1.0, None):
        out["speed"] = seg["speed"]
    if out.get("kind") in ("video", "audio") and seg.get("volume", 1.0) != 1.0:
        out["volume"] = seg["volume"]
    if seg.get("visible") is False:
        out["hidden"] = True
    return out


def summary(content: dict) -> dict:
    mats = material_index(content)
    cv = content.get("canvas_config", {})
    tracks = []
    for t in content.get("tracks", []):
        segs = sorted(t.get("segments", []), key=lambda s: s["target_timerange"]["start"])
        entry = {"track": track_label(content, t), "type": t["type"], "clips": [describe_segment(s, mats) for s in segs]}
        if t.get("attribute", 0) & 1:
            entry["muted"] = True
        tracks.append(entry)
    from .project import compute_duration
    return {"size": f"{cv.get('width')}x{cv.get('height')}", "fps": content.get("fps"),
            "duration": fmt(compute_duration(content)), "tracks": tracks}


def find_segment(content: dict, ref: str) -> tuple[dict, dict]:
    """ref = full id, an id prefix (>=6 chars) or 'v0:2' (track label : clip index by time)."""
    ref = str(ref).strip()
    if ":" in ref:
        label, i = ref.split(":", 1)
        for t in content.get("tracks", []):
            if track_label(content, t) == label:
                segs = sorted(t["segments"], key=lambda s: s["target_timerange"]["start"])
                try:
                    return t, segs[int(i)]
                except (ValueError, IndexError):
                    raise CapCutError(f"Track {label} has {len(segs)} clips; index {i} is out of range.")
        raise CapCutError(f"No track '{label}'.")
    if len(ref) < 6:
        raise CapCutError(f"Clip id '{ref}' is too short to be safe; use the 8-character id from "
                          "project(action='inspect') or 'v0:2' (track : clip number).")
    hits = [(t, s) for t in content.get("tracks", []) for s in t.get("segments", []) if s["id"].startswith(ref)]
    if not hits:
        raise CapCutError(f"No clip with id '{ref}'. Use project(action='inspect') to list clip ids.")
    if len(hits) > 1:
        raise CapCutError(f"Clip id '{ref}' is ambiguous; give more characters.")
    return hits[0]


# ---------------- building new items with the engine ----------------
def _engine_fragment(build) -> dict:
    """Run build(script) on a throw-away engine draft and return its JSON."""
    script = eng.Script_file(1920, 1080)
    build(script)
    return json.loads(script.dumps())


def _merge(content: dict, frag: dict, track: dict, target: tuple[int, int] | None = None) -> list[str]:
    """Copy the fragment's materials into content and its (single) track's segments into `track`."""
    mats = content.setdefault("materials", {})
    have = {m.get("id") for lst in mats.values() if isinstance(lst, list) for m in lst if isinstance(m, dict)}
    for kind, items in frag.get("materials", {}).items():
        if not isinstance(items, list):
            continue
        dest = mats.setdefault(kind, [])
        for m in items:
            if isinstance(m, dict) and m.get("id") not in have:
                dest.append(m)
    new_ids = []
    ftracks = [t for t in frag.get("tracks", []) if t.get("segments")]
    if not ftracks:
        raise CapCutError("Internal: the engine produced no clip.")
    rindex = _render_index(content, track)
    for seg in ftracks[0]["segments"]:
        seg["render_index"] = rindex
        seg["track_render_index"] = rindex
        if target is not None:
            seg["target_timerange"] = {"start": int(target[0]), "duration": int(target[1])}
        track["segments"].append(seg)
        new_ids.append(seg["id"])
    return new_ids


def _render_index(content: dict, track: dict) -> int:
    for s in track.get("segments", []):
        if "render_index" in s:
            return s["render_index"]
    base = {"video": 0, "audio": 0, "effect": 10000, "filter": 11000, "sticker": 14000, "text": 15000}
    same = tracks_of(content, track["type"])
    return base.get(track["type"], 0) + (same.index(track) if track in same else len(same))


def new_track(content: dict, ttype: str, name: str = "") -> dict:
    t = {"attribute": 0, "flag": 0, "id": uuid.uuid4().hex, "is_default_name": not name, "name": name,
         "segments": [], "type": ttype, "track_color_tag": ""}
    content.setdefault("tracks", []).append(t)
    return t


def pick_track(content: dict, ttype: str, track) -> dict:
    """track: None/0 -> first track of that type (created if missing); int n -> nth; 'new' -> new track."""
    same = tracks_of(content, ttype)
    if isinstance(track, bool):
        raise CapCutError("track must be a number, a label like 'v1', or 'new'.")
    if track in (None, "", 0, "0") and same:
        return same[0]
    if track in (None, "", 0, "0") or str(track).lower() == "new":
        return new_track(content, ttype)
    label = str(track).strip().lower()
    if label[:1].isalpha():
        if label[0] != TRACK_PREFIX.get(ttype, label[0]):
            raise CapCutError(f"Track '{track}' is not a {ttype} track; {ttype} tracks are "
                              f"{TRACK_PREFIX.get(ttype, '?')}0, {TRACK_PREFIX.get(ttype, '?')}1, ... or 'new'.")
        label = label[1:]
    try:
        n = int(label)
        if n < 0:
            raise IndexError
        return same[n]
    except (ValueError, IndexError):
        raise CapCutError(f"No {ttype} track {track}. There are {len(same)}; use track='new' for another one.")


def track_end(track: dict) -> int:
    return max((s["target_timerange"]["start"] + s["target_timerange"]["duration"] for s in track["segments"]), default=0)


def check_free(track: dict, start: int, dur: int, ignore: str | None = None) -> None:
    for s in track["segments"]:
        if s["id"] == ignore:
            continue
        a, d = s["target_timerange"]["start"], s["target_timerange"]["duration"]
        if start < a + d - 1000 and a < start + dur - 1000:  # sub-millisecond touches are not overlaps
            raise CapCutError(
                f"That time ({fmt(start)}-{fmt(start+dur)}s) overlaps clip {s['id'][:8]} ({fmt(a)}-{fmt(a+d)}s) "
                "on this track. Use another track (track='new'), another start, or ripple=true.")


def add_media(content: dict, path: str, *, start=None, track=None, source_in=None, source_out=None,
              duration=None, speed: float = 1.0, volume: float = 1.0) -> dict:
    info = probe(path)
    kind = info["kind"]
    ttype = "audio" if kind == "audio" else "video"
    overlay = bool(info.get("has_alpha")) and track in (None, "") and any(
        t["segments"] for t in tracks_of(content, "video"))
    trk = None if overlay else pick_track(content, ttype, track)  # an overlay's track is chosen once its time is known
    speed = 1.0 if speed is None else float(speed)
    need(0.1 <= speed <= 100, "speed must be between 0.1 and 100.")
    need(volume is None or 0 <= float(volume) <= 10, "volume must be between 0 (silent) and 10 (1 = normal).")
    volume = 1.0 if volume is None else volume
    st = to_us(start)
    need(st is None or st >= 0, "start can't be negative.")
    append = st is None
    st = (track_end(trk) if trk is not None else 0) if st is None else st

    if kind == "image":
        dur = to_us(duration)
        need(dur is None or dur > 0, "duration must be more than 0 seconds.")
        dur = dur or 5 * US
        src = None
        st, dur = (st if append else snap_start(content, st)), snap_len(content, dur)
    else:
        total = int(info["duration"] * US)
        s_in = to_us(source_in) or 0
        s_out = to_us(source_out)
        need(s_in >= 0 and (s_out is None or s_out >= 0), "source_in and source_out can't be negative.")
        need(duration is None or to_us(duration) > 0, "duration must be more than 0 seconds.")
        if s_out is None:
            s_out = s_in + int(to_us(duration) * speed) if duration is not None else total
        s_out = min(s_out, total)
        if s_in >= s_out:
            raise CapCutError(f"source_in ({fmt(s_in)}s) must be before source_out ({fmt(s_out)}s); media is {fmt(total)}s.")
        src = (s_in, s_out - s_in)
        dur = int(round(src[1] / speed))
    st, dur = (st if append else snap_start(content, st)), snap_len(content, dur)
    if trk is None:  # see-through: the first overlay track free then, else a new one above the footage
        for cand in tracks_of(content, "video")[1:]:
            try:
                check_free(cand, st, dur)
                trk = cand
                break
            except CapCutError:
                continue
        trk = trk or new_track(content, "video")
    check_free(trk, st, dur)

    abspath = str(Path(path).resolve())

    def build(script):
        if kind == "audio":
            script.add_track(eng.Track_type.audio, "t")
            mat = eng.Audio_material(path=abspath, duration=info["duration"])
            seg = eng.Audio_segment(mat, eng.trange(st, dur), source_timerange=eng.trange(*src), speed=speed,
                                    volume=float(volume))
        else:
            script.add_track(eng.Track_type.video, "t")
            mat = eng.Video_material("photo" if kind == "image" else "video", path=abspath,
                                     duration=(10800.0 if kind == "image" else info["duration"]),
                                     width=info["width"], height=info["height"])
            kw = {"speed": speed, "volume": float(volume)}
            if src:
                kw["source_timerange"] = eng.trange(*src)
            seg = eng.Video_segment(mat, eng.trange(st, dur), **kw)
        script.add_segment(seg, "t")

    ids = _merge(content, _engine_fragment(build), trk, (st, dur))
    return {"added": ids[0][:8], "kind": kind, "track": track_label(content, trk),
            "start": fmt(st), "end": fmt(st + dur),
            **({"has_alpha": True} if info.get("has_alpha") else {}),
            **({"note": "It has see-through parts, so it went on an overlay track above the footage. If it is "
                        "really opaque, move it with timeline move track='v0', or pass track= next time."}
               if overlay else {})}


NAMED_COLOURS = {"white": "FFFFFF", "black": "000000", "red": "FF0000", "green": "00C853", "blue": "2962FF",
                 "yellow": "FFEB3B", "orange": "FF9800", "purple": "9C27B0", "pink": "FF4081", "gray": "9E9E9E",
                 "grey": "9E9E9E", "cyan": "00E5FF"}


def hex_to_rgb(color: str) -> tuple[float, float, float]:
    c = str(color).strip().lower()
    c = NAMED_COLOURS.get(c, c).lstrip("#").lower()
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6 or any(ch not in "0123456789abcdef" for ch in c):
        raise CapCutError(f"Colour {color!r} must look like #FF0000 (or a basic name: {', '.join(list(NAMED_COLOURS)[:8])}).")
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


def add_text(content: dict, text: str, *, start=None, duration=3, track=None, size: float = 8.0,
             color: str = "#FFFFFF", bold=False, italic=False, underline=False, align: int = 1,
             x: float = 0.0, y: float = 0.0, alpha: float = 1.0, outline_color: str | None = None,
             outline_width: float = 40.0, background_color: str | None = None, background_alpha: float = 1.0,
             shadow: bool = False, font: str | None = None, letter_spacing: int = 0,
             line_spacing: int = 0) -> dict:
    if not text or not str(text).strip():
        raise CapCutError("text is empty.")
    need(0 < float(size) <= 300, "size must be between 0 and 300 (8 is normal, 12-15 is a big title).")
    need(int(align) in (0, 1, 2), "align must be 0 (left), 1 (centre) or 2 (right).")
    need(0 <= float(alpha) <= 1 and 0 <= float(background_alpha) <= 1, "alpha values must be between 0 and 1.")
    trk = pick_track(content, "text", track)
    st = to_us(start)
    need(st is None or st >= 0, "start can't be negative.")
    append = st is None
    st = track_end(trk) if st is None else st
    dur = to_us(duration)
    need(dur is None or dur > 0, "duration must be more than 0 seconds.")
    dur = dur or 3 * US
    st, dur = (st if append else snap_start(content, st)), snap_len(content, dur)
    check_free(trk, st, dur)
    style = eng.Text_style(size=float(size), bold=bool(bold), italic=bool(italic), underline=bool(underline),
                           color=hex_to_rgb(color), alpha=float(alpha), align=int(align),
                           letter_spacing=letter_spacing, line_spacing=line_spacing)
    kw = {"style": style, "clip_settings": eng.Clip_settings(transform_x=float(x), transform_y=float(y))}
    if outline_color:
        kw["border"] = eng.Text_border(color=hex_to_rgb(outline_color), width=float(outline_width))
    if background_color:
        r, g, b = hex_to_rgb(background_color)  # validates, and lets names like 'black' work here too
        kw["background"] = eng.Text_background(color="#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255)),
                                               alpha=float(background_alpha))
    if shadow:
        kw["shadow"] = eng.Text_shadow(has_shadow=True)
    if font:
        try:
            kw["font"] = eng.Font_type.from_name(font)
        except Exception:
            raise CapCutError(f"Unknown font '{font}'. Use catalog(action='search', kind='font').")

    def build(script):
        script.add_track(eng.Track_type.text, "t")
        script.add_segment(eng.Text_segment(text, eng.trange(st, dur), **kw), "t")

    ids = _merge(content, _engine_fragment(build), trk, (st, dur))
    return {"added": ids[0][:8], "kind": "text", "track": track_label(content, trk),
            "start": fmt(st), "end": fmt(st + dur)}
