from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from watchers.comment_classifier import classify_comment, filter_and_classify_threads


class CommentClassifierTests(unittest.TestCase):
    def test_classify_ios_block_warning_and_info_tiers(self):
        c_block = classify_comment("Force-unwrap here triggers Unexpectedly found nil crash when cart is empty.")
        self.assertEqual(c_block["severity"], "BLOCK")
        self.assertTrue(c_block["requires_claim_check"])

        c_reentrancy = classify_comment("Actor reentrancy across await allows duplicate token refresh tasks.")
        self.assertEqual(c_reentrancy["severity"], "BLOCK")

        c_warn = classify_comment("Consider adding a Swift Testing unit test and accessibilityIdentifier for timeout fallback.")
        self.assertEqual(c_warn["severity"], "WARNING")
        self.assertTrue(c_warn["requires_claim_check"])

        # Explicit `nit:` stays INFO even inside a GitLab resolvable/blocking thread
        c_nit = classify_comment("nit: rename `tmpVal` to `discountedTotal` if you touch this again", is_blocking_thread=True)
        self.assertEqual(c_nit["severity"], "INFO")
        self.assertFalse(c_nit["requires_claim_check"])

        c_question = classify_comment("Why did we pick @Observable over ObservableObject here?")
        self.assertEqual(c_question["severity"], "INFO")

    def test_filter_skips_resolved_bots_and_self_reply_loops(self):
        threads = [
            {
                "discussion_id": "d-resolved",
                "resolved": True,
                "is_blocking": False,
                "file_path": "CheckoutViewModel.swift",
                "line": 10,
                "notes": [{"id": "1", "author": "reviewer1", "body": "Must fix crash", "system": False}],
            },
            {
                "discussion_id": "d-bot",
                "resolved": False,
                "is_blocking": False,
                "file_path": "",
                "line": None,
                "notes": [{"id": "2", "author": "github-actions[bot]", "body": "IPA size report", "system": False}],
            },
            {
                "discussion_id": "d-already-replied",
                "resolved": False,
                "is_blocking": True,
                "file_path": "AuthRefresher.swift",
                "line": 22,
                "notes": [
                    {"id": "3a", "author": "reviewer1", "body": "Possible race condition here", "system": False},
                    {"id": "3b", "author": "hieudo", "body": "Guarded by actor inFlightTask on line 18.", "system": False},
                ],
            },
            {
                "discussion_id": "d-followup",
                "resolved": False,
                "is_blocking": True,
                "file_path": "AuthRefresher.swift",
                "line": 30,
                "notes": [
                    {"id": "4a", "author": "hieudo", "body": "Updated.", "system": False},
                    {"id": "4b", "author": "reviewer1", "body": "[BLOCK] Retain cycle in Combine sink closure!", "system": False},
                ],
            },
            {
                "discussion_id": "d-info",
                "resolved": False,
                "is_blocking": False,
                "file_path": "PriceFormatter.swift",
                "line": 5,
                "notes": [{"id": "5a", "author": "reviewer2", "body": "fyi: nice clean extraction!", "system": False}],
            },
        ]

        out = filter_and_classify_threads(
            threads,
            current_users={"hieudo", "hieu@company.com"},
            ignore_bots={"gitlab-bot"},
        )
        self.assertEqual([x["discussion_id"] for x in out], ["d-followup", "d-info"])
        self.assertEqual(out[0]["severity"], "BLOCK")
        self.assertEqual(out[0]["note_id"], "4b")
        self.assertEqual(out[1]["severity"], "INFO")


if __name__ == "__main__":
    unittest.main()
