# Captions and on-screen words

Tips, not rules.

- **Short chunks read faster:** 1-3 words per caption for punchy social edits, up to one short line (about
  5-7 words) for calmer content.
- **Reading speed:** keep below roughly 17-20 characters per second; give each caption at least ~0.6 s, and a
  full line 1.5 s or more.
- **Sync to speech:** start a caption just as (or a frame before) its first word, using word timings from a
  transcript (e.g. faster-whisper with word_timestamps).
- **Style that reads on any background:** bold sans-serif, white or a bright brand colour, with a dark
  outline/shadow or a semi-transparent box; place in the lower third but clear of platform UI on vertical video.
- **Emphasis:** highlight only key words (a colour or scale pop), not every line, or nothing stands out.
- **Consistency:** one style for all captions; vary only the emphasis.
- **Accessibility:** captions help viewers watching without sound; keep them accurate to what is said.
- With the CapCut MCP: the captions tool transcribes (or takes your words/.srt), chunks and syncs them, with
  presets (punchy, clean, minimal, bold_yellow) you can override. By hand: text add (size ~10-14 for punchy
  captions, y around -0.6 to -0.8), a short intro animation (Pop Up ~0.1-0.15 s), on their own text track.
- Check names and jargon after transcribing (captions transcribe returns the words; fix them and
  pass them back with words=... and the same clip=, which places them where that clip plays).
