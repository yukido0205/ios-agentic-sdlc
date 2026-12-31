"""Tests for iOS SDLC Plugin Contract (`stack-plugin.json`), Simulator Preservation Guard, and Twin Installer Coexistence."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ios_plugin_guards


class TestIosPluginAndCoexistence(unittest.TestCase):
    def test_stack_plugin_manifest_declares_forbidden_xcresult_and_ips(self) -> None:
        manifest = json.loads((REPO_ROOT / "stack-plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["plugin_api_version"], 1)
        self.assertEqual(manifest["stack_id"], "ios")
        self.assertEqual(manifest["forbidden_attachment_exts"], [".xcresult", ".ips"])
        self.assertTrue((REPO_ROOT / manifest["guard_module"]).is_file())

    def test_ios_plugin_guard_blocks_simctl_create_erase_and_unisolated_xcodebuild(self) -> None:
        # 1. Always blocks xcrun simctl create
        dec1, r1 = ios_plugin_guards.evaluate(
            "run_command",
            {"CommandLine": "xcrun simctl create MyExtraSim 'iPhone 16'"},
        )
        self.assertEqual(dec1, "deny")
        self.assertIn("[simulator-preservation-guard]", r1)

        # 2. Blocks xcrun simctl erase / uninstall under strict workflow profile mode
        prev = os.environ.get("IOS_SDLC_STRICT_SIM_PRESERVE")
        os.environ["IOS_SDLC_STRICT_SIM_PRESERVE"] = "1"
        try:
            dec2, r2 = ios_plugin_guards.evaluate(
                "Bash",
                {"command": "xcrun simctl erase all"},
            )
            self.assertEqual(dec2, "deny")
            self.assertIn("[simulator-preservation-guard]", r2)
        finally:
            if prev is None:
                os.environ.pop("IOS_SDLC_STRICT_SIM_PRESERVE", None)
            else:
                os.environ["IOS_SDLC_STRICT_SIM_PRESERVE"] = prev

        # 3. Delegates xcodebuild -derivedDataPath check in-process
        dec3, r3 = ios_plugin_guards.evaluate(
            "Bash",
            {"command": "xcodebuild build -scheme SampleApp"},
        )
        self.assertEqual(dec3, "deny")
        self.assertIn("[xcodebuild-safety-guard]", r3)

    def test_installer_plugins_d_preserves_sibling_android_registration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "SampleIosApp"
            app_dir.mkdir()
            and_pd = app_dir / ".agents" / "hooks" / "plugins.d"
            and_pd.mkdir(parents=True)
            (and_pd / "android.json").write_text(json.dumps({"kit_id": "android", "plugin_api_version": 1}), encoding="utf-8")

            subprocess.run(
                [str(REPO_ROOT / "install.sh"), "--project", str(app_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertTrue((app_dir / ".agents" / "hooks" / "plugins.d" / "ios.json").is_file())
            self.assertTrue((app_dir / ".agents" / "hooks" / "plugins.d" / "android.json").is_file())
            self.assertFalse((app_dir / ".agents" / "hooks.json").is_symlink())
            self.assertTrue((app_dir / ".agents" / "scripts" / "ios" / "init_worktree.py").exists())

            subprocess.run(
                [str(REPO_ROOT / "install.sh"), "--project", str(app_dir), "--uninstall"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertFalse((app_dir / ".agents" / "hooks" / "plugins.d" / "ios.json").exists())
            self.assertTrue((app_dir / ".agents" / "hooks" / "plugins.d" / "android.json").is_file())
            self.assertTrue((app_dir / ".agents" / "hooks.json").is_file())


if __name__ == "__main__":
    unittest.main()
