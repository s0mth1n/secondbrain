# CI unexpected conflict-audit status

CI no longer labels an unexpected nonzero conflict-audit status as clean. Status 0 keeps the clean result, status 1 keeps warnings, and status 2 keeps errors. Other statuses now produce an incomplete-audit error with the actual status and captured report, mark final CI exit 2, and allow later checks to continue.

Only the conflict-audit status branch changes. This does not distinguish a Python traceback exiting 1 from legitimate warning status 1, change standalone conflict rules, or upgrade other subprocess handling. External callers may now receive CI error status where an operational failure was previously mislabeled clean. Hooks and timers are not exercised or enabled.
