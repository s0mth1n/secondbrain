# Decode common quoted link scalars in ContextPack

Quoted target parsing previously stopped at the first quote, so double-quoted
escaped quotes and YAML-style doubled single quotes lost valid linked notes.
Double-quoted link scalar values now use JSON string decoding, a bounded common
subset of YAML quotes. Single-quoted values decode doubled apostrophes. Trailing
whitespace/comments are still accepted; other trailing text or malformed quotes
remain omitted. Both mapping fields and whole wikilink list scalars use this.

Intentional changes extend beyond quote filenames: JSON escapes such as backslash,
Unicode and tab now decode rather than remaining literal backslash characters.
Unknown backslash escapes now refuse the scalar. Single-quoted backslashes remain
literal. This is not complete YAML escape/folding/tag support. Decoded control
characters in a filename are not newly display-escaped by ContextPack; existing
label/display limits remain. No shell evaluation is performed.

Existing target resolution still strips outer quote/bracket syntax, aliases and
anchors, so some quote-at-filename-boundary cases remain unsupported. Resolver
identity/external path, budgets, priorities and writer behavior are unchanged;
new valid neighbors can change bounded pack membership. Tests cover actual inner
quote/apostrophe filenames in mapping and list forms with comments/anchors, plus
invalid quote/tail/escape rejection. Direct script only, no live/index writes.
