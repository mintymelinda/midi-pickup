import unittest

import numpy as np

from hall_afe_design import (
    ADS9324Candidate,
    HallA2Candidate,
    HallAFEArchitecture,
    PassiveChannelFilter,
    assert_hall_afe_acceptance,
    run_hall_afe_study,
)


class HallSensorAndAdcRangeTests(unittest.TestCase):
    def test_nine_sensor_channel_map_fits_ads9324(self):
        design = HallAFEArchitecture()
        self.assertEqual(design.sensor_channels, 9)
        self.assertEqual(design.active_channels, 10)
        self.assertEqual(design.unused_channels, 6)
        self.assertLessEqual(design.active_channels, design.adc.channels)

    def test_a2_design_field_envelope_has_adc_and_sensor_headroom(self):
        design = HallAFEArchitecture()
        bounds = design.dc_bounds()
        self.assertAlmostEqual(bounds["sensor_output_min_v"], 0.5157, places=4)
        self.assertAlmostEqual(bounds["sensor_output_max_v"], 4.4857, places=4)
        self.assertGreater(bounds["adc_positive_range_margin_v"], 0.5)
        self.assertGreater(bounds["adc_common_mode_margin_v"], 0.25)
        self.assertGreater(bounds["sensor_low_rail_margin_v"], 0.3)
        self.assertGreater(bounds["sensor_high_rail_margin_v"], 0.25)

    def test_a2_full_datasheet_linear_range_is_not_the_design_target(self):
        sensor = HallA2Candidate()
        low, high = sensor.output_bounds(sensor.linear_field_range_mt)
        self.assertGreaterEqual(low, sensor.output_min_v)
        self.assertLessEqual(high, sensor.supply_max_v - sensor.output_headroom_v)
        self.assertLess(low, 0.21)
        self.assertGreater(high, 4.79)

    def test_single_ended_adc_common_mode_is_half_the_positive_input(self):
        design = HallAFEArchitecture()
        bounds = design.dc_bounds()
        self.assertAlmostEqual(bounds["adc_common_mode_max_v"], bounds["sensor_output_max_v"] / 2.0)
        self.assertLess(bounds["adc_common_mode_max_v"], design.adc.common_mode_limit_v)

    def test_adc_snr_matches_selected_single_ended_low_bandwidth_mode(self):
        design = HallAFEArchitecture()
        self.assertEqual(design.adc.snr_db_typical, 87.0)
        report = run_hall_afe_study(design)
        self.assertEqual(report["adc"]["snr_db_typical"], 87.0)
        self.assertEqual(report["adc"]["input_capacitance_f_typical"], 10e-12)
        self.assertEqual(report["passive_filter"]["adc_input_capacitance_f"], 10e-12)
        self.assertIn("single-ended", report["adc"]["snr_test_condition"])

    def test_adc_lsb_and_magnetic_quantum_are_explicit(self):
        design = HallAFEArchitecture()
        self.assertAlmostEqual(design.adc.lsb_v, 10.0 / 65_536.0, places=12)
        self.assertAlmostEqual(design.field_per_lsb_mt, 0.0030517578125, places=12)

    def test_ratiometric_supply_monitor_loading_is_accounted_for(self):
        design = HallAFEArchitecture()
        ratio = design.supply_divider_ratio_loaded
        self.assertGreater(ratio, 0.497)
        self.assertLess(ratio, 0.498)
        self.assertLess(design.supply_monitor_return_match_ohm, 5_000.0)


class PassiveFilterTests(unittest.TestCase):
    def test_passband_and_nyquist_attenuation_meet_candidate_budgets(self):
        design = HallAFEArchitecture()
        corners = design.filter_corner_sweep()
        self.assertLessEqual(corners["passband_loss_8khz_worst_db"], 2.0)
        self.assertGreaterEqual(corners["nyquist_attenuation_worst_db"], 20.0)

    def test_96ksps_is_a_better_alias_guard_than_64ksps(self):
        at_64k = HallAFEArchitecture(sample_rate_hz=64_000)
        at_96k = HallAFEArchitecture(sample_rate_hz=96_000)
        at_128k = HallAFEArchitecture(sample_rate_hz=128_000)
        loss_64 = -at_64k.attenuation_db(at_64k.nyquist_hz)
        loss_96 = -at_96k.attenuation_db(at_96k.nyquist_hz)
        loss_128 = -at_128k.attenuation_db(at_128k.nyquist_hz)
        self.assertLess(loss_64, 20.0)
        self.assertGreater(loss_96, 20.0)
        self.assertGreater(loss_128, loss_96)

    def test_filter_return_impedance_is_matched_to_within_one_percent(self):
        design = HallAFEArchitecture()
        self.assertLess(design.filter.return_match_error_fraction(), 0.01)

    def test_ads9324_digitized_magnitude_and_scalar_delay_are_separate(self):
        design = HallAFEArchitecture()
        frequencies = np.asarray([1_000.0, 10_000.0, 25_500.0])
        adc_response = design.adc_response(frequencies)
        expected_magnitude_db = np.asarray([0.0, -0.10, -3.0])
        np.testing.assert_allclose(
            20.0 * np.log10(np.abs(adc_response)),
            expected_magnitude_db,
            atol=1e-12,
        )
        expected_scalar_phase = (
            -2.0 * np.pi * frequencies * design.adc.low_bandwidth_phase_delay_s
        )
        np.testing.assert_allclose(
            np.unwrap(np.angle(adc_response)),
            expected_scalar_phase,
            atol=1e-12,
        )
        np.testing.assert_allclose(
            design.transfer(frequencies),
            design.passive_transfer(frequencies) * adc_response,
            rtol=1e-13,
            atol=1e-15,
        )
        with self.assertRaises(ValueError):
            design.adc_response(500_001.0)

    def test_ads9324_input_capacitance_is_included_in_external_passive_transfer(self):
        design = HallAFEArchitecture()
        frequencies = np.asarray([1_000.0, 10_000.0, 100_000.0])
        loaded_filter = design.filter.transfer(
            frequencies,
            source_resistance_ohm=design.sensor.source_resistance_ohm_assumption,
            load_resistance_ohm=design.adc.input_resistance_ohm,
            load_capacitance_f=design.adc.input_capacitance_f,
        )
        unloaded_filter = design.filter.transfer(
            frequencies,
            source_resistance_ohm=design.sensor.source_resistance_ohm_assumption,
            load_resistance_ohm=design.adc.input_resistance_ohm,
        )
        hall_pole = 1.0 / (1.0 + 1j * frequencies / design.sensor.bandwidth_hz)
        expected = hall_pole * loaded_filter
        np.testing.assert_allclose(
            design.passive_transfer(frequencies),
            expected,
            rtol=1e-12,
            atol=1e-14,
        )
        self.assertLess(abs(loaded_filter[-1]), abs(unloaded_filter[-1]))

    def test_negative_adc_load_capacitance_is_rejected(self):
        with self.assertRaises(ValueError):
            PassiveChannelFilter().transfer(10_000.0, load_capacitance_f=-1e-12)

    def test_analytical_transfer_supports_explicit_hall_source_resistance_sweep(self):
        design = HallAFEArchitecture()
        frequencies = np.asarray([100.0, 8_000.0, 48_000.0])
        default = design.transfer(frequencies)
        explicit_nominal = design.transfer(
            frequencies,
            source_resistance_ohm=design.sensor.source_resistance_ohm_assumption,
        )
        low_source = design.transfer(frequencies, source_resistance_ohm=0.0)
        high_source = design.transfer(frequencies, source_resistance_ohm=300.0)
        np.testing.assert_allclose(default, explicit_nominal, rtol=0.0, atol=0.0)
        self.assertFalse(np.allclose(low_source, high_source))
        with self.assertRaises(ValueError):
            design.transfer(frequencies, source_resistance_ohm=-1.0)

    def test_filter_group_delay_is_a_small_explicit_budget_item(self):
        design = HallAFEArchitecture()
        delay_us = design.filter.low_frequency_group_delay_s(
            design.sensor.source_resistance_ohm_assumption,
            design.adc.input_resistance_ohm,
        ) * 1e6
        self.assertGreater(delay_us, 6.0)
        self.assertLess(delay_us, 8.0)

    def test_resistor_and_capacitor_tolerance_sweep_is_present(self):
        report = run_hall_afe_study()
        sweep = report["passive_filter"]["tolerance_sweep"]
        self.assertGreater(sweep["external_filter_corner_min_hz"], 20_000.0)
        self.assertLess(sweep["external_filter_corner_max_hz"], 27_000.0)
        self.assertLess(sweep["passband_loss_8khz_worst_db"], 2.0)
        self.assertGreater(sweep["nyquist_attenuation_worst_db"], 20.0)


class NoiseAndTransportTests(unittest.TestCase):
    def test_sensor_noise_remains_above_adc_quantization_noise(self):
        noise = HallAFEArchitecture().noise_budget()
        self.assertEqual(
            noise["noise_integration_upper_frequency_hz"],
            500_000.0,
        )
        self.assertEqual(
            noise["noise_above_digitized_adc_response_is_unmodelled"],
            1.0,
        )
        self.assertGreater(
            noise["hall_sensor_noise_rms_mt_estimate"],
            noise["quantization_noise_rms_mt"] * 10.0,
        )
        self.assertGreater(noise["hall_sensor_noise_pp_mt_estimate"], 0.08)
        self.assertLess(noise["hall_sensor_noise_pp_mt_estimate"], 0.12)

    def test_conversion_payload_budget_is_distinct_from_serial_wire_budget(self):
        design = HallAFEArchitecture()
        self.assertEqual(design.raw_data_rate_bps, 15_360_000)
        self.assertEqual(design.full_adc_data_rate_bps, 24_576_000)
        self.assertEqual(design.full_adc_data_rate_bps / 4, 6_144_000)

        self.assertEqual(design.adc_serial_wire_data_rate_bps, 36_864_000)
        self.assertEqual(design.four_lane_sclk_data_only_lower_bound_hz, 9_216_000)

    def test_ads9324_wire_frame_uses_sixteen_24bit_packets_on_four_lanes(self):
        design = HallAFEArchitecture()
        self.assertEqual(design.adc_serial_frame_bits_per_conversion, 384)
        self.assertEqual(design.adc_serial_sclk_cycles_per_conversion, 96)
        self.assertEqual(design.adc_serial_wire_data_rate_bps, 36_864_000)
        self.assertEqual(design.four_lane_sclk_data_only_lower_bound_hz, 9_216_000)
        self.assertAlmostEqual(design.adc_serial_transfer_time_at_max_sclk_s, 1.6e-6)
        report = run_hall_afe_study(design)
        transport = report["sampling_and_transport"]
        self.assertEqual(transport["serial_packet_bits_per_channel"], 24)
        self.assertEqual(transport["data_lanes"], ["D7", "D6", "D5", "D4"])
        self.assertTrue(transport["conversion_payload_rates_exclude_24bit_serial_packet_padding"])

    def test_report_labels_the_design_as_a_candidate_not_a_release(self):
        report = run_hall_afe_study()
        self.assertEqual(report["evidence_class"], "datasheet_calculation_and_synthetic_transfer_model")
        self.assertEqual(report["design_status"], "candidate_topology_not_released")
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertTrue(report["limitations"])
        assert_hall_afe_acceptance(report)

    def test_invalid_sample_rate_is_rejected(self):
        with self.assertRaises(ValueError):
            HallAFEArchitecture(sample_rate_hz=1_000_001)

    def test_adc_channel_count_is_checked(self):
        with self.assertRaises(ValueError):
            HallAFEArchitecture(adc=ADS9324Candidate(channels=8))

    def test_filter_values_must_be_positive(self):
        with self.assertRaises(ValueError):
            PassiveChannelFilter(r1_ohm=0)


if __name__ == "__main__":
    unittest.main()
