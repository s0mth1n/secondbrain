#!/usr/bin/env bash
# Continuous health validation for secondbrain vault.
# Exit codes: 0 = pass, 1 = warnings, 2 = errors

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_ROOT="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_ROOT}/brain"
EXEC_DIR="${SCRIPT_DIR}"
EXIT_CODE=0
HAS_WARNINGS=0
HAS_ERRORS=0
PYTHON_BIN="${SB_PYTHON:-${VAULT_ROOT}/.venv/bin/python}"
[[ -x "$PYTHON_BIN" ]] || PYTHON_BIN="python3"

echo "=== secondbrain CI Validation ==="
echo "Vault: $VAULT_PATH"
echo "Timestamp: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo ""

# 1. Wikilink validation
echo "1. Wikilink Validation..."
TMP_WL=$(mktemp)
TMP_EDGE=""
TMP_GRAPH_ERR=""
cleanup_ci_reports() {
    rm -f -- "$TMP_WL"
    if [[ -n "$TMP_EDGE" ]]; then rm -f -- "$TMP_EDGE"; fi
    if [[ -n "$TMP_GRAPH_ERR" ]]; then rm -f -- "$TMP_GRAPH_ERR"; fi
}
trap cleanup_ci_reports EXIT
if "$EXEC_DIR/validate-wikilinks.sh" "$VAULT_PATH" --summary > "$TMP_WL" 2>&1; then
    echo "   [OK] Wikilinks valid"
else
    WL_RC=$?
    sed 's/^/   /' "$TMP_WL"
    if [[ $WL_RC -eq 1 ]]; then
        echo "   [WARN] Wikilink validation had issues (see above)"
        HAS_WARNINGS=1
        if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
    else
        echo "   [FAIL] Wikilink validation incomplete (exit $WL_RC)"
        HAS_ERRORS=1
        EXIT_CODE=2
    fi
fi
rm -f "$TMP_WL"

# 2. Orphan notes (no incoming links) - exclude README.md files
echo "2. Orphan Detection..."
# Orphan detection: a note is an orphan if nothing links to it.
#
# The filename was interpolated into a REGEX, so any regex metacharacter in a
# note's filename made the pattern invalid. rg exits non-zero on an invalid
# pattern, 2>/dev/null hid the error, `! rg` then evaluated true, and the note
# was reported as an orphan -- a FAIL that would block EVERY commit and the
# auto-commit timer, permanently, for a vault whose notes were all fine.
# Reproduced 2026-09-30 with brain/notes/c++-notes.md.
#
# Fix: match the literal "[[<slug>" prefix with --fixed-strings, so
# metacharacters in a filename are inert. The trailing `]]` or `|alias` is
# deliberately not required, so both [[slug]] and [[slug|Label]] count.
ORPHAN_RC=0
ORPHANS=$("$PYTHON_BIN" - "$VAULT_PATH" "$VAULT_ROOT" <<'PYEOF'
import os, sys, re, stat
vault_path, vault_root = sys.argv[1], sys.argv[2]
inbound = set()
link_pattern = re.compile(r"\[\[([^]|#\n]+)")
for root, dirs, files in os.walk(vault_root):
    dirs[:] = [d for d in dirs if not d.startswith(".")]
    for f in files:
        if f.endswith(".md"):
            fd = None
            try:
                source_path = os.path.join(root, f)
                fd = os.open(source_path, os.O_RDONLY | os.O_NONBLOCK)
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    print(f"Orphan detection incomplete: non-regular Markdown source: {source_path}", file=sys.stderr)
                    raise SystemExit(2)
                with os.fdopen(fd, "r", encoding="utf-8", errors="ignore", closefd=False) as fp:
                    for line in fp:
                        if "[[" in line:
                            for m in link_pattern.finditer(line):
                                raw = m.group(1).strip()
                                stem = os.path.basename(raw)
                                if stem.endswith(".md"):
                                    stem = stem[:-3]
                                inbound.add(stem)
            except OSError:
                pass
            finally:
                if fd is not None:
                    os.close(fd)

for root, dirs, files in os.walk(vault_path):
    dirs[:] = [d for d in dirs if not d.startswith(".")]
    for f in files:
        if f.endswith(".md") and f.lower() != "readme.md":
            stem = f[:-3]
            if stem not in inbound:
                print(os.path.join(root, f))
PYEOF
) || ORPHAN_RC=$?
if [[ $ORPHAN_RC -ne 0 ]]; then
    echo "   [FAIL] Orphan detection incomplete (exit $ORPHAN_RC); remaining checks NOT run"
    echo ""
    echo "=== Summary ==="
    echo "[FAIL] Validation incomplete"
    exit 2
fi

ORPHAN_COUNT=0
if [[ -n "$ORPHANS" ]]; then
    ORPHAN_COUNT=$(echo "$ORPHANS" | grep -c '^' || echo 0)
fi

if [[ $ORPHAN_COUNT -gt 0 ]]; then
    echo "   [FAIL] $ORPHAN_COUNT orphan note(s) (no incoming links):"
    printf '%s\n' "$ORPHANS" | awk 'NR <= 20 {print "      " $0}'
    if [[ $ORPHAN_COUNT -gt 20 ]]; then
        echo "      ... and $((ORPHAN_COUNT - 20)) more"
    fi
    HAS_ERRORS=1
    EXIT_CODE=2
else
    echo "   [OK] No orphans"
fi

# 3. Stale & Expired Note Detection (stale_after frontmatter & >90d mtime) - exclude README.md files
echo "3. Stale & Expired Note Detection..."
STALE_REPORT=$("$PYTHON_BIN" - "$VAULT_PATH" <<'PYEOF'
import sys, os, re, datetime, time

vault_path = sys.argv[1]
today = datetime.datetime.utcnow().strftime("%Y-%m-%d")
now_ts = time.time()
ninety_days_sec = 90 * 86400

expired_notes = []
stale_mtime_notes = []

for root, _, files in os.walk(vault_path):
    for f in files:
        if f.endswith('.md') and f.lower() != 'readme.md':
            fpath = os.path.join(root, f)
            try:
                with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                    content = fp.read(10_000)
                m = re.search(r'stale_after:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})', content)
                if m:
                    sa = m.group(1)
                    if sa < today:
                        expired_notes.append(f"{os.path.relpath(fpath, vault_path)} (expired: {sa})")
                
                # Check filesystem mtime
                if (now_ts - os.path.getmtime(fpath)) > ninety_days_sec:
                    stale_mtime_notes.append(os.path.relpath(fpath, vault_path))
            except OSError:
                pass

if expired_notes:
    print(f"EXPIRED:{len(expired_notes)}")
    for note in expired_notes:
        print(f"  [EXPIRED] {note}")

if stale_mtime_notes:
    print(f"STALE_MTIME:{len(stale_mtime_notes)}")
    for note in stale_mtime_notes:
        print(f"  [STALE >90d] {note}")
PYEOF
)

if [[ -n "$STALE_REPORT" ]]; then
    echo "   [WARN] Stale/expired notes detected:"
    while IFS= read -r line; do
        printf '      %s\n' "$line"
    done <<< "$STALE_REPORT"
    HAS_WARNINGS=1
    if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
else
    echo "   [OK] No stale or expired notes"
fi

# 4. Frontmatter Check - validate strict OKF v0.2 schema (exclude README.md files)
echo "4. Frontmatter & Schema Validation..."
FM_ERRORS=$("$PYTHON_BIN" - "$VAULT_PATH" <<'PYEOF'
import sys, os, re

vault = sys.argv[1]
valid_types = {"DecisionRecord", "LessonRecord", "Concept", "Reference", "IdeaRecord"}
errors = []

for root, _, files in os.walk(vault):
    for f in files:
        if f.endswith('.md') and f.lower() != 'readme.md':
            fpath = os.path.join(root, f)
            rel = os.path.relpath(fpath, vault)
            try:
                with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                    raw = fp.read()
            except OSError:
                continue

            fm_match = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL)
            if not fm_match:
                errors.append(f"{rel}: Missing YAML frontmatter delimiters (---)")
                continue

            fm = fm_match.group(1)

            # Real YAML parse. This check previously only regex-matched a few
            # keys, so 20 notes whose frontmatter a YAML parser REJECTS
            # (`links:   - target: ...` on one line, and stray column-0
            # `- "[[slug]]"` items) passed CI for the life of the vault. Any
            # tool that actually parses the YAML -- Obsidian's property
            # editor, PyYAML, a future indexer -- silently lost their links.
            # Fixed by execution/fix-yaml-frontmatter.py; this keeps it fixed.
            try:
                import yaml as _yaml
                _yaml.safe_load(fm)
            except ImportError:
                pass  # PyYAML absent; key-level checks below still apply
            except Exception as exc:
                first = str(exc).splitlines()[0] if str(exc) else "unparseable"
                errors.append(f"{rel}: frontmatter is not valid YAML ({first})")
                continue
            t_m = re.search(r'^type:\s*["\']?([^"\'\n]+)["\']?', fm, re.MULTILINE)
            if not t_m or t_m.group(1).strip() not in valid_types:
                errors.append(f"{rel}: Invalid/missing OKF type: {t_m.group(1) if t_m else 'None'}")

            wk_m = re.search(r'^wiki_key:\s*(?:["\']([^"\'\n]*)["\']|([^\s#\n]+))', fm, re.MULTILINE)
            wk_val = (wk_m.group(1) if wk_m and wk_m.group(1) is not None else (wk_m.group(2) if wk_m else "")).strip()
            if not wk_val:
                errors.append(f"{rel}: Missing or empty wiki_key")

            if not re.search(r'^truth_state:\s*["\']?([^"\'\n]+)["\']?', fm, re.MULTILINE):
                errors.append(f"{rel}: Missing or empty truth_state")

if errors:
    print(f"COUNT:{len(errors)}")
    for e in errors:
        print(f"  {e}")
PYEOF
)

if [[ -n "$FM_ERRORS" ]]; then
    FM_ERR_COUNT=$(echo "$FM_ERRORS" | grep -o 'COUNT:[0-9]*' | cut -d: -f2 || echo 0)
    echo "   [FAIL] $FM_ERR_COUNT note(s) have invalid OKF frontmatter schema:"
    printf '%s\n' "$FM_ERRORS" | awk '/^  / {if (++n <= 20) print "   " $0}'
    HAS_ERRORS=1
    EXIT_CODE=2
else
    echo "   [OK] All notes comply with OKF v0.2 frontmatter schema"
fi

# 5. Duplicate Filename Check (case-insensitive collision check per directory)
echo "5. Case-Insensitive Duplicate Check..."
DUPES=$("$PYTHON_BIN" - "$VAULT_PATH" <<'PYEOF'
import sys, os
from collections import defaultdict

vault = sys.argv[1]
found = []

for root, dirs, files in os.walk(vault):
    dirs[:] = [d for d in dirs if not d.startswith('.')]
    seen = defaultdict(list)
    for f in files:
        if f.endswith('.md'):
            seen[f.lower()].append(f)
    for lower_name, names in seen.items():
        if len(names) > 1:
            found.append(f"{root}: {', '.join(names)}")

if found:
    for item in found:
        print(item)
PYEOF
)

if [[ -n "$DUPES" ]]; then
    echo "   [WARN] Duplicate filename collisions detected:"
    while IFS= read -r line; do
        printf '      %s\n' "$line"
    done <<< "$DUPES"
    HAS_ERRORS=1
    EXIT_CODE=2
else
    echo "   [OK] No case-insensitive filename collisions"
fi

# 6. Edge & Provenance Audit
echo "6. Edge & Provenance Check..."
TMP_EDGE=$(mktemp)
if "$EXEC_DIR/audit-edges.sh" "$VAULT_PATH" > "$TMP_EDGE" 2>&1; then
    echo "   [OK] Edge provenance valid"
else
    EDGE_RC=$?
    sed 's/^/   /' "$TMP_EDGE"
    if [[ $EDGE_RC -eq 1 ]]; then
        HAS_WARNINGS=1
        if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
    else
        echo "   [FAIL] Edge provenance audit incomplete (exit $EDGE_RC)"
        HAS_ERRORS=1
        EXIT_CODE=2
    fi
fi
rm -f -- "$TMP_EDGE"

# 7. Large files (>500KB in brain, >100KB in context)
echo "7. Large File Check..."
LARGE_BRAIN=$(find "$VAULT_PATH" -name "*.md" -type f -size +500k 2>/dev/null || true)
LARGE_CONTEXT=$(find "$(dirname "$VAULT_PATH")/context" -name "*.md" -type f -size +100k 2>/dev/null || true)
LARGE_COUNT=0
if [[ -n "$LARGE_BRAIN" ]]; then LARGE_COUNT=$((LARGE_COUNT + $(echo "$LARGE_BRAIN" | grep -c '^'))); fi
if [[ -n "$LARGE_CONTEXT" ]]; then LARGE_COUNT=$((LARGE_COUNT + $(echo "$LARGE_CONTEXT" | grep -c '^'))); fi

if [[ $LARGE_COUNT -gt 0 ]]; then
    echo "   [WARN] $LARGE_COUNT oversized file(s) detected:"
    if [[ -n "$LARGE_BRAIN" ]]; then
        while IFS= read -r line; do
            printf '      [brain >500k] %s\n' "$line"
        done <<< "$LARGE_BRAIN"
    fi
    if [[ -n "$LARGE_CONTEXT" ]]; then
        while IFS= read -r line; do
            printf '      [context >100k] %s\n' "$line"
        done <<< "$LARGE_CONTEXT"
    fi
    HAS_WARNINGS=1
    if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
else
    echo "   [OK] No oversized files (brain <500KB, context <100KB)"
fi

# 8. Graph Connectivity & Island Note Audit (notes with zero body wikilinks or placeholder links)
echo "8. Graph Connectivity & Island Note Audit..."
ISLANDS=$("$PYTHON_BIN" - "$VAULT_PATH" <<'PYEOF'
import sys, os, re

vault_path = sys.argv[1]
islands = []
placeholders = []
stubs = []

for root, _, files in os.walk(vault_path):
    for f in files:
        if f.endswith('.md') and f.lower() != 'readme.md':
            fpath = os.path.join(root, f)
            rel = os.path.relpath(fpath, vault_path)
            try:
                with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                    content = fp.read()
                
                # Check for forbidden placeholder links
                if re.search(r'\[\[(?:slug|<slug>|target-slug)\]\]', content, re.IGNORECASE):
                    placeholders.append(rel)

                parts = content.split('---', 2)
                body = parts[2] if len(parts) >= 3 else content
                body_clean = re.sub(r'<!--.*?-->', '', body, flags=re.DOTALL)
                if not re.search(r'\[\[[^\]]+\]\]', body_clean):
                    islands.append(rel)

                # Content check: count real prose words in the body.
                # Excludes headings, table rows, fenced code and wikilinks, so
                # only narrative text counts.
                #
                # Why: five notes shipped for weeks consisting of nothing but a
                # title, an empty "## Context", an empty "## Key Information"
                # and a [[INDEX]] link. Every existing check passed them --
                # valid frontmatter, no orphans, a body wikilink present. A
                # record that carries no information is worse than no record,
                # because it dilutes every search and reads as knowledge that
                # was never written.
                prose = re.sub(r'```.*?```', '', body_clean, flags=re.DOTALL)
                prose = '\n'.join(
                    ln for ln in prose.split('\n')
                    if not re.match(r'^\s*(#{1,6}\s|\||>\s*$|[-*]\s*$|\[[ x]\]\s*$)', ln)
                )
                prose = re.sub(r'\[\[[^\]]+\]\]', '', prose)
                words = [
                    w for w in re.split(r'[^\w`\-\./()\$%]+', prose)
                    if w.strip() and len(w.strip()) > 1
                ]
                if len(words) < 8:
                    stubs.append((rel, len(words)))
            except OSError:
                pass

if placeholders:
    print(f"PLACEHOLDERS:{len(placeholders)}")
    for p in placeholders:
        print(f"  [PLACEHOLDER] {p}")

if islands:
    print(f"ISLANDS:{len(islands)}")
    for note in islands:
        print(f"  [ISLAND] {note}")

if stubs:
    print(f"STUBS:{len(stubs)}")
    for note, count in sorted(stubs, key=lambda x: x[1]):
        print(f"  [STUB] {note} ({count} prose word(s))")
PYEOF
)

if [[ -n "$ISLANDS" ]]; then
    if echo "$ISLANDS" | awk '/PLACEHOLDERS:/ {found=1} END {exit !found}'; then
        echo "   [FAIL] Notes found containing forbidden placeholder wikilinks [[slug]]:"
        echo "$ISLANDS" | grep '\[PLACEHOLDER\]' | sed 's/^/   /'
        HAS_ERRORS=1
        EXIT_CODE=2
    fi
    if echo "$ISLANDS" | awk '/ISLANDS:/ {found=1} END {exit !found}'; then
        ISLAND_COUNT=$(echo "$ISLANDS" | grep -o 'ISLANDS:[0-9]*' | cut -d: -f2 || echo 0)
        echo "   [WARN] $ISLAND_COUNT note(s) currently have 0 body [[wikilinks]]:"
        printf '%s\n' "$ISLANDS" | awk '/\[ISLAND\]/ {if (++n <= 5) print "   " $0}'
        if [[ ${ISLAND_COUNT:-0} -gt 5 ]]; then
            echo "      ... and $((ISLAND_COUNT - 5)) more"
        fi
        HAS_WARNINGS=1
        if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
    fi
    if ! echo "$ISLANDS" | awk '/ISLANDS:/ {found=1} END {exit !found}'; then
        echo "   [OK] All notes have body wikilinks and no placeholder links"
    fi
fi

# 8b. Content Check: notes that carry no information.
echo "8b. Substantive Content Check..."
if echo "$ISLANDS" | awk '/STUBS:/ {found=1} END {exit !found}'; then
    STUB_COUNT=$(echo "$ISLANDS" | grep -o 'STUBS:[0-9]*' | cut -d: -f2 || echo 0)
    echo "   [WARN] $STUB_COUNT note(s) contain almost no content (<8 prose words):"
    printf '%s\n' "$ISLANDS" | awk '/\[STUB\]/ {if (++n <= 10) print "   " $0}'
    if [[ ${STUB_COUNT:-0} -gt 10 ]]; then
        echo "      ... and $((STUB_COUNT - 10)) more"
    fi
    echo "   Each is a shell: title plus empty sections. Fill it, or delete it."
    HAS_WARNINGS=1
    if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
else
    echo "   [OK] Every note carries substantive content"
fi

# 8c. Truth-state & conflict audit: supersession cycles, dangling supersessions,
# unreconciled contradictions, duplicate active titles. Deterministic; the
# vocabulary (supersedes/contradicts/truth_state) existed before but nothing
# verified it was applied consistently.
echo "8c. Truth-State & Conflict Audit..."
CF_RC=0
CF_OUT=$("$PYTHON_BIN" "${EXEC_DIR}/conflicts.py" --vault "$VAULT_ROOT" 2>&1) || CF_RC=$?
if [[ $CF_RC -eq 2 ]]; then
    echo "$CF_OUT"
    HAS_ERRORS=1
    EXIT_CODE=2
elif [[ $CF_RC -eq 1 ]]; then
    echo "$CF_OUT"
    HAS_WARNINGS=1
    if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
elif [[ $CF_RC -eq 0 ]]; then
    echo "   [OK] Truth-state and conflict audit clean"
else
    echo "   [FAIL] Truth-state and conflict audit incomplete (exit $CF_RC):"
    printf '%s\n' "$CF_OUT"
    HAS_ERRORS=1
    EXIT_CODE=2
fi

# 9b. Knowledge-graph structure (networkx)
#
# Wired in deliberately. graph-health.py was written and then left ungated:
# zero references from ci-validate.sh and zero from tests/, so every commit
# message in this series cited "ci-validate: [PASS]" next to graph claims
# that ci-validate never evaluated. Structure is a FAIL-level concern; the
# advisory articulation/sigma notes stay advisory.
echo "9b. Knowledge Graph Structure..."
# An explicit graph runtime must not silently fall back to another Python.
# Otherwise a missing or broken dependency can be hidden by a different env.
GH_PY="${SB_GRAPH_HEALTH_PY:-$PYTHON_BIN}"
if ! command -v "$GH_PY" >/dev/null 2>&1 || ! "$GH_PY" -c "import networkx" >/dev/null 2>&1; then
    echo "   [FAIL] graph-health runtime or networkx unavailable; graph structure NOT checked"
    echo "          Install requirements.txt in the selected runtime: $GH_PY"
    HAS_ERRORS=1
    EXIT_CODE=2
else
    GH_RC=0
    GH_OUT=$("$GH_PY" "${EXEC_DIR}/graph-health.py" --null-model 3 2>&1) || GH_RC=$?
    # Consume the whole stream and tolerate missing markers. A crash may
    # contain no report lines, and head can trigger SIGPIPE under pipefail.
    printf '%s\n' "$GH_OUT" | awk '/^  \[(OK|WARN|FAIL)\]/ {if (++n <= 8) print}'
    if [[ $GH_RC -ne 0 ]]; then
        echo "   [FAIL] graph-health did not complete successfully (exit $GH_RC):"
        printf '%s\n' "$GH_OUT" | awk 'NR <= 12 {print "     " $0}'
        HAS_ERRORS=1
        EXIT_CODE=2
    else
        echo "   [OK] no FAIL-level structural findings"
    fi
fi

# 10. Indexed Graph Integrity (SQLite)
echo "10. Indexed Graph Integrity..."
if TMP_GRAPH_ERR=$(mktemp); then
GRAPH_RC=0
GRAPH_REPORT=$("$PYTHON_BIN" - "$VAULT_ROOT" 2> "$TMP_GRAPH_ERR" <<'PYEOF'
import sys, sqlite3
from pathlib import Path

vault = Path(sys.argv[1])
db_path = vault / ".secondbrain" / "vault.fts5.db"
if not db_path.is_file():
    print("GRAPH_DB_MISSING")
    raise SystemExit(0)

conn = sqlite3.connect(db_path)
nodes = {row[0] for row in conn.execute("SELECT path FROM nodes")}
edges = conn.execute("SELECT source_path, target_path, rel FROM edges").fetchall()
sources = {row[0] for row in edges}
targets = {row[1] for row in edges}
unresolved = sorted(
    f"{source} -> {target} ({rel})"
    for source, target, rel in edges
    if source not in nodes or target not in nodes
)
islands = sorted(
    path for path in nodes
    if path.startswith("brain/")
    and not path.lower().endswith("/readme.md")
    and path not in sources
    and path not in targets
)
if unresolved:
    print(f"UNRESOLVED:{len(unresolved)}")
    for edge in unresolved:
        print(f"  [UNRESOLVED GRAPH EDGE] {edge}")
if islands:
    print(f"ISLANDS:{len(islands)}")
    for path in islands:
        print(f"  [INSTITUTIONAL ISLAND] {path}")
if not unresolved and not islands:
    print("OK")
conn.close()
PYEOF
) || GRAPH_RC=$?
if ! cat -- "$TMP_GRAPH_ERR" >&2; then
    echo "   [FAIL] Indexed graph stderr replay incomplete"
    HAS_ERRORS=1
    EXIT_CODE=2
fi
if [[ $GRAPH_RC -ne 0 ]]; then
    echo "   [FAIL] Indexed graph integrity incomplete (exit $GRAPH_RC):"
    printf '%s\n' "$GRAPH_REPORT"
    HAS_ERRORS=1
    EXIT_CODE=2
else
if echo "$GRAPH_REPORT" | awk '/UNRESOLVED:/ {found=1} END {exit !found}'; then
    echo "   [FAIL] $(echo "$GRAPH_REPORT" | grep -o 'UNRESOLVED:[0-9]*' | cut -d: -f2) unresolved graph edge(s):"
    echo "$GRAPH_REPORT" | grep '\[UNRESOLVED GRAPH EDGE\]' | sed 's/^/   /'
    HAS_ERRORS=1
    EXIT_CODE=2
fi
if echo "$GRAPH_REPORT" | awk '/ISLANDS:/ {found=1} END {exit !found}'; then
    echo "   [FAIL] $(echo "$GRAPH_REPORT" | grep -o 'ISLANDS:[0-9]*' | cut -d: -f2) institutional island(s):"
    echo "$GRAPH_REPORT" | grep '\[INSTITUTIONAL ISLAND\]' | sed 's/^/   /'
    HAS_ERRORS=1
    EXIT_CODE=2
fi
if echo "$GRAPH_REPORT" | awk '/GRAPH_DB_MISSING/ {found=1} END {exit !found}'; then
    echo "   [WARN] Graph database is missing; run build-fts.sh --rebuild"
    HAS_WARNINGS=1
    if [[ $EXIT_CODE -eq 0 ]]; then EXIT_CODE=1; fi
elif echo "$GRAPH_REPORT" | awk '/^OK$/ {found=1} END {exit !found}'; then
    echo "   [OK] No unresolved graph edges or institutional islands"
fi

fi

else
    echo "   [FAIL] Indexed graph integrity incomplete: cannot allocate stderr report"
    HAS_ERRORS=1
    EXIT_CODE=2
fi

cd "$VAULT_ROOT"
if [[ -n $(git status --porcelain 2>/dev/null) ]]; then
    echo "   [INFO] Uncommitted changes in work tree:"
    git status --short | awk 'NR <= 10 {print "      " $0}'
else
    echo "   [OK] Working tree clean"
fi

# Summary
echo ""
echo "=== Summary ==="
if [[ $HAS_ERRORS -eq 1 ]]; then
    echo "[FAIL] Errors detected"
    EXIT_CODE=2
elif [[ $HAS_WARNINGS -eq 1 ]]; then
    echo "[WARN] Passed with warnings"
    EXIT_CODE=1
else
    echo "[PASS] All checks passed"
    EXIT_CODE=0
fi

exit $EXIT_CODE
