# Replace entries across blank lines

The stamp already replaces the root verified field and its indented entries with one new entry. A blank line previously ended the skipped block, so old entries separated from verified or one another by blank lines survived alongside the replacement. Valid YAML could therefore retain stale verification entries solely because of whitespace.

Blank and whitespace-only lines now remain in the skipped verified block. The next nonblank root field still ends it. Adjacent-entry replacement semantics stay the same. Blank lines immediately after the block are removed too, including those before the next root key, a formatting cost of this bounded repair. It is not a YAML parser: unindented comments can still end this skipped block, duplicate root keys and unusual indentation retain prior limits. Nested metadata, body preservation after universal-newline decode, in-place writing, IO/crash, race, link and path limitations remain unchanged.
