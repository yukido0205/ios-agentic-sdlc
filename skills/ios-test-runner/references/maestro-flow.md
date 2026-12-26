# Maestro Flow Execution Reference (iOS Simulator)

Load this reference when running or triaging frozen iOS Maestro YAML flows.

## Directory Layout & Naming

```text
<work>/.maestro/
  _shared/
    ├── popups.json                         # Tap-only overlay dismissal rules
    └── _nav-<screen>.yaml                  # Reusable navigation subflows
  <TICKET_OR_EPIC>/                         # e.g., APP-123
    ├── <step_num>-<feature-slug>/          # e.g., 03-checkout-payment
    │   ├── ac-01-<behavior-slug>.yaml
    │   └── design/
    │       └── <screen-state>.tsv
    ├── regression/
    └── e2e-runs/                           # Runner logs, digests & checkpoint.json
        └── issues/                         # Auto-generated defect reports
```

- **First-time AC authoring:** `/ios-test-author` (prove live via Maestro MCP `inspect_screen` + `run`, freeze standalone `.yaml`, validate via `validate-flow.py`).
- **Overlay registry (`<work>/.maestro/_shared/popups.json`):** When a flow fails on a known overlay (a `popups.json` rule or a built-in ATT / Location / Notification / Save Password system alert), `suite-runner.py` taps it away and warm-retries the flow once without terminating the app. Unknown overlays stop with `LIKELY_CAUSE: BLOCKED_BY_OVERLAY` and write no defect report. Add `@keep-dialogs` in a flow header when testing a dialog intentionally.

## Standalone Flow Structure

```yaml
# <TICKET> AC-01 — PRD §<section>: <acceptance line>
appId: com.example.app
name: "AC-01 <acceptance line as a sentence>"
---
- launchApp:
    clearState: false          # preserve signed-in simulator session
    stopApp: true              # reset stale alerts, sheets, and navigation stack
- runFlow: ../_shared/_nav-<screen>.yaml
- tapOn:
    id: "<accessibility_id>"
- assertVisible:
    id: "<expected_accessibility_id>"
```

## Execution & 1-Read Triage

- **Standard execution:**
  ```bash
  python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/.maestro/<TICKET>/ -m step
  ```
- **1-read failure triage:** Read `debug/digest_<ac>_<ts>.md` first (`LIKELY_CAUSE`, Maestro error, flow YAML, prioritized visible nodes, unified log slice, `.ips` crash report). For `BLOCKED_BY_OVERLAY` or `SELECTOR_NOT_FOUND`, use at most 1–2 MCP calls if live confirmation is needed, update `popups.json` or the YAML selector, and resume with `suite-runner.py <target> --resume --no-reset`.
