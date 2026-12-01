import tempfile
import unittest
from pathlib import Path

from ads9324_comparison import (
    ADS131_DELAY_S, ADS9324_DELAY_S, ADS9324_BOXCAR_DELAY_S,
    ADS9324_ANALOG_PHASE_DELAY_S, ADS9324_RATE, ADS9324_WINDOW,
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
        self.assertAlmostEqual(ADS9324_BOXCAR_DELAY_S * 1e6, 15.5, places=8)
        self.assertAlmostEqual(ADS9324_ANALOG_PHASE_DELAY_S * 1e6, 6.2, places=8)
        self.assertAlmostEqual(ADS9324_DELAY_S * 1e6, 21.7, places=8)

    def test_comparison_generates_all_paired_pitch_and_temporal_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run(Path(directory))
            self.assertEqual(report["status"], "passed")
            self.assertEqual(len(report["fixtures"]), 50)
            self.assertEqual(len(report["temporal"]), 40)
            self.assertIn("same_channel_rearticulation", {row["fixture"] for row in report["temporal"]})
            self.assertIn("quiet_low_b_sustain", {row["fixture"] for row in report["temporal"]})
            self.assertIn("isolated_pick_transient", {row["fixture"] for row in report["temporal"]})
            self.assertIn("low_b_to_e2_transition", {row["fixture"] for row in report["temporal"]})
            self.assertTrue(all("detected_onset_events" in channel
                                for row in report["temporal"] for channel in row["channels"]))
            candidates = {row["candidate"] for row in report["fixtures"]}
            self.assertEqual(candidates, {
                "ADS131M08",
                "ADS9324-16bit-output-SNR16bit-assumption",
                "ADS9324-24bit-output-SNR16bit-assumption",
                "ADS9324-16bit-output-SNR24bit-assumption",
                "ADS9324-24bit-output-SNR24bit-assumption",
            })
            self.assertTrue((Path(directory) / "ads9324-comparison.json").exists())
            model = report["model"]["ADS9324"]
            self.assertIn("neither is guaranteed", model["noise_assumption"])
            self.assertEqual(model["sar_bits"], 16)
            self.assertEqual(model["output_modes"].keys(), {"16", "24"})
            self.assertIn("unknown", model["datasheet_snr_output_word_assumption"])
            scenarios = model["noise_calibration_scenarios"]
            self.assertEqual(set(scenarios), {
                "table_16bit_output_assumption",
                "table_24bit_output_assumption",
            })
            for scenario in scenarios.values():
                self.assertEqual(
                    set(scenario["modeled_output_noise_by_bits_vrms"]), {"16", "24"}
                )
            self.assertTrue(any(
                "fractional-word alignment" in item for item in report["limitations"]
            ))




if __name__ == "__main__":
    unittest.main()
