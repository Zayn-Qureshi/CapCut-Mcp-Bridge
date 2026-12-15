# CapCut MCP — scenario coverage and tool design

Base: **VectCutAPI** (sun-guannan, Apache-2.0, active Dec 2026). It writes CapCut draft files through its `pyJianYingDraft` engine.
Upstream exposes 11 fine-grained MCP tools and keeps drafts in memory only. This design replaces them with
**9 compact action-based tools**, adds persistence, editing of existing timelines, media analysis and automation.

How it works: CapCut has no API. The MCP writes the project files into
`%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft\<name>`. You open the project in CapCut and export there.
Media analysis and voices run locally with no cloud services and no keys:
- ffmpeg 8 (installed with winget)
- **faster-whisper `small`** (MIT) for speech-to-text with word timings
- **Kokoro-82M** (Apache-2.0) for voice generation

The models are in `%USERPROFILE%\.capcut-studio\models`. Tested on this PC's CPU: 6 s of speech generated in about 7 s and transcribed in about 12 s, word for word.

---

## 0. Monetization safety (top priority)

Researched 2026-12-14. Policies change, so these rules live in `policies.yaml` with a "last verified" date, and the safety agent re-checks the official pages before trusting them.

### The real risk is originality, not copyright
- **YouTube** demonetizes under two rules:
  - **inauthentic content** (formerly "repetitious"): mass-produced, templated, interchangeable videos
  - **reused content**: other people's material without significant change or your own commentary

  A licence or public-domain status does **not** make reused content eligible.
- **TikTok Creator Rewards** excludes content with "minimal original input". It also requires videos over 1 minute.
- An automated pipeline of *stock clips + AI voice + the same template every time* is exactly the pattern both platforms target. The tools can automate the labour, but the topic, angle, script and judgement have to be visibly yours, and every video has to look different.

### What the MCP enforces (the `safety` tool and the safety-reviewer agent)
| Risk | Guard |
|---|---|
| Unlicensed or wrong-licence assets | The licence allow-list is enforced at download. ND is always blocked; NC is blocked when monetized. |
| Content ID claims, including false claims on public-domain NASA footage | A **proof ledger** for every asset: source page, licence, author, download time, file hash, plus a saved copy of the licence/info page. `safety ledger` exports it as evidence for disputes. |
| Music claims (Pixabay's own FAQ says some contributors register tracks in Content ID) | Music from sources known to be in Content ID is flagged "claim risk" and off by default. Safest choices: the YouTube Audio Library (you download, then `assets import`), your own music, or TikTok's in-app Commercial Music Library added at upload. |
| NASA items that are not NASA's | Items credited to third parties (not a NASA centre) are flagged and skipped. NASA logos and insignia are warned about, and nothing may imply NASA endorsement. |
| Reused content | The originality report gives: the share of runtime that is third-party footage, the share covered by your narration or commentary, the share with your own footage or graphics, and the longest stretch of unmodified third-party footage. Warnings fire past thresholds set in `policies.yaml`. |
| Mass-produced look | **Repetition check** against your last 20 projects (same structure, music, fonts, intro, timings, script pattern). Warns when a video is too close to earlier ones. Templates vary their style per video. |
| AI disclosure | The voice, images and video generated in each project are tracked. YouTube and TikTok require a label on **realistic** synthetic content, and `safety disclosure` says what to tick at upload. Default is to disclose when unsure: disclosing doesn't hurt reach, but failing to disclose is penalised. |
| Platform format | Per-platform check: TikTok >60 s for Rewards; aspect and safe zones; loud music or clipping; flashing effects. |
| Upload text | `safety description` writes the credits block and disclosure note for the description. |

`safety check platform=youtube|tiktok|instagram|facebook` returns **PASS / WARN / BLOCK** with reasons.
The director cannot mark a project "ready to upload" while anything is BLOCK.
No tool can guarantee monetization, because the platforms make the final call. The goal is to remove every avoidable reason for rejection and keep the proof needed to win disputes.

### Tool and agent
- Tool **`safety`** (the 11th tool): `check`, `rules`, `ledger`, `disclosure`, `description`. Credits move here from `assets`.
- Agent **safety-reviewer** (the 8th agent, read-only, with a veto): runs after the QA pass and before saving as ready. It also reviews the brief at the start, so problems are caught before any work is done.

---

## 1. Scenario coverage

Legend: ✅ native in the draft (editable in CapCut afterwards) · 🔧 done with ffmpeg first, then placed in the draft · ❌ not possible (reason given)

### A. Project
| Scenario | Support |
|---|---|
| New project with a preset (16:9, 9:16, 1:1, 4:5, 21:9, custom), fps | ✅ |
| List CapCut projects, open one, timeline summary (tracks, clips, times) | ✅ for projects this MCP made; CapCut-made projects only if the file is not encrypted (tested at build time) |
| Save into CapCut, duplicate, rename, move to trash | ✅ (never overwrites a project it did not create without asking) |
| Undo: a snapshot before every change, restore any one | ✅ |
| Safety: refuses to write while that project is open in CapCut (autosave would erase the change) | ✅ |

### B. Media and analysis (lets Claude "see" and "hear" footage)
| Scenario | Support |
|---|---|
| Probe: duration, resolution, fps, rotation, audio streams | ✅ |
| Frames: contact sheet or frames at given times, for Claude to look at | ✅ |
| Transcribe with word timestamps (Whisper, any language) → SRT/JSON | ✅ |
| Detect silences, scene cuts, music beats, loudness | ✅ |
| Local files and URLs (downloaded once, cached) | ✅ |

### C. Assembly
| Scenario | Support |
|---|---|
| Append clips to the main track, or place at a time on any track | ✅ |
| Overlay / picture-in-picture / B-roll on upper tracks | ✅ |
| Images with a duration (slideshow), stickers | ✅ |
| Music, voice-over and SFX on audio tracks | ✅ |
| Replace a clip's media but keep its edits | ✅ |
| Close gaps (ripple) | ✅ |

### D. Clip editing
| Scenario | Support |
|---|---|
| Trim in/out, split at a time, delete (ripple or leave gap), move, duplicate, reorder | ✅ |
| Constant speed 0.1×–100× | ✅ · speed curves ❌ (format not in the engine) |
| Reverse, freeze frame | 🔧 |
| Volume, mute, audio fade in/out | ✅ |
| Position, scale, rotation, flip, opacity | ✅ |
| Crop | 🔧 (or a rectangle mask ✅) |
| Background fill for a mismatched aspect (blur or colour) | ✅ |
| Keyframes: position, scale, rotation, opacity, brightness, contrast, saturation, volume | ✅ |
| Motion presets: Ken Burns, zoom in/out, punch-in, slide, shake | ✅ (built from keyframes) |

### E. Look
| Scenario | Support |
|---|---|
| Filters with strength (~470 in the catalog) | ✅ |
| Adjustments: brightness, contrast, saturation | ✅ (via keyframe properties) |
| Video effects on a clip or over a time range (~1,100 scene and body effects) | ✅ |
| Masks: linear, mirror, circle, rectangle, heart, star (feather, invert, size) | ✅ |
| Clip animations: intro, outro, combo | ✅ |
| Chroma key / green screen, LUTs, denoise video | 🔧 (rendered with ffmpeg) |
| Blend modes, CapCut AI features (auto-reframe AI, background removal, AI enhance) | ❌ not in the draft format → done in CapCut by hand, or 🔧 auto-reframe by crop maths |

### F. Transitions
| Scenario | Support |
|---|---|
| A transition between two clips, with a duration | ✅ |
| Same transition on every cut of a track | ✅ |

### G. Text and titles
| Scenario | Support |
|---|---|
| Titles, lower-thirds, call-outs at any time and position | ✅ |
| Font, size, colour, bold/italic/underline, outline, shadow, background box, alignment, letter/line spacing | ✅ |
| Several styles in one text (highlighted words) | ✅ |
| Text animations: intro, outro, loop; bubbles and text effects | ✅ |
| Edit text later (replace the words, keep the style) | ✅ |

### H. Captions
| Scenario | Support |
|---|---|
| Import an SRT | ✅ |
| Auto-captions from Whisper, styled, max words or characters per line | ✅ |
| Word-by-word "TikTok" captions with the active word highlighted | ✅ |
| Translated captions (Claude translates the SRT, then it is imported) | ✅ |

### I. Audio
| Scenario | Support |
|---|---|
| Ducking: music dips under speech | ✅ (volume keyframes from speech detection) |
| Voice effects / changers (catalog) | ✅ |
| Extract audio from video, normalise loudness, reduce noise | 🔧 |
| Voice-over from a script (text-to-speech, 54 voices, several languages, speed control) | ✅ Kokoro-82M, local |
| Re-voice a video: transcribe → edit the words → new voice-over in sync | ✅ |
| Clone a specific person's voice | ❌ not yet (good cloning models need a GPU; this PC has none) |

### J. Automatic edits
| Scenario | Support |
|---|---|
| Remove silences / jump cuts (threshold, padding) | ✅ |
| Remove filler words ("um", "uh", "like"…) from the transcript | ✅ |
| Cut to the beat (clips switch on music beats) | ✅ |
| Split at scene changes | ✅ |
| Reframe 16:9 → 9:16 (centre or chosen x, blurred background) | ✅ |
| Highlight reel / short from chosen transcript ranges | ✅ (Claude picks the ranges, the tool assembles) |
| Slideshow from a folder of images + music, synced to beats | ✅ |

### K. Output
| Scenario | Support |
|---|---|
| Open CapCut on the project | ✅ |
| Export to MP4 | ⚠️ CapCut has no command-line export. Options: export in CapCut yourself, or let Claude click Export through computer use. The MCP also renders a **rough preview MP4** with ffmpeg (cuts, overlays, text, audio; no CapCut effects) for review. |
| Paid CapCut effects | ⚠️ some catalog items are Pro-only; CapCut asks for Pro at export. The catalog marks them where known. |

---

## 2. Compact tools (11 instead of 30+)

Every tool takes an `action`; times are in seconds (`1.5`) or `"00:01:02.500"`.

| Tool | Actions | Replaces |
|---|---|---|
| **project** | `create`, `list`, `open`, `inspect`, `save`, `duplicate`, `rename`, `trash`, `settings`, `history`, `undo` | create_draft, save_draft, list/read_project, query_script |
| **media** | `probe`, `frames`, `transcribe`, `speak` (text-to-speech), `detect` (silence / scenes / beats / loudness), `process` (extract_audio, reverse, freeze, crop, chroma_key, normalize, denoise, convert) | get_video_duration + new |
| **add** | one call adds any `kind`: `video`, `image`, `audio`, `sticker`, `text`, `captions`; `mode`: append / at time / overlay; can carry transform, speed, volume, fade, filter, animation inline | add_video, add_image, add_audio, add_sticker, add_text, add_subtitle |
| **edit** | `trim`, `split`, `delete`, `move`, `duplicate`, `replace_media`, `replace_text`, `set` (speed, volume, transform, opacity, style…), `fade`, `close_gaps` | new |
| **style** | `filter`, `adjust`, `effect`, `mask`, `transition` (one or all), `animation`, `background`, `keyframes`, `motion` (presets) | add_effect, add_video_keyframe + new |
| **auto_edit** | `remove_silence`, `remove_fillers`, `beat_cut`, `scene_split`, `reframe`, `duck_music`, `highlights`, `slideshow` | new |
| **catalog** | `search` across transitions, filters, effects, animations, text animations, fonts, masks, audio effects | the 13 get_*_types endpoints |
| **plan** | runs a whole edit as a list of steps from the tools above in one call, then saves once | new (fewer round trips) |
| **assets** | `search`, `download`, `list`, `import` (see 3a) | new |
| **safety** | `check` (per platform), `rules`, `ledger`, `disclosure`, `description` (see 0) | new |
| **capcut** | `status` (running, project open/locked), `open_project`, `close`, `preview` (ffmpeg rough render), `export_help` | new |

Clips are addressed by a short id (`v1.3` = video track 1, clip 3) that `project inspect` prints, or by time on a track.

---

## 3a. Asset sourcing (find, download, organise, credit)

Claude or Antigravity finds what an edit needs (NASA footage, stock B-roll, music, sound effects, images), downloads it into organised folders, then edits with it.
Sourcing goes through the **sites' official APIs, not page scraping**. The APIs return the licence, author and a direct file link, and scraping breaks most sites' terms.

### Sources
| Source | What | Key needed | Licence |
|---|---|---|---|
| **NASA Image & Video Library** | space video, images, audio | none (tested: 198 hits for "mars rover" video) | mostly public domain; excluded: NASA logos, people used for endorsement, and third-party items, which are flagged |
| **Openverse** | CC images and **audio/SFX** (indexes Freesound, Jamendo, Wikimedia…) | none (tested: 240 CC0 "explosion" sounds) | per item: CC0 / CC-BY / CC-BY-SA / NC… |
| **Pexels** | stock video and photos | free key | Pexels licence: free, no credit needed |
| **Pixabay** | stock video, photos, music | free key | Pixabay licence: free, no credit needed |
| **Freesound** | sound effects (largest library) | free key | per item: CC0 / CC-BY / CC-BY-NC |
| **Internet Archive** | public-domain films, old footage, audio | none | varies, checked per item (search is noisy) |
| **Wikimedia Commons** | video, images, audio | none | per item (returned nothing from this PC; check during the build) |

You make the keys for Pexels, Pixabay and Freesound yourself, on their sites. They go in `%USERPROFILE%\.capcut-studio\config.json` and never in the code or the repo. Without them, the other four sources still work.

### Licence policy (the default; you can change it per project)
- **Allowed:** public domain, CC0, the Pexels and Pixabay licences.
- **Allowed, with a credit added automatically:** CC-BY, CC-BY-SA.
- **Blocked by default:** NC (non-commercial) when the video is monetised; ND (no-derivatives) always, because editing is a derivative.
- Every download records its source page, author, licence and the required credit text in `assets.json`.
- `assets credits` writes `CREDITS.txt` and can add an end-credits text block or a description-ready list.

### Folders
Each video gets a workspace, in a permanent place (not a temp folder), so CapCut never loses its media:
```
%USERPROFILE%\Videos\CapCut Studio\
  _library\                     shared cache, reused across projects (deduplicated by file hash)
  <project>\
    brief.md                    what the video is, its script and shot list
    footage\                    your own recordings
    broll\                      stock B-roll (Pexels, Pixabay)
    nasa\                       NASA media
    music\
    sfx\
    images\
    voiceover\                  Kokoro or recorded
    captions\                   SRT / word timings
    renders\                    ffmpeg pre-processing and previews
    assets.json                 manifest: file → source, author, licence, credit, used in
    CREDITS.txt
```

### Tool: `assets` (the 10th tool)
| Action | What |
|---|---|
| `search` | one query across chosen sources. Filters: type (video, image, music, sfx), licence, min resolution, orientation (16:9 / 9:16), duration. Results come back with thumbnails, so Claude can look before downloading. |
| `download` | into the right subfolder, records the licence, converts formats CapCut cannot read |
| `list` | what the project and library already hold, so nothing is downloaded twice |
| `import` | add your own files to the manifest |
| `credits` | CREDITS.txt / end-credits / description text |

### Subagent: **asset-hunter**
Reads the brief and script and writes a shot list ("0:12 rocket lift-off, 3–5 s, 16:9", "whoosh SFX at each transition", "calm ambient music, 2 min"). It then searches the sources, looks at thumbnails and previews, picks the best licence-safe match for each line, downloads into the folders and returns the filled shot list with file paths.
Tools: assets, media (probe, frames). It runs in parallel with the footage-analyst, before the cutter.

### Antigravity vs Claude Code
- **The 10 MCP tools** work in any MCP client: Claude Code, Claude Desktop, Antigravity.
- **The subagents, skill and slash commands** are Claude Code features. For Antigravity, the same instructions ship as an `AGENTS.md` / workflow file, so it follows the same steps with a single agent.

---

## 3. Editing subagents (the "edit team", 8 agents)

Claude Code subagents that use the 9 tools above. Each has a narrow job, its own tool allow-list and a model that fits the work.
Ask in plain words ("make a 45 s TikTok from interview.mp4") and the **director** splits the work among the others.

| Agent | Job | Tools it may use | Writes to the timeline? | Model |
|---|---|---|---|---|
| **video-director** | Reads the brief and footage report, writes the edit plan (structure, length, pacing, style), sends work to the specialists in order, has the result reviewed, applies fixes, saves | all 9 + Agent | yes | opus |
| **footage-analyst** | Two modes. *Before:* probe, transcribe, frames, scenes, silences, beats → a shot log with timestamps, best moments, problems (shaky, dark, bad audio). *After (QA):* inspect + frames + rough preview → list of defects (gaps, text over faces, captions out of sync, clipping audio, black frames, Pro-only effects, wrong aspect) | media, project (inspect), catalog, capcut (status, preview) | **no** (read-only) | sonnet |
| **asset-hunter** | Turns the brief into a shot list, finds licence-safe footage, music and SFX, downloads them into the project folders, records credits (see 3a) | assets, media (probe, frames) | **no** (only adds files) | sonnet |
| **safety-reviewer** | Reviews the brief before work starts and the finished project before upload: licences, proof ledger, originality, repetition, AI disclosure, platform rules. Its BLOCK stops "ready to upload" (see 0) | safety, assets (list), project (inspect), media (frames) | **no** | sonnet |
| **cutter** | Assembly and fine cut: order, trims, splits, jump cuts, silence and filler removal, beat cuts, scene splits, reframe, B-roll, pacing | add, edit, auto_edit, project | yes | sonnet |
| **graphics** | Titles, lower-thirds, captions (SRT, auto, word-by-word), translations, stickers, text animation, caption style per platform | add (text, captions, sticker), edit, style (animation), catalog | yes | sonnet |
| **sound** | Music, voice-over (recorded or generated with Kokoro), SFX, ducking, fades, loudness, noise reduction, voice effects | add (audio), edit, auto_edit (duck_music), media (process), style (audio effects) | yes | sonnet |
| **look** | Colour (filters, adjustments), transitions, effects, masks, motion (Ken Burns, punch-ins, keyframes), background fill | style, catalog, edit (set) | yes | sonnet |

**Order the director follows:** asset-hunter + analyst (footage) in parallel → cutter → look → graphics → sound → analyst (QA) → **safety-reviewer** → fixes → save as ready.
Text and sound come after the cut, because their times depend on the final clip positions.

**Safe when several agents work at once:**
- The server keeps one lock per project. Writes to the same project run one at a time, and each response gives the new revision number.
- An edit sent with an old revision number is refused with "timeline changed, inspect again". This stops agents from erasing each other's work.
- The read-only analyst can run in parallel with anything.
- Every write takes a snapshot, so the director can undo one specialist's work without touching the rest.

**Editing knowledge as a skill (`capcut-editing`):** recipes the agents load when needed, so they stay short:
- YouTube long-form, Shorts / TikTok / Reels, podcast clips, talking head, product ad, travel montage, slideshow.
- Caption styles per platform, safe zones for 9:16 UI, pacing rules (cut every 2–4 s for shorts), loudness targets (-14 LUFS online), music ducking levels.

---

## 4. Packaging

One **Claude Code plugin** (`capcut-studio`) installs everything together:

- the MCP server (9 tools)
- the 8 subagents
- the `capcut-editing` skill
- the commands `/edit-video` (run the director on a brief) and `/capcut-status`

It lives in a permanent folder and a GitHub repo under Zayn-Qureshi (only if you want it published), like PowerBI-Bridge.

---

## 6. Requests added 2026-12-14 (two facts still to verify; the web-search limit was hit)

### Voice generation "like Clipchamp"
- Clipchamp has **no API** and isn't installed on this PC. Driving its web app by screen control would be slow, break easily and use many AI credits.
- Clipchamp's voices are **Microsoft Azure neural voices**. The plan is the official **Azure AI Speech** API: the same voices, Urdu and Hindi included.
  - **Free monthly tier: to verify.** I believe about 0.5 M characters per month.
  - **Commercial use under Azure's terms: to verify.**
  - You create the key yourself; it goes in `~/.capcut-studio/config.json`.
- **Not used:** `edge-tts`. It reaches the same voices through an unofficial Edge endpoint, so commercial use is unclear, which is a monetization risk.
- **Kokoro stays as the offline fallback.**
- `media speak` gets `engine=azure|kokoro`.

### Using all of CapCut through AI (Claude or Antigravity)
- **Draft layer** (built first): everything in section 1, by writing project files.
- **App layer:** a `capcut ui` action that drives CapCut itself from inside the MCP server, using Windows UI Automation plus keyboard shortcuts and image matching. It returns text, not screenshots, so it works in Antigravity too and uses few tokens.
  - Covers: export to MP4 (resolution, fps, path), opening projects, and features the file format can't express (speed curves, blend modes, CapCut AI tools) where they can be reached reliably.
  - To verify: how much of CapCut's UI is visible to UI Automation. CapCut updates may break this layer, so each action is tested on install.

### Using fewer AI credits
1. **Heavy work runs locally at zero tokens:** Whisper, Kokoro, ffmpeg, and silence, beat and scene detection all happen inside the server. The AI only gets short summaries, and transcripts are saved to files.
2. **Recipes:** one call runs a whole pipeline in Python, for example `auto_edit recipe=shorts_from_video`: cut silences → captions → reframe 9:16 → duck music → safety check → save. One tool call instead of 50.
3. **`plan` tool:** a full edit in one call, saved once.
4. **No-AI mode:** a watch folder plus a command-line tool. Drop a video into `inbox\` and the recipe produces the CapCut project with **no AI credits at all**.
5. **Local LLM for small decisions:** Ollama is installed (not running now). A small local model picks B-roll keywords, writes shot lists and tags assets. The cloud AI handles only the creative script and final judgement.
6. **Short responses:** clip ids instead of full JSON, paged lists, frames only when asked, small contact sheets.
7. **Caching:** transcripts and analysis by file hash, asset searches, catalogs.
8. **Agents only when needed:**
   - The routine agents run on cheaper models.
   - "Quick mode" uses one recipe call with no subagents.
   - "Full mode" uses the 8-agent team for important videos.
9. **No screenshots** unless needed: the MCP's UI automation replaces screen control.

## 5. Build order

1. Smoke test: an upstream draft must open in CapCut 10.0 on this PC (decides the file profile).
2. Core: project, add, edit, catalog, persistence, snapshots, lock and revision check.
3. style, media, auto_edit, plan, capcut.
4. Subagents + skill + commands.
5. Tests for every action + one real end-to-end edit run by the director and opened in CapCut.
6. Move to a permanent folder, package as a plugin and register with Claude.
