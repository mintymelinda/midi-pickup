import unittest

from drv5055_supply_current_study import (
    DEFAULT_SENSOR_COUNT,
    GRAPH_CURRENT_POINTS,
    TABLE_CURRENT_MA,
    build_drv5055_supply_current_report,
)


class DRV5055SupplyCurrentStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_drv5055_supply_current_report()

    def test_default_scope_is_nine_hall_sensors(self):
        self.assertEqual(DEFAULT_SENSOR_COUNT, 9)
        self.assertEqual(self.report["sensor_count"], 9)
        self.assertTrue(self.report["acceptance_checks"]["sensor_count_matches_project_nine_observations"])

    def test_table_current_scenarios_remain_tabulated_and_separate(self):
        self.assertEqual(TABLE_CURRENT_MA[5.0], {"typical": 3.0, "maximum": 5.0, "condition": "B = 0 mT"})
        self.assertEqual(TABLE_CURRENT_MA[3.3], {"typical": 2.0, "maximum": 4.0, "condition": "B = 0 mT"})
        rows = self.report["datasheet_table_scenarios"]
        five_volt = {(row["datasheet_statistic"], row["array_current_ma"]) for row in rows if row["supply_v"] == 5.0}
        self.assertEqual(five_volt, {("typical", 27.0), ("maximum", 45.0)})
        three_volt = {(row["datasheet_statistic"], row["array_current_ma"]) for row in rows if row["supply_v"] == 3.3}
        self.assertEqual(three_volt, {("typical", 18.0), ("maximum", 36.0)})

    def test_figure_5_13_values_are_approximate_graph_reads_not_limits(self):
        self.assertEqual(len(GRAPH_CURRENT_POINTS[5.0]), 3)
        self.assertEqual(
            [(p["temperature_c"], p["current_ma"]) for p in GRAPH_CURRENT_POINTS[5.0]],
            [(-40.0, 5.8), (20.0, 6.1), (120.0, 6.5)],
        )
        rows = self.report["typical_graph_scenarios"]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(row["visually_digitized"] for row in rows))
        self.assertTrue(all("not a guaranteed limit" in row["precision_note"] for row in rows))
        graph_five_volt = {
            row["temperature_c"]: row["array_current_ma_approx"]
            for row in rows
            if row["supply_v"] == 5.0
        }
        self.assertEqual(graph_five_volt, {-40.0: 52.2, 20.0: 54.9, 120.0: 58.5})

    def test_graph_points_exceed_table_max_without_being_promoted_to_limits(self):
        comparisons = self.report["graph_minus_table_max_comparisons"]
        self.assertEqual(len(comparisons), 6)
        self.assertTrue(all(row["graph_is_above_table_max"] for row in comparisons))
        at_room = next(row for row in comparisons if row["supply_v"] == 5.0 and row["temperature_c"] == 20.0)
        self.assertAlmostEqual(at_room["per_sensor_graph_minus_table_max_ma"], 1.1)
        self.assertAlmostEqual(at_room["array_graph_minus_table_max_ma"], 9.9)
        self.assertIn("not limits", self.report["unresolved_discrepancy"])

    def test_optional_twenty_k_pullup_load_stays_separate_from_sensor_icc(self):
        row = self.report["separate_external_pullup_sensitivity"]
        self.assertAlmostEqual(row["per_sensor_current_ma"], 0.125)
        self.assertAlmostEqual(row["array_current_ma"], 1.125)
        self.assertAlmostEqual(row["array_power_mw"], 5.625)
        self.assertFalse(row["included_in_datasheet_icc"])
        self.assertIn("no pull-up selected", row["status"])

    def test_report_does_not_reconcile_or_select_regulator(self):
        self.assertEqual(self.report["status"], "passed")
        self.assertTrue(all(self.report["acceptance_checks"].values()))
        self.assertIn("No table/graph average or blended design current is created.", self.report["decisions_not_made"])
        self.assertIn("No 5 V regulator, rail current rating, power budget margin or thermal design is selected.", self.report["decisions_not_made"])
        self.assertTrue(any("does not reconcile" in item for item in self.report["limitations"]))

    def test_graph_is_not_extrapolated_to_125c(self):
        temperatures = [
            row["temperature_c"]
            for row in self.report["typical_graph_scenarios"]
        ]
        self.assertEqual(max(temperatures), 120.0)

    def test_invalid_sensor_counts_are_rejected(self):
        for value in (0, -1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_drv5055_supply_current_report(value)
        for value in (True, 9.0, "9"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_drv5055_supply_current_report(value)


if __name__ == "__main__":
    unittest.main()
