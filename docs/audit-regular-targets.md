# Typed-edge targets must be observed regular files

A directory named target.md previously satisfied both basename and qualified-path target checks, so an edge with no note file could pass the audit. The basename inventory now keeps observed file targets only; qualified targets must also be observed files in addition to their existing suffix and resolved-containment checks. Missing or nonregular targets use the existing target-not-found policy warning and exit 1. Source nonregular-file refusal remains unchanged.

This is an observed type check, not a race-free filesystem guarantee. Regular-file symlinks retain existing behavior: basename inventory can include them without containment validation, while qualified targets use existing resolved containment. No general ambiguity, case, path authority, scan or YAML policy is changed.
