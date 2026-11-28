#!/usr/bin/env bash
# execution/fix-frontmatter.sh
# Add missing frontmatter to existing notes. Non-destructive.
# Usage: fix-frontmatter.sh [vault_path] [--dry-run]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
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

# find inside process substitution does not propagate a missing-root error.
# Keep existing single-file and symlink arguments supported.
if [[ ! -e "$VAULT_PATH" ]]; then
    echo "Error: Frontmatter scan root does not exist: $VAULT_PATH" >&2
    exit 2
fi

# Complete discovery before editing: process substitution hides find failures.
scan_files=$(mktemp)
trap 'rm -f -- "$scan_files"' EXIT
if ! find "$VAULT_PATH" -name "*.md" -type f ! -iname "readme.md" -print0 > "$scan_files"; then
    echo "Error: Frontmatter directory scan incomplete; no notes changed." >&2
    exit 2
fi

first_line=$(mktemp)
tmp=""
cleanup() {
    rm -f -- "$scan_files" "$first_line"
    if [[ -n "$tmp" ]]; then
        rm -f -- "$tmp"
    fi
}
trap cleanup EXIT

FIXED=0
SKIPPED=0

while IFS= read -r -d '' file; do
    if ! head -n 1 "$file" > "$first_line"; then
        echo "Error: Frontmatter first-line read failed: $file" >&2
        exit 2
    fi
    # BOM-prefixed metadata is unsupported for rewriting, not absent.
    if grep -q -E $'^\xef\xbb\xbf---\r?$' "$first_line"; then
        echo "Error: Unsupported BOM frontmatter opening fence: $file" >&2
        exit 2
    else
        bom_status=$?
        if [[ "$bom_status" -ne 1 ]]; then
            echo "Error: Frontmatter first-line classification failed: $file" >&2
            exit 2
        fi
    fi
    # CRLF metadata is unsupported for rewriting, not missing metadata.
    if grep -q $'^---\r$' "$first_line"; then
        echo "Error: Unsupported CRLF frontmatter opening fence: $file" >&2
        exit 2
    else
        crlf_status=$?
        if [[ "$crlf_status" -ne 1 ]]; then
            echo "Error: Frontmatter first-line classification failed: $file" >&2
            exit 2
        fi
    fi
    if grep -q '^---$' "$first_line"; then
        SKIPPED=$((SKIPPED + 1))
        continue
    else
        classify_status=$?
        if [[ "$classify_status" -ne 1 ]]; then
            echo "Error: Frontmatter first-line classification failed: $file" >&2
            exit 2
        fi
    fi

    fname=$(basename "$file" .md)
    title=$(printf '%s\n' "$fname" | sed 's/^[0-9-]*-//' | tr '-' ' ' | awk '{for(i=1;i<=NF;i++) $i=toupper(substr($i,1,1)) substr($i,2)}1')
    if date=$(echo "$fname" | grep -oE '^[0-9]{4}-[0-9]{2}-[0-9]{2}'); then
        :
    else
        date_status=$?
        if [[ "$date_status" -ne 1 ]]; then
            echo "Error: Frontmatter filename-date extraction failed: $file" >&2
            exit 2
        fi
        date=$(date +%Y-%m-%d)
    fi
    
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
        # Escape the generated title for its YAML double-quoted scalar.
        yaml_title=${title//\\/\\\\}
        yaml_title=${yaml_title//\"/\\\"}
        tmp=$(mktemp)
        cat > "$tmp" <<FM
---
title: "${yaml_title}"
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
        # Preserve the source mode rather than publishing mktemp's private mode.
        # A failed mode copy must not replace the source note.
        if ! python3 - "$file" "$tmp" <<'PYMODE'
import os
import stat
import sys
os.chmod(sys.argv[2], stat.S_IMODE(os.stat(sys.argv[1]).st_mode))
PYMODE
        then
            echo "Error: Frontmatter source mode copy failed: $file" >&2
            exit 2
        fi
        mv "$tmp" "$file"
        tmp=""
        echo "Fixed: $file"
    fi
    FIXED=$((FIXED + 1))
done < "$scan_files"

echo "${FIXED} fixed, ${SKIPPED} already had frontmatter."
