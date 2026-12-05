"""Frequency-dependent shared-rail transfer with per-channel AFE mismatch.

The shared 18-port matrix describes sensor supply/return coupling. This module
applies the receiving victim channel's own passive AFE transfer to each row of
the 9x9 Hall-output response matrix. Off-diagonal terms therefore describe
shared-rail-induced coupling, not direct signal-path crosstalk.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from ads9324_channel_mismatch_crosstalk_study import channel_mismatch_profiles
from stage3_shared_rail_return import (
    AFE_R1_OHM,
    AFE_R2_OHM,
    ADC_INPUT_CAPACITANCE_F,
    ADC_INPUT_RESISTANCE_OHM,
    HALL_SOURCE_OHM_ASSUMPTION,
)

CHANNEL_COUNT = 9
AFE_SHUNT_CAPACITANCE_F = 3.3e-9


def _encode_complex_matrix(matrix: np.ndarray) -> list[list[list[float]]]:
    return [
        [[float(value.real), float(value.imag)] for value in row]
        for row in matrix
    ]


def _complex_pair(value: complex) -> list[float]:
    return [float(value.real), float(value.imag)]


def _polar(value: complex) -> dict[str, float]:
    return {
        "magnitude_ohm_per_a": float(abs(value)),
        "phase_deg": float(math.degrees(math.atan2(value.imag, value.real))),
    }


def analyze_channel_mismatch_ain_transfer(
    hall_output_transfer_ohm_per_a: np.ndarray,
    frequency_hz: float,
) -> dict[str, Any]:
    """Apply each victim channel's complex AFE transfer to the Hall 9x9 matrix.

    Matrix rows are receiving/victim Hall channels. Matrix columns are
    aggressor sensor-current perturbation channels. A per-channel AFE transfer
    therefore multiplies the corresponding victim row, not the aggressor
    column. The input matrix is expected to be the Hall-output transfer
    calculated by the existing shared-impedance evidence analyzer.
    """
    frequency = float(frequency_hz)
    if not math.isfinite(frequency) or frequency < 0.0:
        raise ValueError("frequency_hz must be finite and non-negative")

    hall = np.asarray(hall_output_transfer_ohm_per_a, dtype=np.complex128)
    if hall.shape != (CHANNEL_COUNT, CHANNEL_COUNT):
        raise ValueError("hall_output_transfer_ohm_per_a must be a 9x9 matrix")
    if not np.isfinite(hall.real).all() or not np.isfinite(hall.imag).all():
        raise ValueError("hall_output_transfer_ohm_per_a must contain only finite complex values")

    profiles = channel_mismatch_profiles()
    if len(profiles) != CHANNEL_COUNT or [row["channel"] for row in profiles] != list(range(1, 10)):
        raise ValueError("channel mismatch profiles must define channels 1 through 9 exactly once")

    source_resistance = HALL_SOURCE_OHM_ASSUMPTION
    load_resistance = ADC_INPUT_RESISTANCE_OHM
    load_capacitance = ADC_INPUT_CAPACITANCE_F

    def passive_afe_transfer(**scales: float) -> complex:
        r1 = AFE_R1_OHM * scales.get("r1_scale", 1.0)
        r2 = AFE_R2_OHM * scales.get("r2_scale", 1.0)
        c1 = AFE_SHUNT_CAPACITANCE_F * scales.get("c1_scale", 1.0)
        c2 = AFE_SHUNT_CAPACITANCE_F * scales.get("c2_scale", 1.0)
        omega = 2.0 * math.pi * frequency
        y_source = 1.0 / source_resistance
        y_r1 = 1.0 / r1
        y_r2 = 1.0 / r2
        y_adc = 1.0 / load_resistance + 1j * omega * load_capacitance
        nodal = np.asarray(
            [
                [y_source + y_r1, -y_r1, 0.0],
                [-y_r1, y_r1 + y_r2 + 1j * omega * c1, -y_r2],
                [0.0, -y_r2, y_r2 + y_adc + 1j * omega * c2],
            ],
            dtype=np.complex128,
        )
        source = np.asarray([y_source, 0.0, 0.0], dtype=np.complex128)
        solution = np.linalg.solve(nodal, source)
        return complex(solution[2])

    afe_by_channel = [
        passive_afe_transfer(
            r1_scale=float(row["r1_scale"]),
            r2_scale=float(row["r2_scale"]),
            c1_scale=float(row["c1_scale"]),
            c2_scale=float(row["c2_scale"]),
        )
        for row in profiles
    ]
    nominal_afe = passive_afe_transfer()
    afe_vector = np.asarray(afe_by_channel, dtype=np.complex128)

    # A victim channel's passive AFE is the row transfer from every aggressor.
    ain = afe_vector[:, np.newaxis] * hall
    nominal_ain = nominal_afe * hall
    mismatch_delta = ain - nominal_ain

    off_diagonal = ~np.eye(CHANNEL_COUNT, dtype=bool)
    offdiag_magnitudes = np.abs(ain)[off_diagonal]
    offdiag_delta_magnitudes = np.abs(mismatch_delta)[off_diagonal]
    phases_unwrapped = np.unwrap(np.angle(afe_vector))
    magnitude_db = 20.0 * np.log10(np.maximum(np.abs(afe_vector), np.finfo(float).tiny))

    per_victim: list[dict[str, Any]] = []
    for victim_index, profile in enumerate(profiles):
        aggressor_indices = np.flatnonzero(np.arange(CHANNEL_COUNT) != victim_index)
        row_magnitudes = np.abs(ain[victim_index, aggressor_indices])
        worst_local = int(np.argmax(row_magnitudes))
        worst_aggressor_index = int(aggressor_indices[worst_local])
        delta_row_magnitudes = np.abs(mismatch_delta[victim_index, aggressor_indices])
        worst_delta_local = int(np.argmax(delta_row_magnitudes))
        worst_delta_aggressor_index = int(aggressor_indices[worst_delta_local])
        diagonal = complex(ain[victim_index, victim_index])
        diagonal_delta = complex(mismatch_delta[victim_index, victim_index])
        worst_offdiagonal = complex(ain[victim_index, worst_aggressor_index])
        worst_offdiagonal_delta = complex(
            mismatch_delta[victim_index, worst_delta_aggressor_index]
        )
        per_victim.append(
            {
                "victim_channel": victim_index + 1,
                "afe_corner_scenario": profile["scenario"],
                "afe_component_scales": {
                    "r1_scale": float(profile["r1_scale"]),
                    "r2_scale": float(profile["r2_scale"]),
                    "c1_scale": float(profile["c1_scale"]),
                    "c2_scale": float(profile["c2_scale"]),
                },
                "afe_transfer": _complex_pair(afe_vector[victim_index]),
                "afe_magnitude_db": float(magnitude_db[victim_index]),
                "afe_phase_deg": float(math.degrees(phases_unwrapped[victim_index])),
                "diagonal_self_transfer": _polar(diagonal),
                "diagonal_self_mismatch_delta": _polar(diagonal_delta),
                "worst_off_diagonal_aggressor_channel": worst_aggressor_index + 1,
                "worst_off_diagonal_shared_rail_transfer": _polar(worst_offdiagonal),
                "worst_off_diagonal_mismatch_delta_aggressor_channel": (
                    worst_delta_aggressor_index + 1
                ),
                "worst_off_diagonal_mismatch_delta": _polar(worst_offdiagonal_delta),
            }
        )

    return {
        "status": "calculated",
        "frequency_hz": frequency,
        "matrix_orientation": (
            "rows are victim Hall channels; columns are aggressor sensor-current "
            "perturbation channels"
        ),
        "units": "ohm_per_ampere",
        "afe_transfer_boundary": (
            "Hall output source resistance plus per-channel two-pole passive RC "
            "network plus ADS9324 1 Mohm/10 pF input loading at AINP"
        ),
        "afe_source_resistance_ohm_assumption": float(source_resistance),
        "afe_adc_input_resistance_ohm": float(load_resistance),
        "afe_adc_input_capacitance_f": float(load_capacitance),
        "evidence_class": (
            "caller_supplied_shared_impedance_matrix_times_deterministic_modelled_AFE_corners"
        ),
        "channel_corner_assignment": (
            "Nine fixed component-tolerance patterns inherited from the Stage 3 "
            "channel-mismatch study; one selected pattern per victim channel. "
            "Not exhaustive, statistical, measured, or a production-yield model."
        ),
        "nominal_afe_transfer": _complex_pair(nominal_afe),
        "afe_channel_magnitude_spread_db": float(np.max(magnitude_db) - np.min(magnitude_db)),
        "afe_channel_phase_spread_deg": float(
            np.degrees(np.max(phases_unwrapped) - np.min(phases_unwrapped))
        ),
        "ain_positive_shared_rail_transfer_ohm_per_a": _encode_complex_matrix(ain),
        "uniform_nominal_ain_positive_transfer_ohm_per_a": _encode_complex_matrix(nominal_ain),
        "afe_mismatch_delta_from_uniform_nominal_ohm_per_a": _encode_complex_matrix(
            mismatch_delta
        ),
        "maximum_off_diagonal_ain_transfer_ohm_per_a": float(np.max(offdiag_magnitudes)),
        "maximum_off_diagonal_mismatch_delta_ohm_per_a": float(
            np.max(offdiag_delta_magnitudes)
        ),
        "maximum_diagonal_self_transfer_ohm_per_a": float(
            np.max(np.abs(np.diag(ain)))
        ),
        "maximum_diagonal_self_mismatch_delta_ohm_per_a": float(
            np.max(np.abs(np.diag(mismatch_delta)))
        ),
        "per_victim_channel": per_victim,
        "direct_signal_crosstalk_included": False,
        "direct_signal_crosstalk_limitation": (
            "Off-diagonal terms in this result arise only from the supplied shared "
            "sensor supply/return impedance matrix. Direct analog signal-path coupling, "
            "ADC channel isolation crosstalk, magnetic coupling and PCB layout coupling "
            "are separate mechanisms and are not included."
        ),
        "limitations": [
            "The input Hall-output matrix inherits the source analyzer's QFRAC ratiometric stress-fixture values, not measured per-sensor calibration.",
            "The 100 ohm Hall output source resistance remains an explicit assumption, not a DRV5055 guaranteed output-resistance specification.",
            "The passive AFE uses the current 680 ohm/680 ohm and 3.3 nF/3.3 nF nominal values with deterministic component corners; it does not establish selected parts.",
            "The QFRAC supply-to-Hall-output mapping is a frequency-independent stress-fixture relationship; the Hall sensor dynamic pole/phase response is not applied to this rail-disturbance path.",
            "The ADS9324 internal digital response and scalar delay are not applied to this analog AINP-node transfer.",
            "No sensor current-noise spectrum is supplied, so results remain transfer impedance per ampere and are not converted into an output-noise or detection threshold.",
            "No measured or extracted shared-impedance data are created by this function; source evidence class and acceptance remain controlled by the caller's evidence intake path.",
        ],
    }
