"""Fixes from the PowerBI-Bridge demo edit: clean-up after deletes, names kept in one caption, voiceover options,
voiceover track choice, and zooms near the picture's edge. Runs on a temp drafts folder.
Run: .venv/Scripts/python -I tests/test_fixes.py   (needs tests/make_media.py's media)"""
import json, os, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
M = ROOT / "research" / "testmedia"
os.environ["CAPCUT_DRAFTS_DIR"] = tempfile.mkdtemp(prefix="capcut_fixes_")

from capcut_mcp import server as S, captions as cap, motion as mo  # noqa: E402
from capcut_mcp.project import Project  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL {name} {detail}")


def call(tool, **kw):
    out = json.loads(getattr(S, tool)(**kw))
    if "error" in out:
        raise AssertionError(f"{tool} {kw.get('action')}: {out['error']}")
    return out


def content(name):
    return Project.open(name).load()


def ids_in(c, kind):
    return {m["id"] for m in c["materials"].get(kind, [])}


def W(text, t0=0.0):
    out, t = [], t0
    for w in text.split():
        out.append({"w": w, "s": round(t, 3), "e": round(t + 0.3, 3)})
        t += 0.35
    return out


def groups(text, wpc, keep=None, max_chars=18):
    ws = W(text)
    return [" ".join(w["w"] for w in c) for c in cap.chunk(ws, wpc, max_chars, keep=cap.keep_pairs(ws, keep))]


A, B = str(M / "clipA.mp4"), str(M / "clipB.mp4")

# ---------------- 9. deleting clips leaves no unused entries ----------------
call("project", action="create", name="tidy", ratio="16:9")
call("timeline", action="add", project="tidy", path=A)
r = call("captions", action="add", project="tidy", words=W("one two three four five six seven eight nine ten"),
         style="punchy")
trk = r["track"]
c = content("tidy")
texts_before = len(c["materials"]["texts"])
anims_before = len(c["materials"].get("material_animations", []))
check("F1 captions made", r["captions"] >= 3 and texts_before >= r["captions"], r)
rm = call("captions", action="remove", project="tidy", track=trk)
c = content("tidy")
check("F2 remove cleans its texts", len(c["materials"]["texts"]) == texts_before - rm["removed"],
      (texts_before, len(c["materials"]["texts"]), rm))
check("F3 remove reports clean-up", rm.get("cleaned_up", 0) >= rm["removed"], rm)
check("F4 remove cleans its animations", len(c["materials"].get("material_animations", [])) <= anims_before - rm["removed"]
      or anims_before == 0, (anims_before, len(c["materials"].get("material_animations", []))))

# a split clip shares its video: deleting one half must keep the video
call("timeline", action="split", project="tidy", clip="v0:0", at=2)
vid_ids = ids_in(content("tidy"), "videos")
d = call("timeline", action="delete", project="tidy", clip="v0:0")
check("F5 split halves keep the shared video", ids_in(content("tidy"), "videos") == vid_ids, d)
d = call("timeline", action="delete", project="tidy", clip="v0:0")
check("F6 last use of a video removes it", not ids_in(content("tidy"), "videos") and d.get("cleaned_up", 0) >= 1, d)

# a text clip deleted on its own takes its text entry with it
t = call("text", action="add", project="tidy", text="Hello", start=0, duration=2)["added"]
n = len(content("tidy")["materials"]["texts"])
call("timeline", action="delete", project="tidy", clip=t)
check("F7 delete removes its text entry", len(content("tidy")["materials"]["texts"]) == n - 1)

# tidy sweeps entries left by older versions, and nothing that is still used
call("text", action="add", project="tidy", text="Keep me", start=0, duration=2)
proj = Project.open("tidy")
c = proj.load()
c["materials"]["texts"].append({**c["materials"]["texts"][0], "id": "orphan0000000000000000000000000001"})
proj.save(c, reason="test orphan")
r = call("project", action="tidy", name="tidy")
c = content("tidy")
check("F8 tidy removes the orphan", "orphan0000000000000000000000000001" not in ids_in(c, "texts") and r["cleaned_up"] == 1, r)
check("F9 tidy keeps used texts", len(c["materials"]["texts"]) == 1)
check("F10 tidy on a clean project", call("project", action="tidy", name="tidy")["cleaned_up"] == 0)

# ---------------- 10. names stay in one caption ----------------
g = groups("Then we open Power BI and connect it to VS Code for editing.", 2)
check("F11 Power BI kept", "Power BI" in g, g)
check("F12 VS Code kept", "VS Code" in g, g)
g = groups("We like the New York Times a lot today.", 2)
check("F13 three-word name kept", "New York Times" in g, g)
g = groups("now using power bi with the copilot.", 2, keep="power bi")
check("F14 keep_together phrase (lower case)", "power bi" in g, g)
g = groups("Open Power BI.", 2, keep=False)
check("F15 keep_together=false turns it off", "Power BI." not in g and len(g) == 2, g)
g = groups("THIS IS ALL CAPS TEXT WITH MANY WORDS HERE.", 2)
check("F16 text in capitals isn't glued together", all(len(x.split()) <= 2 for x in g), g)
g = groups("Power BI is great. Open Power BI now.", 2)
check("F17a name at a sentence start kept, its verb not glued", g[0] == "Power BI" and "Power BI" in g[2:] and
      "Open" in g[1:3], g)
g = groups("…using Power BI.", 2)
check("F17 lonely-word fix doesn't split a name", any("Power BI" in x for x in g), g)
g = groups("we connect to Power BI Desktop Service Gateway today", 2)
check("F18 long capital runs still break", max(len(x.split()) for x in g) <= 3, g)
r = call("captions", action="add", project="tidy", words=W("Open Power BI now and VS Code later please"),
         words_per_caption=2, start=0)
texts = [x["text"] for x in r["first"]] + [r["last"]["text"]]
check("F19 captions add keeps names", "Power BI" in " | ".join(texts) or "POWER BI" in " | ".join(texts), texts)

# ---------------- 10/11. voiceover options and track choice ----------------
call("project", action="create", name="vo", ratio="16:9")
call("timeline", action="add", project="vo", path=A)                    # 0-6 s on v0
work = Path(tempfile.mkdtemp(prefix="capcut_vo_"))
line = work / "line1.wav"
shutil.copy(M / "voiceover.wav", line)
line.with_suffix(".wav.json").write_text("{}")                          # marks it as a voiceover file
music = work / "music.wav"
shutil.copy(M / "voiceover.wav", music)                                 # no sidecar: other audio (music)
call("timeline", action="add", project="vo", path=str(music), start=40)  # a0: music at 40-46 s, room before it


def item(at, dur=6.1, text="Open Power BI now"):  # dur = the file's real length, as make reports it
    return {"path": str(line), "at": at, "duration": dur, "speed": 1.0, "text": text,
            "words": W(text, 0.05)}


r = json.loads(S._run("vo", "voiceover", "place", {"items": [item(0.0)]}))
check("F20 voice never goes on the music track", r.get("track") == "a1", r)
r = json.loads(S._run("vo", "voiceover", "place", {"items": [item(7.0)]}))
check("F21 the next line joins the voiceover track", r.get("track") == "a1", r)
r = json.loads(S._run("vo", "voiceover", "place", {"items": [item(14.0), item(21.0)]}))
check("F22 lines stay on one voiceover track", r.get("track") == "a1", r)
r = json.loads(S._run("vo", "voiceover", "place", {"items": [item(3.0)]}))
check("F22b overlapping a line -> a new track", r.get("track") == "a2", r)
r = json.loads(S._run("vo", "voiceover", "place", {"items": [item(24.0)], "track": "new"}))
check("F23 track='new' still makes a new track", r.get("track") == "a3", r)

r = json.loads(S._run("vo", "voiceover", "place", {
    "items": [item(31.0, text="Open Power BI and VS Code")], "captions": True, "caption_highlight": ["Power"],
    "caption_highlight_color": "#FF3366", "caption_options": {"words_per_caption": 2, "color": "#EEEEEE"}}))
check("F24 voiceover captions placed", r.get("captions", 0) >= 2, r)
c = content("vo")
ctrack = next(t for t in c["tracks"] if t["type"] == "text")
mats = {m["id"]: m for m in c["materials"]["texts"]}
caps = [json.loads(mats[s["material_id"]]["content"]) for s in ctrack["segments"]]
plain = [x["text"].lower() for x in caps]
check("F25 names kept in voiceover captions", any(x.endswith("power bi") for x in plain) and "vs code" in plain and "open" not in plain[0].split()[1:],
      plain)
hot = [x for x in caps if "power" in x["text"].lower()]
cold = [x for x in caps if "power" not in x["text"].lower()]
col = lambda x: x["styles"][0]["fill"]["content"]["solid"]["color"]
check("F26 caption_highlight_color on highlighted captions", hot and all(abs(col(x)[0] - 1.0) < 0.01 and
      abs(col(x)[1] - 0.2) < 0.01 for x in hot), [col(x) for x in caps])
check("F26b caption_options colour on the others", cold and all(abs(col(x)[0] - 0xEE / 255) < 0.01 for x in cold),
      [col(x) for x in cold])
try:
    S._run("vo", "voiceover", "place", {"items": [item(40.0)], "caption_options": {"track": "t9"}})
    bad = None
except Exception as e:  # noqa: BLE001
    bad = str(e)
check("F27 caption_options refuses fixed settings", bad and "can't set track" in bad, bad)
check("F28 voiceover tool takes the new options", all(k in S.voiceover.__doc__ for k in
                                                       ("caption_highlight_color", "caption_options", "keep_together")))

# ---------------- 12. zooms near the edge ----------------
for s_, f_ in [(1.4, (0.1, 0.5)), (1.6, (0.95, 0.05)), (1.3, (0.85, 0.3)), (2.0, (0.7, 0.6)), (1.05, (1, 1))]:
    sc, x, y = mo.framing(s_, f_)
    check(f"F29 inside the picture at {s_},{f_}", abs(x) <= sc - 1 + 1e-9 and abs(y) <= sc - 1 + 1e-9, (x, y))
sc, x, y = mo.framing(1.3, (0.85, 0.3))
check("F30 off-centre subject: as close to the middle as the edge allows", abs(x + 0.3) < 1e-9 and abs(y + 0.3) < 1e-9, (x, y))
rep = mo.framing_report(1.3, (0.85, 0.3), (sc, x, y))
check("F30b report: where it lands and the zoom that centres it", rep and rep["x"]["centre_at_scale"] == 3.33
      and rep["y"]["centre_at_scale"] == 1.67 and abs(rep["x"]["subject_on_screen"] - 0.805) < 0.01, rep)
sc, x, y = mo.framing(2.0, (0.7, 0.6))
check("F31 a subject that fits is centred exactly", abs(x + 0.8) < 1e-9 and abs(y - 0.4) < 1e-9, (x, y))
check("F32 centred subject: no report", mo.framing_report(1.25, (0.5, 0.5), mo.framing(1.25, (0.5, 0.5))) is None)

call("project", action="create", name="zoom", ratio="16:9")
call("timeline", action="add", project="zoom", path=A)
r = call("motion", action="push_in", project="zoom", clip="v0:0", focus=[0.9, 0.5], from_scale=1.4, to_scale=1.6)
check("F33 push_in reports off_centre", "off_centre" in r and "x" in r["off_centre"]["to"], r)
seg = content("zoom")["tracks"][0]["segments"][0]
keys = {l["property_type"]: [k["values"][0] for k in l["keyframe_list"]] for l in seg["common_keyframes"]}
ok = all(abs(px) <= s_ - 1 + 1e-6 and abs(py) <= s_ - 1 + 1e-6
         for s_, px, py in zip(keys["KFTypeScaleX"], keys["KFTypePositionX"], keys["KFTypePositionY"]))
check("F34 every keyframe stays inside the picture", ok, keys)
check("F35 report gives the zoom that centres it", r["off_centre"]["to"]["x"]["centre_at_scale"] == 5.0, r["off_centre"])
r = call("motion", action="push_in", project="zoom", clip="v0:0", focus=[0.5, 0.5], to_scale=1.3)
check("F36 centred move has no report", "off_centre" not in r, r)
r = call("motion", action="push_in", project="zoom", clip="v0:0", focus=[0.9, 0.5], to_scale=1.3, keep_in_frame=False)
check("F37 keep_in_frame=false centres exactly", "off_centre" not in r and abs(r["to"]["x"] + 1.04) < 1e-3, r)

print(f"TOTAL {PASS + FAIL}: {PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
