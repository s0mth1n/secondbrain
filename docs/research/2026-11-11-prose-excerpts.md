# Deliver prose excerpts without changing retrieval ranking

2026-11-11. Scoped snippet change, not an entity/attribute relevance fix.

## Reproduced problem

Independent synthetic CLI/MCP/hook testing on b998278 found the correct Orion storage decision path, but the hook's excerpt ended at `Current Orion storage decision is...` before SQLite. The old FTS snippet spent its 25-token window on full indexed Markdown, including YAML and the repeated title. Path-level evidence coverage did not establish useful excerpt delivery.

## Change

Keep the persisted index, metadata/identifier search, candidate eligibility, ranking, source paths and status filters unchanged. After selecting result paths, fetch their already-indexed content. Strip a leading YAML block and only a leading heading that exactly repeats the returned title. Other headings may contain facts and stay intact.

For each selected note, an in-memory temporary FTS table produces SQLite's usual query-aware 25-token snippet and `>>>` / `<<<` highlighting over its prose. The temporary row is deleted after each note and the table is dropped at the end. This is not a persistent second index, history store or schema migration, and it does not reread filesystem files after ranking. When a note matches only metadata and has no prose query match, its first 240 compact prose characters are shown. A metadata-only note can therefore have an empty excerpt while its searchable title/path remains available.

The earlier candidate calculated old snippets before ranking and new snippets afterward, duplicating expensive work. The final version removes the discarded earlier snippets. It builds snippets only for final returned hits, including graph-expanded hits. Query terms, scores and returned-path ranking are unchanged.

## Validation and boundaries

- Regression fixture with a long YAML header retrieves SQLite in automatic recall and explicit search; metadata beacon search still finds the same note; a fact-bearing WAL heading remains visible; no temporary table enters persistent schema.
- The now-developer-visible independent 14-query CLI diagnostic returns the same path lists, and Orion's storage hook excerpt now includes SQLite. This is not a held-out result. Its unknown-project and missing-salary false returns remain unresolved; other projects' related notes can still outrank the requested source.
- Default 18-case and frozen 24-case path policy/evidence expectations remain unchanged. No fixture is relabeled to claim relevance improved.
- Local one-run cost stress check, three repetitive near-500KB notes and three returned hits: baseline 3.183s, candidate 3.194s. A prior naive candidate took 6.604s because it duplicated snippets; that version was rejected. These are local timings, not a latency benchmark or bound. Very long repetitive notes remain slow in SQLite snippet processing and can approach the hook's existing six-second timeout. No timeout guarantee is added.

This preserves existing indexed content so it needs no rebuild and does not silently break identifier/metadata search. It changes delivered excerpts only. A 25-token window and hook character budget can still truncate evidence. Exact labeled excerpt strings measure text delivery, not semantic sufficiency, note truth, model answers or calibrated abstention. References remain untrusted source data and carry the existing read-before-relying warning.
