#!/usr/bin/env bash
# execution/fix-frontmatter.sh
# Add missing frontmatter to existing notes. Non-destructive.
# Usage: fix-frontmatter.sh [vault_path] [--dry-run]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
DRY_RUN=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        -*)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
        *)
            VAULT_PATH="$1"
            shift
            ;;
    esac
done

FIXED=0
SKIPPED=0

while IFS= read -r -d '' file; do
    if head -n 1 "$file" | grep -q '^---$'; then
        SKIPPED=$((SKIPPED + 1))
        continue
    fi

    fname=$(basename "$file" .md)
    title=$(echo "$fname" | sed 's/^[0-9-]*-//' | tr '-' ' ' | awk '{for(i=1;i<=NF;i++) $i=toupper(substr($i,1,1)) substr($i,2)}1')
    date=$(echo "$fname" | grep -oE '^[0-9]{4}-[0-9]{2}-[0-9]{2}' || date +%Y-%m-%d)
    
    # Determine note type from path
    case "$file" in
        */brain/decisions/*) ntype="decision" ;;
        */brain/lessons/*)   ntype="lesson" ;;
        */brain/references/*) ntype="reference" ;;
        */brain/ideas/*)     ntype="idea" ;;
        *)                   ntype="note" ;;
    esac

    if [[ "$DRY_RUN" == true ]]; then
        echo "[DRY RUN] Would add frontmatter to: $file"
    else
        tmp=$(mktemp)
        cat > "$tmp" <<FM
---
title: "${title}"
type: ${ntype}
date: ${date}
tags:
  - ${ntype}
status: active
provenance:
  source_ids: []
  agent: "user"
  confidence: 1.0
  verified: true
  valid_from: "${date}"
  valid_until: null
---

FM
        cat "$file" >> "$tmp"
        mv "$tmp" "$file"
        echo "Fixed: $file"
    fi
    FIXED=$((FIXED + 1))
done < <(find "$VAULT_PATH" -name "*.md" -type f ! -iname "readme.md" -print0)

echo "${FIXED} fixed, ${SKIPPED} already had frontmatter."
