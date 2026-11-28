# Literal slug normalization

Safe filename-token slugs such as -n, -e, -E, -ne and -En were consumed as echo options before date-prefix removal. New-note then refused them as empty, even with an explicit title. A date-prefixed slug that normalized to -n could get through the first echo but lose its fallback title in the later echo call.

Both slug-to-sed and slug-to-default-title calls now use printf with a fixed format and a literal argument. Filename guards, date-prefix removal, title case conversion, type selection and explicit-title handling are unchanged. This intentionally accepts the option-like safe tokens that previously failed, and restores their existing specified fallback-title conversion. It does not add arbitrary slug characters or normalize case, whitespace or paths differently.

One new test covers 70 fixtures: all five types, five option-like tokens plus a date-prefixed option token and ordinary control, each with default and explicit titles. It checks exact generated filename/wiki_key, parsed YAML title, heading, actual BOOT entry, real index helpers and clean Git state; duplicate retry preserves HEAD and note bytes and returns the existing Already exists/1. Parent 312 fails 55 cases. Candidate focused and full suites pass without fixture faults: 296 modules, unittest 1,135 tests (2 skipped, 2 expected failures); pytest 1,132 passed, 2 skipped and 2 xfailed. Full-suite inherited Git configuration is unset for hook tests as before.

All earlier path, project inference, delimiter, stage/commit, symlink and race limits remain. No live vault, rollout, push or publication.

## Prior QA provenance correction

The preserved script attached to the 311 QA report as its title-decoding probe was overwritten by QA's retained title probe. Its decoding output text was correct, but that attached script is not the original decoding probe. The 312 ordinary-title probe supplies fresh independent decoding checks. Both original artifacts and the correction remain in the private checkpoint. The raw-tab display change and pre-encoding-only catalog protection from 312 remain as documented; no atomic or I/O safety is implied.
