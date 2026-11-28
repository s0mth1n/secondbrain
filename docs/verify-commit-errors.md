# Verification commit failure reporting

Parent 323 verify-note.sh suppresses a failed Git commit and still reports committed success with status 0. A real rejecting pre-commit hook reproduced this: the note was stamped and staged, HEAD did not move, the hook diagnostic was hidden, and the script announced success.

The selected-note diff now distinguishes 0 (nothing selected to commit), 1 (selected change), and other statuses (inspection failure). Inspection failures return their status without attempting a commit. Commit failures return Git's status and report that the verification was stamped but the commit failed; Git stderr is no longer hidden. The committed-success message is printed only after Git reports success. A rejecting hook's own exit 23 becomes Git's exit 1, which is the status propagated. An injected Git commit status 45 remains 45, as does selected-diff status 42.

This changes false status-0 success into nonzero after effects. A failed commit can leave the canonical note stamped and staged, and hooks may have their own side effects. There is no rollback, transactional protection, shared writer lock, no-effects guarantee or guarantee against a misleading external Git implementation. Existing staged-work deferral is still status 0 after stamping; Git-observation errors are still nonzero after stamping. Earlier stamp/parser/path/race behavior remains unchanged.

One new test covers a real rejecting pre-commit hook, selected-diff error, injected commit error, and genuine success. Failure cases assert exact status, no committed-success message, unchanged HEAD, exact staged note and stamped staged blob; the diff-error path asserts no commit attempt, and the hook case verifies its diagnostic remains visible. Parent 323 fails the three error cases and passes success; candidate passes all four. No fixture faults or candidate failures.

Full 307-module results: unittest 1,151 tests (2 skipped, 2 expected failures); pytest 1,148 passed, 2 skipped, 2 xfailed. Four partitions with inherited hook Git configuration unset. No live vault, rollout, push or publication. Independent exact-candidate review required before local adoption.
