# Quick Agent Operating Reference

> Fast context summary. Refer to `AGENTS.md` for full background and script details.

## Identity
This repository serves as the user's persistent, local-first shared memory store.

## First Steps on Any Task
```bash
# 1. Search for existing context (MANDATORY GATE)
sb search "topic" --limit 5

# 2. Load bounded project context & AST repomap
sb context <project> --agent <name>

# 3. Clean and auto-heal vault
sb clean

# 4. Consult INDEX.md if project scope is broader
sb context secondbrain --agent <name>
```

## Retrieval Order
1. `INDEX.md` - system map
2. `context/user.md` - background and current goals
3. `context/projects/<name>.yaml` - capsule for the active project
4. `brain/lessons/` - review past gotchas before starting related work
5. `brain/decisions/` - review architectural decisions
6. `brain/notes/` and `brain/references/` - technical context
7. `skills/` - task-specific workflow checklists

## Rules of Operation
- Never invent facts, pull request numbers, dates, or technical decisions.
- Always search before writing (`search-fts.sh` or `sb search`).
- Retain only durable, reusable knowledge; avoid capturing transient conversation logs.
- Update existing notes where appropriate rather than creating duplicate files.
- Write through the safe path when other agents share the vault: `sb capture` (dedup-checked create) and `sb update --expected-revision <rev>` (conflict-checked update; get `<rev>` from `sb rev`). Over MCP, use `memory_capture` / `memory_update`.
- Commit meaningful updates to Git with standard conventional commit messages.

## Memory Creation Criteria
Ask: "Will this information save time or prevent a mistake in a future task?"
- If yes: record it in `brain/` using `execution/new-note.sh` or `sb note`.
- If no: do not store it.

Detailed templates and guidelines are located in `AGENTS.md`.

## Memory quality signals

- `sb conflicts` - audit supersession cycles, dangling supersessions, unreconciled contradictions, duplicate titles.
- `sb heat` - returned-hit report for explicit `sb search --log-access` sessions, not actual usage.
- `sb search` preserves BM25 by default; experimental `--temporal` opts into recency/stale heuristics.
