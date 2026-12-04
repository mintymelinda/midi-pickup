import unittest

from ads9324_startup_sample_alignment_study import (
    ADC_POWER_UP_MAX_US,
    DRDY_TO_NEXT_CONVST_WINDOW_US,
    DRV5055_REV_C_HALL_TON_MAX_US,
    build_report,
    minimum_sclk_mhz,
    readout_case,
    sclk_cycles_per_frame,
)


class Ads9324StartupSampleAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_adc_startup_and_hall_startup_are_not_conflated(self):
        startup = self.report["startup"]
        self.assertEqual(ADC_POWER_UP_MAX_US, 30_000.0)
        self.assertIsNone(DRV5055_REV_C_HALL_TON_MAX_US)
        self.assertIsNone(startup["system_ready_time_us"])
        self.assertFalse(startup["startup_examples"]["adc_powerup_complete_but_hall_qualification_missing"]["ready"])
        self.assertTrue(startup["startup_examples"]["all_readiness_gates_satisfied"]["ready"])
        self.assertFalse(startup["startup_examples"]["powerup_calibration_still_busy"]["ready"])

    def test_adc_cal_is_optional_and_no_automatic_runtime_delay_is_assumed(self):
        startup = self.report["startup"]
        self.assertFalse(startup["power_up_calibration_automatic"])
        self.assertIsNone(startup["power_up_calibration_duration_us"])
        self.assertIn("if user-triggered ADC_CAL is requested", startup["power_up_calibration_ready_gate"])

    def test_four_lane_16_and_24_bit_frame_sizes(self):
        self.assertEqual(sclk_cycles_per_frame(16), 64)
        self.assertEqual(sclk_cycles_per_frame(24), 96)
        self.assertAlmostEqual(minimum_sclk_mhz(16), 7.018, places=2)
        self.assertAlmostEqual(minimum_sclk_mhz(24), 10.528, places=2)

    def test_readout_window_and_sclk_sensitivity(self):
        self.assertAlmostEqual(DRDY_TO_NEXT_CONVST_WINDOW_US, 9.1666667, places=5)
        self.assertTrue(readout_case(16, 60.0).fits_before_next_convst)
        self.assertTrue(readout_case(24, 60.0).fits_before_next_convst)
        self.assertFalse(readout_case(24, 10.0).fits_before_next_convst)
        self.assertTrue(readout_case(24, 12.0).fits_before_next_convst)
        self.assertGreater(readout_case(24, 60.0).remaining_margin_us, 7.5)

    def test_output_capture_timing_is_explicitly_unresolved(self):
        readout = self.report["readout"]
        self.assertEqual(readout["sclk_to_data_valid_max_ns"], 17.0)
        self.assertEqual(readout["sclk_to_previous_data_valid_min_ns"], 7.6)
        self.assertIn("unresolved", readout["output_capture_timing_status"])
        self.assertEqual(
            self.report["candidate_status"],
            "no_output_length_or_sclk_or_reset_pulse_or_mcu_capture_edge_selected",
        )

    def test_valid_frame_uses_convst_timestamp_for_all_16_channels(self):
        frame = self.report["frame_integrity"]["valid_example"]
        self.assertTrue(frame["valid"])
        self.assertEqual(frame["sample_timestamp_us"], 1_041.6667)
        self.assertEqual(len(frame["channel_sample_timestamps_us"]), 16)
        self.assertEqual(set(frame["channel_sample_timestamps_us"]), {1_041.6667})
        self.assertIn("CONVST falling edge", frame["timestamp_source"])

    def test_fault_scenarios_drop_whole_frame(self):
        invalid = self.report["frame_integrity"]["invalid_examples"]
        self.assertEqual(len(invalid), 7)
        self.assertTrue(all(not frame["valid"] for frame in invalid.values()))
        self.assertTrue(all(frame["channel_count"] == 0 for frame in invalid.values()))

    def test_no_reset_pulse_width_or_hall_ton_is_invented(self):
        startup = self.report["startup"]
        self.assertIsNone(startup["reset_minimum_pulse_width_ns"])
        self.assertIsNone(startup["drv5055_rev_c_hall_ton_max_us"])
        self.assertTrue(self.report["acceptance_checks"]["no_reset_pulse_width_is_invented"])
        self.assertTrue(self.report["acceptance_checks"]["hall_startup_is_not_numeric_in_current_rev_c"])

    def test_full_report_assertions_pass(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertEqual(self.report["readout_case_count"], 20)
        self.assertTrue(all(self.report["acceptance_checks"].values()))


if __name__ == "__main__":
    unittest.main()
