"""Build CapCut-Bridge.exe (a folder program) and its Windows zip from this source tree.

    .venv\\Scripts\\python.exe -m pip install -e .[app]
    .venv\\Scripts\\python.exe build.py

Output in dist\\: CapCut-Bridge\\ (the program), CapCut-Bridge-<version>-windows.zip, SHA256SUMS.txt.
The built exe is smoke-tested: it must start, load the engine and answer an MCP client with every tool.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
NAME = "CapCut-Bridge"
AUTHOR = "Zayn Qureshi"


def make_icon() -> Path:
    """A teal tile with a white bridge over three film-frame posts."""
    from PIL import Image, ImageDraw
    s = 1024
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((32, 32, s - 32, s - 32), radius=210, fill=(0, 179, 164, 255))
    white = (255, 255, 255, 255)
    d.arc((150, 300, s - 150, 1000), start=195, end=345, fill=white, width=70)
    for x in (300, 482, 664):
        d.rounded_rectangle((x, 520, x + 60, 790), radius=30, fill=white)
    d.rounded_rectangle((190, 770, s - 190, 830), radius=30, fill=white)
    out = BUILD / "icon.ico"
    out.parent.mkdir(exist_ok=True)
    im.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return out


def version_file(version: str) -> Path:
    t = tuple(int(x) for x in (version.split(".") + ["0", "0", "0"])[:4])
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{AUTHOR}'),
      StringStruct('FileDescription', 'CapCut-Bridge: connects AI apps to CapCut desktop'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', '{NAME}'),
      StringStruct('LegalCopyright', '{AUTHOR}'),
      StringStruct('OriginalFilename', '{NAME}.exe'),
      StringStruct('ProductName', '{NAME}'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    out = BUILD / "version_info.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


def smoke_test(exe: Path) -> None:
    """The built exe must report its version, pass its self-test and serve every tool to a real MCP client."""
    import asyncio
    from capcut_mcp import __version__
    from capcut_mcp.register import tool_count
    r = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=120)
    if r.returncode or __version__ not in r.stdout:
        sys.exit(f"smoke test failed: --version gave {r.stdout!r} {r.stderr[-500:]!r}")
    r = subprocess.run([str(exe), "--selftest"], capture_output=True, text=True, timeout=300)
    if r.returncode or "MCP server: OK" not in r.stdout or "MISSING" in r.stdout:
        sys.exit(f"smoke test failed: --selftest gave {r.stdout[-1500:]!r} {r.stderr[-1500:]!r}")

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def serve() -> int:
        async with stdio_client(StdioServerParameters(command=str(exe), args=[])) as (rd, wr):
            async with ClientSession(rd, wr) as s:
                await s.initialize()
                n = len((await s.list_tools()).tools)
                g = await s.call_tool("guide", {"topic": "cuts"})
                if "error" in g.content[0].text[:40]:
                    sys.exit(f"smoke test failed: guide gave {g.content[0].text[:300]}")
                return n
    n = asyncio.run(serve())
    if n != tool_count():
        sys.exit(f"smoke test failed: the exe served {n} tools, the source has {tool_count()}")
    print(f"smoke test passed: {r.stdout.strip().splitlines()[0]}, {n} tools over MCP")


def build_exe() -> Path:
    from capcut_mcp import __version__
    tp = ROOT / "third_party"
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--console",
        "--name", NAME, "--icon", str(make_icon()), "--version-file", str(version_file(__version__)),
        "--distpath", str(DIST), "--workpath", str(BUILD), "--specpath", str(BUILD),
        # the vendored draft engine is imported from third_party at run time: bundle it as a package
        "--paths", str(tp), "--collect-submodules", "pyJianYingDraft",
        "--add-data", f"{tp / 'pyJianYingDraft' / 'draft_content_template.json'};pyJianYingDraft",
        "--add-data", f"{ROOT / 'capcut_mcp' / 'templates'};capcut_mcp/templates",
        "--add-data", f"{ROOT / 'capcut_mcp' / 'guides'};capcut_mcp/guides",
        "--collect-all", "webview", "--collect-all", "pythonnet", "--collect-all", "clr_loader",
        "--copy-metadata", "mcp", "--copy-metadata", "pydantic",
        "--hidden-import", "capcut_mcp.panel", "--hidden-import", "capcut_mcp.panel_ui",
        # never used, pulled in by the packages above (cryptography is needed: mcp 2.x imports it)
        "--exclude-module", "PIL._avif", "--exclude-module", "PIL.AvifImagePlugin",
        "--exclude-module", "tkinter",
        str(ROOT / "bridge.py"),
    ]
    subprocess.run(cmd, check=True, cwd=ROOT)
    exe = DIST / NAME / f"{NAME}.exe"
    smoke_test(exe)
    return exe


INSTALL_CMD = """@echo off
rem Installs CapCut-Bridge and adds it to the AI apps on this PC (Claude, Codex, Antigravity, Cursor, VS Code, ...).
"%~dp0CapCut-Bridge.exe" --install %*
pause
"""


def pack_zip(exe: Path, version: str) -> Path:
    out = DIST / f"{NAME}-{version}-windows.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(exe.parent.rglob("*")):
            if f.is_file():
                z.write(f, f"{NAME}/" + f.relative_to(exe.parent).as_posix())
        z.writestr(f"{NAME}/Install.cmd", INSTALL_CMD.replace("\n", "\r\n"))
        z.write(ROOT / "docs" / "USAGE.md", f"{NAME}/USAGE.md")
    return out


def checksums(files: list[Path]) -> Path:
    lines = []
    for f in files:
        h = hashlib.sha256()
        with f.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {f.name}")
    out = DIST / "SHA256SUMS.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from capcut_mcp import __version__
    DIST.mkdir(exist_ok=True)
    exe = build_exe()
    (exe.parent / "VERSION").write_text(__version__, encoding="utf-8")
    z = pack_zip(exe, __version__)
    checksums([z])
    size = sum(f.stat().st_size for f in exe.parent.rglob("*") if f.is_file()) // (1 << 20)
    print(f"built {exe} ({size} MB) and {z.name}, v{__version__}")


if __name__ == "__main__":
    main()
