# Preserve direct API None result-count behavior

134's early negative comparison accidentally rejected top_k=None, although the
previous Python [:None] slice meant return the full eligible shortlist. The early
guard now skips None, and the annotation records Optional[int]. Negative numeric
counts still raise ValueError first. The CLI accepts only integers and is
unchanged. None is an API-only compatibility value, not a new CLI string.

None returns the full existing ranked shortlist, still bounded by the existing
30 eligible FTS rows. It does not remove query eligibility/window caps. Zero,
positive integers, default counts and CLI behavior remain. Other noninteger API
validation is not expanded: positive floats/string counts still error; booleans
still act like1/0. Negative floats continue to be refused by comparison. The
focused real-index test compares None to an oversized positive count and retains
all negative/zero/positive/CLI/read-only checks. No live data or writer changes.
