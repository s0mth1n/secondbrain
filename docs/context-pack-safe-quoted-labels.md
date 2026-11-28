# Control-bearing path labels after quoted-scalar decoding

147 amends held146, which is not locally adopted. JSON-decoded newline/tab paths
could render raw structural line breaks in source labels. Path labels containing
backslash, double quote, Unicode control/format/surrogate or line/paragraph
separator characters now use an explicit path-json: prefix followed by an ASCII
JSON string. Ordinary labels stay readable and unchanged. Literal escaped-looking
backslashes receive JSON escaping too, keeping them distinct from actual controls.
Header, node, edge and ambiguity candidate labels share this representation.

File opens/queue identity still use original decoded paths, never display strings.
Parent-component full-path spelling from145 is retained before display encoding.
This is explicit source spelling, not canonical/realpath proof or confinement.
Longer encoded labels can alter final truncation; final character ceiling remains.
Source body text is still untrusted Markdown, not sanitized by this path-label fix.

Raw tabs in double-quoted values are again accepted via non-strict JSON decoding,
restoring the compatibility lost146. Known JSON escapes still decode, unknown
backslash escapes still refuse, documented narrowing versus145 literal handling.
Single-quoted backslash stays literal. This is not full YAML.146's quoted neighbor
improvements remain included in147, requiring joint qualification against145.

Tests cover newline/tab/ESC/quote/backslash escaped-looking collisions, header/
node/edge/ambiguity output, raw-tab compatibility and original quote fixtures.
An initial fixture used # in a filename, but resolver treats it as anchor; that
failure is retained and corrected fixture does not claim # literal support.
No actual attack, shell execution or live/index write occurs.
