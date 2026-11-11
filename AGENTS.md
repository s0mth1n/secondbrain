# AGENTS.md — Second Brain Operating Manual for AI Agents

## What Is `sebrain`?

`secondbrain` is a **persistent, shared memory** for AI agents (Hermes, Antigravity, and others). It is:
- **Local-first & Filesystem-based** — plain Markdown on disk
- **Git-controlled** — every change tracked and recoverable
- **Model- and Agent-independent** — same memory across all LLMs and tools
- **Designed for low token consumption** — targeted retrieval, never full-brain loading

---

## Directory Structure

| Directory | Purpose |
|-----------|---------|
| `raw/` | Immutable intake only. Dump transcripts, research, and raw exports here |
| `context/` | Stable facts: user identity, projects, tech stack, preferences |
| `brain/decisions/` | Curated synthesis: durable architectural decisions |
| `brain/notes/` | Curated synthesis: general durable technical knowledge |
| `brain/references/` | Curated external resources with extracted insights |
| `brain/lessons/` | Curated synthesis: failures, gotchas, wisdom |
| `brain/ideas/` | Future work, experiments, backlog |
| `skills/` | Agent templates for reusable technical workflows |
| `directives/` | SOP workflows: research, debugging, onboarding, maintenance |
| `notes/` | Working audit and verification reports held outside the curated `brain/` taxonomy; promote into `brain/` once durable |
| `design/` | In-flight design proposals and measured evaluations for tooling changes |
| `areas/` | Ongoing responsibilities with a standing standard to maintain, as opposed to projects, which end |
| `docs/` | Generated executive roadmap (`docs/roadmap.md`), folded from `.work/todo.jsonl` |
| `execution/` | Deterministic CLI tools: AST repomap, search, validation, edge maintenance, backups, git helpers |
| `relay/` | Active session state (`STATE.md`) and handoff history |
| `.work/` | Append-only event logs (`todo.jsonl`) for fold generation |
| `tests/` | Unittest suite for retrieval and graph tooling — run `.venv/bin/python -m unittest discover -s tests` |
| `.secondbrain/` | Derived, Git-ignored artifacts: the SQLite FTS5 index (`.secondbrain/vault.fts5.db`); regenerable from source |
| `.tmp/` | Throwaway files — never persistent, Git-ignored |

---

## Memory Planes (Strict Separation)

To prevent context rot, `sebrain` separates knowledge into three distinct planes:

1. **Procedural (Always loaded, <2k tokens)**: `AGENTS.md`, `skills/`, `directives/`, `context/`.
2. **Working (Session-only)**: `relay/STATE.md`, `.work/todo.jsonl`, `scratch/`.
3. **Institutional (Git-backed, On-demand)**: `brain/` (OKF bundles). 

**CRITICAL RULE:** Never load `brain/` as procedural memory. Institutional memory must only be retrieved via `context-pack.sh` (ContextPacks) to prevent context window bloat and maintain structural awareness.

---

## Loading Priority (Default)

When starting a task, load in this order — **stop when you have enough**:

1. `INDEX.md` — the hand-maintained knowledge map (`BOOT_INDEX.md` is the generated, always-accurate catalog; regenerate it with `sb boot-index` after adding or renaming a note)
2. Relevant `context/` files (user, projects, tech-stack, preferences)
3. Project-specific context (`context-capsule.sh <project>`)
4. Relevant `skills/` or `directives/` (if task matches a known workflow)
5. Specific `brain/` notes (via `search-fts.sh "query"`)

**Never load everything.** The goal is 2–5 relevant notes, not the whole vault.

---

## Agent Command Triggers (Autonomous Operation)

The user should never have to manually run execution scripts in the terminal. When given high-level instructions, **execute the corresponding scripts automatically**:

| User Intent / Command | Agent Autonomous Action |
|---|---|
| **"Ingest this project `<path>`"** or **"Add repo `<path>`"** | Run `sb ingest <path>`, verify `context/projects/<name>.md`, update `INDEX.md`, and report findings. |
| **"Load context for `<project>`"** or **"Switch to `<project>`"** | Run `sb context <project> --agent <name>` (or `sb capsule <project>`) to load bounded working context and AST repomap. |
| **"Save session"**, **"Wrap up"**, or **"Handoff"** | Update baton via `sb handoff` or `sb relay stamp`, run `sb validate`, and commit state. |
| **"Trace decision `<slug>`"** or **"Decision lineage"** | Run `sb lineage <slug> --tree` to visualize decision evolution and supersessions. |
| **"Distill this report/log `<path>`"** | Run `sb distill <path> --category <lesson|decision|concept>` for a read-only, unreviewed source excerpt. It does not extract facts, write notes or commit; review and rewrite before a separate explicit curated write. |
| **"Catch up"**, **"Where were we?"**, or **"Status"** | Run `sb status`, inspect recent `git log`, and report the active state to the user. |
| **"Search memory for `<query>`"** | Run `sb search "<query>"` and cite relevant notes. |
| **"Health check"** or **"Validate brain"** | Run `sb validate` and report passing/failing checks. |
| **"Clean up"**, **"Deduplicate"**, or **"Run hygiene"** | Run `sb clean` to auto-deduplicate project capsules, purge 0-byte ghost files, auto-heal FTS5, and fold roadmaps. |
| **"What links to `<note>`?"** or **"Find backlinks"** | Run `sb backlinks <slug>` and cite referencing notes and lines. |

---

## Maintenance & One-Off Repair Tools

These are run deliberately, never as part of the normal write path. All of them are **idempotent** (a second run reports no changes) and **dry-run by default** — `--apply` is what writes.

| Tool | Purpose |
|---|---|
| `execution/migrate-edges.py` | Idempotent OKF v0.2 edge-schema migrator. `--check` (default) reports only; `--apply` rewrites frontmatter in place. Backfills `source_id` / `valid_from` / `confidence` on pre-existing edges, using the literal sentinel `unrecorded` for provenance it cannot recover rather than inventing one, and converts legacy `- "[[slug]]"` link lists into typed `related_to` edges. |
| `execution/fix-edge-targets.py` | Idempotent edge-target canonicalizer. Rewrites `links[].target` values into the repo-relative `<path>.md` form that `add-edge.sh` writes. It **never invents a target**: unresolvable targets are reported and left untouched. `--check` exits 1 while any remain. |
| `execution/edge-vocab.txt` | Single source of truth for the controlled `links[].rel` predicate vocabulary, read by `add-edge.sh`, `audit-edges.sh`, and `migrate-edges.py`. **Format contract:** one predicate per line; lines starting with `#` and blank lines are ignored; anything after a `#` is a comment. Never inline this list in a script again — the duplicated copies drifted once already. |
| `execution/backup-vault.sh` | Writes a verified git bundle plus a working-tree tarball to `~/secondbrain-backups`, rotating to keep the most recent 14 (`KEEP=` overrides). `--verify` checks the newest bundle. Set `SECOND_BRAIN_BACKUP_REMOTE` to a path or ssh target to also copy the bundle off-box. |
| `execution/frontmatter.py` | Shared frontmatter `split()` / `join()` module with a **byte-exact round-trip guarantee** (`join(*split(text)) == text`). Every rewriter must use it and call `verify_roundtrip()` before writing — hand-rolled slicing truncated the closing fence from 117 notes once. |
| `execution/fix-yaml-frontmatter.py` | Repairs frontmatter that a real YAML parser rejects. Three historical shapes: `links:` sharing a line with its first item (plus a stray `[]`), and legacy column-0 `- "[[slug]]"` / bare-slug items appended after typed edges. Typed edges are preserved byte-for-byte; stray items become typed edges using the same `unrecorded` / `0.50` provenance policy as `migrate-edges.py`. Idempotent; `--check` exits 1 while any remain. |
| `execution/check-placement.sh` | Enforces standing rule 13 as a pre-commit gate. Permits the five hand-maintained root documents and markdown under the vault's content directories; rejects a note anywhere else, because a note outside `brain/` is not validated, not indexed, and not retrievable. Reads the git index, so it only ever blocks *newly added* misplaced notes. `SKIP_PLACEMENT_CHECK=1` bypasses it and logs loudly. |

**Test command** (after any change to retrieval, indexing, or the graph):

```bash
.venv/bin/python -m unittest discover -s tests
```

75 tests pass. **pytest is NOT installed** in this vault — do not invoke `pytest`; `unittest` is the runner.

---

## Standing Rules (Non-Negotiable)

1. **Never fabricate facts, numbers, dates, names, PRs, decisions, or history.**
2. **If information is unknown, say it is unknown** — do not invent it.
3. **Prefer specific facts over vague summaries.**
4. **Date knowledge that can change over time** — use `YYYY-MM-DD-slug.md`.
5. **Preserve historical decisions** — link new decisions to superseded ones; never silently rewrite history.
6. **Do not store trivial conversational chat or transient command outputs.**
7. **Store information only if it will save time in a future session.**
8. **Prefer updating an existing relevant note over creating duplicates.**
9. **Use wikilinks only where an actual relationship exists.**
10. **Keep notes concise and information-dense.**
11. **Never load the entire brain into context.** Use `context-pack.sh` for bounded retrieval.
12. **Commit important changes deliberately.** Legacy `write_concept.sh`, `new-note.sh`, and `relay.sh stamp` have auto-commit behavior, but a note write and Git commit are not one atomic transaction. `sb capture` / `memory_capture` and assertion writes do not commit. `sb distill` never writes, stages or commits. Do not assume a periodic auto-commit service is installed or active.
13. **Do not write directly to `brain/`.** Use a reviewed creation operation such as `sb capture` / `memory_capture`, or the legacy `sb note <category> <slug>` / `sb learn <slug>` paths with their documented behavior and limits. `sb distill <file>` is preview-only, not a sanctioned writer or an extraction model. Its old implicit write/auto-commit behavior was removed; `--write` fails closed. Do not save its unreviewed draft wrapper as a curated note. See [`docs/distillation.md`](docs/distillation.md) for migration. General `execution/write_concept.sh` remains a separate legacy helper; distill no longer calls it. Source-backed structured claims use the separate reviewed assertion/evidence workflow in [`docs/assertions.md`](docs/assertions.md).
14. **Bidirectional Graph & Project Linking**: Never create isolated island notes. Every newly created note must include a `## Related Knowledge` section with at least one contextual body `[[wikilink]]` linking it to related concepts or its project capsule (`context/projects/<project>.md`). When authoring a note for a project, register it under `files:` in `context/projects/<project>.yaml`.

---

## Memory Retrieval (BEFORE Substantial Work)

1. **Understand the task** — What is being asked?
2. **Determine the project/domain** — Check `INDEX.md` or `context/projects.md`.
3. **Search `sebrain`** — Run `sb search "<query>"` or `execution/search-fts.sh "<query>"`.
4. **Read relevant decisions & lessons** — Check `brain/decisions/` and `brain/lessons/` before proposing architecture changes.
5. **Continue with the minimal relevant subset** — Do not over-read.

---

## Memory Creation (AFTER Substantial Work)

**The Test:** *"Did we make an important decision, solve a non-obvious bug, or establish a reusable pattern?"*
- **If NO** → Do not create a memory note.
- **If YES** → Create/update the appropriate note using `sb note <category> <slug> [--tags project]`. Ensure it links to the project capsule/MOC and related notes in `## Related Knowledge`.

> For templates, writing standards, and conflict resolution, see [`directives/memory_writing.md`](directives/memory_writing.md).
