"""Calculate a conditional Taylor-remainder envelope from supplied Hessian suprema.

This tool validates the shape, domain binding and provenance of supplied upper
bounds. It does NOT prove that the supplied Hessian suprema are mathematically
valid over the continuous displacement domain, and it never promotes the
field-map contract to verified_with_error_bound.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from magnetic_field_map_contract import SENSOR_CHANNEL_IDS, validate_field_map

SCHEMA_VERSION = "1.0"
DOMAIN_COVERAGE = "entire_declared_displacement_box"
BOUND_METHODS = {
    "interval_arithmetic",
    "analytic_derivative_enclosure",
    "validated_numerical_enclosure",
}
EVIDENCE_CLASSES = {"fea", "analytical"}


def _canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def canonical_json_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json_bytes(value)).hexdigest()


def _finite_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError):
        return False


def _round_up_nonnegative(value: float, label: str) -> float:
    """Expand a non-negative binary64 value by one ULP toward +infinity."""
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{label} must be finite and non-negative")
    if value == 0.0:
        return 0.0
    rounded = math.nextafter(value, math.inf)
    if not math.isfinite(rounded):
        raise ValueError(f"{label} cannot be represented as a finite upward-rounded value")
    return rounded


def _multiply_up(first: float, second: float, label: str) -> float:
    if first == 0.0 or second == 0.0:
        return 0.0
    product = first * second
    if not math.isfinite(product):
        raise ValueError(f"{label} overflowed the finite numeric range")
    if product == 0.0:
        # Two positive binary64 operands can underflow to zero; the exact
        # non-negative product is still positive, so retain the least
        # representable positive upper bound rather than dropping the term.
        return math.nextafter(0.0, math.inf)
    return _round_up_nonnegative(product, label)


def _add_up(first: float, second: float, label: str) -> float:
    total = first + second
    if not math.isfinite(total):
        raise ValueError(f"{label} overflowed the finite numeric range")
    return _round_up_nonnegative(total, label)


def _sqrt_up(value: float, label: str) -> float:
    if value == 0.0:
        return 0.0
    result = math.sqrt(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} overflowed the finite numeric range")
    return _round_up_nonnegative(result, label)


def displacement_domain_document(field_map: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "string_id": string["string_id"],
            "validated_displacement_range_m": [
                float(value)
                for value in string["validated_displacement_range_m"]
            ],
        }
        for string in field_map["strings"]
    ]


def displacement_domain_sha256(field_map: dict[str, Any]) -> str:
    return canonical_json_sha256(displacement_domain_document(field_map))


def _provenance_errors(value: Any, evidence_class: str) -> list[str]:
    if not isinstance(value, dict):
        return ["provenance: required object"]
    common = {
        "producer_name", "producer_version", "created_utc", "source_reference",
        "source_sha256", "configuration_sha256",
    }
    modality = (
        {"solver_name", "solver_version", "model_sha256", "mesh_sha256", "convergence_reference"}
        if evidence_class == "fea"
        else {"method_reference", "proof_reference", "independent_review_reference"}
    )
    allowed = common | modality
    errors: list[str] = []
    unexpected = sorted(set(value) - allowed)
    missing = sorted(allowed - set(value))
    if unexpected:
        errors.append("provenance: unexpected fields " + ", ".join(unexpected))
    if missing:
        errors.append("provenance: missing fields " + ", ".join(missing))
    for key in common:
        item = value.get(key)
        if not isinstance(item, str) or not item.strip():
            errors.append(f"provenance.{key}: required non-empty value")
    timestamp = value.get("created_utc")
    if isinstance(timestamp, str) and timestamp:
        if not timestamp.endswith("Z"):
            errors.append("provenance.created_utc: expected RFC 3339 UTC timestamp ending in Z")
        else:
            try:
                datetime.fromisoformat(timestamp[:-1] + "+00:00")
            except ValueError:
                errors.append("provenance.created_utc: invalid RFC 3339 UTC timestamp")
    for key in ("source_sha256", "configuration_sha256"):
        item = value.get(key)
        if not isinstance(item, str) or len(item) != 64 or any(ch not in "0123456789abcdef" for ch in item):
            errors.append(f"provenance.{key}: expected lowercase 64-character SHA-256")
    for key in modality:
        item = value.get(key)
        if key.endswith("_sha256"):
            if not isinstance(item, str) or len(item) != 64 or any(ch not in "0123456789abcdef" for ch in item):
                errors.append(f"provenance.{key}: expected lowercase 64-character SHA-256")
        elif not isinstance(item, str) or not item.strip():
            errors.append(f"provenance.{key}: required non-empty value")
    return errors


def build_hessian_bound_template(field_map: dict[str, Any]) -> dict[str, Any]:
    """Export a fillable Hessian-supremum document bound to the exact field map."""
    errors = validate_field_map(field_map)
    if errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(errors))
    return {
        "schema_version": SCHEMA_VERSION,
        "dataset_id": field_map["dataset_id"],
        "field_map_document_sha256": canonical_json_sha256(field_map),
        "displacement_domain_sha256": displacement_domain_sha256(field_map),
        "domain_coverage": DOMAIN_COVERAGE,
        "evidence_class": None,
        "bound_method": None,
        "provenance": None,
        "sensor_hessian_bounds": [
            {
                "sensor_channel_id": channel_id,
                "hessian_abs_upper_bound_t_per_m2": [
                    [[None for _ in range(7)] for _ in range(7)]
                    for _ in range(3)
                ],
            }
            for channel_id in SENSOR_CHANNEL_IDS
        ],
    }


def validate_hessian_bound_document(
    field_map: dict[str, Any], bound_document: Any
) -> tuple[list[float], list[list[list[list[float]]]]]:
    errors = validate_field_map(field_map)
    if errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(errors))
    if not isinstance(bound_document, dict):
        raise ValueError("Hessian-bound input must be a JSON object")
    required = {
        "schema_version", "dataset_id", "field_map_document_sha256",
        "displacement_domain_sha256", "domain_coverage", "evidence_class",
        "bound_method", "provenance", "sensor_hessian_bounds",
    }
    missing = sorted(required - set(bound_document))
    extra = sorted(set(bound_document) - required)
    if missing or extra:
        details = []
        if missing:
            details.append("missing " + ", ".join(missing))
        if extra:
            details.append("unexpected " + ", ".join(extra))
        raise ValueError("Hessian-bound document keys invalid: " + "; ".join(details))
    if bound_document["schema_version"] != SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {SCHEMA_VERSION!r}")
    if bound_document["dataset_id"] != field_map["dataset_id"]:
        raise ValueError("dataset_id does not match the field-map dataset")
    if bound_document["field_map_document_sha256"] != canonical_json_sha256(field_map):
        raise ValueError("field_map_document_sha256 does not match canonical field-map JSON")
    if bound_document["displacement_domain_sha256"] != displacement_domain_sha256(field_map):
        raise ValueError("displacement_domain_sha256 does not match the declared field-map domain")
    if bound_document["domain_coverage"] != DOMAIN_COVERAGE:
        raise ValueError(f"domain_coverage must be {DOMAIN_COVERAGE!r}")
    evidence_class = bound_document["evidence_class"]
    if not isinstance(evidence_class, str) or evidence_class not in EVIDENCE_CLASSES:
        raise ValueError("evidence_class must be 'fea' or 'analytical'")
    bound_method = bound_document["bound_method"]
    if not isinstance(bound_method, str) or bound_method not in BOUND_METHODS:
        raise ValueError("bound_method must identify a recognized whole-domain enclosure method")
    provenance_errors = _provenance_errors(bound_document["provenance"], evidence_class)
    if provenance_errors:
        raise ValueError("Invalid Hessian-bound provenance:\n- " + "\n- ".join(provenance_errors))

    records = bound_document["sensor_hessian_bounds"]
    if not isinstance(records, list) or len(records) != 9:
        raise ValueError("sensor_hessian_bounds must contain exactly nine sensor records")
    radii: list[float] = []
    for string in field_map["strings"]:
        low, high = string["validated_displacement_range_m"]
        if not (float(low) < 0.0 < float(high)):
            raise ValueError(f"{string['string_id']} displacement range must span zero")
        raw_radius = max(abs(float(low)), abs(float(high)))
        radii.append(_round_up_nonnegative(raw_radius, f"{string['string_id']} displacement radius"))

    tensors: list[list[list[list[float]]]] = []
    for sensor_index, (record, expected_channel) in enumerate(zip(records, SENSOR_CHANNEL_IDS)):
        if not isinstance(record, dict) or set(record) != {
            "sensor_channel_id", "hessian_abs_upper_bound_t_per_m2"
        }:
            raise ValueError(f"sensor_hessian_bounds[{sensor_index}] has invalid keys")
        if record["sensor_channel_id"] != expected_channel:
            raise ValueError(
                f"sensor_hessian_bounds[{sensor_index}].sensor_channel_id must be {expected_channel!r}"
            )
        tensor = record["hessian_abs_upper_bound_t_per_m2"]
        if not isinstance(tensor, list) or len(tensor) != 3:
            raise ValueError(f"sensor_hessian_bounds[{sensor_index}] must contain three field components")
        sensor_tensor: list[list[list[float]]] = []
        for component_index, matrix in enumerate(tensor):
            if not isinstance(matrix, list) or len(matrix) != 7:
                raise ValueError(
                    f"sensor_hessian_bounds[{sensor_index}].component[{component_index}] must have seven rows"
                )
            component_matrix: list[list[float]] = []
            for row_index, row in enumerate(matrix):
                if not isinstance(row, list) or len(row) != 7:
                    raise ValueError(
                        f"sensor_hessian_bounds[{sensor_index}].component[{component_index}].row[{row_index}] must have seven columns"
                    )
                if not all(_finite_number(value) and float(value) >= 0.0 for value in row):
                    raise ValueError(
                        f"sensor_hessian_bounds[{sensor_index}].component[{component_index}].row[{row_index}] values must be finite non-negative numbers"
                    )
                component_matrix.append([
                    _round_up_nonnegative(float(value), "Hessian absolute upper bound")
                    for value in row
                ])
            sensor_tensor.append(component_matrix)
        tensors.append(sensor_tensor)
    return radii, tensors


def build_hessian_remainder_envelope(
    field_map: dict[str, Any], bound_document: dict[str, Any]
) -> dict[str, Any]:
    """Calculate the Taylor remainder bound conditional on supplied Hessian suprema.

    For each sensor i and field component c:
      |R_ic(x)| <= 1/2 sum_j sum_k M_icjk * a_j * a_k
    where M_icjk is a supplied whole-domain upper bound on the absolute second
    derivative and a_j is max(|x_j,min|, |x_j,max|) for the full displacement box.
    """
    radii, tensors = validate_hessian_bound_document(field_map, bound_document)
    per_sensor: list[dict[str, Any]] = []
    global_max = 0.0
    for sensor_index, channel_id in enumerate(SENSOR_CHANNEL_IDS):
        component_bounds: list[float] = []
        for component_index in range(3):
            total = 0.0
            matrix = tensors[sensor_index][component_index]
            for first in range(7):
                for second in range(7):
                    term = _multiply_up(matrix[first][second], radii[first], "Hessian remainder term")
                    term = _multiply_up(term, radii[second], "Hessian remainder term")
                    total = _add_up(total, term, "Hessian remainder sum")
            component_bound = _multiply_up(0.5, total, "Hessian component remainder bound")
            component_bounds.append(component_bound)
        squared_norm = 0.0
        for component_bound in component_bounds:
            square = _multiply_up(component_bound, component_bound, "Hessian field-vector norm")
            squared_norm = _add_up(squared_norm, square, "Hessian field-vector norm")
        vector_bound = _sqrt_up(squared_norm, "Hessian field-vector remainder bound")
        global_max = max(global_max, vector_bound)
        per_sensor.append({
            "sensor_channel_id": channel_id,
            "field_component_absolute_remainder_bounds_t": component_bounds,
            "field_vector_remainder_norm_bound_t": vector_bound,
        })
    return {
        "status": "calculated_from_declared_hessian_suprema_not_independently_verified",
        "dataset_id": field_map["dataset_id"],
        "field_map_document_sha256": canonical_json_sha256(field_map),
        "displacement_domain_sha256": displacement_domain_sha256(field_map),
        "hessian_bound_document_sha256": canonical_json_sha256(bound_document),
        "evidence_class": bound_document["evidence_class"],
        "bound_method": bound_document["bound_method"],
        "domain_coverage": DOMAIN_COVERAGE,
        "displacement_absolute_radii_m": radii,
        "floating_point_arithmetic": {
            "format": "IEEE-754 binary64",
            "rounding": "positive inputs and each multiplication, addition, and square-root step are expanded upward by one ULP; exact zeros remain zero",
            "purpose": "avoid downward rounding of the reported non-negative remainder envelope",
        },
        "mathematical_basis": {
            "equation": "R_ic(x) <= 0.5 * sum_jk M_icjk * |x_j| * |x_k|",
            "assumption": (
                "Every supplied M_icjk is a true upper bound on the absolute Hessian "
                "component throughout the entire declared seven-dimensional box."
            ),
            "field_vector_bound": "Euclidean norm of the three componentwise absolute remainder bounds.",
        },
        "per_sensor": per_sensor,
        "maximum_sensor_field_vector_remainder_bound_t": global_max,
        "relative_error_fraction": {
            "status": "not_computed",
            "reason": "No traceable minimum-string dynamic field bound has been supplied.",
        },
        "contract_promotion": {
            "allowed": False,
            "response_model_validation_status_mutated": False,
            "reason": (
                "This program checks document integrity and performs conservative arithmetic. "
                "It does not independently prove the supplied Hessian suprema or their "
                "continuous-domain coverage, and it does not establish a minimum-signal-relative "
                "acceptance threshold."
            ),
            "required_review": [
                "Independently verify that the Hessian absolute suprema cover every point in the declared displacement box.",
                "Review the FEA/analytical method, solver convergence and source hashes.",
                "Cross-check the resulting bound against the finite-point residual audit from increment 20.",
                "Establish a traceable minimum-string dynamic field bound before deriving a relative error fraction or detection threshold.",
            ],
        },
        "limitations": [
            "The result is conditional on the truth of the supplied Hessian supremum bounds.",
            "No source Hessian bound is independently certified by this program.",
            "No physical or FEA field data are fabricated or included.",
            "Synthetic test fixtures are software tests only.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field-map", type=Path, required=True)
    parser.add_argument("--hessian-bounds", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--template-output", type=Path)
    args = parser.parse_args()
    field_map = json.loads(args.field_map.read_text(encoding="utf-8"))
    if args.template_output is not None:
        template = build_hessian_bound_template(field_map)
        args.template_output.parent.mkdir(parents=True, exist_ok=True)
        args.template_output.write_text(
            json.dumps(template, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote nine-channel, seven-variable Hessian-bound template to {args.template_output}")
        return
    if args.hessian_bounds is None or args.report is None:
        parser.error("--hessian-bounds and --report are required unless --template-output is used")
    bounds = json.loads(args.hessian_bounds.read_text(encoding="utf-8"))
    report = build_hessian_remainder_envelope(field_map, bounds)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": report["status"],
        "maximum_sensor_field_vector_remainder_bound_t": report["maximum_sensor_field_vector_remainder_bound_t"],
        "relative_error_fraction": report["relative_error_fraction"]["status"],
        "contract_promotion_allowed": report["contract_promotion"]["allowed"],
    }, indent=2))


if __name__ == "__main__":
    main()
