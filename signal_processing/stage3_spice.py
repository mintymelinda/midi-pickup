"""Stage 3 ngspice and independent nodal-model co-validation.

This is a small-signal model of the external passive Hall input network only.
It does not claim a DRV5055 or ADS9324 analog macromodel. TI's published Hall
and ADC poles are cascaded as explicit first-order calculations after the
SPICE external-network result.

The ADS9324 input resistance and capacitance are reduced to per-pin shunt
elements. This is a bounded circuit approximation, not a vendor internal netlist.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Sequence

import numpy as np

from stage2_model import drv5055_variant


BOLTZMANN_J_K = 1.380649e-23
HALL_NOISE_DENSITY_MT_SQRT_HZ = 0.000130
HALL_BANDWIDTH_HZ = 20_000.0
ADC_LOW_BANDWIDTH_HZ = 25_500.0
ADC_INPUT_CAPACITANCE_F = 10e-12
ADC_INPUT_RESISTANCE_OHM_CORNERS = (800_000.0, 1_000_000.0, 1_200_000.0)
SOURCE_RESISTANCE_OHM_CORNERS = (0.0, 100.0, 300.0)
SAMPLE_RATES_HZ = (64_000, 96_000, 128_000)
FIELD_ENVELOPE_MT = 36.0


@dataclass(frozen=True)
class Stage3Case:
    """One SPICE case for the external two-pole input network."""

    source_resistance_ohm: float
    adc_input_resistance_ohm: float
    adc_input_capacitance_f: float = ADC_INPUT_CAPACITANCE_F
    r1_ohm: float = 680.0
    r2_ohm: float = 680.0
    c1_f: float = 3.3e-9
    c2_f: float = 3.3e-9
    return_match_ohm: float = 1_470.0

    def __post_init__(self) -> None:
        values = (
            self.source_resistance_ohm,
            self.adc_input_resistance_ohm,
            self.adc_input_capacitance_f,
            self.r1_ohm,
            self.r2_ohm,
            self.c1_f,
            self.c2_f,
            self.return_match_ohm,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("SPICE case values must be finite")
        if self.source_resistance_ohm < 0:
            raise ValueError("source resistance must be non-negative")
        if self.adc_input_resistance_ohm <= 0 or self.adc_input_capacitance_f < 0:
            raise ValueError("ADC loading values are invalid")
        if min(self.r1_ohm, self.r2_ohm, self.c1_f, self.c2_f, self.return_match_ohm) <= 0:
            raise ValueError("passive components must be positive")

    @property
    def signal_source_resistance_ohm(self) -> float:
        return self.source_resistance_ohm + self.r1_ohm + self.r2_ohm

    @property
    def return_match_error_fraction(self) -> float:
        return abs(self.return_match_ohm - self.signal_source_resistance_ohm) / (
            self.signal_source_resistance_ohm
        )


def tolerance_corners(
    resistor_tolerance_fraction: float = 0.01,
    capacitor_tolerance_fraction: float = 0.05,
) -> tuple[tuple[float, float, float, float], ...]:
    """All 16 combinations of independent R1/R2 and C1/C2 tolerance limits."""
    if not 0 < resistor_tolerance_fraction < 1:
        raise ValueError("resistor tolerance must be between zero and one")
    if not 0 < capacitor_tolerance_fraction < 1:
        raise ValueError("capacitor tolerance must be between zero and one")
    r = (1.0 - resistor_tolerance_fraction, 1.0 + resistor_tolerance_fraction)
    c = (1.0 - capacitor_tolerance_fraction, 1.0 + capacitor_tolerance_fraction)
    return tuple(itertools.product(r, r, c, c))


def make_case(
    source_resistance_ohm: float,
    adc_input_resistance_ohm: float,
    corner: tuple[float, float, float, float],
) -> Stage3Case:
    r1_scale, r2_scale, c1_scale, c2_scale = corner
    return Stage3Case(
        source_resistance_ohm=source_resistance_ohm,
        adc_input_resistance_ohm=adc_input_resistance_ohm,
        r1_ohm=680.0 * r1_scale,
        r2_ohm=680.0 * r2_scale,
        c1_f=3.3e-9 * c1_scale,
        c2_f=3.3e-9 * c2_scale,
    )


def render_ngspice_deck(case: Stage3Case, response_file: str = "response.dat") -> str:
    """Render the external passive-channel AC transfer as an ngspice deck."""
    if not response_file or Path(response_file).name != response_file:
        raise ValueError("response_file must be a plain filename")
    source = (
        "V_HALL N_SRC 0 DC 2.5 AC 1\n"
        if case.source_resistance_ohm == 0
        else "V_HALL SRC 0 DC 2.5 AC 1\n"
        f"R_SOURCE SRC N_SRC {case.source_resistance_ohm:.12g}\n"
    )
    return f"""* Stage 3 external Hall/ADS9324 passive input-channel co-validation
* Evidence: calculated values + ngspice small-signal AC analysis
* Not a DRV5055 or ADS9324 analog macromodel.
* ADS9324 input R/C are simplified as shunt loads on each input pin.
{source}R1 N_SRC N1 {case.r1_ohm:.12g}
C1 N1 0 {case.c1_f:.12g}
R2 N1 AINP {case.r2_ohm:.12g}
C2 AINP 0 {case.c2_f:.12g}
R_ADC_P AINP 0 {case.adc_input_resistance_ohm:.12g}
C_ADC_P AINP 0 {case.adc_input_capacitance_f:.12g}
R_ADC_M AINM 0 {case.adc_input_resistance_ohm:.12g}
C_ADC_M AINM 0 {case.adc_input_capacitance_f:.12g}
R_MATCH AINM 0 {case.return_match_ohm:.12g}

.control
set wr_singlescale
set wr_vecnames
set numdgt=15
ac dec 40 1 1Meg
let vdiff = v(AINP) - v(AINM)
wrdata {response_file} vdiff
quit
.endc
.end
"""


def _unknown_nodes(case: Stage3Case) -> tuple[list[str], dict[str, float]]:
    if case.source_resistance_ohm == 0:
        return ["N1", "AINP", "AINM"], {"N_SRC": 1.0}
    return ["N_SRC", "N1", "AINP", "AINM"], {}


def solve_external_nodes(
    frequency_hz: float,
    case: Stage3Case,
    *,
    source_voltage: complex = 1.0 + 0.0j,
    noise_branch: str | None = None,
) -> dict[str, complex]:
    """Solve the independent complex nodal model for the passive input network.

    The voltage source is fixed at source_voltage. For resistor-noise transfer,
    source_voltage is zero and a 1 A Norton source is injected across the
    selected physical external resistor.
    """
    if not math.isfinite(frequency_hz) or frequency_hz < 0:
        raise ValueError("frequency_hz must be finite and non-negative")
    names, fixed = _unknown_nodes(case)
    indices = {name: index for index, name in enumerate(names)}
    y_matrix = np.zeros((len(names), len(names)), dtype=np.complex128)
    rhs = np.zeros(len(names), dtype=np.complex128)

    def stamp_admittance(a: str, b: str | None, admittance: complex) -> None:
        a_unknown = a in indices
        b_unknown = b in indices if b is not None else False
        if a_unknown:
            ia = indices[a]
            y_matrix[ia, ia] += admittance
            if b_unknown:
                ib = indices[b]
                y_matrix[ia, ib] -= admittance
            elif b is not None:
                rhs[ia] += admittance * fixed.get(b, 0.0)
        if b_unknown:
            ib = indices[b]
            y_matrix[ib, ib] += admittance
            if a_unknown:
                ia = indices[a]
                y_matrix[ib, ia] -= admittance
            else:
                rhs[ib] += admittance * fixed.get(a, 0.0)

    def stamp_resistor(a: str, b: str | None, resistance_ohm: float) -> None:
        stamp_admittance(a, b, 1.0 / resistance_ohm)

    omega = 2.0 * math.pi * frequency_hz
    def stamp_capacitor(a: str, b: str | None, capacitance_f: float) -> None:
        if capacitance_f:
            stamp_admittance(a, b, 1j * omega * capacitance_f)

    if case.source_resistance_ohm > 0:
        stamp_resistor("N_SRC", "SRC", case.source_resistance_ohm)
        fixed["SRC"] = source_voltage
    # N_SRC is fixed to the source voltage for the ideal-source case.
    elif "N_SRC" not in fixed:
        fixed["N_SRC"] = source_voltage

    stamp_resistor("N_SRC", "N1", case.r1_ohm)
    stamp_capacitor("N1", None, case.c1_f)
    stamp_resistor("N1", "AINP", case.r2_ohm)
    stamp_capacitor("AINP", None, case.c2_f)
    stamp_resistor("AINP", None, case.adc_input_resistance_ohm)
    stamp_capacitor("AINP", None, case.adc_input_capacitance_f)
    stamp_resistor("AINM", None, case.adc_input_resistance_ohm)
    stamp_capacitor("AINM", None, case.adc_input_capacitance_f)
    stamp_resistor("AINM", None, case.return_match_ohm)

    if noise_branch is not None:
        branches = {
            "R1": ("N_SRC", "N1"),
            "R2": ("N1", "AINP"),
            "R_MATCH": ("AINM", None),
        }
        if noise_branch not in branches:
            raise ValueError("noise_branch must be R1, R2 or R_MATCH")
        a, b = branches[noise_branch]
        # One ampere injected from a to b. The orientation only changes sign.
        if a in indices:
            rhs[indices[a]] += 1.0
        if b is not None and b in indices:
            rhs[indices[b]] -= 1.0

    solution = np.linalg.solve(y_matrix, rhs)
    values = {name: complex(solution[index]) for name, index in indices.items()}
    values.update({name: complex(value) for name, value in fixed.items()})
    values["0"] = 0.0 + 0.0j
    return values


def external_transfer(frequency_hz: float, case: Stage3Case) -> complex:
    nodes = solve_external_nodes(frequency_hz, case)
    return nodes["AINP"] - nodes["AINM"]


def _parse_wrdata(path: Path) -> tuple[np.ndarray, np.ndarray]:
    frequencies: list[float] = []
    values: list[complex] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) < 3:
            continue
        try:
            numeric = [float(part) for part in parts[-3:]]
        except ValueError:
            continue
        frequencies.append(numeric[0])
        values.append(complex(numeric[1], numeric[2]))
    if len(frequencies) < 10:
        raise RuntimeError(f"ngspice returned too few AC data rows in {path}")
    return np.asarray(frequencies), np.asarray(values)


def _interpolate_complex(
    frequencies_hz: np.ndarray, values: np.ndarray, target_hz: float
) -> complex:
    log_f = np.log(frequencies_hz)
    target = math.log(target_hz)
    return complex(
        np.interp(target, log_f, values.real),
        np.interp(target, log_f, values.imag),
    )


def run_ngspice_case(
    case: Stage3Case,
    *,
    ngspice_executable: str | None = None,
    deck_path: Path | None = None,
) -> tuple[np.ndarray, np.ndarray, str]:
    """Execute one SPICE case and return frequency, complex gain and log text."""
    executable = ngspice_executable or shutil.which("ngspice")
    if not executable:
        raise FileNotFoundError("ngspice is required for Stage 3 SPICE co-validation")
    if deck_path is not None:
        deck_path.parent.mkdir(parents=True, exist_ok=True)
        workdir = deck_path.parent
        deck_file = deck_path
        response_path = workdir / f"{deck_path.stem}.response.dat"
        deck_file.write_text(
            render_ngspice_deck(case, response_path.name), encoding="utf-8"
        )
        response_file = response_path
        completed = subprocess.run(
            [executable, "-b", deck_file.name],
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    else:
        with tempfile.TemporaryDirectory(prefix="midi-pickup-stage3-") as folder:
            workdir = Path(folder)
            deck_file = workdir / "case.cir"
            response_file = workdir / "response.dat"
            deck_file.write_text(render_ngspice_deck(case), encoding="utf-8")
            completed = subprocess.run(
                [executable, "-b", deck_file.name],
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            log = completed.stdout + "\n" + completed.stderr
            if completed.returncode != 0 or not response_file.is_file():
                raise RuntimeError("ngspice failed:\n" + log[-12000:])
            frequencies, values = _parse_wrdata(response_file)
            return frequencies, values, log

    log = completed.stdout + "\n" + completed.stderr
    if completed.returncode != 0 or not response_file.is_file():
        raise RuntimeError("ngspice failed:\n" + log[-12000:])
    frequencies, values = _parse_wrdata(response_file)
    return frequencies, values, log


def _cascade_response(
    external: complex,
    frequency_hz: float,
    *,
    hall_bandwidth_hz: float = HALL_BANDWIDTH_HZ,
    adc_bandwidth_hz: float = ADC_LOW_BANDWIDTH_HZ,
) -> complex:
    hall = 1.0 / (1.0 + 1j * frequency_hz / hall_bandwidth_hz)
    adc = 1.0 / (1.0 + 1j * frequency_hz / adc_bandwidth_hz)
    return external * hall * adc


def _damped_db(value: complex) -> float:
    return 20.0 * math.log10(max(abs(value), 1e-30))


def _headroom_report(nominal_case: Stage3Case) -> dict:
    result = {}
    dc_nodes_at_one_v = solve_external_nodes(0.0, nominal_case)
    dc_gain = abs(dc_nodes_at_one_v["AINP"] - dc_nodes_at_one_v["AINM"])
    for name in ("A2", "A3", "A4"):
        variant = drv5055_variant(name)
        supply_min = 5.0 * 0.99
        supply_max = 5.0 * 1.01
        q_min = variant.quiescent_min_v_at_5v_25c / 5.0
        q_max = variant.quiescent_max_v_at_5v_25c / 5.0
        sensitivity_max = variant.sensitivity_max_v_per_mt
        sensor_min = supply_min * q_min - sensitivity_max * FIELD_ENVELOPE_MT
        sensor_max = supply_max * q_max + sensitivity_max * FIELD_ENVELOPE_MT
        low_nodes = solve_external_nodes(0.0, nominal_case, source_voltage=sensor_min)
        high_nodes = solve_external_nodes(0.0, nominal_case, source_voltage=sensor_max)
        ain_low = low_nodes["AINP"] - low_nodes["AINM"]
        ain_high = high_nodes["AINP"] - high_nodes["AINM"]
        cm_low = (low_nodes["AINP"] + low_nodes["AINM"]) / 2.0
        cm_high = (high_nodes["AINP"] + high_nodes["AINM"]) / 2.0
        result[name] = {
            "field_envelope_mt": FIELD_ENVELOPE_MT,
            "sensor_linear_field_limit_mt_at_25c": variant.linear_field_range_mt_minimum_at_25c,
            "sensor_field_margin_mt": variant.linear_field_range_mt_minimum_at_25c - FIELD_ENVELOPE_MT,
            "sensor_output_min_v": sensor_min,
            "sensor_output_max_v": sensor_max,
            "adc_input_differential_min_v": float(ain_low.real),
            "adc_input_differential_max_v": float(ain_high.real),
            "adc_full_scale_range_v": [-5.0, 5.0],
            "adc_positive_input_margin_v": 5.0 - float(ain_high.real),
            "ainp_ainm_common_mode_min_v": float(cm_low.real),
            "ainp_ainm_common_mode_max_v": float(cm_high.real),
            "single_ended_common_mode_limit": "not asserted; datasheet's ±12.5 V common-mode range is specified for differential mode",
            "sensor_output_rail_margin_low_v": sensor_min - 0.2,
            "sensor_output_rail_margin_high_v": supply_min - 0.2 - sensor_max,
            "sensor_linear_and_output_rails_pass": (
                FIELD_ENVELOPE_MT < variant.linear_field_range_mt_minimum_at_25c
                and sensor_min > 0.2
                and sensor_max < supply_min - 0.2
            ),
            "adc_differential_range_pass": -5.0 < float(ain_low.real) and float(ain_high.real) < 5.0,
            "dc_external_gain": dc_gain,
        }
    return result


def _noise_budget(nominal_case: Stage3Case, temperature_k: float = 298.15) -> dict:
    """Calculate Hall, external-resistor and ADC noise without double-counting quantization."""
    frequencies = np.geomspace(0.1, 1_000_000.0, 6000)
    hall_transfer_power = np.empty(frequencies.size, dtype=np.float64)
    resistor_psd = np.empty(frequencies.size, dtype=np.float64)
    branches = (
        ("R1", nominal_case.r1_ohm),
        ("R2", nominal_case.r2_ohm),
        ("R_MATCH", nominal_case.return_match_ohm),
    )
    for index, frequency in enumerate(frequencies):
        external = external_transfer(float(frequency), nominal_case)
        cascade = _cascade_response(external, float(frequency))
        hall_transfer_power[index] = abs(cascade) ** 2
        adc_pole = 1.0 / (1.0 + 1j * frequency / ADC_LOW_BANDWIDTH_HZ)
        total_psd = 0.0
        for branch, resistance in branches:
            transimpedance = solve_external_nodes(
                float(frequency), nominal_case, source_voltage=0.0, noise_branch=branch
            )
            z_out = transimpedance["AINP"] - transimpedance["AINM"]
            total_psd += abs(z_out * adc_pole) ** 2 * (
                4.0 * BOLTZMANN_J_K * temperature_k / resistance
            )
        resistor_psd[index] = total_psd

    enbw_hz = float(np.trapezoid(hall_transfer_power, frequencies))
    hall_noise_rms_mt = HALL_NOISE_DENSITY_MT_SQRT_HZ * math.sqrt(enbw_hz)
    dc_gain = abs(external_transfer(0.0, nominal_case))
    resistor_noise_v_rms = math.sqrt(
        float(np.trapezoid(resistor_psd, frequencies))
    )
    a2_sensitivity = drv5055_variant("A2").sensitivity_v_per_mt
    resistor_noise_field_mt = resistor_noise_v_rms / (
        a2_sensitivity * dc_gain
    )

    adc_snr_db = 87.0
    full_scale_sine_rms_v = 5.0 / math.sqrt(2.0)
    adc_snr_noise_v_rms = full_scale_sine_rms_v / (
        10.0 ** (adc_snr_db / 20.0)
    )
    adc_snr_noise_field_mt = adc_snr_noise_v_rms / (
        a2_sensitivity * dc_gain
    )
    quantization_lsb_v = 10.0 / (1 << 16)
    quantization_noise_v_rms = quantization_lsb_v / math.sqrt(12.0)
    quantization_noise_field_mt = quantization_noise_v_rms / (
        a2_sensitivity * dc_gain
    )
    total_without_quantization = math.sqrt(
        hall_noise_rms_mt**2
        + resistor_noise_field_mt**2
        + adc_snr_noise_field_mt**2
    )
    return {
        "temperature_k": temperature_k,
        "integration_band_hz": [0.1, 1_000_000.0],
        "hall_noise_density_mt_sqrt_hz": HALL_NOISE_DENSITY_MT_SQRT_HZ,
        "hall_noise_equivalent_bandwidth_hz": enbw_hz,
        "hall_noise_equivalent_field_rms_mt": hall_noise_rms_mt,
        "external_resistor_noise_v_rms_at_adc_input": resistor_noise_v_rms,
        "external_resistor_noise_equivalent_field_rms_mt": resistor_noise_field_mt,
        "adc_snr_db_typical_low_bandwidth_plus_minus_5v": adc_snr_db,
        "adc_snr_noise_v_rms_at_adc_input": adc_snr_noise_v_rms,
        "adc_snr_noise_equivalent_field_rms_mt": adc_snr_noise_field_mt,
        "ideal_adc_lsb_v": quantization_lsb_v,
        "ideal_quantization_noise_v_rms": quantization_noise_v_rms,
        "ideal_quantization_noise_equivalent_field_rms_mt": quantization_noise_field_mt,
        "combined_rms_field_noise_excluding_separate_quantization": total_without_quantization,
        "quantization_not_added_to_combined_total": "The 87 dB ADC SNR measurement already includes converter noise; adding ideal quantization as an independent term would double-count a component of ADC noise.",
        "excluded_noise_terms": [
            "ADC internal reference spectral noise is not given as a usable density in the retrieved datasheet conditions.",
            "Hall output source resistance is unknown; its possible thermal noise is not modelled.",
            "Ambient magnetic interference, power-supply coupling, sensor-to-sensor correlated noise and PCB parasitics are not modelled.",
            "ADS9324 87 dB SNR is a typical full-scale-sine measurement condition, not a guaranteed noise spectral density.",
        ],
    }


def run_stage3_spice_study(
    output_dir: Path,
    *,
    ngspice_executable: str | None = None,
) -> dict:
    """Run all source/load/component corner cases against ngspice."""
    executable = ngspice_executable or shutil.which("ngspice")
    if not executable:
        raise FileNotFoundError("ngspice is required; install ngspice before running Stage 3")

    output_dir.mkdir(parents=True, exist_ok=True)
    deck_dir = output_dir / "decks"
    deck_dir.mkdir(parents=True, exist_ok=True)
    versions = subprocess.run(
        [executable, "--version"], capture_output=True, text=True, timeout=15, check=False
    )
    version_text = versions.stdout + versions.stderr
    version_match = re.search(r"ngspice-(\d+(?:\.\d+)*)", version_text, re.IGNORECASE)
    spice_version = version_match.group(0) if version_match else version_text.strip().splitlines()[0:3]

    cases = []
    analytic_errors = []
    case_counter = 0
    for source_r in SOURCE_RESISTANCE_OHM_CORNERS:
        for input_r in ADC_INPUT_RESISTANCE_OHM_CORNERS:
            for corner_index, corner in enumerate(tolerance_corners()):
                case = make_case(source_r, input_r, corner)
                deck_path = deck_dir / (
                    f"case_{case_counter:03d}_rs{int(source_r)}_rin{int(input_r)}_c{corner_index:02d}.cir"
                )
                frequencies, spice_values, log = run_ngspice_case(
                    case,
                    ngspice_executable=executable,
                    deck_path=deck_path,
                )
                sample_frequencies = (1_000.0, 8_000.0, 32_000.0, 48_000.0, 64_000.0)
                comparisons = []
                for frequency in sample_frequencies:
                    spice_value = _interpolate_complex(frequencies, spice_values, frequency)
                    analytic_value = external_transfer(frequency, case)
                    error = abs(spice_value - analytic_value)
                    analytic_errors.append(error)
                    comparisons.append({
                        "frequency_hz": frequency,
                        "spice_magnitude": abs(spice_value),
                        "analytic_magnitude": abs(analytic_value),
                        "absolute_complex_error": error,
                    })

                external_8k = _interpolate_complex(frequencies, spice_values, 8_000.0)
                combined_8k = _cascade_response(external_8k, 8_000.0)
                sample_rate_results = {}
                for sample_rate in SAMPLE_RATES_HZ:
                    nyquist = sample_rate / 2.0
                    external_nyquist = _interpolate_complex(
                        frequencies, spice_values, nyquist
                    )
                    combined_nyquist = _cascade_response(external_nyquist, nyquist)
                    sample_rate_results[str(sample_rate)] = {
                        "nyquist_hz": nyquist,
                        "combined_attenuation_db": -_damped_db(combined_nyquist),
                        "combined_phase_deg": float(np.angle(combined_nyquist, deg=True)),
                    }
                cases.append({
                    "case_id": case_counter,
                    **asdict(case),
                    "tolerance_scales": {
                        "r1": corner[0],
                        "r2": corner[1],
                        "c1": corner[2],
                        "c2": corner[3],
                    },
                    "external_8khz_magnitude_db": _damped_db(external_8k),
                    "combined_8khz_magnitude_db": _damped_db(combined_8k),
                    "combined_8khz_phase_deg": float(np.angle(combined_8k, deg=True)),
                    "sample_rate_results": sample_rate_results,
                    "spice_vs_independent_nodal_checks": comparisons,
                    "return_match_error_fraction": case.return_match_error_fraction,
                    "deck": deck_path.relative_to(output_dir).as_posix(),
                    "log_tail": log[-1000:],
                })
                case_counter += 1

    nominal_case = Stage3Case(
        source_resistance_ohm=100.0,
        adc_input_resistance_ohm=1_000_000.0,
    )
    headroom = _headroom_report(nominal_case)
    noise = _noise_budget(nominal_case)
    maximum_error = float(max(analytic_errors))
    worst_case_8k_loss = max(-item["combined_8khz_magnitude_db"] for item in cases)
    sample_rate_aggregates = {}
    for rate in SAMPLE_RATES_HZ:
        results = [item["sample_rate_results"][str(rate)] for item in cases]
        sample_rate_aggregates[str(rate)] = {
            "worst_case_attenuation_db": min(
                item["combined_attenuation_db"] for item in results
            ),
            "best_case_attenuation_db": max(
                item["combined_attenuation_db"] for item in results
            ),
            "nyquist_hz": rate / 2,
        }

    worst_96 = min(
        cases,
        key=lambda item: item["sample_rate_results"]["96000"]["combined_attenuation_db"],
    )
    nominal = min(
        cases,
        key=lambda item: (
            abs(item["source_resistance_ohm"] - 100.0)
            + abs(item["adc_input_resistance_ohm"] - 1_000_000.0)
            + sum(abs(value - 1.0) for value in item["tolerance_scales"].values())
        ),
    )
    acceptance = {
        "all_144_ngspice_cases_completed": len(cases) == 144,
        "spice_matches_independent_nodal_model_within_1e_6": maximum_error < 1e-6,
        "combined_8khz_passband_loss_worst_case_le_2db": worst_case_8k_loss <= 2.0,
        "96ksps_nyquist_attenuation_worst_case_ge_20db": sample_rate_aggregates["96000"]["worst_case_attenuation_db"] >= 20.0,
        "all_three_hall_variants_inside_declared_36mt_sensor_and_adc_ranges": all(
            item["sensor_linear_and_output_rails_pass"]
            and item["adc_differential_range_pass"]
            for item in headroom.values()
        ),
    }
    report = {
        "status": "passed" if all(acceptance.values()) else "failed",
        "evidence_class": "ngspice_external_network_simulation_and_independent_calculation",
        "spice_engine": spice_version,
        "simulation_scope": "one external two-pole passive sensor channel with per-pin ADS9324 input loading approximation",
        "case_count": len(cases),
        "sweep": {
            "hall_source_resistance_ohm_assumed": list(SOURCE_RESISTANCE_OHM_CORNERS),
            "ads9324_input_resistance_ohm_datasheet_range": list(ADC_INPUT_RESISTANCE_OHM_CORNERS),
            "ads9324_input_capacitance_pf_modelled_per_input": ADC_INPUT_CAPACITANCE_F * 1e12,
            "independent_resistor_capacitor_tolerance_corners": len(tolerance_corners()),
            "sample_rates_hz": list(SAMPLE_RATES_HZ),
            "component_nominals": {
                "r1_ohm": 680.0,
                "r2_ohm": 680.0,
                "c1_f": 3.3e-9,
                "c2_f": 3.3e-9,
                "return_match_ohm": 1470.0,
                "resistor_tolerance_fraction": 0.01,
                "capacitor_tolerance_fraction": 0.05,
            },
        },
        "source_resistance_match": {
            str(source_r): {
                "signal_path_source_resistance_ohm": source_r + 1360.0,
                "return_match_ohm": 1470.0,
                "mismatch_fraction": abs(1470.0 - (source_r + 1360.0)) / (source_r + 1360.0),
            }
            for source_r in SOURCE_RESISTANCE_OHM_CORNERS
        },
        "sample_rate_comparison": sample_rate_aggregates,
        "passband_loss_8khz_worst_case_db": worst_case_8k_loss,
        "maximum_spice_vs_analytic_complex_error": maximum_error,
        "headroom": headroom,
        "noise_budget": noise,
        "acceptance_checks": acceptance,
        "nominal_case_id": nominal["case_id"],
        "worst_96ksps_case_id": worst_96["case_id"],
        "selected_cases": [nominal, worst_96],
        "cases": cases,
        "limitations": [
            "DRV5055 is represented as an ideal 2.5 V biased source with its 20 kHz typical bandwidth applied as a separate first-order cascade; no vendor analog macromodel or output-resistance specification is assumed.",
            "The 0/100/300 Ω Hall output resistance values are sensitivity points only. TI does not publish a guaranteed output-resistance range in the retrieved DRV5055 electrical table.",
            "The ADS9324 input resistance (0.8–1.2 MΩ) and 10 pF input capacitance are simplified as per-pin shunt loads. The 10 pF is lumped to ground in this small-signal model; it is not an internal vendor netlist.",
            "The ADS9324 low-bandwidth 25.5 kHz input filter is represented by a first-order pole. The ADC PGA, clamp, driver, switched acquisition effects and silicon parasitics are not modelled by ngspice.",
            "The Hall 20 kHz and ADS9324 25.5 kHz filters are cascaded analytically after the external-network SPICE data; the combined transfer is a mixed evidence model, not an all-SPICE vendor simulation.",
            "Single-ended AINP/AINM node voltages and common-mode values are reported, but no ±2.5 V single-ended common-mode limit is asserted. TI's ±12.5 V common-mode specification applies to differential mode; the single-ended constraint requires device-specific clarification.",
            "The passive resistor thermal-noise contribution is independently calculated. Hall noise density and ADC SNR are datasheet typical estimates; ADC reference spectral noise, ambient interference and unknown sensor-source thermal noise are excluded.",
            "The 87 dB ADS9324 SNR term is used as the converter-noise estimate. Ideal quantization noise is reported separately but not added again, avoiding double-counting inside the measured SNR.",
            "No schematic ERC, PCB parasitics, controller timing, sensor/magnet field map, device bench measurement or physical validation is included.",
        ],
    }
    (output_dir / "stage3-spice-circuit-validation.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/stage3-spice"))
    args = parser.parse_args()
    result = run_stage3_spice_study(args.output_dir)
    print(json.dumps({
        "status": result["status"],
        "case_count": result["case_count"],
        "maximum_spice_vs_analytic_complex_error": result["maximum_spice_vs_analytic_complex_error"],
        "sample_rate_comparison": result["sample_rate_comparison"],
        "acceptance_checks": result["acceptance_checks"],
        "report": str(args.output_dir / "stage3-spice-circuit-validation.json"),
    }, indent=2))
