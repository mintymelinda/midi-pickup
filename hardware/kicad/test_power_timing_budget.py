import unittest
import power_timing_budget as budget


class PowerBudgetTests(unittest.TestCase):
    def test_documented_3v3_reference_case(self):
        report = budget.calculate_power_budget()
        parts = report["components_ma"]
        self.assertAlmostEqual(parts["nine_drv5055a2_max"], 36.0, places=6)
        self.assertAlmostEqual(parts["ads131m08_high_resolution_4ksps_avdd_plus_dvdd_max"], 8.6, places=6)
        self.assertAlmostEqual(report["analog_rail_load_reference_ma"], 56.039255319, places=6)
        self.assertAlmostEqual(report["ldo_input_current_reference_ma_including_iq"], 56.054255319, places=6)
        self.assertIn("not the 32 kSPS target", " ".join(report["limitations"]))

    def test_pullup_and_calibration_loads(self):
        parts = budget.calculate_power_budget()["components_ma"]
        self.assertAlmostEqual(parts["ten_10k_logic_pullups_all_low"], 3.3, places=6)
        self.assertAlmostEqual(parts["two_4k7_i2c_pullups_both_low"], 1.404255319, places=6)
        self.assertAlmostEqual(parts["10k_10k_vcm_divider"], 0.165, places=6)
        self.assertAlmostEqual(parts["four_10k_calibration_output_branches_rail_to_ground_bound"], 1.32, places=6)

    def test_ldo_thermal_reference_cases(self):
        thermal = budget.calculate_power_budget()["ldo"]["thermal_cases"]
        self.assertAlmostEqual(thermal["5.0"]["theta_ja_rise_c"], 17.8384, delta=0.02)
        self.assertAlmostEqual(thermal["5.25"]["theta_ja_rise_c"], 20.4604, delta=0.02)
        self.assertEqual(budget.calculate_power_budget()["ldo"]["rated_output_ma"], 300.0)


class AcquisitionBudgetTests(unittest.TestCase):
    def test_32ksps_frame_and_filter_timing(self):
        adc = budget.calculate_acquisition_budget()["adc"]
        self.assertEqual(adc["sample_period_us"], 31.25)
        self.assertEqual(adc["frame_words"], 10)
        self.assertEqual(adc["frame_bytes"], 30)
        self.assertEqual(adc["frame_bits"], 240)
        self.assertEqual(adc["raw_frame_bytes_per_s"], 960_000)
        self.assertEqual(adc["raw_frame_bits_per_s"], 7_680_000)
        self.assertFalse(adc["rx_crc_enabled"])
        self.assertTrue(adc["output_crc_word_present"])
        self.assertFalse(adc["output_crc_validation_enabled"])
        self.assertAlmostEqual(adc["sinc3_group_delay_us"], 46.5087890625, places=9)

    def test_spi_wire_time_and_margin(self):
        report = budget.calculate_acquisition_budget()
        self.assertEqual(report["spi"]["datasheet_max_sclk_hz_at_3v3"], 25_000_000.0)
        cases = {c["sclk_hz"]: c for c in report["spi"]["cases"]}
        self.assertAlmostEqual(cases[25_000_000]["idealized_transaction_us"], 9.641, places=6)
        self.assertAlmostEqual(cases[25_000_000]["time_before_next_sample_us"], 21.609, places=6)
        self.assertAlmostEqual(cases[8_000_000]["time_before_next_sample_us"], 1.209, places=6)
        self.assertAlmostEqual(cases[16_000_000]["idealized_transaction_us"], 15.041, places=6)
        self.assertAlmostEqual(cases[16_000_000]["time_before_next_sample_us"], 16.209, places=6)

    def test_reset_and_host_queue_fixture(self):
        report = budget.calculate_acquisition_budget()
        self.assertAlmostEqual(report["reset"]["reset_low_min_us"], 250.0, places=6)
        queue = report["host_queue_test_fixture"]
        self.assertEqual(queue["usable_frames"], 3)
        self.assertAlmostEqual(queue["consumer_stall_tolerance_us"], 93.75)
        self.assertTrue(queue["production_queue_configured"])
        production = report["production_raw_frame_queue"]
        self.assertEqual(production["storage_slots"], 8)
        self.assertEqual(production["usable_frames"], 7)
        self.assertAlmostEqual(production["consumer_stall_tolerance_us"], 218.75)
        self.assertFalse(production["physical_validation_complete"])


if __name__ == "__main__":
    unittest.main()
