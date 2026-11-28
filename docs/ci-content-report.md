# CI content report stream handling

Step 8 marker checks now consume the full content report with awk before deciding whether PLACEHOLDERS, ISLANDS or STUBS are present. The island and stub display filters also consume the full stream while printing at most 5 and 10 rows. Existing regex matching, indentation and report semantics remain unchanged.

Distinct actual baselines use 1200 long-name Markdown notes in each shape: island-only caused revision 268 to abort 141; stub-only falsely passed 0 instead of warning 1; placeholder notes falsely passed 0 instead of error 2. Frontmatter comment links provide incoming links without body links, avoiding an orphan confound. Candidate returns 1/1/2, counts 1200, prints 5 islands/10 stubs or all 1200 placeholders, and reaches later checks and Summary. Other domain checks are stubbed in the focused fixtures. This does not establish a universal timing/size threshold or full end-to-end graph qualification.

Existing report memory and placeholder output are unbounded. Closed stdout, missing commands, reader/traversal gaps, concurrent mutation, hooks, timers and general CI completeness are not fixed. Awk was already required. Prior measured full-CI scaling limits remain relevant; these focused fixtures do not replace the earlier 94.9-second 1200-note measurement.

Full 255 modules, four partitions: unittest 1048 (336 + 272 + 227 + 213), 2 skipped, 2 expected failures. Pytest 1045 passed (334 + 273 + 227 + 211), 2 skipped, 2 xfailed. No assertion failures. No live vault, concurrency or root deployment qualification.
