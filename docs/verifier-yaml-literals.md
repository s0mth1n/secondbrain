# YAML-safe verifier literal characters

Parent 332 serializes verifier strings as JSON with ensure_ascii=False, but JSON permits literal characters that YAML rejects even inside double quotes. Synthetic writes reproduced status-0 committed YAML parse errors for C1 U+0080/U+009F and U+FFFE/U+FFFF. U+FDD0 and an emoji retained exact identity as controls.

After JSON quoting, the writer now replaces literal C1 characters and BMP U+FFFE/U+FFFF with YAML-compatible backslash-u escapes. This preserves their parsed string identities without silently dropping or normalizing input. Existing C0/DEL/NEL/LS/PS framing refusals remain, and invalid UTF-8 refusal/prewrite encoding remain. Valid astral characters stay literal: blanket JSON ensure_ascii=True would emit surrogate-pair escapes, which YAML does not combine into one astral scalar character. Literal user text containing backslash-u is already JSON-escaped and remains distinct.

This is a bounded writer scalar fix, not verifier authentication, full YAML validation of the note or a new parser. Whitespace-only identity, accepted display invisibles, legacy metadata replacement/classifier rules and path/IO/crash/race limits remain. File write and Git partial-effects semantics are unchanged.

One new test covers 39 values: all 31 accepted non-NEL C1 characters, U+FFFE/U+FFFF, emoji, another astral character, U+FDD0, literal backslash-u, quote/backslash and Japanese text. It asserts parsed string identity, escaped representation for disallowed literals, retained state/body, exact committed bytes and stamp/list integration. Parent 332 fails for the disallowed literal cases; candidate passes all 39. No fixture faults or candidate failures.

Full 316-module results: unittest 1,162 tests (2 skipped, 2 expected failures); pytest 1,159 passed, 2 skipped, 2 xfailed. Four partitions with inherited hook Git configuration unset. No live vault, rollout, push or publication. Independent exact-candidate review required before local adoption.
