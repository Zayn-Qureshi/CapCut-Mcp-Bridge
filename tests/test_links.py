"""Clips from a video link: media link_info, link_transcript and link_clip, with a stand-in yt-dlp (so this never
touches a website). Runs on a temp drafts folder.
Run: .venv/Scripts/python -I tests/test_links.py   (needs ffmpeg and tests/make_media.py's media)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
M = ROOT / "research" / "testmedia"
TMP = Path(tempfile.mkdtemp(prefix="capcut_links_"))
os.environ["CAPCUT_DRAFTS_DIR"] = str(TMP / "drafts")
os.environ["CAPCUT_MCP_HOME"] = str(TMP / "home")
os.environ["CAPCUT_YTDLP"] = str(TMP / "none" / "yt-dlp.exe")
(TMP / "drafts").mkdir()

from capcut_mcp import server as S, config, doctor, links  # noqa: E402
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


URL = "https://www.youtube.com/watch?v=FAKE0000001"
LIVE = "https://www.youtube.com/watch?v=LIVE0000001"
NOCAP = "https://www.youtube.com/watch?v=NOCAP000001"

# ---------------- no yt-dlp ----------------
r = call("media", action="link_info", url=URL)
check("L1 without yt-dlp: says how to get it", "yt-dlp" in r.get("error", "") and "tools" in r["error"], r)
row = next((c for c in doctor.run(quick=True)["checks"] if c["check"].startswith("Clips from links")), {})
check("L2 setup check lists yt-dlp as optional", row.get("group") == "Add-ons (optional)" and row.get("status") != "ok", row)

# ---------------- a stand-in yt-dlp ----------------
# A 2-hour video: chapters, most-replayed, automatic captions as json3. Downloads give a 20 s part of
# clipA/clipB in MPEG-4 Part 2 (not H.264) so the conversion runs; the H.264 request fails like YouTube's 403.
fake = TMP / "fake"
fake.mkdir()
src = M / "clipA.mp4"
(fake / "fake_ytdlp.py").write_text(r'''
import json, shutil, subprocess, sys
a = sys.argv[1:]
url = a[-1]
vid = url.split("v=")[-1]
log = open(sys.argv[0] + ".log", "a"); log.write(" ".join(a) + "\n"); log.close()
if "-J" in a:
    info = {"id": vid, "title": "My Long Stream: part 1!", "channel": "Me", "duration": 7200, "width": 1920,
            "height": 1080, "live_status": "is_live" if vid.startswith("LIVE") else "was_live",
            "chapters": [{"start_time": 0, "title": "Intro"}, {"start_time": 600, "title": "The big reveal"}],
            "heatmap": [{"start_time": i * 72, "end_time": (i + 1) * 72,
                         "value": 1.0 if i == 0 else 0.9 if i == 9 else 0.1} for i in range(100)],
            "automatic_captions": {} if vid.startswith("NOCAP") else {"en-orig": [{}], "en": [{}], "fr": [{}]},
            "subtitles": {"live_chat": [{}], "es": [{}], **({"en": [{}]} if vid.startswith("OWNCAP") else {})},
            "language": "en"}
    print(json.dumps(info)); sys.exit(0)
out = a[a.index("-o") + 1]
if "--skip-download" in a:
    if vid.startswith("BADCAP"):
        print("ERROR: Unable to download video subtitles: HTTP Error 429", file=sys.stderr); sys.exit(1)
    lang = a[a.index("--sub-langs") + 1]
    if lang == "live_chat" or ("--write-subs" in a and not vid.startswith("OWNCAP")):
        sys.exit(0)  # nothing usable written
    if "--write-subs" in a:  # uploader captions: a whole line in one seg, no word offsets
        ev = [{"tStartMs": i * 1000, "dDurationMs": 3000, "segs": [{"utf8": "this is the uploader line %d" % i}]}
              for i in range(0, 7200, 4)]
        open(out.replace("%(ext)s", lang + ".json3"), "w").write(json.dumps({"events": ev}))
        sys.exit(0)
    ev = [{"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": "\n"}]}]
    t = 0
    for i in range(0, 7200, 4):  # a phrase every 4 s, words 400 ms apart
        ev.append({"tStartMs": i * 1000, "dDurationMs": 3000, "wWinId": 1,
                   "segs": [{"utf8": "word%d" % i}, {"utf8": " Power", "tOffsetMs": 400}, {"utf8": " BI", "tOffsetMs": 800}]})
    open(out.replace("%(ext)s", "en-orig.json3"), "w").write(json.dumps({"events": ev}))
    sys.exit(0)
fmt = a[a.index("-f") + 1]
if "avc1" in fmt:
    print("ERROR: unable to download video data: HTTP Error 403: Forbidden", file=sys.stderr); sys.exit(1)
sec = a[a.index("--download-sections") + 1].lstrip("*").split("-")
dur = float(sec[1]) - float(sec[0])
if vid.startswith("SHORT"):
    dur = 3.0
ff = a[a.index("--ffmpeg-location") + 1]
subprocess.run([ff + "/ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", sys.argv[0].replace("fake_ytdlp.py", "src.mp4"), "-t", str(dur),
                "-c:v", "mpeg4", "-c:a", "aac", out], check=True)
''')
import shutil  # noqa: E402
shutil.copy(src, fake / "src.mp4")
cmd = fake / "yt-dlp.cmd"
cmd.write_text(f'@"{sys.executable}" "{fake / "fake_ytdlp.py"}" %*\n')
os.environ["CAPCUT_YTDLP"] = str(cmd)
OUT = str(TMP / "clips")  # never the real Videos folder
check("L3 found at CAPCUT_YTDLP", links.find_ytdlp() == str(cmd))

r = call("media", action="link_info", url=URL)
check("L4 info: title, length, chapters", r.get("title") == "My Long Stream: part 1!" and r.get("length") == "2:00:00"
      and r.get("chapters") == ["0:00 Intro", "10:00 The big reveal"], r)
mr = r.get("most_replayed") or []
check("L5 most replayed: peaks only, best first, with chapter", [p["from"] for p in mr] == ["0:00", "10:48"]
      and mr[1]["chapter"] == "The big reveal", mr)
check("L6 the first bucket is marked as maybe start-skipping", "maybe" in mr[0] and "maybe" not in mr[1], mr)
check("L7 info is small (cheap first step)", len(json.dumps(r)) < 2500, len(json.dumps(r)))
log = (fake / "fake_ytdlp.py.log")
n_before = log.read_text().count("-J")
call("media", action="link_info", url=URL)
check("L8 info is cached", log.read_text().count("-J") == n_before)

r = call("media", action="link_transcript", url=URL, start="10:00", end="10:20")
check("L9 transcript: timed lines in the part", r.get("lines", [""])[0].startswith("10:00 word600 Power BI")
      and len(r["lines"]) == 5 and r["source"].startswith("automatic captions (en-orig)"), r)
check("L10 transcript: next_start to continue", r.get("next_start") == "10:20", r)
r = call("media", action="link_transcript", url=URL)
check("L11 transcript: at most 30 minutes a call", r["part"] == ["0:00", "30:00"] and r["next_start"] == "30:00", r["part"])
check("L12 captions fetched once", log.read_text().count("--skip-download") == 1)
r = call("media", action="link_transcript", url=URL, start="1:00:10", end=3600)
check("L13 end before start is refused", "after start" in r.get("error", ""), r)

r = call("media", action="link_info", url=LIVE)
check("L14 a live stream is refused", "still live" in r.get("error", ""), r)
check("L15 not a link", "full http" in call("media", action="link_info", url="youtube FAKE").get("error", ""))

# ---------------- clips ----------------
r = call("media", action="link_clip", url=URL, start="10:00", end="10:05", project="clip one", folder=OUT)
check("L16 clip made", r.get("project") == "clip one" and r.get("size") == "1080x1920" and r.get("length_s") == 5.0, r)
f = Path(r.get("file", ""))
check("L17 only the part was downloaded, with padding", f.name == "598-607.mp4" and "My Long Stream part 1 FAKE" in str(f.parent), f)
codec = subprocess.run([config.find_tool("ffprobe"), "-v", "error", "-select_streams", "v", "-show_entries",
                        "stream=codec_name", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip()
check("L18 converted to H.264 after the H.264 stream was refused", codec == "h264", codec)
check("L19 no temp files left", sorted(p.name for p in f.parent.iterdir()) == ["598-607.mp4"], list(f.parent.iterdir()))
c = Project.open("clip one").load()
seg = c["tracks"][0]["segments"][0]
check("L20 cut exactly: 2 s into the file, 5 s long", seg["source_timerange"]["start"] == 2_000_000
      and seg["target_timerange"]["duration"] == 5_000_000, seg["source_timerange"])
check("L21 fit_blur: blurred fill behind", any(m.get("type") == "canvas_blur" for m in c["materials"]["canvases"]), c["materials"]["canvases"])
caps = r.get("captions") or {}
check("L22 captions from the video's own caption times", caps.get("captions", 0) >= 1 and "automatic" in caps.get("from", ""), caps)
texts = [t for t in c["tracks"] if t["type"] == "text"][0]["segments"]
end = max(s["target_timerange"]["start"] + s["target_timerange"]["duration"] for s in texts)
check("L23 captions stop at the clip's end", end <= 5_000_000, end)
first = min(texts, key=lambda s: s["target_timerange"]["start"])
check("L24 first caption at its word's time", first["target_timerange"]["start"] <= 100_000, first["target_timerange"])
check("L25b a note says the H.264 stream was refused and converted", any("refused its H.264" in n and "converted" in n
      for n in r["notes"]), r["notes"])
check("L25 a note says the captions are automatic", any("automatic captions" in n for n in r["notes"]), r["notes"])
n_dl = log.read_text().count("--download-sections")
r2 = call("media", action="link_clip", url=URL, start="10:00", end="10:05", project="clip one b", frame="fill",
          captions=False, ratio="1:1", folder=OUT)
check("L26 same part again: file reused", log.read_text().count("--download-sections") == n_dl and r2.get("file") == str(f), r2)
c2 = Project.open("clip one b").load()
seg2 = c2["tracks"][0]["segments"][0]
check("L27 fill: scaled to cover a square", abs(seg2["clip"]["scale"]["x"] - 1.778) < 0.01, seg2["clip"]["scale"])
check("L28 captions=False: none", not [t for t in c2["tracks"] if t["type"] == "text" and t["segments"]])
r = call("media", action="link_clip", url=URL, start="10:00", end="10:05", project="clip one", folder=OUT)
check("L29 a retry of the same clip returns the made project", r.get("already_made") is True
      and r.get("project") == "clip one", r)
r = call("media", action="link_clip", url=URL, start="10:30", end="10:35", project="clip one", folder=OUT)
check("L29b another part under a taken name is refused", "already exists" in r.get("error", ""), r)
r = call("media", action="link_clip", url=URL, start=100, end=900, folder=OUT)
check("L30 a part longer than 10 minutes is refused", "at most 10" in r.get("error", ""), r)
r = call("media", action="link_clip", url=NOCAP, start=5, end=9, project="no caps", folder=OUT)
check("L31 no captions: clip made, note says how to add them", r.get("project") == "no caps" and "captions" not in r
      and "transcribes" in r["notes"][0], r)
r = call("media", action="link_clip", url=URL, start=20, end=24, folder=OUT)
check("L32 default name from title and time", r.get("project") == "My Long Stream part 1 0-20", r)

r = call("media", action="link_clip", url="https://www.youtube.com/watch?v=SHORT000001", start=60, end=70,
         project="short", folder=OUT)
check("L33 a shorter part than asked is reported", any("shorter part" in n for n in r.get("notes", [])), r)

inf = call("media", action="link_info", url=URL)
check("L34 chat replay isn't counted as captions; auto captions used", inf["captions"] == "yes"
      and "live_chat" not in log.read_text(), log.read_text()[-300:])
r = call("media", action="link_transcript", url="https://www.youtube.com/watch?v=OWNCAP00001", start=40, end=48)
check("L35 uploader captions (English) preferred over automatic ones", r.get("source", "").startswith("the uploader")
      and "(en)" in r["source"], r)
w = [x for x in links._words("https://www.youtube.com/watch?v=OWNCAP00001")[0] if 40 <= x["s"] < 43]
check("L36 a whole-line seg is spread over its time", len(w) == 6 and all(b["s"] > a["s"] for a, b in zip(w, w[1:]))
      and w[-1]["s"] > 41.5 and w[0]["s"] == 40.0, [(x["w"], x["s"]) for x in w])
check("L37 ...and words last, not flash", all(x["e"] - x["s"] >= 0.2 for x in w[:-1]), [(x["s"], x["e"]) for x in w])
r = call("media", action="link_clip", url="https://www.youtube.com/watch?v=BADCAP00001", start=60, end=64,
         project="bad caps", folder=OUT)
check("L38 captions failing doesn't stop the clip", r.get("project") == "bad caps"
      and any("could not be read" in n for n in r["notes"]), r)
row = next((c for c in doctor.run(quick=True)["checks"] if "deno" in c["check"]), {})
check("L39 setup check lists deno once yt-dlp is there", row.get("group") == "Add-ons (optional)", row)

print(f"TOTAL {PASS + FAIL}: {PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
