# NUL-bearing suggestion terms are omitted whole

The bounded frontmatter parser accepts JSON-style escaped NUL inside a quoted
tag. SQLite FTS rejects that character inside a phrase with an unterminated-string
error, even though the SQL parameter and embedded quotes are safely bound/escaped.
The suggester now omits each NUL-bearing query term whole, after its existing term
caps and deduplication. Valid sibling terms still run; no remaining terms gives
no suggestions. The term is not split or stripped into a different query.

This is a narrow FTS input compatibility correction, not SQL injection protection
or a general malformed-index error suppressor. Other SQLite failures still raise.
Newline/tab/CR phrase terms keep their existing behavior. The source/index tag
metadata is unchanged, including shared-tag scoring inputs; no grammar or storage
migration is added. A skipped term does not refill the title/tag caps.

Tests reproduce real indexed escaped-NUL failures and check valid siblings,
all-omitted behavior, existing cap boundaries and other control-character queries.
No actual auto-wire, live refresh, source/index writes or publication is performed.
