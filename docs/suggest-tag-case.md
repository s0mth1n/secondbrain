# Symmetric lowercase shared-tag comparison

Source tags already enter the suggester lowercased. Target indexed tag words now
also use lowercase before shared-tag intersection. Previously an uppercase target
tag could match FTS yet lose the boost and predicate's shared-tag input, while the
same source tag case did not matter. The one-sided comparison was inconsistent.

This intentionally changes scores and possibly predicates for case variants.
For explicit dated decisions with a shared migration tag, `MIGRATION` on the target
now supplies the same `supersedes` heuristic input as `migration`. That heuristic
is not proof of supersession, and this change does not authorize persistence.
The predicate function itself is unchanged. Actual metadata is not rewritten.

The policy is Python lowercase, not casefold or Unicode normalization. Multiword
tags are still split indexed words and are not exact tag identity; the existing
joined-storage limit is unchanged. Query terms, FTS rank, candidate eligibility,
30-row window and final top-k remain. No lifecycle change is added. Tests compare
real indexed source/target case variants, shared tags, score and predicates, with
main DB byte checks. No auto-wire, live refresh or source/index writes occur.
