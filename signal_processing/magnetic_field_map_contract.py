"""Strict input contract for a measured or FEA-derived Hall-array field map.

The contract stores physical vectors and provenance; it is not a field solver.
A structurally valid first-order response is not automatically suitable for
prediction: the local-linearization error must be explicitly verified first.
"""
from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
import re
from typing import Any, Sequence

SCHEMA_VERSION = "1.0"
EVIDENCE_CLASSES = ("fea", "measured")
SENSOR_CHANNEL_IDS = (
    "outer_reference_left",
    "string_observation_1",
    "string_observation_2",
    "string_observation_3",
    "string_observation_4",
    "string_observation_5",
    "string_observation_6",
    "string_observation_7",
    "outer_reference_right",
)
STRING_IDS = tuple(f"string_{index}" for index in range(1, 8))
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
VALIDATION_STATES = ("not_assessed", "verified_with_error_bound")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_vector(value: Any, path: str, errors: list[str], *, unit: bool = False) -> None:
    if not isinstance(value, list) or len(value) != 3:
        errors.append(f"{path}: expected a three-element JSON array")
        return
    if not all(_is_number(component) for component in value):
        errors.append(f"{path}: all components must be finite numbers")
        return
    if unit:
        norm = math.sqrt(sum(float(component) ** 2 for component in value))
        if abs(norm - 1.0) > 1e-6:
            errors.append(f"{path}: axis vector must be normalized to 1 within 1e-6")


def _check_vector_matrix(
    value: Any, rows: int, columns: int | None, path: str, errors: list[str]
) -> None:
    if not isinstance(value, list) or len(value) != rows:
        errors.append(f"{path}: expected exactly {rows} rows")
        return
    for row_index, row in enumerate(value):
        row_path = f"{path}[{row_index}]"
        if columns is None:
            _check_vector(row, row_path, errors)
            continue
        if not isinstance(row, list) or len(row) != columns:
            errors.append(f"{row_path}: expected exactly {columns} vectors")
            continue
        for column_index, vector in enumerate(row):
            _check_vector(vector, f"{row_path}[{column_index}]", errors)


def _check_sha(value: Any, path: str, errors: list[str]) -> None:
    if not isinstance(value, str) or SHA256_PATTERN.fullmatch(value) is None:
        errors.append(f"{path}: expected a lowercase 64-character SHA-256 digest")


def _check_timestamp(value: Any, path: str, errors: list[str]) -> None:
    if not isinstance(value, str) or not value.endswith("Z"):
        errors.append(f"{path}: expected an RFC 3339 UTC timestamp ending in Z")
        return
    try:
        datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        errors.append(f"{path}: invalid RFC 3339 UTC timestamp")


def validate_field_map(document: Any) -> list[str]:
    """Return all structural, dimensional, unit and provenance errors."""
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["$: expected a JSON object"]

    if document.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version: expected {SCHEMA_VERSION!r}")
    if not _nonempty_text(document.get("dataset_id")):
        errors.append("dataset_id: required non-empty identifier")
    evidence = document.get("evidence_class")
    if evidence not in EVIDENCE_CLASSES:
        errors.append("evidence_class: must be 'fea' or 'measured'; synthetic proxies are not accepted")

    provenance = document.get("provenance")
    if not isinstance(provenance, dict):
        errors.append("provenance: required object")
    else:
        for key in ("producer_name", "producer_version", "source_reference"):
            if not _nonempty_text(provenance.get(key)):
                errors.append(f"provenance.{key}: required non-empty value")
        _check_timestamp(provenance.get("created_utc"), "provenance.created_utc", errors)
        _check_sha(provenance.get("source_sha256"), "provenance.source_sha256", errors)
        _check_sha(provenance.get("configuration_sha256"), "provenance.configuration_sha256", errors)
        if provenance.get("source_type") != evidence:
            errors.append("provenance.source_type: must match evidence_class")
        if evidence == "fea":
            for key in ("solver_name", "solver_version", "convergence_reference"):
                if not _nonempty_text(provenance.get(key)):
                    errors.append(f"provenance.{key}: required for FEA evidence")
            _check_sha(provenance.get("model_sha256"), "provenance.model_sha256", errors)
            _check_sha(provenance.get("mesh_sha256"), "provenance.mesh_sha256", errors)
        elif evidence == "measured":
            for key in ("instrument_name", "instrument_model", "calibration_reference", "measurement_method"):
                if not _nonempty_text(provenance.get(key)):
                    errors.append(f"provenance.{key}: required for measured evidence")

    frame = document.get("coordinate_frame")
    if not isinstance(frame, dict):
        errors.append("coordinate_frame: required object")
    else:
        if frame.get("convention") != "right_handed_cartesian":
            errors.append("coordinate_frame.convention: must be right_handed_cartesian")
        if frame.get("length_unit") != "m" or frame.get("field_unit") != "T":
            errors.append("coordinate_frame: positions must use metres and fields must use tesla")
        if not _nonempty_text(frame.get("origin_description")):
            errors.append("coordinate_frame.origin_description: required")
        axes = frame.get("axes_description")
        if not isinstance(axes, dict) or any(not _nonempty_text(axes.get(axis)) for axis in ("x", "y", "z")):
            errors.append("coordinate_frame.axes_description: describe x, y and z directions")

    channels = document.get("sensor_channels")
    if not isinstance(channels, list) or len(channels) != 9:
        errors.append("sensor_channels: expected nine ordered sensor records")
    else:
        actual_ids = []
        for index, channel in enumerate(channels):
            path = f"sensor_channels[{index}]"
            if not isinstance(channel, dict):
                errors.append(f"{path}: expected object")
                continue
            actual_ids.append(channel.get("channel_id"))
            _check_vector(channel.get("position_m"), f"{path}.position_m", errors)
            _check_vector(channel.get("sensitive_axis_unit"), f"{path}.sensitive_axis_unit", errors, unit=True)
        if tuple(actual_ids) != SENSOR_CHANNEL_IDS:
            errors.append("sensor_channels: channel order must be the seven string observations bracketed by the two outer references")

    strings = document.get("strings")
    if not isinstance(strings, list) or len(strings) != 7:
        errors.append("strings: expected seven ordered string records")
    else:
        actual_ids = []
        for index, string in enumerate(strings):
            path = f"strings[{index}]"
            if not isinstance(string, dict):
                errors.append(f"{path}: expected object")
                continue
            actual_ids.append(string.get("string_id"))
            _check_vector(string.get("centerline_position_m"), f"{path}.centerline_position_m", errors)
            _check_vector(string.get("displacement_axis_unit"), f"{path}.displacement_axis_unit", errors, unit=True)
            displacement_range = string.get("validated_displacement_range_m")
            if (
                not isinstance(displacement_range, list)
                or len(displacement_range) != 2
                or not all(_is_number(value) for value in displacement_range)
                or not (float(displacement_range[0]) < 0.0 < float(displacement_range[1]))
            ):
                errors.append(f"{path}.validated_displacement_range_m: expected [minimum, maximum] in metres with minimum < 0 < maximum")
        if tuple(actual_ids) != STRING_IDS:
            errors.append("strings: string order must be string_1 through string_7")

    _check_vector_matrix(document.get("static_field_vector_t"), 9, None, "static_field_vector_t", errors)
    _check_vector_matrix(document.get("dB_vector_d_displacement_t_per_m"), 9, 7, "dB_vector_d_displacement_t_per_m", errors)

    response = document.get("response_model")
    if not isinstance(response, dict):
        errors.append("response_model: required object")
    else:
        if response.get("kind") != "first_order_single_string_derivative":
            errors.append("response_model.kind: unsupported response representation")
        if response.get("combination_rule") != "sum_individual_string_perturbations":
            errors.append("response_model.combination_rule: must explicitly state the assumed additive first-order rule")
        validation_state = response.get("validation_status")
        if validation_state not in VALIDATION_STATES:
            errors.append("response_model.validation_status: invalid state")
        if validation_state == "not_assessed":
            if response.get("validation_error_fraction") is not None or response.get("validation_reference") is not None:
                errors.append("response_model: unassessed linearity must not carry a claimed error bound or validation reference")
        elif validation_state == "verified_with_error_bound":
            error_fraction = response.get("validation_error_fraction")
            if not _is_number(error_fraction) or float(error_fraction) < 0.0:
                errors.append("response_model.validation_error_fraction: verified response requires a finite non-negative fractional error bound")
            if not _nonempty_text(response.get("validation_reference")):
                errors.append("response_model.validation_reference: verified response requires a traceable validation reference")
        limitations = response.get("limitations")
        if not isinstance(limitations, list) or not limitations or any(not _nonempty_text(item) for item in limitations):
            errors.append("response_model.limitations: list at least one explicit limitation")

    uncertainty = document.get("uncertainty")
    if not isinstance(uncertainty, dict):
        errors.append("uncertainty: required object")
    else:
        if not _nonempty_text(uncertainty.get("notes")):
            errors.append("uncertainty.notes: required")
        state = uncertainty.get("status")
        if state == "quantified":
            static_std = uncertainty.get("static_field_std_t")
            gradient_std = uncertainty.get("gradient_std_t_per_m")
            _check_vector_matrix(static_std, 9, None, "uncertainty.static_field_std_t", errors)
            _check_vector_matrix(gradient_std, 9, 7, "uncertainty.gradient_std_t_per_m", errors)
            for path, matrix in (("uncertainty.static_field_std_t", static_std), ("uncertainty.gradient_std_t_per_m", gradient_std)):
                try:
                    values = [component for row in matrix for item in (row if path.endswith("gradient_std_t_per_m") else [row]) for component in item]
                    if any(float(value) < 0.0 for value in values):
                        errors.append(f"{path}: standard deviations cannot be negative")
                except (TypeError, ValueError):
                    pass
        elif state != "not_quantified":
            errors.append("uncertainty.status: must be quantified or not_quantified")

    return errors


def load_field_map(path: str | Path) -> dict[str, Any]:
    """Load and validate one field-map JSON file, raising ValueError on failure."""
    with Path(path).open("r", encoding="utf-8") as source:
        document = json.load(source)
    errors = validate_field_map(document)
    if errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(errors))
    return document


def projected_response_matrix_t_per_m(document: dict[str, Any]) -> list[list[float]]:
    """Project the 3D dB/dx tensor onto each Hall sensor's sensitive axis.

    Output is a 9x7 local derivative matrix in tesla per metre of string
    displacement. Structural validation is required; this projection alone
    does not prove linearity or multi-string superposition.
    """
    errors = validate_field_map(document)
    if errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(errors))
    result: list[list[float]] = []
    for sensor_index, channel in enumerate(document["sensor_channels"]):
        axis = channel["sensitive_axis_unit"]
        row = []
        for string_index in range(7):
            derivative = document["dB_vector_d_displacement_t_per_m"][sensor_index][string_index]
            row.append(sum(float(axis[k]) * float(derivative[k]) for k in range(3)))
        result.append(row)
    return result


def predict_linearized_sensor_field_t(
    document: dict[str, Any], string_displacements_m: Sequence[float]
) -> list[list[float]]:
    """Evaluate only a previously validated local first-order field model."""
    errors = validate_field_map(document)
    if errors:
        raise ValueError("Invalid field-map input:\n- " + "\n- ".join(errors))
    response = document["response_model"]
    if response["validation_status"] != "verified_with_error_bound":
        raise ValueError("Linearized prediction is blocked until an error bound and validation reference are recorded")
    if len(string_displacements_m) != 7 or not all(_is_number(value) for value in string_displacements_m):
        raise ValueError("Exactly seven finite string displacements in metres are required")
    for index, displacement in enumerate(string_displacements_m):
        low, high = document["strings"][index]["validated_displacement_range_m"]
        if not float(low) <= float(displacement) <= float(high):
            raise ValueError(f"string_{index + 1} displacement is outside the validated domain")
    predictions = []
    for sensor_index in range(9):
        field = [float(value) for value in document["static_field_vector_t"][sensor_index]]
        for string_index, displacement in enumerate(string_displacements_m):
            derivative = document["dB_vector_d_displacement_t_per_m"][sensor_index][string_index]
            for component in range(3):
                field[component] += float(derivative[component]) * float(displacement)
        predictions.append(field)
    return predictions
