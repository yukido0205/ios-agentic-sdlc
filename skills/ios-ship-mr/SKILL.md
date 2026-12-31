---
name: ios-ship-mr
description: 3-step Merge Request / Pull Request review, verification gate, and description author for iOS teams. Steps 1–2 audit the diff, pbxproj cleanliness, Statechart alignment, test coverage, and claims; Step 3 generates conventional commit messages and structured MR/PR bodies with Simulator & unit test evidence.
version: 1.3.0
tags: [ios, git, merge-request, pull-request, conventional-commits, code-review]
---

# iOS Ship MR — 3-Step Review & Description Workflow

Use this skill to audit Swift/iOS code changes and produce professional, review-ready Merge Requests / Pull Requests (GitLab / GitHub).

---

## Step 1: Scope, Hygiene & Alignment Audit (Review)

Before writing any MR/PR description, audit the change:
1. **Diff Size & Budget:**
   - Run `git diff --stat <target-branch>...HEAD -- . ':!*.xcassets/*' ':!*.strings' ':!*.xcstrings' ':!*.pbxproj' ':!*Tests/*'` (target: ≤ 300 lines of production Swift code).
   - Tests never count toward the budget and are never dropped to fit. Propose a split if unrelated concerns were bundled.
2. **Scope & `project.pbxproj` Discipline:**
   - Verify every modified file directly corresponds to the planned fix or feature.
   - If `*.xcodeproj/project.pbxproj` changed, read its diff and confirm only files belonging to this MR were added/removed (no unrelated or duplicated GUIDs, no accidental scheme/signing drift).
3. **Staged Diff == Commit Message:**
   - Read `git diff --cached` (or `git diff`) before writing the message; every claim in the commit/MR summary must match the actual diff.
4. **Claim Check:**
   - Audit every claim in code comments or commit messages (*"X is initialized by Y"*, *"Z never runs here"*, *"matches Android"*). Every claim must cite concrete code inspected in this session — otherwise fix or remove it.
5. **Statechart Alignment Check (Anti-Drift):**
   - When `CONTRACT.md §3`, `plans/<TICKET>/flow-task.md`, or `plans/<TICKET>/flow-bug.md` defines a Statechart, verify the ViewModel / state-machine code matches every Transition Table row (including `IGNORE` / `DROP` guards). If implementation evolved a transition intentionally, update the Statechart and re-run `python3 <skills-root>/ios-design-state/scripts/validate-statechart.py <file>` before shipping.

---

## Step 2: Quality Gate (Verification)

Check the following before approving readiness to ship (any item not run must be explicitly marked *"not run + reason"*, never implied green):
- [ ] **Simulator Build:** Compiles cleanly with isolated `-derivedDataPath` (`xcode-build.py` or project build script). *Compile green ≠ visual or behavior proof.*
- [ ] **Linter / Formatting:** Run `swiftlint lint --quiet <changed .swift files>` (or `swift-format`) if installed in the environment; zero new violations.
- [ ] **Layer-by-Layer Unit Tests:** Relevant unit tests pass across every touched logic-bearing layer (including async race tests holding one continuation/publisher back when concurrent writers exist, plus any `Unit-Test-Delegated` QC gaps).
- [ ] **Simulator / Maestro E2E:** `AC-01` (repro) and regression flows pass via `suite-runner.py`, or explicitly documented if skipped.
- [ ] **Negative Control (Bug fixes & safety guards):** The test or flow fails on unfixed code and passes with the fix.
- [ ] **Mechanical Proof & Hygiene (`prove.py` when `agentic-sdlc-core` is active):** `reviewed_head_sha` matches `git rev-parse HEAD` (zero post-review edits), 3-Tier Maturity level is stated accurately (never claim "Done" before `LEVEL_3_PHYSICAL_DEVICE_VERIFIED`), `voice` changes include a Before/After metrics table using *"simulation runs"* terminology, and attachments NEVER upload `.xcresult`, `.ips`, or PII/emails/tokens.
- [ ] **Accessibility & Visual Check (UI changes):** Interactive controls expose semantic `.accessibilityIdentifier(...)` tags; rendered UI verified against Figma specs (`device.py check` in `pt` where applicable).

---

## Step 3: Author Commit Message & MR / PR Description (Ship)

*(If the repository provides its own PR/MR template such as `.github/pull_request_template.md` or `docs/merge-request-template.md`, use that template while ensuring the Testing Evidence and Blast Radius sections below are included.)*

### 1. Commit Message (Conventional Commits)
```text
<type>(<scope>): <short imperative description> (PROJ-123)

[Optional body explaining context, root cause, and architectural decision]
```
* **Types:** `feat`, `fix`, `refactor`, `test`, `chore`.
* **Length:** Subject line ≤ 72 characters. Stage only files belonging to this change.

### 2. Merge Request / Pull Request Body Template

```markdown
## Summary
Brief 2–3 sentence overview of what changed, why, and the root cause (for bug fixes).

## Ticket
- Closes [PROJ-123](https://jira.example.com/browse/PROJ-123)

## Changes & Technical Notes
- Concise bullet points of technical modifications and key invariants:
  - Added `...`
  - Guarded stale async callback / double-submit in `...`

## Testing Evidence
- [x] **Unit Tests (Layer-by-Layer):** `<X> passing` (`<TestSuite>`)
- [x] **Negative Control (if bugfix/guard):** Fails without fix at `<assertion>`, passes with fix
- [x] **iOS Simulator / Maestro E2E:**
  - Repro / Feature Flows (`ac-01-....yaml`): **PASS** on `<iPhone Simulator, iOS XX>`
  - Regression Flows: **PASS** (`<folder>/`)
- [ ] **Not Verified / Remaining Gaps:**
  - `<e.g. real push notification / physical camera / Unit-Test-Delegated HTTP 503 covered in unit test>`

## Blast Radius & Risks
- **Impacted Areas:** `<screens, ViewModels, or services>`
- **Verified Untouched:** `<downstream consumers & shared components>`

<!-- Optional: If /ios-design-state generated a Statechart, replace this comment with the validated ```mermaid stateDiagram-v2 ... ``` block -->
```

### Hand-off
Print the push command (`git push -u origin <branch>`, plus `gh pr create` or GitLab `-o merge_request.create` as applicable) and let the user push.
