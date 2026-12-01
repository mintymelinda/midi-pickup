#!/usr/bin/env python3
"""Offline multi-harmonic oscillator-state fitting prototype.

This is a synthetic-research reference implementation, not production firmware.
It fits one fundamental plus observable integer-related modes to a finite window.
The returned fit score is not a calibrated probability.
"""
from __future__ import annotations

import math

import numpy as np


def fit_harmonic_state(
    samples: np.ndarray,
    sample_rate_hz: float,
    frequency_range_hz: tuple[float, float],
    *,
    max_harmonics: int = 8,
    coarse_step_hz: float = 0.5,
    minimum_observed_cycles: float = 0.75,
) -> dict | None:
    """Fit a harmonic oscillator model to one finite sample window.

    For each candidate fundamental frequency, model the waveform as a DC
    offset plus cosine/sine coefficients for integer-related partials. The
    coefficients are linear for a fixed fundamental, so weighted least
    squares profiles them out while a coarse-to-fine search selects frequency.

    Harmonics that do not complete minimum_observed_cycles at the LOW end of
    the search interval are excluded for every candidate. This keeps the
    model order fixed over the search and prevents a candidate from winning
    merely because it was allowed more free coefficients.

    ambiguity_ratio compares the best coarse-grid residual with the best
    candidate at least 25 cents away. Values near 1 indicate a competing fit.
    condition_number describes the weighted design matrix. Neither metric is
    a probability; both are diagnostics that should gate interpretation.
    """
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim != 1:
        raise ValueError("samples must be a one-dimensional array")
    if x.size < 32 or not np.all(np.isfinite(x)):
        raise ValueError("samples must contain at least 32 finite values")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive and finite")
    if len(frequency_range_hz) != 2:
        raise ValueError("frequency_range_hz must contain (minimum, maximum)")
    low_hz, high_hz = map(float, frequency_range_hz)
    if not (
        math.isfinite(low_hz)
        and math.isfinite(high_hz)
        and 0 < low_hz < high_hz < sample_rate_hz / 2
    ):
        raise ValueError("frequency range must be increasing and below Nyquist")
    if not isinstance(max_harmonics, int) or max_harmonics < 1:
        raise ValueError("max_harmonics must be a positive integer")
    if not math.isfinite(coarse_step_hz) or coarse_step_hz <= 0:
        raise ValueError("coarse_step_hz must be positive and finite")
    if not math.isfinite(minimum_observed_cycles) or minimum_observed_cycles <= 0:
        raise ValueError("minimum_observed_cycles must be positive and finite")

    centered = x - float(np.mean(x))
    window = np.sqrt(np.hanning(centered.size))
    weighted = centered * window
    total_energy = float(weighted @ weighted)
    if total_energy < 1e-16:
        return None

    duration_s = centered.size / sample_rate_hz
    time_s = (
        np.arange(centered.size, dtype=np.float64) - (centered.size - 1) / 2
    ) / sample_rate_hz

    # Keep the same model order for every candidate. The lowest candidate
    # determines whether a partial has enough observed cycles; the highest
    # candidate determines whether the partial remains below Nyquist.
    harmonic_numbers = np.asarray(
        [
            number
            for number in range(1, max_harmonics + 1)
            if number * low_hz * duration_s >= minimum_observed_cycles
            and number * high_hz < sample_rate_hz / 2
        ],
        dtype=np.int32,
    )
    if harmonic_numbers.size == 0:
        raise ValueError("the window/search range contains no observable harmonic modes")

    def fit_at(frequency_hz: float) -> tuple[float, np.ndarray, float]:
        phase = (
            2.0
            * np.pi
            * frequency_hz
            * time_s[:, None]
            * harmonic_numbers[None, :]
        )
        design = np.column_stack(
            (
                window,
                np.cos(phase) * window[:, None],
                np.sin(phase) * window[:, None],
            )
        )
        coefficients, *_ = np.linalg.lstsq(design, weighted, rcond=1e-10)
        residual = weighted - design @ coefficients
        residual_energy = float(residual @ residual)
        return residual_energy, coefficients, float(np.linalg.cond(design))

    grid = np.arange(low_hz, high_hz + coarse_step_hz * 0.5, coarse_step_hz)
    grid = grid[grid <= high_hz]
    coarse_residuals = np.asarray([fit_at(float(candidate))[0] for candidate in grid])
    best_index = int(np.argmin(coarse_residuals))
    best_frequency_hz = float(grid[best_index])
    best_coarse_residual = float(coarse_residuals[best_index])

    separated = np.abs(1200.0 * np.log2(grid / best_frequency_hz)) >= 25.0
    runner_up_residual = (
        float(np.min(coarse_residuals[separated]))
        if np.any(separated)
        else None
    )

    # Refine without turning this research implementation into a costly dense
    # all-frequency scan. The final step is <= 4 mHz for the default grid.
    for step_hz, span_hz in (
        (coarse_step_hz / 5.0, coarse_step_hz),
        (coarse_step_hz / 25.0, coarse_step_hz / 5.0),
        (coarse_step_hz / 125.0, coarse_step_hz / 25.0),
    ):
        local_grid = np.arange(
            max(low_hz, best_frequency_hz - span_hz),
            min(high_hz, best_frequency_hz + span_hz) + step_hz * 0.5,
            step_hz,
        )
        local_residuals = np.asarray(
            [fit_at(float(candidate))[0] for candidate in local_grid]
        )
        best_frequency_hz = float(local_grid[int(np.argmin(local_residuals))])

    residual_energy, coefficients, condition_number = fit_at(best_frequency_hz)
    mode_count = int(harmonic_numbers.size)
    cosine_coefficients = coefficients[1 : 1 + mode_count]
    sine_coefficients = coefficients[1 + mode_count :]
    amplitudes = np.hypot(cosine_coefficients, sine_coefficients)
    # x = A*cos(k*phase + phase_offset)
    phases = np.arctan2(-sine_coefficients, cosine_coefficients)
    explained_energy = float(np.clip(1.0 - residual_energy / total_energy, 0.0, 1.0))
    ambiguity_ratio = (
        runner_up_residual / max(best_coarse_residual, 1e-18)
        if runner_up_residual is not None
        else None
    )

    return {
        "frequency_hz": best_frequency_hz,
        "harmonic_numbers": harmonic_numbers.tolist(),
        "harmonic_amplitudes": amplitudes.tolist(),
        "harmonic_phases_rad": phases.tolist(),
        "residual_rms": math.sqrt(
            residual_energy / max(float(np.sum(window**2)), 1.0)
        ),
        "explained_energy": explained_energy,
        "ambiguity_ratio": ambiguity_ratio,
        "condition_number": condition_number,
        "well_conditioned": condition_number <= 100.0,
        "frequency_ambiguous": ambiguity_ratio is not None and ambiguity_ratio <= 1.15,
        "sample_count": int(centered.size),
        "window_ms": duration_s * 1000.0,
        "minimum_observed_cycles": minimum_observed_cycles,
        "evidence_class": "synthetic_harmonic_model_fit",
    }


def absolute_cents_error(estimated_hz: float, reference_hz: float) -> float:
    """Return absolute pitch error in cents."""
    if estimated_hz <= 0 or reference_hz <= 0:
        raise ValueError("frequencies must be positive")
    return abs(1200.0 * math.log2(estimated_hz / reference_hz))
