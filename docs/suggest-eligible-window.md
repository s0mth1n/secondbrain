# Existing links do not consume the suggestion window

The suggester now applies its established self/existing-stem exclusions inside
the FTS query before its 30-row limit. Previously 30 already-linked or self hits
could consume the window and hide a remaining unlinked match. A local SQLite
predicate implements the identical path/basename rule, without changing what
counts as an existing link.

The first 30 eligible matches still use existing FTS rank. Tag boost and final
sorting run only within that candidate set; this is not global best-top-k or
unbounded refill. Equal-score order remains unspecified. The predicate can run
for more matched rows, so no large-vault latency claim is made. Existing basename
collisions may exclude distinct paths; lifecycle and README eligibility are not
changed. Query terms, shared-tag boost, predicate inference and final top-k slice
are unchanged. The connection-local helper is refreshed on every query.

Tests reproduce a real index crowded by 35 already-linked notes, check the
30-eligible window and top-k prefixes, retain basename exclusion, and check
read-only index bytes. The first fixture attempt used an ambiguous linked slug
with duplicate basenames and correctly failed index rebuild; it was corrected
to an exact linked path. A query-capture test double was extended to implement
SQLite's create_function method. Both original failure logs are retained.
No actual auto-wire, source/index mutation, live refresh or rollout is performed.
