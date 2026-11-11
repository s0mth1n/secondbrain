---
type: LessonRecord
title: "Example Debugging and Post-Mortem Lesson"
generated:
  by: agent
  at: 2026-01-01T00:00:00Z
verified:
  - by: user
    at: 2026-01-01T00:00:00Z
stale_after: 2028-01-01T00:00:00Z
wiki_key: 2026-01-01-example-debugging-lesson
truth_state: current
links:
  - target: brain/decisions/2026-01-01-example-architecture-decision.md
    rel: informs
    source_id: seed-template
    valid_from: 2026-01-01
    confidence: 0.90
tags:
  - lesson
  - debugging
  - gotchas
---

# Example Debugging and Post-Mortem Lesson

## Problem
During multi-agent automated execution, scripts running unchecked bash commands masked non-zero exit codes when piping into `tail` or `grep`, leading the calling LLM to assume tasks succeeded when they silently failed.

## Root Cause
Bash pipes (`command | tail -n 20`) return the exit status of the *last* command in the pipeline by default. If `set -o pipefail` is missing, any failure in `command` is silently ignored.

## Solution & Prevention
1. **Always enforce safe shell headers**: `set -euo pipefail` at the start of all automation scripts.
2. **Never pipe tests into tail/head without pipefail**: Direct raw output to files or let the runner handle buffer limits.
3. **Automated validation**: Run `sb validate` before handing off baton state to verify all exit codes are clean.

## Related
- Related decision: [[2026-01-01-example-architecture-decision]]
- Reference: [[example-reference-doc]]
