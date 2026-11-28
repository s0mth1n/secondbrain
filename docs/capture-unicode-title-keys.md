# Unicode hard-title duplicate keys

Capture's hard-title duplicate check now keeps Unicode letters, numbers and
attached combining marks, using existing lowercase plus NFC canonical
normalization and collapsed punctuation/spacing. Its old ASCII-only key could
collapse unrelated Japanese or Hindi titles to an empty string and refuse a
legitimate reviewed capture. Indexed advisory checks and the authoritative
filesystem title scan under the write lock use this same corrected key.
Canonically equivalent composed/decomposed titles still collide as hard titles.

ASCII title keys, explicit slug/path collision rules, stale-index filesystem
recheck, force option and source read checks are unchanged. Unlike the separate
warning-only conflict audit, this write path retains its existing empty-key
collision behavior for symbol-only titles. No title is silently assigned a new
fallback, and no prior note or index row is rewritten merely by normalizing.

These are lexical title keys, not semantic identity. Accents stay significant;
joiners split words and leading unattached marks are omitted. There is no
transliteration, accent stripping, compatibility folding or full Unicode
casefolding. ASCII-only significant terms for optional similar-content FTS
suggestions are unchanged; this does not add multilingual advisory retrieval.
The correction can both stop false refusals between distinct non-ASCII titles
and detect canonical-equivalent duplicates previously missed. Review still
belongs to the caller; force does not certify distinct identity or source truth.
