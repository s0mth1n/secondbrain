# Context-pack link selection

`sb pack` no longer treats a filename substring as a link target or chooses the
first duplicate basename it encounters. Existing explicit file paths take
precedence. Otherwise a shorthand must match a unique filename, stem or
frontmatter wiki key, case-insensitively, within the existing brain scan.
An ambiguous shorthand is omitted with a diagnostic listing exact paths. The
pack can still succeed with that link omitted. Use an exact vault-relative path
to choose the intended note. Anchors and display aliases are removed before
selection. A missing qualified path does not fall back to a basename elsewhere.

The alias discovery pass is cached once per pack and examines a bounded header
prefix per Markdown candidate, not just the notes finally included. This adds
source reads/work and does not bound the total number of files scanned. Wiki
keys outside the opening complete frontmatter/header window are not discovered.
Complex YAML aliases, automatic identity inference and index-wide resolution
parity are not promised.

This is link selection, not a filesystem security change. Existing explicit
absolute/outside paths and symlink behavior remain; it does not add vault
containment or an adversarial path-race guarantee. Note reads and graph/output
budgets keep their prior limits. A chosen note is not evidence that its claims
are current or true.
