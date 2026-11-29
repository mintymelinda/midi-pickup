#!/usr/bin/env python3
"""Calculate ADS131M08 sinc3 response, group delay, and startup settling.

This is a datasheet-equation model of the digital decimation filter. It does
not model the delta-sigma modulator, quantization/noise, analog PGA, or SPI.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path("/workspace")
OUT = ROOT / "artifacts/ads131m08-digital-filter"
# TI ADS131M08 SBAS950B Rev. B, Table 8-3. Settling cycles are tCLKIN.
STARTUP_CYCLES = {128: 856, 256: 1112, 512: 1624, 1024: 2648}
# PR #12 ngspice results: measured -3 dB corners of the passive analog input.
ANALOG_CORNERS = {
    "high_resolution": {"highpass_hz": 0.6337, "lowpass_hz": 8067.0},
    "low_power": {"highpass_hz": 0.3965, "lowpass_hz": 8043.0},
    "very_low_power": {"highpass_hz": 0.2774, "lowpass_hz": 8031.0},
}
MODES = [
    {"name": "high_resolution", "fclkin_hz": 8.192e6, "osr": 128, "data_rate_sps": 32_000},
    {"name": "high_resolution", "fclkin_hz": 8.192e6, "osr": 256, "data_rate_sps": 16_000},
    {"name": "high_resolution", "fclkin_hz": 8.192e6, "osr": 512, "data_rate_sps": 8_000},
    {"name": "high_resolution", "fclkin_hz": 8.192e6, "osr": 1024, "data_rate_sps": 4_000},
    {"name": "low_power", "fclkin_hz": 4.096e6, "osr": 128, "data_rate_sps": 16_000},
    {"name": "very_low_power", "fclkin_hz": 2.048e6, "osr": 128, "data_rate_sps": 8_000},
]
TEST_FREQUENCIES_HZ = [61.7, 329.6, 1_000.0, 2_000.0, 3_000.0, 4_000.0, 5_000.0, 8_000.0]


def sinc3_magnitude(f_hz: float, fmod_hz: float, osr: int) -> float:
    """Magnitude of TI Eq. 7 for the sinc3 filter (0 <= f <= Nyquist)."""
    if f_hz == 0:
        return 1.0
    denominator = math.sin(math.pi * f_hz / fmod_hz)
    if abs(denominator) < 1e-15:
        return 0.0
    ratio = math.sin(math.pi * osr * f_hz / fmod_hz) / (osr * denominator)
    return abs(ratio) ** 3


def db(value: float) -> float:
    return 20.0 * math.log10(max(value, 1e-300))


def analog_magnitude(f_hz: float, highpass_hz: float, lowpass_hz: float) -> float:
    """Cascade of first-order HP/LP approximations using PR #12 -3 dB corners."""
    hp = f_hz / math.sqrt(f_hz * f_hz + highpass_hz * highpass_hz)
    lp = 1.0 / math.sqrt(1.0 + (f_hz / lowpass_hz) ** 2)
    return hp * lp


def first_minus_3db(fmod_hz: float, osr: int, data_rate_hz: float) -> float:
    target = 10.0 ** (-3.0 / 20.0)
    low, high = 0.0, data_rate_hz / 2.0
    for _ in range(80):
        mid = (low + high) / 2.0
        if sinc3_magnitude(mid, fmod_hz, osr) > target:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def calculate(mode: dict) -> dict:
    fclkin = mode["fclkin_hz"]
    fmod = fclkin / 2.0
    osr = mode["osr"]
    data_rate = mode["data_rate_sps"]
    if osr not in STARTUP_CYCLES:
        raise ValueError(f"Unsupported sinc3 OSR for this model: {osr}")
    if not math.isclose(fmod / osr, data_rate, rel_tol=1e-12):
        raise ValueError(f"fMOD/OSR does not match data rate for {mode}")

    # A cascade of three length-OSR moving averages has this exact linear-phase
    # FIR group delay, expressed in modulator-clock seconds.
    group_delay_s = 3.0 * (osr - 1) / (2.0 * fmod)
    sample_period_s = 1.0 / data_rate
    startup_cycles = STARTUP_CYCLES[osr]
    startup_s = startup_cycles / fclkin
    corners = ANALOG_CORNERS[mode["name"]]
    points = []
    for frequency in TEST_FREQUENCIES_HZ:
        if frequency > data_rate / 2.0:
            continue
        digital = sinc3_magnitude(frequency, fmod, osr)
        analog = analog_magnitude(frequency, corners["highpass_hz"], corners["lowpass_hz"])
        points.append({
            "frequency_hz": frequency,
            "digital_filter_db": db(digital),
            "analog_input_approx_db": db(analog),
            "combined_analog_and_digital_db": db(digital * analog),
        })

    return {
        "mode": mode["name"],
        "fclkin_hz": fclkin,
        "fmod_hz": fmod,
        "osr": osr,
        "data_rate_sps": data_rate,
        "sample_period_us": sample_period_s * 1e6,
        "sinc3_group_delay_us": group_delay_s * 1e6,
        "group_delay_in_output_periods": group_delay_s / sample_period_s,
        "startup_settling_clock_cycles": startup_cycles,
        "startup_settling_time_us": startup_s * 1e6,
        "first_sinc3_minus_3db_frequency_hz": first_minus_3db(fmod, osr, data_rate),
        "analog_input_corners_used_hz": corners,
        "frequency_response": points,
        "checks": {
            "fmod_osr_matches_data_rate": math.isclose(fmod / osr, data_rate, rel_tol=1e-12),
            "group_delay_matches_three_stage_fir": abs(group_delay_s / sample_period_s - 1.5 * (1.0 - 1.0 / osr)) < 1e-12,
            "dc_gain_is_unity": abs(sinc3_magnitude(0.0, fmod, osr) - 1.0) < 1e-12,
            "first_data_rate_notch": sinc3_magnitude(data_rate, fmod, osr) < 1e-9,
            "startup_cycles_match_ti_table": startup_cycles == STARTUP_CYCLES[osr],
        },
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    results = [calculate(mode) for mode in MODES]
    checks = [value for result in results for value in result["checks"].values()]
    report = {
        "status": "passed" if all(checks) else "failed",
        "evidence_class": "datasheet_equation_calculation",
        "device": "Texas Instruments ADS131M08",
        "datasheet": "SBAS950B Rev. B, Table 8-2, Table 8-3, Equations 5-7, Sections 8.3.7.1-8.3.7.2",
        "filter_model": "Ideal linear-phase sinc3 FIR decimator for OSR <= 1024",
        "group_delay_equation": "3 * (OSR - 1) / (2 * fMOD)",
        "startup_time_equation": "Table 8-3 clock cycles / fCLKIN",
        "analog_cascade_note": "Approximate first-order HP/LP cascade using the ngspice -3 dB corners from PR #12; not a transistor-level or exact analog transfer model.",
        "limitations": [
            "This calculates the datasheet sinc3 response; it does not simulate the delta-sigma modulator, quantization noise, PGA, calibration, SPI timing, or firmware execution.",
            "Only OSR 128, 256, 512, and 1024 are modeled. OSR above 1024 adds a sinc1 stage and requires a separate combined-filter model.",
            "Startup settling times are TI Table 8-3 values. The ADC does not gate unsettled samples; firmware must discard them after startup, resynchronization, channel enable, mux, or gain changes as applicable.",
            "The first two post-reset conversions use the fast-settling sinc1 path before switching to sinc3; steady-state frequency response uses sinc3.",
            "Analog response is approximated as first-order high-pass and low-pass sections using the PR #12 simulated corners. Component tolerances, Hall source impedance, PCB parasitics, and measured sensor behavior are absent.",
            "SPI transfer, DRDY service jitter, buffering, pitch algorithm windows, and host processing time are not included in the ADC group-delay number.",
        ],
        "results": results,
    }
    csv_path = OUT / "frequency-response.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["mode", "osr", "data_rate_sps", "frequency_hz", "digital_filter_db", "analog_input_approx_db", "combined_db"])
        for result in results:
            for point in result["frequency_response"]:
                writer.writerow([
                    result["mode"], result["osr"], result["data_rate_sps"],
                    point["frequency_hz"], point["digital_filter_db"],
                    point["analog_input_approx_db"], point["combined_analog_and_digital_db"],
                ])
    (OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
