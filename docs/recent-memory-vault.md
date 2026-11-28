# Recent notes use the selected vault

recent_memory.sh now uses SECOND_BRAIN_DIR when nonempty, otherwise the parent
of its actual installed script (resolving a symlink), matching the unified CLI's
vault selection. It previously always scanned HOME/secondbrain, silently showing
another vault or failing despite an explicit selected vault. A missing selected
vault fails rather than falling back elsewhere. This intentionally changes the
default from HOME/secondbrain to the installed repository; set SECOND_BRAIN_DIR
to the old location when that is desired.

Focused qualification also exposed an existing pipefail/head issue: limit0
could exit141 from upstream SIGPIPE. The limit stage now consumes the sorted
stream with awk, avoiding early pipe closure for any limit. This still scans
and sorts all files, as the previous pipeline did. Numeric digits-only validation
is retained; excessively large digit values now behave as oversized limits
rather than head's out-of-range error. This is disclosed behavior change.

Discovery and output format are otherwise unchanged: all Markdown under the
selected root except .tmp/.git, newest mtime first. This is not curated recall:
it still includes docs/raw/generated notes, and pathname-newline/line-oriented
stat parsing and GNU tool assumptions remain. No new sb command is added.
Tests cover explicit/default/symlink roots with spaces, wrong HOME decoys,
missing-root no fallback, invalid limit and zero. No refresh/index/write effects.
Initial focused failure is retained; no claim that this fixes all path handling.
