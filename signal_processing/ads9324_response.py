"""Shared offline ADS9324 magnitude/delay response helpers.

The TI ADS9324 publishes typical low-bandwidth magnitude plots and a separate
6.2 us typical phase-delay value, but no frequency-resolved phase response.
This module reuses the Stage 2 digitized magnitude-only operation and applies
the scalar bulk delay separately. It is not a causal streaming ADC filter.
"""
from __future__ import annotations

import math

import numpy as np

from stage2_model import (
    ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S,
    Stage2AnalogPath,
    _apply_ads9324_low_bandwidth_magnitude,
    _apply_fractional_delay,
)

DEFAULT_POSTPROCESS_SAMPLE_RATE_HZ = 1_000_000


def apply_ads9324_typical_response_offline(
    time_s: np.ndarray,
    voltage_v: np.ndarray,
    *,
    sample_rate_hz: int = DEFAULT_POSTPROCESS_SAMPLE_RATE_HZ,
    path: Stage2AnalogPath | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Resample ngspice's variable-step trace and apply TI magnitude + bulk delay.

    ngspice transient output uses an adaptive time grid. The sampled Stage 2
    magnitude model operates on a uniform grid, so this routine linearly
    resamples first, applies the exact shared digitized magnitude curve, then
    applies the separately specified scalar bulk delay. The output is an
    offline synthetic comparison, not a physical ADC output reconstruction.
    """
    time = np.asarray(time_s, dtype=np.float64)
    signal = np.asarray(voltage_v, dtype=np.float64)
    if time.ndim != 1 or signal.ndim != 1 or time.shape != signal.shape:
        raise ValueError("time and voltage must be matching one-dimensional arrays")
    if time.size < 2 or not np.all(np.isfinite(time)) or not np.all(np.isfinite(signal)):
        raise ValueError("time and voltage must contain at least two finite samples")
    if np.any(np.diff(time) <= 0.0):
        raise ValueError("time samples must be strictly increasing")
    if not isinstance(sample_rate_hz, int) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be a positive integer")
    duration_s = float(time[-1] - time[0])
    sample_count = int(math.floor(duration_s * sample_rate_hz)) + 1
    if sample_count < 2:
        raise ValueError("transient is too short for the requested resampling rate")
    uniform_time = np.arange(sample_count, dtype=np.float64) / sample_rate_hz
    source_time = uniform_time + float(time[0])
    uniform_signal = np.interp(source_time, time, signal)

    response_path = path or Stage2AnalogPath()
    magnitude_only = _apply_ads9324_low_bandwidth_magnitude(
        uniform_signal,
        sample_rate_hz,
        response_path,
    )
    delayed = _apply_fractional_delay(
        magnitude_only,
        ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S,
        sample_rate_hz,
    )
    return uniform_time, delayed
