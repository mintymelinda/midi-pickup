import unittest

from stage3_noise_budget_study import build_report


class Stage3NoiseBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_full_nine_channel_corner_matrix_and_checks(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertEqual(self.report["channel_count"], 9)
        self.assertEqual(self.report["network_case_count"], 243)
        self.assertEqual(self.report["case_count"], 4374)
        self.assertTrue(all(self.report["acceptance_checks"].values()))
        self.assertEqual(
            {row["channel"] for row in self.report["cases"]},
            set(range(1, 10)),
        )

    def test_ainm_return_resistor_noise_is_included_separately(self):
        result = self.report["cases"][0]["response_sensitivity_results"]["typical"]
        self.assertGreater(result["ainm_return_noise_sampled_total_rms_v"], 0.0)
        self.assertGreater(result["ainm_return_noise_alias_rms_v"], 0.0)
        self.assertEqual(
            self.report["afe"]["return_resistor_noise_model"],
            "series Johnson source feeding ADS9324 R_IN || C_IN, followed by the typical/lower/upper ADS9324 magnitude response",
        )

    def test_noise_sources_are_separated_and_quantization_not_double_counted(self):
        result = self.report["cases"][0]["response_sensitivity_results"]["typical"]
        components = (
            result["hall_noise_rms_v"],
            result["r1_r2_noise_sampled_total_rms_v"],
            result["ainm_return_noise_sampled_total_rms_v"],
            result["adc_snr_equivalent_residual_noise_rms_v"],
            result["ideal_quantization_noise_rms_v"],
        )
        self.assertTrue(all(value > 0.0 for value in components))
        self.assertGreaterEqual(result["combined_output_noise_rms_v"], max(components))
        self.assertEqual(
            self.report["adc"]["reference_noise_status"],
            "not_separately_modelled_in_addition_to_SNR_total",
        )

    def test_alias_and_adc_response_sensitivity_are_explicit(self):
        for row in self.report["cases"]:
            result = row["response_sensitivity_results"]
            self.assertGreater(result["typical"]["hall_noise_enbw_alias_hz"], 0.0)
            self.assertGreater(result["typical"]["r1_r2_noise_alias_rms_v"], 0.0)
            self.assertLessEqual(
                result["lower"]["combined_input_referred_noise_rms_mt"],
                result["typical"]["combined_input_referred_noise_rms_mt"],
            )
            self.assertLessEqual(
                result["typical"]["combined_input_referred_noise_rms_mt"],
                result["upper"]["combined_input_referred_noise_rms_mt"],
            )

    def test_a4_has_higher_adc_and_resistor_field_equivalent_than_a2(self):
        summaries = self.report["summary_by_variant_snr_response"]
        a2 = summaries["A2_typical_typical"]["median_combined_input_referred_noise_rms_mt"]
        a3 = summaries["A3_typical_typical"]["median_combined_input_referred_noise_rms_mt"]
        a4 = summaries["A4_typical_typical"]["median_combined_input_referred_noise_rms_mt"]
        self.assertLess(a2, a3)
        self.assertLess(a3, a4)

    def test_no_noise_threshold_or_sensor_suffix_is_selected(self):
        self.assertEqual(
            self.report["candidate_status"],
            "no_sensor_suffix_or_passive_value_or_noise_threshold_selected",
        )
        self.assertTrue(self.report["design_decisions_not_made"])
        self.assertTrue(self.report["limitations"])


if __name__ == "__main__":
    unittest.main()
