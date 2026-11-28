# Validator table scan special files

The table scan opens each Markdown candidate with `O_NONBLOCK`, checks its opened descriptor with `fstat`, and refuses non-regular sources with exit 2 and no final summary/JSON. This prevents a no-link Markdown FIFO from blocking in the table phase. Every opened descriptor is closed, including refusal. Existing regular-file and symlink-to-regular-file behavior is retained; this is not a no-symlink policy.

This changes the table reader only. Ordinary `OSError` still follows the legacy skip behavior. Unreadable-directory traversal, extractor/resolver behavior, alias reads, replacement races, source containment and large inputs are not broadly solved. Nonblocking open is not a general guarantee against all device or filesystem stalls. Source/index contents are not changed. Successful JSON findings still exit zero and summary findings retain exit 1.
