"""Vertical slice: create -> add video/image/audio/text -> save -> reload -> summary (temp drafts dir)."""
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MEDIA = ROOT / "research" / "testmedia"

def run(drafts: Path):
    os.environ["CAPCUT_DRAFTS_DIR"] = str(drafts)
    from capcut_mcp import project as P, timeline as T
    proj = P.create_project("slice_test", 1920, 1080, 30)
    c = proj.load()
    r1 = T.add_media(c, str(MEDIA / "clipA.mp4"))
    r2 = T.add_media(c, str(MEDIA / "clipB.mp4"), source_in=1, source_out=4, speed=1.5)
    r3 = T.add_media(c, str(MEDIA / "voiceover.wav"), start=0.5, volume=0.8)
    r4 = T.add_text(c, "Hello CapCut", start=0, duration=3, size=12, color="#FFD400", outline_color="#000000", y=-0.7)
    proj.save(c, "slice")
    s = T.summary(Project := P.Project(proj.folder)).__class__ if False else T.summary(P.Project(proj.folder).load())
    return [r1, r2, r3, r4], s

if __name__ == "__main__":
    d = Path(tempfile.mkdtemp(prefix="capcut_drafts_"))
    adds, s = run(d)
    for a in adds: print(a)
    print(json.dumps(s, indent=1))
    v = s["tracks"]
    assert [t["type"] for t in v].count("video") == 1, "exactly one video track"
    assert v[0]["clips"][1]["start"] == 6.0 and v[0]["clips"][1]["end"] == 8.0, "speed 1.5 on 3s -> 2s"
    print("SLICE OK", d)
