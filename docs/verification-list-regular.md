# Verification triage regular-source observation

Parent 327 --list opens every discovered Markdown leaf and blocks on a FIFO named feed.md, preventing even ordinary notes from reaching the review queue. A process-group-bounded two-second synthetic assessment reproduced the hang after only the queue heading.

The list scanner now stats each candidate before opening and skips observed nonregular sources. A stat OSError joins its existing unreadable-source skip policy. Regular files and live symlinks to regular files retain their prior behavior, including reading an outside regular target. This is not containment and does not close stat/open replacement races, reject ancestor symlinks or hardlinks, or change the mutating verifier path.

Skipped entries remain silent. If every source is skipped the legacy status-0 all-verified banner still prints, despite no verification being established for those entries. This adverse consequence is explicitly retained, not claimed as a completeness or authenticity guarantee. The queue remains best-effort with the existing 4000-character limit and frontmatter/verification rules. The patch only keeps an observed special source from blocking the scan.

Two new tests cover a mixed fixture with ordinary and outside-linked unverified notes, a genuinely verified control, FIFO/FIFO link, device link, dangling link, loop, directory and directory link; and an all-skipped FIFO fixture. They check exact ordinary queue/count, excluded special entries, unchanged regular sources/FIFO/dangling state, no Git/runtime directory creation and the retained all-skipped status-0 banner. Both parent tests time out with bounded process-group cleanup; candidate passes. No fixture faults or candidate failures.

Full 311-module results: unittest 1,156 tests (2 skipped, 2 expected failures); pytest 1,153 passed, 2 skipped, 2 xfailed. Four partitions with inherited hook Git configuration unset. No live vault, rollout, push or publication. Requires independent exact-candidate review before local adoption.
