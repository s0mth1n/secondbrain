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
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
PROJECTS_DIR="${VAULT_DIR}/context/projects"
VENV_DIR="${VAULT_DIR}/.venv"

ensure_venv() {
    if [[ ! -d "$VENV_DIR" ]]; then
        echo "[INFO] Setting up Python virtual environment for repomap..."
        python3 -m venv "$VENV_DIR"
        "${VENV_DIR}/bin/pip" install tree_sitter==0.21.3 tree_sitter_languages >/dev/null 2>&1 || true
    fi
}

refresh_single() {
    local target="$1"
    local repo_path=""
    local project_name=""
    local md_file=""

    if [[ -d "$target" ]]; then
        repo_path=$(realpath "$target")
        project_name=$(basename "$repo_path")
        md_file="${PROJECTS_DIR}/${project_name}.md"
    else
        project_name="${target%.md}"
        md_file="${PROJECTS_DIR}/${project_name}.md"
        if [[ -L "$md_file" ]]; then
            md_file=$(realpath "$md_file")
            project_name=$(basename "$md_file" .md)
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

    echo "[INFO] Refreshing repomap for ${project_name} at ${repo_path}..."
    ensure_venv

    local tmp_map
    tmp_map=$(mktemp)
    if [[ -x "${VENV_DIR}/bin/python3" ]]; then
        "${VENV_DIR}/bin/python3" "${VAULT_DIR}/execution/repomap.py" "$repo_path" > "$tmp_map"
    else
        python3 "${VAULT_DIR}/execution/repomap.py" "$repo_path" > "$tmp_map"
    fi

    local today
    today=$(date -I)

    # Synthesize new content preserving curated knowledge sections
    python3 - "$md_file" "$project_name" "$repo_path" "$today" "$tmp_map" <<'PYEOF'
import sys, os, re

md_file, project_name, repo_path, today, tmp_map_path = sys.argv[1:6]

with open(tmp_map_path, 'r', encoding='utf-8') as fp:
    repomap_content = fp.read().strip()

curated_section = ""
if os.path.exists(md_file):
    with open(md_file, 'r', encoding='utf-8') as fp:
        existing = fp.read()
    # Extract curated content between **Path**: ... and repomap header
    m = re.search(r'\*\*Path\*\*:[^\n]*\n\n?(.*?)(?=\n#+ Repomap for:|\n#+ Structure|\n```text|\Z)', existing, re.DOTALL)
    if m:
        extracted = m.group(1).strip()
        extracted = re.sub(r'#+\s*Repomap for:[^\n]*', '', extracted).strip()
        if extracted:
            curated_section = f"\n\n{extracted}\n"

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
if not curated_section and os.path.exists(yaml_file):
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

{repomap_content}
"""

with open(md_file, 'w', encoding='utf-8') as fp:
    fp.write(new_content)
PYEOF
    rm -f "$tmp_map"

    # Stage and commit
    git -C "$VAULT_DIR" add "$md_file"
    if ! git -C "$VAULT_DIR" diff --cached --quiet; then
        git -C "$VAULT_DIR" commit -m "docs(context): refresh repomap for ${project_name}" >/dev/null 2>&1 || true
        echo "[OK] Updated repomap and committed: ${project_name}.md"
    else
        echo "[OK] Repomap up to date: ${project_name}.md"
    fi
}

if [[ $# -eq 0 || "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    echo "Usage: $0 <project-name | path-to-repo | --all>"
    exit 0
fi

if [[ "$1" == "--all" ]]; then
    echo "=== Refreshing All Ingested Project Repomaps ==="
    for f in "${PROJECTS_DIR}"/*.md; do
        [[ -f "$f" ]] || continue
        [[ -L "$f" ]] && continue
        pname=$(basename "$f" .md)
        refresh_single "$pname" || true
    done
else
    refresh_single "$1"
fi
