# Missing root is not an empty frontmatter scan

fix-frontmatter used find in process substitution, so a missing scan root printed a find error but returned rc0 with a success-style zero-fixed summary. A direct regular-file argument works and is a supported legacy behavior; requiring a directory would be a separate incompatible narrowing.

The utility now checks that the scan root exists and otherwise returns 2 with a path diagnostic before scanning or writing a summary. Dangling symlinks also fail this existence check. Existing regular files, directories, empty directories and existing symlinks keep their prior behavior. In particular, GNU find's default physical traversal does not follow explicit symlink roots in this invocation: they still return zero counts without modifying the linked note/tree. That behavior is a retained limitation, not a symlink support improvement.

Focused tests cover missing and dangling roots in normal/dry-run modes with empty stdout, rc2 and no neighboring-file change. Ten ordinary file/directory/empty/symlink modes retain their prior rc0 and modification/skip behavior. Actual baseline missing-root output and failing guard assertions are retained. No candidate assertion failures or fixture faults.

This is only a missing-root precheck. Permission errors can make an existence check fail, so the diagnostic says the root does not exist even if it is merely inaccessible. Traversal/read errors later in the process, special files, symlink loops, path races, partial edits before a later failure, provenance defaults in inserted frontmatter, and atomic/mode behavior of per-note replacement are unchanged. No complete migration or traversal guarantee, no live vault use or hooks qualification.

Full 267 modules in four partitions: unittest 1074 (246 + 236 + 340 + 252), 2 skipped, 2 expected failures. Pytest 1071 passed (246 + 235 + 338 + 252), 2 skipped, 2 xfailed. Focused two tests pass. Synthetic scratch files only.
