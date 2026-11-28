# Refuse newline paths before line-delimited pruning

An actual backup directory containing a newline produced Pruned 3 and retained 1 at rc0 while both prior and new tarballs remained. The line-delimited ls/mapfile protocol split paths into fragments that could be passed to rm. The retained synthetic-vault assessment shows the misleading result. No unrelated real files were touched.

Preflight all matching bundle and tarball paths for newline before listing or deleting either kind. A newline returns 2 with a path diagnostic, keeps completed and prior artifacts, and prints no pruning/completion claim. This is refusal, not support for arbitrary paths or a replacement ordering implementation. The installed ls has no zero-output option; no new external dependency was added. Spaces and Unicode remain compatible, and an unrelated newline-named file is ignored.

Two new focused tests pass: newline in backup root, bundle basename or tarball basename refuses before pruning either kind, keeps a possible relative split-fragment sentinel and all prior bytes, and cleans staging; space/Unicode root with a space-named old tarball rotates normally and leaves unrelated newline file untouched. Baseline assertions fail. No candidate assertion failures or fixture faults.

Full 279 modules: unittest 1100 (272 + 236 + 340 + 252), 2 skipped, 2 expected failures. Pytest 1097 passed (272 + 235 + 338 + 252), 2 skipped, 2 xfailed. Tests exclude inherited hooks-disabling Git configuration as documented in 283.

Whole rotation now aborts if even one matching artifact has a newline, including one that KEEP would retain. Callers receive 2 and storage can grow; local artifacts and any configured copy are already completed before the guard. Output diagnostics elsewhere may still render newline paths awkwardly (for example the pre-guard tarball size message). A concurrent matching newline path created after preflight can still be unsafe: no lock/snapshot/race guarantee. Timestamp ties, partial rm, argument limits, publication/copy durability, crash cleanup, timers/hooks/network and portability remain unqualified. No live vault or generalized recovery expansion.
