# Startup context must not reactivate retired notes

2026-11-11. Source baseline76bb610. Scoped lifecycle-state consistency, not semantic relevance inference.

## Reproduced defect

`context.py:get_scoped_knowledge` separated superseded notes into warnings but put every other state into its active list. Deprecated and custom/proposed notes could therefore appear as active architectural decisions in a project startup pack. This contradicted the active-only prompt recall policy. Session initialization uses this context generator via `harness.build_start_context`, so the problem was not limited to a rarely used command.

The filesystem fallback also parsed only unquoted state words; a quoted superseded/deprecated value was read as missing and treated as active. The indexed path's12row limit ran before eligibility filtering, so simply dropping ineligible rows afterward could allow retired rows to crowd out current evidence.

Five original synthetic tests fail on the published baseline: index available, no index, corrupt index fallback, inactive rows crowding the query limit, and actual session-start context subprocess. No user memories were read to reproduce it.

## Change

Apply indexed eligibility before the candidate limit: active/current/empty or missing states remain current; superseded remains a separately labelled warning, not an active decision. Deprecated and unrecognized states are omitted from this automatic startup knowledge section. They are not deleted or changed and remain available through explicit all-status search/read.

Use the same classification when scanning Markdown without a working index. Parse the top-level state line including simple quoted values, consistent with the existing indexer's quote stripping. This is not a new YAML parser or automatic state migration. Unknown explicit values are not silently upgraded. Missing/empty state compatibility is preserved. Project matching, candidate limits, snippet budgets, superseded warning wording and explicit history search are unchanged.

## Tests and limits

The tests check exact eligible path sets, quoted current/superseded/deprecated/custom values, legacy missing/empty values, indexed and fallback behavior, pre-limit filtering, and full session-start context. This is a lifecycle filter, not evidence that a current note is true, relevant or sufficient to answer a question. It does not solve automatic subject/attribute false returns or change a saved note's truth state.

Other startup content (user background, baton, capsule) remains governed by its existing path and age behavior. This fix addresses only scoped knowledge-state classification. Superseded evidence is still visible in a clearly labelled do-not-use warning; no claim of a current-only entire context pack is made. No new service/model/package, personal-history import, promotion or deletion occurs.
