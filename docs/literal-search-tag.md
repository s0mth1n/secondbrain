# Literal substring tag filters

Search `--tag` now escapes percent, underscore and backslash in its bound LIKE
operand, in direct candidates and graph neighbors. `ops_team` selects that
literal substring, not `opsXteam`; `%` selects tags containing a percent sign,
not all tagged notes. This is a selector correction, not an SQL injection fix:
the query already used bound parameters.

Existing substring matching remains, so `ops_team` can still select
`prefixops_teamsuffix`. This is not exact tag identity, token matching, project
identity or an identity guarantee. Existing SQLite LIKE case behavior remains,
including its limited ASCII case folding. Empty operands still mean no filter.
Index tag parsing/storage, ranking, strict/relaxed policy, graph scope and
candidate/result limits are unchanged. There is no reindex or source mutation.
