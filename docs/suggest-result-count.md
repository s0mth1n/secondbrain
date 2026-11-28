# Negative suggestion counts are invalid

Negative --top-k previously passed through to Python slicing, so -1 could return
all but the last candidate in the up-to-30-row shortlist. This also affected
plans requested through auto-wire. The CLI now rejects negative counts with
argparse exit2 before database/source access or --all scanning. Direct
suggest_for_note calls raise ValueError before source access when top_k is
negative. Zero still returns no suggestions; positive counts keep their prior
behavior and shortlist cap.

This is an input-boundary fix, not ranking or edge-semantic change. Integer parsing
at the CLI is unchanged, so noninteger strings are already invalid. Direct API
noninteger/type validation is not expanded. --min-links semantics are unchanged.
Tests cover negative direct calls (including absent source), ordinary/--all and
auto-wire dry-run CLI refusals, zero/positive direct and CLI counts, and unchanged
vault/index bytes. No actual auto-wire or live data mutation is performed.
