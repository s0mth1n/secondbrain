#!/usr/bin/env python3
"""
execution/conflicts.py
Deterministic truth-state and conflict audit for the secondbrain knowledge graph.

WHY THIS EXISTS
---------------
The vault already has the vocabulary for truth maintenance (`truth_state`,
`supersedes`, `superseded_by`, `contradicts`) but nothing verifies that the
vocabulary is applied consistently. Comparable agent-memory systems treat this
as a first-class concern. This audit flags structural inconsistencies in
explicit metadata without inferring truth, changing notes, or claiming the
semantic conflict-reconciliation capabilities of those systems.

CHECKS
------
ERROR (exit 2):
  - Supersession cycle: A supersedes B supersedes ... supersedes A. A cycle
    means no note in it can be trusted as the current truth.

WARN (exit 1):
  - Dangling supersession: A --supersedes--> B but B is still marked
    active/current. Either mark B superseded or remove the edge.
  - Superseded without successor: a note is marked superseded but no
    `supersedes`/`superseded_by` edge identifies what replaced it.
  - Unreconciled contradiction: A --contradicts--> B while BOTH notes are
    active. Review the conflict; competing scoped claims can both remain valid.
  - Duplicate active titles: two active institutional notes share a normalized
    title, a strong signal of accidental duplication.

USAGE
-----
  conflicts.py [--vault VAULT_DIR] [--json]
Exit codes: 0 clean, 1 warnings only, 2 at least one error-level finding.
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))

ACTIVE_STATES = {"active", "current", ""}


def normalize_title(title: str, path: str) -> str:
    """Normalize a note title for duplicate detection: lowercase, strip the
    leading ISO date from the filename stem, collapse non-alphanumerics."""
    stem = os.path.basename(path)
    if stem.endswith(".md"):
        stem = stem[:-3]
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem)
    base = (title or "").strip().lower() or stem.lower()
    # Canonical equivalence only, no transliteration or compatibility folding.
    # Keep combining marks with their word so Indic vowels are not discarded.
    parts = []
    in_word = False
    for char in unicodedata.normalize("NFC", base):
        if char.isalnum() or (in_word and unicodedata.category(char).startswith("M")):
            parts.append(char)
            in_word = True
        else:
            parts.append(" ")
            in_word = False
    return " ".join("".join(parts).split())


def find_supersession_cycles(succ_edges):
    """DFS over the supersession relation; returns a list of cycles (each a
    list of paths). succ_edges: dict source_path -> set(target_path)."""
    cycles = []
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {}
    path = []
    positions = {}
    # Explicit frames avoid Python's recursion limit on long valid histories.
    # Keep caller iteration order so the same graph chooses the same DFS
    # forest/backedge witnesses as the original recursive implementation.
    for node in list(succ_edges):
        if color.get(node, WHITE) != WHITE:
            continue
        color[node] = GRAY
        positions[node] = len(path)
        path.append(node)
        frames = [(node, iter(succ_edges.get(node, ())))]
        while frames:
            current, neighbors = frames[-1]
            try:
                nxt = next(neighbors)
            except StopIteration:
                frames.pop()
                path.pop()
                positions.pop(current)
                color[current] = BLACK
                continue
            state = color.get(nxt, WHITE)
            if state == GRAY:
                cycles.append(path[positions[nxt]:] + [nxt])
            elif state == WHITE:
                color[nxt] = GRAY
                positions[nxt] = len(path)
                path.append(nxt)
                frames.append((nxt, iter(succ_edges.get(nxt, ()))))

    return cycles


def audit(db_path: str):
    """Run all consistency checks. Returns (errors, warnings) as lists of str."""
    errors = []
    warnings = []

    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        # Keep nodes and edges in one WAL read snapshot. A concurrent rebuild
        # must not produce findings from two individually valid generations.
        conn.execute("BEGIN")
        conn.row_factory = sqlite3.Row
        nodes = {
            r["path"]: dict(r)
            for r in conn.execute("SELECT path, title, truth_state FROM nodes")
        }
        edges = conn.execute(
            "SELECT source_path, target_path, rel FROM edges ORDER BY source_path, target_path, rel"
        ).fetchall()
    finally:
        conn.close()

    def state(path):
        node = nodes.get(path)
        return (node["truth_state"] or "active").lower() if node else None

    # Normalize the supersession relation into one direction:
    # successor --supersedes--> predecessor.
    supersedes = {}
    contradictions = []
    for source_path, target_path, rel in edges:
        rel = (rel or "").lower()
        if rel == "supersedes":
            supersedes.setdefault(source_path, set()).add(target_path)
        elif rel == "superseded_by":
            supersedes.setdefault(target_path, set()).add(source_path)
        elif rel == "contradicts":
            contradictions.append((source_path, target_path))

    # 1. Supersession cycles (ERROR)
    # Audit witnesses are reproducible regardless of SQLite insertion order or
    # Python hash seed. Keep the generic DFS helper's caller-order contract.
    ordered_supersedes = {p: sorted(targets) for p, targets in sorted(supersedes.items())}
    for cycle in find_supersession_cycles(ordered_supersedes):
        errors.append("supersession cycle: " + " -> ".join(cycle))

    # 2. Dangling supersession (WARN): successor exists, predecessor still live
    for successor, predecessors in sorted(supersedes.items()):
        for predecessor in sorted(predecessors):
            pred_state = state(predecessor)
            if predecessor in nodes and pred_state in ACTIVE_STATES:
                warnings.append(
                    f"{successor} supersedes {predecessor}, "
                    f"but {predecessor} is still marked {pred_state or 'active'}"
                )

    # 3. Superseded without successor (WARN)
    has_successor = set()
    missing_successors = {}
    for successor, predecessors in sorted(supersedes.items()):
        has_successor.update(predecessors)
        if successor not in nodes:
            for predecessor in predecessors:
                missing_successors.setdefault(predecessor, []).append(successor)
    for path, node in sorted(nodes.items()):
        if (node["truth_state"] or "").lower() != "superseded":
            continue
        if path not in has_successor:
            warnings.append(
                f"{path} is marked superseded but no supersedes/superseded_by "
                f"edge names its successor"
            )
        else:
            for successor in missing_successors.get(path, ()):
                warnings.append(
                    f"{path} is marked superseded but names missing successor {successor}"
                )

    # 4. Unreconciled contradictions (WARN)
    seen_contra = set()
    for a, b in contradictions:
        key = tuple(sorted((a, b)))
        if key in seen_contra:
            continue
        seen_contra.add(key)
        sa, sb = state(a), state(b)
        if sa in ACTIVE_STATES and sb in ACTIVE_STATES:
            warnings.append(
                f"unreconciled contradiction: {a} contradicts {b} and both are active"
            )

    # 5. Duplicate active titles among institutional notes (WARN)
    by_title = {}
    for path, node in sorted(nodes.items()):
        if not path.startswith("brain/") or path.lower().endswith("/readme.md"):
            continue
        if state(path) not in ACTIVE_STATES:
            continue
        norm = normalize_title(node["title"], path)
        if norm:  # Symbol-only titles are not evidence of a duplicate group.
            by_title.setdefault(norm, []).append(path)
    for norm, paths in sorted(by_title.items()):
        if len(paths) > 1:
            warnings.append(
                f"duplicate active title '{norm}': " + ", ".join(paths)
            )

    return errors, warnings


def main():
    parser = argparse.ArgumentParser(
        description="Audit truth-state consistency: supersession cycles, dangling "
                    "supersessions, unreconciled contradictions, duplicate titles."
    )
    parser.add_argument("--vault", default=VAULT_DIR, help="Vault root directory")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    args = parser.parse_args()

    db_path = os.path.join(args.vault, ".secondbrain", "vault.fts5.db")
    if not os.path.isfile(db_path):
        msg = "graph database missing; run build-fts.sh --rebuild"
        if args.json:
            print(json.dumps({"errors": [], "warnings": [msg]}, indent=2))
        else:
            print(f"   [WARN] {msg}")
        sys.exit(1)

    try:
        errors, warnings = audit(db_path)
    except sqlite3.Error as exc:
        msg = f"conflict audit incomplete: {exc}"
        if args.json:
            print(json.dumps({"errors": [msg], "warnings": []}, indent=2))
        else:
            print(f"   [ERROR] {msg}")
        sys.exit(2)

    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings}, indent=2))
    else:
        for e in errors:
            print(f"   [ERROR] {e}")
        for w in warnings:
            print(f"   [WARN] {w}")
        if not errors and not warnings:
            print("   [OK] truth-state and conflict audit clean")

    if errors:
        sys.exit(2)
    if warnings:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
