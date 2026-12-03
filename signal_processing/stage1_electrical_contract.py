"""Load and validate the Stage 1 logical electrical interface contract.

This validates logical requirements and sourced interface arithmetic only. It
is not schematic ERC, SPICE, controller timing proof, or physical validation.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONTRACT_PATH = (
    Path(__file__).resolve().parents[1]
    / "hardware"
    / "schematics"
    / "stage1-electrical-interface.json"
)


def load_stage1_contract(path: Path = CONTRACT_PATH) -> dict[str, Any]:
    """Load the committed machine-readable Stage 1 contract."""
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError("Stage 1 contract root must be a JSON object")
    return value


def validate_stage1_contract(contract: dict[str, Any]) -> dict[str, Any]:
    """Return machine-checkable Stage 1 invariants and derived interface values."""
    hall = contract["hall_sensor"]
    system = contract["system"]
    adc = contract["adc"]
    open_wire = adc["open_wire"]
    wire_fault = hall["wire_fault_detection"]
    current_budget = hall["current_budget_evidence"]
    framing = adc["output_format"]
    channels = contract["adc_channel_map"]
    channel_numbers = [item["adc_channel"] for item in channels]
    assigned_roles = [item["role"] for item in channels]
    interface = contract["controller_interface"]
    signal_names = {item["name"] for item in interface["signals"]}
    power = {item["net"]: item for item in contract["power_domains"]}

    observations = int(system["hall_observations"])
    strings = int(system["strings"])
    references = int(system["outer_reference_observations"])
    packet_bits = int(framing["serialized_packet_bits_per_channel"])
    lane_count = int(framing["data_lane_count"])
    channels_per_frame = int(framing["channels_per_frame"])
    sample_rate = int(framing["sample_rate_sps"])
    serialized_bits = channels_per_frame * packet_bits
    sclk_cycles = serialized_bits // lane_count
    sclk_lower_bound_hz = sclk_cycles * sample_rate
    sclk_max_hz = int(framing["maximum_sclk_hz"])
    read_time_at_max_s = sclk_cycles / sclk_max_hz
    sample_period_s = 1.0 / sample_rate

    checks = {
        "seven_string_observations": strings == 7,
        "two_outer_references": references == 2,
        "nine_independent_hall_observations": observations == 9 == strings + references,
        "nine_adc_sensor_channels_mapped": len(channels) == 10 and channel_numbers[:10] == list(range(1, 11)),
        "no_pre_adc_summing": "no pre-ADC summing" in system["invariant"],
        "ten_signal_slots_include_monitor": assigned_roles.count("string_sensor") == 7
            and assigned_roles.count("outer_reference") == 2
            and assigned_roles.count("sensor_supply_monitor") == 1,
        "six_reserved_adc_slots": contract["unused_adc_channels"] == [11, 12, 13, 14, 15, 16],
        "sixteen_channel_output_mode": adc["channel_mode"]["selected_channel_count"] == 16
            and adc["channel_mode"]["adc_num_sel"] == "00b",
        "sixteen_channel_mode_explains_ten_signal_need": "not 10" in adc["channel_mode"]["reason"],
        "sixteen_bit_conversion_in_24bit_packet": adc["resolution_bits"] == 16
            and framing["conversion_resolution_bits"] == 16
            and packet_bits == 24,
        "four_lane_data_order": lane_count == 4
            and framing["data_lanes"] == ["D7", "D6", "D5", "D4"]
            and framing["dout_lane_sel"] == "01b",
        "frame_is_384_serial_bits": serialized_bits == 384
            and framing["serialized_bits_per_conversion_frame"] == serialized_bits,
        "frame_requires_96_sclk_cycles": sclk_cycles == 96
            and framing["sclk_cycles_per_frame"] == sclk_cycles,
        "serial_rate_is_36_864_mbps": framing["serial_payload_rate_bps"] == serialized_bits * sample_rate,
        "sclk_lower_bound_below_device_maximum": sclk_lower_bound_hz < sclk_max_hz,
        "maximum_sclk_read_time_fits_sample_period": read_time_at_max_s < sample_period_s,
        "hall_wire_fault_source_and_topology_are_explicit": (
            "TI DRV5055 Rev C" in wire_fault["source"]
            and "application guidance" in wire_fault["source"]
            and "not a guaranteed component specification" in wire_fault["source"]
            and "sensor-side OUT node" in wire_fault["pullup_location"]
            and "before the controller-side" in wire_fault["pullup_location"]
        ),
        "hall_wire_fault_guidance_limits_are_complete": (
            wire_fault["recommended_pullup_range_ohm"] == [20000, 100000]
            and wire_fault["evaluated_pullup_candidates_ohm"] == [20000, 33000, 47000, 68000, 100000]
            and wire_fault["fault_threshold_within_rail_v"] == 0.15
            and wire_fault["output_current_limit_a"] == 0.001
        ),
        "hall_wire_fault_scenarios_include_both_rail_and_receiver_open_cases": (
            set(wire_fault["fault_scenarios"]) == {
                "vcc_disconnect", "gnd_disconnect", "vcc_short_to_out",
                "gnd_short_to_out", "out_wire_open_at_receiver"
            }
            and "near GND" in wire_fault["fault_scenarios"]["vcc_disconnect"]
            and "near VCC" in wire_fault["fault_scenarios"]["gnd_disconnect"]
            and "controller-side AIN input low" in wire_fault["fault_scenarios"]["out_wire_open_at_receiver"]
        ),
        "hall_wire_fault_pullup_remains_unselected": (
            wire_fault["status"].startswith("completed on main in PR #122")
            and "no pull-up value selected" in wire_fault["status"]
            and "no value is selected" in wire_fault["selection_status"]
        ),
        "hall_supply_current_table_and_graph_evidence_remain_separate": (
            current_budget["status"].startswith("completed on main in PR #123")
            and current_budget["sensor_count"] == 9
            and current_budget["table_scenarios"]["5.0V"]["typical_ma"] == 3.0
            and current_budget["table_scenarios"]["5.0V"]["maximum_ma"] == 5.0
            and current_budget["table_scenarios"]["5.0V"]["array_typical_ma"] == 27.0
            and current_budget["table_scenarios"]["5.0V"]["array_maximum_ma"] == 45.0
            and len(current_budget["figure_5_13_approximate_points"]) == 6
            and current_budget["figure_5_13_approximate_points"][1]["current_ma_approx"] == 6.1
            and "not limits" in current_budget["graph_point_status"]
            and "No sensor current limit" in current_budget["selection_status"]
            and "no table/graph average" in current_budget["selection_status"]
        ),
        "hall_decoupling_meets_datasheet_minimum": (
            hall["per_sensor_local_decoupling_min_uF"] >= 0.01
            and hall["candidate_local_decoupling_uF"] >= hall["per_sensor_local_decoupling_min_uF"]
        ),
        "adc_supplies_within_datasheet_windows": (
            power["AVDD_5V_ADC"]["recommended_min_v"] <= power["AVDD_5V_ADC"]["nominal_v"] <= power["AVDD_5V_ADC"]["recommended_max_v"]
            and power["AVDD_1V8_ADC"]["recommended_min_v"] <= power["AVDD_1V8_ADC"]["nominal_v"] <= power["AVDD_1V8_ADC"]["recommended_max_v"]
            and power["IOVDD_3V3"]["recommended_min_v"] <= power["IOVDD_3V3"]["nominal_v"] <= power["IOVDD_3V3"]["recommended_max_v"]
        ),
        "internal_reference_decoupling_present": (
            contract["power_and_reference_decoupling"]["adc_refio_to_refm_uF"] == 4.7
            and contract["power_and_reference_decoupling"]["adc_refcapa_to_refm_uF"] == 1.0
            and contract["power_and_reference_decoupling"]["adc_refcapb_to_refm_uF"] == 1.0
        ),
        "required_adc_control_and_data_signals_present": {
            "ADC_CONVST", "ADC_DRDY", "ADC_CS_N", "ADC_SCLK", "ADC_SDI",
            "ADC_SDOUT", "ADC_D7_D4", "ADC_RESET_N", "ADC_REFSEL"
        }.issubset(signal_names),
        "open_wire_modes_match_datasheet": (
            open_wire["ordinary_single_ended_cm_range"] == "101b"
            and open_wire["single_ended_open_wire_safe_cm_range"] == "110b"
            and open_wire["both_inputs_open_output_code"] == "within ±16 LSB of 0 V reference code"
        ),
        "open_wire_pull_down_table_is_complete": (
            open_wire["pull_down_candidates_ohm"] == [2500, 5000, 7500, 10000]
            and open_wire["open_wire_safe_delta_code_lsb16"] == [2, 4, 6, 8]
            and open_wire["ordinary_single_ended_delta_code_lsb16"] == [15, 30, 45, 60]
        ),
        "open_wire_mode_and_pull_down_remain_unselected": (
            open_wire["status"].startswith("completed on main in PR #121")
            and "CM_RANGE selection and pull-down value remain unselected" in open_wire["status"]
            and "no external RPD" in open_wire["selection_status"]
        ),
        "open_wire_fault_response_preserves_channel_validity": any(
            "open-wire diagnostic" in item["fault"]
            and "observation invalid" in item["response"]
            and "prevent invalid data" in item["response"]
            for item in contract["fault_contract"]
        ),
        "reference_mode_is_explicit": adc["reference_mode"] == "internal reference candidate; REFSEL logic high",
        "no_hardware_revision_released": contract["status"] == "logical_contract_candidate_not_released",
    }

    return {
        "status": "passed" if all(checks.values()) else "failed",
        "checks": checks,
        "derived": {
            "assigned_signal_count": len(channels),
            "hall_sensor_count": observations,
            "reserved_adc_channels": len(contract["unused_adc_channels"]),
            "serialized_bits_per_frame": serialized_bits,
            "sclk_cycles_per_frame": sclk_cycles,
            "serial_wire_data_rate_bps": serialized_bits * sample_rate,
            "four_lane_sclk_data_only_lower_bound_hz": sclk_lower_bound_hz,
            "serial_read_time_at_max_sclk_us": read_time_at_max_s * 1e6,
            "sample_period_us": sample_period_s * 1e6,
        },
        "limitations": [
            "Logical contract checks do not prove component-level electrical performance.",
            "No regulator, MCU pin assignment, reset pull-up value, unused D0-D3 tie-off, or external protection device is selected.",
            "The actual controller must transfer the full sixteen-channel 24-bit frame with measured timing margin.",
            "Hall output resistance, DRV5055 suffix, sensor current budget, and field envelope remain unresolved.",
            "No ERC, SPICE vendor macromodel, layout, bench measurement, or firmware test is represented.",
        ],
    }


def assert_stage1_contract(report: dict[str, Any]) -> None:
    """Raise with explicit failed invariant names."""
    checks = report["checks"]
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise AssertionError("Stage 1 interface contract failed: " + ", ".join(failed))
