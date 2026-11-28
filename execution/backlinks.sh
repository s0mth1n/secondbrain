#!/usr/bin/env bash
# Query incoming links for one exact or uniquely identified note.
set -euo pipefail
TARGET="${1:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
if [[ -z "$TARGET" ]]; then
    echo "Usage: $0 <slug_or_note_path>" >&2
    exit 1
fi
python3 - "$VAULT_DIR" "$TARGET" <<'PYEOF'
import os
from pathlib import Path
import re
import sqlite3
import sys

vault, query = sys.argv[1:3]
vault = os.path.abspath(vault)
db = Path(vault) / '.secondbrain/vault.fts5.db'


def clean(value):
    value = value.strip().strip('[]"\'').strip()
    value = value.split('|', 1)[0].split('#', 1)[0].strip()
    if not value or '\\' in value:
        raise ValueError('Unsupported note path: ' + repr(value))
    # Lexical path normalization preserves identity. It is not a symlink or
    # concurrent filesystem-containment guarantee.
    if os.path.isabs(value):
        absolute = os.path.normpath(value)
        if os.path.commonpath((vault, absolute)) != vault:
            raise ValueError('Note path is outside the selected vault: ' + repr(value))
        value = os.path.relpath(absolute, vault)
    else:
        value = os.path.normpath(value)
    if value == '..' or value.startswith('../') or value == '.':
        raise ValueError('Note path is outside or does not identify a note: ' + repr(value))
    return value


def candidates(value, paths):
    value = clean(value)
    if not value:
        return []
    for exact in (value, value if value.endswith('.md') else value + '.md'):
        if exact in paths:
            return [exact]
    ext = value if value.endswith('.md') else value + '.md'
    return sorted(p for p in paths if p.lower() == ext.lower() or p.lower().endswith('/' + ext.lower()))


def select(value, paths):
    matches = candidates(value, paths)
    if len(matches) > 1:
        raise ValueError('Ambiguous note ' + repr(clean(value)) + ': ' + ', '.join(matches) + '. Use an exact path.')
    return matches[0] if matches else clean(value)


def graph_result():
    if not db.is_file():
        return None
    try:
        with sqlite3.connect(db.absolute().as_uri() + '?mode=ro', uri=True) as conn:
            nodes = dict(conn.execute('SELECT path,title FROM nodes'))
            target = select(query, nodes)
            rows = conn.execute('SELECT source_path,rel,target_path FROM edges WHERE target_path=? AND source_path!=?', (target,target)).fetchall()
        return target, nodes.get(target) or Path(target).stem, rows
    except (sqlite3.Error, OSError):
        return None


def filesystem_result():
    ignored = {'.git','.venv','.tmp','node_modules','.secondbrain','.obsidian'}
    files = []
    for root, dirs, names in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in ignored and not d.startswith('.')]
        for name in names:
            if name.endswith(('.md','.yaml','.json')):
                path = Path(root) / name
                files.append((path, os.path.relpath(path,vault)))
    paths = {rel for _,rel in files if rel.endswith('.md')}
    target = select(query, paths)
    found = []
    for path,rel in sorted(files):
        if rel == target:
            continue
        try:
            content = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        matches = []
        for number,line in enumerate(content.splitlines(),1):
            raw = re.findall(r'\[\[([^\]\n]+)\]\]', line)
            raw.extend(re.findall(r'target:\s*["\']?([^"\'\n]+)', line))
            for value in raw:
                try:
                    possible = candidates(value, paths)
                except ValueError:
                    continue
                if len(possible)>1:
                    if target in possible:
                        raise ValueError('Ambiguous incoming link in ' + rel + ':' + str(number) + '. Use an exact target path.')
                    continue
                resolved = possible[0] if possible else clean(value)
                if resolved == target:
                    matches.append((number,line.strip()))
                    break
        if matches:
            found.append((rel,matches))
    return target,found


try:
    result = graph_result()
    if result is not None:
        target,title,rows = result
        print(f'# Backlinks for: [[{title}]] (via SQLite Graph)\n')
        by_src = {}
        for src,rel,tgt in rows:
            if src not in by_src:
                by_src[src] = {}
            if tgt not in by_src[src] or (by_src[src][tgt]=='wikilink' and rel!='wikilink'):
                by_src[src][tgt] = rel
        if not rows:
            print(f'No incoming backlinks found for {target!r}.')
        else:
            count = sum(len(v) for v in by_src.values())
            print(f'Found {count} referencing edge(s) across {len(by_src)} note(s):\n')
            for src in sorted(by_src):
                print(f'- **{src}**')
                for tgt,rel in sorted(by_src[src].items()):
                    print(f'    Relation: `{rel}` ──► `{tgt}`')
                print()
    else:
        target,found = filesystem_result()
        print(f'# Backlinks for: [[{target}]]\n')
        if not found:
            print(f'No incoming backlinks found for {target!r}.')
        else:
            print(f'Found {len(found)} referencing note(s):\n')
            for rel,matches in found:
                print(f'- **{rel}**')
                for number,line in matches:
                    print(f'    Line {number}: `{line}`')
                print()
except ValueError as exc:
    print(str(exc),file=sys.stderr)
    sys.exit(2)
PYEOF
