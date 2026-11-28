#!/usr/bin/env bash
# execution/context-capsule.sh
# Assemble a bounded, token-efficient project context capsule for agent consumption.
# Zero external dependencies — uses Python standard library only.
# Usage: context-capsule.sh <project>

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT="${VAULT_DIR}"
PROJECTS_DIR="${VAULT}/context/projects"
SHOW_RELAY=true
PROJECT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --)
            shift
            if [[ $# -gt 0 && -z "$PROJECT" ]]; then
                PROJECT="$1"
            fi
            break
            ;;
        --no-relay)
            SHOW_RELAY=false
            shift
            ;;
        *)
            if [[ -z "$PROJECT" ]]; then
                PROJECT="$1"
            fi
            shift
            ;;
    esac
done

if [[ -z "$PROJECT" ]]; then
    echo "Usage: $0 <project> [--no-relay]" >&2
    echo "Available capsules in context/projects/:" >&2
    for f in "${PROJECTS_DIR}"/*.yaml "${PROJECTS_DIR}"/*.json "${PROJECTS_DIR}"/*.md; do
        [[ -f "$f" ]] && basename "$f" | sed 's/\.[^.]*$//' >&2
    done | sort -u >&2
    exit 1
fi

if [[ "$SHOW_RELAY" == true ]]; then
    echo "======================================"
    echo "    AGENT RELAY STATE (BATON)         "
    echo "======================================"
    if [[ -f "${VAULT}/relay/STATE.md" ]]; then
        cat "${VAULT}/relay/STATE.md"
    else
        echo "No active relay state."
    fi
    echo -e "\n======================================\n"
fi

# Run bounded capsule synthesizer in Python
python3 - "$PROJECT" "$VAULT" <<'PYEOF'
import sys, os, json, re

project, vault = sys.argv[1:3]
projects_dir = os.path.join(vault, "context", "projects")

# Check possible capsule files
yaml_path = os.path.join(projects_dir, f"{project}.yaml")
json_path = os.path.join(projects_dir, f"{project}.json")
md_path = os.path.join(projects_dir, f"{project}.md")

if not os.path.exists(yaml_path) and not os.path.exists(json_path) and not os.path.exists(md_path):
    print(f"Error: capsule not found for '{project}' in context/projects/", file=sys.stderr)
    sys.exit(1)

total_chars = 0
MAX_CHARS = 16_000 # ~4,000 tokens hard ceiling

def emit(text):
    global total_chars
    remaining = MAX_CHARS - total_chars
    if remaining <= 0:
        return False
    if len(text) > remaining:
        print(text[:remaining])
        print("\n\n... [context capsule truncated to 4,000 tokens budget]")
        total_chars += remaining
        return False
    else:
        print(text)
        total_chars += len(text)
        return True

def parse_simple_yaml(text):
    data = {}
    current_key = None
    current_sub = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line or line.strip().startswith('#'):
            continue
        indent = len(line) - len(line.lstrip())
        trimmed = line.strip()
        if indent == 0 and ':' in trimmed:
            k, v = trimmed.split(':', 1)
            k, v = k.strip(), v.strip()
            current_key = k
            current_sub = None
            if v == '': data[k] = {}
            elif v.startswith('[') and v.endswith(']'):
                data[k] = [x.strip().strip('"\'') for x in v[1:-1].split(',') if x.strip()]
            else: data[k] = v.strip('"\'')
        elif indent == 2 and current_key is not None:
            if trimmed.startswith('-'):
                val = trimmed[1:].strip().strip('"\'')
                if not isinstance(data.get(current_key), list): data[current_key] = []
                data[current_key].append(val)
            elif ':' in trimmed:
                sub_k, sub_v = trimmed.split(':', 1)
                sub_k, sub_v = sub_k.strip(), sub_v.strip()
                if not isinstance(data.get(current_key), dict): data[current_key] = {}
                current_sub = sub_k
                if sub_v == '': data[current_key][sub_k] = []
                elif sub_v.startswith('[') and sub_v.endswith(']'):
                    data[current_key][sub_k] = [x.strip().strip('"\'') for x in sub_v[1:-1].split(',') if x.strip()]
                else: data[current_key][sub_k] = sub_v.strip('"\'')
        elif indent == 4 and current_key is not None and current_sub is not None:
            if trimmed.startswith('-'):
                val = trimmed[1:].strip().strip('"\'')
                if not isinstance(data[current_key].get(current_sub), list):
                    data[current_key][current_sub] = []
                data[current_key][current_sub].append(val)
    return data

# 1. Output structured metadata & linked notes if YAML/JSON exists
capsule_file = yaml_path if os.path.exists(yaml_path) else (json_path if os.path.exists(json_path) else None)
if capsule_file:
    try:
        with open(capsule_file, 'r', encoding='utf-8') as fp:
            raw_text = fp.read()
        if capsule_file.endswith('.json'):
            c = json.loads(raw_text)
        else:
            try:
                import yaml
                c = yaml.safe_load(raw_text) or {}
            except ImportError:
                c = parse_simple_yaml(raw_text)
        
        proj_name = c.get('project', project)
        status = c.get('status', 'active')
        desc = str(c.get('description', '')).strip()
        tags = c.get('tags', [])
        if isinstance(tags, str): tags = [tags]
        last_updated = c.get('last_updated', 'unknown')

        emit(f"# Context Capsule: {proj_name} ({status})\n")
        if desc: emit(f"{desc}\n")
        if tags: emit(f"**Tags**: {', '.join(tags)}")
        emit(f"**Last updated**: {last_updated}\n\n---\n")

        files_sec = c.get('files', {})
        if isinstance(files_sec, dict):
            # Prioritized loading: MOCs/Architecture (notes) -> Decisions -> Lessons -> References -> Backlog
            priority_roles = ['notes', 'decisions', 'lessons', 'references', 'ideas', 'directives']
            ordered_roles = [r for r in priority_roles if r in files_sec] + [r for r in files_sec if r not in priority_roles]

            for role in ordered_roles:
                flist = files_sec[role]
                if not flist: continue
                if isinstance(flist, str): flist = [flist]
                emit(f"## Active {role.capitalize()}\n")
                for fpath in flist:
                    full = os.path.join(vault, fpath)
                    if not os.path.exists(full):
                        emit(f"> *Missing file*: `{fpath}`\n")
                        continue
                    try:
                        with open(full, 'r', encoding='utf-8') as fp:
                            f_body = fp.read().strip()
                        # Cap individual note length to 2,500 chars so one note doesn't starve the capsule
                        if len(f_body) > 2500:
                            f_body = f_body[:2500] + "\n\n... [note truncated for capsule budget]"
                        if not emit(f"### `{fpath}`\n{f_body}\n\n---\n"):
                            break
                    except OSError as e:
                        emit(f"> *Error reading* `{fpath}`: {e}\n")
    except Exception as e:
        print(f"Warning reading capsule: {e}", file=sys.stderr)

# 2. Output repomap if available
if os.path.exists(md_path):
    try:
        with open(md_path, 'r', encoding='utf-8') as fp:
            md_content = fp.read().strip()

        # Check repository drift if git repository exists
        repo_path = None
        m = re.search(r'\*\*Path\*\*:\s*`([^`]+)`', md_content)
        if m:
            repo_path = m.group(1).strip()

        if not repo_path:
            for candidate in [os.path.join(os.environ.get("HOME", ""), "pro", project),
                              os.path.join(os.environ.get("HOME", ""), "hermesworks", "repos", project),
                              os.path.join(os.environ.get("HOME", ""), project)]:
                if os.path.isdir(candidate):
                    repo_path = candidate
                    break

        drift_warning = ""
        if repo_path and os.path.isdir(os.path.join(repo_path, ".git")):
            git_dir = os.path.join(repo_path, ".git")
            latest_git_ts = 0
            for f in ["HEAD", "index", "FETCH_HEAD", "ORIG_HEAD"]:
                p = os.path.join(git_dir, f)
                if os.path.exists(p):
                    latest_git_ts = max(latest_git_ts, os.path.getmtime(p))
            capsule_mtime = os.path.getmtime(md_path)
            if latest_git_ts > capsule_mtime + 300:
                drift_warning = f"> **[TIP: REPOSITORY DRIFT DETECTED]** `{repo_path}` has changes since this repomap was updated. Run `sb refresh {project}` to refresh.\n\n"

        emit(f"## Repository Architecture & Structure\n\n{drift_warning}{md_content}\n")
    except Exception as e:
        print(f"Warning reading repomap: {e}", file=sys.stderr)

est_tokens = total_chars // 4
print(f"\n<!-- Estimated token volume: ~{est_tokens} tokens -->")
PYEOF
