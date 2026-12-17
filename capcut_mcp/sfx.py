"""Sound effects from words (a whoosh for a transition, a soft click for a UI tap, a riser before a reveal), made on
this PC by earshot (github.com/Leonxlnx/earshot, MIT; what it renders is free to use, commercially too) and placed
on the timeline so the sound's loudest moment lands on the frame asked for.

earshot is optional and separate: it is found in the MCP's tools folder (~/.capcut-mcp/tools/sfx-venv), on PATH,
or at CAPCUT_EARSHOT. This module only calls its command line; nothing of earshot is bundled.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import config
from . import timeline as tl
from .timeline import need

GEN_VERSION = 1
INSTALL = ("Sound effects need earshot (free, MIT, CPU only, about 350 MB). Install it once in its own folder:\n"
           "  py -3.12 -m venv %USERPROFILE%\\.capcut-mcp\\tools\\sfx-venv\n"
           "  %USERPROFILE%\\.capcut-mcp\\tools\\sfx-venv\\Scripts\\python.exe -m pip install "
           "\"earshot @ git+https://github.com/Leonxlnx/earshot\"\n"
           "Or pass a sound file you have with timeline(action='add').")


def find_earshot() -> str | None:
    env = os.environ.get("CAPCUT_EARSHOT")
    if env:
        return env if Path(env).exists() else None
    for home in (config.DATA_DIR, Path.home() / ".capcut-mcp"):
        for rel in ("tools/sfx-venv/Scripts/earshot.exe", "tools/sfx-venv/bin/earshot",
                    "tools/tts-venv/Scripts/earshot.exe", "tools/tts-venv/bin/earshot"):
            p = home / rel
            if p.exists():
                return str(p)
    return shutil.which("earshot")


def _out_dir(folder: str | None) -> Path:
    if folder:
        p = Path(str(folder).strip().strip('"'))
        need(p.is_absolute(), "Give the full path of the folder for the sound files.")
    else:
        p = Path.home() / "Videos" / "CapCut MCP sound effects"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _meta(path) -> Path:
    """The note kept next to each made sound (what was asked, its peak); it also marks the file as an effect."""
    return Path(str(path) + ".sfx.json")


def _first_take(res: dict) -> dict:
    takes = res.get("takes") or []
    return takes[0] if takes and isinstance(takes[0], dict) else {}


def make(text: str, duration=None, sound: str | None = None, seed: int | None = None, lufs: float | None = None,
         folder: str | None = None) -> dict:
    """Render one sound effect -> {path, sound, duration, peak_s, also}. The same request is reused, not remade."""
    text = str(text or "").strip()
    need(text, "Say what the sound is, e.g. text='a fast whoosh' or 'a soft click'.")
    need(len(text) <= 300, "Describe the sound in under 300 characters.")
    exe = find_earshot()
    need(exe is not None, INSTALL)
    dur = None if duration in (None, "") else tl.to_us(duration) / tl.US
    need(dur is None or 0.05 <= dur <= 120, "duration must be between 0.05 and 120 seconds.")
    need(sound is None or re.fullmatch(r"[a-z0-9_]+/[a-z0-9_]+", str(sound)) is not None,
         "sound is a design id like 'whoosh/sweep' (from a result's 'also').")
    need(lufs is None or -40 <= float(lufs) <= -6, "lufs must be between -40 and -6.")
    key = hashlib.sha1(json.dumps([GEN_VERSION, text, dur, sound, seed, lufs]).encode()).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:32] or "sound"
    out = _out_dir(folder) / f"{slug}-{key}.wav"
    meta = _meta(out)
    if out.exists() and meta.exists():
        try:
            return {**json.loads(meta.read_text(encoding="utf-8")), "path": str(out), "reused": True}
        except ValueError:
            pass
    args = [exe, "make", text, "-o", str(out), "--no-loop", "--json"]
    if dur is not None:
        args += ["--dur", f"{dur:.3f}"]
    if sound:
        args += ["--sound", str(sound)]
    if seed is not None:
        args += ["--seed", str(int(seed))]
    if lufs is not None:
        args += ["--lufs", str(float(lufs))]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                           env=env, creationflags=config.NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise tl.CapCutError("earshot took more than 15 minutes; ask for a shorter sound.")
    err = (r.stderr or "").strip().splitlines()
    need(r.returncode == 0, f"earshot couldn't make it: {err[-1][:300] if err else 'no message'}")
    res: dict = {}
    txt = r.stdout or ""
    try:
        res = json.loads(txt[txt.index("{"):]) if "{" in txt else {}
    except ValueError:
        res = {}
    files = [f for f in (res.get("files") or []) if isinstance(f, str)]
    if not out.exists() and files and Path(files[0]).exists():
        shutil.move(files[0], out)
    need(out.exists(), "earshot finished but wrote no file.")
    take = _first_take(res)
    info = tl.probe(str(out))
    data = {"sound": res.get("sound") or take.get("sound"), "duration": round(float(info.get("duration") or 0), 3),
            "peak_s": round(float(take.get("peak_s") or 0.0), 3),
            "onset_s": round(float(take.get("onset_s") or 0.0), 3),
            "also": [a if isinstance(a, str) else a.get("id") for a in (res.get("also") or [])][:4],
            **({"not_in_sound": res["not_in_sound"]} if res.get("not_in_sound") else {}),
            **({"summary": str(res["summary"])[:300]} if res.get("summary") else {}), "request": text}
    meta.write_text(json.dumps(data), encoding="utf-8")
    return {**data, "path": str(out)}


def _is_sfx(content, seg) -> bool:
    m = tl.material_index(content).get(seg.get("material_id"), (None, {}))[1] or {}
    return bool(m.get("path")) and _meta(m["path"]).exists()


def place(content, item: dict, at=0, align: str = "peak", volume=None, track=None) -> dict:
    """Put a made sound on the timeline: align='peak' lands its loudest moment on `at` (a hit on the cut),
    'start' starts it at `at`. With no track, it goes on an audio track that holds sound effects and is free
    then, else on a new one, so effects never land on the music or voice tracks."""
    need(align in ("peak", "start"), "align must be 'peak' (the hit lands on 'at') or 'start'.")
    t = tl.to_us(at) / tl.US if at is not None else 0.0
    need(t >= 0, "at can't be negative.")
    lead = float(item.get("peak_s") or 0.0) if align == "peak" else 0.0
    start = max(0.0, t - lead)
    trimmed = round(lead - t, 3) if t < lead else 0.0  # a hit asked for before the sound's own build-up fits
    dur = float(item.get("duration") or 0)
    if track is None:
        a, b = tl.to_us(start), tl.to_us(start + max(dur - trimmed, 0.05))
        track = "new"
        for trk in tl.tracks_of(content, "audio"):
            if any(_is_sfx(content, s) for s in trk["segments"]) and not any(
                    a < s["target_timerange"]["start"] + s["target_timerange"]["duration"] - 1000
                    and s["target_timerange"]["start"] < b - 1000 for s in trk["segments"]):
                track = tl.track_label(content, trk)
                break
    r = tl.add_media(content, item["path"], start=start, track=track,
                     **({"source_in": trimmed} if trimmed else {}),
                     **({"volume": volume} if volume is not None else {}))
    return {"added": r["added"], "track": r["track"], "start": r["start"], "end": r["end"], "sound": item.get("sound"),
            "hit_at": round(t, 3) if align == "peak" else None, "file": item["path"],
            **({"also": item["also"]} if item.get("also") else {}),
            **({"note": f"The sound builds up for {lead}s before its hit, so its first {trimmed}s were left out to "
                        "land the hit on time."} if trimmed else {})}
