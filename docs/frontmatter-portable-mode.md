# Remove GNU chmod syntax from frontmatter mode copying

296 introduced GNU chmod --reference. Independent review identified that a BSD/macOS chmod would refuse the first edit where295 ran. A rejecting chmod wrapper reproduces this dependency at296; this is a wrapper check, not native BSD/macOS execution.

297 uses Python3 os.stat, stat.S_IMODE and os.chmod on the completed stage before mv, retaining296's failure2 diagnostic and cleanup. Python3 is already used by other repository commands but is a new dependency of this shell command's edit path. Missing Python or stat/chmod errors refuse the affected note before rename. Dry/skip paths do not invoke it. No silent fallback to publishing0600.

Two new tests cover a rejecting non-GNU-chmod wrapper, plus unavailable-Python/stat-error/chmod-error refusal with unchanged source bytes/mode/inode, no success summary and clean staging.296 mode/failure tests remain with their injected failure moved from chmod executable to Python executable. Four focused tests pass, baseline assertions fail. Full282modules:1106 unittest and1103 pytest passed,2 expected failures/xfails and2 pytest skips. Inherited Git-config exclusion unchanged. No candidate failures or fixture faults.

This removes a known GNU-only option, not a general macOS/BSD support claim; no native machine was tested. Added Python startup per edited note is unbenchmarked. Ordinary permission bits only, no owner/ACL/xattr/special-bit/hardlink/inode/time/race guarantee. Mode source is observed at stat time, not necessarily read/discovery time. Earlier notes may remain edited before a later error. Replacement/partial move, cleanup and forced termination limitations remain. No live vault, migration, hooks/timers, rollout or network effects.

QA296 evidence correction: original report says12 probe assertions, but its original probe log has10PASS/0fail. The unchanged originals and corrected count are retained in checkpoint history.
