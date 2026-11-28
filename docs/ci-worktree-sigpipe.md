# CI worktree display SIGPIPE

The final worktree display now uses an awk filter that consumes the whole git status stream while printing only the first ten rows. The previous head pipeline could close its input early, causing git status to receive SIGPIPE under pipefail. Baseline revision 264 with 2000 staged, modified long-name files returned 141 and omitted the final Summary despite already recording errors.

Focused qualification uses 2000 real staged entries and prior conflict statuses 0, 1 and 2, with other domain checks stubbed. All retain their intended final class, reach Summary and print ten worktree rows. Semantic staged entries are unchanged. An initial assertion that raw Git index bytes remain unchanged failed because git status refreshes stat cache; that failed log is retained and the assertion was corrected to compare ls-files --stage -z, not to claim byte-for-byte index immutability.

This is only the final worktree display pipeline. Other head pipelines, closed stdout, git execution failure, concurrent worktree changes and broad CI completeness are not fixed. It scans all status output rather than stopping consumption after ten rows; output remains limited to ten rows. No repository file content is changed by the fix.

Full 251 modules, four partitions: unittest 1044 (335 + 271 + 226 + 212), 2 skipped, 2 expected failures. Pytest 1041 passed (333 + 272 + 226 + 210), 2 skipped, 2 xfailed. No assertion failures in candidate full runs. No live vault, hooks, timers, concurrency or root deployment qualification.
