# Maestro Flow Patterns (iOS Simulator)

Load this reference when authoring or fixing an iOS Maestro YAML flow.

## Semantic Directory Layout & Naming Conventions

Never use cryptic single-letter abbreviations (`s3`, `f3`, `s2s4`). Folders and filenames must be self-descriptive:

```text
<work>/.maestro/
  _shared/
    ├── popups.json                         # Tap-only overlay dismissal rules
    └── _nav-<screen>.yaml                  # Reusable navigation subflows
  <TICKET_OR_EPIC>/                         # e.g., APP-123
    ├── _shared/                            # Ticket-scoped setup/reset helpers
    ├── <step_num>-<feature-slug>/          # e.g., 02-checkout-payment
    │   ├── ac-01-<behavior-slug>.yaml      # e.g., ac-01-submit-disabled-when-empty.yaml
    │   ├── ac-02-<behavior-slug>.yaml
    │   └── design/
    │       └── <screen-state>.tsv
    ├── regression/
    └── e2e-runs/                           # Runner logs, digests & checkpoint.json
```

- **Directories:** `^\d{2}-[a-z0-9-]+$` (e.g., `01-auth-login`, `02-cart-items`, `03-checkout-payment`).
- **Test Flows:** `^ac-\d{2}-[a-z0-9-]+\.yaml$`.
- **Helpers:** Start with `_` (`_nav-*.yaml`, `_setup-*.yaml`, `_reset-*.yaml`) so `suite-runner.py` never runs them as standalone tests.

---

## Standalone Flow Template

```yaml
# <TICKET> AC-01 — PRD §<section>: <acceptance criterion>
# Account Requirement: <optional — e.g. signed-in account with >= 1 saved item>
appId: com.example.app
name: "AC-01 <criterion as a clear sentence>"
---
- launchApp:
    clearState: false          # keep active signed-in session
    stopApp: true              # reset open sheets, alerts, and navigation stack
- runFlow: ../_shared/_nav-<screen>.yaml
- tapOn:
    id: "<accessibility_id>"
- assertVisible:
    id: "<expected_accessibility_id>"
- assertNotVisible:
    text: "<error text that must not appear>"
```

---

## Idempotent UI Preconditions & Account Portability

1. **Idempotent Toggle / Filter Setup (Guard Before Tapping):**
   Tapping a tab bar item is idempotent, but tapping a filter chip or `UISwitch`/SwiftUI `Toggle` blindly flips an already-enabled state off. Always guard on current state (`selected: true` or `accessibilityValue`):
   ```yaml
   - runFlow:
       when:
         notVisible:
           id: "orders_filter_saved_chip"
           selected: true
       commands:
         - tapOn:
             id: "orders_filter_saved_chip"
   ```
   When a flow mutates persisted state (saved filter, sort order, toggle, created draft), restore it in `onFlowComplete`:
   ```yaml
   onFlowComplete:
     - runFlow: ../_shared/_reset-order-filter.yaml
   ```

2. **Portable Selectors (Zero Hardcoded Account Data):**
   - **Dynamic list rows:** Use `id: "order_row_.*"` + `index: 0` instead of a specific item title or customer name.
   - **Cross-screen value verification:**
     ```yaml
     - copyTextFrom:
         id: "order_row_title_.*"
         index: 0
     - tapOn:
         id: "order_row_.*"
         index: 0
     - assertVisible:
         text: "${maestro.copiedText}"
     ```
   - **Formatted strings:** Match via regex (`".*@.*\\..*"`) or localized static labels from `Localizable.strings` / `.xcstrings` — never hardcode real emails, phone numbers, prices, or counts copied from `inspect_screen`.
   - **Credentials (only when login flow is explicitly under test):** Reference `${TEST_EMAIL}` / `${TEST_PASSWORD}` environment variables, never plaintext literals.
   - **Anti-flakiness:** Never use `point: x, y` coordinate taps; prefer `extendedWaitUntil` over `sleep`; never embed `takeScreenshot` on passing steps.
