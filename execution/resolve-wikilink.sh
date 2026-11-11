#!/usr/bin/env bash
# execution/resolve-wikilink.sh
# Resolve a wikilink to its file path using Obsidian-compatible priority resolution
# Usage: resolve-wikilink.sh "link target" [vault_path]

set -euo pipefail

LINK_TARGET="${1:-}"
REQUESTED_VAULT_PATH="${2:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
if [[ -n "$REQUESTED_VAULT_PATH" ]]; then
    VAULT_PATH="$REQUESTED_VAULT_PATH"
    if [[ -n "${SECOND_BRAIN_DIR:-}" && "$VAULT_PATH" == "$SECOND_BRAIN_DIR"/* ]]; then
        VAULT_ROOT="$SECOND_BRAIN_DIR"
    elif [[ "$(basename "$VAULT_PATH")" == "brain" ]]; then
        VAULT_ROOT="$(dirname "$VAULT_PATH")"
    else
        VAULT_ROOT="$VAULT_PATH"
    fi
else
    VAULT_ROOT="$VAULT_DIR"
    VAULT_PATH="${VAULT_DIR}/brain"
fi

if [[ -z "$LINK_TARGET" ]]; then
    echo "Usage: $0 \"link target\" [vault_path]" >&2
    exit 1
fi

# Ignore template placeholder and traversal links
if [[ "$LINK_TARGET" =~ \.\.\. || "$LINK_TARGET" = /* || "$LINK_TARGET" =~ (^|/)\.\.(/|$) ]]; then
    exit 1
fi

# Normalize target: strip .md extension if present
LINK_TARGET="${LINK_TARGET%.md}"
base=$(basename "$LINK_TARGET")
normalized="${LINK_TARGET//-/ }"

search_paths=("$VAULT_PATH")
if [[ "$VAULT_PATH" != "$VAULT_ROOT" ]]; then
    search_paths+=("$VAULT_ROOT")
fi

# Only emit files whose real path remains inside an approved search root.
# This rejects both traversal targets and symlinks escaping the vault.
emit_if_contained() {
    local candidate="$1"
    local candidate_real
    local root_real
    [[ -f "$candidate" ]] || return 1
    candidate_real=$(realpath -e -- "$candidate" 2>/dev/null || true)
    [[ -n "$candidate_real" ]] || return 1
    for search_dir in "${search_paths[@]}"; do
        [[ -d "$search_dir" ]] || continue
        root_real=$(realpath -e -- "$search_dir" 2>/dev/null || true)
        [[ -n "$root_real" ]] || continue
        if [[ "$candidate_real" == "$root_real" || "$candidate_real" == "$root_real"/* ]]; then
            printf '%s\n' "$candidate_real"
            return 0
        fi
    done
    return 1
}

for search_dir in "${search_paths[@]}"; do
    [[ ! -d "$search_dir" ]] && continue

    # Directory-qualified links are vault-relative. Test the joined path
    # directly; find(1) -name patterns do not match slash-separated paths.
    if [[ "$LINK_TARGET" == */* ]]; then
        exact_path="$search_dir/${LINK_TARGET}.md"
        if [[ -f "$exact_path" ]] && emit_if_contained "$exact_path"; then
            exit 0
        fi
    fi

    # Priority 1: Exact match on relative path
    result=$(find "$search_dir" -type f -name "${LINK_TARGET}.md" 2>/dev/null | head -n 1)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    # Priority 2: Case-insensitive match on relative path
    result=$(find "$search_dir" -type f -iname "${LINK_TARGET}.md" 2>/dev/null | head -n 1)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    # A path-qualified link must resolve exactly. Do not redirect it to a
    # same-named file in another directory through stem or title fallbacks.
    if [[ "$LINK_TARGET" == */* ]]; then
        continue
    fi

    # Priority 3: Match on filename stem (exact then case-insensitive)
    result=$(find "$search_dir" -type f -name "${base}.md" 2>/dev/null | head -n 1)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    result=$(find "$search_dir" -type f -iname "${base}.md" 2>/dev/null | head -n 1)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    # Priority 4: Match on frontmatter title or aliases (exact or bounded)
    result=$(python3 - "$search_dir" "$LINK_TARGET" <<'PYEOF'
import sys, os, re

vault, target = sys.argv[1], sys.argv[2].strip().lower()

for root, dirs, files in os.walk(vault):
    dirs[:] = [d for d in dirs if not d.startswith('.')]
    for f in files:
        if not f.endswith('.md'):
            continue
        p = os.path.join(root, f)
        try:
            with open(p, 'r', encoding='utf-8', errors='ignore') as fp:
                head = fp.read(4096)
        except OSError:
            continue
        m = re.match(r'^---\n(.*?)\n---', head, re.DOTALL)
        if not m:
            continue
        fm = m.group(1)
        for line in fm.splitlines():
            line_str = line.strip()
            if line_str.startswith('wiki_key:'):
                val = line_str.split(':', 1)[1].strip().strip('"\'').lower()
                if val == target:
                    print(p)
                    sys.exit(0)
            if line_str.startswith('title:'):
                val = line_str.split(':', 1)[1].strip().strip('"\'').lower()
                if val == target:
                    print(p)
                    sys.exit(0)
            if line_str.startswith('aliases:'):
                val = line_str.split(':', 1)[1].strip().strip('[]')
                aliases = [a.strip().strip('"\'').lower() for a in val.split(',') if a.strip()]
                if target in aliases:
                    print(p)
                    sys.exit(0)
PYEOF
)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    # Priority 5: Match on H1 heading (exact, case-insensitive)
    result=$(rg -i --type md -l "^#\s+${LINK_TARGET}\s*$" "$search_dir" 2>/dev/null | head -n 1 || true)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    # Priority 6: Normalized match (dashes <-> spaces)
    result=$(find "$search_dir" -type f -iname "${normalized}.md" 2>/dev/null | head -n 1 || true)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

    result=$(python3 - "$search_dir" "$normalized" <<'PYEOF'
import sys, os, re

vault, target = sys.argv[1], sys.argv[2].strip().lower()

for root, dirs, files in os.walk(vault):
    dirs[:] = [d for d in dirs if not d.startswith('.')]
    for f in files:
        if not f.endswith('.md'):
            continue
        p = os.path.join(root, f)
        try:
            with open(p, 'r', encoding='utf-8', errors='ignore') as fp:
                head = fp.read(4096)
        except OSError:
            continue
        m = re.match(r'^---\n(.*?)\n---', head, re.DOTALL)
        if not m:
            continue
        fm = m.group(1)
        for line in fm.splitlines():
            line_str = line.strip()
            if line_str.startswith('title:'):
                val = line_str.split(':', 1)[1].strip().strip('"\'').lower()
                if val == target:
                    print(p)
                    sys.exit(0)
PYEOF
)
    if [[ -n "$result" ]] && emit_if_contained "$result"; then
        exit 0
    fi

done

exit 1
