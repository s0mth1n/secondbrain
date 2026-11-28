# Active cold-note eligibility

COLD means institutional notes in the active/current/legacy-empty-or-null state
with no logged return in the selected window. Deprecated, superseded and custom
states are excluded before LIMIT, matching active-only search on state eligibility. README basenames
are excluded case-insensitively by exact basename. Suffix lookalikes such as
myreadme.md remain eligible. Default search now uses the same exact-basename exclusion
for direct matches and graph neighbors. Its explicit `--include-readmes` option
continues to opt into README matches; other retrieval filters remain unchanged. HOT still reports actual logged historical
returns, including deprecated/superseded notes with their truth_state unchanged.
This is telemetry, not evidence of reading, usefulness or truth.

Previously COLD excluded only superseded and could recommend deprecated/custom
notes as active maintenance candidates. Those rows now disappear from COLD;
this is the intended output compatibility change. No note state, file, access
row, ranking weight or deletion policy is changed. The report remains read-only.
With no access_log it keeps the existing empty report. A history-only restored
DB with no derived nodes still needs an explicit index rebuild; this slice does
not silently turn a missing schema into a successful empty report or add repair.
