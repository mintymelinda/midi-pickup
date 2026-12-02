import shutil
import tempfile
import unittest
from pathlib import Path

from hall_afe_tolerance_spice import (
    HALL_SOURCE_RESISTANCE_POINTS_OHM,
    build_tolerance_cases,
    run_hall_afe_tolerance_study,
)


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for the tolerance SPICE test")
class HallAfeToleranceSpiceTests(unittest.TestCase):
    def test_filter_source_and_monitor_tolerance_cases_pass_analytical_cross_checks(self):
        definitions = build_tolerance_cases()
        self.assertEqual(len(definitions), 30)
        self.assertEqual(
            sum(item["category"] == "hall_filter_component_tolerance" for item in definitions),
            16,
        )
        self.assertEqual(
            sorted(
                item["source_resistance_ohm"]
                for item in definitions
                if item["category"] == "hall_source_resistance_sensitivity"
            ),
            list(HALL_SOURCE_RESISTANCE_POINTS_OHM),
        )
        self.assertEqual(
            sum(item["category"] == "ain10_divider_and_return_tolerance" for item in definitions),
            8,
        )

        with tempfile.TemporaryDirectory(prefix="midi-pickup-hall-tolerance-spice-") as temporary:
            report = run_hall_afe_tolerance_study(output_dir=Path(temporary))

        self.assertEqual(report["status"], "passed")
        self.assertIn("ngspice-", report["simulator"]["version_line"].lower())
        self.assertEqual(report["case_count"], 30)
        self.assertEqual(report["reference_supply_v"], 5.0)
        self.assertEqual(
            report["case_counts_by_category"],
            {
                "hall_filter_component_tolerance": 16,
                "hall_source_resistance_sensitivity": 6,
                "ain10_divider_and_return_tolerance": 8,
            },
        )
        self.assertTrue(all(report["acceptance_checks"].values()))

        for case in report["cases"]:
            with self.subTest(case=case["name"]):
                self.assertTrue(all(case["checks"].values()))
                self.assertLessEqual(
                    case["max_abs_hall_dc_error_v"],
                    report["acceptance_tolerances"]["operating_point_voltage_error_v"],
                )
                self.assertLessEqual(
                    abs(case["ain10_error_v"]),
                    report["acceptance_tolerances"]["operating_point_voltage_error_v"],
                )

        # This is a sensitivity result, not a pass/fail CMRR specification:
        # the fixed 1.47 kohm negative return only balances the declared
        # positive-path source assumption near 100 ohms.
        mismatch = report["signal_return_impedance_sensitivity"]
        self.assertEqual(
            [item["source_resistance_ohm"] for item in mismatch],
            list(HALL_SOURCE_RESISTANCE_POINTS_OHM),
        )
        self.assertLess(mismatch[2]["mismatch_fraction"], 0.01)
        self.assertGreater(max(item["mismatch_fraction"] for item in mismatch), 0.10)


if __name__ == "__main__":
    unittest.main()
