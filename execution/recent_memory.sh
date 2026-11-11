#!/usr/bin/env bash
# execution/recent_memory.sh
# Show recently modified notes in sebrain

set -euo pipefail

SEBRAIN_DIR="${HOME}/secondbrain"
DEFAULT_LIMIT=20

# Parse arguments
LIMIT="${1:-$DEFAULT_LIMIT}"

# Validate limit is a number
if ! [[ "$LIMIT" =~ ^[0-9]+$ ]]; then
    echo "Error: Limit must be a number"
    echo "Usage: $0 [limit]"
    echo "Example: $0 10"
    exit 1
fi

# Find recently modified markdown files, excluding .tmp and .git
cd "$SEBRAIN_DIR"
find . -name "*.md" \
    ! -path "./.tmp/*" \
    ! -path "./.git/*" \
    -type f \
    -exec stat -c '%Y %n' {} \; |
    sort -rn |
    head -n "$LIMIT" |
    while read -r timestamp filepath; do
        # Convert timestamp to readable date
        date_str=$(date -d @"$timestamp" '+%Y-%m-%d %H:%M')
        # Show relative path from sebrain
        echo "$date_str  $filepath"
    done