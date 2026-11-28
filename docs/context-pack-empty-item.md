# Bare links-list markers establish item indentation

A bare dash in the links block previously failed the item regex, leaving list
indentation unset. A deeper nested list then established the apparent item level,
allowing nested mapping or wikilink examples to become outgoing targets. The
parser now recognizes a bare dash as an item, fixes its indentation, and treats
ordinary two-space-deeper target/rel fields as continuation fields.

This intentionally stops false nested traversal after an empty marker and also
recovers valid dash-then-target mapping records previously omitted. Existing
same-level mapping/list-wikilink items, comments and priority behavior remain.
Whitespace/comment-only items already matched; bare markers now follow the same
boundary rule. This is still a bounded line grammar, not full YAML validation.
Tabs, unconventional continuation indentation and malformed structures are not
newly generalized. Empty items contribute no target by themselves.

Resolver/external absolute paths, symlink and canonical identity limits, budgets,
writer refusal and other syntax behavior are unchanged. Tests cover nested list
and mapping false targets, indentless forms, valid mapping continuation, empty
only and comment marker controls, with source bytes unchanged. Direct script
coverage only; no installer/live refresh/inferred-link persistence.
