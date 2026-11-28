# Verifier line-framing refusal

Parent 324 accepts physical line breaks in --by and interpolates them into frontmatter. A synthetic verifier containing LF followed by a root truth_state line produced an extra root field between the by value and at timestamp, then committed with status 0. The malformed verification entry is not faithful to the intended verifier identity.

Before opening the resolved note, the Python stamp step now refuses C0 controls, DEL, NEL and Unicode line/paragraph separators in the verifier, returning 2 with a diagnostic. This follows the existing title/tag single-line policy. The first Git staged-state observation has already run, but the rejected verifier does not read, stamp, stage or commit the note. Target resolution still precedes this check. No path/lock/transaction or permission-safety change is claimed.

This is a bounded framing refusal, not a complete YAML scalar encoder. Single-line colon/hash/quote/bracket semantics, the existing empty/default verifier behavior, substring/root metadata parsing and in-place stamp behavior remain unchanged. Ordinary human/test input keeps its prior spelling and successful commit path.

One new test covers nine fixtures: LF with a root-field payload, CR, tab, another C0 control, DEL, NEL, LS, PS and an ordinary verifier. Rejected fixtures assert exact status 2/diagnostic, no stdout, byte-identical note and unchanged HEAD/index/worktree. The ordinary fixture verifies the by line and successful commit. Parent 324 fails the eight refusals, ordinary succeeds; candidate passes all nine. No fixture faults or candidate failures.

Full 308-module results: unittest 1,152 tests (2 skipped, 2 expected failures); pytest 1,149 passed, 2 skipped, 2 xfailed. Four partitions, inherited hook Git configuration unset. No live vault, rollout, push or publication. Independent exact-candidate review is required before local adoption.
