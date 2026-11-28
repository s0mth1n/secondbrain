# Indexed graph CI operational status

CI step 10 captures the indexed graph subprocess status and merged diagnostic stream. An unexpected nonzero status now sets error 2 and continues to work-tree reporting and the final summary. Normal successful reports keep their previous classification. Missing DB is still warning 1; unresolved edges and institutional islands remain errors 2.

Baseline on an actual corrupt DB with revision 255: step 8c says ERROR, step 9b says FAIL, but the unguarded step 10 command substitution aborts CI with traceback exit 1 and no summary. This change preserves the earlier error class instead of replacing it with a shell abort.

The Python query logic and SQLite connection mode are untouched. Raw traceback text is now in captured stdout, with stderr merged; cross-stream ordering is not promised and tracebacks are not rewritten. SQLite lock timeout, same-vault concurrency, hooks, timers, live vault, and root deployment are not qualified. No claim that every other CI stage is fail-closed: other unguarded subprocesses and file-read skips remain.

Focused qualification: actual corrupt bytes, unrelated schema, absent DB, valid empty schema, actual unresolved edge, and an earlier synthetic conflict error plus corrupt DB. Final status/summary, empty stderr, report cleanup, and source bytes outside Git unchanged were checked. Other tools and graph dependency were stubbed in this focused matrix, not counted as end-to-end domain qualification.

Full 242 modules: unittest 1032 (507 + 525), 2 skipped, 2 expected failures. Pytest 1029 passed (506 + 523), 2 skipped, 2 xfailed. No assertion failures in these revision 256 full runs. Revision 255's initial inherited-hooks environment failures and interrupted partial pytest run remain in cumulative evidence.
