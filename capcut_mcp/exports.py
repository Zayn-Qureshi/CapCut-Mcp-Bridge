"""Checking an export you made in CapCut. The MCP never drives CapCut's window: you press Export,
then this reads the file and compares it with the project."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from . import config
from .project import CapCutError, Project, compute_duration

DEFAULT_EXPORT_DIR = config.CAPCUT_HOME / "Videos"
MEDIA_EXT = {".mp4", ".mov", ".mkv", ".webm", ".gif", ".mp3", ".wav", ".m4a", ".aac"}


def export_dirs(folder: str | None = None) -> list[Path]:
    if folder:
        return [Path(folder)]
    dirs = [Path(p) for p in os.environ.get("CAPCUT_EXPORT_DIR", "").split(os.pathsep) if p]
    return dirs + [DEFAULT_EXPORT_DIR]


def find(project: str, folder: str | None = None) -> list[Path]:
    """Exports whose file name starts with the project name, newest first ('name', 'name(1)', 'name_v2'...)."""
    low = project.lower()
    hits = []
    for d in export_dirs(folder):
        if not d.is_dir():
            continue
        # CapCut saves each export in a folder named after the project (Videos\<project>\<project>.mp4)
        for sub in [d] + [x for x in d.iterdir() if x.is_dir() and x.name.lower() == low]:
            hits += [p for p in sub.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_EXT
                     and p.stem.lower().startswith(low)]
    return sorted(hits, key=lambda p: p.stat().st_mtime, reverse=True)


def _ffprobe(path: Path) -> dict:
    exe = config.find_tool("ffprobe")
    if not exe:
        raise CapCutError("ffprobe not found. Install FFmpeg (winget install Gyan.FFmpeg).")
    out = subprocess.run([exe, "-v", "error", "-show_entries",
                          "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60, creationflags=config.NO_WINDOW)
    if out.returncode != 0:
        return {}
    return json.loads(out.stdout or "{}")


def _audio_peak(path: Path) -> float | None:
    exe = config.find_tool("ffmpeg")
    if not exe:
        return None
    out = subprocess.run([exe, "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "volumedetect", "-f", "null",
                          "-"], capture_output=True, text=True, timeout=300, creationflags=config.NO_WINDOW)
    for line in out.stderr.splitlines():
        if "max_volume:" in line:
            try:
                return float(line.split("max_volume:")[1].split("dB")[0])
            except ValueError:
                return None
    return None


def _contact_sheet(path: Path, duration: float, frames: int, project: str) -> str | None:
    """One image with `frames` evenly spaced frames (time printed on each), for the AI or you to look at."""
    exe = config.find_tool("ffmpeg")
    if not exe or frames <= 0 or duration <= 0:
        return None
    import io
    from PIL import Image, ImageDraw
    frames = min(int(frames), 12)
    times = [duration * (i + 0.5) / frames for i in range(frames)]
    shots = []
    for t in times:
        r = subprocess.run([exe, "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=480:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                           capture_output=True, timeout=60, creationflags=config.NO_WINDOW)
        if r.returncode == 0 and r.stdout:
            im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
            ImageDraw.Draw(im).rectangle([0, 0, 70, 22], fill=(0, 0, 0))
            ImageDraw.Draw(im).text((6, 5), f"{t:.2f}s", fill=(255, 255, 255))
            shots.append(im)
    if not shots:
        return None
    cols = 1 if len(shots) == 1 else 2 if len(shots) <= 4 else 3
    rows = -(-len(shots) // cols)
    w, h = shots[0].size
    sheet = Image.new("RGB", (cols * w, rows * h))
    for i, im in enumerate(shots):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    out_dir = config.DATA_DIR / "previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{project}.png"
    sheet.save(dest)
    return str(dest)


def check(project: str, folder: str | None = None, file: str | None = None, frames: int = 4) -> dict:
    """Find the newest export of `project` and compare it with the project."""
    proj = Project.open(project)
    content = proj.load()
    if file:
        path = Path(file)
        if not path.exists():
            raise CapCutError(f"No file at {file}.")
        if path.is_dir() or path.suffix.lower() not in {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".gif"}:
            raise CapCutError(f"'{path.name}' is not a video file. Give the exported .mp4/.mov, or leave file out "
                              "to find the newest export.")
    else:
        hits = find(proj.name, folder)
        if not hits:
            where = ", ".join(str(d) for d in export_dirs(folder))
            raise CapCutError(f"No export of '{proj.name}' found in {where}. Export it in CapCut "
                              "(Export button, top right), or pass folder=... if you saved it elsewhere.")
        path = hits[0]

    # still being written? (size changes, or the file can't be read yet)
    s1 = path.stat().st_size
    time.sleep(1.0)
    if path.stat().st_size != s1:
        return {"file": str(path), "status": "still_exporting", "note": "CapCut is still writing it. Check again soon."}
    info = _ffprobe(path)
    if not info.get("format"):
        return {"file": str(path), "status": "unreadable",
                "note": "The file can't be read yet; CapCut may still be exporting, or the export failed."}

    fmt_ = info["format"]
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float(fmt_.get("duration") or 0)
    want = compute_duration(content) / 1e6
    cv = content.get("canvas_config", {})
    issues = []
    if abs(dur - want) > max(0.1, 2 / float(content.get("fps") or 30)):
        issues.append(f"length {dur:.2f}s but the project is {want:.2f}s")
    if v and (cv.get("width"), cv.get("height")) != (v.get("width"), v.get("height")):
        ratio_ok = cv.get("width") and v.get("height") and \
            abs(cv["width"] / cv["height"] - v["width"] / v["height"]) < 0.01
        if not ratio_ok:
            issues.append(f"frame {v.get('width')}x{v.get('height')} but the project is {cv.get('width')}x{cv.get('height')}")
    # exported before the last change the MCP made?
    # snapshot ids are the save time ("20261215-124003-401"); the file's own mtime is the old content's
    last_edit = None
    if proj.snapshot_dir.exists():
        for sp in proj.snapshot_dir.glob("*.json"):
            try:
                t = time.mktime(time.strptime(sp.stem[:15], "%Y%m%d-%H%M%S")) + int(sp.stem[16:19]) / 1000
            except (ValueError, IndexError):
                continue
            last_edit = max(last_edit or 0, t)
    if last_edit and path.stat().st_mtime < last_edit:
        issues.append("exported before the latest MCP edit; export again to include it")
    peak = _audio_peak(path) if a else None
    has_audio_clips = any(t["type"] == "audio" and t["segments"] for t in content["tracks"])
    if has_audio_clips and (a is None or (peak is not None and peak < -60)):
        issues.append("the export is silent but the project has audio clips")

    fps = None
    if v and v.get("r_frame_rate", "0/0") != "0/0":
        n, d = v["r_frame_rate"].split("/")
        fps = round(int(n) / int(d), 2) if int(d) else None
    out = {
        "file": str(path), "status": "ok" if not issues else "check",
        "exported": time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime)),
        "duration": round(dur, 3), "project_duration": round(want, 3),
        "size_mb": round(int(fmt_.get("size") or 0) / 1e6, 1),
        **({"video": f"{v.get('width')}x{v.get('height')} {v.get('codec_name')} {fps}fps"} if v else {}),
        **({"audio": a.get("codec_name"), "audio_peak_db": peak} if a else {"audio": None}),
    }
    if issues:
        out["issues"] = issues
    sheet = _contact_sheet(path, dur, int(frames), proj.name) if v else None
    if sheet:
        out["preview"] = sheet
    return out
