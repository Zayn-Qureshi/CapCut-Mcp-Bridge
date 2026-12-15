"""Phase 2: transitions, animations, effects, filters, masks, background, keyframes, voice; on a temp drafts folder.
Run: .venv/Scripts/python -I tests/test_phase2.py [--real NAME]"""
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
M = ROOT / "research" / "testmedia"
real = "--real" in sys.argv
NAME = sys.argv[sys.argv.index("--real") + 1] if real else "phase2_test"
if not real:
    os.environ["CAPCUT_DRAFTS_DIR"] = tempfile.mkdtemp(prefix="capcut_drafts_")

from capcut_mcp import server as S  # noqa: E402
from capcut_mcp.project import Project  # noqa: E402


def call(tool, **kw):
    out = json.loads(getattr(S, tool)(**kw))
    if "error" in out:
        raise AssertionError(f"{tool} {kw.get('action')}: {out['error']}")
    return out


def expect_error(tool, **kw):
    out = json.loads(getattr(S, tool)(**kw))
    assert "error" in out, f"expected an error from {tool} {kw}"
    return out["error"]


def content():
    return Project.open(NAME).load()


def seg(cid):
    c = content()
    return c, next(s for t in c["tracks"] for s in t["segments"] if s["id"].startswith(cid))


def kinds_of(cid):
    c, s = seg(cid)
    idx = {m["id"]: k for k, l in c["materials"].items() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
    return sorted(idx[r] for r in s["extra_material_refs"] if r in idx)


call("project", action="create", name=NAME, ratio="16:9")
A, B, V = str(M / "clipA.mp4"), str(M / "clipB.mp4"), str(M / "voiceover.wav")
a = call("timeline", action="add", project=NAME, path=A)["added"]          # 0-6
b = call("timeline", action="add", project=NAME, path=B)["added"]          # 6-11
c = call("timeline", action="add", project=NAME, path=A, source_in=0, source_out=4)["added"]  # 11-15
ov = call("timeline", action="add", project=NAME, path=B, start=1, duration=4, track="new")["added"]
vo = call("timeline", action="add", project=NAME, path=V, start=0)["added"]
t1 = call("text", action="add", project=NAME, text="Animated title", start=0, duration=4, size=12, y=0.5)["added"]

# transitions (replace, not stack) + last clip has nothing after it
call("visual", action="transition", project=NAME, clip=a, name="Black_Fade", duration=0.8)
call("visual", action="transition", project=NAME, clip=a, name="Axis_Rotation")
assert kinds_of(a).count("transitions") == 1
call("visual", action="transition", project=NAME, clip=b, name="Black_Fade", duration=0.5)
expect_error("visual", action="transition", project=NAME, clip=c, name="Black_Fade")
expect_error("visual", action="transition", project=NAME, clip=a, name="No_Such_Transition")

# video animations: in + out share one material; combo replaces both
call("visual", action="animate", project=NAME, clip=c, name="Fade_In", type="in", duration=1)
r = call("visual", action="animate", project=NAME, clip=c, name="Blurred_Fadein", type="out", duration=1)
assert sorted(x.split(":")[0] for x in r["animations"]) == ["in", "out"], r
assert kinds_of(c).count("material_animations") == 1
r = call("visual", action="animate", project=NAME, clip=ov, name="Angle_1", type="combo")
assert [x.split(":")[0] for x in r["animations"]] == ["group"]
# text animations incl. loop filling the middle
call("text", action="animate", project=NAME, clip=t1, name="Blow_In", type="in", duration=0.8)
call("text", action="animate", project=NAME, clip=t1, name="Blow_Away", type="out", duration=0.8)
r = call("text", action="animate", project=NAME, clip=t1, name="Converge", type="loop")
_, ts = seg(t1)
cc = content()
anim = next(m for m in cc["materials"]["material_animations"] if m["id"] in ts["extra_material_refs"])
loop = next(x for x in anim["animations"] if x["type"] == "loop")
assert loop["start"] == 800000 and loop["duration"] == 4000000 - 1600000, loop

# effects stack on a clip; whole-frame effect + filter on own tracks
call("visual", action="effect", project=NAME, clip=b, name="Angel")
call("visual", action="effect", project=NAME, clip=b, name="Alt_BW")
assert kinds_of(b).count("video_effects") == 2
fx = call("visual", action="effect", project=NAME, name="Astral", start=2, duration=3)
assert fx["track"] == "e0"
call("visual", action="filter", project=NAME, clip=a, name="ABG", intensity=70)
call("visual", action="filter", project=NAME, clip=a, name="Ditto")
assert kinds_of(a).count("effects") == 1
fl = call("visual", action="filter", project=NAME, name="KE1", start=6, duration=5)
assert fl["track"] == "f0"

# mask, background, keyframes
call("visual", action="mask", project=NAME, clip=ov, name="Circle", size=0.6, feather=20)
call("visual", action="mask", project=NAME, clip=ov, name="Rectangle", size=0.5, width=0.7, round_corner=30)
assert kinds_of(ov).count("common_mask") == 1
expect_error("visual", action="mask", project=NAME, clip=ov, name="Heart", width=0.5)
call("visual", action="background", project=NAME, clip=c, mode="blur", blur=0.375)
assert kinds_of(c).count("canvases") == 1
call("timeline", action="set", project=NAME, clip=c, scale=0.7)
for t, v in [(0, 1.0), (2, 1.4), (4, 1.0)]:
    call("visual", action="keyframe", project=NAME, clip=c, property="scale", time=t, value=v)
k = call("visual", action="keyframe", project=NAME, clip=ov, property="opacity", time=0, value=0.0)
k = call("visual", action="keyframe", project=NAME, clip=ov, property="opacity", time=1, value=1.0)
assert k["keyframes"] == [[0.0, 0.0], [1.0, 1.0]], k
expect_error("visual", action="keyframe", project=NAME, clip=ov, property="opacity", time=9, value=1)
# CapCut reads keyframe times in source time (source in-point + clip time x speed); clip-start times freeze
# the clip on its last key (checked in CapCut 2026-12-15 with kf-probe3/kf-probe4)
sp = call("timeline", action="add", project=NAME, path=A, source_in=2, source_out=5, speed=1.5, track="new")["added"]
call("visual", action="keyframe", project=NAME, clip=sp, property="scale", time=0, value=1.0)
k = call("visual", action="keyframe", project=NAME, clip=sp, property="scale", time=1.5, value=1.6)
assert k["keyframes"] == [[0.0, 1.0], [1.5, 1.6]], k
_, s = seg(sp)
stored = [x["time_offset"] for l in s["common_keyframes"] for x in l["keyframe_list"]]
assert stored == [s["source_timerange"]["start"], s["source_timerange"]["start"] + 2_250_000] == [2_000_000, 4_250_000], stored
call("timeline", action="delete", project=NAME, clip=sp)

# audio: voice effect (replace), volume keyframes (ducking)
call("audio", action="voice", project=NAME, clip=vo, name="Echo")
call("audio", action="voice", project=NAME, clip=vo, name="Chipmunk")
assert kinds_of(vo).count("audio_effects") == 1
call("audio", action="keyframe", project=NAME, clip=vo, time=0, value=1.0)
call("audio", action="keyframe", project=NAME, clip=vo, time=3, value=0.3)
expect_error("audio", action="voice", project=NAME, clip=a, name="Echo")

# remove
call("visual", action="remove", project=NAME, clip=b, what="effects")
assert kinds_of(b).count("video_effects") == 0
call("visual", action="remove", project=NAME, clip=t1, what="loop")

# batch with visual steps
call("batch", project=NAME, steps=[
    {"tool": "visual", "action": "effect", "args": {"clip": b, "name": "Angel"}},
    {"tool": "visual", "action": "animate", "args": {"clip": a, "name": "Fade_In", "type": "in"}}])

# references all resolve, nothing dangling
cc = content()
ids = {m["id"] for l in cc["materials"].values() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
for t in cc["tracks"]:
    for s in t["segments"]:
        missing = [r for r in s.get("extra_material_refs", []) if r not in ids]
        assert not missing, (s["id"][:8], missing)
print(json.dumps(call("project", action="inspect", name=NAME), indent=0)[:1200])
print("PHASE2 OK", os.environ.get("CAPCUT_DRAFTS_DIR", "(CapCut folder)"))

# ---------------- learn mode (CapCut's edit simulated by writing the JSON directly) ----------------
import capcut_mcp.config as cfg  # noqa: E402
from capcut_mcp import learn as L  # noqa: E402
from capcut_mcp.project import _write_json  # noqa: E402
if not real:
    cfg.DATA_DIR = Path(os.environ["CAPCUT_DRAFTS_DIR"]) / "_data"
    L.LEARNED, L.BASE_DIR = cfg.DATA_DIR / "learned.json", cfg.DATA_DIR / "learn"
    call("learn", action="start", project=NAME)
    proj = Project.open(NAME)
    cc = proj.load()
    target = next(s for s in cc["tracks"][0]["segments"] if s["id"].startswith(c))
    fake = {"id": "AAAA0000-1111-2222-3333-444455556666", "type": "filter", "name": "Test Look",
            "effect_id": "123", "resource_id": "123", "value": 1.0, "path": ""}
    cc["materials"]["effects"].append(fake)
    target["extra_material_refs"].append(fake["id"])
    cc["materials"].setdefault("sound_channel_mappings", []).append({"id": "S1", "type": "none"})
    target["extra_material_refs"].append("S1")  # housekeeping, must be ignored
    _write_json(proj.content_path, cc)
    r = call("learn", action="finish", project=NAME)
    assert [x["name"] for x in r["learned"]] == ["Test_Look"], r
    assert call("catalog", action="search", kind="filter")["results"][0]["source"] == "learned"
    call("visual", action="filter", project=NAME, clip=a, name="Test_Look", intensity=50)
    _, sa = seg(a)
    cc = content()
    fm = [m for m in cc["materials"]["effects"] if m["id"] in sa["extra_material_refs"]]
    assert len(fm) == 1 and fm[0]["name"] == "Test Look" and fm[0]["value"] == 0.5, fm
    rr = call("visual", action="filter", project=NAME, name="Test_Look", start=0, duration=2)
    _, ts = seg(rr["added"])
    cc = content()
    assert next(m for m in cc["materials"]["effects"] if m["id"] == ts["material_id"])["name"] == "Test Look"
    call("learn", action="forget", name="Test_Look")
    print("LEARN OK")
