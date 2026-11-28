# Placement gate filename framing

The staged-addition and `--all` placement checks read NUL-delimited Git paths. Unicode, tabs, newlines, quotes and backslashes in allowed note paths no longer turn Git's quoted display names into false placement violations. The allowed root documents/directories, staged-addition filter and deliberate bypass policy are unchanged. Forbidden paths remain forbidden.

A temporary file carries the NUL stream so a failed Git command still fails the check instead of being hidden behind process substitution. The file is removed on normal exit, including Git failure and policy failure. This adds a small temporary-file dependency; an uncatchable process kill may leave a file. Git index and source files are not changed. Human-readable violation output still prints literal filenames and can span multiple lines for a newline-bearing name.
