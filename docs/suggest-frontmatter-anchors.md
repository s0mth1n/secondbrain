# Frontmatter target syntax and existing-link exclusion

The partial frontmatter fix from132 did not strip aliases or anchors from the
indexer's raw extracted targets. A links-list item such as [[target#Heading|Name]]
was recorded as a real graph edge after indexer resolution but still suggested
as a new target. The same gap affected mapping targets with this syntax.

Frontmatter-only extracted targets now use indexer.resolve_canonical_target with
an empty alias map before the existing basename/.md comparison. This reuses its
syntax cleanup (wikilink delimiters, surrounding quotes, alias, heading/block
anchor) without loading or resolving any actual alias/path map. Empty cleaned
values, including anchor-only values, add no basename exclusion.

This intentionally removes already-linked candidates for these forms, not a
ranking change. It does not claim complete indexer alignment: wiki_key aliases,
case-insensitive resolution, canonical-path ambiguity, basename collisions and
malformed quote/comment or links-block grammar limits remain. In particular a
literal filename containing # or | follows the indexer's syntax interpretation,
not a new literal-name escape scheme. Heading/block existence is not validated.
Body handling, other candidate/query/type/date/tag behavior, and writer refusal
of list-wikilink items are unchanged. No actual auto-wire/live refresh occurs.
