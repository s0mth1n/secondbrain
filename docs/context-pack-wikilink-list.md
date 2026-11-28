# Traverse links-list wikilinks in ContextPack

ContextPack now accepts a whole wikilink scalar as a links-block list item, such
as [[target]], quoted [[target|Display]], or [[target#Heading|Display]]. These are
already indexer-supported graph link forms but ContextPack ignored their target
and omitted linked context. Existing resolver strips alias/anchor syntax.

This adds neighbor discovery, so packs may include different notes within the
existing hop/node/character budgets. List wikilinks are ordinary-priority links;
mapping supersedes/replaces still take priority. The links-block/item indentation
boundaries and quoted scalar/comment grammar remain. Other lists, body links,
comment examples, deeper nested lists and plain unbracketed scalar items are not
new traversal sources. No general YAML/inline-flow parser is added.

Existing canonical/path/alias resolution, permissive explicit-path behavior,
symlink behavior and ambiguity rules are unchanged, not fully identity-aligned
with indexer. Heading/block existence remains unvalidated. Writer list-item
refusal is unchanged. Tests cover quoted/alias/anchor/path/indentless/comment
forms, mixed mapping records and priority, nested/other/body false targets and
read-only source bytes. Direct script/context tests only, no installer change,
live refresh or inferred-link persistence.
