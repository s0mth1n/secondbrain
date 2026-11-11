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

# 3. Optional off-box copy.
if [[ -n "${SECOND_BRAIN_BACKUP_REMOTE:-}" ]]; then
    remote="$SECOND_BRAIN_BACKUP_REMOTE"
    case "$remote" in
        /*) mkdir -p "$remote" && cp "$BUNDLE" "$TARBALL" "$remote/" && echo "[OK] Copied off-box to $remote" ;;
        *)  if command -v scp >/dev/null 2>&1; then
                scp -q "$BUNDLE" "$TARBALL" "$remote" && echo "[OK] Copied off-box to $remote"
            else
                echo "[WARN] scp unavailable; could not copy to $remote" >&2
            fi ;;
    esac
fi

# 4. Rotate.
for kind in bundle tar.gz; do
    mapfile -t old < <(ls -1t "$BACKUP_DIR"/secondbrain-*."$kind" 2>/dev/null | tail -n +$((KEEP + 1)))
    if [[ ${#old[@]} -gt 0 ]]; then
        rm -f "${old[@]}"
        echo "[INFO] Pruned ${#old[@]} old $kind snapshot(s) (keep $KEEP)"
    fi
done

echo "[OK] Backup complete. Snapshots retained: $KEEP"
