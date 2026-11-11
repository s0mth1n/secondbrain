#!/usr/bin/env bash
# execution/build-fts.sh
# Build, rebuild, or incrementally update SQLite FTS5 index and relational graph for secondbrain notes.
# Delegates to execution/indexer.py with canonical target resolution and plane classification.
# Usage:
#   build-fts.sh [--rebuild] [vault_path]
#   build-fts.sh --upsert <file_path> [vault_path]
#   build-fts.sh --delete <file_path> [vault_path]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/indexer.py" "$@"
