# Harness Adapters: one memory vault, every agent

> Automatic startup context, recall and capture through harness hooks/plugins: see docs/integrations.md.

Second Brain exposes the vault over MCP (Model Context Protocol), so every
harness that speaks MCP reads and writes the SAME memory store instead of a
per-tool copy. The server is `execution/mcp_server.py`: stdio transport,
Python stdlib only, no network, no API keys.

Tools exposed: `memory_search`, `memory_read`, `memory_capture`,
`memory_update`, `memory_context`.

Writes are safe under concurrent harnesses: every supported writer -
the MCP tools and `sb capture`/`sb update` (`execution/store.py`), and the
legacy `sb note` / `sb learn` (`new-note.sh`) and direct
`write_concept.sh` paths - takes the same per-vault lock file
(`.secondbrain/write.lock`), so writers serialize instead of interleaving.
Updates are revision-checked (a stale revision returns a conflict with the
current revision instead of overwriting another harness's write), every
write records actor/source in a provenance log, and captures are refused
when a note with the same title or wiki_key already exists unless you pass
force. The new write path never commits to git; committing is your call.
`sb distill` is now a read-only source preview, not a write path. Its old
write/auto-commit behavior was removed; see [distillation.md](distillation.md).

LIMITS OF THE SAFETY CLAIM, read these:
- The lock coordinates processes on ONE machine only (it is a local file
  lock). It does nothing across machines.
- Git is NOT automatic multi-machine conflict safety: syncing the vault
  between machines can produce ordinary git conflicts that you must
  resolve yourself. The revision check only compares states visible on
  this machine.
- Direct edits with an editor bypass coordination by design; `git status`
  and `sb conflicts` are the way to notice what changed.
- Working-plane appends (`sb inbox` -> raw/inbox.md, relay batons) are
  ephemeral scratch space, not curated memory, and are outside the
  revision-check guarantee.

## Setup per harness

Paths below assume the vault lives at `~/secondbrain`; adjust to your
checkout. Each harness launches its own stdio server process; the write
lock keeps concurrent processes consistent on one machine. Git remains the
sync mechanism across machines - the lock does not coordinate over a
network.

### OpenAI Codex (CLI / IDE / desktop)

```bash
codex mcp add secondbrain -- ~/secondbrain/execution/sb mcp
```

Persisted in `~/.codex/config.toml` under `[mcp_servers]`, shared by the
Codex CLI, IDE extension and desktop app.
Source: https://learn.chatgpt.com/docs/extend/mcp.md

### Claude Code (CLI / IDE / desktop)

```bash
claude mcp add secondbrain -- ~/secondbrain/execution/sb mcp
```

For automatic startup context, recall and capture, install the hooks instead of
(or as well as) the MCP server:

```bash
~/secondbrain/execution/sb harness install claude-code --apply
```

That merges four hook entries into `~/.claude/settings.json` (SessionStart,
UserPromptSubmit, Stop, SessionEnd), backing the file up first and replacing only
its own handlers. SessionStart and UserPromptSubmit inject the bridge's text as
`hookSpecificOutput.additionalContext`; Stop captures the turn from the payload's
`last_assistant_message`. Review the entries in `/hooks` afterwards.
Source: https://code.claude.com/docs/en/hooks

### Hermes Agent (NousResearch)

```bash
hermes mcp add secondbrain --command "~/secondbrain/execution/sb mcp"
```

Hermes has a native MCP client; server tools appear as first-class tools.
Sources: https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp ,
https://github.com/nousresearch/hermes-agent/blob/main/skills/autonomous-ai-agents/hermes-agent/references/cli-reference.md

### Google Antigravity

Antigravity supports MCP servers and loads them from standard
customization folders (see Customizations -> MCP). Point a server entry at:

```bash
~/secondbrain/execution/sb mcp
```

Sources: https://antigravity.google/docs/mcp/ ,
https://antigravity.google/docs/customization-discovery/
(Exact settings-file format not verified against an installed Antigravity;
follow the current docs page.)

### Fallback for harnesses without MCP: AGENTS.md + CLI

AGENTS.md is a cross-harness instructions standard (https://agents.md/).
This repo's AGENTS.md already tells agents to use the `sb` CLI. The same
safe write path is available without MCP:

```bash
sb capture lesson my-slug --body "what happened"     # dedup-checked create
sb rev brain/lessons/2026-11-11-my-slug.md           # current revision
sb update brain/lessons/2026-11-11-my-slug.md \
  --expected-revision <rev> --append "confirmed again"
```

`sb capture`/`sb update` never commit; run `git add`/`git commit` yourself
when you want the change in history.

## Test status

- The server's JSON-RPC/MCP protocol behavior is contract-tested
  (`tests/test_mcp_server.py`): handshake, tools/list, tools/call round
  trip, CAS conflict, notifications, error codes.
- Write safety is tested (`tests/test_write_safety.py`): concurrent writers
  serialize, stale revisions conflict, provenance is logged.
- NOT yet verified: end-to-end behavior inside installed Antigravity,
  Codex or Hermes clients. MCP support in their docs does not prove this
  server works in your installation - run one capture/search from each
  harness after setup and treat that as the acceptance check.
- "Hermes" is assumed to mean NousResearch Hermes Agent; if you use a
  different Hermes, re-check its MCP support.
