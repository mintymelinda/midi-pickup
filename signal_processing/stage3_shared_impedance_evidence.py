"""Validate and analyze measured/extracted shared Hall supply/return impedance.

The input is an 18-port complex impedance matrix referenced to ADC_AGND.
The analyzer verifies source-file hashes, matrix shape, reciprocity and
passivity, then transforms sensor load-current injections into per-channel
supply, Hall-output and AFE-input transfer-impedance matrices.

This is an evidence intake/propagation tool. It does not authenticate the
truth of a claimed measurement, establish a PCB acceptance limit, or promote
synthetic data into physical evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np

from stage3_shared_impedance_channel_mismatch import analyze_channel_mismatch_ain_transfer

from stage3_shared_rail_return import (
    AFE_R1_OHM,
    AFE_R2_OHM,
    ADC_INPUT_CAPACITANCE_F,
    ADC_INPUT_RESISTANCE_OHM,
    CHANNELS,
    HALL_SOURCE_OHM_ASSUMPTION,
    QFRAC,
)

PORTS = tuple(
    port
    for channel in CHANNELS
    for port in (f"VCC{channel}", f"GND{channel}")
)
ROLES = {
    "schematic_netlist",
    "pcb_geometry",
    "stackup",
    "impedance_source",
}
RECIPROCITY_ABS_TOLERANCE_OHM = 1e-9
RECIPROCITY_REL_TOLERANCE = 1e-6
PASSIVITY_ABS_TOLERANCE_OHM = 1e-9
PASSIVITY_REL_TOLERANCE = 1e-6
AFE_SHUNT_CAPACITANCE_F = 3.3e-9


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


def _number(value: Any, field: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    result = float(value)
    if minimum is not None and result < minimum:
        raise ValueError(f"{field} must be >= {minimum}")
    return result


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest") from exc
    if value != value.lower():
        raise ValueError(f"{field} must be lowercase")
    return value


def _verify_source_file(root: Path, item: Any, field: str) -> dict[str, str]:
    record = _object(item, field, {"role", "path", "sha256", "format", "description"})
    role = _text(record["role"], f"{field}.role")
    if role not in ROLES:
        raise ValueError(f"{field}.role is unsupported")
    name = _text(record["path"], f"{field}.path")
    posix = PurePosixPath(name)
    if posix.is_absolute() or ".." in posix.parts or not posix.parts:
        raise ValueError(f"{field}.path must remain inside the evidence root")
    digest = _sha256(record["sha256"], f"{field}.sha256")
    path_root = root.resolve()
    path = path_root.joinpath(*posix.parts).resolve()
    if not path.is_relative_to(path_root) or not path.is_file():
        raise ValueError(f"{field}.path does not resolve to a file inside the evidence root")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != digest:
        raise ValueError(f"{field}.sha256 does not match the referenced source file")
    return {
        "role": role,
        "path": name,
        "sha256": digest,
        "format": _text(record["format"], f"{field}.format"),
        "description": _text(record["description"], f"{field}.description"),
    }


def _complex_matrix(raw: Any, field: str) -> np.ndarray:
    if not isinstance(raw, list) or len(raw) != len(PORTS):
        raise ValueError(f"{field} must have exactly 18 rows")
    matrix = np.empty((len(PORTS), len(PORTS)), dtype=np.complex128)
    for row_index, raw_row in enumerate(raw):
        if not isinstance(raw_row, list) or len(raw_row) != len(PORTS):
            raise ValueError(f"{field}[{row_index}] must have exactly 18 columns")
        for column_index, raw_value in enumerate(raw_row):
            if not isinstance(raw_value, list) or len(raw_value) != 2:
                raise ValueError(
                    f"{field}[{row_index}][{column_index}] must be [real_ohm, imag_ohm]"
                )
            real = _number(raw_value[0], f"{field}[{row_index}][{column_index}].real")
            imag = _number(raw_value[1], f"{field}[{row_index}][{column_index}].imag")
            matrix[row_index, column_index] = complex(real, imag)
    return matrix


def _encode_complex_matrix(matrix: np.ndarray) -> list[list[list[float]]]:
    return [
        [[float(value.real), float(value.imag)] for value in row]
        for row in matrix
    ]


def validate_impedance_matrix(matrix: np.ndarray) -> dict[str, float | bool]:
    """Check reciprocity and positive-real passivity of one frequency point."""
    if matrix.shape != (18, 18) or not np.isfinite(matrix.real).all() or not np.isfinite(matrix.imag).all():
        raise ValueError("impedance matrix must be a finite 18x18 complex matrix")
    magnitude = float(np.max(np.abs(matrix)))
    reciprocity_error = float(np.max(np.abs(matrix - matrix.T)))
    reciprocity_tolerance = max(
        RECIPROCITY_ABS_TOLERANCE_OHM,
        RECIPROCITY_REL_TOLERANCE * magnitude,
    )
    hermitian_part = (matrix + matrix.conj().T) / 2.0
    minimum_passivity_eigenvalue = float(np.min(np.linalg.eigvalsh(hermitian_part)))
    passivity_tolerance = max(
        PASSIVITY_ABS_TOLERANCE_OHM,
        PASSIVITY_REL_TOLERANCE * magnitude,
    )
    reciprocal = reciprocity_error <= reciprocity_tolerance
    passive = minimum_passivity_eigenvalue >= -passivity_tolerance
    return {
        "reciprocal": reciprocal,
        "passive_positive_real_check": passive,
        "maximum_reciprocity_error_ohm": reciprocity_error,
        "reciprocity_tolerance_ohm": reciprocity_tolerance,
        "minimum_hermitian_eigenvalue_ohm": minimum_passivity_eigenvalue,
        "passivity_tolerance_ohm": passivity_tolerance,
    }


def _afe_transfer(frequency_hz: float) -> complex:
    """Complex Hall-output to ADS9324 AIN+ transfer of the existing passive AFE."""
    omega = 2.0 * math.pi * frequency_hz
    y_source = 1.0 / HALL_SOURCE_OHM_ASSUMPTION
    y_r1 = 1.0 / AFE_R1_OHM
    y_r2 = 1.0 / AFE_R2_OHM
    y_adc = 1.0 / ADC_INPUT_RESISTANCE_OHM + 1j * omega * ADC_INPUT_CAPACITANCE_F
    matrix = np.array(
        [
            [y_source + y_r1, -y_r1, 0.0],
            [-y_r1, y_r1 + y_r2 + 1j * omega * AFE_SHUNT_CAPACITANCE_F, -y_r2],
            [0.0, -y_r2, y_r2 + y_adc + 1j * omega * AFE_SHUNT_CAPACITANCE_F],
        ],
        dtype=np.complex128,
    )
    rhs = np.array([y_source, 0.0, 0.0], dtype=np.complex128)
    solution = np.linalg.solve(matrix, rhs)
    return complex(solution[2])


def analyze_transfer_impedance(
    matrix: np.ndarray,
    frequency_hz: float,
) -> dict[str, Any]:
    """Transform board-node Z into nine-channel sensor-load transfer impedances.

    A positive sensor load current flows from its VCC pin through the sensor
    and returns into its GND pin. In the network's port-current convention
    (positive current injected into the board), this is -I at VCC and +I at
    GND. Each matrix column is therefore the response to a 1 A load-current
    perturbation at that sensor.
    """
    _number(frequency_hz, "frequency_hz", minimum=0.0)
    if matrix.shape != (18, 18):
        raise ValueError("impedance matrix must be 18x18")
    excitation = np.zeros((18, 9), dtype=np.complex128)
    for channel_index in range(9):
        excitation[2 * channel_index, channel_index] = -1.0
        excitation[2 * channel_index + 1, channel_index] = 1.0

    node_voltage_per_amp = matrix @ excitation
    vcc = node_voltage_per_amp[0::2, :]
    gnd = node_voltage_per_amp[1::2, :]
    supply_droop = -(vcc - gnd)
    hall = np.diag(np.asarray(QFRAC, dtype=np.float64)) @ vcc
    hall += np.diag(1.0 - np.asarray(QFRAC, dtype=np.float64)) @ gnd
    afe = _afe_transfer(frequency_hz)
    ain = hall * afe
    channel_mismatch = analyze_channel_mismatch_ain_transfer(hall, frequency_hz)

    def off_diagonal_max(values: np.ndarray) -> float:
        mask = ~np.eye(values.shape[0], dtype=bool)
        return float(np.max(np.abs(values[mask])))

    return {
        "sensor_supply_droop_ohm_per_a": _encode_complex_matrix(supply_droop),
        "hall_output_stress_fixture_ohm_per_a": _encode_complex_matrix(hall),
        "ain_positive_stress_fixture_ohm_per_a": _encode_complex_matrix(ain),
        "frequency_dependent_channel_mismatch": channel_mismatch,
        "afe_transfer": [float(afe.real), float(afe.imag)],
        "stress_fixture_ratiometric_fraction": list(QFRAC),
        "stress_fixture_ratiometric_fraction_limitation": (
            "QFRAC is inherited from the existing Stage 3 deterministic stress fixture; "
            "it is not a measured DRV5055 quiescent-output calibration."
        ),
        "maximum_off_diagonal_sensor_supply_droop_ohm_per_a": off_diagonal_max(supply_droop),
        "maximum_off_diagonal_hall_output_ohm_per_a": off_diagonal_max(hall),
        "maximum_off_diagonal_ain_positive_ohm_per_a": off_diagonal_max(ain),
    }


def validate_and_analyze_evidence(document: Any, evidence_root: Path) -> dict[str, Any]:
    top = _object(
        document,
        "document",
        {
            "schema_version", "evidence_class", "board", "provenance",
            "configuration", "reference", "source_files", "frequency_points",
        },
    )
    if top["schema_version"] != "1.0":
        raise ValueError("schema_version must be '1.0'")
    evidence_class = top["evidence_class"]
    if evidence_class not in {"measured", "extracted"}:
        raise ValueError(
            "only measured or electromagnetic-extraction evidence is accepted; "
            "synthetic test fixtures are not PCB impedance evidence"
        )

    board = _object(
        top["board"],
        "board",
        {"board_identifier", "pcb_revision", "schematic_revision", "source_commit"},
    )
    for field in ("board_identifier", "pcb_revision", "schematic_revision"):
        _text(board[field], f"board.{field}")
    source_commit = _text(board["source_commit"], "board.source_commit")
    if len(source_commit) != 40 or any(char not in "0123456789abcdef" for char in source_commit):
        raise ValueError("board.source_commit must be a full lowercase Git commit SHA")

    provenance = _object(
        top["provenance"],
        "provenance",
        {
            "record_id", "generated_utc", "evidence_method", "instrument_or_solver",
            "version", "measurement_setup_or_mesh", "calibration_or_validation_reference",
            "boundary_notes",
        },
    )
    for field in (
        "record_id", "instrument_or_solver", "version", "measurement_setup_or_mesh",
        "calibration_or_validation_reference", "boundary_notes",
    ):
        _text(provenance[field], f"provenance.{field}")
    try:
        generated = datetime.fromisoformat(
            _text(provenance["generated_utc"], "provenance.generated_utc").replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("provenance.generated_utc must be an ISO-8601 timestamp") from exc
    if generated.tzinfo is None:
        raise ValueError("provenance.generated_utc must include a timezone")
    expected_method = (
        "multiport_impedance_measurement"
        if evidence_class == "measured"
        else "electromagnetic_extraction"
    )
    if provenance["evidence_method"] != expected_method:
        raise ValueError(f"evidence_method must be {expected_method!r} for {evidence_class!r}")

    config_keys = {
        "frequency_band_hz", "temperature_c", "sensor_rail_voltage_v",
        "source_boundary_description", "regulator_termination_description",
        "reference_node_description", "port_current_convention",
        "local_sensor_decoupling_included", "shared_rail_decoupling_included",
        "ain10_monitor_load_included", "regulator_output_impedance_included",
    }
    config = _object(top["configuration"], "configuration", config_keys)
    band = config["frequency_band_hz"]
    if not isinstance(band, list) or len(band) != 2:
        raise ValueError("configuration.frequency_band_hz must contain [minimum, maximum]")
    band_min = _number(band[0], "configuration.frequency_band_hz[0]", minimum=0.0)
    band_max = _number(band[1], "configuration.frequency_band_hz[1]", minimum=0.0)
    if band_max <= band_min:
        raise ValueError("configuration.frequency_band_hz maximum must exceed minimum")
    _number(config["temperature_c"], "configuration.temperature_c")
    if _number(config["sensor_rail_voltage_v"], "configuration.sensor_rail_voltage_v", minimum=0.0) <= 0.0:
        raise ValueError("configuration.sensor_rail_voltage_v must be greater than zero")
    for field in (
        "source_boundary_description", "regulator_termination_description",
        "reference_node_description", "port_current_convention",
    ):
        _text(config[field], f"configuration.{field}")
    if config["port_current_convention"] != (
        "positive current injected into the board at each named node relative to ADC_AGND"
    ):
        raise ValueError("configuration.port_current_convention is not the reviewed port convention")
    for field in (
        "local_sensor_decoupling_included", "shared_rail_decoupling_included",
        "ain10_monitor_load_included",
    ):
        if not isinstance(config[field], bool):
            raise ValueError(f"configuration.{field} must be an explicit boolean")
    if config["regulator_output_impedance_included"] is not False:
        raise ValueError(
            "the impedance evidence boundary must exclude regulator output impedance; "
            "record its termination separately"
        )

    reference = _object(top["reference"], "reference", {"reference_node", "port_order"})
    if reference["reference_node"] != "ADC_AGND" or reference["port_order"] != list(PORTS):
        raise ValueError("reference must use ADC_AGND and the exact VCC1,GND1,...,VCC9,GND9 port order")

    raw_files = top["source_files"]
    if not isinstance(raw_files, list) or len(raw_files) != len(ROLES):
        raise ValueError("source_files must contain exactly four source roles")
    sources = [_verify_source_file(evidence_root, row, f"source_files[{i}]") for i, row in enumerate(raw_files)]
    roles = [row["role"] for row in sources]
    if set(roles) != ROLES or len(set(roles)) != len(roles):
        raise ValueError("source_files must include each required role exactly once")

    raw_points = top["frequency_points"]
    if not isinstance(raw_points, list) or len(raw_points) < 2:
        raise ValueError("frequency_points must contain at least two frequency points")
    frequencies: list[float] = []
    point_reports: list[dict[str, Any]] = []
    for index, raw_point in enumerate(raw_points):
        point = _object(
            raw_point,
            f"frequency_points[{index}]",
            {"frequency_hz", "z_matrix_ohm"},
        )
        frequency = _number(point["frequency_hz"], f"frequency_points[{index}].frequency_hz", minimum=0.0)
        if frequencies and frequency <= frequencies[-1]:
            raise ValueError("frequency_points must be strictly increasing with no duplicates")
        frequencies.append(frequency)
        matrix = _complex_matrix(point["z_matrix_ohm"], f"frequency_points[{index}].z_matrix_ohm")
        quality = validate_impedance_matrix(matrix)
        if not quality["reciprocal"]:
            raise ValueError(f"frequency {frequency} Hz impedance matrix is not reciprocal within numerical tolerance")
        if not quality["passive_positive_real_check"]:
            raise ValueError(f"frequency {frequency} Hz impedance matrix fails the passive positive-real check")
        transfer = analyze_transfer_impedance(matrix, frequency)
        point_reports.append({
            "frequency_hz": frequency,
            "matrix_quality": quality,
            "transfer_impedance": transfer,
        })

    if frequencies[0] > band_min or frequencies[-1] < band_max:
        raise ValueError(
            "frequency_points do not cover the complete declared frequency_band_hz"
        )

    return {
        "status": "evidence_records_validated",
        "evidence_class": evidence_class,
        "interpretation": (
            "Source-file hashes, port identity/order, declared band coverage, reciprocity, "
            "passivity and transfer-matrix calculations passed. The tool cannot authenticate "
            "the physical setup, CAD/solver fidelity, calibration, or board revision."
        ),
        "board": board,
        "provenance": provenance,
        "configuration": config,
        "reference": reference,
        "source_files": sources,
        "frequency_count": len(frequencies),
        "frequency_band_hz": [frequencies[0], frequencies[-1]],
        "frequency_points": point_reports,
        "analysis_method": (
            "For each unit sensor load-current perturbation j, inject -1 A at VCCj "
            "and +1 A at GNDj under the stated node-to-ADC_AGND port convention. "
            "Multiply the 18-port impedance matrix by that 18x9 excitation map, "
            "then form local differential supply droop and ratiometric Hall output. "
            "Pass the Hall output through the existing 100R + 680R + 680R, "
            "3.3nF/3.3nF, 1Mohm/10pF AFE small-signal model."
        ),
        "numerical_matrix_checks": {
            "reciprocity_absolute_tolerance_ohm": RECIPROCITY_ABS_TOLERANCE_OHM,
            "reciprocity_relative_tolerance": RECIPROCITY_REL_TOLERANCE,
            "passivity_absolute_tolerance_ohm": PASSIVITY_ABS_TOLERANCE_OHM,
            "passivity_relative_tolerance": PASSIVITY_REL_TOLERANCE,
            "note": "Numerical data-integrity checks only; not analog performance acceptance limits.",
        },
        "board_impedance_verification_status": "not_independently_reviewed",
        "acceptance_status": "not_evaluated_no_pcb_impedance_acceptance_threshold",
        "roadmap_shared_impedance_status": "unchecked",
        "physical_pcb_impedance_claimed_by_tool": False,
        "limitations": [
            "The analyzer does not independently authenticate a measurement or electromagnetic-extraction claim.",
            "The board geometry, stackup, schematic and impedance-source files are hash-checked; hashes do not prove that they describe the installed board or correct operating condition.",
            "The matrix must use the stated node-to-ADC_AGND reference and exact port order; mixed reference planes are invalid.",
            "Regulator output impedance is deliberately excluded and must be represented by the recorded termination boundary in any later system-level analysis.",
            "Local sensor decoupling, shared-rail decoupling and AIN10 monitor loading are explicitly declared because their inclusion changes the extracted network.",
            "The existing QFRAC values are synthetic stress-fixture values, not measured DRV5055 quiescent-output calibration.",
            "The AFE transfer retains the existing 100 ohm Hall output assumption and the candidate passive RC/ADC load; it is not a measured component/network characterization.",
            "No current-noise or load-transient spectrum is included; transfer impedance is reported in ohms (V/A) for later combination with traceable current spectra.",
            "Passivity and reciprocity checks do not substitute for measurement calibration, solver convergence or engineering review.",
            "No PCB layout is active in the repository; no physical or extracted evidence is present in this project revision.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Measured/extracted impedance evidence JSON")
    parser.add_argument("--evidence-root", type=Path, required=True, help="Root containing hash-listed source files")
    parser.add_argument("--report", type=Path, required=True, help="Output JSON transfer-impedance report")
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        report = validate_and_analyze_evidence(document, args.evidence_root)
    except (OSError, json.JSONDecodeError, ValueError, np.linalg.LinAlgError) as exc:
        raise SystemExit(f"Shared rail/return impedance evidence rejected: {exc}") from exc
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "evidence_class": report["evidence_class"],
        "frequency_count": report["frequency_count"],
        "board_impedance_verification_status": report["board_impedance_verification_status"],
        "acceptance_status": report["acceptance_status"],
        "report": str(args.report),
    }, indent=2))


if __name__ == "__main__":
    main()
