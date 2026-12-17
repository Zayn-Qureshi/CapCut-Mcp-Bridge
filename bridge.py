"""CapCut-Bridge: `python bridge.py` or the packaged CapCut-Bridge.exe.

Flags:
  --panel [page]      open the control panel window (also what a double-click does)
  --serve             run the MCP server even when started from a terminal
  --install [apps]    install CapCut-Bridge and add it to AI apps (claude-desktop, claude-code, codex, antigravity,
                      cursor, vscode, windsurf, gemini); without a list: every app found on this PC
  --uninstall [apps]  remove it from AI apps again
  --uninstall-app     remove CapCut-Bridge from this PC (what Settings > Apps > Uninstall runs)
  --doctor            check this PC (CapCut, projects folder, ffmpeg, voice tools, AI apps) and print fixes
  --selftest          load the editing engine and list the tools, then exit
  --version, --help

Started by an AI app (stdin is a pipe) it runs the MCP server; double-clicked (stdin is a console) it opens the panel.
"""
import os
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))


def _apps_after(flag: str):
    i = sys.argv.index(flag)
    nxt = sys.argv[i + 1] if len(sys.argv) > i + 1 and not sys.argv[i + 1].startswith("-") else ""
    return [a.strip().lower() for a in nxt.split(",") if a.strip()] or None


def selftest() -> int:
    import asyncio
    from capcut_mcp import server, catalog
    tools = asyncio.run(server.mcp.list_tools())
    print(f"MCP server: OK ({len(tools)} tools)")
    print(f"Effects catalog: OK ({len(catalog.KINDS)} kinds)")
    print(f"Project template: {'OK' if server.config.TEMPLATE_DIR.is_dir() else 'MISSING'}")
    return 0 if tools and server.config.TEMPLATE_DIR.is_dir() else 1


def main() -> int:
    # never keep the program folder as working folder: programs started from here would lock it against updates
    try:
        os.chdir(Path.home())
    except OSError:
        pass
    argv = sys.argv
    if "--version" in argv or "-V" in argv:
        from capcut_mcp import __version__
        print(f"CapCut-Bridge {__version__}")
        return 0
    if "--help" in argv or "-h" in argv or "/?" in argv:
        print(__doc__.strip())
        return 0
    if "--install" in argv:
        from capcut_mcp.register import install
        return install(_apps_after("--install"))
    if "--uninstall-app" in argv:
        from capcut_mcp.register import uninstall_app
        return uninstall_app(quiet="--quiet" in argv)
    if "--uninstall" in argv:
        from capcut_mcp.register import uninstall
        return uninstall(_apps_after("--uninstall"))
    if "--selftest" in argv:
        return selftest()
    if "--doctor" in argv:
        from capcut_mcp import doctor
        rep = doctor.run()
        print(doctor.format_text(rep))
        return 1 if rep["overall"] == doctor.FAIL else 0
    if "--panel" in argv or ("--serve" not in argv and sys.stdin is not None and sys.stdin.isatty()):
        from capcut_mcp.panel import main as panel
        pages = _apps_after("--panel") if "--panel" in argv else None
        return panel(pages[0] if pages else "overview")
    if getattr(sys, "frozen", False):  # tidy what an update made while this program was running left behind
        try:
            from capcut_mcp.register import INSTALL_DIR, sweep_old
            if Path(sys.executable).resolve().parent == INSTALL_DIR.resolve():
                sweep_old()
        except Exception:
            pass
    from capcut_mcp.server import main as serve
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
