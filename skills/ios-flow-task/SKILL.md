---
name: ios-flow-task
description: One-command workflow for a standalone iOS feature or enhancement task without an upfront CONTRACT.md — Understand (Implicit Contract) → Build → Prove on Simulator → Ship, with the user speaking only at 3 gates. Bridges the gap between full epic slicing and bug fixing. Chains ios-guard-blast, ios-design-state, ios-test-author, ios-test-runner, and ios-ship-mr under rules/ios-hygiene.md and suite-runner.py --install. Resumable from plans/<TICKET>/flow-task.md.
when_to_use: Invoke explicitly with /ios-flow-task <TICKET> [description/brief] (or "/ios-flow-task resume <TICKET>"). Use for single mid-sprint tasks without an upfront CONTRACT.md. Do NOT auto-trigger.
disable-model-invocation: true
---

# iOS Flow Task — Understand → Build → Prove on Simulator → Ship (→ Feedback)

This skill owns the **order**, the **gates**, and the **state file** for a standalone iOS feature or enhancement task. Every phase delegates to an existing `ios-*` skill or subagent. Project-local conventions in `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` apply throughout when present.

The user speaks at **3 gates**. Everything between gates executes autonomously.

*(Note: `<work>` defaults to the repository root, or the external folder defined in `ios-sdlc-workdir.md` when Stealth Mode is active.)*

## State — `<work>/plans/<TICKET>/flow-task.md`

Created on first run; read first on every resume:

```markdown
# <TICKET> flow task
Phase: 1|2|3|4|5   Gate passed: 0|1|2|3   Track: fast|sliced   Step: 1/1 (or 1/2)   Branch: <name>   Base: <branch>
## Implicit Contract (Codebase Grounding) ← phase 1 (read-only): existing Views/VCs/ViewModels/Models/Services/Routes
## Blast Radius & Allowlist               ← phase 1: Direct Allowlist | Downstream Consumers | Explicit Non-Impact
## Anomaly Triangle & Acceptance          ← phase 1: 1-line happy path formula + AC-n bullets (safe fallback, errors, lifecycle)
## Statechart                             ← phase 1 (via /ios-design-state if non-trivial, else `Statechart: SKIPPED (<reason>)`)
## Open Questions & Assumptions           ← phase 1: resolved ones struck through
## Decision & Step Ladder                 ← gate 1: user approval + step outline (step-01..step-03 if sliced)
## Baseline                               ← unit test suites run + counts, before the change
## Loop Log                               ← phases 3 and 5, one line per round: findings kept / dropped / re-test result
```

`/ios-flow-task resume <TICKET>` continues from the recorded phase. Never redo a passed gate.

---

## Phase 1 — Understand & Ground (Read-Only, Zero Code Changes)

1. **Ticket & Inputs:** Read ticket, description, and attached PRD/Figma/API specs.
   - Missing Figma or API? Never halt — adopt Mock-First mode and record assumptions under `Open Questions & Assumptions`.
2. **Codebase Grounding & Implicit Contract (Anti-Hallucination):**
   - Read-only scan of the target feature area in the repository.
   - Extract the **Implicit Contract**: exact existing Swift views/controllers, ViewModels (`@Observable` / `@Published` / events), `Codable`/domain models, service/repository protocols, navigation routes, and `accessibilityIdentifier` conventions.
   - **Iron Rule:** Never invent duplicate abstractions or single-use wrapper protocols when existing signatures suffice.
3. **Blast Radius & Scope Lock (via `ios-guard-blast`):**
   - **🟢 Direct Impact (Strict Allowlist):** 2–5 files directly created or modified (plus `project.pbxproj` when adding/removing Swift files).
   - **🟡 Downstream Impact (Consumers):** Adjacent screens/observers found via `rg` that consume modified state/types.
   - **🔴 Explicit Non-Impact:** Unrelated modules strictly forbidden from refactoring.
4. **Acceptance & Anomaly Triangle:**
   - Happy path is a 1-line formula: `[Current State] + [Event] -> [Target State]`.
   - Acceptance criteria (`AC-01`..`AC-n`) focus 100% on the **Anomaly Triangle**:
     - *Missing/Nil Backend Data:* Map to safe state (`.unknown` / neutral UI), never optimistic.
     - *Errors & Resiliency:* Timeouts, 4xx/5xx, offline fallback, retry.
     - *iOS Lifecycle & Stored Invariants:* Pop-and-push-again, modal dismiss, background → foreground, background kill (`simctl terminate`), logout/account switch, iPad/dark mode.
5. **Statechart Modeling (via `ios-design-state`):**
   - Apply `ios-design-state` Skip Rule. If trivial CRUD/UI, record `Statechart: SKIPPED (<reason>)`.
   - If non-trivial (≥ 4 states, async concurrency/double-submit, or background-kill/re-push invariant), invoke `ios-design-state` Mode 1 to write the Mermaid `stateDiagram-v2` + Transition & Guard Table (`IGNORE`/`DROP`) + Lifecycle Recovery under `## Statechart`, then validate with `python3 <skills-root>/ios-design-state/scripts/validate-statechart.py <work>/plans/<TICKET>/flow-task.md`.
6. **Track Selection:**
   - **Fast:** Diff ≤ 150 lines, ≤ 4 files, 1 self-contained step (`step-01`).
   - **Sliced:** Diff 150–600 lines → split into 2–3 lightweight steps (≤ 300 lines each):
     - `step-01`: Model/mapper/ViewModel logic & unit tests (no UI).
     - `step-02`: UI layout, `.accessibilityIdentifier(...)` tags, ViewModel binding on mock data.
     - `step-03`: Real API/persistence integration, error handling, and polish.
   - Larger than 600 lines → stop and recommend `/ios-plan-feature` + `/ios-plan-slicing`.
7. **Open Questions:** List ambiguities with persona-aware Slack snippets (`👉 [A]` vs `👉 [B]`) and safe default assumptions.

### 🚦 Gate 1 — Direction & Scope

Present: Implicit Contract summary, Allowlist files, selected Track, Step Ladder, Statechart (if generated), Acceptance lines, and Open Questions.
Wait for user decision. Record user response under **Decision & Step Ladder**.

---

## Phase 2 — Build (Scoped & Decoupled)

1. **Branch & Workspace:** Branch `feat/<TICKET>-<slug>` from base. When running parallel agents, execute inside `.worktrees/<TICKET>` (initialized via `python3 .agents/scripts/init_worktree.py <TICKET> --type task --slug <slug>` or `.agents/scripts/init-worktree.sh`; if pre-provisioned without `-<slug>`, rename in place via `git branch -m feat/<TICKET>-<slug>`).
2. **Baseline:** Run feature unit tests on clean HEAD to capture baseline count.
3. **Implementation under `rules/ios-hygiene.md`:**
   - Code strictly the current step.
   - Apply YAGNI & Simplify: flatten nesting with `guard` clauses, strip debug `print`s, force unwraps, and speculative params.
4. **Scope Check:** Run `git diff --name-only` against the Direct Impact Allowlist. Max 300 lines diff (excluding `.xcassets`, `.strings`, `.xcstrings`, `.pbxproj`, and test targets).
5. **Layer-by-Layer Unit Tests & Decoupled Simulator Compile:**
   - Add focused unit tests (Swift Testing / XCTest) for **each touched architectural layer with non-trivial logic** (Domain/Mapper rules & `.unknown` fallbacks, ViewModel state/concurrency transitions, Network/Repository/Cache error mapping — skip pure pass-through DI/wiring). When a Statechart is present, cover every Transition Table row involving `Error`, `Guard=false`, `IGNORE`, or `DROP`.
   - Run `swiftlint` on changed files if installed.
   - **Decoupled Simulator Build:** Compile for iOS Simulator using isolated `-derivedDataPath /tmp/ios-sdlc-derived-data` via `python3 .agents/scripts/xcode-build.py build ...` (serializes concurrent worktree builds via OS `flock`). Build failure → fix once; if it fails again, stop. (Exit `75` / `[BUILD_SLOT_BUSY]` means another worktree is building — retry without editing code.)

---

## Phase 3 — Prove on Simulator & Independent Review (Isolated Execution)

Repeat until a round keeps no finding (max 3 rounds). After Phase 2 simulator build succeeds, you may dispatch **`ios-qc-tester`** and **`ios-code-reviewer`** **in parallel**:

1. **Independent QC Execution (`ios-qc-tester` Subagent & Parallel-Safe):**
   - **Delegate to `ios-qc-tester` (`agents/ios-qc-tester.md`, Default):** Pass only ticket ID, PRD / `<work>/plans/<TICKET>/flow-task.md` Acceptance bullets, `<work>/.maestro/<TICKET>/` path, whether frozen flows already exist, simulator UDID (if known), and `--install`. (Do **not** pass Coder reasoning or Swift implementation.) **Split Authoring and Frozen Regression into 2 separate fresh-context `ios-qc-tester` sessions** whenever both are needed (never run both in one session):
   - *Strict subagent scope:* Writes only `<work>/plans/<TICKET>/qc-checklist.md` and `<work>/.maestro/**`, and runs Maestro MCP / `validate-flow.py` / `suite-runner.py`. **Never touches production Swift files.**
   - *Session A — First pass / Authoring (only if ACs lack frozen flows):* deploy the freshly built `.app` to `<udid>` first (`xcrun simctl install <udid> <app_bundle>`), then `ios-qc-tester` writes `qc-checklist.md` (with Execution Modes & 3-Tier Fault Playbook), proves ACs live via `ios-test-author` (Maestro MCP `inspect_screen` at most once per new screen + batched `run`), registers random overlays in `popups.json`, freezes standalone `.yaml` flows, validates with `validate-flow.py`, and ends Session A.
   - *Session B — Re-runs / subsequent rounds / regression (fresh session):* `ios-qc-tester` executes frozen flows via `suite-runner.py <work>/.maestro/<TICKET>/ -m step --install` (auto-leases an idle booted simulator UDID via mutex lock, installs `.app` exclusively onto that simulator, streams live ANSI Terminal, and block-waits until completion — never poll `progress.log`).
   - *Visual design lines (if specified):* `device.py check` against Figma spec (`pt`).
   - **Negative Control:** For newly added safety guards, verify failure when the guard is temporarily inverted/reverted locally (restore right after and verify `git diff`).
2. **Independent Code Review (`ios-code-reviewer` Subagent + Diff Audit):**
   - **Delegate to `ios-code-reviewer` (`agents/ios-code-reviewer.md`):** Spawn the read-only `ios-code-reviewer` subagent with only `<work>/plans/<TICKET>/flow-task.md` (Implicit Contract, Allowlist, Statechart, ACs), `<work>/plans/<TICKET>/qc-checklist.md` (if present, to verify `Unit-Test-Delegated` gaps), and `git diff <base>...HEAD` — never the Coder's reasoning. Runs a 2-pass Holistic-First audit (Flow & Completeness Map + Statechart-to-Code + Layer-by-Layer Unit Test Coverage Gate first, then targeted line drill-down for Concurrency/State Leakage/Silent Failures, blast radius, `project.pbxproj`, hygiene, and Allowlist; diff size `~300` lines is advisory only).
   - Complete `ios-ship-mr` Step 1–2 and **Claim Check**.
3. **Finding Resolution & `PASS_WITH_GAPS` Reconciliation:** Fix kept findings (all 🔴 Blockers from `ios-code-reviewer` and genuine failures from `ios-qc-tester`), re-run unit tests, and append to **Loop Log**. If `ios-qc-tester` returns `PASS_WITH_GAPS`, cross-check every `Unit-Test-Delegated` TC against `ios-code-reviewer`'s Layer-by-Layer Test Coverage Gate (add missing unit tests in the loop), and carry the explicit gaps table to Gate 2.
   *(For Sliced track: when current step passes, commit and proceed to next step).*

### 🚦 Gate 2 — Approvals

Present: `ios-code-reviewer` Verdict, `Flow & Completeness Map` & `Layer-by-Layer Test Gate`, Diff line count, unit test results, `ios-qc-tester` QC Report (`PASS` / `PASS_WITH_GAPS` with explicit Coverage Gaps if any, `qc-checklist.md` + live simulator proof), and remaining steps. Stop until answered.

---

## Phase 4 — Ship

1. **Commit:** Conventional commit message scoped to ticket (e.g. `feat(checkout): add voucher bottom sheet (#APP-105)`).
2. **MR Description:** Generated via `ios-ship-mr` Step 3 with testing checkboxes filled with simulator proof.
3. **State Update:** Mark Phase 4, Gate 2 passed in `<work>/plans/<TICKET>/flow-task.md`.
4. **Retro:** Record generalized gotchas in `<work>/.agents/gotcha-candidates.md`.

### 🚦 Gate 3 — Hand-off

Print push command (`git push -u origin <branch>`) and MR body. User pushes.

---

## Phase 5 — Review Feedback (Post-Ship)

1. Verify reviewer comments against live code; log valid / invalid in Loop Log.
2. Fix valid feedback, re-test on simulator (`suite-runner.py -m step --install`), create new commit (not amend).

---

## Hard Rules

- **Zero Code Before Gate 1:** Phase 1 is strictly read-only.
- **Allowlist Scope Enforcement:** `git diff --name-only` must never exceed Direct Impact files. Max 300 lines diff per step (excl. assets/strings/pbxproj/tests).
- **Decoupled Build & Simulator Lease:** Compile with isolated `-derivedDataPath` (via `xcode-build.py` in `.worktrees/`); deploy to simulator via `suite-runner.py --install`. Un-isolated `xcrun simctl ... booted` with 2+ booted simulators is mechanically blocked by `ios-guard.py`.
- **Single-File State Tracking:** All status lives in `<work>/plans/<TICKET>/flow-task.md` (except `<work>/plans/<TICKET>/qc-checklist.md` authored exclusively by `ios-qc-tester`). Never generate redundant markdown files.
- **Strict Selector Quality:** Author Maestro flows using semantic selectors (`id:` / `text:` via `accessibilityIdentifier`). Coordinate taps (`point:`) are blocked by `ios-guard.py`.
