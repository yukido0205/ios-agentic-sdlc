---
name: ios-plan-slicing
description: Turns an epic's stories (from /ios-plan-feature or PLAN.md) into a versioned Technical Contract and vertical slices built in parallel on mocks — each slice a short ladder of one-MR steps (≤300 lines) tracked with commit evidence. Uses a Lean 2-File Architecture (PLAN.md + CONTRACT.md) to eliminate over-management.
version: 4.0.0
---

# iOS Vertical Slicing + Technical Contract (Lean Mode)

Break an Epic/PRD into work that:
(a) validates each User Story independently,
(b) lets multiple devs — or parallel AI agents — build simultaneously without overwriting each other's code,
(c) lands as small, reviewable MRs whose progress is provable from git,
(d) **Eliminates Over-Management**: Replaces the 10+ file markdown sprawl with a **Lean 2-File Architecture (`PLAN.md` + `CONTRACT.md`)**.

This is the second half of one pipeline: `/ios-plan-feature` (sources, questions, stories in `PLAN.md`) → `/ios-plan-slicing init` → `plan` → `step`.

*(Note: `<work>` defaults to the repository root, or the external folder defined in `ios-sdlc-workdir.md` when Stealth Mode is active.)*

## Cognitive Load Reduction Rules (Anti-Overmanagement & Anti-Fatigue)

1. **Lean 2-File Architecture (+ Optional `FIGMA-CACHE.md`):**
   - **`PLAN.md`**: Single source of truth for scope, screen map, questions, stories, compact step tables, `<details>` Technical Decisions, and follow-ups — keeping cross-slice delta checks to a single read (`PLAN.md` + `CONTRACT.md`).
   - **`CONTRACT.md`**: Shared Swift models, protocols/service seams, navigation routes, and ViewModel state/events.
   - **`FIGMA-CACHE.md` (Optional):** Machine-read cache for raw Figma node trees, tokens, and copy when Figma is large; mapped via the 1-row-per-screen `Screen Map` in `PLAN.md §1`.
   - **Eliminated Files:** Do NOT create separate `TASK-BREAKDOWN.md`, `PRD-TRACE.md`, `REGRESSION.md`, `TICKETS.md`, `use-cases.md`, or individual `slices/*.md` files. Instead of splitting files on large epics, control length inside `PLAN.md` via **Dense Tables + `<details>` Folding + `DONE` Step Compaction**.
2. **Executive Summary First:** Mode responses begin with a 3-line check:
   - `[Red Flags]`: Breaking Contract/PRD conflicts? (Yes/No + 1 sentence).
   - `[Missing Data]`: Any unmapped fields or unrouted PRD hits?
   - `[Readiness]`: Ready for implementation/merge? (Yes/No).
3. **Zero Happy Path:** Do not write verbose narrative for standard 200 OK operations. Steps and acceptance focus on the **Anomaly Triangle**: edge cases, timeouts, missing data fallbacks, and stored data verification (`act → leave → reopen → observe`).
4. **Ultra-Compact Output:** Max 1 screen scroll (< 300 words). Use markdown tables, checkboxes, and state transitions `[State] + [Event] -> [New State]`. No polite filler.
5. **Language Consistency:** Always generate all artifacts and responses in the language of the repository and PRD (default: English). Never mix languages or switch to another language unless explicitly requested by the user.
6. **Parallel Agent Isolation (Worktree + Build/Simulator Mutex Locks):** For parallel agents executing on one Mac, initialize each ticket's workspace via `.agents/scripts/init-worktree.sh <TICKET>` (`<0.2s`), serialize builds via `python3 .agents/scripts/xcode-build.py ...` (OS `flock` + isolated `-derivedDataPath`), and deploy/verify via `suite-runner.py --install` (leases an idle iOS Simulator UDID).

## When to use

- Breaking down an Epic/PRD with 2+ User Stories that share data or state.
- Stories have a dependency chain (Story B needs Story A's output).
- Planning parallel work — multiple devs, or parallel agents.
- Executing or reporting on a step of an epic already sliced this way.
- User says: "break down this epic", "slice tasks", "split PRD for parallel work", "how do I parallelize this", "vertical slicing", "epic progress".

Do NOT use for a single isolated story, a pure bugfix, or work with no shared state between tasks — a flat task list in `/ios-plan-feature` or `/ios-flow-task` is fine there.

## Inputs to gather first

1. `<work>/plans/<EPIC>/PLAN.md` from `/ios-plan-feature`. Missing → run `/ios-plan-feature` first; do not re-derive requirements here.
2. Platform + architecture so the Contract uses the right Swift types. Default to the repository's existing iOS pattern (e.g., SwiftUI + `@Observable` / MVVM + Combine + Swift Concurrency `async/await`).
3. Artifacts destination: `<work>/plans/<EPIC>/PLAN.md` and `<work>/plans/<EPIC>/CONTRACT.md`.

## Modes — 3-Tier Just-In-Time (JIT) Planning & Strict Session Boundaries

**Why JIT Progressive Slicing?** Asking an AI agent to scan the entire codebase and plan micro-details for 4–5 slices (20+ steps) in a single session causes attention dilution and severe hallucination. Instead, planning is deferred across **3 isolated session tiers** (`init` → `plan <SLICE>` → `step <SLICE> <STEP>`).
Files are kept strictly within `PLAN.md` and `CONTRACT.md`.

| Mode | Session Owner | Trigger | Writes | Does NOT write / Hard Boundary |
|---|---|---|---|---|
| `init <EPIC>` | Tech Lead (Session 1) | `/ios-plan-slicing init <EPIC>` | `CONTRACT.md` + appends high-level `§4 Slices Overview` table (`Status: NOT PLANNED`) to `PLAN.md` | Individual step breakdowns for slices. **Ends with `/clear`.** |
| `plan <slice-id>` | Slice Owner (Session 2) | `/ios-plan-slicing plan <slice-id>` | Compact 1-row-per-step table (`step-01..step-05`: Scope + Key AC) + empty `<details>` Technical Decisions block for **that 1 slice** under `PLAN.md §4` | Premature file-level tasks or other slices' steps. **Ends with `/clear`.** |
| `step <slice-id> <step-id>` | Step Dev (Fresh Session per Step) | `/ios-plan-slicing step <slice-id> <step-id>` | Scans code for `<step-id>` only → writes JIT `Files`/`Decisions`/`Tasks` inside the slice's `<details>` → codes `<step-id>` → compacts `DONE` step into 1–3 lines of permanent Technical Decisions | Code or detailed plans for the next step. **Ends with `/clear`.** |
| `update` | Any | "step-02 in review / merged / blocked", "question-04 answered" | Updates affected table rows in `PLAN.md`; compacts merged steps & folds answered questions into `<details>` | — |
| `progress` | Any | `/ios-plan-slicing progress <EPIC>` | Nothing — reads `PLAN.md §4` and verifies against git | — |

---

### Step 0 — Check requirements readiness (`init`)

Check `<work>/plans/<EPIC>/PLAN.md`. Confirm gates passed: every `question-<NN>` in `§2` has an assumption in force, Phase 1 scope is clear, and P0 risks are mitigated. If missing, ask the user or run `/ios-plan-feature`.

### Step 1 — Version the Technical Contract (`init`)

Extract the SMALLEST shared surface every story touches: Swift models (`Codable` / domain structs), service/repository protocols (real + fake), ViewModel state enums & one-shot events, navigation routes/arguments. Encode rules in types (enums with `.unknown` / associated values).
Write `<work>/plans/<EPIC>/CONTRACT.md` from `assets/CONTRACT.template.md` (Swift patterns → `references/mobile-contracts.md`).
- For non-trivial shared state or concurrency (per `ios-design-state` Skip Rule), invoke `/ios-design-state` to populate the Mermaid `stateDiagram-v2` + Transition & Guard Table + Lifecycle Recovery in `CONTRACT.md §3`, then run `python3 <skills-root>/ios-design-state/scripts/validate-statechart.py <work>/plans/<EPIC>/CONTRACT.md` before freezing (otherwise mark `Statechart: SKIPPED (<reason>)`).

### Step 2a — List the slices (`init`)

Slices come from Phase 1 stories in `PLAN.md §3`. Each story (or tight group) becomes one vertical slice (UI → logic → mocked data). 3–7 slices per epic.
Append ONLY the **Slices Overview table** to `PLAN.md §4` with Slice ID (`slice-01`, `slice-02`, ...), ticket, owner, delivers, consumes, mocks, status `NOT PLANNED`.
> 🛑 **Session Boundary (`init` complete):** Stop here. Do NOT plan the steps of individual slices in this session. Instruct the user:
> *"Contract and Slices Overview are ready. Start a **fresh session (`/clear`)** when picking up a slice and run `/ios-plan-slicing plan <slice-id>`."*

### Step 2b — Cut ONE slice into a step outline (`plan <slice-id>`)

Run in a **fresh session** for **one requested slice only** (never all slices at once):
- Read `CONTRACT.md` and grep the PRD strictly for rules/edge cases touching `<slice-id>`.
- Cut `<slice-id>` into a compact 3–5 row step table (`| Step | Scope | Key Acceptance (Observable) | Status | MR / Commit |` — keep this column order, `extract-acceptance.sh` reads column 3 as the AC) plus an empty collapsible `<details><summary>📌 Technical Decisions & Active Step Plan (<slice-id>)</summary></details>` block directly under `PLAN.md §4` (**one step = one MR**, ≤ 300 lines):
  1. **No-UI logic (`step-01`)** — validation, formatters, domain/DTO mappers (unknown backend data → safe state).
  2. **Walking skeleton (`step-02`)** — UI on mock data + `.accessibilityIdentifier(...)` tags, wired to ViewModel, merged **unreachable** behind a flag/router.
  3. **Happy path (`step-03`)** — real API/persistence integration for the success case.
  4. **Errors & edge cases (`step-04`)** — timeout, 4xx, 5xx, offline, retry.
  5. **Polish (`step-05`)** — loading skeletons, analytics, haptics.
- **Anti-Hallucination Rule:** Write only each step's **Scope** and observable **Key Acceptance** in the table. Leave file-level micro-tasks to be discovered just-in-time when the developer starts that specific step's session.
> 🛑 **Session Boundary (`plan` complete):** Stop here. Instruct the developer:
> *"Step table for `<slice-id>` is saved in `PLAN.md §4`. Open a **fresh session (`/clear`)** for each step and run `/ios-plan-slicing step <slice-id> step-01`."*

### Step 3 — Plan detail & build ONE step per fresh session (`step <slice-id> <step-id>`)

Each step follows the **same execution loop as `/ios-flow-task`** (JIT Plan → Scoped Build → Independent Review & Simulator QA → Human Gate → Ship), with **2 key differences**:
1. **Status lives in the Slice (`PLAN.md §4`)**, not in a separate `flow-task.md`.
2. **Testing includes Slice Regression** over all previously completed steps in `<slice-id>`, not just the current step in isolation.

Run in a **dedicated fresh session** for a single step (`<step-id>`):
1. **Phase A — Just-In-Time (JIT) Step Micro-Plan:**
   - Read `CONTRACT.md`, `<step-id>`'s row in `PLAN.md §4`, and all prior steps' **Technical Decisions** inside `<slice-id>`'s `<details>` block (anti-hallucination anchor).
   - Scan the actual codebase *only* for the files relevant to `<step-id>`.
   - Record `<step-id>`'s concise `Files`, `Decisions`, and `Tasks` inside `<slice-id>`'s `<details>` block in `PLAN.md §4`, and mark its table row `IN PROGRESS`.
2. **Phase B — Scoped Implementation & Build Verification:**
   - Scope isolation: code **only** current step `<step-id>`. Reuse existing views/utils first.
   - **Statechart Alignment:** If `CONTRACT.md §3` defines a Statechart, implement the ViewModel's `switch (phase, event)` 1-to-1 against its Transition & Guard Table (explicitly coding `IGNORE` / `DROP` branches) and cover every `Error`/`Guard=false`/`IGNORE`/`DROP` row with a unit test.
   - **Code Hygiene Guardrails (`rules/ios-hygiene.md`):**
     - *Pre-Code (Lean SOLID):* Do not introduce any new protocol, wrapper, or abstraction layer not already frozen in `CONTRACT.md` unless it has 2+ conformers.
     - *During-Code (Why-Only Docs):* Document only non-obvious intent, invariants, and workarounds.
     - *Post-Code (YAGNI Simplify):* Once the step compiles, flatten deep nesting with `guard` clauses and strip debug `print`s/speculative flags before running tests.
   - **Layer-by-Layer Unit Tests:** Write focused unit tests (Swift Testing / XCTest) for each touched layer containing non-trivial logic (Domain/Mapper rules & `.unknown` fallbacks, ViewModel state/concurrency transitions, Network/Repository/Cache error mapping — skip trivial pass-through DI/wiring).
   - Fallback discipline: missing backend field maps to the **safe state** (`.unknown`), never optimistic.
   - Ambiguity mid-step: stop, add a `question-<NN>` to `PLAN.md §2`, do not guess.
   - Deferred work / discovered debt goes directly into `PLAN.md §5 Follow-ups & Phase 2`.
   - **Build, Unit Tests & Lint:** Run feature unit tests, `swiftlint` (if installed), and simulator compile with isolated `-derivedDataPath` (or `python3 .agents/scripts/xcode-build.py ...` inside `.worktrees/`). Fix compile/test failures once; if they fail again, stop and report.
3. **Phase C — Independent Review, Step + Slice Regression QA, Gate & Ship (loops max 3 rounds):**
   - **Independent Code Review (`ios-code-reviewer`):** Spawn the read-only **`ios-code-reviewer`** subagent (`agents/ios-code-reviewer.md`) with `<work>/plans/<EPIC>/CONTRACT.md` (including `§3` Statechart if present), `<step-id>`'s row & `<details>` in `PLAN.md §4`, `<work>/plans/<EPIC>/qc-checklist.md` (if present, for `Unit-Test-Delegated` gaps), and `git diff <base>...HEAD` (never the Coder's reasoning). Runs a 2-pass Holistic-First audit (Flow & Completeness Map + Statechart-to-Code + Layer-by-Layer Unit Test Coverage Gate first, then targeted line drill-down for Concurrency/State Leakage/Silent Failures, blast radius, `project.pbxproj`, and `rules/ios-hygiene.md`; the ~300-line MR size target is advisory, never a blocker).
   - **Independent QC & Slice Regression (`ios-qc-tester`):** For steps with observable UI/simulator ACs (`step-02`+, may run **in parallel** with `ios-code-reviewer` after simulator build), spawn **`ios-qc-tester`** (`agents/ios-qc-tester.md`) with `<step-id>`'s Key Acceptance lines from `PLAN.md §4` and `<work>/.maestro/<EPIC>/<slice-id>/`. **Split Authoring and Slice Regression into 2 separate fresh-context `ios-qc-tester` sessions** whenever both are needed (never run both in one session):
     - *Session A — Current step proof (only if current step ACs lack frozen flows):* deploy the freshly built `.app` to `<udid>` first (`xcrun simctl install <udid> <app_bundle>`), then write/update `<work>/plans/<EPIC>/qc-checklist.md` (with Execution Modes & 3-Tier Fault-Injection Playbook), prove new ACs live via `ios-test-author`, and freeze validated flows under `<work>/.maestro/<EPIC>/<slice-id>/`, then end Session A.
     - *Session B — Slice regression (fresh session when prior steps in `<slice-id>` already have frozen flows, e.g. `step-03`+, or on re-runs):* run `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/.maestro/<EPIC>/<slice-id>/ -m regression --install` so the new step never breaks earlier steps in the slice.
     - *(For pure no-UI `step-01`, unit tests suffice; note simulator QC skipped in MR.)*
   - **Auto-Fix Loop & `PASS_WITH_GAPS` Check:** Resolve all 🔴 Blockers from `ios-code-reviewer` and genuine failures from `ios-qc-tester`, re-run unit tests + failed checks (max 3 rounds). If `ios-qc-tester` returns `PASS_WITH_GAPS`, ensure every `Unit-Test-Delegated` gap is covered by a verified unit test before Gate approval.
   - **Human Gate & Ship:** Present `ios-code-reviewer` verdict (including Flow Map & Layer-by-Layer Test Gate), diff size, unit test results, and `ios-qc-tester` report (current step + slice regression + explicit Coverage Gaps if `PASS_WITH_GAPS`). Once approved, run `ios-ship-mr` Steps 1–3 to generate the commit/MR description.
   - Update `<step-id>`'s row in `PLAN.md §4` (`REVIEWING` with MR link, or `DONE` with verified commit hash).
   - **Step Compaction (Anti-Bloat + Anti-Hallucination):** When `<step-id>` is `DONE`, drop its checked-off boilerplate `Tasks` list inside `<details>` and compact it into **1–3 lines of permanent Technical Decisions** (exact file paths, type/flag names, injection seams, and invariants) so later steps and cross-slice deltas stay grounded without bloating `PLAN.md`.
   - 🛑 **Session Boundary (`step` complete):** Instruct the developer:
     > *"Step `<step-id>` is complete and persisted in `PLAN.md`. Run `/clear` (open a fresh session) before starting the next step."*

### Step 4 — Integrate and track (`update`, `progress`)

- **Mock → Real Integration Verification:** When real dependencies land, swap mock → real at the single DI point, then run `ios-qc-tester` / `suite-runner.py <work>/.maestro/<EPIC>/ -m regression --install` across the affected slices to prove the end-to-end real-data journey before marking the slice/epic `DONE`.
- Status lifecycle: `TODO` → `IN PROGRESS` → `REVIEWING` (MR open) → `DONE` (merged).
- Mark `DONE` in the `PLAN.md §4` table only on merge (with commit hash verified from git tree), and compact that step's `<details>` entry to permanent Technical Decisions.
- When a `question-<NN>` is answered, move it from the `Open Questions` table into the `<details><summary>Resolved Questions (N)</summary>` table in `PLAN.md §2`.

---

## Iron Rules

1. **Lean 2-File Architecture (+ Optional `FIGMA-CACHE.md` & QC `qc-checklist.md`):** All epic plans, stories, questions, compact step tables, and `<details>` Technical Decisions stay in `PLAN.md`. Shared types live in `CONTRACT.md`. Only `ios-qc-tester` may write `<work>/plans/<EPIC>/qc-checklist.md` for independent test execution tracking. Never generate 10+ md files.
2. **The Contract is versioned; enforce its freeze or call it a draft.**
3. **Mocks conform to the Contract, never to a slice's internals.**
4. **Unknowns carry an assumption in force.** No silent assumptions.
5. **Placeholders never lie.** Unknown backend values map to the safe state, never the optimistic one.
6. **One step, one MR, ≤ 300 lines.** Over budget → split the step.
7. **Verify, don't recall.** A `DONE` step names a verified commit hash and keeps 1–3 lines of compacted Technical Decisions.
8. **Zero Happy Path & Cognitive Load Reduction.** Executive Summary first, dense tables, `<details>` folding, no filler prose.

## References

- `USAGE.md` — Example prompts for each mode in Lean Mode.
- `../ios-plan-feature/assets/PLAN.template.md` — Unified feature & execution plan template (shared with `ios-plan-feature`).
- `assets/CONTRACT.template.md` — Shared technical contract template.
- `references/mobile-contracts.md` — Swift MVVM / `@Observable` contract patterns, fake services, mock→real swap.
- `references/execution-rules.md` — Step size, order, Layer-by-Layer testing, and evidence rules.
