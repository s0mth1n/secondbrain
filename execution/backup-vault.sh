#!/usr/bin/env bash
# execution/backup-vault.sh — off-machine-independent backup of the second brain
#
# WHY THIS EXISTS
# ---------------
# The vault had NO remote (`git remote -v` was empty) and no backup of any
# kind. The only copy of 263 notes lived in .git inside the same directory as
# the working tree, so a disk failure, an `rm -rf`, or a home-directory wipe
# destroyed everything irrecoverably.
#
# This script writes two independent artifacts to ~/secondbrain-backups:
#   *.bundle  - complete git history, all refs. Restorable with
#               `git clone <bundle> <dir>` even if the working tree is gone.
#   *.tar.gz  - selected working tree plus revisions/access history; see
#               docs/backup-recovery.md for exclusions and restore steps.
#
# It is deliberately local and dependency-free: it needs no network, no
# credentials, and no external service, so it cannot fail for reasons outside
# this machine. Set SECOND_BRAIN_BACKUP_REMOTE to a path or ssh target to
# ALSO copy the bundle off-box (e.g. an external disk or a private git host).
#
# Rotation: keeps the KEEP most recent snapshots of each kind and prunes the
# rest, so the backup directory cannot grow without bound.
#
# Usage:
#   ./execution/backup-vault.sh              # take a snapshot now
#   KEEP=30 ./execution/backup-vault.sh      # keep 30 instead of the default
#   ./execution/backup-vault.sh --verify     # check the newest bundle is sane

set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT="${SECOND_BRAIN_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"
BACKUP_DIR="${SECOND_BRAIN_BACKUP_DIR:-$HOME/secondbrain-backups}"
KEEP="${KEEP:-14}"
# The working archive excludes sidecar raw/config/checkpoints. The snapshot
# helper separately preserves revisions/access_log through SQLite online backup.

if [[ "${1:-}" == "--verify" ]]; then
    newest=$(ls -1t "$BACKUP_DIR"/*.bundle 2>/dev/null | head -1 || true)
    if [[ -z "$newest" ]]; then
        echo "[FAIL] No backup bundle found in $BACKUP_DIR" >&2
        exit 1
    fi
    echo "[INFO] Verifying $newest"
    if git -C "$VAULT" bundle verify "$newest" >/dev/null 2>&1; then
        echo "[OK] Bundle is valid: $(basename "$newest")"
        exit 0
    fi
    echo "[FAIL] Bundle is corrupt: $newest" >&2
    exit 1
fi

# Validate before creating or pruning artifacts. Keep arithmetic away from raw
# environment text; zero/negative retention can erase every completed backup.
if [[ ! "$KEEP" =~ ^[0-9]+$ ]]; then
    echo "[FAIL] KEEP must be a positive decimal integer (at most 18 significant digits)." >&2
    exit 2
fi
keep_decimal=${KEEP#"${KEEP%%[!0]*}"}
if [[ -z "$keep_decimal" || ${#keep_decimal} -gt 18 ]]; then
    echo "[FAIL] KEEP must be a positive decimal integer (at most 18 significant digits)." >&2
    exit 2
fi
KEEP=$((10#$keep_decimal))

mkdir -p "$BACKUP_DIR"
STAMP=$(date +%Y%m%d-%H%M%S)-$$
BUNDLE="$BACKUP_DIR/secondbrain-$STAMP.bundle"
TARBALL="$BACKUP_DIR/secondbrain-$STAMP.tar.gz"

STAGING=$(mktemp -d "$BACKUP_DIR/.snapshot-XXXXXXXX")
trap 'rm -rf "$STAGING"' EXIT
STAGED_BUNDLE="$STAGING/$(basename "$BUNDLE")"
STAGED_TARBALL="$STAGING/$(basename "$TARBALL")"

echo "[INFO] Backing up vault: $VAULT -> $BACKUP_DIR"

# 1. Full git history (the authoritative record).
if git -C "$VAULT" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$VAULT" bundle create "$STAGED_BUNDLE" --all >/dev/null 2>&1
    git -C "$VAULT" bundle verify "$STAGED_BUNDLE" >/dev/null 2>&1 || {
        echo "[FAIL] Newly created bundle failed verification: $BUNDLE" >&2
        exit 1
    }

else
    echo "[WARN] Not a git repository; skipping bundle." >&2
fi

# 2. Working-tree snapshot (captures uncommitted work).
python3 "$SCRIPT_DIR/backup-snapshot.py" "$VAULT" "$STAGED_TARBALL"
# Publish only completed artifacts. Failure before this point leaves prior
# backups untouched and removes all temporary output; rotation has not run.
if [[ -f "$STAGED_BUNDLE" ]]; then
    mv "$STAGED_BUNDLE" "$BUNDLE"
    echo "[OK] Bundle:  $BUNDLE ($(du -h "$BUNDLE" | cut -f1))"
fi
mv "$STAGED_TARBALL" "$TARBALL"
echo "[OK] Tarball: $TARBALL ($(du -h "$TARBALL" | cut -f1))"

# 3. Optional off-box copy. Failure leaves completed local artifacts and prior
# snapshots in place, but must not claim the configured backup is complete.
if [[ -n "${SECOND_BRAIN_BACKUP_REMOTE:-}" ]]; then
    remote="$SECOND_BRAIN_BACKUP_REMOTE"
    copy_artifacts=("$TARBALL")
    if [[ -f "$BUNDLE" ]]; then
        copy_artifacts=("$BUNDLE" "$TARBALL")
    fi
    case "$remote" in
        /*)
            if ! mkdir -p "$remote" || ! cp "${copy_artifacts[@]}" "$remote/"; then
                echo "[FAIL] Off-box copy failed; local artifacts retained, rotation skipped." >&2
                exit 2
            fi
            ;;
        *)
            if ! command -v scp >/dev/null 2>&1; then
                echo "[FAIL] scp unavailable; local artifacts retained, rotation skipped." >&2
                exit 2
            fi
            if ! scp -q "${copy_artifacts[@]}" "$remote"; then
                echo "[FAIL] Off-box copy failed; local artifacts retained, rotation skipped." >&2
                exit 2
            fi
            ;;
    esac
    echo "[OK] Copied off-box to $remote"
fi

# 4. Collect both rotation lists before deleting either kind. An empty glob
# is ordinary; a failed listing/filter is incomplete, never an empty success.
shopt -s nullglob
# The retained ls/mapfile protocol is line-delimited. Refuse ambiguous paths
# before either kind can be pruned, rather than passing fragments to rm.
for artifact in "$BACKUP_DIR"/secondbrain-*.bundle "$BACKUP_DIR"/secondbrain-*.tar.gz; do
    if [[ -d "$artifact" ]]; then
        echo "[FAIL] Rotation artifact is a directory; completed and prior artifacts retained." >&2
        exit 2
    fi
    if [[ "$artifact" == *$'\n'* ]]; then
        echo "[FAIL] Rotation path contains newline; completed and prior artifacts retained." >&2
        exit 2
    fi
done
for kind in bundle tar.gz; do
    candidates=("$BACKUP_DIR"/secondbrain-*."$kind")
    : > "$STAGING/rotate-$kind"
    if [[ ${#candidates[@]} -gt 0 ]]; then
        if ! ls -1td -- "${candidates[@]}" | tail -n +$((KEEP + 1)) > "$STAGING/rotate-$kind"; then
            echo "[FAIL] Rotation discovery incomplete; completed and prior artifacts retained." >&2
            exit 2
        fi
    fi
done
for kind in bundle tar.gz; do
    mapfile -t old < "$STAGING/rotate-$kind"
    if [[ ${#old[@]} -gt 0 ]]; then
        rm -f "${old[@]}"
        echo "[INFO] Pruned ${#old[@]} old $kind snapshot(s) (keep $KEEP)"
    fi
done

echo "[OK] Backup complete. Snapshots retained: $KEEP"
