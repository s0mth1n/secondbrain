# Remove dead plumbing without removing capabilities

2026-11-11. Scoped code cleanup requested alongside recall work. No saved note, raw capture, revision, access log, history or external account is modified.

## Removed

- 27 unused `VAULT_PATH`, `VAULT_ROOT` and `VAULT` assignments in ten shell scripts. A repository-local token/reference scan showed each removed variable was only assigned, never read, exported, sourced or passed to a subprocess. Variables actually used by those scripts remain.
- Uncalled `null_betweenness` in `graph-health.py`. Repository-wide code, tests and documentation search found no caller. Its percentile loop was an unfinished placeholder always returning zero. The working null-model calculation inside `analyse`, and the used `percentiles` function, remain unchanged. A repeated sigma assignment with identical arithmetic was removed too.
- Uncalled access-log schema/writer helper in `heat.py`. `heat.report` opens read-only, deliberately does not create a telemetry table, and existing missing-log behavior stays unchanged. The opt-in writer in search and its table/index contract remain. No existing telemetry is erased.
- Two unused imports (`os` in the legacy proxy and `Tuple` in the link suggester).

## Intentionally retained

Backward-compatible search and incremental-index wrappers remain because their command paths are contracts, even when the implementation delegates. Optional telemetry, graph analysis, temporal search and migration/repair tools are not deemed useless merely because optional or old. The standalone legacy HTTP proxy is not used by the current integration/install flow, but it still exposes a distinct command, so lack of callers alone is insufficient reason to delete it. Shared frontmatter helpers remain to avoid breaking possible library callers. No feature removal is hidden in this cleanup.

## Validation

All shell files pass `bash -n`; all execution Python files compile. Default regression suite: 207 passed, 2 optional contract checks skipped, 2 pre-existing expected failures, 77 subtests passed. Graph analysis before/after outputs were compared on eight synthetic graph/scope combinations (1/3/5/8 nodes, knowledge/all projections, fixed rewiring parameters), with identical dictionaries. Existing read-only heat and missing-log tests pass. These checks are not a claim every optional command has installed-client validation.

Source evidence is the repository at metrics commit 99d668c: removed symbols have no code/test/documentation callers, and their active replacements are retained. This cleanup does not address the separate false-return retrieval defect; runtime recall candidates remain a separate review.
