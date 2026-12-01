import tempfile
import unittest
from pathlib import Path

from midi_round_trip import (
    _match_notes,
    encode_smf,
    midi_to_signal,
    parse_smf,
    run_round_trip,
)


class MidiRoundTripTests(unittest.TestCase):
    def test_standard_midi_file_serialization_round_trips_notes(self):
        source = [
            {"channel": 0, "pitch": 35, "velocity": 91, "start_s": 0.125, "end_s": 0.625},
            {"channel": 6, "pitch": 64, "velocity": 110, "start_s": 0.750, "end_s": 1.125},
        ]
        decoded = parse_smf(encode_smf(source))
        self.assertEqual(len(decoded), 2)
        for expected, actual in zip(source, decoded):
            self.assertEqual(actual["channel"], expected["channel"])
            self.assertEqual(actual["pitch"], expected["pitch"])
            self.assertEqual(actual["velocity"], expected["velocity"])
            self.assertAlmostEqual(actual["start_s"], expected["start_s"], places=4)
            self.assertAlmostEqual(actual["end_s"], expected["end_s"], places=4)

    def test_input_midi_channel_maps_to_string_and_adc_pipeline(self):
        notes = [{"channel": 0, "pitch": 35, "velocity": 96, "start_s": 0.18, "end_s": 0.78}]
        samples, metadata = midi_to_signal(notes)
        self.assertEqual(samples.shape, (48_000, 7))
        self.assertEqual(metadata["sample_rate_hz"], 32_000)
        self.assertEqual(len(metadata["events_by_channel"][0]), 1)
        self.assertTrue(all(not channel for channel in metadata["events_by_channel"][1:]))

    def test_rejects_notes_without_an_explicit_valid_string_assignment(self):
        with self.assertRaisesRegex(ValueError, "no string mapping"):
            midi_to_signal([{
                "channel": 9, "pitch": 60, "velocity": 90,
                "start_s": 0.2, "end_s": 0.6,
            }])
        with self.assertRaisesRegex(ValueError, "outside"):
            midi_to_signal([{
                "channel": 0, "pitch": 60, "velocity": 90,
                "start_s": 0.2, "end_s": 0.6,
            }])

    def test_note_matching_keeps_pitch_and_timing_errors_separate(self):
        reference = [{
            "channel": 0, "pitch": 35, "velocity": 96,
            "start_s": 0.2, "end_s": 0.7,
        }]
        captured = [{
            "channel": 0, "pitch": 35, "velocity": 90,
            "start_s": 0.212, "end_s": 0.746,
        }]
        metrics = _match_notes(reference, captured)
        self.assertEqual(metrics["true_positives"], 1)
        self.assertEqual(metrics["false_positives"], 0)
        self.assertEqual(metrics["false_negatives"], 0)
        self.assertAlmostEqual(metrics["note_on_latency_median_ms"], 12.0, places=6)
        self.assertAlmostEqual(metrics["note_off_latency_median_ms"], 46.0, places=6)
        self.assertEqual(metrics["velocity_error_abs_median"], 6)

    def test_single_low_b_midi_round_trip_runs_validator_and_writes_captured_smf(self):
        source = [{"channel": 0, "pitch": 35, "velocity": 96, "start_s": 0.18, "end_s": 0.78}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.mid"
            output_path = root / "captured.mid"
            report_path = root / "report.json"
            input_path.write_bytes(encode_smf(source))
            report = run_round_trip(input_path, output_path, report_path)
            self.assertTrue(output_path.exists())
            self.assertTrue(report_path.exists())
            self.assertEqual(report["evidence_class"], "synthetic_host_validator_round_trip")
            self.assertEqual(report["metrics"]["reference_note_count"], 1)
            self.assertGreaterEqual(report["metrics"]["captured_note_count"], 1)
            self.assertEqual(report["metrics"]["true_positives"], 1)
            self.assertEqual(report["metrics"]["recall"], 1.0)
            self.assertLessEqual(report["metrics"]["pitch_error_abs_p95_cents"], 50.0)


if __name__ == "__main__":
    unittest.main()
