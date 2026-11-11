# Harness privacy and backpressure review, 2026-11-11

## Findings and changes

The capture opt-out must cover every persisted copy of a turn, not just the raw-capture JSONL file. On the earlier bridge, `SB_CAPTURE=0` still wrote the last prompt into hook state. Pattern redaction cannot protect arbitrary private text. The bridge now stores no prompt fallback when capture is off, and clears the active session's older fallback on its next event. Existing captures and inactive state are not erased by this switch.

Hook state previously used ordinary `open(..., "w")`, so its permissions depended on umask. It now uses an exclusive 0600 temporary file and atomic replacement. Replacement also repairs the active file's permissions. This does not encrypt state or change permissions on untouched historical files.

Hermes requires non-blocking `sync_turn`, but its current documentation example joins the previous thread for up to five seconds. The earlier adapter followed that example, blocking a later callback and potentially leaving multiple workers if a write exceeded that wait. The adapter now uses one guarded worker slot: while busy, a later capture is skipped with a fixed diagnostic, not queued or waited on. This trades best-effort capture completeness for bounded work and prompt responsiveness. It is not durable delivery. Session end skips its marker if the turn is still running after the bounded drain wait; shutdown cannot cancel a running daemon.

## Global-switch follow-up

A focused review found that checking the global switch only in the command-hook dispatcher left direct Hermes calls active. The common context/recall/capture functions now honor `hooks: false` themselves. The Hermes adapter also rechecks the switch before each entry, including cached context and tool schemas/execution. Previously advertised remember tools cannot write while disabled. Tests cover environment and JSON-config switches with byte-for-byte vault snapshots. In-flight I/O cannot be retroactively cancelled; explicit MCP tools and manual standalone CLI/store operations are independent of the automatic hook/Hermes-provider switch. It is not a universal memory kill switch.

## Validation

Regression tests cover:

- Environment and JSON-config capture opt-out, scanning generated files as bytes for an arbitrary private phrase, including prompt and assistant input.
- Disabling capture for an already-seen prompt clears the old fallback without requiring a different hash.
- Mode 0600 under umask 000, replacement of a historical 0644 file, no leftover temporary state file.
- A blocked capture does not delay the next callback or create a second worker; the next capture succeeds after the first finishes.
- Eight simultaneous callbacks share the single worker slot.
- A timed-out worker does not get an earlier session-end marker; timeout diagnostics contain no turn text.

The new assertions fail on the prior implementation. Run `python3 -m pytest -q` for the full local suite. The optional `HERMES_MEMORY_PROVIDER_PY` and `SB_AG_PLUGIN_SCHEMA` checks still validate interfaces/schema only. They do not test an installed harness or a phone.

## Source evidence and disagreements

Checked on 2026-11-11:

- Hermes provider developer contract: https://hermes-agent.nousresearch.com/docs/developer-guide/memory-provider-plugin . Its threading section says `sync_turn` MUST be non-blocking and requires `spawn_context_thread` for profile/secret context propagation. Its own sample nevertheless calls `join(timeout=5.0)`. The adapter keeps context-aware spawning and follows the non-blocking requirement rather than the sample's blocking behavior.
- Hermes actual base class/helper: https://github.com/NousResearch/hermes-agent/blob/main/agent/memory_provider.py . Optional tests load the actual class; this is not a complete host/runtime test.
- Hermes memory-provider user guide: https://hermes-agent.nousresearch.com/docs/user-guide/features/memory-providers . Provider input scrubbing is best effort and cannot recognise arbitrary passwords; the adapter cannot treat upstream scrubbing as a replacement for its own opt-out.
- Hermes built-in memory guide: https://hermes-agent.nousresearch.com/docs/user-guide/features/memory . Sharing a Hermes home across multiple processes is discouraged; shared knowledge should use an external provider. No built-in memory files are modified by these changes.
- Codex hook payload source: https://github.com/openai/codex/blob/main/codex-rs/hooks/src/schema.rs . Session start is prompt-blind; prompt submission has prompt and turn identity. Startup context and per-prompt recall remain separate.
- Codex hook documentation: https://learn.chatgpt.com/docs/hooks . Concurrent hooks and distinct lifecycle events make synchronization and turn identity relevant; no installed-host compatibility claim follows from a payload contract test.
- Community issue, not an authoritative contract: https://github.com/openai/codex/issues/22337 . Reports the prompt-blind startup limitation and need for memory hooks to manage first-prompt state. No feature change is assumed from an issue request.

## Next review questions

1. Does state identity remain isolated when session IDs contain punctuation, share long prefixes, are missing, or collide across harnesses? Can overlapping turn hooks attach the wrong prompt to a reply?
2. Does `captures discard` remove private content, or only hide it from the list? What should remain readable/promotable after discard?
3. Can a reproducible retrieval evaluation show useful relevant recall and abstention on unrelated prompts, without using real personal conversations or claiming a model will obey recalled context?

Actual installed Codex/Hermes behavior remains unverified. Antigravity remains experimental because its hook-output documentation conflicts. No device installation or remote service setup is part of this review.
