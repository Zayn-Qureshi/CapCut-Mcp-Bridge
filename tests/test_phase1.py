"""Phase 1: every action through the MCP tool functions, on a temp drafts folder.
Run: .venv/Scripts/python -I tests/test_phase1.py [--real NAME]  (--real writes into CapCut's folder)"""
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
M = ROOT / "research" / "testmedia"
real = "--real" in sys.argv
NAME = sys.argv[sys.argv.index("--real") + 1] if real else "phase1_test"
if not real:
    os.environ["CAPCUT_DRAFTS_DIR"] = tempfile.mkdtemp(prefix="capcut_drafts_")

from capcut_mcp import server as S  # noqa: E402


def call(tool, **kw):
    out = json.loads(getattr(S, tool)(**kw))
    if "error" in out:
        raise AssertionError(f"{tool} {kw.get('action')}: {out['error']}")
    return out


def expect_error(tool, **kw):
    out = json.loads(getattr(S, tool)(**kw))
    assert "error" in out, f"expected an error from {tool} {kw}"
    return out["error"]


def clips(track):
    s = call("project", action="inspect", name=NAME)
    t = next(t for t in s["tracks"] if t["track"] == track)
    return t["clips"]


call("project", action="create", name=NAME, ratio="16:9")
A, B, V = str(M / "clipA.mp4"), str(M / "clipB.mp4"), str(M / "voiceover.wav")

# 1-4 add video x3, image-less media, audio
a = call("timeline", action="add", project=NAME, path=A)["added"]
b = call("timeline", action="add", project=NAME, path=B)["added"]
c = call("timeline", action="add", project=NAME, path=A, source_in=2, source_out=5)["added"]
assert [x["end"] for x in clips("v0")] == [6.0, 11.0, 14.0]
vo = call("timeline", action="add", project=NAME, path=V, start=1)["added"]
# overlap is refused
expect_error("timeline", action="add", project=NAME, path=B, start=3)
# overlay on a new track
ov = call("timeline", action="add", project=NAME, path=B, start=3, track="new", scale=None)["added"]
assert call("timeline", action="set", project=NAME, clip=ov, scale=0.4, x=0.6, y=0.5, opacity=0.9)["changed"]
# split, trim, extend
sp = call("timeline", action="split", project=NAME, clip=a, at=2.5)
assert sp["left"] == a
call("timeline", action="trim", project=NAME, clip=sp["right"], tail=1)          # leaves a 1 s gap
expect_error("timeline", action="extend", project=NAME, clip=c, head=1)          # would overlap clip b
call("timeline", action="extend", project=NAME, clip=c, tail=1)                  # reveal 1 s more source
# speed, volume, fade
call("timeline", action="set", project=NAME, clip=b, speed=2)
call("timeline", action="set", project=NAME, clip=b, volume=0.5)
call("timeline", action="fade", project=NAME, clip=vo, fade_in=0.5, fade_out=1)
# duplicate, move, delete+ripple, close gaps
d = call("timeline", action="duplicate", project=NAME, clip=b)["clip"]
call("timeline", action="move", project=NAME, clip=d, start=20)
call("timeline", action="delete", project=NAME, clip=c, ripple=True)
call("timeline", action="close_gaps", project=NAME, track="v0")
v0 = clips("v0")
for prev, nxt in zip(v0, v0[1:]):
    assert abs(prev["end"] - nxt["start"]) < 0.001, f"gap left between {prev} and {nxt}"
# replace media keeps timing
before = next(x for x in v0 if x["id"] == b)
call("timeline", action="replace_media", project=NAME, clip=b, path=A)
after = next(x for x in clips("v0") if x["id"] == b)
assert (before["start"], before["end"]) == (after["start"], after["end"]) and after["media"] == "clipA.mp4"
# text add / replace / set
t1 = call("text", action="add", project=NAME, text="Title", start=0, duration=2.5, size=14, color="#FFCC00",
          bold=True, outline_color="#000000", y=0.6)["added"]
call("text", action="add", project=NAME, text="Caption line", start=3, duration=2, y=-0.8,
     background_color="#000000", background_alpha=0.6)
call("text", action="replace", project=NAME, clip=t1, text="New title")
call("text", action="set", project=NAME, clip=t1, scale=1.2)
assert clips("t0")[0]["text"] == "New title"
# track mute
call("timeline", action="track", project=NAME, track="a0", mute=True)
# batch: two steps, one save; failing batch saves nothing
before_snaps = call("project", action="snapshots", name=NAME)["count"]
call("batch", project=NAME, steps=[
    {"tool": "text", "action": "add", "args": {"text": "Batch 1", "start": 6, "duration": 1}},
    {"tool": "text", "action": "add", "args": {"text": "Batch 2", "start": 7, "duration": 1}}])
assert call("project", action="snapshots", name=NAME)["count"] == before_snaps + 1
n_text = len(clips("t0"))
expect_error("batch", project=NAME, steps=[
    {"tool": "text", "action": "add", "args": {"text": "ok", "start": 30, "duration": 1}},
    {"tool": "timeline", "action": "split", "args": {"clip": "zzzzzzzz", "at": 1}}])
assert len(clips("t0")) == n_text, "failed batch must not save"
# undo restores the previous state
call("text", action="add", project=NAME, text="to be undone", start=40, duration=1)
call("project", action="undo", name=NAME)
assert all(x["text"] != "to be undone" for x in clips("t0"))
# catalog
assert call("catalog", action="search", kind="transition", query="slide")["total"] > 0
print(json.dumps(call("project", action="inspect", name=NAME), indent=1)[:2500])
print("PHASE1 OK", os.environ.get("CAPCUT_DRAFTS_DIR", "(CapCut folder)"))
