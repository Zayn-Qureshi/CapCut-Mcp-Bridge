"""Searchable catalog of CapCut resources (effects, transitions, animations, fonts...).

Built from the vendored engine's metadata. Sets marked source='capcut' come from CapCut
(international); 'jianying' sets come from CapCut's Chinese edition and are not yet
verified to load in CapCut. Learn mode (Phase 2) adds items recorded from this PC.
"""
from __future__ import annotations

import enum
import sys
from pathlib import Path

_TP = Path(__file__).resolve().parent.parent / "third_party"
if str(_TP) not in sys.path:
    sys.path.insert(0, str(_TP))
import pyJianYingDraft.metadata as M  # noqa: E402

KINDS: dict[str, list[tuple[str, str]]] = {
    "transition": [("CapCut_Transition_type", "capcut"), ("Transition_type", "jianying")],
    "filter": [("Filter_type", "jianying")],
    "effect": [("CapCut_Video_scene_effect_type", "capcut"), ("Video_scene_effect_type", "jianying")],
    "body_effect": [("CapCut_Video_character_effect_type", "capcut"), ("Video_character_effect_type", "jianying")],
    "intro": [("CapCut_Intro_type", "capcut"), ("Intro_type", "jianying")],
    "outro": [("CapCut_Outro_type", "capcut"), ("Outro_type", "jianying")],
    "combo": [("CapCut_Group_animation_type", "capcut"), ("Group_animation_type", "jianying")],
    "text_intro": [("CapCut_Text_intro", "capcut"), ("Text_intro", "jianying")],
    "text_outro": [("CapCut_Text_outro", "capcut"), ("Text_outro", "jianying")],
    "text_loop": [("CapCut_Text_loop_anim", "capcut"), ("Text_loop_anim", "jianying")],
    "font": [("Font_type", "capcut")],
    "mask": [("CapCut_Mask_type", "capcut"), ("Mask_type", "jianying")],
    "voice_filter": [("CapCut_Voice_filters_effect_type", "capcut")],
    "voice_character": [("CapCut_Voice_characters_effect_type", "capcut")],
    "speech_to_song": [("CapCut_Speech_to_song_effect_type", "capcut"), ("Speech_to_song_type", "jianying")],
    "audio_scene": [("Audio_scene_effect_type", "jianying")],
    "tone": [("Tone_effect_type", "jianying")],
}


def _entries(kind: str):
    for cls_name, source in KINDS[kind]:
        cls = getattr(M, cls_name, None)
        if cls is None or not issubclass(cls, enum.Enum):
            continue
        for member in cls:
            v = member.value
            params = [p.name for p in (getattr(v, "params", None) or [])]
            yield {
                "name": member.name,
                "label": getattr(v, "name", "") or member.name,
                "kind": kind,
                "source": source,
                "pro": bool(getattr(v, "is_vip", False)),
                **({"params": params} if params else {}),
                **({"default_duration_s": round(v.default_duration / 1e6, 2)} if getattr(v, "default_duration", None) else {}),
                "_enum": member,
            }


def search(kind: str | None = None, query: str = "", source: str | None = None, free_only: bool = False,
           limit: int = 30, offset: int = 0) -> dict:
    kinds = [kind] if kind else list(KINDS)
    for k in kinds:
        if k not in KINDS:
            raise ValueError(f"Unknown kind '{k}'. Kinds: {', '.join(KINDS)}")
    prefer_capcut = source in (None, "")  # default: CapCut's own set where a kind has one
    if source == "all":
        source = None
    q = (query or "").lower().replace("_", " ").strip()
    hits = []
    for k in kinds:
        has_capcut = any(src == "capcut" for _, src in KINDS[k])
        for e in _entries(k):
            if source and e["source"] != source:
                continue
            if prefer_capcut and has_capcut and e["source"] != "capcut":
                continue
            if free_only and e["pro"]:
                continue
            hay = f"{e['name']} {e['label']}".lower().replace("_", " ")
            if q and not all(word in hay for word in q.split()):
                continue
            hits.append(e)
    if source in (None, "learned"):  # items taught in CapCut (learn tool) come first
        from . import learn as lrn
        for it in lrn.listing(kind if kind else None, query):
            hits.append({"name": it["name"], "label": it["label"], "kind": it["kind"], "source": "learned",
                         "pro": False, "_enum": None})
    # CapCut-verified sets first, then free before Pro
    order = {"learned": 0, "capcut": 1}
    hits.sort(key=lambda e: (order.get(e["source"], 2), e["pro"], e["name"]))
    page = [{k: v for k, v in e.items() if k != "_enum"} for e in hits[offset:offset + limit]]
    for e in page:
        if e["source"] == "jianying":
            e["note"] = "Chinese-edition item; may fail to load in CapCut. Prefer a learned item (learn tool)."
    return {"total": len(hits), "offset": offset, "results": page,
            **({"next_offset": offset + limit} if offset + limit < len(hits) else {})}


def resolve(kind: str, name: str):
    """Name (any case, spaces or underscores) -> engine enum member. Prefers CapCut sets."""
    want = name.lower().replace(" ", "_").strip()
    for e in _entries(kind):
        if e["name"].lower() == want or e["label"].lower().replace(" ", "_") == want:
            return e["_enum"], e
    close = search(kind, name.replace("_", " "), limit=5)["results"]
    hint = ", ".join(r["name"] for r in close) or "none"
    raise ValueError(f"No {kind} named '{name}'. Close matches: {hint}")


def counts() -> dict:
    return {k: sum(1 for _ in _entries(k)) for k in KINDS}
