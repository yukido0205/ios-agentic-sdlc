#!/usr/bin/env bash
# scripts/init-worktree.sh — Thin shell entrypoint delegating to scripts/init_worktree.py
#
# Usage:
#   ./scripts/init-worktree.sh <TICKET> [--type bug|task|slice] [--slug <slug>] [--branch <name>] [--from <ref>] [--link-pods]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/init_worktree.py" "$@"
