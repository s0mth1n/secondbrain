# Verification fallback ambiguity

The final substring fallback in verify-note.sh now refuses multiple newline-separated matches with exit 2 and asks for an exact note path, before stamping or staging a note. Previously two matches silently verified and attempted to commit whichever find returned first. With 2000 matches, the echo/head pipeline instead aborted 141. Simply draining that pipeline would have enabled arbitrary verification at larger sizes, so this change deliberately refuses ambiguity rather than preserving first-match selection.

Unique substring fallback and an explicit exact path still work. Existing earlier category/exact-name precedence is unchanged and can still choose the first category match. The find call still suppresses errors; this is not a complete resolver redesign or traversal validation. A newline in a single filename can be conservatively treated as multiple matches; use an exact path. Existing verifier defaults, stamping behavior and commit behavior are unchanged. Caller compatibility changes intentionally for ambiguous substring inputs.

Focused tests cover 2 and 2000 matches with all note bytes unchanged, no Git index created, clear error 2 and no success stdout. Unique fallback and explicit path among two substring candidates remain usable. Baseline two-match silent stamp/commit and large-match 141 are retained. Tests operate only on synthetic temporary vaults; no live verification or user-account effects.

Full 256 modules, four partitions: unittest 1050 (318 + 294 + 227 + 211), 2 skipped, 2 expected failures. Pytest 1047 passed (316 + 295 + 227 + 209), 2 skipped, 2 xfailed. No assertion failures. No hooks, timers, concurrency, root deployment or live vault qualification.

## Wrapper and newline diagnostic qualification (271)

Repository execution caller search found the sb verify wrapper as the sole direct script caller. Its set -e propagates ambiguity exit 2. Actual synthetic wrapper runs confirm two matches and a single newline-bearing filename fallback return 2, empty stdout, unchanged note bytes and no Git index. Passing that newline-bearing exact path returns 0 and stamps/commits. No external callers are qualified.

The former diagnostic incorrectly asserted multiple notes for a single newline-bearing filename. It now says the substring match is ambiguous or includes a newline in its path, and asks for an exact path. It does not try to distinguish these cases or add newline-delimited path support. The conservative compatibility cost remains intentional. Earlier precedence and suppressed find errors remain unchanged.

Full 257 modules in four partitions: unittest 1051 (316 + 275 + 249 + 211), 2 skipped, 2 expected failures. Pytest 1048 passed (314 + 276 + 249 + 209), 2 skipped, 2 xfailed. Focused three tests pass. This is diagnostic and wrapper qualification, not live rollout or general verification-system completeness.
