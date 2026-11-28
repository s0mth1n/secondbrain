# CI orphan special-file refusal

The orphan scanner opens Markdown input nonblocking and verifies the opened descriptor is regular before iterating text. A nonregular file produces an incomplete diagnostic and subprocess exit 2. CI now handles any nonzero orphan subprocess status with a failure summary and exits 2 explicitly, saying the remaining checks did not run. This is an intentional early refusal, not continuation into later readers that may also block.

Baseline actual CI with a brain Markdown FIFO: wikilink validation already refused it, then step 2 hung anyway. Evidence records a three-second timeout and explicit process-group kill. Candidate focused tests exercise real brain FIFO, context FIFO and symlink-to-FIFO. All refuse with status 2 and honest early Summary, without reaching step 3. Existing focused CI status/temporary cleanup tests pass. Regular-file behavior is covered by existing full suites, not a new standalone clean end-to-end fixture here.

Ordinary OSError still follows the prior silent skip behavior. Traversal errors, directory-named Markdown, socket-open errors and races can evade this particular nonregular boundary or be skipped; there is no general read-completeness guarantee. Other CI readers, hidden paths and source changes after scanning remain outside scope. The descriptor closes in finally. Closed stdout/earlier allocation failures and existing output bounds are unchanged.

Full 250 modules, four partitions: unittest 1043 (278 + 215 + 234 + 316), 2 skipped, 2 expected failures. Pytest 1040 passed (279 + 215 + 232 + 314), 2 skipped, 2 xfailed. No assertion failures. No live vault, hooks, timers, root deployment or concurrency qualification. Candidate requires independent QA before adoption.
