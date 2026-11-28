# Verification relative target anchoring

Parent 334 stamps a relative explicit target using the caller's current directory, then runs Git with -C vault against that same relative string. From brain/notes, verify sample.md therefore stamps brain/notes/sample.md but stages/inspects vaultroot/sample.md. A tracked root namesake reproduced status 0 with HEAD unchanged and the actual stamped note left dirty.

After resolution and before Git observation/stamping, a relative resolved target is now prefixed with the caller's PWD. Git and the stamp refer to the same lexical absolute path. This deliberately does not realpath symlink targets or introduce containment restrictions. It preserves existing link semantics, including stamping a symlink referent while Git selects only the symlink path and can leave the referent uncommitted. Existing outside-path behavior, races, shared-lock absence and in-place I/O limits remain.

One new test covers a missing vaultroot namesake, a tracked root collision, a dotdot relative path, a literal bracket filename and a regular-file symlink. Ordinary cases assert exact stamped-note commit, clean worktree, unchanged root collision and retained body; the symlink control explicitly asserts unchanged link and retained referent-dirty residual. Parent 334 fails the ordinary relative-target cases, candidate passes all five. No fixture faults or candidate failures.

Full 318-module results: unittest 1,164 tests (2 skipped, 2 expected failures); pytest 1,161 passed, 2 skipped, 2 xfailed. Four partitions with inherited hook Git configuration unset. No live vault, rollout, push or publication. Independent exact-candidate review required before local adoption.
