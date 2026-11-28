# Source type is not inferred to be a decision

The suggester now uses the indexer's effective source-type contract: `note` when
missing, then the last top-level `type:` scalar in complete opening frontmatter,
with the existing whitespace/edge-quote stripping. Previously missing type became
`DecisionRecord`, and the first type key won. That could label a link from an
ordinary untyped source to a Concept as `implements`, without a recorded decision.

Explicit DecisionRecord sources retain their inference rules. Empty or custom
types are not promoted to a decision. Duplicate-key last-wins and explicit-empty
behavior intentionally match indexed source metadata, not general YAML. The
predicate inference function itself is unchanged, including its existing
heuristics and limits. This does not prove that any inferred relationship is true
or authorize persisting one. Target-type fallback is unchanged and remains a
separate consideration. No confidence or semantic-quality claim is added.

Title/tag/query extraction, eligible window, scores and top-k are unchanged.
Tests compare real indexed source types and returned predicates for missing,
empty, duplicate and explicit source types, and a plain no-frontmatter note.
No actual auto-wire or live source/index mutation is performed.
