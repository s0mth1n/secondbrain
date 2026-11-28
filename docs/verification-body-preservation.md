# Preserve Markdown body while stamping

Verification previously applied strip() to the decoded body, removing leading blank lines and indentation and trailing spaces. This could turn indented code into prose or remove a Markdown hard break. Reproduction retained in verify-body-whitespace-assessment.log.

The replacement now carries the decoded body unchanged, including an empty body, a whitespace-only body and absence of a final newline. Frontmatter formatting remains as before. Eight synthetic Git fixtures assert exact decoded-body identity, updated verifier, one note-only commit, clean status and unchanged inode.

This is not raw-byte preservation for every encoding or newline style: Python text-mode newline decoding and writing remain unchanged. It is not an atomic or transactional writer, path containment, symlink protection, concurrency control or identity authentication. Prior residuals remain, including the 335 subdirectory symlink rc128-to-rc0 difference and root-cwd parity control. Existing empty trailing --by defaults and leading empty --by rc1 remain distinct.
