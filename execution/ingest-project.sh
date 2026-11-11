#!/usr/bin/env bash

# ingest-project.sh
# Automatically profiles a repository and stores its repomap in the secondbrain.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
PROJECTS_DIR="${VAULT_DIR}/context/projects"
VENV_DIR="${VAULT_DIR}/.venv"

if [[ $# -ne 1 ]]; then
    echo "Usage: $0 <path-to-repository>"
    exit 1
fi

REPO_PATH=$(realpath "$1")
REPO_NAME=$(basename "$REPO_PATH")
DEST_FILE="${PROJECTS_DIR}/${REPO_NAME}.md"

echo "[INFO] Ingesting project: ${REPO_NAME}"

# Ensure venv exists and has dependencies
if [[ ! -d "$VENV_DIR" ]]; then
    echo "[INFO] Setting up Python virtual environment for repomap..."
    python3 -m venv "$VENV_DIR" >/dev/null 2>&1 || true
    "${VENV_DIR}/bin/pip" install tree_sitter==0.21.3 tree_sitter_languages >/dev/null 2>&1 || true
fi

mkdir -p "$PROJECTS_DIR"

# Generate Frontmatter
cat <<EOF > "$DEST_FILE"
---
tags:
  - project
status: active
created: $(date -I)
updated: $(date -I)
sources: []
source_count: 0
---
# Project: ${REPO_NAME}

**Path**: \`${REPO_PATH}\`

EOF

# Add repomap
echo "[INFO] Generating Repomap..."
if [[ -x "${VENV_DIR}/bin/python3" ]]; then
    "${VENV_DIR}/bin/python3" "${VAULT_DIR}/execution/repomap.py" "$REPO_PATH" >> "$DEST_FILE"
else
    python3 "${VAULT_DIR}/execution/repomap.py" "$REPO_PATH" >> "$DEST_FILE"
fi

echo "[OK] Project ingested successfully. Context saved to ${DEST_FILE}"

# Add to INDEX.md if not exists
if ! grep -q "context/projects/${REPO_NAME}.md" "${VAULT_DIR}/INDEX.md"; then
    sed -i "/## Active Projects/a - [[context/projects/${REPO_NAME}.md]] — auto-ingested project" "${VAULT_DIR}/INDEX.md"
    echo "[INFO] Added to INDEX.md"
fi

# Automatically plant Turn-0 memory anchors in target repository
AG_DIR="${REPO_PATH}/.agents/rules"
mkdir -p "$AG_DIR"
ANCHOR_CONTENT="# Second Brain Project Anchor (${REPO_NAME})

**Project**: \`${REPO_NAME}\`
**Context Capsule**: \`~/secondbrain/context/projects/${REPO_NAME}.yaml\`

## Mandatory Pre-Flight Memory Check
Before modifying code or making technical decisions in this workspace:
1. Run \`sb capsule ${REPO_NAME}\` to load active context, decisions, and repomap.
2. State your verification citation:
   *\"[SecondBrain: Loaded ${REPO_NAME} capsule | Prior decisions: ...]\"*
3. After completing important decisions or fixing non-obvious bugs, record a lesson using:
   \`sb note lesson <slug> --title \"Title\" --tags ${REPO_NAME}\`
"

echo "$ANCHOR_CONTENT" > "${AG_DIR}/secondbrain.md"
if [[ ! -f "${REPO_PATH}/.hermes.md" ]]; then
    echo "$ANCHOR_CONTENT" > "${REPO_PATH}/.hermes.md"
fi
echo "[OK] Planted Turn-0 memory anchors in ${REPO_PATH}"
