import copy
import unittest

from stage1_electrical_contract import (
    assert_stage1_contract,
    load_stage1_contract,
    validate_stage1_contract,
)


class Stage1ElectricalContractTests(unittest.TestCase):
    def test_committed_contract_satisfies_all_stage1_invariants(self):
        contract = load_stage1_contract()
        report = validate_stage1_contract(contract)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(all(report["checks"].values()))
        assert_stage1_contract(report)

    def test_channel_mapping_preserves_seven_strings_two_references_and_monitor(self):
        contract = load_stage1_contract()
        mapping = contract["adc_channel_map"]
        self.assertEqual(len(mapping), 10)
        self.assertEqual(
            [row["role"] for row in mapping].count("string_sensor"), 7
        )
        self.assertEqual(
            [row["role"] for row in mapping].count("outer_reference"), 2
        )
        self.assertEqual(
            [row["role"] for row in mapping].count("sensor_supply_monitor"), 1
        )
        self.assertEqual(contract["unused_adc_channels"], [11, 12, 13, 14, 15, 16])

    def test_ads9324_uses_full_sixteen_channel_mode_for_ten_assigned_signals(self):
        contract = load_stage1_contract()
        channel_mode = contract["adc"]["channel_mode"]
        self.assertEqual(channel_mode["selected_channel_count"], 16)
        self.assertEqual(channel_mode["adc_num_sel"], "00b")
        self.assertIn("not 10", channel_mode["reason"])

    def test_ads9324_open_wire_modes_and_rpd_candidates_are_explicit_but_unselected(self):
        contract = load_stage1_contract()
        open_wire = contract["adc"]["open_wire"]
        self.assertEqual(open_wire["ordinary_single_ended_cm_range"], "101b")
        self.assertEqual(open_wire["single_ended_open_wire_safe_cm_range"], "110b")
        self.assertEqual(open_wire["pull_down_candidates_ohm"], [2500, 5000, 7500, 10000])
        self.assertIn("CM_RANGE selection and pull-down value remain unselected", open_wire["status"])
        report = validate_stage1_contract(contract)
        self.assertTrue(report["checks"]["open_wire_modes_match_datasheet"])
        self.assertTrue(report["checks"]["open_wire_pull_down_table_is_complete"])
        self.assertTrue(report["checks"]["open_wire_mode_and_pull_down_remain_unselected"])
        self.assertTrue(report["checks"]["open_wire_fault_response_preserves_channel_validity"])

    def test_drv5055_wire_fault_guidance_is_explicit_and_unselected(self):
        contract = load_stage1_contract()
        wire_fault = contract["hall_sensor"]["wire_fault_detection"]
        self.assertEqual(wire_fault["recommended_pullup_range_ohm"], [20000, 100000])
        self.assertEqual(wire_fault["evaluated_pullup_candidates_ohm"], [20000, 33000, 47000, 68000, 100000])
        self.assertEqual(wire_fault["fault_threshold_within_rail_v"], 0.15)
        self.assertIn("not a guaranteed component specification", wire_fault["source"])
        self.assertTrue(wire_fault["status"].startswith("completed on main in PR #122"))
        self.assertIn("no pull-up value selected", wire_fault["status"])
        report = validate_stage1_contract(contract)
        self.assertTrue(report["checks"]["hall_wire_fault_source_and_topology_are_explicit"])
        self.assertTrue(report["checks"]["hall_wire_fault_guidance_limits_are_complete"])
        self.assertTrue(report["checks"]["hall_wire_fault_scenarios_include_both_rail_and_receiver_open_cases"])
        self.assertTrue(report["checks"]["hall_wire_fault_pullup_remains_unselected"])

    def test_drv5055_current_table_and_graph_scenarios_remain_unresolved(self):
        contract = load_stage1_contract()
        current = contract["hall_sensor"]["current_budget_evidence"]
        self.assertTrue(current["status"].startswith("completed on main in PR #123"))
        self.assertEqual(current["sensor_count"], 9)
        self.assertEqual(current["table_scenarios"]["5.0V"]["array_typical_ma"], 27.0)
        self.assertEqual(current["table_scenarios"]["5.0V"]["array_maximum_ma"], 45.0)
        self.assertEqual(len(current["figure_5_13_approximate_points"]), 6)
        self.assertIn("not limits", current["graph_point_status"])
        self.assertIn("No sensor current limit", current["selection_status"])
        report = validate_stage1_contract(contract)
        self.assertTrue(report["checks"]["hall_supply_current_table_and_graph_evidence_remain_separate"])

    def test_ads9324_serial_framing_is_24_bits_per_channel_on_four_lanes(self):
        contract = load_stage1_contract()
        framing = contract["adc"]["output_format"]
        self.assertEqual(framing["conversion_resolution_bits"], 16)
        self.assertEqual(framing["serialized_packet_bits_per_channel"], 24)
        self.assertEqual(framing["data_lanes"], ["D7", "D6", "D5", "D4"])
        report = validate_stage1_contract(contract)
        self.assertEqual(report["derived"]["serialized_bits_per_frame"], 384)
        self.assertEqual(report["derived"]["sclk_cycles_per_frame"], 96)
        self.assertEqual(report["derived"]["serial_wire_data_rate_bps"], 36_864_000)
        self.assertEqual(
            report["derived"]["four_lane_sclk_data_only_lower_bound_hz"],
            9_216_000,
        )

    def test_invalid_ten_channel_mode_is_rejected(self):
        contract = load_stage1_contract()
        contract["adc"]["channel_mode"]["selected_channel_count"] = 10
        report = validate_stage1_contract(contract)
        self.assertFalse(report["checks"]["sixteen_channel_output_mode"])
        self.assertEqual(report["status"], "failed")

    def test_invalid_packet_width_is_rejected(self):
        contract = load_stage1_contract()
        contract["adc"]["output_format"]["serialized_packet_bits_per_channel"] = 16
        report = validate_stage1_contract(contract)
        self.assertFalse(report["checks"]["sixteen_bit_conversion_in_24bit_packet"])
        self.assertFalse(report["checks"]["frame_is_384_serial_bits"])
        self.assertEqual(report["status"], "failed")

    def test_hall_decoupling_cannot_fall_below_datasheet_minimum(self):
        contract = load_stage1_contract()
        contract["hall_sensor"]["candidate_local_decoupling_uF"] = 0.001
        report = validate_stage1_contract(contract)
        self.assertFalse(report["checks"]["hall_decoupling_meets_datasheet_minimum"])


if __name__ == "__main__":
    unittest.main()
