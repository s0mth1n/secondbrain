# Validator extractor failures

Explicit failure of either wikilink extractor call now exits 2 without a clean summary or JSON object. This includes a missing executable, nonzero exit and nonzero exit after partial output. The first extraction runs in the foreground into the existing temporary directory, then sorting runs separately. Detail extraction errors are no longer treated as an empty alias result. Normal temporary cleanup still runs.

Successful extraction keeps existing content/order, validation rules and output formats. JSON findings still exit zero; summary findings keep their prior exit policy. The first pass now stores its full raw output in a temporary file, adding temporary disk use proportional to that output. This does not detect read errors the extractor itself silently ignores, guarantee complete directory traversal, prevent replacement races, or fix resolver failures/ambiguity, grammar, large-input limits or performance. No source or index write is introduced.
