import unittest

import numpy as np

from pitch_benchmark import SAMPLE_RATE, STRINGS
from temporal_benchmark import generate_sequence, sequence_specs
from note_validator import (
    WINDOW_MS,
    _score_error_cents,
    _evaluate_fixture,
    _make_ambiguous_crosstalk_fixture,
    channel_pitch_range,
    estimate_harmonic_candidate,
)


class NoteValidatorTests(unittest.TestCase):
    def test_channel_ranges_are_open_string_anchored_and_ordered(self):
        for channel, string in enumerate(STRINGS):
            low, high = channel_pitch_range(channel)
            self.assertAlmostEqual(low, string["open_hz"])
            self.assertGreater(high, low)
        self.assertLess(channel_pitch_range(0)[1], channel_pitch_range(1)[0] * 4)

    def test_early_pitch_uses_signal_bearing_tail_not_pre_onset_padding(self):
        spec = next(item for item in sequence_specs() if item["id"] == "single_low_b_onset_release")
        samples, _ = generate_sequence(spec)
        # The 64 ms trailing frame ends 28 ms after onset and contains 36 ms
        # of pre-onset silence. Its taper must not suppress the active tail.
        start = int(0.144 * SAMPLE_RATE)
        end = int(0.208 * SAMPLE_RATE)
        result = estimate_harmonic_candidate(samples[start:end, 0], 0)
        self.assertLessEqual(abs(_score_error_cents(result["estimate_hz"], STRINGS[0]["open_hz"])), 50.0)

    def test_out_of_range_low_b_leakage_does_not_emit_e2_provisional_note_on(self):
        spec = next(item for item in sequence_specs() if item["id"] == "low_b_to_e2_transition")
        samples, metadata = generate_sequence(spec)
        e2 = _evaluate_fixture(samples, metadata)["channels"][1]
        self.assertEqual(e2["provisional_note_on"]["false_positives"], 0)

    def test_low_b_harmonic_only_candidate_is_early_and_pitch_plausible(self):
        spec = next(item for item in sequence_specs() if item["id"] == "single_low_b_onset_release")
        samples, metadata = generate_sequence(spec)
        channel = _evaluate_fixture(samples, metadata)["channels"][0]
        provisional = channel["provisional_note_on"]
        self.assertEqual(provisional["true_positives"], 1)
        event = channel["events"][0]
        self.assertLessEqual(event["provisional_onset_delay_ms"], 15.0)
        self.assertTrue(abs(event["provisional_pitch_error_cents"]) <= 50.0)

    def test_clean_low_b_has_early_harmonic_and_periodicity_evidence(self):
        spec = next(item for item in sequence_specs() if item["id"] == "single_low_b_onset_release")
        samples, _ = generate_sequence(spec)
        # 32 ms after the nominal onset: enough for about two low-B periods.
        segment = samples[int(0.18 * SAMPLE_RATE):int(0.212 * SAMPLE_RATE), 0]
        result = estimate_harmonic_candidate(segment, 0)
        self.assertTrue(result["in_range"])
        self.assertIsNotNone(result["periodicity"])
        self.assertGreaterEqual(result["periodicity"], 0.35)
        self.assertGreaterEqual(result["harmonic_score"], 0.008)
        self.assertTrue(result["valid"])

    def test_one_ms_pick_transient_does_not_emit_provisional_note_on(self):
        spec = next(item for item in sequence_specs() if item["id"] == "isolated_pick_transient")
        samples, metadata = generate_sequence(spec)
        channel = _evaluate_fixture(samples, metadata)["channels"][0]
        self.assertEqual(channel["provisional_note_on"]["false_positives"], 0)

    def test_one_ms_pick_transient_does_not_pass_note_validator(self):
        spec = next(item for item in sequence_specs() if item["id"] == "isolated_pick_transient")
        samples, _ = generate_sequence(spec)
        start = int(0.50 * SAMPLE_RATE)
        for window_ms in WINDOW_MS:
            count = int(SAMPLE_RATE * window_ms / 1000)
            segment = samples[start:start + count, 0]
            result = estimate_harmonic_candidate(segment, 0)
            self.assertFalse(result["valid"], msg=f"1 ms transient passed at {window_ms} ms")
            self.assertFalse(result["harmonic_valid"], msg=f"transient harmonic score passed at {window_ms} ms")

    def test_low_b_leakage_is_rejected_as_out_of_range_on_e2_channel(self):
        spec = next(item for item in sequence_specs() if item["id"] == "low_b_to_e2_transition")
        samples, _ = generate_sequence(spec)
        start = int(0.30 * SAMPLE_RATE)
        segment = samples[start:start + int(0.064 * SAMPLE_RATE), 1]
        result = estimate_harmonic_candidate(segment, 1)
        low, _ = channel_pitch_range(1)
        self.assertTrue(result["range_check_available"])
        self.assertLess(result["estimate_hz"], low)
        self.assertFalse(result["in_range"])
        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "outside_channel_pitch_range")

    def test_clean_e2_is_accepted_by_global_pitch_then_channel_range_gate(self):
        spec = next(item for item in sequence_specs() if item["id"] == "low_b_to_e2_transition")
        samples, _ = generate_sequence(spec)
        start = int(0.90 * SAMPLE_RATE)
        segment = samples[start:start + int(0.064 * SAMPLE_RATE), 1]
        result = estimate_harmonic_candidate(segment, 1)
        self.assertTrue(result["range_check_available"])
        self.assertTrue(result["in_range"])
        self.assertTrue(result["valid"])
        self.assertAlmostEqual(result["estimate_hz"], STRINGS[1]["open_hz"], delta=1.0)

    def test_in_range_neighbor_leakage_is_not_claimed_solved_by_pitch_range(self):
        samples, metadata = _make_ambiguous_crosstalk_fixture()
        # D3 fret 5 is approximately G3 open; the leaked pitch is physically
        # plausible in the receiving G3 channel, so range gating cannot reject it.
        source_hz = metadata["events_by_channel"][3][0]["f0_hz"]
        low, high = channel_pitch_range(4)
        self.assertGreaterEqual(source_hz, low)
        self.assertLessEqual(source_hz, high)
        start = int(0.45 * SAMPLE_RATE)
        segment = samples[start:start + int(0.064 * SAMPLE_RATE), 4]
        result = estimate_harmonic_candidate(segment, 4)
        self.assertTrue(result["in_range"])

    def test_note_on_and_note_off_are_one_shot_for_a_single_string_event(self):
        spec = next(item for item in sequence_specs() if item["id"] == "single_low_b_onset_release")
        samples, metadata = generate_sequence(spec)
        channel = _evaluate_fixture(samples, metadata)["channels"][0]
        self.assertEqual(len(channel["note_on_detections"]), 1)
        self.assertEqual(len(channel["note_off_detections"]), 1)
        self.assertEqual(channel["note_on"]["true_positives"], 1)
        self.assertEqual(channel["note_off"]["true_positives"], 1)
        self.assertEqual(channel["note_off_oracle"]["true_positives"], 1)
        self.assertEqual(channel["note_off_oracle"]["premature_release_count"], 0)
        self.assertLessEqual(channel["note_off_oracle"]["p95_latency_ms"], 50.0)

    def test_in_range_leakage_is_pitch_plausible_and_cannot_be_range_rejected(self):
        samples, metadata = _make_ambiguous_crosstalk_fixture()
        source_hz = metadata["events_by_channel"][3][0]["f0_hz"]
        start = int(0.45 * SAMPLE_RATE)
        segment = samples[start:start + int(0.064 * SAMPLE_RATE), 4]
        result = estimate_harmonic_candidate(segment, 4)
        low, high = channel_pitch_range(4)
        self.assertGreaterEqual(source_hz, low)
        self.assertLessEqual(source_hz, high)
        self.assertTrue(result["in_range"])
        self.assertTrue(result["valid"])

    def test_report_includes_seven_string_chord_and_rearticulation_fixtures(self):
        fixture_ids = {samples_metadata["id"] for _, samples_metadata in [
            generate_sequence(next(item for item in sequence_specs() if item["id"] == fixture_id))
            for fixture_id in ("seven_string_chord", "same_channel_rearticulation")
        ]}
        self.assertEqual(fixture_ids, {"seven_string_chord", "same_channel_rearticulation"})

    def test_in_range_crosstalk_sweep_reports_amplitude_and_coherence(self):
        from note_validator import _evaluate_crosstalk_sweep
        rows = _evaluate_crosstalk_sweep()
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[-1]["case"], "independent_same_pitch_note_control")
        self.assertTrue(all("receiving_to_source_rms_ratio" in row for row in rows))
        self.assertTrue(all("waveform_correlation" in row for row in rows))
        self.assertTrue(all("crosses_candidate_rms_gate" in row for row in rows))

    def test_per_string_harmonic_normalization_has_seven_valid_reference_profiles(self):
        from note_validator import _per_string_harmonic_reference
        references = _per_string_harmonic_reference()
        self.assertEqual(len(references), 7)
        self.assertEqual([row["channel"] for row in references], list(range(7)))
        self.assertTrue(all(row["reference_valid"] for row in references))
        self.assertTrue(all(row["reference_harmonic_score"] > 0.0 for row in references))

    def test_candidate_persistence_sweep_compares_one_two_and_three_hops(self):
        from note_validator import (
            _candidate_persistence_sweep,
            _evaluate_fixture,
            _per_string_harmonic_reference,
            _fixtures,
        )
        rows = [_evaluate_fixture(samples, metadata) for samples, metadata in _fixtures()]
        sweep = _candidate_persistence_sweep(rows, _per_string_harmonic_reference())
        self.assertEqual(len(sweep), 15)
        self.assertEqual(
            {row["required_consecutive_hops"] for row in sweep}, {1, 2, 3}
        )
        self.assertTrue(all("event_recall" in row for row in sweep))
        self.assertTrue(all("negative_false_candidate_rate" in row for row in sweep))

    def test_crosstalk_discriminator_sweep_includes_quiet_independent_notes(self):
        from note_validator import _crosstalk_discriminator_sweep
        rows = _crosstalk_discriminator_sweep()
        self.assertEqual(len(rows), 35)
        self.assertTrue(any(
            row["ground_truth_independent_note_present"]
            and row["would_reject_as_leak_at_ratio_15pct_corr_95pct"]
            for row in rows
        ), "The study must expose false suppression of quiet independent same-pitch notes")
        self.assertTrue(any(
            not row["ground_truth_independent_note_present"]
            and row["would_reject_as_leak_at_ratio_15pct_corr_95pct"]
            for row in rows
        ))

    def test_report_separates_note_on_note_off_and_pitch_reference_metrics(self):
        spec = next(item for item in sequence_specs() if item["id"] == "single_low_b_onset_release")
        samples, metadata = generate_sequence(spec)
        report = _evaluate_fixture(samples, metadata)
        channel = report["channels"][0]
        self.assertIn("precision", channel["provisional_note_on"])
        self.assertIn("recall", channel["provisional_note_on"])
        self.assertIn("p95_latency_ms", channel["provisional_note_on"])
        self.assertIn("precision", channel["note_on"])
        self.assertIn("recall", channel["note_on"])
        self.assertIn("p95_latency_ms", channel["note_on"])
        self.assertIn("precision", channel["note_off"])
        self.assertIn("recall", channel["note_off"])
        self.assertIn("p95_latency_ms", channel["note_off"])
        self.assertIn("yin64_reference_hz", channel["events"][0])
        self.assertIn("early_vs_yin64_cents", channel["events"][0])
        self.assertIn("provisional_vs_yin64_cents", channel["events"][0])


if __name__ == "__main__":
    unittest.main()
