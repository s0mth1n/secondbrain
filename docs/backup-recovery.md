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

## History worker deadline

On Linux, the history export runs in a private forked worker. A 60-second wall
deadline covers SQLite source open, online backup and table export, including a
FIFO substituted after preflight. On timeout or handled interruption, the parent
kills and reaps its own worker before removing its owned staging and releasing
the vault lock. The worker closes the inherited vault-lock descriptor. Only the
parent publishes the finished history export; prior destinations survive failure.
No name-based process killing or startup temporary-directory sweep is used.

A Linux parent-death signal kills the worker if its parent disappears. An
uncatchable parent kill or machine failure can leave private mode0700 staging;
it cannot run Python cleanup. This does not promise cleanup after SIGKILL or
power loss. An ordinary SIGTERM/SIGHUP during the monitored worker is handled
for cleanup. The deadline is not a deadline on the later whole-vault tar scan,
lock acquisition or Git bundle step. Fork isolation is for the existing
single-process CLI path, not a new multithreaded service embedding guarantee.
The existing observed-path-replacement checks remain, not arbitrary ABA safety.

## Observed file scan changes

Working-tree tar reads use no-follow, nonblocking regular-file descriptors and
compare device/inode, mode, size, mtime and ctime before and after reading. An
observed path replacement or file/directory change aborts before replacing the
archive. This avoids silently publishing truncated or mixed content from a
known stat/read race. Existing exclusion selection and symlink/hardlink entries
are retained; symlinks are archived as links, never intentionally followed.

This is per-entry observation under the cooperative lock, not a coherent
snapshot of arbitrary external edits across the whole vault. It does not claim
hostile parent-directory/ABA protection, a read deadline on failing storage, or
no changes after an entry's checks finish. An external change can now refuse a
backup that the old tar walk might have published; prior archives remain intact.

## One bounded retry for an observed scan change

The archive helper makes at most two complete attempts, only when the checked
file scan raises its explicit SourceChanged error. It discards the failed
attempt, including its history staging, and starts a fresh online history
snapshot and file scan under the same cooperative lock. A warning reports the
single retry; success reports attempt 1/2 or 2/2. Two detected changes refuse
publication with a clear failure and leave the old archive untouched. Shell
rotation still runs only after successful artifact publication.

A transient atomic editor save or root temporary-file create/remove can recover
on the second attempt. Sustained churn can still refuse every scheduled backup;
this does not silently ignore temp names or weaken any metadata checks.
Existing excluded-directory child writes normally do not alter root metadata,
while creating/removing an excluded root directory does. Exclusions are unchanged.
Corrupt history, permission/storage errors, history timeout and unknown failures
are not retried. Disappearance errors not explicitly classified as SourceChanged
are not retried either. The retry is a fixed count, not an infinite loop or a
whole-operation deadline. It can double history work, scan work and lock hold,
including up to two history-worker deadlines; storage/kernel stalls retain their
previous limits. This remains per-entry observation, not whole-vault external
snapshot coherence.
