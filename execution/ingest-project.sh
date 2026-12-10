#!/usr/bin/env bash

# ingest-project.sh
# Automatically profiles a repository and stores its repomap in the secondbrain.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
PROJECTS_DIR="${VAULT_DIR}/context/projects"
VENV_DIR="${VAULT_DIR}/.venv"

if [[ $# -ne 1 ]]; then
    echo "Usage: $0 <path-to-repository>"
    exit 1
fi

REPO_PATH=$(realpath "$1")
REPO_NAME=$(basename "$REPO_PATH")
DEST_FILE="${PROJECTS_DIR}/${REPO_NAME}.md"

# Ingest creates a capsule, never replaces authored or previously generated
# content. Include dangling links and non-regular paths in the refusal.
if [[ -e "$DEST_FILE" || -L "$DEST_FILE" ]]; then
    echo "[ERROR] Capsule already exists; ingest refused without replacing it: $DEST_FILE. Review the existing capsule before using refresh-project." >&2
    exit 2
fi

if [[ ! -d "$REPO_PATH" ]]; then
    echo "[ERROR] Repository path is not a directory." >&2
    exit 2
fi
if [[ ! -f "${VAULT_DIR}/INDEX.md" || -L "${VAULT_DIR}/INDEX.md" || ! -r "${VAULT_DIR}/INDEX.md" || ! -w "${VAULT_DIR}/INDEX.md" ]]; then
    echo "[ERROR] A readable, writable regular INDEX.md is required before ingest." >&2
    exit 2
fi

python3 "${SCRIPT_DIR}/ingest_index.py" check "${VAULT_DIR}/INDEX.md" "$REPO_NAME"

python3 "${SCRIPT_DIR}/ingest_anchors.py" check "$REPO_PATH"

echo "[INFO] Ingesting project: ${REPO_NAME}"

# Ensure venv exists and has dependencies
if [[ ! -d "$VENV_DIR" ]]; then
    echo "[INFO] Setting up Python virtual environment for repomap..."
    python3 -m venv "$VENV_DIR" >/dev/null 2>&1 || true
    if ! "${VENV_DIR}/bin/pip" install tree_sitter==0.21.3 tree_sitter_languages >/dev/null 2>&1; then
        echo "[WARN] tree-sitter install failed: repomaps will omit C/C++/Java skeletons. Retry: ${VENV_DIR}/bin/pip install tree_sitter==0.21.3 tree_sitter_languages" >&2
    fi
fi

mkdir -p "$PROJECTS_DIR"

# Generate and validate before publishing a new capsule. A failed generator
# must not strand a destination that the no-overwrite guard will then reject.
TMP_MAP=$(mktemp "${PROJECTS_DIR}/.ingest-map.XXXXXX")
trap 'rm -f -- "$TMP_MAP"' EXIT
if [[ -x "${VENV_DIR}/bin/python3" ]]; then
    "${VENV_DIR}/bin/python3" "${VAULT_DIR}/execution/repomap.py" "$REPO_PATH" > "$TMP_MAP"
else
    python3 "${VAULT_DIR}/execution/repomap.py" "$REPO_PATH" > "$TMP_MAP"
fi
python3 - "$TMP_MAP" "$DEST_FILE" "$REPO_NAME" "$REPO_PATH" <<'PYEOF'
import os
from pathlib import Path
import re
import sys
import tempfile
from datetime import date

source,destination,name,repo = sys.argv[1:]
begin = '<!-- secondbrain:generated-repomap:begin -->'
end = '<!-- secondbrain:generated-repomap:end -->'
text = Path(source).read_text(encoding='utf-8').strip()
if not text:
    raise SystemExit('Refusing ingest: generated map is empty; no capsule created.')
if begin in text or end in text:
    raise SystemExit('Refusing ingest: generated map collides with ownership markers; no capsule created.')
fence = None
for line in text.splitlines():
    m = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$',line)
    if m:
        mark = m.group(1)
        if fence is None:
            fence = (mark[0],len(mark))
        elif mark[0] == fence[0] and len(mark) >= fence[1] and not m.group(2).strip():
            fence = None
if fence is not None:
    raise SystemExit('Refusing ingest: generated map contains an unclosed code fence; no capsule created.')
today = date.today().isoformat()
content = (f'---\ntags:\n  - project\nstatus: active\ncreated: {today}\nupdated: {today}\n'
           f'sources: []\nsource_count: 0\n---\n# Project: {name}\n\n**Path**: `{repo}`\n\n'
           + begin + '\n' + text + '\n' + end + '\n')
fd,stage = tempfile.mkstemp(prefix='.ingest-capsule.',dir=Path(destination).parent)
try:
    with os.fdopen(fd,'w',encoding='utf-8',newline='') as stream:
        stream.write(content)
    # Atomic no-replace publication on this filesystem, not a transaction
    # across INDEX.md and repository anchors that follow.
    os.link(stage,destination)
finally:
    os.unlink(stage)
PYEOF

echo "[INFO] Capsule created at ${DEST_FILE}; updating INDEX and anchors."

# Revalidate at update time. A late failure leaves the capsule, explicitly.
if ! python3 "${SCRIPT_DIR}/ingest_index.py" update "${VAULT_DIR}/INDEX.md" "$REPO_NAME"; then
    echo "[ERROR] Capsule created, but INDEX update failed; anchors were not written. No rollback performed." >&2
    exit 2
fi

# Automatically plant Turn-0 memory anchors in target repository
ANCHOR_CONTENT="# Second Brain Project Anchor (${REPO_NAME})

**Project**: \`${REPO_NAME}\`
**Context Capsule**: \`~/secondbrain/context/projects/${REPO_NAME}.md\`

## Mandatory Pre-Flight Memory Check
Before modifying code or making technical decisions in this workspace:
1. Run \`sb capsule ${REPO_NAME}\` to load active context, decisions, and repomap.
2. State your verification citation:
   *\"[SecondBrain: Loaded ${REPO_NAME} capsule | Prior decisions: ...]\"*
3. After completing important decisions or fixing non-obvious bugs, record a lesson using:
   \`sb note lesson <slug> --title \"Title\" --tags ${REPO_NAME}\`
"

if ! printf '%s\n' "$ANCHOR_CONTENT" | python3 "${SCRIPT_DIR}/ingest_anchors.py" create "$REPO_PATH"; then
    echo "[ERROR] Capsule and INDEX updated, but anchor creation failed. Existing paths were not replaced; new output may be partial. No rollback performed." >&2
    exit 2
fi

echo "[OK] Project ingested successfully. Context saved to ${DEST_FILE}"
