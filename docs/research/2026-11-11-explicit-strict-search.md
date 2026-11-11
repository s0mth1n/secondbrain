# Caller-selected all-term search, not automatic subject inference

2026-11-11. Small explicit retrieval control; automatic recall defaults unchanged.

## Gap and scope

Existing CLI/MCP search filters cover state, note type, tag and memory plane. They cannot require a chosen subject/attribute's query terms to remain together: search always supplements a strict query with OR candidates when fewer than the requested limit match. Typing `AND` is not a workaround because the query sanitizer treats operator-looking terms as literal text. No pre-existing flag disables relaxation.

A new opt-in `--strict` CLI flag, and `strict: true` MCP/Hermes tool argument, retain only the existing strict lexical phase. A caller can search `Aster owner` or `AbsentProject salary` without broadening to any note mentioning only owner or salary. Graph-expanded candidates obey the same query predicate. No new index, schema, dependencies, copied upstream code or guessed entity extractor is added. Schemas advertise boolean strict=false; non-boolean tool values fail rather than silently broadening the call.

This is deliberately smaller than a second required-term list, a new entity schema, or a path-scope API. It reuses the search's current quoted prefix-term semantics and existing filters. Default CLI/MCP/Hermes results and automatic hook queries remain unchanged.

## Contracts and limits

- Every query term is required in the same indexed note. Terms are matched with SQLite's existing tokenizer/prefix rules, not exact natural-language understanding.
- Indexed YAML, title, tags and links can satisfy terms. A note quoting an unanswered question can still match them all. This is not a truth, answerability or entity-identity guarantee.
- Full conversational prompts, synonyms absent from text, and multi-source comparisons can return no hits. The previously rejected strict-default policy stays rejected. Choose short task-aware keywords, separate subject searches when needed, and read the returned evidence.
- Empty all-term search means only no literal all-term hit, not proof that the fact or person does not exist. An absent salary result is not itself a verified negative fact.
- Existing state, type, tag, plane, include and logging controls remain in effect. Defaults remain backward compatible.

## Regression evidence

CLI tests check relaxed unknown-subject results remain unchanged by default, strict returns empty for that caller-selected combination, known all-term query works, single-term behavior matches default, and operator-looking query words cannot broaden results. Graph neighbors must also carry every selected term. The graph test intentionally avoids a term embedded in a wikilink: links are indexed text and legitimately satisfy a lexical constraint.

Actual MCP stdio and Hermes provider tests check default/false parity, absent/known subject queries, schema exposure and rejection of string/numeric/null/list boolean impostors. This tests the provider interface, not an installed host. Existing synthetic evidence fixtures remain unchanged; no generated-answer accuracy, automatic abstention or comparative tool superiority claim follows.
