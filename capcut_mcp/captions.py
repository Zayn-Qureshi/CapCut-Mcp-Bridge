"""Captions: transcribe speech (faster-whisper), or take word timings / an .srt you already have, group the words
into short readable chunks, and place them as styled text clips synced to the speech.

Everything is optional and overridable: style presets are starting points, every text setting can be passed
directly, and the AI (or user) can supply its own words and timings instead of transcribing.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from . import config, edit
from . import timeline as tl
from . import visual as vis
from .project import CapCutError
from .timeline import US, find_segment, material_index, need

STYLES = {
    "punchy": dict(size=13, bold=True, uppercase=True, color="#FFFFFF", outline_color="#000000", outline_width=40,
                   shadow=True, y=-0.6, font="Poppins_Bold", animation="Pop_Up", animation_duration=0.15,
                   words_per_caption=3, max_chars=18, highlight_color="#FFE600",
                   about="1-3 bold uppercase words, outlined, popping in: reels, shorts, demos"),
    "clean": dict(size=7, bold=False, uppercase=False, color="#FFFFFF", background_color="#000000",
                  background_alpha=0.55, y=-0.78, words_per_caption=8, max_chars=42, highlight_color="#FFE600",
                  about="a sentence-style line on a soft dark box: tutorials, interviews, long-form"),
    "minimal": dict(size=8, bold=True, uppercase=False, color="#FFFFFF", shadow=True, y=-0.75,
                    words_per_caption=5, max_chars=30, highlight_color="#7CFFB2",
                    about="short lines with a shadow only: calm or cinematic videos"),
    "bold_yellow": dict(size=13, bold=True, uppercase=True, color="#FFE600", outline_color="#000000",
                        outline_width=45, shadow=True, y=-0.6, font="Poppins_Bold", animation="Pop_Up",
                        animation_duration=0.15, words_per_caption=2, max_chars=14, highlight_color="#FFFFFF",
                        about="yellow 1-2 word hits: high-energy social edits"),
    "none": dict(size=8, color="#FFFFFF", y=-0.7, words_per_caption=4, max_chars=28, highlight_color="#FFE600",
                 about="plain white text; set everything yourself"),
}
TEXT_KEYS = ("size", "bold", "color", "outline_color", "outline_width", "background_color", "background_alpha",
             "shadow", "font", "x", "y", "align", "letter_spacing")
TRANSCRIPTS = config.DATA_DIR / "transcripts"
MAX_WORDS = 20000

# ----------------------------------------------------------------------------- transcription

_RUNNER = r'''
import json, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel
path, model, lang, root, out, ffmpeg = sys.argv[1:7]
# decode with ffmpeg (works for any format and avoids PyAV version clashes)
pcm = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                     capture_output=True, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
audio = np.frombuffer(pcm, dtype=np.float32)
m = WhisperModel(model, device="cpu", compute_type="int8", download_root=root)
segs, info = m.transcribe(audio, word_timestamps=True, language=None if lang == "auto" else lang, beam_size=5,
                          vad_filter=True)
words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)}
         for s in segs for w in (s.words or []) if w.word.strip()]
json.dump({"language": info.language, "duration": round(info.duration, 3), "words": words},
          open(out, "w", encoding="utf-8"), ensure_ascii=False)
'''


def whisper_python() -> str | None:
    """A Python that has faster-whisper: CAPCUT_WHISPER_PYTHON, the MCP's tools venv, or this interpreter."""
    env = os.environ.get("CAPCUT_WHISPER_PYTHON")
    if env:
        return env if Path(env).exists() else None
    for home in (config.DATA_DIR, Path.home() / ".capcut-mcp"):
        for rel in ("tools/tts-venv/Scripts/python.exe", "tools/tts-venv/bin/python",
                    "tools/whisper-venv/Scripts/python.exe", "tools/whisper-venv/bin/python"):
            p = home / rel
            if p.exists():
                return str(p)
    if not config.FROZEN and importlib.util.find_spec("faster_whisper"):
        return sys.executable
    return None


def _models_root() -> Path:
    for home in (config.DATA_DIR, Path.home() / ".capcut-mcp"):
        if (home / "tools" / "models" / "whisper").exists():
            return home / "tools" / "models" / "whisper"
    return config.DATA_DIR / "tools" / "models" / "whisper"


def transcribe(path: str, language: str | None = "en", model: str | None = None) -> dict:
    """Words with start/end seconds in the file's own time. Cached per file version, model and language."""
    info = tl.probe(path)  # same checks and friendly errors as adding media (missing, folder, empty, not media)
    need(info.get("has_audio") or info.get("kind") == "audio",
         f"{Path(path).name} has no sound to transcribe (a silent video or a picture). Caption the clip that "
         "carries the voice, or pass words=[...] / srt=<file>.")
    lang = (language or "auto").strip().lower()
    model = model or ("base.en" if lang == "en" else "base")
    need(re.fullmatch(r"[a-z0-9._-]{2,40}", model or "") is not None, f"Unknown whisper model '{model}'.")
    need(not (model.endswith(".en") and lang not in ("en",)),
         f"Model '{model}' only understands English; use model 'base' or 'small' for language '{lang}'.")
    st = os.stat(path)
    key = hashlib.sha1(f"{Path(path).resolve()}|{st.st_size}|{st.st_mtime_ns}|{model}|{lang}".encode()).hexdigest()
    cache = TRANSCRIPTS / f"{key}.json"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        return {**data, "cached": True, "model": model}
    py = whisper_python()
    if not py:
        raise CapCutError("Transcribing needs faster-whisper, which isn't installed. Install it with "
                          f"'{sys.executable} -m pip install faster-whisper' (or set CAPCUT_WHISPER_PYTHON to a "
                          "Python that has it). Or pass your own timings: words=[{'w','s','e'}...] or srt=<file>.")
    ffmpeg = config.find_tool("ffmpeg")
    need(ffmpeg is not None, "Transcribing needs ffmpeg. Install it with 'winget install Gyan.FFmpeg' and restart.")
    TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(f".{os.getpid()}.tmp")
    try:
        r = subprocess.run([py, "-I", "-c", _RUNNER, str(path), model, lang, str(_models_root()), str(tmp), ffmpeg],
                           capture_output=True, text=True, timeout=3600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise CapCutError("Transcription took over an hour and was stopped. Try a shorter file or a smaller model.")
    if r.returncode != 0 or not tmp.exists():
        err = (r.stderr or "").strip().splitlines()
        last = err[-1] if err else "no output"
        if "ModuleNotFoundError" in (r.stderr or ""):
            raise CapCutError(f"The Python at {py} doesn't have faster-whisper. Install it there with "
                              f"'{py} -m pip install faster-whisper'.")
        if "huggingface" in (r.stderr or "").lower() or "connect" in last.lower():
            raise CapCutError(f"Couldn't download the whisper model '{model}' (offline?). Connect once to "
                              f"download it, or use a model that's already downloaded. Details: {last}")
        raise CapCutError(f"Transcription failed: {last}")
    os.replace(tmp, cache)
    data = json.loads(cache.read_text(encoding="utf-8"))
    return {**data, "cached": False, "model": model}


def read_srt(path: str) -> list[dict]:
    """Cues of an .srt/.vtt file as words, spreading each cue's time over its words by length."""
    p = Path(str(path).strip().strip('"'))
    need(p.is_absolute(), "Give the full path of the .srt file.")
    need(p.exists() and p.is_file(), f"Subtitle file not found: {p}")
    need(p.suffix.lower() in (".srt", ".vtt", ".txt"), f"{p.name} is not a subtitle file (.srt or .vtt).")
    need(p.stat().st_size < 20_000_000, f"{p.name} is too big to be a subtitle file.")
    raw = p.read_bytes()
    txt = None
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    need(txt is not None, f"Couldn't read {p.name} as text.")
    t = r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})[,.](\d{1,3})"  # VTT may leave out the hours
    cues = re.findall(t + r"\s*-->\s*" + t + r"[^\n]*\n(.*?)(?:\n\s*\n|\Z)", txt.replace("\r", ""), re.S)
    need(bool(cues), f"No subtitles found in {p.name} (expected SRT/VTT lines like 00:00:01,000 --> 00:00:02,500).")
    sec = lambda h, m, s, ms: int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000
    words = []
    for c in cues:
        s0, s1 = sec(*c[:4]), sec(*c[4:8])
        text = re.sub(r"<[^>]+>|\{[^}]+\}", "", c[8]).split()
        if not text or s1 <= s0:
            continue
        total = sum(len(w) + 1 for w in text)
        t = s0
        for w in text:
            d = (s1 - s0) * (len(w) + 1) / total
            words.append({"w": w, "s": round(t, 3), "e": round(t + d, 3)})
            t += d
        words[-1]["w"] += "\n" if not words[-1]["w"][-1:] in ".?!" else ""  # cue end = a natural break
    return words


def _clean_words(words) -> list[dict]:
    if isinstance(words, str):
        try:
            words = json.loads(words)
        except ValueError:
            raise CapCutError("words must be a list like [{'w': 'Hello', 's': 0.1, 'e': 0.4}, ...] (seconds).")
    need(isinstance(words, list) and words, "words must be a non-empty list of {'w', 's', 'e'} items.")
    need(len(words) <= MAX_WORDS, f"Too many words ({len(words)}); split the captions into parts of {MAX_WORDS}.")
    out = []
    for i, w in enumerate(words):
        need(isinstance(w, dict), f"words[{i}] must be like {{'w': 'Hello', 's': 0.1, 'e': 0.4}}.")
        text = str(w.get("w", w.get("word", w.get("text", "")))).strip()
        try:
            s = float(w.get("s", w.get("start")))
            e = float(w.get("e", w.get("end", s + 0.3)))
        except (TypeError, ValueError):
            raise CapCutError(f"words[{i}] needs numeric 's' (start) and 'e' (end) in seconds.")
        need(s >= 0 and e >= s and e - s < 30, f"words[{i}] has bad times (start {s}, end {e}).")
        if text:
            out.append({"w": text, "s": s, "e": e})
    need(bool(out), "words has no text.")
    out.sort(key=lambda w: w["s"])
    return out

# ----------------------------------------------------------------------------- chunking


ENDS = ".?!,;:\n"


def _bare(w: str) -> str:
    return re.sub(r"[^\w+#]", "", w).lower()


def keep_pairs(words: list[dict], keep_together=None) -> set:
    """Indexes i where a caption must not break between word i and i+1: phrases given in keep_together
    ('Power BI', 'VS Code'), and, unless keep_together is False, names found in the text itself (two or three
    capitalised words in a row, like Power BI or New York Times; skipped for text written in capitals)."""
    pairs: set = set()
    if keep_together is False:
        return pairs
    phrases = keep_together if isinstance(keep_together, (list, tuple)) else \
        ([p for p in re.split(r"\s*[,;\n]\s*", keep_together) if p] if isinstance(keep_together, str) else [])
    bare = [_bare(w["w"]) for w in words]
    for ph in phrases:
        toks = [_bare(t) for t in str(ph).split() if _bare(t)]
        n = len(toks)
        if n < 2:
            continue
        for i in range(len(words) - n + 1):
            if bare[i:i + n] == toks:
                pairs.update(range(i, i + n - 1))
    caps = [bool(re.match(r"[A-Z0-9]", re.sub(r"^\W+", "", w["w"]))) for w in words]
    shouting = sum(1 for w in words if len(re.sub(r"\W", "", w["w"])) > 1 and re.sub(r"\W", "", w["w"]).isupper())
    if words and shouting / len(words) <= 0.5:  # text in capitals has no capitals to mark names
        found, run = [], []
        for i in range(len(words) - 1):
            ok = caps[i] and caps[i + 1] and words[i]["w"].strip()[-1:] not in ENDS + "…" \
                and words[i + 1]["s"] - words[i]["e"] <= 0.6
            if ok:
                run.append(i)
            elif run:
                found.append(run)
                run = []
        if run:
            found.append(run)
        for run in found:
            starts = run[0] == 0 or words[run[0] - 1]["w"].strip()[-1:] in ".?!…\n"
            if starts and len(run) >= 2:  # "Open Power BI": a sentence's first word is capitalised anyway
                run = run[1:]
            pairs.update(run[:2])  # groups of up to three words
    return pairs


def chunk(words: list[dict], words_per_caption: int, max_chars: int, gap: float = 0.5,
          keep: set | None = None) -> list[list[dict]]:
    """Group words into captions: at most N words / max_chars, breaking after punctuation and at pauses, never
    inside a kept phrase (`keep` holds indexes i: don't break between word i and i+1)."""
    keep = keep or set()
    idx = {id(w): i for i, w in enumerate(words)}
    chunks, cur = [], []
    for j, w in enumerate(words):
        if cur:
            joined = len(" ".join(x["w"] for x in cur + [w]))
            pause = w["s"] - cur[-1]["e"] > gap
            if len(cur) >= words_per_caption or joined > max_chars or pause:
                if j - 1 in keep and not pause:
                    k = len(cur) - 1  # the kept phrase starts at cur[k]
                    while k > 0 and idx[id(cur[k - 1])] in keep:
                        k -= 1
                    if k > 0:  # break before the phrase instead of inside it
                        chunks.append(cur[:k])
                        cur = cur[k:]
                    # else the phrase fills the caption on its own: let it run a little long
                else:
                    chunks.append(cur)
                    cur = []
        cur.append(w)
        if w["w"][-1:] in ENDS or w["w"].endswith(("…", "。", "،", "؟")):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    # no orphans: a sentence shouldn't end on one lonely word when the caption before it was cut by length
    ends = lambda c: c[-1]["w"][-1:] in ENDS
    for i in range(len(chunks) - 1):
        a, b = chunks[i], chunks[i + 1]
        if len(b) == 1 and len(a) >= 3 and not ends(a) and b[0]["s"] - a[-1]["e"] <= gap \
                and idx[id(a[-2])] not in keep:
            chunks[i + 1] = [a.pop()] + b
    return chunks


def _caption_text(ch, uppercase: bool) -> str:
    txt = " ".join(w["w"].strip() for w in ch)
    txt = re.sub(r"\s+", " ", txt).strip().rstrip(",;:")
    if txt.endswith(".") and not txt.endswith("..."):
        txt = txt[:-1]
    return txt.upper() if uppercase else txt

# ----------------------------------------------------------------------------- placing


def source_of(content: dict, clip: str) -> dict:
    """Media path and timing of a clip, to transcribe it and map its words onto the timeline."""
    _, seg = find_segment(content, clip)
    kind, m = material_index(content).get(seg.get("material_id"), (None, None))
    need(kind in ("videos", "audios") and m and m.get("path"),
         "Captions come from a video or audio clip; that clip has no sound file.")
    need(m.get("type") != "photo", "That clip is a photo; captions need a video or audio clip.")
    src = seg.get("source_timerange") or {}
    return {"path": m["path"], "src_in": (src.get("start") or 0) / US, "src_len": (src.get("duration") or 0) / US,
            "speed": float(seg.get("speed") or 1.0), "at": seg["target_timerange"]["start"] / US,
            "clip_end": (seg["target_timerange"]["start"] + seg["target_timerange"]["duration"]) / US,
            "clip": seg["id"][:8]}


def add(content, words=None, srt=None, clip=None, start=None, style="punchy", words_per_caption=None,
        max_chars=None, uppercase=None, highlight=None, highlight_color=None, animation=None,
        animation_duration=None, track=None, lead=0.05, hold=0.6, min_duration=0.35, source=None, until=None,
        size=None, bold=None, color=None, outline_color=None, outline_width=None, background_color=None,
        background_alpha=None, shadow=None, font=None, x=None, y=None, align=None, letter_spacing=None,
        keep_together=None) -> dict:
    """Place captions. Times in `words`/`srt` are in the media's own time; they are moved to the timeline by
    `start` (where media time 0 sits) or, when `source` (from source_of) is given, by that clip's placement."""
    need(words is not None or srt, "Give words=[...] with timings, srt=<file>, or a clip/path to transcribe.")
    need(words is None or not srt, "Give either words or srt, not both.")
    key = str(style or "punchy").strip().lower().replace("-", "_").replace(" ", "_")
    if key in STYLES:
        st = {k: v for k, v in STYLES[key].items() if k != "about"}
    else:  # a style learned from reference edits (style tool)
        from . import style as learned_styles
        st = learned_styles.caption_settings(str(style))
        if st is None:
            have = [x["name"] for x in learned_styles.listing()["styles"]]
            raise CapCutError(f"Unknown style '{style}'. Styles: {', '.join(STYLES)}"
                              + (f"; learned: {', '.join(have)}" if have else ""))
        key = str(style).strip()
        if st.get("font"):
            try:
                tl.eng.Font_type.from_name(st["font"])
            except Exception:
                st.pop("font")  # a font CapCut's catalog doesn't offer: keep the default font
        if st.get("animation"):
            for cand in (st["animation"], st["animation"].replace(" ", "_")):
                try:
                    vis._resolve(["text_intro"], cand)
                    st["animation"] = cand
                    break
                except CapCutError:
                    continue
            else:
                st["animation"] = None
    given = dict(size=size, bold=bold, color=color, outline_color=outline_color, outline_width=outline_width,
                 background_color=background_color, background_alpha=background_alpha, shadow=shadow, font=font,
                 x=x, y=y, align=align, letter_spacing=letter_spacing)
    st.update({k: v for k, v in given.items() if v is not None})
    wpc = int(words_per_caption if words_per_caption is not None else st.pop("words_per_caption"))
    st.pop("words_per_caption", None)
    mc = int(max_chars if max_chars is not None else st.pop("max_chars"))
    st.pop("max_chars", None)
    need(1 <= wpc <= 30, "words_per_caption must be between 1 and 30.")
    need(4 <= mc <= 200, "max_chars must be between 4 and 200.")
    up = bool(st.pop("uppercase", False) if uppercase is None else uppercase)
    st.pop("uppercase", None)
    hl_color = highlight_color or st.pop("highlight_color", "#FFE600")
    st.pop("highlight_color", None)
    anim = st.pop("animation", None) if animation is None else (animation or None)
    st.pop("animation", None)
    anim_d = float(animation_duration if animation_duration is not None else st.pop("animation_duration", 0.15))
    st.pop("animation_duration", None)
    lead, hold, min_d = float(lead), float(hold), float(min_duration)
    need(0 <= lead <= 1 and 0 <= hold <= 5 and 0.05 <= min_d <= 5, "lead 0-1 s, hold 0-5 s, min_duration 0.05-5 s.")
    if isinstance(highlight, str):
        highlight = [h for h in re.split(r"[,\s]+", highlight) if h]
    hot = {re.sub(r"\W", "", h).lower() for h in (highlight or []) if re.sub(r"\W", "", h)}

    ws = read_srt(srt) if srt else _clean_words(words)
    total = len(ws)
    if source:  # keep words heard inside the clip, mapped to timeline time
        a, b, spd, at = source["src_in"], source["src_in"] + source["src_len"], source["speed"], source["at"]
        ws = [dict(w, s=at + (max(w["s"], a) - a) / spd, e=at + (min(w["e"], b) - a) / spd)
              for w in ws if w["s"] < b - 0.05 and w["e"] > a + 0.05]
        limit = source["clip_end"]
    else:
        off = tl.to_us(start) / US if start is not None else 0.0
        need(off >= 0, "start can't be negative.")
        ws = [dict(w, s=w["s"] + off, e=w["e"] + off) for w in ws]
        limit = None
    if until is not None:  # e.g. the next voiceover line starts here: don't run into its captions
        limit = until if limit is None else min(limit, until)
    need(bool(ws), "No words fall inside that clip's part of the media (was it trimmed to a silent part?).")
    chunks = chunk(ws, wpc, mc, keep=keep_pairs(ws, keep_together))

    fps = float(content.get("fps") or 30.0)
    fr = lambda t: int(round(t * fps))
    placed, prev_end, label = [], 0, track
    for i, ch in enumerate(chunks):
        s = max(0.0, ch[0]["s"] - lead)
        nxt = chunks[i + 1][0]["s"] - lead if i + 1 < len(chunks) else None
        e = ch[-1]["e"] + hold
        if nxt is not None:
            e = min(e, nxt)
        e = max(e, s + min_d) if nxt is None or s + min_d <= nxt else max(e, nxt)
        if limit is not None:
            e = min(e, limit)
        f0, f1 = max(fr(s), prev_end), fr(e)
        if f1 <= f0:
            f1 = f0 + 1
        text = _caption_text(ch, up)
        if not text:
            continue
        is_hot = bool(hot) and any(re.sub(r"\W", "", w["w"]).lower() in hot for w in ch)
        kw = dict(st, color=hl_color if is_hot else st.get("color", "#FFFFFF"))
        r = tl.add_text(content, text, start=f0 / fps, duration=(f1 - f0) / fps,
                        track="new" if (i == 0 and label is None) else (label if label is not None else "new"),
                        **{k: v for k, v in kw.items() if k in TEXT_KEYS})
        label = r["track"]
        if anim:
            vis.animate(content, r["added"], anim, "in", min(anim_d, (f1 - f0) / fps))
        placed.append({"id": r["added"], "text": text, "start": round(f0 / fps, 3), "end": round(f1 / fps, 3)})
        prev_end = f1
    need(bool(placed), "Nothing to caption.")
    return {"captions": len(placed), "track": label, "style": key, "words": len(ws),
            **({"words_outside_clip": total - len(ws)} if source and total != len(ws) else {}),
            "first": placed[:3], "last": placed[-1],
            "note": f"One text clip per caption on track {label}; project(action='inspect') lists them all."}


def remove(content, track) -> dict:
    """Delete every text clip on one text track (e.g. the caption track 't1')."""
    need(track is not None and str(track).strip(), "Give the caption track, e.g. track='t1'.")
    label = str(track).strip().lower()
    need(label.startswith("t"), "Captions live on text tracks ('t0', 't1', ...).")
    trk = next((t for t in content.get("tracks", []) if t["type"] == "text" and tl.track_label(content, t) == label),
               None)
    need(trk is not None, f"No text track '{label}'.")
    ids = [s["id"] for s in trk["segments"]]
    refs = set().union(*(edit._refs(s) for s in trk["segments"])) if ids else set()
    for sid in ids:
        edit.delete(content, sid, _tidy=False)
    if trk in content["tracks"] and not trk["segments"]:
        content["tracks"].remove(trk)  # don't leave an empty caption track behind
    return {"removed": len(ids), "track": label, "cleaned_up": edit.prune_unused(content, refs)}


def styles() -> dict:
    return {"styles": {k: {"about": v["about"], **{x: y for x, y in v.items() if x != "about"}}
                       for k, v in STYLES.items()},
            "note": "Presets are starting points; any text setting can be passed to override them."}
