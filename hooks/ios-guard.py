#!/usr/bin/env python3
"""
ios-guard.py — Fast (<20ms) PreToolUse mechanical guardrails for iOS Agentic SDLC.

Supports both Antigravity/Gemini CLI (`toolCall` -> `{"decision": ...}`) and Claude Code
(`tool_name`/`tool_input` -> `{"hookSpecificOutput": ...}`) protocols.

Enforces 6 hard rules before a tool executes:
1. [maestro-static-gate] Blocks invalid Maestro YAML filenames, coordinate taps (`point:`), and missing assertions.
2. [xcodebuild-safety-guard] Blocks mutating `xcodebuild` calls without `-derivedDataPath` (prevents shared DerivedData corruption).
3. [command-safety-guard] Blocks raw `maestro test` CLI calls (enforces `suite-runner.py`), blocks unrequested `--headless`,
   and prompts confirmation on destructive Git / Simulator commands.
4. [multi-simulator-guard] Blocks un-isolated `xcrun simctl ... booted` targets when >= 2 iOS Simulators are booted.
5. [worktree-build-guard] Enforces `xcode-build.py` OS-flock wrapper inside `.worktrees/` to prevent concurrent Xcode RAM spikes.
6. [protected-branch-push-guard] Blocks direct `git push` to protected branches (`main`, `master`, `develop`, `release/*`).
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import shlex
import subprocess
import sys

_SHARED_SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[1] / "skills" / "ios-test-runner" / "scripts"
if _SHARED_SCRIPTS_DIR.is_dir() and str(_SHARED_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_SCRIPTS_DIR))

try:
    import session_transcript
except Exception:
    session_transcript = None  # type: ignore[assignment]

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

PROTECTED_EXACT_BRANCHES = {"main", "master", "develop"}
GIT_GLOBAL_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
GIT_PUSH_OPTS_WITH_VALUE = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}


def _is_protected_branch_name(branch: str) -> bool:
    b = branch.strip()
    if b.startswith("refs/heads/"):
        b = b[len("refs/heads/") :]
    return b in PROTECTED_EXACT_BRANCHES or b.startswith("release/")


def _current_git_branch(cwd: pathlib.Path, extra_git_args: tuple[str, ...] = ()) -> str:
    """Resolve currently checked-out local branch name in `cwd`, or '' on detached HEAD / non-repo."""
    try:
        res = subprocess.run(
            ["git", "-C", str(cwd), *extra_git_args, "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=1.0,
            check=False,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def _first_local_protected_branch(cwd: pathlib.Path, extra_git_args: tuple[str, ...] = ()) -> str | None:
    """Return first local protected branch name present in `cwd` (for `git push --all` / `--mirror` / `:`)."""
    cur = _current_git_branch(cwd, extra_git_args)
    if cur and _is_protected_branch_name(cur):
        return cur
    try:
        res = subprocess.run(
            ["git", "-C", str(cwd), *extra_git_args, "for-each-ref", "--format=%(refname:short)", "refs/heads/"],
            capture_output=True,
            text=True,
            timeout=1.0,
            check=False,
        )
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if _is_protected_branch_name(line):
                    return line.strip()
    except Exception:
        pass
    return None


def _resolve_dir_arg(raw_dir: str, base_cwd: pathlib.Path) -> pathlib.Path:
    cand = pathlib.Path(os.path.expanduser(raw_dir))
    return (cand if cand.is_absolute() else (base_cwd / cand)).resolve()


def _strip_subshell_parens(seg: str) -> tuple[str, int, int]:
    """Strip outer subshell/group delimiters `(` / `)` around a command segment, returning `(clean, opens, closes)`."""
    s = seg.strip()
    opens = 0
    closes = 0
    while s.startswith("("):
        opens += 1
        s = s[1:].lstrip()
    while s.endswith(")"):
        closes += 1
        s = s[:-1].rstrip()
    return s, opens, closes


def _detect_protected_branch_push(cmd: str) -> str | None:
    """Return protected branch name if command pushes directly to main/master/develop/release/*."""
    seg_cwd = pathlib.Path.cwd().resolve()
    cwd_stack: list[pathlib.Path] = []
    segments = [seg.strip() for seg in re.split(r"(?:&&|\|\||[;\n|])", cmd) if seg.strip()]
    for raw_seg in segments:
        seg, opens, closes = _strip_subshell_parens(raw_seg)
        for _ in range(opens):
            cwd_stack.append(seg_cwd)

        try:
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            while tokens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0]):
                tokens.pop(0)
            if not tokens:
                continue

            if tokens[0] == "cd":
                cd_args = tokens[1:]
                while cd_args and cd_args[0].startswith("-") and cd_args[0] != "-":
                    flag = cd_args.pop(0)
                    if flag == "--":
                        break
                if not cd_args:
                    seg_cwd = pathlib.Path.home().resolve()
                elif cd_args[0] != "-":
                    seg_cwd = _resolve_dir_arg(cd_args[0], seg_cwd)
                continue

            if os.path.basename(tokens[0]) != "git":
                continue

            git_cwd = seg_cwd
            extra_git_args: list[str] = []
            idx = 1
            while idx < len(tokens):
                tok = tokens[idx]
                if tok in GIT_GLOBAL_OPTS_WITH_VALUE:
                    if idx + 1 < len(tokens):
                        val = tokens[idx + 1]
                        if tok == "-C":
                            git_cwd = _resolve_dir_arg(val, git_cwd)
                        elif tok in ("--git-dir", "--work-tree"):
                            extra_git_args.extend([tok, str(_resolve_dir_arg(val, git_cwd))])
                    idx += 2
                    continue
                if tok.startswith("-C") and len(tok) > 2:
                    git_cwd = _resolve_dir_arg(tok[2:], git_cwd)
                    idx += 1
                    continue
                if tok.startswith("--git-dir="):
                    extra_git_args.extend(["--git-dir", str(_resolve_dir_arg(tok.split("=", 1)[1], git_cwd))])
                    idx += 1
                    continue
                if tok.startswith("--work-tree="):
                    extra_git_args.extend(["--work-tree", str(_resolve_dir_arg(tok.split("=", 1)[1], git_cwd))])
                    idx += 1
                    continue
                if tok.startswith("-"):
                    idx += 1
                    continue
                break

            if idx >= len(tokens) or tokens[idx] != "push":
                continue

            extra_tuple = tuple(extra_git_args)
            push_tokens = tokens[idx + 1 :]
            is_dry_run = False
            is_tags_only = False
            is_all_or_mirror = False
            positionals: list[str] = []
            j = 0
            while j < len(push_tokens):
                tok = push_tokens[j]
                if tok == "--":
                    positionals.extend(push_tokens[j + 1 :])
                    break
                if tok in ("--dry-run", "-n"):
                    is_dry_run = True
                    j += 1
                    continue
                if tok == "--tags":
                    is_tags_only = True
                    j += 1
                    continue
                if tok in ("--all", "--branches", "--mirror"):
                    is_all_or_mirror = True
                    j += 1
                    continue
                if tok in GIT_PUSH_OPTS_WITH_VALUE:
                    j += 2
                    continue
                if any(tok.startswith(opt + "=") for opt in GIT_PUSH_OPTS_WITH_VALUE) or (
                    tok.startswith("-o") and len(tok) > 2
                ):
                    j += 1
                    continue
                if tok.startswith("-"):
                    j += 1
                    continue
                positionals.append(tok)
                j += 1

            if is_dry_run:
                continue

            if is_all_or_mirror:
                prot = _first_local_protected_branch(git_cwd, extra_tuple)
                if prot:
                    return prot

            if len(positionals) >= 2:
                for refspec in positionals[1:]:
                    if ":" in refspec:
                        raw_src, raw_dst = refspec.split(":", 1)
                        src = raw_src.lstrip("+").strip()
                        dst = raw_dst.lstrip("+").strip()
                        if not src and not dst:
                            prot = _first_local_protected_branch(git_cwd, extra_tuple)
                            if prot:
                                return prot
                            continue
                        target_ref = dst if dst else src
                    else:
                        target_ref = refspec.lstrip("+").strip()

                    if target_ref.startswith("refs/tags/"):
                        continue
                    if target_ref in ("HEAD", "@"):
                        cur = _current_git_branch(git_cwd, extra_tuple)
                        if cur and _is_protected_branch_name(cur):
                            return cur
                        continue
                    if _is_protected_branch_name(target_ref):
                        return target_ref[len("refs/heads/") :] if target_ref.startswith("refs/heads/") else target_ref
            else:
                if is_tags_only:
                    continue
                cur = _current_git_branch(git_cwd, extra_tuple)
                if cur and _is_protected_branch_name(cur):
                    return cur
        finally:
            for _ in range(closes):
                if cwd_stack:
                    seg_cwd = cwd_stack.pop()
    return None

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


FULL_WRITE_TOOLS = {"write_file", "write_to_file", "Write"}
FILE_MOD_TOOLS = FULL_WRITE_TOOLS | {
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "Edit",
    "MultiEdit",
}


def _extract_new_text(args: dict) -> str:
    """Collect all new/replacement text across single-write, single-edit, and multi-edit tool schemas."""
    parts: list[str] = []
    for key in ("Content", "CodeContent", "Replacement", "ReplacementContent", "content", "new_string"):
        val = args.get(key)
        if isinstance(val, str) and val:
            parts.append(val)

    # Claude Code `MultiEdit`: `edits: [{"old_string": ..., "new_string": ...}]`
    edits = args.get("edits")
    if isinstance(edits, list):
        for item in edits:
            if isinstance(item, dict):
                val = item.get("new_string")
                if isinstance(val, str) and val:
                    parts.append(val)

    # Antigravity `edit_file` batch mode: `Edits: [{"Target": ..., "Replacement": ...}]`
    agy_edits = args.get("Edits")
    if isinstance(agy_edits, list):
        for item in agy_edits:
            if isinstance(item, dict):
                val = item.get("Replacement")
                if isinstance(val, str) and val:
                    parts.append(val)

    # Legacy Antigravity `multi_replace_file_content`: `ReplacementChunks: [{"ReplacementContent": ...}]`
    chunks = args.get("ReplacementChunks")
    if isinstance(chunks, list):
        for item in chunks:
            if isinstance(item, dict):
                val = item.get("ReplacementContent")
                if isinstance(val, str) and val:
                    parts.append(val)

    return "\n".join(parts)


def check_file_modification(tool_name: str, args: dict) -> None:
    raw_path = args.get("Path") or args.get("TargetFile") or args.get("file_path") or ""
    if not raw_path:
        reply("allow")

    norm_path = raw_path.replace("\\", "/")
    new_text = _extract_new_text(args)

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

            is_append = bool(args.get("Append") or args.get("append"))
            if tool_name in FULL_WRITE_TOOLS and not is_append and not is_helper and new_text.strip():
                if not ASSERTION_RE.search(new_text):
                    reply(
                        "deny",
                        f"[maestro-static-gate] Missing assertion in '{filename}'. "
                        "Every non-helper Maestro flow must include at least one "
                        "`assertVisible`, `assertTrue`, or `assertNotVisible`.",
                    )

    reply("allow")


def _user_requested_headless(hook_data: dict) -> bool | None:
    """Returns True if the user's latest prompt explicitly requested --headless / --no-terminal,
    False if the user prompt did not request it, or None if transcript could not be read."""
    if os.environ.get("SUITE_RUNNER_ALLOW_HEADLESS") == "1":
        return True
    if session_transcript is None:
        return None
    return session_transcript.user_requested_headless(
        USER_HEADLESS_INTENT_RE,
        explicit_path=hook_data.get("transcript_path"),
    )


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

    # 2c. Block direct `git push` to protected branches (`main`, `master`, `develop`, `release/*`)
    protected_dst = _detect_protected_branch_push(cmd)
    if protected_dst:
        reply(
            "deny",
            f"[protected-branch-push-guard] Direct push to protected branch '{protected_dst}' is blocked. "
            "Push to a scoped feature/bugfix branch (e.g. `git push -u origin bugfix/TICKET-slug`) and open a Pull/Merge Request.",
        )

    # 2d. Force user confirmation on destructive git / simctl commands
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

    if tool_name in FILE_MOD_TOOLS:
        check_file_modification(tool_name, args)
    elif tool_name in ("run_command", "Bash"):
        check_run_command(args, data)
    else:
        reply("allow")


if __name__ == "__main__":
    main()
