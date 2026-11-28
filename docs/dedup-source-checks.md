# Canonical duplicate scan source checks

The canonical title scan reads a regular file target through one nonblocking,
no-follow descriptor. It compares metadata/device/inode before and after reading
and checks that the observed source path and resolved target still match.
A FIFO/socket/nonregular, unreadable or observed replaced target refuses with a
pathful ValueError. The old scan could hang on a FIFO or silently skip unreadable
files, leaving the hard duplicate check incomplete. A failed scan writes no new
canonical note and releases the cooperative lock.

Legacy title parsing is unchanged, including universal newlines, ignored invalid
UTF-8, complete opening frontmatter, basename fallback, last title wins and empty
titles. Hidden-directory exclusions and os.walk's no-directory-symlink-following
behavior are unchanged. Existing file symlinks are followed to regular targets,
including outside-vault targets, as before. This does not expand that audience or
claim symlinks are inherently safe. Dangling/nonregular link targets now refuse
instead of being skipped or blocking. Hard links remain readable.

Force still overrides a known duplicate, not an uncertain or unreadable scan.
A nonregular/unreadable canonical .md can therefore stop capture until repaired,
even when its title is unrelated. This is an explicit compatibility cost rather
than silently treating an unchecked file as not a duplicate. Permissions may
fail earlier in an index/dedup operation with its existing error behavior.

These checks detect observed leaf changes, not hostile directory/ABA races,
whole-vault snapshots, concurrent external edits after checking or a storage read
deadline. O_NONBLOCK bounds FIFO opens, not all kernel/filesystem stalls. No
cleanup, file replacement, symlink deletion or automatic capture retry is added.
