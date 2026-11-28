# BOM opening metadata is not absent metadata

Actual UTF-8 BOM-prefixed LF and CRLF frontmatter both received a generated metadata block at rc0, hiding curated title/tags in the body. The retained assessment demonstrates both without injected tools. The repository's strict writer helper explicitly refuses BOM frontmatter instead of rewriting it.

Refuse a BOM followed by an exact three-dash opening line, optionally followed by CR, with rc2 before changing the affected note. This is refusal, not BOM normalization or metadata support. Incomplete/EOF exact opening fences refuse too. Five BOM-fence shapes in normal/dry modes are byte-preserved with no stdout summary or temp residue. Five ordinary/BOM-prose/BOM-four-dash/BOM-prefix/LF-fence controls in normal/dry modes retain legacy behavior. All 24 focused frontmatter tests pass after the correction below.

Initial candidate regex was wrong: ANSI-C quoting consumed the BRE optional-CR backslash, so ten BOM refusal subcases returned zero. This was a candidate defect, not a fixture fault. Original focused and full partition-A failure logs are retained. The corrected explicit ERE optional-CR pattern passes the focused tests and fresh full runs.

Full 275 modules: unittest 1091 (263 + 236 + 340 + 252), 2 skipped, 2 expected failures. Pytest 1088 passed (263 + 235 + 338 + 252), 2 skipped, 2 xfailed. Tests exclude inherited hooks-disabling Git configuration as documented in 283.

Compatibility cost: these notes formerly edited/dry-reported now abort the whole run at rc2 and may leave earlier notes edited. One more grep per note, unbenchmarked. Existing GNU grep NUL-segment behavior may refuse a BOM fence after NUL within the physical first line, just as prior fence checks match NUL segments. Nonexact BOM-prefixed malformed fences, repeated BOMs, invalid encodings, missing/malformed closing fences and LF fence-only skip semantics remain unchanged. No complete parser, batch transaction, mode/inode/race/clock/provenance/cleanup/signal guarantee. No live vault, migration or hooks qualification.
