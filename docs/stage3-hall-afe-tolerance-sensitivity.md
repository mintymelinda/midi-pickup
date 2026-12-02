# Stage 3 — Hall AFE component and source-impedance sensitivity

**Status:** 30-case behavioural ngspice sensitivity sweep implemented; exact-head CI is the acceptance gate.  
**Stack:** This increment is based on the nine-channel/AIN10 SPICE work in [PR #114](https://github.com/mintymelinda/midi-pickup/pull/114), itself stacked on the one-channel reference in #113.  
**Authority:** [Stage 3 nine-channel SPICE guide](stage3-nine-channel-spice.md), [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md), and [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md).

## Purpose

The nine-channel nominal-value cell now passes ngspice/analytical comparison at 4.5 V, 5.0 V and 5.5 V. This increment asks how the same independent channel architecture responds when the external passives, Hall source resistance and AIN10 monitor-divider resistors are varied.

Every simulated case is compared with the analytical model using the exact same parameter values. The sweep does not treat the 100 Ω Hall output resistance as a TI guaranteed limit; it remains an explicit assumed reference value with 0/50/100/150/200/300 Ω sensitivity points.

The 30-case sensitivity set is intentionally divided into independent, interpretable groups rather than a single full factorial experiment:

| Group | Cases | Parameter variation |
|---|---:|---|
| Hall passive filter | 16 | All combinations of R1/R2 at ±1% and C1/C2 at ±5%, with 100 Ω source assumption |
| Hall source resistance | 6 | 0, 50, 100, 150, 200 and 300 Ω, nominal R/C |
| AIN10 monitor | 8 | Independent ±1% combinations of divider top, divider bottom and negative return resistors |

The external tolerance/source study uses the nominal 5.0 V reference. The already-validated nine-channel base study independently covers the three 4.5/5.0/5.5 V sensor-supply cases; this increment does not replace that rail validation.

## Assertions

Each of the 30 cases runs the complete nine-channel + AIN10 netlist and checks:
- All nine Hall ADC-positive inputs against the analytical, loaded DC path within 2 µV.
- All Hall output rails and ADS9324 positive-input/common-mode limits.
- All nine negative-input returns.
- AIN10 loaded divider output against the calculation including the ADS9324 1 MΩ input load, within 2 µV.
- AIN10 positive-input range/common-mode and negative return.
- Channel 1 AC magnitude/phase and 8 kHz transient amplitude against the same case's analytical transfer.
- The other eight Hall outputs and AIN10 remain undisturbed by the STRING_1 transient in the ideal schematic netlist.

The acceptance limits remain cross-check tolerances for this behavioural network, not electrical component specifications:
- Operating-point discrepancy: 2 µV.
- AC magnitude discrepancy: 0.02 dB.
- Circular AC phase discrepancy: 0.2°.
- Transient amplitude discrepancy: 2%.
- Unstimulated-channel/monitor ripple: 0.1 µV peak-to-peak.

## Return-path sensitivity

The model reports the positive signal-path Thevenin resistance as:

[
R_{mathrm{positive}}=R_{mathrm{Hall}}+R_1+R_2
]

and compares it with the fixed 1.47 kΩ negative-input return. This is a passive source-balance diagnostic only. It is not a prediction of ADS9324 CMRR or gain error. The 1.47 kΩ value is close to balance only for the declared 100 Ω Hall source assumption (100 + 680 + 680 = 1.46 kΩ). Source-resistance values far from 100 Ω reveal the sensitivity of retaining that fixed return.

The AIN10 report likewise records the divider's loaded positive Thevenin resistance and its mismatch with the negative return across the ±1% resistor corners. These mismatches are reported as review evidence; the sweep does not claim a full differential ADC macromodel.

## Reproducing the run

The CI uses Ubuntu 24.04 and the pinned ngspice 42 package `ngspice=42+ds-3build1`.

```sh
sudo apt-get update
sudo apt-get install --yes ngspice=42+ds-3build1
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_hall_afe_tolerance_spice.py' -v
python signal_processing/hall_afe_tolerance_spice.py --output-dir artifacts/hall-afe-tolerance-spice
```

The evidence artifact includes 30 rendered netlists, simulator logs, AC and transient traces, and `hall-afe-tolerance-spice-report.json` with every case's exact parameter values, analytical comparison, source-return mismatch and acceptance checks.

## Limitations

The DRV5055 and ADS9324 remain bounded behavioural blocks, not vendor silicon macromodels. The shared V5_SENSOR rail is ideal; regulator/source impedance, rail droop, decoupling ESL/ESR and supply-mediated channel coupling are not simulated. Sensor/ADC noise, quantization, ADC conversion framing, physical crosstalk, PCB parasitics, magnetic field maps and bench validation are not claimed. Component tolerances are deterministic design sweeps, not production-lot distributions.

## Next increment

Review the reported return-path mismatch before retaining a fixed 1.47 kΩ negative return. Then add ADS9324 input resistance min/typ/max corners and decide whether the schematic-level return path should be a matched-value or adjustable candidate. No PCB, footprint, placement, routing or fabrication work is in scope.
