# Local backup and history recovery

`execution/backup-vault.sh` creates a Git bundle and a private working-tree
archive. Run it yourself with an approved vault/destination. Installing this
code does not run a backup, copy anything off-device or enable a timer.

The archive now preserves two persistent sidecar tables at
`.secondbrain/vault.fts5.db`:

| State | Why it is preserved or excluded |
| --- | --- |
| `revisions` | Write provenance: path, byte revision, operation, actor, source and time. A note rebuild cannot recreate this history. |
| `access_log` | Opt-in retrieval-return telemetry used by `sb heat`: selected source path and time. Current search stores NULL query text; legacy databases may contain query strings, which are retained as private history. Rebuild cannot recreate access events. |
| `vault`, `nodes`, `edges` and FTS shadow tables | Derived search/graph data, not backed up in the history sidecar. Rebuild from restored files. This avoids accidentally archiving raw indexed content through a whole-database copy. |
| Other sidecar tables/files | Not included. This is an explicit two-table allowlist, not a general persistent-state backup. |
| Raw captures, transcript checkpoints, promotion claims/decision ledger, harness configuration and hook state/logs | Remain excluded with the rest of `.secondbrain`. No new transcript or secret-store backup is enabled. Recovered notes do not restore promotion receipts or raw-capture lifecycle state. |

The working-tree selection otherwise stays the same, including uncommitted
notes and Git metadata, excluding `.venv`, `.ruff_cache`, `__pycache__`,
`.secondbrain` and `.tmp` anywhere in the tree. It is not a secret scanner:
private material already placed in normal working-tree files remains part of
that existing selection. Backups are not encrypted. New directories use the
private umask and generated archives use mode0600. Protect the destination,
including any already-configured optional copy target, as private user data.
No new target or credential is selected by this change.

## Snapshot and failure boundaries

The helper takes the same local `write.lock` used by store operations while
it snapshots SQLite and scans working-tree files. SQLite's online backup API
captures committed WAL data consistently, then exports only the two tables,
indexes and AUTOINCREMENT counters. It never tars the live DB/WAL. Temporary
SQLite copies are private and removed after use. Snapshot failure or corrupt
history aborts rather than reporting a successful history-free backup. Files
are staged before publication; pre-publication failure leaves prior backups
and rotation untouched. The two final artifact renames are not an atomic
pair across crashes.

This can hold cooperating note writers for the duration of a large archive.
It is a POSIX, one-machine boundary, not a multi-machine filesystem snapshot.
External editors, Git changes and access-log writers do not take that lock.
Access rows reflect one coherent SQLite snapshot, not necessarily the end of
the file scan. The Git bundle is made separately, so it is not the same instant
as the working-tree snapshot. File deletion/rotation, storage failure and
hardware power-loss guarantees are not improved by merely having a backup.
Existing nonregular history DB paths (including directories, FIFOs and
symlinks) and symlinked sidecar paths are refused before opening SQLite; this is not a hostile-filesystem
sandbox against concurrent parent-directory replacement.

## Restore and continue

1. Restore the working-tree tarball into a new private directory. Do not overlay
   a live vault or extract an untrusted archive. The restored sidecar initially
   contains history only, not usable search tables.
2. Run `python3 execution/indexer.py --rebuild <restored-vault>` using a trusted
   copy of the project code. Rebuild creates derived tables and preserves the
   restored `revisions` and `access_log`.
3. Inspect `sb rev`, history and actual note text before making a new edit.
   Subsequent revision-checked writes append new history to the restored DB.

A sparse or non-Git vault still gets a working-tree archive, without a Git
bundle. Missing sidecar DB means no history exists to export; no empty search
index is claimed. `--verify` checks only the newest Git bundle, not archive
restore, content completeness or off-device safety. Synthetic tests exercise
restore/rebuild/continued writes, committed WAL rows, source-writer blocking,
private contents/exclusions and failure cleanup; they are not a real-user
restore or external-destination test.
