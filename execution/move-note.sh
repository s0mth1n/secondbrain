#!/usr/bin/env bash
# execution/move-note.sh
# Move a note (or directory) and update all wikilinks pointing to it.
# Usage: move-note.sh <source> <destination>
#   source and destination are paths relative to the vault root (e.g., brain/notes/old.md)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
SOURCE="${1:-}"
DEST="${2:-}"

if [[ -z "$SOURCE" || -z "$DEST" ]]; then
    echo "Usage: $0 <source> <destination>" >&2
    echo "Example: $0 brain/notes/old.md brain/notes/new.md" >&2
    exit 1
fi

SOURCE="${SOURCE#./}"
DEST="${DEST#./}"

SOURCE_PATH="$VAULT_ROOT/$SOURCE"
DEST_PATH="$VAULT_ROOT/$DEST"

if [[ ! -e "$SOURCE_PATH" ]]; then
    echo "Error: Source does not exist: $SOURCE_PATH" >&2
    exit 1
fi

mkdir -p "$(dirname "$DEST_PATH")"

if [[ -e "$DEST_PATH" ]]; then
    echo "Warning: Destination already exists: $DEST_PATH" >&2
    echo "Overwriting..." >&2
fi

mv "$SOURCE_PATH" "$DEST_PATH"
echo "Moved: $SOURCE_PATH -> $DEST_PATH"

echo "Scanning and updating wikilinks..."

python3 - "$VAULT_ROOT" "$SOURCE" "$DEST" <<'PYEOF'
import sys, os, subprocess, re

vault_root, source, dest = sys.argv[1], sys.argv[2], sys.argv[3]

source_no_ext = source[:-3] if source.endswith('.md') else source
dest_no_ext = dest[:-3] if dest.endswith('.md') else dest

source_base = os.path.basename(source_no_ext)
dest_base = os.path.basename(dest_no_ext)

extract_script = os.path.join(vault_root, "execution", "extract-wikilinks.sh")

target_patterns = [source_no_ext, source_base]

updated_count = 0

for root, dirs, files in os.walk(vault_root):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d != 'sources' and d != '.tmp']
    for f in files:
        if not f.endswith('.md'):
            continue
        p = os.path.join(root, f)
        
        try:
            with open(p, 'r', encoding='utf-8') as fp:
                content = fp.read()
        except OSError:
            continue
        
        new_content = content
        # Wikilink pattern: [[target(|alias)?(#section|\^block)?]]
        def replace_link(match):
            nonlocal updated_count
            full = match.group(0)
            inner = match.group(1)
            
            # parse inner
            alias_part = ""
            section_part = ""
            main = inner
            
            if '|' in main:
                main, alias_part = main.split('|', 1)
                alias_part = '|' + alias_part
            
            if '#' in main:
                main, section_part = main.split('#', 1)
                section_part = '#' + section_part
            
            main_norm = main[:-3] if main.endswith('.md') else main
            
            if main_norm in target_patterns:
                # Replace with appropriate new target
                if '/' in main_norm:
                    new_main = dest_no_ext
                else:
                    new_main = dest_base
                updated_count += 1
                return f"[[{new_main}{section_part}{alias_part}]]"
            
            return full

        new_content = re.sub(r'\[\[([^\]]+)\]\]', replace_link, content)
        
        if new_content != content:
            with open(p, 'w', encoding='utf-8') as fp:
                fp.write(new_content)
            print(f"Updated wikilinks in: {os.path.relpath(p, vault_root)}")

print(f"Completed: {updated_count} wikilink(s) updated across vault.")
PYEOF

echo "Done."
