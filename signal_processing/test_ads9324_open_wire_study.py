import math
import unittest

from ads9324_open_wire_study import (
    ADC_INPUT_FULL_SCALE_PEAK_V,
    ADC_RESOLUTION_BITS,
    DATASHEET_OPEN_WIRE_TABLE,
    HALL_ZERO_FIELD_OUTPUT_V,
    PULL_DOWN_VALUES_OHM,
    _hall_connected_gain,
    _monitor_divider_ratio,
    _parallel_resistance,
    build_ads9324_open_wire_report,
)


class ADS9324OpenWireStudyTests(unittest.TestCase):
    def test_parallel_resistance_rejects_non_positive_or_non_finite_inputs(self):
        self.assertAlmostEqual(_parallel_resistance(10_000.0, 10_000.0), 5_000.0)
        for values in ((0.0, 1.0), (-1.0, 1.0), (float("nan"), 1.0)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                _parallel_resistance(*values)

    def test_hall_dc_gain_includes_the_adc_input_and_candidate_pull_down(self):
        baseline = _hall_connected_gain(None)
        gains = [_hall_connected_gain(value) for value in PULL_DOWN_VALUES_OHM]
        self.assertGreater(baseline, gains[0])
        self.assertTrue(all(left < right for left, right in zip(gains, gains[1:])))
        self.assertAlmostEqual(gains[0], 0.6307317750053612, places=12)
        self.assertAlmostEqual(gains[-1], 0.8714900737280602, places=12)

    def test_ain10_monitor_is_loaded_by_the_same_pull_down_values(self):
        baseline = _monitor_divider_ratio(None)
        ratios = [_monitor_divider_ratio(value) for value in PULL_DOWN_VALUES_OHM]
        self.assertAlmostEqual(baseline, 0.4975124378109453, places=12)
        self.assertTrue(all(0.0 < value < baseline for value in ratios))
        self.assertTrue(all(left < right for left, right in zip(ratios, ratios[1:])))

    def test_datasheet_table_is_recorded_without_interpolating_hi_z_row(self):
        report = build_ads9324_open_wire_report()
        self.assertEqual(report["status"], "not_run")
        self.assertEqual(len(DATASHEET_OPEN_WIRE_TABLE), 4)
        self.assertEqual(
            [row["open_wire_safe_lsb16"] for row in report["datasheet"]["rpd_table"]],
            [2, 4, 6, 8],
        )
        self.assertEqual(
            [row["single_ended_lsb16"] for row in report["datasheet"]["rpd_table"]],
            [15, 30, 45, 60],
        )
        self.assertEqual(report["datasheet"]["single_ended_mode_cm_range"], "101b")
        self.assertEqual(
            report["datasheet"]["single_ended_open_wire_safe_mode_cm_range"],
            "110b",
        )
        self.assertIn("not used", report["no_pull_down_baseline"]["datasheet_note"])

    def test_report_exposes_signal_and_monitor_loading_trade_off(self):
        report = build_ads9324_open_wire_report()
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(len(report["cases"]), 5)
        self.assertIsNone(report["cases"][0]["pull_down_resistance_ohm"])
        for case in report["cases"][1:]:
            self.assertGreater(case["hall_signal_attenuation_relative_to_no_pull_down_fraction"], 0.0)
            self.assertLess(case["hall_gain_relative_to_no_pull_down"], 1.0)
            self.assertGreater(case["ainp_ainm_thevenin_mismatch_fraction"], 0.0)
            self.assertLess(case["ain10_loaded_divider_ratio"], report["cases"][0]["ain10_loaded_divider_ratio"])
            self.assertIsNotNone(case["datasheet_table_7_4"])
        self.assertAlmostEqual(
            report["cases"][-1]["hall_signal_attenuation_relative_to_no_pull_down_fraction"],
            0.12723755076429688,
            places=12,
        )
        self.assertAlmostEqual(
            report["cases"][-1]["ain10_loaded_divider_ratio"],
            0.33222591362126247,
            places=12,
        )

    def test_spice_crosscheck_requires_all_connected_open_and_monitor_nodes(self):
        analytical = build_ads9324_open_wire_report()
        measured = {
            "simulator": {"name": "ngspice", "version_line": "ngspice-42"},
            "deck": "reference.cir",
            "log": "reference.log",
            "hall_connected": {},
            "hall_open_positive_v": {},
            "monitor_positive_v": {},
        }
        for case in analytical["cases"]:
            name = case["name"]
            measured["hall_connected"][name] = {
                "positive_v": HALL_ZERO_FIELD_OUTPUT_V * case["hall_connected_dc_gain"],
                "negative_v": 0.0,
            }
            measured["monitor_positive_v"][name] = (
                5.0 * case["ain10_loaded_divider_ratio"]
            )
            if name != "none":
                measured["hall_open_positive_v"][name] = 0.0

        report = build_ads9324_open_wire_report(measured)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertLessEqual(
            report["spice"]["maximum_absolute_dc_error_v"],
            report["spice"]["absolute_dc_tolerance_v"],
        )


if __name__ == "__main__":
    unittest.main()
