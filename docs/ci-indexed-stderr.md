# Indexed graph report streams

Step 10 now captures stdout for finding parsing and stderr in a unique temporary file covered by the existing EXIT cleanup. It replays stderr to CI stderr on success and failure. Runtime warning text therefore stays visible without being interpreted as an unresolved-edge or island finding. Nonzero status still produces incomplete error 2 and reaches the summary.

This replaces revision 256's merged capture, which silently swallowed ordinary successful stderr and could falsely classify a clean graph as error 2 when stderr imitated finding markers. Failure diagnostics now appear on stderr rather than inside the stdout report. Relative stdout/stderr order is not guaranteed. Output remains unbounded and proportional temporary disk use is added. Temp allocation can fail before summary. Same-vault concurrency, lock timeout, hooks, timers, root deployment and live vault behavior remain unqualified.

Focused tests cover successful stderr marker noise, failure statuses 5/126 with both streams, cleanup, plus revision 256's actual corrupt/schema/missing/clean/unresolved/prior-error database matrix. The latter now checks traceback preservation on stderr rather than merged stdout. Other domain checks are stubbed in the focused stream matrix.

Full 244 modules: unittest 1035 (469 + 566), 2 skipped, 2 expected failures. Pytest 1032 passed (468 + 564), 2 skipped, 2 xfailed. No assertion failures. Candidate remains unadopted until independent QA.
