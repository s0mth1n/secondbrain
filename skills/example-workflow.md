# Skill: Example Workflow

## Trigger
Use this workflow when onboarding a new software component or running automated releases.

## Steps
1. **Pre-flight Check**: Run test suites (`sb validate`, `pytest`, `cargo test`).
2. **Memory Lookup**: Run `sb search "<topic>"` to review prior decisions and gotchas.
3. **Execution**: Make surgical changes matching surrounding idioms.
4. **Capture**: If an architectural decision or non-obvious bug was resolved, capture it via `sb note <decision|lesson> <slug>`.
5. **Relay Update**: Stamp baton via `sb relay stamp --agent <name> --summary "..."`.
