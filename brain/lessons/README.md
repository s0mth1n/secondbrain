# Lessons — Failures, Gotchas & Hard-Won Wisdom

## What Belongs Here
- **Failed approaches**: What didn't work and *why*
- **Gotchas**: Non-obvious behavior, edge cases, version-specific bugs
- **Recovery procedures**: How to fix when things break
- **Performance traps**: Anti-patterns that caused slowdowns
- **Security near-misses**: Misconfigurations caught before exploit
- **Process failures**: Communication gaps, review misses, deployment issues

## What Does NOT Belong Here
- Successful patterns (those go in `notes/` or `skills/`)
- Speculative warnings without evidence
- Generic advice not tied to personal experience
- Blame — focus on systemic causes

## File Naming
```
YYYY-MM-DD-slug.md            # Date-based — lessons are time-bound
topic-slug.md                 # Topic-based for recurring patterns
```

## Template
```markdown
# Lesson: [Short Title]

**Date**: YYYY-MM-DD
**Context**: [What were we doing?]
**What Happened**: [Factual description of failure/issue]
**Root Cause**: [Why it happened — be specific]
**Impact**: [Time lost, data affected, user impact]
**Fix / Workaround**: [How we resolved it]
**Prevention**: [How to avoid recurrence]
**Related**: [[brain/decisions/...]], [[skills/...]], [[directives/...]]
```

## Examples
| Appropriate | Inappropriate |
|-------------|---------------|
| `2025-01-20-nixos-secure-boot-grub-failure.md` | `always-test-before-deploy.md` (generic) |
| `go-module-proxy-timeout-ci.md` | `ci-sometimes-flaky.md` (too vague) |
| `pipe-cd-headlamp-plugin-hot-reload-bug.md` | `react-hooks-are-tricky.md` |

## Maintenance
- **High priority** — read before similar work
- Link to decisions that address the lesson
- Convert prevention steps into `directives/` checklists
- Review quarterly: are preventions working?