# secondbrain memory provider for Hermes Agent

Thin adapter over the common bridge in `<vault>/execution/harness.py`. All memory logic lives there.

Install (local, no network): `sb harness install hermes --apply`, then select it with
`memory.provider: secondbrain` (or `hermes memory setup`).

Vault location, first match wins: `$HERMES_HOME/secondbrain.json` `{"vault": "..."}`, `vault_path.txt`
next to this file, `SECOND_BRAIN_DIR`.

- startup: `system_prompt_block()` returns the memory protocol plus bounded vault context (non-primary agent contexts get nothing).
- recall: `prefetch(query)` returns curated-note hits only.
- capture: `sync_turn()` stages the turn as an unreviewed raw capture on a background thread; `on_session_end()` stages a marker. Nothing is promoted to memory automatically (`sb captures promote`).
- tools: `secondbrain_search`, `secondbrain_read`, `secondbrain_remember` (dedup-checked create, no force).

Capture is best-effort and single-flight: if a previous write is still running, the next turn is skipped and a fixed diagnostic goes to `.secondbrain/hook.log`. The chat does not wait for that worker, and no worker backlog is created. Session end and shutdown wait up to 5 s. A worker still running then may finish later, or be lost at process exit; no end marker is written before it finishes. This is not a durable queue.

Status: contract-tested against the published MemoryProvider ABC. Not verified in an installed Hermes.
