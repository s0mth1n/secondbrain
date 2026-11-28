# Optional delivered-prose lexical gate

Set `"recall_require_prose_match": true` in `.secondbrain/harness.json` to omit
automatic recall hits with no query-term match in the prose excerpt that will
actually fit the recall output. The default is false, preserving existing recall.
Explicit search is unchanged and can still find titles, tags and metadata.

The gate uses an ephemeral in-memory SQLite FTS5 table with porter/unicode61,
one query term sufficient, including existing query prefix matching. It checks
the snippet after the existing 240-character and remaining-output-budget cuts.
It does not use a model, contact a service or persist another index. FTS or Unicode encoding errors
omit the hit when opted in. This includes a crafted JSON excerpt containing an
unpaired surrogate; the default-off path is unchanged. Existing current-source fingerprint and state checks
still apply. It adds small per-candidate temporary FTS work, not a latency bound.

Tradeoffs are intentional: useful title/tag-only matches, a match outside the
selected excerpt, or evidence cut by the output budget can disappear. There is
no refill beyond existing top-K candidates. A common unrelated term can pass.
Stemming and lexical overlap are not entailment, source truth, answerability,
identity or a confidence score. This setting is not recommended as a default
without broader labeled evaluation.

The archived original synthetic 18-case fixture had 16 passes and two no-evidence
false-return cases. A strict-all-query-terms research ablation removed those
false returns but reduced positive evidence recall to 0.75. A delivered-prose
ablation passed all 18 and kept positive evidence recall 1.0. These are fixture
results, not representative personal-memory quality or generated-answer accuracy.
Additional regression fixtures explicitly test the omissions and common-term
passthrough rather than treating the 18-case result as universal improvement.

## Reproduce policy evaluations

The evaluator can select the gate without editing a vault config or monkeypatching
harness defaults. Both policies use identical fixture labels and top-K limits:

```sh
python3 execution/evaluate-memory.py --json
python3 execution/evaluate-memory.py --recall-require-prose-match --json
python3 execution/evaluate-memory.py --fixture tests/fixtures/memory_eval_prose_tradeoffs.json --json
python3 execution/evaluate-memory.py --fixture tests/fixtures/memory_eval_prose_tradeoffs.json --recall-require-prose-match --json
```

JSON records `recall_require_prose_match`; text labels the gate on/off. The option
applies only to automatic recall cases, not explicit search, and is false when
omitted. All indexing and configuration stay in the disposable synthetic vault.
A report with any failed case exits 1, including expected tradeoff failures.

The original 18-case fixture remains unchanged: default 16/18, opt-in 18/18.
The separate four-case tradeoff fixture reports default 3/4 and opt-in 2/4:
title-only useful evidence disappears, a prose-supported hit stays, an unrelated
common-term hit still returns, and explicit title search stays. Aggregate labeled
path recall falls from 1.0 to 2/3 in that fixture, which includes one explicit search
case. This is a deliberately small counterexample, not a quality estimate. Missing
paths and excerpt evidence remain failures under both policies, never policy-specific
labels selected to produce a passing score. Full source/budget/Unicode/no-refill
regression coverage stays in `tests/test_recall_prose_gate.py`.
