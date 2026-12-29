---
name: ios-test-runner
description: "iOS Simulator test execution engine — runs frozen Maestro suites (repro, step, regression, smoke) natively in a live streaming Terminal window with block-wait completion, leases an isolated booted simulator UDID per run, auto-recovers known overlays, generates 1-read failure digests (LIKELY_CAUSE + screenshot + hierarchy + unified log + .ips crash report), and verifies Figma layout specs in pt via device.py."
argument-hint: "<target> [-m repro|step|regression|smoke] [--install [APP_PATH]] [--filter <tag>] [--fail-fast [N]]"
allowed-tools:
  - Read
  - Edit
  - Write
  - Grep
  - Glob
  - Bash(python3 *ios-test-runner/scripts/*)
  - Bash(python3 *ios-test-author/scripts/*)
  - Bash(xcrun simctl *)
  - Bash(git status --short *)
  - mcp__maestro__list_devices
  - mcp__maestro__inspect_screen
  - mcp__maestro__cheat_sheet
---

# iOS Test Runner — Simulator Suite Execution & Figma Spec Checker

| Mode | Answers | Tool | Re-run Cost |
|---|---|---|---|
| `behavior` (first pass) | Does it satisfy PRD Acceptance Criteria? | `/ios-test-author` (prove live via MCP, freeze YAML) | Frozen for CLI re-runs |
| `design` | Does it match Figma geometry & colors? | `device.py check` (`pt`, hex fill, text) | Compact table; only ✗ rows need inspection |
| `regression` / `step` | Do frozen flows pass cleanly? | `suite-runner.py` | Flat: zero per-flow LLM calls |

*(Resolve `<skills-root>` from `.agents/skills`, `.claude/skills`, or `skills`. `<work>` defaults to the repository root, or the external folder defined in `ios-sdlc-workdir.md` when Stealth Mode is active.)*

---

## 🛑 Routing Policy — Existing Flows vs First-Time ACs

- **Frozen `.yaml` flows exist** (regression, post-fix re-run, Gate 2/3 verification) → invoke `suite-runner.py` immediately:
  ```bash
  python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <target> [options]
  ```
- **No flows yet** (first-time AC verification, or `No valid YAML flows found`) → stop. Do **not** guess YAML from source code or tap step-by-step here; invoke `/ios-test-author <target>` (prove live via Maestro MCP → freeze).

| Request | Command |
|---|---|
| Reproduce bug `APP-8092` | `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/plans/APP-8092/flow-bug.md -m repro` |
| Verify step folder | `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/.maestro/EPIC-42/02-checkout/ -m step` |
| Full regression with install | `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/plans/APP-8092/flow-bug.md -m regression --install` |
| Smoke suite | `python3 <skills-root>/ios-test-runner/scripts/suite-runner.py <work>/.maestro/ -m smoke` |

Presets: `repro` (filters repro flow, `--fail-fast 1`) · `step` (runs all flows in the step folder so every failure surfaces in one pass) · `regression` (`--resume` enabled) · `smoke` (`@smoke`, `--fail-fast 1`). All presets open/reuse an external macOS **Terminal** monitor (`iOS Test Monitor [<udid>]`) and **block-wait** until completion, then print the summary, failure digest paths, and token report.

Core options: `--install [APP_PATH]`, `--resume`, `--filter <tag>`, `--fail-fast [N]`, `--device <UDID>`, `--no-reset`, `--headless` (honored **only** when explicitly requested in the user's prompt).

---

## 🔒 Multi-Simulator Isolation & Decoupled Build / Install

Two parallel agents on one Mac never share a simulator:
1. **Decoupled Simulator Build** (serialized across worktrees via `xcode-build.py` into isolated `-derivedDataPath /tmp/ios-sdlc-derived-data`):
   ```bash
   python3 .agents/scripts/xcode-build.py build \
     -scheme <Scheme> \
     -destination "platform=iOS Simulator,name=<iPhone Name>" \
     -derivedDataPath /tmp/ios-sdlc-derived-data
   ```
2. **Isolated Lease & Install (`--install`):** `suite-runner.py` acquires an `fcntl` mutex lock on an idle booted simulator (`/tmp/ios_sim_locks/<udid>.lock`), sets `SIMULATOR_UDID`, installs the newest simulator `.app` strictly onto that leased UDID, and runs Maestro flows in isolation. Never run `xcrun simctl install booted ...` when 2+ simulators are booted (blocked mechanically by `ios-guard.py`).

---

## ⛔ Prohibitions

- Never run raw `maestro test` in the shell (blocked by `ios-guard.py`).
- Never pass `--headless` / `--no-terminal` unless the user explicitly asked for headless execution in their prompt.
- Never poll `progress.log` in a loop — `suite-runner.py` block-waits and returns when the run finishes.
- Never call `inspect_screen`, `device.py nodes`, or `maestro hierarchy` before running existing frozen flows.

---

## After the Run — 1-Read Debug Budget

- **All ✅:** Report the printed summary table and stop. Do not run extra `simctl` or code-grep checks to re-verify passing flows.
- **❌ Failure:** Read the single consolidated file **`debug/digest_<ac>_<ts>.md`** (`LIKELY_CAUSE`, Maestro error, flow YAML, prioritized visible nodes, unified log slice, and `.ips` crash report path):
  - `BLOCKED_BY_OVERLAY`: Unknown overlay/alert blocked the screen (no defect file created). Use at most 1–2 MCP calls to inspect & dismiss, add a specific `tap` rule to `<work>/.maestro/_shared/popups.json`, and resume with `--resume --no-reset`.
  - `SELECTOR_NOT_FOUND`: Check the digest's visible nodes first; update the YAML selector and re-run with `--resume`.
  - `ASSERTION_FAILED` / `APP_CRASH`: Genuine app defect candidate — report immediately with the `debug/digest_*.md` and `issues/NN-<slug>.md` paths.

---

## Design Mode (`device.py check`)

1. Read `references/design-spec.md` and author `<work>/.maestro/<RUN>/design/<screen>.tsv` from the Figma frame tokens pulled in this session.
2. Navigate the simulator to the target state and run:
   ```bash
   python3 <skills-root>/ios-test-runner/scripts/device.py [--device <UDID>] check <spec.tsv>
   ```
   *(Measures geometry in `pt` with 1 physical-pixel tolerance and samples hex colors; pass `--device <UDID>` when 2+ Simulators are booted.)*
3. Inspect images **only** for `✗` rows via `device.py crop <id> <out.png>` (never full-screen screenshots on passing checks).

---

## iOS / Maestro Gotchas

- **Built-in System Alert Recovery:** `suite-runner.py` automatically dismisses standard iOS ATT (`Ask App Not to Track`), Location, Notification, and Save Password system alerts and warm-retries the flow once without terminating the app. Add `@keep-dialogs` in a flow header when testing a dialog intentionally.
- **Background Kill Simulation:** Between flows (unless `--no-reset`), the runner terminates the app via `xcrun simctl terminate <udid> <bundle_id>` so stale modal sheets or navigation stacks never leak across ACs.
- **Simulated GPS:** `--mock-gps lat,lon` sets location on the leased simulator via `xcrun simctl location <udid> set`.
- **Long Command Paths:** External Terminal execution dispatches via a launcher script under `~/.cache/ios-test-runner/` to avoid macOS 1024-byte PTY line truncation; stalled tabs auto-retry once in a fresh Terminal window.
