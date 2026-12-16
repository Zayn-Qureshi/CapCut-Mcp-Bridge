"""Locations on this PC: CapCut drafts folder, CapCut exe, ffprobe, MCP data dir."""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
from pathlib import Path

import subprocess
import sys

FROZEN = bool(getattr(sys, "frozen", False))  # running as the packaged CapCut-Bridge.exe
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # background tools never flash a console window

LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
CAPCUT_HOME = LOCALAPPDATA / "CapCut"
DEFAULT_DRAFTS = CAPCUT_HOME / "User Data" / "Projects" / "com.lveditor.draft"
DATA_DIR = Path(os.environ.get("CAPCUT_MCP_HOME", Path.home() / ".capcut-mcp"))
TEMPLATE_DIR = Path(__file__).parent / "templates" / "empty_v360000"


def drafts_root() -> Path:
    """CapCut's drafts folder; honours a custom path set in CapCut's settings."""
    override = os.environ.get("CAPCUT_DRAFTS_DIR")
    if override:
        return Path(override)
    cfg_dir = CAPCUT_HOME / "User Data" / "Config"
    for f in cfg_dir.glob("*") if cfg_dir.exists() else []:
        if not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m = re.search(r"currentCustomDraftPath=(.+)", text)
        if m:
            p = Path(m.group(1).strip().replace("\\\\", "\\"))
            if p.exists():
                return p
    return DEFAULT_DRAFTS


def find_tool(name: str) -> str | None:
    """ffprobe/ffmpeg: PATH first, then the winget links folder (absent from MCP clients' PATH)."""
    hit = shutil.which(name)
    if hit:
        return hit
    for cand in [LOCALAPPDATA / "Microsoft" / "WinGet" / "Links" / f"{name}.exe",
                 *map(Path, glob.glob(str(LOCALAPPDATA / "Microsoft" / "WinGet" / "Packages" / "*FFmpeg*" / "**" / f"{name}.exe"), recursive=True))]:
        if Path(cand).exists():
            return str(cand)
    return None


def capcut_exe() -> Path | None:
    apps = CAPCUT_HOME / "Apps"
    versions = sorted((p for p in apps.glob("*") if p.is_dir() and (p / "CapCut.exe").exists()),
                      key=lambda p: [int(x) if x.isdigit() else 0 for x in p.name.split(".")])
    if versions:
        return versions[-1] / "CapCut.exe"
    launcher = apps / "CapCut.exe"
    return launcher if launcher.exists() else None


def local_platform() -> dict | None:
    """The platform block CapCut itself writes on this PC, copied from the newest native project."""
    root = drafts_root()
    best = None
    for meta in root.glob("*/Timelines/*/draft_content.json"):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        plat = data.get("last_modified_platform") or {}
        if plat.get("app_source") == "cc" and plat.get("os") and plat.get("device_id"):
            mtime = meta.stat().st_mtime
            if best is None or mtime > best[0]:
                best = (mtime, plat)
    return dict(best[1]) if best else None


def snapshots_root() -> "Path":
    """Undo points live per drafts folder, so a test folder never touches the real projects' undo points."""
    root = drafts_root()
    if root == DEFAULT_DRAFTS:
        return DATA_DIR / "snapshots"
    import hashlib
    return DATA_DIR / "snapshots-other" / hashlib.sha1(str(root).lower().encode()).hexdigest()[:10]
