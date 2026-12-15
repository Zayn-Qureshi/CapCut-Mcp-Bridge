"""A CapCut project on disk. The JSON CapCut reads is the source of truth.

CapCut 10 reads Timelines/<main_timeline_id>/draft_content.json and, when a project
closes, copies that over the root draft_content.json. So every save writes the timeline
copy first and mirrors it to the root, .bak and template files.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import config


class CapCutError(Exception):
    """An error whose message is meant for the AI/user as-is."""


def _now_us() -> int:
    return int(time.time() * 1_000_000)


def _new_id() -> str:
    # CapCut uses upper-case GUIDs for draft/timeline ids
    return str(uuid.uuid4()).upper()


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, data, compact: bool = True) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":") if compact else None)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}-{threading.get_ident()}.mcp-tmp")  # unique per writer
    tmp.write_text(text, encoding="utf-8")
    for attempt in range(8):  # CapCut's home page briefly holds new project files open while it indexes them
        try:
            tmp.replace(p)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.25 * (attempt + 1))


WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def check_name(name, creating: bool = False) -> str:
    """A project name must be one plain folder name inside the drafts folder."""
    if not isinstance(name, str) or not name.strip():
        raise CapCutError("Project name is empty.")
    if any(c in name for c in '<>:"/\\|?*') or name in (".", "..") or any(ord(c) < 32 for c in name):
        raise CapCutError("Project name must be a plain name without < > : \" / \\ | ? * (no folders or paths).")
    if creating:
        if name.split(".")[0].strip().lower() in WINDOWS_RESERVED:
            raise CapCutError(f"'{name}' is a name Windows reserves for devices. Pick another name.")
        if name != name.strip() or name.endswith("."):
            raise CapCutError("Project name can't start or end with a space, or end with a dot (Windows drops them).")
        if len(name) > 100:
            raise CapCutError("Project name is too long; keep it under 100 characters.")
    return name


def _missing(name: str) -> CapCutError:
    names = [p.name for p in list_projects()]
    shown = ", ".join(names[:15]) + (f" and {len(names) - 15} more" if len(names) > 15 else "")
    return CapCutError(f"No CapCut project named '{name}'. Projects: {shown or 'none'}. "
                       "project(action='list') shows them all.")


RATIOS = {
    "16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350),
    "4:3": (1440, 1080), "3:4": (1080, 1440), "21:9": (2560, 1080), "2:1": (2160, 1080),
}


class Project:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        if not (self.folder / "draft_meta_info.json").exists():
            raise CapCutError(f"'{self.folder.name}' is not a CapCut project folder.")

    # ---------- lookup ----------
    @classmethod
    def open(cls, name: str) -> "Project":
        check_name(name)
        root = config.drafts_root()
        folder = root / name
        if not folder.is_dir() or folder.resolve().parent != root.resolve():
            raise _missing(name)
        real = next((p for p in root.iterdir() if p.name.lower() == name.lower()), folder)  # Windows ignores case
        return cls(real)

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def is_open_in_capcut(self) -> bool:
        return (self.folder / ".locked").exists()

    @property
    def timeline_dir(self) -> Path:
        pj = self.folder / "Timelines" / "project.json"
        if pj.exists():
            tid = _read_json(pj).get("main_timeline_id")
            if tid and (self.folder / "Timelines" / tid).exists():
                return self.folder / "Timelines" / tid
        dirs = [d for d in (self.folder / "Timelines").glob("*") if d.is_dir()] if (self.folder / "Timelines").exists() else []
        if dirs:
            return dirs[0]
        raise CapCutError(
            f"'{self.name}' uses CapCut's old project layout (no Timelines folder). "
            "Open it once in CapCut and go back to the home page; CapCut converts it.")

    @property
    def content_path(self) -> Path:
        return self.timeline_dir / "draft_content.json"

    # ---------- read / write ----------
    def load(self) -> dict:
        try:
            return _read_json(self.content_path)
        except ValueError as e:
            raise CapCutError(f"'{self.name}' project file is not readable JSON ({e}). It may be encrypted or corrupt.")

    def ensure_writable(self) -> None:
        if self.is_open_in_capcut:
            raise CapCutError(
                f"'{self.name}' is open in CapCut, and CapCut would overwrite changes. "
                "In CapCut choose Menu > Back to home page (or close the project), then retry.")

    @contextlib.contextmanager
    def edit_lock(self, wait_s: float = 20.0):
        """One edit at a time per project, across processes (two Claude windows, Claude + an app)."""
        d = config.DATA_DIR / "locks"
        d.mkdir(parents=True, exist_ok=True)
        lock = d / (hashlib.sha1(str(self.folder.resolve()).lower().encode()).hexdigest()[:16] + ".lock")
        deadline = time.time() + wait_s
        while True:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()}".encode()); os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > 120:  # left behind by a crashed edit
                        lock.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.time() > deadline:
                    raise CapCutError(f"Another edit of '{self.name}' is still running. Try again in a moment.")
                time.sleep(0.05)
        try:
            yield
        finally:
            lock.unlink(missing_ok=True)

    def save(self, content: dict, reason: str = "") -> dict:
        """Snapshot the current state, then write the new content to every copy CapCut uses."""
        self.ensure_writable()
        self.snapshot(reason)
        # CapCut lays out the main track by list order, so keep every track's clips in time order
        normalize(content)
        content["duration"] = compute_duration(content)
        content["update_time"] = _now_us()
        tl = self.timeline_dir
        try:
            for target in (tl / "draft_content.json", tl / "draft_content.json.bak", tl / "template-2.tmp",
                           self.folder / "draft_content.json", self.folder / "draft_content.json.bak",
                           self.folder / "template-2.tmp"):
                _write_json(target, content)
            meta_p = self.folder / "draft_meta_info.json"
            meta = _read_json(meta_p)
            meta["tm_duration"] = content["duration"]
            meta["tm_draft_modified"] = _now_us()
            _write_json(meta_p, meta)
        except PermissionError as e:
            raise CapCutError(
                f"Windows won't let the MCP write '{self.name}' ({Path(e.filename or '').name or 'a project file'} is "
                "read-only or locked). Check the folder isn't read-only, or paused/locked by OneDrive or antivirus; "
                f"project(action='undo') restores the last good state if needed.") from None
        except OSError as e:
            raise CapCutError(f"Could not save '{self.name}': {e.strerror or e}. Is the disk full or unplugged?") from None
        return {"duration_s": round(content["duration"] / 1e6, 3)}

    # ---------- snapshots / undo ----------
    @property
    def snapshot_dir(self) -> Path:
        # keyed by name: CapCut replaces draft_id when it first indexes a new project folder
        return config.snapshots_root() / self.name

    def snapshot(self, reason: str = "") -> str | None:
        if not self.content_path.exists():
            return None
        d = self.snapshot_dir
        d.mkdir(parents=True, exist_ok=True)
        sid = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time()*1000)%1000:03d}"
        shutil.copy2(self.content_path, d / f"{sid}.json")
        (d / f"{sid}.txt").write_text(reason or "", encoding="utf-8")
        snaps = sorted(d.glob("*.json"))
        for old in snaps[:-50]:  # keep the last 50
            old.unlink(missing_ok=True)
            old.with_suffix(".txt").unlink(missing_ok=True)
        return sid

    def snapshots(self) -> list[dict]:
        out = []
        for p in sorted(self.snapshot_dir.glob("*.json"), reverse=True):
            txt = p.with_suffix(".txt")
            out.append({"id": p.stem, "reason": txt.read_text(encoding="utf-8") if txt.exists() else ""})
        return out

    def undo(self, snapshot_id: str | None = None) -> dict:
        snaps = self.snapshots()
        if not snaps:
            raise CapCutError("No undo points for this project yet.")
        sid = snapshot_id or snaps[0]["id"]
        p = self.snapshot_dir / f"{sid}.json"
        if not p.exists():
            raise CapCutError(f"Unknown undo point '{sid}'. Use project(action='snapshots').")
        content = _read_json(p)
        self.save(content, reason=f"before undo to {sid}")
        return {"restored": sid}


def normalize(content: dict) -> None:
    """Write what CapCut itself writes on save, so a CapCut round trip changes nothing we wrote."""
    ids = {m.get("id") for lst in content.get("materials", {}).values() if isinstance(lst, list)
           for m in lst if isinstance(m, dict)}
    for i, track in enumerate(content.get("tracks", [])):
        segs = track.get("segments", [])
        # CapCut lays out the main track by list order, so keep clips in time order
        segs.sort(key=lambda s: s["target_timerange"]["start"])
        for seg in segs:
            seg["track_render_index"] = i
            seg["track_attribute"] = track.get("attribute", 0)
            if track.get("type") != "video":
                seg["enable_adjust"] = False
                seg["enable_lut"] = False
            seg["extra_material_refs"] = [r for r in seg.get("extra_material_refs", []) if r in ids]


def compute_duration(content: dict) -> int:
    end = 0
    for t in content.get("tracks", []):
        for s in t.get("segments", []):
            tr = s.get("target_timerange") or {}
            end = max(end, int(tr.get("start", 0)) + int(tr.get("duration", 0)))
    return end


def list_projects() -> list[Path]:
    root = config.drafts_root()
    if not root.exists():
        return []
    items = [p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")
             and (p / "draft_meta_info.json").exists()]
    return sorted(items, key=lambda p: p.stat().st_mtime, reverse=True)


def create_project(name: str, width: int, height: int, fps: float = 30.0) -> Project:
    root = config.drafts_root()
    check_name(name, creating=True)
    if not root.is_dir():
        raise CapCutError(f"CapCut's projects folder was not found ({root}). Install CapCut and open it once, "
                          "or set CAPCUT_DRAFTS_DIR to your drafts folder (CapCut: Settings > Projects > location).")
    if not (16 <= int(width) <= 8192 and 16 <= int(height) <= 8192):
        raise CapCutError("width and height must be between 16 and 8192 pixels.")
    if not 1 <= float(fps) <= 120:
        raise CapCutError("fps must be between 1 and 120 (24, 25, 30 and 60 are common).")
    if any(p.name.lower() == name.lower() for p in root.iterdir()):
        raise CapCutError(f"A CapCut project named '{name}' already exists. Pick another name or open it.")
    dest = root / name
    if dest.exists():
        raise CapCutError(f"A CapCut project named '{name}' already exists. Pick another name or open it.")
    old_snaps = config.snapshots_root() / name
    if old_snaps.exists():  # undo points of an earlier project with this name
        shutil.rmtree(old_snaps, ignore_errors=True)
    tpl = config.TEMPLATE_DIR
    old_tl = next(d for d in (tpl / "Timelines").iterdir() if d.is_dir())
    shutil.copytree(tpl, dest)
    timeline_id, project_id, draft_id = _new_id(), _new_id(), _new_id()
    (dest / "Timelines" / old_tl.name).rename(dest / "Timelines" / timeline_id)
    now = _now_us()

    for pj_name in ("project.json", "project.json.bak"):
        pj_p = dest / "Timelines" / pj_name
        pj = _read_json(pj_p)
        pj.update(id=project_id, main_timeline_id=timeline_id, create_time=now, update_time=now)
        pj["timelines"] = [{"create_time": now, "id": timeline_id, "is_marked_delete": False,
                            "name": "Timeline 01", "update_time": now}]
        _write_json(pj_p, pj)

    layout_p = dest / "timeline_layout.json"
    layout = _read_json(layout_p)
    for item in layout.get("dockItems", []):
        item["timelineIds"] = [timeline_id]
        item["timelineNames"] = ["Timeline 01"]
    _write_json(layout_p, layout)

    content = _read_json(dest / "Timelines" / timeline_id / "draft_content.json")
    content["id"] = timeline_id
    content["fps"] = float(fps)
    content["canvas_config"] = {**content.get("canvas_config", {}), "width": int(width), "height": int(height),
                                "ratio": "original"}
    content["create_time"] = now
    plat = config.local_platform()
    if plat:
        content["platform"] = dict(plat)
        content["last_modified_platform"] = dict(plat)

    meta_p = dest / "draft_meta_info.json"
    meta = _read_json(meta_p)
    meta.update(draft_name=name, draft_id=draft_id,
                draft_fold_path=str(dest).replace("\\", "/"), draft_root_path=str(root),
                draft_cover="", tm_draft_create=now, tm_draft_modified=now, tm_duration=0)
    _write_json(meta_p, meta)

    proj = Project(dest)
    tl = proj.timeline_dir
    for target in (tl / "draft_content.json", tl / "draft_content.json.bak", tl / "template-2.tmp",
                   dest / "draft_content.json", dest / "draft_content.json.bak", dest / "template-2.tmp"):
        _write_json(target, content)
    tmpl_tmp = tl / "template.tmp"
    if tmpl_tmp.exists():
        _write_json(tmpl_tmp, content)
    return proj
