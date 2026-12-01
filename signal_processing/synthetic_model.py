"""Deterministic string, Hall-sensor, analog-front-end, and ADC models.

This is a host-side research model, not embedded firmware or a component-level
SPICE replacement. Parameters are explicit so that no obsolete PCB values are
silently treated as selected hardware.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class HarmonicMode:
    """One damped harmonic mode of a vibrating string."""

    order: int
    amplitude: float
    phase_rad: float = 0.0
    decay_rate_s: float = 0.0

    def __post_init__(self) -> None:
        if self.order < 1:
            raise ValueError("harmonic order must be >= 1")
        if not math.isfinite(self.amplitude) or self.amplitude < 0:
            raise ValueError("harmonic amplitude must be finite and non-negative")
        if not math.isfinite(self.phase_rad):
            raise ValueError("harmonic phase must be finite")
        if not math.isfinite(self.decay_rate_s) or self.decay_rate_s < 0:
            raise ValueError("decay rate must be finite and non-negative")


@dataclass(frozen=True)
class StringOscillator:
    """A stateful idealized string oscillator with a harmonic modal spectrum.

    The frequency is the unmodulated fundamental at the start of this state.
    Frequency rate models a linear bend/glide. Sinusoidal vibrato is integrated
    into phase, rather than applied as a frequency-independent phase offset.
    """

    frequency_hz: float
    phase_rad: float = 0.0
    frequency_rate_hz_s: float = 0.0
    modes: tuple[HarmonicMode, ...] = (HarmonicMode(1, 1.0),)
    vibrato_depth_hz: float = 0.0
    vibrato_rate_hz: float = 0.0
    vibrato_phase_rad: float = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.frequency_hz) or self.frequency_hz <= 0:
            raise ValueError("frequency_hz must be finite and positive")
        if not math.isfinite(self.phase_rad):
            raise ValueError("phase_rad must be finite")
        if not math.isfinite(self.frequency_rate_hz_s):
            raise ValueError("frequency_rate_hz_s must be finite")
        if not self.modes:
            raise ValueError("at least one harmonic mode is required")
        if len({mode.order for mode in self.modes}) != len(self.modes):
            raise ValueError("harmonic orders must be unique")
        if not math.isfinite(self.vibrato_depth_hz) or self.vibrato_depth_hz < 0:
            raise ValueError("vibrato_depth_hz must be finite and non-negative")
        if not math.isfinite(self.vibrato_rate_hz) or self.vibrato_rate_hz < 0:
            raise ValueError("vibrato_rate_hz must be finite and non-negative")
        if not math.isfinite(self.vibrato_phase_rad):
            raise ValueError("vibrato_phase_rad must be finite")

    def instantaneous_frequency(self, time_s: np.ndarray | float) -> np.ndarray:
        time = np.asarray(time_s, dtype=np.float64)
        vibrato = self.vibrato_depth_hz * np.sin(
            2.0 * np.pi * self.vibrato_rate_hz * time + self.vibrato_phase_rad
        )
        return self.frequency_hz + self.frequency_rate_hz_s * time + vibrato

    def phase_at(self, time_s: np.ndarray | float) -> np.ndarray:
        time = np.asarray(time_s, dtype=np.float64)
        cycles = self.frequency_hz * time + 0.5 * self.frequency_rate_hz_s * time**2
        if self.vibrato_rate_hz > 0 and self.vibrato_depth_hz > 0:
            omega = 2.0 * np.pi * self.vibrato_rate_hz
            cycles += self.vibrato_depth_hz * (
                np.cos(self.vibrato_phase_rad)
                - np.cos(omega * time + self.vibrato_phase_rad)
            ) / omega
        return self.phase_rad + 2.0 * np.pi * cycles

    def render(self, sample_rate_hz: int, sample_count: int) -> np.ndarray:
        """Render sample_count samples beginning at this oscillator state."""
        if sample_rate_hz <= 0 or sample_count < 0:
            raise ValueError("sample rate must be positive and sample count non-negative")
        time = np.arange(sample_count, dtype=np.float64) / float(sample_rate_hz)
        phase = self.phase_at(time)
        signal = np.zeros(sample_count, dtype=np.float64)
        for mode in self.modes:
            envelope = mode.amplitude * np.exp(-mode.decay_rate_s * time)
            signal += envelope * np.sin(mode.order * phase + mode.phase_rad)
        return signal

    def advance(self, duration_s: float) -> "StringOscillator":
        """Return the exactly advanced state, including phase and modal decay."""
        if not math.isfinite(duration_s) or duration_s < 0:
            raise ValueError("duration_s must be finite and non-negative")
        end_phase = float(self.phase_at(duration_s))
        end_frequency = self.frequency_hz + self.frequency_rate_hz_s * duration_s
        modes = tuple(
            HarmonicMode(
                order=mode.order,
                amplitude=mode.amplitude * math.exp(-mode.decay_rate_s * duration_s),
                phase_rad=mode.phase_rad,
                decay_rate_s=mode.decay_rate_s,
            )
            for mode in self.modes
        )
        return StringOscillator(
            frequency_hz=end_frequency,
            phase_rad=end_phase,
            frequency_rate_hz_s=self.frequency_rate_hz_s,
            modes=modes,
            vibrato_depth_hz=self.vibrato_depth_hz,
            vibrato_rate_hz=self.vibrato_rate_hz,
            vibrato_phase_rad=(
                self.vibrato_phase_rad + 2.0 * np.pi * self.vibrato_rate_hz * duration_s
            ),
        )


@dataclass(frozen=True)
class HallSensorModel:
    """Linear Hall sensor transfer model; field is perpendicular to the die."""

    supply_v: float = 3.3
    sensitivity_v_per_mt: float = 0.030
    zero_field_fraction: float = 0.5
    linear_field_limit_mt: float = 44.0

    def __post_init__(self) -> None:
        if self.supply_v <= 0 or self.sensitivity_v_per_mt <= 0:
            raise ValueError("sensor supply and sensitivity must be positive")
        if not 0.0 < self.zero_field_fraction < 1.0:
            raise ValueError("zero-field output fraction must be between zero and one")
        if self.linear_field_limit_mt <= 0:
            raise ValueError("linear field limit must be positive")

    def convert(self, field_mt: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return ideal output voltage and a per-sample in-linear-range mask."""
        field = np.asarray(field_mt, dtype=np.float64)
        voltage = self.supply_v * self.zero_field_fraction + self.sensitivity_v_per_mt * field
        in_range = np.abs(field) <= self.linear_field_limit_mt
        return voltage, in_range


@dataclass(frozen=True)
class AnalogFrontEndModel:
    """Parameterized first-order AC-coupling and anti-alias response.

    Corner frequencies and gain are experiment inputs, not component choices.
    The model intentionally abstracts topology into transfer-function corners;
    detailed component validation remains an ngspice/schematic task.
    """

    highpass_hz: float = 0.5
    lowpass_hz: float = 8_000.0
    gain: float = 1.0

    def __post_init__(self) -> None:
        if self.highpass_hz <= 0 or self.lowpass_hz <= 0 or self.gain <= 0:
            raise ValueError("filter corners and gain must be positive")

    def process(self, signals: np.ndarray, sample_rate_hz: int) -> np.ndarray:
        data = np.asarray(signals, dtype=np.float64)
        if data.ndim == 1:
            data = data[np.newaxis, :]
            squeeze = True
        elif data.ndim == 2:
            squeeze = False
        else:
            raise ValueError("signals must be a 1D or 2D array")
        if sample_rate_hz <= 0:
            raise ValueError("sample rate must be positive")
        if self.lowpass_hz >= sample_rate_hz / 2:
            raise ValueError("lowpass corner must be below Nyquist")

        hp_alpha = math.exp(-2.0 * math.pi * self.highpass_hz / sample_rate_hz)
        lp_alpha = math.exp(-2.0 * math.pi * self.lowpass_hz / sample_rate_hz)
        output = np.empty_like(data)
        for channel in range(data.shape[0]):
            previous_input = 0.0
            previous_highpass = 0.0
            previous_lowpass = 0.0
            for index, current in enumerate(data[channel]):
                highpass = hp_alpha * (previous_highpass + current - previous_input)
                lowpass = lp_alpha * previous_lowpass + (1.0 - lp_alpha) * highpass
                output[channel, index] = self.gain * lowpass
                previous_input = current
                previous_highpass = highpass
                previous_lowpass = lowpass
        return output[0] if squeeze else output


@dataclass(frozen=True)
class ADCModel:
    """Ideal signed ADC quantizer; noise and filter delay are modeled separately."""

    full_scale_v: float = 1.2
    resolution_bits: int = 24

    def __post_init__(self) -> None:
        if self.full_scale_v <= 0:
            raise ValueError("full_scale_v must be positive")
        if not 2 <= self.resolution_bits <= 32:
            raise ValueError("resolution_bits must be between 2 and 32")

    def quantize(self, voltage: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        values = np.asarray(voltage, dtype=np.float64)
        scale = 1 << (self.resolution_bits - 1)
        minimum = -scale
        maximum = scale - 1
        clipped = np.abs(values) >= self.full_scale_v
        unbounded = np.rint(values / self.full_scale_v * scale)
        codes = np.clip(unbounded, minimum, maximum).astype(np.int64)
        reconstructed = codes.astype(np.float64) * self.full_scale_v / scale
        return codes, reconstructed, clipped


def adjacent_sensor_mixing_matrix(coupling: float = 0.075) -> np.ndarray:
    """Return a 9-sensor by 7-string linear coupling matrix.

    Sensor positions 1..7 are the seven string channels. Positions 0 and 8
    are outer reference sensors. Adjacent-string leakage is an explicit test
    parameter, not a measured coupling value.
    """
    if not 0.0 <= coupling < 1.0:
        raise ValueError("coupling must be in [0, 1)")
    matrix = np.zeros((9, 7), dtype=np.float64)
    for string_index in range(7):
        sensor_index = string_index + 1
        matrix[sensor_index, string_index] = 1.0
        if sensor_index - 1 >= 0:
            matrix[sensor_index - 1, string_index] = coupling
        if sensor_index + 1 < 9:
            matrix[sensor_index + 1, string_index] = coupling
    return matrix


@dataclass(frozen=True)
class CaptureResult:
    string_signals: np.ndarray
    mixing_matrix: np.ndarray
    magnetic_field_mt: np.ndarray
    hall_voltage_v: np.ndarray
    conditioned_voltage_v: np.ndarray
    adc_codes: np.ndarray
    adc_voltage_v: np.ndarray
    hall_in_linear_range: np.ndarray
    adc_clipped: np.ndarray


def simulate_capture(
    oscillators: Sequence[StringOscillator],
    sample_rate_hz: int = 32_000,
    sample_count: int = 4_096,
    *,
    sensor: HallSensorModel | None = None,
    front_end: AnalogFrontEndModel | None = None,
    adc: ADCModel | None = None,
    adjacent_coupling: float = 0.075,
    ambient_field_mt: np.ndarray | float = 0.0,
    input_noise_rms_v: float = 0.0,
    random_seed: int = 1,
) -> CaptureResult:
    """Simulate seven strings through a nine-sensor/AFE/ADC signal chain.

    Oscillator outputs are interpreted as magnetic-field modulation in mT.
    Ambient field is added to each sensor observation before the Hall transfer.
    A common-mode ambient term therefore appears in both outer reference
    sensors and in the seven string channels.
    """
    if len(oscillators) != 7:
        raise ValueError("exactly seven string oscillators are required")
    if sample_rate_hz <= 0 or sample_count < 1:
        raise ValueError("sample rate and sample count must be positive")
    if input_noise_rms_v < 0 or not math.isfinite(input_noise_rms_v):
        raise ValueError("input_noise_rms_v must be finite and non-negative")

    sensor_model = sensor or HallSensorModel()
    front_end_model = front_end or AnalogFrontEndModel()
    adc_model = adc or ADCModel()
    strings = np.vstack([osc.render(sample_rate_hz, sample_count) for osc in oscillators])
    mixing = adjacent_sensor_mixing_matrix(adjacent_coupling)
    fields = mixing @ strings
    ambient = np.asarray(ambient_field_mt, dtype=np.float64)
    if ambient.ndim == 0:
        fields += float(ambient)
    elif ambient.shape == (sample_count,):
        fields += ambient[np.newaxis, :]
    else:
        raise ValueError("ambient_field_mt must be scalar or one value per sample")

    hall_voltage, hall_in_range = sensor_model.convert(fields)
    vcm = sensor_model.supply_v * sensor_model.zero_field_fraction
    differential = hall_voltage - vcm
    conditioned = front_end_model.process(differential, sample_rate_hz)
    if input_noise_rms_v:
        rng = np.random.default_rng(random_seed)
        conditioned = conditioned + rng.normal(0.0, input_noise_rms_v, conditioned.shape)
    codes, reconstructed, clipped = adc_model.quantize(conditioned)
    return CaptureResult(
        string_signals=strings,
        mixing_matrix=mixing,
        magnetic_field_mt=fields,
        hall_voltage_v=hall_voltage,
        conditioned_voltage_v=conditioned,
        adc_codes=codes,
        adc_voltage_v=reconstructed,
        hall_in_linear_range=hall_in_range,
        adc_clipped=clipped,
    )
