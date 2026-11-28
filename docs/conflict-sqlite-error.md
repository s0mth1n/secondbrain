# Conflict audit SQLite failures

The CLI now catches `sqlite3.Error` from `audit()` and returns exit 2 with an explicit incomplete-audit diagnostic. JSON keeps the existing errors/warnings object. Text prints an ERROR. This prevents actual malformed SQLite or missing-table errors from producing a traceback exit 1, which CI classifies as a legitimate finding warning.

The direct `audit()` API still raises and closes its connection on failed reads. Missing-index warning 1 and successful finding statuses are unchanged. This is not database repair, catch-all exception handling, or semantic reconciliation. Arbitrary non-SQLite Python failures may still exit 1. A lock can still incur SQLite's default timeout; no timeout change is included.

Qualification uses actual corrupt bytes, an unrelated schema, absent index, empty valid schema, and an actual two-node supersession cycle. Both text and JSON are checked for failure status and source database bytes/mtime stability. No lock, live vault, hooks, timers, concurrency, or root deployment claim.

Full isolated unittest: 1031 tests (555 + 476), 2 skipped, 2 expected failures. Pytest: 1028 passed (553 + 475), 2 skipped, 2 xfailed. Initial unittest B inherited GIT_CONFIG_PARAMETERS hooksPath and had 22 failures / 8 errors; original retained. With the same environment isolation as A it passed unchanged. A combined command's 120-second limit interrupted its later pytest A after unittest B passed. Partial log retained and separate complete pytest A passed.
