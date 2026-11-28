#!/usr/bin/env bash
# Manual note moves are disabled until identity-safe preflight and recovery exist.
# Do not move first and then attempt link repairs: failures leave a broken vault.
set -euo pipefail
printf '%s\n' 'Error: move-note is disabled because safe link rewriting and recovery are not implemented. No files were moved or rewritten.' >&2
exit 2
