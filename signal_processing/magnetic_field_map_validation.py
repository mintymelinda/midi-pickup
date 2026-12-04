"""Audit sampled full-field data against the 9x7 first-order magnetic model.

This finite-point audit deliberately does not certify a continuous-domain error
bound and never promotes response_model.validation_status in the source dataset.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

from magnetic_field_map_contract import validate_field_map

SCHEMA_VERSION = "1.0"
SAMPLING_PLAN_VERSION = "baseline-single-pairwise-endpoints-v1"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_EVIDENCE_CLASSES = {"fea", "measured"}


def _canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def canonical_json_sha256(value: Any) -> str:
    """Hash canonical JSON so a validation result binds to exact model content."""
    return hashlib.sha256(_canonical_json_bytes(value)).hexdigest()


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _validate_validation_provenance(document: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["provenance: required object"]
    allowed = {
        "source_type", "producer_name", "producer_version", "created_utc",
        "source_reference", "source_sha256", "configuration_sha256",
        "solver_name", "solver_version", "model_sha256", "mesh_sha256",
        "convergence_reference", "instrument_name", "instrument_model",
        "calibration_reference", "measurement_method",
    }
    unexpected = sorted(set(document) - allowed)
    if unexpected:
        errors.append("provenance: unexpected fields " + ", ".join(unexpected))
    for key in ("producer_name", "producer_version", "source_reference"):
        if not isinstance(document.get(key), str) or not document[key].strip():
            errors.append(f"provenance.{key}: required non-empty value")
    timestamp = document.get("created_utc")
    if not isinstance(timestamp, str) or not timestamp.endswith("Z"):
        errors.append("provenance.created_utc: expected RFC 3339 UTC timestamp ending in Z")
    else:
        try:
            datetime.fromisoformat(timestamp[:-1] + "+00:00")
        except ValueError:
            errors.append("provenance.created_utc: invalid RFC 3339 UTC timestamp")
    for key in ("source_sha256", "configuration_sha256"):
        value = document.get(key)
        if not isinstance(value, str) or SHA256_PATTERN.fullmatch(value) is None:
            errors.append(f"provenance.{key}: expected lowercase 64-character SHA-256")
    source_type = document.get("source_type")
    if source_type not in _EVIDENCE_CLASSES:
        errors.append("provenance.source_type: must be 'fea' or 'measured'")
    if source_type == "fea":
        for key in ("solver_name", "solver_version", "convergence_reference"):
            if not isinstance(document.get(key), str) or not document[key].strip():
                errors.append(f"provenance.{key}: required for FEA validation samples")
        for key in ("model_sha256", "mesh_sha256"):
            value = document.get(key)
            if not isinstance(value, str) or SHA256_PATTERN.fullmatch(value) is None:
                errors.append(f"provenance.{key}: required as lowercase SHA-256 for FEA validation samples")
    elif source_type == "measured":
        for key in ("instrument_name", "instrument_model", "calibration_reference", "measurement_method"):
            if not isinstance(document.get(key), str) or not document[key].strip():
                errors.append(f"provenance.{key}: required for measured validation samples")
    return errors


def generate_sampling_plan(field_map: dict[str, Any]) -> list[dict[str, Any]]:
    """Return a deterministic 99-point baseline + single/pairwise endpoint plan.

    The plan contains the zero state, both endpoints for each string (14), and
    all four endpoint combinations for each of the 21 string pairs (84).
    """
    strings = field_map.get("strings")
    if not isinstance(strings, list) or len(strings) != 7:
        raise ValueError("Field map must contain exactly seven string displacement domains")

    plan: list[dict[str, Any]] = [
        {
            "sample_id": "baseline",
            "kind": "baseline",
            "string_indices": [],
            "endpoint_sides": [],
            "displacements_m": [0.0] * 7,
        }
    ]
    sides = ("min", "max")
    for string_index, string in enumerate(strings):
        limits = string["validated_displacement_range_m"]
        for side_index, side in enumerate(sides):
            displacements = [0.0] * 7
            displacements[string_index] = float(limits[side_index])
            plan.append({
                "sample_id": f"single_s{string_index + 1}_{side}",
                "kind": "single_string_endpoint",
                "string_indices": [string_index],
                "endpoint_sides": [side],
                "displacements_m": displacements,
            })

    for first in range(7):
        first_limits = field_map["strings"][first]["validated_displacement_range_m"]
        for second in range(first + 1, 7):
            second_limits = field_map["strings"][second]["validated_displacement_range_m"]
            for first_side_index, first_side in enumerate(sides):
                for second_side_index, second_side in enumerate(sides):
                    displacements = [0.0] * 7
                    displacements[first] = float(first_limits[first_side_index])
                    displacements[second] = float(second_limits[second_side_index])
                    plan.append({
                        "sample_id": f"pair_s{first + 1}_{first_side}_s{second + 1}_{second_side}",
                        "kind": "pairwise_endpoint",
                        "string_indices": [first, second],
                        "endpoint_sides": [first_side, second_side],
                        "displacements_m": displacements,
                    })
    if len(plan) != 99:
        raise AssertionError(f"Internal sampling-plan error: expected 99 points, got {len(plan)}")
    return plan


def build_sampling_plan_document(field_map: dict[str, Any]) -> dict[str, Any]:
    """Create a machine-readable plan scaffold for an engineer to populate."""
    model_errors = validate_field_map(field_map)
    if model_errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(model_errors))
    plan = generate_sampling_plan(field_map)
    return {
        "dataset_id": field_map["dataset_id"],
        "field_map_document_sha256": canonical_json_sha256(field_map),
        "sampling_plan_version": SAMPLING_PLAN_VERSION,
        "sampling_plan_sha256": canonical_json_sha256(plan),
        "samples": [
            {
                "sample_id": row["sample_id"],
                "displacements_m": row["displacements_m"],
            }
            for row in plan
        ],
        "instructions": (
            "Populate sensor_field_vector_t with exactly nine 3D full-field vectors "
            "for each planned state, then add schema_version, evidence_class and "
            "traceable provenance to create the validation-sample document."
        ),
    }


def _close_number(actual: float, expected: float) -> bool:
    tolerance = 1e-15 * max(1.0, abs(actual), abs(expected))
    return abs(actual - expected) <= tolerance


def validate_validation_samples(
    field_map: dict[str, Any], validation: Any
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Validate exact sample-plan coverage and return indexed sample records."""
    model_errors = validate_field_map(field_map)
    if model_errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(model_errors))
    if not isinstance(validation, dict):
        raise ValueError("Validation-sample input must be a JSON object")

    required = {
        "schema_version",
        "dataset_id",
        "field_map_document_sha256",
        "sampling_plan_version",
        "sampling_plan_sha256",
        "evidence_class",
        "provenance",
        "samples",
    }
    missing = sorted(required - set(validation))
    extra = sorted(set(validation) - required)
    if missing or extra:
        details = []
        if missing:
            details.append("missing " + ", ".join(missing))
        if extra:
            details.append("unexpected " + ", ".join(extra))
        raise ValueError("Validation-sample document keys invalid: " + "; ".join(details))

    if validation.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {SCHEMA_VERSION!r}")
    if validation.get("dataset_id") != field_map.get("dataset_id"):
        raise ValueError("dataset_id does not match the field-map dataset")
    expected_model_sha = canonical_json_sha256(field_map)
    if validation.get("field_map_document_sha256") != expected_model_sha:
        raise ValueError("field_map_document_sha256 does not match canonical field-map JSON")
    if validation.get("sampling_plan_version") != SAMPLING_PLAN_VERSION:
        raise ValueError(f"sampling_plan_version must be {SAMPLING_PLAN_VERSION!r}")
    plan = generate_sampling_plan(field_map)
    expected_plan_sha = canonical_json_sha256(plan)
    if validation.get("sampling_plan_sha256") != expected_plan_sha:
        raise ValueError("sampling_plan_sha256 does not match the generated endpoint plan")

    evidence_class = validation.get("evidence_class")
    if evidence_class not in _EVIDENCE_CLASSES:
        raise ValueError("evidence_class must be 'fea' or 'measured'")
    provenance = validation.get("provenance")
    provenance_errors = _validate_validation_provenance(provenance)
    if provenance_errors:
        raise ValueError("Invalid validation provenance:\n- " + "\n- ".join(provenance_errors))
    if provenance.get("source_type") != evidence_class:
        raise ValueError("provenance.source_type must match validation evidence_class")

    records = validation.get("samples")
    if not isinstance(records, list) or len(records) != len(plan):
        raise ValueError(f"samples must contain exactly {len(plan)} planned records")

    indexed: dict[str, dict[str, Any]] = {}
    for index, (record, expected) in enumerate(zip(records, plan)):
        if not isinstance(record, dict):
            raise ValueError(f"samples[{index}] must be an object")
        if set(record) != {"sample_id", "displacements_m", "sensor_field_vector_t"}:
            raise ValueError(f"samples[{index}] must contain only sample_id, displacements_m and sensor_field_vector_t")
        sample_id = record.get("sample_id")
        if sample_id != expected["sample_id"]:
            raise ValueError(
                f"samples[{index}].sample_id must be {expected['sample_id']!r} in deterministic plan order"
            )
        if sample_id in indexed:
            raise ValueError(f"duplicate sample_id {sample_id!r}")
        displacements = record.get("displacements_m")
        if not isinstance(displacements, list) or len(displacements) != 7:
            raise ValueError(f"samples[{index}].displacements_m must contain seven values")
        for component_index, (actual, target) in enumerate(zip(displacements, expected["displacements_m"])):
            if not _is_finite_number(actual) or not _close_number(float(actual), float(target)):
                raise ValueError(
                    f"samples[{index}].displacements_m[{component_index}] does not match its planned endpoint"
                )
        field_vectors = record.get("sensor_field_vector_t")
        if not isinstance(field_vectors, list) or len(field_vectors) != 9:
            raise ValueError(f"samples[{index}].sensor_field_vector_t must contain nine sensor vectors")
        for sensor_index, vector in enumerate(field_vectors):
            if not isinstance(vector, list) or len(vector) != 3:
                raise ValueError(
                    f"samples[{index}].sensor_field_vector_t[{sensor_index}] must be a three-vector"
                )
            if not all(_is_finite_number(value) for value in vector):
                raise ValueError(
                    f"samples[{index}].sensor_field_vector_t[{sensor_index}] components must be finite numbers"
                )
        indexed[sample_id] = {
            "sample_id": sample_id,
            "kind": expected["kind"],
            "string_indices": expected["string_indices"],
            "endpoint_sides": expected["endpoint_sides"],
            "displacements_m": [float(value) for value in displacements],
            "sensor_field_vector_t": [
                [float(value) for value in vector] for vector in field_vectors
            ],
        }
    return plan, indexed


def _norm(vector: list[float]) -> float:
    return math.sqrt(sum(component * component for component in vector))


def _vector_subtract(first: list[float], second: list[float]) -> list[float]:
    return [first[index] - second[index] for index in range(3)]


def _per_sensor_summary(
    channel_ids: list[str],
    residuals_by_sensor: list[list[tuple[float, str]]],
    dynamic_scales: list[float],
) -> list[dict[str, Any]]:
    result = []
    for index, channel_id in enumerate(channel_ids):
        worst_residual, worst_sample = max(residuals_by_sensor[index], default=(0.0, ""))
        scale = dynamic_scales[index]
        fraction = (worst_residual / scale) if scale > 0.0 else (0.0 if worst_residual == 0.0 else None)
        result.append({
            "channel_id": channel_id,
            "max_residual_t": worst_residual,
            "worst_sample_id": worst_sample,
            "peak_observed_dynamic_field_t": scale,
            "max_residual_fraction_of_peak_dynamic": fraction,
            "normalized_residual_status": (
                "defined" if scale > 0.0 else
                "zero_residual_zero_signal" if worst_residual == 0.0 else
                "undefined_zero_signal_with_nonzero_residual"
            ),
        })
    return result


def build_linearity_audit(
    field_map: dict[str, Any], validation: dict[str, Any]
) -> dict[str, Any]:
    """Compute finite-point linearization and pairwise-additivity residual reports."""
    plan, samples = validate_validation_samples(field_map, validation)
    channels = field_map["sensor_channels"]
    static_vectors = field_map["static_field_vector_t"]
    gradients = field_map["dB_vector_d_displacement_t_per_m"]
    baseline = samples["baseline"]["sensor_field_vector_t"]

    dynamic_scales: list[float] = []
    for sensor_index in range(9):
        dynamic_scales.append(max(
            _norm(_vector_subtract(sample["sensor_field_vector_t"][sensor_index], baseline[sensor_index]))
            for sample in samples.values()
        ))

    linear_residuals: list[list[tuple[float, str]]] = [[] for _ in range(9)]
    linear_worst: tuple[float, str, str] = (0.0, "", "")
    for plan_row in plan:
        sample_id = plan_row["sample_id"]
        sample = samples[sample_id]
        displacements = sample["displacements_m"]
        for sensor_index in range(9):
            predicted = [
                float(static_vectors[sensor_index][axis_index])
                + sum(
                    float(gradients[sensor_index][string_index][axis_index])
                    * displacements[string_index]
                    for string_index in range(7)
                )
                for axis_index in range(3)
            ]
            residual = _norm(_vector_subtract(sample["sensor_field_vector_t"][sensor_index], predicted))
            linear_residuals[sensor_index].append((residual, sample_id))
            if residual > linear_worst[0]:
                linear_worst = (residual, sample_id, channels[sensor_index]["channel_id"])

    pair_residuals: list[list[tuple[float, str]]] = [[] for _ in range(9)]
    pair_worst: tuple[float, str, str] = (0.0, "", "")
    pair_sample_count = 0
    for plan_row in plan:
        if plan_row["kind"] != "pairwise_endpoint":
            continue
        pair_sample_count += 1
        sample_id = plan_row["sample_id"]
        first_index, second_index = plan_row["string_indices"]
        first_side, second_side = plan_row["endpoint_sides"]
        first_only_id = f"single_s{first_index + 1}_{first_side}"
        second_only_id = f"single_s{second_index + 1}_{second_side}"
        combined = samples[sample_id]["sensor_field_vector_t"]
        first_only = samples[first_only_id]["sensor_field_vector_t"]
        second_only = samples[second_only_id]["sensor_field_vector_t"]
        for sensor_index in range(9):
            additive_prediction = [
                first_only[sensor_index][axis_index]
                + second_only[sensor_index][axis_index]
                - baseline[sensor_index][axis_index]
                for axis_index in range(3)
            ]
            residual = _norm(_vector_subtract(combined[sensor_index], additive_prediction))
            pair_residuals[sensor_index].append((residual, sample_id))
            if residual > pair_worst[0]:
                pair_worst = (residual, sample_id, channels[sensor_index]["channel_id"])

    linear_sensor_summary = _per_sensor_summary(
        [channel["channel_id"] for channel in channels], linear_residuals, dynamic_scales
    )
    pair_sensor_summary = _per_sensor_summary(
        [channel["channel_id"] for channel in channels], pair_residuals, dynamic_scales
    )
    return {
        "status": "completed_no_acceptance_thresholds",
        "dataset_id": field_map["dataset_id"],
        "field_map_document_sha256": canonical_json_sha256(field_map),
        "validation_evidence_class": validation["evidence_class"],
        "validation_source_reference": validation["provenance"]["source_reference"],
        "validation_provenance": validation["provenance"],
        "validation_document_sha256": canonical_json_sha256(validation),
        "source_response_model_validation_status": field_map["response_model"]["validation_status"],
        "sampling_plan": {
            "version": SAMPLING_PLAN_VERSION,
            "sha256": canonical_json_sha256(plan),
            "sample_point_count": len(plan),
            "baseline_count": 1,
            "single_string_endpoint_count": 14,
            "pairwise_endpoint_count": pair_sample_count,
            "description": (
                "Zero baseline, both displacement endpoints for each of seven strings, "
                "and all four endpoint combinations for each of the 21 string pairs."
            ),
        },
        "linearization_residuals": {
            "sample_point_count": len(plan),
            "sensor_sample_comparison_count": len(plan) * 9,
            "max_residual_vector_norm_t": linear_worst[0],
            "worst_sample_id": linear_worst[1] if linear_worst[1] else None,
            "worst_channel_id": linear_worst[2] if linear_worst[2] else None,
            "per_sensor": linear_sensor_summary,
        },
        "pairwise_additivity_residuals": {
            "sample_point_count": pair_sample_count,
            "sensor_sample_comparison_count": pair_sample_count * 9,
            "max_residual_vector_norm_t": pair_worst[0],
            "worst_sample_id": pair_worst[1] if pair_worst[1] else None,
            "worst_channel_id": pair_worst[2] if pair_worst[2] else None,
            "per_sensor": pair_sensor_summary,
        },
        "acceptance": {
            "thresholds_configured": False,
            "interpretation": (
                "Residuals are reported for engineering review only; no numeric acceptance "
                "threshold has been supplied or inferred."
            ),
        },
        "continuous_domain_certificate": {
            "status": "not_established",
            "contract_promotion_allowed": False,
            "reason": (
                "A finite baseline/endpoint sample set cannot certify the response over the "
                "continuous seven-dimensional displacement domain or cover higher-order "
                "multi-string interactions."
            ),
            "required_next_evidence": [
                "A reviewed continuous-domain bound or a conservative validated enclosure of the nonlinear residual.",
                "A traceable source reference and method showing how the bound covers the full declared displacement domain.",
                "A separately reviewed acceptance threshold tied to the minimum-string signal and noise budget.",
            ],
        },
        "limitations": [
            "This is a finite-point residual audit, not a continuous-domain proof.",
            "The endpoint plan includes one-string and pairwise interaction checks, but does not exhaust all seven-string chord states.",
            "No result from this tool automatically changes response_model.validation_status or validation_error_fraction in the source dataset.",
            "Synthetic unit-test fixtures are software tests only and are not physical evidence.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field-map", type=Path, required=True, help="Reviewed field-map contract JSON")
    parser.add_argument("--validation-samples", type=Path, help="Independent full-field validation samples JSON")
    parser.add_argument("--report", type=Path, help="Output finite-point residual audit JSON")
    parser.add_argument("--plan-output", type=Path, help="Write the deterministic sample-plan scaffold and exit")
    args = parser.parse_args()
    field_map = json.loads(args.field_map.read_text(encoding="utf-8"))
    if args.plan_output is not None:
        plan_document = build_sampling_plan_document(field_map)
        args.plan_output.parent.mkdir(parents=True, exist_ok=True)
        args.plan_output.write_text(
            json.dumps(plan_document, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {len(plan_document['samples'])} planned field validation states to {args.plan_output}")
        return
    if args.validation_samples is None or args.report is None:
        parser.error("--validation-samples and --report are required unless --plan-output is used")
    validation = json.loads(args.validation_samples.read_text(encoding="utf-8"))
    report = build_linearity_audit(field_map, validation)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "sample_points": report["sampling_plan"]["sample_point_count"],
        "max_linearization_residual_t": report["linearization_residuals"]["max_residual_vector_norm_t"],
        "max_pairwise_additivity_residual_t": report["pairwise_additivity_residuals"]["max_residual_vector_norm_t"],
        "continuous_domain_certificate": report["continuous_domain_certificate"]["status"],
    }, indent=2))


if __name__ == "__main__":
    main()
