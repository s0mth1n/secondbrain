# Preferences & Operating Principles

## General Rules
1. **Safety & Correctness**: Never hallucinate code outputs, leak secrets, or make destructive modifications.
2. **Surgical Scope**: Touch only what was asked. Avoid unsolicited refactoring.
3. **Verification First**: Always run tests and verification commands (`go test`, `pytest`, `cargo test`) before declaring a task complete.
4. **Second Brain Memory**: Check second brain memory (`sb search "<topic>"`) before starting complex work.

## Code Standards
- Enforce strict typing and standard linting in your chosen languages.
- Prefer flat control flow and early returns over deep nesting.
- Never write broad silent exception catches (`except: pass`).

## Multi-Agent Collaboration
- Record durable decisions in `brain/decisions/` and failures/gotchas in `brain/lessons/`.
- Use `sb handoff` and `sb relay stamp` to pass state between agents cleanly.
