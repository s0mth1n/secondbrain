# Empty target types are not decisions

The suggester now passes the indexed target type unchanged to predicate inference.
Previously a falsey target type, including an explicitly empty `type:`, became
`DecisionRecord`. A newer decision sharing a migration tag could therefore
suggest `supersedes` for an untyped target without a recorded decision type.

The indexer already defaults a missing type to `note`; explicit empty values
remain empty. Both now retain their existing generic `related_to` treatment.
Actual DecisionRecord/Concept/LessonRecord targets keep their current inference.
Null/custom values also are not promoted. This is a type-boundary correction,
not proof of semantic relationship truth; the inference heuristics are unchanged.
No inferred-link persistence is performed or authorized by this change.

Queries, scores, shared tags, candidate eligibility/window and top-k remain.
Tests use real indexer output for empty/quoted-empty/missing/custom/explicit target
types with DecisionRecord and LessonRecord sources and compare predicates to the
recorded target type. Main DB bytes are unchanged by these suggestion reads.
No live refresh, rollout or source/index mutation is added.
