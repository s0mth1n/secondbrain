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

Capture is best-effort: a background turn still running 5 s after shutdown is dropped.

Status: contract-tested against the published MemoryProvider ABC. Not verified in an installed Hermes.
