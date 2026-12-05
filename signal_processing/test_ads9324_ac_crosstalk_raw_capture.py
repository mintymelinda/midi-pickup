from __future__ import annotations

import csv
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from ads9324_ac_crosstalk_raw_capture import (
    CSV_HEADER,
    RAW_CAPTURE_FORMAT,
    _decode_sample,
    read_nine_channel_csv,
    validate_and_analyze_raw,
)


def _write_capture(path: Path, samples: np.ndarray, *, encoding: str = "volts") -> str:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        for index, row in enumerate(samples):
            writer.writerow([index, *(f"{float(value):.12g}" for value in row)])
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_raw_document(root: Path, *, frequencies=(1000.0,), sample_count=9600) -> dict:
    sample_rate = 96_000.0
    angle = 2.0 * math.pi * frequencies[0] * np.arange(sample_count) / sample_rate
    rng = np.random.default_rng(92417)
    baseline = rng.normal(0.0, 2.0e-5, size=(sample_count, 9))
    baseline_path = root / "baseline-0.csv"
    baseline_digest = _write_capture(baseline_path, baseline)
    native_baseline_path = root / "native-baseline-0.bin"
    native_baseline_bytes = b"synthetic test-only native baseline export"
    native_baseline_path.write_bytes(native_baseline_bytes)
    native_baseline_digest = hashlib.sha256(native_baseline_bytes).hexdigest()
    source_network = b"test fixture only: explicit source and termination network\n"
    (root / "source-network.txt").write_bytes(source_network)

    runs = []
    for frequency_index, frequency in enumerate(frequencies):
        if frequency_index == 0:
            current_baseline_path = "baseline-0.csv"
            current_baseline_digest = baseline_digest
            baseline_data = baseline
        else:
            current_angle = 2.0 * math.pi * frequency * np.arange(sample_count) / sample_rate
            baseline_data = rng.normal(0.0, 2.0e-5, size=(sample_count, 9))
            name = f"baseline-{frequency_index}.csv"
            current_baseline_path = name
            current_baseline_digest = _write_capture(root / name, baseline_data)
            native_baseline_path = root / f"native-baseline-{frequency_index}.bin"
            native_baseline_bytes = f"synthetic test-only native baseline export {frequency_index}".encode()
            native_baseline_path.write_bytes(native_baseline_bytes)
            native_baseline_digest = hashlib.sha256(native_baseline_bytes).hexdigest()
        current_angle = 2.0 * math.pi * frequency * np.arange(sample_count) / sample_rate
        for aggressor in range(1, 10):
            capture = rng.normal(0.0, 2.0e-5, size=(sample_count, 9))
            for channel in range(1, 10):
                if channel == aggressor:
                    rms = 0.3
                    phase = 0.31 + channel * 0.07
                elif aggressor == 1 and channel == 9:
                    rms = 0.2e-6  # Deliberately below the raw-sample detection floor.
                    phase = -0.4
                else:
                    rms = 25.0e-6
                    phase = -0.25 + channel * 0.05
                capture[:, channel - 1] += (
                    math.sqrt(2.0) * rms * np.sin(current_angle + phase)
                )
            capture_path = f"capture-{frequency_index}-{aggressor}.csv"
            capture_digest = _write_capture(root / capture_path, capture)
            native_capture_path = f"native-capture-{frequency_index}-{aggressor}.bin"
            native_capture_bytes = f"synthetic test-only native aggressor export {frequency_index} {aggressor}".encode()
            (root / native_capture_path).write_bytes(native_capture_bytes)
            native_capture_digest = hashlib.sha256(native_capture_bytes).hexdigest()
            runs.append({
                "frequency_hz": frequency,
                "aggressor_channel": aggressor,
                "baseline_capture_path": current_baseline_path,
                "baseline_capture_sha256": current_baseline_digest,
                "baseline_capture_sample_count": sample_count,
                "sample_count": sample_count,
                "capture_path": capture_path,
                "capture_sha256": capture_digest,
                "native_baseline_capture_path": str(native_baseline_path.relative_to(root)),
                "native_baseline_capture_sha256": native_baseline_digest,
                "native_capture_path": native_capture_path,
                "native_capture_sha256": native_capture_digest,
            })

    return {
        "schema_version": "2.0",
        "evidence_class": "measured",
        "device": {
            "manufacturer": "Texas Instruments",
            "part_number": "ADS9324",
            "datasheet_revision": "SBASB22",
            "device_identifier": "TEST-FIXTURE-ONLY",
        },
        "provenance": {
            "measurement_id": "raw-sample-unit-test-fixture",
            "captured_utc": "2026-12-05T12:00:00Z",
            "setup_description": "Synthetic unit-test fixture only; not a physical ADS9324 measurement",
            "signal_source": "synthetic test-only sine and noise",
            "measurement_instrument": "none",
            "calibration_reference": "none",
        },
        "configuration": {
            "measurement_boundary": "adc_input_pins",
            "input_mode": "single_ended",
            "input_range_peak_v": 5.0,
            "bandwidth_mode": "low",
            "convst_rate_hz": sample_rate,
            "oversampling_ratio": 1,
            "temperature_c": 25.0,
            "avdd_5v_v": 5.0,
            "avdd_1v8_v": 1.8,
            "iovdd_v": 1.8,
            "reference_v": 4.096,
            "source_network_reference": "unit-test source network",
            "source_network_path": "source-network.txt",
            "source_network_sha256": hashlib.sha256(source_network).hexdigest(),
            "active_channels": [1, 2, 3, 4, 5, 6, 7, 8, 9],
            "adc_calibration": {
                "adc_cal_performed": True,
                "system_offset_enabled": False,
                "system_gain_enabled": False,
                "system_phase_enabled": False,
            },
            "raw_capture_format": RAW_CAPTURE_FORMAT,
            "capture_encoding": "volts",
            "capture_sample_rate_hz": sample_rate,
            "capture_sample_rate_reference": "synthetic fixture metadata; production value must be instrument/clock traceable",
            "native_capture_format": "synthetic test-only opaque source-export placeholder",
            "normalization_tool": "test-fixture-writer",
            "normalization_tool_version": "1.0-test",
            "normalization_description": "Test-only generated samples; not a native EVM conversion or physical measurement.",
        },
        "frequency_runs": runs,
    }


class Ads9324AcRawCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.document = make_raw_document(self.root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_all_directed_pair_amplitudes_are_derived_from_raw_samples(self):
        report = validate_and_analyze_raw(self.document, self.root)
        self.assertEqual(report["status"], "measurement_records_validated")
        self.assertEqual(report["input_schema_version"], "2.0")
        self.assertEqual(report["raw_capture_analysis"]["status"], "calculated_from_raw_samples")
        self.assertEqual(report["directed_pair_measurement_count"], 72)
        self.assertEqual(len(report["raw_capture_analysis"]["capture_quality"]), 9)
        resolved = next(
            row for row in report["results"]
            if row["aggressor_channel"] == 1 and row["victim_channel"] == 2
        )
        expected_db = 20.0 * math.log10(25.0e-6 / 0.3)
        self.assertAlmostEqual(resolved["relative_level_db"], expected_db, delta=1.0)
        self.assertEqual(resolved["result_kind"], "measured_point")
        upper = next(
            row for row in report["results"]
            if row["aggressor_channel"] == 1 and row["victim_channel"] == 9
        )
        self.assertEqual(upper["result_kind"], "upper_bound")
        self.assertGreater(upper["noise_floor_rms_v"], 0.0)
        self.assertIsNone(report["numeric_acceptance_threshold_db"])

    def test_raw_capture_tampering_is_rejected_before_analysis(self):
        capture = self.root / self.document["frequency_runs"][0]["capture_path"]
        capture.write_text(capture.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "does not match the referenced raw capture"):
            validate_and_analyze_raw(self.document, self.root)

    def test_native_source_export_tampering_is_rejected(self):
        record = self.document["frequency_runs"][0]
        native = self.root / record["native_capture_path"]
        native.write_bytes(native.read_bytes() + b"tampered")
        with self.assertRaisesRegex(ValueError, "does not match the referenced raw capture"):
            validate_and_analyze_raw(self.document, self.root)

    def test_native_source_hash_is_required_to_trace_normalized_capture(self):
        del self.document["frequency_runs"][0]["native_capture_sha256"]
        with self.assertRaisesRegex(ValueError, "keys mismatch"):
            validate_and_analyze_raw(self.document, self.root)

    def test_csv_header_must_be_exact_normalized_nine_channel_contract(self):
        record = self.document["frequency_runs"][0]
        capture = self.root / record["capture_path"]
        content = capture.read_text(encoding="utf-8")
        content = content.replace("AIN9", "AIN10", 1)
        capture.write_text(content, encoding="utf-8")
        record["capture_sha256"] = hashlib.sha256(capture.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "header must be exactly"):
            validate_and_analyze_raw(self.document, self.root)

    def test_sample_indices_must_be_consecutive_and_start_at_zero(self):
        record = self.document["frequency_runs"][0]
        capture = self.root / record["capture_path"]
        lines = capture.read_text(encoding="utf-8").splitlines()
        parts = lines[1].split(",")
        parts[0] = "4"
        lines[1] = ",".join(parts)
        capture.write_text("\n".join(lines) + "\n", encoding="utf-8")
        record["capture_sha256"] = hashlib.sha256(capture.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "consecutive from zero"):
            validate_and_analyze_raw(self.document, self.root)

    def test_sample_count_must_match_file_rows(self):
        record = self.document["frequency_runs"][0]
        record["sample_count"] -= 1
        record["baseline_capture_sample_count"] -= 1
        with self.assertRaisesRegex(ValueError, "more rows than sample_count"):
            validate_and_analyze_raw(self.document, self.root)

    def test_capture_sample_rate_must_keep_stimulus_below_nyquist(self):
        self.document["configuration"]["capture_sample_rate_hz"] = 1500.0
        with self.assertRaisesRegex(ValueError, "below the capture Nyquist"):
            validate_and_analyze_raw(self.document, self.root)

    def test_clipped_voltage_samples_are_rejected(self):
        record = self.document["frequency_runs"][0]
        capture = self.root / record["capture_path"]
        lines = capture.read_text(encoding="utf-8").splitlines()
        parts = lines[1].split(",")
        parts[1] = "5.0"
        lines[1] = ",".join(parts)
        capture.write_text("\n".join(lines) + "\n", encoding="utf-8")
        record["capture_sha256"] = hashlib.sha256(capture.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "reaches or exceeds full-scale"):
            validate_and_analyze_raw(self.document, self.root)

    def test_integer_adc_encodings_are_converted_using_declared_range(self):
        self.assertAlmostEqual(
            _decode_sample("16384", "twos_complement_16bit", 5.0, "sample"),
            2.5,
        )
        self.assertAlmostEqual(
            _decode_sample("49152", "offset_binary_16bit", 5.0, "sample"),
            2.5,
        )
        with self.assertRaisesRegex(ValueError, "outside signed 16-bit"):
            _decode_sample("32768", "twos_complement_16bit", 5.0, "sample")
        with self.assertRaisesRegex(ValueError, "outside offset-binary"):
            _decode_sample("-1", "offset_binary_16bit", 5.0, "sample")

    def test_unresolved_aggressor_is_rejected_instead_of_reporting_fake_pairs(self):
        for record in self.document["frequency_runs"]:
            path = self.root / record["capture_path"]
            matrix = read_nine_channel_csv(
                path,
                sample_count=record["sample_count"],
                encoding="volts",
                full_scale_peak_v=5.0,
            )
            matrix[:, record["aggressor_channel"] - 1] *= 0.0
            record["capture_sha256"] = _write_capture(path, matrix)
        with self.assertRaisesRegex(ValueError, "stimulus is not resolved above"):
            validate_and_analyze_raw(self.document, self.root)

    def test_missing_aggressor_frequency_pair_is_rejected(self):
        self.document["frequency_runs"].pop()
        with self.assertRaisesRegex(ValueError, "at least one complete nine-aggressor"):
            validate_and_analyze_raw(self.document, self.root)

    def test_one_frequency_cannot_mix_baseline_capture_files(self):
        record = self.document["frequency_runs"][-1]
        record["baseline_capture_path"] = self.document["frequency_runs"][0]["capture_path"]
        record["baseline_capture_sha256"] = self.document["frequency_runs"][0]["capture_sha256"]
        with self.assertRaisesRegex(ValueError, "one consistent normalized and native baseline capture"):
            validate_and_analyze_raw(self.document, self.root)

    def test_raw_document_rejects_legacy_manual_amplitude_fields(self):
        self.document["frequency_runs"][0]["aggressor_fundamental_rms_v"] = 0.3
        with self.assertRaisesRegex(ValueError, "keys mismatch"):
            validate_and_analyze_raw(self.document, self.root)


if __name__ == "__main__":
    unittest.main()
