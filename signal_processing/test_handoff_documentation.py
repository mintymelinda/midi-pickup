"""Regression tests for the always-handoff-ready Stage 3 project documentation."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class HandoffDocumentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.roadmap = (ROOT / "docs" / "synthetic-validation-roadmap.md").read_text(encoding="utf-8")
        cls.noise_guide = (ROOT / "docs" / "stage3-noise-budget.md").read_text(encoding="utf-8")

    def test_main_status_records_pr127_post_merge_validation(self):
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("first fourteen Stage 3 increments", status)
        self.assertIn("PR #127 merged to", status)
        self.assertIn("main workflow [#494]", status)
        self.assertIn("passed all 59 steps", status)

    def test_pr128_is_merged_but_not_completed_before_main_validation(self):
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("PR #128 merged to", status)
        self.assertIn("exact-head run [#493]", status)
        self.assertIn("Post-merge main validation for PR #128 has not yet been observed", status)
        self.assertIn("increment 15 is merged but not marked completed", status)

        heading = next(line for line in self.roadmap.splitlines() if line.startswith("**Fifteenth increment"))
        self.assertIn("merged to main in PR #128", heading)
        self.assertIn("post-merge main validation pending", heading)
        self.assertIn("do not mark completed until that validation passes", self.roadmap)

    def test_fourteenth_increment_is_completed_and_sixteenth_is_pending_approval(self):
        lines = self.roadmap.splitlines()
        fourteenth = next(line for line in lines if line.startswith("**Fourteenth increment"))
        sixteenth = next(line for line in lines if line.startswith("**Sixteenth increment"))
        self.assertIn("completed on main", fourteenth)
        self.assertIn("pending approval in PR #131", sixteenth)
        self.assertIn("stage3/ads9324-startup-sample-alignment", sixteenth)
        self.assertIn("Run [#539]", self.roadmap)
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("PR #131", status)
        self.assertIn("run [#539]", status)
        self.assertIn("Stage 3 remains active", self.roadmap)

    def test_noise_report_hashes_and_findings_are_recoverable(self):
        for digest in (
            "edb034b44eb87736395e43330c2d1b1e50923f36c1abec574a702cf060141a02",
            "14afd7eda92f5117d27ec1313e1e5ac76fb78a6d059fdcd1bb694b366f6c4307",
        ):
            self.assertIn(digest, self.noise_guide)
        self.assertIn("0.01589 mT RMS", self.noise_guide)
        self.assertIn("0.01678 mT RMS", self.noise_guide)
        self.assertIn("0.01997 mT RMS", self.noise_guide)

    def test_readme_links_to_merged_stage3_artifacts(self):
        for relative_path in (
            "signal_processing/ads9324_channel_mismatch_crosstalk_study.py",
            "docs/stage3-ads9324-channel-mismatch-crosstalk.md",
            "signal_processing/stage3_noise_budget_study.py",
            "docs/stage3-noise-budget.md",
        ):
            self.assertTrue((ROOT / relative_path).is_file(), relative_path)

    def test_no_premature_stage3_exit_claim(self):
        self.assertIn("Stage 3 remains active", self.readme)
        self.assertNotIn("Stage 3 is complete", self.readme)
        self.assertIn("exit criteria have not been met", self.readme)


if __name__ == "__main__":
    unittest.main()
