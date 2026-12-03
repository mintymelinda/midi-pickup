import math
import unittest

from temperature_calibration_model import (
    ADC_CALIBRATION_POLICIES,
    ADS9324_REFERENCE_TEMPERATURE_C,
    ADS9324_REFERENCE_TEMP_DRIFT_TYP_PPM_PER_C,
    ADS9324_REFERENCE_V_TYPICAL,
    ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
    ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C,
    ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C,
    ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MIN_PPM_PER_C,
    ADS9324TemperatureCalibrationScenario,
    build_end_to_end_temperature_cases,
    build_end_to_end_temperature_report,
    convert_ads9324_with_temperature_error,
    evaluate_ads9324_temperature_error,
    evaluate_end_to_end_temperature_case,
)


class ADS9324CalibrationTemperatureModelTests(unittest.TestCase):
    def test_single_ended_offset_drift_uses_published_min_and_max_bounds(self):
        maximum_hot = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C,
                gain_drift_ppm_per_c=ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
            )
        )
        maximum_cold = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=-40.0,
                offset_drift_ppm_per_c=ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C,
                gain_drift_ppm_per_c=ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
            )
        )
        minimum_hot = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MIN_PPM_PER_C,
                gain_drift_ppm_per_c=ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C,
            )
        )
        self.assertAlmostEqual(maximum_hot.adc_core_offset_error_v, 0.003)
        self.assertAlmostEqual(maximum_cold.adc_core_offset_error_v, -0.00195)
        self.assertAlmostEqual(minimum_hot.adc_core_offset_error_v, 0.001)
        self.assertEqual(ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MIN_PPM_PER_C, 1.0)
        self.assertEqual(ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C, 3.0)

    def test_single_ended_gain_drift_uses_both_datasheet_bounds(self):
        minimum = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=1.0,
                gain_drift_ppm_per_c=ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C,
            )
        )
        maximum = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=1.0,
                gain_drift_ppm_per_c=ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
            )
        )
        self.assertAlmostEqual(minimum.adc_core_gain_factor, 1.00008)
        self.assertAlmostEqual(maximum.adc_core_gain_factor, 1.00025)
        self.assertEqual(ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C, 0.8)
        self.assertEqual(ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C, 2.5)

    def test_internal_reference_drift_is_15ppm_per_c_and_separate(self):
        hot = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
            )
        )
        expected_reference = ADS9324_REFERENCE_V_TYPICAL * (
            1.0
            + ADS9324_REFERENCE_TEMP_DRIFT_TYP_PPM_PER_C
            * 1e-6
            * (125.0 - ADS9324_REFERENCE_TEMPERATURE_C)
        )
        self.assertAlmostEqual(hot.internal_reference_voltage_v, expected_reference)
        self.assertAlmostEqual(expected_reference, 4.102144)
        self.assertAlmostEqual(
            hot.internal_reference_gain_factor,
            ADS9324_REFERENCE_V_TYPICAL / expected_reference,
        )

    def test_calibration_at_operating_temperature_resets_core_drift_not_vref(self):
        scenario = ADS9324TemperatureCalibrationScenario(
            adc_temperature_c=125.0,
            offset_drift_ppm_per_c=3.0,
            gain_drift_ppm_per_c=2.5,
            offset_drift_sign=1.0,
            gain_drift_sign=1.0,
            reference_drift_sign=1.0,
            calibration_policy="adc_cal_retriggered_at_operating_temperature",
        )
        error = evaluate_ads9324_temperature_error(scenario)
        self.assertEqual(error.adc_core_offset_error_v, 0.0)
        self.assertEqual(error.adc_core_gain_factor, 1.0)
        self.assertNotEqual(error.internal_reference_gain_factor, 1.0)

    def test_held_calibration_uses_25c_reference_and_signed_drift(self):
        positive = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
                offset_drift_sign=1.0,
                gain_drift_sign=1.0,
                reference_drift_sign=1.0,
            )
        )
        negative = evaluate_ads9324_temperature_error(
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
                offset_drift_sign=-1.0,
                gain_drift_sign=-1.0,
                reference_drift_sign=-1.0,
            )
        )
        self.assertAlmostEqual(
            positive.adc_core_offset_error_v,
            -negative.adc_core_offset_error_v,
        )
        self.assertAlmostEqual(
            positive.adc_core_gain_factor - 1.0,
            -(negative.adc_core_gain_factor - 1.0),
        )
        self.assertAlmostEqual(
            positive.internal_reference_voltage_v - ADS9324_REFERENCE_V_TYPICAL,
            -(negative.internal_reference_voltage_v - ADS9324_REFERENCE_V_TYPICAL),
        )

    def test_invalid_temperatures_coefficients_signs_and_calibration_are_rejected(self):
        with self.assertRaises(ValueError):
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.1,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
            )
        with self.assertRaises(ValueError):
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=-40.1,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
            )
        with self.assertRaises(ValueError):
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=25.0,
                offset_drift_ppm_per_c=1.5,
                gain_drift_ppm_per_c=2.5,
            )
        with self.assertRaises(ValueError):
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=25.0,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.0,
            )
        with self.assertRaises(ValueError):
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=25.0,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
                offset_drift_sign=0.0,
            )
        with self.assertRaises(ValueError):
            ADS9324TemperatureCalibrationScenario(
                adc_temperature_c=125.0,
                offset_drift_ppm_per_c=3.0,
                gain_drift_ppm_per_c=2.5,
                calibration_policy="silent_background_calibration",
            )

    def test_quantizer_preserves_nominal_reference_and_flags_overrange(self):
        nominal_scenario = ADS9324TemperatureCalibrationScenario(
            adc_temperature_c=25.0,
            offset_drift_ppm_per_c=3.0,
            gain_drift_ppm_per_c=2.5,
        )
        nominal, nominal_error = convert_ads9324_with_temperature_error(
            2.905,
            nominal_scenario,
        )
        self.assertEqual(nominal_error.adc_core_offset_error_v, 0.0)
        self.assertEqual(nominal_error.combined_adc_gain_factor, 1.0)
        self.assertFalse(nominal.clipped)
        self.assertLessEqual(abs(nominal.quantization_error_v), 5.0 / 32768.0)

        clipped, _ = convert_ads9324_with_temperature_error(
            5.01,
            nominal_scenario,
        )
        self.assertTrue(clipped.clipped)
        self.assertEqual(clipped.adc_code, 32767)

    def test_existing_hall_and_magnet_model_is_independent_of_adc_temperature(self):
        common = {
            "sensor_temperature_c": 25.0,
            "magnet_temperature_c": 125.0,
            "magnet_material": "NdFeB",
            "sensor_compensation_percent_per_c": 0.12,
            "quiescent_drift_fraction": 0.0,
            "offset_drift_ppm_per_c": 3.0,
            "gain_drift_ppm_per_c": 2.5,
            "offset_drift_sign": 1.0,
            "gain_drift_sign": 1.0,
            "reference_drift_sign": 1.0,
            "calibration_policy": "calibration_held_at_25c",
        }
        baseline = evaluate_end_to_end_temperature_case(
            adc_temperature_c=25.0,
            **common,
        )
        adc_hot = evaluate_end_to_end_temperature_case(
            adc_temperature_c=125.0,
            **common,
        )
        self.assertEqual(
            baseline["hall_analog_output_voltage_v"],
            adc_hot["hall_analog_output_voltage_v"],
        )
        self.assertNotEqual(
            baseline["adc_reconstructed_voltage_v"],
            adc_hot["adc_reconstructed_voltage_v"],
        )

    def test_full_matrix_keeps_all_three_temperature_domains_and_sourced_bounds(self):
        cases = build_end_to_end_temperature_cases()
        self.assertEqual(len(cases), 73_728)
        points = {-40.0, 25.0, 85.0, 125.0}
        for key in (
            "sensor_temperature_c",
            "magnet_temperature_c",
            "adc_temperature_c",
        ):
            self.assertEqual({case[key] for case in cases}, points)
        self.assertEqual(
            {case["magnet_material"] for case in cases},
            {"NdFeB", "ferrite"},
        )
        self.assertEqual(
            {case["sensor_compensation_percent_per_c"] for case in cases},
            {0.04, 0.12, 0.20},
        )
        self.assertEqual(
            {case["quiescent_drift_fraction_of_vcc"] for case in cases},
            {-0.01, 0.0, 0.01},
        )
        self.assertEqual(
            {case["offset_drift_bound_ppm_per_c"] for case in cases},
            {1.0, 3.0},
        )
        self.assertEqual(
            {case["gain_drift_bound_ppm_per_c"] for case in cases},
            {0.8, 2.5},
        )
        self.assertEqual(
            {case["adc_calibration_policy"] for case in cases},
            set(ADC_CALIBRATION_POLICIES),
        )
        self.assertEqual(
            {case["offset_drift_sign"] for case in cases},
            {-1.0, 1.0},
        )
        self.assertEqual(
            {case["gain_drift_sign"] for case in cases},
            {-1.0, 1.0},
        )
        self.assertEqual(
            {case["reference_drift_sign"] for case in cases},
            {-1.0, 1.0},
        )
        self.assertFalse(any(case["adc_clipped"] for case in cases))
        self.assertTrue(all(math.isfinite(case["total_field_equivalent_error_mt"]) for case in cases))

    def test_report_checks_calibration_wait_and_single_ended_table_applicability(self):
        report = build_end_to_end_temperature_report(sample_rate_hz=96_000)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(report["case_count"], 73_728)
        self.assertAlmostEqual(
            report["adc_calibration_timing"]["free_running_wait_s_at_sample_rate"],
            100_000 / 96_000,
        )
        self.assertEqual(
            report["adc_calibration_timing"]["single_shot_wait_s"],
            0.125,
        )
        self.assertTrue(
            report["adc_calibration_timing"]["external_input_disconnected_while_calibrating"]
        )
        self.assertEqual(report["adc_specification"]["offset_drift_min_ppm_per_c"], 1.0)
        self.assertEqual(report["adc_specification"]["offset_drift_max_ppm_per_c"], 3.0)
        self.assertIsNone(report["adc_specification"]["offset_drift_typical"])
        self.assertEqual(report["adc_specification"]["gain_drift_min_ppm_per_c"], 0.8)
        self.assertEqual(report["adc_specification"]["gain_drift_max_ppm_per_c"], 2.5)
        self.assertIsNone(report["adc_specification"]["gain_drift_typical"])
        self.assertIsNone(report["adc_specification"]["internal_reference_drift_maximum"])
        self.assertIn("DIFFERENTIAL", report["adc_specification"]["applicability"])
        self.assertIn("OPEN WIRE SAFE", report["adc_specification"]["applicability"])
        self.assertTrue(report["limitations"])


if __name__ == "__main__":
    unittest.main()
