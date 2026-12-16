# Sound: voice, music, effects, loudness

Tips, not rules.

- **Sound carries half the experience.** Silence works when chosen; accidental silence feels broken.
- **Voice first:** level it, cut breaths/clicks at the edges, and keep it clear of the music.
- **Music under speech:** roughly -22 to -28 dB relative to the voice (or duck it under voiceover with volume
  keyframes). Cut music on phrase ends or downbeats; end on a resolved note rather than mid-phrase.
- **Sound effects** when something visible moves or appears (a whoosh on a fast move, a click on a click).
  Fewer and well placed beats many.
- **Loudness targets people use:** about -14 LUFS for YouTube/social, -16 LUFS for some podcasts; true peak
  under -1 dB.
- **Voiceover scripts:** write for the ear: short sentences, but avoid so many full stops that a text-to-speech
  voice keeps pausing; one line per shot, sized to the shot's length.
- **One line per shot** reads naturally: write each line for its shot's length (about 2.5 words per second),
  and let it end a little before the cut. With the CapCut MCP: voiceover add lines=[{text, at: 'v0:2', fit: true}]
  fits each line to its clip (speeds long lines up to 1.3x, never drags short ones) and says when a line is too long; captions=true captions it with
  the script's own spelling.
- With the CapCut MCP: audio add via timeline, audio fade, audio keyframe for ducking, timeline set volume.
