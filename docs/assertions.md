# Explicit evidence-backed assertions

This is a structured CLI/MCP capability, not automatic recall or extraction.
Ordinary search, hooks and raw-capture promotion are unchanged. Nothing creates
assertions automatically, changes a source note, commits Git, merges subjects,
closes validity intervals or decides that a claim is true.

## What an assertion establishes

A caller explicitly reviews a subject/predicate/value interpretation and binds
it to a quote from a curated note. Verification proves that exact text was in
one exact source-byte snapshot. It does NOT verify subject identity, entailment,
source reliability or world truth. Plans are recorded as plans, not certified
future facts. A source hash is not freshness or authority.

Register subjects with opaque IDs. Labels are display-only: two subjects named
Jordan remain two IDs. Reads/writes require exact IDs, not a first fuzzy match.
Predicates are explicit safe lowercase names, not an inferred ontology. v1 has
unconstrained cardinality: multiple values are retained and `multiple_values`
is diagnostic per predicate over unretracted assertions (regardless of source/validity flags), while `semantic_conflict` is `not_assessed`. Different phone
numbers, jobs or plans are not automatically contradictions. `value` is one
bounded JSON scalar OR `object_id` references another exact registered subject.

Required `claim_kind`: `observation`, `reported_claim` or `plan`. Optional `scope`
is explicit caller text. These fields do not certify a claim. No automatic
extraction or inference fills them.

## CLI and MCP

`sb assertions --vault VAULT OP --json-input -` accepts one JSON object on stdin.
Ops: `subject`, `assert`, `retract`, `get`, `validate`.

Writes take `{"payload": {...}, "request_id": "stable-operation-id", "actor": "reviewer"}`.
Subject payload: `{"label":"Jordan"}`. Output event `id` is the subject ID.
Assertion payload:

```json
{
  "subject_id": "exact returned subject ID",
  "predicate": "runtime",
  "value": "Rust",
  "claim_kind": "reported_claim",
  "scope": "production worker",
  "source_path": "brain/notes/deployment.md",
  "source_sha256": "64 lowercase hex characters from actual raw source bytes",
  "start_char": 40,
  "end_char": 56,
  "quote": "Runtime is Rust.",
  "observed_at": null,
  "valid_from": null,
  "valid_to": null
}
```

Offsets are Python Unicode character offsets in strict UTF-8 decoded RAW file
text, retaining CRLF, not Markdown-stripped or universal-newline-normalized text.
The illustrative offsets above are not a recipe for a real note: compute the
full hash/offsets from the same actual byte snapshot. The 16hex store revision
is insufficient; no Git commit is required. Quote max8000chars, event max65536
bytes, whole set max10000events. Source must be regular curated `brain/*.md`
inside vault, with no symlink components or hidden/traversal components.

Retraction payload: `{"assertion_id":"exact ID","reason":"reviewed reason"}`.
Original assertion/quote remains. Optional assertion `revalidates` references
an existing assertion of the same subject; it creates a NEW record and does not
retract the prior record. Revalidation cycles/dangling/wrong-type refs refuse.

Get object accepts `subject_id`, optional `predicate`, `valid_at`, `limit`1..200,
`max_bytes`1..64000 and `offset`>=0. Without subject_id it lists registered
subjects, including duplicate labels for explicit selection. Whole matching
records are returned; no quote is silently clipped. `total_matching`, `complete`,
`truncated`, `next_offset` and each returned `quote_truncated:false` describe
output completeness. If one record exceeds budget, no record is returned and
next_offset does not advance: increase budget, do not infer no assertion.
`max_bytes` bounds serialized RECORD bytes, not the fixed response metadata.
Pagination uses opaque ID order, not chronology; concurrent insertions can move
offsets between calls. No snapshot pagination guarantee. Scan validates ALL
records/references before returning a bounded page; output size is not scan cost.

MCP tools mirror these operations: `assertion_subject`, `assertion_put`,
`assertion_retract`, `assertion_get`, `assertion_validate`. Writes require the
same payload/request_id and actor defaults to the existing MCP actor. No tool is
called by hooks. Validation success means parse/reference checks, not authenticity.

## Time, source changes and uncertainty

`recorded_at` is system audit time only. Equal timestamps/clock rollback do not
order state. v1 has NO known_at/system-time query and no full bitemporal promise.
State resolves exact IDs over the complete validated event set, not directory or
wall-clock order. `observed_at` is optional caller-supplied source-observation
time, unknown when absent; never substituted from file mtime/stale_after.

`valid_from`/`valid_to` are optional explicit world-validity bounds, normalized
RFC3339 instants with timezone to UTC. Intervals are half-open [from,to). A known
bound can prove outside (`t<from` or `t>=to`); only BOTH bounds can establish
`known_inside`. A one-sided interval otherwise remains `unknown`, not infinity
or current truth. Null/null is unknown. Empty/reversed intervals refuse.

Queries return source_integrity `match|changed|missing|unsafe|unreadable` from the
CURRENT source snapshot, plus checked timestamp, retraction and validity status.
A changed note is `needs_review` EVEN if the quote still occurs; a deleted source
retains the copied historical quote and `missing`, not a supported-current claim.
Matching source returns `source_match_not_truth`, not verified fact. Needs-review
and retracted records remain visible, not silently empty. Current-source integrity
is not reconstructed historical source state. `valid_at` does not time-travel
source files. Sources can change after checking; only cooperating local writers
use the same store lock, external edits and other machines are outside it.

## Storage, retry and recovery

Canonical `.assertions/*.json` event files are private (dir0700/files0600), outside
`.secondbrain`. They are NOT raw archives: copied quotes and interpretations are
now canonical private content included by existing working-tree backups and
eligible for Git. Review before committing/sharing a vault. No new remote target
or secret scanner/encryption is introduced. Ordinary FTS rebuild excludes hidden
paths, so assertion text is not silently indexed/injected into prompts.

API writes append only under existing POSIX local store lock. UUID event IDs,
not subject+predicate names, preserve multiple values/history. Existing event
paths are never overwritten: publication uses no-overwrite hard link from an
owned temp file after file fsync, then directory fsync. Directory creation also
syncs vault parent. This is local-filesystem durability, not replicated storage
or guaranteed hardware survival. Temp cleanup is not canonical publication.

request_id is vault-wide across operations. Exact payload/op/actor retry returns
the committed event BEFORE checking current source, even if source changed or
vanished. Same request_id with different canonical typed content refuses (integer1, booleantrue and float1.0 are distinct). Error before publication
leaves no event; error AFTER publication explicitly says durability unconfirmed
and names the event: retry SAME request_id, never invent a new one. Canonical file
is retained and retry syncs directory. A failed post-publication pending-temp
cleanup likewise names the published event and SAME-request retry guidance;
retry sync failure explicitly reports already published. A process crash can leave private `.pending-`
files, ignored as unpublished; they do not prove a committed assertion.

There is no disposable assertion index. Validate/read reconstruct state from all
canonical files. Unknown/corrupt/duplicate-ID/request/dangling/cyclic/type-invalid
records fail closed, no partial success. Restore the working-tree archive into a
private new directory, then `sb assertions validate` and `get`; ordinary index
rebuild leaves assertion files unchanged and continues excluding them. No event
rebuild from raw captures or source prose is attempted.

"Append-only" describes cooperating API behavior, NOT tamper resistance.
Coherent manual edits, deletion of self-contained events, removal of a whole
chain or restoring an older complete directory may be undetectable without an
independent trusted record. Hashes/schema do not authenticate history or prove
completeness. Filesystem/Git review is the authority boundary. Not a hostile
concurrent-parent-replacement sandbox; POSIX one-machine lock only.

## Evidence and limits

Synthetic tests exercise duplicate-label isolation, source hash/quote/UTF8/CRLF,
source edits/deletion, interval boundaries, retraction/revalidation, corruption,
retry/no-overwrite/ambiguous fsync, output limits, actual CLI/MCP and concurrent
writers, backup restore plus index exclusion and Git ignore selection. No real
user sources, installed host, automatic extraction, generated answers or fair
competitor memory-quality benchmark were used. This supplies an explicit
structured API; it is not a demonstrated broad automatic-recall gain.

Design precedents inspected, no external code copied:
- Graphiti temporal field separation at pinned revision:
  https://raw.githubusercontent.com/getzep/graphiti/ebef986a0b2360211b65751c111cacb4a7d790eb/graphiti_core/edges.py
- Wikibase statements retain multiple values/disagreement:
  https://www.mediawiki.org/wiki/Wikibase/DataModel

These precedents do not prove our implementation's quality or unique capability.
