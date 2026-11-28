# Optional project YAML commit paths

New-note explicitly supports project detection from either Markdown or YAML capsules. A Markdown-only project nevertheless failed at the final Git commit: the fixed path list included its nonexistent YAML path. Canonical note, INDEX and BOOT had already been written and staged; the command returned 1 with a Git pathspec error. A YAML capsule control returned 0.

Only the optional YAML commit-path selection changes. Include that path when it is an existing regular file or is tracked by Git. A Markdown-only project with no tracked YAML path no longer adds a nonexistent pathspec. Git lookup uses literal pathspec interpretation. Already tracked YAML paths, including worktree deletions, stay in the commit path list under the existing behavior. Project detection, generated links, Markdown content, YAML registration and explicit unknown-project handling are unchanged. No new inferred relationships or general project/path validation is added.

The successful Markdown-only case intentionally changes from partial write/error 1 to ordinary note commit/status 0. Existing staged-work deferral is unchanged. This is not a transaction or a fix for symlink targets, later Git staging races, existing malformed YAML, traversal-like project input or other generated paths. A deleted tracked YAML path can still be committed as deleted, as before; that is preserved compatibility, not a new recommendation.

## Verification

One new test covers 48 fixtures: three indexed note types, Markdown-only/YAML-only/both/tracked-deleted YAML shapes, explicit project/tag inference, and empty/preexisting staged work. It checks actual note links and INDEX scope, real index database, unchanged Markdown bytes, YAML registration where present, exact staged-state deferral, ordinary clean commit, and preserved tracked-deletion behavior. Parent 313 fails six Markdown-only empty-index cases. Candidate focused and full suites pass with no fixture faults: 297 modules; unittest 1,136 tests (2 skipped, 2 expected failures); pytest 1,133 passed, 2 skipped and 2 xfailed. A and D frameworks run separately because their combined durations exceed the command budget. Inherited Git configuration unset for hook tests as previously documented.

No live vault, rollout, push or publication.

## Prior baseline-count reconciliation

313 author and QA logs used different 70-fixture sets. Author used five echo-option tokens plus a date-prefixed -n and an ordinary slug: parent 312 had 50 exit-1 failures and five additional date-prefixed default-title assertion failures, total 55. Independent QA used six echo-option tokens (adding -neE) plus safe -x: parent 312 had 60 exit-1 failures and ten successes. Neither original log is rewritten. Both candidate sets passed. The original QA idea-path assertion correction remains in its private original log archive.
