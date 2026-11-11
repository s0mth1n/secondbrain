#!/usr/bin/env bash
# execution/context-pack.sh
# Generate a high-signal bounded ContextPack by traversing the knowledge graph via OKF links.
# Usage: context-pack.sh <start_node_path> [--hops 2] [--max-nodes 20]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"

START_NODE="${1:-}"
HOPS=2
MAX_NODES=20

if [[ -z "$START_NODE" ]]; then
    echo "Usage: $0 <start_node_path> [--hops 2] [--max-nodes 20]" >&2
    exit 1
fi

shift
while [[ $# -gt 0 ]]; do
    case "$1" in
        --hops) HOPS="$2"; shift 2 ;;
        --max-nodes) MAX_NODES="$2"; shift 2 ;;
        *) shift ;;
    esac
done

if [[ "$START_NODE" != /* ]]; then
    START_NODE="${VAULT_DIR}/${START_NODE}"
fi

if [[ ! -f "$START_NODE" ]]; then
    echo "Error: start node not found at $START_NODE" >&2
    exit 1
fi

python3 - "$START_NODE" "$HOPS" "$MAX_NODES" "${VAULT_DIR}" <<'PYEOF'
import sys, os, re, glob
from collections import deque

start_node, max_hops, max_nodes, vault_path = sys.argv[1:5]
max_hops = int(max_hops)
max_nodes = int(max_nodes)

def parse_links(content):
    links = []
    priority_links = []
    fm_match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not fm_match: return links
    fm = fm_match.group(1)
    
    in_links = False
    cur_target = None
    for line in fm.split('\n'):
        if line.startswith('links:'):
            in_links = True
            continue
        if in_links:
            if 'target:' in line:
                m = re.search(r'target:\s*(.*)', line)
                if m:
                    cur_target = m.group(1).strip().strip('"\'')
            if 'rel:' in line and cur_target:
                m_rel = re.search(r'rel:\s*(.*)', line)
                rel = m_rel.group(1).strip().strip('"\'') if m_rel else ''
                if any(r in rel for r in ['supersedes', 'replaces']):
                    priority_links.append(cur_target)
                else:
                    links.append(cur_target)
                cur_target = None
            elif not line.startswith(' '):
                in_links = False
    if cur_target:
        links.append(cur_target)
    return priority_links + links

def resolve_target(target):
    target = target.strip('[]')
    if target.startswith(vault_path):
        if os.path.exists(target): return target
    elif target.startswith('/'):
        if os.path.exists(target): return target
        p = os.path.join(vault_path, target.lstrip('/'))
        if os.path.exists(p): return p
        if os.path.exists(p + ".md"): return p + ".md"
    else:
        p = os.path.join(vault_path, target)
        if os.path.exists(p): return p
        if os.path.exists(p + ".md"): return p + ".md"
    
    # Try finding by basename or wiki_key
    for root, _, files in os.walk(os.path.join(vault_path, 'brain')):
        for f in files:
            if f.endswith('.md'):
                if f == target or f == target + '.md' or target in f:
                    return os.path.join(root, f)
    return None

visited = set()
queue = deque([(start_node, 0)])
pack = []
edge_list = []
total_chars = 0
MAX_PACK_CHARS = 14_000 # ~3,500 token budget

while queue and len(visited) < max_nodes:
    current_node, hops = queue.popleft()
    if current_node in visited:
        continue
    visited.add(current_node)
    
    try:
        with open(current_node, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
    except OSError:
        continue
        
    fm_m = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
    if fm_m:
        fm_text = fm_m.group(1)
        body_text = fm_m.group(2).strip()
        
        meta = []
        is_superseded = False
        for line in fm_text.splitlines():
            line_s = line.strip()
            if any(line_s.startswith(k) for k in ['type:', 'truth_state:', 'wiki_key:']):
                meta.append(line_s)
                if line_s.startswith('truth_state:') and 'superseded' in line_s.lower():
                    is_superseded = True
        meta_str = " | ".join(meta)
        
        warning_banner = ""
        if is_superseded:
            warning_banner = "> **[CRITICAL WARNING: THIS CONCEPT IS SUPERSEDED]** Do NOT treat as current architecture. Prioritize replacement notes.\n\n"
        
        body_snippet = body_text[:2000]
        if len(body_text) > 2000:
            body_snippet += "\n... [truncated]"
        node_block = f"### Node: {os.path.relpath(current_node, vault_path)}\n> `{meta_str}`\n\n{warning_banner}{body_snippet}\n"
    else:
        node_block = f"### Node: {os.path.relpath(current_node, vault_path)}\n{content[:2000]}\n"
    
    pack.append(node_block)
    total_chars += len(node_block)
    if total_chars >= MAX_PACK_CHARS:
        pack.append("... [ContextPack reached token ceiling]")
        break
    
    if hops < max_hops:
        links = parse_links(content)
        for target in links:
            resolved = resolve_target(target)
            if resolved:
                edge_list.append(f"{os.path.relpath(current_node, vault_path)} -> {os.path.relpath(resolved, vault_path)}")
                if resolved not in visited:
                    queue.append((resolved, hops + 1))

print(f"# ContextPack (Generated from {os.path.relpath(start_node, vault_path)})")
print(f"Nodes included: {len(visited)} (max {max_nodes}), Hops: {max_hops}\n")

print("## Graph Edges")
for e in set(edge_list):
    print(f"- {e}")
print("\n## Nodes Content")
print("\n---\n".join(pack))

est_tokens = total_chars // 4
print(f"\n<!-- Estimated token volume: ~{est_tokens} tokens -->")
PYEOF
