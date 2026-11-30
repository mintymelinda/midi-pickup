import tempfile
import unittest
from pathlib import Path

import numpy as np

from pitch_benchmark import (
    ADC,
    GROUP_DELAY_S,
    SAMPLE_RATE,
    WINDOW_SIZE,
    generate_corpus,
    generate_fixture,
    yin_fft,
)


class PitchBenchmarkTests(unittest.TestCase):
    def test_adc_timing_matches_high_resolution_mode(self):
        self.assertEqual(SAMPLE_RATE, 32_000)
        self.assertAlmostEqual(1e6 / SAMPLE_RATE, 31.25, places=9)
        self.assertEqual(ADC["osr"], 128)
        self.assertAlmostEqual(GROUP_DELAY_S * 1e6, 46.5087890625, places=8)

    def test_low_b_clean_fixture_is_repeatable_and_seven_channel(self):
        spec = {"id": "low_b_fundamental", "kind": "clean", "active_channels": [0], "frets": [0] * 7}
        first, metadata = generate_fixture(spec)
        second, _ = generate_fixture(spec)
        self.assertEqual(first.shape, (32_000, 7))
        self.assertEqual(first.dtype, np.float32)
        np.testing.assert_array_equal(first, second)
        self.assertAlmostEqual(metadata["ground_truth_f0_hz_at_0_5s"][0], 61.7354, places=4)

    def test_yin_tracks_clean_low_b(self):
        spec = {"id": "low_b_fundamental", "kind": "clean", "active_channels": [0], "frets": [0] * 7}
        samples, _ = generate_fixture(spec)
        start = SAMPLE_RATE // 2 - WINDOW_SIZE // 2
        estimate = yin_fft(samples[start : start + WINDOW_SIZE, 0])
        self.assertIsNotNone(estimate)
        cents = 1200.0 * np.log2(estimate / 61.7354)
        self.assertLess(abs(cents), 15.0)

    def test_nu_capsule_reference_levels_are_separate_and_scaled(self):
        low_spec = {
            "id": "nu_level_reference",
            "kind": "clean",
            "active_channels": [0],
            "frets": [0] * 7,
            "input_profile": "cycfi_nu_multi_7",
            "amplitude_scale": 0.58,
        }
        high_spec = dict(low_spec, amplitude_scale=0.74)
        low, low_metadata = generate_fixture(low_spec)
        high, high_metadata = generate_fixture(high_spec)
        np.testing.assert_allclose(high, low * (0.74 / 0.58), rtol=2e-6, atol=2e-7)
        self.assertEqual(low_metadata["input_profile"], "cycfi_nu_multi_7")
        self.assertEqual(high_metadata["input_profile"], "cycfi_nu_multi_7")
        self.assertIn("not a voltage-calibrated ADC input", low_metadata["amplitude_scale_basis"])

    def test_corpus_writes_ground_truth_and_deterministic_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixtures = generate_corpus(root)
            self.assertEqual(len(fixtures), 10)
            self.assertTrue((root / "manifest.json").exists())
            self.assertTrue((root / "seven_string_chord.npz").exists())
            self.assertEqual(fixtures[2]["active_channels"], list(range(7)))
            self.assertEqual(fixtures[8]["input_profile"], "cycfi_nu_multi_7")
            self.assertEqual(fixtures[9]["input_profile"], "cycfi_nu_multi_7")


if __name__ == "__main__":
    unittest.main()
