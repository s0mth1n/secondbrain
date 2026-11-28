# Project refresh: Git policy and recovery

`execution/refresh-project.sh` refreshes a generated map inside a project capsule.
A successful map write and a successful Git commit are separate outcomes.
The map can already be updated in the worktree when a later Git policy check
refuses the automatic commit. A nonzero exit does not mean nothing changed.

## What the automatic commit includes

The helper commits retained generated capsule bytes through a private Git index,
blob and tree. It does not reread the mutable capsule to choose commit contents.
A later worktree edit can remain uncommitted while the generated snapshot is
committed. The capsule keeps its mode from HEAD, not a later worktree chmod.

The shell defers automatic commit when the index already contains staged work,
or the capsule had preexisting changes or restrictive Git flags. The lower-level
helper has a separate test for preserving unrelated staged blob content. This
is not a promise that the entire real index file remains byte-identical after
success: the generated capsule entry is updated.

## Policies that require manual review

No Git hook is executed by this automatic commit path. An active executable hook
or any configured `core.hooksPath`, including an empty value, causes refusal.
`commit.gpgSign=true` also causes refusal. Other signing configuration alone
is not what this check tests. These are intentional compatibility
costs, not successful execution of those policies.

Effective merge-only attributes are accepted, including the shipped
`*.md merge=frontmatter` rule. A merge driver is not run. Other effective
attributes, including filters, text/eol conversion, encoding, ident and currently
even diff or custom attributes, require manual review. Global and repository-info
attributes count too. A merge-only custom macro can still be conservatively
refused because its own effective macro attribute is not named `merge`. An
attribute reset to unspecified has no effective policy.
`core.autocrlf=true` or `input` also causes refusal.

The helper also refuses unsupported operation/lock states, shallow repositories,
replace refs/grafts, sparse/split indexes, custom Git directory/index environment,
and unsupported index file shapes or metadata. This list describes implemented
checks, not proof that every possible Git setup is supported or detected.
Policy/configuration checks are not locked against concurrent changes.

After refusal, inspect `git status`, the capsule and the diagnostic. Do not assume
that a new staged capsule was left behind. Early policy refusals leave the real
index unchanged, although the map worktree write may already have succeeded.

## Ref and index publication are two writes

The branch update uses an old-commit compare-and-swap. A conflicting branch
update refuses rather than replacing the competing commit. This does not make
the branch update and real-index replacement one transaction.

If the branch advances but index publication fails, the helper prints
`RECOVERY REQUIRED` and identifies the branch and generated commit. The real
index may still describe the previous commit, so Git can show surprising staged
changes relative to the advanced branch. The helper does not roll back the
branch, automatically repair the index or overwrite worktree edits.

Before retrying:

1. Stop other refresh attempts. Record the diagnostic's branch and commit.
2. Inspect `git status`, `git symbolic-ref HEAD`, `git log -1`,
   `git diff --cached` and `git diff`. Preserve any user changes separately.
3. Compare the named branch and commit with the real index and worktree before
   deciding how to reconcile them. Repeated refresh can report only generic
   commit deferral while preexisting staged/worktree differences remain; it does
   not recognize and repair this partial-publication state. A blind reset,
   checkout or rerun can discard
   changes or hide the partial result. Manual review is required.
4. A preexisting `index.lock` belongs to another operation until shown otherwise.
   Do not delete it just because refresh refused. Interrupted operations may
   need deliberate lock/temp cleanup after verifying no owner is still running.

## Retained partial-publication evidence

Before attempting the ref update, refresh prepares a private
`sb-refresh-recovery-*` directory inside the worktree's Git directory. It holds a
0600 prepared index and a 0600 manifest inside a 0700 directory. The manifest
records original-index hash/metadata, branch, old head and generated commit;
its state deliberately says publication outcome is unconfirmed. It is evidence,
not authorization to replay the index, not an object backup and not an automatic
repair tool.

Successful index publication normally removes only the packet this call created.
A ref-attempt error, later publication failure, interruption or failed packet
preparation can leave evidence, including incomplete evidence. A failed CAS can
leave a packet even when no ref changed. A real process exit can also leave
`index.lock` and temporary indexes. No automatic cleanup of previous packets or
locks is attempted. Cleanup refuses detected unexpected files, ownership/mode,
inode or content changes in its own packet; these checks are not atomic against
a concurrent actor changing the directory after the checks.

Any matching entry, even stale, unreadable, malformed or a symlink, makes the
next refresh refuse before generating or writing another map with an
`UNRESOLVED REFRESH EVIDENCE` diagnostic. The check does not trust or parse the
previous packet. It does not prove that publication failed or authenticate the
packet's owner. Manual inspection must determine the actual branch/index state
and whether each retained item can be removed. A packet added after that initial
check can still cause a later refusal after a map update.

These packets consume sensitive local storage until deliberately handled. Index
entries can reveal paths and object IDs; manifests reveal branch/capsule names.
Permissions do not protect against the same account or a privileged process.
A stale packet can unnecessarily block refresh. Fsync is attempted for packet
files and their directory, not a crash-durability guarantee for the entire Git
transaction or the packet directory's parent. The evidence does not resolve
cross-resource publication, symbolic-HEAD or configuration races.

## Known concurrency limits

A symbolic-HEAD switch after the last check has been reproduced. The originally
captured explicit branch can advance while HEAD points elsewhere; the helper
then reports recovery required and leaves the old real index. Before/after
checks detect tested switches, but do not prevent the race atomically.

The earlier capsule final-compare/replace race with an arbitrary editor also
remains. The cooperative refresh lock does not lock out editors, and detached
children can retain its inherited descriptor. Immutable Git commit content
narrows a different problem: it does not fix capsule-write data loss or make
all filesystem and Git updates atomic.

## Local validation scope

The immutable-snapshot change and merge-attribute compatibility correction were
accepted for local integration only. Shipped merge attributes initially caused
unintended universal autocommit refusal; that held candidate and its failure
history are retained. Local test results are not client rollout, live-vault
migration or remote publication approval.

Git references: [attributes](https://git-scm.com/docs/gitattributes),
[attribute inspection](https://git-scm.com/docs/git-check-attr),
[index entries](https://git-scm.com/docs/git-update-index),
[commit trees](https://git-scm.com/docs/git-commit-tree), and
[reference updates](https://git-scm.com/docs/git-update-ref).
