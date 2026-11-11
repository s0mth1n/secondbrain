#!/usr/bin/env bash
# execution/incremental-index.sh
# Backward compatibility wrapper: delegates to execution/build-fts.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${SCRIPT_DIR}/build-fts.sh" "$@"
