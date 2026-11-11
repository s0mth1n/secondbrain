---
type: DecisionRecord
title: "Example Architecture Decision Record"
generated:
  by: agent
  at: 2026-01-01T00:00:00Z
verified:
  - by: user
    at: 2026-01-01T00:00:00Z
stale_after: 2028-01-01T00:00:00Z
wiki_key: 2026-01-01-example-architecture-decision
truth_state: current
links:
  - target: brain/notes/example-knowledge-note.md
    rel: related_to
    source_id: seed-template
    valid_from: 2026-01-01
    confidence: 0.90
tags:
  - decision
  - architecture
  - example
---

# Example Architecture Decision Record

## Context & Problem Statement
When designing modular multi-agent software systems, decisions must be captured persistently in a structured format so that AI agents and human contributors avoid regressing on agreed architecture.

## Decision Drivers
- Need for deterministic, model-agnostic memory
- Low token overhead during LLM context injection
- Machine-verifiable graph linkages

## Considered Options
1. Flat markdown files without frontmatter
2. Heavy database (PostgreSQL / Neo4j) requiring background daemons
3. Open Knowledge Format (OKF v0.2) on filesystem with SQLite FTS5 index (Chosen)

## Decision Outcome
Chosen option: **OKF v0.2 on filesystem with SQLite FTS5**. Plain markdown files committed to Git provide complete transparency and zero operational lock-in.

### Consequences
- **Positive**: Git-backed provenance, zero server daemon dependencies, sub-millisecond retrieval.
- **Negative**: Requires schema validation (`sb validate`) to prevent frontmatter drift.

## Links & References
- Related concept: [[example-knowledge-note]]
- Operational gotcha: [[2026-01-01-example-debugging-lesson]]
