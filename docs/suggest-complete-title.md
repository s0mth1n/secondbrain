# Complete source titles in graph suggestion queries

The source-title regex stopped at either quote character, even inside a title
quoted with the other character. A valid double-quoted `A's Quartz plan` therefore
became only `A` and supplied no meaningful terms. The suggester now uses the
indexer's existing effective-title contract: filename stem fallback, then the
last top-level `title:` line in complete opening frontmatter, whitespace and edge
quote stripping. Inner apostrophes and double quotes survive into the existing
title-term tokenizer.

This intentionally changes duplicate title keys from first to last, and empty
explicit titles from basename fallback to empty, matching indexed metadata.
It is the existing bounded scalar contract, not full YAML: escape decoding,
folded/block titles and inline comment semantics are not added. Title/type
inference are distinct; source-type parsing is unchanged.

ASCII word tokenizer, stop words, first-six title-term cap before deduplication,
tag query/boost, existing-link eligibility and candidate window are unchanged.
No Unicode title retrieval, semantic relevance or exact source truth claim is
made. Tests compare actual bound MATCH expressions to indexed-title behavior and
exercise a real indexed apostrophe-title suggestion. No actual auto-wire or
source/index writes are performed.
