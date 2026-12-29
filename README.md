# iOS Agentic SDLC (`ios-agentic-sdlc`)

> 🌐 **Language:** **English** | [Tiếng Việt (README_VI.md)](./README_VI.md)
>
> 📖 **Reference:** [Command Reference & Manual Setup](./docs/COMMANDS.md) · 🤖 **Sister Toolkit:** [`android-agentic-sdlc`](https://github.com/yukido0205/android-agentic-sdlc)

A practical set of rules, pre-tool hooks, independent subagents, and composable workflows for iOS developers using **Claude Code**, **Gemini CLI**, or **Antigravity**.

AI coding assistants are fast at writing isolated Swift views, but in a real Xcode codebase they tend to guess missing specs, dump 2,000-line PRs, corrupt shared `DerivedData` or `project.pbxproj`, introduce subtle Swift Concurrency / Combine `@Published` race conditions, and edit unrelated files when fixing bugs.

Instead of relying on longer system prompts that the model eventually forgets, this toolkit adds lightweight, verifiable guardrails so you can ship small, clean PRs ($\le 300$ lines) and verify them on an iOS Simulator before opening a Pull / Merge Request.

*(All skills and subagents use the `ios-*` prefix so developers working on both iOS and Android can install `ios-agentic-sdlc` and [`android-agentic-sdlc`](https://github.com/yukido0205/android-agentic-sdlc) side-by-side on the same Mac with zero naming collisions.)*

---

## What It Does for Daily iOS Development

### 1. Turns Vague PRDs into Small, Reviewable PRs ($\le 300$ lines)
Asking an agent to build an entire feature in one shot leads to hallucinated APIs and massive diffs.
* **`/ios-plan-feature`** reconciles PRD and Figma gaps into a single `PLAN.md` with Anomaly Triangle edge cases and ready-to-send Slack questions before any Swift code is written.
* **`/ios-plan-slicing`** freezes shared Swift models, service protocols, and ViewModel state in `CONTRACT.md` and splits implementation into vertical steps ($\le 300$ lines per PR). Running `/clear` between `init` $\to$ `plan` $\to$ `step` keeps context fresh and prevents model drift.
* **`/ios-design-state`** models non-trivial ViewModel / Actor state machines as a compact Mermaid `stateDiagram-v2` + Transition & Guard Table (`IGNORE` for double-tap, `DROP` for stale async callbacks), validated statically in 0 tokens via `validate-statechart.py`.

### 2. Protects Xcode Hygiene & Prevents Regression Bugs
* **`hooks/ios-guard.py` (`<20ms`, 0 tokens)** runs natively on both Antigravity and Claude Code before file edits or shell commands to block `xcodebuild` calls without `-derivedDataPath`, un-isolated `xcrun simctl ... booted` commands when multiple simulators are booted, direct `git push` to protected branches (`main`/`master`/`develop`/`release/*`), coordinate taps (`point:`) in Maestro YAML, and raw `maestro test` CLI floods.
* **`/ios-test-hunter` + `/ios-guard-blast`** separate diagnosis from editing: the agent must trace the root cause in read-only mode (checking Swift Concurrency cancellation, Combine `@Published` `willSet` traps, retain cycles, and decoding mismatches) and lock an explicit **Allowlist** of files before touching production code.

### 3. Verifies Changes on iOS Simulator Without Token Bloat
Once Swift code compiles, `/ios-test-author` proves each AC live on a booted iOS Simulator via **Maestro MCP** (`inspect_screen` + batched `run`), auto-registers unexpected overlays in `.maestro/_shared/popups.json`, and freezes passing steps into standalone YAML flows validated by `validate-flow.py`. On subsequent runs, `suite-runner.py` leases an idle Simulator UDID, auto-dismisses iOS system alerts (ATT, Location, Notification, Save Password), and runs frozen suites in an external macOS Terminal window so device logs never flood your LLM context. For pixel-accurate Figma checks, `device.py check` verifies point (`pt`) geometry and hex colors without full-screen vision token bloat.

---

## How It Works: 3 Lightweight Layers

Rather than stuffing every instruction into one giant system prompt, rules are separated by how strictly they need to be enforced:

![How the iOS AI Agent Team Works](./docs/assets/how-it-works.svg)

1. **Always-On Swift Hygiene (`rules/ios-hygiene.md`):** Loaded automatically on every coding task with zero tool overhead. Enforces Lean SOLID, early-return `guard` clauses, zero force unwraps (`!`/`as!`) on runtime data, removes leftover `print()` calls, and honors project-local `CLAUDE.md` / `AGENTS.md` conventions.
2. **Pre-Tool Mechanical Gate (`hooks/ios-guard.py`):** LLMs forget instructions when context grows; Python scripts do not. Runs in `<20ms` before edits or shell commands across both Antigravity (`hooks.json`) and Claude Code (`hookSpecificOutput`).
3. **Human-in-the-Loop Decision Gates:** Workflows pause at **3 high-leverage checkpoints** (*Approve Plan & Statechart* $\to$ *Approve Review & Simulator Proof* $\to$ *Ship PR/MR*) so you review architecture and behavior rather than line-by-line boilerplate.

---

## Everyday Workflows

### Building a Feature (`PRD` $\to$ `PR`)

```bash
# 1. Normalize PRD/Figma into a single lean plan
/ios-plan-feature docs/prds/checkout-discount.md

# 2. Freeze shared Swift contracts & statechart, then /clear before planning a slice
/ios-plan-slicing init EPIC-42
# /clear
/ios-plan-slicing plan slice-01
# /clear

# 3. Implement one vertical step (<= 300 lines) with 2-Pass review & Simulator QA
/ios-plan-slicing step slice-01 step-01

# 4. Prove ACs live via Maestro MCP & freeze validated YAML flows
/ios-test-author plans/EPIC-42/PLAN.md --domain 04-discount

# 5. Re-run frozen flows for regression in a fresh session (0 token bleed) & ship
python3 .agents/skills/ios-test-runner/scripts/suite-runner.py .maestro/EPIC-42/04-discount/ -m step --install
/ios-ship-mr
```

### Fixing a Bug with Proof (`/ios-flow-bug`)

```bash
/ios-flow-bug APP-8092
```

1. **Diagnose & Lock Scope:** `ios-test-hunter` (read-only) finds the root cause; `ios-guard-blast` locks the editable file allowlist; `ios-design-state --delta` models `Before -> After` state transitions if state/timing is involved $\to$ **Gate 1 (You approve)**.
2. **Fix & Layer-by-Layer Unit Tests:** Applies minimal fix under `ios-hygiene.md`, verifies `project.pbxproj` cleanliness, and adds per-layer Swift Testing / XCTest coverage.
3. **Independent 2-Pass Review & Simulator Proof:** Dispatches `ios-code-reviewer` and `ios-qc-tester` in parallel (`suite-runner.py --install` + negative control) $\to$ **Gate 2 (You approve)** $\to$ `/ios-ship-mr` (**Gate 3**).

---

## Running Parallel Agents Safely on One Mac

Running two iOS agents concurrently on one Mac normally causes three collisions: `xcodebuild` corrupts Xcode's shared `DerivedData` and spikes Mac RAM, `xcrun simctl ... booted` hijacks whichever Simulator booted first, and `git worktree` leaves out gitignored `.xcconfig` / `GoogleService-Info.plist` files.

Three lightweight scripts keep parallel runs isolated:

* **`.agents/scripts/init-worktree.sh <TICKET>` (`<0.2s`):** Creates `.worktrees/<TICKET>` and automatically symlinks gitignored `Secrets.xcconfig`, `Local.xcconfig`, `GoogleService-Info.plist`, `.env`, `.agents/`, and `.claude/`.
* **`.agents/scripts/xcode-build.py`:** Uses OS-level `fcntl.flock()` semaphores (`/tmp/ios_xcode_locks/slot-*.lock`), isolated `-derivedDataPath /tmp/ios-sdlc-derived-data`, and `-jobs 4` inside worktrees so concurrent Xcode builds queue cleanly without exhausting RAM.
* **`suite-runner.py --install`:** Acquires an `fcntl` mutex lease on an idle booted Simulator (`/tmp/ios_sim_locks/<udid>.lock`), installs the `.app` strictly onto that UDID, and runs Maestro tests in isolation.

```bash
# Run multiple iOS bugs and standalone tasks concurrently from a single chat prompt
/ios-flow-queue PAY-101 (bug: crash on pop), APP-105 (task: add date filter sheet)
```

### Dual-Mode Jira & MR Watchers (`work-hours` & `after-hours`)

Pin a single Coordinator session in the morning (`/ios-watch-jira start`) or run `.agents/scripts/watch-daemon.py` in the background at **0 LLM tokens while idle**:

* **`work-hours` (08:30–18:00 Mon–Fri):** Python polls Jira & GitLab/GitHub MRs/PRs silently, runs 0-token Stage-1 Swift/ObjC stacktrace `git blame` + `BLOCK`/`WARNING`/`INFO` comment classification, and wakes the Coordinator session only when new items arrive — preserving all interactive Human Gates.
* **`after-hours` (Evenings & Weekends):** Automatically switches to a parallel fresh-session worker pool (`.worktrees/<TICKET>`), selects the best option matching requirements (or drafts a blame-backed Jira re-assignment), verifies with `xcode-build.py` + Swift Testing/XCTest + `ios-code-reviewer` + `ios-qc-tester` (`--headless`), opens a **Draft MR/PR**, and writes a 2-tier **Morning Digest** (`plans/_overnight/YYYY-MM-DD/INDEX.md` + per-item detail files) for 5-minute morning review.

---

## Quick Start

### Prerequisites
* macOS with Xcode (`xcodebuild` & `xcrun simctl` available) and Python 3.9+
* [Maestro CLI](https://maestro.mobile.dev/) installed (`curl -fsSL "https://get.maestro.mobile.dev" | bash`)
* At least one booted iOS Simulator (`xcrun simctl list devices booted`)

### Installation

Clone this repository once, then link or copy the configuration into your iOS project (or globally):

```bash
git clone https://github.com/yukido0205/ios-agentic-sdlc.git
cd ios-agentic-sdlc
chmod +x install.sh

# Install into a specific iOS project (supports Antigravity/Gemini CLI & Claude Code)
./install.sh --project /path/to/your-ios-app --target all

# Or install globally across all projects on your machine (safe alongside android-agentic-sdlc)
./install.sh --global --target all
```

*(Use `--target agy` for Antigravity/Gemini CLI only, `--target claude` for Claude Code only, `--copy` to commit files directly into your repo, `--with-root-scripts` to also expose helper scripts in `<project>/scripts/`, or `--stealth` to keep generated `plans/` & `.maestro/` completely outside the target repo under `<kit>/work/<repo>/`. See [`docs/COMMANDS.md`](./docs/COMMANDS.md#3-manual-installation--directory-layout) for manual setup.)*

### Optional: Slim Maestro MCP Wrapper (Filter Layout-Only Nodes)

To strip pure layout containers from `inspect_screen` responses before they enter your LLM context — keeping only nodes with `id`, `text`, `accessibilityText`, `value`, or `clickable="true"` — point your MCP client's `maestro` server entry at `scripts/maestro-mcp-wrapper.py`:

```json
{
  "mcpServers": {
    "maestro": {
      "command": "python3",
      "args": ["/path/to/ios-agentic-sdlc/scripts/maestro-mcp-wrapper.py"]
    }
  }
}
```

*(Set `MAESTRO_WRAPPER_RAW=1` to bypass filtering, `MAESTRO_WRAPPER_MAX_NODES=120` to adjust the node cap, `MAESTRO_WRAPPER_MAX_INSPECTS=20` to adjust the session circuit breaker (`0` = unlimited), or run `python3 scripts/maestro-mcp-wrapper.py --filter dump.xml` standalone.)*

---

## Skill Overview (13 Core Skills)

Full syntax, arguments, and flags are documented in [`docs/COMMANDS.md`](./docs/COMMANDS.md).

| Phase | Skill | Purpose |
| :--- | :--- | :--- |
| **Plan** | `/ios-plan-feature` | Turns messy PRDs/Figma links into one lean `PLAN.md` + Slack clarification questions. |
| **Plan** | `/ios-plan-slicing` | Splits epics into Swift `CONTRACT.md` + vertical steps ($\le 300$ lines) across fresh sessions. |
| **Design** | `/ios-design-state` | Authors & validates Statecharts (`stateDiagram-v2` + Transition Table via `validate-statechart.py`). |
| **Diagnose** | `/ios-test-hunter` | Read-only iOS root-cause investigator (Concurrency, Combine, Lifecycle, Decoding, Leaks). |
| **Guard** | `/ios-guard-blast` | Locks an allowlist of editable files and generates a 3-tier iOS regression matrix. |
| **Verify** | `/ios-test-author` | Proves ACs live on Simulator via Maestro MCP and freezes validated YAML flows (`validate-flow.py`). |
| **Verify** | `/ios-test-runner` | Runs frozen Maestro suites in an external Terminal with Simulator UDID leases & Figma `pt` checks. |
| **Flow** | `/ios-flow-bug` | End-to-end bug workflow (*Diagnose* $\to$ *Fix* $\to$ *Prove* $\to$ *Ship*) with 3 approval gates. |
| **Flow** | `/ios-flow-task` | Standalone sprint task workflow without an upfront contract file. |
| **Flow** | `/ios-flow-queue` | Runs multiple iOS tickets concurrently in isolated git worktrees with batched approvals. |
| **Watch** | `/ios-watch-jira` | Watches assigned Jira tickets: 2-stage Swift root-cause + `git blame` re-assign or fix (`work-hours` & `after-hours`). |
| **Watch** | `/ios-watch-mr` | Creates Draft MRs/PRs and triages review feedback (`BLOCK` / `WARNING` / `INFO`) with mandatory code Claim Check. |
| **Ship** | `/ios-ship-mr` | Audits Swift/`pbxproj` diffs against test logs and drafts conventional commits + PR/MR bodies. |

### Independent Subagents (`agents/`)

Installed automatically by `install.sh` into `.agents/agents/` (Antigravity) and `.claude/agents/` (Claude Code, with native tool mapping):

| Agent | Permissions | Role |
| :--- | :--- | :--- |
| **`ios-code-reviewer`** | Read-only (`git diff` / `read_file`) | Runs a 2-pass **Holistic-First** audit in a clean context: maps end-to-end flow, 1-to-1 Statechart completeness, and **Layer-by-Layer Unit Test Coverage Gate** before drilling down into **Swift Concurrency/Combine races, State Leakage, Silent Failures**, `project.pbxproj`, blast radius, and hygiene (`APPROVE` / `REQUEST_CHANGES`; ~300-line size is advisory only). |
| **`ios-qc-tester`** | Test-only (`qc-checklist.md` + `.maestro/**`) | Designs an independent black-box QC checklist with 4 **Execution Modes** (`E2E-Real`, `E2E-Fault`, `E2E-Stress`, `Unit-Test-Delegated`), runs a **3-tier iOS Simulator Concurrency & Fault-Injection Playbook** via Maestro + `suite-runner.py --install`, and reports `PASS` / `PASS_WITH_GAPS` / `FAIL` / `BLOCKED` so host-network/race gaps are never silently skipped. |

Both agents can be invoked standalone or automatically in parallel during `/ios-flow-task` Phase 3, `/ios-flow-bug` Phase 3, and `/ios-plan-slicing step` Phase C.

---

## License

Released under the [MIT License](./LICENSE).

*iOS, Swift, Xcode, Apple, Claude, Gemini, Antigravity, Maestro, Figma, Jira, GitLab, GitHub, and Slack are trademarks of their respective owners. This project is an independent open-source toolkit and is not affiliated with, sponsored by, or endorsed by any of them.*
