# Installed context helper, selected capsule data

context.py now runs its sibling installed context-capsule.sh and explicitly
passes its selected VAULT_DIR as SECOND_BRAIN_DIR. Previously it looked for code
inside the selected data vault. A data-only vault with JSON/YAML project capsules
silently lost the project section because the fallback read only Markdown.
The installed helper can now render all of its existing capsule formats against
the selected data vault. A helper placed in that data vault is no longer executed
by this context path, an intentional routing change for customized deployments.

The --no-relay and literal project operand boundary remain. Missing capsule still
returns empty. Existing helper parse/format/budget behavior is reused, not changed;
final context budget still applies. If installed helper is absent/nonzero, the
existing Markdown fallback remains. No new JSON/YAML parser or path validation
is added, no capsule synthesis/repomap expansion claimed, no live refresh.

Tests cover selected data-only JSON/YAML/Markdown, missing capsule, a decoy
vault-local executable, and actual context CLI output. This does not qualify
external installer behavior, alternate custom executable layouts, or all wrapper
entrypoints. Existing executable permission/Python/shell dependencies remain.
