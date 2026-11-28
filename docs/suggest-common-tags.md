# Common frontmatter tags in link suggestions

The suggester now reuses the indexer's bounded `parse_tags` helper for the source
frontmatter, replacing its two-space-block-only scan. Common inline/scalar/block
tags therefore contribute query terms and shared-tag boost consistently with the
indexed metadata. Previously `tags: [quartz]` indexed correctly but produced no
suggestion query when the title supplied no significant terms.

This intentionally changes quote/comment and unsupported-item behavior to match
the existing indexer: quoted commas are kept as a scalar, trailing comments are
removed, unsupported mappings/collections/anchors/type prefixes are omitted per
item, and malformed whole lists are omitted. It is not a general YAML parser.
Ordinary two-space block tags retain their values. Tag order is source order,
including duplicate top-level fields, as the helper specifies.

Existing lowercasing, generic-tag filtering, first-four source-tag cap before
query-term deduplication, title-token selection, FTS escaping, ranking/boost and
30-row window remain. Multiword tags are still stored as joined text by the
indexer, so shared-tag intersection is not exact tag identity. No language-aware
or representative relevance claim is made. Source title/type extraction and
existing-link resolution are untouched. This uses the already-supported sibling
indexer dependency from the normal repository layout. No source/index writes,
auto-wire, live refresh or migration are performed.
