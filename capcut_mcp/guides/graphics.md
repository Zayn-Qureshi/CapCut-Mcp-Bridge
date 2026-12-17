# Graphics: titles, lower thirds, charts and overlays made outside CapCut

Tips, not rules.

- **When to make one:** CapCut's own text, stickers and effects cover most titles. Make a graphic outside when
  the video needs something exact: an animated chart from real numbers, a branded lower third, a code or UI
  callout, a map, a kinetic-type line that has to match a brand.
- **Overlay or full frame:** an overlay (lower third, callout, logo bug) needs a see-through background; a full
  frame (title card, chart scene) can be a normal video.
- **Making one with HyperFrames** (github.com/heygen-com/hyperframes, Apache-2.0; HTML rendered to video, needs
  Node.js 22+ and FFmpeg; if the AI app has its /hyperframes skill, it covers the craft):
  - Full-frame card: render normally, `npx hyperframes render --output title.mp4`.
  - Overlay: keep the page background transparent, then `npx hyperframes render --format mov --output
    lower-third.mov` (ProRes 4444 with alpha). WebM (`--format webm`) also carries alpha for the web.
  - Match the project: same width and height as the CapCut project, same fps, and the graphic's length set to
    the moment it covers.
- **Putting it in CapCut with the MCP:** timeline add with the file and start. A file with transparency
  (has_alpha, from media probe) goes on its own track above the footage automatically. Check it in CapCut: if a
  see-through file shows a black box there, render it again as MOV (ProRes 4444), or use a PNG for a still overlay.
- **Keep it readable:** on screen long enough to read twice (about 1 s per 3-4 words plus a beat), inside the
  safe area, clear of captions (captions low, lower thirds a little higher or on the other side).
- **Movement:** ease in and out (no linear slides), 0.2-0.5 s in, hold, 0.2-0.4 s out; one idea per graphic.
- **Consistency:** one font family and two or three colours across every graphic in a video.

Sound for graphics: a soft whoosh or click as a graphic lands helps it feel intended. With the MCP:
audio action='sfx' text='a soft whoosh' at=<the second it lands> (needs the optional earshot add-on).
