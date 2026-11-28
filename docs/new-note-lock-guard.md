# Recheck new-note destination after acquiring its writer lock

Actual synthetic same-slug writers queued behind the existing store lock both passed the pre-lock absence check.302 then allowed both to return0 and commit: the second overwrote the first canonical note while INDEX retained the first title. The real-flock assessment is retained. No live vault was touched.

303 repeats the existing file-exists check immediately after acquiring the cooperating writer lock, before directory/title/project/note/index/commit work. The later writer sees the first writer's completed note and returns the existing Already exists/1 result. The early check remains for fast ordinary duplicate refusal. No new exit contract or rollback is introduced.

Two tests use a wrapper that marks arrival then execs the actual flock, so both contenders demonstrably pass preflight and wait on the lock held by the fixture. Same slug: exactly one0 and one1, winner note bytes/title and INDEX label agree, loser prints no Created, exactly one new commit, scoped tree clean. Different slugs: both succeed, both labels/files retained, exactly two new commits. Baseline302 fails same-slug assertions; candidate passes. Full286modules1115unittest1112pytest passed,2expectedfailures/xfails and2pytestskips. Inherited Git-config exclusion unchanged. No candidate failures, fixture faults or timeouts.

Consumer audit: sb note and sb learn directly invoke new-note.sh; duplicate1/Already exists behavior was already exposed by the early check. This only makes queued cooperating duplicate invocations receive that same refusal instead of overwriting. No change to302stderr-only/0partial INDEX status contract.

Cooperating writers using this lock only. Noncooperating writers can still race after recheck; symlink/directory/special-file destination behavior, pre-lock staged-work snapshot, path containment checks, external filesystem changes, partial updates/index refresh/commit and writer crashes remain. It is not an exclusive-create primitive, cross-host lock, filesystem snapshot or atomic note+index+commit transaction. No live vault, hooks/timers, publication or rollout.
