# Second Brain: Persistent Multi-Agent Memory & Context Engine

[![CI Validation](https://img.shields.io/badge/CI-8--point%20Health%20Pass-brightgreen)](#automated-ci-health-check)
[![Format](https://img.shields.io/badge/Format-OKF%20v0.2-blue)](#open-knowledge-format-okf-v02)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> A local-first, filesystem-based persistent memory system for AI coding assistants (Claude, Cursor, Antigravity, Hermes) and human developers.

---

## Why Second Brain?

Most AI coding assistants suffer from **context amnesia**: they forget decisions across sessions, repeat past debugging mistakes, hallucinate APIs, and bloat prompt context by blindly dumping entire files into the conversation window.

**Second Brain** provides a deterministic, version-controlled shared memory store built on top of plain Markdown files, Git, and SQLite FTS5.

### Key Capabilities

- **Tri-Plane Memory Separation**:
  - **Procedural (<2k tokens)**: Always loaded (`AGENTS.md`, `context/`, `directives/`).
  - **Working (Session-only)**: Ephemeral batons and task handoffs (`relay/STATE.md`).
  - **Institutional (On-demand)**: Curated architectural decisions, lessons, and references in `brain/` retrieved via BM25.
- **Bounded Context Packs (`sb context <project>`)**: Automatically packages project AST repomaps, active decisions, gotchas, and batons under a strict token ceiling (~2.5k tokens) to prevent context window exhaustion.
- **Multi-Agent Relay System (`sb relay`)**: Decoupled asynchronous baton-passing and task handoffs between different AI agents (e.g. Claude Code in CLI, Antigravity in IDE).
- **Fast-Capture Inbox (`sb inbox`)**: Zero-ceremony micro-learning capture that auto-commits directly to Git.
- **Tiered BM25 Search (`sb search`)**: SQLite FTS5 search engine supporting strict boolean queries with automatic fallback to BM25-ranked disjunctions, optional experimental temporal relevance (`--temporal`); default BM25 ordering is unchanged.
- **Truth-State & Conflict Audit (`sb conflicts`)**: Deterministic audit of supersession cycles, dangling supersessions, unreconciled contradictions, and duplicate active titles. Wired into CI as check 8c.
- **Access Heat Telemetry (`sb heat`)**: Opt-in `sb search --log-access` records returned paths/times locally, without query text. `sb heat` reads returned-hit frequency, not actual use; no automatic archival.
- **Latent Semantic Graph Auto-Wiring (`sb suggest`)**: Evaluates BM25 text relevance and shared taxonomy to recommend and wire bidirectional typed relationship edges (`implements`, `supersedes`, `informs`, `related_to`).
- **Knowledge Graph Topology Analytics (`sb stats`)**: Real-time network telemetry calculating in/out degree distributions, density, authority hubs, and memory plane allocations.
- **8-Point CI Validation (`sb validate`)** (now with the 8c truth-state & conflict audit): Automated integrity testing checking wikilink resolution, orphan detection, staleness expiry, frontmatter schema compliance, and case collisions.

---

## Directory Structure

```text
secondbrain/
├── AGENTS.md                  # Complete operating manual for AI agents
├── AGENTS-QUICK.md            # Quick reference cheat sheet
├── INDEX.md                   # Navigational knowledge map
├── brain/                     # Curated institutional memory (OKF v0.2)
│   ├── decisions/             # Architectural Decision Records (ADRs)
│   ├── lessons/               # Operational gotchas & post-mortems
│   ├── notes/                 # Modular concept deep dives
│   ├── references/            # Distilled external specifications
│   └── ideas/                 # Technical explorations backlog
├── context/                   # Stable facts & bounded project capsules
│   ├── user.md                # Human developer identity & goals
│   ├── preferences.md         # Coding conventions & constraints
│   ├── tech-stack.md          # Toolchains, runtime environments, OS
│   ├── projects.md            # Active and archived project list
│   └── projects/              # Repomaps and project profiles (.yaml)
├── directives/                # Standard Operating Procedures (SOPs)
├── execution/                 # Deterministic CLI suite (sb, search, ingest)
├── raw/                       # Immutable intake & fast inbox
├── relay/                     # Multi-agent baton state & handoff history
│   ├── STATE.md               # Active dashboard of all agent batons
│   └── batons/                # Per-agent focus and next steps
└── skills/                    # Reusable step-by-step workflow checklists
```

---

## Quickstart

### 1. Installation

Clone the repository and run the installer:

```bash
git clone https://github.com/yourusername/secondbrain.git ~/secondbrain
cd ~/secondbrain
./install.sh
```

Ensure `~/.local/bin` is in your `$PATH`:
```bash
export PATH="${HOME}/secondbrain/execution:${HOME}/.local/bin:${PATH}"
```

### 2. Basic CLI Commands

```bash
# Search vault using tiered BM25 with multi-hop graph expansion
sb search "data leakage" --hops 1 --limit 5

# Load bounded context for an active project (<2.5k tokens)
sb context example-project --agent my-agent

# Zero-ceremony instant memory capture (auto-scaffolds, indexes, & commits)
sb learn lesson postgres-wal "Enabling WAL mode reduced lock contention by 80%" --tags "db,postgres"

# Inspect multi-agent baton dashboard
sb status

# Fast-capture a quick insight to raw/inbox.md
sb inbox "PostgreSQL WAL archiving requires archive_mode = on"

# Create a new Decision Record (scaffolds OKF v0.2 template)
sb note decision use-sqlite-fts5 --title "Use SQLite FTS5 for Local Search"

# Run the 8-point CI validation suite
sb validate

# Run automated vault hygiene & auto-healing
sb clean

# Discover & auto-wire latent graph edges
sb suggest use-sqlite-fts5 --auto-wire

# Audit truth-state consistency (cycles, dangling supersessions, contradictions)
sb conflicts

# Report hot vs cold memory (access-heat telemetry)
sb heat --days 30

# Inspect knowledge graph topology & authority metrics
sb stats

# Inspect knowledge graph structural health (small-world sigma, articulation points)
sb health

# Compile and verify the high-density boot catalog
sb boot-index --check

# Run the regression test suite
.venv/bin/python -m unittest discover -s tests
```

---

## Connecting Your AI Agents

### MCP server (recommended): one shared memory across harnesses
Every harness that speaks MCP (Antigravity, Codex, Hermes, Claude Code, ...) can read and write the SAME vault through `sb mcp` - a stdio MCP server with no network and no API keys. Each harness gets a one-line config instead of a per-tool memory copy:

```bash
codex mcp add secondbrain -- ~/secondbrain/execution/sb mcp      # Codex
hermes mcp add secondbrain --command "~/secondbrain/execution/sb mcp"  # Hermes Agent
# Antigravity: add an MCP server entry pointing at ~/secondbrain/execution/sb mcp
```

Tools exposed: `memory_search`, `memory_read`, `memory_capture`, `memory_update`, `memory_context`. Concurrent writers (MCP tools and the legacy `sb note`/`sb learn` and direct `write_concept.sh` paths alike) are serialized with a per-machine lock, updates are revision-checked (a stale write conflicts instead of overwriting another harness), every write records actor/source in a provenance log, and captures are checked for duplicate titles/wiki_keys. The lock coordinates one machine only; git sync across machines has no automatic conflict safety. Setup per harness, limits and test status: [docs/adapters.md](docs/adapters.md).

### Manual instructions (fallback for harnesses without MCP)
Add the following instruction to your agent's system prompt or global rules (`AGENTS.md` / `.cursorrules` / `GEMINI.md`):

```markdown
Before proposing architectural changes or writing project code:
1. Run `sb search "<topic>"` to inspect prior decisions and lessons.
2. If working in a project repository, run `sb context <project> --agent <name>`.
3. Adhere to directives in `~/secondbrain/directives/`.
4. If a non-obvious bug or architectural choice is made, record it via `sb note`.
```

---

## Open Knowledge Format (OKF v0.2)

All durable notes in `brain/` adhere to OKF v0.2 YAML frontmatter:

```yaml
---
type: DecisionRecord           # DecisionRecord | LessonRecord | Concept | Reference | IdeaRecord
title: "Decision Title"
generated:
  by: agent                    # agent | user
  at: 2026-01-01T00:00:00Z
verified:
  - by: user
    at: 2026-01-01T00:00:00Z
stale_after: 2028-01-01T00:00:00Z
wiki_key: decision-slug
truth_state: active            # active | current | superseded | deprecated
links:
  - target: related-slug
    rel: related_to
    source: origin-identifier
tags:
  - architecture
  - database
---
```

---

## Project refresh Git policy

A project map can update in the worktree before automatic Git commit is refused.
The refresh path does not run hooks, refuses unsupported signing/normalization
policies, and has explicit ref/index recovery and branch-switch race limits.
Read [project refresh policy and recovery](docs/refresh-git-policy.md) before use.

## Contributing & License

Contributions are welcome! Please run `sb validate` before opening a pull request to ensure all wikilinks, schemas, and tests pass.

Distributed under the **MIT License**. See [LICENSE](LICENSE) for details.

`sb distill <file>` now previews an unreviewed exact source excerpt only. It does not extract facts, write an active note or auto-commit. See [distillation migration](docs/distillation.md).

### Ambiguous note names

`memory_read` / native `secondbrain_read` accepts an exact vault-relative path
or an unambiguous title, slug, date-stripped slug or wiki key. When a name matches
more than one note, read refuses and lists the matching paths. Retry with the
intended exact path from search or review. It does not choose a source by directory
iteration order. This is source selection, not proof that a note's claim is true.

Title and wiki-key lookup uses only a complete opening frontmatter block within
its existing 2,048-character lookup window. Body examples and incomplete headers
are not note identities. For longer headers, use the exact path (or unique slug).
This remains the existing simple scalar lookup, not a complete YAML parser.

### Raw capture filesystem boundary

Raw `capture()` append, capture iteration, retry dedup and byte-size scans open
state/capture directories relative to the selected vault and refuse symlinked
state, capture directories, locks or files. Capture files and locks must be
regular files with one hard link. FIFO/device paths are refused without waiting.
Direct calls raise on unsafe paths; the existing harness/provider error handling
remains fail-open. Missing capture directories still read as empty without writes.
A capture directory containing nonregular entries must be repaired locally before
new captures are accepted. Never automatically delete or follow the refused path.

This is a raw-capture boundary, not a claim that every hook or vault operation is
symlink-safe. Other hook-state, log, checkpoint and maintenance paths are separate;
in particular a symlinked `.secondbrain` can still affect generic hook state or
logging before/after a refused capture. No whole-hook no-outside-write claim is made.

Raw capture append also refuses a nonempty current daily JSONL file whose last
byte is not a newline, including a complete JSON record with no trailing newline.
It raises before retry acknowledgement or append and preserves every old byte;
it never silently truncates a torn tail or glues a new capture to it. Inspect and
repair the local file explicitly before retrying. Framed malformed older lines
retain the existing reader behavior (skipped), not a new whole-file validity claim.

### Automatic hook state and log paths

Generic hook-state locks, fallback reads, atomic saves, age pruning and operational
logs now use descriptor-relative state directories and refuse linked/nonregular
files, including hard-linked files. Log rotation validates the backup too. Unsafe
state is not automatically repaired or deleted. A refused log is silently skipped,
as before; hook command failures remain fail-open with empty output.

An existing unsafe state root is refused before automatic event context, recall
or index work, including anonymous events. This closes the reproduced redirected
state-root hook effects, not every possible vault escape. Configuration is still
read before this preflight; direct context/index/checkpoint/maintenance paths and
concurrent hostile directory replacement outside these anchored operations are
separate. No all-hook/all-operation filesystem safety guarantee is made.

Manual `sb captures prune` uses the capture root boundary and the append lock.
It validates every selected old file as a regular single-link file before any
deletions and unlinks relative to the opened directory. Unsafe roots or selected
aliases are refused with a nonzero CLI result; outside targets are never followed.
A missing capture directory stays an effect-free empty result. Retention remains
explicit and uses the existing filename/date cutoff; no automatic deletion is
added. This does not change checkpoint retention or promotion/decision writers,
and is not transactional deletion against arbitrary concurrent hostile writers.

Direct transcript checkpoint creation now acquires its safe state/lock before
creating or opening the checkpoint directory descriptor-relative. A linked state
parent raises `CheckpointError` without first creating an outside directory.
Existing checkpoint append/repair/fsync/verification behavior and opt-in gates
are unchanged; this is not a new durability or all-operation safety guarantee.

Startup active-note context preserves a source's explicit `stale_after` value
in both indexed and filesystem fallback paths. It labels this as freshness
metadata, not fact validity. The field does not change truth state, rank, or
eligibility and is not parsed into an expiry decision; past, future and custom
values are displayed as recorded. Missing values add no warning. Existing
context limits still apply, so a bounded pack is not an inventory of all notes.

Startup context rechecks the current bytes of the existing SQLite candidate set
(up to 12 paths, each at most 1 MiB) before using cached excerpts. Missing,
unsafe, oversized or invalid-UTF-8 selected sources are skipped. The selected
read uses directory-relative no-follow opens and requires a regular file.
Changed notes are rechecked for current project matching and explicit truth
state; superseded notes move to the warning section and deprecated/custom
states are not active context. Same-byte notes retain indexed metadata.
This does not repair the index or discover newly eligible notes that the stale
index did not select, and does not change search or per-turn recall. Filesystem
fallback discovery is unchanged. Each read is one local snapshot, not an atomic
multi-note or hostile-concurrent-writer guarantee; no edit time is fact validity.

Changed selected startup notes with an opening `---` metadata delimiter but no
complete closing delimiter are omitted, rather than treating unparsed metadata
as an active note's body. An ordinary note with no opening metadata block keeps
its existing plain-note behavior. This check applies to changed selected source
revalidation, not a general YAML validator or all indexed/fallback parsing.
