# Distinguish Git observation errors from staged work

318 was held and never adopted. Independent QA reproduced a non-Git vault that returned 0 with a staged-work deferral message. Parent 317 returned 128 after its canonical write. The new checks had treated every nonzero git diff status as staged work, including status 129 from an invalid repository. That false success is not accepted.

319 classifies diff status 0 as empty, 1 as staged, and any other status as a remembered Git observation error. The error remains remembered even if a later observation is clear or reports staged work. Existing content and lock failures retain their earlier diagnostic/exit ordering. After a valid canonical write, an observation error produces a truthful nonzero failure and does not attempt auto-staging/commit. A nonrepository retains legacy status 128 through repository validation; an injected Git observation error in a valid repository retains its observed error status. The canonical note/event/index can already have been written, so this is not a no-effects failure or transaction.

The useful staged-work deferral and path-limited commit remain. Genuine staged work returns 0 with the explicit deferral message and unchanged stage/HEAD. This does not protect later changes to the same generated paths or other concurrent Git mutations.

## HOME/VAULT scope qualification

The path selection added in 318 intentionally widens success for a legacy HOME/VAULT mismatch. Event logging still goes under HOME/secondbrain/.work, while Git works in VAULT_DIR. Parent 317's combined git add failed on the nonexistent vault event path, often leaving note and BOOT uncommitted at status 0. The replacement selects existing/tracked generated paths and commits note/BOOT at status 0, while the event remains outside that vault and uncommitted. This is now explicitly tested and documented as a commit-scope change, not unchanged legacy behavior or a fix for the location mismatch. No external event path is added to the commit.

Two new tests cover nonrepository, invalid content in nonrepository, injected entry/postlock Git errors, entry error followed by a staged report, and the HOME/VAULT mismatch. They check nonzero truthful outcomes, preserved existing HEAD/stage, saved-note partial state, no false deferral/commit claim, and exact generated commit paths in the mismatch case. Held 318 fails four assertions. No 319 fixture faults or full candidate failures. Full 302-module results: unittest 1,144 tests (2 skipped, 2 expected failures); pytest 1,141 passed, 2 skipped and 2 xfailed. A/D frameworks run separately; inherited Git configuration unset for hook tests as before.

Original 318 source, QA report/probe/logs and its false-success finding remain in the cumulative private checkpoint. Main stays adopted 317 pending exact replacement approval. No live vault, rollout, push or publication.
