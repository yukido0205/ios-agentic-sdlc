# Command Reference (`ios-agentic-sdlc`)

> ← Back to [README.md](../README.md) | [Tiếng Việt (README_VI.md)](../README_VI.md)

Complete syntax, arguments, flags, inputs, outputs, and manual setup paths for all 13 iOS skills, parallel isolation scripts, watchers, and pre-tool guards.

---

## 1. Detailed Skill Reference (13 Core iOS Skills)

### 1.1. `ios-plan-feature` — Lean Requirements & User Stories
- **When to Use:** Starting a new iOS feature from a raw PRD, Figma link, Jira epic, or vague request.
- **Trigger / Command:**
  ```bash
  /ios-plan-feature docs/prds/checkout-discount-prd.md
  # or
  /ios-plan-feature "Build a Face ID / biometric unlock option for users"
  ```
- **Outputs:** Creates or updates `plans/<EPIC>/PLAN.md` containing reconciled requirements, compact Open Questions (with chat-only Slack snippets), Anomaly Triangle User Stories, and technical risks.

---

### 1.2. `ios-plan-slicing` — 3-Tier JIT Contract & Ladder Decomposition
- **When to Use:** Breaking down an epic's User Stories into parallel, reviewable vertical slices ($\le 300$ lines/PR) without context rot.
- **Trigger / Commands (3 Isolated Session Tiers — `/clear` Between Tiers):**
  ```bash
  # Tier 1 (Lead Session): Freeze Swift CONTRACT.md & list high-level Slices Overview (NOT PLANNED), then /clear
  /ios-plan-slicing init ORDER-DISCOUNT

  # Tier 2 (Slice Owner's Fresh Session): Cut ONLY your assigned slice into a step outline (step-01..step-05), then /clear
  /ios-plan-slicing plan slice-01

  # Tier 3 (1 Fresh Session Per Step): Scan code for step-01 only, micro-plan tasks, code, verify & ship PR, then /clear
  /ios-plan-slicing step slice-01 step-01
  ```
- **Outputs:** `plans/<EPIC>/CONTRACT.md` (shared Swift models, protocols, Statechart, ViewModel state/events) and inline step ladders inside `plans/<EPIC>/PLAN.md §4`.

---

### 1.3. `ios-design-state` — Statechart Modeling & Static Validation
- **When to Use:** Designing non-trivial ViewModel/Actor state machines ($\ge 4$ states, nested/parallel states, async concurrency/double-submit, or background-kill/re-push invariants), generating bugfix `Before -> After` state deltas, or reverse-engineering complex Swift ViewModels.
- **Trigger / Commands:**
  ```bash
  # Mode 1: Forward Design into CONTRACT.md or flow-task.md
  /ios-design-state plans/EPIC-42/PLAN.md

  # Mode 2: Bug Delta (Before -> After) for state/timing bugs
  /ios-design-state --delta plans/APP-8092/flow-bug.md

  # Mode 3: Reverse-engineer an existing Swift ViewModel/Actor
  /ios-design-state Features/Checkout/CheckoutViewModel.swift

  # Static Validator (0 tokens): checks reachability, dead-ends, drift, determinism & async safety
  python3 .agents/skills/ios-design-state/scripts/validate-statechart.py plans/EPIC-42/CONTRACT.md
  ```

---

### 1.4. `ios-test-hunter` — Read-Only iOS Defect Diagnosis
- **When to Use:** Analyzing a Jira defect, `.ips` / Crashlytics stack trace, or QA bug report without modifying Swift source code.
- **Trigger / Command:**
  ```bash
  /ios-test-hunter "APP-8092: Screen freezes when user double-taps Pay while offline"
  ```
- **Outputs:** A structured `DIAGNOSIS` report citing exact `File.swift:line` numbers, failure mechanism (Concurrency, Combine `willSet`, Lifecycle/Retain, Decoding, Stale State, Layout/Trait), and files a fix would touch.

---

### 1.5. `ios-guard-blast` — Blast Radius & 3-Tier iOS Regression Matrix
- **When to Use:** Post-diagnosis in bug fixing, or when PRD/Figma specs change mid-sprint.
- **Trigger / Commands:**
  ```bash
  # Mode 1: Mid-flight PRD/Figma delta
  /ios-guard-blast spec docs/prds/v1.md docs/prds/v2.md

  # Mode 2: Bug fix blast radius & allowlist definition
  /ios-guard-blast plans/APP-8092/flow-bug.md
  ```
- **Outputs:** Strict Direct Allowlist (including `project.pbxproj` rules), grepped Downstream Consumers, Explicit Non-Impact perimeter, and `plans/<TICKET>/regression-plan.md`.

---

### 1.6. `ios-test-author` — Prove-First Maestro Authoring & Static Validation
- **When to Use:** Proving acceptance criteria or bug reproductions live on an iOS Simulator first via Maestro MCP (`inspect_screen` + batched `run`), then freezing passing, standalone Maestro YAML flows to disk.
- **Trigger / Commands:**
  ```bash
  # Step 1: Prove ACs live via Maestro MCP and freeze standalone YAML flows
  /ios-test-author plans/APP-8092/flow-bug.md --domain 02-checkout

  # Optional static fallback CLI: Scan Swift accessibilityIdentifiers & Localizable.strings / .xcstrings
  python3 .agents/skills/ios-test-author/scripts/extract-selectors.py . -k "checkout"

  # Step 2: Statically validate authored flows (no coordinate taps, assertions & portability verified)
  python3 .agents/skills/ios-test-author/scripts/validate-flow.py .maestro/APP-8092/
  ```

---

### 1.7. `ios-test-runner` — Simulator Test Engine & Figma `pt` Checker
- **When to Use:** Running frozen Maestro suites for bug reproduction, vertical slice steps, smoke checks, or full regression on a leased iOS Simulator, or verifying Figma geometry/colors in `pt`.
- **CLI & Agent Commands:**
  ```bash
  # Mode 'repro': Fast reproduction run
  python3 .agents/skills/ios-test-runner/scripts/suite-runner.py plans/APP-8092/flow-bug.md -m repro

  # Mode 'step': Runs a vertical slice step in an external streaming macOS Terminal
  python3 .agents/skills/ios-test-runner/scripts/suite-runner.py .maestro/02-checkout/ -m step

  # Mode 'regression' with decoupled build & isolated Simulator UDID lease + install
  python3 .agents/scripts/xcode-build.py build -scheme MyApp -destination "platform=iOS Simulator,name=iPhone 16"
  python3 .agents/skills/ios-test-runner/scripts/suite-runner.py plans/APP-8092/flow-bug.md -m regression --install

  # Figma Design Mode: Check exact pt geometry & hex fills without full-screen vision tokens
  python3 .agents/skills/ios-test-runner/scripts/device.py check .maestro/EPIC-42/design/checkout.tsv
  ```

---

### 1.8. `ios-flow-bug` — End-to-End Bug Lifecycle Orchestrator
- **Trigger / Commands:**
  ```bash
  /ios-flow-bug APP-8092
  /ios-flow-bug resume APP-8092
  ```
- **Outputs:** Stateful tracking file `plans/<TICKET>/flow-bug.md` (with `Statechart Delta` when state/timing checks fire), verified minimal fix, negative control proof, and ready-to-merge branch.

---

### 1.9. `ios-flow-task` — Standalone Sprint Task Orchestrator
- **Trigger / Commands:**
  ```bash
  /ios-flow-task APP-105 "Add voucher selection sheet"
  /ios-flow-task resume APP-105
  ```
- **Outputs:** Single-file state `plans/<TICKET>/flow-task.md`, Layer-by-Layer unit tests, parallel `ios-code-reviewer` + `ios-qc-tester` verification, and ready-to-merge branch.

---

### 1.10. `ios-flow-queue` — Multi-Task Worktree Orchestrator
- **Trigger / Commands:**
  ```bash
  /ios-flow-queue PAY-101 (bug: crash on pop), APP-105 (task: add date filter)
  /ios-flow-queue status
  /ios-flow-queue resume
  ```
- **Outputs:** Provisioned `.worktrees/<TICKET>` sandboxes, serialized `xcode-build.py` builds, isolated Simulator UDID leases, and batched Gate 1/2/3 approvals.

---

### 1.11. `ios-ship-mr` — Diff Auditing & PR / MR Description Author
- **Trigger / Command:**
  ```bash
  /ios-ship-mr
  ```
- **Outputs:** `project.pbxproj` & Statechart alignment audit, Conventional Commit message, and structured PR/MR description with Simulator & unit test evidence.

---

### 1.12. `ios-watch-jira` — Dual-Mode Assigned Jira Watcher & Ownership Triage
- **When to Use:** Pinning a 0-token Coordinator session all day (`/ios-watch-jira start`), triaging newly assigned iOS Jira bugs/tasks (`ios-test-hunter` + 2-stage Swift/ObjC `author_blame.py`), or reviewing overnight autonomous Draft MRs/PRs.
- **Trigger / Commands:**
  ```bash
  # Pin 1 Coordinator session (0 LLM tokens while idle; switches to after-hours worker pool overnight)
  /ios-watch-jira start

  # Triage a single ticket or run one poll cycle
  /ios-watch-jira APP-8092 --mode work-hours
  /ios-watch-jira once
  /ios-watch-jira digest
  ```
- **CLI Entrypoint (`.agents/scripts/watch-jira.py` & `.agents/scripts/watch-daemon.py`):**
  ```bash
  # 24/7 day-to-overnight daemon (auto-attaches macOS caffeinate; auto-detects Claude Code or Antigravity)
  python3 .agents/scripts/watch-daemon.py --daemon --auto-spawn

  # 0-token blocking wakeup inside a pinned Coordinator session
  python3 .agents/scripts/watch-daemon.py --wait-for-event --interval 180

  python3 .agents/scripts/watch-jira.py --once --mode after-hours --dry-run
  python3 .agents/scripts/watch-jira.py --apply-reassign APP-8092 --assignee "<account_id>" --comment-from-digest plans/_overnight/2026-12-29/jira-APP-8092.md
  ```
- **Outputs:** Ownership blame report (`REASSIGN_CANDIDATE` vs `FIX_MYSELF`), interactive Gate 1 or autonomous overnight Draft MR/PR, and 2-tier Morning Digest (`plans/_overnight/YYYY-MM-DD/INDEX.md` + `jira-<TICKET>.md`).

---

### 1.13. `ios-watch-mr` — Draft MR Creator & `BLOCK` / `WARNING` / `INFO` Feedback Watcher
- **When to Use:** Automatically creating tracked Draft MRs/PRs from `/ios-ship-mr` output and triaging unresolved GitLab/GitHub review discussions with mandatory Swift/ObjC code Claim Check.
- **Trigger / Commands:**
  ```bash
  /ios-watch-mr
  /ios-watch-mr 412 --mode work-hours
  /ios-watch-mr create APP-8092
  /ios-watch-mr digest
  ```
- **CLI Entrypoint (`.agents/scripts/watch-mr.py`):**
  ```bash
  python3 .agents/scripts/watch-mr.py --once --dry-run
  python3 .agents/scripts/watch-mr.py --create-mr --ticket APP-8092 --title "fix(checkout): guard empty cart (APP-8092)" --body-file plans/APP-8092/mr-draft.md
  python3 .agents/scripts/watch-mr.py --post-reply --mr 412 --discussion "<disc_id>" --message "Fixed in abc1234 with Swift Testing unit test."
  ```
- **Outputs:** `BLOCK` / `WARNING` / `INFO` triage table, verified fix commits on the MR/PR branch, and ready-to-post draft replies in `plans/_overnight/YYYY-MM-DD/mr-<MR_ID>.md`.

---

## 2. Parallel Agent Isolation Scripts & Pre-Tool Guards

### iOS Worktree Initializer (`.agents/scripts/init-worktree.sh`)
```bash
./.agents/scripts/init-worktree.sh PAY-101 --type bug --slug checkout-crash
# Or for a feature task with gitignored Pods/ symlink:
./.agents/scripts/init-worktree.sh APP-105 --type task --slug voucher-sheet --link-pods
```
*(Pass `--with-root-scripts` to `install.sh` if you also want `./scripts/init-worktree.sh` at the project root.)*

### Serialized Xcode Build Wrapper (`.agents/scripts/xcode-build.py`)
```bash
python3 .agents/scripts/xcode-build.py build -scheme MyApp -destination "platform=iOS Simulator,name=iPhone 16"
```
Uses OS-level `fcntl.flock()` semaphores (`/tmp/ios_xcode_locks/slot-*.lock`, default `1` slot, configurable via `IOS_SDLC_XCODE_SLOTS`), automatically injects isolated `-derivedDataPath /tmp/ios-sdlc-derived-data`, and caps `-jobs 4` inside `.worktrees/` so concurrent sessions never corrupt DerivedData or exhaust Mac RAM.

### Pre-Tool Mechanical Guards (`hooks/ios-guard.py`)
Runs natively in `<20ms` across both **Antigravity** and **Claude Code**:
- **`[maestro-static-gate]`:** Blocks `.maestro/**/*.yaml` files that violate `ac-NN-<slug>.yaml` naming, use coordinate taps (`point: x, y`), or omit assertions.
- **`[xcodebuild-safety-guard]`:** Blocks mutating `xcodebuild` commands without `-derivedDataPath` (preventing shared Xcode DerivedData corruption).
- **`[command-safety-guard]`:** Blocks raw `maestro test` CLI floods, blocks unrequested `--headless` flags, and prompts confirmation on destructive Git / `simctl` commands (`git reset --hard`, `git push --force`, `xcrun simctl erase`, `xcrun simctl uninstall`).
- **`[multi-simulator-guard]`:** Blocks un-isolated `xcrun simctl (install|launch|terminate|uninstall) booted` commands when $\ge 2$ iOS Simulators are booted.
- **`[worktree-build-guard]`:** Blocks raw `xcodebuild` inside `.worktrees/` (enforces `xcode-build.py` OS-flock build semaphore).
- **`[protected-branch-push-guard]`:** Blocks direct `git push` to protected branches (`main`, `master`, `develop`, `release/*`).

### Dual-Mode Jira & MR Watcher Configuration (`.agents/watcher-config.json`)
Set environment variables `JIRA_BASE_URL`, `JIRA_EMAIL` (Jira Cloud), `JIRA_API_TOKEN`, and `GITLAB_TOKEN` / `GITHUB_TOKEN` (or authenticate `glab` / `gh` CLI), and optionally customize `.agents/watcher-config.json`:
```json
{
  "schedule": {
    "work_hours": "08:30-18:00",
    "work_days": ["mon", "tue", "wed", "thu", "fri"],
    "poll_interval_seconds": 180,
    "auto_spawn_work_hours": true,
    "caffeinate_macos": true
  },
  "git_host": { "provider": "auto", "target_branch": "develop" },
  "after_hours": {
    "session_driver": "auto",
    "antigravity_model": "pro",
    "max_concurrent_runs": 2,
    "auto_create_draft_mr": true,
    "allow_jira_reassign": false,
    "allow_auto_reply_info": false
  }
}
```

---

## 3. Manual Installation & Directory Layout

| Target Platform | Workspace Path (Per-Project) | Global Path (Machine-Wide) |
| :--- | :--- | :--- |
| **Antigravity & Gemini CLI** | `<ios-repo>/.agents/skills/ios-*`<br>`<ios-repo>/.agents/agents/ios-*.md`<br>`<ios-repo>/.agents/rules/ios-*.md`<br>`<ios-repo>/.agents/hooks.json`<br>`<ios-repo>/.agents/hooks/ios-guard.py`<br>`<ios-repo>/.agents/scripts/*` | `~/.gemini/config/skills/ios-*`<br>`~/.gemini/config/agents/ios-*.md`<br>`~/.gemini/config/rules/ios-*.md`<br>`~/.gemini/config/hooks.json`<br>`~/.gemini/config/hooks/ios-guard.py`<br>`~/.gemini/config/scripts/*` |
| **Claude Code** | `<ios-repo>/.claude/skills/ios-*`<br>`<ios-repo>/.claude/agents/ios-*.md`<br>`<ios-repo>/.claude/rules/ios-*.md`<br>`<ios-repo>/.claude/hooks/ios-guard.py`<br>`<ios-repo>/.claude/scripts/*` | `~/.claude/skills/ios-*`<br>`~/.claude/agents/ios-*.md`<br>`~/.claude/rules/ios-*.md`<br>`~/.claude/hooks/ios-guard.py`<br>`~/.claude/scripts/*` |

### Enabling `PreToolUse` Guard in Claude Code (`.claude/settings.local.json` / `~/.claude/settings.json`)

`./install.sh --target claude` (or `--target all`) automatically registers `PreToolUse` into `<ios-repo>/.claude/settings.local.json` (project) or `~/.claude/settings.json` (global). For manual setup, add:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Write|Edit|MultiEdit|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -c 'import os,runpy; p=next((x for x in [\".claude/hooks/ios-guard.py\",os.path.expanduser(\"~/.claude/hooks/ios-guard.py\")] if os.path.exists(x)), None); p and runpy.run_path(p, run_name=\"__main__\")'",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

### Repository Structure

```text
ios-agentic-sdlc/
├── LICENSE                       # MIT License
├── README.md                     # Overview, workflows & quick start (English)
├── README_VI.md                  # Overview, workflows & quick start (Vietnamese)
├── docs/
│   ├── COMMANDS.md               # Full command reference, flags & manual setup
│   └── assets/
│       └── how-it-works.svg      # 5-stage architecture & safety guardrail diagram
├── install.sh                    # 1-click installer (Antigravity, Gemini CLI & Claude Code + --stealth)
├── agents/
│   ├── ios-code-reviewer.md      # Independent 2-pass Holistic-First read-only iOS code reviewer
│   └── ios-qc-tester.md          # Independent 3-tier black-box Simulator Maestro QC tester
├── scripts/
│   ├── xcode-build.py            # OS-flock xcodebuild semaphore & isolated DerivedData wrapper
│   ├── init-worktree.sh          # Native iOS Worktree initializer (<0.2s)
│   ├── init_worktree.py          # Cross-platform Python iOS worktree initializer
│   ├── maestro-mcp-wrapper.py    # Layout-only node filter proxy for Maestro MCP (XML/JSON/CSV)
│   ├── render_claude_agent.py    # Renders Antigravity subagents into Claude Code format
│   ├── watch-daemon.py           # Unified 0-token Jira + MR watcher daemon (--wait-for-event / --daemon)
│   ├── watch-jira.py             # Jira assigned-ticket watcher & 1-command morning re-assign CLI
│   ├── watch-mr.py               # Draft MR/PR creator & BLOCK/WARNING/INFO feedback watcher CLI
│   └── watchers/                 # Shared zero-dep core (config, state, Swift blame, classifier, providers, digest)
├── hooks/
│   ├── hooks.json                # PreToolUse lifecycle hook configuration (Antigravity / Gemini CLI)
│   └── ios-guard.py              # <20ms dual-protocol PreToolUse mechanical guard
├── rules/
│   ├── ios-hygiene.md            # Always-on Swift rule: Lean SOLID + Why-only Docs + YAGNI Simplify
│   └── ios-sdlc-routing.md       # Routes iOS repos to ios-* skills when Android skills coexist globally
├── skills/
│   ├── ios-plan-feature/         # Reconcile PRD/Figma into lean PLAN.md + Slack questions
│   ├── ios-plan-slicing/         # 3-tier JIT Swift CONTRACT.md & vertical step slicing
│   ├── ios-design-state/         # Harel Statechart modeling (stateDiagram-v2) & static validator
│   ├── ios-test-hunter/          # Read-only iOS root-cause defect investigator
│   ├── ios-guard-blast/          # Lock editable file allowlist & 3-tier iOS regression matrix
│   ├── ios-test-author/          # Prove ACs live on Simulator via Maestro MCP & freeze YAMLs
│   ├── ios-test-runner/          # Run frozen Maestro suites in Terminal with Simulator lock & Figma pt checks
│   ├── ios-flow-bug/             # End-to-end iOS bug fix orchestrator with 3 approval gates
│   ├── ios-flow-task/            # Standalone iOS sprint task orchestrator with 3 approval gates
│   ├── ios-flow-queue/           # Multi-ticket parallel orchestrator in isolated git worktrees
│   ├── ios-watch-jira/           # Dual-mode Jira Swift root-cause + git-blame watcher & overnight Draft MR flow
│   ├── ios-watch-mr/             # Dual-mode Draft MR/PR creator & BLOCK/WARNING/INFO feedback triage
│   └── ios-ship-mr/              # Audit Swift/pbxproj diff against test logs & draft commit/MR body
├── specs/tla/                    # TLA+ concurrency specs & pure-Python exhaustive BFS verifier
└── tests/                        # Self-contained Python unit tests (guards, wrappers, runner, validators)
```
