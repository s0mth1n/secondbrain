# Startup tag-field matching

When startup context falls back to source files, project tags now come only
from the top-level `tags:` field. Plain scalars, simple inline lists, block lists and quoted items work.
Trailing comments outside quoted items are removed; quoted commas and comment
characters stay within their tag rather than splitting into extra tags. An unrelated dashed frontmatter list no longer counts as tags.
Changed-source revalidation uses the same tag reader.

This is a small supported-list parser, not general YAML. Anchors, aliases, nested collections, multiline scalars, multiline flow lists,
non-JSON double-quoted escapes and duplicate-key semantics are not promised.
Unsupported or malformed forms can be omitted. Nested `tags:` mappings are not top-level tags.
Project matching remains substring-based with existing normalization, not
subject identity or verified relevance. Scope parsing is unchanged. Unchanged
indexed rows still use existing indexed metadata, while fallback discovery and
changed-source discovery retain their existing differences and bounds.

The correction can add previously missed tagged notes and omit notes previously
selected only by another list. No source note, truth state, index schema or
startup token budget is changed.
