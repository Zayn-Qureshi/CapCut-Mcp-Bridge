"""Voiceover: script -> speech with Kokoro (local, free), levelled for video, optionally fitted to a length, with
word timings aligned to the script (so captions spell names exactly as written). Lines can be placed on the
timeline in one go, each at a time or on a clip, and captioned.

Defaults (voice, pace, loudness) are suggestions; every one can be changed.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import subprocess
import threading
import uuid
from pathlib import Path

from . import captions as cap
from . import config
from . import timeline as tl
from .project import CapCutError
from .timeline import US, find_segment, need

LANGS = {"a": "en-us", "b": "en-gb", "e": "es", "f": "fr-fr", "h": "hi", "i": "it", "j": "ja", "p": "pt-br",
         "z": "cmn"}
LANG_NAMES = {"a": "English (US)", "b": "English (UK)", "e": "Spanish", "f": "French", "h": "Hindi",
              "i": "Italian", "j": "Japanese", "p": "Portuguese (BR)", "z": "Chinese"}
# (longest gap kept as is, what a longer gap is shortened to), in seconds; "slow" keeps Kokoro's own pauses
PAUSES = {"tight": (0.2, 0.12), "natural": (0.3, 0.22), "slow": (9.0, 9.0)}
DEFAULT_VOICE = "am_liam"
MAX_CHARS = 5000
GEN_VERSION = 2  # bump when the way audio is made changes, so older files aren't reused

_RUNNER = r'''
import json, re, subprocess, sys
import numpy as np, soundfile as sf
from kokoro_onnx import Kokoro
job = json.load(open(sys.argv[1], encoding="utf-8"))
k = Kokoro(job["model"], job["voices"])
asr = None
if job.get("align"):
    try:
        from faster_whisper import WhisperModel
        asr = WhisperModel("base.en" if job["lang"].startswith("en") else "base", device="cpu", compute_type="int8",
                           download_root=job["whisper_root"])
    except Exception:
        asr = None
norm = lambda s: re.sub(r"[^\w]", "", s.lower())

def squeeze(a, sr, max_gap, keep):
    """Shorten silences longer than max_gap to keep seconds; trim the head and tail to 30 ms."""
    win = int(0.01 * sr)
    env = np.array([np.abs(a[i:i + win]).max() for i in range(0, len(a), win)])
    q = env < 0.012
    out, i, n = [], 0, len(env)
    while i < n:
        j = i
        while j < n and q[j] == q[i]:
            j += 1
        seg = a[i * win: j * win]
        if q[i]:
            if i == 0 or j == n:
                seg = seg[:int(0.03 * sr)]
            elif len(seg) > int(max_gap * sr):
                seg = seg[:int(keep * sr)]
        out.append(seg)
        i = j
    return np.concatenate(out) if out else a
out = []
for it in job["items"]:
    speed, fit = it["speed"], it.get("fit")
    def make(sp):
        a, sr = k.create(it["text"], voice=it["voice"], speed=sp, lang=job["lang"])
        return squeeze(np.asarray(a, np.float32), sr, *it["pause"]), sr
    a, sr = make(speed)
    if fit:
        for _ in range(5):  # speed changes the length roughly in proportion: converge on the target
            d = len(a) / sr
            if abs(d - fit) < 0.08:
                break
            new = float(np.clip(speed * d / fit, it["min_speed"], it["max_speed"]))
            if abs(new - speed) < 0.005:
                break
            speed = new
            a, sr = make(speed)
    raw = it["out"] + ".raw.wav"
    sf.write(raw, a, sr)
    subprocess.run([job["ffmpeg"], "-nostdin", "-v", "error", "-y", "-i", raw, "-af",
                    f"loudnorm=I={job['lufs']}:TP=-1.5:LRA=7", "-ar", "48000", "-ac", "1", it["out"]],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        import os; os.remove(raw)
    except OSError:
        pass
    a, sr = sf.read(it["out"], dtype="float32")
    dur = len(a) / sr
    words, aligned = [], False
    script = it["text"].split()
    if asr is not None:
        a16 = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)
        segs, _ = asr.transcribe(a16, word_timestamps=True, language=job["lang"][:2] if job["lang"] != "cmn" else "zh",
                                 beam_size=5)
        toks = [(norm(w.word), w.start, w.end) for s in segs for w in (s.words or []) if norm(w.word)]
        j, ok = 0, True
        for w in script:
            t, got, s0, e0 = norm(w), "", None, None
            if not t:
                continue
            while j < len(toks) and len(got) < len(t):
                got += toks[j][0]; s0 = toks[j][1] if s0 is None else s0; e0 = toks[j][2]; j += 1
            if s0 is None:
                ok = False; break
            words.append({"w": w, "s": round(s0, 3), "e": round(e0, 3)})
        aligned = ok and len(words) == len([w for w in script if norm(w)])
    if not aligned:  # estimate: spread the words over the speech by length
        words, total, t = [], sum(len(w) + 1 for w in script), 0.05
        span = max(dur - 0.1, 0.1)
        for w in script:
            d = span * (len(w) + 1) / total
            words.append({"w": w, "s": round(t, 3), "e": round(t + d * 0.9, 3)}); t += d
    out.append({"path": it["out"], "duration": round(dur, 3), "speed": round(speed, 3), "words": words,
                "aligned": aligned})
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
'''


def _models() -> tuple[Path, Path] | None:
    for home in (config.DATA_DIR, Path.home() / ".capcut-mcp"):
        m = home / "tools" / "models"
        if (m / "kokoro-v1.0.onnx").exists() and (m / "voices-v1.0.bin").exists():
            return m / "kokoro-v1.0.onnx", m / "voices-v1.0.bin"
    return None


def _python() -> str | None:
    env = os.environ.get("CAPCUT_TTS_PYTHON")
    if env:
        return env if Path(env).exists() else None
    return cap.whisper_python()


def _setup_help() -> str:
    return ("Voiceover needs Kokoro TTS (free, runs on this PC). Set it up once: create a Python venv at "
            "~/.capcut-mcp/tools/tts-venv, run '<that python> -m pip install kokoro-onnx soundfile faster-whisper', "
            "and put kokoro-v1.0.onnx and voices-v1.0.bin (from github.com/thewh1teagle/kokoro-onnx releases) in "
            "~/.capcut-mcp/tools/models. Or use your own recording with timeline(action='add').")


def voices() -> dict:
    """The voices in the installed voice pack, grouped by language."""
    m = _models()
    names = []
    if m:
        try:
            import zipfile
            with zipfile.ZipFile(m[1]) as z:
                names = sorted(n[:-4] for n in z.namelist() if n.endswith(".npy"))
        except Exception:
            names = []
    if not names:
        names = ["af_heart", "af_bella", "af_nicole", "am_liam", "am_michael", "am_adam", "bf_emma", "bm_george"]
    groups: dict[str, list] = {}
    for n in names:
        g = LANG_NAMES.get(n[:1], "Other")
        groups.setdefault(g, []).append({"voice": n, "gender": {"f": "female", "m": "male"}.get(n[1:2], "?")})
    return {"installed": m is not None, "default": DEFAULT_VOICE, "voices": groups,
            "note": "Voice names start with a language letter (a = US English, b = UK English, ...) and f/m."}


def _out_dir(folder: str | None) -> Path:
    if folder:
        p = Path(str(folder).strip().strip('"'))
        need(p.is_absolute(), "Give the full path of the folder for the voice files.")
    else:
        p = Path.home() / "Videos" / "CapCut MCP voiceovers"
    p.mkdir(parents=True, exist_ok=True)
    return p


def make(lines: list[dict], voice: str | None = None, speed: float | None = None, pauses: str | None = None,
         lufs: float | None = None, folder: str | None = None, align: bool = True, min_speed: float = 0.95,
         max_speed: float = 1.3) -> list[dict]:
    """Synthesize lines -> [{path, duration, speed, words, aligned}]. Each line: {text, voice?, speed?, fit?}.
    Files are reused when the same line was made before (same text, voice, speed, fit, pauses, loudness)."""
    need(isinstance(lines, list) and lines, "Give text, or lines=[{'text': ...}, ...].")
    need(len(lines) <= 200, "At most 200 lines per call.")
    voice = (voice or DEFAULT_VOICE).strip().lower()
    pz = (pauses or "natural").strip().lower()
    need(pz in PAUSES, f"pauses must be one of {', '.join(PAUSES)}.")
    lufs = -16.0 if lufs is None else float(lufs)
    need(-30 <= lufs <= -8, "lufs must be between -30 and -8 (-16 suits speech in social videos, -14 is louder).")
    min_speed, max_speed = float(min_speed), float(max_speed)
    need(0.5 <= min_speed <= max_speed <= 2.0, "min_speed/max_speed must be between 0.5 and 2.0, min first.")
    items, langs = [], set()
    out_dir = _out_dir(folder)
    for i, ln in enumerate(lines):
        need(isinstance(ln, dict), f"lines[{i}] must be like {{'text': 'Hello there.'}}.")
        text = re.sub(r"\s+", " ", str(ln.get("text", ""))).strip()
        need(bool(text), f"lines[{i}] has no text.")
        need(len(text) <= MAX_CHARS, f"lines[{i}] is over {MAX_CHARS} characters; split it into several lines.")
        v = str(ln.get("voice") or voice).strip().lower()
        need(re.fullmatch(r"[a-z]{2}_[a-z]+", v) is not None and v[:1] in LANGS,
             f"Unknown voice '{v}'. See voiceover(action='voices').")
        sp = float(ln.get("speed") or speed or 1.0)
        need(0.5 <= sp <= 2.0, "speed must be between 0.5 and 2.0 (1 = normal).")
        fit = ln.get("fit")
        fit = None if fit in (None, False, 0) else float(fit)
        need(fit is None or 0.5 <= fit <= 600, f"lines[{i}] fit must be between 0.5 and 600 seconds.")
        langs.add(LANGS[v[:1]])
        key = hashlib.sha1(json.dumps([GEN_VERSION, text, v, sp, fit, pz, lufs, min_speed, max_speed]).encode()).hexdigest()[:12]
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower())[:32].strip("-") or "line"
        items.append({"text": text, "voice": v, "speed": sp, "fit": fit, "pause": PAUSES[pz],
                      "min_speed": min_speed, "max_speed": max_speed,
                      "out": str(out_dir / f"{slug}-{key}.wav"), "lang": LANGS[v[:1]]})
    need(len(langs) == 1, "Use voices of one language per call (they need different pronunciation rules).")
    lang = langs.pop()
    todo = [it for it in items if not (Path(it["out"]).exists() and Path(it["out"] + ".json").exists())]
    if todo:
        models, py = _models(), _python()
        need(models is not None and py is not None, _setup_help())
        ff = config.find_tool("ffmpeg")
        need(ff is not None, "Voiceover needs ffmpeg. Install it with 'winget install Gyan.FFmpeg' and restart.")
        job = {"model": str(models[0]), "voices": str(models[1]), "items": todo, "lang": lang, "lufs": lufs,
               "ffmpeg": ff, "align": bool(align), "whisper_root": str(cap._models_root())}
        tmp = config.DATA_DIR / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        tag = f"{os.getpid()}-{threading.get_ident()}-{uuid.uuid4().hex[:6]}"
        jf, of = tmp / f"tts-{tag}.json", tmp / f"tts-{tag}-out.json"
        jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        try:
            r = subprocess.run([py, "-I", "-c", _RUNNER, str(jf), str(of)], capture_output=True, text=True,
                               timeout=3600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise CapCutError("Making the voiceover took over an hour and was stopped; try fewer or shorter lines.")
        finally:
            jf.unlink(missing_ok=True)
        if r.returncode != 0 or not of.exists():
            err = (r.stderr or "").strip().splitlines()
            if "ModuleNotFoundError" in (r.stderr or ""):
                raise CapCutError(_setup_help())
            if "voice" in (r.stderr or "").lower() and ("not found" in (r.stderr or "").lower() or "KeyError" in (r.stderr or "")):
                raise CapCutError("That voice isn't in the installed voice pack. See voiceover(action='voices').")
            raise CapCutError(f"Making the voiceover failed: {err[-1] if err else 'no output'}")
        made = json.loads(of.read_text(encoding="utf-8"))
        of.unlink(missing_ok=True)
        for m in made:
            Path(m["path"] + ".json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    res = []
    for it in items:
        m = json.loads(Path(it["out"] + ".json").read_text(encoding="utf-8"))
        note = None
        if it["fit"] and m["duration"] > it["fit"] + 0.25:
            note = (f"Too long for {it['fit']}s even at {max_speed}x: it runs {m['duration']}s. Shorten the text "
                    "(about 2.5 words per second).")
        elif it["fit"] and it["fit"] - m["duration"] > 1.0:
            note = (f"Runs {m['duration']}s of a {it['fit']}s slot, leaving {round(it['fit'] - m['duration'], 1)}s "
                    "quiet before the cut. Fine for a pause; add words to fill it.")
        res.append({**m, "text": it["text"], "voice": it["voice"], **({"note": note} if note else {})})
    return res


CAPTION_FIXED = ("content", "words", "srt", "clip", "start", "source", "until", "track", "style", "highlight",
                 "highlight_color", "keep_together")


def _caption_opts(opts) -> dict:
    if opts in (None, "", {}):
        return {}
    if isinstance(opts, str):
        try:
            opts = json.loads(opts)
        except ValueError:
            raise CapCutError("caption_options must be like {'color': '#FFFFFF', 'size': 9}.")
    need(isinstance(opts, dict), "caption_options must be like {'color': '#FFFFFF', 'size': 9}.")
    allowed = [p for p in inspect.signature(cap.add).parameters if p not in CAPTION_FIXED]
    bad = sorted(k for k in opts if k not in allowed)
    need(not bad, f"caption_options can't set {', '.join(bad)}. It takes: {', '.join(allowed)}")
    return {k: v for k, v in opts.items() if v is not None}


def _is_voice(content, seg) -> bool:
    m = tl.material_index(content).get(seg.get("material_id"), (None, {}))[1] or {}
    return bool(m.get("path")) and os.path.exists(str(m["path"]) + ".json")


def _free_audio_track(content, spans) -> str:
    """The first audio track with room for every (start, end) span among those holding voiceover (then empty
    ones); never a track with music, sound effects or other audio. 'new' when none has room."""
    def free(trk):
        for a, b in spans:
            for s in trk["segments"]:
                st, d = s["target_timerange"]["start"], s["target_timerange"]["duration"]
                if a < st + d - 1000 and st < b - 1000:
                    return False
        return True
    tracks = tl.tracks_of(content, "audio")
    voiced = [t for t in tracks if t["segments"] and all(_is_voice(content, s) for s in t["segments"])]
    empty = [t for t in tracks if not t["segments"]]
    for trk in voiced + empty:
        if free(trk):
            return tl.track_label(content, trk)
    return "new"


def place(content, items: list[dict], track=None, volume=None, captions=None, caption_style=None,
          caption_track=None, caption_highlight=None, caption_highlight_color=None, caption_options=None,
          keep_together=None) -> dict:
    """Add made voice files at their times; optionally caption them with the script's own words."""
    copts = _caption_opts(caption_options)
    if track is None:
        track = _free_audio_track(content, [(tl.to_us(it["at"]), tl.to_us(it["at"]) + tl.to_us(it["duration"]))
                                            for it in items])
    placed, label, cap_label, n_caps = [], track, caption_track, 0
    for i, it in enumerate(items):
        r = tl.add_media(content, it["path"], start=it["at"], track=label,
                         **({"volume": volume} if volume is not None else {}))
        label = r["track"]
        p = {"id": r["added"], "text": it["text"][:60], "start": r["start"], "end": r["end"], "speed": it["speed"],
             **({"note": it["note"]} if it.get("note") else {})}
        if captions:
            nxt = items[i + 1]["at"] - 0.05 if i + 1 < len(items) else None
            c = cap.add(content, words=it["words"], start=it["at"], style=caption_style or "punchy",
                        track=cap_label, until=nxt, highlight=caption_highlight,
                        highlight_color=caption_highlight_color, keep_together=keep_together, **copts)
            cap_label, n_caps = c["track"], n_caps + c["captions"]
        placed.append(p)
    return {"lines": placed, "track": label, **({"captions": n_caps, "caption_track": cap_label} if captions else {})}


def resolve_at(content, line: dict, i: int, prev_end: float | None) -> tuple[float, float | None]:
    """Where a line goes and how long it may be: 'at' seconds, or a clip ref ('v0:3') = that clip's start, with
    fit=true meaning the clip's length minus a short breath."""
    at, fit = line.get("at"), line.get("fit")
    clip_len = None
    if isinstance(at, str) and (re.fullmatch(r"\s*[a-zA-Z]\d+:\d+\s*", at) or
                                (len(at.strip()) >= 6 and not re.fullmatch(r"[\d.:,s ]+", at.strip()))):
        _, seg = find_segment(content, at)
        clip_len = seg["target_timerange"]["duration"] / US
        at = seg["target_timerange"]["start"] / US
    elif at is None:
        at = prev_end + 0.15 if prev_end is not None else 0.0
    else:
        at = tl.to_us(at) / US
    need(at >= 0, f"lines[{i}] 'at' can't be negative.")
    if fit is True or (isinstance(fit, str) and fit.strip().lower() in ("true", "clip", "shot")):
        need(clip_len is not None, f"lines[{i}] fit=true needs 'at' to be a clip (like 'v0:2') to fit to.")
        fit = max(0.5, clip_len - 0.3)
    return at, (None if fit in (None, False, 0, "false") else float(fit))
