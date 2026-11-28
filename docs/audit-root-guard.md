# Edge audit root guard

The standalone edge audit refuses a missing or non-directory input root with exit 2 and an incomplete-audit diagnostic on stderr. Before this guard an absent directory returned exit 0 and printed that zero edges satisfied policy, although no directory was scanned.

Existing empty directories and symlinks to directories still return clean. Focused tests cover missing path, regular file, dangling symlink, FIFO, empty directory, and directory symlink. A FIFO input is rejected without opening it. This is only a root-type guard, not race-safe traversal, complete unreadable-tree detection, or a new symlink policy.

CI's edge-audit wrapper still treats every nonzero audit status as a warning. This change does not claim end-to-end fail-closed CI for edge operational errors; a separate status-contract change would be needed. Python read/traversal exceptions can also still exit 1. No semantic edge-policy rules changed.

Full 243 modules: unittest 1034 (517 + 517), 2 skipped, 2 expected failures. Pytest 1031 passed (515 + 516), 2 skipped, 2 xfailed. No assertion failures in revision 257 full runs. No live vault, root deployment, hooks, timers, or concurrency qualification.
