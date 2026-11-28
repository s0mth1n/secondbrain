# Rotation discovery failure is not completed retention

An injected ls status 74 during backup rotation was hidden by process substitution and stderr suppression. The script returned zero and reported retained count 1 while two tarballs remained. The retained assessment is a targeted tool-failure reproduction, not a recorded backup incident.

Expand matching artifacts with nullglob so an absent kind is an ordinary empty set. Check the ls/tail pipeline under pipefail and save each kind's deletion list in the private staging directory. Collect both lists before deleting either kind. A failed listing or filter returns 2 with its stderr and an incomplete-discovery diagnostic, no Backup complete and no rotation deletions. Completed local artifacts remain. The old line-delimited ordering and deletion semantics otherwise remain.

Two new focused tests pass: ls failure and tail failure after partial output preserve both kinds and completed new tarball; failure while discovering the second kind cannot prune the first kind. Baseline assertions fail. Existing retention tests cover absent bundle sets, empty directory first runs, normal pruning and readable archives. No candidate assertion failures or fixture faults.

Full 278 modules: unittest 1098 (270 + 236 + 340 + 252), 2 skipped, 2 expected failures. Pytest 1095 passed (270 + 235 + 338 + 252), 2 skipped, 2 xfailed. Tests exclude inherited hooks-disabling Git configuration as documented in 283.

Failure now blocks callers with rc2 and leaves excess snapshots, so repeated failures consume storage. Both deletion lists need temporary space before pruning. Globs are expanded before ls, so a concurrent disappearance now produces a visible refusal; no lock or concurrent-creation guarantee. Newline-containing paths remain unsafe for line-delimited lists; timestamp ties, argument-size limits, interrupted/partial rm, two-kind deletion ordering, publication/copy/durability and crash cleanup remain unchanged. No generalized recovery, timer/hook, live vault, network or platform-portability qualification.
