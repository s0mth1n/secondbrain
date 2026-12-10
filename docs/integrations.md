# Common harness integration

One bridge, thin adapters. All behavior lives in `execution/harness.py`
(`sb hook`, `sb harness`, `sb captures`). An adapter only (1) turns its
harness's event payload into a canonical event and (2) prints the result in
that harness's output format. A new harness is a new payload mapping, not a
new memory system.

MCP (`sb mcp`) and the CLI stay as the portable fallback. They give the model
tools it may or may not call. Hooks run whether or not the model remembers to.

## Canonical events

| event | what the bridge does |
|---|---|
| `session_start` | returns bounded startup context: memory protocol, `context/user.md`, project context pack |
| `prompt` | returns up to 3 recall hits from curated notes, deduped per turn when a turn ID exists, otherwise per session |
| `turn_end` | stages the exchange as a raw capture |
| `session_end` | stages a closing marker |

## Trust model: captures are not memory

- Raw captures go to `.secondbrain/captures/*.jsonl`: local, gitignored, mode 0600, fields truncated to 4000 chars.
- Redaction is best-effort pattern matching (GitHub/OpenAI-style/AWS/Google/Slack token shapes, `Bearer ...`, PEM private keys, `password|secret|token|api_key = value` pairs). It does NOT guarantee a secret never reaches disk: a secret in an unrecognised format is stored as typed. Over-long input is cut at whitespace before redaction so a token is not split into an unmatched fragment. If that is not acceptable, set `SB_CAPTURE=0`.
- Growth is bounded by size caps (`max_capture_file_bytes` 5 MB per day, `max_captures_total_bytes` 50 MB). At a cap new captures are skipped and one line is written to `hook.log`.
- Retention is manual. `retention_days` (default 30) is only the default for an explicit `sb captures prune`. Nothing deletes captures automatically.
- `hook.log` records fixed messages and exception types only, never prompts, replies, note text or exception messages. It rotates at 200 KB (one `.1` file kept).
- They are not indexed, not searched, not recalled, not in `sb context`.
- `sb captures list|show` to review. `sb captures promote <id> <type> <slug>` is the only path into `brain/`, and it goes through `store.create_note` (lock, dedup, provenance `source=capture:<id>`). `sb captures discard <id>` and `sb captures prune` remove them.
- Nothing in the bridge runs `git`. Nothing writes under `brain/` on its own.
- Recalled and startup text is labelled reference data, not instructions.
- Kill switches: `SB_HOOKS=0`, `SB_CAPTURE=0`, `SB_RECALL=0`, or `.secondbrain/harness.json` (`hooks`, `capture`, `recall`, `context_max_tokens`, `recall_limit`, `retention_days`, ...).
- `SB_HOOKS=0` (or `hooks: false`) also gates direct core context/recall/capture calls and every Hermes memory entry point, including cached startup context, offered tools, and previously offered tool calls. New calls inject no protocol/context and write no state/captures/notes. This does not cancel an I/O operation that already began. Explicit MCP tools (`sb mcp`) and manual standalone CLI/store commands remain available, including search/capture/update. This is an automatic hook/Hermes-provider switch, not a universal vault-access lock or permission boundary. Disable the MCP connection in its client separately if no explicit memory tools should be callable.
- `SB_CAPTURE=0` (or `capture: false` in `harness.json`) also disables the on-disk prompt fallback. The next event, while hooks remain enabled, clears that session's old fallback, even when the prompt is unchanged. Recall can still use the prompt in memory; only its hash is kept for deduplication. This is not an erasure command: prior capture files and other sessions' old state are not deleted. `SB_HOOKS=0` does no state cleanup because it disables the bridge entirely.
- Hook-state files are atomically replaced with mode 0600, including files made by older versions with wider permissions. State in inactive sessions is not rewritten until they are used again.
- Hooks fail open: any error is logged to `.secondbrain/hook.log` and the harness gets an empty result.

## Promotion single-use and interrupted attempts

Promotion and discard serialize on `.secondbrain/capture-lifecycle.lock` on
one machine. Two processes cannot promote the same capture to different notes.
Discard after promotion is refused, preserving the promotion evidence. Prior
promotions remain terminal even in legacy ledgers with a later discard row. A
previously discarded capture can still be explicitly reviewed and promoted once.
Raw captures remain in quarantine until ordinary explicit pruning; promotion
does not delete them. Manual promotion is still available with hooks/capture off.

Before creating a note, promotion writes a private, atomic 0600 receipt under
`.secondbrain/capture-promotions/`. Its filename is the SHA-256 of the capture
ID. It contains the capture ID, attempt time, type and slug, not transcript text.
A completed receipt also contains the created note path. Receipts are deliberately
retained, even when the capture decision append fails. Successful promotions
also keep the existing decision ledger and `source=capture:<id>` provenance.

Invalid type/slug and hard duplicate refusals leave no receipt, so a corrected
request can retry. An unexpected error or process exit may happen after a note
was committed. That leaves a `promoting` receipt and blocks both promotion and
discard until local review. A `promoted` receipt means note creation returned
success, even if the later decision-ledger append failed. Do not delete such a
receipt to make a retry work. These are atomic local writes, not an fsync-backed
transaction or a multi-machine guarantee.

To inspect an interrupted attempt from the vault root, set the real capture ID
and run this local command (nothing is sent anywhere):

```bash
CAPTURE_ID=the-id-from-the-error
python3 - "$CAPTURE_ID" <<'PY'
import hashlib, json, pathlib, sys
cid = sys.argv[1]
p = pathlib.Path('.secondbrain/capture-promotions') / (hashlib.sha256(cid.encode()).hexdigest() + '.json')
print(p)
print(json.dumps(json.loads(p.read_text()), indent=2))
PY
python3 execution/store.py log --limit 100
```

For recovery, first stop local promotion/writer processes. Inspect the receipt,
canonical notes matching its type/slug and time, and the revision log for
`source=capture:<id>`. Missing provenance alone does not prove no note was
written: the failure may have occurred between the note write and the log.
If a note exists, keep the receipt and use that note; do not promote again.
A completed receipt's `path` identifies it directly. If desired, repair a missing
ledger entry only after verifying the actual note path:

```bash
python3 - "$CAPTURE_ID" 'brain/notes/the-verified-note.md' <<'PY'
import sys
sys.path.insert(0, 'execution')
import harness
vault = harness.vault_root()
with harness._lock(vault, 'capture-lifecycle.lock'):
    harness._decide(vault, sys.argv[1], 'promoted', path=sys.argv[2])
PY
```

Only when inspection establishes that **no note was created** may the reviewer
remove that exact `promoting` receipt file printed above and retry promotion.
Do not clear claims wholesale, remove completed receipts, or treat an empty
revision log as permission to retry. There is no automatic recovery/erasure.

## Recall eligibility and explicit history

Automatic recall injects only current/active curated notes, not notes explicitly marked superseded or deprecated. Unrecognised/custom truth states are excluded from automatic/active-only search but remain available through explicit `all`. It labels `STALE` metadata, retains complete source paths, and stays within `recall_max_chars`; this is reference evidence, not a correctness or verification guarantee. Query normalization preserves Unicode words and up to 32 distinct content terms. It is lexical, not a semantic retriever or a proven answerability classifier.

Automatic recall also checks up to the first 12 selected candidates against
current source text (at most 1 MiB per file). It asks search for an opt-in SHA256
of the exact indexed text used for the excerpt. Opt-in fingerprint search keeps
candidate metadata and excerpt content in one SQLite read snapshot so a
concurrent upsert cannot combine old state with new text. Recall normalizes current source
newlines the same way, and omits changed, missing, unsafe or unreadable sources.
This is snapshot consistency, not fact verification. Fresh prose is not inserted
under an old lexical rank. A normal index refresh can make an edited note
eligible again; recall does not repair or mutate the index. Omitted candidates
are not refilled and newly eligible uncached notes may be missed. Oversized or
index-truncated notes are omitted when the full source cannot match the indexed
text. File reads are directory-relative no-follow, nonblocking and regular-file
only, with strict UTF-8. This does not harden explicit search or promise an
atomic multi-file or hostile-concurrent-writer snapshot. Explicit search output
is unchanged unless its internal `--source-fingerprint` JSON option is requested.

For historical evidence, use explicit `sb search "<topic>" --status all` or MCP/Hermes search with `status: "all"`; `superseded`/`deprecated` select those states alone. `active` excludes both inactive states. An explicit all-status search prioritizes lexical relevance across history; read the returned truth-state metadata. No dates or state transitions are inferred from the prompt. Details, source review and small-fixture results: [evidence retrieval research](research/2026-11-11-evidence-retrieval.md).

Explicit searches can opt into literal all-term matching: `sb search "Aster owner" --strict`, MCP `memory_search` with `strict: true`, or Hermes `secondbrain_search` with `strict: true`. This disables OR relaxation; every returned note, including graph neighbors, must match every supplied lexical query term. Use short keywords chosen for the task, not full conversational questions. Default search and automatic recall are unchanged. Matching is prefix-based over the existing index (including metadata and links), not entity identity, truth or semantic entailment. No all-term hit means only that the selected literal constraint found nothing. For comparisons whose evidence lives in separate notes, issue separate narrow searches and read each source rather than requiring all subjects in one note.

## Configuration safety and state identity

`harness.json` is optional: an absent file uses the defaults above. An existing invalid file disables the hook/provider integration, rather than silently enabling it. It must be a JSON object containing only the options in `execution/harness.py`'s `DEFAULTS`; booleans must be JSON `true`/`false`, not strings, and numeric options must be non-negative JSON integers. Unknown options, duplicate keys, unreadable files and files longer than 65536 characters are invalid. `sb harness status [--json]` reports effective switches and a fixed error reason, and exits 1 for invalid configuration. It never echoes invalid values. Fix/remove the invalid file to restore the intended settings. No state or captures are written while invalid.

The environment switches accept `0/false/off/no` case-insensitively. `1/true/on/yes` leaves the JSON/default choice unchanged, so an environment value cannot reenable a JSON opt-out. An unrecognised nonempty switch value also disables the integration and appears in status diagnostics.

Session state uses a SHA-256 filename derived from the full `(harness, session_id)` tuple. Punctuation replacement, long-prefix truncation and a shared anonymous bucket are not used. Events without a session ID can recall, and can capture text explicitly present in that same event, but never save or reuse a prompt fallback across events.

Codex supplies `turn_id` on prompt and Stop events. The bridge keeps up to eight bounded, redacted recent turn fallbacks per session, keyed by a hash of the exact turn ID. Interleaved turn replies only use their matching prompt. Missing, unknown or evicted turn identities yield no inferred prompt rather than another turn's prompt. With no turn ID, the sequential session fallback remains available; overlapping turns cannot be disambiguated without an upstream identity. The generic adapter accepts explicit `turn_id` or `turnId`; it does not guess a turn from an Antigravity invocation counter.

Read-modify-write of state is locked across local hook processes. Recall/context subprocesses run outside that lock. While hooks remain enabled, capture opt-out scrubs all recent turn fallbacks in the active session on its next event only. Dormant sessions retain their fallback until an enabled event rewrites them or the 14-day state prune runs at a later identified session start with hooks enabled. It is not immediate or complete erasure. Older unnamespaced state files are intentionally not reused, because their identities may have collided. They remain subject to the existing 14-day state cleanup at an identified session start with hooks enabled; this upgrade is not historical erasure. State is atomic, not crash-durable, and locking is still single-machine.

## Adapters

| harness | mechanism | automatic startup context | automatic recall | automatic capture |
|---|---|---|---|---|
| Codex | `hooks.json` command hooks | SessionStart | UserPromptSubmit | Stop (assistant text included); opt-in PreCompact transcript checkpoint |
| Antigravity (EXPERIMENTAL) | plugin (`plugin.json`, `hooks.json`, `mcp_config.json`, rules, skill) | SessionStart | PreInvocation (deduped per prompt) | Stop (user prompt only: payload has no assistant text) |
| Hermes | `MemoryProvider` directory plugin | `system_prompt_block` | `prefetch` | `sync_turn` (background thread), `on_session_end`, `on_pre_compress` (durable checkpoint) |
| Claude Code | `settings.json` command hooks | SessionStart | UserPromptSubmit | Stop (`last_assistant_message`), SessionEnd |
| anything else | pipe JSON to `sb hook --harness generic --event <canonical>` | yes if it has hooks | yes if it has hooks | yes if it has hooks |

Commands (all local; `install` is a dry run unless `--apply`):

```bash
sb harness status                    # client on PATH, adapter files present, loaded_in_client=unknown, tested vs verified
sb harness render codex --out DIR    # pure generation
sb harness install codex [--apply]   # merges ~/.codex/hooks.json (backup, idempotent); then trust it in /hooks
sb harness install antigravity --experimental [--apply]   # refused without --experimental ; ~/.gemini/config/plugins/secondbrain ; then agy plugin validate --strict
sb harness install hermes [--apply]        # $HERMES_HOME/plugins/secondbrain ; then memory.provider: secondbrain
sb harness install claude-code [--apply]   # merges ~/.claude/settings.json (backup, idempotent); then review the hooks in /hooks
```

`status` reports files and PATH only. Files on disk do not mean the client loaded, enabled or
trusted them (Codex needs a `/hooks` trust review, Antigravity may need the plugin enabled, Hermes
needs `memory.provider` set), so `loaded_in_client` is always `unknown` and
`verified_in_installed_client` is always `false`.

Hermes/Antigravity `install --apply` renders a complete private sibling staging
folder before replacing the active plugin. A target-local lock serializes
cooperating installers, and each replacement retains a distinct
`secondbrain.bak-<unique>` copy. Rendering failure leaves the old plugin active;
a publication rename failure attempts to restore it. If rollback also fails,
the error names the retained recovery copy instead of claiming success. First
install failure leaves no partial active plugin. A symlink/non-directory active
plugin or symlinked lock is refused. Target ancestor symlinks retain normal
filesystem meaning; this is not a sandbox against hostile concurrent ancestor
replacement. The publication uses two renames, not an atomic exchange: process
death between them can leave only the retained backup, requiring manual
recovery. No power-loss/fsync guarantee or installed-client activation follows.
Codex's separate JSON merge installer is unchanged. Dry runs create nothing.


A harness with command hooks but no adapter: map its payload fields with
`sb hook --harness generic --event prompt --format text` (stdin JSON; keys
`session_id|sessionId|conversationId`, `cwd|workspacePaths[0]`,
`prompt|lastUserInput`, `last_assistant_message|assistant_message` are understood).

`integrations/skills/secondbrain-memory/SKILL.md` is the same protocol as an
Agent Skill (SKILL.md), the one format several harnesses load. It is bundled in
the Antigravity plugin; installing it elsewhere is up to that harness's skill
loader and is untested here.

## Sources the adapters follow

- Codex hooks: https://developers.openai.com/codex/hooks ; output schemas in https://github.com/openai/codex/tree/main/codex-rs/hooks/schema/generated
- Antigravity: https://antigravity.google/docs/plugins/ , https://antigravity.google/docs/build-plugins/ , https://antigravity.google/docs/hooks/
- Hermes: https://hermes-agent.nousresearch.com/docs/developer-guide/memory-provider-plugin and the ABC in https://github.com/NousResearch/hermes-agent/blob/main/agent/memory_provider.py
- Claude Code: https://code.claude.com/docs/en/hooks and https://code.claude.com/docs/en/hooks-guide. SessionStart and UserPromptSubmit inject text only through `hookSpecificOutput.additionalContext` (a top-level key is silently ignored); Stop input carries `last_assistant_message`, which those docs say to read instead of `transcript_path` because the transcript can lag the turn.

## Tested vs not tested

Tested (`tests/test_harness.py`, contract level):
- payload normalization for Codex, Antigravity and generic payloads; Codex output keys against Codex's published output schemas.
- Antigravity plugin layout against the documented structure, and the generated hook scripts end to end.
- Claude Code adapter (`tests/test_claude_code_adapter.py`): SessionStart and UserPromptSubmit output carries `hookSpecificOutput.additionalContext` and no top-level `context` key; Stop emits no decision fields; Stop capture keeps the payload's `last_assistant_message` and a duplicate delivery does not duplicate the capture; the `settings.json` merge keeps unrelated settings and other hooks, backs up first, is a no-op on a second install and refuses invalid JSON.
- Hermes provider lifecycle against the real `MemoryProvider` ABC (set `HERMES_MEMORY_PROVIDER_PY`) and a stand-in ABC.
- capture redaction, idempotency, 0600 mode, isolation from search/recall/context, promote/discard/prune, kill switches, fail-open, 6 concurrent hook processes, installer dry-run/merge/backup/idempotency.
- transcript checkpoints (`tests/test_pre_compress_checkpoint.py`): opt-in default-off, position-keyed archive content/order/repeats, retry/overlap/divergence idempotency, torn-tail repair and post-write verification, redaction, per-session isolation, symlink refusal, dir/file modes, size-cap and kill-switch failure (raises, never silently skips), prune and status coverage, Hermes provider conditional v2 advertisement, missing-session rejection, parent_session_id provenance, subagent-fork checkpointing.
- Codex PreCompact checkpoints (`tests/test_codex_precompact_checkpoint.py`): rollout parser selection of direct user/assistant evidence and exclusion of compaction summaries, retained context, reasoning, tool payloads and harness context fragments; path-safety and session-identity refusals; torn-tail, mid-file decode error, byte/text caps and unknown-item handling with truthful `complete` status; hook end-to-end archive with evidence metadata, opt-in-off no-op, fail-open on parser failure, retry/growth/divergence, subagent keying and rendered hook entries.

Also tested: capture boundaries (secret split at the truncation point, 1.6 MB input, size caps), `hook.log` content and rotation, no automatic deletion, background capture lifecycle in the Hermes provider (non-blocking `sync_turn`, drain on `on_session_end`/`shutdown`, failing capture never raises), `status` semantics, Antigravity opt-in gate, and `plugin.json` against Google's published schema (set `SB_AG_PLUGIN_SCHEMA`; hook output has no published schema).

NOT verified: behavior inside an installed Codex, Antigravity, Claude Code or Hermes client, on a phone, or `agy plugin validate --strict`
(the `agy` binary was not available). Open points:
- Antigravity is EXPERIMENTAL. Google publishes a schema for `plugin.json` only; hook output shapes are not schema-published and the docs show two `SessionStart` shapes (`systemMessage` object on /docs/hooks/, `userMessage` string on /docs/build-plugins/). Default `--format antigravity` uses the first; `antigravity-user` emits the second (edit `scripts/session-start.sh`). The installer needs `--experimental`.
- Hermes pre-compress checkpoints (checkpoint API v2, verified against the published contract in `agent/memory_provider.py`, `agent/memory_manager.py`, `agent/conversation_compression.py`, `tools/delegate_tool.py` and `tests/agent/test_pre_compress_checkpoint_contract.py` at NousResearch/hermes-agent `main`, 2026-11-11) are OPT-IN and off by default: set `"checkpoint": true` in `.secondbrain/harness.json`. Only then does the provider advertise API v2 and `on_pre_compress` archive the host-normalized user/assistant evidence to `.secondbrain/transcript-checkpoints/` (dir 0700, files 0600, one per harness+session). Records are position-keyed: exact retries write nothing, a grown transcript appends only its tail, repeated messages keep order, a divergent (compacted/rewound) transcript starts a new segment. Appends are lock-serialized, fsynced to the local filesystem and re-parsed before returning; a crash before fsync can leave a torn tail that the next checkpoint truncates to the last complete record (never glues). Symlinked checkpoint dirs/files are refused; a missing session id raises rather than coalescing sessions (the delegate path can pass a null child session id), and `parent_session_id` is recorded on checkpoint markers when Hermes passes it. Durability is the local filesystem of one machine: raw-unreviewed evidence with best-effort redaction, not a curated note and not off-device backup. Retention is manual via `sb checkpoints list` / `sb checkpoints prune`; size caps raise instead of silently skipping. While the opt-in is off the provider advertises API v1 and archives nothing, so an armed `compression.checkpoint_required` gate fails closed with Hermes's own `BLOCKED_MISSING_PREREQUISITE`/capability error. Arming the gate is the operator's Hermes config choice; the provider never sets it. Subagent forks checkpoint through `on_pre_compress` because they get no `sync_turn`.
- Hermes capture is single-flight and best-effort. `sync_turn` never joins the previous capture worker: a new turn is skipped with a fixed, content-free log entry if it is still busy. Concurrent callbacks cannot spawn a backlog. Session end and shutdown wait at most 5 s for the active worker. If it is still running, the end marker is skipped to avoid writing it before the turn. A daemon can finish after this timeout, but process exit can lose the unfinished capture. This is not a durable queue.
- Codex PreCompact transcript checkpoints (verified against openai/codex `codex-rs` hook, rollout and context-fragment sources; PreCompact with `transcript_path` verified in tag `rust-v0.129.0` source, so Codex CLI >= 0.129.0) are OPT-IN and off by default: set `"checkpoint": true` in `.secondbrain/harness.json`. The PreCompact entry is rendered into `hooks.json` at install time (matcher `manual|auto`), so enabling this for the first time on an already-installed Codex setup requires one `sb harness install codex --apply` re-run plus a `/hooks` re-trust; after that the `checkpoint` toggle is read live and needs no reinstall. When on, the hook reads the payload-supplied `transcript_path` (a local rollout JSONL) read-only and archives only direct user/assistant message text through the same position-keyed checkpoint machinery as Hermes (retries no-op, growth appends, divergence starts a new segment, subagent threads keyed separately). Compaction summaries, retained context, reasoning, tool payloads, event messages and Codex context-fragment injections are excluded rather than laundered as direct evidence. Unsafe paths (non-absolute, symlink, outside the Codex sessions root), unknown or unsafe schema, a session-id mismatch against the rollout's `session_meta`, and oversized inputs refuse or mark the checkpoint incomplete rather than claiming full success: torn tails, mid-file decode errors and cap overflows archive a truthful prefix with `complete: false`. A null `transcript_path` (non-local thread stores) skips quietly with a diagnostic. The hook is fail-open: it never emits a blocking control effect, so a parser failure or refusal only logs and lets compaction proceed. When the same archived messages are re-observed with a different completeness/notes (a torn rollout tail later repaired, or a clean parse later torn), the archive appends an `evidence_status` observation instead of rewriting the acknowledged marker: markers are immutable history, the latest `evidence_status` is the current status of the same archived evidence, and an identical retry writes nothing. No E2E against a live Codex client was run; verified against sources and synthetic rollout fixtures only.
- Codex requires you to trust the hooks in `/hooks` before they run. Antigravity may require enabling the plugin.
- Claude Code is contract-tested only. `install --apply` merges into `~/.claude/settings.json` and leaves every other setting and hook group alone, so a project `.claude/settings.json` can add its own hooks beside it. Only SessionStart and UserPromptSubmit emit injected text; every other event emits `{}`, so the bridge never returns a `decision` and cannot block a tool call or a stop.
- Hooks improve recall; they do not guarantee the model uses what was injected.
- The Stop hook in Antigravity cannot capture the assistant reply.
- Locking is single machine, as before.

## Legacy behavior this integration does not change

- `install.sh` still installs a git pre-commit hook and can overwrite an existing one. The harness bridge never touches git hooks.
- The older inbox flow can auto-commit raw notes. Harness captures never commit: they stay as local, unreviewed files under `.secondbrain/` until an explicit `sb captures promote`.
- Per-session hook state keeps a hash and, only while capture is enabled, a bounded, redacted copy of the last prompt (never an unbounded raw prompt). With capture disabled no prompt text is saved to state.
- `update` now rejects an empty `expected_revision` (CLI, MCP and API) instead of skipping the revision check.
- `execution/agy-proxy.py` predates this work and is not part of the integration or any install step.

Checkpoint file handling currently requires POSIX `fcntl`, `O_NOFOLLOW` and directory file descriptors; it is not a Windows-support claim. The archive is opt-in and no host gate is enabled by this integration.


### Explicit reviewed proposals in Hermes v0.2.0

The native provider now shares the CLI/MCP assertion operations under
`secondbrain_assertion_*`, not just ordinary search/read/remember. Its rendered
package contains the same `secondbrain-memory` skill used by the Antigravity
bundle, with an explicit selected-note proposal trigger and separate exact
user review before put. Rendering does not update an already copied plugin or
prove that Hermes loaded the skill. No installation/config change is performed
by this source update. See [assertions.md](assertions.md) and the provider README
for error/gate/actor and review limits. Synthetic adapter tests exercise the
route, not installed-host E2E or automatic extraction quality.


### Explicit selected capture review (synthetic contract tested)

`capture_review_read` / `capture_review_promote` in MCP and native Hermes
`secondbrain_capture_review_read` / `secondbrain_capture_review_promote` share
`execution/capture_review.py`. CLI is `sb capture-review --vault VAULT
read|promote --json-input -`. The packaged memory skill explains exact separate
conversation approval; the server does not authenticate that approval.

Read returns one selected retained turn, canonical-JSON SHA256 digest and
pending/discarded/promoted/ambiguous-claim state. It creates no file/lock/index.
Lookup must scan local daily JSONL files because the existing format has no ID
index; bounded at 50MB total/64KiB per record, no raw enumeration API, only the
selected content returned. Malformed/duplicate/unsafe/oversize state fails
closed. Raw bytes/transcript completeness/authorship/secret freedom are NOT
certified. Only pending turns qualify for the new promotion route.

Reviewed promotion requires full nonempty body/title/type/slug/digest. Digest
and decision recheck are serialized by the existing capture-lifecycle lock;
canonical store dedup/write lock/provenance, one-use receipt and ambiguous
failure behavior are reused. Metadata title is constrained because legacy
scaffold does not escape quoted YAML. No Git commit or automatic assertion is
created. Existing manual capture promotion compatibility is unchanged: only
calls supplying the new optional expected_capture_digest use stricter reads
and pending-only decision validation. Discarded raw records are still
reconsiderable through the old manual route, not through this bridge. There
is no new request-ID retry protocol: receipt/claim inspection is required after
lost replies and unexpected failures. Local malicious filesystem races are not
an authentication/tamperproof boundary.

New native tools obey hooks disable on discovery/every call; mutation is hidden
and refused outside primary agent_context. MCP has no host-context callback.
New MCP promotion requires explicit SB_AGENT_CONTEXT=primary at process launch.
Missing/empty/unknown/subagent/cron/flush values hide and refuse promotion; read
remains available. This is a new-route-only opt-in; legacy writes are unchanged.
Native optional agent_context still follows the separate owning Hermes API.
Only explicit primary enables this MCP mutation; JSON arguments cannot upgrade
context. MCP new calls obey hooks disable at dispatch (tools remain catalogued).
These context controls are not proof that a host labeled itself honestly and
do not redesign existing MCP/legacy write tools. No live install or real
capture access is included. Re-render native plugin to load the new tools.


MCP launch migration (no live configuration is changed by this source):

```sh
# Opt in only when this server is exclusively a primary host context.
SB_AGENT_CONTEXT=primary /path/to/secondbrain/execution/sb mcp
```

For JSON MCP configuration, add `"env": {"SB_AGENT_CONTEXT": "primary"}` to that
specific primary server's existing command entry. Do not add it to a common
server inherited by subagents. Without the explicit env, selected capture read
still works and new capture promotion is unavailable. Operator declaration is
not authenticated user approval. Native Hermes context defaults are separate.


### Capture local-loss metadata and ID transition

New captures retain optional `capture_limits` version 1 metadata, not more source
text. Top-level `field_max_chars` records the configured limit. For each role
(`prompt`, `assistant`), `input_chars`, `safe_head_chars`, `redacted_chars` and
`retained_chars` count Python decoded-Unicode characters at the capture API
input, after the pre-redaction safe-head cut, after redaction, and in the stored
field. `head_truncated` and `field_truncated` flag those two local cuts separately;
`redaction_changed` says only that capture-time pattern replacement changed the
text. It is not a secret detector or a guarantee that no secrets remain. No
extra source, discarded-tail digest, pre-redaction content or recovery archive
is saved. Capture size caps include metadata overhead and can be reached
slightly earlier. Wholly empty retained turns still produce no capture.

Counts describe ONLY the string passed into capture(), which an adapter/parser
may already have shortened. False local-truncation flags do not establish full
conversation completeness, speaker identity, accepted recommendations or later
context. Even an apparently complete retained turn can lack earlier referents
or later reversals. Known loss is reason to qualify/clarify claims, not proof
that every supported claim is unusable. Legacy records have unknown local loss;
never infer metadata by detecting a literal `...[truncated]` substring. Review
validates count/flag types and consistency with retained fields, not authenticity
against manual rewrites. Metadata is covered by the canonical-JSON review
digest and therefore by the existing drift/promotion guard.

New v2 IDs are the first 12 hex characters of SHA256 over canonical JSON of a
fixed `secondbrain-capture-v2` domain, harness/session/kind, retained role texts
and stable loss metadata (not timestamp). They prevent equal retained prefixes
with different local-loss counts/flags from silently reusing another record's
metadata. They do NOT identify original complete input: equal retained fields
and equal counts can still collapse different discarded tails. Existing short
IDs are not an authentication boundary. Existing dedup window is unchanged.

No old record/ID/history is rewritten, backfilled or migrated. Replaying a
legacy input can stage one new v2 record, then repeat v2 capture dedups as
before. Old manual readers generally ignore extra JSON fields, but the old
f09 selected-review parser deliberately rejects unknown shapes. Update capture
and selected review together; old copied clients may refuse new records until
updated. Current review accepts exactly legacy fields or legacy fields plus
validated metadata; legacy local loss remains explicitly unknown. Native plugin
v0.2.3 includes the updated skill by deliberate re-render only, no live install.


### Hermes pre-initialize routing snapshot

An actual isolated Hermes run at public commit
`34ce08bb7728c359450fa599b9910deb0d083b1a` found b290 provider discovery/activation
successful but search/read calls returned `Unknown tool`. Its MemoryManager
registers names from get_tool_schemas BEFORE initialize(), so the previous
initialization-dependent global gate registered zero routes, then advertised
12 schemas later. A scripted final answer did not establish tool success.

Plugin v0.2.4 performs read-only pre-initialize schema discovery against the
active profile. No session/vault execution authority or filesystem write follows
from discovery. Actual calls before initialization refuse; after initialization
current global hooks gating and nonprimary mutation hiding/refusal still apply.
The host registration snapshot contains all names before agent_context is known;
this is not permission for nonprimary writes. If hooks are disabled at initial
registration, enabling later requires host restart to rebuild routes. No host
source modification, change to stored notes or semantic guidance candidate is
included. Actual local scripted-model protocol checks demonstrate application
routing and turn sync, not model decision quality or user-device installation.


The routing fix intentionally tightens legacy native `secondbrain_remember`:
it writes a canonical searchable note, not a quarantined capture, so it is now
hidden and refused in every explicitly nonprimary/null/unknown agent_context.
Pre-init registered names and stale offered tools cannot bypass the dispatch
gate. Primary create/dedup behavior is unchanged. This closes a legacy gap that
the prior automatic sync-only tests did not cover; do not claim earlier versions
blocked all nonprimary mutations. MCP and manual CLI behavior is unchanged.
