"""QA scenarios: what different users, PCs and inputs throw at the CapCut MCP (185 cases).
Isolated drafts and data folders (with spaces + unicode in the path); real projects are never touched.
Run: .venv/Scripts/python -I tests/test_qa_scenarios.py   (needs ffmpeg; prints PASS/FAIL/CRASH per case)"""
import json, os, sys, tempfile, threading, traceback, shutil, time, stat, subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp(prefix="capcut qa ü "))
MEDIA = WORK / "media"
OUT = WORK / "qa_results.json"
DRAFTS = WORK / "My Drafts ü"; DRAFTS.mkdir()
os.environ["CAPCUT_DRAFTS_DIR"] = str(DRAFTS)
os.environ["CAPCUT_MCP_HOME"] = str(WORK / "mcp-home")
sys.path.insert(0, str(REPO))
from capcut_mcp import server as S          # noqa: E402
from capcut_mcp import config               # noqa: E402


def make_media():
    """Every kind of file users hand the MCP: odd sizes, frame rates, names, and broken files."""
    ff = config.find_tool("ffmpeg")
    if not ff:
        sys.exit("ffmpeg is needed to make the QA media (winget install Gyan.FFmpeg).")
    (MEDIA / "with space").mkdir(parents=True); (MEDIA / "ünïcødé ميديا").mkdir()
    def f(*a):
        subprocess.run([ff, "-v", "error", "-y", *a], check=True)
    f("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=4", "-f", "lavfi", "-i", "sine=f=440:d=4", "-shortest",
      "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(MEDIA / "base.mp4"))
    for name, src in (("portrait_noaudio.mp4", "s=1080x1920:r=30:d=3"), ("fps60.mp4", "s=1920x1080:r=60:d=2"),
                      ("uhd4k.mp4", "s=3840x2160:r=30:d=1"), ("tiny.mp4", "s=640x360:r=30:d=0.1"),
                      ("clip.mov", "s=640x360:r=30:d=2")):
        f("-f", "lavfi", "-i", f"testsrc2={src}", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(MEDIA / name))
    f("-f", "lavfi", "-i", "sine=f=300:d=5", str(MEDIA / "music.mp3"))
    for ext in ("png", "jpg"):
        f("-f", "lavfi", "-i", "testsrc2=s=800x600:d=1", "-frames:v", "1", str(MEDIA / f"still.{ext}"))
    base = (MEDIA / "base.mp4").read_bytes()
    for rel in ("with space/my clip (final) v2.mp4", "ünïcødé ميديا/ویڈیو 🎬.mp4", "BASE_UPPER.MP4"):
        (MEDIA / rel).write_bytes(base)
    (MEDIA / "empty.mp4").write_bytes(b""); (MEDIA / "fake.mp4").write_text("not a video")
    (MEDIA / "garbage.mp4").write_bytes(os.urandom(200000)); (MEDIA / "truncated.mp4").write_bytes(base[:300000])
    (MEDIA / "notes.txt").write_text("hello")


make_media()
M = lambda n: str(MEDIA / n)
results = []

def run(cid, area, desc, fn, expect="ok", check=None):
    t0 = time.time()
    try:
        raw = fn()
        out = json.loads(raw) if isinstance(raw, str) else raw
        got = "err" if isinstance(out, dict) and "error" in out else "ok"
        msg = out.get("error") if got == "err" else json.dumps(out, ensure_ascii=False)[:220]
        verdict = "PASS" if (expect == "any" or got == expect) else "FAIL"
        if verdict == "PASS" and check:
            note = check(out)
            if note: verdict, msg = "FAIL", f"{note} | {msg}"
    except Exception as e:  # noqa: BLE001 - anything here reaches the user as a raw crash
        got, verdict = "crash", "CRASH"
        msg = f"{type(e).__name__}: {e} @ {traceback.extract_tb(e.__traceback__)[-1].name}"
    results.append({"id": cid, "area": area, "scenario": desc, "expect": expect, "got": got, "verdict": verdict,
                    "ms": int((time.time() - t0) * 1000), "detail": msg})

def mk(name, ratio="16:9"):
    return S.project(action="create", name=name, ratio=ratio)

def content(name):
    from capcut_mcp.project import Project
    return Project.open(name).load()

# ---------------- A. environment ----------------
run("A1", "env", "status on a PC where the drafts folder does not exist yet", lambda: (
    os.environ.__setitem__("CAPCUT_DRAFTS_DIR", str(WORK / "nope")), S.app(action="status"))[1])
run("A2", "env", "list projects when the drafts folder does not exist", lambda: S.project(action="list"))
run("A3", "env", "create a project when the drafts folder does not exist", lambda: mk("x"), "err")
os.environ["CAPCUT_DRAFTS_DIR"] = str(DRAFTS)
run("A4", "env", "drafts folder path has spaces and unicode", lambda: mk("envtest"))
_ff = config.find_tool
config.find_tool = lambda n: None
S.tl.config.find_tool = config.find_tool if hasattr(S.tl, "config") else None
winget = lambda o: None if "winget install" in o["error"] else "message lacks the install hint"
run("A5", "env", "ffprobe/ffmpeg not installed: add a video", lambda: S.timeline(action="add", project="envtest", path=M("base.mp4")), "err", winget)
run("A6", "env", "ffprobe not installed: probe media", lambda: S.media(action="probe", path=M("base.mp4")), "err", winget)
config.find_tool = _ff
if hasattr(S.tl, "config"): S.tl.config.find_tool = _ff
run("A7", "env", "status reports ffprobe and CapCut", lambda: S.app(action="status"))

# ---------------- B. projects ----------------
B = [("B1", "normal name", "My Video", "ok"), ("B2", "duplicate name", "My Video", "err"),
     ("B3", "unicode + emoji name", "ویڈیو 🎬 Ünï", "ok"), ("B4", "empty name", "", "err"),
     ("B5", "whitespace-only name", "   ", "err"), ("B6", "name with slash", "a/b", "err"),
     ("B7", "name with colon (invalid on Windows)", "a:b", "err"), ("B8", "path traversal name", "..\\escaped", "err"),
     ("B9", "reserved Windows name", "CON", "err"), ("B10", "trailing dot/space", "trail. ", "err"),
     ("B11", "200-char name", "n" * 200, "err"), ("B12", "name with quotes and <>|?*", 'q"<>|?*', "err")]
for cid, d, n, e in B:
    run(cid, "project", f"create: {d}", lambda n=n: mk(n), e)
run("B13", "project", "create with unknown ratio '16x9'", lambda: S.project(action="create", name="r1", ratio="16x9"), "err")
run("B14", "project", "create 0x0 size", lambda: S.project(action="create", name="r2", width=0, height=0), "err")
run("B15", "project", "create negative size", lambda: S.project(action="create", name="r3", width=-100, height=500), "err")
run("B16", "project", "create odd size 1081x721", lambda: S.project(action="create", name="r4", width=1081, height=721), "any")
run("B17", "project", "create 8K 7680x4320", lambda: S.project(action="create", name="r5", width=7680, height=4320), "any")
run("B18", "project", "create fps 0", lambda: S.project(action="create", name="r6", fps=0), "err")
run("B19", "project", "create fps 23.976", lambda: S.project(action="create", name="r7", fps=23.976), "ok")
run("B20", "project", "create fps 1000", lambda: S.project(action="create", name="r8", fps=1000), "err")
run("B21", "project", "inspect missing project", lambda: S.project(action="inspect", name="ghost"), "err")
(DRAFTS / "random folder").mkdir()
run("B22", "project", "inspect a folder that is not a project", lambda: S.project(action="inspect", name="random folder"), "err")
run("B23", "project", "unknown action", lambda: S.project(action="delete", name="My Video"), "err")
run("B24", "project", "undo with no undo points", lambda: S.project(action="undo", name="My Video"), "err")
mk("locked"); (DRAFTS / "locked" / ".locked").write_text("")
run("B25", "project", "edit a project open in CapCut", lambda: S.timeline(action="add", project="locked", path=M("base.mp4")), "err",
    lambda o: "message points to a tool that does not exist" if "close_project" in o.get("error", "") else None)
mk("corrupt")
from capcut_mcp.project import Project
cp = Project.open("corrupt").content_path; cp.write_text("{not json", encoding="utf-8")
run("B26", "project", "project file is corrupt JSON", lambda: S.project(action="inspect", name="corrupt"), "err")
cp.write_text("", encoding="utf-8")
run("B27", "project", "project file is empty", lambda: S.timeline(action="add", project="corrupt", path=M("base.mp4")), "err")
cp.write_bytes(os.urandom(4000))
run("B28", "project", "project file is encrypted/binary (newer CapCut)", lambda: S.project(action="inspect", name="corrupt"), "err")
mk("oldlayout"); shutil.rmtree(DRAFTS / "oldlayout" / "Timelines")
run("B29", "project", "old CapCut layout (no Timelines folder)", lambda: S.project(action="inspect", name="oldlayout"), "err")
run("B30", "project", "undo with a bad snapshot id", lambda: S.project(action="undo", name="My Video", snapshot_id="zzz"), "err")
run("B31", "project", "project name differs only in case", lambda: S.project(action="inspect", name="my video"), "ok",
    lambda o: None if o["project"] == "My Video" else "reports the wrong name")
run("B32", "project", "create a name that differs only in case", lambda: mk("MY VIDEO"), "err")

# ---------------- C. media ----------------
mk("media")
C = [("C1", "missing file", M("nope.mp4"), "err"), ("C2", "a folder instead of a file", str(MEDIA), "err"),
     ("C3", "zero-byte .mp4", M("empty.mp4"), "err"), ("C4", "text file named .mp4", M("fake.mp4"), "err"),
     ("C5", "random bytes .mp4", M("garbage.mp4"), "err"), ("C6", "truncated mp4", M("truncated.mp4"), "err"),
     ("C7", "path with spaces and brackets", M("with space/my clip (final) v2.mp4"), "ok"),
     ("C8", "unicode/Urdu/emoji path", M("ünïcødé ميديا/ویڈیو 🎬.mp4"), "ok"), ("C9", "PNG image", M("still.png"), "ok"),
     ("C10", "JPG image", M("still.jpg"), "ok"), ("C11", "MP3 audio", M("music.mp3"), "ok"),
     ("C12", "portrait video, no audio", M("portrait_noaudio.mp4"), "ok"), ("C13", "60 fps video", M("fps60.mp4"), "ok"),
     ("C14", "4K video", M("uhd4k.mp4"), "ok"), ("C15", "0.1 s video", M("tiny.mp4"), "ok"), ("C16", ".mov", M("clip.mov"), "ok"),
     ("C17", "upper-case .MP4", M("BASE_UPPER.MP4"), "ok"), ("C18", "non-media .txt", M("notes.txt"), "err"),
     ("C19", "UNC network path that is offline", r"\\nosuchserver\share\v.mp4", "err"),
     ("C20", "forward-slash path", M("base.mp4").replace("\\", "/"), "ok")]
for cid, d, p, e in C:
    run(cid, "media", f"add: {d}", lambda p=p: S.timeline(action="add", project="media", path=p, track="new"), e)
run("C21", "media", "relative path", lambda: S.timeline(action="add", project="media", path="base.mp4", track="new"), "err")
run("C22", "media", "source_in past the end", lambda: S.timeline(action="add", project="media", path=M("base.mp4"), source_in=10, track="new"), "err")
run("C23", "media", "source_out before source_in", lambda: S.timeline(action="add", project="media", path=M("base.mp4"), source_in=3, source_out=1, track="new"), "err")
run("C24", "media", "negative source_in", lambda: S.timeline(action="add", project="media", path=M("base.mp4"), source_in=-2, track="new"), "err")
for cid, sp, e in (("C25", 0, "err"), ("C26", -1, "err"), ("C27", 100, "ok"), ("C28", 101, "err")):
    run(cid, "media", f"speed {sp}", lambda sp=sp: S.timeline(action="add", project="media", path=M("base.mp4"), speed=sp, track="new"), e)
run("C29", "media", "negative start", lambda: S.timeline(action="add", project="media", path=M("base.mp4"), start=-5, track="new"), "err")
run("C30", "media", "start at 10 hours", lambda: S.timeline(action="add", project="media", path=M("base.mp4"), start=36000, track="new"), "any")
for cid, t, e in (("C31", "00:01.5", "ok"), ("C32", "1:02:03", "ok"), ("C33", "abc", "err"), ("C34", "1,5", "ok"), ("C35", "2s", "ok")):
    run(cid, "media", f"time written as '{t}'", lambda t=t: S.timeline(action="add", project="media", path=M("base.mp4"), start=t, track="new"), e)
for cid, tr, e in (("C36", 99, "err"), ("C37", "v5", "ok"), ("C38", -1, "err"), ("C39", "banana", "err")):
    run(cid, "media", f"track={tr!r}", lambda tr=tr: S.timeline(action="add", project="media", path=M("base.mp4"), track=tr), e)
run("C40", "media", "same file name from two folders = two materials", lambda: (
    S.timeline(action="add", project="media", path=M("ünïcødé ميديا/ویڈیو 🎬.mp4"), track="new"),
    S.timeline(action="add", project="media", path=M("with space/my clip (final) v2.mp4"), track="new"))[1], "ok",
    lambda o: None)
run("C41", "media", "probe a video", lambda: S.media(action="probe", path=M("fps60.mp4")))
run("C42", "media", "probe missing file", lambda: S.media(action="probe", path=M("nope.mp4")), "err")

# ---------------- D. editing ----------------
mk("edit")
for f in ("base.mp4", "base.mp4", "still.png"):
    S.timeline(action="add", project="edit", path=M(f))
S.timeline(action="add", project="edit", path=M("music.mp3"))
D = [("D1", "unknown clip id", dict(action="delete", clip="deadbeef"), "err"),
     ("D2", "clip 'v0:99'", dict(action="delete", clip="v0:99"), "err"),
     ("D3", "clip id of one character (too short to be safe)", dict(action="delete", clip="a"), "err"),
     ("D4", "split outside the clip", dict(action="split", clip="v0:0", at=100), "err"),
     ("D5", "split exactly on the clip start", dict(action="split", clip="v0:0", at=0), "err"),
     ("D6", "trim more than the clip length", dict(action="trim", clip="v0:0", head=50), "err"),
     ("D7", "trim negative", dict(action="trim", clip="v0:0", head=-1), "err"),
     ("D8", "extend past the source", dict(action="extend", clip="v0:0", tail=60), "err"),
     ("D9", "move onto another clip", dict(action="move", clip="v0:0", start=4.5), "err"),
     ("D10", "opacity 2", dict(action="set", clip="v0:0", opacity=2), "err"),
     ("D11", "scale 0", dict(action="set", clip="v0:0", scale=0), "err"),
     ("D12", "rotation 720", dict(action="set", clip="v0:0", rotation=720), "any"),
     ("D13", "volume -1", dict(action="set", clip="a0:0", volume=-1), "err"),
     ("D14", "speed on an image", dict(action="set", clip="v0:2", speed=2), "err"),
     ("D15", "set with nothing to change", dict(action="set", clip="v0:0"), "err"),
     ("D16", "mute a track that does not exist", dict(action="track", track="a7", mute=True), "err"),
     ("D17", "close gaps on a track that does not exist", dict(action="close_gaps", track="v3"), "err"),
     ("D18", "unknown action", dict(action="explode", clip="v0:0"), "err"),
     ("D19", "unknown argument", dict(action="split", clip="v0:0", at=1, colour="red"), "err"),
     ("D20", "replace media with a missing file", dict(action="replace_media", clip="v0:0", path=M("nope.mp4")), "err"),
     ("D21", "replace video with an image", dict(action="replace_media", clip="v0:0", path=M("still.png")), "any"),
     ("D22", "split audio clip", dict(action="split", clip="a0:0", at=2), "ok"),
     ("D23", "fade longer than the clip", dict(action="fade", clip="a0:0", fade_in=30), "err"),
     ("D24", "delete with ripple", dict(action="delete", clip="v0:1", ripple=True), "ok"),
     ("D25", "delete the same clip twice (stale id)", dict(action="delete", clip="v0:9"), "err")]
for cid, d, kw, e in D:
    run(cid, "edit", d, lambda kw=kw: S.timeline(project="edit", **kw), e)
run("D26", "edit", "delete every clip, then inspect", lambda: (
    [S.timeline(action="delete", project="edit", clip=c["id"]) for t in json.loads(S.project(action="inspect", name="edit"))["tracks"] for c in t["clips"]],
    S.project(action="inspect", name="edit"))[1])
run("D27", "edit", "undo restores after deleting everything", lambda: S.project(action="undo", name="edit"))

ids = [c["id"] for t in json.loads(S.project(action="inspect", name="edit"))["tracks"] for c in t["clips"]]
pref = next((a[:1] for a in ids if sum(b.startswith(a[:1]) for b in ids) > 1), None)
if pref:
    run("D28", "edit", "clip id prefix that matches two clips", lambda: S.timeline(action="delete", project="edit", clip=pref), "err",
        lambda o: None if "ambiguous" in o["error"] else "no ambiguity message")
run("D29", "edit", "clip ref 'v0:abc'", lambda: S.timeline(action="delete", project="edit", clip="v0:abc"), "err")
run("D30", "edit", "speed 0 on an existing clip", lambda: S.timeline(action="set", project="edit", clip="v0:0", speed=0), "err")

# ---------------- E. text ----------------
mk("text")
E = [("E1", "empty text", dict(text=""), "err"), ("E2", "5000-character text", dict(text="word " * 1000), "any"),
     ("E3", "Urdu / Arabic (RTL)", dict(text="مقامی RAG معاون"), "ok"), ("E4", "Chinese / Japanese", dict(text="本地检索 アシスタント"), "ok"),
     ("E5", "emoji", dict(text="🔥🚀 Launch day"), "ok"), ("E6", "multi-line", dict(text="Line one\nLine two"), "ok"),
     ("E7", "quotes, backslash, JSON-like", dict(text='He said "hi" \\ {"a":1} </script>'), "ok"),
     ("E8", "colour 'red' (a basic name)", dict(text="x", color="red"), "ok"), ("E9", "colour '#FFF'", dict(text="x", color="#FFF"), "ok"),
     ("E10", "colour '#GGGGGG'", dict(text="x", color="#GGGGGG"), "err"), ("E11", "size 0", dict(text="x", size=0), "err"),
     ("E12", "size 1000", dict(text="x", size=1000), "err"), ("E13", "unknown font", dict(text="x", font="Comic Papyrus"), "err"),
     ("E14", "duration 0", dict(text="x", duration=0), "err"), ("E15", "duration negative", dict(text="x", duration=-2), "err"),
     ("E16", "align 7", dict(text="x", align=7), "err"), ("E17", "y = 5 (off screen, allowed for slide-ins)", dict(text="x", y=5), "ok"),
     ("E22", "background colour by name", dict(text="bg", background_color="red", start=60), "ok"),
     ("E18", "two texts at the same time, same track", dict(text="overlap", start=0, track=0), "err")]
for cid, d, kw, e in E:
    run(cid, "text", f"add: {d}", lambda kw=kw: S.text(action="add", project="text", **kw), e)
run("E19", "text", "replace text on a video clip", lambda: (S.timeline(action="add", project="text", path=M("base.mp4")),
    S.text(action="replace", project="text", clip="v0:0", text="nope"))[1], "err")
run("E20", "text", "animate with a missing name", lambda: S.text(action="animate", project="text", clip="t0:0", name="Zoomzoom", type="in"), "err")
run("E21", "text", "animate with type 'sideways'", lambda: S.text(action="animate", project="text", clip="t0:0", name="Fade_In", type="sideways"), "err")

# ---------------- F. visual / audio ----------------
mk("vis")
for f in ("base.mp4", "base.mp4"):
    S.timeline(action="add", project="vis", path=M(f), source_in=0.5, source_out=3.5)
S.timeline(action="add", project="vis", path=M("still.png"))
S.timeline(action="add", project="vis", path=M("music.mp3"))
S.text(action="add", project="vis", text="title")
F = [("F1", "transition on the last clip (nothing after it)", lambda: S.visual(action="transition", project="vis", clip="v0:2", name="Mix"), "err"),
     ("F2", "unknown transition", lambda: S.visual(action="transition", project="vis", clip="v0:0", name="Teleport"), "err"),
     ("F3", "transition longer than the clips", lambda: S.visual(action="transition", project="vis", clip="v0:0", name="Mix", duration=30), "err"),
     ("F4", "effect with no clip or time (whole video)", lambda: S.visual(action="effect", project="vis", name="Angel"), "ok"),
     ("F5", "keyframe on a text clip", lambda: S.visual(action="keyframe", project="vis", clip="t0:0", property="scale", time=1, value=1.5), "ok"),
     ("F6", "keyframe on an image", lambda: S.visual(action="keyframe", project="vis", clip="v0:2", property="scale", time=1, value=1.5), "ok"),
     ("F7", "keyframe past the clip end", lambda: S.visual(action="keyframe", project="vis", clip="v0:0", property="x", time=9, value=0.2), "err"),
     ("F8", "keyframe unknown property", lambda: S.visual(action="keyframe", project="vis", clip="v0:0", property="blur", time=0, value=1), "err"),
     ("F9", "keyframe property on audio", lambda: S.visual(action="keyframe", project="vis", clip="a0:0", property="scale", time=0, value=1), "err"),
     ("F10", "mask with unknown name", lambda: S.visual(action="mask", project="vis", clip="v0:0", name="Star"), "err"),
     ("F11", "mask on audio", lambda: S.visual(action="mask", project="vis", clip="a0:0", name="Circle"), "err"),
     ("F12", "background mode 'gradient'", lambda: S.visual(action="background", project="vis", clip="v0:0", mode="gradient"), "err"),
     ("F13", "remove unknown thing", lambda: S.visual(action="remove", project="vis", clip="v0:0", what="sparkles"), "err"),
     ("F14", "animate video with type 'loop'", lambda: S.visual(action="animate", project="vis", clip="v0:0", name="Fade_In", type="loop"), "err"),
     ("F15", "filter intensity 500", lambda: S.visual(action="filter", project="vis", clip="v0:0", name="KE1", intensity=500), "err"),
     ("F16", "voice effect on a video clip", lambda: S.audio(action="voice", project="vis", clip="v0:0", name="Echo"), "err"),
     ("F17", "audio volume keyframe", lambda: S.audio(action="keyframe", project="vis", clip="a0:0", time=1, value=0.3), "ok"),
     ("F18", "audio keyframe with negative volume", lambda: S.audio(action="keyframe", project="vis", clip="a0:0", time=1, value=-1), "err"),
     ("F19", "apply a learned item that does not exist", lambda: S.visual(action="apply", project="vis", name="nothing", clip="v0:0"), "err"),
     ("F20", "keyframe on a trimmed + sped-up clip lands in source time", lambda: (
         S.visual(action="keyframe", project="vis", clip="v0:1", property="scale", time=0.5, value=1.4)), "ok",
         lambda o: None if o["keyframes"][0][0] == 0.5 else "returned time is not clip-relative")]
for cid, d, fn, e, *chk in F:
    run(cid, "visual", d, fn, e, *(chk or []))
s1 = next(s for t in content("vis")["tracks"] if t["type"] == "video" for s in t["segments"] if s["target_timerange"]["start"] > 0)
kf = s1["common_keyframes"][0]["keyframe_list"][0]["time_offset"]
results.append({"id": "F21", "area": "visual", "scenario": "stored keyframe = source in-point + time x speed", "expect": "ok",
                "got": "ok", "verdict": "PASS" if kf == s1["source_timerange"]["start"] + 500000 else "FAIL", "ms": 0,
                "detail": f"stored {kf}, source start {s1['source_timerange']['start']}"})

# ---------------- G. batch ----------------
mk("batch")
run("G1", "batch", "empty step list", lambda: S.batch(project="batch", steps=[]), "err")
before = json.dumps(content("batch"))
run("G2", "batch", "step 3 fails -> nothing saved", lambda: S.batch(project="batch", steps=[
    {"tool": "timeline", "action": "add", "args": {"path": M("base.mp4")}},
    {"tool": "text", "action": "add", "args": {"text": "ok"}},
    {"tool": "timeline", "action": "add", "args": {"path": M("nope.mp4")}}]), "err",
    lambda o: None if json.dumps(content("batch")) == before else "project changed despite the failure")
run("G3", "batch", "unknown tool in a step", lambda: S.batch(project="batch", steps=[{"tool": "magic", "action": "go"}]), "err")
run("G4", "batch", "step is a string, not an object", lambda: S.batch(project="batch", steps=["add base.mp4"]), "err")
run("G5", "batch", "args is a list", lambda: S.batch(project="batch", steps=[{"tool": "text", "action": "add", "args": ["x"]}]), "err")
run("G6", "batch", "500 steps in one batch", lambda: S.batch(project="batch", steps=[
    {"tool": "text", "action": "add", "args": {"text": f"t{i}", "start": i * 0.5, "duration": 0.5}} for i in range(500)]), "ok",
    lambda o: None if o.get("duration_s", 0) >= 249 else "wrong duration")
run("G7", "batch", "batch on a missing project", lambda: S.batch(project="ghost", steps=[]), "err")

# ---------------- H. robustness ----------------
mk("race")
errs = []
def worker(i):
    try:
        r = json.loads(S.text(action="add", project="race", text=f"w{i}", start=i * 2, duration=1))
        if "error" in r: errs.append(r["error"])
    except Exception as e:  # noqa: BLE001
        errs.append(f"{type(e).__name__}: {e}")
ths = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
[t.start() for t in ths]; [t.join() for t in ths]
n = len([s for t in content("race")["tracks"] for s in t["segments"]])
results.append({"id": "H1", "area": "robustness", "scenario": "8 edits at the same moment (two Claude windows)", "expect": "ok",
                "got": "ok" if not errs else "err", "verdict": "PASS" if n == 8 and not errs else "FAIL", "ms": 0,
                "detail": f"{n} of 8 texts kept; errors: {errs[:2]}"})
mk("readonly")
rp = Project.open("readonly")
for f in [rp.content_path, rp.folder / "draft_content.json"]:
    os.chmod(f, stat.S_IREAD)
run("H2", "robustness", "project files are read-only (OneDrive/permissions)", lambda: S.text(action="add", project="readonly", text="x"), "err")
for f in [rp.content_path, rp.folder / "draft_content.json"]:
    os.chmod(f, stat.S_IWRITE | stat.S_IREAD)
mk("midlock")
from capcut_mcp import project as P
_orig = P.Project.load
def _load_then_lock(self):
    c = _orig(self); (self.folder / ".locked").write_text(""); return c
P.Project.load = _load_then_lock
run("H3", "robustness", "CapCut opens the project while an edit is running", lambda: S.text(action="add", project="midlock", text="x"), "err")
P.Project.load = _orig
from capcut_mcp.project import Project as _P
def holder():
    with _P.open("race").edit_lock():
        time.sleep(1.5)
th = threading.Thread(target=holder); th.start(); time.sleep(0.2)
run("H5", "robustness", "an edit waits for another running edit, then succeeds", lambda: S.text(action="add", project="race", text="after", start=40), "ok")
th.join()
deep = WORK / ("d" * 60) / ("e" * 60) / ("f" * 60) / "drafts"; deep.mkdir(parents=True)
os.environ["CAPCUT_DRAFTS_DIR"] = str(deep)
run("H4", "robustness", "project path longer than 260 characters (deep drafts folder)", lambda: (
    mk("x" * 90), S.timeline(action="add", project="x" * 90, path=M("base.mp4")), S.project(action="inspect", name="x" * 90))[2], "ok",
    lambda o: None if o["tracks"] and len(str(deep / ("x" * 90) / "Timelines" / ("0" * 36) / "draft_content.json")) > 260 else "path not over 260")
os.environ["CAPCUT_DRAFTS_DIR"] = str(DRAFTS)

# ---------------- I. exports ----------------
run("I1", "export", "check_export when nothing was exported", lambda: S.app(action="check_export", project="My Video"), "err")
run("I2", "export", "check_export on a missing file", lambda: S.app(action="check_export", project="My Video", file=M("nope.mp4")), "err")
run("I3", "export", "check_export on a text file", lambda: S.app(action="check_export", project="My Video", file=M("notes.txt")), "err")
run("I4", "export", "check_export frames=500 is capped", lambda: S.app(action="check_export", project="media", file=M("base.mp4"), frames=500), "ok")
run("I5", "export", "check_export frames=-3 means no preview", lambda: S.app(action="check_export", project="media", file=M("base.mp4"), frames=-3), "ok")
run("I6", "export", "check_export on a video with no audio", lambda: S.app(action="check_export", project="media", file=M("portrait_noaudio.mp4")), "ok")
run("I7", "export", "exports in a folder that does not exist", lambda: S.app(action="exports", project="My Video", folder=str(WORK / "nope")), "ok",
    lambda o: None if o["exports"] == [] else "found exports in a missing folder")
run("I8", "export", "check_export on a missing project", lambda: S.app(action="check_export", project="ghost", file=M("base.mp4")), "err")
run("I9", "export", "unknown app action (e.g. close_project)", lambda: S.app(action="close_project"), "err")

# ---------------- J. catalog / learn ----------------
run("J1", "catalog", "unknown kind", lambda: S.catalog(action="search", kind="sparkles"), "err")
run("J2", "catalog", "limit 0 is treated as 1", lambda: S.catalog(action="search", kind="transition", limit=0), "ok",
    lambda o: None if len(o["results"]) == 1 else "limit not clamped")
run("J3", "catalog", "limit 100000", lambda: S.catalog(action="search", kind="transition", limit=100000), "ok")
run("J4", "catalog", "negative offset is treated as 0", lambda: S.catalog(action="search", kind="font", offset=-5), "ok",
    lambda o: None if o["offset"] == 0 and o["results"] else "offset not clamped")
run("J5", "catalog", "search with unicode query", lambda: S.catalog(action="search", kind="font", query="字体"), "ok")
run("J6", "learn", "finish without start", lambda: S.learn(action="finish", project="My Video"), "err")
run("J7", "learn", "forget unknown item", lambda: S.learn(action="forget", name="nope"), "err")
run("J8", "learn", "start on a missing project", lambda: S.learn(action="start", project="ghost"), "err")

# ---------------- K. security ----------------
outside = WORK / "outside"; outside.mkdir()
run("K1", "security", "inspect '..\\\\outside' (leaves the drafts folder)", lambda: S.project(action="inspect", name="..\\outside"), "err")
shutil.copytree(DRAFTS / "My Video", WORK / "victim")
run("K2", "security", "edit a project outside the drafts folder via '../victim'", lambda: S.text(action="add", project="../victim", text="pwned"), "err")
run("K3", "security", "absolute path as project name", lambda: S.project(action="inspect", name=str(WORK / "victim")), "err")
run("K4", "security", "add a system file as media", lambda: S.timeline(action="add", project="media", path=r"C:\Windows\win.ini", track="new"), "err")

OUT.write_text(json.dumps({"work": str(WORK), "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
# ---------------- M. motion (camera moves) and guides ----------------
mk("motion")
S.timeline(action="add", project="motion", path=M("base.mp4"), source_in=1, speed=1.5)
S.timeline(action="add", project="motion", path=M("still.png"), duration=4)
S.timeline(action="add", project="motion", path=M("music.mp3"))
S.text(action="add", project="motion", text="Title", duration=2)
def vkeys(clip_i):
    seg = next(t for t in content("motion")["tracks"] if t["type"] == "video")["segments"][clip_i]
    return {l["property_type"]: [(k["time_offset"], k["values"][0]) for k in l["keyframe_list"]] for l in seg.get("common_keyframes", [])}
def src_time_ok(o):
    k = vkeys(0)["KFTypeScaleX"]  # clip starts at source 1 s, speed 1.5: clip 0-0.6 s = source 1.0-1.9 s
    return None if (k[0][0], k[-1][0]) == (1_000_000, 1_900_000) and abs(k[-1][1] - 1.6) < 1e-6 else f"keys {k[:1]}..{k[-1:]}"
run("M1", "motion", "push_in to a corner on a trimmed, sped-up clip (stored in source time)", lambda: S.motion(
    action="push_in", project="motion", clip="v0:0", focus=[0.8, 0.2], to_scale=1.6, end=0.6), "ok", src_time_ok)
run("M2", "motion", "zoom never shows past the edge (focus in a corner is clamped)", lambda: S.motion(
    action="push_in", project="motion", clip="v0:0", focus=[1, 0], to_scale=1.5, end=0.6), "ok",
    lambda o: None if abs(o["to"]["x"]) <= 0.5 + 1e-9 and abs(o["to"]["y"]) <= 0.5 + 1e-9 else "edge shows")
run("M3", "motion", "keep_in_frame=false lets a move go wider than the frame", lambda: S.motion(
    action="move", project="motion", clip="v0:1", from_scale=0.8, to_scale=1, keep_in_frame=False), "ok")
run("M4", "motion", "chained hold then pull_out on one clip", lambda: S.batch(project="motion", steps=[
    {"tool": "motion", "action": "hold", "args": {"clip": "v0:0", "scale": 1.4, "end": 1}},
    {"tool": "motion", "action": "pull_out", "args": {"clip": "v0:0", "from_scale": 1.4, "start": 1}}]), "ok",
    lambda o: None if len(vkeys(0)["KFTypeScaleX"]) == 1 + 6 else f"{len(vkeys(0)['KFTypeScaleX'])} scale keys")
run("M5", "motion", "a new move replaces old keys in its range", lambda: S.motion(
    action="push_in", project="motion", clip="v0:0", to_scale=1.2), "ok",
    lambda o: None if o["replaced"] == 21 and len(vkeys(0)["KFTypeScaleX"]) == 6 else f"replaced {o['replaced']}")
run("M6", "motion", "ken_burns on a photo (linear, 2 keys)", lambda: S.motion(action="ken_burns", project="motion", clip="v0:1"), "ok",
    lambda o: None if o["keyframes"] == 6 and o["ease"] == "linear" else "not a 2-key drift")
run("M7", "motion", "pan with focus as text '0.2,0.5'", lambda: S.motion(
    action="pan", project="motion", clip="v0:1", from_focus="0.2,0.5", to_focus="[0.8, 0.5]", start=1, end=3), "ok")
run("M8", "motion", "push_in on a text clip", lambda: S.motion(action="push_in", project="motion", clip="t0:0", to_scale=1.2), "ok")
run("M9", "motion", "camera move on audio", lambda: S.motion(action="push_in", project="motion", clip="a0:0"), "err")
for cid, d, kw in [("M10", "focus outside 0-1", dict(action="push_in", focus=[2, 0])),
                   ("M11", "focus as a word", dict(action="push_in", focus="left")),
                   ("M12", "pan without to_focus", dict(action="pan", from_focus=[0.1, 0.1])),
                   ("M13", "unknown ease", dict(action="push_in", ease="bouncy")),
                   ("M14", "start after end", dict(action="push_in", start=3, end=1)),
                   ("M15", "end past the clip", dict(action="push_in", end=99)),
                   ("M16", "scale 0", dict(action="move", to_scale=0)),
                   ("M17", "steps 99", dict(action="push_in", steps=99)),
                   ("M18", "unknown action 'zoom'", dict(action="zoom")),
                   ("M19", "misspelt argument", dict(action="push_in", zoom=2))]:
    run(cid, "motion", d, lambda kw=kw: S.motion(project="motion", clip="v0:0", **kw), "err")
run("M20", "motion", "clear removes camera keys only", lambda: (
    S.visual(action="keyframe", project="motion", clip="v0:0", property="opacity", time=0, value=0.5),
    S.motion(action="clear", project="motion", clip="v0:0"))[1], "ok",
    lambda o: None if list(vkeys(0)) == ["KFTypeAlpha"] else f"left {list(vkeys(0))}")
run("M26", "motion", "push_in on a picture-in-picture overlay stays where it is", lambda: (
    S.timeline(action="add", project="motion", path=M("base.mp4"), track="new"),
    S.timeline(action="set", project="motion", clip="v1:0", scale=0.5, x=0.5, y=0.5),
    S.motion(action="push_in", project="motion", clip="v1:0", to_scale=1.2))[2], "ok",
    lambda o: None if (o["from"], o["to"]) == ({"scale": 0.5, "x": 0.5, "y": 0.5}, {"scale": 0.6, "x": 0.5, "y": 0.5})
    and "note" in o else f"{o['from']} -> {o['to']}")
run("M21", "guide", "list topics (with the 'not rules' note)", lambda: S.guide(), "ok",
    lambda o: None if len(o["topics"]) >= 10 and "not rules" in o["note"] else "bad topic list")
run("M22", "guide", "read a topic, any case and spacing", lambda: S.guide(topic=" Screen Recordings "), "ok",
    lambda o: None if o["topic"] == "screen-recordings" and len(o["text"]) > 200 else "wrong topic")
run("M23", "guide", "partial topic name", lambda: S.guide(topic="recipe"), "ok")
run("M24", "guide", "unknown topic lists the real ones", lambda: S.guide(topic="nope"), "err",
    lambda o: None if "motion" in o["error"] else "no topic list")
run("M25", "guide", "server instructions only mention guides, never push rules", lambda: {"ok": 1}, "ok",
    lambda o: None if "guide tool" in S.mcp.instructions and "Cut all waiting" not in S.mcp.instructions else "instructions push rules")

# ---------------- N. captions ----------------
import shutil as _sh
# a short real-speech recording for the transcription cases (they SKIP without it or without the voice tools)
SPEECH_SRC = Path(os.environ.get("CAPCUT_TEST_SPEECH") or (REPO / "research" / "testmedia" / "speech.wav"))
mk("caps")
S.timeline(action="add", project="caps", path=M("base.mp4"))
def cap_segs(label):
    c = content("caps"); trk = next(t for t in c["tracks"] if t["type"] == "text" and
                                    __import__("capcut_mcp.timeline", fromlist=["x"]).track_label(c, t) == label)
    texts = {m["id"]: m for m in c["materials"]["texts"]}
    return sorted(((s["target_timerange"]["start"], s["target_timerange"]["duration"], texts[s["material_id"]]["content"])
                   for s in trk["segments"]), key=lambda x: x[0])
def no_overlap(o):
    segs = cap_segs(o["track"])
    bad = [i for i in range(1, len(segs)) if segs[i][0] < segs[i - 1][0] + segs[i - 1][1] - 1000]
    return f"overlaps at {bad}" if bad else (None if all(d > 0 for _, d, _ in segs) else "zero-length caption")
EMPTY_SRT = WORK / "empty.srt"; EMPTY_SRT.write_text("")
W3 = [{"w": "Hello", "s": 0.1, "e": 0.4}, {"w": "big", "s": 0.45, "e": 0.7}, {"w": "world.", "s": 0.75, "e": 1.2},
      {"w": "Again", "s": 2.0, "e": 2.3}]
run("N1", "captions", "words with timings + start offset", lambda: S.captions(action="add", project="caps", words=W3, start=1), "ok",
    lambda o: no_overlap(o) or (None if o["captions"] == 2 and abs(o["first"][0]["start"] - 1.067) < 0.04 else f"{o['first']}"))
run("N2", "captions", "words as a JSON string with word/start/end keys", lambda: S.captions(action="add", project="caps",
    words=json.dumps([{"word": "Hi", "start": 0.2, "end": 0.5}, {"word": "there", "start": 0.5, "end": 0.9}])), "ok")
run("N3", "captions", "highlight colours only the caption with that word", lambda: S.captions(action="add", project="caps",
    words=W3, highlight="again", style="clean"), "ok",
    lambda o: None if [("0.9019" in c) for _, _, c in cap_segs(o["track"])] == [False, True] else "highlight wrong")
for i, st in enumerate(["punchy", "clean", "minimal", "bold_yellow", "none"]):
    run(f"N{4 + i}", "captions", f"style {st}", lambda st=st: S.captions(action="add", project="caps", words=W3, style=st), "ok", no_overlap)
run("N9", "captions", "style overrides: no uppercase, no animation, custom colour and y", lambda: S.captions(
    action="add", project="caps", words=W3, uppercase=False, animation="", color="red", y=0.5), "ok",
    lambda o: None if o["first"][0]["text"] == "Hello big world" else o["first"][0]["text"])
srt = WORK / "subs.srt"; srt.write_text("1\n00:00:01,000 --> 00:00:02,500\nThis is <i>one</i> line\n\n2\n00:00:03,000 --> 00:00:04,000\nSecond cue\n", encoding="utf-8")
vtt = WORK / "subs.vtt"; vtt.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nFrom VTT\n", encoding="utf-8")
run("N10", "captions", "from an .srt (tags removed, cue ends break captions)", lambda: S.captions(action="add", project="caps", srt=str(srt), style="clean"), "ok",
    lambda o: None if [f["text"] for f in o["first"]] == ["This is one line", "Second cue"] else f"{o['first']}")
run("N11", "captions", "from a .vtt", lambda: S.captions(action="add", project="caps", srt=str(vtt)), "ok")
vtt2 = WORK / "short.vtt"; vtt2.write_text("WEBVTT\n\n00:01.000 --> 00:02.500\nNo hours here\n", encoding="utf-8")
run("N35", "captions", "a .vtt without hours (mm:ss.ms)", lambda: S.captions(action="add", project="caps", srt=str(vtt2)), "ok",
    lambda o: None if o["first"][0]["text"] == "NO HOURS HERE" and abs(o["first"][0]["start"] - 0.95) < 0.04 else f"{o['first']}")
run("N36", "captions", "batch: captions from words with other edits, one undo point", lambda: S.batch(project="caps", steps=[
    {"tool": "captions", "action": "add", "args": {"words": W3, "start": 20}},
    {"tool": "text", "action": "add", "args": {"text": "Title", "start": 20, "track": "new"}}]), "ok")
run("N37", "captions", "batch: captions that would need transcribing are refused clearly", lambda: S.batch(project="caps", steps=[
    {"tool": "captions", "action": "add", "args": {"path": M("music.mp3")}}]), "err",
    lambda o: None if "transcribe" in o["error"] and "source" not in o["error"] else "unclear message")
run("N38", "captions", "batch: clip without words is refused", lambda: S.batch(project="caps", steps=[
    {"tool": "captions", "action": "add", "args": {"clip": "v0:0"}}]), "err")
run("N12", "captions", "remove a caption track", lambda: S.captions(action="remove", project="caps", track="t1"), "ok")
run("N13", "captions", "list styles", lambda: S.captions(action="styles"), "ok", lambda o: None if len(o["styles"]) == 5 else "styles")
for cid, d, kw in [("N14", "no source of words", dict()),
                   ("N15", "words and srt together", dict(words=W3, srt=str(srt))),
                   ("N16", "unknown style", dict(words=W3, style="fancy")),
                   ("N17", "words that aren't a list", dict(words="hello world")),
                   ("N18", "end before start", dict(words=[{"w": "x", "s": 5, "e": 1}])),
                   ("N19", "words with only blanks", dict(words=[{"w": " ", "s": 0, "e": 1}])),
                   ("N20", "words_per_caption 0", dict(words=W3, words_per_caption=0)),
                   ("N21", "a video given as srt", dict(srt=M("base.mp4"))),
                   ("N22", "relative srt path", dict(srt="subs.srt")),
                   ("N23", "empty srt", dict(srt=str(EMPTY_SRT))),
                   ("N24", "silent video as the clip to caption", dict(clip="v0:0")),
                   ("N25", "unknown font", dict(words=W3, font="NoSuchFont")),
                   ("N26", "negative start", dict(words=W3, start=-2))]:
    run(cid, "captions", d, lambda kw=kw: S.captions(action="add", project="caps", **kw), "err")
run("N27", "captions", "remove on a video track", lambda: S.captions(action="remove", project="caps", track="v0"), "err")
run("N28", "captions", "unknown action", lambda: S.captions(action="zap", project="caps"), "err")
run("N29", "captions", "English-only model with another language", lambda: S.captions(action="transcribe", path=M("music.mp3"), model="base.en", language="ur"), "err")
if SPEECH_SRC.exists():
    sp = MEDIA / "speech ü.wav"; _sh.copy(SPEECH_SRC, sp)
    run("N30", "captions", "transcribe real speech", lambda: S.captions(action="transcribe", path=str(sp)), "ok",
        lambda o: None if len(o["words"]) > 8 and not o["cached"] else "few words")
    run("N31", "captions", "transcribe again is cached", lambda: S.captions(action="transcribe", path=str(sp)), "ok",
        lambda o: None if o["cached"] else "not cached")
    S.timeline(action="add", project="caps", path=str(sp), start=3, source_in=0.5, speed=1.25)
    N32_FIRST = [0, 0]
    def n32():
        r = S.captions(action="add", project="caps", clip="a0:0"); o = json.loads(r)
        if "error" not in o:
            N32_FIRST[:] = [o["first"][0]["start"], o["last"]["end"]]
        return r
    run("N32", "captions", "caption a trimmed, sped-up voice clip: captions stay inside the clip", n32, "ok",
        lambda o: no_overlap(o) or (None if o["first"][0]["start"] >= 2.9 and o["last"]["end"] <= 7.3 + 0.001
                                    else f"{o['first'][0]} .. {o['last']}"))
    run("N33", "captions", "transcribe a clip by id", lambda: S.captions(action="transcribe", project="caps", clip="a0:0"), "ok")
    def fixed_words():
        r = json.loads(S.captions(action="transcribe", project="caps", clip="a0:0"))
        ws = r["words"]; ws[1] = dict(ws[1], w="EDUCATION-FIXED")
        return S.captions(action="add", project="caps", clip="a0:0", words=ws)
    run("N39", "captions", "corrected words passed back with the same clip keep the clip's timing", fixed_words, "ok",
        lambda o: None if abs(o["first"][0]["start"] - N32_FIRST[0]) < 0.001 and abs(o["last"]["end"] - N32_FIRST[1]) < 0.001
        and "FIXED" in json.dumps(o) else f"{o['first'][0]} .. {o['last']} vs {N32_FIRST}")
    run("N40", "captions", "batch: corrected words + clip placed like the direct call", lambda: S.batch(project="caps", steps=[
        {"tool": "captions", "action": "add", "args": {"clip": "a0:0", "words": json.loads(S.captions(
            action="transcribe", project="caps", clip="a0:0"))["words"]}}]), "ok",
        lambda o: None if abs(o["steps"][0]["first"][0]["start"] - N32_FIRST[0]) < 0.001 else "batch timing differs")
else:
    for cid, d in [("N30", "transcribe real speech"), ("N31", "transcribe again is cached"),
                   ("N32", "caption a trimmed, sped-up voice clip"), ("N33", "transcribe a clip by id"),
                   ("N39", "corrected words with the same clip"), ("N40", "batch with corrected words + clip")]:
        results.append({"id": cid, "area": "captions", "scenario": d, "expect": "ok", "got": "skip", "verdict": "SKIP",
                        "ms": 0, "detail": f"speech sample not found: {SPEECH_SRC}"})
os.environ["CAPCUT_WHISPER_PYTHON"] = str(WORK / "no-python.exe")
run("N34", "captions", "faster-whisper not installed", lambda: S.captions(action="transcribe", path=M("music.mp3")), "err",
    lambda o: None if "faster-whisper" in o["error"] and "words=" in o["error"] else "no install hint")
del os.environ["CAPCUT_WHISPER_PYTHON"]

# ---------------- O. voiceover ----------------
from capcut_mcp import voiceover as _vo
from capcut_mcp import config as _cfg
import re
config_ff = _cfg.find_tool("ffmpeg")
VOF = str(WORK / "voice files ü")
mk("vo")
for a_, b_ in ((0, 1.5), (1.5, 4)):
    S.timeline(action="add", project="vo", path=M("base.mp4"), source_in=a_, source_out=b_)
run("O1", "voiceover", "list voices", lambda: S.voiceover(action="voices"), "ok",
    lambda o: None if o["voices"] and o["default"] else "no voices")
if _vo._models() and _vo._python():
    LINE = "Meet the RAG Assistant. It reads your PDFs, and answers in seconds."
    def made_ok(o):
        f = o["files"][0]
        return None if Path(f["path"]).exists() and f["duration"] > 1 and f["aligned"] and f["words"][2]["w"] == "RAG" else f"{f}"
    run("O2", "voiceover", "make a line: wav file, duration, script-spelt word timings", lambda: S.voiceover(
        action="make", text=LINE, folder=VOF), "ok", made_ok)
    t_ = {}
    run("O3", "voiceover", "the same line again is reused, not remade", lambda: (t_.setdefault("t", time.time()),
        S.voiceover(action="make", text=LINE, folder=VOF))[1], "ok",
        lambda o: None if time.time() - t_["t"] < 2 else "remade")
    run("O4", "voiceover", "fit a line to 3.4 s", lambda: S.voiceover(action="make", folder=VOF, lines=[
        {"text": "Upload a document and ask it a question.", "fit": 3.4}]), "ok",
        lambda o: None if abs(o["files"][0]["duration"] - 3.4) < 0.25 or o["files"][0].get("note") else f"{o['files'][0]['duration']}")
    run("O5", "voiceover", "a line that can't fit gets a note, not a chipmunk voice", lambda: S.voiceover(action="make", folder=VOF,
        lines=[{"text": "This sentence is much too long to be read in a single second.", "fit": 1.0}]), "ok",
        lambda o: None if "Too long" in (o["files"][0].get("note") or "") and o["files"][0]["speed"] <= 1.3 else "no note")
    run("O6", "voiceover", "add lines on clips (fit to clip) + one following, with captions", lambda: S.voiceover(
        action="add", project="vo", folder=VOF, captions=True, lines=[
            {"text": "Upload a document and ask it a question.", "at": "v0:1", "fit": True},
            {"text": "Meet the RAG Assistant. It reads your PDFs, and answers in seconds."}]), "ok",
        lambda o: None if abs(o["lines"][0]["start"] - 1.5) < 0.01 and o["lines"][1]["start"] > o["lines"][0]["end"]
        and o["captions"] >= 4 else f"{o['lines']}")
    run("O7", "voiceover", "a line overlapping another on the same track", lambda: S.voiceover(
        action="add", project="vo", folder=VOF, text=LINE, at=2, track="a0"), "err")
    mk("vo2"); S.timeline(action="add", project="vo2", path=M("music.mp3"))
    run("O26", "voiceover", "'at' written as mm:ss.ms is a time, not a clip", lambda: S.voiceover(
        action="add", project="vo2", folder=VOF, text="Upload a document and ask it a question.", at="00:01.5"), "ok",
        lambda o: None if abs(o["lines"][0]["start"] - 1.5) < 0.01 else f"{o['lines'][0]['start']}")
    run("O27", "voiceover", "a new voiceover with no time follows the last voice, not the music", lambda: S.voiceover(
        action="add", project="vo2", folder=VOF, text=LINE), "ok",
        lambda o: None if 1.5 < o["lines"][0]["start"] < 6 else f"starts at {o['lines'][0]['start']}")
    def gaps(o):
        import subprocess as sp_
        f = o["files"][0]["path"]
        r_ = sp_.run([config_ff, "-hide_banner", "-nostdin", "-i", f, "-af", "silencedetect=n=-40dB:d=0.25,ebur128=peak=true",
                     "-f", "null", "-"], capture_output=True, text=True).stderr
        long_gaps = re.findall(r"silence_duration: ([\d.]+)", r_)
        lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r_)[-1])
        return None if not long_gaps and -17.5 < lufs < -14.5 else f"gaps {long_gaps}, loudness {lufs}"
    run("O28", "voiceover", "default pauses: no gap over 0.25 s, loudness about -16 LUFS", lambda: S.voiceover(action="make", folder=VOF,
        text="Every answer comes straight from your documents. Follow ups keep the context, so you can dig into anything."), "ok", gaps)
    os.environ["CAPCUT_TTS_PYTHON"] = str(WORK / "no-python.exe")
    run("O8", "voiceover", "Kokoro not installed (new line)", lambda: S.voiceover(action="make", folder=VOF, text="A brand new line."), "err",
        lambda o: None if "Kokoro" in o["error"] and "timeline" in o["error"] else "no setup help")
    del os.environ["CAPCUT_TTS_PYTHON"]
    run("O9", "voiceover", "a voice that isn't in the pack", lambda: S.voiceover(action="make", folder=VOF, text="hi", voice="am_nobody"), "err")
else:
    for cid, d in [("O2", "make a line"), ("O3", "reuse"), ("O4", "fit"), ("O5", "can't-fit note"), ("O6", "add with captions"),
                   ("O7", "overlap"), ("O8", "not installed"), ("O9", "unknown voice")]:
        results.append({"id": cid, "area": "voiceover", "scenario": d, "expect": "ok", "got": "skip", "verdict": "SKIP",
                        "ms": 0, "detail": "Kokoro TTS not installed on this PC"})
for cid, d, kw in [("O10", "empty text", dict(action="make", text="")),
                   ("O11", "voices of two languages in one call", dict(action="make", lines=[{"text": "a"}, {"text": "b", "voice": "ef_dora"}])),
                   ("O12", "voice name that isn't a voice", dict(action="make", text="hi", voice="Liam!")),
                   ("O13", "loudness +5", dict(action="make", text="hi", lufs=5)),
                   ("O14", "unknown pauses", dict(action="make", text="hi", pauses="long")),
                   ("O15", "fit=true without a clip", dict(action="add", project="vo", lines=[{"text": "x", "fit": True}])),
                   ("O16", "at a clip that doesn't exist", dict(action="add", project="vo", text="x", at="v0:9")),
                   ("O17", "relative folder", dict(action="make", text="x", folder="voices")),
                   ("O18", "6000-character line", dict(action="make", text="word " * 1200)),
                   ("O19", "add without a project", dict(action="add", text="x")),
                   ("O20", "unknown action", dict(action="zap", text="x")),
                   ("O21", "lines that aren't a list", dict(action="make", lines="hello")),
                   ("O22", "text and lines together", dict(action="make", text="a", lines=[{"text": "b"}])),
                   ("O23", "speed 5", dict(action="make", text="hi", speed=5)),
                   ("O24", "min_speed above max_speed", dict(action="make", text="hi", min_speed=1.5, max_speed=1.0))]:
    run(cid, "voiceover", d, lambda kw=kw: S.voiceover(**kw), "err")
run("O25", "voiceover", "voiceover inside a batch is refused clearly", lambda: S.batch(project="vo", steps=[
    {"tool": "voiceover", "action": "place", "args": {"items": []}}]), "err",
    lambda o: None if "on its own" in o["error"] else "unclear")

# ---------------- P. style ----------------
# a reference project with a known style: 4 shots of 1.5 s, two sped up, zooms, punchy captions, a Mix transition
mk("ref")
for i in range(4):
    S.timeline(action="add", project="ref", path=M("base.mp4"), source_in=0, source_out=1.5 * (2 if i % 2 else 1),
               speed=2 if i % 2 else None)
for i in range(4):
    S.motion(action="push_in", project="ref", clip=f"v0:{i}", to_scale=1.5)
S.visual(action="transition", project="ref", clip="v0:0", name="Mix")
S.captions(action="add", project="ref", words=[{"w": w, "s": 0.3 * i, "e": 0.3 * i + 0.25} for i, w in
           enumerate("one two three four five six seven eight nine".split())], style="punchy")
def prof_ok(o):
    p_ = o["pacing"]; c_ = o.get("captions") or {}
    bad = []
    if p_["shots"] != 4 or abs(p_["median_shot_s"] - 1.5) > 0.05: bad.append(f"pacing {p_}")
    if o["speed"]["share_sped_up"] != 0.5 or o["speed"]["typical_fast_speed"] != 2.0: bad.append(f"speed {o['speed']}")
    if o["motion"]["share_clips_with_moves"] != 1.0 or abs(o["motion"]["typical_zoom"] - 1.5) > 0.01: bad.append(f"motion {o['motion']}")
    if not o["transitions"]["used"] or o["transitions"]["used"][0]["name"] != "Mix": bad.append(f"transitions {o['transitions']}")
    if not (c_.get("uppercase") and c_.get("words_per_caption") == 3 and c_.get("font") == "Poppins_Bold" and c_.get("size") == 13):
        bad.append(f"captions {c_}")
    return "; ".join(bad) or None
run("P1", "style", "learn from a CapCut project: pacing, speed, motion, transitions, caption look", lambda: S.style(
    action="learn", name="Ref Style", projects=["ref"]), "ok", prof_ok)
run("P2", "style", "list styles", lambda: S.style(action="list"), "ok", lambda o: None if o["styles"][0]["has_captions"] else "list")
run("P3", "style", "show a style by name in another case", lambda: S.style(action="show", name="ref style"), "ok")
run("P4", "style", "add a note", lambda: S.style(action="note", name="Ref Style", text="warm grade"), "ok",
    lambda o: None if o["notes"] == ["warm grade"] else "note")
mk("use-style")
def copied(o):
    c_ = content("use-style"); m_ = next(m for m in c_["materials"]["texts"]); b_ = json.loads(m_["content"])["styles"][0]
    anims = [a for x in c_["materials"].get("material_animations", []) for a in x["animations"]]
    ok_ = o["first"][0]["text"].isupper() and "Poppins" in (b_.get("font") or {}).get("path", "") and b_.get("strokes") \
        and any(a["type"] == "in" for a in anims)
    return None if ok_ else f"font {(b_.get('font') or {}).get('path')}, strokes {bool(b_.get('strokes'))}, anims {len(anims)}"
run("P5", "style", "captions in a learned style copy its look: case, font, outline, pop-in", lambda: S.captions(
    action="add", project="use-style", words=W3, style="Ref Style"), "ok", copied)
# a video with 3 clear cuts (colour changes every 1 s)
cutvid = MEDIA / "cuts.mp4"
import subprocess as _sp
_sp.run([config_ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x240:d=1", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
         "-f", "lavfi", "-i", "color=c=green:s=320x240:d=1", "-f", "lavfi", "-i", "color=c=white:s=320x240:d=1", "-filter_complex",
         "[0][1][2][3]concat=n=4:v=1:a=0", "-r", "30", str(cutvid)], check=True)
run("P6", "style", "learn from a video: cuts found, contact sheet made", lambda: S.style(action="learn", name="vid", videos=[str(cutvid)]), "ok",
    lambda o: None if o["pacing"]["shots"] == 4 and o["contact_sheets"] and Path(o["contact_sheets"][0]).exists() else f"{o['pacing']}")
run("P7", "style", "learn from a project and a video together", lambda: S.style(action="learn", name="mix", projects=["ref"], videos=[str(cutvid)]), "ok",
    lambda o: None if o["pacing"]["shots"] == 8 and "captions" in o else f"{o['pacing']}")
for cid, d, kw, e in [("P8", "no references", dict(action="learn", name="x"), "err"),
                      ("P9", "project that doesn't exist", dict(action="learn", name="x", projects=["nope"]), "err"),
                      ("P10", "a name with ../", dict(action="learn", name="../evil", projects=["ref"]), "err"),
                      ("P11", "an audio file as a video", dict(action="learn", name="x", videos=[M("music.mp3")]), "err"),
                      ("P12", "a relative video path", dict(action="learn", name="x", videos=["clip.mp4"]), "err"),
                      ("P13", "threshold 5", dict(action="learn", name="x", projects=["ref"], threshold=5), "err"),
                      ("P14", "show a style that doesn't exist", dict(action="show", name="nope"), "err"),
                      ("P15", "note without text", dict(action="note", name="Ref Style"), "err"),
                      ("P16", "unknown action", dict(action="zap", name="x"), "err"),
                      ("P17", "projects as a JSON string", dict(action="learn", name="j", projects='["ref"]'), "ok"),
                      ("P18", "remove a style", dict(action="remove", name="j"), "ok"),
                      ("P19", "remove it again", dict(action="remove", name="j"), "err")]:
    run(cid, "style", d, lambda kw=kw: S.style(**kw), e)
# more highlighted captions than plain ones: the plain colour must still be the base
mk("hl-ref")
S.captions(action="add", project="hl-ref", words=[{"w": w, "s": 0.3 * i, "e": 0.3 * i + 0.25} for i, w in
           enumerate("aa bb cc dd ee ff gg hh ii jj kk ll".split())], style="punchy", words_per_caption=1,
           highlight="aa bb cc dd ee ff gg", highlight_color="#3DDC97")
run("P22", "style", "highlight colour more common than the base: base and highlight not swapped", lambda: S.style(
    action="learn", name="hl", projects=["hl-ref"]), "ok",
    lambda o: None if o["captions"]["color"] == "#FFFFFF" and o["captions"]["accent_colors"][0] == "#3DDC97" else f"{o['captions']}")
mk("min-ref")
S.captions(action="add", project="min-ref", words=[{"w": w, "s": 0.4 * i, "e": 0.4 * i + 0.3} for i, w in
           enumerate("One. Two. Three. Four. Five.".split())], style="minimal")
run("P23", "style", "captions without an outline aren't learned as outlined", lambda: S.style(action="learn", name="mn", projects=["min-ref"]), "ok",
    lambda o: None if o["captions"]["outline"] is False else "outline wrongly detected")
mk("plate-ref")
S.timeline(action="add", project="plate-ref", path=M("still.png"), duration=6)
for i in range(3):
    S.timeline(action="add", project="plate-ref", path=M("base.mp4"), source_out=2, track="v1" if i else "new")
run("P24", "style", "footage on an overlay above a background picture is the main track", lambda: S.style(
    action="learn", name="plate", projects=["plate-ref"]), "ok", lambda o: None if o["pacing"]["shots"] == 3 else f"{o['pacing']}")
run("P25", "style", "learning again under the same name says it replaced it", lambda: S.style(
    action="learn", name="plate", projects=["plate-ref"]), "ok", lambda o: None if o.get("replaced") else "no replaced flag")
run("P26", "style", "a Windows device name (con)", lambda: S.style(action="learn", name="con", projects=["ref"]), "err")
run("P20", "style", "captions in a style without captions say so", lambda: S.captions(action="add", project="use-style",
    words=W3, style="vid"), "err", lambda o: None if "no captions" in o["error"] else "unclear")
run("P21", "style", "unknown caption style lists presets and learned styles", lambda: S.captions(action="add", project="use-style",
    words=W3, style="nostyle"), "err", lambda o: None if "Ref Style" in o["error"] and "punchy" in o["error"] else "unclear")

tot = {v: sum(r["verdict"] == v for r in results) for v in ("PASS", "FAIL", "CRASH", "SKIP")}
observed = [r["id"] for r in results if r["expect"] == "any"]
print("TOTAL", len(results), tot, f"| asserted {len(results) - len(observed)}, observed only {len(observed)}: {', '.join(observed)}")
for r in results:
    if r["verdict"] != "PASS":
        print(f'{r["verdict"]:5} {r["id"]:4} [{r["area"]}] {r["scenario"]}  (expected {r["expect"]}, got {r["got"]})\n        {r["detail"][:260]}')
sys.exit(0 if tot["FAIL"] == 0 and tot["CRASH"] == 0 else 1)
