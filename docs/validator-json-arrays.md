# Wikilink validator JSON arrays

`validate-wikilinks.sh --json` returns `broken_links`, `table_links` and `alias_mismatches` as JSON arrays of diagnostic strings. Previously each field was a string containing serialized JSON, requiring a second decode. This corrects field types and may require consumers that worked around the double encoding to remove their extra decode. No in-repository consumers were found.

Validation rules, diagnostic text/order, summary output and exit policy are unchanged. In particular, JSON mode still exits zero when it successfully emits findings, even if arrays are nonempty. Use the arrays to inspect findings, or summary mode for the existing finding-sensitive exit code. Existing extraction/resolution failure handling and line-oriented diagnostic limitations are unchanged; this is not a validator reliability or grammar rewrite.
