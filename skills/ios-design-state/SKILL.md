---
name: ios-design-state
description: Designs and validates Harel Statecharts (Mermaid stateDiagram-v2 + Transition & Guard Table) for non-trivial iOS ViewModel and domain state logic so developers can review behavior at a glance and agents avoid double-submits, stale callbacks, dead-ends, and impossible flag combinations. Supports Forward Design, Bug Delta (Before -> After), and Legacy Reverse-Engineering, backed by validate-statechart.py.
version: 1.0.0
---

# iOS Design State — Lean Statechart Modeling & Validation

Use this skill to model **dynamic state behavior** before writing Swift ViewModel / state-machine code, or to reverse-engineer and audit complex existing state logic.

Instead of scattering transition rules across prose or discovering race conditions during QA, `/ios-design-state` produces a **Dual Representation**:
1. **Mermaid `stateDiagram-v2` (≤ 12 states):** Visual topology (nested states, parallel regions, happy & error loops) for human review at Gate 1 and in MRs.
2. **Transition & Guard Table + Lifecycle Recovery:** Deterministic matrix specifying every `(State, Event, Guard) -> Next State | Effect`, including **`IGNORE`** (double-tap protection) and **`DROP`** (stale async callback protection).

---

## When to Use vs. When to Skip (Anti-Overmanagement Rule)

Do **not** draw a Statechart for trivial screens. Apply this gate first:

### Skip (`Statechart: SKIPPED (<reason>)`) when ALL apply:
- Purely static UI / read-only display or trivial 1-shot load (`Idle -> Loading -> Content | Error`) with no retry/cancel/concurrency rules.
- `ios-flow-bug` Fast track (≤ 5 changed lines, single file, no business-flow change).

### Require Statechart when ANY apply:
1. **≥ 4 concrete states**, or uses **nested (composite)** / **parallel (orthogonal)** states.
2. **Async concurrency or timing:** debounce search, polling, countdown/OTP timer, upload/cancel, double-submit risk, multi-step wizard, `Task.sleep`, Combine `debounce`, or `DispatchQueue.asyncAfter`.
3. **Lifecycle / persistence invariant:** state must survive background app kill, background → foreground resume, pop-and-push-again, or logout / account switch.
4. **Bug fix with state/timing risk:** `ios-flow-bug` triggers Fix-shape check `c` (*New or changed state*) or `d` (*Timing*).

---

## 3 Operating Modes

| Mode | Trigger / Caller | Input | Output Target |
|---|---|---|---|
| **1. Forward Design** | `/ios-design-state <PLAN.md \| brief>`, `ios-plan-slicing init`, `ios-flow-task` Phase 1 | PRD / `PLAN.md` / `flow-task.md` | `CONTRACT.md §3` (epic) or `<work>/plans/<TICKET>/flow-task.md` |
| **2. Bug Delta** | `/ios-design-state --delta <flow-bug.md>`, `ios-flow-bug` Phase 1 Step 6e | `ios-test-hunter` DIAGNOSIS + target code | `<work>/plans/<TICKET>/flow-bug.md` (`Before -> After` delta) |
| **3. Reverse-Engineer** | `/ios-design-state <PathToViewModel.swift>` | Existing Swift `ViewModel` / `Manager` / `Actor` | Chat review report (flagging dead-ends & race bugs) |

---

## Execution Workflow

### Step 1 — Check Skip Rule & Identify State Boundaries
1. Read the source spec (`PLAN.md`, `flow-task.md`, `DIAGNOSIS`) or target Swift file (read-only).
2. Evaluate the **When to Use vs. When to Skip** rule above.
   - If skipped: write `Statechart: SKIPPED (<1-line reason>)` and stop.
3. List all finite states (prefer ≤ 12; group sub-states inside composite `state Parent { ... }` blocks, or split orthogonal regions using `--`).

### Step 2 — Author Dual Representation (from `assets/STATECHART.template.md`)
Follow `references/statechart-patterns.md` for standard Swift ViewModel patterns:

1. **Mermaid `stateDiagram-v2`:**
   - Must start with `[*] --> <InitialState>`.
   - Terminal states must transition to `[*]`, or non-terminal states must have valid exit/retry paths (no dead-ends).
   - Keep labels concise (`Event [Guard]`). Never put `IGNORE` or `DROP` boxes inside Mermaid — those belong in the Transition Table.
2. **Transition & Guard Table:**
   ```markdown
   | State | Event / Intent | Guard | Next State | Effect / Event |
   |---|---|---|---|---|
   | `Editing` | `Submit` | `isValid` | `Submitting` | `submitOrder()` |
   | `Submitting` | `Submit` | `—` | `IGNORE` | `—` |
   | `Cancelled` | `ApiSuccess` | `—` | `DROP` | `—` |
   ```
   - **`IGNORE`**: Stay in current `State` and absorb duplicate user action (e.g., double-tap while `Submitting`, or concurrent `401` joining an active single-flight refresh `Task`).
   - **`DROP`**: Discard stale async callback arriving after leaving the expected state or after a monotonic `epoch`/`requestId` advances (e.g., `ApiSuccess` resuming after `Cancel`/`Logout` across an `actor` suspension point, preventing zombie state resurrection — see TLA+-verified Pattern 5 in `references/statechart-patterns.md`).
   - **`*` / `ANY`**: Global transition valid from any non-terminal state (e.g., `SessionExpired -> LoggedOut`).
3. **Lifecycle Recovery (1–2 lines):**
   - Explicitly state what happens on **App kill in background**, **Background → Foreground**, and **Pop & Push again** (e.g., `App kill in [Editing] restores persisted draft from storage; in [Submitting] resets to [Editing] without auto-resubmitting`).
4. **Mode 2 (`--delta`) Addendum:**
   - Put the buggy snapshot under `### Before (Buggy)` (or tag with `%% statechart-ignore` / `<!-- statechart-ignore -->`) and the target state machine under `### After (Fixed)`.

### Step 3 — Mechanical Validation (0 Tokens)
Before presenting at Gate 1 or freezing `CONTRACT.md`, **always** run:

```bash
python3 <skills-root>/ios-design-state/scripts/validate-statechart.py <path-to-markdown-file>
```
*(Resolve `<skills-root>` from `.agents/skills`, `.claude/skills`, or `skills`.)*

### Step 4 — Map Statechart to Swift ViewModel & Unit Tests
1. **Encode states in types:** Model finite states as an `enum Phase` (with associated values for request IDs / error payloads) published via `@Observable` or `@Published private(set)` — eliminating impossible `isLoading && error != nil` flag combinations.
2. **1-to-1 `switch (phase, event)` dispatch:** Match `(phase, event)` directly against the Transition Table. Explicitly code `IGNORE` / `DROP` branches as no-op returns, guarding async callbacks with a request `UUID` / attempt stamp or structured `Task` cancellation.
3. **1-to-1 Test Coverage:** Every row in the Transition Table with `Guard=false`, `Error`/`Timeout`, `IGNORE`, or `DROP` **must** have a corresponding Swift Testing / XCTest unit test (using suspended continuations or unsent subjects to prove race ordering).

---

## Iron Rules
1. **Skip trivial CRUD:** Never force a Statechart on static screens or simple 1-shot loads.
2. **Mermaid for humans, Table for machines:** Keep Mermaid ≤ 12 states; put `IGNORE`, `DROP`, and detailed effects in the Transition Table.
3. **Zero Drift:** Every state in the Transition Table must exist in Mermaid, and every leaf state in Mermaid must appear in the Transition Table.
4. **Validate before Gate 1:** Never freeze `CONTRACT.md` or present Gate 1 while `validate-statechart.py` exits 1.
5. **No speculative transitions:** Every transition and guard must trace back to the PRD, `PLAN.md`, or verified Swift code.
