# Supersession needs actual filename chronology

Decision-to-decision suggestion inference now requires valid calendar dates in
both filenames before comparing chronology. Previously missing source dates used
9999-99-99 and missing target dates used 0000-00-00, so an undated source or target
could produce `supersedes` when sharing a migration/refactor-style tag. Invalid
calendar strings were also compared lexically. Those cases now remain generic
`related_to` rather than inventing ordering.

The existing first YYYY-MM-DD substring within each basename is still selected;
it is validated as a calendar date, not searched past if invalid. Two valid dates
retain the previous newer-than comparison, including same-date non-supersession.
No frontmatter, filesystem edit time or inferred current date is substituted.
The other type/predicate rules, shared-tag criteria and suggestion ranking remain.

Even valid filename chronology plus shared tags is only a heuristic, not proof of
actual supersession or authority to persist an edge. This change does not add
semantic validation. Tests cover missing dates, invalid month/day/leap dates,
valid leap day, ordering/equality and nonchronology predicate controls. No actual
auto-wire, live refresh or source/index mutation is performed.
