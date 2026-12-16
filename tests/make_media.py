"""Make the small test media the phase tests use (research/testmedia), with ffmpeg, when they are missing.

    python tests/make_media.py

clipA.mp4: 6 s, clipB.mp4: 5 s (1920x1080, 30 fps, H.264 with mono AAC), voiceover.wav: 6.1 s mono 24 kHz.
The files are generated, so the repository carries no media and CI needs only ffmpeg.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "research" / "testmedia"
sys.path.insert(0, str(ROOT))
from capcut_mcp import config  # noqa: E402


def make(ff: str, name: str, args: list[str]) -> None:
    dest = OUT / name
    if dest.exists():
        print(f"{name}: already there")
        return
    subprocess.run([ff, "-hide_banner", "-v", "error", "-y", *args, str(dest)], check=True)
    print(f"{name}: made")


def main() -> int:
    ff = config.find_tool("ffmpeg")
    if not ff:
        print("ffmpeg is needed (winget install Gyan.FFmpeg)")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    video = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-ac", "1", "-ar", "44100", "-shortest"]
    make(ff, "clipA.mp4", ["-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=6", "-f", "lavfi",
                           "-i", "sine=frequency=440:sample_rate=44100:duration=6", *video])
    make(ff, "clipB.mp4", ["-f", "lavfi", "-i", "smptebars=s=1920x1080:r=30:d=5", "-f", "lavfi",
                           "-i", "sine=frequency=660:sample_rate=44100:duration=5", *video])
    make(ff, "voiceover.wav", ["-f", "lavfi", "-i", "sine=frequency=220:sample_rate=24000:duration=6.1",
                               "-ac", "1", "-c:a", "pcm_s16le"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
