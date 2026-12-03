# Stage 2 Plant and Hall Observation — Review Package

**Package:** `stage2-plant-observation-review-package.zip`  
**Model status:** Stage 2 synthetic validation is complete on `main` (merge commit `33e7e58`). The post-merge CI passed; the 211-record provenance register, 193-counter clipping audit and 7/9/2/10 logical channel architecture were verified. The review archive passes ZIP integrity and all 20 manifest checks; extracted tests pass 64 model + 9 temperature cases. This is synthetic/calculated evidence, not bench validation. Physical FEA, bench calibration and field-map replacement remain non-blocking evidence improvements. Stage 3 schematic/SPICE co-validation is active.  
**Hardware status:** Builds on the merged Stage 1 logical interface. No hardware revision is released.

## Recommended reading order

1. **`README-FIRST.md`** — package scope, review order, key findings and known limits.
2. **`docs/stage2-plant-observation-model.md`** — complete model design, datasheet values, assumptions and Stage 2 remaining gates.
3. **`docs/ads9324-low-bandwidth-response.md`** — ADS9324 Figures 6-32/6-33 digitization record, 25.5 kHz / −3 dB anchor, approximate channel envelope, uncertainty and separate 6.2 µs delay.
4. **`docs/stage2-noise-model.md`** — R1/R2 thermal-noise equations and transfers, bounded alias folding, ADS9324 response-envelope and input-resistance sensitivity, six-point Hall-source resistance noise sensitivity, ADC SNR/quantization decomposition and reference/interference gaps.
5. **`docs/drv5055-sensor-response-limits.md`** — TI's 20 kHz typical sensing bandwidth and 10 µs typical propagation delay, their evidence limits, the corrected base-plus-extra-delay model, and why the sensor's one-pole response remains a proxy.
6. **`validation/stage2-plant-observation-study.json`** — A2/A3/A4 comparisons, field-envelope sweep, spatial-kernel sweep, source-impedance sensitivity, ADS9324 response/channel envelope, 64/96/128 kSPS comparisons, source-separated noise budget, effective Hall channel delays, complete synthetic input fixture, effective capture configuration and field-level parameter provenance register.
7. **`hardware/stage1-electrical-interface.json`** — inherited Stage 1 signal/power/channel contract.
8. **`docs/stage1-electrical-interface-contract.md`** and **`hardware/hall-afe-candidate.md`** — electrical baseline and the current candidate.
9. **`docs/dsp-aligned-parts-audit.md`** — why A2/A3/A4 remain open and why 96 kSPS capture is retained as the current candidate.
10. **`source/stage2_model.py`**, **`source/stage2_parameter_provenance.py`**, **`source/magnetic_temperature.py`**, **`source/test_stage2_model.py`**, **`source/test_magnetic_temperature.py`**, **`source/stage2_model_study.py`** and **`source/requirements.txt`** — executable models, tests, report runner and pinned NumPy requirement. The extracted model/test subset runs without source-tree-only imports.
11. **`source-manifest.json`** — SHA-256 digest of every included file except the manifest itself.

## What the model now covers

- Seven independent plucked-string scenarios with pluck position, attack, modal decay, mute and re-articulation.
- A machine-readable full reference-string fixture (per-string frequency/phase, pluck and mute events), resolved 9×7 spatial matrix, capture sample counts, noise settings and RNG seeds.
- Optional damped sympathetic resonator components.
- Nine independent Hall observations with a tunable 9×7 spatial response matrix.
- DRV5055A2/A3/A4 5 V candidate parameters from TI Rev C.
- First-order temperature compensation for DRV5055A sensitivity and separate NdFeB/ferrite magnet field coefficients, with an explicit quiescent-drift corner.
- Per-channel quiescent offset, sensitivity, bandwidth, additional delay and noise stress variation.
- Static and time-varying field bias, sensor field-range/output-rail checks, and the Stage 1 AFE/ADS9324 candidate signal path.
- ADS9324 input-load model with datasheet 0.8–1.2 MΩ resistance corners, 10 pF typical input capacitance, and separate 10/30 ppm/°C thermal-drift projections.
- ADS9324 single-ended ±5 V low-bandwidth SNR scenarios at 85.5 dB minimum and 87 dB typical, including the −0.1 dBFS / 1 kHz test condition and throughput limitation.
- ADS9324 low-bandwidth typical magnitude response digitized from TI Figures 6-32/6-33, with an approximate channel overlay envelope, ±0.5 dB digitization uncertainty, separate 6.2 µs scalar phase delay and explicit maximum-throughput limitation.
- Independent R1/R2 Johnson-noise sources propagated through the loaded passive network and ADS9324 response, with explicit nominal values, temperature, per-source in-band/alias-folded RMS and the 500 kHz response-data ceiling.
- Lower/typical/upper resistor-noise sensitivity estimates using the approximate pointwise ADS9324 channel overlay widened by the estimated ±0.5 dB graph-digitization uncertainty; these are not guaranteed device limits, and sampled captures remain typical-only.
- Separate R1/R2 noise sensitivity at the ADS9324 0.8/1.0/1.2 MΩ input-resistance corners, with other parameters held fixed and input-resistance temperature drift left separate.
- Report-only R1/R2 resistor-noise sensitivity at 0/50/100/150/200/300 Ω Hall-source resistance assumptions, with the 100 Ω nominal retained, no tolerance/distribution inferred and no unsupported Hall-output noise source added.
- DRV5055 10 µs typical base propagation delay applied to all nine channels, plus explicitly assumed 0–2 µs additional channel-delay stress. The report exposes effective per-channel delays.
- ADC SNR-equivalent total noise decomposed from the ideal quantizer's Δ/√12 term so quantization is not counted twice; unsupported reference noise and uncalibrated interference remain explicitly unmodelled.
- A2/A3/A4 field-envelope, spatial-response and source-impedance sweeps.
- A 96-case sensor/magnet temperature sweep using TI's DRV5055A compensation coefficients and typical NdFeB/ferrite field coefficients.

## Key review cautions

The Gaussian spatial model is a proxy, not a magnetostatic field solution. Pluck amplitudes in mT are synthetic inputs, not calibrated displacement-to-field measurements. The 100 Ω Hall output resistance remains an unsupported assumption. Bandwidth/delay/noise channel variation ranges are stress assumptions, not production distributions. The DRV5055 current table/typical graph discrepancy is carried through as an unresolved power-budget conflict. The temperature model uses TI's typical material coefficients as first-order scenarios, not a magnet guarantee or measured thermal calibration.

The package is calculated and synthetic-model evidence only. It contains no measured field map, SPICE vendor macromodel, schematic ERC, PCB, firmware timing result or bench measurement.

## Reproduction

From the repository root:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_stage2_model.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_temperature.py' --verbose
python signal_processing/stage2_model_study.py --report artifacts/stage2-plant-observation-study.json
python signal_processing/build_stage2_review_package.py --output artifacts/stage2-plant-observation-review-package.zip
```

From an extracted review ZIP, install the packaged requirement and run the included tests:

```sh
python -m pip install -r source/requirements.txt
python -m unittest discover --start-directory source --pattern 'test_stage2_model.py' --verbose
python -m unittest discover --start-directory source --pattern 'test_magnetic_temperature.py' --verbose
```


## Parameter provenance audit

The report's `parameter_provenance` table is the authoritative field-level register
for Stage 2 model inputs: 69 dataclass fields, 109 public constants and 33
public function defaults (211 records total). Each record has units, an evidence
class, source and limitation. Report generation fails when a public input or
default is missing from the catalogue, when identifiers are stale or duplicated,
or when a new public default has not been classified.

The source-level boundary review names the deterministic seven-string fixture,
channel variation bounds, zero-reference capture values, ADC/AFE response and
sample-rate grids, pickup field-reference values, bipolar polarity cases, AIN10
channel index, numerical FFT/equality controls, standalone capture seed, noise
integration grid, report precision and thermal reference supply. Function
defaults and report summaries reuse these declarations. Source regression tests
reject inline numeric grids and enforce the exact, reviewed per-function
scalar-literal inventory, including a regression for colliding model-input values.

The report also classifies all Hall-output, signal-ADC and monitor-ADC clipping
counters. The merged baseline has 193 counters: 188 required zero, five
intentional headroom-overdrive counters and zero unexplained counters. The
logical channel architecture is seven strings, nine Hall observations (seven
string positions plus two outer references) and ten active ADC channels
(nine Hall channels plus the AIN10 V5_SENSOR rail monitor).

The current review archive is generated by the pinned synthetic CI workflow.
Its manifest records every packaged file except the manifest itself; package
self-containment, extracted test suites and exact manifest sizes/SHA-256 digests
are validated as part of the review gate. The archive contains synthetic and
calculated evidence only, not measured physical validation.
