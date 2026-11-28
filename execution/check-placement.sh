#!/usr/bin/env bash
# execution/check-placement.sh — enforce where markdown notes may live.
#
# WHY THIS EXISTS
# ---------------
# AGENTS.md standing rule 13 says agents must never write directly to brain/
# outside the sanctioned writers. That rule was documentation only, and it
# failed: three CRIU notes were written into the repository ROOT on an ad-hoc
# schema (name/description/metadata.*). Because ci-validate.sh only scans
# brain/, those notes were invisible to every check -- the vault reported
# "No orphans" while holding three unindexed, unvalidated records. Root-level
# .md files are also not matched by BOOT_INDEX.md, so they never appear in
# retrieval either.
#
# This turns the rule into a gate. It is a staged-files check: it reads the
# git index, not the working tree, so it works as a pre-commit guard.
#
# ALLOWED
#   - the five hand-maintained root documents
#   - markdown under the vault's content directories
#
# Only newly ADDED markdown is checked, so ordinary edits to already-placed
# notes are never blocked.
#
# BYPASS (deliberate, and logged)
#   SKIP_PLACEMENT_CHECK=1   skip entirely (e.g. reorganising the vault itself)
#
# Usage: execution/check-placement.sh            # check staged additions
#        execution/check-placement.sh --all      # check every tracked file

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT="${SECOND_BRAIN_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"
cd "$VAULT"

ROOT_DOCS=" AGENTS.md AGENTS-QUICK.md BOOT_INDEX.md INDEX.md README.md "
ALLOWED_DIRS=(
  brain context notes design areas raw docs relay
  directives skills execution tests
)

is_allowed() {
    local rel="$1"
    [[ "$ROOT_DOCS" == *" $rel "* ]] && return 0
    local d
    for d in "${ALLOWED_DIRS[@]}"; do
        [[ "$rel" == "$d"/* ]] && return 0
    done
    return 1
}

# NUL framing preserves Git paths, including Unicode and embedded newlines.
# A temporary stream keeps Git failures under set -e, unlike process substitution.
candidates=$(mktemp)
trap 'rm -f -- "$candidates"' EXIT
if [[ "${1:-}" == "--all" ]]; then
    git ls-files -z -- '*.md' > "$candidates"
else
    git diff --cached --name-only -z --diff-filter=A -- '*.md' > "$candidates"
fi

violations=()
checked=0
while IFS= read -r -d '' rel; do
    [[ -z "$rel" ]] && continue
    checked=$((checked + 1))
    is_allowed "$rel" || violations+=("$rel")
done < "$candidates"

if [[ ${#violations[@]} -eq 0 ]]; then
    echo "[OK] Note placement valid (${checked} new markdown file(s) checked)"
    exit 0
fi

if [[ "${SKIP_PLACEMENT_CHECK:-0}" == "1" ]]; then
    echo "[WARN] SKIP_PLACEMENT_CHECK=1 set; allowing misplaced note(s):" >&2
    printf '  - %s\n' "${violations[@]}" >&2
    exit 0
fi

echo "[FAIL] Markdown placed outside the vault's sanctioned locations:" >&2
printf '  - %s\n' "${violations[@]}" >&2
cat >&2 <<'EOF'

Notes must be created with:  sb note <category> <slug>
which writes OKF v0.2 frontmatter and commits atomically. A note outside
brain/ is not validated, not indexed, and not retrievable via sb search.

The permitted root documents are: AGENTS.md, AGENTS-QUICK.md, BOOT_INDEX.md,
INDEX.md, README.md.

If you are reorganising the vault on purpose, re-run with:
    SKIP_PLACEMENT_CHECK=1 git commit ...
EOF
exit 1
