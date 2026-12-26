#!/usr/bin/env python3
"""
ios-guard.py — Fast (<20ms) PreToolUse mechanical guardrails for iOS Agentic SDLC.

Supports both Antigravity/Gemini CLI (`toolCall` -> `{"decision": ...}`) and Claude Code
(`tool_name`/`tool_input` -> `{"hookSpecificOutput": ...}`) protocols.

Enforces 5 hard rules before a tool executes:
1. [maestro-static-gate] Blocks invalid Maestro YAML filenames, coordinate taps (`point:`), and missing assertions.
2. [xcodebuild-safety-guard] Blocks mutating `xcodebuild` calls without `-derivedDataPath` (prevents shared DerivedData corruption).
3. [command-safety-guard] Blocks raw `maestro test` CLI calls (enforces `suite-runner.py`), blocks unrequested `--headless`,
   and prompts confirmation on destructive Git / Simulator commands.
4. [multi-simulator-guard] Blocks un-isolated `xcrun simctl ... booted` targets when >= 2 iOS Simulators are booted.
5. [worktree-build-guard] Enforces `xcode-build.py` OS-flock wrapper inside `.worktrees/` to prevent concurrent Xcode RAM spikes.
"""

from __future__ import annotations

import datetime as dt
import glob
import json
import os
import pathlib
import re
import subprocess
import sys

# --- Regex patterns aligned with skills/ios-test-author/scripts/validate-flow.py ---
MAESTRO_FILE_RE = re.compile(r"^(ac-\d{2}-[a-z0-9-]+\.yaml|_.*\.yaml)$")
COORD_TAP_RE = re.compile(r"point:\s*[\"']?\s*\d+\s*,\s*\d+", re.IGNORECASE)
ASSERTION_RE = re.compile(r"^\s*-\s*(assertVisible|assertTrue|assertNotVisible):", re.MULTILINE)

RAW_MAESTRO_TEST_RE = re.compile(r"(^|[;&|]\s*)maestro\s+test\b")
HEADLESS_RUNNER_RE = re.compile(r"suite-runner\.py\b.*(?:\s|^)(--headless|--no-terminal)\b")
DRY_RUN_RE = re.compile(r"(?:\s|^)--dry-run\b")
USER_HEADLESS_INTENT_RE = re.compile(r"(--headless|--no-terminal|\bheadless\b|\bno[- ]terminal\b)", re.IGNORECASE)

DESTRUCTIVE_CMD_RE = re.compile(
    r"\b("
    r"git\s+reset\s+--hard"
    r"|git\s+push\b[^;&|]*\s(?:-f\b|--force(?![-\w]))"
    r"|git\s+clean\s+-[a-z]*f"
    r"|xcrun\s+simctl\s+erase\b"
    r"|xcrun\s+simctl\s+uninstall\b"
    r")"
)

SIMCTL_BOOTED_ACTION_RE = re.compile(
    r"\bxcrun\s+simctl\s+(install|launch|terminate|uninstall)\s+booted\b",
    re.IGNORECASE,
)

RAW_XCODEBUILD_SEG_RE = re.compile(
    r"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:\"[^\"]*\"|'[^']*'|\S+)\s+)*(?:(?:time|xcrun|env)\s+)*xcodebuild\b(.*)$"
)
XCODEBUILD_READ_ONLY_RE = re.compile(
    r"(?:^|\s)-(version|showsdks|list|showBuildSettings|showdestinations|help|usage|checkFirstLaunchStatus)\b"
)

_PROTOCOL = "antigravity"
_CLAUDE_DECISION_MAP = {
    "allow": "allow",
    "deny": "deny",
    "force_ask": "ask",
    "ask": "ask",
}


def detect_protocol(data: dict) -> str:
    """Detect whether the incoming hook payload follows Antigravity or Claude Code format."""
    if "toolCall" in data:
        return "antigravity"
    if "tool_name" in data or "tool_input" in data or data.get("hook_event_name") == "PreToolUse":
        return "claude"
    return "antigravity"


def format_reply(decision: str, reason: str = "", protocol: str | None = None) -> dict:
    """Build the JSON response payload for Antigravity or Claude Code PreToolUse."""
    proto = protocol or _PROTOCOL
    if proto == "claude":
        hook_out = {
            "hookEventName": "PreToolUse",
            "permissionDecision": _CLAUDE_DECISION_MAP.get(decision, "allow"),
        }
        if reason:
            hook_out["permissionDecisionReason"] = reason
        return {"hookSpecificOutput": hook_out}

    payload = {"decision": decision}
    if reason:
        payload["reason"] = reason
    return payload


def reply(decision: str, reason: str = "") -> None:
    print(json.dumps(format_reply(decision, reason)))
    sys.exit(0)


def check_file_modification(tool_name: str, args: dict) -> None:
    raw_path = args.get("Path") or args.get("TargetFile") or args.get("file_path") or ""
    if not raw_path:
        reply("allow")

    norm_path = raw_path.replace("\\", "/")
    new_text = (
        args.get("Content")
        or args.get("Replacement")
        or args.get("content")
        or args.get("new_string")
        or ""
    )

    if not new_text and isinstance(args.get("edits"), list):
        new_text = "\n".join(str(e.get("new_string") or "") for e in args["edits"] if isinstance(e, dict))
    elif not new_text and isinstance(args.get("Edits"), list):
        new_text = "\n".join(str(e.get("Replacement") or "") for e in args["Edits"] if isinstance(e, dict))

    # 1. Maestro Static Gate (for `ios-test-author` skill)
    if "/.maestro/" in norm_path or norm_path.startswith(".maestro/"):
        if norm_path.endswith((".yaml", ".yml")):
            filename = pathlib.PurePosixPath(norm_path).name
            is_helper = filename.startswith("_")

            if not MAESTRO_FILE_RE.match(filename):
                reply(
                    "deny",
                    f"[maestro-static-gate] Invalid Maestro filename '{filename}'. "
                    "Test flows must match 'ac-NN-<slug>.yaml' (e.g. 'ac-01-apply-discount.yaml') "
                    "and reusable helpers must start with '_' (e.g. '_login.yaml').",
                )

            if COORD_TAP_RE.search(new_text):
                reply(
                    "deny",
                    f"[maestro-static-gate] Hardcoded coordinate tap (`point:`) detected in '{filename}'. "
                    "Use semantic selectors (`id:` or `text:` via `accessibilityIdentifier`) instead.",
                )

            if tool_name in ("write_file", "Write") and not is_helper and new_text.strip():
                if not ASSERTION_RE.search(new_text):
                    reply(
                        "deny",
                        f"[maestro-static-gate] Missing assertion in '{filename}'. "
                        "Every non-helper Maestro flow must include at least one "
                        "`assertVisible`, `assertTrue`, or `assertNotVisible`.",
                    )

    reply("allow")


def _detect_transcript_path(hook_data: dict) -> tuple[str | None, str]:
    """Locates the active session transcript for Claude Code or Antigravity."""
    t_path = hook_data.get("transcript_path") or os.environ.get("CLAUDE_TRANSCRIPT_PATH")
    if t_path and os.path.isfile(t_path):
        return t_path, "claude"

    if os.environ.get("CLAUDECODE") == "1":
        proj = os.path.expanduser("~/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()))
        for env_key in ("CLAUDE_SESSION_ID", "CLAUDE_CODE_SESSION_ID"):
            sid = os.environ.get(env_key)
            if sid:
                cand = os.path.join(proj, f"{sid}.jsonl")
                if os.path.isfile(cand):
                    return cand, "claude"
        files = glob.glob(proj + "/*.jsonl")
        if files:
            return max(files, key=os.path.getmtime), "claude"

    conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
    app_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", os.path.expanduser("~/.gemini/antigravity"))
    if conv_id and app_dir:
        cand = os.path.join(app_dir, "brain", conv_id, ".system_generated", "logs", "transcript.jsonl")
        if os.path.isfile(cand):
            return cand, "antigravity"

    brain_glob = glob.glob(os.path.expanduser("~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl"))
    if brain_glob:
        newest = max(brain_glob, key=os.path.getmtime)
        if (dt.datetime.now().timestamp() - os.path.getmtime(newest)) / 60.0 < 30:
            return newest, "antigravity"

    proj = os.path.expanduser("~/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()))
    files = glob.glob(proj + "/*.jsonl")
    if files:
        return max(files, key=os.path.getmtime), "claude"

    return None, "unknown"


def _user_requested_headless(hook_data: dict) -> bool | None:
    """Returns True if the user's latest prompt explicitly requested --headless / --no-terminal,
    False if the user prompt did not request it, or None if transcript could not be read."""
    if os.environ.get("SUITE_RUNNER_ALLOW_HEADLESS") == "1":
        return True

    path, fmt = _detect_transcript_path(hook_data)
    if not path or not os.path.isfile(path):
        return None

    latest_user_text = ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if fmt == "antigravity":
                    if o.get("type") == "USER_INPUT":
                        raw = o.get("content") or ""
                        m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", raw, re.DOTALL)
                        latest_user_text = m.group(1).strip() if m else raw.strip()
                else:
                    if o.get("type") != "user":
                        continue
                    msg = o.get("message") or {}
                    c = msg.get("content")
                    text = (
                        c
                        if isinstance(c, str)
                        else " ".join(
                            b.get("text", "") for b in (c or []) if isinstance(b, dict) and b.get("type") == "text"
                        )
                    ).strip()
                    if not text:
                        continue
                    if text.startswith("Base directory for this skill"):
                        m_arg = re.search(r"^ARGUMENTS:\s*(.+)$", text, re.MULTILINE)
                        if m_arg:
                            latest_user_text = f"{latest_user_text} {m_arg.group(1)}".strip()
                        continue
                    if not o.get("isMeta") and (
                        "<command-name>" in text or "<command-message>" in text or not text.startswith("<")
                    ):
                        latest_user_text = text
    except Exception:
        return None

    if not latest_user_text:
        return None
    return bool(USER_HEADLESS_INTENT_RE.search(latest_user_text))


def _count_booted_simulators() -> int:
    """Returns number of booted iOS Simulators. Respects IOS_GUARD_BOOTED_COUNT override for fast tests."""
    override = os.environ.get("IOS_GUARD_BOOTED_COUNT", "").strip()
    if override.isdigit():
        return int(override)
    try:
        res = subprocess.run(
            ["xcrun", "simctl", "list", "devices", "booted", "-j"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if res.returncode != 0:
            return 0
        data = json.loads(res.stdout or "{}")
        return sum(1 for devs in data.get("devices", {}).values() for d in devs if d.get("state") == "Booted")
    except Exception:
        return 0


def _is_worktree_build_context(cmd: str) -> bool:
    """True if cwd/command is inside .worktrees/ or >=2 worktrees exist in the repo."""
    cwd = pathlib.Path.cwd().resolve()
    if ".worktrees" in cwd.parts or ".worktrees/" in cmd or ".worktrees\\" in cmd:
        return True
    for parent in (cwd, *cwd.parents):
        wt_dir = parent / ".worktrees"
        if wt_dir.is_dir():
            try:
                wt_count = sum(1 for d in wt_dir.iterdir() if d.is_dir())
                if wt_count >= 2:
                    return True
            except OSError:
                pass
        if (parent / ".git").exists():
            break
    return False


def _find_xcode_build_wrapper() -> str:
    """Return best runnable path to xcode-build.py for user-facing guidance."""
    cwd = pathlib.Path.cwd().resolve()
    for rel in (
        "scripts/xcode-build.py",
        ".agents/scripts/xcode-build.py",
        ".claude/scripts/xcode-build.py",
    ):
        if (cwd / rel).is_file():
            return rel
    for cand in (
        pathlib.Path.home() / ".gemini" / "config" / "scripts" / "xcode-build.py",
        pathlib.Path.home() / ".claude" / "scripts" / "xcode-build.py",
    ):
        if cand.is_file():
            return str(cand)
    return ".agents/scripts/xcode-build.py"


def check_run_command(args: dict, hook_data: dict) -> None:
    cmd = args.get("CommandLine") or args.get("command") or ""
    if not cmd:
        reply("allow")

    # 2a. Block raw `maestro test` to prevent context/token bleed (enforce `ios-test-runner`)
    if RAW_MAESTRO_TEST_RE.search(cmd) and "suite-runner.py" not in cmd:
        reply(
            "deny",
            "[command-safety-guard] Do not run raw `maestro test` directly in the shell — it floods "
            "the context window with verbose logs. Use `suite-runner.py` from `ios-test-runner` instead "
            "(e.g., `python3 .agents/skills/ios-test-runner/scripts/suite-runner.py <target> -m step`).",
        )

    # 2b. Block unrequested `--headless` / `--no-terminal` on `suite-runner.py`
    if HEADLESS_RUNNER_RE.search(cmd) and not DRY_RUN_RE.search(cmd) and "--_terminal-child" not in cmd:
        user_asked = _user_requested_headless(hook_data)
        if user_asked is False:
            reply(
                "deny",
                "[command-safety-guard] Do not pass `--headless` or `--no-terminal` to `suite-runner.py` "
                "unless the user explicitly requested headless execution in their prompt. "
                "Re-run `suite-runner.py` without `--headless` so the live monitoring Terminal window opens.",
            )
        elif user_asked is None:
            reply(
                "force_ask",
                "[command-safety-guard] `--headless` / `--no-terminal` suppresses the live monitoring Terminal window. "
                "Requires explicit user confirmation unless requested in prompt.",
            )

    # 2c. Force user confirmation on destructive git / simctl commands
    match = DESTRUCTIVE_CMD_RE.search(cmd)
    if match:
        reply(
            "force_ask",
            f"[command-safety-guard] Destructive command detected (`{match.group(1)}`). "
            "Requires explicit user confirmation before executing.",
        )

    # 2d. Block un-isolated `xcrun simctl ... booted` when 2+ simulators are booted
    if SIMCTL_BOOTED_ACTION_RE.search(cmd):
        booted_count = _count_booted_simulators()
        if booted_count >= 2:
            reply(
                "deny",
                f"[multi-simulator-guard] Blocked: Detected {booted_count} booted iOS Simulators while targeting 'booted'.\n"
                "Targeting 'booted' with multiple active simulators can hijack another parallel agent's simulator.\n"
                "Resolution:\n"
                "1. (Recommended) Deploy & verify via `suite-runner.py --install` (auto-leases a free simulator UDID via mutex lock).\n"
                "2. Or specify an explicit Simulator `<UDID>` instead of `booted`.",
            )

    # 2e. Xcode Build Safety & Worktree Build Lock Guard
    segments = [seg.strip() for seg in re.split(r"(?:&&|\|\||[;\n|])", cmd) if seg.strip()]
    for seg in segments:
        m_xb = RAW_XCODEBUILD_SEG_RE.match(seg)
        if not m_xb:
            continue
        tail = m_xb.group(1) or ""
        if XCODEBUILD_READ_ONLY_RE.search(tail):
            continue

        if _is_worktree_build_context(cmd):
            wrapper = _find_xcode_build_wrapper()
            tail_str = f" {tail.strip()}" if tail.strip() else " build"
            reply(
                "deny",
                "[worktree-build-guard] Direct `xcodebuild` is blocked inside `.worktrees/` to prevent concurrent "
                "Xcode build RAM exhaustion and DerivedData contention.\n"
                f"Run through the OS-flock build wrapper instead:\n  python3 {wrapper}{tail_str}",
            )

        if "-derivedDataPath" not in tail:
            wrapper = _find_xcode_build_wrapper()
            reply(
                "deny",
                "[xcodebuild-safety-guard] `xcodebuild` without `-derivedDataPath` mutates Xcode's shared DerivedData "
                "and breaks concurrent sessions.\n"
                f"Pass `-derivedDataPath /tmp/ios-sdlc-derived-data` explicitly, or run via `python3 {wrapper} ...`.",
            )

    reply("allow")


def main() -> None:
    global _PROTOCOL
    _PROTOCOL = "antigravity"
    try:
        data = json.load(sys.stdin)
    except Exception:
        reply("allow")

    if not isinstance(data, dict):
        reply("allow")

    _PROTOCOL = detect_protocol(data)

    tool_call = data.get("toolCall") or {}
    tool_name = tool_call.get("name") or data.get("tool_name") or ""
    args = tool_call.get("args") or data.get("tool_input") or {}

    if tool_name in ("write_file", "edit_file", "Write", "Edit", "MultiEdit"):
        check_file_modification(tool_name, args)
    elif tool_name in ("run_command", "Bash"):
        check_run_command(args, data)
    else:
        reply("allow")


if __name__ == "__main__":
    main()
