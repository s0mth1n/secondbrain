#!/usr/bin/env bash
# execution/backlinks.sh
# Query incoming links (backlinks) for a given note or slug.
# Queries SQLite edges table for instant lookup with disk-walk fallback.
# Usage: backlinks.sh <slug_or_note_path>

set -euo pipefail

TARGET="${1:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
DB_PATH="${VAULT_DIR}/.secondbrain/vault.fts5.db"

if [[ -z "$TARGET" ]]; then
    echo "Usage: $0 <slug_or_note_path>" >&2
    exit 1
fi

TARGET="${TARGET#\[\[}"
TARGET="${TARGET%\]\]}"
TARGET="${TARGET#\"}"
TARGET="${TARGET%\"}"
TARGET="${TARGET#\'}"
TARGET="${TARGET%\'}"

SLUG=$(basename "$TARGET" .md)

python3 - "$VAULT_DIR" "$DB_PATH" "$SLUG" <<'PYEOF'
import sys, os, re, sqlite3

vault_dir, db_path, raw_slug = sys.argv[1:4]
slug = raw_slug.strip('[]"\'').strip()
if slug.endswith('.md'):
    slug = slug[:-3]
slug = os.path.basename(slug)

# Attempt fast lookup via SQLite edges table
if os.path.isfile(db_path):
    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        node_row = cur.execute(
            "SELECT path, title FROM nodes WHERE path = ? OR path LIKE ? OR path LIKE ? LIMIT 1",
            (slug, f"%/{slug}.md", f"%/{slug}")
        ).fetchone()
        canonical_target = node_row[0] if node_row else slug
        target_title = node_row[1] if node_row else slug

        rows = conn.execute(
            "SELECT source_path, rel, target_path FROM edges WHERE (target_path = ? OR target_path LIKE ?) AND source_path != ?",
            (canonical_target, f"%/{slug}.md", canonical_target)
        ).fetchall()
        conn.close()

        if rows:
            print(f"# Backlinks for: [[{target_title}]] (via SQLite Graph)\n")
            # Group and deduplicate edges, preferring semantic predicates over generic wikilink
            by_src = {}
            for src, rel, tgt in rows:
                if src not in by_src:
                    by_src[src] = {}
                # If relationship exists, only overwrite if new one is more specific than wikilink
                if tgt not in by_src[src] or (by_src[src][tgt] == 'wikilink' and rel != 'wikilink'):
                    by_src[src][tgt] = rel

            total_edges = sum(len(tgts) for tgts in by_src.values())
            print(f"Found {total_edges} referencing edge(s) across {len(by_src)} note(s):\n")
            for src in sorted(by_src.keys()):
                print(f"- **{src}**")
                for tgt, rel in sorted(by_src[src].items()):
                    print(f"    Relation: `{rel}` ──► `{tgt}`")
                print()
            sys.exit(0)
    except (sqlite3.Error, OSError):
        pass

# Fallback to filesystem scan
wikilink_pat = re.compile(r'\[\[([^\]\n]*?' + re.escape(slug) + r'[^\]\n]*?)\]\]', re.IGNORECASE)
target_pat = re.compile(r'target:\s*["\']?([^"\'\n]*?' + re.escape(slug) + r'[^"\'\n]*)["\']?', re.IGNORECASE)

backlinks = []
IGNORED_DIRS = {'.git', '.venv', '.tmp', 'node_modules', '.secondbrain', '.obsidian'}

for root, dirs, files in os.walk(vault_dir):
    dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith('.')]
    for f in files:
        if not f.endswith(('.md', '.yaml', '.json')):
            continue
        full_path = os.path.join(root, f)
        rel_path = os.path.relpath(full_path, vault_dir)

        if os.path.basename(f).rsplit('.', 1)[0] == slug:
            continue

        try:
            with open(full_path, 'r', encoding='utf-8', errors='replace') as fp:
                content = fp.read()
        except OSError:
            continue

        matches = []
        for line_num, line in enumerate(content.splitlines(), start=1):
            if wikilink_pat.search(line):
                matches.append((line_num, line.strip()))
            elif target_pat.search(line):
                matches.append((line_num, line.strip()))

        if matches:
            backlinks.append((rel_path, matches))

print(f"# Backlinks for: [[{slug}]]\n")
if not backlinks:
    print(f"No incoming backlinks found for '{slug}'.")
    sys.exit(0)

print(f"Found {len(backlinks)} referencing note(s):\n")
for rel, matches in backlinks:
    print(f"- **{rel}**")
    for lnum, line in matches:
        print(f"    Line {lnum}: `{line}`")
    print()

PYEOF
