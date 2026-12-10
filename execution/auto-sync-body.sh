#!/usr/bin/env bash
# execution/auto-sync.sh
# Periodic auto-sync safety net for secondbrain.
# Checks for uncommitted changes, verifies repository integrity, and commits.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
cd "$VAULT_DIR"

REFRESH_STATE=not_attempted
PHASE=initial_checks
failure_outcome() {
    status=${1:-$?}
    trap - ERR
    echo "[FAIL] Sync stopped during ${PHASE} (exit ${status}). Git index and worktree are retained; no automatic reset or retry of staged work." >&2
    printf 'SYNC_RESULT {"snapshot":"unverified","reason":"%s_failed","retrieval":"%s","index":"retained"}\n' "$PHASE" "$REFRESH_STATE"
    exit "$status"
}
trap failure_outcome ERR
skip_outcome() {
    printf 'SYNC_RESULT {"snapshot":"skipped","reason":"%s","retrieval":"not_attempted"}\n' "$1"
    exit 0
}

# The index may contain work a human or another agent is preparing. Never
# mutate, stage, or commit around that state; the owning workflow must finish it.
if git diff --cached --quiet; then
    :
else
    status=$?
    if [[ "$status" == 1 ]]; then
        echo "[OK] Git index already contains staged work; skipping auto-sync."
        skip_outcome staged_work
    fi
    # An unreadable/corrupt index is not evidence of human staging.
    (exit "$status")
fi

# Version 2: refresh derived retrieval before CI, then snapshot current work.
# Destructive cleanup and tracked roadmap/catalog writes remain explicit.
refresh_retrieval() {
    if python3 "${SCRIPT_DIR}/indexer.py" --rebuild "$VAULT_DIR"; then
        REFRESH_STATE=ok
        echo "[OK] Retrieval refresh completed; snapshot not yet attempted."
    else
        status=$?
        REFRESH_STATE=failed
        echo "[WARN] Retrieval refresh failed (exit ${status}); index freshness is NOT confirmed. Snapshot remains subject to the unchanged CI policy." >&2
    fi
}

# Check if index is locked by another git process
if [[ -f "${VAULT_DIR}/.git/index.lock" ]]; then
    echo "[WARN] Git index locked by another process, skipping auto-sync."
    skip_outcome git_index_lock
fi

# The initial staged/index-lock safeguards precede any derived writes.
refresh_retrieval

finish_snapshot() {
    snapshot_state=$1
    # Explicit checks: ERR traps are not inherited inside shell functions.
    PHASE=verify_head
    snapshot_head=$(git rev-parse --verify HEAD) || failure_outcome "$?"
    PHASE=verify_snapshot
    snapshot_tree=$(git rev-parse --verify 'HEAD^{tree}') || failure_outcome "$?"
    index_tree=$(git write-tree) || failure_outcome "$?"
    final_status=$(git status --porcelain --untracked-files=all -- . ':(exclude).secondbrain/write.lock') || failure_outcome "$?"
    if [[ "$snapshot_tree" != "$index_tree" || -n "$final_status" ]]; then
        failure_outcome 5
    fi
    if [[ "$snapshot_state" == committed ]]; then
        if [[ "$snapshot_head" == "$previous_head" || "$snapshot_tree" != "$expected_tree" ]]; then
            failure_outcome 5
        fi
    fi
    printf 'SYNC_RESULT {"snapshot":"%s","head":"%s","retrieval":"%s"}\n' "$snapshot_state" "$snapshot_head" "$REFRESH_STATE"
    if [[ "$REFRESH_STATE" == failed ]]; then
        # Degraded retrieval, not a failed or rolled-back Git commit.
        exit 4
    fi
    exit 0
}

# Check if working tree has any changes
PHASE=status
STATUS=$(git status --porcelain)
if [[ -z "$STATUS" ]]; then
    echo "[OK] Working tree clean. Nothing to auto-commit."
    finish_snapshot unchanged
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
PHASE=ci
if ./execution/ci-validate.sh; then
    CI_STATUS=0
else
    CI_STATUS=$?
fi
case "$CI_STATUS" in
    0) echo "[INFO] CI validation: PASS" ;;
    1) echo "[WARN] CI validation reported warnings; committing anyway (warnings are advisory)." >&2 ;;
    2) echo "[FAIL] CI validation found errors; refusing to auto-commit." >&2
       printf 'SYNC_RESULT {"snapshot":"refused","reason":"ci","retrieval":"%s"}\n' "$REFRESH_STATE"
       exit 2 ;;
    *) echo "[FAIL] ci-validate.sh returned unexpected exit code $CI_STATUS; refusing to auto-commit." >&2
       printf 'SYNC_RESULT {"snapshot":"refused","reason":"ci","retrieval":"%s"}\n' "$REFRESH_STATE"
       exit 2 ;;
esac

TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

PHASE=staging
# Stage all changes respecting .gitignore
if git check-ignore -q .secondbrain/write.lock; then
    git add -A
else
    git add -A -- . ':(exclude).secondbrain/write.lock'
fi

if git diff --cached --quiet; then
    echo "[OK] No staged differences."
    finish_snapshot unchanged
fi

PHASE=prepare_snapshot
previous_head=$(git rev-parse --verify HEAD)
expected_tree=$(git write-tree)
PHASE=commit
git commit -m "chore(vault): periodic auto-commit ${TIMESTAMP}"
echo "[INFO] Git commit returned success; verifying effective snapshot."

finish_snapshot committed
