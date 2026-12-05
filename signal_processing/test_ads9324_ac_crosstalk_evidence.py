import hashlib
import tempfile
import unittest
from pathlib import Path

from ads9324_ac_crosstalk_evidence import validate_and_analyze


def make_document(root: Path, frequencies=(1000.0,)) -> dict:
    network_bytes = b"test-only synthetic source-network placeholder"
    (root / "source-network.txt").write_bytes(network_bytes)
    capture_records = []
    baseline_by_frequency = {}
    for frequency_index, frequency in enumerate(frequencies):
        baseline_bytes = f"test-only synthetic baseline capture {frequency_index}\\n".encode()
        baseline_name = f"baseline-{frequency_index}.csv"
        (root / baseline_name).write_bytes(baseline_bytes)
        baseline_by_frequency[frequency] = (baseline_name, hashlib.sha256(baseline_bytes).hexdigest())
        for aggressor in range(1, 10):
            content = f"test-only synthetic raw-capture placeholder {frequency_index} {aggressor}\n".encode()
            capture_name = f"capture-{frequency_index}-{aggressor}.csv"
            (root / capture_name).write_bytes(content)
            victims = []
            for channel in range(1, 10):
                if channel == aggressor:
                    continue
                if channel == 9 and aggressor == 1:
                    measured, upper = None, 2.0e-5
                else:
                    measured, upper = 1.0e-4, None
                victim = {
                    "channel": channel,
                    "noise_floor_rms_v": 1.0e-5,
                    "fundamental_rms_v": measured,
                    "upper_bound_rms_v": upper,
                }
                if measured is not None:
                    victim["phase_deg"] = -35.0
                victims.append(victim)
            capture_records.append({
                "frequency_hz": frequency,
                "aggressor_channel": aggressor,
                "aggressor_fundamental_rms_v": 0.5,
                "baseline_capture_path": baseline_by_frequency[frequency][0],
                "baseline_capture_sha256": baseline_by_frequency[frequency][1],
                "sample_count": 9600,
                "analysis_window_cycles": 100.0,
                "capture_path": capture_name,
                "capture_sha256": hashlib.sha256(content).hexdigest(),
                "victims": victims,
            })
    return {
        "schema_version": "1.0",
        "evidence_class": "measured",
        "device": {
            "manufacturer": "Texas Instruments",
            "part_number": "ADS9324",
            "datasheet_revision": "SBASB22",
            "device_identifier": "TEST-FIXTURE-ONLY",
        },
        "provenance": {
            "measurement_id": "synthetic-test-fixture",
            "captured_utc": "2026-12-04T12:00:00Z",
            "setup_description": "Unit-test fixture only; no physical ADC or measurement",
            "signal_source": "synthetic unit-test data",
            "measurement_instrument": "none",
            "calibration_reference": "none",
        },
        "configuration": {
            "measurement_boundary": "adc_input_pins",
            "input_mode": "single_ended",
            "input_range_peak_v": 5.0,
            "bandwidth_mode": "low",
            "convst_rate_hz": 96000.0,
            "oversampling_ratio": 1,
            "temperature_c": 25.0,
            "avdd_5v_v": 5.0,
            "avdd_1v8_v": 1.8,
            "iovdd_v": 1.8,
            "reference_v": 4.096,
            "source_network_reference": "unit-test placeholder only",
            "source_network_path": "source-network.txt",
            "source_network_sha256": hashlib.sha256(network_bytes).hexdigest(),
            "active_channels": [1, 2, 3, 4, 5, 6, 7, 8, 9],
            "adc_calibration": {
                "adc_cal_performed": True,
                "system_offset_enabled": False,
                "system_gain_enabled": False,
                "system_phase_enabled": False,
            },
        },
        "frequency_runs": capture_records,
    }


class Ads9324AcCrosstalkEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.document = make_document(self.root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_complete_nine_channel_matrix_is_analyzed_without_acceptance_claim(self):
        report = validate_and_analyze(self.document, self.root)
        self.assertEqual(report["status"], "measurement_records_validated")
        self.assertEqual(report["frequency_count"], 1)
        self.assertEqual(report["directed_pair_measurement_count"], 72)
        self.assertEqual(len(report["results"]), 72)
        self.assertIsNone(report["numeric_acceptance_threshold_db"])
        self.assertEqual(report["acceptance_status"], "not_evaluated_no_reviewed_ac_crosstalk_threshold")

    def test_below_floor_victim_is_reported_as_upper_bound_not_zero(self):
        report = validate_and_analyze(self.document, self.root)
        row = next(
            item for item in report["results"]
            if item["aggressor_channel"] == 1 and item["victim_channel"] == 9
        )
        self.assertEqual(row["result_kind"], "upper_bound")
        self.assertGreater(row["relative_level_db"], -200.0)
        self.assertEqual(row["victim_level_rms_v_or_upper_bound"], 2.0e-5)

    def test_every_aggressor_and_victim_direction_is_required(self):
        self.document["frequency_runs"].pop()
        with self.assertRaisesRegex(ValueError, "at least one complete nine-aggressor"):
            validate_and_analyze(self.document, self.root)

    def test_duplicate_victim_channel_is_rejected(self):
        victims = self.document["frequency_runs"][0]["victims"]
        victims[-1]["channel"] = victims[0]["channel"]
        with self.assertRaisesRegex(ValueError, "unique non-aggressor"):
            validate_and_analyze(self.document, self.root)

    def test_synthetic_evidence_class_is_rejected(self):
        self.document["evidence_class"] = "synthetic"
        with self.assertRaisesRegex(ValueError, "only measured evidence"):
            validate_and_analyze(self.document, self.root)

    def test_capture_hash_mismatch_is_rejected(self):
        self.document["frequency_runs"][0]["capture_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate_and_analyze(self.document, self.root)

    def test_measured_victim_below_noise_floor_must_be_an_upper_bound(self):
        victim = self.document["frequency_runs"][0]["victims"][0]
        victim["fundamental_rms_v"] = 1.0e-6
        victim["upper_bound_rms_v"] = None
        with self.assertRaisesRegex(ValueError, "must exceed its noise floor"):
            validate_and_analyze(self.document, self.root)

    def test_baseline_capture_hash_mismatch_is_rejected(self):
        self.document["frequency_runs"][0]["baseline_capture_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "baseline_capture.sha256 does not match"):
            validate_and_analyze(self.document, self.root)

    def test_each_frequency_requires_one_consistent_baseline_capture(self):
        other_bytes = b"different test-only baseline capture"
        (self.root / "other-baseline.csv").write_bytes(other_bytes)
        # Clone the channel-1 capture as channel 2, preserving all victim coverage.
        replacement = dict(self.document["frequency_runs"][0])
        replacement["aggressor_channel"] = 2
        replacement["capture_path"] = "capture-0-2.csv"
        replacement["capture_sha256"] = hashlib.sha256((self.root / "capture-0-2.csv").read_bytes()).hexdigest()
        replacement["baseline_capture_path"] = "other-baseline.csv"
        replacement["baseline_capture_sha256"] = hashlib.sha256(other_bytes).hexdigest()
        replacement["victims"] = [v for v in replacement["victims"] if v["channel"] != 2] + [{
            "channel": 2, "noise_floor_rms_v": 1e-5, "fundamental_rms_v": 1e-4,
            "upper_bound_rms_v": None, "phase_deg": -35.0
        }]
        self.document["frequency_runs"].append(replacement)
        with self.assertRaisesRegex(ValueError, "one consistent matched no-aggressor baseline"):
            validate_and_analyze(self.document, self.root)

    def test_path_traversal_is_rejected(self):
        self.document["frequency_runs"][0]["capture_path"] = "../escape.csv"
        with self.assertRaisesRegex(ValueError, "inside the capture root"):
            validate_and_analyze(self.document, self.root)

    def test_two_frequency_points_need_full_pairwise_coverage(self):
        self.document = make_document(self.root, frequencies=(1000.0, 8000.0))
        report = validate_and_analyze(self.document, self.root)
        self.assertEqual(report["frequency_grid_hz"], [1000.0, 8000.0])
        self.assertEqual(report["directed_pair_measurement_count"], 144)


if __name__ == "__main__":
    unittest.main()
