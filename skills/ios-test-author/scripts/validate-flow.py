#!/usr/bin/env python3
"""
validate-flow.py — Static validator for Maestro YAML flows

Enforces:
1. Semantic directory naming (<index>-<domain-slug>, e.g. 01-order-list)
2. Semantic file naming (ac-<index>-<slug>.yaml, e.g. ac-01-display-all-orders.yaml)
3. Helper files must start with '_' (e.g. _login.yaml, _seed-data.yaml)
4. Anti-flakiness checks:
   - Prohibits hardcoded coordinate taps (point: "x, y")
   - Requires assertions (assertVisible, assertTrue, assertNotVisible)
   - Warns on excessive sleep commands (prefer extendedWaitUntil)
   - Warns when a flow is not standalone (no launchApp / runFlow precondition)
   - Errors on a non-optional runFlow whose file does not exist (relative to the flow)
   - Warns on account-specific selector literals (email / phone) that break portability
5. <work>/.maestro/_shared/popups.json overlay rules: specific id/text selectors, tap actions only

Zero external dependencies (Python 3.8+ stdlib only).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_portability import account_portability_warnings, runflow_targets  # noqa: E402

# ANSI colors
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BLUE = "\033[94m"
BOLD = "\033[1m"
RESET = "\033[0m"

FOLDER_PATTERN = re.compile(r"^(\d{2}-[a-z0-9-]+|regression|_.*|templates)$")
FILE_PATTERN = re.compile(r"^(ac-\d{2}-[a-z0-9-]+\.yaml|_.*\.yaml)$")
ASSERTION_PATTERN = re.compile(r"^\s*-\s*(assertVisible|assertTrue|assertNotVisible):", re.MULTILINE)
COORDINATE_TAP_PATTERN = re.compile(r"point:\s*[\"']?\s*\d+\s*,\s*\d+", re.IGNORECASE)
EXCESSIVE_SLEEP_PATTERN = re.compile(r"^\s*-\s*sleep:\s*(\d+)", re.MULTILINE)
PRECONDITION_PATTERN = re.compile(r"^\s*-\s*(launchApp|runFlow)\b", re.MULTILINE)

# A rule this broad would also tap real app dialogs the flow is meant to see.
TOO_BROAD_POPUP_SELECTORS = {
    "ok", "cancel", "yes", "no", "close", "dismiss", "done", "allow", "continue",
    ".*", ".+", ".*close.*", ".*ok.*",
}
POPUP_SELECTOR_KEYS = ("id", "text")  # iOS: text matches text / accessibilityText / value


def validate_file(path: Path) -> tuple[list[str], list[str]]:
    """Validate a single flow file. Returns (errors, warnings)."""
    errors = []
    warnings = []

    filename = path.name
    is_helper = filename.startswith("_")

    # 1. File naming
    if not FILE_PATTERN.match(filename):
        errors.append(
            f"Invalid filename '{filename}'. Test flows must match 'ac-NN-<slug>.yaml' "
            f"(e.g. ac-01-order-list.yaml), and helper flows must start with '_' (e.g. _login.yaml)."
        )

    # 2. Parent folder naming
    parent_name = path.parent.name
    if not FOLDER_PATTERN.match(parent_name):
        warnings.append(
            f"Parent directory '{parent_name}' does not follow semantic naming (expected 'NN-<domain>', e.g. '01-order-list')."
        )

    try:
        content = path.read_text(encoding="utf-8")
    except Exception as e:
        errors.append(f"Cannot read file: {e}")
        return errors, warnings

    if not content.strip():
        errors.append("File is empty.")
        return errors, warnings

    # 3. Coordinate taps check
    coord_matches = COORDINATE_TAP_PATTERN.findall(content)
    if coord_matches:
        errors.append(
            f"Prohibited coordinate tap detected ({coord_matches[0]}). "
            f"Use resource ID ('id: ...') or text ('text: ...') selectors instead."
        )

    # 4. Assertion & standalone precondition checks for test flows (helpers exempt)
    if not is_helper:
        if not ASSERTION_PATTERN.search(content):
            errors.append(
                "Missing test assertion. Test flows must contain at least one "
                "'assertVisible', 'assertTrue', or 'assertNotVisible'."
            )
        if not PRECONDITION_PATTERN.search(content):
            warnings.append(
                "No 'launchApp' or 'runFlow' precondition. Frozen flows must start from app launch or a "
                "_nav/ subflow so suite-runner.py can run each one on its own."
            )

    # 5. runFlow files must exist; 6. selectors must not pin one account (templates exempt)
    if path.parent.name != "templates":
        for ref, is_optional in runflow_targets(content):
            if "${" in ref or is_optional:
                continue
            resolved = (path.parent / ref).resolve()
            if not resolved.is_file():
                errors.append(f"Missing runFlow target '{ref}' (resolved to '{resolved}').")
        warnings.extend(account_portability_warnings(content))

    # 7. Excessive sleep warning
    sleep_matches = EXCESSIVE_SLEEP_PATTERN.findall(content)
    for ms_str in sleep_matches:
        if int(ms_str) >= 5000:
            warnings.append(
                f"Sleep of {ms_str}ms detected. Consider using 'extendedWaitUntil: {{ visible: ..., timeout: ... }}' "
                f"instead of hardcoded sleep."
            )

    return errors, warnings


def _broad(val) -> bool:
    v = str(val or "").strip().lower().strip("^$")
    return bool(v) and v in TOO_BROAD_POPUP_SELECTORS


def validate_popups_json(path: Path) -> list[str]:
    """Errors for <work>/.maestro/_shared/popups.json (see ios-test-author/templates/popups.json)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"Invalid JSON: {e}"]
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return ["Must contain a 'rules' list."]
    errors = []
    for idx, rule in enumerate(rules, start=1):
        if not isinstance(rule, dict):
            errors.append(f"Rule #{idx} must be an object.")
            continue
        if rule.get("enabled") is False:
            continue
        name = rule.get("name") or f"rule-{idx}"
        when = rule.get("when_visible")
        if not isinstance(when, dict) or not any(when.get(k) for k in POPUP_SELECTOR_KEYS):
            errors.append(f"Rule '{name}': 'when_visible' needs 'id' and/or 'text'.")
        else:
            unknown = sorted(set(when) - set(POPUP_SELECTOR_KEYS))
            if unknown:
                errors.append(f"Rule '{name}': unsupported when_visible keys on iOS {unknown} (use id / text).")
            for k in POPUP_SELECTOR_KEYS:
                if _broad(when.get(k)):
                    errors.append(f"Rule '{name}': 'when_visible.{k}' ('{when[k]}') is too broad; "
                                  "use the overlay's own container id or title.")
        actions = rule.get("actions")
        if not isinstance(actions, list) or not actions:
            errors.append(f"Rule '{name}': needs a non-empty 'actions' list.")
            continue
        for a in actions:
            if not isinstance(a, dict) or a.get("type") != "tap" or not any(a.get(k) for k in POPUP_SELECTOR_KEYS):
                errors.append(f"Rule '{name}': each action must be {{\"type\": \"tap\", \"id\"|\"text\": ...}} "
                              "(iOS has no Back key).")
            elif any(_broad(a.get(k)) for k in ("id",)):
                errors.append(f"Rule '{name}': action id '{a.get('id')}' is too broad.")
    return errors


def find_popups_json(target_path: Path) -> list[Path]:
    found = []
    for cand in (target_path / "popups.json", target_path / "_shared" / "popups.json"):
        if cand.is_file():
            found.append(cand)
    for parent in (target_path, *target_path.parents):
        if parent.name == ".maestro":
            p = parent / "_shared" / "popups.json"
            if p.is_file() and p not in found:
                found.append(p)
            break
    return found


def main():
    parser = argparse.ArgumentParser(description="Validate Maestro E2E YAML flows against semantic standards.")
    parser.add_argument("target", help="Path to a YAML file or directory of flows")
    args = parser.parse_args()

    target_path = Path(args.target).resolve()
    if not target_path.exists():
        print(f"{RED}Target not found: {target_path}{RESET}")
        sys.exit(1)

    if target_path.is_file():
        files = [target_path]
    else:
        # e2e-runs/ holds suite-runner output (debug copies, generated _dismiss_*.yaml), never authored flows.
        files = sorted(p for p in target_path.rglob("*.yaml")
                       if "e2e-runs" not in p.relative_to(target_path).parts)

    if not files:
        print(f"{RED}No .yaml files found in {target_path}{RESET}")
        sys.exit(1)

    print(f"\n{BOLD}{BLUE}==================================================")
    print(f"  MAESTRO FLOW VALIDATOR")
    print(f"  Target: {target_path}")
    print(f"  Files : {len(files)}")
    print(f"=================================================={RESET}\n")

    total_errors = 0
    total_warnings = 0

    for pf in find_popups_json(target_path if target_path.is_dir() else target_path.parent):
        p_errors = validate_popups_json(pf)
        total_errors += len(p_errors)
        print(f"{RED}FAIL{RESET}  {BOLD}{pf}{RESET}" if p_errors else f"{GREEN}PASS{RESET}  {pf}")
        for err in p_errors:
            print(f"      {RED}✖ Error:{RESET} {err}")

    for f in files:
        rel_path = f.name
        try:
            rel_path = f.relative_to(Path.cwd())
        except ValueError:
            pass

        errors, warnings = validate_file(f)
        total_errors += len(errors)
        total_warnings += len(warnings)

        if errors:
            print(f"{RED}FAIL{RESET}  {BOLD}{rel_path}{RESET}")
            for err in errors:
                print(f"      {RED}✖ Error:{RESET} {err}")
            for wrn in warnings:
                print(f"      {YELLOW}⚠ Warning:{RESET} {wrn}")
        elif warnings:
            print(f"{YELLOW}WARN{RESET}  {BOLD}{rel_path}{RESET}")
            for wrn in warnings:
                print(f"      {YELLOW}⚠ Warning:{RESET} {wrn}")
        else:
            print(f"{GREEN}PASS{RESET}  {rel_path}")

    print(f"\n{BOLD}Summary:{RESET} {len(files)} files scanned | {RED}{total_errors} errors{RESET} | {YELLOW}{total_warnings} warnings{RESET}")
    if total_errors > 0:
        print(f"{RED}{BOLD}Validation failed.{RESET} Please fix errors before running test suites.\n")
        sys.exit(1)
    else:
        print(f"{GREEN}{BOLD}All flows passed validation!{RESET}\n")
        sys.exit(0)


if __name__ == "__main__":
    main()
