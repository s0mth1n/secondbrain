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


def get_node_metadata(conn, slug_or_path: str):
    cur = conn.cursor()
    clean = slug_or_path.strip().strip('[]"\'').strip()
    stem = os.path.basename(clean)[:-3] if clean.endswith('.md') else os.path.basename(clean)
    stem = stem.strip('[]"\'').strip()

    row = cur.execute(
        """SELECT path, title, type, truth_state, stale_after
           FROM nodes
           WHERE path = ? OR path LIKE ? OR path LIKE ? OR title LIKE ?
           ORDER BY (CASE WHEN path = ? THEN 0 WHEN path LIKE ? THEN 1 ELSE 2 END) ASC
           LIMIT 1""",
        (clean, f"%/{clean}.md", f"%/{stem}.md", f"%{stem}%", clean, f"%/{clean}.md")
    ).fetchone()

    if row:
        return {
            "path": row[0],
            "title": row[1],
            "type": row[2],
            "truth_state": row[3] or "active",
            "stale_after": row[4]
        }
    return {
        "path": clean,
        "title": stem,
        "type": "unknown",
        "truth_state": "unknown",
        "stale_after": ""
    }


def find_edges(conn, canonical_path: str):
    cur = conn.cursor()
    stem = os.path.basename(canonical_path)[:-3] if canonical_path.endswith('.md') else os.path.basename(canonical_path)

    outbound = cur.execute(
        "SELECT source_path, rel, target_path FROM edges WHERE source_path = ? OR source_path LIKE ?",
        (canonical_path, f"%/{stem}.md")
    ).fetchall()

    inbound = cur.execute(
        "SELECT source_path, rel, target_path FROM edges WHERE target_path = ? OR target_path LIKE ?",
        (canonical_path, f"%/{stem}.md")
    ).fetchall()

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
            tgt_meta = get_node_metadata(conn, tgt)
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
            src_meta = get_node_metadata(conn, src)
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

    def sanitize_id(p):
        return re.sub(r"[^a-zA-Z0-9_]", "_", os.path.basename(p).rsplit(".", 1)[0])

    for p, meta in nodes.items():
        nid = sanitize_id(p)
        title = meta.get("title", nid).replace('"', "'")
        lines.append(f'    {nid}["{title}"]')

    seen_mermaid_edges = set()
    for e in edges:
        src_id = sanitize_id(e["source"])
        tgt_id = sanitize_id(e["target"])
        rel = e["rel"]
        mkey = (src_id, tgt_id, rel)
        if mkey not in seen_mermaid_edges:
            seen_mermaid_edges.add(mkey)
            lines.append(f'    {src_id} -- "{rel}" --> {tgt_id}')

    lines.append("")
    lines.append("    classDef active fill:#2e7d32,stroke:#1b5e20,color:#fff;")
    lines.append("    classDef superseded fill:#e65100,stroke:#bf360c,color:#fff;")
    lines.append("    classDef stale fill:#c62828,stroke:#b71c1c,color:#fff;")

    for p, meta in nodes.items():
        nid = sanitize_id(p)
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
    nodes, edges, root_path = trace_graph(conn, args.slug, args.depth)
    conn.close()

    if args.json:
        print(json.dumps({"root": root_path, "nodes": nodes, "edges": edges}, indent=2))
    elif args.mermaid:
        print(format_mermaid(nodes, edges, root_path))
    else:
        print(format_tree(nodes, edges, root_path))


if __name__ == "__main__":
    main()
