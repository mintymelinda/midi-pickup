# Stage 3 — One-channel Hall AFE SPICE reference cell

**Status:** First behavioural reference-cell validated in exact-head CI on 2026-12-02; ngspice 42 and all operating-point/AC/transient checks passed.  
**Authority:** [Synthetic circuit and oscillator validation roadmap](synthetic-validation-roadmap.md), [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md), and [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md).

## Purpose and boundary

The first Stage 3 increment checks that the existing Hall/AFE/ADC analytical transfer is consistent with an executable SPICE circuit for one repeated sensor channel. It is a schematic-level model only. It does not select a production sensor suffix or ADC, authorize a PCB, or establish real-device performance.

The executable netlist is [hall_afe_one_channel.cir](../hardware/spice/hall_afe_one_channel.cir). The Python runner is [hall_afe_spice.py](../signal_processing/hall_afe_spice.py); it creates three operating-point cases, runs AC and transient analysis, compares the results with [hall_afe_design.py](../signal_processing/hall_afe_design.py), and writes a machine-readable report plus simulator outputs.

## Circuit represented

| Block | SPICE representation | Evidence class / limitation |
|---|---|---|
| DRV5055A2 transfer | B-source: V_H = q·VCC + S·B, clamped to 0.2 V and VCC − 0.2 V | Bounded behavioural transfer using datasheet-derived/typical reference values; not a DRV5055 silicon model |
| Hall bandwidth | First-order 20 kHz RC pole | Approximation of the datasheet typical bandwidth |
| Hall output impedance | 100 Ω series resistor | Explicit, unsupported engineering assumption retained for sensitivity analysis |
| External AFE | 680 Ω / 3.3 nF, followed by 680 Ω / 3.3 nF | Exact two-node linear passive ladder for the declared values |
| ADS9324 input load | 1 MΩ in parallel with 10 pF at the AFE output | Datasheet-derived typical input load used in this candidate |
| ADS9324 low-bandwidth response | First-order 25.5 kHz RC pole, isolated from the external ladder by an ideal behavioural buffer | Approximation of the typical low-bandwidth filter; not an ADC macromodel |
| Single-ended negative input | 1.47 kΩ return to analogue ground; 1 MΩ / 10 pF input load | Candidate source-matching path |

The analytical two-node filter now includes the 10 pF ADS9324 input capacitance in the loaded transfer. The SPICE cell and the analytical transfer therefore use the same external passive network and input load.

The 10 µs typical Hall propagation delay and 6.2 µs typical ADC low-bandwidth phase-delay figure are deliberately not added as extra pure delays in this reference cell. The comparison is for small-signal magnitude/phase and the RC transient response; the datasheet delay metrics may overlap group delay and require separate treatment.

## Synthetic cases and assertions

The runner evaluates three DC corners:

- Nominal: 5.00 V, 0.500 quiescent ratio, 50 mV/mT sensitivity, +8 mT field.
- Negative field headroom: 4.95 V, 0.486 quiescent ratio, 52.5 mV/mT sensitivity, −36 mT field.
- Positive field headroom: 5.05 V, 0.514 quiescent ratio, 52.5 mV/mT sensitivity, +36 mT field.

For each case it checks the behavioural Hall output against the clamped transfer, the loaded AFE output against the analytical DC gain, Hall output rails, ADC ±5 V range and the single-ended common-mode limit.

The nominal case also performs:

- AC sweep: 10 Hz to 100 kHz, logarithmic, 40 points/decade. The measured output magnitude and phase are compared with HallAFEArchitecture.transfer() at the same frequencies.
- Transient: 8 kHz field ripple at 0.001 mT peak. A sine fit over the final four cycles is compared with the analytical transfer magnitude.

The current regression tolerances are:
- Maximum AC magnitude disagreement: 0.02 dB.
- Maximum circular AC phase disagreement: 0.2°.
- Transient output amplitude disagreement: 2%.
- DC operating-point disagreement: 2 µV.

These are software cross-check tolerances for the declared behavioural network. They are not component tolerances, device guarantees, or measured instrument acceptance limits.

## Reproducing the run

The CI runner uses Ubuntu 24.04 and pins the Ubuntu Universe package ngspice=42+ds-3build1. To reproduce the same simulator package locally on Ubuntu 24.04:

```sh
sudo apt-get update
sudo apt-get install --yes ngspice=42+ds-3build1
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_hall_afe_design.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_spice.py' -v
python signal_processing/hall_afe_spice.py --output-dir artifacts/hall-afe-spice-reference
```

The output directory contains each operating-point netlist and ngspice log, the nominal AC and transient data, and hall-afe-spice-reference-report.json. CI publishes the same evidence as the hall-afe-spice-reference-cell artifact.

## Not modelled

This deck does not claim:
- a TI DRV5055 or ADS9324 vendor SPICE macromodel;
- sensor or ADC noise, quantization, references, input clamps, device stability or conversion nonlinearity;
- PCB parasitics, layout coupling, multi-channel mismatch, channel-to-channel crosstalk, startup sequencing or controller timing;
- physical magnet/string field mapping, displacement-to-field calibration, or bench validation.

The ±36 mT field is a guarded synthetic design stress, not a measurement of the intended instrument. The 100 Ω sensor source resistance remains an assumption. The ADC pole is first-order only. Results must be described as behavioural SPICE and analytical cross-validation, not silicon-level or physical validation.

## Next increment

After this reference cell passes exact-head CI, extend the same validated cell to all nine independent Hall observations and the AIN10 sensor-rail monitor. Then add resistor/capacitor tolerance corners and the explicit Hall-source-resistance range. Preserve separate channel identities; do not sum string observations before conversion. PCB and physical implementation remain out of scope.
