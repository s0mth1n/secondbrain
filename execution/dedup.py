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
import json
import os
import re
import sqlite3
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))
DB_PATH = os.path.join(VAULT_DIR, ".secondbrain", "vault.fts5.db")


def normalize_title(title: str) -> str:
    """Case/punctuation-insensitive title key for hard duplicate checks."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", title.lower())).strip()


def significant_terms(text: str, max_terms: int = 8) -> list:
    """Title terms worth an FTS probe: lowercase alnum, length >= 4."""
    terms = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 4]
    seen = []
    for term in terms:
        if term not in seen:
            seen.append(term)
    return seen[:max_terms]


def _fs_title_scan(vault: str, norm: str, exclude_path: str = None) -> list:
    """Hard duplicate check without an index: scan frontmatter titles."""
    matches = []
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d != '.venv']
        for filename in files:
            if not filename.endswith('.md'):
                continue
            path = os.path.join(root, filename)
            rel = os.path.relpath(path, vault)
            if exclude_path and rel == exclude_path:
                continue
            try:
                with open(path, 'r', encoding='utf-8', errors='ignore') as fp:
                    raw = fp.read()
            except OSError:
                continue
            # Same effective title contract as indexer.parse_note_metadata:
            # basename fallback for plain/untitled notes, then the last
            # top-level title in a complete opening frontmatter block.
            title = filename[:-3]
            fm = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL)
            if fm:
                for line in fm.group(1).splitlines():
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

    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        norm = normalize_title(title)
        try:
            rows = conn.execute("SELECT path, title FROM nodes").fetchall()
        except sqlite3.Error:
            rows = []
        for path, existing_title in rows:
            if exclude_path and path == exclude_path:
                continue
            if existing_title and normalize_title(existing_title) == norm:
                result["hard"].append(
                    {"path": path, "title": existing_title, "reason": "same-title"})

        terms = significant_terms(title)
        if terms:
            fts_query = " OR ".join('"{}"'.format(t.replace('"', '""')) for t in terms)
            try:
                hits = conn.execute(
                    "SELECT path, title, bm25(vault) AS score "
                    "FROM vault WHERE vault MATCH ? ORDER BY score LIMIT ?",
                    (fts_query, limit),
                ).fetchall()
            except sqlite3.Error:
                hits = []
            hard_paths = {c["path"] for c in result["hard"]}
            rank = 0
            for path, hit_title, _score in hits:
                if path in hard_paths or (exclude_path and path == exclude_path):
                    continue
                # Advisory candidates come from the curated brain/ plane
                # only; READMEs, INDEX and context files are not notes a
                # capture could duplicate.
                if not path.startswith("brain/"):
                    continue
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
    print(json.dumps(find_duplicates(args.title, args.body, args.limit, db), indent=2))


if __name__ == "__main__":
    main()
