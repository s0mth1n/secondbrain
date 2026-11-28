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
| `auto-sync.sh` | Bash | Sync v2: refreshes retrieval, then snapshots current work under CI policy; cleanup/roadmap/catalog are explicit |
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
| `move-note.sh` | Bash | Disabled: refuses before writes until safe move preflight and recovery exist |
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

## Repair safety

See [repair safety and compatibility](../docs/repair-safety.md) before running
YAML or edge-target repairs. Strict metadata refusals, batch outcomes and
replacement limits are intentional and differ from older direct writes.

## Maintenance
- Review scripts quarterly for correctness and relevance
- Update when dependencies change
- Remove obsolete scripts
- Run `ci-validate.sh` before committing any modifications
### Sync v2 maintenance separation

`sb sync` / `auto-sync.sh` keeps the existing CI and staged-work policy, saves
already-present work after attempting a derived-only retrieval rebuild before
CI. This lets the gate inspect refreshed graph state after a canonical fix. A
refresh failure warns that freshness is unconfirmed; the unchanged CI policy
still decides whether snapshotting is permitted. An unchanged worktree still
gets a refresh attempt. Initial staged-work/index-lock skips do not refresh. A successful snapshot is not proof of
retrieval freshness, and local commits are not off-machine backups.

Sync no longer runs destructive dedup/ghost cleanup or tracked roadmap/catalog
writers. Use `sb clean` / `execution/clean-vault.sh` explicitly for those, or run
`fold.py` / `compile-index.py` explicitly. Existing external schedules calling
only sync retain retrieval refresh attempts but lose automatic cleanup and
roadmap/catalog freshness. No checked-in timer definition was found and no
installed timer was inspected or changed. No replacement service is installed.

Supported sync and clean entrypoints share the store's cooperative vault write
lock. Their `*-body.sh` files are implementation details, not standalone
entrypoints. Store capture/update/assertion writes wait while sync validates,
stages, commits and refreshes; explicit clean waits too. Editors, direct Git
commands, direct body invocations and other scripts that do not use this lock
are outside that exclusion. Do not call a lock-owning entrypoint recursively
from a cooperating lock holder.

On a verified snapshot outcome, stdout includes `SYNC_RESULT` followed by JSON
with `snapshot` (`committed` or `unchanged`), exact `head`, and `retrieval`
(`ok` or `failed`). Exit 4 means the Git snapshot succeeded or was already
unchanged but retrieval refresh failed. It does not mean the commit was undone.
Exit 0 covers ordinary success or existing early skips, which have no
`SYNC_RESULT`; exit 2 retains CI refusal semantics. Other Git/process failures
remain nonzero without a successful snapshot result. Callers should inspect the
record and exit together, not interpret every nonzero status as no commit.


### Alias-aware index refresh

`indexer.py --upsert NOTE` (and `build-fts.sh` / `incremental-index.sh` wrappers)
now runs a transactional vault-wide refresh for an eligible existing note.
A note's basename or `wiki_key` can change how unchanged sources bind their
links. Updating only that note leaves old edges behind, including silently
bound links that have become ambiguous. Referenced ambiguity refuses the
refresh, retains the prior index, and returns nonzero. Unreferenced duplicates
remain allowed. Qualify ambiguous links and retry. Canonical note writes are
not undone by a failed refresh; callers warn that retrieval may be stale.

`clean-vault-body.sh` also reindexes all current sources in its healing
transaction, not only notes whose mtimes changed. Its preflight refuses known
ambiguity before canonical cleanup. Preflight does not lock the filesystem;
later failures can leave canonical cleanup changes but roll back uncommitted
index healing. Neither route guarantees freshness after concurrent filesystem
changes. The library `upsert_note` remains a note-local primitive, and callers
using it directly own cross-note alias invalidation.

This trades incremental speed for correctness. One synthetic run with 1,000
roughly 1 KB notes measured alias-map collection at 0.039 seconds, body-only
preflight at 0.063 seconds, and a full transactional rebuild at 0.322 seconds.
These are local fixture timings, not a benchmark or a real-vault guarantee.
Refresh reads all indexed notes and holds the SQLite writer transaction across
the rebuild, so large vaults and slow filesystems cost more time and I/O.

`--delete` is still a row-local removal, not a vault-wide refresh. Removing a
note can change which remaining note owns a formerly ambiguous alias; other
sources are not rebound until a successful refresh. The delete command does
not remove the canonical file. Use a full refresh after filesystem rename or
removal when cross-note alias bindings must be current. Existing parser
heuristics, inline-code example links, and resolver/indexer differences remain.
