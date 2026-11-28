# Indexed graph stream failure handling

Revision 258 remains held. This correction guards its new stderr allocation and replay steps. If the stderr temporary file cannot be allocated, step 10 reports an incomplete check, sets error 2, skips the unchecked query, and continues to work-tree reporting and Summary. If replay to CI stderr fails, CI prints a replay-incomplete failure on stdout, sets error 2, and continues through graph status handling and Summary. The temporary file stays under EXIT cleanup rather than adding an unguarded immediate removal.

Successful stderr is still separate from the stdout finding parser. Failures retain their stdout status report, with Python traceback diagnostics on stderr when that destination works. Stdout-only consumers therefore do not receive traceback details. Closed or full stderr cannot receive those details; only the replay failure notice on stdout remains. Stream ordering differs from the earlier merged capture and is not guaranteed. Failure output is still unbounded, and temporary disk use is proportional. Earlier CI allocations, later cleanup errors and other unguarded checks are outside this change.

Focused coverage: selective step10 statuses 0/5, normal/closed/full stderr, with and without a shim refusing only the new step10 allocation, 12 combinations. Baseline 258 fails the refusal and broken-sink cases and is retained. Existing actual database shape and separate stream tests pass unchanged. These are synthetic runtime controls, not hooks/timers/concurrency/live-vault/root qualification.

Full 245 modules: unittest 1036 (518 + 518), 2 skipped, 2 expected failures. Pytest 1033 passed (516 + 517), 2 skipped, 2 xfailed. No assertion failures in candidate full runs. Candidate awaits independent QA and has not been adopted.
