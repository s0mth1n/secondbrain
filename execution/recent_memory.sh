#!/usr/bin/env bash
# execution/recent_memory.sh
# Show recently modified notes in sebrain

set -euo pipefail

REAL_SCRIPT="$(readlink -f "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(cd "$(dirname "${REAL_SCRIPT}")" && pwd)"
DEFAULT_VAULT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SEBRAIN_DIR="${SECOND_BRAIN_DIR:-${DEFAULT_VAULT}}"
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

# Read names as filesystem values, never split them into timestamp lines.
python3 - "$SEBRAIN_DIR" "$LIMIT" <<'PYRECENT'
import datetime
import os
import stat
import sys

root, limit = sys.argv[1:]
# Strip zeros before conversion so arbitrarily padded/oversized limits remain
# harmless oversized selections without hitting Python's integer digit cap.
limit = limit.lstrip("0") or "0"
maximum = int(limit) if len(limit) < 16 else sys.maxsize
os.chdir(root)
rows = []
def walk_error(error):
    raise error
for directory, dirs, files in os.walk(".", followlinks=False, onerror=walk_error):
    if directory == ".":
        dirs[:] = [name for name in dirs if name not in (".tmp", ".git")]
    for name in files:
        if not name.endswith(".md"):
            continue
        path = os.path.join(directory, name)
        info = os.stat(path, follow_symlinks=False)
        if stat.S_ISREG(info.st_mode):
            rows.append((info.st_mtime_ns // 1_000_000_000, path))
rows.sort(reverse=True)
def display_path(value):
    return "".join("\\\\" if c == "\\" else
                   "\\n" if c == "\n" else "\\r" if c == "\r" else
                   "\\t" if c == "\t" else
                   "\\x%02x" % ord(c) if ord(c) < 32 or ord(c) == 127 else c
                   for c in value)
for timestamp, path in rows[:maximum]:
    date = datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
    print(date + "  " + display_path(path))
PYRECENT
