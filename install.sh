#!/usr/bin/env bash
# install.sh — 1-click installer for ios-agentic-sdlc (Antigravity, Gemini CLI, Claude Code)
#
# Usage:
#   ./install.sh --project /path/to/ios-app [--target agy|claude|all] [--copy] [--with-root-scripts] [--stealth]
#   ./install.sh --global [--target agy|claude|all] [--copy]
#   ./install.sh --project /path/to/ios-app --uninstall
#   ./install.sh --global --uninstall

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="all"
MODE="symlink"
SCOPE=""
PROJECT_DIR=""
WITH_ROOT_SCRIPTS="false"
STEALTH="false"
ACTION="install"

GLOBAL_IGNORE_BEGIN="# >>> ios-agentic-sdlc >>>"
GLOBAL_IGNORE_END="# <<< ios-agentic-sdlc <<<"
GLOBAL_IGNORE_PATTERNS=(
  ".claude/rules/ios-*"
  ".claude/hooks/ios-*"
  ".claude/agents/ios-*"
  ".claude/scripts/*"
)

usage() {
  cat <<EOF
Usage:
  ./install.sh --project <path-to-ios-repo> [--target agy|claude|all] [--copy] [--with-root-scripts] [--stealth]
  ./install.sh --global [--target agy|claude|all] [--copy]
  ./install.sh (--project <dir> | --global) --uninstall

Options:
  --project <dir>       Install into a specific iOS project workspace (.agents/ and/or .claude/)
  --global              Install globally (~/.gemini/config/ and/or ~/.claude/)
  --target <name>       Platform: 'agy' (Antigravity & Gemini CLI), 'claude' (Claude Code), or 'all' (default: all)
  --copy                Copy files instead of creating symlinks (default: symlink so 'git pull' auto-updates)
  --with-root-scripts   Also symlink/copy helper scripts into <project>/scripts/ (opt-in to keep git status clean)
  --stealth             Store generated plans/ & .maestro/ outside the project under <kit>/work/<repo>/ and update ~/.gitignore_global
  --uninstall           Remove ios-agentic-sdlc files and hook registrations from the selected scope
  -h, --help            Show this help message
EOF
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      SCOPE="project"
      PROJECT_DIR="${2:-}"
      shift 2
      ;;
    --global)
      SCOPE="global"
      shift
      ;;
    --target)
      TARGET="${2:-all}"
      shift 2
      ;;
    --copy)
      MODE="copy"
      shift
      ;;
    --with-root-scripts)
      WITH_ROOT_SCRIPTS="true"
      shift
      ;;
    --stealth)
      STEALTH="true"
      shift
      ;;
    --uninstall)
      ACTION="uninstall"
      shift
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "Unknown option: $1"
      usage
      ;;
  esac
done

if [[ -z "$SCOPE" ]]; then
  usage
fi

link_or_copy() {
  local src="$1"
  local dst="$2"
  rm -rf "$dst"
  if [[ "$MODE" == "copy" ]]; then
    cp -R "$src" "$dst"
    if [[ -d "$dst" ]]; then
      find "$dst" -type d -name "__pycache__" -prune -exec rm -rf {} +
      find "$dst" -type f \( -name "*.pyc" -o -name "*.pyo" -o -name "*.pyd" \) -delete
    fi
  else
    ln -s "$src" "$dst"
  fi
}

install_into_dir() {
  local base_dir="$1"
  local include_hooks_json="$2"
  local platform="$3"

  mkdir -p "$base_dir/skills" "$base_dir/agents" "$base_dir/rules" "$base_dir/hooks" "$base_dir/scripts"

  for skill_path in "$REPO_DIR"/skills/ios-*; do
    [[ -d "$skill_path" ]] || continue
    skill_name="$(basename "$skill_path")"
    link_or_copy "$skill_path" "$base_dir/skills/$skill_name"
  done

  if [[ -d "$REPO_DIR/agents" ]]; then
    for agent_path in "$REPO_DIR"/agents/ios-*.md; do
      [[ -f "$agent_path" ]] || continue
      agent_name="$(basename "$agent_path")"
      if [[ "$platform" == "claude" ]]; then
        rm -rf "$base_dir/agents/$agent_name"
        python3 "$REPO_DIR/scripts/render_claude_agent.py" "$agent_path" "$base_dir/agents/$agent_name"
      else
        link_or_copy "$agent_path" "$base_dir/agents/$agent_name"
      fi
    done
  fi

  for rule_path in "$REPO_DIR"/rules/ios-*.md; do
    [[ -f "$rule_path" ]] || continue
    link_or_copy "$rule_path" "$base_dir/rules/$(basename "$rule_path")"
  done

  link_or_copy "$REPO_DIR/hooks/ios-guard.py" "$base_dir/hooks/ios-guard.py"

  for script_name in init-worktree.sh init_worktree.py xcode-build.py maestro-mcp-wrapper.py watch-daemon.py watch-jira.py watch-mr.py watchers; do
    if [[ -e "$REPO_DIR/scripts/$script_name" ]]; then
      link_or_copy "$REPO_DIR/scripts/$script_name" "$base_dir/scripts/$script_name"
    fi
  done

  if [[ "$include_hooks_json" == "true" && -f "$REPO_DIR/hooks/hooks.json" ]]; then
    if [[ -f "$base_dir/hooks.json" && ! -L "$base_dir/hooks.json" ]]; then
      python3 - "register" "$base_dir/hooks.json" "$REPO_DIR/hooks/hooks.json" <<'PY'
import json, sys
mode, dst_path, src_path = sys.argv[1], sys.argv[2], sys.argv[3]
dst = json.load(open(dst_path, encoding="utf-8"))
src = json.load(open(src_path, encoding="utf-8"))
dst.update(src)
with open(dst_path, "w", encoding="utf-8") as f:
    json.dump(dst, f, indent=2)
    f.write("\n")
PY
    else
      link_or_copy "$REPO_DIR/hooks/hooks.json" "$base_dir/hooks.json"
    fi
  fi
}

uninstall_from_dir() {
  local base_dir="$1"
  [[ -d "$base_dir" ]] || return 0

  rm -rf "$base_dir"/skills/ios-* "$base_dir"/agents/ios-*.md "$base_dir"/rules/ios-*.md "$base_dir/hooks/ios-guard.py"
  for script_name in init-worktree.sh init_worktree.py xcode-build.py maestro-mcp-wrapper.py watch-daemon.py watch-jira.py watch-mr.py watchers; do
    if [[ -L "$base_dir/scripts/$script_name" && "$(readlink "$base_dir/scripts/$script_name")" == "$REPO_DIR/"* ]]; then
      rm -f "$base_dir/scripts/$script_name"
    fi
  done

  if [[ -L "$base_dir/hooks.json" && "$(readlink "$base_dir/hooks.json")" == "$REPO_DIR/"* ]]; then
    rm -f "$base_dir/hooks.json"
  elif [[ -f "$base_dir/hooks.json" ]]; then
    python3 - "$base_dir/hooks.json" <<'PY'
import json, os, sys
p = sys.argv[1]
try:
    data = json.load(open(p, encoding="utf-8"))
except Exception:
    sys.exit(0)
if isinstance(data, dict):
    data.pop("ios-sdlc-guard", None)
    data.pop("ios-guard", None)
    if data:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    else:
        os.remove(p)
PY
  fi
}

manage_claude_pretool_hook() {
  local mode="$1"
  local settings_file="$2"
  python3 - "$mode" "$settings_file" <<'PY'
import json
import os
import sys

mode, settings_path = sys.argv[1], sys.argv[2]
hook_cmd = (
    'python3 -c \'import os,runpy; '
    'p=next((x for x in [".claude/hooks/ios-guard.py",'
    'os.path.expanduser("~/.claude/hooks/ios-guard.py")] '
    'if os.path.exists(x)), None); '
    'p and runpy.run_path(p, run_name="__main__")\''
)
hook_entry = {
    "matcher": "Write|Edit|MultiEdit|Bash",
    "hooks": [
        {
            "type": "command",
            "command": hook_cmd,
            "timeout": 5,
        }
    ],
}

if not os.path.exists(settings_path) and mode == "unregister":
    sys.exit(0)

data = {}
if os.path.exists(settings_path):
    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            print(f"⚠️  Skipped PreToolUse hook update: {settings_path} is not a JSON object.")
            sys.exit(0)
        data = loaded
    except Exception as exc:
        print(f"⚠️  Skipped PreToolUse hook update: could not parse {settings_path} ({exc}).")
        sys.exit(0)

hooks = data.get("hooks")
if mode == "unregister":
    if isinstance(hooks, dict) and isinstance(hooks.get("PreToolUse"), list):
        hooks["PreToolUse"] = [
            e for e in hooks["PreToolUse"]
            if not (isinstance(e, dict) and any("ios-guard.py" in str(h.get("command", "")) for h in (e.get("hooks") or [])))
        ]
        if not hooks["PreToolUse"]:
            hooks.pop("PreToolUse", None)
        if not hooks:
            data.pop("hooks", None)
        with open(settings_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        print(f"🗑  Removed Claude Code PreToolUse hook -> {settings_path}")
    sys.exit(0)

hooks = data.setdefault("hooks", {})
if not isinstance(hooks, dict):
    print(f"⚠️  Skipped PreToolUse hook registration: 'hooks' in {settings_path} is not a JSON object.")
    sys.exit(0)

pre_tool = hooks.setdefault("PreToolUse", [])
if not isinstance(pre_tool, list):
    print(f"⚠️  Skipped PreToolUse hook registration: 'hooks.PreToolUse' in {settings_path} is not a list.")
    sys.exit(0)

pre_tool[:] = [
    e for e in pre_tool
    if not (isinstance(e, dict) and any("ios-guard.py" in str(h.get("command", "")) for h in (e.get("hooks") or [])))
]
pre_tool.append(hook_entry)

os.makedirs(os.path.dirname(settings_path), exist_ok=True)
with open(settings_path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
    f.write("\n")
print(f"✅ Registered Claude Code PreToolUse hook -> {settings_path}")
PY
}

global_ignore_file() {
  local f
  f="$(git config --global core.excludesfile || true)"
  [[ -n "$f" ]] || { f="$HOME/.gitignore_global"; git config --global core.excludesfile "$f"; }
  echo "${f/#\~/$HOME}"
}

remove_global_ignore_block() {
  local f="$1"
  [[ -f "$f" ]] || return 0
  grep -qF "$GLOBAL_IGNORE_BEGIN" "$f" 2>/dev/null || return 0
  awk -v b="$GLOBAL_IGNORE_BEGIN" -v e="$GLOBAL_IGNORE_END" \
    '$0==b{skip=1;next} $0==e{skip=0;next} !skip' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
}

add_global_ignore_block() {
  local f="$1"
  remove_global_ignore_block "$f"
  {
    echo "$GLOBAL_IGNORE_BEGIN"
    printf '%s\n' "${GLOBAL_IGNORE_PATTERNS[@]}"
    echo "$GLOBAL_IGNORE_END"
  } >> "$f"
}

setup_stealth_workdir() {
  local repo_name common_dir dir
  common_dir="$(git -C "$PROJECT_DIR" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
  if [[ -n "$common_dir" ]]; then
    repo_name="$(basename "$(dirname "$common_dir")")"
  else
    repo_name="$(basename "$PROJECT_DIR")"
  fi
  dir="$REPO_DIR/work/$repo_name"
  mkdir -p "$dir/plans" "$dir/.maestro"
  cat > "$dir/ios-sdlc-workdir.md" <<EOF
---
name: ios-sdlc-workdir
description: External work folder path (<work>) for ios-* SDLC skills in $repo_name.
trigger: always_on
---

# iOS SDLC Work Folder (Stealth Mode)

\`<work>\` in every \`ios-*\` skill resolves to: \`$dir\`

- Plans and state files: \`<work>/plans/<EPIC|TICKET>/\` (\`PLAN.md\`, \`CONTRACT.md\`, \`flow-bug.md\`, \`flow-task.md\`, \`regression-plan.md\`, \`qc-checklist.md\`).
- Maestro flows: \`<work>/.maestro/<EPIC|TICKET>/\`; E2E runs and digests are written alongside them.
- Never create \`plans/\` or \`.maestro/\` inside the git repository while Stealth Mode is active.
EOF
  if [[ "$TARGET" == "agy" || "$TARGET" == "all" ]]; then
    mkdir -p "$PROJECT_DIR/.agents/rules"
    ln -sfn "$dir/ios-sdlc-workdir.md" "$PROJECT_DIR/.agents/rules/ios-sdlc-workdir.md"
  fi
  if [[ "$TARGET" == "claude" || "$TARGET" == "all" ]]; then
    mkdir -p "$PROJECT_DIR/.claude/rules"
    ln -sfn "$dir/ios-sdlc-workdir.md" "$PROJECT_DIR/.claude/rules/ios-sdlc-workdir.md"
  fi
  add_global_ignore_block "$(global_ignore_file)"
  echo "🕵️  Stealth work folder configured -> $dir"
}

if [[ "$SCOPE" == "project" ]]; then
  if [[ -z "$PROJECT_DIR" || ! -d "$PROJECT_DIR" ]]; then
    echo "Error: Project directory '$PROJECT_DIR' does not exist."
    exit 1
  fi
  PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"

  if [[ "$ACTION" == "uninstall" ]]; then
    uninstall_from_dir "$PROJECT_DIR/.agents"
    uninstall_from_dir "$PROJECT_DIR/.claude"
    manage_claude_pretool_hook "unregister" "$PROJECT_DIR/.claude/settings.local.json"
    if [[ "$STEALTH" == "true" ]]; then
      remove_global_ignore_block "$(git config --global core.excludesfile 2>/dev/null || echo "$HOME/.gitignore_global")"
    fi
    echo "✅ Uninstalled ios-agentic-sdlc from $PROJECT_DIR"
    exit 0
  fi

  if [[ "$TARGET" == "agy" || "$TARGET" == "all" ]]; then
    install_into_dir "$PROJECT_DIR/.agents" "true" "agy"
    echo "✅ Installed for Antigravity & Gemini CLI -> $PROJECT_DIR/.agents/ ($MODE)"
  fi

  if [[ "$TARGET" == "claude" || "$TARGET" == "all" ]]; then
    install_into_dir "$PROJECT_DIR/.claude" "false" "claude"
    echo "✅ Installed for Claude Code              -> $PROJECT_DIR/.claude/ ($MODE)"
    manage_claude_pretool_hook "register" "$PROJECT_DIR/.claude/settings.local.json"
  fi

  if [[ "$WITH_ROOT_SCRIPTS" == "true" ]]; then
    mkdir -p "$PROJECT_DIR/scripts"
    for script_name in init-worktree.sh init_worktree.py xcode-build.py maestro-mcp-wrapper.py watch-daemon.py watch-jira.py watch-mr.py watchers; do
      if [[ -e "$REPO_DIR/scripts/$script_name" ]]; then
        link_or_copy "$REPO_DIR/scripts/$script_name" "$PROJECT_DIR/scripts/$script_name"
      fi
    done
    echo "✅ Installed Worktree, Build, Watcher & MCP Wrapper Scripts -> $PROJECT_DIR/scripts/ ($MODE)"
  fi

  if [[ "$STEALTH" == "true" ]]; then
    setup_stealth_workdir
  fi
elif [[ "$SCOPE" == "global" ]]; then
  if [[ "$ACTION" == "uninstall" ]]; then
    uninstall_from_dir "$HOME/.gemini/config"
    uninstall_from_dir "$HOME/.claude"
    manage_claude_pretool_hook "unregister" "$HOME/.claude/settings.json"
    echo "✅ Uninstalled ios-agentic-sdlc globally"
    exit 0
  fi

  if [[ "$TARGET" == "agy" || "$TARGET" == "all" ]]; then
    install_into_dir "$HOME/.gemini/config" "true" "agy"
    echo "✅ Installed globally for Antigravity & Gemini CLI -> $HOME/.gemini/config/ ($MODE)"
  fi

  if [[ "$TARGET" == "claude" || "$TARGET" == "all" ]]; then
    install_into_dir "$HOME/.claude" "false" "claude"
    echo "✅ Installed globally for Claude Code              -> $HOME/.claude/ ($MODE)"
    manage_claude_pretool_hook "register" "$HOME/.claude/settings.json"
  fi
fi

print_mcp_wrapper_hint() {
  local wrapper_path="$1"
  echo ""
  echo "💡 Recommended — Maestro MCP Token Filter & Circuit Breaker:"
  echo "   Point your MCP client's 'maestro' server to:"
  echo "   { \"command\": \"python3\", \"args\": [\"$wrapper_path\"] }"
  echo "   (Cuts inspect_screen tokens 75–92% and enforces default 20-call session cap via MAESTRO_WRAPPER_MAX_INSPECTS.)"
}

if [[ "$SCOPE" == "project" ]]; then
  if [[ "$WITH_ROOT_SCRIPTS" == "true" ]]; then
    print_mcp_wrapper_hint "$PROJECT_DIR/scripts/maestro-mcp-wrapper.py"
  elif [[ "$TARGET" == "claude" ]]; then
    print_mcp_wrapper_hint "$PROJECT_DIR/.claude/scripts/maestro-mcp-wrapper.py"
  else
    print_mcp_wrapper_hint "$PROJECT_DIR/.agents/scripts/maestro-mcp-wrapper.py"
  fi
elif [[ "$SCOPE" == "global" ]]; then
  if [[ "$TARGET" == "claude" ]]; then
    print_mcp_wrapper_hint "$HOME/.claude/scripts/maestro-mcp-wrapper.py"
  else
    print_mcp_wrapper_hint "$HOME/.gemini/config/scripts/maestro-mcp-wrapper.py"
  fi
fi
