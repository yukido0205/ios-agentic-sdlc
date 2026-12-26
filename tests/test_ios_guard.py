import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK_SCRIPT = REPO_ROOT / "hooks" / "ios-guard.py"


def run_hook(payload, *, env_overrides=None, cwd=None):
    env = os.environ.copy()
    if env_overrides:
        env.update(env_overrides)
    stdin_text = payload if isinstance(payload, str) else json.dumps(payload)
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=stdin_text,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(cwd or REPO_ROOT),
        timeout=5,
    )
    return proc.returncode, json.loads(proc.stdout.strip())


class TestIosGuard(unittest.TestCase):
    # --- 1. Maestro Static Gate ---
    def test_maestro_denies_invalid_filename_claude_protocol(self):
        rc, out = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Write",
                "tool_input": {
                    "file_path": ".maestro/APP-101/login.yaml",
                    "content": "appId: com.example.app\n---\n- assertVisible: 'Home'\n",
                },
            }
        )
        self.assertEqual(rc, 0)
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PreToolUse")
        self.assertEqual(hso["permissionDecision"], "deny")
        self.assertIn("Invalid Maestro filename", hso["permissionDecisionReason"])

    def test_maestro_denies_coordinate_tap_and_missing_assertion(self):
        rc1, out1 = run_hook(
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": ".maestro/APP-101/ac-01-checkout.yaml",
                        "Content": "appId: com.example.app\n---\n- tapOn:\n    point: 120, 400\n- assertVisible: 'Done'\n",
                    },
                }
            }
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["decision"], "deny")
        self.assertIn("Hardcoded coordinate tap", out1["reason"])

        rc2, out2 = run_hook(
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": ".maestro/APP-101/ac-02-checkout.yaml",
                    "content": "appId: com.example.app\n---\n- tapOn: 'Pay'\n",
                },
            }
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(out2["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Missing assertion", out2["hookSpecificOutput"]["permissionDecisionReason"])

    def test_maestro_allows_helper_and_valid_flow(self):
        rc1, out1 = run_hook(
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": ".maestro/_shared/_login.yaml",
                    "content": "appId: com.example.app\n---\n- tapOn: 'Login'\n",
                },
            }
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["hookSpecificOutput"]["permissionDecision"], "allow")

        rc2, out2 = run_hook(
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": ".maestro/APP-101/ac-01-login.yaml",
                        "Content": "appId: com.example.app\n---\n- tapOn: 'Login'\n- assertVisible: 'Home'\n",
                    },
                }
            }
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(out2["decision"], "allow")

    # --- 2. Xcodebuild DerivedData & Worktree Guard ---
    def test_xcodebuild_blocks_without_derived_data_path_and_allows_with_it(self):
        rc1, out1 = run_hook(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "xcodebuild build -scheme SampleApp"},
                }
            }
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["decision"], "deny")
        self.assertIn("[xcodebuild-safety-guard]", out1["reason"])

        rc2, out2 = run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "xcodebuild build -scheme SampleApp -derivedDataPath /tmp/ios-dd"},
            }
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(out2["hookSpecificOutput"]["permissionDecision"], "allow")

        rc3, out3 = run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "xcodebuild -list"},
            }
        )
        self.assertEqual(rc3, 0)
        self.assertEqual(out3["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_worktree_blocks_raw_xcodebuild(self):
        rc, out = run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {
                    "command": "cd .worktrees/APP-1 && xcodebuild build -scheme SampleApp -derivedDataPath /tmp/dd"
                },
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("[worktree-build-guard]", out["hookSpecificOutput"]["permissionDecisionReason"])

    # --- 3. Multi-Simulator Guard ---
    def test_multi_simulator_blocks_booted_target_when_multiple_simulators_active(self):
        rc1, out1 = run_hook(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "xcrun simctl install booted /tmp/SampleApp.app"},
                }
            },
            env_overrides={"IOS_GUARD_BOOTED_COUNT": "2"},
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["decision"], "deny")
        self.assertIn("[multi-simulator-guard]", out1["reason"])

        rc2, out2 = run_hook(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "xcrun simctl install booted /tmp/SampleApp.app"},
                }
            },
            env_overrides={"IOS_GUARD_BOOTED_COUNT": "1"},
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(out2["decision"], "allow")

    # --- 4. Command Safety Guard ---
    def test_command_safety_denies_raw_maestro_test_both_protocols(self):
        rc1, out1 = run_hook(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "maestro test .maestro/APP-101/ac-01-login.yaml"},
                }
            }
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["decision"], "deny")
        self.assertIn("[command-safety-guard]", out1["reason"])

        rc2, out2 = run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "maestro test .maestro/APP-101/"},
            }
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(out2["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_destructive_command_maps_force_ask_for_agy_and_ask_for_claude(self):
        rc1, out1 = run_hook(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git push --force origin feat/test"},
                }
            }
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["decision"], "force_ask")

        rc2, out2 = run_hook(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "xcrun simctl erase all"},
            }
        )
        self.assertEqual(rc2, 0)
        hso = out2["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "ask")
        self.assertIn("xcrun simctl erase", hso["permissionDecisionReason"])

    def test_headless_runner_blocked_when_transcript_lacks_headless_intent(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as tf:
            tf.write(json.dumps({"type": "user", "message": {"content": "run simulator regression"}}) + "\n")
            t_path = tf.name
        try:
            rc, out = run_hook(
                {
                    "tool_name": "Bash",
                    "transcript_path": t_path,
                    "tool_input": {
                        "command": "python3 skills/ios-test-runner/scripts/suite-runner.py .maestro/APP-1/ --headless"
                    },
                },
                env_overrides={"SUITE_RUNNER_ALLOW_HEADLESS": "0"},
            )
            self.assertEqual(rc, 0)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        finally:
            os.unlink(t_path)

    def test_malformed_stdin_fails_open(self):
        rc, out = run_hook("not-valid-json")
        self.assertEqual(rc, 0)
        self.assertEqual(out["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
