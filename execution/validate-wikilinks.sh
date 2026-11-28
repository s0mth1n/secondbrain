#!/usr/bin/env bash
# execution/validate-wikilinks.sh
# Validate wikilinks in secondbrain - find broken links, unresolved aliases, table-embedded links
# Usage: validate-wikilinks.sh [vault_path] [--json|--summary]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
SCAN_PATH="$VAULT_DIR/brain"
FORMAT="summary"
PYTHON_BIN="${SB_PYTHON:-${VAULT_DIR}/.venv/bin/python}"
[[ -x "$PYTHON_BIN" ]] || PYTHON_BIN="python3"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --json|--summary)
            FORMAT="${1#--}"
            shift
            ;;
        *)
            if [[ -e "$1" ]]; then
                SCAN_PATH="$1"
                shift
            else
                echo "Scan path does not exist: $1" >&2
                exit 2
            fi
            ;;
    esac
done

# Validate the final selection too: the default path never enters the option loop.
# Do not report a successful empty audit for a missing or unsupported source.
if [[ ! -f "$SCAN_PATH" && ! -d "$SCAN_PATH" ]]; then
    echo "Scan path is not a file or directory: $SCAN_PATH" >&2
    exit 2
fi

# Resolver paths are the approved roots for this scan. A file scan resolves
# against its containing directory; a directory scan uses the directory itself.
if [[ -f "$SCAN_PATH" ]]; then
    RESOLVE_ROOT="$(dirname "$SCAN_PATH")"
else
    RESOLVE_ROOT="$SCAN_PATH"
fi

EXIT_CODE=0
TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

TMP_BROKEN="$TMP_DIR/broken.txt"
TMP_TABLE_LINKS="$TMP_DIR/table_links.txt"
TMP_ALIAS_MISMATCH="$TMP_DIR/alias_mismatch.txt"
touch "$TMP_BROKEN" "$TMP_TABLE_LINKS" "$TMP_ALIAS_MISMATCH"

# 1. Broken wikilinks
echo "Checking for broken wikilinks..." >&2
# Keep extraction in the foreground: process-substitution failures are not
# propagated by the surrounding while loop, even under pipefail.
if ! "$SCRIPT_DIR/extract-wikilinks.sh" "$SCAN_PATH" simple > "$TMP_DIR/extracted.txt"; then
    echo "Wikilink extraction failed; validation incomplete" >&2
    exit 2
fi
sort -u "$TMP_DIR/extracted.txt" > "$TMP_DIR/targets.txt"
while IFS= read -r target; do
    if [[ -n "$target" ]]; then
        # Skip template examples like [[brain/decisions/...]]
        if [[ "$target" =~ \.\.\. ]]; then
            continue
        fi
        resolve_status=0
        resolved=$("$SCRIPT_DIR/resolve-wikilink.sh" "$target" "$RESOLVE_ROOT" 2>/dev/null) || resolve_status=$?
        case "$resolve_status" in
            0|1|2) ;; # Existing found/absent/ambiguous policy is retained.
            *) echo "Wikilink resolution failed; validation incomplete" >&2; exit 2 ;;
        esac
        if [[ "$resolve_status" != 0 || -z "$resolved" ]]; then
            printf '%s\n' "$target" >> "$TMP_BROKEN"
        fi
    fi
done < "$TMP_DIR/targets.txt"

# 2. Table-embedded wikilinks (excluding designated relationship / edge tables)
echo "Checking for table-embedded wikilinks..." >&2
"$PYTHON_BIN" - "$SCAN_PATH" "$TMP_TABLE_LINKS" <<'PYEOF'
import sys, os, stat

vault, out_path = sys.argv[1], sys.argv[2]
results = []
if os.path.isfile(vault):
    files = [vault]
else:
    files = []
    for root, dirs, filenames in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        files.extend(os.path.join(root, f) for f in filenames if f.endswith('.md'))

for p in files:
    if not p.endswith('.md'):
        continue
    fd = None
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            print(f"Cannot inspect non-regular table scan source: {p}; validation incomplete", file=sys.stderr)
            sys.exit(2)
        with os.fdopen(fd, 'r', encoding='utf-8', errors='ignore', closefd=False) as fp:
            lines = fp.readlines()
    except OSError:
        continue
    finally:
        if fd is not None:
            os.close(fd)

    in_edges_block = False
    for idx, line in enumerate(lines, 1):
        if '<!-- edges' in line or '## Relationships' in line:
            in_edges_block = True
        elif line.startswith('#') and 'Relationships' not in line:
            in_edges_block = False

        if in_edges_block:
            continue

        if line.strip().startswith('|') and '[[' in line and ']]' in line:
            results.append(f"{p}:{idx}:{line.strip()}")

with open(out_path, 'w', encoding='utf-8') as out:
    for r in results:
        out.write(r + '\n')
PYEOF

# 3. Alias mismatches
echo "Checking for alias mismatches..." >&2
"$PYTHON_BIN" - "$SCAN_PATH" "$RESOLVE_ROOT" "$TMP_ALIAS_MISMATCH" "$SCRIPT_DIR/extract-wikilinks.sh" "$SCRIPT_DIR/resolve-wikilink.sh" <<'PYEOF'
import sys, os, subprocess, re

vault, resolve_root, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
extract_script = sys.argv[4]
resolve_script = sys.argv[5]

try:
    proc = subprocess.run([extract_script, vault, "detailed"], capture_output=True, text=True, check=True)
except (subprocess.SubprocessError, OSError) as exc:
    print(f"Wikilink detail extraction failed; validation incomplete: {exc}", file=sys.stderr)
    sys.exit(2)

mismatches = []
resolve_cache = {}

for row in proc.stdout.splitlines():
    parts = row.split('|')
    if len(parts) < 4:
        continue
    fpath, line_num, target, alias = parts[0], parts[1], parts[2], parts[3]
    if not alias or not target or '...' in target:
        continue
    
    if target not in resolve_cache:
        try:
            res_proc = subprocess.run([resolve_script, target, resolve_root], capture_output=True, text=True)
        except OSError as exc:
            print(f"Wikilink alias resolution failed; validation incomplete: {exc}", file=sys.stderr)
            sys.exit(2)
        if res_proc.returncode not in (0, 1, 2):
            print("Wikilink alias resolution failed; validation incomplete", file=sys.stderr)
            sys.exit(2)
        resolve_cache[target] = res_proc.stdout.strip()
    resolved = resolve_cache[target]
    if not resolved or not os.path.exists(resolved):
        continue
    
    try:
        with open(resolved, 'r', encoding='utf-8', errors='ignore') as fp:
            content = fp.read(4096)
    except OSError:
        continue
    
    fm_match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not fm_match:
        continue
    
    fm = fm_match.group(1)
    fm_title = ""
    fm_aliases = []
    for line in fm.splitlines():
        line_str = line.strip()
        if line_str.startswith('title:'):
            fm_title = line_str.split(':', 1)[1].strip().strip('"\'')
        elif line_str.startswith('aliases:'):
            val = line_str.split(':', 1)[1].strip().strip('[]')
            fm_aliases = [a.strip().strip('"\'') for a in val.split(',') if a.strip()]
    
    alias_lower = alias.strip().lower()
    title_lower = fm_title.strip().lower()
    aliases_lower = [a.lower() for a in fm_aliases]
    
    if alias_lower != title_lower and alias_lower not in aliases_lower:
        mismatches.append(f"{fpath}:{line_num}: target=\"{target}\" alias=\"{alias}\" title=\"{fm_title}\"")

with open(out_path, 'w', encoding='utf-8') as out:
    for m in mismatches:
        out.write(m + '\n')
PYEOF

case "$FORMAT" in
    json)
        # Read diagnostic data from files, never giant exec argument strings.
        jq -n \
            --rawfile broken "$TMP_BROKEN" \
            --rawfile table "$TMP_TABLE_LINKS" \
            --rawfile alias "$TMP_ALIAS_MISMATCH" \
            'def lines: split("\n") | if .[-1] == "" then .[:-1] else . end;
             {broken_links: ($broken | lines), table_links: ($table | lines), alias_mismatches: ($alias | lines)}'
        ;;
    summary|*)
        BROKEN_COUNT=$(wc -l < "$TMP_BROKEN" | tr -d ' ')
        TABLE_COUNT=$(wc -l < "$TMP_TABLE_LINKS" | tr -d ' ')
        ALIAS_COUNT=$(wc -l < "$TMP_ALIAS_MISMATCH" | tr -d ' ')
        
        echo "=== Wikilink Validation Summary ==="
        echo "Broken links:      $BROKEN_COUNT"
        echo "Table-embedded:    $TABLE_COUNT"
        echo "Alias mismatches:  $ALIAS_COUNT"
        echo ""
        
        if [[ $BROKEN_COUNT -gt 0 ]]; then
            echo "--- Broken Links ---"
            cat "$TMP_BROKEN"
            echo ""
            EXIT_CODE=1
        fi
        
        if [[ $TABLE_COUNT -gt 0 ]]; then
            echo "--- Table-Embedded Wikilinks (outside edge tables) ---"
            cat "$TMP_TABLE_LINKS"
            echo ""
            EXIT_CODE=1
        fi
        
        if [[ $ALIAS_COUNT -gt 0 ]]; then
            echo "--- Alias Mismatches ---"
            cat "$TMP_ALIAS_MISMATCH"
            echo ""
            EXIT_CODE=1
        fi
        
        if [[ $EXIT_CODE -eq 0 ]]; then
            echo "[OK] All wikilinks valid"
        fi
        ;;
esac

exit $EXIT_CODE
