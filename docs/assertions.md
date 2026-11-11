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
Ops: `subject`, `evidence`, `assert`, `retract`, `get`, `validate`.

### Prepare evidence before a reviewed assertion

Existing `memory_read` keeps its original 16hex revision and normalized-newline
content, which are NOT enough to compute raw CRLF offsets/full digest. Use
`assertion_evidence` over MCP or `sb assertions evidence --json-input -` with:

```json
{"source_path":"brain/notes/deployment.md","quote":"Runtime is Rust."}
```

This reads one exact safe UTF-8 source snapshot and returns ONLY the selected
quote, raw Unicode offsets, full source hash and canonical supplied path. It
creates no lock, state directory, assertion or access log. The caller explicitly
chooses the quote; the tool does not search notes, infer an assertion, select an
identity or certify support. Empty/whitespace-only or >8000char quote refuses.
No occurrence refuses; multiple occurrences (including overlaps) refuse unless
the caller supplies exact nonnegative `start_char`. Explicit offset must match
exactly. There is no automatic first occurrence. Same curated path/symlink/
nonregular-file refusal rules as write apply. Full source must be read and
decoded to hash/locate text; output bound is not a bounded-I/O claim.

When interpreting content from `memory_read`, pass its exact `revision` as
optional `expected_revision` to evidence (CLI JSON or MCP): exactly 16 lowercase
hex characters, not a full SHA256, Git hash, number or empty string. Evidence
compares it to the raw snapshot hash prefix before locating a quote. A source
context change refuses even when the selected quote itself is unchanged, for
example when the speaker above it changed. Reread and reinterpret the full
context rather than merely replacing the expected revision. A hash prefix is
the existing read-revision contract, not proof of identity or semantic support.
Omitting the parameter or passing explicit JSON null preserves existing evidence behavior; it does not bind
to any earlier read. The returned five-field evidence object is unchanged and
does not include expected_revision. Put still checks its full source hash.

Copy that returned evidence object unchanged into the SEPARATE `assertion_put`
payload, adding explicitly reviewed subject_id/predicate/value or object_id,
claim_kind and optional scope/validity. Select an exact registered subject ID;
duplicate labels are not merged. Put rechecks source under the write lock, so a
source edit between evidence preparation and reviewed write refuses. Re-run
evidence and review the changed source rather than replacing its hash blindly.
Do not persist claims merely because evidence preparation succeeded.

Typical MCP sequence: `memory_search`/`memory_read` to inspect curated material,
`assertion_evidence` for a chosen literal quote with the read revision, `assertion_subject` only when an
appropriate exact ID does not exist (otherwise `assertion_get` lists subjects),
explicit interpretation review, `assertion_put`, then `assertion_get` to inspect
checked source/uncertainty. Request IDs stay stable for retries. The nested tool
schemas list required fields, allowed modality and value/object exclusivity.
This is a protocol workflow, not automatically installed or proven inside a
specific harness. No existing memory_read contract changed.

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
`assertion_retract`, `assertion_get`, `assertion_validate`, `assertion_evidence`. Writes require the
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


## Native Hermes provider and reviewed proposals

Plugin v0.2.0 exposes all six assertion operations as
`secondbrain_assertion_subject`, `secondbrain_assertion_put`,
`secondbrain_assertion_retract`, `secondbrain_assertion_get`,
`secondbrain_assertion_validate`, `secondbrain_assertion_evidence`. Their
parameters share the authoritative MCP schema and explicit-vault dispatcher in
`execution/assertion_tools.py`; no second store or model service is added.
Native errors follow the provider's JSON `error` contract, while MCP wraps the
same domain failures with `isError`. Native default actor is `hermes`, MCP's is
its configured `SB_ACTOR`; explicit actors have the same semantics. All native
operations retain the provider's global hooks-disable gate. The owning Hermes
API skips non-primary writes: subject/put/retract are hidden and refused for
subagent/cron/flush and unknown or explicit null contexts. Omitted context is
primary for backward compatibility with that optional lifecycle argument.
Get/evidence/validate remain available (get/validate can create a store lock,
not canonical events); legacy remember behavior is unchanged. Existing MCP tools
remain explicit operations independent of that hooks switch.

The bundled shared skill describes an explicit selected-curated-note proposal
and review workflow, using existing host-model reasoning. It does not extract
in the server, certify model compliance or invoke unattended learning. Exact
user approval before put is a conversational workflow rule, not a server-issued
approval token. Users with direct tool access remain able to write directly.
Same-name subjects have labels only; identity needs grounded selection, not an
invented description. Partial/concurrent inventory and changed-source claims
must not be treated as exhaustive truth. Single-line quotes on CRLF are useful
only when enough context survives; otherwise abstain rather than omit needed
support. No raw-read change is included. The native rendered package contains
the skill and references it in primary startup context, but actual skill
loading/model behavior inside an installed Hermes has not been verified.
