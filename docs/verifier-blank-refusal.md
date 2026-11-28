# Whitespace-only verifier refusal

Parent 333 commits verifier identities containing only spaces, NBSP, or EM/ideographic spaces and then omits the note from the unverified queue. Synthetic writes reproduced the exact blank parsed identity, status 0 and queue omission before repair.

After the existing UTF-8 and line-framing checks, the stamp now refuses a verifier whose Python strip() value is empty, returning 2 before reading or writing the note. It does not strip meaningful input: leading/trailing spaces around an actual identifier remain part of its exact string identity. The shell's existing explicit-empty-option fallback and omitted-option human/lev default are unchanged. Zero-width/non-whitespace invisibles remain accepted; this is a whitespace check, not verifier authentication or a display-spoofing boundary.

One new test covers eight inputs: four whitespace-only combinations, a meaningful identifier surrounded by spaces, zero-width space, empty option and omitted option. The body exists only in an untracked note. Refusals assert status/diagnostic, no stdout, unchanged bytes/inode/HEAD/index/status; positive controls assert parsed identity and commit with the private body retained. Parent 333 fails the four refusals, controls pass; candidate passes all eight. Existing framing refusal ordering and all earlier serialization/prewrite/Git behaviors remain. No fixture faults or candidate failures.

Full 317-module results: unittest 1,163 tests (2 skipped, 2 expected failures); pytest 1,160 passed, 2 skipped, 2 xfailed. Four partitions with inherited hook Git configuration unset. No live vault, rollout, push or publication. Independent exact-candidate review required before local adoption.
