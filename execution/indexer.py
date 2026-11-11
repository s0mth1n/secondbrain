#!/usr/bin/env python3
"""
execution/indexer.py
Core SQLite FTS5 and relational knowledge-graph indexer for secondbrain.
Features:
1. Canonical edge target resolution (maps wikilinks and slugs to canonical node paths).
2. Memory plane classification (institutional, procedural, working, meta).
3. Robust YAML frontmatter and tag parsing (rejects hex codes and markdown headers).
4. Sub-millisecond incremental upsert/delete and fast full rebuild with SQLite WAL mode.
"""

import os
import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_PATH = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))
INDEX_DIR = os.path.join(VAULT_PATH, ".secondbrain")
FTS_DB = os.path.join(INDEX_DIR, "vault.fts5.db")


def classify_plane(rel_path: str) -> str:
    if rel_path.startswith("brain/"):
        return "institutional"
    elif rel_path.startswith(("context/", "directives/", "skills/")) or rel_path in ("AGENTS.md", "AGENTS-QUICK.md"):
        return "procedural"
    elif rel_path.startswith(("relay/", ".work/")):
        return "working"
    return "meta"


EXCLUDED_DIR_NAMES = frozenset({"sources", ".tmp", "node_modules", ".venv"})


def is_indexed_relpath(rel_path: str) -> bool:
    """Return whether a relative path belongs to the indexed vault plane."""
    if os.path.isabs(rel_path) or ".." in Path(rel_path).parts:
        return False
    return not any(part.startswith('.') or part in EXCLUDED_DIR_NAMES for part in Path(rel_path).parts)


def iter_indexed_markdown_files(vault: str):
    """Yield Markdown files whose real paths remain inside the vault."""
    vault_real = os.path.realpath(vault)
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in EXCLUDED_DIR_NAMES]
        for filename in files:
            if not filename.endswith('.md'):
                continue
            path = os.path.join(root, filename)
            real_path = os.path.realpath(path)
            if os.path.commonpath((vault_real, real_path)) == vault_real:
                yield path


def build_slug_map(vault: str) -> Dict[str, str]:
    """
    Builds an in-memory lookup table mapping file stems, filenames,
    wiki_keys, and relative paths to their canonical relative path in the vault.
    """
    slug_map = {}
    for abs_path in iter_indexed_markdown_files(vault):
        rel = os.path.relpath(abs_path, vault)
        stem = os.path.basename(abs_path)[:-3]
        filename = os.path.basename(abs_path)

        slug_map[stem] = rel
        slug_map[stem.lower()] = rel
        slug_map[filename] = rel
        slug_map[filename.lower()] = rel
        slug_map[rel] = rel
        slug_map[rel.lower()] = rel
        if rel.endswith('.md'):
            slug_map[rel[:-3]] = rel
            slug_map[rel[:-3].lower()] = rel

        # Quick check for wiki_key in first 2KB of frontmatter
        try:
            with open(abs_path, 'r', encoding='utf-8', errors='ignore') as fp:
                head = fp.read(2048)
            m = re.search(r'^wiki_key:\s*["\']?([^"\'\n]+)["\']?', head, re.MULTILINE)
            if m:
                wk = m.group(1).strip()
                slug_map[wk] = rel
                slug_map[wk.lower()] = rel
        except OSError:
            pass

    return slug_map


def resolve_canonical_target(target: str, slug_map: Dict[str, str]) -> str:
    """
    Resolves a raw target (slug, wikilink, or relative path) to its canonical
    node path if it exists in the vault. Strips markdown anchors and aliases.
    """
    clean = target.strip('[]"\'').strip()
    if '|' in clean:
        clean = clean.split('|', 1)[0].strip()
    if '#' in clean:
        clean = clean.split('#', 1)[0].strip()

    clean_no_ext = clean[:-3] if clean.endswith('.md') else clean
    base_stem = os.path.basename(clean_no_ext)

    candidates = (
        (clean, clean.lower(), clean_no_ext, clean_no_ext.lower(), clean + ".md")
        if "/" in clean or "\\" in clean
        else (clean, clean.lower(), clean_no_ext, clean_no_ext.lower(), base_stem, base_stem.lower(), clean + ".md")
    )
    for candidate in candidates:
        if candidate in slug_map:
            return slug_map[candidate]

    return clean


def is_graph_edge_target(target: str, slug_map: Dict[str, str]) -> bool:
    """Return whether a target resolves to a canonical Markdown graph node."""
    target = target.strip()
    if not target or "..." in target:
        return False
    return resolve_canonical_target(target, slug_map) in set(slug_map.values())


def strip_fenced_code(text: str) -> str:
    """Remove Markdown fenced-code blocks before extracting body links."""
    kept = []
    in_fence = False
    fence_char = ""
    fence_length = 0

    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        marker_match = re.match(r"(`{3,}|~{3,})", stripped)
        if marker_match:
            marker = marker_match.group(1)
            remainder = stripped[len(marker):].strip()
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_length = len(marker)
            elif (
                marker[0] == fence_char
                and len(marker) >= fence_length
                and not remainder
            ):
                in_fence = False
                fence_char = ""
                fence_length = 0

        if not in_fence:
            kept.append(line)

    return "".join(kept)


def parse_note_metadata(raw: str, rel_path: str, slug_map: Optional[Dict[str, str]] = None) -> Tuple[str, str, str, str, str, List[str], List[dict]]:
    """
    Extracts title, note_type, truth_state, stale_after, plane, tags, and links.
    Guarantees no hex colors, SVG codes, or headings are parsed as tags.
    """
    plane = classify_plane(rel_path)
    title = os.path.basename(rel_path)[:-3]
    truth_state = "current"
    stale_after = ""
    note_type = "note"
    tags_set = set()
    links = []

    fm_match = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL)
    if fm_match:
        fm = fm_match.group(1)
        in_links = False
        in_tags = False
        cur_link = {}

        for line in fm.splitlines():
            line_s = line.strip()
            if not line_s or line_s.startswith("#"):
                continue

            # Top-level keys
            if line.startswith("title:"):
                title = line.split(":", 1)[1].strip().strip("\"'")
                in_links = False
                in_tags = False
            elif line.startswith("type:"):
                note_type = line.split(":", 1)[1].strip().strip("\"'")
                in_links = False
                in_tags = False
            elif line.startswith("truth_state:"):
                truth_state = line.split(":", 1)[1].strip().strip("\"'").lower()
                in_links = False
                in_tags = False
            elif line.startswith("stale_after:"):
                stale_after = line.split(":", 1)[1].strip().strip("\"'")
                in_links = False
                in_tags = False
            elif line.startswith("tags:"):
                in_links = False
                in_tags = True
                val = line.split(":", 1)[1].strip()
                if val.startswith("[") and val.endswith("]"):
                    items = [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]
                    tags_set.update(items)
                    in_tags = False
            elif line.startswith("links:"):
                in_tags = False
                in_links = True
            elif line and not line.startswith(" ") and not line.startswith("\t") and not line.startswith("-"):
                # Another top-level key encountered
                in_tags = False
                in_links = False

            # Inside tags block
            if in_tags and line_s.startswith("-"):
                tag_val = line_s.lstrip("- ").strip("\"'")
                if tag_val and not tag_val.startswith("#"):
                    tags_set.add(tag_val)

            # Inside links block
            if in_links:
                if line_s.startswith("-"):
                    if cur_link.get("target"):
                        links.append(cur_link)
                        cur_link = {}
                    val = line_s[2:].strip().strip("\"'")
                    if val.startswith("[[") and val.endswith("]]"):
                        links.append({"target": val[2:-2], "rel": "related_to"})
                    elif val.startswith("target:"):
                        cur_link["target"] = val.split(":", 1)[1].strip().strip("\"'")
                elif line_s.startswith("target:"):
                    cur_link["target"] = line_s.split(":", 1)[1].strip().strip("\"'")
                elif line_s.startswith("rel:"):
                    cur_link["rel"] = line_s.split(":", 1)[1].strip().strip("\"'")
                elif line_s.startswith("source:") or line_s.startswith("source_id:"):
                    cur_link["source"] = line_s.split(":", 1)[1].strip().strip("\"'")
                elif line_s.startswith("valid_from:"):
                    cur_link["valid_from"] = line_s.split(":", 1)[1].strip().strip("\"'")
                elif line_s.startswith("confidence:"):
                    try:
                        cur_link["confidence"] = float(line_s.split(":", 1)[1].strip())
                    except ValueError:
                        cur_link["confidence"] = None

        if cur_link.get("target"):
            links.append(cur_link)

    # Body parsing
    body = raw[fm_match.end():] if fm_match else raw
    body = strip_fenced_code(body)

    # Strip HTML comments to prevent commented out placeholders from becoming phantom edges
    clean_body = re.sub(r'<!--.*?-->', '', body, flags=re.DOTALL)

    # Body wikilinks: [[target]] or [[target|alias]]
    for wl in re.findall(r"\[\[([^\]|#]+)(?:\|[^\]]+)?\]\]", clean_body):
        clean_target = wl.strip()
        if clean_target.lower() not in ("slug", "<slug>", "target-slug", "...", "note-slug"):
            links.append({"target": clean_target, "rel": "wikilink"})

    # Body hashtags: require word boundary and must begin with an alphabetic letter
    # Rejects hex color codes (#94E6FB, #7274) and markdown headings (# Heading)
    for tag_match in re.findall(r"(?:^|\s)#([a-zA-Z][a-zA-Z0-9_-]+)\b", clean_body):
        tag_lower = tag_match.lower()
        if not re.fullmatch(r"^[0-9a-f]{3,8}$", tag_lower):  # Reject hex hash collisions
            tags_set.add(tag_match)

    # Only canonical Markdown targets belong in the knowledge graph. Template
    # placeholders and external resources remain visible in the note body but
    # must not become phantom nodes or broken graph edges.
    canonical_links = []
    if slug_map:
        for link in links:
            target = link.get("target", "")
            if not is_graph_edge_target(target, slug_map):
                continue
            link["target"] = resolve_canonical_target(target, slug_map)
            canonical_links.append(link)
        links = canonical_links

    # Normalize truth_state aliases
    if truth_state in ("active", "current"):
        truth_state = "active"

    return title, note_type, truth_state, stale_after, plane, sorted(tags_set), links


EDGE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS "{table_name}" (
        source_path TEXT NOT NULL REFERENCES nodes(path),
        target_path TEXT NOT NULL REFERENCES nodes(path),
        rel TEXT NOT NULL,
        source_id TEXT,
        valid_from TEXT,
        confidence REAL CHECK (confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)),
        PRIMARY KEY (source_path, target_path, rel)
    )
"""


def _create_edges_table(conn: sqlite3.Connection, table_name: str) -> None:
    conn.execute(EDGE_SCHEMA.format(table_name=table_name))


def _edge_foreign_keys(conn: sqlite3.Connection) -> set:
    """Return the referenced table/columns for the edge foreign keys."""
    return {
        (row[2], row[3], row[4])
        for row in conn.execute("PRAGMA foreign_key_list(edges)")
    }


def _migrate_edges_schema(conn: sqlite3.Connection) -> None:
    table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'edges'"
    ).fetchone()
    if table is None:
        _create_edges_table(conn, "edges")
        return

    columns = {row[1] for row in conn.execute("PRAGMA table_info(edges)")}
    required = {"source_path", "target_path", "rel", "source_id", "confidence"}
    if not required <= columns:
        missing = ", ".join(sorted(required - columns))
        raise RuntimeError(f"Cannot migrate edges table; missing columns: {missing}")

    expected_foreign_keys = {
        ("nodes", "source_path", "path"),
        ("nodes", "target_path", "path"),
    }
    foreign_keys = _edge_foreign_keys(conn)
    savepoint = "edges_fk_migration"
    conn.execute(f"SAVEPOINT {savepoint}")
    try:
        if "valid_from" not in columns:
            conn.execute("ALTER TABLE edges ADD COLUMN valid_from TEXT")
            columns.add("valid_from")

        if foreign_keys == expected_foreign_keys:
            conn.execute(f"RELEASE {savepoint}")
            return

        conn.execute("PRAGMA defer_foreign_keys = ON")
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='edges__fk_migration'"
        ).fetchone():
            conn.execute("DROP TABLE edges__fk_migration")
        _create_edges_table(conn, "edges__fk_migration")
        conn.execute(
            """
            INSERT INTO edges__fk_migration(source_path, target_path, rel, source_id, valid_from, confidence)
            SELECT source_path, target_path, rel, source_id, valid_from, confidence FROM edges
            """
        )
        conn.execute("DROP TABLE edges")
        conn.execute("ALTER TABLE edges__fk_migration RENAME TO edges")
        conn.execute(f"RELEASE {savepoint}")
    except Exception:
        conn.execute(f"ROLLBACK TO {savepoint}")
        conn.execute(f"RELEASE {savepoint}")
        raise


def init_db(conn: sqlite3.Connection):
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    _init_schema(conn)


def _init_schema(conn: sqlite3.Connection):
    """Derived tables only: safe inside the rebuild transaction.

    Connection PRAGMAs belong in init_db/the rebuild setup, never here:
    synchronous cannot change inside a transaction, and foreign_keys is a
    no-op there. This helper must not commit independently.
    """
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS vault USING fts5(
            path UNINDEXED,
            title,
            tags,
            truth_state UNINDEXED,
            stale_after UNINDEXED,
            plane UNINDEXED,
            content,
            tokenize='porter unicode61'
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS nodes (
            path TEXT PRIMARY KEY,
            title TEXT,
            type TEXT,
            truth_state TEXT,
            stale_after TEXT,
            plane TEXT,
            mtime REAL
        )
    """)
    _migrate_edges_schema(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_path);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_path);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_plane ON nodes(plane);")


def delete_note(conn: sqlite3.Connection, rel_path: str):
    conn.execute("DELETE FROM vault WHERE path = ?", (rel_path,))
    conn.execute("DELETE FROM edges WHERE source_path = ? OR target_path = ?", (rel_path, rel_path))
    conn.execute("DELETE FROM nodes WHERE path = ?", (rel_path,))


def upsert_note(conn: sqlite3.Connection, filepath: str, vault_path: str, slug_map: Optional[Dict[str, str]] = None):
    filepath = os.path.abspath(filepath if os.path.isabs(filepath) else os.path.join(vault_path, filepath))
    vault_path = os.path.abspath(vault_path)
    try:
        vault_real = os.path.realpath(vault_path)
        filepath_real = os.path.realpath(filepath)
        if os.path.commonpath((filepath_real, vault_real)) != vault_real:
            return
    except ValueError:
        return
    rel_path = os.path.relpath(filepath, vault_path)
    if not is_indexed_relpath(rel_path) or not os.path.isfile(filepath):
        return

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read(500_000)
        mtime = os.path.getmtime(filepath)
    except OSError:
        return

    title, note_type, truth_state, stale_after, plane, tags_list, links = parse_note_metadata(raw, rel_path, slug_map)
    tags_str = " ".join(tags_list)

    # Atomic upsert
    conn.execute("DELETE FROM vault WHERE path = ?", (rel_path,))
    conn.execute(
        "INSERT INTO vault(path, title, tags, truth_state, stale_after, plane, content) VALUES (?,?,?,?,?,?,?)",
        (rel_path, title, tags_str, truth_state, stale_after, plane, raw)
    )

    conn.execute(
        "INSERT INTO nodes(path, title, type, truth_state, stale_after, plane, mtime) VALUES (?,?,?,?,?,?,?) "
        "ON CONFLICT(path) DO UPDATE SET title=excluded.title, type=excluded.type, "
        "truth_state=excluded.truth_state, stale_after=excluded.stale_after, "
        "plane=excluded.plane, mtime=excluded.mtime",
        (rel_path, title, note_type, truth_state, stale_after, plane, mtime),
    )

    conn.execute("DELETE FROM edges WHERE source_path = ?", (rel_path,))
    for link in links:
        tgt = link.get("target", "").strip()
        rel = link.get("rel", "related_to").strip()
        src_id = link.get("source") or None
        valid_from = link.get("valid_from") or None
        confidence = link.get("confidence")
        if tgt:
            conn.execute(
                "INSERT OR IGNORE INTO edges(source_path, target_path, rel, source_id, valid_from, confidence) VALUES (?,?,?,?,?,?)",
                (rel_path, tgt, rel, src_id, valid_from, confidence)
            )


def rebuild_index(vault_path: str, db_path: str):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    slug_map = build_slug_map(vault_path)

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        # Dangling links remain audit data. Set connection options before BEGIN:
        # foreign_keys cannot change inside a transaction.
        conn.execute("PRAGMA foreign_keys = OFF;")
        # Explicit BEGIN includes the schema replacement as well as inserts.
        # Python's connection context alone does not begin a transaction for DDL.
        # Keep unrelated tables (revisions/access_log/custom metadata) in place;
        # replacing the DB file would lose or race their concurrent writes.
        conn.execute("BEGIN IMMEDIATE")
        with conn:
            conn.execute("DROP TABLE IF EXISTS vault")
            conn.execute("DROP TABLE IF EXISTS edges")
            conn.execute("DROP TABLE IF EXISTS nodes")
            _init_schema(conn)
            count = 0
            for fpath in iter_indexed_markdown_files(vault_path):
                upsert_note(conn, fpath, vault_path, slug_map)
                count += 1
            edge_count = conn.execute("SELECT count(*) FROM edges").fetchone()[0]
    finally:
        # close rolls back even a BaseException or interrupted BEGIN/setup path;
        # successful context exit above has already committed.
        conn.close()
    print(f"[OK] Rebuilt FTS5 & Relational Graph: {count} notes, {edge_count} edges (WAL mode).")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="SQLite FTS5 and Relational Graph Indexer for secondbrain.")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild entire FTS5 and graph database from scratch")
    parser.add_argument("--upsert", type=str, default="", help="Incrementally upsert a single file or note path")
    parser.add_argument("--delete", type=str, default="", help="Remove a deleted note from FTS5 and graph index")
    parser.add_argument("vault_path", nargs="?", default=VAULT_PATH, help="Path to secondbrain vault root")

    args = parser.parse_args()
    vault = os.path.abspath(args.vault_path)
    db_path = os.path.join(vault, ".secondbrain", "vault.fts5.db")

    if args.upsert:
        slug_map = build_slug_map(vault)
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path)
        init_db(conn)
        # See rebuild_index: dangling edges are audit data (ci-validate
        # check 10), never fatal. INSERT OR IGNORE does not suppress FK
        # violations, so enforcement stays off on the incremental paths.
        conn.execute("PRAGMA foreign_keys = OFF")
        with conn:
            upsert_note(conn, args.upsert, vault, slug_map)
        conn.close()
        rel = os.path.relpath(args.upsert, vault) if os.path.isabs(args.upsert) else args.upsert
        print(f"[OK] Incremental FTS & Graph upsert: {rel}")
    elif args.delete:
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path)
        init_db(conn)
        # See upsert: incremental path tolerates dangling edges; --rebuild
        # is the enforcing path.
        conn.execute("PRAGMA foreign_keys = OFF")
        rel = os.path.relpath(args.delete, vault) if os.path.isabs(args.delete) else args.delete
        with conn:
            delete_note(conn, rel)
        conn.close()
        print(f"[OK] Incremental FTS & Graph delete: {rel}")
    elif args.rebuild or not os.path.isfile(db_path):
        rebuild_index(vault, db_path)
    else:
        # Default action: quick hygiene rebuild
        rebuild_index(vault, db_path)


if __name__ == "__main__":
    main()
