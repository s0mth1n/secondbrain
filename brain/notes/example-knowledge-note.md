---
type: Concept
title: "Example Technical Knowledge Note"
generated:
  by: agent
  at: 2026-01-01T00:00:00Z
verified:
  - by: user
    at: 2026-01-01T00:00:00Z
stale_after: 2028-01-01T00:00:00Z
wiki_key: example-knowledge-note
truth_state: current
links:
  - target: brain/decisions/2026-01-01-example-architecture-decision.md
    rel: related_to
    source_id: seed-template
    valid_from: 2026-01-01
    confidence: 0.90
tags:
  - note
  - architecture
  - concept
---

# Example Technical Knowledge Note

## Overview
A persistent second brain functions as an external, model-independent memory store for both human engineers and AI coding agents.

## Core Architectural Layers
1. **Procedural Memory (<2k tokens)**: Operational manuals (`AGENTS.md`), directives (`directives/`), and personal context (`context/`). Loaded at session startup.
2. **Working Memory (Session-scoped)**: Current relay state (`relay/STATE.md`), scratchpads, and active batons.
3. **Institutional Memory (On-demand)**: Curated architectural decisions, lessons, and references in `brain/`, retrieved via SQLite FTS5 BM25 search.

## Related Knowledge
- Decision: [[2026-01-01-example-architecture-decision]]
- Reference: [[example-reference-doc]]
- Experiment: [[2026-01-01-example-experiment-idea]]
