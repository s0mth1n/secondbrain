# Validator final scan source

`validate-wikilinks.sh` checks that its final selected scan path is a file or directory before creating temporary work or running checks. A missing default `brain` path or unsupported source such as a FIFO exits 2 with a short error and no successful audit output. Previously a missing default could print an extractor error yet return zero and report all wikilinks valid.

Existing explicit nonexistent-path diagnostics and argument-selection order are unchanged. An explicit valid file/directory can still override a missing default. An empty existing directory remains a clean scan. This does not protect against source replacement after the check, establish readability of all descendants, or fix downstream extraction/resolution failure handling. Existing JSON finding-sensitive behavior is unchanged: JSON findings are arrays and successful JSON emission still exits zero even with findings; summary mode keeps its existing findings exit policy.
