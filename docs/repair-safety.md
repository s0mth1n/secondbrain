# Repair safety and compatibility

Run repair tools on a separate backed-up copy first. A successful check or test
suite is not approval to mutate the original vault.

## Supported repair paths

`fix-yaml-frontmatter.py` and `fix-edge-targets.py` preserve untouched UTF-8 body
bytes, including mixed newlines. Their supported metadata uses standalone LF
`---` fences. Unsupported metadata framing, BOM-prefixed metadata, invalid UTF-8
and unsupported semantic YAML are reported with a path and refuse the batch.
Plain Markdown without metadata and standalone horizontal rules with four or
more dashes are optional. An opening exact three-dash line without valid closing
metadata is ambiguous and refuses, rather than guessing it is ordinary prose.

Semantic YAML requires mapping metadata with unique string keys. Empty or
comment-only metadata is allowed; explicit null and other scalars are not.
Anchors, aliases and merged keys are refused. Edge target repair supports a
`links` sequence of block mappings with single-line nonempty string targets.
It edits parsed target scalar spans, not example text elsewhere in metadata.
Other repair tools do not inherit these checks merely by sharing this repository.
Edge-target lookup reads Markdown across the whole vault, excluding only paths
inside `.venv`, `.git` and `.secondbrain`. Any unreadable or invalid-UTF-8 lookup
note blocks the whole repair batch, even in unrelated directories such as
`node_modules`. Exact stem or wiki-key collisions and nonunique suffixes remain
unresolved instead of choosing the first file. Explicit paths can disambiguate.
Wiki keys are decoded string values from valid opening metadata only; body
examples never supply aliases. Unsupported lookup metadata or non-string keys
refuse the batch. In contrast, unresolved target ambiguity is not an inspection
failure: apply can repair resolved siblings, list unresolved notes untouched and
return success. Add `--check` to request a nonzero result while any target remains
unresolved. `--apply --check` can therefore update notes and still return nonzero.

## Replacement restrictions

Both tools stage replacement bytes in the destination directory and fsync those
files before the first destination replacement. Each note is replaced separately.
Only regular, single-link, writable files owned by the current user and primary
group with ordinary permission bits and no extended attributes are supported.
Symlink paths, hardlinks, special bits, uninspectable metadata, foreign ownership
or nonprimary-group ownership refuse replacement. A staged file with inherited
unsupported ownership or extended metadata also refuses.

This is intentionally strict. Ordinary files with SELinux labels, macOS Finder
or quarantine attributes, ACLs, or group-inherited ownership may prevent the
whole batch from running. Do not strip metadata to bypass a refusal. A refusal
needs a separate metadata-preserving design, not an automatic fallback to direct
writes. Real foreign ownership and ACL behavior was tested through injected
metadata results, not privileged filesystem setup.

The supported permission bits are preserved. Inode identity and timestamps are
not preserved. There is no multi-file transaction, rollback, directory-fsync
crash-durability guarantee or protection against an adversary changing paths
between a check and replacement. If a later replace fails, earlier replacements
can remain applied. The report lists the completed prefix, an unverified replace
outcome for the failed path, and notes not replaced by this run. Check the report
and the backup before retrying. A staging failure leaves destinations untouched
by the repair, but outside concurrent changes are not rolled back.

A note in `brain/` remains a repair source and still requires supported LF/no-BOM
framing. Read-only alias lookup elsewhere accepts a UTF-8 BOM and CRLF fence
lines using a normalized in-memory metadata view only; lookup files are never
written or normalized on disk. Malformed/incomplete framing still refuses.

Target files must be normalized repository-relative `.md` paths with no empty,
`.` or `..` components, absolute paths or backslashes. Symlink target components
are unresolved, including links that currently point inside the vault. External
files are never accepted as canonical targets merely because they exist. These
checks do not prevent concurrent path swaps. Lookup omits leaf symlinks instead
of reading their external contents. Leaf opens use no-follow/nonblocking flags
and require a regular file, so FIFOs/devices refuse without a blocking read.
Any symlink under `brain/`, including a healthy link pointing inside the vault,
is a repair-source inspection failure and blocks the batch. YAML repair now
refuses these links rather than silently skipping healthy ones. Both planners inspect a single regular/no-follow/nonblocking source
snapshot rather than reopening for metadata parsing. Outside-brain omitted
lookup symlinks get an `[OMIT]` path notice. Writer rechecks also inspect metadata and bytes through a single regular,
no-follow, nonblocking descriptor and reject a detected leaf identity change.
This does not bound regular-file read sizes or runtime. Parent-directory races,
changes after inspection, replacement races and full traversal sandboxing remain
separate limits.

Target resolution ambiguity and the semantic meaning of legacy YAML repair
heuristics are separate limitations. These tools do not establish the truth or
provenance of any note.

## Edge-schema migration

`migrate-edges.py` now uses the same strict source snapshot, framing, semantic
mapping and staged writer checks. It preflights every inspected brain note
before applying any migration. Body bytes and metadata outside the links block
are preserved. It supports block links mappings and legacy quoted wikilink
strings, maps `source`/`predicate` to `source_id`/`rel`, and keeps off-vocabulary
relations. Missing provenance uses the existing `unrecorded` sentinel, note
`generated.at` date fallback, and 0.50/0.90 tier defaults. These defaults are
migration policy, not evidence of edge truth or measured confidence.

This tightens compatibility: malformed YAML, duplicate keys, aliases/anchors,
flow links, comments or hash characters inside the replaced links span, unknown
edge fields, conflicting old/new field names, invalid field types and nonfinite
confidence values refuse the whole batch. Previously malformed column-zero
legacy edges are no longer repaired by this migrator; inspect them separately.
Existing date-valued `valid_from` values are emitted as strings. Link values are
quoted safely rather than stripped/reinterpreted. No other mutation tool gains
these guarantees by association. The same race, metadata, resource and
nontransactional limits described above apply.

Migration may rewrite already-five-field links once to quote scalar strings.
The `unrecorded` date fallback can still trigger the existing date-audit warning;
this change does not make that sentinel a valid calendar date. Heading wikilinks
containing `#` are refused by the conservative hash-span restriction above.

## Suggested edge insertion

`suggest-links.py --auto-wire` now inserts semantic links only. It leaves every
body byte unchanged instead of adding or rewriting a Related Knowledge section.
This is an intentional behavior change: existing body wikilinks remain as-is,
new suggested edges appear only in metadata. Missing links, literal `links: []`
and block mapping sequences are supported. Flow links and other empty-list
spellings refuse rather than guessing an insertion boundary. Existing metadata
is parsed without duplicate keys or aliases; semantic comparison checks that
only the requested links are added. Repeated exact targets are not added again.
Suggested predicates must be in the checked-in vocabulary. Suggested targets
must be existing readable, nonsymlink, normalized brain Markdown paths, and
self-links are refused. No target path is executed as shell content.

Auto-wire uses the shared staged writer. `--all --auto-wire` plans all selected
notes before the first write, so a later inspection/shape failure refuses the
batch. Later I/O failures remain nontransactional. Dry-run uses the same plans
without committing. Implicit shell cleanup/index rebuild was removed; refresh
the index separately after successful insertion. Read paths now refuse special
leaf files and invalid UTF-8 rather than blocking on FIFOs or silently replacing
bytes. Lookup ranking, first-match slug selection, inferred predicate semantics
and the accuracy of suggestions are not qualified by these mutation checks.
Parent-directory and post-inspection races and resource limits remain as above.

## Index source reads

`indexer.py` alias-map and note reads now open a nonblocking descriptor and
require a regular file before reading. Eligible source inspection failures
abort with a path and nonzero CLI status instead of being silently skipped.
A failed rebuild rolls back its index tables; incremental read failures leave
that note's prior rows untouched. Outside-vault symlinks remain excluded;
inside-vault symlinks retain existing support. This is not a traversal or
symlink-retarget sandbox, and it does not stop parent-directory or post-check
races or device-open side effects. Directory traversal errors and filesystem
changes that alter the enumerated file set are not covered by this slice.

Existing read-only index compatibility stays distinct from repair rules: body
reads still normalize newlines, replace invalid UTF-8, and index at most 500,000
characters. Alias scanning still uses a first-2,048-character heuristic (now
replacement-decoded rather than silently dropping invalid bytes). These are
not exact full-file search, strict semantic YAML, collision safety or complete
metadata validation guarantees. A successful rebuild does not validate note
truth, completeness or every byte in the vault.

### Hygiene caller and index compatibility

`clean-vault.sh` preflights eligible index sources before deduplication or ghost
purge whenever an index exists, including dry-run. It handles an index read
refusal without a traceback or completion claim. Index auto-healing now uses
one explicit transaction; a later source-read failure rolls back pending heal
updates/deletions. The shell exits before folding or catalog compilation on
that failure. Preflight is not a lock. A failure after cleanup starts can leave
duplicate symlink replacements or ghost deletions applied; these canonical
changes have no rollback and this is not a transactional hygiene tool.

This is stricter than old partial indexing: a dangling inside-vault symlink
refuses instead of silently disappearing. A deleted incremental upsert returns
status 3 instead of success without rows; use delete explicitly. Any eligible
source failure during the global alias-map build can block an otherwise healthy
upsert. A `*.md` directory is not enumerated as a file by rebuild, while an
explicit upsert of that directory refuses with status 3. Directory traversal
failures, simultaneous enumeration changes and alias collisions remain separate
limits. Dry-run can now refuse on these source failures too, while changing no
canonical files or index rows.

Hygiene now opens the existing index and checks its required tables/columns
before canonical cleanup. Apply holds a SQLite write reservation from that
point through healing, so a database already held by another writer refuses
after the existing five-second timeout without first deduplicating or purging.
The tested missing-schema and corrupt-database setup errors refuse before cleanup.
SQLite can defer other failures: a read-only database can pass transaction setup
and schema reads, then reject the first write after cleanup has run. Reports
now distinguish whether canonical cleanup actually started; transaction setup
is not a write-permission test. Dry-run uses a read
transaction and can preview a WAL database while another writer holds a write
reservation; that is not a promise that apply would acquire the writer lock.
SQLite errors are reported without a traceback or final hygiene-complete claim.

A later SQLite error before commit rolls back pending index changes, but cannot
undo canonical cleanup. Maintenance errors after the index commit, such as a
failed VACUUM, can leave both cleanup and healing committed. No new rollback,
lock coordination across filesystem writers, database repair or exception-class
coverage outside index-source and SQLite errors is implied. Without an existing
index these database/source preflights still do not run.

Ghost purge never descends into `.secondbrain`, `.git` or `.venv`. In particular,
a zero-byte active SQLite WAL or other internal state is not a ghost note and
must not be unlinked while a connection can still use its inode. The active-WAL
test keeps an independent connection open through hygiene, verifies the WAL
inode survives, then commits and reads a new row through another connection.
This does not establish safety against arbitrary filesystem races or externally
replaced database files. Other canonical hygiene paths remain nontransactional.

The older broad ghost-purge substring exclusions for `.git` and `.venv` are
retained in addition to pruning the internal directories. Empty files under
`.github`, `.gitlab`, `x.venv` or `my.git.dir` therefore remain excluded as before.
The sidecar fix does not expand the canonical deletion audience.

The legacy purge substring check uses the full ancestor path. If the vault's
parent path contains `.git` or `.venv`, its whole ghost-purge walk remains
skipped as before. This compatibility quirk is not corrected by the WAL fix.

Hygiene dry-run also skips roadmap folding, not only cleanup/index/catalog
writes. Earlier dry-run still invoked `fold.py` when `.work` existed, creating
or replacing `docs/roadmap.md`. Real apply still folds the roadmap. This narrow
change does not qualify fold's parsing, output semantics or suppressed errors,
or turn other hygiene side effects into an atomic transaction.

## Sync v2 snapshot and retrieval phases

Explicit hygiene now propagates roadmap/catalog subprocess failure, retains its
diagnostics and stops without a false final completion claim. Earlier cleanup,
index commits or partial output files may remain, with no rollback.

The existing sync entrypoint no longer invokes destructive cleanup or tracked
roadmap/catalog writers. After initial staged-work/index-lock safeguards, it attempts only
`indexer.py --rebuild` under the shared lock before CI and snapshotting. This
breaks the stale-graph gate loop after a canonical fix. Refresh failure is a
separate warning: snapshot success does not mean index freshness. A clean
worktree still attempts refresh. Initial staged-work/index-lock skips exit
before refresh; CI refusal can occur after refresh. Persistent maintenance errors alone cannot block every snapshot;
a genuine CI FAIL or unexpected exit still blocks it. If refresh fails, CI can still reject stale or malformed graph state. This
does not bypass the gate or guarantee snapshot availability for every vault.

Index rebuild replaces only vault/nodes/edges tables in its transaction and
preserves unrelated persistent tables such as revisions/access_log. Its existing
transaction preserves prior tables on read/retry failures. Automatic refresh
creates/updates the ignored sidecar database and WAL, not canonical note files
or tracked roadmap/catalog output. New store writes wait until refresh finishes,
then retain their own incremental upsert semantics; arbitrary external writes
are not excluded and freshness after those writes is not guaranteed.

Sync and clean wrappers acquire the existing store `write.lock` flock inode.
The supervisor passes the held descriptor to its shell child, closes without
unlinking the lock, and does not explicitly unlock descendants' shared open
file description. Killing the supervisor alone therefore does not release the
lock while its child remains active. Kernel descriptor closure releases it
without a stale-lockfile deletion protocol. Real store operations and explicit
clean/sync entrypoints cooperate; direct body-script calls, direct Git commands,
editors and other noncooperating mutation tools do not. Dry-run clean bypasses
exclusive locking and creates no lock file. Recursive lock-owning entrypoint
calls from an existing lock holder are unsupported and can deadlock.

This preserves automatic retrieval refresh attempts, but removes automatic
cleanup and tracked roadmap/catalog freshness from sync. Explicit maintenance
remains available. The known repository caller is `sb sync`; no checked-in timer
was found. Installed external timer assumptions were not inspected or changed,
and no replacement service/storage lifecycle was introduced.

A successful/unchanged verified Git snapshot emits a `SYNC_RESULT` JSON record
with snapshot state, exact HEAD and retrieval status. Exit 4 is the degraded
case: snapshot verified, refresh failed. Exit 2 still means CI refused and has
no successful snapshot record. Existing early staged/index-lock skips keep
status 0 with no snapshot record. A caller must not infer that exit 4 rolled
back a commit, or infer freshness from commit success. No persistent monitoring
status file or new service is created by this result contract.
