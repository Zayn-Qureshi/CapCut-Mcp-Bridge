"""CapCut-Bridge control panel: a native window (WebView2) to see and set up the bridge without any AI app.

Opens when CapCut-Bridge.exe is double-clicked (or started with --panel). AI apps start the same exe with piped stdin
and get the MCP server instead. The panel never clicks or types in CapCut: it reads projects, shows undo points,
styles, tools and guides, and adds the bridge to AI apps. Edits it makes (undo) go through the same MCP tools, with
the same lock and the same 'project is open in CapCut' check.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

from . import __version__, config

PAGES = ("overview", "projects", "styles", "tools", "guides", "apps", "setup")


def _safe(fn):
    """Every API call returns {ok, data} or {ok: False, error}, so the page never sees a raw exception."""
    def wrap(*a, **k):
        try:
            return {"ok": True, "data": fn(*a, **k)}
        except BaseException as e:   # also SystemExit from the installer
            traceback.print_exc()
            return {"ok": False, "error": str(e) or type(e).__name__}
    wrap.__name__ = fn.__name__
    return wrap


def _tool(tool_name: str, **kw) -> dict:
    """Call an MCP tool the way an AI app would; its error becomes an exception."""
    from . import server
    out = json.loads(getattr(server, tool_name)(**kw))
    if isinstance(out, dict) and out.get("error"):
        raise RuntimeError(out["error"])
    return out


def _when(sid: str) -> str:
    m = re.match(r"(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})", sid or "")
    return f"{m[1]}-{m[2]}-{m[3]} {m[4]}:{m[5]}:{m[6]}" if m else sid


def _reason(r: str) -> str:
    """'timeline.add' -> 'timeline add'; 'before undo to X' stays."""
    r = (r or "").strip()
    return r.replace(".", " ", 1) if re.fullmatch(r"[a-z_]+\.[a-z_]+", r) else (r or "edit")


def _first_para(text: str) -> str:
    return (text or "").strip().split("\n")[0].strip()


def _actions(desc: str) -> list[str]:
    """Action names from a tool description ('action: a | b | c' or '- a | b (x): ...' lines)."""
    found = []
    m = re.search(r"action[s]?:\s*([a-z_ |]+)\n", desc or "")
    if m and "|" in m.group(1):
        found = [a.strip() for a in m.group(1).split("|")]
    for line in (desc or "").splitlines():
        if re.match(r"\s*-\s*[a-z_]+\s*(\||:|\()", line):
            head = line.strip()[1:].split(":")[0]
            found += [re.match(r"\s*([a-z_]*)", part).group(1) for part in head.split("|")]
    seen = []
    for a in found:
        if a and a not in seen and len(a) > 1:
            seen.append(a)
    return seen


class Api:
    # ------------------------------------------------------------ app
    @_safe
    def info(self):
        from .register import INSTALL_DIR
        return {"version": __version__, "exe": sys.executable, "data": str(config.DATA_DIR),
                "installDir": str(INSTALL_DIR), "frozen": config.FROZEN}

    @_safe
    def install_state(self):
        from .register import INSTALL_DIR, NAME, _build_stamp
        if not config.FROZEN:
            return {"canInstall": False, "installed": True, "here": True}
        here = Path(sys.executable).resolve().parent == INSTALL_DIR.resolve()
        stamp = INSTALL_DIR / "VERSION"
        current = stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == _build_stamp(Path(sys.executable).parent)
        return {"canInstall": not here, "installed": here or current, "here": here, "name": NAME}

    @_safe
    def install_self(self):
        import contextlib
        import io
        from . import register
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = register.install()
        if code and "No supported AI app found" not in buf.getvalue():
            raise RuntimeError(buf.getvalue().strip() or "install failed")
        added = [l.split(":")[0].replace("[ok]", "").strip() for l in buf.getvalue().splitlines() if "[ok]" in l]
        return (f"Installed and added to {', '.join(added)}. Restart those apps to see CapCut-Bridge."
                if added else "Installed. No AI app found yet: add it from the AI apps page once you install one.")

    # ------------------------------------------------------------ overview
    @_safe
    def status(self):
        from . import doctor, style
        from .project import list_projects
        exe = config.capcut_exe()
        projects = list_projects()
        open_ = [p.name for p in projects if (p / ".locked").exists()]
        vo = Path.home() / "Videos" / "CapCut MCP voiceovers"
        return {"installed": bool(exe), "version": doctor.capcut_version(), "running": doctor.capcut_running(),
                "open": open_, "drafts": str(config.drafts_root()), "projects": len(projects),
                "styles": len(style.listing()["styles"]),
                "voiceovers": len(list(vo.glob("*.wav"))) if vo.is_dir() else 0, "voiceoverFolder": str(vo),
                "ffmpeg": bool(config.find_tool("ffmpeg")), "ffprobe": bool(config.find_tool("ffprobe"))}

    @_safe
    def open_capcut(self):
        """Starts CapCut (the app only: it never opens a project, clicks or types in it)."""
        exe = config.capcut_exe()
        if not exe:
            raise RuntimeError("CapCut desktop is not installed.")
        os.startfile(str(exe))
        return "Starting CapCut..."

    # ------------------------------------------------------------ projects
    @_safe
    def projects(self):
        from .project import list_projects
        out = []
        for p in list_projects():
            try:
                meta = json.loads((p / "draft_meta_info.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
            snaps = config.snapshots_root() / p.name
            n_snaps = len(list(snaps.glob("*.json"))) if snaps.is_dir() else 0
            cover = p / "draft_cover.jpg"
            out.append({"name": p.name, "duration": round((meta.get("tm_duration") or 0) / 1e6, 1),
                        "open": (p / ".locked").exists(), "folder": str(p), "undo": n_snaps,
                        "cover": str(cover) if cover.exists() else "",
                        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))})
        return {"folder": str(config.drafts_root()), "projects": out}

    @_safe
    def project_detail(self, name: str):
        info = _tool("project", action="inspect", name=name)
        snaps = _tool("project", action="snapshots", name=name)
        tracks = info.get("tracks", [])
        try:
            ex = _tool("app", action="exports", project=name).get("exports", [])
        except Exception:
            ex = []
        return {"name": name, "open": info.get("open_in_capcut"), "duration": info.get("duration"),
                "size": info.get("size"), "fps": info.get("fps"), "tracks": [{"track": t.get("track"), "type": t.get("type"),
                                                          "clips": len(t.get("clips", []))} for t in tracks],
                "undo": [{"id": s["id"], "when": _when(s["id"]), "what": _reason(s["reason"])} for s in snaps["latest"]],
                "exports": ex}

    @_safe
    def undo(self, name: str, snapshot_id: str):
        r = _tool("project", action="undo", name=name, snapshot_id=snapshot_id)
        return f"Restored {name} to {_when(r['restored'])}. The state before this is an undo point too."

    # ------------------------------------------------------------ styles
    @_safe
    def styles(self):
        from . import style
        return style.listing()["styles"]

    @_safe
    def style_show(self, name: str):
        from . import style
        return style.load(name)

    @_safe
    def style_remove(self, name: str):
        from . import style
        style.remove(name)
        return f"Removed the style '{name}'."

    # ------------------------------------------------------------ tools and guides
    @_safe
    def tools(self):
        """The tools AI apps see, read from the MCP server itself, so new tools show up here by themselves."""
        import asyncio
        from .server import mcp
        out = []
        for t in asyncio.run(mcp.list_tools()):
            d = t.description or ""
            out.append({"name": t.name, "summary": _first_para(d), "actions": _actions(d), "description": d.strip()})
        return out

    @_safe
    def guides(self):
        from . import guides
        return guides.topics()

    @_safe
    def guide(self, topic: str):
        from . import guides
        return guides.read(topic)

    # ------------------------------------------------------------ AI apps
    @_safe
    def apps(self):
        from .register import apps_status
        return apps_status()

    @_safe
    def live(self):
        from .register import live_connections
        lv = live_connections()
        return {"running": sorted(lv["running"]), "connected": sorted(lv["connected"])}

    @_safe
    def add_app(self, key: str):
        from .register import add_app
        return add_app(key)

    @_safe
    def remove_app(self, key: str):
        from .register import remove_app
        return remove_app(key)

    @_safe
    def mcp_json(self):
        import subprocess
        from .register import mcp_json
        text = mcp_json()
        subprocess.run(["clip"], input=text.encode("utf-16-le"), check=False, creationflags=config.NO_WINDOW)
        return text

    # ------------------------------------------------------------ setup check
    @_safe
    def doctor(self, quick: bool = False):
        from . import doctor
        return doctor.run(quick=quick)

    # ------------------------------------------------------------ misc
    @_safe
    def open_path(self, path: str):
        """Open a folder, or show a file (images open in the default viewer)."""
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"{p} no longer exists.")
        os.startfile(str(p))
        return str(p)

    @_safe
    def image(self, path: str):
        """A small preview image as a data URL (project covers, style contact sheets)."""
        import base64
        p = Path(path)
        if not p.is_file() or p.suffix.lower() not in (".jpg", ".jpeg", ".png") or p.stat().st_size > 8_000_000:
            return ""
        mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def _hide_own_console() -> None:
    """Double-clicking a console exe opens a black window too: hide it, but never the terminal of a user who
    started the panel from cmd/PowerShell (then the console has other processes)."""
    if os.name != "nt":
        return
    import ctypes
    k = ctypes.windll.kernel32
    hwnd = k.GetConsoleWindow()
    if not hwnd:
        return
    arr = (ctypes.c_uint * 4)()
    if k.GetConsoleProcessList(arr, 4) <= 1:
        ctypes.windll.user32.ShowWindow(hwnd, 0)


def _window_box(want_w: int, want_h: int) -> tuple[int, int, int | None, int | None]:
    """A window that fits the screen's work area (small laptop screens, 125-150% scaling) and opens centred."""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)   # SPI_GETWORKAREA, pixels
        scale = ctypes.windll.user32.GetDpiForSystem() / 96 if hasattr(ctypes.windll.user32, "GetDpiForSystem") else 1
        aw, ah = (rect.right - rect.left) / scale, (rect.bottom - rect.top) / scale   # in window units
        w, h = int(min(want_w, aw * 0.94)), int(min(want_h, ah * 0.92))
        return w, h, int(rect.left / scale + (aw - w) / 2), int(rect.top / scale + (ah - h) / 2)
    except Exception:
        return want_w, want_h, None, None


def main(start_page: str = "overview") -> int:
    _hide_own_console()
    if config.FROZEN or sys.stdout is None:   # a windowed start has no console: keep a log instead
        log = config.DATA_DIR / "panel.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
    import webview
    from .panel_ui import HTML
    page = start_page if start_page in PAGES else "overview"
    w, h, x, y = _window_box(1100, 740)
    webview.create_window(f"CapCut-Bridge {__version__}", html=HTML.replace("__START__", page), js_api=Api(),
                          width=w, height=h, x=x, y=y, min_size=(min(880, w), min(540, h)), background_color="#F4F5F7")
    webview.start(gui="edgechromium", private_mode=True)
    return 0
