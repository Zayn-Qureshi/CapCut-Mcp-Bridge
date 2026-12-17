# Clipping: short clips from a long video or livestream

Tips, not rules.

- **Cheap first:** `media link_info` gives chapters and the most-replayed moments for a few hundred tokens. Read
  the transcript only around the moments that look promising (`link_transcript` with start/end, a few minutes
  each), not the whole stream. A 30-minute chunk is about 7-8k tokens; a 3-hour stream read in full is 40k+.
- **Most-replayed is a hint, not a verdict:** peaks at the very start or end often only mean viewers began there or
  skipped to the end (marked `maybe`). Peaks span about 1% of the video each (about 2 minutes on a 3-hour
  stream): read the lines inside to find the exact seconds.
- **What makes a clip:** one moment that works with no context: a reveal, a reaction, a joke and its payoff, a
  strong claim, a story with an end. 20-60 s for Shorts/Reels/TikTok. Start on the line or action that grabs (cut
  the setup chatter before it); end right after the payoff or laugh, not on the next topic.
- **Cut the transcript, not the clock:** start a little before the first word of the hook (0.2-0.5 s) and end
  after the last word lands (0.5-1 s), so nothing is clipped mid-word.
- **Framing a landscape stream for 9:16:** `fit_blur` (default) keeps the whole picture with a blurred fill:
  safe for gameplay plus facecam or two people side by side. `fill` crops the sides to fill the screen: best when
  one person is centred. After `fill`, look at `media frames` of the downloaded part and move the picture
  (timeline set x, or motion) if a face is cut off.
- **Captions:** link_clip uses the video's own captions (automatic ones mishear names and slang). Read them and
  fix with `text replace`; for better timing, remove them and transcribe the part with `captions add`.
- **Make it a clip, not a cut-out:** a hook title for the first 1-2 s, a zoom on the reaction, a sound effect on
  the reveal, and an ending that loops or lands. See the captions, text, motion and sound guides.
- **Rights:** only clip videos the user owns or has permission to clip (many streamers allow clippers with
  credit; check their rules). Credit the source in the post if their rules ask for it.
