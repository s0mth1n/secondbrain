# Recent-note paths are not timestamp-line input

138 replaces the find/stat/sort/awk/date pipeline with a Python stdlib walk,
lstat-style stat and sort. Newline filenames previously broke timestamp parsing,
causing partial output and a date error. Paths are now retained as filesystem
values until display. Newline/carriage-return/tab and other ASCII controls are
escaped as backslash sequences; literal backslashes are doubled to distinguish
them. Ordinary space paths keep their prior readable form. These display strings
are not literal filesystem paths and must not be copied as-is for file access.

Root selection, digit-only limit validation/default20, zero and oversized counts,
Markdown suffix case, root .git/.tmp exclusions, no file/directory symlink
following and uncurated inclusion of docs/raw/README remain. Errors encountered
while walking/statting fail rather than silently dropping unreadable paths.
All metadata is collected before printing. No race-proof snapshot claim.

Newest whole-second mtime first is retained, local timezone formatting unchanged.
Equal-time ties now use Python reverse lexical path order rather than sort's
locale ordering, an intentional deterministic implementation difference. Root
readlink remains GNU-dependent; Python3 is now required, already used elsewhere
in the project. Unicode/undecodable pathname and output encoding limits are not
claimed fixed. No NUL path is possible at filesystem level.

Tests include newline/tab/escape/backslash/space names, ordering/count, root
exclusions, file symlink omission and unchanged file bytes/mtimes, plus137 root
selection/limit fixtures. No live data/index/write operation is performed.
