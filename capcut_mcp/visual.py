"""Looks and motion: transitions, animations, effects, filters, masks, background, keyframes, voice effects.

Each item is built on a throw-away engine clip of the same kind and length, then its materials
and references are grafted onto the real clip in CapCut's JSON. An item of the same sort that the
clip already has is replaced (one transition, one mask, one filter, one intro...), except effects,
which stack.
"""
from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path

from . import catalog as cat
from . import learn as lrn
from .project import CapCutError
from .timeline import (US, eng, find_segment, fmt, material_index, pick_track, snap_len, snap_start, to_us,
                       track_label, check_free, _engine_fragment, _merge)

# ---------------- helpers ----------------
KF_PROPS = {
    "x": "position_x", "y": "position_y", "rotation": "rotation", "scale": "uniform_scale",
    "scale_x": "scale_x", "scale_y": "scale_y", "opacity": "alpha", "saturation": "saturation",
    "contrast": "contrast", "brightness": "brightness", "volume": "volume",
}
KF_PROP_TYPE = {k: eng.Keyframe_property[v].value for k, v in KF_PROPS.items()}
KF_PROP_TYPE["scale"] = eng.Keyframe_property.scale_x.value  # engine stores uniform scale as scale_x


def _seg_kind(content, seg):
    kind, mat = material_index(content).get(seg.get("material_id"), (None, {}))
    if kind == "videos":
        return ("image" if mat.get("type") == "photo" else "video"), mat
    if kind == "audios":
        return "audio", mat
    if kind == "texts":
        return "text", mat
    return kind or "unknown", mat


def _canvas(content):
    cv = content.get("canvas_config", {})
    return int(cv.get("width") or 1920), int(cv.get("height") or 1080)


def _standin(content, seg, kind, mat):
    """An engine segment shaped like the real one (same type and length)."""
    dur = seg["target_timerange"]["duration"]
    tr = eng.trange(0, dur)
    if kind in ("video", "image"):
        m = eng.Video_material("photo" if kind == "image" else "video", path=mat.get("path") or "standin.mp4",
                               duration=max(dur / US, (mat.get("duration") or 0) / US, 1.0),
                               width=mat.get("width") or 1920, height=mat.get("height") or 1080)
        return eng.Video_segment(m, tr), eng.Track_type.video
    if kind == "audio":
        m = eng.Audio_material(path=__file__, duration=max(dur / US, 1.0))
        return eng.Audio_segment(m, tr), eng.Track_type.audio
    if kind == "text":
        return eng.Text_segment("x", tr), eng.Track_type.text
    raise CapCutError(f"This works on video, image, audio or text clips, not '{kind}'.")


def _materials_by_id(materials: dict) -> dict:
    out = {}
    for k, lst in materials.items():
        if isinstance(lst, list):
            for m in lst:
                if isinstance(m, dict) and "id" in m:
                    out[m["id"]] = (k, m)
    return out


def _drop_ref(content, seg, rid):
    seg["extra_material_refs"] = [r for r in seg.get("extra_material_refs", []) if r != rid]
    still_used = any(rid in s.get("extra_material_refs", []) for t in content["tracks"] for s in t["segments"])
    if not still_used:
        for lst in content["materials"].values():
            if isinstance(lst, list):
                lst[:] = [m for m in lst if not (isinstance(m, dict) and m.get("id") == rid)]


def _refs_of(content, seg, list_name, pred=None):
    idx = _materials_by_id(content["materials"])
    return [(r, idx[r][1]) for r in seg.get("extra_material_refs", [])
            if r in idx and idx[r][0] == list_name and (pred is None or pred(idx[r][1]))]


def _graft(content, seg, apply, replace=(), mask_target=False):
    """Run apply(engine_segment, script) on a stand-in clip and copy what it added onto `seg`.
    `replace`: material list names whose existing refs on `seg` are removed first."""
    kind, mat = _seg_kind(content, seg)
    w, h = _canvas(content)
    script = eng.Script_file(w, h)
    standin, ttype = _standin(content, seg, kind, mat)
    base_refs = set(standin.extra_material_refs)
    apply(standin, script)
    script.add_track(ttype, "t")
    script.add_segment(standin, "t")
    frag = json.loads(script.dumps())
    fseg = next(s for t in frag["tracks"] for s in t["segments"])
    fmats = _materials_by_id(frag["materials"])
    added = []
    for r in fseg.get("extra_material_refs", []):
        if r in base_refs or r not in fmats:
            continue
        list_name, m = fmats[r]
        if list_name == "speeds":
            continue
        if list_name in replace:
            for old, _ in _refs_of(content, seg, list_name):
                _drop_ref(content, seg, old)
        content["materials"].setdefault(list_name, []).append(m)
        seg.setdefault("extra_material_refs", []).append(r)
        added.append((list_name, m))
    if fseg.get("common_keyframes"):
        _merge_keyframes(seg, fseg["common_keyframes"])
    if "uniform_scale" in fseg and fseg["uniform_scale"] != {"on": True, "value": 1.0}:
        seg["uniform_scale"] = fseg["uniform_scale"]
    return added, kind


def _merge_keyframes(seg, new_lists):
    lists = seg.setdefault("common_keyframes", [])
    for nl in new_lists:
        cur = next((l for l in lists if l.get("property_type") == nl.get("property_type")), None)
        if cur is None:
            lists.append(nl)
            continue
        by_t = {k["time_offset"]: k for k in cur["keyframe_list"]}
        for k in nl["keyframe_list"]:
            by_t[k["time_offset"]] = k
        cur["keyframe_list"] = [by_t[t] for t in sorted(by_t)]


def _result(content, seg, **extra):
    st, d = seg["target_timerange"]["start"], seg["target_timerange"]["duration"]
    return {"clip": seg["id"][:8], "start": fmt(st), "end": fmt(st + d), **extra}


def _resolve(kinds, name):
    """Try catalog kinds in order; return (enum member, entry)."""
    errors = []
    for k in kinds:
        try:
            return cat.resolve(k, name)
        except ValueError as e:
            errors.append(str(e))
    raise CapCutError(errors[0])


def _learned(kind, name):
    try:
        it = lrn.get(name)
    except CapCutError:
        return None
    return it if it["kind"] == kind else None


def _learned_range(content, it, list_name, ttype, start, duration, track, build_any, value=None) -> dict:
    """Whole-frame item from a learned material: build a placeholder with the engine, then swap in the material."""
    res = _track_item(content, ttype, start, duration, track, build_any, {"name": it["name"], "pro": False})
    seg = next(sg for t in content["tracks"] for sg in t["segments"] if sg["id"].startswith(res["added"]))
    mat = next(m for m in content["materials"][list_name] if m["id"] == seg["material_id"])
    learned_mat = next(m for ln, m in it["materials"] if ln == list_name)
    keep_id = mat["id"]
    mat.clear()
    mat.update(copy.deepcopy(learned_mat))
    mat["id"] = keep_id
    if value is not None:
        mat["value"] = value
    res["source"] = "learned"
    return res


def _params(entry, params):
    """params: list of numbers, or {name: value}. Values 0-100 as in CapCut."""
    if params is None:
        return None
    if isinstance(params, dict):
        names = entry.get("params") or []
        unknown = [k for k in params if k not in names]
        if unknown:
            raise CapCutError(f"{entry['name']} has params {names or 'none'}; unknown: {unknown}")
        return [params.get(n) for n in names]
    return list(params)


# ---------------- actions ----------------
def transition(content, clip, name, duration=None) -> dict:
    """Transition from `clip` into the next clip on the same track."""
    track, seg = find_segment(content, clip)
    if _seg_kind(content, seg)[0] not in ("video", "image"):
        raise CapCutError("Transitions go on video or image clips.")
    end = seg["target_timerange"]["start"] + seg["target_timerange"]["duration"]
    nxt = next((s for s in track["segments"] if abs(s["target_timerange"]["start"] - end) < 40000), None)
    if nxt is None:
        raise CapCutError(f"Clip {seg['id'][:8]} has no clip right after it on {track_label(content, track)}; "
                          "a transition joins two touching clips. Use close_gaps or move first.")
    it = _learned("transition", name)
    dur = to_us(duration)
    if it:
        r = lrn.apply(content, it["name"], clip=clip)
        if dur is not None:
            for ref in seg["extra_material_refs"]:
                m = next((m for m in content["materials"].get("transitions", []) if m["id"] == ref), None)
                if m:
                    m["duration"] = dur
        return _result(content, seg, transition=it["name"], into=nxt["id"][:8], source="learned")
    member, entry = _resolve(["transition"], name)
    if dur is not None:
        limit = min(seg["target_timerange"]["duration"], nxt["target_timerange"]["duration"])
        if dur > limit:
            raise CapCutError(f"Transition {fmt(dur)}s is longer than the shorter clip ({fmt(limit)}s).")
    _graft(content, seg, lambda s, sc: s.add_transition(member, duration=dur), replace=("transitions",))
    return _result(content, seg, transition=entry["name"], into=nxt["id"][:8], pro=entry["pro"])


def animate(content, clip, name, type="in", duration=None) -> dict:
    """type: in | out | combo (video) | loop (text)."""
    track, seg = find_segment(content, clip)
    kind, _ = _seg_kind(content, seg)
    type = {"intro": "in", "outro": "out", "group": "combo"}.get(type, type)
    if kind == "text":
        kinds = {"in": "text_intro", "out": "text_outro", "loop": "text_loop"}
    elif kind in ("video", "image"):
        kinds = {"in": "intro", "out": "outro", "combo": "combo"}
    else:
        raise CapCutError("Animations go on video, image or text clips.")
    if type not in kinds:
        raise CapCutError(f"type for a {kind} clip must be one of {', '.join(kinds)}.")
    member, entry = _resolve([kinds[type]], name)
    dur = to_us(duration)
    clip_len = seg["target_timerange"]["duration"]
    if dur is not None and dur > clip_len:
        raise CapCutError(f"Animation {fmt(dur)}s is longer than the clip ({fmt(clip_len)}s).")
    engine_type = {"combo": "group"}.get(type, type)

    def apply(s, sc):
        if kind == "text":
            s.add_animation(member, dur if dur is not None else 500000)
        else:
            s.add_animation(member, dur)
    added, _ = _graft(content, seg, apply)
    new_anims = next(m for ln, m in added if ln == "material_animations")
    # one animations material per clip: merge into the existing one, replacing the same slot
    existing = _refs_of(content, seg, "material_animations", lambda m: m["id"] != new_anims["id"])
    if existing:
        rid, old = existing[0]
        clash = {engine_type} | ({"in", "out"} if engine_type == "group" else {"group"} if engine_type in ("in", "out") else set())
        old["animations"] = [a for a in old["animations"] if a.get("type") not in clash] + new_anims["animations"]
        _drop_ref(content, seg, new_anims["id"])
        for extra_rid, _m in existing[1:]:
            _drop_ref(content, seg, extra_rid)
        anims = old["animations"]
    else:
        anims = new_anims["animations"]
    if kind == "text":  # a loop fills the time between intro and outro
        ins = next((a for a in anims if a["type"] == "in"), None)
        outs = next((a for a in anims if a["type"] == "out"), None)
        for a in anims:
            if a["type"] == "loop":
                a["start"] = ins["duration"] if ins else 0
                a["duration"] = clip_len - a["start"] - (outs["duration"] if outs else 0)
    return _result(content, seg, animation=entry["name"], type=type,
                   animations=[f"{a['type']}:{a['name']}" for a in anims], pro=entry["pro"])


def effect(content, name, clip=None, start=None, duration=None, track=None, params=None) -> dict:
    """Video effect on one clip (clip=...) or on its own effect track over a time range (start, duration)."""
    it = _learned("effect", name)
    if it:
        if clip:
            return lrn.apply(content, it["name"], clip=clip)
        if it["scope"] == "track":
            return lrn.apply(content, it["name"], start=start, duration=duration, track=track)
        any_fx = next(iter(eng.CapCut_Video_scene_effect_type))
        return _learned_range(content, it, "video_effects", "effect", start, duration, track,
                              lambda sc, tr: sc.add_effect(any_fx, tr, "t"))
    member, entry = _resolve(["effect", "body_effect"], name)
    plist = _params(entry, params)
    if clip:
        _, seg = find_segment(content, clip)
        if _seg_kind(content, seg)[0] not in ("video", "image"):
            raise CapCutError("Clip effects go on video or image clips. For the whole frame use start/duration.")
        _graft(content, seg, lambda s, sc: s.add_effect(member, plist))
        return _result(content, seg, effect=entry["name"], pro=entry["pro"])
    return _track_item(content, "effect", start, duration, track,
                       lambda sc, tr: sc.add_effect(member, tr, "t", params=plist), entry)


def filter(content, name, clip=None, start=None, duration=None, track=None, intensity=100) -> dict:
    if not 0 <= float(intensity) <= 100:
        raise CapCutError("intensity must be between 0 and 100.")
    it = _learned("filter", name)
    if it:
        value = float(intensity) / 100
        if clip:
            r = lrn.apply(content, it["name"], clip=clip)
            _, seg = find_segment(content, clip)
            for m in content["materials"].get("effects", []):
                if m["id"] in seg["extra_material_refs"] and m.get("type") == "filter":
                    m["value"] = value
            return {**r, "intensity": intensity, "source": "learned"}
        if it["scope"] == "track":
            return lrn.apply(content, it["name"], start=start, duration=duration, track=track)
        any_filter = next(iter(eng.Filter_type))
        return _learned_range(content, it, "effects", "filter", start, duration, track,
                              lambda sc, tr: sc.add_filter(any_filter, tr, "t"), value=value)
    member, entry = _resolve(["filter"], name)
    if clip:
        _, seg = find_segment(content, clip)
        if _seg_kind(content, seg)[0] not in ("video", "image"):
            raise CapCutError("Filters go on video or image clips. For the whole frame use start/duration.")
        _graft(content, seg, lambda s, sc: s.add_filter(member, float(intensity)), replace=("effects",))
        return _result(content, seg, filter=entry["name"], intensity=intensity, pro=entry["pro"])
    return _track_item(content, "filter", start, duration, track,
                       lambda sc, tr: sc.add_filter(member, tr, "t", intensity=float(intensity)), entry)


def _track_item(content, ttype, start, duration, track, build, entry) -> dict:
    st = snap_start(content, to_us(start) or 0)
    dur = to_us(duration)
    if dur is None:
        from .project import compute_duration
        dur = max(compute_duration(content) - st, US)
    dur = snap_len(content, dur)
    trk = pick_track(content, ttype, track)
    check_free(trk, st, dur)
    etype = eng.Track_type.effect if ttype == "effect" else eng.Track_type.filter

    def b(sc):
        sc.add_track(etype, "t")
        build(sc, eng.trange(st, dur))
    ids = _merge(content, _engine_fragment(b), trk, (st, dur))
    return {"added": ids[0][:8], "kind": ttype, ttype: entry["name"], "track": track_label(content, trk),
            "start": fmt(st), "end": fmt(st + dur), "pro": entry["pro"]}


def mask(content, clip, name, x=0.0, y=0.0, size=0.5, rotation=0.0, feather=0.0, invert=False,
         width=None, round_corner=None) -> dict:
    """x, y: centre (-1..1 of the canvas). size: height as share of the canvas. width: rectangle only."""
    _, seg = find_segment(content, clip)
    if _seg_kind(content, seg)[0] not in ("video", "image"):
        raise CapCutError("Masks go on video or image clips.")
    member, entry = _resolve(["mask"], name)
    w, h = _canvas(content)
    kw = dict(center_x=float(x) * w / 2, center_y=float(y) * h / 2, size=float(size), rotation=float(rotation),
              feather=float(feather), invert=bool(invert))
    if width is not None:
        kw["rect_width"] = float(width)
    if round_corner is not None:
        kw["round_corner"] = float(round_corner)
    try:
        _graft(content, seg, lambda s, sc: s.add_mask(sc, member, **kw), replace=("common_mask",))
    except ValueError as e:
        raise CapCutError(f"Mask: {e}. width/round_corner are for the Rectangle mask only.")
    return _result(content, seg, mask=entry["name"])


def background(content, clip, mode="blur", blur=0.0625, color="#000000FF") -> dict:
    """Fill around a clip that does not cover the canvas (main track only). mode: blur | color."""
    _, seg = find_segment(content, clip)
    if _seg_kind(content, seg)[0] not in ("video", "image"):
        raise CapCutError("Background fill goes on video or image clips.")
    if mode not in ("blur", "color"):
        raise CapCutError("mode must be blur or color.")
    c = color if color.startswith("#") else "#" + color
    if len(c) == 7:
        c += "FF"
    _graft(content, seg, lambda s, sc: s.add_background_filling(mode, float(blur), c), replace=("canvases",))
    return _result(content, seg, background=mode)


def keyframe(content, clip, property, time, value) -> dict:
    """Keyframe a property at `time` seconds from the clip start. property: x, y, rotation, scale, scale_x,
    scale_y, opacity, saturation, contrast, brightness, volume."""
    _, seg = find_segment(content, clip)
    if property not in KF_PROPS:
        raise CapCutError(f"property must be one of {', '.join(KF_PROPS)}.")
    kind, _ = _seg_kind(content, seg)
    if kind == "audio" and property != "volume":
        raise CapCutError("Audio clips can only keyframe volume.")
    t = to_us(time)
    if t is None:
        raise CapCutError("time is required (seconds from the clip start).")
    lim = {"opacity": (0, 1), "volume": (0, 10), "scale": (0.01, 50), "scale_x": (0.01, 50), "scale_y": (0.01, 50)}
    if property in lim and not lim[property][0] <= float(value) <= lim[property][1]:
        raise CapCutError(f"{property} must be between {lim[property][0]} and {lim[property][1]}.")
    if not 0 <= t <= seg["target_timerange"]["duration"]:
        raise CapCutError(f"time must be within the clip (0-{fmt(seg['target_timerange']['duration'])}s).")
    # CapCut reads time_offset in the media's own time (source in-point + offset), not from the clip start:
    # written from the clip start, every key sits "in the past" and the clip freezes on its last key.
    src0, spd = _kf_base(seg)
    st = src0 + int(round(t * spd))
    prop = eng.Keyframe_property[KF_PROPS[property]]
    if kind == "audio":
        _graft(content, seg, lambda s, sc: s.add_keyframe(st, float(value)))
    else:
        _graft(content, seg, lambda s, sc: s.add_keyframe(prop, st, float(value)))
    lst = next((l for l in seg.get("common_keyframes", []) if l.get("property_type") == KF_PROP_TYPE[property]), None)
    return _result(content, seg, property=property,
                   keyframes=[[fmt(int(round((k["time_offset"] - src0) / spd))), k["values"][0]]
                              for k in (lst or {}).get("keyframe_list", [])])


def _kf_base(seg):
    """(source in-point in us, speed) of a segment: keyframe times are stored as src0 + clip_time * speed."""
    src = seg.get("source_timerange") or {}
    return int(src.get("start") or 0), float(seg.get("speed") or 1.0)


def voice(content, clip, name, params=None) -> dict:
    """Voice effect on an audio clip (voice_filter, voice_character, speech_to_song)."""
    _, seg = find_segment(content, clip)
    if _seg_kind(content, seg)[0] != "audio":
        raise CapCutError("Voice effects go on audio clips.")
    member, entry = _resolve(["voice_filter", "voice_character", "speech_to_song", "audio_scene", "tone"], name)
    _graft(content, seg, lambda s, sc: s.add_effect(member, _params(entry, params)), replace=("audio_effects",))
    return _result(content, seg, voice=entry["name"], pro=entry["pro"])


REMOVABLE = {"transition": "transitions", "mask": "common_mask", "filter": "effects", "effects": "video_effects",
             "voice": "audio_effects", "background": "canvases", "animations": "material_animations",
             "fade": "audio_fades"}


def remove(content, clip, what) -> dict:
    """Remove from a clip: transition, mask, filter, effects, voice, background, animations, keyframes,
    or one animation slot: in, out, combo, loop."""
    _, seg = find_segment(content, clip)
    removed = 0
    if what == "keyframes":
        removed = len(seg.get("common_keyframes", []))
        seg["common_keyframes"] = []
    elif what in ("in", "out", "combo", "loop"):
        t = "group" if what == "combo" else what
        for rid, m in _refs_of(content, seg, "material_animations"):
            before = len(m["animations"])
            m["animations"] = [a for a in m["animations"] if a.get("type") != t]
            removed += before - len(m["animations"])
    elif what in REMOVABLE:
        for rid, m in _refs_of(content, seg, REMOVABLE[what]):
            if what == "background":  # keep a plain canvas like CapCut does
                m.update({"type": "canvas_color", "color": "", "blur": 0.0, "image": ""})
                removed += 1
                continue
            _drop_ref(content, seg, rid)
            removed += 1
    else:
        raise CapCutError(f"what must be one of {', '.join(list(REMOVABLE) + ['keyframes', 'in', 'out', 'combo', 'loop'])}.")
    return _result(content, seg, removed=removed, what=what)
