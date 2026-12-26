---
name: ios-guard-blast
description: Analyzes PRD/design delta or iOS bug fix blast radius, establishes strict file allowlists, maps downstream Swift consumers, and derives a 3-tier regression test matrix to prevent secondary regressions and scope drift.
version: 2.0.0
tags: [ios, guard-blast, blast-radius, regression-testing, bug-fixing, scope-control]
---

# iOS Guard Blast & Regression Guard

Acts as a defensive guardrail against AI hallucination, unwarranted refactoring, and regression bugs in iOS codebases. Operates in two distinct modes:
- **Mode 1: Spec / Design Delta** — for mid-flight PRD or Figma requirement changes.
- **Mode 2: Bug Fix Blast Radius & Regression Guard** — for `ios-flow-bug` post-diagnosis to isolate impact and guarantee system stability.

*(Note: `<work>` defaults to the repository root, or the external folder defined in `ios-sdlc-workdir.md` when Stealth Mode is active.)*

---

## Mode 1: Spec & Design Delta (Mid-flight Requirements Change)

Used when product requirements (PRD) or Figma designs change during feature development.

1. **Delta Isolation (Diffing):**
   Compare previous vs new specifications (pull exact Figma node tokens in the current session, never eyeball screenshots):
   | Change Item | Previous Spec | New Spec | Type (UI / Logic / Data / Contract) |
   |---|---|---|---|
   | ... | ... | ... | ... |

2. **Complexity Assessment:**
   - **Trivial (Low):** Copy/color/spacing tweaks, single field addition without state side effects.
   - **Moderate (Medium):** State transition updates, modified ViewModel logic within an isolated screen.
   - **Complex (High):** Breaking API contract changes, CoreData/SwiftData/UserDefaults migration, multi-screen navigation overhaul (requires vertical slicing).

3. **Re-sweep Finished Work:**
   For every delta row, grep existing Swift code and completed AC lines. Re-verify each against the new spec. Any expectation that changed is rewritten and flagged `[flow ✎]`. If a delta reverses earlier work, revert the earlier commit rather than layering over it.

4. **Allowlist & Execution Plan:**
   Produce target file list (Allowlist), ordered implementation steps, and explicit constraints.

---

## Mode 2: Bug Fix Blast Radius & Regression Guard (For `ios-flow-bug`)

Used immediately after `ios-test-hunter` produces the `DIAGNOSIS`, before any code is modified. Prevents the #1 cause of secondary defects: **fixing point A and breaking point B**.

### 1. Fix Delta & Change Classification
Classify the proposed fix by its mechanism:
- **Contract / Signature:** Endpoint parameters, `Codable`/DTO mapping, protocol/method signatures, `accessibilityIdentifier` values.
- **State & Lifecycle:** `@Observable` / `@Published` properties, `PassthroughSubject` / async streams, `Task` / `AnyCancellable` ownership, `.shared` singletons, `UserDefaults`, Keychain, `NotificationCenter` posts.
- **Branch / Guard:** Early `guard ... else { return }`, skipped callbacks, reordered lifecycle calls.
- **Data / Mapping:** Calculation, formatter, enum raw-value fallback, date/locale parsing.

### 2. Blast Radius Mapping (The 3 Perimeters — Find Consumers with `rg`/`grep`, Never Memory)

| Perimeter | Scope | Rules / Actions |
|---|---|---|
| **🟢 Direct Impact (Allowlist)** | Files, types, and methods directly modified by the fix (plus `*.xcodeproj/project.pbxproj` only if adding/removing a Swift file). | Becomes the **strict Allowlist**. Any file modified outside this list in Phase 2 fails the scope check. |
| **🟡 Downstream Impact (Consumers)** | Views, ViewControllers, ViewModels, Coordinators, or observers found via `rg "<Symbol>\b"` (including `$property`/`.sink` sites, `Notification.Name`, and `UserDefaults` keys). | Must be analyzed for unintended side effects. Each downstream consumer becomes a candidate for the **Regression Matrix**. |
| **🔴 Explicit Non-Impact (Perimeter)** | Shared base classes, design-system tokens/colors, networking core, and unrelated feature modules verified untouched. | Agent is **strictly prohibited** from refactoring, reformatting, or cleaning up these files. |

### 3. High-Signal 3-Tier Regression Matrix

```markdown
### Regression Matrix for <TICKET>
| Tier | Scenario / Flow | Screen / Component | Test Type | Invariant / Expected Behavior |
|---|---|---|---|---|
| **Tier 1: Repro** | AC-01: Ticket defect steps | Buggy screen | E2E (Maestro on Simulator) | Verifies bug is resolved (fails before, passes after). |
| **Tier 2: Downstream** | AC-02: Primary downstream consumer | Adjacent screen / flow | E2E or ViewModel Unit Test | Verifies dependent feature continues working normally. |
| **Tier 2: Downstream** | AC-03: Shared state / cache sync | Shared service / singleton | Swift Testing / XCTest | Verifies state remains consistent across subscribers. |
| **Tier 3: Invariant** | AC-04: iOS Lifecycle / Trait | Affected feature | E2E / Negative Control | Survives pop/re-push, background kill, iPad size class, dark mode. |
```

Tier 3 iOS probes (select those reachable by the fix):
- Cold launch vs warm resume; background → foreground; deep link / universal link on cold and warm start.
- Pop and push the same view/controller again; modal sheet present/dismiss.
- Logout, account switch, token refresh, offline → online recovery.
- iPad size class / rotation; dark-mode trait switch (especially `CGColor` on `CALayer`).

### 4. Output: `<work>/plans/<TICKET>/regression-plan.md`
1. **Summary of Fix Delta & Classification**
2. **Blast Radius Table** (Direct Allowlist, Downstream Consumers with grep command used, Explicit Non-Impact)
3. **Regression Matrix** (`AC-01` through `AC-n`)
4. **Gate 1 Briefing Lines** (Concise 3–4 bullet summary for human review at Gate 1)

---

## Execution & Verification Discipline

1. **Allowlist Discipline:** `git diff --name-only <base>...HEAD` must match the Direct Impact Allowlist. Any extra file must be justified in one line or reverted.
2. **Diff Budgeting:** Keep changes focused strictly on the fix/delta. No unsolicited cleanups or reformatting.
3. **Verification Checklist:**
   - [ ] Simulator build succeeds with isolated `-derivedDataPath`.
   - [ ] All Tier 1 (Repro) and Tier 2/3 (Downstream Regression) tests pass.
   - [ ] Negative control verified (Tier 1 fails on unfixed code, passes with fix).
   - [ ] Zero regression on untouched shared utilities or adjacent screens.
