# Ambiguous source-note shorthand is refused

The suggester's fallback source lookup previously returned the first filename
whose stem equaled or ended with the requested basename. Two matching source
notes therefore selected whichever path `os.walk` yielded first. A suggestion
run could concern the wrong note, and an explicitly requested auto-wire could
receive that wrong source path.

Fallback now collects matches and refuses more than one with a path list and an
instruction to use an exact vault-relative path. CLI handles that ValueError
through its existing fail-loud path. Absolute/existing vault-relative paths,
extension omission, a unique legacy suffix match and missing-target behavior
remain. An exact stem and a dated suffix match together are still ambiguous;
no new precedence rule silently selects one. The shared wikilink resolver
already treats ambiguity as distinct from absence, supporting this refusal.

This is source selection only, not a containment, symlink, concurrent filesystem
or complete resolver redesign. Legacy suffix matching and absolute source paths
remain, including their existing limits. No title/wiki_key lookup is added.
Query/rank/cap/predicate and auto-wire planning/commit code are unchanged. Tests
exercise direct lookup order reversal and real read-only CLI refusal and explicit
path success. No auto-wire or live source/index mutation is performed.
