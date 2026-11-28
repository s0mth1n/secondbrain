# Fenced examples do not count as existing graph links

The suggester's existing-link scan now passes the body through the indexer's
existing `strip_fenced_code` helper before its HTML-comment removal and wikilink
matcher. This reuses the current graph-discovery fence policy instead of adding
a second parser. Frontmatter targets are still scanned separately.

Previously a documentation example containing `[[target]]` or `[[target#H]]`
could suppress an actual suggestion for that target, and inflate the outgoing
link count used by `--all --min-links`. Fenced example targets no longer count.
Actual body links and frontmatter edges retain their existing treatment.

The helper handles backtick/tilde fences, opening length and matching close type,
and an unclosed fence through end of body. This is the indexer's bounded behavior,
not full Markdown parsing. Inline code, escaped links, malformed nested syntax
and metadata parsing are not repaired here. No query/rank/cap/predicate inference
change is added. Existing-link basename collisions remain a separate limit.

The suggester now imports this helper from its sibling indexer module, which is
part of the normal repository execution directory. Copying the suggester alone
without its sibling dependencies is not supported by this change. No auto-wire
is executed. Source and index bytes remain unchanged by read-only suggestions.
