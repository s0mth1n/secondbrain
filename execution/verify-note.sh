#!/usr/bin/env bash
# execution/verify-note.sh
# Human verification triage workflow for OKF notes in the secondbrain.
# Usage:
#   verify-note.sh --list
#   verify-note.sh <slug-or-path> [--by <verifier_name>]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
BRAIN_DIR="${VAULT_DIR}/brain"
VERIFIER="human/lev"

if [[ "${1:-}" == "--by" && -n "${2:-}" ]]; then
    VERIFIER="$2"
    shift 2
fi

if [[ $# -eq 0 || "${1:-}" == "--list" ]]; then
    echo "=== Unverified Notes Awaiting Review ==="
    python3 - "$BRAIN_DIR" <<'PYEOF'
import sys, os, re

brain_dir = sys.argv[1]
unverified = []

for root, _, files in os.walk(brain_dir):
    for f in sorted(files):
        if f.endswith('.md') and f.lower() != 'readme.md':
            fpath = os.path.join(root, f)
            try:
                with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                    raw = fp.read(4000)
                fm_m = re.match(r'^---\n(.*?)\n---', raw, re.DOTALL)
                if not fm_m:
                    continue
                fm = fm_m.group(1)
                
                # Check if verified has entries
                is_verified = False
                lines = fm.splitlines()
                for i, line in enumerate(lines):
                    if line.strip().startswith('verified:'):
                        rest = line.split('verified:', 1)[1].strip()
                        if rest and rest != '[]':
                            is_verified = True
                            break
                        # Check subsequent indented lines
                        for next_line in lines[i+1:]:
                            if next_line.startswith('  - by:') or next_line.startswith('    by:'):
                                is_verified = True
                                break
                            elif not next_line.startswith(' ') and next_line.strip():
                                break
                        break
                
                if not is_verified:
                    rel = os.path.relpath(fpath, os.path.dirname(brain_dir))
                    unverified.append(rel)
            except OSError:
                pass

if not unverified:
    print("[OK] All notes in brain/ are verified!")
else:
    for item in unverified:
        print(f"  - {item}")
    print(f"\nTotal: {len(unverified)} unverified note(s).")
    print("To verify a note, run: sb verify <slug-or-path>")
PYEOF
    exit 0
fi

TARGET="$1"
shift
if [[ "${1:-}" == "--by" && -n "${2:-}" ]]; then
    VERIFIER="$2"
fi

# Resolve file path
RESOLVED=""
if [[ -f "$TARGET" ]]; then
    RESOLVED="$TARGET"
elif [[ -f "${BRAIN_DIR}/${TARGET}" ]]; then
    RESOLVED="${BRAIN_DIR}/${TARGET}"
elif [[ -f "${BRAIN_DIR}/${TARGET}.md" ]]; then
    RESOLVED="${BRAIN_DIR}/${TARGET}.md"
else
    # Search for matching slug
    for cat in decisions lessons notes references ideas; do
        if [[ -f "${BRAIN_DIR}/${cat}/${TARGET}" ]]; then
            RESOLVED="${BRAIN_DIR}/${cat}/${TARGET}"
            break
        elif [[ -f "${BRAIN_DIR}/${cat}/${TARGET}.md" ]]; then
            RESOLVED="${BRAIN_DIR}/${cat}/${TARGET}.md"
            break
        fi
    done
    if [[ -z "$RESOLVED" ]]; then
        MATCHES=$(find "$BRAIN_DIR" -name "*${TARGET}*.md" 2>/dev/null || true)
        if [[ -n "$MATCHES" ]]; then
            RESOLVED=$(echo "$MATCHES" | head -n 1)
        fi
    fi
fi

if [[ -z "$RESOLVED" || ! -f "$RESOLVED" ]]; then
    echo "Error: Could not locate note matching '$TARGET' in brain/" >&2
    exit 1
fi

python3 - "$RESOLVED" "$VERIFIER" <<'PYEOF'
import sys, re, datetime

filepath, verifier = sys.argv[1:3]
with open(filepath, 'r', encoding='utf-8') as f:
    content = f.read()

fm_match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
if not fm_match:
    print("Error: Missing YAML frontmatter.", file=sys.stderr)
    sys.exit(1)

fm = fm_match.group(1)
body = fm_match.group(2)
now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

new_entry = f"verified:\n  - by: {verifier}\n    at: {now}"

if re.search(r'^verified:.*$', fm, re.MULTILINE):
    # Replace verified line and any existing bullet items under it
    lines = fm.splitlines()
    new_fm_lines = []
    skip_sub = False
    replaced = False
    for line in lines:
        if line.strip().startswith('verified:'):
            new_fm_lines.append(new_entry)
            skip_sub = True
            replaced = True
        elif skip_sub and (line.startswith('  ') or line.startswith('\t')):
            continue
        else:
            skip_sub = False
            new_fm_lines.append(line)
    fm = '\n'.join(new_fm_lines)
else:
    fm += f"\n{new_entry}"

new_content = f"---\n{fm.strip()}\n---\n{body.strip()}\n"
with open(filepath, 'w', encoding='utf-8') as f:
    f.write(new_content)

print(f"[OK] Successfully stamped verification: {verifier} at {now}")
PYEOF

NOTE_NAME=$(basename "$RESOLVED")
git -C "$VAULT_DIR" add "$RESOLVED"
if ! git -C "$VAULT_DIR" diff --cached --quiet; then
    git -C "$VAULT_DIR" commit -m "docs(brain): verify ${NOTE_NAME%.md} by ${VERIFIER}" >/dev/null 2>&1 || true
    echo "[OK] Committed verification to git: ${NOTE_NAME}"
fi
