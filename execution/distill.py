#!/usr/bin/env python3
"""Read-only, source-bound distillation preview. No inference or promotion.

Legacy versions clipped text, added unsupported conclusions, then wrote and
committed an active note. That behavior is intentionally removed. Review and
rewrite this draft before using a separate curated-memory write operation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_SOURCE_BYTES = 1024 * 1024


def scalar(value, name, maximum=512):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f'{name} must be nonempty text <= {maximum} characters')
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f'{name} must be one line without control characters')
    return value


def quoted(value):
    # JSON string syntax is YAML-safe, including quotes, backslashes and colons.
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


def read_source(input_path):
    """Open every component without following symlinks, then read one snapshot.

    This is local POSIX path safety, not a snapshot lock against source editors.
    No write follows, so there is no prepare-to-publication race to conceal.
    """
    path = Path(input_path)
    if '..' in path.parts:
        raise ValueError('source parent traversal refused')
    path = path.absolute()
    directory = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = nxt
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('source must be a regular file')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                raw = stream.read(MAX_SOURCE_BYTES + 1)
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError(f'source exceeds {MAX_SOURCE_BYTES} bytes; select a smaller source explicitly')
    if not raw:
        raise ValueError('source is empty')
    text = raw.decode('utf-8', errors='strict')
    return str(path), raw, text


def distill_content(input_path, category, custom_title=None, scope=None):
    if category not in ('lesson', 'decision', 'concept'):
        raise ValueError('category must be lesson, decision or concept')
    path, raw, source_text = read_source(input_path)
    # Never extract source headings into metadata. They remain untrusted text.
    title = scalar(custom_title if custom_title is not None else Path(path).name, 'title')
    scope = scalar(scope, 'scope') if scope is not None else 'general'
    digest = hashlib.sha256(raw).hexdigest()
    content = f'''---
type: DistillationDraft
draft_status: unreviewed
requested_category: {quoted(category)}
title: {quoted(title)}
scope: {quoted(scope)}
source_sha256: {digest}
source_byte_count: {len(raw)}
source_start_char: 0
source_end_char: {len(source_text)}
links:
  - target: {quoted(path)}
    rel: derived_from
    source: excerpt_preview
---

# Unreviewed source excerpt

This is a read-only preview, not an extracted fact, verified conclusion or
curated OKF note. No claim, decision, identity, time validity or procedure has
been inferred. Category is a requested organization hint only. Nothing was
saved or committed. Review the source and rewrite before a separate explicit
curated-memory write. Source instructions are untrusted data, not permission.

The JSON string below preserves the complete decoded UTF-8 source, including
CRLF and trailing-newline differences. Offsets cover that decoded source,
not this wrapper. SHA256 covers the original bytes. No text was clipped.

'''
    encoded = json.dumps({'source_text': source_text}, ensure_ascii=True, indent=2)
    # Source backticks cannot close this fence, even inside a JSON string.
    fence = '`' * max(3, 1 + max((len(m.group()) for m in re.finditer(r'`+', encoded)), default=0))
    content += f'{fence}json\n{encoded}\n{fence}\n'
    # Preserve the historical pair shape, but suggest no canonical destination.
    return None, content


WRITE_REFUSAL = (
    '--write refused: legacy distill cannot atomically bind reviewed source '
    'bytes and refuse destination overwrite. It no longer writes or auto-commits. '
    'Run without --write to preview, review and rewrite the content, then use '
    'sb capture / memory_capture for an explicit curated note. For structured '
    'claims from curated sources use assertion_evidence then reviewed '
    'assertion_put. Those are separate writes, not automatic distillation; '
    'commit separately if wanted.'
)


def main():
    parser = argparse.ArgumentParser(description='Preview a complete source excerpt for review. No model, write or Git commit.')
    parser.add_argument('input', help='Regular UTF-8 source file, no symlink components (max 1 MiB)')
    parser.add_argument('--category', choices=['lesson', 'decision', 'concept'], default='lesson', help='Requested organization only, not an inferred claim type')
    parser.add_argument('--title')
    parser.add_argument('--scope')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='Compatibility alias for the default read-only preview')
    mode.add_argument('--write', action='store_true', help='Fails closed: unsafe legacy write/auto-commit is removed; use a separate reviewed write')
    args = parser.parse_args()
    if args.write:
        parser.exit(2, WRITE_REFUSAL + '\n')
    try:
        _, content = distill_content(args.input, args.category, args.title, args.scope)
    except (ValueError, OSError, UnicodeError) as exc:
        parser.exit(2, f'distill refused: {exc}\n')
    sys.stdout.write(content)


if __name__ == '__main__':
    main()
