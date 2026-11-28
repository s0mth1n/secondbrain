# Audit warning locations

For ordinary LF frontmatter, per-edge policy warnings identify the physical line containing that edge's `- target:` field. This corrects the prior one-line-short base. Malformed-child warnings identify the child line, not the target. Counts, issue ordering, messages and exit policy otherwise stay the same.

These are not universally physical line numbers. The existing audit splits header text with `splitlines()`, so embedded form feed and other Unicode line separators can shift the reported positions relative to physical LF lines. The parser, normalization, links-block boundaries and target-discovery scan are unchanged.
