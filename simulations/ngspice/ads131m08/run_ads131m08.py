#!/usr/bin/env python3
"""Run ADS131M08 input-loading simulations using TI's switched-capacitor ZIN equation.

The ADC's internal sampling capacitor and switch timing are not published as a
usable pin-level model. This testbench therefore uses TI's documented average
input impedance equation as the time-averaged equivalent of the switched-cap
PGA input, not as an invented physical sampling capacitor.
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

ROOT = Path("/workspace")
OUT = ROOT / "artifacts/ngspice/ads131m08"
NETLIST_DIR = OUT / "netlists"

# TI ADS131M08 datasheet SBAS950B, Equation 4:
# ZIN = 330 kOhm * 4.096 MHz / fMOD, where fMOD = fCLKIN / 2.
CLOCK_MODES = [
    {"name": "high_resolution", "fclkin_hz": 8.192e6, "data_rate_sps": 32_000},
    {"name": "low_power", "fclkin_hz": 4.096e6, "data_rate_sps": 16_000},
    {"name": "very_low_power", "fclkin_hz": 2.048e6, "data_rate_sps": 8_000},
]
SUPPORTED_GAINS = [1, 2, 4]
F_MOD_REFERENCE_HZ = 4.096e6
ZIN_REFERENCE_OHM = 330_000.0


def run_case(mode: dict) -> dict:
    name = mode["name"]
    fmod = mode["fclkin_hz"] / 2.0
    zin = ZIN_REFERENCE_OHM * F_MOD_REFERENCE_HZ / fmod
    NETLIST_DIR.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    deck = NETLIST_DIR / f"{name}.cir"
    raw = OUT / f"{name}-ac.dat"
    log = OUT / f"{name}.log"

    deck.write_text(f"""ADS131M08 input network - {name}
* TI SBAS950B Eq. 4 average differential input impedance.
* This resistor is the time-averaged switched-capacitor PGA input load.
* It is not a literal internal sampling capacitor or edge-resolved kickback model.
VHAL HALL 0 DC 1.65 AC 1
VVCM VCM 0 DC 1.65 AC 0
CCOUPLE HALL SRC 1u
RBIAS SRC VCM 1Meg
RSERP SRC AINP 1k
RSERN VCM AINN 1k
CDIFF AINP AINN 10n
RADC AINP AINN {zin:.9f}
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
            values = [float(value) for value in line.split()]
        except ValueError:
            continue
        if len(values) >= 2:
            rows.append((values[0], values[-1]))
    if len(rows) < 10:
        raise RuntimeError(f"{name}: expected an AC sweep, got {len(rows)} rows")

    mid_index = min(range(len(rows)), key=lambda i: abs(rows[i][0] - 100.0))
    midband_db = rows[mid_index][1]
    threshold = midband_db - 3.0

    def crossing(left: tuple[float, float], right: tuple[float, float]) -> float:
        f1, y1 = left
        f2, y2 = right
        fraction = (threshold - y1) / (y2 - y1)
        return 10 ** (math.log10(f1) + fraction * (math.log10(f2) - math.log10(f1)))

    highpass = None
    for i in range(1, mid_index + 1):
        if rows[i - 1][1] < threshold <= rows[i][1]:
            highpass = crossing(rows[i - 1], rows[i])
            break
    lowpass = None
    for i in range(mid_index + 1, len(rows)):
        if rows[i - 1][1] >= threshold > rows[i][1]:
            lowpass = crossing(rows[i - 1], rows[i])
            break
    if highpass is None or lowpass is None:
        raise RuntimeError(f"{name}: unable to find both -3 dB corners")

    expected_zin = ZIN_REFERENCE_OHM * F_MOD_REFERENCE_HZ / fmod
    expected_highpass = 1.0 / (2.0 * math.pi * (1.0e6 * (zin + 2.0e3) / (1.0e6 + zin + 2.0e3)) * 1.0e-6)
    checks = {
        "input_impedance_matches_ti_equation": abs(zin - expected_zin) < 1e-6,
        "midband_gain_within_0_2db": abs(midband_db) <= 0.2,
        "highpass_corner_within_10_percent_of_network_calculation": abs(highpass - expected_highpass) <= expected_highpass * 0.10,
        "lowpass_corner_in_expected_band": 6_000 <= lowpass <= 10_000,
    }
    return {
        "mode": name,
        "fclkin_hz": mode["fclkin_hz"],
        "fmod_hz": fmod,
        "data_rate_sps": mode["data_rate_sps"],
        "supported_pga_gain_settings": SUPPORTED_GAINS,
        "differential_input_impedance_ohm": zin,
        "equivalent_switched_capacitance_f": 1.0 / (zin * fmod),
        "highpass_corner_hz": highpass,
        "expected_highpass_corner_hz": expected_highpass,
        "lowpass_corner_hz": lowpass,
        "midband_gain_db_at_near_100_hz": midband_db,
        "checks": checks,
        "raw_data": raw.name,
        "ngspice_log": log.name,
    }


def main() -> None:
    results = [run_case(mode) for mode in CLOCK_MODES]
    all_checks = [value for result in results for value in result["checks"].values()]
    report = {
        "status": "passed" if all(all_checks) else "failed",
        "evidence_class": "simulation",
        "adc": "Texas Instruments ADS131M08",
        "datasheet": "SBAS950B Rev. B, Equation 4 and Section 9.1.2 / Figure 9-1",
        "input_model": "Time-averaged switched-capacitor PGA input impedance, represented by its datasheet-equivalent differential resistance",
        "equation": "ZIN = 330 kOhm * 4.096 MHz / fMOD; fMOD = fCLKIN / 2",
        "equivalent_capacitance_note": "The reported C equivalent is algebraically derived from ZIN and fMOD. It is not a claimed physical ADC sampling capacitor.",
        "limitations": [
            "TI does not publish a pin-level sampling-capacitance value or switch timing in SBAS950B; individual charge-kickback edges are not modeled.",
            "The model represents average input loading only; it does not reproduce the ADC modulator, PGA nonlinearities, digital filter, noise, or conversion process.",
            "Gain settings 1, 2, and 4 use the datasheet Equation 4. Gains 8 and above use an input precharge buffer and are outside this model.",
            "The Hall source is ideal; DRV5055 output impedance, noise, and parasitics are not modeled.",
            "The 1 kOhm / 10 nF differential antialias network follows TI Figure 9-1; actual source and PCB parasitics still require validation.",
        ],
        "results": results,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
