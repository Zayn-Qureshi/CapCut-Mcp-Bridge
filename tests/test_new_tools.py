"""media frames, see-through overlays, and sound effects through earshot (a stand-in earshot is used, so this runs
without it installed). Runs on a temp drafts folder.
Run: .venv/Scripts/python -I tests/test_new_tools.py   (needs ffmpeg and tests/make_media.py's media)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
M = ROOT / "research" / "testmedia"
TMP = Path(tempfile.mkdtemp(prefix="capcut_new_"))
os.environ["CAPCUT_DRAFTS_DIR"] = str(TMP / "drafts")
os.environ["CAPCUT_MCP_HOME"] = str(TMP / "home")
(TMP / "drafts").mkdir()

from capcut_mcp import server as S, config, doctor  # noqa: E402
from capcut_mcp.project import Project  # noqa: E402

PASS = FAIL = 0
FF = config.find_tool("ffmpeg")


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL {name} {detail}")


def call(tool, **kw):
    return json.loads(getattr(S, tool)(**kw))


def ff(*args):
    subprocess.run([FF, "-v", "error", "-y", *args], check=True)


A = str(M / "clipA.mp4")

# ---------------- media frames ----------------
three = TMP / "three_shots.mp4"  # three visibly different 2 s shots
ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=2", "-f", "lavfi", "-i", "smptebars=s=640x360:r=30:d=2",
   "-f", "lavfi", "-i", "color=c=0x2050C0:s=640x360:r=30:d=2", "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0",
   "-c:v", "libx264", "-pix_fmt", "yuv420p", str(three))
r = call("media", action="frames", path=str(three))
check("N1 frames returns a sheet", "sheet" in r and Path(r.get("sheet", "")).exists(), r)
check("N2 finds the two cuts", [round(c) for c in r.get("cuts", [])] == [2, 4], r.get("cuts"))
check("N3 one frame per shot at least", sum(1 for f in r.get("frames", []) if f["why"] == "shot") == 3, r.get("frames"))
check("N4 near-duplicates dropped", len(r.get("frames", [])) < 12 and r.get("near_duplicates_dropped", 0) > 0, r)
r = call("media", action="frames", path=str(three), at=[1.0, "0:05.5"], count=4)
ts = [f["t"] for f in r.get("frames", []) if f["why"] == "asked"]
check("N5 pinned moments come first", ts == [1.0, 5.5], r.get("frames"))
r = call("media", action="frames", path=str(three), start=2.2, end=3.8, count=3)
check("N6 a part of the video", all(2.2 <= f["t"] <= 3.8 for f in r.get("frames", [])) and r.get("part") == [2.2, 3.8], r)
check("N7 bad count refused", "error" in call("media", action="frames", path=str(three), count=99))
check("N8 audio refused", "error" in call("media", action="frames", path=str(M / "voiceover.wav")))
from PIL import Image  # noqa: E402
with Image.open(r["sheet"]) as im:
    check("N9 the sheet is a real picture", im.size[0] >= 480 and im.size[1] >= 200, im.size)

# ---------------- see-through overlays ----------------
mov = TMP / "lower3.mov"
ff("-f", "lavfi", "-i", "color=c=black@0.0:s=1920x1080:d=2,format=rgba,drawbox=x=80:y=820:w=700:h=120:color=white@1:t=fill",
   "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", str(mov))
check("N10 probe sees transparency", call("media", action="probe", path=str(mov)).get("has_alpha") is True)
check("N11 plain video has none", "has_alpha" not in call("media", action="probe", path=A))
png = TMP / "logo.png"
Image.new("RGBA", (200, 100), (255, 0, 0, 0)).save(png)
check("N12 PNG with alpha seen", call("media", action="probe", path=str(png)).get("has_alpha") is True)

call("project", action="create", name="ov", ratio="16:9")
call("timeline", action="add", project="ov", path=A)
r = call("timeline", action="add", project="ov", path=str(mov), start=1)
check("N13 overlay goes on its own track", r.get("track") == "v1" and r.get("has_alpha") and "note" in r, r)
r = call("timeline", action="add", project="ov", path=str(png), start=3.5, duration=2)
check("N14 a see-through PNG reuses the free overlay track", r.get("track") == "v1", r)
r = call("timeline", action="add", project="ov", path=str(png), start=4, duration=1)
check("N14b overlapping overlays get another track", r.get("track") == "v2", r)
opaque = TMP / "screenshot.png"
Image.new("RGBA", (320, 180), (30, 60, 90, 255)).save(opaque)
check("N14c an opaque RGBA screenshot has no alpha", "has_alpha" not in call("media", action="probe", path=str(opaque)))
r = call("timeline", action="add", project="ov", path=str(opaque), duration=2)
check("N14d ...and is appended on the main track", r.get("track") == "v0", r)
r = call("timeline", action="add", project="ov", path=str(mov), start=9, track="v1")
check("N15 track= still wins", r.get("track") == "v1", r)
call("project", action="create", name="ov2", ratio="16:9")
r = call("timeline", action="add", project="ov2", path=str(mov))
check("N16 first clip of a project stays on the main track", r.get("track") == "v0", r)

# ---------------- sound effects (stand-in earshot) ----------------
fake_dir = TMP / "fake-earshot"
fake_dir.mkdir()
(fake_dir / "fake_earshot.py").write_text(r'''
import json, sys, wave, struct, math
a = sys.argv[1:]
assert a[0] == "make", a
out = a[a.index("-o") + 1]
dur = float(a[a.index("--dur") + 1]) if "--dur" in a else 0.6
sr = 48000
with wave.open(out, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 20))) for i in range(int(sr * dur))))
sound = a[a.index("--sound") + 1] if "--sound" in a else "whoosh/sweep"
print(json.dumps({"summary": "made", "sound": sound, "files": [out], "also": ["whoosh/air", "riser/tension"],
                  "not_in_sound": [], "takes": [{"peak_s": 0.3, "onset_s": 0.02, "file": out}]}))
''')
cmd = fake_dir / "earshot.cmd"
cmd.write_text(f'@"{sys.executable}" "{fake_dir / "fake_earshot.py"}" %*\n')
os.environ["CAPCUT_EARSHOT"] = str(cmd)
sfx_dir = TMP / "sfx"

call("project", action="create", name="fx", ratio="16:9")
call("timeline", action="add", project="fx", path=A)
call("timeline", action="add", project="fx", path=str(M / "voiceover.wav"))      # a0: voice/music
r = call("audio", action="sfx", project="fx", text="a fast whoosh", at=2.0, folder=str(sfx_dir))
check("N17 sfx placed", "added" in r and r.get("sound") == "whoosh/sweep", r)
check("N18 its peak lands on 'at'", abs(float(r.get("start", 0)) - 1.7) < 0.04 and r.get("hit_at") == 2.0, r)
check("N19 effects get their own track", r.get("track") == "a1", r)
check("N20 alternatives returned", r.get("also") == ["whoosh/air", "riser/tension"], r)
r2 = call("audio", action="sfx", project="fx", text="a fast whoosh", at=4.0, folder=str(sfx_dir))
check("N21 the same request reuses its file", r2.get("file") == r.get("file"), (r, r2))
check("N22 the next effect joins the effects track", r2.get("track") == "a1", r2)
r3 = call("audio", action="sfx", project="fx", text="a soft click", at=0.1, align="peak", folder=str(sfx_dir))
check("N23 a hit too early is trimmed, still on time", float(r3.get("start", 9)) == 0 and "note" in r3, r3)
r4 = call("audio", action="sfx", project="fx", text="a riser", at=5.0, align="start", duration=1.2,
          sound="riser/tension", folder=str(sfx_dir))
check("N24 align=start and a design id", abs(float(r4.get("start", 0)) - 5.0) < 0.04 and r4.get("sound") == "riser/tension", r4)
check("N25 no text refused", "error" in call("audio", action="sfx", project="fx", at=1))
check("N26 bad design id refused", "error" in call("audio", action="sfx", project="fx", text="x", sound="../bad"))
c = Project.open("fx").load()
fx_track = [t for t in c["tracks"] if t["type"] == "audio"][1]
check("N27 four effects on the effects track", len(fx_track["segments"]) == 4, len(fx_track["segments"]))
os.environ["CAPCUT_EARSHOT"] = str(TMP / "missing.exe")
e = call("audio", action="sfx", project="fx", text="a whoosh", at=1)
check("N28 without earshot: says how to install", "error" in e and "pip install" in e["error"], e)
chk = [c for c in doctor.run(quick=True)["checks"] if c["check"].startswith("Sound effects")]
check("N29 setup check lists it", chk and chk[0]["group"] == "Add-ons (optional)", chk)

# ---------------- the guide ----------------
g = call("guide", topic="graphics")
check("N30 graphics guide", "HyperFrames" in g.get("text", "") and "has_alpha" in g.get("text", ""), g.get("topic"))

print(f"TOTAL {PASS + FAIL}: {PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
