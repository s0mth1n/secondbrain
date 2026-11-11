# Directive: Memory Writing & Documentation Guidelines

**Purpose**: Comprehensive reference for creating, structuring, and maintaining durable memory notes in the second brain.  
**When to Use**: When creating or updating notes in `brain/` (`decisions/`, `lessons/`, `notes/`, `references/`, `ideas/`), `skills/`, or `directives/`.

---

## Writing Conventions

| Convention | Example |
|------------|---------|
| **One topic per file** | `2026-08-28-go-error-wrapping.md` not `go-notes.md` |
| **Dated filenames for time-sensitive knowledge** | `2026-08-28-hermes-mcp-setup.md` |
| **Descriptive slugs** | `nirimod-architecture.md` not `stuff.md` |
| **Wikilinks for genuine relationships** | `[[2026-01-01-example-architecture-decision]]` |
| **Concise, dense format** | Tables, bullet points, code blocks > prose |
| **Label uncertainty** | `[unverified]`, `[assumption]`, `[hypothesis]` |

---

## Memory Quality Standard

**Specificity > vague summaries.**

- **Bad Example**: "The project has performance problems."
- **Good Example**: "API latency increased from 45ms to 320ms after enabling synchronous embedding generation on 2026-08-28. Bottleneck confirmed via `pprof` — embedding blocked the request path. Moving to async queue reduced p99 to 52ms."

A useful memory contains enough concrete facts, numbers, and commands that a future agent or human can act on it immediately.

---

## Source Material Handling

```text
raw/raw-export.json
      ↓ (extract durable insight)
brain/notes/extracted-insight.md  ← cites: Source: raw/raw-export.json
      ↓ (optional)
archive or delete raw file
```

**Never** repeatedly inject raw source files into agent context. Extract the insight once into a note, cite the raw source, and reference the durable note.

---

## What SHOULD Be Stored
- Important architectural decisions with rationale and alternatives
- Project-specific discoveries and constraints
- Lessons from failures (what happened, root cause, fix, prevention)
- Reusable solutions, patterns, and workflows
- Stable preferences and conventions

## What NOT to Store
- Raw conversation transcripts or chat logs
- Temporary debugging output and routine command dumps
- Information easily re-derived in 5 seconds
- Duplicate information
- Unverified claims
- Secrets, passwords, API keys, credentials

---

## Bidirectional Graph & Project Linking

- **No Island Notes**: Every note MUST contain a `## Related Knowledge` section with at least one contextual body `[[wikilink]]` linking it to related concepts, lessons, or its project capsule (`context/projects/<project>.md`).
- **Project Registration**: When authoring a note for a project, ensure the note is listed under `files:` in `context/projects/<project>.yaml` so `sb capsule <project>` bundles it for future sessions.

---

## Handling Conflicting Information

When you encounter conflicting memories:
1. **Preserve the historical record** — do not silently overwrite the old note.
2. **Identify dates** — which one is newer?
3. **Link both files** — explain the relationship.
4. **Create/update the current authoritative note** with `Status: Current`.
5. **Mark superseded notes** with `Status: Superseded` and link to the replacement.

---

## Templates by Category (OKF v0.2)

### 1. Decision (`brain/decisions/YYYY-MM-DD-slug.md`)
```markdown
---
type: DecisionRecord
title: "[Short Title]"
generated:
  by: agent/name
  at: 2026-08-30T14:30:00Z
verified:
  - by: human/lev
    at: 2026-08-30T15:00:00Z
stale_after: 2026-11-30T00:00:00Z
wiki_key: slug-name
truth_state: current
links:
  - target: /brain/lessons/...
    rel: related_to
---

# Decision: [Short Title]
**Context**: [What problem were we solving?]
**Decision**: [What was chosen]
**Reasoning**: [Why this option]
**Alternatives Considered**:
1. [Option A] — [Pros/Cons]
2. [Option B] — [Pros/Cons]
**Consequences**: [Positive/negative impacts]
```

### 2. Lesson (`brain/lessons/YYYY-MM-DD-slug.md`)
```markdown
---
type: LessonRecord
title: "[Short Title]"
generated:
  by: agent/name
  at: 2026-08-30T14:30:00Z
verified: []
stale_after: 2026-11-30T00:00:00Z
wiki_key: slug-name
truth_state: current
links:
  - target: /brain/decisions/...
    rel: informs
---

# Lesson: [Short Title]
**Context**: [What were we doing?]
**What Happened**: [Factual description]
**Root Cause**: [Why it happened — be specific]
**Impact**: [Time lost, data affected, user impact]
**Fix / Workaround**: [How we resolved it]
**Prevention**: [How to avoid recurrence]
```

### 3. Note (`brain/notes/topic-slug.md`)
```markdown
---
type: Concept
title: "[Topic Title]"
generated:
  by: agent/name
  at: 2026-08-30T14:30:00Z
verified: []
stale_after: 2026-11-30T00:00:00Z
wiki_key: slug-name
truth_state: current
links: []
---

# [Topic Title]
**Context**: [When/why this is useful]
**Content**: [Concrete facts, patterns, commands]
**Gotchas**: [Common pitfalls]
```

### 4. Reference (`brain/references/source-slug.md`)
```markdown
---
type: Reference
title: "[Resource Title]"
generated:
  by: agent/name
  at: 2026-08-30T14:30:00Z
verified: []
stale_after: 2026-11-30T00:00:00Z
wiki_key: slug-name
truth_state: current
links: []
---

# [Resource Title]
**Source**: [URL or citation]
**Type**: Spec / Doc / Article / Paper / Tool
**Relevance**: [Why this matters]
**Summary**: [2-5 bullet points — key takeaways]
```

### 5. Skill (`skills/topic-slug.md`)
```markdown
---
name: [skill-name]
description: "[one-line trigger and capability <=60 chars]"
version: "1.0.0"
---

# [Skill Name]

## Purpose
[High-signal technical purpose of this capability]

## When to Use
- [Trigger condition 1]
- [Trigger condition 2]

## Procedure
1. [Concrete command or step 1]
2. [Concrete command or step 2]

## Pitfalls
| Pitfall | Root Cause | Prevention |
|---|---|---|
| [Issue] | [Cause] | [Mitigation] |

## Verification
- [Verification command or exit code test]
```

### 6. Directive (`directives/workflow-slug.md`)
```markdown
# Directive: [Workflow Title]

**Purpose**: [Why this workflow exists]
**When to Use**: [Trigger conditions]
**Inputs**: [Required inputs]
**Steps**:
1. [First step]
2. [Second step]
   - [Substep if needed]
**Quality Gates**: [Verification criteria]
**Expected Output**: [What success looks like]
**Failure Handling**: [What to do if steps fail]
**Related**: [[brain/notes/...]], [[skills/...]], [[execution/...]]
```
