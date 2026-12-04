"""Conservative Hall-axis field envelope from a validated magnetic field map."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from magnetic_field_map_contract import projected_response_matrix_t_per_m, validate_field_map


def build_field_envelope(document: dict[str, Any]) -> dict[str, Any]:
    """Bound each sensor's Hall-axis field over all seven validated intervals."""
    errors = validate_field_map(document)
    if errors:
        raise ValueError("Invalid field-map input:\\n- " + "\\n- ".join(errors))
    response = document["response_model"]
    if response["validation_status"] != "verified_with_error_bound":
        raise ValueError("Field-envelope prediction is blocked until an error bound and validation reference are recorded")

    matrix = projected_response_matrix_t_per_m(document)
    rows = []
    for sensor_index, channel in enumerate(document["sensor_channels"]):
        axis = channel["sensitive_axis_unit"]
        static = document["static_field_vector_t"][sensor_index]
        nominal_static = sum(float(axis[k]) * float(static[k]) for k in range(3))
        minimum = maximum = nominal_static
        contributions = []
        for string_index, string in enumerate(document["strings"]):
            derivative = matrix[sensor_index][string_index]
            low_m, high_m = map(float, string["validated_displacement_range_m"])
            low_contribution, high_contribution = derivative * low_m, derivative * high_m
            contribution_min, contribution_max = min(low_contribution, high_contribution), max(low_contribution, high_contribution)
            minimum += contribution_min
            maximum += contribution_max
            contributions.append({
                "string_id": string["string_id"],
                "response_t_per_m": derivative,
                "validated_displacement_range_m": [low_m, high_m],
                "field_contribution_range_t": [contribution_min, contribution_max],
            })
        if not all(math.isfinite(value) for value in (nominal_static, minimum, maximum)):
            raise ValueError("Computed field envelope contains a non-finite value")
        rows.append({
            "channel_id": channel["channel_id"],
            "static_hall_axis_field_t": nominal_static,
            "hall_axis_field_range_t": [minimum, maximum],
            "string_contributions": contributions,
        })

    return {
        "status": "passed",
        "evidence_class": document["evidence_class"],
        "dataset_id": document["dataset_id"],
        "schema_version": document["schema_version"],
        "validation": {
            "status": response["validation_status"],
            "error_fraction": response["validation_error_fraction"],
            "reference": response["validation_reference"],
            "error_bound_application": "reported as supplied; not statistically interpreted or applied without a separately defined rule",
        },
        "uncertainty": document["uncertainty"],
        "combination_rule": response["combination_rule"],
        "method": "Hall-sensitive-axis projection followed by independent interval arithmetic over seven validated string displacement ranges",
        "sensor_count": len(rows),
        "string_count": len(document["strings"]),
        "sensor_envelopes": rows,
        "limitations": [
            "The result inherits the dataset's local first-order derivative and additive-superposition assumptions.",
            "The validation error fraction is reported verbatim; its meaning and domain must be reviewed from the referenced validation evidence.",
            "This report does not establish a minimum detectable string signal, noise threshold, Hall suffix, ADC range or physical acceptance.",
            "No Gaussian proxy or synthetic fixture is promoted to measured/FEA evidence.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Measured/FEA field-map JSON")
    parser.add_argument("--report", type=Path, required=True, help="Output JSON report")
    args = parser.parse_args()
    with args.input.open("r", encoding="utf-8") as source:
        document = json.load(source)
    report = build_field_envelope(document)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\\n", encoding="utf-8")
    print(f"Field-map envelope passed for {report['sensor_count']} sensors and {report['string_count']} strings.")


if __name__ == "__main__":
    main()
