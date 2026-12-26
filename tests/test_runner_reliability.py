import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "ios-test-runner" / "scripts"))
import flow_metadata  # noqa: E402
import run_checkpoint  # noqa: E402
import terminal_launch  # noqa: E402

class FlowMetadataTests(unittest.TestCase):
    def _meta(self, content: str, rel: str = "EPIC/01-saved-contacts/ac-01-shows-list.yaml"):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / rel
            path.parent.mkdir(parents=True)
            path.write_text(content, encoding="utf-8")
            return flow_metadata.parse_flow_metadata(str(path))

    def test_yaml_name_wins_over_comments_and_drops_ac_prefix(self):
        meta = self._meta('# AC-01: Comment title\nappId: x\nname: "AC-01 Saved Contacts lists bookmarked entries"\n---\n')
        self.assertEqual(meta["ac"], "AC-01")
        self.assertEqual(meta["title"], "Saved Contacts lists bookmarked entries")

    def test_unquoted_name_with_trailing_comment(self):
        meta = self._meta("appId: x\nname: Lists saved contacts  # smoke\n---\n")
        self.assertEqual(meta["title"], "Lists saved contacts")

    def test_name_inside_flow_body_is_ignored(self):
        meta = self._meta("appId: x\n---\n- launchApp\n- evalScript:\n    name: nope\n")
        self.assertEqual(meta["title"], "Shows List")

    def test_metadata_comments_never_become_the_title(self):
        meta = self._meta("# Precondition: signed in\n# Account Requirement: >= 1 saved contact\n# Target App: x\nappId: x\n---\n",
                          rel="EPIC/01-x/_helper.yaml")
        self.assertEqual(meta["title"], "_helper.yaml")

    def test_comment_ac_title_and_tags_still_parse(self):
        meta = self._meta("# AC-02: Search filters by name — PRD §3 @smoke\nappId: x\n---\n")
        self.assertEqual(meta["ac"], "AC-02")
        self.assertIn("Search filters by name", meta["title"])
        self.assertIn("@smoke", meta["tags"])
        self.assertEqual(meta["step_title"], "01: Saved Contacts")

    def test_smoke_flow_title_from_yaml_name_header(self):
        meta = self._meta(
            "# AC-01: Welcome screen\n"
            "appId: com.example.app\n"
            'name: "AC-01 A fresh launch shows the Welcome screen with Get Started"\n'
            "---\n"
            "- launchApp\n",
            rel="KIT-SMOKE/01-welcome/ac-01-welcome-shows-get-started.yaml",
        )
        self.assertEqual(meta["title"], "A fresh launch shows the Welcome screen with Get Started")


class CheckpointCountTests(unittest.TestCase):
    def test_resume_counts_come_from_active_completed_entries(self):
        data = {"passed": 5, "failed": 3, "completed": {
            "a.yaml": {"status": "PASSED"}, "b.yaml": {"status": "FAILED"}, "old.yaml": {"status": "FAILED"}}}
        self.assertEqual(run_checkpoint.recompute_counts(data, {"a.yaml", "b.yaml", "c.yaml"}), (1, 1))
        data["completed"]["b.yaml"] = {"status": "PASSED"}  # failed last time, passes now: counted once
        self.assertEqual(run_checkpoint.recompute_counts(data, {"a.yaml", "b.yaml", "c.yaml"}), (2, 0))
        self.assertEqual((data["passed"], data["failed"]), (2, 0))

    def test_summary_lists_only_active_flows_and_overlay_rule(self):
        data = {"completed": {
            "a.yaml": {"status": "PASSED", "ac": "AC-01", "title": "A", "duration": 3, "overlay_dismissed": "promo"},
            "old.yaml": {"status": "FAILED", "ac": "AC-09", "title": "Old", "duration": 1}}}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "summary.md"
            run_checkpoint.write_summary(out, data, {"a.yaml"}, header="## Run\n\n")
            text = out.read_text(encoding="utf-8")
        self.assertIn("(overlay: `promo`)", text)
        self.assertNotIn("AC-09", text)
        json.dumps(data)  # checkpoint stays serializable


class TerminalRetryTests(unittest.TestCase):
    def _run(self, wait_results):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(terminal_launch, "LAUNCHER_DIR", Path(tmp)), \
                mock.patch.object(terminal_launch, "dispatch", return_value=True) as dispatch, \
                mock.patch.object(terminal_launch, "wait_for_child", side_effect=wait_results), \
                redirect_stdout(io.StringIO()):
            res = terminal_launch.launch_and_wait("echo hi", tmp, "banner", "iOS Test Monitor [X]", {}, True,
                                                  prefer_new=False, timeout_s=5, startup_grace_s=0.1)
            launchers = [Path(c.args[1].split(" ", 1)[1]) for c in dispatch.call_args_list]
            stale_left = [p for p in launchers[:-1] if p.exists()]
        return res, [c.args[2] for c in dispatch.call_args_list], stale_left

    def test_stalled_reused_tab_retries_once_in_new_window(self):
        res, force_new, stale_left = self._run([(1, "no start", False), (0, "🏁 COMPLETED", True)])
        self.assertEqual(res, (True, 0, "🏁 COMPLETED", True))
        self.assertEqual(force_new, [False, True])
        self.assertEqual(stale_left, [])  # stale launcher removed so the old tab cannot start a duplicate run

    def test_no_retry_when_child_started(self):
        res, force_new, _ = self._run([(1, "failed", True)])
        self.assertEqual(res, (True, 1, "failed", True))
        self.assertEqual(force_new, [False])

    def test_gives_up_after_second_stall(self):
        res, force_new, _ = self._run([(1, "a", False), (1, "b", False)])
        self.assertEqual(res, (True, 1, "b", False))
        self.assertEqual(force_new, [False, True])


if __name__ == "__main__":
    unittest.main()
