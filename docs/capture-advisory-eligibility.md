# Capture advisory eligibility before the cap

Similar-content suggestions use the existing literal `brain/` path prefix,
exclude exact hard-title matches and `exclude_path`, and now honor dedup's
original comment excluding README files. README basename matching is
case-insensitive at any depth, matching explicit search's README convention.
Other basenames such as `ctx.md` and `readme-guide.md` remain ordinary notes.
The prefix remains case-sensitive. Root INDEX and context paths are already
outside `brain/`; no new general INDEX basename filter is introduced.

All these exclusions run in the FTS query before its LIMIT, via a local SQLite
predicate, so ineligible high-ranked hits cannot consume the requested window.
The same unweighted BM25 ordering and numeric LIMIT behavior remain. Equal-score
ties have no new ordering guarantee. Returned rank is consecutive position among
eligible suggestions, not confidence. This may inspect more matching rows than
the old pre-filter cap; no latency or large-vault benchmark claim is made.

No lifecycle restriction is added: superseded, deprecated and custom-state notes
remain eligible advisory history. The active-only startup/automatic recall policy
is not a capture duplicate-suggestion policy. Suggestions do not assert current
truth, relevance, source freshness or identity. The advisory index may be stale;
canonical hard duplicate checks, force/slug rules and locking are unchanged.
Missing indexes still give no suggestions. No reindex or source writes are needed
for this query-only repair. Unicode lexical/segmentation limits remain.

Regression tests use real indexed Markdown, README case/depth, ordinary basenames,
historical states, non-brain and exact-title/excluded-path crowding at limit one,
zero/all-ineligible/missing-index behavior and byte-unchanged read-only queries.
