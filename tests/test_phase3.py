"""Phase 3: checking exports the user makes in CapCut. Fake exports are rendered with ffmpeg into a temp folder.
Run: .venv/Scripts/python -I tests/test_phase3.py"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
M = ROOT / "research" / "testmedia"
tmp = Path(tempfile.mkdtemp(prefix="capcut_p3_"))
os.environ["CAPCUT_DRAFTS_DIR"] = str(tmp / "drafts")
os.environ["CAPCUT_MCP_HOME"] = str(tmp / "data")
(tmp / "drafts").mkdir()
EXP = tmp / "exports"
EXP.mkdir()

from capcut_mcp import server as S, config  # noqa: E402

FF = config.find_tool("ffmpeg")
NAME = "p3_test"


def call(tool, **kw):
    out = json.loads(getattr(S, tool)(**kw))
    if "error" in out:
        raise AssertionError(f"{tool} {kw.get('action')}: {out['error']}")
    return out


def render(dest, seconds, size="1920x1080", audio=True):
    args = [FF, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={seconds}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    else:
        args += ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo", "-t", str(seconds)]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(dest)]
    subprocess.run(args, check=True)


call("project", action="create", name=NAME, ratio="16:9")
call("timeline", action="add", project=NAME, path=str(M / "clipA.mp4"))          # 6 s
call("timeline", action="add", project=NAME, path=str(M / "voiceover.wav"))       # audio track

# no export yet: a clear error that says what to do
out = json.loads(S.app(action="check_export", project=NAME, folder=str(EXP)))
assert "error" in out and "Export" in out["error"], out

# matching export
D = call("project", action="inspect", name=NAME)["duration"]
time.sleep(1.1)
render(EXP / f"{NAME}.mp4", D)
r = call("app", action="check_export", project=NAME, folder=str(EXP), frames=4)
assert r["status"] == "ok", r
assert Path(r["preview"]).exists()
assert call("app", action="exports", project=NAME, folder=str(EXP))["exports"][0]["file"].endswith(f"{NAME}.mp4")

# wrong length + silent, in a newer file (newest export is the one checked)
time.sleep(1.1)
render(EXP / f"{NAME}(1).mp4", 4, audio=False)
r = call("app", action="check_export", project=NAME, folder=str(EXP), frames=0)
assert r["status"] == "check" and r["file"].endswith("(1).mp4"), r
assert any("length" in i for i in r["issues"]) and any("silent" in i for i in r["issues"]), r
assert "preview" not in r

# an MCP edit after the export makes it stale
time.sleep(1.1)
call("text", action="add", project=NAME, text="late change", start=0, duration=1)
r = call("app", action="check_export", project=NAME, file=str(EXP / f"{NAME}.mp4"), frames=0)
assert any("before the latest" in i for i in r["issues"]), r

# a different aspect ratio is flagged, same ratio at another resolution is not
time.sleep(1.1)
render(EXP / f"{NAME}_720.mp4", D, size="1280x720")
r = call("app", action="check_export", project=NAME, file=str(EXP / f"{NAME}_720.mp4"), frames=0)
assert not any("frame" in i for i in r.get("issues", [])), r
render(EXP / f"{NAME}_916.mp4", D, size="1080x1920")
r = call("app", action="check_export", project=NAME, file=str(EXP / f"{NAME}_916.mp4"), frames=0)
assert any("frame" in i for i in r["issues"]), r

print(json.dumps(call("app", action="status")))
print("PHASE3 OK", tmp)
