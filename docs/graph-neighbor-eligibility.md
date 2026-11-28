# Graph neighbor eligibility before result cap

Search with `--hops 1` now applies its selected state, plane, type, tag and
include controls to all collected neighbor paths before the existing graph-hit
result cap. Previously the first `max(6, limit)` paths were selected before
those checks. Missing index rows or ineligible early neighbors could consume
that window and hide a valid linked note.

Neighbor lookups use batches of at most 400 path parameters, with a few extra
parameters for selected filters, rather than one unbounded SQL bind list. This
is not a bound on total edge retrieval, candidate storage or total query work.
Large graphs can perform more queries and hold more eligible rows than before.

The existing five-seed scope, one-hop expansion, score decay, staleness penalty
and graph result cap are unchanged. This corrects eligibility, not graph recall
beyond that scope, ordering quality or claim truth. Equal-score ordering across
batches is not guaranteed. Strict search still requires neighbor text to match
the query. An active-only filter must still be selected explicitly where the
calling surface requires it; no default-state policy changes here.
