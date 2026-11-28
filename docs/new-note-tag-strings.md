# New-note explicit tag strings

`new-note.sh --tags` takes a comma-separated list of literal strings. Previously it inserted each component as plain YAML. A mapping-like component, boolean, number, null, flow list, comment marker or alias could change the YAML value or make the frontmatter invalid while the command returned success.

Explicit nonempty tags are now emitted with JSON double-quoted string escaping, which is compatible with the supported YAML parser. Comma splitting is unchanged. Whitespace and empty components are preserved, not trimmed or removed. An empty `--tags` still uses the note type default. Ordinary explicit tag bytes in the file change from plain scalars to quoted strings. The actual index keeps its existing sorted unique space-joined representation, which is lossy for tags containing spaces; this change does not redesign that format.

Explicit tags containing C0 controls, DEL, NEL, U+2028 or U+2029 refuse with status 2 before destination checks, lock/store creation or note writes. This includes tabs and newlines that were formerly accepted. NUL cannot be passed in argv. Other C1 characters and invalid Unicode inputs are not covered by a general safety claim. Duplicate destinations with refused tags now get the tag diagnostic before the existing-note diagnostic. Python is already required by the title preflight.

The project-detection path still reads the original tag argument and is unchanged. This is not a general YAML/Markdown serializer, project-inference repair, transaction guarantee or race repair. All earlier documented residuals remain.

## Verification

The new module exercises 11 explicit/default inputs and 10 control refusals. Accepted cases check YAML values, `indexer.parse_tags`, the real SQLite `vault.tags` field, and a clean committed fixture. Refused cases check status 2, no store/note, unchanged HEAD/stage/INDEX/BOOT.

The first focused run had 11 fixture errors from querying a nonexistent SQLite table named `notes`. Only the query was corrected to the actual `vault` table. The original failing log remains in the checkpoint. The corrected focused run passes; the same module fails against parent 308.

Full partitioned results: unittest 1,127 tests, 2 skipped and 2 expected failures; pytest 1,124 passed, 2 skipped and 2 xfailed, across 292 modules. Runs unset inherited `GIT_CONFIG_PARAMETERS` so tests that deliberately exercise hooks can do so. No live vault, push, rollout or publication is involved.
