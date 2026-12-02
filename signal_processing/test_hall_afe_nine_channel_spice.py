import shutil
import tempfile
import unittest
from pathlib import Path

from hall_afe_nine_channel_spice import (
    CHANNELS,
    SENSOR_SUPPLY_CASES_V,
    run_hall_afe_nine_channel_study,
)


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for the multi-channel SPICE test")
class HallAfeNineChannelSpiceTests(unittest.TestCase):
    def test_nine_independent_hall_channels_and_ain10_pass_supply_corners(self):
        with tempfile.TemporaryDirectory(prefix="midi-pickup-nine-hall-spice-") as temporary:
            report = run_hall_afe_nine_channel_study(output_dir=Path(temporary))

        self.assertEqual(report["status"], "passed")
        self.assertIn("ngspice-", report["simulator"]["version_line"].lower())
        self.assertEqual(report["architecture"]["string_sensor_channels"], 7)
        self.assertEqual(report["architecture"]["outer_reference_channels"], 2)
        self.assertEqual(report["architecture"]["hall_observation_channels"], 9)
        self.assertEqual(report["architecture"]["sensor_supply_monitor_adc_channel"], 10)
        self.assertFalse(report["architecture"]["pre_adc_summing"])
        self.assertEqual([case["sensor_supply_v"] for case in report["cases"]], list(SENSOR_SUPPLY_CASES_V))
        self.assertEqual(len(CHANNELS), 9)
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertIn(
            "AINP-AINM",
            report["cases"][0]["ac_comparison"]["comparison_scope"],
        )
        self.assertIn(
            "digitized ADC magnitude-only",
            report["cases"][0]["transient_comparison"]["postprocessing"],
        )

        for case in report["cases"]:
            with self.subTest(supply_v=case["sensor_supply_v"]):
                self.assertEqual(len(case["channels"]), 9)
                for channel in case["channels"]:
                    with self.subTest(channel=channel["name"]):
                        self.assertTrue(all(channel["checks"].values()))
                        self.assertLessEqual(
                            abs(channel["adc_error_v"]),
                            report["acceptance_tolerances"]["operating_point_voltage_error_v"],
                        )
                self.assertTrue(all(case["ain10_monitor"]["checks"].values()))
                self.assertLess(
                    case["ain10_monitor"]["loaded_divider_ratio"],
                    0.5,
                )
                self.assertGreater(
                    case["ain10_monitor"]["ngspice_voltage_v"],
                    0.0,
                )

                self.assertLessEqual(
                    case["ac_comparison"]["max_abs_magnitude_error_db"],
                    report["acceptance_tolerances"]["max_abs_ac_magnitude_error_db"],
                )
                self.assertLessEqual(
                    case["ac_comparison"]["max_abs_phase_error_deg"],
                    report["acceptance_tolerances"]["max_abs_ac_phase_error_deg"],
                )
                self.assertLessEqual(
                    case["transient_comparison"]["relative_amplitude_error_fraction"],
                    report["acceptance_tolerances"]["max_relative_transient_amplitude_error"],
                )
                self.assertLessEqual(
                    case["transient_comparison"]["maximum_unstimulated_channel_or_monitor_peak_to_peak_v"],
                    report["acceptance_tolerances"]["max_unstimulated_channel_or_monitor_ripple_v"],
                )


if __name__ == "__main__":
    unittest.main()
