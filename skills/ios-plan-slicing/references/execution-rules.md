# Execution Rules — Steps, Tests, Status, Evidence

How a slice turns into merged code, and how progress is proven. Each rule
carries its reason; drop the reason and it becomes ritual.

## Granularity

- 3–7 slices per epic, 3–5 steps per slice. More steps than that usually means
  the slice is really two — split it rather than stretching the list.

## What a step is

- **One step = one MR.** Estimate in days (0.5–4), but *size* in diff:
  - Target **150–250 changed lines**; **hard limit 300** — over it, split.
  - **~3–5 files (soft target)** — Service + Model + ViewModel + View/Controller
    may touch 6–7 small files; never cram multiple types into one file just to lower the file count.
  - Resource and project files are ignored in both counts (`.xcassets`, `.strings`, `.xcstrings`, `project.pbxproj`).
- Each step has its own **Tasks** and **Acceptance** written as observable
  behaviour a reviewer or tester can check.
- **Acceptance about stored data is checked after reopening** — act, leave the
  screen (or restart the app), come back, observe. A screen that closes cleanly
  says nothing about what it wrote.
- **Shared data gets one line per entry point.** When two screens reach the same
  write with different inputs (the whole list vs only the new items), each
  entry is its own line — that is where one caller's assumption breaks another.
- **A screen that holds input or picked state gets three lifecycle lines**, each
  checked on simulator or unit test: background kill (Home → `xcrun simctl terminate <udid> <bundle-id>` →
  relaunch), size/trait change (rotate, iPad split view, dark mode),
  and offline / network error. A line that cannot apply is written
  `n/a — <reason>`, never dropped.

## Order of steps inside a slice

1. **No UI first** — validation, clocks, formatters, DTO mappers. Things that fail silently
   get tested before a screen exists to hide them.
2. **Walking skeleton** — UI on mock data + `.accessibilityIdentifier(...)` tags, wired to the real logic from step 1,
   events fire. **Merged unreachable** behind the router/flag that hides the new
   screen — mock data never reaches a user.
3. **Happy path** — the real API/persistence for the success case only.
4. **Errors and edge cases** — timeout, 4xx, 5xx, carried from API up to UI.
5. **Polish** — loading skeletons, analytics, local cache, haptics.

**Every intermediate step must be shippable as merged.** Steps 2–3 fall back to
the *safe* state, never the optimistic one.

## Discipline while building

- **Scope isolation** — code only the current step; pre-built logic for the
  next step lands untested under the wrong MR.
- **Reuse before you add** — existing components and utilities first; no new
  helper/view type that duplicates one.
- **Ambiguity → stop.** Unspecified logic becomes a new `question-<NN>` in
  `PLAN.md §2 (Questions)`; the plan gives it an assumption in force; the step
  continues on that assumption. Never guess silently.
- **A screen being replaced is read-only.** Only the cutover MR touches it, and
  that MR deletes it.
- **Branches are purely additive** — avoid unrelated shared config edits.
- **Run it on a simulator before calling a UI step done.** Safe-area insets, dynamic type,
  dark mode, and wrapping labels are invisible to green unit tests.
- **A wrong value on screen is fixed where the value is made, not where QA saw
  it.** Grep every reader of that field and fix each one or route it to `PLAN.md §5 (Follow-ups & Phase 2)`.
- **One bug, one MR.** Put tickets in one MR only when they share a root cause or
  the same lines, and the 300-line limit still applies.
- **Never invent a constant** (threshold, latency, cap) without a real source.
- **Check the budget before handing over:**
  `git diff --stat <target> -- . ':!*.xcassets/*' ':!*.strings' ':!*.xcstrings' ':!*.pbxproj' ':!*Tests/*'`.
- If the plans folder is gitignored or external (`<work>`), **code comments must not cite it** — state
  the reason itself.

## Tests per step (Layer-by-Layer Unit Test Coverage Gate)

- **Cover every touched layer with non-trivial logic** (Domain/Mapper rules & `.unknown`
  fallbacks, ViewModel state/concurrency transitions, Network/Repository/Cache error mapping,
  UI formatters/helpers) so each layer's invariants are verified directly — including error,
  `IGNORE`/`DROP` guard, and edge paths, not just the happy path.
- **Do not test (exempt)**: plain `Codable` structs with no custom rules; pure DI
  registrations/wiring; pass-through wrappers with no branching; plain field-copy mappers.
- **Do test** a mapper or custom `init(from: Decoder)` that encodes a rule — unknown → safe state,
  enum fallbacks, derived states.
- Inline mock data over ~15 lines goes into a shared test fixture.

## Step status

```
TODO → IN PROGRESS → REVIEWING (MR open) → DONE (merged)
                         │
                  external blocker
                         ▼
                      BLOCKED  →  dependent steps: ON HOLD
```

- **Before `REVIEWING`, route every "Not this step's" line** to a `PLAN.md §5 (Follow-ups & Phase 2)` row
  or a named step in the owning slice.
- **Code done + tests green + MR open** → `PLAN.md §4`: mark row `REVIEWING` + MR link.
- **Merged** → `PLAN.md §4`: mark `DONE` + verified commit hash, and compact tasks into permanent Technical Decisions.
- **Blocked** (no API, no design) → `PLAN.md §4`: `BLOCKED` + reason + who unblocks; question into `PLAN.md §2`; dependent steps `ON HOLD`.

## Evidence

- **Every ✅ names its commit**, verified with `git merge-base --is-ancestor`,
  never from memory.
- **Built ≠ merged** — `REVIEWING` vs `DONE`.
- **Abandoned work is VOID with a reason**, never ticked.
- **Progress reports start from `PLAN.md §4` but verify its ✅s against
  the tree.**

## Maintaining the plans

- **Never rewrite a finished plan.** A contradicting ruling gets a *superseded*
  banner and a pointer; the original reasoning stays as the record.
- **New scope gets a new plan folder**, not an edit to a closed slice.
- **Deferred work has one home:** `PLAN.md §5 Follow-ups & Phase 2`.
- **When an answer arrives, reconcile dependent records** in `PLAN.md §2` and `CONTRACT.md`, and fold the resolved question into `<details><summary>Resolved Questions (N)</summary>`.
- **Control length inside `PLAN.md` instead of splitting slices:** Keep all slices in `PLAN.md §4` as 1-row-per-step tables, fold active step details inside `<details>`, and **compact `DONE` steps** to 1–3 lines of permanent Technical Decisions. Offload raw Figma node dumps to optional `FIGMA-CACHE.md` and keep Slack snippets chat-only.

## Plan folder layout (Lean 2-File Architecture + Optional Cache)

```
<work>/plans/<EPIC>/
  PLAN.md        ← Single source of truth: Scope/Screen Map, Questions, Stories, Compact Step Tables & <details> Technical Decisions, Phase 2
  CONTRACT.md    ← Shared Swift types, protocols, Statechart & ViewModel outputs (if shared across slices)
  FIGMA-CACHE.md ← Optional machine-read cache for raw Figma node trees, tokens & copy (large Figma only)
```

**Anti-Overmanagement:** Eliminate `TASK-BREAKDOWN.md`, `PRD-TRACE.md`, `REGRESSION.md`, `TICKETS.md`, `use-cases.md`, and individual `slices/*.md` files. Keep cross-slice delta checks to a single read (`PLAN.md` + `CONTRACT.md`).
