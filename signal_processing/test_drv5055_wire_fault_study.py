import math
import unittest

from drv5055_wire_fault_study import (
    PULLUP_CANDIDATES_OHM,
    SPICE_ABSOLUTE_TOLERANCE_V,
    SUPPLY_POINTS_V,
    _expected_spice_cases,
    _fault_classification,
    _parallel_resistance,
    _spice_number,
    build_drv5055_wire_fault_report,
)


class DRV5055WireFaultStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_drv5055_wire_fault_report()

    def test_parallel_resistance_rejects_invalid_resistors(self):
        self.assertAlmostEqual(_parallel_resistance(10_000.0, 10_000.0), 5_000.0)
        for values in ((0.0, 1.0), (-1.0, 1.0), (float("inf"), 1.0)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                _parallel_resistance(*values)

    def test_report_crosses_both_sensor_variants_and_all_declared_corners(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertTrue(all(self.report["acceptance_checks"].values()))
        self.assertEqual(self.report["sensor_variants"], ["A2", "A3"])
        self.assertEqual(self.report["supply_points_v"], list(SUPPLY_POINTS_V))
        self.assertEqual(self.report["pullup_candidates_ohm"], list(PULLUP_CANDIDATES_OHM))
        self.assertEqual(self.report["case_count"], 161_280)
        self.assertEqual(self.report["sensor_temperature_points_c"], [-40.0, 25.0, 85.0, 125.0])
        self.assertEqual(self.report["magnet_temperature_points_c"], [-40.0, 25.0, 85.0, 125.0])
        self.assertTrue(all(
            math.isfinite(value)
            for variant in self.report["headroom_by_variant_and_field_envelope"].values()
            for field in variant.values()
            for row in field.values()
            for value in (
                row["minimum_sensor_out_v"],
                row["maximum_sensor_out_v"],
                row["minimum_sensor_out_threshold_margin_v"],
                row["minimum_receiver_ainp_threshold_margin_v"],
            )
        ))

    def test_twenty_k_is_only_candidate_that_detects_high_impedance_at_all_supplies(self):
        summary = self.report["pullup_fault_coverage_summary"]
        self.assertTrue(summary["20000"]["high_impedance_detected_at_every_supply"])
        self.assertEqual(
            [key for key, value in summary.items()
             if value["high_impedance_detected_at_every_supply"]],
            ["20000"],
        )
        self.assertEqual(summary["20000"]["supply_case_count"], 5)
        self.assertGreater(summary["20000"]["minimum_high_fault_margin_v"], 0.0)
        self.assertGreater(summary["20000"]["minimum_sensor_out_high_fault_margin_v"], 0.0)
        self.assertTrue(summary["20000"]["sensor_out_high_fault_at_every_supply"])
        self.assertLess(summary["20000"]["maximum_short_to_ground_pullup_current_a"], 1e-3)
        for supply_v in SUPPLY_POINTS_V:
            sample = self.report["driver_high_impedance_detection_by_supply_and_pullup"][f"{supply_v:g}/20000"]
            self.assertLess(sample["adc_ainp_v"], sample["sensor_out_pin_v"])
            self.assertEqual(sample["sensor_out_classification"], "high_fault")
            self.assertEqual(sample["receiver_ainp_classification"], "high_fault")
            self.assertGreater(sample["receiver_ainp_high_fault_margin_v"], 0.0)
        self.assertFalse(summary["33000"]["high_impedance_detected_at_every_supply"])

    def test_fault_table_distinguishes_rail_faults_and_receiver_side_wire_open(self):
        self.assertEqual(_fault_classification(0.0, 5.5), "low_fault")
        self.assertEqual(_fault_classification(5.5, 5.5), "high_fault")
        self.assertEqual(_fault_classification(2.5, 5.0), "normal_or_ambiguous")
        faults = self.report["fault_table_classification"]
        self.assertEqual(faults["vcc_disconnect"], "low_fault")
        self.assertEqual(faults["gnd_disconnect"], "high_fault")
        self.assertEqual(faults["vcc_short_to_out"], "high_fault")
        self.assertEqual(faults["gnd_short_to_out"], "low_fault")
        receiver_faults = self.report["receiver_fault_classification"]
        self.assertEqual(receiver_faults["vcc_disconnect"], "low_fault")
        self.assertEqual(receiver_faults["gnd_disconnect"], "high_fault")
        self.assertEqual(receiver_faults["vcc_short_to_out"], "high_fault")
        self.assertEqual(receiver_faults["gnd_short_to_out"], "low_fault")
        self.assertEqual(receiver_faults["out_wire_open_at_receiver"], "low_fault")

    def test_independent_headroom_result_exposes_a2_risk_without_releasing_a3(self):
        headroom = self.report["headroom_by_variant_and_field_envelope"]
        self.assertGreater(headroom["A2"]["36.0"]["none"]["clipped_case_count"], 0)
        self.assertEqual(headroom["A3"]["36.0"]["none"]["clipped_case_count"], 0)
        self.assertIsNotNone(headroom["A2"]["36.0"]["none"]["clip_witness"])
        self.assertIn("A2 clips", self.report["engineering_findings"]["a2_36mt"]["status"])
        self.assertIn("no output-limit clipping", self.report["engineering_findings"]["a3_36mt"]["status"])
        self.assertEqual(self.report["decisions_not_made"][0], "No DRV5055 suffix (A2/A3) is selected.")

    def test_report_does_not_select_a_pullup_or_claim_a_guaranteed_fault_threshold(self):
        self.assertIn("20 kΩ is the only evaluated", self.report["engineering_findings"]["wire_break_pullup"]["status"])
        self.assertIn("not a component selection", self.report["engineering_findings"]["wire_break_pullup"]["caveat"])
        self.assertTrue(any("application guidance" in item.lower() for item in self.report["limitations"]))
        self.assertIsNone(self.report["spice"])

    def test_ngspice_output_parser_accepts_high_precision_scientific_notation(self):
        self.assertEqual(_spice_number("v(hout_test) = 4.999999999999999e+00\n", "hout_test"), 4.999999999999999)
        with self.assertRaises(RuntimeError):
            _spice_number("no vector here", "missing")
        with self.assertRaises(RuntimeError):
            _spice_number("v(bad) = nan", "bad")

    def test_spice_matrix_covers_every_connected_hiz_and_fault_node(self):
        expected = _expected_spice_cases()
        self.assertEqual(len(expected["normal"]), 24)
        self.assertEqual(len(expected["high_impedance"]), 30)
        self.assertEqual(len(expected["faults"]), 5)
        self.assertIn("a2_low_none", expected["normal"])
        self.assertIn("5_5_20000", expected["high_impedance"])
        self.assertIn("5_20000", expected["high_impedance"])
        self.assertEqual(
            {
                key for key in expected["high_impedance"]
                if key.endswith("_20000")
            },
            {"4_5_20000", "4_95_20000", "5_20000", "5_05_20000", "5_5_20000"},
        )
        self.assertIn("out_wire_open_at_receiver", expected["faults"])

    def test_spice_crosscheck_requires_all_118_node_measurements(self):
        expected = _expected_spice_cases()
        measurements = {
            "simulator": {"name": "ngspice", "version_line": "ngspice-42"},
            "deck": "reference.cir",
            "log": "reference.log",
            "measured": {"normal": {}, "high_impedance": {}, "faults": {}},
        }
        for group in ("normal", "high_impedance", "faults"):
            for key, row in expected[group].items():
                measurements["measured"][group][key] = {
                    "sensor_out_pin_v": row["sensor_out_pin_v"],
                    "adc_ainp_v": row["adc_ainp_v"],
                }

        report = build_drv5055_wire_fault_report(measurements)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(report["spice"]["measurement_count"], 118)
        self.assertEqual(len(report["spice"]["checks"]), 118)
        self.assertLessEqual(report["spice"]["maximum_absolute_dc_error_v"], SPICE_ABSOLUTE_TOLERANCE_V)

        measurements["measured"]["normal"]["a2_low_none"]["sensor_out_pin_v"] += 10.0 * SPICE_ABSOLUTE_TOLERANCE_V
        failed = build_drv5055_wire_fault_report(measurements)
        self.assertEqual(failed["status"], "failed")
        self.assertFalse(failed["acceptance_checks"]["normal_a2_low_none_sensor_out_pin_v_matches_analytic"])


if __name__ == "__main__":
    unittest.main()
