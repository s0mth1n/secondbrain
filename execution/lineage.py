#!/usr/bin/env python3
"""
lineage.py
Visual knowledge graph & decision genealogy tracer.
Traces ancestry and successor chains across typed OKF edges (supersedes, derived_from, references, etc.).
Outputs clean ASCII tree, Mermaid diagrams, or structured JSON.
Usage:
  lineage.py <slug_or_path> [--tree | --mermaid | --json] [--depth N]
"""

import sys
import os
import sqlite3
import re
import json
import argparse
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault)
DB_PATH = os.path.join(VAULT_DIR, ".secondbrain", "vault.fts5.db")

HUB_FILENAMES = {"INDEX.md", "README.md", "HISTORY.md", "STATE.md", "projects.md"}


def is_hub_node(path: str) -> bool:
    """Supernode index/hub files should not be expanded during BFS traversal."""
    base = os.path.basename(path)
    return base in HUB_FILENAMES or path.startswith(("relay/", "areas/"))


class AmbiguousNodeError(ValueError):
    """A user shorthand identifies more than one indexed node."""


def get_node_metadata(conn, slug_or_path: str, *, exact_only=False):
    # Indexed endpoints are identities, not search terms. In particular an
    # unresolved legacy endpoint must not borrow another node's metadata.
    clean = slug_or_path if exact_only else slug_or_path.strip().strip('[]\"\'').strip()
    columns = "SELECT path, title, type, truth_state, stale_after FROM nodes"
    rows = conn.execute(columns + " WHERE path = ?", (clean,)).fetchall()
    if not rows and not exact_only:
        with_ext = clean if clean.endswith('.md') else clean + '.md'
        rows = conn.execute(columns + " WHERE path = ?", (with_ext,)).fetchall()
        # Match the entire literal path tail, never only its basename.
        if not rows:
            rows = conn.execute(
                columns + " WHERE lower(path) = lower(?) OR lower(substr(path, -length(?))) = lower(?) ORDER BY path",
                (with_ext, '/' + with_ext, '/' + with_ext)).fetchall()
            if not rows and '/' not in clean and '\\' not in clean:
                stem = clean[:-3] if clean.endswith('.md') else clean
                if stem:
                    # Preserve unique title-substring convenience, literally:
                    # '%' and '_' are ordinary text, not SQL LIKE patterns.
                    rows = conn.execute(columns + " WHERE instr(lower(title), lower(?)) > 0 ORDER BY path", (stem,)).fetchall()
    if len(rows) > 1:
        raise AmbiguousNodeError("Ambiguous note " + repr(clean) + ": " + ", ".join(row[0] for row in rows) + ". Use an exact path.")
    if rows:
        row = rows[0]
        return {"path": row[0], "title": row[1], "type": row[2],
                "truth_state": row[3] or "unknown", "stale_after": row[4]}
    stem = os.path.basename(clean)[:-3] if clean.endswith('.md') else os.path.basename(clean)
    return {"path": clean, "title": stem, "type": "unknown",
            "truth_state": "unknown", "stale_after": ""}


def find_edges(conn, canonical_path: str):
    # Sources/targets in the index are literal endpoint identities. Legacy
    # unresolved endpoints can still be traced by their exact stored spelling.
    outbound = conn.execute(
        "SELECT source_path, rel, target_path FROM edges WHERE source_path = ?",
        (canonical_path,)).fetchall()
    inbound = conn.execute(
        "SELECT source_path, rel, target_path FROM edges WHERE target_path = ?",
        (canonical_path,)).fetchall()
    return outbound, inbound


def trace_graph(conn, start_slug: str, max_depth: int = 2):
    start_node = get_node_metadata(conn, start_slug)
    visited = set()
    nodes = {start_node["path"]: start_node}
    edges = []
    seen_edge_keys = set()

    queue = [(start_node["path"], 0)]
    visited.add(start_node["path"])

    while queue:
        curr_path, depth = queue.pop(0)
        if depth >= max_depth:
            continue

        outbound, inbound = find_edges(conn, curr_path)

        for src, rel, tgt in outbound:
            key = (src, rel, tgt)
            if key not in seen_edge_keys:
                seen_edge_keys.add(key)
                edges.append({"source": src, "rel": rel, "target": tgt})
            tgt_meta = get_node_metadata(conn, tgt, exact_only=True)
            nodes[tgt_meta["path"]] = tgt_meta
            if tgt_meta["path"] not in visited:
                visited.add(tgt_meta["path"])
                if not is_hub_node(tgt_meta["path"]):
                    queue.append((tgt_meta["path"], depth + 1))

        for src, rel, tgt in inbound:
            key = (src, rel, tgt)
            if key not in seen_edge_keys:
                seen_edge_keys.add(key)
                edges.append({"source": src, "rel": rel, "target": tgt})
            src_meta = get_node_metadata(conn, src, exact_only=True)
            nodes[src_meta["path"]] = src_meta
            if src_meta["path"] not in visited:
                visited.add(src_meta["path"])
                if not is_hub_node(src_meta["path"]):
                    queue.append((src_meta["path"], depth + 1))

    return nodes, edges, start_node["path"]


def format_tree(nodes, edges, root_path: str):
    output = []
    root = nodes.get(root_path, {"title": root_path, "truth_state": "unknown"})
    status_tag = f"[{root.get('truth_state', 'unknown').upper()}]"
    output.append(f"Root: {root.get('title', root_path)} {status_tag}")
    output.append(f"File: {root_path}")
    output.append("")

    # Outbound edges: deduplicate and prefer semantic predicates over generic 'wikilink'
    out_map = {}
    for e in edges:
        if e["source"] == root_path:
            tgt = e["target"]
            rel = e["rel"]
            if tgt not in out_map or (out_map[tgt] == "wikilink" and rel != "wikilink"):
                out_map[tgt] = rel

    if out_map:
        output.append("Outgoing Relationships:")
        out_items = sorted(out_map.items())
        for idx, (tgt_path, rel) in enumerate(out_items):
            prefix = "└── " if idx == len(out_items) - 1 else "├── "
            tgt = nodes.get(tgt_path, {})
            tgt_title = tgt.get("title") or os.path.basename(tgt_path).rsplit(".", 1)[0]
            tgt_status = f"[{tgt.get('truth_state', 'active').upper()}]"
            output.append(f"{prefix}({rel}) ──► {tgt_title} {tgt_status}")
        output.append("")

    # Inbound edges: deduplicate and prefer semantic predicates
    in_map = {}
    for e in edges:
        if e["target"] == root_path:
            src = e["source"]
            rel = e["rel"]
            if src not in in_map or (in_map[src] == "wikilink" and rel != "wikilink"):
                in_map[src] = rel

    if in_map:
        output.append("Incoming References & Lineage:")
        in_items = sorted(in_map.items())
        for idx, (src_path, rel) in enumerate(in_items):
            prefix = "└── " if idx == len(in_items) - 1 else "├── "
            src = nodes.get(src_path, {})
            src_title = src.get("title") or os.path.basename(src_path).rsplit(".", 1)[0]
            src_status = f"[{src.get('truth_state', 'active').upper()}]"
            output.append(f"{prefix}{src_title} {src_status} ──({rel})──►")
        output.append("")

    if not out_map and not in_map:
        output.append("No relationship edges connected to this note.")

    return "\n".join(output)


def format_mermaid(nodes, edges, root_path: str):
    lines = ["```mermaid", "flowchart TD"]

    # Opaque IDs are distinct by full endpoint identity, including paths whose
    # basenames or punctuation-normalized spellings coincide. Sorting makes
    # output IDs independent of traversal/dictionary order for the same graph.
    paths = set(nodes)
    for edge in edges:
        paths.update((edge["source"], edge["target"]))
    node_ids = {path: f"n{idx}" for idx, path in enumerate(sorted(paths))}

    def label(value):
        # Mermaid numeric entities keep quotes/brackets/HTML and graph syntax
        # as text inside quoted labels. Normalize controls to spaces so a note
        # title cannot introduce a statement or fenced Markdown boundary.
        text = str(value)
        return "".join(
            ch if ch.isalnum() or ch in " _.-/" else
            " " if ord(ch) < 32 or ord(ch) == 127 else f"#{ord(ch)};"
            for ch in text)

    for p in sorted(paths):
        meta = nodes.get(p, {})
        nid = node_ids[p]
        title = label(meta.get("title", p))
        lines.append(f'    {nid}["{title}"]')

    seen_mermaid_edges = set()
    for e in edges:
        src_id = node_ids[e["source"]]
        tgt_id = node_ids[e["target"]]
        rel = label(e["rel"])
        mkey = (src_id, tgt_id, rel)
        if mkey not in seen_mermaid_edges:
            seen_mermaid_edges.add(mkey)
            lines.append(f'    {src_id} -- "{rel}" --> {tgt_id}')

    lines.append("")
    lines.append("    classDef active fill:#2e7d32,stroke:#1b5e20,color:#fff;")
    lines.append("    classDef superseded fill:#e65100,stroke:#bf360c,color:#fff;")
    lines.append("    classDef stale fill:#c62828,stroke:#b71c1c,color:#fff;")

    for p in sorted(nodes):
        meta = nodes[p]
        nid = node_ids[p]
        state = meta.get("truth_state", "active").lower()
        if state in ["active", "superseded", "stale"]:
            lines.append(f"    class {nid} {state};")

    lines.append("```")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Trace knowledge graph and decision lineage.")
    parser.add_argument("slug", help="Note slug or path to trace")
    parser.add_argument("--tree", action="store_true", default=True, help="Render ASCII tree (default)")
    parser.add_argument("--mermaid", action="store_true", help="Render Mermaid flowchart")
    parser.add_argument("--json", action="store_true", help="Output JSON structure")
    parser.add_argument("--depth", type=int, default=2, help="Traversal depth (default: 2)")

    args = parser.parse_args()

    if not os.path.isfile(DB_PATH):
        print(f"[ERROR] Database not found at {DB_PATH}. Run 'sb clean' or 'build-fts.sh --rebuild' first.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    try:
        # One CLI trace must not combine root metadata and relationships from
        # different committed index generations. Direct API callers own theirs.
        conn.execute("BEGIN")
        nodes, edges, root_path = trace_graph(conn, args.slug, args.depth)
    except AmbiguousNodeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    finally:
        conn.close()

    if args.json:
        print(json.dumps({"root": root_path, "nodes": nodes, "edges": edges}, indent=2))
    elif args.mermaid:
        print(format_mermaid(nodes, edges, root_path))
    else:
        print(format_tree(nodes, edges, root_path))


if __name__ == "__main__":
    sys.exit(main())
