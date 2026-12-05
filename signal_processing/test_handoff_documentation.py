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
        cls.field_map_linearity_guide = (ROOT / "docs" / "stage3-field-map-linearity-audit.md").read_text(encoding="utf-8")
        cls.ac_crosstalk_guide = (ROOT / "docs" / "stage3-ads9324-ac-crosstalk-measurement.md").read_text(encoding="utf-8")
        cls.shared_rail_return_guide = (ROOT / "docs" / "stage3-shared-supply-return-network.md").read_text(encoding="utf-8")
        cls.shared_impedance_evidence_guide = (ROOT / "docs" / "stage3-shared-rail-impedance-evidence.md").read_text(encoding="utf-8")
        cls.physical_roadmap = (ROOT / "docs" / "physical-characterization-roadmap.md").read_text(encoding="utf-8")
        cls.p0_coordinate = (ROOT / "docs" / "physical-characterization-coordinate-interface.md").read_text(encoding="utf-8")
        cls.p0_matrix = (ROOT / "docs" / "physical-characterization-p0-measurement-matrix.md").read_text(encoding="utf-8")
        cls.p0_channel_map = (ROOT / "docs" / "physical-characterization-p0-channel-map-reconciliation.md").read_text(encoding="utf-8")
        cls.p0_capture_study = (ROOT / "docs" / "physical-characterization-p0-teensy-flexio-capture-study.md").read_text(encoding="utf-8")
        cls.p0_acquisition_architecture = (ROOT / "docs" / "physical-characterization-p0-acquisition-architecture.md").read_text(encoding="utf-8")
        cls.firmware_readme = (ROOT / "firmware" / "README.md").read_text(encoding="utf-8")

    def test_stage3_schematic_hierarchy_is_completed_after_merge(self):
        items = [
            line for line in self.roadmap.splitlines()
            if line.startswith("- [x] Complete the connected ADS9324 multi-block KiCad schematic:")
        ]
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertIn("(completed in PR #161, merged to main.", item)
        for detail in (
            "One reusable DRV5055 + two-pole AFE child source is instantiated nine times",
            "H1–H9 each route to the corresponding ADS9324 AIN1P/M–AIN9P/M pair",
            "AIN10 remains separate",
            "90/90 steps",
            "zero ERC violations",
            "33 warning-level footprint_link_issues",
            "Physical package/pin mapping",
            "no PCB or manufacturing release",
        ):
            self.assertIn(detail, item)
        self.assertNotIn("AIN2–AIN9 are intentionally no-connect", item)

    def test_p0_channel_mapping_distinguishes_stage1_from_current_firmware(self):
        self.assertIn("ADS9324", self.p0_channel_map)
        self.assertIn("ADS131M08", self.p0_channel_map)
        self.assertIn("[8, 1, 2, 3, 4, 5, 6, 7, 9]", self.p0_coordinate)
        self.assertIn("does not implement", self.p0_coordinate)
        self.assertIn("kChannelCount = 8", self.p0_channel_map)
        self.assertIn("kUsedStringChannels = 7", self.p0_channel_map)
        self.assertIn("channel 7", self.p0_channel_map)
        self.assertIn("Do not repurpose channel 7", self.firmware_readme)
        self.assertIn("No direct mapping between these architectures is verified", self.p0_matrix)
        p0_lines = self.physical_roadmap.splitlines()
        matrix_item = next(line for line in p0_lines if "Draft the [requirements-to-measurement matrix]" in line)
        coordinate_item = next(line for line in p0_lines if "Define the [canonical coordinate/mechanical interface]" in line)
        self.assertTrue(matrix_item.startswith("- [x]"), matrix_item)
        self.assertTrue(coordinate_item.startswith("- [x]"), coordinate_item)
        self.assertIn("P0 remains **not accepted**", self.physical_roadmap)
        handoff = self.physical_roadmap.split("## Immediate handoff", 1)[1]
        self.assertLess(handoff.find("FlexIO loopback prototype"), handoff.find("ADS9324 channel schema"))
        self.assertNotIn("owner disposition", handoff)
        self.assertIn("PR #150", handoff)
        self.assertIn("p0-acquisition-architecture.md", self.readme)
        self.assertIn("The first two P0 planning deliverables are complete on `main`", self.physical_roadmap)
        self.assertIn("p0-channel-map-reconciliation.md", self.readme)

    def test_p0_acquisition_architecture_preserves_owner_and_evidence_gates(self):
        architecture = self.p0_acquisition_architecture
        self.assertIn("Owner-approved experimental acquisition architecture", architecture)
        self.assertIn("PR #150", architecture)
        self.assertIn("40bd97c", architecture)
        self.assertIn("not a production ADC selection", architecture)
        self.assertIn("ADS9324", architecture)
        self.assertIn("ADS131M08", architecture)
        self.assertIn("Do not repurpose", self.firmware_readme)
        self.assertIn("VCC1, GND1", architecture)
        self.assertIn("complete complex 18×18", architecture)
        self.assertIn("Stackup and trace witness coupons", architecture)
        self.assertIn("cannot replace that matrix", architecture)
        self.assertIn("regulator output impedance is excluded", architecture)
        self.assertIn("all 72 directed aggressor-to-victim pairs", architecture)
        self.assertIn("FlexIO1 loopback prototype", architecture)
        self.assertIn("No P0 acceptance checkbox is marked complete", architecture)
        self.assertIn("p0-acquisition-architecture.md", self.readme)
        self.assertIn("P0 remains **not accepted**", self.physical_roadmap)
        self.assertNotIn("Stage 3 is complete", self.readme)

    def test_p0_teensy_flexio_capture_study_preserves_evidence_boundaries(self):
        self.assertIn("FLEXIO1_D04", self.p0_capture_study)
        self.assertIn("FLEXIO1_D07", self.p0_capture_study)
        self.assertIn("FLEXIO1_D08", self.p0_capture_study)
        self.assertIn("SHIFTER3 or SHIFTER7", self.p0_capture_study)
        self.assertIn("SHIFTER7", self.p0_capture_study)
        self.assertIn("PWIDTH=3", self.p0_capture_study)
        self.assertIn("PINSEL=4", self.p0_capture_study)
        self.assertIn("64 SCLK beats", self.p0_capture_study)
        self.assertIn("16-byte partial bank", self.p0_capture_study)
        self.assertIn("SHIFTSDEN", self.p0_capture_study)
        self.assertIn("Table 50-4", self.p0_capture_study)
        self.assertIn("DMAMUX channel-0 OR group", self.p0_capture_study)
        self.assertIn("SHIFTSDEN |= 1 << 0", self.p0_capture_study)
        self.assertIn("contiguous block of eight 32-bit SHIFTBUF words", self.p0_capture_study)
        self.assertIn("author reports testing the parallel capture at 25 MHz", self.p0_capture_study)
        self.assertIn("`PINSEL=4`). Configure SHIFTER6 down through SHIFTER0", self.p0_capture_study)
        self.assertNotIn("`PINSEL=4)).", self.p0_capture_study)
        self.assertNotIn("4. Select DOUT_LENGTH=16 or 24", self.p0_capture_study)
        self.assertIn("120 MHz root / divider-10 / 12 MHz SCLK", self.p0_capture_study)
        self.assertIn("TIMCMP=0x7F04", self.p0_capture_study)
        self.assertIn("TIMCMP=0xBF04", self.p0_capture_study)
        self.assertIn("TIMCMP=0x0000_3F01", self.p0_capture_study)
        self.assertIn("no-block-averaging", self.p0_capture_study)
        self.assertIn("does not prove that OSR 8", self.p0_capture_study)
        self.assertIn("remaining 12.167 ns", self.p0_capture_study)
        self.assertIn("Unresolved timer trigger", self.p0_capture_study)
        self.assertIn("AN12240", self.p0_capture_study)
        self.assertIn("stage3-ads9324-startup-sample-alignment.md", self.p0_capture_study)
        self.assertIn("does not validate the proposed FlexIO1 pin group", self.p0_capture_study)
        self.assertIn("eight per-shifter enable bits imply eight independent eDMA channels", self.p0_capture_study)
        self.assertIn("§50.3.3.1", self.p0_capture_study)
        self.assertIn("0.5–1.5 FlexIO clock cycles", self.p0_capture_study)
        self.assertIn("§50.3.3.2", self.p0_capture_study)
        self.assertIn("RT1010 rather than RT1062", self.p0_capture_study)
        self.assertIn("9.216 MHz", self.p0_capture_study)
        self.assertIn("92.7 dB", self.p0_capture_study)
        self.assertIn("125 kSPS", self.p0_capture_study)
        self.assertIn("62.5 kSPS", self.p0_capture_study)
        self.assertIn("final eight bits zero", self.p0_capture_study)
        self.assertIn("no DOUT_LENGTH, OSR, digital filter", self.p0_capture_study)
        self.assertIn("4.608 MB/s", self.p0_capture_study)
        self.assertIn("Not implemented", self.p0_capture_study)
        self.assertIn("P0:** Remains **not accepted**", self.p0_capture_study)
        self.assertIn("FlexIO1 route is a candidate only", self.p0_channel_map)
        self.assertIn("P0 remains **not accepted**", self.p0_channel_map)
        self.assertIn("p0-teensy-flexio-capture-study.md", self.readme)
        self.assertIn("pin 33 is an underside pad", self.p0_capture_study)
        self.assertIn("Source-level pin feasibility or host tests do not satisfy this row", self.p0_matrix)

    def test_physical_characterization_merge_and_validation_are_recorded(self):
        self.assertIn("PR #145", self.readme)
        self.assertIn("PR #146", self.readme)
        self.assertIn("PR #147", self.readme)
        self.assertIn("exact-head [run #1020]", self.readme)
        self.assertIn("post-merge `main` [run #1021]", self.readme)
        self.assertIn("passed all 88 workflow steps", self.readme)
        self.assertIn("P0 remains **not accepted**", self.readme)
        self.assertIn("PR #147 (merge `cb6b808`)", self.physical_roadmap)
        self.assertIn("exact-head run #1020", self.physical_roadmap)
        self.assertIn("post-merge `main` run #1021", self.physical_roadmap)
        self.assertIn("PR #147 merged to `main` as `cb6b808`", self.p0_channel_map)
        self.assertIn("both passed all 88 workflow steps", self.p0_channel_map)

    def test_main_status_records_stage3_post_merge_validation(self):
        status = next(line for line in self.readme.splitlines() if line.startswith("**Main-branch status:**"))
        self.assertIn("first twenty-four Stage 3 increments are merged and completed", status)
        self.assertIn("PR #144 merged as `93c4410`", status)
        self.assertIn("post-merge `main` run [#1007]", status)
        self.assertIn("passed all 88 workflow steps", status)
        self.assertIn("measured/extracted-only 18-port shared-rail impedance evidence contract", status)
        self.assertIn("board-specific impedance remains unverified", status)
        self.assertIn("PR #132 merged as `b0d74bd`", status)
        self.assertIn("post-merge run [#656]", status)
        self.assertIn("passed all 68 steps", status)
        self.assertIn("Stage 3 remains active", status)
        self.assertIn("PR #136 merged as `af86d29`", status)
        self.assertIn("PR #138 merged as `64055ad`", status)
        self.assertIn("Post-merge `main` validation run [#865]", status)
        self.assertIn("passed all 77 steps on merge commit `64055ad`", status)
        self.assertIn("PR #139 merged as `51bf63f`", status)
        self.assertIn("post-merge `main` run [#901]", status)
        self.assertIn("passed all 80 workflow steps", status)
        self.assertIn("PR #142 merged as `02005c2`", status)
        self.assertIn("post-merge `main` run [#973]", status)
        self.assertIn("passed all 86 workflow steps", status)
        self.assertIn("PR #143 merged as `812582f`", status)
        self.assertIn("post-merge `main` run [#992]", status)
        self.assertIn("all 86 workflow steps", status)
        self.assertIn("Post-merge `main` run [#740]", status)
        self.assertIn("passed all 74 steps on merge commit `af86d29`", status)
        self.assertNotIn("pending approval in draft PR #132", status)

    def test_prior_noise_budget_evidence_remains_recoverable(self):
        self.assertIn("Completed on `main` in PR #128", self.noise_guide)
        self.assertIn("post-merge `main` run #570 passed all 62 workflow steps", self.noise_guide)
        for digest in (
            "edb034b44eb87736395e43330c2d1b1e50923f36c1abec574a702cf060141a02",
            "14afd7eda92f5117d27ec1313e1e5ac76fb78a6d059fdcd1bb694b366f6c4307",
        ):
            self.assertIn(digest, self.noise_guide)
        self.assertIn("0.01589 mT RMS", self.noise_guide)
        self.assertIn("0.01678 mT RMS", self.noise_guide)
        self.assertIn("0.01997 mT RMS", self.noise_guide)


    def test_sixteenth_and_seventeenth_increments_are_completed_on_main(self):
        self.assertIn("Completed on `main` in PR #132", self.startup_guide)
        self.assertIn("post-merge `main` run #656", self.startup_guide)
        self.assertIn("Completed on `main` in PR #132", self.field_guide)
        self.assertIn("post-merge `main` run [#656]", self.field_guide)
        self.assertIn("sixteenth and seventeenth increments are completed on `main`", self.field_guide)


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
        self.assertIn("0.904376 mT", self.field_guide)
        self.assertIn("18.071945 mT", self.field_guide)
        self.assertIn("0.1343 V of modeled headroom", self.field_guide)
        self.assertIn("288 A2 Hall-output clipping cases", self.field_guide)
        self.assertIn("40 ADC differential-overrange cases", self.field_guide)
        self.assertIn("40 ADC common-mode-overrange cases", self.field_guide)
        self.assertIn("same signed static-bias scalar is applied uniformly", self.field_guide)
        self.assertIn("not a field solver", self.field_guide)


    def test_eighteenth_increment_contract_is_merged_and_bounded(self):
        self.assertIn("Eighteenth Stage 3 increment, merged to `main` in PR #134 as `42ad49a`", self.map_contract_guide)
        self.assertIn("post-merge `main` run [#683]", self.map_contract_guide)
        self.assertIn("passed all 71 workflow steps", self.map_contract_guide)
        self.assertIn("does **not** supply magnet dimensions", self.map_contract_guide)
        self.assertIn("No placeholder numbers are presented as physical evidence", self.map_contract_guide)
        self.assertIn("Gaussian overlap proxy", self.map_contract_guide)
        self.assertIn("synthetic", self.map_contract_guide)
        self.assertIn("Stage 3 exit gate remains open", self.map_contract_guide)
        for path in (
            "hardware/magnetic-model/field-response-input.schema.json",
            "signal_processing/magnetic_field_map_contract.py",
            "signal_processing/test_magnetic_field_map_contract.py",
            "signal_processing/build_magnetic_field_map_contract_package.py",
            "signal_processing/test_magnetic_field_map_contract_package.py",
        ):
            self.assertTrue((ROOT / path).is_file(), path)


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
        self.assertTrue(all(line.startswith("- [x]") for line in package_items))
        self.assertTrue(all("pending approval" not in line and "run #" not in line for line in package_items))
        self.assertIn("99-point", self.field_map_linearity_guide)
        self.assertIn("not a continuous-domain certificate", self.field_map_linearity_guide)
        self.assertTrue((ROOT / "signal_processing" / "magnetic_field_map_validation.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_magnetic_field_map_validation.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "build_magnetic_field_map_validation_package.py").is_file())
        self.assertTrue((ROOT / "signal_processing" / "test_magnetic_field_map_validation_package.py").is_file())
        self.assertTrue((ROOT / "hardware" / "magnetic-model" / "field-response-validation.schema.json").is_file())

    def test_twenty_first_increment_is_completed_on_main_without_promoting_field_map(self):
        completed_items = (
            "Define a strict 9×3×7×7 non-negative Hessian-supremum schema",
            "Enforce exact nine-channel sensor order and mutually exclusive FEA/analytical provenance",
            "Export a fillable nine-sensor Hessian-bound template",
            "Calculate conservative component and vector remainder bounds",
            "Apply upward-rounded binary64 arithmetic",
            "Keep source-supremum truth as an explicit external assumption",
            "Do not calculate relative error fractions",
            "Add regression coverage for known Taylor bounds",
        )
        roadmap_lines = self.roadmap.splitlines()
        for item in completed_items:
            matches = [line for line in roadmap_lines if item in line]
            self.assertEqual(len(matches), 1, item)
            self.assertTrue(matches[0].startswith("- [x]"), matches[0])
            self.assertNotIn("pending approval", matches[0])
            self.assertNotIn("run #", matches[0])
            self.assertNotIn("PR #139", matches[0])
        package_items = [line for line in roadmap_lines if "Build a deterministic review ZIP with a SHA-256 source manifest" in line]
        self.assertEqual(len(package_items), 2)
        self.assertTrue(all(line.startswith("- [x]") for line in package_items))
        self.assertTrue(all("pending approval" not in line and "run #" not in line and "PR #139" not in line for line in package_items))
        self.assertIn("absolute Hessian supremum", self.field_response_hessian_guide)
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

    def test_ac_crosstalk_measurement_contract_does_not_claim_evidence(self):
        self.assertIn("The Stage 3 AC-crosstalk requirement remains open", self.ac_crosstalk_guide)
        self.assertIn("at DC", self.ac_crosstalk_guide)
        self.assertIn("no AC crosstalk acceptance threshold", self.ac_crosstalk_guide)
        ac_row = next(
            line for line in self.roadmap.splitlines()
            if "Add measured or vendor-supported AC crosstalk evidence" in line
        )
        self.assertTrue(ac_row.startswith("- [ ]"), ac_row)
        for path in (
            "docs/stage3-ads9324-ac-crosstalk-measurement.md",
            "hardware/measurements/ads9324-ac-crosstalk-measurement.schema.json",
            "signal_processing/ads9324_ac_crosstalk_evidence.py",
            "signal_processing/test_ads9324_ac_crosstalk_evidence.py",
            "hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json",
            "signal_processing/ads9324_ac_crosstalk_raw_capture.py",
            "signal_processing/test_ads9324_ac_crosstalk_raw_capture.py",
            "signal_processing/build_ads9324_ac_crosstalk_evidence_package.py",
            "signal_processing/test_ads9324_ac_crosstalk_evidence_package.py",
        ):
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("stage3-ads9324-ac-crosstalk-measurement.md", self.readme)
        self.assertIn("build_ads9324_ac_crosstalk_evidence_package.py", self.readme)
        self.assertIn("raw-capture.schema.json", self.readme)
        self.assertIn("ads9324_ac_crosstalk_raw_capture.py", self.readme)
        self.assertIn("Version 2.0", self.ac_crosstalk_guide)
        self.assertIn("least-squares DC+sine+cosine", self.ac_crosstalk_guide)
        self.assertIn("native EVM export", self.ac_crosstalk_guide)
        self.assertIn("publish an AC crosstalk result", self.ac_crosstalk_guide)
        self.assertIn("that software listing is not measurement evidence", self.ac_crosstalk_guide)
        self.assertIn("native_baseline_capture_sha256", self.ac_crosstalk_guide)
        self.assertIn("normalization_tool_version", self.ac_crosstalk_guide)
        self.assertIn("both the normalized CSV path/hash and the original native export path/hash", self.ac_crosstalk_guide)

    def test_no_premature_stage3_exit_claim(self):
        self.assertIn("Stage 3 remains active", self.readme)
        self.assertIn("overall exit gate is not met", self.readme)
        self.assertNotIn("Stage 3 is complete", self.readme)


    def test_nineteenth_increment_is_completed_on_main_after_merge(self):
        self.assertIn("Nineteenth Stage 3 increment, merged and completed on `main` in PR #136 as merge commit `af86d29`", self.field_map_envelope_guide)
        self.assertIn("Final exact-head run [#737]", self.field_map_envelope_guide)
        self.assertIn("passed all 74 workflow steps", self.field_map_envelope_guide)
        self.assertIn("post-merge `main` run [#740]", self.field_map_envelope_guide)
        self.assertIn("passed all 74 workflow steps on merge commit `af86d29`", self.field_map_envelope_guide)
        self.assertIn("independent interval arithmetic", self.field_map_envelope_guide)
        self.assertIn("stage3-field-map-envelope-review-package", self.field_map_envelope_guide)
        self.assertIn("Stage 3 remains active", self.readme)
        self.assertNotIn("Stage 3 is complete", self.readme)


    def test_shared_rail_return_network_is_dc_only_and_keeps_pcb_item_open(self):
        self.assertIn("schematic-level DC topology", self.shared_rail_return_guide)
        self.assertIn("No physical shared-supply or ground-return impedance has been measured", self.shared_rail_return_guide)
        self.assertIn("does not measure sensor-local ground rise", self.shared_rail_return_guide)
        row = next(
            line for line in self.roadmap.splitlines()
            if "Extend the mismatch budget with verified PCB shared-supply/ground impedance" in line
        )
        self.assertTrue(row.startswith("- [ ]"), row)
        for path in (
            "docs/stage3-shared-supply-return-network.md",
            "signal_processing/stage3_shared_rail_return.py",
            "signal_processing/test_stage3_shared_rail_return.py",
            "signal_processing/build_stage3_shared_rail_return_package.py",
            "signal_processing/test_stage3_shared_rail_return_package.py",
        ):
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("stage3-shared-supply-return-network.md", self.readme)
        self.assertIn("build_stage3_shared_rail_return_package.py", self.readme)
        for path in (
            "docs/stage3-shared-rail-impedance-evidence.md",
            "hardware/measurements/shared-rail-impedance-evidence.schema.json",
            "hardware/measurements/shared-rail-impedance-evidence-template.json",
            "signal_processing/stage3_shared_impedance_evidence.py",
            "signal_processing/test_stage3_shared_impedance_evidence.py",
            "signal_processing/build_stage3_shared_impedance_evidence_package.py",
            "signal_processing/test_stage3_shared_impedance_evidence_package.py",
        ):
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("shared-rail-impedance-evidence.md", self.readme)
        self.assertIn("shared-rail-impedance-evidence.schema.json", self.readme)
        self.assertIn("18×18 impedance matrix", self.shared_impedance_evidence_guide)
        self.assertIn("Only measured and extracted are accepted", self.shared_impedance_evidence_guide)
        self.assertIn("the analyzer reports transfer impedance per ampere", self.shared_impedance_evidence_guide)
        self.assertIn("The roadmap row remains unchecked", self.shared_impedance_evidence_guide)
        self.assertIn("evidence class is not_supplied", self.shared_impedance_evidence_guide)
        self.assertIn("board_impedance_verification_status", (ROOT / "signal_processing" / "stage3_shared_impedance_evidence.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
