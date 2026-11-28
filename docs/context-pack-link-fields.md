# Context-pack link fields

The simple frontmatter `links:` reader now keeps each list record separate.
It recognizes exact `target:` and `rel:` keys at the record's field indentation,
not those words inside comments, labels or lookalike keys. A record without a
relation still contributes its target. Relation-before-target records also work.
Nested fields and unrelated top-level lists do not supply a link target.

The supported form is a block list of simple records, including indentless
lists, simple quoted values and whitespace-separated trailing comments. This is
not full YAML: flow mappings, multiline values, escaped quoted scalars, aliases,
anchors, duplicate keys and malformed indentation are not promised. Existing
substring-based relation prioritization is unchanged, not an ontology check.
No automatic relation inference is introduced.

This changes which links are selected, not source truth, active eligibility,
path containment or graph/output limits. An absent or unsupported link can be
omitted while the pack still succeeds. Existing exact/unique alias resolution
and ambiguity diagnostics remain.
