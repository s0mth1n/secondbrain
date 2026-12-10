#!/usr/bin/env python3
"""
execution/store.py
Safe shared write path for a secondbrain vault used by several agent
harnesses at once (Antigravity, Codex, Hermes, ... over MCP or CLI).

Why this exists: Markdown+Git is the canonical storage, but plain file
writes give no safety when two harness processes write at the same time.
This module is the single write path and adds three guarantees on top of
the Markdown store:

1. SERIALIZED WRITES - an exclusive fcntl lock (.secondbrain/write.lock)
   around every read-modify-write cycle. Works for local processes (stdio
   MCP servers, CLI); it is not a network lock and does not coordinate
   across machines (git remains the cross-machine story).
2. REVISION CHECKS (compare-and-swap) - every note has a revision: the
   short sha256 of its bytes. Updates must present the revision they read;
   a stale revision fails with WriteConflict carrying the current revision,
   so a second writer never silently overwrites the first. Reads are
   unlocked; only writes serialize.
3. PROVENANCE LOG - every write appends to a `revisions` table in the
   vault's SQLite sidecar with actor, source, operation, hash and time.
   The table survives index rebuilds (rebuild only drops vault/edges/
   nodes), same as the access_log table. It is metadata, not canonical
   content: deleting it loses history, never notes.

Writes are atomic (temp file + os.replace). Capture runs a duplicate check
(dedup.py): an existing note with the same normalized title or wiki_key is
a hard stop unless force=True; similar-content notes are returned as
advisory candidates. If the search index is missing it is rebuilt before
the check, with a filesystem scan as fallback - a missing index never
silently skips the duplicate check.

This module NEVER commits to git. Recording memory and committing history
are separate decisions; commit yourself (or use the legacy sb learn path,
whose documented auto-commit predates this module).

LOCK SCOPE: the write lock coordinates processes on ONE machine only. It
does nothing across machines - syncing a vault between machines with git
has no automatic conflict safety beyond git itself.

The OKF scaffold mirrors execution/new-note.sh; unlike that script it does
not update INDEX.md tables or project capsule YAML (navigational conveniences;
search and validation do not depend on them).

CLI:
  store.py capture <type> <slug> [--title T] [--body B] [--tags a,b] [--force]
                   [--actor A] [--source S]
  store.py update <path> --expected-revision H [--body B | --body-file F | --append T]
                   [--actor A] [--source S]
  store.py rev <path>
  store.py log [<path>] [--limit N]
"""

import argparse
import contextlib
import datetime
import fcntl
import errno
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(_script_dir))
import dedup  # noqa: E402  (local sibling module)

_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"


def vault_root(vault: str = None) -> str:
    return str(Path(vault or os.environ.get("SECOND_BRAIN_DIR") or _default_vault).resolve())


def index_dir(vault: str) -> str:
    return os.path.join(vault, ".secondbrain")


def db_path(vault: str) -> str:
    return os.path.join(index_dir(vault), "vault.fts5.db")


LOCK_NAME = "write.lock"

OKF_TYPES = {
    "decision": ("brain/decisions", "DecisionRecord", True),
    "lesson": ("brain/lessons", "LessonRecord", True),
    "note": ("brain/notes", "Concept", False),
    "reference": ("brain/references", "Reference", False),
    "idea": ("brain/ideas", "IdeaRecord", True),
}

REVISIONS_DDL = """
CREATE TABLE IF NOT EXISTS revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    revision TEXT NOT NULL,
    op TEXT NOT NULL,
    actor TEXT,
    source TEXT,
    ts REAL NOT NULL
)
"""


class WriteConflict(Exception):
    """Expected revision did not match the note on disk."""

    def __init__(self, path: str, current_revision: str):
        self.path = path
        self.current_revision = current_revision
        super().__init__(
            f"conflict: {path} is at revision {current_revision}; "
            "re-read the note and retry with the current revision"
        )


class DuplicateError(Exception):
    """A hard duplicate exists (same normalized title or destination)."""

    def __init__(self, candidates: list):
        self.candidates = candidates
        paths = ", ".join(c["path"] for c in candidates)
        super().__init__(
            f"duplicate: a note with this title already exists ({paths}); "
            "update the existing note, choose another title, or retry with force"
        )


def note_revision(abs_path: str) -> str:
    """Short content hash identifying one exact state of a note."""
    return hashlib.sha256(Path(abs_path).read_bytes()).hexdigest()[:16]


@contextlib.contextmanager
def write_lock(vault: str):
    """Exclusive cross-process write lock for this vault."""
    os.makedirs(index_dir(vault), exist_ok=True)
    fd = os.open(os.path.join(index_dir(vault), LOCK_NAME), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def ensure_revisions_table(conn: sqlite3.Connection):
    conn.execute(REVISIONS_DDL)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_revisions_path_ts ON revisions(path, ts)")
    conn.commit()


def log_revision(vault: str, rel_path: str, revision: str, op: str,
                 actor: str, source: str):
    try:
        conn = sqlite3.connect(db_path(vault))
        try:
            ensure_revisions_table(conn)
            conn.execute(
                "INSERT INTO revisions(path, revision, op, actor, source, ts) "
                "VALUES (?,?,?,?,?,?)",
                (rel_path, revision, op, actor or "", source or "",
                 datetime.datetime.now(datetime.timezone.utc).timestamp()),
            )
            conn.commit()
            return True
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        print(f"warning: revision log write failed: {exc}", file=sys.stderr)
        return False


def _validate_slug(slug: str):
    """Same guards as new-note.sh: single safe filename token."""
    if not slug:
        raise ValueError("slug is empty")
    if re.search(r"\s", slug):
        raise ValueError(f"slug contains whitespace: {slug[:120]!r}")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", slug):
        raise ValueError(
            f"slug is not a safe filename token: {slug[:120]!r} "
            "(allowed: letters, digits, dot, underscore, hyphen)")
    if ".." in slug:
        raise ValueError("slug contains '..'")
    if len(slug) > 120:
        raise ValueError(f"slug is {len(slug)} chars (max 120)")


def _resolve_inside(vault: str, rel_path: str) -> str:
    """Resolve a vault-relative path, refusing escapes. Must be Markdown."""
    if os.path.isabs(rel_path) or ".." in Path(rel_path).parts:
        raise ValueError(f"path escapes the vault: {rel_path!r}")
    if not rel_path.endswith(".md"):
        raise ValueError(f"not a Markdown note path: {rel_path!r}")
    abs_path = os.path.realpath(os.path.join(vault, rel_path))
    vault_real = os.path.realpath(vault)
    if os.path.commonpath((vault_real, abs_path)) != vault_real:
        raise ValueError(f"path escapes the vault: {rel_path!r}")
    return abs_path


def _atomic_write(abs_path: str, text: str):
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(abs_path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, abs_path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _run_indexer(vault: str, *args, timeout=120) -> bool:
    try:
        proc = subprocess.run(
            [sys.executable, str(_script_dir / "indexer.py"), *args],
            env={**os.environ, "SECOND_BRAIN_DIR": vault},
            capture_output=True, text=True, check=False, timeout=timeout)
        if proc.returncode != 0:
            print(f"warning: indexer {' '.join(args)} failed: "
                  f"{proc.stderr.strip()[:300]}", file=sys.stderr)
            return False
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"warning: indexer {' '.join(args)} skipped: {exc}", file=sys.stderr)
        return False


def _fts_upsert(vault: str, abs_path: str):
    """Index a written note; fall back to a full rebuild if upsert fails."""
    if _run_indexer(vault, "--upsert", abs_path, timeout=60):
        return True
    return _run_indexer(vault, "--rebuild", vault)


def _write_outcome(history_ok, retrieval_ok):
    # A completed indexer operation does not prove this exact revision remains
    # indexed after concurrent writers. Unknown helper returns are not success.
    def state(value, completed):
        return completed if value is True else ('failed' if value is False else 'unverified')
    return {"canonical": "written", "revision_log": state(history_ok, "recorded"),
            "retrieval": state(retrieval_ok, "operation_completed")}


def _ensure_index(vault: str) -> bool:
    """Build the search index when missing, so dedup never silently no-ops."""
    if os.path.isfile(db_path(vault)):
        return True
    return _run_indexer(vault, "--rebuild", vault)


def _validate_capture_metadata(title, tags):
    """Accept only values unchanged by existing YAML and line parsers.

    Do not silently escape values: current indexer/dedup do not decode YAML
    string escapes. Keep the scaffold and accepted on-disk shapes unchanged.
    """
    if not isinstance(title, str):
        raise ValueError('title must be a string')
    if not isinstance(tags, (list, tuple)) or any(not isinstance(tag, str) for tag in tags):
        raise ValueError('tags must be a list or tuple of strings')
    for field, values in (('title', [title]), ('tag', tags)):
        for value in values:
            if any(ord(c) < 32 or ord(c) == 127 or c in '\u0085\u2028\u2029' for c in value):
                raise ValueError(field + ' must not contain line breaks or control characters')
    try:
        import yaml
    except ImportError as exc:
        raise ValueError('capture metadata validation requires project dependency PyYAML') from exc
    fragment = 'title: "' + title + '"\ntags:\n' + ''.join('  - ' + tag + '\n' for tag in tags)
    try:
        parsed = yaml.safe_load(fragment)
    except yaml.YAMLError as exc:
        raise ValueError('title or tags cannot be represented by the current metadata format') from exc
    if not isinstance(parsed, dict) or parsed.get('title') != title or parsed.get('tags') != list(tags):
        raise ValueError('title or tags change value in the current YAML metadata format')
    # Match the unchanged effective-title and block-tag line parsers too.
    effective_title = ('"' + title + '"').strip().strip("\"'")
    if effective_title != title:
        raise ValueError('title changes value in the current title parser')
    for tag in tags:
        effective_tag = ('- ' + tag).strip().lstrip('- ').strip("\"'")
        if not effective_tag or effective_tag.startswith('#') or effective_tag != tag:
            raise ValueError('tag changes value in the current tag parser')


def _scaffold(okf_type: str, title: str, slug: str, body: str, tags: list,
              date: str, stale: str) -> str:
    """OKF v0.2 note template, mirroring new-note.sh (no project matching)."""
    tag_lines = "\n".join(f"  - {t}" for t in tags)
    return f"""---
type: {okf_type}
title: "{title}"
generated:
  by: agent
  at: {date}T00:00:00Z
# new captures record findings; verification stays explicit via the sb verify
# workflow and is not implied by creating a note.
verified: []
stale_after: {stale}T00:00:00Z
wiki_key: {slug}
truth_state: current
links: []
tags:
{tag_lines}
---

# {title}

## Context

## Key Information
{body}

## Related Knowledge
- **Vault Index**: [[INDEX]]
"""


def create_note(vault: str, note_type: str, slug: str, title: str = "",
                body: str = "", tags: list = None, force: bool = False,
                actor: str = "", source: str = "") -> dict:
    """Create a note under the write lock, with dedup and provenance."""
    vault = vault_root(vault)
    key = note_type.lower()
    if key not in OKF_TYPES:
        raise ValueError(f"unknown type: {note_type} "
                         f"(use: {', '.join(OKF_TYPES)})")
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", slug or "")
    _validate_slug(slug)
    directory, okf_type, dated = OKF_TYPES[key]
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    filename = f"{today}-{slug}.md" if dated else f"{slug}.md"
    rel_path = f"{directory}/{filename}"
    if not isinstance(title, str):
        raise ValueError("title must be a string")
    if not title:
        title = slug.replace("-", " ").title()
    if tags is None:
        tags = []
    if not isinstance(tags, (list, tuple)):
        raise ValueError("tags must be a list or tuple of strings")
    tags = list(tags)
    if any(not isinstance(tag, str) for tag in tags):
        raise ValueError("tags must contain only strings")
    if key not in [t.lower() for t in tags]:
        tags.insert(0, key)
    _validate_capture_metadata(title, tags)

    # Index-backed similarity is advisory. Canonical hard checks below run
    # under the write lock even if this derived index is stale or missing.
    _ensure_index(vault)
    duplicates = dedup.find_duplicates(
        title, body, db_path=db_path(vault), vault=vault)
    dest = _resolve_inside(vault, rel_path)
    with write_lock(vault):
        # The index is derived and may lag another writer's completed file
        # write (upserts run after this lock). Recheck hard identity against
        # canonical files while serialized, never against stale FTS rows.
        duplicates["hard"] = dedup._fs_title_scan(
            vault, dedup.normalize_title(title))
        # Same stems collide on wikilinks even across dated filenames.
        stems = {slug.lower(), filename[:-3].lower()}
        hard_paths = {c["path"] for c in duplicates["hard"]}
        for root, dirs, files in os.walk(vault):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '.venv']
            for existing in files:
                if not existing.endswith('.md'):
                    continue
                existing_stem = existing[:-3].lower()
                if existing_stem in stems or re.sub(
                        r"^\d{4}-\d{2}-\d{2}-", "", existing_stem) in stems:
                    rel = os.path.relpath(os.path.join(root, existing), vault)
                    if rel != rel_path and rel not in hard_paths:
                        duplicates["hard"].append(
                            {"path": rel, "title": title, "reason": "same-slug"})
                        hard_paths.add(rel)
        if duplicates["hard"] and not force:
            raise DuplicateError(duplicates["hard"])
        if os.path.exists(dest):
            raise DuplicateError(
                [{"path": rel_path, "title": title, "reason": "same-slug"}])
        stale = (datetime.datetime.now(datetime.timezone.utc)
                 + datetime.timedelta(days=90)).strftime("%Y-%m-%d")
        _atomic_write(dest, _scaffold(okf_type, title, slug, body, tags,
                                      today, stale))
        revision = note_revision(dest)
        history_ok = log_revision(vault, rel_path, revision, "create", actor, source)
    retrieval_ok = _fts_upsert(vault, dest)
    return {"path": rel_path, "revision": revision,
            "duplicates": duplicates["similar"],
            "write_outcome": _write_outcome(history_ok, retrieval_ok)}


def update_note(vault: str, rel_path: str, expected_revision: str,
                content: str = None, append: str = None,
                actor: str = "", source: str = "") -> dict:
    """Compare-and-swap update of an existing note under the write lock."""
    vault = vault_root(vault)
    if (content is None) == (append is None):
        raise ValueError("pass exactly one of content= or append=")
    dest = _resolve_inside(vault, rel_path)
    with write_lock(vault):
        if not os.path.isfile(dest):
            raise FileNotFoundError(f"no such note: {rel_path}")
        current = note_revision(dest)
        if not expected_revision:
            raise ValueError("expected_revision is required (use `sb rev <path>`); "
                             "an empty value would bypass the compare-and-swap check")
        if expected_revision != current:
            raise WriteConflict(rel_path, current)
        old_text = Path(dest).read_text(encoding="utf-8")
        if append is not None:
            stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
            who = f" ({actor})" if actor else ""
            new_text = (old_text.rstrip()
                        + f"\n\n### {stamp} update{who}\n{append.strip()}\n")
        else:
            new_text = content.rstrip() + "\n"
        _atomic_write(dest, new_text)
        revision = note_revision(dest)
        history_ok = log_revision(vault, rel_path, revision, "update", actor, source)
    retrieval_ok = _fts_upsert(vault, dest)
    return {"path": rel_path, "revision": revision,
            "write_outcome": _write_outcome(history_ok, retrieval_ok)}


def revision_history(vault: str, rel_path: str = None, limit: int = 20) -> list:
    vault = vault_root(vault)
    if not os.path.isfile(db_path(vault)):
        return []
    conn = sqlite3.connect(Path(db_path(vault)).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        ensure_readonly = "SELECT name FROM sqlite_master WHERE name='revisions'"
        if not conn.execute(ensure_readonly).fetchone():
            return []
        if rel_path:
            rows = conn.execute(
                "SELECT path, revision, op, actor, source, ts FROM revisions "
                "WHERE path=? ORDER BY ts DESC LIMIT ?", (rel_path, limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT path, revision, op, actor, source, ts FROM revisions "
                "ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [
            {"path": r[0], "revision": r[1], "op": r[2], "actor": r[3],
             "source": r[4],
             "ts": datetime.datetime.fromtimestamp(
                 r[5], datetime.timezone.utc).isoformat()}
            for r in rows
        ]
    finally:
        conn.close()


class ReadUnverifiedError(ValueError):
    """A lookup source could not be read as one regular-file snapshot."""


class _FiniteIdentityReader(io.RawIOBase):
    """Borrow an fd, reading no bytes beyond its observed initial extent."""
    def __init__(self, fd, size):
        super().__init__()
        self.fd = fd
        self.remaining = size

    def readable(self):
        return True

    def readinto(self, buffer):
        if self.remaining <= 0:
            return 0
        data = os.read(self.fd, min(len(buffer), self.remaining))
        buffer[:len(data)] = data
        self.remaining -= len(data)
        return len(data)


def _opening_identity_head(stream):
    """Verify finite-stream framing, retaining the legacy 2048-char head."""
    head = ''
    offset = 0
    blank = True
    prefix = ''
    tail_ok = True
    first = True
    while True:
        piece = stream.readline(4096)
        eof = not piece
        if piece:
            head += piece[:max(0,2048-len(head))]
            offset += len(piece)
            content = piece[:-1] if piece.endswith('\n') else piece
            if first:
                first=False
                if content.startswith('\ufeff'): content=content[1:]
            blank = blank and not content.strip(' \t')
            need=3-len(prefix);prefix+=content[:need]
            tail_ok=tail_ok and not content[need:].strip(' \t')
        if eof or piece.endswith('\n'):
            if prefix=='---' and tail_ok:
                opening_end=offset
                break
            if not blank or eof:return None
            blank=True;prefix='';tail_ok=True
    line_start=offset
    prefix='';tail_ok=True
    # Complete internal lines are checked by the regular-expression engine.
    # Only an unfinished physical line carries bounded state between chunks.
    fence=re.compile(r'^---[ \t]*(?=\n)',re.MULTILINE)
    while True:
        piece=stream.read(4096)
        if not piece:
            return head[opening_end:line_start] if prefix=='---' and tail_ok else None
        head+=piece[:max(0,2048-len(head))]
        lf=piece.find('\n')
        first_part=piece if lf<0 else piece[:lf]
        need=3-len(prefix);prefix+=first_part[:need]
        tail_ok=tail_ok and not first_part[need:].strip(' \t')
        if lf<0:
            offset+=len(piece)
            continue
        if prefix=='---' and tail_ok:return head[opening_end:line_start]
        start=lf+1
        match=fence.search(piece,start)
        if match:return head[opening_end:offset+match.start()]
        last=piece.rfind('\n')+1
        remainder=piece[last:]
        line_start=offset+last
        prefix=remainder[:3]
        tail_ok=not remainder[3:].strip(' \t')
        offset+=len(piece)

def _read_identity_head(vault, rel_path):
    path = _resolve_inside(vault, rel_path)
    fd = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, 'O_NOFOLLOW', 0))
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ReadUnverifiedError(f"read unverified for {rel_path!r}: not a regular file")
        with io.TextIOWrapper(io.BufferedReader(_FiniteIdentityReader(fd, before.st_size)),
                              encoding='utf-8', errors='replace') as stream:
            result = _opening_identity_head(stream)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ReadUnverifiedError(f"read unverified for {rel_path!r}: file changed during read")
        return result
    except OSError as exc:
        raise ReadUnverifiedError(f"read unverified for {rel_path!r}: {exc}") from exc
    finally:
        if fd is not None:
            os.close(fd)


def _read_regular_note(vault, rel_path, limit=-1):
    path = _resolve_inside(vault, rel_path)
    fd = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, 'O_NOFOLLOW', 0))
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ReadUnverifiedError(f"read unverified for {rel_path!r}: not a regular file")
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(limit)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ReadUnverifiedError(f"read unverified for {rel_path!r}: file changed during read")
        return data
    except OSError as exc:
        raise ReadUnverifiedError(f"read unverified for {rel_path!r}: {exc}") from exc
    finally:
        if fd is not None:
            os.close(fd)


def read_note(vault: str, path_or_key: str) -> dict:
    """Read an exact vault-relative path or one unambiguous title/slug/wiki_key.

    Alias collisions fail closed with matching paths instead of selecting the
    first filesystem entry. An existing explicit path always wins.
    """
    vault = vault_root(vault)
    rel = path_or_key.strip()
    candidate = rel if rel.endswith(".md") and os.path.lexists(
        os.path.join(vault, rel)) else None
    if candidate is None:
        # Scan frontmatter/stems directly: no index dependency for reads.
        wanted = rel.lower()
        matches = set()
        def scan_error(exc):
            raise ReadUnverifiedError(
                f"read unverified for {exc.filename!r}: could not scan directory: {exc}") from exc
        for root, dirs, files in os.walk(vault, onerror=scan_error):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '.venv']
            for existing in files:
                if not existing.endswith('.md'):
                    continue
                stem = existing[:-3].lower()
                stripped = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem)
                path = os.path.join(root, existing)
                if os.path.islink(path):
                    # A known dangling, looping or outside link cannot supply
                    # a readable contained note identity. This exclusion is
                    # not permission to skip unreadable eligible regular files.
                    try:
                        resolved = Path(path).resolve(strict=True)
                    except (FileNotFoundError, RuntimeError):
                        continue
                    except OSError as exc:
                        if exc.errno == errno.ELOOP:
                            continue
                        raise ReadUnverifiedError(f"read unverified for {path!r}: {exc}") from exc
                    if not resolved.is_relative_to(Path(vault).resolve()):
                        continue
                if wanted in (stem, stripped):
                    matches.add(os.path.relpath(path, vault))
                    continue
                # Failure cannot silently remove a possible competing alias.
                fm = _read_identity_head(vault, os.path.relpath(path, vault))
                if fm is None:
                    continue
                # Wiki keys retain first-top-level-field precedence. Do not
                # truncate at inner quotes or consume the following line.
                wiki = None
                title = None
                for line in fm.split("\n"):
                    if line.startswith("wiki_key:") and wiki is None:
                        wiki = line.split(":", 1)[1].strip().strip("\"'")
                for line in fm.split("\n"):
                    if line.startswith("title:"):
                        title = line.split(":", 1)[1].strip().strip("\"'")
                if ((wiki and wiki.lower() == wanted)
                        or (title is not None and title.lower() == wanted)):
                    matches.add(os.path.relpath(path, vault))
        if len(matches) > 1:
            raise ValueError(
                f"ambiguous note for {path_or_key!r}: " + ", ".join(sorted(matches))
                + "; use an exact vault-relative path")
        candidate = next(iter(matches), None)
    if candidate is None:
        raise FileNotFoundError(f"no note found for: {path_or_key!r}")
    # Hash and decode the same byte snapshot. Reopening the path for content
    # after hashing could pair a prior revision with a concurrent writer's text.
    data = _read_regular_note(vault, candidate)
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8") as text:
        content = text.read()  # Preserve read_text's universal-newline behavior.
    return {"path": candidate,
            "revision": hashlib.sha256(data).hexdigest()[:16],
            "content": content}


def main():
    parser = argparse.ArgumentParser(description="Safe shared write path for secondbrain.")
    parser.add_argument("--vault", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    cap = sub.add_parser("capture", help="Create a note with dedup + provenance")
    cap.add_argument("type")
    cap.add_argument("slug")
    cap.add_argument("--title", default="")
    cap.add_argument("--body", default="")
    cap.add_argument("--tags", default="")
    cap.add_argument("--force", action="store_true")
    cap.add_argument("--actor", default=os.environ.get("SB_ACTOR", ""))
    cap.add_argument("--source", default="cli")

    upd = sub.add_parser("update", help="CAS update of an existing note")
    upd.add_argument("path")
    upd.add_argument("--expected-revision", default="")
    upd.add_argument("--body", default=None)
    upd.add_argument("--body-file", default=None)
    upd.add_argument("--append", default=None)
    upd.add_argument("--actor", default=os.environ.get("SB_ACTOR", ""))
    upd.add_argument("--source", default="cli")

    rev = sub.add_parser("rev", help="Print a note's current revision")
    rev.add_argument("path")

    log = sub.add_parser("log", help="Show the revision/provenance log")
    log.add_argument("path", nargs="?", default=None)
    log.add_argument("--limit", type=int, default=20)

    args = parser.parse_args()
    vault = vault_root(args.vault)

    try:
        if args.cmd == "capture":
            tags = [t.strip() for t in args.tags.split(",") if t.strip()]
            out = create_note(vault, args.type, args.slug, args.title,
                              args.body, tags, args.force, args.actor, args.source)
        elif args.cmd == "update":
            content = args.body
            if args.body_file:
                content = Path(args.body_file).read_text(encoding="utf-8")
            out = update_note(vault, args.path, args.expected_revision,
                              content=content, append=args.append,
                              actor=args.actor, source=args.source)
        elif args.cmd == "rev":
            out = {"path": args.path,
                   "revision": note_revision(_resolve_inside(vault, args.path))}
        else:
            out = revision_history(vault, args.path, args.limit)
    except (WriteConflict, DuplicateError, ValueError, FileNotFoundError) as exc:
        payload = {"error": str(exc)}
        if isinstance(exc, WriteConflict):
            payload["current_revision"] = exc.current_revision
        if isinstance(exc, DuplicateError):
            payload["candidates"] = exc.candidates
        print(json.dumps(payload, indent=2))
        sys.exit(1)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
