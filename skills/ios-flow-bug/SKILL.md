---
name: ios-flow-bug
description: One-command bug workflow for a single iOS Jira bug — Understand → Fix → Prove → Ship (→ Feedback), with the user speaking only at 3 gates. Checks fire on the shape of the fix, and every run ends with a retro that feeds gotcha candidates back into the skills. Chains ios-test-hunter, ios-guard-blast, ios-design-state, ios-test-author, ios-test-runner, and ios-ship-mr under the always-on ios-hygiene rule. Resumable from plans/<TICKET>/flow-bug.md.
when_to_use: Invoke explicitly with /ios-flow-bug <TICKET> (or "/ios-flow-bug resume <TICKET>"). Do NOT auto-trigger.
disable-model-invocation: true
---

# iOS Flow Bug — Understand → Fix → Prove → Ship (→ Feedback)

This skill owns only the **order**, the **gates**, and the **state file**. Every step delegates to an existing `ios-*` skill or subagent; read that skill when you reach it. Project-local rules in `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` apply throughout when present.

*(Note: `<work>` defaults to the repository root, or the external folder defined in `ios-sdlc-workdir.md` when Stealth Mode is active.)*

## State — `<work>/plans/<TICKET>/flow-bug.md`

Create on first run; read first on every resume:

```markdown
# <TICKET> flow bug
Phase: 1|2|3|4|5   Gate passed: 0|1|2|3   Track: fast|full   Branch: <name>   Base: <branch>
reviewed_head_sha: <HEAD-SHA-from-final-ios-code-reviewer>
## Root cause       ← phase 1, ≤6 bullets
## Decision         ← gate 1, the user's words + any PM ruling id
## Fix-shape checks ← phase 1 step 6 (b–e): the checks that fired and their tables
## Statechart delta ← phase 1 step 6f (when check c, d, or e fires on Full track): Before -> After statechart, else `Statechart: SKIPPED (<reason>)`
## Risks            ← phase 1, top 5 only
## Regression plan  ← path to regression-plan.md
## Acceptance       ← simulator lines, one "- " bullet each (AC-n): repro line first, then regression lines
## Open questions   ← phase 1; resolved ones struck through
## Baseline         ← unit test suites run + counts, before the change
## Loop log         ← phases 3 and 5, one line per round: findings kept / dropped (why) / re-test result
```

`/ios-flow-bug resume <TICKET>` continues at the recorded phase. Never redo a passed gate.

## Standard Build & Test Commands

*(Always isolate DerivedData — `ios-guard.py` mechanically blocks `xcodebuild` without `-derivedDataPath`, and enforces `xcode-build.py` inside `.worktrees/`.)*

- **Unit tests (Simulator):**
  ```bash
  SIM=$(xcrun simctl list devices available | grep -m1 -o 'iPhone[^(]*' | sed 's/ *$//')
  python3 .agents/scripts/xcode-build.py test \
    -scheme <Scheme> \
    -destination "platform=iOS Simulator,name=$SIM" \
    -derivedDataPath /tmp/ios-sdlc-derived-data \
    -only-testing:<TestTarget>/<TestSuite>
  ```
  *(Add `-workspace <App>.xcworkspace` or `-project <App>.xcodeproj` per repo layout, or use the project's test script from `CLAUDE.md` if defined.)*
- **Simulator app build (for `suite-runner.py --install`):**
  ```bash
  python3 .agents/scripts/xcode-build.py build \
    -scheme <Scheme> \
    -destination "platform=iOS Simulator,name=$SIM" \
    -derivedDataPath /tmp/ios-sdlc-derived-data
  ```

---

## Phase 1 — Understand (Read-Only, Zero Code Changes)

1. **Ticket:** Read the ticket/bug report (read-only). Infer `<TICKET>` from the branch name if omitted.
2. **Root cause:** Invoke `ios-test-hunter` with the ticket text and suspected area. Keep its `DIAGNOSIS` (including `Files this fix touches`). On `NEEDS-INFO`, carry questions to Gate 1 (at most 2 rounds; never fix blind).
3. **Reproduce on Simulator (`ios-qc-tester` Clean-Context Subagent when not inside an `ios-flow-queue` worker; inline fallback otherwise):**
   a. Write the repro line as the first bullet of **Acceptance** in `<work>/plans/<TICKET>/flow-bug.md` (ticket steps → **expected** result).
   b. **Multiple entry points check:** If a screen has multiple entry points, list them from `DIAGNOSIS` call-sites and reproduce via the exact entry point shown in the ticket.
   c. **Prove & Freeze Repro Flow (`ios-qc-tester`):** Delegate to **`ios-qc-tester`** (`agents/ios-qc-tester.md`; strict write scope `<work>/plans/<TICKET>/qc-checklist.md` + `<work>/.maestro/**`; pass only ticket ID, repro AC bullet, and `<work>/.maestro/<TICKET>/`) to record the repro TC, prove it live via `ios-test-author` (Maestro MCP `inspect_screen` + batched `run`), freeze `ac-01-repro.yaml`, and validate with `validate-flow.py`. The flow asserts the **expected** behavior, so it fails today (reproduced) and passes after the fix.
   d. *(Optional re-check if flow already existed)*: `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/plans/<TICKET>/flow-bug.md -m repro` (block-waits for external Terminal summary — never poll `progress.log`).
   e. Record reproduced / not reproduced under **Root cause**.
4. **Pick the track:**
   - **Fast:** Fix ≤ 5 lines, single file, no business-flow change (wrong constant, simple guard, or 1-field mapping). Skip step 5; regression plan = repro line + 1 adjacent flow.
   - **Full:** Anything else.
5. **Blast radius + regression (Full only):** Invoke `ios-guard-blast` Mode 2 → write `<work>/plans/<TICKET>/regression-plan.md` (Direct Allowlist, Downstream Consumers, Explicit Non-Impact + 3-Tier Regression Matrix) and append regression lines to **Acceptance**.
6. **Fix-shape checks & Statechart Delta:**
   a. *Always:* For each step in the fix path ask: "what if this fails / is nil / is duplicated / races / is retried?"
   b. *Bypass:* If the fix short-circuits, reorders, or skips an existing path, read the old path and verify every side effect (analytics, state reset, cleanup): done elsewhere (where) / not needed (why) / must be kept.
   c. *New or changed state:* Name its owner and fill one lifecycle row per state:
      - `View / UIViewController` → first push, push again, pop, modal dismiss, trait/rotation change
      - `ViewModel / Actor` → task cancellation, navigation pop, background kill
      - `Singleton / Cache` → new login in live process, logout, account switch
      - `UserDefaults / Keychain / CoreData` → logout, app update, reinstall
      - `Server / Session` → token refresh, offline
   d. *Timing:* If the fix depends on ordering, `Task` concurrency, `DispatchQueue.asyncAfter`, Combine `debounce`, or callbacks, list the interleavings it must survive; each becomes a unit or simulator test line.
   e. *Global Stream & Multi-Emission:* If the fix adds a new subscriber/observer to a shared/global stream (Combine `CurrentValueSubject`/`PassthroughSubject`/`@Published`, `AsyncStream`, `NotificationCenter`, `@Observable` singleton, or shared callback), fill all 3 items before writing code:
      1. **All Publishers (Write-Before-Emit Ordering):** list every publisher and verify dependent stores/state/singletons are written *before* `send`/`post`/`yield`/`notify`.
      2. **All Sibling Subscribers (Cascading Emission):** list other active subscribers on the same stream/notification and check if any background listener triggers a cascading Event 2 after Event 1.
      3. **Combinatorial Input Matrix:** when the flow has ≥2 independent dimensions (e.g., 2×2 `Option A / Skip A` × `Option B / Skip B`), list both the ticket cell and adjacent cells for the test table.
   f. *Statechart Delta (when `c`, `d`, or `e` fires on Full track):* Invoke `ios-design-state` Mode 2 (`--delta`) to render `### Before (Buggy)` vs `### After (Fixed)` (`stateDiagram-v2` + Transition Table) under `## Statechart delta`, then validate with `python3 <skills-root>/ios-design-state/scripts/validate-statechart.py <work>/plans/<TICKET>/flow-bug.md`.
   Then list only open questions that code and PRD cannot answer.

### 🚦 Gate 1 — Direction

Show: repro result, root cause (≤ 6 bullets), track & why, **Blast Radius (Allowlist + Downstream consumers)**, **Regression Matrix**, **Fix-shape checks** tables, **Statechart Delta** (if generated), top risks, and open questions. Record user answer under **Decision**. Stop here until answered.

---

## Phase 2 — Fix

1. **Branch:** `bugfix/<TICKET>-<slug>` (or repo convention) from base branch. If already inside a pre-provisioned `.worktrees/<TICKET>` whose branch lacks `-<slug>` or uses a generic prefix, rename it in place (`git branch -m bugfix/<TICKET>-<slug>`). Dirty tree → ask first.
2. **Baseline:** Run the feature's unit tests on clean HEAD and record suites + counts under **Baseline**.
3. **Implement Decision:** Follow `rules/ios-hygiene.md` ("Why"-only comments, verified claims) and project `CLAUDE.md` if present.
4. **YAGNI & Simplify (`rules/ios-hygiene.md` §3):** Flatten with `guard`, remove debug `print`s, eliminate force unwraps (`!`/`as!`), and strip speculative abstractions or test-only `public` visibility.
5. **Scope check:** `git diff --name-only` against Direct Impact Allowlist (`regression-plan.md`). Any extra file must be justified in one line or reverted.
6. **Layer-by-Layer Unit Tests & Compile:** Cover every touched logic-bearing layer (Domain/Mapper, ViewModel/State, Network/Cache — skipping pure pass-through DI/wiring):
   - **Opposite Branch & Combinatorial Matrix:** Whenever a shared guard/branch is modified, include at least 1 unit test for the **nearest opposite branch** (and adjacent cells from the Combinatorial Input Matrix if ≥2 dimensions exist).
   - **Multi-Event Sequence (≥2 Events):** For any async / reactive stream flow, include at least 1 unit test simulating **≥2 consecutive events** (e.g., Event 1 session/state change → Event 2 background data update → view re-entry), not just isolated single-intent tests.
   - *(Testing Pyramid Boundary: keep full combinatorial & multi-event matrices in fast Unit Tests; keep simulator E2E tightly scoped to Repro + 1–2 adjacent flows.)*
   Run feature unit tests + `swiftlint` (if installed). Build or compile failure → fix once; if it fails again, stop and report. (Exit `75` / `[BUILD_SLOT_BUSY]` from `xcode-build.py` means another worktree is building — retry without editing code.)

---

## Phase 3 — Prove (Loops on Its Own, Max 3 Rounds)

1. **Simulator Verification (`ios-qc-tester`, may run in parallel with `ios-code-reviewer` after simulator build):**
   a. Ensure regression lines are in **Acceptance**.
   b. Build the simulator `.app`, then delegate to **`ios-qc-tester`** (`agents/ios-qc-tester.md`, **Bugfix-Scoped QC** mode; prefer a fast/lightweight model tier if the host runtime supports selecting one, e.g. `flash` on Antigravity/Gemini or `sonnet` on Claude Code, instead of a heavy reasoning model; writes only `<work>/plans/<TICKET>/qc-checklist.md` + `<work>/.maestro/**` — never edits Swift source code; returns a ≤ 20-line QC Report + `debug/digest_*.md` / `issues/NN-*.md` paths). **Split Authoring and Regression into 2 separate fresh-context `ios-qc-tester` sessions** whenever both are needed (never run both in one session):
      - **Session A — Authoring (only if new regression ACs lack frozen flows):** deploy the freshly built `.app` to the target simulator `<udid>` first (`xcrun simctl install <udid> <app_bundle>`) so live MCP proving runs against the fixed build rather than the stale Phase 1 build; then pass only ticket ID, the missing Acceptance bullets (Repro + 1–2 adjacent flows from `regression-plan.md`), `<udid>`, and `<work>/.maestro/<TICKET>/` → prove live via `ios-test-author` (Maestro MCP → freeze standalone `.yaml` + `validate-flow.py`), then end Session A.
      - **Session B — Frozen Suite Execution (fresh session):** pass only ticket ID, `<work>/plans/<TICKET>/regression-plan.md`, `<work>/.maestro/<TICKET>/`, and `--install` → run `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/plans/<TICKET>/flow-bug.md -m regression --install` (leases an idle simulator, block-waits for Terminal summary — never poll `progress.log`; on failure read `debug/digest_<ac>_<ts>.md` in 1 call; stop immediately on `DATA_MISMATCH` if ≥2 old flows fail on hardcoded IDs, or fix up to 2 selector/overlay issues before returning genuine app failures).
   c. `AC-01` (repro) and all regression flows must pass. If `ios-qc-tester` returns `PASS_WITH_GAPS` (e.g., offline/race TC tagged `Unit-Test-Delegated`), verify the delegated contract has a passing unit test with negative control and surface the explicit gap at Gate 2.
   d. **Negative control:** Each new-behavior test/flow runs once on unfixed code (revert fix locally and restore right after — verify `git diff`). It must fail at its assertion, not at its setup.
2. **Review (3 parts):**
   a. `ios-ship-mr` Step 1–2 (scope/diff audit + quality gate).
   b. **Independent (`ios-code-reviewer`)** (Full track or any fired fix-shape check): Spawn **`ios-code-reviewer`** (`agents/ios-code-reviewer.md`, read-only) with **only objective inputs**: `git diff <base>...HEAD`, the ticket's **Expected Result / Acceptance Criteria**, Allowlist (`regression-plan.md`), Fix-shape tables, `<work>/plans/<TICKET>/qc-checklist.md` (if present, to verify `Unit-Test-Delegated` gaps), and **Statechart Delta** (if generated).
      - **Anti-Anchoring (Mandatory):** Do **NOT** pass the `<work>/plans/<TICKET>/flow-bug.md` file path (it contains `## Root cause` and `## Decision`); paste/extract only the objective sections above.
      - **No Leading Prompts:** Do **NOT** add a subjective checklist such as *"Specifically check: X, Y, Z"* to the reviewer prompt — let the reviewer discover blind spots independently.
   c. **Claim check:** Every comment and commit claim cites a line read in this session.
3. Evaluate each finding (*who needs this / what breaks without it?* vs *risk of changing?*), fix kept findings (all 🔴 Blockers and genuine QC failures), re-run Phase 2 steps 5–6, and append one line to **Loop log**.
4. **Post-Review SHA Lock & Mechanical Proof (`prove.py` when `agentic-sdlc-core` is installed):**
   - Record `reviewed_head_sha: <git rev-parse HEAD>` in `<work>/plans/<TICKET>/flow-bug.md` immediately after the clean `ios-code-reviewer` pass. Any subsequent 1-line edit invalidates the SHA and requires re-running `ios-code-reviewer`.
   - When `agentic-sdlc-core` is present, run `python3 <core>/scripts/prove.py <TICKET> --stack ios` to mechanically verify `Root cause`, `Baseline`, `Negative control`, `Allowlist` scope, 3-Tier Maturity (`LEVEL_1_CODE_WRITTEN` / `LEVEL_2_AUTOMATED_TESTS_PASSED` / `LEVEL_3_PHYSICAL_DEVICE_VERIFIED`), `voice` simulation metrics tables, and `.xcresult`/`.ips`/PII hygiene before shipping.
   - *(Overnight Low-Risk Fast-Track)*: During `after-hours` runs on low-risk pure-logic bugs (`Track: fast`), passing unit tests + negative control satisfies automated verification without forcing full simulator E2E, provided physical-device status is explicitly disclosed.

### 🚦 Gate 2 — Approvals

Present together: `ios-code-reviewer` Verdict, `Flow & Completeness Map` & `Layer-by-Layer Test Gate`, unit test results (plus any waiver), `ios-qc-tester` QC Report (`PASS` / `PASS_WITH_GAPS` with explicit `Coverage Gaps`, `qc-checklist.md` + negative control), carried findings, and any outward action needed.

---

## Phase 4 — Ship

1. Commit (conventional message, stage only this fix's files).
2. MR description via `ios-ship-mr` Step 3 with verified test evidence.
3. Update state file (`Phase: 4, Gate passed: 2`).
4. **Retro:** Record generalized post-Gate-1 misses in `<work>/.agents/gotcha-candidates.md`.

### 🚦 Gate 3 — Hand-off

Print the push / PR / MR creation command and MR body. The user pushes.

---

## Phase 5 — Review Feedback

1. Verify each reviewer comment against live code; log valid / invalid (why) in **Loop log**.
2. Fix valid items, add negative-control test, re-run affected flows, create a new commit (no amend), update MR Test Plan, and run retro.

## Hard Rules

- Every simulator action follows the 2-tier pipeline: new ACs proved live & frozen via `ios-test-author` (Maestro MCP → `.yaml` + `validate-flow.py`); existing flows executed via `suite-runner.py` (never raw `maestro test`).
- Compile green ≠ behavior or visual proof.
- Never write to Jira, never push, never type plaintext credentials or create accounts.
- Code comments never cite `plans/` or Figma node IDs.
