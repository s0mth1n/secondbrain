# Literal simple-format targets

Simple wikilink output previously passed the target to echo, so targets such as -n, -e, -E and -ne were interpreted as options and lost or emitted as blank lines. It now prints the target literally with printf and one newline. This does not change target parsing, alias/section splitting, code-fence handling or other output formats. Simple output remains line-delimited and cannot distinguish an embedded newline in a target; no generalized filename or framing policy is added.
