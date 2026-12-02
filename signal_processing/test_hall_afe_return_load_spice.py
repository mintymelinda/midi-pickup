import shutil
import tempfile
import unittest
from pathlib import Path

from hall_afe_return_load_spice import (
    ADC_INPUT_RESISTANCE_POINTS_OHM,
    HALL_SOURCE_RESISTANCE_POINTS_OHM,
    RETURN_POLICIES,
    build_return_load_cases,
    run_hall_afe_return_load_study,
)


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for return/load SPICE test")
class HallAfeReturnLoadSpiceTests(unittest.TestCase):
    def test_return_policies_and_adc_load_sensitivity_pass_all_54_cases(self):
        definitions = build_return_load_cases()
        self.assertEqual(len(definitions), 54)
        self.assertEqual(
            {case["source_resistance_ohm"] for case in definitions},
            set(HALL_SOURCE_RESISTANCE_POINTS_OHM),
        )
        self.assertEqual(
            {case["adc_input_resistance_ohm"] for case in definitions},
            set(ADC_INPUT_RESISTANCE_POINTS_OHM),
        )
        self.assertEqual(
            {case["return_policy"] for case in definitions},
            set(RETURN_POLICIES),
        )

        by_policy = {
            policy: [case for case in definitions if case["return_policy"] == policy]
            for policy in RETURN_POLICIES
        }
        self.assertTrue(all(len(cases) == 18 for cases in by_policy.values()))

        # Existing and nominal fixed choices remain fixed across the sweep.
        self.assertEqual(
            {case["negative_return_ohm"] for case in by_policy["existing_fixed"]},
            {1470.0},
        )
        self.assertEqual(
            {case["negative_return_ohm"] for case in by_policy["nominal_fixed"]},
            {1460.0},
        )
        # The selectable option follows the positive-path Thevenin estimate
        # in 10-ohm increments, without claiming a production trim topology.
        selectable = by_policy["selectable_nearest_10_ohm"]
        for case in selectable:
            expected = 10.0 * round(
                (
                    case["source_resistance_ohm"] + 680.0 + 680.0
                ) / 10.0
            )
            self.assertEqual(case["negative_return_ohm"], expected)
            self.assertEqual(case["negative_return_ohm"] % 10.0, 0.0)

        with tempfile.TemporaryDirectory(prefix="midi-pickup-return-load-spice-") as temporary:
            report = run_hall_afe_return_load_study(output_dir=Path(temporary))

        self.assertEqual(report["status"], "passed")
        self.assertIn("ngspice-", report["simulator"]["version_line"].lower())
        self.assertEqual(report["case_count"], 54)
        self.assertEqual(
            report["case_counts"],
            {
                "source_resistance_points": 6,
                "adc_input_resistance_points": 3,
                "return_policies": 3,
            },
        )
        self.assertEqual(
            report["input_resistance_sensitivity_ohm"]["values"],
            list(ADC_INPUT_RESISTANCE_POINTS_OHM),
        )
        self.assertIn(
            "not asserted datasheet guaranteed limits",
            report["input_resistance_sensitivity_ohm"]["classification"],
        )
        self.assertTrue(all(report["acceptance_checks"].values()))

        self.assertLessEqual(
            report["policy_summary"]["existing_fixed"]["max_hall_return_mismatch_fraction"],
            0.12,
        )
        self.assertLessEqual(
            report["policy_summary"]["nominal_fixed"]["max_hall_return_mismatch_fraction"],
            0.13,
        )
        self.assertLessEqual(
            report["policy_summary"]["selectable_nearest_10_ohm"]["max_hall_return_mismatch_fraction"],
            report["acceptance_tolerances"]["selectable_hall_return_mismatch_fraction"],
        )
        self.assertLessEqual(
            report["policy_summary"]["selectable_nearest_10_ohm"]["max_monitor_return_mismatch_fraction"],
            report["acceptance_tolerances"]["selectable_monitor_return_mismatch_fraction"],
        )

        for case in report["cases"]:
            with self.subTest(case=case["name"]):
                self.assertTrue(all(case["checks"].values()))
                self.assertLessEqual(
                    case["max_abs_hall_dc_error_v"],
                    report["acceptance_tolerances"]["operating_point_voltage_error_v"],
                )
                self.assertLessEqual(
                    abs(case["ain10_dc_error_v"]),
                    report["acceptance_tolerances"]["operating_point_voltage_error_v"],
                )


if __name__ == "__main__":
    unittest.main()
