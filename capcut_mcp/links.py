"""Clips from a video link (a YouTube video or a finished livestream, or any site yt-dlp supports) without
downloading the whole video: read its chapters and most-replayed peaks, read its captions as a compact
transcript, then download only the parts chosen and build a CapCut project for each.

yt-dlp (github.com/yt-dlp/yt-dlp, Unlicense) is optional and separate: it is found at CAPCUT_YTDLP, in the
MCP's tools folder (~/.capcut-mcp/tools/yt-dlp.exe) or on PATH. This module only calls its command line.
Only clip videos you own or have permission to use; downloading may be against a site's terms otherwise.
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
from .timeline import need

INSTALL = ("Clips from links need yt-dlp (free, about 20 MB). Download yt-dlp.exe from "
           "https://github.com/yt-dlp/yt-dlp/releases/latest and save it as "
           "%USERPROFILE%\\.capcut-mcp\\tools\\yt-dlp.exe (or install it with 'winget install yt-dlp.yt-dlp').")
NOTE_RIGHTS = "Only clip videos you own or have permission to use."
H264 = "bv*[vcodec^=avc1][height<={h}]+ba[ext=m4a]/b[vcodec^=avc1][height<={h}]/bv*[height<={h}]+ba/b[height<={h}]/b"
PAD = 2.0          # seconds downloaded either side, so the cut can be exact in CapCut
MAX_CLIP = 600.0   # a clip is a part, not the video
MAX_SPAN = 1800.0  # transcript per call


def find_ytdlp() -> str | None:
    env = os.environ.get("CAPCUT_YTDLP")
    if env:
        return env if Path(env).exists() else None
    for home in (config.DATA_DIR, Path.home() / ".capcut-mcp"):
        for rel in ("tools/yt-dlp.exe", "tools/yt-dlp"):
            p = home / rel
            if p.exists():
                return str(p)
    return shutil.which("yt-dlp")


def find_deno() -> str | None:
    """The JavaScript runtime yt-dlp uses for YouTube (without it some streams, often H.264, are refused)."""
    for home in (config.DATA_DIR, Path.home() / ".capcut-mcp"):
        p = home / "tools" / "deno.exe"
        if p.exists():
            return str(p)
    return config.find_tool("deno")


def _ytdlp(args: list, timeout: int = 600) -> subprocess.CompletedProcess:
    exe = find_ytdlp()
    need(exe is not None, INSTALL)
    deno = find_deno()
    run = [exe, *(["--js-runtimes", f"deno:{deno}"] if deno else []), *args]
    if exe.lower().endswith((".cmd", ".bat")):  # a batch file would read < and > in a format filter as redirects
        run = " ".join('"' + str(x).replace('"', '""') + '"' for x in run)
    try:
        r = subprocess.run(run, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=config.NO_WINDOW)
    except subprocess.TimeoutExpired:
        need(False, f"yt-dlp took longer than {timeout // 60} minutes; try a shorter part or check the connection.")
    if r.returncode != 0:
        err = [ln for ln in (r.stderr or "").splitlines() if "ERROR" in ln] or (r.stderr or "").splitlines()[-3:]
        need(False, "yt-dlp failed: " + " ".join(err)[-600:] +
             " If the site changed, update yt-dlp (run yt-dlp.exe -U) and try again.")
    return r


def _ts(t: float) -> str:
    t = int(round(t))
    h, m, s = t // 3600, t // 60 % 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _secs(v, name: str) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    parts = str(v).strip().split(":")
    try:
        out = 0.0
        for p in parts:
            out = out * 60 + float(p)
        return out
    except ValueError:
        need(False, f"{name} must be seconds (90.5) or 'h:mm:ss' / 'mm:ss'.")


def _cache(vid: str) -> Path:
    p = config.DATA_DIR / "links" / re.sub(r"[^\w-]", "_", vid)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _url_key(url: str) -> Path:
    return config.DATA_DIR / "links" / "urls" / (hashlib.sha1(url.strip().encode()).hexdigest()[:16] + ".json")


def _load_info(url: str) -> dict:
    """The video's facts (cached per link): id, title, length, chapters, most-replayed, caption languages."""
    need(isinstance(url, str) and re.match(r"https?://", url.strip()), "url must be a full http(s) link.")
    key = _url_key(url)
    if key.is_file():
        return json.loads(key.read_text(encoding="utf-8"))
    d = json.loads(_ytdlp(["-J", "--no-playlist", "--no-warnings", url.strip()], 180).stdout)
    need(d.get("live_status") not in ("is_live", "is_upcoming"),
         "That stream is still live (or not started); clip it once it has ended.")
    lang = (d.get("language") or "en").split("-")[0]
    is_lang = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]+)*$")  # not live_chat, rechat, danmaku...
    auto = {k: v for k, v in (d.get("automatic_captions") or {}).items() if is_lang.match(k)}
    subs = {k: v for k, v in (d.get("subtitles") or {}).items()
            if is_lang.match(k) and k.split("-")[0] in (lang, "en")}
    info = {"id": d.get("id"), "url": url.strip(), "title": d.get("title"), "channel": d.get("channel") or d.get("uploader"),
            "duration": d.get("duration"), "width": d.get("width"), "height": d.get("height"),
            "chapters": [{"t": round(c["start_time"], 1), "title": c.get("title", "")} for c in d.get("chapters") or []],
            "heatmap": [[round(h["start_time"], 1), round(h["end_time"], 1), round(h["value"], 3)]
                        for h in d.get("heatmap") or []],
            "captions": {"own": sorted(subs), "auto": sorted(k for k in auto if k.split("-")[0] in (lang, "en"))},
            "language": lang}
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps(info), encoding="utf-8")
    return info


def _chapter(info: dict, t: float) -> str | None:
    name = None
    for c in info["chapters"]:
        if c["t"] <= t:
            name = c["title"]
    return name


def info(url: str, peaks: int = 8) -> dict:
    """What a link holds, cheaply: chapters and the most-replayed moments, no video downloaded."""
    inf = _load_info(url)
    dur = inf.get("duration") or 0
    hm = inf["heatmap"]
    top = []
    if hm:
        avg = sum(h[2] for h in hm) / len(hm)
        for i, (s, e, v) in sorted(enumerate(hm), key=lambda x: -x[1][2]):
            if len(top) >= max(1, min(int(peaks), 20)) or v < avg * 1.3:
                break
            p = {"from": _ts(s), "to": _ts(e), "score": v, "chapter": _chapter(inf, s)}
            if i in (0, len(hm) - 1):
                p["maybe"] = "the start or end of the video: viewers often just begin there or skip to it"
            top.append(p)
    out = {"title": inf["title"], "channel": inf["channel"], "length": _ts(dur), "length_s": dur,
           "chapters": [f"{_ts(c['t'])} {c['title']}" for c in inf["chapters"]],
           "most_replayed": top,
           "captions": "yes" if inf["captions"]["own"] or inf["captions"]["auto"] else "none",
           "next": "media(action='link_transcript', url, start, end) reads what is said around a moment; "
                   "media(action='link_clip', url, start, end) makes a CapCut project from that part.",
           "rights": NOTE_RIGHTS}
    if not hm:
        out["most_replayed"] = "not available for this video (too new, too few views, or not YouTube)"
    return out


def _parse_json3(data: dict) -> list[dict]:
    words = []
    for ev in data.get("events") or []:
        segs = ev.get("segs")
        if not segs or "tStartMs" not in ev:
            continue
        t0 = ev["tStartMs"]
        end = t0 + ev.get("dDurationMs", 0)
        segs = [sg for sg in segs if (sg.get("utf8") or "").strip()]
        for i, sg in enumerate(segs):
            s0 = t0 + sg.get("tOffsetMs", 0)
            s1 = t0 + segs[i + 1].get("tOffsetMs", 0) if i + 1 < len(segs) else end
            ws = sg["utf8"].split()
            total = sum(len(w) + 1 for w in ws)
            at = s0
            for w in ws:  # one word per seg (automatic captions) keeps its time; a line is spread by word length
                words.append({"w": w, "s": round(at / 1000, 3), "e": round(end / 1000, 3)})
                at += max(0, s1 - s0) * (len(w) + 1) / total
    words.sort(key=lambda w: w["s"])
    for a, b in zip(words, words[1:]):  # a word ends when the next begins (at most 1.2 s on)
        a["e"] = round(max(a["s"] + 0.08, min(a["e"], b["s"], a["s"] + 1.2)), 3)
    if words:
        words[-1]["e"] = round(min(words[-1]["e"], words[-1]["s"] + 1.2), 3)
    return words


def _words(url: str) -> tuple[list[dict], str]:
    inf = _load_info(url)
    f = _cache(inf["id"]) / "words.json"
    if f.is_file():
        d = json.loads(f.read_text(encoding="utf-8"))
        return d["words"], d["source"]
    own, auto = inf["captions"]["own"], inf["captions"]["auto"]
    need(own or auto, "This video has no captions to read. Clip it by its chapters and most-replayed moments, "
                      "or transcribe a downloaded part with captions(action='transcribe').")
    vl = inf.get("language") or "en"
    pick = lambda keys: sorted(keys, key=lambda k: (k.split("-")[0] != vl, not k.endswith("-orig"), k != vl, k))[0]  # noqa: E731
    lang, kind = (pick(own), "own") if own else (pick(auto), "auto")
    tmp = _cache(inf["id"]) / "subs"
    tmp.mkdir(exist_ok=True)
    flag = "--write-subs" if kind == "own" else "--write-auto-subs"
    _ytdlp(["--skip-download", flag, "--sub-langs", lang, "--sub-format", "json3", "--no-playlist",
            "--no-warnings", "-o", str(tmp / "c.%(ext)s"), inf["url"]], 300)
    got = sorted(tmp.glob("c.*.json3"))
    need(got, "yt-dlp returned no captions file for this video.")
    words = _parse_json3(json.loads(got[0].read_text(encoding="utf-8")))
    source = f"{'the uploader' if kind == 'own' else 'automatic'} captions ({lang})"
    f.write_text(json.dumps({"words": words, "source": source}), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    return words, source


def transcript(url: str, start=None, end=None) -> dict:
    """What is said between start and end (up to 30 minutes a call), one short line per phrase with its time."""
    words, source = _words(url)
    dur = _load_info(url).get("duration") or (words[-1]["e"] if words else 0)
    s = _secs(start, "start") or 0.0
    e = _secs(end, "end")
    e = min(dur, e if e is not None else s + MAX_SPAN, s + MAX_SPAN)
    need(e > s, "end must be after start.")
    lines, cur = [], []
    for w in (w for w in words if s <= w["s"] < e):
        if cur and (w["s"] - cur[-1]["e"] > 1.0 or len(cur) >= 14):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    out = {"part": [_ts(s), _ts(e)], "source": source,
           "lines": [f"{_ts(ln[0]['s'])} {' '.join(w['w'] for w in ln)}" for ln in lines]}
    if e < dur - 1:
        out["next_start"] = _ts(e)
    if not lines:
        out["note"] = "Nothing is said in this part (or the captions skip it)."
    return out


def _slug(text: str, n: int = 32) -> str:
    s = re.sub(r"[^\w\s-]", "", text or "clip").strip()
    return re.sub(r"\s+", " ", s)[:n].strip() or "clip"


def _part_path(inf: dict, a: float, b: float, folder: str | None) -> Path:
    if folder:
        root = Path(str(folder).strip().strip('"'))
        need(root.is_absolute(), "Give the full path of the folder for the clips.")
    else:
        root = Path.home() / "Videos" / "CapCut MCP clips"
    return root / _slug(f"{inf['title']} {inf['id']}", 60) / f"{int(a)}-{int(round(b))}.mp4"


def _span(inf: dict, start: float, end: float) -> tuple[float, float]:
    dur = inf.get("duration")
    if dur:
        end = min(end, dur)
    return max(0.0, start - PAD), (end + PAD if not dur else min(dur, end + PAD))


def _made_before(name: str, url: str, s: float, e: float, height, folder) -> dict | None:
    """A retry after an AI app gave up waiting: the project is there with this very part, so return it."""
    from .project import Project, CapCutError
    try:
        proj = Project.open(name)
    except CapCutError:
        return None
    inf = _load_info(url)
    f = str(_part_path(inf, *_span(inf, s, e), folder))
    def norm(p):  # the same file however it is spelled (C:\\Users\\RUNNER~1 vs C:\\Users\\runneradmin)
        try:
            return os.path.normcase(str(Path(p).resolve()))
        except (OSError, ValueError):
            return os.path.normcase(str(p))
    content = proj.load()
    used = {norm(m["path"]) for k in ("videos", "audios") for m in content.get("materials", {}).get(k, [])
            if m.get("path")}
    if norm(f) not in used:
        return None
    return {"project": proj.name, "part": [_ts(s), _ts(e)], "file": f, "already_made": True,
            "notes": ["This clip was already made (an earlier call finished after the app stopped waiting)."]}


def download(url: str, start: float, end: float, height: int = 1080, folder: str | None = None) -> dict:
    """Only that part of the video (with a little extra either side), as H.264 mp4 where the site offers it."""
    inf = _load_info(url)
    dur = inf.get("duration")
    need(end - start >= 1, "A clip must be at least 1 second long.")
    need(end - start <= MAX_CLIP, f"A clip can be at most {int(MAX_CLIP // 60)} minutes; pick a shorter part.")
    need(dur is None or start < dur, f"start is past the end of the video ({_ts(dur or 0)}).")
    a, b = _span(inf, start, end)
    out = _part_path(inf, a, b, folder)
    out.parent.mkdir(parents=True, exist_ok=True)
    fell_back = converted = False
    if not out.is_file():
        ff = config.find_tool("ffmpeg")
        need(ff is not None, "This needs ffmpeg. Install it with 'winget install Gyan.FFmpeg' and restart.")
        h = max(240, min(int(height or 1080), 2160))
        part = out.with_name(out.stem + ".dl.mp4")
        base = ["--download-sections", f"*{a:.2f}-{b:.2f}", "--merge-output-format", "mp4",
                "--ffmpeg-location", str(Path(ff).parent), "--no-playlist", "--no-warnings", "--force-overwrites",
                "-o", str(part), inf["url"]]
        try:
            _ytdlp(["-f", H264.format(h=h), *base], 900)
        except Exception:  # some sites refuse some streams (YouTube without a JS runtime): take what it serves
            _ytdlp(["-f", f"bv*[height<={h}]+ba/b[height<={h}]/b", *base], 900)
            fell_back = True
        need(part.is_file(), "yt-dlp finished but no file was written.")
        converted = _to_h264(ff, part, out)
    res = {"file": str(out), "file_start": a, "file_end": b}
    if fell_back:
        res["note"] = ("The site refused its H.264 stream, so another was downloaded" +
                       (" and converted on this PC (slower)." if converted else ".") +
                       ("" if find_deno() else " For YouTube, installing deno usually fixes this (see the Setup check)."))
    return res


def _to_h264(ff: str, src: Path, out: Path) -> bool:
    """Keep H.264/AAC as it is; convert anything else (AV1, VP9, Opus) so CapCut opens it everywhere."""
    pr = config.find_tool("ffprobe")
    codecs = ""
    if pr:
        r = subprocess.run([pr, "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(src)],
                           capture_output=True, text=True, timeout=60, creationflags=config.NO_WINDOW)
        codecs = r.stdout
    if "h264" in codecs and ("aac" in codecs or codecs.count("\n") < 2):
        src.replace(out)
        return False
    tmp = out.with_name(out.stem + ".enc.mp4")
    r = subprocess.run([ff, "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                        str(tmp)], capture_output=True, text=True, timeout=1800, creationflags=config.NO_WINDOW)
    need(r.returncode == 0 and tmp.is_file(), "Converting the part to H.264 failed: " + (r.stderr or "")[-300:])
    tmp.replace(out)
    src.unlink(missing_ok=True)
    return True


def clip(url: str, start, end, project: str | None = None, ratio: str = "9:16", frame: str = "fit_blur",
         captions: bool = True, caption_style: str | None = None, height: int = 1080, folder: str | None = None) -> dict:
    """Download one part and build a CapCut project from it: the part cut exactly, framed for the ratio, and
    (when the video has captions) word-timed captions from them, with no transcribing."""
    from . import captions as cap
    from . import edit
    from . import timeline as tl
    from . import visual as vis
    from .project import RATIOS, create_project

    s, e = _secs(start, "start"), _secs(end, "end")
    need(s is not None and e is not None, "Give start and end of the part to clip.")
    need(e > s, "end must be after start.")
    need(ratio in RATIOS, f"ratio must be one of {', '.join(RATIOS)}.")
    fr = str(frame or "fit_blur").lower()
    need(fr in ("fit_blur", "fit", "fill"), "frame must be fit_blur, fit or fill.")
    inf = _load_info(url)
    name = project or f"{_slug(inf['title'], 28)} {_ts(s).replace(':', '-')}"
    done = _made_before(name, url, s, e, height, folder)
    if done:
        return done
    notes, words, wsrc = [], [], None
    if captions and (inf["captions"]["own"] or inf["captions"]["auto"]):
        try:
            all_words, wsrc = _words(url)
            words = [dict(w, s=round(w["s"] - s, 3), e=round(min(w["e"], e) - s, 3))
                     for w in all_words if s <= w["s"] < e]
        except Exception as ex:  # the clip matters more than its captions
            notes.append(f"Captions could not be read ({str(ex)[:160]}); captions(action='add', project, clip) "
                         "transcribes the part instead.")
    got = download(url, s, e, height, folder)
    if got.get("note"):
        notes.append(got["note"])
    w, h = RATIOS[ratio]
    proj = create_project(name, w, h, 30.0)
    with proj.edit_lock():
        content = proj.load()
        src_in = round(s - got["file_start"], 3)
        added = tl.add_media(content, got["file"], start=0, source_in=src_in, source_out=round(src_in + (e - s), 3))
        cid = added["added"]
        got_len = added.get("end", e - s) - added.get("start", 0)
        if got_len < (e - s) - 0.1:
            notes.append(f"The site sent a shorter part than asked: the clip is {got_len:.1f}s, not {e - s:.1f}s.")
        vw, vh = inf.get("width") or 16, inf.get("height") or 9
        canvas_tall = h / w > vh / vw + 0.01
        if fr == "fill" and abs(h / w - vh / vw) > 0.01:
            cover = max((h / w) / (vh / vw), (vh / vw) / (h / w))
            edit.set_props(content, cid, scale=round(cover, 3))
            notes.append("Filled the frame by cropping the sides; check that the people stay in view "
                         "(media frames on the file, then timeline set x or motion to move it).")
        elif fr == "fit_blur" and abs(h / w - vh / vw) > 0.01:
            vis.background(content, cid, mode="blur", blur=0.375)
            notes.append("The whole picture fits, with a blurred copy behind it" +
                         (" above and below." if canvas_tall else " at the sides."))
        cap_info = None
        if words:
            r = cap.add(content, words=words, start=0, style=caption_style or "punchy", until=round(e - s, 3))
            cap_info = {"captions": r.get("captions", r.get("added")), "from": wsrc}
            if "automatic" in cap_info["from"]:
                notes.append("Captions come from the site's automatic captions: read them in CapCut and fix "
                             "misheard words with text(action='replace').")
        saved = proj.save(content, reason="media.link_clip")
    out = {"project": proj.name, "part": [_ts(s), _ts(e)], "length_s": round(e - s, 2), "file": got["file"],
           "clip": cid, "size": f"{w}x{h}", "frame": fr, **({"captions": cap_info} if cap_info else {}),
           "notes": notes + ["Open the project in CapCut to watch it, then Export.", NOTE_RIGHTS], **saved}
    if captions and not words and not any("could not be read" in n for n in notes):
        out["notes"].insert(0, "No captions: the video has none here. captions(action='add', project, clip) "
                               "transcribes the part.")
    return out
