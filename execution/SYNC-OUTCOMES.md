# Reading periodic sync outcomes

Exit zero alone is not proof of a snapshot. Parse the `SYNC_RESULT ` JSON
record when present. Absence of a record is unverified, not success, including
supervisor, lock acquisition, shell startup and interrupted-process failures.

- `snapshot: committed` or `unchanged`: a valid HEAD and matching index tree plus clean effective worktree were
  observed. Committed also requires a changed HEAD with the exact pre-commit
  staged tree. `head` is that commit. Retrieval `ok` means the pre-CI refresh completed; `failed`
  means freshness is not confirmed and exit code is 4.
- `snapshot: skipped`: no snapshot attempt; `reason` is `staged_work` or
  `git_index_lock`. Retrieval was not attempted. Exit remains 0 for compatibility.
- `snapshot: refused`: CI returned FAIL or an unknown code. Exit remains 2.
- `snapshot: unverified`: a Git/shell operation failed or effective snapshot verification did not
  establish the requested result (exit 5), with a phase-specific
  reason. This is never an assertion that no commit exists. A hook or another
  Git writer may have changed HEAD, the index or the worktree. Exit is the
  failing command's code. `index: retained` means sync did not roll back or
  reset staged work, not that arbitrary hooks left the index unchanged.

CI PASS and WARN still allow commits. FAIL and unknown codes still refuse them.
No outcome changes the existing staged-work guard. No automatic reset, cleanup,
restaging or retry is performed after commit failure. Later runs skip staged
work even if a previous sync originally staged some of it.

## Recovery after commit failure

Keep the index and worktree. Inspect `git status`, `git diff --cached`,
`git diff` and recent HEAD/reflog changes before deciding what belongs to which
workflow. Check the failing hook or Git error. Do not infer ownership from a
previous failure record or assume all staged paths belong to sync. Let the
owning workflow finish or explicitly decide how to preserve and unstage its
work. Then invoke sync again. This document intentionally supplies no automatic
reset command: it could erase someone else's staging choices.

Cooperative vault writers share the lock, but external Git/editor processes
and arbitrary hooks do not become safe merely because sync holds it.

Hooks that change the staged tree, reset HEAD or leave worktree changes can
produce unverified even when Git itself returned success. An extra post-hook
commit is accepted only if final HEAD still has the exact intended tree, the
index matches and the worktree is clean. Verification is observational, not
a guarantee against future external writers.
