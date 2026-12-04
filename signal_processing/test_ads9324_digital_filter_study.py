from __future__ import annotations

import math
import unittest

from ads9324_digital_filter_study import (
    TARGET_OUTPUT_RATE_HZ,
    build_report,
    moving_average_magnitude_ratio,
)


class MovingAverageResponseTests(unittest.TestCase):
    def test_dc_gain_is_unity_for_all_supported_lengths(self):
        report = build_report()
        for row in report["moving_average"]["target_rate_rows"]:
            self.assertAlmostEqual(
                moving_average_magnitude_ratio(0.0, row["length_samples"], TARGET_OUTPUT_RATE_HZ),
                1.0,
            )

    def test_length_32_matches_datasheet_equation_at_8khz(self):
        magnitude = moving_average_magnitude_ratio(8_000.0, 32, 96_000.0)
        attenuation_db = 20.0 * math.log10(magnitude)
        self.assertAlmostEqual(attenuation_db, -19.61, places=2)

    def test_invalid_inputs_are_rejected(self):
        for args in [(-1.0, 4, 96_000.0), (1_000.0, 0, 96_000.0), (1_000.0, 4, 0.0)]:
            with self.assertRaises(ValueError):
                moving_average_magnitude_ratio(*args)


class CadenceAndLatencyTests(unittest.TestCase):
    def test_osr8_supports_96ksps_with_published_snr(self):
        report = build_report()
        row = next(r for r in report["block_average"]["target_rate_rows"] if r["osr"] == 8)
        self.assertTrue(row["target_96ksps_supported"])
        self.assertEqual(row["required_convst_hz_for_96ksps"], 768_000.0)
        self.assertEqual(row["calculated_output_rate_ceiling_hz"], 125_000.0)
        self.assertEqual(row["table_7_8_snr_db_if_published"], 92.7)

    def test_osr10_is_throughput_feasible_but_has_no_snr_row(self):
        report = build_report()
        row = next(r for r in report["block_average"]["target_rate_rows"] if r["osr"] == 10)
        self.assertTrue(row["target_96ksps_supported"])
        self.assertEqual(row["required_convst_hz_for_96ksps"], 960_000.0)
        self.assertIsNone(row["table_7_8_snr_db_if_published"])

    def test_osr16_and_32_cannot_preserve_96ksps(self):
        report = build_report()
        rows = {r["osr"]: r for r in report["block_average"]["target_rate_rows"]}
        self.assertFalse(rows[16]["target_96ksps_supported"])
        self.assertFalse(rows[32]["target_96ksps_supported"])
        self.assertEqual(rows[32]["calculated_output_rate_ceiling_hz"], 31_250.0)

    def test_32_sample_moving_average_has_long_delay_and_low_first_null(self):
        report = build_report()
        row = next(r for r in report["moving_average"]["target_rate_rows"] if r["length_samples"] == 32)
        self.assertEqual(row["first_null_hz"], 3_000.0)
        self.assertAlmostEqual(row["group_delay_us"], 161.45833333333334)
        at_8k = next(r for r in row["probe_response"] if r["frequency_hz"] == 8_000.0)
        self.assertLess(at_8k["attenuation_db"], -19.0)

    def test_fir_group_delays_are_converted_from_convst_cycles(self):
        report = build_report()
        rows = {r["name"]: r for r in report["low_pass_fir"]["options"]}
        self.assertAlmostEqual(rows["FIR2"]["group_delay_us"], 15.625)
        self.assertAlmostEqual(rows["FIR3"]["group_delay_us"], 33.854166666666664)
        self.assertEqual(rows["FIR2"]["convst_hz_for_96ksps_output"], 192_000.0)
        self.assertEqual(rows["FIR3"]["convst_hz_for_96ksps_output"], 384_000.0)

    def test_fir7_cutoff_is_flagged_not_corrected(self):
        report = build_report()
        fir7 = next(r for r in report["low_pass_fir"]["options"] if r["name"] == "FIR7")
        self.assertEqual(fir7["cutoff_ratio"], 0.540)
        self.assertFalse(fir7["cutoff_below_input_nyquist"])
        self.assertIn("inconsistent", fir7["table_cutoff_consistency"])

    def test_no_filter_is_selected_and_acceptance_checks_pass(self):
        report = build_report()
        self.assertEqual(report["status"], "passed")
        self.assertIsNone(report["candidate"]["selected_filter_mode"])
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertIn("four_lane_data_only_transfer_lower_bound_is_less_than_output_period", report["acceptance_checks"])
        self.assertIn("osr8_data_ready_delay_is_less_than_output_frame_period", report["acceptance_checks"])
        self.assertLess(report["engineering_findings"]["osr8_data_ready_delay_us"], 1_000_000.0 / 96_000.0)
        self.assertFalse("four_lane_96ksps_readout_fits_output_period" in report["acceptance_checks"])
        self.assertTrue(report["design_decisions_not_made"])
        self.assertTrue(report["limitations"])


if __name__ == "__main__":
    unittest.main()
