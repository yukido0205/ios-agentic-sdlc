import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.render_claude_agent import render_claude_agent


class RenderClaudeAgentTests(unittest.TestCase):
    def test_ios_code_reviewer_renders_read_only_claude_frontmatter(self) -> None:
        src = (REPO_ROOT / "agents" / "ios-code-reviewer.md").read_text(encoding="utf-8")
        rendered = render_claude_agent(src)

        self.assertIn("name: ios-code-reviewer\n", rendered)
        self.assertIn("tools: Read, Glob, Grep, Bash\n", rendered)
        self.assertIn("disallowedTools: Write, Edit, MultiEdit\n", rendered)
        self.assertNotIn("subagent:", rendered)
        self.assertIn("# iOS Code Reviewer — Independent Production-Impact & Requirement Auditor", rendered)
        self.assertIn("2-Pass Review Protocol", rendered)
        self.assertIn("Layer-by-Layer Unit Test Coverage Gate", rendered)
        self.assertIn("Concurrency, State Leakage & Silent Failures Audit", rendered)
        self.assertIn("Anti-Dismissal Rule", rendered)
        self.assertIn("Shared Stream Publisher & Cascading Subscriber Audit", rendered)
        self.assertIn("State Trace Table", rendered)

    def test_ios_qc_tester_renders_maestro_mcp_and_write_tools(self) -> None:
        src = (REPO_ROOT / "agents" / "ios-qc-tester.md").read_text(encoding="utf-8")
        # Canonical agent stays provider-agnostic (no Claude-specific model pinned)
        self.assertNotIn("\nmodel:", src)
        rendered = render_claude_agent(src)

        self.assertIn("name: ios-qc-tester\n", rendered)
        self.assertIn("model: sonnet\n", rendered)
        self.assertIn(
            "tools: Read, Glob, Grep, Edit, MultiEdit, Write, Bash, "
            "mcp__maestro__list_devices, mcp__maestro__inspect_screen, "
            "mcp__maestro__run, mcp__maestro__cheat_sheet\n",
            rendered,
        )
        self.assertNotIn("disallowedTools:", rendered)
        self.assertIn("# iOS QC Tester — Independent Doc-Driven Test Author & Executor", rendered)
        self.assertIn("Concurrency & Fault-Injection Playbook (3 Tiers)", rendered)
        self.assertIn("Unit-Test-Delegated", rendered)
        self.assertIn("PASS_WITH_GAPS", rendered)
        self.assertIn("Bugfix-Scoped QC", rendered)
        self.assertIn("Data-Mismatch Stop Rule", rendered)

    def test_install_sh_installs_and_uninstalls_agents_and_hooks_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            res = subprocess.run(
                [str(REPO_ROOT / "install.sh"), "--project", str(tmp_path), "--target", "all"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)

            agy_reviewer = tmp_path / ".agents" / "agents" / "ios-code-reviewer.md"
            agy_qc = tmp_path / ".agents" / "agents" / "ios-qc-tester.md"
            agy_hooks = tmp_path / ".agents" / "hooks.json"
            claude_reviewer = tmp_path / ".claude" / "agents" / "ios-code-reviewer.md"
            claude_qc = tmp_path / ".claude" / "agents" / "ios-qc-tester.md"
            claude_settings = tmp_path / ".claude" / "settings.local.json"

            self.assertTrue(agy_reviewer.is_symlink())
            self.assertTrue(agy_qc.is_symlink())
            self.assertTrue(agy_hooks.exists())
            self.assertTrue(claude_reviewer.is_file() and not claude_reviewer.is_symlink())
            self.assertTrue(claude_qc.is_file() and not claude_qc.is_symlink())
            self.assertTrue(claude_settings.is_file())
            self.assertFalse((tmp_path / "scripts").exists())  # opt-in via --with-root-scripts

            settings_data = json.loads(claude_settings.read_text(encoding="utf-8"))
            self.assertIn("PreToolUse", settings_data.get("hooks", {}))
            self.assertIn("disallowedTools: Write, Edit, MultiEdit", claude_reviewer.read_text(encoding="utf-8"))
            self.assertIn("mcp__maestro__inspect_screen", claude_qc.read_text(encoding="utf-8"))

            unres = subprocess.run(
                [str(REPO_ROOT / "install.sh"), "--project", str(tmp_path), "--uninstall"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(unres.returncode, 0, msg=unres.stdout + unres.stderr)
            self.assertFalse(agy_reviewer.exists())
            self.assertFalse(claude_reviewer.exists())
            self.assertFalse(claude_qc.exists())
            settings_after = json.loads(claude_settings.read_text(encoding="utf-8"))
            self.assertNotIn("hooks", settings_after)

    def test_install_sh_stealth_mode_creates_external_workdir_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            fake_home = tmp_path / "home"
            fake_home.mkdir()
            (fake_home / ".gitignore_global").write_text(".DS_Store\n", encoding="utf-8")

            fake_repo = tmp_path / "StealthSampleApp"
            fake_repo.mkdir()
            env = {**subprocess.os.environ, "HOME": str(fake_home)}
            subprocess.run(["git", "init", "-q"], cwd=fake_repo, env=env, check=True)
            subprocess.run(
                ["git", "config", "--global", "core.excludesfile", str(fake_home / ".gitignore_global")],
                env=env,
                check=True,
            )

            try:
                res = subprocess.run(
                    [str(REPO_ROOT / "install.sh"), "--project", str(fake_repo), "--stealth"],
                    capture_output=True,
                    text=True,
                    env=env,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
                self.assertTrue((fake_repo / ".agents" / "rules" / "ios-sdlc-workdir.md").is_symlink())
                self.assertIn("# >>> ios-agentic-sdlc >>>", (fake_home / ".gitignore_global").read_text(encoding="utf-8"))

                unres = subprocess.run(
                    [str(REPO_ROOT / "install.sh"), "--project", str(fake_repo), "--stealth", "--uninstall"],
                    capture_output=True,
                    text=True,
                    env=env,
                    check=False,
                )
                self.assertEqual(unres.returncode, 0, msg=unres.stdout + unres.stderr)
                self.assertNotIn("# >>> ios-agentic-sdlc >>>", (fake_home / ".gitignore_global").read_text(encoding="utf-8"))
            finally:
                work_sample = REPO_ROOT / "work" / "StealthSampleApp"
                if work_sample.exists():
                    import shutil
                    shutil.rmtree(work_sample)


if __name__ == "__main__":
    unittest.main()
