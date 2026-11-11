# Directives — Repeatable Workflows & SOPs

## Purpose
Directives are standard operating procedures (SOPs) and repeatable workflows that ensure consistency and reduce cognitive load.

## What Belongs Here
- **Setup workflows**: How to set up a dev environment for a project
- **Testing procedures**: How to run tests, benchmarks, or property-based tests
- **Deployment steps**: How to deploy a service, update infrastructure
- **Incident response**: Steps to diagnose and recover from common failures
- **Agent workflows**: How Hermes or Antigravity should approach certain tasks
- **Checklists**: Pre-merge, pre-release, or audit checklists

## Active Directives

| Directive | Purpose |
|-----------|---------|
| [`memory_writing.md`](memory_writing.md) | Note templates, schema guidelines, and conflict resolution |
| [`memory_maintenance.md`](memory_maintenance.md) | Periodic audit, stale note detection, and vault gardening |
| [`debugging.md`](debugging.md) | Systematic bug isolation, reproduction, and post-mortem workflow |
| [`research.md`](research.md) | Technical investigation, source evaluation, and synthesis |
| [`project_onboarding.md`](project_onboarding.md) | Step-by-step codebase ingestion and capsule setup |

---

## File Naming
```
workflow-slug.md              # Topic-based
YYYY-MM-DD-workflow-slug.md   # Date-based for time-specific procedures
```

## Template
```markdown
# Directive: [Workflow Title]

**Purpose**: [Why this workflow exists]
**When to Use**: [Trigger conditions]
**Prerequisites**: [What must be true/available]
**Steps**:
1. [First step]
2. [Second step]
   - [Substep if needed]
**Verification**: [How to confirm success]
**Gotchas**: [Common pitfalls]
**Related**: [[brain/notes/...]], [[skills/...]], [[execution/...]]
```

## Examples
| Appropriate | Inappropriate |
|-------------|---------------|
| `hermes-agent-setup-for-sebrain.md` | `how-to-use-computer.md` (too broad) |
| `pipe-cd-headlamp-plugin-dev-workflow.md` | `learn-react.md` |
| `nixos-flake-update-and-rebuild.md` | `update-system.md` (too vague) |

## Maintenance
- Test directives regularly — mark as `Deprecated` if no longer valid
- Promote repeated patterns from `notes/` or `skills/` when they become SOPs
- Link to `execution/` for automated parts of the workflow