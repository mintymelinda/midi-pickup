#!/usr/bin/env python3
"""Bounded parasitic/settling study for the channel-8 calibration/witness mux.

The switch and ESD models use published datasheet parameters where available.
Cable/source values and charge-injection polarity mismatch are explicit
engineering stress scenarios, not measured hardware characteristics.
"""
from __future__ import annotations

import csv
import itertools
import json
import math
import pathlib
import subprocess
from dataclasses import asdict, dataclass

ROOT = pathlib.Path("artifacts/ngspice/channel8")
SWITCH_TIME_S = 1.0e-3
SWITCH_COMPLETE_S = 1.02e-3
FINAL_WINDOW_START_S = 3.5e-3
FINAL_EXPECTED_DIFFERENTIAL_V = 0.100
SETTLING_FRACTION = 0.01
SETTLING_FLOOR_V = 1.0e-3
CHARGE_PULSE_WIDTH_S = 100e-9


@dataclass(frozen=True)
class Scenario:
    witness_source_ohm: float
    cable_capacitance_f: float
    switch_ron_ohm: float
    charge_mode: str


def scenarios() -> list[Scenario]:
    """Return 3 source impedances × 3 cable loads × 2 switch corners × 3 Q cases."""
    return [
        Scenario(rsource, ccable, ron, charge)
        for rsource, ccable, ron, charge in itertools.product(
            (100.0, 1_000.0, 10_000.0),
            (100e-12, 1e-9, 2.2e-9),
            (3.7, 9.8),
            ("none", "common", "differential"),
        )
    ]


def charge_values(mode: str) -> tuple[float, float]:
    # TI specifies -6 pC typical at VD=1 V, RS=0, CL=1 nF, TA=25°C.
    # Opposite-polarity channel mismatch is a sensitivity case, not a datasheet limit.
    if mode == "none":
        return 0.0, 0.0
    if mode == "common":
        return -6e-12, -6e-12
    if mode == "differential":
        return 6e-12, -6e-12
    raise ValueError(f"unknown charge-injection mode: {mode}")


def make_deck(path: pathlib.Path, scenario: Scenario) -> pathlib.Path:
    raw = path.with_suffix(".dat")
    q_p, q_n = charge_values(scenario.charge_mode)
    deck = f"""* Channel-8 parasitic envelope: source switch from calibration to witness
* Evidence class: simulation. This is not a vendor macromodel or measured circuit.
.param RW={scenario.witness_source_ohm:.12g}
.param CCABLE={scenario.cable_capacitance_f:.12g}
.param RON={scenario.switch_ron_ohm:.12g}
.param QP={q_p:.12g} QN={q_n:.12g}
.param TPULSE={CHARGE_PULSE_WIDTH_S:.12g}
Vcm cm 0 DC 1.65
Vdrive pwm 0 DC 2.00
VwitnessP wsrcp 0 DC 1.70
VwitnessN wsrcn 0 DC 1.60
* The existing study's 20 us external non-overlap stimulus is retained.
* It is not the TMUX1136's internal break-before-make specification.
Vsel ctrl 0 PULSE(3.3 0 {SWITCH_TIME_S:.12g} 1n 1n 10m 20m)
Vseln ctrln 0 PULSE(0 3.3 {SWITCH_COMPLETE_S:.12g} 1n 1n 10m 20m)

* Two-pole PWM reconstruction filter and bounded calibration outputs.
R201 pwm f1 10k
C201 f1 0 10n
R202 f1 f2 10k
C202 f2 0 10n
Ebuf calp0 0 f2 0 1
Bcomp caln0 0 V = 2*v(cm)-v(f2)
* 10 kohm output-current limiting is present in the captured design.
R_OPA_P calp0 calp_drv 0.03
R_OPA_N caln0 caln_drv 0.03
R_CAL_LIMIT_P calp_drv calp 10k
R_CAL_LIMIT_N caln_drv caln 10k

* Floating witness coil source resistance and cable loading, at the jack.
RWP wsrcp witp RW
RWN wsrcn witn RW
CWP witp 0 {{CCABLE}}
CWN witn 0 {{CCABLE}}
* ESD341: 0.66 pF typical and 100 nA maximum leakage.
CESDP witp 0 0.66p
CESDN witn 0 0.66p
BESDP witp 0 I = 100n
BESDN witn 0 I = -100n
* Connector-side matched 1 kohm resistors, ahead of the mux.
R_WIT_SER_P witp witp_sw 1k
R_WIT_SER_N witn witn_sw 1k

* TMUX1136 dual SPDT represented by complementary behavioral SPST elements.
* 3.7 ohm typical and 9.8 ohm max at 3.3 V over -40..125 C.
.model SWMUX SW(Ron={{RON}} Roff=1e15 Vt=1.65 Vh=0.05)
SCALP calp muxp ctrl 0 SWMUX
SWITP witp_sw muxp ctrln 0 SWMUX
SCALN caln muxn ctrl 0 SWMUX
SWITN witn_sw muxn ctrln 0 SWMUX
* Datasheet typical capacitances are lumped as a conservative small-signal
* common-node load plus source-to-drain feedthrough placeholders.
C_SW_LOAD_P muxp 0 20p
C_SW_LOAD_N muxn 0 20p
C_SW_FEED_CAL_P calp muxp 6p
C_SW_FEED_WIT_P witp_sw muxp 6p
C_SW_FEED_CAL_N caln muxn 6p
C_SW_FEED_WIT_N witn_sw muxn 6p
* Off leakage (0.5 nA max at 125 C) and on leakage (2 nA max at 125 C).
B_OFF_CAL_P calp muxp I = {{if(V(ctrl)<1.65, 0.5n, 0)}}
B_OFF_WIT_P witp_sw muxp I = {{if(V(ctrln)<1.65, 0.5n, 0)}}
B_OFF_CAL_N caln muxn I = {{if(V(ctrl)<1.65, 0.5n, 0)}}
B_OFF_WIT_N witn_sw muxn I = {{if(V(ctrln)<1.65, 0.5n, 0)}}
B_ON_P muxp 0 I = {{if(V(ctrl)>1.65, 2n, if(V(ctrln)>1.65, 2n, 0))}}
B_ON_N muxn 0 I = {{if(V(ctrl)>1.65, 2n, if(V(ctrln)>1.65, 2n, 0))}}

* Symmetric ADC-side 1 kohm / 1 kohm / 10 nF network and 330 kohm input load.
RINP muxp adcp 1k
RINN muxn adcn 1k
RBIASP adcp cm 1Meg
RBIASN adcn cm 1Meg
CDIFF adcp adcn 10n
RADC adcp adcn 330k
* Charge-injection sensitivity pulses at the two mux drains.
IQP muxp 0 PULSE(0 {{QP/TPULSE}} {SWITCH_TIME_S:.12g} 5n 5n 90n 20m)
IQN muxn 0 PULSE(0 {{QN/TPULSE}} {SWITCH_TIME_S:.12g} 5n 5n 90n 20m)

.tran 20n 4m 0 20n
.control
set wr_singlescale
run
wrdata {raw.as_posix()} v(adcp,adcn)
quit
.endc
.end
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(deck, encoding="utf-8")
    return path


def read_transient(path: pathlib.Path) -> list[tuple[float, float]]:
    rows: list[tuple[float, float]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) < 2:
            continue
        try:
            rows.append((float(fields[0]), float(fields[1])))
        except ValueError:
            continue
    if len(rows) < 100:
        raise RuntimeError(f"too few transient samples in {path}: {len(rows)}")
    if not all(math.isfinite(t) and math.isfinite(v) for t, v in rows):
        raise RuntimeError(f"non-finite transient samples in {path}")
    return rows


def summarize(rows: list[tuple[float, float]]) -> dict:
    final = [v for t, v in rows if t >= FINAL_WINDOW_START_S]
    pre = [v for t, v in rows if 0.5e-3 <= t < 0.9e-3]
    if not final or not pre:
        raise RuntimeError("transient output does not cover the pre-switch/final windows")
    final_mean = sum(final) / len(final)
    pre_mean = sum(pre) / len(pre)
    tolerance = max(abs(final_mean) * SETTLING_FRACTION, SETTLING_FLOOR_V)
    post = [(t, v) for t, v in rows if t >= SWITCH_COMPLETE_S]
    last_outside = max(
        (i for i, (_, value) in enumerate(post)
         if abs(value - final_mean) > tolerance),
        default=-1,
    )
    settle_s = None if last_outside == len(post) - 1 else (
        0.0 if last_outside == -1 else post[last_outside + 1][0] - SWITCH_COMPLETE_S
    )
    peak_error = max(abs(value - final_mean) for t, value in rows if t >= 0.98e-3)
    return {
        "pre_switch_differential_v": pre_mean,
        "final_differential_v": final_mean,
        "steady_state_error_mv_vs_100mV": (final_mean - FINAL_EXPECTED_DIFFERENTIAL_V) * 1e3,
        "settling_tolerance_v": tolerance,
        "settling_after_control_nonoverlap_ms": (
            settle_s * 1e3 if settle_s is not None else None
        ),
        "peak_post_switch_deviation_v": peak_error,
        "samples": len(rows),
    }


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    results = []
    for index, scenario in enumerate(scenarios()):
        tag = (
            f"r{scenario.witness_source_ohm:g}_c{scenario.cable_capacitance_f*1e9:g}n"
            f"_ron{scenario.switch_ron_ohm:g}_{scenario.charge_mode}"
        )
        deck = make_deck(ROOT / f"parasitic-{tag}.cir", scenario)
        log = deck.with_suffix(".log")
        with log.open("w", encoding="utf-8") as output:
            completed = subprocess.run(
                ["ngspice", "-b", str(deck)],
                stdout=output,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
        if completed.returncode != 0:
            raise RuntimeError(f"ngspice failed for {deck}; see {log}")
        raw = deck.with_suffix(".dat")
        metrics = summarize(read_transient(raw))
        results.append({
            "case": index + 1,
            **asdict(scenario),
            "charge_injection_p_c": charge_values(scenario.charge_mode)[0] * 1e12,
            "charge_injection_n_c": charge_values(scenario.charge_mode)[1] * 1e12,
            **metrics,
            "deck": str(deck),
            "raw": str(raw),
            "log": str(log),
        })

    settling = [
        row["settling_after_control_nonoverlap_ms"]
        for row in results
        if row["settling_after_control_nonoverlap_ms"] is not None
    ]
    summary = {
        "status": "completed",
        "evidence_class": "simulation",
        "scenario_count": len(results),
        "sample_rate_note": (
            "Transient model only; it does not include ADS131M08 sinc3 state, "
            "DRDY phase, SPI scheduling, or firmware frame-discard logic."
        ),
        "model_parameters": {
            "TMUX1136": {
                "datasheet": "SCDS402B Rev. B, 2024-02",
                "ron_ohm": {
                    "typical_25c": 3.7,
                    "maximum_minus40_to_125c": 9.8,
                },
                "off_leakage_nA_max_minus40_to_125c": 0.5,
                "on_leakage_nA_max_minus40_to_125c": 2.0,
                "source_off_capacitance_pF_typical": 6.0,
                "on_capacitance_pF_typical": 20.0,
                "charge_injection_pC_typical_at_25c_vd1v": -6.0,
                "charge_injection_note": (
                    "Typical only, not a guaranteed max; differential polarity "
                    "mismatch is an explicit sensitivity scenario."
                ),
                "bbm_ns_typical_25c": 9.0,
                "bbm_note": (
                    "The simulation retains a 20 us external control non-overlap; "
                    "it does not substitute that interval for the device BBM spec."
                ),
            },
            "ESD341": {
                "datasheet": "SLVSGV3A Rev. A",
                "io_capacitance_pF_typical": 0.66,
                "io_leakage_nA_max": 100.0,
                "leakage_note": (
                    "Applied as opposite-polarity worst-case current sources on "
                    "the two witness leads; actual leakage at the operating voltage "
                    "is not modeled as a voltage-dependent diode curve."
                ),
            },
            "OPA2320": {
                "datasheet": "SBOS513F Rev. F",
                "slew_rate_v_per_us_typical": 10.0,
                "output_model": (
                    "Ideal complementary behavioral source with 0.03 ohm series "
                    "proxy and the captured 10 kohm current-limiting resistors; "
                    "no vendor macromodel, offset/noise, or output-current model."
                ),
            },
            "assumed_scenarios": {
                "witness_source_resistance_ohm": [100, 1000, 10000],
                "cable_capacitance_per_lead_f": [1e-10, 1e-9, 2.2e-9],
                "charge_injection_modes": ["none", "common", "differential"],
                "external_control_nonoverlap_us": 20.0,
            },
            "switch_capacitance_model": (
                "20 pF typical on-capacitance is represented as a common-node "
                "shunt load; 6 pF typical off-capacitance is represented as "
                "source-to-drain feedthrough on each source branch. This is a "
                "lumped sensitivity model, not an extracted switch equivalent."
            ),
            "leakage_corner_note": (
                "Maximum leakage values are combined with the hot-corner Ron "
                "for a deterministic stress envelope; this is not a statistical "
                "yield estimate or proof that all maxima co-occur."
            ),
        },
        "settling_summary": {
            "minimum_ms": min(settling) if settling else None,
            "maximum_ms": max(settling) if settling else None,
            "cases_without_settle_in_recorded_window": sum(
                row["settling_after_control_nonoverlap_ms"] is None
                for row in results
            ),
            "maximum_absolute_steady_state_error_mv": max(
                abs(row["steady_state_error_mv_vs_100mV"]) for row in results
            ),
            "maximum_peak_post_switch_deviation_v": max(
                row["peak_post_switch_deviation_v"] for row in results
            ),
        },
        "interpretation": [
            "The 100 ohm, 1 kohm, and 10 kohm witness source resistances and 100 pF, 1 nF, and 2.2 nF cable loads are explicit scenarios, not measured coil/cable properties.",
            "The 20 pF/6 pF switch capacitances are typical datasheet values represented by a lumped approximation; their exact internal topology and voltage dependence are not modeled.",
            "The 100 nA ESD leakage case is a conservative current-source stress, not a voltage-dependent ESD341 model.",
            "The +/-6 pC charge injection is a typical datasheet value at the stated test condition, not a guaranteed limit. Opposite-polarity mismatch is a sensitivity case only.",
            "The ideal complementary amplifier model does not establish OPA2320 settling, stability, noise, or output drive.",
            "The simulation's 20 us non-overlap is a controller stimulus inherited from the prior study, not the TMUX1136 internal BBM interval.",
            "The result is analog-network settling only. Do not convert it into an ADC frame-discard count without the ADS131M08 filter/DRDY timing contract and bench measurement.",
            "No IEC 61000-4-2 ESD clamp transient or sustained-overvoltage protection is modeled.",
        ],
        "cases": results,
    }
    report_path = ROOT / "parasitic-summary.json"
    report_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with (ROOT / "parasitic-corners.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps({
        "status": summary["status"],
        "scenario_count": summary["scenario_count"],
        "settling_summary": summary["settling_summary"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
