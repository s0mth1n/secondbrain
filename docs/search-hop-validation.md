# Search hop operand validation

`search-fts.sh` rejects missing or non-integer `--hops` operands with exit 2 and a short error before checking readiness or building a derived index. Previously `--hops bogus` could create the index and then raise a Python traceback.

This is validation timing, not a new hop policy. Empty still means zero. Python integer spellings, including surrounding whitespace, signs and underscores, keep their prior meaning. Negative values continue to disable expansion. Positive values preserve the existing expansion behavior; this change does not make the current single-neighbor expansion a general multi-depth traversal. No new upper bound, budget, metadata rule or index migration is introduced.
