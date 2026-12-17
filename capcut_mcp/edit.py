"""Editing existing clips directly in CapCut's JSON (works on hand-made projects too)."""
from __future__ import annotations

import copy
import json
import uuid

from .project import CapCutError
from .timeline import (US, need, find_segment, fmt, material_index, snap_len, snap_start, to_us, track_label,
                       check_free, pick_track, probe, tracks_of, add_media)

MEDIA_KINDS = ("videos", "audios")


# ---------------- helpers ----------------
def _tr(seg):
    t = seg["target_timerange"]
    return t["start"], t["duration"]


def _kind(content, seg):
    return material_index(content).get(seg.get("material_id"), (None, {}))[0]


def _materials_list_of(content, mid):
    for kind, items in content.get("materials", {}).items():
        if isinstance(items, list):
            for m in items:
                if isinstance(m, dict) and m.get("id") == mid:
                    return kind, items, m
    return None, None, None


def _clone_extras(content, seg):
    """Give a copied segment its own copies of speed/fade/canvas/... materials, as CapCut does."""
    new_refs = []
    for rid in seg.get("extra_material_refs", []):
        kind, lst, m = _materials_list_of(content, rid)
        if m is None:
            new_refs.append(rid)
            continue
        dup = copy.deepcopy(m)
        dup["id"] = uuid.uuid4().hex
        lst.append(dup)
        new_refs.append(dup["id"])
    seg["extra_material_refs"] = new_refs
    if _kind(content, seg) == "texts":  # text content lives in the main material: copy it too
        kind, lst, m = _materials_list_of(content, seg["material_id"])
        dup = copy.deepcopy(m)
        dup["id"] = uuid.uuid4().hex
        lst.append(dup)
        seg["material_id"] = dup["id"]


def _extra(content, seg, mtype):
    for rid in seg.get("extra_material_refs", []):
        kind, lst, m = _materials_list_of(content, rid)
        if m is not None and (m.get("type") == mtype or kind == mtype):
            return m
    return None


def _set_speed(content, seg, speed: float):
    if not 0.1 <= speed <= 100:
        raise CapCutError("speed must be between 0.1 and 100.")
    seg["speed"] = speed
    m = _extra(content, seg, "speed")
    if m is None:
        m = {"curve_speed": None, "id": uuid.uuid4().hex, "mode": 0, "speed": speed, "type": "speed"}
        content["materials"].setdefault("speeds", []).append(m)
        seg.setdefault("extra_material_refs", []).append(m["id"])
    m["speed"] = speed
    m["mode"] = 0
    m["curve_speed"] = None


def _ripple(track, after_us, delta_us, exclude=None):
    for s in track["segments"]:
        if s is not exclude and s["target_timerange"]["start"] >= after_us:
            s["target_timerange"]["start"] = max(0, s["target_timerange"]["start"] + delta_us)


def _result(content, track, seg, **extra):
    st, d = _tr(seg)
    return {"clip": seg["id"][:8], "track": track_label(content, track), "start": fmt(st), "end": fmt(st + d), **extra}


# ---------------- actions ----------------
def split(content, clip, at) -> dict:
    track, seg = find_segment(content, clip)
    st, d = _tr(seg)
    t = snap_start(content, to_us(at))
    if not st < t < st + d:
        raise CapCutError(f"Split time {fmt(t)}s is not inside clip {seg['id'][:8]} ({fmt(st)}-{fmt(st+d)}s).")
    left = t - st
    right = copy.deepcopy(seg)
    right["id"] = uuid.uuid4().hex
    _clone_extras(content, right)
    seg["target_timerange"]["duration"] = left
    right["target_timerange"] = {"start": t, "duration": st + d - t}
    if seg.get("source_timerange"):
        sp = float(seg.get("speed") or 1.0)
        s0, sd = seg["source_timerange"]["start"], seg["source_timerange"]["duration"]
        cut = int(round(left * sp))
        seg["source_timerange"] = {"start": s0, "duration": cut}
        right["source_timerange"] = {"start": s0 + cut, "duration": max(0, sd - cut)}
    track["segments"].append(right)
    return {"left": seg["id"][:8], "right": right["id"][:8], "at": fmt(t), "track": track_label(content, track)}


def trim(content, clip, head=0, tail=0, ripple=False) -> dict:
    """Cut `head` seconds off the start and `tail` seconds off the end of a clip (timeline seconds)."""
    track, seg = find_segment(content, clip)
    st, d = _tr(seg)
    need((to_us(head) or 0) >= 0 and (to_us(tail) or 0) >= 0, "head and tail are amounts to cut off; they can't be negative.")
    h, tl = snap_len(content, to_us(head) or 0) if head else 0, snap_len(content, to_us(tail) or 0) if tail else 0
    if h + tl >= d:
        raise CapCutError(f"Trimming {fmt(h+tl)}s would remove the whole {fmt(d)}s clip; use delete.")
    sp = float(seg.get("speed") or 1.0)
    if seg.get("source_timerange"):
        seg["source_timerange"]["start"] += int(round(h * sp))
        seg["source_timerange"]["duration"] -= int(round((h + tl) * sp))
    seg["target_timerange"] = {"start": st if ripple else st + h, "duration": d - h - tl}
    if ripple:
        _ripple(track, st + d, -(h + tl), exclude=seg)
    return _result(content, track, seg)


def extend(content, clip, head=0, tail=0) -> dict:
    """Reveal more of the source at the start/end (opposite of trim). Images and text just get longer."""
    track, seg = find_segment(content, clip)
    st, d = _tr(seg)
    h, tl = to_us(head) or 0, to_us(tail) or 0
    need(h >= 0 and tl >= 0, "head and tail are amounts to reveal; they can't be negative.")
    sp = float(seg.get("speed") or 1.0)
    src = seg.get("source_timerange")
    kind, mats = _kind(content, seg), material_index(content)
    if src and kind in MEDIA_KINDS:
        total = mats[seg["material_id"]][1].get("duration") or 0
        if mats[seg["material_id"]][1].get("type") != "photo":
            if src["start"] - h * sp < -1 or src["start"] + src["duration"] + tl * sp > total + 1:
                raise CapCutError(f"Not enough source media: clip uses {fmt(src['start'])}-{fmt(src['start']+src['duration'])}s of {fmt(total)}s.")
            src["start"] -= int(round(h * sp))
            src["duration"] += int(round((h + tl) * sp))
    new_st = max(0, st - h)
    check_free(track, new_st, d + h + tl, ignore=seg["id"])
    seg["target_timerange"] = {"start": new_st, "duration": snap_len(content, d + h + tl)}
    return _result(content, track, seg)


# Material lists the MCP itself writes for clips. Only these are cleaned up, and only entries nothing in the
# project points to any more, so materials CapCut keeps for its own reasons are never touched.
TIDY_KINDS = ("texts", "material_animations", "speeds", "canvases", "sound_channel_mappings", "vocal_separations",
              "placeholder_infos", "audio_fades", "beats", "transitions", "videos", "audios", "effects",
              "video_effects", "audio_effects", "masks", "common_mask", "material_colors", "loudnesses",
              "text_templates")


def prune_unused(content, ids=None) -> int:
    """Remove materials (of TIDY_KINDS) that nothing else in the project mentions. `ids` limits it to those
    candidates (e.g. the refs of clips just deleted); None checks every material of those kinds."""
    mats = content.get("materials", {})
    cands = []
    for kind in TIDY_KINDS:
        for m in mats.get(kind) or []:
            if isinstance(m, dict) and m.get("id") and (ids is None or m["id"] in ids):
                own = json.dumps(m, ensure_ascii=False).count(f'"{m["id"]}"')  # e.g. videos repeat it as material_id
                cands.append((kind, m["id"], own))
    if not cands:
        return 0
    doc = json.dumps(content, ensure_ascii=False)
    gone = {mid for _, mid, own in cands if doc.count(f'"{mid}"') <= own}  # nothing else mentions it
    for kind in {k for k, mid, _ in cands if mid in gone}:
        mats[kind] = [m for m in mats[kind] if not (isinstance(m, dict) and m.get("id") in gone)]
    return len(gone)


def _refs(seg) -> set:
    return {seg.get("material_id"), *seg.get("extra_material_refs", [])} - {None, ""}


def delete(content, clip, ripple=False, _tidy=True) -> dict:
    track, seg = find_segment(content, clip)
    st, d = _tr(seg)
    track["segments"].remove(seg)
    if ripple:
        _ripple(track, st + d, -d)
    if not track["segments"] and len(tracks_of(content, track["type"])) > 1:
        content["tracks"].remove(track)
    out = {"deleted": seg["id"][:8], "rippled": bool(ripple)}
    if _tidy:
        n = prune_unused(content, _refs(seg))
        if n:
            out["cleaned_up"] = n
    return out


def tidy(content) -> dict:
    """Remove entries left in the project file by clips that are gone (texts, animations, speeds...)."""
    n = prune_unused(content)
    return {"cleaned_up": n, "note": "Only entries nothing in the project uses were removed." if n else
            "Nothing to clean up."}


def move(content, clip, start=None, track=None) -> dict:
    src_track, seg = find_segment(content, clip)
    st, d = _tr(seg)
    ttype = src_track["type"]
    dest = src_track if track in (None, "") else pick_track(content, ttype, track)
    new_st = snap_start(content, to_us(start)) if start is not None else st
    check_free(dest, new_st, d, ignore=seg["id"])
    seg["target_timerange"]["start"] = new_st
    if dest is not src_track:
        src_track["segments"].remove(seg)
        dest["segments"].append(seg)
        rid = next((s.get("render_index") for s in dest["segments"] if s is not seg), None)
        if rid is not None:
            seg["render_index"] = seg["track_render_index"] = rid
        if not src_track["segments"] and len(tracks_of(content, ttype)) > 1:
            content["tracks"].remove(src_track)
    return _result(content, dest, seg)


def duplicate(content, clip, start=None, track=None) -> dict:
    src_track, seg = find_segment(content, clip)
    st, d = _tr(seg)
    dup = copy.deepcopy(seg)
    dup["id"] = uuid.uuid4().hex
    _clone_extras(content, dup)
    dest = src_track if track in (None, "") else pick_track(content, src_track["type"], track)
    if start is None:
        new_st = max((s["target_timerange"]["start"] + s["target_timerange"]["duration"] for s in dest["segments"]), default=0)
    else:
        new_st = snap_start(content, to_us(start))
    check_free(dest, new_st, d)
    dup["target_timerange"] = {"start": new_st, "duration": d}
    dest["segments"].append(dup)
    return _result(content, dest, dup, source_clip=seg["id"][:8])


def close_gaps(content, track=None, from_time=0) -> dict:
    trks = [t for t in content.get("tracks", []) if track in (None, "") or track_label(content, t) == str(track)]
    if not trks:
        raise CapCutError(f"No track '{track}'.")
    moved = 0
    for t in trks:
        cursor = to_us(from_time) or 0
        for s in sorted(t["segments"], key=lambda s: s["target_timerange"]["start"]):
            if s["target_timerange"]["start"] < cursor:
                cursor = s["target_timerange"]["start"] + s["target_timerange"]["duration"]
                continue
            if s["target_timerange"]["start"] != cursor:
                s["target_timerange"]["start"] = cursor
                moved += 1
            cursor += s["target_timerange"]["duration"]
    return {"clips_moved": moved, "tracks": [track_label(content, t) for t in trks]}


def set_props(content, clip, *, speed=None, volume=None, x=None, y=None, scale=None, scale_x=None,
              scale_y=None, rotation=None, opacity=None, flip_h=None, flip_v=None, visible=None,
              keep_length=False) -> dict:
    track, seg = find_segment(content, clip)
    changed = []
    need(speed is None or 0.1 <= float(speed) <= 100, "speed must be between 0.1 and 100.")
    if speed is not None:
        mat = material_index(content).get(seg.get("material_id"), (None, {}))
        need(mat[0] in MEDIA_KINDS and (mat[1] or {}).get("type") != "photo",
             "Images and text have no playback speed; change their length with extend or trim instead.")
    need(volume is None or 0 <= float(volume) <= 10, "volume must be between 0 (silent) and 10 (1 = normal).")
    need(opacity is None or 0 <= float(opacity) <= 1, "opacity must be between 0 (invisible) and 1.")
    for nm, v in (("scale", scale), ("scale_x", scale_x), ("scale_y", scale_y)):
        need(v is None or 0 < float(v) <= 50, f"{nm} must be more than 0 (1 = normal size) and at most 50.")
    if speed is not None:
        old = float(seg.get("speed") or 1.0)
        _set_speed(content, seg, float(speed))
        if seg.get("source_timerange") and not keep_length:
            seg["target_timerange"]["duration"] = snap_len(content, int(round(seg["source_timerange"]["duration"] / float(speed))))
        elif seg.get("source_timerange"):
            seg["source_timerange"]["duration"] = int(round(seg["target_timerange"]["duration"] * float(speed)))
        check_free(track, *_tr(seg), ignore=seg["id"])
        changed.append(f"speed {old}->{speed}")
    if volume is not None:
        seg["volume"] = float(volume)
        if float(volume) > 0:
            seg["last_nonzero_volume"] = float(volume)
        changed.append("volume")
    clip_s = seg.setdefault("clip", {"alpha": 1.0, "flip": {"horizontal": False, "vertical": False}, "rotation": 0.0,
                                      "scale": {"x": 1.0, "y": 1.0}, "transform": {"x": 0.0, "y": 0.0}})
    if x is not None:
        clip_s.setdefault("transform", {})["x"] = float(x); changed.append("x")
    if y is not None:
        clip_s.setdefault("transform", {})["y"] = float(y); changed.append("y")
    if scale is not None:
        clip_s["scale"] = {"x": float(scale), "y": float(scale)}; changed.append("scale")
    if scale_x is not None:
        clip_s.setdefault("scale", {})["x"] = float(scale_x); changed.append("scale_x")
    if scale_y is not None:
        clip_s.setdefault("scale", {})["y"] = float(scale_y); changed.append("scale_y")
    if rotation is not None:
        clip_s["rotation"] = float(rotation); changed.append("rotation")
    if opacity is not None:
        clip_s["alpha"] = max(0.0, min(1.0, float(opacity))); changed.append("opacity")
    if flip_h is not None:
        clip_s.setdefault("flip", {})["horizontal"] = bool(flip_h); changed.append("flip_h")
    if flip_v is not None:
        clip_s.setdefault("flip", {})["vertical"] = bool(flip_v); changed.append("flip_v")
    if visible is not None:
        seg["visible"] = bool(visible); changed.append("visible")
    if not changed:
        raise CapCutError("Nothing to set. Give speed, volume, x, y, scale, rotation, opacity, flip_h, flip_v or visible.")
    return _result(content, track, seg, changed=changed)


def fade(content, clip, fade_in=0, fade_out=0) -> dict:
    """Audio fade in/out on an audio clip or a video clip's own sound."""
    track, seg = find_segment(content, clip)
    if _kind(content, seg) not in MEDIA_KINDS:
        raise CapCutError("Fades apply to audio or video clips. For text/visual fades use an animation.")
    fi, fo = to_us(fade_in) or 0, to_us(fade_out) or 0
    need(fi >= 0 and fo >= 0, "fade lengths can't be negative.")
    if fi + fo > seg["target_timerange"]["duration"]:
        raise CapCutError("fade_in + fade_out is longer than the clip.")
    m = _extra(content, seg, "audio_fade")
    if m is None:
        m = {"id": uuid.uuid4().hex, "fade_type": 0, "type": "audio_fade"}
        content["materials"].setdefault("audio_fades", []).append(m)
        seg.setdefault("extra_material_refs", []).append(m["id"])
    m["fade_in_duration"], m["fade_out_duration"] = fi, fo
    return _result(content, track, seg, fade_in=fmt(fi), fade_out=fmt(fo))


def replace_media(content, clip, path) -> dict:
    """Swap the file behind a clip, keeping its position, length, speed and effects."""
    track, seg = find_segment(content, clip)
    kind, lst, old = _materials_list_of(content, seg["material_id"])
    if kind not in MEDIA_KINDS:
        raise CapCutError("replace_media works on video, image and audio clips. For text use replace_text.")
    info = probe(path)
    if (kind == "audios") != (info["kind"] == "audio"):
        raise CapCutError(f"Cannot put a {info['kind']} file in a {'audio' if kind=='audios' else 'video'} clip.")
    # build the new material with the engine on a scratch timeline, then take only the material
    scratch = {"fps": content.get("fps", 30), "tracks": [], "materials": {}}
    add_media(scratch, path)
    new_mat = next(m for m in scratch["materials"][kind] if m.get("path"))
    src = seg.get("source_timerange")
    if src and info["kind"] != "image":
        total = int(info["duration"] * US)
        if src["start"] + src["duration"] > total + 1000:
            raise CapCutError(f"New media is {fmt(total)}s; the clip uses up to {fmt(src['start']+src['duration'])}s of source.")
    lst.append(new_mat)
    seg["material_id"] = new_mat["id"]
    return _result(content, track, seg, media=new_mat.get("material_name") or new_mat.get("name"))


def replace_text(content, clip, text) -> dict:
    track, seg = find_segment(content, clip)
    kind, lst, m = _materials_list_of(content, seg["material_id"])
    if kind != "texts":
        raise CapCutError("replace_text works on text clips.")
    data = json.loads(m["content"]) if isinstance(m.get("content"), str) else {}
    old_len = len(data.get("text", ""))
    data["text"] = text
    for st in data.get("styles", []):  # stretch style ranges that covered the old text end
        r = st.get("range", [0, old_len])
        if r[1] >= old_len:
            r[1] = len(text)
        r[0] = min(r[0], len(text))
    m["content"] = json.dumps(data, ensure_ascii=False)
    if "words" in m:
        m["words"] = {"end_time": [], "start_time": [], "text": []}
    return _result(content, track, seg, text=text[:60])


def track_op(content, track, *, mute=None, hide=None) -> dict:
    trks = [t for t in content.get("tracks", []) if track_label(content, t) == str(track)]
    if not trks:
        raise CapCutError(f"No track '{track}'.")
    t = trks[0]
    if mute is not None:
        t["attribute"] = (t.get("attribute", 0) | 1) if mute else (t.get("attribute", 0) & ~1)
    if hide is not None:
        for s in t["segments"]:
            s["visible"] = not hide
    return {"track": track, "muted": bool(t.get("attribute", 0) & 1)}
