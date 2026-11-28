# Anchored body wikilinks identify an existing note

The indexer's canonical target resolver and standalone wikilink extractor already
strip `#heading` and `#^block` fragments. Body discovery previously rejected those
forms before reaching the resolver, leaving ordinary anchored links out of the
graph. Its body matcher now accepts an optional fragment between note target and
alias and returns only the note target. The link suggester uses the same bounded
matcher for its existing-link set, avoiding redundant suggestions for that note.

Plain and aliased links remain supported; anchor-only local links such as
`[[#Heading]]` identify no separate note and remain omitted. Empty fragments after
a nonempty target are allowed. A fragment or alias does not establish that the
heading/block exists, and no heading node or semantic relation is created. Body
relations remain `wikilink`. Canonical note resolution and ambiguity behavior are
unchanged. Frontmatter edge parsing is unchanged.

Indexer HTML comment and fenced-example exclusions remain. The suggester's
existing treatment of fenced examples is not repaired here; it is not claimed to
be a full Markdown parser. No auto-wire is executed or changed. A normal index
refresh would be needed to populate existing derived graphs; none is performed
on the live vault. Tests rebuild synthetic vaults only.
