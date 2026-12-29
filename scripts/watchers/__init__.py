"""Shared Jira & Merge Request / Pull Request watcher core for ios-agentic-sdlc.

Zero external dependencies (Python 3.9+ stdlib only). Supports:
- Schedule-aware dual mode (`work-hours` interactive gates vs `after-hours` autonomous Draft MR + Morning Digest)
- Multi-session atomic state & PID/TTL claim leases (`state.py`)
- 2-stage deterministic git blame & Swift/ObjC/Crashlytics stacktrace ownership (`author_blame.py`)
- MR/PR review comment filtering, anti-self-reply loop & BLOCK/WARNING/INFO triage (`comment_classifier.py`)
- Jira Cloud/Server + GitLab/GitHub REST/CLI adapters (`providers.py`)
- 2-tier repo-root Morning Digest (`plans/_overnight/YYYY-MM-DD/INDEX.md` + per-item detail markdown) (`digest.py`)
"""

from __future__ import annotations

__version__ = "1.0.0"
