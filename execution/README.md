# Execution — Deterministic Scripts & Automation

## Purpose
This directory contains deterministic scripts and executable automation that should live outside of memory notes.

## What Belongs Here
- **Setup scripts**: Install dependencies, configure environment
- **Build & test scripts**: Compile, run tests, benchmarks
- **Deployment scripts**: Push to infrastructure, update services
- **Data transformation scripts**: Convert raw sources into knowledge
- **Maintenance scripts**: Backups, cleanup, health checks
- **Agent helper scripts**: Tools that Hermes or Antigravity can call

## What Does NOT Belong Here
- Non-deterministic or exploratory code (use `brain/notes/` or `skills/` for knowledge)
- Large applications (consider a separate repo)
- Scripts that belong in a project's own repository
- Memory or knowledge content (use `brain/` or `skills/`)

## File Naming
```
descriptive-name.sh         # Bash/POSIX shell
descriptive-name.py         # Python
descriptive-name.go         # Go
Makefile                    # If appropriate
```

## Tool Inventory

| Script | Type | Purpose |
|--------|------|---------|
| `sb` | Bash | **Unified CLI interface** for all secondbrain search, capsules, notes, lineage, and validation |
| `indexer.py` | Python | High-performance SQLite FTS5 indexer, canonical edge resolver, and memory plane classifier |
| `context.py` | Python | Bounded agent prompt context synthesis with token budgets and baton injection |
| `lineage.py` | Python | Decision genealogy tracer with ASCII tree and Mermaid flowchart rendering |
| `distill.py` | Python | Read-only, exact source excerpt preview for review; no inference, note writes or auto-commit |
| `relay_sync.py` | Python | Multi-agent baton aggregator compiling `relay/batons/` into `relay/STATE.md` |
| `relay.sh` | Bash | Agent session baton pass, handoff logging, and git commit helper |
| `write_concept.sh` | Bash/Python | Validates OKF v0.2 frontmatter, writes concept, auto-commits, and updates FTS |
| `auto-sync.sh` | Bash | Periodic 10m safety net: regenerates roadmap, checks integrity, and auto-commits |
| `context-pack.sh` | Bash/Python | High-signal bounded knowledge graph traverser via OKF links with superseded warnings |
| `fold.py` | Python | Compiles `.work/todo.jsonl` into executive `docs/roadmap.md` |
| `evaluate-task.py` | Python | Deterministic rubric evaluation harness preventing LLM self-grading loops |
| `search-fts.sh` | Bash | Ranked weighted BM25 full-text search with memory plane separation (institutional/procedural/working) |
| `build-fts.sh` | Bash | Build or rebuild SQLite FTS5 database index (delegates to indexer.py) |
| `backlinks.sh` | Bash/Python | Sub-millisecond SQLite backlink query with canonical edge resolution |
| `clean-vault.sh` | Bash/Python | Vault hygiene: auto-healing FTS5, deduplication, ghost purge, and deleted-note cleanup |
| `refresh-project.sh` | Bash | Regenerate AST repomaps for project repositories |
| `verify-note.sh` | Bash/Python | Human verification workflow for agent-generated notes |
| `context-capsule.sh` | Bash/Python | Assemble token-efficient project context pack |
| `ingest-project.sh` | Bash | Automated repository ingestion into project profile |
| `repomap.py` | Python | AST-based code skeleton generator (stdlib ast + regex fallbacks) |
| `ci-validate.sh` | Bash | Automated 8-point CI integrity check suite |
| `new-note.sh` | Bash | Create note templates with strict YAML frontmatter |
| `fix-frontmatter.sh` | Bash | Non-destructive frontmatter auto-repair |
| `add-edge.sh` | Bash | Add typed relationship edge with provenance and FTS upsert |
| `audit-edges.sh` | Bash | Audit relationship edges and provenance health |
| `resolve-wikilink.sh` | Bash | Obsidian-compatible priority wikilink resolver with wiki_key support |
| `extract-wikilinks.sh` | Bash | Extract wikilinks with targets and aliases |
| `validate-wikilinks.sh` | Bash | Validate broken links, table leaks, and aliases |
| `move-note.sh` | Bash | Move note and rewrite all vault backlinks |
| `incremental-index.sh` | Bash | SHA-256 + mtime WAL incremental indexer |
| `merge-driver-frontmatter.sh` | Bash | Frontmatter-aware 3-way git merge driver |
| `agy-proxy.py` | Python | Antigravity CLI HTTP proxy with sandbox enforcement |
| `recent_memory.sh` | Bash | Recently modified notes |
| `search_secondbrain.sh` | Bash | Unified ripgrep search interface |

---

## Conventions
- **Shebang**: Include appropriate shebang (`#!/usr/bin/env bash`, etc.)
- **Executable**: Set executable bit (`chmod +x script.sh`)
- **Documentation**: Each script should have a header explaining purpose, usage, and dependencies
- **Idempotency**: Prefer scripts that can be run multiple times safely
- **Error handling**: Use `set -euo pipefail` in bash, proper error handling in other languages
- **Parameters**: Accept configuration via arguments or environment, not hardcoded paths

---

## Maintenance
- Review scripts quarterly for correctness and relevance
- Update when dependencies change
- Remove obsolete scripts
- Run `ci-validate.sh` before committing any modifications