# Literal quotes in extractor CSV

The extractor's CSV output now doubles embedded double quotes in each field.
Fields remain quoted and records retain LF line endings. This lets a standard CSV
reader recover source paths, targets and aliases containing quotes/commas rather
than rejecting malformed CSV. Newlines inside source filenames remain inside the
quoted field. Directory headers are unchanged. Ordinary rows without quotes
retain identical output bytes.

This is output serialization only. Link parsing, section/block field meanings,
JSON/detailed/simple outputs, fence handling, format validation and graph/index
behavior are unchanged. The extractor still reads wikilinks line by line, so this
is not support for multiline Markdown links. No source or index writes are added.
Tests use Python's strict standard CSV reader on real shell output, including
quoted paths/targets/aliases and path newlines, plus ordinary-byte and header
controls. No spreadsheet formula neutralization or schema change is claimed.
