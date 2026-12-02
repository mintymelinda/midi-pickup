"""Machine-checkable parameter provenance for the Stage 2 synthetic plant.

Every active model dataclass field and every public uppercase module constant
must have an evidence class, units, source and limitation. This is a synthetic
engineering register, not a claim that assumptions are physical measurements.
"""
from __future__ import annotations

import inspect

from dataclasses import MISSING, asdict, fields, is_dataclass
from typing import Any


EVIDENCE_CLASSES = {"datasheet-derived", "calculated", "assumed"}


def _meta(evidence: str, units: str, source: str, limitation: str) -> dict[str, str]:
    return {
        "evidence_class": evidence,
        "units": units,
        "source": source,
        "limitation": limitation,
    }


# Each field is intentionally named. A new dataclass field without an entry
# makes report generation fail, so model growth cannot silently evade review.
CLASS_FIELD_METADATA: dict[str, dict[str, dict[str, str]]] = {
    "DRV5055Variant": {
        "name": _meta("datasheet-derived", "variant", "TI DRV5055 Rev C, device ordering variants", "A2/A3/A4 are study candidates; no suffix is selected."),
        "sensitivity_v_per_mt": _meta("datasheet-derived", "V/mT", "TI DRV5055 Rev C, Electrical Characteristics at 5 V and 25 °C", "Typical nominal sensitivity, not a per-lot calibrated value."),
        "sensitivity_min_v_per_mt": _meta("datasheet-derived", "V/mT", "TI DRV5055 Rev C, Electrical Characteristics at 5 V and 25 °C", "Datasheet limit under stated conditions."),
        "sensitivity_max_v_per_mt": _meta("datasheet-derived", "V/mT", "TI DRV5055 Rev C, Electrical Characteristics at 5 V and 25 °C", "Datasheet limit under stated conditions."),
        "linear_field_range_mt_minimum_at_25c": _meta("datasheet-derived", "mT", "TI DRV5055 Rev C, magnetic sensing range and linear-range footnote", "Minimum linear range at 25 °C; actual system field headroom depends on bias and supply."),
        "output_noise_pp_mv_typical": _meta("datasheet-derived", "mV peak-to-peak", "TI DRV5055 Rev C, typical output-noise specification", "Typical value; not a guaranteed production maximum."),
        "supply_nominal_v": _meta("datasheet-derived", "V", "TI DRV5055 Rev C, electrical characteristics test condition", "5 V reference condition for the listed variant parameters."),
        "quiescent_min_v_at_5v_25c": _meta("datasheet-derived", "V", "TI DRV5055 Rev C, quiescent output limits", "Specified at 5 V and 25 °C; temperature drift is modeled separately."),
        "quiescent_typical_v_at_5v": _meta("datasheet-derived", "V", "TI DRV5055 Rev C, typical quiescent output", "Typical value, not a guaranteed nominal calibration."),
        "quiescent_max_v_at_5v_25c": _meta("datasheet-derived", "V", "TI DRV5055 Rev C, quiescent output limits", "Specified at 5 V and 25 °C; temperature drift is modeled separately."),
        "bandwidth_hz_typical": _meta("datasheet-derived", "Hz", "TI DRV5055 Rev C, typical sensing bandwidth", "20 kHz is typical; TI does not publish a guaranteed response curve or min/max channel bandwidth distribution."),
        "propagation_delay_s_typical": _meta("datasheet-derived", "s", "TI DRV5055 Rev C, typical propagation delay", "10 µs typical; no per-device min/max delay distribution is published."),
        "input_noise_density_mt_sqrt_hz_typical": _meta("datasheet-derived", "mT/√Hz", "TI DRV5055 Rev C, typical magnetic input-noise density", "A scalar density is used; no measured spectral shape is available."),
        "integrated_input_noise_pp_mt_typical": _meta("datasheet-derived", "mT peak-to-peak", "TI DRV5055 Rev C, typical integrated-noise statement", "Typical figure; not a measured noise spectrum for this pickup."),
        "output_min_v": _meta("datasheet-derived", "V", "TI DRV5055 Rev C, output swing characteristics", "Used as a simplified lower output-bound parameter."),
        "output_headroom_v": _meta("datasheet-derived", "V", "TI DRV5055 Rev C, output swing characteristics", "Simplified rail-headroom parameter; does not model load- or transient-dependent output behaviour."),
        "supply_current_typical_ma_table": _meta("datasheet-derived", "mA", "TI DRV5055 Rev C, electrical-characteristics current table", "The table conflicts with a higher typical-current graph; discrepancy remains unresolved."),
        "supply_current_maximum_ma_table": _meta("datasheet-derived", "mA", "TI DRV5055 Rev C, electrical-characteristics current table", "The table conflicts with a higher typical-current graph; physical regulator sizing is not closed."),
        "supply_current_typical_ma_graph_near_25c": _meta("datasheet-derived", "mA", "TI DRV5055 Rev C, typical current-versus-temperature graph near 25 °C", "Graph estimate conflicts with the current table; do not treat as a guaranteed maximum."),
    },
    "PluckEvent": {
        "onset_s": _meta("assumed", "s", "Declared deterministic Stage 2 reference-string fixture", "Synthetic note-on timing, not an instrument-derived onset distribution."),
        "amplitude_mt": _meta("assumed", "mT field-equivalent", "Declared deterministic Stage 2 reference-string fixture", "Not calibrated from string displacement, magnet geometry or sensor air gap."),
        "pluck_position_fraction": _meta("assumed", "fraction of speaking length", "Ideal point-pluck modal-shape proxy", "Idealized string excitation; pick compliance and physical pickup coupling are omitted."),
        "attack_time_s": _meta("assumed", "s", "Declared deterministic Stage 2 reference-string fixture", "Synthetic envelope constant, not measured attack statistics."),
        "decay_time_s": _meta("assumed", "s", "Declared deterministic Stage 2 reference-string fixture", "Synthetic envelope constant, not measured decay statistics."),
        "high_harmonic_damping": _meta("assumed", "dimensionless", "Declared deterministic Stage 2 modal-envelope proxy", "Synthetic damping coefficient; string stiffness and body losses are not modeled."),
    },
    "MuteEvent": {
        "time_s": _meta("assumed", "s", "Declared deterministic Stage 2 reference-string fixture", "Synthetic mute event; no physical performance distribution is asserted."),
        "damping_time_s": _meta("assumed", "s", "Declared deterministic Stage 2 reference-string fixture", "Synthetic exponential damping constant, not measured muting behaviour."),
    },
    "StringScenario": {
        "frequency_hz": _meta("calculated", "Hz", "Equal-tempered seven-string guitar tuning reference used by the Stage 2 fixture", "Static reference pitches; bends and vibrato are separate optional inputs."),
        "phase_rad": _meta("assumed", "rad", "Declared deterministic Stage 2 reference-string fixture", "Initial oscillator phase is a deterministic test value, not measured string phase."),
        "frequency_rate_hz_s": _meta("assumed", "Hz/s", "Declared deterministic Stage 2 oscillator scenario", "Zero in the reference chord; nonzero values are synthetic ramps."),
        "vibrato_depth_hz": _meta("assumed", "Hz", "Declared deterministic Stage 2 oscillator scenario", "Zero in the reference chord; optional synthetic vibrato input."),
        "vibrato_rate_hz": _meta("assumed", "Hz", "Declared deterministic Stage 2 oscillator scenario", "Zero in the reference chord; optional synthetic vibrato input."),
        "vibrato_phase_rad": _meta("assumed", "rad", "Declared deterministic Stage 2 oscillator scenario", "Zero in the reference chord; optional synthetic phase."),
        "harmonic_count": _meta("assumed", "count", "Declared deterministic Stage 2 oscillator scenario", "Eight modes in the reference fixture; not an assertion that real strings have only eight modes."),
        "plucks": _meta("assumed", "PluckEvent sequence", "Nested deterministic Stage 2 reference fixture", "Event values are synthetic scenario definitions, not measured distributions."),
        "mutes": _meta("assumed", "MuteEvent sequence", "Nested deterministic Stage 2 reference fixture", "The first reference string has one explicit mute; the other six do not."),
    },
    "SympatheticResonance": {
        "target_string_index": _meta("assumed", "zero-based string index", "Optional synthetic sympathetic-mode schema", "No sympathetic resonance is active in the reference fixture."),
        "source_string_indices": _meta("assumed", "zero-based string-index sequence", "Optional synthetic sympathetic-mode schema", "No sympathetic resonance is active in the reference fixture."),
        "resonance_frequency_hz": _meta("assumed", "Hz", "Optional synthetic sympathetic-mode schema", "No sympathetic resonance is active in the reference fixture."),
        "coupling": _meta("assumed", "dimensionless", "Optional synthetic sympathetic-mode schema", "No sympathetic resonance is active in the reference fixture; default is a tunable synthetic coefficient."),
        "decay_time_s": _meta("assumed", "s", "Optional synthetic sympathetic-mode schema", "No sympathetic resonance is active in the reference fixture; default is a tunable synthetic constant."),
    },
    "SpatialHallArrayModel": {
        "pitch_mm": _meta("assumed", "mm", "Stage 2 conceptual seven-string sensor-array spacing requirement", "10.2 mm is a concept constraint, not a mechanical or PCB release."),
        "gaussian_sigma_pitch_fraction": _meta("assumed", "fraction of pitch", "Declared Gaussian spatial-crosstalk stress proxy", "Not a magnetic-field solver, measured transfer or production tolerance."),
        "sensor_positions_mm": _meta("calculated", "mm position sequence", "Default positions derived from pitch_mm when this field is null", "Null selects the regular nine-position conceptual array."),
        "string_positions_mm": _meta("calculated", "mm position sequence", "Default positions derived from pitch_mm when this field is null", "Null selects the seven interior string positions."),
        "sensor_axis_cosines": _meta("assumed", "dimensionless cosine sequence", "Declared default observation-axis projection", "All ones are a simplifying alignment assumption, not a measured sensor orientation."),
        "response_matrix": _meta("assumed", "9×7 sensitivity matrix or null", "Replaceable input for future measured or FEA response matrix", "The default null selects the Gaussian proxy; supplied values require their own measurement/FEA provenance."),
    },
    "HallChannelVariation": {
        "quiescent_fraction": _meta("datasheet-derived", "fraction of VCC", "TI DRV5055 Rev C quiescent output min/max at 5 V and 25 °C", "Variation corners are derived from published limits, not a production distribution."),
        "sensitivity_scale": _meta("datasheet-derived", "relative scale", "TI DRV5055 Rev C sensitivity min/max for the selected suffix", "Corner selection represents datasheet limits, not measured part-to-part correlation."),
        "bandwidth_scale": _meta("assumed", "relative scale", "Declared Stage 2 deterministic channel stress", "±10% is a modeled spread, not a TI bandwidth limit."),
        "extra_delay_s": _meta("assumed", "s", "Declared Stage 2 deterministic channel stress", "0–2 µs is an assumed relative delay range in addition to the 10 µs typical base delay."),
        "noise_density_scale": _meta("assumed", "relative scale", "Declared Stage 2 deterministic channel stress", "0.8–1.2 is a stress multiplier, not a noise-yield distribution."),
    },
    "Stage2AnalogPath": {
        "r1_ohm": _meta("assumed", "Ω", "Stage 1 passive AFE candidate network", "680 Ω is a schematic-level candidate value, not a selected physical component."),
        "r2_ohm": _meta("assumed", "Ω", "Stage 1 passive AFE candidate network", "680 Ω is a schematic-level candidate value, not a selected physical component."),
        "c1_f": _meta("assumed", "F", "Stage 1 passive AFE candidate network", "3.3 nF is a schematic-level candidate value, not a selected physical component."),
        "c2_f": _meta("assumed", "F", "Stage 1 passive AFE candidate network", "3.3 nF is a schematic-level candidate value, not a selected physical component."),
        "source_resistance_ohm_assumption": _meta("assumed", "Ω", "Engineering baseline used in Stage 1/2 analysis", "100 Ω remains unsupported by a DRV5055 output-impedance specification or measurement."),
        "adc_input_resistance_ohm": _meta("datasheet-derived", "Ω", "TI ADS9324 SBASB22, input resistance at 25 °C", "Typical 1 MΩ or sensitivity corners 0.8–1.2 MΩ; not an external output-resistance measurement."),
        "adc_input_capacitance_f": _meta("datasheet-derived", "F", "TI ADS9324 SBASB22, typical input capacitance", "10 pF typical; not a min/max tolerance."),
        "adc_input_temperature_c": _meta("assumed", "°C", "Reference temperature used for ADS9324 Rin calculation", "25 °C is the datasheet reference point, not a measured system temperature."),
        "adc_input_resistance_drift_ppm_per_c": _meta("datasheet-derived", "ppm/°C", "TI ADS9324 SBASB22, input-impedance temperature coefficient", "Typical/max values are modeled separately; linearized drift is a sensitivity model."),
        "adc_low_bandwidth_hz_typical": _meta("calculated", "Hz", "Manual digitization of TI ADS9324 SBASB22 low-bandwidth response plot", "25.5 kHz is an approximate typical −3 dB anchor, not a first-order pole or min/max corner."),
        "adc_low_bandwidth_phase_delay_s_typical": _meta("datasheet-derived", "s", "TI ADS9324 SBASB22 low-bandwidth response, typical phase delay", "6.2 µs scalar delay; no frequency-dependent phase curve is inferred."),
        "passive_resistor_temperature_c": _meta("assumed", "°C", "Declared resistor-noise integration temperature", "25 °C is a model reference assumption; no physical resistor temperature is measured."),
    },
    "MagnetThermalScenario": {
        "sensor_temperature_c": _meta("assumed", "°C", "Declared independent thermal scenario input", "Default 25 °C; sensor temperature is not physically measured."),
        "magnet_temperature_c": _meta("assumed", "°C", "Declared independent thermal scenario input", "Default 25 °C; magnet temperature is not physically measured."),
        "magnet_field_temperature_coefficient_percent_per_c": _meta("datasheet-derived", "%/°C", "TI DRV5055 Rev C Section 7.1.2 typical residual-induction coefficients for NdFeB/ferrite", "Typical material behaviour, not a guaranteed coefficient for the magnet eventually selected."),
        "sensor_sensitivity_compensation_percent_per_c": _meta("datasheet-derived", "%/°C", "TI DRV5055 Rev C Table 5-6 / Section 6.3.6", "A-variant 0.04–0.20 %/°C min/typ/max; default is typical."),
        "quiescent_drift_fraction": _meta("assumed", "fraction of VCC", "Declared quiescent-drift stress input", "Zero in the reference scenario; ±1% is a bound stress, not a fitted temperature slope."),
    },
}


# All public uppercase constants defined in stage2_model and
# magnetic_temperature must be present here. The arrays are retained as values
# so the exact digitized source data travels with the report.
STAGE2_CONSTANT_METADATA: dict[str, dict[str, str]] = {
    "DRV5055_PROPAGATION_DELAY_TYPICAL_S": _meta("datasheet-derived", "s", "TI DRV5055 Rev C typical propagation-delay specification", "Typical only; not a guaranteed delay range."),
    "DRV5055_SUPPLY_MIN_V": _meta("datasheet-derived", "V", "TI DRV5055 Rev C recommended operating supply range", "Applies to the modeled 4.5–5.5 V operating range."),
    "DRV5055_SUPPLY_MAX_V": _meta("datasheet-derived", "V", "TI DRV5055 Rev C recommended operating supply range", "Applies to the modeled 4.5–5.5 V operating range."),
    "DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN": _meta("datasheet-derived", "fraction", "TI DRV5055 Rev C sensitivity ratiometry error minimum", "−2.5% minimum limit under datasheet conditions."),
    "DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX": _meta("datasheet-derived", "fraction", "TI DRV5055 Rev C sensitivity ratiometry error maximum", "+2.5% maximum limit under datasheet conditions."),
    "DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL": _meta("datasheet-derived", "fraction", "TI DRV5055 Rev C typical quiescent ratiometry error", "±0.2% is typical-only, not a min/max guarantee."),
    "STAGE2_CAPTURE_SAMPLE_RATE_HZ": _meta("assumed", "Hz", "Declared Stage 2 synthetic-capture configuration", "96 kSPS is a study setting, not a released hardware sampling rate."),
    "STAGE2_PRIMARY_CAPTURE_SAMPLE_COUNT": _meta("assumed", "samples", "Declared Stage 2 synthetic-capture configuration", "24,000 samples gives a 250 ms capture at 96 kSPS."),
    "STAGE2_SWEEP_CAPTURE_SAMPLE_COUNT": _meta("assumed", "samples", "Declared Stage 2 sweep fixture configuration", "4,800 samples gives a 50 ms sweep capture at 96 kSPS."),
    "STAGE2_RANDOM_SEED": _meta("assumed", "integer seed", "Declared deterministic synthetic-noise seed", "Seed is reproducibility metadata, not a physical noise parameter."),
    "STAGE2_DEFAULT_RANDOM_SEED": _meta("assumed", "integer seed", "Standalone Stage 2 capture API default", "Seed is reproducibility metadata, not a physical noise parameter."),
    "STAGE2_NOISE_INTEGRATION_POINTS": _meta("assumed", "frequency-grid points", "Default passive-resistor-noise numerical integration grid", "Grid density controls numerical convergence, not analog circuit physics."),
    "STAGE2_REPORT_DECIMAL_PLACES": _meta("assumed", "decimal places", "Declared precision for rounded report-only sensitivity ratios", "Formatting precision only; does not affect the simulated signal or physical accuracy."),
    "STAGE2_CHANNEL_VARIATION_SEED": _meta("assumed", "integer seed", "Declared deterministic channel-corner seed", "Seed selects repeatable stress values; it is not a production distribution."),
    "STAGE2_NOMINAL_STATIC_BIAS_MT": _meta("assumed", "mT", "Reference-based 8 mT study bias from published commercial-pickup measurements", "Provisional scale reference; not a measurement of this design."),
    "STAGE2_NOMINAL_AMBIENT_FIELD_MT": _meta("assumed", "mT", "Declared ambient-field synthetic fixture", "Deterministic test disturbance, not a measured installation spectrum."),
    "STAGE2_CALIBRATION_SAMPLE_COUNT": _meta("assumed", "samples", "Declared synthetic ratiometric calibration fixture", "512-sample fixture with a settled second-half slice; not a physical calibration procedure."),
    "STAGE2_REFERENCE_STRING_FREQUENCIES_HZ": _meta("calculated", "Hz vector", "Equal-tempered standard seven-string B1–E2–A2–D3–G3–B3–E4 tuning derived from A4=440 Hz", "A standard-tuning fixture for repeatable tests; alternate tunings and measured inharmonicity are not represented."),
    "STAGE2_REFERENCE_PLUCK_POSITIONS_FRACTION": _meta("assumed", "speaking-length fraction vector", "Declared deterministic Stage 2 reference-string fixture", "Synthetic pick positions, not measured player-specific distributions."),
    "STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT": _meta("assumed", "mT field-equivalent vector", "Declared deterministic Stage 2 reference-string fixture", "Synthetic magnetic-field-equivalent amplitudes, not calibrated from string displacement or magnet geometry."),
    "STAGE2_REFERENCE_PLUCK_ONSET_BASE_S": _meta("assumed", "s", "Declared deterministic seven-string reference fixture", "Base note-on time used to stagger the synthetic chord; not measured playing timing."),
    "STAGE2_REFERENCE_PLUCK_ONSET_STEP_S_PER_STRING": _meta("assumed", "s/string", "Declared deterministic seven-string reference fixture", "Synthetic chord staggering increment; not a physical timing distribution."),
    "STAGE2_REFERENCE_PLUCK_ATTACK_BASE_S": _meta("assumed", "s", "Declared deterministic seven-string reference fixture", "Base synthetic pluck attack time; not a measured envelope."),
    "STAGE2_REFERENCE_PLUCK_ATTACK_STEP_S_PER_STRING": _meta("assumed", "s/string", "Declared deterministic seven-string reference fixture", "Synthetic attack-time increment by string index; not a production parameter."),
    "STAGE2_REFERENCE_PLUCK_DECAY_BASE_S": _meta("assumed", "s", "Declared deterministic seven-string reference fixture", "Base synthetic modal decay time; not measured string damping."),
    "STAGE2_REFERENCE_PLUCK_DECAY_STEP_S_PER_STRING": _meta("assumed", "s/string", "Declared deterministic seven-string reference fixture", "Synthetic decay-time decrement by string index; not measured string behaviour."),
    "STAGE2_REFERENCE_HIGH_HARMONIC_DAMPING": _meta("assumed", "dimensionless", "Declared deterministic seven-string reference fixture", "Synthetic high-mode damping coefficient, not a fitted string-loss model."),
    "STAGE2_REFERENCE_MUTE_TIME_S": _meta("assumed", "s", "Declared deterministic first-string mute event", "Synthetic mute timing, not a measured note-release envelope."),
    "STAGE2_REFERENCE_MUTE_DAMPING_TIME_S": _meta("assumed", "s", "Declared deterministic first-string mute event", "Synthetic mute damping duration, not a measured release time."),
    "STAGE2_REFERENCE_PHASE_STEP_RAD_PER_STRING": _meta("assumed", "rad/string", "Declared deterministic seven-string reference fixture", "Synthetic relative initial phase spacing; not measured instrument phase."),
    "STAGE2_REFERENCE_FREQUENCY_RATE_HZ_PER_S": _meta("assumed", "Hz/s", "Declared deterministic seven-string reference fixture", "The reference chord uses no pitch glide; explicit ramp scenarios are tested separately."),
    "STAGE2_REFERENCE_HARMONIC_COUNT": _meta("assumed", "harmonics", "Declared deterministic seven-string reference fixture", "Eight-mode synthetic reference scenario, not a physical upper bound on string modes."),
    "STAGE2_CHANNEL_BANDWIDTH_SCALE_BOUNDS": _meta("assumed", "relative scale interval", "Declared deterministic channel bandwidth stress envelope", "±10% is a synthetic stress interval, not a DRV5055 min/max bandwidth specification."),
    "STAGE2_CHANNEL_EXTRA_DELAY_BOUNDS_S": _meta("assumed", "s interval", "Declared deterministic additional channel-delay stress envelope", "0–2 µs is additional modeled spread beyond the 10 µs typical delay; not a published part distribution."),
    "STAGE2_CHANNEL_NOISE_DENSITY_SCALE_BOUNDS": _meta("assumed", "relative scale interval", "Declared deterministic Hall noise-density stress envelope", "0.8–1.2 is a synthetic multiplier, not a production noise distribution."),
    "STAGE2_ZERO_STATIC_BIAS_MT": _meta("assumed", "mT", "Declared zero-static-bias capture default", "Zero bias isolates the synthetic ambient and string contribution; not a physical zero-field claim."),
    "STAGE2_ZERO_AMBIENT_FIELD_MT": _meta("assumed", "mT", "Declared zero-ambient reference and calibration capture", "Zero ambient input isolates the synthetic Hall bias/sensitivity response; not a claim of a field-free physical environment."),
    "STAGE2_ZERO_STRING_EXCITATION_MT": _meta("assumed", "mT field-equivalent", "Declared no-pluck calibration capture", "Zero excitation isolates the Hall calibration response; it is a synthetic calibration fixture."),
    "STAGE2_ZERO_RATIOMETRY_ERROR_FRACTION": _meta("assumed", "fraction", "Declared zero-error 5 V reference point in ratiometry sweeps", "Reference point for sensitivity comparison; it is not an additional device tolerance."),
    "STAGE2_ADS9324_INPUT_LOAD_ANALYSIS_FREQUENCIES_HZ": _meta("assumed", "Hz vector", "Declared ADS9324 input-resistance sensitivity sweep grid", "Frequency points are analysis samples, not measured device bandwidth limits."),
    "STAGE2_AFE_FREQUENCY_RESPONSE_ANALYSIS_FREQUENCIES_HZ": _meta("assumed", "Hz vector", "Declared Stage 2 AFE response and source-resistance analysis grid", "Frequency points are selected for model comparison, not a measured playing spectrum."),
    "STAGE2_ADC_CAPTURE_RATE_COMPARISON_HZ": _meta("assumed", "samples/s vector", "Declared 64/96/128 kSPS capture-rate comparison grid", "Study alternatives only; 96 kSPS remains a synthetic candidate rather than a released ADC configuration."),
    "STAGE2_ADC_CAPTURE_RATE_COMPARISON_FREQUENCIES_HZ": _meta("assumed", "Hz vector", "Declared ADC response comparison grid spanning below and above candidate Nyquist limits", "Frequency points are clipped to each candidate Nyquist frequency in the report; they do not imply passband compliance."),
    "STAGE2_PICKUP_REFERENCE_TYPICAL_LOW_GAUSS": _meta("assumed", "gauss", "K&J Magnetics, Neodymium Electric Guitar Pickups, string-height field sample", "Reported for a different commercial pickup; reference scale only, not a measurement of this design."),
    "STAGE2_PICKUP_REFERENCE_TYPICAL_HIGH_GAUSS": _meta("assumed", "gauss", "K&J Magnetics, Neodymium Electric Guitar Pickups, string-height field sample", "Reported for a different commercial pickup; reference scale only, not a measurement of this design."),
    "STAGE2_PICKUP_REFERENCE_HIGHEST_OBSERVED_GAUSS": _meta("assumed", "gauss", "K&J Magnetics, Neodymium Electric Guitar Pickups, highest value in the reported sample", "Small external sample, not a universal bound or a measurement of this design."),
    "ADS9324_INPUT_RESISTANCE_MIN_OHM": _meta("datasheet-derived", "Ω", "TI ADS9324 SBASB22, input resistance minimum at 25 °C", "Datasheet input resistance corner, not an external source-resistance limit."),
    "ADS9324_INPUT_RESISTANCE_TYP_OHM": _meta("datasheet-derived", "Ω", "TI ADS9324 SBASB22, input resistance typical at 25 °C", "Typical value, not a guaranteed minimum or maximum."),
    "ADS9324_INPUT_RESISTANCE_MAX_OHM": _meta("datasheet-derived", "Ω", "TI ADS9324 SBASB22, input resistance maximum at 25 °C", "Datasheet input resistance corner, not an external source-resistance limit."),
    "ADS9324_INPUT_CAPACITANCE_TYP_F": _meta("datasheet-derived", "F", "TI ADS9324 SBASB22, typical input capacitance", "Typical only; no min/max tolerance is represented."),
    "ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C": _meta("datasheet-derived", "ppm/°C", "TI ADS9324 SBASB22 input-impedance temperature coefficient", "Typical value used for the nominal linearized drift model."),
    "ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C": _meta("datasheet-derived", "ppm/°C", "TI ADS9324 SBASB22 input-impedance temperature coefficient", "Maximum value used only for stress sensitivity."),
    "ADS9324_INPUT_REFERENCE_TEMPERATURE_C": _meta("datasheet-derived", "°C", "TI ADS9324 SBASB22 input-resistance reference temperature", "25 °C is the datasheet characterization reference."),
    "ADS9324_OPERATING_TEMPERATURE_RANGE_C": _meta("datasheet-derived", "°C range", "TI ADS9324 SBASB22 recommended operating temperature range", "Used as the model validation bounds."),
    "ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_MIN_DB": _meta("datasheet-derived", "dB", "TI ADS9324 SBASB22 Section 5.5, single-ended 5 V low-bandwidth SNR", "SNR test condition is −0.1 dBFS at 1 kHz and maximum throughput."),
    "ADS9324_SINGLE_ENDED_5V_LOW_BW_SNR_TYP_DB": _meta("datasheet-derived", "dB", "TI ADS9324 SBASB22 Section 5.5, single-ended 5 V low-bandwidth SNR", "Typical SNR at −0.1 dBFS, 1 kHz and maximum throughput; not 96 kSPS characterization."),
    "ADS9324_SNR_TEST_LEVEL_DBFS": _meta("datasheet-derived", "dBFS", "TI ADS9324 SBASB22 SNR test condition", "Test level, not a model clipping threshold."),
    "ADS9324_SNR_TEST_FREQUENCY_HZ": _meta("datasheet-derived", "Hz", "TI ADS9324 SBASB22 SNR test condition", "Test frequency, not a modeled guitar-string frequency."),
    "ADS9324_MAX_THROUGHPUT_SPS": _meta("datasheet-derived", "samples/s", "TI ADS9324 SBASB22 maximum-throughput condition", "The study reuses SNR/response plots as a reference, not as 96 kSPS device characterization."),
    "ADS9324_SNR_FULL_SCALE_PEAK_V": _meta("datasheet-derived", "V peak", "TI ADS9324 SBASB22 single-ended ±5 V input range", "Equivalent-noise calculation reference range."),
    "ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ": _meta("calculated", "Hz vector", "Manual digitization of TI ADS9324 SBASB22 low-bandwidth response plots", "Digitized graph points; interpolation uncertainty is explicit and response above 500 kHz is not extrapolated."),
    "ADS9324_LOW_BW_RESPONSE_TYPICAL_DB": _meta("calculated", "dB vector", "Manual digitization of TI ADS9324 SBASB22 typical low-bandwidth magnitude curve", "Typical graph reconstruction with ±0.5 dB digitization uncertainty; not an official tabulated response."),
    "ADS9324_LOW_BW_CHANNEL_ENVELOPE_MIN_DB": _meta("calculated", "dB vector", "Manual digitization of TI ADS9324 SBASB22 Figure 6-33 channel overlay", "Estimated pointwise envelope, not guaranteed per-channel min/max curves."),
    "ADS9324_LOW_BW_CHANNEL_ENVELOPE_MAX_DB": _meta("calculated", "dB vector", "Manual digitization of TI ADS9324 SBASB22 Figure 6-33 channel overlay", "Estimated pointwise envelope, not guaranteed per-channel min/max curves."),
    "ADS9324_LOW_BW_DIGITIZATION_UNCERTAINTY_DB": _meta("assumed", "dB", "Declared manual graph-digitization uncertainty", "±0.5 dB is an estimate, not a TI-specified tolerance."),
    "ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S": _meta("datasheet-derived", "s", "TI ADS9324 SBASB22 low-bandwidth typical phase-delay statement", "Single scalar delay; no frequency-dependent phase response is inferred."),
    "BOLTZMANN_CONSTANT_J_PER_K": _meta("calculated", "J/K", "Exact SI Boltzmann constant definition", "Physical constant; no component-temperature or excess-noise behavior is implied."),
    "PASSIVE_RESISTOR_TEMPERATURE_C_DEFAULT": _meta("assumed", "°C", "Declared default temperature for Johnson-noise integration", "Reference calculation temperature, not a measured board temperature."),
    "ADS9324_QUANTIZER_FULL_SCALE_PEAK_V": _meta("datasheet-derived", "V peak", "TI ADS9324 SBASB22 single-ended ±5 V input range", "The simulation uses an ideal signed quantizer; device linearity and distortion are not modeled."),
    "ADS9324_QUANTIZER_RESOLUTION_BITS": _meta("datasheet-derived", "bits", "TI ADS9324 SBASB22 converter resolution", "Ideal quantization is not a complete ADC macromodel."),
    "STAGE2_FIELD_ENVELOPE_CANDIDATES_MT": _meta("assumed", "mT vector", "Declared Stage 2 magnetic field-envelope study grid", "Reference/stress points are a study grid, not a guaranteed field range for this pickup."),
    "STAGE2_SUPPLY_CORNER_VALUES_V": _meta("datasheet-derived", "V vector", "TI DRV5055 Rev C recommended 4.5–5.5 V supply range and 5 V reference", "Three deterministic study points; not a supply tolerance distribution."),
    "STAGE2_HEADROOM_SUPPLY_VALUES_V": _meta("datasheet-derived", "V vector", "TI DRV5055 Rev C recommended supply endpoints", "Endpoint stress set, not a regulator tolerance specification."),
    "STAGE2_BIPOLAR_FIELD_POLARITIES": _meta("assumed", "polarity vector", "Declared bipolar sensor-headroom stress cases", "Negative and positive stress directions exercise both Hall output limits; they are not playing-distribution probabilities."),
    "STAGE2_HEADROOM_FIELD_LIMIT_MT": _meta("assumed", "mT", "Declared conservative ±42 mT sensor headroom stress", "Stress input, not a measured string field or magnetostatic map."),
    "STAGE2_STRING_AMPLITUDE_STRESS_SCALES": _meta("assumed", "dimensionless vector", "Declared synthetic field-equivalent amplitude stress grid", "Scale multipliers around the reference fixture; not measured playing dynamics."),
    "STAGE2_SPATIAL_SIGMA_SWEEP_PITCH_FRACTIONS": _meta("assumed", "fraction of sensor pitch", "Declared Gaussian spatial-response proxy sweep", "Gaussian width is a crosstalk stress proxy, not a field solution or tolerance."),
    "STAGE2_HALL_SOURCE_RESISTANCE_ANALYSIS_POINTS_OHM": _meta("assumed", "Ω vector", "Declared Hall output-source-resistance sensitivity points", "100 Ω nominal remains unsupported by a vendor output impedance specification or measurement."),
    "STAGE2_MATCHING_RESISTOR_TOLERANCE_SCALES": _meta("assumed", "relative scale vector", "Stage 1 resistor ±1% tolerance assumption", "Sensitivity grid only; not a selected component guarantee or production distribution."),
    "STAGE2_HALL_NEGATIVE_MATCH_RESISTANCE_OHM": _meta("assumed", "Ω", "Stage 1 differential AINnM matching-network candidate", "1.47 kΩ is a schematic candidate value, not a selected physical part."),
    "STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM": _meta("assumed", "Ω", "Stage 1 AIN10 sensor-rail divider candidate", "10 kΩ schematic candidate; resistor tolerance and temperature drift are not closed."),
    "STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM": _meta("assumed", "Ω", "Stage 1 AIN10 sensor-rail divider candidate", "10 kΩ schematic candidate; loading by ADS9324 input resistance is modeled separately."),
    "STAGE2_AIN10_NEGATIVE_MATCH_RESISTANCE_OHM": _meta("assumed", "Ω", "Stage 1 AIN10 differential AINnM return candidate", "4.99 kΩ schematic candidate; resistor tolerance is represented only by the declared sweep."),
    "STAGE2_STRING_COUNT": _meta("assumed", "strings", "Seven-string MIDI pickup product definition", "Fixed logical model architecture; it is not derived from a physical instrument measurement."),
    "STAGE2_SENSOR_OBSERVATION_COUNT": _meta("calculated", "Hall observations", "Derived from seven string observations plus two outer reference observations", "Nine is the logical observation total; no physical sensor assembly is released."),
    "STAGE2_AIN10_ADC_CHANNEL_INDEX": _meta("calculated", "zero-based ADC channel index", "AIN10 follows the nine Hall observation channels in the Stage 1 logical channel map", "Index 9 is a logical channel assignment, not a released device pinout or hardware implementation."),
    "STAGE2_OUTER_REFERENCE_SENSOR_COUNT": _meta("assumed", "reference observations", "Stage 2 nine-position sensor-array architecture", "Two outer references are a logical observation requirement, not a physical sensor selection."),
    "STAGE2_ACTIVE_ADC_CHANNEL_COUNT": _meta("calculated", "ADC channels", "Nine Hall observations plus one AIN10 sensor-rail monitor", "Logical single-ended channel allocation; ADS9324 remains a candidate, not a released component."),
    "STAGE2_RATIOMETRIC_CALIBRATION_FIELD_POINTS_MT": _meta("assumed", "mT vector", "Synthetic two-point channel calibration fixture", "0/10 mT field-equivalent points are test stimuli, not a specified physical calibration procedure."),
    "STAGE2_CALIBRATION_REFERENCE_SUPPLY_V": _meta("datasheet-derived", "V", "TI DRV5055 Rev C nominal 5 V characterization/reference condition", "Synthetic calibration uses the 5 V reference; actual sensor supply calibration and regulation are not physically tested."),
    "STAGE2_MAGNETIC_FIELD_WORKING_REFERENCE_RANGE_MT": _meta("assumed", "mT range", "Published commercial-pickup magnetic-field measurements used as a practical reference scale", "6–10 mT is provisional reference context, not a measured field range for this pickup."),
    "STAGE2_MAGNETIC_FIELD_HIGHER_REFERENCE_STRESS_MT": _meta("assumed", "mT", "Highest field reported in the small external commercial-pickup sample", "15 mT is a higher-reference stress, not a universal maximum or a product measurement."),
    "STAGE2_CONSERVATIVE_SENSOR_HEADROOM_STRESS_MT": _meta("assumed", "mT", "Declared bipolar sensor headroom reference stress", "36 mT is a conservative legacy stress reference, distinct from the 42 mT linear-range-based headroom stress."),
    "STAGE2_ADC_RESPONSE_FFT_MINIMUM_PADDING_SAMPLES": _meta("assumed", "samples", "Offline FFT edge-extension policy for sampled response/noise blocks", "Numerical boundary treatment only; not a physical capture or signal parameter."),
    "STAGE2_ADC_RESPONSE_FFT_PADDING_SECONDS": _meta("assumed", "s", "Offline FFT edge-extension policy scaled by sample rate", "Numerical boundary treatment only; not a physical time constant or sensor response."),
    "STAGE2_SUPPLY_REFERENCE_EQUALITY_TOLERANCE_V": _meta("calculated", "V", "Floating-point equality guard around the declared 5 V calibration reference", "Only handles representation noise when selecting the exact reference case; it does not widen a sensor supply tolerance."),
    "STAGE2_MODAL_SHAPE_ZERO_EPSILON": _meta("assumed", "dimensionless", "Declared numerical guard in ideal point-pluck modal synthesis", "Suppresses numerically negligible mode coefficients; it is a numerical implementation threshold, not a physical cutoff."),
    "STAGE2_NYQUIST_FREQUENCY_TOLERANCE_HZ": _meta("assumed", "Hz", "Declared floating-point comparison tolerance for baseband Nyquist validation", "Only compensates floating-point boundary noise; it does not widen the physical Nyquist band."),
    "CELSIUS_ABSOLUTE_ZERO_C": _meta("calculated", "°C", "Exact Celsius/Kelvin temperature-scale conversion", "Unit conversion constant; it is not a sensor thermal parameter."),
}

TEMPERATURE_CONSTANT_METADATA: dict[str, dict[str, str]] = {
    "REFERENCE_TEMPERATURE_C": _meta("datasheet-derived", "°C", "TI DRV5055 Rev C reference temperature for thermal-characteristic data", "Reference point for first-order ratios; not a measured pickup temperature."),
    "REFERENCE_SUPPLY_V": _meta("datasheet-derived", "V", "TI DRV5055 Rev C nominal 5 V reference condition", "Reference voltage for the synthetic quiescent temperature-drift illustration; not a measured sensor rail."),
    "OPERATING_TEMPERATURE_MIN_C": _meta("datasheet-derived", "°C", "TI DRV5055 Rev C recommended operating temperature range", "Sensor operating range; not proof of magnet-grade performance over the same range."),
    "OPERATING_TEMPERATURE_MAX_C": _meta("datasheet-derived", "°C", "TI DRV5055 Rev C recommended operating temperature range", "Sensor operating range; not proof of magnet-grade performance over the same range."),
    "SENSOR_COMPENSATION_MIN_PERCENT_PER_C": _meta("datasheet-derived", "%/°C", "TI DRV5055 Rev C Table 5-6 / Section 6.3.6", "Minimum A-variant sensitivity-temperature compensation coefficient."),
    "SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C": _meta("datasheet-derived", "%/°C", "TI DRV5055 Rev C Table 5-6 / Section 6.3.6", "Typical A-variant sensitivity-temperature compensation coefficient."),
    "SENSOR_COMPENSATION_MAX_PERCENT_PER_C": _meta("datasheet-derived", "%/°C", "TI DRV5055 Rev C Table 5-6 / Section 6.3.6", "Maximum A-variant sensitivity-temperature compensation coefficient."),
    "QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION": _meta("datasheet-derived", "fraction of VCC", "TI DRV5055 Rev C quiescent drift over temperature", "Bound is represented as a stress; model does not fit a slope."),
    "MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C": _meta("datasheet-derived", "%/°C by material", "TI DRV5055 Rev C Section 7.1.2 typical residual-induction coefficients", "NdFeB/ferrite coefficients are typical material behaviours, not guaranteed magnet specifications."),
    "TEMPERATURE_SWEEP_POINTS_C": _meta("assumed", "°C vector", "Declared synthetic sensor/magnet temperature sensitivity grid using the device operating endpoints, reference temperature and one interior point", "Independent thermal input grid; not a measured pickup temperature profile or a guarantee of selected magnet performance."),
}


# Default arguments on public model functions are also inputs. If a
# signature gains/removes a default, the audit below requires this inventory
# to be updated rather than hiding the value in a function definition.
CALLABLE_DEFAULT_METADATA: dict[str, dict[str, dict[str, dict[str, str]]]] = {
    "stage2_model": {
        "render_string_array": {
            "sympathetic_resonances": _meta("assumed", "SympatheticResonance sequence", "Optional synthetic resonator input to the string renderer", "Empty by default; no sympathetic resonance is active in the Stage 2 reference fixture."),
        },
        "drv5055_variant": {
            "name": _meta("assumed", "variant identifier", "Default candidate selection in the Stage 2 model API", "A2 is the study baseline only; A3/A4 remain alternatives, not released selections."),
        },
        "generate_channel_variations": {
            "channel_count": _meta("assumed", "sensor channels", "Nine-position Stage 2 observation architecture", "Nine channels means seven string observations plus two outer references; no physical assembly is released."),
            "seed": _meta("assumed", "integer seed", "Deterministic channel-corner generator default", "Reproducibility selector, not a production random distribution."),
            "bandwidth_scale_bounds": _meta("assumed", "relative scale interval", "Declared channel bandwidth stress envelope", "±10% is an assumed sensitivity range, not a TI min/max bandwidth specification."),
            "extra_delay_s_bounds": _meta("assumed", "s interval", "Declared channel-to-channel timing stress envelope", "0–2 µs is additional assumed spread beyond the 10 µs typical sensor delay."),
            "noise_scale_bounds": _meta("assumed", "relative scale interval", "Declared channel sensor-noise stress envelope", "0.8–1.2 is a stress multiplier, not a production yield distribution."),
        },
        "ads9324_quantization_noise_rms_v": {
            "full_scale_peak_v": _meta("datasheet-derived", "V peak", "TI ADS9324 SBASB22, single-ended ±5 V input range", "Ideal quantizer range only; ADC linearity and distortion are not modeled."),
            "resolution_bits": _meta("datasheet-derived", "bits", "TI ADS9324 SBASB22 converter resolution", "Ideal signed quantizer; not a full vendor ADC macromodel."),
        },
        "passive_resistor_noise_budget": {
            "path": _meta("assumed", "Stage2AnalogPath or null", "Default Stage 1 passive AFE candidate network", "Null selects the schematic-level default RC path; no component values are physically selected."),
            "sample_rate_hz": _meta("assumed", "samples/s", "Default Stage 2 noise integration rate", "96 kSPS is a synthetic study setting, not a released ADC rate."),
            "integration_points": _meta("calculated", "frequency-grid points", "Numerical trapezoidal integration resolution", "Grid density controls numerical integration accuracy, not analog circuit physics."),
            "response_sensitivity": _meta("datasheet-derived", "typical/lower/upper selector", "TI ADS9324 low-bandwidth response digitization and Figure 6-33 sensitivity envelope", "These are typical/plot-derived response estimates, not guaranteed channel transfer limits."),
        },
        "compensate_ratiometric_hall_field": {
            "reference_supply_v": _meta("datasheet-derived", "V", "TI DRV5055 Rev C 5 V reference condition", "Reference for synthetic two-point channel calibration; not a physical calibration procedure."),
        },
        "simulate_stage2_capture": {
            "sample_rate_hz": _meta("assumed", "samples/s", "Default Stage 2 capture API setting", "96 kSPS is a candidate analysis rate, not a released hardware setting."),
            "sample_count": _meta("assumed", "samples", "Default Stage 2 capture API setting", "24,000 samples yields 250 ms at 96 kSPS; study calls may override it."),
            "sensor_variant": _meta("assumed", "variant identifier", "Stage 2 DRV5055 candidate API default", "A2 is the reference candidate; A3/A4 remain alternatives."),
            "spatial_model": _meta("assumed", "SpatialHallArrayModel or null", "Default nine-position Gaussian spatial stress proxy", "Null selects the configurable Gaussian proxy, not a magnetic field solution."),
            "channel_variations": _meta("assumed", "nine HallChannelVariation values or null", "Default channel-corner generation path", "Null generates repeatable stress corners using variation_seed; not a production distribution."),
            "variation_seed": _meta("assumed", "integer seed", "Default Stage 2 channel-variation RNG seed", "Selects deterministic stress values only."),
            "random_seed": _meta("assumed", "integer seed", "Default Stage 2 stochastic-noise RNG seed", "Selects repeatable synthetic noise only; not a model parameter."),
            "static_bias_mt": _meta("assumed", "mT", "Standalone capture API default", "Zero default bias; the main study explicitly supplies its 8 mT reference-based assumption."),
            "ambient_field_mt": _meta("assumed", "mT", "Standalone capture API default", "Zero default disturbance; the main study explicitly supplies its 0.10 mT synthetic ambient field."),
            "thermal_scenario": _meta("assumed", "MagnetThermalScenario or null", "Default reference-temperature thermal scenario", "Null selects the default 25 °C scenario; no physical temperature is measured."),
            "analog_path": _meta("assumed", "Stage2AnalogPath or null", "Default Stage 1 passive AFE candidate network", "Null selects schematic-level R/C and ADC-load assumptions."),
            "sensor_supply_v": _meta("datasheet-derived", "V", "TI DRV5055 Rev C 5 V reference supply", "Nominal reference supply; physical supply regulation is not modeled."),
            "sensitivity_ratiometry_error_fraction": _meta("datasheet-derived", "fraction", "TI DRV5055 Rev C sensitivity ratiometry at 5 V reference", "Zero is the nominal reference; ±2.5% limits are explicit study corners."),
            "quiescent_ratiometry_error_fraction": _meta("datasheet-derived", "fraction", "TI DRV5055 Rev C quiescent ratiometry at 5 V reference", "Zero is nominal; ±0.2% remains typical-only stress, not min/max limits."),
            "adc_snr_db": _meta("datasheet-derived", "dB", "TI ADS9324 SBASB22 single-ended 5 V low-bandwidth typical SNR", "SNR test point is -0.1 dBFS at 1 kHz and maximum throughput; not a characterized 96 kSPS noise spectrum."),
            "include_sensor_noise": _meta("assumed", "boolean", "Default capture noise-source enablement", "Enables a simplified typical sensor-noise injection, not a measured pickup noise spectrum."),
            "include_resistor_noise": _meta("assumed", "boolean", "Default capture noise-source enablement", "Enables R1/R2 Johnson-noise model only; excludes excess noise and other component sources."),
            "include_adc_noise": _meta("assumed", "boolean", "Default capture noise-source enablement", "Enables a scalar SNR-equivalent ADC noise approximation; not a full ADC noise/macromodel."),
        },
        "serialize_reference_string_fixture": {
            "spatial_model": _meta("assumed", "SpatialHallArrayModel or null", "Default Stage 2 reference spatial proxy", "Null selects default 10.2 mm pitch and Gaussian overlap parameters."),
        },
    },
    "magnetic_temperature": {},
}


def _json_safe(value: Any) -> Any:
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def build_parameter_provenance_report(
    stage2_namespace: dict[str, Any],
    temperature_namespace: dict[str, Any],
    *,
    reference_fixture: dict[str, Any],
    capture_configuration: dict[str, Any],
) -> dict[str, Any]:
    """Build complete field/constant inventory and fail closed on omissions."""
    records: list[dict[str, Any]] = []
    missing: list[str] = []
    excluded_dataclasses = {
        "Stage2CaptureResult": "Capture output arrays and diagnostics, not model input parameters.",
        "TemperatureResponse": "Derived temperature-model output, not a configurable input scenario.",
    }
    stage_class_names = sorted(
        name for name, candidate in stage2_namespace.items()
        if isinstance(candidate, type)
        and is_dataclass(candidate)
        and candidate.__module__ == stage2_namespace.get("__name__")
    )
    temperature_class_names = sorted(
        name for name, candidate in temperature_namespace.items()
        if isinstance(candidate, type)
        and is_dataclass(candidate)
        and candidate.__module__ == temperature_namespace.get("__name__")
    )
    class_sources = []
    for name in stage_class_names:
        if name not in excluded_dataclasses:
            class_sources.append((name, stage2_namespace[name], stage2_namespace, True))
    for name in temperature_class_names:
        if name not in excluded_dataclasses:
            class_sources.append((name, temperature_namespace[name], temperature_namespace, True))
    known_class_names = set(CLASS_FIELD_METADATA) | set(excluded_dataclasses)
    discovered_class_names = set(stage_class_names) | set(temperature_class_names)
    missing_class_metadata = sorted(discovered_class_names - known_class_names)
    stale_class_metadata = sorted(set(CLASS_FIELD_METADATA) - discovered_class_names)
    missing.extend(f"{name}:dataclass_not_catalogued" for name in missing_class_metadata)
    missing.extend(f"{name}:catalogued_dataclass_not_found" for name in stale_class_metadata)
    fixture_strings = reference_fixture.get("strings", [])
    capture_shared = capture_configuration.get("shared_effective_parameters", {})
    variations_by_variant = capture_shared.get("resolved_channel_variations_by_sensor_variant", {})
    fixture_plucks = [event for item in fixture_strings for event in item.get("plucks", [])]
    fixture_mutes = [event for item in fixture_strings for event in item.get("mutes", [])]
    spatial = reference_fixture.get("spatial_observation_model", {}).get("parameters", {})
    thermal = capture_shared.get("thermal_scenario", {})

    for class_name, cls, namespace, active in class_sources:
        if not is_dataclass(cls):
            missing.append(f"{class_name}:not_a_dataclass")
            continue
        declared = fields(cls)
        metadata = CLASS_FIELD_METADATA.get(class_name, {})
        undeclared_meta = sorted(set(metadata) - {field.name for field in declared})
        if undeclared_meta:
            missing.extend(f"{class_name}.{name}:metadata_without_field" for name in undeclared_meta)
        variant_values: dict[str, Any] = {}
        if class_name == "DRV5055Variant":
            variant_values = {
                name: _json_safe(asdict(namespace["drv5055_variant"](name)))
                for name in ("A2", "A3", "A4")
            }
        elif class_name == "StringScenario":
            variant_values["reference_fixture_strings"] = fixture_strings
        elif class_name == "PluckEvent":
            variant_values["reference_fixture_plucks"] = fixture_plucks
        elif class_name == "MuteEvent":
            variant_values["reference_fixture_mutes"] = fixture_mutes
        elif class_name == "SpatialHallArrayModel":
            variant_values["effective_reference_spatial_parameters"] = spatial
        elif class_name == "HallChannelVariation":
            variant_values.update({
                f"{name}_nine_channel_values": values
                for name, values in variations_by_variant.items()
            })
            variant_values["ratiometric_calibration_values"] = capture_configuration.get("ratiometric_calibration", {}).get("calibration_channel_variations", [])
        elif class_name == "Stage2AnalogPath":
            variant_values["effective_nominal_path"] = capture_configuration.get("nominal_variant_captures", {}).get("analog_path_parameters", {})
            variant_values["sensor_rail_monitor_paths"] = capture_configuration.get("supply_and_monitor_sweeps", {}).get("sensor_rail_monitor", {}).get("analog_path_parameters_by_adc_input_resistance", [])
            variant_values["calibration_paths"] = capture_configuration.get("ratiometric_calibration", {}).get("analog_path_parameters_by_adc_input_resistance", [])
        elif class_name == "MagnetThermalScenario":
            variant_values["effective_reference_scenario"] = thermal

        for field in declared:
            key = f"{class_name}.{field.name}"
            meta = metadata.get(field.name)
            if meta is None:
                missing.append(key)
                continue
            default = None if field.default is MISSING else field.default
            if field.default_factory is not MISSING:  # type: ignore[comparison-overlap]
                default = "<factory>"
            value = default
            if class_name == "SpatialHallArrayModel" and field.name in spatial:
                value = spatial[field.name]
            elif class_name == "MagnetThermalScenario" and field.name in thermal:
                value = thermal[field.name]
            elif class_name == "Stage2AnalogPath" and field.name in capture_shared.get("default_analog_path_parameters", {}):
                value = capture_shared["default_analog_path_parameters"][field.name]
            if class_name == "SympatheticResonance":
                value = None if field.default is MISSING else default
            records.append({
                "parameter_id": key,
                "kind": "dataclass_field",
                "value": _json_safe(value),
                "variant_or_fixture_values": _json_safe(variant_values),
                "active_in_reference_study": class_name != "SympatheticResonance",
                **meta,
            })

    for namespace_name, namespace, constant_metadata in (
        ("stage2_model", stage2_namespace, STAGE2_CONSTANT_METADATA),
        ("magnetic_temperature", temperature_namespace, TEMPERATURE_CONSTANT_METADATA),
    ):
        public_constants = {
            name for name in namespace
            if name.isupper() and not name.startswith("_")
        }
        missing_constants = sorted(public_constants - set(constant_metadata))
        extra_metadata = sorted(set(constant_metadata) - public_constants)
        missing.extend(f"{namespace_name}.{name}" for name in missing_constants)
        # Metadata entries absent from the actual module are stale and should
        # also fail the coverage assertion rather than quietly accumulating.
        missing.extend(f"{namespace_name}.{name}:metadata_without_constant" for name in extra_metadata)
        for name in sorted(public_constants & set(constant_metadata)):
            meta = constant_metadata[name]
            records.append({
                "parameter_id": f"{namespace_name}.{name}",
                "kind": "module_constant",
                "value": _json_safe(namespace[name]),
                "variant_or_fixture_values": {},
                "active_in_reference_study": True,
                **meta,
            })

    for namespace_name, namespace in (
        ("stage2_model", stage2_namespace),
        ("magnetic_temperature", temperature_namespace),
    ):
        callable_metadata = CALLABLE_DEFAULT_METADATA[namespace_name]
        public_functions = {
            name: candidate
            for name, candidate in namespace.items()
            if inspect.isfunction(candidate)
            and candidate.__module__ == namespace.get("__name__")
            and not name.startswith("_")
        }
        defaulted_functions = {}
        for name, function in public_functions.items():
            defaults = {
                parameter.name: parameter
                for parameter in inspect.signature(function).parameters.values()
                if parameter.default is not inspect.Parameter.empty
            }
            if defaults:
                defaulted_functions[name] = defaults

        missing_functions = sorted(set(defaulted_functions) - set(callable_metadata))
        stale_functions = sorted(set(callable_metadata) - set(defaulted_functions))
        missing.extend(
            f"{namespace_name}.{name}:function_defaults_not_catalogued"
            for name in missing_functions
        )
        missing.extend(
            f"{namespace_name}.{name}:catalogued_function_without_defaults"
            for name in stale_functions
        )

        for function_name, defaults in sorted(defaulted_functions.items()):
            metadata = callable_metadata[function_name]
            actual_parameters = set(defaults)
            declared_parameters = set(metadata)
            missing_parameters = sorted(actual_parameters - declared_parameters)
            stale_parameters = sorted(declared_parameters - actual_parameters)
            missing.extend(
                f"{namespace_name}.{function_name}.{name}:default_not_catalogued"
                for name in missing_parameters
            )
            missing.extend(
                f"{namespace_name}.{function_name}.{name}:metadata_without_default"
                for name in stale_parameters
            )
            for parameter_name, parameter in sorted(defaults.items()):
                meta = metadata.get(parameter_name)
                if meta is None:
                    continue
                records.append({
                    "parameter_id": f"{namespace_name}.{function_name}.{parameter_name}",
                    "kind": "callable_default_parameter",
                    "value": _json_safe(parameter.default),
                    "variant_or_fixture_values": {},
                    "active_in_reference_study": True,
                    **meta,
                })

    invalid = [
        record["parameter_id"] for record in records
        if record.get("evidence_class") not in EVIDENCE_CLASSES
        or not record.get("units")
        or not record.get("source")
        or not record.get("limitation")
    ]
    missing.extend(f"{parameter_id}:invalid_metadata" for parameter_id in invalid)
    identifiers = [record["parameter_id"] for record in records]
    duplicates = sorted({item for item in identifiers if identifiers.count(item) > 1})
    missing.extend(f"{item}:duplicate_id" for item in duplicates)
    if missing:
        raise ValueError("Stage 2 parameter provenance is incomplete: " + "; ".join(sorted(missing)))

    counts = {
        evidence: sum(record["evidence_class"] == evidence for record in records)
        for evidence in sorted(EVIDENCE_CLASSES)
    }
    return {
        "status": "complete",
        "evidence_classes": sorted(EVIDENCE_CLASSES),
        "record_count": len(records),
        "dataclass_field_count": sum(record["kind"] == "dataclass_field" for record in records),
        "module_constant_count": sum(record["kind"] == "module_constant" for record in records),
        "callable_default_parameter_count": sum(
            record["kind"] == "callable_default_parameter" for record in records
        ),
        "classification_counts": counts,
        "excluded_output_dataclasses": excluded_dataclasses,
        "parameter_records": records,
        "limitations": [
            "The register inventories public model dataclass input fields, public uppercase constants and default arguments on public Stage 2 model functions. A source audit promotes active fixture values, analysis grids, channel-map indices and duplicated operating assumptions to named provenance records. Remaining numeric literals in algorithm bodies are limited to mathematical identities, equation coefficients, unit-conversion factors, array/index mechanics and implementation guards; they are not independent plant or observation inputs.",
            "A value classified datasheet-derived may be typical-only or plot-digitized; its record limitation preserves that distinction.",
            "Calculated values depend on the declared equations and input assumptions; they are not measurements.",
            "Assumed and synthetic scenario values are deterministic engineering fixtures, not production probability distributions.",
            "The optional SympatheticResonance schema is catalogued but is inactive in the current reference fixture.",
        ],
    }
