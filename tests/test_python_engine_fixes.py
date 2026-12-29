from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "ios-test-runner" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


init_worktree = _load_module("init_worktree_mod", REPO_ROOT / "scripts" / "init_worktree.py")
queue_monitor = _load_module(
    "queue_monitor_mod", REPO_ROOT / "skills" / "ios-flow-queue" / "scripts" / "queue-monitor.py"
)
device_mod = _load_module("device_test_mod", SCRIPTS_DIR / "device.py")
session_transcript = _load_module("session_transcript", SCRIPTS_DIR / "session_transcript.py")
token_usage = _load_module("token_usage_mod", SCRIPTS_DIR / "token-usage.py")


class TestWorktreeBranchNaming(unittest.TestCase):
    def test_resolve_branch_name_aligns_with_ios_flow_bug_and_ios_flow_task(self):
        self.assertEqual(init_worktree.resolve_branch_name("PAY-101", ticket_type="bug"), "bugfix/PAY-101")
        self.assertEqual(
            init_worktree.resolve_branch_name("PAY-101", ticket_type="bug", slug="Crash on Checkout!"),
            "bugfix/PAY-101-crash-on-checkout",
        )
        self.assertEqual(
            init_worktree.resolve_branch_name("PAY-101", ticket_type="bug", slug="pay-101-null-token"),
            "bugfix/PAY-101-null-token",
        )
        self.assertEqual(
            init_worktree.resolve_branch_name("APP-105", ticket_type="task", slug="voucher-sheet"),
            "feat/APP-105-voucher-sheet",
        )
        self.assertEqual(init_worktree.resolve_branch_name("APP-105"), "feat/APP-105")
        self.assertEqual(init_worktree.resolve_branch_name("BUG-404"), "bugfix/BUG-404")
        self.assertEqual(
            init_worktree.resolve_branch_name("APP-105", branch="hotfix/APP-105-urgent"),
            "hotfix/APP-105-urgent",
        )

    def test_queue_monitor_parse_init_spec(self):
        self.assertEqual(queue_monitor.parse_init_spec("PAY-101"), ("PAY-101", []))
        self.assertEqual(queue_monitor.parse_init_spec("bug:PAY-101"), ("PAY-101", ["--type", "bug"]))
        self.assertEqual(
            queue_monitor.parse_init_spec("bug:PAY-101:checkout-crash"),
            ("PAY-101", ["--type", "bug", "--slug", "checkout-crash"]),
        )
        self.assertEqual(
            queue_monitor.parse_init_spec("APP-105:task:voucher-sheet"),
            ("APP-105", ["--type", "task", "--slug", "voucher-sheet"]),
        )
        self.assertEqual(
            queue_monitor.parse_init_spec("PAY-101=bugfix/PAY-101-custom"),
            ("PAY-101", ["-b", "bugfix/PAY-101-custom"]),
        )

    def test_init_worktree_cli_creates_standardized_git_branches(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "CI"], cwd=repo, check=True)
            (repo / "README.md").write_text("init\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "init_worktree.py"),
                    "PAY-101",
                    "--type",
                    "bug",
                    "--slug",
                    "double-charge",
                ],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            )
            b1 = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=repo / ".worktrees" / "PAY-101",
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(b1, "bugfix/PAY-101-double-charge")

            subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "scripts" / "init-worktree.sh"),
                    "APP-105",
                    "--type",
                    "task",
                    "--slug",
                    "voucher",
                ],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            )
            b2 = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=repo / ".worktrees" / "APP-105",
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(b2, "feat/APP-105-voucher")


class TestDeviceMultiSimulatorAndPorts(unittest.TestCase):
    SIM_A = "AAAAAAAA-1111-4111-8111-111111111111"
    SIM_B = "BBBBBBBB-2222-4222-8222-222222222222"
    SIM_C = "CCCCCCCC-3333-4333-8333-333333333333"

    def setUp(self):
        device_mod.TARGET_UDID = None
        device_mod.EXPLICIT_DRIVER_PORT = None
        device_mod._RESOLVED_UDID = None

    def test_parse_cli_args_accepts_device_and_driver_port_anywhere(self):
        udid, port, rest = device_mod.parse_cli_args(["--device", self.SIM_A, "check", "spec.tsv"])
        self.assertEqual(udid, self.SIM_A)
        self.assertIsNone(port)
        self.assertEqual(rest, ["check", "spec.tsv"])

        udid2, port2, rest2 = device_mod.parse_cli_args(
            ["nodes", "btn_pay", "-s", self.SIM_B, "--driver-port=22095"]
        )
        self.assertEqual(udid2, self.SIM_B)
        self.assertEqual(port2, 22095)
        self.assertEqual(rest2, ["nodes", "btn_pay"])

    def test_resolve_device_udid_blocks_ambiguous_multi_simulator_without_flag(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SIMULATOR_UDID", None)
            with mock.patch.object(device_mod, "list_booted_simulators", return_value=[self.SIM_A, self.SIM_B]):
                with self.assertRaises(SystemExit) as ctx:
                    device_mod.resolve_device_udid()
                self.assertIn("multiple booted iOS Simulators", str(ctx.exception))

            with mock.patch.object(device_mod, "list_booted_simulators", return_value=[self.SIM_B]):
                self.assertEqual(device_mod.resolve_device_udid(), self.SIM_B)

            self.assertEqual(device_mod.resolve_device_udid(self.SIM_A), self.SIM_A)

    def test_resolve_driver_host_port_and_maestro_hierarchy_cmd(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MAESTRO_DRIVER_HOST_PORT", None)
            booted = [self.SIM_A, self.SIM_B, self.SIM_C]

            self.assertEqual(device_mod.resolve_driver_host_port(self.SIM_A, booted_udids=booted), 22087)
            self.assertEqual(device_mod.resolve_driver_host_port(self.SIM_B, booted_udids=booted), 22088)
            self.assertEqual(device_mod.resolve_driver_host_port(self.SIM_C, booted_udids=booted), 22089)

            # Single simulator keeps default CLI without --driver-host-port
            cmd_single = device_mod.maestro_hierarchy_cmd(self.SIM_A, booted_udids=[self.SIM_A])
            self.assertEqual(cmd_single[1:], ["--device", self.SIM_A, "hierarchy"])

            # Second simulator automatically isolates its XCTest driver port
            cmd_second = device_mod.maestro_hierarchy_cmd(self.SIM_B, booted_udids=booted)
            self.assertEqual(
                cmd_second[1:],
                ["--driver-host-port", "22088", "--device", self.SIM_B, "hierarchy"],
            )

            # Explicit --driver-port always passes --driver-host-port
            device_mod.EXPLICIT_DRIVER_PORT = 22099
            cmd_explicit = device_mod.maestro_hierarchy_cmd(self.SIM_A, booted_udids=[self.SIM_A])
            self.assertEqual(
                cmd_explicit[1:],
                ["--driver-host-port", "22099", "--device", self.SIM_A, "hierarchy"],
            )


class TestAntigravitySubagentTokensAndSharedTranscript(unittest.TestCase):
    def _write_jsonl(self, path: pathlib.Path, entries: list[dict]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")

    def test_antigravity_subagent_token_discovery_and_report(self):
        parent_id = "11111111-1111-4111-8111-111111111111"
        qc_id = "22222222-2222-4222-8222-222222222222"
        rev_id = "33333333-3333-4333-8333-333333333333"
        nested_id = "44444444-4444-4444-8444-444444444444"

        with tempfile.TemporaryDirectory() as tmp:
            brain = pathlib.Path(tmp) / "brain"
            parent_t = brain / parent_id / ".system_generated" / "logs" / "transcript.jsonl"
            parent_full = brain / parent_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            qc_t = brain / qc_id / ".system_generated" / "logs" / "transcript.jsonl"
            rev_t = brain / rev_id / ".system_generated" / "logs" / "transcript.jsonl"
            nested_t = brain / nested_id / ".system_generated" / "logs" / "transcript.jsonl"

            self._write_jsonl(
                parent_t,
                [
                    {
                        "step_index": 0,
                        "type": "USER_INPUT",
                        "created_at": "2026-12-29T15:00:00Z",
                        "content": "<USER_REQUEST>Run /ios-flow-task APP-105 --headless</USER_REQUEST>",
                    },
                    {
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-12-29T15:00:05Z",
                        "input_tokens": 1000,
                        "cache_read_tokens": 500,
                        "output_tokens": 200,
                        "thinking_tokens": 50,
                        "tool_calls": [
                            {
                                "name": "invoke_subagent",
                                "args": {"Role": '"iOS QC Tester"', "TypeName": '"self"'},
                            },
                            {
                                "name": "invoke_subagent",
                                "args": {"Role": '"iOS Code Reviewer"', "TypeName": '"research"'},
                            },
                        ],
                    },
                    {
                        "step_index": 2,
                        "type": "GENERIC",
                        "created_at": "2026-12-29T15:00:06Z",
                        "content": json.dumps({"conversationId": qc_id, "status": "RUNNING"}),
                    },
                    {
                        "step_index": 3,
                        "type": "GENERIC",
                        "created_at": "2026-12-29T15:00:06Z",
                        "content": "<truncated>",
                        "truncated_fields": ["content"],
                    },
                ],
            )
            self._write_jsonl(
                parent_full,
                [
                    {
                        "step_index": 3,
                        "type": "GENERIC",
                        "created_at": "2026-12-29T15:00:06Z",
                        "content": f"Subagent started at conversation://{rev_id}",
                    }
                ],
            )
            self._write_jsonl(
                qc_t,
                [
                    {
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-12-29T15:01:00Z",
                        "input_tokens": 4000,
                        "cache_read_tokens": 2000,
                        "output_tokens": 600,
                        "tool_calls": [
                            {"name": "invoke_subagent", "args": {"Role": "Nested Helper", "TypeName": "research"}}
                        ],
                    },
                    {
                        "step_index": 2,
                        "type": "GENERIC",
                        "created_at": "2026-12-29T15:01:02Z",
                        "content": f"conversationId: {nested_id}",
                    },
                ],
            )
            self._write_jsonl(
                rev_t,
                [
                    {
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-12-29T15:02:00Z",
                        "input_tokens": 3000,
                        "cache_read_tokens": 1000,
                        "output_tokens": 400,
                    }
                ],
            )
            self._write_jsonl(
                nested_t,
                [
                    {
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-12-29T15:01:30Z",
                        "input_tokens": 500,
                        "cache_read_tokens": 0,
                        "output_tokens": 100,
                    }
                ],
            )

            intent_re = re.compile(r"(--headless|--no-terminal|\bheadless\b)", re.IGNORECASE)
            with mock.patch.dict(os.environ, {"SUITE_RUNNER_ALLOW_HEADLESS": "0"}, clear=False):
                self.assertTrue(
                    session_transcript.user_requested_headless(intent_re, explicit_path=str(parent_t))
                )

            subs = session_transcript.discover_antigravity_subagents(str(parent_t))
            self.assertEqual(len(subs), 3)
            labels = [lbl for lbl, _ in subs]
            self.assertTrue(any("ios-qc-tester" in l for l in labels), labels)
            self.assertTrue(any("ios-code-reviewer" in l for l in labels), labels)
            self.assertTrue(any("nested-helper" in l for l in labels), labels)

            mark_file = pathlib.Path(tmp) / "token-start.json"
            report_file = pathlib.Path(tmp) / "token-usage.md"
            mark_file.write_text(
                json.dumps(
                    {
                        "file": str(parent_t),
                        "since": "2026-12-29T15:00:00Z",
                        "fmt": "antigravity",
                        "start_ctx": 1500,
                        "created_at": "2026-12-29T15:00:00Z",
                    }
                ),
                encoding="utf-8",
            )
            orig_mark = token_usage.MARK
            token_usage.MARK = str(mark_file)
            try:
                token_usage.cmd_report(str(report_file))
            finally:
                token_usage.MARK = orig_mark

            report_md = report_file.read_text(encoding="utf-8")
            self.assertIn("| Input, uncached | 8,500 |", report_md)
            self.assertIn("| Input, cache read | 3,500 |", report_md)
            self.assertIn("| Output (incl. 50 thinking) | 1,300 |", report_md)
            self.assertIn("3 agent(s), 3 calls", report_md)


if __name__ == "__main__":
    unittest.main()
