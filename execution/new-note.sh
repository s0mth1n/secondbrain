#!/usr/bin/env bash
# execution/new-note.sh
# OKF note scaffolder with frontmatter schema and git auto-commit
# Usage: new-note.sh <type> <slug> [--title "Title"] [--tags tag1,tag2]
# Types: decision, lesson, note, reference, idea

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT="${VAULT_DIR}"
TYPE="${1:-}"
SLUG="${2:-}"
TITLE=""
TAGS=""
PROJECT=""
BODY=""
DATE=$(date +%Y-%m-%d)
PREEXISTING_STAGED=false
if ! git -C "${VAULT_DIR}" diff --cached --quiet; then
    PREEXISTING_STAGED=true
fi

while [[ $# -gt 0 ]]; do
    case "$1" in
        --title)   TITLE="$2"; shift 2 ;;
        --tags)    TAGS="$2"; shift 2 ;;
        --project) PROJECT="$2"; shift 2 ;;
        --body)    BODY="$2"; shift 2 ;;
        *) shift ;;
    esac
done

[[ -z "$TYPE" || -z "$SLUG" ]] && {
    echo "Usage: $0 <decision|lesson|note|reference|idea> <slug> [--title 'Title'] [--tags tag1,tag2] [--project project_name] [--body 'Content']" >&2
    exit 1
}

# Strip leading date prefix from slug if already provided by caller
SLUG=$(echo "$SLUG" | sed -E 's/^[0-9]{4}-[0-9]{2}-[0-9]{2}-//')

case "$TYPE" in
    decision|DecisionRecord)  DIR="brain/decisions"; FILE="${DATE}-${SLUG}.md"; OKF_TYPE="DecisionRecord" ;;
    lesson|LessonRecord)      DIR="brain/lessons";   FILE="${DATE}-${SLUG}.md"; OKF_TYPE="LessonRecord" ;;
    note|Concept)            DIR="brain/notes";     FILE="${SLUG}.md";          OKF_TYPE="Concept" ;;
    reference|Reference)     DIR="brain/references"; FILE="${SLUG}.md";          OKF_TYPE="Reference" ;;
    idea|IdeaRecord)         DIR="brain/ideas";     FILE="${DATE}-${SLUG}.md"; OKF_TYPE="IdeaRecord" ;;
    *)
        echo "Unknown type: $TYPE. Use: decision, lesson, note, reference, idea" >&2
        exit 1
        ;;
esac

# --- Slug guard ----------------------------------------------------------
# A slug must be a single path-safe filename token. Refuse anything that
# would turn prose or a path into a directory path.
#
# HISTORY, because this has now failed twice:
#
# 1. 2026-09-27: unparsed note prose reached the filesystem as a 4-level empty
#    directory tree named after the note's own H1 and first paragraph, with
#    the prose slashes ("991 / 767 / 479") acting as path separators.
#
# 2. 2026-09-30: a first guard rejected '/', '\', '#', '[' and ']' but was
#    still bypassed by `sb note a/b` and `sb note ./x`, which created
#    brain/notes/a/b.md and brain/notes/./x.md. Checking characters alone is
#    not sufficient -- what matters is whether the RESOLVED path stays inside
#    the vault. Both checks are therefore present: one on the slug, one on the
#    resolved destination below.
if [[ -z "$SLUG" ]]; then
    echo "Refusing to create a note: slug is empty." >&2
    exit 1
fi
if [[ "$SLUG" =~ [[:space:]] ]]; then
    echo "Refusing to create a note: slug contains whitespace." >&2
    echo "  got: ${SLUG:0:120}" >&2
    echo "  Pass a short kebab-case title, e.g. audit-every-breakpoint." >&2
    exit 1
fi
# Allow [A-Za-z0-9._-] only. Rejects '/', '\', '#', '[', ']', '..' as a path
# component, and every shell metacharacter.
if [[ ! "$SLUG" =~ ^[A-Za-z0-9._-]+$ ]]; then
    echo "Refusing to create a note: slug is not a safe filename token." >&2
    echo "  got: ${SLUG:0:120}" >&2
    echo "  allowed: letters, digits, dot, underscore, hyphen." >&2
    exit 1
fi
if [[ "$SLUG" == *..* ]]; then
    echo "Refusing to create a note: slug contains '..'." >&2
    exit 1
fi
if [[ ${#SLUG} -gt 120 ]]; then
    echo "Refusing to create a note: slug is ${#SLUG} chars (max 120)." >&2
    exit 1
fi

DEST="${VAULT}/${DIR}/${FILE}"
[[ -f "$DEST" ]] && { echo "Already exists: $DEST" >&2; exit 1; }
# Second line of defence: prove the destination is inside the vault AFTER
# resolution. The slug guard checks characters; this catches anything that
# still manages to build an escaping path -- a symlinked category directory,
# unexpected interpolation, or a future change that weakens the guard above.
DEST_ABS=$(readlink -f -- "$(dirname "$DEST")" 2>/dev/null || echo "$DEST")
VAULT_ABS=$(readlink -f -- "$VAULT" 2>/dev/null || echo "$VAULT")
case "$DEST_ABS/" in
    "$VAULT_ABS"/*) ;;
    *)
        echo "Refusing to create a note: destination escapes the vault." >&2
        echo "  dest:  $DEST_ABS" >&2
        echo "  vault: $VAULT_ABS" >&2
        exit 1
        ;;
esac
# Serialize with the vault's other writers (store.py / MCP server and
# write_concept.sh use the same lock file). One writer per machine at a
# time; held for the rest of this script (write + index + commit).
mkdir -p "${VAULT}/.secondbrain"
exec 9>"${VAULT}/.secondbrain/write.lock"
flock -x 9

mkdir -p "$(dirname "$DEST")"

if [[ -z "$TITLE" ]]; then
    TITLE=$(echo "$SLUG" | tr '-' ' ' | awk '{for(i=1;i<=NF;i++) $i=toupper(substr($i,1,1)) substr($i,2)}1')
fi

TAG_LIST="  - ${TYPE,,}"
if [[ -n "$TAGS" ]]; then
    TAG_LIST=$(echo "$TAGS" | tr ',' '\n' | awk '{print "  - " $0}')
fi

# Detect project association from --project or tags
PROJECT_MATCH=""
if [[ -n "$PROJECT" ]]; then
    PROJECT_MATCH="$PROJECT"
else
    for t in $(echo "${TAGS}" | tr ',' ' '); do
        if [[ -f "${VAULT}/context/projects/${t}.yaml" || -f "${VAULT}/context/projects/${t}.md" ]]; then
            PROJECT_MATCH="$t"
            break
        fi
    done
fi

LINKS_BLOCK="links: []"
RELATED_BLOCK="## Related Knowledge\n- **Vault Index**: [[INDEX]]"

if [[ -n "$PROJECT_MATCH" ]]; then
    LINKS_LIST="  - target: context/projects/${PROJECT_MATCH}.md\n    rel: related_to"
    RELATED_ITEMS="- **Project Capsule**: [[context/projects/${PROJECT_MATCH}.md]]"
    
    # Check if project overview exists
    if compgen -G "${VAULT}/brain/notes/*${PROJECT_MATCH}*overview*.md" > /dev/null; then
        MATCHED_OVERVIEW=$(compgen -G "${VAULT}/brain/notes/*${PROJECT_MATCH}*overview*.md" | head -n 1)
        OVERVIEW_REL=$(realpath --relative-to="$VAULT" "$MATCHED_OVERVIEW")
        OVERVIEW_STEM=$(basename "$MATCHED_OVERVIEW" .md)
        LINKS_LIST="${LINKS_LIST}\n  - target: ${OVERVIEW_REL}\n    rel: related_to"
        RELATED_ITEMS="${RELATED_ITEMS}\n- **Central Overview**: [[${OVERVIEW_STEM}]]"
    fi
    LINKS_BLOCK="links:\n${LINKS_LIST}"
    RELATED_BLOCK="## Related Knowledge\n${RELATED_ITEMS}"
fi

cat > "$DEST" <<FRONTMATTER
---
type: ${OKF_TYPE}
title: "${TITLE}"
generated:
  by: agent
  at: ${DATE}T00:00:00Z
# new-note captures user-provided findings; verification remains explicit through
# the "sb verify" workflow and is not implied by creating a note.
verified: []
stale_after: $(date -d "+90 days" +%Y-%m-%d 2>/dev/null || date -v+90d +%Y-%m-%d 2>/dev/null || echo "2026-12-31")T00:00:00Z
wiki_key: ${SLUG}
truth_state: current
$(echo -e "$LINKS_BLOCK")
tags:
${TAG_LIST}
---

# ${TITLE}

## Context

## Key Information
${BODY}

$(echo -e "$RELATED_BLOCK")
FRONTMATTER

# Heredoc expansion introduces a final blank line. Normalize the generated
# file so diff hygiene requires exactly one terminal newline.
python3 - "$DEST" <<'PYEOF'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
path.write_text(path.read_text(encoding="utf-8").rstrip() + "\n")
PYEOF

echo "Created: $DEST"

# If associated with a known project capsule, register under files in YAML
if [[ -n "$PROJECT_MATCH" && -f "${VAULT}/context/projects/${PROJECT_MATCH}.yaml" ]]; then
    python3 - "${VAULT}" "${PROJECT_MATCH}" "${DIR}/${FILE}" "${TYPE}" <<'PYEOF'
import sys, os, re

vault, project, rel_path, note_type = sys.argv[1:5]
yaml_file = os.path.join(vault, "context", "projects", f"{project}.yaml")
if os.path.isfile(yaml_file):
    try:
        with open(yaml_file, 'r', encoding='utf-8') as fp:
            text = fp.read()
        if rel_path not in text:
            cat_key = f"{note_type}s" if not note_type.endswith('s') else note_type
            if f"  {cat_key}:" in text:
                new_text = re.sub(rf"(  {cat_key}:\n)", rf"\1    - {rel_path}\n", text, count=1)
            elif "files:" in text:
                new_text = re.sub(r"(files:\n)", rf"\1  {cat_key}:\n    - {rel_path}\n", text, count=1)
            else:
                new_text = text.rstrip() + f"\nfiles:\n  {cat_key}:\n    - {rel_path}\n"
            with open(yaml_file, 'w', encoding='utf-8') as fp:
                fp.write(new_text)
            print(f"[OK] Registered {rel_path} in context/projects/{project}.yaml")
    except Exception as e:
        print(f"Warning updating capsule YAML: {e}", file=sys.stderr)
PYEOF
fi

# Auto-register note into INDEX.md
python3 - "${VAULT}" "${DIR}/${FILE}" "${OKF_TYPE}" "${TITLE}" "${DATE}" "${PROJECT_MATCH}" <<'PYEOF'
import sys, os, re

vault, rel_path, okf_type, title, date_str, project = sys.argv[1:7]
index_path = os.path.join(vault, "INDEX.md")
slug = os.path.basename(rel_path)[:-3]
scope = project.title() if project else "General"

if os.path.isfile(index_path):
    try:
        with open(index_path, "r", encoding="utf-8") as fp:
            index_text = fp.read()

        if slug not in index_text:
            if okf_type == "DecisionRecord":
                header_regex = r"(\|\s*Date\s*\|\s*Decision\s*\|\s*Scope\s*\|\s*Context\s*\|\n\|[-|\s]+\|\n)"
                row = f"| {date_str} | [[{slug}|{title}]] | {scope} | {title} |\n"
                index_text = re.sub(header_regex, rf"\1{row}", index_text, count=1)
            elif okf_type == "LessonRecord":
                header_regex = r"(\|\s*Date\s*\|\s*Lesson\s*\|\s*Scope\s*\|\s*Prevention\s*\|\n\|[-|\s]+\|\n)"
                row = f"| {date_str} | [[{slug}|{title}]] | {scope} | Follow operational prevention guidelines |\n"
                index_text = re.sub(header_regex, rf"\1{row}", index_text, count=1)
            elif okf_type == "Concept":
                header_regex = r"(\|\s*Note\s*\|\s*Scope\s*\|\s*Topic\s*\|\n\|[-|\s]+\|\n)"
                row = f"| [[{slug}|{title}]] | {scope} | {title} |\n"
                index_text = re.sub(header_regex, rf"\1{row}", index_text, count=1)

            with open(index_path, "w", encoding="utf-8") as fp:
                fp.write(index_text)
            print(f"[OK] Registered [[{slug}]] in INDEX.md")
    except Exception as e:
        print(f"Warning updating INDEX.md: {e}", file=sys.stderr)
PYEOF

# Recompile boot catalog
python3 "${VAULT}/execution/compile-index.py" >/dev/null 2>&1 || true

# Incrementally update FTS index
"${VAULT}/execution/build-fts.sh" --upsert "$DEST" >/dev/null 2>&1 || true

# Commit only when the Git index was empty at entry. If the user already had
# staged work, leave every generated file unstaged instead of rewriting either
# their index or a shared generated file's staged blob.
REL_NOTE_PATHS=("${DIR}/${FILE}" "INDEX.md" "BOOT_INDEX.md")
if [[ -n "$PROJECT_MATCH" ]]; then
    REL_NOTE_PATHS+=("context/projects/${PROJECT_MATCH}.yaml")
fi

if [[ "$PREEXISTING_STAGED" == true ]]; then
    echo "[OK] Note created; auto-commit deferred because the Git index already contains staged work." >&2
    exit 0
fi

for rel_path in "${REL_NOTE_PATHS[@]}"; do
    if [[ -f "${VAULT}/${rel_path}" ]]; then
        git -C "$VAULT" add -- "$rel_path"
    fi
done

if ! git -C "$VAULT" diff --cached --quiet -- "${REL_NOTE_PATHS[@]}"; then
    git -C "$VAULT" commit -m "docs(brain): create ${TYPE} ${FILE%.md}" -- "${REL_NOTE_PATHS[@]}"
    echo "[OK] Automatically committed note to git: ${FILE}"
fi
