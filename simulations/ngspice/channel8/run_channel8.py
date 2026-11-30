#!/usr/bin/env python3
"""Channel-8 analog AC, source-switch transient, and deterministic corner sweep.

The switch/op-amp models are deliberately behavioral, not vendor macromodels.
This deck quantifies the passive network and settling envelope; it does not
claim to reproduce charge injection, leakage, slew, or ADC switched-capacitor
kickback. See README.md for model boundaries.
"""
from __future__ import annotations

import csv
import itertools
import json
import math
import pathlib
import subprocess
import sys

ROOT = pathlib.Path("artifacts/ngspice/channel8")
ROOT.mkdir(parents=True, exist_ok=True)
NGSPICE = ["ngspice", "-b"]


def make_deck(path: pathlib.Path, *, transient: bool, rseries: float = 1000.0,
              cdiff: float = 10e-9, rsource: float = 1000.0,
              ccable: float = 1e-9, ron: float = 5.0) -> pathlib.Path:
    raw = path.with_suffix(".dat")
    log = path.with_suffix(".log")
    if transient:
        sources = """
Vdrive pwm 0 PULSE(2.00 2.00 0 1n 1n 10m 20m)
VwitnessP wsrcp 0 PWL(0 1.70 0.9m 1.70 0.900001m 1.70)
VwitnessN wsrcn 0 PWL(0 1.60 0.9m 1.60 0.900001m 1.60)
Vsel ctrl 0 PULSE(3.3 0 1m 1n 1n 10m 20m)
Vseln ctrln 0 PULSE(0 3.3 1.02m 1n 1n 10m 20m)
"""
        analysis = f"""
.tran 0.2u 8m 0 0.2u
.control
set wr_singlescale
run
wrdata {raw} v(adcp,adcn)
quit
.endc
"""
    else:
        sources = """
Vdrive pwm 0 DC 2.00 AC 1
VwitnessP wsrcp 0 DC 1.70 AC 0.5
VwitnessN wsrcn 0 DC 1.60 AC -0.5
Vsel ctrl 0 DC 3.3
Vseln ctrln 0 DC 0
"""
        analysis = f"""
.ac dec 100 1 100k
.control
set wr_singlescale
run
wrdata {raw} db(v(adcp,adcn))
quit
.endc
"""
    deck = f"""* Channel-8 auxiliary path: behavioral switch/op-amp, passive networks
.param RS={rseries:.12g} CD={cdiff:.12g} RW={rsource:.12g}
.param CC={ccable:.12g} RON={ron:.12g}
Vcm cm 0 DC 1.65
{sources}
* Two-pole PWM reconstruction filter (10k / 10nF per pole)
R201 pwm f1 10k
C201 f1 0 10n
R202 f1 f2 10k
C202 f2 0 10n
* Ideal complementary driver: CAL_N = 2*VCM - CAL_P
EBUF calp0 0 f2 0 1
Bcomp caln0 0 V = 2*v(cm)-v(f2)
R208 calp0 calp RON
R209 caln0 caln RON
* Passive witness module and cable capacitance
RWP wsrcp witp RW
RWN wsrcn witn RW
CWP witp 0 CC
CWN witn 0 CC
* TMUX1136 abstracted as two complementary SPDT switch pairs.
.model SWMUX SW(Ron={ron:.12g} Roff=1G Vt=1.65 Vh=0.05)
SCALP calp muxp ctrl 0 SWMUX
SWITP witp muxp ctrln 0 SWMUX
SCALN caln muxn ctrl 0 SWMUX
SWITN witn muxn ctrln 0 SWMUX
* Symmetric ADS131M08 channel-8 input network
RINP muxp adcp {{RS}}
RINN muxn adcn {{RS}}
RBIASP adcp cm 1Meg
RBIASN adcn cm 1Meg
CESDP witp 0 0.66p
CESDN witn 0 0.66p
CDIFF adcp adcn {{CD}}
RADC adcp adcn 330k
{analysis}
.end
"""
    path.write_text(deck)
    return path


def run(deck: pathlib.Path) -> None:
    log = deck.with_suffix(".log")
    with log.open("w") as output:
        result = subprocess.run(NGSPICE + [str(deck)], stdout=output,
                                stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise RuntimeError(f"ngspice failed for {deck}; see {log}")


def read_wrdata(path: pathlib.Path) -> list[tuple[float, float]]:
    rows = []
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2:
            try:
                rows.append((float(parts[0]), float(parts[1])))
            except ValueError:
                continue
    if len(rows) < 10:
        raise RuntimeError(f"too few numeric samples in {path}")
    return rows


def crossings(rows: list[tuple[float, float]]) -> tuple[float | None, float | None]:
    peak_index = max(range(len(rows)), key=lambda i: rows[i][1])
    peak = rows[peak_index][1]
    threshold = peak - 3.0103

    def interpolate(a: tuple[float, float], b: tuple[float, float]) -> float:
        # Interpolate in log-frequency, which is the natural AC sweep axis.
        fa, va = a
        fb, vb = b
        if va == vb:
            return fb
        fraction = (threshold - va) / (vb - va)
        return math.exp(math.log(fa) + fraction * (math.log(fb) - math.log(fa)))

    low = None
    for i in range(1, peak_index + 1):
        if rows[i - 1][1] < threshold <= rows[i][1]:
            low = interpolate(rows[i - 1], rows[i])
            break
    high = None
    for i in range(peak_index + 1, len(rows)):
        if rows[i - 1][1] >= threshold > rows[i][1]:
            high = interpolate(rows[i - 1], rows[i])
            break
    return low, high


def main() -> int:
    results = {"evidence": "simulation", "model": "behavioral, not vendor macromodel",
               "ac": {}, "corners": [], "transient": {}}
    for mode, controls in (("calibration", {}), ("witness", {})):
        deck = make_deck(ROOT / f"{mode}-ac.cir", transient=False,
                         rsource=1000.0, ccable=1e-9)
        # Select the desired source by swapping the DC switch controls.
        content = deck.read_text()
        if mode == "witness":
            content = content.replace("Vsel ctrl 0 DC 3.3", "Vsel ctrl 0 DC 0")
            content = content.replace("Vseln ctrln 0 DC 0", "Vseln ctrln 0 DC 3.3")
            deck.write_text(content)
        run(deck)
        rows = read_wrdata(deck.with_suffix(".dat"))
        results["ac"][mode] = {
            "low_3db_hz": crossings(rows)[0],
            "high_3db_hz": crossings(rows)[1],
            "samples": len(rows),
            "raw": str(deck.with_suffix(".dat")),
        }

    # Deterministic 3x3x3 corner sweep: ADC series R, differential C, and
    # passive witness-source resistance. Values are explicit +/-5% parts
    # plus 100 ohm / 1k / 10k witness source-impedance cases.
    for rs, cd, rw in itertools.product((950.0, 1000.0, 1050.0),
                                         (9.5e-9, 10e-9, 10.5e-9),
                                         (100.0, 1000.0, 10000.0)):
        tag = f"rs{rs:g}_cd{cd*1e9:g}n_rw{rw:g}"
        deck = make_deck(ROOT / f"corner-{tag}.cir", transient=False,
                         rseries=rs, cdiff=cd, rsource=rw, ccable=2.2e-9)
        # Witness source selected; stress cable capacitance at 2.2 nF.
        content = deck.read_text().replace("Vsel ctrl 0 DC 3.3", "Vsel ctrl 0 DC 0")
        content = content.replace("Vseln ctrln 0 DC 0", "Vseln ctrln 0 DC 3.3")
        deck.write_text(content)
        run(deck)
        rows = read_wrdata(deck.with_suffix(".dat"))
        low, high = crossings(rows)
        results["corners"].append({"r_series_ohm": rs, "c_diff_f": cd,
                                   "witness_source_ohm": rw,
                                   "low_3db_hz": low, "high_3db_hz": high,
                                   "raw": str(deck.with_suffix(".dat"))})

    transient = make_deck(ROOT / "source-switch-transient.cir", transient=True,
                          rsource=10000.0, ccable=2.2e-9, ron=10.0)
    run(transient)
    rows = read_wrdata(transient.with_suffix(".dat"))
    pre = [v for t, v in rows if 0.5e-3 <= t < 0.9e-3]
    final = [v for t, v in rows if 6e-3 <= t <= 8e-3]
    if not pre or not final:
        raise RuntimeError("transient data does not cover pre-switch and final windows")
    target = sum(final) / len(final)
    band = max(0.01 * max(abs(target), 0.1), 1e-3)
    settle = None
    for index, (time, value) in enumerate(rows):
        if time < 1.02e-3:
            continue
        tail = [v for _, v in rows[index:]]
        if tail and all(abs(v - target) <= band for v in tail):
            settle = time - 1.02e-3
            break
    results["transient"] = {
        "pre_switch_mean_v": sum(pre) / len(pre),
        "final_mean_v": target,
        "settling_to_1pct_or_1mV_s": settle,
        "switch_control_nonoverlap_s": 20e-6,
        "stress_case": "10k witness source, 2.2nF cable, 10ohm switch Ron",
        "raw": str(transient.with_suffix(".dat")),
    }
    results["limitations"] = [
        "No vendor OPA2320 or TMUX1136 macromodel is used.",
        "Switch charge injection, leakage, parasitic capacitance and exact BBM timing are not modeled.",
        "ESD devices are represented only by their small-signal capacitance; IEC clamp behavior is not simulated.",
        "ADS131M08 is represented by its documented 330k average differential input impedance and external RC; internal sampling kickback and sinc3 state are not modeled.",
        "The transient source-switch result is an analog-network estimate, not a firmware discard count.",
    ]
    (ROOT / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    with (ROOT / "corner-summary.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(results["corners"][0]))
        writer.writeheader()
        writer.writerows(results["corners"])
    print(json.dumps({"ac": results["ac"], "corner_count": len(results["corners"]),
                      "transient": results["transient"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
