import json
import shutil
import tempfile
import unittest
from pathlib import Path

from hall_afe_spice import run_hall_afe_spice_study


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for the SPICE reference-cell test")
class HallAfeSpiceReferenceCellTests(unittest.TestCase):
    def test_nominal_and_headroom_corners_match_the_analytical_model(self):
        with tempfile.TemporaryDirectory(prefix="midi-pickup-hall-spice-") as temporary:
            report = run_hall_afe_spice_study(output_dir=Path(temporary))

        self.assertIn("ngspice-", report["simulator"]["version_line"].lower())
        self.assertEqual(
            report["status"],
            "passed",
            msg=json.dumps(
                {
                    "acceptance_checks": report["acceptance_checks"],
                    "cases": report["cases"],
                },
                indent=2,
                sort_keys=True,
            ),
        )
        self.assertEqual(
            [case["name"] for case in report["cases"]],
            ["nominal", "negative_field_headroom", "positive_field_headroom"],
        )
        self.assertTrue(all(report["acceptance_checks"].values()))

        for case in report["cases"]:
            with self.subTest(case=case["name"]):
                self.assertTrue(all(case["operating_point_checks"].values()))
                self.assertGreater(case["operating_point"]["hall_raw_v"], 0.2)
                self.assertLess(
                    case["operating_point"]["hall_raw_v"],
                    case["parameters"]["vcc"] - 0.2,
                )

        nominal = report["cases"][0]
        self.assertIn(
            "AINP-AINM",
            nominal["ac_comparison"]["comparison_scope"],
        )
        self.assertIn(
            "measured_offline_ads9324_output_peak_v",
            nominal["transient_comparison"],
        )
        self.assertLessEqual(
            nominal["ac_comparison"]["max_abs_magnitude_error_db"],
            report["acceptance_tolerances"]["max_abs_ac_magnitude_error_db"],
        )
        self.assertLessEqual(
            nominal["ac_comparison"]["max_abs_phase_error_deg"],
            report["acceptance_tolerances"]["max_abs_ac_phase_error_deg"],
        )
        self.assertLessEqual(
            nominal["transient_comparison"]["relative_amplitude_error_fraction"],
            report["acceptance_tolerances"]["max_relative_transient_amplitude_error"],
        )


if __name__ == "__main__":
    unittest.main()
