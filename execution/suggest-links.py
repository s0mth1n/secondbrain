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
from typing import List, Dict, Tuple, Set, Optional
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

    slug_clean = os.path.basename(query)
    if slug_clean.endswith(".md"):
        slug_clean = slug_clean[:-3]

    for root, _, files in os.walk(os.path.join(vault, "brain")):
        for f in files:
            if f.endswith(".md"):
                stem = f[:-3]
                if stem == slug_clean or stem.endswith(slug_clean):
                    return os.path.join(root, f)
    return None


def extract_existing_links(content: str) -> Set[str]:
    """Finds all existing outgoing targets in frontmatter and body wikilinks."""
    targets = set()
    # Frontmatter links
    fm_m = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    if fm_m:
        for line in fm_m.group(1).splitlines():
            if "target:" in line:
                t = line.split("target:", 1)[1].strip().strip("\"'")
                targets.add(os.path.basename(t)[:-3] if t.endswith(".md") else os.path.basename(t))
    
    # Body wikilinks (exclude HTML comments)
    body = content[fm_m.end():] if fm_m else content
    clean_body = re.sub(r'<!--.*?-->', '', body, flags=re.DOTALL)
    for wl in re.findall(r"\[\[([^\]|#]+)(?:\|[^\]]+)?\]\]", clean_body):
        t = wl.strip()
        targets.add(os.path.basename(t)[:-3] if t.endswith(".md") else os.path.basename(t))

    return targets


def infer_predicate(source_type: str, source_path: str, target_type: str, target_path: str, shared_tags: Set[str]) -> str:
    """Infers the most appropriate OKF predicate based on note types and timeline."""
    s_date = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(source_path))
    t_date = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(target_path))
    
    s_d = s_date.group(1) if s_date else "9999-99-99"
    t_d = t_date.group(1) if t_date else "0000-00-00"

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
        if s_d > t_d and any(k in shared_tags for k in ("unslop-ui", "de-slop", "refactor", "migration")):
            return "supersedes"
        return "related_to"

    return "related_to"


def suggest_for_note(conn: sqlite3.Connection, fpath: str, vault: str, top_k: int = 5) -> List[Dict]:
    with open(fpath, "r", encoding="utf-8", errors="replace") as fp:
        content = fp.read()

    rel_path = os.path.relpath(fpath, vault)
    stem = os.path.basename(fpath)[:-3]
    existing = extract_existing_links(content)
    existing.add(stem)

    # Extract tags and title
    fm_m = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    tags = []
    title = stem
    source_type = "DecisionRecord"

    if fm_m:
        fm = fm_m.group(1)
        t_m = re.search(r'^title:\s*["\']?([^"\'\n]+)["\']?', fm, re.MULTILINE)
        if t_m: title = t_m.group(1)
        type_m = re.search(r'^type:\s*["\']?([^"\'\n]+)["\']?', fm, re.MULTILINE)
        if type_m: source_type = type_m.group(1).strip()
        
        in_tags = False
        for line in fm.splitlines():
            if line.startswith("tags:"):
                in_tags = True
                continue
            if in_tags:
                if line.startswith("  -"):
                    tags.append(line.split("-", 1)[1].strip().strip("\"'"))
                elif line and not line.startswith(" "):
                    in_tags = False

    # Extract search query tokens: title words + non-generic tags
    stop_words = {"the", "a", "an", "and", "or", "for", "with", "in", "on", "of", "to", "ui", "fix"}
    title_tokens = [w.lower() for w in re.findall(r"\b[a-zA-Z]{3,}\b", title) if w.lower() not in stop_words]
    clean_tags = [t.lower() for t in tags if t.lower() not in {"decision", "lesson", "note", "memory"}]

    query_terms = list(dict.fromkeys(title_tokens[:6] + clean_tags[:4]))
    if not query_terms:
        return []

    fts_query = " OR ".join(f'"{term}"' for term in query_terms)

    rows = conn.execute("""
        SELECT v.path, v.title, v.tags, v.rank, n.type
        FROM vault v
        JOIN nodes n ON v.path = n.path
        WHERE v.vault MATCH ?
        AND v.path LIKE 'brain/%'
        ORDER BY v.rank
        LIMIT 30
    """, (fts_query,)).fetchall()

    candidates = []
    for r_path, r_title, r_tags_str, rank, target_type in rows:
        r_stem = os.path.basename(r_path)[:-3]
        if r_stem in existing or r_path == rel_path:
            continue
        
        r_tags = set(r_tags_str.split()) if r_tags_str else set()
        shared_tags = set(clean_tags).intersection(r_tags)
        
        # Boost score by shared tags
        score = -rank + (len(shared_tags) * 3.0)
        rel = infer_predicate(source_type, rel_path, target_type or "DecisionRecord", r_path, shared_tags)

        candidates.append({
            "path": r_path,
            "slug": r_stem,
            "title": r_title,
            "score": round(score, 2),
            "predicate": rel,
            "shared_tags": list(shared_tags)
        })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:top_k]


def auto_wire_note(fpath: str, vault: str, suggestions: List[Dict], dry_run: bool = False) -> bool:
    if not suggestions:
        return False

    with open(fpath, "r", encoding="utf-8") as fp:
        raw = fp.read()

    fm_m = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL)
    if not fm_m:
        return False

    fm = fm_m.group(1)
    body = raw[fm_m.end():]

    new_links = []
    new_wls = []

    for s in suggestions:
        new_links.append(f"  - target: {s['path']}\n    rel: {s['predicate']}")
        new_wls.append(f"- **{s['predicate'].replace('_', ' ').title()}**: [[{s['slug']}]]")

    # Add to frontmatter
    if "links:" in fm:
        updated_fm = re.sub(r"(links:\s*\n?)", r"\1" + "\n".join(new_links) + "\n", fm, count=1)
    else:
        updated_fm = fm.rstrip() + "\nlinks:\n" + "\n".join(new_links) + "\n"

    # Add to body Related Knowledge
    if "## Related Knowledge" in body:
        updated_body = re.sub(
            r"(## Related Knowledge\s*\n)",
            r"\1" + "\n".join(new_wls) + "\n",
            body,
            count=1
        )
    else:
        updated_body = body.rstrip() + "\n\n## Related Knowledge\n" + "\n".join(new_wls) + "\n"

    new_full = f"---\n{updated_fm.strip()}\n---\n{updated_body.lstrip()}"

    if dry_run:
        print(f"[DRY-RUN] Would auto-wire {len(suggestions)} link(s) to: {os.path.basename(fpath)}")
        for s in suggestions:
            print(f"   -> ({s['predicate']}) [[{s['slug']}]] ({s['title']})")
        return True

    with open(fpath, "w", encoding="utf-8") as fp:
        fp.write(new_full)

    print(f"[WIRED] Connected {len(suggestions)} edge(s) into: {os.path.basename(fpath)}")
    return True


def main():
    parser = argparse.ArgumentParser(description="Suggest and auto-wire knowledge graph edges in secondbrain.")
    parser.add_argument("target", nargs="?", help="Slug, title, or relative path of note")
    parser.add_argument("--top-k", type=int, default=3, help="Number of suggestions to return")
    parser.add_argument("--auto-wire", action="store_true", help="Automatically inject links into note")
    parser.add_argument("--dry-run", action="store_true", help="Preview link injections without writing")
    parser.add_argument("--all", action="store_true", help="Scan entire vault for low-connectivity notes")
    parser.add_argument("--min-links", type=int, default=2, help="Minimum links threshold for --all scan")
    args = parser.parse_args()

    if not os.path.isfile(FTS_DB):
        print(f"Error: FTS5 database not found at {FTS_DB}. Run build-fts.sh first.", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(FTS_DB)

    if args.all:
        brain_dir = os.path.join(VAULT_DIR, "brain")
        low_conn = []
        for root, _, files in os.walk(brain_dir):
            for f in files:
                if f.endswith(".md") and f.lower() != "readme.md":
                    fpath = os.path.join(root, f)
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as fp:
                        txt = fp.read()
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
                auto_wire_note(fpath, VAULT_DIR, suggs, dry_run=args.dry_run)
        return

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
        auto_wire_note(fpath, VAULT_DIR, suggs, dry_run=args.dry_run)
        # Update indexer
        os.system(f"{VAULT_DIR}/execution/clean-vault.sh >/dev/null 2>&1")


if __name__ == "__main__":
    main()
