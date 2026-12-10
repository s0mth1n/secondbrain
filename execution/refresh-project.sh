#!/usr/bin/env bash
# execution/refresh-project.sh
# Refreshes the AST repomap for a project to prevent context drift.
# Usage:
#   refresh-project.sh <project_name_or_repo_path>
#   refresh-project.sh --all

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
PROJECTS_DIR="${VAULT_DIR}/context/projects"
VENV_DIR="${VAULT_DIR}/.venv"

ensure_venv() {
    if [[ ! -d "$VENV_DIR" ]]; then
        echo "[INFO] Setting up Python virtual environment for repomap..."
        python3 -m venv "$VENV_DIR" || return 1
        if ! "${VENV_DIR}/bin/pip" install tree_sitter==0.21.3 tree_sitter_languages >/dev/null 2>&1; then
            echo "[WARN] tree-sitter install failed: repomaps will omit C/C++/Java skeletons. Retry: ${VENV_DIR}/bin/pip install tree_sitter==0.21.3 tree_sitter_languages" >&2
        fi
    fi
}

refresh_single() {
    python3 "${SCRIPT_DIR}/refresh_commit.py" --check-recovery "$VAULT_DIR" || return 1
    local target="$1"
    local repo_path=""
    local project_name=""
    local md_file=""
    local preexisting_staged=false
    local preexisting_capsule_work=false
    local capsule_status=""
    local capsule_flags=""
    local capsule_fingerprint=""
    local generated_hash=""
    local index_status=0
    git -C "$VAULT_DIR" diff --cached --quiet || index_status=$?
    case "$index_status" in
        0) ;;
        1) preexisting_staged=true ;;
        *)
            echo "[ERROR] Cannot inspect the Git index; project refresh was not started." >&2
            return 1
            ;;
    esac

    if [[ -d "$target" ]]; then
        repo_path=$(realpath "$target")
        project_name=$(basename "$repo_path")
        md_file="${PROJECTS_DIR}/${project_name}.md"
    else
        project_name="${target%.md}"
        md_file="${PROJECTS_DIR}/${project_name}.md"
        python3 "${SCRIPT_DIR}/refresh_write.py" "$VAULT_DIR" "$md_file" || return 1
        if [[ -L "$md_file" ]]; then
            echo "[ERROR] Refusing symlink capsule; no refresh started." >&2
            return 1
        fi
        if [[ -e "$md_file" && ! -f "$md_file" ]]; then
            echo "[ERROR] Refusing non-regular capsule; no refresh started." >&2
            return 1
        fi
        if [[ -f "$md_file" ]]; then
            # Extract path from markdown frontmatter or body
            repo_path=$(awk -F'`' '/^\*\*Path\*\*:/ {print $2}' "$md_file")
        fi
        
        # Fallback lookups if not found in md_file
        if [[ -z "$repo_path" || ! -d "$repo_path" ]]; then
            for candidate in "${HOME}/hermesworks/repos/${project_name}" "${HOME}/pro/${project_name}" "${HOME}/${project_name}"; do
                if [[ -d "$candidate" ]]; then
                    repo_path="$candidate"
                    break
                fi
            done
        fi
    fi

    if [[ -z "$repo_path" || ! -d "$repo_path" ]]; then
        echo "[WARN] Could not resolve valid repository path for project: ${project_name}" >&2
        return 1
    fi

    python3 "${SCRIPT_DIR}/refresh_write.py" "$VAULT_DIR" "$md_file" || return 1
    if ! capsule_fingerprint=$(python3 "${SCRIPT_DIR}/refresh_write.py" --fingerprint "$VAULT_DIR" "$md_file"); then
        echo "[ERROR] Cannot snapshot capsule before generation; refresh not started." >&2
        return 1
    fi
    if ! capsule_status=$(git -C "$VAULT_DIR" status --porcelain=v1 --untracked-files=normal --ignored=matching -- "$md_file"); then
        echo "[ERROR] Cannot inspect capsule worktree; refresh not started." >&2
        return 1
    fi
    [[ -n "$capsule_status" ]] && preexisting_capsule_work=true
    if ! capsule_flags=$(git -C "$VAULT_DIR" ls-files -v -- "$md_file"); then
        echo "[ERROR] Cannot inspect capsule Git flags; refresh not started." >&2
        return 1
    fi
    case "$capsule_flags" in
        [a-z]*|S\ *) preexisting_capsule_work=true ;;
    esac
    echo "[INFO] Refreshing repomap for ${project_name} at ${repo_path}..."
    ensure_venv || return 1

    local tmp_map
    tmp_map=$(mktemp) || return 1
    if [[ -x "${VENV_DIR}/bin/python3" ]]; then
        "${VENV_DIR}/bin/python3" "${VAULT_DIR}/execution/repomap.py" "$repo_path" > "$tmp_map" || { rm -f -- "$tmp_map"; return 1; }
    else
        python3 "${VAULT_DIR}/execution/repomap.py" "$repo_path" > "$tmp_map" || { rm -f -- "$tmp_map"; return 1; }
    fi

    local today
    today=$(date -I)

    # Synthesize new content preserving curated knowledge sections
    if ! generated_hash=$(python3 - "$md_file" "$project_name" "$repo_path" "$today" "$tmp_map" "$SCRIPT_DIR" "$VAULT_DIR" "$capsule_fingerprint" <<'PYEOF'
import sys, os, re, hashlib

md_file, project_name, repo_path, today, tmp_map_path, helper_dir, vault_dir, expected_fingerprint = sys.argv[1:9]
sys.path.insert(0, helper_dir)
from refresh_write import snapshot, write_capsule, fingerprint
original_bytes, original_stat = snapshot(md_file, vault_dir)
if fingerprint(original_bytes, original_stat) != expected_fingerprint:
    raise SystemExit('Refusing refresh: capsule changed during generation; current capsule unchanged.')

with open(tmp_map_path, 'r', encoding='utf-8') as fp:
    repomap_content = fp.read().strip()

if not repomap_content:
    raise SystemExit('Refusing refresh: generated map is empty; capsule unchanged.')

BEGIN = '<!-- secondbrain:generated-repomap:begin -->'
END = '<!-- secondbrain:generated-repomap:end -->'
if BEGIN in repomap_content or END in repomap_content:
    raise SystemExit('Refusing refresh: generated map collides with ownership markers; capsule unchanged.')
fence = None
for line in repomap_content.splitlines():
    m = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$',line)
    if m:
        marker = m.group(1)
        if fence is None:
            fence = (marker[0],len(marker))
        elif marker[0] == fence[0] and len(marker) >= fence[1] and not m.group(2).strip():
            fence = None
if fence is not None:
    raise SystemExit('Refusing refresh: generated map contains an unclosed code fence; capsule unchanged.')
block = BEGIN + "\n" + repomap_content + "\n" + END
existing = None
preserved_content = None
if original_bytes is not None:
    existing = original_bytes.decode('utf-8')
    lines = existing.splitlines(keepends=True)
    # Markers embedded in examples, malformed markers and duplicate regions
    # are uncertain ownership, never permission to delete a document tail.
    begins = [i for i,line in enumerate(lines) if BEGIN in line]
    ends = [i for i,line in enumerate(lines) if END in line]
    if begins or ends:
        if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
            raise SystemExit('Refusing refresh: malformed or duplicate generated-map markers; capsule unchanged.')
        lo,hi = begins[0],ends[0]
        if lines[lo].strip() != BEGIN or lines[hi].strip() != END:
            raise SystemExit('Refusing refresh: generated-map markers must occupy their own lines; capsule unchanged.')
        fence = None
        for number,line in enumerate(lines[:hi]):
            if number == lo and fence is not None:
                raise SystemExit('Refusing refresh: generated-map marker is inside a code fence; capsule unchanged.')
            m = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$',line.rstrip('\r\n'))
            if m:
                marker = m.group(1)
                if fence is None:
                    fence = (marker[0],len(marker))
                elif marker[0] == fence[0] and len(marker) >= fence[1] and not m.group(2).strip():
                    fence = None
        if fence is not None:
            raise SystemExit('Refusing refresh: generated-map marker is inside a code fence; capsule unchanged.')
        newline = '\r\n' if lines[lo].endswith('\r\n') else '\n'
        end_newline = '\r\n' if lines[hi].endswith('\r\n') else '\n' if lines[hi].endswith('\n') else ''
        preserved_content = (''.join(lines[:lo]) + block.replace('\n',newline)
                             + end_newline + ''.join(lines[hi+1:]))
    else:
        # Existing legacy generated headings cannot be distinguished from
        # authored prose/fenced examples. Require explicit ownership markers.
        if re.search(r'(?m)^ {0,3}(?:#+[ \t]+(?:Repomap for:|Structure)|```text)',existing):
            raise SystemExit('Refusing refresh: legacy generated boundary is uncertain; add explicit generated-map markers after reviewing the capsule. Capsule unchanged.')
        # No candidate generated boundary: retain the whole document, including
        # metadata, whitespace, code fences and authored suffixes.
        newline = '\r\n' if '\r\n' in existing else '\n'
        gap = '' if existing.endswith(newline * 2) else newline if existing.endswith(newline) else newline * 2
        preserved_content = existing + gap + block.replace('\n',newline) + newline

curated_section = ""

def parse_simple_yaml(text):
    data = {}
    current_key, current_sub = None, None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line or line.strip().startswith('#'): continue
        indent = len(line) - len(line.lstrip())
        trimmed = line.strip()
        if indent == 0 and ':' in trimmed:
            k, v = trimmed.split(':', 1)
            current_key, current_sub = k.strip(), None
            data[current_key] = {} if v.strip() == '' else v.strip(' "\'')
        elif indent == 2 and current_key is not None:
            if trimmed.startswith('-'):
                if not isinstance(data.get(current_key), list): data[current_key] = []
                data[current_key].append(trimmed[1:].strip(' "\''))
            elif ':' in trimmed:
                sub_k, sub_v = trimmed.split(':', 1)
                sub_k, sub_v = sub_k.strip(), sub_v.strip()
                if not isinstance(data.get(current_key), dict): data[current_key] = {}
                current_sub = sub_k
                data[current_key][sub_k] = [] if sub_v == '' else sub_v.strip(' "\'')
        elif indent == 4 and current_key is not None and current_sub is not None:
            if trimmed.startswith('-'):
                if not isinstance(data[current_key].get(current_sub), list):
                    data[current_key][current_sub] = []
                data[current_key][current_sub].append(trimmed[1:].strip(' "\''))
    return data

# Fallback: if no curated section exists in md, check if project.yaml has files to synthesize
yaml_file = os.path.join(os.path.dirname(md_file), f"{project_name}.yaml")
if existing is None and not curated_section and os.path.exists(yaml_file):
    try:
        with open(yaml_file, 'r', encoding='utf-8') as yfp:
            raw_yaml = yfp.read()
        ydata = parse_simple_yaml(raw_yaml)
        files_dict = ydata.get('files', {})
        if isinstance(files_dict, dict) and any(files_dict.values()):
            lines = ["\n## Core Architecture & Knowledge Map"]
            for role, flist in files_dict.items():
                if flist:
                    if isinstance(flist, str): flist = [flist]
                    wikis = [f"[[{os.path.basename(f)[:-3]}]]" for f in flist if f.endswith('.md')]
                    if wikis:
                        formatted_wikis = ' | '.join(wikis)
                        lines.append(f"- **{role.capitalize()}**: {formatted_wikis}")
            if len(lines) > 1:
                curated_section = "\n" + "\n".join(lines) + "\n"
    except Exception as e:
        print(f"Warning synthesizing knowledge map: {e}", file=sys.stderr)

new_content = f"""---
tags:
  - project
status: active
updated: {today}
---
# Project: {project_name}

**Path**: `{repo_path}`{curated_section}

{block}
"""

updated = (preserved_content if preserved_content is not None else new_content).encode('utf-8')
write_capsule(md_file, updated, original_bytes, original_stat, vault_dir)
with open(tmp_map_path, 'wb') as snapshot_file:
    snapshot_file.write(updated)
print(hashlib.sha256(updated).hexdigest())
PYEOF
    ); then
        rm -f -- "$tmp_map"
        echo "[ERROR] Project refresh refused or failed; capsule was not staged or committed." >&2
        return 1
    fi
    # Keep private generated bytes until immutable snapshot commit finishes.

    # Never consume the user's staged work or replace a staged capsule blob.
    # Check both before generation and immediately before any staging.
    index_status=0
    git -C "$VAULT_DIR" diff --cached --quiet || index_status=$?
    if [[ "$index_status" -gt 1 ]]; then
        echo "[ERROR] Repomap updated, but Git index inspection failed; no automatic staging or commit was attempted." >&2
        rm -f -- "$tmp_map"
        return 1
    fi
    if [[ "$preexisting_capsule_work" == true ]]; then
        echo "[OK] Repomap updated; auto-commit deferred because the capsule had preexisting worktree changes or restrictive Git flags." >&2
        rm -f -- "$tmp_map"
        return 0
    fi
    if [[ "$preexisting_staged" == true || "$index_status" -eq 1 ]]; then
        echo "[OK] Repomap updated; auto-commit deferred because the Git index contains staged work." >&2
        rm -f -- "$tmp_map"
        return 0
    fi
    if ! python3 "${SCRIPT_DIR}/refresh_write.py" --matches "$VAULT_DIR" "$md_file" "$generated_hash"; then
        echo "[ERROR] Capsule changed after refresh; automatic staging and commit refused. Current worktree left untouched." >&2
        rm -f -- "$tmp_map"
        return 1
    fi
    local commit_result
    if ! commit_result=$(python3 "${SCRIPT_DIR}/refresh_commit.py" "$VAULT_DIR" "$md_file" "$tmp_map" "$generated_hash" "docs(context): refresh repomap for ${project_name}"); then
        rm -f -- "$tmp_map"
        echo "[WARN] Repomap updated, but Git commit failed or policy requires manual review; inspect diagnostics. No worktree reread commit was attempted." >&2
        return 1
    fi
    rm -f -- "$tmp_map"
    case "$commit_result" in
        committed\ *) echo "[OK] Updated repomap and committed: ${project_name}.md" ;;
        unchanged) echo "[OK] Repomap up to date: ${project_name}.md" ;;
        *) echo "[ERROR] Unexpected immutable commit result; inspect repository state." >&2; return 1 ;;
    esac
}

if [[ $# -eq 0 || "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    echo "Usage: $0 <project-name | path-to-repo | --all>"
    exit 0
fi

# Cooperating refreshes serialize the full generation/write/Git sequence.
# Directory flock creates no vault lockfile. Other editors, ingest, and Git
# commands do not participate, so this is not arbitrary-editor protection.
if ! command -v flock >/dev/null; then
    echo "[ERROR] flock is required for cooperating refresh exclusion." >&2
    exit 1
fi
if ! refresh_git_common=$(git -C "$VAULT_DIR" rev-parse --path-format=absolute --git-common-dir); then
    echo "[ERROR] Cannot inspect the Git index or locate Git common directory; refresh not started." >&2
    exit 1
fi
if ! exec {refresh_lock_fd}< "$refresh_git_common"; then
    echo "[ERROR] Cannot open Git common directory for refresh exclusion." >&2
    exit 1
fi
if ! flock -n "$refresh_lock_fd"; then
    echo "[ERROR] Another cooperating refresh holds this repository; retry after it finishes." >&2
    exit 1
fi

if [[ "$1" == "--all" ]]; then
    path_status=0
    python3 "${SCRIPT_DIR}/refresh_write.py" --allow-missing "$VAULT_DIR" || path_status=$?
    case "$path_status" in
        0) ;;
        3) exit 0 ;;
        *) exit 1 ;;
    esac
else
    python3 "${SCRIPT_DIR}/refresh_write.py" "$VAULT_DIR" || exit 1
fi

if [[ "$1" == "--all" ]]; then
    echo "=== Refreshing All Ingested Project Repomaps ==="
    aggregate_status=0
    for f in "${PROJECTS_DIR}"/*.md; do
        [[ -f "$f" ]] || continue
        [[ -L "$f" ]] && continue
        pname=$(basename "$f" .md)
        refresh_single "$pname" || aggregate_status=1
    done
    exit "$aggregate_status"
else
    refresh_single "$1"
fi
