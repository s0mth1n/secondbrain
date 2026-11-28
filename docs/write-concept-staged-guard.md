# Concept writer staged-work deferral

Parent 317 committed an unrelated user-staged review.txt together with a generated concept. The commit used the whole Git index. Actual source bytes from the staged private draft appeared in HEAD under the note-creation commit message.

The writer now remembers staged work observed before lock setup and again after taking the lock. Either observation defers auto-staging and auto-commit after the canonical write, event log and index refresh. It returns 0 with an explicit deferral diagnostic. This follows the existing new-note policy: an entry-time deferral is not cleared when staged work is later removed.

When both observations are clear, auto-commit is limited to the note, BOOT and event-log paths. Only existing regular or tracked generated paths are selected, avoiding a new missing-optional-path failure when the event log is under the legacy HOME-based location instead of VAULT_DIR. Tracked deletions remain included. The generated-path selection does not stage unrelated files. Later unrelated staged work therefore stays staged instead of being included in the generated commit.

One test covers seven workflows: entry-time unrelated/BOOT staging, lock-wait unrelated/BOOT staging, entry-time staging removed while waiting, ordinary empty index, and unrelated staging injected at the later git-add boundary. It checks actual canonical content, event/database, exact staged entries/BOOT blob, no commit on deferral, clean ordinary commit, and preservation of late unrelated staged bytes without including them in HEAD. Parent 317 fails six cases. Initial six-case focused run passed, then the seventh later-stage case was added and the full focused module passed. No fixture faults or full candidate failures.

Full 301-module verification: unittest 1,142 tests (2 skipped, 2 expected failures); pytest 1,139 passed, 2 skipped and 2 xfailed. A/D frameworks run separately; inherited Git configuration unset for hook tests as before.

Compatibility cost: previously staged work no longer auto-commits with the concept; a note can be saved/indexed/event-logged but left uncommitted with status 0. Same-generated-path changes or staging after the checks can still be included or disturbed. This is not an index transaction or general concurrent-Git protection. Legacy HOME/VAULT destination mismatch, suppressed add errors, missing outputs, path/symlink policies, commit failures and earlier writer residuals remain. No live vault, rollout, push or publication.
