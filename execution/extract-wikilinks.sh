#!/usr/bin/env bash
# Extract wikilinks from Markdown files, ignoring fenced code examples.
# Usage: extract-wikilinks.sh [file_or_dir] [simple|detailed|json|csv]
# Each format also accepts its --format spelling.

set -euo pipefail

TARGET="${1:-${HOME}/secondbrain/brain}"
FORMAT="${2-simple}"
case "$FORMAT" in
    --simple) FORMAT=simple ;;
    --detailed) FORMAT=detailed ;;
    --json) FORMAT=json ;;
    --csv) FORMAT=csv ;;
    simple|detailed|json|csv) ;;
    *) echo "Error: format must be simple, detailed, json or csv" >&2; exit 2 ;;
esac

# All CSV fields stay quoted. Double any literal quote inside a field.
csv_record() {
    local separator="" value
    for value in "$@"; do
        value="${value//\"/\"\"}"
        printf '%s"%s"' "$separator" "$value"
        separator=,
    done
    printf '\n'
}

# shellcheck disable=SC2094
extract_from_file() {
    local file="$1"
    local format="$2"
    local line_num=0
    local in_fence=false
    local fence_char=""
    local fence_length=0
    local marker_char
    local marker
    local rest
    local trimmed
    local line_matches
    local wikilink
    local inner
    local target
    local alias
    local section
    local block
    local after_hash

    while IFS= read -r line || [[ -n "$line" ]]; do
        line_num=$((line_num + 1))
        trimmed="${line#"${line%%[![:space:]]*}"}"

        if [[ "$trimmed" == '```'* || "$trimmed" == '~~~'* ]]; then
            if [[ "$trimmed" == '```'* ]]; then
                marker_char='`'
            else
                marker_char='~'
            fi
            marker="$marker_char"
            rest="${trimmed#?}"
            while [[ ${#marker} -lt ${#trimmed} && "$rest" == "$marker_char"* ]]; do
                marker+="$marker_char"
                rest="${rest:1}"
            done
            if [[ ${#marker} -ge 3 ]]; then
                if [[ "$in_fence" == false ]]; then
                    in_fence=true
                    fence_char="$marker_char"
                    fence_length=${#marker}
                elif [[ "$marker_char" == "$fence_char" && -z "${rest//[[:space:]]/}" && ${#marker} -ge "$fence_length" ]]; then
                    in_fence=false
                    fence_length=0
                fi
                continue
            fi
        fi
        [[ "$in_fence" == true ]] && continue

        [[ "$line" == *'[['* ]] || continue
        line_matches=()
        regex_rest="$line"
        while [[ "$regex_rest" =~ \[\[([^]]*)\]\] ]]; do
            line_matches+=("[[${BASH_REMATCH[1]}]]")
            regex_rest="${regex_rest#*"${BASH_REMATCH[0]}"}"
        done
        for wikilink in "${line_matches[@]}"; do
            [[ -z "$wikilink" ]] && continue
            inner="${wikilink#[[}"
            inner="${inner%]]}"

            target=""
            alias=""
            section=""
            block=""

            if [[ "$inner" == *"|"* ]]; then
                target="${inner%%|*}"
                target="${target%\\}"
                alias="${inner#*|}"
            else
                target="$inner"
            fi

            if [[ "$target" == *"#^"* ]]; then
                section="${target%%#^*}"
                block="${target#*#^}"
                target="$section"
            elif [[ "$target" == *"#"* ]]; then
                section="${target%%#*}"
                after_hash="${target#*#}"
                block="${after_hash#^}"
                target="$section"
            fi

            case "$format" in
                simple)
                    printf '%s\n' "$target"
                    ;;
                detailed)
                    echo "$file|$line_num|$target|$alias|$section|$block"
                    ;;
                json)
                    jq -n \
                        --arg file "$file" \
                        --arg line "$line_num" \
                        --arg target "$target" \
                        --arg alias "$alias" \
                        --arg section "$section" \
                        --arg block "$block" \
                        '{file: $file, line: ($line|tonumber), target: $target, alias: $alias, section: $section, block: $block}'
                    ;;
                csv)
                    csv_record "$file" "$line_num" "$target" "$alias" "$section" "$block"
                    ;;
            esac
        done
    done < "$file"
}

if [[ -f "$TARGET" ]]; then
    extract_from_file "$TARGET" "$FORMAT"
elif [[ -d "$TARGET" ]]; then
    # Collect before emitting: process substitution hides find failures and can
    # turn an unreadable subtree into a successful partial extraction.
    scan_files=$(mktemp)
    trap 'rm -f -- "$scan_files"' EXIT
    if ! find "$TARGET" -name "*.md" -type f -print0 > "$scan_files"; then
        echo "Error: wikilink directory scan incomplete" >&2
        exit 2
    fi
    if [[ "$FORMAT" == "csv" ]]; then
        echo "file,line,target,alias,section,block"
    fi
    while IFS= read -r -d '' file; do
        extract_from_file "$file" "$FORMAT"
    done < "$scan_files"
else
    echo "Error: $TARGET is not a file or directory" >&2
    exit 1
fi
