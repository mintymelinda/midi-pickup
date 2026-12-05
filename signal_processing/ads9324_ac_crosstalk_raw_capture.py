"""Analyze ADS9324 AC crosstalk directly from synchronized nine-channel samples.

The input CSV is a project-normalized interchange format, not a claim about the
native ADS9324EVM GUI CSV layout. Amplitudes are never taken from operator-
entered RMS fields: DC + sine + cosine are fitted to each channel, matched
baseline phasors are subtracted, and a three-sigma quadrature uncertainty bound
is used as the per-pair detection floor.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np

from ads9324_ac_crosstalk_evidence import (
    CHANNELS,
    _integer,
    _number,
    _object,
    _sha256,
    _text,
    validate_and_analyze,
)

RAW_SCHEMA_VERSION = "2.0"
RAW_CAPTURE_FORMAT = "midi-pickup-nine-channel-csv-v1"
CSV_HEADER = ["sample_index", *(f"AIN{channel}" for channel in CHANNELS)]
MAX_SAMPLE_COUNT = 2_000_000


def _verified_capture_path(
    capture_root: Path,
    relative_name: Any,
    expected_digest: Any,
    field: str,
) -> tuple[Path, str]:
    name = _text(relative_name, f"{field}.path")
    posix = PurePosixPath(name)
    if posix.is_absolute() or ".." in posix.parts or not posix.parts:
        raise ValueError(f"{field}.path must remain inside the capture root")
    digest = _sha256(expected_digest, f"{field}.sha256")
    root = capture_root.resolve()
    path = root.joinpath(*posix.parts).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"{field}.path does not resolve to a file inside capture root")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != digest:
        raise ValueError(f"{field}.sha256 does not match the referenced raw capture")
    return path, digest


def _decode_sample(value: str, encoding: str, full_scale_peak_v: float, field: str) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(numeric):
        raise ValueError(f"{field} must be finite")
    if encoding == "volts":
        if abs(numeric) >= full_scale_peak_v:
            raise ValueError(f"{field} reaches or exceeds full-scale; clipped captures are not valid crosstalk evidence")
        return numeric
    if not numeric.is_integer():
        raise ValueError(f"{field} must be an integer ADC code for {encoding}")
    code = int(numeric)
    if encoding == "twos_complement_16bit":
        if not -32768 <= code <= 32767:
            raise ValueError(f"{field} is outside signed 16-bit ADC code range")
        if code == -32768 or code == 32767:
            raise ValueError(f"{field} reaches an ADC output rail; clipped captures are not valid crosstalk evidence")
        return code * full_scale_peak_v / 32768.0
    if encoding == "offset_binary_16bit":
        if not 0 <= code <= 65535:
            raise ValueError(f"{field} is outside offset-binary 16-bit ADC code range")
        if code == 0 or code == 65535:
            raise ValueError(f"{field} reaches an ADC output rail; clipped captures are not valid crosstalk evidence")
        return (code - 32768) * full_scale_peak_v / 32768.0
    raise ValueError(f"unsupported raw capture encoding: {encoding}")


def read_nine_channel_csv(
    path: Path,
    *,
    sample_count: int,
    encoding: str,
    full_scale_peak_v: float,
) -> np.ndarray:
    """Read the strict project-normalized sample_index,AIN1..AIN9 CSV format."""
    sample_count = _integer(sample_count, "sample_count", minimum=1024)
    if sample_count > MAX_SAMPLE_COUNT:
        raise ValueError(f"sample_count exceeds the configured safety limit of {MAX_SAMPLE_COUNT}")
    if encoding not in {"volts", "twos_complement_16bit", "offset_binary_16bit"}:
        raise ValueError("capture_encoding is unsupported")
    full_scale_peak_v = _number(full_scale_peak_v, "input_range_peak_v", positive=True)

    samples = np.empty((sample_count, len(CHANNELS)), dtype=np.float64)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != CSV_HEADER:
                raise ValueError(
                    "raw capture CSV header must be exactly "
                    "'sample_index,AIN1,AIN2,AIN3,AIN4,AIN5,AIN6,AIN7,AIN8,AIN9'"
                )
            count = 0
            for row in reader:
                if count >= sample_count:
                    raise ValueError("raw capture contains more rows than sample_count")
                if None in row or any(row.get(name) is None for name in CSV_HEADER):
                    raise ValueError(f"raw capture row {count + 2} has missing or extra columns")
                try:
                    sample_index = int(row["sample_index"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"sample_index on row {count + 2} must be an integer") from exc
                if sample_index != count:
                    raise ValueError(
                        f"sample_index must be consecutive from zero; expected {count}, got {sample_index}"
                    )
                for column, channel in enumerate(CHANNELS):
                    samples[count, column] = _decode_sample(
                        row[f"AIN{channel}"],
                        encoding,
                        full_scale_peak_v,
                        f"row {count + 2} AIN{channel}",
                    )
                count += 1
    except OSError as exc:
        raise ValueError(f"unable to read raw capture {path}: {exc}") from exc
    if count != sample_count:
        raise ValueError(f"raw capture has {count} rows; expected {sample_count}")
    if not np.isfinite(samples).all():
        raise ValueError("raw capture contains a non-finite sample")
    return samples


def _fit_fundamental(
    samples: np.ndarray,
    *,
    frequency_hz: float,
    sample_rate_hz: float,
) -> dict[str, np.ndarray]:
    """Jointly fit DC, sine, and cosine terms for all nine channels."""
    count = samples.shape[0]
    if samples.shape != (count, len(CHANNELS)) or count < 1024:
        raise ValueError("raw capture must contain at least 1024 samples for all nine channels")
    frequency_hz = _number(frequency_hz, "frequency_hz", positive=True)
    sample_rate_hz = _number(sample_rate_hz, "capture_sample_rate_hz", positive=True)
    if frequency_hz >= sample_rate_hz / 2.0:
        raise ValueError("stimulus frequency must be below the capture Nyquist frequency")

    sample_time = np.arange(count, dtype=np.float64) / sample_rate_hz
    angle = 2.0 * math.pi * frequency_hz * sample_time
    design = np.column_stack((np.ones(count, dtype=np.float64), np.sin(angle), np.cos(angle)))
    coefficients, _, rank, _ = np.linalg.lstsq(design, samples, rcond=None)
    if rank != 3:
        raise ValueError("sine-fit design matrix is rank deficient")
    residual = samples - design @ coefficients
    degrees_of_freedom = count - 3
    residual_variance = np.sum(residual * residual, axis=0) / degrees_of_freedom
    covariance_factor = np.linalg.inv(design.T @ design)
    coefficient_standard_error = np.sqrt(
        np.maximum(residual_variance[:, None] * np.diag(covariance_factor)[None, :], 0.0)
    )
    return {
        "coefficients": coefficients.T,  # [channel, dc/sine/cosine]
        "standard_errors": coefficient_standard_error,  # [channel, dc/sine/cosine]
        "residual_rms_v": np.sqrt(np.mean(residual * residual, axis=0)),
        "cycles_in_window": np.asarray([count * frequency_hz / sample_rate_hz]),
    }


def _phasor_rms(sine_peak: float, cosine_peak: float) -> float:
    return math.hypot(sine_peak, cosine_peak) / math.sqrt(2.0)


def _relative_phase_deg(
    victim_sine: float,
    victim_cosine: float,
    aggressor_sine: float,
    aggressor_cosine: float,
) -> float:
    victim_phase = math.atan2(victim_cosine, victim_sine)
    aggressor_phase = math.atan2(aggressor_cosine, aggressor_sine)
    delta = math.degrees(victim_phase - aggressor_phase)
    return (delta + 180.0) % 360.0 - 180.0


def _pair_detection_floor_rms_v(
    baseline_fit: dict[str, np.ndarray],
    capture_fit: dict[str, np.ndarray],
    channel_index: int,
) -> float:
    """Conservative 3-sigma radial bound from independent fit uncertainties."""
    baseline_se = baseline_fit["standard_errors"][channel_index, 1:3]
    capture_se = capture_fit["standard_errors"][channel_index, 1:3]
    combined_component_variance = baseline_se * baseline_se + capture_se * capture_se
    floor = 3.0 * math.sqrt(float(np.sum(combined_component_variance))) / math.sqrt(2.0)
    # The floor is a statistical detection limit, not a system performance limit.
    if not math.isfinite(floor) or floor <= 0.0:
        raise ValueError(
            f"channel {channel_index + 1} has no positive residual-based noise estimate; "
            "repeat the capture with a measurable baseline noise floor"
        )
    return floor


def _validate_raw_document(document: Any) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    top_keys = {"schema_version", "evidence_class", "device", "provenance", "configuration", "frequency_runs"}
    top = _object(document, "document", top_keys)
    if top["schema_version"] != RAW_SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {RAW_SCHEMA_VERSION!r}")
    if top["evidence_class"] != "measured":
        raise ValueError("only measured raw captures are accepted; synthetic scenarios are not evidence")

    config = dict(top["configuration"]) if isinstance(top["configuration"], dict) else {}
    raw_config_keys = {
        "measurement_boundary", "input_mode", "input_range_peak_v", "bandwidth_mode",
        "convst_rate_hz", "oversampling_ratio", "temperature_c", "avdd_5v_v",
        "avdd_1v8_v", "iovdd_v", "reference_v", "source_network_reference",
        "source_network_path", "source_network_sha256", "active_channels", "adc_calibration",
        "raw_capture_format", "capture_encoding", "capture_sample_rate_hz",
        "capture_sample_rate_reference", "native_capture_format",
        "normalization_tool", "normalization_tool_version", "normalization_description",
    }
    config = _object(config, "configuration", raw_config_keys)
    if config["raw_capture_format"] != RAW_CAPTURE_FORMAT:
        raise ValueError(f"configuration.raw_capture_format must be {RAW_CAPTURE_FORMAT!r}")
    if config["capture_encoding"] not in {"volts", "twos_complement_16bit", "offset_binary_16bit"}:
        raise ValueError("configuration.capture_encoding is unsupported")
    _number(config["capture_sample_rate_hz"], "configuration.capture_sample_rate_hz", positive=True)
    _text(config["capture_sample_rate_reference"], "configuration.capture_sample_rate_reference")
    for key in (
        "native_capture_format", "normalization_tool",
        "normalization_tool_version", "normalization_description",
    ):
        _text(config[key], f"configuration.{key}")

    raw_runs = top["frequency_runs"]
    if not isinstance(raw_runs, list) or len(raw_runs) < len(CHANNELS):
        raise ValueError("frequency_runs must contain at least nine aggressor captures")
    required_run_keys = {
        "frequency_hz", "aggressor_channel", "baseline_capture_path",
        "baseline_capture_sha256", "baseline_capture_sample_count", "sample_count",
        "capture_path", "capture_sha256",
        "native_baseline_capture_path", "native_baseline_capture_sha256",
        "native_capture_path", "native_capture_sha256",
    }
    runs: list[dict[str, Any]] = []
    for index, raw_run in enumerate(raw_runs):
        runs.append(_object(raw_run, f"frequency_runs[{index}]", required_run_keys))
    return top, config, runs


def validate_and_analyze_raw(document: Any, capture_root: Path) -> dict[str, Any]:
    """Derive all 72 directed-pair amplitudes from raw samples, then validate coverage."""
    top, config, raw_runs = _validate_raw_document(document)
    sample_rate_hz = _number(config["capture_sample_rate_hz"], "capture_sample_rate_hz", positive=True)
    full_scale_peak_v = _number(config["input_range_peak_v"], "input_range_peak_v", positive=True)
    encoding = config["capture_encoding"]

    baseline_cache: dict[
        tuple[str, str, int, str, str],
        tuple[np.ndarray, dict[str, np.ndarray]],
    ] = {}
    frequency_to_baseline: dict[float, tuple[str, str, int, str, str]] = {}
    normalized_runs: list[dict[str, Any]] = []
    capture_quality: list[dict[str, Any]] = []

    for index, raw_run in enumerate(raw_runs):
        run_field = f"frequency_runs[{index}]"
        frequency = _number(raw_run["frequency_hz"], f"{run_field}.frequency_hz", positive=True)
        aggressor = _integer(raw_run["aggressor_channel"], f"{run_field}.aggressor_channel")
        if aggressor not in CHANNELS:
            raise ValueError(f"{run_field}.aggressor_channel must be in 1..9")
        sample_count = _integer(raw_run["sample_count"], f"{run_field}.sample_count", minimum=1024)
        baseline_count = _integer(
            raw_run["baseline_capture_sample_count"],
            f"{run_field}.baseline_capture_sample_count",
            minimum=1024,
        )
        if baseline_count != sample_count:
            raise ValueError(f"{run_field} baseline and aggressor captures must have equal sample counts")
        if sample_count > MAX_SAMPLE_COUNT:
            raise ValueError(f"{run_field}.sample_count exceeds {MAX_SAMPLE_COUNT}")

        baseline_path, baseline_digest = _verified_capture_path(
            capture_root,
            raw_run["baseline_capture_path"],
            raw_run["baseline_capture_sha256"],
            f"{run_field}.baseline_capture",
        )
        native_baseline_path, native_baseline_digest = _verified_capture_path(
            capture_root,
            raw_run["native_baseline_capture_path"],
            raw_run["native_baseline_capture_sha256"],
            f"{run_field}.native_baseline_capture",
        )
        baseline_key = (
            str(baseline_path), baseline_digest, baseline_count,
            str(native_baseline_path), native_baseline_digest,
        )
        previous_baseline = frequency_to_baseline.setdefault(frequency, baseline_key)
        if previous_baseline != baseline_key:
            raise ValueError(f"frequency {frequency} Hz must use one consistent normalized and native baseline capture")
        if baseline_key not in baseline_cache:
            baseline_samples = read_nine_channel_csv(
                baseline_path,
                sample_count=baseline_count,
                encoding=encoding,
                full_scale_peak_v=full_scale_peak_v,
            )
            baseline_fit = _fit_fundamental(
                baseline_samples,
                frequency_hz=frequency,
                sample_rate_hz=sample_rate_hz,
            )
            baseline_cache[baseline_key] = (baseline_samples, baseline_fit)
        _, baseline_fit = baseline_cache[baseline_key]

        capture_path, capture_digest = _verified_capture_path(
            capture_root,
            raw_run["capture_path"],
            raw_run["capture_sha256"],
            run_field,
        )
        native_capture_path, native_capture_digest = _verified_capture_path(
            capture_root,
            raw_run["native_capture_path"],
            raw_run["native_capture_sha256"],
            f"{run_field}.native_capture",
        )
        capture_samples = read_nine_channel_csv(
            capture_path,
            sample_count=sample_count,
            encoding=encoding,
            full_scale_peak_v=full_scale_peak_v,
        )
        capture_fit = _fit_fundamental(
            capture_samples,
            frequency_hz=frequency,
            sample_rate_hz=sample_rate_hz,
        )

        aggressor_index = aggressor - 1
        baseline_aggressor = baseline_fit["coefficients"][aggressor_index, 1:3]
        capture_aggressor = capture_fit["coefficients"][aggressor_index, 1:3]
        aggressor_delta = capture_aggressor - baseline_aggressor
        aggressor_rms = _phasor_rms(float(aggressor_delta[0]), float(aggressor_delta[1]))
        aggressor_floor = _pair_detection_floor_rms_v(
            baseline_fit,
            capture_fit,
            aggressor_index,
        )
        if aggressor_rms <= aggressor_floor:
            raise ValueError(
                f"{run_field} aggressor channel {aggressor} stimulus is not resolved above its "
                "baseline-derived detection floor"
            )

        victims: list[dict[str, Any]] = []
        for victim_channel in CHANNELS:
            if victim_channel == aggressor:
                continue
            victim_index = victim_channel - 1
            delta = (
                capture_fit["coefficients"][victim_index, 1:3]
                - baseline_fit["coefficients"][victim_index, 1:3]
            )
            victim_rms = _phasor_rms(float(delta[0]), float(delta[1]))
            noise_floor = _pair_detection_floor_rms_v(
                baseline_fit,
                capture_fit,
                victim_index,
            )
            if victim_rms <= noise_floor:
                victims.append({
                    "channel": victim_channel,
                    "noise_floor_rms_v": noise_floor,
                    "fundamental_rms_v": None,
                    "upper_bound_rms_v": noise_floor,
                })
            else:
                phase = _relative_phase_deg(
                    float(delta[0]),
                    float(delta[1]),
                    float(aggressor_delta[0]),
                    float(aggressor_delta[1]),
                )
                victims.append({
                    "channel": victim_channel,
                    "noise_floor_rms_v": noise_floor,
                    "fundamental_rms_v": victim_rms,
                    "upper_bound_rms_v": None,
                    "phase_deg": phase,
                })

        cycles = sample_count * frequency / sample_rate_hz
        normalized_runs.append({
            "frequency_hz": frequency,
            "aggressor_channel": aggressor,
            "aggressor_fundamental_rms_v": aggressor_rms,
            "baseline_capture_path": raw_run["baseline_capture_path"],
            "baseline_capture_sha256": raw_run["baseline_capture_sha256"],
            "baseline_capture_sample_count": baseline_count,
            "baseline_analysis_window_cycles": cycles,
            "sample_count": sample_count,
            "analysis_window_cycles": cycles,
            "capture_path": raw_run["capture_path"],
            "capture_sha256": raw_run["capture_sha256"],
            "victims": victims,
        })
        capture_quality.append({
            "frequency_hz": frequency,
            "aggressor_channel": aggressor,
            "sample_count": sample_count,
            "capture_sample_rate_hz": sample_rate_hz,
            "cycles_in_analysis_window": cycles,
            "baseline_capture": {
                "path": raw_run["baseline_capture_path"],
                "sha256": raw_run["baseline_capture_sha256"],
                "native_source_path": raw_run["native_baseline_capture_path"],
                "native_source_sha256": raw_run["native_baseline_capture_sha256"],
                "residual_rms_v_by_channel": {
                    str(channel): float(value)
                    for channel, value in zip(CHANNELS, baseline_fit["residual_rms_v"], strict=True)
                },
            },
            "aggressor_capture": {
                "path": raw_run["capture_path"],
                "sha256": raw_run["capture_sha256"],
                "native_source_path": raw_run["native_capture_path"],
                "native_source_sha256": raw_run["native_capture_sha256"],
                "residual_rms_v_by_channel": {
                    str(channel): float(value)
                    for channel, value in zip(CHANNELS, capture_fit["residual_rms_v"], strict=True)
                },
            },
            "aggressor_fundamental_rms_v_from_samples": aggressor_rms,
            "aggressor_detection_floor_rms_v": aggressor_floor,
        })

    normalized_document = {
        "schema_version": "1.0",
        "evidence_class": top["evidence_class"],
        "device": top["device"],
        "provenance": top["provenance"],
        "configuration": {
            key: value
            for key, value in config.items()
            if key not in {
                "raw_capture_format", "capture_encoding",
                "capture_sample_rate_hz", "capture_sample_rate_reference",
                "native_capture_format", "normalization_tool",
                "normalization_tool_version", "normalization_description",
            }
        },
        "frequency_runs": normalized_runs,
    }
    report = validate_and_analyze(normalized_document, capture_root)
    report["input_schema_version"] = RAW_SCHEMA_VERSION
    report["raw_capture_analysis"] = {
        "status": "calculated_from_raw_samples",
        "capture_format": RAW_CAPTURE_FORMAT,
        "capture_encoding": encoding,
        "capture_sample_rate_hz": sample_rate_hz,
        "capture_sample_rate_reference": config["capture_sample_rate_reference"],
        "native_capture_format": config["native_capture_format"],
        "normalization_tool": config["normalization_tool"],
        "normalization_tool_version": config["normalization_tool_version"],
        "normalization_description": config["normalization_description"],
        "amplitude_method": "Per-channel DC+sine+cosine least-squares fit; subtract matched no-aggressor baseline phasor; convert peak quadrature magnitude to RMS.",
        "detection_floor_method": "Three-sigma radial bound from the quadrature coefficient standard errors of independent baseline and aggressor fits. This is a measurement detection floor, not a system crosstalk acceptance threshold.",
        "capture_quality": capture_quality,
        "limitations": [
            "The CSV is a project-normalized interchange format, not a claim about the native TI ADS9324EVM export layout.",
            "The supplied capture sample rate and encoding must match the raw data export and be independently checked against the acquisition setup.",
            "The three-sigma floor assumes the residual model is representative of local measurement noise; deterministic interference, nonstationary noise and fixture coupling still require review.",
            "The analyzer computes a coherent same-frequency component only. It does not de-embed the source fixture or distinguish silicon, package, board and interconnect coupling.",
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Version 2.0 raw-capture measurement JSON")
    parser.add_argument("--capture-root", type=Path, required=True, help="Root directory containing hashed CSV captures")
    parser.add_argument("--report", type=Path, required=True, help="Output JSON report")
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        report = validate_and_analyze_raw(document, args.capture_root)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"ADS9324 AC crosstalk raw evidence rejected: {exc}") from exc
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        f"Calculated {report['directed_pair_measurement_count']} directed channel pairs "
        f"at {report['frequency_count']} frequencies from raw samples; "
        "no acceptance threshold evaluated."
    )


if __name__ == "__main__":
    main()
