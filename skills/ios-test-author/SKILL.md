---
name: ios-test-author
description: "Prove acceptance criteria live on an iOS Simulator first via Maestro MCP (inspect_screen + run), then freeze passing YAML flows to disk for flat-cost repeatable regression. Enforces semantic domain directories (e.g., 01-order-list/), strict naming (ac-01-slug.yaml), standalone preconditions, accessibilityIdentifier/text selectors over coordinates, and project overlay registration (.maestro/_shared/popups.json). Use when testing ACs for the first time, creating new Maestro flows, or when ios-test-runner reports missing flows."
argument-hint: "<step-file | <TICKET> | PRD/plan path> [--domain <folder-name>]"
allowed-tools:
  - Read
  - Edit
  - Write
  - Grep
  - Glob
  - Bash(python3 *ios-test-author/scripts/*)
  - Bash(python3 *ios-test-runner/scripts/*)
  - Bash(*ios-test-author/scripts/*)
  - Bash(xcrun simctl *)
  - Bash(git status --short *)
  - mcp__maestro__list_devices
  - mcp__maestro__inspect_screen
  - mcp__maestro__run
  - mcp__maestro__cheat_sheet
---

# iOS Test Author — Prove-First, Freeze-After Maestro Authoring

A dedicated skill for verifying iOS acceptance criteria (ACs) on the first pass with **minimum LLM calls** and freezing deterministic `.yaml` flows for repeatable regression.

> [!IMPORTANT]
> **Separation of Concerns (Prove-First → Freeze-After):**
> - **Authoring (`/ios-test-author` — First Pass / New ACs):** Uses Maestro MCP (`inspect_screen` + `run`) to prove each AC live on the warm iOS Simulator, records any random app overlays into `.maestro/_shared/popups.json`, and **freezes** passing YAML steps to disk at the end of the session (`validate-flow.py`).
> - **Executing (`/ios-test-runner` — Re-run / Regression / Gate 3):** Runs already-frozen suites via `suite-runner.py` in a fresh session at flat orchestration cost. **Never** re-run `suite-runner.py` inside the same `/ios-test-author` session once ACs just passed via MCP + 1× file smoke check.

*(Note: `<work>` defaults to the repository root, or the external folder defined in `ios-sdlc-workdir.md` when Stealth Mode is active. Resolve `<skills-root>` from `.agents/skills`, `.claude/skills`, or `skills`.)*

---

## 1. Directory & File Organization Standards

All test flows live under `<work>/.maestro/<EPIC>/`.

```text
<work>/.maestro/
├── _shared/                           # Cross-ticket reusable helpers (_nav-*, _setup-*, _reset-*)
│   └── popups.json                    # Project overlay/alert dismissal rules (tap-only on iOS)
├── _nav/                              # Optional shared screen navigation subflows
└── <EPIC>/
    ├── _shared/                       # Ticket-only helpers (reuse root _shared/ first)
    │   ├── _setup-order-filter.yaml
    │   └── _reset-order-filter.yaml
    ├── 01-order-list/                 # NN-<domain-slug> (semantic, human-readable)
    │   ├── ac-01-display-all-orders.yaml
    │   └── ac-02-filter-by-status.yaml
    └── 02-checkout-payment/
        └── ac-01-submit-disabled-initially.yaml
```

### Strict Naming Rules
1. **Directories:** Must match `^\d{2}-[a-z0-9-]+$` (e.g. `01-order-list`). Never use cryptic abbreviations (`s1`, `f3`).
2. **Test Flow Files:** Must match `^ac-\d{2}-[a-z0-9-]+\.yaml$` (e.g. `ac-01-display-all-orders.yaml`).
3. **Helper Flows:** Must start with `_` (`_nav-<screen>.yaml`, `_setup-<state>.yaml`, `_reset-<state>.yaml`); excluded from standalone test execution automatically.

---

## 2. Authoring Workflow (Prove-First, Freeze-After)

```mermaid
flowchart TD
    A["1. Extract ACs & Discover Existing Helpers/Flows<br/>(Glob .maestro/**/_shared/ & _nav/; hand off existing suites)"] --> B["2. Live Prove via Maestro MCP<br/>inspect_screen (once per new screen) + batch mcp__maestro__run"]
    B --> C{"Encountered Random<br/>App Overlay?"}
    C -->|"YES"| D["Dismiss & Record tap rule in<br/>.maestro/_shared/popups.json"]
    D --> B
    C -->|"NO"| E["3. Freeze Standalone Flows to Disk<br/>Active preconditions + shared helpers in 1-2 Write calls"]
    E --> F["4. Static Gate + 1x Frozen File Smoke Check<br/>validate-flow.py + mcp__maestro__run on frozen files"]
```

### Step 1: Extract Acceptance Criteria & Check Preconditions
1. Extract criteria from the story, PRD, or plan file:
   ```bash
   <skills-root>/ios-test-author/scripts/extract-acceptance.sh <work>/plans/<EPIC_OR_TICKET>/PLAN.md [step-id]
   <skills-root>/ios-test-author/scripts/extract-acceptance.sh <work>/plans/<TICKET>/flow-bug.md
   ```
2. **Precondition Inventory (3 Layers):**
   - *UI state:* target screen, tab, filter, sort, toggle, or open sheet/alert to normalize inside the flow.
   - *Seeded data / account fixture:* assume pre-seeded QA data by default. If required data/role is missing on the simulator, document `# Account Requirement:` in the flow header and stop with `BLOCKED` (unless the user explicitly supplied `${TEST_*}` env vars or asked for a `_setup-*` helper).
   - *Mutated persisted state:* if an AC alters persisted filters/toggles/items, restore them via `onFlowComplete` (`_reset-*`).
3. **Discover Existing Helpers & Flows:** Glob `<work>/.maestro/**/_shared/` and `<work>/.maestro/_nav/` first and reuse existing helpers. If `ac-*.yaml` flows for these ACs **already exist**, stop authoring and run them via `suite-runner.py`.
4. Verify booted simulator connectivity via `mcp__maestro__list_devices` (pass explicit `device_id` when ≥ 2 simulators are booted).

### Step 2: Live Prove-First via Maestro MCP (Low-Call Budget)
- **Never run raw `maestro hierarchy` CLI dumps during an active Maestro MCP session:** always use `mcp__maestro__inspect_screen` **at most once per newly visited screen**. *(Tip: point your MCP client's `maestro` server entry at `scripts/maestro-mcp-wrapper.py` to strip pure layout containers and keep only `id`/`text`/`accessibilityText`/`value`/`clickable` nodes.)*
- **Semantic Selectors Only:** Prefer `accessibilityIdentifier` (`id:`) or localized static copy (`text:`). Use `extract-selectors.py . -k "<keyword>"` only as a static fallback when a view lacks a runtime ID or exact `Localizable.strings` / `.xcstrings` copy is needed. If an interactive element lacks an ID, propose adding `.accessibilityIdentifier(...)` in code — never fall back to `point:` coordinates.
- **Batch Steps per AC:** Put an entire AC's interaction + assertion sequence into **one `mcp__maestro__run` call** instead of tapping step-by-step.
- **Random Overlays / System Alerts:** Dismiss to continue AND append a specific `tap` rule (`when_visible` + `actions`, regex `id` / `text`) to `<work>/.maestro/_shared/popups.json` (iOS has no hardware Back key, so every dismissal action is a `tap`). ATT, Location, Notification, and Save Password system alerts are already built into `suite-runner.py`. Never use overly broad selectors (`OK`, `Allow`, `.*close.*`).

### Step 3: Freeze Passing Flows to Disk (Batch Write)
Freeze working YAML snippets into `<work>/.maestro/<EPIC>/<NN-domain>/ac-NN-<slug>.yaml` in batched `Write` calls:
- **Active Standalone Preconditions:** Start every frozen flow with `launchApp: { clearState: false, stopApp: true }` (clears stale alerts, sheets, and navigation stacks without signing out) + idempotent `_nav-*` / `_setup-*` steps (guard toggles/chips with `when: { visible / notVisible }` so already-matching states aren't flipped).
- **Account & Simulator Portability:** Never hardcode emails, phones, usernames, order IDs, prices, or item counts seen in `inspect_screen`. Use structural `id` + `index: 0` (or row ID regex), `copyTextFrom` + `${maestro.copiedText}`, static localized labels, or regexes; reference `${ENV_VAR}` if credentials were explicitly supplied. See [references/maestro-flow.md](references/maestro-flow.md).
- Include `@keep-dialogs` in header comments when a flow intentionally tests an alert/dialog so the runner does not auto-dismiss it.

```yaml
# AC-01: Saved Contacts lists bookmarked entries — PRD §3.2
# Account Requirement: signed-in account with >= 1 saved contact
appId: com.example.app
name: "AC-01 Saved Contacts lists bookmarked entries"
tags:
  - smoke
---
- launchApp:
    clearState: false
    stopApp: true
- runFlow: ../_shared/_nav-saved-contacts.yaml
- extendedWaitUntil:
    visible:
      id: "saved_contacts_screen"
    timeout: 10000
- assertVisible:
    id: "saved_contact_row_.*"
    index: 0
```

### Step 4: Static Gate + 1× Frozen-File Smoke Check
1. **Static Validation:**
   ```bash
   python3 <skills-root>/ios-test-author/scripts/validate-flow.py <work>/.maestro/<EPIC>/
   ```
   Checks directory/file naming, coordinate tap prohibition (`point:`), assertions, standalone preconditions, missing `runFlow` targets, hardcoded email/phone literals, and `popups.json` rule safety.
2. **1× File-Level Smoke Check:** Run the newly frozen `.yaml` files once from disk in **one** `mcp__maestro__run` call (`files: [...]`) to verify relative `runFlow` paths, cold-launch setup, and `onFlowComplete` teardown.
