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
BRAIN_DIR="${VAULT_DIR}/brain"
VERIFIER="human/lev"

if [[ "${1:-}" == "--by" && $# -lt 2 ]]; then
    echo "Error: --by requires a verifier argument." >&2
    exit 2
fi
if [[ "${1:-}" == "--by" && -n "${2:-}" ]]; then
    VERIFIER="$2"
    shift 2
fi

if [[ $# -eq 0 || "${1:-}" == "--list" ]]; then
    echo "=== Unverified Notes Awaiting Review ==="
    python3 - "$BRAIN_DIR" <<'PYEOF'
import sys, os, re, stat

brain_dir = sys.argv[1]
unverified = []
incomplete = 0

def walk_error(error):
    global incomplete
    incomplete += 1

for root, _, files in os.walk(brain_dir, onerror=walk_error):
    for f in sorted(files):
        if f.endswith('.md') and f.lower() != 'readme.md':
            fpath = os.path.join(root, f)
            try:
                if not stat.S_ISREG(os.stat(fpath).st_mode):
                    incomplete += 1
                    continue
                with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                    raw = fp.read(4000)
                fm_m = re.match(r'^---\n(.*?)\n---(?:[ \t]+(?:#[^\n]*)?)?(?:\n|$)', raw, re.DOTALL)
                if not fm_m:
                    incomplete += 1
                    continue
                fm = fm_m.group(1)
                
                # Check if verified has entries
                is_verified = False
                lines = fm.splitlines()
                for i, line in enumerate(lines):
                    if line.startswith('verified:'):
                        rest = line.split('verified:', 1)[1].strip()
                        # Normalize only unmistakably empty/comment-only forms.
                        # Quoted and nonempty values keep the legacy policy.
                        if rest.startswith('#'):
                            rest = ''
                        elif re.fullmatch(r'\[[ \t]*\](?:[ \t]+#.*)?', rest):
                            rest = '[]'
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
                incomplete += 1

if not unverified:
    if incomplete:
        print("[INFO] No unverified notes found among classified sources; scan is incomplete.")
    else:
        print("[OK] All notes in brain/ are verified!")
else:
    for item in unverified:
        print(f"  - {item}")
    print(f"\nTotal: {len(unverified)} unverified note(s).")
    print("To verify a note, run: sb verify <slug-or-path>")
if incomplete:
    print(f"[WARN] Verification scan incomplete: {incomplete} source or directory check(s) could not be classified. Repair skipped sources or access and retry; no all-verified conclusion is available.", file=sys.stderr)
    sys.exit(2)
PYEOF
    exit 0
fi

TARGET="$1"
shift
if [[ "${1:-}" == "--by" && $# -lt 2 ]]; then
    echo "Error: --by requires a verifier argument." >&2
    exit 2
fi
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
            if [[ "$MATCHES" == *$'\n'* ]]; then
                echo "Error: Substring match is ambiguous or includes a newline in its path for '$TARGET'; use an exact note path." >&2
                exit 2
            fi
            RESOLVED="$MATCHES"
        fi
    fi
fi

if [[ -z "$RESOLVED" || ! -f "$RESOLVED" ]]; then
    echo "Error: Could not locate note matching '$TARGET' in brain/" >&2
    exit 1
fi

# Git changes cwd to the vault. Anchor the same path used by the stamp first,
# without resolving symlink targets or changing the legacy link semantics.
if [[ "$RESOLVED" != /* ]]; then
    RESOLVED="${PWD}/${RESOLVED}"
fi

# Observe without changing the user's existing Git index.
PREEXISTING_STAGED=false
GIT_OBSERVATION_ERROR=0
observe_staged_work() {
    local status=0
    git -C "$VAULT_DIR" diff --cached --quiet || status=$?
    case "$status" in
        0) ;;
        1) PREEXISTING_STAGED=true ;;
        *) GIT_OBSERVATION_ERROR=$status ;;
    esac
}
observe_staged_work

python3 - "$RESOLVED" "$VERIFIER" <<'PYEOF'
import sys, re, datetime, json

filepath, verifier = sys.argv[1:3]
try:
    verifier.encode('utf-8')
except UnicodeEncodeError:
    print("Error: Verifier is not valid UTF-8; note was not changed.", file=sys.stderr)
    sys.exit(2)
# A verifier occupies one YAML line; do not let its text change framing.
if any(ord(c) < 32 or ord(c) == 127 or c in '\u0085\u2028\u2029' for c in verifier):
    print("Error: Verifier contains unsupported control or line-separator characters.", file=sys.stderr)
    sys.exit(2)
if not verifier.strip():
    print("Error: Verifier must contain a non-whitespace character; note was not changed.", file=sys.stderr)
    sys.exit(2)
with open(filepath, 'r', encoding='utf-8') as f:
    content = f.read()

fm_match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
if not fm_match:
    print("Error: Missing YAML frontmatter.", file=sys.stderr)
    sys.exit(1)

fm = fm_match.group(1)
body = fm_match.group(2)
now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

# JSON permits literal C1/noncharacters that YAML refuses in a double quote.
# Escape only those BMP codepoints; keep valid astral text literal, since YAML
# does not combine JSON surrogate-pair escapes into one scalar character.
encoded_verifier = json.dumps(verifier, ensure_ascii=False)
encoded_verifier = ''.join(
    f'\\u{ord(c):04x}' if 0x80 <= ord(c) <= 0x9f or ord(c) in (0xfffe, 0xffff) else c
    for c in encoded_verifier
)
new_entry = f"verified:\n  - by: {encoded_verifier}\n    at: {now}"

if re.search(r'^verified:.*$', fm, re.MULTILINE):
    # Replace verified line and any existing bullet items under it
    lines = fm.splitlines()
    new_fm_lines = []
    skip_sub = False
    replaced = False
    for line in lines:
        if line.startswith('verified:'):
            new_fm_lines.append(new_entry)
            skip_sub = True
            replaced = True
        elif skip_sub and line.startswith('#'):
            # YAML root comments do not terminate the verified sequence.
            new_fm_lines.append(line)
        elif skip_sub and (not line.strip() or line.startswith('  ') or line.startswith('\t')):
            continue
        else:
            skip_sub = False
            new_fm_lines.append(line)
    fm = '\n'.join(new_fm_lines)
else:
    fm += f"\n{new_entry}"

new_content = f"---\n{fm.strip()}\n---\n{body}"
# Validate the complete replacement before opening the existing note for write.
# This prevents encoding errors from truncating uncommitted note contents.
new_content.encode('utf-8')
with open(filepath, 'w', encoding='utf-8') as f:
    f.write(new_content)

print(f"[OK] Successfully stamped verification: {verifier} at {now}")
PYEOF

NOTE_NAME=$(basename "$RESOLVED")
# A second observation also honors staged work that appeared during stamping.
observe_staged_work
if [[ "$GIT_OBSERVATION_ERROR" != 0 ]]; then
    echo "Error: Verification stamped, but Git staged-state inspection failed; auto-commit was not attempted." >&2
    git -C "$VAULT_DIR" rev-parse --git-dir >/dev/null || exit $?
    exit "$GIT_OBSERVATION_ERROR"
fi
if [[ "$PREEXISTING_STAGED" == true ]]; then
    echo "[OK] Verification stamped; auto-commit deferred because the Git index already contains staged work." >&2
    exit 0
fi
git --literal-pathspecs -C "$VAULT_DIR" add -- "$RESOLVED"
selected_status=0
git --literal-pathspecs -C "$VAULT_DIR" diff --cached --quiet -- "$RESOLVED" || selected_status=$?
case "$selected_status" in
    0) ;;
    1)
        commit_status=0
        git --literal-pathspecs -C "$VAULT_DIR" commit -m "docs(brain): verify ${NOTE_NAME%.md} by ${VERIFIER}" -- "$RESOLVED" >/dev/null || commit_status=$?
        if [[ "$commit_status" != 0 ]]; then
            echo "Error: Verification stamped, but Git commit failed; inspect the note and Git index before retrying." >&2
            exit "$commit_status"
        fi
        echo "[OK] Committed verification to git: ${NOTE_NAME}"
        ;;
    *)
        echo "Error: Verification stamped and staged, but Git selected-note inspection failed; commit was not attempted." >&2
        exit "$selected_status"
        ;;
esac
