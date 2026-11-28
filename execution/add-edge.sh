#!/usr/bin/env bash
# execution/add-edge.sh
# Add a typed, provenance-tracked edge to a note's OKF v0.2 frontmatter links array
# Usage: add-edge.sh <note_path> <predicate> <target> [source_id] [confidence]

set -euo pipefail

NOTE="${1:-}"
PREDICATE="${2:-}"
TARGET="${3:-}"
SOURCE_ID="${4:-user}"
CONFIDENCE="${5:-1.0}"
VALID_FROM="${VALID_FROM:-$(date +%Y-%m-%d)}"

# Controlled predicate vocabulary lives in execution/edge-vocab.txt (single
# source of truth, shared with audit-edges.sh and migrate-edges.py).
# FORMAT: one predicate per line; '#' starts a comment; blank lines ignored.
#
# Fallback: a vault copy that predates edge-vocab.txt (e.g. a test fixture,
# or an older checkout) still works, using the six original core predicates.
EDGE_VOCAB="${EDGE_VOCAB:-${BASH_SOURCE[0]%/*}/edge-vocab.txt}"
if [[ -r "$EDGE_VOCAB" ]]; then
    VALID_PREDS=$(sed -e 's/#.*$//' "$EDGE_VOCAB" | grep -vE '^[[:space:]]*$' | tr '\n' ' ' | tr -s '[:space:]' ' ' | sed -e 's/^ //' -e 's/ $//')
else
    VALID_PREDS="implements derived_from supersedes contradicts references related_to"
fi
[[ -n "$VALID_PREDS" ]] || { echo "Cannot read predicate vocabulary: $EDGE_VOCAB" >&2; exit 1; }
[[ -z "$NOTE" || -z "$PREDICATE" || -z "$TARGET" ]] && {
    echo "Usage: $0 <note> <predicate> <target> [source_id] [confidence]" >&2
    echo "Predicates: $VALID_PREDS" >&2
    exit 1
}

# Resolve note path if relative
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_DIR=$(cd "$VAULT_DIR" && pwd)
PREEXISTING_STAGED=false
if ! git -C "$VAULT_DIR" diff --cached --quiet 2>/dev/null; then
    PREEXISTING_STAGED=true
fi
if [[ ! -f "$NOTE" ]]; then
    if [[ -f "${VAULT_DIR}/${NOTE}" ]]; then
        NOTE="${VAULT_DIR}/${NOTE}"
    elif [[ -f "${VAULT_DIR}/${NOTE}.md" ]]; then
        NOTE="${VAULT_DIR}/${NOTE}.md"
    else
        CANDIDATE=$(find "${VAULT_DIR}/brain" -name "*${NOTE}*.md" 2>/dev/null || true)
        if [[ "$CANDIDATE" == *$'\n'* ]]; then
            echo "Error: Source substring match is ambiguous or includes a newline in its path for '$NOTE'; use an exact note path." >&2
            exit 2
        fi
        if [[ -n "$CANDIDATE" && -f "$CANDIDATE" ]]; then
            NOTE="$CANDIDATE"
        else
            echo "Note not found: $NOTE" >&2
            exit 1
        fi
    fi
fi

NOTE_REAL=$(realpath -- "$NOTE")
if [[ "$NOTE_REAL" != "$VAULT_DIR" && "$NOTE_REAL" != "$VAULT_DIR"/* ]]; then
    echo "Note must be inside the configured vault: $NOTE" >&2
    exit 1
fi

echo "$VALID_PREDS" | tr ' ' '\n' | grep -qx "$PREDICATE" || {
    echo "Invalid predicate: $PREDICATE. Valid: $VALID_PREDS" >&2
    exit 1
}

if [[ "$TARGET" == *$'\n'* || "$TARGET" == *$'\r'* || "$SOURCE_ID" == *$'\n'* || "$SOURCE_ID" == *$'\r'* ]]; then
    echo "target and source_id must be single-line YAML scalars" >&2
    exit 1
fi
TARGET="${TARGET#"${TARGET%%[![:space:]]*}"}"
TARGET="${TARGET%"${TARGET##*[![:space:]]}"}"
SOURCE_ID="${SOURCE_ID#"${SOURCE_ID%%[![:space:]]*}"}"
SOURCE_ID="${SOURCE_ID%"${SOURCE_ID##*[![:space:]]}"}"

# Clean target (remove brackets if they exist)
TARGET="${TARGET#\[}"
TARGET="${TARGET%\]}"
TARGET="${TARGET#\[}"
TARGET="${TARGET%\]}"
if [[ -z "$TARGET" ]]; then
    echo "target must not be empty" >&2
    exit 1
fi

# Validate and canonicalize the target before mutating frontmatter.
if ! RESOLVED_TARGET=$("$SCRIPT_DIR/resolve-wikilink.sh" "$TARGET" "${VAULT_DIR}/brain"); then
    echo "Target note not uniquely verified: $TARGET" >&2
    exit 1
fi
TARGET=$(realpath --relative-to="$VAULT_DIR" -- "$RESOLVED_TARGET")
if [[ "$TARGET" == .. || "$TARGET" == ../* || "$TARGET" == /* ]]; then
    echo "Target note resolves outside the vault: $TARGET" >&2
    exit 1
fi

if ! python3 - "$CONFIDENCE" "$SOURCE_ID" "$VALID_FROM" <<'PYEOF'
import datetime
import sys

confidence, source_id, valid_from = sys.argv[1:]
try:
    value = float(confidence)
except ValueError:
    raise SystemExit("Confidence must be a number between 0.0 and 1.0")
if not 0.0 <= value <= 1.0:
    raise SystemExit("Confidence must be between 0.0 and 1.0")
if not source_id.strip():
    raise SystemExit("source_id must not be empty")
try:
    datetime.date.fromisoformat(valid_from)
except ValueError:
    raise SystemExit("valid_from must be YYYY-MM-DD")
PYEOF
then
    exit 1
fi

python3 - "$NOTE" "$PREDICATE" "$TARGET" "$SOURCE_ID" "$CONFIDENCE" "$VALID_FROM" <<'PYEOF'
import sys, re

note_path, predicate, target, source_id, confidence, valid_from = sys.argv[1:7]

with open(note_path, 'r') as f:
    content = f.read()

# We need to parse simple frontmatter and add to links list.
frontmatter_match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
if not frontmatter_match:
    print(f"Error: No YAML frontmatter found in {note_path}", file=sys.stderr)
    sys.exit(1)

fm_str = frontmatter_match.group(1)
body = frontmatter_match.group(2)

def yaml_quote(value):
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'

link_entry = (
    f"\n  - target: {yaml_quote(target)}\n"
    f"    rel: {predicate}\n"
    f"    source_id: {yaml_quote(source_id)}\n"
    f"    valid_from: {yaml_quote(valid_from)}\n"
    f"    confidence: {confidence}"
)

if 'links:' in fm_str:
    if 'links: []' in fm_str:
        fm_str = fm_str.replace('links: []', f'links:{link_entry}')
    else:
        lines = fm_str.split('\n')
        for i, line in enumerate(lines):
            if line.startswith('links:'):
                lines.insert(i + 1, link_entry)
                break
        fm_str = '\n'.join(lines)
else:
    fm_str += f"\nlinks:{link_entry}"

new_content = f"---\n{fm_str}\n---{body if body.startswith(chr(10)) else chr(10) + body}"

with open(note_path, 'w') as f:
    f.write(new_content)

print(f"Edge added to frontmatter: {predicate} -> {target}")
PYEOF

# Incrementally update FTS
if ! "${VAULT_DIR}/execution/build-fts.sh" --upsert "$NOTE" >/dev/null; then
    echo "[WARN] Canonical note saved, but index refresh failed; retrieval may be stale. Fix the reported index error and rebuild." >&2
fi

# Auto-commit only when the index was empty at entry. Never absorb a user's
# staged work into a generated edge commit.
if [[ "$PREEXISTING_STAGED" == true ]]; then
    echo "[OK] Edge written; auto-commit deferred because the Git index already contains staged work." >&2
    exit 0
fi

git -C "$VAULT_DIR" add -- "$NOTE"
if ! git -C "$VAULT_DIR" diff --cached --quiet -- "$NOTE"; then
    NOTE_NAME=$(basename "$NOTE")
    if ! git -C "$VAULT_DIR" commit -m "docs(brain): link ${NOTE_NAME%.md} ${PREDICATE} ${TARGET}" -- "$NOTE" >/dev/null 2>&1; then
        echo "Automatic commit failed; the edge remains staged for review." >&2
        exit 1
    fi
    echo "[OK] Automatically committed edge to git"
fi
