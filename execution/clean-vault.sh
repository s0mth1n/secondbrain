#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/vault-locked.py" "${SECOND_BRAIN_DIR:-$(cd "${SCRIPT_DIR}/.." && pwd)}" "${SCRIPT_DIR}/clean-vault-body.sh" "$@"
