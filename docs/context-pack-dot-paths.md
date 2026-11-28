# No-op dot path identity in ContextPack

Repeated /./ spellings of one explicit note previously became different visited
keys. One note could consume the node cap multiple times and omit a distinct
neighbor. Start-node and resolved-link paths now remove /./ components before
queue identity comparison. Edge rendering still deduplicates first-seen edges.

This intentionally reduces repeated node content and can recover distinct notes
within the unchanged node budget. It is not general canonicalization: .. is never
collapsed because directory symlinks make it filesystem-sensitive. No realpath,
inode deduplication, symlink/path permission or outside-vault audience change.
Leading //, repeated slashes, alternate aliases, hardlinks and other equivalent
spellings are not claimed unified. Explicit existence is checked before target
normalization, preserving failures on missing intermediate components.

Tests reproduce repeated /./ links suppressing a distinct neighbor under cap3,
check one node/edge and source bytes unchanged, and retain a symlink/../ case
whose external and internal destinations must both remain. Existing root/path/
resolver/traversal/heading/installer limits remain. No live mutation or index work.
