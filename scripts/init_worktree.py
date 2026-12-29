#!/usr/bin/env python3
"""scripts/init_worktree.py — Native iOS Worktree Initializer for Parallel Agent Sessions.

Automates the creation of git worktrees under `.worktrees/<TICKET>` and symlinks critical
gitignored iOS and Agent config files (`Secrets.xcconfig`, `Local.xcconfig`, `.env`,
`GoogleService-Info.plist`, `.agents/`, `.claude/`, and optional `Pods/` when gitignored)
without dirtying `git status`.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import sys

BUG_TYPES = {"bug", "bugfix", "fix", "hotfix"}
TASK_TYPES = {"task", "feat", "feature", "slice"}
VALID_TICKET_TYPES = sorted(BUG_TYPES | TASK_TYPES)


def sanitize_slug(slug: str, ticket: str = "") -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", slug.strip().lower()).strip("-")
    if ticket:
        t_prefix = re.sub(r"[^a-z0-9]+", "-", ticket.strip().lower()).strip("-") + "-"
        if clean.startswith(t_prefix):
            clean = clean[len(t_prefix) :].strip("-")
    return clean


def resolve_branch_name(
    ticket: str,
    branch: str | None = None,
    ticket_type: str | None = None,
    slug: str | None = None,
) -> str:
    """Resolve standardized branch name matching ios-flow-bug (`bugfix/...`) and ios-flow-task (`feat/...`)."""
    if branch and branch.strip():
        return branch.strip()

    t_clean = ticket.strip()
    if ticket_type and ticket_type.strip():
        prefix = "bugfix" if ticket_type.strip().lower() in BUG_TYPES else "feat"
    else:
        t_upper = t_clean.upper()
        prefix = "bugfix" if t_upper.startswith(("BUG", "FIX", "HOTFIX")) else "feat"

    clean_slug = sanitize_slug(slug, t_clean) if slug else ""
    if clean_slug:
        return f"{prefix}/{t_clean}-{clean_slug}"
    return f"{prefix}/{t_clean}"


def run_cmd(cmd: list[str], check: bool = True, cwd: str | None = None) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=check, cwd=cwd)
    return res.stdout.strip()


def get_repo_root() -> pathlib.Path:
    try:
        toplevel = run_cmd(["git", "rev-parse", "--show-toplevel"])
        common_dir = run_cmd(["git", "rev-parse", "--git-common-dir"])
        if common_dir and common_dir != ".git":
            return pathlib.Path(common_dir).resolve().parent
        return pathlib.Path(toplevel).resolve()
    except Exception as e:
        sys.exit(f"❌ Error: Not inside a git repository ({e}).")


def ensure_gitignore(repo_root: pathlib.Path) -> None:
    gitignore = repo_root / ".gitignore"
    entry = ".worktrees/"
    if gitignore.exists():
        content = gitignore.read_text(encoding="utf-8")
        if entry not in content:
            with open(gitignore, "a", encoding="utf-8") as f:
                f.write(f"\n# Git worktrees for parallel agent sessions\n{entry}\n")
            print("📝 Added .worktrees/ to .gitignore")
    else:
        gitignore.write_text(f"# Git worktrees for parallel agent sessions\n{entry}\n", encoding="utf-8")
        print("📝 Created .gitignore with .worktrees/")


def is_git_ignored(repo_root: pathlib.Path, rel_path: str) -> bool:
    return subprocess.run(["git", "check-ignore", "-q", rel_path], cwd=repo_root).returncode == 0


def symlink_item(src: pathlib.Path, dst: pathlib.Path, repo_root: pathlib.Path) -> None:
    if not src.exists() and not src.is_symlink():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink() or dst.exists():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink(missing_ok=True)
    dst.symlink_to(src.resolve())
    try:
        rel_dst = dst.relative_to(repo_root)
    except ValueError:
        rel_dst = dst
    print(f"   🔗 Symlinked: {src.name} -> {rel_dst}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Native iOS Worktree Initializer for Parallel Agent Sessions")
    parser.add_argument("ticket", help="Ticket identifier (e.g. PAY-101, APP-123, BUG-404)")
    parser.add_argument(
        "-b",
        "--branch",
        help="Custom branch name (default: feat/<TICKET>[-<slug>] or bugfix/<TICKET>[-<slug>])",
    )
    parser.add_argument(
        "-t",
        "--type",
        dest="ticket_type",
        choices=VALID_TICKET_TYPES,
        help="Ticket classification ('bug' -> bugfix/<TICKET>, 'task'/'slice' -> feat/<TICKET>)",
    )
    parser.add_argument("--slug", help="Optional short kebab-case slug appended to branch name")
    parser.add_argument("--from-ref", "--from", dest="from_ref", default="HEAD", help="Base commit/branch reference (default: HEAD)")
    parser.add_argument("--link-pods", action="store_true", help="Also symlink gitignored Pods/ from root checkout")
    parser.add_argument("--dir", dest="custom_dir", help="Custom worktree destination path")

    args = parser.parse_args()
    ticket = args.ticket.strip()
    repo_root = get_repo_root()

    branch = resolve_branch_name(ticket, branch=args.branch, ticket_type=args.ticket_type, slug=args.slug)

    worktree_dir = pathlib.Path(args.custom_dir).resolve() if args.custom_dir else repo_root / ".worktrees" / ticket

    print("=" * 70)
    print(f"🚀 Initializing iOS Worktree for [{ticket}]...")
    print("=" * 70)

    ensure_gitignore(repo_root)

    if worktree_dir.exists():
        print(f"ℹ️  Worktree folder already exists at: {worktree_dir}")
    else:
        worktree_dir.parent.mkdir(parents=True, exist_ok=True)
        has_local = subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=repo_root).returncode == 0
        has_remote = subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}"], cwd=repo_root).returncode == 0

        if has_local:
            print(f"🌿 Checking out existing local branch '{branch}'...")
            run_cmd(["git", "worktree", "add", str(worktree_dir), branch], cwd=repo_root)
        elif has_remote:
            print(f"🌿 Checking out remote branch 'origin/{branch}'...")
            run_cmd(["git", "worktree", "add", str(worktree_dir), "-b", branch, f"origin/{branch}"], cwd=repo_root)
        else:
            print(f"🌿 Creating new branch '{branch}' from '{args.from_ref}'...")
            run_cmd(["git", "worktree", "add", str(worktree_dir), "-b", branch, args.from_ref], cwd=repo_root)

    print("\n🔗 Symlinking gitignored iOS and Agent configs...")
    for cfg_name in ("Secrets.xcconfig", "Local.xcconfig", "Config.local.xcconfig", ".env", ".env.local"):
        cand = repo_root / cfg_name
        if cand.exists() and is_git_ignored(repo_root, cfg_name):
            symlink_item(cand, worktree_dir / cfg_name, repo_root)

    for pattern in ("**/GoogleService-Info.plist", "**/Secrets.xcconfig", "**/Local.xcconfig"):
        for p in repo_root.glob(pattern):
            if any(part in p.parts for part in (".worktrees", "Pods", "build", "DerivedData", ".git")):
                continue
            rel = p.relative_to(repo_root)
            dst = worktree_dir / rel
            if not dst.exists() and is_git_ignored(repo_root, str(rel)):
                symlink_item(p, dst, repo_root)

    # Agent configs
    symlink_item(repo_root / ".agents", worktree_dir / ".agents", repo_root)
    symlink_item(repo_root / ".claude", worktree_dir / ".claude", repo_root)

    # Optional CocoaPods directory when gitignored
    pods_dir = repo_root / "Pods"
    if args.link_pods and pods_dir.is_dir() and not (worktree_dir / "Pods").exists() and is_git_ignored(repo_root, "Pods"):
        symlink_item(pods_dir, worktree_dir / "Pods", repo_root)

    # Symlink xcode-build.py if present in root scripts/ and gitignored
    xb_wrapper = repo_root / "scripts" / "xcode-build.py"
    wt_xb_wrapper = worktree_dir / "scripts" / "xcode-build.py"
    if xb_wrapper.exists() and not wt_xb_wrapper.exists() and is_git_ignored(repo_root, "scripts/xcode-build.py"):
        symlink_item(xb_wrapper, wt_xb_wrapper, repo_root)

    print("\n" + "=" * 70)
    print(f"✅ iOS WORKTREE READY: {worktree_dir}")
    print(f"   • Ticket:         {ticket}")
    print(f"   • Branch:         {branch}")
    print("   • Build Wrapper:  .agents/scripts/xcode-build.py (OS flock + isolated DerivedData)")
    print("=" * 70)
    print("👉 To begin work in this isolated workspace:")
    print(f'   cd "{worktree_dir}"')
    print("=" * 70)


if __name__ == "__main__":
    main()
