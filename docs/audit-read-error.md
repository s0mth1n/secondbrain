# Edge audit candidate read errors

The edge audit now catches OSError from reading an individual Markdown candidate and exits 2 with an incomplete-audit diagnostic on stderr. Previously a directory named with a .md suffix produced IsADirectoryError traceback exit 1, colliding with ordinary policy warnings and remaining advisory in CI. A dangling Markdown symlink has the same classification problem.

Focused tests cover actual directory/dangling-symlink read failures, normal valid text, and an actual policy warning. Read failures produce no stdout clean report or traceback; normal and policy statuses remain 0 and 1. This is not a traversal guarantee, special-file/FIFO defense, vocabulary-read error handler, or arbitrary exception classifier. Permission errors use the same OSError boundary but were not separately qualified. Other Python failures can still exit 1.

Full 247 modules: unittest 1039 (559 + 480), 2 skipped, 2 expected failures. Pytest 1036 passed (557 + 479), 2 skipped, 2 xfailed. No assertion failures. Baseline directory-read traceback retained. No live vault, hooks, timers, root deployment or concurrency qualification; CI caller-blocking impact remains untested outside synthetic and local fixtures.
