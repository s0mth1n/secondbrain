# Large indexed graph report classification

Step 10 now uses whole-stream awk membership checks instead of grep -q pipelines for its four report markers. With pipefail, a large report and early grep exit could SIGPIPE the producer and make a present marker look absent. Baseline 265 actual SQLite reports with 2500 unresolved edges, 2500 islands, or both could end with clean status 0. This is pre-existing behavior, distinct from revision 265's final worktree display fix.

Focused actual database tests cover those three large shapes. Candidate classifies them error 2, includes the actual 2500 counts, reaches Summary, cleans temporary reports and preserves source bytes outside Git. Other domain checks are stubbed in this focused test; existing full tests cover ordinary step 10 statuses. Report text and regex marker semantics remain unchanged. Parsing still scans each marker separately; output and memory are unbounded and no universal size/latency claim is made.

Related early-close pipelines remain in orphan output (head 20), frontmatter output (head 20), island/stub marker checks and truncated output (head 5/10). They are catalogued for separate bounded work, not fixed or claimed safe here. Closed stdout, external process failures, concurrent mutation and broad CI completeness remain outside this change. Existing awk runtime dependency is now used for these predicates too.

Full 252 modules, four partitions: unittest 1045 (231 + 328 + 282 + 204), 2 skipped, 2 expected failures. Pytest 1042 passed (229 + 326 + 283 + 204), 2 skipped, 2 xfailed. No assertion failures. No live vault, hooks, timers, concurrency or root deployment qualification.
