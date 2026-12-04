import unittest

from ads9324_channel_mismatch_crosstalk_study import build_report


class Ads9324ChannelMismatchCrosstalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_report_and_nine_channel_matrix(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertEqual(self.report["channel_count"], 9)
        self.assertTrue(all(self.report["acceptance_checks"].values()))
        self.assertEqual(len(self.report["passive_rc_channel_mismatch"]["channels"]), 9)

    def test_hall_quiescent_spread_exceeds_adc_system_offset_trim_range(self):
        assessment = self.report["system_offset_calibration_assessment"]
        self.assertLess(assessment["maximum_absolute_correction_v"], 0.020)
        self.assertGreater(self.report["hall_sensor"]["quiescent_peak_deviation_from_midpoint_v"], 0.069)
        self.assertLess(assessment["fraction_of_hall_quiescent_peak_deviation_coverable"], 0.30)

    def test_system_offset_trim_register_resolution_and_lower_limit(self):
        adc = self.report["adc"]
        self.assertEqual(adc["system_offset_cal_step_lsb"], 0.25)
        self.assertEqual(adc["system_offset_cal_range_lsb"][0], -128.0)

    def test_adc_internal_calibration_is_separate_and_has_an_acquisition_gap(self):
        calibration = self.report["adc_internal_offset_calibration"]
        self.assertEqual(calibration["before"]["channel_to_channel_mismatch_lsb"], 40.0)
        self.assertEqual(calibration["after"]["channel_to_channel_mismatch_lsb"], 15.0)
        self.assertEqual(calibration["single_shot_lost_frames_per_channel_at_96ksps"], 12000)
        self.assertEqual(calibration["single_shot_lost_channel_samples_across_nine_channels"], 108000)
        self.assertTrue(calibration["calibration_module_disconnects_input_from_adc"])
        self.assertAlmostEqual(self.report["adc"]["adc_cal_free_running_wait_s_at_96ksps"], 1.0416666666666667, places=12)

    def test_dc_crosstalk_is_distinguished_from_ac_sensitivity(self):
        crosstalk = self.report["crosstalk"]
        self.assertEqual(crosstalk["datasheet_dc_single_aggressor"]["isolation_db"], -100.0)
        self.assertLess(crosstalk["datasheet_dc_single_aggressor"]["single_aggressor_error_lsb"], 1.0)
        self.assertGreater(crosstalk["datasheet_dc_eight_aggressor_coherent_sum_sensitivity"]["coherent_sum_error_lsb"], 1.0)
        self.assertFalse(crosstalk["ac_crosstalk_spec_available"])
        self.assertTrue(all(row["evidence_class"].startswith("hypothetical") for row in crosstalk["ac_sensitivity_scenarios_single_aggressor"]))

    def test_passive_rc_mismatch_is_reported_as_corner_analysis(self):
        result = self.report["passive_rc_channel_mismatch"]
        self.assertGreater(result["magnitude_spread_db"], 0.0)
        self.assertGreater(result["phase_spread_deg"], 0.0)
        self.assertEqual(result["evidence_class"], "deterministic_independent_component_corner_pattern_not_monte_carlo")

    def test_no_selection_or_physical_crosstalk_claim(self):
        self.assertTrue(self.report["design_decisions_not_made"])
        self.assertTrue(self.report["limitations"])


if __name__ == "__main__":
    unittest.main()
