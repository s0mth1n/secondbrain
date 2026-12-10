"""Validate and update the ingestion INDEX section, using literal project links.

Preflight is not a lock. Revalidate at update time and report late failures.
"""
from pathlib import Path
import os
import stat
import tempfile
import re
import sys
import unicodedata


def index_content(raw, name):
    text = raw.decode('utf-8')
    lines = text.splitlines(keepends=True)
    fence = None
    comment = False
    headings = []
    visible = []
    for i, line in enumerate(lines):
        value = line.rstrip('\r\n')
        if fence is None and (comment or '<!--' in value or '-->' in value):
            # Ignore comment-bearing lines entirely, including any same-line
            # Markdown. Reject malformed/nested boundaries rather than guess.
            rest = value
            while rest:
                if comment:
                    end = rest.find('-->')
                    nested = rest.find('<!--')
                    if nested >= 0 and (end < 0 or nested < end):
                        raise ValueError('INDEX.md has uncertain HTML comment boundaries')
                    if end < 0:
                        break
                    rest = rest[end + 3:]
                    comment = False
                else:
                    start = rest.find('<!--')
                    close = rest.find('-->')
                    if close >= 0 and (start < 0 or close < start):
                        raise ValueError('INDEX.md has uncertain HTML comment boundaries')
                    if start < 0:
                        break
                    rest = rest[start + 4:]
                    comment = True
            continue
        match = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', value)
        if match:
            marks = match.group(1)
            if fence is None:
                fence = (marks[0], len(marks))
            elif marks[0] == fence[0] and len(marks) >= fence[1] and not match.group(2).strip():
                fence = None
            continue
        if fence is None:
            visible.append(i)
        if fence is None and re.fullmatch(r' {0,3}## Active Projects[ \t]*', value):
            headings.append(i)
    if comment:
        raise ValueError('INDEX.md has an unclosed HTML comment')
    if len(headings) != 1:
        raise ValueError('INDEX.md requires exactly one unfenced ## Active Projects heading')
    if (name != name.strip() or any(ch in name for ch in '\r\n[]|#^\\')
            or '<!--' in name or '-->' in name
            or any(unicodedata.category(ch) in {'Cc', 'Zl', 'Zp'} for ch in name)):
        raise ValueError('Project name cannot be represented as an INDEX wikilink')
    position = headings[0]
    end = len(lines)
    for i in visible:
        if i > position and re.match(r'^ {0,3}#{1,2} ', lines[i]):
            end = i
            break
    link = f'- [[context/projects/{name}.md]]'
    # Only an exact literal item in the target section counts as present.
    for i in visible:
        if not position < i < end:
            continue
        value = lines[i].rstrip('\r\n')
        if value == link or value.startswith(link + ' '):
            return raw, False
    heading = lines[position]
    newline = '\r\n' if heading.endswith('\r\n') else '\n'
    if not heading.endswith('\n'):
        lines[position] += newline
    lines.insert(position + 1, link + ' - auto-ingested project' + newline)
    return ''.join(lines).encode('utf-8'), True


def replacement_metadata(path):
    if not path.parent.is_dir() or not os.access(path.parent, os.W_OK | os.X_OK):
        raise ValueError('INDEX.md parent requires write and search access for staged replacement')
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ValueError('INDEX.md must be a single-link regular file')
    if before.st_uid != os.geteuid() or not os.access(path, os.W_OK):
        raise ValueError('INDEX.md must be owned by this user and writable')
    if os.listxattr(path):
        raise ValueError('INDEX.md extended attributes require manual review before replacement')
    return before


def atomic_update(path, original, updated):
    before = replacement_metadata(path)
    fd, temporary = tempfile.mkstemp(prefix='.ingest-index.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchown(stream.fileno(), before.st_uid, before.st_gid)
            os.fchmod(stream.fileno(), stat.S_IMODE(before.st_mode))
        if Path(temporary).read_bytes() != updated:
            raise ValueError('Staged INDEX.md update could not be verified')
        current = path.lstat()
        # No lock: a concurrent change after this check can still be lost.
        if (current != before or path.is_symlink() or path.read_bytes() != original
                or os.listxattr(path)):
            raise ValueError('INDEX.md changed during update')
        os.replace(temporary, path)
        if path.read_bytes() != updated:
            raise ValueError('INDEX.md update could not be verified after replacement')
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def main():
    mode, filename, name = sys.argv[1:]
    path = Path(filename)
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError('INDEX.md must remain a regular non-symlink file')
        original = path.read_bytes()
        updated, added = index_content(original, name)
        if added:
            replacement_metadata(path)
        if mode == 'check':
            return
        if mode != 'update':
            raise ValueError('Unknown INDEX operation')
        if added:
            atomic_update(path, original, updated)
        print('[INFO] Added to INDEX.md' if added else '[INFO] Already listed in INDEX.md')
    except (OSError, UnicodeError, ValueError) as exc:
        print(f'[ERROR] {exc}', file=sys.stderr)
        raise SystemExit(2)


if __name__ == '__main__':
    main()
