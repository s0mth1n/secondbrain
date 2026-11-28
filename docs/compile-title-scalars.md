# Boot catalog JSON-compatible title strings

An actual new-note title containing quotes or backslashes was correctly encoded in canonical YAML but corrupted in BOOT_INDEX.md. The compiler used character stripping rather than scalar decoding. A title ending in a quote lost that quote, and escape backslashes appeared literally in the catalog. The command still returned success.

The compiler now decodes a complete JSON string for the title field before display. This covers the double-quoted YAML syntax produced by new-note. It changes parsed title identity for valid JSON escape sequences, including backslashes, quotes and escaped separators. Display still uses the existing separator-to-space normalization, category selection, sorting, empty-title fallback and final catalog rstrip. Final-entry trailing whitespace can therefore still be removed from rendered output while parsed identity retains it.

Non-JSON strings keep the legacy quote-stripping fallback. This includes plain values, single-quoted values, malformed double quotes, YAML-only escapes and a quoted value with a trailing comment. This checkpoint is not a general YAML decoder and does not change type/truth-state/tags parsing. No note source is rewritten by compilation. The existing physical-LF parsing boundary remains: escaped newlines decoded inside a title do not become metadata fields or extra catalog entries. New-note still refuses actual control characters in explicit titles before writing.

## Verification

Two tests exercise 10 complete JSON title strings, 9 legacy fallback inputs, and 15 actual new-note creations across all five note types. They check parsed identity, actual boot catalog entries, one-entry separator rendering, unchanged note bytes during compilation, no catalog write by the pure compiler call, and clean real Git commits for new-note fixtures. Parent 310 fails 22 assertions in the initial baseline run.

The first candidate focused run had one fixture assertion error: it expected a trailing space on the final catalog entry, but the unchanged compiler final rstrip removes it. The assertion now distinguishes parsed identity from existing rendered-output normalization. Original failed log retained. Corrected focused and full suites pass: 1,131 unittest tests (2 skipped, 2 expected failures); pytest 1,128 passed, 2 skipped and 2 xfailed, across 294 modules. Full runs unset inherited GIT_CONFIG_PARAMETERS for tests that exercise hooks.

This checkpoint also documents the resolved missing-INDEX baseline fixture distinction in new-note-index-preflight.md. The prior author assessment never tracked INDEX; independent QA seeded and then deleted it. A targeted parent-309 matrix confirms the different outcomes, with and without staged work. It does not change adopted 310 code or its refusal policy.

No live vault, rollout, push or publication.
