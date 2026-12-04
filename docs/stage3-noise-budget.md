# Stage 3 — Nine-channel Hall AFE and ADS9324 noise budget

**Status:** Merged in PR #128; exact-head run #493 passed all 62 steps, post-merge main validation pending; no sensor suffix, passive value, ADC configuration or numeric system-noise threshold selected.  
**Stack:** Fifteenth Stage 3 increment, stacked on PR #127 (stage3/ads9324-channel-mismatch-crosstalk).  
**Authority:** TI [DRV5055 Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), TI [ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), [Stage 2 noise model](../signal_processing/stage2_model.py), and [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Why this increment exists

The Stage 2 model already estimates DRV5055 input-referred noise, R1/R2 Johnson noise, ADS9324 SNR-equivalent noise and ideal quantization. The earlier passive-resistor model explicitly omitted the AINM return resistor. This increment adds that resistor as an independent thermal-noise source and brings the existing terms together across all nine channels and the candidate A2/A3/A4 sensitivity choices.

The return-path source is modeled as a series Johnson source feeding the ADS9324 input resistance in parallel with its 10 pF typical input capacitance, followed by the same ADC magnitude-response sensitivity. This is a bounded analytical network, not a vendor silicon macromodel or a replacement for later SPICE cross-validation.

## Model and reported matrix

The study evaluates 4,374 combinations:

- Nine channel identities, each assigned one deterministic R1/R2/C1/C2 tolerance pattern.
- Three DRV5055 sensitivity baselines: A2 (50 mV/mT), A3 (25 mV/mT), A4 (12.5 mV/mT).
- Three Hall noise-density stress multipliers: 0.8, 1.0 and 1.2. These are assumptions, not production limits.
- Three passive-resistor temperatures: −40°C, 25°C and 125°C.
- Three ADS9324 input-resistance corners: 0.8, 1.0 and 1.2 MΩ.
- Three AINM return-resistor values around 1.47 kΩ using an assumed ±1% tolerance.
- Two ADS9324 SNR references: 85.5 dB minimum and 87 dB typical.
- Three ADS9324 magnitude-response sensitivity curves: lower, typical and upper.

The model separately reports:
1. DRV5055 input-referred Hall noise, shaped by the 20 kHz typical first-order Hall pole, loaded two-pole passive network and ADS9324 magnitude response.
2. R1 and R2 Johnson noise, propagated through the loaded two-pole network, with in-band and alias-folded terms.
3. AINM return-resistor Johnson noise, propagated through its own R_IN || C_IN loading and ADC response, also with in-band and alias-folded terms.
4. ADS9324 SNR-equivalent residual noise, after removing the ideal quantization contribution in quadrature.
5. Ideal 16-bit quantization noise, Δ/√12.
6. Combined independent-source RMS noise in ADC volts and field-equivalent millitesla, with a 6.6× RMS comparison value.

Independent noise sources and aliased bands are combined in power. The 500 kHz upper bound is the edge of the digitized TI typical ADS9324 response data; the model does not extrapolate beyond it.

## Findings and interpretation

The output is a comparative noise budget, not a pass/fail noise requirement. Lower Hall sensitivity increases the field-equivalent contribution of ADC and passive-resistor noise, while the Hall sensor's input-referred noise density is common to the three sensitivity baselines. This makes the A2/A3/A4 comparison meaningful without declaring a winner.

For the typical ADC response and 87 dB SNR reference, the median combined input-referred noise across each 729-case variant subset is **0.01589 mT RMS for A2**, **0.01678 mT RMS for A3**, and **0.01997 mT RMS for A4**. The corresponding maxima are 0.01913, 0.01988 and 0.02263 mT RMS. The median Hall contribution is 0.01558 mT RMS. Median output-referred contributions are 149.8 µV for the ADS9324 SNR-equivalent residual, 44.0 µV for ideal quantization, 0.685 µV for R1/R2 Johnson noise, and 0.893 µV for the AINM return resistor. The Hall noise dominates this modeled budget; ADC SNR is the next-largest contribution, while the passive resistor terms are much smaller. The AINM return resistor is included for completeness rather than because it dominates.

The ADS9324 SNR reference is the single-ended low-bandwidth ±5 V table point at a −0.1 dBFS, 1 kHz input and maximum throughput (1 MSPS): 85.5 dB minimum / 87 dB typical. It is carried as a scalar Gaussian-equivalent reference at the 96 kSPS candidate cadence, not as a measured or guaranteed 96 kSPS noise result. The measured SNR is an aggregate converter-noise reference; no separate reference-noise term is added on top of it.

No numeric system noise-floor threshold is defined. The minimum string field at the sensor and the static-magnet/dynamic-string field split remain unresolved, so an absolute SNR acceptance criterion would be invented at this stage. These modeled values are not measured pickup noise and do not establish note-detection sensitivity.

## Reproduction

    python signal_processing/stage3_noise_budget_study.py --report artifacts/stage3-noise-budget/noise-budget-report.json
    python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_noise_budget_study.py' --verbose

The CI artifact contains the full 4,374-case machine-readable report, all source contributions, response-sensitivity envelopes and explicit limitations.

## Exact-head validation

Exact-head PR run [#493](https://github.com/mintymelinda/midi-pickup/actions/runs/47379054268) passed all 62 workflow steps. The full 4,374-case report passed assertions and the `stage3-noise-budget` artifact was uploaded (archive SHA-256 `edb034b44eb87736395e43330c2d1b1e50923f36c1abec574a702cf060141a02`). The report JSON SHA-256 is `14afd7eda92f5117d27ec1313e1e5ac76fb78a6d059fdcd1bb694b366f6c4307`. The PR is merged to main, but post-merge main validation has not yet been verified.

## Limitations

- DRV5055's 130 nT/√Hz is a typical 5 V input-referred RMS noise density. TI does not specify a guaranteed min/max density or its supply/temperature dependence; the 0.8/1.0/1.2 multipliers are stress assumptions.
- The 20 kHz Hall bandwidth is represented by a first-order pole; no vendor noise spectrum is available.
- ADS9324 SNR is specified at maximum throughput. Its use at 96 kSPS is sensitivity-only; the device's actual 96 kSPS noise spectrum is not known from this table.
- The ADS9324 lower/upper response curves are plot-digitization envelopes, not guaranteed channel limits. Noise above 500 kHz is excluded.
- The 100 Ω Hall source impedance is an assumption and is treated as a noiseless active source; no source-noise spectrum is invented.
- R1/R2 and AINM return resistor excess noise, voltage coefficient and production distributions are not modeled.
- The AINM return network is a first-order R_IN || C_IN Thevenin approximation. Shared supply/ground impedance, reference-specific noise spectrum, ambient interference, PCB coupling and magnetic cross-string noise are not independently modeled.
- The SNR-to-residual-noise split subtracts ideal quantization in quadrature because TI does not publish a component-level noise decomposition. This is an approximation.
- No numeric noise acceptance threshold is set until minimum string signal and field geometry have traceable bounds.

## Next Stage 3 work

Close startup/settling, power sequencing, reset and fault-state behavior; then reconcile CONVST/DRDY timing, conversion validity, serial readout and per-channel sample alignment. Keep the static-magnet/dynamic-string field split open. Stage 3 exit remains blocked until all declared corners pass, unexplained clipping/instability is zero, and model limitations are documented.
