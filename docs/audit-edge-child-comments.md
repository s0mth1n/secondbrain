# Audit edge child comments

The bounded typed-edge audit skips blank and comment-only child lines in its existing four-space child region. A colonless non-comment child produces a `malformed edge field (expected key: value)` warning with its physical file line and exit 1, while remaining child fields and later edges are still audited. Previously these lines could cause a tuple-unpack traceback and no audit summary. Comments containing colons are not interpreted as fields.

This is not YAML parsing or general block-grammar alignment. Existing links-block detection, four-space child region, quote stripping, unknown-field treatment, provenance rules and target resolution are unchanged. An unindented blank still ends the current child region under the legacy grammar. File contents are not rewritten.
