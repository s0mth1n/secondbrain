# Historical state warnings in context packs

Context packs still traverse and display historical notes. A top-level simple
`truth_state` scalar equal to deprecated or superseded, after quote removal and
lowercasing, now produces the matching warning not to treat that concept as
current architecture. Deprecated content is not silently omitted; its links and
replacement notes can still be inspected. A custom state containing the word
superseded no longer receives a false superseded warning.

This is exact state-label display, not automatic source verification or a
validity decision. Missing, custom and active labels do not certify current
truth. Comments after whitespace outside matching quotes are supported. Hashes inside
quotes or without a separating space remain part of a custom value. Mismatched
quotes do not create a retired-state warning. Complex YAML, escaped quoted
scalars and duplicate state-key semantics are not added in this slice. Existing graph/path behavior and the full-response character
cap remain; truncation can omit content or warnings, so a truncated pack is not
a complete review of every traversed note.
