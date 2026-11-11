# Scoped index rebuild: preserve retrieval and metadata on failure

Reviewed source and synthetic experiments on 2026-11-11.

## Observed problem and scope

The database contains both derived retrieval tables (`vault`, `nodes`, `edges`) and persistent metadata (`revisions`, opt-in `access_log`, potentially other application tables). Deleting or swapping the whole database is not a zero-loss rebuild.

The earlier scoped rebuild preserved metadata on success, but dropped/recreated its derived tables before the explicit data transaction. A synthetic failure on the second note upsert left zero indexed nodes instead of the previous three. Source Markdown and metadata survived; a successful retry recovered retrieval. A concurrent reader could see the empty index during that replacement.

## Change

Connection PRAGMAs are configured before starting an explicit `BEGIN IMMEDIATE`. Schema replacement and every note upsert now share that transaction. A separate internal schema helper creates derived tables without changing connection safety settings or committing. Success publishes the complete new derived view; an exception rolls back to the previous committed view. The connection closes in a `finally` block, including setup errors and interrupts.

The same database file is retained. Unrelated tables, indexes and autoincrement sequences are untouched. SQLite serializes concurrent database writers; a metadata writer can wait for the rebuild and then commit its own write without a database-file-swap race. Readers in WAL mode can continue reading the previous committed index while the rebuild is active.

Why more than a bare `BEGIN`: the older `init_db` also set `PRAGMA synchronous`, which cannot be changed inside a transaction. Foreign-key mode must also be set before the transaction. The internal schema helper separates those concerns; incremental paths keep using the existing connection-configuration entry point.

## Validation

Ten original synthetic tests cover:

- Successful changed-note rebuild with exact preservation of revision rows, access-log rows, custom metadata/indexes and autoincrement sequence, plus unchanged source bytes.
- Failure on the second upsert, rollback and connection closure, followed by a successful retry.
- Injected failures after each destructive DDL stage and during schema creation.
- A separate reader during rebuild seeing the old complete view, then the new view after commit.
- Another writer holding the SQLite writer slot: rebuild fails without table replacement.
- Another metadata writer waiting during rebuild, then successfully recording its write.
- `KeyboardInterrupt` rollback.
- Killing a separate process during rebuild, so Python cleanup cannot run, followed by recovery of the previous committed view.
- Two simultaneous rebuild processes finishing with the complete index and metadata.
- First-build failure leaving no partial derived schema, followed by successful retry.

The pre-fix implementation fails the DDL/upsert/interrupt/process-death/reader regressions. These tests cover injected/process failures under the test filesystem, not disk destruction, corrupt storage, hardware power-loss guarantees or every SQLite failure mode.

## Sources and limits

SQLite's transaction documentation states that DDL/write commands run in automatic statement transactions unless an explicit transaction spans them; `BEGIN IMMEDIATE` acquires the write transaction and can fail if another writer holds it. WAL permits concurrent readers with one writer:

- https://sqlite.org/lang_transaction.html
- https://sqlite.org/lang_droptable.html

This change provides an atomic derived-table replacement, not a snapshot of the Markdown filesystem. Files changed externally during the scan can still require another rebuild. It does not add a cross-machine lock, provenance export, backup, encryption, durable history migration or automatic fact changes. SQLite's existing WAL/NORMAL settings remain unchanged; do not interpret the tests as a new hardware power-loss guarantee. Long rebuilds still hold the database writer slot and may make concurrent writes time out. Existing caller retry/fallback behavior is unchanged.

Graph validation without `networkx` is a separate policy question: current validation explicitly warns and exits 1, rather than reporting a complete pass. It cannot perform the graph check in that environment. No graph-gate policy change is included here.
