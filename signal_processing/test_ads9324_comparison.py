import tempfile
import unittest
from pathlib import Path

from ads9324_comparison import (
    ADS131_DELAY_S, ADS9324_DELAY_S, ADS9324_RATE, ADS9324_WINDOW,
    ADS131_RATE, ADS131_WINDOW, ADS131_TEMPORAL_WINDOW, ADS9324_TEMPORAL_WINDOW, run,
)


class ADS9324ComparisonTests(unittest.TestCase):
    def test_candidate_rates_and_window_durations_are_explicit(self):
        self.assertEqual(ADS131_RATE, 32_000)
        self.assertEqual(ADS9324_RATE, 31_250)
        self.assertAlmostEqual(ADS131_WINDOW / ADS131_RATE, 0.128)
        self.assertAlmostEqual(ADS9324_WINDOW / ADS9324_RATE, 0.128)
        self.assertAlmostEqual(ADS131_TEMPORAL_WINDOW / ADS131_RATE, 0.064)
        self.assertAlmostEqual(ADS9324_TEMPORAL_WINDOW / ADS9324_RATE, 0.064)
        self.assertAlmostEqual(ADS131_DELAY_S * 1e6, 46.5087890625, places=8)
        self.assertAlmostEqual(ADS9324_DELAY_S * 1e6, 15.5, places=8)

    def test_comparison_generates_all_paired_pitch_and_temporal_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run(Path(directory))
            self.assertEqual(report["status"], "passed")
            self.assertEqual(len(report["fixtures"]), 20)
            self.assertEqual(len(report["temporal"]), 10)
            candidates = {row["candidate"] for row in report["fixtures"]}
            self.assertEqual(candidates, {"ADS131M08", "ADS9324"})
            self.assertTrue((Path(directory) / "ads9324-comparison.json").exists())

    def test_noise_assumption_is_not_misrepresented_as_guaranteed(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run(Path(directory))
            model = report["model"]["ADS9324"]
            self.assertIn("not guaranteed", model["noise_assumption"])
            self.assertTrue(any("correlated noise" in item for item in report["limitations"]))


if __name__ == "__main__":
    unittest.main()
