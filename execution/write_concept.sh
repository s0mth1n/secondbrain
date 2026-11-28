#!/usr/bin/env bash
# execution/write_concept.sh
# Write boundary for agents. Validates OKF v0.2 schema, refuses superseded overwrites,
# and automatically commits the validated concept to Git.
# Usage: write_concept.sh <note_path> <content_file_or_dash>

set -euo pipefail

DEST="${1:-}"
CONTENT_SRC="${2:-}"

[[ -z "$DEST" || -z "$CONTENT_SRC" ]] && {
    echo "Usage: $0 <note_path> <content_file_or_dash>" >&2
    exit 1
}

# If DEST isn't absolute, assume it's in the vault
if [[ "$DEST" != /* ]]; then
    DEST="${HOME}/secondbrain/${DEST}"
fi

if [[ "$DEST" != *"/brain/"* ]]; then
    echo "Error: write_concept.sh is only for the brain/ directory." >&2
    exit 1
fi

# Serialize with the vault's other writers (store.py / MCP server and
# new-note.sh use the same lock file). Derived from DEST so the lock lives
# in the vault being written. One writer per machine at a time.
SB_VAULT_FROM_DEST="${DEST%%/brain/*}"
PREEXISTING_STAGED=false
GIT_OBSERVATION_ERROR=0
observe_staged_work() {
    local status=0
    git -C "$SB_VAULT_FROM_DEST" diff --cached --quiet || status=$?
    case "$status" in
        0) ;;
        1) PREEXISTING_STAGED=true ;;
        *) GIT_OBSERVATION_ERROR=$status ;;
    esac
}
observe_staged_work
if [[ -L "${SB_VAULT_FROM_DEST}/.secondbrain" ]]; then
    echo "Error: Refusing symlinked vault lock directory." >&2
    exit 3
fi
mkdir -p "${SB_VAULT_FROM_DEST}/.secondbrain"
lock_path="${SB_VAULT_FROM_DEST}/.secondbrain/write.lock"
if [[ -L "$lock_path" || ( -e "$lock_path" && ! -f "$lock_path" ) ]]; then
    echo "Error: Refusing non-regular vault lock entry." >&2
    exit 3
fi
exec 9<>"$lock_path"
flock -x 9
observe_staged_work

TMP_FILE=$(mktemp)
# Only this invocation's private staging file is ours to remove on refusal.
trap 'rm -f -- "$TMP_FILE"' EXIT
if [[ "$CONTENT_SRC" == "-" ]]; then
    cat > "$TMP_FILE"
else
    cp "$CONTENT_SRC" "$TMP_FILE"
fi

python3 - "$DEST" "$TMP_FILE" <<'PYEOF'
import sys, re, os, json, datetime, stat

dest, tmp_file = sys.argv[1:3]

with open(tmp_file, 'r') as f:
    content = f.read()

# Parse frontmatter
fm_match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
if not fm_match:
    print("Error: Missing YAML frontmatter.", file=sys.stderr)
    sys.exit(1)

fm = fm_match.group(1)
body = fm_match.group(2)

# Check required OKF fields
required = ['type:', 'wiki_key:', 'truth_state:', 'links:']
for req in required:
    if req not in fm:
        print(f"Error: Missing required OKF field '{req.strip(':')}' in frontmatter.", file=sys.stderr)
        sys.exit(1)

# Existing dangling links and special leaves are not regular note targets.
if os.path.lexists(dest):
    try:
        regular_target = stat.S_ISREG(os.stat(dest).st_mode)
    except OSError:
        regular_target = False
    if not regular_target:
        print("Error: Refusing non-regular concept destination.", file=sys.stderr)
        sys.exit(1)

# Check if target file exists and is superseded
if os.path.exists(dest):
    with open(dest, 'r') as df:
        exist_content = df.read()
    exist_fm = re.match(r'^---\n(.*?)\n---', exist_content, re.DOTALL)
    if exist_fm and 'truth_state: superseded' in exist_fm.group(1).lower():
        print("Error: Refusing to overwrite a superseded concept.", file=sys.stderr)
        sys.exit(1)

# Inject generated.at if missing or update it
now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
if 'generated:' not in fm:
    fm += f"\ngenerated:\n  by: agent\n  at: {now}"

new_content = f"---\n{fm.strip()}\n---\n{body.strip()}\n"

os.makedirs(os.path.dirname(dest), exist_ok=True)
with open(dest, 'w') as f:
    f.write(new_content)

print(f"Successfully wrote validated concept to {dest}")

# Emit WriteEvent concept (log to todo.jsonl as done)
work_dir = os.path.join(os.environ.get("HOME"), "secondbrain", ".work")
os.makedirs(work_dir, exist_ok=True)
log_file = os.path.join(work_dir, "todo.jsonl")
event = {
    "id": f"write_{os.path.basename(dest)}_{int(datetime.datetime.utcnow().timestamp())}",
    "title": f"Wrote concept: {os.path.basename(dest)}",
    "status": "done",
    "created_at": now,
    "owner": "agent"
}
with open(log_file, 'a') as lf:
    lf.write(json.dumps(event) + "\n")

PYEOF

rm -f -- "$TMP_FILE"
trap - EXIT
# Incrementally update FTS index
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
if ! "${VAULT_DIR}/execution/build-fts.sh" --upsert "$DEST" >/dev/null; then
    echo "[WARN] Canonical note saved, but index refresh failed; retrieval may be stale. Fix the reported index error and rebuild." >&2
fi

# Recompile boot catalog
python3 "${VAULT_DIR}/execution/compile-index.py" >/dev/null 2>&1 || true

# Automatically stage and commit the validated concept to git
NOTE_NAME="$(basename "$DEST")"
if [[ "$GIT_OBSERVATION_ERROR" != 0 ]]; then
    echo "Error: Concept written, but Git staged-state inspection failed; auto-commit was not attempted." >&2
    # Keep the legacy non-repository failure code instead of false deferral.
    git -C "$VAULT_DIR" rev-parse --git-dir >/dev/null || exit $?
    exit "$GIT_OBSERVATION_ERROR"
fi
if [[ "$PREEXISTING_STAGED" == true ]]; then
    echo "[OK] Concept written; auto-commit deferred because the Git index already contains staged work." >&2
    exit 0
fi
COMMIT_PATHS=()
for path in "$DEST" "${VAULT_DIR}/BOOT_INDEX.md" "${VAULT_DIR}/.work/todo.jsonl"; do
    tracked=$(git --literal-pathspecs -C "$VAULT_DIR" ls-files -- "$path")
    if [[ -f "$path" || -n "$tracked" ]]; then
        COMMIT_PATHS+=("$path")
    fi
done
git -C "$VAULT_DIR" add -- "${COMMIT_PATHS[@]}" 2>/dev/null || true
if ! git -C "$VAULT_DIR" diff --cached --quiet -- "${COMMIT_PATHS[@]}"; then
    git -C "$VAULT_DIR" commit -m "docs(brain): record ${NOTE_NAME%.md} [OKF v0.2]" -- "${COMMIT_PATHS[@]}"
    echo "[OK] Automatically committed concept to git: $NOTE_NAME"
fi
