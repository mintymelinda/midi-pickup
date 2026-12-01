import unittest
import numpy as np
from pitch_benchmark import GROUP_DELAY_S, SAMPLE_RATE
from temporal_benchmark import HOP_SIZE, WINDOW_SIZE, benchmark_sequence, generate_sequence, sequence_specs

class TemporalBenchmarkTests(unittest.TestCase):
    def test_timing_uses_adc_cadence_and_short_causal_window(self):
        self.assertEqual(SAMPLE_RATE, 32_000)
        self.assertEqual(WINDOW_SIZE, 2_048)
        self.assertEqual(HOP_SIZE, 256)
        self.assertAlmostEqual(WINDOW_SIZE / SAMPLE_RATE * 1000.0, 64.0)
        self.assertAlmostEqual(HOP_SIZE / SAMPLE_RATE * 1000.0, 8.0)
        self.assertAlmostEqual(GROUP_DELAY_S * 1e6, 46.5087890625, places=8)

    def test_sequence_generation_is_deterministic(self):
        first, first_meta = generate_sequence(sequence_specs()[0])
        second, second_meta = generate_sequence(sequence_specs()[0])
        np.testing.assert_array_equal(first, second)
        self.assertEqual(first_meta, second_meta)
        self.assertEqual(first.shape, (48_000, 7))

    def test_noise_only_negative_control_does_not_open_gate(self):
        samples, metadata = generate_sequence(sequence_specs()[-1])
        report = benchmark_sequence(samples, metadata)
        self.assertTrue(all(c["detected_active_frames"] == 0 for c in report["channels"]))
        self.assertTrue(all(c["false_active_frame_rate"] == 0.0 for c in report["channels"]))

    def test_low_b_sequence_detects_onset_and_release(self):
        samples, metadata = generate_sequence(sequence_specs()[0])
        channel = benchmark_sequence(samples, metadata)["channels"][0]
        self.assertEqual(len(channel["events"]), 1)
        self.assertIsNotNone(channel["median_onset_detection_delay_ms"])
        self.assertIsNotNone(channel["median_release_detection_delay_ms"])
        self.assertGreater(channel["median_onset_detection_delay_ms"], 0.0)
        self.assertLess(channel["median_onset_detection_delay_ms"], 60.0)
        self.assertLess(channel["median_release_detection_delay_ms"], 70.0)
        self.assertLess(channel["false_active_frame_rate"], 0.08)
        self.assertGreater(channel["trackers"]["yin_fft"]["pitch_frames"], 0)

    def test_low_b_to_e2_fixture_uses_distinct_string_channels(self):
        spec = next(s for s in sequence_specs() if s["id"] == "low_b_to_e2_transition")
        self.assertEqual([event["channel"] for event in spec["events"]], [0, 1])
        samples, metadata = generate_sequence(spec)
        report = benchmark_sequence(samples, metadata)
        self.assertEqual(metadata["events_by_channel"][0][0]["label"], "low_b")
        self.assertEqual(metadata["events_by_channel"][1][0]["label"], "e2")
        self.assertEqual(len(report["channels"][0]["events"]), 1)
        self.assertEqual(len(report["channels"][1]["events"]), 1)
        self.assertTrue(all("detected_rising_edge" in frame for channel in report["channels"] for frame in channel["frames"]))

    def test_same_channel_rearticulation_scores_distinct_note_edges(self):
        spec = next(s for s in sequence_specs() if s["id"] == "same_channel_rearticulation")
        samples, metadata = generate_sequence(spec)
        channel = benchmark_sequence(samples, metadata)["channels"][0]
        self.assertEqual(len(channel["events"]), 2)
        self.assertEqual(channel["detected_onset_events"], 2)
        self.assertEqual(channel["detected_release_events"], 2)
        self.assertGreaterEqual(channel["onset_event_detection_rate"], 1.0)

if __name__ == "__main__":
    unittest.main()
