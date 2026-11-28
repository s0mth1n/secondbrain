# Literal FTS phrase quoting for link suggestions

The link suggester wraps each selected title/tag query term in FTS double quotes.
It now doubles any double quote inside a term, the FTS phrase escape convention.
Previously a supported block-list tag such as `alpha"beta` produced an
unterminated FTS string and aborted read-only suggestion discovery.

This is FTS expression quoting, not SQL parameter repair: the SQL query already
used a bound parameter. Normal terms yield the identical query string. Embedded
quotes are token separators according to SQLite's existing tokenizer; punctuation
is not an exact tag identity requirement. This adds no new metadata grammar.

Title token selection, six-title/four-tag limits, stop words, lowercase handling,
30-row candidate window, tag boost, predicate inference, top-k, existing-link
filter and candidate ordering remain unchanged. No lifecycle, README or other
eligibility rule is added. No similarity/semantic-quality claim is made, and the
suggester still does not perform language-aware segmentation. Read-only tests use
real indexed source notes and verify literal phrase matching plus ordinary-term
controls. No auto-wire is run and no source or index writes are added. Existing
auto-wire planning and commit validation are untouched.
