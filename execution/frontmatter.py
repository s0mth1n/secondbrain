"""Lossless, strict LF frontmatter boundaries for note rewrite tools.

Only standalone opening and closing YAML fences are accepted. CRLF input is
refused rather than normalized by a rewrite. The closing fence and body are
kept verbatim in tail. Every writer must verify_roundtrip before a change.
"""
from __future__ import annotations

import re
import os
import stat
from pathlib import Path

FENCE = "---"
_CLOSING = re.compile(r"^---$", re.MULTILINE)


def fence_count(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip() == FENCE)


def has_frontmatter(text: str) -> bool:
    return split(text) is not None


def split(text: str) -> tuple[list[str], str] | None:
    """Return frontmatter lines and an unchanged closing-fence/body tail.

    Delimiters must be exact LF lines. An empty block has zero lines; a
    block containing one blank line has one empty string. This distinction
    makes join an exact inverse even for empty metadata and EOF fences.
    """
    if not text.startswith("---\n"):
        return None
    closing = _CLOSING.search(text, 4)
    if closing is None:
        return None
    block = text[4:closing.start()]
    if "\r" in block:
        return None
    lines = block[:-1].split("\n") if block else []
    return lines, text[closing.start():]


def join(fm: list[str], tail: str) -> str:
    return "---\n" + ("\n".join(fm) + "\n" if fm else "") + tail


def verify_roundtrip(text: str) -> None:
    parts = split(text)
    if parts is None:
        raise ValueError("no supported LF frontmatter to round-trip")
    if join(*parts) != text:
        raise ValueError("frontmatter round-trip is not byte-identical")


def generated_date(fm: list[str]) -> str | None:
    for i, line in enumerate(fm):
        if re.match(r"^generated:\s*$", line):
            for follow in fm[i + 1:i + 6]:
                match = re.match(r"^\s+at:\s*(\d{4}-\d{2}-\d{2})", follow)
                if match:
                    return match.group(1)
    return None


def lookup_metadata(text: str) -> list[str] | None:
    """Read-only metadata view accepts UTF-8 BOM and CRLF fence lines.

    Never pass the normalized view to a writer. Standalone fences are still
    required; lone-CR metadata and incomplete/false fences refuse. Body bytes
    are irrelevant to this view and remain untouched in the original file.
    """
    if text.startswith('\ufeff'):
        text = text[1:]
    view = text.replace('\r\n', '\n')
    parts = split(view)
    if parts is not None:
        return parts[0]
    first = view.split('\n', 1)[0]
    if re.fullmatch(r'-{4,}[ \t]*', first):
        return None
    if view.startswith('---'):
        raise ValueError('Unsupported lookup frontmatter framing')
    return None


def source_bytes(path: Path) -> bytes:
    """Bounded leaf-type open, not parent-traversal or concurrent-swap safety."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError('Repair source is not a regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            return stream.read()
    finally:
        os.close(fd)


def read_for_repair(path: Path, raw: bytes | None = None) -> tuple[list[str], str] | None:
    """Classify supported metadata, ordinary Markdown, or unsafe input.

    Four-or-more-dash standalone horizontal rules are ordinary Markdown.
    A leading exact three-dash line remains ambiguous without valid metadata
    framing, so refuse it. BOM metadata and decoding errors also refuse rather
    than silently disappearing from the repair report.
    """
    if raw is None:
        raw = source_bytes(path)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("Invalid UTF-8") from None
    if text.startswith("\ufeff") and text[1:].startswith("---"):
        raise ValueError("Unsupported BOM-prefixed frontmatter framing")
    parts = split(text)
    if parts is not None:
        return parts
    first_line = text.split("\n", 1)[0].rstrip("\r")
    if re.fullmatch(r"-{4,}[ \t]*", first_line):
        return None
    if text.startswith("---"):
        raise ValueError("Unsupported frontmatter framing")
    return None


def read(path: Path) -> tuple[list[str], str] | None:
    # Path.read_text uses universal-newline conversion, which would erase
    # evidence of unsupported CRLF frontmatter before a writer sees it.
    with path.open(encoding="utf-8", newline="") as stream:
        return split(stream.read())
