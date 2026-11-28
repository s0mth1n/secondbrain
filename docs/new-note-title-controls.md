# Refuse control-bearing explicit note titles before writes

Actual307 synthetic newline, BEL and Unicode-line-separator titles all returned0 and committed with altered/invalid YAML and broken heading/index framing. Earlier298QA independently noted this residual. Assessment retained, no live vault touched.

308 checks explicit title text before destination/lock/note/index mutations and refuses2 if it contains C0 controls, DEL, NEL, U+2028 or U+2029. This follows the existing store capture control policy rather than inventing transformed title text. Tabs/newlines are refused too, even where YAML itself might preserve them, because the title is shared by single-line heading/table renderers. Empty title still uses the safe-slug fallback.

Two tests cover45cases: all31non-NUL C0 controls plus DEL/NEL/U+2028/U+2029; newline across the other4types; six ordinary/quote/backslash/Unicode/padding/bracket controls. Refused cases have2/empty stdout/clear diagnostic, no lockstate/note creation, unchanged HEAD/Git stage/status/INDEX/BOOT; accepted titles parse to exact literals and commit cleanly. NUL cannot travel in process argv and is not claimed tested. Baseline307 fails refusal assertions; candidate passes. Full291modules1125unittest1122pytest passed,2expectedfailures/xfails and2pytestskips. No candidate failures, fixture faults or timeouts. Git-config exclusion unchanged.

Intentional compatibility cost: formerly accepted control-bearing explicit titles now refuse before writing, including horizontal tab. This adds one Python process to preflight, including duplicate invocations; unavailable Python now refuses2 before mutation instead of failing later. It is not full Unicode/YAML/Markdown validation. C1 controls other than NEL, tags/project values, table/wiki delimiters, slug defaults, dates/provenance and body framing remain. Destination/parent/lock checkthenuse and Git/postcheck partial effects remain. No live vault, rollout, hooks/timers or publication.

QA307 compatibility carried: accepted LOCAL only, write-only0200 lock now fails without note/index/HEAD mutation; ordinary writer0600/store read-write behavior motivated acceptance, not an unchanged-behavior claim.
