# CapCut MCP — plan (nothing built yet)

**Goal:** one MCP server that lets Claude (Claude Code, Claude Desktop) and Antigravity, or any MCP client, use **everything CapCut desktop offers, A–Z**.

Everything else (stock-asset search, monetization checks, editing subagents, extra voice engines, credit-saving recipes) is parked in `DESIGN.md` for later. It is not part of this goal.

---

## 1. How an AI can reach CapCut

CapCut has no API. There are two ways in, and the MCP uses both:

| Layer | How | Good for | Weak spot |
|---|---|---|---|
| **D — project file** | Write the project's JSON (`draft_content.json` / `draft_info.json`) in `%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft\<name>` | Everything stored as data: clips, tracks, times, text, effects, filters, transitions, animations, keyframes, speed, volume, masks, adjustments | Only works while the project is closed in CapCut (autosave overwrites); CapCut must know each effect's resource id |
| **A — app control** | Drive the CapCut window from inside the server: Windows UI Automation, keyboard shortcuts, image matching as a last resort. It returns text, not screenshots. | Things CapCut **computes** (AI features, auto captions, background removal, enhance, export) and anything the file can't express | Slower; can break when CapCut updates its UI |

**Learn mode** (how missing features are reached): do the edit once in CapCut, save, and let the MCP diff the project file before and after. The diff shows exactly how CapCut stores the feature (speed curves, blend modes, new effects…). The finding is added to the D layer and to the catalog. This is how coverage keeps up with CapCut releases.

---

## 2. CapCut features A–Z and how each is reached

D = project file · A = app control · L = learn mode first (format not yet known), then D · ✱ = Pro-only items exist (CapCut asks for Pro at export)

### Project and app
| Feature | Layer |
|---|---|
| New project, size/ratio (16:9, 9:16, 1:1, 4:5, 21:9, custom), fps | D |
| List, open, rename, duplicate, delete (to CapCut's recycle bin) | D |
| Open a project in the CapCut window, close it, save, see what is open | A |
| Project settings: color space, proxy, render quality | L |
| Undo / snapshot before every change | D (MCP's own snapshots) |

### Media
| Feature | Layer |
|---|---|
| Import local video, image, audio, GIF | D |
| Replace a clip's media (keeping its edits) | D |
| CapCut stock library (videos, images, stickers, backgrounds) | A to search and download; D to place once the resource id is known |
| Cloud space / team space | A |

### Timeline and clip editing
| Feature | Layer |
|---|---|
| Main track and extra tracks (overlay / picture-in-picture), track mute, hide and lock | D |
| Add, trim, split, delete, ripple delete, move, duplicate, reorder | D |
| Freeze frame | L |
| Reverse | L (or A) |
| Mirror, rotate, crop | D (crop: L) |
| Compound clip, group | L |
| Markers | L |
| Separate audio, link/unlink | L |
| Replace with template / text template | L |

### Video properties
| Feature | Layer |
|---|---|
| Transform: position, scale, rotation, flip, opacity | D |
| Blend modes (screen, multiply, overlay…) | L |
| Canvas: blur, colour or image background | D (image: L) |
| Speed: normal 0.1×–100× | D |
| Speed curves: presets (montage, hero, bullet…) and custom | L |
| Pitch preserve on speed change | L |
| Animations: in, out, combo | D ✱ |
| Masks: linear, mirror, circle, rectangle, heart, star — feather, invert, size, rotation | D |
| Keyframes: position, scale, rotation, opacity, colour, volume, mask… | D (mask and some others: L) |
| Stabilize | L |
| Motion blur | L |
| Chroma key (remove a colour) | L |

### Colour and look
| Feature | Layer |
|---|---|
| Filters with strength | D ✱ |
| Adjust: brightness, contrast, saturation, exposure, sharpen, highlight, shadow, temperature, tint, fade, vignette, grain | D (some: L) |
| HSL, curves, colour wheels | L |
| LUT import | L |
| Auto adjust / colour match | A |
| Adjustment layer (applies to everything below it) | L |

### Effects, stickers, transitions
| Feature | Layer |
|---|---|
| Video effects (scene) on a clip or as their own track | D ✱ |
| Body effects | D ✱ |
| Stickers, including animated | D (resource id) |
| Transitions between clips, duration, apply to all | D ✱ |

### Text and captions
| Feature | Layer |
|---|---|
| Text: font, size, colour, bold, italic, underline, outline, shadow, background, spacing, alignment, curved text | D (curved: L) |
| Several styles inside one text | D |
| Text templates, word art / text effects, bubbles | D (resource id) ✱ |
| Text animations: in, out, loop | D ✱ |
| Import captions (SRT) | D |
| **Auto captions** (CapCut's speech recognition) | A |
| Auto lyrics | A |
| Caption templates / styles applied to all | L |
| Translate captions, bilingual captions | A |
| Edit captions, keyword highlight | D |
| Export captions (SRT/TXT) | A, or D (the MCP writes the SRT itself) |

### Audio
| Feature | Layer |
|---|---|
| Add music, sound effects, voice-over files | D |
| CapCut music and sound-effect library | A to search; D to place |
| Volume, fade in/out, mute | D |
| Volume keyframes | D |
| Extract audio from video | L |
| Record voice-over (microphone) | A |
| **Text-to-speech** (CapCut voices) | A |
| Voice changer / voice filters / voice characters | D (resource id) ✱ |
| Normalize loudness | L |
| Enhance voice, noise reduction | A / L ✱ |
| Beat detection (auto beat marks) | A / L |
| Audio ducking | L |

### CapCut AI features (computed by CapCut, so app control)
| Feature | Layer |
|---|---|
| Remove background (auto) | A ✱ |
| Auto reframe | A ✱ |
| Retouch: face, body, makeup | A ✱ |
| Enhance image / video upscale | A ✱ |
| Frame interpolation (smooth slow-mo) | A ✱ |
| Reduce flicker, relight | A ✱ |
| AI stylize / AI effects | A ✱ |
| Camera tracking | A ✱ |
| Long video to shorts, auto cut, remove filler words, script to video, AI avatars, AI image/video generation | A ✱ |

**Decision (2026-12-15): out of scope.** You run these yourself in CapCut when you want them. The MCP does not drive CapCut's window (see section 10).

### Export and share
| Feature | Layer |
|---|---|
| Export video: name, folder, resolution (up to 4K), fps, bitrate, codec, format | A |
| Export audio only, GIF, a still frame | A |
| Export captions | A / D |
| Share to TikTok or YouTube from CapCut | **Excluded on purpose.** Posting stays your click. |

### Catalog (so the AI can pick things by name)
| Feature | Layer |
|---|---|
| Search effects, filters, transitions, animations, text styles, fonts, stickers, voice effects, masks | D. Built from the engine's bundled catalog (~3,500 entries), CapCut's local resource cache, and learn mode. Pro-only items are flagged. |

---

## 3. Tools (compact, action-based)

Ten tools, so the MCP stays light in any client (Antigravity limits how many tools it loads):

| Tool | Actions |
|---|---|
| `project` | create, list, open, inspect, save, duplicate, rename, delete, settings, snapshots, undo |
| `media` | import, replace, probe, stock_search, stock_add |
| `timeline` | add, trim, split, delete, move, duplicate, freeze, reverse, compound, marker, separate_audio, track (add/mute/hide/lock) |
| `visual` | transform, blend, canvas, speed, speed_curve, animation, mask, keyframe, filter, adjust, effect, sticker, transition, chroma_key, stabilize |
| `text` | add, style, template, animation, captions_import, captions_auto, translate, edit, export_captions |
| `audio` | add, volume, fade, keyframe, extract, tts, voice_effect, enhance, normalize, beats, duck, record |
| `ai` | remove_bg, reframe, retouch, upscale, interpolate, deflicker, relight, stylize, track, long_to_shorts, auto_cut |
| `catalog` | search, details, refresh |
| `app` | status, launch, open_project, close_project, export, screenshot (on request only), learn (diff mode) |
| `batch` | run many actions as one call, then save once |

Every response is short: what changed, the new clip ids, and warnings.

---

## 4. Phases and what "done" means

### Phase 0 — feasibility (no building; about 1 session)
| Check | Why it matters | Pass if |
|---|---|---|
| a. The test project `mcp_smoke_upstream` (already generated) opens in CapCut 10 with 2 clips and the text | Decides the project-file profile | clips and text visible on the timeline |
| b. A project **saved by CapCut 10** is readable JSON, not encrypted | Learn mode and editing your own projects depend on it | the JSON parses |
| c. The CapCut window exposes its controls to Windows UI Automation | Decides how reliable the app layer can be | buttons and panels have names; if not, fall back to shortcuts + image matching |
| d. How CapCut picks up a changed project (reopen from home vs restart) | Decides the write → see loop | a documented, reliable sequence |

If (b) fails, editing of CapCut-made projects and learn mode are limited, and more features move to the app layer. I'll report this before going further.

### Phase 1 — core over the project file
`project`, `media` (local), `timeline`, `text` (non-AI), `audio` (non-AI), `catalog`, and `batch`. It writes media paths correctly, which fixes the upstream bug where paths pointed to a temp folder, and builds clean project metadata.
**Done when:** a scripted test builds a 10-clip project using every action, it opens in CapCut, and every item shows up.

### Phase 2 — full visual coverage + learn mode
All `visual` actions. Learn mode fills the L items: speed curves, blend modes, freeze, reverse, crop, HSL, curves, LUT, adjustment layer, compound clips, markers.
**Done when:** each L item is recorded from CapCut, written by the MCP, and reopens identically.

### Phase 3 — export check (redefined 2026-12-15)
No app control. You open projects and press Export, and CapCut's AI features are yours to use in CapCut. The MCP checks the exported file against the project.
**Done when:** `app check_export` finds the newest export and flags wrong length, wrong frame shape, silent audio and stale exports, with a preview image.

### Phase 4 — the A–Z coverage test
One test per row of section 2, run against the installed CapCut, with a coverage report: works / works with Pro / not possible (why).

### Phase 5 — connect to clients
- Install in a permanent folder (you choose it; the current one is temporary).
- Register with Claude Code (`claude mcp add`), Claude Desktop and Antigravity (`mcp_config.json`).
- Ship a short usage guide.
- A GitHub repo under Zayn-Qureshi only if you want one.

---

## 5. Risks, stated up front
- **CapCut updates** can change the file format or the UI. Learn mode and the Phase 4 test suite detect this, and fixes are small.
- **AI features and Pro items** need CapCut's servers, an internet connection, a signed-in account, and Pro for ✱ items at export.
- **CapCut's terms** (reviewed 2026-12-15) bar automated scripts that interact with the app, so the MCP never drives CapCut's window. Editing your own project files isn't clearly addressed by the terms.
- **One project at a time** is open in CapCut. The MCP closes and reopens it as needed and never writes while CapCut has it open.

## 6. Decisions for you
1. Do you have **CapCut Pro**? This decides whether ✱ items are in scope for testing.
2. **Permanent folder** for the MCP (for example `%USERPROFILE%\Projects\capcut-mcp`).
3. OK for Phase 0 to **open CapCut on your screen** for a few minutes?

---

## 7. Phase 0 results (2026-12-15, CapCut 10.0.0.4298, signed in with Pro via Teams)

| Check | Result | Consequence for the build |
|---|---|---|
| a. Generated project opens | ✅ 2 clips, the text and an 11 s timeline; preview plays | Upstream engine is a valid base. Bug: it adds an empty extra video track. |
| b. CapCut-saved projects readable | ✅ Plain JSON (`draft_content.json`, version 360000 / 197.0.0), not encrypted | Learn mode works, and the MCP can edit projects you made by hand |
| c. App control | ⚠️ 0 UI Automation elements: CapCut draws its own UI | App layer = keyboard shortcuts + OCR / image matching. Synthetic clicks, scrolls and shortcuts all work once the window is focused. |
| d. Picking up changes | ✅ Write while the project is **closed** → "Back to home page" → reopen shows the change. No restart needed. | Write loop: close project → write → reopen |
| Export (bonus) | ✅ Ctrl+E opens Export (name, folder, resolution, bitrate, codec, format, fps). Export → `%LOCALAPPDATA%\CapCut\Videos\<name>.mp4`, verified 1920×1080 H.264 11.0 s | `app export` is feasible. Never press the Share button that appears afterwards. |

### File-format facts learned
- On open, CapCut converts the old `draft_info.json` into `draft_content.json` plus `Timelines/<uuid>/draft_content.json` (and `project.json`). The MCP will write the current format directly; the reference copy is saved in `reference/smoke_after_capcut_open/`.
- **CapCut reads `Timelines/<uuid>/draft_content.json`.** An edit to the root `draft_content.json` alone is ignored, and CapCut overwrites the root from the Timelines copy when the project closes. The MCP writes the Timelines copy (plus root, .bak and template mirrors).
- `.locked` exists while a project is open and is removed on close, so the MCP can check it reliably before writing.
- `root_meta_info.json` indexes the projects; CapCut adds new folders to it on its own.
- The CapCut window can start minimized and off-screen. `ShowWindow` restores it. The window process is `Apps\10.0.0.4298\CapCut.exe`.
- On export, CapCut also writes 9:16 smart-crop versions into `User Data\Cache\SmartCrop\`.

**Verdict:** both layers are feasible. Phase 1 can start once the permanent folder is chosen.

## 8. Phase 1 results (2026-12-15)

**Status: passed.** The MCP server runs over stdio with 7 tools: `project`, `timeline`, `text`, `media`, `catalog`, `batch`, `app`.

| Check | Result |
|---|---|
| Every Phase 1 action (offline, temp drafts folder) | ✅ `tests/test_phase1.py` |
| 10-clip project opens in CapCut 10 | ✅ 4 main clips, 1 overlay, voiceover, 4 texts |
| CapCut re-save keeps what we wrote | ✅ ids, timing, speed, volume, transform, fade, text style unchanged (`tests/roundtrip.py`) |
| Export renders it | ✅ 1920x1080 H.264, 10.0 s; title, outline, caption box, small overlay top-right, 2x clip all visible; muted track silent |

Things learned about CapCut 10's format:
- CapCut lays out main-track clips by their order in the file, so clips are always saved in time order.
- CapCut snaps clip starts to the frame grid and rounds lengths up to whole frames. The MCP does the same.
- On save CapCut sets per-clip `track_render_index` (track position) and `track_attribute` (track mute), turns `enable_adjust`/`enable_lut` off for audio and text, and drops references to missing materials. The MCP now writes the same.

Not yet possible (Phase 2): applying transitions, effects, filters, animations, masks, keyframes. `catalog` lists them (CapCut's own sets by default) but no tool applies them yet.

## 9. Phase 2 results (2026-12-15)

**Status: passed.** New tools: `visual`, `audio` and `learn`. `text` gained `animate`. All of them work inside `batch`, so it's now 10 tools.

| Feature | Tool | Checked in CapCut 10 |
|---|---|---|
| Transitions (replace, adjacency check) | `visual transition` | ✅ Axis_Rotation and Black_Fade render |
| Video in/out/combo animations, text in/out/loop | `visual animate`, `text animate` | ✅ fade-in from black, title blow-in/away |
| Clip effects (stack) and whole-frame effect track | `visual effect` | ✅ Angel glow; Astral on the effect track |
| Filters on a clip or a filter track | `visual filter` | ✅ with learned CapCut filters; ❌ Chinese-edition catalog filter "Ditto" fails to download |
| Masks (one per clip) | `visual mask` | ✅ rectangle mask on the overlay |
| Background blur/colour | `visual background` | ✅ kept by CapCut |
| Keyframes (position, scale, rotation, opacity, colour, volume) | `visual keyframe`, `audio keyframe` | ✅ opacity, scale and volume keyframes kept |
| Voice effects | `audio voice` | ✅ "Voice filters Chipmunk" |
| Remove any of the above | `visual remove` | offline test |
| **Learn mode** | `learn start/finish/list/forget`, `visual apply` | ✅ learned CapCut's "Cool Twilight" filter by dragging it onto a clip once, then applied it from the MCP to other clips and to a filter track |

Things learned:
- CapCut gives a new project a fresh `draft_id` the moment it notices the folder, so undo points are keyed by project name.
- CapCut shortens a transition to fit the clips (0.5 s became 14 frames) and drops unused effect parameter fields. Both are harmless.
- The catalog's Chinese-edition items (`source: jianying`, including all 468 filters) are unverified. One failed in CapCut, so search marks them. Learn mode is the dependable way to get CapCut's own filters, stickers, adjustments and text templates.
- The engine's `Script_file.get_track` compares a track type with a class, so it never matches. The MCP always passes the track name.

Next, Phase 3: app control (export from the MCP, opening and closing projects in CapCut, CapCut's AI features) and learning more items in bulk.

## 10. Phase 3 results (2026-12-15): files only, no app control

**Why the change:** CapCut's Terms of Service (updated April 15, 2026, section 6) prohibit using "automated scripts or other technologies" to "interact with the Services", and the Services include the desktop app. Scripted clicks or keystrokes in CapCut would fall under that. You chose to export yourself and to skip CapCut's AI features.

**What the MCP does now:**
- `app status`: whether CapCut is running and which project is open. Edits need the project closed.
- `app exports`: the export files for a project, newest first. It looks in `%LOCALAPPDATA%\CapCut\Videos`, or in `folder=` or the `CAPCUT_EXPORT_DIR` variable. CapCut doesn't record where you saved.
- `app check_export`: reads the newest export with ffprobe and compares it with the project. It reports:
  - the length (within 2 frames)
  - the frame shape (same ratio at another resolution is fine)
  - audio present and not silent when the project has audio
  - whether the export predates the latest MCP edit
  - an export that is still being written
  - a preview image of evenly spaced, time-labelled frames that the AI can look at
- The server's instructions tell every AI client this workflow, and never to ask you to press Share.

**Tested:** `tests/test_phase3.py` (fake exports rendered by ffmpeg) and the two real CapCut exports. Both report `ok`.

Removed from scope: the `ai` tool, launching, opening and closing projects in CapCut, and export settings. The screen-reading library installed for app control was uninstalled.

Next, Phase 4: a coverage report over section 2. For every feature it records: done by the MCP / done by you in CapCut / learnable / not possible.
