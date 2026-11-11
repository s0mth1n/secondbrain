# Multi-Agent Relay Protocol

The relay system enables decoupled asynchronous collaboration between different AI agents (e.g. Antigravity IDE, Hermes CLI, Claude, Cursor) and human developers.

## Commands
- `sb status`: Inspect active batons and pending handoffs across all agents.
- `sb relay stamp --agent <name> --summary "..."`: Update your active baton.
- `sb handoff --from <src> --to <target> --task "..."`: Hand off a pending task to another agent.
- `sb handoff --ack [--agent <name>]`: Acknowledge and resolve a pending handoff.
