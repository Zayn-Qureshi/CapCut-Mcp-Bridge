# Recipes with the CapCut MCP

Ways to do common edits with these tools. Use, adapt or ignore.

- **Speed ramp:** add the same source as 3 clips (normal, 3-8x, normal) back to back.
- **Punch-in on a moment:** timeline split at the moment, then motion hold (scale 1.15) on the second half.
- **Zoom to a point and back:** motion push_in (focus=[x,y], to_scale 1.6, end 0.6), then motion pull_out
  (start later in the clip).
- **Start close, then reveal:** motion hold (scale 1.7, focus, end 1.0) + motion pull_out (start 1.0).
- **Photo slideshow:** images on the main track + motion ken_burns on each, Mix transitions between a few.
- **Edit like earlier videos:** style learn name='my reels' projects=[...] (or videos=[...]), then style show to
  read the pacing, motion and type it found, and captions style='my reels' to copy the caption look.
- **Voiceover from a script:** voiceover add lines=[{'text': ..., 'at': 'v0:0', 'fit': true}, ...] captions=true:
  one line per shot, paced to fit, levelled, captioned. voiceover voices lists the voices.
- **Captions from a voiceover:** captions add clip='a0:0' (transcribes, chunks, syncs, styles). To fix words
  first: captions transcribe clip=..., correct the text, then captions add words=[...] with the same clip=.
- **Ducking music under voice:** audio keyframe on the music clip: 1.0 before the voice, ~0.25 during, back up after.
- **Framed screen recording:** pre-compose the window, background and shadow into a new video with ffmpeg,
  then edit that video (never overwrite the original).
- **Reuse a CapCut-only effect:** learn start -> apply it once in CapCut -> learn finish -> visual apply.
- **Many edits at once:** batch (one undo point, nothing saved if any step fails).
