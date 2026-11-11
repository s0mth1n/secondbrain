# State isolation and safe config, 2026-11-11

## Reproduced failures

Session filenames used punctuation replacement plus an 80-character prefix, without a harness namespace. `project/a` and `project_a`, two long IDs sharing a prefix, two clients with the same ID, and anonymous events all shared state. A Stop event could therefore capture another conversation's private prompt. This was local raw-capture contamination, not curated-note recall.

Codex's prompt and Stop payloads both carry `turn_id`, but the bridge discarded it. Two interleaved turns of one session paired the first reply with the second prompt. The fix preserves that identity and uses only an exact matching turn fallback.

Malformed config, unknown/mistyped options and string booleans were silently ignored. A user trying `"capture": "false"` could unknowingly keep capture enabled. Strict validation now disables integration on invalid config and exposes a value-free error through status. The absent-file default remains unchanged.

## Design and tests

- Full harness/session identity hashes, not lossy filenames. Old ambiguous state is not reused.
- Anonymous events never share state. Only explicitly co-present prompt/reply text may be paired.
- Eight bounded recent turn fallbacks in each session file, not an unbounded new file per turn. Unknown/evicted identities produce reply-only captures, never a guessed pairing.
- A local file lock covers state read-modify-write, not search/context subprocesses. Six competing prompt processes with deliberately delayed writes retain all six distinct turn fallbacks.
- Capture opt-out clears text from every recent turn entry in the active session while preserving non-content dedup hashes.
- Tests cover punctuation/long-prefix/cross-harness/missing-ID collisions, interleaved turns, unknown/missing turn IDs, bounded turn history, legacy state exclusion, per-turn recall dedup, strict config types, duplicate keys, unknown options, negative values, unreadable/oversized files, case-insensitive env opt-out, explicit CLI status errors and no invalid-value echo.

These tests are synthetic behavioral checks, not an installed client test, retrieval benchmark or evidence that a model uses recalled context. State files are atomic but not fsync/crash-durable. Without an upstream turn ID, overlapping turns remain ambiguous; the documented session fallback is for sequential hooks. Old raw captures/state are not erased by upgrading.

## Source contracts

- https://github.com/openai/codex/blob/main/codex-rs/hooks/src/schema.rs : `UserPromptSubmitCommandInput` and `StopCommandInput` both provide `session_id` and `turn_id`.
- https://learn.chatgpt.com/docs/hooks : prompt and Stop field tables confirm `turn_id`; hooks may execute concurrently. The implementation does not assume serial arrival.
- https://hermes-agent.nousresearch.com/docs/developer-guide/memory-provider-plugin : a provider instance binds to its profile; no global rebinding should mix profiles. Hermes capture passes its bound session explicitly and does not use the command-hook fallback store.

## Remaining research

Next capability work should measure retrieval usefulness on synthetic durable facts, temporal changes, conflicts and abstention. Compare real implementations and licenses before selecting ideas, not feature names or unsupported benchmark claims. Capture discard/forgetting semantics also need an explicit distinction between hiding, deletion and removal of already-promoted notes. Installed-host E2E remains unverified; Antigravity remains experimental.
