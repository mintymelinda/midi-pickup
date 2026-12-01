import math
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from stage3_spice import (
    ADC_INPUT_RESISTANCE_OHM_CORNERS,
    SOURCE_RESISTANCE_OHM_CORNERS,
    Stage3Case,
    _headroom_report,
    _noise_budget,
    external_transfer,
    make_case,
    render_ngspice_deck,
    run_ngspice_case,
    solve_external_nodes,
    tolerance_corners,
)


class Stage3CaseAndNodalModelTests(unittest.TestCase):
    def test_all_independent_rc_tolerance_corners_are_generated(self):
        corners = tolerance_corners()
        self.assertEqual(len(corners), 16)
        self.assertEqual(len(set(corners)), 16)
        for r1, r2, c1, c2 in corners:
            self.assertIn(r1, (0.99, 1.01))
            self.assertIn(r2, (0.99, 1.01))
            self.assertIn(c1, (0.95, 1.05))
            self.assertIn(c2, (0.95, 1.05))

    def test_case_constructor_propagates_all_component_scales(self):
        case = make_case(100.0, 800_000.0, (1.01, 0.99, 1.05, 0.95))
        self.assertAlmostEqual(case.r1_ohm, 686.8)
        self.assertAlmostEqual(case.r2_ohm, 673.2)
        self.assertAlmostEqual(case.c1_f, 3.465e-9)
        self.assertAlmostEqual(case.c2_f, 3.135e-9)
        self.assertEqual(case.adc_input_resistance_ohm, 800_000.0)

    def test_source_return_match_sweep_exposes_nominal_only_match(self):
        errors = []
        for source in SOURCE_RESISTANCE_OHM_CORNERS:
            case = Stage3Case(source, 1_000_000.0)
            errors.append(case.return_match_error_fraction)
        self.assertGreater(errors[0], 0.08)
        self.assertLess(errors[1], 0.01)
        self.assertGreater(errors[2], 0.11)

    def test_adc_input_resistance_corners_are_the_ti_datasheet_range(self):
        self.assertEqual(
            ADC_INPUT_RESISTANCE_OHM_CORNERS,
            (800_000.0, 1_000_000.0, 1_200_000.0),
        )

    def test_dc_input_nodes_follow_the_sensor_source_and_return_path(self):
        case = Stage3Case(100.0, 1_000_000.0)
        nodes = solve_external_nodes(0.0, case, source_voltage=2.5)
        self.assertGreater(nodes["AINP"].real, 2.49)
        self.assertLess(nodes["AINP"].real, 2.5)
        self.assertGreaterEqual(nodes["AINM"].real, 0.0)
        self.assertLess(nodes["AINM"].real, 0.01)
        self.assertAlmostEqual(
            (nodes["AINP"] - nodes["AINM"]).real,
            external_transfer(0.0, case).real * 2.5,
            places=10,
        )

    def test_external_network_is_low_pass_and_phase_lags(self):
        case = Stage3Case(100.0, 1_000_000.0)
        dc = external_transfer(0.0, case)
        at_8k = external_transfer(8_000.0, case)
        at_48k = external_transfer(48_000.0, case)
        self.assertGreater(abs(at_8k), abs(at_48k))
        self.assertLess(abs(at_8k), abs(dc))
        self.assertLess(np.angle(at_8k), 0.0)

    def test_netlist_keeps_vendor_limits_and_unknown_source_resistance_separate(self):
        case = Stage3Case(300.0, 800_000.0)
        deck = render_ngspice_deck(case)
        self.assertIn("R_SOURCE SRC N_SRC 300", deck)
        self.assertIn("R_ADC_P AINP 0 800000", deck)
        self.assertIn("C_ADC_P AINP 0 1e-11", deck)
        self.assertIn("R_MATCH AINM 0 1470", deck)
        self.assertIn("not a DRV5055 or ADS9324 analog macromodel", deck)

    def test_invalid_case_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            Stage3Case(-1.0, 1_000_000.0)
        with self.assertRaises(ValueError):
            Stage3Case(100.0, 0.0)
        with self.assertRaises(ValueError):
            tolerance_corners(0.0, 0.05)

    def test_a2_a3_a4_headroom_stays_inside_declared_field_and_adc_ranges(self):
        result = _headroom_report(Stage3Case(100.0, 1_000_000.0))
        self.assertEqual(set(result), {"A2", "A3", "A4"})
        for variant in result.values():
            self.assertTrue(variant["sensor_linear_and_output_rails_pass"])
            self.assertTrue(variant["adc_differential_range_pass"])
            self.assertGreater(variant["adc_positive_input_margin_v"], 0.0)
            self.assertIn("not asserted", variant["single_ended_common_mode_limit"])

    def test_passive_noise_budget_is_finite_and_does_not_double_count_adc_quantization(self):
        result = _noise_budget(Stage3Case(100.0, 1_000_000.0))
        self.assertTrue(math.isfinite(result["hall_noise_equivalent_field_rms_mt"]))
        self.assertGreater(result["external_resistor_noise_v_rms_at_adc_input"], 0.0)
        self.assertGreater(result["adc_snr_noise_v_rms_at_adc_input"], 0.0)
        self.assertGreater(result["ideal_quantization_noise_v_rms"], 0.0)
        self.assertIn("not added", result["quantization_not_added_to_combined_total"])


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for SPICE integration")
class NgspiceIntegrationTests(unittest.TestCase):
    def test_ngspice_ac_result_matches_independent_nodal_solution(self):
        case = Stage3Case(100.0, 1_000_000.0)
        with tempfile.TemporaryDirectory() as folder:
            frequencies, values, log = run_ngspice_case(case)
        self.assertGreater(len(frequencies), 100)
        self.assertEqual(values.shape, frequencies.shape)
        for frequency in (1_000.0, 8_000.0, 32_000.0, 48_000.0):
            spice_index = int(np.argmin(np.abs(frequencies - frequency)))
            spice_value = values[spice_index]
            analytic_value = external_transfer(float(frequencies[spice_index]), case)
            self.assertLess(abs(spice_value - analytic_value), 1e-6)
        self.assertNotIn("Error:", log)


if __name__ == "__main__":
    unittest.main()
