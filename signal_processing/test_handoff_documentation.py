"""Regression tests for the always-handoff-ready Stage 3 project documentation."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class HandoffDocumentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.roadmap = (ROOT / "docs" / "synthetic-validation-roadmap.md").read_text(encoding="utf-8")
        cls.noise_guide = (ROOT / "docs" / "stage3-noise-budget.md").read_text(encoding="utf-8")
        cls.startup_guide = (ROOT / "docs" / "stage3-ads9324-startup-sample-alignment.md").read_text(encoding="utf-8")

    def test_main_status_records_pr127_post_merge_validation(self):
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("first fifteen Stage 3 increments", status)
        self.assertIn("PR #127 merged to", status)
        self.assertIn("post-merge workflow [#494]", status)
        self.assertIn("passed all 59 steps", status)

    def test_pr128_is_completed_after_post_merge_main_validation(self):
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("PR #128 merged to", status)
        self.assertIn("exact-head run [#493]", status)
        self.assertIn("post-merge `main` run [#570]", status)
        self.assertIn("first fifteen Stage 3 increments are completed", status)
        self.assertIn("d558c6272b958f2e5a7ca00f465318a1a6c43802135c91fc96da2e70df869a6b", status)

        heading = next(line for line in self.roadmap.splitlines() if line.startswith("**Fifteenth increment"))
        self.assertIn("completed on main in PR #128", heading)
        self.assertIn("Post-merge `main` run [#570]", self.roadmap)
        self.assertNotIn("post-merge main validation pending", heading)
        self.assertIn("Establish a numeric noise acceptance threshold only after minimum string signal", self.roadmap)

    def test_fourteenth_increment_is_completed_and_sixteenth_is_in_progress(self):
        lines = self.roadmap.splitlines()
        fourteenth = next(line for line in lines if line.startswith("**Fourteenth increment"))
        sixteenth = next(line for line in lines if line.startswith("**Sixteenth increment"))
        self.assertIn("completed on main", fourteenth)
        self.assertIn("pending approval in draft PR #132", sixteenth)
        self.assertIn("stage3/ads9324-startup-sample-alignment", sixteenth)
        self.assertIn("updated PR-head run [#611]", self.roadmap)
        self.assertIn("passed all 65 workflow steps", self.roadmap)
        self.assertIn("combined PR #132 branch run [#649]", self.roadmap)
        self.assertIn("passed all 68 workflow steps", self.roadmap)
        self.assertIn("run [#611]", self.roadmap)
        self.assertIn("sixteenth increment is pending approval", self.roadmap)
        self.assertIn("PR #132", self.readme)
        self.assertIn("draft PR #132", self.readme)
        self.assertIn("Stage 3 remains active", self.roadmap)
        self.assertIn("Startup/sample-alignment exact-head run #611", self.startup_guide)
        self.assertIn("combined PR #132 branch run [#649]", self.startup_guide)
        self.assertNotIn("Run [#539]", self.startup_guide)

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


    def test_seventeenth_increment_static_dynamic_field_envelope_is_documented(self):
        self.assertIn("merged into the PR #132 branch", self.readme)
        self.assertIn("ads9324_static_dynamic_field_envelope_study.py", self.readme)
        self.assertIn("stage3-ads9324-static-dynamic-field-envelope.md", self.readme)
        self.assertIn("Seventeenth increment (pending approval as part of draft PR #132", self.roadmap)
        self.assertIn("31,104 split-field rows", self.roadmap)
        self.assertIn("combined branch run [#649]", self.roadmap)
        self.assertIn("passed all 68 workflow steps", self.roadmap)
        self.assertIn("uniformly to all nine observations", self.roadmap)
        self.assertIn("only 0.1343 V below", self.roadmap)
        self.assertIn("PR #133 is merged into the PR #132 branch", self.roadmap)
        self.assertIn("pending approval", self.roadmap)
        self.assertIn("0.904376 mT", self.roadmap)
        self.assertIn("18.071945 mT", self.roadmap)
        self.assertIn("288 sensor-output clipping cases", self.roadmap)
        self.assertIn("40 differential plus 40 common-mode ADC overrange cases", self.roadmap)
        self.assertIn("not physical acceptance", self.roadmap)
        self.assertIn("measured/FEA field-response matrix", self.roadmap)
        self.assertIn("same signed static-bias scalar is applied uniformly", self.roadmap)
        self.assertTrue((ROOT / "signal_processing" / "ads9324_static_dynamic_field_envelope_study.py").is_file())
        self.assertTrue((ROOT / "docs" / "stage3-ads9324-static-dynamic-field-envelope.md").is_file())

    def test_no_premature_stage3_exit_claim(self):
        self.assertIn("Stage 3 remains active", self.readme)
        self.assertNotIn("Stage 3 is complete", self.readme)
        self.assertIn("exit criteria have not been met", self.readme)


if __name__ == "__main__":
    unittest.main()
