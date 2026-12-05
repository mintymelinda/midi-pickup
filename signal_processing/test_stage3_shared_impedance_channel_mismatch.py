from __future__ import annotations

import unittest

import numpy as np

from ads9324_channel_mismatch_crosstalk_study import channel_mismatch_profiles
from stage3_shared_impedance_evidence import _afe_transfer
from stage3_shared_impedance_channel_mismatch import (
    analyze_channel_mismatch_ain_transfer,
)


class SharedImpedanceChannelMismatchTests(unittest.TestCase):
    def setUp(self):
        # This is a deterministic numerical fixture for transfer math only.
        # It is not a PCB impedance measurement or EM extraction.
        self.hall = np.eye(9, dtype=np.complex128) * (0.04 + 0.002j)
        self.hall += (np.ones((9, 9), dtype=np.complex128) - np.eye(9)) * (
            0.001 + 0.0002j
        )

    def test_nine_existing_channel_corner_profiles_are_used_in_order(self):
        profiles = channel_mismatch_profiles()
        result = analyze_channel_mismatch_ain_transfer(self.hall, 8_000.0)
        self.assertEqual([row["channel"] for row in profiles], list(range(1, 10)))
        self.assertEqual(len(result["per_victim_channel"]), 9)
        self.assertEqual(
            [row["victim_channel"] for row in result["per_victim_channel"]],
            list(range(1, 10)),
        )
        self.assertEqual(
            [row["afe_corner_scenario"] for row in result["per_victim_channel"]],
            [row["scenario"] for row in profiles],
        )

    def test_each_victim_channel_afe_scales_its_complete_matrix_row(self):
        result = analyze_channel_mismatch_ain_transfer(self.hall, 8_000.0)
        ain = np.asarray(result["ain_positive_shared_rail_transfer_ohm_per_a"])
        ain = ain[:, :, 0] + 1j * ain[:, :, 1]
        afe = np.asarray(
            [
                complex(*row["afe_transfer"])
                for row in result["per_victim_channel"]
            ],
            dtype=np.complex128,
        )
        np.testing.assert_allclose(ain, afe[:, np.newaxis] * self.hall, rtol=1e-12, atol=1e-15)

    def test_nominal_uniform_reference_and_delta_are_consistent(self):
        result = analyze_channel_mismatch_ain_transfer(self.hall, 8_000.0)
        ain = np.asarray(result["ain_positive_shared_rail_transfer_ohm_per_a"])
        ain = ain[:, :, 0] + 1j * ain[:, :, 1]
        nominal = np.asarray(result["uniform_nominal_ain_positive_transfer_ohm_per_a"])
        nominal = nominal[:, :, 0] + 1j * nominal[:, :, 1]
        delta = np.asarray(result["afe_mismatch_delta_from_uniform_nominal_ohm_per_a"])
        delta = delta[:, :, 0] + 1j * delta[:, :, 1]
        np.testing.assert_allclose(ain - nominal, delta, rtol=1e-12, atol=1e-15)
        self.assertTrue(np.allclose(delta[0], 0.0))
        self.assertGreater(float(np.max(np.abs(delta[1:]))), 0.0)

    def test_nominal_channel_matches_existing_shared_impedance_afe_transfer(self):
        result = analyze_channel_mismatch_ain_transfer(self.hall, 8_000.0)
        nominal = complex(*result["nominal_afe_transfer"])
        reference = _afe_transfer(8_000.0)
        self.assertAlmostEqual(nominal.real, reference.real, places=12)
        self.assertAlmostEqual(nominal.imag, reference.imag, places=12)

    def test_diagonal_and_off_diagonal_shared_rail_effects_are_separate(self):
        result = analyze_channel_mismatch_ain_transfer(self.hall, 8_000.0)
        self.assertGreater(result["maximum_diagonal_self_transfer_ohm_per_a"], 0.0)
        self.assertGreater(result["maximum_off_diagonal_ain_transfer_ohm_per_a"], 0.0)
        self.assertGreater(
            result["maximum_off_diagonal_mismatch_delta_ohm_per_a"],
            0.0,
        )
        for row in result["per_victim_channel"]:
            self.assertNotEqual(
                row["worst_off_diagonal_aggressor_channel"],
                row["victim_channel"],
            )

    def test_frequency_changes_magnitude_and_phase_of_afe_transfer(self):
        low = analyze_channel_mismatch_ain_transfer(self.hall, 100.0)
        high = analyze_channel_mismatch_ain_transfer(self.hall, 50_000.0)
        self.assertNotAlmostEqual(
            low["per_victim_channel"][0]["afe_magnitude_db"],
            high["per_victim_channel"][0]["afe_magnitude_db"],
            places=6,
        )
        self.assertNotAlmostEqual(
            low["per_victim_channel"][0]["afe_phase_deg"],
            high["per_victim_channel"][0]["afe_phase_deg"],
            places=4,
        )

    def test_shared_rail_coupling_is_not_direct_signal_crosstalk(self):
        result = analyze_channel_mismatch_ain_transfer(self.hall, 8_000.0)
        self.assertIs(result["direct_signal_crosstalk_included"], False)
        self.assertIn("shared sensor supply/return", result["direct_signal_crosstalk_limitation"])
        self.assertTrue(result["limitations"])

    def test_invalid_frequency_shape_and_nonfinite_input_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite and non-negative"):
            analyze_channel_mismatch_ain_transfer(self.hall, float("nan"))
        with self.assertRaisesRegex(ValueError, "9x9 matrix"):
            analyze_channel_mismatch_ain_transfer(np.eye(8), 1_000.0)
        broken = self.hall.copy()
        broken[0, 0] = complex(float("inf"), 0.0)
        with self.assertRaisesRegex(ValueError, "finite complex values"):
            analyze_channel_mismatch_ain_transfer(broken, 1_000.0)


if __name__ == "__main__":
    unittest.main()
