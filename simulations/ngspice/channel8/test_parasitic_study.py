from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from run_parasitic_study import Scenario, charge_values, make_deck, scenarios, summarize


class Channel8ParasiticStudyTests(unittest.TestCase):
    def test_matrix_has_all_declared_cases(self):
        matrix = scenarios()
        self.assertEqual(len(matrix), 54)
        self.assertEqual({x.witness_source_ohm for x in matrix}, {100.0, 1000.0, 10000.0})
        self.assertEqual({x.cable_capacitance_f for x in matrix}, {100e-12, 1e-9, 2.2e-9})
        self.assertEqual({x.switch_ron_ohm for x in matrix}, {3.7, 9.8})
        self.assertEqual({x.charge_mode for x in matrix}, {"none", "common", "differential"})

    def test_charge_injection_cases_are_explicit(self):
        self.assertEqual(charge_values("none"), (0.0, 0.0))
        self.assertEqual(charge_values("common"), (-6e-12, -6e-12))
        self.assertEqual(charge_values("differential"), (6e-12, -6e-12))
        with self.assertRaises(ValueError):
            charge_values("invented")

    def test_deck_uses_selected_network_and_model_parameters(self):
        scenario = Scenario(10000.0, 2.2e-9, 9.8, "differential")
        with tempfile.TemporaryDirectory() as directory:
            deck = make_deck(Path(directory) / "case.cir", scenario)
            content = deck.read_text(encoding="utf-8")
        self.assertIn(".param RW=10000", content)
        self.assertIn(".param CCABLE=2.2e-09", content)
        self.assertIn(".param RON=9.8", content)
        self.assertIn("BESDP witp 0 I = 100n", content)
        self.assertIn("BESDN witn 0 I = -100n", content)
        self.assertIn("RWP wsrcp witp {RW}", content)
        self.assertIn("Roff=2G", content)
        self.assertIn("B_ON_P muxp 0 I = 2n", content)
        self.assertIn("R_WIT_SER_P witp witp_sw 1k", content)
        self.assertIn("CDIFF adcp adcn 10n", content)
        self.assertIn("IQP muxp 0 PULSE", content)
        self.assertIn("IQN muxn 0 PULSE", content)

    def test_settling_summary_uses_final_window_and_nonoverlap(self):
        rows = [
            (0.5e-3, 0.0),
            (0.9e-3, 0.0),
            (1.02e-3, 0.2),
            (1.10e-3, 0.105),
            (1.20e-3, 0.1005),
            (3.5e-3, 0.1005),
            (3.9e-3, 0.1005),
        ]
        result = summarize(rows)
        self.assertAlmostEqual(result["final_differential_v"], 0.1005)
        self.assertAlmostEqual(result["settling_after_control_nonoverlap_ms"], 0.18)
        self.assertAlmostEqual(result["steady_state_error_mv_vs_100mV"], 0.5)


if __name__ == "__main__":
    unittest.main()
