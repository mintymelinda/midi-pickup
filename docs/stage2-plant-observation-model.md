# Stage 2 — Synthetic Plant and Hall Observation Model

**Status:** Stage 2 synthetic model baseline implemented; the consolidated synthetic exit gate remains open pending the source-level input-boundary PR and exact-head mainline verification. Physical FEA, bench measurements and instrument calibration are explicitly non-blocking evidence improvements.  
**Authority:** [Synthetic circuit and oscillator validation roadmap](synthetic-validation-roadmap.md), [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md), and [machine-readable Stage 1 interface](../hardware/schematics/stage1-electrical-interface.json).  
**Model implementation:** [`stage2_model.py`](../signal_processing/stage2_model.py).  
**Reproducible study:** [`stage2_model_study.py`](../signal_processing/stage2_model_study.py).  
**Scope:** Deterministic seven-string excitation, spatial Hall observation, sensor/channel variation, and candidate Stage 1 AFE/ADC sampling models.  
**Excluded:** magnetostatic FEA, physical string/magnet measurements, component/vendor macromodels, PCB/CAD, firmware and bench validation.

## 1. What this stage adds

The previous plant model already generated seven ideal harmonic oscillators and mixed them into nine observations with a fixed nearest-neighbour leakage factor. Stage 2 replaces that single coupling matrix as the only spatial model with a configurable observation map, and adds string excitation and device/channel behaviour that can be varied independently.

Implemented capabilities:

- Seven independent string scenarios with pluck events, pluck-position-dependent modal amplitudes, attack, modal decay, mute and re-articulation.
- Optional damped sympathetic resonances driven by one or more other strings.
- Nine sensor positions using the 10.2 mm concept pitch, with a tunable spatial response matrix.
- A Gaussian spatial-response proxy for controlled sensitivity studies, plus a direct 9×7 matrix input for future measured or FEA-derived maps.
- DRV5055A2, A3 and A4 5 V parameter sets using TI Rev C values.
- Reproducible per-channel quiescent-offset, sensitivity, bandwidth, delay and noise stress variation, with TI's 10 µs typical DRV5055 propagation delay applied as a common base before extra delay stress.
- DRV5055 supply-ratiometry scaling across 4.5–5.5 V, with TI SRE min/max and QRE typical-only stress kept distinct; channel field headroom is recalculated from the scaled output and sensitivity.
- Static magnetic bias and time-varying common or sensor-specific ambient field.
- Sensor field-linearity and output-rail clipping diagnostics.
- The Stage 1 680 Ω / 680 Ω, 3.3 nF / 3.3 nF passive path, ADS9324 typical low-bandwidth magnitude response digitized from Figures 6-32/6-33, separate scalar 6.2 µs phase delay and 16-bit ±5 V quantizer.
- Independent sensor-noise and ADC-noise controls with deterministic seeds.
- ADS9324 single-ended, low-bandwidth, ±5 V SNR minimum/typical scenarios (85.5/87 dB), with the total SNR-equivalent noise decomposed from the explicit ideal quantizer term to avoid double-counting.
- Separate R1/R2 Johnson–Nyquist noise sources, each propagated through the loaded passive network and digitized ADS9324 response; sampled captures return the two noise arrays independently with bounded alias folding through 500 kHz.
- Lower/typical/upper resistor-noise report sensitivity estimates using the ADS9324 pointwise channel-overlay envelope widened by the estimated ±0.5 dB digitization uncertainty; nominal captures remain typical-only.
- ADS9324 0.8/1.0/1.2 MΩ input-resistance sensitivity in the resistor-noise budget, with 10 pF typical input capacitance and 25 °C reference held fixed.
- Report-only Hall-source resistance sensitivity at 0/50/100/150/200/300 Ω propagated through separate R1/R2 and combined in-band, alias-folded and sampled-total noise; the values are analysis points, not device limits.
- A repeatable A2/A3/A4 comparison and explicit field-envelope, spatial-kernel and source-impedance sweeps.

The Stage 2 capture returns intermediate arrays, not just ADC codes: string motion, spatial matrix, magnetic field at each sensor, Hall output, filtered sensor output, AFE output, ten assigned ADC values, quantized codes and all clipping/range masks.

## 2. String excitation model

A pluck event is parameterized by:

| Parameter | Meaning | Evidence class |
|---|---|---|
| Onset time | When the pluck begins in the capture | Scenario input |
| Amplitude (mT) | Magnetic-field modulation used as the string-motion truth input | Uncalibrated scenario assumption |
| Pluck position | Fraction of string length measured from one end | Scenario input |
| Attack time | Exponential onset envelope time constant | Scenario assumption |
| Decay time | Fundamental/modal decay time constant | Scenario assumption |
| High-harmonic damping | Additional decay applied with harmonic order | Scenario assumption |

For a point-plucked ideal flexible string, the displacement-mode coefficient is proportional to:

[
a_n(x) propto rac{sin(npi x/L)}{n^2}
]

The model normalizes this shape to the fundamental coefficient. This naturally creates harmonic nodes at pluck positions where particular modes have zero amplitude. The string phase is continuous across the capture; bends and vibrato are integrated into phase rather than applied as a separate phase offset.

Attack uses (1-e^{-t/	au_a}), decay uses an exponential envelope, and higher modes receive additional damping. Multiple pluck events can be summed on one string to model re-articulation. A mute event adds a separate fast exponential damping envelope.

The sympathetic-response option is a damped second-order resonator driven by one or more source-string signals. It is an explicit experiment for cross-string sympathetic energy, not a coupled mechanical string/soundboard solution.

**Known omissions:** string stiffness and inharmonicity, bridge/nut losses, dispersion, body/soundboard coupling, pick compliance, string tension variation, fret contact, and measured attack/decay distributions.

## 2.1 Machine-readable reference fixture and capture configuration

The generated report carries the actual seven-string fixture under
`reference_string_fixture.strings`. Each entry is serialized from the live
`StringScenario` dataclass, including frequency, phase, frequency ramp,
vibrato, harmonic count, every pluck parameter and every mute event. The report
also contains the resolved default nine-sensor/seven-string positions and the
effective 9×7 spatial matrix used by the default Gaussian proxy. This prevents
the review report from reducing the input definition to peak amplitude alone.

The nominal fixture frequencies are 61.735, 82.407, 110.0, 146.832, 195.998,
246.942 and 329.628 Hz. Per-string pluck position, amplitude, onset, attack and
decay are recorded from the scenario objects. The first string has the 220 ms
mute event with a 10 ms damping time. All other strings have no mute event in
the reference chord. The fixture is a deterministic test input, not a measured
instrument or a probability distribution.

The top-level `capture_configuration` section records sample rates and counts,
capture durations, random-noise seed, channel-variation seed, supply, field bias,
ambient field, noise enablement and the default `Stage2AnalogPath` values.
Supply/monitor sweeps and the synthetic 0/10 mT ratiometric calibration have
separate records because they use shorter captures and distinct noise settings.
The calibration records its 512-sample capture, 256-sample settled slice and
nine explicit channel-variation corners. It disables sensor, resistor and ADC
noise and supplies those nine variations directly, so neither RNG seed is
consumed by the calibration fixture. Supply/monitor sweeps disable noise but
still generate their channel-variation corners from the recorded variation
seed. The bipolar field-headroom fixture supplies an explicit worst-case
variation array and consumes neither seed. The amplitude sweep disables noise
but retains the channel-variation seed. The other capture groups record the
seeds they actually use. The reference oscillator fixture itself is deterministic
and does not consume an RNG. The nominal captures pass the exact spatial and
analog-path instances whose parameters are serialized in the report.

The metadata is generated from the scenario dataclasses and active study
constants, not a separately maintained prose copy. In addition to recording
seeds, the report serializes the **resolved nine-channel variation values** for
each DRV5055 variant and passes those same immutable values into the nominal and
seeded A2 captures. It also records the effective thermal scenario, the ADS9324
SNR value supplied to the noise model, the complete nominal analog-path
parameters, the actual ADC-input-resistance corners and their path parameters,
the explicit headroom corner variations, and all nine calibration variations.
This avoids relying on a reader to reconstruct hidden defaults or reproduce
random-number streams just to see the exact values used by the reported case.

The reference run explicitly has no sympathetic resonator enabled. The
temperature scenario is independently serialized; the temperature stress
sweep remains a calculation over independent sensor/magnet temperatures rather
than a temperature-chamber capture.

Regression tests and CI sanity checks assert the seven-string fixture, event
parameters, matrix shape and effective capture configuration contract.

## 3. Nine-sensor spatial observation model

The default conceptual positions are:

- Nine Hall observations at (x = 0, 10.2, ldots, 81.6) mm.
- Seven string centres aligned with observation positions 1–7 (the seven inner positions).
- The two outside observations remain separate reference channels.
- Each sensor's sensitivity axis is represented by an independent cosine factor.

The default response proxy is:

[
M_{ij} =
rac{
expleft(-rac{(x_i-s_j)^2}{2sigma^2}ight)
}{
max_i expleft(-rac{(x_i-s_j)^2}{2sigma^2}ight)
}
]

where (x_i) is a sensor position, (s_j) is a string position, and (sigma) is an explicit lateral-response-width assumption. The default sweep point is (sigma=0.45) times the 10.2 mm pitch. The study reports 0.25, 0.35, 0.45, 0.55 and 0.75 pitch fractions so the effect of stronger/weaker overlap is visible.

This is a controllable spatial-crosstalk proxy, **not** a magnetic-field map. It does not solve the field from a magnetized string, permanent magnet, sensor die orientation, steel permeability or air gap. Outer reference sensors can receive some string-related field in the proxy; they must not be treated as perfectly isolated ambient-only channels.

The API accepts a custom finite 9×7 matrix. That is the intended replacement point for measured calibration data or a field-solver export. A future map should retain sign, orientation, channel normalization, bias field and variation with string displacement—not only one scalar nearest-neighbour coupling coefficient.

TI's [Linear Hall-Effect Sensor Array Design (SLYA051B)](https://www.ti.com/lit/an/slya051b/slya051b.pdf) demonstrates why array response depends on magnet dimensions, overlap, alignment and spacing. Its illustrative magnet/array geometry is not the MIDI pickup geometry and is not transferred into this model.

## 4. DRV5055A2/A3/A4 variant data

The active model uses TI DRV5055 Rev C, SBAS640C, revised June 2026. Values below are for 5 V and 25 °C unless noted.

| Variant | Typical sensitivity | Sensitivity min–max | Minimum linear field range | Typical output noise |
|---|---:|---:|---:|---:|
| A2 | 50 mV/mT | 47.5–52.5 mV/mT | ±42 mT | 6 mVpp |
| A3 | 25 mV/mT | 23.8–26.2 mV/mT | ±85 mT | 3 mVpp |
| A4 | 12.5 mV/mT | 11.9–13.2 mV/mT | ±169 mT | 1.5 mVpp |

Common modeled datasheet values:

- Ratiometric output with approximately (V_{CC}/2) quiescent level.
- 2.43–2.57 V quiescent output at 5 V and 25 °C.
- 20 kHz typical sensing bandwidth.
- 10 µs typical propagation-delay metric from a change in magnetic field to a change in OUT.
- 130 nT/√Hz typical input-referred RMS noise density at 5 V.
- 0.12 mTpp typical input-referred integrated noise using TI's (B_{ND}	imes6.6	imessqrt{20	ext{ kHz}}) expression.
- Linear output range of 0.2 V to (V_{CC}-0.2) V.
- Recommended 5 V supply operating range 4.5–5.5 V.
- ±1 mA output continuous-current range.
- A versions compensate magnet temperature drift; the Z versions do not.

The A2/A3/A4 sensitivity and field ranges are datasheet values, not choices made by the model. A2 retains more voltage sensitivity; A3 provides substantially more field range for the current unverified ±36 mT envelope; A4 is a high-field fallback with lower voltage sensitivity. **No suffix is selected by Stage 2.**

### Supply ratiometry and field headroom

TI DRV5055 Rev C specifies a recommended 5 V supply range of 4.5–5.5 V and explains in Section 6.3.4 that both sensitivity and quiescent output voltage scale with supply. The model uses the 5 V, 25 °C datasheet variant values as the reference and applies the published ratiometry definitions:

- Sensitivity: S(VCC) = S(5 V) × (VCC / 5 V) × (1 − SRE).
- Quiescent output: VQ(VCC) = VQ(5 V) × (VCC / 5 V) × (1 − QRE).

- **SRE:** ±2.5% min/max at 25 °C, applied as a sensitivity corner relative to the 5 V reference.
- **QRE:** ±0.2% typical only. The model uses −0.2/0/+0.2% as sensitivity stress points, not a guaranteed min/max envelope.
- The 5 V reference case has SRE=0 and QRE=0 by definition. The report therefore contains 9 combinations at 4.5 V, one reference case at 5.0 V and 9 combinations at 5.5 V: 19 cases total.
- The sensor output interval is modelled as 0.2 V to VCC−0.2 V. For every channel, positive and negative field headroom is derived from its scaled quiescent voltage and sensitivity, then capped at the published 5 V variant linear-field-range value. The resulting non-5 V headroom is a calculated projection; TI does not separately publish those derived field limits as variant-specific BL limits at each supply.
- Sensor output-rail clipping and ADS9324 ±5 V ADC clipping are counted separately. The ADC can become the limiting stage at high sensor supply even when the Hall output itself remains within its supply-dependent output interval.

The sweep uses the reference 8 mT static bias plus 0.1 mT common ambient field and deterministic reference-string excitation. It reports the applied SRE/QRE, relative quiescent/sensitivity scale, actual min/max output and field headroom, and separate Hall/ADC clipping counts. A companion four-capture field stress uses ±42 mT with the adverse quiescent and sensitivity corners at both 4.5 V and 5.5 V. It records the cases where the Hall output interval clips while the ADS9324 remains in range, and the +42 mT / 5.5 V case where both the Hall output and the fixed ±5 V ADC input clip. The ±0.2% QRE points are typical-only stress cases; no correlation between the SRE, QRE, 5 V sensitivity extrema and other per-channel corners is inferred.

At the 42 mT bipolar stress, the report records the following deterministic outcomes (nine channels × 4,800 samples = 43,200 decisions per capture):

| Supply | Field bias | Hall output rail clips | ADC clips | Result |
|---:|---:|---:|---:|---|
| 4.5 V | −42 mT | 43,200 / 43,200 | 0 / 43,200 | Hall output low-rail limited; ADC remains in range |
| 4.5 V | +42 mT | 43,200 / 43,200 | 0 / 43,200 | Hall output high-rail limited; ADC remains in range |
| 5.5 V | −42 mT | 34,811 / 43,200 | 0 / 43,200 | Hall output low-rail limited; ADC remains in range |
| 5.5 V | +42 mT | 40,205 / 43,200 | 43,200 / 43,200 | Hall output clips and the ADC input exceeds its ±5 V range |

The 5.5 V, +42 mT case reaches the 5.3 V DRV5055 output ceiling, which is above the ADS9324's +5 V single-ended input limit. This is exactly why the model counts the two clipping stages independently. These are deterministic stress outcomes under the deliberately combined SRE/QRE/sensitivity/quiescent corners, not a claim about a physical unit's statistical failure rate.
Source: [TI DRV5055 Rev C datasheet, SBAS640C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), Sections 5.6 and 6.3.4, Equations 3 and 4 (June 2026).
### Sensor-rail monitor observability

The Stage 1 contract assigns AIN10 to `V5_SENSOR` through a nominal 10 kΩ / 10 kΩ divider. The Stage 2 capture now exercises this actual channel through the ADS9324 input-resistance load and 16-bit quantizer, rather than treating the monitor as only a signal name.

The loaded divider is:

- `R_B_loaded = 10 kΩ || R_IN`
- `V_AIN10 = V5_SENSOR × R_B_loaded / (10 kΩ + R_B_loaded)`

The sweep uses the ADS9324 0.8/1.0/1.2 MΩ input-resistance corners at 4.5/5.0/5.5 V sensor supply, for nine report cases. The input capacitance is not a DC load, so the 10 pF term does not alter the divider's DC ratio. The 16-bit ±5 V quantizer does apply; reconstructed monitor voltage must be within half an LSB (76.3 µV) of the ideal loaded-divider voltage, with no monitor-channel ADC clipping.

| ADS9324 input resistance | Loaded lower resistor | Loaded ratio | AIN10 at 4.5 V | AIN10 at 5.0 V | AIN10 at 5.5 V |
|---:|---:|---:|---:|---:|---:|
| 0.8 MΩ | 9.8765 kΩ | 0.496894410 | 2.236025 V | 2.484472 V | 2.732919 V |
| 1.0 MΩ | 9.9010 kΩ | 0.497512438 | 2.238806 V | 2.487562 V | 2.736318 V |
| 1.2 MΩ | 9.9174 kΩ | 0.497925311 | 2.240664 V | 2.489627 V | 2.738589 V |

The monitor remains an ADC observation of the sensor rail, not a precision reference. The synthetic baseline does not yet include divider-resistor tolerance, monitor calibration error, or an independent sensor-rail noise spectrum. Those are explicit limitations, not reasons to omit a deterministic nominal/corner check.
### ADS9324 differential input source-impedance matching

The ADS9324 digitizes `AINnP − AINnM`. TI's SBASB22 Rev December 2025 shows a 1 MΩ input path on each pin and recommends matching the external source impedance on AINnP with an equivalent resistance on AINnM to cancel offset contribution from external resistance (Section 7.3.1, Figure 7-1; Section 7.3.3, Figure 7-3).

The Stage 1 Hall channel currently has a nominal positive-leg DC Thevenin resistance of `100 Ω + 680 Ω + 680 Ω = 1.46 kΩ` and a negative-leg return resistor of `1.47 kΩ`. The nominal difference is −10 Ω (P minus M), or −0.6803% relative to the M leg. Exact nominal balance occurs at a Hall source resistance of 110 Ω. Since 100 Ω is an unsupported Hall source-resistance assumption, this small nominal mismatch alone is not evidence that the physical channels will be matched.

The generated report sweeps Hall source resistance at 0/50/100/150/200/300 Ω, independently combining R1, R2 and R_MATCH at 0.99×/1.00×/1.01×. This produces 162 corner cases (27 per source-resistance analysis point).

| Hall source resistance analysis point | Nominal P source | M return | P−M nominal | P−M tolerance corners |
|---:|---:|---:|---:|---:|
| 0 Ω | 1.36 kΩ | 1.47 kΩ | −110 Ω | −138.3 to −81.7 Ω |
| 50 Ω | 1.41 kΩ | 1.47 kΩ | −60 Ω | −88.3 to −31.7 Ω |
| 100 Ω | 1.46 kΩ | 1.47 kΩ | −10 Ω | −38.3 to +18.3 Ω |
| 150 Ω | 1.51 kΩ | 1.47 kΩ | +40 Ω | +11.7 to +68.3 Ω |
| 200 Ω | 1.56 kΩ | 1.47 kΩ | +90 Ω | +61.7 to +118.3 Ω |
| 300 Ω | 1.66 kΩ | 1.47 kΩ | +190 Ω | +161.7 to +218.3 Ω |

The report separately checks the AIN10 monitor pair: its 10 kΩ / 10 kΩ positive divider has a 5.00 kΩ nominal external Thevenin resistance, compared with the 4.99 kΩ negative return (nominal difference +10 Ω). Its 10 kΩ, 10 kΩ and 4.99 kΩ values are independently swept at ±1%, giving 27 tolerance cases and a P−M range of −89.9 to +109.9 Ω.

| AIN10 tolerance corner result | Value |
|---|---:|
| Cases | 27 |
| Minimum P−M mismatch | −89.9 Ω |
| Maximum P−M mismatch | +109.9 Ω |
| Nominal mismatch | +10 Ω |
| Nominal mismatch relative to M leg | +0.2004% |

These are **external DC Thevenin-resistance comparisons**. At DC, the P-leg shunt capacitors are open, so the Hall P source is Rsource+R1+R2. The 1% resistor tolerance is the current Stage 1 design assumption, not a claim about a selected part or production lot. The ADS9324 internal input network is not reinterpreted as an external M-leg resistor; its 1 MΩ input and 10 pF positive-path loading remain represented in the existing signal-path model.

This sweep does not model ADS9324 PGA bias current, offset versus source impedance, internal clamp impedance, frequency-dependent common-mode conversion or broadband P/M source-impedance matching. It therefore quantifies how close the external DC resistances are, but it does not convert that mismatch into an invented millivolt offset or CMRR figure. Those require a sourced device model or measured data.

Source: [TI ADS9324 datasheet SBASB22 (December 2025)](https://www.ti.com/lit/ds/symlink/ads9324.pdf), Section 7.3.1 and Section 7.3.3, Figures 7-1 and 7-3.
### AIN10-based ratiometric field compensation

The supply-ratiometry model above makes the Hall output and sensitivity scale with `V5_SENSOR`; the AIN10 section makes that supply measurable. This increment tests the missing link: whether the *quantized* AIN10 value can be used to compensate per-channel field estimates.

A per-channel reference calibration is made at 5.0 V using two synthetic field-equivalent captures (0 mT and 10 mT). The wider separation reduces the influence of 16-bit quantization on the calibrated slope. For each channel, the ADC-reconstructed output difference divided by 10 mT defines its calibrated sensitivity and the zero-field capture defines its offset. This calibration is an analysis fixture only; it does not prescribe how a finished pickup obtains known 0 mT and 10 mT reference fields.

The live rail estimate is the reconstructed AIN10 voltage divided by the loaded divider ratio:

- `V5_SENSOR_est = V_AIN10_reconstructed / divider_ratio_loaded`
- `B_est = (V_HALL_reconstructed − V0_at_5V × (V5_SENSOR_est / 5V)) / (S_at_5V × (V5_SENSOR_est / 5V))`

The report compares three estimates: (1) uncorrected field using the 5 V per-channel calibration without rail scaling, (2) monitor-corrected field using the quantized AIN10-derived supply, and (3) an oracle-corrected reference using the exact simulated supply. The oracle separates residual SRE/QRE and channel calibration effects from AIN10 quantization error; it is not an implementable estimator input.

The generated report's 57 deterministic cases produce these measured model results:

| Metric | Result |
|---|---:|
| Maximum absolute uncorrected field error | 6.25032 mT |
| Maximum absolute AIN10-corrected field error | 0.305887 mT |
| Maximum absolute oracle-corrected field error | 0.304447 mT |
| Maximum absolute AIN10-derived supply error | 0.149536 mV |
| Maximum corrected error at the 5 V reference | 0.003701 mT |
| Minimum per-case error-reduction factor across 54 off-nominal cases | 18.37× |

Every off-nominal case improves when using the quantized monitor; the oracle result is slightly better because it avoids AIN10 quantization. These are deterministic, noiseless synthetic corner results for an 8 mT static field with simulated 0 mT / 10 mT per-channel calibration at 5 V. They demonstrate that the monitor channel can support a useful correction in this model, not that the physical pickup has this absolute field accuracy.

Coverage combines 4.5/5.0/5.5 V sensor supply, 0.8/1.0/1.2 MΩ ADS9324 input resistance, the SRE ±2.5% datasheet min/max and QRE ±0.2% typical-only stress. The 5 V reference uses SRE=QRE=0. This produces 57 cases (27 at 4.5 V, 3 at 5.0 V and 27 at 5.5 V), each estimating all nine Hall observations at a constant 8 mT field-equivalent input.

Limitations are explicit: the divider ratio is treated as calibrated for each modeled ADC input-resistance corner; resistor tolerance and production calibration errors are not included. QRE remains typical-only. The constant-field study isolates supply correction from pluck transients and sensor/AFE settling; it does not prove streaming estimator latency or physical magnetic calibration.


The synthetic field-envelope corner table checks both the datasheet linear-field limit and the modelled output-rail interval (0.2 V to 4.8 V) independently. Under the current independent worst-case sensitivity/quiescent combination, A2 passes ±36 mT with 6 mT field margin and 0.54–4.46 V output corners; it reaches zero linear-field margin at ±42 mT while remaining inside the output interval. A3 passes its ±85 mT linear-field endpoint with a narrow 0.203–4.797 V output envelope. A4's ±169 mT linear-field endpoint is flagged as a slight output-envelope excursion (0.1992–4.8008 V) when independent sensitivity and quiescent extremes are combined. That 0.8 mV excursion is a conservative model corner, not evidence that all datasheet extrema co-occur or a revised TI limit; it is retained as a diagnostic instead of silently declaring the whole endpoint usable.

At ±36 mT, linear-range margin is 6 mT for A2, 49 mT for A3 and 133 mT for A4. This is only a margin against the current assumed envelope; it does not establish the actual field at any sensor.

### Noise and conversion scale

The ADS9324 candidate's 16-bit ±5 V input has an ideal 152.6 µV code width. The corresponding field-per-code at nominal sensitivity is about:

- A2: 3.05 µT/code.
- A3: 6.10 µT/code.
- A4: 12.21 µT/code.

TI's 130 nT/√Hz Hall noise density implies about 18.4 µT RMS when integrated over the datasheet's 20 kHz equivalent noise bandwidth, independent of suffix when referred to magnetic field. Lower-sensitivity variants have proportionally lower output-voltage noise but larger field-per-ADC-code.

The ADS9324 SBASB22 Section 5.5 AC-performance table for **single-ended, low-bandwidth, ±5 V** operation specifies **85.5 dB minimum and 87 dB typical SNR** for a 1 kHz, −0.1 dBFS input. The general electrical-characteristics table conditions state that minimum/maximum values apply over −40 °C to +125 °C, typical values at 25 °C, and maximum throughput applies unless otherwise noted (the device maximum is 1 MSPS per channel). Converting the −0.1 dBFS test sine to an RMS reference gives approximately **185.5 µV RMS** for the 85.5 dB minimum-SNR case and **156.1 µV RMS** for the 87 dB typical case.

The sampled capture accepts an explicit `adc_snr_db` value and defaults to 87 dB typical; the two datasheet cases are reported separately. The measured SNR is treated as total converter noise. The approximate ideal quantizer contribution (Δ/√12) is removed in quadrature before injecting the residual Gaussian term, because the explicit 16-bit quantizer runs later in the capture. This is an engineering decomposition; TI does not publish a component-level SNR split. The 96 kSPS use remains a sensitivity reference, not a characterized device operating point. The sensor noise generator likewise uses a one-pole spectrum normalized to TI's integrated-noise expression and does not claim to reproduce the physical DRV5055 noise spectral shape. See [the Stage 2 noise model](stage2-noise-model.md).

## 5. Per-channel variation model

Each of nine channels can vary independently:

| Quantity | Stress range | Provenance |
|---|---:|---|
| Quiescent fraction | 2.43–2.57 V at 5 V (0.486–0.514) | TI min/max at 25 °C |
| Sensitivity | Variant-specific datasheet min/max | TI min/max at 5 V, 25 °C |
| Bandwidth scale | 0.90–1.10 of the 20 kHz typical bandwidth input | Assumed stress range; no TI min/max bandwidth or response curve |
| Extra channel delay | 0–2 µs beyond the 10 µs typical base delay | Assumed channel-spread stress; not a TI tolerance |
| Noise-density scale | 0.80–1.20 | Assumed stress range |

The generated variation set is deterministic for a given seed. The 10 µs TI typical propagation delay is added to each channel's separately generated 0–2 µs extra-delay stress; the stress range is not a TI device limit. Uniform sampling inside a min/max interval is a **corner-stress generator**, not a statistical manufacturing distribution, yield forecast or claim that the parameters are uniformly distributed. See [the DRV5055 sensor-response limits note](drv5055-sensor-response-limits.md).

## 6. Magnet and sensor temperature response

The Stage 2 model now treats the sensor temperature and permanent-magnet temperature as separate inputs. This avoids incorrectly assuming that the Hall die and magnet are always at the same temperature.

TI DRV5055 Rev C gives the following values:

| Parameter | Value | Provenance |
|---|---:|---|
| DRV5055A sensitivity temperature compensation | 0.04–0.20 %/°C; 0.12 %/°C typical | Datasheet min/typ/max |
| DRV5055Z sensitivity temperature compensation | 0 %/°C | Datasheet |
| NdFeB residual-induction temperature coefficient | −0.12 %/°C typical | TI application guidance |
| Ferrite residual-induction temperature coefficient | −0.20 %/°C typical | TI application guidance |
| Quiescent voltage temperature drift | ±1% × VCC over −40 to 125 °C versus 25 °C | Datasheet typical |
| DRV5055 operating temperature | −40 to 125 °C | Recommended operating conditions |

TI explains that the A variants raise their sensitivity with temperature to compensate for magnets weakening as temperature increases. Their sensitivity at 125 °C is typically 12% higher than at 25 °C. This compensation is designed to directly compensate average NdFeB magnet drift and partially compensate ferrite. Z variants do not apply this magnet compensation.

The model uses two independent first-order factors around 25 °C:

` + "```text
sensor_factor = 1 + sensor_STC_percent_per_C * (sensor_temp_C - 25) / 100
magnet_factor = 1 + magnet_field_TC_percent_per_C * (magnet_temp_C - 25) / 100
combined_field_to_output = sensor_factor * magnet_factor
```" + `

The default A-variant stress uses 0.12 %/°C sensor compensation and −0.12 %/°C NdFeB field drift. At 125 °C for both sensor and magnet, the linear factors are 1.12 and 0.88, giving a combined factor of 0.9856. This is a first-order approximation, not a guaranteed residual-error specification. Ferrite uses −0.20 %/°C, so the default A-variant compensation only partially offsets its typical field drift.

Quiescent drift is kept separate from the magnetic gain factors. The datasheet gives a ±1% × VCC drift over the full operating temperature range; the scenario accepts an explicit offset corner inside that envelope rather than inventing a linear slope that TI does not specify.

The Stage 2 report now includes a 96-case thermal sweep: two magnet materials, three A-variant sensor-compensation coefficients (minimum/typical/maximum), and four independent sensor and magnet temperatures (−40, 25, 85 and 125 °C).

**Important boundaries:** TI's magnet-material coefficients are typical application guidance, not guaranteed properties of the actual magnet. Magnet grade, geometry, thermal gradients, field operating point, ageing and hysteresis are not known. The capture's linear-field mask still uses the datasheet minimum sensing range specified at 25 °C; it is not a temperature-derated limit. The model does not infer the pickup's magnetic bias or calibrate string displacement to field. Those remain Stage 2 exit requirements.


## 7. Stage 1 signal path in sampled time

The Stage 2 capture runs at 96 kSPS by default and retains the Stage 1 candidate path. Its nominal synthetic magnetic bias is now 8 mT, chosen as a working reference from published field measurements above commercial guitar pickups; the range and provenance are detailed in Section 8:

The ADS9324 load values come from [TI ADS9324 datasheet SBASB22, Section 5.5](https://www.ti.com/lit/ds/symlink/ads9324.pdf): input resistance is 0.8 MΩ minimum, 1 MΩ typical and 1.2 MΩ maximum; input capacitance is 10 pF typical; input-impedance thermal drift is 10 ppm/°C typical and 30 ppm/°C maximum. The input-resistance extrema are used as 25 °C corner inputs; thermal drift is projected separately so the broad resistance corners are not double-counted with the temperature coefficient.

1. Nine DC-coupled DRV5055 Hall outputs at the selected 5 V supply.
2. Per-channel first-order 20 kHz typical-bandwidth sensor proxy, followed by TI's 10 µs typical propagation delay plus a separately assumed 0–2 µs channel-delay spread. The 20 kHz value is a bandwidth parameter; the one-pole transfer shape is not validated by a TI frequency-response curve.
3. Two-node passive RC ladder: 680 Ω, 680 Ω, 3.3 nF and 3.3 nF. The 100 Ω Hall source resistance remains an unsupported assumption.
4. ADS9324 input loading represented by the datasheet 0.8–1.2 MΩ resistance range (1.0 MΩ typical) and 10 pF typical AINP capacitance; the 10–30 ppm/°C input-resistance drift is projected separately. The low-bandwidth ADC magnitude response is digitized from TI Figures 6-32/6-33, with a separate 6.2 µs typical phase delay.
5. ADS9324 85.5 dB minimum / 87 dB typical total SNR-equivalent noise at its published single-ended test conditions; the approximate quantizer contribution is separated from the residual Gaussian term before the explicit 16-bit ±5 V quantization. The model's 96 kSPS use is not a datasheet-characterized throughput point.
6. AIN10 sensor-supply monitor through the 10 kΩ / 10 kΩ divider loaded by the same temperature-adjusted ADS9324 input resistance used by the signal channels.

The passive ladder is converted to a discrete biquad using the bilinear transform. The final RC node includes the ADS9324's typical 10 pF input capacitance in parallel with its input resistance. The study reports 0.8 MΩ, 1.0 MΩ and 1.2 MΩ input-resistance cases, and separately projects the datasheet's 10 ppm/°C typical / 30 ppm/°C maximum impedance drift from the 25 °C reference at −40 °C and 125 °C. The 0.8–1.2 MΩ resistance corners are not multiplied by the full thermal-drift extrema because doing so could double-count the resistance specification. This is still a lumped shunt-load approximation, not a component-level SPICE simulation. The DRV5055 sensing response remains a first-order approximation. The ADS9324 low-bandwidth magnitude is a manually digitized typical curve with ±0.5 dB estimated plot-reading uncertainty; its scalar phase delay is applied separately and its offline FFT implementation is not a causal streaming filter. See [the ADS9324 response digitization record](ads9324-low-bandwidth-response.md).

The 10 assigned ADC conversion values (nine sensors plus monitor) are returned by the Stage 2 capture. The ADS9324's 16-channel mode and 24-bit serial packets are defined in Stage 1; this Stage 2 model does not simulate serializer framing or controller DMA timing.

### DRV5055 response and timing limits

The capture now applies TI's 10 µs typical propagation delay from a change in magnetic field to a change in OUT as a common base delay to all nine channels. The deterministic per-channel stress adds another 0–2 µs. Effective total delays are exposed in `Stage2CaptureResult.sensor_total_delay_s` and in the report. The extra range is an engineering stress input, not a TI tolerance.

TI's DRV5055 Rev C Section 5.5 gives 20 kHz typical sensing bandwidth and 10 µs typical propagation delay; no min/max limits for either are specified. The Section 5.7 figures do not contain an internal magnitude/phase frequency-response curve. Therefore, the existing first-order sensor low-pass remains a proxy with its bandwidth parameter set to the 20 kHz typical value, not a validated vendor transfer function. The one-pole shape, its phase response and ±10% channel bandwidth scaling remain assumptions until actual response data or measurements are available. Details are in [the DRV5055 sensor-response limits note](drv5055-sensor-response-limits.md).

### Passive resistor noise and component accounting

The current 680 Ω / 680 Ω Stage 1 passive ladder includes independent Johnson–Nyquist noise sources for R1 and R2. Each source uses the one-sided PSD (4k_BTR), the explicit default 25 °C resistor temperature, and its own source-to-ADC-input transfer through the loaded RC network and digitized ADS9324 response. The sampled PSD includes independent alias folds from analog frequencies above the 96 kSPS Nyquist frequency through the 500 kHz response-data limit. The report keeps in-band and aliased RMS components separate. Reusing the typical maximum-throughput ADC curve at 96 kSPS is a sensitivity assumption, and analog noise above 500 kHz remains excluded. The assumed 100 Ω Hall source impedance is still unsupported and is not assigned a separate thermal-noise contribution.

At the default 25 °C / 96 kSPS point, the typical baseband-only model is 0.46969 µV RMS (R1), 0.48517 µV RMS (R2) and 0.67528 µV RMS combined. Bounded alias folds add 0.06563 µV RMS, 0.09745 µV RMS and 0.11748 µV RMS respectively, for sampled totals of 0.47425 µV RMS (R1), 0.49486 µV RMS (R2) and 0.68542 µV RMS combined per channel. These are calculated results, not measured noise.

The report calculates a response-sensitivity envelope from the ADS9324 Figure 6-33 pointwise channel overlay, widened by the estimated ±0.5 dB manual digitization uncertainty. Combined sampled-total resistor-noise estimates are 0.63541 µV RMS (lower), 0.68542 µV RMS (typical) and 0.73841 µV RMS (upper). These are graph-read sensitivity calculations, not TI guaranteed min/max limits or confidence bounds. The nominal capture remains typical-only.

The ADC input-resistance sensitivity separately evaluates the ADS9324 0.8 MΩ minimum, 1.0 MΩ typical and 1.2 MΩ maximum at 25 °C with the typical response curve. Combined sampled-total resistor noise is 0.68523 / 0.68542 / 0.68555 µV RMS respectively. The 0.00032 µV span (about 0.047% of typical) is a calculated corner effect for the current nominal AFE, not a total noise range. The 10–30 ppm/°C input-resistance drift remains a separate projection and is not crossed with the min/max resistance values. The 500 kHz response limit leaves higher-frequency aliasing open.

The Hall-source resistance sweep now propagates the existing 0/50/100/150/200/300 Ω analysis points through the R1/R2 resistor-noise paths. Combined sampled-total resistor noise is 0.69874 / 0.69200 / 0.68542 / 0.67903 / 0.67280 / 0.66087 µV RMS respectively. The span is 0.03788 µV RMS (5.53% of the 100 Ω nominal result) for this network and these selected analysis points. This is not a sourced output-resistance range, tolerance or production distribution; the 100 Ω nominal remains unsupported. The sensitivity is report-only, keeps the ADC response and all other network assumptions fixed, and adds no independent Hall-output thermal-noise source. The 500 kHz response limit remains open.

The ADS9324 reference-noise recommendation is documented, but the datasheet does not provide a reference-noise density or integrated value suitable for a separate stochastic source; none is invented. External interference remains unmodelled until a calibrated spectrum exists. Full equations, assumptions and limitations are in [the Stage 2 noise model](stage2-noise-model.md).

### ADS9324 low-bandwidth response detail

The ADC's former one-pole approximation is no longer used in the capture model. The typical ±5 V magnitude response is manually digitized from TI SBASB22 Figures 6-32 and 6-33, with log-frequency interpolation, a published 25.5 kHz / −3 dB anchor, and an approximate 16-channel overlay envelope. TI's 6.2 µs typical phase delay is represented separately as a scalar bulk delay; no frequency-dependent phase curve is inferred.

The model applies the magnitude response as an offline zero-phase FFT block operation with edge padding, then applies the scalar delay. This supports deterministic synthetic captures but is not a causal filter, a streaming implementation, or an ADS9324 characterization at 64/96/128 kSPS. The source points, channel-envelope estimate, interpolation, uncertainty and limitations are recorded in [the response digitization note](ads9324-low-bandwidth-response.md) and included in the Stage 2 review ZIP.

## 8. Stage 2 baselines and non-blocking evidence improvements

### Reference-based magnetic operating point

K&J Magnetics reports measuring approximately 60–100 gauss above the strings of an existing commercial guitar pickup and no more than approximately 150 gauss across the pickups measured in that instrument. These convert to 6–10 mT and 15 mT respectively. This is a useful empirical scale reference, not a measurement of this project’s magnet or Hall-sensor location. See [K&J Magnetics, Neodymium Electric Guitar Pickups](https://www.kjmagnetics.com/blog/neodymium-guitar-pickups) (updated 2024-12-31).

The model now uses:

| Model input | Value | Meaning |
|---|---:|---|
| Nominal static field bias | 8 mT | Midpoint of the published 6–10 mT string-height reference |
| Working reference range | 6–10 mT | Empirical scale range from the cited commercial pickup |
| Higher reference stress | 15 mT | Highest value reported in that small instrument sample |
| Conservative Hall headroom stress | ±36 mT | Existing design stress point, intentionally separate from the measured reference |

The 8 mT bias is applied to the generated A2/A3/A4 Stage 2 captures. This is a provisional working assumption for synthetic analysis, not a selected magnet specification or a product measurement. It keeps the sensor transfer model away from an unrealistic zero-bias-only baseline while preserving the ±36 mT worst-case headroom check.

### String-field excitation

The reference chord supplies per-string field-equivalent modal peak inputs of 0.42, 0.38, 0.35, 0.33, 0.30, 0.28 and 0.25 mT. The model reports these values and includes 0.5×, 1× and 2× stress scales. They are inputs to a magnetic observation model; they are not a calibration from millimetres of string displacement, pick force or playing style. No displacement conversion is required to test the electrical and numerical behavior of the declared synthetic plant.

### Assumptions that are accepted for the synthetic gate

- Hall source resistance: 100 Ω nominal engineering assumption with a 0/50/100/150/200/300 Ω transfer/noise sensitivity sweep. It is not a DRV5055 output-resistance specification.
- Spatial response: Gaussian kernel with adjustable sigma from 0.25 to 0.75 string pitch and default 0.45; the direct 9×7 matrix remains replaceable. This provides a bounded crosstalk proxy, not a magnetostatic field solution.
- Per-channel variation: TI min/max offset and sensitivity plus explicit 0.90–1.10× bandwidth, 0–2 µs additional delay and 0.80–1.20× noise stress. These are reproducible stress bounds, not production distributions.
- DRV5055 internal response: one-pole proxy using TI's 20 kHz typical sensing-bandwidth value, with the 10 µs typical propagation delay applied separately. TI publishes no complete magnitude/phase response curve or min/max bandwidth/delay limits.
- String excitation: deterministic pluck-position/modal amplitude, attack, decay, mute, re-articulation and sympathetic-resonance scenarios. They are synthetic behavior fixtures, not measured instrument statistics.
- ADC reference and converter noise: the ADS9324 measured SNR-equivalent noise is used as an aggregate converter-noise reference under its published test conditions. No second internal-reference noise source is added, which would risk double-counting noise already present in SNR. External interference remains a separate field/ambient scenario, not an invented stochastic spectrum.

### Non-blocking physical evidence path

These items improve the physical fidelity of the model, but they do not block Stage 2 synthetic completion:

- Magnetostatic FEA or measurement of the final 9×7 field/sensitivity map after magnet, string, sensor orientation and air gap are defined.
- Measurement or vendor confirmation of DRV5055 output impedance and internal frequency response.
- Calibration of field-equivalent string excitation against actual string displacement and playing dynamics.
- Production-lot measurement of sensor bandwidth/noise variation and real-instrument attack, mute, re-articulation and sympathetic-response distributions.
- TI clarification of the DRV5055 operating-current table versus typical-characteristics graph before physical regulator selection.

The report keeps every assumption visible, and future measured/FEA data can replace the corresponding parameter or response matrix without changing the capture interface. The synthetic exit is based on reproducible nominal and stress-case behavior—not on pretending these physical unknowns are already known.

## 9. Reproduction and review

Run the Stage 2 tests and generate the deterministic report:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_stage2_model.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_temperature.py' --verbose
python signal_processing/stage2_model_study.py --report artifacts/stage2-plant-observation-study.json
python signal_processing/build_stage2_review_package.py --output artifacts/stage2-plant-observation-review-package.zip
```

The CI job builds a single Stage 2 review ZIP. Its `README-FIRST.md` includes the review order, the assumptions register and the SHA-256 source manifest.

**Non-blocking physical-evidence follow-up:** an actual sensor/string magnetic-response map, sourced or measured Hall output impedance, displacement-to-field calibration, and measured channel/temperature distributions would improve physical fidelity. These are tracked as non-blocking evidence improvements and do not hold the synthetic Stage 2 exit criteria open. Their absence remains an explicit limitation; passing Stage 2 will not claim bench validation.


## 13. Field-level parameter provenance register

The generated report includes a machine-readable parameter_provenance
catalogue of every input field on the model's public dataclasses and every
public uppercase constant defined by stage2_model.py and
magnetic_temperature.py. The catalogue records the runtime value, units,
evidence class (datasheet-derived, calculated or assumed), source and
limitation. Dataclass records also carry the effective reference-fixture or
capture values where relevant, including all A2/A3/A4 channel variation arrays.

The inventory is introspection-backed rather than a free-standing hand-written
checklist: adding a public dataclass field or uppercase model constant without
a corresponding metadata record fails report generation. New dataclasses also
fail closed unless explicitly catalogued or documented as derived outputs.
Stage2CaptureResult and TemperatureResponse are listed as excluded derived
outputs, and the optional sympathetic-resonance schema is present but marked
inactive in the current reference fixture.

This register makes input provenance auditable; it does not turn assumed
parameters into measured values, provide component qualification, or prove
physical pickup performance.


## 14. Capture clipping disposition

The Stage 2 report includes a clipping disposition audit built from every
reported Hall-output, signal ADC and sensor-rail monitor ADC clipping counter.
Report generation fails if a counter appears in an unclassified capture path,
if a required clipping counter is missing, or if any zero-clipping capture
group develops clipping.

The nominal A2/A3/A4 captures, 19 supply-ratiometry cases, nine AIN10 monitor
cases, three string-amplitude cases, 57 ratiometric compensation cases and six
0/10 mT calibration captures are required to remain unclipped. The four ±42 mT
headroom stresses are intentionally overdriven: Hall output clipping is
expected in all four, and ADC clipping is expected only in the +42 mT / 5.5 V
case because the ADS9324 model retains its fixed ±5 V input range.

This policy separates expected stress evidence from unexplained clipping. It
does not excuse clipping in nominal or musical-amplitude captures and does not
claim the real sensor or ADC behaves exactly like the simplified rail models.


## 15. Function defaults and named analysis-grid inputs

The field-level provenance register also inventories every default argument on
public Stage 2 model functions. This includes default capture sample rate and
length, candidate sensor variant, RNG seeds, supply/ratiometry defaults, ADC SNR,
noise enable flags, channel-stress bounds, and passive-noise integration grid
settings. Each default records units, evidence class, source and limitation.
If a public function gains, loses or renames a default argument, report
generation fails until its provenance metadata is reconciled.

Study inputs that were previously anonymous local tuples are now named module
constants: field-envelope points, supply corners, headroom stress endpoints,
amplitude scales, spatial Gaussian-width sweep, Hall source-resistance analysis
points, resistor-match tolerance scales, and the Stage 1 AIN10 divider / return
resistance candidates. The temperature sensitivity grid is also named. All of
these named values are added to the same machine-checked provenance register.

This closes the current dataclass/constant/function-default inventory gap, but
it does not claim that every numeric literal in algorithm bodies is a model
input. Constants such as 1/2, pi, array dimensions and numerical method
coefficients must still be separated from physical/model inputs in the final
Stage 2 parameter-boundary audit.


## 16. Public function defaults and explicit analysis-grid inputs

The report's parameter provenance inventory includes all default arguments on
public functions in `stage2_model.py` and `magnetic_temperature.py`. This
covers capture sample rate and length, candidate variant, noise source enables,
random seeds, supply/ratiometry values, ADC SNR, channel variation bounds,
noise integration grid controls and other public helper defaults. If a public
function gains, loses or changes a default without a matching provenance record,
report generation fails.

Previously local analysis-grid inputs are named module constants, including
field-envelope candidates, supply/headroom corners, amplitude scales, spatial
Gaussian sigma sweep, Hall source-resistance points, resistor-matching tolerance
scales, AIN10 divider/matching resistors and the thermal sweep grid. Those
constants are included in the same evidence register.

The final PR #109 review report contains 161 records: 69 dataclass fields,
59 public constants and 33 public function defaults. These records classify
inputs by evidence type and explain units, source and limitation. The inventory
does not yet assert every scalar in algorithm bodies is a model input; the
remaining numeric-boundary audit separates model inputs from mathematical
coefficients, fixed transform values and implementation/index mechanics.


## 17. Fixed architecture and numerical-boundary constants

The remaining literal audit identified several values that do affect study
configuration or boundary validation and were still written inline. They are
now named and included in the provenance register:

- Seven strings, nine Hall observations, two outer references and ten active
  ADC channels (nine sensor observations plus the AIN10 monitor).
- The synthetic ratiometric calibration field points (0 and 10 mT) and its 5 V
  reference supply.
- The 6–10 mT working reference range, 15 mT higher reference stress and
  separate 36 mT conservative sensor-headroom stress.
- The modal-shape numerical suppression epsilon and the Nyquist floating-point
  comparison tolerance.
- Celsius absolute zero, used only for the Celsius-to-Kelvin conversion in
  resistor thermal-noise calculations.

The string and sensor architecture constants are now used in the core string
count checks, spatial matrix dimensions and channel iteration. Calibration
field points and supply are reused by the actual capture calls and report
metadata, rather than having a separate literal in each location. The 36 mT
conservative stress remains distinct from the 42 mT headroom-derived stress.

These are a combination of product/model assumptions, datasheet reference
conditions, reference-based stress settings, numerical guards and a unit
conversion. They are not all physical sensor parameters; the evidence class
and limitation fields preserve those differences.


## 18. Consolidated numeric input-boundary audit

The Stage 2 source-level audit distinguishes model inputs from formula and implementation mechanics. All active reference-fixture values (seven tuning frequencies, pluck positions/amplitudes/timing, decay, damping, mute, phase and the explicit zero pitch-ramp fixture value), channel stress bounds, zero-reference capture settings, analysis frequency/sample-rate grids, source pickup field-reference values, bipolar headroom polarities and logical channel indices are named module constants. Each public constant has a unique provenance entry with units, evidence class, source and limitation. Function defaults for channel generation and Stage 2 capture point at those same constants so the report, API defaults and actual capture configuration cannot drift independently.

The report's provenance inventory comprises 207 entries: 69 input dataclass fields, 105 public constants and 33 public function defaults. This does not make the assumptions measured facts. The fixture is a deterministic reference chord; channel variation, zero-reference tests, response grids and pickup field references remain assumed/calculated inputs with their specific limitations.

An AST regression scans every function in `stage2_model.py` and rejects inline numeric tuple/list grids of three or more values. The remaining numeric literals are reviewed as mathematical identities/equation factors, unit conversions, loop/index mechanics or numerical-method details. The FFT block-edge padding minimum/time and 5 V reference equality tolerance are explicitly named and provenance-labelled because they influence reproducibility, while remaining numerical controls rather than physical sensor parameters. The DRV5055 noise-density normalization uses the variant's declared typical bandwidth instead of a duplicated 20 kHz literal.

The zero-pitch-ramp fixture value and repeated zero-ratiometry/extra-delay summary values now consume shared constants instead of duplicated literals. The same regenerated report continues to classify all 193 clipping counters: 188 required-zero counters, five explicitly expected headroom-overdrive counters and no unexplained clipping. The rebuilt local review ZIP passes all 20 manifest size/SHA-256 checks, and its extracted tests pass 63 model + 9 temperature tests. The logical channel architecture is seven strings, nine Hall observations (including two outer references), and ten active ADC channels (the nine Hall channels plus AIN10 V5_SENSOR monitor).

**Exit-gate boundary:** this audit and its regression checks are required synthetic-model evidence. Physical field-map replacement, sensor impedance/frequency-response measurement, displacement calibration, lot distributions and resolving the DRV5055 current table/graph conflict remain non-blocking physical-evidence work; they are not prerequisites for the Stage 2 synthetic exit.

## 19. Explicit logical channel architecture

The Stage 2 report now exposes a top-level `channel_architecture` record:
seven independent string sources, nine Hall observations (seven string
positions plus two outer references), and ten active single-ended ADC channels
(nine Hall channels plus the AIN10 V5_SENSOR rail monitor). The observation
count is calculated from the string and outer-reference counts. These are
logical signal/channel assignments only; they do not release a physical ADC
part, package or wiring implementation.
