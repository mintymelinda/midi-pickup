# Stage 3 — One-channel Hall AFE SPICE reference cell

**Status: Validated on exact PR head (2026-12-02).** ngspice 42 run `46979725450` passed the one-channel differential-pin regression as part of the complete workflow. The 13-file evidence archive is ZIP-clean and all four report checks are true.  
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
| ADS9324 input pins | Separate AINP and AINM paths, each with its own 1 MΩ / 10 pF load; 1.47 kΩ negative return | Pin-level resistive/capacitive approximation; the internal clamp/PGA and open-wire behaviour is not represented |
| Single-ended negative input | 1.47 kΩ return to analogue ground; 1 MΩ / 10 pF input load | Candidate source-matching path |

The analytical two-node filter includes the ADS9324 10 pF typical input capacitance. The SPICE cell and analytical passive transfer use the same external passive network and separate AINP/AINM loads. The SPICE deck stops at the differential pin voltage; the converter's internal low-bandwidth magnitude response is applied separately by the runner from the shared Stage 2 digitization.

The Stage 2 model contains the manually digitized TI typical ±5 V magnitude curve (20 frequency points, estimated ±0.5 dB digitization uncertainty, and the specified 25.5 kHz / −3 dB anchor). It applies the 6.2 µs typical phase-delay value separately as a scalar bulk delay. TI does not publish a frequency-resolved phase/group-delay curve, so the model does not infer one. The one-channel SPICE AC phase comparison is limited to the Hall and external passive AFE between the sensor stimulus and AINP-AINM pins. The digitized ADC magnitude and scalar delay are applied in an offline block operation for the transient comparison. The 10 µs typical Hall propagation delay remains outside this reference cell.

## Synthetic cases and assertions

The runner evaluates three DC corners:

- Nominal: 5.00 V, 0.500 quiescent ratio, 50 mV/mT sensitivity, +8 mT field.
- Negative field headroom: 4.95 V, 0.486 quiescent ratio, 52.5 mV/mT sensitivity, −36 mT field.
- Positive field headroom: 5.05 V, 0.514 quiescent ratio, 52.5 mV/mT sensitivity, +36 mT field.

For each case it checks the behavioural Hall output against the clamped transfer, the loaded AFE output against the analytical DC gain, Hall output rails, ADC ±5 V range and the single-ended common-mode limit.

The nominal case also performs:

- AC sweep: 10 Hz to 100 kHz, logarithmic, 40 points/decade. The measured AINP-AINM magnitude and phase are compared with `HallAFEArchitecture.passive_transfer()`; this checks only the Hall/external passive network at the ADC pins. No frequency-resolved internal ADC phase comparison is claimed.
- Transient: 8 kHz field ripple at 0.001 mT peak. The raw differential pin trace is resampled to a uniform grid, passed through the shared Stage 2 digitized magnitude-only ADC block, then shifted by the separate 6.2 µs scalar delay. A sine fit over the final four cycles is compared with the composite `HallAFEArchitecture.transfer()` magnitude.

The current regression tolerances are:
- Maximum AC magnitude disagreement: 0.02 dB.
- Maximum circular AC phase disagreement: 0.2°.
- Transient output amplitude disagreement: 2%.
- DC operating-point disagreement: 2 µV.

Exact-head run `46979725450` measured maximum passive-pin AC disagreement of **6.06×10⁻⁸ dB** and **3.24×10⁻⁷°**. After shared TI magnitude-only postprocessing and the separate 6.2 µs scalar delay, the 8 kHz composite transient amplitude error was **0.1179%**. These are software cross-checks of the declared behavioural model, not device guarantees or physical acceptance limits.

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

The ±36 mT field is a guarded synthetic design stress, not a measurement of the intended instrument. The 100 Ω sensor source resistance remains an assumption. The ADS9324 magnitude is a typical plot digitization, not a min/max specification; the 6.2 µs scalar delay is not a frequency-dependent phase model. The offline block is not a causal streaming filter or a vendor ADC macromodel. Results are behavioural SPICE plus offline analytical ADC postprocessing, not silicon-level or physical validation.

## Next increment

The one-channel differential pin reference is validated; the nine-channel/AIN10 extension, component/load sweeps, ADC input-resistance temperature study, ADC calibration/temperature matrix, and Hall rail/passive-RC temperature study are separate CI gates. Temperature/load interaction is now covered by the merged Stage 3 reports. TI describes the ADS9324 input path as a clamp and 1 MΩ resistive path into the PGA, with a typical 10 pF input capacitance; the published input model does not justify inventing a switched-capacitor sampling network or sample-clock-dependent kickback. The next Stage 3 increment evaluates the documented single-ended open-wire-safe mode and RPD loading trade-off; see [the open-wire study](stage3-ads9324-open-wire.md). Preserve separate channel identities; do not sum string observations before conversion. PCB and physical implementation remain out of scope.
