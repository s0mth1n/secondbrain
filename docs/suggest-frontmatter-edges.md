# Existing-link exclusion follows indexer frontmatter discovery

The suggester now reads frontmatter outgoing links through indexer metadata
extraction, passing frontmatter only and no canonical slug map. It no longer
counts every line containing `target:` as a graph edge. Comments, similarly named
keys, scalar title text and unrelated nested metadata therefore do not hide
otherwise eligible suggestions. Indexer-supported links-list wikilinks now do
exclude existing targets; target mappings still exclude them.

This is intentional candidate-set behavior change in both directions. It uses the
indexer's existing bounded line grammar, not full YAML. Its existing limitations
remain, including simplistic scalar quote/comment handling, links-block boundary
semantics, no general flow-mapping support, and no canonical/path/anchor identity
normalization here. Basename collision behavior is unchanged. This patch does not
repair the indexer grammar or change what the graph records.

Body wikilink exclusion remains separate and unchanged, including fence and HTML
comment filtering and existing anchor handling. Query/rank/window/type/date/tag
inference and auto-wire planning are unchanged. Tests compare parser outputs,
real indexed edges and suggestions for metadata, comments, supported mappings
and list wikilinks, and verify source/database bytes do not change. No live
refresh, actual auto-wire or inferred-link persistence is performed.
