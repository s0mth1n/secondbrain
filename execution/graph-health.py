#!/usr/bin/env python3
"""execution/graph-health.py — structural health audit for the knowledge graph.

WHY THIS EXISTS
---------------
`execution/graph-stats.py` reports descriptive counts. Descriptive counts have
no baseline: "note X has degree 38" means nothing on its own. This tool
reports each surprising number against what random wiring of the SAME degree
sequence would produce, so the output is a finding rather than a statistic.

That distinction matters concretely. Measured on this vault, `BOOT_INDEX.md`
and `INDEX.md` have normalized betweenness 0.36 / 0.32 while the next node is
0.040 -- a 9x gap that reads like two critical bridges. A degree-preserving
null model (random rewiring that keeps every node's degree) yields a MAXIMUM
betweenness statistically indistinguishable from the real one. So the two
index notes are not bridges; they are what any graph of this degree
sequence produces by chance. Reporting the raw number as a health warning
would be wrong.

RESEARCH BASIS (see brain/ references for detail)
-------------------------------------------------
  - Freeman betweenness (Sociometry 1977) / Brandes algorithm: fraction of
    all-pairs shortest paths through a node. Ranking is meaningful; there is
    no good/bad absolute threshold.
  - Degree-preserving null models (double_edge_swap): the standard way to
    ask "is this structure surprising?".
  - Articulation points: a node whose removal disconnects its component.
    This is what separates a GATEWAY (a hub that ties many communities
    together) from a BOTTLENECK (a single point of failure). Degree alone
    cannot tell them apart.
  - Small-worldness: sigma = (C/C_random) / (L/L_random) against an
    Erdos-Renyi null with matched density. sigma >> 1 means the vault is
    more clustered and more navigable than chance.
  - Core-periphery structure: "Hubs ... pose a problem for community
    detection as they usually have strong ties to many communities."
    Navigational hub files are classified separately rather than treated as
    ordinary knowledge nodes.

DELIBERATE NON-GOALS (do not add these)
---------------------------------------
  - Katz centrality: the damping parameter is not identifiable. Measured on
    this vault, the top-ranked node FLIPS between alpha=0.02 and alpha=0.05.
    A health flag on an unstable ranking is worse than no flag.
  - Power-law / scale-free fits: at n~250 a power law is indistinguishable
    from a lognormal. Preferential attachment is a growth mechanism, not a
    diagnosis.
  - Modularity as a headline: hubs bridge communities, which inflates it and
    makes the number uninterpretable without core-periphery handling.
  - Any "healthy density target": NO published benchmark exists for personal
    knowledge bases. The search for one is a documented negative result. This
    tool therefore reports the vault's own trend, not a fabricated goal.

USAGE
-----
  ./execution/graph-health.py                  # human-readable report
  ./execution/graph-health.py --json           # machine-readable
  ./execution/graph-health.py --null-model N   # N rewirings (default 30)
  ./execution/graph-health.py --save-history   # append to .work/graph-health.jsonl
  ./execution/graph-health.py --compare        # diff against previous snapshot

Exit codes: 0 = no FAIL-level findings, 1 = at least one FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

try:
    import networkx as nx
except ImportError:
    raise SystemExit("networkx is required: pip install networkx")

SCRIPT_DIR = Path(__file__).resolve().parent
VAULT = Path(os.environ.get("SECOND_BRAIN_DIR") or SCRIPT_DIR.parent)
DB = VAULT / ".secondbrain" / "vault.fts5.db"
HISTORY = VAULT / ".work" / "graph-health.jsonl"

# Navigational scaffolding: these are supposed to be hubs. Classifying them as
# ordinary knowledge nodes is what makes a raw graph view misleading.
NAV_FILES = {"INDEX.md", "BOOT_INDEX.md", "AGENTS.md", "AGENTS-QUICK.md", "README.md"}
# Filter navigational scaffolding by SOURCE, not by relationship type.
#
# An earlier version of this file excluded every edge with rel="wikilink",
# justified as "1038 of 1432 edges run from BOOT_INDEX.md". That attribution
# was wrong. Measured on the live DB: of 1163 wikilink edges, only 376 come
# from INDEX.md / BOOT_INDEX.md; the other 787 are curated body links, and 540
# of those run knowledge note -> knowledge note. The rel filter was silently
# deleting 540 real MOC->member relationships -- the exact structure the
# audit exists to measure.
#
# `rel` does not encode provenance. Both generated index rows and hand-written
# body links are recorded as "wikilink" by the indexer. The source file is
# what actually distinguishes them.
NAV_SOURCES = {"INDEX.md", "BOOT_INDEX.md"}
BOILERPLATE_TARGETS = {"INDEX.md", "BOOT_INDEX.md", "INDEX", "BOOT_INDEX"}

# Knowledge vs. scaffolding. Only `knowledge` is judged for connectivity.
SYSTEM_PREFIXES = (
    "relay/", "raw/", "docs/", "design/", "areas/", ".work/", "execution/",
    "directives/", "skills/", "context/projects/",
)
README_SUFFIX = "README.md"


def is_knowledge(path: str) -> bool:
    if path in NAV_FILES or path.endswith(README_SUFFIX):
        return False
    return not path.startswith(SYSTEM_PREFIXES)


def load() -> tuple[list[str], list[tuple[str, str, str]]]:
    if not DB.is_file():
        raise SystemExit(f"FTS5 database not found: {DB} (run sb clean)")
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    nodes = [r["path"] for r in conn.execute("SELECT path FROM nodes")]
    edges = [
        (r["source_path"], r["target_path"], r["rel"])
        for r in conn.execute("SELECT source_path, target_path, rel FROM edges")
    ]
    conn.close()
    return nodes, edges


def build(
    nodes: list[str],
    edges: list[tuple[str, str, str]],
    *,
    knowledge_only: bool,
    drop_boilerplate: bool,
) -> tuple[nx.Graph, list[tuple[str, str, str]]]:
    """Undirected projection. Parallel typed edges collapse to one link;
    multiplicity is retained as a weight for reporting only."""
    G = nx.Graph()
    for n in nodes:
        if knowledge_only and not is_knowledge(n):
            continue
        G.add_node(n)
    kept: list[tuple[str, str, str]] = []
    for s, t, rel in edges:
        # Drop only edges that are genuinely navigational: generated index
        # rows, and the auto-inserted "link to the vault index" back-link.
        # Curated body links (also rel="wikilink") are real relationships
        # and must be kept -- filtering on rel deleted 540 of them.
        if drop_boilerplate and (
            s in NAV_SOURCES
            or t in BOILERPLATE_TARGETS
        ):
            continue
        if s in G and t in G:
            kept.append((s, t, rel))
            if G.has_edge(s, t):
                G[s][t]["rels"].add(rel)
                G[s][t]["n"] += 1
            else:
                G.add_edge(s, t, rels={rel}, n=1)
    return G, kept


def null_betweenness(
    G: nx.Graph, nswap: int, iters: int, seed: int
) -> tuple[float, float, dict[str, float]]:
    """Degree-preserving null model.

    Returns (max_null_betweenness, mean_null, percentile_by_node) computed over
    the giant component. Randomly rewires the graph while preserving every
    node's degree, which is exactly the comparison that makes a centralization
    number interpretable: it asks whether the observed structure differs from
    wiring of the same degrees at random.
    """
    if G.number_of_nodes() < 4:
        return 0.0, 0.0, {}
    rng = random.Random(seed)
    scores: dict[str, list[float]] = defaultdict(list)
    maxima: list[float] = []
    for _ in range(iters):
        H = nx.Graph()
        H.add_nodes_from(G.nodes())
        for u, v in G.edges():
            H.add_edge(u, v)
        # Sparse graphs need far more attempts than swaps or this never converges.
        try:
            nx.double_edge_swap(H, nswap=nswap, max_tries=nswap * 500, seed=rng.randint(0, 2**31))
        except Exception:
            pass
        comps = [c for c in nx.connected_components(H) if len(c) > 2]
        if not comps:
            continue
        gi = H.subgraph(max(comps, key=len))
        try:
            bc = nx.betweenness_centrality(gi, normalized=True)
        except Exception:
            continue
        if not bc:
            continue
        maxima.append(max(bc.values()))
        for n, v in bc.items():
            scores[n].append(v)
    if not maxima:
        return 0.0, 0.0, {}
    pct: dict[str, float] = {}
    for n, vals in scores.items():
        observed = None
        pct[n] = 0.0
    return max(maxima), statistics.fmean(maxima), pct


def percentiles(observed: dict[str, float], samples: dict[str, list[float]]) -> dict[str, float]:
    """Percentile of each observed value within its own null distribution."""
    out: dict[str, float] = {}
    for n, v in observed.items():
        s = samples.get(n)
        if not s:
            out[n] = 0.0
            continue
        below = sum(1 for x in s if x < v)
        out[n] = 100.0 * below / len(s)
    return out


def analyse(
    nodes: list[str],
    edges: list[tuple[str, str, str]],
    *,
    knowledge_only: bool,
    drop_boilerplate: bool,
    nswap: int,
    iters: int,
) -> dict:
    G, kept = build(nodes, edges, knowledge_only=knowledge_only, drop_boilerplate=drop_boilerplate)
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    deg = dict(G.degree())
    isolated = sorted(n for n, d in deg.items() if d == 0)
    # sink = no inbound, has outbound; source = inbound, no outbound (directed)
    inn = Counter(t for s, t, _ in kept)
    out = Counter(s for s, t, _ in kept)
    # A SINK has no outbound edges (it can be reached but not followed onward);
    # a SOURCE has no inbound edges. These were previously inverted against
    # their own labels, which reported 44 "sinks" for nodes that are actually
    # leaves of the undirected graph.
    sinks = sorted(n for n in G if out[n] == 0 and inn[n] > 0)
    sources = sorted(n for n in G if inn[n] == 0 and out[n] > 0)

    gi = G.subgraph(comps[0]) if comps else G
    L = C = sigma = None
    # sigma alone is dominated by the clustering ratio, so the path ratio is
    # tracked separately and reported: it is what actually says whether the
    # vault is more navigable than random wiring of the same density.
    path_ratio = clustering_random = None
    if gi.number_of_nodes() > 2:
        try:
            L = nx.average_shortest_path_length(gi)
            C = nx.average_clustering(gi)
            n, m = gi.number_of_nodes(), gi.number_of_edges()
            p = 2 * m / (n * (n - 1)) if n > 1 else 0
            if p and p < 1:
                # The Erdos-Renyi null at matched density is very often
                # DISCONNECTED, and average_shortest_path_length() raises on a
                # disconnected graph. Comparing the giant component of a
                # disconnected null against a connected real graph would
                # understate L_random and inflate sigma, so each null run is
                # measured on its own giant component -- the same projection
                # used for the real graph. Seeds are varied and results
                # averaged, because a single run can be degenerate.
                Lrs, Crs = [], []
                for seed in range(7, 27):
                    er = nx.gnp_random_graph(n, p, seed=seed)
                    sub = [c for c in nx.connected_components(er) if len(c) > 2]
                    if not sub:
                        continue
                    erg = er.subgraph(max(sub, key=len))
                    try:
                        Lrs.append(nx.average_shortest_path_length(erg))
                        Crs.append(nx.average_clustering(erg))
                    except Exception:
                        continue
                if Lrs and Crs and L and C:
                    Lr_mean = statistics.fmean(Lrs)
                    Cr_mean = statistics.fmean(Crs)
                    sigma = (C / Cr_mean) / (L / Lr_mean)
                    path_ratio = L / Lr_mean
                    clustering_random = Cr_mean
                    sigma = (C / statistics.fmean(Crs)) / (L / statistics.fmean(Lrs))
        except Exception:
            pass


    bc = nx.betweenness_centrality(G, normalized=True)
    art = set(nx.articulation_points(G))

    # degree-preserving null on the same degree sequence
    max_null = mean_null = 0.0
    try:
        conn = sqlite3.connect(DB)
        G0 = G.subgraph(comps[0]) if comps else G
        samples: dict[str, list[float]] = defaultdict(list)
        maxima: list[float] = []
        rng = random.Random(11)
        for _ in range(iters):
            H = nx.Graph()
            H.add_nodes_from(G0.nodes())
            for u, v in G0.edges():
                H.add_edge(u, v)
            try:
                nx.double_edge_swap(H, nswap=nswap, max_tries=nswap * 500, seed=rng.randint(0, 2**31))
            except Exception:
                pass
            sub = [c for c in nx.connected_components(H) if len(c) > 2]
            if not sub:
                continue
            hg = H.subgraph(max(sub, key=len))
            try:
                b2 = nx.betweenness_centrality(hg, normalized=True)
            except Exception:
                continue
            if b2:
                maxima.append(max(b2.values()))
                for n, v in b2.items():
                    samples[n].append(v)
        if maxima:
            max_null, mean_null = max(maxima), statistics.fmean(maxima)
    finally:
        try:
            conn.close()
        except Exception:
            pass
    bc0 = {n: bc[n] for n in (comps[0] if comps else G.nodes()) if n in bc}
    pct = percentiles(bc0, samples)

    rel_counts = Counter(r for _, _, r in kept)
    return {
        "nodes": G.number_of_nodes(),
        "edges_typed": len(kept),
        "edges_unique": G.number_of_edges(),
        "parallel_edge_rate": round(1 - G.number_of_edges() / len(kept), 3) if kept else 0.0,
        "rel_counts": dict(rel_counts.most_common()),
        "knowledge_only": knowledge_only,
        "components": len(comps),
        "component_sizes": [len(c) for c in comps if len(c) > 1][:20],
        "largest_component": len(comps[0]) if comps else 0,
        "largest_share": round(len(comps[0]) / G.number_of_nodes(), 3) if G and G.number_of_nodes() else 0,
        "isolated": isolated,
        "isolated_share": round(len(isolated) / G.number_of_nodes(), 3) if G.number_of_nodes() else 0,
        "sinks": sinks,
        "sources": sources,
        "degree_max": max(deg.values()) if deg else 0,
        "degree_median": statistics.median(deg.values()) if deg else 0,
        "degree_top": sorted(deg.items(), key=lambda x: -x[1])[:10],
        "avg_shortest_path": L,
        "clustering": C,
        "small_world_sigma": sigma,
        "path_ratio": path_ratio,
        "clustering_random": clustering_random,
        "betweenness_top": sorted(bc.items(), key=lambda x: -x[1])[:10],
        "betweenness_max_null": max_null,
        "betweenness_mean_null": mean_null,
        "betweenness_percentiles": {n: round(p, 1) for n, p in sorted(pct.items(), key=lambda x: -x[1])[:10]},
        "articulation_points": sorted(art),
        "reciprocal_ratio": round(
            sum(1 for s, t, _ in kept if (t, s, _) in set((s, t, r) for s, t, r in kept)) / len(kept), 3
        ) if kept else 0.0,
    }


def findings(d: dict) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []

    # 1. Stranded knowledge: the actionable one.
    stranded = [n for n in d["isolated"] if n.startswith("brain/")]
    if stranded:
        out.append((
            "FAIL" if len(stranded) > 5 else "WARN",
            f"{len(stranded)} brain/ note(s) have zero links in either direction",
            "Unreachable by traversal; `sb search` finds them but graph traversal cannot. "
            "Link each to its project capsule or MOC.",
        ))

    # 2. Fragmentation.
    if d["largest_share"] < 0.6:
        lvl = "FAIL" if d["largest_share"] < 0.4 else "WARN"
        out.append((
            lvl,
            f"knowledge graph is fragmented: largest component holds {d['largest_share']:.0%}",
            f"{d['components']} components. A recall path that must cross components is slow "
            "and brittle; reconnect fragments to their nearest hub.",
        ))
    elif d["largest_share"] < 0.75:
        out.append((
            "WARN",
            f"largest component holds {d['largest_share']:.0%} of nodes",
            "Acceptable early, but watch that it does not drift down.",
        ))

    # 3. Hub bottleneck: degree AND articulation together.
    hubs = {n for n, _ in d["degree_top"]}
    bottlenecks = sorted(hubs & set(d["articulation_points"]))
    if bottlenecks:
        top = max(bottlenecks, key=lambda n: dict(d["degree_top"]).get(n, 0))
        out.append((
            "WARN",
            f"{len(bottlenecks)} high-degree node(s) are also articulation points",
            f"Most significant: {top}. Removing it splits the graph. A hub that is a "
            "gateway is healthy; one that is a bottleneck is a single point of failure. "
            "Give its members sibling links.",
        ))

    # 4. The false-alarm guard: high betweenness that the null model explains.
    top_bc = d["betweenness_top"][0] if d["betweenness_top"] else (None, 0.0)
    if top_bc[0] and d["betweenness_max_null"] and top_bc[1] <= d["betweenness_max_null"] * 1.1:
        out.append((
            "OK",
            f"highest betweenness ({top_bc[0].split('/')[-1]}, {top_bc[1]:.3f}) is within the "
            f"null range (max {d['betweenness_max_null']:.3f})",
            "Not a real bottleneck. A degree-preserving null model produces the same "
            "centralization by chance, so this number should not drive a warning.",
        ))

    # 5. Small-worldness: report, do not gate.
    #
    # sigma is (C/Cr)/(L/Lr). At realistic vault densities C/Cr is enormous
    # (often 20x+), so sigma is ~94% a clustering ratio and says almost
    # nothing about navigability. Measured on this vault: C/Cr = 22.0 but
    # L/Lr = 1.14, i.e. the real graph's average path is LONGER than the
    # Erdos-Renyi null at the same density. Reporting sigma alone and calling
    # it "more navigable" contradicted its own inputs, so the path ratio is
    # now reported explicitly and is what the verdict keys on.
    if d["small_world_sigma"]:
        s = d["small_world_sigma"]
        lr = d.get("path_ratio")
        if lr and lr > 1.05:
            out.append((
                "WARN",
                f"sigma = {s:.1f} but L/Lr = {lr:.2f}: clustered, not more navigable",
                "Clustering is many times the null, but the average path is LONGER "
                "than random wiring at the same density. That is the shape of "
                "hub-and-spoke: tight local cliques, long cross-cluster jumps. "
                "It is a normal MOC structure, not a defect, but do not call this "
                "vault small-world on the strength of sigma alone.",
            ))
        else:
            out.append((
                "OK" if s > 2 else "WARN",
                f"sigma = {s:.1f} (L/Lr = {lr:.2f}), L={d['avg_shortest_path']:.2f}, C={d['clustering']:.3f}",
                "Both more clustered and shorter-path than random wiring of the "
                "same density. There is no published target for a PKM; compare "
                "against your own trend.",
            ))
    return out


def render(d: dict) -> str:
    L: list[str] = []
    scope = "knowledge only (navigational + system files excluded)" if d["knowledge_only"] else "all nodes"
    L.append("=== Second Brain — Graph Health ===")
    L.append(f"Scope: {scope}")
    L.append("")
    L.append("SHAPE")
    L.append(f"  nodes                 {d['nodes']}")
    L.append(f"  edges (typed)         {d['edges_typed']}")
    L.append(f"  edges (unique pairs)  {d['edges_unique']}")
    L.append(f"  parallel-edge rate    {d['parallel_edge_rate']:.1%}  (same pair, different rel)")
    L.append(f"  reciprocal ratio      {d['reciprocal_ratio']:.1%}")
    L.append("")
    L.append("CONNECTIVITY")
    L.append(f"  components            {d['components']}")
    L.append(f"  largest component     {d['largest_component']} ({d['largest_share']:.0%})")
    L.append(f"  isolated nodes        {len(d['isolated'])} ({d['isolated_share']:.0%})")
    L.append(f"  sinks (in=0, out>0)   {len(d['sinks'])}")
    L.append(f"  sources (out=0, in>0) {len(d['sources'])}")
    if d["avg_shortest_path"]:
        L.append(f"  avg shortest path     {d['avg_shortest_path']:.2f}")
    if d["clustering"] is not None:
        L.append(f"  clustering coeff      {d['clustering']:.3f}")
    if d["small_world_sigma"]:
        L.append(f"  small-world sigma     {d['small_world_sigma']:.1f}")
    L.append("")
    L.append("DEGREE  (max {0}, median {1})".format(d["degree_max"], d["degree_median"]))
    for n, deg in d["degree_top"]:
        mark = "  <- articulation point" if n in d["articulation_points"] else ""
        L.append(f"  {deg:4d}  {n}{mark}")
    L.append("")
    L.append("BETWEENNESS (ranking; compare against the null, not an absolute scale)")
    pctmap = d["betweenness_percentiles"]
    for n, v in d["betweenness_top"]:
        p = pctmap.get(n)
        ps = f"  p{p:.0f} vs null" if p is not None else ""
        L.append(f"  {v:.4f}  {n}{ps}")
    L.append(f"  null model max        {d['betweenness_max_null']:.4f}  (degree-preserving rewiring)")
    L.append(f"  null model mean       {d['betweenness_mean_null']:.4f}")
    L.append("")
    L.append("RELATIONSHIP TYPES")
    for r, c in sorted(d["rel_counts"].items(), key=lambda x: -x[1]):
        L.append(f"  {c:5d}  {r}")
    L.append("")
    if d["isolated"]:
        L.append("ISOLATED NODES")
        for n in d["isolated"]:
            kind = "brain (knowledge)" if n.startswith("brain/") else "system/scaffold"
            L.append(f"  - {n}   [{kind}]")
        L.append("")
    if d["articulation_points"]:
        L.append("ARTICULATION POINTS (removing one splits its component)")
        for n in d["articulation_points"][:15]:
            L.append(f"  - {n}")
        L.append("")
    L.append("FINDINGS")
    for lvl, msg, detail in findings(d):
        L.append(f"  [{lvl}] {msg}")
        if detail:
            L.append(f"         {detail}")
    return "\n".join(L)


def snapshot(d: dict) -> dict:
    return {
        "ts": datetime.now(timezone.utc).isoformat(),
        "scope": "knowledge" if d["knowledge_only"] else "all",
        "nodes": d["nodes"],
        "edges_unique": d["edges_unique"],
        "largest_share": d["largest_share"],
        "isolated": len(d["isolated"]),
        "isolated_brain": sum(1 for n in d["isolated"] if n.startswith("brain/")),
        "components": d["components"],
        "degree_max": d["degree_max"],
        "degree_median": d["degree_median"],
        "sigma": round(d["small_world_sigma"], 2) if d["small_world_sigma"] else None,
        "avg_shortest_path": round(d["avg_shortest_path"], 2) if d["avg_shortest_path"] else None,
        "clustering": round(d["clustering"], 3) if d["clustering"] is not None else None,
        "reciprocal_ratio": d["reciprocal_ratio"],
        "articulation_points": len(d["articulation_points"]),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--all-nodes", action="store_true", help="include navigational + system files")
    ap.add_argument("--keep-boilerplate", action="store_true", help="keep [[INDEX]] navigation links")
    ap.add_argument("--null-model", type=int, default=30, help="rewirings (default 30)")
    ap.add_argument("--nswap", type=int, default=400, help="edges swapped per rewiring")
    ap.add_argument("--save-history", action="store_true")
    ap.add_argument("--compare", action="store_true", help="diff against the previous snapshot")
    args = ap.parse_args()

    nodes, edges = load()
    d = analyse(
        nodes, edges,
        knowledge_only=not args.all_nodes,
        drop_boilerplate=not args.keep_boilerplate,
        nswap=args.nswap,
        iters=args.null_model,
    )

    if args.json:
        print(json.dumps(d, indent=2, default=str))
    else:
        print(render(d))
        if args.compare:
            print()
            print("TREND (vs previous snapshot)")
            if not HISTORY.is_file():
                print("  no history yet; run with --save-history")
            else:
                hist = [json.loads(l) for l in HISTORY.read_text().splitlines() if l.strip()]
                prev = hist[-1]
                for k in ("largest_share", "isolated_brain", "sigma", "avg_shortest_path", "reciprocal_ratio"):
                    a, b = prev.get(k), snapshot(d).get(k)
                    if a is None or b is None:
                        continue
                    arrow = "->"
                    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                        print(f"  {k:20s} {a} {arrow} {b}")

    if args.save_history:
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with HISTORY.open("a") as fh:
            fh.write(json.dumps(snapshot(d)) + "\n")
        if not args.json:
            print(f"\n[OK] snapshot appended to {HISTORY}")

    return 1 if any(lvl == "FAIL" for lvl, _, _ in findings(d)) else 0


if __name__ == "__main__":
    sys.exit(main())
