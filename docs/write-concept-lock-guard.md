# Legacy concept writer lock entry guard

Actual parent-315 reproduction: write_concept.sh opened write.lock with truncating redirection before validating content. An ordinary lock sentinel was erased. A symlinked lock erased an outside sentinel, then invalid frontmatter refused with status 1 and no canonical note. Validation failure did not undo those writes.

The writer now applies the same bounded lock policy already used by new-note: refuse an observed symlinked .secondbrain directory or symlink/nonregular lock entry with status 3, then open an ordinary or absent lock read-write without truncation and take the existing flock. Existing regular inode and lock coordination remain; no unlink/recreate is used.

Compatibility cost: symlinked state/lock and special lock configurations now refuse before content validation, so error order changes. Read-write open now requires read permission as well as write permission; a write-only lock may fail where it previously opened. Missing/invalid content can still cause other existing temporary-file behavior after acquiring a supported lock. This checkpoint does not repair note-schema validation, destination containment, event logging, stage/commit semantics or other writers.

This is a precheck, not atomic no-follow or inode binding. Entries can change between check and open, and hardlinked regular locks remain accepted. Noncooperating writers, cross-host operation, lock replacement and later note/index/commit failures remain outside scope. No broad security or transaction guarantee.

Three tests cover ten cases: symlink, dangling symlink, directory, FIFO and symlinked state refusals; regular/absent lock with valid and invalid content; and an observed real flock wait. They check sentinel bytes, entry inode, no refused note/event/database, unchanged HEAD/stage, exact successful content and clean real commit. Regular lock bytes remain during wait and afterwards. Parent 315 fails seven assertions and reaches one bounded FIFO timeout; candidate has no timeouts or fixture failures. Full 299-module results: unittest 1,140 tests (2 skipped, 2 expected failures), pytest 1,137 passed, 2 skipped and 2 xfailed. A/D frameworks run separately; inherited Git configuration unset for hook tests as before.

315 QA originals are preserved, including their timeout/split-rerun and stale-label qualifications. Held 314 was never adopted standalone. No live vault, rollout, push or publication.
