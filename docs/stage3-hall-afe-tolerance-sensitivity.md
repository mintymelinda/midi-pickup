# Stage 3 — Hall AFE component and source-impedance sensitivity

**Status: Validated on exact PR head (2026-12-02).** The 30-case sweep passed pinned ngspice 42 CI run `46965886213`; the 121-file evidence archive passes ZIP integrity and contains all rendered netlists, logs, AC/transient traces and the machine-readable report.  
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

The exact-head report records these worst observed values:

| Metric | Result | Acceptance limit |
|---|---:|---:|
| Hall DC discrepancy across nine channels | 0.50 µV | 2 µV |
| AIN10 loaded-divider DC discrepancy | 0.44 µV | 2 µV |
| AC magnitude disagreement | 9.37×10⁻⁶ dB | 0.02 dB |
| AC phase disagreement | 3.42×10⁻⁵° | 0.2° |
| 8 kHz transient amplitude disagreement | 0.0088% | 2% |
| Unstimulated Hall/monitor ripple | 0 Vpp | 0.1 µVpp |

The 16 filter R/C corners give an analytical 8 kHz passband loss of approximately **1.466–1.567 dB** and 48 kHz attenuation of **21.60–22.49 dB**. These are results from the declared first-order Hall/ADC plus passive ladder model, not measured frequency response.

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

and compares it with the fixed 1.47 kΩ negative-input return. The measured exact-head table is:

| Hall source | Positive path | Fixed return | Relative mismatch |
|---:|---:|---:|---:|
| 0 Ω | 1.36 kΩ | 1.47 kΩ | 8.09% |
| 50 Ω | 1.41 kΩ | 1.47 kΩ | 4.26% |
| 100 Ω | 1.46 kΩ | 1.47 kΩ | 0.685% |
| 150 Ω | 1.51 kΩ | 1.47 kΩ | 2.65% |
| 200 Ω | 1.56 kΩ | 1.47 kΩ | 5.77% |
| 300 Ω | 1.66 kΩ | 1.47 kΩ | 11.45% |

This is a passive source-balance diagnostic only. It is not a prediction of ADS9324 CMRR or gain error. The 1.47 kΩ value is close to balance only near the assumed 100 Ω Hall source resistance; at 0 Ω and 300 Ω the mismatch grows to 8.09% and 11.45%. This finding justifies a separate matched/adjustable return comparison, not an automatic part change.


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

Evaluate fixed, matched and adjustable negative-return candidates across the six Hall source-resistance points. Then add ADS9324 input resistance min/typ/max corners (0.8/1.0/1.2 MΩ) at all nine Hall channels and AIN10. No PCB, footprint, placement, routing or fabrication work is in scope.
