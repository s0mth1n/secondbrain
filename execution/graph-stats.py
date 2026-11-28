#!/usr/bin/env python3
"""
execution/graph-stats.py
Analyzes the topology, connectivity, and distribution of the secondbrain knowledge graph.
Usage:
  python3 graph-stats.py [--json]
"""

import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault)
FTS_DB = os.path.join(VAULT_DIR, ".secondbrain", "vault.fts5.db")


def main():
    if not os.path.isfile(FTS_DB):
        print(f"Error: FTS5 database not found at {FTS_DB}", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(FTS_DB)

    try:
        # Fetch both projections from one committed SQLite generation.
        conn.execute("BEGIN")
        nodes = conn.execute("SELECT path, title, type, plane FROM nodes").fetchall()
        edges = conn.execute("SELECT source_path, target_path, rel FROM edges").fetchall()
    finally:
        conn.close()

    total_nodes = len(nodes)
    plane_counts = Counter(r[3] for r in nodes)
    type_counts = Counter(r[2] for r in nodes)

    total_edges = len(edges)
    rel_counts = Counter(r[2] for r in edges)
    all_node_paths = {r[0] for r in nodes}
    unresolved_edges = sorted(
        {
            f"{s} -> {t} ({rel})"
            for s, t, rel in edges
            if s not in all_node_paths or t not in all_node_paths
        }
    )

    # Degrees
    out_degree = Counter(r[0] for r in edges)
    in_degree = Counter(r[1] for r in edges)

    # Directed simple-graph projection: typed parallel edges, self-links and
    # unresolved endpoints are still reported, but cannot inflate density.
    density_pairs = {(s, t) for s, t, _ in edges
                     if s != t and s in all_node_paths and t in all_node_paths}
    density_edge_count = len(density_pairs)
    density = (density_edge_count / (total_nodes * (total_nodes - 1))) if total_nodes > 1 else 0.0

    # Top authorities (in-degree)
    top_authorities = [
        {"path": path, "count": count, "slug": os.path.basename(path)[:-3] if path.endswith('.md') else path}
        for path, count in in_degree.most_common(7)
    ]

    # Top hubs (out-degree)
    top_hubs = [
        {"path": path, "count": count, "slug": os.path.basename(path)[:-3] if path.endswith('.md') else path}
        for path, count in out_degree.most_common(7)
    ]

    # Orphan/island detection in DB
    sources = {r[0] for r in edges}
    targets = {r[1] for r in edges}

    islands_in_db = [p for p in all_node_paths if p not in sources and p not in targets]
    institutional_islands = sorted(
        p for p in islands_in_db
        if p.startswith("brain/") and not p.lower().endswith("/readme.md")
    )
    procedural_islands = sorted(
        p for p in islands_in_db
        if p.startswith(("context/", "directives/", "skills/"))
        or p in ("AGENTS.md", "AGENTS-QUICK.md")
    )
    working_islands = sorted(p for p in islands_in_db if p.startswith(("relay/", ".work/")))
    meta_islands = sorted(
        p for p in islands_in_db
        if p not in institutional_islands
        and p not in procedural_islands
        and p not in working_islands
    )

    data = {
        "total_nodes": total_nodes,
        "total_edges": total_edges,
        "density": round(density, 4),
        "density_edge_count": density_edge_count,
        "islands": len(islands_in_db),
        "unresolved_edges": unresolved_edges,
        "institutional_islands": institutional_islands,
        "procedural_islands": procedural_islands,
        "working_islands": working_islands,
        "meta_islands": meta_islands,
        "planes": dict(plane_counts),
        "types": dict(type_counts),
        "predicates": dict(rel_counts),
        "top_authorities": top_authorities,
        "top_hubs": top_hubs
    }

    if "--json" in sys.argv:
        print(json.dumps(data, indent=2))
        return

    print("=========================================================")
    print("        SECOND BRAIN KNOWLEDGE GRAPH TOPOLOGY            ")
    print("=========================================================")
    print(f"Total Nodes:     {total_nodes}")
    print(f"Total Edges:     {total_edges} (Typed: {total_edges - rel_counts.get('wikilink', 0)}, Inline: {rel_counts.get('wikilink', 0)})")
    print(f"Graph Density:   {density:.4f} ({density_edge_count} resolved unique non-self directed pairs)")
    print(f"Graph Islands:   {len(islands_in_db)}")
    print(f"  Institutional: {len(institutional_islands)}")
    print(f"  Procedural:    {len(procedural_islands)}")
    print(f"  Working:       {len(working_islands)}")
    print(f"  Meta:          {len(meta_islands)}")
    print(f"Unresolved Edges: {len(unresolved_edges)}")

    print("\n--- Memory Plane Distribution ---")
    for plane, count in plane_counts.most_common():
        pct = (count / total_nodes) * 100
        print(f"  {plane:<15} : {count:>3} notes ({pct:>5.1f}%)")

    print("\n--- Predicate Breakdown ---")
    for pred, count in rel_counts.most_common():
        print(f"  {pred:<15} : {count:>3} edges")

    print("\n--- Top Central Authority Nodes (Most Referenced) ---")
    for a in top_authorities:
        print(f"  [{a['count']:>2} in]  [[{a['slug']}]]")

    print("\n--- Top Hub Nodes (Most Outgoing Connections) ---")
    for h in top_hubs:
        print(f"  [{h['count']:>2} out] [[{h['slug']}]]")

    print("=========================================================")


if __name__ == "__main__":
    main()
