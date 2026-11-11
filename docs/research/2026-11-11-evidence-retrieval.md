# Evidence retrieval: researched patterns and a measured local change

Checked 2026-11-11. This is a bounded research/implementation round, not a survey of every memory repository or a claim of benchmark superiority.

## Recommendation and implemented scope

Keep the Markdown/Git + SQLite core. Improve candidate eligibility, preserve source paths, and measure evidence retrieval before adding an embedding service, a graph server, automatic consolidation or historical transcript import.

This round changes automatic recall to use current-state notes only, retain Unicode query words and short technical terms, remove conversational scaffolding, and search up to 32 distinct content terms instead of the first 12 ASCII terms. It labels stale results explicitly and preserves complete citation paths within the configured character budget. It does not judge whether a current note is true, verified, relevant to a new task, or sufficient to answer it.

Explicit search remains able to retrieve history. CLI/MCP/Hermes searches accept `active`, `superseded`, `deprecated` and `all`. `active` excludes both superseded and deprecated notes, including graph expansion. An explicit `all` search ranks historical evidence by relevance rather than automatically burying it behind every current note. The CLI's unspecified status still includes history, but now demotes deprecated as well as superseded notes; explicit MCP/Hermes search tools default to `all` and expose truth-state metadata. Unrecognised/custom truth states are excluded from automatic recall and active-only search, but remain accessible via explicit `all`. Invalid status values fail rather than silently broadening the search. The exact-zero BM25 filter is an uncalibrated retrieval policy, not a path-only-match detector (paths are UNINDEXED); ubiquitous legitimate content can also receive zero weight.

## Implementations inspected, not installed

All four root LICENSE files below were read and identify MIT terms at the inspected revisions. No upstream source code or dataset was copied into this change, and no upstream install or benchmark scripts were run. A recent commit alone is not evidence of security, reliability, or benchmark quality.

| Source and inspected revision | Actual code pattern | Fit / decision |
|---|---|---|
| https://github.com/tigerless-labs/agent-memory at `0bce2bb44e9e8dd4be420ca971f8c0a323e8871b` | `packages/core/src/agent_memory/core/recall.py` filters eligibility before ranking; optional as-of retrieval checks validity intervals. Hits carry abstract, path, provenance and citation links. `record.py` validates interval ordering and successor metadata. | Adopt the eligibility-first idea and compact, complete source references. Do not claim our truth-state filter is their validity/as-of model. Their base core declares no dependencies but requires Python >=3.12; optional vectors add fastembed. No dependency imported. Their recall access log can retain query text; our default search continues not to log it. |
| https://github.com/vshulcz/deja-vu at `685d03b740a7ea2c540a8417219f8bbecfb39ca0` | `internal/model/model.go` defines accepted/rejected/superseded/stale lifecycle states. `internal/search/outcome_rank_test.go` distinguishes an abandoned approach from a reverted attempt that later succeeded. | Useful future explicit decision-outcome metadata. Do not guess success/failure merely from a phrase such as "reverted" or auto-import transcripts. The inspected Go module specifies Go 1.25. |
| https://github.com/mnemosyne-oss/mnemosyne at `5b4f2fb867a8dd5ab5402b36e1fcbdfbdff4b8cf` | `mnemosyne/core/triples.py` stores valid_from/valid_until/source/confidence and supports as-of queries. Default triple add closes prior subject/predicate values; a separate multi-valued option avoids that. | Temporal validity is promising, but automatic single-valued supersession is unsafe for language preferences, roles or other multi-valued facts without an explicit schema. No such write behavior adopted. The actual base manifest requires PyYAML, with optional embeddings/native/MCP/sync dependencies; the tagline is not a dependency audit. |
| https://github.com/okf-memory/okf-agent-memory at `1a6303d9f3582c6d238ace4d8643337baf06fc60` | `internal/cli/search.go` exposes metadata filters, stale-window filtering, path-governing concepts and layered search; show/read is separate from search. | Keep compact lookup separate from full note/revision reads. We already use OKF-like notes; do not assume complete format conformance from a similar name. The inspected Go module specifies Go 1.26.0 and x/crypto. No binary or package adopted. |

## Evaluation methodology and limits

LongMemEval's primary repository and paper separate indexing, retrieval and reading, and test information extraction, multi-session reasoning, knowledge updates, temporal reasoning and abstention:

- https://github.com/xiaowu0162/LongMemEval
- https://xiaowu0162.github.io/long-mem-eval/
- https://arxiv.org/html/2410.10813

The repository exposes source-session/turn evidence labels and separate retrieval metrics; its retrieval evaluation skips abstention questions that have no answer location. Its generated-answer evaluation uses a model judge. We ran neither that benchmark nor its paid judge. The repository's root license is MIT; our fixture is newly authored, not copied benchmark data.

`python3 execution/evaluate-memory.py [--json]` builds an entirely disposable synthetic vault from `tests/fixtures/memory_eval.json`, runs local FTS/automatic recall, and reports evidence-path coverage, prohibited inactive returns, missing stale labels and empty-result expectations. It does not read a user vault or personal transcripts, call a model/API, or estimate final-answer correctness. A nonzero exit means at least one fixture expectation remains unmet. The original 18-case fixture is tiny and was used during development, so it is a regression set, not a held-out evaluation.

The same fixture bytes were run against published `52c055eb1a425b38f6383ef678a07842daaed207` and the changed code. Both result JSON files record the same fixture SHA-256.

| Local metric only | Before | After |
|---|---:|---:|
| Fixture policy/evidence cases satisfied | 10/18 | 16/18 |
| Mean expected evidence-path recall@3 on positive cases | 0.75 | 1.00 |
| Prohibited superseded/deprecated automatic returns | 2 | 0 |
| Missing explicit stale labels | 1 | 0 |

These numbers are not LongMemEval accuracy, general memory recall, generated-answer accuracy, semantic understanding, or an installed-client result. Returning evidence for two dated notes is not the same as correctly reasoning about the time between them. Default BM25/explicit temporal scoring constants are not newly validated by these results.

Lowercase single-letter `c`/`r` are not preserved like uppercase `C`/`R`, and excerpts may contain frontmatter noise. Two expectations remain unresolved and are pinned as expected-failure tests, not counted as passes: a query naming an unknown entity can still retrieve a generic preference note, and a raw-intake-related query can return that same unrelated curated note. The raw intake itself is not returned. Lexical overlap is not calibrated evidence of answerability; this round does not introduce an arbitrary confidence threshold or pretend to solve false-premise abstention.

## Next useful work

1. Add a broader held-out, original relevance set with entity/attribute negatives before choosing an abstention or query-expansion policy. Preserve exact source evidence and distinguish no answer from a related note.
2. Design explicit validity/as-of metadata and interval validation separately from `generated.at`, file mtime, `stale_after` and verification time. These are different concepts. Preserve multi-valued facts and contradictions rather than automatically choosing one.
3. Test scoped FTS rebuilds while preserving SQLite `revisions` and `access_log`. The database is not currently a pure disposable cache; deleting it is not a zero-loss operation. Any durable-metadata redesign needs its own migration and failure/recovery tests, not an auto-committed provenance dump.
4. Consider explicit accepted/rejected decision outcomes, with a reviewable proposal path, only if retrieval tests show they prevent repeating failed approaches.

No historical transcript backfill, unattended fact consolidation, auto-promotion/deletion, external disclosure, new service, embedding download, device installation or spending was performed.
