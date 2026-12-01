import unittest

import numpy as np

from magnetic_temperature import (
    MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C,
    MagnetThermalScenario,
    SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
    SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
    SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
    build_temperature_compensation_sweep,
    evaluate_temperature_response,
)
from stage2_model import (
    PluckEvent,
    StringScenario,
    simulate_stage2_capture,
)


FREQUENCIES = (61.735, 82.407, 110.0, 146.832, 195.998, 246.942, 329.628)


def silent_scenarios():
    return tuple(
        StringScenario(
            frequency_hz=frequency,
            harmonic_count=1,
            plucks=(PluckEvent(amplitude_mt=0.0),),
        )
        for frequency in FREQUENCIES
    )


class HallMagnetTemperatureResponseTests(unittest.TestCase):
    def test_reference_temperature_has_unity_factors(self):
        result = evaluate_temperature_response(MagnetThermalScenario())
        self.assertEqual(result.sensor_sensitivity_factor, 1.0)
        self.assertEqual(result.magnet_field_factor, 1.0)
        self.assertEqual(result.combined_field_to_output_factor, 1.0)
        self.assertEqual(result.quiescent_drift_fraction, 0.0)

    def test_sensor_and_magnet_temperatures_are_independent_inputs(self):
        sensor_hot = evaluate_temperature_response(MagnetThermalScenario(
            sensor_temperature_c=125.0,
            magnet_temperature_c=25.0,
        ))
        magnet_hot = evaluate_temperature_response(MagnetThermalScenario(
            sensor_temperature_c=25.0,
            magnet_temperature_c=125.0,
        ))
        self.assertAlmostEqual(sensor_hot.sensor_sensitivity_factor, 1.12)
        self.assertAlmostEqual(sensor_hot.magnet_field_factor, 1.0)
        self.assertAlmostEqual(magnet_hot.sensor_sensitivity_factor, 1.0)
        self.assertAlmostEqual(magnet_hot.magnet_field_factor, 0.88)

    def test_typical_drv5055a_temperature_compensation_is_explicitly_multiplied(self):
        result = evaluate_temperature_response(MagnetThermalScenario(
            sensor_temperature_c=125.0,
            magnet_temperature_c=125.0,
            magnet_field_temperature_coefficient_percent_per_c=-0.12,
            sensor_sensitivity_compensation_percent_per_c=0.12,
        ))
        self.assertAlmostEqual(result.sensor_sensitivity_factor, 1.12)
        self.assertAlmostEqual(result.magnet_field_factor, 0.88)
        self.assertAlmostEqual(result.combined_field_to_output_factor, 0.9856)

    def test_a_variant_compensation_minimum_typical_and_maximum_are_swept(self):
        factors = []
        for coefficient in (
            SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
            SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
            SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
        ):
            result = evaluate_temperature_response(MagnetThermalScenario(
                sensor_temperature_c=125.0,
                sensor_sensitivity_compensation_percent_per_c=coefficient,
            ))
            factors.append(result.sensor_sensitivity_factor)
        np.testing.assert_allclose(factors, [1.04, 1.12, 1.20])

    def test_ferrite_is_only_partially_compensated_by_typical_a_variant(self):
        result = evaluate_temperature_response(MagnetThermalScenario(
            sensor_temperature_c=125.0,
            magnet_temperature_c=125.0,
            magnet_field_temperature_coefficient_percent_per_c=(
                MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C["ferrite"]
            ),
        ))
        self.assertAlmostEqual(result.sensor_sensitivity_factor, 1.12)
        self.assertAlmostEqual(result.magnet_field_factor, 0.80)
        self.assertAlmostEqual(result.combined_field_to_output_factor, 0.896)

    def test_quiescent_temperature_drift_is_an_independent_plus_minus_one_percent_corner(self):
        low = evaluate_temperature_response(MagnetThermalScenario(
            sensor_temperature_c=-40.0,
            quiescent_drift_fraction=-0.01,
        ))
        high = evaluate_temperature_response(MagnetThermalScenario(
            sensor_temperature_c=125.0,
            quiescent_drift_fraction=0.01,
        ))
        self.assertEqual(low.quiescent_drift_fraction, -0.01)
        self.assertEqual(high.quiescent_drift_fraction, 0.01)

    def test_invalid_temperature_coefficient_and_offset_corners_are_rejected(self):
        with self.assertRaises(ValueError):
            MagnetThermalScenario(sensor_temperature_c=126.0)
        with self.assertRaises(ValueError):
            MagnetThermalScenario(magnet_temperature_c=-41.0)
        with self.assertRaises(ValueError):
            MagnetThermalScenario(sensor_sensitivity_compensation_percent_per_c=0.21)
        with self.assertRaises(ValueError):
            MagnetThermalScenario(quiescent_drift_fraction=0.0101)

    def test_temperature_sweep_has_all_material_and_sensor_compensation_corners(self):
        report = build_temperature_compensation_sweep()
        self.assertEqual(report["case_count"], 96)
        self.assertEqual(len(report["cases"]), 96)
        self.assertEqual(
            report["magnet_material_coefficients_percent_per_c"]["NdFeB"],
            -0.12,
        )
        self.assertEqual(
            report["magnet_material_coefficients_percent_per_c"]["ferrite"],
            -0.20,
        )
        self.assertTrue(report["limitations"])

    def test_stage2_capture_applies_temperature_to_magnet_field_and_sensor_gain_separately(self):
        scenarios = silent_scenarios()
        reference = simulate_stage2_capture(
            scenarios,
            sample_count=32,
            static_bias_mt=10.0,
            ambient_field_mt=3.0,
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        hot = simulate_stage2_capture(
            scenarios,
            sample_count=32,
            static_bias_mt=10.0,
            ambient_field_mt=3.0,
            thermal_scenario=MagnetThermalScenario(
                sensor_temperature_c=125.0,
                magnet_temperature_c=125.0,
                quiescent_drift_fraction=0.01,
            ),
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        # Permanent-magnet field is reduced by 12%; ambient field is not.
        np.testing.assert_allclose(reference.magnetic_field_mt, 13.0)
        np.testing.assert_allclose(hot.magnetic_field_mt, 11.8)
        # The independent sensor gain and quiescent drift are both applied.
        expected_channel_delta = (
            5.0 * 0.01
            + 0.050
            * hot.channel_variations[0].sensitivity_scale
            * (1.12 * 11.8 - 13.0)
        )
        self.assertAlmostEqual(
            hot.hall_voltage_v[0, 0] - reference.hall_voltage_v[0, 0],
            expected_channel_delta,
            places=10,
        )
        self.assertAlmostEqual(hot.temperature_response.sensor_sensitivity_factor, 1.12)
        self.assertAlmostEqual(hot.temperature_response.magnet_field_factor, 0.88)
        self.assertAlmostEqual(
            hot.temperature_response.quiescent_drift_fraction,
            0.01,
        )


if __name__ == "__main__":
    unittest.main()
