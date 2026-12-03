import math
import shutil
import tempfile
import unittest
from pathlib import Path

from hall_afe_design import (
    ADS9324Candidate,
    ADS9324_INPUT_RESISTANCE_MAX_OHM,
    ADS9324_INPUT_RESISTANCE_MIN_OHM,
    ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C,
    ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_TYPICAL_PPM_PER_C,
    ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
)
from hall_afe_input_resistance_temperature_spice import (
    DRIFT_SCENARIOS,
    TEMPERATURE_POINTS_C,
    build_input_resistance_temperature_scenarios,
    build_temperature_return_cases,
    run_hall_afe_input_resistance_temperature_study,
)


class ADS9324InputResistanceTemperatureModelTests(unittest.TestCase):
    def test_thermal_drift_is_applied_to_typical_value_only(self):
        adc = ADS9324Candidate()
        self.assertAlmostEqual(
            adc.input_resistance_with_temperature_drift(
                -40.0,
                drift_ppm_per_c=10.0,
                drift_sign=1.0,
            ),
            999_350.0,
        )
        self.assertAlmostEqual(
            adc.input_resistance_with_temperature_drift(
                -40.0,
                drift_ppm_per_c=30.0,
                drift_sign=1.0,
            ),
            998_050.0,
        )
        self.assertAlmostEqual(
            adc.input_resistance_with_temperature_drift(
                125.0,
                drift_ppm_per_c=10.0,
                drift_sign=1.0,
            ),
            1_001_000.0,
        )
        self.assertAlmostEqual(
            adc.input_resistance_with_temperature_drift(
                125.0,
                drift_ppm_per_c=30.0,
                drift_sign=1.0,
            ),
            1_003_000.0,
        )
        self.assertAlmostEqual(
            adc.input_resistance_with_temperature_drift(
                125.0,
                drift_ppm_per_c=30.0,
                drift_sign=-1.0,
            ),
            997_000.0,
        )

    def test_temperature_drift_rejects_minimum_or_maximum_base_resistance(self):
        for base_resistance in (
            ADS9324_INPUT_RESISTANCE_MIN_OHM,
            ADS9324_INPUT_RESISTANCE_MAX_OHM,
        ):
            adc = ADS9324Candidate(input_resistance_ohm=base_resistance)
            with self.subTest(base_resistance=base_resistance):
                with self.assertRaises(ValueError):
                    adc.input_resistance_with_temperature_drift(
                        125.0,
                        drift_ppm_per_c=30.0,
                        drift_sign=1.0,
                    )

    def test_temperature_drift_rejects_out_of_range_temperature_and_coefficient(self):
        adc = ADS9324Candidate()
        with self.assertRaises(ValueError):
            adc.input_resistance_with_temperature_drift(
                125.1,
                drift_ppm_per_c=30.0,
                drift_sign=1.0,
            )
        with self.assertRaises(ValueError):
            adc.input_resistance_with_temperature_drift(
                25.0,
                drift_ppm_per_c=30.1,
                drift_sign=1.0,
            )

    def test_nine_temperature_scenarios_are_distinct_and_inside_datasheet_envelope(self):
        scenarios = build_input_resistance_temperature_scenarios()
        self.assertEqual(len(scenarios), 9)
        self.assertEqual(
            {item["temperature_c"] for item in scenarios},
            set(TEMPERATURE_POINTS_C),
        )
        self.assertEqual(
            {item["drift_class"] for item in scenarios if item["drift_class"] != "reference"},
            {name for name, _ in DRIFT_SCENARIOS},
        )
        self.assertEqual(
            {item["drift_sign"] for item in scenarios},
            {-1.0, 0.0, 1.0},
        )
        values = [item["input_resistance_ohm"] for item in scenarios]
        self.assertEqual(len(values), len(set(values)))
        self.assertGreaterEqual(min(values), ADS9324_INPUT_RESISTANCE_MIN_OHM)
        self.assertLessEqual(max(values), ADS9324_INPUT_RESISTANCE_MAX_OHM)
        self.assertEqual(
            next(item for item in scenarios if item["temperature_c"] == 25.0)[
                "input_resistance_ohm"
            ],
            ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
        )

    def test_full_datasheet_resistance_limits_are_not_multiplied_by_drift(self):
        minimum = ADS9324Candidate(
            input_resistance_ohm=ADS9324_INPUT_RESISTANCE_MIN_OHM
        )
        with self.assertRaises(ValueError):
            minimum.input_resistance_with_temperature_drift(
                -40.0,
                drift_ppm_per_c=ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C,
                drift_sign=-1.0,
            )
        self.assertEqual(
            ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_TYPICAL_PPM_PER_C,
            10.0,
        )


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for ADC temperature SPICE test")
class ADS9324InputResistanceTemperatureSpiceTests(unittest.TestCase):
    def test_all_162_temperature_source_and_return_cases_pass(self):
        definitions = build_temperature_return_cases()
        self.assertEqual(len(definitions), 162)
        self.assertEqual(
            {item["source_resistance_ohm"] for item in definitions},
            {0.0, 50.0, 100.0, 150.0, 200.0, 300.0},
        )
        self.assertEqual(
            {item["temperature_c"] for item in definitions},
            set(TEMPERATURE_POINTS_C),
        )
        self.assertEqual(
            {item["return_policy"] for item in definitions},
            {"existing_fixed", "nominal_fixed", "selectable_nearest_10_ohm"},
        )

        with tempfile.TemporaryDirectory(prefix="midi-pickup-ads9324-rin-temperature-") as temporary:
            report = run_hall_afe_input_resistance_temperature_study(
                output_dir=Path(temporary)
            )

        self.assertEqual(report["status"], "passed")
        self.assertIn("ngspice-", report["simulator"]["version_line"].lower())
        self.assertEqual(report["case_count"], 162)
        self.assertTrue(all(report["acceptance_checks"].values()))
        self.assertEqual(
            report["datasheet_input_resistance_specification"]["minimum_ohm"],
            800_000.0,
        )
        self.assertEqual(
            report["datasheet_input_resistance_specification"]["typical_ohm_at_25c"],
            1_000_000.0,
        )
        self.assertEqual(
            report["datasheet_input_resistance_specification"]["maximum_ohm"],
            1_200_000.0,
        )
        self.assertIn(
            "not stacked",
            report["thermal_model"]["important_separation"],
        )
        self.assertEqual(
            sum(item["case_count"] for item in report["policy_summary"].values()),
            162,
        )
        self.assertEqual(
            [report["temperature_summary"][str(temp)]["case_count"] for temp in TEMPERATURE_POINTS_C],
            [72, 18, 72],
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

        # Both return extremes are intentionally included; a temperature
        # coefficient table does not state the sign of the resistance drift.
        for summary in report["temperature_summary"].values():
            self.assertTrue(math.isfinite(summary["max_abs_hall_dc_error_v"]))
            self.assertTrue(math.isfinite(summary["max_abs_ain10_dc_error_v"]))


if __name__ == "__main__":
    unittest.main()
