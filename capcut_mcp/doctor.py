"""Setup check: is this PC ready for CapCut-Bridge, and what to fix if not.

Used by the control panel's Setup check page and by `CapCut-Bridge.exe --doctor`.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from . import config

OK, WARN, FAIL = "ok", "warn", "fail"
TOOLS_DIR = config.DATA_DIR / "tools"
MODELS = TOOLS_DIR / "models"


def _check(name: str, status: str, detail: str, fix: str = "", group: str = "Editing") -> dict:
    d = {"check": name, "status": status, "detail": detail, "group": group}
    if fix and status != OK:
        d["fix"] = fix
    return d


def capcut_version() -> str | None:
    exe = config.capcut_exe()
    return exe.parent.name if exe and exe.parent.name[:1].isdigit() else None


def capcut_running() -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True,
                             timeout=10, creationflags=config.NO_WINDOW).stdout
        return "CapCut.exe" in out
    except Exception:
        return False


def _voice_python() -> str | None:
    from . import captions
    try:
        return captions.whisper_python()
    except Exception:
        return None


def _has_module(py: str, mod: str) -> bool:
    try:
        r = subprocess.run([py, "-I", "-c", f"import importlib.util,sys;sys.exit(0 if importlib.util.find_spec('{mod}') else 1)"],
                           capture_output=True, timeout=60, creationflags=config.NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


def run(quick: bool = False) -> dict:
    """Every check, each with a fix. quick=True skips the slower ones (starting the voice tools' Python)."""
    checks = []
    exe = config.capcut_exe()
    checks.append(_check("CapCut desktop", OK if exe else FAIL,
                         f"Installed (version {capcut_version() or 'unknown'})" if exe else "CapCut desktop is not installed.",
                         "Install CapCut for Windows from capcut.com, open it once and sign in."))
    root = config.drafts_root()
    if root.is_dir():
        try:
            fd, probe = tempfile.mkstemp(dir=root, prefix=".capcut-bridge-")
            os.close(fd)
            Path(probe).unlink()
            writable = True
        except OSError:
            writable = False
        onedrive = "onedrive" in str(root).lower()
        checks.append(_check("Projects folder", OK if writable and not onedrive else (WARN if writable else FAIL),
                             f"{root}" + (" (inside OneDrive: syncing can lock project files while they are written)"
                                          if onedrive else "") + ("" if writable else " - cannot write here"),
                             "Pick a folder outside OneDrive in CapCut: Settings > Projects > Draft location."
                             if onedrive else "Check the folder's permissions, or set another one in CapCut's settings."))
    else:
        checks.append(_check("Projects folder", FAIL, f"{root} does not exist.",
                             "Open CapCut once and create a project, so CapCut makes its projects folder."))
    native = config.local_platform()
    checks.append(_check("A project made in CapCut", OK if native else WARN,
                         "Found: new projects copy this PC's CapCut settings from it." if native else
                         "None yet: projects made by the bridge still open, with default settings.",
                         "Create any project in CapCut once (it can be empty)."))
    for tool, why in (("ffprobe", "reading media (length, size, audio)"), ("ffmpeg", "captions, voiceover, style and export checks")):
        p = config.find_tool(tool)
        checks.append(_check(tool, OK if p else (FAIL if tool == "ffprobe" else WARN), p or f"Not found; needed for {why}.",
                             "Install it: winget install Gyan.FFmpeg (then restart your AI apps)."))
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        t = config.DATA_DIR / ".write-test"
        t.write_text("ok", encoding="utf-8"); t.unlink()
        checks.append(_check("Data folder", OK, f"{config.DATA_DIR} (undo points, styles, transcripts, voice tools)"))
    except OSError as e:
        checks.append(_check("Data folder", FAIL, f"{config.DATA_DIR}: {e}", "Free some disk space or fix the folder's permissions."))
    # optional: voice tools (captions from speech, voiceover)
    py = _voice_python()
    if not py:
        checks.append(_check("Voice tools", WARN, "Not set up: captions from speech and voiceover are off. Everything else works.",
                             "Make a Python venv at ~/.capcut-mcp/tools/tts-venv and run: <its python> -m pip install "
                             "kokoro-onnx soundfile faster-whisper", "Voice (optional)"))
    else:
        detail = py
        if not quick:
            mods = {m: _has_module(py, m) for m in ("faster_whisper", "kokoro_onnx", "soundfile")}
            missing = [m for m, ok in mods.items() if not ok]
            st = OK if not missing else WARN
            detail = f"{py}" + (f" - missing {', '.join(missing)}" if missing else "")
            checks.append(_check("Voice tools", st, detail, f"Run: \"{py}\" -m pip install kokoro-onnx soundfile faster-whisper",
                                 "Voice (optional)"))
        else:
            checks.append(_check("Voice tools", OK, detail, group="Voice (optional)"))
    kok = [MODELS / "kokoro-v1.0.onnx", MODELS / "voices-v1.0.bin"]
    checks.append(_check("Voiceover voices (Kokoro)", OK if all(p.exists() for p in kok) else WARN,
                         "kokoro-v1.0.onnx and voices-v1.0.bin found" if all(p.exists() for p in kok) else
                         f"Missing in {MODELS}: voiceover is off.",
                         "Download kokoro-v1.0.onnx and voices-v1.0.bin from github.com/thewh1teagle/kokoro-onnx "
                         f"releases into {MODELS}.", "Voice (optional)"))
    wdir = MODELS / "whisper"
    wm = sorted(p.name.split("faster-whisper-")[-1] for p in wdir.iterdir()
                if p.is_dir() and "faster-whisper-" in p.name) if wdir.is_dir() else []
    checks.append(_check("Speech-to-text model (Whisper)", OK if wm else WARN,
                         f"Downloaded: {', '.join(wm)}" if wm else "Not downloaded yet: it downloads on the first transcription.",
                         "Nothing to do: the first captions-from-speech call downloads it (about 150 MB).", "Voice (optional)"))
    from . import sfx
    es = sfx.find_earshot()
    checks.append(_check("Sound effects (earshot)", OK if es else WARN,
                         es or "Not installed: audio action='sfx' is off. Everything else works.",
                         "" if es else sfx.INSTALL.split("\n", 1)[1].replace("\n", " then ").strip(),
                         "Add-ons (optional)"))
    from . import links
    yd = links.find_ytdlp()
    checks.append(_check("Clips from links (yt-dlp)", OK if yd else WARN,
                         yd or "Not installed: media link_info, link_transcript and link_clip are off. Everything else works.",
                         "" if yd else links.INSTALL.split(". ", 1)[1], "Add-ons (optional)"))
    if yd:
        dn = links.find_deno()
        checks.append(_check("YouTube helper for yt-dlp (deno)", OK if dn else WARN,
                             dn or "Not installed: YouTube may refuse its H.264 streams, so clips are converted on "
                                   "this PC (slower), and yt-dlp may stop working for YouTube without it.",
                             "" if dn else "Install it with 'winget install DenoLand.Deno', or save deno.exe from "
                                           "github.com/denoland/deno/releases in %USERPROFILE%\\.capcut-mcp\\tools.",
                             "Add-ons (optional)"))
    try:
        from . import register
        reg = register.registered()
        added = [a for a, v in reg.items() if v]
        checks.append(_check("AI apps", OK if added else WARN,
                             f"Added to {', '.join(added)}" if added else "Not added to any AI app yet.",
                             "Open the AI apps page and click Add, then restart that app.", "AI apps"))
    except Exception as e:
        checks.append(_check("AI apps", WARN, f"Could not read the AI apps' settings: {e}", group="AI apps"))
    worst = FAIL if any(c["status"] == FAIL for c in checks) else (WARN if any(c["status"] == WARN for c in checks) else OK)
    return {"overall": worst, "checks": checks}


def format_text(rep: dict) -> str:
    mark = {OK: "[ok]  ", WARN: "[warn]", FAIL: "[FAIL]"}
    lines = []
    for c in rep["checks"]:
        lines.append(f"{mark[c['status']]} {c['check']}: {c['detail']}")
        if c.get("fix"):
            lines.append(f"       fix: {c['fix']}")
    lines.append(f"Overall: {rep['overall']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_text(run()))
