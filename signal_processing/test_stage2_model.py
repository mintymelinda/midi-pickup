import ast
from collections import Counter
import inspect
import math
import unittest
from dataclasses import asdict

import numpy as np

from magnetic_temperature import MagnetThermalScenario
from stage2_model import (
    ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB,
    ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB,
    ads9324_snr_equivalent_noise_rms_v,
    ads9324_quantization_noise_rms_v,
    ads9324_non_quantization_noise_rms_v,
    passive_resistor_noise_budget,
    DRV5055Variant,
    HallChannelVariation,
    MuteEvent,
    PluckEvent,
    SpatialHallArrayModel,
    Stage2AnalogPath,
    StringScenario,
    SympatheticResonance,
    build_reference_string_scenarios,
    STAGE2_AIN10_ADC_CHANNEL_INDEX,
    STAGE2_ACTIVE_ADC_CHANNEL_COUNT,
    STAGE2_SENSOR_OBSERVATION_COUNT,
    STAGE2_REFERENCE_STRING_FREQUENCIES_HZ,
    STAGE2_REFERENCE_PLUCK_POSITIONS_FRACTION,
    STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT,
    STAGE2_REFERENCE_FREQUENCY_RATE_HZ_PER_S,
    STAGE2_ADS9324_INPUT_LOAD_ANALYSIS_FREQUENCIES_HZ,
    STAGE2_AFE_FREQUENCY_RESPONSE_ANALYSIS_FREQUENCIES_HZ,
    STAGE2_ADC_CAPTURE_RATE_COMPARISON_HZ,
    STAGE2_ADC_CAPTURE_RATE_COMPARISON_FREQUENCIES_HZ,
    STAGE2_CHANNEL_VARIATION_SEED,
    STAGE2_DEFAULT_RANDOM_SEED,
    STAGE2_NOISE_INTEGRATION_POINTS,
    STAGE2_REPORT_DECIMAL_PLACES,
    STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS,
    STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S,
    STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS,
    STAGE2_ZERO_STATIC_BIAS_MT,
    STAGE2_ZERO_AMBIENT_FIELD_MT,
    STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
    generate_channel_variations,
    simulate_stage2_capture,
    compensate_ratiometric_hall_field,
    build_ads9324_source_impedance_matching_sweep,
    estimate_sensor_supply_from_monitor_voltage,
    drv5055_variant,
    generate_channel_variations,
    render_string_array,
    run_stage2_study,
    simulate_stage2_capture,
)


APPROVED_FUNCTION_SCALAR_COUNTS = {
    'stage2_model': {
        'DRV5055Variant.__post_init__': {0: 1},
        'DRV5055Variant.sensitivity_tolerance_fraction_min': {1.0: 1},
        'DRV5055Variant.sensitivity_tolerance_fraction_max': {1.0: 1},
        'DRV5055Variant.output_bounds_for_field': {0: 1},
        'PluckEvent.__post_init__': {0: 6, 1.0: 1},
        'MuteEvent.__post_init__': {0: 2},
        'StringScenario.__post_init__': {0: 3, 1: 1},
        'StringScenario.phase_at': {0.5: 1, 2: 3, 0: 2},
        'StringScenario.render': {0: 7, 1: 6, 2: 1},
        'SympatheticResonance.__post_init__': {0: 5},
        'render_string_array': {0: 4, 1: 3, 2: 4},
        'SpatialHallArrayModel.__post_init__': {0: 2, 1.0: 1},
        'SpatialHallArrayModel.string_x_mm': {1: 2},
        'SpatialHallArrayModel.sensitivity_matrix': {0.5: 1, 2: 1, 0: 2, 1.0: 1},
        'HallChannelVariation.__post_init__': {0.0: 5, 1.0: 1},
        'generate_channel_variations': {1: 1, 0: 2},
        'Stage2AnalogPath.__post_init__': {0: 7, 1: 1},
        'Stage2AnalogPath.effective_adc_input_resistance_ohm': {1.0: 1, 1000000.0: 1},
        'Stage2AnalogPath.continuous_coefficients': {1.0: 3},
        'Stage2AnalogPath.discrete_biquad': {0: 1, 2.0: 4},
        'Stage2AnalogPath.adc_low_bandwidth_magnitude_db': {0.0: 2, 1: 1},
        'Stage2AnalogPath.adc_low_bandwidth_channel_envelope_db': {0.0: 2, 1: 1},
        'Stage2AnalogPath.resistor_noise_transfer_responses': {0.0: 1, 1.0: 3, 2.0: 2, 10.0: 1, 20.0: 1},
        'Stage2AnalogPath.resistor_noise_alias_power_spectra': {0: 3, 1: 5, 2.0: 3},
        'Stage2AnalogPath.frequency_response': {2.0: 2, 10.0: 1, 20.0: 1},
        'ads9324_quantization_noise_rms_v': {0: 1, 1: 2, 2.0: 1, 12.0: 1},
        'ads9324_non_quantization_noise_rms_v': {0.0: 1},
        'passive_resistor_noise_budget': {0: 15, 2: 4, 1: 1, 4.0: 2},
        '_one_pole_lowpass': {0: 4, 2: 2, 1: 2},
        '_apply_ads9324_low_bandwidth_magnitude': {1: 4, 0: 2, 10.0: 1, 20.0: 1},
        '_generate_filtered_thermal_noise': {0.0: 3, 1: 2, 2: 2},
        '_apply_fractional_delay': {0: 2, 1: 1},
        '_apply_biquad': {0: 3, 1.0: 1},
        '_quantize_ads9324': {1: 3},
        'estimate_sensor_supply_from_monitor_voltage': {0.0: 2, 1.0: 1},
        'compensate_ratiometric_hall_field': {0.0: 3},
        '_ambient_array': {0: 1},
        '_static_bias_array': {0: 1},
        'ads9324_snr_equivalent_noise_rms_v': {0: 1, 2.0: 1, 10.0: 2, 20.0: 2},
        'simulate_stage2_capture': {0: 11, 1: 13, 2.0: 7, 4.0: 2},
        'build_reference_string_scenarios': {0: 1},
        'build_ads9324_source_impedance_matching_sweep': {100.0: 2, 1.0: 1, 3: 1},
        'build_stage2_clipping_disposition': {0: 5},
        'build_stage2_clipping_disposition.group_summary': {1: 1, 0: 2},
        'run_stage2_study': {2.0: 5, 1: 28, 1000.0: 2, 1000000.0: 5, 0: 17, 20.0: 3, 10.0: 1, 0.5: 1},
    },
    'magnetic_temperature': {
        'evaluate_temperature_response': {1.0: 2, 100.0: 2, 0.0: 2},
    },
}

def _function_numeric_literal_inventory(tree):
    """Return the exact scalar-literal multiset for each function scope."""
    inventory = {}

    def walk_scope(nodes, scope):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                walk_scope(node.body, scope + (node.name,))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified_name = ".".join(scope + (node.name,))
                values = []

                def collect(current):
                    # A nested function owns its own literal inventory.
                    if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        return
                    if isinstance(current, ast.Constant) and type(current.value) in (int, float):
                        values.append(current.value)
                    for child in ast.iter_child_nodes(current):
                        collect(child)

                for decorator in node.decorator_list:
                    collect(decorator)
                collect(node.args)
                if node.returns is not None:
                    collect(node.returns)
                for statement in node.body:
                    collect(statement)

                if values:
                    inventory[qualified_name] = Counter(values)
                walk_scope(node.body, scope + (node.name,))

    walk_scope(tree.body, ())
    return {name: dict(counts) for name, counts in inventory.items()}


def _assert_function_literal_inventory_is_approved(test_case, module_name, observed):
    test_case.assertEqual(
        observed,
        APPROVED_FUNCTION_SCALAR_COUNTS[module_name],
        msg=f"Unreviewed function-body scalar literal inventory in {module_name}",
    )


FREQUENCIES = (61.735, 82.407, 110.0, 146.832, 195.998, 246.942, 329.628)


def silent_scenario(frequency_hz: float) -> StringScenario:
    return StringScenario(
        frequency_hz=frequency_hz,
        harmonic_count=1,
        plucks=(PluckEvent(amplitude_mt=0.0),),
    )


class DRV5055VariantTests(unittest.TestCase):
    def test_a2_a3_a4_use_rev_c_5v_25c_sensitivity_and_linear_ranges(self):
        a2 = drv5055_variant("A2")
        a3 = drv5055_variant("A3")
        a4 = drv5055_variant("A4")
        self.assertEqual(a2.sensitivity_v_per_mt, 0.050)
        self.assertEqual(a3.sensitivity_v_per_mt, 0.025)
        self.assertEqual(a4.sensitivity_v_per_mt, 0.0125)
        self.assertEqual(a2.linear_field_range_mt_minimum_at_25c, 42.0)
        self.assertEqual(a3.linear_field_range_mt_minimum_at_25c, 85.0)
        self.assertEqual(a4.linear_field_range_mt_minimum_at_25c, 169.0)
        self.assertAlmostEqual(a2.sensitivity_tolerance_fraction_min, -0.05)
        self.assertAlmostEqual(a2.sensitivity_tolerance_fraction_max, 0.05)

    def test_variants_share_field_noise_density_but_have_distinct_output_noise(self):
        variants = [drv5055_variant(name) for name in ("A2", "A3", "A4")]
        self.assertEqual(
            len({variant.input_noise_density_mt_sqrt_hz_typical for variant in variants}),
            1,
        )
        self.assertAlmostEqual(variants[0].hall_noise_rms_mt_from_20khz_density * 6.6, 0.12, places=2)
        self.assertEqual(
            [variant.output_noise_pp_mv_typical for variant in variants],
            [6.0, 3.0, 1.5],
        )

    def test_field_envelope_headroom_is_variant_specific(self):
        self.assertEqual(drv5055_variant("A2").linear_field_range_mt_minimum_at_25c - 36.0, 6.0)
        self.assertEqual(drv5055_variant("A3").linear_field_range_mt_minimum_at_25c - 36.0, 49.0)
        self.assertEqual(drv5055_variant("A4").linear_field_range_mt_minimum_at_25c - 36.0, 133.0)

    def test_unknown_variant_is_rejected(self):
        with self.assertRaises(ValueError):
            drv5055_variant("A8")


class StringExcitationTests(unittest.TestCase):
    def test_pluck_position_controls_ideal_string_harmonic_nodes(self):
        sample_rate = 48_000
        sample_count = sample_rate
        midpoint = StringScenario(
            frequency_hz=110.0,
            harmonic_count=8,
            plucks=(PluckEvent(
                onset_s=0.0,
                amplitude_mt=1.0,
                pluck_position_fraction=0.5,
                attack_time_s=0.0001,
                decay_time_s=10.0,
            ),),
        ).render(sample_rate, sample_count)
        spectrum = np.abs(np.fft.rfft(midpoint))
        frequencies = np.fft.rfftfreq(sample_count, 1.0 / sample_rate)
        second_bin = int(round(220.0 * sample_count / sample_rate))
        third_bin = int(round(330.0 * sample_count / sample_rate))
        self.assertLess(spectrum[second_bin], spectrum[third_bin] * 0.005)
        self.assertGreater(spectrum[third_bin], 0.0)

    def test_attack_and_decay_are_applied_to_pluck_envelope(self):
        sample_rate = 48_000
        scenario = StringScenario(
            frequency_hz=110.0,
            harmonic_count=1,
            plucks=(PluckEvent(
                onset_s=0.01,
                amplitude_mt=1.0,
                attack_time_s=0.004,
                decay_time_s=0.25,
            ),),
        )
        signal = scenario.render(sample_rate, sample_rate)
        def rms(start_s, end_s):
            segment = signal[int(start_s * sample_rate):int(end_s * sample_rate)]
            return float(np.sqrt(np.mean(segment**2)))
        self.assertGreater(rms(0.014, 0.024), rms(0.010, 0.012))
        self.assertGreater(rms(0.03, 0.05), rms(0.70, 0.72))

    def test_mute_event_damps_a_sustained_string(self):
        sample_rate = 48_000
        common = dict(
            frequency_hz=110.0,
            harmonic_count=1,
            plucks=(PluckEvent(
                onset_s=0.0,
                amplitude_mt=1.0,
                attack_time_s=0.0001,
                decay_time_s=5.0,
            ),),
        )
        sustained = StringScenario(**common).render(sample_rate, sample_rate)
        muted = StringScenario(**common, mutes=(MuteEvent(0.2, 0.005),)).render(sample_rate, sample_rate)
        start, end = int(0.30 * sample_rate), int(0.31 * sample_rate)
        sustained_rms = float(np.sqrt(np.mean(sustained[start:end] ** 2)))
        muted_rms = float(np.sqrt(np.mean(muted[start:end] ** 2)))
        self.assertLess(muted_rms, sustained_rms * 1e-6)

    def test_rearticulation_can_follow_a_mute(self):
        sample_rate = 48_000
        scenario = StringScenario(
            frequency_hz=110.0,
            harmonic_count=1,
            plucks=(
                PluckEvent(0.0, 1.0, 0.25, 0.0001, 4.0),
                PluckEvent(0.25, 0.5, 0.20, 0.0001, 0.5),
            ),
            mutes=(MuteEvent(0.15, 0.005),),
        )
        with_rearticulation = scenario.render(sample_rate, sample_rate)
        no_second_pluck = StringScenario(
            frequency_hz=110.0,
            harmonic_count=1,
            plucks=(PluckEvent(0.0, 1.0, 0.25, 0.0001, 4.0),),
            mutes=(MuteEvent(0.15, 0.005),),
        ).render(sample_rate, sample_rate)
        start, end = int(0.26 * sample_rate), int(0.28 * sample_rate)
        new_rms = float(np.sqrt(np.mean(with_rearticulation[start:end] ** 2)))
        old_rms = float(np.sqrt(np.mean(no_second_pluck[start:end] ** 2)))
        self.assertGreater(new_rms, old_rms * 20.0)

    def test_sympathetic_resonance_is_a_separate_damped_mode(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        scenarios[1] = StringScenario(
            frequency_hz=82.407,
            harmonic_count=3,
            plucks=(PluckEvent(0.0, 0.5, 0.22, 0.001, 0.5),),
        )
        without = render_string_array(scenarios, 48_000, 24_000)
        with_mode = render_string_array(
            scenarios,
            48_000,
            24_000,
            sympathetic_resonances=(
                SympatheticResonance(0, (1,), 123.47, coupling=0.1, decay_time_s=0.2),
            ),
        )
        self.assertTrue(np.all(without[0] == 0.0))
        self.assertGreater(float(np.sqrt(np.mean(with_mode[0] ** 2))), 0.0)
        self.assertTrue(np.all(with_mode[1] == without[1]))

    def test_invalid_pluck_and_sympathetic_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            PluckEvent(pluck_position_fraction=0.0)
        with self.assertRaises(ValueError):
            SympatheticResonance(0, (0,), 110.0)


class SpatialObservationTests(unittest.TestCase):
    def test_default_spatial_map_is_nine_by_seven_and_uses_10_2mm_pitch(self):
        spatial = SpatialHallArrayModel()
        matrix = spatial.sensitivity_matrix()
        self.assertEqual(matrix.shape, (9, 7))
        self.assertAlmostEqual(spatial.sensor_x_mm[1], 10.2)
        self.assertAlmostEqual(spatial.string_x_mm[0], 10.2)
        np.testing.assert_allclose(np.diag(matrix[1:8, :]), np.ones(7))

    def test_spatial_cross_channel_response_is_a_controllable_proxy(self):
        narrow = SpatialHallArrayModel(gaussian_sigma_pitch_fraction=0.25).sensitivity_matrix()
        wide = SpatialHallArrayModel(gaussian_sigma_pitch_fraction=0.75).sensitivity_matrix()
        self.assertGreater(wide[2, 0], narrow[2, 0])
        expected = math.exp(-0.5 / (0.45**2))
        default = SpatialHallArrayModel().sensitivity_matrix()
        self.assertAlmostEqual(default[2, 0], expected, places=10)

    def test_measured_or_fea_response_matrix_can_replace_the_proxy(self):
        source = np.zeros((9, 7))
        source[1:8, :] = np.eye(7)
        spatial = SpatialHallArrayModel(response_matrix=tuple(map(tuple, source)))
        np.testing.assert_array_equal(spatial.sensitivity_matrix(), source)

    def test_bad_spatial_matrix_is_rejected(self):
        with self.assertRaises(ValueError):
            SpatialHallArrayModel(response_matrix=((1.0, 2.0),))


class ChannelVariationAndAnalogPathTests(unittest.TestCase):
    def test_ads9324_input_load_uses_datasheet_resistance_and_capacitance(self):
        path = Stage2AnalogPath()
        self.assertEqual(path.adc_input_resistance_ohm, 1_000_000.0)
        self.assertEqual(path.adc_input_capacitance_f, 10e-12)
        self.assertEqual(path.effective_adc_input_resistance_ohm, 1_000_000.0)

    def test_ads9324_resistance_minimum_typical_and_maximum_are_supported(self):
        for resistance in (800_000.0, 1_000_000.0, 1_200_000.0):
            path = Stage2AnalogPath(adc_input_resistance_ohm=resistance)
            self.assertEqual(path.adc_input_resistance_ohm, resistance)
        with self.assertRaises(ValueError):
            Stage2AnalogPath(adc_input_resistance_ohm=799_999.0)
        with self.assertRaises(ValueError):
            Stage2AnalogPath(adc_input_resistance_ohm=1_200_001.0)

    def test_ads9324_input_capacitance_is_included_in_the_final_rc_node(self):
        loaded = Stage2AnalogPath()
        without_capacitance = Stage2AnalogPath(adc_input_capacitance_f=0.0)
        loaded_coefficients = loaded.continuous_coefficients()
        unladen_coefficients = without_capacitance.continuous_coefficients()
        self.assertAlmostEqual(
            loaded_coefficients[2],
            loaded.c1_f * (loaded.c2_f + loaded.adc_input_capacitance_f),
        )
        self.assertNotEqual(loaded_coefficients[1], unladen_coefficients[1])
        self.assertNotEqual(loaded_coefficients[2], unladen_coefficients[2])

    def test_ads9324_input_impedance_changes_loaded_analog_frequency_response(self):
        frequencies = np.asarray([8_000.0, 20_000.0, 48_000.0])
        low = Stage2AnalogPath(adc_input_resistance_ohm=800_000.0)
        typical = Stage2AnalogPath(adc_input_resistance_ohm=1_000_000.0)
        high = Stage2AnalogPath(adc_input_resistance_ohm=1_200_000.0)
        self.assertFalse(np.allclose(
            low.frequency_response(frequencies),
            typical.frequency_response(frequencies),
            rtol=1e-10,
            atol=1e-12,
        ))
        self.assertFalse(np.allclose(
            typical.frequency_response(frequencies),
            high.frequency_response(frequencies),
            rtol=1e-10,
            atol=1e-12,
        ))

    def test_ads9324_input_impedance_temperature_drift_is_applied_from_25c(self):
        low = Stage2AnalogPath(
            adc_input_temperature_c=-40.0,
            adc_input_resistance_drift_ppm_per_c=30.0,
        )
        reference = Stage2AnalogPath()
        high = Stage2AnalogPath(
            adc_input_temperature_c=125.0,
            adc_input_resistance_drift_ppm_per_c=30.0,
        )
        self.assertAlmostEqual(low.effective_adc_input_resistance_ohm, 998_050.0)
        self.assertAlmostEqual(reference.effective_adc_input_resistance_ohm, 1_000_000.0)
        self.assertAlmostEqual(high.effective_adc_input_resistance_ohm, 1_003_000.0)

    def test_invalid_ads9324_input_load_temperature_and_drift_are_rejected(self):
        with self.assertRaises(ValueError):
            Stage2AnalogPath(adc_input_temperature_c=-41.0)
        with self.assertRaises(ValueError):
            Stage2AnalogPath(adc_input_temperature_c=126.0)
        with self.assertRaises(ValueError):
            Stage2AnalogPath(adc_input_resistance_drift_ppm_per_c=30.01)
        with self.assertRaises(ValueError):
            Stage2AnalogPath(adc_input_capacitance_f=-1e-12)

    def test_channel_variation_seed_is_reproducible_and_within_declared_bounds(self):
        variant = drv5055_variant("A3")
        first = generate_channel_variations(variant, seed=123)
        second = generate_channel_variations(variant, seed=123)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 9)
        self.assertTrue(all(variant.quiescent_ratio_min_at_25c <= item.quiescent_fraction <= variant.quiescent_ratio_max_at_25c for item in first))
        self.assertTrue(all(variant.sensitivity_min_v_per_mt / variant.sensitivity_v_per_mt <= item.sensitivity_scale <= variant.sensitivity_max_v_per_mt / variant.sensitivity_v_per_mt for item in first))
        self.assertTrue(all(0.90 <= item.bandwidth_scale <= 1.10 for item in first))
        self.assertTrue(all(0.0 <= item.extra_delay_s <= 2.0e-6 for item in first))

    def test_analog_path_is_dc_coupled_and_attenuates_high_frequency(self):
        path = Stage2AnalogPath()
        response = path.frequency_response(np.asarray([0.0, 8_000.0, 48_000.0]))
        self.assertGreater(abs(response[0]), 0.99)
        self.assertLess(abs(response[0]), 1.0)
        self.assertGreater(abs(response[1]), abs(response[2]))
        self.assertLess(abs(response[2]), 0.25)

    def test_source_impedance_changes_the_passive_transfer(self):
        low = Stage2AnalogPath(source_resistance_ohm_assumption=0.0)
        high = Stage2AnalogPath(source_resistance_ohm_assumption=300.0)
        frequencies = np.asarray([8_000.0, 48_000.0])
        self.assertFalse(np.allclose(low.frequency_response(frequencies), high.frequency_response(frequencies)))

    def test_ads9324_digitized_response_preserves_published_bandwidth_anchor(self):
        path = Stage2AnalogPath()
        frequencies = np.asarray([0.0, 1_000.0, 25_500.0, 500_000.0])
        response_db = path.adc_low_bandwidth_magnitude_db(frequencies)
        self.assertAlmostEqual(float(response_db[0]), 0.0, places=12)
        self.assertAlmostEqual(float(response_db[2]), -3.0, places=12)
        self.assertAlmostEqual(float(response_db[3]), -29.2, places=12)
        dense = path.adc_low_bandwidth_magnitude_db(
            np.geomspace(50.0, 500_000.0, 256)
        )
        self.assertTrue(np.all(np.diff(dense) <= 1e-12))
        with self.assertRaises(ValueError):
            path.adc_low_bandwidth_magnitude_db(np.asarray([-1.0]))
        with self.assertRaises(ValueError):
            path.adc_low_bandwidth_magnitude_db(np.asarray([500_001.0]))

    def test_ads9324_channel_envelope_contains_the_typical_trace(self):
        path = Stage2AnalogPath()
        frequencies = np.asarray([1_000.0, 10_000.0, 25_500.0, 100_000.0])
        typical = path.adc_low_bandwidth_magnitude_db(frequencies)
        lower, upper = path.adc_low_bandwidth_channel_envelope_db(frequencies)
        self.assertTrue(np.all(lower <= typical))
        self.assertTrue(np.all(typical <= upper))
        self.assertGreater(float(np.max(upper - lower)), 0.0)

    def test_ads9324_bulk_delay_is_separate_from_digitized_magnitude(self):
        path = Stage2AnalogPath()
        frequency = np.asarray([25_500.0])
        response = path.frequency_response(frequency)
        d0, d1, d2, numerator = path.continuous_coefficients()
        s = 1j * 2.0 * np.pi * frequency
        passive = numerator / (d0 + d1 * s + d2 * s * s)
        expected_adc = (
            10.0 ** (-3.0 / 20.0)
            * np.exp(
                -1j * 2.0 * np.pi * frequency
                * path.adc_low_bandwidth_phase_delay_s_typical
            )
        )
        np.testing.assert_allclose(response / passive, expected_adc, rtol=1e-12, atol=1e-12)

    def test_independent_r1_and_r2_noise_transfer_functions_follow_loaded_network(self):
        path = Stage2AnalogPath()
        h_r1, h_r2 = path.resistor_noise_transfer_responses(
            np.asarray([0.0, 1_000.0, 20_000.0, 48_000.0])
        )
        self.assertTrue(np.all(np.isfinite(h_r1)))
        self.assertTrue(np.all(np.isfinite(h_r2)))
        self.assertAlmostEqual(abs(h_r1[0]), abs(h_r2[0]), places=12)
        self.assertGreater(abs(h_r1[2] - h_r2[2]), 1e-3)
        self.assertTrue(np.all(np.abs(h_r1) <= 1.0))
        self.assertTrue(np.all(np.abs(h_r2) <= 1.0))

    def test_resistor_noise_alias_fold_matches_continuous_supported_band(self):
        path = Stage2AnalogPath()
        baseband = np.linspace(0.0, 48_000.0, 16_385)
        h1_base, h2_base = path.resistor_noise_transfer_responses(baseband)
        alias1, alias2 = path.resistor_noise_alias_power_spectra(baseband, 96_000)
        psd1 = 4.0 * 1.380649e-23 * 298.15 * 680.0
        psd2 = psd1
        sampled_variance_1 = np.trapezoid(
            psd1 * (np.abs(h1_base) ** 2 + alias1), baseband
        )
        sampled_variance_2 = np.trapezoid(
            psd2 * (np.abs(h2_base) ** 2 + alias2), baseband
        )
        analog_frequency = np.linspace(0.0, 500_000.0, 262_145)
        h1_analog, h2_analog = path.resistor_noise_transfer_responses(
            analog_frequency
        )
        analog_variance_1 = np.trapezoid(
            psd1 * np.abs(h1_analog) ** 2, analog_frequency
        )
        analog_variance_2 = np.trapezoid(
            psd2 * np.abs(h2_analog) ** 2, analog_frequency
        )
        self.assertAlmostEqual(sampled_variance_1 / analog_variance_1, 1.0, delta=0.002)
        self.assertAlmostEqual(sampled_variance_2 / analog_variance_2, 1.0, delta=0.002)
        with self.assertRaises(ValueError):
            path.resistor_noise_alias_power_spectra(np.asarray([0.0]), 1_000_002)

    def test_resistor_noise_budget_reports_ads9324_response_sensitivity_envelope(self):
        lower = passive_resistor_noise_budget(
            sample_rate_hz=96_000, response_sensitivity="lower"
        )
        typical = passive_resistor_noise_budget(
            sample_rate_hz=96_000, response_sensitivity="typical"
        )
        upper = passive_resistor_noise_budget(
            sample_rate_hz=96_000, response_sensitivity="upper"
        )
        self.assertEqual(lower["adc_response_sensitivity"], "lower")
        self.assertEqual(typical["adc_response_sensitivity"], "typical")
        self.assertEqual(upper["adc_response_sensitivity"], "upper")
        for source in ("r1", "r2"):
            for field in (
                "in_band_noise_rms_v",
                "aliased_output_noise_rms_v",
                "sampled_total_output_noise_rms_v",
            ):
                self.assertLessEqual(lower[source][field], typical[source][field])
                self.assertLessEqual(typical[source][field], upper[source][field])
        for field in (
            "combined_output_noise_rms_v",
            "combined_aliased_output_noise_rms_v",
            "combined_sampled_total_output_noise_rms_v",
        ):
            self.assertLessEqual(lower[field], typical[field])
            self.assertLessEqual(typical[field], upper[field])
        self.assertAlmostEqual(
            lower["combined_sampled_total_output_noise_rms_v"],
            0.6354059323994987e-6,
            delta=1e-12,
        )
        self.assertAlmostEqual(
            upper["combined_sampled_total_output_noise_rms_v"],
            0.7384067625557674e-6,
            delta=1e-12,
        )
        with self.assertRaises(ValueError):
            passive_resistor_noise_budget(response_sensitivity="guaranteed_minimum")

    def test_passive_resistor_noise_budget_is_separate_and_temperature_bounded(self):
        reference = passive_resistor_noise_budget(sample_rate_hz=96_000)
        hot = passive_resistor_noise_budget(
            Stage2AnalogPath(passive_resistor_temperature_c=85.0),
            sample_rate_hz=96_000,
        )
        self.assertEqual(reference["integration_bandwidth_hz"], 48_000.0)
        self.assertEqual(reference["resistor_temperature_c"], 25.0)
        self.assertEqual(reference["r1"]["resistance_ohm"], 680.0)
        self.assertEqual(reference["r2"]["resistance_ohm"], 680.0)
        self.assertGreater(reference["r1"]["output_noise_rms_v"], 0.0)
        self.assertGreater(reference["r2"]["output_noise_rms_v"], 0.0)
        self.assertAlmostEqual(
            reference["combined_output_noise_rms_v"],
            math.hypot(
                reference["r1"]["output_noise_rms_v"],
                reference["r2"]["output_noise_rms_v"],
            ),
            places=15,
        )
        self.assertAlmostEqual(
            hot["combined_output_noise_rms_v"]
            / reference["combined_output_noise_rms_v"],
            math.sqrt((85.0 + 273.15) / (25.0 + 273.15)),
            places=10,
        )
        self.assertAlmostEqual(
            reference["r1"]["aliased_output_noise_rms_v"],
            0.06562642164077978e-6,
            delta=1e-12,
        )
        self.assertAlmostEqual(
            reference["r2"]["aliased_output_noise_rms_v"],
            0.09744577592941364e-6,
            delta=1e-12,
        )
        self.assertAlmostEqual(
            reference["combined_aliased_output_noise_rms_v"],
            0.11748406897898496e-6,
            delta=1e-12,
        )
        self.assertAlmostEqual(
            reference["combined_sampled_total_output_noise_rms_v"],
            0.6854241916687868e-6,
            delta=1e-12,
        )
        self.assertGreater(
            reference["combined_sampled_total_output_noise_rms_v"],
            reference["combined_output_noise_rms_v"],
        )
        self.assertAlmostEqual(
            hot["combined_sampled_total_output_noise_rms_v"]
            / reference["combined_sampled_total_output_noise_rms_v"],
            math.sqrt((85.0 + 273.15) / (25.0 + 273.15)),
            places=10,
        )
        with self.assertRaises(ValueError):
            passive_resistor_noise_budget(sample_rate_hz=1_000_002)
        with self.assertRaises(ValueError):
            Stage2AnalogPath(passive_resistor_temperature_c=-273.15)

    def test_ads9324_snr_noise_decomposition_does_not_double_count_quantization(self):
        quantization = ads9324_quantization_noise_rms_v()
        for snr in (
            ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB,
            ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB,
        ):
            total = ads9324_snr_equivalent_noise_rms_v(snr)
            residual = ads9324_non_quantization_noise_rms_v(snr)
            self.assertAlmostEqual(math.hypot(residual, quantization), total, places=15)
            self.assertGreater(residual, 0.0)
            self.assertLess(residual, total)


class Stage2CaptureTests(unittest.TestCase):
    def test_capture_is_deterministic_with_ten_adc_inputs(self):
        scenarios = build_reference_string_scenarios()
        kwargs = dict(
            sample_rate_hz=96_000,
            sample_count=2_048,
            sensor_variant="A3",
            random_seed=42,
            variation_seed=77,
        )
        first = simulate_stage2_capture(scenarios, **kwargs)
        second = simulate_stage2_capture(scenarios, **kwargs)
        self.assertEqual(first.adc_codes.shape, (10, 2_048))
        self.assertEqual(first.sensor_total_delay_s.shape, (9,))
        self.assertTrue(np.all(first.sensor_total_delay_s >= 10e-6))
        self.assertTrue(np.all(first.sensor_total_delay_s <= 12e-6))
        self.assertEqual(first.string_motion_mt.shape, (7, 2_048))
        self.assertEqual(first.magnetic_field_mt.shape, (9, 2_048))
        np.testing.assert_array_equal(first.adc_codes, second.adc_codes)
        self.assertTrue(np.all(first.hall_in_linear_range))
        self.assertFalse(np.any(first.hall_output_rail_clipped))
        self.assertFalse(np.any(first.adc_clipped))

    def test_sensor_and_adc_noise_seeds_change_samples_but_not_truth(self):
        scenarios = build_reference_string_scenarios()
        first = simulate_stage2_capture(scenarios, sample_count=1_024, random_seed=1)
        second = simulate_stage2_capture(scenarios, sample_count=1_024, random_seed=2)
        np.testing.assert_array_equal(first.string_motion_mt, second.string_motion_mt)
        np.testing.assert_array_equal(first.magnetic_field_mt, second.magnetic_field_mt)
        self.assertFalse(np.array_equal(first.adc_codes, second.adc_codes))

    def test_capture_generates_reproducible_r1_and_r2_thermal_noise_separately(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        common = dict(
            scenarios=scenarios,
            sample_count=4_096,
            random_seed=12345,
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        clean = simulate_stage2_capture(**common, include_resistor_noise=False)
        first = simulate_stage2_capture(**common)
        second = simulate_stage2_capture(**common)
        self.assertEqual(first.passive_resistor_r1_noise_v.shape, (9, 4_096))
        self.assertEqual(first.passive_resistor_r2_noise_v.shape, (9, 4_096))
        np.testing.assert_array_equal(
            first.passive_resistor_r1_noise_v, second.passive_resistor_r1_noise_v
        )
        np.testing.assert_array_equal(
            first.passive_resistor_r2_noise_v, second.passive_resistor_r2_noise_v
        )
        self.assertGreater(float(np.std(first.passive_resistor_r1_noise_v)), 0.0)
        self.assertGreater(float(np.std(first.passive_resistor_r2_noise_v)), 0.0)
        np.testing.assert_allclose(
            first.afe_voltage_v - clean.afe_voltage_v,
            first.passive_resistor_r1_noise_v + first.passive_resistor_r2_noise_v,
            atol=1e-14,
        )
        self.assertFalse(np.array_equal(
            first.passive_resistor_r1_noise_v,
            first.passive_resistor_r2_noise_v,
        ))

    def test_ads9324_snr_minimum_and_typical_map_to_correct_test_condition_noise(self):
        minimum_noise = ads9324_snr_equivalent_noise_rms_v(
            ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB
        )
        typical_noise = ads9324_snr_equivalent_noise_rms_v(
            ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
        )
        self.assertAlmostEqual(minimum_noise, 185.5474569799517e-6, delta=1e-12)
        self.assertAlmostEqual(typical_noise, 156.11872884755242e-6, delta=1e-12)
        self.assertGreater(minimum_noise, typical_noise)
        self.assertAlmostEqual(
            minimum_noise / typical_noise,
            10.0 ** (
                (ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
                 - ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB) / 20.0
            ),
            places=12,
        )
        with self.assertRaises(ValueError):
            ads9324_snr_equivalent_noise_rms_v(0.0)

    def test_capture_applies_minimum_and_typical_ads9324_snr_cases(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        common = dict(
            scenarios=scenarios,
            sample_count=2_048,
            random_seed=1234,
            include_sensor_noise=False,
        )
        baseline = simulate_stage2_capture(**common, include_adc_noise=False)
        default_typical = simulate_stage2_capture(**common)
        typical = simulate_stage2_capture(
            **common, adc_snr_db=ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
        )
        minimum = simulate_stage2_capture(
            **common, adc_snr_db=ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB
        )
        np.testing.assert_array_equal(default_typical.adc_codes, typical.adc_codes)
        typical_noise = typical.afe_voltage_v - baseline.afe_voltage_v
        minimum_noise = minimum.afe_voltage_v - baseline.afe_voltage_v
        self.assertGreater(float(np.std(minimum_noise)), float(np.std(typical_noise)))
        expected_ratio = (
            ads9324_non_quantization_noise_rms_v(
                ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB
            )
            / ads9324_non_quantization_noise_rms_v(
                ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
            )
        )
        self.assertAlmostEqual(
            float(np.std(minimum_noise) / np.std(typical_noise)),
            expected_ratio,
            places=12,
        )

    def test_variant_sensitivity_changes_voltage_not_field_ground_truth(self):
        scenarios = build_reference_string_scenarios()
        a2 = simulate_stage2_capture(
            scenarios, sample_count=1_024, sensor_variant="A2",
            include_sensor_noise=False, include_adc_noise=False,
        )
        a3 = simulate_stage2_capture(
            scenarios, sample_count=1_024, sensor_variant="A3",
            include_sensor_noise=False, include_adc_noise=False,
        )
        np.testing.assert_array_equal(a2.magnetic_field_mt, a3.magnetic_field_mt)
        self.assertGreater(
            float(np.ptp(a2.hall_voltage_v)),
            float(np.ptp(a3.hall_voltage_v)),
        )

    def test_ads9324_input_load_corner_also_changes_ain10_divider_loading(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        low_load = simulate_stage2_capture(
            scenarios,
            sample_count=64,
            analog_path=Stage2AnalogPath(adc_input_resistance_ohm=800_000.0),
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        high_load = simulate_stage2_capture(
            scenarios,
            sample_count=64,
            analog_path=Stage2AnalogPath(adc_input_resistance_ohm=1_200_000.0),
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        self.assertLess(
            float(np.mean(low_load.adc_input_voltage_v[9])),
            float(np.mean(high_load.adc_input_voltage_v[9])),
        )

    def test_static_magnetic_bias_is_added_before_sensor_transfer(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        capture = simulate_stage2_capture(
            scenarios,
            sample_count=128,
            static_bias_mt=np.full(9, 10.0),
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        np.testing.assert_allclose(capture.magnetic_field_mt, 10.0)
        self.assertTrue(np.all(capture.hall_in_linear_range))

    def test_out_of_range_field_is_flagged_and_sensor_output_is_clamped(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        capture = simulate_stage2_capture(
            scenarios,
            sample_count=128,
            sensor_variant="A2",
            static_bias_mt=50.0,
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        self.assertFalse(np.any(capture.hall_in_linear_range))
        self.assertTrue(np.all(capture.hall_output_rail_clipped))
        self.assertTrue(np.all(capture.hall_voltage_v <= 4.8))

    def test_manual_channel_variation_can_inject_phase_and_offset_mismatch(self):
        scenarios = [silent_scenario(frequency) for frequency in FREQUENCIES]
        variations = tuple(
            HallChannelVariation(quiescent_fraction=0.5 + index * 0.001,
                                 sensitivity_scale=1.0,
                                 bandwidth_scale=1.0,
                                 extra_delay_s=index * 0.25e-6,
                                 noise_density_scale=1.0)
            for index in range(9)
        )
        capture = simulate_stage2_capture(
            scenarios,
            sample_count=128,
            channel_variations=variations,
            include_sensor_noise=False,
            include_adc_noise=False,
        )
        q = capture.sensor_filtered_voltage_v[:, 0]
        self.assertGreater(float(np.ptp(q)), 0.0)
        np.testing.assert_allclose(
            capture.sensor_total_delay_s,
            10e-6 + np.arange(9, dtype=np.float64) * 0.25e-6,
            atol=1e-15,
        )

    def test_invalid_ambient_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                build_reference_string_scenarios(),
                sample_count=128,
                ambient_field_mt=np.zeros(17),
            )

    def test_capture_rejects_a_non_nine_channel_variation_set(self):
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                build_reference_string_scenarios(),
                sample_count=128,
                channel_variations=(HallChannelVariation(),) * 8,
            )


class Stage2OperatingPointTests(unittest.TestCase):
    def test_a2_bipolar_36mt_stress_passes_at_quiescent_and_sensitivity_corners(self):
        scenarios = tuple(silent_scenario(frequency) for frequency in FREQUENCIES)
        for field_bias_mt, quiescent_fraction in ((36.0, 0.514), (-36.0, 0.486)):
            with self.subTest(field_bias_mt=field_bias_mt):
                variation = HallChannelVariation(
                    quiescent_fraction=quiescent_fraction,
                    sensitivity_scale=1.05,
                    bandwidth_scale=1.10,
                    extra_delay_s=2e-6,
                    noise_density_scale=1.20,
                )
                capture = simulate_stage2_capture(
                    scenarios,
                    sample_rate_hz=96_000,
                    sample_count=4_800,
                    sensor_variant="A2",
                    channel_variations=(variation,) * 9,
                    static_bias_mt=field_bias_mt,
                    ambient_field_mt=0.0,
                    include_sensor_noise=False,
                    include_resistor_noise=False,
                    include_adc_noise=False,
                )
                self.assertTrue(np.all(capture.hall_in_linear_range))
                self.assertFalse(np.any(capture.hall_output_rail_clipped))
                self.assertFalse(np.any(capture.adc_clipped))
                self.assertTrue(np.all(np.isfinite(capture.adc_input_voltage_v)))
                np.testing.assert_allclose(capture.sensor_total_delay_s, 12e-6, rtol=0.0, atol=1e-15)

    def test_common_mode_ambient_field_is_present_in_all_nine_observations(self):
        sample_rate = 48_000
        sample_count = 8_192
        time_s = np.arange(sample_count, dtype=np.float64) / sample_rate
        ambient = 1.0 * np.sin(2.0 * math.pi * 60.0 * time_s)
        scenarios = tuple(silent_scenario(frequency) for frequency in FREQUENCIES)
        common = dict(
            scenarios=scenarios,
            sample_rate_hz=sample_rate,
            sample_count=sample_count,
            static_bias_mt=0.0,
            include_sensor_noise=False,
            include_resistor_noise=False,
            include_adc_noise=False,
        )
        with_ambient = simulate_stage2_capture(
            **common, ambient_field_mt=ambient
        )
        without_ambient = simulate_stage2_capture(
            **common, ambient_field_mt=0.0
        )
        observed_delta = with_ambient.magnetic_field_mt - without_ambient.magnetic_field_mt
        expected = np.broadcast_to(ambient[None, :], (9, sample_count))
        np.testing.assert_allclose(observed_delta, expected, rtol=0.0, atol=1e-12)
        np.testing.assert_allclose(
            observed_delta[0], observed_delta[8], rtol=0.0, atol=1e-12
        )


class Stage2SupplyRatiometryTests(unittest.TestCase):
    def test_supply_voltage_and_ratiometry_errors_scale_quiescent_and_sensitivity(self):
        scenarios = tuple(silent_scenario(frequency) for frequency in FREQUENCIES)
        variation = HallChannelVariation(
            quiescent_fraction=0.5,
            sensitivity_scale=1.0,
            bandwidth_scale=1.0,
            extra_delay_s=0.0,
            noise_density_scale=1.0,
        )
        common = dict(
            scenarios=scenarios,
            sample_rate_hz=48_000,
            sample_count=256,
            sensor_variant="A2",
            channel_variations=(variation,) * 9,
            static_bias_mt=1.0,
            ambient_field_mt=0.0,
            include_sensor_noise=False,
            include_resistor_noise=False,
            include_adc_noise=False,
        )
        low = simulate_stage2_capture(
            **common,
            sensor_supply_v=4.5,
            sensitivity_ratiometry_error_fraction=0.025,
            quiescent_ratiometry_error_fraction=0.002,
        )
        high = simulate_stage2_capture(
            **common,
            sensor_supply_v=5.5,
            sensitivity_ratiometry_error_fraction=-0.025,
            quiescent_ratiometry_error_fraction=-0.002,
        )
        self.assertAlmostEqual(low.quiescent_voltage_v[0], 0.5 * 4.5 * 0.998, places=12)
        self.assertAlmostEqual(
            low.sensitivity_v_per_mt[0],
            0.050 * (4.5 / 5.0) * 0.975,
            places=12,
        )
        self.assertAlmostEqual(high.quiescent_voltage_v[0], 0.5 * 5.5 * 1.002, places=12)
        self.assertAlmostEqual(
            high.sensitivity_v_per_mt[0],
            0.050 * (5.5 / 5.0) * 1.025,
            places=12,
        )
        self.assertAlmostEqual(
            low.hall_voltage_v[0, 0],
            low.quiescent_voltage_v[0] + low.sensitivity_v_per_mt[0],
            places=10,
        )
        self.assertAlmostEqual(
            high.hall_voltage_v[0, 0],
            high.quiescent_voltage_v[0] + high.sensitivity_v_per_mt[0],
            places=10,
        )
        self.assertTrue(np.all(low.hall_in_linear_range))
        self.assertTrue(np.all(high.hall_in_linear_range))
        np.testing.assert_allclose(low.positive_linear_field_limit_mt, 42.0)
        np.testing.assert_allclose(high.positive_linear_field_limit_mt, 42.0)

    def test_supply_corner_rejects_sre_outside_ti_min_max_and_nonzero_errors_at_5v(self):
        scenarios = tuple(silent_scenario(frequency) for frequency in FREQUENCIES)
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                scenarios,
                sample_count=128,
                sensitivity_ratiometry_error_fraction=0.026,
            )
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                scenarios,
                sample_count=128,
                sensor_supply_v=5.0,
                sensitivity_ratiometry_error_fraction=0.001,
            )
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                scenarios,
                sample_count=128,
                sensor_supply_v=5.0,
                quiescent_ratiometry_error_fraction=0.001,
            )

        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                scenarios,
                sample_count=128,
                quiescent_ratiometry_error_fraction=0.0021,
            )
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                scenarios,
                sample_count=128,
                sensor_supply_v=4.49,
            )
        with self.assertRaises(ValueError):
            simulate_stage2_capture(
                scenarios,
                sample_count=128,
                sensor_supply_v=5.51,
            )

    def test_supply_corner_field_headroom_flags_sensor_and_adc_limits(self):
        scenarios = tuple(silent_scenario(frequency) for frequency in FREQUENCIES)
        variation = HallChannelVariation(
            quiescent_fraction=0.514,
            sensitivity_scale=1.05,
            bandwidth_scale=1.0,
            extra_delay_s=0.0,
            noise_density_scale=1.0,
        )
        for supply in (4.5, 5.5):
            with self.subTest(supply=supply):
                capture = simulate_stage2_capture(
                    scenarios,
                    sample_rate_hz=48_000,
                    sample_count=256,
                    sensor_variant="A2",
                    channel_variations=(variation,) * 9,
                    static_bias_mt=42.0,
                    ambient_field_mt=0.0,
                    sensor_supply_v=supply,
                    sensitivity_ratiometry_error_fraction=-0.025,
                    quiescent_ratiometry_error_fraction=-0.002,
                    include_sensor_noise=False,
                    include_resistor_noise=False,
                    include_adc_noise=False,
                )
                self.assertTrue(np.all(capture.positive_linear_field_limit_mt < 42.0))
                self.assertFalse(np.all(capture.hall_in_linear_range))
                self.assertTrue(np.any(capture.hall_output_rail_clipped))
                if supply == 4.5:
                    self.assertFalse(np.any(capture.adc_clipped))
                else:
                    self.assertTrue(np.any(capture.adc_clipped))



class Stage2SensorRailMonitorTests(unittest.TestCase):
    def test_loaded_ain10_divider_tracks_sensor_supply_and_adc_input_resistance(self):
        scenarios = tuple(silent_scenario(frequency) for frequency in FREQUENCIES)
        lsb_v = 10.0 / (1 << 16)
        expected_ratios = []
        for adc_input_resistance in (800_000.0, 1_000_000.0, 1_200_000.0):
            path = Stage2AnalogPath(adc_input_resistance_ohm=adc_input_resistance)
            bottom_loaded = 1.0 / (1.0 / 10_000.0 + 1.0 / path.effective_adc_input_resistance_ohm)
            expected_ratio = bottom_loaded / (10_000.0 + bottom_loaded)
            expected_ratios.append(expected_ratio)
            for supply in (4.5, 5.0, 5.5):
                with self.subTest(adc_input_resistance=adc_input_resistance, supply=supply):
                    capture = simulate_stage2_capture(
                        scenarios,
                        sample_rate_hz=48_000,
                        sample_count=256,
                        sensor_supply_v=supply,
                        analog_path=path,
                        static_bias_mt=8.0,
                        ambient_field_mt=0.0,
                        include_sensor_noise=False,
                        include_resistor_noise=False,
                        include_adc_noise=False,
                    )
                    monitor = capture.adc_input_voltage_v[9]
                    reconstructed = capture.adc_reconstructed_voltage_v[9]
                    np.testing.assert_allclose(monitor, supply * expected_ratio, rtol=0.0, atol=1e-12)
                    self.assertLess(float(np.max(np.abs(reconstructed - supply * expected_ratio))), lsb_v / 2.0 + 1e-12)
                    self.assertFalse(np.any(capture.adc_clipped[9]))
                    self.assertEqual(capture.adc_codes.shape, (10, 256))
        self.assertLess(expected_ratios[0], expected_ratios[1])
        self.assertLess(expected_ratios[1], expected_ratios[2])


class Stage2RatiometricFieldCompensationTests(unittest.TestCase):
    def test_sensor_supply_estimator_uses_loaded_ratio_and_accepts_vectors(self):
        self.assertAlmostEqual(
            float(estimate_sensor_supply_from_monitor_voltage(2.487562189, 0.497512438)),
            5.0,
            places=7,
        )
        np.testing.assert_allclose(
            estimate_sensor_supply_from_monitor_voltage(
                np.asarray([2.23880597, 2.487562189, 2.736318408]),
                0.497512438,
            ),
            np.asarray([4.5, 5.0, 5.5]),
            atol=1e-7,
        )
        for bad_ratio in (0.0, 1.0, -0.1, float("nan"), float("inf")):
            with self.subTest(bad_ratio=bad_ratio), self.assertRaises(ValueError):
                estimate_sensor_supply_from_monitor_voltage(2.5, bad_ratio)
        for bad_voltage in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(bad_voltage=bad_voltage), self.assertRaises(ValueError):
                estimate_sensor_supply_from_monitor_voltage(bad_voltage, 0.5)

    def test_ratiometric_compensation_recovers_field_at_supply_corners(self):
        supply = np.asarray([4.5, 5.5], dtype=np.float64)
        zero = np.asarray([2.43, 2.50], dtype=np.float64)
        sensitivity = np.asarray([0.0475, 0.0525], dtype=np.float64)
        field = np.asarray([8.0, 8.0], dtype=np.float64)
        scale = supply / 5.0
        measured = (zero + sensitivity * field) * scale
        recovered = compensate_ratiometric_hall_field(
            measured, supply, zero, sensitivity
        )
        np.testing.assert_allclose(recovered, field, rtol=0.0, atol=1e-12)

    def test_ratiometric_compensation_rejects_invalid_inputs(self):
        cases = (
            (float("nan"), 5.0, 2.5, 0.05, 5.0),
            (2.9, 0.0, 2.5, 0.05, 5.0),
            (2.9, 5.0, 2.5, 0.0, 5.0),
            (2.9, 5.0, 2.5, 0.05, 0.0),
        )
        for measured, supply, zero, sensitivity, reference in cases:
            with self.subTest(case=cases.index((measured, supply, zero, sensitivity, reference))), self.assertRaises(ValueError):
                compensate_ratiometric_hall_field(
                    measured, supply, zero, sensitivity, reference_supply_v=reference
                )


class ADS9324DifferentialSourceMatchingTests(unittest.TestCase):
    def test_hall_channel_dc_source_match_and_110_ohm_exact_match_point(self):
        report = build_ads9324_source_impedance_matching_sweep()
        hall = report["hall_channel"]
        self.assertEqual(hall["hall_source_resistance_analysis_points_ohm"], [0.0, 50.0, 100.0, 150.0, 200.0, 300.0])
        self.assertEqual(hall["case_count"], 162)
        self.assertEqual(hall["cases_per_source_resistance"], 27)
        self.assertEqual(hall["nominal_source_resistance_required_for_exact_match_ohm"], 110.0)
        self.assertEqual(hall["nominal_mismatch_at_100_ohm_source_ohm"], -10.0)
        self.assertAlmostEqual(hall["nominal_mismatch_at_100_ohm_source_percent"], -100.0 * 10.0 / 1470.0)
        matched = [
            case for case in hall["corner_cases"]
            if case["hall_source_resistance_analysis_point_ohm"] == 110.0
            and case["r1_ohm"] == 680.0
            and case["r2_ohm"] == 680.0
            and case["r_match_ohm"] == 1470.0
        ]
        self.assertEqual(len(matched), 0)  # 110 Ω is derived, not one of the selected sweep points
        by_source = {case["hall_source_resistance_analysis_point_ohm"]: case for case in hall["summary_by_source_resistance"]}
        self.assertEqual(by_source[0.0]["corner_mismatch_min_ohm"], -138.29999999999995)
        self.assertAlmostEqual(by_source[300.0]["corner_mismatch_max_ohm"], 218.3)

    def test_ain10_divider_dc_source_match_uses_external_thevenin_resistance(self):
        report = build_ads9324_source_impedance_matching_sweep()
        ain10 = report["ain10_monitor"]
        self.assertEqual(ain10["case_count"], 27)
        self.assertEqual(ain10["nominal_positive_thevenin_ohm"], 5000.0)
        self.assertEqual(ain10["nominal_negative_thevenin_ohm"], 4990.0)
        self.assertEqual(ain10["nominal_mismatch_ohm"], 10.0)
        self.assertAlmostEqual(ain10["nominal_mismatch_percent_of_negative_leg"], 100.0 * 10.0 / 4990.0)
        mismatches = [case["positive_minus_negative_ohm"] for case in ain10["cases"]]
        self.assertAlmostEqual(min(mismatches), -89.9, places=10)
        self.assertAlmostEqual(max(mismatches), 109.9, places=10)

    def test_source_matching_report_does_not_invent_ads9324_offset_current(self):
        report = build_ads9324_source_impedance_matching_sweep()
        self.assertIn("not_ads9324_internal_pga_model", report["status"])
        self.assertTrue(any("input-bias-current" in item for item in report["limitations"]))
        self.assertTrue(any("frequency-dependent" in item.lower() for item in report["limitations"]))



class Stage2StudyTests(unittest.TestCase):
    def test_report_exposes_complete_reference_fixture_and_capture_seeds(self):
        report = run_stage2_study()
        fixture = report["reference_string_fixture"]
        architecture = report["channel_architecture"]
        self.assertEqual(architecture, {
            "string_count": 7,
            "hall_observation_count": 9,
            "outer_reference_observation_count": 2,
            "active_adc_channel_count": 10,
            "active_adc_channel_definition": "nine independent Hall observations plus the AIN10 V5_SENSOR rail monitor",
        })
        self.assertEqual(
            fixture["status"],
            "declared_synthetic_fixture_not_measured_instrument_distribution",
        )
        self.assertEqual(fixture["string_count"], 7)
        strings = fixture["strings"]
        self.assertEqual(
            [item["frequency_hz"] for item in strings],
            [61.735, 82.407, 110.0, 146.832, 195.998, 246.942, 329.628],
        )
        for index, item in enumerate(strings):
            self.assertEqual(item["string_index"], index)
            self.assertEqual(item["harmonic_count"], 8)
            self.assertEqual(item["frequency_rate_hz_s"], 0.0)
            self.assertEqual(item["vibrato_depth_hz"], 0.0)
            self.assertEqual(item["vibrato_rate_hz"], 0.0)
            self.assertEqual(item["vibrato_phase_rad"], 0.0)
            self.assertEqual(item["phase_rad"], index * 0.17)
            self.assertEqual(len(item["plucks"]), 1)
            pluck = item["plucks"][0]
            self.assertAlmostEqual(pluck["onset_s"], 0.010 + index * 0.0007)
            self.assertAlmostEqual(pluck["attack_time_s"], 0.0008 + index * 0.0001)
            self.assertAlmostEqual(pluck["decay_time_s"], 0.65 - index * 0.025)
            self.assertEqual(pluck["high_harmonic_damping"], 0.035)
            self.assertEqual(len(item["mutes"]), 1 if index == 0 else 0)
        amplitudes = [item["plucks"][0]["amplitude_mt"] for item in strings]
        positions = [item["plucks"][0]["pluck_position_fraction"] for item in strings]
        self.assertEqual(amplitudes, [0.42, 0.38, 0.35, 0.33, 0.30, 0.28, 0.25])
        self.assertEqual(positions, [0.18, 0.22, 0.25, 0.30, 0.16, 0.20, 0.28])
        self.assertEqual(strings[0]["mutes"][0], {"time_s": 0.22, "damping_time_s": 0.01})

        spatial = fixture["spatial_observation_model"]
        self.assertEqual(spatial["parameters"]["pitch_mm"], 10.2)
        self.assertEqual(spatial["parameters"]["gaussian_sigma_pitch_fraction"], 0.45)
        self.assertEqual(len(spatial["resolved_sensor_positions_mm"]), 9)
        self.assertEqual(len(spatial["resolved_string_positions_mm"]), 7)
        matrix = spatial["effective_sensitivity_matrix_sensor_by_string"]
        self.assertEqual(len(matrix), 9)
        self.assertTrue(all(len(row) == 7 for row in matrix))

        capture = report["capture_configuration"]
        nominal = capture["nominal_variant_captures"]
        self.assertEqual(nominal["sample_rate_hz"], 96_000)
        self.assertEqual(nominal["sample_count"], 24_000)
        self.assertEqual(nominal["duration_s"], 0.25)
        self.assertEqual(nominal["random_seed"], 20_261_201)
        self.assertEqual(nominal["channel_variation_seed"], 0x5055)
        self.assertEqual(nominal["noise_enabled"], {
            "hall_sensor": True, "passive_resistors": True, "adc": True,
        })
        sweeps = capture["supply_and_monitor_sweeps"]
        self.assertEqual(sweeps["sample_count"], 4_800)
        self.assertIsNone(sweeps["random_seed"])
        self.assertEqual(sweeps["channel_variation_seed"], nominal["channel_variation_seed"])
        self.assertFalse(any(sweeps["noise_enabled"].values()))
        headroom = capture["field_headroom_stress"]
        self.assertEqual(headroom["field_bias_mt"], [-42.0, 42.0])
        self.assertIsNone(headroom["channel_variation_seed"])
        self.assertIn("explicit worst-case", headroom["channel_variation_source"])
        amplitude_stress = capture["string_amplitude_stress"]
        self.assertEqual(amplitude_stress["field_amplitude_scales"], [0.5, 1.0, 2.0])
        self.assertEqual(amplitude_stress["channel_variation_seed"], nominal["channel_variation_seed"])
        calibration = capture["ratiometric_calibration"]
        self.assertEqual(calibration["sample_count"], 512)
        self.assertIsNone(calibration["random_seed"])
        self.assertIsNone(calibration["channel_variation_seed"])
        self.assertIn("explicit nine-channel", calibration["channel_variation_source"])
        self.assertEqual(calibration["field_points_mt"], [0.0, 10.0])
        self.assertFalse(any(calibration["noise_enabled"].values()))

    def test_effective_capture_parameters_record_temperature_snr_and_resolved_corners(self):
        report = run_stage2_study()
        capture = report["capture_configuration"]
        shared = capture["shared_effective_parameters"]

        self.assertEqual(shared["thermal_scenario"], asdict(MagnetThermalScenario()))
        self.assertEqual(shared["adc_snr_db"], ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB)
        self.assertEqual(shared["default_analog_path_parameters"], asdict(Stage2AnalogPath()))
        self.assertEqual(shared["channel_variation_generation"]["seed"], 0x5055)
        self.assertEqual(shared["channel_variation_generation"]["channel_count"], 9)
        self.assertEqual(shared["channel_variation_generation"]["bandwidth_scale_bounds"], [0.90, 1.10])
        self.assertEqual(shared["channel_variation_generation"]["extra_delay_s_bounds"], [0.0, 2.0e-6])
        self.assertEqual(shared["channel_variation_generation"]["noise_density_scale_bounds"], [0.80, 1.20])

        resolved = shared["resolved_channel_variations_by_sensor_variant"]
        self.assertEqual(set(resolved), {"A2", "A3", "A4"})
        for variant_name in ("A2", "A3", "A4"):
            expected = generate_channel_variations(drv5055_variant(variant_name), seed=0x5055)
            self.assertEqual(resolved[variant_name], [asdict(item) for item in expected])
            self.assertEqual(len(resolved[variant_name]), 9)

        nominal = capture["nominal_variant_captures"]
        self.assertEqual(
            nominal["channel_variation_source"],
            "shared_effective_parameters.resolved_channel_variations_by_sensor_variant",
        )
        self.assertEqual(nominal["thermal_scenario"], asdict(MagnetThermalScenario()))
        self.assertEqual(nominal["adc_snr_db"], ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB)

        sweeps = capture["supply_and_monitor_sweeps"]
        self.assertEqual(sweeps["sensor_variant"], "A2")
        self.assertEqual(sweeps["supply_ratiometry"]["sensor_supply_values_v"], [4.5, 5.0, 5.5])
        self.assertEqual(
            sweeps["sensor_rail_monitor"]["adc_input_resistance_corner_values_ohm"],
            [800_000.0, 1_000_000.0, 1_200_000.0],
        )
        self.assertEqual(len(sweeps["sensor_rail_monitor"]["analog_path_parameters_by_adc_input_resistance"]), 3)

        headroom = capture["field_headroom_stress"]
        self.assertEqual(headroom["sensor_supply_values_v"], [4.5, 5.5])
        self.assertEqual(headroom["channel_variation_corners_by_field_polarity"]["-1"]["sensitivity_scale"], 1.05)
        self.assertEqual(headroom["channel_variation_corners_by_field_polarity"]["1"]["sensitivity_scale"], 1.05)
        self.assertEqual(headroom["thermal_scenario"], asdict(MagnetThermalScenario()))

        amplitude = capture["string_amplitude_stress"]
        self.assertEqual(amplitude["sensor_variant"], "A2")
        self.assertEqual(amplitude["sensor_supply_v"], 5.0)
        self.assertEqual(amplitude["static_bias_mt"], 8.0)
        self.assertEqual(len(amplitude["channel_variations"]), 9)

        calibration = capture["ratiometric_calibration"]
        self.assertEqual(calibration["adc_input_resistance_corner_values_ohm"], [800_000.0, 1_000_000.0, 1_200_000.0])
        self.assertEqual(len(calibration["calibration_channel_variations"]), 9)
        self.assertEqual(calibration["settled_slice_start"], 256)
        self.assertEqual(calibration["settled_slice_end"], 512)
        self.assertEqual(calibration["actual_capture_field_bias_mt"], 8.0)
        self.assertEqual(calibration["actual_sensor_supply_values_v"], [4.5, 5.0, 5.5])
        self.assertEqual(calibration["thermal_scenario"], asdict(MagnetThermalScenario()))


    def test_parameter_provenance_covers_factory_grids_and_channel_index_inputs(self):
        report = run_stage2_study()
        provenance = report["parameter_provenance"]
        records = {item["parameter_id"]: item for item in provenance["parameter_records"]}
        expected_values = {
            "stage2_model.STAGE2_REFERENCE_STRING_FREQUENCIES_HZ": list(STAGE2_REFERENCE_STRING_FREQUENCIES_HZ),
            "stage2_model.STAGE2_REFERENCE_PLUCK_POSITIONS_FRACTION": list(STAGE2_REFERENCE_PLUCK_POSITIONS_FRACTION),
            "stage2_model.STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT": list(STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT),
            "stage2_model.STAGE2_REFERENCE_FREQUENCY_RATE_HZ_PER_S": STAGE2_REFERENCE_FREQUENCY_RATE_HZ_PER_S,
            "stage2_model.STAGE2_ADS9324_INPUT_LOAD_ANALYSIS_FREQUENCIES_HZ": list(STAGE2_ADS9324_INPUT_LOAD_ANALYSIS_FREQUENCIES_HZ),
            "stage2_model.STAGE2_AFE_FREQUENCY_RESPONSE_ANALYSIS_FREQUENCIES_HZ": list(STAGE2_AFE_FREQUENCY_RESPONSE_ANALYSIS_FREQUENCIES_HZ),
            "stage2_model.STAGE2_ADC_CAPTURE_RATE_COMPARISON_HZ": list(STAGE2_ADC_CAPTURE_RATE_COMPARISON_HZ),
            "stage2_model.STAGE2_ADC_CAPTURE_RATE_COMPARISON_FREQUENCIES_HZ": list(STAGE2_ADC_CAPTURE_RATE_COMPARISON_FREQUENCIES_HZ),
            "stage2_model.STAGE2_AIN10_ADC_CHANNEL_INDEX": STAGE2_AIN10_ADC_CHANNEL_INDEX,
            "stage2_model.STAGE2_DEFAULT_RANDOM_SEED": STAGE2_DEFAULT_RANDOM_SEED,
            "stage2_model.STAGE2_NOISE_INTEGRATION_POINTS": STAGE2_NOISE_INTEGRATION_POINTS,
            "stage2_model.STAGE2_REPORT_DECIMAL_PLACES": STAGE2_REPORT_DECIMAL_PLACES,
            "magnetic_temperature.REFERENCE_SUPPLY_V": 5.0,
        }
        for parameter_id, expected in expected_values.items():
            with self.subTest(parameter_id=parameter_id):
                self.assertIn(parameter_id, records)
                self.assertEqual(records[parameter_id]["value"], expected)
                self.assertTrue(records[parameter_id]["source"])
                self.assertTrue(records[parameter_id]["limitation"])
        self.assertEqual(STAGE2_AIN10_ADC_CHANNEL_INDEX, STAGE2_SENSOR_OBSERVATION_COUNT)
        self.assertEqual(STAGE2_ACTIVE_ADC_CHANNEL_COUNT, STAGE2_SENSOR_OBSERVATION_COUNT + 1)

        power = report["sensor_power_budget"]
        self.assertEqual(power["sensor_count"], STAGE2_SENSOR_OBSERVATION_COUNT)
        self.assertEqual(power["datasheet_table_typical_ma_per_sensor"], 3.0)
        self.assertEqual(power["datasheet_table_maximum_ma_per_sensor"], 5.0)
        self.assertEqual(power["typical_characteristics_graph_ma_per_sensor_near_25c"], 6.1)
        self.assertEqual(power["nine_sensor_table_typical_ma"], STAGE2_SENSOR_OBSERVATION_COUNT * 3.0)
        self.assertEqual(power["nine_sensor_table_maximum_ma"], STAGE2_SENSOR_OBSERVATION_COUNT * 5.0)
        self.assertEqual(power["nine_sensor_graph_typical_ma_near_25c"], STAGE2_SENSOR_OBSERVATION_COUNT * 6.1)
        self.assertTrue(power["status"].startswith("unresolved_conflicting_datasheet"))

    def test_model_functions_do_not_hide_inline_numeric_grids_or_unclassified_scalars(self):
        # Numeric exemptions are an exact per-function inventory, not a global
        # value allowlist. For example, 10.0 is valid in a dB conversion but must
        # not become an unregistered magnetic-bias or supply input elsewhere.
        for module in (inspect.getmodule(run_stage2_study), inspect.getmodule(MagnetThermalScenario)):
            tree = ast.parse(inspect.getsource(module))
            module_name = module.__name__
            function_literals = _function_numeric_literal_inventory(tree)
            _assert_function_literal_inventory_is_approved(self, module_name, function_literals)
            for function in (node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))):
                numeric_grids = []
                for node in ast.walk(function):
                    if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) >= 3:
                        try:
                            values = [ast.literal_eval(item) for item in node.elts]
                        except (ValueError, TypeError, SyntaxError):
                            values = []
                        if values and all(type(value) in (int, float) for value in values):
                            numeric_grids.append(node.lineno)
                self.assertEqual(numeric_grids, [], msg=f"Uncatalogued inline numeric grid in {function.name}")

    def test_function_literal_guard_rejects_a_model_input_using_an_allowed_formula_value(self):
        # This value appeared in the old global allowlist because it is used by
        # dB math. A newly introduced model input with the same value must fail.
        synthetic_input = ast.parse(
            "def synthetic_model_input():\n"
            "    static_bias_mt = 10.0\n"
            "    return static_bias_mt\n"
        )
        observed = _function_numeric_literal_inventory(synthetic_input)
        self.assertIn("synthetic_model_input", observed)
        with self.assertRaises(AssertionError):
            _assert_function_literal_inventory_is_approved(self, "stage2_model", observed)

    def test_channel_variation_and_capture_defaults_share_registered_constants(self):
        variation_defaults = inspect.signature(generate_channel_variations).parameters
        self.assertEqual(variation_defaults["seed"].default, STAGE2_CHANNEL_VARIATION_SEED)
        self.assertEqual(variation_defaults["bandwidth_scale_bounds"].default, STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS)
        self.assertEqual(variation_defaults["extra_delay_s_bounds"].default, STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S)
        self.assertEqual(variation_defaults["noise_scale_bounds"].default, STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS)
        self.assertEqual(inspect.signature(passive_resistor_noise_budget).parameters["integration_points"].default, STAGE2_NOISE_INTEGRATION_POINTS)
        self.assertEqual(STAGE2_REPORT_DECIMAL_PLACES, 12)

        capture_defaults = inspect.signature(simulate_stage2_capture).parameters
        self.assertEqual(capture_defaults["random_seed"].default, STAGE2_DEFAULT_RANDOM_SEED)
        self.assertEqual(capture_defaults["static_bias_mt"].default, STAGE2_ZERO_STATIC_BIAS_MT)
        self.assertEqual(capture_defaults["ambient_field_mt"].default, STAGE2_ZERO_AMBIENT_FIELD_MT)
        self.assertEqual(capture_defaults["sensitivity_ratiometry_error_fraction"].default, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION)
        self.assertEqual(capture_defaults["quiescent_ratiometry_error_fraction"].default, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION)

    def test_clipping_disposition_classifies_all_capture_counters(self):
        report = run_stage2_study()
        clipping = report["clipping_disposition"]
        self.assertEqual(clipping["status"], "complete_expected_clipping_only")
        self.assertEqual(clipping["counter_count"], 193)
        self.assertEqual(clipping["zero_clip_counter_count"], 188)
        self.assertEqual(clipping["intentional_nonzero_clip_counter_count"], 5)
        self.assertEqual(clipping["unexplained_clip_counter_count"], 0)
        self.assertEqual(
            {item["disposition"] for item in clipping["counter_audit"]},
            {"must_be_zero", "intentional"},
        )

        groups = clipping["capture_group_summaries"]
        expected_cases = {
            "nominal_sensor_variants": 3,
            "supply_ratiometry": 19,
            "field_headroom_stress": 4,
            "sensor_rail_monitor": 9,
            "string_amplitude_stress": 3,
            "ratiometric_compensation": 57,
            "ratiometric_calibration_captures": 6,
        }
        self.assertEqual(
            {name: value["case_count"] for name, value in groups.items()},
            expected_cases,
        )
        for name in (
            "nominal_sensor_variants",
            "supply_ratiometry",
            "sensor_rail_monitor",
            "string_amplitude_stress",
            "ratiometric_compensation",
            "ratiometric_calibration_captures",
        ):
            self.assertEqual(groups[name]["nonzero_counter_count"], 0, name)

        headroom = clipping["intentional_headroom_stress_cases"]
        self.assertEqual(len(headroom), 4)
        self.assertTrue(all(item["hall_output_rail_clip_count"] > 0 for item in headroom))
        adc_clipped = [
            item for item in headroom if item["adc_clip_count"] > 0
        ]
        self.assertEqual(len(adc_clipped), 1)
        self.assertEqual(adc_clipped[0]["sensor_supply_v"], 5.5)
        self.assertEqual(adc_clipped[0]["field_bias_mt"], 42.0)
        self.assertEqual(adc_clipped[0]["adc_clip_count"], 43_200)

    def test_parameter_provenance_covers_all_dataclass_fields_and_public_constants(self):
        report = run_stage2_study()
        provenance = report["parameter_provenance"]
        self.assertEqual(provenance["status"], "complete")
        self.assertEqual(provenance["evidence_classes"], [
            "assumed", "calculated", "datasheet-derived",
        ])
        records = provenance["parameter_records"]
        self.assertEqual(provenance["record_count"], len(records))
        self.assertEqual(
            provenance["dataclass_field_count"]
            + provenance["module_constant_count"]
            + provenance["callable_default_parameter_count"],
            len(records),
        )
        self.assertGreater(provenance["callable_default_parameter_count"], 25)
        callable_defaults = {
            item["parameter_id"]: item for item in records
            if item["kind"] == "callable_default_parameter"
        }
        self.assertEqual(
            callable_defaults["stage2_model.simulate_stage2_capture.sample_rate_hz"]["value"],
            96_000,
        )
        self.assertEqual(
            callable_defaults["stage2_model.simulate_stage2_capture.adc_snr_db"]["value"],
            ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB,
        )
        self.assertEqual(
            callable_defaults["stage2_model.passive_resistor_noise_budget.integration_points"]["value"],
            16_385,
        )
        self.assertEqual(
            callable_defaults["stage2_model.generate_channel_variations.bandwidth_scale_bounds"]["value"],
            [0.90, 1.10],
        )
        identifiers = [item["parameter_id"] for item in records]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertTrue(all(
            item["evidence_class"] in provenance["evidence_classes"]
            and item["units"]
            and item["source"]
            and item["limitation"]
            for item in records
        ))
        by_id = {item["parameter_id"]: item for item in records}
        expected_named_inputs = {
            "stage2_model.STAGE2_STRING_COUNT": 7,
            "stage2_model.STAGE2_SENSOR_OBSERVATION_COUNT": 9,
            "stage2_model.STAGE2_OUTER_REFERENCE_SENSOR_COUNT": 2,
            "stage2_model.STAGE2_ACTIVE_ADC_CHANNEL_COUNT": 10,
            "stage2_model.STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT": [0.0, 10.0],
            "stage2_model.STAGE2_CALIBRATION_REFERENCE_SUPPLY_V": 5.0,
            "stage2_model.STAGE2_MAGNETIC_FIELD_WORKING_REFERENCE_RANGE_MT": [6.0, 10.0],
            "stage2_model.STAGE2_MAGNETIC_FIELD_HIGHER_REFERENCE_STRESS_MT": 15.0,
            "stage2_model.STAGE2_CONSERVATIVE_SENSOR_HEADROOM_STRESS_MT": 36.0,
            "stage2_model.STAGE2_MODAL_SHAPE_ZERO_EPSILON": 1.0e-14,
            "stage2_model.STAGE2_NYQUIST_FREQUENCY_TOLERANCE_HZ": 1.0e-9,
            "stage2_model.CELSIUS_ABSOLUTE_ZERO_C": -273.15,
        }
        self.assertGreater(provenance["module_constant_count"], 65)
        for parameter_id, expected_value in expected_named_inputs.items():
            self.assertEqual(by_id[parameter_id]["value"], expected_value)
            self.assertIn(by_id[parameter_id]["evidence_class"], provenance["evidence_classes"])
        self.assertEqual(
            len(by_id["SpatialHallArrayModel.pitch_mm"]["variant_or_fixture_values"]["effective_reference_spatial_parameters"]),
            len(report["reference_string_fixture"]["spatial_observation_model"]["parameters"]),
        )
        for variant in ("A2", "A3", "A4"):
            self.assertEqual(
                len(by_id["HallChannelVariation.quiescent_fraction"]["variant_or_fixture_values"][f"{variant}_nine_channel_values"]),
                9,
            )
        self.assertFalse(by_id["SympatheticResonance.coupling"]["active_in_reference_study"])
        self.assertEqual(
            provenance["excluded_output_dataclasses"],
            {
                "Stage2CaptureResult": "Capture output arrays and diagnostics, not model input parameters.",
                "TemperatureResponse": "Derived temperature-model output, not a configurable input scenario.",
            },
        )
        self.assertGreater(provenance["dataclass_field_count"], 65)
        self.assertGreater(provenance["module_constant_count"], 40)


    def test_stage2_study_has_all_three_sensor_variants_and_explicit_limitations(self):
        report = run_stage2_study()
        self.assertEqual(report["status"], "completed")
        self.assertEqual(
            [item["variant"] for item in report["sensor_variants"]],
            ["A2", "A3", "A4"],
        )
        self.assertEqual(len(report["field_envelope_sweep"]), 42)
        field_cases = {
            (case["variant"], case["field_envelope_mt"]): case
            for case in report["field_envelope_sweep"]
        }
        for field_mt in (6.0, 8.0, 10.0, 15.0, 36.0):
            for variant_name in ("A2", "A3", "A4"):
                self.assertTrue(field_cases[(variant_name, field_mt)]["within_sensor_linear_range"])
                self.assertTrue(field_cases[(variant_name, field_mt)]["within_sensor_output_rails"])
        a2_36 = field_cases[("A2", 36.0)]
        self.assertEqual(a2_36["sensor_linear_range_margin_mt"], 6.0)
        self.assertAlmostEqual(a2_36["output_min_v_corner"], 0.54, places=12)
        self.assertAlmostEqual(a2_36["output_max_v_corner"], 4.46, places=12)
        a2_42 = field_cases[("A2", 42.0)]
        self.assertEqual(a2_42["sensor_linear_range_margin_mt"], 0.0)
        self.assertTrue(a2_42["within_sensor_linear_range"])
        self.assertTrue(a2_42["within_sensor_output_rails"])
        self.assertFalse(field_cases[("A2", 60.0)]["within_sensor_linear_range"])
        self.assertFalse(field_cases[("A2", 60.0)]["within_sensor_output_rails"])
        a3_85 = field_cases[("A3", 85.0)]
        self.assertTrue(a3_85["within_sensor_linear_range"])
        self.assertTrue(a3_85["within_sensor_output_rails"])
        a4_169 = field_cases[("A4", 169.0)]
        self.assertTrue(a4_169["within_sensor_linear_range"])
        self.assertFalse(a4_169["within_sensor_output_rails"])
        self.assertAlmostEqual(a4_169["output_min_v_corner"], 0.1992, places=12)
        self.assertAlmostEqual(a4_169["output_max_v_corner"], 4.8008, places=12)
        self.assertEqual(len(report["spatial_response_proxy_sweep"]), 5)
        bias_reference = report["magnetic_bias_reference"]
        self.assertEqual(
            bias_reference["status"],
            "reference_based_working_assumption_not_product_measurement",
        )
        self.assertEqual(bias_reference["reported_string_height_field_gauss"], {
            "observed_typical_low": 60.0,
            "observed_typical_high": 100.0,
            "highest_observed_in_sample": 150.0,
        })
        self.assertEqual(bias_reference["converted_field_mt"]["observed_typical_range"], [6.0, 10.0])
        self.assertEqual(bias_reference["converted_field_mt"]["highest_observed_in_sample"], 15.0)
        self.assertEqual(bias_reference["working_nominal_bias_mt"], 8.0)
        self.assertEqual(bias_reference["capture_nominal_bias_mt"], 8.0)
        self.assertEqual(bias_reference["conservative_design_field_stress_mt"], 36.0)
        rail_monitor = report["sensor_rail_monitor"]
        self.assertEqual(
            rail_monitor["status"],
            "synthetic_loaded_divider_capture_and_adc_quantization_verified",
        )
        self.assertEqual(rail_monitor["divider"]["ideal_unloaded_ratio"], 0.5)
        self.assertEqual(len(rail_monitor["cases"]), 9)
        monitor_cases = rail_monitor["cases"]
        self.assertEqual(
            {value: sum(case["sensor_supply_v"] == value for case in monitor_cases)
             for value in (4.5, 5.0, 5.5)},
            {4.5: 3, 5.0: 3, 5.5: 3},
        )
        for case in monitor_cases:
            self.assertLess(case["loaded_divider_ratio"], 0.5)
            self.assertAlmostEqual(
                case["monitor_input_voltage_mean_v"],
                case["expected_monitor_input_voltage_v"],
                places=12,
            )
            self.assertLess(abs(case["monitor_reconstruction_error_v"]), 10.0 / (1 << 16) / 2.0)
            self.assertEqual(case["monitor_adc_clipped_count"], 0)
        for supply_value in (4.5, 5.0, 5.5):
            ordered = [
                case["loaded_divider_ratio"]
                for case in monitor_cases
                if case["sensor_supply_v"] == supply_value
            ]
            self.assertEqual(ordered, sorted(ordered))
        self.assertEqual(
            {case["adc_input_resistance_ohm_at_25c"] for case in monitor_cases},
            {800_000.0, 1_000_000.0, 1_200_000.0},
        )
        source_match = report["differential_source_impedance_matching"]
        self.assertEqual(source_match["status"], "external_dc_thevenin_source_matching_sensitivity_only_not_ads9324_internal_pga_model")
        self.assertEqual(source_match["component_resistor_tolerance_percent_assumption"], 1.0)
        self.assertEqual(source_match["hall_channel"]["case_count"], 162)
        self.assertEqual(source_match["hall_channel"]["cases_per_source_resistance"], 27)
        self.assertEqual(source_match["hall_channel"]["nominal_mismatch_at_100_ohm_source_ohm"], -10.0)
        self.assertEqual(source_match["hall_channel"]["nominal_source_resistance_required_for_exact_match_ohm"], 110.0)
        self.assertEqual(source_match["ain10_monitor"]["case_count"], 27)
        self.assertEqual(source_match["ain10_monitor"]["nominal_mismatch_ohm"], 10.0)
        self.assertEqual(len(source_match["hall_channel"]["summary_by_source_resistance"]), 6)
        self.assertEqual(len(source_match["hall_channel"]["corner_cases"]), 162)
        self.assertEqual(len(source_match["ain10_monitor"]["cases"]), 27)
        compensation = report["ain10_ratiometric_field_compensation"]
        self.assertEqual(
            compensation["status"],
            "synthetic_per_channel_reference_calibration_and_quantized_monitor_compensation_tested",
        )
        self.assertEqual(compensation["reference_supply_v"], 5.0)
        self.assertEqual(compensation["calibration_method"].split(";")[0], "per-channel simulated zero-field and 10 mT field-equivalent captures at 5 V")
        self.assertEqual(len(compensation["cases"]), 57)
        self.assertEqual(compensation["summary"]["case_count"], 57)
        compensation_cases = compensation["cases"]
        self.assertEqual(
            {
                value: sum(case["sensor_supply_v"] == value for case in compensation_cases)
                for value in (4.5, 5.0, 5.5)
            },
            {4.5: 27, 5.0: 3, 5.5: 27},
        )
        self.assertEqual(
            {
                case["adc_input_resistance_ohm_at_25c"]
                for case in compensation_cases
            },
            {800_000.0, 1_000_000.0, 1_200_000.0},
        )
        self.assertTrue(
            all(len(case["per_channel_monitor_compensated_error_mt"]) == 9
                for case in compensation_cases)
        )
        for case in compensation_cases:
            self.assertAlmostEqual(case["field_truth_mean_mt"], 8.0, places=10)
            self.assertLess(abs(case["monitor_supply_estimation_error_v"]), 0.0002)
            if case["sensor_supply_v"] == 5.0:
                self.assertEqual(case["sensitivity_ratiometry_error_fraction"], 0.0)
                self.assertEqual(case["quiescent_ratiometry_error_fraction"], 0.0)
                self.assertLess(case["monitor_compensated_field_error_max_abs_mt"], 0.005)
                self.assertLess(case["uncorrected_field_error_max_abs_mt"], 0.005)
            else:
                self.assertLess(
                    case["monitor_compensated_field_error_max_abs_mt"],
                    case["uncorrected_field_error_max_abs_mt"],
                )
        summary = compensation["summary"]
        self.assertGreater(summary["max_abs_uncorrected_field_error_mt"], 6.2)
        self.assertLess(summary["max_abs_monitor_compensated_field_error_mt"], 0.31)
        self.assertLess(summary["max_abs_oracle_compensated_field_error_mt"], 0.31)
        self.assertLess(summary["max_abs_monitor_supply_estimation_error_v"], 0.0002)
        self.assertLess(summary["max_abs_5v_reference_field_error_mt"], 0.005)
        self.assertGreater(summary["minimum_nonreference_error_reduction_factor"], 18.0)
        supply = report["drv5055_supply_ratiometry"]
        self.assertEqual(supply["recommended_supply_range_v"], [4.5, 5.5])
        self.assertEqual(
            supply["sensitivity_ratiometry_error_fraction_min_typ_max"],
            [-0.025, 0.0, 0.025],
        )
        self.assertEqual(
            supply["quiescent_ratiometry_error_fraction_typical_stress"],
            [-0.002, 0.0, 0.002],
        )
        self.assertIn("not a min/max", supply["quiescent_ratiometry_error_status"])
        self.assertEqual(len(supply["cases"]), 19)
        field_stress = supply["field_headroom_stress_cases"]
        self.assertEqual(len(field_stress), 4)
        stress_by_case = {
            (case["sensor_supply_v"], case["field_polarity"]): case
            for case in field_stress
        }
        self.assertEqual(set(stress_by_case), {
            (4.5, -1), (4.5, 1), (5.5, -1), (5.5, 1)
        })
        for case in field_stress:
            self.assertGreater(case["hall_output_rail_clip_count"], 0)
        self.assertEqual(stress_by_case[(4.5, 1)]["adc_clip_count"], 0)
        self.assertEqual(stress_by_case[(4.5, -1)]["hall_output_rail_clip_count"], 43_200)
        self.assertEqual(stress_by_case[(4.5, 1)]["hall_output_rail_clip_count"], 43_200)
        self.assertEqual(stress_by_case[(5.5, -1)]["hall_output_rail_clip_count"], 34_811)
        self.assertEqual(stress_by_case[(5.5, 1)]["hall_output_rail_clip_count"], 40_205)
        self.assertEqual(stress_by_case[(4.5, -1)]["adc_clip_count"], 0)
        self.assertEqual(stress_by_case[(4.5, 1)]["adc_clip_count"], 0)
        self.assertEqual(stress_by_case[(5.5, -1)]["adc_clip_count"], 0)
        self.assertEqual(stress_by_case[(5.5, 1)]["adc_clip_count"], 43_200)
        self.assertEqual(
            stress_by_case[(4.5, 1)]["quiescent_fraction_corner"],
            drv5055_variant("A2").quiescent_ratio_max_at_25c,
        )
        self.assertEqual(
            stress_by_case[(4.5, -1)]["quiescent_fraction_corner"],
            drv5055_variant("A2").quiescent_ratio_min_at_25c,
        )
        supply_cases = supply["cases"]
        self.assertEqual(
            {value: sum(case["sensor_supply_v"] == value for case in supply_cases)
             for value in (4.5, 5.0, 5.5)},
            {4.5: 9, 5.0: 1, 5.5: 9},
        )
        nominal_supply = next(case for case in supply_cases if case["sensor_supply_v"] == 5.0)
        self.assertEqual(nominal_supply["sensitivity_ratiometry_error_fraction"], 0.0)
        self.assertEqual(nominal_supply["quiescent_ratiometry_error_fraction"], 0.0)
        self.assertEqual(nominal_supply["relative_sensitivity_scale_vs_5v"], 1.0)
        self.assertEqual(nominal_supply["relative_quiescent_scale_vs_5v"], 1.0)
        self.assertTrue(all(case["hall_linear_fraction"] == 1.0 for case in supply_cases))
        self.assertTrue(all(case["hall_output_rail_clip_count"] == 0 for case in supply_cases))
        self.assertTrue(all(case["adc_clip_count"] == 0 for case in supply_cases))
        low_sensitivity_corner = next(
            case for case in supply_cases
            if case["sensor_supply_v"] == 4.5
            and case["sensitivity_ratiometry_error_fraction"] == 0.025
            and case["quiescent_ratiometry_error_fraction"] == 0.002
        )
        high_sensitivity_corner = next(
            case for case in supply_cases
            if case["sensor_supply_v"] == 5.5
            and case["sensitivity_ratiometry_error_fraction"] == -0.025
            and case["quiescent_ratiometry_error_fraction"] == -0.002
        )
        self.assertAlmostEqual(low_sensitivity_corner["relative_sensitivity_scale_vs_5v"], 0.8775)
        self.assertAlmostEqual(high_sensitivity_corner["relative_sensitivity_scale_vs_5v"], 1.1275)
        self.assertAlmostEqual(low_sensitivity_corner["relative_quiescent_scale_vs_5v"], 0.8982)
        self.assertAlmostEqual(high_sensitivity_corner["relative_quiescent_scale_vs_5v"], 1.1022)
        amplitude = report["string_field_amplitude"]
        self.assertEqual(
            amplitude["status"],
            "synthetic_magnetic_observation_input_not_displacement_calibration",
        )
        self.assertEqual(
            amplitude["reference_case_peak_amplitude_mt_by_string"],
            [0.42, 0.38, 0.35, 0.33, 0.30, 0.28, 0.25],
        )
        self.assertEqual(amplitude["stress_amplitude_scales"], [0.5, 1.0, 2.0])
        amplitude_cases = amplitude["cases"]
        self.assertEqual([case["amplitude_scale"] for case in amplitude_cases], [0.5, 1.0, 2.0])
        self.assertEqual(
            [case["hall_linear_fraction"] for case in amplitude_cases],
            [1.0, 1.0, 1.0],
        )
        self.assertTrue(all(case["hall_output_rail_clip_count"] == 0 for case in amplitude_cases))
        self.assertTrue(all(case["adc_clip_count"] == 0 for case in amplitude_cases))
        dynamic_peaks = [case["peak_abs_dynamic_field_mt"] for case in amplitude_cases]
        self.assertLess(dynamic_peaks[0], dynamic_peaks[1])
        self.assertLess(dynamic_peaks[1], dynamic_peaks[2])
        self.assertAlmostEqual(dynamic_peaks[1] / dynamic_peaks[0], 2.0, delta=1e-10)
        self.assertAlmostEqual(dynamic_peaks[2] / dynamic_peaks[1], 2.0, delta=1e-10)
        self.assertTrue(all(6.0 <= item["simulated_field_min_mt"] < 10.0 for item in report["sensor_variants"]))
        self.assertTrue(all(6.0 < item["simulated_field_max_mt"] <= 10.0 for item in report["sensor_variants"]))
        self.assertTrue(all(item["hall_output_rail_clip_count"] == 0 for item in report["sensor_variants"]))
        sensor_response = report["drv5055_sensor_response"]
        self.assertEqual(sensor_response["specified_sensing_bandwidth_hz_typical"], 20_000.0)
        self.assertEqual(sensor_response["specified_propagation_delay_s_typical"], 10e-6)
        self.assertEqual(sensor_response["channel_extra_delay_assumption_s"], [0.0, 2.0e-6])
        self.assertFalse(sensor_response["frequency_response_curve_available_in_datasheet"])
        self.assertFalse(sensor_response["bandwidth_min_max_limits_published"])
        self.assertFalse(sensor_response["propagation_delay_min_max_limits_published"])
        self.assertTrue(sensor_response["model_notes"])
        adc_load = report["ads9324_input_load"]
        self.assertEqual(
            adc_load["input_resistance_ohm"],
            {"minimum": 800_000.0, "typical": 1_000_000.0, "maximum": 1_200_000.0},
        )
        self.assertEqual(adc_load["input_capacitance_f_typical"], 10e-12)
        self.assertEqual(adc_load["input_resistance_drift_ppm_per_c"]["typical"], 10.0)
        self.assertEqual(adc_load["input_resistance_drift_ppm_per_c"]["maximum"], 30.0)
        self.assertEqual(len(adc_load["resistance_corner_sweep"]), 3)
        self.assertEqual(len(adc_load["temperature_drift_projection"]), 4)
        adc_snr = report["ads9324_snr"]
        self.assertEqual(
            adc_snr["snr_db"],
            {"minimum": 85.5, "typical": 87.0},
        )
        self.assertEqual(
            adc_snr["test_conditions"],
            {
                "input_mode": "single-ended",
                "filter_mode": "low-bandwidth",
                "input_range_v_peak": 5.0,
                "input_level_dbfs": -0.1,
                "input_frequency_hz": 1_000.0,
                "datasheet_test_throughput_sps": 1_000_000,
                "minimum_maximum_temperature_range_c": [-40.0, 125.0],
                "typical_temperature_c": 25.0,
            },
        )
        self.assertAlmostEqual(
            adc_snr["equivalent_input_noise_rms_v"]["minimum_snr_case"],
            185.5474569799517e-6,
            delta=1e-12,
        )
        self.assertAlmostEqual(
            adc_snr["equivalent_input_noise_rms_v"]["typical_snr_case"],
            156.11872884755242e-6,
            delta=1e-12,
        )
        self.assertEqual(adc_snr["model_capture_sample_rate_hz"], 96_000)
        self.assertTrue(adc_snr["model_notes"])
        adc_filter = report["ads9324_low_bandwidth_filter"]
        self.assertIn("Figures 6-32/6-33", adc_filter["datasheet_reference"])
        self.assertEqual(adc_filter["typical_minus_3db_frequency_hz"], 25_500.0)
        self.assertAlmostEqual(adc_filter["typical_phase_delay_s"], 6.2e-6)
        curve = adc_filter["magnitude_response"]
        anchor_index = curve["frequency_hz"].index(25_500.0)
        self.assertEqual(curve["typical_db"][anchor_index], -3.0)
        self.assertEqual(len(curve["channel_overlay_approximate_min_db"]), 20)
        self.assertEqual(len(curve["channel_overlay_approximate_max_db"]), 20)
        self.assertEqual(
            [item["sample_rate_hz"] for item in adc_filter["sample_rate_comparison"]],
            [64_000, 96_000, 128_000],
        )
        self.assertTrue(adc_filter["model_notes"])
        resistor_noise = report["passive_resistor_noise"]
        self.assertEqual(resistor_noise["integration_bandwidth_hz"], 48_000.0)
        self.assertEqual(resistor_noise["resistor_temperature_c"], 25.0)
        self.assertEqual(resistor_noise["r1"]["resistance_ohm"], 680.0)
        self.assertEqual(resistor_noise["r2"]["resistance_ohm"], 680.0)
        self.assertGreater(resistor_noise["combined_output_noise_rms_v"], 0.0)
        self.assertGreater(resistor_noise["combined_aliased_output_noise_rms_v"], 0.0)
        self.assertGreater(
            resistor_noise["combined_sampled_total_output_noise_rms_v"],
            resistor_noise["combined_output_noise_rms_v"],
        )
        self.assertEqual(
            resistor_noise["modeled_analog_frequency_range_hz"],
            [0.0, 500_000.0],
        )
        response_envelope = resistor_noise["adc_response_sensitivity_envelope"]
        self.assertEqual(
            response_envelope["status"],
            "approximate_plot_read_sensitivity_not_guaranteed_device_limits",
        )
        self.assertEqual(response_envelope["capture_uses"], "typical")
        estimates = response_envelope["estimates"]
        self.assertEqual(set(estimates), {"lower", "typical", "upper"})
        for source in ("r1", "r2", "combined"):
            for field in (
                "in_band_noise_rms_v",
                "aliased_output_noise_rms_v",
                "sampled_total_output_noise_rms_v",
            ):
                self.assertLessEqual(
                    estimates["lower"][source][field],
                    estimates["typical"][source][field],
                )
                self.assertLessEqual(
                    estimates["typical"][source][field],
                    estimates["upper"][source][field],
                )
        self.assertAlmostEqual(
            estimates["typical"]["combined"]["sampled_total_output_noise_rms_v"],
            resistor_noise["combined_sampled_total_output_noise_rms_v"],
            places=15,
        )
        input_resistance_sensitivity = resistor_noise["adc_input_resistance_sensitivity"]
        self.assertEqual(
            input_resistance_sensitivity["status"],
            "datasheet_input_resistance_corner_sensitivity_only",
        )
        self.assertEqual(
            input_resistance_sensitivity["input_resistance_ohm"],
            {"minimum": 800_000.0, "typical": 1_000_000.0, "maximum": 1_200_000.0},
        )
        self.assertEqual(
            input_resistance_sensitivity["capture_uses_input_resistance_ohm"],
            1_000_000.0,
        )
        self.assertEqual(
            [case["case"] for case in input_resistance_sensitivity["cases"]],
            ["minimum", "typical", "maximum"],
        )
        expected_totals = (0.6852326802205614e-6, 0.6854241916687867e-6, 0.6855519268948428e-6)
        for case, expected in zip(
            input_resistance_sensitivity["cases"], expected_totals
        ):
            self.assertAlmostEqual(
                case["combined"]["sampled_total_output_noise_rms_v"],
                expected,
                delta=1e-12,
            )
        for source in ("r1", "r2", "combined"):
            for metric in (
                "in_band_noise_rms_v",
                "aliased_output_noise_rms_v",
                "sampled_total_output_noise_rms_v",
            ):
                values = [
                    case[source][metric]
                    for case in input_resistance_sensitivity["cases"]
                ]
                self.assertLessEqual(values[0], values[1])
                self.assertLessEqual(values[1], values[2])
        self.assertIn(
            "reported separately",
            " ".join(input_resistance_sensitivity["limitations"]),
        )
        hall_source_sensitivity = resistor_noise["hall_source_resistance_sensitivity"]
        source_points = [0.0, 50.0, 100.0, 150.0, 200.0, 300.0]
        self.assertEqual(
            hall_source_sensitivity["status"],
            "assumed_source_impedance_sensitivity_only_not_datasheet_range",
        )
        self.assertEqual(hall_source_sensitivity["analysis_points_ohm"], source_points)
        self.assertEqual(
            hall_source_sensitivity["capture_uses_source_resistance_ohm_assumed"],
            100.0,
        )
        self.assertEqual(hall_source_sensitivity["sample_rate_hz"], 96_000)
        self.assertEqual(hall_source_sensitivity["adc_response_sensitivity"], "typical")
        self.assertEqual(
            [case["hall_source_resistance_ohm_assumed"] for case in hall_source_sensitivity["cases"]],
            source_points,
        )
        self.assertEqual(
            [case["is_nominal_capture_assumption"] for case in hall_source_sensitivity["cases"]],
            [False, False, True, False, False, False],
        )
        expected_combined_totals_v = [
            0.6987448326357574e-6,
            0.6919966276096078e-6,
            0.6854241916687867e-6,
            0.6790271082430706e-6,
            0.6728036618820717e-6,
            0.6608662622933792e-6,
        ]
        for case, expected in zip(
            hall_source_sensitivity["cases"], expected_combined_totals_v
        ):
            self.assertAlmostEqual(
                case["combined"]["sampled_total_output_noise_rms_v"],
                expected,
                delta=1e-12,
            )
        for source in ("r1", "r2", "combined"):
            for metric in (
                "in_band_noise_rms_v",
                "aliased_output_noise_rms_v",
                "sampled_total_output_noise_rms_v",
            ):
                values = [case[source][metric] for case in hall_source_sensitivity["cases"]]
                self.assertTrue(
                    all(values[i] >= values[i + 1] for i in range(len(values) - 1)),
                    f"{source} {metric} should not increase with the tested source-resistance points",
                )
        nominal_source_case = next(
            case for case in hall_source_sensitivity["cases"]
            if case["hall_source_resistance_ohm_assumed"] == 100.0
        )
        for source in ("r1", "r2", "combined"):
            for metric in (
                "in_band_noise_rms_v",
                "aliased_output_noise_rms_v",
                "sampled_total_output_noise_rms_v",
            ):
                base_metric = {
                    "r1": resistor_noise["r1"],
                    "r2": resistor_noise["r2"],
                    "combined": {
                        "in_band_noise_rms_v": resistor_noise["combined_output_noise_rms_v"],
                        "aliased_output_noise_rms_v": resistor_noise["combined_aliased_output_noise_rms_v"],
                        "sampled_total_output_noise_rms_v": resistor_noise["combined_sampled_total_output_noise_rms_v"],
                    },
                }[source][metric]
                self.assertAlmostEqual(
                    nominal_source_case[source][metric], base_metric, places=15
                )
        self.assertTrue(
            any("no applicable source-noise spectrum" in item
                for item in hall_source_sensitivity["limitations"])
        )
        self.assertEqual(
            resistor_noise["adc_reference_noise"]["status"],
            "not_separately_modelled_no_sourced_spectral_or_integrated_noise_specification",
        )
        self.assertEqual(
            resistor_noise["interference"]["status"],
            "not_injected_in_this_increment",
        )
        noise_split = adc_snr["noise_decomposition"]
        self.assertGreater(noise_split["ideal_quantization_noise_rms_v"], 0.0)
        self.assertGreater(noise_split["typical_snr_residual_gaussian_noise_rms_v"], 0.0)
        self.assertTrue(report["limitations"])
        self.assertEqual(report["sensor_power_budget"]["status"],
                         "unresolved_conflicting_datasheet_representations_do_not_close_regulator_budget")
        self.assertTrue(all(item["adc_clip_count"] == 0 for item in report["sensor_variants"]))


if __name__ == "__main__":
    unittest.main()
