# Codex PreCompact transcript checkpoint, 2026-11-11

## Findings and changes

Codex fires a `PreCompact` hook before every compaction path (manual `/compact`, auto compaction at the token budget, and the remote v2 path), with `session_id`, `turn_id`, `transcript_path`, `cwd`, `model` and `trigger` (`manual`|`auto`) on stdin. `transcript_path` points at the local rollout JSONL and is materialized and flushed before hook dispatch; it is null for non-local thread stores. The new `execution/codex_transcript.py` parser reads that rollout read-only and archives only direct user/assistant message text through the existing position-keyed checkpoint machinery (`checkpoint_transcript`), sharing the Hermes opt-in: off unless `"checkpoint": true` in `.secondbrain/harness.json`, default false. No blocking control effect is ever emitted; Codex hooks fail open, and a refusal or parser failure only logs and lets compaction proceed. No `checkpoint_required`-style gate is added.

The parser boundary is the point of the slice. Only `response_item` payloads of type `message` with role `user` or `assistant` are selected. Compaction summaries (`compacted`), retained context, reasoning, tool calls and outputs, `event_msg` records and Codex's own context-fragment injections (environment context, AGENTS.md, `<skill>`, `<hook_prompt`, `<external_` additional context, shell echoes, developer prefixes, legacy warnings) are excluded, using Codex's own marker matchers; `content_item_kinds` metadata classifies further when aligned. Summaries are never laundered as direct evidence. Truthfulness over completeness: torn tails, mid-file decode errors, and byte/text caps archive the verified prefix with `complete: false` and notes; unknown rollout item types are counted but not fatal.

Evidence status is append-only. The checkpoint digest covers the redacted message list, so re-observing the same archived messages with a different completeness/notes (a torn tail later repaired, or a clean file later torn) used to leave the first marker's status stale in both directions. The checkpoint machinery now appends an `evidence_status` observation record in that case: the acknowledged marker is never rewritten, message records are never duplicated, an exact same-status retry is byte-idempotent, and the observation counts against the same size caps with the same fsync-and-reparse verification. Only completeness and notes decide whether a re-observation differs; other metadata (counts, trigger) rides along on records. Marker evidence remains the historical first observation; the latest `evidence_status` (or the newest marker) is the current status of the same archived evidence, never a claim that earlier content was lost. Growth and divergence keep their existing segment semantics with fresh markers.

Safety and identity checks refuse rather than archive: non-absolute or null path, non-`rollout-*.jsonl` name, symlinked transcript, paths outside the Codex sessions root (`$CODEX_HOME/sessions` or `~/.codex/sessions`), `O_NOFOLLOW` open of a non-regular file, a first line that is not `session_meta`, a payload `session_id` outside the rollout's `{id, session_id, parent_thread_id}`, and a subagent `agent_id` that does not equal the rollout's own `session_meta.id`. Subagent threads checkpoint under a separate `session_id:agent_id` key. A null `transcript_path` skips quietly with a diagnostic.

The PreCompact entry (`matcher "manual|auto"`, timeout 60s) is rendered into `hooks.json` at install time like every other Codex hook, so first-time enablement on an already-installed setup needs one `sb harness install codex --apply` plus a `/hooks` re-trust. After that, the `checkpoint` toggle in `.secondbrain/harness.json` is read live on every event; toggling it needs no reinstall.

## Validation

`tests/test_codex_precompact_checkpoint.py` (20 tests) covers parser selection and exclusion of each excluded rollout type, context-fragment filtering, content-kind classification, torn final line, mid-file decode error, byte and text caps with truthful `complete` status, unknown-item counting, guardian-sourced records, every refusal class above, and end-to-end `sb hook` PreCompact runs: opt-in archives with evidence metadata (`trigger`, `agent_id`, completeness), off is a no-op, parser failure is fail-open, retry/growth/divergence follow checkpoint semantics, subagent keying, and rendered hook entries. `tests/test_harness.py` asserts the PreCompact entry in the rendered Codex hook set. Fixtures are synthetic rollouts only; no real transcripts were read and nothing was run inside an installed Codex client.

## Source evidence and disagreements

Checked on 2026-11-11 against openai/codex `codex-rs` at `main` (e58bf8f5233b) and tag `rust-v0.129.0`:

- Hook events and control effects: `hooks/src/events/compact.rs` and `hooks/schema`. PreCompact input is `additionalProperties: false` in the published schema. Non-zero exit, timeout and bad JSON mark the hook failed but compaction proceeds; only a synchronous `{"continue": false}` aborts, which this integration never emits.
- Firing sites: `core/src/compact.rs`, `core/src/compact_remote_v2.rs`, `core/src/compact_token_budget.rs` — PreCompact fires before all three compaction paths.
- Transcript path: `core/src/session/mod.rs` (`hook_transcript_path`) awaits rollout materialization and returns `None` for non-local thread stores.
- Rollout wire format: `history/src/lib.rs` (`RolloutItem`), `history/src/rollout_payload.rs` (wire tags), `protocol/src/models.rs` (`ResponseItem`/`ContentItem` serde), `protocol/src/protocol.rs` (`SessionMeta`: `id` is the thread, `session_id` the root thread, `parent_thread_id` the parent for forks).
- Context-fragment markers: `core/src/context/*`, `core/src/event_mapping.rs` (developer prefixes), `core/src/context/contextual_user_message.rs`, `context-fragments/src/fragment.rs` (`matches_marked_text`, start+end, case-insensitive), `ext/skills` fragments, `items.rs` hook-prompt XML.
- Version floor: `PreCompact` with `transcript_path` is present in tag `rust-v0.129.0` source (commit 2808a4deb181e5ca2b1293a1a5980938cb746861), so the feature floor is Codex CLI >= 0.129.0 as verified in tag code, not merely community claims.
- Hook documentation: https://developers.openai.com/codex/hooks .

No disagreement with upstream was adopted; where Codex distinguishes evidence kinds by wire tag, the parser keeps that distinction rather than inferring it.

## Next review questions

- Cold rollouts are `.zst`-compressed after the session; PreCompact fires in-session so the hook always sees plain JSONL, but any future post-hoc checkpoint reading would need the compressed reader.
- If Codex adds new rollout payload kinds, they count as unknown and stay archived-excluded; a periodic source re-check keeps the exclusion lists current.
- The 60s hook timeout bounds parser time on large rollouts; the 64 MiB / 100k-message / 32 MiB-text caps bound memory. Neither was tuned against a production transcript distribution.
