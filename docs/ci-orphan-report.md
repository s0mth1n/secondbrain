# CI orphan report display

The step 2 orphan list now consumes the full report with awk while printing the first 20 rows. Previously echo piped to head could SIGPIPE under pipefail, aborting CI with status 141 before later checks and Summary. Baseline 266 reproduces this with 1199 actual orphan notes among 1200 long-name Markdown notes.

Focused tests use those real note files and the actual orphan scanner, with other domain checks stubbed. They verify count 1199, exactly 20 displayed paths, later steps and final Summary, status 2, semantic staged entries unchanged and temporary reports cleaned. Prior synthetic conflict statuses 0/1/2 all end 2 because actual orphans are error findings. Ordinary smaller/empty report behavior remains covered by existing suites.

This change does not fix the frontmatter output head pipeline or island/stub grep-q/head patterns. They remain separate work requiring actual controls. Orphan read/traversal gaps, broad CI completeness, closed stdout, external command failures, races and unbounded report memory are unchanged. Existing awk dependency is used for another display filter; the scanner still collects the entire orphan report before display.

Full 253 modules, four partitions: unittest 1046 (223 + 224 + 339 + 260), 2 skipped, 2 expected failures. Pytest 1043 passed (223 + 222 + 337 + 261), 2 skipped, 2 xfailed. No assertion failures. No live vault, hooks, timers, concurrency or root deployment qualification.
