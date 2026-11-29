import tempfile
import unittest
from pathlib import Path

import numpy as np

from pitch_benchmark import SAMPLE_RATE, generate_fixture, _fixture_spec
from adaptive_tracker_study import (
    CONFIDENCE_THRESHOLD, analyze_frame, run_study,
)


class AdaptiveTrackerStudyTests(unittest.TestCase):
    def test_provisional_estimate_always_uses_64ms(self):
        spec = next(item for item in _fixture_spec() if item["id"] == "low_b_fundamental")
        samples, _ = generate_fixture(spec)
        result = analyze_frame(samples, SAMPLE_RATE // 2, 0)
        self.assertEqual(result["provisional_window_ms"], 64.0)
        self.assertIn(result["provisional"]["tracker"], ("yin", "harmonic_summation", "none"))

    def test_refinement_is_optional_and_never_changes_initial_window(self):
        spec = next(item for item in _fixture_spec() if item["id"] == "low_b_upper_harmonics")
        samples, _ = generate_fixture(spec)
        result = analyze_frame(samples, SAMPLE_RATE // 2, 0)
        self.assertEqual(result["provisional_window_ms"], 64.0)
        self.assertLessEqual(result["selected_window_ms"], 128.0)
        if result["provisional"]["confidence"] >= CONFIDENCE_THRESHOLD:
            self.assertEqual(result["refinements"], [])

    def test_silence_does_not_claim_a_pitch(self):
        result = analyze_frame(np.zeros((SAMPLE_RATE, 1), dtype=np.float32), SAMPLE_RATE // 2, 0)
        self.assertIsNone(result["provisional"]["frequency_hz"])

    def test_report_contains_refinement_and_latency_accounting(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run_study(Path(directory) / "adaptive.json")
        self.assertEqual(report["initial_window"], "64ms")
        self.assertAlmostEqual(report["initial_decision_latency_lower_bound_ms"], 64.0465088, places=6)
        self.assertIn("frames_requesting_refinement", report)
        self.assertIn("low_b_fundamental", report["by_fixture"])
        self.assertIn("low_b_upper_harmonics", report["by_fixture"])
        self.assertEqual(report["evidence_class"], "synthetic_test")


if __name__ == "__main__":
    unittest.main()
