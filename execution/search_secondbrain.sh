#!/usr/bin/env bash
# execution/search_secondbrain.sh
# Backward compatibility search wrapper: uses search-fts.sh by default, or ripgrep if --path is specified.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $# -gt 0 && "$1" == "--path" ]]; then
    SEARCH_PATH="$2"
    shift 2
    exec rg --line-number --no-heading "$*" "$SEARCH_PATH"
else
    exec "${SCRIPT_DIR}/search-fts.sh" "$@"
fi
