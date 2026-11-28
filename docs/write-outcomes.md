# Store write outcomes

Store capture/update results keep `path`, `revision` and capture `duplicates`.
They add `write_outcome`:

- `canonical: written`: this call completed its atomic note write and read back
  the returned revision. Not a Git commit, off-device backup, directory-fsync or
  guarantee that no later writer changed the note.
- `revision_log: recorded`: the SQLite revision INSERT commit returned success.
  `failed` means its SQLite/OS operation failed. Existing stderr warnings remain.
- `retrieval: operation_completed`: the upsert command succeeded or its fallback
  rebuild succeeded. This is command completion, not proof that this exact
  revision is still indexed after concurrent writers. `failed` means neither
  operation completed successfully.
- `unverified`: a helper did not return an explicit success/failure boolean.
  This avoids interpreting an unknown third-party/test helper return as success.

A successfully written note still returns CLI exit zero and an ordinary MCP
result, even when history or retrieval is degraded. Do not repeat capture,
append or promotion to repair a side effect: the canonical note already exists.
Inspect the sidecar failure and use a separate repair/rebuild workflow. No
rollback, automatic sidecar deletion, recovery retry or new background job is
introduced. A revision-log failure can leave a history gap; a rebuild cannot
recreate it.

MCP memory_capture/memory_update pass the same additive fields through, without
an outputSchema change. The harness promotion passes the store result through,
records the promotion as consumed and returns it. capture_review_promote adds
its existing review fields while preserving write_outcome. Degraded side effects
do not reopen a one-use promotion. Existing callers that read selected keys
remain compatible; strict exact-key consumers must accept this additive field.
CAS conflicts, duplicate refusals and pre-write errors still use existing error
paths and do not claim canonical written. Operation status is observed locally,
not a blanket persistence, freshness or recovery promise.
