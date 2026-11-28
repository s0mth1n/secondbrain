# Capture metadata validation

Generic store capture validates title and tags before index setup, locks or
canonical writes. Values must be strings (tags a list/tuple of strings) without
line breaks/control characters. It tests the unchanged scaffold fragment with
PyYAML safe_load and requires the same scalar string values, then checks the
unchanged indexer/dedup line-parser behavior too. No escaping or sanitizing is
performed; accepted values keep their old bytes. PyYAML is already a declared
project dependency and is now required by store capture. Missing dependency
raises an explicit pre-write ValueError, not an unsafe fallback.

Examples that survive both contracts remain accepted: apostrophes inside a
title, Unicode, colon/hash punctuation in the quoted title, spaces/slashes in
tags, tag foo:bar, internal quotes or backslashes in plain tags where YAML and
the line parser preserve them. A malformed or lossy representation is refused:
unescaped double quotes/backslash escapes in titles, trailing title quote marks
stripped by the legacy parser, newline field injection, numeric/boolean/null
plain tags, YAML collection/map/alias tags, comments that truncate a tag and
leading dash/quote/space shapes stripped by the legacy tag parser.

This deliberately does not rewrite indexer/dedup scalar decoding or migrate old
notes. Some previously accepted values now fail because they generated invalid
YAML or disagreed across readers. Error messages ask for representable values;
they do not silently replace punctuation or promote a different title. Existing
empty-title defaulting still derives the slug title. Force cannot bypass invalid
metadata. Body text remains unrestricted by these metadata checks.

CLI and MCP use their existing validation error paths. Harness promotion runs
the same metadata check before creating a one-use claim, so a known pre-write
validation refusal does not strand the capture in ambiguous recovery state.
Capture review retains its existing narrower title guard; this change does not
relax it or authenticate approval. No sidecar cleanup, background job, rollback
or automatic retry is added.
