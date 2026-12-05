import math
import shutil
import tempfile
import unittest
from pathlib import Path

from stage3_shared_rail_return import (
    CURRENT_SCENARIOS_MA,
    CHANNELS,
    SharedRailNetwork,
    _compare_case,
    analyze_dc,
    render_spice_netlist,
    run_ngspice,
)


class SharedRailReturnModelTests(unittest.TestCase):
    def test_ideal_reference_preserves_existing_hall_dc_observations(self):
        report = analyze_dc(SharedRailNetwork())
        self.assertAlmostEqual(report["shared_positive_rail_bus_v"], 5.0, places=12)
        self.assertAlmostEqual(
            report["shared_sensor_return_bus_v_relative_to_adc_ground"], 0.0, places=12
        )
        self.assertAlmostEqual(report["ain10_positive_v"], 5.0 * report["ain10_monitor_ratio"])
        self.assertEqual(len(report["channels"]), 9)
        for channel in report["channels"]:
            self.assertAlmostEqual(channel["local_vcc_v"], 5.0, places=12)
            self.assertAlmostEqual(channel["local_ground_v_relative_to_adc_ground"], 0.0, places=12)
            self.assertAlmostEqual(channel["ain_error_vs_ideal_v"], 0.0, places=12)
            self.assertTrue(channel["linear_output_headroom_ok"])

    def test_common_supply_and_return_droop_follow_kirchhoff_current(self):
        network = SharedRailNetwork(
            supply_common_ohm=0.10,
            supply_branch_ohm=0.05,
            return_common_ohm=0.20,
            return_branch_ohm=0.03,
            sensor_currents_a=(0.005,) * 9,
        )
        report = analyze_dc(network)
        total = 9 * 0.005
        monitor_parallel = 1.0 / (1.0 / 10_000.0 + 1.0 / 1_000_000.0)
        monitor_path = 10_000.0 + monitor_parallel
        expected_bus = (5.0 - 0.10 * total) / (1.0 + 0.10 / monitor_path)
        self.assertAlmostEqual(report["shared_positive_rail_bus_v"], expected_bus)
        self.assertAlmostEqual(report["ain10_monitor_current_a"], expected_bus / monitor_path)
        self.assertAlmostEqual(report["regulator_source_current_a"], total + expected_bus / monitor_path)
        self.assertAlmostEqual(
            report["shared_sensor_return_bus_v_relative_to_adc_ground"],
            0.20 * total,
        )
        channel = report["channels"][0]
        self.assertAlmostEqual(channel["local_vcc_v"], expected_bus - 0.05 * 0.005)
        self.assertAlmostEqual(
            channel["local_ground_v_relative_to_adc_ground"],
            0.20 * total + 0.03 * 0.005,
        )
        # Local return rise is larger than the ratiometric supply-drop term in this corner.
        self.assertGreater(channel["ain_error_vs_ideal_v"], 0.0)

    def test_ain10_positive_rail_monitor_does_not_observe_return_bus_rise(self):
        ideal = analyze_dc(SharedRailNetwork())
        lifted_return = analyze_dc(
            SharedRailNetwork(return_common_ohm=0.25, sensor_currents_a=(0.005,) * 9)
        )
        self.assertAlmostEqual(
            ideal["ain10_positive_v"],
            lifted_return["ain10_positive_v"],
            places=12,
        )
        self.assertGreater(
            lifted_return["shared_sensor_return_bus_v_relative_to_adc_ground"],
            0.0,
        )
        self.assertGreater(
            abs(lifted_return["channels"][0]["rail_monitor_based_residual_v"]),
            0.0,
        )

    def test_channel_specific_currents_are_independent_model_inputs(self):
        currents = tuple((index + 1) * 0.001 for index in range(9))
        report = analyze_dc(
            SharedRailNetwork(
                supply_common_ohm=0.04,
                supply_branch_ohm=0.01,
                return_common_ohm=0.03,
                return_branch_ohm=0.02,
                sensor_currents_a=currents,
            )
        )
        self.assertEqual([row["sensor_current_a"] for row in report["channels"]], list(currents))
        self.assertGreater(
            report["channels"][-1]["local_ground_v_relative_to_adc_ground"],
            report["channels"][0]["local_ground_v_relative_to_adc_ground"],
        )
        self.assertLess(
            report["channels"][-1]["local_vcc_v"],
            report["channels"][0]["local_vcc_v"],
        )

    def test_current_source_evidence_classes_remain_separate(self):
        self.assertEqual(
            [(row["id"], row["current_ma_per_sensor"], row["evidence_class"]) for row in CURRENT_SCENARIOS_MA],
            [
                ("table_typical_5v", 3.0, "datasheet_table_typical"),
                ("table_maximum_5v", 5.0, "datasheet_table_maximum"),
                (
                    "figure_5_13_approx_typical_20c",
                    6.1,
                    "approximate_visual_read_of_typical_characteristics_graph",
                ),
            ],
        )

    def test_rendered_spice_network_has_nine_independent_sensor_loads(self):
        netlist = render_spice_netlist(SharedRailNetwork())
        self.assertEqual(netlist.count("I_SENSOR"), 9)
        self.assertEqual(netlist.count("R_SUPPLY_BRANCH"), 9)
        self.assertEqual(netlist.count("R_RETURN_BRANCH"), 9)
        self.assertIn("R_SUPPLY_COMMON", netlist)
        self.assertIn("R_RETURN_COMMON", netlist)
        self.assertIn("R_MONITOR_TOP", netlist)
        self.assertIn("set numdgt=15", netlist)
        self.assertIn("B_HALL9", netlist)

    def test_invalid_impedance_or_sensor_current_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            SharedRailNetwork(supply_common_ohm=-0.001)
        with self.assertRaisesRegex(ValueError, "exactly nine"):
            SharedRailNetwork(sensor_currents_a=(0.003,) * 8)
        with self.assertRaisesRegex(ValueError, "finite and non-negative"):
            SharedRailNetwork(sensor_currents_a=(float("nan"),) + (0.003,) * 8)
        with self.assertRaisesRegex(ValueError, "finite and non-negative"):
            SharedRailNetwork(sensor_currents_a=(-0.001,) + (0.003,) * 8)

    def test_model_rejects_a_supply_return_network_with_no_sensor_headroom(self):
        with self.assertRaisesRegex(ValueError, "exceeds the available sensor rail"):
            analyze_dc(
                SharedRailNetwork(
                    supply_common_ohm=100.0,
                    sensor_currents_a=(0.01,) * len(CHANNELS),
                )
            )


@unittest.skipUnless(shutil.which("ngspice"), "ngspice is required for the shared rail/return SPICE test")
class SharedRailReturnSpiceTests(unittest.TestCase):
    def test_ngspice_matches_analytical_network_for_nonzero_unequal_channel_loads(self):
        network = SharedRailNetwork(
            supply_common_ohm=0.035,
            supply_branch_ohm=0.012,
            return_common_ohm=0.027,
            return_branch_ohm=0.008,
            sensor_currents_a=(0.002, 0.003, 0.004, 0.005, 0.006, 0.007, 0.004, 0.003, 0.005),
        )
        with tempfile.TemporaryDirectory(
            prefix="midi-pickup-shared-rail-spice-", dir=Path.cwd()
        ) as temporary:
            # Pass a relative path to exercise the CLI's normal relative output-dir use.
            relative_output_dir = Path(temporary).relative_to(Path.cwd())
            spice = run_ngspice(
                network,
                output_dir=relative_output_dir,
                case_name="nonzero-unequal-loads",
            )
            self.assertTrue(Path(spice["log_path"]).is_absolute())
            self.assertTrue(Path(spice["log_path"]).is_file())
        comparison = _compare_case(analyze_dc(network), spice)
        self.assertEqual(comparison["comparison_count"], 39)
        worst = max(comparison["comparisons"], key=lambda row: row["absolute_error_v"])
        self.assertLessEqual(
            comparison["maximum_absolute_node_error_v"],
            comparison["tolerance_v"],
            msg=f"worst SPICE node disagreement: {worst}",
        )
        self.assertTrue(comparison["passed"])
        self.assertIn("ngspice", spice["version_line"].lower())


if __name__ == "__main__":
    unittest.main()
