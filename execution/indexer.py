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
import io
import hashlib
import importlib.util
import json
import re
from urllib.parse import unquote_to_bytes
import sqlite3
import stat
import sys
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


class IndexReadError(OSError):
    """An eligible note could not be read; never successful partial indexing."""


def read_index_text(path: str, limit: int) -> str:
    """Nonblocking regular-leaf read, preserving existing text semantics.

    In-vault symlinks remain supported by the caller's containment check.
    This is not a parent-path or concurrent symlink-retarget sandbox.
    """
    fd = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError('Index source is not a regular file')
        with os.fdopen(fd, 'r', encoding='utf-8', errors='replace', closefd=False) as stream:
            return stream.read(limit)
    except OSError as exc:
        raise IndexReadError(f'{path}: {exc}') from exc
    finally:
        if fd is not None:
            os.close(fd)


class AmbiguousTargetError(IndexReadError):
    """An indexed link cannot be bound to one canonical note safely."""


class SlugMap(dict):
    """Dict-compatible unique aliases plus complete collision evidence."""
    def __init__(self):
        super().__init__()
        self.candidates = {}
        self.canonical_paths = set()

    def add(self, key, path):
        paths = self.candidates.setdefault(key, set())
        paths.add(path)
        if len(paths) == 1:
            self[key] = path
        else:
            self.pop(key, None)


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

def build_slug_map(vault: str) -> Dict[str, str]:
    """Map unique aliases; retain collisions rather than last-writer binding."""
    slug_map = SlugMap()
    for abs_path in iter_indexed_markdown_files(vault):
        rel = os.path.relpath(abs_path, vault)
        slug_map.canonical_paths.add(rel)
        stem = os.path.basename(abs_path)[:-3]
        filename = os.path.basename(abs_path)
        keys = {stem, filename, rel}
        if rel.endswith('.md'):
            keys.add(rel[:-3])
        fd = None
        try:
            fd = os.open(abs_path, os.O_RDONLY | os.O_NONBLOCK)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise OSError('Index source is not a regular file')
            with io.TextIOWrapper(io.BufferedReader(_FiniteIdentityReader(fd, before.st_size)),
                                  encoding='utf-8', errors='replace') as stream:
                metadata = _opening_identity_head(stream)
            after = os.fstat(fd)
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise OSError('Alias source changed during finite identity read')
        except OSError as exc:
            raise IndexReadError(f'{abs_path}: {exc}') from exc
        finally:
            if fd is not None:
                os.close(fd)
        if metadata is not None:
            for line in metadata.split("\n"):
                if line.startswith("wiki_key:"):
                    key = line.split(":", 1)[1].strip().strip("\"'")
                    if key:
                        keys.add(key)
                    break
        for key in keys:
            slug_map.add(key, rel)
            slug_map.add(key.lower(), rel)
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

    if isinstance(slug_map, SlugMap):
        # An actual path outranks aliases, including wiki_key collisions.
        for exact in (clean, clean if clean.endswith('.md') else clean + '.md'):
            if exact in slug_map.canonical_paths:
                return exact

    clean_no_ext = clean[:-3] if clean.endswith('.md') else clean
    base_stem = os.path.basename(clean_no_ext)

    candidates = (
        (clean, clean.lower(), clean_no_ext, clean_no_ext.lower(), clean + ".md")
        if "/" in clean or "\\" in clean
        else (clean, clean.lower(), clean_no_ext, clean_no_ext.lower(), base_stem, base_stem.lower(), clean + ".md")
    )
    for candidate in candidates:
        if isinstance(slug_map, SlugMap):
            matches = slug_map.candidates.get(candidate, set())
            if len(matches) > 1:
                raise AmbiguousTargetError(
                    f"Ambiguous link {target!r}: {', '.join(sorted(matches))}. Use an exact canonical path; index refresh refused.")
        if candidate in slug_map:
            return slug_map[candidate]

    return clean


def is_graph_edge_target(target: str, slug_map: Dict[str, str]) -> bool:
    """Return whether a target resolves to a canonical Markdown graph node."""
    target = target.strip()
    if not target or "..." in target:
        return False
    paths = slug_map.canonical_paths if isinstance(slug_map, SlugMap) else set(slug_map.values())
    return resolve_canonical_target(target, slug_map) in paths


def strip_fenced_code(text: str) -> str:
    """Remove Markdown fenced-code blocks before extracting body links."""
    kept = []
    in_fence = False
    fence_char = ""
    fence_length = 0

    lines = text.split("\n")
    for position, line in enumerate(lines):
        if position < len(lines) - 1:
            line += "\n"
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


def _tag_tokens(value, split_commas=True, reject_unmatched_closing=False):
    """Split common flow/scalar syntax without splitting quoted commas/comments.

    Returns None for malformed quotes or unsupported nested YAML, rather than
    interpreting fragments as tags. This is not a general YAML loader.
    """
    parts = []
    token = []
    quote = None
    nesting = []
    i = 0
    while i < len(value):
        char = value[i]
        if quote:
            token.append(char)
            if quote == '"' and char == '\\':
                i += 1
                if i >= len(value):
                    return None
                token.append(value[i])
            elif char == quote:
                if quote == "'" and i + 1 < len(value) and value[i + 1] == "'":
                    i += 1
                    token.append(value[i])
                else:
                    quote = None
        elif char in ("'", '"') and (not ''.join(token).strip() or
                (nesting and ''.join(token).rstrip()[-1:] in ('[', '{', ',', ':'))):
            quote = char
            token.append(char)
        elif char == '#' and (i == 0 or value[i - 1].isspace()):
            break
        elif char in '[{':
            nesting.append(char)
            token.append(char)
        elif char in ']}' and nesting:
            if (nesting[-1], char) not in (('[', ']'), ('{', '}')):
                return None
            nesting.pop()
            token.append(char)
        elif char in ']}' and reject_unmatched_closing:
            return None
        elif char == ',' and split_commas and not nesting:
            parts.append(''.join(token).strip())
            token = []
        else:
            token.append(char)
        i += 1
    if quote or nesting:
        return None
    parts.append(''.join(token).strip())
    return parts


def _tag_scalar(value):
    value = value.strip()
    if not value:
        return None
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, str) else None
        except ValueError:
            return None
    if value.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", value):
            return None
        return value[1:-1].replace("''", "'")
    if value.startswith(('&', '*', '!', '|', '>', '[', '{', ']', '}')) or ': ' in value:
        return None
    return value


def parse_tags(frontmatter):
    """Bounded top-level field grammar, not general YAML semantics."""
    tags = []
    in_tags = False
    for line in frontmatter.split("\n"):
        if line.startswith('tags:'):
            raw = line.split(':', 1)[1].strip()
            if raw.startswith('['):
                # Find the closing bracket outside quotes by tokenizing the
                # whole value. Trailing comment is removed by the scanner.
                whole = _tag_tokens(raw, split_commas=False, reject_unmatched_closing=True)
                value = whole[0] if whole and len(whole) == 1 else ""
                tokens = _tag_tokens(value[1:-1]) if value.endswith(']') else None
                if tokens is not None:
                    values = [_tag_scalar(item) for item in tokens if item]
                    tags.extend(item for item in values if item is not None)
                in_tags = False
            else:
                tokens = _tag_tokens(raw, split_commas=False)
                value = _tag_scalar(tokens[0]) if tokens and len(tokens) == 1 else None
                if value is not None:
                    tags.append(value)
                in_tags = not raw or raw.startswith('#')
            continue
        if not in_tags or not line.strip() or line.lstrip().startswith('#'):
            continue
        if re.match(r'^\s*-\s+', line):
            tokens = _tag_tokens(re.sub(r'^\s*-\s+', '', line).strip(), split_commas=False)
            value = _tag_scalar(tokens[0]) if tokens and len(tokens) == 1 else None
            if value is not None:
                tags.append(value)
        else:
            in_tags = False
    return tags



def body_wiki_targets(text):
    """Match the existing bounded wiki grammar without retrying open prefixes."""
    start = 0
    # No part of the wiki grammar crosses a closing bracket. A closing run
    # offers at most one match, ending at its first two brackets.
    for closing in re.finditer(r"\]+", text):
        if closing.end() - closing.start() >= 2:
            segment = text[start:closing.start()]
            opening = segment.find("[[")
            while opening >= 0:
                first = opening + 2
                if first < len(segment) and segment[first] not in "#|":
                    match = re.match(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]", segment[opening:] + "]]")
                    if match:
                        yield match.group(1)
                    # A syntactically valid first target can only fail when
                    # its sole separator is a final empty alias. Later opens
                    # cannot repair that suffix, so do not retry prefixes.
                    break
                opening = segment.find("[[", opening + 1)
        start = closing.end()


def _indexed_truth_state(value):
    """Recognize outside comments on known simple states, retaining legacy fallback."""
    match = re.fullmatch(
        r"[ \t]*(?:(active|current|superseded|deprecated)|"
        r"([\"'])(active|current|superseded|deprecated)\2)[ \t]+#[^\n]*", value, re.IGNORECASE | re.ASCII)
    if match:
        return (match.group(1) or match.group(3)).lower()
    return value.strip().strip("\"'").lower()


def parse_note_metadata(raw: str, rel_path: str, slug_map: Optional[Dict[str, str]] = None, *, ambiguities: Optional[List[dict]] = None) -> Tuple[str, str, str, str, str, List[str], List[dict]]:
    """
    Extracts title, note_type, truth_state, stale_after, plane, tags, and links.
    Guarantees no hex colors, SVG codes, or headings are parsed as tags.

    Optional ``ambiguities`` is a plain list receiving records with code,
    path, and one-based physical source line. Existing contents are retained.
    Other collector types are ignored; no callbacks or output are used.
    Records flag bounded same-column child/sibling ambiguity, not all YAML
    ambiguity. Legacy links and the seven-element return are unchanged.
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
        tags_set.update(parse_tags(fm))
        in_links = False
        cur_link = {}
        child_indent = None

        # Only physical LF lines delimit fields; scalar separators are data.
        for source_line, line in enumerate(fm.split("\n"), start=2):
            line_s = line.strip()
            if not line_s or line_s.startswith("#"):
                continue

            # Top-level keys
            if line.startswith("title:"):
                title = line.split(":", 1)[1].strip().strip("\"'")
                in_links = False
            elif line.startswith("type:"):
                note_type = line.split(":", 1)[1].strip().strip("\"'")
                in_links = False
            elif line.startswith("truth_state:"):
                truth_state = _indexed_truth_state(line.split(":", 1)[1])
                in_links = False
            elif line.startswith("stale_after:"):
                stale_after = line.split(":", 1)[1].strip().strip("\"'")
                in_links = False
            elif line.startswith("tags:"):
                in_links = False
            elif line.startswith("links:"):
                if cur_link.get("target"):
                    links.append(cur_link)
                cur_link = {}
                child_indent = None
                in_links = True
            elif line and not line.startswith(" ") and not line.startswith("\t") and not line.startswith("-"):
                # Another top-level key encountered
                in_links = False

            # Inside links block
            if in_links:
                if line.startswith("links:"):
                    continue
                indent = len(line) - len(line.lstrip(" \t"))
                if child_indent is not None:
                    if indent > child_indent:
                        continue
                    if (indent == child_indent and line_s.startswith("-")
                            and type(ambiguities) is list):
                        ambiguities.append({"code": "ambiguous-link-boundary",
                                            "path": rel_path, "line": source_line})
                    child_indent = None
                # Explicit unknown child containers establish a boundary;
                # loose sibling/field alignment alone keeps legacy behavior.
                item_prefix = re.match(r"^-[ \t]+", line_s)
                container_text = line_s[item_prefix.end():] if item_prefix else line_s
                container = re.fullmatch(r"(?:[^\W\d][\w .-]*|\"[^\"]+\"|'[^']+'):[ \t]*(?:[|>](?:[1-9][+-]?|[+-][1-9]?)?[ \t]*)?(?:#[^\n]*)?", container_text)
                key = container_text.split(":", 1)[0]
                if container and key not in ("target", "rel", "source", "source_id", "valid_from", "confidence"):
                    if item_prefix:
                        if cur_link.get("target"):
                            links.append(cur_link)
                        cur_link = {}
                    child_indent = indent + (item_prefix.end() if item_prefix else 0)
                    continue
                if line_s.startswith("-"):
                    if cur_link.get("target"):
                        links.append(cur_link)
                    cur_link = {}
                    val = line_s[2:].strip().strip("\"'")
                    if val.startswith("[[") and val.endswith("]]"):
                        links.append({"target": val[2:-2], "rel": "related_to"})
                    elif val.startswith("target:"):
                        cur_link["target"] = val.split(":", 1)[1].strip().strip("\"'")
                    elif val.startswith("rel:"):
                        cur_link["rel"] = val.split(":", 1)[1].strip().strip("\"'")
                    elif val.startswith("source:") or val.startswith("source_id:"):
                        cur_link["source"] = val.split(":", 1)[1].strip().strip("\"'")
                    elif val.startswith("valid_from:"):
                        cur_link["valid_from"] = val.split(":", 1)[1].strip().strip("\"'")
                    elif val.startswith("confidence:"):
                        try:
                            cur_link["confidence"] = float(val.split(":", 1)[1].strip())
                        except ValueError:
                            cur_link["confidence"] = None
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
    for wl in body_wiki_targets(clean_body):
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
    if slug_map or isinstance(slug_map, SlugMap):
        for link in links:
            target = link.get("target", "")
            try:
                if not is_graph_edge_target(target, slug_map):
                    continue
                link["target"] = resolve_canonical_target(target, slug_map)
            except AmbiguousTargetError as exc:
                raise AmbiguousTargetError(f"{rel_path}: {exc}") from exc
            canonical_links.append(link)
        links = canonical_links

    # Generated catalog URLs preserve unusual filenames without raw line
    # separators. Decode only this bounded catalog row form, and require an
    # exact known canonical path; never reinterpret it as a wiki alias.
    if (rel_path == "BOOT_INDEX.md" and isinstance(slug_map, SlugMap)
            and "<!-- Deterministically generated by execution/compile-index.py. Do not edit manually. -->" in raw):
        for encoded in re.findall(r"^- \[(?:\\.|[^\\\]\n])*\]\((brain/[^()\s]+)\): ", clean_body, re.MULTILINE):
            try:
                decoded = unquote_to_bytes(encoded).decode("utf-8")
            except UnicodeError:
                continue
            if decoded in slug_map.canonical_paths:
                links.append({"target": decoded, "rel": "wikilink"})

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


_startup_scope_reader = None


def _materialized_startup_scope(raw):
    # Share the exact startup grammar, without importing an unrelated module
    # called context from the caller's working directory or sys.path.
    global _startup_scope_reader
    try:
        import yaml
    except ImportError:
        return None  # Do not freeze dependency absence as an empty scope.
    if _startup_scope_reader is None:
        if not (_script_dir / 'context.py').is_file():
            return None  # Standalone indexer deployment: legacy reader fallback.
        spec = importlib.util.spec_from_file_location(
            '_index_startup_context', _script_dir / 'context.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _startup_scope_reader = module._indexed_startup_scope
    return _startup_scope_reader(raw)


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
    conn.execute("""CREATE TABLE IF NOT EXISTS startup_scopes (
        path TEXT PRIMARY KEY, content_sha256 TEXT NOT NULL,
        parser_version INTEGER NOT NULL, scope TEXT NOT NULL)""")
    _migrate_edges_schema(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_path);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_path);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_plane ON nodes(plane);")


def normalize_note_relpath(path: str, vault_path: str) -> Optional[str]:
    """Canonical vault-relative form of a user-supplied note path, or None
    when it is not a safe indexed in-vault path.

    Accepts absolute in-vault paths, canonical relative paths, and equivalent
    forms such as './brain/notes/a.md' or 'brain/notes/../notes/a.md' so the
    SQL path equality used by delete/upsert matches the canonical rows
    written by rebuild. Lexical only: the file need not exist.
    """
    vault_path = os.path.abspath(vault_path)
    if os.path.isabs(path):
        try:
            real = os.path.realpath(path)
            vault_real = os.path.realpath(vault_path)
            if os.path.commonpath((real, vault_real)) != vault_real:
                return None
            rel = os.path.relpath(real, vault_real)
        except ValueError:
            return None
    else:
        rel = os.path.normpath(path)
    if os.path.isabs(rel) or rel in (".", "..") or rel.startswith(".." + os.sep):
        return None
    rel = rel.replace(os.sep, "/")
    if not is_indexed_relpath(rel):
        return None
    return rel


def delete_note(conn: sqlite3.Connection, rel_path: str):
    conn.execute("DELETE FROM startup_scopes WHERE path = ?", (rel_path,))
    conn.execute("DELETE FROM vault WHERE path = ?", (rel_path,))
    conn.execute("DELETE FROM edges WHERE source_path = ? OR target_path = ?", (rel_path, rel_path))
    conn.execute("DELETE FROM nodes WHERE path = ?", (rel_path,))


def _stat_signature(filepath: str) -> Tuple[int, int, int, float]:
    """Identity tuple for one exact state of a note file.

    st_ino changes on os.replace (store's atomic write), st_mtime_ns/st_size
    catch in-place rewrites; st_mtime preserves the stored mtime semantics.
    """
    try:
        st = os.stat(filepath)
    except OSError as exc:
        raise IndexReadError(f'{filepath}: {exc}') from exc
    return (st.st_ino, st.st_mtime_ns, st.st_size, st.st_mtime)


class _StaleSnapshot(Exception):
    """The note file changed between the read snapshot and the index write."""


class StaleSnapshotError(RuntimeError):
    """The note file changed through every verified upsert attempt.

    Surfaced to callers instead of silently skipping: an incremental CLI
    upsert exits nonzero so callers (store._fts_upsert) can fall back to a
    rebuild, and a rebuild aborts and rolls back, preserving the prior
    index, rather than reporting success over partial tables. Plain
    filesystem edits have no owning writer whose upsert lands last, so a
    skip cannot be treated as success.
    """


# Attempts to land one note's index rows on a coherent file snapshot before
# leaving the write to the newest concurrent writer's own upsert.
_UPSERT_SNAPSHOT_ATTEMPTS = 4


def upsert_note(conn: sqlite3.Connection, filepath: str, vault_path: str, slug_map: Optional[Dict[str, str]] = None, *, prepared_scopes=None):
    """Note-local primitive. Caller owns global alias invalidation/refresh.

    Does not update other sources when alias topology changes. Public CLI
    --upsert uses a vault-wide transactional rebuild instead.
    """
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
    if not is_indexed_relpath(rel_path):
        return

    # The file read/parse must commit the same file state it observed, or an
    # older in-flight upsert overwrites a newer committed index row: a
    # concurrent store.update_note writes the new file and commits its own
    # upsert, then this stale reader's SQL would land on top of it. Parse
    # outside any transaction (callers may hold their own), then serialize
    # against other index writers with BEGIN IMMEDIATE and re-verify the file
    # identity before writing; on a change, retry on a fresh snapshot.
    for _attempt in range(_UPSERT_SNAPSHOT_ATTEMPTS):
        try:
            before = _stat_signature(filepath)
            raw = read_index_text(filepath, 500_000)
            snapshot = _stat_signature(filepath)
        except OSError as exc:
            raise IndexReadError(f'{filepath}: {exc}') from exc
        if before != snapshot:
            continue  # replaced or rewritten mid-read; retry a clean read

        mtime = snapshot[3]
        title, note_type, truth_state, stale_after, plane, tags_list, links = parse_note_metadata(raw, rel_path, slug_map)
        tags_str = " ".join(tags_list)
        digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        cached = conn.execute(
            'SELECT scope FROM startup_scopes WHERE path=? AND content_sha256=? AND parser_version=2',
            (rel_path, digest)).fetchone() if prepared_scopes is None else None
        if prepared_scopes is not None and digest in prepared_scopes:
            scope = prepared_scopes[digest]
        elif cached is not None and isinstance(cached[0], str):
            scope = cached[0]
        else:
            # Direct upserts prepare before acquiring their own writer lock.
            # A caller-owned transaction (including a post-preflight source
            # change) still needs exact-snapshot parsing here.
            scope = _materialized_startup_scope(raw)

        own_txn = not conn.in_transaction
        if own_txn:
            conn.execute("BEGIN IMMEDIATE")
        try:
            if _stat_signature(filepath) != snapshot:
                raise _StaleSnapshot()
            _upsert_note_rows(conn, rel_path, raw, mtime, title, note_type,
                              truth_state, stale_after, plane, tags_str, links, scope, digest)
            if own_txn:
                conn.commit()
            return
        except _StaleSnapshot:
            if own_txn and conn.in_transaction:
                conn.rollback()
            continue
        except BaseException:
            if own_txn and conn.in_transaction:
                conn.rollback()
            raise
    raise StaleSnapshotError(
        f"note kept changing through {_UPSERT_SNAPSHOT_ATTEMPTS} "
        f"verified-write attempts; refusing to index an unverified "
        f"snapshot: {rel_path}")


def _upsert_note_rows(conn: sqlite3.Connection, rel_path: str, raw: str,
                      mtime: float, title: str, note_type: str,
                      truth_state: str, stale_after: str, plane: str,
                      tags_str: str, links: List[dict], scope, digest):
    """SQL mutation for one verified note snapshot. Caller holds the write
    serialization (BEGIN IMMEDIATE or an enclosing transaction)."""
    # Materialize once per explicit index write, bound to the indexed bytes.
    if scope is None:
        conn.execute("DELETE FROM startup_scopes WHERE path = ?", (rel_path,))
    else:
        conn.execute("INSERT OR REPLACE INTO startup_scopes VALUES (?,?,?,?)",
                     (rel_path, digest, 2, scope))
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


def _prepare_startup_scopes(conn, vault_path):
    """No writer lock: reuse only digest/version-qualified derived values.

    The write pass hashes its own freshly verified raw snapshot before reuse.
    A source change during preparation cannot bind an old scope to new bytes.
    """
    prepared = {}
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='startup_scopes'").fetchone()
    if exists:
        for digest, version, scope in conn.execute(
                "SELECT content_sha256, parser_version, scope FROM startup_scopes"):
            if version == 2 and isinstance(digest, str) and isinstance(scope, str):
                prepared[digest] = scope
    needed = {}
    for path in iter_indexed_markdown_files(vault_path):
        raw = read_index_text(path, 500_000)
        digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        if digest not in needed:
            needed[digest] = (prepared[digest] if digest in prepared
                              else _materialized_startup_scope(raw))
    return needed


def rebuild_index(vault_path: str, db_path: str):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    slug_map = build_slug_map(vault_path)

    # Generous busy timeout: a concurrent incremental upsert/delete holds the
    # SQLite writer lock only for its brief verified-write window, and this
    # rebuild in turn makes concurrent index writers wait rather than fail.
    conn = sqlite3.connect(db_path, timeout=60)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        # Dangling links remain audit data. Set connection options before BEGIN:
        # foreign_keys cannot change inside a transaction.
        conn.execute("PRAGMA foreign_keys = OFF;")
        prepared_scopes = _prepare_startup_scopes(conn, vault_path)
        # Explicit BEGIN includes the schema replacement as well as inserts.
        # Python's connection context alone does not begin a transaction for DDL.
        # Keep unrelated tables (revisions/access_log/custom metadata) in place;
        # replacing the DB file would lose or race their concurrent writes.
        conn.execute("BEGIN IMMEDIATE")
        with conn:
            conn.execute("DROP TABLE IF EXISTS startup_scopes")
            conn.execute("DROP TABLE IF EXISTS vault")
            conn.execute("DROP TABLE IF EXISTS edges")
            conn.execute("DROP TABLE IF EXISTS nodes")
            _init_schema(conn)
            count = 0
            for fpath in iter_indexed_markdown_files(vault_path):
                upsert_note(conn, fpath, vault_path, slug_map, prepared_scopes=prepared_scopes)
                count += 1
            edge_count = conn.execute("SELECT count(*) FROM edges").fetchone()[0]
    finally:
        # close rolls back even a BaseException or interrupted BEGIN/setup path;
        # successful context exit above has already committed.
        conn.close()
    print(f"[OK] Rebuilt FTS5 & Relational Graph: {count} notes, {edge_count} edges (WAL mode).")


def _main():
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
        # Alias topology is global. A new/renamed note or wiki_key change can
        # invalidate edges from unchanged sources, so a note-local SQL upsert
        # cannot truthfully complete this CLI refresh contract.
        rel = normalize_note_relpath(args.upsert, vault)
        if rel is None:
            print("[OK] Upsert ignored: path is outside indexed vault scope; no refresh attempted.")
            return 0
        requested = os.path.abspath(args.upsert if os.path.isabs(args.upsert) else os.path.join(vault, args.upsert))
        read_index_text(requested, 500_000)
        # Preserve legacy migration refusal/evidence before replacing derived
        # graph tables from canonical files. Roll back this validation-only
        # schema pass even on success; rebuild owns the eventual commit.
        guard = sqlite3.connect(db_path, timeout=60) if os.path.isdir(os.path.dirname(db_path)) else None
        if guard is not None:
            try:
                guard.execute("PRAGMA foreign_keys = ON")
                guard.execute("BEGIN IMMEDIATE")
                legacy_keys = {(row[2], row[3], row[4]) for row in guard.execute("PRAGMA foreign_key_list(edges)")}
                needs_migration = legacy_keys != {("nodes", "source_path", "path"), ("nodes", "target_path", "path")}
                _init_schema(guard)
                if needs_migration and guard.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.IntegrityError("Legacy graph migration has unresolved edges; refresh refused")
            finally:
                guard.rollback()
                guard.close()
        try:
            rebuild_index(vault, db_path)
        except StaleSnapshotError as exc:
            print(f"[ERROR] upsert refresh aborted, prior index preserved: {exc}", file=sys.stderr)
            sys.exit(3)
        print(f"[OK] Vault-wide FTS & Graph refresh completed for upsert: {rel}; concurrent filesystem changes remain unverified.")
    elif args.delete:
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=60)
        init_db(conn)
        # See upsert: incremental path tolerates dangling edges; --rebuild
        # is the enforcing path.
        conn.execute("PRAGMA foreign_keys = OFF")
        # Canonicalize equivalent in-vault forms ('./x.md', 'a/../x.md',
        # absolute) to the relative key rebuild wrote; a literal miss used
        # to exit 0 while leaving the removed note searchable.
        rel = normalize_note_relpath(args.delete, vault)
        if rel is None:
            conn.close()
            print(f"[ERROR] not a safe indexed in-vault note path: {args.delete}",
                  file=sys.stderr)
            sys.exit(2)
        with conn:
            delete_note(conn, rel)
        conn.close()
        print(f"[OK] Row-local FTS & Graph delete: {rel}; other alias bindings are NOT refreshed. Run --rebuild after alias changes.")
    else:
        # --rebuild, or the default hygiene rebuild. A note that keeps
        # changing through every verified attempt aborts the rebuild; the
        # transaction rolls back and the prior index stays in place.
        try:
            rebuild_index(vault, db_path)
        except StaleSnapshotError as exc:
            print(f"[ERROR] rebuild aborted, prior index preserved: {exc}",
                  file=sys.stderr)
            sys.exit(3)


def main():
    try:
        return _main()
    except IndexReadError as exc:
        print(f'[ERROR] Index source inspection failed: {exc}', file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
