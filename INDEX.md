# Second Brain — Index

> **For agents**: Run `sb search "<topic>"` -> `sb context <project> --agent <name>`. Do not load the entire vault into working context.  
> **Quick search**: `sb search "query" --limit 5`

---

## Orientation

This repository is a local-first, model-independent persistent memory vault for human developers and AI coding agents.

### Directory Guide
| Information Needed | Location |
|---|---|
| Identity and background | [`context/user.md`](context/user.md) |
| Active and archived projects | [`context/projects.md`](context/projects.md) |
| Tech stack and system paths | [`context/tech-stack.md`](context/tech-stack.md) |
| Working preferences and coding style | [`context/preferences.md`](context/preferences.md) |
| Focused project context pack | `sb context <project> --agent <name>` (or `sb capsule <project>`) |
| Multi-agent status & batons | `sb status` |
| Decision genealogy | `sb lineage <slug>` |

---

## Active Projects

| Project | Status | Capsule | Summary |
|---|---|---|---|
| Example Project | Active | [`context/projects/example-project.yaml`](context/projects/example-project.yaml) | Demonstration repository for second brain integration |

---

## Architectural Decisions

Durable architecture and implementation choices. Review before making structural changes.

| Date | Decision | Scope | Context |
|---|---|---|---|
| 2026-01-01 | [[2026-01-01-example-architecture-decision|Example Architecture Decision Record]] | Architecture | Open Knowledge Format (OKF v0.2) schema and storage model |

**Search**: `sb search "query" --type decision`

---

## Lessons Learned

Operational gotchas, debugging post-mortems, and retrospectives.

| Date | Lesson | Scope | Prevention |
|---|---|---|---|
| 2026-01-01 | [[2026-01-01-example-debugging-lesson|Example Debugging and Post-Mortem Lesson]] | Automation | Enforce safe pipefail headers and exit code verification |

**Search**: `sb search "query" --type lesson`

---

## Technical Knowledge

### Notes
Atomic technical notes covering architectures, deep dives, and concepts.

| Note | Scope | Topic |
|---|---|---|
| [[example-knowledge-note|Example Technical Knowledge Note]] | Core | Overview of tri-plane memory architecture |

### Skills
Reusable procedural workflows for specific technical tasks.

| Skill | Trigger |
|---|---|
| [`example-workflow`](skills/example-workflow.md) | Standard workflow for building and verifying components |

### References
Curated external references and distilled documentation.

| Reference | Scope | Key Details |
|---|---|---|
| [[example-reference-doc|Example Curated Reference Documentation]] | Specifications | Best practices for distilling external documentation |

**Search**: `sb search "query"`

---

## Ideas and Experiments

Backlog of proposed features, spikes, and technical explorations.

| Idea | Status | Scope | Purpose |
|---|---|---|---|
| [[2026-01-01-example-experiment-idea|Example Future Work and Experiment Proposal]] | Exploring | Core | Tree-sitter AST repomaps for token-efficient retrieval |

---

## Execution Tools

| Script | Purpose |
|---|---|
| [`sb`](execution/sb) | Unified CLI dispatcher for all second brain operations |
| [`search-fts.sh`](execution/search-fts.sh) | Tiered BM25 full-text search across all memory planes |
| [`context.py`](execution/context.py) | Bounded context generator for LLM prompt injection (<2.5k tokens) |
| [`ci-validate.sh`](execution/ci-validate.sh) | 8-point automated health and integrity validation suite |
| [`clean-vault.sh`](execution/clean-vault.sh) | Automated deduplication, ghost purge, and FTS auto-healing |
| [`suggest-links.py`](execution/suggest-links.py) | Latent semantic edge discovery and auto-wiring (`sb suggest`) |
| [`graph-stats.py`](execution/graph-stats.py) | Real-time knowledge graph topology telemetry (`sb stats`) |
| [`relay.sh`](execution/relay.sh) | Multi-agent baton passes, handoffs, and status dashboard |
| [`new-note.sh`](execution/new-note.sh) | Scaffolder for OKF v0.2 decisions, lessons, notes, and references |
| [`repomap.py`](execution/repomap.py) | Tree-sitter AST code skeleton generator for external projects |

Documentation for all helper scripts is in [`execution/README.md`](execution/README.md).
