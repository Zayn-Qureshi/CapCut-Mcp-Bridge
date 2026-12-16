"""Editing styles: learn the measurable habits of reference edits (CapCut projects or finished videos) into a
named profile: pacing, speed changes, camera moves, text/caption look, transitions, looks and sound.

A profile is reference data for whoever edits next (an AI or a person): it describes what the references do,
with suggested settings. Nothing is applied automatically, except that captions can use a profile's caption
look when asked (captions style='<profile name>').
"""
from __future__ import annotations

import json
import re
import statistics as st
import subprocess
import time
from collections import Counter
from pathlib import Path

from . import config
from . import timeline as tl
from .project import WINDOWS_RESERVED, CapCutError, Project
from .timeline import US, need

STYLES_DIR = config.DATA_DIR / "styles"
NAME_RE = re.compile(r"[\w][\w .\-]{0,59}")


def _q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 3)


def _pacing(shots: list[float], total: float) -> dict:
    if not shots:
        return {"shots": 0}
    return {"shots": len(shots), "median_shot_s": _q(shots, 0.5), "short_shot_s": _q(shots, 0.25),
            "long_shot_s": _q(shots, 0.75), "cuts_per_minute": round(60 * max(len(shots) - 1, 0) / total, 1)
            if total > 0 else None, "length_s": round(total, 2)}


def _hex(rgb) -> str:
    try:
        return "#%02X%02X%02X" % tuple(max(0, min(255, round(float(c) * 255))) for c in rgb[:3])
    except (TypeError, ValueError):
        return "#FFFFFF"


def _font_name(m: dict, style: dict) -> str | None:
    for k in ("font_title", "font_name"):
        if m.get(k) and str(m[k]).strip().lower() not in ("none", "system", "default"):
            return str(m[k]).replace("-", "_").replace(" ", "_")
    p = (style.get("font") or {}).get("path") or m.get("font_path") or ""
    return Path(p).stem.replace("-", "_").replace(" ", "_") or None


def _nearest_ratio(w: float, h: float) -> str | None:
    if not (w and h):
        return None
    rr = w / h
    return min(("16:9", 16 / 9), ("9:16", 9 / 16), ("1:1", 1.0), ("4:5", 0.8), ("4:3", 4 / 3), ("21:9", 21 / 9),
               key=lambda x: abs(x[1] - rr))[0]


def _ratio_of(canvas: dict) -> str | None:
    """CapCut writes 'original' for many projects: use the canvas size then."""
    r = canvas.get("ratio")
    return r if r and ":" in str(r) else _nearest_ratio(canvas.get("width") or 0, canvas.get("height") or 0)


# ----------------------------------------------------------------------------- from a CapCut project

def from_project(name: str) -> dict:
    c = Project.open(name).load()
    mats = tl.material_index(c)
    tracks = c.get("tracks", [])
    total = (c.get("duration") or 0) / US
    vids = [t for t in tracks if t["type"] == "video"]
    def real_clips(t):
        return sum(1 for s in t["segments"] if (mats.get(s.get("material_id"), (None, {}))[1] or {}).get("type") != "photo")
    main_t = max(vids, key=real_clips) if vids else None
    main = sorted(main_t["segments"], key=lambda s: s["target_timerange"]["start"]) if main_t else []
    shots = [s["target_timerange"]["duration"] / US for s in main]
    speeds = [float(s.get("speed") or 1.0) for s in main]
    # camera moves: clips with scale keyframes, how far they zoom and how long a move takes
    zoom_clips, max_scales, move_lens = 0, [], []
    for s in main:
        for l in s.get("common_keyframes", []):
            if l.get("property_type") != "KFTypeScaleX":
                continue
            ks = sorted(l.get("keyframe_list", []), key=lambda k: k["time_offset"])
            vals = [k["values"][0] for k in ks]
            if len(ks) >= 2 and max(vals) - min(vals) > 0.02:
                zoom_clips += 1
                max_scales.append(max(vals))
                spd = float(s.get("speed") or 1.0)
                run = []  # stretches where the scale changes = one move
                for a, b in zip(ks, ks[1:]):
                    if abs(b["values"][0] - a["values"][0]) > 0.005:
                        run.append((b["time_offset"] - a["time_offset"]) / spd / US)
                    elif run:
                        move_lens.append(sum(run)); run = []
                if run:
                    move_lens.append(sum(run))
        cs = (s.get("clip") or {}).get("scale") or {}
        if not s.get("common_keyframes") and abs(float(cs.get("x", 1)) - 1) > 0.02:
            max_scales.append(float(cs.get("x", 1)))
    # transitions, looks
    trans = Counter()
    for s in main:
        for r in s.get("extra_material_refs", []):
            k, m = mats.get(r, (None, None))
            if k == "transitions":
                trans[(m.get("name"), round((m.get("duration") or 0) / US, 2))] += 1
    looks = Counter(m.get("name") for k in ("effects", "video_effects", "filters")
                    for m in c["materials"].get(k, []) if isinstance(m, dict) and m.get("name"))
    # text: every text clip's look
    texts = []
    for t in tracks:
        if t["type"] != "text":
            continue
        for s in t["segments"]:
            k, m = mats.get(s.get("material_id"), (None, None))
            if k != "texts" or not m:
                continue
            try:
                body = json.loads(m.get("content") or "{}")
            except ValueError:
                continue
            txt = body.get("text") or ""
            sty = (body.get("styles") or [{}])[0]
            fill = (((sty.get("fill") or {}).get("content") or {}).get("solid") or {}).get("color")
            anims = []
            for r in s.get("extra_material_refs", []):
                ak, am = mats.get(r, (None, None))
                if ak == "material_animations":
                    anims += [a.get("name") for a in am.get("animations", []) if a.get("type") == "in"]
            texts.append({"text": txt, "words": len(txt.split()), "size": sty.get("size") or m.get("font_size"),
                          "color": _hex(fill) if fill else None, "font": _font_name(m, sty),
                          "upper": txt.isupper(), "y": ((s.get("clip") or {}).get("transform") or {}).get("y", 0),
                          "outline": bool(sty.get("strokes")),
                          "box": float(m.get("background_alpha") or 0) > 0 and bool(m.get("background_color")),
                          "shadow": bool(m.get("has_shadow")), "anim": anims[0] if anims else None,
                          "dur": s["target_timerange"]["duration"] / US})
    audio_tracks = [t for t in tracks if t["type"] == "audio"]
    return {"kind": "project", "name": Project.open(name).name, "length_s": round(total, 2),
            "ratio": _ratio_of(c.get("canvas_config") or {}), "shots": shots, "speeds": speeds,
            "zoom_clips": zoom_clips, "max_scales": max_scales, "move_lens": move_lens, "transitions": trans,
            "looks": looks, "texts": texts, "audio_tracks": len(audio_tracks),
            "audio_clips": sum(len(t["segments"]) for t in audio_tracks)}


# ----------------------------------------------------------------------------- from a video file

def from_video(path: str, threshold: float = 0.05, sheet: bool = True) -> dict:
    info = tl.probe(path)
    need(info["kind"] == "video", f"{Path(path).name} is not a video; give videos or CapCut project names.")
    ff = config.find_tool("ffmpeg")
    need(ff is not None, "Learning from videos needs ffmpeg. Install it with 'winget install Gyan.FFmpeg' and restart.")
    dur = float(info.get("duration") or 0)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # score every frame, then call a frame a cut when it spikes: at least `threshold` and 3x its neighbours.
    # (A fixed high threshold misses cuts inside screen recordings, where shots share the same background.)
    r = subprocess.run([ff, "-hide_banner", "-nostdin", "-i", path, "-an", "-vf",
                        "scale=320:-2,select='gte(scene,0)',metadata=print:key=lavfi.scene_score", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=3600, creationflags=flags)
    rows = [(float(t), float(v)) for t, v in
            re.findall(r"pts_time:([\d.]+)[^\n]*\n[^\n]*lavfi\.scene_score=([\d.]+)", r.stderr)]
    sc = [v for _, v in rows]
    cuts = []
    for i, (t, v) in enumerate(rows):
        nb = sc[max(0, i - 3):i] + sc[i + 1:i + 4]
        if v >= threshold and v >= 3 * max(nb or [0]) and 0.2 < t < dur - 0.2 and (not cuts or t - cuts[-1] > 0.2):
            cuts.append(t)
    bounds = [0.0] + cuts + [dur]
    shots = [round(b - a, 3) for a, b in zip(bounds, bounds[1:]) if b - a > 0.05]
    loud = None
    if info.get("has_audio"):
        a = subprocess.run([ff, "-hide_banner", "-nostdin", "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=3600, creationflags=flags)
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", a.stderr)
        loud = float(m[-1]) if m else None
    sheet_path = None
    if sheet and dur > 0:
        out = config.DATA_DIR / "styles" / "sheets"
        out.mkdir(parents=True, exist_ok=True)
        sheet_path = out / f"{re.sub(r'[^A-Za-z0-9]+', '-', Path(path).stem)[:40]}-{int(time.time())}.jpg"
        step = max(dur / 16, 0.1)
        subprocess.run([ff, "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", path, "-vf",
                        f"fps=1/{step:.3f},scale=320:-2,tile=4x4:padding=4", "-frames:v", "1", "-q:v", "4",
                        str(sheet_path)], capture_output=True, timeout=600, creationflags=flags)
        sheet_path = str(sheet_path) if sheet_path.exists() else None
    ratio = _nearest_ratio(info.get("width") or 0, info.get("height") or 0)
    return {"kind": "video", "name": Path(path).name, "cuts_found": len(cuts), "length_s": round(dur, 2), "ratio": ratio, "shots": shots,
            "loudness_lufs": loud, "has_audio": bool(info.get("has_audio")), "sheet": sheet_path}


# ----------------------------------------------------------------------------- profile

def _summarise(name: str, srcs: list[dict]) -> dict:
    shots = [x for s in srcs for x in s["shots"]]
    total = sum(s["length_s"] for s in srcs)
    prof: dict = {"name": name, "learned": time.strftime("%Y-%m-%d %H:%M"),
                  "sources": [{k: s.get(k) for k in ("kind", "name", "length_s", "ratio", "sheet") if s.get(k)}
                              for s in srcs],
                  "format": {"ratio": Counter(s["ratio"] for s in srcs if s.get("ratio")).most_common(1)[0][0]
                             if any(s.get("ratio") for s in srcs) else None,
                             "typical_length_s": _q([s["length_s"] for s in srcs], 0.5)},
                  "pacing": _pacing(shots, total)}
    projs = [s for s in srcs if s["kind"] == "project"]
    if projs:
        speeds = [x for s in projs for x in s["speeds"]]
        n_clips = len(speeds) or 1
        prof["speed"] = {"share_sped_up": round(sum(x > 1.05 for x in speeds) / n_clips, 2),
                         "typical_fast_speed": _q([x for x in speeds if x > 1.05], 0.5)}
        ms, ml = [x for s in projs for x in s["max_scales"]], [x for s in projs for x in s["move_lens"]]
        prof["motion"] = {"share_clips_with_moves": round(sum(s["zoom_clips"] for s in projs) / n_clips, 2),
                          "typical_zoom": _q(ms, 0.5), "strongest_zoom": round(max(ms), 2) if ms else None,
                          "typical_move_s": _q(ml, 0.5)}
        tr = Counter()
        for s in projs:
            tr.update(s["transitions"])
        cuts = max(sum(len(s["shots"]) - 1 for s in projs), 1)
        by_name: dict = {}
        for (n, d), c_ in tr.items():
            e = by_name.setdefault(n, [0, 0.0])
            e[0] += c_; e[1] += d * c_
        prof["transitions"] = {"share_of_cuts": round(sum(tr.values()) / cuts, 2),
                               "used": [{"name": n, "duration_s": round(tot / c_, 2), "times": c_}
                                        for n, (c_, tot) in sorted(by_name.items(), key=lambda x: -x[1][0])[:5]]}
        looks = Counter()
        for s in projs:
            looks.update(s["looks"])
        prof["looks"] = [n for n, _ in looks.most_common(5)]
        texts = [t for s in projs for t in s["texts"]]
        if texts:
            # short, frequent, low-on-screen text = captions; the rest = titles/labels
            caps = [t for t in texts if t["words"] <= 8 and (t["y"] or 0) < -0.3 and t["dur"] < 4]
            other = [t for t in texts if t not in caps]
            prof["text"] = {"clips": len(texts), "per_minute": round(60 * len(texts) / total, 1) if total else None,
                            "fonts": [f for f, _ in Counter(t["font"] for t in texts if t["font"]).most_common(3)]}
            if len(caps) >= 3:
                prof["captions"] = _look(caps, with_words=True)
            if other:
                prof["titles"] = _look(other, with_words=False)
        prof["audio"] = {"tracks": round(st.mean([s["audio_tracks"] for s in projs]), 1),
                         "clips": sum(s["audio_clips"] for s in projs)}
    vids = [s for s in srcs if s["kind"] == "video"]
    if vids:
        lufs = [s["loudness_lufs"] for s in vids if s.get("loudness_lufs") is not None]
        prof.setdefault("audio", {})["loudness_lufs"] = round(st.median(lufs), 1) if lufs else None
        prof["contact_sheets"] = [s["sheet"] for s in vids if s.get("sheet")]
        if not projs:
            prof["pacing"]["note"] = ("Estimated from detected cuts. Cuts between similar-looking shots (e.g. inside a "
                                      "screen recording) can be missed; the CapCut project of a video gives exact pacing.")
        prof["look_note"] = ("Videos give pacing and loudness only; look at the contact sheets for fonts, colours, "
                             "framing and grade, and add what you see with style(action='note').")
    prof["notes"] = []
    return prof


def _look(ts: list[dict], with_words: bool) -> dict:
    sizes = [float(t["size"]) for t in ts if t.get("size")]
    ys = [float(t["y"]) for t in ts if t.get("y") is not None]
    cols = Counter(t["color"] for t in ts if t["color"])
    ranked = [c for c, _ in cols.most_common(4)]
    n = sum(cols.values()) or 1
    if len(ranked) >= 2 and cols[ranked[1]] / n >= 0.25:
        # two common colours: the plainer one (white/grey/black) is the base, the colourful one the highlight -
        # even when so many words were highlighted that the highlight colour is the most common
        def sat(h):
            r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
            return max(r, g, b) - min(r, g, b)
        a, b = ranked[0], ranked[1]
        if sat(b) < sat(a):
            ranked[0], ranked[1] = b, a
    out = {"font": Counter(t["font"] for t in ts if t["font"]).most_common(1)[0][0] if any(t["font"] for t in ts) else None,
           "size": _q(sizes, 0.5), "color": ranked[0] if ranked else None, "accent_colors": ranked[1:3],
           "color_shares": {c: round(cols[c] / n, 2) for c in ranked},
           "uppercase": sum(t["upper"] for t in ts) / len(ts) > 0.6, "y": _q(ys, 0.5),
           "outline": sum(t["outline"] for t in ts) / len(ts) > 0.5, "box": sum(t["box"] for t in ts) / len(ts) > 0.5,
           "shadow": sum(t["shadow"] for t in ts) / len(ts) > 0.5,
           "animation": Counter(t["anim"] for t in ts if t["anim"]).most_common(1)[0][0] if any(t["anim"] for t in ts) else None,
           "count": len(ts)}
    if with_words:
        out["words_per_caption"] = int(round(_q([t["words"] for t in ts], 0.5) or 3))
        out["typical_duration_s"] = _q([t["dur"] for t in ts], 0.5)
    return out


def _path(name: str) -> Path:
    n = str(name or "").strip()
    need(bool(NAME_RE.fullmatch(n)), "Style names are 1-60 letters, numbers, spaces, dots or dashes.")
    need(n.split(".")[0].strip().lower() not in WINDOWS_RESERVED and not n.endswith("."),
         f"'{n}' can't be used as a name on Windows; pick another.")
    return STYLES_DIR / f"{n.lower()}.json"


def learn(name: str, projects=None, videos=None, threshold: float = 0.05, sheets: bool = True) -> dict:
    p = _path(name)
    projects = [projects] if isinstance(projects, str) else (projects or [])
    videos = [videos] if isinstance(videos, str) else (videos or [])
    need(bool(projects or videos), "Give projects=['My project', ...] and/or videos=['C:\\\\...\\\\ref.mp4', ...].")
    need(len(projects) + len(videos) <= 20, "Learn from at most 20 references at a time.")
    need(0.01 <= float(threshold) <= 0.9, "threshold must be between 0.01 and 0.9 (lower finds more cuts).")
    srcs = [from_project(n) for n in projects] + [from_video(v, float(threshold), bool(sheets)) for v in videos]
    prof = _summarise(str(name).strip(), srcs)
    replaced = p.exists()
    STYLES_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**prof, **({"replaced": True} if replaced else {})}


def load(name: str) -> dict:
    p = _path(name)
    if not p.exists():
        have = [x["name"] for x in listing()["styles"]]
        raise CapCutError(f"No style '{name}'." + (f" Styles: {', '.join(have)}" if have else " None learned yet."))
    return json.loads(p.read_text(encoding="utf-8"))


def listing() -> dict:
    out = []
    for p in sorted(STYLES_DIR.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({"name": d["name"], "learned": d.get("learned"), "sources": len(d.get("sources", [])),
                        "median_shot_s": (d.get("pacing") or {}).get("median_shot_s"),
                        "has_captions": "captions" in d})
        except (ValueError, KeyError, OSError):
            continue
    return {"styles": out}


def note(name: str, text: str) -> dict:
    d = load(name)
    need(bool(text and str(text).strip()), "Give the note text, e.g. 'warm grade, lots of whip pans'.")
    d.setdefault("notes", []).append(str(text).strip()[:500])
    _path(name).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"style": d["name"], "notes": d["notes"]}


def remove(name: str) -> dict:
    p = _path(name)
    need(p.exists(), f"No style '{name}'.")
    p.unlink()
    return {"removed": name}


def caption_settings(name: str) -> dict | None:
    """A learned profile's caption look as captions settings, or None if the name isn't a learned style."""
    p = _path(name) if NAME_RE.fullmatch(str(name or "").strip()) else None
    if not p or not p.exists():
        return None
    c = json.loads(p.read_text(encoding="utf-8")).get("captions")
    if not c:
        raise CapCutError(f"Style '{name}' has no captions to copy (its references had none).")
    out = {"size": c.get("size") or 8, "color": c.get("color") or "#FFFFFF", "uppercase": bool(c.get("uppercase")),
           "y": c.get("y") if c.get("y") is not None else -0.7, "words_per_caption": c.get("words_per_caption") or 3,
           "max_chars": max(12, 7 * (c.get("words_per_caption") or 3)), "shadow": bool(c.get("shadow")),
           "highlight_color": (c.get("accent_colors") or ["#FFE600"])[0], "animation": c.get("animation"),
           "animation_duration": 0.15}
    if c.get("font"):
        out["font"] = c["font"]
    if c.get("outline"):
        out.update(outline_color="#000000", outline_width=40)
    if c.get("box"):
        out.update(background_color="#000000", background_alpha=0.55)
    return out
