import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AUTHOR_DIR = Path(__file__).resolve().parent.parent / "skills" / "ios-test-author"

_spec = importlib.util.spec_from_file_location("validate_flow", AUTHOR_DIR / "scripts" / "validate-flow.py")
validate_flow = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(validate_flow)

APP = "appId: com.example.app\n"
COLD_LAUNCH = "- launchApp:\n    clearState: false\n    stopApp: true\n"


class ValidateFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def _validate(self, rel: str, body: str, header: str = ""):
        return validate_flow.validate_file(self._write(rel, APP + header + "---\n" + body))

    # --- runFlow file checks ---

    def test_existing_runflow_targets_pass(self):
        self._write("_nav/saved-contacts.yaml", APP + "---\n- tapOn: { id: tab_profile }\n")
        self._write("EPIC/_shared/_setup-contact-filter.yaml", APP + "---\n- tapOn: { id: filter_chip }\n")
        self._write("EPIC/_shared/_reset-contact-filter.yaml", APP + "---\n- tapOn: { id: filter_reset }\n")
        errors, warnings = self._validate(
            "EPIC/01-saved-contacts/ac-01-filter-saved.yaml",
            COLD_LAUNCH
            + "- runFlow: ../../_nav/saved-contacts.yaml\n"
            + "- runFlow:\n    file: ../_shared/_setup-contact-filter.yaml\n"
            + "- runFlow: { file: ../_shared/_setup-contact-filter.yaml }\n"
            + "- assertVisible:\n    id: saved_contacts_screen\n",
            header="onFlowComplete:\n  - runFlow: ../_shared/_reset-contact-filter.yaml\n",
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_missing_inline_runflow_is_error(self):
        errors, _ = self._validate(
            "EPIC/01-saved-contacts/ac-01-x.yaml",
            COLD_LAUNCH + "- runFlow: ../_nav/saved-contacts.yaml\n- assertVisible:\n    id: saved_contacts_screen\n",
        )
        self.assertTrue(any("Missing runFlow target '../_nav/saved-contacts.yaml'" in e for e in errors), errors)

    def test_missing_block_runflow_is_error(self):
        errors, _ = self._validate(
            "EPIC/01-saved-contacts/ac-01-x.yaml",
            "- runFlow:\n    file: ../_shared/_missing-setup.yaml  # helper\n- assertVisible:\n    id: contacts_screen\n",
        )
        self.assertTrue(any("Missing runFlow target '../_shared/_missing-setup.yaml'" in e for e in errors), errors)

    def test_missing_onflowcomplete_reset_is_error(self):
        errors, _ = self._validate(
            "EPIC/01-saved-contacts/ac-01-x.yaml",
            COLD_LAUNCH + "- assertVisible:\n    id: contacts_screen\n",
            header="onFlowComplete:\n  - runFlow: ../_shared/_reset-gone.yaml\n",
        )
        self.assertTrue(any("_reset-gone.yaml" in e for e in errors), errors)

    def test_optional_and_env_runflow_are_allowed(self):
        errors, _ = self._validate(
            "EPIC/01-saved-contacts/ac-01-x.yaml",
            "- runFlow:\n    file: ../_shared/_optional-seed.yaml\n    optional: true\n"
            "- runFlow: ${NAV_FLOW}\n- assertVisible:\n    id: contacts_screen\n",
        )
        self.assertEqual(errors, [])

    def test_conditional_commands_runflow_without_file_is_allowed(self):
        errors, warnings = self._validate(
            "EPIC/01-saved-contacts/ac-01-idempotent-filter.yaml",
            COLD_LAUNCH
            + "- runFlow:\n    when:\n      notVisible:\n        id: filter_chip\n        selected: true\n"
            + "    commands:\n      - tapOn:\n          id: filter_chip\n"
            + "- assertVisible:\n    id: filter_chip\n",
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    # --- account portability ---

    def test_hardcoded_email_and_phone_in_selectors_warn(self):
        errors, warnings = self._validate(
            "EPIC/01-profile/ac-01-show-profile.yaml",
            COLD_LAUNCH + '- assertVisible:\n    text: "alice.qa@gmail.com"\n- tapOn: "+1 (415) 555-0134"\n',
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("hardcoded email" in w for w in warnings), warnings)
        self.assertTrue(any("hardcoded phone-like literal" in w for w in warnings), warnings)

    def test_inline_mapping_selector_with_email_warns(self):
        _, warnings = self._validate(
            "EPIC/01-profile/ac-01-x.yaml",
            COLD_LAUNCH + '- assertVisible: { text: "qa.member@acme-corp.com" }\n',
        )
        self.assertTrue(any("hardcoded email" in w for w in warnings), warnings)

    def test_portable_patterns_do_not_warn(self):
        errors, warnings = self._validate(
            "EPIC/01-profile/ac-01-login-and-profile.yaml",
            COLD_LAUNCH
            + "- tapOn:\n    id: login_email_field\n"
            + '- inputText: "qa.user@company.org"\n'
            + "- tapOn:\n    id: saved_contact_row_.*\n    index: 0\n"
            + "- copyTextFrom:\n    id: saved_contact_name_label\n    index: 0\n"
            + '- assertVisible:\n    text: "${maestro.copiedText}"\n'
            + '- assertVisible:\n    text: ".*@.*\\\\..*"\n'
            + '- assertVisible:\n    text: "Version 4.3.5.2026"\n'
            + '- assertVisible:\n    text: "${TEST_USER_EMAIL}"\n'
            + '- assertNotVisible:\n    text: "sample@example.com"\n'
            + '- echo: "Call +1 415 555 0134 if this fails"\n',
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_header_comments_are_not_scanned(self):
        _, warnings = self._validate(
            "EPIC/01-profile/ac-01-x.yaml",
            COLD_LAUNCH + "- assertVisible:\n    id: profile_screen\n",
            header="# Account Requirement: alice.qa@gmail.com style account\n",
        )
        self.assertEqual(warnings, [])

    def test_hardcoded_uuid_and_record_ids_in_selectors_warn(self):
        errors, warnings = self._validate(
            "01-orders/ac-01-order-detail.yaml",
            COLD_LAUNCH
            + '- tapOn:\n    text: "ORD-987654"\n'
            + '- assertVisible: "#123456"\n'
            + '- assertVisible:\n    text: "550e8400-e29b-41d4-a716-446655440000"\n'
            + '- assertVisible: "88472910"\n'
            + '- assertVisible: "173849201938475629"\n',
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("hardcoded record ID 'ORD-987654'" in w for w in warnings))
        self.assertTrue(any("hardcoded record ID '#123456'" in w for w in warnings))
        self.assertTrue(any("hardcoded UUID '550e8400-e29b-41d4-a716-446655440000'" in w for w in warnings))
        self.assertTrue(any("hardcoded numeric record ID '88472910'" in w for w in warnings))
        self.assertTrue(any("hardcoded numeric record ID '173849201938475629'" in w for w in warnings))

    # --- template ---

    def test_template_is_exempt_from_runflow_and_portability_checks(self):
        errors, warnings = validate_flow.validate_file(AUTHOR_DIR / "templates" / "_template.yaml")
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    # --- Folder scan ---

    def test_folder_scan_skips_runner_output_in_e2e_runs(self):
        flow = APP + "---\n" + COLD_LAUNCH + '- assertVisible: "Get Started"\n'
        self._write("01-welcome/ac-01-welcome.yaml", "# AC-01: Welcome\n" + flow)
        self._write(
            "01-welcome/e2e-runs/debug/001_AC-01/_dismiss_AC-01.yaml",
            APP + '---\n- tapOn:\n    text: "^No Thank You$"\n',
        )
        proc = subprocess.run(
            [sys.executable, str(AUTHOR_DIR / "scripts" / "validate-flow.py"), str(self.root)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertRegex(proc.stdout, r"Files\s*:\s*1\b")
        self.assertNotIn("_dismiss_AC-01", proc.stdout)


if __name__ == "__main__":
    unittest.main()
