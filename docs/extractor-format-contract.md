# Wikilink extractor format contract

`extract-wikilinks.sh` advertised `--simple`, `--json` and `--csv`, but dispatched
only bare positional names. Documented invocations silently exited successfully
without output, even when links were present. Each supported format now accepts
both spellings: `simple`/`--simple`, `detailed`/`--detailed`, `json`/`--json` and
`csv`/`--csv`. Missing format still defaults to `simple`.

An unknown or explicitly empty format now exits 2 with a format error on stderr
and no stdout, before scanning the selected file/directory. This intentionally
changes silent success to a visible usage error. Existing supported positional
formats produce identical output; this does not change link parsing, local-anchor
blank lines, JSON/detailed field mapping, CSV escaping or fence handling. No JSON
schema or Markdown completeness claim is made. The observed JSON section/block
mapping remains a separate issue, not silently renamed in this change.

Tests use real shell invocations on a file and directory, compare output bytes
between aliases and bare formats, and check bad formats with an empty file,
empty directory and missing target. No graph/index/source mutation is added.
