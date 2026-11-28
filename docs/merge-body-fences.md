# Keep body separators during frontmatter merges

The merge driver's body extractor counted every standalone --- line, then printed only while the count was two. A thematic separator in the body raised the count again and silently dropped that separator and every following line. An identical ancestor/ours/theirs input returned 0 with the body truncated. Conflicting edits after that separator were also discarded with false-clean rc0.

The extractor now skips the opening fence and first closing fence, then prints every remaining line without interpreting later --- lines. It leaves frontmatter parsing, YAML merge policy, body merge algorithm and output assembly unchanged.

Focused controls cover identical bodies with one/multiple thematic separators and fenced-code --- lines, body starting with a separator after frontmatter, non-frontmatter bodies, disjoint edits before and after a separator, and conflicting edits after it. Candidate identical outputs are exact, disjoint edits both survive, and the conflict now returns 1 with both versions in markers. Baseline loses trailing text, loses the post-separator disjoint edit, and falsely returns clean for the conflict. No live files or Git merges were run; the actual driver ran directly against synthetic file inputs.

Initial control combined a title change on one branch with a body change on the other and expected a clean merge. Existing conservative frontmatter policy returns a title conflict in both baseline and candidate. That failed expectation and both logs are retained; it is not claimed fixed. The body-only disjoint control was then used to isolate this repair. No broader YAML correctness, CRLF, malformed/missing fences, output aliasing, resource failures, root deployment, concurrency, Git driver installation or hooks qualification is implied.

Full 260 modules in four partitions: unittest 1058 (279 + 355 + 220 + 204), 2 skipped, 2 expected failures. Pytest 1055 passed (277 + 354 + 220 + 204), 2 skipped, 2 xfailed. Focused three tests pass. No remaining candidate assertion failures.
