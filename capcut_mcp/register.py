"""Install ClipBridge and add it to AI apps (Claude Desktop, Claude Code, Codex, Antigravity, Cursor, VS Code,
Windsurf, Gemini CLI) by adding it to each app's MCP config. Every config is backed up before it is changed.

    ClipBridge.exe --install                 # copy to a fixed folder, add to every AI app found on this PC
    ClipBridge.exe --install codex,cursor    # only these apps
    ClipBridge.exe --uninstall               # remove it from every app's config

Older setups ran the MCP from source under the name 'capcut' (python -m capcut_mcp), and versions up to 1.1.0 were
called CapCut-Bridge ('capcut-bridge', CapCut-Bridge.exe). Adding ClipBridge to an app replaces such entries, so
the tools never show up twice, and installing removes the old CapCut-Bridge program, shortcuts and Apps entry.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional

from . import config

ROOT = Path(__file__).resolve().parent.parent
NAME = "ClipBridge"
KEY = "clipbridge"
LEGACY_KEYS = ("capcut", "capcut-bridge")  # hand-written entries, and this app before it was renamed
OLD_NAME = "CapCut-Bridge"                 # this app's name up to 1.1.0
OLD_KEY = "capcut-bridge"
HOME = Path.home()
APPDATA = Path(os.environ.get("APPDATA", HOME / "AppData" / "Roaming"))
LOCAL = config.LOCALAPPDATA
INSTALL_DIR = LOCAL / NAME / "app"

# Codex passes only a few variables to MCP servers unless they are listed
WINDOWS_ENV = ["SystemRoot", "windir", "ComSpec", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "USERNAME", "APPDATA",
               "LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "PROCESSOR_ARCHITECTURE", "PATH"]


def _run(cmd: list, timeout: float = 30, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=config.NO_WINDOW,
                          stdin=subprocess.DEVNULL, **kw)


# ================================================================ what to run

def server_entry() -> tuple[str, list[str], dict]:
    """(command, args, env) for the installed copy, or for this source tree when run from source."""
    if config.FROZEN:
        return str(INSTALL_DIR / f"{NAME}.exe"), [], {}
    return sys.executable, [str(ROOT / "bridge.py"), "--serve"], {"PYTHONUTF8": "1"}


def _is_legacy(entry) -> bool:
    """An older entry for this MCP: runs capcut_mcp from source, or the app under its old name."""
    if not isinstance(entry, dict):
        return False
    text = json.dumps(entry)
    return "capcut_mcp" in text or f"{OLD_NAME}.exe" in text or f"{OLD_NAME}\\\\" in text


def _build_stamp(folder: Path) -> str:
    from . import __version__
    st = (folder / f"{NAME}.exe").stat()
    return f"{__version__} {st.st_size} {int(st.st_mtime)}"


class InUse(SystemExit):
    pass


def copy_program() -> str:
    """Put the program folder at a fixed place (so app configs never point into Downloads) and set it up as a
    Windows app: Start menu and desktop shortcuts, an entry in Settings > Apps."""
    if not config.FROZEN:
        return "running from source: configs point at bridge.py"
    src = Path(sys.executable).resolve().parent
    stamp_file = INSTALL_DIR / "VERSION"
    if src == INSTALL_DIR.resolve():
        integrate()
        return f"already installed in {INSTALL_DIR}"
    stamp = _build_stamp(src)
    if stamp_file.is_file() and stamp_file.read_text(encoding="utf-8").strip() == stamp:
        integrate()
        return f"this build is already installed in {INSTALL_DIR}"
    sweep_old()
    new = INSTALL_DIR.with_name("app.new")
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(src, new)
    if INSTALL_DIR.exists():
        old = INSTALL_DIR.with_name(f"app.old-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            INSTALL_DIR.rename(old)
        except OSError:  # AI apps are running it: swap file by file instead
            try:
                _swap_in(new, INSTALL_DIR)
            finally:
                shutil.rmtree(new, ignore_errors=True)
            stamp_file.write_text(stamp, encoding="utf-8")
            integrate()
            return (f"updated in {INSTALL_DIR} while AI apps were using it: each app switches to the new version "
                    "when it next starts ClipBridge (a new chat, or restarting the app)")
        shutil.rmtree(old, ignore_errors=True)
    new.rename(INSTALL_DIR)
    stamp_file.write_text(stamp, encoding="utf-8")
    integrate()
    return f"installed in {INSTALL_DIR}"


OLD_TAG = ".old-"


def _same(a: Path, b: Path, filecmp) -> bool:
    """Same file, or for a zip the same files inside (each build repacks base_library.zip with other bytes)."""
    if a.stat().st_size == b.stat().st_size and filecmp.cmp(a, b, shallow=False):
        return True
    if a.suffix.lower() == ".zip":
        import zipfile
        try:
            with zipfile.ZipFile(a) as za, zipfile.ZipFile(b) as zb:
                return {i.filename: i.CRC for i in za.infolist()} == {i.filename: i.CRC for i in zb.infolist()}
        except (OSError, zipfile.BadZipFile):
            return False
    return False


def _swap_in(new: Path, dest: Path) -> None:
    """Put every changed file of `new` into `dest`. A file a running copy holds can't be overwritten on Windows
    but can usually be renamed: it is moved aside (name.old-<time>) and removed by sweep_old once nothing uses
    it. Unchanged files are left alone (some, like Python's base_library.zip, can't even be renamed while in
    use). All renames happen before any new file goes in, so a blocked file changes nothing."""
    import filecmp
    tag = OLD_TAG + time.strftime("%Y%m%d%H%M%S")
    todo = []
    for f in sorted(p for p in new.rglob("*") if p.is_file()):
        to = dest / f.relative_to(new)
        if to.is_file() and _same(f, to, filecmp):
            continue
        todo.append((f, to))
    aside = []
    for f, to in todo:
        if not to.exists():
            continue
        try:
            os.replace(to, to.with_name(to.name + tag))
            aside.append(to)
        except OSError as e:
            for back in reversed(aside):  # undo: leave the install as it was
                try:
                    os.replace(back.with_name(back.name + tag), back)
                except OSError:
                    pass
            raise InUse(f"{to.name} is in use and changed in this version, so it can't be swapped while AI apps "
                        f"run ClipBridge ({e.strerror}). Close those apps and the ClipBridge window, then "
                        "try again. Nothing was changed.")
    for f, to in todo:
        to.parent.mkdir(parents=True, exist_ok=True)
        os.replace(f, to)


def retire_old_name() -> list[str]:
    """Remove what CapCut-Bridge (this app's name up to 1.1.0) left: shortcuts, the Settings > Apps entry and its
    program folder. Files a still-running old copy holds stay until it ends; sweep_old tries again later."""
    done = []
    for lnk in (START_LNK.with_name(f"{OLD_NAME}.lnk"), _desktop_dir() / f"{OLD_NAME}.lnk"):
        try:
            lnk.unlink()
            done.append(str(lnk))
        except OSError:
            pass
    try:
        import winreg
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY.replace(NAME, OLD_NAME))
        done.append("Settings > Apps entry")
    except (OSError, ImportError):
        pass
    if _remove_old_folder():
        done.append(str(LOCAL / OLD_NAME))
    return done


def _remove_old_folder() -> bool:
    """Delete the old program folder only if nothing runs from it: a folder in use can't be renamed, so it is
    renamed first and left alone (for a later sweep_old) if that fails. Deleting files one by one from under a
    running copy could break it."""
    old = LOCAL / OLD_NAME
    if not old.is_dir() or old == INSTALL_DIR.parent:
        return False
    doomed = old.with_name(f"{OLD_NAME}.removing")
    try:
        if doomed.exists():
            shutil.rmtree(doomed, ignore_errors=True)
        old.rename(doomed)
    except OSError:
        return False
    shutil.rmtree(doomed, ignore_errors=True)
    return True


def sweep_old() -> int:
    """Remove files and folders left by updates made while the app was running; skip any still in use."""
    gone = 0
    if INSTALL_DIR.is_dir():
        for f in [p for p in INSTALL_DIR.rglob(f"*{OLD_TAG}*") if p.is_file()]:
            try:
                f.unlink()
                gone += 1
            except OSError:
                pass
    for d in INSTALL_DIR.parent.glob("app.old-*") if INSTALL_DIR.parent.is_dir() else []:
        shutil.rmtree(d, ignore_errors=True)
        gone += not d.exists()
    gone += _remove_old_folder()  # the program folder under the old name, once no old copy runs from it
    return gone


START_LNK = APPDATA / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{NAME}.lnk"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{NAME}"


def _desktop_dir() -> Path:
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf)   # desktop folder (OneDrive-aware)
        if buf.value:
            return Path(buf.value)
    except Exception:
        pass
    return HOME / "Desktop"


def _shortcut(lnk: Path, exe: Path) -> bool:
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);$s.TargetPath=$env:EXE;"
          "$s.Arguments='--panel';$s.WorkingDirectory=$env:USERPROFILE;$s.IconLocation=$env:EXE+',0';"
          "$s.Description='ClipBridge control panel';$s.Save()")
    try:
        lnk.parent.mkdir(parents=True, exist_ok=True)
        _run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "LNK": str(lnk), "EXE": str(exe)})
    except Exception:
        return False
    return lnk.is_file()


def integrate() -> dict:
    """Start menu + desktop shortcuts and an entry in Settings > Apps (per user, no admin rights)."""
    from . import __version__
    exe = INSTALL_DIR / f"{NAME}.exe"
    if not exe.is_file() or os.name != "nt":
        return {}
    out = {"startMenu": _shortcut(START_LNK, exe), "desktop": _shortcut(_desktop_dir() / f"{NAME}.lnk", exe)}
    try:
        import winreg
        size_kb = sum(f.stat().st_size for f in INSTALL_DIR.rglob("*") if f.is_file()) // 1024
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            for name, value in (("DisplayName", NAME), ("DisplayVersion", __version__), ("Publisher", NAME),
                                ("DisplayIcon", f"{exe},0"), ("InstallLocation", str(INSTALL_DIR)),
                                ("UninstallString", f'"{exe}" --uninstall-app'),
                                ("QuietUninstallString", f'"{exe}" --uninstall-app --quiet'),
                                ("Comments", "Connects AI apps (Claude, Codex, Antigravity, ...) to CapCut desktop. Not made or endorsed by CapCut or ByteDance.")):
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            for name, value in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", size_kb)):
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, value)
        out["appsList"] = True
    except OSError:
        out["appsList"] = False
    out["oldNameRemoved"] = retire_old_name()
    return out


def uninstall_app(quiet: bool = False) -> int:
    """Remove ClipBridge from every AI app, the shortcuts, the Settings > Apps entry and the program folder.
    CapCut projects, undo points, styles and voiceovers are kept."""
    import ctypes
    if not quiet and ctypes.windll.user32.MessageBoxW(
            None, "Remove ClipBridge from this PC and from your AI apps?\n\nYour CapCut projects, undo points, "
                  "styles and voiceovers are kept.", f"Uninstall {NAME}", 0x24) != 6:
        return 1
    for c in _clients():
        try:
            if c.detect():
                c.remove()
        except Exception:
            pass
    for lnk in (START_LNK, _desktop_dir() / f"{NAME}.lnk"):
        try:
            lnk.unlink()
        except OSError:
            pass
    try:
        import winreg
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    retire_old_name()
    if INSTALL_DIR.exists():   # the running exe lives there: delete it once this process has exited
        subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & rmdir /s /q "{INSTALL_DIR}"',
                         creationflags=config.NO_WINDOW | 0x00000008, cwd=str(HOME),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not quiet:
        ctypes.windll.user32.MessageBoxW(None, "ClipBridge was removed. Restart your AI apps.", f"Uninstall {NAME}", 0x40)
    return 0


# ================================================================ config helpers

def _backup(p: Path) -> None:
    if p.is_file():
        shutil.copy2(p, p.with_name(f"{p.name}.backup-{time.strftime('%Y%m%d-%H%M%S')}"))


def _load_json(p: Path) -> dict:
    if not p.is_file():
        return {}
    raw = p.read_text(encoding="utf-8-sig").strip()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:   # VS Code style files may hold comments / trailing commas
        txt = re.sub(r"^\s*//.*$", "", raw, flags=re.M)
        txt = re.sub(r",(\s*[}\]])", r"\1", txt)
        return json.loads(txt)


def _save_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    _backup(p)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def _json_client(path: Path, section: str, extra: Optional[dict] = None):
    def add(entry: dict) -> str:
        data = _load_json(path)
        sec = data.setdefault(section, {})
        for old in LEGACY_KEYS:   # a hand-written 'capcut' entry for this same MCP: replaced, not doubled
            if _is_legacy(sec.get(old)):
                del sec[old]
        sec[KEY] = {**(extra or {}), **entry}
        _save_json(path, data)
        return str(path)

    def remove() -> str:
        data = _load_json(path)
        if KEY in data.get(section, {}):
            del data[section][KEY]
            _save_json(path, data)
            return str(path)
        return ""

    def has() -> bool:
        return KEY in _load_json(path).get(section, {}) if path.is_file() else False

    def legacy() -> bool:
        return path.is_file() and any(_is_legacy(_load_json(path).get(section, {}).get(k)) for k in LEGACY_KEYS)
    return add, remove, has, legacy


def _targets(candidates: list[Path]) -> list[Path]:
    """Config files to write for an app with several known locations: every one that exists; otherwise the first
    whose folder exists; otherwise the first."""
    existing = [p for p in candidates if p.is_file()]
    if existing:
        return existing
    return [next((p for p in candidates if p.parent.is_dir()), candidates[0])]


def _multi(candidates: list[Path], section: str, extra: Optional[dict] = None):
    def add(entry: dict) -> str:
        return ", ".join(_json_client(p, section, extra)[0](entry) for p in _targets(candidates))

    def remove() -> str:
        return ", ".join(r for p in candidates if p.is_file() and (r := _json_client(p, section)[1]()))

    def has() -> bool:
        files = [p for p in candidates if p.is_file()]
        return bool(files) and all(_json_client(p, section)[2]() for p in files)

    def legacy() -> bool:
        return any(_json_client(p, section)[3]() for p in candidates)
    return add, remove, has, legacy


# ---------------------------------------------------------------- Codex (TOML)

def _codex_path() -> Path:
    return Path(os.environ.get("CODEX_HOME", HOME / ".codex")) / "config.toml"


def _codex_strip(text: str, key: str = KEY) -> str:
    out, skip = [], False
    for line in text.splitlines():
        m = re.match(r"\s*\[([^\]]+)\]\s*$", line)
        if m:
            name = m.group(1).strip()
            skip = name in (f"mcp_servers.{key}", f'mcp_servers."{key}"') or name.startswith(f"mcp_servers.{key}.")
        if not skip:
            out.append(line)
    return "\n".join(out).rstrip() + ("\n" if out else "")


def codex_add(entry: dict) -> str:
    p = _codex_path()
    text = p.read_text(encoding="utf-8") if p.is_file() else ""
    q = json.dumps   # a JSON string is a valid TOML basic string
    block = [f"[mcp_servers.{KEY}]", f"command = {q(entry['command'])}",
             f"args = [{', '.join(q(a) for a in entry['args'])}]", "startup_timeout_sec = 60",
             "tool_timeout_sec = 600   # voiceover and transcription can take a few minutes",
             f"env_vars = [{', '.join(q(v) for v in WINDOWS_ENV)}]"]
    if entry.get("env"):
        block.append("env = { " + ", ".join(f"{q(k)} = {q(v)}" for k, v in entry["env"].items()) + " }")
    new = _codex_strip(_codex_strip(text), OLD_KEY)   # this app under its old name: replaced, not doubled
    new = (new + "\n" if new.strip() else "") + "\n".join(block) + "\n"
    p.parent.mkdir(parents=True, exist_ok=True)
    _backup(p)
    p.write_text(new, encoding="utf-8")
    return str(p)


def codex_remove() -> str:
    p = _codex_path()
    if not p.is_file():
        return ""
    text = p.read_text(encoding="utf-8")
    new = _codex_strip(_codex_strip(text), OLD_KEY)
    if new != text:
        _backup(p)
        p.write_text(new, encoding="utf-8")
        return str(p)
    return ""


def codex_has() -> bool:
    p = _codex_path()
    return p.is_file() and f"[mcp_servers.{KEY}]" in p.read_text(encoding="utf-8")


# ---------------------------------------------------------------- Claude Code (its own CLI, ~/.claude.json)

def _claude_cli() -> Optional[str]:
    local = HOME / ".local" / "bin" / "claude.exe"
    return shutil.which("claude") or (str(local) if local.is_file() else None)


def _claude_code_servers() -> dict:
    return _load_json(HOME / ".claude.json").get("mcpServers", {}) if (HOME / ".claude.json").is_file() else {}


def claude_code_add(entry: dict) -> str:
    cli = _claude_cli()
    if not cli:
        raise RuntimeError("the claude command line was not found")
    _backup(HOME / ".claude.json")
    _run([cli, "mcp", "remove", "--scope", "user", KEY])
    for old in LEGACY_KEYS:
        if _is_legacy(_claude_code_servers().get(old)):
            _run([cli, "mcp", "remove", "--scope", "user", old])
    cmd = [cli, "mcp", "add", "--scope", "user"]
    for k, v in entry.get("env", {}).items():
        cmd += ["-e", f"{k}={v}"]
    r = _run(cmd + [KEY, "--", entry["command"], *entry["args"]], timeout=60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return "claude mcp (user scope)"


def claude_code_remove() -> str:
    cli = _claude_cli()
    if not cli or KEY not in _claude_code_servers():
        return ""
    _backup(HOME / ".claude.json")
    r = _run([cli, "mcp", "remove", "--scope", "user", KEY])
    return "claude mcp (user scope)" if r.returncode == 0 else ""


# ---------------------------------------------------------------- Claude Desktop

def _claude_roots() -> list[Path]:
    roots = [APPDATA / "Claude"]
    pk = LOCAL / "Packages"
    if pk.is_dir():
        roots += [d / "LocalCache" / "Roaming" / "Claude" for d in pk.glob("Claude_*")]
    return roots


def _claude_desktop_paths() -> list[Path]:
    found = [r / "claude_desktop_config.json" for r in _claude_roots()]
    existing = [p for p in found if p.is_file()]
    return existing or found[:1]


def claude_desktop_installed() -> bool:
    pk = LOCAL / "Packages"
    return (any(r.is_dir() for r in _claude_roots()) or (LOCAL / "AnthropicClaude").is_dir()
            or (pk.is_dir() and any(pk.glob("Claude_*"))))


# ================================================================ the apps

class Client:
    def __init__(self, key: str, label: str, detect: Callable[[], bool], add, remove, has, legacy=lambda: False,
                 configs: Optional[list[Path]] = None, auto: bool = True):
        self.key, self.label, self.detect, self.add, self.remove = key, label, detect, add, remove
        self.has, self.legacy, self.auto = has, legacy, auto
        self.configs = configs or []


def _clients() -> list[Client]:
    ag = [HOME / ".gemini" / "config" / "mcp_config.json", HOME / ".gemini" / "antigravity" / "mcp_config.json"]
    cursor = [HOME / ".cursor" / "mcp.json"]
    vscode = [APPDATA / "Code" / "User" / "mcp.json", APPDATA / "Code - Insiders" / "User" / "mcp.json"]
    windsurf = [HOME / ".codeium" / "windsurf" / "mcp_config.json", HOME / ".codeium" / "windsurf-next" / "mcp_config.json"]
    gemini = [HOME / ".gemini" / "settings.json"]
    cd = _claude_desktop_paths()
    vs_ext = HOME / ".vscode" / "extensions"
    return [
        Client("claude-desktop", "Claude Desktop", claude_desktop_installed, *_multi(cd, "mcpServers"), configs=cd),
        # the stand-alone Claude Code CLI (and Claude Code in editors) reads ~/.claude.json
        Client("claude-code", "Claude Code", lambda: bool(_claude_cli()) or (HOME / ".claude.json").is_file(),
               claude_code_add, claude_code_remove, lambda: KEY in _claude_code_servers(),
               lambda: any(_is_legacy(_claude_code_servers().get(k)) for k in LEGACY_KEYS),
               configs=[HOME / ".claude.json"],
               # Claude Code inside the Claude app already gets it through Claude Desktop: automatic only without
               # Claude Desktop, or to replace an old hand-written 'capcut' entry
               auto=not claude_desktop_installed() or any(_is_legacy(_claude_code_servers().get(k)) for k in LEGACY_KEYS)),
        Client("codex", "Codex", lambda: _codex_path().parent.is_dir() or bool(shutil.which("codex"))
               or any(vs_ext.glob("openai.chatgpt-*")), codex_add, codex_remove, codex_has, configs=[_codex_path()]),
        Client("antigravity", "Antigravity", lambda: any(p.parent.is_dir() for p in ag)
               or (LOCAL / "Programs" / "Antigravity").is_dir(), *_multi(ag, "mcpServers"), configs=ag),
        Client("cursor", "Cursor", lambda: cursor[0].parent.is_dir(), *_multi(cursor, "mcpServers"), configs=cursor),
        Client("vscode", "VS Code (Copilot agent mode)", lambda: any(p.parent.is_dir() for p in vscode),
               *_multi(vscode, "servers", {"type": "stdio"}), configs=vscode),
        Client("windsurf", "Windsurf", lambda: any(p.parent.is_dir() for p in windsurf),
               *_multi(windsurf, "mcpServers"), configs=windsurf),
        Client("gemini", "Gemini CLI", lambda: gemini[0].is_file() and bool(shutil.which("gemini")),
               *_multi(gemini, "mcpServers", {"timeout": 600000}), configs=gemini),
    ]


def _entry() -> dict:
    command, args, env = server_entry()
    return {"command": command, "args": args, **({"env": env} if env else {})}


def install(only: Optional[list[str]] = None) -> int:
    clients = _clients()
    if only:
        unknown = [o for o in only if o not in {c.key for c in clients}]
        if unknown:
            print(f"Unknown app(s): {unknown}. Known: {[c.key for c in clients]}")
            return 1
        chosen = [c for c in clients if c.key in only]
    else:
        chosen = [c for c in clients if c.auto and c.detect()]
    print(copy_program())   # the program is installed even when no AI app is there yet
    if not chosen:
        print("No supported AI app found. Name one: --install " + " | ".join(c.key for c in clients))
        return 1
    failed = 0
    for c in chosen:
        try:
            print(f"  [ok]   {c.label}: {c.add(_entry())}")
        except Exception as ex:
            failed += 1
            print(f"  [fail] {c.label}: {ex}")
    print("Restart those apps (or reload their MCP servers) to see ClipBridge.")
    return 1 if failed else 0


def uninstall(only: Optional[list[str]] = None) -> int:
    for c in _clients():
        if only and c.key not in only:
            continue
        try:
            where = c.remove() if (only or c.detect()) else ""
            if where:
                print(f"  removed from {c.label}: {where}")
        except Exception as ex:
            print(f"  [fail] {c.label}: {ex}")
    return 0


def registered() -> dict:
    """{app label: added?} for the apps found on this PC (used by the setup check)."""
    out = {}
    for c in _clients():
        try:
            if c.detect():
                out[c.label] = bool(c.has())
        except Exception:
            pass
    return out


def tool_count() -> int:
    import asyncio
    from .server import mcp
    return len(asyncio.run(mcp.list_tools()))


# which program each AI app runs as (lower-case exe name, or a prefix ending in '*')
APP_EXES = {"codex": ("codex*",), "antigravity": ("antigravity.exe",), "cursor": ("cursor.exe",),
            "vscode": ("code.exe",), "windsurf": ("windsurf.exe",), "claude-desktop": ("claude.exe",),
            "claude-code": ("claude.exe",)}


def _processes() -> dict[int, tuple[int, str]]:
    """{pid: (parent pid, exe name)} for every process (Toolhelp snapshot: fast, no WMI)."""
    import ctypes
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    out = {}
    try:
        e = PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


def _exe_path(pid: int) -> str:
    import ctypes
    from ctypes import wintypes
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        return buf.value.lower() if ok else ""
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def _app_of(pid: int, name: str) -> Optional[str]:
    hits = [k for k, pats in APP_EXES.items()
            if any(name == p or (p.endswith("*") and name.startswith(p[:-1])) for p in pats)]
    if "claude-desktop" in hits:   # the same exe name: the Claude app vs the stand-alone Claude Code CLI
        path = _exe_path(pid)
        cli = "\\.local\\bin\\" in path or "\\npm\\" in path or "node_modules" in path or "claude-code" in path
        hits = ["claude-code" if cli else "claude-desktop"]
    return hits[0] if hits else None


def _is_bridge(pid: int, name: str, procs) -> bool:
    """A running ClipBridge server: the packaged exe, or python running capcut_mcp / bridge.py."""
    if name in (f"{NAME.lower()}.exe", f"{OLD_NAME.lower()}.exe"):
        return True
    if name.startswith("python") and "capcut-mcp" in _exe_path(pid):
        return True
    return False


def live_connections() -> dict:
    """{'running': {app keys running now}, 'connected': {app keys running a ClipBridge server now}}."""
    if os.name != "nt":
        return {"running": set(), "connected": set()}
    procs = _processes()
    running = {a for pid, (_, n) in procs.items() if (a := _app_of(pid, n))}
    connected = set()
    for pid, (ppid, name) in procs.items():
        if not _is_bridge(pid, name, procs):
            continue
        for _ in range(6):   # walk up: app -> (shell / node / uv) -> ClipBridge
            if ppid not in procs:
                break
            app = _app_of(ppid, procs[ppid][1])
            if app:
                connected.add(app)
                break
            ppid = procs[ppid][0]
    return {"running": running, "connected": connected}


def apps_status() -> list[dict]:
    """Every supported app: on this PC? ClipBridge added? An old 'capcut' entry to replace?"""
    try:
        live = live_connections()
    except Exception:
        live = {"running": set(), "connected": set()}
    try:
        n = tool_count()
    except Exception:
        n = None
    out = []
    for c in _clients():
        found = added = legacy = False
        try:
            found = bool(c.detect())
            added = found and bool(c.has())
            legacy = found and bool(c.legacy())
        except Exception:
            pass
        out.append({"key": c.key, "label": c.label, "found": found, "added": added, "legacy": legacy,
                    "auto": c.auto, "running": c.key in live["running"], "connected": c.key in live["connected"],
                    "tools": f"all {n}" if n else "all",
                    "config": ", ".join(str(p) for p in ([p for p in c.configs if p.is_file()] or c.configs[:1]))})
    return out


def mcp_json() -> str:
    """The MCP server entry as JSON, for any other AI app (paste it into its MCP settings)."""
    return json.dumps({"mcpServers": {KEY: _entry()}}, indent=2)


def add_app(key: str) -> str:
    c = next(c for c in _clients() if c.key == key)
    note = copy_program()
    return f"{note}; added to {c.add(_entry())}"


def remove_app(key: str) -> str:
    c = next(c for c in _clients() if c.key == key)
    return c.remove() or "it was not there"
