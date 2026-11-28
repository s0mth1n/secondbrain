#!/usr/bin/env python3
"""
execution/suggest-links.py
Automated Knowledge Graph Link Suggester & Edge Connector for secondbrain.
Uses SQLite FTS5 BM25 ranked search and tag intersection to discover
latent semantic relationships, recommend controlled OKF predicates,
and optionally auto-wire bidirectional edges into notes.

Usage:
  suggest-links.py <slug_or_path> [--top-k 5] [--auto-wire] [--dry-run]
  suggest-links.py --all [--min-links 2] [--auto-wire]
"""

import sys
import os
import re
import sqlite3
import argparse
import datetime
import unicodedata
from typing import List, Dict, Set, Optional
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault)
INDEX_DIR = os.path.join(VAULT_DIR, ".secondbrain")
FTS_DB = os.path.join(INDEX_DIR, "vault.fts5.db")


def find_note_path(vault: str, query: str) -> Optional[str]:
    """Resolves a slug, filename, or partial path to absolute file path."""
    if os.path.isabs(query) and os.path.isfile(query):
        return query
    
    cand = os.path.join(vault, query)
    if os.path.isfile(cand):
        return cand
    if not query.endswith(".md"):
        cand_md = os.path.join(vault, query + ".md")
        if os.path.isfile(cand_md):
            return cand_md

    # A qualified spelling is an identity, not a basename search. Only bare
    # shorthand may use the historical suffix fallback after exact misses.
    if os.path.dirname(query):
        return None

    slug_clean = os.path.basename(query)
    if slug_clean.endswith(".md"):
        slug_clean = slug_clean[:-3]

    matches = []
    for root, _, files in os.walk(os.path.join(vault, "brain")):
        for f in files:
            if f.endswith(".md"):
                stem = f[:-3]
                if stem == slug_clean or stem.endswith(slug_clean):
                    matches.append(os.path.join(root, f))
    if len(matches) > 1:
        choices = ", ".join(sorted(os.path.relpath(p, vault) for p in matches))
        raise ValueError("Ambiguous source note " + repr(query) + ": " + choices
                         + ". Use an exact vault-relative path.")
    return matches[0] if matches else None


def extract_existing_links(content: str) -> Set[str]:
    """Finds all existing outgoing targets in frontmatter and body wikilinks."""
    targets = set()
    # Frontmatter links
    fm_m = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    if fm_m:
        # Reuse the indexer's bounded links-block grammar, not arbitrary
        # metadata/comment substrings. Body handling remains below.
        from indexer import parse_note_metadata, resolve_canonical_target
        for edge in parse_note_metadata(content[:fm_m.end()], "")[-1]:
            # Empty alias map strips syntax without claiming canonical identity.
            t = resolve_canonical_target(edge.get("target", ""), {})
            if not t:
                continue
            targets.add(os.path.basename(t)[:-3] if t.endswith(".md") else os.path.basename(t))

    # Body examples are not graph edges, matching indexer discovery.
    from indexer import strip_fenced_code, body_wiki_targets
    body = strip_fenced_code(content[fm_m.end():] if fm_m else content)
    clean_body = re.sub(r'<!--.*?-->', '', body, flags=re.DOTALL)
    for wl in body_wiki_targets(clean_body):
        t = wl.strip()
        targets.add(os.path.basename(t)[:-3] if t.endswith(".md") else os.path.basename(t))

    return targets


def infer_predicate(source_type: str, source_path: str, target_type: str, target_path: str, shared_tags: Set[str]) -> str:
    """Infers the most appropriate OKF predicate based on note types and timeline."""
    s_date = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(source_path))
    t_date = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(target_path))
    
    def parsed_date(match):
        try:
            return datetime.date.fromisoformat(match.group(1)) if match else None
        except ValueError:
            return None

    s_d, t_d = parsed_date(s_date), parsed_date(t_date)

    # Decision to Concept -> implements
    if source_type == "DecisionRecord" and target_type == "Concept":
        return "implements"
    # A lesson can document or qualify a decision without claiming causality.
    if source_type == "LessonRecord" and target_type == "DecisionRecord":
        return "references"
    # Decision to Lesson -> references
    if source_type == "DecisionRecord" and target_type == "LessonRecord":
        return "references"
    # Decision to Decision
    if source_type == "DecisionRecord" and target_type == "DecisionRecord":
        if s_d is not None and t_d is not None and s_d > t_d and any(k in shared_tags for k in ("unslop-ui", "de-slop", "refactor", "migration")):
            return "supersedes"
        return "related_to"

    return "related_to"


def title_query_words(title: str) -> List[str]:
    """Unicode letter runs with attached marks, >=3 code points, not semantics."""
    words, word = [], []
    for char in unicodedata.normalize("NFC", title.lower()) + " ":
        if char.isalnum() or char == "_" or (word and unicodedata.category(char).startswith("M")):
            word.append(char)
        elif word:
            if len(word) >= 3 and all(c.isalpha() or unicodedata.category(c).startswith("M") for c in word):
                words.append("".join(word))
            word = []
    return words


def suggest_for_note(conn: sqlite3.Connection, fpath: str, vault: str, top_k: Optional[int] = 5) -> List[Dict]:
    if top_k is not None and top_k < 0:
        raise ValueError("Suggestion result count must be nonnegative")
    import frontmatter
    content = frontmatter.source_bytes(Path(fpath)).decode('utf-8')

    rel_path = os.path.relpath(fpath, vault)
    stem = os.path.basename(fpath)[:-3]
    existing = extract_existing_links(content)
    existing.add(stem)

    # Extract tags and title
    fm_m = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    tags = []
    title = stem
    source_type = "note"

    if fm_m:
        fm = fm_m.group(1)
        # Same effective title as indexed metadata: basename fallback, then
        # the last complete top-level title scalar, preserving inner quotes.
        for line in fm.split("\n"):
            if line.startswith("title:"):
                title = line.split(":", 1)[1].strip().strip("\"'")
            elif line.startswith("type:"):
                source_type = line.split(":", 1)[1].strip().strip("\"'")
        from indexer import parse_tags
        tags = parse_tags(fm)

    # Extract search query tokens: title words + non-generic tags
    stop_words = {"the", "a", "an", "and", "or", "for", "with", "in", "on", "of", "to", "ui", "fix"}
    title_tokens = [w for w in title_query_words(title) if w not in stop_words]
    clean_tags = [t.lower() for t in tags if t.lower() not in {"decision", "lesson", "note", "memory"}]

    query_terms = list(dict.fromkeys(title_tokens[:6] + clean_tags[:4]))
    # SQLite FTS rejects embedded NUL even inside a quoted phrase. Omit
    # that whole term after existing caps, never reinterpret its fragments.
    query_terms = [term for term in query_terms if "\x00" not in term]
    if not query_terms:
        return []

    fts_query = " OR ".join('"{}"'.format(term.replace('"', '""')) for term in query_terms)

    # Existing graph links and the source itself must not consume the window.
    conn.create_function("suggest_eligible", 1, lambda path:
                         path != rel_path and os.path.basename(path)[:-3] not in existing)
    rows = conn.execute("""
        SELECT v.path, v.title, v.tags, v.rank, n.type
        FROM vault v
        JOIN nodes n ON v.path = n.path
        WHERE v.vault MATCH ?
        AND v.path LIKE 'brain/%'
        AND suggest_eligible(v.path)
        ORDER BY v.rank, v.path
        LIMIT 30
    """, (fts_query,)).fetchall()

    candidates = []
    for r_path, r_title, r_tags_str, rank, target_type in rows:
        r_stem = os.path.basename(r_path)[:-3]
        r_tags = {tag.lower() for tag in r_tags_str.split()} if r_tags_str else set()
        shared_tags = set(clean_tags).intersection(r_tags)
        
        # Boost score by shared tags
        score = -rank + (len(shared_tags) * 3.0)
        rel = infer_predicate(source_type, rel_path, target_type, r_path, shared_tags)

        candidates.append({
            "path": r_path,
            "slug": r_stem,
            "title": r_title,
            "score": round(score, 2),
            "predicate": rel,
            "shared_tags": sorted(shared_tags)
        })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:top_k]


def auto_wire_plan(fpath: str, vault: str, suggestions: List[Dict]):
    """Append reviewed candidate edges without reserializing existing metadata."""
    import json
    import frontmatter
    from repair_yaml import parse_mapping
    root = Path(vault).resolve()
    note = Path(fpath).absolute()
    relative = note.relative_to(root)
    if not relative.parts or relative.parts[0] != 'brain' or note.suffix != '.md':
        raise ValueError('Auto-wire source must be a brain Markdown path')
    for path in (note, *note.parents):
        if path == root:
            break
        if path.is_symlink():
            raise ValueError('Symlink auto-wire source refused')
    original = frontmatter.source_bytes(note)
    parts = frontmatter.read_for_repair(note, original)
    if parts is None:
        raise ValueError('Auto-wire requires supported frontmatter')
    fm, tail = parts
    metadata = "\n".join(fm)
    data, node = parse_mapping(metadata)
    existing = data.get('links', [])
    if not isinstance(existing, list) or any(not isinstance(edge, dict) for edge in existing):
        raise ValueError('Existing links must be a sequence of mappings')
    for edge in existing:
        if not isinstance(edge.get('target'), str) or not edge['target'].strip():
            raise ValueError('Existing edge needs a nonempty string target')
    vocabulary = {line.split('#', 1)[0].strip() for line in (_script_dir / 'edge-vocab.txt').read_text().splitlines()}
    additions = []
    targets = {edge['target'] for edge in existing}
    for suggestion in suggestions:
        target = suggestion.get('path')
        predicate = suggestion.get('predicate')
        if not isinstance(target, str) or not isinstance(predicate, str) or predicate not in vocabulary:
            raise ValueError('Invalid suggested target or predicate')
        parts_target = target.split('/')
        if (not target.startswith('brain/') or not target.endswith('.md') or '\\' in target
                or any(part in ('', '.', '..') for part in parts_target)):
            raise ValueError('Suggested target must be normalized brain Markdown path')
        target_path = root / target
        for path in (target_path, *target_path.parents):
            if path == root:
                break
            if path.is_symlink():
                raise ValueError('Symlink suggested target refused')
        # Verify type and readability through the same supported leaf helper.
        frontmatter.source_bytes(target_path)
        if target == relative.as_posix():
            raise ValueError('Self-link suggestion refused')
        if target not in targets:
            targets.add(target)
            additions.append({'target': target, 'rel': predicate})
    if not additions:
        return None
    emitted = []
    for edge in additions:
        emitted += ['  - target: ' + json.dumps(edge['target'], ensure_ascii=False),
                    '    rel: ' + json.dumps(edge['rel'])]
    links_node = next((value for key, value in node.value if key.value == 'links'), None)
    if links_node is None:
        rebuilt = fm + ['links:'] + emitted
    elif existing == []:
        # Only the literal one-line empty list can be replaced losslessly.
        key = next(key for key, _ in node.value if key.value == 'links')
        line = key.start_mark.line
        if fm[line].strip() != 'links: []' or fm[line] != 'links: []':
            raise ValueError('Only literal links: [] supports empty insertion')
        rebuilt = fm[:line] + ['links:'] + emitted + fm[line + 1:]
    else:
        if links_node.flow_style:
            raise ValueError('Flow links require manual insertion')
        # Insert after the final parsed item; no regex match inside examples.
        end = links_node.end_mark.line
        if links_node.end_mark.index == len(metadata):
            end = len(fm)
        elif links_node.end_mark.column:
            raise ValueError('Unsupported links boundary')
        rebuilt = fm[:end] + emitted + fm[end:]
    actual, _ = parse_mapping("\n".join(rebuilt))
    expected = dict(data)
    expected['links'] = existing + additions
    if actual != expected:
        raise ValueError('Unexpected semantic change during auto-wire')
    frontmatter.verify_roundtrip(original.decode('utf-8'))
    replacement = frontmatter.join(rebuilt, tail).encode('utf-8')
    return note, original, replacement, [f'Added {len(additions)} suggested edge(s); body unchanged']


def apply_wire_plans(plans, vault, dry_run=False):
    if dry_run:
        for note, _, _, descriptions in plans:
            print(f'[DRY-RUN] Would auto-wire: {note.relative_to(Path(vault).resolve())}')
            for description in descriptions:
                print(f'    {description}')
        return True
    from repair_io import apply_plans
    return apply_plans(plans, Path(vault).resolve())


def auto_wire_note(fpath: str, vault: str, suggestions: List[Dict], dry_run: bool = False) -> bool:
    if not suggestions:
        return False
    plan = auto_wire_plan(fpath, vault, suggestions)
    return bool(plan) and apply_wire_plans([plan], vault, dry_run)


def _main():
    parser = argparse.ArgumentParser(description="Suggest and auto-wire knowledge graph edges in secondbrain.")
    parser.add_argument("target", nargs="?", help="Slug, title, or relative path of note")
    parser.add_argument("--top-k", type=int, default=3, help="Number of suggestions to return")
    parser.add_argument("--auto-wire", action="store_true", help="Automatically inject links into note")
    parser.add_argument("--dry-run", action="store_true", help="Preview link injections without writing")
    parser.add_argument("--all", action="store_true", help="Scan entire vault for low-connectivity notes")
    parser.add_argument("--min-links", type=int, default=2, help="Minimum links threshold for --all scan")
    args = parser.parse_args()
    if args.top_k < 0:
        parser.error("--top-k must be nonnegative")

    if not os.path.isfile(FTS_DB):
        print(f"Error: FTS5 database not found at {FTS_DB}. Run build-fts.sh first.", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(FTS_DB)

    if args.all:
        brain_dir = os.path.join(VAULT_DIR, "brain")
        low_conn = []
        wire_plans = []
        for root, _, files in os.walk(brain_dir):
            for f in files:
                if f.endswith(".md") and f.lower() != "readme.md":
                    fpath = os.path.join(root, f)
                    import frontmatter
                    txt = frontmatter.source_bytes(Path(fpath)).decode('utf-8')
                    targets = extract_existing_links(txt)
                    if len(targets) < args.min_links:
                        low_conn.append((fpath, len(targets)))

        print(f"=== Found {len(low_conn)} note(s) with < {args.min_links} outgoing links ===")
        for fpath, cnt in low_conn:
            slug = os.path.basename(fpath)[:-3]
            suggs = suggest_for_note(conn, fpath, VAULT_DIR, top_k=args.top_k)
            print(f"\n[[{slug}]] (current links: {cnt})")
            if not suggs:
                print("  (No strong suggestions found)")
                continue
            for s in suggs:
                print(f"  ├── ({s['predicate']}) [[{s['slug']}]] — {s['title']} (score: {s['score']})")
            if args.auto_wire:
                plan = auto_wire_plan(fpath, VAULT_DIR, suggs)
                if plan is not None:
                    wire_plans.append(plan)
        if args.auto_wire and not apply_wire_plans(wire_plans, VAULT_DIR, args.dry_run):
            return 1
        return 0

    if not args.target:
        parser.print_help()
        sys.exit(1)

    fpath = find_note_path(VAULT_DIR, args.target)
    if not fpath:
        print(f"Error: Note '{args.target}' not found in secondbrain.", file=sys.stderr)
        sys.exit(1)

    suggs = suggest_for_note(conn, fpath, VAULT_DIR, top_k=args.top_k)
    slug = os.path.basename(fpath)[:-3]
    print(f"=== Suggested Graph Edges for: [[{slug}]] ===")
    if not suggs:
        print("No candidates found.")
        return

    for s in suggs:
        tags_disp = f" [tags: {', '.join(s['shared_tags'])}]" if s['shared_tags'] else ""
        print(f"  ├── ({s['predicate']}) ──► [[{s['slug']}]]")
        print(f"  │     Title: {s['title']}")
        print(f"  │     Relevance Score: {s['score']}{tags_disp}")

    if args.auto_wire:
        plan = auto_wire_plan(fpath, VAULT_DIR, suggs)
        if plan is not None and not apply_wire_plans([plan], VAULT_DIR, args.dry_run):
            return 1
    return 0


def main():
    try:
        return _main()
    except (ValueError, OSError) as exc:
        print(f"[FAIL] Suggest-links refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
