# Literal project selectors in indexed startup context

The indexed startup-context project selector is a literal substring, not a
SQLite LIKE pattern. A project named `ops%name` must not also select
`opsOTHERname`, and a literal `%` must not admit unrelated projects. Percent,
underscore and backslash are escaped before binding the existing LIKE query.
This is not a change to SQL parameterization or an SQL injection repair.

Existing lowercase/underscore normalization and version-base matching remain.
The existing 12 indexed-candidate bound, source-byte revalidation, active-state
rules and fallback behavior remain. This change does not add scope-only index
discovery, align every selector with fallback, resolve ambiguous project
identities, certify note truth or guarantee complete project recall.
