# Unicode lexical title queries

Suggestion title terms now accept Unicode letter runs with attached combining
marks, NFC-normalized after lowercase, rather than ASCII letters only. Untagged
Cyrillic, Greek, CJK and Devanagari titles can therefore supply lexical FTS query
terms. Accented Latin words remain whole rather than matching ASCII fragments.
This intentionally changes recall and ranking where these terms become queries.
No translation, language-aware segmentation or semantic-similarity claim.

The existing minimum3-code-point length, English stop words, first6 title terms,
first4 tags, deduplication, NUL omission and eligible30 FTS window remain. Whole
word tokens containing digits or underscores are rejected, preserving the prior
ASCII word-boundary behavior. Short two-character words remain omitted. Joined
CJK runs remain a single phrase; SQLite tokenization still determines matches.
Source title metadata and stored index text are unchanged. No casefolding or
accent removal is added here; FTS may have its own normalization.

Initial local draft split mixed ASCII identifiers at digits/underscores, contrary
to the prior regex. Caught before qualification and corrected to reject those
whole tokens. Initial passing focused run retained as incomplete evidence, not
proof of compatibility. Tests cover real untagged Unicode indexes, normalized
accent forms, attached marks, ASCII punctuation and identifier rejection. No live
refresh, writer or inferred-link persistence changes.
