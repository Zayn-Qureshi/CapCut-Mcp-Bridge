"""Optional editing know-how served by the guide tool. Reference only: nothing here is enforced."""
from __future__ import annotations

from pathlib import Path

from .project import CapCutError

DIR = Path(__file__).parent / "guides"
NOTE = ("Reference tips, not rules. Use what fits this video; your own judgment and the user's request come "
        "first.")


def topics() -> list[dict]:
    out = []
    for p in sorted(DIR.glob("*.md")):
        first = next((l.strip("# ").strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()), "")
        out.append({"topic": p.stem, "about": first})
    return out


def read(topic: str | None) -> dict:
    if not topic:
        return {"note": NOTE, "topics": topics()}
    key = str(topic).strip().lower().replace(" ", "-").replace("_", "-")
    p = DIR / f"{key}.md"
    if not p.exists():
        hits = [t["topic"] for t in topics() if key in t["topic"]]
        if len(hits) == 1:
            p = DIR / f"{hits[0]}.md"
        else:
            raise CapCutError(f"No guide '{topic}'. Topics: {', '.join(t['topic'] for t in topics())}")
    return {"topic": p.stem, "note": NOTE, "text": p.read_text(encoding="utf-8")}
