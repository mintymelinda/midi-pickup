import tempfile
import unittest
from pathlib import Path

from temporal_benchmark import generate_sequence, sequence_specs
from transient_gate_study import evaluate_gate, run_study


class TransientGateStudyTests(unittest.TestCase):
    def _fixture(self, fixture_id):
        spec = next(item for item in sequence_specs() if item["id"] == fixture_id)
        return generate_sequence(spec)

    def test_one_frame_onset_is_faster_but_opens_on_pick_transient(self):
        samples, metadata = self._fixture("isolated_pick_transient")
        confirmed = evaluate_gate(samples, metadata, 0.035, 2, 3)["channels"][0]
        provisional = evaluate_gate(samples, metadata, 0.035, 1, 3)["channels"][0]
        self.assertEqual(confirmed["false_onset_edges"], 0)
        self.assertEqual(provisional["false_onset_edges"], 1)

    def test_quiet_sustained_note_exposes_baseline_threshold_sensitivity(self):
        samples, metadata = self._fixture("quiet_low_b_sustain")
        channel = evaluate_gate(samples, metadata, 0.035, 2, 3)["channels"][0]
        self.assertEqual(channel["detected_onset_events"], 1)
        self.assertEqual(channel["missed_onset_events"], 0)
        self.assertGreater(channel["missed_active_frame_rate"], 0.05)
        self.assertLess(channel["missed_active_frame_rate"], 0.25)

    def test_shorter_release_confirmation_reduces_release_delay(self):
        samples, metadata = self._fixture("single_low_b_onset_release")
        one_frame = evaluate_gate(samples, metadata, 0.035, 2, 1)["channels"][0]
        three_frames = evaluate_gate(samples, metadata, 0.035, 2, 3)["channels"][0]
        self.assertLess(
            one_frame["median_release_delay_ms"],
            three_frames["median_release_delay_ms"],
        )

    def test_parameter_sweep_is_complete_and_writes_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "transient-gate-study.json"
            report = run_study(path)
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["parameter_grid"]["configurations"], 32)
            self.assertEqual(report["parameter_grid"]["fixtures"], 8)
            self.assertEqual(report["parameter_grid"]["fixture_config_runs"], 256)
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
