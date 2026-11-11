# Measure false returns as well as evidence coverage

2026-11-11. Metrics-only change; retrieval policy is unchanged.

The existing `execution/evaluate-memory.py` reports expected evidence-path recall and case expectations. A positive case passes when all expected paths are present, even if other notes are returned. That definition remains unchanged for compatibility. New additive JSON fields and text summaries expose what it misses:

- `positive_mean_labeled_precision_at_3`: macro average of the fraction of unique returned paths labeled expected, across positive cases. An empty positive retrieval scores zero; no positive cases yields null (`n/a` in text).
- `positive_unlabeled_extra_paths`: sum of extra unique paths across positive cases. These are unlabeled by the fixture, not proved irrelevant in every context. Do not confuse this sum with distinct documents across the entire fixture.
- `no_evidence_false_return_cases`, `no_evidence_cases`, `no_evidence_false_return_rate`: count/rate of fixture cases explicitly requiring empty retrieval that receive at least one path. No such cases yields a null rate, not zero.
- `positive_cases` and per-case counts, `expects_empty`, labeled precision and extra paths make the denominators inspectable. No-evidence cases are excluded from positive precision and recall; policy-only cases without expected evidence or an empty expectation enter neither denominator.

These are retrieval labels, not generated-answer accuracy, model abstention or confidence. Returning an unrelated note need not cause a bad answer if the reader rejects it; this runner does not test that. No lexical threshold or strict-AND policy is introduced. Existing `passed`, case counts, exit behavior, evidence coverage, source exclusion and warning-label metrics remain as before. A negative-only fixture now prints `n/a` for undefined positive recall instead of a formatting error.

## Measurements, not quality claims

On the unchanged original 18-case development regression fixture at baseline b998278:

- 16/18 case expectations satisfied, expected-path recall@3 1.0.
- Positive labeled precision 0.6528 across 12 cases, with 12 unlabeled extra paths.
- 2/6 no-evidence cases falsely return notes.

On a separately authored frozen 24-case diagnostic fixture:

- 15/24 case expectations satisfied, expected-path recall@3 1.0.
- Positive labeled precision 0.5758 across 11 cases, with 14 unlabeled extra paths.
- 9/13 no-evidence cases falsely return notes.

The diagnostic artifact is maintained separately with SHA256 `5367bbd6a6f944b2718bca475b1b84294f7447cecddb9a5fc99b69f2e671361b`. Its paired 24-case validation baseline uses related templates with different subjects and is not an independent benchmark. Validation per-case results were not used to tune this metrics change. Both fixtures contain original synthetic data, no personal histories. None of these numbers estimates production usefulness.

## Candidate eligibility diagnosis

`search-fts.sh` supplements strict queries with lexical OR candidates when fewer than the result limit match. That can drop an unknown subject or an absent attribute. `indexer.py` also indexes full Markdown, so YAML field names produce matches unrelated to note prose. In disposable diagnostic experiments:

- Strict AND yields 12/13 empty negatives but drops positive expected-path recall to 0.364. Framing words and multi-note comparisons make it unsuitable.
- Stripping YAML from content while preserving title/tags retains positive expected-path recall 1.0 but improves only one negative (5/13 empty). This does not solve entity/attribute confusion, and explicit metadata/identifier search compatibility is untested.

No candidate policy is shipped here. Independent CLI/MCP/hook testing separately reported unknown-subject owner substitutions, missing-attribute substitutions, and one top-three evidence miss. Those cases are now developer-visible diagnostics; parity across surfaces is not evidence of correct answering. Source for mechanisms is this repository's `execution/search-fts.sh`, `execution/indexer.py` and `execution/harness.py` at b998278, not an external model-quality claim.

## Optional delivered-excerpt evidence

A case may supply `expected_excerpts`, a mapping from a source path to a list of exact nonempty strings that must appear in that source's delivered excerpt. Labels are case-sensitive substring checks on the actual snippet text, including highlighting/truncation. They do not normalize synonyms or formatting and are not a semantic sufficiency score. If a source is absent, its labels are missing even if another source contains the text. Titles and full-note reads cannot satisfy the labels outside the delivered excerpt. Recall uses the actual budgeted/truncated hook context; explicit search uses returned `excerpt` values.

Per-case `excerpt_label_count`, `missing_excerpt_evidence` and `excerpt_evidence_recall` distinguish source coverage from labeled snippet delivery. Aggregate `excerpt_labeled_cases`, `excerpt_label_count` and `missing_excerpt_labels` make coverage and failures visible. With no labels, these counts are zero and per-case recall is null. Existing fixtures have no such labels and retain their pass/exit behavior. New optional labels become additional case requirements, so missing excerpt evidence fails a case without changing its path-coverage score. A unit/integration fixture demonstrates that exact-path recall can be 1.0 while excerpt delivery is 0.5, on both recall and explicit search. This does not grade a generated answer or prove a note true.
