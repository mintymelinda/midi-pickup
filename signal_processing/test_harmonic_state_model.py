import unittest

import numpy as np

from harmonic_state_model import absolute_cents_error, fit_harmonic_state
from pitch_benchmark import SAMPLE_RATE, STRINGS, generate_fixture


class HarmonicStateModelTests(unittest.TestCase):
    def _window(self, spec, channel, window_ms, center_s=0.5):
        samples, metadata = generate_fixture(spec)
        width = round(SAMPLE_RATE * window_ms / 1000.0)
        end = round(SAMPLE_RATE * center_s)
        return samples[end - width : end, channel], metadata

    def test_rejects_invalid_window_and_frequency_range(self):
        with self.assertRaises(ValueError):
            fit_harmonic_state(np.ones((64, 2)), SAMPLE_RATE, (55.0, 70.0))
        with self.assertRaises(ValueError):
            fit_harmonic_state(np.ones(16), SAMPLE_RATE, (55.0, 70.0))
        with self.assertRaises(ValueError):
            fit_harmonic_state(np.ones(64), SAMPLE_RATE, (70.0, 55.0))

    def test_silence_returns_no_state(self):
        estimate = fit_harmonic_state(np.zeros(256), SAMPLE_RATE, (55.0, 70.0))
        self.assertIsNone(estimate)

    def test_low_b_short_window_reports_weak_observability(self):
        spec = {
            "id": "low_b_upper_harmonics_state_test",
            "kind": "upper_harmonics",
            "active_channels": [0],
            "frets": [0] * 7,
        }
        window, _ = self._window(spec, 0, 8)
        estimate = fit_harmonic_state(
            window,
            SAMPLE_RATE,
            (55.0, 70.0),
            max_harmonics=6,
            coarse_step_hz=0.25,
        )
        self.assertIsNotNone(estimate)
        self.assertGreater(estimate["condition_number"], 100.0)
        self.assertTrue(
            estimate["frequency_ambiguous"] or not estimate["well_conditioned"]
        )
        self.assertIn(2, estimate["harmonic_numbers"])
        self.assertNotIn(1, estimate["harmonic_numbers"])

    def test_low_b_longer_window_recovers_fundamental(self):
        spec = {
            "id": "low_b_fundamental_state_test",
            "kind": "clean",
            "active_channels": [0],
            "frets": [0] * 7,
        }
        window, _ = self._window(spec, 0, 32)
        estimate = fit_harmonic_state(
            window,
            SAMPLE_RATE,
            (55.0, 70.0),
            max_harmonics=6,
            coarse_step_hz=0.25,
        )
        self.assertIsNotNone(estimate)
        self.assertLess(
            absolute_cents_error(estimate["frequency_hz"], STRINGS[0]["open_hz"]),
            10.0,
        )
        self.assertTrue(estimate["well_conditioned"])
        self.assertFalse(estimate["frequency_ambiguous"])

    def test_missing_fundamental_reports_octave_competitor(self):
        frequency_hz = STRINGS[0]["open_hz"]
        time_s = np.arange(round(SAMPLE_RATE * 0.032)) / SAMPLE_RATE
        signal = (
            0.8 * np.sin(2.0 * np.pi * 2 * frequency_hz * time_s + 0.4)
            + 0.4 * np.sin(2.0 * np.pi * 4 * frequency_hz * time_s + 0.8)
        )
        estimate = fit_harmonic_state(
            signal,
            SAMPLE_RATE,
            (55.0, 130.0),
            max_harmonics=6,
            coarse_step_hz=0.25,
        )
        self.assertIsNotNone(estimate)
        self.assertLessEqual(estimate["ambiguity_ratio"], 1.15)
        self.assertTrue(estimate["frequency_ambiguous"])

    def test_noise_only_does_not_look_like_a_strong_harmonic_fit(self):
        noise = np.random.default_rng(0xD5A).normal(0.0, 0.035, 256)
        estimate = fit_harmonic_state(
            noise,
            SAMPLE_RATE,
            (55.0, 70.0),
            max_harmonics=6,
            coarse_step_hz=0.25,
        )
        self.assertIsNotNone(estimate)
        self.assertLess(estimate["explained_energy"], 0.20)

    def test_seven_string_chord_retains_independent_channel_fits(self):
        spec = {
            "id": "seven_string_chord_state_test",
            "kind": "clean",
            "active_channels": list(range(7)),
            "frets": [0] * 7,
        }
        samples, _ = generate_fixture(spec)
        width = round(SAMPLE_RATE * 0.032)
        end = round(SAMPLE_RATE * 0.5)
        window = samples[end - width : end]
        for channel, string in enumerate(STRINGS):
            center_hz = string["open_hz"]
            estimate = fit_harmonic_state(
                window[:, channel],
                SAMPLE_RATE,
                (center_hz * 0.98, center_hz * 1.02),
                max_harmonics=8,
                coarse_step_hz=0.25,
            )
            self.assertIsNotNone(estimate, string["name"])
            error = absolute_cents_error(estimate["frequency_hz"], center_hz)
            self.assertLess(error, 10.0, string["name"])


if __name__ == "__main__":
    unittest.main()
