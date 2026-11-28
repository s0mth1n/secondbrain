# Boot title encoding and decoded controls

Candidate 311 is held and was never adopted. Independent QA found that a hand-edited JSON title containing a lone surrogate escape decoded into an unencodable Python string. The CLI opened and truncated existing BOOT_INDEX.md before encoding failed. Parent 310 displayed that escape literally and did not fail. New-note itself cannot supply this invalid Unicode input, but other writers or hand-edited notes can.

312 retains the ordinary quote/backslash repair, but accepts a decoded title only when it can be encoded as UTF-8. A lone high or low surrogate falls back to the existing literal quote-stripped source text. Valid surrogate pairs still decode to their Unicode character. This bounds the newly added decoding behavior without inventing replacement characters or discarding the note.

Catalog title display now replaces C0 controls, DEL, NEL, U+2028 and U+2029 with spaces. Parsed title identity keeps valid decoded controls; the catalog does not emit their raw bytes from title display. Actual LF catalog structure remains unchanged. Tabs, NUL, BEL and other controls formerly introduced by JSON decoding in held 311 no longer reach display raw. Other C1 characters, Markdown syntax, filename handling and non-title fields are unchanged. Final catalog stripping and empty-title fallback remain as documented for 311.

The CLI encodes the entire compiled string before opening BOOT_INDEX.md. This prevents an encoding error from truncating the old output, including an unexpected unencodable compiler result outside the title path. It is not an atomic replacement, crash-safe write or protection against I/O failure after opening; modes, symlink following and permission behavior are not redesigned.

## Verification

Three new tests cover four surrogate forms with real CLI writes and --check, every C0 byte plus DEL/NEL/U+2028/U+2029 (36 decoded controls), and an injected unexpected encoding failure preserving old output bytes, inode and mtime. Held 311 fails 30 assertions. The corrected ordinary-title tests from 311 remain passing, including real new-note all-five-type boot output and legacy parser fallback. No new fixture faults or candidate failures in 312 focused or full runs.

Full 295-module results: unittest 1,134 tests, 2 skipped and 2 expected failures; pytest 1,131 passed, 2 skipped and 2 xfailed. Inherited Git configuration unset for hook tests as before. Checkpoint preserves the held 311 candidate and all four original QA artifacts, including its newly found regression. Main remains adopted 310 until independent exact-candidate approval. No live vault, rollout, push or publication.
