#!/usr/bin/env bash
# execution/merge-driver-frontmatter.sh
# Git merge driver for markdown files with YAML frontmatter
# Refuses to guess on ambiguous merges - exits with conflict instead of corrupting
# Usage: merge-driver-frontmatter.sh %O %A %B %P
# Configure in .gitattributes: *.md merge=frontmatter
# And in .git/config: [merge "frontmatter"] driver = ./execution/merge-driver-frontmatter.sh %O %A %B %P

set -euo pipefail

ANCESTOR="${1:-}"
OURS="${2:-}"
THEIRS="${3:-}"
OUTPUT="${4:-}"

if [[ -z "$ANCESTOR" || -z "$OURS" || -z "$THEIRS" || -z "$OUTPUT" ]]; then
    echo "Usage: $0 <ancestor> <ours> <theirs> <output>" >&2
    exit 1
fi

# A failed extraction must not be mistaken for an empty merge input.
# Git supplies regular temporary files; explicit direct callers get the same guard.
for input in "$ANCESTOR" "$OURS" "$THEIRS"; do
    if [[ ! -f "$input" || ! -r "$input" ]]; then
        echo "Error: Merge input is not a readable regular file: $input" >&2
        exit 2
    fi
done

# Classify each input once. A failed read is not a body-only document.
read_fence() {
    local first_line
    first_line=$(head -n 1 -- "$1") || {
        echo "Error: Merge input first-line read failed: $1" >&2
        return 2
    }
    if [[ "$first_line" == '---' ]]; then
        printf true
    else
        printf false
    fi
}
ANCESTOR_FENCE=$(read_fence "$ANCESTOR") || exit 2
OURS_FENCE=$(read_fence "$OURS") || exit 2
THEIRS_FENCE=$(read_fence "$THEIRS") || exit 2

# Log merge attempt for audit. `set -u` is active and git does not always export
# HOME (notably in CI and some sandboxes), which killed the driver on an unbound
# variable before it reached any real work. In a linked worktree `.git` is a
# pointer file, not a directory, so the old `$PWD/.git` fallback made the mkdir
# below fail and its error replaced the merge's own diagnostic. Ask git for the
# real git dir, fall back to TMPDIR, and never let logging failure stop the merge
# or mask what it reports.
merge_log_path() {
    if [[ -n "${HOME:-}" ]]; then
        printf '%s/.secondbrain/merge-log.txt' "$HOME"
        return 0
    fi
    local git_dir
    if git_dir="$(git rev-parse --git-dir 2>/dev/null)" && [[ -n "$git_dir" ]]; then
        printf '%s/secondbrain/merge-log.txt' "$git_dir"
        return 0
    fi
    printf '%s/secondbrain-merge-%s.log' "${TMPDIR:-/tmp}" "$(id -u)"
}
MERGE_LOG="$(merge_log_path)"
mkdir -p "$(dirname "$MERGE_LOG")" 2>/dev/null || true
printf '[%s] MERGE: ancestor=%s ours=%s theirs=%s output=%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$ANCESTOR" "$OURS" "$THEIRS" "$OUTPUT" \
    >> "$MERGE_LOG" 2>/dev/null || true

# Helper: extract frontmatter (between --- delimiters)
extract_frontmatter() {
    local file="$1"
    if [[ "$2" == true ]]; then
        # Start AFTER the opening fence, and drop the closing one.
        #
        # The original `awk '/^---$/{if(++c==2) exit} c==1'` kept the leading
        # `---` in the output. PyYAML reads that as a document start marker, so
        # the parsed ancestor was `{}` rather than the real frontmatter. With
        # an empty ancestor, every key that differs between ours and theirs
        # looks like a conflicting edit, so the driver refused to merge any
        # two branches that touched frontmatter at all. Verified 2026-09-30:
        # two branches adding disjoint keys (tags vs wiki_key) produced
        # "Frontmatter merge conflict - refusing to guess" and exit 1.
        awk 'NR==1 && /^---$/ {inside=1; next} /^---$/ && inside {exit} inside' "$file"
    fi
}

# Helper: extract body (everything after frontmatter)
extract_body() {
    local file="$1"
    if [[ "$2" == true ]]; then
        awk 'NR==1 {next} !body && /^---$/ {body=1; next} body {print}' "$file"
    else
        cat "$file"
    fi
}

# Helper: merge YAML frontmatter with refuse-to-guess semantics
merge_frontmatter() {
    local ancestor_fm="$1"
    local ours_fm="$2"
    local theirs_fm="$3"
    local output_fm="$4"

    # Resolve a Python that HAS PyYAML. OKF v0.2 frontmatter nests two levels
    # (links: -> - target -> rel/source_id/valid_from/confidence), which the
    # hand-rolled fallback parser in this script cannot represent: it handles
    # indent 0 and 2 only, so `links:` parses as an empty dict and every
    # - target: is silently dropped. Demonstrated 2026-09-30: merging two
    # one-edge notes produced
    #     links:
    #       - target: OURS.md
    #       - target: THEIRS.md
    # with every `rel:` and `confidence:` gone, and git reported a CLEAN
    # merge. With 523 typed edges in this vault that is silent data loss.
    #
    # So: prefer the vault venv (which has PyYAML), fall back to any python3
    # that can import it, and if none can, fail the merge loudly rather than
    # corrupt it. A merge driver that exits non-zero produces a conflict the
    # user sees; one that silently loses fields does not.
    local py=""
    local candidate dir
    # Look for a PyYAML-capable Python in this order:
    #   1. $SB_MERGE_PYTHON, if set
    #   2. the vault's .venv, found by walking UP from this script
    #   3. any python3/python on PATH that can import yaml
    #
    # The walk-up matters because git is configured with a driver path that
    # may be a copy of this file outside the vault (a bare test repo, a
    # worktree). Assuming the vault is the script's own parent directory
    # silently missed the real .venv and fell through to a system python3
    # without PyYAML -- which then hard-failed every merge instead of
    # corrupting it. Failing was the right outcome, but it was the wrong
    # cause, so a legitimate merge was refused.
    dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    local venv_found=""
    for _ in 1 2 3 4; do
        if [[ -x "$dir/.venv/bin/python" ]]; then venv_found="$dir/.venv/bin/python"; break; fi
        dir="$(dirname "$dir")"
        [[ "$dir" == "/" || -z "$dir" ]] && break
    done
    for candidate in "${SB_MERGE_PYTHON:-}" "$venv_found" python3 python; do
        [[ -z "$candidate" ]] && continue
        if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "import yaml" >/dev/null 2>&1; then
            py="$candidate"
            break
        fi
    done
    if [[ -z "$py" ]]; then
        echo "merge-driver-frontmatter: no Python with PyYAML found." >&2
        echo "  OKF v0.2 frontmatter nests links: two levels deep, which this" >&2
        echo "  script's fallback parser cannot round-trip. Merging without" >&2
        echo "  PyYAML silently drops every edge field. Refusing to merge." >&2
        echo "  Fix: .venv/bin/pip install pyyaml, or set SB_MERGE_PYTHON." >&2
        return 1
    fi

    "$py" - "$ancestor_fm" "$ours_fm" "$theirs_fm" "$output_fm" <<'PYEOF'
import sys, os, json, re

ancestor_path, ours_path, theirs_path, output_path = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]

def parse_simple_yaml(text):
    data = {}
    current_key = None
    current_sub = None
    for line in text.splitlines():
        trimmed = line.rstrip()
        if not trimmed or trimmed.strip().startswith('#'):
            continue
        indent = len(trimmed) - len(trimmed.lstrip())
        s = trimmed.strip()
        if indent == 0 and ':' in s:
            k, v = s.split(':', 1)
            k, v = k.strip(), v.strip()
            current_key, current_sub = k, None
            if v == '':
                data[k] = {}
            elif v.startswith('[') and v.endswith(']'):
                data[k] = [x.strip().strip('"\'') for x in v[1:-1].split(',') if x.strip()]
            else:
                data[k] = v.strip('"\'')
        elif indent == 2 and current_key is not None:
            if s.startswith('-'):
                val = s[1:].strip().strip('"\'')
                if not isinstance(data.get(current_key), list):
                    data[current_key] = []
                data[current_key].append(val)
            elif ':' in s:
                sub_k, sub_v = s.split(':', 1)
                sub_k, sub_v = sub_k.strip(), sub_v.strip()
                if not isinstance(data.get(current_key), dict):
                    data[current_key] = {}
                current_sub = sub_k
                if sub_v == '':
                    data[current_key][sub_k] = []
                elif sub_v.startswith('[') and sub_v.endswith(']'):
                    data[current_key][sub_k] = [x.strip().strip('"\'') for x in sub_v[1:-1].split(',') if x.strip()]
                else:
                    data[current_key][sub_k] = sub_v.strip('"\'')
        elif indent == 4 and current_key is not None and current_sub is not None:
            if s.startswith('-'):
                val = s[1:].strip().strip('"\'')
                if not isinstance(data[current_key].get(current_sub), list):
                    data[current_key][current_sub] = []
                data[current_key][current_sub].append(val)
    return data

def dump_simple_yaml(data):
    lines = []
    for k, v in data.items():
        if isinstance(v, list):
            lines.append(f"{k}:")
            for item in v:
                lines.append(f"  - {item}")
        elif isinstance(v, dict):
            lines.append(f"{k}:")
            for sub_k, sub_v in v.items():
                if isinstance(sub_v, list):
                    lines.append(f"  {sub_k}:")
                    for item in sub_v:
                        lines.append(f"    - {item}")
                else:
                    lines.append(f"  {sub_k}: {sub_v}")
        else:
            lines.append(f"{k}: {v}")
    return '\n'.join(lines) + '\n'

def load_yaml(path):
    if not path or not os.path.exists(path):
        return {}
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read().strip()
        if not content:
            return {}
        try:
            import yaml
            return yaml.safe_load(content) or {}
        except ImportError:
            # Reached only if a caller invokes the embedded script directly,
            # bypassing the interpreter check in merge_frontmatter(). Fail
            # loudly: the fallback parser below cannot represent OKF's
            # two-level `links:` and would silently drop edge fields.
            sys.exit("merge driver requires PyYAML; refusing to guess")

def save_yaml(data, path):
    with open(path, 'w', encoding='utf-8') as f:
        try:
            import yaml
            yaml.dump(data, f, sort_keys=False, default_flow_style=False, allow_unicode=True)
        except ImportError:
            sys.exit("merge driver requires PyYAML; refusing to guess")

ancestor = load_yaml(ancestor_path)
ours = load_yaml(ours_path)
theirs = load_yaml(theirs_path)

def merge_dicts(a, o, t, path=''):
    # Seed from the ancestor ONLY for keys unchanged on BOTH sides.
    #
    # The original `result = dict(a)` resurrected any key one side had
    # deleted: `a` was copied wholesale and the loop only ever revisited keys
    # present in ours or theirs, so a key absent from OURS reappeared from the
    # ancestor and the merge exited 0. Verified 2026-09-30: OURS dropped
    # `tags`, THEIRS was untouched, and the output still had it. A merge must
    # be able to DELETE a key or an intentional removal can never land.
    result = {k: v for k, v in a.items() if k in o and k in t and o[k] == t[k] == v}
    # Preserve input insertion order rather than hash-randomized set order.
    # Unchanged ancestor keys seeded above stay first, then this traversal
    # handles ancestor/ours/theirs-only keys in stable source order.
    all_keys = dict.fromkeys([*a, *o, *t])
    
    for k in all_keys:
        current_path = f'{path}.{k}' if path else k

        # 3-way conflict: the key exists in the ancestor, ONE side deleted it
        # and the other left it untouched. There is no principled automatic
        # answer -- keeping it silently ignores a deliberate deletion, and
        # dropping it silently discards an unchanged value. Report it.
        if k in a and ((k not in o and k in t) or (k in o and k not in t)):
            print(
                f'CONFLICT in frontmatter at {current_path}: deleted on one side, '
                f'unchanged on the other (ancestor={a[k]!r}, ours={o.get(k, "<absent>")!r}, '
                f'theirs={t.get(k, "<absent>")!r})',
                file=sys.stderr,
            )
            sys.exit(1)

        if k in o and k in t:
            if o[k] == t[k]:
                result[k] = o[k]
            elif isinstance(o[k], list) and isinstance(t[k], list):
                # OKF `links:` is a list of DICTS, so a plain `set` of items
                # raises "unhashable type: dict" and killed the merge with a
                # bare traceback. Dedupe on a canonical JSON key instead.
                # Edges are compared on their full field set, so two entries
                # differing only in `rel` are both kept rather than silently
                # collapsed.
                seen = set()
                combined = []
                for item in o[k] + t[k]:
                    try:
                        key = json.dumps(item, sort_keys=True, default=str)
                    except (TypeError, ValueError):
                        key = repr(item)
                    if key not in seen:
                        seen.add(key)
                        combined.append(item)
                result[k] = combined
            elif isinstance(o[k], dict) and isinstance(t[k], dict):
                result[k] = merge_dicts(a.get(k, {}), o[k], t[k], current_path)
            else:
                print(f'CONFLICT in frontmatter at {current_path}: ours={o[k]} theirs={t[k]}', file=sys.stderr)
                sys.exit(1)
        elif k in o:
            result[k] = o[k]
        elif k in t:
            result[k] = t[k]
        # else: present only in the ancestor. One side deleted it and the
        # other left it alone -- honour the deletion and drop the key.
        # The previous `else: result[k] = t[k]` resurrected every key a
        # branch had removed, so a merge could never delete frontmatter.
    
    return result

merged = merge_dicts(ancestor, ours, theirs)
save_yaml(merged, output_path)
PYEOF

    return $?
}

merge_body() {
    local ancestor_body="$1"
    local ours_body="$2"
    local theirs_body="$3"
    local output_body="$4"

    git merge-file -p "$ours_body" "$ancestor_body" "$theirs_body" > "$output_body"
    return $?
}

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

if ! extract_frontmatter "$ANCESTOR" "$ANCESTOR_FENCE" > "$TMP_DIR/ancestor_fm.yaml"; then
    echo "Error: Merge input extraction failed (fm): $ANCESTOR" >&2
    exit 2
fi
if ! extract_frontmatter "$OURS" "$OURS_FENCE" > "$TMP_DIR/ours_fm.yaml"; then
    echo "Error: Merge input extraction failed (fm): $OURS" >&2
    exit 2
fi
if ! extract_frontmatter "$THEIRS" "$THEIRS_FENCE" > "$TMP_DIR/theirs_fm.yaml"; then
    echo "Error: Merge input extraction failed (fm): $THEIRS" >&2
    exit 2
fi

if ! extract_body "$ANCESTOR" "$ANCESTOR_FENCE" > "$TMP_DIR/ancestor_body.md"; then
    echo "Error: Merge input extraction failed (body): $ANCESTOR" >&2
    exit 2
fi
if ! extract_body "$OURS" "$OURS_FENCE" > "$TMP_DIR/ours_body.md"; then
    echo "Error: Merge input extraction failed (body): $OURS" >&2
    exit 2
fi
if ! extract_body "$THEIRS" "$THEIRS_FENCE" > "$TMP_DIR/theirs_body.md"; then
    echo "Error: Merge input extraction failed (body): $THEIRS" >&2
    exit 2
fi

FM_STATUS=0
if ! merge_frontmatter "$TMP_DIR/ancestor_fm.yaml" "$TMP_DIR/ours_fm.yaml" "$TMP_DIR/theirs_fm.yaml" "$TMP_DIR/merged_fm.yaml"; then
    FM_STATUS=1
    echo "Frontmatter merge conflict - refusing to guess" >> "$MERGE_LOG"
    {
        echo "<<<<<<< OURS"
        cat "$TMP_DIR/ours_fm.yaml" 2>/dev/null || true
        echo "======="
        cat "$TMP_DIR/theirs_fm.yaml" 2>/dev/null || true
        echo ">>>>>>> THEIRS"
    } > "$TMP_DIR/merged_fm.yaml"
fi

BODY_STATUS=0
merge_body "$TMP_DIR/ancestor_body.md" "$TMP_DIR/ours_body.md" "$TMP_DIR/theirs_body.md" "$TMP_DIR/merged_body.md" || BODY_STATUS=$?
# git merge-file returns 0 for clean, 1..127 for conflict counts,
# and a wrapped negative value for errors. Never publish error output.
if [[ $BODY_STATUS -gt 127 ]]; then
    echo "Error: Body merge did not complete (status $BODY_STATUS); output left unchanged." >&2
    exit 2
fi

# Decide the fence from EITHER side, not OURS alone.
#
# If one branch adds frontmatter to a note that had none while the other
# touches only the body, testing OURS alone fell through to the else branch
# and discarded the merged frontmatter entirely. Verified 2026-09-30: a
# merged `wiki_key` vanished and the driver still exited 0.
assemble_output() {
    if [[ "$OURS_FENCE" == true || "$THEIRS_FENCE" == true || "$ANCESTOR_FENCE" == true ]]; then
        printf '%s\n' '---' || return $?
        cat "$TMP_DIR/merged_fm.yaml" || return $?
        printf '%s\n' '---' || return $?
    fi
    cat "$TMP_DIR/merged_body.md"
}
if ! assemble_output > "$TMP_DIR/assembled.md"; then
    echo "Error: Merge output assembly failed; output left unchanged." >&2
    exit 2
fi
# Keep the existing destination write semantics. This final copy is not atomic.
cat "$TMP_DIR/assembled.md" > "$OUTPUT"

if [[ $FM_STATUS -ne 0 ]] || [[ $BODY_STATUS -ne 0 ]]; then
    echo "MERGE CONFLICT: manual resolution required" >> "$MERGE_LOG"
    exit 1
fi

echo "MERGE SUCCESS" >> "$MERGE_LOG"
exit 0
