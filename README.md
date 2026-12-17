# ClipBridge: an MCP for CapCut

ClipBridge is an MCP server that lets AI apps edit **CapCut desktop** projects on Windows: cuts, text and captions, transitions,
camera moves, effects, voiceovers, editing styles learned from your own edits, and checks of the exports you make.

It works with Claude (Desktop and Code), Codex, Antigravity, Cursor, VS Code, Windsurf, Gemini CLI and any other
app that runs local (stdio) MCP servers.

**It never clicks or types in CapCut.** It writes CapCut's project files while the project is closed. You open
the project in CapCut to look at it, and you press Export yourself. Every change makes an undo point first.

## Install

1. Download `ClipBridge-<version>-windows.zip` from [Releases](https://github.com/Zayn-Qureshi/ClipBridge-MCP/releases).
   `SHA256SUMS.txt` lists its hash; check it with `Get-FileHash <file>`.
2. Unzip it and double-click `ClipBridge.exe`, then click **Install**.
   - It installs for your Windows user, without admin rights, in `%LOCALAPPDATA%\ClipBridge\app`.
   - It adds Start menu and desktop shortcuts, and an entry in Settings > Apps with Uninstall.
   - It adds itself to every AI app it finds. Each app's settings file is backed up first.
3. Restart your AI apps. Claude Desktop must be fully quit from the tray icon, not only closed.

Windows SmartScreen may warn about the unsigned exe on first start; allow it once.

### Optional: voice tools

Captions from speech and voiceovers run free on your PC, with [Kokoro](https://github.com/thewh1teagle/kokoro-onnx)
and [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Everything else works without them. The
**Setup check** page in the app shows what's missing and how to add it:

```powershell
py -3.12 -m venv $HOME\.capcut-mcp\tools\tts-venv
& $HOME\.capcut-mcp\tools\tts-venv\Scripts\python.exe -m pip install kokoro-onnx soundfile faster-whisper
```

Put `kokoro-v1.0.onnx` and `voices-v1.0.bin` (from the kokoro-onnx releases) in `%USERPROFILE%\.capcut-mcp\tools\models`.

### Optional: clips from links

`media` link_info, link_transcript and link_clip turn a long video or finished livestream into short clip
projects without downloading the whole video: the AI reads the chapters, the most-replayed moments and the
captions (a few thousand tokens instead of the whole transcript), then only the chosen parts are downloaded.
It needs [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense): save `yt-dlp.exe` from its releases as
`%USERPROFILE%\.capcut-mcp\tools\yt-dlp.exe`. Only clip videos you own or have permission to use.

### Optional: sound effects

`audio sfx` makes sound effects from words ("a fast whoosh", "a soft UI click") with
[earshot](https://github.com/Leonxlnx/earshot) (MIT, CPU only) and lands each one's loudest moment on the frame you
name. What it makes is free to use.

```powershell
py -3.12 -m venv $HOME\.capcut-mcp\tools\sfx-venv
& $HOME\.capcut-mcp\tools\sfx-venv\Scripts\python.exe -m pip install "earshot @ git+https://github.com/Leonxlnx/earshot"
```

## The control panel

Double-click `ClipBridge.exe`, or use its Start menu entry. AI apps start the same exe and get the MCP server.

| Page | What it shows |
|---|---|
| Overview | CapCut running or not, the open project, connected AI apps, setup state |
| Projects | Every CapCut project, whether it's open in CapCut, its exports, and undo points with Restore |
| Styles | Editing styles learned from your earlier edits: pacing, camera moves, caption look |
| Tools | The tools AI apps get, read live from the server |
| Editing guides | Optional editing tips the AI can read when it wants to |
| AI apps | Add, update or remove the bridge in each AI app; copy the MCP JSON for any other app |
| Setup check | CapCut, the projects folder, ffmpeg, voice tools and models, each with a fix |

## Tools

| Tool | Actions |
|---|---|
| `project` | list, create, inspect, snapshots, undo, tidy |
| `timeline` | add, trim, extend, split, delete, move, duplicate, replace_media, set, fade, close_gaps, track |
| `text` | add, replace, set, animate |
| `visual` | transition, animate, effect, filter, mask, background, keyframe, remove |
| `audio` | voice, fade, keyframe, remove, sfx (sound effects from words, with the optional earshot add-on) |
| `motion` | push_in, pull_out, pan, ken_burns, hold, move, clear |
| `captions` | add (from speech, your timings or .srt/.vtt), transcribe, styles, remove |
| `voiceover` | voices, make, add (narration fitted to shots, levelled, with captions that keep names like "Power BI" together) |
| `style` | learn (from CapCut projects or finished videos), list, show, note, remove |
| `learn` | reuse something you made in CapCut: start, finish, list, forget |
| `media` | probe (incl. transparency), frames (a picture of each shot with its time, to see footage before editing); clips from a link: link_info (chapters, most-replayed), link_transcript, link_clip (downloads only the part, builds a ready project), with the optional yt-dlp |
| `guide`, `catalog`, `batch`, `app` | editing tips; effect names; many edits in one step; CapCut status and export checks |

[docs/USAGE.md](docs/USAGE.md) explains how it works day to day.

## Build from source

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -e .[app]
.venv\Scripts\python.exe tests\make_media.py            # test media, made with ffmpeg
.venv\Scripts\python.exe -I tests\test_qa_scenarios.py  # 306 user scenarios on a temporary projects folder
.venv\Scripts\python.exe -I tests\test_bridge.py        # the app: registration in a fake home, panel, command line
.venv\Scripts\python.exe -I tests\test_fixes.py         # clean-up, caption names, voiceover tracks, edge zooms
.venv\Scripts\python.exe -I tests\test_new_tools.py     # media frames, overlays, sound effects (stand-in earshot)
.venv\Scripts\python.exe -I tests\test_links.py         # clips from a link (stand-in yt-dlp, no website)
.venv\Scripts\python.exe build.py                       # dist\: the exe folder, the zip, SHA256SUMS.txt
```

The tests need [ffmpeg](https://ffmpeg.org) (`winget install Gyan.FFmpeg`). They never touch your real CapCut projects
or your AI apps' settings.

**CI/CD (GitHub Actions):**
- `ci.yml` runs on every push and pull request: lint, the self-test, every test suite, and a full build with its smoke
  test.
- `release.yml` runs when a tag like `v1.0.0` is pushed. It checks the tag matches `capcut_mcp.__version__`, builds,
  smoke-tests the exe, and publishes the zip and `SHA256SUMS.txt` as a GitHub release.

To release: set `__version__` in `capcut_mcp/__init__.py` (and `version` in `pyproject.toml`), commit, then
`git tag v<version>` and `git push --tags`.

## License

MIT, see [LICENSE](LICENSE).
- `third_party/pyJianYingDraft` is under Apache-2.0 (see its `LICENSE-VectCutAPI`).
- Parts of the editing guides are adapted from MIT-licensed references; their licenses are in
  `capcut_mcp/guides/licenses`.
- Works with, without bundling: [earshot](https://github.com/Leonxlnx/earshot) (MIT) for sound effects, and
  [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache-2.0) for graphics (see the `graphics` guide).
  `media frames` follows the frame-picking idea of [claude-video](https://github.com/bradautomates/claude-video)'s
  /watch (MIT).

CapCut is a trademark of ByteDance. ClipBridge is an independent project: it is not made, sponsored or endorsed by
CapCut or ByteDance. Up to version 1.1.0 it was called CapCut-Bridge; installing ClipBridge replaces it.
