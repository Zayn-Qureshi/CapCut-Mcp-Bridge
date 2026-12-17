# CapCut MCP: usage guide

Lets Claude (or any MCP client) edit your CapCut desktop projects by writing their project files.
It never clicks or types in CapCut. You open projects, press Export and use CapCut's AI features yourself.

## CapCut-Bridge (the app)

`CapCut-Bridge.exe` is this MCP packaged as one Windows program, like PowerBI-Bridge:

- **Double-click it** to open the control panel. AI apps start the same exe and get the MCP server.
- **Install** (in the panel, or `Install.cmd`) copies it to `%LOCALAPPDATA%\CapCut-Bridge\app`, without admin rights. It adds
  Start menu and desktop shortcuts and a Settings > Apps entry with Uninstall, and adds it to every AI app found:
  Claude Desktop, Claude Code, Codex, Antigravity, Cursor, VS Code, Windsurf and Gemini CLI. Each app's settings file is
  backed up first. An old hand-written `capcut` entry (`python -m capcut_mcp`) is replaced, so tools never show up twice.
- **Updating** works the same way, with your AI apps still open: run the new `CapCut-Bridge.exe --install` (or its
  Install). Files a running copy holds are set aside and removed later; each app uses the new version from its next
  chat or restart.
- **Control panel pages:**
  - Overview: CapCut, AI apps, setup, projects, styles, tools.
  - Projects: open/closed state, exports, undo points with Restore.
  - Styles: what each learned style found.
  - Tools: read live from the server, so new tools appear by themselves.
  - Editing guides.
  - AI apps: Add, Update, Remove, Copy MCP JSON.
  - Setup check: CapCut, projects folder, ffmpeg, voice tools, models, each with a fix.
- The panel never clicks or types in CapCut. **Open CapCut** only starts the app.
- **Command line:** `--panel [page]`, `--serve`, `--install [apps]`, `--uninstall [apps]`, `--uninstall-app`, `--doctor`,
  `--selftest`, `--version`.
- **Build:** `.venv\Scripts\python.exe -m pip install -e .[app]`, then `.venv\Scripts\python.exe build.py`. This puts
  `dist\CapCut-Bridge\`, a zip and `SHA256SUMS.txt` in `dist\`. The build smoke-tests the exe: it must serve every tool
  over MCP.
- **Voice tools stay separate:** the optional Kokoro/Whisper venv in `~\.capcut-mcp\tools`. The exe runs it, and
  never itself, for captions from speech and voiceover.

## Connected clients (before the app)

| Client | How it's registered | To pick it up |
|---|---|---|
| Claude Code | `claude mcp add --scope user capcut -- <python> -m capcut_mcp` (all projects) | start a new session; `claude mcp list` shows `capcut ✔ Connected` |
| Claude Desktop | `capcut` entry in `%APPDATA%\Claude\claude_desktop_config.json` (backup: `...json.bak-before-capcut`) | fully quit Claude Desktop (tray icon > Quit) and reopen |
| Antigravity | not registered yet; add the JSON below in its MCP settings ("Manage MCP servers" > raw config) | reload |

`<python>` is `<this folder>\.venv\Scripts\python.exe`. The same entry works in any client:

```json
"capcut": {
  "command": "C:\\path\\to\\capcut-mcp\\.venv\\Scripts\\python.exe",
  "args": ["-m", "capcut_mcp"]
}
```

## The loop

1. Keep CapCut on its **home page** (or closed) while Claude edits. Edits to a project open in CapCut are refused.
2. Ask Claude for the edit, e.g. *"Make a 9:16 project 'reel_01' with these three clips from D:\clips, a Black Fade between them, a bold yellow title for 3 s, and the music at 30% fading out over 2 s."*
3. Open the project in CapCut to look at it. Change anything by hand if you like.
4. Press **Export** in CapCut. Never Share from an AI request: posting is yours.
5. Ask Claude to *"check the export of reel_01"*. It compares length, frame shape and audio with the project and looks at preview frames.

Every change is undoable: *"undo the last change in reel_01"* or *"show the undo points"*.

## Tools (15)

| Tool | What it does |
|---|---|
| `project` | list, create (by ratio or size), inspect, snapshots, undo, tidy (remove entries left by deleted clips; deleting clips now cleans up after itself) |
| `timeline` | add video, image or audio; trim, extend, split, delete (ripple), move, duplicate, replace media, close gaps; speed, volume, position, scale, rotation, opacity, flip; fades; mute or hide a track |
| `text` | add styled text, replace text, move or resize, in/out/loop animations |
| `visual` | transitions, animations, effects (clip or whole frame), filters, masks, background fill, keyframes, remove, apply learned items |
| `audio` | voice effects, fades, volume keyframes; sfx: sound effects from words with the optional earshot add-on, the sound's loudest moment landed on the frame asked for, on their own track |
| `motion` | camera moves: push in, pull out, pan, Ken Burns, hold, or any move; eased, kept inside the frame (for a subject near the edge, an off_centre report says where it lands and the zoom that would centre it), chainable on one clip |
| `captions` | word-synced captions from a clip or file (transcribed with faster-whisper, cached), from your own word timings, or from an .srt/.vtt; presets punchy, clean, minimal, bold_yellow, none, all overridable; highlight words; names (Power BI, New York Times, keep_together phrases) kept in one caption; remove a caption track |
| `voiceover` | narration from a script with Kokoro TTS (free, offline): 54 voices in 9 languages, lines placed at times or on clips and fitted to their length, loudness levelled, optional word-synced captions spelt like the script (caption_highlight_color, caption_options, keep_together); lines go on the first audio track free at their times; lines are reused instead of remade |
| `style` | learn an editing style from reference CapCut projects (exact) or finished videos (estimated pacing, loudness, a contact sheet to look at): pacing, speed-ups, camera moves, caption and title look, transitions, looks, sound. Kept as a named profile; captions can copy its caption look; notes can be added |
| `guide` | optional editing know-how (pacing, cuts, motion, captions, text, sound, colour, transitions, graphics, screen recordings, clipping long videos, genres, checks, recipes). Reference only: the AI decides whether to use it |
| `learn` | teach a CapCut feature by doing it once in CapCut (start, then do it in CapCut, Back to home, then finish) |
| `catalog` | search transitions, effects, animations, fonts, masks, voice effects and learned items by name |
| `media` | probe a file (length, size, audio, transparency); frames: one picture of each shot with its time, to see footage before editing; clips from a link with the optional yt-dlp: link_info (chapters, most-replayed moments), link_transcript (timed lines, 30 min a call), link_clip (downloads only the part, H.264, builds a 9:16 project with captions from the video's own captions) |
| `batch` | many edits in one call, saved once with one undo point |
| `app` | CapCut status, find exports, check an export |

## Good to know

- **Filters:** the built-in catalog's filters come from CapCut's Chinese edition and may not load in CapCut. Teach real CapCut filters with `learn` (one is learned already: *Cool_Twilight*). The same goes for stickers, adjustments and text templates.
- **Pro items** (`"pro": true` in the catalog) need CapCut Pro when exporting.
- Media stays where it is. Projects point to your original files, so don't move them after adding.
- Undo points live in `%USERPROFILE%\.capcut-mcp\snapshots`, learned items in `%USERPROFILE%\.capcut-mcp\learned.json`, and export previews in `%USERPROFILE%\.capcut-mcp\previews`.
- Needs FFmpeg (installed with `winget install Gyan.FFmpeg`).

## Tests

```powershell
.venv\Scripts\python -I tests\test_phase1.py
.venv\Scripts\python -I tests\test_phase2.py
.venv\Scripts\python -I tests\test_phase3.py
```
They run on a temporary drafts folder and don't touch your CapCut projects.

```powershell
.venv\Scripts\python -I tests\test_qa_scenarios.py   # 306 user scenarios
.venv\Scripts\python -I tests\test_bridge.py         # the app: registration in a fake home, setup check, panel, command line
.venv\Scripts\python -I tests\test_fixes.py          # clean-up after deletes, names in captions, voiceover tracks, edge zooms
.venv\Scripts\python -I tests\test_new_tools.py      # media frames, see-through overlays, sound effects (stand-in earshot)
.venv\Scripts\python -I tests\test_links.py          # clips from a link (stand-in yt-dlp, no website)
```
