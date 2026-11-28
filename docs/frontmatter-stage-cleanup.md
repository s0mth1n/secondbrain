# Remove the active staged note on ordinary exit

A targeted body-cat failure (74) or mv failure (75) left a staged temporary note behind in 286, although the destination note itself stayed unchanged. The residual files contained 208 or 213 bytes of generated metadata and, for move failure, the original body. This is an injected failure reproduction, not a recorded incident or a claim about data exposure.

Track the active staged note in the existing tmp variable and remove it from the EXIT cleanup along with the discovery and first-line files. Clear the variable immediately after a successful move. Replacement behavior is unchanged. Two focused tests check body-read and move errors retain their original status and diagnostics, leave the original note untouched and leave no temp files. Success, already-fenced and dry-run controls each scan two notes and leave no temp files. Baseline cleanup assertions fail; candidate tests pass. No candidate assertion failures or fixture faults.

Full 272 modules: unittest 1085 (257 + 236 + 340 + 252), 2 skipped and 2 expected failures. Pytest 1082 passed (257 + 235 + 338 + 252), 2 skipped, 2 xfailed. Tests exclude inherited hooks-disabling Git configuration as documented in 283.

Ordinary EXIT cleanup only: no SIGKILL guarantee, crash recovery, failed-rm guarantee or secure erasure claim. If moving a note succeeds and later work fails, that edit remains. A failed or partial move may have external effects that cleanup cannot undo. There is no lock, snapshot or multi-note transaction; inode/mode behavior, malformed metadata, control-character title policy, date/provenance defaults and temp-space costs remain unchanged. No live vault, migration or hooks qualification.
