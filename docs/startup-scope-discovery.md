# Indexed startup scope discovery

A simple top-level `scope:` in a complete opening frontmatter block now
participates in startup candidate discovery from existing indexed content.
A neutral title/path with only `scope: aster` no longer disappears from startup
context just because an index was created. Body examples, nested scope mappings
and unfinished frontmatter do not supply scope candidates.

This uses a read-only SQLite callback, not a schema migration or a new index.
It may parse many indexed content rows, transferring their full text to the
callback. The existing 12-candidate bound limits subsequent source validation,
not total SQL work or bytes read. It does not discover new or newly scoped
notes absent from that indexed candidate snapshot. Selected sources are still
reread and revalidated, so moving a selected note to another scope can omit it.

Existing state, plane, substring/normalization, version-base and output rules
remain. This is simple scope syntax, not full YAML or project identity. It does
not promise identical fallback selection or complete project recall. No source
file or index schema is changed by the query.
