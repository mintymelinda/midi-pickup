"""Validate and analyze measured ADS9324 AC channel-crosstalk evidence.

The analyzer accepts traceable measurements only. Synthetic scenarios remain
software sensitivity examples and are not valid evidence inputs. No acceptance
threshold is defined by this module.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

CHANNELS = tuple(range(1, 10))
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _object(value: Any, field: str, keys: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    actual = set(value)
    if actual != keys:
        missing = sorted(keys - actual)
        extra = sorted(actual - keys)
        raise ValueError(f"{field} keys mismatch; missing={missing}, extra={extra}")
    return value


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _number(value: Any, field: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    result = float(value)
    if positive and result <= 0.0:
        raise ValueError(f"{field} must be greater than zero")
    return result


def _integer(value: Any, field: str, *, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{field} must be an integer >= {minimum}")
    return value


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")
    return value


def _verify_hashed_file(root: Path, relative_name: Any, expected_digest: Any, field: str) -> None:
    name = _text(relative_name, f"{field}.path")
    posix = PurePosixPath(name)
    if posix.is_absolute() or ".." in posix.parts or not posix.parts:
        raise ValueError(f"{field}.path must remain inside the capture root")
    digest = _sha256(expected_digest, f"{field}.sha256")
    root_resolved = root.resolve()
    path = root_resolved.joinpath(*posix.parts).resolve()
    if not path.is_relative_to(root_resolved) or not path.is_file():
        raise ValueError(f"{field}.path does not resolve to a file inside capture root")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != digest:
        raise ValueError(f"{field}.sha256 does not match the referenced file")


def validate_and_analyze(document: Any, capture_root: Path) -> dict[str, Any]:
    top = _object(
        document,
        "document",
        {"schema_version", "evidence_class", "device", "provenance", "configuration", "frequency_runs"},
    )
    if top["schema_version"] != "1.0":
        raise ValueError("schema_version must be '1.0'")
    if top["evidence_class"] != "measured":
        raise ValueError("only measured evidence is accepted; synthetic scenarios are not evidence")

    device = _object(
        top["device"], "device",
        {"manufacturer", "part_number", "datasheet_revision", "device_identifier"},
    )
    if device["manufacturer"] != "Texas Instruments" or device["part_number"] != "ADS9324":
        raise ValueError("device must identify the Texas Instruments ADS9324")
    if device["datasheet_revision"] != "SBASB22":
        raise ValueError("datasheet_revision must identify the reviewed SBASB22 baseline")
    _text(device["device_identifier"], "device.device_identifier")

    provenance = _object(
        top["provenance"], "provenance",
        {"measurement_id", "captured_utc", "setup_description", "signal_source", "measurement_instrument", "calibration_reference"},
    )
    for key in ("measurement_id", "setup_description", "signal_source", "measurement_instrument", "calibration_reference"):
        _text(provenance[key], f"provenance.{key}")
    captured = _text(provenance["captured_utc"], "provenance.captured_utc")
    try:
        captured_dt = datetime.fromisoformat(captured.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("provenance.captured_utc must be an ISO-8601 timestamp") from exc
    if captured_dt.tzinfo is None:
        raise ValueError("provenance.captured_utc must include a timezone")

    config_keys = {
        "measurement_boundary", "input_mode", "input_range_peak_v", "bandwidth_mode",
        "convst_rate_hz", "oversampling_ratio", "temperature_c", "avdd_5v_v",
        "avdd_1v8_v", "iovdd_v", "reference_v", "source_network_reference",
        "source_network_path", "source_network_sha256", "active_channels", "adc_calibration",
    }
    config = _object(top["configuration"], "configuration", config_keys)
    if config["measurement_boundary"] not in {"adc_input_pins", "hall_sensor_outputs"}:
        raise ValueError("configuration.measurement_boundary is unsupported")
    if config["input_mode"] not in {"single_ended", "differential"}:
        raise ValueError("configuration.input_mode is unsupported")
    if config["input_range_peak_v"] not in {2.5, 5.0, 6.25, 10.0, 12.5}:
        raise ValueError("configuration.input_range_peak_v is not an ADS9324 range")
    if config["bandwidth_mode"] not in {"low", "wide"}:
        raise ValueError("configuration.bandwidth_mode must be low or wide")
    _number(config["convst_rate_hz"], "configuration.convst_rate_hz", positive=True)
    _integer(config["oversampling_ratio"], "configuration.oversampling_ratio")
    _number(config["temperature_c"], "configuration.temperature_c")
    for key, low, high in (
        ("avdd_5v_v", 4.75, 5.25),
        ("avdd_1v8_v", 1.7, 1.9),
        ("iovdd_v", 1.7, 3.6),
    ):
        value = _number(config[key], f"configuration.{key}", positive=True)
        if not low <= value <= high:
            raise ValueError(f"configuration.{key} is outside the ADS9324 recommended operating range")
    _number(config["reference_v"], "configuration.reference_v", positive=True)
    _text(config["source_network_reference"], "configuration.source_network_reference")
    _verify_hashed_file(
        capture_root,
        config["source_network_path"],
        config["source_network_sha256"],
        "configuration.source_network",
    )
    if config["active_channels"] != list(CHANNELS):
        raise ValueError("configuration.active_channels must be the ordered AIN1-AIN9 mapping")
    calibration = _object(
        config["adc_calibration"], "configuration.adc_calibration",
        {"adc_cal_performed", "system_offset_enabled", "system_gain_enabled", "system_phase_enabled"},
    )
    if any(not isinstance(value, bool) for value in calibration.values()):
        raise ValueError("all ADC calibration settings must be explicit booleans")

    runs = top["frequency_runs"]
    if not isinstance(runs, list) or len(runs) < len(CHANNELS):
        raise ValueError("frequency_runs must include at least one complete nine-aggressor frequency set")

    seen: set[tuple[float, int]] = set()
    frequency_to_aggressors: dict[float, set[int]] = {}
    baseline_capture_by_frequency: dict[float, tuple[str, str]] = {}
    results: list[dict[str, Any]] = []
    required_run_keys = {
        "frequency_hz", "aggressor_channel", "aggressor_fundamental_rms_v",
        "baseline_capture_path", "baseline_capture_sha256", "baseline_capture_sample_count", "baseline_analysis_window_cycles", "sample_count", "analysis_window_cycles", "capture_path", "capture_sha256", "victims",
    }
    required_victim_keys = {"channel", "noise_floor_rms_v", "fundamental_rms_v", "upper_bound_rms_v"}
    optional_victim_keys = {"phase_deg"}

    for index, raw_run in enumerate(runs):
        run_field = f"frequency_runs[{index}]"
        if not isinstance(raw_run, dict):
            raise ValueError(f"{run_field} must be an object")
        actual_keys = set(raw_run)
        if not required_run_keys <= actual_keys or actual_keys - required_run_keys:
            raise ValueError(f"{run_field} has missing or unsupported keys")
        frequency = _number(raw_run["frequency_hz"], f"{run_field}.frequency_hz", positive=True)
        aggressor = _integer(raw_run["aggressor_channel"], f"{run_field}.aggressor_channel")
        if aggressor not in CHANNELS:
            raise ValueError(f"{run_field}.aggressor_channel must be 1..9")
        pair_key = (frequency, aggressor)
        if pair_key in seen:
            raise ValueError(f"duplicate frequency/aggressor run: {pair_key}")
        seen.add(pair_key)
        frequency_to_aggressors.setdefault(frequency, set()).add(aggressor)

        aggressor_rms = _number(
            raw_run["aggressor_fundamental_rms_v"],
            f"{run_field}.aggressor_fundamental_rms_v",
            positive=True,
        )
        sample_count = _integer(raw_run["sample_count"], f"{run_field}.sample_count")
        analysis_cycles = _number(raw_run["analysis_window_cycles"], f"{run_field}.analysis_window_cycles", positive=True)
        baseline_sample_count = _integer(raw_run["baseline_capture_sample_count"], f"{run_field}.baseline_capture_sample_count")
        baseline_analysis_cycles = _number(raw_run["baseline_analysis_window_cycles"], f"{run_field}.baseline_analysis_window_cycles", positive=True)
        if baseline_sample_count != sample_count or baseline_analysis_cycles != analysis_cycles:
            raise ValueError(f"{run_field} baseline and aggressor captures must use the same sample count and analysis window")
        baseline_path = _text(raw_run["baseline_capture_path"], f"{run_field}.baseline_capture_path")
        baseline_digest = _sha256(raw_run["baseline_capture_sha256"], f"{run_field}.baseline_capture_sha256")
        baseline_identity = (baseline_path, baseline_digest)
        previous_baseline = baseline_capture_by_frequency.setdefault(frequency, baseline_identity)
        if previous_baseline != baseline_identity:
            raise ValueError(f"frequency {frequency} Hz must use one consistent matched no-aggressor baseline capture")
        _verify_hashed_file(
            capture_root,
            baseline_path,
            baseline_digest,
            f"{run_field}.baseline_capture",
        )
        _verify_hashed_file(
            capture_root,
            raw_run["capture_path"],
            raw_run["capture_sha256"],
            run_field,
        )

        victims = raw_run["victims"]
        if not isinstance(victims, list) or len(victims) != len(CHANNELS) - 1:
            raise ValueError(f"{run_field}.victims must contain exactly eight victim channels")
        victim_channels: set[int] = set()
        for victim_index, raw_victim in enumerate(victims):
            victim_field = f"{run_field}.victims[{victim_index}]"
            if not isinstance(raw_victim, dict):
                raise ValueError(f"{victim_field} must be an object")
            victim_keys = set(raw_victim)
            if not required_victim_keys <= victim_keys or victim_keys - required_victim_keys - optional_victim_keys:
                raise ValueError(f"{victim_field} has missing or unsupported keys")
            channel = _integer(raw_victim["channel"], f"{victim_field}.channel")
            if channel not in CHANNELS or channel == aggressor or channel in victim_channels:
                raise ValueError(f"{victim_field}.channel must be a unique non-aggressor channel in 1..9")
            victim_channels.add(channel)

            floor = _number(raw_victim["noise_floor_rms_v"], f"{victim_field}.noise_floor_rms_v", positive=True)
            measured = raw_victim["fundamental_rms_v"]
            upper_bound = raw_victim["upper_bound_rms_v"]
            if (measured is None) == (upper_bound is None):
                raise ValueError(f"{victim_field} must provide either fundamental_rms_v or upper_bound_rms_v, not both")
            if measured is not None:
                victim_rms = _number(measured, f"{victim_field}.fundamental_rms_v", positive=True)
                if victim_rms <= floor:
                    raise ValueError(f"{victim_field}.fundamental_rms_v must exceed its noise floor; use an upper bound otherwise")
                kind = "measured_point"
            else:
                victim_rms = _number(upper_bound, f"{victim_field}.upper_bound_rms_v", positive=True)
                if victim_rms < floor:
                    raise ValueError(f"{victim_field}.upper_bound_rms_v cannot be below its noise floor")
                kind = "upper_bound"
            phase = raw_victim.get("phase_deg")
            if phase is not None:
                phase = _number(phase, f"{victim_field}.phase_deg")
            if kind == "upper_bound" and phase is not None:
                raise ValueError(f"{victim_field}.phase_deg must be null/absent for a below-floor upper bound")

            level_db = 20.0 * math.log10(victim_rms / aggressor_rms)
            results.append({
                "frequency_hz": frequency,
                "aggressor_channel": aggressor,
                "victim_channel": channel,
                "relative_level_db": level_db,
                "result_kind": kind,
                "victim_level_rms_v_or_upper_bound": victim_rms,
                "aggressor_level_rms_v": aggressor_rms,
                "noise_floor_rms_v": floor,
                "phase_deg": phase,
                "capture_sha256": raw_run["capture_sha256"],
            })

        if victim_channels != set(CHANNELS) - {aggressor}:
            raise ValueError(f"{run_field}.victims must cover all eight non-aggressor channels")

    for frequency, aggressors in frequency_to_aggressors.items():
        if aggressors != set(CHANNELS):
            raise ValueError(f"frequency {frequency} Hz is missing one or more aggressor channels")
    frequency_grid = sorted(frequency_to_aggressors)
    counts = {frequency: sum(1 for row in results if row["frequency_hz"] == frequency) for frequency in frequency_grid}
    if any(count != 72 for count in counts.values()):
        raise ValueError("each frequency must contain all 72 directed channel-pair measurements")

    results.sort(key=lambda row: (row["frequency_hz"], row["aggressor_channel"], row["victim_channel"]))
    worst_by_frequency = []
    for frequency in frequency_grid:
        candidates = [row for row in results if row["frequency_hz"] == frequency]
        worst = max(candidates, key=lambda row: row["relative_level_db"])
        worst_by_frequency.append({
            "frequency_hz": frequency,
            "largest_reported_level_db": worst["relative_level_db"],
            "result_kind": worst["result_kind"],
            "aggressor_channel": worst["aggressor_channel"],
            "victim_channel": worst["victim_channel"],
        })
    overall = max(results, key=lambda row: row["relative_level_db"])
    return {
        "status": "measurement_records_validated",
        "interpretation": "Traceability, complete directed pair coverage, capture hashes and reported amplitude/noise-floor relationships passed validation. This is not a circuit acceptance result.",
        "evidence_class": "measured",
        "device": device,
        "provenance": provenance,
        "configuration": config,
        "frequency_count": len(frequency_grid),
        "frequency_grid_hz": frequency_grid,
        "directed_pair_measurement_count": len(results),
        "results": results,
        "largest_reported_level": {
            "relative_level_db": overall["relative_level_db"],
            "result_kind": overall["result_kind"],
            "frequency_hz": overall["frequency_hz"],
            "aggressor_channel": overall["aggressor_channel"],
            "victim_channel": overall["victim_channel"],
        },
        "largest_reported_level_by_frequency": worst_by_frequency,
        "numeric_acceptance_threshold_db": None,
        "acceptance_status": "not_evaluated_no_reviewed_ac_crosstalk_threshold",
        "limitations": [
            "The analyzer does not establish measurement-instrument accuracy or independently review the test fixture.",
            "Raw capture SHA-256 values establish file identity, not that the captures are physically authentic or correctly acquired.",
            "The measurement boundary and analog source network determine which ADC, AFE and interconnect effects are included.",
            "Below-floor results are reported as upper bounds and are never converted to zero.",
            "No AC crosstalk acceptance threshold is defined by this report.",
            "The ADS9324 datasheet's -100 dB isolation-crosstalk specification is at DC and is not used as an AC limit.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Measured evidence JSON")
    parser.add_argument("--capture-root", type=Path, required=True, help="Root directory for raw capture files")
    parser.add_argument("--report", type=Path, required=True, help="Output JSON report")
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        report = validate_and_analyze(document, args.capture_root)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"ADS9324 AC crosstalk evidence rejected: {exc}") from exc
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        "Validated "
        f"{report['directed_pair_measurement_count']} directed channel-pair records "
        f"at {report['frequency_count']} frequencies; no acceptance threshold evaluated."
    )


if __name__ == "__main__":
    main()
