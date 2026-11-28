# Filename text is not an echo option

A filename stem equal to -e, -n, -E, -ne or -en was consumed as an echo option before the existing title-generation pipeline. The command returned zero and inserted an empty title. The retained actual scratch assessment and baseline assertions demonstrate it.

Feed filename text into that pipeline with printf using a constant format, rather than echo. This does not change the subsequent leading date/hyphen stripping, hyphen-to-space conversion or word-initial uppercase rule. Six option-shaped stems now have their expected nonempty titles; six nonoption/date/quote/backslash/Unicode controls retain their parsed identities. Dry-run nonmutation, body preservation and second-run idempotency are checked for the option cases. All 14 focused frontmatter tests pass, including the two new tests.

Full 270 modules: unittest 1081 (253 + 236 + 340 + 252), 2 skipped, 2 expected failures. Pytest 1078 passed (253 + 235 + 338 + 252), 2 skipped, 2 xfailed. Tests exclude the inherited hooks-disabling Git environment as documented in 283. Baseline failures retained; no candidate assertion failures or fixture faults.

This is only literal transport into the title rule. Control-character filenames, title normalization/case policy, date generation and validity, malformed existing frontmatter and legacy provenance defaults are unchanged. Bash echo behavior under unusual shell configurations is not generally qualified. Discovery-only guarantees and fail-closed subtree costs from 284 remain, as do later read errors/partial edits, replacement permission/inode behavior, races and temp-space costs. No live vault, rollout, migration or hooks qualification.
