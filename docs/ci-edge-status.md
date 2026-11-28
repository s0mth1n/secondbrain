# CI edge audit status

Step 6 preserves edge audit status 1 as advisory warning. Any other nonzero status now sets error 2, prints the actual status and captured audit output, and continues later checks. Previously all nonzero edge audit statuses were downgraded to warnings, including an execution failure or the standalone root guard's error 2.

The focused test isolates statuses 0, 1, 2, 3, 7, 126, 127 and a missing executable. It checks final status, later step 10, temporary report cleanup and source bytes outside Git unchanged. These statuses are synthetic controls; the test does not claim a real edge policy warning or unreadable input is qualified. A Python traceback exit 1 still collides with a legitimate warning 1 and remains advisory. Other CI operational gaps, output bounds, earlier allocation/closed-stdout aborts and deployment behavior remain unchanged.

Full 246 modules: unittest 1037 (470 + 567), 2 skipped, 2 expected failures. Pytest 1034 passed (469 + 565), 2 skipped, 2 xfailed. No candidate assertion failures. The initial generated test had a SyntaxError before execution; original log retained, corrected test passed. Exact revision 259 adverse-status baseline failures are also retained. No live vault, hooks, timers, root deployment or concurrency qualification.
