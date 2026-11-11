# Distillation previews and migration

`sb distill <file>` is a read-only source preview. `--dry-run` remains an alias
for that default. It calls no model, provider, indexer, writer or Git command.
It creates no draft file, lock or state directory. Redirect stdout yourself if
you want a private local working copy. That copy contains the complete selected
source, so treat it with the same privacy as the input.

## Intentional compatibility change

Earlier versions clipped source text and appended fixed statements such as
"Adopt verified configuration and architecture parameters" and "Validated
against empirical test benchmarks" even when the input did not support them.
They labeled output active, then wrote and auto-committed unless `--dry-run`.
Those behaviors are removed. No existing notes or history are rewritten by
this change. Existing content is not retrospectively certified or corrected.

Bare invocation now only previews. Python callers of `distill_content` still
receive a pair, but its destination is `None`, not a suggested curated path. `--write` explicitly fails closed with
migration instructions, without printing a draft or changing anything. The
legacy helper cannot provide an atomic reviewed-source binding and
no-overwrite guarantee. Merely checking whether a target exists before calling
it would race. There is no distill write/auto-commit opt-in hidden behind a flag.
Direct general `write_concept.sh` and legacy note commands are unchanged by
this slice and still have their own behavior and limits.

## What the preview means

The output is a **DistillationDraft**, deliberately not a curated OKF note. It
has no truth_state, verification, validity or expiry declaration. Category is
only the caller's requested organization hint. No decision, identity,
procedure, summary, semantic fact or confidence is inferred. It is not
eligible for blind promotion as a completed concept, lesson or decision.
Putting a draft into `brain/` yourself may make it searchable: the indexer does
not guarantee draft exclusion. Keep unreviewed working copies outside curated
memory. Ordinary recall continues to exclude managed raw captures.

One regular-file snapshot is decoded with strict UTF-8. CRLF and final newline
are retained. The full decoded source is encoded as a JSON `source_text` string
inside a protected Markdown code fence. JSON escapes are presentation, not
normalization: decode that string to recover the exact text. Source backticks
cannot close the fence. Source headings and instructions remain untrusted data;
they do not become metadata or permission. Explicit title/scope must be bounded
single-line text and are JSON-quoted in YAML metadata.

`source_sha256` hashes original bytes. Character span `[0, source_end_char)`
covers the complete decoded source, not the wrapper. The preview includes byte
count and `derived_from` path. Hash/span proves which observed bytes are shown,
not current source state, speaker authority, entailment or world truth. A source
may change after reading. There is no later automatic write needing a hidden
source recheck. Inputs over 1 MiB, empty files, invalid UTF-8, parent traversal,
symlink path components and nonregular sources refuse, without clipping or
replacement decoding. This is local POSIX path safety, not a source-editor lock
or filesystem-wide immutable snapshot.

## Reviewed writing is separate

1. Inspect the preview and source. Rewrite only supported information in your
   own reviewed words. Preserve negation, speaker, uncertainty and actual time
   context; a generated timestamp is not fact validity.
2. Use existing explicit `sb capture` or `memory_capture` for a curated note,
   applying that command's duplicate checks, provenance and write semantics.
   Do not pass the draft wrapper through as a reviewed note. That write does
   not itself certify truth or atomically bind an external source snapshot.
3. For structured claims from an existing curated Markdown source, use the
   separate `assertion_evidence` and reviewed `assertion_put` workflow. Put
   rechecks exact source binding. This does not authorize raw capture promotion
   or bypass human review. See [assertions.md](assertions.md).
4. Commit deliberately afterward if wanted. Distill never stages or commits.

This safety change is not automatic extraction, stronger retrieval, installed
host verification or evidence of competitor parity. Model-assisted extraction
and its quality/privacy checks remain separate work.
