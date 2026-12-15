"""Learn mode: record a feature made by hand in CapCut, then reuse it from the MCP.

1. learn start  -> remembers the project as it is now
2. in CapCut: apply the feature (a filter, sticker, adjustment...), then Menu > Back to home page
3. learn finish -> compares, and saves every new item under a name in ~/.capcut-mcp/learned.json

A learned item is either:
- 'clip':  materials hung on a clip (filter, effect, adjustment...) plus any clip settings that changed
- 'track': a clip on its own track (sticker, whole-frame filter or effect, adjustment layer...)
Applying copies the item with fresh ids onto a clip or a time range.
"""
from __future__ import annotations

import copy
import json
import time
import uuid

from . import config
from .project import CapCutError, Project, _read_json, _write_json
from .timeline import (US, find_segment, fmt, material_index, pick_track, snap_len, snap_start, to_us,
                       track_label, check_free)

LEARNED = config.DATA_DIR / "learned.json"
BASE_DIR = config.DATA_DIR / "learn"
# keys CapCut changes on its own; never part of a learned clip patch
VOLATILE = {"id", "material_id", "extra_material_refs", "target_timerange", "source_timerange", "render_index",
            "track_render_index", "track_attribute", "common_keyframes", "keyframe_refs", "visible", "speed", "volume",
            "last_nonzero_volume", "raw_segment_id", "group_id", "caption_info", "desc", "state", "template_id"}
# lists CapCut fills in on its own when it opens a project: not features
HOUSEKEEPING = {"speeds", "sound_channel_mappings", "placeholder_infos", "vocal_separations", "material_colors",
                "loudnesses", "audio_track_indexes", "beats"}
LIST_KIND = {"effects": "filter", "video_effects": "effect", "transitions": "transition", "common_mask": "mask",
             "material_animations": "animation", "stickers": "sticker", "audio_effects": "voice",
             "canvases": "background", "texts": "text_style", "text_templates": "text_template"}


def load_learned() -> dict:
    try:
        return _read_json(LEARNED)
    except (OSError, ValueError):
        return {}


def _save_learned(data: dict) -> None:
    LEARNED.parent.mkdir(parents=True, exist_ok=True)
    _write_json(LEARNED, data)


def _mats(content):
    return {m["id"]: (k, m) for k, l in content.get("materials", {}).items() if isinstance(l, list)
            for m in l if isinstance(m, dict) and "id" in m}


def _slug(s: str) -> str:
    out = "".join(c if c.isalnum() else "_" for c in (s or "").strip()).strip("_")
    while "__" in out:
        out = out.replace("__", "_")
    return out or "item"


def start(project: str) -> dict:
    proj = Project.open(project)
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(BASE_DIR / f"{proj.name}.json", proj.load())
    return {"learning": proj.name,
            "next": "In CapCut: open this project, apply the feature you want to teach (to an existing clip, or "
                    "as its own track item), then Menu > Back to home page. Then call learn(action='finish')."}


def finish(project: str, name: str | None = None) -> dict:
    proj = Project.open(project)
    base_p = BASE_DIR / f"{proj.name}.json"
    if not base_p.exists():
        raise CapCutError("Call learn(action='start') first.")
    if proj.is_open_in_capcut:
        raise CapCutError("Go back to CapCut's home page first (Menu > Back to home page) so CapCut saves the project.")
    before, after = _read_json(base_p), proj.load()
    mb, ma = _mats(before), _mats(after)
    segs_b = {s["id"]: s for t in before["tracks"] for s in t["segments"]}
    items = []

    for t in after["tracks"]:
        for s in t["segments"]:
            old = segs_b.get(s["id"])
            if old is None:
                if s.get("material_id") in mb:  # a moved/split copy of existing media, not a new feature
                    continue
                main = ma.get(s.get("material_id"))
                extras = [ma[r] for r in s.get("extra_material_refs", []) if r in ma]
                label = (main[1].get("name") or main[1].get("title") or "") if main else ""
                items.append({"scope": "track", "track_type": t["type"], "list": main[0] if main else None,
                              "label": label, "segment": copy.deepcopy(s),
                              "materials": ([[main[0], main[1]]] if main else []) + [[k, m] for k, m in extras],
                              "default_duration": s["target_timerange"]["duration"]})
                continue
            new_refs = [r for r in s.get("extra_material_refs", []) if r not in old.get("extra_material_refs", [])
                        and r in ma and ma[r][0] not in HOUSEKEEPING]
            changed_refs = [r for r in s.get("extra_material_refs", []) if r in old.get("extra_material_refs", [])
                            and r in ma and r in mb and ma[r][1] != mb[r][1] and ma[r][0] not in HOUSEKEEPING]
            patch = {k: v for k, v in s.items() if k not in VOLATILE and old.get(k) != v}
            for r in new_refs + changed_refs:
                k, m = ma[r]
                items.append({"scope": "clip", "list": k, "label": m.get("name") or m.get("title") or "",
                              "materials": [[k, m]], "patch": {}})
            if patch and not (new_refs or changed_refs):
                items.append({"scope": "clip", "list": None, "label": "", "materials": [], "patch": patch})
            elif patch and items:
                items[-1]["patch"] = patch

    if not items:
        raise CapCutError("Found no new feature. Did CapCut save (Back to home page) after you applied it?")
    data = load_learned()
    saved = []
    for i, it in enumerate(items):
        kind = LIST_KIND.get(it["list"], it["list"] or "adjust") if it["scope"] == "clip" else \
            (LIST_KIND.get(it["list"], it["track_type"]))
        base = name if (name and len(items) == 1) else (f"{name}_{i+1}" if name else _slug(it["label"]) or kind)
        key = _slug(base)
        if any(x["name"] == key for x in saved):
            key = f"{key}_{i+1}"
        it.update({"name": key, "kind": kind, "learned_at": time.strftime("%Y-%m-%d %H:%M"),
                   "from_project": proj.name})
        data[key] = it
        saved.append({"name": key, "kind": kind, "scope": it["scope"], "label": it["label"]})
    _save_learned(data)
    base_p.unlink(missing_ok=True)
    return {"learned": saved, "use": "visual(action='apply', name=..., clip=... or start/duration)"}


def listing(kind: str | None = None, query: str = "") -> list[dict]:
    q = query.lower()
    return [{"name": k, "kind": v["kind"], "scope": v["scope"], "label": v.get("label", ""), "source": "learned"}
            for k, v in sorted(load_learned().items())
            if (not kind or v["kind"] == kind) and (not q or q in k.lower() or q in v.get("label", "").lower())]


def forget(name: str) -> dict:
    data = load_learned()
    if name not in data:
        raise CapCutError(f"No learned item '{name}'.")
    del data[name]
    _save_learned(data)
    return {"forgot": name}


def get(name: str) -> dict:
    data = load_learned()
    if name in data:
        return data[name]
    low = {k.lower(): k for k in data}
    if name.lower() in low:
        return data[low[name.lower()]]
    raise CapCutError(f"No learned item '{name}'. learn(action='list') shows them.")


def _fresh(m: dict) -> dict:
    m = copy.deepcopy(m)
    m["id"] = uuid.uuid4().hex.upper() if m["id"].isupper() else uuid.uuid4().hex
    return m


def apply(content, name, clip=None, start=None, duration=None, track=None) -> dict:
    it = get(name)
    if it["scope"] == "clip":
        if not clip:
            raise CapCutError(f"'{it['name']}' was learned on a clip: give clip=...")
        _, seg = find_segment(content, clip)
        idx = _mats(content)
        for list_name, m in it["materials"]:
            # one of each sort per clip, except stacking video effects
            if list_name != "video_effects":
                for r in [r for r in seg.get("extra_material_refs", []) if r in idx and idx[r][0] == list_name]:
                    seg["extra_material_refs"].remove(r)
            nm = _fresh(m)
            content["materials"].setdefault(list_name, []).append(nm)
            seg.setdefault("extra_material_refs", []).append(nm["id"])
        seg.update(copy.deepcopy(it.get("patch") or {}))
        st, d = seg["target_timerange"]["start"], seg["target_timerange"]["duration"]
        return {"applied": it["name"], "kind": it["kind"], "clip": seg["id"][:8], "start": fmt(st), "end": fmt(st + d)}

    # track item: copy the clip with fresh ids onto a (new or given) track of the same type
    st = snap_start(content, to_us(start) or 0)
    dur = snap_len(content, to_us(duration) or it["default_duration"])
    trk = pick_track(content, it["track_type"], track)
    check_free(trk, st, dur)
    seg = copy.deepcopy(it["segment"])
    seg["id"] = uuid.uuid4().hex.upper() if seg["id"].isupper() else uuid.uuid4().hex
    id_map = {}
    for list_name, m in it["materials"]:
        nm = _fresh(m)
        id_map[m["id"]] = nm["id"]
        content["materials"].setdefault(list_name, []).append(nm)
    seg["material_id"] = id_map.get(seg.get("material_id"), seg.get("material_id"))
    seg["extra_material_refs"] = [id_map[r] for r in seg.get("extra_material_refs", []) if r in id_map]
    seg["target_timerange"] = {"start": st, "duration": dur}
    if seg.get("source_timerange"):
        seg["source_timerange"] = {"start": 0, "duration": dur}
    seg["common_keyframes"] = []
    trk["segments"].append(seg)
    return {"applied": it["name"], "kind": it["kind"], "added": seg["id"][:8], "track": track_label(content, trk),
            "start": fmt(st), "end": fmt(st + dur)}
