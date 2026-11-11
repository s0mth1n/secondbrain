# ContextPack must honor the selected vault

2026-11-11. Baseline a55da83. Small existing-contract repair, no retrieval policy changes.

`sb pack` delegates to `context-pack.sh`. The script resolved relative start paths and linked notes against hardcoded `HOME/secondbrain`, ignoring `SECOND_BRAIN_DIR`. In a synthetic two-vault reproduction, selecting another vault still returned the home vault's start and neighbor notes. An absolute start in the selected vault avoided the wrong start but still followed its `neighbor` link into the home vault. A missing selected start silently succeeded using the other vault's same-named note.

The script now takes its vault root from `SECOND_BRAIN_DIR`, or its own repository directory when unset, consistent with the other executable helpers. Both relative start resolution and graph traversal use that same root. Absolute start paths continue to work. A vault path containing spaces is covered. No new flag or dependency, index rebuild, saved-note change or history mutation is introduced.

Four original regression tests fail on the baseline and pass with the change: real `sb pack` relative start, absolute start plus linked-note traversal, direct script with no environment override, and missing selected start with a same-named home note. Both vaults are disposable synthetic fixtures with different markers; no personal files are read. Other traversal behavior, basename ambiguity, absolute link support and token-budget heuristics are unchanged. This is selected-vault consistency, not a complete filesystem confinement or graph-resolution audit.
