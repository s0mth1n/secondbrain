#!/usr/bin/env bash
# execution/auto-sync.sh
# Periodic auto-sync safety net for secondbrain.
# Checks for uncommitted changes, verifies repository integrity, and commits.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
cd "$VAULT_DIR"

# The index may contain work a human or another agent is preparing. Never
# mutate, stage, or commit around that state; the owning workflow must finish it.
if ! git diff --cached --quiet; then
    echo "[OK] Git index already contains staged work; skipping auto-sync."
    exit 0
fi

# Automated hygiene, deduplication, and FTS auto-healing
if [[ -f "${VAULT_DIR}/execution/clean-vault.sh" ]]; then
    "${VAULT_DIR}/execution/clean-vault.sh" >/dev/null 2>&1 || true
fi
# Regenerate roadmap from work logs if present
if [[ -f "${VAULT_DIR}/execution/fold.py" && -d "${VAULT_DIR}/.work" ]]; then
    python3 "${VAULT_DIR}/execution/fold.py" >/dev/null 2>&1 || true
fi

# Check if index is locked by another git process
if [[ -f "${VAULT_DIR}/.git/index.lock" ]]; then
    echo "[WARN] Git index locked by another process, skipping auto-sync."
    exit 0
fi

# Check if working tree has any changes
STATUS=$(git status --porcelain 2>/dev/null || true)
if [[ -z "$STATUS" ]]; then
    echo "[OK] Working tree clean. Nothing to auto-commit."
    exit 0
fi

# Run ci-validate and gate on its EXIT CODE, not its success/failure.
#
# ci-validate.sh exit codes:  0 = PASS   1 = WARN   2 = FAIL
#
# The previous form `if ! ./execution/ci-validate.sh; then ... exit 2` used
# bare `!`, which is true for BOTH 1 and 2. Any single advisory warning was
# therefore treated as a hard failure and the 10-minute auto-commit safety
# net refused to run for 6 consecutive days (172 consecutive failures,
# 2026-09-24 -> 2026-09-30) because of 997 edge-schema warnings.
#
# A safety net must not be defeatable by a noisy-but-valid vault. Only a real
# FAIL (2) blocks the commit; WARN (1) is reported and allowed through.
echo "[INFO] Running brain CI validation..."
set +e
./execution/ci-validate.sh
CI_STATUS=$?
set -e
case "$CI_STATUS" in
    0) echo "[INFO] CI validation: PASS" ;;
    1) echo "[WARN] CI validation reported warnings; committing anyway (warnings are advisory)." >&2 ;;
    2) echo "[FAIL] CI validation found errors; refusing to auto-commit." >&2
       exit 2 ;;
    *) echo "[FAIL] ci-validate.sh returned unexpected exit code $CI_STATUS; refusing to auto-commit." >&2
       exit 2 ;;
esac

TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Stage all changes respecting .gitignore
git add -A

if git diff --cached --quiet; then
    echo "[OK] No staged differences."
    exit 0
fi

git commit -m "chore(vault): periodic auto-commit ${TIMESTAMP}"
echo "[OK] Auto-committed pending vault changes at ${TIMESTAMP}"
