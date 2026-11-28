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
import sys, os, re, glob, json, unicodedata
from collections import deque

start_node, max_hops, max_nodes, vault_path = sys.argv[1:5]
max_hops = int(max_hops)
max_nodes = int(max_nodes)

def dot_path(path):
    # Remove only no-op dot components, never collapse symlink-sensitive .. .
    while "/./" in path:
        path = path.replace("/./", "/")
    return path

start_node = dot_path(start_node)

def source_label(path):
    # relpath collapses .. lexically, which can mislabel symlink-relative data.
    label = path if ".." in path.split(os.sep) else os.path.relpath(path, vault_path)
    if any(c in '\\"' or unicodedata.category(c).startswith("C")
           or unicodedata.category(c) in ("Zl", "Zp") for c in label):
        return "path-json:" + json.dumps(label, ensure_ascii=True)
    return label

def metadata_label(value):
    # Preserve ordinary labels, but encode non-LF line separators as data.
    # JSON keeps complete values reversible rather than collapsing spellings.
    if any(c in "\v\f\x1c\x1d\x1e\x85\u2028\u2029" for c in value):
        return "metadata-json:" + json.dumps(value, ensure_ascii=True)
    return value


def link_scalar(value):
    value = value.strip()
    if not value:
        return None
    if value[0] in ('"', "'"):
        quote = value[0]
        try:
            if quote == '"':
                decoded, end = json.JSONDecoder(strict=False).raw_decode(value)
            else:
                i = 1
                chars = []
                while i < len(value):
                    if value[i] == "'":
                        if i + 1 < len(value) and value[i + 1] == "'":
                            chars.append("'")
                            i += 2
                            continue
                        end = i + 1
                        decoded = "".join(chars)
                        break
                    chars.append(value[i])
                    i += 1
                else:
                    return None
        except ValueError:
            return None
        tail = value[end:]
        if tail and not (tail[0].isspace() and (not tail.strip() or tail.lstrip().startswith('#'))):
            return None
        return decoded
    # Preserve wikilink anchors, but remove ordinary outside-value comments.
    return re.split(r'\s+#', value, maxsplit=1)[0].strip()


def parse_links(content):
    links = []
    priority_links = []
    fm_match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not fm_match:
        return links
    in_links = False
    current = {}
    item_indent = None
    field_indent = None
    def flush():
        target = current.get('target')
        if target:
            rel = current.get('rel') or ''
            (priority_links if any(r in rel for r in ['supersedes', 'replaces']) else links).append(target)
    for line in fm_match.group(1).split("\n"):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if line.startswith('links:'):
            if in_links:
                flush()
            in_links = True
            current = {}
            item_indent = None
            field_indent = None
            continue
        if not in_links:
            continue
        item = re.match(r'^( *)(-)(?:[ \t]+(.*)|$)', line)
        if item and (item_indent is None or len(item.group(1)) == item_indent):
            flush()
            current = {}
            item_indent = len(item.group(1))
            field_indent = item.start(3) if item.group(3) is not None else item_indent + 2
            text = item.group(3) or ""
            scalar = link_scalar(text)
            if scalar and re.fullmatch(r"\[\[[^\]\n]+\]\]", scalar):
                links.append(scalar[2:-2])
                continue
        elif field_indent is not None and len(line) - len(line.lstrip(' ')) == field_indent:
            text = line[field_indent:]
        else:
            if not line.startswith((' ', '\t')):
                flush()
                current = {}
                in_links = False
            continue
        field = re.match(r'^(target|rel):[ \t]*(.*)$', text)
        if field:
            value = link_scalar(field.group(2))
            if value is not None:
                current[field.group(1)] = value
    if in_links:
        flush()
    return priority_links + links

alias_paths = None

def resolve_target(target):
    global alias_paths
    target = target.strip('[]"\' ').split('|', 1)[0].split('#', 1)[0].strip()
    if not target:
        return None
    # Explicit existing paths keep their prior precedence and path behavior.
    candidates = ([target] if os.path.isabs(target) else
                  [os.path.join(vault_path, target)])
    if os.path.isabs(target):
        candidates.append(os.path.join(vault_path, target.lstrip('/')))
    for candidate in candidates:
        for path in (candidate, candidate + '.md'):
            if os.path.isfile(path):
                return dot_path(path)
    if '/' in target or '\\' in target:
        return None
    if alias_paths is None:
        # Discovery is cached once per pack. No filename substring fallback.
        import stat
        alias_paths = {}
        for root, dirs, files in os.walk(os.path.join(vault_path, 'brain')):
            dirs.sort()
            for filename in sorted(files):
                if not filename.endswith('.md'):
                    continue
                path = os.path.join(root, filename)
                keys = {filename, filename[:-3]}
                fd = None
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        continue
                    head = os.read(fd, 8192).decode('utf-8', errors='replace')[:2048]
                    fm = re.match(r'\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)', head, re.DOTALL)
                    if fm:
                        wiki = re.search(r'^wiki_key:[ \t]*(.*)$', fm.group(1), re.MULTILINE)
                        if wiki:
                            key = wiki.group(1).strip().strip('"\'')
                            if key:
                                keys.add(key)
                except OSError:
                    continue
                finally:
                    if fd is not None:
                        os.close(fd)
                for key in keys:
                    alias_paths.setdefault(key.lower(), set()).add(path)
    matches = alias_paths.get(target.lower(), set())
    if len(matches) == 1:
        return dot_path(next(iter(matches)))
    if len(matches) > 1:
        print('Ambiguous context-pack link ' + repr(target) +
              '; omitted. Use an exact vault-relative path: ' +
              ', '.join(source_label(path) for path in sorted(matches)), file=sys.stderr)
    return None

def simple_state(value):
    # Only simple scalar states. A comment begins outside matching quotes
    # after whitespace; a hash inside quotes remains part of a custom state.
    value = value.strip()
    if value.startswith(('"', "'")):
        quote = value[0]
        end = value.find(quote, 1)
        if end < 0:
            return ''
        tail = value[end + 1:]
        if tail and not (tail[0].isspace() and (not tail.strip() or tail.lstrip().startswith('#'))):
            return ''
        value = value[1:end]
    else:
        value = re.split(r'\s+#', value, maxsplit=1)[0].strip()
        if '"' in value or "'" in value:
            return ''
    state = value.lower()
    return state if state in ('superseded', 'deprecated') else ''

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
        retired_state = ""
        for line in fm_text.split("\n"):
            line_s = line.strip()
            if any(line_s.startswith(k) for k in ['type:', 'truth_state:', 'wiki_key:']):
                meta.append(metadata_label(line_s))
                if line.startswith('truth_state:'):
                    retired_state = simple_state(line.split(':', 1)[1])
        meta_str = " | ".join(meta)
        
        warning_banner = ""
        if retired_state:
            warning_banner = f"> **[CRITICAL WARNING: THIS CONCEPT IS {retired_state.upper()}]** Do NOT treat as current architecture. Prioritize replacement notes.\n\n"
        
        body_snippet = body_text[:2000]
        if len(body_text) > 2000:
            body_snippet += "\n... [truncated]"
        node_block = f"### Node: {source_label(current_node)}\n> `{meta_str}`\n\n{warning_banner}{body_snippet}\n"
    else:
        node_block = f"### Node: {source_label(current_node)}\n{content[:2000]}\n"
    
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
                edge_list.append(f"{source_label(current_node)} -> {source_label(resolved)}")
                if resolved not in visited:
                    queue.append((resolved, hops + 1))

# Count the complete rendered response, including headers, edges and footer.
# This is a character ceiling, not an exact tokenizer-based token count.
lines = [f"# ContextPack (Generated from {source_label(start_node)})",
         f"Nodes traversed: {len(visited)} (max {max_nodes}), Hops: {max_hops}\n",
         "## Graph Edges"]
for e in dict.fromkeys(edge_list):
    lines.append(f"- {e}")
lines.extend(["\n## Nodes Content", "\n---\n".join(pack)])
est_tokens = total_chars // 4
lines.append(f"\n<!-- Estimated token volume: ~{est_tokens} tokens -->")
rendered = "\n".join(lines) + "\n"
if len(rendered) > MAX_PACK_CHARS:
    marker = "\n... [ContextPack reached character ceiling; node content may be partial or entirely omitted]\n"
    rendered = rendered[:MAX_PACK_CHARS - len(marker)] + marker
sys.stdout.write(rendered)

PYEOF
