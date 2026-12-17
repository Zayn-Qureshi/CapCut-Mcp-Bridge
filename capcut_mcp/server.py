"""CapCut MCP server (stdio). Lets any MCP client (Claude Code, Claude Desktop, Antigravity...)
edit CapCut desktop projects by writing their project files. It never clicks or types in CapCut.

Workflow:
1. Edit with project/timeline/text/visual/audio (or many steps in one batch call). The project must be
   closed in CapCut (on CapCut's home page); app(action='status') shows which project is open.
2. Ask the user to open the project in CapCut to look at it, and to press Export (top right) when happy.
   Never ask them to press Share; posting is theirs.
3. app(action='check_export') checks the exported file against the project and returns a preview image path.
CapCut's own AI features (auto captions, remove background, etc.) are done by the user in CapCut; the MCP
does not trigger them. To reuse something made in CapCut, use the learn tool.

Times are seconds (1.5) or 'mm:ss.ms'. Clips are addressed by the 8-character id that
project(action='inspect') prints, or by 'v0:2' (track v0, third clip by time).
Optional editing tips are available through the guide tool if you want them.
"""
from __future__ import annotations

import inspect
import os
import json
import time
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import catalog as cat
from . import captions as cap, style as sty, voiceover as vo, config, edit, exports, guides, learn as lrn, motion as mo, timeline as tl, visual as vis
from . import sfx
from .project import CapCutError, Project, create_project, list_projects, RATIOS

mcp = MCPServer("clipbridge", instructions=__doc__)

# ---------------- action registry (shared by the tools and by batch) ----------------
EDIT_ACTIONS = {
    ("timeline", "add"): tl.add_media,
    ("timeline", "trim"): edit.trim,
    ("timeline", "extend"): edit.extend,
    ("timeline", "split"): edit.split,
    ("timeline", "delete"): edit.delete,
    ("timeline", "move"): edit.move,
    ("timeline", "duplicate"): edit.duplicate,
    ("timeline", "replace_media"): edit.replace_media,
    ("timeline", "set"): edit.set_props,
    ("timeline", "fade"): edit.fade,
    ("timeline", "close_gaps"): edit.close_gaps,
    ("timeline", "track"): edit.track_op,
    ("text", "add"): tl.add_text,
    ("text", "replace"): edit.replace_text,
    ("text", "set"): edit.set_props,
    ("text", "animate"): vis.animate,
    ("visual", "transition"): vis.transition,
    ("visual", "animate"): vis.animate,
    ("visual", "effect"): vis.effect,
    ("visual", "filter"): vis.filter,
    ("visual", "mask"): vis.mask,
    ("visual", "background"): vis.background,
    ("visual", "keyframe"): vis.keyframe,
    ("visual", "remove"): vis.remove,
    ("visual", "apply"): lrn.apply,
    ("audio", "voice"): vis.voice,
    ("audio", "fade"): edit.fade,
    ("audio", "keyframe"): vis.keyframe,
    ("audio", "remove"): vis.remove,
    ("audio", "sfx_place"): sfx.place,
    ("motion", "push_in"): mo.push_in,
    ("motion", "pull_out"): mo.pull_out,
    ("motion", "pan"): mo.pan,
    ("motion", "ken_burns"): mo.ken_burns,
    ("motion", "hold"): mo.hold,
    ("motion", "move"): mo.move,
    ("motion", "clear"): mo.clear,
    ("project", "tidy"): edit.tidy,
    ("captions", "add"): cap.add,
    ("captions", "remove"): cap.remove,
    ("voiceover", "place"): vo.place,
}


def _call(fn, content, args: dict):
    sig = inspect.signature(fn)
    params = [p for p in list(sig.parameters)[1:] if not p.startswith("_")]  # skip content and internal flags
    accepts = {k: v for k, v in args.items() if v is not None and k in params}
    unknown = sorted(k for k, v in args.items() if v is not None and k not in params)
    if unknown:
        raise CapCutError(f"{fn.__name__} does not take {', '.join(unknown)}. It takes: {', '.join(params)}")
    return fn(content, **accepts)


def _run(project: str, tool: str, action: str, args: dict) -> str:
    fn = EDIT_ACTIONS.get((tool, action))
    if fn is None:
        valid = sorted(a for t, a in EDIT_ACTIONS if t == tool)
        raise CapCutError(f"Unknown action '{action}' for {tool}. Actions: {', '.join(valid)}")
    proj = Project.open(project)
    with proj.edit_lock():
        proj.ensure_writable()
        content = proj.load()
        result = _call(fn, content, args)
        saved = proj.save(content, reason=f"{tool}.{action}")
    return _ok({**result, **saved})


def _ok(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _err(e: Exception) -> str:
    return _ok({"error": str(e)})


def _guard(f):
    def wrapper(*a, **k):
        try:
            return f(*a, **k)
        except (CapCutError, ValueError) as e:
            return _err(e)
        except TypeError as e:
            return _err(CapCutError(f"Wrong arguments for {f.__name__}: {e}. See the tool description."))
        except PermissionError as e:
            return _err(CapCutError(f"Windows refused access to {e.filename or 'a file'} (read-only, in use, or "
                                    "locked by OneDrive/antivirus). Nothing was changed by this call."))
        except Exception as e:  # noqa: BLE001 - never hand a raw traceback to the user
            return _err(CapCutError(f"Unexpected {type(e).__name__} in {f.__name__}: {e}. Nothing was saved if an "
                                    "edit failed; project(action='undo') restores the previous state."))
    wrapper.__name__, wrapper.__doc__ = f.__name__, f.__doc__
    wrapper.__signature__ = inspect.signature(f)
    return wrapper


# ---------------- tools ----------------
@mcp.tool()
@_guard
def project(action: str, name: str | None = None, ratio: str | None = None, width: int | None = None,
            height: int | None = None, fps: float = 30.0, snapshot_id: str | None = None) -> str:
    """CapCut projects.
    action: list | create | inspect | snapshots | undo | tidy
    - create: name, ratio ('16:9','9:16','1:1','4:5','4:3','21:9') or width+height, fps
    - inspect: name -> tracks and clips with ids, times, media, text
    - snapshots: name -> undo points (one is taken before every change)
    - undo: name, snapshot_id (default: the latest)
    - tidy: name -> removes entries left in the project file by deleted clips (unused texts, animations...)"""
    if action == "list":
        out = []
        for p in list_projects():
            try:
                meta = json.loads((p / "draft_meta_info.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
            out.append({"name": p.name, "duration": round((meta.get("tm_duration") or 0) / 1e6, 2),
                        "open_in_capcut": (p / ".locked").exists(),
                        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))})
        return _ok({"drafts_folder": str(config.drafts_root()), "projects": out})
    if not name:
        raise CapCutError("name is required.")
    if action == "create":
        if ratio:
            if ratio not in RATIOS:
                raise CapCutError(f"ratio must be one of {', '.join(RATIOS)} (or give width and height).")
            width, height = RATIOS[ratio]
        width = 1920 if width is None else width
        height = 1080 if height is None else height
        proj = create_project(name, width, height, fps)
        return _ok({"created": proj.name, "size": f"{width}x{height}", "fps": fps,
                    "note": "It appears in CapCut's project list (scroll down on the home page)."})
    proj = Project.open(name)
    if action == "inspect":
        return _ok({"project": proj.name, "open_in_capcut": proj.is_open_in_capcut, **tl.summary(proj.load())})
    if action == "snapshots":
        snaps = proj.snapshots()
        return _ok({"project": proj.name, "count": len(snaps), "latest": snaps[:20]})
    if action == "undo":
        with proj.edit_lock():
            return _ok(proj.undo(snapshot_id))
    if action == "tidy":
        return _run(name, "project", "tidy", {})
    raise CapCutError("action must be list, create, inspect, snapshots, undo or tidy.")


@mcp.tool()
@_guard
def timeline(action: str, project: str, path: str | None = None, clip: str | None = None,
             start: str | float | None = None, track: str | int | None = None,
             source_in: str | float | None = None, source_out: str | float | None = None,
             duration: str | float | None = None, at: str | float | None = None,
             head: str | float | None = None, tail: str | float | None = None, ripple: bool | None = None,
             speed: float | None = None, volume: float | None = None, x: float | None = None,
             y: float | None = None, scale: float | None = None, scale_x: float | None = None,
             scale_y: float | None = None, rotation: float | None = None, opacity: float | None = None,
             flip_h: bool | None = None, flip_v: bool | None = None, visible: bool | None = None,
             keep_length: bool | None = None, fade_in: str | float | None = None,
             fade_out: str | float | None = None, mute: bool | None = None, hide: bool | None = None,
             from_time: str | float | None = None) -> str:
    """Clips on the timeline (video, image, audio).
    action:
    - add: path, [start (default: end of track), track (0 main | 1.. | 'new' overlay), source_in, source_out,
           duration, speed, volume]. Images default to 5 s.
    - trim: clip, head and/or tail seconds to cut off, [ripple]
    - extend: clip, head and/or tail seconds to reveal
    - split: clip, at (timeline seconds)
    - delete: clip, [ripple]
    - move: clip, [start, track]
    - duplicate: clip, [start, track]
    - replace_media: clip, path
    - set: clip + any of speed, volume, x, y (-1..1 = edge), scale, scale_x, scale_y, rotation (deg),
           opacity (0-1), flip_h, flip_v, visible, keep_length
    - fade: clip, fade_in, fade_out (audio)
    - close_gaps: [track e.g. 'v0', from_time]
    - track: track ('v0','a1'...), mute and/or hide"""
    args = {k: v for k, v in locals().items() if k not in ("action", "project")}
    return _run(project, "timeline", action, args)


@mcp.tool()
@_guard
def text(action: str, project: str, text: str | None = None, clip: str | None = None,
         start: str | float | None = None, duration: str | float | None = None, track: str | int | None = None,
         size: float | None = None, color: str | None = None, bold: bool | None = None,
         italic: bool | None = None, underline: bool | None = None, align: int | None = None,
         x: float | None = None, y: float | None = None, alpha: float | None = None,
         outline_color: str | None = None, outline_width: float | None = None,
         background_color: str | None = None, background_alpha: float | None = None,
         shadow: bool | None = None, font: str | None = None, letter_spacing: int | None = None,
         line_spacing: int | None = None, scale: float | None = None, rotation: float | None = None,
         opacity: float | None = None, name: str | None = None, type: str | None = None) -> str:
    """Text and titles.
    action:
    - add: text, [start, duration (3 s), track, size (8), color '#RRGGBB', bold, italic, underline,
           align (0 left,1 centre,2 right), x, y (-1..1; captions ~ -0.8), alpha, outline_color, outline_width,
           background_color, background_alpha, shadow, font (catalog kind 'font'), letter_spacing, line_spacing]
    - replace: clip, text (keeps the style)
    - set: clip + x, y, scale, rotation, opacity
    - animate: clip, name (catalog text_intro/text_outro/text_loop), type in|out|loop, [duration]"""
    args = {k: v for k, v in locals().items() if k not in ("action", "project")}
    if action == "replace":
        args = {"clip": clip, "text": text}
    elif action == "set":
        args = {"clip": clip, "x": x, "y": y, "scale": scale, "rotation": rotation, "opacity": opacity}
    elif action == "animate":
        args = {"clip": clip, "name": name, "type": type, "duration": duration}
    else:
        args.pop("clip", None)
        for k in ("scale", "rotation", "opacity", "name", "type"):
            args.pop(k, None)
    return _run(project, "text", action, args)


@mcp.tool()
@_guard
def visual(action: str, project: str, clip: str | None = None, name: str | None = None,
           type: str | None = None, duration: str | float | None = None, start: str | float | None = None,
           track: str | int | None = None, params: list | dict | None = None, intensity: float | None = None,
           x: float | None = None, y: float | None = None, size: float | None = None,
           rotation: float | None = None, feather: float | None = None, invert: bool | None = None,
           width: float | None = None, round_corner: float | None = None, mode: str | None = None,
           blur: float | None = None, color: str | None = None, property: str | None = None,
           time: str | float | None = None, value: float | None = None, what: str | None = None) -> str:
    """Looks and motion. Names come from catalog(action='search').
    action:
    - transition: clip, name, [duration] - into the next touching clip
    - animate: clip, name, type in|out|combo (video) or in|out|loop (text), [duration]
    - effect: name, clip (on one clip) OR start+duration (whole frame, own track; default: the whole video),
              [params list or {name: 0-100}]
    - filter: name, clip OR start+duration, [intensity 0-100]
    - mask: clip, name, [x, y (-1..1), size, rotation, feather 0-100, invert, width, round_corner (Rectangle)]
    - background: clip, mode blur|color, [blur 0.0625|0.375|0.75|1, color '#RRGGBB']
    - keyframe: clip, property (x,y,rotation,scale,scale_x,scale_y,opacity,saturation,contrast,brightness,volume),
                time (seconds from clip start), value
    - remove: clip, what (transition, mask, filter, effects, background, animations, keyframes, in, out, combo, loop)
    - apply: name of a learned item (learn(action='list')), clip=... or start+duration
    Pro items ('pro': true) need CapCut Pro when exporting."""
    args = {k: v for k, v in locals().items() if k not in ("action", "project")}
    return _run(project, "visual", action, args)


@mcp.tool()
@_guard
def audio(action: str, project: str, clip: str | None = None, name: str | None = None,
          params: list | dict | None = None, fade_in: str | float | None = None,
          fade_out: str | float | None = None, time: str | float | None = None, value: float | None = None,
          what: str | None = None, text: str | None = None, at: str | float | None = None,
          align: str | None = None, duration: str | float | None = None, sound: str | None = None,
          seed: int | None = None, volume: float | None = None, lufs: float | None = None,
          track: str | None = None, folder: str | None = None) -> str:
    """Sound on audio clips. (Add audio files with timeline action='add'; volume/speed with timeline action='set'.)
    action:
    - voice: clip, name (catalog voice_filter / voice_character / speech_to_song), [params]
    - fade: clip, fade_in, fade_out (seconds; also works on a video clip's own sound)
    - keyframe: clip, time, value (volume 0-1+, e.g. ducking)
    - remove: clip, what (voice, fade, keyframes)
    - sfx: text (what the sound is: 'a fast whoosh', 'a soft UI click', 'a deep impact', 'a riser') + at (seconds):
      makes the sound effect on this PC with earshot (optional add-on; the error says how to install it) and puts
      it on a sound-effects audio track. align='peak' (default) lands its loudest moment on 'at' (a whoosh peaks
      on the cut), 'start' starts it there. duration (seconds), volume (0.5 is a good start under speech), lufs,
      seed (another take), sound='whoosh/sweep' (a design id from a result's 'also'), track, folder. The same
      request reuses its file."""
    if action == "sfx":
        if not text:
            raise CapCutError("Say what the sound is, e.g. text='a fast whoosh'.")
        Project.open(project).ensure_writable()  # refuse before making the sound
        item = sfx.make(text, duration=duration, sound=sound, seed=seed, lufs=lufs, folder=folder)
        return _run(project, "audio", "sfx_place", {"item": item, "at": at if at is not None else time,
                                                     "align": align, "volume": volume, "track": track})
    args = {k: v for k, v in locals().items() if k not in ("action", "project", "text", "at", "align", "duration",
                                                           "sound", "seed", "volume", "lufs", "track", "folder")}
    if action == "keyframe":
        args["property"] = "volume"
    if action == "remove" and what == "voice":
        args["what"] = "voice"
    return _run(project, "audio", action, args)


@mcp.tool()
@_guard
def motion(action: str, project: str, clip: str, focus: list | str | None = None,
           from_focus: list | str | None = None, to_focus: list | str | None = None, scale: float | None = None,
           from_scale: float | None = None, to_scale: float | None = None, start: str | float | None = None,
           end: str | float | None = None, ease: str | None = None, steps: int | None = None,
           keep_in_frame: bool | None = None) -> str:
    """Camera moves on a video, image or text clip (a shortcut over visual keyframes on scale/x/y).
    focus = the point of the picture to centre, as fractions of the frame: [x, y] with 0,0 = top-left,
    1,1 = bottom-right, or 'center'. scale 1 = whole frame, 2 = twice as close. start/end = seconds from the
    clip start (default: the whole clip). ease: smooth (default) | ease_in | ease_out | linear.
    Defaults are only starting points; pass any value you prefer. A move replaces earlier camera keys in its
    time range, so moves can be chained on one clip (e.g. hold 0-1 s, then pull_out 1-2 s).
    action:
    - push_in: [focus, from_scale 1.0, to_scale 1.25, start, end, ease]
    - pull_out: [focus, from_scale 1.25, to_scale 1.0, ...]
    - pan: from_focus, to_focus, [scale 1.3, ...]
    - ken_burns: [focus, from_scale 1.0, to_scale 1.12, ease linear] - slow drift, good on photos
    - hold: [scale 1.5, focus, start, end] - a fixed framing
    - move: [from_scale, from_focus, to_scale, to_focus, start, end, ease, steps] - any move
    - clear: remove all camera moves from the clip
    keep_in_frame (default true) stops zooms from showing past the clip's edge; it assumes the clip fills the
    frame. A focus point near the edge can't be centred at a small zoom: the framing stops at the picture's edge
    and the result's off_centre says where the subject lands (0-1 of the screen) and the zoom that would
    centre it. Zoom in more, or accept the subject off-centre. On a clip already resized or moved (picture-in-picture), moves are relative to its placement.
    Keys outside a move's time range stay, and CapCut blends into them. Plain visual(action='keyframe') is
    still there for anything else."""
    args = {k: v for k, v in locals().items() if k not in ("action", "project")}
    return _run(project, "motion", action, args)


@mcp.tool()
@_guard
def captions(action: str, project: str | None = None, clip: str | None = None, path: str | None = None,
             words: list | str | None = None, srt: str | None = None, start: str | float | None = None,
             language: str | None = None, model: str | None = None, style: str | None = None,
             words_per_caption: int | None = None, max_chars: int | None = None, uppercase: bool | None = None,
             highlight: list | str | None = None, highlight_color: str | None = None, animation: str | None = None,
             animation_duration: float | None = None, track: str | None = None, lead: float | None = None,
             hold: float | None = None, min_duration: float | None = None, size: float | None = None,
             bold: bool | None = None, color: str | None = None, outline_color: str | None = None,
             outline_width: float | None = None, background_color: str | None = None,
             background_alpha: float | None = None, shadow: bool | None = None, font: str | None = None,
             x: float | None = None, y: float | None = None, align: int | None = None,
             letter_spacing: int | None = None, keep_together: list | str | bool | None = None) -> str:
    """Word-synced captions from speech.
    action:
    - add: project + ONE source of words:
        clip='v0:0' (a video/audio clip in the project: transcribed, and only words inside the clip's trimmed
          part are used, placed where the clip sits, speed included), or
        path=<file> + start (where the file's time 0 sits on the timeline; default 0): transcribed, or
        words=[{'w':'Hello','s':0.12,'e':0.40}, ...] (seconds, your own timings) + start, or
        srt=<.srt/.vtt file> + start.
      Captions go on a new text track (or track='t1'), one clip per caption, so they can be edited one by one.
      style: punchy (default) | clean | minimal | bold_yellow | none (see action='styles'), or the name of a
      style learned with the style tool (copies its caption look). Presets are only starting points:
      words_per_caption, max_chars, uppercase, animation ('' for none), size, color, font,
      outline_color, background_color, y and the other text settings override them.
      highlight=['fast','free'] colours captions containing those words (highlight_color).
      Names are kept in one caption: two or three capitalised words in a row (Power BI, New York Times) are
      never split; keep_together=['VS Code', 'power bi'] adds phrases, keep_together=false turns it off.
      lead = seconds a caption appears before its first word (0.05); hold = max seconds it stays after the last
      word (0.6); min_duration (0.35).
      To fix words first: transcribe with the same clip, correct them, then add with words=... AND the same
      clip= (the words are in the media's own time; clip= places them where the clip plays).
    - transcribe: clip (+project) or path -> the words with timings, to read, edit, or pass back as words.
      language 'en' (default) | 'auto' | 'ur' | 'es' ...; model base.en (English default) | base | small ...
      For speech that isn't English, pass language='auto' or its code: the default English model would
      return confident English gibberish, without an error.
      Needs faster-whisper on this PC; results are cached, so a second call is instant.
    - styles: the presets.
    - remove: project + track='t1' -> delete every caption on that text track."""
    if action == "styles":
        return _ok(cap.styles())
    if action == "transcribe":
        if clip:
            if not project:
                raise CapCutError("Give the project the clip is in (or a path instead of a clip).")
            src = cap.source_of(Project.open(project).load(), clip)
            r = cap.transcribe(src["path"], language or "en", model)
            a, b = src["src_in"], src["src_in"] + src["src_len"]
            ws = [w for w in r["words"] if w["s"] < b and w["e"] > a]
            return _ok({**r, "words": ws, "clip_part": [a, b], "text": " ".join(w["w"] for w in ws)})
        if not path:
            raise CapCutError("Give a clip (with project) or a path to transcribe.")
        r = cap.transcribe(path, language or "en", model)
        return _ok({**r, "text": " ".join(w["w"] for w in r["words"])})
    if action not in ("add", "remove"):
        raise CapCutError("Unknown action for captions. Actions: add, transcribe, styles, remove")
    if not project:
        raise CapCutError("Give the project to add captions to.")
    args = {k: v for k, v in locals().items()
            if k not in ("action", "project", "clip", "path", "language", "model") and v is not None}
    if action == "add" and words is None and not srt:
        if clip:
            args["source"] = cap.source_of(Project.open(project).load(), clip)
            r = cap.transcribe(args["source"]["path"], language or "en", model)
        elif path:
            r = cap.transcribe(path, language or "en", model)
        else:
            raise CapCutError("Give a clip or path to transcribe, or words=[...] / srt=<file> with timings.")
        args["words"] = r["words"]
        if not r["words"]:
            raise CapCutError("No speech was found to caption (silent, music only, or another language? "
                              "Try language='auto').")
    elif action == "add" and clip:
        args["source"] = cap.source_of(Project.open(project).load(), clip)
    return _run(project, "captions", action, args)


@mcp.tool()
@_guard
def voiceover(action: str, project: str | None = None, text: str | None = None, lines: list | str | None = None,
              at: str | float | None = None, fit: float | bool | str | None = None, voice: str | None = None,
              speed: float | None = None, pauses: str | None = None, lufs: float | None = None,
              folder: str | None = None, track: str | None = None, volume: float | None = None,
              captions: bool | None = None, caption_style: str | None = None, caption_track: str | None = None,
              caption_highlight: list | str | None = None, caption_highlight_color: str | None = None,
              caption_options: dict | str | None = None, keep_together: list | str | bool | None = None,
              min_speed: float | None = None, max_speed: float | None = None) -> str:
    """Narration from a script, made on this PC with Kokoro TTS (free, offline), levelled for video.
    action:
    - voices: the installed voices by language (default am_liam; af_heart, bf_emma, ... ).
    - make: text (or lines) -> voice files with duration and word timings (aligned to your script, so
      captions spell names exactly as written). Nothing is added to a project.
    - add: project + text (+ at = start seconds, default 0) or lines=[{'text': ..., 'at': 3.5 | 'v0:2',
      'fit': 4.2 | true, 'voice'?, 'speed'?}, ...]. 'at' can be a clip: the line starts with that clip, and
      fit=true sizes it to the clip's length. A line without 'at' follows the previous line (the first one follows the last voiceover already on the timeline, not music).
      captions=true also adds word-synced captions (caption_style: punchy | clean | minimal | bold_yellow or a
      learned style; caption_highlight=['word', ...] colours captions with those words in
      caption_highlight_color, default the style's accent). caption_options={'color': '#FFFFFF', 'size': 9,
      'y': -0.7, 'words_per_caption': 3, ...} passes any captions add setting. Names in the script (Power BI,
      VS Code) stay in one caption; keep_together=[...] adds phrases, false turns it off.
      With no track given, lines go on the first audio track that is free at their times (one already holding
      voiceover first), and a new track only when none is.
    fit = seconds the line should last: a long line is sped up (to max_speed 1.3), a short one only slowed a
    little (min_speed 0.95) so it never drags; a note says when the text is too long, or leaves a long quiet gap. pauses: tight | natural (default) | slow.
    lufs: loudness (default -16). Files go to Videos/CapCut MCP voiceovers (or folder); the same line is
    reused instead of made again. All defaults are suggestions; pass what suits the video."""
    if action == "voices":
        return _ok(vo.voices())
    if action not in ("add", "make"):
        raise CapCutError("Unknown action for voiceover. Actions: add, make, voices")
    if isinstance(lines, str):
        try:
            lines = json.loads(lines)
        except ValueError:
            raise CapCutError("lines must be a list like [{'text': 'Hello.', 'at': 0}, ...].")
    if lines is not None and text:
        raise CapCutError("Give either text or lines, not both.")
    if lines is None:
        if not text:
            raise CapCutError("Give text, or lines=[{'text': ...}, ...].")
        lines = [{"text": text, **({"at": at} if at is not None else {}), **({"fit": fit} if fit is not None else {})}]
    if not isinstance(lines, list) or not all(isinstance(x, dict) for x in lines):
        raise CapCutError("lines must be a list like [{'text': 'Hello.', 'at': 0}, ...].")
    opts = dict(voice=voice, speed=speed, pauses=pauses, lufs=lufs, folder=folder)
    if min_speed is not None:
        opts["min_speed"] = min_speed
    if max_speed is not None:
        opts["max_speed"] = max_speed
    if action == "make":
        for ln in lines:
            if isinstance(ln.get("fit"), (bool, str)):
                raise CapCutError("In make, fit must be a number of seconds (fit to a clip needs action='add').")
        made = vo.make(lines, **opts)
        return _ok({"files": made})
    if not project:
        raise CapCutError("Give the project to add the voiceover to.")
    proj = Project.open(project)
    proj.ensure_writable()  # refuse now, not after making the audio
    content = proj.load()
    # where each line goes and how long it may run (a line without 'at' follows the previous, estimated later)
    spots = []
    for i, ln in enumerate(lines):
        if ln.get("at") is not None:
            spots.append(vo.resolve_at(content, ln, i, None))
        elif isinstance(ln.get("fit"), (bool, str)) and str(ln.get("fit")).lower() not in ("false", ""):
            raise CapCutError(f"lines[{i}] fit=true needs 'at' to be a clip (like 'v0:2') to fit to.")
        else:
            spots.append((None, ln.get("fit") or None))
    # a voiceover with no time given follows the last voiceover already on the timeline (not music), instead of
    # talking over it; our voice files are the ones with a .json sidecar next to them
    mats = tl.material_index(content)
    def is_voice(seg):
        m = mats.get(seg.get("material_id"), (None, {}))[1] or {}
        return bool(m.get("path")) and os.path.exists(str(m["path"]) + ".json")
    audio_end = max((s_["target_timerange"]["start"] + s_["target_timerange"]["duration"]
                     for t_ in content.get("tracks", []) if t_["type"] == "audio" for s_ in t_["segments"]
                     if is_voice(s_)), default=0)
    made = vo.make([{**ln, "fit": spots[i][1]} for i, ln in enumerate(lines)], **opts)
    items, prev_end = [], (audio_end / 1e6 if audio_end and spots[0][0] is None else None)
    for i, (m, (start, _)) in enumerate(zip(made, spots)):
        start = start if start is not None else (prev_end + 0.15 if prev_end is not None else 0.0)
        items.append({**m, "at": round(start, 4)})
        prev_end = start + m["duration"]
    args = {"items": items, "track": track, "volume": volume, "captions": captions, "caption_style": caption_style,
            "caption_track": caption_track, "caption_highlight": caption_highlight,
            "caption_highlight_color": caption_highlight_color, "caption_options": caption_options,
            "keep_together": keep_together}
    return _run(project, "voiceover", "place", args)


@mcp.tool()
@_guard
def style(action: str, name: str | None = None, projects: list | str | None = None, videos: list | str | None = None,
          threshold: float | None = None, sheets: bool | None = None, text: str | None = None) -> str:
    """Learn an editing style from reference edits and keep it as a named profile to edit the next videos by.
    action:
    - learn: name + projects=['CapCut project', ...] and/or videos=['C:\\...\\ref.mp4', ...].
      From CapCut projects (exact): pacing (shot lengths, cuts per minute), speed-ups, camera moves (how often,
      how far, how fast), caption and title look (font, size, colour, case, position, outline/box, animation,
      words per caption), transitions, filters/effects, audio tracks.
      From finished videos (estimated): pacing from detected cuts (threshold 0.05; lower finds more; cuts
      between near-identical shots can be missed), format,
      loudness, and a contact sheet image per video to look at for fonts, colours, framing and grade.
    - list | show (name) | remove (name)
    - note: name + text: add what you saw (e.g. 'warm grade, whip pans between scenes, emoji in captions').
    Using a style: show it and follow what fits; captions(action='add', style='<name>') copies its caption look.
    A profile describes the references; it never applies itself."""
    if action == "list":
        return _ok(sty.listing())
    if action not in ("learn", "show", "note", "remove"):
        raise CapCutError("Unknown action for style. Actions: learn, list, show, note, remove")
    if not name:
        raise CapCutError("Give the style a name, e.g. name='my reels'.")
    for k, v in (("projects", projects), ("videos", videos)):
        if isinstance(v, str) and v.strip().startswith("["):
            try:
                v = json.loads(v)
            except ValueError:
                raise CapCutError(f"{k} must be a list of names/paths.")
            if k == "projects":
                projects = v
            else:
                videos = v
    if action == "learn":
        return _ok(sty.learn(name, projects, videos, threshold if threshold is not None else 0.05,
                             True if sheets is None else bool(sheets)))
    if action == "show":
        return _ok(sty.load(name))
    if action == "note":
        return _ok(sty.note(name, text))
    return _ok(sty.remove(name))


@mcp.tool()
@_guard
def guide(topic: str | None = None) -> str:
    """Optional editing know-how (pacing, cuts, motion, captions, text, sound, colour, transitions, graphics,
    screen recordings, clipping long videos, genres, checks). Reference material only: use whatever helps, ignore the rest; your own
    judgment and the user's request come first. No topic lists the topics."""
    return _ok(guides.read(topic))


@mcp.tool()
@_guard
def learn(action: str, project: str | None = None, name: str | None = None, kind: str | None = None,
          query: str = "") -> str:
    """Teach the MCP any CapCut feature by doing it once in CapCut (for things the catalog lacks, e.g. CapCut's
    own filters, stickers, adjustments, text templates).
    action:
    - start: project -> remembers it; then in CapCut apply the feature and use Menu > Back to home page
    - finish: project, [name] -> saves what changed as reusable items
    - list: [kind, query] -> learned items
    - forget: name
    Use them with visual(action='apply', name=..., clip=... or start=..., duration=...)."""
    if action == "start":
        return _ok(lrn.start(project or ""))
    if action == "finish":
        return _ok(lrn.finish(project or "", name))
    if action == "list":
        return _ok({"learned": lrn.listing(kind, query)})
    if action == "forget":
        return _ok(lrn.forget(name or ""))
    raise CapCutError("action must be start, finish, list or forget.")


@mcp.tool()
@_guard
def media(action: str, path: str | None = None, start: str | float | None = None, end: str | float | None = None,
          count: int | None = None, at: list | str | None = None, threshold: float | None = None,
          width: int | None = None, url: str | None = None, project: str | None = None, ratio: str | None = None,
          frame: str | None = None, captions: bool | None = None, caption_style: str | None = None,
          height: int | None = None, folder: str | None = None) -> str:
    """Media files, and clips from video links.
    action:
    - probe: path -> duration, size, frame rate, audio, transparency (has_alpha) of a video, image or audio file.
    - frames: path (+ start, end) -> one picture of the video's frames, a little into each shot (evenly spaced
      when it has few shots; near-duplicates dropped), each numbered with its time, plus the cut times. Open the
      sheet to see what the footage shows before editing it: what each shot holds, where a subject sits for a
      zoom focus point, the look of a reference video. count (12, up to 24) frames; at=[3.5, '0:12.2'] pins
      exact moments first; threshold (0.05) is how big a picture change counts as a cut; width (480) per frame.
    Clips from a link (YouTube videos and finished livestreams, or other sites yt-dlp supports), without
    downloading the whole video. Needs the optional yt-dlp (the Setup check shows how). Only for videos the user
    owns or has permission to clip.
    - link_info: url -> title, length, chapters and the most-replayed moments (cheap: start here).
    - link_transcript: url, start, end -> what is said, one short timed line per phrase (up to 30 min a call;
      next_start continues). Read around the moments that look good instead of the whole video.
    - link_clip: url, start, end -> downloads only that part (H.264, height 1080) and makes a CapCut project
      from it: cut exactly, ratio ('9:16'), frame fit_blur (whole picture, blurred fill; default) | fit | fill
      (crop to cover), captions (true) word-timed from the video's captions in caption_style ('punchy'),
      project name (default: title + time), folder for the files (default Videos\\CapCut MCP clips). One call
      per clip; then edit it like any project (text hook, motion, sfx)."""
    if action in ("link_info", "link_transcript", "link_clip"):
        from . import links
        if not url:
            raise CapCutError("url is required: the video's link.")
        if action == "link_info":
            return _ok(links.info(url))
        if action == "link_transcript":
            return _ok(links.transcript(url, start, end))
        return _ok(links.clip(url, start, end, project=project, ratio=ratio or "9:16", frame=frame or "fit_blur",
                              captions=True if captions is None else bool(captions), caption_style=caption_style,
                              height=height or 1080, folder=folder))
    if not path:
        raise CapCutError("path is required: the media file's full path.")
    if action == "frames":
        from . import frames as fr
        kw = {k: v for k, v in dict(start=start, end=end, count=count, at=at, threshold=threshold,
                                    width=width).items() if v is not None}
        return _ok(fr.frames(path, **kw))
    if action != "probe":
        raise CapCutError("action must be probe, frames, link_info, link_transcript or link_clip.")
    info = tl.probe(path)
    if info.get("duration") is not None:
        info["duration"] = round(info["duration"], 3)
    return _ok(info)


@mcp.tool()
@_guard
def catalog(action: str = "search", kind: str | None = None, query: str = "", source: str | None = None,
            free_only: bool = False, limit: int = 30, offset: int = 0) -> str:
    """Find CapCut resources by name.
    action: kinds (counts per kind) | search (kind, query, [source 'capcut' (default)|'jianying'|'all', free_only, limit, offset])
    Apply them with visual(...), text(action='animate') or audio(action='voice').
    kinds: transition, filter, effect, body_effect, intro, outro, combo, text_intro, text_outro, text_loop,
    font, mask, voice_filter, voice_character, speech_to_song, audio_scene, tone.
    'pro': true items need CapCut Pro at export. 'jianying' items are from the Chinese edition (unverified)."""
    if action == "kinds":
        return _ok(cat.counts())
    return _ok(cat.search(kind, query, source, free_only, max(1, min(int(limit), 500)), max(0, int(offset))))


@mcp.tool()
@_guard
def batch(project: str, steps: list[dict]) -> str:
    """Run many edits on one project and save once (one undo point).
    steps: [{"tool": "timeline"|"text"|"visual"|"audio", "action": "...", "args": {...}}, ...] with the same args as those tools.
    If any step fails nothing is saved and the failing step is reported."""
    if not isinstance(steps, list) or not steps:
        raise CapCutError("steps must be a non-empty list of {\"tool\", \"action\", \"args\"} objects.")
    for i, step in enumerate(steps):
        if not isinstance(step, dict) or not isinstance(step.get("args", {}) or {}, dict):
            raise CapCutError(f"Step {i} must be an object like {{\"tool\": \"text\", \"action\": \"add\", "
                              "\"args\": {\"text\": \"Hi\"}}. Nothing was saved.")
        if (step.get("tool"), step.get("action")) not in EDIT_ACTIONS:
            raise CapCutError(f"Step {i}: unknown {step.get('tool')}.{step.get('action')}. Nothing was saved.")
        a = step.get("args") or {}
        if step.get("tool") == "voiceover":
            raise CapCutError(f"Step {i}: voiceover can't run inside a batch (it has to make audio first). Call "
                              "voiceover(action='add') on its own. Nothing was saved.")
        if step.get("tool") == "captions" and ("path" in a or "source" in a or
                                               (step.get("action") == "add" and "clip" in a and
                                                a.get("words") is None and not a.get("srt"))):
            raise CapCutError(f"Step {i}: captions in a batch need words=[...] or srt=<file> (plus clip= to place "
                              "them on a clip). Transcribe first with captions(action='transcribe'), or call "
                              "captions(action='add') on its own. Nothing was saved.")
    proj = Project.open(project)
    with proj.edit_lock():
        proj.ensure_writable()
        content = proj.load()
        results = []
        for i, step in enumerate(steps):
            tool, action, args = step.get("tool"), step.get("action"), dict(step.get("args") or {})
            try:
                if tool == "captions" and action == "add" and args.get("clip"):
                    args["source"] = cap.source_of(content, args.pop("clip"))
                results.append(_call(EDIT_ACTIONS[(tool, action)], content, args))
            except (CapCutError, ValueError, TypeError) as e:
                raise CapCutError(f"Step {i} ({tool}.{action}) failed: {e}. Nothing was saved.")
        saved = proj.save(content, reason=f"batch of {len(steps)}")
    return _ok({"steps": results, **saved})


@mcp.tool()
@_guard
def app(action: str = "status", project: str | None = None, folder: str | None = None, file: str | None = None,
        frames: int = 4) -> str:
    """CapCut app state and exports. The MCP never clicks or types in CapCut: you open projects and press Export.
    action:
    - status: is CapCut installed/running, which project is open (edits need it closed: Menu > Back to home page)
    - exports: project, [folder] -> export files found, newest first
    - check_export: project, [folder or file, frames (preview images, 0-12)] -> length, size, codecs and audio checked
      against the project, plus a preview image path showing evenly spaced frames"""
    if action == "exports":
        if not project:
            raise CapCutError("project is required.")
        hits = exports.find(project, folder)
        return _ok({"project": project, "folders": [str(d) for d in exports.export_dirs(folder)],
                    "exports": [{"file": str(p), "size_mb": round(p.stat().st_size / 1e6, 1),
                                 "exported": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))}
                                for p in hits[:10]]})
    if action == "check_export":
        if not project:
            raise CapCutError("project is required.")
        return _ok(exports.check(project, folder, file, frames))
    if action != "status":
        raise CapCutError("action must be status, exports or check_export.")
    import subprocess
    running = False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True,
                             text=True, timeout=10, creationflags=config.NO_WINDOW).stdout
        running = "CapCut.exe" in out
    except Exception:
        pass
    open_projects = [p.name for p in list_projects() if (p / ".locked").exists()]
    exe = config.capcut_exe()
    return _ok({"capcut_installed": bool(exe), "running": running,
                "open_project": open_projects[0] if open_projects else None,
                "drafts_folder": str(config.drafts_root()), "ffprobe": bool(config.find_tool("ffprobe"))})


def main():
    mcp.run()


if __name__ == "__main__":
    main()
