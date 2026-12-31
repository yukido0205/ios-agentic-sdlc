#!/usr/bin/env python3
"""scripts/xcode-build.py — Native OS-level Xcode Build Lock wrapper for multi-worktree builds.

Serializes heavy `xcodebuild` invocations across parallel worktrees using `fcntl.flock()`
semaphores (`/tmp/ios_xcode_locks/slot-*.lock`) without modifying project files.
Automatically injects an isolated `-derivedDataPath` (default `/tmp/ios-sdlc-derived-data`)
and `-jobs` inside `.worktrees/` so concurrent sessions never corrupt Xcode's shared
DerivedData or exhaust Mac RAM. Kernel automatically releases locks on SIGKILL.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

try:
    from sdlc_core_bridge import load_core_machine_gate, optional_machine_gate
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from sdlc_core_bridge import load_core_machine_gate, optional_machine_gate
    except ImportError:
        load_core_machine_gate = None  # type: ignore[assignment]
        optional_machine_gate = None  # type: ignore[assignment]

LOCK_DIR = Path("/tmp/ios_xcode_locks")
DEFAULT_DERIVED_DATA = "/tmp/ios-sdlc-derived-data"
EX_TEMPFAIL = 75
READ_ONLY_FLAGS = {
    "-version",
    "-showsdks",
    "-list",
    "-showBuildSettings",
    "-showdestinations",
    "-help",
    "-usage",
    "-checkFirstLaunchStatus",
}


def infer_ticket(cwd: Path, explicit: str | None) -> str:
    """Infer ticket identifier from .worktrees/<TICKET> path or directory name."""
    if explicit:
        return explicit.strip()
    parts = cwd.parts
    if ".worktrees" in parts:
        idx = parts.index(".worktrees")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return cwd.name or "root"


def show_help() -> None:
    print(
        "Usage: python3 scripts/xcode-build.py [wrapper options] [--] <xcodebuild args...>\n\n"
        "Wrapper options:\n"
        "  --slots <N>           Max concurrent xcodebuild jobs (env: IOS_SDLC_XCODE_SLOTS, default: 1)\n"
        "  --wait-timeout <SEC>  Max seconds to wait for a build slot before returning exit 75 (default: 240)\n"
        "  --ticket <NAME>       Override ticket label recorded in lock metadata\n"
        "  --wrapper-help        Show this help message\n\n"
        "Examples:\n"
        "  python3 .agents/scripts/xcode-build.py build -scheme MyApp -destination 'platform=iOS Simulator,name=iPhone 16'\n"
        "  python3 .agents/scripts/xcode-build.py test -scheme MyApp -destination 'platform=iOS Simulator,name=iPhone 16' -only-testing:MyAppTests/CartTests"
    )


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    if argv in (["--help"], ["-h"], ["--wrapper-help"]):
        show_help()
        sys.exit(0)

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--slots", type=int, default=int(os.environ.get("IOS_SDLC_XCODE_SLOTS", "1")))
    parser.add_argument(
        "--wait-timeout",
        type=float,
        default=float(os.environ.get("IOS_SDLC_XCODE_WAIT_TIMEOUT", "240")),
    )
    parser.add_argument("--ticket", default=None)

    if "--" in argv:
        idx = argv.index("--")
        wrapper_argv, xb_args = argv[:idx], argv[idx + 1 :]
        ns, unknown = parser.parse_known_args(wrapper_argv)
        xb_args = [*unknown, *xb_args]
    else:
        ns, xb_args = parser.parse_known_args(argv)

    ns.slots = max(1, ns.slots)
    ns.wait_timeout = max(0.0, ns.wait_timeout)
    return ns, xb_args


def inject_defaults(xb_args: list[str], cwd: Path) -> list[str]:
    """Inject isolated `-derivedDataPath` and optional `-jobs` when omitted."""
    out = list(xb_args)
    if "-derivedDataPath" not in out:
        dd = os.environ.get("IOS_DERIVED_DATA_PATH", "").strip() or DEFAULT_DERIVED_DATA
        out.extend(["-derivedDataPath", dd])

    if "-jobs" not in out:
        env_jobs = os.environ.get("IOS_SDLC_XCODE_JOBS", "").strip()
        if env_jobs.isdigit() and int(env_jobs) > 0:
            out.extend(["-jobs", env_jobs])
        elif ".worktrees" in cwd.parts:
            out.extend(["-jobs", "4"])
    return out


def _read_slot_holder(slot_path: Path) -> dict | None:
    try:
        fd = os.open(slot_path, os.O_RDONLY)
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raw = os.read(fd, 4096).decode("utf-8", errors="replace").strip()
            try:
                return json.loads(raw) if raw else {"ticket": "unknown"}
            except json.JSONDecodeError:
                return {"ticket": "unknown"}
        fcntl.flock(fd, fcntl.LOCK_UN)
        return None
    finally:
        os.close(fd)


def list_active_holders(slots: int) -> list[dict]:
    if not LOCK_DIR.exists():
        return []
    holders: list[dict] = []
    seen: set[Path] = set()
    candidates = [LOCK_DIR / f"slot-{i}.lock" for i in range(slots)] + sorted(LOCK_DIR.glob("slot-*.lock"))
    for p in candidates:
        if p in seen or not p.exists():
            continue
        seen.add(p)
        info = _read_slot_holder(p)
        if info is not None:
            holders.append(info)
    return holders


def format_holders(holders: list[dict]) -> str:
    if not holders:
        return "another process"
    return ", ".join(f"{h.get('ticket', '?')}(pid:{h.get('pid', '?')})" for h in holders)


def try_acquire_slot(slots: int, meta: dict) -> tuple[int, Path] | None:
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(meta).encode("utf-8")
    for idx in range(slots):
        slot_path = LOCK_DIR / f"slot-{idx}.lock"
        fd = os.open(slot_path, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            continue
        except Exception:
            os.close(fd)
            raise
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, payload)
        return fd, slot_path
    return None


def release_slot(fd: int) -> None:
    try:
        os.ftruncate(fd, 0)
    except OSError:
        pass
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        os.close(fd)
    except OSError:
        pass


def main() -> int:
    ns, xb_args = parse_args(sys.argv[1:])
    if not xb_args:
        show_help()
        return 1

    # Bypass lock for fast read-only queries
    if any(tok in READ_ONLY_FLAGS for tok in xb_args):
        return subprocess.run(["xcodebuild", *xb_args]).returncode

    cwd = Path.cwd().resolve()
    ticket = infer_ticket(cwd, ns.ticket)
    final_args = inject_defaults(xb_args, cwd)
    actions = [a for a in xb_args if not a.startswith("-") and "=" not in a][:3]

    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    wait_file = LOCK_DIR / f"wait-{os.getpid()}.json"
    meta = {
        "ticket": ticket,
        "pid": os.getpid(),
        "cwd": str(cwd),
        "tasks": actions or ["build"],
        "acquired_at": time.time(),
    }

    acquired = try_acquire_slot(ns.slots, meta)
    if acquired is None:
        wait_meta = {
            "ticket": ticket,
            "pid": os.getpid(),
            "tasks": actions or ["build"],
            "waiting_since": time.time(),
        }
        try:
            wait_file.write_text(json.dumps(wait_meta), encoding="utf-8")
        except OSError:
            pass

        holders = format_holders(list_active_holders(ns.slots))
        print(
            f"⏳ [xcode-build] All {ns.slots} build slot(s) busy ({holders}). "
            f"Queuing [{ticket}] (timeout={int(ns.wait_timeout)}s)...",
            flush=True,
        )
        deadline = time.monotonic() + ns.wait_timeout
        while time.monotonic() < deadline:
            time.sleep(1.0)
            meta["acquired_at"] = time.time()
            acquired = try_acquire_slot(ns.slots, meta)
            if acquired is not None:
                break

        wait_file.unlink(missing_ok=True)
        if acquired is None:
            holders = format_holders(list_active_holders(ns.slots))
            print(
                f"⚠️ [BUILD_SLOT_BUSY] Timed out after {int(ns.wait_timeout)}s waiting for Xcode build slot "
                f"(held by {holders}). Retry the same command shortly without editing code.",
                file=sys.stderr,
            )
            return EX_TEMPFAIL

    fd, slot_path = acquired
    print(f"🔨 [xcode-build] Locked {slot_path.name} for [{ticket}] -> xcodebuild {' '.join(final_args)}", flush=True)

    child: subprocess.Popen | None = None

    def _forward_sig(signum, _frame):
        if child and child.poll() is None:
            child.send_signal(signum)

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, _forward_sig)

    try:
        if optional_machine_gate is not None and load_core_machine_gate is not None:
            mg_mod = load_core_machine_gate()
            try:
                with optional_machine_gate("ios", label=f"xcode:{ticket}", wait_timeout_seconds=ns.wait_timeout):
                    child = subprocess.Popen(["xcodebuild", *final_args])
                    return child.wait()
            except Exception as exc:
                if mg_mod is not None and isinstance(exc, mg_mod.MachineGateBusyError):
                    print(str(exc), file=sys.stderr)
                    return EX_TEMPFAIL
                raise
        child = subprocess.Popen(["xcodebuild", *final_args])
        return child.wait()
    finally:
        wait_file.unlink(missing_ok=True)
        release_slot(fd)


if __name__ == "__main__":
    raise SystemExit(main())
