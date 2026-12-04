import unittest

from ads9324_noise_budget_study import build_report


class Ads9324NoiseBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_report_covers_all_sensor_variants_and_bands(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertEqual(len(self.report["noise_budget"]), 9)
        self.assertTrue(all(self.report["acceptance_checks"].values()))

    def test_20khz_sensor_noise_matches_datasheet_typical_values(self):
        expected = self.report["hall_sensor"]["datasheet_typical_output_noise_pp_v_at_20khz"]
        derived = self.report["hall_sensor"]["derived_unfiltered_output_noise_pp_v_at_20khz"]
        for variant in ("A2", "A3", "A4"):
            self.assertAlmostEqual(derived[variant], expected[variant], delta=0.2e-3)

    def test_adc_noise_is_not_mistaken_for_hall_sensor_noise(self):
        rows = {row["variant"]: row for row in self.report["noise_budget"] if row["bandwidth_hz"] == 20_000.0}
        self.assertLess(rows["A2"]["adc_noise_rms_v"], rows["A2"]["hall_noise_rms_v"])
        self.assertLess(rows["A3"]["adc_noise_rms_v"], rows["A3"]["hall_noise_rms_v"])
        self.assertLess(rows["A4"]["adc_fraction_of_total_noise_power"], 0.20)
        low_band_a4 = next(row for row in self.report["noise_budget"] if row["variant"] == "A4" and row["bandwidth_hz"] == 1_000.0)
        self.assertGreater(low_band_a4["adc_fraction_of_total_noise_power"], 0.70)

    def test_afe_noise_bandwidth_factor_is_integrated_from_exact_transfer(self):
        rows = {row["bandwidth_hz"]: row for row in self.report["noise_budget"] if row["variant"] == "A2"}
        self.assertGreater(rows[1_000.0]["afe_noise_bandwidth_factor"], rows[8_000.0]["afe_noise_bandwidth_factor"])
        self.assertGreater(rows[8_000.0]["afe_noise_bandwidth_factor"], rows[20_000.0]["afe_noise_bandwidth_factor"])
        self.assertLess(rows[20_000.0]["afe_noise_bandwidth_factor"], 1.0)
        self.assertAlmostEqual(rows[8_000.0]["afe_magnitude_at_band_edge_db"], -1.1818, delta=0.05)
        self.assertAlmostEqual(rows[20_000.0]["afe_magnitude_at_band_edge_db"], -6.6013, delta=0.05)
        self.assertAlmostEqual(rows[20_000.0]["afe_noise_bandwidth_factor"], 0.80385, delta=0.001)

    def test_20khz_a2_noise_budget_keeps_hall_noise_dominant(self):
        row = next(
            item for item in self.report["noise_budget"]
            if item["variant"] == "A2" and item["bandwidth_hz"] == 20_000.0
        )
        self.assertAlmostEqual(row["hall_noise_rms_v"], 0.0007389282, delta=1e-7)
        self.assertLess(row["adc_fraction_of_total_noise_power"], 0.02)

    def test_typical_values_are_not_promoted_to_guaranteed_limits(self):
        self.assertTrue(self.report["hall_sensor"]["noise_density_is_typical_not_maximum_guarantee"])
        self.assertTrue(self.report["adc"]["snr_is_typical_not_maximum_noise_guarantee"])
        self.assertTrue(self.report["design_decisions_not_made"])
        self.assertTrue(self.report["limitations"])


if __name__ == "__main__":
    unittest.main()
