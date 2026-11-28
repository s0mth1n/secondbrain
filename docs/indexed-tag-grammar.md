# Common tag forms in indexed memory

The indexer now reads the same bounded top-level tag grammar as startup's source
fallback: plain or quoted scalars, simple inline lists, block lists and trailing
comments outside quotes. Quoted commas and hash signs stay inside their tag.
An unrelated frontmatter list or nested tags mapping does not supply tags.
Previously scalar and trailing-comment inline-list forms could vanish during
indexing even though source-fallback startup discovery recognized them.

Only tag parsing changes. Body hashtags keep their existing ASCII rule and
code/comment exclusion. Links, titles, states, scopes, schema and retrieval
ranking are unchanged. Rebuild/upsert writes the usual derived index; no source
note is rewritten and no automatic reindex occurs merely by installing code.
Existing indexes need an ordinary refresh to reflect corrected metadata.
The indexer stays self-contained for existing copied-script deployments; tests
check its parser against startup's unchanged grammar to guard drift.

This is not a general YAML loader. Anchors, aliases, nested collections,
multiline scalars/flow lists, non-JSON double-quote escapes and malformed forms
may be omitted. Duplicate top-level tag fields are accumulated, not resolved
with general YAML duplicate-key rules. Quoted strings use JSON decoding for
double quotes and doubled-apostrophe decoding for single quotes. Consequently
some old malformed or partially parsed items can disappear, while common valid
forms are restored as whole strings instead of fragments/comments.

Tag storage remains a space-joined field and search remains a literal substring
selector, not exact tag or project identity. Index and fallback discovery still
have their existing candidate and current-source bounds. Correct metadata is
not verified relevance, identity, source truth or representative recall quality.


## Inline sibling retention

An unsupported item in a balanced inline list is omitted by itself. Supported
siblings before/after it remain tags, in the indexer and startup source reader.
Nested collections are tracked while splitting so their internal commas do not
leak nested values into top-level tags. They are still not parsed as tags.
Unclosed quotes or unbalanced collections make the whole inline list ambiguous
and it is omitted. This is not error recovery for arbitrary YAML.

Plain technical tags with internal brackets/braces, such as `c[0]` and `c{x}`,
remain whole strings. Items beginning with a collection delimiter, mapping-style
`key: value`, anchors/aliases, block scalars and unsupported quoted escapes stay
unsupported. Comments outside quotes, quoted commas/apostrophes and supported
JSON string escapes keep their documented decoding. Startup parsing is changed
for per-item retention too; the helpers remain embedded in each script to
preserve standalone deployments, with equivalence regression tests.

The earlier whole-list omission candidate was held after independent QA found
valid siblings disappearing. Its source, failed intermediate runs and QA
findings are retained; it was not locally adopted.


Whole inline-flow validation now rejects an extra unmatched closing bracket or
brace outside quotes, including `tags: [a, b]]`. Previously it could retain
fragments such as `b]` despite documenting malformed whole-list omission. This
strictness applies only to the outer inline-list validation, not to scalar or
block tags containing a closing character. Quoted delimiters and balanced
internal technical brackets/braces keep their existing behavior; no new YAML
syntax or item-level interpretation is added.
