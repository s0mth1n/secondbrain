# Concept writer private temporary-file cleanup

Parent 316 leaves a full copy of submitted content in its mktemp file when frontmatter validation or a required-field check refuses. The file is mode 0600, but remains after the command exits. This was reproduced with an explicit private TMPDIR and no canonical note write.

After successful mktemp, the writer now registers EXIT cleanup for exactly that invocation's staging path. The normal successful removal remains; after that removal succeeds, the trap is cleared so a later refresh/commit phase does not remove a reused path. Both removals use an option terminator. Validation diagnostics, exit status and ordinary write/commit behavior are unchanged. No other temporary file is removed.

One test covers ten fixtures: invalid frontmatter, missing field, superseded destination and ordinary success via file and stdin, plus missing and directory sources. Refusals preserve canonical bytes, HEAD and staged entries, create no event/database, and remove only the owned tempfile. A foreign tmp-prefixed sentinel retains bytes and inode. Success retains exact body, actual index and clean Git commit. Parent 316 fails eight cleanup assertions; candidate focused and full suites pass without fixture faults. Full 300-module results: unittest 1,141 tests (2 skipped and 2 expected failures), pytest 1,138 passed, 2 skipped and 2 xfailed. A/D framework runs separate; inherited Git configuration unset for hook tests as before.

EXIT cleanup is not secure erasure, a crash/SIGKILL guarantee or protection from a hostile temporary-path swap. Cleanup can fail under filesystem permission/I/O errors. Existing validation, note-path, event logging, staging, lock and partial-outcome limits remain. No live vault, rollout, push or publication.
