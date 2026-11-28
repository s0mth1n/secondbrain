# Relaxed search shortlist plane priority

A multi-term search first tries all terms, then may add OR-relaxed candidates.
The relaxed SQL shortlist now uses the existing state/plane priority before its
BM25 score and path tie-break, rather than BM25 alone. This matches the final
merge's preference for institutional, then procedural, then other planes in
the default non-temporal search. It prevents high-scoring meta candidates from
consuming the relaxed candidate cap and hiding an institutional result that
would otherwise rank first. Equal-score relaxed rows now use path order before
the cap; strict SQL shortlist ordering is unchanged.

The candidate cap remains `limit * 3`, with final direct results capped at
`limit`. Existing strict-path retention, relaxed relevance floor, filters,
status policy, graph expansion and explicit include controls are unchanged.
There is no refill or broader candidate guarantee. In particular, the existing
opt-in temporal re-ranking happens after candidate selection, so this is not a
guarantee of globally best temporal scores, nor a general prefix-stability
promise across limits. Mixed strict/relaxed queries still use their existing
relevance floor. Plane priority is a retrieval policy, not proof of usefulness,
source truth, identity, current content or answer accuracy.

## Relevance eligibility before the relaxed cap

The relaxed SQL query also applies the existing strict-derived relevance floor
before `limit * 3`, whenever strict matches exist. The floor is unchanged:
`max(0.001, 0.05 * strongest absolute strict BM25 score)`, inclusive. Without
strict matches no such floor is added. The final merge retains its original
floor check as well. This is eligibility within one SQL shortlist, not another
search/refill loop or an increase in returned-candidate count.

A real counterexample exposed a regression in the plane-first shortlist alone:
with one strict match, six very long weak institutional matches, four stronger
meta matches and non-matching background notes, weak institutional matches filled
the relaxed cap then failed the merge's floor. A qualifying meta match disappeared
at limit 2, leaving only the strict match. Applying the same floor before the cap
keeps plane priority among eligible candidates and restores that meta match.
The reproduced earlier plane-first-only version is a local experimental baseline,
not a claim of accepted quality. Earlier independent clearance preceded this
counterexample.

SQLite may examine and score more matching rows to fill the eligible shortlist.
This change does not bound total database scan, sorting work or latency. The
same finite candidate cap and opt-in temporal limitations above remain.

## Failed relaxed tier is an error

If the attempted relaxed SQL tier raises `sqlite3.OperationalError`, search now
prints a labeled diagnostic to stderr and exits 1 without JSON/path/text results.
Previously that error was silently ignored, so callers could receive strict-only
or empty results with a successful exit status. MCP marks a failed search as an
error; automatic recall omits the failed search instead of using partial hits.
No normal-query ranking, floor, default or candidate count changes here.

Regression tests inject an OperationalError into a temporary copy of the SQL
execution path. They establish error propagation, not that any particular SQLite
version fails the real query. The current installed SQLite passes valid-query
controls. FTS5/BM25 availability and expression support on other SQLite versions
remain a portability check, not a universal compatibility claim. This does not
change unrelated graph or phrase-fallback exception handling. A failed tier does
not trigger a rebuild, retry, alternate ranking or index mutation.

## Equal-score strict candidates

Strict SQL selection now also orders equal state/plane and equal BM25 scores by
path before its `limit`. The final merge already used that tie-break, but could
not recover a lexically earlier path omitted by an insertion-order-dependent
strict shortlist. Identical FTS rows inserted in reverse path order reproduced
limit 1 returning `zeta.md`, while limit 10 returned `alpha.md` first. The SQL
tie-break makes this boundary deterministic in the default non-temporal policy.
Scores and state/plane priority still precede path. Relaxed ordering is unchanged.

This does not claim general cross-limit prefix stability, especially with
strict/relaxed relevance floors, graph expansion or opt-in temporal re-ranking.
The existing strict candidate count, finite cap and current-source policy stay.
