import json
import math
import json
import unittest

import numpy as np

from hall_rail_passive_temperature import (
    C0G_CAPACITOR_TOLERANCE_FRACTION,
    C0G_TCR_ABS_MAX_PPM_PER_C,
    RAIL_SETPOINT_ERROR_BUDGET_FRACTION,
    RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C,
    RESISTOR_TCR_ABS_MAX_PPM_PER_C,
    X7R_CAPACITANCE_CHANGE_FRACTION,
    X7R_CAPACITOR_TOLERANCE_FRACTION,
    RailBudgetScenario,
    _loaded_divider_ratio,
    build_passive_rc_temperature_report,
    build_rail_monitor_temperature_report,
    build_resistor_johnson_temperature_report,
    build_sensor_ratiometry_temperature_report,
    build_stage3_rail_passive_temperature_report,
)
from hall_rail_passive_temperature_study import _json_default


class HallRailBudgetTests(unittest.TestCase):
    def test_report_json_encoder_converts_numpy_boolean_scalars(self):
        encoded = json.dumps({"accepted": np.bool_(True)}, default=_json_default)
        self.assertEqual(json.loads(encoded), {"accepted": True})

    def test_rail_budget_split_stays_inside_five_volt_plus_minus_one_percent(self):
        minimum = float("inf")
        maximum = float("-inf")
        for setpoint in (-RAIL_SETPOINT_ERROR_BUDGET_FRACTION, RAIL_SETPOINT_ERROR_BUDGET_FRACTION):
            for sign in (-1.0, 1.0):
                scenario = RailBudgetScenario(setpoint, sign)
                for temperature in (-40.0, 25.0, 85.0, 125.0):
                    voltage = float(scenario.voltage_at(temperature))
                    minimum = min(minimum, voltage)
                    maximum = max(maximum, voltage)
        self.assertGreaterEqual(minimum, 5.0 * 0.99)
        self.assertLessEqual(maximum, 5.0 * 1.01)
        self.assertEqual(RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C, 49.0)

    def test_rail_scenario_rejects_unbudgeted_setpoint_and_tcr(self):
        with self.assertRaises(ValueError):
            RailBudgetScenario(0.006, 1.0)
        with self.assertRaises(ValueError):
            RailBudgetScenario(0.0, 1.0, 50.0)
        with self.assertRaises(ValueError):
            RailBudgetScenario(0.0, 0.0)

    def test_loaded_ain10_ratio_is_not_an_unloaded_half_divider(self):
        ratio = float(_loaded_divider_ratio(10_000.0, 10_000.0, 1_000_000.0))
        self.assertAlmostEqual(ratio, 0.4975124378109453, places=12)
        self.assertLess(ratio, 0.5)

    def test_rail_monitor_matrix_crosses_all_six_temperature_domains(self):
        report = build_rail_monitor_temperature_report()
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["case_count"], 524_288)
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(
            set(report["temperature_axes"]),
            {"hall_sensor", "magnet", "sensor_rail", "divider_top", "divider_bottom", "adc_input"},
        )
        self.assertEqual(report["divider_and_monitor"]["adc_monitor_clip_count"], 0)
        self.assertEqual(report["rail_budget"]["target_failure_count"], 0)
        self.assertEqual(report["rail_budget"]["drv5055_operating_range_failure_count"], 0)
        monitor_error = report["divider_and_monitor"][
            "maximum_absolute_relative_estimation_error_fraction"
        ]
        self.assertTrue(math.isfinite(monitor_error))
        self.assertGreater(monitor_error, 0.0)
        self.assertTrue(report["divider_and_monitor"]["maximum_error_witness"])

    def test_hall_sensor_magnet_stc_and_quiescent_drift_are_independent(self):
        report = build_sensor_ratiometry_temperature_report()
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["case_count"], 288)
        self.assertEqual(report["25c_sre_qre_case_count"], 4)
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertTrue(math.isfinite(report["maximum_abs_field_error_mt_from_sensor_magnet_and_vq_temp"]))
        self.assertTrue(math.isfinite(report["maximum_abs_field_error_mt_from_25c_sre_qre"]))

    def test_passive_rc_matrix_keeps_component_and_adc_temperatures_independent(self):
        report = build_passive_rc_temperature_report()
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["total_case_count"], 1_048_576)
        self.assertEqual(report["case_count_per_dielectric"], 524_288)
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(set(report["temperature_axes"]), {"r1", "r2", "return_resistor", "c1", "c2", "adc_input"})
        self.assertEqual(report["component_benchmarks"]["X7R"]["temperature_change_fraction"], 0.15)
        self.assertEqual(report["component_benchmarks"]["C0G"]["tcr_abs_max_ppm_per_c"], 30.0)
        self.assertEqual(report["component_benchmarks"]["resistors"]["tcr_abs_max_ppm_per_c"], 100.0)
        self.assertEqual(X7R_CAPACITANCE_CHANGE_FRACTION, 0.15)
        self.assertEqual(X7R_CAPACITOR_TOLERANCE_FRACTION, 0.10)
        self.assertEqual(C0G_CAPACITOR_TOLERANCE_FRACTION, 0.05)
        self.assertEqual(C0G_TCR_ABS_MAX_PPM_PER_C, 30.0)
        self.assertTrue(all(math.isfinite(value) for value in report["maximum_absolute_gain_change_db_by_frequency"]))
        self.assertTrue(all(math.isfinite(value) for value in report["maximum_absolute_phase_change_deg_by_frequency"]))
        self.assertGreater(report["maximum_absolute_return_thevenin_mismatch_fraction"], 0.0)

    def test_r1_and_r2_johnson_noise_temperatures_are_independent(self):
        report = build_resistor_johnson_temperature_report()
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["case_count"], 64)
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(
            {row["r1_temperature_c"] for row in report["cases"]},
            {-40.0, 25.0, 85.0, 125.0},
        )
        self.assertEqual(
            {row["r2_temperature_c"] for row in report["cases"]},
            {-40.0, 25.0, 85.0, 125.0},
        )
        self.assertGreater(report["maximum_combined_output_noise_rms_v"], 0.0)

    def test_top_level_stage3_temperature_report_requires_every_substudy(self):
        report = build_stage3_rail_passive_temperature_report()
        self.assertEqual(report["status"], "passed")
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(report["rail_monitor"]["case_count"], 524_288)
        self.assertEqual(report["passive_rc"]["total_case_count"], 1_048_576)
        self.assertEqual(report["sensor_ratiometry"]["case_count"], 288)
        self.assertEqual(report["resistor_johnson_noise"]["case_count"], 64)
        # The full report is passed directly to the JSON artifact generator.
        # This catches NumPy scalar/bool values that standard json.dumps rejects.
        encoded = json.dumps(report, allow_nan=False)
        self.assertGreater(len(encoded), 1000)


if __name__ == "__main__":
    unittest.main()
