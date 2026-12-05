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
        cls.field_guide = (ROOT / "docs" / "stage3-ads9324-static-dynamic-field-envelope.md").read_text(encoding="utf-8")
        cls.map_contract_guide = (ROOT / "docs" / "stage3-magnetic-field-map-contract.md").read_text(encoding="utf-8")
        cls.field_map_envelope_guide = (ROOT / "docs" / "stage3-field-map-envelope-integration.md").read_text(encoding="utf-8")
        cls.field_response_hessian_guide = (ROOT / "docs" / "stage3-field-response-hessian-envelope.md").read_text(encoding="utf-8")

    def test_main_status_records_stage3_post_merge_validation(self):
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("first twenty Stage 3 increments are merged and completed", status)
        self.assertIn("PR #132 merged as `b0d74bd`", status)
        self.assertIn("post-merge run [#656]", status)
        self.assertIn("passed all 68 steps", status)
        self.assertIn("Stage 3 remains active", status)
        self.assertIn("PR #136 merged as `af86d29`", status)
        self.assertIn("PR #138 merged as `64055ad`", status)
        self.assertIn("Post-merge `main` validation run [#865]", status)
        self.assertIn("passed all 77 steps on merge commit `64055ad`", status)
        self.assertIn("Post-merge `main` run [#740]", status)
        self.assertIn("passed all 74 steps on merge commit `af86d29`", status)
        self.assertNotIn("pending approval in draft PR #132", status)

    def test_prior_noise_budget_evidence_remains_recoverable(self):
        heading = next(line for line in self.roadmap.splitlines() if line.startswith("**Fifteenth increment"))
        self.assertIn("completed on main in PR #128", heading)
        self.assertIn("Post-merge `main` run [#570]", self.roadmap)
        for digest in (
            "edb034b44eb87736395e43330c2d1b1e50923f36c1abec574a702cf060141a02",
            "14afd7eda92f5117d27ec1313e1e5ac76fb78a6d059fdcd1bb694b366f6c4307",
        ):
            self.assertIn(digest, self.noise_guide)
        self.assertIn("0.01589 mT RMS", self.noise_guide)
        self.assertIn("0.01678 mT RMS", self.noise_guide)
        self.assertIn("0.01997 mT RMS", self.noise_guide)

    def test_sixteenth_and_seventeenth_increments_are_completed_on_main(self):
        lines = self.roadmap.splitlines()
        sixteenth = next(line for line in lines if line.startswith("**Sixteenth increment"))
        seventeenth = next(line for line in lines if line.startswith("**Seventeenth increment"))
        self.assertIn("completed on `main`", sixteenth)
        self.assertIn("completed on `main`", seventeenth)
        self.assertIn("run [#656]", sixteenth)
        self.assertIn("run [#656]", seventeenth)
        self.assertIn("passed all 68 workflow steps", self.roadmap)
        self.assertIn("Increments 16 and 17 are both merged and completed on `main`", self.roadmap)
        self.assertIn("Completed on `main` in PR #132", self.startup_guide)
        self.assertIn("post-merge `main` run #656", self.startup_guide)
        self.assertIn("Completed on `main` in PR #132", self.field_guide)
        self.assertIn("post-merge `main` run [#656]", self.field_guide)

    def test_readme_links_to_stage3_evidence_and_contract(self):
        for relative_path in (
            "signal_processing/ads9324_channel_mismatch_crosstalk_study.py",
            "docs/stage3-ads9324-channel-mismatch-crosstalk.md",
            "signal_processing/stage3_noise_budget_study.py",
            "docs/stage3-noise-budget.md",
            "signal_processing/ads9324_startup_sample_alignment_study.py",
            "signal_processing/ads9324_static_dynamic_field_envelope_study.py",
            "signal_processing/magnetic_field_map_contract.py",
            "signal_processing/test_magnetic_field_map_contract.py",
            "signal_processing/build_magnetic_field_map_contract_package.py",
            "signal_processing/test_magnetic_field_map_contract_package.py",
            "hardware/magnetic-model/field-response-input.schema.json",
            "hardware/magnetic-model/field-response-validation.schema.json",
            "hardware/magnetic-model/field-response-hessian-bound.schema.json",
            "docs/stage3-field-response-hessian-envelope.md",
            "signal_processing/field_response_hessian_envelope.py",
            "signal_processing/test_field_response_hessian_envelope.py",
            "signal_processing/build_field_response_hessian_envelope_package.py",
            "signal_processing/test_field_response_hessian_envelope_package.py",
            "docs/stage3-field-map-linearity-audit.md",
            "signal_processing/magnetic_field_map_validation.py",
            "signal_processing/test_magnetic_field_map_validation.py",
            "signal_processing/build_magnetic_field_map_validation_package.py",
            "signal_processing/test_magnetic_field_map_validation_package.py",
            "docs/stage3-magnetic-field-map-contract.md",
        ):
            self.assertTrue((ROOT / relative_path).is_file(), relative_path)
        self.assertIn("stage3-magnetic-field-map-contract.md", self.readme)
        self.assertIn("stage3-field-map-linearity-audit.md", self.readme)
        self.assertIn("field-response-validation.schema.json", self.readme)
        self.assertIn("field-response-hessian-bound.schema.json", self.readme)
        self.assertIn("stage3-field-response-hessian-envelope.md", self.readme)
        self.assertIn("test_magnetic_field_map_contract_package.py", self.readme)
        self.assertIn("stage3-magnetic-field-map-contract-review-package", self.readme)
        self.assertTrue((ROOT / "signal_processing" / "magnetic_field_map_envelope.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_magnetic_field_map_envelope.py").is_file())
        self.assertTrue((ROOT / "docs" / "stage3-field-map-envelope-integration.md").is_file())
        self.assertTrue((ROOT / "signal_processing" / "build_magnetic_field_map_envelope_package.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_magnetic_field_map_envelope_package.py").is_file())

    def test_seventeenth_increment_retains_gaussian_proxy_limitations(self):
        self.assertIn("0.904376 mT", self.roadmap)
        self.assertIn("18.071945 mT", self.roadmap)
        self.assertIn("only 0.1343 V below", self.roadmap)
        self.assertIn("288 sensor-output clipping cases", self.roadmap)
        self.assertIn("40 differential plus 40 common-mode ADC overrange cases", self.roadmap)
        self.assertIn("same signed static-bias scalar is applied uniformly", self.roadmap)
        self.assertIn("not a field solver", self.field_guide)

    def test_eighteenth_increment_contract_is_merged_and_bounded(self):
        heading = next(line for line in self.roadmap.splitlines() if line.startswith("**Eighteenth increment"))
        self.assertIn("merged to `main` in PR #134 as `42ad49a`", heading)
        self.assertIn("strict schema", self.roadmap)
        self.assertIn("exact-head run #677 passed all 71 workflow steps", self.roadmap)
        self.assertIn("post-merge `main` run [#683]", heading)
        self.assertIn("passed all 71 workflow steps", heading)
        self.assertIn("aeef3578cef40a90ede249e155928b8001f1a6bc5986f2a34366a1b3d8dc829e", self.roadmap)
        self.assertIn("Run [#677]", self.map_contract_guide)
        self.assertIn("merged to `main` in PR #134 as `42ad49a`", self.map_contract_guide)
        self.assertIn("post-merge `main` run [#683]", self.map_contract_guide)
        self.assertIn("passed all 71 workflow steps", self.map_contract_guide)
        self.assertEqual(section.count("- [x]") if (section := self.roadmap.split("**Eighteenth increment")[1].split("**Acceptance boundary:**")[0]) else 0, 7)
        self.assertNotIn("- [ ]", section)
        self.assertIn("it does not invent magnet dimensions, sensor positions, field values, string displacement or a solver result", self.roadmap)
        self.assertIn("does not provide field-map data", self.roadmap)
        self.assertIn("PR #134 is merged to `main` as `42ad49a`", self.roadmap)
        self.assertIn("Gaussian overlap proxy", self.map_contract_guide)
        self.assertIn("synthetic", self.map_contract_guide)
        self.assertIn("Stage 3 exit gate remains open", self.map_contract_guide)

    def test_twentieth_increment_is_finite_point_only_and_never_promotes_contract(self):
        completed_items = (
            "Define a strict validation-sample schema bound to the canonical field-map document",
            "Require exact sample-plan coverage, nine finite 3D field vectors per sample",
            "Report first-order residuals and pairwise-additivity residuals",
            "Make the continuous-domain certificate explicitly",
            "Add regression coverage for exact linearity, nonlinear pair interactions",
        )
        roadmap_lines = self.roadmap.splitlines()
        for item in completed_items:
            matches = [line for line in roadmap_lines if item in line]
            self.assertEqual(len(matches), 1, item)
            self.assertTrue(matches[0].startswith("- [x]"), matches[0])
            self.assertNotIn("pending approval", matches[0])
            self.assertNotIn("run #", matches[0])
        package_items = [line for line in roadmap_lines if "Build a deterministic review ZIP with a SHA-256 source manifest" in line]
        self.assertEqual(len(package_items), 2)
        self.assertTrue(any(line.startswith("- [x]") for line in package_items))
        self.assertTrue(any(line.startswith("- [ ]") for line in package_items))
        self.assertTrue(all("pending approval" not in line and "run #" not in line for line in package_items))
        self.assertIn("99-point", self.field_map_envelope_guide + self.roadmap)
        self.assertIn("not a continuous-domain certificate", self.readme + self.roadmap)
        self.assertTrue((ROOT / "signal_processing" / "magnetic_field_map_validation.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_magnetic_field_map_validation.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "build_magnetic_field_map_validation_package.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_magnetic_field_map_validation_package.py").is_file())
        self.assertTrue((ROOT / "hardware" / "magnetic-model" / "field-response-validation.schema.json").is_file())

    def test_twenty_first_increment_remains_unchecked_until_merged(self):
        proposed_items = (
            "Define a strict 9×3×7×7 non-negative Hessian-supremum schema",
            "Enforce exact nine-channel sensor order and mutually exclusive FEA/analytical provenance",
            "Export a fillable nine-sensor Hessian-bound template",
            "Calculate conservative component and vector remainder bounds",
            "Apply upward-rounded binary64 arithmetic",
            "Keep source-supremum truth as an explicit external assumption",
            "Do not calculate relative error fractions",
            "Add regression coverage for known Taylor bounds",
            "Build a deterministic review ZIP with a SHA-256 source manifest",
        )
        roadmap_lines = self.roadmap.splitlines()
        for item in proposed_items:
            matches = [line for line in roadmap_lines if item in line and line.startswith("- [ ]")]
            self.assertEqual(len(matches), 1, item)
            self.assertNotIn("pending approval", matches[0])
            self.assertNotIn("run #", matches[0])
        self.assertIn("absolute Hessian suprema", self.field_response_hessian_guide)
        self.assertIn("does not prove the supplied Hessian suprema", self.field_response_hessian_guide)
        self.assertIn("never promote", self.roadmap)
        self.assertTrue((ROOT / "hardware" / "magnetic-model" / "field-response-hessian-bound.schema.json").is_file())
        self.assertTrue((ROOT / "docs" / "stage3-field-response-hessian-envelope.md").is_file())
        self.assertTrue((ROOT / "signal_processing" / "field_response_hessian_envelope.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_field_response_hessian_envelope.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "build_field_response_hessian_envelope_package.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_field_response_hessian_envelope_package.py").is_file())
        self.assertIn("field-response-hessian-bound.schema.json", self.readme)
        self.assertIn("conditional remainder calculator", self.readme)
        self.assertIn("expanded upward by one binary64 ULP", self.field_response_hessian_guide)
        self.assertIn("FEA-only metadata on analytical records", self.field_response_hessian_guide)
        self.assertIn("upward-rounded binary64 arithmetic", self.roadmap)

    def test_no_premature_stage3_exit_claim(self):
        self.assertIn("Stage 3 remains active", self.readme)
        self.assertIn("overall exit gate is not met", self.readme)
        self.assertNotIn("Stage 3 is complete", self.readme)


    def test_nineteenth_increment_is_completed_on_main_after_merge(self):
        self.assertIn("completed on `main` in PR #137 as merge commit `6cbca2a`", self.roadmap)
        self.assertIn("run [#789]", self.roadmap)
        self.assertIn("passed all 74 steps", self.roadmap)
        self.assertIn("post-merge validation is included in run #865", self.roadmap)

        heading = next(line for line in self.roadmap.splitlines() if line.startswith("**Nineteenth increment"))
        self.assertIn("merged and completed on `main` in PR #136 as merge commit `af86d29`", heading)
        self.assertIn("Final exact-head run [#737]", self.roadmap)
        self.assertIn("passed all 74 workflow steps", self.roadmap)
        self.assertIn("post-merge `main` run [#740]", self.roadmap)
        self.assertIn("passed all 74 workflow steps on merge commit `af86d29`", self.roadmap)
        self.assertIn("completed on `main` in PR #136", self.roadmap)
        self.assertIn("PR #136 merged as `af86d29`", self.readme)
        self.assertIn("field-map envelope review ZIP", self.readme)
        self.assertIn("post-merge `main` run [#740]", self.field_map_envelope_guide)
        self.assertIn("independent interval arithmetic", self.field_map_envelope_guide)
        self.assertIn("stage3-field-map-envelope-review-package", self.field_map_envelope_guide)
        self.assertIn("minimum string signal/noise threshold has been established", self.field_map_envelope_guide)
        self.assertIn("Stage 3 remains active", self.readme)
        self.assertNotIn("Stage 3 is complete", self.readme)

if __name__ == "__main__":
    unittest.main()
