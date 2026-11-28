# Validator JSON file input

JSON serialization reads the existing three diagnostic files with jq `--rawfile`, then splits physical LF lines while discarding only the final terminator. Diagnostic data no longer becomes a process argument. This fixes the confirmed argument-size failure around 4000 table rows, which previously exited 126 without JSON. The tested 4000-row result emits all rows in order.

Field names, array types, diagnostic content/order, summary output, validation and exit policies are unchanged. Empty files become empty arrays; blank diagnostic lines and CR/control characters keep the prior jq raw-line behavior. This removes the serialization argv limit, not all large-input limits. jq still holds diagnostic text and arrays in memory; extraction, repeated resolver work, temporary disk use, traversal and concurrency limits remain. No universal capacity or performance guarantee is made.
