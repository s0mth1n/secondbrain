# Unicode lexical capture suggestions

Capture's advisory similar-content probe now extracts lowercase Unicode words
with attached combining marks and NFC canonical normalization, rather than
ASCII fragments only. This lets a new Hindi or Japanese title share a lexical
query term with an indexed curated note. Exact title keys and all hard duplicate
refusals, force/slug rules, source checks and capture locking are unchanged.

The existing minimum length is four Unicode code points after normalization,
not four graphemes or a language-aware significance estimate. At most eight
unique terms, in title order, enter the same OR FTS query. Short words remain
omitted, including short Chinese/Japanese titles; no dictionary segmentation,
translation, transliteration, compatibility folding or semantic matching is
added. Combining marks can count toward that length. SQLite's own tokenization
and stemming determine actual FTS matches, not this scanner alone.

Suggestions remain advisory and can be unrelated. Rank is position, not a
confidence score or proof of duplicate identity, usefulness or source truth.
The existing SQL result cap and post-selection curated/hard/excluded-path
filtering remain, so non-curated candidates can still consume the window.
There is no refill, no index mutation and no suggested-content creation. Missing
indexes still return no similar-content candidates. No representative quality
or general multilingual recall guarantee is claimed.
