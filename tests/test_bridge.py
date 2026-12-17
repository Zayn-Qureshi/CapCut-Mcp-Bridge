"""ClipBridge app tests: AI-app registration (in a fake home folder, so no real config is touched), the setup
check, the control panel's API and the command line. Run: .venv\\Scripts\\python -I tests\\test_bridge.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKE = Path(tempfile.mkdtemp(prefix="bridge home ü "))
# everything that names a user folder points into FAKE before the package is imported
os.environ.update(USERPROFILE=str(FAKE), HOME=str(FAKE), APPDATA=str(FAKE / "Roaming"), LOCALAPPDATA=str(FAKE / "Local"),
                  CAPCUT_MCP_HOME=str(FAKE / ".capcut-mcp"), CAPCUT_DRAFTS_DIR=str(FAKE / "drafts"))
(FAKE / "drafts").mkdir()
sys.path.insert(0, str(ROOT))
from capcut_mcp import register as R, panel, doctor, server as S  # noqa: E402

R._claude_cli = lambda: None   # never run the real claude CLI (it would change the real ~/.claude.json)
results = []


def check(cid, what, ok, detail=""):
    results.append((cid, what, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + cid, what, "" if ok else f"-> {detail}")


# ---------------- registration
assert str(R.HOME).startswith(str(FAKE)), "fake home not in effect"
cd = FAKE / "Roaming" / "Claude" / "claude_desktop_config.json"
cd.parent.mkdir(parents=True)
old = {"command": r"C:\x\.venv\Scripts\python.exe", "args": ["-m", "capcut_mcp"]}
other = {"command": "node", "args": ["other.js"]}
cd.write_text(json.dumps({"mcpServers": {"capcut": old, "other": other}, "keep": 1}), encoding="utf-8")
# this app under its old name (up to 1.1.0): entries, program folder, shortcut
old_exe = str(FAKE / "Local" / "CapCut-Bridge" / "app" / "CapCut-Bridge.exe")
(FAKE / ".cursor").mkdir()
(FAKE / ".cursor" / "mcp.json").write_text(json.dumps({"mcpServers": {"capcut-bridge": {"command": old_exe, "args": []}}}),
                                           encoding="utf-8")
(FAKE / ".codex").mkdir()
(FAKE / ".codex" / "config.toml").write_text('model = "x"\n\n[mcp_servers.capcut-bridge]\ncommand = ' + json.dumps(old_exe)
                                             + '\nargs = []\n\n[mcp_servers.other]\ncommand = "y"\n', encoding="utf-8")
(FAKE / "Local" / "CapCut-Bridge" / "app").mkdir(parents=True)
Path(old_exe).write_bytes(b"old program")
old_lnk = R.START_LNK.with_name("CapCut-Bridge.lnk")
old_lnk.parent.mkdir(parents=True, exist_ok=True)
old_lnk.write_bytes(b"old shortcut")
vs = FAKE / "Roaming" / "Code" / "User"
vs.mkdir(parents=True)
(vs / "mcp.json").write_text('{\n  // my servers\n  "servers": {"a": {"command": "b"},},\n}\n', encoding="utf-8")

st = {a["key"]: a for a in R.apps_status()}
check("R1", "apps found in the fake home", st["claude-desktop"]["found"] and st["cursor"]["found"] and st["codex"]["found"]
      and st["vscode"]["found"] and not st["windsurf"]["found"], {k: v["found"] for k, v in st.items()})
check("R2", "old hand-written 'capcut' entry is recognised", st["claude-desktop"]["legacy"] and not st["claude-desktop"]["added"])
check("R2b", "the old CapCut-Bridge entry is recognised as this app", st["cursor"]["legacy"] and not st["cursor"]["added"])
check("R3", "tool count read from the server", st["cursor"]["tools"] == f"all {R.tool_count()}", st["cursor"]["tools"])
code = R.install()
cfg = json.loads(cd.read_text(encoding="utf-8"))["mcpServers"]
check("R4", "install adds clipbridge to Claude Desktop and replaces the old entry", "clipbridge" in cfg and "capcut" not in cfg
      and cfg["other"] == other and json.loads(cd.read_text(encoding="utf-8"))["keep"] == 1, cfg)
check("R5", "the config was backed up first", any(p.name.startswith("claude_desktop_config.json.backup-") for p in cd.parent.iterdir()))
entry = cfg["clipbridge"]
check("R6", "from source the entry runs bridge.py --serve", entry["args"][-2:] == [str(ROOT / "bridge.py"), "--serve"], entry)
check("R7", "Cursor, VS Code (with comments) and Codex were added", "clipbridge" in R._load_json(FAKE / ".cursor" / "mcp.json")["mcpServers"]
      and "clipbridge" in R._load_json(vs / "mcp.json")["servers"] and R._load_json(vs / "mcp.json")["servers"]["a"] == {"command": "b"}
      and "[mcp_servers.clipbridge]" in (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8")
      and "[mcp_servers.other]" in (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8"))
check("R7b", "old CapCut-Bridge entries replaced in Cursor and Codex", "capcut-bridge" not in R._load_json(FAKE / ".cursor" / "mcp.json")["mcpServers"]
      and "capcut-bridge" not in (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8"),
      (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8"))
held = open(old_exe, "rb")   # an old copy still running: its folder can't be renamed
R.retire_old_name()
check("R7c", "the old shortcut goes; a folder still in use is left whole", not old_lnk.exists()
      and Path(old_exe).read_bytes() == b"old program")
held.close()
gone = R.sweep_old()
check("R7d", "removed by a later sweep once nothing uses it", not (FAKE / "Local" / "CapCut-Bridge").exists(), gone)
check("R8", "VS Code entry is typed stdio", R._load_json(vs / "mcp.json")["servers"]["clipbridge"].get("type") == "stdio")
check("R9", "install reports success when every app worked", code == 0, code)
R.install()
check("R10", "installing twice leaves one entry", list(json.loads(cd.read_text(encoding="utf-8"))["mcpServers"]).count("clipbridge") == 1
      and (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8").count("[mcp_servers.clipbridge]") == 1)
st = {a["key"]: a for a in R.apps_status()}
check("R11", "status shows them added", all(st[k]["added"] for k in ("claude-desktop", "cursor", "codex", "vscode")))
reg = R.registered()
check("R12", "setup check sees the apps", reg.get("Claude Desktop") and reg.get("Cursor"), reg)
R.remove_app("cursor")
check("R13", "remove takes it out of Cursor only", "clipbridge" not in R._load_json(FAKE / ".cursor" / "mcp.json").get("mcpServers", {})
      and "clipbridge" in json.loads(cd.read_text(encoding="utf-8"))["mcpServers"])
R.uninstall()
check("R14", "uninstall removes it everywhere, other servers stay", "clipbridge" not in json.loads(cd.read_text(encoding="utf-8"))["mcpServers"]
      and "other" in json.loads(cd.read_text(encoding="utf-8"))["mcpServers"]
      and "clipbridge" not in (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8")
      and "[mcp_servers.other]" in (FAKE / ".codex" / "config.toml").read_text(encoding="utf-8"))
check("R15", "unknown app name is refused", R.install(["notanapp"]) == 1)
check("R16", "MCP JSON for other apps", "clipbridge" in json.loads(R.mcp_json())["mcpServers"])

# ---------------- setup check
rep = doctor.run(quick=True)
names = {c["check"]: c for c in rep["checks"]}
check("D1", "setup check runs and has every group", {"Editing", "Voice (optional)", "AI apps"} <= {c["group"] for c in rep["checks"]})
check("D2", "an empty projects folder is writable and OK", names["Projects folder"]["status"] == "ok", names["Projects folder"])
check("D3", "every non-OK check says how to fix it", all(c.get("fix") for c in rep["checks"] if c["status"] != "ok"),
      [c["check"] for c in rep["checks"] if c["status"] != "ok" and not c.get("fix")])
missing = FAKE / "nope"
os.environ["CAPCUT_DRAFTS_DIR"] = str(missing)
check("D4", "a missing projects folder fails with a fix", next(c for c in doctor.run(quick=True)["checks"] if c["check"] == "Projects folder")["status"] == "fail")
os.environ["CAPCUT_DRAFTS_DIR"] = str(FAKE / "drafts")
check("D5", "text report", "Overall:" in doctor.format_text(rep))

# ---------------- panel API (the same tools AI apps call)
A = panel.Api()
S.project(action="create", name="panel test", ratio="9:16")
media = ROOT / "research" / "testmedia" / "clipA.mp4"
S.timeline(action="add", project="panel test", path=str(media), source_out=2)
S.text(action="add", project="panel test", text="Hello", start=0, duration=1)
r = A.projects()
p = next((x for x in r["data"]["projects"] if x["name"] == "panel test"), None) if r["ok"] else None
check("P1", "projects list with undo counts", p and p["undo"] >= 2 and p["duration"] > 0 and not p["open"], r)
d = A.project_detail("panel test")
check("P2", "project details: tracks, size, undo points", d["ok"] and d["data"]["size"] == "1080x1920" and len(d["data"]["undo"]) >= 2
      and {t["type"] for t in d["data"]["tracks"]} >= {"video", "text"}, d)
first = d["data"]["undo"][-1]["id"]
u = A.undo("panel test", first)
after = A.project_detail("panel test")["data"]
check("P3", "restore an undo point (and the restore is itself undoable)", u["ok"] and len(after["undo"]) == len(d["data"]["undo"]) + 1
      and sum(t["clips"] for t in after["tracks"]) < sum(t["clips"] for t in d["data"]["tracks"]), (u, after["tracks"]))
(FAKE / "drafts" / "panel test" / ".locked").write_text("")
u2 = A.undo("panel test", first)
check("P4", "restore is refused while the project is open in CapCut", not u2["ok"] and "CapCut" in u2["error"], u2)
(FAKE / "drafts" / "panel test" / ".locked").unlink()
check("P5", "an unknown project gives a clean error", not A.project_detail("no such")["ok"])
t = A.tools()
names = [x["name"] for x in t["data"]]
check("P6", "tools are read from the server, with their actions", t["ok"] and len(names) == R.tool_count() and "style" in names
      and "learn" in next(x for x in t["data"] if x["name"] == "style")["actions"], names)
g = A.guides()
check("P7", "guides list and read", g["ok"] and len(g["data"]) >= 10 and "text" in A.guide(g["data"][0]["topic"])["data"])
check("P8", "styles: empty list, then a clean error for a missing one", A.styles()["data"] == [] and not A.style_show("nope")["ok"])
S.style(action="learn", name="panel style", projects=["panel test"])
check("P9", "a learned style shows up and can be removed", [s["name"] for s in A.styles()["data"]] == ["panel style"]
      and A.style_show("panel style")["ok"] and A.style_remove("panel style")["ok"] and A.styles()["data"] == [])
s = A.status()
check("P10", "status", s["ok"] and s["data"]["projects"] == 1 and "running" in s["data"], s)
check("P11", "image refuses non-images and missing files", A.image(str(ROOT / "bridge.py"))["data"] == "" and A.image(str(FAKE / "x.jpg"))["data"] == "")
check("P12", "open_path refuses a missing path", not A.open_path(str(FAKE / "missing"))["ok"])
check("P13", "info and install state from source", A.info()["data"]["version"] and A.install_state()["data"]["installed"])
from capcut_mcp.panel_ui import HTML  # noqa: E402
check("P14", "the panel page has every page wired", all(f'data-p="{pg}"' in HTML for pg in panel.PAGES))
check("P15", "the action parser reads both description styles", panel._actions("x\naction: add | cut\n- show | hide (n): x\n- zoom: y") == ["add", "cut", "show", "hide", "zoom"],
      panel._actions("x\naction: add | cut\n- show | hide (n): x\n- zoom: y"))

# ---------------- command line
py = [sys.executable, "-I", str(ROOT / "bridge.py")]
env = {**os.environ}
v = subprocess.run(py + ["--version"], capture_output=True, text=True, timeout=60, env=env)
check("C1", "--version", v.returncode == 0 and "ClipBridge" in v.stdout, v.stdout + v.stderr)
h = subprocess.run(py + ["--help"], capture_output=True, text=True, timeout=60, env=env)
check("C2", "--help lists the flags", "--install" in h.stdout and "--panel" in h.stdout)
st_ = subprocess.run(py + ["--selftest"], capture_output=True, text=True, timeout=120, env=env)
check("C3", "--selftest", st_.returncode == 0 and "MCP server: OK" in st_.stdout, st_.stdout + st_.stderr[-500:])
dr = subprocess.run(py + ["--doctor"], capture_output=True, text=True, timeout=180, env=env)
check("C4", "--doctor prints the checks", "Overall:" in dr.stdout, dr.stdout[-300:] + dr.stderr[-300:])

# ---------------- updating while AI apps run the program
# A copy of ping.exe stands in for a running ClipBridge.exe: Windows won't overwrite or delete it while it
# runs, but lets it be renamed. A file opened without delete sharing stands in for base_library.zip.
import time  # noqa: E402
inst = FAKE / "Local" / "ClipBridge" / "app"
newb = FAKE / "newbuild"
for d, ver in ((inst, b"old"), (newb, b"new")):
    (d / "_internal").mkdir(parents=True, exist_ok=True)
    shutil.copy(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "PING.EXE", d / "ClipBridge.exe")
    (d / "_internal" / "lib.pyd").write_bytes(b"lib " + ver)
    import zipfile  # noqa: E402
    with zipfile.ZipFile(d / "_internal" / "base_library.zip", "w",
                         zipfile.ZIP_DEFLATED if ver == b"new" else zipfile.ZIP_STORED) as z:  # same files, other bytes
        z.writestr("os.pyc", b"same in both builds")
with open(newb / "ClipBridge.exe", "ab") as f:
    f.write(b"new build")
(newb / "_internal" / "added.txt").write_text("new file")
R.INSTALL_DIR, R.integrate = inst, (lambda: None)
R.config.FROZEN, real_exe = True, sys.executable
sys.executable = str(newb / "ClipBridge.exe")
run = subprocess.Popen([str(inst / "ClipBridge.exe"), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
held = os.open(str(inst / "_internal" / "base_library.zip"), os.O_RDONLY)   # no delete sharing: can't be renamed
time.sleep(1)
try:
    msg = R.copy_program()
except SystemExit as e:
    msg = f"refused: {e}"
check("U1", "installs while the old program runs", "while AI apps were using it" in msg, msg)
check("U2", "changed and new files are in", (inst / "ClipBridge.exe").read_bytes().endswith(b"new build")
      and (inst / "_internal" / "lib.pyd").read_bytes() == b"lib new" and (inst / "_internal" / "added.txt").exists())
check("U3", "the running copy keeps going", run.poll() is None)
check("U4", "an unchanged file in use (same zip contents, other bytes) is left alone", not list(inst.rglob("base_library.zip.old-*")))
check("U5", "the old files wait, set aside", len(list(inst.rglob("*.old-*"))) == 2, sorted(p.name for p in inst.rglob("*.old-*")))
run.kill(); run.wait()
time.sleep(0.5)
R.sweep_old()
check("U6", "removed once nothing uses them", not list(inst.rglob("*.old-*")), sorted(p.name for p in inst.rglob("*.old-*")))
with zipfile.ZipFile(newb / "_internal" / "base_library.zip", "w") as z:   # a changed file that can't move
    z.writestr("os.pyc", b"changed this time")
with open(newb / "ClipBridge.exe", "ab") as f:
    f.write(b" again")
before = {p.name: p.read_bytes() for p in inst.rglob("*") if p.is_file()}
try:
    msg = R.copy_program()
except SystemExit as e:
    msg = f"refused: {e}"
after = {p.name: p.read_bytes() for p in inst.rglob("*") if p.is_file()}
check("U7", "a changed file that can't move: refused, nothing changed", msg.startswith("refused") and "Nothing was changed" in msg
      and before == after, (msg, set(after) ^ set(before)))
os.close(held)
sys.executable, R.config.FROZEN = real_exe, False

shutil.rmtree(FAKE, ignore_errors=True)
bad = [r for r in results if not r[2]]
print(f"TOTAL {len(results)}: {len(results) - len(bad)} pass, {len(bad)} fail")
sys.exit(1 if bad else 0)
