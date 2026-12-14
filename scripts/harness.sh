#!/bin/sh
# Recreate local agent integrations. Usage: setup-agents.sh [tool...]
set -eu

cd "$(git rev-parse --show-toplevel)"

command -v bd >/dev/null 2>&1 || {
    echo "bd not found on PATH" >&2
    exit 1
}

# Default to all three if no tools are named
[ "$#" -gt 0 ] || set -- claude codex cursor

for tool do
    bd setup "$tool"
done