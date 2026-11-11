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
- tools (plugin v0.2.1): `secondbrain_search`, `secondbrain_read`, `secondbrain_remember` (dedup-checked create, no force), plus `secondbrain_assertion_subject`, `secondbrain_assertion_put`, `secondbrain_assertion_retract`, `secondbrain_assertion_get`, `secondbrain_assertion_validate`, `secondbrain_assertion_evidence`, `secondbrain_assertion_search`. Search is explicit all-term lexical discovery with visible retraction/source/time flags, not semantic inference or automatic recall. These reuse the same host-neutral schemas and explicit-vault dispatch as MCP, not a second assertion store. Actor defaults to `hermes`; explicit actor semantics match MCP.
- explicit selected-note proposal workflow: the rendered plugin includes `skills/secondbrain-memory/SKILL.md`. Primary startup context points to it when the user explicitly requests proposals. This is a packaged file reference, not proof of automatic Hermes skill discovery or actual model compliance. Proposal review and exact user approval before put are conversational requirements, not server-enforced approval. No automatic extraction, raw promotion or provider call is added. All native tool discovery/dispatch still obey the current global hooks-disable gate; the owning Hermes API requires skipping non-primary writes, so subject/put/retract are hidden and refused for subagent/cron/flush/unknown or explicit null contexts. Omitted agent_context keeps the existing primary default because the owning API makes it optional. Get/evidence/validate remain available under the global gate; get/validate may create the ordinary store lock but no canonical assertion event. This change does not redesign the legacy remember tool.

No live installation/update occurs by creating this source. Re-render/update the plugin deliberately to obtain v0.2.1; old copied plugins do not gain tools automatically. The bundled skill is included by rendering without claiming that an installed host loaded it.

Checkpoints land in `.secondbrain/transcript-checkpoints/*.jsonl` (dir 0700, files 0600, one per harness+session): raw, unreviewed, gitignored, never indexed, searched, recalled or promoted automatically, with the same best-effort secret redaction as captures. Records are position-keyed: an exact retry writes nothing, a grown transcript appends only its new tail, repeated messages keep their order, and a divergent (compacted/rewound) transcript starts a new segment. Appends are lock-serialized, fsynced to the local filesystem and re-parsed for verification before `on_pre_compress` returns; a crash before fsync can leave a torn tail, which the next checkpoint truncates to the last complete record (never glues onto it). Any failure raises, so an armed gate keeps the uncompressed transcript. Symlinked checkpoint dirs/files are refused. Durability is the local filesystem of one machine - not off-device backup, not curated memory. Retention is manual: `sb checkpoints list` / `sb checkpoints prune` (nothing deletes automatically); hitting the size caps raises instead of silently skipping. Fork sessions archive under their own session id with `parent_session_id` recorded when Hermes passes it; a missing session id raises rather than coalescing sessions. Subagent forks checkpoint here because they get no `sync_turn`.

Capture is best-effort and single-flight: if a previous write is still running, the next turn is skipped and a fixed diagnostic goes to `.secondbrain/hook.log`. The chat does not wait for that worker, and no worker backlog is created. Session end and shutdown wait up to 5 s. A worker still running then may finish later, or be lost at process exit; no end marker is written before it finishes. This is not a durable queue.

Status: contract-tested against the published MemoryProvider ABC. Not verified in an installed Hermes.

Checkpoint file handling is POSIX-only: it uses `fcntl` locks, `O_NOFOLLOW` and directory file descriptors. Windows support and behavior inside an installed Hermes have not been verified. No host checkpoint gate or vault opt-in is enabled by installing this code.

Plugin v0.2.2 adds explicit selected-capture review tools, not automatic raw
promotion. `secondbrain_capture_review_read` returns only one selected retained
turn and digest, with role/trust/completeness/redaction/decision caveats.
`secondbrain_capture_review_promote` requires exact approved body/title/type/slug
and digest, primary context, pending lifecycle state; it reuses canonical note
creation and one-use failure-recovery claims. It does not certify conversational
approval, perform extraction or call a provider. Re-render deliberately; old
copied plugins do not update themselves. See docs/integrations.md and packaged
skill for boundaries. Earlier no-raw-promotion statements describe the assertion
workflow, which still cannot use raw capture sources.


Plugin v0.2.3 bundles capture-loss review guidance. New local captures include
per-role clipping counts/flags and redaction_changed for input received by the
capture API, never a full-conversation or secret-freedom certificate. New v2 IDs
bind retained text plus stable counts, not discarded tails. Legacy reads retain
unknown local loss, no backfill. Update capture and selected-read code together;
old strict readers refuse new fields until updated. See docs/integrations.md.


Plugin v0.2.4 fixes actual Hermes registration order: MemoryManager snapshots
provider routing names before initialize(). Read-only schema discovery now
checks the active profile/vault hooks configuration and loads the tool contracts
without starting a session, writing files or enabling tool execution. All 12
routing names register before primary/nonprimary context is known. Actual calls
still refuse before initialization; post-initialize global hooks and nonprimary
mutation discovery/dispatch gates remain in force. Disabled registration has no
routes; reenable and restart the host to rebuild its snapshot. Re-render/restart
deliberately, no automatic live update. This is routing compatibility, not a
semantic memory-learning fix. The separate experimental guidance candidate is
not included.


The routing fix intentionally tightens legacy native `secondbrain_remember`:
it writes a canonical searchable note, not a quarantined capture, so it is now
hidden and refused in every explicitly nonprimary/null/unknown agent_context.
Pre-init registered names and stale offered tools cannot bypass the dispatch
gate. Primary create/dedup behavior is unchanged. This closes a legacy gap that
the prior automatic sync-only tests did not cover; do not claim earlier versions
blocked all nonprimary mutations. MCP and manual CLI behavior is unchanged.

### Startup context and conversation reset

Startup context is cached for a conversation, not refreshed every turn. An owning
Hermes `on_session_switch(..., reset=True)` marks a genuinely new conversation and
clears that cache. The next startup-block request rebuilds it from current vault
context. `reset=False` (resume, branch, compression and rewind) retains the static
block, even if the storage session ID changes. This follows the host lifecycle;
it is not live context refresh, and does not change per-turn recall or captures.
