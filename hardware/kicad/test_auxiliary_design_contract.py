from __future__ import annotations

import unittest

from auxiliary_design_contract import (
    ADC_CONTROL_PINS,
    AUX_GPIO_MAP,
    DESIGN,
    TMUX1136_DGS_PINOUT,
    TRRS_CONTACTS,
    SENSOR_POSITIONS_MM,
    STRING_SENSOR_POSITIONS_MM,
    AMBIENT_SENSOR_POSITIONS_MM,
    ambient_average_source_resistance_ohm,
    ambient_average_v,
    adc_differential_corner_hz,
    calibration_differential_peak_v,
    calibration_fault_current_a,
    jack_detect_time_constant_s,
    module_id_voltage_v,
    pwm_filter_pole_hz,
)


class AuxiliaryDesignContractTests(unittest.TestCase):
    def test_gpio_assignments_do_not_conflict_with_adc_interface(self):
        pins = [pin for pin, _pad in AUX_GPIO_MAP.values()]
        self.assertEqual(len(pins), len(set(pins)))
        self.assertFalse(set(pins) & ADC_CONTROL_PINS)
        self.assertTrue(all(0 <= pin <= 23 for pin in pins))

    def test_gpio_map_uses_expected_teensy_socket_pads(self):
        self.assertEqual(AUX_GPIO_MAP["encoder_1_a"], (4, "J2.6"))
        self.assertEqual(AUX_GPIO_MAP["encoder_2_push"], (9, "J2.11"))
        self.assertEqual(AUX_GPIO_MAP["module_id"], (15, "J3.12"))
        self.assertEqual(AUX_GPIO_MAP["jack_detect_n"], (16, "J3.11"))
        self.assertEqual(AUX_GPIO_MAP["aux_source_sel"], (17, "J3.10"))
        self.assertEqual(AUX_GPIO_MAP["ambient_source_sel"], (14, "J3.13"))
        self.assertEqual(AUX_GPIO_MAP["oled_sda"], (18, "J3.9"))
        self.assertEqual(AUX_GPIO_MAP["oled_scl"], (19, "J3.8"))
        self.assertEqual(AUX_GPIO_MAP["cal_pwm"], (20, "J3.7"))

    def test_nine_sensor_positions_and_equal_resistor_average(self):
        self.assertEqual(len(SENSOR_POSITIONS_MM), 9)
        self.assertEqual(len(STRING_SENSOR_POSITIONS_MM), 7)
        self.assertEqual(AMBIENT_SENSOR_POSITIONS_MM, (6.975, 88.575))
        self.assertAlmostEqual(10.2, SENSOR_POSITIONS_MM[1] - SENSOR_POSITIONS_MM[0])
        self.assertAlmostEqual(47.775, (SENSOR_POSITIONS_MM[0] + SENSOR_POSITIONS_MM[-1]) / 2)
        self.assertAlmostEqual(5_000.0, ambient_average_source_resistance_ohm())
        self.assertAlmostEqual(1.65, ambient_average_v(1.5, 1.8))

    def test_tmux1136_dual_pole_pinout_is_complete_and_unique(self):
        self.assertEqual(set(TMUX1136_DGS_PINOUT.values()), set(range(1, 11)))
        self.assertEqual(TMUX1136_DGS_PINOUT["SEL1"], 1)
        self.assertEqual(TMUX1136_DGS_PINOUT["SEL2"], 5)
        self.assertEqual(TMUX1136_DGS_PINOUT["D1"], 10)
        self.assertEqual(TMUX1136_DGS_PINOUT["D2"], 6)

    def test_trrs_contact_assignment_is_explicit(self):
        self.assertEqual(TRRS_CONTACTS["tip"], "WITNESS_P")
        self.assertEqual(TRRS_CONTACTS["ring_1"], "WITNESS_N")
        self.assertEqual(TRRS_CONTACTS["ring_2"], "MODULE_ID")
        self.assertEqual(TRRS_CONTACTS["sleeve"], "SHIELD")
        self.assertEqual(TRRS_CONTACTS["detect"], "JACK_DETECT_N")

    def test_calibration_is_bounded_well_inside_adc_full_scale(self):
        self.assertAlmostEqual(calibration_differential_peak_v(), 0.4)
        self.assertLess(calibration_differential_peak_v(), DESIGN["adc_gain_1_full_scale_v"])
        self.assertAlmostEqual(calibration_fault_current_a(), 0.00033)

    def test_module_id_divider_and_jack_detect_rc(self):
        self.assertAlmostEqual(module_id_voltage_v(), 1.6582, delta=0.0001)
        self.assertAlmostEqual(jack_detect_time_constant_s(), 0.001)

    def test_filter_corner_calculations(self):
        self.assertAlmostEqual(pwm_filter_pole_hz(), 1591.55, delta=0.1)
        self.assertAlmostEqual(adc_differential_corner_hz(), 7957.75, delta=0.1)


if __name__ == "__main__":
    unittest.main()
