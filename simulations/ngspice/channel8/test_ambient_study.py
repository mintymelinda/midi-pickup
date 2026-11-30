from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from run_ambient_study import (
    EDGE, RAVG, RON_CORNERS, SOURCE_Z_PAIRS, average_deck,
    full_deck, r_thevenin, settling, v_average,
)


class AmbientAin7StudyTests(unittest.TestCase):
    def test_equal_resistors_produce_five_kohm_thevenin_source(self):
        self.assertAlmostEqual(r_thevenin(0.0, 0.0), 5_000.0)
        self.assertAlmostEqual(r_thevenin(1_000.0, 1_000.0), 5_500.0)

    def test_independent_source_impedances_and_resistor_mismatch_are_weighted(self):
        self.assertEqual(len(SOURCE_Z_PAIRS), 8)
        self.assertAlmostEqual(v_average(1.2, 2.0, 0.0, 0.0), 1.6)
        nominal = v_average(1.2, 2.0, 0.0, 0.0, RAVG, RAVG)
        mismatch = v_average(1.2, 2.0, 0.0, 0.0,
                             RAVG * 0.999, RAVG * 1.001)
        self.assertLess(abs(mismatch - nominal), 0.001)

    def test_average_deck_keeps_both_sensor_sources_and_resistors_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = average_deck(Path(tmp) / "average.cir", 100.0, 1_000.0,
                                RAVG * 0.999, RAVG * 1.001)
            content = deck.read_text(encoding="utf-8")
        self.assertIn("RHAL_L hall_l_src hall_l 100", content)
        self.assertIn("RHAL_R hall_r_src hall_r 1000", content)
        self.assertIn("R100 hall_l hall_ambient", content)
        self.assertIn("R101 hall_r hall_ambient", content)

    def test_full_ambient_deck_matches_three_source_selector_and_adc_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = full_deck(Path(tmp) / "ambient.cir", supply=3.3,
                             hall_l=1.85, hall_r=1.85, zl=0.0, zr=0.0,
                             ron=9.8, mode="ambient")
            content = deck.read_text(encoding="utf-8")
        for expected in (
            "R100 hall_l hall_ambient 10000",
            "R101 hall_r hall_ambient 10000",
            "S_U4_CALP", "S_U4_WITP", "S_U6_CWP", "S_U6_AMBP",
            "B_U6_AMBIENT_SEL", "R200 aux_mux_p adcp 1000",
            "R201 aux_mux_n adcn 1000", "R202 adcp cm 1000000",
            "R203 adcn cm 1000000", "C200 adcp adcn 1e-08",
            "RADC adcp adcn 330000",
            "VAUX_AMBIENT_SEL aux_ambient_sel 0 DC 0",
            "VAUX_SOURCE_SEL aux_source_sel 0 DC 3.3",
        ):
            self.assertIn(expected, content)


    def test_ac_deck_models_the_selected_u6_path_with_on_resistance(self):
        from run_ambient_study import ambient_ac_deck
        with tempfile.TemporaryDirectory() as tmp:
            deck = ambient_ac_deck(Path(tmp) / "ambient-ac.cir", 1_000.0, 9.8)
            content = deck.read_text(encoding="utf-8")
        self.assertIn("R_U6P hall_ambient aux_mux_p 9.8", content)
        self.assertIn("R_U6N cm aux_mux_n 9.8", content)
        self.assertIn("C200 adcp adcn 1e-08", content)
        self.assertIn("RADC adcp adcn 330000", content)
        self.assertIn(".ac dec 100 1 100k", content)

    def test_reset_default_is_calibration_via_both_high_selectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = full_deck(Path(tmp) / "cal.cir", supply=3.3,
                             hall_l=1.65, hall_r=1.65, zl=0.0, zr=0.0,
                             ron=3.7, mode="calibration")
            content = deck.read_text(encoding="utf-8")
        self.assertIn("VAUX_AMBIENT_SEL aux_ambient_sel 0 DC 3.3", content)
        self.assertIn("VAUX_SOURCE_SEL aux_source_sel 0 DC 3.3", content)

    def test_transient_decks_cover_both_directions_for_ambient_and_u4_sources(self):
        for name, amb_initial, source_initial, amb_final, source_final in (
            ("calibration_to_ambient", 3.3, 3.3, 0.0, 3.3),
            ("ambient_to_calibration", 0.0, 3.3, 3.3, 3.3),
            ("witness_to_ambient", 3.3, 0.0, 0.0, 0.0),
            ("ambient_to_witness", 0.0, 0.0, 3.3, 0.0),
            ("calibration_to_witness", 3.3, 3.3, 3.3, 0.0),
            ("witness_to_calibration", 3.3, 0.0, 3.3, 3.3),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                deck = full_deck(Path(tmp) / "transition.cir", supply=3.3,
                                 hall_l=1.85, hall_r=1.85, zl=1_000.0,
                                 zr=1_000.0, ron=9.8, mode=name,
                                 transient=True)
                content = deck.read_text(encoding="utf-8")
            self.assertIn(f"VAUX_AMBIENT_SEL aux_ambient_sel 0 PWL(0 {amb_initial:g}", content)
            self.assertIn(f"{EDGE:.12g} {amb_final:g}", content)
            self.assertIn(f"VAUX_SOURCE_SEL aux_source_sel 0 PWL(0 {source_initial:g}", content)
            self.assertIn(f"{EDGE:.12g} {source_final:g}", content)

    def test_switch_ron_corners_are_typical_and_hot_max(self):
        self.assertEqual(RON_CORNERS, (3.7, 9.8))

    def test_settling_uses_tail_stability_not_first_threshold_crossing(self):
        rows = [
            (0.0010, 0.0), (0.0011, 0.15), (0.0012, 0.205),
            (0.0013, 0.199), (0.0014, 0.2002), (0.0015, 0.2001),
            (0.0016, 0.2000), (0.0025, 0.2000), (0.0030, 0.2000),
        ]
        elapsed, target, tolerance = settling(rows)
        self.assertAlmostEqual(target, 0.2)
        self.assertGreaterEqual(tolerance, 0.002)
        self.assertAlmostEqual(elapsed, 0.0003)


if __name__ == "__main__":
    unittest.main()
