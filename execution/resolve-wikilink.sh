#!/usr/bin/env bash
# execution/resolve-wikilink.sh
# Resolve a wikilink to its file path using Obsidian-compatible priority resolution
# Usage: resolve-wikilink.sh "link target" [vault_path]

set -euo pipefail

LINK_TARGET="${1:-}"
REQUESTED_VAULT_PATH="${2:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
if [[ -n "$REQUESTED_VAULT_PATH" ]]; then
    VAULT_PATH="$REQUESTED_VAULT_PATH"
    if [[ -n "${SECOND_BRAIN_DIR:-}" && "$VAULT_PATH" == "$SECOND_BRAIN_DIR"/* ]]; then
        VAULT_ROOT="$SECOND_BRAIN_DIR"
    elif [[ "$(basename "$VAULT_PATH")" == "brain" ]]; then
        VAULT_ROOT="$(dirname "$VAULT_PATH")"
    else
        VAULT_ROOT="$VAULT_PATH"
    fi
else
    VAULT_ROOT="$VAULT_DIR"
    VAULT_PATH="${VAULT_DIR}/brain"
fi

if [[ -z "$LINK_TARGET" ]]; then
    echo "Usage: $0 \"link target\" [vault_path]" >&2
    exit 1
fi

# Ignore template placeholder and traversal links
if [[ "$LINK_TARGET" =~ \.\.\. || "$LINK_TARGET" = /* || "$LINK_TARGET" =~ (^|/)\.\.(/|$) ]]; then
    exit 1
fi

# Normalize target: strip .md extension if present
LINK_TARGET="${LINK_TARGET%.md}"
base=$(basename "$LINK_TARGET")
normalized="${LINK_TARGET//-/ }"

search_paths=("$VAULT_PATH")
if [[ "$VAULT_PATH" != "$VAULT_ROOT" ]]; then
    search_paths+=("$VAULT_ROOT")
fi

# One lookup pass per search root. User text is literal data, never a find
# pattern or a regular expression. Ambiguity is not absence (exit 2 vs 1).
python3 - "$LINK_TARGET" "${search_paths[@]}" <<'PYEOF'
import os
from pathlib import Path
import re
import stat
import sys

target, *roots = sys.argv[1:]
normalized = target.replace('-', ' ')
approved = [Path(root).resolve() for root in roots if Path(root).is_dir()]

class LookupError_(Exception):
    pass


def contained(path):
    try:
        real = path.resolve(strict=True)
        if not any(real.is_relative_to(root) for root in approved):
            return None
        info = real.stat()
        if not stat.S_ISREG(info.st_mode):
            raise LookupError_(f'Cannot verify non-regular lookup source: {path}')
        return real
    except FileNotFoundError:
        return None
    except (OSError, RuntimeError) as exc:
        raise LookupError_(f'Cannot inspect lookup source {path}: {exc}') from exc


def select(paths):
    matches = sorted({str(real) for path in paths if (real := contained(path)) is not None})
    if len(matches) > 1:
        print('Ambiguous target ' + repr(target) + ': ' + ', '.join(matches) + '. Use an exact vault-relative path.', file=sys.stderr)
        raise SystemExit(2)
    if matches:
        print(matches[0])
        raise SystemExit(0)


def head(path, limit=4096):
    real = contained(path)
    if real is None:
        return ''
    fd = None
    try:
        fd = os.open(real, os.O_RDONLY | os.O_NONBLOCK | getattr(os, 'O_NOFOLLOW', 0))
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise LookupError_(f'Cannot read non-regular lookup source: {path}')
        current = real.stat()
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise LookupError_(f'Lookup source changed during inspection: {path}')
        with os.fdopen(fd, 'r', encoding='utf-8', errors='ignore', closefd=False) as stream:
            return stream.read(limit)
    except OSError as exc:
        raise LookupError_(f'Cannot read lookup source {path}: {exc}') from exc
    finally:
        if fd is not None:
            os.close(fd)


def files(root):
    result = []
    def failure(exc):
        raise LookupError_(f'Cannot scan lookup directory: {exc}')
    for directory, dirs, names in os.walk(root, onerror=failure):
        dirs[:] = sorted(dirs)
        for name in sorted(names):
            if name.lower().endswith('.md'):
                result.append(Path(directory) / name)
    return result


try:
    for root_arg in roots:
        root = Path(root_arg)
        if not root.is_dir():
            continue
        if '/' in target:
            select([root / (target + '.md')])
            # Qualified requests never borrow another basename or title.
            continue
        candidates = files(root)
        select([p for p in candidates if p.name == target + '.md'])
        select([p for p in candidates if p.name.lower() == (target + '.md').lower()])
        metadata = []
        headings = []
        normalized_titles = []
        for path in candidates:
            if any(part.startswith('.') for part in path.relative_to(root).parts[:-1]):
                continue
            text = head(path)
            match = re.match(r'^---\n(.*?)\n---', text, re.DOTALL)
            if match:
                for line in match.group(1).splitlines():
                    key, sep, value = line.strip().partition(':')
                    if not sep:
                        continue
                    value = value.strip().strip('"\'').lower()
                    if key in ('wiki_key', 'title') and value == target.strip().lower():
                        metadata.append(path)
                    if key == 'aliases':
                        aliases = [a.strip().strip('"\'').lower() for a in value.strip('[]').split(',')]
                        if target.strip().lower() in aliases:
                            metadata.append(path)
                    if key == 'title' and value == normalized.strip().lower():
                        normalized_titles.append(path)
            if any(re.fullmatch(r'#\s+(.+?)\s*', line) and re.fullmatch(r'#\s+(.+?)\s*', line).group(1).strip().lower() == target.lower() for line in head(path, -1).splitlines()):
                headings.append(path)
        select(metadata)
        select(headings)
        select([p for p in candidates if p.name.lower() == (normalized + '.md').lower()])
        select(normalized_titles)
except LookupError_ as exc:
    print(str(exc) + '; target resolution unverified.', file=sys.stderr)
    raise SystemExit(3)
raise SystemExit(1)
PYEOF
