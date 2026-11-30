"""Machine-readable channel-8 diagnostic design contract.

These are selected design targets, not extracted CAD connectivity or bench data.
The module deliberately keeps design calculations separate from the KiCad
netlist checker until the component-level schematic is captured.
"""
from __future__ import annotations

from math import pi

ADC_CONTROL_PINS = frozenset({2, 3, 10, 11, 12, 13, 14, 23})

# Teensy 4.0 through-hole GPIO assignments; connector pads refer to J2/J3.
AUX_GPIO_MAP = {
    "encoder_1_a": (4, "J2.6"),
    "encoder_1_b": (5, "J2.7"),
    "encoder_1_push": (6, "J2.8"),
    "encoder_2_a": (7, "J2.9"),
    "encoder_2_b": (8, "J2.10"),
    "encoder_2_push": (9, "J2.11"),
    "module_id": (15, "J3.12"),
    "jack_detect_n": (16, "J3.11"),
    "aux_source_sel": (17, "J3.10"),
    "ambient_source_sel": (14, "J3.13"),
    "oled_sda": (18, "J3.9"),
    "oled_scl": (19, "J3.8"),
    "cal_pwm": (20, "J3.7"),
}

# TI TMUX1136 DGS/VSSOP-10 pinout from datasheet SCDS402B, top view.
TMUX1136_DGS_PINOUT = {
    "SEL1": 1,
    "S1A": 2,
    "GND": 3,
    "S2A": 4,
    "SEL2": 5,
    "D2": 6,
    "S2B": 7,
    "VDD": 8,
    "S1B": 9,
    "D1": 10,
}

SENSOR_POSITIONS_MM = (6.975, 17.175, 27.375, 37.575, 47.775, 57.975, 68.175, 78.375, 88.575)
STRING_SENSOR_POSITIONS_MM = SENSOR_POSITIONS_MM[1:8]
AMBIENT_SENSOR_POSITIONS_MM = (SENSOR_POSITIONS_MM[0], SENSOR_POSITIONS_MM[-1])

TRRS_CONTACTS = {
    "tip": "WITNESS_P",
    "ring_1": "WITNESS_N",
    "ring_2": "MODULE_ID",
    "sleeve": "SHIELD",
    "detect": "JACK_DETECT_N",
}

DESIGN = {
    "analog_supply_v": 3.3,
    "adc_gain_1_full_scale_v": 1.2,
    "calibration_leg_peak_v": 0.20,
    "calibration_series_ohm": 10_000.0,
    "module_id_pullup_ohm": 10_000.0,
    "module_id_resistor_ohm": 10_000.0,
    "shield_ground_ohm": 100.0,
    "jack_detect_pullup_ohm": 10_000.0,
    "jack_detect_cap_f": 100e-9,
    "pwm_filter_r_ohm": 10_000.0,
    "pwm_filter_c_f": 10e-9,
    "adc_leg_r_ohm": 1_000.0,
    "adc_diff_cap_f": 10e-9,
    "ambient_average_resistor_ohm": 10_000.0,
    "ambient_average_resistor_tolerance": 0.001,
}


def calibration_differential_peak_v() -> float:
    return 2.0 * DESIGN["calibration_leg_peak_v"]


def calibration_fault_current_a() -> float:
    return DESIGN["analog_supply_v"] / DESIGN["calibration_series_ohm"]


def module_id_voltage_v() -> float:
    pullup = DESIGN["module_id_pullup_ohm"]
    ident = DESIGN["module_id_resistor_ohm"] + DESIGN["shield_ground_ohm"]
    return DESIGN["analog_supply_v"] * ident / (pullup + ident)


def jack_detect_time_constant_s() -> float:
    return DESIGN["jack_detect_pullup_ohm"] * DESIGN["jack_detect_cap_f"]


def pwm_filter_pole_hz() -> float:
    return 1.0 / (2.0 * pi * DESIGN["pwm_filter_r_ohm"] * DESIGN["pwm_filter_c_f"])


def adc_differential_corner_hz() -> float:
    return 1.0 / (
        2.0 * pi * (2.0 * DESIGN["adc_leg_r_ohm"]) * DESIGN["adc_diff_cap_f"]
    )


def ambient_average_source_resistance_ohm() -> float:
    """Equivalent source resistance of two equal averaging resistors."""
    return DESIGN["ambient_average_resistor_ohm"] / 2.0


def ambient_average_v(left_v: float, right_v: float) -> float:
    """Equal-resistor average; sensor outputs are never hard-shorted."""
    return (left_v + right_v) / 2.0
