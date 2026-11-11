"""execution/frontmatter.py — shared YAML frontmatter split/join for vault tools.

WHY THIS MODULE EXISTS
----------------------
Two independent rewrite tools (migrate-edges.py, fix-edge-targets.py) each
hand-rolled `text[3:end]` frontmatter slicing. Both got it wrong the same way:
`text[3]` is the NEWLINE that follows the opening `---`, so slicing from
index 3 injects a blank line after the fence, and returning only the
post-fence body drops the closing `---` entirely. The first incident
truncated the closing fence from 117 notes.

Every rewriter in this vault must use these helpers and must call
`verify_roundtrip()` before writing.

GUARANTEE
---------
`split()` + `join()` is byte-exact: join(*split(text)) == text for any text
with a well-formed frontmatter block. `verify_roundtrip()` asserts it, so a
rewriter can never silently corrupt a note.
"""

from __future__ import annotations

import re
from pathlib import Path

FENCE = "---"


def fence_count(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip() == FENCE)


def has_frontmatter(text: str) -> bool:
    return text.startswith(FENCE)


def split(text: str) -> tuple[list[str], str] | None:
    """Split into (frontmatter_lines, tail) where `tail` starts at the CLOSING fence.

    The closing fence and everything after it are retained verbatim in `tail`,
    so a rewrite can never drop the terminator.
    """
    if not text.startswith(FENCE):
        return None
    end = text.find("\n" + FENCE, 3)
    if end == -1:
        return None
    body = text[3:end]
    if body.startswith("\n"):  # consume the newline after the opening fence
        body = body[1:]
    return body.split("\n"), text[end + 1 :]


def join(fm: list[str], tail: str) -> str:
    """Inverse of split(). Byte-exact when `fm`/`tail` are unmodified."""
    return FENCE + "\n" + "\n".join(fm) + "\n" + tail


def verify_roundtrip(text: str) -> None:
    """Assert that split()+join() reproduces `text` byte-for-byte."""
    parts = split(text)
    if parts is None:
        raise ValueError("no frontmatter to round-trip")
    fm, tail = parts
    if join(fm, tail) != text:
        raise ValueError("frontmatter round-trip is not byte-identical")


def generated_date(fm: list[str]) -> str | None:
    """Return the `generated.at` date (YYYY-MM-DD) from frontmatter lines."""
    for i, line in enumerate(fm):
        if re.match(r"^generated:\s*$", line):
            for follow in fm[i + 1 : i + 6]:
                m = re.match(r"^\s+at:\s*(\d{4}-\d{2}-\d{2})", follow)
                if m:
                    return m.group(1)
    return None


def read(path: Path) -> tuple[list[str], str] | None:
    return split(path.read_text(encoding="utf-8"))
