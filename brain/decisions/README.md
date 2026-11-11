# Decisions — Architectural & Technical Choices

## What Belongs Here
- **Architecture choices**: Database selection, service boundaries, API design
- **Technology adoption**: New language, framework, tool with rationale
- **Trade-off decisions**: Performance vs. simplicity, build vs. buy
- **Process changes**: CI/CD redesign, branching strategy, review requirements
- **Security decisions**: Threat model updates, auth approach, secrets handling

## What Does NOT Belong Here
- Temporary preferences or "trying out" experiments
- Routine configuration tweaks
- Decisions already captured in project docs (link instead)
- Speculative ideas without commitment

## File Naming
```
YYYY-MM-DD-slug.md          # Date-based for time-sensitive decisions
topic-slug.md               # Topic-based for enduring decisions
```

## Template
```markdown
# Decision: [Short Title]

**Date**: YYYY-MM-DD
**Status**: Accepted / Superseded / Rejected
**Context**: [What problem were we solving?]
**Options Considered**:
1. [Option A] — [Pros/Cons]
2. [Option B] — [Pros/Cons]
**Decision**: [What was chosen]
**Rationale**: [Why this option]
**Consequences**: [Positive/negative impacts]
**Related**: [[brain/lessons/...]], [[skills/...]], [[context/tech-stack.md]]
```

## Examples
| Appropriate | Inappropriate |
|-------------|---------------|
| `2025-01-15-use-sqlite-for-local-cache.md` | `trying-out-new-editor.md` |
| `adopt-conventional-commits.md` | `changed-indent-size.md` |
| `2025-03-22-switch-to-podman.md` | `updated-golangci-lint-config.md` |

## Maintenance
- Mark superseded decisions with `Status: Superseded` and link to replacement
- Review annually — archive decisions no longer relevant
- Cross-link to lessons when a decision leads to unexpected outcomes