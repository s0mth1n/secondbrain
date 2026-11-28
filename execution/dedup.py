#!/usr/bin/env python3
"""
execution/dedup.py
Capture-time near-duplicate detection for secondbrain.

Two signals, deliberately separated:

1. HARD duplicates: an existing note whose normalized title (case/punctuation
   insensitive) or wiki_key/slug already exists. Creating a second note with
   the same title makes later retrieval and supersession ambiguous, so the
   write path refuses unless the caller passes force=True.

2. SOFT candidates: FTS5 BM25 matches for the significant title terms. These
   are advisory only - "you may already have a note about this". No score
   threshold is applied because BM25 scores are not comparable across
   vaults; the caller sees the ranked candidates and decides.

When a search index exists it is used read-only. When it is missing (fresh
vault, deleted sidecar), the hard check falls back to a filesystem scan of
frontmatter titles so a missing index never silently bypasses duplicate
detection; the advisory similar-content list is index-only and stays empty
in that case.
"""

import argparse
import sys
import io
import stat
import json
import os
import re
import sqlite3
import unicodedata
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))
DB_PATH = os.path.join(VAULT_DIR, ".secondbrain", "vault.fts5.db")


def normalize_title(title: str) -> str:
    """Case/punctuation-insensitive title key for hard duplicate checks."""
    parts = []
    in_word = False
    for char in unicodedata.normalize("NFC", title.lower()):
        if char.isalnum() or (in_word and unicodedata.category(char).startswith("M")):
            parts.append(char)
            in_word = True
        else:
            parts.append(" ")
            in_word = False
    return " ".join("".join(parts).split())


def significant_terms(text: str, max_terms: int = 8) -> list:
    """Lexical FTS probe terms: lowercase Unicode words, >=4 code points.

    Attached marks stay with their letters; this is not language-aware word
    segmentation, semantic similarity or a confidence/duplicate threshold.
    """
    words, current = [], []
    for char in unicodedata.normalize("NFC", text.lower()) + " ":
        if char.isalnum() or (current and unicodedata.category(char).startswith("M")):
            current.append(char)
        elif current:
            words.append("".join(current))
            current = []
    terms = [word for word in words if len(word) >= 4]
    seen = []
    for term in terms:
        if term not in seen:
            seen.append(term)
    return seen[:max_terms]


def _source_revision(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)

def _read_canonical_title_source(path):
    """Read regular targets without FIFO blocking, preserving legacy links.

    Legacy scans follow file symlinks, including outside targets. Keep that
    audience unchanged; do not start following symlinked directories.
    """
    try:
        original = os.lstat(path)
        resolved = os.path.realpath(path)
        target = os.stat(resolved, follow_symlinks=False)
        if not stat.S_ISREG(target.st_mode):
            raise OSError('not a regular file target')
        fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or _source_revision(before) != _source_revision(target):
                raise OSError('source changed before read')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                data = stream.read()
            if _source_revision(os.fstat(fd)) != _source_revision(before):
                raise OSError('source changed during read')
            if (_source_revision(os.lstat(path)) != _source_revision(original)
                    or os.path.realpath(path) != resolved
                    or _source_revision(os.stat(resolved, follow_symlinks=False)) != _source_revision(before)):
                raise OSError('source path changed during read')
        finally:
            os.close(fd)
        with io.TextIOWrapper(io.BytesIO(data), encoding='utf-8', errors='ignore') as text:
            return text.read()
    except OSError as exc:
        raise ValueError('canonical duplicate check could not read ' + str(path) + ': ' + str(exc)) from exc


def _fs_title_scan(vault: str, norm: str, exclude_path: str = None) -> list:
    """Hard duplicate check without an index: scan frontmatter titles."""
    matches = []
    def scan_error(exc):
        raise ValueError('canonical duplicate check could not scan ' + str(exc.filename) + ': ' + str(exc)) from exc
    for root, dirs, files in os.walk(vault, onerror=scan_error):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d != '.venv']
        for filename in files:
            if not filename.endswith('.md'):
                continue
            path = os.path.join(root, filename)
            rel = os.path.relpath(path, vault)
            if exclude_path and rel == exclude_path:
                continue
            raw = _read_canonical_title_source(path)
            # Same effective title contract as indexer.parse_note_metadata:
            # basename fallback for plain/untitled notes, then the last
            # top-level title in a complete opening frontmatter block.
            title = filename[:-3]
            fm = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL)
            if fm:
                for line in fm.group(1).split("\n"):
                    if line.startswith("title:"):
                        title = line.split(":", 1)[1].strip().strip("\"'")
            if title is not None and normalize_title(title) == norm:
                matches.append({"path": rel, "title": title,
                                "reason": "same-title"})
    return matches


def find_duplicates(title: str, body: str = "", limit: int = 5,
                    db_path: str = None, exclude_path: str = None,
                    vault: str = None) -> dict:
    """
    Return {"hard": [...], "similar": [...]} for a proposed note.

    hard:   [{"path", "title", "reason": "same-title"|"same-slug"}]
    similar: [{"path", "title", "reason": "similar-content", "rank": n}]

    With no index, hard detection falls back to a filesystem scan (requires
    vault=); similar-content candidates need the index and stay empty.
    """
    db_path = db_path or DB_PATH
    result = {"hard": [], "similar": []}
    if not title:
        return result
    if not os.path.isfile(db_path):
        if vault:
            result["hard"] = _fs_title_scan(
                vault, normalize_title(title), exclude_path)
        return result

    try:
        conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    except sqlite3.Error:
        if vault:
            result["hard"] = _fs_title_scan(vault, normalize_title(title), exclude_path)
            return result
        raise
    try:
        # Hard and advisory matches describe one committed index generation.
        conn.execute("BEGIN")
        norm = normalize_title(title)
        try:
            rows = conn.execute("SELECT path, title FROM nodes").fetchall()
        except sqlite3.Error:
            # A derived index without readable node metadata is not evidence
            # of an empty canonical vault. No schema repair or advisory search.
            if vault:
                result["hard"] = _fs_title_scan(vault, norm, exclude_path)
                return result
            raise
        for path, existing_title in rows:
            if exclude_path and path == exclude_path:
                continue
            if existing_title and normalize_title(existing_title) == norm:
                result["hard"].append(
                    {"path": path, "title": existing_title, "reason": "same-title"})

        terms = significant_terms(title)
        if terms:
            fts_query = " OR ".join('"{}"'.format(t.replace('"', '""')) for t in terms)
            hard_paths = {c["path"] for c in result["hard"]}

            def advisory_eligible(path):
                # Apply established path/hard exclusions before the cap.
                # Lifecycle state is deliberately not an advisory filter.
                return (path.startswith("brain/")
                        and path.rsplit("/", 1)[-1].lower() != "readme.md"
                        and path not in hard_paths
                        and path != exclude_path)

            conn.create_function("advisory_eligible", 1, advisory_eligible)
            try:
                hits = conn.execute(
                    "SELECT path, title, bm25(vault) AS score "
                    "FROM vault WHERE vault MATCH ? AND advisory_eligible(path) "
                    "ORDER BY score, path LIMIT ?",
                    (fts_query, limit),
                ).fetchall()
            except sqlite3.Error:
                hits = []
            rank = 0
            for path, hit_title, _score in hits:
                rank += 1
                result["similar"].append(
                    {"path": path, "title": hit_title,
                     "reason": "similar-content", "rank": rank})
    finally:
        conn.close()
    return result


def main():
    parser = argparse.ArgumentParser(description="Capture-time duplicate check (read-only).")
    parser.add_argument("--vault", default=VAULT_DIR)
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", default="")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    db = os.path.join(args.vault, ".secondbrain", "vault.fts5.db")
    try:
        result = find_duplicates(args.title, args.body, args.limit, db, vault=args.vault)
    except (ValueError, OSError, sqlite3.Error) as exc:
        # Keep failed checks distinct from a successful empty duplicate list.
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
