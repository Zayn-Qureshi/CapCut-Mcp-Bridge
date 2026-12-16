# CapCut MCP: QA report (2026-12-15)

The QA pass before building the CapCut-Bridge app. It checks what different people, PCs and inputs throw at the MCP.

- **Suite:** `tests/test_qa_scenarios.py`, 306 scenarios.
- **Isolation:** it runs in its own drafts and data folders, whose paths contain spaces and Unicode. Real projects are never touched.
- **Media:** it generates its own test media with ffmpeg.
- **Run it:** `.venv/Scripts/python -I tests/test_qa_scenarios.py`. It exits with 0 only when nothing fails.

| Run | Pass | Fail | Crash |
|---|---|---|---|
| First run (before fixes) | 150 | 26 | 5 |
| After fixes (+ motion, guides, captions, voiceover, style) | **306** | **0** | **0** |

**What the verdicts mean:**
- **Fail:** wrong behaviour, such as an invalid value accepted or a misleading message.
- **Crash:** an unhandled Python exception that reached the user as a raw stack trace.

**What counts as a pass:**
- **300 scenarios assert one exact outcome**, either success or a specific error, and some also check the message or the saved data.
- **6 only record what happens**, because more than one outcome is reasonable: B16, B17, C30, D12, D21 and E2 (odd sizes, 8K, a 10-hour start, 720° rotation, an image replacing a video, 5,000-character text).

The first run had 185 scenarios; one more (E22, a background colour given by name) was added afterwards. The four original suites (`test_phase1`, `test_phase2` + learn, `test_phase3`, `test_slice`) still pass.

**Also checked outside the suite:**
- **Real drafts folder, read-only:** status, list, inspect 1215 and its 27 undo points all work with the new name checks and case handling.
- **Real MCP stdio transport,** the way Claude Desktop and the app will connect: numbers sent as strings (`"1.5"`) and booleans as `"true"` are accepted, batch steps sent as a JSON string are accepted, and errors come back as plain messages.

## Coverage

| Area | Scenarios | Examples |
|---|---|---|
| Environment | 7 | no CapCut drafts folder, no ffmpeg/ffprobe, drafts path with spaces and Unicode |
| Projects | 32 | duplicate, Unicode, emoji, Windows-reserved and 200-character names; sizes 0, negative and 8K; fps 0, 23.976 and 1000; corrupt, empty or encrypted project file; old CapCut layout; open in CapCut; undo edge cases; names that differ only in case |
| Media | 42 | missing, empty, fake, truncated or random-bytes files; a folder; an offline network path; Urdu and emoji paths; .mov, .MP4, PNG, JPG, MP3; portrait without audio; 60 fps; 4K; a 0.1 s clip; negative or past-the-end in-points; speed 0, −1 and 101; time written as `1,5`, `abc`, `1:02:03`, `2s`; bad track numbers and labels; same file name in two folders |
| Editing | 30 | unknown, stale and ambiguous clip ids; split, trim and extend out of range; overlapping moves; opacity, scale and volume out of range; speed on an image; unknown arguments; delete everything, then undo |
| Text | 21 | empty and 5,000-character text; RTL Urdu and Arabic, CJK, emoji, multi-line, quotes and JSON-like text; colours `red`, `#FFF`, `#GGGGGG`; size and duration 0 or negative; unknown font; overlap on the same track |
| Visual / audio | 21 | a transition with nothing after it; unknown names; keyframes on text, image, audio, a trimmed clip and a sped-up clip (stored in source time); out-of-range intensity and volume |
| Batch | 7 | an empty batch; a failure in the middle saves nothing; malformed steps; 500 steps in one call |
| Robustness | 5 | 8 edits at the same moment; read-only or OneDrive-locked files; CapCut opening the project mid-edit; an edit waiting for another; a project whose files sit over 260 characters deep (built, edited and read back) |
| Exports | 9 | nothing exported; a missing file; a non-video file; frames 500 and −3; an export with no audio; a folder that doesn't exist |
| Catalog / learn | 8 | unknown kind; limit 0 and 100,000; negative offset; Unicode search; learn misuse |
| Security | 4 | `..\` and absolute paths as project names; a system file as media |
| Style | 26 | highlight colour more common than the base (not swapped); captions without outlines; footage above a background picture; replacing a profile; Windows device names; a reference project with known pacing, speed-ups, zooms, transition and captions learned exactly; a video with known cuts; project and video together; captions copying a learned look; styles without captions; bad names (../), missing projects, audio as video, thresholds, notes, list/show/remove |
| Voiceover | 28 | measured pauses (no gap over 0.25 s) and loudness (about -16 LUFS); times written as mm:ss.ms; a new voiceover following the last voice, not the music; a line made with script-spelt word timings; reuse instead of remaking; fitting to a length; a line too long to fit gets a note; lines on clips with captions (no caption collisions between lines); overlap on a track; Kokoro missing; unknown or mixed-language voices; bad loudness, pauses, speed, folder, sizes; voiceover inside batch. Generation cases show as SKIP on a PC without Kokoro |
| Captions | 40 | real speech transcribed and cached; a trimmed, sped-up voice clip captioned only inside the clip; word timings, JSON-string words, .srt with tags, .vtt; every style; overrides; highlight words; no overlaps; silent video, non-subtitle files, bad timings, English-only model with another language, faster-whisper missing; corrected words placed back on the clip; captions inside batch; .vtt without hours. Speech cases show as SKIP on a PC without the sample file |
| Motion and guides | 26 | moves stored in source time on trimmed and sped-up clips; corner zooms kept inside the frame; chained moves; text and photo clips; picture-in-picture overlays keep their placement; bad focus, ease, range, steps, misspelt arguments; guide topics, unknown topics, and the server never pushing rules |

## Bugs found and fixed

### Severity: high

- **Edits from two Claude windows at once lost work.** Of 8 simultaneous edits, only 1 survived; the rest failed with `PermissionError`.
  - **Fix:** a cross-process edit lock per project, and unique temporary file names. Later edits wait their turn, and all 8 are kept.
- **Project names could escape the drafts folder.** `../victim` or an absolute path edited a project outside CapCut's folder.
  - **Fix:** names must be one plain folder inside the drafts folder.
- **Crashes reached users as stack traces.**
  - **Triggers:** read-only or OneDrive-locked files, malformed batch steps (a string, or args as a list), and unknown arguments.
  - **Fix:** friendly messages for each, plus a catch-all so no call returns a traceback.
- **Keyframes never animated in CapCut.** Fixed in commit 52083e8, before this pass. QA now checks the stored source-time value, including on trimmed and sped-up clips.

- **A one-letter clip id could delete a clip.** Ids are random, so `"a"` sometimes matched exactly one clip. Short ids now need at least 6 characters (found when the D3 scenario failed intermittently).

### Severity: medium (invalid input accepted silently)

| Input | Before | Now |
|---|---|---|
| Speed 0 | quietly became 1× | error |
| Negative start, in-point or trim; negative text duration | accepted | error |
| Opacity 2, scale 0, volume −1, negative volume keyframe, filter intensity 500 | accepted | range errors |
| Text size 0, align 7, duration 0 | accepted | error |
| Width/height 0 | quietly became 1920×1080 | error |
| Negative size, fps 0 or 1000 | created a broken project | error |
| `CON` (reserved by Windows) | became a project name | rejected |
| `trail. ` (trailing dot or space) | crashed while copying | rejected |
| Track −1 | silently meant "last track" | error |
| An audio track label used for video | accepted | error |
| Speed on an image | accepted | rejected; change the length instead |
| Creating a project when CapCut isn't installed | made a fake drafts folder | explains how to install or set the folder |

### Severity: low (confusing messages)

| Situation | Before | Now |
|---|---|---|
| A colour like `red` | `invalid literal for int() with base 16: 'rr'` | accepts basic colour names for text, outline and background colours; otherwise "must look like #FF0000". A background colour used to be written into the project unchecked. |
| A time like `abc` | `could not convert string to float` | a clear format hint; `1,5` (decimal comma) is accepted |
| A broken or empty video | raw ffprobe output (`moov atom not found`) | "isn't a readable video (damaged, still downloading, or not media)" |
| An empty or 0-byte file | raw ffprobe output | says it may still be downloading or copying |
| A folder given as media | `Permission denied` | "is a folder" |
| A relative path | "File not found" | asks for the full path |
| A whitespace-only name | "already exists" | "name is empty" |
| A project open in CapCut | pointed to a `close_project` tool that was removed | removed that hint |
| A missing project, with hundreds of projects | the error listed every one | shows 15, then "and N more" |
| A name in the wrong case (`my video`) | reported under the wrong name | uses the real folder name; creating a case-duplicate is refused |
| A non-video file in `check_export` | "still exporting" | "not a video file" |
| An empty batch | made a needless save | rejected |
| A negative catalog offset | odd paging | clamped |

## Known limitation

- **Misspelt argument names are ignored over MCP.** If a client sends `colour` instead of `color`, the MCP library drops the unknown name before our code runs, and the call succeeds without it. Called directly from Python, the same mistake is rejected with a clear message.

## Not covered here (needs real users or other machines)

- **macOS:** the MCP is Windows-only today, because it assumes Windows paths, `tasklist` and `LOCALAPPDATA`.
- **Other CapCut versions:**
  - Projects were checked against CapCut on this PC only.
  - A newer CapCut may encrypt `draft_content.json`. That case is detected (B28) and explained, but it can't be edited.
- **Custom drafts location:** tested through `CAPCUT_DRAFTS_DIR`. CapCut's own *Settings > Projects > location* is read from its config, but that wasn't exercised against a real moved folder.
- **Windows setups:** other Windows languages, OneDrive Known Folder Move, non-admin accounts, and antivirus scanning new files. The PermissionError path is covered, but the real tools weren't.
- **Scale:** very large projects (thousands of clips) and very long media.
- **Style from videos:** cut detection was checked on this PC's 1215 export: it finds about half the cuts of a screen recording (shots that look alike), so video pacing is labelled an estimate; ordinary footage with real scene changes is detected reliably (P6). Fonts, colours and grade from videos are left to the AI looking at the contact sheet.
- **Voiceover on other PCs:** Kokoro needs a one-time setup (a Python venv, two model files of about 340 MB); the tool explains how when it's missing. Only English voices were listened to. The other languages' voices come from the same pack but weren't checked by ear.
- **Captions on other PCs:** transcription was tested with faster-whisper's English `base.en` model on this PC's CPU. Other languages need the multilingual model, which downloads on first use (about 140 MB). Long files take minutes, and some MCP clients may time out on one long call: transcribe once (it's cached), then add.
- **CapCut Pro items:** the MCP flags them (`pro: true`). Export behaviour without Pro depends on CapCut.

## Notes for the CapCut-Bridge app

- **Make status the first screen.** Show CapCut installed/running, the drafts folder, ffmpeg, and which project is open. Most failures here are environment problems that should be visible before any edit.
- **Show the edit lock and "open in CapCut" states in the dashboard.** Those are the two moments users will hit "why didn't it save?".
- **Re-run `tests/test_qa_scenarios.py` before every release of the app.**
- **Built:**
  - **App tests:** `tests/test_bridge.py`, 40 checks.
    - Registration runs in a fake home folder: install, reinstall, replacing an old entry, VS Code files with
      comments, Codex TOML, remove and uninstall.
    - The setup check, the panel API (projects, undo and restore, refusal while a project is open, tools, guides,
      styles) and the command line.
  - **Build smoke test:** `build.py` starts the exe, runs `--selftest` and serves every tool to a real MCP client.
  - **Exe run like an AI app:** create, add, motion, captions, transcribe, voices, style, inspect and status, on a
    temporary projects folder.
  - **Found and fixed while packaging:**
    - Captions could fall back to running the exe itself.
    - Five background commands would flash console windows.
    - Project templates were missing from the package data.
    - `app exports` missed CapCut's per-project export folders.
    - Styles learned "original" as the aspect ratio.
    - The panel window was taller than small screens.
