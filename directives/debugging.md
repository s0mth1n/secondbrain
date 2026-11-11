# Directive: Debugging

## Purpose
Systematically debug failures, bugs, and unexpected behavior without guessing.

## When to Use
- Test failures
- Runtime errors
- Performance regressions
- Unexpected behavior
- CI/CD failures

## Inputs
- Error message, stack trace, or symptom
- Steps to reproduce (if known)
- Environment context (OS, versions, config)

## Steps

### 1. Reproduce (10%)
- **Minimal reproduction** — strip to smallest case
- **Document exact steps** — commands, inputs, expected vs actual
- **Check if it's environmental** — clean build, fresh env, different machine

### 2. Observe (20%)
- **Read the error fully** — don't skim
- **Check logs** — application, system, container, kernel
- **Check recent changes** — `git log --oneline -20`, `git diff HEAD~5..HEAD`
- **Check dependencies** — versions, updates, breaking changes

### 3. Hypothesize (10%)
- List 3-5 specific hypotheses (not "it's broken")
- Rank by likelihood
- Each must be falsifiable

Example:
1. "NixOS kernel 7.2 broke the GPU driver" (check `dmesg`, `journalctl`)
2. "Go 1.23 changed cgo behavior" (check release notes, test with 1.22)
3. "Memory limit too low for embedding model" (check `cgroups`, `free -h`)

### 4. Test Hypotheses (50%)
**One at a time.** For each:
- Design a test that proves/disproves it
- Run the test
- Record result
- If confirmed → fix and verify
- If disproven → next hypothesis

**Tools:**
- `git bisect` for regressions
- `strace`/`ltrace` for syscalls
- `pprof`/`delve` for Go
- `perf` for system-level
- `nix-shell -p` for clean environments

### 5. Fix & Verify (10%)
- Implement minimal fix
- Run reproduction steps — must pass
- Run related tests — must pass
- Check for regressions

### 6. Document (5%)
Create `brain/lessons/YYYY-MM-DD-slug.md`:
- What happened
- Root cause
- Fix
- Prevention

## Quality Gates
- [ ] Reproduced in isolation
- [ ] Hypotheses written down before testing
- [ ] Each hypothesis tested individually
- [ ] Fix verified against original reproduction
- [ ] Lesson documented with dated filename
- [ ] Related decision updated if architecture changed

## Expected Output
- Fix (code/config change)
- Lesson in `brain/lessons/`
- Updated decision if applicable

## Failure Handling
- If no hypothesis works: expand search, check lower levels (kernel, hardware, network)
- If intermittent: add logging, increase observability, run in loop
- If time-critical: workaround first, root cause later (document both)

## Related
- [[directives/memory_maintenance.md]]
- [[brain/lessons/2026-01-01-example-debugging-lesson.md]]
- [[skills/example-workflow.md]]
- `execution/recent_memory.sh`