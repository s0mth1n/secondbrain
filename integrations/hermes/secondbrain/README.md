# secondbrain memory provider for Hermes Agent

Thin adapter over the common bridge in `<vault>/execution/harness.py`. All memory logic lives there.

Install (local, no network): `sb harness install hermes --apply`, then select it with
`memory.provider: secondbrain` (or `hermes memory setup`).

Vault location, first match wins: `$HERMES_HOME/secondbrain.json` `{"vault": "..."}`, `vault_path.txt`
next to this file, `SECOND_BRAIN_DIR`.

- startup: `system_prompt_block()` returns the memory protocol plus bounded vault context (non-primary agent contexts get nothing).
- recall: `prefetch(query)` returns curated-note hits only.
- capture: `sync_turn()` stages the turn as an unreviewed raw capture on a background thread; `on_session_end()` stages a marker. Nothing is promoted to memory automatically (`sb captures promote`).
- pre-compress checkpoint (OPT-IN, default off): with `"checkpoint": true` in the vault's `.secondbrain/harness.json`, `on_pre_compress()` (checkpoint API v2) archives the host-normalized user/assistant evidence before any lossy compaction. While disabled the provider advertises API v1 and archives nothing, so an armed `compression.checkpoint_required` gate fails closed with Hermes's own clear error instead of trusting a provider that stores nothing. Arming the gate and enabling this opt-in are your own config choices; nothing here enables either.
- tools: `secondbrain_search`, `secondbrain_read`, `secondbrain_remember` (dedup-checked create, no force).

Checkpoints land in `.secondbrain/transcript-checkpoints/*.jsonl` (dir 0700, files 0600, one per harness+session): raw, unreviewed, gitignored, never indexed, searched, recalled or promoted automatically, with the same best-effort secret redaction as captures. Records are position-keyed: an exact retry writes nothing, a grown transcript appends only its new tail, repeated messages keep their order, and a divergent (compacted/rewound) transcript starts a new segment. Appends are lock-serialized, fsynced to the local filesystem and re-parsed for verification before `on_pre_compress` returns; a crash before fsync can leave a torn tail, which the next checkpoint truncates to the last complete record (never glues onto it). Any failure raises, so an armed gate keeps the uncompressed transcript. Symlinked checkpoint dirs/files are refused. Durability is the local filesystem of one machine - not off-device backup, not curated memory. Retention is manual: `sb checkpoints list` / `sb checkpoints prune` (nothing deletes automatically); hitting the size caps raises instead of silently skipping. Fork sessions archive under their own session id with `parent_session_id` recorded when Hermes passes it; a missing session id raises rather than coalescing sessions. Subagent forks checkpoint here because they get no `sync_turn`.

Capture is best-effort and single-flight: if a previous write is still running, the next turn is skipped and a fixed diagnostic goes to `.secondbrain/hook.log`. The chat does not wait for that worker, and no worker backlog is created. Session end and shutdown wait up to 5 s. A worker still running then may finish later, or be lost at process exit; no end marker is written before it finishes. This is not a durable queue.

Status: contract-tested against the published MemoryProvider ABC. Not verified in an installed Hermes.

Checkpoint file handling is POSIX-only: it uses `fcntl` locks, `O_NOFOLLOW` and directory file descriptors. Windows support and behavior inside an installed Hermes have not been verified. No host checkpoint gate or vault opt-in is enabled by installing this code.
