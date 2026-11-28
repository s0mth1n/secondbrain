# CI frontmatter report display

Step 4 now consumes the full frontmatter report with an awk filter while printing the first 20 lines matching the existing two-space prefix. Indentation and matching rules remain the same. The previous grep/head pipeline could SIGPIPE and abort CI with status 141 before later checks and Summary.

Distinct actual baseline: 1200 linked long-name Markdown notes have invalid type metadata, so the orphan stage is not the cause. Revision 267 aborts 141; candidate reports 1200 frontmatter errors, prints 20 error rows, reaches step 10 and Summary, and ends 2. Focused tests run the actual frontmatter check with other domain checks stubbed, compare staged-entry semantics and report cleanup, and cover synthetic prior conflict classes 0/1/2. This is separate from earlier orphan and worktree fixes.

Step 8 island/stub grep-q/head patterns remain unchanged. Closed stdout, missing commands, concurrent mutation and broad CI completeness are not fixed. Full frontmatter report memory remains unbounded; the existing awk dependency is used in another display filter. This is not parser/schema semantic work.

Full 254 modules, four partitions: unittest 1047 (279 + 216 + 235 + 317), 2 skipped, 2 expected failures. Pytest 1044 passed (280 + 216 + 233 + 315), 2 skipped, 2 xfailed. No assertion failures. No live vault, hooks, timers, concurrency or root deployment qualification.
