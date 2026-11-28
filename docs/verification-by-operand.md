# Missing verifier argument

A trailing --by without an argument previously fell through to the human/lev default and could stamp and commit that identity. A leading --by alone fell through to target lookup. Both now refuse with exit 2 before listing, resolving, reading or stamping notes or observing Git.

This is a missing-token check at the two existing parser positions. An explicitly supplied empty string retains legacy fallback behavior; omission of --by still uses human/lev. It is not generalized argument validation, identity authentication, path containment, symlink safety, transactional writing or race protection. Existing command grammar and residuals remain, including the subdirectory symlink rc128-to-rc0 difference disclosed with 335 and the root-directory parity control (stamped referent, no commit).

The six-case synthetic Git fixture checks both refusals preserve bytes, inode, HEAD, index and status, and checks omitted/explicit-empty/default and both valid positions. Parent reproduction is retained in verify-missing-by-assessment.log.
