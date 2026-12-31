#!/usr/bin/env python3
"""scripts/ios_plugin_guards.py — Composable `<20ms` PreToolUse Plugin Guard for `ios-agentic-sdlc`.

Implements `evaluate(tool_name, tool_input, hook_data)` for `agentic-sdlc-core`'s single-process
`sdlc-pre-tool-dispatch.py` host while remaining 100% runnable without Core installed:
1. `[simulator-preservation-guard]`: Hard-blocks `xcrun simctl create` (only borrow pre-existing simulators),
   and hard-blocks `xcrun simctl erase` / `xcrun simctl uninstall` under active workflow profiles.
2. Delegates Maestro Static Gate, `xcodebuild -derivedDataPath` isolation, Multi-Simulator `booted` guard,
   Worktree `xcode-build.py` guard, and Protected-Branch Push checks directly in-memory (`0` subprocesses).
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import sys
from types import ModuleType
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
IOS_GUARD_PATH = REPO_ROOT / "hooks" / "ios-guard.py"

SIMCTL_CREATE_RE = re.compile(r"\bxcrun\s+simctl\s+create\b", re.IGNORECASE)
SIMCTL_ERASE_OR_UNINSTALL_RE = re.compile(
    r"\bxcrun\s+simctl\s+(?:erase|uninstall)\b",
    re.IGNORECASE,
)

_CACHED_BASE_GUARD: ModuleType | None = None


def _get_base_guard() -> ModuleType | None:
    global _CACHED_BASE_GUARD
    if _CACHED_BASE_GUARD is not None:
        return _CACHED_BASE_GUARD
    if not IOS_GUARD_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_ios_base_guard", IOS_GUARD_PATH)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_ios_base_guard"] = mod
    spec.loader.exec_module(mod)
    _CACHED_BASE_GUARD = mod
    return mod


def _has_strict_workflow_profile() -> bool:
    if os.environ.get("IOS_SDLC_STRICT_SIM_PRESERVE") == "1":
        return True
    cwd = Path.cwd()
    for c in (
        os.environ.get("AGENTIC_SDLC_PROFILE", ""),
        str(cwd / ".agents" / "workflow-profile.json"),
        str(cwd / ".claude" / "workflow-profile.json"),
    ):
        if c and Path(c).is_file():
            return True
    return False


def evaluate(
    tool_name: str,
    tool_input: dict[str, Any],
    hook_data: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Evaluate iOS plugin rules in-memory (<5ms). Returns `(decision, reason)`."""
    if tool_name in ("run_command", "Bash"):
        cmd = str(tool_input.get("CommandLine") or tool_input.get("command") or "")
        if cmd:
            if SIMCTL_CREATE_RE.search(cmd):
                return (
                    "deny",
                    "[simulator-preservation-guard] `xcrun simctl create` is hard-blocked. Lease an existing pre-configured iOS Simulator via `suite-runner.py` / `sim_lease.py` instead.",
                )
            if _has_strict_workflow_profile() and SIMCTL_ERASE_OR_UNINSTALL_RE.search(cmd):
                return (
                    "deny",
                    "[simulator-preservation-guard] `xcrun simctl erase` / `uninstall` is hard-blocked under active workflow profile to preserve shared Simulator sessions.",
                )

    base = _get_base_guard()
    if base is None:
        return ("allow", "")

    captured: list[tuple[str, str]] = []
    orig_reply = base.reply

    class _ShortCircuit(Exception):
        pass

    def _capture_reply(decision: str, reason: str = "") -> None:
        captured.append((decision, reason))
        raise _ShortCircuit()

    base.reply = _capture_reply  # type: ignore[attr-defined]
    try:
        if tool_name in base.FILE_MOD_TOOLS:
            base.check_file_modification(tool_name, tool_input)
        elif tool_name in ("run_command", "Bash"):
            base.check_run_command(tool_input, hook_data or {})
    except _ShortCircuit:
        pass
    finally:
        base.reply = orig_reply  # type: ignore[attr-defined]

    return captured[0] if captured else ("allow", "")
