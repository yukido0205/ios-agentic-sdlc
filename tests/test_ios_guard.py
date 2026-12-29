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

    def test_multiedit_batch_edits_and_legacy_file_tools_enforced(self):
        # 1) Claude MultiEdit with coordinate tap in second chunk
        rc1, out1 = run_hook(
            {
                "tool_name": "MultiEdit",
                "tool_input": {
                    "file_path": ".maestro/APP-101/ac-01-pay.yaml",
                    "edits": [
                        {"old_string": "tapOn: 'Old'", "new_string": "tapOn: 'New'"},
                        {"old_string": "tapOn: 'Next'", "new_string": "tapOn:\n    point: 200, 450"},
                    ],
                },
            }
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(out1["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Hardcoded coordinate tap", out1["hookSpecificOutput"]["permissionDecisionReason"])

        # 2) Antigravity edit_file batch Edits with coordinate tap in second chunk
        rc2, out2 = run_hook(
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": ".maestro/APP-101/ac-01-pay.yaml",
                        "Edits": [
                            {"Target": "tapOn: 'Old'", "Replacement": "tapOn: 'New'"},
                            {"Target": "tapOn: 'Next'", "Replacement": "tapOn:\n    point: 200, 450"},
                        ],
                    },
                }
            }
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(out2["decision"], "deny")
        self.assertIn("Hardcoded coordinate tap", out2["reason"])

        # 3) Legacy write_to_file / replace_file_content / multi_replace_file_content
        rc3, out3 = run_hook(
            {
                "toolCall": {
                    "name": "write_to_file",
                    "args": {
                        "TargetFile": ".maestro/APP-101/ac-03-pay.yaml",
                        "CodeContent": "appId: com.example.app\n---\n- tapOn: 'Pay'\n",
                    },
                }
            }
        )
        self.assertEqual(rc3, 0)
        self.assertEqual(out3["decision"], "deny")
        self.assertIn("Missing assertion", out3["reason"])

        rc3b, out3b = run_hook(
            {
                "toolCall": {
                    "name": "replace_file_content",
                    "args": {
                        "TargetFile": ".maestro/APP-101/ac-03-pay.yaml",
                        "ReplacementContent": "- tapOn:\n    point: 10, 20\n",
                    },
                }
            }
        )
        self.assertEqual(rc3b, 0)
        self.assertEqual(out3b["decision"], "deny")

        rc4, out4 = run_hook(
            {
                "toolCall": {
                    "name": "multi_replace_file_content",
                    "args": {
                        "TargetFile": ".maestro/APP-101/ac-02-pay.yaml",
                        "ReplacementChunks": [{"ReplacementContent": "- tapOn:\n    point: 50, 80\n"}],
                    },
                }
            }
        )
        self.assertEqual(rc4, 0)
        self.assertEqual(out4["decision"], "deny")

        # 4) write_file with Append=True does not falsely reject partial appended lines
        rc5, out5 = run_hook(
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": ".maestro/APP-101/ac-01-pay.yaml",
                        "Append": True,
                        "Content": "- tapOn: 'Confirm'\n",
                    },
                }
            }
        )
        self.assertEqual(rc5, 0)
        self.assertEqual(out5["decision"], "allow")

    def test_standalone_copy_without_session_transcript_fails_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            isolated_hook = pathlib.Path(tmp) / "hooks" / "ios-guard.py"
            isolated_hook.parent.mkdir(parents=True)
            isolated_hook.write_text(HOOK_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")

            proc1 = subprocess.run(
                [sys.executable, str(isolated_hook)],
                input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo ok"}}),
                capture_output=True,
                text=True,
                cwd=tmp,
                timeout=5,
            )
            self.assertEqual(proc1.returncode, 0, msg=proc1.stderr)
            self.assertEqual(json.loads(proc1.stdout)["hookSpecificOutput"]["permissionDecision"], "allow")

            env = os.environ.copy()
            env["SUITE_RUNNER_ALLOW_HEADLESS"] = "0"
            proc2 = subprocess.run(
                [sys.executable, str(isolated_hook)],
                input=json.dumps(
                    {
                        "tool_name": "Bash",
                        "tool_input": {"command": "python3 suite-runner.py .maestro/APP-1/ --headless"},
                    }
                ),
                capture_output=True,
                text=True,
                env=env,
                cwd=tmp,
                timeout=5,
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            self.assertEqual(json.loads(proc2.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_protected_branch_push_guard_blocks_protected_and_allows_feature_or_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "CI"], cwd=repo, check=True)
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

            # 1) Implicit `git push` while checked out on `main` -> deny
            rc1, out1 = run_hook(
                {"tool_name": "Bash", "tool_input": {"command": "git push"}},
                cwd=repo,
            )
            self.assertEqual(rc1, 0)
            self.assertEqual(out1["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("[protected-branch-push-guard]", out1["hookSpecificOutput"]["permissionDecisionReason"])

            # 2) Explicit refspec to release/* -> deny
            rc2, out2 = run_hook(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin HEAD:release/2.1.0"}}},
                cwd=repo,
            )
            self.assertEqual(rc2, 0)
            self.assertEqual(out2["decision"], "deny")
            self.assertIn("release/2.1.0", out2["reason"])

            # 3) Dry-run push on main and feature branch push -> allow
            rc3, out3 = run_hook(
                {"tool_name": "Bash", "tool_input": {"command": "git push --dry-run origin main"}},
                cwd=repo,
            )
            self.assertEqual(rc3, 0)
            self.assertEqual(out3["hookSpecificOutput"]["permissionDecision"], "allow")

            rc4, out4 = run_hook(
                {"tool_name": "Bash", "tool_input": {"command": "git push -u origin bugfix/PAY-101-crash"}},
                cwd=repo,
            )
            self.assertEqual(rc4, 0)
            self.assertEqual(out4["hookSpecificOutput"]["permissionDecision"], "allow")


if __name__ == "__main__":
    unittest.main()
