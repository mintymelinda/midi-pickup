#!/usr/bin/env python3
"""ADS9324 input-loading and datasheet-bounded noise/filter study.

The TI ADS9324 has no public analog SPICE macromodel in its product folder;
the listed IBIS model covers digital I/O, not the analog PGA/SAR/noise path.
This runner therefore uses ngspice for the external passive input network and
explicit datasheet-equation calculations for converter noise and digital
filtering. The OSR=32 noise reduction is an ideal white-noise averaging bound,
not a guaranteed device result.
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

ROOT = Path("/workspace")
OUT = ROOT / "artifacts/ngspice/ads9324"
NETLIST_DIR = OUT / "netlists"
SAMPLE_RATE_HZ = 31_250.0
INPUT_RATE_HZ = 1_000_000.0
BLOCK_AVERAGE_OSR = 32
ADS9324_RANGE_PEAK_V = 2.5
ADS9324_SNR_DB = 82.0  # differential, +/-2.5 V, low-bandwidth, 1 kHz, -0.1 dBFS
ADS9324_RANGE_ALTERNATIVES = [
    {"range_peak_v": 2.5, "snr_db": 82.0},
    {"range_peak_v": 5.0, "snr_db": 87.0},
    {"range_peak_v": 6.25, "snr_db": 87.0},
]
ADS131M08_NOISE_VRMS = 21.31e-6  # gain 1, OSR 128, 32 kSPS, TI SBAS950B Table 7-1
COMPARISON_SIGNAL_PEAK_V = 1.2  # ADS131M08 gain-1 differential full-scale reference
ANALOG_HP_HZ = 0.6337
ANALOG_LP_HZ = 8067.0
INTERNAL_LPF_HZ = 25_500.0
FREQUENCIES_HZ = [61.7, 329.6, 1_000.0, 2_000.0, 3_000.0, 4_000.0, 5_000.0, 8_000.0]


def db(value: float) -> float:
    return 20.0 * math.log10(max(abs(value), 1e-300))


def boxcar_magnitude(frequency_hz: float, input_rate_hz: float, osr: int) -> float:
    if frequency_hz == 0:
        return 1.0
    numerator = math.sin(math.pi * osr * frequency_hz / input_rate_hz)
    denominator = osr * math.sin(math.pi * frequency_hz / input_rate_hz)
    return abs(numerator / denominator)


def first_order_lowpass_magnitude(frequency_hz: float, corner_hz: float) -> float:
    return 1.0 / math.sqrt(1.0 + (frequency_hz / corner_hz) ** 2)


def run_input_network() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    NETLIST_DIR.mkdir(parents=True, exist_ok=True)
    deck = NETLIST_DIR / "ads9324-input-network.cir"
    raw = OUT / "input-network-ac.dat"
    log = OUT / "input-network.log"
    deck.write_text(f"""ADS9324 external Hall input network
* TI SBASB22: 1 Mohm input resistance per AIN pin, 10 pF input capacitance.
* Two 1 Mohm pin loads are modeled independently to the VCM reference.
* Internal 25.5 kHz PGA low-bandwidth pole is calculated separately.
VHAL HALL 0 DC 1.65 AC 1
VVCM VCM 0 DC 1.65 AC 0
CCOUPLE HALL SRC 1u
RBIAS SRC VCM 1Meg
RSERP SRC AINP 1k
RSERN VCM AINN 1k
CDIFF AINP AINN 10n
RINP AINP VCM 1Meg
RINN AINN VCM 1Meg
CINP AINP VCM 10p
CINN AINN VCM 10p
.control
set wr_singlescale
set wr_vecnames
ac dec 100 0.01 100k
let vdiff = v(AINP)-v(AINN)
let gain_db = db(vdiff)
wrdata {raw.as_posix()} gain_db
quit
.endc
.end
""", encoding="utf-8")
    with log.open("w", encoding="utf-8") as stream:
        subprocess.run(["ngspice", "-b", str(deck)], check=True, stdout=stream, stderr=subprocess.STDOUT)
    rows = []
    for line in raw.read_text(encoding="utf-8").splitlines():
        try:
            values = [float(v) for v in line.split()]
        except ValueError:
            continue
        if len(values) >= 2:
            rows.append((values[0], values[-1]))
    if len(rows) < 10:
        raise RuntimeError(f"ADS9324 AC sweep returned only {len(rows)} rows")
    mid = min(range(len(rows)), key=lambda i: abs(rows[i][0] - 100.0))
    threshold = rows[mid][1] - 3.0

    def crossing(a, b):
        f1, y1 = a
        f2, y2 = b
        fraction = (threshold - y1) / (y2 - y1)
        return 10 ** (math.log10(f1) + fraction * (math.log10(f2) - math.log10(f1)))

    hp = next((crossing(rows[i - 1], rows[i]) for i in range(1, mid + 1)
               if rows[i - 1][1] < threshold <= rows[i][1]), None)
    lp = next((crossing(rows[i - 1], rows[i]) for i in range(mid + 1, len(rows))
               if rows[i - 1][1] >= threshold > rows[i][1]), None)
    if hp is None or lp is None:
        raise RuntimeError("Could not identify ADS9324 input-network -3 dB corners")
    return {"highpass_corner_hz": hp, "lowpass_corner_hz": lp,
            "midband_gain_db": rows[mid][1], "raw_data": raw.name, "ngspice_log": log.name}


def calculate() -> dict:
    # TI SNR is measured with a near-full-scale sine. Convert it to equivalent
    # RMS input noise at the +/-2.5 V range, then show the ideal OSR=32 white
    # noise averaging bound. The device's actual OSR-dependent SNR is not
    # specified as a guaranteed value by the datasheet.
    range_results = []
    for candidate_range in ADS9324_RANGE_ALTERNATIVES:
        sine_rms_at_fullscale = candidate_range["range_peak_v"] / math.sqrt(2.0)
        unaveraged = sine_rms_at_fullscale / (10.0 ** (candidate_range["snr_db"] / 20.0))
        averaged = unaveraged / math.sqrt(BLOCK_AVERAGE_OSR)
        same_signal_snr = 20.0 * math.log10(
            (COMPARISON_SIGNAL_PEAK_V / math.sqrt(2.0)) / averaged
        )
        range_results.append({
            "differential_range_peak_v": candidate_range["range_peak_v"],
            "datasheet_snr_db": candidate_range["snr_db"],
            "unaveraged_equivalent_noise_vrms": unaveraged,
            "osr32_ideal_white_noise_average_vrms": averaged,
            "snr_at_comparison_signal_db_ideal_osr32": same_signal_snr,
            "noise_ratio_to_ads131m08": averaged / ADS131M08_NOISE_VRMS,
        })
    selected = next(item for item in range_results if item["differential_range_peak_v"] == ADS9324_RANGE_PEAK_V)
    ads9324_noise_unaveraged = selected["unaveraged_equivalent_noise_vrms"]
    ads9324_noise_ideal_average = selected["osr32_ideal_white_noise_average_vrms"]
    ads131_snr_at_same_signal_peak = 20.0 * math.log10(
        (COMPARISON_SIGNAL_PEAK_V / math.sqrt(2.0)) / ADS131M08_NOISE_VRMS
    )
    ads9324_snr_at_same_signal_peak = selected["snr_at_comparison_signal_db_ideal_osr32"]
    group_delay_s = (BLOCK_AVERAGE_OSR - 1) / (2.0 * INPUT_RATE_HZ)
    output_rate = INPUT_RATE_HZ / BLOCK_AVERAGE_OSR
    response = []
    for f in FREQUENCIES_HZ:
        ext = first_order_lowpass_magnitude(f, ANALOG_LP_HZ)
        int_lpf = first_order_lowpass_magnitude(f, INTERNAL_LPF_HZ)
        average = boxcar_magnitude(f, INPUT_RATE_HZ, BLOCK_AVERAGE_OSR)
        response.append({
            "frequency_hz": f,
            "external_rev_a_lp_db": db(ext),
            "ads9324_internal_25_5khz_lp_db": db(int_lpf),
            "osr32_boxcar_db": db(average),
            "combined_lowpass_db": db(ext * int_lpf * average),
        })
    return {
        "status": "passed",
        "evidence_class": "datasheet_bounded_calculation_plus_ngspice_passive_simulation",
        "device": "Texas Instruments ADS9324",
        "datasheet": "SBASB22, Rev. December 2025",
        "sampling": {
            "input_rate_hz": INPUT_RATE_HZ,
            "block_average_osr": BLOCK_AVERAGE_OSR,
            "output_rate_hz": output_rate,
            "output_period_us": 1e6 / output_rate,
            "boxcar_group_delay_us": group_delay_s * 1e6,
        },
        "noise": {
            "ads9324_snr_db_at_full_scale": ADS9324_SNR_DB,
            "ads9324_input_range_peak_v": ADS9324_RANGE_PEAK_V,
            "ads9324_unaveraged_equivalent_noise_vrms": ads9324_noise_unaveraged,
            "ads9324_osr32_ideal_white_noise_average_vrms": ads9324_noise_ideal_average,
            "ads131m08_32ksps_gain1_noise_vrms": ADS131M08_NOISE_VRMS,
            "comparison_signal_peak_v": COMPARISON_SIGNAL_PEAK_V,
            "ads131m08_snr_at_comparison_signal_db": ads131_snr_at_same_signal_peak,
            "ads9324_snr_at_comparison_signal_ideal_osr32_db": ads9324_snr_at_same_signal_peak,
            "range_sensitivity": range_results,
            "ideal_osr32_noise_ratio_ads9324_to_ads131": ads9324_noise_ideal_average / ADS131M08_NOISE_VRMS,
            "ideal_osr32_snr_advantage_db": ads9324_snr_at_same_signal_peak - ads131_snr_at_same_signal_peak,
        },
        "frequency_response": response,
        "limitations": [
            "TI's ADS9324 product page provides an IBIS model for digital I/O, not an analog PGA/SAR/noise SPICE macromodel.",
            "The ADS9324 SNR value is typical at maximum throughput and near-full-scale 1 kHz input; it is not a guaranteed OSR=32 noise specification.",
            "The OSR=32 noise improvement assumes independent white noise and is an ideal estimate, not measured or guaranteed device performance.",
            "The 1 MHz / 32 block-average operating point is a candidate calculation; exact register configuration, timing, output rate and filter behavior require datasheet review and target validation.",
            "The input network uses two 1 Mohm pin-to-VCM loads per the datasheet input resistance description; actual common-mode and source interaction must be checked against the full input circuit.",
            "The 25.5 kHz internal low-bandwidth pole is represented as a first-order approximation; TI's measured analog filter response is not a one-pole transfer function.",
            "The Rev A 1 kOhm / 10 nF external differential network is retained as a comparison assumption, not an approved ADS9324 schematic.",
            "No DRV5055 output impedance/noise, Hall field amplitude, PCB parasitics, ADC INL, channel crosstalk, or physical device behavior is measured here.",
        ],
    }


def main() -> None:
    report = calculate()
    report["input_network"] = run_input_network()
    checks = {
        "block_average_produces_32ksps": math.isclose(report["sampling"]["output_rate_hz"], 31_250.0),
        "group_delay_is_15_5us": math.isclose(report["sampling"]["boxcar_group_delay_us"], 15.5),
        "ads9324_osr32_noise_within_2db_of_ads131_reference": report["noise"]["ideal_osr32_noise_ratio_ads9324_to_ads131"] < 1.25,
        "input_network_midband_gain_near_unity": abs(report["input_network"]["midband_gain_db"]) < 0.2,
        "input_network_highpass_in_range": 0.1 < report["input_network"]["highpass_corner_hz"] < 0.5,
        "input_network_lowpass_in_range": 6_000 < report["input_network"]["lowpass_corner_hz"] < 10_000,
    }
    report["checks"] = checks
    report["status"] = "passed" if all(checks.values()) else "failed"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
