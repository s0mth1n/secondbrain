# Date-query error is not an undated filename

The former date-extraction pipeline used today's date for every nonzero grep status. A targeted grep status 2 on a 2020-01-02 filename produced current date 2026-11-28 in both date and provenance.valid_from, wrote the note and returned zero. The retained assessment is injected tool-failure evidence, not a recorded incident.

Check the filename-date query separately. A match keeps its text; status 1 keeps the ordinary current-date fallback; another status prints an extraction-failed diagnostic and returns 2 before changing the affected note. Existing echo input, date fallback invocation, date regex and title rule remain unchanged. No calendar-date validation was added.

Two focused tests pass: grep statuses 2, 3 and 126 in normal/dry-run modes return 2 with no stdout summary, note unchanged and no temporary residue; dated/undated/echo-option/invalid-calendar-shaped controls preserve date text and fallback-call behavior. A fixed date wrapper makes fallback deterministic. BaseLoader checks literal scalar text so the invalid calendar shape is explicitly a retained behavior, not a PyYAML timestamp-constructor claim. Baseline guard assertions fail. No candidate assertion failures or fixture faults.

Full 273 modules: unittest 1087 (259 + 236 + 340 + 252), 2 skipped, 2 expected failures. Pytest 1084 passed (259 + 235 + 338 + 252), 2 skipped, 2 xfailed. Tests exclude inherited hooks-disabling Git configuration as documented in 283.

Affected-note date-query failure only. Earlier notes may already be edited. Current-date command failure still exits with its original status; malformed output, invalid calendar dates, timezone/clock correctness, control-character filenames and legacy verified-provenance defaults are not fixed. Discovery/first-line/temp cleanup scopes, replacement permissions/inodes, partial moves, races, cleanup failures and forced termination limits remain. No live vault, migration or hooks qualification.
