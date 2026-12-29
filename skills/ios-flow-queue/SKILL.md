---
name: ios-flow-queue
description: Single-chat multi-task orchestrator for running multiple iOS bugs and standalone tasks concurrently in isolated git worktrees with batched human gate approvals. Dispatches sub-agents per ticket running `ios-flow-bug` or `ios-flow-task` serialized safely via `xcode-build.py` and simulator mutex leases.
when_to_use: Invoke explicitly with /ios-flow-queue <ticket list> (e.g. "/ios-flow-queue PAY-101 (bug: ...), APP-105 (task: ...)"), "/ios-flow-queue status", or "/ios-flow-queue resume". Do NOT auto-trigger.
disable-model-invocation: true
---

# iOS Flow Queue — Multi-Task Orchestrator

Orchestrate multiple iOS tickets from **1 single chat prompt** while preserving 100% of `ios-flow-bug` and `ios-flow-task` discipline.

The coordinator owns **worktree provisioning**, **sub-agent dispatch**, and **batched Gate 1 / 2 / 3 approvals**. Each sub-agent owns execution inside its isolated `.worktrees/<TICKET>/` sandbox.

---

## Subcommands

- `/ios-flow-queue <ticket list>`: Parse tasks, provision worktrees, and dispatch parallel Phase 1 grounding.
- `/ios-flow-queue status`: Run `queue-monitor.py --once` and summarize current state.
- `/ios-flow-queue resume`: Inspect `.worktrees/*` and `plans/*/flow-*.md` via `--once`, then resume pending sub-agents from their recorded Gate/Phase.

*(Resolve `queue-monitor.py` from this skill's `scripts/queue-monitor.py` path — e.g. `.agents/skills/ios-flow-queue/scripts/queue-monitor.py`, `.claude/skills/ios-flow-queue/scripts/queue-monitor.py`, or `skills/ios-flow-queue/scripts/queue-monitor.py`.)*

---

## Step 1 — Parse & Classify Queue

Extract each ticket ID and brief from the user's prompt. Classify into:
- **`bug`** → Sub-agent executes `ios-flow-bug` (`SKILL.md`).
- **`task`** (standalone feature/enhancement without `CONTRACT.md`) → Sub-agent executes `ios-flow-task` (`SKILL.md`).
- **`slice`** (existing `plans/<EPIC>/PLAN.md`) → Sub-agent executes `ios-plan-slicing` (`SKILL.md`).

*(Ambiguous item? Default to `task` if describing new behavior, `bug` if describing broken behavior, and note the classification in Gate 1.)*

---

## Step 2 — Provision Worktrees

Run **one single shell command** from repo root, passing each ticket's Step 1 classification (`bug`, `task`, or `slice`) and optional short kebab-case `<slug>` so `init_worktree.py` creates the exact `bugfix/<TICKET>-<slug>` or `feat/<TICKET>-<slug>` branch upfront:
```bash
python3 <skills-root>/ios-flow-queue/scripts/queue-monitor.py --init bug:<TICKET_1>:<slug> task:<TICKET_2>:<slug> ...
```
This creates `.worktrees/<TICKET>` (`<0.2s` each) on the standardized branch and symlinks gitignored iOS `.xcconfig`/plist secrets, `.agents/`, and `.claude/` without dirtying `git status`.

---

## Step 3 — Parallel Sub-Agent Dispatch (Phase 1 Only)

Invoke up to **3 concurrent background sub-agents** (queued in waves if > 3 tickets to prevent Mac RAM exhaustion). Give every sub-agent these **4 Hard Rules**:

1. **Strict Worktree Confinement:** Read, edit, compile, and run `git`/`xcode-build.py`/Maestro **only** inside `.worktrees/<TICKET>/`. Never touch root repo source files.
2. **Skill Fidelity:** Read and follow `ios-flow-bug` (for `bug`) or `ios-flow-task` (for `task`) verbatim. Do not skip `ios-test-hunter`, `ios-guard-blast`, `ios-hygiene.md`, or `suite-runner.py --install`.
3. **Gate Stop Boundary:** Complete **Phase 1 (Read-Only Grounding)**, write `plans/<TICKET>/flow-{bug,task}.md` containing `[WAITING_GATE_1]` on its status header, then **STOP IMMEDIATELY** and return a concise Gate 1 summary (≤ 6 bullets). Never edit production Swift code before Gate 1 approval.
4. **Decoupled Xcode Build Lock & Simulator Lease:** In Phase 2–3, compile exclusively via the OS-flock wrapper (`python3 .agents/scripts/xcode-build.py ...` or `scripts/xcode-build.py`, never raw `xcodebuild`) so parallel Xcode builds queue cleanly with isolated `-derivedDataPath` without exhausting Mac RAM; deploy & verify exclusively via `suite-runner.py ... --install` so parallel agents auto-lease separate booted iOS Simulator UDIDs safely. (If `xcode-build.py` exits with `75` / `[BUILD_SLOT_BUSY]`, wait briefly and retry the exact same command — do **not** edit code.)

---

## Step 4 — Batched Human Gate Approvals (Main Chat)

When Phase 1 sub-agents finish, present **one consolidated Gate 1 table** in the main chat:

| Ticket | Type | Track | Root Cause / Implicit Contract | Statechart | Allowlist Scope | Open Questions |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |

Wait for the user's single batched reply (e.g., *"Approve all"*, or *"Approve PAY-101; for APP-105 use option B"*).

- On approval, instruct each approved sub-agent to clear `[WAITING_GATE_1]`, record the user's **Decision**, advance `Phase: 2   Gate passed: 1`, and execute autonomously through **Phase 2 → Phase 3** until **Gate 2** (`[WAITING_GATE_2]`).
- Repeat the same batched review at **Gate 2 (Approve Code & Simulator Proof)** and **Gate 3 (Ship MR)**, then remind the user to clean up finished worktrees (`git worktree remove .worktrees/<TICKET>`).

---

## Coordinator Iron Rules

- **Zero Direct Edits by Coordinator:** The main chat agent must never edit Swift/Xcode files or run `xcodebuild` / `xcode-build.py` directly — always delegate to the ticket's sub-agent inside `.worktrees/<TICKET>/`.
- **No Redundant Tracking Files:** Never create queue-level `.md`/`.json` files; `queue-monitor.py` reads directly from each ticket's `plans/<TICKET>/flow-{bug,task}.md`, `/tmp/ios_xcode_locks/*.lock`, and `/tmp/ios_sim_locks/*.lock`.
- **Diff Budget Respect:** Every ticket sub-agent must still respect its ≤ 300 lines per step MR cap.
