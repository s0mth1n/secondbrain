# Verification triage root-field scope

Parent 326 --list treats an indented metadata.verified value as the note's verification status. A synthetic note with nested verified: nested-value before root verified: [] was omitted from the review queue, and the command reported that all notes were verified. A nested-only field can hide a note too.

The list scanner now recognizes verified only at column zero, matching the stamp step's root-field scope. It leaves nested metadata and block-scalar text out of the root status decision. Root inline and existing block-list verification forms retain their prior behavior; absent root verification still means unverified. This one-condition repair does not parse YAML, authenticate verification entries or make the queue exhaustive. The 4000-character read limit, unreadable/frontmatter skip policy, inline comments/flow/duplicate-root semantics and child-line rules remain. Other scanner nonregular-source handling is unchanged.

One new test runs explicit --list and no-argument list mode over seven source fixtures: nested before root empty, nested after root empty, nested-only, tab-nested, block-scalar text, genuine root inline verification and genuine root list verification. It checks the exact five unverified entries/count, excludes the two verified controls, retains all source bytes and creates neither Git nor runtime directories. Parent 326 fails because nested-before is omitted; candidate passes. No fixture faults or candidate failures.

Full 310-module results: unittest 1,154 tests (2 skipped, 2 expected failures); pytest 1,151 passed, 2 skipped, 2 xfailed. Four partitions with inherited hook Git configuration unset. No live vault, rollout, push or publication. Independent exact-candidate review required before local adoption.
