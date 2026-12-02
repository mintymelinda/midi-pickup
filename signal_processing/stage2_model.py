"""Stage 2 deterministic guitar-string and nine-channel Hall observation model.

The model is deliberately parameterized and evidence-labelled. It contains an
idealized plucked-string source, a tunable spatial response proxy, DRV5055 A2/A3/A4
datasheet parameter sets, per-channel stress variations, and a sampled model of
the Stage 1 Hall/RC/ADS9324 signal path.

It is not a magnetostatic field solver, vendor macromodel, SPICE replacement,
bench measurement, or embedded implementation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import math
from typing import Sequence

import numpy as np

from magnetic_temperature import (
    MagnetThermalScenario,
    TemperatureResponse,
    evaluate_temperature_response,
)
from magnetic_temperature import build_temperature_compensation_sweep


# TI DRV5055 Rev C values at VCC=5 V and TA=25 C. The linear ranges are the
# minimum linear magnetic sensing ranges identified by the datasheet footnote.
DRV5055_PROPAGATION_DELAY_TYPICAL_S = 10e-6
DRV5055_SUPPLY_MIN_V = 4.5
DRV5055_SUPPLY_MAX_V = 5.5
DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN = -0.025
DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX = 0.025
DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL = 0.002

# Reproducible Stage 2 study fixture and capture settings.
STAGE2_CAPTURE_SAMPLE_RATE_HZ = 96_000
STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT = 24_000
STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT = 4_800
STAGE2_RANDOM_SEED = 20_261_201
STAGE2_DEFAULT_RANDOM_SEED = 1
STAGE2_NOISE_INTEGRATION_POINTS = 16_385
STAGE2_REPORT_DECIMAL_PLACES = 12
STAGE2_CHANNEL_VARIATION_SEED = 0x5055
STAGE2_NOMINAL_STATIC_BIAS_MT = 8.0
STAGE2_NOMINAL_AMBIENT_FIELD_MT = 0.10
STAGE2_CALIBRATION_SAMPLE_COUNT = 512

# Named deterministic seven-string reference fixture. These values are a
# repeatable engineering chord, not a measured instrument distribution.
STAGE2_REFERENCE_STRING_FREQUENCIES_HZ = (
    61.735, 82.407, 110.0, 146.832, 195.998, 246.942, 329.628,
)
STAGE2_REFERENCE_PLUCK_POSITIONS_FRACTION = (
    0.18, 0.22, 0.25, 0.30, 0.16, 0.20, 0.28,
)
STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT = (
    0.42, 0.38, 0.35, 0.33, 0.30, 0.28, 0.25,
)
STAGE2_REFERENCE_PLUCK_ONSET_BASE_S = 0.010
STAGE2_REFERENCE_PLUCK_ONSET_STEP_S_PER_STRING = 0.0007
STAGE2_REFERENCE_PLUCK_ATTACK_BASE_S = 0.0008
STAGE2_REFERENCE_PLUCK_ATTACK_STEP_S_PER_STRING = 0.0001
STAGE2_REFERENCE_PLUCK_DECAY_BASE_S = 0.65
STAGE2_REFERENCE_PLUCK_DECAY_STEP_S_PER_STRING = 0.025
STAGE2_REFERENCE_HIGH_HARMONIC_DAMPING = 0.035
STAGE2_REFERENCE_MUTE_TIME_S = 0.22
STAGE2_REFERENCE_MUTE_DAMPING_TIME_S = 0.010
STAGE2_REFERENCE_PHASE_STEP_RAD_PER_STRING = 0.17
STAGE2_REFERENCE_FREQUENCY_RATE_HZ_PER_S = 0.0
STAGE2_REFERENCE_HARMONIC_COUNT = 8
STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS = (0.90, 1.10)
STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S = (0.0, 2.0e-6)
STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS = (0.80, 1.20)
STAGE2_ZERO_STATIC_BIAS_MT = 0.0
STAGE2_ZERO_AMBIENT_FIELD_MT = 0.0
STAGE2_ZERO_STRING_EXCITATION_MT = 0.0
STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION = 0.0

# Named deterministic frequency/sample-rate grids used by Stage 2 studies.
STAGE2_ADS9324_INPUT_LOAD_ANALYSIS_FREQUENCIES_HZ = (
    1_000.0, 8_000.0, 20_000.0, 48_000.0,
)
STAGE2_AFE_FREQUENCY_RESPONSE_ANALYSIS_FREQUENCIES_HZ = (
    1_000.0, 8_000.0, 12_000.0, 20_000.0, 48_000.0,
)
STAGE2_ADC_CAPTURE_RATE_COMPARISON_HZ = (64_000, 96_000, 128_000)
STAGE2_ADC_CAPTURE_RATE_COMPARISON_FREQUENCIES_HZ = (
    1_000.0, 8_000.0, 12_000.0, 20_000.0, 25_500.0,
    30_000.0, 40_000.0, 48_000.0, 64_000.0,
)
STAGE2_PICKUP_REFERENCE_TYPICAL_LOW_GAUSS = 60.0
STAGE2_PICKUP_REFERENCE_TYPICAL_HIGH_GAUSS = 100.0
STAGE2_PICKUP_REFERENCE_HIGHEST_OBSERVED_GAUSS = 150.0

# Explicit deterministic analysis grids and Stage 1 monitor/matching values.
# These are study/circuit assumptions and sensitivities, not measured hardware
# tolerances or production distributions.
STAGE2_FIELD_ENVELOPE_CANDIDATES_MT = (
    6.0, 8.0, 10.0, 15.0, 18.0, 27.0, 36.0, 40.0,
    42.0, 60.0, 84.0, 85.0, 100.0, 169.0,
)
STAGE2_SUPPLY_CORNER_VALUES_V = (4.5, 5.0, 5.5)
STAGE2_HEADROOM_SUPPLY_VALUES_V = (4.5, 5.5)
STAGE2_BIPOLAR_FIELD_POLARITIES = (-1, 1)
STAGE2_HEADROOM_FIELD_LIMIT_MT = 42.0
STAGE2_STRING_AMPLITUDE_STRESS_SCALES = (0.5, 1.0, 2.0)
STAGE2_SPATIAL_SIGMA_SWEEP_PITCH_FRACTIONS = (0.25, 0.35, 0.45, 0.55, 0.75)
STAGE2_HALL_SOURCE_RESISTANCE_ANALYSIS_POINTS_OHM = (
    0.0, 50.0, 100.0, 150.0, 200.0, 300.0,
)
STAGE2_MATCHING_RESISTOR_TOLERANCE_SCALES = (0.99, 1.0, 1.01)
STAGE2_HALL_NEGATIVE_MATCH_RESISTANCE_OHM = 1_470.0
STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM = 10_000.0
STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM = 10_000.0
STAGE2_AIN10_NEGATIVE_MATCH_RESISTANCE_OHM = 4_990.0

# Fixed Stage 2 observation architecture.
STAGE2_STRING_COUNT = 7
STAGE2_OUTER_REFERENCE_SENSOR_COUNT = 2
STAGE2_SENSOR_OBSERVATION_COUNT = (
    STAGE2_STRING_COUNT + STAGE2_OUTER_REFERENCE_SENSOR_COUNT
)
STAGE2_AIN10_ADC_CHANNEL_INDEX = STAGE2_SENSOR_OBSERVATION_COUNT
STAGE2_ACTIVE_ADC_CHANNEL_COUNT = (
    STAGE2_SENSOR_OBSERVATION_COUNT + 1
)  # nine Hall observations plus the AIN10 sensor-rail monitor

# Synthetic calibration and reference-based magnetic envelope.
STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT = (0.0, 10.0)
STAGE2_CALIBRATION_REFERENCE_SUPPLY_V = 5.0
STAGE2_MAGNETIC_FIELD_WORKING_REFERENCE_RANGE_MT = (6.0, 10.0)
STAGE2_MAGNETIC_FIELD_HIGHER_REFERENCE_STRESS_MT = 15.0
STAGE2_CONSERVATIVE_SENSOR_HEADROOM_STRESS_MT = 36.0

# Numerical guard tolerances and exact unit conversion, not sensor parameters.
STAGE2_ADC_RESPONSE_FFT_MINIMUM_PADDING_SAMPLES = 256
STAGE2_ADC_RESPONSE_FFT_PADDING_SECONDS = 0.010
STAGE2_SUPPLY_REFERENCE_EQUALITY_TOLERANCE_V = 1.0e-12
STAGE2_MODAL_SHAPE_ZERO_EPSILON = 1.0e-14
STAGE2_NYQUIST_FREQUENCY_TOLERANCE_HZ = 1.0e-9
CELSIUS_ABSOLUTE_ZERO_C = -273.15

_DRV5055_VARIANTS = {
    "A2": {
        "sensitivity_v_per_mt": 0.050,
        "sensitivity_min_v_per_mt": 0.0475,
        "sensitivity_max_v_per_mt": 0.0525,
        "linear_field_range_mt_minimum_at_25c": 42.0,
        "output_noise_pp_mv_typical": 6.0,
    },
    "A3": {
        "sensitivity_v_per_mt": 0.025,
        "sensitivity_min_v_per_mt": 0.0238,
        "sensitivity_max_v_per_mt": 0.0262,
        "linear_field_range_mt_minimum_at_25c": 85.0,
        "output_noise_pp_mv_typical": 3.0,
    },
    "A4": {
        "sensitivity_v_per_mt": 0.0125,
        "sensitivity_min_v_per_mt": 0.0119,
        "sensitivity_max_v_per_mt": 0.0132,
        "linear_field_range_mt_minimum_at_25c": 169.0,
        "output_noise_pp_mv_typical": 1.5,
    },
}


@dataclass(frozen=True)
class DRV5055Variant:
    """Datasheet-bounded model parameters for one 5 V DRV5055 A variant."""

    name: str
    sensitivity_v_per_mt: float
    sensitivity_min_v_per_mt: float
    sensitivity_max_v_per_mt: float
    linear_field_range_mt_minimum_at_25c: float
    output_noise_pp_mv_typical: float
    supply_nominal_v: float = 5.0
    quiescent_min_v_at_5v_25c: float = 2.43
    quiescent_typical_v_at_5v: float = 2.50
    quiescent_max_v_at_5v_25c: float = 2.57
    bandwidth_hz_typical: float = 20_000.0
    propagation_delay_s_typical: float = DRV5055_PROPAGATION_DELAY_TYPICAL_S
    input_noise_density_mt_sqrt_hz_typical: float = 0.000130
    integrated_input_noise_pp_mt_typical: float = 0.12
    output_min_v: float = 0.2
    output_headroom_v: float = 0.2
    supply_current_typical_ma_table: float = 3.0
    supply_current_maximum_ma_table: float = 5.0
    supply_current_typical_ma_graph_near_25c: float = 6.1

    def __post_init__(self) -> None:
        if self.name not in _DRV5055_VARIANTS:
            raise ValueError("DRV5055 variant must be A2, A3 or A4")
        positive = (
            self.sensitivity_v_per_mt,
            self.sensitivity_min_v_per_mt,
            self.sensitivity_max_v_per_mt,
            self.linear_field_range_mt_minimum_at_25c,
            self.bandwidth_hz_typical,
            self.propagation_delay_s_typical,
            self.input_noise_density_mt_sqrt_hz_typical,
            self.integrated_input_noise_pp_mt_typical,
            self.supply_nominal_v,
        )
        if any(not math.isfinite(value) or value <= 0 for value in positive):
            raise ValueError("DRV5055 parameters must be finite and positive")
        if not (
            self.sensitivity_min_v_per_mt
            <= self.sensitivity_v_per_mt
            <= self.sensitivity_max_v_per_mt
        ):
            raise ValueError("typical sensitivity must be inside its min/max bounds")

    @property
    def sensitivity_tolerance_fraction_min(self) -> float:
        return self.sensitivity_min_v_per_mt / self.sensitivity_v_per_mt - 1.0

    @property
    def sensitivity_tolerance_fraction_max(self) -> float:
        return self.sensitivity_max_v_per_mt / self.sensitivity_v_per_mt - 1.0

    @property
    def quiescent_ratio_min_at_25c(self) -> float:
        return self.quiescent_min_v_at_5v_25c / self.supply_nominal_v

    @property
    def quiescent_ratio_max_at_25c(self) -> float:
        return self.quiescent_max_v_at_5v_25c / self.supply_nominal_v

    @property
    def hall_noise_rms_mt_from_20khz_density(self) -> float:
        """RMS implied by TI's 130 nT/√Hz × √20 kHz expression."""
        return self.input_noise_density_mt_sqrt_hz_typical * math.sqrt(
            self.bandwidth_hz_typical
        )

    def output_bounds_for_field(self, field_limit_mt: float) -> tuple[float, float]:
        if not math.isfinite(field_limit_mt) or field_limit_mt < 0:
            raise ValueError("field_limit_mt must be finite and non-negative")
        low = (
            self.quiescent_min_v_at_5v_25c
            - self.sensitivity_max_v_per_mt * field_limit_mt
        )
        high = (
            self.quiescent_max_v_at_5v_25c
            + self.sensitivity_max_v_per_mt * field_limit_mt
        )
        return low, high


def drv5055_variant(name: str = "A2") -> DRV5055Variant:
    """Return a DRV5055A2/A3/A4 model with TI Rev C 5 V, 25 °C parameters."""
    key = name.upper()
    if key not in _DRV5055_VARIANTS:
        raise ValueError("variant must be A2, A3 or A4")
    return DRV5055Variant(name=key, **_DRV5055_VARIANTS[key])


@dataclass(frozen=True)
class PluckEvent:
    """One idealized pluck excitation applied to a physical string.

    For an ideal flexible string displaced by a point pluck, the modal
    displacement coefficient is proportional to sin(n*pi*x/L)/n². The
    normalized coefficient below uses that shape. Attack and decay constants
    are scenario inputs, not measurements of a particular guitar.
    """

    onset_s: float = 0.010
    amplitude_mt: float = 0.45
    pluck_position_fraction: float = 0.23
    attack_time_s: float = 0.001
    decay_time_s: float = 0.65
    high_harmonic_damping: float = 0.035

    def __post_init__(self) -> None:
        if not math.isfinite(self.onset_s) or self.onset_s < 0:
            raise ValueError("pluck onset must be finite and non-negative")
        if not math.isfinite(self.amplitude_mt) or self.amplitude_mt < 0:
            raise ValueError("pluck amplitude must be finite and non-negative")
        if not 0.0 < self.pluck_position_fraction < 1.0:
            raise ValueError("pluck position must be strictly inside the string")
        if not math.isfinite(self.attack_time_s) or self.attack_time_s <= 0:
            raise ValueError("attack_time_s must be finite and positive")
        if not math.isfinite(self.decay_time_s) or self.decay_time_s <= 0:
            raise ValueError("decay_time_s must be finite and positive")
        if (
            not math.isfinite(self.high_harmonic_damping)
            or self.high_harmonic_damping < 0
        ):
            raise ValueError("high_harmonic_damping must be finite and non-negative")


@dataclass(frozen=True)
class MuteEvent:
    """A physical mute/release event represented by an exponential damping ramp."""

    time_s: float
    damping_time_s: float = 0.008

    def __post_init__(self) -> None:
        if not math.isfinite(self.time_s) or self.time_s < 0:
            raise ValueError("mute time must be finite and non-negative")
        if not math.isfinite(self.damping_time_s) or self.damping_time_s <= 0:
            raise ValueError("mute damping time must be finite and positive")


@dataclass(frozen=True)
class StringScenario:
    """One physical string's pitch trajectory and pluck/mute event sequence."""

    frequency_hz: float
    phase_rad: float = 0.0
    frequency_rate_hz_s: float = 0.0
    vibrato_depth_hz: float = 0.0
    vibrato_rate_hz: float = 0.0
    vibrato_phase_rad: float = 0.0
    harmonic_count: int = 8
    plucks: tuple[PluckEvent, ...] = (PluckEvent(),)
    mutes: tuple[MuteEvent, ...] = ()

    def __post_init__(self) -> None:
        if not math.isfinite(self.frequency_hz) or self.frequency_hz <= 0:
            raise ValueError("string frequency must be finite and positive")
        if not math.isfinite(self.phase_rad):
            raise ValueError("string phase must be finite")
        if not math.isfinite(self.frequency_rate_hz_s):
            raise ValueError("frequency rate must be finite")
        if not math.isfinite(self.vibrato_depth_hz) or self.vibrato_depth_hz < 0:
            raise ValueError("vibrato depth must be finite and non-negative")
        if not math.isfinite(self.vibrato_rate_hz) or self.vibrato_rate_hz < 0:
            raise ValueError("vibrato rate must be finite and non-negative")
        if not math.isfinite(self.vibrato_phase_rad):
            raise ValueError("vibrato phase must be finite")
        if not isinstance(self.harmonic_count, int) or self.harmonic_count < 1:
            raise ValueError("harmonic_count must be a positive integer")
        if not self.plucks and not self.mutes:
            raise ValueError("a string scenario must define a pluck or mute event")

    def phase_at(self, time_s: np.ndarray) -> np.ndarray:
        time = np.asarray(time_s, dtype=np.float64)
        cycles = (
            self.frequency_hz * time
            + 0.5 * self.frequency_rate_hz_s * time**2
        )
        if self.vibrato_depth_hz > 0 and self.vibrato_rate_hz > 0:
            omega = 2.0 * np.pi * self.vibrato_rate_hz
            cycles += self.vibrato_depth_hz * (
                np.cos(self.vibrato_phase_rad)
                - np.cos(omega * time + self.vibrato_phase_rad)
            ) / omega
        return self.phase_rad + 2.0 * np.pi * cycles

    def render(self, sample_rate_hz: int, sample_count: int) -> np.ndarray:
        if sample_rate_hz <= 0 or sample_count < 1:
            raise ValueError("sample rate and sample count must be positive")
        time = np.arange(sample_count, dtype=np.float64) / sample_rate_hz
        phase = self.phase_at(time)
        signal = np.zeros(sample_count, dtype=np.float64)

        for pluck in self.plucks:
            elapsed = time - pluck.onset_s
            active = elapsed >= 0.0
            if not np.any(active) or pluck.amplitude_mt == 0.0:
                continue
            local_time = np.maximum(elapsed, 0.0)
            attack = 1.0 - np.exp(-local_time / pluck.attack_time_s)
            decay = np.exp(-local_time / pluck.decay_time_s)
            envelope = np.where(active, attack * decay, 0.0)
            # A mute damps every excitation already sounding at mute time.
            # A later pluck is a new excitation and must not inherit an earlier
            # mute envelope, otherwise re-articulation is incorrectly silenced.
            for mute in self.mutes:
                if mute.time_s <= pluck.onset_s:
                    continue
                after_mute = np.maximum(time - mute.time_s, 0.0)
                envelope *= np.where(
                    time >= mute.time_s,
                    np.exp(-after_mute / mute.damping_time_s),
                    1.0,
                )

            position = pluck.pluck_position_fraction
            fundamental_shape = abs(math.sin(math.pi * position))
            for order in range(1, self.harmonic_count + 1):
                modal_shape = (
                    math.sin(math.pi * order * position)
                    / (order * order * fundamental_shape)
                )
                if abs(modal_shape) < STAGE2_MODAL_SHAPE_ZERO_EPSILON:
                    continue
                mode_decay = np.exp(
                    -local_time
                    * pluck.high_harmonic_damping
                    * max(order - 1, 0) ** 2
                    / pluck.decay_time_s
                )
                signal += (
                    pluck.amplitude_mt
                    * modal_shape
                    * envelope
                    * mode_decay
                    * np.sin(order * phase)
                )

        return signal


@dataclass(frozen=True)
class SympatheticResonance:
    """A lightly coupled damped mode excited by one or more other strings.

    This is a simplified resonator experiment, not a coupled mechanical string
    or soundboard finite-element model.
    """

    target_string_index: int
    source_string_indices: tuple[int, ...]
    resonance_frequency_hz: float
    coupling: float = 0.025
    decay_time_s: float = 0.30

    def __post_init__(self) -> None:
        if not 0 <= self.target_string_index < STAGE2_STRING_COUNT:
            raise ValueError("target_string_index must be in [0, 6]")
        if (
            not self.source_string_indices
            or any(index < 0 or index >= STAGE2_STRING_COUNT for index in self.source_string_indices)
        ):
            raise ValueError("source_string_indices must contain valid string indices")
        if self.target_string_index in self.source_string_indices:
            raise ValueError("a sympathetic mode cannot excite itself")
        if (
            not math.isfinite(self.resonance_frequency_hz)
            or self.resonance_frequency_hz <= 0
        ):
            raise ValueError("resonance frequency must be finite and positive")
        if not math.isfinite(self.coupling) or self.coupling < 0:
            raise ValueError("sympathetic coupling must be finite and non-negative")
        if not math.isfinite(self.decay_time_s) or self.decay_time_s <= 0:
            raise ValueError("sympathetic decay time must be finite and positive")


def render_string_array(
    scenarios: Sequence[StringScenario],
    sample_rate_hz: int,
    sample_count: int,
    *,
    sympathetic_resonances: Sequence[SympatheticResonance] = (),
) -> np.ndarray:
    """Render seven strings plus optional sympathetic resonator components."""
    if len(scenarios) != STAGE2_STRING_COUNT:
        raise ValueError("exactly seven string scenarios are required")
    if sample_rate_hz <= 0 or sample_count < 1:
        raise ValueError("sample rate and sample count must be positive")
    rendered = np.vstack(
        [scenario.render(sample_rate_hz, sample_count) for scenario in scenarios]
    )
    for resonance in sympathetic_resonances:
        if resonance.resonance_frequency_hz >= sample_rate_hz / 2:
            raise ValueError("sympathetic resonance must be below Nyquist")
        source = np.sum(rendered[list(resonance.source_string_indices)], axis=0)
        radius = math.exp(-1.0 / (resonance.decay_time_s * sample_rate_hz))
        omega = 2.0 * math.pi * resonance.resonance_frequency_hz / sample_rate_hz
        cosine_term = 2.0 * radius * math.cos(omega)
        radius_squared = radius * radius
        numerator = (1.0 - radius) ** 2
        response = np.zeros(sample_count, dtype=np.float64)
        y1 = 0.0
        y2 = 0.0
        for index, value in enumerate(source):
            current = (
                cosine_term * y1
                - radius_squared * y2
                + numerator * float(value)
            )
            response[index] = current
            y2, y1 = y1, current
        rendered[resonance.target_string_index] += resonance.coupling * response
    return rendered


@dataclass(frozen=True)
class SpatialHallArrayModel:
    """Nine observation positions and a tunable spatial sensitivity proxy.

    The default Gaussian kernel is an intentionally simple crosstalk stress
    model. It is not a magnetic-field solution. A measured or FEA-derived 9x7
    response matrix can replace it later without changing the capture API.
    """

    pitch_mm: float = 10.2
    gaussian_sigma_pitch_fraction: float = 0.45
    sensor_positions_mm: tuple[float, ...] | None = None
    string_positions_mm: tuple[float, ...] | None = None
    sensor_axis_cosines: tuple[float, ...] = (1.0,) * STAGE2_SENSOR_OBSERVATION_COUNT
    response_matrix: tuple[tuple[float, ...], ...] | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.pitch_mm) or self.pitch_mm <= 0:
            raise ValueError("pitch_mm must be finite and positive")
        if (
            not math.isfinite(self.gaussian_sigma_pitch_fraction)
            or self.gaussian_sigma_pitch_fraction <= 0
        ):
            raise ValueError("Gaussian width must be finite and positive")
        if len(self.sensor_axis_cosines) != STAGE2_SENSOR_OBSERVATION_COUNT or any(
            not math.isfinite(value) or abs(value) > 1.0
            for value in self.sensor_axis_cosines
        ):
            raise ValueError("sensor_axis_cosines must contain nine values in [-1, 1]")
        if self.sensor_positions_mm is not None and len(self.sensor_positions_mm) != STAGE2_SENSOR_OBSERVATION_COUNT:
            raise ValueError("sensor_positions_mm must contain nine positions")
        if self.string_positions_mm is not None and len(self.string_positions_mm) != STAGE2_STRING_COUNT:
            raise ValueError("string_positions_mm must contain seven positions")
        if self.response_matrix is not None:
            matrix = np.asarray(self.response_matrix, dtype=np.float64)
            if matrix.shape != (STAGE2_SENSOR_OBSERVATION_COUNT, STAGE2_STRING_COUNT) or not np.all(np.isfinite(matrix)):
                raise ValueError("response_matrix must be a finite 9x7 matrix")

    @property
    def sensor_x_mm(self) -> np.ndarray:
        if self.sensor_positions_mm is not None:
            return np.asarray(self.sensor_positions_mm, dtype=np.float64)
        return np.arange(STAGE2_SENSOR_OBSERVATION_COUNT, dtype=np.float64) * self.pitch_mm

    @property
    def string_x_mm(self) -> np.ndarray:
        if self.string_positions_mm is not None:
            return np.asarray(self.string_positions_mm, dtype=np.float64)
        return np.arange(1, STAGE2_STRING_COUNT + 1, dtype=np.float64) * self.pitch_mm

    def sensitivity_matrix(self) -> np.ndarray:
        """Return sensors × strings spatial observation coefficients."""
        if self.response_matrix is not None:
            matrix = np.asarray(self.response_matrix, dtype=np.float64).copy()
        else:
            sigma_mm = self.gaussian_sigma_pitch_fraction * self.pitch_mm
            distance = self.sensor_x_mm[:, None] - self.string_x_mm[None, :]
            matrix = np.exp(-0.5 * (distance / sigma_mm) ** 2)
            column_peaks = np.max(np.abs(matrix), axis=0)
            matrix = matrix / np.where(column_peaks > 0, column_peaks, 1.0)
        return matrix * np.asarray(self.sensor_axis_cosines)[:, None]


@dataclass(frozen=True)
class HallChannelVariation:
    """One channel's deterministic stress values around a common sensor variant."""

    quiescent_fraction: float = 0.5
    sensitivity_scale: float = 1.0
    bandwidth_scale: float = 1.0
    extra_delay_s: float = 0.0
    noise_density_scale: float = 1.0

    def __post_init__(self) -> None:
        values = (
            self.quiescent_fraction,
            self.sensitivity_scale,
            self.bandwidth_scale,
            self.extra_delay_s,
            self.noise_density_scale,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("channel variation values must be finite")
        if not 0.0 < self.quiescent_fraction < 1.0:
            raise ValueError("quiescent fraction must be between zero and one")
        if self.sensitivity_scale <= 0 or self.bandwidth_scale <= 0:
            raise ValueError("sensitivity and bandwidth scale must be positive")
        if self.extra_delay_s < 0 or self.noise_density_scale < 0:
            raise ValueError("delay and noise scale must be non-negative")


def generate_channel_variations(
    variant: DRV5055Variant,
    *,
    channel_count: int = STAGE2_SENSOR_OBSERVATION_COUNT,
    seed: int = STAGE2_CHANNEL_VARIATION_SEED,
    bandwidth_scale_bounds: tuple[float, float] = STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS,
    extra_delay_s_bounds: tuple[float, float] = STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S,
    noise_scale_bounds: tuple[float, float] = STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS,
) -> tuple[HallChannelVariation, ...]:
    """Create reproducible corner-stress values; this is not a yield sampler.

    Quiescent and sensitivity bounds are datasheet-derived at 5 V and 25 °C.
    Bandwidth and noise multipliers are engineering stress assumptions.
    extra_delay_s_bounds represents additional channel-to-channel delay spread
    beyond the variant's datasheet 10 µs typical propagation-delay metric.
    """
    if channel_count < 1:
        raise ValueError("channel_count must be positive")
    for lower, upper, name in (
        (*bandwidth_scale_bounds, "bandwidth"),
        (*extra_delay_s_bounds, "delay"),
        (*noise_scale_bounds, "noise"),
    ):
        if (
            not math.isfinite(lower)
            or not math.isfinite(upper)
            or lower < 0
            or upper < lower
            or (name != "delay" and lower <= 0)
        ):
            raise ValueError(f"invalid {name} variation bounds")

    rng = np.random.default_rng(seed)
    q_min = variant.quiescent_ratio_min_at_25c
    q_max = variant.quiescent_ratio_max_at_25c
    s_min = variant.sensitivity_min_v_per_mt / variant.sensitivity_v_per_mt
    s_max = variant.sensitivity_max_v_per_mt / variant.sensitivity_v_per_mt
    return tuple(
        HallChannelVariation(
            quiescent_fraction=float(rng.uniform(q_min, q_max)),
            sensitivity_scale=float(rng.uniform(s_min, s_max)),
            bandwidth_scale=float(rng.uniform(*bandwidth_scale_bounds)),
            extra_delay_s=float(rng.uniform(*extra_delay_s_bounds)),
            noise_density_scale=float(rng.uniform(*noise_scale_bounds)),
        )
        for _ in range(channel_count)
    )


# TI ADS9324 SBASB22, Section 5.5, analog input characteristics.
ADS9324_INPUT_RESISTANCE_MIN_OHM = 800_000.0
ADS9324_INPUT_RESISTANCE_TYP_OHM = 1_000_000.0
ADS9324_INPUT_RESISTANCE_MAX_OHM = 1_200_000.0
ADS9324_INPUT_CAPACITANCE_TYP_F = 10e-12
ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C = 10.0
ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C = 30.0
ADS9324_INPUT_REFERENCE_TEMPERATURE_C = 25.0
ADS9324_OPERATING_TEMPERATURE_RANGE_C = (-40.0, 125.0)
# TI ADS9324 SBASB22, Section 5.5, AC performance — single-ended inputs.
ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB = 85.5
ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB = 87.0
ADS9324_SNR_TEST_LEVEL_DBFS = -0.1
ADS9324_SNR_TEST_FREQUENCY_HZ = 1_000.0
ADS9324_MAX_THROUGHPUT_SPS = 1_000_000
ADS9324_SNR_FULL_SCALE_PEAK_V = 5.0

# Manual graph digitization of TI ADS9324 SBASB22 Rev Dec 2025 Figures 6-32
# (±5 V range trace) and 6-33 (±5 V, 16-channel overlay). Values are rounded
# to 0.1 dB; the published 25.5 kHz / -3 dB anchor is enforced exactly.
# This is a typical-characteristics curve, not a min/max production limit.
ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ = (
    50.0, 100.0, 200.0, 500.0, 1_000.0, 2_000.0, 5_000.0, 10_000.0,
    15_000.0, 20_000.0, 25_500.0, 30_000.0, 40_000.0, 50_000.0,
    75_000.0, 100_000.0, 150_000.0, 200_000.0, 300_000.0, 500_000.0,
)
ADS9324_LOW_BW_RESPONSE_TYPICAL_DB = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.02, -0.10, -0.45, -1.30,
    -3.0, -4.0, -6.3, -8.6, -13.4, -17.0, -21.8, -24.8, -27.4, -29.2,
)
# Approximate visual envelope digitized from the 16 overlapping channel traces
# in Figure 6-33. It is a plot-read envelope, not a guaranteed part tolerance.
ADS9324_LOW_BW_CHANNEL_ENVELOPE_MIN_DB = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.10, -0.20, -0.65, -1.55,
    -3.3, -4.3, -6.7, -9.0, -13.8, -17.4, -22.2, -25.2, -27.8, -29.7,
)
ADS9324_LOW_BW_CHANNEL_ENVELOPE_MAX_DB = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.00, -0.02, -0.25, -1.05,
    -2.7, -3.7, -5.9, -8.2, -13.0, -16.6, -21.4, -24.4, -27.0, -28.7,
)
ADS9324_LOW_BW_DIGITIZATION_UNCERTAINTY_DB = 0.5
ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S = 6.2e-6
BOLTZMANN_CONSTANT_J_PER_K = 1.380649e-23
PASSIVE_RESISTOR_TEMPERATURE_C_DEFAULT = 25.0
ADS9324_QUANTIZER_FULL_SCALE_PEAK_V = 5.0
ADS9324_QUANTIZER_RESOLUTION_BITS = 16


@dataclass(frozen=True)
class Stage2AnalogPath:
    """Stage 1 RC ladder with ADS9324 input loading and digitized response.

    The ADC input resistance is a datasheet-bounded value (0.8–1.2 MΩ,
    1.0 MΩ typical). The 10 pF input capacitance is added at the AINP node.
    A linearized input-impedance temperature coefficient is available as a
    separate stress parameter; do not combine its extreme with the full
    min/max input-resistance corners without checking for double-counting.

    A bilinear transform provides a sampled-time implementation for synthetic
    captures. This remains a reduced signal-path model, not an ADS9324
    internal analog macromodel or a SPICE simulation.
    """

    r1_ohm: float = 680.0
    r2_ohm: float = 680.0
    c1_f: float = 3.3e-9
    c2_f: float = 3.3e-9
    source_resistance_ohm_assumption: float = 100.0
    adc_input_resistance_ohm: float = ADS9324_INPUT_RESISTANCE_TYP_OHM
    adc_input_capacitance_f: float = ADS9324_INPUT_CAPACITANCE_TYP_F
    adc_input_temperature_c: float = ADS9324_INPUT_REFERENCE_TEMPERATURE_C
    adc_input_resistance_drift_ppm_per_c: float = (
        ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C
    )
    # 25.5 kHz is the published typical -3 dB anchor, not a one-pole cutoff.
    adc_low_bandwidth_hz_typical: float = 25_500.0
    adc_low_bandwidth_phase_delay_s_typical: float = (
        ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S
    )
    passive_resistor_temperature_c: float = (
        PASSIVE_RESISTOR_TEMPERATURE_C_DEFAULT
    )

    def __post_init__(self) -> None:
        if min(self.r1_ohm, self.r2_ohm, self.c1_f, self.c2_f) <= 0:
            raise ValueError("RC values must be positive")
        if self.source_resistance_ohm_assumption < 0:
            raise ValueError("source resistance cannot be negative")
        if not (
            ADS9324_INPUT_RESISTANCE_MIN_OHM
            <= self.adc_input_resistance_ohm
            <= ADS9324_INPUT_RESISTANCE_MAX_OHM
        ):
            raise ValueError("ADS9324 input resistance must be within the datasheet 0.8–1.2 MΩ range")
        if (
            not math.isfinite(self.adc_input_capacitance_f)
            or self.adc_input_capacitance_f < 0
        ):
            raise ValueError("ADC input capacitance must be finite and non-negative")
        if not (
            ADS9324_OPERATING_TEMPERATURE_RANGE_C[0]
            <= self.adc_input_temperature_c
            <= ADS9324_OPERATING_TEMPERATURE_RANGE_C[1]
        ):
            raise ValueError("ADS9324 input temperature must be within -40 to 125 °C")
        if not (
            0.0
            <= self.adc_input_resistance_drift_ppm_per_c
            <= ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C
        ):
            raise ValueError("ADS9324 input-resistance drift must be within 0–30 ppm/°C")
        if (
            not math.isfinite(self.adc_low_bandwidth_hz_typical)
            or self.adc_low_bandwidth_hz_typical <= 0
        ):
            raise ValueError("ADC low-bandwidth reference frequency must be positive")
        if (
            not math.isfinite(self.adc_low_bandwidth_phase_delay_s_typical)
            or self.adc_low_bandwidth_phase_delay_s_typical < 0
        ):
            raise ValueError("ADC low-bandwidth phase delay must be finite and non-negative")
        if (
            not math.isfinite(self.passive_resistor_temperature_c)
            or self.passive_resistor_temperature_c <= CELSIUS_ABSOLUTE_ZERO_C
        ):
            raise ValueError("passive resistor temperature must be above absolute zero")

    @property
    def effective_adc_input_resistance_ohm(self) -> float:
        """Linearized R_IN at the requested temperature from its 25 °C value."""
        delta_c = (
            self.adc_input_temperature_c
            - ADS9324_INPUT_REFERENCE_TEMPERATURE_C
        )
        return self.adc_input_resistance_ohm * (
            1.0 + self.adc_input_resistance_drift_ppm_per_c * delta_c / 1e6
        )

    def continuous_coefficients(self) -> tuple[float, float, float, float]:
        """Return D0,D1,D2,K for the passive ladder with ADC R/C loading.

        The ADS9324's AINP input capacitance is lumped to ground at the final
        ladder node. This is the first-order shunt-load approximation of the
        published input capacitance, not an internal converter circuit.
        """
        r1 = self.source_resistance_ohm_assumption + self.r1_ohm
        r2 = self.r2_ohm
        c1 = self.c1_f
        c2 = self.c2_f + self.adc_input_capacitance_f
        g1 = 1.0 / r1
        g2 = 1.0 / r2
        gl = 1.0 / self.effective_adc_input_resistance_ohm
        d0 = g1 * g2 + g1 * gl + g2 * gl
        d1 = (g1 + g2) * c2 + c1 * (g2 + gl)
        d2 = c1 * c2
        return d0, d1, d2, g1 * g2

    def discrete_biquad(self, sample_rate_hz: int) -> tuple[float, ...]:
        if sample_rate_hz <= 0:
            raise ValueError("sample rate must be positive")
        d0, d1, d2, numerator = self.continuous_coefficients()
        twice_fs = 2.0 * sample_rate_hz
        four_fs_squared = twice_fs * twice_fs
        a0 = d0 + twice_fs * d1 + four_fs_squared * d2
        a1 = 2.0 * d0 - 2.0 * four_fs_squared * d2
        a2 = d0 - twice_fs * d1 + four_fs_squared * d2
        b0 = numerator
        b1 = 2.0 * numerator
        b2 = numerator
        return (
            b0 / a0,
            b1 / a0,
            b2 / a0,
            a1 / a0,
            a2 / a0,
        )

    def adc_low_bandwidth_magnitude_db(
        self, frequency_hz: np.ndarray | float
    ) -> np.ndarray:
        """Interpolate TI's digitized typical magnitude curve in log-frequency.

        The table is bounded to 50 Hz–500 kHz. Values below 50 Hz use the
        measured graph's near-DC 0 dB plateau; values above 500 kHz are rejected
        rather than extrapolated beyond the published plot.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        if not np.all(np.isfinite(frequency)) or np.any(frequency < 0.0):
            raise ValueError("frequency must contain finite non-negative values")
        if np.any(frequency > ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ[-1]):
            raise ValueError("frequency exceeds the digitized ADS9324 response range")
        source_frequency = np.asarray(
            ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ, dtype=np.float64
        )
        source_db = np.asarray(ADS9324_LOW_BW_RESPONSE_TYPICAL_DB, dtype=np.float64)
        log_frequency = np.log10(np.maximum(frequency, source_frequency[0]))
        return np.interp(log_frequency, np.log10(source_frequency), source_db)

    def adc_low_bandwidth_channel_envelope_db(
        self, frequency_hz: np.ndarray | float
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return approximate Figure 6-33 channel-overlay min/max traces."""
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        if not np.all(np.isfinite(frequency)) or np.any(frequency < 0.0):
            raise ValueError("frequency must contain finite non-negative values")
        if np.any(frequency > ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ[-1]):
            raise ValueError("frequency exceeds the digitized ADS9324 response range")
        source_frequency = np.asarray(
            ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ, dtype=np.float64
        )
        log_frequency = np.log10(np.maximum(frequency, source_frequency[0]))
        log_source = np.log10(source_frequency)
        lower = np.interp(
            log_frequency, log_source,
            np.asarray(ADS9324_LOW_BW_CHANNEL_ENVELOPE_MIN_DB, dtype=np.float64),
        )
        upper = np.interp(
            log_frequency, log_source,
            np.asarray(ADS9324_LOW_BW_CHANNEL_ENVELOPE_MAX_DB, dtype=np.float64),
        )
        return lower, upper

    def adc_low_bandwidth_noise_sensitivity_db(
        self,
        frequency_hz: np.ndarray | float,
        *,
        response_sensitivity: str = "typical",
    ) -> np.ndarray:
        """Return typical or estimated lower/upper ADC magnitude for noise studies.

        The lower and upper curves use the pointwise Figure 6-33 channel
        envelope, widened by the estimated ±0.5 dB manual digitization error.
        These are sensitivity estimates, not guaranteed device limits or
        single-channel transfer functions.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        if response_sensitivity == "typical":
            return self.adc_low_bandwidth_magnitude_db(frequency)
        lower, upper = self.adc_low_bandwidth_channel_envelope_db(frequency)
        if response_sensitivity == "lower":
            return lower - ADS9324_LOW_BW_DIGITIZATION_UNCERTAINTY_DB
        if response_sensitivity == "upper":
            return upper + ADS9324_LOW_BW_DIGITIZATION_UNCERTAINTY_DB
        raise ValueError("response_sensitivity must be typical, lower or upper")

    def resistor_noise_transfer_responses(
        self,
        frequency_hz: np.ndarray | float,
        *,
        response_sensitivity: str = "typical",
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return R1/R2 Johnson-noise source-to-ADC-input transfer functions.

        R1 noise is modeled as a series source in the input branch (the assumed
        Hall source resistance is noiseless here); R2 noise is modeled in its
        own series branch between the two RC nodes. The ADC input load, passive
        capacitors, digitized ADC magnitude response and scalar phase delay are
        included in both transfer functions.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        if not np.all(np.isfinite(frequency)) or np.any(frequency < 0.0):
            raise ValueError("frequency must contain finite non-negative values")
        r_left = self.source_resistance_ohm_assumption + self.r1_ohm
        g1 = 1.0 / r_left
        g2 = 1.0 / self.r2_ohm
        gl = 1.0 / self.effective_adc_input_resistance_ohm
        c1 = self.c1_f
        c2 = self.c2_f + self.adc_input_capacitance_f
        s = 1j * 2.0 * np.pi * frequency
        d0 = g1 * g2 + g1 * gl + g2 * gl
        d1 = (g1 + g2) * c2 + c1 * (g2 + gl)
        d2 = c1 * c2
        denominator = d0 + d1 * s + d2 * s * s
        h_r1 = g1 * g2 / denominator
        h_r2 = g2 * (g1 + s * c1) / denominator
        adc_magnitude = 10.0 ** (
            self.adc_low_bandwidth_noise_sensitivity_db(
                frequency, response_sensitivity=response_sensitivity
            ) / 20.0
        )
        adc_delay = np.exp(
            -1j * 2.0 * np.pi * frequency
            * self.adc_low_bandwidth_phase_delay_s_typical
        )
        adc_response = adc_magnitude * adc_delay
        return h_r1 * adc_response, h_r2 * adc_response

    def resistor_noise_alias_power_spectra(
        self,
        baseband_frequency_hz: np.ndarray | Sequence[float],
        sample_rate_hz: int,
        *,
        response_sensitivity: str = "typical",
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return out-of-band R1/R2 noise transfer power folded into baseband.

        Independent analog noise bands alias incoherently, so transfer powers
        add. Aliases are included only through the 500 kHz limit of the
        digitized ADS9324 response; no response is extrapolated beyond it.
        """
        frequency = np.asarray(baseband_frequency_hz, dtype=np.float64)
        if frequency.ndim == 0:
            frequency = frequency.reshape(1)
        if frequency.ndim != 1 or not np.all(np.isfinite(frequency)):
            raise ValueError("baseband frequencies must be a finite one-dimensional array")
        if np.any(frequency < 0.0):
            raise ValueError("baseband frequencies must be non-negative")
        if not isinstance(sample_rate_hz, int) or sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz must be a positive integer")
        nyquist_hz = sample_rate_hz / 2.0
        maximum_analog_frequency_hz = float(
            ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ[-1]
        )
        if nyquist_hz > maximum_analog_frequency_hz:
            raise ValueError("sample-rate Nyquist exceeds the digitized ADS9324 response range")
        if np.any(frequency > nyquist_hz + STAGE2_NYQUIST_FREQUENCY_TOLERANCE_HZ):
            raise ValueError("baseband frequencies must not exceed Nyquist")

        alias_r1_power = np.zeros_like(frequency)
        alias_r2_power = np.zeros_like(frequency)
        maximum_fold = int(math.ceil(maximum_analog_frequency_hz / sample_rate_hz))
        for fold in range(1, maximum_fold + 1):
            for folded_frequency in (
                fold * sample_rate_hz - frequency,
                fold * sample_rate_hz + frequency,
            ):
                in_range = folded_frequency <= maximum_analog_frequency_hz
                if not np.any(in_range):
                    continue
                h_r1, h_r2 = self.resistor_noise_transfer_responses(
                    folded_frequency[in_range],
                    response_sensitivity=response_sensitivity,
                )
                alias_r1_power[in_range] += np.abs(h_r1) ** 2
                alias_r2_power[in_range] += np.abs(h_r2) ** 2
        return alias_r1_power, alias_r2_power

    def frequency_response(self, frequency_hz: np.ndarray | float) -> np.ndarray:
        """Loaded passive path × digitized ADC magnitude × scalar bulk delay.

        TI publishes magnitude samples as plots and a separate typical 6.2 µs
        phase-delay value. No frequency-dependent phase curve is inferred.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        d0, d1, d2, numerator = self.continuous_coefficients()
        s = 1j * 2.0 * np.pi * frequency
        passive = numerator / (d0 + d1 * s + d2 * s * s)
        adc_magnitude = 10.0 ** (
            self.adc_low_bandwidth_magnitude_db(frequency) / 20.0
        )
        adc_bulk_delay = np.exp(
            -1j * 2.0 * np.pi * frequency
            * self.adc_low_bandwidth_phase_delay_s_typical
        )
        return passive * adc_magnitude * adc_bulk_delay


def ads9324_quantization_noise_rms_v(
    full_scale_peak_v: float = ADS9324_QUANTIZER_FULL_SCALE_PEAK_V,
    resolution_bits: int = ADS9324_QUANTIZER_RESOLUTION_BITS,
) -> float:
    """RMS of the uniform quantization-error approximation, Δ/√12."""
    if not math.isfinite(full_scale_peak_v) or full_scale_peak_v <= 0:
        raise ValueError("full_scale_peak_v must be finite and positive")
    if not isinstance(resolution_bits, int) or resolution_bits < 1:
        raise ValueError("resolution_bits must be a positive integer")
    lsb_v = (2.0 * full_scale_peak_v) / (1 << resolution_bits)
    return lsb_v / math.sqrt(12.0)


def ads9324_non_quantization_noise_rms_v(snr_db: float) -> float:
    """Residual SNR-equivalent Gaussian noise after separating quantization.

    TI's measured SNR is a total noise figure and does not separately publish
    quantization and analog-noise contributions. The ideal quantizer in this
    simulation already contributes approximately Δ/√12; subtract that term in
    quadrature so it is not counted a second time in the Gaussian injection.
    """
    total_noise = ads9324_snr_equivalent_noise_rms_v(snr_db)
    quantization_noise = ads9324_quantization_noise_rms_v()
    residual_squared = total_noise * total_noise - quantization_noise * quantization_noise
    if residual_squared < 0.0:
        raise ValueError("SNR-equivalent noise is below the ideal quantization floor")
    return math.sqrt(residual_squared)


def passive_resistor_noise_budget(
    path: Stage2AnalogPath | None = None,
    *,
    sample_rate_hz: int = STAGE2_CAPTURE_SAMPLE_RATE_HZ,
    integration_points: int = STAGE2_NOISE_INTEGRATION_POINTS,
    response_sensitivity: str = "typical",
) -> dict:
    """Integrate in-band and bounded alias-folded R1/R2 Johnson noise.

    The sampled PSD includes the baseband response plus independent analog
    noise bands folded from above Nyquist. Alias terms stop at the 500 kHz
    limit of the digitized ADS9324 typical magnitude data; no response is
    extrapolated beyond that point.
    """
    analog_path = path or Stage2AnalogPath()
    if not isinstance(sample_rate_hz, int) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be a positive integer")
    if not isinstance(integration_points, int) or integration_points < 2:
        raise ValueError("integration_points must be an integer of at least two")
    nyquist_hz = sample_rate_hz / 2.0
    maximum_analog_frequency_hz = float(
        ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ[-1]
    )
    if nyquist_hz > maximum_analog_frequency_hz:
        raise ValueError("sample-rate Nyquist exceeds the digitized ADC response range")

    temperature_k = analog_path.passive_resistor_temperature_c - CELSIUS_ABSOLUTE_ZERO_C
    frequencies = np.linspace(0.0, nyquist_hz, integration_points)
    h_r1, h_r2 = analog_path.resistor_noise_transfer_responses(
        frequencies, response_sensitivity=response_sensitivity
    )
    alias_r1_power, alias_r2_power = (
        analog_path.resistor_noise_alias_power_spectra(
            frequencies, sample_rate_hz,
            response_sensitivity=response_sensitivity,
        )
    )
    r1_psd = (
        4.0 * BOLTZMANN_CONSTANT_J_PER_K * temperature_k * analog_path.r1_ohm
    )
    r2_psd = (
        4.0 * BOLTZMANN_CONSTANT_J_PER_K * temperature_k * analog_path.r2_ohm
    )
    r1_in_band_variance = float(
        np.trapezoid(r1_psd * np.abs(h_r1) ** 2, frequencies)
    )
    r2_in_band_variance = float(
        np.trapezoid(r2_psd * np.abs(h_r2) ** 2, frequencies)
    )
    r1_alias_variance = float(
        np.trapezoid(r1_psd * alias_r1_power, frequencies)
    )
    r2_alias_variance = float(
        np.trapezoid(r2_psd * alias_r2_power, frequencies)
    )
    r1_sampled_variance = r1_in_band_variance + r1_alias_variance
    r2_sampled_variance = r2_in_band_variance + r2_alias_variance

    return {
        "sample_rate_hz": sample_rate_hz,
        "integration_bandwidth_hz": nyquist_hz,
        "integration_frequency_range_hz": [0.0, nyquist_hz],
        "alias_frequency_range_hz": [nyquist_hz, maximum_analog_frequency_hz],
        "modeled_analog_frequency_range_hz": [0.0, maximum_analog_frequency_hz],
        "digitized_adc_response_limit_hz": maximum_analog_frequency_hz,
        "adc_response_sensitivity": response_sensitivity,
        "resistor_temperature_c": analog_path.passive_resistor_temperature_c,
        "r1": {
            "resistance_ohm": analog_path.r1_ohm,
            "one_sided_open_circuit_psd_v2_per_hz": r1_psd,
            "output_noise_rms_v": math.sqrt(max(r1_in_band_variance, 0.0)),
            "in_band_noise_rms_v": math.sqrt(max(r1_in_band_variance, 0.0)),
            "aliased_output_noise_rms_v": math.sqrt(max(r1_alias_variance, 0.0)),
            "sampled_total_output_noise_rms_v": math.sqrt(max(r1_sampled_variance, 0.0)),
        },
        "r2": {
            "resistance_ohm": analog_path.r2_ohm,
            "one_sided_open_circuit_psd_v2_per_hz": r2_psd,
            "output_noise_rms_v": math.sqrt(max(r2_in_band_variance, 0.0)),
            "in_band_noise_rms_v": math.sqrt(max(r2_in_band_variance, 0.0)),
            "aliased_output_noise_rms_v": math.sqrt(max(r2_alias_variance, 0.0)),
            "sampled_total_output_noise_rms_v": math.sqrt(max(r2_sampled_variance, 0.0)),
        },
        "combined_output_noise_rms_v": math.sqrt(
            max(r1_in_band_variance + r2_in_band_variance, 0.0)
        ),
        "combined_aliased_output_noise_rms_v": math.sqrt(
            max(r1_alias_variance + r2_alias_variance, 0.0)
        ),
        "combined_sampled_total_output_noise_rms_v": math.sqrt(
            max(r1_sampled_variance + r2_sampled_variance, 0.0)
        ),
        "combination": "independent resistor sources and aliased bands combined in power (root-sum-square)",
        "limitations": [
            "Only R1/R2 Johnson noise is included; the assumed Hall source resistance is not assigned a separate thermal-noise contribution.",
            "Alias folding reuses the digitized ADS9324 maximum-throughput typical-characteristics response as a 96 kSPS sensitivity reference, not a characterized 96 kSPS response.",
            "The lower/upper response-sensitivity modes use the pointwise Figure 6-33 channel overlay widened by the estimated ±0.5 dB manual digitization uncertainty; they are not guaranteed device limits or individual channel transfer functions.",
            "Analog noise above the 500 kHz digitized-response limit is excluded rather than extrapolated.",
            "Resistor excess noise, voltage coefficient, tolerance distribution and temperature coefficient are not modeled.",
        ],
    }

@dataclass(frozen=True)
class Stage2CaptureResult:
    """All intermediate arrays from one deterministic Stage 2 capture."""

    string_motion_mt: np.ndarray
    spatial_sensitivity_matrix: np.ndarray
    magnetic_field_mt: np.ndarray
    hall_voltage_v: np.ndarray
    sensor_filtered_voltage_v: np.ndarray
    sensor_total_delay_s: np.ndarray
    passive_resistor_r1_noise_v: np.ndarray
    passive_resistor_r2_noise_v: np.ndarray
    afe_voltage_v: np.ndarray
    adc_input_voltage_v: np.ndarray
    adc_codes: np.ndarray
    adc_reconstructed_voltage_v: np.ndarray
    hall_in_linear_range: np.ndarray
    hall_output_rail_clipped: np.ndarray
    adc_clipped: np.ndarray
    quiescent_voltage_v: np.ndarray
    sensitivity_v_per_mt: np.ndarray
    negative_linear_field_limit_mt: np.ndarray
    positive_linear_field_limit_mt: np.ndarray
    sensor_supply_v: float
    sensitivity_ratiometry_error_fraction: float
    quiescent_ratiometry_error_fraction: float
    channel_variations: tuple[HallChannelVariation, ...]
    temperature_response: TemperatureResponse
    sensor_variant: str
    sample_rate_hz: int
    sensor_channel_names: tuple[str, ...]


def _one_pole_lowpass(
    samples: np.ndarray,
    cutoff_hz: float,
    sample_rate_hz: int,
    *,
    initial_value: float | None = None,
) -> np.ndarray:
    if cutoff_hz <= 0 or sample_rate_hz <= 0 or cutoff_hz >= sample_rate_hz / 2:
        raise ValueError("low-pass cutoff must be positive and below Nyquist")
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim != 1:
        raise ValueError("one-pole filter accepts a one-dimensional array")
    alpha = math.exp(-2.0 * math.pi * cutoff_hz / sample_rate_hz)
    y = np.empty_like(x)
    if x.size == 0:
        return y
    previous = float(x[0] if initial_value is None else initial_value)
    for index, current in enumerate(x):
        previous = alpha * previous + (1.0 - alpha) * float(current)
        y[index] = previous
    return y


def _apply_ads9324_low_bandwidth_magnitude(
    samples: np.ndarray, sample_rate_hz: int, path: Stage2AnalogPath
) -> np.ndarray:
    """Apply the ADS9324 magnitude-only response to an offline capture block.

    A zero-phase FFT magnitude operation is used because TI does not publish a
    frequency-dependent phase curve in SBASB22. The separately specified
    6.2 µs typical bulk delay is applied by the caller. Edge extension and
    padding reduce circular-boundary contamination; this remains an offline
    synthetic block operation, not a causal streaming filter implementation.
    """
    values = np.asarray(samples, dtype=np.float64)
    if values.ndim != 1:
        raise ValueError("ADS9324 block filter accepts a one-dimensional array")
    if sample_rate_hz <= 0:
        raise ValueError("sample rate must be positive")
    if values.size == 0:
        return values.copy()
    padding = max(
        STAGE2_ADC_RESPONSE_FFT_MINIMUM_PADDING_SAMPLES,
        int(math.ceil(sample_rate_hz * STAGE2_ADC_RESPONSE_FFT_PADDING_SECONDS)),
    )
    padded = np.pad(values, (padding, padding), mode="edge")
    fft_count = 1 << (padded.size - 1).bit_length()
    frequencies = np.fft.rfftfreq(fft_count, d=1.0 / sample_rate_hz)
    magnitude = 10.0 ** (
        path.adc_low_bandwidth_magnitude_db(frequencies) / 20.0
    )
    transformed = np.fft.rfft(padded, n=fft_count)
    filtered = np.fft.irfft(transformed * magnitude, n=fft_count)
    return filtered[padding:padding + values.size]


def _generate_filtered_thermal_noise(
    noise_psd_v2_per_hz: float,
    transfer_response: np.ndarray,
    sample_rate_hz: int,
    sample_count: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Generate a stationary sampled noise block shaped by a source transfer."""
    if noise_psd_v2_per_hz < 0.0 or not math.isfinite(noise_psd_v2_per_hz):
        raise ValueError("noise PSD must be finite and non-negative")
    if sample_rate_hz <= 0 or sample_count < 1:
        raise ValueError("sample rate and sample count must be positive")
    padding = max(
        STAGE2_ADC_RESPONSE_FFT_MINIMUM_PADDING_SAMPLES,
        int(math.ceil(sample_rate_hz * STAGE2_ADC_RESPONSE_FFT_PADDING_SECONDS)),
    )
    work_count = sample_count + 2 * padding
    frequencies = np.fft.rfftfreq(work_count, d=1.0 / sample_rate_hz)
    response = np.asarray(transfer_response, dtype=np.complex128)
    if response.shape != frequencies.shape:
        raise ValueError("noise transfer response length does not match FFT grid")
    white_sigma_v = math.sqrt(noise_psd_v2_per_hz * sample_rate_hz / 2.0)
    white = rng.normal(0.0, white_sigma_v, work_count)
    filtered = np.fft.irfft(np.fft.rfft(white) * response, n=work_count)
    return filtered[padding:padding + sample_count]


def _apply_fractional_delay(
    samples: np.ndarray, delay_s: float, sample_rate_hz: int
) -> np.ndarray:
    if delay_s <= 0:
        return np.asarray(samples, dtype=np.float64).copy()
    x = np.asarray(samples, dtype=np.float64)
    time = np.arange(x.size, dtype=np.float64) / sample_rate_hz
    return np.interp(time - delay_s, time, x, left=float(x[0]), right=float(x[-1]))


def _apply_biquad(
    samples: np.ndarray, coefficients: tuple[float, ...]
) -> np.ndarray:
    x = np.asarray(samples, dtype=np.float64)
    b0, b1, b2, a1, a2 = coefficients
    y = np.empty_like(x)
    if x.size == 0:
        return y
    dc_gain = (b0 + b1 + b2) / (1.0 + a1 + a2)
    x1 = x2 = float(x[0])
    y1 = y2 = float(x[0]) * dc_gain
    for index, current in enumerate(x):
        output = (
            b0 * float(current)
            + b1 * x1
            + b2 * x2
            - a1 * y1
            - a2 * y2
        )
        y[index] = output
        x2, x1 = x1, float(current)
        y2, y1 = y1, output
    return y


def _quantize_ads9324(
    voltage: np.ndarray,
    *,
    full_scale_v: float = ADS9324_QUANTIZER_FULL_SCALE_PEAK_V,
    resolution_bits: int = ADS9324_QUANTIZER_RESOLUTION_BITS,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    values = np.asarray(voltage, dtype=np.float64)
    scale = 1 << (resolution_bits - 1)
    clipped = np.abs(values) >= full_scale_v
    unbounded = np.rint(values / full_scale_v * scale)
    codes = np.clip(unbounded, -scale, scale - 1).astype(np.int64)
    reconstructed = codes.astype(np.float64) * full_scale_v / scale
    return codes, reconstructed, clipped


def estimate_sensor_supply_from_monitor_voltage(
    monitor_voltage_v: np.ndarray | float, loaded_divider_ratio: float
) -> np.ndarray:
    """Infer V5_SENSOR from a quantized AIN10 voltage and calibrated ratio."""
    ratio = float(loaded_divider_ratio)
    if not math.isfinite(ratio) or not 0.0 < ratio < 1.0:
        raise ValueError("loaded divider ratio must be finite and between zero and one")
    monitor = np.asarray(monitor_voltage_v, dtype=np.float64)
    if not np.all(np.isfinite(monitor)) or np.any(monitor <= 0.0):
        raise ValueError("monitor voltage must be finite and positive")
    return monitor / ratio


def compensate_ratiometric_hall_field(
    measured_hall_voltage_v: np.ndarray | float,
    estimated_sensor_supply_v: np.ndarray | float,
    calibrated_zero_field_voltage_v: np.ndarray | float,
    calibrated_sensitivity_v_per_mt: np.ndarray | float,
    *,
    reference_supply_v: float = STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
) -> np.ndarray:
    """Convert Hall voltages using per-channel reference calibration and live rail.

    The zero-field voltage and sensitivity are calibrated at reference_supply_v.
    Both scale with the estimated sensor rail; the helper therefore subtracts
    the scaled quiescent value and divides by the scaled sensitivity. The
    estimate inherits any SRE/QRE residuals and monitor calibration error.
    """
    if not math.isfinite(reference_supply_v) or reference_supply_v <= 0.0:
        raise ValueError("reference supply must be finite and positive")
    measured, supply, zero, sensitivity = np.broadcast_arrays(
        np.asarray(measured_hall_voltage_v, dtype=np.float64),
        np.asarray(estimated_sensor_supply_v, dtype=np.float64),
        np.asarray(calibrated_zero_field_voltage_v, dtype=np.float64),
        np.asarray(calibrated_sensitivity_v_per_mt, dtype=np.float64),
    )
    if not all(np.all(np.isfinite(item)) for item in (measured, supply, zero, sensitivity)):
        raise ValueError("ratiometric compensation inputs must be finite")
    if np.any(supply <= 0.0) or np.any(sensitivity <= 0.0):
        raise ValueError("estimated supply and calibrated sensitivity must be positive")
    supply_scale = supply / reference_supply_v
    return (measured - zero * supply_scale) / (sensitivity * supply_scale)

def _ambient_array(
    ambient_field_mt: np.ndarray | float, sample_count: int
) -> np.ndarray:
    ambient = np.asarray(ambient_field_mt, dtype=np.float64)
    if ambient.ndim == 0:
        return np.full((STAGE2_SENSOR_OBSERVATION_COUNT, sample_count), float(ambient), dtype=np.float64)
    if ambient.shape == (sample_count,):
        return np.broadcast_to(ambient[None, :], (STAGE2_SENSOR_OBSERVATION_COUNT, sample_count)).copy()
    if ambient.shape == (STAGE2_SENSOR_OBSERVATION_COUNT,):
        return np.broadcast_to(ambient[:, None], (STAGE2_SENSOR_OBSERVATION_COUNT, sample_count)).copy()
    if ambient.shape == (STAGE2_SENSOR_OBSERVATION_COUNT, sample_count):
        return ambient.copy()
    raise ValueError(
        "ambient_field_mt must be scalar, [samples], [nine Hall observations], or [nine Hall observations, samples]"
    )


def _static_bias_array(static_bias_mt: np.ndarray | Sequence[float] | float) -> np.ndarray:
    bias = np.asarray(static_bias_mt, dtype=np.float64)
    if bias.ndim == 0:
        return np.full(STAGE2_SENSOR_OBSERVATION_COUNT, float(bias), dtype=np.float64)
    if bias.shape != (STAGE2_SENSOR_OBSERVATION_COUNT,):
        raise ValueError("static_bias_mt must be scalar or contain nine sensor values")
    return bias.copy()


def ads9324_snr_equivalent_noise_rms_v(snr_db: float) -> float:
    """Map the ADS9324 SNR test point to scalar Gaussian-equivalent input noise.

    The TI single-ended SNR specification is measured with a -0.1 dBFS,
    1 kHz sine in low-bandwidth mode. This conversion uses the 5 V peak
    full-scale sine for the ±5 V range; it does not create a noise spectrum,
    SINAD/distortion model, or 96 kSPS device characterization.
    """
    if not math.isfinite(snr_db) or snr_db <= 0:
        raise ValueError("ADC SNR must be finite and positive")
    full_scale_sine_rms_v = ADS9324_SNR_FULL_SCALE_PEAK_V / math.sqrt(2.0)
    test_signal_rms_v = full_scale_sine_rms_v * (
        10.0 ** (ADS9324_SNR_TEST_LEVEL_DBFS / 20.0)
    )
    return test_signal_rms_v / (10.0 ** (snr_db / 20.0))


def simulate_stage2_capture(
    scenarios: Sequence[StringScenario],
    sample_rate_hz: int = STAGE2_CAPTURE_SAMPLE_RATE_HZ,
    sample_count: int = STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT,
    *,
    sensor_variant: str | DRV5055Variant = "A2",
    spatial_model: SpatialHallArrayModel | None = None,
    channel_variations: Sequence[HallChannelVariation] | None = None,
    variation_seed: int = STAGE2_CHANNEL_VARIATION_SEED,
    random_seed: int = STAGE2_DEFAULT_RANDOM_SEED,
    static_bias_mt: np.ndarray | Sequence[float] | float = STAGE2_ZERO_STATIC_BIAS_MT,
    ambient_field_mt: np.ndarray | float = STAGE2_ZERO_AMBIENT_FIELD_MT,
    thermal_scenario: MagnetThermalScenario | None = None,
    analog_path: Stage2AnalogPath | None = None,
    sensor_supply_v: float = STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
    sensitivity_ratiometry_error_fraction: float = STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
    quiescent_ratiometry_error_fraction: float = STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
    adc_snr_db: float = ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB,
    include_sensor_noise: bool = True,
    include_resistor_noise: bool = True,
    include_adc_noise: bool = True,
) -> Stage2CaptureResult:
    """Simulate seven strings through spatial Hall observations and the Stage 1 path.

    The DRV5055 path uses a first-order 20 kHz typical-bandwidth proxy and
    applies TI's 10 µs typical propagation delay plus an explicit assumed
    0–2 µs additional channel-delay stress. TI does not publish a sensor
    frequency-response curve or min/max propagation-delay limits. The AFE
    and ADC path uses the current Stage 1 candidates: 680 Ω/680 Ω and
    3.3 nF/3.3 nF per sensor, 1 MΩ ADS9324 input, a digitized typical
    low-bandwidth magnitude response plus the separate 6.2 µs typical bulk
    phase delay, single-ended ±5 V and 16-bit quantization. The ADC magnitude
    response is an offline zero-phase FFT block operation; it is not a causal
    streaming implementation or a 96 kSPS datasheet characterization. R1/R2
    Johnson noise is generated through their loaded network transfer functions.
    The ten ADC values are nine Hall channels plus a 1:2 sensor-rail monitor.
    Reserved ADC channels 11–16 are not modeled as signal sources.
    """
    if len(scenarios) != STAGE2_STRING_COUNT:
        raise ValueError("exactly seven string scenarios are required")
    if sample_rate_hz <= 0 or sample_count < 1:
        raise ValueError("sample rate and sample count must be positive")
    if not math.isfinite(sensor_supply_v) or not (
        DRV5055_SUPPLY_MIN_V <= sensor_supply_v <= DRV5055_SUPPLY_MAX_V
    ):
        raise ValueError("DRV5055 5 V operating range is 4.5 V to 5.5 V")
    if (
        not math.isfinite(sensitivity_ratiometry_error_fraction)
        or not DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN
        <= sensitivity_ratiometry_error_fraction
        <= DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX
    ):
        raise ValueError("DRV5055 sensitivity ratiometry error must be within ±2.5%")
    if (
        not math.isfinite(quiescent_ratiometry_error_fraction)
        or abs(quiescent_ratiometry_error_fraction)
        > DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL
    ):
        raise ValueError("quiescent ratiometry stress must stay within TI's ±0.2% typical value")
    if math.isclose(
        sensor_supply_v, STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
        abs_tol=STAGE2_SUPPLY_REFERENCE_EQUALITY_TOLERANCE_V,
    ) and (
        sensitivity_ratiometry_error_fraction != 0.0
        or quiescent_ratiometry_error_fraction != 0.0
    ):
        raise ValueError("5 V is the ratiometry reference; both ratiometry errors must be zero")
    if not math.isfinite(adc_snr_db) or adc_snr_db <= 0:
        raise ValueError("ADC SNR must be finite and positive")

    variant = (
        sensor_variant
        if isinstance(sensor_variant, DRV5055Variant)
        else drv5055_variant(sensor_variant)
    )
    spatial = spatial_model or SpatialHallArrayModel()
    path = analog_path or Stage2AnalogPath()
    thermal = thermal_scenario or MagnetThermalScenario()
    thermal_response = evaluate_temperature_response(thermal)
    variations = (
        tuple(channel_variations)
        if channel_variations is not None
        else generate_channel_variations(variant, seed=variation_seed)
    )
    if len(variations) != STAGE2_SENSOR_OBSERVATION_COUNT:
        raise ValueError("exactly nine Hall channel variations are required")

    rng = np.random.default_rng(random_seed)
    strings = render_string_array(scenarios, sample_rate_hz, sample_count)
    spatial_matrix = spatial.sensitivity_matrix()
    # Permanent-magnet field includes both the static bias and string-motion
    # modulation. Ambient field is kept separate and is not magnet-temperature
    # compensated by this first-order model.
    magnet_generated_fields = spatial_matrix @ strings
    magnet_generated_fields += _static_bias_array(static_bias_mt)[:, None]
    fields = (
        magnet_generated_fields * thermal_response.magnet_field_factor
        + _ambient_array(ambient_field_mt, sample_count)
    )

    q = np.asarray([item.quiescent_fraction for item in variations])
    # TI DRV5055 Rev C Section 6.3.4: quiescent voltage and sensitivity
    # scale linearly with VCC. QRE is specified as ±0.2% typical (not min/max).
    supply_ratio = sensor_supply_v / variant.supply_nominal_v
    quiescent_voltage = (
        q * sensor_supply_v * (1.0 - quiescent_ratiometry_error_fraction)
        + thermal_response.quiescent_drift_fraction * sensor_supply_v
    )
    # SRE is specified min/max ±2.5% relative to the 5 V sensitivity.
    # SRE = 1 - [S(VCC)/S(5V)]/[VCC/5V].
    sensitivity = (
        variant.sensitivity_v_per_mt
        * supply_ratio
        * (1.0 - sensitivity_ratiometry_error_fraction)
        * thermal_response.sensor_sensitivity_factor
        * np.asarray([item.sensitivity_scale for item in variations])
    )
    bandwidth = (
        variant.bandwidth_hz_typical
        * np.asarray([item.bandwidth_scale for item in variations])
    )
    extra_delay = np.asarray([item.extra_delay_s for item in variations])
    delay = variant.propagation_delay_s_typical + extra_delay
    noise_scale = np.asarray([item.noise_density_scale for item in variations])

    hall_unclipped = quiescent_voltage[:, None] + sensitivity[:, None] * fields
    output_min = variant.output_min_v
    output_max = sensor_supply_v - variant.output_headroom_v
    # Retain the 5 V datasheet BL limit as an independent cap. At other supply
    # voltages, the tighter channel-specific field headroom comes from the
    # scaled quiescent voltage, sensitivity and VL output interval.
    negative_linear_field_limit = np.minimum(
        variant.linear_field_range_mt_minimum_at_25c,
        np.maximum(0.0, (quiescent_voltage - output_min) / sensitivity),
    )
    positive_linear_field_limit = np.minimum(
        variant.linear_field_range_mt_minimum_at_25c,
        np.maximum(0.0, (output_max - quiescent_voltage) / sensitivity),
    )
    hall_in_linear_range = (
        (fields >= -negative_linear_field_limit[:, None])
        & (fields <= positive_linear_field_limit[:, None])
    )
    hall_output_rail_clipped = (hall_unclipped < output_min) | (
        hall_unclipped > output_max
    )
    hall_voltage = np.clip(hall_unclipped, output_min, output_max)

    sensor_filtered = np.empty_like(hall_voltage)
    for channel, variation in enumerate(variations):
        dc = quiescent_voltage[channel]
        ac = hall_voltage[channel] - dc
        filtered_ac = _one_pole_lowpass(
            ac, float(bandwidth[channel]), sample_rate_hz, initial_value=float(ac[0])
        )
        delayed_ac = _apply_fractional_delay(
            filtered_ac, float(delay[channel]), sample_rate_hz
        )
        sensor_filtered[channel] = dc + delayed_ac

        if include_sensor_noise:
            # TI defines the 5 V integrated noise using BND × 6.6 × √20 kHz.
            # Generate a 20 kHz-equivalent-noise-bandwidth sequence with the
            # same one-pole spectral shape and normalize its RMS to that value.
            density = (
                variant.input_noise_density_mt_sqrt_hz_typical
                * noise_scale[channel]
            )
            alpha = math.exp(
                -2.0 * math.pi * bandwidth[channel] / sample_rate_hz
            )
            discrete_enbw = (
                sample_rate_hz / 2.0 * (1.0 - alpha) / (1.0 + alpha)
            )
            raw_sigma_mt = density * math.sqrt(sample_rate_hz / 2.0)
            raw_noise = rng.normal(0.0, raw_sigma_mt, sample_count)
            shaped_noise = _one_pole_lowpass(
                raw_noise,
                float(bandwidth[channel]),
                sample_rate_hz,
                initial_value=0.0,
            )
            shaped_noise *= math.sqrt(variant.bandwidth_hz_typical / discrete_enbw)
            sensor_filtered[channel] += sensitivity[channel] * shaped_noise

    biquad = path.discrete_biquad(sample_rate_hz)
    afe = np.empty_like(sensor_filtered)
    for channel in range(STAGE2_SENSOR_OBSERVATION_COUNT):
        passive = _apply_biquad(sensor_filtered[channel], biquad)
        magnitude_filtered = _apply_ads9324_low_bandwidth_magnitude(
            passive, sample_rate_hz, path
        )
        afe[channel] = _apply_fractional_delay(
            magnitude_filtered,
            path.adc_low_bandwidth_phase_delay_s_typical,
            sample_rate_hz,
        )

    passive_r1_noise = np.zeros_like(afe)
    passive_r2_noise = np.zeros_like(afe)
    if include_resistor_noise:
        nyquist_hz = sample_rate_hz / 2.0
        if nyquist_hz > ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ[-1]:
            raise ValueError(
                "resistor-noise capture Nyquist exceeds the digitized ADC response range"
            )
        padding = max(
            STAGE2_ADC_RESPONSE_FFT_MINIMUM_PADDING_SAMPLES,
            int(math.ceil(sample_rate_hz * STAGE2_ADC_RESPONSE_FFT_PADDING_SECONDS)),
        )
        work_count = sample_count + 2 * padding
        noise_frequencies = np.fft.rfftfreq(
            work_count, d=1.0 / sample_rate_hz
        )
        h_r1, h_r2 = path.resistor_noise_transfer_responses(noise_frequencies)
        alias_r1_power, alias_r2_power = (
            path.resistor_noise_alias_power_spectra(noise_frequencies, sample_rate_hz)
        )
        sampled_r1_magnitude = np.sqrt(np.abs(h_r1) ** 2 + alias_r1_power)
        sampled_r2_magnitude = np.sqrt(np.abs(h_r2) ** 2 + alias_r2_power)
        temperature_k = path.passive_resistor_temperature_c - CELSIUS_ABSOLUTE_ZERO_C
        r1_psd = (
            4.0 * BOLTZMANN_CONSTANT_J_PER_K * temperature_k * path.r1_ohm
        )
        r2_psd = (
            4.0 * BOLTZMANN_CONSTANT_J_PER_K * temperature_k * path.r2_ohm
        )
        for channel in range(STAGE2_SENSOR_OBSERVATION_COUNT):
            passive_r1_noise[channel] = _generate_filtered_thermal_noise(
                r1_psd, sampled_r1_magnitude, sample_rate_hz, sample_count, rng
            )
            passive_r2_noise[channel] = _generate_filtered_thermal_noise(
                r2_psd, sampled_r2_magnitude, sample_rate_hz, sample_count, rng
            )
        afe += passive_r1_noise + passive_r2_noise

    # TI's SNR is a total converter-noise measurement. Remove the ideal
    # quantization-error variance from the Gaussian injection because the
    # explicit 16-bit quantizer below already contributes approximately Δ/√12.
    # This quadrature split is an engineering approximation; TI does not publish
    # a separate analog-noise/quantization breakdown.
    adc_noise_rms_v = ads9324_non_quantization_noise_rms_v(adc_snr_db)
    if include_adc_noise:
        afe += rng.normal(0.0, adc_noise_rms_v, afe.shape)

    # AIN10 monitors V5_SENSOR through the Stage 1 10k/10k divider.
    # Use the same datasheet-bounded ADS9324 input load as the nine signal inputs.
    adc_input_resistance = path.effective_adc_input_resistance_ohm
    divider_bottom_loaded = 1.0 / (
        1.0 / STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM + 1.0 / adc_input_resistance
    )
    monitor_ratio = divider_bottom_loaded / (STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM + divider_bottom_loaded)
    monitor = np.full(
        (1, sample_count), sensor_supply_v * monitor_ratio, dtype=np.float64
    )
    if include_adc_noise:
        monitor += rng.normal(0.0, adc_noise_rms_v, monitor.shape)

    adc_input = np.vstack((afe, monitor))
    codes, reconstructed, adc_clipped = _quantize_ads9324(adc_input)
    return Stage2CaptureResult(
        string_motion_mt=strings,
        spatial_sensitivity_matrix=spatial_matrix,
        magnetic_field_mt=fields,
        hall_voltage_v=hall_voltage,
        sensor_filtered_voltage_v=sensor_filtered,
        sensor_total_delay_s=delay,
        passive_resistor_r1_noise_v=passive_r1_noise,
        passive_resistor_r2_noise_v=passive_r2_noise,
        afe_voltage_v=afe,
        adc_input_voltage_v=adc_input,
        adc_codes=codes,
        adc_reconstructed_voltage_v=reconstructed,
        hall_in_linear_range=hall_in_linear_range,
        hall_output_rail_clipped=hall_output_rail_clipped,
        adc_clipped=adc_clipped,
        quiescent_voltage_v=quiescent_voltage,
        sensitivity_v_per_mt=sensitivity,
        negative_linear_field_limit_mt=negative_linear_field_limit,
        positive_linear_field_limit_mt=positive_linear_field_limit,
        sensor_supply_v=sensor_supply_v,
        sensitivity_ratiometry_error_fraction=sensitivity_ratiometry_error_fraction,
        quiescent_ratiometry_error_fraction=quiescent_ratiometry_error_fraction,
        channel_variations=variations,
        temperature_response=thermal_response,
        sensor_variant=variant.name,
        sample_rate_hz=sample_rate_hz,
        sensor_channel_names=tuple(
            [f"STRING_{index}" for index in range(1, STAGE2_STRING_COUNT + 1)]
            + ["OUTER_REFERENCE_LEFT", "OUTER_REFERENCE_RIGHT"]
        ),
    )


def build_reference_string_scenarios() -> tuple[StringScenario, ...]:
    """Return a repeatable seven-string chord fixture for Stage 2 studies."""
    scenarios: list[StringScenario] = []
    for index, frequency in enumerate(STAGE2_REFERENCE_STRING_FREQUENCIES_HZ):
        plucks: tuple[PluckEvent, ...] = (
            PluckEvent(
                onset_s=(
                    STAGE2_REFERENCE_PLUCK_ONSET_BASE_S
                    + index * STAGE2_REFERENCE_PLUCK_ONSET_STEP_S_PER_STRING
                ),
                amplitude_mt=STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT[index],
                pluck_position_fraction=STAGE2_REFERENCE_PLUCK_POSITIONS_FRACTION[index],
                attack_time_s=(
                    STAGE2_REFERENCE_PLUCK_ATTACK_BASE_S
                    + index * STAGE2_REFERENCE_PLUCK_ATTACK_STEP_S_PER_STRING
                ),
                decay_time_s=(
                    STAGE2_REFERENCE_PLUCK_DECAY_BASE_S
                    - index * STAGE2_REFERENCE_PLUCK_DECAY_STEP_S_PER_STRING
                ),
                high_harmonic_damping=STAGE2_REFERENCE_HIGH_HARMONIC_DAMPING,
            ),
        )
        mutes = (MuteEvent(
            time_s=STAGE2_REFERENCE_MUTE_TIME_S,
            damping_time_s=STAGE2_REFERENCE_MUTE_DAMPING_TIME_S,
        ),) if index == 0 else ()
        scenarios.append(
            StringScenario(
                frequency_hz=frequency,
                phase_rad=index * STAGE2_REFERENCE_PHASE_STEP_RAD_PER_STRING,
                frequency_rate_hz_s=STAGE2_REFERENCE_FREQUENCY_RATE_HZ_PER_S,
                harmonic_count=STAGE2_REFERENCE_HARMONIC_COUNT,
                plucks=plucks,
                mutes=mutes,
            )
        )
    return tuple(scenarios)



def serialize_reference_string_fixture(
    scenarios: Sequence[StringScenario],
    spatial_model: SpatialHallArrayModel | None = None,
) -> dict:
    """Expose the exact synthetic string and spatial fixture used by Stage 2."""
    spatial = spatial_model or SpatialHallArrayModel()
    return {
        "status": "declared_synthetic_fixture_not_measured_instrument_distribution",
        "string_count": len(scenarios),
        "strings": [
            {"string_index": index, **asdict(scenario)}
            for index, scenario in enumerate(scenarios)
        ],
        "sympathetic_resonances": [],
        "sympathetic_resonance_status": (
            "none in the reference fixture; render_string_array receives no "
            "sympathetic_resonances argument"
        ),
        "spatial_observation_model": {
            "parameters": asdict(spatial),
            "resolved_sensor_positions_mm": spatial.sensor_x_mm.tolist(),
            "resolved_string_positions_mm": spatial.string_x_mm.tolist(),
            "effective_sensitivity_matrix_sensor_by_string": spatial.sensitivity_matrix().tolist(),
            "limitations": [
                "The default Gaussian matrix is a stress proxy, not a magnetostatic field map.",
                "The magnetic-field-equivalent pluck amplitudes are not calibrated from physical string displacement.",
            ],
        },
    }


def build_ads9324_source_impedance_matching_sweep() -> dict:
    """Quantify external AINnP/AINnM DC source-resistance matching.

    This is a DC Thevenin-resistance comparison for the Stage 1 candidate;
    the two positive-side capacitors are open at DC. It does not model the
    ADS9324 internal PGA bias current, offset voltage, clamp impedance or
    frequency-dependent common-mode rejection.
    """
    resistor_scales = STAGE2_MATCHING_RESISTOR_TOLERANCE_SCALES
    hall_source_points_ohm = STAGE2_HALL_SOURCE_RESISTANCE_ANALYSIS_POINTS_OHM
    nominal_hall_path = Stage2AnalogPath()
    hall_cases = []
    hall_by_source_resistance = []
    for source_ohm in hall_source_points_ohm:
        group = []
        for r1_scale in resistor_scales:
            for r2_scale in resistor_scales:
                for match_scale in resistor_scales:
                    positive_source_ohm = (
                        source_ohm + nominal_hall_path.r1_ohm * r1_scale + nominal_hall_path.r2_ohm * r2_scale
                    )
                    negative_source_ohm = STAGE2_HALL_NEGATIVE_MATCH_RESISTANCE_OHM * match_scale
                    difference_ohm = positive_source_ohm - negative_source_ohm
                    case = {
                        "hall_source_resistance_analysis_point_ohm": source_ohm,
                        "r1_ohm": nominal_hall_path.r1_ohm * r1_scale,
                        "r2_ohm": nominal_hall_path.r2_ohm * r2_scale,
                        "r_match_ohm": negative_source_ohm,
                        "positive_external_thevenin_ohm": positive_source_ohm,
                        "negative_external_thevenin_ohm": negative_source_ohm,
                        "positive_minus_negative_ohm": difference_ohm,
                        "mismatch_percent_of_negative_leg": 100.0 * difference_ohm / negative_source_ohm,
                    }
                    group.append(case)
                    hall_cases.append(case)
        nominal = next(
            case for case in group
            if case["r1_ohm"] == nominal_hall_path.r1_ohm
            and case["r2_ohm"] == nominal_hall_path.r2_ohm
            and case["r_match_ohm"] == STAGE2_HALL_NEGATIVE_MATCH_RESISTANCE_OHM
        )
        hall_by_source_resistance.append({
            "hall_source_resistance_analysis_point_ohm": source_ohm,
            "case_count": len(group),
            "nominal_positive_external_thevenin_ohm": nominal["positive_external_thevenin_ohm"],
            "nominal_negative_external_thevenin_ohm": nominal["negative_external_thevenin_ohm"],
            "nominal_mismatch_ohm": nominal["positive_minus_negative_ohm"],
            "nominal_mismatch_percent_of_negative_leg": nominal["mismatch_percent_of_negative_leg"],
            "corner_mismatch_min_ohm": min(case["positive_minus_negative_ohm"] for case in group),
            "corner_mismatch_max_ohm": max(case["positive_minus_negative_ohm"] for case in group),
        })

    ain10_cases = []
    for divider_top_scale in resistor_scales:
        for divider_bottom_scale in resistor_scales:
            for match_scale in resistor_scales:
                divider_top_ohm = STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM * divider_top_scale
                divider_bottom_ohm = STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM * divider_bottom_scale
                positive_source_ohm = (
                    divider_top_ohm * divider_bottom_ohm
                    / (divider_top_ohm + divider_bottom_ohm)
                )
                negative_source_ohm = STAGE2_AIN10_NEGATIVE_MATCH_RESISTANCE_OHM * match_scale
                difference_ohm = positive_source_ohm - negative_source_ohm
                ain10_cases.append({
                    "divider_top_ohm": divider_top_ohm,
                    "divider_bottom_ohm": divider_bottom_ohm,
                    "r_match_ohm": negative_source_ohm,
                    "positive_external_thevenin_ohm": positive_source_ohm,
                    "negative_external_thevenin_ohm": negative_source_ohm,
                    "positive_minus_negative_ohm": difference_ohm,
                    "mismatch_percent_of_negative_leg": 100.0 * difference_ohm / negative_source_ohm,
                })
    ain10_nominal = next(
        case for case in ain10_cases
        if case["divider_top_ohm"] == STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM
        and case["divider_bottom_ohm"] == STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM
        and case["r_match_ohm"] == STAGE2_AIN10_NEGATIVE_MATCH_RESISTANCE_OHM
    )
    return {
        "status": "external_dc_thevenin_source_matching_sensitivity_only_not_ads9324_internal_pga_model",
        "datasheet_reference": "TI ADS9324 SBASB22 Rev December 2025, Sections 7.3.1 and 7.3.3, Figures 7-1 and 7-3",
        "method": "Compare external Thevenin source resistance at AINnP with the external return resistance at AINnM. At DC the shunt capacitors are open; the ADS9324 internal input network, bias current and offset are not reverse-engineered.",
        "component_resistor_tolerance_percent_assumption": 1.0,
        "hall_channel": {
            "r1_nominal_ohm": nominal_hall_path.r1_ohm,
            "r2_nominal_ohm": nominal_hall_path.r2_ohm,
            "r_match_nominal_ohm": STAGE2_HALL_NEGATIVE_MATCH_RESISTANCE_OHM,
            "hall_source_resistance_analysis_points_ohm": list(hall_source_points_ohm),
            "nominal_source_resistance_required_for_exact_match_ohm": (STAGE2_HALL_NEGATIVE_MATCH_RESISTANCE_OHM - nominal_hall_path.r1_ohm - nominal_hall_path.r2_ohm),
            "case_count": len(hall_cases),
            "cases_per_source_resistance": len(resistor_scales) ** 3,
            "nominal_mismatch_at_100_ohm_source_ohm": hall_by_source_resistance[hall_source_points_ohm.index(nominal_hall_path.source_resistance_ohm_assumption)]["nominal_mismatch_ohm"],
            "nominal_mismatch_at_100_ohm_source_percent": hall_by_source_resistance[hall_source_points_ohm.index(nominal_hall_path.source_resistance_ohm_assumption)]["nominal_mismatch_percent_of_negative_leg"],
            "summary_by_source_resistance": hall_by_source_resistance,
            "corner_cases": hall_cases,
        },
        "ain10_monitor": {
            "divider_top_nominal_ohm": STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM,
            "divider_bottom_nominal_ohm": STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM,
            "r_match_nominal_ohm": STAGE2_AIN10_NEGATIVE_MATCH_RESISTANCE_OHM,
            "nominal_positive_thevenin_ohm": (STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM * STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM / (STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM + STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM)),
            "nominal_negative_thevenin_ohm": STAGE2_AIN10_NEGATIVE_MATCH_RESISTANCE_OHM,
            "nominal_mismatch_ohm": ain10_nominal["positive_minus_negative_ohm"],
            "nominal_mismatch_percent_of_negative_leg": ain10_nominal["mismatch_percent_of_negative_leg"],
            "case_count": len(ain10_cases),
            "cases": ain10_cases,
        },
        "limitations": [
            "The 0/50/100/150/200/300 Ω Hall source values are analysis points, not a sourced DRV5055 output-resistance range; 100 Ω remains an unsupported nominal assumption.",
            "The ±1% resistor tolerance is the Stage 1 design assumption, not a claim about a selected component part or production lot.",
            "This sweep checks external DC Thevenin matching only. TI recommends matching source impedance to reduce offset contribution, but no ADS9324 input-bias-current or offset-versus-source-impedance transfer is invented here.",
            "Frequency-dependent matching, differential common-mode conversion, ADC clamp behavior, and the PGA internal differential transfer are not represented by this DC resistance comparison.",
            "The 1 MΩ ADC input resistance and 10 pF input capacitance remain in the existing positive-path load model; they are not reinterpreted as an external M-leg matching resistor.",
        ],
    }



def build_stage2_clipping_disposition(report: dict) -> dict:
    """Classify every reported capture clipping counter; fail on unknown cases."""
    clip_fields = {
        "hall_output_rail_clip_count",
        "adc_clip_count",
        "monitor_adc_clipped_count",
    }
    counters: list[dict] = []

    def walk(value, path: str = "") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                current = f"{path}.{key}" if path else key
                if key in clip_fields:
                    counters.append({
                        "path": current,
                        "counter": key,
                        "count": int(item),
                    })
                elif isinstance(item, (dict, list)):
                    walk(item, current)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{path}.{index}")

    walk(report)
    headroom = report["drv5055_supply_ratiometry"]["field_headroom_stress_cases"]
    signatures = {
        (float(case["sensor_supply_v"]), int(case["field_polarity"]), float(case["field_bias_mt"]))
        for case in headroom
    }
    expected_signatures = {
        (
            supply_v,
            polarity,
            STAGE2_HEADROOM_FIELD_LIMIT_MT * polarity,
        )
        for supply_v in STAGE2_HEADROOM_SUPPLY_VALUES_V
        for polarity in STAGE2_BIPOLAR_FIELD_POLARITIES
    }
    if signatures != expected_signatures or len(headroom) != len(expected_signatures):
        raise ValueError("Stage 2 headroom clipping audit found an unexpected supply/field case set")

    expected_nonzero_paths: dict[str, str] = {}
    expected_zero_paths: dict[str, str] = {}
    intentional_cases = []
    for index, case in enumerate(headroom):
        hall_path = (
            f"drv5055_supply_ratiometry.field_headroom_stress_cases."
            f"{index}.hall_output_rail_clip_count"
        )
        expected_nonzero_paths[hall_path] = f"intentional Hall-output rail clipping in the ±{STAGE2_HEADROOM_FIELD_LIMIT_MT:g} mT headroom stress"
        adc_path = (
            f"drv5055_supply_ratiometry.field_headroom_stress_cases."
            f"{index}.adc_clip_count"
        )
        if (
            float(case["sensor_supply_v"]) == DRV5055_SUPPLY_MAX_V
            and int(case["field_polarity"]) == max(STAGE2_BIPOLAR_FIELD_POLARITIES)
        ):
            expected_nonzero_paths[adc_path] = (
                f"intentional ADS9324 ±5 V input-range clipping in the +{STAGE2_HEADROOM_FIELD_LIMIT_MT:g} mT, {DRV5055_SUPPLY_MAX_V:g} V headroom stress"
            )
        else:
            expected_zero_paths[adc_path] = (
                f"ADS9324 input must remain unclipped in this headroom corner; only +{STAGE2_HEADROOM_FIELD_LIMIT_MT:g} mT at {DRV5055_SUPPLY_MAX_V:g} V reaches the ADC rails"
            )
        intentional_cases.append({
            "sensor_supply_v": float(case["sensor_supply_v"]),
            "field_polarity": int(case["field_polarity"]),
            "field_bias_mt": float(case["field_bias_mt"]),
            "hall_output_rail_clip_count": int(case["hall_output_rail_clip_count"]),
            "adc_clip_count": int(case["adc_clip_count"]),
            "disposition": "expected_headroom_stress_clipping",
        })

    zero_clip_prefixes = (
        "sensor_variants.",
        "drv5055_supply_ratiometry.cases.",
        "sensor_rail_monitor.cases.",
        "string_field_amplitude.cases.",
        "ain10_ratiometric_field_compensation.cases.",
        "capture_configuration.ratiometric_calibration.calibration_capture_clipping_cases.",
    )
    observed_paths = {item["path"] for item in counters}
    missing_expected = sorted(
        (set(expected_nonzero_paths) | set(expected_zero_paths)) - observed_paths
    )
    if missing_expected:
        raise ValueError("Expected Stage 2 clipping counters are missing: " + ", ".join(missing_expected))

    audit = []
    unexplained = []
    for item in counters:
        path = item["path"]
        count = item["count"]
        if path in expected_nonzero_paths:
            disposition = "intentional"
            reason = expected_nonzero_paths[path]
            if count <= 0:
                unexplained.append(f"{path}:expected_nonzero_but_zero")
        elif path in expected_zero_paths:
            disposition = "must_be_zero"
            reason = expected_zero_paths[path]
            if count != 0:
                unexplained.append(f"{path}:unexpected_nonzero={count}")
        elif path.startswith(zero_clip_prefixes):
            disposition = "must_be_zero"
            reason = "Nominal, calibration, supply, monitor and amplitude captures are required to remain inside modeled limits."
            if count != 0:
                unexplained.append(f"{path}:unexpected_nonzero={count}")
        else:
            disposition = "unclassified"
            reason = "No clipping policy is declared for this capture path."
            unexplained.append(f"{path}:unclassified_counter={count}")
        audit.append({**item, "disposition": disposition, "reason": reason})

    intentional_nonzero = [item for item in audit if item["disposition"] == "intentional"]
    unexpected_nonzero = [
        item for item in audit
        if item["count"] != 0 and item["disposition"] != "intentional"
    ]
    if unexplained:
        raise ValueError("Stage 2 clipping is unexplained: " + "; ".join(unexplained))

    def group_summary(name: str, prefix: str, group_counters: list[dict]) -> dict:
        case_ids = {
            item["path"][len(prefix):].split(".", 1)[0]
            for item in group_counters
        }
        return {
            "case_count": len(case_ids),
            "clip_counter_count": len(group_counters),
            "nonzero_counter_count": sum(item["count"] > 0 for item in group_counters),
            "total_clipped_samples": sum(item["count"] for item in group_counters),
        }

    group_prefixes = {
        "nominal_sensor_variants": "sensor_variants.",
        "supply_ratiometry": "drv5055_supply_ratiometry.cases.",
        "field_headroom_stress": "drv5055_supply_ratiometry.field_headroom_stress_cases.",
        "sensor_rail_monitor": "sensor_rail_monitor.cases.",
        "string_amplitude_stress": "string_field_amplitude.cases.",
        "ratiometric_compensation": "ain10_ratiometric_field_compensation.cases.",
        "ratiometric_calibration_captures": "capture_configuration.ratiometric_calibration.calibration_capture_clipping_cases.",
    }
    groups = {}
    for name, prefix in group_prefixes.items():
        selected = [item for item in audit if item["path"].startswith(prefix)]
        groups[name] = group_summary(name, prefix, selected)

    return {
        "status": "complete_expected_clipping_only",
        "counter_count": len(audit),
        "zero_clip_counter_count": sum(item["count"] == 0 for item in audit),
        "intentional_nonzero_clip_counter_count": len(intentional_nonzero),
        "unexplained_clip_counter_count": len(unexpected_nonzero),
        "intentional_nonzero_clip_counters": intentional_nonzero,
        "intentional_headroom_stress_cases": intentional_cases,
        "capture_group_summaries": groups,
        "counter_audit": audit,
        "policy": [
            "Nominal A2/A3/A4, supply-ratiometry, AIN10 monitor, 0/10 mT calibration and string-amplitude captures must have zero Hall-output, ADC and monitor ADC clipping.",
            "The ±42 mT headroom stress deliberately drives Hall outputs beyond their modeled output rails in all four sensor-supply/polarity combinations.",
            f"The only expected ADC clipping is the positive +{STAGE2_HEADROOM_FIELD_LIMIT_MT:g} mT headroom case at {DRV5055_SUPPLY_MAX_V:g} V, where the fixed ±5 V ADS9324 input range is exceeded.",
            "Any new capture group or nonzero clip counter must receive an explicit disposition before report generation succeeds.",
        ],
    }


def run_stage2_study() -> dict:
    """Generate variant, field-envelope, spatial-kernel and capture diagnostics."""
    # Field magnitudes at string height measured on a commercial pickup provide
    # a useful scale reference; they are not a measurement of this design.
    design_field_candidates = STAGE2_FIELD_ENVELOPE_CANDIDATES_MT
    variant_results = []
    scenarios = build_reference_string_scenarios()
    reference_spatial_model = SpatialHallArrayModel()
    reference_analog_path = Stage2AnalogPath()
    reference_thermal_scenario = MagnetThermalScenario()
    reference_adc_snr_db = ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
    # Resolve channel corners once and pass these exact immutable values into
    # every seeded capture. The serialized values are the actual inputs, not
    # a second reconstruction of the same random-number sequence.
    reference_channel_variations = {
        name: generate_channel_variations(
            drv5055_variant(name),
            channel_count=STAGE2_SENSOR_OBSERVATION_COUNT,
            seed=STAGE2_CHANNEL_VARIATION_SEED,
            bandwidth_scale_bounds=STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS,
            extra_delay_s_bounds=STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S,
            noise_scale_bounds=STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS,
        )
        for name in ("A2", "A3", "A4")
    }
    differential_source_matching = build_ads9324_source_impedance_matching_sweep()
    for name in ("A2", "A3", "A4"):
        variant = drv5055_variant(name)
        capture = simulate_stage2_capture(
            scenarios,
            sensor_variant=variant,
            sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
            sample_count=STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT,
            random_seed=STAGE2_RANDOM_SEED,
            channel_variations=reference_channel_variations[name],
            static_bias_mt=STAGE2_NOMINAL_STATIC_BIAS_MT,
            ambient_field_mt=STAGE2_NOMINAL_AMBIENT_FIELD_MT,
            spatial_model=reference_spatial_model,
            thermal_scenario=reference_thermal_scenario,
            adc_snr_db=reference_adc_snr_db,
            analog_path=reference_analog_path,
        )
        q_step_v = (2.0 * ADS9324_QUANTIZER_FULL_SCALE_PEAK_V) / (1 << ADS9324_QUANTIZER_RESOLUTION_BITS)
        noise_rms_mt = variant.hall_noise_rms_mt_from_20khz_density
        variant_results.append(
            {
                "variant": name,
                "sensitivity_v_per_mt_typical": variant.sensitivity_v_per_mt,
                "sensitivity_min_v_per_mt": variant.sensitivity_min_v_per_mt,
                "sensitivity_max_v_per_mt": variant.sensitivity_max_v_per_mt,
                "linear_field_range_mt_minimum_at_25c": variant.linear_field_range_mt_minimum_at_25c,
                "linear_margin_at_plus_minus_36mt": variant.linear_field_range_mt_minimum_at_25c - STAGE2_CONSERVATIVE_SENSOR_HEADROOM_STRESS_MT,
                "ideal_ads9324_lsb_v": q_step_v,
                "ideal_field_per_code_ut": q_step_v / variant.sensitivity_v_per_mt * 1000.0,
                "hall_noise_density_nt_sqrt_hz_typical": variant.input_noise_density_mt_sqrt_hz_typical * 1e6,
                "hall_noise_rms_ut_from_20khz_density": noise_rms_mt * 1000.0,
                "hall_noise_pp_mt_typical": variant.integrated_input_noise_pp_mt_typical,
                "hall_output_noise_pp_mv_typical": variant.output_noise_pp_mv_typical,
                "simulated_field_min_mt": float(np.min(capture.magnetic_field_mt)),
                "simulated_field_max_mt": float(np.max(capture.magnetic_field_mt)),
                "hall_linear_fraction": float(np.mean(capture.hall_in_linear_range)),
                "hall_output_rail_clip_count": int(np.count_nonzero(capture.hall_output_rail_clipped)),
                "adc_clip_count": int(np.count_nonzero(capture.adc_clipped)),
                "adc_codes_shape": list(capture.adc_codes.shape),
                "channel_variation_envelope": {
                    "quiescent_fraction_min": min(v.quiescent_fraction for v in capture.channel_variations),
                    "quiescent_fraction_max": max(v.quiescent_fraction for v in capture.channel_variations),
                    "sensitivity_scale_min": min(v.sensitivity_scale for v in capture.channel_variations),
                    "sensitivity_scale_max": max(v.sensitivity_scale for v in capture.channel_variations),
                    "bandwidth_hz_min": min(
                        variant.bandwidth_hz_typical * v.bandwidth_scale
                        for v in capture.channel_variations
                    ),
                    "bandwidth_hz_max": max(
                        variant.bandwidth_hz_typical * v.bandwidth_scale
                        for v in capture.channel_variations
                    ),
                    "extra_delay_us_min": min(v.extra_delay_s for v in capture.channel_variations) * 1e6,
                    "extra_delay_us_max": max(v.extra_delay_s for v in capture.channel_variations) * 1e6,
                    "sensor_total_delay_us_min": float(np.min(capture.sensor_total_delay_s)) * 1e6,
                    "sensor_total_delay_us_max": float(np.max(capture.sensor_total_delay_s)) * 1e6,
                    "noise_scale_min": min(v.noise_density_scale for v in capture.channel_variations),
                    "noise_scale_max": max(v.noise_density_scale for v in capture.channel_variations),
                },
            }
        )

    supply_ratiometry_sweep = []
    for sensor_supply_v in STAGE2_SUPPLY_CORNER_VALUES_V:
        # At the 5 V reference point SRE and QRE are zero by definition.
        if math.isclose(
            sensor_supply_v, STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
            abs_tol=STAGE2_SUPPLY_REFERENCE_EQUALITY_TOLERANCE_V,
        ):
            ratiometry_cases = ((STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION),)
        else:
            ratiometry_cases = tuple(
                (sensitivity_error, quiescent_error)
                for sensitivity_error in (
                    DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN,
                    STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
                    DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX,
                )
                for quiescent_error in (
                    -DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                    STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
                    DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                )
            )
        for sensitivity_error, quiescent_error in ratiometry_cases:
            supply_capture = simulate_stage2_capture(
                scenarios,
                sensor_variant="A2",
                sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                sample_count=STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
                channel_variations=reference_channel_variations["A2"],
                static_bias_mt=STAGE2_NOMINAL_STATIC_BIAS_MT,
                ambient_field_mt=STAGE2_NOMINAL_AMBIENT_FIELD_MT,
                spatial_model=reference_spatial_model,
                thermal_scenario=reference_thermal_scenario,
                adc_snr_db=reference_adc_snr_db,
                analog_path=reference_analog_path,
                sensor_supply_v=sensor_supply_v,
                sensitivity_ratiometry_error_fraction=sensitivity_error,
                quiescent_ratiometry_error_fraction=quiescent_error,
                include_sensor_noise=False,
                include_resistor_noise=False,
                include_adc_noise=False,
            )
            supply_ratiometry_sweep.append({
                "sensor_supply_v": sensor_supply_v,
                "sensitivity_ratiometry_error_fraction": sensitivity_error,
                "quiescent_ratiometry_error_fraction": quiescent_error,
                "relative_sensitivity_scale_vs_5v": (
                    sensor_supply_v / STAGE2_CALIBRATION_REFERENCE_SUPPLY_V * (1.0 - sensitivity_error)
                ),
                "relative_quiescent_scale_vs_5v": (
                    sensor_supply_v / STAGE2_CALIBRATION_REFERENCE_SUPPLY_V * (1.0 - quiescent_error)
                ),
                "quiescent_voltage_min_v": float(np.min(supply_capture.quiescent_voltage_v)),
                "quiescent_voltage_max_v": float(np.max(supply_capture.quiescent_voltage_v)),
                "sensitivity_min_v_per_mt": float(np.min(supply_capture.sensitivity_v_per_mt)),
                "sensitivity_max_v_per_mt": float(np.max(supply_capture.sensitivity_v_per_mt)),
                "negative_linear_field_limit_min_mt": float(np.min(supply_capture.negative_linear_field_limit_mt)),
                "positive_linear_field_limit_min_mt": float(np.min(supply_capture.positive_linear_field_limit_mt)),
                "positive_linear_field_limit_max_mt": float(np.max(supply_capture.positive_linear_field_limit_mt)),
                "simulated_field_min_mt": float(np.min(supply_capture.magnetic_field_mt)),
                "simulated_field_max_mt": float(np.max(supply_capture.magnetic_field_mt)),
                "hall_linear_fraction": float(np.mean(supply_capture.hall_in_linear_range)),
                "hall_output_rail_clip_count": int(np.count_nonzero(supply_capture.hall_output_rail_clipped)),
                "adc_clip_count": int(np.count_nonzero(supply_capture.adc_clipped)),
                "hall_output_min_v": float(np.min(supply_capture.hall_voltage_v)),
                "hall_output_max_v": float(np.max(supply_capture.hall_voltage_v)),
                "adc_hall_input_min_v": float(np.min(supply_capture.adc_input_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT])),
                "adc_hall_input_max_v": float(np.max(supply_capture.adc_input_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT])),
            })

    supply_field_headroom_stress = []
    for sensor_supply_v in STAGE2_HEADROOM_SUPPLY_VALUES_V:
        for field_polarity in STAGE2_BIPOLAR_FIELD_POLARITIES:
            # Use the datasheet quiescent and sensitivity stress endpoints in
            # the direction that consumes the corresponding field headroom.
            quiescent_fraction = (
                drv5055_variant("A2").quiescent_ratio_min_at_25c
                if field_polarity < 0
                else drv5055_variant("A2").quiescent_ratio_max_at_25c
            )
            worst_variation = HallChannelVariation(
                quiescent_fraction=quiescent_fraction,
                sensitivity_scale=round(
                    drv5055_variant("A2").sensitivity_max_v_per_mt
                    / drv5055_variant("A2").sensitivity_v_per_mt, STAGE2_REPORT_DECIMAL_PLACES
                ),
                bandwidth_scale=1.0,
                extra_delay_s=0.0,
                noise_density_scale=1.0,
            )
            stress_capture = simulate_stage2_capture(
                scenarios,
                sensor_variant="A2",
                sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                sample_count=STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
                static_bias_mt=STAGE2_HEADROOM_FIELD_LIMIT_MT * field_polarity,
                ambient_field_mt=STAGE2_ZERO_AMBIENT_FIELD_MT,
                spatial_model=reference_spatial_model,
                thermal_scenario=reference_thermal_scenario,
                adc_snr_db=reference_adc_snr_db,
                analog_path=reference_analog_path,
                sensor_supply_v=sensor_supply_v,
                sensitivity_ratiometry_error_fraction=DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN,
                quiescent_ratiometry_error_fraction=-DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                channel_variations=(worst_variation,) * STAGE2_SENSOR_OBSERVATION_COUNT,
                include_sensor_noise=False,
                include_resistor_noise=False,
                include_adc_noise=False,
            )
            supply_field_headroom_stress.append({
                "sensor_supply_v": sensor_supply_v,
                "field_polarity": int(field_polarity),
                "field_bias_mt": STAGE2_HEADROOM_FIELD_LIMIT_MT * field_polarity,
                "quiescent_fraction_corner": quiescent_fraction,
                "sensitivity_scale_corner": round(
                    drv5055_variant("A2").sensitivity_max_v_per_mt
                    / drv5055_variant("A2").sensitivity_v_per_mt, STAGE2_REPORT_DECIMAL_PLACES
                ),
                "sensitivity_ratiometry_error_fraction": DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN,
                "quiescent_ratiometry_error_fraction": -DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                "negative_linear_field_limit_min_mt": float(np.min(stress_capture.negative_linear_field_limit_mt)),
                "positive_linear_field_limit_min_mt": float(np.min(stress_capture.positive_linear_field_limit_mt)),
                "hall_linear_fraction": float(np.mean(stress_capture.hall_in_linear_range)),
                "hall_output_rail_clip_count": int(np.count_nonzero(stress_capture.hall_output_rail_clipped)),
                "adc_clip_count": int(np.count_nonzero(stress_capture.adc_clipped)),
                "hall_output_min_v": float(np.min(stress_capture.hall_voltage_v)),
                "hall_output_max_v": float(np.max(stress_capture.hall_voltage_v)),
                "adc_hall_input_min_v": float(np.min(stress_capture.adc_input_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT])),
                "adc_hall_input_max_v": float(np.max(stress_capture.adc_input_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT])),
            })

    sensor_rail_monitor_sweep = []
    for adc_input_resistance_ohm in (
        ADS9324_INPUT_RESISTANCE_MIN_OHM,
        ADS9324_INPUT_RESISTANCE_TYP_OHM,
        ADS9324_INPUT_RESISTANCE_MAX_OHM,
    ):
        monitor_path = Stage2AnalogPath(
            adc_input_resistance_ohm=adc_input_resistance_ohm
        )
        effective_rin = monitor_path.effective_adc_input_resistance_ohm
        divider_bottom_loaded = 1.0 / (
            1.0 / STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM + 1.0 / effective_rin
        )
        monitor_ratio = divider_bottom_loaded / (STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM + divider_bottom_loaded)
        for sensor_supply_v in STAGE2_SUPPLY_CORNER_VALUES_V:
            monitor_capture = simulate_stage2_capture(
                scenarios,
                sensor_variant="A2",
                sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                sample_count=STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
                channel_variations=reference_channel_variations["A2"],
                static_bias_mt=STAGE2_NOMINAL_STATIC_BIAS_MT,
                ambient_field_mt=STAGE2_NOMINAL_AMBIENT_FIELD_MT,
                spatial_model=reference_spatial_model,
                thermal_scenario=reference_thermal_scenario,
                adc_snr_db=reference_adc_snr_db,
                sensor_supply_v=sensor_supply_v,
                analog_path=monitor_path,
                include_sensor_noise=False,
                include_resistor_noise=False,
                include_adc_noise=False,
            )
            monitor_input = monitor_capture.adc_input_voltage_v[STAGE2_AIN10_ADC_CHANNEL_INDEX]
            monitor_reconstructed = monitor_capture.adc_reconstructed_voltage_v[STAGE2_AIN10_ADC_CHANNEL_INDEX]
            monitor_codes = monitor_capture.adc_codes[STAGE2_AIN10_ADC_CHANNEL_INDEX]
            expected_monitor_v = sensor_supply_v * monitor_ratio
            sensor_rail_monitor_sweep.append({
                "sensor_supply_v": sensor_supply_v,
                "adc_input_resistance_ohm_at_25c": adc_input_resistance_ohm,
                "effective_adc_input_resistance_ohm": effective_rin,
                "divider_top_resistance_ohm": STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM,
                "divider_bottom_resistance_ohm": STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM,
                "loaded_divider_bottom_resistance_ohm": divider_bottom_loaded,
                "loaded_divider_ratio": monitor_ratio,
                "expected_monitor_input_voltage_v": expected_monitor_v,
                "monitor_input_voltage_min_v": float(np.min(monitor_input)),
                "monitor_input_voltage_max_v": float(np.max(monitor_input)),
                "monitor_input_voltage_mean_v": float(np.mean(monitor_input)),
                "monitor_reconstructed_voltage_mean_v": float(np.mean(monitor_reconstructed)),
                "monitor_reconstruction_error_v": float(
                    np.mean(monitor_reconstructed) - expected_monitor_v
                ),
                "monitor_adc_code_min": int(np.min(monitor_codes)),
                "monitor_adc_code_max": int(np.max(monitor_codes)),
                "monitor_adc_clipped_count": int(np.count_nonzero(monitor_capture.adc_clipped[STAGE2_AIN10_ADC_CHANNEL_INDEX])),
            })

    ratiometric_field_compensation_cases = []
    calibration_capture_clipping_cases = []
    a2_variant = drv5055_variant("A2")
    q_calibration_corners = np.linspace(
        a2_variant.quiescent_ratio_min_at_25c,
        a2_variant.quiescent_ratio_max_at_25c,
        STAGE2_SENSOR_OBSERVATION_COUNT,
    )
    sensitivity_calibration_corners = np.linspace(
        a2_variant.sensitivity_min_v_per_mt / a2_variant.sensitivity_v_per_mt,
        a2_variant.sensitivity_max_v_per_mt / a2_variant.sensitivity_v_per_mt,
        STAGE2_SENSOR_OBSERVATION_COUNT,
    )
    calibration_variations = tuple(
        HallChannelVariation(
            quiescent_fraction=float(q_value),
            sensitivity_scale=float(sensitivity_value),
            bandwidth_scale=1.0,
            extra_delay_s=0.0,
            noise_density_scale=1.0,
        )
        for q_value, sensitivity_value in zip(
            q_calibration_corners, sensitivity_calibration_corners
        )
    )
    calibration_scenarios = tuple(
        replace(
            scenario,
            plucks=tuple(
                replace(pluck, amplitude_mt=STAGE2_ZERO_STRING_EXCITATION_MT) for pluck in scenario.plucks
            ),
            mutes=(),
        )
        for scenario in scenarios
    )
    compensation_sample_count = STAGE2_CALIBRATION_SAMPLE_COUNT
    settled_slice = slice(compensation_sample_count // 2, compensation_sample_count)
    for adc_input_resistance_ohm in (
        ADS9324_INPUT_RESISTANCE_MIN_OHM,
        ADS9324_INPUT_RESISTANCE_TYP_OHM,
        ADS9324_INPUT_RESISTANCE_MAX_OHM,
    ):
        compensation_path = Stage2AnalogPath(
            adc_input_resistance_ohm=adc_input_resistance_ohm
        )
        effective_rin = compensation_path.effective_adc_input_resistance_ohm
        divider_bottom_loaded = 1.0 / (
            1.0 / STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM + 1.0 / effective_rin
        )
        monitor_ratio = divider_bottom_loaded / (STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM + divider_bottom_loaded)
        # Per-channel two-point calibration at the 5 V reference. These
        # simulated 0 mT and 10 mT field-equivalent inputs are a calibration
        # fixture, not a specified physical calibration procedure.
        calibration_common = dict(
            scenarios=calibration_scenarios,
            sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
            sample_count=compensation_sample_count,
            sensor_variant="A2",
            spatial_model=reference_spatial_model,
            thermal_scenario=reference_thermal_scenario,
            adc_snr_db=reference_adc_snr_db,
            channel_variations=calibration_variations,
            static_bias_mt=STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT[0],
            ambient_field_mt=STAGE2_ZERO_AMBIENT_FIELD_MT,
            sensor_supply_v=STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
            analog_path=compensation_path,
            include_sensor_noise=False,
            include_resistor_noise=False,
            include_adc_noise=False,
        )
        zero_calibration_capture = simulate_stage2_capture(**calibration_common)
        ten_mt_calibration_capture = simulate_stage2_capture(
            **{**calibration_common, "static_bias_mt": STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT[1]}
        )
        for field_label, field_mt, calibration_capture in (
            ("zero", STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT[0], zero_calibration_capture),
            ("ten_mt", STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT[1], ten_mt_calibration_capture),
        ):
            calibration_capture_clipping_cases.append({
                "calibration_capture": field_label,
                "field_mt": field_mt,
                "sensor_supply_v": STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
                "adc_input_resistance_ohm_at_25c": adc_input_resistance_ohm,
                "hall_output_rail_clip_count": int(
                    np.count_nonzero(calibration_capture.hall_output_rail_clipped)
                ),
                "adc_clip_count": int(np.count_nonzero(calibration_capture.adc_clipped)),
            })
        calibration_zero_v = np.mean(
            zero_calibration_capture.adc_reconstructed_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT, settled_slice],
            axis=1,
        )
        calibration_ten_mt_v = np.mean(
            ten_mt_calibration_capture.adc_reconstructed_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT, settled_slice],
            axis=1,
        )
        calibration_sensitivity_v_per_mt = (
            calibration_ten_mt_v - calibration_zero_v
         ) / (STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT[1] - STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT[0])
        if np.any(calibration_sensitivity_v_per_mt <= 0.0):
            raise AssertionError("per-channel 5 V calibration must produce positive sensitivity")
        for sensor_supply_v in STAGE2_SUPPLY_CORNER_VALUES_V:
            if math.isclose(
            sensor_supply_v, STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
            abs_tol=STAGE2_SUPPLY_REFERENCE_EQUALITY_TOLERANCE_V,
        ):
                ratiometry_cases = ((STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION),)
            else:
                ratiometry_cases = tuple(
                    (sre, qre)
                    for sre in (
                        DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN,
                        0.0,
                        DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX,
                    )
                    for qre in (
                        -DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                        0.0,
                        DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                    )
                )
            for sensitivity_error, quiescent_error in ratiometry_cases:
                actual_capture = simulate_stage2_capture(
                    calibration_scenarios,
                    sensor_variant="A2",
                    spatial_model=reference_spatial_model,
                    thermal_scenario=reference_thermal_scenario,
                    adc_snr_db=reference_adc_snr_db,
                    sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                    sample_count=compensation_sample_count,
                    static_bias_mt=STAGE2_NOMINAL_STATIC_BIAS_MT,
                    ambient_field_mt=STAGE2_ZERO_AMBIENT_FIELD_MT,
                    sensor_supply_v=sensor_supply_v,
                    sensitivity_ratiometry_error_fraction=sensitivity_error,
                    quiescent_ratiometry_error_fraction=quiescent_error,
                    channel_variations=calibration_variations,
                    analog_path=compensation_path,
                    include_sensor_noise=False,
                    include_resistor_noise=False,
                    include_adc_noise=False,
                )
                measured_hall_voltage_v = np.mean(
                    actual_capture.adc_reconstructed_voltage_v[:STAGE2_SENSOR_OBSERVATION_COUNT, settled_slice],
                    axis=1,
                )
                monitor_voltage_v = float(np.mean(
                    actual_capture.adc_reconstructed_voltage_v[STAGE2_AIN10_ADC_CHANNEL_INDEX, settled_slice]
                ))
                estimated_supply_v = float(
                    estimate_sensor_supply_from_monitor_voltage(
                        monitor_voltage_v, monitor_ratio
                    )
                )
                field_truth_mt = np.mean(
                    actual_capture.magnetic_field_mt[:, settled_slice],
                    axis=1,
                )
                uncorrected_field_mt = (
                    measured_hall_voltage_v - calibration_zero_v
                ) / calibration_sensitivity_v_per_mt
                monitor_compensated_field_mt = compensate_ratiometric_hall_field(
                    measured_hall_voltage_v,
                    estimated_supply_v,
                    calibration_zero_v,
                    calibration_sensitivity_v_per_mt,
                )
                oracle_compensated_field_mt = compensate_ratiometric_hall_field(
                    measured_hall_voltage_v,
                    sensor_supply_v,
                    calibration_zero_v,
                    calibration_sensitivity_v_per_mt,
                )
                uncorrected_error = uncorrected_field_mt - field_truth_mt
                monitor_compensated_error = monitor_compensated_field_mt - field_truth_mt
                oracle_compensated_error = oracle_compensated_field_mt - field_truth_mt
                ratiometric_field_compensation_cases.append({
                    "sensor_supply_v": sensor_supply_v,
                    "adc_input_resistance_ohm_at_25c": adc_input_resistance_ohm,
                    "loaded_divider_ratio": monitor_ratio,
                    "sensitivity_ratiometry_error_fraction": sensitivity_error,
                    "quiescent_ratiometry_error_fraction": quiescent_error,
                    "field_truth_mean_mt": float(np.mean(field_truth_mt)),
                    "monitor_voltage_reconstructed_v": monitor_voltage_v,
                    "estimated_sensor_supply_v": estimated_supply_v,
                    "monitor_supply_estimation_error_v": estimated_supply_v - sensor_supply_v,
                    "uncorrected_field_estimate_mean_mt": float(np.mean(uncorrected_field_mt)),
                    "uncorrected_field_error_mean_mt": float(np.mean(uncorrected_error)),
                    "uncorrected_field_error_max_abs_mt": float(np.max(np.abs(uncorrected_error))),
                    "monitor_compensated_field_estimate_mean_mt": float(np.mean(monitor_compensated_field_mt)),
                    "monitor_compensated_field_error_mean_mt": float(np.mean(monitor_compensated_error)),
                    "monitor_compensated_field_error_max_abs_mt": float(np.max(np.abs(monitor_compensated_error))),
                    "oracle_compensated_field_error_max_abs_mt": float(np.max(np.abs(oracle_compensated_error))),
                    "hall_output_rail_clip_count": int(np.count_nonzero(actual_capture.hall_output_rail_clipped)),
                    "adc_clip_count": int(np.count_nonzero(actual_capture.adc_clipped)),
                    "per_channel_monitor_compensated_error_mt": monitor_compensated_error.tolist(),
                })
    ratiometric_field_compensation_summary = {
        "case_count": len(ratiometric_field_compensation_cases),
        "max_abs_uncorrected_field_error_mt": max(
            case["uncorrected_field_error_max_abs_mt"]
            for case in ratiometric_field_compensation_cases
        ),
        "max_abs_monitor_compensated_field_error_mt": max(
            case["monitor_compensated_field_error_max_abs_mt"]
            for case in ratiometric_field_compensation_cases
        ),
        "max_abs_oracle_compensated_field_error_mt": max(
            case["oracle_compensated_field_error_max_abs_mt"]
            for case in ratiometric_field_compensation_cases
        ),
        "max_abs_monitor_supply_estimation_error_v": max(
            abs(case["monitor_supply_estimation_error_v"])
            for case in ratiometric_field_compensation_cases
        ),
        "max_abs_5v_reference_field_error_mt": max(
            case["monitor_compensated_field_error_max_abs_mt"]
            for case in ratiometric_field_compensation_cases
            if case["sensor_supply_v"] == STAGE2_CALIBRATION_REFERENCE_SUPPLY_V
        ),
        "minimum_nonreference_error_reduction_factor": min(
            case["uncorrected_field_error_max_abs_mt"]
            / case["monitor_compensated_field_error_max_abs_mt"]
            for case in ratiometric_field_compensation_cases
            if case["sensor_supply_v"] != STAGE2_CALIBRATION_REFERENCE_SUPPLY_V
        ),
    }
    temperature_compensation = build_temperature_compensation_sweep()

    string_field_amplitude_sweep = []
    for amplitude_scale in STAGE2_STRING_AMPLITUDE_STRESS_SCALES:
        scaled_scenarios = tuple(
            replace(
                scenario,
                plucks=tuple(
                    replace(pluck, amplitude_mt=pluck.amplitude_mt * amplitude_scale)
                    for pluck in scenario.plucks
                ),
            )
            for scenario in scenarios
        )
        amplitude_capture = simulate_stage2_capture(
            scaled_scenarios,
            sensor_variant="A2",
            sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ,
            sample_count=STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
            variation_seed=STAGE2_CHANNEL_VARIATION_SEED,
            static_bias_mt=STAGE2_NOMINAL_STATIC_BIAS_MT,
            ambient_field_mt=STAGE2_NOMINAL_AMBIENT_FIELD_MT,
            spatial_model=reference_spatial_model,
            thermal_scenario=reference_thermal_scenario,
            adc_snr_db=reference_adc_snr_db,
            analog_path=reference_analog_path,
            include_sensor_noise=False,
            include_resistor_noise=False,
            include_adc_noise=False,
        )
        dynamic_field = amplitude_capture.magnetic_field_mt - (
            STAGE2_NOMINAL_STATIC_BIAS_MT + STAGE2_NOMINAL_AMBIENT_FIELD_MT
        )
        string_field_amplitude_sweep.append({
            "amplitude_scale": amplitude_scale,
            "peak_abs_dynamic_field_mt": float(np.max(np.abs(dynamic_field))),
            "dynamic_field_min_mt": float(np.min(dynamic_field)),
            "dynamic_field_max_mt": float(np.max(dynamic_field)),
            "absolute_field_min_mt": float(np.min(amplitude_capture.magnetic_field_mt)),
            "absolute_field_max_mt": float(np.max(amplitude_capture.magnetic_field_mt)),
            "hall_linear_fraction": float(np.mean(amplitude_capture.hall_in_linear_range)),
            "hall_output_rail_clip_count": int(np.count_nonzero(amplitude_capture.hall_output_rail_clipped)),
            "adc_clip_count": int(np.count_nonzero(amplitude_capture.adc_clipped)),
        })

    field_sweep = []
    for name in ("A2", "A3", "A4"):
        variant = drv5055_variant(name)
        for field_limit in design_field_candidates:
            output_min, output_max = variant.output_bounds_for_field(field_limit)
            field_sweep.append(
                {
                    "variant": name,
                    "field_envelope_mt": field_limit,
                    "sensor_linear_range_margin_mt": variant.linear_field_range_mt_minimum_at_25c - field_limit,
                    "within_sensor_linear_range": field_limit <= variant.linear_field_range_mt_minimum_at_25c,
                    "output_min_v_corner": output_min,
                    "output_max_v_corner": output_max,
                    "within_sensor_output_rails": (
                        output_min >= variant.output_min_v
                        and output_max <= variant.supply_nominal_v - variant.output_headroom_v
                    ),
                }
            )

    spatial_sweep = []
    for sigma_fraction in STAGE2_SPATIAL_SIGMA_SWEEP_PITCH_FRACTIONS:
        spatial = SpatialHallArrayModel(gaussian_sigma_pitch_fraction=sigma_fraction)
        matrix = spatial.sensitivity_matrix()
        adjacent = [
            float(matrix[string_index + 1, string_index + offset])
            for string_index in range(STAGE2_STRING_COUNT)
            for offset in (-1, 1)
            if 0 <= string_index + offset < STAGE2_STRING_COUNT
        ]
        spatial_sweep.append(
            {
                "sigma_pitch_fraction": sigma_fraction,
                "nearest_adjacent_response_fraction_min": min(adjacent),
                "nearest_adjacent_response_fraction_max": max(adjacent),
                "outer_reference_response_fraction_left": float(matrix[0, 0]),
                "outer_reference_response_fraction_right": float(matrix[STAGE2_SENSOR_OBSERVATION_COUNT - 1, STAGE2_STRING_COUNT - 1]),
                "matrix_9_sensors_by_7_strings": matrix.tolist(),
            }
        )

    default_variant = drv5055_variant("A2")
    path = Stage2AnalogPath()
    resistor_noise_budget = passive_resistor_noise_budget(
        path, sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ
    )
    resistor_noise_lower = passive_resistor_noise_budget(
        path, sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ, response_sensitivity="lower"
    )
    resistor_noise_upper = passive_resistor_noise_budget(
        path, sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ, response_sensitivity="upper"
    )

    def noise_sensitivity_values(budget: dict) -> dict:
        def rms_fields(source: dict) -> dict:
            return {
                "in_band_noise_rms_v": source["in_band_noise_rms_v"],
                "aliased_output_noise_rms_v": source["aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": source["sampled_total_output_noise_rms_v"],
            }

        return {
            "r1": rms_fields(budget["r1"]),
            "r2": rms_fields(budget["r2"]),
            "combined": {
                "in_band_noise_rms_v": budget["combined_output_noise_rms_v"],
                "aliased_output_noise_rms_v": budget["combined_aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": budget["combined_sampled_total_output_noise_rms_v"],
            },
        }

    resistor_noise_budget["adc_response_sensitivity_envelope"] = {
        "status": "approximate_plot_read_sensitivity_not_guaranteed_device_limits",
        "source": "TI ADS9324 SBASB22 Figure 6-33 pointwise typical-channel overlay envelope",
        "digitization_uncertainty_db_estimate": ADS9324_LOW_BW_DIGITIZATION_UNCERTAINTY_DB,
        "method": {
            "lower": "pointwise channel-overlay minimum minus 0.5 dB digitization uncertainty",
            "typical": "digitized Figure 6-32 ±5 V typical response",
            "upper": "pointwise channel-overlay maximum plus 0.5 dB digitization uncertainty",
        },
        "capture_uses": "typical",
        "estimates": {
            "lower": noise_sensitivity_values(resistor_noise_lower),
            "typical": noise_sensitivity_values(resistor_noise_budget),
            "upper": noise_sensitivity_values(resistor_noise_upper),
        },
        "limitations": [
            "The pointwise channel envelope can be formed by different channels at different frequencies; it is not a single measured channel response.",
            "The ±0.5 dB uncertainty is an engineering estimate for graph reading, not a TI tolerance.",
            "The typical ADS9324 graph is specified at maximum throughput; all modes remain sensitivity calculations for the 96 kSPS model.",
            "No response is inferred above the 500 kHz digitized data limit.",
        ],
    }

    resistor_noise_input_resistance_cases = []
    for case_name, input_resistance in (
        ("minimum", ADS9324_INPUT_RESISTANCE_MIN_OHM),
        ("typical", ADS9324_INPUT_RESISTANCE_TYP_OHM),
        ("maximum", ADS9324_INPUT_RESISTANCE_MAX_OHM),
    ):
        corner_path = Stage2AnalogPath(
            adc_input_resistance_ohm=input_resistance,
            adc_input_temperature_c=ADS9324_INPUT_REFERENCE_TEMPERATURE_C,
        )
        corner_budget = passive_resistor_noise_budget(
            corner_path, sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ, response_sensitivity="typical"
        )
        resistor_noise_input_resistance_cases.append({
            "case": case_name,
            "adc_input_resistance_ohm": input_resistance,
            "input_temperature_c": corner_path.adc_input_temperature_c,
            "r1": {
                "in_band_noise_rms_v": corner_budget["r1"]["in_band_noise_rms_v"],
                "aliased_output_noise_rms_v": corner_budget["r1"]["aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": corner_budget["r1"]["sampled_total_output_noise_rms_v"],
            },
            "r2": {
                "in_band_noise_rms_v": corner_budget["r2"]["in_band_noise_rms_v"],
                "aliased_output_noise_rms_v": corner_budget["r2"]["aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": corner_budget["r2"]["sampled_total_output_noise_rms_v"],
            },
            "combined": {
                "in_band_noise_rms_v": corner_budget["combined_output_noise_rms_v"],
                "aliased_output_noise_rms_v": corner_budget["combined_aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": corner_budget["combined_sampled_total_output_noise_rms_v"],
            },
        })
    resistor_noise_budget["adc_input_resistance_sensitivity"] = {
        "datasheet_reference": "TI ADS9324 SBASB22 Section 5.5 analog input characteristics",
        "input_resistance_ohm": {
            "minimum": ADS9324_INPUT_RESISTANCE_MIN_OHM,
            "typical": ADS9324_INPUT_RESISTANCE_TYP_OHM,
            "maximum": ADS9324_INPUT_RESISTANCE_MAX_OHM,
        },
        "capture_uses_input_resistance_ohm": path.adc_input_resistance_ohm,
        "input_temperature_c": ADS9324_INPUT_REFERENCE_TEMPERATURE_C,
        "other_noise_parameters": "nominal Stage 1 RC values, 10 pF typical ADC input capacitance, 25 °C resistor temperature and typical ADS9324 magnitude response held fixed",
        "status": "datasheet_input_resistance_corner_sensitivity_only",
        "cases": resistor_noise_input_resistance_cases,
        "limitations": [
            "Only the ADS9324 input-resistance minimum/typical/maximum values are varied; this is not a combined worst-case component or temperature sweep.",
            "The ADS9324 10 ppm/°C typical and 30 ppm/°C maximum input-resistance drift is reported separately; it is not multiplied into the full 0.8–1.2 MΩ corner range.",
            "The DRV5055 100 Ω source-resistance input remains unsupported and unchanged.",
            "The ADC response and resistor-noise alias integration retain the separate maximum-throughput/96 kSPS and 500 kHz limitations.",
        ],
    }

    # The existing 0–300 Ω points are deterministic sensitivity analysis, not a
    # vendor tolerance. Recompute only the passive-resistor noise transfers;
    # do not invent a separate noise source for the active Hall output stage.
    hall_source_resistance_points_ohm = STAGE2_HALL_SOURCE_RESISTANCE_ANALYSIS_POINTS_OHM
    hall_source_resistance_cases = []
    for source_resistance_ohm in hall_source_resistance_points_ohm:
        source_path = replace(
            path, source_resistance_ohm_assumption=source_resistance_ohm
        )
        source_budget = passive_resistor_noise_budget(
            source_path, sample_rate_hz=STAGE2_CAPTURE_SAMPLE_RATE_HZ, response_sensitivity="typical"
        )
        hall_source_resistance_cases.append({
            "hall_source_resistance_ohm_assumed": source_resistance_ohm,
            "is_nominal_capture_assumption": math.isclose(
                source_resistance_ohm, path.source_resistance_ohm_assumption
            ),
            "r1": {
                "in_band_noise_rms_v": source_budget["r1"]["in_band_noise_rms_v"],
                "aliased_output_noise_rms_v": source_budget["r1"]["aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": source_budget["r1"]["sampled_total_output_noise_rms_v"],
            },
            "r2": {
                "in_band_noise_rms_v": source_budget["r2"]["in_band_noise_rms_v"],
                "aliased_output_noise_rms_v": source_budget["r2"]["aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": source_budget["r2"]["sampled_total_output_noise_rms_v"],
            },
            "combined": {
                "in_band_noise_rms_v": source_budget["combined_output_noise_rms_v"],
                "aliased_output_noise_rms_v": source_budget["combined_aliased_output_noise_rms_v"],
                "sampled_total_output_noise_rms_v": source_budget["combined_sampled_total_output_noise_rms_v"],
            },
        })
    resistor_noise_budget["hall_source_resistance_sensitivity"] = {
        "status": "assumed_source_impedance_sensitivity_only_not_datasheet_range",
        "analysis_points_ohm": list(hall_source_resistance_points_ohm),
        "capture_uses_source_resistance_ohm_assumed": path.source_resistance_ohm_assumption,
        "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
        "adc_response_sensitivity": "typical",
        "fixed_parameters": "current Stage 1 R1/R2 and C1/C2 values, 25 °C passive-resistor temperature, ADS9324 1.0 MΩ typical input resistance and 10 pF typical input capacitance, and typical ADS9324 response held fixed",
        "cases": hall_source_resistance_cases,
        "limitations": [
            "The 0/50/100/150/200/300 Ω values are deterministic analysis points only; they are not TI minimum/typical/maximum output-resistance values, a tolerance range, or a production distribution.",
            "The 100 Ω nominal Hall source resistance remains unsupported and is not replaced by a claimed device value.",
            "Only the R1/R2 resistor-noise transfer is varied. The Hall output impedance is treated as a noiseless active-source parameter because no applicable source-noise spectrum or output-stage noise model is supplied.",
            "This sensitivity does not change nominal sampled captures, which continue to use the 100 Ω source-resistance assumption.",
            "The ADS9324 response and alias integration retain the maximum-throughput/96 kSPS and 500 kHz response-data limitations.",
        ],
    }
    adc_quantization_noise_rms = ads9324_quantization_noise_rms_v()
    adc_input_load_sweep = []
    input_load_frequencies_hz = STAGE2_ADS9324_INPUT_LOAD_ANALYSIS_FREQUENCIES_HZ
    for input_resistance in (
        ADS9324_INPUT_RESISTANCE_MIN_OHM,
        ADS9324_INPUT_RESISTANCE_TYP_OHM,
        ADS9324_INPUT_RESISTANCE_MAX_OHM,
    ):
        trial = Stage2AnalogPath(adc_input_resistance_ohm=input_resistance)
        response = trial.frequency_response(np.asarray(input_load_frequencies_hz))
        adc_input_load_sweep.append({
            "adc_input_resistance_ohm_at_25c": input_resistance,
            "adc_input_capacitance_f_typical": trial.adc_input_capacitance_f,
            "effective_adc_input_resistance_ohm": trial.effective_adc_input_resistance_ohm,
            "magnitude_db_by_frequency": {
                str(int(frequency)): float(20.0 * math.log10(abs(value)))
                for frequency, value in zip(input_load_frequencies_hz, response)
            },
        })

    adc_input_temperature_drift_sweep = []
    for temperature_c in ADS9324_OPERATING_TEMPERATURE_RANGE_C:
        for drift_ppm in (
            ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
            ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
        ):
            trial = Stage2AnalogPath(
                adc_input_temperature_c=temperature_c,
                adc_input_resistance_drift_ppm_per_c=drift_ppm,
            )
            adc_input_temperature_drift_sweep.append({
                "reference_input_resistance_ohm_at_25c": trial.adc_input_resistance_ohm,
                "temperature_c": temperature_c,
                "drift_ppm_per_c": drift_ppm,
                "effective_input_resistance_ohm": trial.effective_adc_input_resistance_ohm,
            })
    frequencies = STAGE2_AFE_FREQUENCY_RESPONSE_ANALYSIS_FREQUENCIES_HZ
    transfer = path.frequency_response(np.asarray(frequencies))
    low_bw_frequencies = np.asarray(
        ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ, dtype=np.float64
    )
    low_bw_typical_db = path.adc_low_bandwidth_magnitude_db(low_bw_frequencies)
    low_bw_channel_min_db, low_bw_channel_max_db = (
        path.adc_low_bandwidth_channel_envelope_db(low_bw_frequencies)
    )
    adc_capture_rate_comparison = []
    for capture_rate_hz in STAGE2_ADC_CAPTURE_RATE_COMPARISON_HZ:
        nyquist_hz = capture_rate_hz / 2.0
        comparison_frequencies = tuple(
            frequency for frequency in STAGE2_ADC_CAPTURE_RATE_COMPARISON_FREQUENCIES_HZ
            if frequency <= nyquist_hz
        )
        adc_db = path.adc_low_bandwidth_magnitude_db(
            np.asarray(comparison_frequencies, dtype=np.float64)
        )
        first_order_db = tuple(
            -10.0 * math.log10(
                1.0 + (frequency / path.adc_low_bandwidth_hz_typical) ** 2
            )
            for frequency in comparison_frequencies
        )
        adc_capture_rate_comparison.append({
            "sample_rate_hz": capture_rate_hz,
            "nyquist_hz": nyquist_hz,
            "frequencies_hz_at_or_below_nyquist": list(comparison_frequencies),
            "digitized_typical_magnitude_db": [float(value) for value in adc_db],
            "legacy_first_order_comparison_db": list(first_order_db),
        })
    source_impedance_sweep = []
    for source_resistance in STAGE2_HALL_SOURCE_RESISTANCE_ANALYSIS_POINTS_OHM:
        trial = Stage2AnalogPath(source_resistance_ohm_assumption=source_resistance)
        response = trial.frequency_response(np.asarray(frequencies))
        source_impedance_sweep.append(
            {
                "hall_source_resistance_ohm_assumed": source_resistance,
                "magnitude_db_by_frequency": {
                    str(int(frequency)): float(20.0 * math.log10(abs(value)))
                    for frequency, value in zip(frequencies, response)
                },
            }
        )

    a2_current = drv5055_variant("A2")
    sensor_count = STAGE2_SENSOR_OBSERVATION_COUNT
    nine_sensor_current_budget = {
        "datasheet_table_typical_ma_per_sensor": a2_current.supply_current_typical_ma_table,
        "datasheet_table_maximum_ma_per_sensor": a2_current.supply_current_maximum_ma_table,
        "typical_characteristics_graph_ma_per_sensor_near_25c": a2_current.supply_current_typical_ma_graph_near_25c,
        "nine_sensor_table_typical_ma": sensor_count * a2_current.supply_current_typical_ma_table,
        "nine_sensor_table_maximum_ma": sensor_count * a2_current.supply_current_maximum_ma_table,
        "nine_sensor_graph_typical_ma_near_25c": sensor_count * a2_current.supply_current_typical_ma_graph_near_25c,
        "sensor_count": sensor_count,
        "status": "unresolved_conflicting_datasheet_representations_do_not_close_regulator_budget",
    }
    report = {
        "status": "completed",
        "evidence_class": "datasheet_bounded_and_synthetic_stage2_model",
        "channel_architecture": {
            "string_count": STAGE2_STRING_COUNT,
            "hall_observation_count": STAGE2_SENSOR_OBSERVATION_COUNT,
            "outer_reference_observation_count": STAGE2_OUTER_REFERENCE_SENSOR_COUNT,
            "active_adc_channel_count": STAGE2_ACTIVE_ADC_CHANNEL_COUNT,
            "active_adc_channel_definition": "nine independent Hall observations plus the AIN10 V5_SENSOR rail monitor",
        },
        "model_scope": "seven plucked-string sources, nine spatial Hall observations, per-channel variation, DRV5055 typical propagation delay, Stage 1 passive AFE and ADS9324 quantizer",
        "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
        "sample_count_per_capture": STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT,
        "reference_string_fixture": serialize_reference_string_fixture(
            scenarios, reference_spatial_model
        ),
        "capture_configuration": {
            "shared_effective_parameters": {
                "thermal_scenario": asdict(reference_thermal_scenario),
                "adc_snr_db": reference_adc_snr_db,
                "adc_snr_provenance": "ADS9324 typical single-ended 5 V low-bandwidth SNR input to the synthetic Gaussian ADC-noise model; not a separate analog-noise measurement",
                "default_analog_path_parameters": asdict(reference_analog_path),
                "channel_variation_generation": {
                    "seed": STAGE2_CHANNEL_VARIATION_SEED,
                    "channel_count": STAGE2_SENSOR_OBSERVATION_COUNT,
                    "bandwidth_scale_bounds": list(STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS),
                    "extra_delay_s_bounds": list(STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S),
                    "noise_density_scale_bounds": list(STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS),
                    "sampler_classification": "deterministic stress corners, not a production yield distribution",
                },
                "resolved_channel_variations_by_sensor_variant": {
                    name: [asdict(item) for item in variations]
                    for name, variations in reference_channel_variations.items()
                },
            },
            "nominal_variant_captures": {
                "sensor_variants": ["A2", "A3", "A4"],
                "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                "sample_count": STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT,
                "duration_s": STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT / STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                "random_seed": STAGE2_RANDOM_SEED,
                "channel_variation_seed": STAGE2_CHANNEL_VARIATION_SEED,
                "sensor_supply_v": STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
                "static_bias_mt": STAGE2_NOMINAL_STATIC_BIAS_MT,
                "ambient_field_mt": STAGE2_NOMINAL_AMBIENT_FIELD_MT,
                "noise_enabled": {"hall_sensor": True, "passive_resistors": True, "adc": True},
                "analog_path_parameters": asdict(reference_analog_path),
                "thermal_scenario": asdict(reference_thermal_scenario),
                "adc_snr_db": reference_adc_snr_db,
                "channel_variation_source": (
                    "shared_effective_parameters.resolved_channel_variations_by_sensor_variant"
                ),
            },
            "supply_and_monitor_sweeps": {
                "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                "sample_count": STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
                "random_seed": None,
                "channel_variation_seed": STAGE2_CHANNEL_VARIATION_SEED,
                "random_seed_note": "noise disabled; stochastic-noise RNG is not consumed",
                "sensor_variant": "A2",
                "thermal_scenario": asdict(reference_thermal_scenario),
                "adc_snr_db": reference_adc_snr_db,
                "nominal_static_bias_mt": STAGE2_NOMINAL_STATIC_BIAS_MT,
                "nominal_ambient_field_mt": STAGE2_NOMINAL_AMBIENT_FIELD_MT,
                "noise_enabled": {"hall_sensor": False, "passive_resistors": False, "adc": False},
                "supply_ratiometry": {
                    "sensor_supply_values_v": list(STAGE2_SUPPLY_CORNER_VALUES_V),
                    "adc_input_resistance_ohm": reference_analog_path.adc_input_resistance_ohm,
                    "sensitivity_ratiometry_error_values_nonreference_vcc": [
                        DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
                        DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX
                    ],
                    "quiescent_ratiometry_error_values_nonreference_vcc": [
                        -DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION,
                        DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL
                    ],
                    "5v_reference_ratiometry_errors": [STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION],
                    "analog_path_parameters": asdict(reference_analog_path),
                    "channel_variations": [
                        asdict(item) for item in reference_channel_variations["A2"]
                    ],
                },
                "sensor_rail_monitor": {
                    "sensor_supply_values_v": list(STAGE2_SUPPLY_CORNER_VALUES_V),
                    "adc_input_resistance_corner_values_ohm": [
                        ADS9324_INPUT_RESISTANCE_MIN_OHM,
                        ADS9324_INPUT_RESISTANCE_TYP_OHM,
                        ADS9324_INPUT_RESISTANCE_MAX_OHM,
                    ],
                    "analog_path_parameters_by_adc_input_resistance": [
                        asdict(Stage2AnalogPath(adc_input_resistance_ohm=value))
                        for value in (
                            ADS9324_INPUT_RESISTANCE_MIN_OHM,
                            ADS9324_INPUT_RESISTANCE_TYP_OHM,
                            ADS9324_INPUT_RESISTANCE_MAX_OHM,
                        )
                    ],
                    "channel_variations": [
                        asdict(item) for item in reference_channel_variations["A2"]
                    ],
                },
            },
            "field_headroom_stress": {
                "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                "sample_count": STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
                "random_seed": None,
                "channel_variation_seed": None,
                "channel_variation_source": "explicit worst-case HallChannelVariation repeated across nine channels",
                "field_bias_mt": [-STAGE2_HEADROOM_FIELD_LIMIT_MT, STAGE2_HEADROOM_FIELD_LIMIT_MT],
                "ambient_field_mt": STAGE2_ZERO_AMBIENT_FIELD_MT,
                "sensor_variant": "A2",
                "sensor_supply_values_v": list(STAGE2_HEADROOM_SUPPLY_VALUES_V),
                "sensitivity_ratiometry_error_fraction": DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN,
                "quiescent_ratiometry_error_fraction": -DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
                "sensitivity_scale": round(
                    a2_current.sensitivity_max_v_per_mt / a2_current.sensitivity_v_per_mt, STAGE2_REPORT_DECIMAL_PLACES
                ),
                "bandwidth_scale": 1.0,
                "extra_delay_s": 0.0,
                "noise_density_scale": 1.0,
                "channel_variation_corners_by_field_polarity": {
                    str(polarity): asdict(HallChannelVariation(
                        quiescent_fraction=(
                            drv5055_variant("A2").quiescent_ratio_min_at_25c
                            if polarity < 0 else drv5055_variant("A2").quiescent_ratio_max_at_25c
                        ),
                        sensitivity_scale=round(
                            a2_current.sensitivity_max_v_per_mt / a2_current.sensitivity_v_per_mt, STAGE2_REPORT_DECIMAL_PLACES
                        ),
                    ))
                    for polarity in STAGE2_BIPOLAR_FIELD_POLARITIES
                },
                "analog_path_parameters": asdict(reference_analog_path),
                "thermal_scenario": asdict(reference_thermal_scenario),
                "adc_snr_db": reference_adc_snr_db,
                "noise_enabled": {"hall_sensor": False, "passive_resistors": False, "adc": False},
            },
            "string_amplitude_stress": {
                "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                "sample_count": STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT,
                "random_seed": None,
                "channel_variation_seed": STAGE2_CHANNEL_VARIATION_SEED,
                "field_amplitude_scales": list(STAGE2_STRING_AMPLITUDE_STRESS_SCALES),
                "sensor_variant": "A2",
                "sensor_supply_v": STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
                "static_bias_mt": STAGE2_NOMINAL_STATIC_BIAS_MT,
                "ambient_field_mt": STAGE2_NOMINAL_AMBIENT_FIELD_MT,
                "analog_path_parameters": asdict(reference_analog_path),
                "thermal_scenario": asdict(reference_thermal_scenario),
                "adc_snr_db": reference_adc_snr_db,
                "channel_variations": [
                    asdict(item) for item in reference_channel_variations["A2"]
                ],
                "noise_enabled": {"hall_sensor": False, "passive_resistors": False, "adc": False},
            },
            "ratiometric_calibration": {
                "sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
                "sample_count": STAGE2_CALIBRATION_SAMPLE_COUNT,
                "random_seed": None,
                "channel_variation_seed": None,
                "channel_variation_source": "explicit nine-channel calibration_variations tuple; no RNG used",
                "reference_supply_v": STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
                "field_points_mt": list(STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT),
                "settled_slice_start": STAGE2_CALIBRATION_SAMPLE_COUNT // 2,
                "settled_slice_end": STAGE2_CALIBRATION_SAMPLE_COUNT,
                "noise_enabled": {"hall_sensor": False, "passive_resistors": False, "adc": False},
                "calibration_variation_count": STAGE2_SENSOR_OBSERVATION_COUNT,
                "calibration_capture_clipping_cases": calibration_capture_clipping_cases,
                "calibration_channel_variations": [
                    asdict(item) for item in calibration_variations
                ],
                "sensor_variant": "A2",
                "actual_capture_field_bias_mt": STAGE2_NOMINAL_STATIC_BIAS_MT,
                "actual_capture_ambient_field_mt": STAGE2_ZERO_AMBIENT_FIELD_MT,
                "actual_sensor_supply_values_v": list(STAGE2_SUPPLY_CORNER_VALUES_V),
                "actual_sensitivity_ratiometry_error_values_nonreference_vcc": [
                    DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN, 0.0,
                    DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX
                ],
                "actual_quiescent_ratiometry_error_values_nonreference_vcc": [
                    -DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL, 0.0,
                    DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL
                ],
                "adc_input_resistance_corner_values_ohm": [
                    ADS9324_INPUT_RESISTANCE_MIN_OHM,
                    ADS9324_INPUT_RESISTANCE_TYP_OHM,
                    ADS9324_INPUT_RESISTANCE_MAX_OHM,
                ],
                "analog_path_parameters_by_adc_input_resistance": [
                    asdict(Stage2AnalogPath(adc_input_resistance_ohm=value))
                    for value in (
                        ADS9324_INPUT_RESISTANCE_MIN_OHM,
                        ADS9324_INPUT_RESISTANCE_TYP_OHM,
                        ADS9324_INPUT_RESISTANCE_MAX_OHM,
                    )
                ],
                "thermal_scenario": asdict(reference_thermal_scenario),
                "adc_snr_db": reference_adc_snr_db,
            },
            "random_seed_semantics": (
                "random_seed controls injected stochastic noise; channel_variation_seed "
                "controls generated per-channel corner stress. Calibration supplies an "
                "explicit nine-channel variation tuple and disables noise, so neither seed "
                "is consumed for that fixture. The reference oscillator fixture is deterministic."
            ),
        },
        "magnetic_bias_reference": {
            "status": "reference_based_working_assumption_not_product_measurement",
            "source": "K&J Magnetics, Neodymium Electric Guitar Pickups, last updated 2024-12-31",
            "source_url": "https://www.kjmagnetics.com/blog/neodymium-guitar-pickups",
            "reported_string_height_field_gauss": {
                "observed_typical_low": STAGE2_PICKUP_REFERENCE_TYPICAL_LOW_GAUSS,
                "observed_typical_high": STAGE2_PICKUP_REFERENCE_TYPICAL_HIGH_GAUSS,
                "highest_observed_in_sample": STAGE2_PICKUP_REFERENCE_HIGHEST_OBSERVED_GAUSS,
            },
            "converted_field_mt": {
                "observed_typical_range": list(STAGE2_MAGNETIC_FIELD_WORKING_REFERENCE_RANGE_MT),
                "highest_observed_in_sample": STAGE2_MAGNETIC_FIELD_HIGHER_REFERENCE_STRESS_MT,
            },
            "working_nominal_bias_mt": STAGE2_NOMINAL_STATIC_BIAS_MT,
            "working_bias_range_mt": list(STAGE2_MAGNETIC_FIELD_WORKING_REFERENCE_RANGE_MT),
            "higher_reference_stress_mt": STAGE2_MAGNETIC_FIELD_HIGHER_REFERENCE_STRESS_MT,
            "conservative_design_field_stress_mt": STAGE2_CONSERVATIVE_SENSOR_HEADROOM_STRESS_MT,
            "capture_nominal_bias_mt": STAGE2_NOMINAL_STATIC_BIAS_MT,
            "capture_ambient_field_mt": STAGE2_NOMINAL_AMBIENT_FIELD_MT,
            "limitations": [
                "The source reports measurements above a different commercial pickup at string height; it is a practical scale reference, not a measurement at this design's Hall die or magnet geometry.",
                "The 8 mT nominal and 6–10 mT working range are provisional modeling assumptions selected from that reference; the 15 mT value is the highest reported in that small sample, not a universal maximum.",
                "The ±36 mT field remains a conservative design stress point and is not inferred from the reference pickup measurements.",
            ],
        },
        "string_field_amplitude": {
            "status": "synthetic_magnetic_observation_input_not_displacement_calibration",
            "reference_case_peak_amplitude_mt_by_string": [
                max((pluck.amplitude_mt for pluck in scenario.plucks), default=0.0)
                for scenario in scenarios
            ],
            "stress_amplitude_scales": list(STAGE2_STRING_AMPLITUDE_STRESS_SCALES),
            "cases": string_field_amplitude_sweep,
            "limitations": [
                "Pluck amplitudes are already expressed as magnetic-field-equivalent synthetic inputs in mT.",
                "The scale sweep is a sensitivity fixture; no millimetre-to-mT transfer function is claimed.",
            ],
        },
        "sensor_variants": variant_results,
        "drv5055_sensor_response": {
            "datasheet_reference": "TI DRV5055 SBAS640C Rev C, June 2026, Section 5.5",
            "specified_sensing_bandwidth_hz_typical": drv5055_variant("A2").bandwidth_hz_typical,
            "specified_propagation_delay_s_typical": drv5055_variant("A2").propagation_delay_s_typical,
            "channel_extra_delay_assumption_s": list(STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S),
            "modeled_signal_path": "first-order 20 kHz typical-bandwidth proxy followed by 10 µs typical scalar propagation delay and a separate 0–2 µs assumed per-channel delay stress",
            "frequency_response_curve_available_in_datasheet": False,
            "bandwidth_min_max_limits_published": False,
            "propagation_delay_min_max_limits_published": False,
            "model_notes": [
                "TI specifies a 20 kHz typical sensing bandwidth and 10 µs typical delay from a change in magnetic field to a change in output.",
                "The datasheet does not provide a magnitude/phase frequency-response curve or minimum/maximum bandwidth/delay distribution; the first-order sensor filter shape remains a proxy, not a validated vendor transfer function.",
                "The 10 µs typical propagation delay is applied as the base delay to every Hall channel. The additional 0–2 µs channel-to-channel spread is an engineering stress assumption, not a TI specification.",
            ],
        },
        "temperature_compensation": temperature_compensation,
        "sensor_rail_monitor": {
            "status": "synthetic_loaded_divider_capture_and_adc_quantization_verified",
            "signal": "AIN10 / V5_SENSOR monitor",
            "divider": {
                "top_resistance_ohm": STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM,
                "bottom_resistance_ohm": STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM,
                "ideal_unloaded_ratio": 0.5,
            },
            "adc_input_resistance_ohm": {
                "minimum": ADS9324_INPUT_RESISTANCE_MIN_OHM,
                "typical": ADS9324_INPUT_RESISTANCE_TYP_OHM,
                "maximum": ADS9324_INPUT_RESISTANCE_MAX_OHM,
            },
            "cases": sensor_rail_monitor_sweep,
            "limitations": [
                "The 10 kΩ / 10 kΩ divider uses the Stage 1 nominal values; divider-resistor tolerance and calibration error are not included in this increment.",
                "ADS9324 input resistance is applied as a DC load across the divider bottom resistor; the 10 pF input capacitance is not a DC loading term.",
                "Monitor voltage is quantized by the ADS9324 model but no independent monitor-channel calibration or sensor-rail noise spectrum is invented.",
            ],
        },
        "differential_source_impedance_matching": differential_source_matching,
        "ain10_ratiometric_field_compensation": {
            "status": "synthetic_per_channel_reference_calibration_and_quantized_monitor_compensation_tested",
            "reference_supply_v": STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
            "calibration_method": "per-channel simulated zero-field and 10 mT field-equivalent captures at 5 V; calibration fixture only, not a specified physical calibration procedure",
            "calibration_channel_quiescent_fraction_corners": q_calibration_corners.tolist(),
            "calibration_channel_sensitivity_scale_corners": sensitivity_calibration_corners.tolist(),
            "calibration_sample_count": compensation_sample_count,
            "calibration_field_points_mt": list(STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT),
            "settled_samples_used": int(compensation_sample_count - settled_slice.start),
            "sensor_supply_cases_v": list(STAGE2_SUPPLY_CORNER_VALUES_V),
            "adc_input_resistance_cases_ohm": [
                ADS9324_INPUT_RESISTANCE_MIN_OHM,
                ADS9324_INPUT_RESISTANCE_TYP_OHM,
                ADS9324_INPUT_RESISTANCE_MAX_OHM,
            ],
            "ratiometry_error_cases": "SRE ±2.5% datasheet min/max and QRE ±0.2% typical-only at 4.5 V and 5.5 V; both errors zero at the 5 V reference",
            "method": {
                "monitor": "estimate V5_SENSOR from the actual reconstructed AIN10 ADC voltage divided by the loaded 10 kΩ / 10 kΩ divider ratio",
                "uncorrected": "apply the 5 V per-channel zero and sensitivity calibration without scaling by measured V5_SENSOR",
                "monitor_compensated": "scale the per-channel 5 V zero and sensitivity calibration by the AIN10-estimated V5_SENSOR / 5 V before solving for magnetic field",
                "oracle_compensated": "same calculation using exact simulated V5_SENSOR; reference only to separate monitor quantization error from SRE/QRE residual",
            },
            "cases": ratiometric_field_compensation_cases,
            "summary": ratiometric_field_compensation_summary,
            "limitations": [
                "The per-channel calibration uses simulated 0 mT and 10 mT captures at 5 V; it is not a defined physical calibration procedure or proof that such a known field is available in the finished instrument.",
                "SRE ±2.5% and QRE ±0.2% are applied as independent device-level stress corners; QRE remains typical-only and neither term is a production distribution.",
                "The monitor divider ratio uses nominal 10 kΩ resistors and the modeled ADS9324 input-resistance corner. Divider tolerance, production calibration and monitor thermal/noise characterization are not included.",
                "The synthetic test uses a settled constant field to isolate supply compensation from musical transients, sensor/AFE dynamics and DSP latency. Streaming behavior remains future work.",
            ],
        },
        "drv5055_supply_ratiometry": {
            "datasheet_reference": "TI DRV5055 SBAS640C Rev C, June 2026, Sections 5.6 and 6.3.4, Equations 3 and 4",
            "recommended_supply_range_v": [DRV5055_SUPPLY_MIN_V, DRV5055_SUPPLY_MAX_V],
            "reference_supply_v": STAGE2_CALIBRATION_REFERENCE_SUPPLY_V,
            "sensitivity_ratiometry_error_fraction_min_typ_max": [DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION, DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX],
            "quiescent_ratiometry_error_fraction_typical_stress": [-DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL, STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION, DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL],
            "quiescent_ratiometry_error_status": "±0.2% typical only; not a min/max production limit",
            "sensitivity_ratiometry_error_status": "±2.5% datasheet min/max at TA=25°C relative to the 5 V reference",
            "scaling_equations": {
                "sensitivity": "S(VCC) = S(5V) × (VCC/5V) × (1 − SRE)",
                "quiescent": "VQ(VCC) = VQ(5V) × (VCC/5V) × (1 − VQRE), plus the separate ±1% × VCC typical temperature drift model",
            },
            "field_limit_method": "For each channel, derive negative and positive field headroom from its supply-scaled quiescent voltage, sensitivity, and 0.2 V to VCC−0.2 V output interval; cap each side by the published 5 V variant BL value. This is a calculated 4.5–5.5 V projection, not a separately specified TI BL limit at each supply.",
            "cases": supply_ratiometry_sweep,
            "field_headroom_stress_cases": supply_field_headroom_stress,
            "limitations": [
                "The 5 V point is the ratiometry reference, so its SRE and QRE are zero by definition; nonzero error combinations are evaluated only at 4.5 V and 5.5 V.",
                "The ±0.2% QRE value is a typical-only datasheet value. The ±0.2% cases are stress scenarios, not a guaranteed device limit or production distribution.",
                "The ±2.5% SRE min/max is applied as an independent supply-ratiometry corner on top of the 5 V sensitivity min/typ/max used by the per-channel model; no correlation between these specifications is assumed.",
                "The ADS9324 model retains its ±5 V quantizer range. At high sensor supply and high magnetic field, the ADC can become the limiting stage before the DRV5055 output rail; the report keeps sensor-rail and ADC clipping counts separate.",
            ],
        },
        "field_envelope_sweep": field_sweep,
        "spatial_response_proxy_sweep": spatial_sweep,
        "afe_frequency_response_db": {
            str(int(frequency)): float(20.0 * math.log10(abs(value)))
            for frequency, value in zip(frequencies, transfer)
        },
        "hall_source_impedance_sweep": source_impedance_sweep,
        "ads9324_input_load": {
            "datasheet_reference": "TI ADS9324 SBASB22 Rev Dec 2025, Section 5.5",
            "input_resistance_ohm": {
                "minimum": ADS9324_INPUT_RESISTANCE_MIN_OHM,
                "typical": ADS9324_INPUT_RESISTANCE_TYP_OHM,
                "maximum": ADS9324_INPUT_RESISTANCE_MAX_OHM,
            },
            "input_capacitance_f_typical": ADS9324_INPUT_CAPACITANCE_TYP_F,
            "input_resistance_drift_ppm_per_c": {
                "typical": ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
                "maximum": ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
            },
            "operating_temperature_range_c": list(ADS9324_OPERATING_TEMPERATURE_RANGE_C),
            "resistance_corner_sweep": adc_input_load_sweep,
            "temperature_drift_projection": adc_input_temperature_drift_sweep,
            "model_notes": [
                "The AINP 10 pF typical capacitance is lumped to ground at the last passive-filter node.",
                "The 0.8–1.2 MΩ limits are swept as input-resistance corners at the 25 °C reference point.",
                "The 10 ppm/°C typical and 30 ppm/°C maximum input-impedance drift is projected separately from nominal 1 MΩ so the full resistance min/max and temperature drift are not blindly double-counted.",
                "The ADS9324 low-bandwidth response uses the manually digitized typical ±5 V magnitude curves from Figures 6-32/6-33; its 6.2 µs typical phase delay is applied separately as a scalar bulk delay.",
            ],
        },
        "ads9324_low_bandwidth_filter": {
            "datasheet_reference": "TI ADS9324 SBASB22 Rev Dec 2025, Section 5.5 and Figures 6-32/6-33, page 22",
            "filter_mode": "low-bandwidth",
            "input_range_v_peak": ADS9324_SNR_FULL_SCALE_PEAK_V,
            "typical_minus_3db_frequency_hz": path.adc_low_bandwidth_hz_typical,
            "typical_phase_delay_s": path.adc_low_bandwidth_phase_delay_s_typical,
            "magnitude_response": {
                "frequency_hz": [float(value) for value in low_bw_frequencies],
                "typical_db": [float(value) for value in low_bw_typical_db],
                "channel_overlay_approximate_min_db": [
                    float(value) for value in low_bw_channel_min_db
                ],
                "channel_overlay_approximate_max_db": [
                    float(value) for value in low_bw_channel_max_db
                ],
                "digitization_method": "Manual graph-coordinate reading from the ±5 V trace in Figure 6-32 and channel overlay in Figure 6-33; values rounded to 0.1 dB; exact published 25.5 kHz / -3 dB anchor retained; interpolation is linear in dB versus log10(frequency).",
                "digitization_uncertainty_db_estimate": ADS9324_LOW_BW_DIGITIZATION_UNCERTAINTY_DB,
                "channel_envelope_status": "approximate visual envelope of typical channel curves; not guaranteed min/max device limits",
            },
            "sample_rate_comparison": adc_capture_rate_comparison,
            "model_notes": [
                "The magnitude curve is a manually digitized typical reference from TI's 25 °C, maximum-throughput typical-characteristics plots; it is not a guaranteed production envelope.",
                "The specified 6.2 µs typical phase delay is applied as one scalar bulk delay. No frequency-dependent phase or group-delay curve is inferred.",
                "The magnitude response is applied as an offline zero-phase FFT block operation with edge padding, then the scalar bulk delay is applied separately; it is not a causal streaming-filter implementation.",
                "The response is shown for 64, 96 and 128 kSPS only as a sample-rate/Nyquist comparison. TI's plot condition is maximum throughput; none of these capture rates is newly characterized by this model.",
                "The legacy first-order 25.5 kHz pole is retained in the report only as a labelled comparison and is no longer used by the capture model.",
            ],
        },
        "passive_resistor_noise": {
            "model": "Johnson-Nyquist thermal noise with one-sided PSD 4*k*T*R",
            "datasheet_reference": "Stage 1 passive AFE topology; resistor values are candidate model inputs, not selected physical components",
            **resistor_noise_budget,
            "model_notes": [
                "R1 and R2 are each nominally 680 Ω in the current Stage 1 candidate; the source impedance remains an unsupported 100 Ω assumption and is not assigned an independent resistor-noise source.",
                "The 25 °C default resistor-noise temperature is explicit and configurable through Stage2AnalogPath.passive_resistor_temperature_c; it is independent of the sensor/magnet and ADC input-impedance temperatures.",
                "Each resistor is modeled as an independent series Johnson-noise source and propagated through its own nodal transfer function, including the loaded two-pole passive network and the digitized ADS9324 response.",
                "The sampled-noise PSD includes independent alias folds through the 500 kHz digitized ADS9324 response limit.",
                "Reusing the typical maximum-throughput ADS9324 response at 96 kSPS is a sensitivity reference, not a characterized 96 kSPS response; analog noise above 500 kHz is excluded rather than extrapolated.",
            ],
            "adc_reference_noise": {
                "status": "not_separately_modelled_no_sourced_spectral_or_integrated_noise_specification",
                "reason": "TI ADS9324 SBASB22 recommends reference bypassing to filter reference noise but does not specify a reference-noise density or integrated-noise value. The measured ADC SNR remains the aggregate converter-noise reference; no extra reference term is invented.",
            },
            "interference": {
                "status": "not_injected_in_this_increment",
                "reason": "No calibrated pickup/ambient interference spectrum is available. Existing deterministic ambient-field scenarios remain explicit signal/disturbance fixtures, not a fabricated stochastic noise spectrum.",
            },
        },
        "ads9324_snr": {
            "datasheet_reference": "TI ADS9324 SBASB22 Rev Dec 2025, Section 5.5, AC performance — single-ended",
            "snr_db": {
                "minimum": ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB,
                "typical": ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB,
            },
            "test_conditions": {
                "input_mode": "single-ended",
                "filter_mode": "low-bandwidth",
                "input_range_v_peak": ADS9324_SNR_FULL_SCALE_PEAK_V,
                "input_level_dbfs": ADS9324_SNR_TEST_LEVEL_DBFS,
                "input_frequency_hz": ADS9324_SNR_TEST_FREQUENCY_HZ,
                "datasheet_test_throughput_sps": ADS9324_MAX_THROUGHPUT_SPS,
                "minimum_maximum_temperature_range_c": list(ADS9324_OPERATING_TEMPERATURE_RANGE_C),
                "typical_temperature_c": ADS9324_INPUT_REFERENCE_TEMPERATURE_C,
            },
            "equivalent_input_noise_rms_v": {
                "minimum_snr_case": ads9324_snr_equivalent_noise_rms_v(
                    ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB
                ),
                "typical_snr_case": ads9324_snr_equivalent_noise_rms_v(
                    ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
                ),
            },
            "noise_decomposition": {
                "ideal_quantization_noise_rms_v": adc_quantization_noise_rms,
                "minimum_snr_residual_gaussian_noise_rms_v": ads9324_non_quantization_noise_rms_v(
                    ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB
                ),
                "typical_snr_residual_gaussian_noise_rms_v": ads9324_non_quantization_noise_rms_v(
                    ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB
                ),
                "decomposition_method": "Remove the ideal Δ/√12 quantizer variance from the measured SNR-equivalent total in quadrature; inject only the residual Gaussian term before the explicit 16-bit quantizer. Approximate because TI does not publish a component-level SNR noise split.",
            },
            "model_capture_sample_rate_hz": STAGE2_CAPTURE_SAMPLE_RATE_HZ,
            "model_notes": [
                "The -0.1 dBFS input level is included when converting SNR to equivalent RMS input noise.",
                "The datasheet AC table uses maximum throughput unless otherwise noted; the 96 kSPS capture reuses these test-condition values as reference scenarios and does not claim 96 kSPS characterization.",
                "The minimum and typical SNR values are mapped to scalar Gaussian-equivalent input noise. No spectral shape, distortion, crosstalk, or per-channel noise distribution is inferred.",
            ],
        },
        "sensor_power_budget": nine_sensor_current_budget,
        "assumption_register": {
            "magnetic_static_bias_mt": "The report uses an 8 mT nominal bias with 6–10 mT working corners, selected as a provisional scale reference from K&J Magnetics measurements of 60–100 gauss at string height; 15 mT is the highest value reported in that sample. The 36 mT value remains a separate conservative design stress. None is a measurement of this design.",
            "spatial_kernel": "Gaussian lateral response proxy with adjustable sigma; not a magnetostatic solution or measured sensor-to-string sensitivity map.",
            "string_motion_amplitude_mt": "The reference chord uses 0.25–0.42 mT magnetic-field-equivalent pluck inputs, with 0.5×/1×/2× stress scales reported. These are explicit synthetic inputs, not a calibrated displacement-to-field transfer.",
            "channel_bandwidth_scale": "±10% deterministic stress range around TI's 20 kHz typical sensing bandwidth; TI publishes no min/max frequency-response curve or per-device bandwidth distribution.",
            "channel_extra_delay_us": "0–2 µs additional deterministic channel-to-channel delay stress on top of TI's 10 µs typical propagation delay; the spread is not a published per-device tolerance.",
            "channel_noise_scale": "0.8–1.2 stress multiplier; no production noise distribution assumed.",
            "drv5055_supply_ratiometry": "Quiescent voltage and sensitivity scale with VCC/5 V per TI Rev C Section 6.3.4. Sensitivity SRE uses the datasheet ±2.5% min/max. QRE uses the ±0.2% typical-only value as a sensitivity stress, not a guaranteed limit.",
            "hall_source_resistance_ohm": "100 Ω nominal remains unsupported; a 0–300 Ω model sweep is included.",
            "hall_noise": "Noise samples are shaped with a one-pole spectrum and normalized to TI's 130 nT/√Hz × √20 kHz integrated-noise expression; this is not a measured noise spectrum.",
            "adc_noise": "ADS9324 single-ended, low-bandwidth, ±5 V SNR minimum/typical references (85.5/87 dB at -0.1 dBFS, 1 kHz) are total measured-noise equivalents. The ideal Δ/√12 quantizer contribution is removed in quadrature before the residual Gaussian term is injected, preventing it from being counted again by the explicit 16-bit quantizer. The table's maximum-throughput condition is not a 96 kSPS characterization and no device-specific spectrum is claimed.",
            "afe": "The Stage 1 passive RC ladder includes TI's 0.8–1.2 MΩ ADS9324 input-resistance bounds and 10 pF typical input capacitance; the ADS9324 10–30 ppm/°C input-impedance drift is projected separately. The DRV5055 sensing filter remains first-order; the ADS9324 low-bandwidth magnitude uses a manually digitized typical response and the separate scalar 6.2 µs phase delay.",
            "temperature": "DRV5055A magnetic temperature-compensation min/typ/max and TI's typical NdFeB/ferrite residual-induction coefficients feed a first-order model. Actual magnet grade/temperature and sensor-to-magnet thermal gradients remain unknown.",
        },
        "limitations": [
            "The default spatial Gaussian is only a tunable crosstalk stress proxy. A replaceable 9×7 matrix is supported; magnetostatic FEA or measurements improve physical fidelity but are not required to run the declared synthetic spatial-kernel sweep.",
            "String displacement-to-magnetic-field conversion is not known. Pluck amplitude in mT is a scenario parameter, now stress-scaled at 0.5×/1×/2×; physical displacement calibration remains a non-blocking evidence improvement.",
            "The pluck-position harmonic shape follows an ideal point-pluck string displacement series and omits stiffness inharmonicity, bridge/nut boundary loss, body coupling and pick mechanics.",
            "Attack, modal decay, muting and sympathetic resonator constants are synthetic scenarios, not measured string envelopes.",
            "Per-channel bandwidth scale, extra phase delay and noise multipliers are stress assumptions rather than datasheet min/max distributions. TI's 10 µs typical DRV5055 propagation delay is applied as a common base; the frequency-response shape remains a first-order proxy because the datasheet provides no response curve.",
            "DRV5055 A2/A3/A4 sensitivities and minimum linear field ranges are Rev C datasheet values at 5 V and 25 °C; no suffix is selected.",
            "The DRV5055 current table and current-vs-temperature graph disagree; the physical sensor rail budget remains an evidence follow-up.",
            "The 4.5–5.5 V DRV5055 supply sweep applies TI's ratiometric scaling and SRE/QRE terms. QRE is typical-only; the calculated supply-specific field limits are based on the scaled output headroom and are not separately listed TI min/max limits.",
            "The 100 Ω Hall source-resistance baseline remains an explicit engineering assumption. The 0–300 Ω noise/transfer sensitivity is modeled; vendor clarification or impedance measurement is a non-blocking evidence improvement.",
            "The ADS9324 is represented by its 16-bit ±5 V quantizer, digitized typical low-bandwidth magnitude response, separate scalar 6.2 µs phase delay, and Gaussian-equivalent SNR scenarios. The response plots are typical at 25 °C and maximum throughput; the 64/96/128 kSPS comparisons are not throughput characterization. No frequency-dependent phase curve, causal ADC filter, internal reference-noise spectrum, distortion, SAR macromodel, conversion sequencer or 24-bit serial-interface timing is modeled. The measured SNR total is decomposed into approximate ideal quantization and residual Gaussian terms to avoid double counting the quantizer.",
            "No SPICE vendor macromodel, schematic ERC, PCB, firmware timing, physical sensor measurement or bench validation is included.",
        ],
    }

    # Build the register from the live module namespaces and the exact fixture
    # and capture configuration returned above. The helper fails closed when
    # any public dataclass input or uppercase model constant lacks metadata.
    import magnetic_temperature as thermal_parameter_module
    from stage2_parameter_provenance import build_parameter_provenance_report

    report["parameter_provenance"] = build_parameter_provenance_report(
        globals(),
        vars(thermal_parameter_module),
        reference_fixture=report["reference_string_fixture"],
        capture_configuration=report["capture_configuration"],
    )
    report["clipping_disposition"] = build_stage2_clipping_disposition(report)
    return report
